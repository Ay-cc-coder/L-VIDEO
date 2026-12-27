import UIKit
import SwiftUI

final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(
        _ scene: UIScene,
        willConnectTo session: UISceneSession,
        options connectionOptions: UIScene.ConnectionOptions
    ) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        window.backgroundColor = .systemBackground
        let root = RootHostingController(rootView: LibraryView())
        root.view.backgroundColor = .systemGroupedBackground
        window.rootViewController = root
        window.makeKeyAndVisible()
        self.window = window
    }
}
