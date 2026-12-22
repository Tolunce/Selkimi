"""Loopback-only mobile control bridge for the whole Seow workspace.

Seow keeps its normal desktop API private.  This module starts a second,
small HTTP listener on 127.0.0.1 with a random per-process bearer token.  A
trusted adapter (for example the DSH mobile extension plugin) can read the
overview and submit a strictly limited set of commands:

* ``message`` -> a new turn when idle, or a queued steering message while busy;
* ``stop``    -> request that the currently running turn stop;
* ``new_task`` -> create a conversation (with any installed workflow) and send it.

There is deliberately no arbitrary API proxy, file browser, terminal endpoint,
offline command queue, or wake-up feature here.  When the Seow process is
not running, this listener does not exist.  Nothing from this API is exposed
outside loopback; remote reachability is owned by the paired transport.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import copy
import re
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SERVICE = "seow-mobile"
VERSION = "1.1.0"
STEPS = ("资料与检索", "实验与图表", "立项", "文献精读", "实验设计", "结果解读", "成稿", "复核", "归档")
TASK_RE = re.compile(r"^[a-f0-9]{32}$")
COMMAND_RE = re.compile(r"^[A-Za-z0-9._:-]{8,96}$")
MAX_BODY = 64 * 1024


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _clip(value, limit):
    text = str(value or "")
    return dict(text=text[:limit], truncated=len(text) > limit)


def _activity_time(task):
    times = [_number(task.get("time")), _number(task.get("started")), _number(task.get("finishedAt"))]
    for message in (task.get("messages") or [])[-6:]:
        if isinstance(message, dict):
            times.append(_number(message.get("at")))
    for event in (task.get("events") or [])[-10:]:
        if isinstance(event, dict):
            times.append(_number(event.get("at")))
    for run in (task.get("researchRuns") or [])[-2:]:
        if isinstance(run, dict):
            times.extend((_number(run.get("at")), _number(run.get("finished"))))
    return max(times or [0.0])


def _message_excerpt(task):
    for message in reversed(task.get("messages") or []):
        if not isinstance(message, dict):
            continue
        text = str(message.get("text") or "").strip()
        if not text or message.get("partial"):
            continue
        first = " ".join(text.split())
        return first[:240]
    return ""


def _task_summary(jobs, task, now=None):
    now = time.time() if now is None else now
    tid = str(task.get("id") or "")
    running = tid in jobs.active
    status = str(task.get("status") or ("进行中" if running else "待开始"))
    if running and status not in ("停止中",):
        status = "进行中" if status in ("待开始", "排队中", "继续", "") else status
    runs = [r for r in (task.get("researchRuns") or []) if isinstance(r, dict)]
    run = runs[-1] if runs else None
    if run and not running and str(run.get("status") or "").strip() and run.get("status") != "进行中":
        status = str(run.get("status"))
    wf = task.get("workflowRun") if isinstance(task.get("workflowRun"), dict) else {}
    flow = task.get("groupFlow") if isinstance(task.get("groupFlow"), dict) else {}
    is_research = bool(run or flow.get("researchMode"))
    stage_index = int(run.get("stage") or 0) if run else None
    stage_index = min(max(stage_index, 0), len(STEPS) - 1) if stage_index is not None else None
    stage_label = STEPS[stage_index] if stage_index is not None else ""
    wf_round = int(wf.get("round") or 0) if wf else 0
    tool_events = [e for e in (task.get("events") or []) if isinstance(e, dict) and e.get("tool")]
    if run:
        tools = int(run.get("toolCalls") or 0)
        ok_count = int(run.get("toolOk") or 0)
        failed = int(run.get("toolFailed") or 0)
    else:
        tools = len(tool_events)
        failed = sum(1 for e in tool_events if e.get("status") == "error")
        ok_count = tools - failed
    headline = ""
    if run:
        headline = str(run.get("headline") or "").strip()
        if not headline and run.get("summary"):
            headline = " ".join(str(run.get("summary")).split("\n")[:2])[:360]
    if not headline:
        headline = str(task.get("error") or "").strip()[:300] or _message_excerpt(task)
    started = _number(task.get("started"))
    return {
        "id": tid,
        "title": str(task.get("title") or "未命名任务")[:100],
        "status": status[:80],
        "running": running,
        "research": is_research,
        "flowName": str(flow.get("name") or ("科研工作站" if is_research else "工作流"))[:80],
        "projectName": Path(str(task.get("project") or "")).name if task.get("project") else "",
        "updatedAt": _activity_time(task),
        "startedAt": started,
        "elapsedSec": max(0, int(now - started)) if running and started else 0,
        "headline": headline[:360],
        "stageIndex": stage_index,
        "stageLabel": stage_label,
        "stageTotal": len(STEPS) if is_research else 0,
        "stageRunStatus": str(run.get("status") or "") if run else "",
        "round": wf_round or (1 if running else 0),
        "maxRounds": int(wf.get("max_rounds") or flow.get("max_rounds") or 0) if wf else 0,
        "toolCalls": tools,
        "toolOk": ok_count,
        "toolFailed": failed,
        "messageCount": len(task.get("messages") or []),
        "stepsTotal": len(task.get("steps") or []),
        "error": (str(task.get("error") or "")[:1000] if str(task.get("error") or "").strip() else ""),
        "hasResearchArchive": bool(run and run.get("files")),
    }


def _task_detail(jobs, task, now=None):
    """Compact, display-oriented copy. Never returns keys, paths or raw config."""
    summary = _task_summary(jobs, task, now)
    wf = task.get("workflowRun") if isinstance(task.get("workflowRun"), dict) else {}
    runs = [r for r in (task.get("researchRuns") or []) if isinstance(r, dict)]
    run = runs[-1] if runs else None
    messages = []
    raw_messages = [m for m in (task.get("messages") or []) if isinstance(m, dict)]
    for index, message in enumerate(raw_messages[-10:]):
        limit = 12000 if index == len(raw_messages[-10:]) - 1 else 700
        clipped = _clip(message.get("text") or "", limit)
        row = {
            "who": str(message.get("who") or ""), "at": _number(message.get("at")),
            "text": clipped["text"], "truncated": clipped["truncated"],
            "partial": bool(message.get("partial")),
            "model": str(message.get("model") or "")[:100],
            "effort": str(message.get("effort") or "")[:40],
            "node": str(message.get("node") or message.get("persona") or "")[:100],
            "round": int(message.get("round") or 0) if str(message.get("round") or "").isdigit() else 0,
            "isUser": message.get("who") == "我",
        }
        if message.get("steer") or message.get("delivery"):
            row["delivery"] = str(message.get("delivery") or "补充")
        messages.append(row)
    steps = []
    for item in (task.get("steps") or [])[-14:]:
        if not isinstance(item, dict):
            continue
        steps.append({
            "title": str(item.get("title") or "")[:140], "who": str(item.get("who") or "")[:60],
            "state": str(item.get("state") or "")[:40], "effort": str(item.get("effort") or "")[:30],
            "duration": item.get("duration"),
        })
    activity = []
    for event in (task.get("events") or [])[-24:]:
        if not isinstance(event, dict) or event.get("type") != "log":
            continue
        lines = [str(x).strip()[:260] for x in (event.get("lines") or []) if str(x).strip()][:3]
        activity.append({
            "title": str(event.get("title") or "记录")[:130], "at": _number(event.get("at")),
            "status": str(event.get("status") or "")[:30], "summary": str(event.get("summary") or "")[:260],
            "lines": lines, "tool": str(event.get("tool") or "")[:80], "actor": str(event.get("actor") or "")[:80],
        })
    detail = dict(summary)
    detail["messages"] = messages
    detail["steps"] = steps
    detail["activity"] = activity
    detail["workflow"] = {
        "name": str(wf.get("name") or summary["flowName"])[:100],
        "status": str(wf.get("status") or "")[:60], "round": int(wf.get("round") or 0),
        "maxRounds": int(wf.get("max_rounds") or (task.get("groupFlow") or {}).get("max_rounds") or 0),
        "stepsUsed": int(wf.get("stepsUsed") or 0),
        "maxSteps": int((task.get("groupFlow") or {}).get("max_steps") or 0),
    }
    if run:
        detail["research"] = {
            "demo": bool(run.get("demo")), "local": bool(run.get("local")),
            "stageIndex": summary["stageIndex"], "stageLabel": summary["stageLabel"],
            "stageTotal": len(STEPS), "runStatus": str(run.get("status") or ""),
            "summary": str(run.get("summary") or "")[:9000],
            "toolMode": str(run.get("toolMode") or "")[:30],
            "toolCalls": int(run.get("toolCalls") or 0), "toolOk": int(run.get("toolOk") or 0),
            "toolFailed": int(run.get("toolFailed") or 0), "refs": int(run.get("refs") or 0),
            "records": int(run.get("n") or 0), "issues": [str(x)[:500] for x in (run.get("issues") or [])[:12]],
            "skills": run.get("skills") if isinstance(run.get("skills"), dict) else {},
            "files": [str(x) for x in (run.get("files") or []) if "/" not in str(x)][:24],
            "notes": [str(x)[:300] for x in (run.get("notes") or [])[-8:]],
        }
    long_summary = task.get("longHorizon")
    if isinstance(long_summary, dict):
        detail["longHorizon"] = {key: long_summary.get(key) for key in
                                 ("status", "round", "outcome", "outputs", "ledgerEntries", "compressionCycles",
                                  "memoryHits", "lastContextChars", "lastRequestChars", "contextBudget") if key in long_summary}
        if str(long_summary.get("error") or "").strip():
            detail["longHorizon"]["error"] = str(long_summary["error"])[:500]
    return detail


class MobileController:
    def __init__(self, jobs, api_callback, data_dir=None):
        self.jobs = jobs
        self.api = api_callback
        self.dir = Path(data_dir or (jobs.R.DATA / "mobile"))
        self.dir.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(36)
        self.started = time.time()
        self.pid = os.getpid()
        self.lock = threading.RLock()
        self.ledger_file = self.dir / "commands.json"
        self.ledger = self._load_ledger()

    def _load_ledger(self):
        try:
            rows = json.loads(self.ledger_file.read_text(encoding="utf-8"))
            if isinstance(rows, list):
                return {r["id"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)}
        except (OSError, ValueError, KeyError):
            pass
        return {}

    def _save_ledger(self):
        rows = sorted(self.ledger.values(), key=lambda r: _number(r.get("at")))[-500:]
        self.ledger = {r["id"]: r for r in rows}
        tmp = self.ledger_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.ledger_file)

    def health(self):
        return {"ok": True, "service": SERVICE, "version": VERSION, "pid": self.pid,
                "startedAt": self.started, "serverTime": time.time()}

    def meta(self):
        flows = []
        module = getattr(self.jobs, "workflows", None)
        if module is not None:
            try:
                for wf in module.load_all():
                    if not isinstance(wf, dict) or not wf.get("id"):
                        continue
                    flows.append({
                        "id": str(wf["id"]), "name": str(wf.get("name") or wf["id"])[:100],
                        "description": str(wf.get("description") or "")[:360],
                        "tier": str(wf.get("tier") or "")[:30],
                        "researchMode": wf.get("researchMode") is True,
                        "longHorizon": wf.get("longHorizon") is True,
                        "isDefault": wf.get("isDefault") is True,
                    })
            except Exception:
                flows = []
        return {"ok": True, "app": "Seow", "version": VERSION, "serverTime": time.time(),
                "capabilities": ["tasks.read", "message", "steer", "stop", "new_task"],
                "workflows": flows}

    def overview(self, wanted=None):
        now = time.time()
        with self.jobs.lock:
            tasks = [t for t in self.jobs.tasks.values() if isinstance(t, dict)]
            summaries = [_task_summary(self.jobs, t, now) for t in tasks]
            summaries.sort(key=lambda x: (x["running"], x["updatedAt"]), reverse=True)
            chosen = next((t for t in tasks if t.get("id") == wanted), None)
            if chosen is None and summaries:
                chosen = next((t for t in tasks if t.get("id") == summaries[0]["id"]), None)
            detail = _task_detail(self.jobs, chosen, now) if chosen is not None else None
            selected_id = str(chosen.get("id")) if chosen is not None else None
        return {"ok": True, "service": SERVICE, "app": "Seow", "version": VERSION, "serverTime": now,
                "pid": self.pid, "tasks": summaries[:40], "selectedId": selected_id, "detail": detail,
                "workflows": self.meta()["workflows"]}

    def task(self, tid):
        if not TASK_RE.fullmatch(str(tid)):
            raise ValueError("无效的任务编号。")
        now = time.time()
        with self.jobs.lock:
            t = self.jobs.tasks.get(tid)
            if t is None:
                raise LookupError("任务不存在或已删除。")
            return {"ok": True, "serverTime": now, "detail": _task_detail(self.jobs, t, now)}

    def command(self, tid, payload):
        if not TASK_RE.fullmatch(str(tid)):
            raise ValueError("无效的任务编号。")
        if not isinstance(payload, dict):
            raise ValueError("指令格式无效。")
        cid = str(payload.get("command_id") or "")
        if not COMMAND_RE.fullmatch(cid):
            raise ValueError("command_id 格式无效。")
        action = str(payload.get("action") or "")
        if action not in ("message", "stop"):
            raise ValueError("只支持 message 或 stop 指令。")
        text = str(payload.get("text") or "").strip()
        if action == "message":
            if not text:
                raise ValueError("消息不能为空。")
            if len(text) > 8000:
                raise ValueError("手机单条指令最多 8000 字。")
        else:
            text = ""
        fingerprint = hashlib.sha256((action + "\0" + tid + "\0" + text).encode("utf-8")).hexdigest()
        with self.lock:
            old = self.ledger.get(cid)
            if old is not None:
                if old.get("fingerprint") != fingerprint or old.get("taskId") != tid:
                    raise ValueError("这条 command_id 已被另一条指令使用，请重新生成。")
                return {"ok": bool(old.get("ok")), "duplicate": True, "receipt": old}
            entry = {"id": cid, "taskId": tid, "action": action, "fingerprint": fingerprint,
                     "at": time.time(), "ok": False, "status": "rejected", "message": "",
                     "textPreview": text[:80]}
            with self.jobs.lock:
                task = self.jobs.tasks.get(tid)
                if task is None:
                    raise LookupError("任务不存在或已删除。")
                running = tid in self.jobs.active
                turn = str(task.get("turn") or "")
            try:
                if action == "message":
                    op = "steer" if running else "send"
                    result = self.api({"op": op, "id": tid, "text": text, "turn": turn,
                                       "groupVersion": 2, "images": [], "vision": "ocr"})
                    entry.update(ok=True, status="queued" if running else "accepted",
                                 message="已插入当前任务，下一步会读到。" if running else "电脑已接收，新的指令轮次已排队。",
                                 turn=str(result or ""))
                else:
                    if not running:
                        raise ValueError("任务当前没有在运行，无需停止。")
                    self.api({"op": "stop", "id": tid, "turn": turn})
                    entry.update(ok=True, status="accepted", message="已向电脑发送停止请求。")
            except Exception as exc:
                entry.update(ok=False, status="rejected", message=str(exc)[:500])
                if old is None:
                    self.ledger[cid] = entry
                    self._save_ledger()
                return {"ok": False, "receipt": entry, "error": entry["message"]}
            self.ledger[cid] = entry
            self._save_ledger()
            return {"ok": True, "receipt": entry}

    def create_task(self, payload):
        """Create a Seow conversation on the PC and send its first message.

        This uses the same desktop API operations as the New-chat button:
        ``new`` -> optional ``useWorkflow`` -> ``send``. It is not a cloud job
        and does not choose a project directory; existing project conversations
        keep their project when messages are sent to them.
        """
        if not isinstance(payload, dict):
            raise ValueError("指令格式无效。")
        cid = str(payload.get("command_id") or "")
        if not COMMAND_RE.fullmatch(cid):
            raise ValueError("command_id 格式无效。")
        text = str(payload.get("text") or "").strip()
        if not text:
            raise ValueError("任务内容不能为空。")
        if len(text) > 8000:
            raise ValueError("手机单条指令最多 8000 字。")
        workflow_id = str(payload.get("workflow_id") or "").strip()
        if len(workflow_id) > 120:
            raise ValueError("工作流编号无效。")
        fingerprint = hashlib.sha256(("new_task\0" + workflow_id + "\0" + text).encode("utf-8")).hexdigest()
        with self.lock:
            old = self.ledger.get(cid)
            if old is not None:
                if old.get("fingerprint") != fingerprint or old.get("action") != "new_task":
                    raise ValueError("这条 command_id 已被另一条指令使用，请重新生成。")
                return {"ok": bool(old.get("ok")), "duplicate": True, "receipt": old}
            entry = {"id": cid, "taskId": "", "action": "new_task", "fingerprint": fingerprint,
                     "at": time.time(), "ok": False, "status": "rejected", "message": "", "textPreview": text[:80],
                     "workflowId": workflow_id}
            new_id = ""
            try:
                flow = None
                if workflow_id:
                    module = getattr(self.jobs, "workflows", None)
                    if module is None:
                        raise ValueError("电脑上的工作流列表暂不可用。")
                    flow = next((copy.deepcopy(wf) for wf in module.load_all() if isinstance(wf, dict) and wf.get("id") == workflow_id), None)
                    if flow is None:
                        raise ValueError("所选工作流不存在，请刷新手机页面。")
                    flow.pop("isDefault", None)
                with self.jobs.lock:
                    new_id = str(self.api({"op": "new"}) or "")
                    if not TASK_RE.fullmatch(new_id):
                        raise ValueError("电脑没有返回有效的新任务编号。")
                    if flow is not None:
                        self.api({"op": "useWorkflow", "id": new_id, "flow": flow})
                    result = self.api({"op": "send", "id": new_id, "text": text, "turn": "",
                                       "groupVersion": 2, "images": [], "vision": "ocr"})
                entry.update(ok=True, status="accepted", taskId=new_id, turn=str(result or ""),
                             message="已在电脑上新建任务并发送，正在写入进度流。")
            except Exception as exc:
                if new_id:
                    try:
                        self.api({"op": "deleteGroup", "id": new_id})
                    except Exception:
                        pass
                entry.update(ok=False, status="rejected", message=str(exc)[:500])
                self.ledger[cid] = entry
                self._save_ledger()
                return {"ok": False, "receipt": entry, "error": entry["message"]}
            self.ledger[cid] = entry
            self._save_ledger()
            return {"ok": True, "receipt": entry}


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _Handler(BaseHTTPRequestHandler):
    server_version = "SeowMobile/1.0"

    def log_message(self, *args):
        pass

    def _authorized(self):
        expected = "Bearer " + self.server.controller.token
        return hmac.compare_digest(str(self.headers.get("Authorization") or ""), expected)

    def _send(self, code, payload):
        raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if not self._authorized():
            return self._send(401, {"ok": False, "code": "unauthorized", "message": "仅限已配对的手机桥接访问。"})
        parts = urllib.parse.urlsplit(self.path)
        path = parts.path
        c = self.server.controller
        try:
            if path == "/v1/health":
                return self._send(200, c.health())
            if path == "/v1/meta":
                return self._send(200, c.meta())
            if path == "/v1/overview":
                wanted = urllib.parse.parse_qs(parts.query).get("task", [""])[0]
                return self._send(200, c.overview(wanted or None))
            m = re.fullmatch(r"/v1/tasks/([^/]+)", path)
            if m:
                return self._send(200, c.task(m.group(1)))
            if path == "/v1/commands":
                with c.lock:
                    rows = sorted(c.ledger.values(), key=lambda r: _number(r.get("at")), reverse=True)[:20]
                return self._send(200, {"ok": True, "commands": [{k: r.get(k) for k in ("id", "taskId", "action", "at", "ok", "status", "message", "textPreview")} for r in rows]})
            return self._send(404, {"ok": False, "code": "not-found", "message": "接口不存在。"})
        except LookupError as exc:
            return self._send(404, {"ok": False, "code": "task-not-found", "message": str(exc)})
        except Exception as exc:
            return self._send(400, {"ok": False, "code": "bad-request", "message": str(exc)[:500]})

    def do_POST(self):
        if not self._authorized():
            return self._send(401, {"ok": False, "code": "unauthorized", "message": "仅限已配对的手机桥接访问。"})
        path = urllib.parse.urlsplit(self.path).path
        m = re.fullmatch(r"/v1/tasks/([^/]+)/command", path)
        if path != "/v1/tasks" and not m:
            return self._send(404, {"ok": False, "code": "not-found", "message": "接口不存在。"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size <= 0 or size > MAX_BODY:
                raise ValueError("指令请求过大或为空。")
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            if path == "/v1/tasks":
                return self._send(200, self.server.controller.create_task(payload))
            return self._send(200, self.server.controller.command(m.group(1), payload))
        except LookupError as exc:
            return self._send(404, {"ok": False, "code": "task-not-found", "message": str(exc)})
        except (ValueError, UnicodeDecodeError) as exc:
            return self._send(400, {"ok": False, "code": "bad-request", "message": str(exc)[:500]})
        except Exception as exc:
            return self._send(500, {"ok": False, "code": "bridge-error", "message": type(exc).__name__})


class Bridge:
    def __init__(self, jobs, api_callback):
        self.jobs = jobs
        self.data_dir = Path(jobs.R.DATA) / "mobile"
        self.controller = MobileController(jobs, api_callback, self.data_dir)
        self.server = _Server(("127.0.0.1", 0), _Handler)
        self.server.controller = self.controller
        self.port = self.server.server_address[1]
        self.pid = os.getpid()
        self.started = time.time()
        self.info_file = Path(jobs.R.DATA) / "mobile-bridge.json"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.25},
                                       daemon=True, name="Seow-mobile-bridge")
        self._closed = False

    def start(self):
        info = {"service": SERVICE, "version": VERSION, "pid": self.pid, "port": self.port,
                "token": self.controller.token, "startedAt": self.started}
        tmp = self.info_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.info_file)
        self.thread.start()
        return self

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:
            pass
        try:
            info = json.loads(self.info_file.read_text(encoding="utf-8"))
            if info.get("pid") == self.pid and info.get("port") == self.port:
                self.info_file.unlink(missing_ok=True)
        except Exception:
            pass


def start(jobs, api_callback):
    bridge = Bridge(jobs, api_callback).start()
    print(f"[Seow] mobile bridge listening on 127.0.0.1:{bridge.port}", flush=True)
    return bridge
