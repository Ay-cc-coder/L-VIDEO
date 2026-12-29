import Foundation
import Combine

extension String {
    /// 仅当文本包含日文假名时才请求翻译。服务端也会做同样的过滤，
    /// 客户端先过滤可以避免发送纯中文/纯英文标题的无效请求。
    var containsJapaneseKana: Bool {
        unicodeScalars.contains { scalar in
            switch scalar.value {
            case 0x3040...0x309F,   // 平假名
                 0x30A0...0x30FF,   // 片假名
                 0x31F0...0x31FF,   // 片假名扩展
                 0xFF66...0xFF9F:   // 半角片假名
                return true
            default:
                return false
            }
        }
    }
}

/// 共享的标题翻译缓存。
///
/// 标题始终以原文作为 key，译文只用于展示；搜索、文件路径与无障碍标签
/// 仍使用原文。每次请求只发送调用方给出的当前页文本，并做去重与分片
/// （服务端单次最多 80 条）。请求失败或返回部分结果时静默忽略，
/// 未命中的标题继续显示原文，不影响页面渲染。
final class TitleTranslationStore: ObservableObject {
    static let shared = TitleTranslationStore()

    /// 原文 -> 译文。只包含成功收到的翻译。
    @Published private(set) var translations: [String: String] = [:]

    private let batchLimit = 80
    /// 已经请求过的文本（包括请求中与失败过的），避免切换页面/重绘时反复请求。
    private var attempted = Set<String>()
    private var inFlight = Set<String>()
    /// 切换服务器时递增，用来丢弃旧服务器尚未返回的翻译结果。
    private var generation = 0

    private init() {}

    func translated(_ text: String) -> String {
        if let value = translations[text], !value.isEmpty {
            return value
        }
        return text
    }

    /// 只请求尚未尝试过的、包含日文假名的标题。同步返回，不阻塞渲染。
    func request(_ texts: [String], client: APIClient) {
        var unique: [String] = []
        var seen = Set<String>()
        for text in texts {
            guard !text.isEmpty else { continue }
            guard text.containsJapaneseKana else { continue }
            guard translations[text] == nil else { continue }
            guard !attempted.contains(text) else { continue }
            guard !inFlight.contains(text) else { continue }
            guard seen.insert(text).inserted else { continue }
            unique.append(text)
        }
        guard !unique.isEmpty else { return }

        let requestGeneration = generation
        var start = 0
        while start < unique.count {
            let end = min(start + batchLimit, unique.count)
            let batch = Array(unique[start..<end])
            start = end
            batch.forEach { inFlight.insert($0) }
            client.translate(texts: batch) { [weak self] result in
                guard let self = self else { return }
                // reset() 之后才返回的旧服务器结果直接丢弃。
                guard requestGeneration == self.generation else { return }
                batch.forEach { self.inFlight.remove($0) }
                // 无论成功、部分成功还是失败都记为已尝试，避免反复请求同一标题。
                batch.forEach { self.attempted.insert($0) }
                guard case .success(let mapping) = result, !mapping.isEmpty else { return }
                var merged = self.translations
                for (source, target) in mapping {
                    let value = target.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !source.isEmpty, !value.isEmpty else { continue }
                    merged[source] = value
                }
                if merged != self.translations {
                    self.translations = merged
                }
            }
        }
    }

    /// 切换服务器后清空缓存，避免继续展示旧服务器的译文。
    func reset() {
        generation += 1
        translations = [:]
        attempted.removeAll()
        inFlight.removeAll()
    }
}
