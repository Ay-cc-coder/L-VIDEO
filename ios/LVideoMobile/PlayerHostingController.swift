import SwiftUI
import UIKit
import Combine

final class PlayerHostingController: UIHostingController<PlayerScreen> {
    private let model: PlayerModel
    private let onDismiss: (() -> Void)?
    private var cancellables = Set<AnyCancellable>()
    private var isClosing = false

    init(model: PlayerModel, onDismiss: (() -> Void)? = nil) {
        self.model = model
        self.onDismiss = onDismiss
        super.init(rootView: PlayerScreen(model: model))
        modalPresentationStyle = .fullScreen
        modalTransitionStyle = .crossDissolve
        modalPresentationCapturesStatusBarAppearance = true
        model.onRequestClose = { [weak self] in
            self?.closePlayer()
        }
    }

    @objc required dynamic init?(coder aDecoder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .black
        view.isOpaque = true
        view.clipsToBounds = true
        edgesForExtendedLayout = [.all]
        extendedLayoutIncludesOpaqueBars = true
        model.$isFullscreen
            .removeDuplicates()
            .dropFirst()
            .sink { [weak self] _ in
                // @Published 在属性真正写入前发出；等当前主线程轮次结束后
                // 再读取 isFullscreen，避免拿到旧的 supportedInterfaceOrientations。
                DispatchQueue.main.async { [weak self] in
                    guard let self = self else { return }
                    self.applyOrientation(fullscreen: self.model.isFullscreen)
                }
            }
            .store(in: &cancellables)
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        if isBeingDismissed || isMovingFromParent {
            PlayerOrientationState.shared.allowsLandscape = false
            model.stop()
        }
    }

    override var supportedInterfaceOrientations: UIInterfaceOrientationMask {
        model.isFullscreen ? .landscape : .portrait
    }

    override var prefersStatusBarHidden: Bool {
        true
    }

    override var prefersHomeIndicatorAutoHidden: Bool {
        true
    }

    deinit {
        PlayerOrientationState.shared.allowsLandscape = false
    }

    private func closePlayer() {
        if isClosing { return }
        isClosing = true
        let scene = view.window?.windowScene
        PlayerOrientationState.shared.allowsLandscape = false
        if model.isFullscreen {
            model.stop()
            model.isFullscreen = false
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { [weak self] in
                self?.dismiss(animated: true) { [weak self] in
                    Self.forcePortrait(in: scene)
                    self?.onDismiss?()
                }
            }
        } else {
            model.stop()
            dismiss(animated: true) { [weak self] in
                Self.forcePortrait(in: scene)
                self?.onDismiss?()
            }
        }
    }

    private static func forcePortrait(in scene: UIWindowScene?) {
        if #available(iOS 16.0, *) {
            scene?.requestGeometryUpdate(.iOS(interfaceOrientations: .portrait)) { _ in }
        } else {
            UIDevice.current.setValue(UIInterfaceOrientation.portrait.rawValue, forKey: "orientation")
            UIViewController.attemptRotationToDeviceOrientation()
        }
    }

    private func applyOrientation(fullscreen: Bool) {
        PlayerOrientationState.shared.allowsLandscape = fullscreen
        if #available(iOS 16.0, *) {
            setNeedsUpdateOfSupportedInterfaceOrientations()
            view.window?.rootViewController?.setNeedsUpdateOfSupportedInterfaceOrientations()
            guard let scene = view.window?.windowScene else { return }
            let mask: UIInterfaceOrientationMask = fullscreen ? .landscape : .portrait
            scene.requestGeometryUpdate(.iOS(interfaceOrientations: mask)) { _ in }
        } else {
            let orientation: UIInterfaceOrientation = fullscreen ? .landscapeRight : .portrait
            UIDevice.current.setValue(orientation.rawValue, forKey: "orientation")
            UIViewController.attemptRotationToDeviceOrientation()
        }
        setNeedsStatusBarAppearanceUpdate()
        setNeedsUpdateOfHomeIndicatorAutoHidden()
    }
}
