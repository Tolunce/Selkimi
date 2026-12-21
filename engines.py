import json, os, re, shutil, subprocess as sp, tempfile, threading
from pathlib import Path
from contextlib import contextmanager
import flash
import reasoning
import language_pref

HERE = Path(__file__).resolve().parent
HIDE = sp.CREATE_NO_WINDOW

def codex_home():
    """A Selkimi-owned Codex home, decoupled from the standalone GPT app.

    Codex app-server normally reads ~/.codex/config.toml.  When the user
    changes reasoning depth in the standalone GPT client, that shared file
    changes too.  Selkimi keeps its own CODEX_HOME, mirrors only the login
    token and default model name, and always passes an explicit per-task
    reasoning effort, so external changes cannot leak into Selkimi.
    """
    try:
        src=Path.home()/".codex";auth=src/"auth.json"
        if not auth.is_file():return None
        home=Path(os.environ["LOCALAPPDATA"])/"DualDeskData"/"codex-home";home.mkdir(parents=True,exist_ok=True)
        dst=home/"auth.json"
        try:
            if not dst.exists() or auth.stat().st_mtime_ns>dst.stat().st_mtime_ns:shutil.copy2(auth,dst)
        except OSError:pass
        model=""
        try:
            m=re.search(r'(?m)^\s*model\s*=\s*"([^"\r\n]+)"',(src/"config.toml").read_text(encoding="utf-8-sig"))
            if m:model=m.group(1)
        except Exception:pass
        conf=("# managed by Selkimi; reasoning depth lives in Selkimi task settings, never here.\n"
              +(f'model = "{model}"\n' if model else ""))
        try:
            if not (home/"config.toml").exists() or (home/"config.toml").read_text(encoding="utf-8")!=conf:
                (home/"config.toml").write_text(conf,encoding="utf-8")
        except OSError:pass
        return home
    except Exception:return None

def locate():
    found = shutil.which("codex.exe")
    if found:
        return found
    candidate = HERE / "codex-path.txt"
    if candidate.exists():
        p = Path(candidate.read_text(encoding="utf-8-sig").strip())
        if p.is_file():
            return str(p)
    ps = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    res = sp.run([ps, "-NoProfile", "-Command", "(Get-AppxPackage OpenAI.Codex).InstallLocation"],
                 capture_output=True, timeout=12, creationflags=HIDE)
    p = Path(res.stdout.decode(errors="ignore").strip()) / "app/resources/codex.exe"
    if p.is_file() and p.is_absolute():
        return str(p)
    raise ValueError("未找到 Codex，请检查桌面客户端。")

class Stopped(Exception): pass

def stop(p):
    if p.poll() is not None: return
    try:
        sp.run(["taskkill.exe", "/PID", str(p.pid), "/T", "/F"], timeout=4, capture_output=True, creationflags=HIDE)
    except (OSError, sp.TimeoutExpired):
        pass
    if p.poll() is None: p.kill()

@contextmanager
def running(cmd, wd, cancel, timeout, extra_env=None):
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(
        ("CODEX_", "DSH_", "DEEPSEEK_", "NODE_OPTIONS","NODE_PATH","OPENAI_API_KEY"))}
    if extra_env:env.update(extra_env)
    if cancel.is_set(): raise Stopped()
    p = sp.Popen(cmd, cwd=wd, env=env, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, creationflags=HIDE)
    done = threading.Event()
    expired = threading.Event()
    def watch():
        for i in range(timeout*5):
            if done.wait(.2): return
            if cancel.is_set(): break
        else: expired.set()
        stop(p)
    t = threading.Thread(target=watch, daemon=True)
    t.start()
    try:
        yield p
    finally:
        done.set()
        t.join(5)
        if not p.stdin.closed: p.stdin.close()
        try: p.wait(timeout=1.5)
        except sp.TimeoutExpired: stop(p)
        p.stdout.close()
        if cancel.is_set(): raise Stopped()
        if expired.is_set(): raise TimeoutError("等待超时。没有自动重试。")

DS_MODELS = {"deepseek-flash": "DeepSeek Flash", "deepseek-v4-pro": "DeepSeek V4 Pro"}
DS_SPECS = {
    "off": ("flash.yml", 90),
    "low": ("low.yml", 120),
    "high": ("high.yml", 240),
    "max": ("max.yml", 420),
}

def ds(prompt, stream, cancel, effort="low", selected="deepseek-flash"):
    # Older call sites passed a bool; translate it so external callers keep working.
    if isinstance(effort, bool):
        effort = "low" if effort else "max"
    if effort not in DS_SPECS:
        raise ValueError("未知的 DS 思考深度")
    if selected not in DS_MODELS:
        raise ValueError("未知的 DeepSeek 模型")
    patch_name, timeout = DS_SPECS[effort]
    patch = HERE / "provider-defaults" / patch_name
    prompt = flash.prepare(prompt + language_pref.directive(), None, workbench=True)
    with tempfile.TemporaryDirectory(prefix="dual-ds-") as wd:
        if selected != "deepseek-flash":
            template = patch.read_text(encoding="utf-8-sig")
            patch = Path(wd) / patch.name
            patch.write_text(template.replace("model: deepseek-flash", "model: "+selected), encoding="utf-8")
        flash.check(wd,patch,selected)
        cmd = [str(flash.DSH), "headless", "--patch", str(patch),
               "--permission-mode", "read-only", "--approval-policy", "never", "--json", "-"]
        with running(cmd, wd, cancel, timeout) as p:
            p.stdin.write(prompt.encode("utf-8"))
            p.stdin.close()
            raw = bytearray()
            for line in p.stdout:
                raw.extend(line)
                if not line.startswith(b"{"): continue
                e = json.loads(line)
                if e.get("type") == "text": stream(e["text"])
            result = sp.CompletedProcess(cmd,p.wait(),bytes(raw))
            answer, usage = flash.parse(result)
            usage["effort"] = effort
            return answer, usage

def gpt(prompt, stream, cancel, selected="", *, review=False, planning=False, effort="xhigh", tools_enabled=False,images=None):
    effort = effort if effort in reasoning.GPT_EFFORTS else "high"
    cmd = [locate(),"app-server","--stdio"]
    home=codex_home()
    extra={"CODEX_HOME":str(home)} if home else None
    with tempfile.TemporaryDirectory(prefix="dual-gpt-") as wd, running(cmd, wd, cancel, 420, extra_env=extra) as p:
        def send(method, params, n=None):
            obj = {"method":method, "params":params}
            if n is not None: obj["id"]=n
            p.stdin.write((json.dumps(obj,ensure_ascii=False)+"\n").encode("utf-8"))
            p.stdin.flush()
        init={"clientInfo":{"name":"dual_desk","title":"Selkimi","version":"1.4.0"}}
        init["capabilities"]={"experimentalApi":True}
        base_instr="你是 Selkimi 群成员。只依据提供的材料与本轮分工协作。禁止直接访问系统、文件和网络。"
        dev_instr=("只使用本轮声明的群工具文本协议。未收到成功回执时不得声称已执行。"
                   if tools_enabled else "本步只处理文字，不调用工具。按指定格式直接作答。")
        dev_instr += language_pref.directive()
        send("initialize",init,1)
        full, usage, tid, model = [], {}, "", ""
        for line in p.stdout:
            if not line.startswith(b"{"): continue
            e = json.loads(line)
            n,m,a,r = e.get("id"),e.get("method"),e.get("params",{}),e.get("result",{})
            if n is not None and m:
                raise ValueError("此对话不执行外部操作。请在 Codex 中处理该请求。")
            if "error" in e:
                raise ValueError("GPT 接入失败。"+str(e["error"].get("data",{}).get("code","") if isinstance(e["error"].get("data"),dict) else "")+" "+str(e["error"].get("message","请检查 Codex 登录。")))
            if n==1:
                send("initialized",{})
                send("thread/start",{"ephemeral":True, "approvalPolicy":"never","sandbox":"read-only",
                     **({"baseInstructions":base_instr,
                         "selectedCapabilityRoots":[],"environments":[],"dynamicTools":[]}),
                     **({"model":selected} if selected else {}),
                     "cwd":wd,"config":{"model_reasoning_effort":effort,"web_search":"disabled"},
                     "developerInstructions":dev_instr},2)
            elif n==2:
                tid=r["thread"]["id"]
                model=r.get("model","GPT")
                if selected and model != selected:
                    raise ValueError("Codex 返回了不同的模型，请重新选择。")
                inputs=[{"type":"text","text":prompt}]+[{"type":"image","url":u} for u in (images or [])]
                send("turn/start",{"threadId":tid,"effort":effort,"input":inputs},3)
            elif m=="item/agentMessage/delta":
                stream(a["delta"])
            elif m=="item/completed":
                item=a.get("item",{})
                if item.get("type")=="agentMessage": full.append(item.get("text",""))
            elif m=="thread/tokenUsage/updated":
                usage=a["tokenUsage"]["total"]
            elif m=="turn/completed":
                turn=a["turn"]
                if turn["status"]!="completed":
                    raise ValueError("GPT 未完成。"+str((turn.get("error") or {}).get("codexErrorInfo",""))+" "+str((turn.get("error") or {}).get("message","请检查 Codex 登录和余额。")))
                if not full: raise ValueError("GPT 未返回文本。")
                return "\n\n".join(full), {**usage,"model":model,"effort":effort}
        raise ValueError("Codex 服务退出，请检查登录状态。")
