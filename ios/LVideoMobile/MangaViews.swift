import SwiftUI
import UIKit
import Combine

/// “漫画”标签页：服务端 /api/manga 返回的漫画列表。
struct MangaTabView: View {
    @ObservedObject var store: MangaStore
    let resetToken: Int
    @State private var readerItem: MangaItem?
    @ObservedObject private var translations = TitleTranslationStore.shared
    @State private var page = 1

    private let columns = [
        GridItem(.adaptive(minimum: 136), spacing: 14, alignment: .top)
    ]

    private var pageCount: Int {
        AppPagination.pageCount(total: store.items.count)
    }

    private var currentPage: Int {
        min(max(1, page), pageCount)
    }

    private var pageItems: [MangaItem] {
        let start = (currentPage - 1) * AppPagination.pageSize
        guard start < store.items.count else { return [] }
        let end = min(start + AppPagination.pageSize, store.items.count)
        return Array(store.items[start..<end])
    }

    private var pageTitleSignature: String {
        let entries = pageItems
            .map { "\($0.id)|\($0.displayTitle)|\($0.seriesTitle)" }
            .joined(separator: "\u{1E}")
        return "\(currentPage)#" + entries
    }

    /// 只翻译当前页漫画卡片上可见的标题与系列名。
    private func requestPageTranslations() {
        var texts: [String] = []
        for item in pageItems {
            texts.append(item.displayTitle)
            if !item.seriesTitle.isEmpty {
                texts.append(item.seriesTitle)
            }
        }
        translations.request(texts, client: store.client)
    }

    private func clampPage() {
        let count = AppPagination.pageCount(total: store.items.count)
        page = min(max(1, page), count)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                header
                if let error = store.errorMessage {
                    errorBanner(error)
                }
                content
            }
            .padding(.horizontal, 16)
            .padding(.top, 8)
            .padding(.bottom, 28)
        }
        .onAppear {
            store.loadIfNeeded()
        }
        .onChange(of: resetToken) { _ in
            page = 1
        }
        .onChange(of: store.items.count) { _ in
            clampPage()
        }
        .onChange(of: store.revision) { _ in
            // 服务端漫画库内容变化后回到第 1 页。
            page = 1
        }
        .onReceive(NotificationCenter.default.publisher(for: UIApplication.willEnterForegroundNotification)) { _ in
            store.refresh()
        }
        .fullScreenCover(item: $readerItem) { item in
            MangaReaderView(item: item, client: store.client)
        }
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline) {
            Text("漫画库")
                .font(.title3.weight(.bold))
            Spacer()
            if store.isLoading {
                ProgressView()
            } else {
                Text("共 \(store.items.count) 部")
                    .font(.footnote)
                    .foregroundColor(.secondary)
            }
        }
    }

    @ViewBuilder
    private var content: some View {
        if store.isLoading && store.items.isEmpty {
            VStack(spacing: 12) {
                ProgressView()
                Text("正在读取漫画库…")
                    .font(.footnote)
                    .foregroundColor(.secondary)
            }
            .frame(maxWidth: .infinity)
            .padding(.top, 80)
        } else if store.items.isEmpty {
            VStack(spacing: 12) {
                Image(systemName: "book")
                    .font(.system(size: 38))
                    .foregroundColor(.secondary)
                Text("漫画库为空")
                    .font(.headline)
                Text("确认服务器已提供漫画接口，并且漫画目录中有可读取的图片或 PDF。")
                    .font(.footnote)
                    .foregroundColor(.secondary)
                    .multilineTextAlignment(.center)
                Button("重新读取") {
                    store.load()
                }
            }
            .frame(maxWidth: .infinity)
            .padding(.top, 60)
        } else {
            PaginationBar(
                page: currentPage,
                pageCount: pageCount,
                onPrevious: { page = max(1, currentPage - 1) },
                onNext: { page = min(pageCount, currentPage + 1) }
            )
            LazyVGrid(columns: columns, spacing: 18) {
                ForEach(pageItems) { item in
                    MangaCard(
                        item: item,
                        coverURL: coverURL(for: item),
                        onOpen: { readerItem = item }
                    )
                }
            }
            .onAppear { requestPageTranslations() }
            .onChange(of: pageTitleSignature) { _ in requestPageTranslations() }
            PaginationBar(
                page: currentPage,
                pageCount: pageCount,
                onPrevious: { page = max(1, currentPage - 1) },
                onNext: { page = min(pageCount, currentPage + 1) }
            )
        }
    }

    private func coverURL(for item: MangaItem) -> URL? {
        if let url = store.client.resolveURL(item.coverUrl) {
            return url
        }
        // 服务端没有返回封面时，退回第一页作为封面。
        guard item.pageCountValue > 0 else { return nil }
        let escaped = item.id.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? item.id
        return store.client.resolveURL("/api/manga/\(escaped)/page/0")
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
}

private struct MangaCard: View {
    let item: MangaItem
    let coverURL: URL?
    let onOpen: () -> Void
    @ObservedObject private var translations = TitleTranslationStore.shared

    var body: some View {
        Button(action: onOpen) {
            VStack(alignment: .leading, spacing: 7) {
                Color.clear
                    .aspectRatio(2.0 / 3.0, contentMode: .fit)
                    .overlay(
                        RemoteImage(url: coverURL)
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    )
                    .clipped()
                    .overlay(formatBadge, alignment: .bottomLeading)
                    .clipShape(RoundedRectangle(cornerRadius: 12))

                Text(translations.translated(item.displayTitle))
                    .font(.subheadline.weight(.semibold))
                    .foregroundColor(.primary)
                    .lineLimit(2)
                    .multilineTextAlignment(.leading)
                    .frame(maxWidth: .infinity, alignment: .leading)

                if !item.seriesTitle.isEmpty {
                    Text(translations.translated(item.seriesTitle))
                        .font(.caption2)
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }

                Text(item.pageCountValue > 0 ? "共 \(item.pageCountValue) 页" : "页数未知")
                    .font(.caption2)
                    .foregroundColor(.secondary)
                    .lineLimit(1)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .buttonStyle(PlainButtonStyle())
        .accessibilityLabel("\(item.displayTitle)，\(item.pageCountValue > 0 ? "共 \(item.pageCountValue) 页" : "页数未知")")
    }

    @ViewBuilder
    private var formatBadge: some View {
        if item.isPDF {
            Text("PDF")
                .font(.system(size: 8, weight: .bold))
                .foregroundColor(.white)
                .padding(.horizontal, 5)
                .padding(.vertical, 2)
                .background(Color.black.opacity(0.55))
                .cornerRadius(5)
                .padding(8)
        }
    }
}

/// 纵向滚动漫画阅读器：整页原图、等宽铺满、懒加载。
struct MangaReaderView: View {
    let item: MangaItem
    let client: APIClient

    @Environment(\.presentationMode) private var presentationMode
    @ObservedObject private var translations = TitleTranslationStore.shared
    @State private var detail: MangaDetail?
    @State private var isLoading = true
    @State private var errorMessage: String?

    private var pages: [MangaPage] {
        if let pages = detail?.pages, !pages.isEmpty {
            return pages
        }
        // 详情缺少 pages 时用页数回退到 /api/manga/{id}/page/{index}。
        let count = max(0, detail?.pageCount ?? item.pageCountValue)
        guard count > 0 else { return [] }
        return (0..<count).map { MangaPage(index: $0, url: nil) }
    }

    var body: some View {
        NavigationView {
            ZStack {
                Color.white.ignoresSafeArea()
                content
            }
            .navigationTitle(translations.translated(item.displayTitle))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button("关闭") {
                        presentationMode.wrappedValue.dismiss()
                    }
                }
                ToolbarItem(placement: .navigationBarTrailing) {
                    if !pages.isEmpty {
                        Text("共 \(pages.count) 页")
                            .font(.footnote)
                            .foregroundColor(.secondary)
                    }
                }
            }
        }
        .navigationViewStyle(StackNavigationViewStyle())
        .onAppear {
            translations.request([item.displayTitle], client: client)
            load()
        }
        .onDisappear {
            MangaImageLoader.shared.clearCache()
        }
    }

    @ViewBuilder
    private var content: some View {
        if pages.isEmpty {
            if isLoading {
                VStack(spacing: 12) {
                    ProgressView()
                    Text("正在读取漫画页面…")
                        .font(.footnote)
                        .foregroundColor(.secondary)
                }
            } else if let error = errorMessage {
                VStack(spacing: 12) {
                    Image(systemName: "exclamationmark.triangle")
                        .font(.system(size: 34))
                        .foregroundColor(.secondary)
                    Text(error)
                        .font(.footnote)
                        .foregroundColor(.secondary)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 24)
                    Button("重试") {
                        load()
                    }
                }
            } else {
                VStack(spacing: 12) {
                    Image(systemName: "book")
                        .font(.system(size: 34))
                        .foregroundColor(.secondary)
                    Text("没有可显示的漫画页面")
                        .font(.headline)
                }
            }
        } else {
            ScrollView {
                LazyVStack(spacing: 0) {
                    ForEach(Array(pages.enumerated()), id: \.offset) { index, page in
                        MangaPageView(
                            pageNumber: index + 1,
                            url: pageURL(for: page, fallbackIndex: index)
                        )
                    }
                }
                .frame(maxWidth: .infinity)
            }
        }
    }

    private func pageURL(for page: MangaPage, fallbackIndex: Int) -> URL? {
        if let url = client.resolveURL(page.url) {
            return url
        }
        let index = page.index ?? fallbackIndex
        let escaped = item.id.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? item.id
        return client.resolveURL("/api/manga/\(escaped)/page/\(index)")
    }

    private func load() {
        errorMessage = nil
        isLoading = true
        client.mangaDetail(id: item.id) { result in
            isLoading = false
            switch result {
            case .success(let value):
                detail = value
                errorMessage = nil
            case .failure(let error):
                errorMessage = error.localizedDescription
            }
        }
    }
}

private struct MangaPageView: View {
    let pageNumber: Int
    let url: URL?

    @State private var image: UIImage?
    @State private var isLoading = false
    @State private var failed = false

    var body: some View {
        Group {
            if let image = image {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: .infinity)
                    .background(Color.white)
            } else if failed {
                failurePlaceholder
            } else {
                loadingPlaceholder
            }
        }
        .frame(maxWidth: .infinity)
        .onAppear {
            load()
        }
        .onChange(of: url) { _ in
            // 详情返回真实页地址后，若与回退地址不同则重新加载该页。
            image = nil
            failed = false
            isLoading = false
            load()
        }
    }

    private var loadingPlaceholder: some View {
        ZStack {
            Color(UIColor.systemGray6)
            VStack(spacing: 8) {
                ProgressView()
                Text("正在加载第 \(pageNumber) 页…")
                    .font(.footnote)
                    .foregroundColor(.secondary)
            }
        }
        .aspectRatio(2.0 / 3.0, contentMode: .fit)
        .frame(maxWidth: .infinity)
    }

    private var failurePlaceholder: some View {
        ZStack {
            Color(UIColor.systemGray6)
            VStack(spacing: 10) {
                Image(systemName: "exclamationmark.triangle")
                    .font(.system(size: 26))
                    .foregroundColor(.secondary)
                Text("第 \(pageNumber) 页加载失败")
                    .font(.footnote)
                    .foregroundColor(.secondary)
                Button("重试") {
                    load(force: true)
                }
            }
        }
        .aspectRatio(2.0 / 3.0, contentMode: .fit)
        .frame(maxWidth: .infinity)
    }

    private func load(force: Bool = false) {
        guard let url = url else {
            isLoading = false
            failed = true
            return
        }
        if !force {
            if image != nil || isLoading {
                return
            }
            if let cached = MangaImageLoader.shared.cachedImage(for: url) {
                image = cached
                isLoading = false
                failed = false
                return
            }
        }
        isLoading = true
        failed = false
        image = nil
        MangaImageLoader.shared.load(url: url) { loaded in
            guard self.url == url else { return }
            self.isLoading = false
            if let loaded = loaded {
                self.image = loaded
                self.failed = false
            } else {
                self.image = nil
                self.failed = true
            }
        }
    }
}
