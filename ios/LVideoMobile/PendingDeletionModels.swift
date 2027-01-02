import Foundation

struct LinkSyncSummaryResponse: Decodable {
    let ok: Bool?
    let pending: Int?
    let ignored: Int?
    let updatedAt: Double?
}

struct LinkSyncPendingResponse: Decodable {
    let ok: Bool?
    let pending: Int?
    let ignored: Int?
    let items: [PendingDeletionItem]?
    let taskErrors: [String]?
    let updatedAt: Double?
}

struct LinkSyncActionResponse: Decodable {
    let ok: Bool?
    let key: String?
    let deleted: Bool?
    let resolved: Bool?
    let ignored: Bool?
    let message: String?
}

/// 一组硬链接对应的待确认删除项：源文件、库内硬链接和下载器种子任务。
struct PendingDeletionItem: Decodable, Identifiable {
    let key: String
    let title: String?
    let size: Int?
    let firstSeen: Double?
    let lastSeen: Double?
    let pendingSince: Double?
    let sourcePaths: [PendingDeletionPath]?
    let libraries: [PendingDeletionPath]?
    let torrents: [PendingDeletionTorrent]?
    let missingSources: [String]?
    let missingLibraries: [String]?
    let missingTorrents: [String]?
    let changedPaths: [String]?

    var id: String { key }

    var displayTitle: String {
        let value = (title ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return value.isEmpty ? key : value
    }

    var sizeText: String {
        guard let size = size, size > 0 else { return "" }
        return ByteCountFormatter.string(fromByteCount: Int64(size), countStyle: .file)
    }

    var pendingSinceText: String {
        guard let pendingSince = pendingSince, pendingSince > 0 else { return "" }
        return PendingDeletionFormat.dateTime(pendingSince)
    }
}

struct PendingDeletionPath: Decodable {
    let id: String?
    let path: String?
    let name: String?
    let status: String?
}

struct PendingDeletionTorrent: Decodable {
    let identity: String?
    let manager: String?
    let hash: String?
    let name: String?
    let status: String?
}

enum PendingDeletionFormat {
    private static let dateTimeFormatter: DateFormatter = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "zh_CN")
        formatter.dateFormat = "MM-dd HH:mm"
        return formatter
    }()

    static func dateTime(_ seconds: Double) -> String {
        dateTimeFormatter.string(from: Date(timeIntervalSince1970: seconds))
    }

    static func statusLabel(_ status: String?) -> String {
        switch status {
        case "ok": return "正常"
        case "missing": return "缺失"
        case "changed": return "已变化"
        case "present": return "存在"
        default: return "未知"
        }
    }
}
