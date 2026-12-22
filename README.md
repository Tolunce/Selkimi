# Seow

[版本更新内容](CHANGELOG.md) · [科研工作站指南](RESEARCH.md) · [手机端指南](MOBILE.md)

Seow 是 Windows 上的多智能体协作工作台。每个群有自己的项目、工作流、共享技能和对话记录。默认由 GPT 接单、DeepSeek 执行、GPT 复核，也可以把 Gemini、Qwen 或 OpenAI 兼容 API 加入流程。

![Seow 新群聊](docs/seow.png)

![使用示例，模拟成员完成月度观测记录核对](docs/long-horizon-home.png)

## 运行

1. 在 Windows 10 或 11 上安装 Python 3.12 和 Microsoft Edge。
2. 解压发布包，在源码目录运行 `python -m pip install -r requirements.txt`。
3. 默认成员需要本机已安装并登录的 Codex 和 DeepSeek Harness。使用外部服务时，先在「模型服务」中填写配置。仅运行科研工作站本地示例无需登录模型服务。本机 OCR 需额外运行 `python -m pip install -r requirements-ocr.txt`。
4. 运行 `pythonw main.pyw`，或使用 `python main.pyw` 查看启动错误。桌面快捷方式可指向 pythonw.exe，参数为 `-X utf8 "完整路径\main.pyw"`，图标选同目录的 `icon.ico`。

## 使用

- 点击「科研工作站」进入带有科研工具与预设分工的多智能体群聊。可切换 Quick、Solo、Delegate、Cluster，默认使用 Delegate。通过「科研分工」调整各阶段成员，通过「任务控制台」跟进并行任务与定时任务。在「科研设置」中可选项目文件夹，按需加入 PDF、检索词与数据表。点「运行本地示例」可在不调用模型的情况下，用模拟数据核对结果表、图和 Word 报告。模型协作可选分阶段、全程、只读核验或仅技能说明四种工具链；默认按阶段开放文件读取、PDF 原页、公开文献检索、数据剖析、Python/PowerShell 和 `work/` 写入，每次调用带回执并归档。内置 12 份与真实工具契约对齐的 Seow 原创科研技能，另有 4 份外部 MIT 技能。详见 [科研工作站](RESEARCH.md)。

- **Seow 手机端**已接入现有 AI-HUB 手机端，适用于整个 Seow，不是只面向科研。无需再配 VPN 或购买中继，扩展页安装一次「Seow 手机端」后即可查看所有科研、普通协作、Agent Teams、长程任务、本地处理及其他工作流的进度、工具调用、步骤与最近对话；可发消息、运行中插话、停止，并可选电脑上已安装的工作流新建任务。它是手机上的窄控制台，模型、代码、文件和工具只在开机运行的电脑上执行；离线时不排队。详见 [手机端指南](MOBILE.md)。

- 新建群聊后直接发送任务。接单成员先读完整要求，给出目标、分工和验收条件。打开「群详情」可查看负责人和进度；任务分工默认折叠，点标题展开，再点一次收起。按 Ctrl + K 搜索群聊，Ctrl + I 新建群聊。
- 群页顶部「额度」默认折叠，点开可查看 GPT 的 5 小时/每周剩余额度、DeepSeek Harness 余额与今日已用，以及外部 API 模型的接入状态。可点小窗里的「刷新」重新读取；Gemini、Qwen、OpenAI 兼容接口不提供统一的剩余额度查询，只显示已配置的模型数量，余额以服务商控制台为准。
- 左下「外观」可调整界面和成员形象。默认仍是 **全新 Seow**（暖白纸张、松绿强调色、手绘海岸插画、衬线标题与重做的线性图标/排版、字母头像，内部默认 `modern`）。切换到 **龙妈与肥鱼 · 暖白松绿** 保留同一套暖白、松绿、手绘海岸、衬线标题与重做后的图标/布局，只把 GPT/DeepSeek 的名字和头像换成 `mascots/` 里完整双擎角色素材包的龙妈/肥鱼；素材含 18 张 320×320 单角色与 5 张 560×320 双角色静态/动态形象。可以为 GPT、DeepSeek、Gemini、Qwen、OpenAI 兼容角色选择开源 DiceBear 头像（本机生成）或上传图片；图片会裁剪为 144×144 并仅保存在 `DualDeskData/avatars/`。设置本机保存为 `appearance.json`，不会提交到仓库，也不影响其他安装的默认外观。
- 做本地项目时，先选择具体项目目录。默认只读。打开修改权限后，执行成员暂存文本差异，另一模型复核通过后才写入并备份。旧群首次使用项目需要重新绑定，选回原目录可以恢复原群历史。
- 成员工作时仍可输入。按 Enter 或点击发送箭头更新当前步骤，Shift + Enter 换行。需要结束整轮时点击「停止」。已发往外部服务的请求仍可能产生费用。
- 「工作流」可调整节点、顺序、模型、职责、验收分支与最大轮数。选「保存并用于本群」固定当前版本；编辑器右上角「设为默认」可设置默认工作流（列表标记「默认」），之后新建的群聊自动使用它，已有群聊不变。参见 [工作流](WORKFLOWS.md) 和 [长程任务](LONG_HORIZON.md)。
- 「技能库」支持检索和导入 ZIP。默认全群都能查询技能。勾选的技能优先提供，关闭全库共享后只开放勾选项。科研工作站的工具链与群聊的通用本地工具箱是两套入口：前者按阶段限权、写入本轮工作区并保留 `toolchain.md/json`，后者用于普通群任务。详见 [群工具与技能](TOOLBOX.md)。
- 群消息直接显示正文。点击「运行记录」查看工具调用与日志，文件改动和错误也会出现在对话中。悬停消息或用键盘聚焦可复制原文。旧工具请求没有回执时只标记请求。

## 数据和边界

任务、长期记忆、备份与配置位于本机 `%LOCALAPPDATA%\DualDeskData`。API 密钥保存在本机 providers.json，未加密。请保护这个目录。外观设置与上传头像保存在本机 `appearance.json` 和 `avatars/`；头像引擎为开源 DiceBear 的本机打包，许可与来源见 [AVATAR_ENGINE.md](AVATAR_ENGINE.md)。模型会收到分配给它的任务、群内相关历史、选取的技能及工具返回的资料。科研工具链的 Python/PowerShell 以当前 Windows 账户权限在本轮 `work/` 目录执行，并非操作系统沙箱；只用可信输入并优先选「分阶段工具链」或「只读核验」。使用外部 API 前需确认可以向该服务提供这些内容。

项目限制由群工具实施。群成员没有本机任意命令、SSH 或虚拟机操作入口。仓库保留旧版本兼容模块和回归测试，独立运行旧版工具脚本不受群聊权限保护。请勿将旧工具服务对外开放。

## 验证与许可

在项目目录运行 `python -m unittest discover -s tests -p "test_*.py"`。部分配置检查依赖本机 DeepSeek Harness 和技能目录。模型回归使用模拟响应，图示来自隔离的演示会话。

本项目采用 [MIT 许可证](LICENSE)。内置技能的来源和许可见 [上下文技能清单](bundled_skills/context-engineering/SOURCE.json)、[第三方许可](bundled_skills/context-engineering/LICENSE)、[外部科研技能清单](bundled_skills/research/SOURCE.json) 和 [Seow 原创科研技能清单](bundled_skills/research/SEOW_SOURCE.json)。科研技能各自的 LICENSE 与说明文件放在同一目录。router 目录保留原组件声明。

## 外部模型接入说明

本版本为 **No Claude**：支持 Gemini、Qwen 和 OpenAI 兼容接口，不提供 Claude / Anthropic 的模型接口、凭据入口、角色白名单或头像选项。旧的 `providers.json` 中相关项目不会被读取或显示，在保存其他配置时会被清理；各类兼容渠道里的 Claude/Anthropic 模型名或 Base URL 也会被拒绝。第三方技能、论文和开源组件文档中的相关字样只是历史出处或方法文献名称，不是模型接口或权限。
