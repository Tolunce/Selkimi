# Tolunce-1.1 · 本地工具箱与自动技能

Tolunce-1.1 在原有工作台上加了一层**在本机执行、全权限、所有智能体可直接调用**的工具层。实现思路来自 ClawsGO 的本地主机能力（文件、终端、工作区）与 DSH 的工具调用卡。

## 1. 入口与状态

- 左侧栏 **工具箱**：列出全部工具、已检测到的本机运行时（Python / Node / Git / Bash / FFmpeg / GH / REA / DSH / PowerShell），并支持手动输入 JSON 参数试运行。
- 顶部标识与窗口标题为 **Tolunce-1.1**；桌面快捷方式 `Tolunce-1.1.lnk` 指向同一源码。
- 所有工具调用**不逐次询问**，以当前 Windows 用户权限直接运行，可访问项目目录以外的任意本地路径。没有管理员提权（UAC 仍由系统控制）。
- 工具输出会通过现有模型请求发送给选中的 GPT/DS；读取本机敏感内容前请自行判断。DS 路径仍会经过原 `flash.SENSITIVE` 隐私过滤。

## 2. 工具清单（12 个）

| 工具 | 作用 |
| --- | --- |
| `system_info` | 本机系统、默认目录、运行时、工具箱清单 |
| `fs_list` | 列目录，可设深度和条目上限 |
| `fs_read` | 读取任意 UTF-8/文本文件，带行号和分页 |
| `fs_write` | 写入/追加任意本地文本文件，自动建父目录 |
| `fs_edit` | `old` → `new` 精确替换，默认唯一匹配；可 `replace_all` |
| `fs_search` | 正则搜索文件名或内容，可加 glob |
| `run_powershell` | Windows PowerShell 命令，返回 stdout/stderr/退出码 |
| `run_python` | 用本机 Python 3.12 执行代码 |
| `run_tool` | 用参数数组直接运行 Python / Node / Git / Bash / FFmpeg / GH（应用内置路径，不依赖 PATH） |
| `rea_inspect` | 调用本机 REA 7.2.0 对单个文件做静态检查 |
| `skill_search` | 搜索本机 2,341 个内部 skill 的名称+描述 |
| `skill_load` | 加载一个 skill 的完整 SKILL.md |

`fs_write` / `fs_edit` 成功后自动生成**编辑卡**（+N/−N、统一差异、已写入），其他调用生成**工具箱日志卡**。全部调用和耗时写入 `%LOCALAPPDATA%\DualDeskData\toolbox-audit.jsonl`（8 MB 滚动）。

## 3. 智能体如何调用

底层 GPT（Codex app-server 文本模式）与 DS（DSH headless read-only 文本模式）仍是**无原生工具的文本引擎**。Tolunce 在 `toolbox.agent_loop` 给每次模型调用加上一份工具协议：

```
<<TOOL_CALL>>{"name":"fs_read","arguments":{"path":"README.md"}}<<END>>
```

循环：模型请求 → 本地执行 → 结果回传 → 模型继续；无工具调用时把最终回答作为气泡输出。每次请求最多 8 轮工具调用，超过会报错停止（不会无限循环）。普通 JSON 规划/复核输出不会被当作工具（仅带 `name` + `arguments` 的对象才解析）。调用记录保持 `task["messages"]` 不被污染，只会追加 `task["events"]` 卡片。

已经接入的调用点：

- 主聊天单智能体（GPT / DS）与自动/协作分工；
- 团队的每一步（包括规划、执行、复核）；
- 项目交付 handoff 的定位/评估/生成补丁、GPT 规划、GPT 复核；
- 自定义工作流的每个 agent 节点。

同一任务里所有角色共享这套工具层，没有“只有主智能体才能用”的限制。`run_python` 与 `run_powershell` 可继续调用机器上其他 CLI；这就是“现有工具都在箱子里”的实际含义。

## 4. 自动技能，不需要人再选

- 每条用户消息进入 `jobs.context`（普通聊天/团队/handoff）或 `run_workflow`（自定义工作流）时，都会在本地自动搜索 2,341 个 skill 的名称与说明（本地 TF‑IDF 风格打分；无网络）。
- 得分足够高且与用户任务明显相关的 **前 3 个** 技能会自动带进提示词；若用户之前手动选了技能，也会保留，再补最多 2 个自动匹配项。通用中文词（如“文件/读取/本地/工具/分析”）已降权，避免把无关技能塞进提示词。
- 画布/聊天右侧的“**自动技能：…**”会显示实际匹配的技能名称（记录在 `task["autoSkills"]`）。
- 同时给模型提供 `skill_search` / `skill_load`：若自动匹配还不够，智能体会自己按需搜索并读取完整 `SKILL.md`，无需用户知道技能名称。
- 自动技能内容若触发 DS 的隐私过滤，会被跳过，不会阻断正常任务（`resources.safe_skills`）。

## 5. 手动与外部接入

- 工具箱面板选择工具 → 填 JSON → **运行工具**；结果会写入当前任务对话卡片（仅空闲任务允许手动试跑）。
- 外部 MCP/JSON-RPC stdio 入口：

```powershell
python Tolunce-1\toolbox.py --stdio
```

支持 `initialize`、`tools/list`、`tools/call`，与 Tolunce 智能体使用同一份 `TOOL_SPECS` 和完全权限。该入口未被 Tolunce 自身依赖，是可选的互操作接口。

## 6. 文件与安全边界

- 无项目路径白名单，无逐次授权。`fs_*` 工具可访问当前用户能访问的任意路径。`fs_write/fs_edit` 直接修改文件后生成差异卡，**不走原来的 GPT 审查交付包**；需要审查后写入时仍用 “项目与权限” + 普通项目消息（handoff）。
- 不要用 `run_powershell` 做自己无法接受的破坏性操作；工具结果和调用卡都保留在任务 JSON/审计日志，可人工追溯。
- 某些 DSH/模型输入检查会拦截疑似密钥内容（`flash.SENSITIVE`），这是模型请求层原有保护，不影响本地工具的路径权限。
- 写入没有强制回收站；若需回滚，应从修改前状态自行备份或用文件历史。原有 handoff 的备份/撤回流程未被替换。

## 7. 改动文件

新增：`toolbox.py`、`tests/test_toolbox.py`、`TOOLBOX.md`

修改：`engines.py`（GPT 工具协议指令）、`jobs.py`（工具循环接入 + 自动技能匹配）、`resources.py`（本地技能检索/安全过滤）、`main.pyw`（`toolbox` / `toolRun` API）、`index.html`、`app.js`、`ui.css`（工具箱 UI 与版本名）、`WORKFLOWS.md`

## 8. 验证

- 全量测试 49 项通过（新增 11 项工具箱测试：越界路径写入、读写/搜索/编辑、Python/PowerShell/Node、JSON 工具协议、未知工具错误回传、子智能体真实工具循环（桩模型）、自动技能匹配、工作流节点工具箱注入）。
- 真实 **DS** 工具循环：在隔离临时目录中调用 `fs_read` 读取 `probe.txt`，返回 `证物编号是 TOLUNCE-42`，耗时约 7.4 秒；tokens 统计已合并。
- 真实 API 端到端（`--test` 服务→新建任务→DS 自动读绝对路径文件→返回验证码→删除测试任务）：7.1 秒，状态“已完成”，产生 `工具箱 · 读取文件` 日志。
- 无头 Edge：品牌/标题显示 Tolunce-1.1；工具箱面板显示 12 个工具、6 个运行时、REA/DSH/PowerShell，并标记全权限。
- 真实 GPT 工具循环测试受阻：当时 Codex 返回 `usageLimitExceeded`（额度恢复前不可用）；GPT 分支已通过代码审查/单元桩与旧回归测试，不能把它说成已实测。


## 9. 输出提速（2026-12-20 追加）

- 之前引入工具箱文本协议时，模型输出被**整段缓冲**到调用结束才显示，造成“发完消息先空白一会儿，随后整段弹出”。已改为 `_StreamGate` 流式门控：普通文本从首个 token 起就逐步写入对话气泡；以工具标记 / JSON / 代码围栏开头的响应被暂存，工具调用标记与中间 JSON 不会闪到用户气泡中；若回复先说了几句话再调用工具，工具执行后重置气泡，最终只显示当轮最终答复。
- 还修复了前端首包延迟的另一个来源：`sync()` 后现在会按当前 `busy` 状态**立即重排**下一次轮询，不再沿用发送前遗留的 2.5 秒定时器。发送后首轮状态刷新期望在约 360ms 内开始。
- 工具协议提示从 1,752 字符压缩到 1,003 字符，降低首轮模型输入与预填充开销。
- 真实 DS 测试：当前 DSH headless (`--json`) 在一次 step 结束时才发出 `text`/`final` 事件（源码 `dsh-headless/src/index.ts` 98–100、423–424 行），因此它的**基础响应本身**仍只能整段到达（实测 ~4.2–4.4 秒）；这不是前端丢流。GPT/Codex 的 delta 通道和未来支持增量的引擎会按门控实时显示；GPT 当前额度受限，未能在线验证。
- 新增 3 项流式单测：调用中即可看到首段文本；工具标记不会流出；工具调用前的前言会在下一轮被清除。全量测试 49 项通过。


## 10. 2026-12-20 追加：GPT 额度恢复自动续接、思考深度隔离、单窗口与热刷新

- 每个普通任务新增 **GPT 额度恢复后自动续接** 复选框（任务面板右侧，默认不勾选，可随时切换）。仅在本机 Tolunce 服务运行期间由后台线程（4 秒轮询）检查本机缓存的 Codex 额度窗口。额度耗尽时状态进入 waiting；恢复后自动排队：先让 DS 依据任务状态、步骤、改动、最近对话生成“给 GPT 的现状与总结”，再以该摘要+原任务让 GPT 自动续接，生成新的 GPT 消息。最多每个恢复周期触发一次；持续目标模式由既有目标调度器处理，不重复触发。
- 相关 API：`gptAutoResume`；字段：`gptAutoResume` / `gptAutoState`；路由：`gpt_resume`。
- **思考深度隔离**：Tolunce 的 GPT 调用改用自己拥有的 `%LOCALAPPDATA%\DualDeskData\codex-home`（只镜像 Codex 登录令牌与默认模型名，配置里不保存思考深度），每次调用仍显式传 `reasoningEffort`。独立 Codex/GPT 客户端改 config.toml 不再影响 Tolunce；Tolunce 也不写它的 config.toml。模型目录读取也走独立 home。
- 所有子智能体节点的默认深度改为 `auto`（包括内置工作流、LLM 新编排的工作流），运行时按节点角色（规划/复核/执行/团队）与复杂度由各模型自行判断；模型选择器与每个节点的手动深度下拉仍保留，手动优先。
- **单窗口**：`main.pyw` 再次启动时若检测到已有的 Tolunce 窗口，会聚焦它并关闭重复窗口，不再新开；旧窗口若只是关闭但本地服务仍运行，重新点击入口会开一个。
- **自动刷新**：`state` 增加 `uiRevision`（index.html/app.js/ui.css 的 mtime+size 哈希）。前端检测到变化且空闲时自动 `location.reload()`，并在 sessionStorage 保存当前任务、草稿、消息草稿后恢复；忙时等本轮结束后刷新。本机服务与窗口都不需要手工重启。
- **DSML 兼容**：DeepSeek 偶尔输出了原生 `<｜｜DSML｜｜ calls>` / `invoke` / `parameter` 工具调用格式，之前被当普通答复显示并结束（“帮我整理我的桌面 → 干吧”）。现在会解析为工具调用并执行/回传（支持一条消息内多个 invoke、string=true 原样字符串、数字/布尔 JSON 参数），同时 Toolbox 提示明确要求只用 `<<TOOL_CALL>>...<<END>>`。旧任务中的那条未执行原生调用保留为历史文本，没有自动重放其中的移动/删除文件命令。
- 新增测试：`tests/test_gpt_recovery.py`（4 项）；`test_toolbox.py` 增加 DSML 解析/执行（2 项，现 13 项）。全量 56 项通过。


## 11. 语言设置（界面 + 全部模型回复）

- 侧栏 `🌐 语言` 打开界面与回复语言设置：界面可选 中文 / English；模型回复语言可选 跟随输入（auto）/ 中文 / English。设置保存为 `%LOCALAPPDATA%\DualDeskData\language.json`。
- 回复语言在 `engines.ds` / `engines.gpt` 的统一边界注入，因此对常规聊天、团队协作、审查、工作流子模型、GPT 额度恢复续接全部生效；手动模型设置与 `auto` 思考深度仍独立。
- 界面翻译在每次 render 后覆盖主要导航、按钮、状态、提示与恢复续接选项；聊天正文和用户内容不翻译。
- 新增 `tests/test_language.py`（2 项）。全量测试 51 项通过。

## 12. GitHub 打包与配置检查

- 新增 `README.md`、`requirements.txt`、`LICENSE`、`.gitignore`；本地已初始化 Git 仓库并提交。
- `.gitignore` 排除 `__pycache__`、`.graphlib_vendor`（约 38 MB 本地缓存）、`codex-path.txt`（本机绝对路径）、运行数据与本地配置。任务、审计、auth 令牌均在 `%LOCALAPPDATA%\DualDeskData`，不在仓库中。
- 配置检查：Python 模块编译与 `node --check app.js` 通过；全量 51 tests OK；本机 Codex 隔离目录、DSH、REA、PowerShell 路径检测通过；未发现硬编码 API key；GitHub CLI 已安装但当前未登录，因此尚未创建远程仓库/获得 GitHub URL。
- 自定义入口：模型/思考深度（切换模型）、项目路径（项目与权限）、本机 skills（技能库/导入 ZIP/扫描目录）、工具（工具箱）、VMware 虚拟机（虚拟机面板）。详见 README。


## 13. 外部 API 模型（2026-12-20 追加）

- 新增 `providers.py`：Gemini 原生 `streamGenerateContent` SSE、Anthropic Claude `v1/messages` SSE、OpenAI 兼容 `chat/completions` SSE（用于 Qwen DashScope，以及任意 OpenAI 兼容的 Kimi / GLM / Grok / OpenRouter / DeepSeek API 等）。
- 左侧新增「API 模型」配置面板；API Key 只写入本机 `DualDeskData/providers.json`，管理接口只回 `hasKey` 不回密钥。Base URL 必须 `https://` 或 localhost/127.0.0.1 HTTP。
- 输入框模式新增「外部」；`切换模型` 中新增「外部模型」下拉。`jobs.run_external` 用 `toolbox.agent_loop`，所以外部模型同样能流式显示、使用 12 个本地工具和自动技能；语言指令也覆盖它们。
- 对接约束：外部模型不参与 GPT 额度恢复/目标调度/团队协作；这是单独的聊天模式。真实 API 调用需用户自己的密钥，未在无 Key 环境做联网实测；已用本地假 OpenAI 兼容端点完成端到端验证，Gemini/Claude/Qwen SSE 解析有离线单测。
- `tests/test_providers.py` 新增 5 项，全量 56 项通过。GitHub 压缩包已按原路径 `Tolunce-1.1-github-upload.zip` 覆盖。
