import Foundation

/// 动漫标签页里的一个系列（文件夹）。服务端可能返回 animeSeries* 字段；
/// 旧数据缺少字段时按视频所在文件夹归组，保持与 Web 端一致的分组语义。
struct AnimeSeries: Identifiable {
    let id: String
    let title: String
    let episodes: [MediaItem]

    var count: Int { episodes.count }
    var isSingle: Bool { count <= 1 }
    var watchedCount: Int { episodes.reduce(0) { $0 + ($1.isFinished ? 1 : 0) } }
    var isCompleted: Bool { !episodes.isEmpty && watchedCount >= count }

    /// 系列进度条：已看完的集数 + 正在观看那一集的观看比例。
    var progressFraction: Double {
        guard count > 0 else { return 0 }
        var value = Double(watchedCount)
        if let partial = episodes.first(where: { !$0.isFinished && $0.resumableProgress != nil }) {
            value += partial.resumeFraction
        }
        return min(1, max(0, value / Double(count)))
    }

    /// 卡片上的系列集数与观看进度，例如“共 12 集 · 已看 3/12”。
    var progressText: String {
        if isCompleted {
            return "共 \(count) 集 · 已看完"
        }
        return "共 \(count) 集 · 已看 \(watchedCount)/\(count)"
    }

    /// 系列页副标题。
    var detailMetaText: String {
        if isCompleted {
            return "共 \(count) 集 · 已全部看完"
        }
        return "共 \(count) 集 · 已看 \(watchedCount)/\(count)"
    }

    var posterURLPath: String? {
        episodes.compactMap { $0.posterUrl }.first
    }

    var backdropURLPath: String? {
        episodes.compactMap { $0.backdropUrl }.first
    }
}

enum AnimeSeriesGrouper {
    /// 从输入的视频中构建系列分组。非动漫条目会被忽略；分组顺序保持输入中首次出现的顺序。
    static func group(_ items: [MediaItem]) -> [AnimeSeries] {
        var order: [String] = []
        var grouped: [String: [MediaItem]] = [:]
        for item in items where item.isAnime {
            let key = seriesKey(for: item)
            if grouped[key] == nil {
                order.append(key)
                grouped[key] = []
            }
            grouped[key]?.append(item)
        }
        return order.compactMap { key in
            guard let entries = grouped[key], !entries.isEmpty else { return nil }
            let episodes = entries.sorted(by: episodeOrder)
            return AnimeSeries(id: key, title: seriesTitle(for: episodes), episodes: episodes)
        }
    }

    static func series(id: String, in items: [MediaItem]) -> AnimeSeries? {
        group(items).first { $0.id == id }
    }

    /// 服务端系列 key 最稳定；旧数据退回“根目录 + 系列目录”作为稳定 key。
    private static func seriesKey(for item: MediaItem) -> String {
        let serverKey = (item.animeSeriesKey ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !serverKey.isEmpty { return serverKey }
        let root = item.root ?? ""
        let folder = fallbackSeriesPath(for: item)
        return "folder:\(root)\u{1F}\(folder)"
    }

    private static func seriesTitle(for episodes: [MediaItem]) -> String {
        if let serverTitle = episodes
            .compactMap({ ($0.animeSeriesTitle ?? "").trimmingCharacters(in: .whitespacesAndNewlines) })
            .first(where: { !$0.isEmpty }) {
            return serverTitle
        }
        guard let first = episodes.first else { return "未分类" }
        let folder = fallbackSeriesPath(for: first)
        if let name = folder.split(separator: "/").last, !name.isEmpty {
            return String(name)
        }
        return "未分类"
    }

    /// 回退分组所用的系列目录（相对动漫根目录）。空字符串表示视频直接放在动漫根目录下，
    /// 与 Web/服务端一致归入“未分类”系列。
    private static func fallbackSeriesPath(for item: MediaItem) -> String {
        // 服务端已给出系列目录（只是缺少 key/title）时优先使用它。
        let explicit = (item.animeSeriesPath ?? "")
            .replacingOccurrences(of: "\\", with: "/")
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        if !explicit.isEmpty {
            return explicit
        }
        let normalized = (item.relativePath ?? "").replacingOccurrences(of: "\\", with: "/")
        var parts = normalized.split(separator: "/", omittingEmptySubsequences: true).map(String.init)
        if parts.first == "动漫" {
            parts.removeFirst()
        }
        if !parts.isEmpty {
            return parts.dropLast().joined(separator: "/")
        }
        let category = item.categoryName
        if category != "未分类" && category != "动漫" {
            return category
        }
        return ""
    }

    private static func episodeOrder(_ lhs: MediaItem, _ rhs: MediaItem) -> Bool {
        if let left = lhs.animeSeriesIndex,
           let right = rhs.animeSeriesIndex,
           left != right {
            return left < right
        }
        let leftPath = lhs.relativePath ?? lhs.filename
        let rightPath = rhs.relativePath ?? rhs.filename
        let result = (leftPath as NSString).localizedStandardCompare(rightPath)
        if result == .orderedSame {
            if let leftEpisode = lhs.episode, let rightEpisode = rhs.episode, leftEpisode != rightEpisode {
                return leftEpisode < rightEpisode
            }
            return lhs.id < rhs.id
        }
        return result == .orderedAscending
    }
}
