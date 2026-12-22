# ClawsGO 科研工具链：REA 拆解与 Seow 实现对照

## 范围与方法

- 目标：本机安装的 ClawsGO Science 1.1.5（进程参数 `--clawsgo-version=1.1.5`），只读分析其发行包；目标是理解科研技能、工作模式和工具调用的公开契约，不是复制其专有实现或提示词。
- 工具：本机 `rea-agents 7.2.0`，先 `inspect-artifact` 清点 ASAR，再用 `extract-artifact` 解到独立工作目录，随后 `analyze-javascript-application` 对主进程、preload、渲染入口、Lab 与 Skill 详情等 12 个文件做 JavaScript/Electron 静态分析；另对 `dist/daemon.js`、`resources/daemon/dist/index.mjs` 与工具元数据做只读审阅。没有运行被分析应用的指令、没有改它的安装包或账户数据。
- 证据留在工作区 `seow-research-upgrade/rea/`：`clawsgo-artifact-inventory.json`（REA canonical bundle，完整容器清点 3806 occurrences）、`clawsgo-js-evidence.json`（完整应用分析）、以及便于审阅的 `formatted/` 派生文本。ASAR SHA-256：`8a47be03e636444e805102b26f5bb034c1f8c2c6cb289057151504ede1092f9c`。主要 REA Evidence ID：artifact inventory parent `ev_8d880bf466fb96c9afdfb622eb3727f9be076dbfb724f9133bc8b98584c07636`；JS application parent `ev_d51933d8a043f9f8d7b56173d5dea3179c55bc02de884395dff74222375551d1`。

## 实际观察到的契约

### 1. 技能是带版本、文件和示例的独立能力包

- `SkillDetailDialog-DEQmWSTt.js` 的 API 命令包括 `getSkillDetail`、`downloadSkillFile`、`installSkill`、`uninstallSkill`、`setSkillEnabled`、`searchSkillMarket`、`listGithubSkills`、`installHostSkill`、`uploadHostSkillArchive`、`getHostSkillDetail`。team 接口以 `teamId`、`slug`、`rev` 定位，另有宿主（host）视角的安装/上传接口。
- Lab 页的官方技能列表使用 `installed`、`required`、`enabled` 状态；文案说明官方技能为团队安装，装卸、启停对全队所有主机任务生效，且界面对非管理员隐藏安装动作。技能详情能浏览包内文件，展示作者、licence、版本、示例 prompts。
- REA 静态分析没有恢复远端市场或服务端安装逻辑（它们不在客户端包内）；上述是发行版暴露的客户端契约。

### 2. 技能、工作流和资源通过显式引用进入任务

- `api-D7kQW_Ut.js` 里的引用语法：`@[skill:slug|label]`、`@[software:id|label]`、`@[data:id|label]`、`@[workflow:id|label]`、`@[conversation:id|label]`、`@[file:path]`。UI 的 mention 节点类型也含 `skill`、`resource`、`workflow`、`conversation`、`slashCommand`。
- Lab 页把 `software` / `data` / `model` 资源分成不同领域和类别；资源卡片有版本、简介、打开详情和「使用」按钮。「使用」把资源插入聊天输入框（`@` 引用）并切回聊天。
- 这说明 ClawsGO 不是把所有方法一次性塞入系统提示，而是按任务选择技能、资源和工作流。具体远端如何展开这些引用属于未包含在发行包里的服务端逻辑，不作超出代码证据的断言。

### 3. 可用工具由工作模式决定，工具种类清晰可数

- `ChatInput-nk-r-61G.js` 四个模式 id：`quick`（直接回答，不调用工具）、`solo`（单智能体端到端）、`delegate`（主智能体规划、子智能体执行）、`cluster`（多子智能体并行，面向大规模调研与深读）。UI 明确提示切换模式会改变可用工具并重置上下文缓存，cluster 算力消耗最高。
- `api-D7kQW_Ut.js` 与 `toolMeta-CS6cf7cM.js` 的工具标签映射包含：`Read`、`Write`、`Edit`、`NotebookEdit`、`Bash`、`Glob`、`Grep`、`WebSearch`、`WebFetch`、`Skill`、`Task`/`Agent`、`SendMessage`、`ListAgents`、`Workflow`、`StructuredOutput`、`AskUserQuestion`、计划/工作树/定时/Cron 与任务清单工具、浏览器、computer-use、`mcp__clawsgo__web_search`、`mcp__clawsgo__generate_image`、`mcp__clawsgo__deliver_files` 等。工具进度文案包括扫描文件、文件搜索、聚合检索、阅读网页、读/写/编辑、调度与继续子智能体、使用技能、创建/开始/完成待办、规划方案等。
- 这是客户端可显示的工具集合，不等于每个模式或每台主机实际启用全部工具；动态启用策略在服务端。可确认的是「按模式选择工具集」这一产品语义，以及工具输入/状态在 UI 的呈现。

### 4. 本地守护进程负责主机能力；每回合单独起进程

- `dist/main.js` + `dist/daemon.js`：已注册设备时由 Electron 壳启动随包 Node 运行 `resources/daemon/dist/index.mjs`，注入 API URL、设备 token、workspace root；异常按退避重启，退出前优雅停 daemon。
- `resources/daemon/dist/index.mjs`：通过 WebSocket 与 API 保持连接；RPC 分发 `turn.spawn` / `turn.kill`，以及 `terminal.*`、`pty.*`、`fs.*`、`workdir.*`、`host.status/probe`、`skills.stage` 等。`turn.spawn` 把 `turnJson` 写入临时文件，以 `node --input-type=module -e <loader>` 起独立子进程，传入 cwd/env，将 stdout 按行发成 `turn_stream`、退出发成 `turn_exit`；`turn.kill` 在 Windows 用 `taskkill /T /F`。actual model loop、prompt 组装和工具执行决策都在服务端/回合 JSON 里，未包含于客户端包。
- `skills.stage` 把 `tarB64` 写为 `~/.clawsgo/tmp/clawsgo-skills-<syncId>.tar.gz` 与对应 `.ok` 标记，说明技能向主机侧同步也走带同步 id 的暂存协议；其解包与生效逻辑不在该 bundle 内。

## 证据强度与不知道的部分

- REA JavaScript 分析报告 `coverage.status=partial`：选中 12 个 source，其余 1360 个未纳入关系分析；部分大体积 minified chunk 碰到 per-file semantic node / alias budget；这不等于静态分析失败，ASAR 清点与原始脚本解出均成功。UI 行为并非全部动态运行验证；截图只作为与静态文案的交叉佐证。
- 未观察服务端模型调度、评分、上下文压缩、tool call 校验重试、凭证传递、云端宿主软件执行的具体实现；不能声称 Seow 与其内部实现逐行等价。
- 因而本次是「按观察到的外部/客户端契约重建同类架构」：模式感知工具集、显式技能/资源、回合化工具回执、任务待办与审阅可见性、状态审计；不包含其云端服务、市场、远程模型或专有内容。

## Seow 中重建的对应物

| ClawsGO 的观察 | Seow 本机实现 |
| --- | --- |
| 模式决定工具可用性 | `research/toolkit.py` 定义 `stage`（默认）、`full`、`readonly`、`off`。UI「科研工作站 → 科研工具链」可选；模式/阶段在每次实际执行前校验，非仅提示词。 |
| 技能包可浏览步骤与示例，按任务使用 | `bundled_skills/research/seow-*/SKILL.md` 共 12 份原创中文技能，含 `stage`、`tools`、步骤、产物与质量闸门。`R.scan()` 自动登记，`research.workflow.SKILLS` 每阶段优先内置方法；模型还能 `skill_search` → `skill_load` 全文按需取。原有 4 份外部 MIT 技能保留。 |
| 资源/工作流引用注入 | 科研工作站用显式文件夹/文件选择器、PDF 清单与公开关键词限定输入；`work/inputs/` 只复制选中表格/说明，`work/references/` 刷新证据快照，`research_inventory` 给出真实清单。当前没有移植聊天 `@[...]` 文本语法或远端资源市场。 |
| 真实工具集 | `research/toolkit.py`：`research_inventory/list/read/write`、`pdf_read`、`data_profile`、`scholar_search`、`run_python`、`run_powershell`、`skill_search/load`。范围专注科研证据与计算，不含浏览器、桌面 computer-use、图像生成、Cron 等通用工具。 |
| 规划—执行—复核与子智能体 | 沿用 Seow 六阶段科研工作流（GPT/DS 角色、gate 返修）并把每次 `Team.run` 升级为真实工具循环；`coordination.Team` 识别 `<<TOOL_CALL>>`，在阶段白名单内调用 Toolkit，把结果回填下一轮；保留步骤/分组/负责人可见性。没有动态嵌套子智能体或任务 CRUD。 |
| 主机子进程与回执流 | Seow 是单机 Python 工作站：`Toolkit` 在当前进程内调度本机 Python/PowerShell 子进程，保存 stdout/stderr/退出码，写入聊天 log 事件 `tool=research:<name>`。没有远程 daemon/云主机；本地工作目录与权限边界见下。 |
| 过程解释与可追溯 | 每次调用写 `toolchain.json`，归档时生成 `toolchain.md`；`manifest.json.toolchain` 记录完整 call 列表，文件哈希包含 `work/` 实际产物。UI 科研成果预览增加「工具链」页，运行卡显示调用次数。 |

## 新能力的安全与真实性约束

- `research_write` 仅在 `work/` 下写允许的文本扩展名，拒绝绝对路径、盘符、`..`、符号链接逃逸（按解析后的路径校验）。专用 `pdf_read` 只能读本轮已选 PDF 的真实页。`scholar_search` 只收公开关键词，使用固定的 Crossref、arXiv、Europe PMC 入口；新结果写入本轮 `papers`、`library.json`、`references.bib`、`evidence.md`，不能引用未登记的编号。
- `run_python` / `run_powershell` 以当前 Windows 用户权限、`work/` cwd 运行；任意代码没有操作系统级隔离，技术上能访问其他本机路径。文档与 UI 不把它宣称为硬安全沙箱；要禁止代码执行可选「只读核验」。原项目在默认/正常使用中只作为读取来源，测试检查数据字节未变。
- 所有结果经长度上限、敏感模式脱敏后回传；不把原始密钥写入 trace。调用超时、非零退出、未开放工具、路径违规都记为失败回执；连续失败/重复/达到阶段上限会暂停工具而不是循环消耗。
- 本轮实现全部为 Seow 仓库新增原创代码与原创技能文本；没有复制 ClawsGO 的专有源代码/提示词数据。

## 验证

- 改动前基线：现有 145 项测试全过。
- 新增 `tests/test_research_toolchain.py` 5 项：阶段白名单与越界拦截；真实 Python/PowerShell 执行、数据剖析与工作区写入边界；文献检索去重/部分失败/登记引用；四种模式；跨六阶段的完整 mock 模型→真实工具→回执→成稿复核→归档闭环；12 份原创技能注册、工具契约和默认路由。
- 完整回归 `python -m unittest discover -s tests -p "test_*.py"`：150 项通过。测试使用固定响应/本地临时目录，真实工具的临时输出只留在测试临时目录；集成测试对 `library.lookup` 的调用是 mock。
