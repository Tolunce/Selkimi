"""Offline routing and bounded dependency scheduling. No model, disk or network access."""
import json
import re
from pathlib import PurePosixPath

PRESETS = {
    "economy": ("省额", 10, 2, 3, 1),
    "balanced": ("均衡", 18, 4, 4, 2),
    "deep": ("深入", 28, 7, 6, 2),
}
TYPES = [
    ("故障修复", r"修复|报错|修好|排查|崩溃|失败|异常|bug|debug|\bfix\b|crash", "定位触发输入和调用点 → 核实根因 → 最小修正 → 对照失败用例和正常路径"),
    ("架构改造", r"架构|迁移|重构|解耦|分布式|重写|refactor|migrat|architect", "梳理依赖和不变量 → 设计兼容边界 → 分阶段改造 → 检查回退与回归"),
    ("性能优化", r"性能|提速|吞吐|时延|耗时|延迟|内存|卡顿|performance|latency", "定义基线和工作负载 → 取证热点 → 局部优化 → 用同口径复测"),
    ("审查", r"审查|审计|评审|review|audit", "按约束找证据 → 检查失败路径 → 按影响列出位置和修复建议"),
    ("数据处理", r"数据清洗|数据分析|统计|数据集|表格|csv|excel|dataset|data analysis", "确认字段与口径 → 检查缺失和重复 → 处理 → 抽样与总量核对"),
    ("文档", r"文档|说明书|翻译|摘要|润色|readme|document|summariz|translate", "查证原始材料 → 按受众整理 → 核对术语、示例和引用"),
    ("功能开发", r"功能|实现|开发|添加|新增|增加|改造|接入|implement|feature|\badd\b", "确定入口与接口契约 → 完成最小可用改动 → 检查边界与集成"),
    ("验证", r"测试|用例|回归|\btests?\b", "梳理行为契约 → 构造成功和失败输入 → 核对断言和覆盖缺口"),
    ("项目理解", r"入口|调用|文件|目录|解释|列出|查找|定位|结构|在哪|哪里|explain|locate|list\b", "定位入口 → 追踪引用 → 用文件与符号回答"),
]
HARD = r"架构|重构|跨模块|全栈|并发|多线程|死锁|迁移|分布式|根因|推导|证明|性能瓶颈|深度优化|重写|多模块|refactor|architect|migrat|concurren|distributed"
RISK = r"鉴权|权限|认证|登录|支付|账单|删除|生产环境|隐私|事务|数据库迁移|数据丢失|安全审计|payment|authenticat|authoriz|delete|production|rollback"
WRITE = r"修改|更改|实现|修复|修好|改成|改为|新增|优化|调整|创建|新建|接入|添加|增加|补上|补齐|补充测试|编写|开发|重构|重写|更新|替换|改一下|改掉|改下|写入|加上|加一个|迁移|完善|改造|帮我改|落地|\b(?:edit|fix|add|change|create|implement|modify|update|refactor|replace|write|build)\b"
READ = r"只读|只看|仅查|先看|只查|仅分析|先分析|只分析|只解释|只给|仅给|只需.{0,4}(?:方案|建议)|(?:不需要|禁止|无需|不要|别|不准|不得|先不|暂不|不)(?:再|做|对项目|直接|实际|自动|进行|做任何|做任何文件)?(?:改|修|动|写|编辑|变更|落地|实现|执行|创建|重构|更新|提交|碰)|如何|怎么(?:改|修|实现|优化)|能否|可否|为什么|是否|建议|可行性|方案即可|计划即可|read.only|do not (?:edit|modify|change|write)|no edits|how (?:do|to|can|would)|plan only"
SPLIT = r"并行|分别|独立检查|多模块|前后端|前端.{0,24}后端|客户端.{0,24}服务端|parallel|independently|frontend.{0,24}backend"
EXT = r"pyw?|js|jsx|mjs|ts|tsx|css|vue|html|md|txt|java|go|rs|cpp|c|h|cs|kt|swift|dart|rb|php|sql|json|ya?ml|toml|xml|csv|ipynb|m|ino|ps1|sh"
PATH = re.compile(r"(?:(?:[\w.-]+/)*[a-zA-Z0-9_.-]+)\.(?:"+EXT+r")(?![a-zA-Z0-9])",re.I)
STACKS = {"Python":{".py",".pyw",".ipynb"}, "前端":{".tsx",".jsx",".vue",".css",".html"},
          "JS/TS":{".ts",".js",".mjs"}, "C/C++":{".cpp",".h",".c",".ino"}, "JVM":{".java",".kt"},
          "Go":{".go"}, "Rust":{".rs"}, "SQL":{".sql"}, "MATLAB":{".m"}, "C#":{".cs"}}


def matches(pattern, text):
    return bool(re.search(pattern, text, re.I))


def model_limit(text):
    gpt = matches(r"(?:只用|仅用|只让|仅让|只允许|只使用|仅使用)\s*GPT|(?:不要用|禁用|不用|禁止|不使用|不要发给)\s*(?:DS|DeepSeek)|GPT.only", text)
    ds = matches(r"(?:只用|仅用|只让|仅让|只允许|只使用|仅使用)\s*(?:DeepSeek|DS)|(?:不要用|禁用|不用|禁止|不使用|不要发给)\s*GPT|(?:DS|DeepSeek).only", text)
    if gpt and ds:return "conflict"
    if matches(r"(?:不|禁止|严禁|不许|不得|不要|不能|不可)(?:向外|使用|调用|走|发给|连接)?(?:外发|联网|云端|云模型|上传|外传|外部|远程)|(?:只|仅|限)(?:能|在|限|允许|使用|用|允许使用|能在|限于)?(?:本机|本地)|本地模型|本机模型|离线(?:执行|运行|处理)|\b(?:local.only|offline|no cloud|no network)\b",text):
        return "none"
    return "GPT" if gpt else "DS" if ds else ""


def profile(files, query, named):
    """Rank approved relative paths locally. Do not infer framework versions from filenames."""
    terms = set(re.findall(r"[a-z0-9_]{3,}",query.lower()))
    for pat, words in [(r"登录|认证|鉴权","auth login"),(r"路由|分工","route dispatch"),(r"测试","test spec"),
                       (r"前端|页面|界面","view page ui app"),(r"后端|接口","api server"),(r"导出","export")]:
        if matches(pat,query):
            terms.update(words.split())
    def weight(path):
        p=PurePosixPath(path.lower())
        return (100 if p.as_posix() in named else 40 if p.name in named else 0) + (
            12 if any(t in p.as_posix() for t in terms) else 0) + (
            6 if p.stem in ("main","app","index","readme","server","package","pyproject","requirements","cargo") else 0) + (
            3 if matches(r"test|spec",p.name) else 0) - min(len(p.parts),5)
    exts={PurePosixPath(p).suffix.lower() for p in files}
    stack=[k for k,v in STACKS.items() if v & exts]
    candidates=sorted(files,key=lambda p:(-weight(p),len(p),p))[:18]
    return stack, candidates


def route(text, files=(), *, allow_edits=False, preset="balanced", remaining=None, ds_available=True,
          strategy="auto",budgets=PRESETS,pin=None):
    if not isinstance(text,str) or not text.strip() or preset not in PRESETS:
        raise ValueError("需要非空任务和有效预算档位")
    query=re.split(r"\n(?:材料[：:]|原文[：:]|附件[：:]|正文[：:]|\x60\x60\x60)",text,1)[0].strip()
    paths=re.sub(r"(?<=[\u4e00-\u9fff])(?=[a-zA-Z0-9_])"," ",query.replace("\\","/"))
    named=list(dict.fromkeys(PATH.findall(paths)))[:16]
    stack,candidates=profile(files,query,{p.lower() for p in named})
    kind,_,chain=next((r for r in TYPES if matches(r[1],query)),("综合任务","","明确交付与约束 → 查证项目材料 → 完成任务 → 核对证据"))
    if pin is None:pin=model_limit(query)
    risk=matches(RISK,query)
    split=matches(SPLIT,query) or strategy=="team"
    hard=matches(HARD,query) or len(named)>=3 or risk or split or len(query)>1600
    read_only=matches(READ,query) or matches(r"(?:不|禁止|别|无需|切勿|勿)(?:要|能|可|得|必|允许)?[^，。；\n]{0,18}(?:修改|改动|变更|写入|编辑|动文件|更改)|(?:只|仅)(?:需|做|进行)?(?:审查|评审|核对|分析|解释|检查|给出|查看|阅读|评估)|(?:解释|分析|审查|核对|检查|看看|阅读|讲解|查看).{0,20}实现(?:逻辑|原理|方式|细节|过程|代码)|without (?:editing|changing|modifying)|don.t (?:edit|change|modify)",query)
    intent=matches(WRITE,query) and not read_only
    low=remaining is not None and remaining<=10
    can_gpt=pin not in ("DS","none") and (remaining is None or remaining>0)
    can_ds=pin not in ("GPT","none") and ds_available
    write=bool(intent and allow_edits and can_ds and can_gpt and strategy!="review")
    simple=not hard and not intent and kind in ("文档","项目理解","数据处理") and len(named)<2
    difficulty="复杂" if hard else "简单" if simple else "常规"
    label,calls,gpt_calls,max_tasks,parallel=budgets[preset]
    if strategy=="serial":parallel=1
    if low and can_ds:
        gpt_calls=min(gpt_calls,1)
    if not can_gpt:gpt_calls=0
    reason=[]
    if low:reason.append("GPT 剩余窗口偏低")
    if pin:reason.append("本轮限制 "+pin)
    if risk:reason.append("涉及高影响操作")
    if split:reason.append("存在可拆分目标")
    if intent and not allow_edits:reason.append("项目只读，交付方案")
    if intent and allow_edits and not write:reason.append("缺少独立复核模型，仅给出建议")
    if not can_gpt and not can_ds:reason.append("没有符合要求的可用模型")
    # A project write always has two distinct model roles. Unknown target paths need a plan.
    manual=matches(r"分工|协作|独立复核|交叉验证|多智能体|multi.agent",query)
    planner=bool((write and (hard or not named)) or ((split or manual) and can_ds and can_gpt))
    review=bool(write or (can_ds and can_gpt and (planner or risk or manual or strategy=="review" or kind=="审查" or
                 (hard and kind in ("故障修复","性能优化")))))
    worker="DS" if can_ds else "GPT" if can_gpt else ""
    if can_gpt and not review and (hard or (preset=="deep" and not simple)) and not (low and can_ds):
        worker="GPT"
    leader=("GPT" if can_gpt and not low and preset!="economy" else "DS") if planner else ""
    if not worker:leader=""
    if not planner:reason.append("本地分流，省去模型规划")
    if write:reason.append("暂存后逐项独立复核")
    elif not review:reason.append("单人处理，避免重复交接")
    scope=re.search(r"(?:只|仅)(?:能|允许|可以)?(?:修改|改动?|动|写入?|在(?!本地|本机)|编辑)|only (?:modify|edit|change)",query,re.I)
    allowed=None
    if scope:
        section=re.split(r"[;；。\n]|(?:中|内)(?:修复|实现|改|编|写)|[,，]\s*(?:不要|禁止|不改|其余|不能|不得|参考|保留)",query[scope.end():],1)[0]
        allowed=PATH.findall(re.sub(r"(?<=[\u4e00-\u9fff])(?=[a-zA-Z0-9_])"," ",section.replace("\\","/")))
    return dict(kind=kind,difficulty=difficulty,chain=chain,stack=stack,candidates=candidates,named=named,allowed=allowed,
                reason=" · ".join(reason),preset=preset,label=label,limit=calls,gptLimit=gpt_calls,
                maxTasks=max_tasks,parallel=parallel,planner=leader,worker=worker,reviewer="GPT" if review else "",
                write=write,intent=intent,risk=risk,canEscalate=can_gpt and worker=="DS" and not review)


def validate_plan(raw, policy, valid_path=None):
    """IDs, dependency arcs and exact single-writer file ownership are host constraints."""
    if isinstance(raw,str):
        raw=json.loads(re.sub(r"^\s*\x60{3}(?:json)?\s*|\s*\x60{3}\s*$","",raw,flags=re.I))
    steps=raw.get("steps") if isinstance(raw,dict) else None
    if not isinstance(steps,list) or not 1<=len(steps)<=policy["maxTasks"]:
        raise ValueError("任务数不符合预算")
    ids=set()
    owned=set()
    result=[]
    for s in steps:
        if not isinstance(s,dict):raise ValueError("任务卡格式不正确")
        sid=s.get("id")
        if not isinstance(sid,str) or not re.fullmatch(r"T[1-9]",sid) or sid in ids:
            raise ValueError("任务编号无效或重复")
        ids.add(sid)
        if not all(isinstance(s.get(k),str) and 0<len(s[k].strip())<=500 for k in ("task","accept")):
            raise ValueError("缺少具体任务或验收条件")
        deps=s.get("needs")
        files=s.get("files")
        if not isinstance(deps,list) or not all(isinstance(x,str) for x in deps) or len(deps)!=len(set(deps)):
            raise ValueError("依赖格式错误")
        if not isinstance(files,list) or (files and not policy["write"]):
            raise ValueError("本轮不允许写入或文件清单无效")
        for path in files:
            if (not isinstance(path,str) or not re.fullmatch(r"[\w .()+/-]{1,199}",path)
                or any(part in ("",".","..") or part.startswith(".") or part.endswith((" ",".")) for part in path.split("/"))
                or (valid_path and not valid_path(path))):
                raise ValueError("需要项目内精确文件名")
            if path.casefold() in owned:raise ValueError("同一文件只能分给一张任务卡")
            if policy.get("allowed") is not None and path not in policy["allowed"]:raise ValueError("超出明确授权的文件范围")
            owned.add(path.casefold())
        result.append(dict(id=sid,task=s["task"].strip(),accept=s["accept"].strip(),needs=deps,files=files))
    if len(owned)>12 or policy["write"] and not owned:
        raise ValueError("实施任务需要 1 至 12 个明确文件")
    batches(result,policy["parallel"])
    return result


def batches(steps, parallel=2, done=()):
    complete=set(done)
    waves=[]
    while any(s["id"] not in complete for s in steps):
        ready=[s for s in steps if s["id"] not in complete and set(s["needs"])<=complete]
        if not ready:raise ValueError("依赖缺失或成环")
        # Never overlap a write with another task on the same staged workspace.
        wave=[s["id"] for s in ready if not s["files"]][:max(1,parallel)] or [ready[0]["id"]]
        complete.update(wave)
        waves.append(wave)
    return waves


def affected(steps, targets):
    dirty=set(targets)
    if not dirty or not dirty<={s["id"] for s in steps}:raise ValueError("返工目标不明确")
    for wave in batches(steps):
        dirty.update(s["id"] for s in steps if s["id"] in wave and dirty.intersection(s["needs"]))
    return dirty


if __name__=="__main__":
    import sys
    try:
        data=json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        plan=data.pop("plan",None)
        result=route(**data)
        if plan is not None:
            steps=validate_plan(plan,result)
            result.update(steps=steps,batches=batches(steps,result["parallel"]))
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,TypeError,AttributeError) as exc:
        sys.exit("输入无效："+str(exc))
