# Aurora Downloader

Apple TV 风格的多站点媒体下载器（Python + PySide6/QML 桌面应用）。

支持 **Pixiv / FanBox / FurAffinity / Patreon / Pawchive** 的图片、多图作品与压缩包下载，
以及 **YouTube** 视频 / 播放列表下载；具备 Cookie 鉴权、批量队列、并发控制、失败重试、
断点续传、代理、按「站点 / 作者 / 作品」自动分类命名、进度 / 速度 / 剩余时间展示与运行日志。

---

## 一、技术选型与架构

### 1.1 技术选型

| 层 | 选型 | 理由 |
| --- | --- | --- |
| 语言 | Python 3.10+（推荐 3.12/3.13） | 生态成熟，yt-dlp / gallery-dl 等下载生态均基于 Python |
| GUI | **PySide6（Qt 6 QML）** | QML 声明式 UI 天然适合卡片、动画、焦点导航；`MultiEffect` 可实现毛玻璃、圆角遮罩、聚焦放大等 Apple TV 关键效果；同一套 Python 代码直接调用引擎层 |
| HTTP | httpx[socks] | 同步 API 简洁，原生支持 HTTP/SOCKS 代理、Range 续传、流式分块 |
| HTML 解析 | BeautifulSoup4 | FurAffinity 等 HTML 页面解析稳定 |
| YouTube | **yt-dlp（Python API）** | 事实标准，画质/音轨格式选择、播放列表、进度回调一应俱全 |
| Patreon | **gallery-dl（库模式）** | Patreon 前端频繁变更且加密，自研维护成本高，直接复用其成熟实现 |

> 解析策略为**混合策略**：Pixiv / FanBox / FurAffinity / Pawchive 使用自研提取器（可控、可定制错误提示与限流）；
> Patreon 交给 gallery-dl；YouTube 交给 yt-dlp。

### 1.2 分层架构

```
┌─────────────────────────────────────────────────────────┐
│  qml/            界面层（Apple TV 风格）                  │
│  Main.qml        窗口框架 / 导航 / 页面切换 / 全局快捷键   │
│  pages/          队列页 / 添加页 / 设置页 / 日志页 / 详情浮层│
│  components/     TVButton / CoverImage / ProgressRing …  │
│  theme/          Tokens 设计令牌（色板/圆角/字号/动效曲线）│
├─────────────────────────────────────────────────────────┤
│  aurora/qtbridge.py   桥接层（QML 唯一入口）              │
│  TaskListModel / TaskFilterModel / LogModel / AppBridge  │
│  aurora/thumbs.py     缩略图异步缓存（带防盗链 Referer）   │
├─────────────────────────────────────────────────────────┤
│  aurora/engine/       引擎层                              │
│  scheduler.py    队列调度：并发门控 / 暂停 / 取消 / 重试    │
│  downloader.py   分块下载：.part 断点续传 / 指数退避 / 测速 │
├─────────────────────────────────────────────────────────┤
│  aurora/extractors/   解析层（六站点提取器 + URL 路由）    │
│  base.py 提供 HTTP 会话、Cookie 注入、UA/Referer、错误翻译 │
├─────────────────────────────────────────────────────────┤
│  aurora/ 基础设施      config / cookies / models /        │
│  organizer（分类命名）/ logbus（日志总线）                 │
└─────────────────────────────────────────────────────────┘
```

**线程模型**：`Scheduler` 的 `ThreadPoolExecutor(8)` 承担下载任务；解析预览走独立双线程池。
工作线程通过 Qt Signal 发射任务快照（自动 Queued 到主线程），模型与 UI 只在主线程修改。
`DownloadCancelled/DownloadPaused` 继承 `BaseException`，可穿透 yt-dlp / gallery-dl 的 `except Exception`。

---

## 二、项目目录结构

```
Download/
├─ main.py                  # 入口：装配模型/桥接 → 加载 QML
├─ run.bat                  # Windows 一键启动（自动建 venv 并装依赖）
├─ requirements.txt
├─ qml/
│  ├─ Main.qml              # 应用窗口、导航栏、页面切换、详情浮层、Toast
│  ├─ theme/  Tokens.qml, qmldir      # 单例：色板 / 圆角 / 字号 / 动效
│  ├─ components/           # CoverImage / GlassBackdrop / ProgressRing /
│  │                        # TagChip / Toast / TVButton
│  └─ pages/                # QueuePage / AddPage / SettingsPage /
│                           # LogPage / DetailOverlay
├─ aurora/
│  ├─ config.py             # 配置数据类 + %APPDATA%/AuroraDL/config.json
│  ├─ cookies.py            # Cookie 存取（Netscape / 简单 name=value）
│  ├─ models.py             # Site / TaskStatus / WorkItem / DownloadTask
│  ├─ organizer.py          # 目录与文件名模板、非法字符净化
│  ├─ logbus.py             # logging → 内存总线 → UI 日志页
│  ├─ thumbs.py             # 缩略图缓存（QObject + 线程池 + ready 信号）
│  ├─ qtbridge.py           # 桥接：模型 / 命令槽 / UI 信号
│  ├─ engine/
│  │  ├─ downloader.py      # 分块下载、Range 续传、重试、测速
│  │  └─ scheduler.py       # 队列、并发门控、暂停/取消/重试
│  └─ extractors/
│     ├─ base.py            # 提取器基类 + HTTP 帮助 + 403 文案翻译
│     ├─ registry.py        # URL → 提取器路由
│     ├─ pixiv.py / fanbox.py / furaffinity.py /
│     │  pawchive.py        # 自研提取器
│     ├─ patreon.py         # gallery-dl 适配
│     └─ youtube.py         # yt-dlp 适配
└─ tests/
   └─ smoke_extractors.py   # 引擎层真实站点冒烟脚本
```

数据目录（自动创建，不在项目内）：

```
%APPDATA%/AuroraDL/
├─ config.json              # 全部设置
├─ cookies/       {站点}.txt
├─ logs/          aurora.log（滚动，2MB × 3）
└─ cache/thumbs/  卡片封面缓存
```

---

## 三、安装与启动（Windows）

### 方式一：一键启动

双击 `run.bat`。首次运行会自动创建 `.venv` 并安装依赖，之后直接启动。

### 方式二：手动

```powershell
cd <项目目录>
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python main.py
```

可选依赖：

- **ffmpeg**（QML 演示 / 说明）— 仅在需要「ugoira 动图转 mp4」或 yt-dlp 合并最佳画质音轨时使用，
  请将 `ffmpeg.exe` 放入 PATH；
- 其余功能无需任何系统级组件。

启动验证（自动化冒烟，约 5 秒内依次加载全部页面后自动退出）：

```powershell
.\.venv\Scripts\python main.py --smoke
```

---

## 四、各站点解析实现与前置条件

### 4.1 支持范围速览

| 站点 | 单作品 | 作者/主页批量 | 压缩包 | 登录/Cookie 要求 |
| --- | --- | --- | --- | --- |
| Pixiv | ✅ 插画/漫画/动图(ugoira) | ✅ 画师全部作品 | — | 公开作品一般无需；R-18/关注可见 / 403 拦截时需要 |
| FanBox | ✅ 帖子（图片/文件） | ✅ 创作者全部帖子 | ✅ `.zip` 附件 | **会员内容必须登录 Cookie**（`FANBOXSESSID`） |
| FurAffinity | ✅ submission | ✅ gallery / scraps / favorites | ✅ 下载链接 | 公开作品无需；成人内容 / Cloudflare 拦截时需要 |
| Patreon | ✅ 单帖 | ✅ 创作者 / collection | ✅ 附件 | **会员内容必须登录 Cookie**（`session_id`） |
| Pawchive | ✅ 帖子（多文件） | ✅ 用户全部投稿 | ✅ 附件 | 不需要 |
| YouTube | ✅ 单视频 | ✅ 播放列表 | — | 一般无需；年龄限制/会员视频可提供 cookies 文件 |

支持的 URL 形态（路由规则摘录）：

| 站点 | 示例 |
| --- | --- |
| Pixiv | `pixiv.net/artworks/12345678`、`pixiv.net/users/12345`、`member_illust.php?illust_id=...` |
| FanBox | `www.fanbox.cc/@creator/posts/12345`、`creator.fanbox.cc/posts/12345`、`www.fanbox.cc/@creator`（创作者主页） |
| FurAffinity | `furaffinity.net/view/12345`、`furaffinity.net/gallery/<用户>`、`/scraps/<用户>`、`/favorites/<用户>` |
| Patreon | `patreon.com/<user>`、`patreon.com/<user>/posts/...-123`、`patreon.com/collection/<id>` |
| Pawchive | `pawchive.pw/<service>/user/<cid>`（用户主页）、`.../user/<cid>/post/<pid>`（单帖） |
| YouTube | `youtube.com/watch?v=...`、`youtu.be/...`、`youtube.com/playlist?list=...` |

### 4.2 各站点实现思路

**Pixiv**
1. 解析作品 ID / 画师 ID；
2. 走 `ajax` 接口：`/ajax/illust/{id}`（作品详情与多页图片）、`/ajax/illust/{id}/ugoira_meta`（动图帧与延迟）、
   `/ajax/user/{uid}/profile/all`（画师全部作品 ID）；
3. 直链重写为 `i.pximg.net` 原图并携带 `Referer: https://www.pixiv.net/`（防盗链）；
4. 多图作品解析为多文件；ugoira 默认下载帧 zip，可在设置中开启转 mp4（需 ffmpeg）。
5. 前置条件：公开作品免登录；遇到 Cloudflare 人机验证或会员可见内容时，需在设置页配置含 `cf_clearance` 的**完整浏览器 Cookie**。

**FanBox**
1. 支持 `@creator/posts/{id}` 与子域名两种单帖形态，以及创作者主页批量形态；
2. 单帖走公开 API `/ajax/post.info?postId=...`；批量走 `/ajax/creator/{creator}?page=N` 分页的 `listCreator` 接口；
3. 从 `body.post` / `body.files` 中提取图片与附件（`.zip`/`.psd`/`.mp3` 等）直链；
4. **限流应对**：API 调用全局串行且间隔 ≥1.5s，遇到 403 时按 8s / 16s 指数退避重试（最多 3 次）；
5. 前置条件：**会员内容必须配置登录 Cookie**（浏览器登录后导出 `FANBOXSESSID` 等）。

**FurAffinity**
1. 单作品页 `view/{id}` 解析标题、作者与文件直链；列表页 `gallery/scraps/favorites/{user}` 翻页；
2. 站内有严格速率限制，请求间隔默认 1.0s（设置页可调 `fa_request_interval`）；
3. 前置条件：成人内容与 Cloudflare 拦截需要配置浏览器 Cookie（含 `cf_clearance`）。

**Patreon**
1. 完全交给 **gallery-dl 库模式**：`DownloadJob` 直接生成任务，`job.hooks` 接入进度回调；
2. 前置条件：**会员内容必须配置登录 Cookie**（`session_id`）。

**Pawchive**
1. 站点为 SPA，帖子无需登录接口；
2. 用户主页解析全部帖子（含分页）、单帖解析多文件；
3. 文件直链拼接规则：`https://file.pawchive.pw/data` + 帖子内文件相对路径；
4. 无前置条件。

**YouTube**
1. 完全交给 **yt-dlp Python API**：`extract_flat` 快速解析播放列表条目，再逐条生成下载任务；
2. 画质/音轨可在设置页指定 yt-dlp 格式串（如 `bestvideo[height<=1080]+bestaudio/best`）或开启「仅音频」；
3. 进度、速度、剩余时间通过 `progress_hooks` 桥接到 UI；
4. 前置条件：一般无需；年龄限制 / 会员专属视频可放置 cookies 文件。

---

## 五、使用说明

### 5.1 添加下载（F2）

1. 粘贴作品 / 作者主页 / 播放列表链接到输入框，按 **Enter** 解析（也可点「解析预览」）；
2. 预览网格显示每个作品的封面、标题、作者、类型，**Enter / Space 勾选**，支持「全选」；
3. 点「加入队列」（或直接使用输入框右侧的「快速添加」跳过勾选）。

### 5.2 队列视图（F1）

- 卡片网格显示：封面、标题、作者、站点标识、状态（排队/解析/下载/暂停/完成/失败）、进度条与百分比、速度与剩余时间；
- 顶部标签可按**站点**（Pixiv / FanBox / …）与**状态**（进行中 / 已暂停 / 已完成 / 失败）筛选；
- 右上角显示全局统计：进行中任务与总速度、失败数量（可一键「全部重试」）、完成进度。

### 5.3 键盘操作（Apple TV 式焦点导航）

| 按键 | 行为 |
| --- | --- |
| 方向键 | 在卡片 / 控件间移动焦点；卡片获得焦点时高亮放大 |
| Enter | 打开任务详情浮层（添加页中为解析 / 勾选） |
| Space | 暂停 / 继续当前任务（添加页中为勾选） |
| R | 重试当前任务 |
| Delete | 从列表移除任务（不删除已下载文件） |
| O | 打开任务所在的下载文件夹 |
| Esc | 关闭详情浮层 / 从页面返回顶部导航 |
| F1–F4 | 切换 队列 / 添加 / 设置 / 日志 四个页面 |

### 5.4 任务详情浮层

展示封面、标题、状态、速度 / 剩余时间 / 已下载大小、进度环、**逐文件列表**（文件名、大小、完成状态、
压缩包标记）与操作按钮：暂停 / 继续、重试、打开文件夹、打开原页、移除。

### 5.5 设置页（F3）

- **常规**：下载目录（含选择器）、全局并发数（1–8）、单文件重试次数、批量解析上限、
  目录模板与文件名模板（实时预览）、ugoira 转 mp4、YouTube 格式串 / 仅音频；
- **网络**：HTTP/SOCKS 代理（如 `http://127.0.0.1:7890`、`socks5://127.0.0.1:1080`）、
  FurAffinity 请求间隔；
- **登录凭证**：六个站点的 Cookie 管理（粘贴保存 / 从文件导入 / 清除），凭证保存到
  `%APPDATA%/AuroraDL/cookies/{站点}.txt`。

### 5.6 日志页（F4）

运行日志分级别筛选（全部 / 信息 / 警告 / 错误 / 调试），自动滚动、可清空；
日志同时落盘至 `%APPDATA%/AuroraDL/logs/aurora.log`。

---

## 六、配置说明

### 6.1 config.json 字段

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `download_dir` | `~/Downloads/AuroraDL` | 下载根目录 |
| `max_concurrency` | `3` | 全局并发任务数（1–8） |
| `retries` | `3` | 单个文件失败重试次数 |
| `retry_backoff` | `1.5` | 重试退避基数（秒），按指数增长 |
| `proxy` | `""` | 空 = 直连；支持 `http://` 与 `socks5://` |
| `folder_template` | `{site}/{author}/{work_id} {title}` | 作品目录模板 |
| `filename_template` | `{index:02d}_{filename}` | 文件命名模板 |
| `batch_limit` | `500` | 单次解析作品数量上限 |
| `youtube_format` | `bestvideo*[height<=1080]+bestaudio/best[height<=1080]/best` | yt-dlp 格式串 |
| `youtube_audio_only` | `false` | 仅下载音频 |
| `fa_request_interval` | `1.0` | FurAffinity 请求间隔（秒） |
| `convert_ugoira` | `false` | Pixiv ugoira 转 mp4（需 ffmpeg） |

### 6.2 模板变量

- 目录模板：`{site}` `{author}` `{work_id}` `{title}`（`/` 分隔多层）
- 文件名模板：`{index}`（从 1 计，支持 `{index:02d}` 补零）`{filename}`（原文件名主名）`{ext}`（扩展名）
- 非法字符自动净化，超长自动截断，同名文件自动追加 `(2) (3)…`

### 6.3 Cookie 说明

- Cookie 文件格式兼容：Netscape `cookies.txt`（浏览器扩展导出）或简单的 `name=value; name2=value2`；
- 遇到 Cloudflare 人机验证（403）时，请在浏览器中完成验证后**立即导出完整 Cookie**（必须包含 `cf_clearance`）；
- Cookie 属敏感信息，仅保存在本机 `%APPDATA%/AuroraDL/cookies/`，程序不会上传。

---

## 七、断点续传与重试

- 每个文件下载到 `文件名.part`，写入 `Range: bytes=offset-` 续传；服务器返回 206 即断点续传成功；
- 下载中断（网络错误）保留 `.part`，对任务按 **R** 重试即可从断点继续；
- 网络类错误按 `retry_backoff` 指数退避自动重试；4xx（如 403/404）走专门的错误翻译提示；
- 取消（移除）任务不会删除已落盘的 `.part` 与已完成文件，重新添加同一作品会复用 `.part` 续传。

---

## 八、常见问题

| 现象 | 原因与解决 |
| --- | --- |
| 提示「Cloudflare 人机验证拦截」 | 当前 IP 被要求验证。浏览器打开该站点完成验证后导出含 `cf_clearance` 的完整 Cookie，在「设置 → 登录凭证」保存 |
| FanBox 解析/下载返回 403 | 触发了站点限流。程序已内置 1.5s 串行与 8s/16s 退避；仍失败时稍后重试或确认 Cookie 有效 |
| 缩略图不显示 | 缩略图按源站防盗链下载，失败不影响下载；可检查代理与 Cookie |
| ugoira 转 mp4 失败 | 需要 ffmpeg，请安装并加入 PATH，或在设置中关闭该选项（默认关闭） |
| YouTube 报需要登录 | 部分视频需要账号：可用浏览器扩展导出 cookies.txt，配置到 YouTube 凭证 |

---

## 九、开发者：引擎层冒烟测试

```powershell
.\.venv\Scripts\python tests\smoke_extractors.py
```

覆盖 URL 路由、Pawchive 单帖/批量、FanBox 创作者批量、YouTube 单视频/播放列表、Patreon 解析；
Pixiv / FurAffinity 在当前网络被 Cloudflare 拦截时会被标记为环境性失败（文案提示配置 Cookie）。

## 十、免责声明

本工具仅用于**下载您有权访问与保存的内容**。请遵守各站点的服务条款与版权规定，
勿将本工具用于商业盗版或大规模抓取。因使用不当造成的后果由使用者自行承担。
