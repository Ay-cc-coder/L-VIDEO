import Foundation
import Combine

/// 读取“延迟删除”待确认列表，并在用户选择保留或删除后刷新顶部提示。
final class PendingDeletionStore: ObservableObject {
    @Published private(set) var pendingCount = 0
    @Published private(set) var items: [PendingDeletionItem] = []
    @Published private(set) var taskErrors: [String] = []
    @Published private(set) var isLoading = false
    @Published private(set) var busyKey: String?
    @Published var errorMessage: String?
    @Published private(set) var statusMessage: String?

    let client: APIClient
    private var summarySequence = 0
    private var loadSequence = 0

    init(client: APIClient) {
        self.client = client
    }

    /// 顶部提示只需要轻量的摘要接口；打开面板时才请求完整状态。
    func refreshSummary() {
        summarySequence += 1
        let sequence = summarySequence
        client.linkSyncSummary { [weak self] result in
            guard let self = self, sequence == self.summarySequence else { return }
            if case .success(let summary) = result {
                self.pendingCount = max(0, summary.pending ?? 0)
            }
        }
    }

    /// 服务端会先强制刷新一次完整映射，可能耗时较长；请求在后台线程执行，
    /// 完成后自动回到主线程更新界面。
    func loadPending() {
        loadSequence += 1
        let sequence = loadSequence
        isLoading = true
        errorMessage = nil
        statusMessage = nil
        client.linkSyncPending { [weak self] result in
            guard let self = self, sequence == self.loadSequence else { return }
            self.isLoading = false
            switch result {
            case .success(let response):
                let loaded = response.items ?? []
                self.items = loaded
                self.taskErrors = response.taskErrors ?? []
                self.pendingCount = max(0, response.pending ?? loaded.count)
                self.errorMessage = nil
            case .failure(let error):
                self.errorMessage = error.localizedDescription
            }
        }
    }

    func confirmDelete(_ item: PendingDeletionItem) {
        guard busyKey == nil else { return }
        busyKey = item.key
        errorMessage = nil
        statusMessage = nil
        client.linkSyncDelete(key: item.key) { [weak self] result in
            self?.finishAction(item: item, result: result, successMessage: "已删除剩余的源文件和库内硬链接，并移除对应种子任务")
        }
    }

    func keepFiles(_ item: PendingDeletionItem) {
        guard busyKey == nil else { return }
        busyKey = item.key
        errorMessage = nil
        statusMessage = nil
        client.linkSyncIgnore(key: item.key) { [weak self] result in
            self?.finishAction(item: item, result: result, successMessage: "已保留文件并忽略本次提醒")
        }
    }

    private func finishAction(
        item: PendingDeletionItem,
        result: Result<LinkSyncActionResponse, Error>,
        successMessage: String
    ) {
        busyKey = nil
        switch result {
        case .success(let response):
            items.removeAll { $0.key == item.key }
            pendingCount = items.count
            let message = (response.message ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            statusMessage = message.isEmpty ? successMessage : message
            refreshSummary()
        case .failure(let error):
            errorMessage = error.localizedDescription
            refreshSummary()
        }
    }

    /// 切换服务器后旧服务器的待确认记录不再可信。
    func resetForServerChange() {
        summarySequence += 1
        loadSequence += 1
        pendingCount = 0
        items = []
        taskErrors = []
        errorMessage = nil
        statusMessage = nil
        isLoading = false
        busyKey = nil
    }
}
