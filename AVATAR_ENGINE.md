# 开源头像引擎

Seow 的可选头像由 [DiceBear](https://www.dicebear.com/) 在本机生成，运行时不需要联网，也不会把关键词或图片发到外部。默认主题仍使用原来的字母头像；只有用户在「外观 → 成员形象」里选择 DiceBear 风格或上传图片时才使用本引擎。

## 本机打包

- `avatar-engine.entry.js` 是可读的入口源码，导出 `render(style, {seed, background})`。
- `avatar-engine.js` 是用 esbuild 打包到浏览器全局 `SeowAvatarEngine` 的本地产物（约 0.5 MB），由 `index.html` 在 `app.js` 之前加载。
- 使用 `@dicebear/core 9.4.3` 及以下固定版本的风格包，均为本机生成 SVG：

| 风格 ID | 界面名称 | 包 | 代码许可 | 设计许可 / 署名 |
| --- | --- | --- | --- | --- |
| `initials` | 字母徽章 | `@dicebear/initials 9.4.3` | MIT | DiceBear（见包内 LICENSE / meta） |
| `lorelei` | 手绘人物 | `@dicebear/lorelei 9.4.3` | MIT | CC0 1.0，Lisa Wischofsky |
| `adventurer` | 冒险者 | `@dicebear/adventurer 9.4.3` | MIT | CC BY 4.0，Lisa Wischofsky，[原设计](https://www.figma.com/community/file/1184595184137881796) |
| `funEmoji` | 趣表情 | `@dicebear/fun-emoji 9.4.3` | MIT | CC BY 4.0，Davis Uche，[原设计](https://www.figma.com/community/file/968125295144990435) |
| `thumbs` | 拇指 | `@dicebear/thumbs 9.4.3` | MIT | CC0 1.0，DiceBear |
| `shapes` | 几何 | `@dicebear/shapes 9.4.3` | MIT | CC0 1.0，DiceBear |

完整许可文本随项目保存在 `licenses/dicebear/`。`avatar-engine.js` 是上述包的本地打包产物；重新构建时安装 `avatar-engine.entry.js` 中 imports 对应的包，并用 esbuild 以 `--bundle --format=iife --global-name=SeowAvatarEngine` 输出到 `avatar-engine.js`。

## 本机数据

- 外观设置：`%LOCALAPPDATA%\DualDeskData\appearance.json`。缺省或损坏时为 `{"theme":"modern","avatars":{}}`，因此默认永远是字母头像的新版界面。
- 上传图片：客户端先居中裁剪并缩放到 144×144，服务端校验 PNG/JPEG/WebP 签名与大小（≤160 KB）后写入 `DualDeskData\avatars\`。替换同一成员的头像会清理该成员的旧文件；可用 `GET /avatars/<file>` 读取。上传路径不接受任意文件名或目录穿越。
- 「龙妈与肥鱼 · 暖白松绿」主题只替换角色名字、头像和忙碌指示；底层仍是同一套暖白纸张、松绿强调色、手绘海岸插画、衬线标题与重做后的线性图标/排版。龙妈/肥鱼素材来自用户提供的「双擎工作站角色素材包 V1」，完整素材（18 张 320×320 单角色 PNG/GIF、5 张 560×320 双角色 PNG/GIF、manifest、预览页）位于 `mascots/`；它不通过 DiceBear 生成，也不会修改默认主题。

## 设置入口

左侧栏左下角的「外观」打开「形象与界面」：

- 界面主题：**全新 Seow · 默认** 或 **龙妈与肥鱼 · 暖白松绿**。
- 成员形象：GPT、DeepSeek、Gemini、Qwen、OpenAI 兼容五个角色可分别跟随主题、选择上述六种 DiceBear 风格/关键词/底色，或上传自己的图片。Seow 0.9 不提供 Claude / Anthropic 头像或模型接口。
- 修改只在点击「保存并应用」后写入本机配置；取消/关闭不保存。
