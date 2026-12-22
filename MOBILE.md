# Seow 手机端：整个 Seow 的随身控制台

手机端入口接入现有 AI-HUB（`dsh-mobile-plugin`）配对链路，不需要再买 VPS、装 VPN 或重新注册账号。适用范围是**整个 Seow**：科研工作站、普通协作群、双人接力、分工与复核、Agent Teams 团队流水线、长程任务、本地处理、外部模型对话以及你自己保存的工作流，都出现在同一个手机任务列表里。

电脑是唯一执行端；AI-HUB 只负责把已配对的手机连到这台电脑，再把扩展页的窄请求送到本机。电脑关机、睡眠或 Seow 未运行时手机不可用。

## 手机上怎么打开

1. **电脑保持开机、联网，并让 Seow 保持运行。** 当前用户已安装 `启动` 文件夹快捷方式 `Seow Mobile.lnk`，登录 Windows 后会在后台恢复 Seow；运行原来的 Seow 快捷方式会复用已运行实例。关闭 Seow 窗口不会停止后台桥接；关机、睡眠或结束 `pythonw` 进程后手机显示离线。
2. 打开手机上的 **AI-HUB**，确认它当前连着这台电脑（实例名 `QWEA`）。进入 **扩展** 页下拉刷新。
3. 在可安装清单里找到 **Seow 手机端**（v1.1.0），点一次安装。安装后可直接从 **右栏的 Seow** 入口打开，也可以从扩展页打开。若之前装过预览版，右栏同名会更新为本地链接的新版本；如仍显示旧版，点重新安装或关闭重开 AI-HUB。
4. 页面每 2.5 秒读取一次电脑上的真实任务。**最近任务横滑选择**，所有工作流一视同仁：
   - 科研工作站：显示 9 阶段进度、阶段名、轮次、工具调用/失败、登记文献；
   - 普通协作群 / Agent Teams / 双人回环 / 其他工作流：显示工作流名、状态、轮次、工具调用/失败、消息数、执行步骤与最近动态；
   - 长程任务：额外显示长程状态、轮次、产出数、交接台账数、上下文压缩次数；
   - 本地处理：正常显示状态与阶段；没有模型输出也会展示本地结果摘要与文件记录。
5. 底部输入后可发送。**任务运行中**按钮是「插话」，消息在下一步送到模型；**任务空闲**按钮是「发送」，像在电脑上发消息一样开启新一轮，可能消耗模型额度。运行中的任务可点两次「停止任务」确认。
6. 点 **＋ 新任务** 可选择电脑上已安装的任意工作流（默认工作流、Agent Teams、双人回环、长程任务、科研工作站及自定义工作流），填内容后发送到电脑新建会话。新会话使用默认上下文；手机不能另选项目文件夹，给已有项目下指令请选原会话。
7. 页面显示回执编号。发送时网络刚断，重连后再点发送会复用同一回执编号，电脑不会重复建群、重复发消息或重复执行指令。

若手机扩展页没有马上出现：确认 AI-HUB 在线连着这台电脑，再下拉刷新；仍没有就完全关闭并重开 AI-HUB。电脑上的 DSH 插件安装结果为 `applied`，其行状态为 `enabled` / `active`。

## 它怎么连起来

```text
手机 AI-HUB（已配对、已安装 Seow 手机端扩展）
        │ 现有设备链路：AI-HUB 扩展页 host.data（沿用原配对凭据）
        ▼
电脑 DSH：dsh-seow-mobile-plugin v0.2
        │ 只开放：
        │ GET  /api/seow-mobile/v1/{health,meta,overview,tasks/<id>,commands}
        │ POST /api/seow-mobile/v1/tasks/<id>/command （message / stop）
        │ POST /api/seow-mobile/v1/tasks（选择工作流新建）
        ▼ 仅 127.0.0.1，随机端口 + 每进程 Bearer
Seow mobile_bridge.py v1.1（由 main.pyw 随进程启动）
        ├─ 只读全应用快照：tasks/messages/steps/events/researchRuns/longHorizon/workflows
        ├─ message → J.group_send（运行中用 steer 插话）/ stop → J.group_stop
        └─ new_task → 桌面同款 new → useWorkflow（可选）→ send；失败清理新会话
        ▼
Seow 原生任务线程、模型、各类工具链与本地文件
```

- 原桌面 API 的 token、模型密钥和任意接口都不会发给手机。DSH 插件从本机 `DualDeskData/mobile-bridge.json` 读取回环 token，只在电脑进程内使用。
- 指令需要手机配对具有 `files.write` 权限；只读配对仍可查看，但提交会被拒绝并显示原因。这是 AI-HUB 扩展取数通道对非 GET 的既有要求。
- 无独立云端任务、无离线命令队列、无远程唤醒。电脑离线时页面隐藏任务与输入、显示离线；连接恢复要重新操作，不自动补发。
- 手机仅能查看紧凑快照，不能浏览任意文件、改模型设置、改系统设置、删除任务或执行任意 API。编辑文件、项目绑定、工作流编辑和技能管理仍在电脑上完成。
- 新任务只选择工作流和文字，不能选择项目目录/附件/模型等全部桌面表单选项；已有项目任务保留原项目与配置。发送新任务失败时，刚创建的会话会被移除并返回错误。
- 手机在后台时扩展页会被系统暂停轮询，回到前台自动刷新。Android/iPad 是否独立窗口由 AI-HUB 决定；iPhone 按普通屏栈页使用即可。

## 文件

- `mobile_bridge.py`：Seow 内的通用回环手机网关。全量任务快照（兼容所有任务字段）、工作流元数据、幂等账本、`message`/`stop`/`new_task` 回执；桥接启用时 `main.pyw` 不因空闲自动退出。
- `mobile/dsh-seow-mobile-plugin/`：已安装到当前 DSH desktop profile 的本地插件：
  - `index.js`、`cordis.patch.yml`、`package.json`：注册白名单代理并声明扩展、数据服务。
  - `extensions/seow/`：自包含手机页面 `index.html`、`app.js`、`style.css`、`icon.png`、`manifest.json`。右栏入口名「Seow」，多台电脑时先选设备。
  - `locale/zh.json`、`locale/en.json`、`README.md`：插件管理器中显示为 **Seow 手机工作台**。
- `mobile/install_windows_startup.ps1`：创建当前用户启动快捷方式；不需要时删除 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Seow Mobile.lnk`。
- `tests/test_mobile_bridge.py`、`mobile/dsh-seow-mobile-plugin/test/plugin.test.mjs`：Python 网关和 Node 主机代理测试。

## 验证与已知边界

- 当前工作区 Python 全量 **182 项**通过，其中手机桥接 5 项：鉴权、紧凑快照、通用工作流元数据、新建任务、幂等、失败清理、运行中插话/空闲发送/停止和离线；科研工具链另覆盖名称式 `skill_load`、空数值参数、Cluster 文献成员思考深度、联网文献检索、混合工具调用格式、并行阶段上下文隔离、环境变量白名单、成员预算收尾与外部模型通道隔离回归。
- DSH 主机代理 **2 项 Node 测试**通过：白名单（含 `/v1/meta` 与 `POST /v1/tasks`）、Bearer 不下发、离线返回、插件注册释放。
- 手机页面用无头 Edge 在 390×844 实际渲染并检查：
  - 真实在线科研任务快照（本地示例，已归档阶段）；
  - 演示用运行中快照（阶段 6/9、工具统计、插话与两步停止）；
  - 真实普通任务「修改与调试_1」（Agent Teams，50 条消息，需修改状态）；
  - 真实长程任务（已完成，台账/压缩/产出统计）；
  - 离线状态、宿主服务错误状态、深色主题；
  - ＋新任务面板：列出本机已安装 4 个工作流，校验必填，提交后切换至新任务。
- 真机安装由用户在 AI-HUB 上点一次「安装」；自动化不能替代实体手机上的实际网络往返。当前仅接入 AI-HUB 扩展页，不是独立 App Store 应用；不自带公网 Relay 或二维码配对，沿用你已配对的 AI-HUB 设备链路。

预览图与可重放的无头渲染测试在 `../seow-research-upgrade/mobile-preview/`；其中文件名带 `previewTask` 的运行中界面使用演示进度数据，`seow-mobile-general.png`、`seow-mobile-long-horizon.png`、`seow-mobile-live-demo.png` 来自当前在线 Seow 的真实任务快照。
