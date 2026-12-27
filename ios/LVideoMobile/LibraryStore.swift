import Foundation
import Combine

final class LibraryStore: ObservableObject {
    @Published private(set) var items: [MediaItem] = []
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
                self.scanError = response.scanError
                self.errorMessage = nil
                self.prefetchImages(response.items)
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

    private func prefetchImages(_ items: [MediaItem]) {
        var urls: [URL] = []
        urls.reserveCapacity(items.count * 2)
        for item in items {
            if let poster = client.resolveURL(item.posterUrl) {
                urls.append(poster)
            }
            if let backdrop = client.resolveURL(item.backdropUrl) {
                urls.append(backdrop)
            }
        }
        guard !urls.isEmpty else { return }
        ImageLoader.shared.prefetch(urls: urls)
    }
}
