# Seow 更新日志

## Seow 0.9

- 版本更名为 **Seow 0.9**。
- **移除全部 Claude / Anthropic 模型接入**：删除 Claude 供应商条目和 Anthropic SSE 协议分支，模型角色白名单只允许 GPT、DS、Gemini、Qwen、OpenAI 兼容；移除外观角色和额度面板的 Claude 入口。旧配置中的 Claude 条目、Claude 模型名与 Anthropic Base URL 被忽略，保存时清理；OpenAI 兼容等通道也拒绝 Claude/Anthropic 模型名，调用 `providers._entry` / `chat` 时再次强制拦截。
- 汇总手机端全应用控制台、科研工作站多代理与工具链、长程任务、定时研究，以及本轮修复的名称式技能加载、文献来源参数、混合工具格式、并行阶段隔离、成员预算收尾、敏感检索拦截和子进程环境白名单。
- 测试验证旧配置被清理、Claude 供应商保存被拒绝、Anthropic 协议与别名无任何调用入口。

- 保留 Seow 多智能体群聊导航，科研项目独立保存分工和资料。加大左上角「返回群聊」按钮。
- 提供 Quick、Solo、Delegate、Cluster 四种代理模式。默认主从协作，支持动态派发、并行调研、成员消息与续聊。
- 增加任务控制台、待办、结构化提问、规划模式、独立工作树及用户启用的定时研究。
- 提供科研依赖检查和每轮环境清单，补充[操作指南](RESEARCH.md)。

## 本机升级 · 科研工作站工具链

- **Seow 手机端（全应用）**：新增 `mobile_bridge.py` 回环桥接（127.0.0.1 随机端口、每进程令牌、全任务紧凑快照、`message`/`stop`/`new_task` 幂等账本和回执），以及本地 DSH 插件 `mobile/dsh-seow-mobile-plugin`。插件把已配对 AI-HUB 的扩展取数通道接入整个 Seow：科研工作站、普通分工/复核、双人接力、Agent Teams、长程任务、本地处理、外部模型对话和自定义工作流都在同一手机任务列表；可看状态/阶段/轮次/工具统计/步骤/长程台账/动态/最近输出，可发送、插话、两步停止，并可列出电脑已装工作流、选一个新建任务（`new → useWorkflow → send`，发送失败清理新会话）。电脑离线显示离线且不排队、不唤醒。支持运行中自动中继和登录后台启动，不新增监听公网端口、不需要新 VPS。详见 [手机端指南](MOBILE.md)。
- 修复科研工具链 `skill_load` 把技能名称误当内部哈希 ID 导致的「技能不在本群已开放范围」误报：现在 `id`、`name`、`skill`、`slug` 均可直接传展示名称（如 `seow-experiment-design`），兼容大小写、前导斜杠和复制的 `SKILL.md` 路径；内部 ID 继续有效。名称仍须在本轮科研目录及群技能授权范围内，未知名称会提示真实原因与本阶段可用技能。`offset`/`limit`、文本读取、PDF 页范围、检索条数、超时等数值参数的 `null` 或空字符串统一回退默认值；立即加载工具链提示会标明可直接传名称，无需先搜索。
- 修复电脑端科研工作站 Cluster/Delegate 模式的联网文献检索：子任务节点默认 `effort="auto"` 先按与主工作流相同的规则解析为合法 DeepSeek 思考深度，不再让 A1/A2 文献成员在调用模型前报「未知的 DS 思考深度」；独立文献成员明确允许调用 `scholar_search`。同时修正 arXiv 关键词查询必须使用 `all:"machine learning" AND (...) ` 字段布尔语法、对 Crossref/Europe PMC 按标题与摘要的主题词重合度重排真实命中、并在实际检索后移除「本轮未发起联网检索」旧占位说明。公开接口实测可用；它们仍不是 Web of Science/Scopus 机构订阅检索，也不绕过付费全文。
- 修复 `scholar_search` 的来源参数解析：旧实现按逗号/空白拆分，会把 `Crossref,arXiv,Europe PMC` 里的 `Europe PMC` 拆错并拒绝整次检索。现在支持字符串、列表、JSON 列表、大小写、下划线、中文逗号/顿号、全空格分隔和 `EuropePMC/PubMed/PMC` 别名；空值或 `all/全部来源/默认` 使用全部三个来源，重复去重；未知来源（如 Google Scholar、Scopus）在回执中注明并忽略，其余受支持来源继续检索，只有完全没有受支持来源时才返回明确错误。
- 修复 DeepSeek 混合工具调用格式导致「文献精读与证据 · 工具请求 · 没有执行」的误拒：模型写出了完整 `<<TOOL_CALL>>{JSON}`，但遗漏 `<<END>>` 并在尾部混入原生 `</｜｜DSML｜｜ parameter/invoke/calls>` 闭合标签。`toolbox.parse_tool_calls` 改用 `JSONDecoder.raw_decode` 解析嵌套花括号/代码中的括号，接受规范的 `<<END>>`、完整 JSON 结尾、以及仅有孤立 DSML 包装尾标的形式；主团队流程新增 `is_tool_wire_output` 仅在整个回复是工具线格式时执行，仍拒绝夹带说明文字或残缺 JSON；同时支持纯原生 DSML 工具线格式。研究工具提示再次明确禁止混用 DSML/XML 原生标签。
- 对新增科研代理/工具链/定时任务后端做全量审查：`Toolkit.current` 由共享可变字段改为线程局部，并在每次 `invoke(name,args,stage)` 绑定实际阶段，修复并行文献成员读取材料清单时误报主线程 `scope` 的问题；`scholar_search` 的公开查询在联网前统一做敏感信息拦截；传给模型生成脚本的子进程环境改为白名单，不再继承桌面进程的任意 API key/Token 环境变量；科研分工提示保存前检查敏感内容；子任务工具循环与主流程统一要求整段工具线格式。已确认定时任务创建默认停用（模型调用不能启用）、子任务只能只读/检索而非写入或执行、只读模式禁用代码执行，完整测试 179 项通过。**残余边界：`run_python`/`run_powershell` 仍以当前 Windows 用户权限运行，不是操作系统级沙箱。**
- 修复并行文献成员临门失败：`Console.loop` 原来按循环次数而不是真实工具调用数计数，最后一次调用后直接抛「未在可用工具次数内完成」，没有收尾轮，导致已经完成 55 次成功调用并登记 224 条记录的 A1–A3 被标为失败、其综合输出为空。现在按实际工具调用次数扣减阶段预算，用尽后强制切换为无工具收尾轮，让成员基于真实回传直接交付；若模型仍输出调用标记，最多重试两次后保留最后取得的真实工具结果作为明确标注的未完成摘录，且不执行额外工具。主流程收到成员的阶段小结后不再把「已检索到证据但尚未综合」误判成整项失败。
- 用 REA 7.2.0 静态拆解本机 ClawsGO 1.1.5 的 Skills 实验室、工具元数据与本地 daemon，确认其可用工具随模式变化、技能按团队安装/启停、资源用 `@` 注入，回合子进程以流式事件回传输出且界面展示工具状态与结果。Seow 按自己的 Python 架构重建同类闭环，不依赖于 ClawsGO 服务。证据、局限和对照见 [REA 对照记录](docs/CLAWSGO-RESEARCH-TOOLCHAIN-REA.md)。
- 科研工作站新增「科研工具链」：分阶段（默认）、全程、只读核验、仅技能说明。科研阶段模型可真正调用 `research_inventory/research_read/research_write/data_profile/pdf_read/run_python/run_powershell`、`scholar_search`、`skill_search/skill_load`；阶段白名单在运行时校验，写入限制在每轮 `work/` 工作区。`scholar_search` 的新命中会登记为 `[R#]` 并更新本地证据表；模型代码与 PowerShell 回执可继续用于后续推理。
- 每次调用在运行记录中显示状态与结果，归档 `toolchain.md`、`toolchain.json` 并并入 `manifest.json` 和文件校验；工作区文本/数据/图表产物也进入本轮档案。说明：任意 Python/PowerShell 以当前本机用户权限运行，不是 OS 沙箱；需要只读时选「只读核验」。
- 新增 12 份 Seow 原创中文科研技能（MIT），按六阶段覆盖立项、证据缺口、证据矩阵、精读、实验设计、低算力机器学习、数据审计、统计报告、出版绘图、论文初稿、论证审计和引用一致性，每份写明允许工具、步骤、交付与质量闸门。连同原有 4 份外部 MIT 技能，全新安装共内置 16 份；参考环境目录从 227 项增至 239 项。
- 科研技能选择器展示说明摘要；开始研究可看到各阶段工具链的实际含义与费用/权限提示。本地处理与「仅技能说明」不执行工具调用。

## v1.4 · 科研工作站与智能分工

### 科研工作站

- 从左侧「科研工作站」输入课题或选择项目文件夹。可附加 PDF、项目说明和数据表，按立项、文献精读、实验设计、结果解读、论文撰写和独立复核六个阶段推进。复核提出修改意见后，稿件返回写作节点。
- 选填公开关键词，可检索 Crossref、arXiv 和 Europe PMC。工作站分别记录每个来源的返回情况，区分题录、摘要和带页码的 PDF 节选。留空不发起文献检索。
- 读取 CSV、TSV 和 XLSX 首张表，支持描述统计、分组比较，以及一元线性回归和均值基线的五折对照。没有数据时输出研究计划。内置示例使用 96 条模拟记录，无需模型即可运行。
- 可预览文稿、图表、来源和审稿意见。按轮次保存 Word、Markdown、BibTeX、结果表、PNG、SVG、PDF 和复现脚本。项目原文件保持只读。
- 新增按阶段、用途和来源筛选技能的界面。每阶段可优先指定 3 项。**发布包内置 4 份科研技能说明**。完整参考环境从 12 个 GitHub 项目匹配了 227 项，另外 223 项由本机技能库提供。实际数量取决于本机安装和群权限。技能说明用于指导模型，不会自动运行上游代码、控制仪器或开通付费服务。

### 协作、图片与界面

- 标准项目工作流支持智能分工，可配置执行与复核模型、预算和任务路线，在群详情中查看分工与验收条件。自定义及长程工作流沿用各自的流程图。
- 增加纯本地启动入口 `local_only.pyw`。本地模型服务需自行部署。支持粘贴、拖放或选择图片，按需使用本机 OCR 或视觉模型。原图不写入群聊记录。
- 可将工作流设为新群默认值，已有群保持原快照。群聊支持置顶、重命名、删除和恢复。新增额度面板、可折叠任务清单与群聊切换动画。
- 增加本机生成的 DiceBear 头像、自定义头像，以及「龙妈与肥鱼」主题和配套的 23 组静态与动态角色素材。

### 安装与升级

1. 在 Windows 10 或 11 上安装 Python 3.12 和 Microsoft Edge。下载并解压 **seow-1.4.zip**。升级时建议退出旧版本，解压到新目录，保留自行修改的 `adaptive_dispatch.json`。
2. 在解压后的源码目录执行 `python -m pip install -r requirements.txt`。需要本机 OCR 时再执行 `python -m pip install -r requirements-ocr.txt`。
3. 执行 `pythonw main.pyw`，打开「科研工作站 → 运行本地示例」。默认模型协作需要已登录的 Codex 和 DeepSeek Harness。已有用户的群聊、备份及本机配置保存在 `%LOCALAPPDATA%\DualDeskData`。

[科研工作站指南](https://github.com/Tolunce/Seow/blob/v1.4/RESEARCH.md) · [智能分工与工作流](https://github.com/Tolunce/Seow/blob/v1.4/WORKFLOWS.md) · [与 v1.3 的完整差异](https://github.com/Tolunce/Seow/compare/v1.3...v1.4)

历史版本见 [v1.3](https://github.com/Tolunce/Seow/releases/tag/v1.3) 和 [v1.2](https://github.com/Tolunce/Seow/releases/tag/v1.2)。
