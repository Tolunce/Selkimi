import os, sys, re, json, subprocess as sp, threading, time, hashlib, zipfile, struct, winreg
from pathlib import Path
import psutil
import engines
import providers
H=Path.home()
DATA=Path(os.environ["LOCALAPPDATA"])/"DualDeskData"
DATA.mkdir(exist_ok=True)
APP=Path(__file__).resolve().parent
BUNDLED_SKILLS=APP/"bundled_skills"/"context-engineering"/"skills"
metrics={}
skills={}
vms={}
ssh=Path(os.environ["SystemRoot"])/"System32/OpenSSH/ssh.exe"
def run(cmd,timeout=12):
    return sp.run(cmd,timeout=timeout,capture_output=True,creationflags=sp.CREATE_NO_WINDOW)
quotaLock=threading.Lock()
def quota():
    if not quotaLock.acquire(blocking=False):return
    metrics["quotaLoading"]=True
    try:
        for attempt in range(2):
            try:
                read_quota()
                metrics.pop("quotaError",None)
                return
            except Exception:
                metrics["quotaError"]="暂时无法读取"
                if not attempt:time.sleep(8)
    finally:
        metrics.pop("quotaLoading",None)
        quotaLock.release()
def read_quota():
    with engines.running([engines.locate(),"app-server","--stdio"],str(DATA),threading.Event(),28) as p:
        def send(i,m,a):
            e={"method":m,"params":a}
            if i:e["id"]=i
            p.stdin.write((json.dumps(e)+"\n").encode());p.stdin.flush()
        send(1,"initialize",{"clientInfo":{"name":"dual_desk","version":"1.0"}})
        for line in p.stdout:
            e=json.loads(line)
            if e.get("id")==1:
                send(None,"initialized",{});send(2,"account/rateLimits/read",{})
            if e.get("id")==2:
                if not e.get("result",{}).get("rateLimits"):raise ValueError("额度接口暂不可用")
                r=e["result"]["rateLimits"]
                metrics.update(limits=[r[x] for x in ("primary","secondary") if r.get(x)],qtime=time.time())
                return
        raise ValueError("额度连接已断开")
def balance():
    path=H/".dsh/.dshw-usage.json"
    u=json.loads(path.read_text(encoding="utf-8-sig"))
    a=u.get("accounting",{})
    book=a.get("books",{}).get(a.get("active"),{})
    metrics.update(balance=u.get("lastBalance"),currency=book.get("currency","CNY"),
                   btime=(book.get("lastAt") or path.stat().st_mtime*1000)/1000,
                   todayUsage=u.get("todayUsage"),usageDate=u.get("date"))
def hardware():
    metrics.update(cpu=round(psutil.cpu_percent()),ram=round(psutil.virtual_memory().percent))
    gpu=run(["nvidia-smi.exe","--query-gpu=utilization.gpu,name","--format=csv,noheader,nounits"],4)
    value,name=gpu.stdout.decode().splitlines()[0].split(",",1)
    metrics.update(gpu=int(value),gpuName=name.strip())
def vmexe():
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\vmware.exe") as k:
        return Path(winreg.QueryValueEx(k,"")[0].strip('"'))
def refresh_vm():
    source=Path(os.environ["APPDATA"])/"VMware/inventory.vmls"
    text=source.read_text(encoding="utf8",errors="replace")
    data={}
    for n,key,val in re.findall(r'vmlist(\d+)\.(config|DisplayName) = "([^"]+)"',text):
        data.setdefault(n,{})[key]=val
    live=run([vmexe().with_name("vmrun.exe"),"-T","ws","list"]).stdout.decode(errors="replace").lower()
    rows={}
    for n,v in data.items():
        if not v.get("config","").lower().endswith(".vmx"):continue
        path=Path(v["config"])
        rows[n]=dict(id=n,name=v.get("DisplayName",path.stem),path=str(path),
                     state="路径失效" if not path.exists() else "运行中" if str(path).lower() in live else
                     "已挂起" if any(path.parent.glob("*.vmss")) else "未运行")
    vms.clear();vms.update(rows)
    metrics["vms"]=list(rows.values())
def vm_action(n,kind):
    vm=vms[n]
    if vm["state"]=="路径失效":raise ValueError("VMware 登记的虚拟机路径已失效。")
    exe=vmexe()
    if kind=="ip":
        import ipaddress
        r=run([exe.with_name("vmrun.exe"),"-T","ws","getGuestIPAddress",vm["path"]])
        try:return str(ipaddress.ip_address(r.stdout.decode().strip()))
        except ValueError:raise ValueError("尚未获取地址。请确认 Ubuntu 已启动、VMware Tools 正在运行，或手填地址。")
    if kind=="open":
        sp.Popen([exe,vm["path"]],creationflags=sp.CREATE_NO_WINDOW)
    elif kind in ("start","suspend"):
        if kind=="suspend" and vm["state"]!="运行中":raise ValueError("虚拟机未运行")
        r=run([exe.with_name("vmrun.exe"),"-T","ws",kind,vm["path"],"gui" if kind=="start" else "soft"],100)
        if r.returncode:raise ValueError((r.stdout+r.stderr).decode(errors="replace") or "VMware 操作失败")
    else:raise ValueError("操作无效")
    refresh_vm()
    return True
def ssh_hosts():
    result=[]
    for f in [H/".ssh/config",Path(os.environ["ProgramData"])/"ssh/ssh_config"]:
        if f.exists():
            for x in re.findall(r"(?im)^\s*Host\s+([^#\r\n]+)",f.read_text(errors="ignore")):
                result.extend(i for i in x.split() if re.fullmatch(r"[\w.][\w.-]*",i))
    return list(dict.fromkeys(result))
def remote(host,port,command,terminal):
    if not re.fullmatch(r"(?:[a-zA-Z0-9_][\w.-]*@)?[a-zA-Z0-9][\w.-]*",host):raise ValueError("请填写 SSH 别名或 用户名@主机")
    opts=[str(ssh),"-o","ConnectTimeout=10"]
    if port:
        if not port.isdigit() or not 1<=int(port)<=65535:raise ValueError("端口无效")
        opts+=["-p",port]
    if terminal:
        sp.Popen(opts+[host],creationflags=sp.CREATE_NEW_CONSOLE)
        return "已打开 SSH 终端，请在终端内完成登录。"
    if not command.strip():raise ValueError("请先输入命令")
    r=run(opts+["-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",host,command],90)
    return "退出码 "+str(r.returncode)+"\n"+(r.stdout+r.stderr).decode("utf-8",errors="replace")
def periodic(fn,interval):
    def loop():
        while True:
            try:
                fn()
                if fn!=quota:metrics.pop(fn.__name__+"Error",None)
            except Exception as e:metrics[fn.__name__+"Error"]=type(e).__name__
            time.sleep(interval)
    threading.Thread(target=loop,daemon=True).start()
def bundled():
    with open(engines.flash.ROOT/"resources/app.asar","rb") as f:
        a=struct.unpack("<4I",f.read(16))
        tree=json.loads(f.read(a[3]))["files"]
        def walk(nodes,path):
            for k,v in nodes.items():
                if "files" in v:yield from walk(v["files"],path+"/"+k)
                elif k.lower()=="skill.md" and v["size"]<1000000:
                    f.seek(a[1]+8+int(v["offset"]))
                    yield path+"/"+k,f.read(v["size"]).decode("utf-8-sig",errors="replace")
        yield from walk(tree,"")
LIB=Path("C:/ai-lib")
def add_zip(path):
    base=DATA/"library"
    count=0
    with zipfile.ZipFile(path) as f:
        infos=[x for x in f.infolist() if not x.is_dir()]
        files=[x for x in infos if Path(x.filename).name.lower()=="skill.md" and 0<x.file_size<1000000]
        if not files or len(files)>6000 or sum(x.file_size for x in files)>90000000:
            raise ValueError("未找到合适的 SKILL.md 文件，或技能包过大。")
        for x in files:
            data=f.read(x)
            data.decode("utf-8-sig")
            key=hashlib.sha256(data).hexdigest()[:16]
            p=base/key/"SKILL.md"
            if not p.exists():
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_bytes(data);count+=1
            # Keep the skill's own supporting files (references/, scripts/ …).
            # The old importer stored only SKILL.md, so instructions that pointed
            # at their bundled references became unusable. Only siblings below
            # this SKILL.md's folder are copied; path traversal names are skipped.
            norm=x.filename.replace("\\","/");parent=norm.rsplit("/",1)[0] if "/" in norm else ""
            for y in infos:
                if y is x:continue
                yn=y.filename.replace("\\","/")
                if parent:
                    prefix=parent+"/"
                    if not yn.startswith(prefix):continue
                    rel_name=yn[len(prefix):]
                else:
                    rel_name=yn
                if not rel_name or rel_name.startswith("/") or re.match(r"^[A-Za-z]:",rel_name):continue
                parts=[part for part in rel_name.split("/") if part not in ("",".")]
                if not parts or any(part==".." or ":" in part for part in parts):continue
                if y.file_size>5_000_000:continue
                out=(base/key).joinpath(*parts)
                if out==p or out.exists():continue
                try:
                    out.parent.mkdir(parents=True,exist_ok=True)
                    out.write_bytes(f.read(y))
                except OSError:pass
    scan()
    return count

def install_bundled_skills():
    """Install the pinned context-engineering skill bundle into this user's local library.

    Only plain instructions/reference files are copied. Nothing from the bundle is
    imported or executed by this function. Directories are keyed by the SHA-256
    of SKILL.md, matching the existing add_zip layout, so re-running is idempotent
    and an already-imported long-horizon-prompting directory is reused in place.
    """
    installed=[]
    if not BUNDLED_SKILLS.is_dir():
        return installed
    base=DATA/"library"
    for src in sorted(BUNDLED_SKILLS.iterdir()):
        skill=src/"SKILL.md"
        if not src.is_dir() or not skill.is_file():
            continue
        key=hashlib.sha256(skill.read_bytes()).hexdigest()[:16]
        dst=base/key
        for f in src.rglob("*"):
            if not f.is_file():
                continue
            rel=f.relative_to(src); out=dst/rel
            blob=f.read_bytes()
            try:
                if out.is_file() and out.read_bytes()==blob:
                    continue
            except OSError:
                pass
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(blob)
        installed.append(key)
    return installed

def content(sid):
    s=skills[sid]
    if "text" in s:return s["text"]
    f=Path(s["path"]).resolve()
    if not f.is_relative_to(LIB) or f.name.lower()!="skill.md" or not f.is_file():
        raise ValueError("技能路径已失效。请刷新技能库。")
    return f.read_text(encoding="utf-8-sig",errors="replace")

# Skill documents are local, static instructions. Many of them contain code
# examples such as ``API_KEY = os.environ.get(...)`` or ``password="example"``.
# The transport filter (flash.SENSITIVE) matches those placeholders and used to
# make the whole skill disappear or make the next DS request fail.  Model-facing
# copies therefore redact only the sensitive example value, never a whole skill.
_REDACT_NAME=re.compile(r"(?i)^(api[_-]?key|access[_-]?token|password|passwd|secret|cookie|密码|密钥|口令)")
def _redact_sensitive_match(match):
    text=match.group(0)
    low=text.lower()
    if text.startswith("-----BEGIN"):return "【私钥示例已省略】"
    if low.startswith("bearer "):return "Bearer（凭据示例已省略）"
    if low.startswith("eyj"):return "【令牌示例已省略】"
    if re.match(r"(?i)^(?:sk-|gh[pousr]_|github_pat_|AKIA)",text):return "【凭据示例已省略】"
    name=_REDACT_NAME.match(text)
    if name:return name.group(1)+"（示例值已省略）"
    return "【敏感示例已省略】"

def model_safe_skill_text(text):
    """Redact credential-looking examples so skill instructions can reach every model."""
    from flash import SENSITIVE
    return SENSITIVE.sub(_redact_sensitive_match,str(text or ""))

def scan():
    try:install_bundled_skills()
    except Exception:pass
    catalog={}
    source=LIB/"catalog/CATALOG.json"
    if source.exists():
        entries=json.loads(source.read_text(encoding="utf-8-sig"))
        for e in sorted(entries,key=lambda x:(x["library"]!="DSH","plugins/" in x["path"],x["name"])):
            loc=LIB/e["path"]
            k=hashlib.sha256(str(loc).encode()).hexdigest()[:16]
            label="DSH" if e["path"].startswith("dsh/skills/") else "DSH 插件" if e["library"]=="DSH" else "Codex"
            catalog[k]=dict(id=k,name=e["name"],desc=e["description"],source=label,path=str(loc))
    def add(source,loc,s):
        if not s.strip():return
        k=hashlib.sha256((str(loc)).encode()).hexdigest()[:16]
        def field(name):
            m=re.search(r"(?mi)^"+name+r":\s*(.+)$",s[:6000])
            return m.group(1).strip().strip("'\"") if m else ""
        catalog[k]=dict(id=k,name=field("name") or Path(loc).parent.name,desc=field("description"),source=source,path=str(loc),text=s)
    folders=[(DATA/"library","手动导入"),(H/".dsh/skills","DSH"),(H/".agents/skills","通用"),
            (H/".dsh/profiles/desktop/node_modules","DSH 插件"),(H/".dsh/plugins","DSH 插件"),
            (H/".codex/skills","Codex")]
    for folder,label in (folders[:1] if catalog else folders):
        if not folder.exists():continue
        for f in folder.rglob("SKILL.md"):
            try:
                if f.resolve().is_relative_to(folder) and f.stat().st_nlink==1 and f.stat().st_size<1000000:add(label,f,f.read_text(encoding="utf-8-sig",errors="replace"))
            except OSError:pass
    try:
        if not source.exists():
            for name,s in bundled():add("DSH 内置",name,s)
    except Exception:pass
    from research.packs import BUNDLED
    for name,pack in BUNDLED.items():
        path=APP/"bundled_skills"/"research"/name/"SKILL.md"
        try:
            if not path.is_file() or path.resolve()!=path or path.stat().st_size>200000:continue
            body=path.read_text(encoding="utf-8-sig")
            sid=hashlib.sha256(("selkimi/research/"+name).encode()).hexdigest()[:16]
            m=re.search(r"(?ms)^description:\s*(.+?)(?=\n(?:---|\w[\w-]*:))",body)
            desc=" ".join(m[1].lstrip(">|- \n").split()) if m else name
            catalog[sid]=dict(id=sid,name=name,desc=desc,source="科研工作站",path=str(path),text=body,researchPack=pack)
        except (OSError,UnicodeError):continue
    global skills
    skills=catalog
    try:_SKILL_INDEX_CACHE.clear()
    except NameError:pass
def catalog():
    return [{k:v for k,v in s.items() if k not in ("text","path")} for s in skills.values()]

_SKILL_INDEX_CACHE={}
_SKILL_STOP=set("the and for with to of in on by from as is are be your use when this that task using into without not but or if at it an a can should".split())
_SKILL_STOP.update("本地 工具 工具箱 文件 读取 写入 使用 帮我 这个 一个 可以 需要 结果 以及 支持 格式 处理 生成 输出 输入 任务 数据 分析 内容 用户 里面 当前 进行 相关 通过 如果 之后 然后 自动 执行 请帮 我的".split())
_SKILL_SYNONYMS={
    "excel":"xlsx spreadsheet 表格 工作表", "xlsx":"excel spreadsheet 表格",
    "ppt":"pptx powerpoint slides 幻灯片 演示文稿", "pptx":"ppt powerpoint slides 幻灯片 演示文稿",
    "powerpoint":"pptx ppt slides 幻灯片 演示文稿", "word":"docx 文档", "docx":"word 文档",
    "图片":"image 图像", "海报":"poster 海报", "论文":"paper 论文", "幻灯片":"pptx slides",
    "长期任务":"long-horizon long-running persistent autonomous agent task",
    "长程":"long-horizon long-running persistent autonomous",
    "长期自主":"long-horizon long-running autonomous persistent",
    "验收条件":"acceptance success criteria completion bar verification audit",
    "验收":"acceptance verification audit gate",
    "停顿条件":"stop conditions pause return condition",
    "交接契约":"handoff contract output contract",
    "交接":"handoff",
    "任务契约":"task brief contract specification",
    "契约":"contract specification",
    "多智能体":"multi-agent agents orchestration",
    "子智能体":"subagent agents delegation",
    "上下文膨胀":"context compression token bloat budget",
    "上下文压缩":"context compression compaction summary",
    "压缩":"compression compaction summarize",
    "上下文":"context",
    "状态丢失":"losing state memory persistence durable handoff",
    "记忆":"memory systems persistence retention",
    "长期记忆":"long-term memory persistent cross-session",
    "文件系统":"filesystem file-backed",
    "文件上下文":"filesystem context scratchpad offload",
    "工具输出":"tool output offloading scratchpad",
}

def _skill_terms(text):
    import re
    low=str(text or "").lower()
    out=set()
    for w in re.findall(r"[a-z0-9][a-z0-9_+.#-]{1,}",low):
        out.add(w);out.update(x for x in re.split(r"[-_.]",w) if len(x)>2)
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}",str(text or "")):
        out.add(seg)
        for n in (2,3):
            out.update(seg[i:i+n] for i in range(max(0,len(seg)-n+1)))
    return {w for w in out if len(w)>1 and w not in _SKILL_STOP}

def _skill_index():
    """Lazy local TF-IDF-like index over the installed skill catalog."""
    import math
    import time
    key=(len(skills),max(skills,default=""))
    if _SKILL_INDEX_CACHE.get("key")==key:return _SKILL_INDEX_CACHE
    docs={};df={}
    for sid,s in skills.items():
        name=_skill_terms(s.get("name",""));desc=_skill_terms(str(s.get("desc",""))[:2500])
        tf={}
        for w in name:tf[w]=tf.get(w,0)+3
        for w in desc:tf[w]=tf.get(w,0)+1
        docs[sid]=(name,desc,tf)
        for w in tf:df[w]=df.get(w,0)+1
    n=max(1,len(docs))
    idf={w:math.log((n+1)/(c+1))+1 for w,c in df.items()}
    _SKILL_INDEX_CACHE.clear();_SKILL_INDEX_CACHE.update(key=key,docs=docs,idf=idf,built=time.time())
    return _SKILL_INDEX_CACHE

def search_skills(query,limit=8):
    """Search name+description with local idf weighting; no network/API key."""
    q=_skill_terms(query)
    idx=_skill_index();docs=idx["docs"];idf=idx["idf"]
    if not q:
        return []
    rows=[]
    ql=str(query or "").lower().strip()
    for key,extra in _SKILL_SYNONYMS.items():
        if key in ql:q.update(_skill_terms(extra))
    for sid,(name,desc,tf) in docs.items():
        s=sum(idf.get(w,1.0)*min(tf.get(w,0),4) for w in q if w in tf)
        if not s:continue
        s/=max(1,len(tf))**0.35
        nm=str(skills[sid].get("name","")).lower()
        if nm and (nm in ql or (len(ql)>=5 and ql in nm)):s+=8
        rows.append((s,sid))
    rows.sort(reverse=True)
    out=[];seen_names=set()
    for score,sid in rows[:max(1,min(100,int(limit)))]:
        s=skills[sid]
        nm=str(s.get("name","")).strip().lower()
        if nm and nm in seen_names:continue
        seen_names.add(nm)
        out.append(dict(id=sid,name=s.get("name",""),desc=str(s.get("desc",""))[:600],source=s.get("source",""),score=round(score,3)))
        if len(out)>=max(1,min(100,int(limit))):break
    return out

def auto_skills(text,limit=3):
    """Pick likely-needed skills automatically. Returns [] when nothing is clearly relevant."""
    hits=search_skills(text,limit=max(12,limit*3))
    if not hits:return []
    top=hits[0]["score"]
    if top<2.6:return []
    return [h for h in hits if h["score"]>=max(2.6,top*0.55)][:limit]

def safe_skills(auto):
    """Keep auto-matched skills; model-facing copies are redacted, not dropped."""
    return list(auto or [])

def skill_excerpt(sid,user="",cap=3500):
    """Return a coherent, model-safe opening excerpt plus a full-load instruction.

    The old excerpt kept the YAML frontmatter and arbitrary keyword-offset
    chunks, so large skills (the library median is ~8k chars) often showed
    metadata and disconnected fragments.  Now the visible body begins at its
    real heading and any truncation explicitly points at skill_load() so the
    model can page through the complete instructions.
    """
    s=skills[sid];raw=content(sid);body=raw
    front=re.match(r"\A\s*---\s*\r?\n.*?\r?\n---\s*(?:\r?\n|$)",body,re.S)
    if front:
        body=body[front.end():]
    if not body.strip():body=raw
    if len(body)>cap:
        head=body[:max(400,cap-270)].rstrip()
        text=head+"\n\n…[本技能正文共 "+str(len(body))+" 字符；当前只展示开头 "+str(len(head))+" 字符。"\
             "请调用 skill_load(id=\""+str(sid)+"\", offset=0) 按需读取相关段落，避免为无关章节反复调用。]"
    else:
        text=body
    return model_safe_skill_text(str(s.get("name",""))+"\n"+text)

def skill_context(auto):
    """Build bounded skill instructions for an automatically matched skill list."""
    if not auto:return ""
    parts=["以下是系统依据用户任务自动匹配到的本地技能说明；无需用户手动选择。若不适配当前任务可忽略，以任务事实为准。"]
    for h in auto:
        try:
            text=skill_excerpt(h["id"],"",3500)
        except Exception:
            continue
        parts.append("### 技能："+h.get("name","")+"\n"+text)
    return "\n\n".join(parts)


def rea_check(path):
    base=Path(os.environ.get("LOCALAPPDATA",""))/"Programs/REA"
    node=base/"node.exe"
    script=base/"node_modules"/"rea-agents"/"scripts"/"rea.mjs"
    if not node.is_file() or not script.is_file():
        raise ValueError("未找到本机 REA，请先安装 REA 7.2.0。")
    target=Path(path)
    if not target.is_file():
        raise ValueError("请选择一个本机文件。")
    try:
        result=run([str(node),str(script),"inspect-artifact",str(target),"--format","md"],300)
    except sp.TimeoutExpired:
        raise ValueError("REA 检查超时。请重试或选择更小的文件。")
    text=(result.stdout+result.stderr).decode("utf-8",errors="replace").strip()
    if not text:
        raise ValueError("REA 未返回检查结果。")
    return {"name":target.name,"ok":result.returncode==0,"text":text}

_quotaMonitorLock=threading.Lock()
_quotaMonitorStarted=False

def _quota_number(value):
    try:
        number=float(value)
        return number if number==number else None
    except (TypeError,ValueError):
        return None

def _window_label(minutes):
    if minutes==10080:return "每周"
    if minutes and minutes%60==0:return str(minutes//60)+" 小时"
    if minutes:return str(minutes)+" 分钟"
    return "额度窗口"

def quota_snapshot(now=None):
    """Return a display-ready snapshot; never exposes credentials or makes network calls."""
    now=time.time() if now is None else float(now)
    qtime=_quota_number(metrics.get("qtime")) or 0.0
    quota_error=str(metrics.get("quotaError") or "")
    windows=[]
    for row in metrics.get("limits") or []:
        if not isinstance(row,dict):continue
        used=_quota_number(row.get("usedPercent"))
        if used is None:continue
        used=max(0.0,min(100.0,used))
        minutes=_quota_number(row.get("windowDurationMins"))
        minutes=int(minutes) if minutes is not None else None
        windows.append({"label":_window_label(minutes),"minutes":minutes,
                        "usedPercent":round(used,1),"remainingPercent":round(100.0-used,1),
                        "resetsAt":_quota_number(row.get("resetsAt"))})
    stale=bool(qtime and now-qtime>240)
    gpt_status=("stale" if stale else "ok") if windows else ("error" if quota_error else "loading")
    if windows and quota_error:gpt_status="stale"
    gpt={"status":gpt_status,"windows":windows,"updatedAt":qtime or None,
         "stale":stale,"error":quota_error}

    balance_value=_quota_number(metrics.get("balance"))
    btime=_quota_number(metrics.get("btime")) or 0.0
    balance_error=str(metrics.get("balanceError") or "")
    balance_stale=not btime or now-btime>180
    if balance_value is None:ds_status="error" if balance_error else "loading"
    else:ds_status="stale" if balance_stale or balance_error else "ok"
    deepseek={"status":ds_status,"balance":balance_value,
              "currency":str(metrics.get("currency") or "CNY"),
              "todayUsage":_quota_number(metrics.get("todayUsage")),
              "usageDate":metrics.get("usageDate"),"updatedAt":btime or None,
              "stale":balance_stale,"error":balance_error}

    try:others=providers.quota_overview()
    except Exception:others=[]
    return {"at":now,"refreshing":bool(metrics.get("quotaLoading")),
            "gpt":gpt,"deepseek":deepseek,"others":others}

def start_quota_monitor():
    """Start the shared quota/balance cache once per service process."""
    global _quotaMonitorStarted
    with _quotaMonitorLock:
        if _quotaMonitorStarted:return False
        _quotaMonitorStarted=True
    for fn,interval in ((balance,4),(quota,90)):
        threading.Thread(target=periodic,args=(fn,interval),daemon=True,
                         name="selkimi-"+fn.__name__).start()
    return True

def refresh_quota():
    """Refresh in the background so a poll or button click never blocks on Codex."""
    for fn in (balance,quota):
        threading.Thread(target=fn,daemon=True,name="selkimi-quota-refresh").start()

def start():
    for f,n in [(balance,4),(hardware,3),(quota,90),(refresh_vm,15)]:periodic(f,n)
    threading.Thread(target=scan,daemon=True).start()
