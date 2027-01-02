import UIKit

enum PlaybackLauncher {
    static func play(
        _ item: MediaItem,
        client: APIClient,
        onDismiss: (() -> Void)? = nil
    ) {
        guard item.isPlayable else { return }
        let alwaysTranscode = UserDefaults.standard.object(forKey: "LVideoAlwaysTranscode") as? Bool ?? false
        let model = PlayerModel(
            item: item,
            client: client,
            initialQuality: initialQuality(for: item, alwaysTranscode: alwaysTranscode),
            allowDirectPlay: !alwaysTranscode
        )
        present(model, onDismiss: onDismiss)
    }

    /// 以系列/播放列表方式打开播放器。`items` 按播放顺序传入，`startIndex` 指定从哪一集开始；
    /// 当前集结束后会自动播放队列中的下一集。
    static func playSeries(
        _ items: [MediaItem],
        startIndex: Int = 0,
        client: APIClient,
        seriesTitle: String? = nil,
        onDismiss: (() -> Void)? = nil
    ) {
        guard !items.isEmpty else { return }
        let start = max(0, min(startIndex, items.count - 1))
        let first = items[start]
        guard first.isPlayable else { return }
        let alwaysTranscode = UserDefaults.standard.object(forKey: "LVideoAlwaysTranscode") as? Bool ?? false
        let model = PlayerModel(
            item: first,
            client: client,
            initialQuality: initialQuality(for: first, alwaysTranscode: alwaysTranscode),
            allowDirectPlay: !alwaysTranscode,
            playlist: items,
            isSeriesPlayback: true,
            seriesTitle: seriesTitle
        )
        present(model, onDismiss: onDismiss)
    }

    private static func present(_ model: PlayerModel, onDismiss: (() -> Void)?) {
        let controller = PlayerHostingController(model: model, onDismiss: onDismiss)
        DispatchQueue.main.async {
            guard let top = UIApplication.shared.lvideoTopViewController else { return }
            top.present(controller, animated: true)
        }
    }

    static func initialQuality(for item: MediaItem, alwaysTranscode: Bool) -> String {
        // 只对服务端确认可直接播放的封装/编码请求原画直连。
        // HEVC 10-bit MP4、MKV 等在 AVPlayer 中可能“有声音没画面”且不报错，
        // 不能只依赖失败回退，必须从一开始就走服务器转码。
        if !alwaysTranscode && item.canDirectPlay { return "original" }
        let height = item.video?.displayHeight ?? item.video?.height ?? 0
        if height >= 1080 { return "1080" }
        if height >= 720 { return "720" }
        return "480"
    }
}

extension UIApplication {
    var lvideoTopViewController: UIViewController? {
        let windows = connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
        let window = windows.first(where: { $0.isKeyWindow }) ?? windows.first
        var top = window?.rootViewController
        while let presented = top?.presentedViewController {
            top = presented
        }
        if let navigation = top as? UINavigationController {
            top = navigation.visibleViewController ?? navigation
        } else if let tab = top as? UITabBarController {
            top = tab.selectedViewController ?? tab
        }
        return top
    }
}
