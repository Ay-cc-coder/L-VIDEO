import Foundation
import Combine

final class LibraryStore: ObservableObject {
    @Published private(set) var items: [MediaItem] = []
    /// 服务端媒体库修订号。仅在扫描结果变化时递增，用于让列表在“新数据到达”时回到第一页；
    /// 内容未变的定时静默刷新不会改变它，用户翻页不会被频繁打断。
    @Published private(set) var revision: Int?
    @Published private(set) var isLoading = false
    @Published var errorMessage: String?
    @Published private(set) var scanError: String?
    @Published private(set) var serverURLString: String

    let client: APIClient
    private var loadSequence = 0

    init() {
        let saved = UserDefaults.standard.string(forKey: LibraryStore.serverKey) ?? APIClient.defaultServer
        let normalized = APIClient.normalizeServerURL(saved)
            ?? APIClient.normalizeServerURL(APIClient.defaultServer)!
        serverURLString = normalized.absoluteString
        client = APIClient(baseURL: normalized)
    }

    static let serverKey = "LVideoServerURL"

    func load(showSpinner: Bool = true) {
        loadSequence += 1
        let sequence = loadSequence
        if showSpinner {
            isLoading = true
            if items.isEmpty {
                errorMessage = nil
            }
        }
        client.library { [weak self] result in
            guard let self = self, sequence == self.loadSequence else { return }
            self.isLoading = false
            switch result {
            case .success(let response):
                self.items = response.items
                self.revision = response.revision
                self.scanError = response.scanError
                self.errorMessage = nil
            case .failure(let error):
                self.errorMessage = error.localizedDescription
            }
        }
    }

    func refresh() {
        load(showSpinner: items.isEmpty)
    }

    func silentRefresh() {
        guard !isLoading else { return }
        load(showSpinner: false)
    }

    func clearError() {
        errorMessage = nil
    }

    func updateServerURL(_ url: URL) {
        UserDefaults.standard.set(url.absoluteString, forKey: LibraryStore.serverKey)
        serverURLString = url.absoluteString
        client.updateBaseURL(url)
        items = []
        revision = nil
        scanError = nil
        errorMessage = nil
        load(showSpinner: true)
    }

    func delete(_ item: MediaItem, completion: @escaping (Result<Void, Error>) -> Void) {
        client.delete(itemID: item.id) { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .success:
                self.items.removeAll { $0.id == item.id }
                self.load(showSpinner: false)
                completion(.success(()))
            case .failure(let error):
                completion(.failure(error))
            }
        }
    }

    func absoluteURL(_ path: String?) -> URL? {
        client.resolveURL(path)
    }
}
