"""Portable, standard-library project dispatch. All model I/O belongs to the host."""
import json
import re
from pathlib import Path
from threading import Lock
from concurrent.futures import ThreadPoolExecutor

import adaptive_policy as policy

CONFIG=Path(__file__).with_name("adaptive_dispatch.json")
LOCAL=re.compile(r"local:([0-9]{1,5}):([^\s]{1,150})$")
MODEL=re.compile(r"(?:GPT|DS|(?:openai|gemini|claude|qwen):[^\s]{1,160})$")


def config(path=None):
    data=json.loads((path or CONFIG).read_text(encoding="utf-8-sig"))
    validate(data)
    return data


def validate(data):
    def require(ok):
        if not ok:raise ValueError("分工配置无效，请检查模型、链路、预算和标识符。")
    def short(s,n=80):
        return isinstance(s,str) and 0<len(s.strip())<=n
    require(isinstance(data,dict) and set(data)=={"profiles","chains","budgets","defaultProfile","vision"})
    require(isinstance(data["vision"],list) and all(isinstance(s,str) and LOCAL.fullmatch(s) and 0<int(LOCAL.fullmatch(s)[1])<=65535 for s in data["vision"]))
    for field in ("profiles","chains","budgets"):
        rows=data[field]
        require(isinstance(rows,dict) and 0<len(rows)<=80 and all(re.fullmatch("[a-zA-Z0-9_-]{1,40}",k) for k in rows))
    require(data["defaultProfile"] in data["profiles"] and "auto" not in data["chains"])
    for p in data["profiles"].values():
        require(isinstance(p,dict) and set(p)=={"name","worker","expert"} and short(p["name"]))
        for s in [p["worker"],p["expert"]]:
            require(short(s,180))
            m=LOCAL.fullmatch(s)
            require((m and 0<int(m[1])<=65535) or MODEL.fullmatch(s))
        require(p["worker"].startswith("local:")==p["expert"].startswith("local:"))
    require(set(data["budgets"])==set(policy.PRESETS))
    for b in data["budgets"].values():
        require(isinstance(b,list) and len(b)==5 and short(b[0],16) and all(type(n) is int for n in b[1:]))
        require(1<=b[2]<=b[1]<=64 and 1<=b[3]<=9 and 1<=b[4]<=4)
    for c in data["chains"].values():
        require(isinstance(c,dict) and set(c)=={"name","stages","match","strategy"} and short(c["name"]))
        require(c["strategy"] in ("auto","team","serial","review"))
        for k in ("stages","match"):
            require(isinstance(c[k],list) and len(c[k])<=30 and all(short(x,160) for x in c[k]))
        require(c["stages"])


def options(cfg):
    return dict(defaultProfile=cfg["defaultProfile"],profiles=cfg["profiles"],
                chains={k:c["name"] for k,c in cfg["chains"].items()},
                budgets={k:b[0] for k,b in cfg["budgets"].items()})


def resolve(cfg, text, files=(), *, profile=None, chain="auto", preset="balanced",
            allow_edits=False, remaining=None, ds_available=True):
    key=profile or cfg["defaultProfile"]
    if key not in cfg["profiles"] or preset not in cfg["budgets"]:
        raise ValueError("模型组合或预算已更改，请重新选择。")
    p=cfg["profiles"][key]
    w,e=p["worker"],p["expert"]
    local=w.startswith("local:")
    text=text.split("\n附件：图片识别资料",1)[0]
    pin=policy.model_limit(text)
    if pin=="conflict":raise ValueError("模型限制冲突，未发起请求。")
    if preset=="balanced" and policy.matches(r"省额度|尽量节省|节省调用|少用额度|省调用|省额模式",text):preset="economy"
    if (pin=="none" and not local) or (pin in ("GPT","DS") and pin not in (w,e)):
        raise ValueError("请求限制与模型组合冲突，未调用模型。请切换组合。")
    if chain=="auto":
        query=text.split("\n\x60\x60\x60",1)[0].lower()
        chain=next((k for k,v in cfg["chains"].items() if any(x.lower() in query for x in v["match"])),"auto")
    if chain!="auto" and chain not in cfg["chains"]:raise ValueError("技术链已变更，请重新选择。")
    custom=cfg["chains"].get(chain,{})
    def available(role):
        return ((role!="GPT" or remaining is None or remaining>0) and (role!="DS" or ds_available)
                and (pin not in ("GPT","DS") or role==pin))
    # Internal cost tiers, mapped here before any instruction or model call.
    both=available(w) and available(e)
    def identity(s):
        return (LOCAL.fullmatch(s)[2] if local else s.split(":",1)[-1]).casefold()
    same=identity(w)==identity(e)
    if not available(w) and not available(e):raise ValueError("当前模型组合额度不足或受限，未发起调用。")
    policy_input=policy.route(text,files,allow_edits=allow_edits and not same,
        preset=preset,remaining=(remaining if e=="GPT" else None) if available(e) else 0,
        ds_available=available(w),strategy=custom.get("strategy","auto"),budgets=cfg["budgets"],pin="")
    result=policy_input
    if not both and result["write"]:raise ValueError("暂时没有可独立验收的模型。")
    for field in ("planner","worker","reviewer"):
        result[field]={"GPT":e,"DS":w,"":""}[result[field]]
    if custom:result.update(kind=custom["name"],chain=" → ".join(custom["stages"]))
    if same and result["intent"]:result["reason"]+=" · 两个角色同模型，仅输出建议"
    if pin:result["reason"]+=" · 遵守本轮模型限制"
    result.update(local=local,profile=key,expert=e,chainId=chain,profileName=p["name"])
    if not result["write"] and result["intent"]:
        result["chain"]="仅分析，不改文件 · "+result["chain"]
    result["expertLimit"]=result.pop("gptLimit")
    return result


class Halt(Exception):
    """A safe, visible stop, with no automatic resubmission."""


class Ledger:
    def __init__(self,route):
        self.lock=Lock()
        self.route=route
        self.stats=dict(calls=0,expertCalls=0,chars=0,reportedTokens=0,reportedCalls=0,byModel={})

    def reserve(self,role,prompt,review_due=False):
        with self.lock:
            x=self.stats
            expert=int(role==self.route["expert"])
            if (x["calls"]+1+int(review_due)>self.route["limit"]
                or x["expertCalls"]+expert+int(review_due)>self.route["expertLimit"]):
                raise Halt("达到本轮模型调用上限，已停止，未写入项目。")
            x["calls"]+=1
            x["expertCalls"]+=expert
            x["byModel"][role]=x["byModel"].get(role,0)+1
            x["chars"]+=len(prompt)

    def record(self,usage):
        n=usage.get("totalTokens") or (usage.get("inputTokens",0) or 0)+(usage.get("outputTokens",0) or 0)
        if n and not usage.get("estimated"):
            with self.lock:
                self.stats["reportedTokens"]+=int(n)
                self.stats["reportedCalls"]+=1


def execute(steps,parallel,worker,outputs=None):
    """Host supplies worker(card, direct_upstream_outputs); valid plans only."""
    outputs={} if outputs is None else outputs
    for wave in policy.batches(steps,parallel,outputs):
        def run(sid):
            card=next(x for x in steps if x["id"]==sid)
            return worker(card,{i:outputs[i] for i in card["needs"]})
        if len(wave)==1:
            outputs[wave[0]]=run(wave[0])
        else:
            with ThreadPoolExecutor(max_workers=len(wave)) as pool:
                results=list(pool.map(run,wave))
            outputs.update(zip(wave,results))
    return outputs


def local_chat(role,prompt,sink,cancel):
    """Loopback only. Reject redirects, truncated replies and mismatched server aliases."""
    import http.client
    import socket
    import threading
    match=LOCAL.fullmatch(role)
    if not match:raise ValueError("需要本机模型标识。")
    port,model=int(match[1]),match[2]
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=180)
    done=threading.Event()
    def watcher():
        while not done.wait(.15):
            if cancel.is_set():
                sock=conn.sock
                if sock:
                    try:sock.shutdown(socket.SHUT_RDWR)
                    except OSError:pass
                return
    if cancel.is_set():raise Halt("已取消。")
    threading.Thread(target=watcher,daemon=True).start()
    try:
        body={"model":model,"messages":[{"role":"user","content":prompt}],"stream":False,"max_tokens":4096}
        conn.request("POST","/v1/chat/completions",json.dumps(body).encode(),{"Content-Type":"application/json"})
        resp=conn.getresponse()
        if resp.status!=200:raise Halt(f"本机模型 {model} 返回 HTTP {resp.status}，请检查上下文长度和模型配置。")
        event=json.loads(resp.read(8_000_000))
        if event.get("model")!=model:raise Halt("本机模型回报名称不匹配，请核对模型别名。")
        choice=event["choices"][0]
        if choice.get("finish_reason")!="stop":raise Halt("本机模型输出不完整，已停止。")
        answer=choice["message"]["content"]
        if not isinstance(answer,str) or not answer.strip():raise Halt("本机模型没有返回有效内容。")
        if cancel.is_set():raise Halt("已取消。")
        sink(answer)
        return answer,{"model":model,"totalTokens":int((event.get("usage") or {}).get("total_tokens") or 0)}
    except (OSError,http.client.HTTPException,ValueError,KeyError,IndexError,TypeError) as exc:
        raise Halt(f"请检查本机模型 {model}（127.0.0.1 端口 {port}）和对话接口。未切换云端。") from exc
    finally:
        done.set()
        conn.close()


if __name__=="__main__":
    import sys
    try:
        data=json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        plan=data.pop("plan",None)
        r=resolve(config(),**data)
        if plan is not None:
            steps=policy.validate_plan(plan,r)
            r.update(steps=steps,batches=policy.batches(steps,r["parallel"]))
        print(json.dumps(r,ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        sys.exit("输入无效："+str(exc))
