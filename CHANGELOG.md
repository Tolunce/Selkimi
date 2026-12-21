# Selkimi 更新日志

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

1. 在 Windows 10 或 11 上安装 Python 3.12 和 Microsoft Edge。下载并解压 **selkimi-1.4.zip**。升级时建议退出旧版本，解压到新目录，保留自行修改的 `adaptive_dispatch.json`。
2. 在解压后的源码目录执行 `python -m pip install -r requirements.txt`。需要本机 OCR 时再执行 `python -m pip install -r requirements-ocr.txt`。
3. 执行 `pythonw main.pyw`，打开「科研工作站 → 运行本地示例」。默认模型协作需要已登录的 Codex 和 DeepSeek Harness。已有用户的群聊、备份及本机配置保存在 `%LOCALAPPDATA%\DualDeskData`。

[科研工作站指南](https://github.com/Tolunce/Selkimi/blob/v1.4/RESEARCH.md) · [智能分工与工作流](https://github.com/Tolunce/Selkimi/blob/v1.4/WORKFLOWS.md) · [与 v1.3 的完整差异](https://github.com/Tolunce/Selkimi/compare/v1.3...v1.4)

历史版本见 [v1.3](https://github.com/Tolunce/Selkimi/releases/tag/v1.3) 和 [v1.2](https://github.com/Tolunce/Selkimi/releases/tag/v1.2)。
