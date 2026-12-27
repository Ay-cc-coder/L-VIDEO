import SwiftUI
import UIKit

final class PlayerOrientationState {
    static let shared = PlayerOrientationState()

    /// 全屏播放时让根控制器也允许横屏，避免系统仍按竖屏场景处理截图和方向。
    var allowsLandscape = false
}

final class RootHostingController: UIHostingController<LibraryView> {
    override var supportedInterfaceOrientations: UIInterfaceOrientationMask {
        PlayerOrientationState.shared.allowsLandscape ? .allButUpsideDown : .portrait
    }

    override var preferredInterfaceOrientationForPresentation: UIInterfaceOrientation {
        .portrait
    }
}
