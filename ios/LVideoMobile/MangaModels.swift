import Foundation

struct MangaListResponse: Decodable {
    let items: [MangaItem]?
    let count: Int?
    let revision: Int?
}

struct MangaItem: Decodable, Identifiable {
    let rawID: String?
    let title: String?
    let series: String?
    let path: String?
    let pageCount: Int?
    let type: String?
    let coverUrl: String?
    let addedAt: Double?

    enum CodingKeys: String, CodingKey {
        case rawID = "id"
        case title, series, path, type, pageCount, coverUrl, addedAt
    }

    /// 服务端字段缺失时仍尽量给出稳定标识，避免列表无法展示。
    var id: String {
        if let rawID = rawID, !rawID.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            return rawID
        }
        if let path = path, !path.isEmpty {
            return path
        }
        return displayTitle
    }

    var displayTitle: String {
        let value = (title ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !value.isEmpty { return value }
        if let path = path, !path.isEmpty {
            return (path as NSString).lastPathComponent
        }
        if let series = series, !series.isEmpty { return series }
        return "未命名漫画"
    }

    var seriesTitle: String {
        (series ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var pageCountValue: Int {
        max(0, pageCount ?? 0)
    }

    var isPDF: Bool {
        (type ?? "").lowercased() == "pdf"
    }
}

struct MangaDetail: Decodable {
    let rawID: String?
    let title: String?
    let series: String?
    let type: String?
    let pageCount: Int?
    let pages: [MangaPage]?
    let addedAt: Double?

    enum CodingKeys: String, CodingKey {
        case rawID = "id"
        case title, series, type, pageCount, pages, addedAt
    }
}

struct MangaPage: Decodable {
    let index: Int?
    let url: String?
}
