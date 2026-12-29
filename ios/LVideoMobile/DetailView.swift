import SwiftUI
import UIKit
import Foundation

struct DetailView: View {
    let item: MediaItem
    @ObservedObject var store: LibraryStore
    @Environment(\.presentationMode) private var presentationMode
    @ObservedObject private var translations = TitleTranslationStore.shared
    @State private var showDeleteConfirmation = false
    @State private var errorMessage: String?

    var body: some View {
        NavigationView {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    hero
                    identityRow
                    if !item.isPlayable {
                        notice("该文件无法识别视频流，无法播放。", color: .orange)
                    }
                    if let error = errorMessage {
                        notice(error, color: .red)
                    }
                    actions
                    if let overview = item.overview, !overview.isEmpty {
                        section("简介")
                        Text(overview)
                            .font(.body)
                            .foregroundColor(.primary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    technical
                    fileInfo
                }
                .padding(16)
                .padding(.bottom, 24)
            }
            .background(Color(UIColor.systemGroupedBackground).ignoresSafeArea())
            .navigationTitle("详情")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("完成") {
                        presentationMode.wrappedValue.dismiss()
                    }
                }
            }
            .alert(isPresented: $showDeleteConfirmation) {
                Alert(
                    title: Text("删除视频？"),
                    message: Text("将永久删除「\(item.displayTitle)」，并清理因此变空的文件夹；同目录的 NFO、海报、字幕等其他文件不会删除。"),
                    primaryButton: .destructive(Text("删除")) {
                        deleteItem()
                    },
                    secondaryButton: .cancel(Text("取消"))
                )
            }
        }
        .navigationViewStyle(StackNavigationViewStyle())
        .onAppear {
            translations.request([item.displayTitle], client: store.client)
        }
    }

    private var translatedTitle: String {
        translations.translated(item.displayTitle)
    }

    /// 展示译文时保留原名：优先展示 item.displayTitle 的原文，
    /// 没有译文时继续沿用原有的 originalTitle 展示逻辑。
    private var originalTitleLine: String? {
        if translatedTitle != item.displayTitle {
            return item.displayTitle
        }
        if let originalTitle = item.originalTitle,
           !originalTitle.isEmpty,
           originalTitle != translatedTitle {
            return originalTitle
        }
        return nil
    }

    private var hero: some View {
        ZStack(alignment: .bottomLeading) {
            RemoteImage(url: store.absoluteURL(item.backdropUrl) ?? store.absoluteURL(item.posterUrl))
                .frame(maxWidth: .infinity)
                .frame(height: 220)
                .clipped()
            LinearGradient(
                gradient: Gradient(colors: [.clear, .black.opacity(0.75)]),
                startPoint: .center,
                endPoint: .bottom
            )
            .frame(height: 130)
            VStack(alignment: .leading, spacing: 4) {
                Text(translatedTitle)
                    .font(.title2.bold())
                    .foregroundColor(.white)
                    .lineLimit(2)
                if let originalTitleLine = originalTitleLine {
                    Text(originalTitleLine)
                        .font(.footnote)
                        .foregroundColor(.white.opacity(0.8))
                        .lineLimit(1)
                }
            }
            .padding(14)
        }
        .frame(height: 220)
        .clipShape(RoundedRectangle(cornerRadius: 18))
    }

    private var identityRow: some View {
        HStack(alignment: .top, spacing: 14) {
            RemoteImage(url: store.absoluteURL(item.posterUrl))
                .frame(width: 96, height: 144)
                .clipped()
                .clipShape(RoundedRectangle(cornerRadius: 10))
            VStack(alignment: .leading, spacing: 7) {
                if let year = item.year {
                    Text(String(year))
                        .font(.subheadline.weight(.semibold))
                        .foregroundColor(.primary)
                }
                Text(item.metaLine.isEmpty ? item.filename : item.metaLine)
                    .font(.footnote)
                    .foregroundColor(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                if let rating = item.rating {
                    Text(String(format: "评分 %.1f", rating))
                        .font(.footnote)
                        .foregroundColor(.secondary)
                }
                if let genres = item.genres, !genres.isEmpty {
                    Text(genres.joined(separator: " / "))
                        .font(.footnote)
                        .foregroundColor(.secondary)
                }
                if item.hardlinked == true {
                    Text("硬链接文件 · 链接数 \(item.linkCount ?? 2)")
                        .font(.footnote)
                        .foregroundColor(.secondary)
                }
            }
            Spacer(minLength: 0)
        }
    }

    private var actions: some View {
        VStack(spacing: 10) {
            Button {
                PlaybackLauncher.play(item, client: store.client) {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
                        store.refresh()
                    }
                }
            } label: {
                Label("播放", systemImage: "play.fill")
                    .font(.headline)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 12)
            }
            .foregroundColor(.white)
            .background(item.isPlayable ? Color.accentColor : Color.gray)
            .cornerRadius(12)
            .disabled(!item.isPlayable)

            Button {
                showDeleteConfirmation = true
            } label: {
                Label("删除视频", systemImage: "trash")
                    .font(.headline)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 11)
            }
            .foregroundColor(.red)
            .background(Color.red.opacity(0.1))
            .cornerRadius(12)
        }
    }

    private var technical: some View {
        Group {
            section("技术信息")
            VStack(alignment: .leading, spacing: 8) {
                DetailRow(label: "封装", value: item.media?.container ?? "未知")
                DetailRow(label: "视频", value: videoSummary)
                DetailRow(label: "音频", value: audioSummary)
                DetailRow(label: "时长", value: item.durationText)
                DetailRow(label: "文件大小", value: formatFileSize(item.media?.size) ?? "未知")
                DetailRow(label: "视频码率", value: formatBitrate(item.media?.bitRate) ?? "未知")
            }
            .padding(12)
            .background(Color(UIColor.secondarySystemGroupedBackground))
            .cornerRadius(12)
        }
    }

    private var fileInfo: some View {
        Group {
            section("文件")
            VStack(alignment: .leading, spacing: 8) {
                DetailRow(label: "文件名", value: item.filename)
                if let path = item.relativePath, !path.isEmpty {
                    DetailRow(label: "相对路径", value: path)
                }
                if let source = item.metadataSource {
                    DetailRow(label: "元数据来源", value: source)
                }
                DetailRow(label: "直连兼容", value: item.canDirectPlay ? "是" : "否（失败自动转码）")
            }
            .padding(12)
            .background(Color(UIColor.secondarySystemGroupedBackground))
            .cornerRadius(12)
        }
    }

    private var videoSummary: String {
        var parts: [String] = []
        if let codec = item.video?.codec { parts.append(codecLabel(codec)) }
        if let profile = item.video?.profile, !profile.isEmpty { parts.append(profile) }
        if let resolution = item.resolutionText { parts.append(resolution) }
        if let fps = formatFPS(item.video?.fps) { parts.append(fps) }
        if let depth = item.video?.bitDepth { parts.append("\(depth)-bit") }
        if let hdr = item.video?.hdr, !hdr.isEmpty { parts.append(hdr) }
        return parts.isEmpty ? "未知" : parts.joined(separator: " · ")
    }

    private var audioSummary: String {
        guard item.audio != nil else { return "无音轨" }
        var parts: [String] = []
        if let codec = item.audio?.codec { parts.append(audioLabel(codec)) }
        if let channels = channelsLabel(item.audio) { parts.append(channels) }
        if let bitrate = formatBitrate(item.audio?.bitRate) { parts.append(bitrate) }
        return parts.isEmpty ? "未知" : parts.joined(separator: " · ")
    }

    private func section(_ title: String) -> some View {
        Text(title)
            .font(.headline)
            .foregroundColor(.primary)
    }

    private func notice(_ text: String, color: Color) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundColor(color)
            Text(text)
                .font(.footnote)
                .foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(color.opacity(0.1))
        .cornerRadius(10)
    }

    private func deleteItem() {
        store.delete(item) { result in
            switch result {
            case .success:
                presentationMode.wrappedValue.dismiss()
            case .failure(let error):
                errorMessage = error.localizedDescription
            }
        }
    }
}

private struct DetailRow: View {
    let label: String
    let value: String

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Text(label)
                .font(.footnote)
                .foregroundColor(.secondary)
                .frame(width: 78, alignment: .leading)
            Text(value)
                .font(.footnote)
                .foregroundColor(.primary)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
    }
}
