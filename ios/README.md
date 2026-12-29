# L-VIDEO iOS 客户端

这是给越狱 iPhone 使用的原生 L-VIDEO 客户端，直接调用 L-VIDEO 服务器 API，不再使用 WebView。

## 功能

- 原生卡片式媒体库，读取 `/api/library`，支持搜索、手动刷新和后台定时刷新；
- 顶部“继续播放”横向列表，按最近播放排序，可直接继续观看；
- 底部 Dock 切换影视/动漫/漫画三大类；影视/动漫支持按文件夹分类筛选；
- 海报和背景图后台预取、下采样缓存，卡片固定宽高比，滚动时不会因图片加载而撑破或重排；
- 原生详情页，展示海报、背景图、简介、编码、音频、文件大小和路径；
- 原生 AVPlayer 播放器，不使用系统默认全屏播放器；
- 播放器打开会自动读取服务器上的播放记录并续播，播放中每 5 秒及暂停/退出时回写播放位置；
- 媒体库限定竖屏；退出播放器时强制恢复竖屏；导航栏不透明，内容不会从标题和按钮下方透出；
- 播放器内置播放 / 暂停、进度条、静音、画质切换和播放信息；
- 播放时顶部标题栏和底部细进度条一起自动隐藏，轻点画面显示；左右滑动画面采用非线性拖动（小幅按秒、大幅按分钟），拖动时显示目标时间和总时长；首段使用 60 秒短 VOD 窗口以加快开播，后续窗口在后台预取；
- 双击画面暂停 / 继续播放；
- 自动加载服务器字幕（MDC 外挂 SRT / ASS / SSA / VTT 或内嵌文本字幕），默认自动选择中文字幕；每个视频会记住上次的字幕开关和轨道选择；
- 播放器右下角字幕菜单可关闭 / 切换字幕，并可把字幕提前或延后 0.1 / 0.5 秒；
- 长按画面进入 2 倍速快进，松手恢复原速；
- 全屏播放时再次点全屏按钮恢复竖屏并继续播放；
- 全屏按钮会主动强制横屏，不依赖手机自动旋转或关闭方向锁定；
- 默认始终请求服务器转码（HLS），可在设置里关闭；服务器负责读取 / 转码 / 分片，手机会用 AVPlayer 本地解码 H.264/AAC；
- 卡片菜单提供播放、查看详情、删除；删除会调用服务器确认接口；
- 漫画标签页支持封面网格、纵向懒加载阅读器、原图清晰显示；
- 支持设置服务器地址，默认 `http://192.168.5.221:18888/`；
- 支持直接播放和 HLS 转码两种服务器播放方式（“始终由服务器转码”开关控制）；
- 目标系统 iOS 14.0 及以上，仅 iPhone。

## 播放记录

播放位置保存在服务器缓存目录的 `playback.json`，网页端和 App 共用同一份记录。App 打开视频时会先向服务器读取最新位置；播放器退出或进入后台时会保存当前位置。

## 构建

App 源码在 `LVideoMobile/`，Xcode 工程由 `XcodeGen` 生成。GitHub Actions 工作流 `.github/workflows/ios-ipa.yml` 会自动构建未签名 IPA 并发布到 GitHub Releases。

本地 macOS 构建：

```bash
cd ios
xcodegen generate
xcodebuild \
  -project LVideoMobile.xcodeproj \
  -scheme LVideoMobile \
  -configuration Release \
  -sdk iphoneos \
  -destination 'generic/platform=iOS' \
  -derivedDataPath build \
  CODE_SIGNING_ALLOWED=NO \
  CODE_SIGNING_REQUIRED=NO \
  CODE_SIGN_IDENTITY=""
```

打包格式为：

```text
Payload/LVideoMobile.app
```

## 安装

这是未签名 IPA，适用于越狱设备。可使用支持安装未签名 IPA 的工具安装，例如 AppSync Unified + Filza，或设备上现有的其他越狱安装方式。

如果设备或安装器要求伪签名，可以自行对 `LVideoMobile.app/LVideoMobile` 执行 `ldid -S` 后重新打包；当前发布文件保持完全未签名。

## 注意

- 服务器地址可在 App 内左上角齿轮中修改，不需要重新安装；
- 需要手机与 L-VIDEO 服务器处于可访问的同一网络中；
- 首次连接局域网地址时，iOS 会请求“本地网络”权限，需要允许；
- 全屏横屏由 App 主动请求，不依赖系统的自动旋转开关。
