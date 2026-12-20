# selkimi 1.2

selkimi 是一个 Windows 本地多智能体工作台：GPT 与 DeepSeek协作处理对话、项目检索、代码修改、工作流、本地技能和工具箱任务。对话、任务与配置默认保存在本机 `%LOCALAPPDATA%\DualDeskData`。

> 本项目是本地客户端，不会附带或代替 Codex GPT 与 DeepSeek Harness 的账号、登录态或模型服务。首次使用需在本机安装并登录它们。

## 1.2 更新

- 新任务页集中显示输入框和模型选项。开始任务后，宽屏窗口会自动显示进度和用量。
- 工作流、工具箱和模型设置使用统一配色，简化说明和重复提示。
- 删除任务、撤回修改和执行远程命令前，确认窗口会显示操作对象。

## 快速开始

1. Windows 10/11，Python 3.12。
2. `python -m pip install -r requirements.txt`
3. 按本机位置安装并登录：
   - Codex（GPT `/gpt` 模型目录来自 Codex `app-server` 的 `model/list`）；
   - DeepSeek Harness CLI（`dsh`，用于本机账号的 DeepSeek 模型）。
4. `python main.pyw` 或 `pythonw main.pyw` 启动，浏览器会打开一个本地单窗口。
5. 可选：`python -m unittest discover -s tests -p "test_*.py"` 运行自检。

项目没有云端服务器。页面由 `http://127.0.0.1` 的随机端口提供，并用随机密钥保护 API。只允许本机访问。

## Agent Teams 工作流与已导入技能

内置 **Agent Teams 团队流水线**（工作流面板）实现了 team-lead 计划与任务拆分 → implementer 独立子任务实现 → 3 个 reviewer 并行审查 → 验收闸门 → debugger 定位 → team-lead 总复核的流程。节点新增 `teamRole` 和 `owns`（文件所有权边界）字段，并支持 `parallel` 并行审查节点。

技能库已加入两份来自 muratcankoylan/Agent-Skills-for-Context-Engineering 的纯知识型 SKILL.md：`multi-agent-patterns`、`long-horizon-prompting`，用于多智能体规划和分工约束。详见 `WORKFLOWS.md`。

## 外部 API 模型（Gemini / Claude / Qwen 等）

左侧 **API 模型** 打开配置面板，分别填写 API Key、Base URL 和模型名（每行/逗号分隔），保存后打开 **模型设置**，将运行模式设为 **外部 API 模型**，再选择具体模型：

- **Gemini**：Google Generative Language 原生 `generateContent` SSE 接口（默认 `gemini-2.5-pro`、`gemini-2.5-flash`）
- **Claude**：Anthropic Messages API（默认预设 Claude Sonnet / Opus / Haiku 别名）
- **Qwen（通义千问）**：DashScope OpenAI 兼容接口（默认 `qwen3-max`、`qwen-plus`、`qwen-flash`）
- **OpenAI 兼容**：一个可编辑的通用槽位，可接 DeepSeek API、Kimi、智谱 GLM、Grok、OpenRouter 等；填入服务商的 OpenAI 兼容 Base URL、模型名和密钥即可

输入框模式条新增 **外部**。外部模型使用与 GPT/DS 相同的流式显示、本地工具箱文本协议、自动技能和文字长度检查（`<<TOOL_CALL>>…<<END>>`）。密钥只保存在 `%LOCALAPPDATA%\DualDeskData\providers.json`，不进入 Git。模型名默认值只是常用例子，厂商改名时可在界面随时修改。

注意：实际调用需要用户自己的各家 API Key；本项目不提供共享 Key。外部模型未接入 GPT 额度恢复续接或团队协作的 GPT/DS 角色，只在选择“外部”模式时使用。

## 自定义入口（界面）

- **语言**：左侧 `🌐 语言` 可选择界面中文/English，以及所有 GPT/DS 子模型的回复语言（跟随输入 / 中文 / English）。语言设置保存为 `language.json`；模型回复语言在引擎层统一注入，协作、工作流、自动续接均生效。
- **模型与思考深度**：`切换模型 ▾` 中选择 GPT/DS 模型及深度。默认为 `auto`，由模型按节点角色和任务复杂度判断；手动值优先。工作流每个节点也有自己的深度下拉。
- **工作流**：左侧 `工作流` 新建自然语言或画布工作流；节点可自定义角色、提示词、思考深度与连线，保存到本机。
- **项目与路径**：`项目与权限` 选择/关联项目；工具箱的 `fs_*`、`run_*` 可在当前 Windows 用户权限下访问本机路径。项目关联属于任务数据，不写进仓库。
- **本机技能 Skill**：左侧 `技能库` 可导入 ZIP，并把 SKILL.md 保存在 `DualDeskData/library`。也会扫描 DSH / Codex / `.agents` 等本机技能目录；自动匹配结果可手动替换。
- **工具**：左侧 `工具箱` 列出 12 个本机工具与运行时，可在界面手工调试；模型通过 `<<TOOL_CALL>>…<<END>>` 协议调用。每次调用写入 `DualDeskData/toolbox-audit.jsonl` 审计。
- **虚拟机**：左侧 `虚拟机` 读取 VMware Workstation 的 `%APPDATA%\VMware\inventory.vmls` 清单；可在界面启停/挂起。无 VMware 时此栏为空，不影响其他功能。
- **目标**：输入框下方 `目标` 勾选框开启连续多轮自动推进。
- **GPT 额度恢复自动续接**：右侧任务面板勾选后，本机服务运行期间监控额度；恢复后先由 DS 生成现状总结，再让 GPT 自动续接。持续目标模式有自己的调度器，不会重复触发。

## 目录

- `main.pyw` 本地 HTTP 服务与 API；`app.js` / `index.html` / `ui.css` 前端。
- `jobs.py` 任务队列、路由、持续目标、额度恢复交接；`engines.py` Codex/DSH 子进程调用。
- `toolbox.py` 本机工具与权限、`resources.py` 技能/虚拟机/额度、`workflows.py` 工作流。
- `providers.py` Gemini / Claude / Qwen / OpenAI 兼容外部模型适配器（SSE 流式、密钥本机保存）。
- `tests/` 离线回归测试（不调用真实模型，除已标注的集成验证需手动）。
- `TOOLBOX.md`、`WORKFLOWS.md` 功能细节。
- `provider-defaults/`、`router/` 为随项目保存的配置文件与本地路由资源；提交前请按需检查更新。

## 数据与隐私

运行时文件不进入 Git：`%LOCALAPPDATA%\DualDeskData`（任务、审计、技能、语言、模型访问权限、隔离的 `codex-home` 登录令牌镜像）、`codex-path.txt` 以及 `__pycache__`。不要把 `language.json`、`auth.json`、任务 JSON 或工具箱审计发给他人。`.gitignore` 已排除这些本机文件。

## 已知限制

- 目前仅支持 Windows（使用 `windll`、`winreg` 与 PowerShell）。
- GPT/DS 模型与 REA 检查依赖本机已安装的外部软件和账号；仓库不包含它们的可执行文件。
- 界面英文化覆盖主要导航、按钮、提示和状态文案；帮助/工作流详述等长文本仍为中文。模型输出语言由回复语言设置控制。
- DeepSeek Harness `headless --json` 目前一次 step 结束才发正文；客户端流式门控在它可用时逐段显示。
- VM 操作依赖 VMware Workstation；未安装时不会崩溃，只显示空列表。

## 许可证

MIT（见 `LICENSE`）。第三方组件（`router/`、`.graphlib_vendor/` 等）遵循各自原许可证；`.graphlib_vendor/` 是本地依赖缓存，已从 Git 排除。
