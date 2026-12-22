---
name: seow-evidence-matrix
description: 把公开检索、摘要筛选、去重和证据矩阵做成可复核的表格，记录检索式、命中、纳排原因、来源层级和冲突。适用于文献精读阶段。
stage: literature
tools: [research_inventory, research_list, research_read, pdf_read, scholar_search, research_write, run_python, skill_search, skill_load]
license: MIT
---

# 文献检索与证据矩阵

## 目标

把“找到了一些论文”变成可复核的决策轨迹：为什么检索、检索到什么、哪些被纳入、每条证据能支持哪类主张、哪些结论仍相互矛盾。

## 可用工具

- `research_inventory()`：先核对本轮关键词、已选 PDF 和已有 `[R#]`。
- `scholar_search(query=..., sources=..., limit_per_source=...)`：公开关键词检索 Crossref、arXiv、Europe PMC；返回摘要/题录并把命中登记为新的 `[R#]`。它是有限范围检索，不是系统综述的完备搜索。
- `research_read(path="evidence.md")`、`pdf_read(path=..., start=..., end=...)`：核对节选和原文页码。
- `research_write(path="evidence_matrix.csv", content=...)` 或 `run_python(code=...)`：在工作区保存真实矩阵；`run_python` 的 cwd 是 `work/`，文献快照在 `references/`。
- `skill_search` / `skill_load`：需要更细的检索或综述步骤时再加载。

## 工作步骤

1. **写检索逻辑**：用 PICO/对象—干预/暴露—结果—情境拆词；每个来源只提交 1–180 字公开关键词，不放网址、路径、私人数据。若用户未给关键词，按课题拟 2–4 组英文关键词并实际调用 `scholar_search`；某一来源失败要保留失败说明。
2. **保存来源记录**：记录每个 query、sources、返回数量、纳排决定。不要把搜索计划写成已搜索；以工具真实返回为准。
3. **筛选与去重**：按题名+DOI 去重；先按预设标准筛题名/摘要。纳入、排除原因写短码（如 E1 非目标材料、E2 无相关终点、E3 非研究性文献）。仅有题录不能判断方法质量。
4. **建立证据矩阵并落盘**：用 `research_write` 写 CSV，或用 `run_python` 读取 `references/library.json` 生成后打印行数。列至少包括：`id,title,year,source,level,population_or_system,design,sample_size,exposure_or_method,outcome,key_finding,limitations,relevance,decision`。未知字段留空，不猜测。
5. **逐条评级**：把“作者主张”“实际测量结果”“你的推断”分列。对每个主题总结一致、分歧、证据强度与研究缺口；引号内必须是原文可核对词句，摘要内容不得写成全文结论。
6. **给证据分级并交接**：明确哪些可用于最终稿引用，哪些只能作为候选。优先用 `pdf_read` 核对关键论文的方法与结果页，记录页码。

## 交付格式

- **检索执行摘要表**：来源、检索词、真实返回/登记数、失败或限流、备注。
- **纳排流水**：初始 `[R#]` 数 → 去重 → 排除原因计数 → 纳入矩阵数量；数字须能由工具/矩阵文件复算。
- **证据矩阵**：Markdown 表格展示最相关的 5–10 条，并说明完整 CSV 在工作区的位置与实际行数。
- **主题综合**：共识、分歧、证据限制、可检验缺口。每个具体判断后标 `[R#]` 或写“属研究推断”。

## 质量闸门

- 未调用 `scholar_search` 却说已新增检索；或编造不存在的 `[R#]`、DOI、样本量：返工。
- 把仅有摘要/题录的证据写成随机对照、全基因组或因果结论：降低层级或删除。
- 搜索结果有偏或来源失败却宣称“覆盖全部文献”：改为“有限检索”，列出局限。
- 没有真正写出矩阵文件或实际行数：不要声称已保存。
