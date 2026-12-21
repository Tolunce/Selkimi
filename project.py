import os, re, json, uuid, hashlib, base64
from pathlib import Path
from resources import DATA
from flash import SENSITIVE

EXT=set("pyw conf ini cfg properties gradle bash sh bat ps1 sql go swift dart cs vue svelte less scss svg rst proto ipynb md txt csv json py js mjs ts tsx jsx css scss html xml yaml yml c cpp cc h hpp rs java go toml vue sql tex m matlab r svelte kotlin kt rb dart lua ino srv msg urdf xacro launch".split())
EXCLUDE=re.compile(r"(?i)password|credential|secret|private[._-]?key|id_rsa|token|passwd|\.env|\.pem|\.key|\.pfx")
def valid(rel):
    parts=rel.split("/")
    return 0<len(rel)<200 and all(re.fullmatch(r"[\w][\w .()+-]*",p)
        and not p.endswith((" ",".")) and not Path(p).is_reserved()
        and p.lower() not in ("node_modules","venv","__pycache__","target","dist","build") for p in parts
        ) and not EXCLUDE.search(rel) and (Path(rel).suffix.lower()[1:] in EXT or Path(rel).name.lower() in {"makefile","dockerfile","readme","license","procfile","gemfile","cmakelists.txt"})
def file_at(root,rel):
    if not valid(rel):raise ValueError("路径或类型未获准写入 "+rel[:90])
    p=root.joinpath(*rel.split("/"))
    if not p.resolve().is_relative_to(root) or any(q.is_symlink() or q.is_junction() for q in [p,*p.parents] if q!=root):
        raise ValueError("拒绝链接或项目外路径")
    if p.exists() and (not p.is_file() or p.stat().st_nlink>1):raise ValueError("目标不是普通文件")
    return p
def inventory(root,limit=None):
    files=[]
    for parent,dirs,names in os.walk(root):
        dirs[:]=[n for n in dirs if valid(n+"/a.py") and not (Path(parent)/n).is_junction() and not (Path(parent)/n).is_symlink() and not (Path(parent)/n/".git").exists()]
        for name in names:
            p=Path(parent)/name
            s=p.relative_to(root).as_posix()
            if valid(s) and not p.is_symlink() and p.is_file() and p.stat().st_nlink==1 and p.stat().st_size<=8000000:files.append(s)

            if limit and len(files)>=limit:return files
    return files
def inputs(root,files):
    before={}
    for name in files:
        p=file_at(root,name)
        if p.exists() and p.stat().st_size>8000000:raise ValueError("请拆分过大的项目文件 "+name)
        before[name]=p.read_bytes() if p.exists() else None
    body={k:None if v is None else v.decode("utf-8-sig").replace("\r\n","\n") for k,v in before.items()}
    if SENSITIVE.search(json.dumps(body,ensure_ascii=False)):raise ValueError("项目文件疑似含敏感信息，未发给群成员")
    return before,body
def parse(s):
    s=re.sub(r"^"+chr(96)+r"{3}\w*\s*|\s*"+chr(96)+r"{3}$","",s.strip())
    return json.loads(s)
def digest(b):
    return hashlib.sha256(b).hexdigest() if b is not None else None
def transfer(root,rel,b):
    p=file_at(root,rel)
    if b is None:
        p.unlink(missing_ok=True);return
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(".dual-"+uuid.uuid4().hex+".tmp")
    try:
        with tmp.open("xb") as f:f.write(b)
        os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
def planned_path(paths,value):
    if not isinstance(value,str):raise ValueError("缺少文件编号或路径")
    names=list(paths)
    if value in names:return value
    if re.fullmatch(r"F[1-9][0-9]?",value) and int(value[1:])<=len(names):
        return names[int(value[1:])-1]
    rel=value.replace(chr(92),"/").removeprefix("./")
    if not valid(rel):raise ValueError("路径不合法，请仅使用清单中的 F 编号")
    options=[n for n in names if n.casefold()==rel.casefold() or n.casefold().endswith("/"+rel.casefold())]
    if len(options)==1:return options[0]
    raise ValueError(("路径有多个匹配" if options else "路径不在方案中")+"："+rel[:120]+"，只允许使用清单中的 F 编号")

def preview(before,body,items):
    body=body.copy()
    changes={}
    for item in items:
        rel=planned_path(before,item["path"])
        prior=body[rel]
        if prior is None:
            if "create" not in item:raise ValueError("新文件缺少内容")
            body[rel]=item["create"]
        else:
            old=item.get("old")
            if not old or prior.count(old)!=1:raise ValueError("无法唯一匹配原文，未应用本步修改")
            body[rel]=prior.replace(old,item["new"],1)
        if not isinstance(body[rel],str) or not body[rel].strip():raise ValueError("不允许清空文件")
        new=body[rel]
        if before[rel] and b"\r\n" in before[rel]:new=new.replace("\n","\r\n")
        b=(b"\xef\xbb\xbf" if (before[rel] or b"").startswith(b"\xef\xbb\xbf") else b"")+new.encode("utf-8")
        changes[rel]=b
    changes={r:v for r,v in changes.items() if v!=before[r]}
    if not changes:raise ValueError("本步没有可应用的改动")
    for rel in changes:
        if rel.endswith(".py"):compile(body[rel],rel,"exec")
        if rel.endswith(".json"):json.loads(body[rel])
    return changes

def commit(root,before,changes):
    for rel in changes:
        p=file_at(root,rel)
        if (p.read_bytes() if p.exists() else None)!=before[rel]:raise ValueError("文件已由其他程序改动，请刷新后再试")
    index=uuid.uuid4().hex
    backup=DATA/"backups"/(index+".json")
    backup.parent.mkdir(exist_ok=True)
    backup.write_text(json.dumps({"root":str(root),"files":{k:[base64.b64encode(before[k]).decode() if before[k] is not None else None,digest(v)] for k,v in changes.items()}}),encoding="utf-8")
    done=[]
    try:
        for rel,v in changes.items():transfer(root,rel,v);done.append(rel)
    except Exception:
        for rel in done:transfer(root,rel,before[rel])
        raise
    return {"id":index,"files":done}

def apply(root,before,body,items):
    return commit(root,before,preview(before,body,items))
def undo(record):
    d=json.loads((DATA/"backups"/(record["id"]+".json")).read_text(encoding="utf-8"))
    root=Path(d["root"])
    if root.resolve()!=root:raise ValueError("项目路径已变化")
    for rel,(b,h) in d["files"].items():
        p=file_at(root,rel)
        if not p.is_file() or digest(p.read_bytes())!=h:raise ValueError("文件已变化，为保护后续修改没有撤回。")
    for rel,(b,h) in d["files"].items():transfer(root,rel,base64.b64decode(b) if b is not None else None)
