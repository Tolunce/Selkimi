"""Local look-and-feel preferences for Selkimi (theme + member avatars).

The shipped default is the modern letter badges and light paper UI.  The
optional classic theme keeps the same warm-white, pine-green coastal look and
uses Selkimi's Longma/Feiyu mascots from the complete mascot pack.  Custom
avatars are DiceBear definitions or small locally stored image files; nothing
is uploaded anywhere.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import time
import uuid
from pathlib import Path

DATA = Path(os.environ.get("LOCALAPPDATA", "")) / "DualDeskData"
FILE = DATA / "appearance.json"
AVATAR_DIR = DATA / "avatars"
THEMES = ("modern", "classic")
AVATAR_KEYS = ("GPT", "DS", "gemini", "claude", "qwen", "openai")
AVATAR_STYLES = ("initials", "lorelei", "adventurer", "funEmoji", "thumbs", "shapes")
MAX_IMAGE_BYTES = 160000


def _default() -> dict:
    return {"version": 1, "theme": "modern", "avatars": {}}


def _valid_file(name: str) -> bool:
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}\.(?:png|jpe?g|webp|gif)", name):
        return False
    return (AVATAR_DIR / name).is_file()


def load() -> dict:
    """Return sanitized preferences; a missing or damaged file means defaults."""
    out = _default()
    try:
        raw = json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return out
    if not isinstance(raw, dict):
        return out
    if raw.get("theme") in THEMES:
        out["theme"] = raw["theme"]
    source = raw.get("avatars") if isinstance(raw.get("avatars"), dict) else {}
    for key in AVATAR_KEYS:
        item = source.get(key)
        if not isinstance(item, dict):
            continue
        if item.get("kind") == "dicebear" and item.get("style") in AVATAR_STYLES:
            seed = " ".join(str(item.get("seed") or "").split())[:80] or key
            background = str(item.get("background") or "").lower().lstrip("#")
            if not re.fullmatch(r"[0-9a-f]{6}", background):
                background = ""
            out["avatars"][key] = {"kind": "dicebear", "style": item["style"],
                                   "seed": seed, "background": background}
        elif item.get("kind") == "image":
            name = str(item.get("file") or "")
            if _valid_file(name):
                out["avatars"][key] = {"kind": "image", "file": name}
    return out


def _decode_upload(data_url) -> tuple[bytes, str]:
    if not isinstance(data_url, str) or len(data_url) > 250000:
        raise ValueError("头像图片过大，请换一张 128×128 以内的小图。")
    match = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=\r\n]+)", data_url)
    if not match:
        raise ValueError("头像仅支持 PNG、JPEG 或 WebP。")
    kind = match.group(1)
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("头像图片编码无效。")
    if not 16 <= len(raw) <= MAX_IMAGE_BYTES:
        raise ValueError("头像图片过大，请换一张更小的图片。")
    valid = ((kind == "png" and raw.startswith(b"\x89PNG\r\n\x1a\n"))
             or (kind == "jpeg" and raw.startswith(b"\xff\xd8\xff"))
             or (kind == "webp" and len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"))
    if not valid:
        raise ValueError("图片内容与格式不符。")
    return raw, {"png": "png", "jpeg": "jpg", "webp": "webp"}[kind]


def _store_image(key: str, data_url) -> str:
    raw, ext = _decode_upload(data_url)
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{key.lower()}-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}.{ext}"
    (AVATAR_DIR / name).write_bytes(raw)
    for old in AVATAR_DIR.glob(f"{key.lower()}-*.*"):
        if old.name != name:
            try:
                old.unlink()
            except OSError:
                pass
    return name


def save(payload: dict) -> dict:
    """Validate and persist, writing uploads under DualDeskData/avatars."""
    if not isinstance(payload, dict):
        raise ValueError("外观设置格式无效")
    theme = payload.get("theme")
    if theme not in THEMES:
        raise ValueError("未知的界面主题")
    source = payload.get("avatars") if isinstance(payload.get("avatars"), dict) else {}
    avatars = {}
    for key in AVATAR_KEYS:
        item = source.get(key)
        if not isinstance(item, dict):
            continue
        kind = item.get("kind")
        if kind == "dicebear":
            style = item.get("style")
            if style not in AVATAR_STYLES:
                raise ValueError("未知的 DiceBear 头像风格")
            seed = " ".join(str(item.get("seed") or "").split())[:80] or key
            background = str(item.get("background") or "").lower().lstrip("#")
            if background and not re.fullmatch(r"[0-9a-f]{6}", background):
                raise ValueError("头像底色无效")
            avatars[key] = {"kind": "dicebear", "style": style, "seed": seed, "background": background}
        elif kind == "image":
            if item.get("dataUrl"):
                name = _store_image(key, item["dataUrl"])
            else:
                name = str(item.get("file") or "")
                if not _valid_file(name):
                    raise ValueError("头像图片不存在，请重新上传")
            avatars[key] = {"kind": "image", "file": name}
        elif kind not in (None, "", "auto"):
            raise ValueError("未知的头像类型")
    doc = {"version": 1, "theme": theme, "avatars": avatars}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    tmp.replace(FILE)
    return load()
