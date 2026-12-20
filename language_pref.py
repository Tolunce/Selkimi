"""Persistent UI / model reply language preferences for Tolunce-1.1."""
import json
import os
import time
from pathlib import Path

DEFAULT = {"ui": "zh", "reply": "auto"}
UI_VALUES = ("zh", "en")
REPLY_VALUES = ("auto", "zh", "en")


def _path():
    return Path(os.environ.get("LOCALAPPDATA", "")) / "DualDeskData" / "language.json"


def get():
    out = dict(DEFAULT)
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        if data.get("ui") in UI_VALUES:
            out["ui"] = data["ui"]
        if data.get("reply") in REPLY_VALUES:
            out["reply"] = data["reply"]
    except Exception:
        pass
    return out


def set(ui=None, reply=None):
    cur = get()
    if ui is not None:
        if ui not in UI_VALUES:
            raise ValueError("Unsupported UI language")
        cur["ui"] = ui
    if reply is not None:
        if reply not in REPLY_VALUES:
            raise ValueError("Unsupported reply language")
        cur["reply"] = reply
    cur["updatedAt"] = time.time()
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    return {"ui": cur["ui"], "reply": cur["reply"]}


def directive():
    """Text appended at the model boundary so every GPT/DS child obeys the choice."""
    reply = get()["reply"]
    if reply == "zh":
        return ("\n\n[回复语言 / Reply language]\n用户已选择「中文」。除代码、命令、路径、JSON 字段名、专有名词与原文引用外，"
                "所有面向用户的说明、计划、审查意见和最终答复都必须使用简体中文；"
                "如用户在本轮消息中明确指定另一种回复语言，则以本轮明确要求为准。")
    if reply == "en":
        return ("\n\n[Reply language]\nThe user selected English. Write all user-facing explanations, plans, reviews and final "
                "answers in English. Keep code, commands, file paths, JSON keys, identifiers and verbatim quotations unchanged. "
                "If the user explicitly requests another reply language in this message, follow that message-level request.")
    return ""
