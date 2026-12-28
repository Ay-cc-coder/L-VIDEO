import SwiftUI
import UIKit
import ImageIO

final class ImageLoader {
    static let shared = ImageLoader()

    private let cache = NSCache<NSString, UIImage>()
    private let lock = NSLock()
    private var pending: [String: [(UIImage?) -> Void]] = [:]
    private let prefetchQueue = DispatchQueue(label: "com.fn.lvideo.image-prefetch", qos: .utility)
    private let prefetchLock = NSLock()
    private var prefetching = Set<String>()

    private init() {
        cache.countLimit = 240
        cache.totalCostLimit = 96 * 1024 * 1024
    }

    func cachedImage(for url: URL, maxPixel: CGFloat = 900) -> UIImage? {
        cache.object(forKey: cacheKey(url, maxPixel) as NSString)
    }

    private func cacheKey(_ url: URL, _ maxPixel: CGFloat) -> String {
        "\(url.absoluteString)#\(Int(maxPixel))"
    }

    private func store(_ image: UIImage, for url: URL, maxPixel: CGFloat) {
        let width = Int(image.size.width * image.scale)
        let height = Int(image.size.height * image.scale)
        let cost = max(1, width * height * 4)
        cache.setObject(image, forKey: cacheKey(url, maxPixel) as NSString, cost: cost)
    }

    func load(url: URL, maxPixel: CGFloat = 900, completion: @escaping (UIImage?) -> Void) {
        if let cached = cachedImage(for: url, maxPixel: maxPixel) {
            DispatchQueue.main.async { completion(cached) }
            return
        }
        let key = cacheKey(url, maxPixel)
        lock.lock()
        if var callbacks = pending[key] {
            callbacks.append(completion)
            pending[key] = callbacks
            lock.unlock()
            return
        }
        pending[key] = [completion]
        lock.unlock()

        var request = URLRequest(url: url, cachePolicy: .returnCacheDataElseLoad, timeoutInterval: 30)
        request.setValue("LVideoMobile/0.3.7", forHTTPHeaderField: "X-LVideo-Client")
        URLSession.shared.dataTask(with: request) { [weak self] data, _, _ in
            guard let self = self else { return }
            let image = data.flatMap { ImageLoader.downsample($0, maxPixel: maxPixel) }
            if let image = image {
                self.store(image, for: url, maxPixel: maxPixel)
            }
            self.lock.lock()
            let callbacks = self.pending.removeValue(forKey: key) ?? []
            self.lock.unlock()
            DispatchQueue.main.async {
                callbacks.forEach { $0(image) }
            }
        }.resume()
    }

    func prefetch(urls: [URL], maxPixel: CGFloat = 900) {
        var unique: [String: URL] = [:]
        for url in urls where cachedImage(for: url, maxPixel: maxPixel) == nil {
            unique[cacheKey(url, maxPixel)] = url
        }
        guard !unique.isEmpty else { return }
        prefetchLock.lock()
        let new = unique.filter { !prefetching.contains($0.key) }
        new.keys.forEach { prefetching.insert($0) }
        prefetchLock.unlock()
        guard !new.isEmpty else { return }

        prefetchQueue.async { [weak self] in
            guard let self = self else { return }
            let semaphore = DispatchSemaphore(value: 4)
            let group = DispatchGroup()
            for (key, url) in new {
                if self.cachedImage(for: url, maxPixel: maxPixel) != nil {
                    self.finishPrefetch(key)
                    continue
                }
                group.enter()
                semaphore.wait()
                self.load(url: url, maxPixel: maxPixel) { _ in
                    self.finishPrefetch(key)
                    semaphore.signal()
                    group.leave()
                }
            }
            group.wait()
        }
    }

    private func finishPrefetch(_ key: String) {
        prefetchLock.lock()
        prefetching.remove(key)
        prefetchLock.unlock()
    }

    private static func downsample(_ data: Data, maxPixel: CGFloat) -> UIImage? {
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceShouldCacheImmediately: true,
            kCGImageSourceThumbnailMaxPixelSize: NSNumber(value: Double(maxPixel))
        ]
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
              let cgImage = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else {
            return UIImage(data: data)
        }
        return UIImage(cgImage: cgImage)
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
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .clipped()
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
        if let cached = ImageLoader.shared.cachedImage(for: url) {
            image = cached
            isLoading = false
            return
        }
        isLoading = true
        let target = url
        ImageLoader.shared.load(url: target) { loaded in
            guard self.url == target else { return }
            self.isLoading = false
            if let loaded = loaded {
                self.image = loaded
            } else {
                self.failed = true
            }
        }
    }
}
