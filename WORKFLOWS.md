# selkimi 1.2 · 子智能体工作流与对话卡片

这次改造把两块内容放进了原有聊天工作台，入口 **工作流** 在左侧栏。

## 两种档位

| 档位 | 操作 |
| --- | --- |
| 文字描述 | 在「工作流」窗口里用一两句话描述谁做什么、何时重做/结束；点 **用 GPT 生成流程图**。GPT 会把描述编译成节点、角色、指令、闸门和连线（草稿），随后自动打开流程图供检查。 |
| 流程图 | 直接新增/删除子智能体、闸门、结束节点；拖动节点位置；点选节点改 **模型（GPT/DS）、思考深度、指令、标题**；在右侧选择目标节点和条件来添加连线；下方可改连线条件和轮次/步数上限。 |

两种编辑方式共用 `nodes + edges` 结构。根据文字生成的流程图可以继续编辑，保存后可重复使用。

## 运行方式

1. 打开「工作流」，选已有流程或新建/编辑，点 **保存并选用**。
2. 回到聊天框。输入框上方出现「▶ 工作流 · 名称 ×」；输入用户任务并发送。
3. 每个子智能体的发言会作为聊天消息出现：显示子智能体名字、底层角色 `GPT/DS` 和轮次，GPT/DS 气泡不同色。右侧「方案与进度」同步显示节点状态。
4. 点击输入框上方的工作流标签 ×，或切换任务，都会取消当前选中的工作流（不会删除已保存配置）。

内置两个模板：

- **双人回环评审**（高级）：GPT 规划 → DS 执行 → GPT 复核 → 闸门 → 通过结束；不通过回到 DS，最多 3 轮。
- **双人接力**（简单）：GPT 拆解 → DS 执行 → GPT 汇总。

## 节点与连线

- `agent`：一个子智能体。有 `role`（GPT/DS）、`effort`、`title`、`prompt`。
- `gate`：本地闸门。读取紧邻上游输出的最后一行 `[PASS]` 或 `[REVISE]`；也接受 `{"pass": true|false}` 或明确的中文“未通过/通过”等结论。
- `end`：结束。
- `edges`：`{"from": "...", "to": "...", "when": "always|pass|fail"}`。

高级档可以设 `max_rounds`（一个闸门最多判几次需修改，1–8）和 `max_steps`（最多执行多少个 agent/gate 节点，1–40），防止图里不可控的循环。没有任何出边的 agent 会自然结束。

指令里可写变量：`{{input}}`（用户任务）、`{{previous}}`（上一节点输出）、`{{feedback}}`（上一轮复核意见）、`{{round}}`（当前轮次）。即使不写变量，引擎也会在指令后附上任务、上游输出和轮次作为运行上下文。

### 自然语言生成失败时

`workflowCompose` 用本机现有的 GPT（规划模式，high）生成；若暂时不可用/返回不是合法流程，会返回警告并回退到内置回环模板。界面会显示 `⚠ 警告`，不会把它说成 GPT 新生成的。

## 对话里的编辑/日志卡片（受 DSH 启发）

- **编辑卡**：本地差异预演后插入，显示路径、`+N/-N`、状态（待复核/需修改/已写入/已复核）和可展开的统一差异。
- **日志卡**：本地静态校验、写入项目、以及每次工作流的运行轨迹，都显示为可折叠的日志条目。工作流运行中日志随节点完成持续更新。
- 卡片存在 `task["events"]`，不混入给模型作上下文的 `task["messages"]`；聊天区把两者按 `at` 时间合并。因此不会破坏原来的对话/上下文/目标恢复逻辑。
- 原有项目交付的 `handoff → GPT 复核 → 写入/备份` 安全检查完全保留；卡片只是追加的可视化记录。

## 数据与接口

- 工作流定义保存在 `%LOCALAPPDATA%\DualDeskData\workflows.json`。
- 新增接口：`workflows`、`workflowSave`、`workflowDelete`、`workflowCompose`；发任务用现有 `send` 额外传 `workflowId`。
- 运行路由 `workflow` 由 `jobs.run_workflow` 执行，仍走同一个单 worker 队列、停止/恢复机制和 `engines.gpt` / `engines.ds`。从 1.1 起，自定义工作流的每个子智能体都接入本地全权限工具箱（见 `TOOLBOX.md`）：可直接读取/写入文件、执行 PowerShell/Python/Node/Git/FFmpeg/GH、REA 等。原有项目交付流程与备份保持不变。

## 改动文件

- 新增：`workflows.py`、`chat_cards.py`、`tests/test_workflows.py`
- 修改：`jobs.py`（workflow 路由 + runner）、`main.pyw`（API）、`handoff.py`（在预演/审查后产生编辑与日志事件）、`index.html`（工作流入口）、`app.js`（卡片渲染 + 工作流 UI）、`ui.css`（新样式）
- 备份：工作区 `tolunce-backup-2026-12-20-pre-workflow/`

## 验证

- `python tests/test_workflows.py`：8 项通过（定义校验、存取、图条件、回环、最大轮次、线性流程、差异卡）。
- 全量现有 + 新增测试：49 项通过（运行于临时 `LOCALAPPDATA`）。本地工具箱与自动技能见 [TOOLBOX.md](TOOLBOX.md)。
- 真实 GPT `workflowCompose` 测试：生成 5 节点、5 条边、`[PASS]/[REVISE]` 复核闭环，耗时约 35 秒（样本见 `research/rea/composed-workflow-sample.json`）。
- 无头 Edge 端到端：画布 760px 内完整显示 5 个节点与 SVG 连线；模拟生成回复可切到高级画布；保存后可选用并出现工作流标签；用示例任务验证了 5 个彩色子智能体气泡、编辑卡和日志卡。


## Agent Teams 团队流水线（2026-12-20 新增）

内置工作流 `builtin-agent-teams`（「Agent Teams 团队流水线」），参考 superpowers 的 `subagent-driven-development` / `dispatching-parallel-agents` 与 wshobson/agents 的 `agent-teams`：

- **team-lead**（两段）：先产出计划、验收标准、风险，再拆成 2–5 张可独立验收的 TASK 卡（TASK-ID、文件所有权、验收、验证），最后总复核与汇总。
- **implementer**：按任务卡独立子任务实现，强调 fresh context、最小必要输入和逐任务自验。
- **reviewer × 3**：`review_spec`（规范/验收）、`review_security`（安全/文件所有权）、`review_quality`（质量/可维护性）由 `parallel` 节点通过 ThreadPoolExecutor **并发运行**；全部 reviewer 最后一行 [PASS] 才通过，否则输出汇总为 [REVISE] 进入闸门。
- **debugger**：闸门失败后只读分析竞争假设、根因、最小验证与给 implementer 的修复任务卡；然后回到 implementer。
- **文件所有权边界**：每个 agent 节点新增可选 `teamRole`（team-lead / implementer / reviewer / debugger）与 `owns` 字符串数组字段；工作流属性面板可编辑。工作流运行时会向所有节点提示各角色的 owns 与“只有 implementer 可在自己的 owns 范围内写入，其他角色只读”，reviewer 负责核对越界。目前这是提示词/契约层的边界，不是 OS 级文件沙箱。
- **并行节点**：`type="parallel"`, `branches=[agent节点id...]`, `join="gate节点id"`；最多 4 个分支。执行时预创建步骤/消息，线程只更新自己的流式文本，主线程汇总。
- 提示词编译器 COMPILE_PROMPT 支持生成 teamRole/owns/parallel 字段。
- 本地技能库已直接导入两份纯知识型 SKILL.md：`multi-agent-patterns`（03eea256670406b8）、`long-horizon-prompting`（8bbeabace2093031），来源 muratcankoylan/Agent-Skills-for-Context-Engineering（GitHub main 分支），用于计划/分工约束。
- 新增 2 项工作流测试（四角色、并行审查实测峰值=3），全量 58 项通过。
