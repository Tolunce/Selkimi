"""Stage-specific registry. Existing skill packs stay in place; no remote code is executed."""
from pathlib import Path
import resources as R

# Stars are a human-readable snapshot, never a trust or quality score.
SOURCES = {
    # Original, MIT-licensed methods authored for Seow.  Their prose is
    # deliberately tied to the real stage-scoped tools in research/toolkit.py.
    "seow-research": ("Seow · 内置科研工具链",""),
    "scientific-agent-skills": ("K-Dense-AI/scientific-agent-skills","61.1k"),
    "nature-skills": ("Yuan1z0825/nature-skills","57.8k"),
    "aris": ("wanshuiyin/Auto-claude-code-research-in-sleep","21.1k"),
    "academic-research-skills": ("Imbad0202/academic-research-skills-codex","16k"),
    "ai-research-skills": ("Orchestra-Research/AI-Research-SKILLs","15.3k"),
    "research-paper-writing": ("Master-cai/Research-Paper-Writing-Skills","9.2k"),
    "academic-tools": ("zLanqing/codex-claude-academic-skills","6.8k"),
    "claude-scholar": ("Galaxy-Dawn/claude-scholar","6.2k"),
    "auto-empirical-research-skills": ("brycewang-stanford/Auto-Empirical-Research-Skills","5.7k"),
    "academic-figure-generator": ("LigphiDonk/academic-figure-generator","3.2k"),
    "scipilot-figure-skill": ("Haojae/scipilot-figure-skill","3.1k"),
    "medical-research-skills": ("aipoch/medical-research-skills","2.2k"),
}

STAGES = {"scope":"立项", "literature":"文献", "design":"实验", "analysis":"分析与绘图", "paper":"论文", "review":"复核"}
# One canonical entry per method. The label doubles as a Chinese search term.
GROUPS = {
 "scope":[
    ("假设与选题","seow-research-brief hypothesis-generation scientific-brainstorming research-ideation idea-creator idea-discovery brainstorming-research-ideas creative-thinking-for-research research-refine"),
    ("新颖性与研究缺口","seow-evidence-gap-map novelty-check literature-gap-finder scholar-evaluation topic-evidence-mapper"),
    ("课题规划与申请","academic-research-suite research-grants grant-proposal grant-specific-aims-writer researchwrite research-pipeline empirical-playbook ara-research-manager"),
 ],
 "literature":[
    ("文献检索与追溯","paper-lookup research-lookup nature-academic-search arxiv alphaxiv deepxiv openalex semantic-scholar multi-database-literature-collector reference-search reference-finder"),
    ("精读与摘要","seow-close-reading nature-reader nature-paper-card literature-close-read literature-extensive-read literature-experiment-extract abstract-summarizer medical-research-literature-reader-pro"),
    ("系统综述与筛选","seow-evidence-matrix literature-review research-lit comm-lit-review nature-literature-pipeline systematic-review systematic-review-screener meta-abstract-screener literature-filtering evidence-level-ranker contradictory-findings-resolver"),
    ("引文与知识库","citation-management nature-citation pyzotero zotero-obsidian-bridge obsidian-literature-workflow obsidian-source-ingestion research-wiki literature-management format-references-zotero format-references-endnote"),
 ],
 "design":[
    ("实验设计与对照","seow-experiment-design experimental-design experiment-plan ablation-planner what-if-oracle scientific-critical-thinking statistical-power sample-size-and-power-planning-assistant analytical-method-validation"),
    ("复现与实验记录","nature-experiment-log experiment-audit mlflow experiment-tracking-swanlab tensorboard weights-and-biases replicate replicate-paper reproducible-pipelines"),
    ("因果识别与稳健性","causal-inference causal-ml causal-inference-mixtape synthetic-control running-placebo-analysis event-study identification-proofs"),
    ("模型训练与评估","seow-low-resource-ml ml-training-recipes evaluating-llms-harness evaluating-code-models evaluating-cosmos-policy knowledge-distillation model-pruning peft-fine-tuning pytorch-lightning"),
 ],
 "analysis":[
    ("清洗与数据探索","seow-data-audit exploratory-data-analysis nature-data data-cleaning-pipeline data-cleaning polars dask xlsx results-analysis analyze-results"),
    ("统计推断与不确定性","seow-stat-report statistical-analysis nature-statistics uncertainty-and-units statsmodels pymc statistical-analysis-advisor meta-analysis meta-results-risk-of-bias"),
    ("回归与计量经济","ols-regression iv-regression-guide panel-data-guide python-panel-data stata-regression regression-table econ-visualization bayesian-estimation"),
    ("机器学习与解释","scikit-learn shap umap-learn sentence-transformers faiss model-calibration-curve external-model-validation"),
    ("数值模拟与工程计算","sympy matlab simpy pymoo fluidsim networkx timesfm-forecasting aeon"),
    ("物理与材料计算","pymatgen molecular-dynamics qutip qiskit pennylane cirq astropy openpiv geopandas"),
    ("科研绘图与排版","seow-publication-figure scientific-visualization scipilot-figure-skill nature-figure academic-plotting publication-chart-skill matplotlib seaborn paper-figure figure-spec chart-style-unifier"),
    ("机制图与框架图","scientific-schematics mermaid-diagram academic-figure-prompt academic-figure-prompt-pastel paper-illustration infographics"),
    ("图注与表格","figure-description figure-legend-writer figure-legend-gen table-narrative-writer latex-tables"),
 ],
 "paper":[
    ("论证与提纲","paper-plan result-to-claim claims-drafting introduction-logic-builder results-report results-section-structurer"),
    ("论文写作与润色","seow-manuscript scientific-writing nature-writing nature-polishing research-paper-writing research-writing-skill ml-paper-writing systems-paper-writing paper-write paper-writing writing-systems-papers academic-paper-writer"),
    ("分节写作","title-and-abstract-optimizer introduction-section-writer methods-section-writer results-section-writer discussion-composer limitation-and-risk-writer conference-abstract-writer"),
    ("投稿与版式","venue-templates target-journal-matcher latex-conference-template-organizer latex-manuscript-format-converter cover-letter-drafter arxiv-preflight office-academic-skill"),
    ("海报与学术汇报","latex-posters pptx-posters scientific-slides nature-paper2ppt paper-slides paper-poster paper-talk presenting-conference-talks poster-storyline-builder slide-deck-for-lab-meeting"),
 ],
 "review":[
    ("引用核验与学术规范","seow-citation-audit citation-audit citation-verification nature-ref-verifier reference-integrity-checker academic-norm-review figure-reference-checker integrity-forensics"),
    ("证据与结论核验","seow-argument-audit paper-claim-audit paper-to-claim-verifier claim-strength-calibrator consistency-checker-across-manuscript reporting-guideline-compliance-checker ara-rigor-reviewer"),
    ("同行评审与审稿","peer-review nature-reviewer paper-self-review research-review paper-sprint-review proof-checker grant-mock-reviewer"),
    ("返修与答辩","rebuttal nature-response review-response author-response-builder peer-review-response-drafter revision-strategy-planner"),
 ],
}
TAGS = {
    "消融":"ablation-planner", "功效":"statistical-power", "样本量":"statistical-power",
    "因果":"causal-inference", "面板数据":"python-panel-data", "随机试验":"experimental-design",
    "系统综述":"systematic-review", "荟萃":"meta-analysis", "元分析":"meta-analysis",
    "精读":"nature-reader", "摘要":"abstract-summarizer", "引文":"citation-audit",
    "框架图":"academic-figure-prompt", "示意图":"scientific-schematics", "机制图":"scientific-schematics",
    "图注":"figure-legend-writer", "多面板":"nature-figure", "配色":"scipilot-figure-skill",
    "误差":"uncertainty-and-units", "离散事件":"simpy", "材料计算":"pymatgen", "晶体":"pymatgen",
    "机器学习":"scikit-learn ml-paper-writing", "神经网络":"ml-training-recipes ml-paper-writing",
    "数学":"sympy", "时间序列":"aeon", "回归":"statsmodels", "贝叶斯":"pymc",
    "返修":"review-response", "基金":"research-grants", "海报":"paper-poster", "投稿":"venue-templates",
    "中文":"research-writing-skill", "润色":"nature-polishing", "审稿":"nature-reviewer", "答辩":"paper-talk",
}
INDEX = {name:(stage,label) for stage,groups in GROUPS.items() for label,words in groups for name in words.split()}
BUNDLED = {"research-paper-writing":"research-paper-writing", "scipilot-figure-skill":"scipilot-figure-skill",
           "academic-figure-prompt":"academic-figure-generator", "academic-figure-prompt-pastel":"academic-figure-generator",
           **{name:"seow-research" for name in (
               "seow-research-brief","seow-evidence-gap-map",
               "seow-evidence-matrix","seow-close-reading",
               "seow-experiment-design","seow-low-resource-ml",
               "seow-data-audit","seow-stat-report","seow-publication-figure",
               "seow-manuscript","seow-argument-audit","seow-citation-audit")}}


def source_for(item):
    path = Path(item.get("path") or "")
    if "researchPack" in item:
        return item["researchPack"]
    if path.is_relative_to(R.LIB/"codex"/"skill-packs"):
        return path.relative_to(R.LIB/"codex"/"skill-packs").parts[0]
    if path.is_relative_to(R.LIB/"codex"/"skills"):
        part = path.relative_to(R.LIB/"codex"/"skills").parts[0]
        if part=="academic-research-skills":
            return part
        if part in ("research-writing-skill","scientific-toolkit-skill","office-academic-skill"):
            return "academic-tools"
    return ""


def catalog(task):
    allowed = set(task.get("skills", []))
    result = {}
    for sid,item in R.skills.items():
        if not task.get("allSkills", True) and sid not in allowed:
            continue
        name = item["name"]
        if name not in INDEX:
            continue
        stage,label = INDEX[name]
        src = source_for(item)
        if src not in SOURCES and sid not in allowed:
            continue
        repo,stars = SOURCES.get(src,("群内选用",""))
        rank = (sid not in allowed, "researchPack" not in item,
                list(SOURCES).index(src) if src in SOURCES else 99, len(str(item.get("path",""))))
        if name in result and result[name][0] <= rank:
            continue
        result[name] = (rank,dict(id=sid,name=name,stage=stage,label=label,repo=repo,stars=stars,
                                   desc=str(item.get("desc") or "")[:320]))
    return [result[n][1] for n in INDEX if n in result]


def select(task, cfg, defaults, brief=""):
    rows=catalog(task)
    by_id={r["id"]:r for r in rows}
    preferred=cfg.get("preferred",[])
    if any(s not in by_id for s in preferred):
        raise ValueError("优先技能已变化或不在本群范围，请刷新研究设置。")
    selected=set(task.get("skills",[]))
    query=(cfg["topic"]+" "+cfg.get("query","")+" "+brief[:1600]).casefold()
    hints={word for trigger,names in TAGS.items() if trigger in query for word in names.split()}
    match = {stage:[] for stage in STAGES}
    for stage in STAGES:
        def score(r):
            name=r["name"]
            return (r["id"] in preferred, r["id"] in selected,
                    name in query or name.replace("-"," ") in query, name in hints,
                    name in defaults[stage], -defaults[stage].index(name) if name in defaults[stage] else -99)
        for row in sorted((r for r in rows if r["stage"]==stage),key=score,reverse=True):
            if any(score(row)[:5]) and (len(match[stage])<3 or row["id"] in preferred):
                match[stage].append(row["id"])
    return match


def methods(ids):
    blocks=[]
    for sid in ids:
        try:
            spec=R.skill_excerpt(sid,"",min(1550,max(450,4700//len(ids))))
            if spec:blocks.append("ID "+sid+" · "+spec)
        except (KeyError,OSError,ValueError):
            continue
    return "\n".join(blocks)
