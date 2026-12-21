"""Bounded group history. Never pull messages from another task."""
import re
from flash import SENSITIVE

def clip(s, limit):
    if len(s)<=limit:return s
    return s[:limit//2-2]+"\n…\n"+s[-limit//2+2:]

def history(t, query, budget=32000):
    rows=[]
    private=False
    start=int(t.get("contextStart",0))
    for m in t.get("messages",[])[start:]:
        role=m.get("who","")
        if role=="我":
            local=(t.get("adaptive") or {}).get("pair",{}).get("worker","").startswith("local:")
            private=bool(m.get("private") or m.get("localOnly") or (m.get("localContext") and not local))
        text=str(m.get("text") or "").strip()
        if (private or m.get("private") or m.get("localOnly") or m.get("partial")
            or m.get("superseded") or not text or SENSITIVE.search(text)
            or re.search(r"<<\s*TOOL_CALL|<tool_call>|DSML",text,re.I)):continue
        if (role=="我" or m.get("visionNote")) and m.get("turn")==t.get("turn") and t.get("turn"):continue
        if m.get("groupProject") is not None and m["groupProject"]!=t.get("project",""):continue
        rows.append((role,text,str(m.get("persona") or "")))
    if not rows:return ""
    # Keep the original request, recent instructions and replies, and older matching turns.
    terms=set(re.findall(r"[A-Za-z0-9_.-]{3,}|[\u4e00-\u9fff]{2,4}",query.lower()[:1600]))
    def priority(i):
        role,text,_=rows[i]
        if i>=len(rows)-5:return 10000+i-len(rows)
        if i==0:return 9000
        return (100 if role=="我" else 0)+min(90,sum(10 for w in terms if w in text[:6000].lower()))+i/len(rows)*50
    kept={}
    for i in sorted(range(len(rows)),key=priority,reverse=True):
        if budget<120:break
        role,text,persona=rows[i]
        cap=4400 if i>=len(rows)-5 else 1400 if role=="我" else 950
        line=clip(role+(" · "+persona if persona else "")+"："+text,min(cap,budget-1))
        kept[i]=line
        budget-=len(line)+1
    return "\n\n".join(kept[i] for i in sorted(kept))

def request(t):
    msgs=t.get("messages",[])
    if not t.get("turn"):
        return next(m["text"] for m in reversed(msgs) if m["who"]=="我")
    turns=[m["text"] for m in msgs if m.get("turn")==t["turn"] and m["who"]=="我"]
    return "\n\n用户最新补充（与之前冲突时以新要求为准）：\n".join(turns)
