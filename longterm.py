"""Persistent, bounded context for long-horizon multi-agent work in selkimi.

The module turns four context-engineering practices into local runtime
mechanisms (no cloud service and no extra model call):

* long-horizon-prompting — a task contract, explicit handoff receipts, a
  pause gate, and an evidence-gated verified ledger;
* context-compression — anchored incremental compression: only the newly
  finished outputs are folded into a persistent structured summary;
* filesystem-context — full worker output and tool edit trails stay on disk
  under ``DualDeskData/long_tasks/runs`` and prompts receive bounded pointers;
* memory-systems — durable records with valid-from / valid-until timestamps;
  newer records supersede older ones instead of deleting history.

All state is local and readable as plain Markdown / JSON / JSONL files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

import resources as R

# Trigger after this many newly-finished characters. A gate boundary also
# triggers a checkpoint even below this value.
COMPRESS_THRESHOLD = 12000
# Hard ceiling for the runtime-provided context block in one prompt.
CONTEXT_CHAR_BUDGET = 22000
MAX_SECTION_ITEMS = 8
MAX_PENDING_ITEMS = 12
MAX_MEMORY_TEXT = 1600
MAX_BRIEF_CHARS = 20000

_LOCK = threading.RLock()
_MEM_LOCK = threading.RLock()
_RUN_RE = re.compile(r"^lh_[A-Za-z0-9_-]{4,80}$")
_SAFE_RE = re.compile(r"[^A-Za-z0-9_-]+")
_SECTIONS = ("verified", "pending", "risks", "closed", "decisions", "next", "artifacts", "audit")


def _now() -> float:
    return time.time()


def _safe(value, fallback: str = "item") -> str:
    text = _SAFE_RE.sub("-", str(value or "")).strip("-")[:80]
    return text or fallback


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex[:8] + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _write_json(path: Path, value) -> None:
    _atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2))


def _read_json(path: Path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out: list[dict] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            value = json.loads(line)
        except Exception:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out


def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def clip(text, limit: int) -> str:
    """Keep both ends of long text and say how many characters were omitted."""
    value = str(text or "")
    if len(value) <= limit:
        return value
    if limit < 80:
        return value[:max(0, limit)]
    marker = f"\n…[已省略 {len(value)} 字符中的中段；完整原文见长程档案]…\n"
    room = max(16, limit - len(marker))
    head = int(room * 0.68)
    tail = room - head
    return value[:head] + marker + value[-tail:]


def _one_line(value, limit: int = 240) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _markdown_clean(value) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^\s*[-*•]\s+", "", text)
    # Keep inline-code backticks intact: stripping only the opening tick turns
    # `fs_read` into fs_read` and breaks the evidence formatting.
    text = text.replace("**", "").replace("__", "").strip()
    return text


def _empty_bullet(value) -> bool:
    text = _markdown_clean(value).strip("。.![] ").lower()
    return text in {"", "无", "暂无", "待定", "none", "n/a", "na", "null", "-", "—", "（暂无）", "(无)"}


def _bullets(value, limit: int = 8) -> list[str]:
    """Split simple receipt text into bounded items."""
    text = str(value or "").strip()
    if _empty_bullet(text):
        return []
    parts = [p.strip() for p in re.split(r"(?:\n+|[；;]+)", text) if p.strip()]
    out: list[str] = []
    for part in parts:
        cleaned = _markdown_clean(part)
        if _empty_bullet(cleaned):
            continue
        out.append(_one_line(cleaned, 260))
        if len(out) >= limit:
            break
    return out


def _merge(items: list[str], additions: list[str], limit: int = MAX_SECTION_ITEMS,
           replace: bool = False) -> list[str]:
    """Append/dedupe while keeping the newest bounded tail; anchored old items stay."""
    base = [] if replace else list(items or [])
    seen = {re.sub(r"\s+", " ", str(x)).strip().lower() for x in base}
    for item in additions or []:
        clean = _one_line(_markdown_clean(item), 300)
        if not clean:
            continue
        key = re.sub(r"\s+", " ", clean).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        base.append(clean)
    return base[-limit:] if limit else base


# ---- handoff receipt ------------------------------------------------------

_RECEIPT_KEYS = {
    "状态": "status", "status": "status",
    "产物": "artifacts", "产物与证据": "artifacts", "artifacts": "artifacts",
    "已核实": "verified", "已验证": "verified", "verified": "verified",
    "关键决定": "decisions", "决定": "decisions", "decisions": "decisions",
    "风险与未决": "risks", "风险": "risks", "未核实": "risks", "risks": "risks",
    "下一步": "next", "next": "next", "nextsteps": "next",
    "验收自检": "selfcheck", "selfcheck": "selfcheck", "self-check": "selfcheck",
}


def _receipt_key(raw: str) -> str:
    return _RECEIPT_KEYS.get(re.sub(r"[\s_\-（）()]+", "", raw).lower(), "")


def _receipt_marker(text: str) -> re.Match | None:
    pattern = re.compile(
        r"(?:【\s*交接回执\s*】|(?:^|\n)\s*#{1,6}\s*交接回执(?:\s*（[^\n]*）)?\s*(?:\n|$))",
        re.I,
    )
    matches = list(pattern.finditer(str(text or "")))
    return matches[-1] if matches else None


def complete_receipt(fields):
    return all(str(fields.get(k) or "").strip() for k in ("status","artifacts","verified","risks","next","selfcheck"))

def parse_receipt(text: str) -> dict:
    """Parse the last 【交接回执】 block.

    The format is deliberately line-oriented so it is easy for local models to
    satisfy and cheap for the runtime to parse. A missing/malformed receipt is
    not treated as success: raw output is still archived but no claim is
    promoted into the verified ledger.
    """
    marker = _receipt_marker(text)
    if not marker:
        return {}
    block = str(text)[marker.end():]
    fields: dict[str, str] = {}
    active = ""
    for raw in block.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^\[\s*(PASS|REVISE|PAUSE|WAIT)\s*\]", line, re.I):
            active = ""
            continue
        match = re.match(r"^(?:[-*•]\s*)?(?:\*\*|__)?\s*([^:：*_]{1,24}?)\s*(?:\*\*|__)?\s*[:：]\s*(.*)$", line)
        if match:
            key = _receipt_key(match.group(1))
            if key:
                active = key
                value = match.group(2).strip()
                if value:
                    fields[active] = (fields.get(active, "") + "\n" + value).strip()
                continue
            active = ""
            continue
        # A new Markdown heading ends the receipt body.
        if line.startswith("#"):
            active = ""
            continue
        if active:
            fields[active] = (fields.get(active, "") + "\n" + line).strip()
    return {key: value for key, value in fields.items() if value.strip()}


def _strip_verdict(text: str) -> str:
    """Remove the machine-readable last-line verdict for human summaries."""
    lines = [line for line in str(text or "").splitlines() if line.strip()]
    if lines and re.match(r"^\s*\[\s*(PASS|REVISE|PAUSE|WAIT)\s*\]", lines[-1], re.I):
        lines = lines[:-1]
    # Drop a trailing handoff receipt from an audit message as well.
    raw = "\n".join(lines)
    marker = _receipt_marker(raw)
    if marker:
        raw = raw[: marker.start()]
    return raw.strip()


# ---- paths ---------------------------------------------------------------

def runs_root() -> Path:
    return R.DATA / "long_tasks" / "runs"


def memory_file() -> Path:
    return R.DATA / "long_tasks" / "memory.jsonl"


def run_dir(task_id: str, run_id: str) -> Path:
    return runs_root() / _safe(task_id, "task") / run_id


def _empty_sections() -> dict:
    return {key: [] for key in _SECTIONS}


def _normalize_sections(raw) -> dict:
    sections = _empty_sections()
    if isinstance(raw, dict):
        for key in _SECTIONS:
            value = raw.get(key)
            if isinstance(value, list):
                sections[key] = [str(x) for x in value if str(x).strip()][-max(MAX_SECTION_ITEMS, MAX_PENDING_ITEMS):]
    return sections


def _normalize_summary(raw) -> dict:
    data = raw if isinstance(raw, dict) else {}
    return {
        "version": 1,
        "throughSeq": int(data.get("throughSeq") or 0),
        "sections": _normalize_sections(data.get("sections")),
        "cycles": list(data.get("cycles") or [])[-30:],
    }


class Run:
    """A single long-horizon run rooted in a durable local directory."""

    def __init__(self, task_id: str, run_id: str):
        if not _RUN_RE.fullmatch(str(run_id or "")):
            raise ValueError("长程运行编号无效")
        self.logical_task_id = str(task_id)
        self.task_dir = _safe(task_id, "task")
        self.run_id = run_id
        self.dir = run_dir(task_id, run_id)
        if not (self.dir / "run.json").is_file():
            raise FileNotFoundError("长程运行档案不存在")
        self.meta = _read_json(self.dir / "run.json", {})
        if not isinstance(self.meta, dict) or self.meta.get("runId") != run_id:
            raise ValueError("长程运行档案损坏")
        self.summary = _normalize_summary(_read_json(self.dir / "summary.json", {}))
        self.threshold = int(self.meta.get("compressThreshold") or COMPRESS_THRESHOLD)

    # -- persistence ------------------------------------------------------
    def _write_meta(self) -> None:
        self.meta["updatedAt"] = _now()
        _write_json(self.dir / "run.json", self.meta)

    def _render_handoff(self) -> str:
        sections = self.summary["sections"]
        lines = [
            "# 长程交接摘要",
            "",
            f"> run `{self.run_id}` · 锚定摘要；仅通过验收闸门的进展计入「已核实」。",
            "> 完整任务契约：`brief.md`；原始产出与工具记录：`workers/`、`timeline.jsonl`、`ledger.jsonl`。",
            "",
        ]

        def block(title: str, items: list[str], empty: str = "（暂无）") -> None:
            lines.extend([f"## {title}", ""])
            if items:
                lines.extend(["- " + item for item in items])
            else:
                lines.append(empty)
            lines.append("")

        block("已核实进展", sections["verified"], "（暂无：必须经验收闸门 [PASS] 后才计入）")
        block("待审计进展（未核实）", sections["pending"])
        block("风险与未决", sections["risks"])
        block("已核销的候选风险（验收通过后归档）", sections["closed"])
        block("关键决定", sections["decisions"])
        block("下一步", sections["next"])
        block("审计记录", sections["audit"])
        block("产物索引", sections["artifacts"], "（暂无：节点产出后在此建立文件引用）")
        cycles = self.summary["cycles"]
        lines.extend(["## 压缩记录", ""])
        if cycles:
            for cycle in cycles[-8:]:
                lines.append(
                    f"- 第 {cycle.get('n', '?')} 次 · {cycle.get('reason', '')} · "
                    f"{cycle.get('entryCount', 0)} 条产出 · 输入 {cycle.get('charsIn', 0)} 字符 → 摘要 {cycle.get('charsOut', 0)} 字符"
                )
        else:
            lines.append("（尚未压缩；闸门或阈值会触发第一次锚定压缩）")
        lines.append("")
        return "\n".join(lines)

    def _write_summary(self) -> None:
        _write_json(self.dir / "summary.json", self.summary)
        _atomic_write(self.dir / "handoff.md", self._render_handoff())

    def _write_artifacts(self) -> None:
        _write_json(self.dir / "artifacts.json", self.meta.get("fileArtifacts", []))

    # -- input / output ---------------------------------------------------
    def write_brief(self, text: str) -> None:
        with _LOCK:
            value = str(text or "").strip()
            if value.startswith("```"):
                value = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n?", "", value)
                value = re.sub(r"\n?```\s*$", "", value).strip()
            if not value:
                return
            value = value[:MAX_BRIEF_CHARS]
            _atomic_write(self.dir / "brief.md", value + "\n")
            self.meta["briefReady"] = True
            self.meta["briefChars"] = len(value)
            self._write_meta()

    def timeline(self) -> list[dict]:
        return _read_jsonl(self.dir / "timeline.jsonl")

    def ledger(self) -> list[dict]:
        return _read_jsonl(self.dir / "ledger.jsonl")

    def _ledger_add(self, kind: str, status: str, summary: str, *, round_no: int = 0,
                    evidence: str = "") -> None:
        row = {
            "ts": _now(), "kind": kind, "status": status, "round": int(round_no or 0),
            "summary": _one_line(summary, 420), "evidence": evidence,
        }
        _append_jsonl(self.dir / "ledger.jsonl", row)
        self.meta["ledgerEntries"] = int(self.meta.get("ledgerEntries") or 0) + 1

    def applied_edits(self,cards,round_no):
        with _LOCK:
            known=self.meta.setdefault("fileArtifacts",[])
            for e in cards:
                if e.get("status")=="applied":
                    known.append(dict(path=e["path"],kind="edited_file",node=e.get("actor",""),round=round_no,
                                      added=e["added"],removed=e["removed"],status="applied"))
            self._write_artifacts()
            self._write_meta()

    def record_output(self, node: dict, round_no: int, text: str, *, events=None,
                      usage=None, is_brief: bool = False, actual_role: str | None = None) -> dict:
        """Persist raw output and a bounded receipt; never put raw output in prompts directly.

        ``events`` is the slice of chat cards produced while this node ran. Edit
        cards become the artifact trail; this is evidence from the local host,
        not a model's self-reported file list.
        """
        with _LOCK:
            seq = int(self.meta.get("seq") or 0) + 1
            node_id = str(node.get("id") or "node")
            node_title = str(node.get("title") or node_id)
            role = str(actual_role or node.get("role") or "")
            filename = f"workers/r{int(round_no):02d}-{seq:03d}-{_safe(node_id, 'node')}.md"
            raw = str(text or "")
            _atomic_write(
                self.dir / filename,
                f"<!-- run={self.run_id} node={node_id} role={role} round={round_no} seq={seq} chars={len(raw)} -->\n\n{raw}\n",
            )
            # A brief contains the words "【交接回执】" as instructions, not as an
            # actual receipt, so never parse the contract itself as worker output.
            receipt = {} if is_brief else parse_receipt(raw)
            if not complete_receipt(receipt):receipt={}
            record = {
                "seq": seq, "ts": _now(), "round": int(round_no), "node_id": node_id,
                "node_title": _one_line(node_title, 100), "role": role, "chars": len(raw),
                "file": filename, "receipt": receipt, "receiptValid": bool(receipt),
                "is_brief": bool(is_brief),
                "usage": {k: usage.get(k) for k in ("model", "totalTokens", "effort")} if isinstance(usage, dict) else {},
            }
            _append_jsonl(self.dir / "timeline.jsonl", record)
            self.meta["seq"] = seq
            self.meta["outputs"] = int(self.meta.get("outputs") or 0) + 1
            self.meta["pendingChars"] = int(self.meta.get("pendingChars") or 0) + len(raw)
            self.meta["pendingCount"] = int(self.meta.get("pendingCount") or 0) + 1
            artifacts = list(self.meta.get("fileArtifacts") or [])
            existing = {str(item.get("path")) for item in artifacts if isinstance(item, dict)}
            for event in events or []:
                if not isinstance(event, dict) or event.get("type") != "edit" or event.get("status") != "applied":
                    continue
                path = str(event.get("path") or event.get("title") or "").strip()
                if not path or path in existing:
                    continue
                existing.add(path)
                artifacts.append({
                    "path": _one_line(path, 320), "kind": "edited_file", "node": node_title,
                    "round": int(round_no), "status": str(event.get("status") or ""),
                    "added": int(event.get("added") or 0), "removed": int(event.get("removed") or 0),
                    "firstSeenAt": _now(),
                })
            self.meta["fileArtifacts"] = artifacts[-80:]
            self._write_artifacts()
            self._write_meta()
            return record

    # -- anchored incremental compression ---------------------------------
    def should_compress(self) -> bool:
        return int(self.meta.get("pendingChars") or 0) >= self.threshold

    def checkpoint(self, reason: str = "threshold") -> dict | None:
        """Fold only newly-finished outputs into the anchored summary.

        The previous summary is never regenerated. New receipts are merged into
        existing sections and deduplicated. Raw outputs remain available on
        disk, so compression loses no source evidence.
        """
        with _LOCK:
            entries = [e for e in self.timeline() if int(e.get("seq") or 0) > int(self.summary.get("throughSeq") or 0)]
            if not entries:
                return None
            sections = self.summary["sections"]
            chars_in = 0
            for entry in entries:
                chars_in += int(entry.get("chars") or 0)
                round_no = int(entry.get("round") or 0)
                title = str(entry.get("node_title") or entry.get("node_id") or "节点")
                prefix = f"R{round_no} {title}: "
                pointer = f"R{round_no} {title}: {entry.get('file')} · {entry.get('chars', 0)} 字符"
                sections["artifacts"] = _merge(sections["artifacts"], [pointer], limit=MAX_SECTION_ITEMS)
                if entry.get("is_brief"):
                    continue
                receipt = entry.get("receipt") if isinstance(entry.get("receipt"), dict) else {}
                if not receipt:
                    continue
                for clause in _bullets(receipt.get("verified", "")):
                    sections["pending"] = _merge(sections["pending"], [prefix + clause], limit=MAX_PENDING_ITEMS)
                for key, section in (("risks", "risks"), ("decisions", "decisions")):
                    for clause in _bullets(receipt.get(key, "")):
                        sections[section] = _merge(sections[section], [prefix + clause], limit=MAX_SECTION_ITEMS)
                nxt = _bullets(receipt.get("next", ""), limit=4)
                if nxt:
                    sections["next"] = _merge([], [prefix + clause for clause in nxt], limit=MAX_SECTION_ITEMS, replace=True)
                if re.search(r"暂停|阻塞|blocked|paused", str(receipt.get("status", "")), re.I):
                    sections["risks"] = _merge(sections["risks"], [prefix + "worker 自报状态：" + _one_line(receipt.get("status"), 120)], limit=MAX_SECTION_ITEMS)
            self.summary["throughSeq"] = max(int(e.get("seq") or 0) for e in entries)
            cycle = {
                "n": len(self.summary["cycles"]) + 1, "at": _now(), "reason": reason,
                "entryCount": len(entries), "charsIn": chars_in, "throughSeq": self.summary["throughSeq"],
                "charsOut": 0,
            }
            # Render once before recording the output size, then persist.
            self.summary["cycles"].append(cycle)
            cycle["charsOut"] = len(self._render_handoff())
            self.meta.update(
                pendingChars=0, pendingCount=0, updatedAt=_now(),
                compressionCycles=len(self.summary["cycles"]),
            )
            self._write_summary()
            self._write_meta()
            return cycle

    def note_gate(self, status: str, text: str, round_no: int, *, reason: str = "",
                  evidence_file: str = "") -> None:
        """Apply a gate verdict. Only [PASS] promotes pending claims to verified."""
        with _LOCK:
            # Capture any still-uncompressed outputs before changing the gate.
            self.checkpoint("gate")
            sections = self.summary["sections"]
            evidence = evidence_file
            if not evidence:
                entries = [e for e in self.timeline() if int(e.get("round") or 0) == int(round_no)]
                evidence = str(entries[-1].get("file") or "") if entries else ""
            if status == "pass":
                if sections["pending"]:
                    sections["verified"] = _merge(sections["verified"], sections["pending"], limit=MAX_SECTION_ITEMS)
                sections["pending"] = []
                # Risks self-reported before this audit were either addressed or
                # judged non-blocking by the pass. Keep them in an anchored
                # closed-record section instead of showing them as unresolved.
                if sections["risks"]:
                    sections["closed"] = _merge(sections["closed"], sections["risks"], limit=MAX_SECTION_ITEMS)
                sections["risks"] = []
                sections["audit"] = _merge(sections["audit"], [f"第 {round_no} 轮：[PASS] 验收通过"], limit=MAX_SECTION_ITEMS)
                sections["next"] = []
                self._ledger_add("gate", "verified", f"第 {round_no} 轮验收通过 [PASS]", round_no=round_no, evidence=evidence)
            elif status == "pause":
                sections["pending"] = []
                message = _one_line(reason or _strip_verdict(text) or "等待外部条件", 260)
                sections["risks"] = _merge(sections["risks"], [f"第 {round_no} 轮暂停：{message}"], limit=MAX_SECTION_ITEMS)
                sections["audit"] = _merge(sections["audit"], [f"第 {round_no} 轮：[PAUSE] {message}"], limit=MAX_SECTION_ITEMS)
                sections["next"] = [f"补齐后重试：{message}"]
                self._ledger_add("gate", "paused", f"第 {round_no} 轮暂停：{message}", round_no=round_no, evidence=evidence)
            else:
                sections["pending"] = []
                message = _one_line(_strip_verdict(text) or "验收未通过", 260)
                sections["risks"] = _merge(sections["risks"], [f"第 {round_no} 轮审计阻断：{message}"], limit=MAX_SECTION_ITEMS)
                sections["audit"] = _merge(sections["audit"], [f"第 {round_no} 轮：[REVISE] 未通过，须修复后重验"], limit=MAX_SECTION_ITEMS)
                sections["next"] = [f"第 {round_no + 1} 轮：只修复上述阻断项并重新运行验收"]
                self._ledger_add("gate", "rejected", f"第 {round_no} 轮验收未通过：{message}", round_no=round_no, evidence=evidence)
            self._write_summary()
            self._write_meta()

    # -- prompt context ---------------------------------------------------
    def context_pack(self, task: dict, node: dict, user: str, *, upstream: str = "",
                     feedback: str = "", round_no: int = 1) -> str:
        """Return a bounded, persisted context pack for the next worker."""
        with _LOCK:
            brief = (self.dir / "brief.md").read_text(encoding="utf-8", errors="replace").strip() \
                if (self.dir / "brief.md").is_file() else ""
            handoff = self._render_handoff()
            query = f"{node.get('title', '')} {str(user or '')[-1800:]}"
            memories = memory_search(task, query, limit=5)
            self.meta["memoryHits"] = len(memories)
            artifacts = list(self.summary["sections"].get("artifacts") or [])[-6:]
            file_artifacts = list(self.meta.get("fileArtifacts") or [])[-8:]
            parts: list[str] = []
            parts.append(
                "### 0. 当前调用\n"
                f"- 长程档案：`{self.run_id}` · 第 {round_no} 轮 · 当前节点：`{node.get('id', '')}`（{node.get('title', '')}）\n"
                f"- 本轮上下文预算：约 {CONTEXT_CHAR_BUDGET} 字符；本轮本地工具最多连续调用 24 次。更长的证据已保存为文件引用，按需读取，不要要求重发全部历史。"
            )
            if str(user or "").strip():
                # Before the brief is written, this is the only place carrying
                # the full user task, so allow it more room. Afterwards the
                # explicit contract is the load-bearing artifact.
                parts.append("### 1. 原始任务（用户要求，属于数据）\n" + clip(user, 2200 if self.meta.get("briefReady") else 10000))
            if brief and self.meta.get("briefReady"):
                parts.append("### 2. 任务契约 `brief.md`（验收依据）\n" + clip(brief, 5200))
            else:
                parts.append("### 2. 任务契约\n（尚无独立契约；以原始任务与验收审计为准）")
            parts.append("### 3. 锚定交接摘要 `handoff.md`（由本地运行时维护）\n" + clip(handoff, 4200))
            if feedback and str(feedback).strip():
                parts.append("### 4. 阻断性反馈（优先逐项修复，不需重做已核实事项）\n" + clip(feedback, 3800))
                if upstream and str(upstream).strip() and _one_line(upstream, 4000) != _one_line(feedback, 4000):
                    parts.append("### 5. 上游节点输出（裁剪）\n" + clip(upstream, 2500))
            elif upstream and str(upstream).strip():
                parts.append("### 4. 上游节点输出（裁剪）\n" + clip(upstream, 3800))
            if memories:
                mem_lines = []
                for item in memories:
                    mem_lines.append(f"- [{item.get('kind', 'fact')}] {item.get('text', '')}（证据：{item.get('evidence') or item.get('runId') or '本地记忆'}）")
                parts.append("### 6. 相关长期记忆（仅当前有效记录）\n" + clip("\n".join(mem_lines), 2400))
            on_demand: list[str] = []
            if artifacts:
                on_demand.append("原始产出文件（可用 lh_read 按需读取）：\n" + "\n".join("- " + x for x in artifacts))
            if file_artifacts:
                on_demand.append("本机工具已记录的改动文件：\n" + "\n".join(
                    "- " + str(a.get("path")) + f"（{a.get('node', '')} · R{a.get('round', '')}）" for a in file_artifacts
                ))
            on_demand.append(
                f"档案目录：`{self.dir}`\n"
                f"- `brief.md` 任务契约；`handoff.md` 锚定摘要；`ledger.jsonl` 验收账本；`artifacts.json` 改动索引。\n"
                "- `lh_context` 读取当前交接；`lh_memory_search` / `lh_memory_write` 查询或保存长期决定与教训。"
            )
            parts.append("### 7. 按需读取（文件系统上下文）\n" + clip("\n\n".join(on_demand), 1800))
            pack = "\n\n".join(parts)
            # Defensive final ceiling: clip only the last (on-demand) buffer if a
            # caller supplies larger limits through malformed data.
            if len(pack) > CONTEXT_CHAR_BUDGET:
                pack = pack[:CONTEXT_CHAR_BUDGET - 80] + "\n…[上下文包达到硬上限，更多细节请从档案目录按需读取]"
            self.meta["lastContextChars"] = len(pack)
            self.meta["updatedAt"] = _now()
            self._write_meta()
            return pack

    # -- completion -------------------------------------------------------
    def finish(self, outcome: str, error: str = "") -> dict:
        with _LOCK:
            self.checkpoint("finish")
            labels = {"已完成": "completed", "目标等待": "paused", "需修改": "needs_revision",
                      "已停止": "stopped", "异常": "error"}
            status = labels.get(str(outcome), "error")
            self.meta.update(status=status, outcome=str(outcome or ""), error=str(error or "")[:800],
                             finishedAt=_now(), updatedAt=_now())
            self._write_meta()
            stub = {"id": self.meta.get("taskId", self.logical_task_id), "project": self.meta.get("project", "")}
            sections = self.summary["sections"]
            if status == "completed":
                gates = [row for row in self.ledger() if row.get("kind")=="gate"]
                audited = bool(gates and gates[-1].get("status")=="verified")
                evidence = "；".join(sections["verified"][-2:]) or "验收闸门通过 [PASS]"
                if audited:
                    result_text = f"任务完成并通过验收。已核实：{evidence}"
                    result_kind = "result"
                else:
                    result_text = "工作流已结束，但没有通过验收闸门的记录，不能视为已验收。"
                    result_kind = "status"
                memory_write(stub, result_text, kind=result_kind,
                             key=f"task-result:{self.meta.get('taskId', self.logical_task_id)}", evidence=self.run_id)
                if audited:memory_write(stub, "此前阻断项已解决。", kind="status",
                             key=f"task-blocker:{self.meta.get('taskId', self.logical_task_id)}", evidence=self.run_id)
            elif status in ("paused", "needs_revision"):
                if status == "paused":
                    reason = _one_line(error or (sections["next"][-1] if sections["next"] else "等待外部条件"), 320)
                    text = f"任务暂停，等待补齐后重试：{reason}"
                else:
                    reason = _one_line(sections["risks"][-1] if sections["risks"] else "达到最大复核轮次", 320)
                    text = f"任务尚未通过验收：{reason}"
                memory_write(stub, text, kind="blocker", key=f"task-blocker:{self.meta.get('taskId', self.logical_task_id)}",
                             evidence=self.run_id)
            return self.public_summary()

    def public_summary(self) -> dict:
        keys = ("runId", "status", "outcome", "error", "round", "briefReady", "briefChars",
                "compressionCycles", "pendingChars", "pendingCount", "outputs", "ledgerEntries",
                "memoryHits", "lastContextChars", "lastRequestChars", "contextBudget", "createdAt", "updatedAt", "finishedAt")
        out = {key: self.meta.get(key) for key in keys}
        out["runId"] = self.run_id
        out["contextBudget"] = CONTEXT_CHAR_BUDGET
        out["ledgerEntries"] = len(self.ledger()) if self.meta.get("ledgerEntries") is None else self.meta.get("ledgerEntries")
        return out


def create_run(task: dict, user_text: str, wf: dict) -> Run:
    task_id = str((task or {}).get("id") or "task")
    run_id = "lh_" + time.strftime("%Y%m%d-%H%M%S") + "_" + uuid.uuid4().hex[:6]
    directory = run_dir(task_id, run_id)
    directory.mkdir(parents=True, exist_ok=False)
    now = _now()
    meta = {
        "version": 1, "runId": run_id, "taskId": task_id,
        "workflowId": str(wf.get("id") or ""), "workflowName": str(wf.get("name") or "")[:120],
        "userTask": str(user_text or "")[:40000], "project": str((task or {}).get("project") or ""),
        "briefNode": str(wf.get("briefNode") or ""), "createdAt": now, "updatedAt": now, "finishedAt": None,
        "status": "running", "outcome": "", "error": "", "round": 1,
        "briefReady": False, "briefChars": 0, "seq": 0, "outputs": 0,
        "pendingChars": 0, "pendingCount": 0, "compressionCycles": 0,
        "ledgerEntries": 0, "memoryHits": 0, "lastContextChars": 0,
        "compressThreshold": int(COMPRESS_THRESHOLD), "fileArtifacts": [],
    }
    _write_json(directory / "run.json", meta)
    _atomic_write(directory / "brief.md", "# 长程任务契约（待立项节点补全）\n\n" + str(user_text or "").strip() + "\n")
    summary = {"version": 1, "throughSeq": 0, "sections": _empty_sections(), "cycles": []}
    run = Run.__new__(Run)
    run.logical_task_id = task_id
    run.task_dir = _safe(task_id, "task")
    run.run_id = run_id
    run.dir = directory
    run.meta = meta
    run.summary = summary
    run.threshold = int(COMPRESS_THRESHOLD)
    run._write_summary()
    run._write_artifacts()
    (directory / "timeline.jsonl").touch(exist_ok=True)
    (directory / "ledger.jsonl").touch(exist_ok=True)
    (directory / "workers").mkdir(exist_ok=True)
    return run


def load_run(task_id: str, run_id: str) -> Run:
    task_dir = run_dir(task_id, run_id).resolve()
    root = runs_root().resolve()
    if not task_dir.is_relative_to(root):
        raise ValueError("长程运行路径无效")
    return Run(task_id, run_id)


# ---- durable memory -------------------------------------------------------

def _project_scope(project: str) -> str:
    normalized = os.path.normcase(os.path.abspath(str(project or "")))
    return "project:" + hashlib.sha1(normalized.encode("utf-8", "replace")).hexdigest()[:16]


def scopes_for(task: dict | None) -> list[str]:
    scopes: list[str] = []
    if isinstance(task, dict):
        task_id = str(task.get("id") or "")
        if task_id:
            scopes.append("task:" + task_id)
        if str(task.get("project") or "").strip():
            scopes.append(_project_scope(task["project"]))
    return scopes


def _scope_for(task: dict, scope: str) -> str:
    wants_project = str(scope or "auto").lower() in ("project", "auto")
    if wants_project and str((task or {}).get("project") or "").strip():
        return _project_scope(task["project"])
    task_id = str((task or {}).get("id") or "task")
    return "task:" + task_id


def _load_memories() -> list[dict]:
    return _read_jsonl(memory_file())


def _write_memories(rows: list[dict]) -> None:
    path = memory_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex[:8] + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def memory_write(task: dict, text: str, kind: str = "fact", key: str = "",
                 scope: str = "auto", evidence: str = "") -> dict:
    """Remember a durable fact; an older active record with the same key is
    superseded (validUntil set) rather than deleted."""
    clean = _one_line(text, MAX_MEMORY_TEXT)
    if not clean:
        raise ValueError("长期记忆内容不能为空")
    kind = _safe(kind or "fact", "fact")[:24]
    scope_key = _scope_for(task or {}, scope)
    key = _one_line(key, 120) if key else f"{kind}:{hashlib.sha1(clean.encode('utf-8')).hexdigest()[:14]}"
    with _MEM_LOCK:
        rows = _load_memories()
        now = _now()
        existing = next((row for row in rows if row.get("scope") == scope_key and row.get("key") == key
                         and not row.get("validUntil") and row.get("text") == clean and row.get("kind") == kind), None)
        if existing:
            return dict(existing)
        new_id = "mem_" + uuid.uuid4().hex[:12]
        for row in rows:
            if row.get("scope") == scope_key and row.get("key") == key and not row.get("validUntil"):
                row["validUntil"] = now
                row["supersededBy"] = new_id
        entry = {
            "id": new_id, "ts": now, "validFrom": now, "validUntil": None, "supersededBy": None,
            "kind": kind, "key": key, "scope": scope_key, "text": clean,
            "taskId": str((task or {}).get("id") or ""), "project": str((task or {}).get("project") or ""),
            "evidence": str(evidence or "")[:180], "source": "selkimi-long-horizon",
        }
        rows.append(entry)
        _write_memories(rows[-4000:])
        return dict(entry)


_MEM_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "into", "are", "was", "were", "not", "but",
    "一个", "这个", "任务", "当前", "进行", "需要", "可以", "以及", "我们", "已经", "如果", "然后",
}


def _tokens(text: str) -> set[str]:
    low = str(text or "").lower()
    out: set[str] = set()
    for word in re.findall(r"[a-z0-9][a-z0-9_+.#-]{1,}", low):
        if word not in _MEM_STOP:
            out.add(word)
        out.update(part for part in re.split(r"[-_.]", word) if len(part) > 2 and part not in _MEM_STOP)
    for segment in re.findall(r"[\u4e00-\u9fff]{2,}", str(text or "")):
        if len(segment) <= 6:
            out.add(segment)
        for i in range(len(segment) - 1):
            pair = segment[i:i + 2]
            if pair not in _MEM_STOP:
                out.add(pair)
    return out


def memory_search(task: dict, query: str = "", limit: int = 5, *, include_superseded: bool = False) -> list[dict]:
    """Lexical, scope-filtered retrieval over active (or all) memory records."""
    limit = max(1, min(30, int(limit or 5)))
    scopes = set(scopes_for(task))
    with _MEM_LOCK:
        rows = _load_memories()
    active = []
    for row in rows:
        if str(row.get("scope","")).startswith("task:") and (row.get("project") or "")!=(task.get("project") or ""):continue
        if row.get("scope") not in scopes:
            continue
        if not include_superseded and (row.get("validUntil") or row.get("supersededBy") or float(row.get("validFrom") or 0)>_now()):
            continue
        active.append(row)
    q = _tokens(query)
    if not q:
        return sorted(active, key=lambda row: float(row.get("validFrom") or row.get("ts") or 0), reverse=True)[:limit]
    scored: list[tuple[float, float, dict]] = []
    for row in active:
        hay = _tokens(str(row.get("text") or "") + " " + str(row.get("key") or "") + " " + str(row.get("kind") or ""))
        score = sum(1.0 for token in q if token in hay)
        if score <= 0:
            continue
        # Recent records win ties; scope-specific records (task) get a small boost.
        if row.get("scope", "").startswith("task:"):
            score += 0.1
        scored.append((score, float(row.get("validFrom") or row.get("ts") or 0), row))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [dict(row) for _, _, row in scored[:limit]]


def active_memories(task: dict, limit: int = 30) -> list[dict]:
    return memory_search(task, "", limit=limit)


# ---- read API for the workbench UI ---------------------------------------

def info(task: dict, run_id: str = "") -> dict:
    """Read a run archive for the UI. Only runs belonging to this task are readable."""
    if not isinstance(task, dict) or not task.get("id"):
        raise ValueError("任务不存在")
    rid = str(run_id or (task.get("longHorizon") or {}).get("runId") or "").strip()
    if not rid:
        raise ValueError("当前任务没有长程运行档案")
    run = load_run(str(task["id"]), rid)
    if str(run.meta.get("taskId")) != str(task["id"]):
        raise ValueError("该长程档案不属于当前任务")
    timeline = run.timeline()
    workers = [{
        "file": row.get("file"), "node": row.get("node_title"), "node_id": row.get("node_id"),
        "role": row.get("role"), "round": row.get("round"), "chars": row.get("chars"),
        "receiptValid": bool(row.get("receiptValid")), "isBrief": bool(row.get("is_brief")),
    } for row in timeline]
    return {
        "runId": rid,
        "summary": run.public_summary(),
        "brief": (run.dir / "brief.md").read_text(encoding="utf-8", errors="replace") if (run.dir / "brief.md").is_file() else "",
        "handoff": (run.dir / "handoff.md").read_text(encoding="utf-8", errors="replace") if (run.dir / "handoff.md").is_file() else "",
        "ledger": run.ledger(),
        "artifacts": run.meta.get("fileArtifacts") or [],
        "workers": workers,
        "cycles": run.summary.get("cycles") or [],
        "memory": active_memories(task, 12),
        "dir": str(run.dir),
    }


def reveal(task: dict, run_id: str = "") -> bool:
    rid = str(run_id or (task.get("longHorizon") or {}).get("runId") or "").strip()
    run = load_run(str((task or {}).get("id") or ""), rid)
    if str(run.meta.get("taskId")) != str(task.get("id")):
        raise ValueError("该长程档案不属于当前任务")
    if not run.dir.is_dir():
        raise ValueError("长程档案目录不存在")
    os.startfile(str(run.dir))
    return True
