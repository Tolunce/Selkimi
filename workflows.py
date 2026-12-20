"""Tolunce-1 tiered sub-agent workflows.

Two levels, one schema:
  * simple: one natural-language sentence is compiled by GPT into a workflow;
  * advanced: the user edits the same node/edge definition in the UI.

Runner-facing helpers in this module are pure. jobs.py executes the graph with
the same local GPT/DS engines as the rest of Tolunce-1; no workflow is ever
uploaded to the Langflow service.
"""
from __future__ import annotations

import copy
import json
import re
import threading
import time
import uuid
from pathlib import Path

import engines
import resources as R

DB = R.DATA / "workflows.json"
ROLES = ("GPT", "DS")
TEAM_ROLES = ("team-lead", "implementer", "reviewer", "debugger")
GPT_EFFORTS = ("auto", "low", "medium", "high", "xhigh", "max", "ultra", "persistent")
DS_EFFORTS = ("auto", "off", "low", "high", "max")
MAX_NODES = 24
MAX_EDGES = 60


def _now() -> float:
    return time.time()


def _uid() -> str:
    return "wf_" + uuid.uuid4().hex[:12]


def builtin_review_loop() -> dict:
    return {
        "id": "builtin-review-loop",
        "name": "双人回环评审",
        "description": "GPT 规划 → DS 执行 → GPT 复核；复核写 [PASS] 才结束，写 [REVISE] 则带着意见回到 DS 重做（最多 3 轮）。",
        "tier": "advanced",
        "start": "plan",
        "max_rounds": 3,
        "max_steps": 12,
        "nodes": [
            {"id": "plan", "type": "agent", "title": "① GPT 规划", "role": "GPT", "effort": "auto",
             "prompt": "你是子智能体工作流的规划者。根据用户任务，给出 3–6 条可验收的执行计划与风险；只做规划，不执行。", "x": 20, "y": 40},
            {"id": "deliver", "type": "agent", "title": "② DS 执行", "role": "DS", "effort": "auto",
             "prompt": "你是执行工程师。严格按上游规划与用户任务完成本轮工作，给出可直接核对的成果。若材料不足，明确列出缺口，不编造事实。", "x": 250, "y": 40},
            {"id": "review", "type": "agent", "title": "③ GPT 复核", "role": "GPT", "effort": "auto",
             "prompt": "你是独立复核者。对照用户任务和上游计划，审查执行结果是否满足验收标准，指出具体缺陷。最后一行只写 [PASS] 或 [REVISE]；需要修改时在前文写清要改什么。", "x": 480, "y": 40},
            {"id": "gate", "type": "gate", "title": "④ 复核闸门", "x": 480, "y": 190},
            {"id": "done", "type": "end", "title": "✓ 完成", "x": 250, "y": 190},
        ],
        "edges": [
            {"from": "plan", "to": "deliver", "when": "always"},
            {"from": "deliver", "to": "review", "when": "always"},
            {"from": "review", "to": "gate", "when": "always"},
            {"from": "gate", "to": "done", "when": "pass"},
            {"from": "gate", "to": "deliver", "when": "fail"},
        ],
    }


def builtin_pair() -> dict:
    return {
        "id": "builtin-quick-pair",
        "name": "双人接力",
        "description": "GPT 拆解 → DS 执行 → GPT 汇总。一次线性协作，适合把一件任务交给两位子智能体接力完成。",
        "tier": "simple",
        "start": "plan",
        "max_rounds": 1,
        "max_steps": 6,
        "nodes": [
            {"id": "plan", "type": "agent", "title": "① GPT 拆解", "role": "GPT", "effort": "auto",
             "prompt": "把用户任务拆成一份简洁、可执行的清单，指出交付标准与注意点。只做规划。", "x": 20, "y": 70},
            {"id": "deliver", "type": "agent", "title": "② DS 执行", "role": "DS", "effort": "auto",
             "prompt": "按照上游清单完成用户任务，直接交付结果；不确定的信息明确标注待核实。", "x": 250, "y": 70},
            {"id": "wrap", "type": "agent", "title": "③ GPT 汇总", "role": "GPT", "effort": "auto",
             "prompt": "检查并汇总上游成果，给用户一份最终答复；保留未验证项和限制，不夸大完成度。", "x": 480, "y": 70},
        ],
        "edges": [{"from": "plan", "to": "deliver", "when": "always"}, {"from": "deliver", "to": "wrap", "when": "always"}],
    }



def builtin_agent_teams() -> dict:
    """Superpowers-style subagent pipeline with an Agent Teams role contract."""
    return {
        "id": "builtin-agent-teams",
        "name": "Agent Teams 团队流水线",
        "description": "借鉴 superpowers：team-lead 计划与任务拆分 → implementer 独立子任务实现 → reviewer 三维并行审查 → 闸门 → debugger → team-lead 总复核。含文件所有权边界。",
        "tier": "advanced",
        "start": "lead_plan",
        "max_rounds": 3,
        "max_steps": 30,
        "nodes": [
            {"id": "lead_plan", "type": "agent", "teamRole": "team-lead", "title": "① team-lead · 计划与任务拆分", "role": "GPT", "effort": "auto", "owns": [],
             "prompt": "你是多智能体团队的 team-lead。先借鉴 superpowers 的 subagent-driven-development：先计划，再把计划拆成可独立验收的子任务。必须输出：1）原任务目标、验收标准和风险；2）2–5 个 TASK 卡，每张写 TASK-ID、目标、允许修改的文件所有权边界（精确到路径/通配符）、不得触碰的文件、验收标准、验证方法、依赖关系；3）哪些工作可并行、哪些必须串行；4）明确只有 implementer 可在自己的 owns 范围写入，reviewer/debugger 只读。不要自己实现；可用只读工具核对文件，但不要修改。缺少项目证据时明确说明缺口，不要编造路径。",
             "x": 20, "y": 20},
            {"id": "implement", "type": "agent", "teamRole": "implementer", "title": "② implementer · 独立子任务实现", "role": "DS", "effort": "auto", "owns": ["task-card owned paths only"],
             "prompt": "你是 team-lead 派发的独立 implementer。按 superpowers 的 fresh-subagent 原则，只依据本轮任务卡、文件所有权边界、验收标准与必要的最小上下文工作；不要假设未读过的文件。每轮只领取尚未验收的下一个 TASK-ID，逐任务独立实现：先复述 TASK-ID/文件范围/验收，再实施并运行可行的最小验证。严禁修改团队计划或 owns 分配给其他角色的文件；跨范围需求写进报告，不能直接改。输出 TASK-ID、改动文件、验证证据；若全部任务已完成写 [ALL_TASKS_DONE]。",
             "x": 250, "y": 20},
            {"id": "review_parallel", "type": "parallel", "title": "③ reviewer · 并行审查", "branches": ["review_spec", "review_security", "review_quality"], "join": "gate", "x": 480, "y": 20},
            {"id": "review_spec", "type": "agent", "teamRole": "reviewer", "title": "reviewer · 规范与验收", "role": "GPT", "effort": "auto", "owns": [],
             "prompt": "你是独立 reviewer（规范与验收维度），只读，不得修改文件。对照用户任务和 team-lead 的每张 TASK 卡，逐任务核对规范符合度、验收标准、边界条件与测试证据；不能只给概括结论。核对是否存在越权文件修改或遗漏项。输出：逐任务清单（通过/缺陷+证据+应修改什么）。最后一行只写 [PASS] 或 [REVISE]；只有每个任务都通过才写 [PASS]。",
             "x": 20, "y": 150},
            {"id": "review_security", "type": "agent", "teamRole": "reviewer", "title": "reviewer · 安全与所有权", "role": "GPT", "effort": "auto", "owns": [],
             "prompt": "你是独立 reviewer（安全与文件所有权维度），只读，不得修改文件。检查：是否只改了 implementer 在任务卡、owns 限定范围内的文件；是否越界修改/删除/泄露密钥/执行危险命令；依赖、权限、输入与路径边界是否安全。逐项给出证据与具体风险。不要代替其他 reviewer 评价代码风格。最后一行只写 [PASS] 或 [REVISE]。",
             "x": 250, "y": 150},
            {"id": "review_quality", "type": "agent", "teamRole": "reviewer", "title": "reviewer · 质量与可维护性", "role": "DS", "effort": "auto", "owns": [],
             "prompt": "你是独立 reviewer（质量与可维护性维度），只读，不得修改文件。检查实现是否简洁、可读、可维护、可测试，是否覆盖失败路径、并发/边界条件和回归风险；检查验证是否足以支撑通过结论。按严重级别列出缺陷与证据，给出最小修改建议。最后一行只写 [PASS] 或 [REVISE]。",
             "x": 480, "y": 150},
            {"id": "gate", "type": "gate", "title": "④ 验收闸门", "x": 480, "y": 260},
            {"id": "debugger", "type": "agent", "teamRole": "debugger", "title": "⑤ debugger · 定位问题", "role": "DS", "effort": "auto", "owns": [],
             "prompt": "你是 debugger，只读。基于上一轮 reviewer 的具体缺陷和 implementer 的成果，提出 1–3 个可证伪的竞争假设，用已有证据验证/排除，给出最可能根因、最小复现或验证步骤，并向 implementer 输出修复任务卡（TASK-ID、可修改文件范围、验收标准）。不要修改文件，不要只说“再检查一下”。如果证据不足，写清缺少什么。",
             "x": 250, "y": 260},
            {"id": "lead_final", "type": "agent", "teamRole": "team-lead", "title": "⑥ team-lead · 总复核与汇总", "role": "GPT", "effort": "auto", "owns": [],
             "prompt": "你是 team-lead，正在做总复核（不是新实现）。根据用户任务、team-lead 的任务拆分、implementer 结果、各 reviewer 意见与 debugger 诊断，逐项核对：每张 TASK 卡是否通过、文件所有权边界是否遵守、整体集成与回归风险。汇总为面向用户的最终答复：完成了什么、验证证据、仍有限制/未完成项。只读，不得改文件。",
             "x": 20, "y": 260},
            {"id": "done", "type": "end", "title": "✓ 完成", "x": 250, "y": 330}
        ],
        "edges": [
            {"from": "lead_plan", "to": "implement", "when": "always"},
            {"from": "implement", "to": "review_parallel", "when": "always"},
            {"from": "review_parallel", "to": "review_spec", "when": "always"},
            {"from": "review_parallel", "to": "review_security", "when": "always"},
            {"from": "review_parallel", "to": "review_quality", "when": "always"},
            {"from": "review_spec", "to": "gate", "when": "always"},
            {"from": "review_security", "to": "gate", "when": "always"},
            {"from": "review_quality", "to": "gate", "when": "always"},
            {"from": "gate", "to": "lead_final", "when": "pass"},
            {"from": "gate", "to": "debugger", "when": "fail"},
            {"from": "debugger", "to": "implement", "when": "always"},
            {"from": "lead_final", "to": "done", "when": "always"}
        ]
    }


def _default_store() -> dict:
    return {"version": 1, "workflows": [builtin_review_loop(), builtin_pair(), builtin_agent_teams()]}


def load_all() -> list[dict]:
    """Return stored workflows; seed the two built-ins on first run."""
    if not DB.exists():
        data = _default_store()
        _write_store(data)
        return copy.deepcopy(data["workflows"])
    try:
        data = json.loads(DB.read_text(encoding="utf-8"))
        items = data.get("workflows") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("workflows.json 结构无效")
        return copy.deepcopy(items)
    except Exception:
        # A corrupt workflow file must not take down the task workbench.
        return copy.deepcopy(_default_store()["workflows"])


def _write_store(data: dict) -> None:
    DB.parent.mkdir(exist_ok=True)
    tmp = DB.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DB)


def get(wf_id: str) -> dict:
    for wf in load_all():
        if wf.get("id") == wf_id:
            return copy.deepcopy(wf)
    raise ValueError("工作流不存在，请刷新列表")


def _short_text(value, limit: int, fallback: str = "") -> str:
    text = " ".join(str(value or "").split()).strip()
    return (text or fallback)[:limit]


def _node_id(value, index: int, seen: set[str]) -> str:
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", str(value or "")).strip("-")[:36]
    if not base:
        base = "n" + str(index + 1)
    if base in seen:
        suffix = 2
        while f"{base}-{suffix}" in seen:
            suffix += 1
        base = f"{base}-{suffix}"
    seen.add(base)
    return base


def normalize(spec: dict) -> dict:
    """Validate + coerce a client/model-authored workflow into the stored shape."""
    if not isinstance(spec, dict):
        raise ValueError("工作流必须是 JSON 对象")
    raw_nodes = spec.get("nodes")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ValueError("工作流至少需要一个节点")
    if len(raw_nodes) > MAX_NODES:
        raise ValueError(f"节点最多 {MAX_NODES} 个")
    seen_ids: set[str] = set()
    nodes: list[dict] = []
    for index, raw in enumerate(raw_nodes):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {index + 1} 个节点不是对象")
        kind = str(raw.get("type") or "agent").strip().lower()
        if kind not in ("agent", "gate", "end", "parallel"):
            raise ValueError(f"节点 {index + 1} 的类型必须是 agent、gate、end 或 parallel")
        nid = _node_id(raw.get("id"), index, seen_ids)
        node = {"id": nid, "type": kind, "title": _short_text(raw.get("title"), 60, nid)}
        try:
            x = float(raw.get("x", 20 + (index % 3) * 230))
            y = float(raw.get("y", 40 + (index // 3) * 150))
        except (TypeError, ValueError):
            x, y = 20.0, 40.0
        node["x"] = round(max(0.0, min(570.0, x)))
        node["y"] = round(max(0.0, min(330.0, y)))
        if kind == "agent":
            role = str(raw.get("role") or "DS").strip().upper()
            if role not in ROLES:
                raise ValueError(f"节点「{node['title']}」的 role 必须是 GPT 或 DS")
            prompt = raw.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError(f"节点「{node['title']}」缺少 prompt")
            if len(prompt) > 12000:
                raise ValueError(f"节点「{node['title']}」的 prompt 过长")
            effort = str(raw.get("effort") or "auto").strip().lower()
            allowed = GPT_EFFORTS if role == "GPT" else DS_EFFORTS
            if effort not in allowed:
                effort = "auto"
            team_role=str(raw.get("teamRole") or "").strip().lower()
            if team_role not in TEAM_ROLES:team_role=""
            owns=raw.get("owns")
            if isinstance(owns,str):owns=re.split(r"[,;\n]+",owns)
            if not isinstance(owns,list):owns=[]
            owns=[_short_text(x,200) for x in owns if _short_text(x,200)][:20]
            node.update(role=role, prompt=prompt.strip(), effort=effort, teamRole=team_role, owns=owns)
        elif kind=="parallel":
            branches=raw.get("branches") if isinstance(raw.get("branches"),list) else []
            node["branches"]=[str(x) for x in branches if isinstance(x,str)][:4]
            node["join"]=str(raw.get("join") or "")
        nodes.append(node)

    ids = {n["id"] for n in nodes}
    for node in nodes:
        if node["type"]=="parallel":
            node["branches"]=[b for b in node.get("branches",[]) if b in ids and next(x["type"] for x in nodes if x["id"]==b)=="agent"]
            if len(node["branches"])<1:raise ValueError(f"并行节点「{node['title']}」至少需要一个 agent 分支")
            if node.get("join") not in ids:node["join"]=""
    raw_edges = spec.get("edges") or []
    if not isinstance(raw_edges, list):
        raise ValueError("edges 必须是数组")
    if len(raw_edges) > MAX_EDGES:
        raise ValueError(f"连线最多 {MAX_EDGES} 条")
    edges: list[dict] = []
    seen_edges: set[tuple] = set()
    for raw in raw_edges:
        if not isinstance(raw, dict):
            continue
        src, dst = str(raw.get("from") or ""), str(raw.get("to") or "")
        when = str(raw.get("when") or "always").strip().lower()
        if when not in ("always", "pass", "fail"):
            when = "always"
        if src not in ids or dst not in ids or src == dst:
            continue
        key = (src, dst, when)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        edges.append({"from": src, "to": dst, "when": when})

    start = str(spec.get("start") or "")
    if start not in ids:
        start = nodes[0]["id"]
    try:
        max_rounds = int(spec.get("max_rounds", 3))
    except (TypeError, ValueError):
        max_rounds = 3
    try:
        max_steps = int(spec.get("max_steps", 16))
    except (TypeError, ValueError):
        max_steps = 16
    wf_id = str(spec.get("id") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,48}", wf_id):
        wf_id = _uid()
    now = _now()
    return {
        "id": wf_id,
        "name": _short_text(spec.get("name"), 60, "未命名工作流"),
        "description": str(spec.get("description") or "").strip()[:500],
        "tier": "simple" if spec.get("tier") == "simple" else "advanced",
        "start": start,
        "max_rounds": max(1, min(8, max_rounds)),
        "max_steps": max(1, min(40, max_steps)),
        "nodes": nodes,
        "edges": edges,
        "created_at": spec.get("created_at") or now,
        "updated_at": now,
    }


def save(spec: dict) -> dict:
    wf = normalize(spec)
    items = load_all()
    for i, old in enumerate(items):
        if old.get("id") == wf["id"]:
            wf["created_at"] = old.get("created_at") or wf["created_at"]
            items[i] = wf
            break
    else:
        items.append(wf)
    _write_store({"version": 1, "workflows": items})
    return copy.deepcopy(wf)


def delete(wf_id: str) -> bool:
    items = load_all()
    kept = [x for x in items if x.get("id") != wf_id]
    if len(kept) == len(items):
        return False
    _write_store({"version": 1, "workflows": kept})
    return True


def new_draft() -> dict:
    wf = builtin_pair()
    wf.update(id="", name="新工作流", tier="advanced", description="")
    wf["nodes"] = copy.deepcopy(wf["nodes"][:2])
    wf["edges"] = [{"from": "plan", "to": "deliver", "when": "always"}]
    wf["start"] = "plan"
    return wf


# ---- graph helpers (shared by the runner and tests) ----

def node_by_id(wf: dict, node_id: str) -> dict | None:
    return next((n for n in wf.get("nodes", []) if n.get("id") == node_id), None)


def outgoing(wf: dict, node_id: str) -> list[dict]:
    return [e for e in wf.get("edges", []) if e.get("from") == node_id]


def choose_next(wf: dict, node_id: str, gate_pass: bool | None = None) -> str | None:
    outs = outgoing(wf, node_id)
    if not outs:
        return None
    if gate_pass is None:
        return next((e["to"] for e in outs if e.get("when", "always") == "always"), outs[0]["to"])
    wanted = "pass" if gate_pass else "fail"
    for e in outs:
        if e.get("when") == wanted:
            return e["to"]
    return next((e["to"] for e in outs if e.get("when", "always") == "always"), None)


def workflow_passed(text: str) -> bool | None:
    """Read a reviewer's explicit verdict. None means it was not recognised."""
    s = str(text or "")
    lines = [line.strip() for line in s.splitlines() if line.strip()]
    if lines:
        tail = re.findall(r"\[\s*(PASS|REVISE)\s*\]", lines[-1], re.I)
        if tail:
            return tail[-1].upper() == "PASS"
    if re.search(r"\[\s*PASS\s*\]", s, re.I):
        return True
    if re.search(r"\[\s*REVISE\s*\]", s, re.I):
        return False
    flags = re.findall(r'["\']pass["\']\s*:\s*(true|false)\b', s, re.I)
    if flags:
        return flags[-1].lower() == "true"
    if re.search(r"需修改|需要修改|未通过|不通过|审查未通过", s):
        return False
    if re.search(r"审查通过|复核通过|验收通过|已通过", s):
        return True
    return None


def eligible_nodes(wf: dict) -> list[dict]:
    return [{"id": n["id"], "title": n.get("title", n["id"]), "type": n.get("type", "agent")} for n in wf.get("nodes", [])]


COMPILE_PROMPT = """你是 selkimi 的工作流配置器。把用户的一句话需求变成可运行的多子智能体工作流，只返回一个合法 JSON 对象，不要解释、不要代码围栏。
节点类型只有三种：
- agent：一个子智能体，必须包含 id、type="agent"、title、role（"GPT" 或 "DS"）、effort、prompt（给它的完整指令）。effort 默认写 "auto"，让该子模型按自己的角色和任务复杂度自行判断思考深度；只有用户明确要求某个节点用特定思考深度时，才写 low/high/max 等值；
- gate：只做本地验收判定，必须包含 id、type="gate"、title。它读取紧邻上游 agent 的最后一行：[PASS] 或 [REVISE]；
- end：结束节点，必须包含 id、type="end"、title。
连线 edges：数组，元素 {"from":"节点id","to":"节点id","when":"always|pass|fail"}。gate 的成功线用 when="pass"，失败线用 when="fail"；循环的失败线只能回到某个 agent 节点。
要求：
1. 最多 12 个节点；至少一个 GPT、一个 DS；从 start 节点可以走到某个 end 或自然结束。
2. prompt 要具体、可执行，写明该子智能体在这条流程里的职责、输出格式；执行者没有外部工具，不能假设自己读到了未提供的文件。
3. 如果流程含复核/闸门：复核节点必须是 agent，prompt 必须要求它在最后一行只写 [PASS] 或 [REVISE] 并给出具体缺陷；把复核节点连到 gate，再分别从 gate 连出 pass 与 fail。fail 最好回到执行节点形成回路（不要直接回到 gate）。
4. 用户没有特别要求复杂结构时，优先 2–4 个 agent 的清晰链路，不要堆节点。用户要循环/重新评审时再加 gate 和回边。
5. 总预算 max_rounds 1–5、max_steps 1–24，可按需要选择。工作流名称不超过 30 字。
6. 如果用户要求多智能体团队/并行审查/文件所有权：可给 agent 增加可选字段 teamRole（"team-lead"|"implementer"|"reviewer"|"debugger"）与 owns（字符串数组，表示该 implementer 只能修改的路径或通配符；其他角色 owns 为空表示只读）。可增加 type="parallel" 节点：字段 branches 为要并行运行的 reviewer 节点 id 数组，join 为并行结束后汇聚的 gate 节点 id；被 branches 引用的 reviewer agent 仍要出现在 nodes 中。并行的多个 reviewer 都通过（末行 [PASS]）才可通过。
JSON 形态：
{"name":"名称","description":"一句话说明","tier":"simple","start":"n1","max_rounds":3,"max_steps":12,
 "nodes":[{"id":"n1","type":"agent","title":"规划","role":"GPT","effort":"auto","prompt":"...","x":20,"y":40}],
 "edges":[{"from":"n1","to":"n2","when":"always"}]}
不需要设置 x/y，但可以给起点、终点和判断节点。
用户需求："""


def _parse_json_text(text: str) -> dict:
    raw = str(text or "").strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, re.I)
    if fenced:
        raw = fenced.group(1).strip()
    decoder = json.JSONDecoder()
    for i, ch in enumerate(raw):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(raw, i)
            if isinstance(obj, dict):
                return obj
        except Exception:
            continue
    raise ValueError("模型没有返回合法 JSON 对象")


def compose(text: str, cancel: threading.Event | None = None) -> tuple[dict, str]:
    """Compile natural language into a workflow. Returns (workflow, warning).

    Uses GPT (planning mode) and falls back to the built-in review loop when the
    model is unavailable or does not return a valid config. A fallback is made
    explicit via the warning string; it is never silently presented as AI-made.
    """
    text = str(text or "").strip()
    if not text:
        raise ValueError("请先用一两句话描述你想要的子智能体工作流")
    if len(text) > 5000:
        raise ValueError("自然语言描述最多 5000 字符")
    cancel = cancel or threading.Event()
    warning = ""
    try:
        answer, _usage = engines.gpt(COMPILE_PROMPT + text, lambda _: None, cancel, effort="high", planning=True)
        spec = _parse_json_text(answer)
        spec["id"] = _uid()
        spec["tier"] = "simple"
        wf = normalize(spec)
        if len([n for n in wf["nodes"] if n["type"] == "agent"]) < 1:
            raise ValueError("生成的工作流没有子智能体节点")
        if not re.search(r"思考|推理强度|推理深度|effort|low|high|xhigh|max|ultra|persistent|off", text, re.I):
            for node in wf["nodes"]:
                if node.get("type") == "agent": node["effort"] = "auto"
        return wf, warning
    except Exception as exc:
        warning = "GPT 工作流配置器暂不可用，已回退到内置「双人回环评审」模板：" + str(exc)[:180]
    wf = builtin_review_loop()
    wf.update(id=_uid(), tier="simple", name=_short_text(text, 26, "自然语言工作流"),
              description="由自然语言回退模板生成：" + text[:220])
    return wf, warning
