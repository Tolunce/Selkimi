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
import providers,longterm

HERE=Path(__file__).resolve().parent
KEY=secrets.token_urlsafe(32)
cache=R.DATA/"live.json"
last=time.time()
pending_projects={}
# The asset allowlist also drives the client refresh check.
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui.css": ("ui.css", "text/css"),
    "/icon.ico": ("icon.ico", "image/x-icon"),
    **{"/" + name: (name, "application/javascript")
       for name in ("art.js", "app.js", "workflow.js")},
}

def ui_revision():
    h=hashlib.sha1()
    for name, _ in ASSETS.values():
        st=(HERE/name).stat()
        h.update(f"{name}:{st.st_mtime_ns}:{st.st_size}".encode())
    return h.hexdigest()[:16]

def _selkimi_windows():
    """Visible top-level Edge app windows whose title is our product."""
    u=ctypes.windll.user32;out=[]
    @ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p)
    def cb(h,l):
        try:
            if u.IsWindowVisible(h):
                n=u.GetWindowTextLengthW(h)
                if n:
                    b=ctypes.create_unicode_buffer(n+1);u.GetWindowTextW(h,b,n+1)
                    if b.value.casefold()=="selkimi" or b.value.casefold().startswith("selkimi - microsoft edge"):out.append(int(h))
        except Exception:pass
        return True
    try:u.EnumWindows(cb,0)
    except Exception:pass
    return out

def _focus_existing_window():
    hs=_selkimi_windows()
    if not hs:return False
    try:
        u=ctypes.windll.user32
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
        out=J.state(tid)
        out['uiRevision']=ui_revision()
        return out
    if op=="externalConfig":return providers.admin()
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
    with J.lock:
        if op=="new":return J.create()['id']
        if op=="saveExternalConfig":
            if J.active:raise ValueError('请在协作结束后再更换服务配置。')
            return providers.save_config(d.get("providers") or [])
        if op=="workflows":return W.load_all()
        if op=="workflowSave":return W.save(J.validate(d['flow'],False))
        if op=="workflowDelete":return W.delete(d['workflowId'])
        t=J.tasks[tid]
        if op=="longHorizonOpen":return longterm.reveal(t,d.get("run") or "")
        if op=="longHorizonInfo":return longterm.info(t,d.get("run") or "")
        if op=="interject":
            if t.get("turn"):return J.group_send(t,d,True)
            if tid not in J.active:raise ValueError("任务已结束")
            G.guard_request(t,d["text"])
            return J.interject(t,d["text"])
        if op in ("send","steer"):
            if d.get('groupVersion')!=2:raise ValueError('请刷新工作台。')
            return J.group_send(t,d,op=='steer')
        if op=="stop":return J.group_stop(t,d.get('turn'))
        if tid in J.active:raise ValueError('群里正在协作，结束后可以调整设置。')
        if op=='rename':
            title=str(d.get('title','')).strip()[:70]
            if title:t['title']=title
        elif op=='useWorkflow':
            wf=J.validate(d['flow'])
            t.update(groupFlow=wf,dsModel=d.get('dsModel','deepseek-flash'),assignments=[],steps=[])
        elif op=='select':
            t.update(skills=list(dict.fromkeys(i for i in d['skills'] if i in R.skills)),
                     allSkills=bool(d.get('allSkills')),autoSkills=[])
        elif op=='project':
            path=d.get('path','')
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
            t.update(project=path,legacyProject='',rootIdentity=G.identity(root) if path else None,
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
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.send_header("Content-Length",str(len(data)));self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_GET(self):
        if self.headers.get("Host")!=host:return self.send_error(403)
        if self.path not in ASSETS:return self.send_error(404)
        f,k=ASSETS[self.path]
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
                # Shortcut reuse: focus the existing Selkimi window.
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
    try:R.scan()
    except (OSError,ValueError,KeyError):pass
    if "--test" not in sys.argv and not restore:launch(link)
    server.timeout=2
    while time.time()-last<600 or J.active:
        server.handle_request()
        if J.active:last=time.time()
    server.server_close()
