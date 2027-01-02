import SwiftUI
import Foundation
import UIKit
import Combine

struct LibraryView: View {
    @StateObject private var store: LibraryStore
    @StateObject private var mangaStore: MangaStore
    @StateObject private var pendingStore: PendingDeletionStore
    @State private var query = ""
    @State private var selectedCategory: String?
    @State private var detailItem: MediaItem?
    @State private var selectedSeries: AnimeSeries?
    @State private var deleteCandidate: MediaItem?
    @State private var showSettings = false
    @State private var showPendingDeletions = false
    @State private var refreshTimer: Timer?
    @State private var selectedSection: LibrarySection = .film
    @ObservedObject private var translations = TitleTranslationStore.shared
    @State private var filmPage = 1
    @State private var animePage = 1
    /// 漫画页的翻页状态在 MangaTabView 内；父视图用递增令牌通知它回到第 1 页。
    @State private var mangaPageResetToken = 0

    private let columns = [
        GridItem(.adaptive(minimum: 148), spacing: 16, alignment: .top)
    ]

    init() {
        let library = LibraryStore()
        _store = StateObject(wrappedValue: library)
        // 漫画与视频共用同一个 APIClient，切换服务器地址后两边同时生效。
        _mangaStore = StateObject(wrappedValue: MangaStore(client: library.client))
        _pendingStore = StateObject(wrappedValue: PendingDeletionStore(client: library.client))
    }

    private var trimmedQuery: String {
        query.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private var isSearching: Bool {
        !trimmedQuery.isEmpty
    }

    /// 当前“影视 / 动漫”大类下的视频；旧的“按文件夹分类”筛选在这之后进行。
    private var visibleVideoItems: [MediaItem] {
        guard let mediaCategory = selectedSection.mediaCategory else { return [] }
        return store.items.filter { $0.mediaCategory == mediaCategory }
    }

    private var continueItems: [MediaItem] {
        visibleVideoItems
            .filter { $0.resumableProgress != nil }
            .sorted {
                ($0.resumableProgress?.updatedAt ?? 0) > ($1.resumableProgress?.updatedAt ?? 0)
            }
    }

    /// “继续播放”横向列表只实例化前 10 个封面与标题。
    private var continuePreviewItems: [MediaItem] {
        Array(continueItems.prefix(AppPagination.continueLimit))
    }

    private var filteredItems: [MediaItem] {
        var items = visibleVideoItems
        // 动漫页用系列卡片取代文件夹分类条，selectedCategory 只用于影视页。
        if selectedSection == .film, let selectedCategory = selectedCategory {
            items = items.filter { $0.categoryName == selectedCategory }
        }
        guard !trimmedQuery.isEmpty else { return items }
        return items.filter { itemMatchesQuery($0) }
    }

    private func itemMatchesQuery(_ item: MediaItem) -> Bool {
        var fields = [
            item.displayTitle,
            item.filename,
            item.originalTitle ?? "",
            item.seriesTitle ?? "",
            item.episodeCode ?? "",
            // 原文始终参与搜索；已经拿到译文的标题也参与匹配。
            translations.translated(item.displayTitle),
            translations.translated(item.originalTitle ?? ""),
            translations.translated(item.seriesTitle ?? "")
        ]
        if item.isAnime {
            // 动漫额外匹配系列名/系列目录，便于直接搜索一个系列。
            fields.append(item.animeSeriesTitle ?? "")
            fields.append(item.animeSeriesPath ?? "")
            fields.append(item.categoryName)
            fields.append(translations.translated(item.animeSeriesTitle ?? ""))
        }
        return fields.contains { $0.localizedCaseInsensitiveContains(trimmedQuery) }
    }

    /// 动漫页按系列分组。分组基于当前标签页的全部可见动漫，搜索只负责筛选要显示的系列；
    /// 与 Web 端一致，搜索命中系列中的任意一集时仍展示完整的系列卡片。
    private var animeGroups: [AnimeSeries] {
        AnimeSeriesGrouper.group(visibleVideoItems)
    }

    private var visibleAnimeSeries: [AnimeSeries] {
        guard selectedSection == .anime else { return [] }
        guard isSearching else { return animeGroups }
        let matchedIDs = Set(filteredItems.map { $0.id })
        return animeGroups.filter { group in
            if group.episodes.contains(where: { matchedIDs.contains($0.id) }) {
                return true
            }
            // 兼容旧服务端缺少 animeSeriesTitle 的情况：系列名同样参与搜索
            // （原文与已缓存的译文）。
            if group.title.localizedCaseInsensitiveContains(trimmedQuery) {
                return true
            }
            return translations.translated(group.title)
                .localizedCaseInsensitiveContains(trimmedQuery)
        }
    }

    // MARK: - 客户端分页

    private var filmPageCount: Int {
        AppPagination.pageCount(total: filteredItems.count)
    }

    private var currentFilmPage: Int {
        min(max(1, filmPage), filmPageCount)
    }

    private var filmPageItems: [MediaItem] {
        let page = currentFilmPage
        let start = (page - 1) * AppPagination.pageSize
        guard start < filteredItems.count else { return [] }
        let end = min(start + AppPagination.pageSize, filteredItems.count)
        return Array(filteredItems[start..<end])
    }

    /// 当前页媒体卡片标题（只取当前页，便于批量翻译）。
    private var filmPageSignature: String {
        "\(currentFilmPage)#" + filmPageItems
            .map { "\($0.id)|\($0.displayTitle)" }
            .joined(separator: "\u{1E}")
    }

    private var animePageCount: Int {
        AppPagination.pageCount(total: visibleAnimeSeries.count)
    }

    private var currentAnimePage: Int {
        min(max(1, animePage), animePageCount)
    }

    private var animePageSeries: [AnimeSeries] {
        let page = currentAnimePage
        let start = (page - 1) * AppPagination.pageSize
        guard start < visibleAnimeSeries.count else { return [] }
        let end = min(start + AppPagination.pageSize, visibleAnimeSeries.count)
        return Array(visibleAnimeSeries[start..<end])
    }

    /// 当前页动漫卡片上实际显示的标题：单集卡片用视频标题，系列卡片用系列名。
    private var animePageSignature: String {
        let entries = animePageSeries.map { series -> String in
            if series.episodes.count == 1, let item = series.episodes.first {
                return "\(series.id)|\(item.displayTitle)"
            }
            return "\(series.id)|\(series.title)"
        }
        return "\(currentAnimePage)#" + entries.joined(separator: "\u{1E}")
    }

    private var continueSignature: String {
        continuePreviewItems
            .map { "\($0.id)|\($0.displayTitle)" }
            .joined(separator: "\u{1E}")
    }

    private func requestFilmTranslations() {
        translations.request(filmPageItems.map { $0.displayTitle }, client: store.client)
    }

    private func requestAnimeTranslations() {
        var texts: [String] = []
        for series in animePageSeries {
            if series.episodes.count == 1, let item = series.episodes.first {
                texts.append(item.displayTitle)
            } else {
                texts.append(series.title)
            }
        }
        translations.request(texts, client: store.client)
    }

    private func requestContinueTranslations() {
        translations.request(continuePreviewItems.map { $0.displayTitle }, client: store.client)
    }

    private var emptyFilteredMessage: String {
        if isSearching {
            return selectedSection == .anime ? "没有匹配的动漫" : "没有匹配的视频"
        }
        if selectedSection == .anime {
            return "还没有动漫视频"
        }
        if let selectedCategory = selectedCategory {
            return "「\(selectedCategory)」里还没有\(selectedSection.rawValue)视频"
        }
        return "还没有\(selectedSection.rawValue)视频"
    }

    private var categories: [MediaCategory] {
        var counts: [String: Int] = [:]
        for item in visibleVideoItems {
            counts[item.categoryName, default: 0] += 1
        }
        return counts.map { MediaCategory(name: $0.key, count: $0.value) }
            .sorted {
                if $0.count != $1.count { return $0.count > $1.count }
                return $0.name.localizedCompare($1.name) == .orderedAscending
            }
    }

    var body: some View {
        NavigationView {
            ZStack {
                Color(UIColor.systemGroupedBackground).ignoresSafeArea()
                VStack(spacing: 0) {
                    topHeader
                    if pendingStore.pendingCount > 0 {
                        PendingDeletionBanner(count: pendingStore.pendingCount) {
                            pendingStore.loadPending()
                            showPendingDeletions = true
                        }
                    }
                    if selectedSection == .manga {
                        MangaTabView(store: mangaStore, resetToken: mangaPageResetToken)
                    } else {
                        videoTab
                    }
                    bottomDock
                }
            }
            .navigationBarHidden(true)
            .onAppear {
                if store.items.isEmpty {
                    store.load()
                }
                pendingStore.refreshSummary()
                startAutoRefresh()
            }
            .onDisappear {
                refreshTimer?.invalidate()
                refreshTimer = nil
            }
            .onReceive(NotificationCenter.default.publisher(for: UIApplication.willEnterForegroundNotification)) { _ in
                store.silentRefresh()
                pendingStore.refreshSummary()
            }
            .onChange(of: query) { _ in
                // 搜索词变化后回到第 1 页。
                filmPage = 1
                animePage = 1
            }
            .onChange(of: selectedCategory) { _ in
                filmPage = 1
            }
            .onChange(of: filmPageCount) { count in
                if filmPage > count { filmPage = max(1, count) }
            }
            .onChange(of: animePageCount) { count in
                if animePage > count { animePage = max(1, count) }
            }
            .onChange(of: store.revision) { _ in
                // 服务端数据确实变化（新视频/新扫描结果）时回到第 1 页；
                // 内容未变的定时静默刷新不会打断当前页。
                filmPage = 1
                animePage = 1
            }
            .onChange(of: store.serverURLString) { _ in
                // 切换服务器等于换了整套数据：清空旧译文并回到第 1 页。
                translations.reset()
                filmPage = 1
                animePage = 1
                mangaPageResetToken += 1
                mangaStore.resetForServerChange()
                pendingStore.resetForServerChange()
                pendingStore.refreshSummary()
                if selectedSection == .manga {
                    mangaStore.load()
                }
            }
            .sheet(item: $detailItem) { item in
                DetailView(item: item, store: store)
            }
            .sheet(item: $selectedSeries) { series in
                SeriesDetailView(store: store, seriesKey: series.id, fallback: series)
            }
            .sheet(isPresented: $showSettings) {
                ServerSettingsView(store: store)
            }
            .sheet(isPresented: $showPendingDeletions, onDismiss: {
                pendingStore.refreshSummary()
            }) {
                PendingDeletionView(store: pendingStore)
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

    private var videoTab: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if !isSearching && !continueItems.isEmpty {
                    continueSection
                }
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

    private var topHeader: some View {
        HStack(spacing: 12) {
            Button {
                showSettings = true
            } label: {
                Image(systemName: "gearshape")
                    .frame(width: 32, height: 32)
            }
            .accessibilityLabel("服务器设置")

            Spacer()

            Text("L-VIDEO")
                .font(.headline)
                .foregroundColor(.primary)

            Spacer()

            Button {
                if selectedSection == .manga {
                    mangaPageResetToken += 1
                    mangaStore.refresh()
                } else {
                    filmPage = 1
                    animePage = 1
                    store.refresh()
                }
            } label: {
                Image(systemName: "arrow.clockwise")
                    .frame(width: 32, height: 32)
            }
            .disabled(selectedSection == .manga ? mangaStore.isLoading : store.isLoading)
            .accessibilityLabel(selectedSection == .manga ? "刷新漫画库" : "刷新媒体库")
        }
        .padding(.horizontal, 16)
        .padding(.top, 6)
        .padding(.bottom, 10)
        .background(Color(UIColor.systemGroupedBackground))
    }

    private var bottomDock: some View {
        HStack(spacing: 0) {
            ForEach(LibrarySection.allCases) { section in
                Button {
                    selectSection(section)
                } label: {
                    VStack(spacing: 4) {
                        Image(systemName: section.iconName)
                            .font(.system(size: 19, weight: .semibold))
                        Text(section.rawValue)
                            .font(.caption.weight(selectedSection == section ? .bold : .medium))
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.top, 9)
                    .padding(.bottom, 7)
                    .foregroundColor(selectedSection == section ? Color.accentColor : Color.secondary)
                    .contentShape(Rectangle())
                }
                .buttonStyle(PlainButtonStyle())
                .accessibilityLabel(section.rawValue)
                .accessibility(addTraits: selectedSection == section ? [.isSelected] : [])
            }
        }
        .background(
            Color(UIColor.systemBackground)
                .ignoresSafeArea(edges: .bottom)
        )
        .overlay(
            Rectangle()
                .fill(Color.primary.opacity(0.08))
                .frame(height: 0.5),
            alignment: .top
        )
    }

    private func selectSection(_ section: LibrarySection) {
        guard selectedSection != section else { return }
        selectedSection = section
        // 切换大类时清掉上一个标签页的搜索词和文件夹筛选，避免出现莫名的空列表。
        selectedCategory = nil
        query = ""
        filmPage = 1
        animePage = 1
        if section == .manga {
            mangaPageResetToken += 1
            mangaStore.loadIfNeeded()
        }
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

    private var continueSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Text("继续播放")
                    .font(.title3.weight(.bold))
                Spacer()
                Text("左右滑动")
                    .font(.caption)
                    .foregroundColor(.secondary)
            }
            ScrollView(.horizontal, showsIndicators: false) {
                LazyHStack(alignment: .top, spacing: 12) {
                    ForEach(continuePreviewItems) { item in
                        ContinueCard(
                            item: item,
                            imageURL: store.absoluteURL(item.backdropUrl) ?? store.absoluteURL(item.posterUrl),
                            onPlay: { play(item) }
                        )
                    }
                }
                .padding(.vertical, 1)
            }
        }
        .onAppear { requestContinueTranslations() }
        .onChange(of: continueSignature) { _ in requestContinueTranslations() }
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
        } else {
            mediaHeader
            if selectedSection == .film {
                categoryBar
            }
            if selectedSection == .anime {
                animeLibraryContent
            } else {
                filmLibraryContent
            }
        }
    }

    @ViewBuilder
    private var filmLibraryContent: some View {
        if filteredItems.isEmpty {
            noResultsView
        } else {
            PaginationBar(
                page: currentFilmPage,
                pageCount: filmPageCount,
                onPrevious: { filmPage = max(1, currentFilmPage - 1) },
                onNext: { filmPage = min(filmPageCount, currentFilmPage + 1) }
            )
            LazyVGrid(columns: columns, spacing: 22) {
                ForEach(filmPageItems) { item in
                    MediaCard(
                        item: item,
                        posterURL: store.absoluteURL(item.posterUrl),
                        onPlay: { play(item) },
                        onDetail: { detailItem = item },
                        onDelete: { deleteCandidate = item }
                    )
                }
            }
            .onAppear { requestFilmTranslations() }
            .onChange(of: filmPageSignature) { _ in requestFilmTranslations() }
            PaginationBar(
                page: currentFilmPage,
                pageCount: filmPageCount,
                onPrevious: { filmPage = max(1, currentFilmPage - 1) },
                onNext: { filmPage = min(filmPageCount, currentFilmPage + 1) }
            )
        }
    }

    @ViewBuilder
    private var animeLibraryContent: some View {
        if visibleAnimeSeries.isEmpty {
            noResultsView
        } else {
            PaginationBar(
                page: currentAnimePage,
                pageCount: animePageCount,
                onPrevious: { animePage = max(1, currentAnimePage - 1) },
                onNext: { animePage = min(animePageCount, currentAnimePage + 1) }
            )
            LazyVGrid(columns: columns, spacing: 22) {
                ForEach(animePageSeries) { series in
                    if series.episodes.count == 1, let item = series.episodes.first {
                        // 单集系列仍然保持普通视频卡片，不额外增加一层系列页。
                        MediaCard(
                            item: item,
                            posterURL: store.absoluteURL(item.posterUrl),
                            onPlay: { play(item) },
                            onDetail: { detailItem = item },
                            onDelete: { deleteCandidate = item }
                        )
                    } else {
                        AnimeSeriesCard(
                            series: series,
                            posterURL: store.absoluteURL(series.posterURLPath),
                            onOpen: { selectedSeries = series },
                            onPlay: { playSeries(series, from: 0) },
                            onDetail: {
                                if let first = series.episodes.first {
                                    detailItem = first
                                }
                            }
                        )
                    }
                }
            }
            .onAppear { requestAnimeTranslations() }
            .onChange(of: animePageSignature) { _ in requestAnimeTranslations() }
            PaginationBar(
                page: currentAnimePage,
                pageCount: animePageCount,
                onPrevious: { animePage = max(1, currentAnimePage - 1) },
                onNext: { animePage = min(animePageCount, currentAnimePage + 1) }
            )
        }
    }

    private var noResultsView: some View {
        VStack(spacing: 8) {
            Image(systemName: "magnifyingglass")
                .font(.system(size: 30))
                .foregroundColor(.secondary)
            Text(emptyFilteredMessage)
                .font(.headline)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 60)
    }

    private var mediaHeader: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(isSearching ? "搜索结果" : "媒体库")
                .font(.title3.weight(.bold))
            Spacer()
            if store.isLoading {
                ProgressView()
            } else {
                Text(mediaCountText)
                    .font(.footnote)
                    .foregroundColor(.secondary)
            }
        }
    }

    private var mediaCountText: String {
        if selectedSection == .anime {
            let total = visibleAnimeSeries.reduce(0) { $0 + $1.count }
            return "共 \(total) 个视频"
        }
        return "共 \(filteredItems.count) 个视频"
    }

    private var categoryBar: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                categoryChip(
                    title: "全部",
                    count: visibleVideoItems.count,
                    active: selectedCategory == nil
                ) {
                    selectedCategory = nil
                }
                ForEach(categories) { category in
                    categoryChip(
                        title: category.name,
                        count: category.count,
                        active: selectedCategory == category.name
                    ) {
                        selectedCategory = selectedCategory == category.name ? nil : category.name
                    }
                }
            }
            .padding(.vertical, 1)
        }
    }

    private func categoryChip(
        title: String,
        count: Int,
        active: Bool,
        action: @escaping () -> Void
    ) -> some View {
        Button(action: action) {
            HStack(spacing: 4) {
                Text(title)
                Text("\(count)")
                    .font(.caption2.weight(.semibold))
                    .opacity(0.75)
            }
            .font(.caption.weight(.semibold))
            .foregroundColor(active ? .white : .primary)
            .lineLimit(1)
            .padding(.horizontal, 12)
            .padding(.vertical, 7)
            .background(active ? Color.accentColor : Color(UIColor.secondarySystemBackground))
            .clipShape(Capsule())
        }
        .buttonStyle(PlainButtonStyle())
        .accessibilityLabel("\(title)，\(count) 个视频")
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
        PlaybackLauncher.play(item, client: store.client) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
                store.refresh()
            }
        }
    }

    /// 从系列页/系列卡片直接起播，后续剧集自动排队。
    private func playSeries(_ series: AnimeSeries, from index: Int) {
        let episodes = series.episodes
        guard index >= 0, index < episodes.count else { return }
        let selected = episodes[index]
        let playableEpisodes = episodes.filter { $0.isPlayable }
        guard !playableEpisodes.isEmpty else {
            store.errorMessage = "没有可播放的剧集"
            return
        }
        // 指定的那一集无法识别时，从第一集可播放的剧集开始，避免系列卡片播放无响应。
        let startIndex = playableEpisodes.firstIndex(where: { $0.id == selected.id }) ?? 0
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
            if case .failure(let error) = result {
                store.errorMessage = error.localizedDescription
            }
        }
    }

    private func startAutoRefresh() {
        guard refreshTimer == nil else { return }
        let timer = Timer(timeInterval: 20, repeats: true) { _ in
            store.silentRefresh()
            pendingStore.refreshSummary()
        }
        RunLoop.main.add(timer, forMode: .common)
        refreshTimer = timer
    }
}

private struct MediaCategory: Identifiable {
    let name: String
    let count: Int

    var id: String { name }
}

/// 底部切换栏的三个大类。
private enum LibrarySection: String, CaseIterable, Identifiable {
    case film = "影视"
    case anime = "动漫"
    case manga = "漫画"

    var id: String { rawValue }

    var iconName: String {
        switch self {
        case .film: return "film.fill"
        case .anime: return "tv.fill"
        case .manga: return "book.fill"
        }
    }

    /// 影视 / 动漫对应服务端 item.category；“漫画”不是视频分类。
    var mediaCategory: String? {
        switch self {
        case .film: return "影视"
        case .anime: return "动漫"
        case .manga: return nil
        }
    }
}

private struct ContinueCard: View {
    let item: MediaItem
    let imageURL: URL?
    let onPlay: () -> Void
    @ObservedObject private var translations = TitleTranslationStore.shared

    private let width: CGFloat = 220
    private let imageHeight: CGFloat = 124

    var body: some View {
        Button(action: onPlay) {
            VStack(alignment: .leading, spacing: 8) {
                ZStack(alignment: .bottom) {
                    Color.clear
                        .frame(width: width, height: imageHeight)
                        .overlay(
                            RemoteImage(url: imageURL)
                                .frame(maxWidth: .infinity, maxHeight: .infinity)
                        )
                        .clipped()
                    LinearGradient(
                        gradient: Gradient(colors: [.clear, .black.opacity(0.55)]),
                        startPoint: .center,
                        endPoint: .bottom
                    )
                    .frame(height: 50)
                    GeometryReader { proxy in
                        ZStack(alignment: .leading) {
                            Capsule()
                                .fill(Color.white.opacity(0.28))
                            Capsule()
                                .fill(Color.accentColor)
                                .frame(width: max(4, proxy.size.width * item.resumeFraction))
                        }
                    }
                    .frame(height: 4)
                    .padding(.horizontal, 10)
                    .padding(.bottom, 10)
                }
                .frame(width: width, height: imageHeight)
                .clipShape(RoundedRectangle(cornerRadius: 12))

                Text(translations.translated(item.displayTitle))
                    .font(.subheadline.weight(.semibold))
                    .foregroundColor(.primary)
                    .lineLimit(2)
                    .multilineTextAlignment(.leading)
                    .frame(width: width, alignment: .leading)

                if let progress = item.resumableProgress {
                    Text(progressSummary(progress))
                        .font(.caption)
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                        .frame(width: width, alignment: .leading)
                }
            }
            .frame(width: width, alignment: .leading)
        }
        .buttonStyle(PlainButtonStyle())
    }

    private func progressSummary(_ progress: PlaybackProgress) -> String {
        if let remaining = item.resumeRemaining {
            return "已看 \(formatDuration(progress.position)) · 剩余 \(formatDuration(remaining))"
        }
        return "已看 \(formatDuration(progress.position))"
    }
}

private struct MediaCard: View {
    let item: MediaItem
    let posterURL: URL?
    let onPlay: () -> Void
    let onDetail: () -> Void
    let onDelete: () -> Void
    @ObservedObject private var translations = TitleTranslationStore.shared

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            poster
            Button(action: onPlay) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(translations.translated(item.displayTitle))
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
                    if item.resumableProgress != nil {
                        ProgressView(value: item.resumeFraction)
                            .progressViewStyle(LinearProgressViewStyle(tint: Color.accentColor))
                            .frame(height: 3)
                            .padding(.top, 1)
                            .accessibilityLabel("继续观看进度")
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .buttonStyle(PlainButtonStyle())
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var poster: some View {
        ZStack(alignment: .bottomTrailing) {
            Button(action: onPlay) {
                Color.clear
                    .aspectRatio(2.0 / 3.0, contentMode: .fit)
                    .overlay(
                        RemoteImage(url: posterURL)
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    )
                    .clipped()
                    .overlay(resolutionBadge, alignment: .topLeading)
                    .overlay(formatBadge, alignment: .bottomLeading)
                    .clipShape(RoundedRectangle(cornerRadius: 14))
            }
            .buttonStyle(PlainButtonStyle())
            .frame(maxWidth: .infinity)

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
        .frame(maxWidth: .infinity)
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
