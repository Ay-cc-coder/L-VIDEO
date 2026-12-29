import Foundation

struct LibraryResponse: Decodable {
    let items: [MediaItem]
    let count: Int?
    let revision: Int?
    let scanning: Bool?
    let scanError: String?
}

struct MediaItem: Decodable, Identifiable {
    let id: String
    let filename: String
    let relativePath: String?
    let root: String?
    let title: String?
    let originalTitle: String?
    let seriesTitle: String?
    let season: Int?
    let episode: Int?
    let episodeCode: String?
    let year: Int?
    let overview: String?
    let genres: [String]?
    let rating: Double?
    let posterUrl: String?
    let posterSource: String?
    let posterLabel: String?
    let backdropUrl: String?
    let nfoFiles: [String]?
    let metadataSource: String?
    let hardlinked: Bool?
    let linkCount: Int?
    let addedAt: Double?
    let modifiedAt: Double?
    let iso: Bool?
    let directPlayable: Bool?
    let playable: Bool?
    let media: MediaInfo?
    let progress: PlaybackProgress?
    let subtitles: [SubtitleTrack]?
    let category: String?
    // 动漫系列信息由服务端按“直接父目录”标注；旧服务端可能完全不返回这些字段。
    let animeSeriesKey: String?
    let animeSeriesTitle: String?
    let animeSeriesIndex: Int?
    let animeSeriesCount: Int?
    let animeSeriesPath: String?

    var displayTitle: String {
        let value = (title ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return value.isEmpty ? filename : value
    }

    var isPlayable: Bool { playable == true }
    var canDirectPlay: Bool { directPlayable == true }
    var isIso: Bool { iso == true }

    /// 是否动漫视频。与 Web 端一致，优先使用服务端 category；旧数据缺少该字段时按“影视”处理。
    var isAnime: Bool { mediaCategory == "动漫" }

    /// 是否已看完：服务端明确标记，或沿用现有“95% / 距离结尾 5 秒”的判定规则。
    var isFinished: Bool {
        if progress?.finished == true { return true }
        guard let progress = progress else { return false }
        let position = max(0, progress.position)
        let total = progress.duration > 0 ? progress.duration : max(0, media?.duration ?? 0)
        guard total > 0 else { return false }
        return position / total >= 0.95 || (total > 10 && position >= total - 5)
    }

    /// 系列中的集数序号；优先使用服务端系列序号，其次使用元数据里的集数。
    var animeEpisodeNumber: Int? {
        if let index = animeSeriesIndex, index > 0 { return index }
        if let episode = episode, episode > 0 { return episode }
        return nil
    }

    /// 服务端提供的视频大类（“影视”或“动漫”）。旧服务端缺少该字段时默认归入“影视”。
    var mediaCategory: String {
        let value = (category ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return value == "动漫" ? "动漫" : "影视"
    }

    /// 媒体目录的文件夹分类。动漫库使用第二层（系列名），避免所有动漫都归到“动漫”。
    var categoryName: String {
        let normalized = (relativePath ?? "").replacingOccurrences(of: "\\", with: "/")
        let parts = normalized.split(separator: "/", omittingEmptySubsequences: true)
        guard let first = parts.first, parts.count > 1 else { return "未分类" }
        if first == "动漫", parts.count > 2 {
            return String(parts[1])
        }
        return String(first)
    }

    var video: VideoInfo? { media?.video }
    var audio: AudioInfo? { media?.audio }

    var resolutionText: String? {
        guard let video = video else { return nil }
        let width = video.displayWidth ?? video.width
        let height = video.displayHeight ?? video.height
        guard let w = width, let h = height, w > 0, h > 0 else { return nil }
        return "\(w)×\(h)"
    }

    var durationText: String {
        formatDuration(media?.duration)
    }

    var metaLine: String {
        var parts: [String] = []
        if let year = year { parts.append(String(year)) }
        if let series = seriesTitle, !series.isEmpty, series != displayTitle { parts.append(series) }
        if let episode = episodeCode, !episode.isEmpty { parts.append(episode) }
        if let duration = media?.duration, duration > 0 { parts.append(formatDuration(duration)) }
        if let resolution = resolutionText { parts.append(resolution) }
        return parts.joined(separator: " · ")
    }
}

extension MediaItem {
    /// 与播放器一致：至少看过 3 秒，且没有接近结尾。
    var resumableProgress: PlaybackProgress? {
        guard let progress = progress, progress.finished != true else { return nil }
        let position = max(0, progress.position)
        let total = progress.duration > 0 ? progress.duration : max(0, media?.duration ?? 0)
        guard position >= 3 else { return nil }
        if total > 0 && (
            position / total >= 0.95
            || (total > 10 && position >= total - 5)
        ) {
            return nil
        }
        return progress
    }

    var resumeFraction: Double {
        guard let progress = resumableProgress else { return 0 }
        let total = progress.duration > 0 ? progress.duration : max(0, media?.duration ?? 0)
        guard total > 0 else { return 0 }
        return min(1, max(0, progress.position / total))
    }

    var resumeRemaining: Double? {
        guard let progress = resumableProgress else { return nil }
        let total = progress.duration > 0 ? progress.duration : max(0, media?.duration ?? 0)
        guard total > 0 else { return nil }
        return max(0, total - progress.position)
    }
}

struct SubtitleTrack: Decodable, Identifiable, Equatable {
    let id: String
    let label: String
    let language: String?
    let format: String?
    let source: String?
    let isDefault: Bool?
    let forced: Bool?
    let filename: String?
    let url: String?

    enum CodingKeys: String, CodingKey {
        case id, label, language, format, source, forced, filename, url
        case isDefault = "default"
    }
}

struct SubtitleCue: Identifiable {
    let id: Int
    let start: Double
    let end: Double
    let text: String
}

struct PlaybackProgress: Decodable {
    let position: Double
    let duration: Double
    let updatedAt: Double?
    let finished: Bool?
}

struct ProgressResponse: Decodable {
    let item: PlaybackProgress?
}

struct MediaInfo: Decodable {
    let container: String?
    let formatName: String?
    let duration: Double?
    let bitRate: Int64?
    let size: Int64?
    let unreadable: Bool?
    let error: String?
    let video: VideoInfo?
    let audio: AudioInfo?
    let subtitleCount: Int?
}

struct VideoInfo: Decodable {
    let codec: String?
    let codecLong: String?
    let profile: String?
    let width: Int?
    let height: Int?
    let displayWidth: Int?
    let displayHeight: Int?
    let rotation: Int?
    let pixFmt: String?
    let bitDepth: Int?
    let fps: Double?
    let bitRate: Int64?
    let hdr: String?
}

struct AudioInfo: Decodable {
    let codec: String?
    let codecLong: String?
    let channels: Int?
    let channelLayout: String?
    let bitRate: Int64?
    let language: String?
    let title: String?
}

struct PlaybackResponse: Decodable {
    let kind: String
    let url: String
    let session: String?
    let method: String?
    let decoder: String?
    let hardware: Bool?
    let quality: String?
    let start: Double?
    let fallback: Bool?
    let note: String?
    let windowEnd: Double?
    let seek: Double?
}

struct APIErrorResponse: Decodable {
    let error: String?
}

func formatDuration(_ seconds: Double?) -> String {
    guard let seconds = seconds, seconds.isFinite, seconds > 0 else { return "--:--" }
    let total = Int(seconds.rounded())
    let hours = total / 3600
    let minutes = (total % 3600) / 60
    let secs = total % 60
    if hours > 0 {
        return String(format: "%d:%02d:%02d", hours, minutes, secs)
    }
    return String(format: "%d:%02d", minutes, secs)
}

func formatFileSize(_ bytes: Int64?) -> String? {
    guard let bytes = bytes, bytes > 0 else { return nil }
    return ByteCountFormatter.string(fromByteCount: bytes, countStyle: .file)
}

func formatBitrate(_ bps: Int64?) -> String? {
    guard let bps = bps, bps > 0 else { return nil }
    if bps >= 1_000_000 {
        return String(format: "%.1f Mbps", Double(bps) / 1_000_000)
    }
    return String(format: "%.0f kbps", Double(bps) / 1000)
}

func formatFPS(_ fps: Double?) -> String? {
    guard let fps = fps, fps > 0 else { return nil }
    if abs(fps - fps.rounded()) < 0.005 {
        return String(format: "%.0f fps", fps)
    }
    return String(format: "%.2f fps", fps)
}

func codecLabel(_ codec: String?) -> String {
    guard let codec = codec, !codec.isEmpty else { return "未知" }
    let labels: [String: String] = [
        "h264": "H.264", "hevc": "HEVC", "h265": "HEVC", "av1": "AV1",
        "vp9": "VP9", "vp8": "VP8", "mpeg4": "MPEG-4", "mpeg2video": "MPEG-2",
        "vc1": "VC-1", "wmv3": "WMV3", "theora": "Theora", "flv1": "FLV1",
        "rv40": "RealVideo 4", "mjpeg": "MJPEG", "prores": "ProRes", "dnxhd": "DNxHD"
    ]
    return labels[codec.lowercased()] ?? codec.uppercased()
}

func audioLabel(_ codec: String?) -> String {
    guard let codec = codec, !codec.isEmpty else { return "未知" }
    let labels: [String: String] = [
        "aac": "AAC", "ac3": "AC-3", "eac3": "E-AC-3", "dts": "DTS",
        "truehd": "Dolby TrueHD", "flac": "FLAC", "mp3": "MP3", "opus": "Opus",
        "vorbis": "Vorbis", "alac": "ALAC", "pcm_s16le": "PCM", "pcm_s24le": "PCM",
        "pcm_s32le": "PCM", "wmav2": "WMA"
    ]
    return labels[codec.lowercased()] ?? codec.uppercased()
}

func channelsLabel(_ audio: AudioInfo?) -> String? {
    guard let audio = audio else { return nil }
    if let layout = audio.channelLayout, !layout.isEmpty {
        switch layout.lowercased() {
        case "mono": return "1.0"
        case "stereo": return "2.0"
        case "5.1", "5.1(side)": return "5.1"
        case "7.1": return "7.1"
        default: break
        }
    }
    guard let channels = audio.channels, channels > 0 else { return nil }
    if channels == 1 { return "1.0" }
    if channels == 2 { return "2.0" }
    return "\(channels)ch"
}

func qualityLabel(_ value: String) -> String {
    switch value {
    case "original": return "原画"
    case "1080": return "1080P"
    case "720": return "720P"
    case "480": return "480P"
    default: return value
    }
}

func qualityDimensions(_ value: String?) -> String? {
    guard let value = value, !value.isEmpty else { return nil }
    return value.replacingOccurrences(of: "x", with: "×")
}

func methodLabel(_ method: String?) -> String {
    switch method {
    case "cuda": return "NVIDIA 硬解"
    case "vaapi": return "VAAPI 硬解"
    case "qsv": return "QSV 硬解"
    case "cpu": return "软件转码"
    case "browser": return "原画直连"
    default: return method ?? "播放"
    }
}
