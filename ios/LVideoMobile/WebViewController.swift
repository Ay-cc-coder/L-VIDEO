import UIKit
import WebKit
import AVFoundation

final class WebViewController: UIViewController {
    private let serverURLKey = "LVideoServerURL"
    private let defaultServerURL = "http://192.168.5.221:18888/"

    private var webView: WKWebView!
    private var didPresentErrorForCurrentLoad = false
    private var playerIsOpen = false

    override func viewDidLoad() {
        super.viewDidLoad()
        try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .moviePlayback, options: [])
        configureNavigation()
        configureWebView()
        loadServer()
    }

    override var prefersHomeIndicatorAutoHidden: Bool {
        return playerIsOpen
    }

    deinit {
        webView?.configuration.userContentController.removeScriptMessageHandler(forName: "playerState")
    }

    private func configureNavigation() {
        title = "L-VIDEO"
        navigationItem.largeTitleDisplayMode = .never
        navigationItem.leftBarButtonItem = UIBarButtonItem(
            barButtonSystemItem: .refresh,
            target: self,
            action: #selector(reloadFromOrigin)
        )
        navigationItem.rightBarButtonItem = UIBarButtonItem(
            title: "服务器",
            style: .plain,
            target: self,
            action: #selector(editServer)
        )
        navigationController?.navigationBar.prefersLargeTitles = false
        navigationController?.navigationBar.isTranslucent = false
        navigationController?.navigationBar.tintColor = UIColor(red: 0.68, green: 0.47, blue: 0.10, alpha: 1.0)
        if #available(iOS 13.0, *) {
            let appearance = UINavigationBarAppearance()
            appearance.configureWithOpaqueBackground()
            appearance.backgroundColor = .systemBackground
            navigationController?.navigationBar.standardAppearance = appearance
            navigationController?.navigationBar.scrollEdgeAppearance = appearance
        }
    }

    private func configureWebView() {
        let configuration = WKWebViewConfiguration()
        configuration.allowsInlineMediaPlayback = true
        configuration.mediaTypesRequiringUserActionForPlayback = []
        configuration.allowsAirPlayForMediaPlayback = true
        configuration.allowsPictureInPictureMediaPlayback = true

        let controller = WKUserContentController()
        controller.add(self, name: "playerState")
        controller.addUserScript(
            WKUserScript(
                source: Self.playerStateScript,
                injectionTime: .atDocumentEnd,
                forMainFrameOnly: true
            )
        )
        configuration.userContentController = controller

        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.translatesAutoresizingMaskIntoConstraints = false
        webView.isOpaque = true
        webView.backgroundColor = .systemBackground
        webView.scrollView.backgroundColor = .systemBackground
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        webView.scrollView.keyboardDismissMode = .interactive
        webView.allowsBackForwardNavigationGestures = true
        self.webView = webView
        view.addSubview(webView)

        NSLayoutConstraint.activate([
            webView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor),
            webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            webView.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor),
        ])
    }

    private var savedServerURL: URL? {
        guard let text = UserDefaults.standard.string(forKey: serverURLKey) else { return nil }
        return normalizedServerURL(from: text)
    }

    private func loadServer() {
        let url = savedServerURL ?? normalizedServerURL(from: defaultServerURL)
        guard let url = url else { return }
        didPresentErrorForCurrentLoad = false
        var request = URLRequest(url: url, cachePolicy: .useProtocolCachePolicy, timeoutInterval: 15)
        request.setValue("LVideoMobile/0.1.0", forHTTPHeaderField: "X-LVideo-Client")
        webView.load(request)
    }

    @objc private func reloadFromOrigin() {
        didPresentErrorForCurrentLoad = false
        if webView.url != nil {
            webView.reloadFromOrigin()
        } else {
            loadServer()
        }
    }

    @objc private func editServer() {
        guard presentedViewController == nil else { return }
        let existing = UserDefaults.standard.string(forKey: serverURLKey) ?? defaultServerURL
        let alert = UIAlertController(
            title: "服务器地址",
            message: "输入 L-VIDEO 地址，例如 http://192.168.5.221:18888/",
            preferredStyle: .alert
        )
        alert.addTextField { [weak self] field in
            field.text = existing
            field.placeholder = self?.defaultServerURL
            field.keyboardType = .URL
            field.autocapitalizationType = .none
            field.autocorrectionType = .no
            field.clearButtonMode = .whileEditing
        }
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        alert.addAction(UIAlertAction(title: "打开", style: .default) { [weak self, weak alert] _ in
            guard let self = self, let text = alert?.textFields?.first?.text else { return }
            guard let url = self.normalizedServerURL(from: text) else {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                    self?.showMessage(title: "地址无效", message: "请输入 http:// 或 https:// 开头、包含服务器地址的有效 URL。")
                }
                return
            }
            UserDefaults.standard.set(url.absoluteString, forKey: self.serverURLKey)
            self.loadServer()
        })
        present(alert, animated: true)
    }

    private func normalizedServerURL(from input: String) -> URL? {
        var text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return nil }
        if !text.contains("://") {
            text = "http://" + text
        }
        guard var components = URLComponents(string: text),
              let scheme = components.scheme?.lowercased(),
              scheme == "http" || scheme == "https",
              let host = components.host,
              !host.isEmpty else {
            return nil
        }
        components.fragment = nil
        if components.path.isEmpty {
            components.path = "/"
        }
        return components.url
    }

    private func handleNavigationError(_ error: Error, title: String) {
        let nsError = error as NSError
        if nsError.domain == NSURLErrorDomain && (nsError.code == NSURLErrorCancelled || nsError.code == 102) {
            return
        }
        guard !didPresentErrorForCurrentLoad else { return }
        didPresentErrorForCurrentLoad = true
        guard presentedViewController == nil else { return }

        let alert = UIAlertController(
            title: title,
            message: nsError.localizedDescription,
            preferredStyle: .alert
        )
        alert.addAction(UIAlertAction(title: "重试", style: .default) { [weak self] _ in
            self?.loadServer()
        })
        alert.addAction(UIAlertAction(title: "服务器地址", style: .default) { [weak self] _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                self?.editServer()
            }
        })
        alert.addAction(UIAlertAction(title: "取消", style: .cancel))
        present(alert, animated: true)
    }

    private func showMessage(title: String, message: String) {
        guard presentedViewController == nil else { return }
        let alert = UIAlertController(title: title, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "好", style: .default))
        present(alert, animated: true)
    }

    private static let playerStateScript = """
    (function () {
      function notify() {
        var layer = document.getElementById('playerLayer');
        var open = !!(layer && !layer.hidden);
        if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.playerState) {
          window.webkit.messageHandlers.playerState.postMessage(open);
        }
      }
      var layer = document.getElementById('playerLayer');
      if (layer) {
        new MutationObserver(notify).observe(layer, { attributes: true, attributeFilter: ['hidden'] });
        notify();
        return;
      }
      var observer = new MutationObserver(function () {
        var next = document.getElementById('playerLayer');
        if (!next) return;
        observer.disconnect();
        new MutationObserver(notify).observe(next, { attributes: true, attributeFilter: ['hidden'] });
        notify();
      });
      observer.observe(document.documentElement, { childList: true, subtree: true });
    })();
    """
}

extension WebViewController: WKNavigationDelegate {
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        handleNavigationError(error, title: "页面加载失败")
    }

    func webView(
        _ webView: WKWebView,
        didFailProvisionalNavigation navigation: WKNavigation!,
        withError error: Error
    ) {
        handleNavigationError(error, title: "无法连接服务器")
    }
}

extension WebViewController: WKScriptMessageHandler {
    func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        guard message.name == "playerState" else { return }
        let open = (message.body as? Bool) ?? false
        playerIsOpen = open
        navigationController?.setNavigationBarHidden(open, animated: true)
        setNeedsUpdateOfHomeIndicatorAutoHidden()
    }
}

extension WebViewController: WKUIDelegate {
    func webView(
        _ webView: WKWebView,
        runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping () -> Void
    ) {
        guard presentedViewController == nil else {
            completionHandler()
            return
        }
        let alert = UIAlertController(title: "提示", message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "好", style: .default) { _ in completionHandler() })
        present(alert, animated: true)
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping (Bool) -> Void
    ) {
        guard presentedViewController == nil else {
            completionHandler(false)
            return
        }
        let alert = UIAlertController(title: "确认", message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel) { _ in completionHandler(false) })
        alert.addAction(UIAlertAction(title: "确定", style: .default) { _ in completionHandler(true) })
        present(alert, animated: true)
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptTextInputPanelWithPrompt prompt: String,
        defaultText: String?,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping (String?) -> Void
    ) {
        guard presentedViewController == nil else {
            completionHandler(nil)
            return
        }
        let alert = UIAlertController(title: prompt, message: nil, preferredStyle: .alert)
        alert.addTextField { field in
            field.text = defaultText
            field.autocapitalizationType = .none
            field.autocorrectionType = .no
        }
        alert.addAction(UIAlertAction(title: "取消", style: .cancel) { _ in completionHandler(nil) })
        alert.addAction(UIAlertAction(title: "确定", style: .default) { [weak alert] _ in
            completionHandler(alert?.textFields?.first?.text)
        })
        present(alert, animated: true)
    }
}
