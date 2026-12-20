"""Structured cards interleaved with Tolunce-1 chat messages.

The task's message list stays unchanged (all model/context logic keeps working).
Cards live in task["events"] and the browser sorts messages + events by time.
This mirrors the DSH pattern recovered with REA: a tool/result is a folded
record carrying a summary + optional diff/log payload, rather than raw output
pasted into the transcript.
"""
from __future__ import annotations

import difflib
import time
import uuid

DIFF_MAX = 160000


def _id() -> str:
    return "ev_" + uuid.uuid4().hex[:12]


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def add_log(task: dict, title: str, lines=None, status: str = "ok", **extra) -> dict:
    card = {
        "id": _id(), "type": "log", "at": time.time(),
        "title": str(title)[:100], "status": status,
        "lines": [str(x)[:1200] for x in (lines or []) if str(x).strip()],
    }
    card.update(extra)
    task.setdefault("events", []).append(card)
    return card


def add_edit(task: dict, path: str, before: str | bytes | None, after: str | bytes | None,
             status: str = "pending", title: str | None = None, summary: str = "", **extra) -> dict:
    """Add a folded diff card. Never writes the file — callers only pass previews."""
    old, new = _text(before), _text(after)
    diff_lines = list(difflib.unified_diff(
        old.splitlines(), new.splitlines(),
        fromfile=("/dev/null" if before is None else "a/" + path),
        tofile=("b/" + path),
        lineterm="", n=3,
    ))
    added = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))
    diff = "\n".join(diff_lines)
    if len(diff) > DIFF_MAX:
        diff = diff[:DIFF_MAX] + "\n…（差异过长，已截断显示）"
    card = {
        "id": _id(), "type": "edit", "at": time.time(),
        "title": str(title or ("编辑 " + path))[:100],
        "path": str(path)[:300], "status": status, "summary": str(summary)[:800],
        "added": added, "removed": removed, "diff": diff,
    }
    card.update(extra)
    task.setdefault("events", []).append(card)
    return card


def update(task: dict, event_id: str, **fields) -> dict | None:
    for card in reversed(task.get("events") or []):
        if card.get("id") == event_id:
            card.update(fields)
            return card
    return None


def latest_by_type(task: dict, kind: str, **match):
    for card in reversed(task.get("events") or []):
        if card.get("type") != kind:
            continue
        if all(card.get(k) == v for k, v in match.items()):
            return card
    return None
