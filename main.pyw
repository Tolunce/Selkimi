import os, secrets, sys, subprocess as sp, time, threading, json, webbrowser, socket, urllib.request, hashlib, ctypes
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
if len(sys.argv)>1 and sys.argv[1] in ("--choose","--zip"):
    from tkinter import Tk,filedialog
    win=Tk();win.withdraw();win.attributes("-topmost",True)
    d=filedialog.askdirectory(title="选择项目文件夹",mustexist=True) if sys.argv[1]=="--choose" else filedialog.askopenfilename(title="导入技能说明",filetypes=[("ZIP","*.zip")])
    sys.stdout.buffer.write(d.encode("utf-8"));sys.stdout.flush();win.destroy();sys.exit()
import jobs as J, resources as R, project as P
import workflows as W
import group_tools as G
import providers,longterm,appearance
import adaptive_run as A
import open_dispatch as OD
import research
import mobile_bridge

HERE=Path(__file__).resolve().parent
KEY=secrets.token_urlsafe(32)
cache=R.DATA/"live.json"
last=time.time()
pending_projects={}
# The asset allowlist also drives the client refresh check.
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui.css": ("ui.css", "text/css"),
    "/ui-classic.css": ("ui-classic.css", "text/css"),
    "/icon.ico": ("icon.ico", "image/x-icon"),
    **{"/" + name: (name, "application/javascript")
       for name in ("art.js", "app.js", "workflow.js", "avatar-engine.js")},
}
MASCOT_DIR=HERE/"mascots"
MASCOTS={p.relative_to(MASCOT_DIR).as_posix() for p in MASCOT_DIR.rglob("*") if p.is_file() and p.suffix.lower() in (".png",".gif")}
AVATAR_TYPES={".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",".webp":"image/webp",".gif":"image/gif"}

def ui_revision():
    h=hashlib.sha1()
    for name, _ in ASSETS.values():
        st=(HERE/name).stat()
        h.update(f"{name}:{st.st_mtime_ns}:{st.st_size}".encode())
    return h.hexdigest()[:16]

def _seow_windows():
    """Visible top-level Edge app windows whose title is our product."""
    u=ctypes.windll.user32;out=[]
    @ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p)
    def cb(h,l):
        try:
            if u.IsWindowVisible(h):
                n=u.GetWindowTextLengthW(h)
                if n:
                    b=ctypes.create_unicode_buffer(n+1);u.GetWindowTextW(h,b,n+1)
                    if b.value.casefold()=="seow" or b.value.casefold().startswith("seow - microsoft edge"):out.append(int(h))
        except Exception:pass
        return True
    try:u.EnumWindows(cb,0)
    except Exception:pass
    return out

def _focus_existing_window():
    hs=_seow_windows()
    if not hs:return False
    try:
        u=ctypes.windll.user32
        h=hs[0]
        if u.IsIconic(h):u.ShowWindow(h,9)
        u.SetForegroundWindow(h)
    except Exception:pass
    return True

def research_root(t, path):
    if not path:return None
    if path==t.get("project"):return G.verified(t)
    root=G.check_root(path)
    if pending_projects.get(t["id"])!=(str(root),G.identity(root)):
        raise ValueError("请重新选择研究项目。")
    return root


def api(d):
    global last
    last=time.time()
    op=d["op"]
    tid=d.get("id","")
    if op=="state":
        out=J.state(tid)
        out['uiRevision']=ui_revision()
        out['localOnly']=A.LOCAL_ONLY
        try:out['vision']=A.configuration()["vision"]
        except (ValueError,OSError,TypeError,KeyError):out['vision']=[]
        return out
    if op=="dispatchOptions":return OD.options(A.configuration())
    if op=="dispatchConfig":return OD.config()
    if op=="dispatchSave":
        with J.lock:
            if J.active:raise ValueError("请等待群聊协作完成后再保存。")
            cfg=d.get("config")
            if J.E.flash.SENSITIVE.search(json.dumps(cfg,ensure_ascii=False)):raise ValueError("配置中请勿填写敏感信息。")
            OD.validate(cfg)
            if not any(p["worker"].startswith("local:") for p in cfg["profiles"].values()):
                raise ValueError("请保留至少一个纯本地组合。")
            tmp=OD.CONFIG.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            tmp.replace(OD.CONFIG)
            return True
    if op=="checkLocal":
        import models
        p=A.configuration()["profiles"][d["profile"]]
        out=[]
        for key in ("worker","expert"):
            m=OD.LOCAL.fullmatch(p[key])
            if not m:raise ValueError("仅支持检查本机模型。")
            entries=models.probe(int(m[1]))
            found=any(x["name"]==m[2] for x in entries.values())
            out.append(m[2]+" · "+("可用" if found else "服务未启动或未找到同名模型"))
        return out
    if op=="deletedGroups":return J.deleted_groups()
    if op in ("deleteGroup","restoreGroup","purgeGroup"):
        result=J.manage_group(tid,op)
        pending_projects.pop(tid,None)
        return result
    if A.LOCAL_ONLY and op in ("workflowCompose","quotaRefresh"):
        raise ValueError("纯本地启动已关闭云端服务。")
    if op=="externalConfig":return providers.admin()
    if op=="appearance":return appearance.load()
    if op=="appearanceSave":return appearance.save(d.get("appearance") or {})
    if op=="quotaRefresh":
        R.refresh_quota()
        return R.quota_snapshot()
    if op=="skills":
        if d.get("refresh"):R.scan()
        return R.catalog()
    if op=="viewskill":return R.content(d['skill'])
    if op=="import":
        path=R.run([sys.executable,__file__,"--zip"],300).stdout.decode("utf-8")
        return R.add_zip(path) if path else None
    if op=="workflowCompose":
        if J.E.flash.SENSITIVE.search(d["text"]):raise ValueError("请先脱敏。")
        wf,warn=W.compose(d['text'])
        return dict(flow=wf,warning=warn)
    if op=="choose":
        path=R.run([sys.executable,__file__,"--choose"],300).stdout.decode("utf-8")
        if not path:return None
        root=G.check_root(path)
        pending_projects[tid]=(str(root),G.identity(root))
        return str(root)
    if op in ("researchFiles","researchColumns"):
        root=research_root(J.tasks[tid],d.get("path"))
        if not root:raise ValueError("请先选择项目。")
        if op=="researchFiles":return research.library.inventory(root)
        return research.library.columns(root,d["table"])
    if op=="researchView":
        return research.view(J.tasks[tid],d["run"],d["file"])
    if op=="researchEnvironment":return research.environment()
    if op=="researchSkills":
        scope=J.tasks[tid] if d.get("reuse") else {}
        return dict(stages=research.packs.STAGES,items=research.packs.catalog(scope),
                    toolchain=research.toolkit.modes())
    with J.lock:
        if op=="new":return J.create()['id']
        if op=="researchNew":
            for item in J.tasks.values():
                if (not d.get("fresh") and item["groupFlow"].get("researchMode") and not item.get("project")
                        and not item.get("researchConfigured") and not item.get("researchConfig")
                        and not item["messages"] and not item["events"] and item["id"] not in J.active
                        and item["title"]=="新群聊" and not item.get("researchRuns")):
                    return item["id"]
            flow=next((w for w in W.load_all() if w["id"]==research.workflow.ID),None)
            wf=J.validate(flow or W.builtin_research(),False)
            item=J.create()
            item.update(groupFlow=wf,allowEdits=False)
            J.save(item)
            return item["id"]
        if op=="saveExternalConfig":
            if J.active:raise ValueError('请在协作结束后再更换服务配置。')
            return providers.save_config(d.get("providers") or [])
        if op=="workflows":return W.load_all()
        if op=="workflowSave":return W.save(J.validate(d['flow'],False))
        if op=="workflowDelete":return W.delete(d['workflowId'])
        if op=="workflowSetDefault":return W.set_default(d.get('workflowId'))
        t=J.tasks[tid]
        if op=="researchControl":
            if not t["groupFlow"].get("researchMode"):raise ValueError("请先进入科研项目。")
            name=d["name"]
            args=d.get("args") or {}
            controller=research.control.LIVE.get(tid)
            if name in ("CronCreate","CronDelete","CronToggle","CronList"):
                with controller.lock if controller else J.lock:
                    result=research.schedule.edit(t,name,args,user=True)
                J.save(t)
                return result
            if not controller or controller.closed or d.get("run")!=controller.run.key:
                raise ValueError("该轮已经结束。")
            if name=="Answer":controller.respond(args)
            elif name in ("TaskStop","TodoWrite","SendMessage","TaskCreate","TaskUpdate"):
                result=controller.call(name,args,"scope")
                if not result["ok"]:raise ValueError(result["output"])
            else:raise ValueError("不支持该控制操作。")
            J.save(t)
            return True
        if op=="researchTeam":
            if tid in J.active:raise ValueError("请等本轮结束再调整分工。")
            wf=J.validate(research.project_team(t["groupFlow"],d.get("members")))
            if d.get("dsModel") not in J.E.DS_MODELS:raise ValueError("请选择 DeepSeek 版本。")
            t.update(groupFlow=wf,dsModel=d["dsModel"],researchConfigured=True)
            J.save(t)
            return True
        if op in ("researchStart","researchSave"):
            save_only=op=="researchSave"
            reuse=d.get("reuse") is True and t["groupFlow"].get("researchMode")
            if save_only and not reuse:raise ValueError("请在科研项目内保存设置。")
            if reuse and tid in J.active:raise ValueError("请等本轮结束再调整设置。")
            path=d.get("path") or ""
            root=research_root(t,path)
            topic=str(d.get("text") or (root.name if root and not save_only else "")).strip()
            cfg=research.configure(d.get("research") or {},topic,root,draft=save_only)
            if A.LOCAL_ONLY and (not cfg["local"] or cfg["query"]):
                raise ValueError("纯本地启动下只提供离线分析。")
            first=not t["messages"] and not t["events"] and not t.get("researchRuns")
            if not reuse or (not first and path!=t.get("project")):
                flow=t["groupFlow"] if reuse else next((w for w in W.load_all() if w["id"]==research.workflow.ID),None)
                wf=J.validate(flow or W.builtin_research(),not cfg["local"])
                source=t
                t=J.create()
                t.update(groupFlow=wf)
                if reuse:
                    t.update(dsModel=source["dsModel"],skills=list(source["skills"]),allSkills=source["allSkills"])
            t.update(project=path,rootIdentity=G.identity(root) if root else None,allowEdits=False)
            if save_only:
                t.update(researchConfig=dict(cfg,pending=True),researchConfigured=True)
                if t["title"]=="新群聊" and (topic or root):
                    t["title"]=(topic or root.name).splitlines()[0][:30]
                J.save(t)
            else:
                J.group_send(t,dict(text=topic,research=cfg,images=d.get("images"),vision=d.get("vision","ocr")))
            pending_projects.pop(tid,None)
            return t["id"]
        if op=="dispatchPreview":
            if tid in J.active:raise ValueError("请等待本轮协作结束。")
            options=A.settings(t["groupFlow"],t.get("adaptive"))
            if not options:raise ValueError("请先在项目设置中开启智能分工。")
            text=str(d.get("text") or "").strip()
            if not text or len(text)>40000:raise ValueError("请先输入本轮任务。")
            G.guard_request(t,text)
            return A.route_for(t,text,options,A.candidates(t))
        if op=="longHorizonOpen":return longterm.reveal(t,d.get("run") or "")
        if op=="longHorizonInfo":return longterm.info(t,d.get("run") or "")
        if op=="interject":
            if t.get("turn"):return J.group_send(t,d,True)
            if tid not in J.active:raise ValueError("任务已结束")
            G.guard_request(t,d["text"])
            return J.interject(t,d["text"])
        if op in ("send","steer"):
            if d.get('groupVersion')!=2:raise ValueError('请刷新工作台。')
            if A.LOCAL_ONLY and not t.get("adaptive") and not J.image_intake.only_ocr(d):
                raise ValueError("纯本地启动，请先绑定项目并选用本机智能分工。")
            return J.group_send(t,d,op=='steer')
        if op=="stop":return J.group_stop(t,d.get('turn'))
        if tid in J.active:raise ValueError('群里正在协作，结束后可以调整设置。')
        if op=='pinGroup':
            t['pinned']=bool(d.get("pinned"))
        elif op=='rename':
            title=str(d.get('title','')).strip()[:70]
            if title:t['title']=title
        elif op=='useWorkflow':
            wf=J.validate(d['flow'])
            t.update(groupFlow=wf,dsModel=d.get('dsModel','deepseek-flash'),assignments=[],steps=[],adaptive=None,dispatchInfo=None)
        elif op=='select':
            t.update(skills=list(dict.fromkeys(i for i in d['skills'] if i in R.skills)),
                     allSkills=bool(d.get('allSkills')),autoSkills=[])
        elif op=='project':
            path=d.get('path','')
            options=A.settings(t["groupFlow"],d.get("adaptive")) if path and d.get("adaptive") else None
            if path:
                root=G.check_root(path)
                if path!=t['project'] and pending_projects.get(tid)!=(str(root),G.identity(root)):
                    raise ValueError('请在文件夹选择器里选择项目。')
                if path==t['project'] and G.identity(root)!=t.get('rootIdentity') and pending_projects.get(tid)!=(str(root),G.identity(root)):
                    raise ValueError('目录已变化，请重新选择。')
            if path and t.get('legacyProject') and Path(path)==Path(t['legacyProject']) and d.get('resume'):
                t.update(contextStart=0)
            elif path!=t['project'] or (path and G.identity(root)!=t.get('rootIdentity')):
                t.update(contextStart=len(t['messages']),steps=[],assignments=[],autoSkills=[])
                t.pop('researchConfig',None)
            if options!=t.get("adaptive") or path!=t["project"]:
                t.update(dispatchInfo=None,assignments=[],steps=[])
            t.update(project=path,legacyProject='',rootIdentity=G.identity(root) if path else None,adaptive=options,
                     allowEdits=bool(path and d.get("allowEdits")))
            pending_projects.pop(tid,None)
        else:raise ValueError('不支持该操作。')
        J.save(t)
        return True


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def answer(self,data,typ="application/json",code=200):
        if typ=="application/json":data=json.dumps(data,ensure_ascii=False).encode("utf-8")
        self.send_response(code);self.send_header("Content-Type",typ+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.send_header("Content-Length",str(len(data)));self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_GET(self):
        if self.headers.get("Host")!=host:return self.send_error(403)
        if self.path.startswith("/mascots/"):
            name=self.path[len("/mascots/"):]
            if name not in MASCOTS:return self.send_error(404)
            return self.answer((MASCOT_DIR/name).read_bytes(),AVATAR_TYPES.get((MASCOT_DIR/name).suffix.lower(),"application/octet-stream"))
        if self.path.startswith("/avatars/"):
            name=self.path[len("/avatars/"):]
            suffix=Path(name).suffix.lower()
            if not name or Path(name).name!=name or suffix not in AVATAR_TYPES:return self.send_error(404)
            f=appearance.AVATAR_DIR/name
            if not f.is_file():return self.send_error(404)
            return self.answer(f.read_bytes(),AVATAR_TYPES[suffix])
        if self.path not in ASSETS:return self.send_error(404)
        f,k=ASSETS[self.path]
        self.answer((HERE/f).read_bytes(),k)
    def do_POST(self):
        if self.path!="/api" or self.headers.get("Host")!=host or self.headers.get("Origin",url)!=url or not secrets.compare_digest(self.headers.get("X-Desk",""),KEY):
            return self.send_error(403)
        try:
            n=int(self.headers["Content-Length"])
            if not 1<=n<17_000_000:raise ValueError("请求过长，图片请分开发送。")
            d=json.loads(self.rfile.read(n))
            self.answer({"result":api(d)})
        except Exception as e:self.answer({"error":str(e)},code=400)
def launch(link):
    exe=Path(os.environ["ProgramFiles(x86)"])/"Microsoft/Edge/Application/msedge.exe"
    if exe.exists():sp.Popen([exe,"--app="+link,"--window-size=1390,910","--no-first-run"],creationflags=sp.CREATE_NO_WINDOW)
    else:webbrowser.open(link)
if __name__=="__main__":
    port=0
    restore="--restore-window" in sys.argv
    if "--test" not in sys.argv:
        try:
            prev=json.loads(cache.read_text())
            if R.psutil.Process(prev["pid"]).create_time()==prev["start"] and R.psutil.Process(prev["pid"]).is_running():
                if A.LOCAL_ONLY and not prev.get("localOnly"):
                    ctypes.windll.user32.MessageBoxW(0,"普通模式仍在运行。请先退出原服务，再使用纯本地启动。","Seow",0)
                    sys.exit()
                # Shortcut reuse: focus the existing Seow window.
                if _focus_existing_window():sys.exit()
                launch(prev["url"]);sys.exit()
        except Exception:pass
    if restore:
        import re
        match=re.fullmatch(r"http://127\.0\.0\.1:([0-9]+)/#([a-zA-Z0-9_-]{43})",prev["url"])
        if not match:sys.exit(1)
        port=int(match.group(1));KEY=match.group(2)
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    host="127.0.0.1:"+str(server.server_port)
    url="http://"+host
    link=url+"/#"+KEY
    if "--test" in sys.argv:print(link,flush=True)
    else:cache.write_text(json.dumps(dict(pid=os.getpid(),start=R.psutil.Process().create_time(),url=link,localOnly=A.LOCAL_ONLY)))
    if not A.LOCAL_ONLY:R.start_quota_monitor()
    try:R.scan()
    except (OSError,ValueError,KeyError):pass
    bridge=None
    if "--test" not in sys.argv:
        try:bridge=mobile_bridge.start(J,api)
        except Exception:bridge=None
    if "--test" not in sys.argv and not restore:launch(link)
    server.timeout=2
    try:
        # With the loopback mobile bridge active Seow stays available while
        # this process is running, even if the Edge window is closed.  There is
        # still no cloud process: stopping Seow makes the bridge unreachable.
        tick_at=0
        scheduled=False
        while bridge is not None or time.time()-last<600 or J.active or scheduled:
            server.handle_request()
            if time.time()>=tick_at:
                tick_at=time.time()+5
                with J.lock:
                    scheduled=any(r.get("enabled") for item in J.tasks.values() for r in item.get("researchCrons",[]))
                if scheduled:
                    try:research.schedule.tick(J)
                    except OSError:pass
            if J.active or bridge is not None:last=time.time()
    finally:
        if bridge is not None:bridge.close()
        server.server_close()
