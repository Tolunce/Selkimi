import os, secrets, sys, subprocess as sp, time, threading, json, webbrowser, socket, urllib.request, hashlib, ctypes
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
if len(sys.argv)>1 and sys.argv[1] in ("--choose","--zip","--picture","--rea"):
    from tkinter import Tk,filedialog
    win=Tk();win.withdraw();win.attributes("-topmost",True)
    if sys.argv[1]=="--picture":
        d=filedialog.askopenfilename(title="选择本轮图片",filetypes=[("图片","*.png *.jpg *.jpeg *.webp *.bmp")])
    elif sys.argv[1]=="--rea":
        d=filedialog.askopenfilename(title="选择要检查的文件")
    else:
        d=filedialog.askdirectory(title="选择项目文件夹",mustexist=True) if sys.argv[1]=="--choose" else filedialog.askopenfilename(title="导入技能说明",filetypes=[("ZIP","*.zip")])
    sys.stdout.buffer.write(d.encode("utf-8"));sys.stdout.flush();win.destroy();sys.exit()
import jobs as J, resources as R, project as P
import workflows as W
import toolbox as TB
import models
import language_pref
import providers

HERE=Path(__file__).resolve().parent
KEY=secrets.token_urlsafe(32)
cache=R.DATA/"live.json"
last=time.time()
pending_projects={}
def ui_revision():
    h=hashlib.sha1()
    for name in ("index.html","app.js","ui.css"):
        p=HERE/name;st=p.stat()
        h.update(f"{name}:{st.st_mtime_ns}:{st.st_size}".encode())
    return h.hexdigest()[:16]

def _tolunce_windows():
    """Visible top-level Edge app windows whose title is our product."""
    u=ctypes.windll.user32;out=[]
    @ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p)
    def cb(h,l):
        try:
            if u.IsWindowVisible(h):
                n=u.GetWindowTextLengthW(h)
                if n:
                    b=ctypes.create_unicode_buffer(n+1);u.GetWindowTextW(h,b,n+1)
                    if b.value=="selkimi" or b.value.startswith(("selkimi - Microsoft Edge","Tolunce-1")):out.append(int(h))
        except Exception:pass
        return True
    try:u.EnumWindows(cb,0)
    except Exception:pass
    return out

def _focus_existing_window():
    hs=_tolunce_windows()
    if not hs:return False
    try:
        u=ctypes.windll.user32
        for h in hs[1:]:
            u.PostMessageW(h,0x0010,0,0)  # close old duplicate windows; keep the top-most one
        h=hs[0]
        if u.IsIconic(h):u.ShowWindow(h,9)
        u.SetForegroundWindow(h)
    except Exception:pass
    return True

def api(d):
    global last
    last=time.time()
    op=d["op"]
    tid=d.get("id","")
    if op=="state":
        out=J.state(tid);out["uiRevision"]=ui_revision();out["language"]=language_pref.get();return out
    if op=="language":return language_pref.get()
    if op=="setLanguage":return language_pref.set(d.get("ui"),d.get("reply"))
    if op=="externalConfig":return providers.admin()
    if op=="saveExternalConfig":return providers.save_config(d.get("providers") or [])
    if op=="models":return models.options()
    if op=="modelAccess":
        models.grant(d["allowed"],d.get("port"))
        return models.options()
    if op=="picture":
        if not models.prefs["allowed"]:raise ValueError("请先授权调用本机模型")
        path=R.run([sys.executable,__file__,"--picture"],300).stdout.decode("utf-8")
        if not path:return False
    if op=="skills":
        if d.get("refresh"):R.scan()
        return R.catalog()
    if op=="import":
        path=R.run([sys.executable,__file__,"--zip"],300).stdout.decode("utf-8")
        if path:return R.add_zip(path)
        return None
    if op=="viewskill":
        return R.content(d["value"])
    if op=="reacheck":
        path=R.run([sys.executable,__file__,"--rea"],300).stdout.decode("utf-8")
        if not path:return None
        return R.rea_check(path)
    if op=="refresh":
        threading.Thread(target=R.quota,daemon=True).start()
        for fn in (R.balance,R.refresh_vm):
            try:fn()
            except Exception:pass
        return True
    if op=="workflows":return W.load_all()
    if op=="workflowSave":return W.save(d.get("workflow") or {})
    if op=="workflowDelete":return W.delete(str(d.get("workflowId") or ""))
    if op=="workflowCompose":
        wf,warning=W.compose(d.get("text",""))
        return {"workflow":wf,"warning":warning}
    if op=="toolbox":
        return TB.toolbox_info()
    if op=="toolRun":
        with J.lock:
            t=J.tasks.get(tid)
            if not t:raise ValueError("任务不存在")
            if tid in J.active:raise ValueError("任务正在运行；请等它停止后再手动试运行工具")
        result=TB.execute(d.get("name",""),d.get("args") or {},t,actor="用户")
        with J.lock:J.save(t)
        return result
    if op=="ssh":return R.remote(d["host"],d["port"],d["command"],d["terminal"])
    if op=="hosts":return R.ssh_hosts()
    if op=="vm":return R.vm_action(d["vm"],d["kind"])
    if op=="recentProjects":
        with J.lock:
            recent=sorted(J.tasks.values(),key=lambda task:-task["time"])
            choices=[task["project"] for task in recent if task.get("project")]
            if HERE.name=="Tolunce-1":choices.append(str(HERE))
            return list(dict.fromkeys(choices))[:8]
    if op in ("pick","browseProject"):
        p=R.run([sys.executable,__file__,"--choose"],300).stdout.decode("utf-8")
        if not p:return ""
        root=Path(p).resolve()
        if root==Path(root.anchor) or root in (Path.home(),Path.home()/"Desktop",Path.home()/"Documents") or any(x in [root,*root.parents] for x in (R.DATA,Path.home()/".codex",Path.home()/".ssh",Path.home()/".dsh",Path(os.environ["SystemRoot"]))):
            raise ValueError("请指定独立项目的子目录。")
        if op=="browseProject":
            with J.lock:pending_projects[tid]=str(root)
            return str(root)
    with J.lock:
        if op=="new":return J.create()["id"]
        t=J.tasks[tid]
        if op=="stop":
            J.cancel_goal_resume(tid)
            if t.pop("goalRun",None) and tid not in J.active and t["status"]=="目标等待":t.update(status="已停止",error="")
            J.save(t)
            if tid in J.active:J.active[tid].set();t["status"]="停止中"
            return True
        if tid in J.active and op not in ("mode","modelChoice","gptAutoResume"):raise ValueError("请等待当前任务结束或先停止。")
        if op in ("mode","modelChoice") and (tid in J.active or t.get("goalRun")):
            choice=d["mode"] if op=="modelChoice" else d["value"]
            if choice not in ("auto","team","ds","gpt","external"):raise ValueError("本机模式仅支持新对话消息")
            if op=="modelChoice":
                ge=d.get("gptEffort",t.get("gptEffort","auto")); de=d.get("dsEffort",t.get("dsEffort","auto"))
                models.validate(choice,d["gpt"],d["ds"],d["local"],ge,de)
                ext=d.get("extModel",t.get("extModel",""))
                if ext and ext not in {x["id"] for x in providers.catalog()}:raise ValueError("外部模型配置已变化，请重新选择")
                t.update(gptModel=d["gpt"],dsModel=d["ds"],localModel=d["local"],gptEffort=ge,dsEffort=de,extModel=ext)
            t.update(mode=choice,liveMode=choice)
            J.save(t)
            return True
        if op=="continueGoal" and t.get("goalRun"):
            J.enqueue_goal(t,J.threading.Event())
            return True
        if op=="gptAutoResume":
            J.set_gpt_auto_resume(t,bool(d.get("value")))
            J.save(t)
            return True
        if op=="send":J.submit(t,d);return True
        if op=="previewPlan":J.resume_patch(t,preview=True);return True
        if op=="resumePatch":J.resume_patch(t);return True
        if op=="resumeReview":J.resume_review(t);return True
        if op=="openBranch":
            branch=t["branches"][int(d["index"])]
            path=Path(branch["progress" if d.get("progress") else "path"])
            if not path.is_dir() or not path.resolve().is_relative_to((R.DATA/"branches"/tid).resolve()):raise ValueError("目录已变动")
            os.startfile(str(path))
            return True
        if op=="package":
            entry=next(x for x in t.get("packages",[]) if x["id"]==d.get("package"))
            path=J.handoff.package_path(t,entry["id"])
            if not path.is_file():raise ValueError("交付包文件不存在")
            sp.Popen(["explorer.exe","/select,",str(path)],creationflags=sp.CREATE_NO_WINDOW)
            return True
        if op=="delete":
            (J.db/(tid+".json")).unlink(missing_ok=True)
            del J.tasks[tid]
            if not J.tasks:J.create()
            return True
        if op=="rename":t["title"]=d["value"].strip()[:56] or "新任务"
        elif op=="picture":t["picture"]=path
        elif op=="modelChoice":
            ge=d.get("gptEffort",t.get("gptEffort","auto")); de=d.get("dsEffort",t.get("dsEffort","auto"))
            models.validate(d["mode"],d["gpt"],d["ds"],d["local"],ge,de)
            ext=d.get("extModel",t.get("extModel",""))
            if ext and ext not in {x["id"] for x in providers.catalog()}:raise ValueError("外部模型配置已变化，请重新选择")
            t.update(mode=d["mode"],gptModel=d["gpt"],dsModel=d["ds"],localModel=d["local"],gptEffort=ge,dsEffort=de,extModel=ext)
        elif op=="pick":t["project"]=str(root)
        elif op=="setProject":
            selected=d.get("path","")
            if selected and selected!=str(HERE) and selected!=pending_projects.get(tid) and not any(item.get("project")==selected for item in J.tasks.values()):
                raise ValueError("请先选择项目目录")
            if selected and (not Path(selected).is_dir() or str(Path(selected).resolve())!=selected):raise ValueError("目录已变化，请重新选择")
            if selected!=t["project"]:
                t.pop("checkpoint",None)
                t["error"]=""
            t["project"]=selected
            t["access"]="full" if d.get("access")=="full" else "manual"
            pending_projects.pop(tid,None)
        elif op=="detach":t["project"]="";t.pop("checkpoint",None);t["error"]=""
        elif op=="mode" and d["value"] in ("auto","gpt","ds","team","external"):t["mode"]=d["value"]
        elif op=="select":t["skills"]=d["value"][:3]
        elif op=="undo" and t["changes"]:
            lastchange=t["changes"][-1];P.undo(lastchange);t["changes"].pop()
            t["messages"].append(dict(who="系统",text="已撤回 "+", ".join(lastchange["files"]),at=time.time()))
        elif op=="folder" and t["project"]:
            if not Path(t["project"]).is_dir():raise ValueError("文件夹不存在")
            os.startfile(t["project"])
        else:raise ValueError("操作无效")
        J.save(t)
        return True

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def answer(self,data,typ="application/json",code=200):
        if typ=="application/json":data=json.dumps(data,ensure_ascii=False).encode("utf-8")
        self.send_response(code);self.send_header("Content-Type",typ+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.send_header("Content-Length",str(len(data)));self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_GET(self):
        if self.headers.get("Host")!=host:return self.send_error(403)
        names={"/":("index.html","text/html"),"/app.js":("app.js","application/javascript"),"/ui.css":("ui.css","text/css"),"/icon.ico":("icon.ico","image/x-icon")}
        if self.path not in names:return self.send_error(404)
        f,k=names[self.path]
        self.answer((HERE/f).read_bytes(),k)
    def do_POST(self):
        if self.path!="/api" or self.headers.get("Host")!=host or self.headers.get("Origin",url)!=url or not secrets.compare_digest(self.headers.get("X-Desk",""),KEY):
            return self.send_error(403)
        try:
            n=int(self.headers["Content-Length"])
            if not 1<=n<300000:raise ValueError("请求过长")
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
                # Shortcut reuse: focus the existing selkimi window and close
                # stale duplicates instead of opening yet another app window.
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
    else:cache.write_text(json.dumps(dict(pid=os.getpid(),start=R.psutil.Process().create_time(),url=link)))
    R.start()
    if "--test" not in sys.argv:
        try:J.start_gpt_recovery_monitor()
        except Exception:pass
    if "--test" not in sys.argv:
        try:J.resume_saved_goals()
        except Exception:pass
    if "--test" not in sys.argv and not restore:launch(link)
    server.timeout=2
    while time.time()-last<600 or J.active:
        server.handle_request()
        if J.active:last=time.time()
    server.server_close()
