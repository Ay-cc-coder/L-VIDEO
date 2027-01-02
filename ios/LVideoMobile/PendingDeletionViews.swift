import SwiftUI
import UIKit

/// 显示在媒体库顶部的延迟删除提示。只有检测到文件或种子任务缺失时出现。
struct PendingDeletionBanner: View {
    let count: Int
    let onTap: () -> Void

    var body: some View {
        Button(action: onTap) {
            HStack(alignment: .center, spacing: 12) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .font(.system(size: 19, weight: .semibold))
                    .foregroundColor(.orange)
                VStack(alignment: .leading, spacing: 2) {
                    Text("发现 \(count) 项待确认的文件/种子缺失")
                        .font(.subheadline.weight(.semibold))
                        .foregroundColor(.primary)
                        .multilineTextAlignment(.leading)
                    Text("点击查看种子、源文件和库内硬链接状态")
                        .font(.caption)
                        .foregroundColor(.secondary)
                        .multilineTextAlignment(.leading)
                }
                Spacer(minLength: 6)
                Image(systemName: "chevron.right")
                    .font(.footnote.weight(.semibold))
                    .foregroundColor(.secondary)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 11)
            .background(Color.orange.opacity(0.12))
            .cornerRadius(12)
            .overlay(
                RoundedRectangle(cornerRadius: 12)
                    .stroke(Color.orange.opacity(0.26), lineWidth: 1)
            )
        }
        .buttonStyle(PlainButtonStyle())
        .padding(.horizontal, 16)
        .padding(.bottom, 8)
        .accessibilityLabel("发现 \(count) 项待确认删除，点击查看")
    }
}

/// 待确认删除详情：核对源文件、库内硬链接和下载器种子任务后，由用户选择保留或删除。
struct PendingDeletionView: View {
    @ObservedObject var store: PendingDeletionStore
    @Environment(\.presentationMode) private var presentationMode
    @State private var deleteCandidate: PendingDeletionItem?

    var body: some View {
        NavigationView {
            ZStack {
                Color(UIColor.systemGroupedBackground).ignoresSafeArea()
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if let error = store.errorMessage {
                            messageBox(error, color: .red)
                        }
                        if let status = store.statusMessage {
                            messageBox(status, color: .green)
                        }
                        if !store.taskErrors.isEmpty {
                            messageBox(
                                "部分下载器状态读取失败，请稍后刷新：\n" + store.taskErrors.joined(separator: "\n"),
                                color: .orange
                            )
                        }
                        content
                    }
                    .padding(16)
                    .padding(.bottom, 24)
                }
            }
            .navigationTitle("待确认删除")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button("关闭") {
                        presentationMode.wrappedValue.dismiss()
                    }
                    .disabled(store.busyKey != nil)
                }
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button {
                        store.loadPending()
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .disabled(store.isLoading || store.busyKey != nil)
                    .accessibilityLabel("刷新状态")
                }
            }
            .alert(item: $deleteCandidate) { item in
                Alert(
                    title: Text("确认删除？"),
                    message: Text("将删除「\(item.displayTitle)」剩余的源文件、库内硬链接，并移除对应种子任务。此操作不可撤销。"),
                    primaryButton: .destructive(Text("确认删除")) {
                        store.confirmDelete(item)
                    },
                    secondaryButton: .cancel(Text("取消"))
                )
            }
        }
        .navigationViewStyle(StackNavigationViewStyle())
    }

    @ViewBuilder
    private var content: some View {
        if store.isLoading && store.items.isEmpty {
            VStack(spacing: 12) {
                ProgressView()
                Text("正在检查下载器、源文件和库内硬链接状态…")
                    .font(.footnote)
                    .foregroundColor(.secondary)
                    .multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
            .padding(.top, 70)
        } else if store.items.isEmpty {
            VStack(spacing: 12) {
                Image(systemName: "checkmark.circle")
                    .font(.system(size: 36))
                    .foregroundColor(.secondary)
                Text("当前没有待确认项")
                    .font(.headline)
                Text("文件或种子任务缺失时，服务器会先挂起并在这里等待你确认，不会自动删除。")
                    .font(.footnote)
                    .foregroundColor(.secondary)
                    .multilineTextAlignment(.center)
            }
            .frame(maxWidth: .infinity)
            .padding(.top, 60)
            .padding(.horizontal, 20)
        } else {
            HStack(alignment: .firstTextBaseline) {
                Text("共 \(store.items.count) 项待确认")
                    .font(.footnote)
                    .foregroundColor(.secondary)
                Spacer()
                if store.isLoading {
                    ProgressView()
                }
            }
            ForEach(store.items) { item in
                PendingDeletionCard(
                    item: item,
                    busyKey: store.busyKey,
                    isLoading: store.isLoading,
                    onKeep: { store.keepFiles(item) },
                    onDelete: { deleteCandidate = item }
                )
            }
            Text("确认删除会移除下载器任务并删除剩余的硬链接文件；保留文件会忽略本次缺失提醒，后续状态变化时会再次提示。")
                .font(.caption2)
                .foregroundColor(.secondary)
                .padding(.top, 2)
        }
    }

    private func messageBox(_ text: String, color: Color) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill")
                .font(.footnote)
                .foregroundColor(color)
            Text(text)
                .font(.footnote)
                .foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(10)
        .background(color.opacity(0.1))
        .cornerRadius(10)
    }
}

private struct PendingDeletionCard: View {
    let item: PendingDeletionItem
    let busyKey: String?
    let isLoading: Bool
    let onKeep: () -> Void
    let onDelete: () -> Void

    private var isBusy: Bool { busyKey == item.key }
    private var actionsDisabled: Bool { busyKey != nil || isLoading }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            VStack(alignment: .leading, spacing: 5) {
                Text(item.displayTitle)
                    .font(.headline)
                    .foregroundColor(.primary)
                    .fixedSize(horizontal: false, vertical: true)
                Text(metaLine)
                    .font(.caption)
                    .foregroundColor(.secondary)
                badges
            }
            if let sourcePaths = item.sourcePaths, !sourcePaths.isEmpty {
                pathSection("源文件", entries: sourcePaths)
            }
            if let libraries = item.libraries, !libraries.isEmpty {
                pathSection("库内硬链接", entries: libraries)
            }
            if let torrents = item.torrents, !torrents.isEmpty {
                torrentSection(torrents)
            }
            Divider()
            if isBusy {
                HStack(spacing: 8) {
                    ProgressView()
                    Text("正在处理…")
                        .font(.footnote)
                        .foregroundColor(.secondary)
                }
                .frame(maxWidth: .infinity, alignment: .center)
            } else {
                HStack(spacing: 10) {
                    actionButton("保留文件", foreground: .primary, background: Color(UIColor.secondarySystemBackground), action: onKeep)
                        .accessibilityLabel("保留文件并忽略本次提醒")
                    actionButton("确认删除", foreground: .red, background: Color.red.opacity(0.12), action: onDelete)
                        .accessibilityLabel("确认删除剩余文件和种子任务")
                }
                .disabled(actionsDisabled)
                .opacity(actionsDisabled ? 0.5 : 1)
            }
        }
        .padding(14)
        .background(Color(UIColor.systemBackground))
        .cornerRadius(14)
    }

    private var metaLine: String {
        var parts: [String] = []
        if !item.pendingSinceText.isEmpty {
            parts.append("检测于 \(item.pendingSinceText)")
        }
        if !item.sizeText.isEmpty {
            parts.append(item.sizeText)
        }
        return parts.isEmpty ? "等待处理" : parts.joined(separator: " · ")
    }

    @ViewBuilder
    private var badges: some View {
        if !badgeTitles.isEmpty {
            LazyVGrid(
                columns: [GridItem(.adaptive(minimum: 86), spacing: 6, alignment: .leading)],
                alignment: .leading,
                spacing: 6
            ) {
                ForEach(badgeTitles, id: \.self) { title in
                    badgeView(title)
                }
            }
        }
    }

    private func badgeView(_ title: String) -> some View {
        let severe = title.hasSuffix("缺失")
        let color: Color = severe ? .red : .orange
        return Text(title)
            .font(.caption2.weight(.semibold))
            .foregroundColor(color)
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(color.opacity(0.11))
            .clipShape(Capsule())
    }

    private var badgeTitles: [String] {
        var titles: [String] = []
        if !(item.missingSources ?? []).isEmpty {
            titles.append("源文件缺失")
        }
        if !(item.missingLibraries ?? []).isEmpty {
            titles.append("库内硬链接缺失")
        }
        if !(item.missingTorrents ?? []).isEmpty {
            titles.append("种子任务缺失")
        }
        if !(item.changedPaths ?? []).isEmpty {
            titles.append("文件状态已变化")
        }
        return titles
    }

    private func pathSection(_ title: String, entries: [PendingDeletionPath]) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            sectionTitle(title)
            ForEach(Array(entries.enumerated()), id: \.offset) { item in
                statusRow(
                    title: displayName(item.element.name, fallback: item.element.path, defaultText: "未命名文件"),
                    subtitle: item.element.path,
                    status: item.element.status
                )
            }
        }
    }

    private func torrentSection(_ entries: [PendingDeletionTorrent]) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            sectionTitle("种子任务")
            ForEach(Array(entries.enumerated()), id: \.offset) { item in
                statusRow(
                    title: displayName(item.element.name, fallback: item.element.identity, defaultText: "未命名种子"),
                    subtitle: torrentMeta(item.element),
                    status: item.element.status
                )
            }
        }
    }

    private func sectionTitle(_ title: String) -> some View {
        Text(title)
            .font(.caption2.weight(.semibold))
            .foregroundColor(.secondary)
            .padding(.top, 2)
    }

    private func statusRow(title: String, subtitle: String?, status: String?) -> some View {
        HStack(alignment: .top, spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.footnote.weight(.medium))
                    .foregroundColor(.primary)
                    .fixedSize(horizontal: false, vertical: true)
                if let subtitle = subtitle, !subtitle.isEmpty {
                    Text(subtitle)
                        .font(.caption2)
                        .foregroundColor(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            Spacer(minLength: 8)
            statusPill(status)
        }
        .padding(.vertical, 3)
    }

    private func statusPill(_ status: String?) -> some View {
        let color = statusColor(status)
        return Text(PendingDeletionFormat.statusLabel(status))
            .font(.caption2.weight(.semibold))
            .foregroundColor(color)
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(color.opacity(0.12))
            .clipShape(Capsule())
    }

    private func displayName(_ name: String?, fallback: String?, defaultText: String) -> String {
        let value = (name ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !value.isEmpty { return value }
        let fallbackValue = (fallback ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !fallbackValue.isEmpty {
            return URL(fileURLWithPath: fallbackValue).lastPathComponent
        }
        return defaultText
    }

    private func torrentMeta(_ entry: PendingDeletionTorrent) -> String {
        var parts: [String] = []
        if let manager = entry.manager, !manager.isEmpty {
            parts.append(manager)
        }
        if let hash = entry.hash, !hash.isEmpty {
            parts.append("hash \(String(hash.prefix(12)))")
        }
        return parts.joined(separator: " · ")
    }

    private func statusColor(_ status: String?) -> Color {
        switch status {
        case "ok", "present":
            return .green
        case "missing":
            return .red
        case "changed", "unknown":
            return .orange
        default:
            return .secondary
        }
    }

    private func actionButton(
        _ title: String,
        foreground: Color,
        background: Color,
        action: @escaping () -> Void
    ) -> some View {
        Button(action: action) {
            Text(title)
                .font(.subheadline.weight(.semibold))
                .foregroundColor(foreground)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 10)
                .background(background)
                .cornerRadius(10)
        }
        .buttonStyle(PlainButtonStyle())
    }
}
