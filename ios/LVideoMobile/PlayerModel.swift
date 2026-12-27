import Foundation
import AVFoundation
import Combine

final class PlayerModel: ObservableObject {
    let item: MediaItem
    private let client: APIClient
    let player = AVPlayer()

    var onRequestClose: (() -> Void)?

    @Published var quality: String
    @Published var mode: String = ""
    @Published var response: PlaybackResponse?
    @Published var isLoading = true
    @Published var isPlaying = false
    @Published var isBuffering = false
    @Published var isMuted = false
    @Published var isFullscreen = false
    @Published var displayTime: Double = 0
    @Published var duration: Double
    @Published var errorMessage: String?

    private var timeObserver: Any?
    private var itemStatusObservation: NSKeyValueObservation?
    private var timeControlObservation: NSKeyValueObservation?
    private var endObserver: NSObjectProtocol?
    private var currentItem: AVPlayerItem?
    private var sessionToken: String?
    private var requestSerial = 0
    private var startOffset: Double = 0
    private var pendingSeek: Double?
    private var autoPlayOnReady = true
    private var hasStarted = false
    private var stopped = false

    init(item: MediaItem, client: APIClient, initialQuality: String) {
        self.item = item
        self.client = client
        self.quality = initialQuality
        self.duration = max(0, item.media?.duration ?? 0)
        player.automaticallyWaitsToMinimizeStalling = true
        configureAudio()
        addObservers()
    }

    deinit {
        stopCurrentSession()
        if let observer = timeObserver {
            player.removeTimeObserver(observer)
        }
        itemStatusObservation?.invalidate()
        timeControlObservation?.invalidate()
        if let endObserver = endObserver {
            NotificationCenter.default.removeObserver(endObserver)
        }
        player.pause()
        player.replaceCurrentItem(with: nil)
    }

    func start() {
        guard !hasStarted else { return }
        hasStarted = true
        load(quality: quality, start: 0, autoPlay: true)
    }

    func retry() {
        load(quality: quality, start: displayTime, autoPlay: true)
    }

    func close() {
        stop()
        onRequestClose?()
    }

    func stop() {
        stopped = true
        requestSerial += 1
        player.pause()
        stopCurrentSession()
        isLoading = false
        isPlaying = false
        isBuffering = false
    }

    func togglePlay() {
        guard currentItem != nil, !isLoading else { return }
        if player.timeControlStatus == .playing || player.timeControlStatus == .waitingToPlayAtSpecifiedRate {
            player.pause()
            return
        }
        if duration > 0 && displayTime >= duration - 0.25 {
            if mode == "hls" {
                load(quality: quality, start: 0, autoPlay: true)
            } else {
                displayTime = 0
                player.seek(to: CMTime.zero)
                player.play()
            }
        } else {
            player.play()
        }
    }

    func toggleMute() {
        isMuted.toggle()
        player.isMuted = isMuted
    }

    func toggleFullscreen() {
        isFullscreen.toggle()
    }

    func setQuality(_ value: String) {
        guard ["original", "1080", "720", "480"].contains(value) else { return }
        guard value != quality else { return }
        let target = displayTime
        let shouldResume = isPlaying || player.timeControlStatus != .paused
        load(quality: value, start: target, autoPlay: shouldResume)
    }

    func seek(to target: Double) {
        guard !isLoading, currentItem != nil else { return }
        let upper = duration > 0 ? max(0, duration - 0.2) : max(0, target)
        let clamped = min(max(0, target), upper)
        if mode == "hls" {
            let shouldResume = isPlaying || player.timeControlStatus != .paused
            load(quality: quality, start: clamped, autoPlay: shouldResume)
        } else {
            displayTime = clamped
            player.seek(to: CMTime(seconds: clamped, preferredTimescale: 600), toleranceBefore: .zero, toleranceAfter: .zero)
        }
    }

    private func configureAudio() {
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .moviePlayback, options: [])
        try? session.setActive(true)
    }

    private func addObservers() {
        let interval = CMTime(seconds: 0.5, preferredTimescale: 600)
        timeObserver = player.addPeriodicTimeObserver(forInterval: interval, queue: .main) { [weak self] time in
            guard let self = self, !self.isLoading else { return }
            let seconds = CMTimeGetSeconds(time)
            guard seconds.isFinite, seconds >= 0 else { return }
            let base = self.mode == "hls" ? self.startOffset : 0
            let value = base + seconds
            let upper = self.duration > 0 ? self.duration : value
            self.displayTime = min(max(0, value), upper)
            self.isPlaying = self.player.timeControlStatus == .playing
            self.isBuffering = self.player.timeControlStatus == .waitingToPlayAtSpecifiedRate
        }
        timeControlObservation = player.observe(\.timeControlStatus, options: [.new]) { [weak self] player, _ in
            DispatchQueue.main.async {
                self?.isPlaying = player.timeControlStatus == .playing
                self?.isBuffering = player.timeControlStatus == .waitingToPlayAtSpecifiedRate
            }
        }
    }

    private func load(quality: String, start: Double, autoPlay: Bool) {
        guard !stopped else { return }
        requestSerial += 1
        let serial = requestSerial
        isLoading = true
        isBuffering = false
        errorMessage = nil
        self.quality = quality
        let target = max(0, start)
        displayTime = duration > 0 ? min(target, duration) : target

        stopCurrentSession()
        player.pause()
        itemStatusObservation?.invalidate()
        itemStatusObservation = nil
        if let endObserver = endObserver {
            NotificationCenter.default.removeObserver(endObserver)
            self.endObserver = nil
        }

        let direct = quality == "original" && item.canDirectPlay
        let requestedMode = direct ? "direct" : "transcode"
        client.play(itemID: item.id, mode: requestedMode, quality: quality, start: target) { [weak self] result in
            guard let self = self else { return }
            guard serial == self.requestSerial, !self.stopped else {
                if case .success(let data) = result, let token = data.session {
                    self.client.stopSession(token)
                }
                return
            }
            switch result {
            case .success(let data):
                self.apply(data, requestedStart: target, autoPlay: autoPlay)
            case .failure(let error):
                self.isLoading = false
                self.errorMessage = error.localizedDescription
            }
        }
    }

    private func apply(_ data: PlaybackResponse, requestedStart: Double, autoPlay: Bool) {
        response = data
        mode = data.kind
        let resolvedStart = data.start ?? requestedStart
        startOffset = data.kind == "hls" ? max(0, resolvedStart) : 0
        pendingSeek = data.kind == "direct" && requestedStart > 0 ? requestedStart : nil
        sessionToken = data.session
        autoPlayOnReady = autoPlay
        displayTime = data.kind == "hls" ? startOffset : requestedStart
        isLoading = true

        guard let url = client.resolveURL(data.url) else {
            isLoading = false
            errorMessage = "播放地址无效"
            return
        }
        let playerItem = AVPlayerItem(url: url)
        currentItem = playerItem
        itemStatusObservation?.invalidate()
        itemStatusObservation = playerItem.observe(\.status, options: [.new, .initial]) { [weak self] item, _ in
            DispatchQueue.main.async {
                self?.handleStatus(item.status, item: item)
            }
        }
        if let endObserver = endObserver {
            NotificationCenter.default.removeObserver(endObserver)
        }
        endObserver = NotificationCenter.default.addObserver(
            forName: .AVPlayerItemDidPlayToEndTime,
            object: playerItem,
            queue: .main
        ) { [weak self] _ in
            self?.isPlaying = false
            self?.isBuffering = false
            if let self = self, self.duration > 0 {
                self.displayTime = self.duration
            }
        }
        player.replaceCurrentItem(with: playerItem)
        player.isMuted = isMuted
    }

    private func handleStatus(_ status: AVPlayerItem.Status, item: AVPlayerItem) {
        guard currentItem === item else { return }
        switch status {
        case .readyToPlay:
            isLoading = false
            if let seek = pendingSeek {
                pendingSeek = nil
                let time = CMTime(seconds: seek, preferredTimescale: 600)
                player.seek(to: time, toleranceBefore: .zero, toleranceAfter: .zero) { [weak self] _ in
                    DispatchQueue.main.async {
                        guard let self = self, self.autoPlayOnReady else { return }
                        self.player.play()
                    }
                }
            } else if autoPlayOnReady {
                player.play()
            }
        case .failed:
            isLoading = false
            errorMessage = item.error?.localizedDescription ?? "视频加载失败"
        default:
            break
        }
    }

    private func stopCurrentSession() {
        guard let token = sessionToken else { return }
        sessionToken = nil
        client.stopSession(token)
    }
}
