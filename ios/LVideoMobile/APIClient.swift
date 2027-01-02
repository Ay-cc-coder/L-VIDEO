import Foundation

struct APIClientError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

final class APIClient {
    static let defaultServer = "http://192.168.5.221:18888/"

    private(set) var baseURL: URL

    init(baseURL: URL) {
        self.baseURL = baseURL
    }

    func updateBaseURL(_ url: URL) {
        baseURL = url
    }

    func resolveURL(_ path: String?) -> URL? {
        guard let path = path, !path.isEmpty else { return nil }
        return URL(string: path, relativeTo: baseURL)?.absoluteURL
    }

    static func normalizeServerURL(_ input: String) -> URL? {
        var text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return nil }
        if !text.contains("://") {
            text = "http://" + text
        }
        guard var components = URLComponents(string: text),
              let scheme = components.scheme?.lowercased(),
              scheme == "http" || scheme == "https",
              let host = components.host,
              !host.isEmpty else {
            return nil
        }
        components.fragment = nil
        if components.path.isEmpty {
            components.path = "/"
        }
        return components.url
    }

    func library(completion: @escaping (Result<LibraryResponse, Error>) -> Void) {
        guard let url = resolveURL("/api/library") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        request(url: url, method: "GET", body: nil, completion: completion)
    }

    func mangaLibrary(completion: @escaping (Result<MangaListResponse, Error>) -> Void) {
        guard let url = resolveURL("/api/manga") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        request(url: url, method: "GET", body: nil, timeout: 30, completion: completion)
    }

    /// 批量翻译标题。服务端只翻译包含日文假名的文本，
    /// 单次最多 80 条；网络失败或部分失败时调用方应回退到原文。
    func translate(
        texts: [String],
        completion: @escaping (Result<[String: String], Error>) -> Void
    ) {
        guard let url = resolveURL("/api/translate") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        guard !texts.isEmpty else {
            completion(.success([:]))
            return
        }
        let body: [String: Any] = ["texts": texts]
        guard let data = try? JSONSerialization.data(withJSONObject: body) else {
            completion(.failure(APIClientError(message: "无法构造翻译请求")))
            return
        }
        // 翻译结果的 key 是原始标题，必须保留原始大小写与下划线，
        // 不能使用 convertFromSnakeCase，否则部分 key 会被改写而匹配不到。
        request(
            url: url,
            method: "POST",
            body: data,
            timeout: 30,
            keyDecodingStrategy: .useDefaultKeys
        ) { (result: Result<TranslationResponse, Error>) in
            switch result {
            case .success(let response):
                completion(.success(response.translations ?? [:]))
            case .failure(let error):
                completion(.failure(error))
            }
        }
    }

    func mangaDetail(id: String, completion: @escaping (Result<MangaDetail, Error>) -> Void) {
        let escaped = id.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? id
        guard let url = resolveURL("/api/manga/\(escaped)") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        request(url: url, method: "GET", body: nil, timeout: 30, completion: completion)
    }

    func progress(itemID: String, completion: @escaping (Result<ProgressResponse, Error>) -> Void) {
        guard let url = resolveURL("/api/progress/\(itemID)") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        request(url: url, method: "GET", body: nil, completion: completion)
    }

    func saveProgress(
        itemID: String,
        position: Double,
        duration: Double,
        finished: Bool,
        completion: ((Result<ProgressResponse, Error>) -> Void)? = nil
    ) {
        guard let url = resolveURL("/api/progress/\(itemID)") else {
            completion?(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        let body: [String: Any] = [
            "position": position,
            "duration": duration,
            "finished": finished
        ]
        guard let data = try? JSONSerialization.data(withJSONObject: body) else {
            completion?(.failure(APIClientError(message: "无法构造播放记录")))
            return
        }
        request(url: url, method: "POST", body: data) { (result: Result<ProgressResponse, Error>) in
            completion?(result)
        }
    }

    func play(
        itemID: String,
        mode: String,
        quality: String,
        start: Double,
        window: Double? = nil,
        continuous: Bool = false,
        completion: @escaping (Result<PlaybackResponse, Error>) -> Void
    ) {
        guard let url = resolveURL("/api/play/\(itemID)") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        var body: [String: Any] = [
            "mode": mode,
            "quality": quality,
            "start": start,
            // progressive 让旧服务端也能把窗口作为 EVENT 播放列表流式返回，
            // 首分片就绪即可播放。
            "progressive": true
        ]
        if continuous {
            // 单个持续增长的 EVENT HLS 会话，避免每 60 秒切换窗口时重建播放器条目。
            body["vod"] = false
        } else {
            body["vod"] = true
            if let window, window > 0 {
                // 兼容旧的按窗口播放路径。
                body["window"] = window
            }
        }
        guard let data = try? JSONSerialization.data(withJSONObject: body) else {
            completion(.failure(APIClientError(message: "无法构造播放请求")))
            return
        }
        request(url: url, method: "POST", body: data, timeout: 1800, completion: completion)
    }

    func fetchSubtitle(url: URL, completion: @escaping (Result<String, Error>) -> Void) {
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 180)
        request.setValue("text/vtt", forHTTPHeaderField: "Accept")
        request.setValue("LVideoMobile/0.5.6", forHTTPHeaderField: "X-LVideo-Client")
        URLSession.shared.dataTask(with: request) { data, response, error in
            let result: Result<String, Error>
            if let error = error {
                result = .failure(error)
            } else if let http = response as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
                let message = Self.errorMessage(from: data) ?? "字幕加载失败（HTTP \(http.statusCode)）"
                result = .failure(APIClientError(message: message))
            } else if let data = data, let text = String(data: data, encoding: .utf8) {
                result = .success(text)
            } else {
                result = .failure(APIClientError(message: "字幕内容无法读取"))
            }
            DispatchQueue.main.async {
                completion(result)
            }
        }.resume()
    }

    func delete(itemID: String, completion: @escaping (Result<Void, Error>) -> Void) {
        guard let url = resolveURL("/api/item/\(itemID)/delete") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        let body = ["confirm": true]
        guard let data = try? JSONSerialization.data(withJSONObject: body) else {
            completion(.failure(APIClientError(message: "无法构造删除请求")))
            return
        }
        request(url: url, method: "POST", body: data) { (result: Result<DeleteResponse, Error>) in
            switch result {
            case .success:
                completion(.success(()))
            case .failure(let error):
                completion(.failure(error))
            }
        }
    }

    /// 顶部延迟删除提示的轻量摘要。
    func linkSyncSummary(completion: @escaping (Result<LinkSyncSummaryResponse, Error>) -> Void) {
        guard let url = resolveURL("/api/link-sync/summary") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        request(url: url, method: "GET", body: nil, timeout: 20, completion: completion)
    }

    /// 服务端打开面板时会强制刷新一次完整映射，给足超时。
    func linkSyncPending(completion: @escaping (Result<LinkSyncPendingResponse, Error>) -> Void) {
        guard let url = resolveURL("/api/link-sync/pending") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        request(url: url, method: "GET", body: nil, timeout: 300, completion: completion)
    }

    func linkSyncDelete(
        key: String,
        completion: @escaping (Result<LinkSyncActionResponse, Error>) -> Void
    ) {
        guard let url = resolveURL("/api/link-sync/delete") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        let body: [String: Any] = ["key": key, "confirm": true]
        guard let data = try? JSONSerialization.data(withJSONObject: body) else {
            completion(.failure(APIClientError(message: "无法构造删除请求")))
            return
        }
        request(url: url, method: "POST", body: data, timeout: 300, completion: completion)
    }

    func linkSyncIgnore(
        key: String,
        completion: @escaping (Result<LinkSyncActionResponse, Error>) -> Void
    ) {
        guard let url = resolveURL("/api/link-sync/ignore") else {
            completion(.failure(APIClientError(message: "服务器地址无效")))
            return
        }
        let body: [String: Any] = ["key": key]
        guard let data = try? JSONSerialization.data(withJSONObject: body) else {
            completion(.failure(APIClientError(message: "无法构造保留请求")))
            return
        }
        request(url: url, method: "POST", body: data, timeout: 300, completion: completion)
    }

    func stopSession(_ token: String) {
        guard !token.isEmpty else { return }
        let escaped = token.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? token
        guard let url = resolveURL("/api/session/\(escaped)/stop") else { return }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 15)
        request.httpMethod = "POST"
        request.setValue("LVideoMobile/0.5.6", forHTTPHeaderField: "X-LVideo-Client")
        URLSession.shared.dataTask(with: request) { _, _, _ in }.resume()
    }

    private func request<T: Decodable>(
        url: URL,
        method: String,
        body: Data?,
        timeout: TimeInterval = 20,
        keyDecodingStrategy: JSONDecoder.KeyDecodingStrategy = .convertFromSnakeCase,
        completion: @escaping (Result<T, Error>) -> Void
    ) {
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("LVideoMobile/0.5.6", forHTTPHeaderField: "X-LVideo-Client")
        if let body = body {
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        URLSession.shared.dataTask(with: request) { data, response, error in
            let result: Result<T, Error>
            if let error = error {
                result = .failure(error)
            } else if let http = response as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
                let message = Self.errorMessage(from: data) ?? "服务器返回 HTTP \(http.statusCode)"
                result = .failure(APIClientError(message: message))
            } else if let data = data {
                do {
                    let decoder = JSONDecoder()
                    decoder.keyDecodingStrategy = keyDecodingStrategy
                    result = .success(try decoder.decode(T.self, from: data))
                } catch {
                    result = .failure(APIClientError(message: "服务器返回的数据无法解析：\(error.localizedDescription)"))
                }
            } else {
                result = .failure(APIClientError(message: "服务器没有返回数据"))
            }
            DispatchQueue.main.async {
                completion(result)
            }
        }.resume()
    }

    private static func errorMessage(from data: Data?) -> String? {
        guard let data = data, !data.isEmpty else { return nil }
        let decoder = JSONDecoder()
        if let decoded = try? decoder.decode(APIErrorResponse.self, from: data), let message = decoded.error {
            return message
        }
        return nil
    }
}

private struct DeleteResponse: Decodable {
    let ok: Bool?
}

private struct TranslationResponse: Decodable {
    let translations: [String: String]?
    let error: String?
}
