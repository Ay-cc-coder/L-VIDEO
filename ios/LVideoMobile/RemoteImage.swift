import SwiftUI
import UIKit

final class ImageCache {
    static let shared = ImageCache()
    private let cache = NSCache<NSString, UIImage>()

    func image(for url: URL) -> UIImage? {
        cache.object(forKey: url.absoluteString as NSString)
    }

    func store(_ image: UIImage, for url: URL) {
        cache.setObject(image, forKey: url.absoluteString as NSString)
    }
}

struct RemoteImage: View {
    let url: URL?

    @State private var image: UIImage?
    @State private var isLoading = false
    @State private var failed = false

    var body: some View {
        ZStack {
            Color(UIColor.secondarySystemBackground)
            if let image = image {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFill()
            } else if failed {
                Image(systemName: "photo")
                    .font(.system(size: 28))
                    .foregroundColor(.secondary)
            } else if isLoading {
                ProgressView()
            }
        }
        .onAppear {
            load()
        }
        .onChange(of: url) { _ in
            load()
        }
    }

    private func load() {
        image = nil
        failed = false
        guard let url = url else {
            isLoading = false
            failed = true
            return
        }
        if let cached = ImageCache.shared.image(for: url) {
            image = cached
            isLoading = false
            return
        }
        isLoading = true
        var request = URLRequest(url: url, cachePolicy: .returnCacheDataElseLoad, timeoutInterval: 30)
        request.setValue("LVideoMobile/0.2.2", forHTTPHeaderField: "X-LVideo-Client")
        let targetURL = url
        URLSession.shared.dataTask(with: request) { data, _, _ in
            let loaded = data.flatMap { UIImage(data: $0) }
            DispatchQueue.main.async {
                guard self.url == targetURL else { return }
                self.isLoading = false
                if let loaded = loaded {
                    ImageCache.shared.store(loaded, for: targetURL)
                    self.image = loaded
                } else {
                    self.failed = true
                }
            }
        }.resume()
    }
}
