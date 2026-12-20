"""Mid-run user steering ("插话") for Selkimi.

The UI can append a short user instruction while a task is running.  Items wait
in ``task["steerQueue"]`` until a model call reaches its next safe boundary
(before the next request or right after a final answer).  At that boundary the
instruction is moved to ``task["steerDeliveredItems"]`` and injected into the
model prompt, so the running task adjusts without being cancelled.

Queue and delivered items are deliberately kept out of ``task["messages"]``
while a run is active.  Existing engine code updates message slots such as
``messages[-1]`` with intermediate status text; inserting a user message there
mid-run would let a status update overwrite the interjection (or make the code
treat it as a brand-new task).  The worker merges delivered items into the
visible history when the current run settles.  This mirrors DSH's durable
steering inbox: pending -> claimed -> ordinary transcript message.
"""
from __future__ import annotations

import threading
import time
import uuid

LOCK = threading.RLock()
MAX_PENDING = 16
MAX_TEXT = 20000
STANDING_TAIL = 8


def pending(task):
    """Return a snapshot of the not-yet-delivered user interjections."""
    if not isinstance(task, dict):
        return []
    with LOCK:
        return [dict(item) for item in (task.get("steerQueue") or [])]


def delivered(task):
    """Return a snapshot of interjections already claimed by a model step."""
    if not isinstance(task, dict):
        return []
    with LOCK:
        return [dict(item) for item in (task.get("steerDeliveredItems") or [])]


def enqueue(task, text):
    """Queue one interjection for the next model step. Never wakes/cancels."""
    if not isinstance(task, dict):
        raise ValueError("任务不存在")
    text = str(text or "").strip()
    if not text:
        raise ValueError("请先输入要插话的内容")
    if len(text) > MAX_TEXT:
        raise ValueError("插话内容过长（最多 " + str(MAX_TEXT) + " 字）")
    with LOCK:
        queue = task.setdefault("steerQueue", [])
        if not isinstance(queue, list):
            queue = task["steerQueue"] = []
        if len(queue) >= MAX_PENDING:
            raise ValueError("待送达的插话已达上限（" + str(MAX_PENDING) + " 条），请等待下一步接收")
        item = {"id": uuid.uuid4().hex[:12], "text": text, "at": time.time()}
        queue.append(item)
        return dict(item)


def take(task):
    """Atomically take every currently pending item off the queue."""
    if not isinstance(task, dict):
        return []
    with LOCK:
        queue = task.get("steerQueue")
        if not isinstance(queue, list) or not queue:
            return []
        items = [dict(item) for item in queue]
        queue.clear()
        return items


def prompt_block(items):
    """Format claimed items as a high-priority instruction for the model."""
    if not items:
        return ""
    lines = [
        "【用户中途插话｜新的用户指示，优先级最高】",
        "用户在你执行任务期间追加了以下要求。不要停止或重启任务，也不要丢弃已经完成的工作；"
        "从现在这个步骤起立刻调整计划与输出，并在后续工具调用和最终答复中落实。"
        "若与之前的要求冲突，以这里最新的插话为准。",
    ]
    for index, item in enumerate(items, 1):
        text = str(item.get("text") or "").strip()
        if text:
            lines.append(str(index) + ". " + text)
    return "\n".join(lines)


def claim(task):
    """Give every pending item to the current model step exactly once.

    Returns the high-priority prompt block (or "" when nothing is pending).
    Claimed items stay in ``steerDeliveredItems`` until the worker merges them
    into the transcript at the end of the run; they are not lost if a later
    step or tool call happens.
    """
    if not isinstance(task, dict):
        return ""
    with LOCK:
        items = take(task)
        if not items:
            return ""
        # If a model bubble is currently streaming, remember its slot so the
        # transcript can place the user's interjection before that continuing
        # answer after the run settles (instead of after an answer that already
        # followed the new instruction).
        messages = task.get("messages") or []
        anchor = len(messages) - 1 if messages and isinstance(messages[-1], dict) and messages[-1].get("partial") else None
        history = task.setdefault("steerDeliveredItems", [])
        if not isinstance(history, list):
            history = task["steerDeliveredItems"] = []
        for item in items:
            out = dict(item)
            out["deliveredAt"] = time.time()
            if anchor is not None:
                out["anchor_index"] = anchor
            history.append(out)
        task["steerDelivered"] = int(task.get("steerDelivered") or 0) + len(items)
        return prompt_block(items)


def delivered_block(task, tail=STANDING_TAIL):
    """Standing reminder included in every later model call of the same run."""
    items = delivered(task)
    if not items:
        return ""
    items = items[-max(1, int(tail)):]
    lines = ["【本任务已经收到的用户中途插话（仍然有效，须继续遵守）】"]
    for index, item in enumerate(items, 1):
        text = str(item.get("text") or "").strip()
        if text:
            lines.append(str(index) + ". " + text)
    return "\n".join(lines)


def merge_into_messages(task):
    """Move delivered interjections into the transcript after a run settles."""
    if not isinstance(task, dict):
        return 0
    with LOCK:
        items = task.get("steerDeliveredItems") or []
        if not items:
            return 0
        messages = task.setdefault("messages", [])
        for item in items:
            message = {"who": "我", "text": item.get("text", ""),
                       "at": item.get("at") or time.time(), "steer": True, "delivery":"已带入", "turn":task.get("turn"),"groupProject":task.get("project","")}
            anchor = item.get("anchor_index")
            if isinstance(anchor, int) and 0 <= anchor < len(messages):
                messages.insert(anchor, message)
                # Later delivered items anchored to the same/later slots moved right.
                for later in items:
                    other = later.get("anchor_index")
                    if isinstance(other, int) and other >= anchor and later is not item:
                        later["anchor_index"] = other + 1
            else:
                messages.append(message)
        task["steerDeliveredItems"] = []
        return len(items)


def clear(task):
    """Drop pending, not-yet-delivered items (used by explicit cancel)."""
    if not isinstance(task, dict):
        return []
    with LOCK:
        items = [dict(item) for item in (task.get("steerQueue") or [])]
        task["steerQueue"] = []
        return items


def has_pending(task):
    if not isinstance(task, dict):
        return False
    with LOCK:
        return bool(task.get("steerQueue"))


def count(task):
    if not isinstance(task, dict):
        return 0
    with LOCK:
        queue = task.get("steerQueue") or []
        return len(queue) if isinstance(queue, list) else 0
