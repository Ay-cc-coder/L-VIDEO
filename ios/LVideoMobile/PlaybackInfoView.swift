import SwiftUI

struct PlaybackInfoView: View {
    @ObservedObject var model: PlayerModel
    @Environment(\.presentationMode) private var presentationMode

    var body: some View {
        NavigationView {
            List {
                Section(header: Text("播放")) {
                    if let response = model.response {
                        if response.kind == "direct" {
                            infoRow("播放方式", "原画直连")
                            infoRow("解码方式", "AVPlayer 直连（\(codecLabel(model.item.video?.codec))）")
                            infoRow("输出规格", model.item.media?.container ?? "原始文件")
                            infoRow("硬件加速", "AVPlayer（iPhone 本地解码）")
                        } else {
                            infoRow("播放方式", "HLS 转码")
                            infoRow("转码方式", response.decoder ?? methodLabel(response.method))
                            infoRow("客户端解码", "AVPlayer（iPhone 本地解码）")
                            infoRow("输出规格", "H.264 · \(qualityDimensions(response.quality) ?? "未知")")
                            infoRow("硬件加速", response.hardware == true ? "是" : "否")
                            infoRow("当前画质", qualityLabel(model.quality))
                            if let session = response.session {
                                infoRow("HLS 会话", session)
                            }
                            infoRow("回退", response.fallback == true ? "是" : "否")
                        }
                        if let note = response.note, !note.isEmpty {
                            infoRow("提示", note)
                        }
                    } else {
                        infoRow("状态", "正在准备播放…")
                    }
                }

                Section(header: Text("源文件")) {
                    infoRow("封装", model.item.media?.container ?? "未知")
                    infoRow("视频", videoSummary)
                    infoRow("音频", audioSummary)
                    infoRow("时长", model.item.durationText)
                    infoRow("文件大小", formatFileSize(model.item.media?.size) ?? "未知")
                    if let path = model.item.relativePath, !path.isEmpty {
                        infoRow("路径", path)
                    }
                }
            }
            .listStyle(InsetGroupedListStyle())
            .navigationTitle("播放信息")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("完成") {
                        presentationMode.wrappedValue.dismiss()
                    }
                }
            }
        }
        .navigationViewStyle(StackNavigationViewStyle())
    }

    private func infoRow(_ label: String, _ value: String) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Text(label)
                .font(.footnote)
                .foregroundColor(.secondary)
            Spacer(minLength: 12)
            Text(value)
                .font(.footnote)
                .foregroundColor(.primary)
                .multilineTextAlignment(.trailing)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private var videoSummary: String {
        var parts: [String] = []
        if let codec = model.item.video?.codec { parts.append(codecLabel(codec)) }
        if let profile = model.item.video?.profile, !profile.isEmpty { parts.append(profile) }
        if let resolution = model.item.resolutionText { parts.append(resolution) }
        if let fps = formatFPS(model.item.video?.fps) { parts.append(fps) }
        if let depth = model.item.video?.bitDepth { parts.append("\(depth)-bit") }
        if let hdr = model.item.video?.hdr, !hdr.isEmpty { parts.append(hdr) }
        return parts.isEmpty ? "未知" : parts.joined(separator: " · ")
    }

    private var audioSummary: String {
        guard model.item.audio != nil else { return "无音轨" }
        var parts: [String] = []
        if let codec = model.item.audio?.codec { parts.append(audioLabel(codec)) }
        if let channels = channelsLabel(model.item.audio) { parts.append(channels) }
        if let bitrate = formatBitrate(model.item.audio?.bitRate) { parts.append(bitrate) }
        return parts.isEmpty ? "未知" : parts.joined(separator: " · ")
    }
}
