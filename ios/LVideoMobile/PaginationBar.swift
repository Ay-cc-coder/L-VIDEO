import SwiftUI
import UIKit

enum AppPagination {
    /// 影视、动漫、漫画统一每页 20 个卡片/系列。
    static let pageSize = 20
    /// “继续播放”只展示最近的前 10 个，减少封面流量。
    static let continueLimit = 10

    static func pageCount(total: Int) -> Int {
        guard total > 0 else { return 1 }
        return (total + pageSize - 1) / pageSize
    }
}

/// 显式的客户端翻页条。只有一页时自动隐藏。
struct PaginationBar: View {
    let page: Int
    let pageCount: Int
    let onPrevious: () -> Void
    let onNext: () -> Void

    var body: some View {
        if pageCount > 1 {
            HStack(spacing: 12) {
                Button(action: onPrevious) {
                    Label("上一页", systemImage: "chevron.left")
                }
                .disabled(page <= 1)
                .accessibilityLabel("上一页")

                Spacer(minLength: 8)

                Text("第 \(page) / \(pageCount) 页")
                    .font(.footnote.weight(.semibold))
                    .foregroundColor(.primary)
                    .accessibilityLabel("第 \(page) 页，共 \(pageCount) 页")

                Spacer(minLength: 8)

                Button(action: onNext) {
                    HStack(spacing: 4) {
                        Text("下一页")
                        Image(systemName: "chevron.right")
                    }
                }
                .disabled(page >= pageCount)
                .accessibilityLabel("下一页")
            }
            .font(.footnote.weight(.semibold))
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .background(Color(UIColor.secondarySystemBackground))
            .cornerRadius(10)
        }
    }
}
