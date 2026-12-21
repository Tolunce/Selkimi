# Selkimi 科研工作站

从左侧「科研工作站」开始。点「运行本地示例」可用 96 条合成记录验证五折对照实验、图表与 Word 导出，不调用模型，也不发起文献检索。示例结果不代表任何实际测量。

## 从项目开始

1. 输入研究问题或选择项目文件夹。只有文件夹时默认使用目录名作为课题。存在顶层 README.md 或仅一张数据表时，工作站会在新建界面预选，启动前可以改选。原始文件只读。
2. 按需选择项目说明、表格和 PDF。文件名遵循 Selkimi 项目规则，单文件上限 16 MB。项目说明取 UTF-8 文本前 8000 字。每轮最多 5 份 PDF，每份从前 60 页提取开头与关键词相关的带页码片段。扫描件需先做 OCR。节选不能代替全文核查。
3. 需要在线文献时，填入可公开的检索词，或点「填入课题」后检查文字。留空不联网检索。检索请求只包含检索词与查询选项。Crossref、arXiv、Europe PMC 各自显示结果或错误。检索范围有限，来源可能限流，不构成系统综述的完整搜索。
4. 选「模型协作」后展开「科研技能」，按用途、阶段或 GitHub 来源筛选。默认自动匹配，每阶段最多优先指定三项。技能提供方法说明，工作站不运行上游脚本，也不会自动开通文献订阅、远程算力、图像生成或第三方 API。若群技能仅限已选，科研技能遵守相同限制。模型会收到研究问题、选定说明与 PDF 节选、检索记录、统计摘要和相关群历史。请只选可共享的资料。
5. 点「开始研究」。结果出现后点「查看成果」切换文稿、图表、结果表、文献和审稿意见。点「打开目录」获取 Word 以及全部文件。「研究设置」可在本群重跑，换目录会新建科研群。

只需要计算和报告时选「本地处理」。它不调用模型，不生成模型综述或独立审稿。填写了公开检索词时仍会检索。使用纯本地启动入口时只提供离线处理。常规桌面模式原有的额度轮询保持不变。

## 本地实验与统计

CSV 支持 UTF-8 或 GB18030，另支持 TSV 和 XLSX 首张工作表。首行必须是唯一、不为空的列名，建议写明单位。公式读取已缓存的值。单表上限为 10 万行数据、256 列。空行和所选列无法解析的记录会计入排除数。标识符、分组变量和数值列应在运行前核对。

| 方法 | 所需输入 | 实际交付 |
| --- | --- | --- |
| 描述统计与分布 | 至少两项有效值 | 均值、样本标准差、中位数、范围、直方图与经验累积分布 |
| 分组比较 | 分组列和数值列，2 至 12 个有效组 | 各组样本量与统计量、显示原始观测的箱线图。未进行假设检验 |
| 线性回归与基线对照 | 至少十行独立样本，预测和结果各一列 | 固定种子 1729，逐折训练带截距的一元回归和均值基线，对比折外平均绝对误差。时间序列或重复测量需另做验证设计 |
| 无数据 | 研究问题或项目说明 | 研究计划与可用材料，不生成测量值或结果图 |

工作站可执行上表中的本地数值分析。其余实验由协作成员设计并注明未执行的步骤。它不控制物理仪器，不直接运行项目代码，不把模拟结果作为实测结果。

## 写作、复核与复现

模型协作会在本地处理之后按立项、文献、设计、解读、写作、复核六个步骤工作。默认由 GPT 和 DeepSeek 交接，成员及其指令可在工作流里调整。来源 [R1] 等编号对应本轮文献库。自动检查可捕获未知文献编号、部分异常引用格式和未登记的 DOI。两名成员实际为同一模型时不能标成独立复核。审稿不保证每条文献的相关性、主张真实性或投稿合规性，研究者仍需读原文和核查数据。

每轮文件在本机 %LOCALAPPDATA%\DualDeskData\research\群编号\运行编号 目录下。删除群记录后独立档案仍会保留。文献表和摘要可能含未公开信息，对外分享前请核查。

- paper.docx 和 paper.md 是文稿，protocol.md 为实验设计。各模型节点另存分轮 Markdown。evidence.md、library.json 和 references.bib 保存来源、节选与书目信息。
- 有数据时，results.csv 与 results.json 保存数值，figure.png、figure.svg、figure.pdf 保存图表。原始数据只由用户保管，内置演示会附 demo.csv。
- 在归档目录中执行 `python reproduce.py "原始表格的完整路径"`，会检查与 analysis.json 记录的文件摘要是否一致，然后在新建的 replay 文件夹里重算。已存在同名文件夹时可加 `--out 另一个新目录`。本地依赖见 requirements.txt。manifest.json 记录环境、所选配置、阶段技能、角色和文件校验值。复现脚本复算数值与图表，不重放模型或实时检索。

## 技能与参考来源

**全新安装内置 4 份科研技能说明。** 它们来自 SciPilot、Academic Figure Generator 和 Research Paper Writing Skills，使用 MIT 许可，原文、许可证与 GitHub 文件标识见 [来源记录](bundled_skills/research/SOURCE.json)。

下表列出完整参考环境中的 12 个 GitHub 项目和 227 项去重后的技能。额外的 223 项来自本机已安装的技能库，保留原许可与使用范围，未随发布包分发。使用 `C:/ai-lib/catalog/CATALOG.json` 的环境可在「技能库」刷新目录。也可以在「技能库」导入含 SKILL.md 的 ZIP 并在群里选用。科研工作站按名称与群权限匹配可用项。星标为收录时的约数。

| 项目 | 接入方法数 | 主要用途 |
| --- | ---: | --- |
| [K-Dense Scientific Agent Skills](https://github.com/K-Dense-AI/scientific-agent-skills) | 54 | 检索、假设、统计、工程计算和绘图 |
| [Nature Skills](https://github.com/Yuan1z0825/nature-skills) | 16 | 精读、实验记录、期刊图和审稿 |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 38 | 立项、消融、证据与引用核对 |
| [Academic Research Skills Codex](https://github.com/Imbad0202/academic-research-skills-codex) | 1 | 综合研究规划 |
| [Orchestra AI Research Skills](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 21 | 机器学习实验、评估和写作 |
| [Research Paper Writing Skills](https://github.com/Master-cai/Research-Paper-Writing-Skills) | 1 | 论文章节结构与论证 |
| [Codex Claude Academic Skills](https://github.com/zLanqing/codex-claude-academic-skills) | 2 | 中文写作与办公文档 |
| [Claude Scholar](https://github.com/Galaxy-Dawn/claude-scholar) | 11 | 构思、图表、文献管理与自查 |
| [Auto Empirical Research Skills](https://github.com/brycewang-stanford/Auto-Empirical-Research-Skills) | 24 | 实证、因果、计量与复现 |
| [Academic Figure Generator](https://github.com/LigphiDonk/academic-figure-generator) | 2 | 框架图构思与提示词 |
| [SciPilot Figure Skill](https://github.com/Haojae/scipilot-figure-skill) | 1 | 按证据和数据形态选择图型 |
| [Medical Research Skills](https://github.com/aipoch/medical-research-skills) | 56 | 文献、报告结构、偏倚与质量检查 |

流程设计参考 [ClawsGO](https://clawsgo.ai/)、[AutoResearchClaw](https://github.com/aiming-lab/AutoResearchClaw) 与 [PaperQA](https://github.com/Future-House/paper-qa) 的项目分阶段、过程记录和证据定位思路。运行时不依赖这些平台服务。
