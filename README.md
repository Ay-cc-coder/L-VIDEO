# L-VIDEO

自用媒体库和播放器：WebUI + 原生 iOS 客户端，支持 **影视 / 动漫 / 漫画** 三大分类、服务端转码播放、三处联动删除、动漫硬链接入库与电视剧式连续播放、漫画 ZIP/PDF 解压与上下滑动阅读。

## 功能简述

- 影视/动漫/漫画三大分类；WebUI 顶部切换，iOS App 底部 Dock 切换。
- 视频支持服务端 GPU/CPU 转码、窗口播放、播放记录续播、字幕与字幕记忆、拖动手势微调。
- iOS 播放窗口改成渐进 EVENT HLS：首个分片就绪即可开始播放，后续分片和下一窗口在后台生成；窗口接近末尾才预取下一段，避免并发转码拖慢首屏；拖动时已生成范围直接跳转，未生成时只重建目标位置窗口。
- WebUI 与 App 列表分页：影视/动漫/漫画每页 20 张卡片，“继续播放”最多显示 10 个封面，只加载当前页图片。WebUI 漫画封面改为 420px 缩略图，显著减少流量；WebUI 漫画阅读器修正了懒加载图片被隐藏后不触发加载的问题。
- 标题翻译：对含日文假名的标题/剧名/系列名按需调用 Google 免费翻译接口翻译成中文并缓存；只翻译可见页面，不修改文件名/路径/硬链接，漫画图片内的文字暂不翻译。
- 解码策略：所有播放默认先尝试原始文件直连；浏览器或 AVPlayer 不支持该封装/编码时自动切回 CPU 核显 VAAPI 转码。自动转码固定只使用 VAAPI（Intel/AMD）；NVIDIA（CUDA/NVDEC/NVENC）与 QSV 不再参与检测和转码，普通视频不再自动回退 CPU。带旋转元数据的视频仍用软件校正方向；显式 `software` 仅保留作排障。服务端会校验首个 HLS 分片的音频和起始时间，避免生成浏览器和 iOS 无法播放的坏流。
- 三方监控：外部删除种子任务、源文件或库内硬链接任意一处后，下一轮轻量检查会同步清理其余两处；默认每 5 分钟检查，完整映射每 30 分钟或库变化时刷新。
- 动漫入库：`/media/download/成人动漫`（宿主 `/vol1/1000/media/download/成人动漫`）硬链接到 `/media/cartoon`，保留目录树，只硬链接视频和字幕；预览、测试、废案、无主题片段等自动忽略，旧的测试/预览硬链接会在再次“入库整理”时清理。在 WebUI 点击“入库整理”。
- 动漫系列：同一文件夹下的多个视频自动识别为一部电视剧，以系列卡片显示（文件夹标题为剧名），点开可查看剧集并从第 1 集连续播放；WebUI 和 iOS 均支持自动播放下一集、全部播完后标记看完。
- 漫画入库：`/media/download/成人漫画` 中的 ZIP/CBZ 会先硬链接到 `/media/comics/_archives`，再解压图片页面；PDF 直接链接。支持竖屏上下滑动阅读。入库整理在后台运行，关闭窗口不会中断；大型漫画库首次解压可能较久。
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

打开 `http://服务器 IP:18888/`，右上角“设置”填写下载器/MDC 地址并开启联动删除。

说明：

- `/vol1/1000/media` 挂载为容器内 `/media`（可写），影视库仍挂载为 `/library`；动漫和漫画分别整理到 `/vol1/1000/media/cartoon`、`/vol1/1000/media/comics`。下载源、动漫、漫画必须在同一个 `/media` 挂载内，否则跨挂载点硬链接会失败。
- 启动时会自动创建 `/vol1/1000/media/cartoon` 和 `/vol1/1000/media/comics`；当前 L-VIDEO 以 `PUID/PGID` 写入媒体父目录，需有权限。
- 没有 NVIDIA 显卡时在 `.env` 设置 `LVIDEO_NVIDIA_RUNTIME=runc`；Intel/AMD 使用 `/dev/dri`。
- FNOS 只有应用商店 NVIDIA 驱动、没有 nvidia-container-toolkit 时，使用仓库里的完整单文件 `docker-compose.fnos-nvidia-full.yml`；它使用 `runc`、宿主机 NVIDIA 用户态库和 `/dev/nvidia-caps`，不依赖 `.env`。使用前把其中 `./lvideo`、`./mdc` 和 `MDC_PASSWORD` 改成你的实际值。
- 主 compose + FNOS overlay 的用法仍然保留：`docker compose -f docker-compose.yml -f docker-compose.fnos-nvidia.yml up -d --build --force-recreate lvideo`。
- Compose 里的 MDC 是可选配套服务；`MDC_PASSWORD` 必须设置。
- 旧的 `LVIDEO_SOURCE_MOUNT=/source` 已不再使用；新版 compose 固定使用 `/media`，无需手动修改 `.env` 中的该变量。
- 首次启动后等待约 5 分钟建立三方监控基线，再依赖自动删除。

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

如需 GPU 硬解，按显卡类型增加 `--gpus all` 或挂载 `/dev/dri`；容器内仍可正常使用 CPU 转码。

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

GPU 硬解需要当前用户能访问 `/dev/dri`（NVIDIA 还需要驱动与 `/dev/nvidia*`）；否则自动回退 CPU。下载器地址、MDC、联动删除都在 WebUI 设置页配置，不需要编辑 `.env`。

## 更新

- Docker Compose：`docker compose up -d --build`
- Linux 直接运行：`git pull` 后执行 `./service.sh restart ...`
- 当前服务版本：`0.19.7`
- iOS 客户端：使用 GitHub Releases 中最新 `ios-v0.5.3` 的未签名 IPA，通过 TrollStore/AppSync/Filza 等安装；App 内左上角齿轮修改服务器地址。
