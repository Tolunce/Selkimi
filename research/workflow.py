"""Editable research graph and per-stage local skill routing."""
from . import packs

ID = "builtin-research"
SKILLS = {
    "scope": ("seow-research-brief","seow-evidence-gap-map","hypothesis-generation","research-ideation","novelty-check"),
    "literature": ("seow-evidence-matrix","seow-close-reading","literature-review","citation-management","nature-reader"),
    "design": ("seow-experiment-design","seow-low-resource-ml","experimental-design","experiment-plan","statistical-power"),
    "analysis": ("seow-data-audit","seow-stat-report","seow-publication-figure","statistical-analysis","scientific-visualization","scipilot-figure-skill"),
    "paper": ("seow-manuscript","scientific-writing","result-to-claim","research-paper-writing"),
    "review": ("seow-argument-audit","seow-citation-audit","peer-review","citation-audit","paper-claim-audit"),
}


def definition():
    stages = [
        ("scope", "立项与假设", "GPT", 15, 12,
         "明确研究问题、主指标、备择解释与证伪条件。区分已完成的本地计算和待做实验，安排检索、设计、统计和成稿。"),
        ("literature", "文献精读与证据", "DS", 265, 12,
         "按研究问题筛选候选文献，逐篇列 [R编号]、材料层级、方法、发现、限制和可核对的页码。无摘要的仅列候选。"
         "按主题综合共识、分歧与缺口，区分研究自身发现和外部证据。没有资料则提供可执行的检索式、纳排标准。"),
        ("design", "实验设计", "GPT", 515, 12,
         "结合证据提出可检验假设，具体写清自变量、因变量、单位、样本单位、基线、分组、重复和质量控制。"
         "预设排除规则、评价指标、停止条件、敏感性检查与失败后的替代方案。区分后续方案和已经执行的操作，不追认预注册。"),
        ("analysis", "数据分析与图表", "DS", 515, 137,
         "核对本地结果的有效样本、排除、单位、对照与不确定性。写结果段和可独立理解的图注，列出可能的混杂或泄漏。"
         "若缺数据则给出数据字典与预期图表规格，不报告测量值。只用已算出的统计量。"),
        ("paper", "论文撰写", "DS", 265, 137,
         "直接交付可编辑的完整 Markdown 论文初稿。首行为题名，分节写摘要、引言、方法、结果、讨论、限制、数据可用性。"
         "避免任务说明和交接套话。若仅有方案，改写为研究计划，方法用将来时。模拟数据必须在标题和摘要写明模拟。"
         "文中引用仅用已给的 [R1] 等单编号，逐项归因，不抄原文。题录不得作为具体结论的依据。无需附文献表或图片，系统会自动附上。"
         "返工时直接交付修正后的完整稿件。"),
        ("review", "证据与引用复核", "GPT", 15, 137,
         "只读审稿。逐项核对全文、原始任务、本地统计量、图注、样本、文献编号与所支持的具体主张。"
         "只有方案时按方案审核，不要求虚构结果。缺少必要材料则末行 [PAUSE] 缺口，需修改末行 [REVISE]，"
         "其余末行 [PASS]。指出具体位置与修复条件，不替作者改写。"),
    ]
    nodes = [dict(id=i, type="agent", role=r, title=title, prompt=p, effort="auto", x=x, y=y)
             for i, title, r, x, y, p in stages]
    nodes.extend([dict(id="gate", type="gate", title="审核与返工", x=15, y=262),
                  dict(id="done", type="end", title="归档交付", x=515, y=262)])
    sequence = [s[0] for s in stages]+["gate"]
    edges = [{"from": a, "to": b, "when": "always"} for a,b in zip(sequence, sequence[1:])]
    edges.extend([{"from": "gate", "to": "done", "when": "pass"},
                  {"from": "gate", "to": "paper", "when": "fail"}])
    return dict(id=ID, name="科研工作站", description="课题与文献 → 实验与图表 → 论文与引用复核。通过侧栏选择数据表、PDF 和检索词。保留原节点 ID 以归档各阶段。",
                tier="advanced", start="scope", researchMode=True, max_rounds=3, max_steps=16,
                nodes=nodes, edges=edges)


def match(task, cfg=None, brief=""):
    return packs.select(task,cfg or {"topic":""},SKILLS,brief)


def skill_text(ids):
    return packs.methods(ids)
