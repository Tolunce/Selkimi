"""Loopback mobile bridge: compact state, narrow commands, receipts, no cloud."""
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import mobile_bridge


TASK = "a" * 32
NEW_TASK = "c" * 32


class MobileBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        now = time.time()
        task = {
            "id": TASK, "title": "涂层数据建模", "status": "进行中", "time": now, "started": now - 18,
            "project": "C:/private/research/coatings", "messages": [
                {"who": "我", "text": "分析涂层数据", "at": now - 16},
                {"who": "DS", "text": "正在核验数据。", "at": now - 3, "partial": False, "model": "deepseek"},
                {"who": "DS", "text": "私有密钥绝不应该出现在快照外泄里", "at": now - 2, "internalOnly": True},
            ],
            "steps": [{"title": "数据分析与图表", "who": "DS", "state": "进行中"}],
            "events": [{"type": "log", "title": "科研工具链 · 数据列剖析", "status": "ok", "tool": "research:data_profile",
                        "actor": "DS · analysis", "at": now - 4, "lines": ["温度 | 数值 | 4 | 1"]}],
            "groupFlow": {"name": "科研工作站", "researchMode": True, "max_rounds": 3, "max_steps": 16},
            "workflowRun": {"round": 1, "status": "running", "stepsUsed": 4, "max_rounds": 3},
            "researchRuns": [{"id": "b" * 32, "at": now - 15, "stage": 5, "status": "进行中", "summary": "共 96 条有效记录。",
                              "headline": "共 96 条有效记录。", "toolCalls": 3, "toolOk": 2, "toolFailed": 1,
                              "toolMode": "stage", "refs": 4, "n": 96, "issues": [], "skills": {"analysis": ["seow-data-audit"]},
                              "files": ["results.csv", "work/notes.md"], "notes": []}],
            "workflowDefinition": "should-not-be-copied", "apiKey": "never-copy",
        }
        self.jobs = SimpleNamespace(R=SimpleNamespace(DATA=Path(self.tmp.name)), tasks={TASK: task}, active={}, lock=threading.RLock())
        self.flows = [
            {"id": "builtin-review-loop", "name": "分工与复核", "description": "GPT 规划 → DS 执行 → GPT 复核",
             "tier": "advanced", "isDefault": True},
            {"id": "builtin-research", "name": "科研工作站", "description": "课题、文献、数据与论文",
             "tier": "advanced", "researchMode": True},
        ]
        self.jobs.workflows = SimpleNamespace(load_all=lambda: [dict(x) for x in self.flows])
        self.calls = []
        self.deleted = []

        def api(payload):
            self.calls.append(dict(payload))
            if payload["op"] == "new":
                return NEW_TASK
            if payload["op"] == "deleteGroup":
                self.deleted.append(payload["id"])
                return True
            if payload["op"] == "useWorkflow":
                return dict(payload["flow"], isDefault=None)
            if payload["op"] == "send" and payload.get("text") == "FAIL":
                raise ValueError("模型额度不足或服务不可用")
            if payload["op"] == "stop":
                return None
            if payload["op"] == "send":
                return "turn-new"
            return {"queued": payload["text"]}

        self.bridge = mobile_bridge.Bridge(self.jobs, api).start()
        self.info = json.loads(self.bridge.info_file.read_text(encoding="utf-8"))
        self.base = f"http://127.0.0.1:{self.info['port']}"

    def tearDown(self):
        self.bridge.close()

    def request(self, path, data=None, token=None, headers=None):
        headers = dict(headers or {})
        headers["Authorization"] = "Bearer " + (self.info["token"] if token is None else token)
        body = None
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=4) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_requires_bearer_and_is_loopback_only(self):
        self.assertEqual(self.info["service"], "seow-mobile")
        self.assertEqual(self.bridge.server.server_address[0], "127.0.0.1")
        code, payload = self.request("/v1/health", token="wrong")
        self.assertEqual(code, 401)
        code, payload = self.request("/v1/health")
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["pid"], self.bridge.pid)

    def test_overview_is_compact_and_reports_real_progress(self):
        code, payload = self.request("/v1/overview?task=" + TASK)
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["selectedId"], TASK)
        self.assertEqual([w["name"] for w in payload["workflows"]], ["分工与复核", "科研工作站"])
        self.assertTrue(payload["workflows"][0]["isDefault"])
        summary = payload["tasks"][0]
        self.assertEqual(summary["stageIndex"], 5)
        self.assertEqual(summary["stageLabel"], "结果解读")
        self.assertEqual(summary["toolCalls"], 3)
        self.assertEqual(summary["toolFailed"], 1)
        self.assertEqual(summary["projectName"], "coatings")  # not a full path
        detail = payload["detail"]
        self.assertEqual(detail["research"]["summary"], "共 96 条有效记录。")
        self.assertEqual(detail["messageCount"], 3)
        self.assertEqual(detail["stepsTotal"], 1)
        self.assertEqual(detail["messages"][-1]["text"], "私有密钥绝不应该出现在快照外泄里")
        self.assertEqual(detail["activity"][0]["tool"], "research:data_profile")
        raw = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn("never-copy", raw)
        self.assertNotIn("should-not-be-copied", raw)
        self.assertNotIn("C:/private/research", raw)

    def test_meta_and_create_task_use_whole_workspace_api(self):
        code, meta = self.request("/v1/meta")
        self.assertEqual(code, 200)
        self.assertEqual(meta["app"], "Seow")
        self.assertEqual(meta["version"], "1.1.0")
        self.assertIn("new_task", meta["capabilities"])
        self.assertEqual([w["id"] for w in meta["workflows"]], ["builtin-review-loop", "builtin-research"])
        # Default workflow: new -> send (same operations as desktop New chat + send).
        code, result = self.request("/v1/tasks", {"command_id": "create-default-001", "text": "帮我整理一下桌面"})
        self.assertEqual(code, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(result["receipt"]["taskId"], NEW_TASK)
        self.assertEqual(result["receipt"]["status"], "accepted")
        self.assertEqual([c["op"] for c in self.calls], ["new", "send"])
        self.assertEqual(self.calls[1]["id"], NEW_TASK)
        self.assertEqual(self.calls[1]["text"], "帮我整理一下桌面")
        # Same command id is idempotent and never creates a second conversation.
        code, duplicate = self.request("/v1/tasks", {"command_id": "create-default-001", "text": "帮我整理一下桌面"})
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(len(self.calls), 2)
        # Choosing a workflow uses its installed definition (without UI-only key).
        code, result = self.request("/v1/tasks", {"command_id": "create-research-01", "text": "比较两组温度", "workflow_id": "builtin-research"})
        self.assertEqual(code, 200)
        self.assertTrue(result["ok"])
        self.assertEqual([c["op"] for c in self.calls[2:]], ["new", "useWorkflow", "send"])
        self.assertEqual(self.calls[3]["flow"]["id"], "builtin-research")
        self.assertNotIn("isDefault", self.calls[3]["flow"])
        self.assertTrue(self.calls[3]["flow"]["researchMode"])
        # Unknown workflow is rejected before a conversation is created.
        before = len(self.calls)
        code, result = self.request("/v1/tasks", {"command_id": "create-missing-01", "text": "x", "workflow_id": "not-there"})
        self.assertEqual(code, 200)
        self.assertFalse(result["ok"])
        self.assertIn("不存在", result["error"])
        self.assertEqual(len(self.calls), before)
        # If the desktop refuses the message, the just-created conversation is cleaned up.
        code, result = self.request("/v1/tasks", {"command_id": "create-failing-01", "text": "FAIL"})
        self.assertFalse(result["ok"])
        self.assertEqual(self.deleted, [NEW_TASK])
        self.assertEqual([c["op"] for c in self.calls[before:]], ["new", "send", "deleteGroup"])

    def test_message_becomes_steer_while_running_or_send_while_idle(self):
        # Running -> steer with the server-held turn token, never a client supplied one.
        self.jobs.tasks[TASK]["turn"] = "current-turn"
        self.jobs.active[TASK] = threading.Event()
        code, payload = self.request(f"/v1/tasks/{TASK}/command", {
            "command_id": "cmd-running-0001", "action": "message", "text": "补充：检查温度列的单位", "turn": "attacker",
        })
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["receipt"]["status"], "queued")
        self.assertEqual(self.calls[-1]["op"], "steer")
        self.assertEqual(self.calls[-1]["turn"], "current-turn")
        self.assertNotIn("turn", payload)
        # Retry of the same mobile command is idempotent.
        code, again = self.request(f"/v1/tasks/{TASK}/command", {
            "command_id": "cmd-running-0001", "action": "message", "text": "补充：检查温度列的单位",
        })
        self.assertEqual(code, 200)
        self.assertTrue(again["duplicate"])
        self.assertEqual(len(self.calls), 1)
        # Reusing an id for a different command is rejected.
        code, conflict = self.request(f"/v1/tasks/{TASK}/command", {
            "command_id": "cmd-running-0001", "action": "message", "text": "不同内容",
        })
        self.assertEqual(code, 400)
        self.assertFalse(conflict["ok"])
        # Idle -> normal send starts a new queued turn.
        self.jobs.active.clear()
        code, payload = self.request(f"/v1/tasks/{TASK}/command", {
            "command_id": "cmd-idle-000001", "action": "message", "text": "继续，先给结论",
        })
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(self.calls[-1]["op"], "send")
        self.assertEqual(payload["receipt"]["turn"], "turn-new")
        # Stop is accepted only for a running task and contains no free-form text.
        code, payload = self.request(f"/v1/tasks/{TASK}/command", {"command_id": "cmd-stop-idle1", "action": "stop"})
        self.assertEqual(code, 200)
        self.assertFalse(payload["ok"])
        self.assertIn("没有在运行", payload["error"])
        self.jobs.active[TASK] = threading.Event()
        code, payload = self.request(f"/v1/tasks/{TASK}/command", {"command_id": "cmd-stop-run-1", "action": "stop"})
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(self.calls[-1]["op"], "stop")
        self.assertEqual(self.calls[-1]["turn"], "current-turn")

    def test_bad_requests_and_persistence_after_close(self):
        cases = [
            ({}, "command_id"), ({"command_id": "short", "action": "stop"}, "command_id"),
            ({"command_id": "valid-id-0001", "action": "shell", "text": "whoami"}, "只支持"),
            ({"command_id": "valid-id-0002", "action": "message", "text": ""}, "不能为空"),
            ({"command_id": "valid-id-0003", "action": "message", "text": "x" * 8001}, "最多"),
        ]
        for body, needle in cases:
            code, result = self.request(f"/v1/tasks/{TASK}/command", body)
            self.assertEqual(code, 400, body)
            self.assertIn(needle, result["message"])
        code, result = self.request("/v1/tasks/" + "f" * 32 + "/command", {"command_id": "valid-id-0004", "action": "stop"})
        self.assertEqual(code, 404)
        self.assertEqual(self.request("/v1/admin")[0], 404)
        # Ledger persists for idempotency across a Seow restart.
        self.request(f"/v1/tasks/{TASK}/command", {"command_id": "persist-id-001", "action": "message", "text": "保留回执"})
        before = len(self.calls)
        info_file = self.bridge.info_file
        self.bridge.close()
        self.assertFalse(info_file.exists())
        with self.assertRaises(Exception):
            urllib.request.urlopen(self.base + "/v1/health", timeout=1)
        restarted = mobile_bridge.Bridge(self.jobs, lambda payload: self.calls.append(payload) or "again").start()
        try:
            self.info = json.loads(restarted.info_file.read_text(encoding="utf-8"))
            self.base = f"http://127.0.0.1:{self.info['port']}"
            code, dup = self.request(f"/v1/tasks/{TASK}/command", {"command_id": "persist-id-001", "action": "message", "text": "保留回执"})
            self.assertEqual(code, 200)
            self.assertTrue(dup["duplicate"])
            self.assertEqual(len(self.calls), before)
        finally:
            restarted.close()
            self.bridge = restarted


if __name__ == "__main__":
    unittest.main(verbosity=2)
