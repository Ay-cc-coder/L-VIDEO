import UIKit

enum PlaybackLauncher {
    static func play(
        _ item: MediaItem,
        client: APIClient,
        onDismiss: (() -> Void)? = nil
    ) {
        guard item.isPlayable else { return }
        let alwaysTranscode = UserDefaults.standard.object(forKey: "LVideoAlwaysTranscode") as? Bool ?? true
        let model = PlayerModel(
            item: item,
            client: client,
            initialQuality: initialQuality(for: item, alwaysTranscode: alwaysTranscode),
            allowDirectPlay: !alwaysTranscode
        )
        let controller = PlayerHostingController(model: model, onDismiss: onDismiss)
        DispatchQueue.main.async {
            guard let top = UIApplication.shared.lvideoTopViewController else { return }
            top.present(controller, animated: true)
        }
    }

    static func initialQuality(for item: MediaItem, alwaysTranscode: Bool) -> String {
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
