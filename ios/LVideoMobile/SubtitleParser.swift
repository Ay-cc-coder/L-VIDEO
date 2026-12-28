import Foundation

enum SubtitleParser {
    static func parse(_ value: String) -> [SubtitleCue] {
        let normalized = value
            .replacingOccurrences(of: "\r\n", with: "\n")
            .replacingOccurrences(of: "\r", with: "\n")
            .replacingOccurrences(of: "\n[ \t]*\n", with: "\n\n", options: .regularExpression)
        let blocks = normalized.components(separatedBy: "\n\n")
        var cues: [SubtitleCue] = []

        for block in blocks {
            let lines = block.components(separatedBy: "\n")
            guard let timingIndex = lines.firstIndex(where: { $0.contains("-->") }) else { continue }
            let timing = lines[timingIndex]
            let pieces = timing.components(separatedBy: "-->")
            guard pieces.count >= 2 else { continue }
            let startText = pieces[0]
            let endField = pieces[1]
                .split(whereSeparator: { $0 == " " || $0 == "\t" })
                .first
                .map(String.init) ?? ""
            guard let start = parseTime(startText),
                  let end = parseTime(endField),
                  end > start else { continue }
            let text = clean(lines[(timingIndex + 1)..<lines.count].joined(separator: "\n"))
            guard !text.isEmpty else { continue }
            cues.append(SubtitleCue(id: cues.count, start: start, end: end, text: text))
        }

        return cues.sorted { left, right in
            if left.start != right.start { return left.start < right.start }
            return left.end < right.end
        }
    }

    private static func parseTime(_ input: String) -> Double? {
        let text = input
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: ",", with: ".")
        let parts = text.split(separator: ":")
        guard parts.count == 2 || parts.count == 3 else { return nil }
        var seconds = 0.0
        for part in parts {
            guard let value = Double(part) else { return nil }
            seconds = seconds * 60 + value
        }
        return seconds
    }

    private static func clean(_ value: String) -> String {
        var text = value
        text = text.replacingOccurrences(of: "\\N", with: "\n")
        text = text.replacingOccurrences(of: "\\n", with: "\n")
        text = text.replacingOccurrences(of: "\\h", with: " ")
        text = text.replacingOccurrences(of: "\\{[^}]*\\}", with: "", options: .regularExpression)
        text = text.replacingOccurrences(of: "<[^>]+>", with: "", options: .regularExpression)
        text = text.replacingOccurrences(of: "&nbsp;", with: " ")
        text = text.replacingOccurrences(of: "&#39;", with: "'")
        text = text.replacingOccurrences(of: "&quot;", with: "\"")
        text = text.replacingOccurrences(of: "&lt;", with: "<")
        text = text.replacingOccurrences(of: "&gt;", with: ">")
        text = text.replacingOccurrences(of: "&amp;", with: "&")
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
