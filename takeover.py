"""Quota-aware model selection and isolated project snapshots."""
import json,re,time,uuid,shutil
from pathlib import Path
import engines as E, resources as R, project as P
import reasoning

def exhausted():
    now=time.time()
    return now-180<R.metrics.get("qtime",0)<=now and any(
        (w.get("usedPercent") or 0)>=100 and (w.get("resetsAt") or now+1)>now
        for w in R.metrics.get("limits",[]))

def quota_error(error):
    return bool(re.search(r"usage[_ ]?limit(?:[_ ]?(?:reached|exceeded))?|insufficient_quota|quota[_ ]?(?:exceeded|exhausted)|(?:exceeded|exhausted).{0,25}quota|out of credits|(?:额度|配额|使用次数).{0,8}(?:用尽|耗尽|不足|上限)",str(error),re.I))

def quota_retry_delay(default=90):
    """Seconds until exhausted GPT quota windows have reset (bounded for long windows)."""
    now=time.time()
    waits=[]
    for window in R.metrics.get("limits",[]):
        if (window.get("usedPercent") or 0)>=100 and (window.get("resetsAt") or now+1)>now:
            waits.append(max(30,(window.get("resetsAt") or now+90)-now+5))
    return min(max([default,*waits]),6*3600)

def invoke(t,prompt,stream,cancel,*,can_switch=True,effort=None,ds_effort=None,**kwargs):
    if cancel.is_set():raise E.Stopped()
    role="review" if kwargs.get("review") else "planning" if kwargs.get("planning") else "fallback"
    if effort not in reasoning.GPT_EFFORTS:effort=reasoning.resolve(t,"GPT",role)
    if ds_effort not in reasoning.DS_EFFORTS:ds_effort=reasoning.resolve(t,"DS",role)
    if not can_switch or not (exhausted() or t.get("quotaRetryAt",0)>time.time()):
        try:
            result=E.gpt(prompt,stream,cancel,t.get("gptModel",""),effort=effort,**kwargs)
            t.pop("quotaRetryAt",None)
            t.pop("takeover",None)
            return (*result,"GPT")
        except Exception as exc:
            if isinstance(exc,E.Stopped) or not can_switch or not quota_error(exc):raise
            t["quotaRetryAt"]=time.time()+90
    if cancel.is_set():raise E.Stopped()
    if P.SENSITIVE.search(prompt):raise ValueError("材料疑似敏感，未切换 DS")
    t["takeover"]="GPT 额度已用尽 · DS "+reasoning.display(ds_effort)+" 接管"
    for step in t["steps"]:
        if step["state"]=="进行中":step["who"]="DS"
    if t.get("assessment"):t["assessment"].update(source=t["takeover"],outcome="ds")
    if kwargs.get("planning"):
        base=t.get("gptBaseline")
        if base:
            prompt+="\n优先继承原 GPT 方案和验收标准，结合上轮反馈只调整必要部分。"+json.dumps(base,ensure_ascii=False)
    if kwargs.get("review"):
        prompt+="\n作为独立复核者检查 DS 补丁。若有具备可核查优势的替代实现，可另附 alternative 对象，含 title、evidence（比较依据）、check（验证方法）、edits（基于当前补丁后源码的非空 path/old/new 数组）。无充分证据则省略。"
    if P.SENSITIVE.search(prompt):raise ValueError("方案疑似敏感，未切换 DS")
    result=E.ds(prompt,lambda _:None,cancel,ds_effort,t.get("dsModel","deepseek-flash"))
    if cancel.is_set():raise E.Stopped()
    return (*result,"DS")

def snapshot(t,entry,package,root,before,proposed,alternative,cancel):
    key="alternative" if alternative else "candidate"
    if entry.get(key):return
    if cancel.is_set():raise E.Stopped()
    folder=R.DATA/"branches"/t["id"]
    folder.mkdir(parents=True,exist_ok=True)
    ident=time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]
    record=folder/("进度-"+ident)
    record.mkdir()
    shutil.copyfile(package,record/"交付包.zip")
    (record/"progress.json").write_text(json.dumps(dict(project=str(root),proposal=t.get("proposal"),
        baseline=t.get("gptBaseline"),steps=t["steps"],goal=t.get("goalRun"),review=entry,
        alternative=alternative),ensure_ascii=False,indent=2),encoding="utf8")
    for name,data in before.items():
        if data is not None:P.transfer(record/"source",name,data)
    final=folder/(("备选方案-" if alternative else "待复核-")+ident)
    tmp=folder/(".building-"+ident)
    tmp.mkdir()
    try:
        files=dict(before)
        files.update(proposed)
        if alternative:
            if not all(isinstance(alternative.get(k),str) and alternative[k].strip() for k in ("title","evidence","check")):
                raise ValueError("缺少比较依据或验收条件")
            body={n:None if b is None else b.decode("utf-8-sig").replace("\r\n","\n") for n,b in files.items()}
            changes=P.preview(files,body,alternative["edits"])
            if P.SENSITIVE.search(str(changes)):raise ValueError("备选内容疑似敏感")
            files.update(changes)
        for n in P.inventory(root):
            if cancel.is_set():raise E.Stopped()
            if n not in files:
                src=P.file_at(root,n)
                if src.is_relative_to(folder.parent):continue
                P.transfer(tmp,n,src.read_bytes())
        for n,b in files.items():
            if b is not None:P.transfer(tmp,n,b)
        if cancel.is_set():raise E.Stopped()
        tmp.rename(final)
    except Exception:
        shutil.rmtree(tmp,ignore_errors=True)
        raise
    entry[key]=str(final)
    t.setdefault("branches",[]).append(dict(path=str(final),progress=str(record),
        title=("备选 · "+alternative["title"] if alternative else "DS 交付 · 待 GPT 复核"),
        evidence=alternative["evidence"] if alternative else entry.get("comment",""),
        check=alternative["check"] if alternative else "额度恢复后可继续审查原交付包"))
