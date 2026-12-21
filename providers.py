"""Optional external LLM providers: Gemini, Claude, Qwen and OpenAI-compatible APIs.

Keys live only in %LOCALAPPDATA%/DualDeskData/providers.json. Nothing here is
sent anywhere except the provider chosen by the user for that call.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import engines
import language_pref

ORDER = ("gemini", "claude", "qwen", "openai")
DEFAULTS = {
    "gemini": {"label": "Gemini", "protocol": "gemini",
               "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
               "models": ["gemini-2.5-pro", "gemini-2.5-flash"]},
    "claude": {"label": "Claude", "protocol": "anthropic",
               "baseUrl": "https://api.anthropic.com",
               "models": ["claude-sonnet-4-5", "claude-opus-4-1", "claude-haiku-4-5"]},
    "qwen": {"label": "Qwen（通义千问）", "protocol": "openai",
             "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
             "models": ["qwen3-max", "qwen-plus", "qwen-flash"]},
    "openai": {"label": "OpenAI 兼容（Kimi / GLM / Grok / DeepSeek API 等）", "protocol": "openai",
               "baseUrl": "", "models": []},
}


def _path():
    return Path(os.environ.get("LOCALAPPDATA", "")) / "DualDeskData" / "providers.json"


def _read():
    data = {}
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except Exception:
        pass
    out = {}
    for pid in ORDER:
        raw = data.get(pid) if isinstance(data.get(pid), dict) else {}
        d = DEFAULTS[pid]
        models = raw.get("models")
        if isinstance(models, str):
            models = [x.strip() for x in re.split(r"[,\n]+", models) if x.strip()]
        if not isinstance(models, list):
            models = list(d["models"])
        out[pid] = {"label": d["label"], "protocol": d["protocol"],
                    "baseUrl": str(raw.get("baseUrl") or d["baseUrl"]).strip(),
                    "models": [str(x).strip() for x in models if str(x).strip()][:40],
                    "apiKey": str(raw.get("apiKey") or "").strip()}
    return out


def _write(cfg):
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def admin():
    """Configuration form view: never returns full API keys."""
    cfg = _read()
    rows = []
    for pid in ORDER:
        c = cfg[pid]
        rows.append({"id": pid, "label": c["label"], "protocol": c["protocol"],
                     "baseUrl": c["baseUrl"], "models": c["models"], "modelsText": "\n".join(c["models"]),
                     "hasKey": bool(c["apiKey"]), "defaultBaseUrl": DEFAULTS[pid]["baseUrl"],
                     "defaultModels": DEFAULTS[pid]["models"]})
    return {"providers": rows}


def save_config(updates):
    if not isinstance(updates, list):
        raise ValueError("配置格式无效")
    cfg = _read()
    for u in updates:
        pid = u.get("id")
        if pid not in ORDER:
            raise ValueError("未知的 API 模型提供方")
        c = cfg[pid]
        base = str(u.get("baseUrl", c["baseUrl"])).strip()
        url=urllib.parse.urlsplit(base)
        if base and (not url.hostname or url.username or url.password or url.query or url.fragment or
                     not (url.scheme=="https" or (url.scheme=="http" and url.hostname in ("127.0.0.1","localhost","::1")))):
            raise ValueError("Base URL 必须是 https:// 或本机 http:// 地址")
        c["baseUrl"] = base
        models = u.get("modelsText", "\n".join(c["models"]))
        c["models"] = [x.strip() for x in re.split(r"[,\n]+", str(models)) if x.strip()][:40]
        if u.get("clearKey"):
            c["apiKey"] = ""
        elif str(u.get("apiKey") or "").strip():
            c["apiKey"] = str(u["apiKey"]).strip()[:5000]
    _write(cfg)
    return admin()


def catalog():
    cfg = _read()
    out = []
    for pid in ORDER:
        c = cfg[pid]
        if not c["apiKey"]:
            continue
        for model in c["models"]:
            out.append({"id": pid + ":" + model, "provider": pid, "model": model,
                        "label": c["label"].split("（")[0] + " · " + model})
    return out


def quota_overview():
    """Public-safe provider availability for the quota window.

    These APIs expose token usage, not a portable remaining-credit endpoint,
    so only configuration state and model counts are reported here.  Never
    return an API key or Base URL from this helper.
    """
    cfg = _read()
    out = []
    for pid in ORDER:
        c = cfg[pid]
        configured = bool(c["apiKey"])
        out.append({"id": pid, "label": c["label"].split("（")[0],
                    "configured": configured,
                    "modelCount": len(c["models"]) if configured else 0})
    return out


def short_label(model_id):
    pid = str(model_id or "").split(":", 1)[0]
    return {"gemini": "Gemini", "claude": "Claude", "qwen": "Qwen", "openai": "API"}.get(pid, "API")


def _entry(model_id):
    if not isinstance(model_id, str) or ":" not in model_id:
        raise ValueError("请先在“API 模型”中配置并选择外部模型")
    pid, model = model_id.split(":", 1)
    if pid not in ORDER or not model:
        raise ValueError("外部模型无效")
    c = _read()[pid]
    if not c["apiKey"]:
        raise ValueError("尚未配置 " + c["label"] + " 的 API Key")
    if not c["baseUrl"]:
        raise ValueError("尚未配置 " + c["label"] + " 的 Base URL")
    if model not in c["models"]:
        raise ValueError("该模型已不在 API 模型设置的模型列表中，请重新选择")
    return pid, model, c


def _post(url, headers, body, cancel, label):
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "Accept": "text/event-stream", **headers})
    try:
        return urllib.request.urlopen(req, timeout=600)
    except urllib.error.HTTPError as exc:
        detail = exc.read(500000).decode("utf-8", "replace")
        try:
            j = json.loads(detail)
            detail = j.get("error", {}).get("message") or j.get("message") or detail
        except Exception:
            pass
        raise ValueError(label + " API 错误 " + str(exc.code) + "：" + str(detail)[:500])
    except urllib.error.URLError as exc:
        raise ValueError(label + " 连接失败：" + str(exc.reason)[:300])


def _events(resp, cancel):
    for raw in resp:
        if cancel.is_set():
            raise engines.Stopped()
        line = raw.decode("utf-8", "replace").strip()
        if not line or line.startswith(":") or line.startswith("event:"):
            continue
        if line.startswith("data:"):
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                yield json.loads(data)
            except Exception:
                continue


def _num(v):
    try:
        return int(v or 0)
    except Exception:
        return 0


def chat(model_id, prompt, stream, cancel, images=None):
    """Stream one completion; returns (text, usage) matching engines.gpt/ds."""
    pid, model, c = _entry(model_id)
    prompt = prompt + language_pref.directive()
    label = c["label"]
    parts = []
    usage_in = usage_out = 0
    base = c["baseUrl"].rstrip("/")
    if c["protocol"] == "gemini":
        url = base + "/models/" + urllib.parse.quote(model, safe="") + ":streamGenerateContent?alt=sse&key=" + urllib.parse.quote(c["apiKey"])
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.3}}
        for u in images or []:
            body["contents"][0]["parts"].append({"inlineData":{"mimeType":"image/png","data":u.split(",",1)[1]}})
        with _post(url, {}, body, cancel, label) as resp:
            for e in _events(resp, cancel):
                if e.get("error"):
                    raise ValueError(label + " API：" + str(e["error"].get("message") or e["error"])[:400])
                for cand in e.get("candidates") or []:
                    for part in ((cand.get("content") or {}).get("parts") or []):
                        t = part.get("text")
                        if t:
                            parts.append(t)
                            stream(t)
                u = e.get("usageMetadata") or {}
                if u:
                    usage_in = _num(u.get("promptTokenCount"))
                    usage_out = _num(u.get("candidatesTokenCount"))
    elif c["protocol"] == "anthropic":
        url = base + "/v1/messages"
        body = {"model": model, "max_tokens": 8192, "stream": True,
                "messages": [{"role": "user", "content": prompt}]}
        if images:
            body["messages"][0]["content"]=[{"type":"text","text":prompt}]+[
                {"type":"image","source":{"type":"base64","media_type":"image/png","data":u.split(",",1)[1]}} for u in images]
        with _post(url, {"x-api-key": c["apiKey"], "anthropic-version": "2023-06-01"}, body, cancel, label) as resp:
            for e in _events(resp, cancel):
                typ = e.get("type")
                if typ == "message_start":
                    usage_in = _num((e.get("message") or {}).get("usage", {}).get("input_tokens"))
                elif typ == "content_block_delta":
                    d = e.get("delta") or {}
                    if d.get("type") == "text_delta" and d.get("text"):
                        parts.append(d["text"])
                        stream(d["text"])
                elif typ == "message_delta":
                    usage_out = _num((e.get("usage") or {}).get("output_tokens"))
                elif typ == "error":
                    raise ValueError(label + " API：" + str((e.get("error") or {}).get("message") or e.get("error"))[:400])
    else:  # OpenAI-compatible: Qwen DashScope, Kimi, GLM, Grok, OpenRouter, DeepSeek API ...
        url = base + "/chat/completions"
        body = {"model": model, "stream": True,
                "messages": [{"role": "user", "content": prompt}]}
        if images:
            body["messages"][0]["content"]=[{"type":"text","text":prompt}]+[
                {"type":"image_url","image_url":{"url":u}} for u in images]
        with _post(url, {"Authorization": "Bearer " + c["apiKey"]}, body, cancel, label) as resp:
            for e in _events(resp, cancel):
                if e.get("error"):
                    err = e["error"]
                    raise ValueError(label + " API：" + str(err.get("message") if isinstance(err, dict) else err)[:400])
                for choice in e.get("choices") or []:
                    delta = choice.get("delta") or {}
                    t = delta.get("content")
                    if isinstance(t, str) and t:
                        parts.append(t)
                        stream(t)
                u = e.get("usage") or {}
                if u:
                    usage_in = _num(u.get("prompt_tokens"))
                    usage_out = _num(u.get("completion_tokens"))
    text = "".join(parts)
    if not text:
        raise ValueError(label + " 未返回文本")
    estimated=not usage_in and not usage_out
    if estimated:
        usage_in = max(1, len(prompt) // 4)
        usage_out = max(1, len(text) // 4)
    return text, {"model": model, "provider": pid, "totalTokens": usage_in + usage_out, "effort": "auto","estimated":estimated}
