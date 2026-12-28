# L-VIDEO

一个在 FNOS 里使用的简易本地影音库：

- 监听一个或多个媒体目录，文件写入完成后自动识别（支持硬链接文件，不会改名、移动或改写媒体内容）；
- 通过 inotify 事件监听目录，不再定时轮询；浏览器通过 SSE 实时接收更新；
- 识别视频格式、分辨率、编码、音频、时长、硬链接状态；
- 自动寻找本地海报：同名图片、`poster.jpg` / `cover.jpg`、NFO 引用、剧集上级目录海报、内嵌封面；都没有时从视频截帧；
- 分辨率选择即播放方式：选择“原画”时把原始文件直接交给浏览器解码（H.264/AAC 支持稳定，部分浏览器也支持 MKV / HEVC）；选择 1080P / 720P / 480P 时由 FFmpeg 转码播放；
- 播放器显示完整总时长，支持任意位置拖动；转码播放时优先在当前 HLS 会话内跳转，只有跳到当前会话起点之前才会从目标时间重新开始转码；
- 点击卡片任意位置直接开始播放；原画兼容的格式走浏览器直连，不兼容的格式自动转码；卡片右下角「⋯」打开播放 / 查看详情 / 删除菜单；
- 网页播放器支持双击暂停、长按画面 2 倍速，顶部标题栏和底部控制栏会一起自动隐藏；右下角提供字幕菜单；
- 播放器右上角的转码标签可点击，查看播放方式、转码引擎、输出规格和源文件信息；
- 详情页的时长、分辨率、编码、音频、年份、评分、类型等标签可点击，打开同分类列表；左上角返回回到上一个详情；
- 详情页和卡片菜单支持确认后删除实际挂载目录中的视频文件，并向上清理因此变空的文件夹；默认只删除库内硬链接，网页删除可勾选联动删除源文件和 Transmission / qBittorrent 种子（整包清理，带多重校验）；页面设置页可配置下载器/MDC 并测试种子与库内视频的映射；支持三方监控，外部删除种子/源文件/硬链接后自动清理其余两处；
- 播放进度保存在服务器的 `playback.json`，网页端和 iOS 客户端共享并自动续播；
- 自动发现同目录 / Subs 目录的 MDC 外挂字幕（SRT / ASS / SSA / VTT）和视频内嵌文本字幕；网页端和 iOS 播放器都会自动选择中文字幕，支持关闭字幕、切换字幕轨道和 ±0.1/0.5 秒时间校准；
- 支持未加密的 Blu-ray ISO 原盘：扫描 `.iso`，自动选择主播放列表并转码为 HLS；不能原画直连，AACS/BD+ 加密、DVD ISO 和蓝光菜单不支持；
- 读取显示矩阵/旋转元数据；竖屏视频在宽屏窗口中自动切换为竖向播放器，HLS 转码目标尺寸也按旋转后的显示尺寸计算；带旋转元数据的视频使用 CPU 转码以避免硬件帧跳过旋转，原画直连仍由浏览器处理旋转；
- Docker 部署配置好更新口令后，页面顶部提供远程更新按钮，可从 GitHub 拉取最新应用代码，不需要每次手动拉取仓库；
- Docker Compose 的构建上下文直接指向 GitHub `main`；重新构建即可拉取最新代码，不需要在 NAS 上 clone 源码或修改版本号；
- 浅色界面：白底、黑字、亮黄色强调；播放器控制层保持深色以利于观影；
- 转码时优先调用系统中的显卡：NVIDIA NVDEC + NVENC、VAAPI（Intel / AMD）、Intel QSV；不可用时自动回退。
- NVIDIA 支持 NVIDIA Container Toolkit 和 FNOS 应用商店驱动的手动 N 卡模式；后者不需要 nvidia-container-toolkit，直接透传设备并载入宿主机驱动库。
- 原生 iOS 播放器使用分段的 VOD HLS：GPU 每次生成约 300 秒窗口（CPU 约 120 秒），窗口末尾自动续播，解决 AVPlayer 把增长中的 EVENT 节目单当直播导致的拖动回退，也避免整段重封装长时间占用 NAS 磁盘。
- 提供原生 iOS 客户端源码，GitHub Actions 自动构建适用于越狱设备的未签名 IPA，见 `ios/README.md`。

版本：`0.16.0`

## 界面预览

下图使用测试媒体运行，只用于展示卡片、卡片右下角的操作入口、海报识别标签和状态栏；不包含实际媒体目录里的内容。

![媒体库界面预览](docs/preview.png)

![播放器界面预览](docs/player.png)

## 现在就能用

当前工作目录就是默认媒体目录：

```text
/vol2/@appshare/fn-deepseek-harness/自用播放器/
```

启动后默认监听 `0.0.0.0:18888`。本次部署的访问地址：

```text
http://192.168.5.221:18888/
```

把已经硬链接好的视频直接放进这个目录（任意子目录也可以）。程序会实时监听目录，等文件写入完成后再读取；成功后页面会自动出现卡片，不需要点击刷新。自动读取不会修改任何源文件；硬链接文件会在海报右上角显示链条标记。只有详情页或卡片菜单手动确认删除时，才会删除本地视频文件并清理空文件夹；开启联动后，网页删除还可按勾选同步删除对应源文件和 Transmission / qBittorrent 种子。

> 只想测试识别时，可以放一个视频，再在旁边放一个 `poster.jpg`；不需要海报时，程序会读取视频内嵌封面，或者自动截一帧作为封面。

## 设置页（下载器 / 联动删除 / MDC）

页面右上角的 **设置** 按钮集中管理运行期配置，不需要再改 `.env`：

- **Transmission**：RPC 地址、用户名、密码；
- **qBittorrent**：WebUI 地址、用户名、密码（当前 qB 的免认证网段通常可留空密码）；
- **MDC**：WebUI 地址、用户名、密码；
- **联动删除开关**：删除硬链接视频时是否同时清理源文件和种子。

设置保存在服务器 `/config/settings.json`（0600，密码不回显给浏览器）。环境变量中的旧下载器/MDC 配置只作为首次启动的默认值；一旦在 WebUI 保存，就以设置文件为准。修改后点击 **保存设置**；测试按钮会自动先保存当前表单，再访问对应服务。

每个卡片还有 **自动识别**。自动识别会尝试浏览器当前页面主机、MDC 地址中的主机、`host.docker.internal`、容器默认网关、服务容器名和常见端口（Transmission `1311/9091`、qBittorrent `8080/8081`、MDC `9208`）。如果测试时遇到域名解析失败或连接失败，也会自动识别一次并写回 URL 重试；识别只负责找地址，不会替用户猜账号密码。

每个下载器卡片有 **测试访问**：

- 显示种子数、文件数、库内硬链接数和同 inode 匹配数；
- 下方表格列出“种子 / 种子中的文件 / 源文件 / 库内视频 / 硬链接关系 / 大小”；
- 硬链接关系用源文件和库内文件是否同 inode 判定，区分“同 inode 硬链接”和“仅大小相同（非硬链接）”；
- 只要源目录 `/source` 只读挂载可用，就能看到映射；源目录不可用时会提示，不会伪造硬链接关系。
- **硬链接关系必须依赖 `/source` 只读挂载**。如果设置页显示源目录未挂载，请更新 `docker-compose.yml` 后重建 L-VIDEO；只更新程序代码不会新增这个挂载。

### 三方监控

启用“联动删除”后，后台每约 30 秒检查一次已建立的映射：

- 在 Transmission/qBittorrent 中删除种子任务，或在文件系统中删除源文件、库内硬链接中的任意一处；
- 持续约 1 分钟检测确认缺失后，自动删除其余两处：种子任务、源文件和库内硬链接；
- 如果种子包含其他较大视频，会跳过该组，避免误删剧集包；
- 旧路径被 MDC 重命名/重排但同一 inode 在新路径仍存在时，按“移动”更新映射，不删除文件；
- 如果下载器 API 读取失败、源目录/库目录挂载点变化或源目录不可用，本轮会跳过，不执行删除。

监控依赖首次运行或保存设置后建立的基线。**通过网页删除弹窗取消勾选“同时删除源文件”或通过 App 删除库内硬链接，属于明确的“只删库内硬链接”操作，会移除该条映射，不再触发三方监控**；如果在 TR/qB 或文件系统外部删除，才由监控补全其余删除。

MDC 是独立容器；**这个设置页只保存连接信息并测试登录，不会修改 MDC 容器的 `MDC_USERNAME` / `MDC_PASSWORD`**。MDC 自身的登录配置仍需在其启动环境（compose/.env）中设置；设置页的 MDC 账号应与 MDC 实际登录账号一致，否则测试会报用户名或密码错误。

媒体路径、端口、PUID/PGID、显卡运行时和挂载点属于容器启动参数，仍由 `.env` / compose 决定，修改后需要重建容器，不能从 WebUI 热修改。

## 更新机制：不再每 4 秒扫描

旧版本会每隔 4 秒遍历一次媒体目录并检查文件；即使目录没有变化，也会持续消耗资源。现在改为事件驱动：

1. 程序用 Linux `inotify` 递归监听媒体目录以及以后新建的子目录，文件系统有变化时才会收到通知；
2. 对一批创建 / 移动 / 关闭事件先静默等待 1.5 秒，把同一次复制或硬链接导出的连续操作合并成一次读取；
3. 正在被写入的文件会被标记为“写入中”，**不会当作已完成视频读取**；只要还有文件正在写入，程序就不会启动下一轮读取；只有收到写入关闭（`close_write`）或文件整体移入（`moved_to`）后才进入媒体库；
4. 硬链接创建时没有写入关闭事件，程序检测到硬链接数大于 1 后直接按完整文件读取；
5. 新建目录会补上递归监听。如果文件在监听安装前的极短竞态窗口中已经产生，会根据 2 秒静默规则兜底并做一次延迟复查；
6. 读取完成后通过 SSE（Server-Sent Events）把结果推给浏览器。页面不再轮询 `/api/library`，空闲时没有扫描、也没有周期性接口请求。

只有一种兜底例外：如果运行环境完全不支持 inotify（或者 watch 数量超限），程序会改为每 30 秒检查一次，并在运行状态里标注“备用轮询”。FNOS 的正常 Linux 环境会使用 inotify 实时监听。

## 启动

要求：

- Linux / FNOS，Python 3.9 及以上；
- `ffmpeg` 和 `ffprobe`（用于读取格式、截帧和转码）；
- 现代浏览器（Chrome、Edge、Safari 等）。

```bash
cd /vol2/@appshare/fn-deepseek-harness/自用播放器
./start.sh
```

前台启动；浏览器打开 `http://<FNOS 的局域网 IP>:18888/` 即可。

后台运行（推荐，适合放好文件后长期挂着）：

```bash
./service.sh start
./service.sh status
./service.sh stop
```

`service.sh start` 会把进程号写到 `.fnplayer/server.pid`，日志追加到 `.fnplayer/server.log`；`service.sh restart --root ...` 可以带着参数重启。

自定义媒体目录和端口：

```bash
./start.sh --root /vol1/1000/影视/硬链接输出 --port 18888
```

可重复使用 `--root` 监听多个目录。目录不存在时会显示在运行状态里，但不会创建或修改它。

### 常用参数

| 参数 | 环境变量 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `--root` | `FNPLAYER_ROOTS`（冒号分隔） | 当前目录 | 媒体目录，可重复 |
| `--host` | `FNPLAYER_HOST` | `0.0.0.0` | 监听地址 |
| `--port` | `FNPLAYER_PORT` | `18888` | 监听端口 |
| `--cache-dir` | `FNPLAYER_CACHE_DIR` | 当前目录 `.fnplayer/` | 海报缓存、HLS 临时分片、播放记录 `playback.json` |
| `--ffmpeg` | `FNPLAYER_FFMPEG` | `ffmpeg` | ffmpeg 路径 |
| `--ffprobe` | `FNPLAYER_FFPROBE` | `ffprobe` | ffprobe 路径 |

原本的 `--scan-interval` / `FNPLAYER_SCAN_INTERVAL` 定时扫描参数已经移除；需要立即重新读取时，可以点击页面上的刷新按钮或调用 `POST /api/scan`。

缓存目录默认是隐藏目录 `.fnplayer/`，不会出现在媒体列表中。可以随时删除，重启后会重新生成海报缓存和 HLS 临时分片，但会同时丢失播放记录。

## Docker Compose（与 MDC 一起使用）

仓库根目录提供 `Dockerfile`、`docker-compose.yml` 和 `.env.example`。示例按下面的硬链接路径编写：

| 位置 | 宿主机路径 | 容器内路径 |
| --- | --- | --- |
| MDC 媒体父目录 | `/vol1/1000/media` | MDC：`/media` |
| MDC 硬链接输出目录 | `/vol1/1000/media/library` | MDC：`/media/library`；L-VIDEO：`/library`（详情页可删除视频文件） |

MDC 必须挂载整个父目录，不能把源目录和目标目录分别挂成两个 bind mount，否则跨挂载点硬链接会报 `EXDEV`。请确认 MDC 的硬链接输出目录配置为 `/media/library`；如果你在 MDC 里改成了别的目录，需要同步修改 `.env` 里的 `LIBRARY_DIR`。

L-VIDEO 的 `/library` 挂载需要可写（不能带 `:ro`），否则详情页删除会提示媒体目录是只读挂载。默认情况下删除只作用于 L-VIDEO 挂载的输出目录；如果文件是 MDC 创建的硬链接，MDC 源目录里的文件和其他硬链接不受影响。开启“联动删除源文件和下载器种子”后，网页删除弹窗勾选会通过 Transmission / qBittorrent API 删除源文件和对应种子任务。

> 重要：MDC 网页设置里的“默认刮削整理目标路径”（`target_folder`）必须是 `/media/library`。如果保留默认 `/app`，`/app` 位于容器 overlay 根文件系统，而 `/media` 是单独的 btrfs 挂载，硬链接视频时会报 `Invalid cross-device link (os error 18)`。这不是 YAML 挂载的问题。

构建时 Docker 会直接从 GitHub `main` 获取 `Dockerfile` 和服务端代码，不需要先在 NAS 上 clone 源码；仓库需要是公开的。把本仓库的 `docker-compose.yml` 和 `.env.example` 放到部署目录后执行：

```bash
cp .env.example .env
# 编辑 .env：媒体路径、端口、PUID/PGID、MDC 密码、远程更新口令/token
docker compose up -d --build
```

以后再次执行 `docker compose up -d --build`，Docker 会重新获取 GitHub `main` 的最新代码并重建镜像；不需要修改 YAML、不需要写版本号，也不需要维护本地仓库。

- 默认访问端口是 `18888`。如果当前的 DSH 测试实例仍在运行并占用 18888，先把 `.env` 里的 `LVIDEO_PORT` 改成 `9734` 等空闲端口，或者先停掉测试实例。
- 如果之前运行的是 `emby-mdc`，请先停掉旧 compose，否则 `container_name: mdc` 会冲突。
- 如果要沿用已有的 MDC 配置，把 `.env` 里的 `MDC_CONFIG_DIR` 指向原来的 `mdc` 配置目录。
- `MDC_PASSWORD` 从 `.env` 读取，不要写进 compose 或提交到 Git；如果之前的密码已经出现在其他地方，建议修改。
- 镜像会在本机首次构建，当前仓库没有发布预构建镜像。镜像里的 FFmpeg 和 Intel/AMD VAAPI 驱动来自 Debian，FFmpeg 包含 VAAPI / QSV / CUDA、h264_nvenc / h264_vaapi / h264_qsv 与 libbluray；CPU 转码始终可用。
- 容器启动时会自动读取 `/dev/dri` 和 `/dev/nvidia*` 设备节点所属的组并加入运行用户，`VIDEO_GID` / `RENDER_GID` 只是兜底值。当前 `docker-compose.yml` 已默认启用 NVIDIA 运行时并透传 `NVIDIA_*` 变量；只映射 `/dev/dri` 不会让容器出现 `/dev/nvidia0`。没有 NVIDIA 显卡时，在 `.env` 设置 `LVIDEO_NVIDIA_RUNTIME=runc`。
- 修改 `docker-entrypoint.sh`、`Dockerfile` 或系统依赖后必须重新构建镜像；页面上的“更新”按钮只更新 `server.py` 和 `static/`，不会更新容器启动脚本。
- 从 0.6.x 升级到 0.7.0 时，请把本地 compose 的 `:/library:ro` 改为 `:/library`；页面“更新”按钮只更新程序代码，不会修改宿主机的挂载配置。
- 示例中的 MDC 已升级到 `mdcng/mdc:v1.50.5`。MDC v1.36.0 会把欧美英文片名误判为日系番号；欧美影片还需要在 MDC WebUI「系统 → 数据源 → ThePornDB」填写 API Key（ThePornDB 按片名/年份搜索，`VCX-004` 这类产品号通常不是主查询键）。

### 后续更新与页面更新按钮

项目代码更新后不需要改 YAML 或写版本号：

- 执行 `docker compose up -d --build`（或 FNOS Compose 的重新构建/启动），构建上下文会重新获取 GitHub `main` 的最新代码并构建镜像。
- 页面右上角仍保留“更新”按钮。在 `.env` 设置 `LVIDEO_UPDATE_TOKEN` 后才会显示；首次点击会询问口令，然后下载 `main` 的最新代码，替换 `server.py` / `static/` 并自动重启进程。仓库公开时 `LVIDEO_GITHUB_TOKEN` 可以留空；只有把仓库改回私有或使用私有 fork 时才需要它。
- 页面按钮更新的是当前容器。容器重建/重新构建后，以镜像里的最新代码为准。
- 页面“更新”按钮只替换 `server.py` / `static/`，不会修改宿主机的 `docker-compose.yml`、Docker runtime 或设备挂载；NVIDIA / VAAPI 透传配置变更后必须重新创建容器。
- 更新按钮范围是 `server.py`（以及后续新增的 Python 模块）和 `static/`；`Dockerfile`、FFmpeg、系统依赖等镜像内容通过重新构建镜像生效。

注意：

- 更新接口需要更新口令；删除接口不需要口令但要求 JSON 确认，且没有用户系统，因此两者都只适合在可信局域网使用。如果从公网访问，请放在 HTTPS 反向代理后面并增加认证。
- 开启“联动删除源文件和下载器种子”后，网页删除弹窗的联动勾选会删除整个种子的数据（包括同种子的广告/说明等文件），且无法撤销。请只在可信局域网开启，并按下面的条件确认。

### 常见构建问题

- `failed to solve: failed to read dockerfile: open Dockerfile: no such file or directory`：这是旧版 YAML 使用 `build.context: .` 时的错误。最新 YAML 已把构建上下文改成 GitHub `main`，不再要求本地源码；如果仍出现，请换成仓库里的最新 `docker-compose.yml`。
- `fatal: could not read Username for 'https://github.com'` / `failed to fetch remote https://github.com/Ay-cc-coder/L-VIDEO.git`：构建时无法匿名读取仓库，说明仓库仍是私有的（或地址写错）。把 GitHub 仓库设为 Public 后重试；无痕窗口能打开仓库页面即表示已公开。
- `Image l-video:local Pulling` / `pull access denied`：`l-video:local` 是本地构建的镜像标签，不是远程仓库镜像，所以无法 pull。它本身不是私有仓库权限问题。最新 `docker-compose.yml` 已加入 `pull_policy: build`，会直接本地构建；如果仍看到 `Pulling`，说明使用的是旧 YAML。
- `The "MDC_PASSWORD" variable is not set`：缺少 `.env`，或 `.env` 不在 compose 文件目录。执行 `cp .env.example .env` 后填写变量。
- 远程构建要求仓库公开；如果以后改回私有仓库，需要让 Docker BuildKit 获得 GitHub 凭据，或把 `build.context` 改回本地源码目录。当前没有使用 GHCR 镜像。

## 识别规则

### 视频格式

会识别以下扩展名（不区分大小写，忽略隐藏目录与隐藏文件）：

```text
mp4 m4v mkv avi mov wmv flv webm ts m2ts mts mpg mpeg vob rmvb rm
3gp 3g2 ogv f4v divx asf mxf
```

视频和图片要求是普通文件；符号链接（软链接）不会跟随，请使用硬链接或普通文件。

每个文件都会用 `ffprobe` 读取实际流信息：封装、视频编码、分辨率、帧率、色深、HDR 标记、音频编码、声道、码率、时长、内封字幕数量、内嵌封面等。扩展名只是搜索条件，不是唯一依据。

### 片名与剧集信息

- 优先读取同目录的 `<视频同名>.nfo`；电影目录只有一个视频时也会读取 `movie.nfo`；
- 剧集目录会读取本目录或上一级目录的 `tvshow.nfo`；
- 没有 NFO 时从文件名解析，例如 `Show.Name.S01E02.标题.1080p.mkv`、`某剧.第1季.第2集.1080p.mkv`；
- 支持 `<episodedetails>`、剧集标题、季/集号、简介、年份、类型、评分等 Kodi / Emby 风格字段。

### 海报来源（按优先级）

1. 视频同名海报：`视频名.jpg`、`视频名-poster.jpg`、`视频名.poster.jpg` 等；
2. NFO 中 `<poster>` / `<thumb aspect="poster">` / `<thumb>` 引用的**本地**图片；
3. 目录通用海报：`poster.jpg`、`cover.jpg`、`folder.jpg`、`front.jpg`、`海报.jpg`、`封面.jpg` 等；
4. 剧集上一级目录的 `poster.jpg` / `season01-poster.jpg` 等；
5. 只有一张任意命名的图片时，把它当作目录图片；
6. 只有背景图时，用 `fanart.jpg` / `backdrop.jpg` 作为海报；
7. 视频内嵌封面（MP4 / MKV 的 `attached_pic` 图片流，或 MKV 图片附件）；
8. 以上都没有时，从视频约 12% 位置截一帧。

支持的图片扩展名：`jpg jpeg png webp avif bmp gif`。NFO 里的远程图片 URL 不会下载；程序只读取本地内容。

背景图会优先使用 `fanart` / `backdrop` / `landscape` 等命名的图片，详情页顶部会用它做氛围背景；没有独立背景图时复用海报。

### 硬链接

文件系统链接数 `st_nlink > 1` 时会显示硬链接标记和链接数。自动扫描不会创建、修改或删除硬链接；默认删除只会移除当前挂载目录中的路径，MDC 源文件和其他硬链接不受影响，所以磁盘空间只有在其他链接也删除后才会释放。开启联动删除并在网页弹窗勾选时，会由 Transmission / qBittorrent 删除源文件和种子任务。

## 播放与显卡硬解

详情页只有一个“播放”按钮；播放方式由旁边的“分辨率”选择自动决定：

- **原画**：不经过服务端转码，直接把原始文件交给浏览器解码。MP4 H.264/AAC 通常可用；Chrome / Edge 在部分环境下也能直接播放 MKV / HEVC。浏览器是否支持某种封装和编码取决于浏览器版本、操作系统和解码器；不支持时页面会提示，并可通过“改为转码播放”切回转码。
- **1080P / 720P / 480P**：由 FFmpeg 解码并输出浏览器可播放的 H.264 + AAC HLS 流。有可用显卡时优先使用 **NVIDIA NVDEC / NVENC**，其次 **VAAPI**，再次 **Intel QSV**；显卡不可用或硬解启动失败时回退到 CPU（libx264）。当前运行环境没有可用 GPU 权限时，这几个选项会走 CPU 转码。

分辨率的默认值是“原画”。选择低分辨率才会触发转码；效果和实际使用的解码方式会显示在播放器上方的标签里。播放时底部控制条也有分辨率下拉框，切换时会保留当前播放位置和暂停/播放状态，并自动切换到直连或转码。

播放器使用自定义控制条：总时长来自媒体信息，打开后立即显示完整时长；进度条覆盖全片。转码播放时优先在当前 HLS 会话内跳转；只有拖到当前会话起点之前才会从目标时间重新启动一条转码 HLS 流（短暂等待），不需要每次拖动都等整段转码追上。

### 启用显卡硬解需要满足

程序启动时会自动检测，点击右上角状态按钮可以看到每个候选路径的检测结果。

**NVIDIA**

- 系统已安装 NVIDIA 驱动，并且当前 FFmpeg 编译了 `cuda` / `nvdec` / `nvenc`；
- 运行本程序的用户或容器进程可以访问 `/dev/nvidiactl`、`/dev/nvidia0`、`/dev/nvidia-uvm`；如果存在 `/dev/nvidia-caps`，还会检查其权限。容器需要透传 NVIDIA 设备，可使用 NVIDIA Container Toolkit 或下面的手动 N 卡模式。

**Intel / AMD VAAPI**

```bash
sudo usermod -aG video,render <运行本程序的用户>
```

重新登录或重启服务后生效。运行进程还需要能打开 `/dev/dri/renderD128`（或 `renderD129` 等）。FFmpeg 需要启用 VAAPI。

**Intel QSV**

与 VAAPI 相同的 `/dev/dri` 权限，并要求 FFmpeg 编译了 QSV / libvpl。VAAPI 不可用时会尝试这一路径。

以 root 运行可以绕开组权限问题，但**不建议**在多人环境里使用 root 运行。更合理的方式是给 FNOS 上的专用服务用户授予 `video`、`render` 组和所需的设备访问权限。

**Docker 容器**

- 最新启动脚本会读取 `/dev/dri`、`/dev/nvidia*` 设备节点的 GID 并加入运行用户；重建镜像后可用 `docker logs lvideo | grep 运行用户` 查看启动时解析到的用户组。
- 如果 VAAPI/QSV 仍不可用，检查实际 Python 进程的组（容器启用 `init: true` 时 PID 1 是 docker-init，不是 Python）、`docker exec lvideo ls -l /dev/dri` 以及宿主机上的 `getent group video render`：
  ```bash
  docker exec lvideo sh -c 'for p in /proc/[0-9]*; do grep -qa server.py "$p/cmdline" 2>/dev/null && grep -E "^(Uid|Gid|Groups):" "$p/status"; done'
  ```
- NVIDIA 现在由 compose 默认透传（`runtime: nvidia`、`NVIDIA_VISIBLE_DEVICES=all`、`NVIDIA_DRIVER_CAPABILITIES=compute,video,utility`）；只映射 `/dev/dri` 不会让容器看到 `/dev/nvidia0`。
- 重建容器后访问 `/api/status`，确认 NVIDIA 候选路径显示可用；如果 NVIDIA 仍不可用但 VAAPI 可用，服务会自动使用 VAAPI。宿主机需要 `nvidia-smi` 本身正常，且 Docker 已注册 NVIDIA runtime。

#### FNOS 应用商店 NVIDIA 驱动

FNOS 应用中心安装的 `Nvidia-Driver-580` / `NVIDIA CUDA Runtime`，应用目录通常在：

```text
/vol2/@appcenter/Nvidia-Driver-580/
```

这个目录里是 `.run` 安装器，不是容器要挂载的驱动库。实际安装位置是：

```text
用户态驱动库：/usr/lib/x86_64-linux-gnu/libcuda.so.*、libnvcuvid.so.*、libnvidia-*.so.*
内核模块目录：/usr/lib/modules_trim/<内核版本>/nvidia-gpu-*
```

容器运行时不需要挂载应用目录，也不需要挂载 `modules_trim`；宿主机负责加载内核模块，容器只需要设备节点和用户态库。`nvidia-container-toolkit` 是独立组件，不包含在驱动应用里；FNOS 的应用中心可以单独安装它，或者使用下面的手动模式。

**方式 A：NVIDIA Container Toolkit**

1. 宿主机安装并验证 NVIDIA 驱动：`nvidia-smi`；
2. 安装 `nvidia-container-toolkit`，执行 `nvidia-ctk runtime configure --runtime=docker`，重启 Docker；
3. 使用仓库里的 `docker-compose.yml`，确认 `.env` 中 `LVIDEO_NVIDIA_RUNTIME=nvidia`；
4. 必须重新创建容器：

```bash
docker compose up -d --build --force-recreate lvideo
```

**方式 B：手动 N 卡模式（不需要 toolkit，推荐用于 FNOS 应用商店驱动）**

如果只装了应用的驱动、没有安装 toolkit，或者 toolkit 报 `libnvidia-ml.so.1`、驱动库路径 / 权限错误，使用手动模式。它会用 `runtime: runc`，把 `/dev/nvidia0`、`nvidiactl`、`nvidia-uvm`、`nvidia-uvm-tools`、`nvidia-modeset` 透传进容器，并在容器启动时把宿主机 `libcuda` / `libnvcuvid` / `libnvidia-encode` 等库复制到容器内。

部署目录中需要有仓库最新的两个 compose 文件。先备份旧文件，再从源码仓库复制最新的 `docker-compose.yml` 和 `docker-compose.fnos-nvidia.yml` 到部署目录（不要覆盖 `.env`），然后重建：

```bash
cd /vol1/1000/L-VIDEO
cp docker-compose.yml docker-compose.yml.bak
# 将仓库最新的 docker-compose.yml / docker-compose.fnos-nvidia.yml 复制到当前目录
docker compose -f docker-compose.yml -f docker-compose.fnos-nvidia.yml \
  up -d --build --force-recreate lvideo
```

如果驱动库不在 `/usr/lib/x86_64-linux-gnu`，先在 `.env` 设置：

```dotenv
LVIDEO_NVIDIA_LIB_DIR=/实际包含 libcuda.so.1 的宿主机目录
```

然后重新执行上面的 `docker compose` 命令。

启动日志里应出现 `L-VIDEO: 已载入宿主机 NVIDIA 驱动库`；状态接口 `/api/status` 的 NVIDIA 候选路径应变为可用。手动模式依赖宿主机已经正常执行 `nvidia-smi`；如果宿主机本身 `nvidia-smi` 失败，先修驱动，容器无法替代驱动。

## 联动删除源文件和 Transmission / qBittorrent 种子

默认删除只移除 `/library` 里的硬链接，不触碰源文件。L-VIDEO 可以按需开启联动：**只对硬链接视频生效**，删除库内硬链接时：

1. 如果配置了 Transmission，会通过 RPC 读取所有 torrent 文件列表；如果配置了 qBittorrent，会通过 WebAPI 读取所有 torrent 及其文件列表；
2. 用库内文件与源文件**相同 inode** 校验（只读挂载源目录到 `/source`），避免仅凭文件名/大小误删；
3. 对每个匹配到源 inode 的种子检查是否还包含其他 ≥50 MB 的视频文件；任何一个匹配种子包含多个大视频时，整次联动删除中止；
4. 删除所有匹配到该源 inode 的种子：Transmission 使用 `torrent-remove` + `delete-local-data=true`，qBittorrent 使用 `/api/v2/torrents/delete` + `deleteFiles=true`；
5. 最后删除 `/library` 中的硬链接并清理空文件夹。

如果找不到对应种子、种子文件不是同一个 inode，或某个种子包含多个大视频（剧集包/分段片），接口会返回错误并保留媒体项，不会删除库内硬链接。此功能需要你确认种子是单视频包；多视频包建议直接在下载器中处理。

**两个下载器都配置时都会检查；只要其中一个下载器检查失败（连接、认证、API 错误），整次联动删除会中止**，避免删了 Transmission 却留下 qBittorrent 的种子。

除网页删除弹窗的即时联动外，后台还会运行三方监控：外部删除种子任务、源文件或库内硬链接中的任意一处，约 1 分钟后会同步删除其余两处。

### 配置方法

打开页面右上角 **设置**：

1. 填写 Transmission / qBittorrent 地址和账号；
2. 勾选 **删除硬链接时联动删除源文件和种子**；
3. 点击 **保存设置**；
4. 点击对应下载器的 **测试访问**，确认能看到种子/文件/库内视频的映射关系。

`docker-compose.yml` 已为 L-VIDEO 增加：

- `extra_hosts: host.docker.internal:host-gateway`，用于访问宿主机发布的 Transmission RPC / qBittorrent WebAPI / MDC WebUI；
- `/vol1/1000/media` → `/source` 只读挂载，用于校验源文件 inode（不直接删除源文件）；挂载目标可用 `LVIDEO_SOURCE_MOUNT` 修改，程序和 compose 默认均为 `/source`；
- `/api/status` 返回 `delete_source: true`（至少一个下载器已配置且源目录可用）时，网页删除弹窗才会显示“同时删除源文件和 Transmission / qBittorrent 种子”的勾选框。

FNOS 当前示例中的 Transmission 把 `9091` 映射到宿主机 `1311`，qBittorrent 映射到 `8080`，MDC 映射到 `9208`。这些地址都只是设置页里的默认值；端口、路径或认证不同时直接在设置页修改即可。

升级兼容：旧的 `LVIDEO_DELETE_SOURCE`、`LVIDEO_TRANSMISSION_*`、`LVIDEO_QBITTORRENT_*` 环境变量仍可作为首次启动默认值；保存设置后由 `/config/settings.json` 覆盖。MDC 容器自己的登录仍由 `MDC_USERNAME` / `MDC_PASSWORD` 决定。

> App 删除目前只删除库内硬链接，不发送 `delete_source`；联动删除在网页删除弹窗中勾选后生效。这样 App 原有确认文案不会误导。

## 浏览器与播放说明

- 前端使用原生 JavaScript，无构建步骤；HLS 播放使用随项目附带的开源 `hls.js 1.5.20`（`static/vendor/`，Apache-2.0，许可证文件一并提供）。
- 直连播放使用原生 `<video>`，支持拖动；选中“原画”时按浏览器实际能力判断（MP4 H.264/AAC、WebM、OGV 等通常可用，MKV / HEVC 差异较大），失败时会提示并可改为转码。
- GPU / CPU 转码输出为 EVENT 类型的 HLS。首段 HLS 分片生成后即可播放；网页播放器使用媒体总时长生成完整进度条，当前会话范围内的跳转直接在当前 HLS 会话内完成，跳到会话起点之前才会从目标时间重新开始转码，因此不需要等整段转码完成。
- 原生 iOS 播放器请求 `vod: true`：服务端按 GPU 约 300 秒 / CPU 约 120 秒窗口生成带 `ENDLIST` 的 VOD HLS，窗口末尾 App 自动请求下一段；窗口内由 AVPlayer 直接 seek。这样 AVPlayer 始终看到可拖动的 VOD，而不是持续增长的直播时间轴。服务端不再为了原生端一次性重封装整个大文件，避免 NAS 磁盘被多路长任务占满。首次加载需要等待当前窗口生成完成。
- 字幕支持外挂 SRT / ASS / SSA / VTT 与内嵌文本字幕，不保留 ASS 样式，暂不支持图形字幕（PGS/VobSub）；暂不支持多音轨选择与在线海报刮削。
- 浏览器需要支持 H.264/AAC 和 Media Source Extensions；Chrome / Edge / Safari 均可。Firefox 也支持，但需系统编解码器条件满足。

## iPhone / iPad

- WebUI 已提供 PWA manifest 和主屏幕图标，可以在 Safari 里“添加到主屏幕”。
- 也可以下载并安装 WebClip 描述文件：`/static/l-video.mobileconfig`。安装后主屏幕会出现“L-VIDEO”图标，点开直接连接本服务器。该描述文件未签名，iOS 会提示在“设置 → 已下载描述文件”中确认；它不是 IPA。
- 仓库的 `ios/` 目录包含一个原生 Swift 客户端，直接调用 L-VIDEO API 并使用自定义 AVPlayer 播放器，不再使用 WebView。GitHub Actions 会自动构建未签名 IPA 并发布到 GitHub Releases：
  `https://github.com/Ay-cc-coder/L-VIDEO/releases/tag/ios-v0.3.7`。IPA 默认连接 `http://192.168.5.221:18888/`，App 内左上角齿轮可修改服务器地址；目标系统 iOS 14.0 及以上，适用于越狱设备；播放进度会保存到服务器并跨设备续播。iOS App 顶部提供“继续播放”横向列表，下方媒体库按文件夹分类并展示海报墙；图片会预取并下采样。App 默认始终请求服务器转码，可在设置里关闭；服务器负责转码，手机仍由 AVPlayer 本地解码 H.264/AAC。播放器播放时自动隐藏顶部和底部控制条，左右滑动画面或进度条即可跳转，双击画面暂停/继续，长按画面 2 倍速播放，拖动时显示目标时间和总时长；拖动由服务端分段 VOD HLS 支撑：按 GPU 约 300 秒 / CPU 约 120 秒窗口生成，窗口内由 AVPlayer 精确 seek，窗口末尾自动续播，避免把增长中的 EVENT HLS 当直播而回退。全屏后再次点全屏按钮会恢复竖屏继续播放。播放器右下角提供字幕菜单，自动选择中文字幕，也可关闭、切换轨道或调整字幕提前/延后。
- 播放器全屏按钮会主动请求横屏，不依赖手机自动旋转；退出播放器后会强制恢复竖屏。播放界面使用 App 自己的控制条，不调用系统默认播放器。
- 构建用 macOS runner 完成；FNOS 的 Linux 容器本身不能直接编译 iOS App。源码、安装说明和本地构建步骤见 `ios/README.md`。

## 运行状态与排查

点击右上角的“解码引擎 / GPU 不可用”按钮：

- 查看媒体目录、文件监听方式（inotify 实时监听 / 备用轮询）、最近读取时间，以及读取 / 监听异常；
- 查看 NVIDIA / VAAPI / QSV 每个候选路径的可用性和失败原因；
- 查看 FFmpeg / ffprobe 版本。

常见情况：

| 现象 | 处理 |
| --- | --- |
| 新文件没有出现 | 确认文件在监听目录内、扩展名受支持、不是隐藏文件；正在复制中的文件会在写入完成后才出现；看状态里的读取 / 监听异常；点刷新按钮立即重新读取 |
| 浏览器里看不到海报 | 确认图片存在且扩展名受支持；看详情中的“海报识别”和“识别来源”；NFO 里的远程 URL 不会下载 |
| GPU 不可用 | 按上方权限要求，让运行进程访问对应设备后重启 |
| 原画播放失败 | 该文件封装/编码可能不被当前浏览器支持，点击“改为转码播放”；或换用支持 H.264 / AAC 的 Chrome / Edge |
| 端口被占用 | 用 `--port 18889` 换一个端口 |
| 局域网其他设备打不开 | 确认 `--host` 不是 `127.0.0.1`，并检查 FNOS 防火墙 / 端口开放 |

## 安全性

这是一个自用、局域网工具，**没有登录认证**，任何能访问该端口的人都可以看到媒体库、文件路径，并通过详情页删除视频文件。请不要直接暴露到公网；如确需远程访问，请使用 VPN / 反向代理并增加认证。

自动扫描和读取保持只读；只有用户在详情页二次确认删除时才会删除媒体目录中的视频文件并清理空文件夹。缓存写入、播放记录和 WebUI 设置写入只发生在缓存目录（默认 `.fnplayer/`，容器内 `/config`）；测试使用临时目录。设置文件含下载器/MDC 密码，权限为 0600；设置接口不回显密码，但本程序没有登录认证，任何能访问页面的人都可以修改设置和测试连接，请只在可信局域网使用。

## 目录结构

```text
.
├── server.py              # HTTP 服务、实时监听、识别、GPU 检测、HLS 转码
├── start.sh               # 启动脚本
├── service.sh             # 后台启动 / 停止 / 状态
├── Dockerfile             # 容器镜像
├── docker-entrypoint.sh   # PUID/PGID 与 GPU 组处理
├── docker-compose.yml     # L-VIDEO + MDC 组合示例
├── .env.example           # 部署路径/端口/密码模板
├── .dockerignore
├── static/
│   ├── index.html         # 页面
│   ├── style.css          # 基础样式
│   ├── theme-light.css    # 浅色主题
│   ├── app.js             # 前端逻辑
│   ├── favicon.svg
│   └── vendor/hls.min.js  # hls.js 1.5.20 + 许可证
├── tests/test_core.py     # 核心识别逻辑测试（含设置、映射、下载器）
├── README.md
├── .gitignore
└── .fnplayer/             # 运行时生成：缓存、HLS 分片、播放记录、settings.json、link_sync.json
```

## 测试

```bash
python3 -m unittest discover -s tests -v
```

测试覆盖文件名解析、NFO 解析与本地图片校验、HTTP Range、旋转元数据、竖屏转码尺寸、海报优先级、硬链接检测、inotify 事件监听（写入完成前不读取、完成后自动出现、空闲时不扫描）、删除本地文件与清理空文件夹、硬链接 inode 校验与 Transmission/qBittorrent 种子匹配、WebUI 设置持久化/密码掩码、MDC 登录测试、种子/视频映射关系、下载器/MDC 地址自动识别、三方监控基线/缺失检测/宽限期/路径重命名/多视频保护、Blu-ray ISO 输入协议、播放进度持久化、字幕发现与 WebVTT 转换、跳转后 HLS 时间戳归零，以及各显卡/CPU 转码命令、目标时间跳转、代码更新包校验与显式原画直连的参数构造。集成测试需要本机有 `ffmpeg` 和 `ffprobe`，不存在时自动跳过。

## 接口

供调试或后续扩展：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/status` | 运行状态、GPU 检测结果、FFmpeg 信息 |
| GET | `/api/settings` | 读取运行期设置；密码只返回 `password_set`，不返回明文 |
| POST | `/api/settings` | 保存 Transmission / qBittorrent / MDC 连接信息和联动删除开关；密码留空表示保持，`clear_password:true` 清除 |
| POST | `/api/settings/test` | 测试访问：`{"manager":"transmission"|"qbittorrent"|"mdc"}`；下载器返回连接统计和种子/源文件/库内视频映射，MDC 返回登录测试结果 |
| POST | `/api/settings/discover` | 自动识别地址：`{"manager":"transmission"|"qbittorrent"|"mdc","lan_host":当前页面主机}`；返回找到的 URL 或未找到原因 |
| GET | `/api/library` | 当前媒体库快照 |
| GET | `/api/progress` | 所有播放记录（也随媒体项 `progress` 字段返回） |
| GET | `/api/progress/<id>` | 单个视频的播放记录 |
| POST | `/api/progress/<id>` | 保存播放位置：`{"position":秒数,"duration":秒数,"finished":false}` |
| GET | `/api/events` | SSE：媒体库快照与监听状态更新（页面实时刷新） |
| POST | `/api/scan` | 立即重新读取，等待完成后返回快照 |
| GET | `/api/item/<id>` | 单个媒体项（含 `subtitles` 字幕轨道） |
| GET | `/api/subtitle/<id>/<track>` | 字幕 WebVTT；网页播放器和 iOS 播放器用此接口加载外挂或内嵌文本字幕 |
| GET | `/api/poster/<id>` | 海报（必要时提取内嵌封面 / 截帧） |
| GET | `/api/backdrop/<id>` | 独立背景图（如有） |
| GET | `/api/stream/<id>` | 原始视频流，支持 Range |
| POST | `/api/play/<id>` | 创建播放：`{"mode":"auto|direct|transcode|gpu|software","quality":"auto|original|1080|720|480","start":秒数,"vod":true}`；`vod` 仅由原生 iOS 播放器使用，返回带 `window_end` 的 VOD HLS；网页端不传 `vod`，保持 EVENT HLS |
| POST | `/api/session/<session>/stop` | 停止一个 HLS 转码会话 |
| POST | `/api/item/<id>/delete` | 删除实际视频文件并向上清理空文件夹；`Content-Type: application/json`，请求体 `{"confirm":true,"delete_source":false}`；`delete_source:true` 时仅对硬链接媒体尝试删除对应 Transmission / qBittorrent 种子及源文件；返回删除结果和最新媒体库快照 |
| GET | `/hls/<session>/<file>` | HLS 播放列表 / 分片 |
| POST | `/api/update` | 检查并应用 GitHub 上的最新代码；请求头 `X-Update-Token` 必须匹配 `LVIDEO_UPDATE_TOKEN` |

## 已知限制

- 没有在线刮削（TMDB / 豆瓣等），不下载远程海报；
- 转码输出音频统一为 AAC 立体声；HDR 暂未做色调映射，HDR 视频转码后颜色可能偏淡；
- 转码播放时跳到当前 HLS 会话起点之前需要重新启动 FFmpeg，因此会有短暂缓冲；`start` 的精度受关键帧和封装影响；
- 没有用户系统；只适合在可信局域网内自用；
- Blu-ray ISO 只能通过 FFmpeg/libbluray 读取未加密的主播放列表，不能使用原画直连；带 AACS/BD+ 保护、DVD-Video ISO、UHD 原盘和菜单导航不支持；
- inotify 的 watch 数量有系统上限；如果目录树过大导致无法监听，状态面板会提示并切到备用轮询；
- 暂未打包为 FNOS 应用中心安装包或系统服务，需要手动运行或自行配置守护进程。
