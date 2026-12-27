# L-VIDEO iOS 客户端

这是给越狱 iPhone 使用的 L-VIDEO 客户端，基于 `WKWebView` 加载 L-VIDEO 服务器的网页界面，并补充了原生服务器地址设置。

## 功能

- 启动后默认打开 `http://192.168.5.221:18888/`；
- 右上角「服务器」可修改并保存服务器地址；
- 左上角刷新按钮会从源站重新加载页面；
- 打开播放器时自动隐藏原生导航栏，关闭播放器后恢复；
- 允许局域网 HTTP 连接，并声明了本地网络权限；
- 使用原画 / HLS 播放时直接复用 L-VIDEO 网页播放器，iOS 会自动使用系统 HLS 播放；
- 当前目标系统为 iOS 13.0 及以上，仅 iPhone。注意：L-VIDEO 网页界面使用了 `<dialog>`、`aspect-ratio` 等较新的 WebKit 特性，完整功能建议 iOS 15.4 及以上；较老系统上部分网页功能可能不可用。

## 构建

App 源码在 `LVideoMobile/`，Xcode 工程由 `XcodeGen` 生成。GitHub Actions 工作流 `.github/workflows/ios-ipa.yml` 会自动构建未签名 IPA 并发布到 GitHub Releases。

本地 macOS 构建：

```bash
brew install xcodegen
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

## 注意事项

- 这是 WebView 客户端，因此媒体库、卡片菜单、播放器信息和 ISO 原盘播放等功能都直接来自 L-VIDEO 网页端；
- 需要手机与 L-VIDEO 服务器处于可访问的同一网络中；
- 服务器地址可在 App 内随时修改，不需要重新安装。
