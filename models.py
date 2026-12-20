"""Model catalogs, local endpoint permission and inference."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path
import engines
import reasoning
import resources
import vision
import providers

prefs_file = resources.DATA / "model-access.json"
lock = threading.RLock()
try:
    prefs = json.loads(prefs_file.read_text(encoding="utf8"))
except (FileNotFoundError, ValueError):
    prefs = {"allowed":False,"ports":[]}
local = {}
gpts = {}
gpt_efforts = {}
inflight = set()
FLORENCE = "florence-2-base"

def codex_catalog():
    home=engines.codex_home()
    extra={"CODEX_HOME":str(home)} if home else None
    with engines.running([engines.locate(),"app-server","--stdio"],str(resources.DATA),threading.Event(),18,extra_env=extra) as proc:
        def send(n, method, params):
            msg = {"method":method,"params":params}
            if n:msg["id"]=n
            proc.stdin.write((json.dumps(msg)+"\n").encode())
            proc.stdin.flush()
        found = {}
        found_efforts = {}
        send(1,"initialize",{"clientInfo":{"name":"dual_desk","version":"1.0"}})
        for line in proc.stdout:
            event=json.loads(line)
            if "error" in event:raise ValueError("无法读取 Codex 模型目录")
            if event.get("id")==1:
                send(None,"initialized",{})
                send(2,"model/list",{"limit":200})
            if event.get("id")==2:
                page=event["result"]
                for item in page["data"]:
                    efforts=[x["reasoningEffort"] for x in item["supportedReasoningEfforts"]]
                    if "xhigh" in efforts:
                        found[item["model"]]=item["displayName"]
                        found_efforts[item["model"]]=efforts
                if not page.get("nextCursor"):
                    with lock:
                        gpts.clear();gpts.update(found)
                        gpt_efforts.clear();gpt_efforts.update(found_efforts)
                    return found
                send(2,"model/list",{"limit":200,"cursor":page["nextCursor"]})
    raise ValueError("未收到 Codex 模型目录")

def grant(allowed,port=None):
    if not isinstance(allowed,bool):raise ValueError("授权状态无效")
    if port and (not str(port).isdigit() or not 1<=int(port)<=65535):raise ValueError("端口应在 1–65535 之间")
    with lock:
        extra = sorted(set(prefs.get("ports",[])) | ({int(port)} if port else set()))
        tmp=prefs_file.with_suffix(".tmp")
        settings={"allowed":allowed,"ports":extra}
        tmp.write_text(json.dumps(settings),encoding="utf8")
        os.replace(tmp,prefs_file)
        prefs.update(settings)
        if not allowed:
            local.clear()
            for event in inflight:event.set()

def probe(port):
    con = http.client.HTTPConnection("127.0.0.1",port,timeout=1.5)
    try:
        con.request("GET","/v1/models")
        res=con.getresponse()
        if res.status!=200:return {}
        entries=json.loads(res.read(2_000_000))["data"]
        result={}
        for row in entries:
            name=row.get("id")
            if isinstance(name,str) and 0<len(name)<300:
                key=hashlib.sha256(f"{port}/{name}".encode()).hexdigest()[:24]
                result[key]={"label":f"{name} · {port}","name":name,"port":port}
        return result
    except (ValueError,OSError,KeyError,TypeError,http.client.HTTPException):
        return {}
    finally:con.close()

def discover():
    with lock:
        if not prefs["allowed"]:return {}
        ports={11434,1234,8080,8000,5001,1337,3001,9997}|set(prefs["ports"])
    found={}
    with ThreadPoolExecutor(max_workers=12) as pool:
        for group in pool.map(probe,ports):found.update(group)
    if vision.snapshot():found[FLORENCE]={"label":"Florence-2-base · 图片描述 / OCR","name":FLORENCE}
    with lock:
        if prefs["allowed"]:
            local.clear()
            local.update(found)
        return {k:v["label"] for k,v in local.items()}

def options():
    try: available=codex_catalog();error=""
    except Exception:available=dict(gpts);error="Codex 目录暂时无法刷新"
    with lock: cached_efforts=dict(gpt_efforts)
    return {"gpt":available,
            "gptEfforts":{name:[e for e in reasoning.GPT_EFFORTS if e in cached_efforts.get(name,reasoning.GPT_EFFORTS)] for name in available},
            "ds":engines.DS_MODELS,"dsEfforts":list(reasoning.DS_EFFORTS),
            "external":providers.catalog(),
            "local":discover(),"allowed":prefs["allowed"],"error":error}

def gpt_efforts_for(model=None):
    with lock: cached=dict(gpt_efforts)
    if model and cached.get(model):
        return [name for name in reasoning.GPT_EFFORTS if name in cached[model]]
    if model:
        return list(reasoning.GPT_EFFORTS)
    union=set()
    for values in cached.values():union.update(values)
    return [name for name in reasoning.GPT_EFFORTS if not cached or name in union]

def validate(mode,gpt,ds,local_id,gpt_effort="auto",ds_effort="auto"):
    if mode not in ("auto","gpt","ds","local","team","external") or ds not in engines.DS_MODELS:
        raise ValueError("请选择有效的模式和模型")
    if gpt_effort!="auto" and gpt_effort not in reasoning.GPT_EFFORTS:
        raise ValueError("请选择有效的 GPT 思考深度")
    if ds_effort!="auto" and ds_effort not in reasoning.DS_EFFORTS:
        raise ValueError("请选择有效的 DS 思考深度")
    if gpt and gpt not in gpts and gpt not in codex_catalog():raise ValueError("GPT 模型已不在目录中")
    if gpt and gpt_effort!="auto" and gpt_effort not in gpt_efforts_for(gpt):
        raise ValueError("所选 GPT 模型不支持这个思考深度")
    if mode=="local" and (not prefs["allowed"] or local_id not in local):
        raise ValueError("请先授权并选择可用的本机模型")

def infer(key,prompt,stream,cancel,picture=None):
    with lock:
        if not prefs["allowed"]:raise ValueError("请先授权调用本机模型")
    if key not in local:discover()
    with lock:
        if not prefs["allowed"] or key not in local:raise ValueError("本机模型离线或授权已撤回")
        entry=local[key]
        inflight.add(cancel)
    try:
        if key==FLORENCE:
            if not picture:raise ValueError("请先选择图片")
            tag="<OCR>" if any(x in prompt.lower() for x in ("ocr","提取","识字","识别文字","读字")) else "<DETAILED_CAPTION>"
            cmd=[str(Path(sys.executable).with_name("python.exe")),"-X","utf8",str(engines.HERE/"vision.py"),picture,tag]
            with engines.running(cmd,str(engines.HERE),cancel,150) as p:
                out=json.loads(p.stdout.read())
                if "error" in out:raise ValueError(out["error"])
                answer=out["answer"]
                return answer,{"model":entry["name"]}
        return chat(entry,prompt,stream,cancel)
    finally:
        with lock:inflight.discard(cancel)

def chat(entry,prompt,stream,cancel):
    conn=http.client.HTTPConnection("127.0.0.1",entry["port"],timeout=120)
    done=threading.Event()
    def watcher():
        while not done.wait(.2):
            if cancel.is_set():
                if conn.sock:
                    try:conn.sock.shutdown(socket.SHUT_RDWR)
                    except OSError:pass
                return
    threading.Thread(target=watcher,daemon=True).start()
    try:
        payload={"model":entry["name"],"messages":[{"role":"user","content":prompt}],"stream":True}
        conn.request("POST","/v1/chat/completions",json.dumps(payload).encode(),{"Content-Type":"application/json"})
        response=conn.getresponse()
        if response.status!=200:raise ValueError(f"本机模型服务返回 HTTP {response.status}。请检查模型是否支持对话。")
        result=[]
        usage={"model":entry["name"]}
        if "application/json" in response.getheader("Content-Type",""):
            event=json.loads(response.read())
            result.append(event["choices"][0]["message"]["content"])
            usage.update(totalTokens=(event.get("usage") or {}).get("total_tokens",0))
        else:
            for line in response:
                if cancel.is_set():raise engines.Stopped()
                if not line.startswith(b"data:"):continue
                data=line[5:].strip()
                if data==b"[DONE]":break
                event=json.loads(data)
                if event.get("error"):raise ValueError("本机服务报告推理失败")
                if event.get("usage"):usage["totalTokens"]=event["usage"].get("total_tokens",0)
                for choice in event.get("choices",[]):
                    value=choice.get("delta",{}).get("content")
                    if value:result.append(value);stream(value)
        if not result:raise ValueError("本机服务未返回文本")
        return "".join(result),usage
    finally:
        done.set();conn.close()
        if cancel.is_set():raise engines.Stopped()
