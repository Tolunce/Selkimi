"""Reasoning-depth settings and automatic selection for Tolunce-1.

Two independent settings:
  * ``gptEffort``  (龙妈 / GPT): auto | low | medium | high | xhigh | max | ultra | persistent
  * ``dsEffort``   (肥鱼 / DS): auto | off | low | high | max

The special value ``auto`` is resolved per call from the task's assessed
complexity and the call's role. An explicit custom setting wins; an explicit
depth request in the latest user message also wins over the heuristic.
"""
import re
import unicodedata

DS_EFFORTS = ("off", "low", "high", "max")
GPT_EFFORTS = ("low", "medium", "high", "xhigh", "max", "ultra", "persistent")
DS_RANK = {name: index for index, name in enumerate(DS_EFFORTS)}
GPT_RANK = {name: index for index, name in enumerate(GPT_EFFORTS)}
DISPLAY = {
    "off": "Off", "low": "Low", "medium": "Medium", "high": "High",
    "xhigh": "xhigh", "max": "Max", "ultra": "Ultra", "persistent": "Persistent",
}
COMPLEXITIES = ("simple", "medium", "complex")

HARD_RE = re.compile(
    r"架构|系统设计|重构|并发|死锁|竞态|严格证明|推导|根因|安全审计|代码审查|深度分析|"
    r"复杂|多文件|跨文件|兼容性|回归测试|性能分析|性能优化|全面|从零|完整实现|故障|"
    r"排查|算法|统计建模|实验设计|严格论证|形式化|分布式|数据库迁移|安全加固|"
    r"\b(?:architecture|concurrent|deadlock|race condition|root cause|refactor|prove|proof|"
    r"audit|benchmark|statistical model|full implementation|multi-file|cross-file)\b",
    re.I,
)
SIMPLE_RE = re.compile(
    r"^(?:请|帮我)?(?:翻译|改写|润色|总结|概括|提取|列出|格式化|整理|分类|生成摘要|解释一下|解释|问好|问候)"
    r"|^(?:translate|summarize|rewrite|format|list|extract)\b",
    re.I,
)
LEVEL_WORD = (
    r"off|low|medium|high|xhigh|max|ultra|persistent|"
    r"关闭|关掉|不思考|不推理|最低|低|中等|中|较高|高|最高|拉满|最大"
)
LEVEL_ALIASES = {
    "off": "off", "关闭": "off", "关掉": "off", "不思考": "off", "不推理": "off",
    "low": "low", "最低": "low", "低": "low",
    "medium": "medium", "中等": "medium", "中": "medium",
    "high": "high", "高": "high", "较高": "high",
    "xhigh": "xhigh", "max": "max", "最大": "max", "最高": "max", "拉满": "max",
    "ultra": "ultra", "persistent": "persistent",
}
LEVEL_PATTERNS = [
    re.compile(r"(?:思考|推理|reasoning|effort)\s*(?:深度|强度|水平|模式|级别|effort)?\s*(?:设为|调到|调为|用|使用|为|[:：=]|to|at)?\s*(" + LEVEL_WORD + r")", re.I),
    re.compile(r"(?:用|使用|按|以|开启|调到|切到|切换到|改成|改为|设为)\s*(" + LEVEL_WORD + r")\s*(?:的)?\s*(?:思考|推理|强度|深度|模式)"),
    re.compile(r"(关闭|关掉|不要|不用|不开启|禁用|跳过)\s*(?:深度)?(?:思考|推理)"),
    re.compile(r"(最低|最低|低|高|较高|最高|拉满|最大)\s*(?:的)?\s*(?:思考|推理)"),
]
ROLE_RE = {
    "GPT": re.compile(r"龙妈|龙媽|(?i:(?<![a-z])gpt(?![a-z]))|(?i:gpt-[a-z0-9.]+)"),
    "DS": re.compile(r"肥鱼|肥魚|(?i:(?<![a-z])ds(?![a-z]))|(?i:deepseek(?:[- ][a-z0-9.]+)?)"),
}


def display(effort):
    return DISPLAY.get(str(effort or "").lower(), str(effort or ""))


def _latest_user(t):
    for message in reversed(t.get("messages") or []):
        if message.get("who") == "我" and isinstance(message.get("text"), str):
            return message["text"]
    return ""


def _complexity_from_text(text):
    text = text or ""
    stripped = text.strip()
    hard_hits = len(HARD_RE.findall(text))
    if SIMPLE_RE.search(stripped) and len(text) <= 300 and hard_hits == 0:
        return "simple"
    if len(text) <= 160 and hard_hits == 0:
        return "simple"
    if len(text) > 1800 or hard_hits >= 2:
        return "complex"
    return "medium"


def task_complexity(t):
    """Estimate task need from the assessment, request length and hard signals."""
    assessment = t.get("assessment") or {}
    base = assessment.get("complexity")
    if base not in COMPLEXITIES:
        base = None
    user = _latest_user(t)
    hard_hits = len(HARD_RE.findall(user))
    if base is None:
        inferred = _complexity_from_text(user)
        if t.get("goalRun") and inferred == "simple":
            inferred = "medium"
        return inferred
    if hard_hits >= 2 or len(user) > 1800:
        base = "complex"
    elif hard_hits == 1 and base == "simple":
        base = "medium"
    if t.get("goalRun") and base == "simple":
        base = "medium"
    if (base == "medium" and SIMPLE_RE.search(user.strip()) and len(user) < 300
            and hard_hits == 0 and not t.get("goalRun")):
        base = "simple"
    return base


def _bump_gpt(effort, steps=1):
    index = min(len(GPT_EFFORTS) - 1, GPT_RANK.get(effort, 0) + steps)
    return GPT_EFFORTS[index]


def clamp_gpt(effort, supported=None):
    """Return an effort supported by the selected model, preferring the nearest lower one."""
    if effort not in GPT_RANK:
        effort = "high"
    options = [name for name in (supported or GPT_EFFORTS) if name in GPT_RANK]
    if not options:
        options = list(GPT_EFFORTS)
    # Preserve the model catalog order where available, but compare by depth rank.
    options = sorted(dict.fromkeys(options), key=lambda name: GPT_RANK[name])
    if effort in options:
        return effort
    lower = [name for name in options if GPT_RANK[name] <= GPT_RANK[effort]]
    return lower[-1] if lower else options[0]


def _fit_ds(level):
    if level not in ("off", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"):
        return "low"
    if level in DS_EFFORTS:
        return level
    if level in ("medium",):
        return "low"
    if level in ("xhigh", "ultra", "persistent", "max"):
        return "max"
    return "low"


def _levels_in_clause(clause):
    for pattern in LEVEL_PATTERNS:
        match = pattern.search(clause)
        if not match:
            continue
        # The no-think phrase has its meaning in the leading capture, not a level token.
        token = match.group(1)
        if token in ("不要", "不用", "不开启", "禁用", "跳过"):
            return "off"
        if token in LEVEL_ALIASES:
            return LEVEL_ALIASES[token]
    return None


def requested_effort(text, who):
    """Read explicit depth wording such as “DS 用高思考，GPT 用低思考” from a user request."""
    if not isinstance(text, str) or not text.strip():
        return None
    text = unicodedata.normalize("NFKC", text)
    found = {}
    for sentence in re.split(r"[。；;！!\n]+", text):
        current_roles = set()
        for clause in re.split(r"[，,]+", sentence):
            roles = {name for name, pattern in ROLE_RE.items() if pattern.search(clause)}
            if roles:
                current_roles = roles
            level = _levels_in_clause(clause)
            if level:
                targets = roles or (current_roles if current_roles else {"GPT", "DS"})
                for target in targets:
                    found[target] = level
    if who not in found:
        return None
    level = found[who]
    if who == "DS":
        return _fit_ds(level)
    return clamp_gpt("low" if level == "off" else level)


def _auto_ds(t, role, complexity):
    c = complexity
    if role in ("assess", "classify"):
        return "low"
    if role in ("locate", "analyze"):
        base = {"simple": "low", "medium": "low", "complex": "high"}[c]
    elif role in ("review", "fallback"):
        base = {"simple": "high", "medium": "max", "complex": "max"}[c]
    elif role in ("planning",):
        base = {"simple": "low", "medium": "high", "complex": "max"}[c]
        if t.get("recovery") or t.get("autoRepairs") or (t.get("goalRun") or {}).get("stalled"):
            base = "max"
    elif role == "team":
        base = {"simple": "low", "medium": "low", "complex": "high"}[c]
    else:  # patch / chat / substantive work
        base = {"simple": "low", "medium": "high", "complex": "max"}[c]
        if role == "patch" and (t.get("retryMax") or t.get("recovery") or t.get("autoRepairs")):
            base = "max"
    if base != "off" and t.get("takeover") and role not in ("assess", "classify", "locate", "analyze"):
        base = "max"
    return base


def _auto_gpt(t, role, complexity, supported=None):
    c = complexity
    if role == "planning":
        base = {"simple": "medium", "medium": "high", "complex": "xhigh"}[c]
        if t.get("recovery") or t.get("autoRepairs") or (t.get("goalRun") or {}).get("stalled"):
            base = _bump_gpt(base)
    elif role == "review":
        base = {"simple": "high", "medium": "high", "complex": "xhigh"}[c]
        if t.get("recovery") or t.get("autoRepairs") or (t.get("goalRun") or {}).get("stalled"):
            base = _bump_gpt(base)
    elif role in ("execute",):
        base = {"simple": "medium", "medium": "high", "complex": "xhigh"}[c]
    elif role in ("fallback", "patch"):
        base = {"simple": "medium", "medium": "high", "complex": "xhigh"}[c]
    else:  # chat / direct deep work
        base = {"simple": "medium", "medium": "high", "complex": "max"}[c]
    return clamp_gpt(base, supported)


def resolve(t, who, role="chat", force=None, supported=None):
    """Resolve one call's effort: custom setting > explicit user wording > auto policy."""
    who = who.upper()
    key = "gptEffort" if who == "GPT" else "dsEffort"
    custom = t.get(key) or "auto"
    if who == "GPT":
        if custom != "auto":
            if custom in GPT_EFFORTS:
                return clamp_gpt(custom, supported)
            # An old or externally edited invalid setting falls back to auto.
        else:
            explicit = requested_effort(_latest_user(t), "GPT")
            if explicit:
                return clamp_gpt(explicit, supported)
            if force in GPT_EFFORTS:
                return clamp_gpt(force, supported)
            return _auto_gpt(t, role, task_complexity(t), supported)
        return _auto_gpt(t, role, task_complexity(t), supported)
    if custom != "auto":
        if custom in DS_EFFORTS:
            return custom
    else:
        explicit = requested_effort(_latest_user(t), "DS")
        if explicit:
            return explicit
        if force in DS_EFFORTS:
            return force
        return _auto_ds(t, role, task_complexity(t))
    return _auto_ds(t, role, task_complexity(t))
