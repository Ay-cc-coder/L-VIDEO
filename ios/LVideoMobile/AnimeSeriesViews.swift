import SwiftUI
import Foundation
import UIKit

/// 动漫标签页中的系列卡片。与 MediaCard 保持相同的海报 + 标题布局，
/// 但展示系列名、总集数与已看进度；点击打开系列剧集列表。
struct AnimeSeriesCard: View {
    let series: AnimeSeries
    let posterURL: URL?
    let onOpen: () -> Void
    let onPlay: () -> Void
    let onDetail: () -> Void
    @ObservedObject private var translations = TitleTranslationStore.shared

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            poster
            Button(action: onOpen) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(translations.translated(series.title))
                        .font(.subheadline.weight(.semibold))
                        .foregroundColor(.primary)
                        .lineLimit(2)
                        .multilineTextAlignment(.leading)
                    Text(series.progressText)
                        .font(.caption)
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                        .minimumScaleFactor(0.78)
                    if series.progressFraction > 0 {
                        ProgressView(value: series.progressFraction)
                            .progressViewStyle(LinearProgressViewStyle(tint: Color.accentColor))
                            .frame(height: 3)
                            .padding(.top, 1)
                            .accessibilityLabel("系列观看进度")
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .buttonStyle(PlainButtonStyle())
            .accessibilityLabel("打开系列 \(series.title)，共 \(series.count) 集")
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var poster: some View {
        ZStack(alignment: .bottomTrailing) {
            Button(action: onOpen) {
                Color.clear
                    .aspectRatio(2.0 / 3.0, contentMode: .fit)
                    .overlay(
                        RemoteImage(url: posterURL)
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    )
                    .clipped()
                    .overlay(episodeBadge, alignment: .topLeading)
                    .clipShape(RoundedRectangle(cornerRadius: 14))
            }
            .buttonStyle(PlainButtonStyle())
            .frame(maxWidth: .infinity)

            Menu {
                Button {
                    onPlay()
                } label: {
                    Label("从第 1 集开始播放", systemImage: "play.fill")
                }
                Button {
                    onDetail()
                } label: {
                    Label("查看详情", systemImage: "info.circle")
                }
            } label: {
                Image(systemName: "ellipsis")
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundColor(.white)
                    .frame(width: 30, height: 30)
                    .background(Color.black.opacity(0.62))
                    .clipShape(RoundedRectangle(cornerRadius: 9))
            }
            .padding(8)
            .accessibilityLabel("更多操作：\(series.title)")
        }
        .frame(maxWidth: .infinity)
    }

    private var episodeBadge: some View {
        Text("\(series.count) 集")
            .font(.system(size: 10, weight: .bold))
            .foregroundColor(.white)
            .padding(.horizontal, 6)
            .padding(.vertical, 3)
            .background(Color.black.opacity(0.62))
            .cornerRadius(6)
            .padding(8)
    }
}

/// 系列详情：按自然集数顺序列出剧集，提供“从第 1 集开始播放”，
/// 点击任意一集可从该集开始并把后续剧集加入播放队列。
struct SeriesDetailView: View {
    @ObservedObject var store: LibraryStore
    let seriesKey: String
    let fallback: AnimeSeries
    @Environment(\.presentationMode) private var presentationMode
    @ObservedObject private var translations = TitleTranslationStore.shared
    @State private var detailItem: MediaItem?
    @State private var deleteCandidate: MediaItem?
    @State private var playErrorMessage: String?

    /// 每次刷新都从最新媒体库重建系列，播放返回后可以直接看到最新观看进度。
    /// 旧服务端数据可能先按文件夹回退分组、随后才补齐 anime_series_key，因此
    /// 找不到原 key 时再用剧集 id 反查所属系列，避免系列页停留在旧快照上。
    private var series: AnimeSeries {
        let groups = AnimeSeriesGrouper.group(store.items)
        if let exact = groups.first(where: { $0.id == seriesKey }) {
            return exact
        }
        let fallbackIDs = Set(fallback.episodes.map { $0.id })
        if let matched = groups.first(where: { group in
            group.episodes.contains { fallbackIDs.contains($0.id) }
        }) {
            return matched
        }
        return fallback
    }

    private var translatedTitle: String {
        translations.translated(series.title)
    }

    private var translationSignature: String {
        let episodes = series.episodes
            .map { "\($0.id)|\($0.displayTitle)" }
            .joined(separator: "\u{1E}")
        return "\(series.title)#" + episodes
    }

    /// 当前打开的这个系列：系列名与全部剧集标题都在页面上可见。
    private func requestTranslations() {
        var texts = [series.title]
        texts.append(contentsOf: series.episodes.map { $0.displayTitle })
        translations.request(texts, client: store.client)
    }

    var body: some View {
        NavigationView {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    header
                    primaryAction
                    if let message = playErrorMessage {
                        notice(message, color: .orange)
                    }
                    episodesSection
                }
                .padding(16)
                .padding(.bottom, 24)
                .onAppear { requestTranslations() }
                .onChange(of: translationSignature) { _ in requestTranslations() }
            }
            .background(Color(UIColor.systemGroupedBackground).ignoresSafeArea())
            .navigationTitle("系列")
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
        .sheet(item: $detailItem) { item in
            DetailView(item: item, store: store)
        }
        .alert(item: $deleteCandidate) { item in
            Alert(
                title: Text("删除视频？"),
                message: Text("将永久删除「\(item.displayTitle)」，并清理因此变空的文件夹；同目录的 NFO、海报、字幕等其他文件不会删除。"),
                primaryButton: .destructive(Text("删除")) {
                    delete(item)
                },
                secondaryButton: .cancel(Text("取消"))
            )
        }
    }

    private var header: some View {
        ZStack(alignment: .bottomLeading) {
            RemoteImage(url: store.absoluteURL(series.backdropURLPath) ?? store.absoluteURL(series.posterURLPath))
                .frame(maxWidth: .infinity)
                .frame(height: 180)
                .clipped()
            LinearGradient(
                gradient: Gradient(colors: [.clear, .black.opacity(0.78)]),
                startPoint: .center,
                endPoint: .bottom
            )
            .frame(height: 120)
            VStack(alignment: .leading, spacing: 5) {
                Text(translatedTitle)
                    .font(.title2.bold())
                    .foregroundColor(.white)
                    .lineLimit(2)
                Text(series.detailMetaText)
                    .font(.footnote)
                    .foregroundColor(.white.opacity(0.86))
                    .lineLimit(1)
            }
            .padding(14)
        }
        .frame(height: 180)
        .clipShape(RoundedRectangle(cornerRadius: 16))
    }

    private var primaryAction: some View {
        Button {
            startPlaybackFromFirstPlayable()
        } label: {
            Label("从第 1 集开始播放", systemImage: "play.fill")
                .font(.headline)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 12)
        }
        .foregroundColor(.white)
        .background(hasPlayableEpisode ? Color.accentColor : Color.gray)
        .cornerRadius(12)
        .disabled(!hasPlayableEpisode)
    }

    private var hasPlayableEpisode: Bool {
        series.episodes.contains { $0.isPlayable }
    }

    private func startPlaybackFromFirstPlayable() {
        guard let index = series.episodes.firstIndex(where: { $0.isPlayable }) else {
            playErrorMessage = "没有可播放的剧集"
            return
        }
        startPlayback(from: index)
    }

    private var episodesSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Text("剧集")
                    .font(.headline)
                    .foregroundColor(.primary)
                Spacer()
                Text("\(series.watchedCount) / \(series.count) 集已看")
                    .font(.caption)
                    .foregroundColor(.secondary)
            }
            VStack(spacing: 0) {
                ForEach(series.episodes.indices, id: \.self) { index in
                    SeriesEpisodeRow(
                        episode: series.episodes[index],
                        number: series.episodes[index].animeEpisodeNumber ?? index + 1,
                        onPlay: { startPlayback(from: index) },
                        onDetail: { detailItem = series.episodes[index] },
                        onDelete: { deleteCandidate = series.episodes[index] }
                    )
                    if index < series.episodes.count - 1 {
                        Divider()
                            .padding(.leading, 54)
                    }
                }
            }
            .background(Color(UIColor.secondarySystemGroupedBackground))
            .cornerRadius(12)
        }
    }

    private func startPlayback(from index: Int) {
        let episodes = series.episodes
        guard index >= 0, index < episodes.count else { return }
        let selected = episodes[index]
        guard selected.isPlayable else {
            playErrorMessage = "该集无法播放：文件无法识别视频流"
            return
        }
        // 整个可播放系列都进入队列，但以点击的这一集为起点；后续只向后自动播放。
        let playableEpisodes = episodes.filter { $0.isPlayable }
        guard let startIndex = playableEpisodes.firstIndex(where: { $0.id == selected.id }) else {
            playErrorMessage = "没有可播放的剧集"
            return
        }
        playErrorMessage = nil
        PlaybackLauncher.playSeries(
            playableEpisodes,
            startIndex: startIndex,
            client: store.client,
            seriesTitle: series.title
        ) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
                store.refresh()
            }
        }
    }

    private func delete(_ item: MediaItem) {
        store.delete(item) { result in
            switch result {
            case .success:
                // 系列最后一集被删除后，系列页已经没有可展示内容，直接返回列表。
                let hasRemainingEpisode = series.episodes.contains { episode in
                    store.items.contains(where: { $0.id == episode.id })
                }
                if !hasRemainingEpisode {
                    presentationMode.wrappedValue.dismiss()
                }
            case .failure(let error):
                playErrorMessage = error.localizedDescription
            }
        }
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
}

private struct SeriesEpisodeRow: View {
    let episode: MediaItem
    let number: Int
    let onPlay: () -> Void
    let onDetail: () -> Void
    let onDelete: () -> Void
    @ObservedObject private var translations = TitleTranslationStore.shared

    private var isFinished: Bool { episode.isFinished }

    var body: some View {
        HStack(spacing: 6) {
            Button(action: onPlay) {
                HStack(spacing: 10) {
                    Text(String(format: "%02d", number))
                        .font(.system(size: 12, weight: .bold, design: .monospaced))
                        .foregroundColor(isFinished ? Color.secondary : Color.accentColor)
                        .frame(width: 32, height: 32)
                        .background(Color.accentColor.opacity(0.12))
                        .clipShape(RoundedRectangle(cornerRadius: 8))

                    VStack(alignment: .leading, spacing: 3) {
                        Text(translations.translated(episode.displayTitle))
                            .font(.subheadline.weight(.semibold))
                            .foregroundColor(.primary)
                            .lineLimit(2)
                            .multilineTextAlignment(.leading)
                        Text(metaText)
                            .font(.caption)
                            .foregroundColor(.secondary)
                            .lineLimit(1)
                    }
                    Spacer(minLength: 4)
                }
                .padding(.vertical, 9)
                .padding(.leading, 10)
                .contentShape(Rectangle())
            }
            .buttonStyle(PlainButtonStyle())

            if isFinished {
                Image(systemName: "checkmark.circle.fill")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundColor(.green)
                    .accessibilityLabel("已看完")
            }

            Menu {
                Button {
                    onDetail()
                } label: {
                    Label("查看详情", systemImage: "info.circle")
                }
                Divider()
                Button {
                    onDelete()
                } label: {
                    Label("删除", systemImage: "trash")
                        .foregroundColor(.red)
                }
            } label: {
                Image(systemName: "ellipsis")
                    .font(.system(size: 14, weight: .semibold))
                    .foregroundColor(.secondary)
                    .frame(width: 30, height: 36)
                    .contentShape(Rectangle())
            }
            .padding(.trailing, 4)
            .accessibilityLabel("更多操作：\(episode.displayTitle)")
        }
    }

    private var metaText: String {
        var parts: [String] = []
        if let duration = episode.media?.duration, duration > 0 {
            parts.append(formatDuration(duration))
        }
        if isFinished {
            parts.append("已看完")
        } else if let progress = episode.resumableProgress {
            parts.append("看到 \(formatDuration(progress.position))")
        } else {
            parts.append("未看")
        }
        return parts.joined(separator: " · ")
    }
}
