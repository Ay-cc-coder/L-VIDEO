# L-VIDEO

自用媒体库和播放器：WebUI + 原生 iOS 客户端，支持 **影视 / 动漫 / 漫画** 三大分类、服务端转码播放、检测缺失后由用户确认的延迟删除、动漫硬链接入库与电视剧式连续播放、漫画 ZIP/PDF 解压与上下滑动阅读。

## 功能简述

- 影视/动漫/漫画三大分类；WebUI 顶部切换，iOS App 底部 Dock 切换。
- 视频支持服务端 GPU/CPU 转码、窗口播放、播放记录续播、字幕与字幕记忆、拖动手势微调。
- iOS 播放改为单个持续增长的渐进 EVENT HLS 会话：首个分片就绪即可开始播放，后续分片在后台持续生成，不再每 60 秒切换窗口并重建播放器条目；拖动时已生成范围直接跳转，未生成时只重建目标位置会话。
- WebUI 与 App 列表分页：影视/动漫/漫画只渲染当前页，“继续播放”最多显示 10 个封面，只加载当前页图片。WebUI 按当前网格列数动态取整到整行（约 20 张；宽屏 11 列时每页 22 张），App 固定每页 20 项。WebUI 漫画封面改为 420px 缩略图，显著减少流量；WebUI 漫画阅读器修正了懒加载图片被隐藏后不触发加载的问题。
- 标题翻译：对含日文假名的标题/剧名/系列名按需调用 Google 免费翻译接口翻译成中文并缓存；只翻译可见页面，不修改文件名/路径/硬链接，漫画图片内的文字暂不翻译。
- 解码策略：WebUI 默认先尝试原始文件直连；iOS 客户端只对服务端确认可直接播放的文件请求原画直连，HEVC 10-bit、MKV、ISO 等不兼容格式直接由服务器转码（HLS）。直连加载后若检测不到可用视频轨，iOS 也会主动回退转码，避免“有声音没画面”；浏览器或 AVPlayer 不支持该封装/编码时同样自动切回转码。GPU 优先 NVIDIA（CUDA / NVDEC / NVENC，参考声册的 CUDA 镜像 + `gpus: all` 接入方式），启动失败时按 `cuda → cuda_sw → nvenc → cuda 重试 → VAAPI` 回退，也支持 Intel/AMD VAAPI；QSV 不参与检测。NVIDIA 检测会分别验证 NVDEC+NVENC、NVDEC 系统内存输出和 NVENC（CPU 解码）三条路径，VAAPI 会跳过 NVIDIA 的 DRM 节点并尝试 Intel iHD/i965。所有硬解都不可用或启动失败时最终回退 CPU 软件转码（显式 `gpu` 模式不会自动回退，显式 `software` 可直接强制 CPU）。带旋转元数据的视频用软件校正方向。服务端会校验首个 HLS 分片的音频和起始时间，避免生成浏览器和 iOS 无法播放的坏流。
- 三方监控：外部删除种子任务、源文件或库内硬链接任意一处后，下一轮轻量检查只会挂起并等待确认，不再自动删除；WebUI 和 iOS App 顶部会显示提示，点开可查看源文件、库内硬链接和种子任务状态，再选择“保留文件”或“确认删除”。qBittorrent 与 Transmission 之间迁移种子时按 info hash 识别为同一保种任务，不会误删文件，确认缺失前会重新拉取完整映射。默认每 5 分钟检查，完整映射每 30 分钟或库变化时刷新；要识别跨下载器迁移，需要在设置中同时填写两个下载器地址。
- 动漫入库：`/media/download/成人动漫`（宿主 `/vol1/1000/media/download/成人动漫`）硬链接到 `/media/cartoon`，保留目录树，只硬链接视频和字幕；预览、测试、废案、无主题片段等自动忽略，旧的测试/预览硬链接会在再次“入库整理”时清理。在 WebUI 点击“入库整理”。
- 动漫系列：同一文件夹下的多个视频自动识别为一部电视剧，以系列卡片显示（文件夹标题为剧名），点开可查看剧集并从第 1 集连续播放；WebUI 和 iOS 均支持自动播放下一集、全部播完后标记看完。
- 漫画入库：`/media/download/成人漫画` 中的 ZIP/CBZ 会先硬链接到 `/media/comics/_archives`，再解压图片页面；PDF 和图片目录直接硬链接。新文件写入稳定后会自动入库并刷新 WebUI 漫画列表，不再必须手动点击“入库整理”；手动整理仍可用于预览全库和处理冲突。支持竖屏上下滑动阅读；入库整理在后台运行，关闭窗口不会中断；大型漫画库已避免重复读取全部页面做 CRC 校验。
- iOS IPA 发布在 [GitHub Releases](https://github.com/Ay-cc-coder/L-VIDEO/releases)。

## Docker Compose 安装（推荐）

需要 Docker 24+ 和 Compose v2。

```bash
git clone https://github.com/Ay-cc-coder/L-VIDEO.git
cd L-VIDEO
cp .env.example .env
# 编辑 .env：至少确认 MEDIA_PARENT、LIBRARY_DIR、PUID/PGID、端口和 MDC_PASSWORD
docker compose up -d --build
```

打开 `http://服务器 IP:18888/`，右上角“设置”填写下载器/MDC 地址并开启联动删除；检测到缺失后服务端会先挂起并等待确认。

说明：

- `/vol1/1000/media` 挂载为容器内 `/media`（可写），影视库仍挂载为 `/library`；动漫和漫画分别整理到 `/vol1/1000/media/cartoon`、`/vol1/1000/media/comics`。下载源、动漫、漫画必须在同一个 `/media` 挂载内，否则跨挂载点硬链接会失败。
- 启动时会自动创建 `/vol1/1000/media/cartoon` 和 `/vol1/1000/media/comics`；当前 L-VIDEO 以 `PUID/PGID` 写入媒体父目录，需有权限。
- NVIDIA 硬解推荐使用与声册一致的 CUDA 镜像 + `gpus: all` 方式（需要已安装 NVIDIA Container Toolkit）：

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build --force-recreate lvideo
  ```

  该叠加配置会把镜像换成 `Dockerfile.cuda`（`nvidia/cuda:12.8.1-runtime-ubuntu24.04`，自带 ffmpeg 6.1 与 Intel media-driver 24.1），代码优先检测 NVIDIA，失败后再回退 VAAPI，硬解均不可用时回退 CPU。没有 NVIDIA 显卡时在 `.env` 设置 `LVIDEO_NVIDIA_RUNTIME=runc`；Intel/AMD 使用 `/dev/dri`。
- `docker-compose.gpu.yml` 只用于已安装 NVIDIA Container Toolkit 的主 compose；如果已经在用 `docker-compose.fnos-nvidia.yml` 或 `docker-compose.fnos-nvidia-full.yml` 手动挂载宿主机 NVIDIA 驱动库，不要再叠加 `docker-compose.gpu.yml`，避免重复注入驱动库。入口脚本检测到 toolkit 已注入驱动库时会自动跳过手动复制。
- FNOS 只有应用商店 NVIDIA 驱动、没有 nvidia-container-toolkit 时，使用仓库里的完整单文件 `docker-compose.fnos-nvidia-full.yml`；它使用 `runc`、宿主机 NVIDIA 用户态库和 `/dev/nvidia-caps`，不依赖 `.env`。使用前把其中 `./lvideo`、`./mdc` 和 `MDC_PASSWORD` 改成你的实际值。
- 主 compose + FNOS overlay 的用法仍然保留：`docker compose -f docker-compose.yml -f docker-compose.fnos-nvidia.yml up -d --build --force-recreate lvideo`。
- Compose 里的 MDC 是可选配套服务；`MDC_PASSWORD` 必须设置。
- 旧的 `LVIDEO_SOURCE_MOUNT=/source` 已不再使用；新版 compose 固定使用 `/media`，无需手动修改 `.env` 中的该变量。
- 首次启动后等待约 5 分钟建立三方监控基线；之后发现缺失会在 WebUI/App 顶部提示并等待用户确认，不会自动删除。

## 延迟删除（避免误删）

当种子任务、源文件或库内硬链接任意一处被外部删除时，服务端不会立即清理其余两处，而是把这一组文件标记为“待确认”：

- WebUI 在页面顶部显示警告条，iOS App 在媒体库顶部显示提示；即使切换影视、动漫、漫画标签也会保留。
- 点击提示进入“待确认删除”，逐项查看缺失的文件、正常/缺失/已变化的源文件与库内硬链接，以及每个下载器种子任务的存在状态。
- 选择“保留文件”只忽略本次缺失提醒，不删除任何文件；后续缺失状态发生变化时会再次提示。
- 选择“确认删除”会再次完整核对下载器映射和文件状态，然后删除剩余的源文件、库内硬链接并移除对应种子任务；如果文件已恢复或状态异常则不会删除。
- 种子任务在 qBittorrent 与 Transmission 之间迁移时按 info hash 识别为同一任务，不会因为旧下载器里的任务消失而进入待确认。

## Docker 单独安装

不运行 MDC 服务、只用 L-VIDEO 时：

```bash
git clone https://github.com/Ay-cc-coder/L-VIDEO.git
cd L-VIDEO
docker build -t l-video:local .
docker run -d --name lvideo --init --restart unless-stopped \
  -p 18888:18888 \
  -e PUID=1000 -e PGID=1000 \
  -e LVIDEO_SOURCE_MOUNT=/media \
  -e LVIDEO_ANIME_ROOT=/media/cartoon \
  -e LVIDEO_MANGA_ROOT=/media/comics \
  -v /vol1/1000/media/library:/library \
  -v /vol1/1000/media:/media \
  -v "$PWD/lvideo":/config \
  l-video:local
```

NVIDIA 硬解可用 CUDA 镜像：`docker build -f Dockerfile.cuda -t l-video:cuda .`，运行时增加 `--gpus all`；Intel/AMD 使用 VAAPI 时挂载 `/dev/dri`。没有可用 GPU 时仍可直连播放，也可用显式 `software` 模式排障。

## Linux 直接安装

需要 Python 3.10+、ffmpeg；漫画 PDF 还需要 poppler-utils：

```bash
sudo apt-get update
sudo apt-get install -y python3 ffmpeg poppler-utils
git clone https://github.com/Ay-cc-coder/L-VIDEO.git
cd L-VIDEO
mkdir -p /vol1/1000/media/library /vol1/1000/media/cartoon /vol1/1000/media/comics
LVIDEO_SOURCE_MOUNT=/vol1/1000/media ./service.sh start \
  --root /vol1/1000/media/library \
  --cache-dir ./lvideo \
  --host 0.0.0.0 \
  --port 18888
```

然后访问 `http://服务器 IP:18888/`。停止/重启：

```bash
./service.sh status
./service.sh stop
LVIDEO_SOURCE_MOUNT=/vol1/1000/media ./service.sh restart --root /vol1/1000/media/library --cache-dir ./lvideo
```

GPU 硬解需要当前用户能访问 `/dev/dri`（NVIDIA 还需要驱动、`/dev/nvidia*` 与 NVENC/NVDEC 运行库）；没有可用 GPU 时仍可直连播放，显式 `software` 模式可用于排障。下载器地址、MDC、联动删除都在 WebUI 设置页配置，不需要编辑 `.env`。

## 更新

- Docker Compose：`docker compose up -d --build`
- Linux 直接运行：`git pull` 后执行 `./service.sh restart ...`
- 当前服务版本：`0.19.12`
- iOS 客户端：使用 GitHub Releases 中最新 `ios-v0.5.6` 的未签名 IPA，通过 TrollStore/AppSync/Filza 等安装；App 内左上角齿轮修改服务器地址。
