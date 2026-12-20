# selkimi 1.3 · 长程任务引擎

「长程任务」不是一条更长的提示词，而是工作流、持久文件、预算和闸门共同组成的本地运行时。它把四份 context-engineering 技能里的做法落到 selkimi：长篇任务写清验收与停顿、worker 按交接契约回执、原始产出落盘并按增量压缩、经过审计的进展才进入账本与长期记忆。

## 1. 怎么用

1. 打开左侧 **工作流**，选择内置模板 **长程任务 · 契约 / 交接 / 审计**。
2. 点 **保存并用于本群**，回到输入框写下任务并发送。
3. 右侧「群设置」会出现 **长程上下文** 卡片：当前轮次、压缩次数、验收账本条数、记忆命中、本轮上下文字符数和产出份数。点 **查看长程档案** 可看 `handoff.md`、任务契约、账本、产物索引和落盘文件；点 **打开档案目录** 可在资源管理器中查看完整原文与记录。
4. 工作流编辑器的画布下方有 **长程上下文 · 契约 / 交接 / 压缩 / 记忆** 开关。可以把它打开在自定义工作流上；第一个 agent 节点会被当作契约立项节点（也可由 `briefNode` 指定）。

内置流程：

```text
① 立项 · 任务契约（GPT） → ② 执行 worker（DS） → ③ 独立验收审计（GPT） → ④ 闸门
                                                                     ├─ [PASS] → ⑤ 收尾交付（GPT） → 完成
                                                                     ├─ [REVISE] → ② 执行（只带阻断项回修，最多 3 轮）
                                                                     └─ [PAUSE] 原因 → 目标等待（不进入收尾）
```

## 2. 和四份技能对应的机制

| 来源技能 | 在 selkimi 中实际执行的机制 |
| --- | --- |
| `long-horizon-prompting` | 立项节点写出伪形式化《任务契约》：定义与范围、成功谓词、不算完成、验收检查、失败模式、停顿条件、交接契约。用户原始任务与契约落盘为 `brief.md`。独立审计按契约逐项找证据，最后一行只给 `[PASS]` / `[REVISE]` / `[PAUSE]`。 |
| `context-compression` | 维护锚定交接摘要 `handoff.md`。只把「上次压缩之后新完成」的产出增量并入已有分节，不重新生成整个摘要，也不丢旧账。待压缩字符达到 **12,000** 或抵达闸门/结束边界时触发压缩；原始产出不删不改，摘要只保留有界的条目和文件引用。 |
| `filesystem-context` | 每次运行的完整 worker 原文写入 `workers/rNN-SSS-节点id.md`，时间线写 `timeline.jsonl`；`artifacts.json` 只记录本机工具编辑卡中的真实改动路径。提示里只给摘要和引用，需要细节时由 agent 用 `lh_read` 按需读取。另有 `lh_context` 工具直接读当前交接摘要。 |
| `memory-systems` | `memory.jsonl` 保存跨任务、跨重启的长期记录。每条含 `validFrom`、`validUntil`、`supersededBy`，同范围同 key 的新值让旧值失效但不删除历史。按当前任务/项目范围过滤，用轻量关键词检索而非把所有记忆塞进上下文。验收通过后写入已核实结果并关闭旧阻断；暂停或达到轮次上限时写入阻断记忆。 |

## 3. 验收条件、停顿条件与交接契约

- **验收**：只有验收闸门输出 `[PASS]`，摘要里的「待审计进展」才会晋升为「已核实进展」，并写一条 `verified` 账本记录。worker 自报的「已核实」不是已验收。`[REVISE]` 会清空未通过的待审计项，把阻断原因写入风险与下一步，下一轮只回修这些阻断项。通过时，此前待审计的候选风险会归档到「已核销的候选风险」，不再占据「风险与未决」。
- **停顿**：审计者最后一行写 `[PAUSE] 具体缺口`（或 `[WAIT]`）时，流程以 `目标等待` 停住并记录原因，不再回修也不进入收尾。只有缺用户独有材料、授权或确定外部故障才允许这样停顿。达到 `max_rounds` 以 `需修改` 停，达到 `max_steps` 以 `已停止` 停；这些都不是「完成」。
- **交接**：执行 worker 必须在正文末尾返回：

  ```text
  【交接回执】
  状态：完成 / 部分完成 / 暂停
  产物：具体文件或结果位置
  已核实：有工具输出支撑的自检结果
  风险与未决：缺口、反例、未验证假设
  下一步：下一项最小可验收工作
  验收自检：逐条对应的验收检查与证据
  ```

  运行时按行解析。缺失或不合格式的回执只保留原文引用，不把其中的自报声明算成已核实。审计节点的最后一行 `[PASS]` / `[REVISE]` / `[PAUSE]` 决定路由。

## 4. 每个 worker 实际拿到的上下文

长程模式不把整段历史直接拼进下一轮提示。每次调用由 `longterm.Run.context_pack` 重建一个有硬上限（**22,000 字符**）的上下文包：

1. 当前运行、轮次、节点和预算说明；
2. 原始任务（契约写好前保留更多；写好契约后原始任务与 `brief.md` 各占短预算）；
3. `brief.md` 验收契约；
4. `handoff.md` 锚定摘要（已核实 / 待审计 / 风险 / 决定 / 下一步 / 审计记录 / 产物索引 / 压缩记录）；
5. 本轮阻断性反馈或上游输出（裁剪）；
6. 与当前节点最相关的至多 5 条当前有效长期记忆；
7. 原始产出与改动文件的路径清单，以及 `lh_context`、`lh_memory_search`、`lh_memory_write` 的按需用法。

模板里的 `{{previous}}` / `{{feedback}}` 在长程模式下也被裁剪，不能用占位符绕过预算。即使连续几十轮、每轮产出几万字符，提示里的运行时上下文仍守住上限，完整证据留在档案目录。

普通节点最多 8 次工具调用，长程节点最多 24 次。长程执行与复核步骤的请求正文合计最多 22,000 字符，包含角色、计划、最新插话、必要反馈和工具结果。接单步骤单独读取完整原文，最多 40,000 字。模型适配器附加的语言提示、服务端系统说明与计费 token 不计入这个字符预算。工具日志不逐轮无限累加。

## 5. 本地档案布局

所有路径以 `%LOCALAPPDATA%\DualDeskData\long_tasks\` 为根：

```text
long_tasks/
  memory.jsonl                        # 跨任务长期记忆（失效记录保留）
  runs/<task-id>/<run-id>/
    run.json                          # 状态、计数、阈值、文件改动索引
    summary.json                      # 分节条目、压缩周期、已折入的 timeline seq
    brief.md                          # 任务契约（立项节点输出；初始为原始任务）
    handoff.md                        # 渲染后的锚定交接摘要
    timeline.jsonl                    # 每次产出的 seq、字符数、文件引用、解析后的回执
    ledger.jsonl                      # 验收闸门账本：verified / rejected / paused
    artifacts.json                    # 本机工具编辑卡记录的改动文件
    workers/rNN-SSS-<node>.md         # 完整原始产出（不参与压缩）
```

阈值触发（`threshold`）、闸门边界（`gate`）和结束（`finish`）都会写入一次压缩周期记录。每次压缩重置 `pendingChars` 但保留之前周期积累的摘要条目；分节保留最新有限条目（每节最多 8 条、待审计 12 条），更早的内容仍可从 `timeline.jsonl` 与 `workers/` 追溯。档案默认不自动删除；需要清理时按运行目录人工处理。

## 6. 长期记忆与工具

长程工作流中的成员可按需调用下列工具。

| 工具 | 作用 |
| --- | --- |
| lh_read | 按文件名和偏移量读取本轮已归档的成员原文。 |
| lh_context | 读取当前长程运行的 `handoff.md` 与最近 12 条验收账本；不重载全部原文。 |
| `lh_memory_search` | 搜索当前项目/任务内仍有效的长期记忆，默认 5 条。 |
| `lh_memory_write` | 保存 `fact` / `decision` / `preference` / `pitfall` / `lesson`，支持 `key` 取代旧值与 `scope=auto|project|task`；上限 1600 字。 |

记忆范围：有项目时 `auto` 写到 `project:<路径哈希>`；没有项目写到当前任务。另一个任务只有共享同一项目时才能检索到项目记忆；任务内记忆只对本任务可见。完成时写 `result` 并写一条 `status` 表示旧阻断已解决；暂停或未通过验收时写 `blocker`。

新增本机 API：`longHorizonInfo`（读取某次长程档案供界面展示）、`longHorizonOpen`（打开该档案目录）；都先校验运行属于当前任务，不接受任意路径。

## 7. 内置技能包

`bundled_skills/context-engineering/` 固定了用户指定的四份技能，来源为 [`muratcankoylan/Agent-Skills-for-Context-Engineering`](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering) 的 `main` 提交 `9f062cad10b9d2d46c0aa4206b025be6bb5a85b1`（MIT，见包内 `LICENSE` 与 `SOURCE.json`）：

- `long-horizon-prompting`（含 5 份 references，包括 task-brief-template）；
- `context-compression`（含 evaluation-framework 与脚本/测试）；
- `memory-systems`（含 implementation 与实际 memory_store 脚本）；
- `filesystem-context`（含 implementation-patterns 与 filesystem_context 脚本）。

`resources.scan()` 每次刷新前调用 `install_bundled_skills()`：按 `SKILL.md` 内容哈希复制到 `DualDeskData/library/<hash>/`，保留 `references/` 与 `scripts/` 在 `SKILL.md` 旁，幂等且不覆盖已有的其他技能。只读取说明文本，不会自动运行技能包里的脚本。已装过 `long-horizon-prompting` 的安装目录会原地补齐 references。

技能库的中文检索补充了「长期任务、长程、任务契约、验收条件、停顿条件、交接契约、上下文膨胀、状态丢失、压缩、记忆、文件系统、工具输出」等同义词，使这四份英文说明能被中文任务自动匹配；自动技能仍受原有的前 3 个和 15,000 字符上限约束。

## 8. 验证范围

版本回归覆盖交接、压缩、验收、暂停、回修、额度接管、项目隔离和插话。界面演示和此次模型交接测试使用模拟响应。此前实机验证仅覆盖 DeepSeek 接管的只读通过路径。真实 GPT、第三方 API、在线写入与返工仍需按实际账号环境核验。

![隔离演示会话的长程档案](docs/long-horizon-archive.png)
