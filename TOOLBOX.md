# Seow 1.4 · 群工具与技能

群成员通过工作流申请具体操作。接单阶段只处理文本，执行和复核阶段按角色分配权限。用户发来的命令示例不会被界面直接执行。

| 操作 | 范围 |
| --- | --- |
| fs_list、fs_search、fs_read | 限群项目内允许的文本文件。拒绝越界路径、链接、嵌套 Git 项目和敏感文件。 |
| fs_edit、fs_create | 仅限开启修改的项目和可写执行节点。先生成差异，复核通过后统一写入。最多 12 个文件，复核差异过大请分批处理。 |
| skill_search、skill_load | 查询群技能和分页读取说明。自动匹配按本地索引排序。 |
| lh_context、lh_read | 读取本轮的交接与归档文本。 |
| lh_memory_search、lh_memory_write | 长程任务查询有效记忆，执行成员可保存经验与决定。 |

普通节点最多请求 8 次工具，长程节点最多 24 次。重复请求或连续两次失败时暂停工具，保留回执，要求成员交付能完成的部分。被拦截的调用不会被视为成功。

## 项目和技能

通过系统选择器绑定单个项目。程序不自动搜索其他群或同级项目。切换目录时保留旧消息供查看，并从新的上下文开始。文件夹名称与用户使用的项目简称不一致时，可能需要核对绑定或明确目录名。

群内使用同一套技能。技能库支持查看原文、刷新索引和导入带 SKILL.md 的 ZIP。内置四份上下文工程技能，保留来源、许可证和参考文件。技能文本中的疑似凭据示例会在传给模型前处理。不会自动执行技能目录下的脚本。

旧工具模块仅用于已有脚本及其兼容性测试。群聊使用 coordination.py 和 group_tools.py 的受限接口，不提供终端命令、桌面控制、SSH 或任意文件系统入口。

## 科研工作站工具链

科研工作站是单独的受控入口：`research/toolkit.py` 定义 `research_inventory`、`research_read`、`research_write`、`data_profile`、`pdf_read`、`scholar_search`、`run_python`、`run_powershell`、`skill_search`、`skill_load` 等工具，`coordination.Team` 只在科研轮次按「模式 × 阶段」把白名单请求交给它。默认分阶段模式下，立项只能只读核对；文献可检索并登记 `[R#]` 与写工作区；设计/分析可运行代码；写作可读真实结果并写 `work/`；复核可剖析与复算。工具输出回到模型下一轮，而不是只写一条日志。每次调用及回执同时进入运行记录与 `toolchain.md/json`，最后并入 `manifest.json`。

模型写入通过 `work/` 工作副本，原始项目不是写入目标；`research_write` 拒绝越界路径和非文本直接写入。`run_python`/`run_powershell` 以当前 Windows 用户权限运行（cwd=`work/`），属于本机可执行工具而非 OS 安全沙箱，选择「只读核验」可关闭它们。科研工具链不暴露 `fs_write`、`run_tool`、`rea_inspect` 等通用群工具箱写接口。详见 [科研工作站指南](RESEARCH.md)。
