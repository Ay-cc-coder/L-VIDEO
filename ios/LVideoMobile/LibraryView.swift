import SwiftUI
import Foundation
import UIKit

struct LibraryView: View {
    @StateObject private var store = LibraryStore()
    @State private var query = ""
    @State private var detailItem: MediaItem?
    @State private var deleteCandidate: MediaItem?
    @State private var showSettings = false
    @State private var refreshTimer: Timer?

    private let columns = [
        GridItem(.adaptive(minimum: 148), spacing: 16, alignment: .top)
    ]

    private var filteredItems: [MediaItem] {
        let trimmed = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return store.items }
        return store.items.filter { item in
            let fields = [
                item.displayTitle,
                item.filename,
                item.originalTitle ?? "",
                item.seriesTitle ?? "",
                item.episodeCode ?? ""
            ]
            return fields.contains { $0.localizedCaseInsensitiveContains(trimmed) }
        }
    }

    var body: some View {
        NavigationView {
            ZStack {
                Color(UIColor.systemGroupedBackground).ignoresSafeArea()
                ScrollView {
                    VStack(alignment: .leading, spacing: 16) {
                        searchBar
                        if let error = store.errorMessage {
                            errorBanner(error)
                        }
                        libraryContent
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 8)
                    .padding(.bottom, 28)
                }
            }
            .navigationTitle("L-VIDEO")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button {
                        showSettings = true
                    } label: {
                        Image(systemName: "gearshape")
                    }
                    .accessibilityLabel("服务器设置")
                }
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button {
                        store.refresh()
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .disabled(store.isLoading)
                    .accessibilityLabel("刷新媒体库")
                }
            }
            .onAppear {
                if store.items.isEmpty {
                    store.load()
                }
                startAutoRefresh()
            }
            .onDisappear {
                refreshTimer?.invalidate()
                refreshTimer = nil
            }
            .sheet(item: $detailItem) { item in
                DetailView(item: item, store: store)
            }
            .sheet(isPresented: $showSettings) {
                ServerSettingsView(store: store)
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
        .navigationViewStyle(StackNavigationViewStyle())
        .accentColor(Color(red: 0.68, green: 0.47, blue: 0.10))
    }

    private var searchBar: some View {
        HStack(spacing: 8) {
            Image(systemName: "magnifyingglass")
                .foregroundColor(.secondary)
            TextField("搜索片名、剧名或文件名", text: $query)
                .textFieldStyle(PlainTextFieldStyle())
                .disableAutocorrection(true)
            if !query.isEmpty {
                Button {
                    query = ""
                } label: {
                    Image(systemName: "xmark.circle.fill")
                        .foregroundColor(.secondary)
                }
                .accessibilityLabel("清空搜索")
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 10)
        .background(Color(UIColor.secondarySystemBackground))
        .cornerRadius(12)
    }

    @ViewBuilder
    private var libraryContent: some View {
        if store.isLoading && store.items.isEmpty {
            VStack(spacing: 12) {
                ProgressView()
                Text("正在读取媒体库…")
                    .font(.footnote)
                    .foregroundColor(.secondary)
            }
            .frame(maxWidth: .infinity)
            .padding(.top, 80)
        } else if store.items.isEmpty {
            VStack(spacing: 12) {
                Image(systemName: "film")
                    .font(.system(size: 38))
                    .foregroundColor(.secondary)
                Text("媒体库为空")
                    .font(.headline)
                Text("确认手机与服务器处于同一网络，并检查服务器地址。")
                    .font(.footnote)
                    .foregroundColor(.secondary)
                    .multilineTextAlignment(.center)
                Button("重新读取") {
                    store.load()
                }
            }
            .frame(maxWidth: .infinity)
            .padding(.top, 70)
        } else if filteredItems.isEmpty {
            VStack(spacing: 8) {
                Image(systemName: "magnifyingglass")
                    .font(.system(size: 30))
                    .foregroundColor(.secondary)
                Text("没有匹配的视频")
                    .font(.headline)
            }
            .frame(maxWidth: .infinity)
            .padding(.top, 70)
        } else {
            HStack {
                Text("共 \(filteredItems.count) 个视频")
                    .font(.footnote)
                    .foregroundColor(.secondary)
                Spacer()
                if store.isLoading {
                    ProgressView()
                }
            }
            LazyVGrid(columns: columns, spacing: 22) {
                ForEach(filteredItems) { item in
                    MediaCard(
                        item: item,
                        posterURL: store.absoluteURL(item.posterUrl),
                        onPlay: { play(item) },
                        onDetail: { detailItem = item },
                        onDelete: { deleteCandidate = item }
                    )
                }
            }
        }
    }

    private func errorBanner(_ message: String) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundColor(.orange)
            Text(message)
                .font(.footnote)
                .foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Spacer()
            Button {
                store.clearError()
            } label: {
                Image(systemName: "xmark")
                    .font(.footnote.weight(.semibold))
                    .foregroundColor(.secondary)
            }
            .accessibilityLabel("关闭提示")
        }
        .padding(10)
        .background(Color.orange.opacity(0.12))
        .cornerRadius(10)
    }

    private func play(_ item: MediaItem) {
        guard item.isPlayable else {
            store.errorMessage = "该文件无法识别视频流"
            return
        }
        PlaybackLauncher.play(item, client: store.client)
    }

    private func delete(_ item: MediaItem) {
        store.delete(item) { result in
            if case .failure(let error) = result {
                store.errorMessage = error.localizedDescription
            }
        }
    }

    private func startAutoRefresh() {
        guard refreshTimer == nil else { return }
        let timer = Timer(timeInterval: 20, repeats: true) { _ in
            store.silentRefresh()
        }
        RunLoop.main.add(timer, forMode: .common)
        refreshTimer = timer
    }
}

private struct MediaCard: View {
    let item: MediaItem
    let posterURL: URL?
    let onPlay: () -> Void
    let onDetail: () -> Void
    let onDelete: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            poster
            Button(action: onPlay) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(item.displayTitle)
                        .font(.subheadline.weight(.semibold))
                        .foregroundColor(.primary)
                        .lineLimit(2)
                        .multilineTextAlignment(.leading)
                    if !item.metaLine.isEmpty {
                        Text(item.metaLine)
                            .font(.caption)
                            .foregroundColor(.secondary)
                            .lineLimit(1)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .buttonStyle(PlainButtonStyle())
        }
    }

    private var poster: some View {
        ZStack(alignment: .bottomTrailing) {
            Button(action: onPlay) {
                RemoteImage(url: posterURL)
                    .aspectRatio(2.0 / 3.0, contentMode: .fit)
                    .overlay(resolutionBadge, alignment: .topLeading)
                    .overlay(formatBadge, alignment: .bottomLeading)
                    .clipShape(RoundedRectangle(cornerRadius: 14))
            }
            .buttonStyle(PlainButtonStyle())

            Menu {
                Button {
                    onPlay()
                } label: {
                    Label("播放", systemImage: "play.fill")
                }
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
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundColor(.white)
                    .frame(width: 30, height: 30)
                    .background(Color.black.opacity(0.62))
                    .clipShape(RoundedRectangle(cornerRadius: 9))
            }
            .padding(8)
            .accessibilityLabel("更多操作：\(item.displayTitle)")
        }
    }

    @ViewBuilder
    private var resolutionBadge: some View {
        if let resolution = item.resolutionText {
            Text(resolution)
                .font(.system(size: 9, weight: .bold))
                .foregroundColor(.white)
                .padding(.horizontal, 6)
                .padding(.vertical, 3)
                .background(Color.black.opacity(0.62))
                .cornerRadius(6)
                .padding(8)
        }
    }

    @ViewBuilder
    private var formatBadge: some View {
        if let format = item.media?.container, !format.isEmpty {
            Text(format.uppercased())
                .font(.system(size: 8, weight: .bold))
                .foregroundColor(.white.opacity(0.85))
                .padding(.horizontal, 5)
                .padding(.vertical, 2)
                .background(Color.black.opacity(0.5))
                .cornerRadius(5)
                .padding(8)
        }
    }
}
