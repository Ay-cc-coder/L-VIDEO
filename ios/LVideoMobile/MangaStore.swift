import Foundation
import Combine

final class MangaStore: ObservableObject {
    @Published private(set) var items: [MangaItem] = []
    /// 服务端漫画库修订号，仅在内容变化时递增。
    @Published private(set) var revision: Int?
    @Published private(set) var isLoading = false
    @Published var errorMessage: String?

    let client: APIClient
    private var loadSequence = 0
    private var hasLoaded = false

    init(client: APIClient) {
        self.client = client
    }

    func loadIfNeeded() {
        guard !hasLoaded, !isLoading else { return }
        load()
    }

    func load(showSpinner: Bool = true) {
        loadSequence += 1
        let sequence = loadSequence
        if showSpinner {
            isLoading = true
            if items.isEmpty {
                errorMessage = nil
            }
        }
        client.mangaLibrary { [weak self] result in
            guard let self = self, sequence == self.loadSequence else { return }
            self.isLoading = false
            switch result {
            case .success(let response):
                self.items = response.items ?? []
                self.revision = response.revision
                self.errorMessage = nil
                self.hasLoaded = true
            case .failure(let error):
                self.errorMessage = error.localizedDescription
            }
        }
    }

    func refresh() {
        load(showSpinner: items.isEmpty)
    }

    func clearError() {
        errorMessage = nil
    }

    /// 切换服务器后清空旧服务器返回的漫画，等漫画页重新出现时再读取。
    func resetForServerChange() {
        loadSequence += 1
        items = []
        revision = nil
        errorMessage = nil
        isLoading = false
        hasLoaded = false
    }
}
