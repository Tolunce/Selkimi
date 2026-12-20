# Selkimi 1.3

Selkimi 是 Windows 上的多智能体协作工作台。每个群有自己的项目、工作流、共享技能和对话记录。默认由 GPT 接单、DeepSeek 执行、GPT 复核，也可以把外部 API 模型加入流程。

![Selkimi 新群聊](docs/selkimi.png)

![使用示例，模拟成员完成月度观测记录核对](docs/long-horizon-home.png)

## 运行

1. 在 Windows 10 或 11 上安装 Python 3.12 和 Microsoft Edge。
2. 解压发布包，在源码目录运行 `python -m pip install -r requirements.txt`。
3. 默认成员需要本机已安装并登录的 Codex 和 DeepSeek Harness。使用外部服务时，先在「模型服务」中填写配置。
4. 运行 `pythonw main.pyw`，或使用 `python main.pyw` 查看启动错误。桌面快捷方式可指向 pythonw.exe，参数为 `-X utf8 "完整路径\main.pyw"`，图标选同目录的 `icon.ico`。

## 使用

- 新建群聊后直接发送任务。接单成员先读完整要求，给出目标、分工和验收条件。打开「群详情」可查看负责人和进度。按 Ctrl + K 搜索群聊，Ctrl + I 新建群聊。
- 做本地项目时，先选择具体项目目录。默认只读。打开修改权限后，执行成员暂存文本差异，另一模型复核通过后才写入并备份。旧群首次使用项目需要重新绑定，选回原目录可以恢复原群历史。
- 成员工作时仍可输入。按 Enter 或点击发送箭头更新当前步骤，Shift + Enter 换行。需要结束整轮时点击「停止」。已发往外部服务的请求仍可能产生费用。
- 「工作流」可调整节点、顺序、模型、职责、验收分支与最大轮数。选「保存并用于本群」固定当前版本。参见 [工作流](WORKFLOWS.md) 和 [长程任务](LONG_HORIZON.md)。
- 「技能库」支持检索和导入 ZIP。默认全群都能查询技能。勾选的技能优先提供，关闭全库共享后只开放勾选项。详见 [群工具与技能](TOOLBOX.md)。
- 群消息直接显示正文。点击「运行记录」查看工具调用与日志，文件改动和错误也会出现在对话中。悬停消息或用键盘聚焦可复制原文。旧工具请求没有回执时只标记请求。

## 数据和边界

任务、长期记忆、备份与配置位于本机 `%LOCALAPPDATA%\DualDeskData`。API 密钥保存在本机 providers.json，未加密。请保护这个目录。模型会收到分配给它的任务、群内相关历史、选取的技能及工具返回的资料。使用外部 API 前需确认可以向该服务提供这些内容。

项目限制由群工具实施。群成员没有本机任意命令、SSH 或虚拟机操作入口。仓库保留旧版本兼容模块和回归测试，独立运行旧版工具脚本不受群聊权限保护。请勿将旧工具服务对外开放。

## 验证与许可

在项目目录运行 `python -m unittest discover -s tests -p "test_*.py"`。部分配置检查依赖本机 DeepSeek Harness 和技能目录。模型回归使用模拟响应，图示来自隔离的演示会话。

本项目采用 [MIT 许可证](LICENSE)。内置技能的来源和许可见 [来源清单](bundled_skills/context-engineering/SOURCE.json) 和 [第三方许可](bundled_skills/context-engineering/LICENSE)。router 目录保留原组件声明。
