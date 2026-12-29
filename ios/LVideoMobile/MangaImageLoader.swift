import Foundation
import UIKit
import ImageIO

/// 漫画整页图片加载器。
///
/// 与列表用的小缩略图缓存分开：直接读取原始页面地址，按原比例解码，不做裁剪；
/// 仅在原图尺寸过大时限制最长边以控制内存。队列串行加载（一次一页），
/// 配合阅读器的 LazyVStack，只请求当前附近的页面。
final class MangaImageLoader {
    static let shared = MangaImageLoader()

    private let cache = NSCache<NSString, UIImage>()
    private let queue: OperationQueue = {
        let queue = OperationQueue()
        queue.name = "com.fn.lvideo.manga-page-image"
        queue.maxConcurrentOperationCount = 1
        queue.qualityOfService = .userInitiated
        return queue
    }()
    private let lock = NSLock()
    private var pending: [String: [(UIImage?) -> Void]] = [:]

    private init() {
        // 只保留少量整页，避免长图占满内存。
        cache.countLimit = 5
        cache.totalCostLimit = 160 * 1024 * 1024
    }

    func cachedImage(for url: URL) -> UIImage? {
        cache.object(forKey: cacheKey(for: url) as NSString)
    }

    func clearCache() {
        cache.removeAllObjects()
    }

    func load(url: URL, completion: @escaping (UIImage?) -> Void) {
        let key = cacheKey(for: url)
        if let cached = cache.object(forKey: key as NSString) {
            DispatchQueue.main.async { completion(cached) }
            return
        }
        lock.lock()
        if var callbacks = pending[key] {
            callbacks.append(completion)
            pending[key] = callbacks
            lock.unlock()
            return
        }
        pending[key] = [completion]
        lock.unlock()

        queue.addOperation { [weak self] in
            guard let self = self else { return }
            var request = URLRequest(url: url, cachePolicy: .returnCacheDataElseLoad, timeoutInterval: 60)
            request.setValue("LVideoMobile/0.4.0", forHTTPHeaderField: "X-LVideo-Client")
            let semaphore = DispatchSemaphore(value: 0)
            let box = ImageBox()
            URLSession.shared.dataTask(with: request) { data, _, _ in
                if let data = data {
                    box.image = MangaImageLoader.decode(data)
                }
                semaphore.signal()
            }.resume()
            semaphore.wait()
            let image = box.image

            if let image = image {
                let width = Int(image.size.width * image.scale)
                let height = Int(image.size.height * image.scale)
                self.cache.setObject(
                    image,
                    forKey: key as NSString,
                    cost: max(1, width * height * 4)
                )
            }
            self.lock.lock()
            let callbacks = self.pending.removeValue(forKey: key) ?? []
            self.lock.unlock()
            DispatchQueue.main.async {
                callbacks.forEach { $0(image) }
            }
        }
    }

    private func cacheKey(for url: URL) -> String {
        url.absoluteString
    }

    private static func decode(_ data: Data) -> UIImage? {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil) else {
            return UIImage(data: data)
        }
        let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
        let width = (properties?[kCGImagePropertyPixelWidth] as? NSNumber)?.doubleValue ?? 0
        let height = (properties?[kCGImagePropertyPixelHeight] as? NSNumber)?.doubleValue ?? 0
        let longest = max(width, height)
        // 手机屏幕宽度约 1170 像素；3200 像素的最长边足以保持锐利，同时避免超大 PDF 页面耗尽内存。
        let maxDimension: Double = 3200
        if longest > maxDimension {
            let options: [CFString: Any] = [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceShouldCacheImmediately: true,
                kCGImageSourceThumbnailMaxPixelSize: NSNumber(value: maxDimension)
            ]
            if let cgImage = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) {
                return UIImage(cgImage: cgImage)
            }
        }
        if let cgImage = CGImageSourceCreateImageAtIndex(source, 0, nil) {
            return UIImage(cgImage: cgImage)
        }
        return UIImage(data: data)
    }
}

private final class ImageBox {
    var image: UIImage?
}
