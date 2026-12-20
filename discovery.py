import os
import re
import threading
import time
from pathlib import Path

HOME = Path.home()
SKIP = {"node_modules","venv","__pycache__","windows","program files","program files (x86)","programdata","appdata","system volume information","users","dist","build","target","site-packages","vendor"}
ROOTS = [HOME / name for name in ("Desktop","Documents","Downloads","source","Projects","OneDrive")]
ROOTS += [Path(f"{drive}:/") for drive in "CDEFG" if Path(f"{drive}:/").exists()]
cache = set()
updated = 0
lock = threading.Lock()

def scan():
    global cache,updated
    with lock:
        if time.monotonic()-updated<90 and updated:return
        found=set()
        for root in ROOTS:
            if not root.is_dir():continue
            depth=7 if root.parent==HOME else 4
            for parent,dirs,files in os.walk(root):
                base=Path(parent)
                dirs[:]=[d for d in dirs if not d.startswith((".","$")) and d.lower() not in SKIP and not (base/d).is_junction() and not (base/d).is_symlink()]
                if len(base.parts)-len(root.parts)>=depth:dirs.clear()
                if base!=root and (files or dirs):found.add(str(base))
        cache=found
        updated=time.monotonic()

def resolve(text,current,recent):
    direct=re.search(r"""[A-Za-z]:[\\/][^"<>|，。！？\n]+""",text)
    if direct:
        value=direct.group().strip()
        while value:
            folder=Path(value)
            if folder.is_dir() and folder.parent!=folder and folder!=HOME and not any(part.startswith(".") or part.lower() in SKIP-{"users"} for part in folder.parts[1:]):
                return str(folder.resolve())
            value=value.rpartition(" ")[0]
    scan()
    candidates=cache|{x for x in recent if x}|{str(Path(__file__).parent)}
    raw=text.strip().replace("/","\\").casefold()
    absolute=[p for p in candidates if p.casefold() in raw]
    if absolute:return max(absolute,key=len)
    names={}
    for p in candidates:
        name=Path(p).name.casefold()
        if len(name)<2 or len(name)>len(raw) or name not in raw:continue
        if raw!=name and not re.search(r"项目|工程|目录|代码|仓库|文件|打开|读取|查看|分析|修改|修复|检索|优化|开发|功能|检查|实现|添加|更新|搜索|看看|帮我|定位|重构",raw):continue
        if name in {"src","work","data","test","tests","assets","demo","lib","docs","images","config","output","outputs","backup","scripts","default","public","temp","项目","代码","文件","图片","资料","桌面","文档"} and raw!=name:continue
        if not re.search(r"(?<![a-z0-9_.-])"+re.escape(name)+r"(?![a-z0-9_.-])",raw):continue
        names.setdefault(name,[]).append(p)
    if not names:
        if re.search(r"(?:打开|找一下|切换到|读取|查看)\s*[^，。！？]{1,50}(?:项目|工程|仓库)",raw) and not any(x in raw for x in ("这个项目","当前项目","该项目","本项目")):
            raise ValueError("未找到对应项目，请使用完整目录名或绝对路径。")
        return current
    best=names[max(names,key=len)]
    if current in best:return current
    if len(best)>1:raise ValueError("发现同名目录，请在消息中写完整路径：\n"+"\n".join(sorted(best)[:6]))
    return best[0]

def access(text):
    if re.search("不要改|别改|仅查看|只读|只看|不修改|不要写|只分析|只检索|只检查|如何|怎么|能否|是否|为什么|只给方案",text):return "read"
    return "write" if re.search("修复|修改|重构|添加|写入|更新|改成|改为|优化|实现|新增|编写|新建|替换|改一下|加一个|开发|调整",text) else "read"

threading.Thread(target=scan,daemon=True).start()
