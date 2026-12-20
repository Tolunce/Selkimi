"""Local RTK summaries for repeated log runs only. Original messages and packets stay intact."""
import hashlib, os, re, subprocess
from pathlib import Path
from functools import lru_cache

EXE=Path(os.environ["LOCALAPPDATA"])/"TolunceTools/rtk/rtk.exe"
DIGEST="534d29b27c25a83c7f3787d88af9b2a7fd068850fbd057bd90b7cc47d7b605ac"
LOG=re.compile(r"^\s*(?:\d{4}-\d\d-\d\d[ T][0-9:.Z+-]+\s+)?\[?(?:INFO|DEBUG|WARN(?:ING)?|ERROR|TRACE|FATAL)\b")
@lru_cache(maxsize=1)
def verified(stamp):
    return hashlib.sha256(EXE.read_bytes()).hexdigest()==DIGEST

def compact(text):
    if len(text)<480 or not EXE.is_file():return text
    lines=text.splitlines(keepends=True)
    blocks=[]
    i=0
    while i<len(lines):
        j=i+1
        if LOG.match(lines[i]):
            while j<len(lines) and LOG.match(lines[j]):j+=1
        raw="".join(lines[i:j])
        if j-i>=8 and len(raw)>=480:
            from itertools import groupby
            runs=[(line,len(list(g))) for line,g in groupby(lines[i:j])]
            if len(runs)*2<=j-i:
                try:
                    if not verified(EXE.stat().st_mtime_ns):return text
                    result=subprocess.run([str(EXE),"log"],cwd=EXE.parent,input=raw.encode(),
                        capture_output=True,timeout=3,creationflags=subprocess.CREATE_NO_WINDOW,
                        env={**os.environ,"RTK_NO_TELEMETRY":"1"})
                    report=result.stdout.decode().strip()
                    short="[RTK 日志摘要]\n"+report+"\n"+"".join(
                        (f"×{n} " if n>1 else "")+line for line,n in runs)
                    if result.returncode==0 and report and len(short)<len(raw):raw=short
                except (OSError,subprocess.SubprocessError,UnicodeError):return text
        blocks.append(raw)
        i=j
    return "".join(blocks)

