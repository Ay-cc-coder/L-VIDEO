import Foundation
import AVFoundation
import Combine
import UIKit

final class PlayerModel: ObservableObject {
    /// 当前剧集。系列播放时会在每集结束后更新。
    @Published private(set) var item: MediaItem
    private let client: APIClient
    private let allowDirectPlay: Bool
    let player = AVPlayer()

    var onRequestClose: (() -> Void)?

    /// 系列播放队列及当前位置。单视频播放时队列只包含当前视频。
    private let playlist: [MediaItem]
    private var playlistIndex: Int
    private let isSeriesPlayback: Bool
    let seriesTitle: String?

    @Published var quality: String
    @Published var mode: String = ""
    @Published var response: PlaybackResponse?
    @Published var isLoading = true
    @Published var isPlaying = false
    @Published var isBuffering = false
    @Published var isMuted = false
    @Published var isFullscreen = false
    @Published var isFastForwarding = false
    @Published var displayTime: Double = 0
    @Published var subtitleTracks: [SubtitleTrack]
    @Published var selectedSubtitleID: String?
    @Published var subtitleCues: [SubtitleCue] = []
    @Published var subtitleOffset: Double = 0
    @Published var subtitleLoading = false
    @Published var subtitleError: String?
    @Published var duration: Double
    @Published var errorMessage: String?
    /// 系列最后一集播放完毕；仅系列播放时使用，单视频播放不会置位。
    @Published private(set) var playlistCompleted = false

    private var timeObserver: Any?
    private var itemStatusObservation: NSKeyValueObservation?
    private var timeControlObservation: NSKeyValueObservation?
    private var endObserver: NSObjectProtocol?
    private var currentItem: AVPlayerItem?
    private var sessionToken: String?
    private var requestSerial = 0
    private var startOffset: Double = 0
    private var hlsWindowEnd: Double?
    private var pendingSeek: Double?
    private var autoPlayOnReady = true
    private var hasStarted = false
    private var stopped = false
    private var lastLoadRequestedDirect = false
    private var directFallbackWorkItem: DispatchWorkItem?
    private var directVideoCheckWorkItem: DispatchWorkItem?
    private var lastProgressSaveAt = Date.distantPast
    private var backgroundObserver: NSObjectProtocol?
    private var subtitleRequestSerial = 0
    private var prefetchSerial = 0
    private var prefetchInFlight = false
    private var prefetchStart: Double?
    private var prefetchAttemptedFor: Double?
    private var prefetchedResponse: PlaybackResponse?
    private var prefetchedSessionToken: String?

    init(
        item: MediaItem,
        client: APIClient,
        initialQuality: String,
        allowDirectPlay: Bool,
        playlist: [MediaItem] = [],
        isSeriesPlayback: Bool = false,
        seriesTitle: String? = nil
    ) {
        let queue = playlist.isEmpty ? [item] : playlist
        let queueIndex = queue.firstIndex(where: { $0.id == item.id }) ?? 0
        self.item = item
        self.client = client
        self.allowDirectPlay = allowDirectPlay
        self.playlist = queue
        self.playlistIndex = queueIndex
        self.isSeriesPlayback = isSeriesPlayback
        self.seriesTitle = seriesTitle
        self.quality = initialQuality
        self.duration = max(0, item.media?.duration ?? 0)
        self.subtitleTracks = item.subtitles ?? []
        player.automaticallyWaitsToMinimizeStalling = true
        configureAudio()
        addObservers()
        backgroundObserver = NotificationCenter.default.addObserver(
            forName: UIApplication.didEnterBackgroundNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            self?.endFastForward()
            self?.saveProgress(finished: false, force: true)
        }
    }

    deinit {
        cancelDirectFallbackTimer()
        cancelDirectVideoCheck()
        cancelPrefetch()
        stopCurrentSession()
        if let observer = timeObserver {
            player.removeTimeObserver(observer)
        }
        itemStatusObservation?.invalidate()
        timeControlObservation?.invalidate()
        if let endObserver = endObserver {
            NotificationCenter.default.removeObserver(endObserver)
        }
        if let backgroundObserver = backgroundObserver {
            NotificationCenter.default.removeObserver(backgroundObserver)
        }
        player.pause()
        player.replaceCurrentItem(with: nil)
    }

    func start() {
        guard !hasStarted else { return }
        hasStarted = true
        isLoading = true
        autoSelectSubtitleIfNeeded()
        client.progress(itemID: item.id) { [weak self] result in
            guard let self = self, !self.stopped else { return }
            let record: PlaybackProgress?
            if case .success(let response) = result {
                record = response.item
            } else {
                record = self.item.progress
            }
            let startTime = self.resumeStart(from: record)
            self.load(quality: self.quality, start: startTime, autoPlay: true)
        }
    }

    private func resumeStart(from progress: PlaybackProgress?) -> Double {
        guard let progress = progress, progress.finished != true else { return 0 }
        let position = max(0, progress.position)
        let progressDuration = progress.duration > 0
            ? progress.duration
            : max(0, item.media?.duration ?? 0)
        guard position >= 3 else { return 0 }
        if progressDuration > 0 && (
            position / progressDuration >= 0.95
            || (progressDuration > 10 && position >= progressDuration - 5)
        ) {
            return 0
        }
        return position
    }

    func retry() {
        load(quality: quality, start: displayTime, autoPlay: true)
    }

    func close() {
        stop()
        onRequestClose?()
    }

    func stop() {
        saveProgress(finished: false, force: true)
        endFastForward()
        stopped = true
        requestSerial += 1
        cancelDirectFallbackTimer()
        cancelDirectVideoCheck()
        cancelPrefetch()
        player.pause()
        stopCurrentSession()
        isLoading = false
        isPlaying = false
        isBuffering = false
    }

    func togglePlay() {
        guard currentItem != nil, !isLoading else { return }
        endFastForward()
        if player.timeControlStatus == .playing || player.timeControlStatus == .waitingToPlayAtSpecifiedRate {
            saveProgress(finished: false, force: true)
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

    @discardableResult
    func beginFastForward() -> Bool {
        guard currentItem != nil, !isLoading, !stopped else { return false }
        guard player.timeControlStatus == .playing
            || player.timeControlStatus == .waitingToPlayAtSpecifiedRate else { return false }
        guard !isFastForwarding else { return true }
        isFastForwarding = true
        player.rate = 2.0
        return true
    }

    func endFastForward() {
        guard isFastForwarding else { return }
        isFastForwarding = false
        player.rate = 1.0
    }

    func selectSubtitle(_ track: SubtitleTrack?) {
        subtitleRequestSerial += 1
        let serial = subtitleRequestSerial
        subtitleError = nil
        guard let track = track else {
            selectedSubtitleID = nil
            subtitleCues = []
            subtitleLoading = false
            saveSubtitlePreference(nil)
            return
        }
        guard let url = client.resolveURL(track.url) else {
            selectedSubtitleID = nil
            subtitleCues = []
            subtitleLoading = false
            subtitleError = "字幕地址无效"
            return
        }
        selectedSubtitleID = track.id
        saveSubtitlePreference(track)
        subtitleCues = []
        subtitleLoading = true
        client.fetchSubtitle(url: url) { [weak self] result in
            guard let self = self, serial == self.subtitleRequestSerial else { return }
            switch result {
            case .success(let text):
                DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                    let cues = SubtitleParser.parse(text)
                    DispatchQueue.main.async {
                        guard let self = self, serial == self.subtitleRequestSerial else { return }
                        self.subtitleLoading = false
                        self.subtitleCues = cues
                        if cues.isEmpty {
                            self.subtitleError = "字幕为空或格式无法解析"
                        }
                    }
                }
            case .failure(let error):
                self.subtitleLoading = false
                self.subtitleCues = []
                self.subtitleError = error.localizedDescription
            }
        }
    }

    func adjustSubtitleOffset(by delta: Double) {
        let next = min(60, max(-60, subtitleOffset + delta))
        subtitleOffset = (next * 10).rounded() / 10
    }

    func resetSubtitleOffset() {
        subtitleOffset = 0
    }

    func subtitleText(at time: Double) -> String? {
        guard selectedSubtitleID != nil, !subtitleCues.isEmpty else { return nil }
        let adjusted = time - subtitleOffset
        var lines: [String] = []
        for cue in subtitleCues {
            if cue.start > adjusted { break }
            if adjusted <= cue.end {
                lines.append(cue.text)
            }
        }
        guard !lines.isEmpty else { return nil }
        return lines.joined(separator: "\n")
    }

    private var subtitleEnabledDefaultsKey: String {
        "LVideo.subtitle.enabled.\(item.id)"
    }

    private var subtitleTrackDefaultsKey: String {
        "LVideo.subtitle.track.\(item.id)"
    }

    private func autoSelectSubtitleIfNeeded() {
        guard !subtitleTracks.isEmpty else { return }
        let defaults = UserDefaults.standard
        let hasPreference = defaults.object(forKey: subtitleEnabledDefaultsKey) != nil
        if hasPreference && !defaults.bool(forKey: subtitleEnabledDefaultsKey) {
            selectedSubtitleID = nil
            return
        }
        if hasPreference,
           let savedID = defaults.string(forKey: subtitleTrackDefaultsKey),
           let saved = subtitleTracks.first(where: { $0.id == savedID }) {
            selectSubtitle(saved)
            return
        }
        guard selectedSubtitleID == nil, let track = preferredSubtitleTrack() else { return }
        selectSubtitle(track)
    }

    private func saveSubtitlePreference(_ track: SubtitleTrack?) {
        let defaults = UserDefaults.standard
        defaults.set(track != nil, forKey: subtitleEnabledDefaultsKey)
        if let track = track {
            defaults.set(track.id, forKey: subtitleTrackDefaultsKey)
        } else {
            defaults.removeObject(forKey: subtitleTrackDefaultsKey)
        }
    }

    private func preferredSubtitleTrack() -> SubtitleTrack? {
        if let chinese = subtitleTracks.first(where: { track in
            if let language = track.language?.lowercased(), language.hasPrefix("zh") {
                return true
            }
            let label = track.label
            return label.contains("中文") || label.contains("简体") || label.contains("繁体")
        }) {
            return chinese
        }
        if let defaultTrack = subtitleTracks.first(where: { $0.isDefault == true }) {
            return defaultTrack
        }
        return subtitleTracks.first
    }

    func setQuality(_ value: String) {
        guard ["original", "1080", "720", "480"].contains(value) else { return }
        guard value != quality else { return }
        saveProgress(finished: false, force: true)
        let target = displayTime
        let shouldResume = isPlaying || player.timeControlStatus != .paused
        load(quality: value, start: target, autoPlay: shouldResume)
    }

    func seek(to target: Double) {
        guard !isLoading, currentItem != nil else { return }
        let upper = duration > 0 ? max(0, duration - 0.2) : max(0, target)
        let clamped = min(max(0, target), upper)
        endFastForward()
        saveProgress(finished: false, force: true)
        if mode == "hls" {
            let shouldResume = isPlaying || player.timeControlStatus != .paused
            let sessionStart = max(0, startOffset)
            let sessionEnd = hlsWindowEnd ?? duration
            let relative = max(0, clamped - sessionStart)
            // EVENT 窗口会持续增长。只有目标已在 AVPlayer 已生成/可寻址范围内时
            // 才复用当前会话；否则直接向服务端请求目标位置的新窗口，首分片到达即可播放。
            if clamped >= sessionStart - 0.05
                && clamped <= sessionEnd - 0.05
                && currentItemCanSeek(to: relative) {
                displayTime = clamped
                player.seek(
                    to: CMTime(seconds: relative, preferredTimescale: 600),
                    toleranceBefore: .zero,
                    toleranceAfter: .zero
                )
                if shouldResume && player.timeControlStatus == .paused {
                    player.play()
                }
                return
            }
            load(quality: quality, start: clamped, autoPlay: shouldResume)
        } else {
            displayTime = clamped
            player.seek(to: CMTime(seconds: clamped, preferredTimescale: 600), toleranceBefore: .zero, toleranceAfter: .zero)
        }
    }

    private func currentItemCanSeek(to seconds: Double) -> Bool {
        guard seconds >= 0, let current = player.currentItem else { return false }
        for value in current.seekableTimeRanges {
            let range = value.timeRangeValue
            let start = CMTimeGetSeconds(range.start)
            let end = start + CMTimeGetSeconds(range.duration)
            if start.isFinite && end.isFinite && seconds >= start && seconds <= end - 0.15 {
                return true
            }
        }
        return false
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
            self.maybeScheduleNextWindowPrefetch()
            if self.isPlaying {
                self.saveProgress(finished: false)
            }
        }
        timeControlObservation = player.observe(\.timeControlStatus, options: [.new]) { [weak self] player, _ in
            DispatchQueue.main.async {
                self?.isPlaying = player.timeControlStatus == .playing
                self?.isBuffering = player.timeControlStatus == .waitingToPlayAtSpecifiedRate
            }
        }
    }

    private func load(quality: String, start: Double, autoPlay: Bool, allowDirect: Bool = true) {
        guard !stopped else { return }
        endFastForward()
        requestSerial += 1
        let serial = requestSerial
        isLoading = true
        isBuffering = false
        errorMessage = nil
        self.quality = quality
        let target = max(0, start)
        displayTime = duration > 0 ? min(target, duration) : target

        cancelDirectFallbackTimer()
        cancelDirectVideoCheck()
        cancelPrefetch()
        stopCurrentSession()
        player.pause()
        itemStatusObservation?.invalidate()
        itemStatusObservation = nil
        if let endObserver = endObserver {
            NotificationCenter.default.removeObserver(endObserver)
            self.endObserver = nil
        }

        let direct = quality == "original" && item.canDirectPlay && allowDirectPlay && allowDirect
        lastLoadRequestedDirect = direct
        let requestedMode = direct ? "direct" : "transcode"
        // 原生端使用单个持续增长的 EVENT HLS 会话。不再每 60 秒结束并替换
        // AVPlayerItem，避免窗口边界处的卡顿；服务端首分片就绪即返回。
        client.play(itemID: item.id, mode: requestedMode, quality: quality, start: target, continuous: true) { [weak self] result in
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
                if direct {
                    self.load(
                        quality: self.transcodeQuality(for: self.item),
                        start: target,
                        autoPlay: autoPlay,
                        allowDirect: false
                    )
                    return
                }
                self.isLoading = false
                self.errorMessage = error.localizedDescription
            }
        }
    }

    private func transcodeQuality(for item: MediaItem) -> String {
        let height = item.video?.displayHeight ?? item.video?.height ?? 0
        if height >= 1080 { return "1080" }
        if height >= 720 { return "720" }
        return "480"
    }

    private func fallbackFromDirectFailure() -> Bool {
        guard lastLoadRequestedDirect, allowDirectPlay, !stopped else { return false }
        cancelDirectVideoCheck()
        let start = displayTime
        load(
            quality: transcodeQuality(for: item),
            start: start,
            autoPlay: true,
            allowDirect: false
        )
        return true
    }

    private func cancelDirectFallbackTimer() {
        directFallbackWorkItem?.cancel()
        directFallbackWorkItem = nil
    }

    private func cancelDirectVideoCheck() {
        directVideoCheckWorkItem?.cancel()
        directVideoCheckWorkItem = nil
    }

    /// 直连播放时 AVPlayer 可能在视频轨不可解码时仍然进入 readyToPlay，
    /// 只播放音频而不报错。稍等片刻检查视频轨是否真的可用，否则主动切换转码。
    private func scheduleDirectVideoCheck() {
        cancelDirectVideoCheck()
        let work = DispatchWorkItem { [weak self] in
            guard let self = self,
                  !self.stopped,
                  self.mode == "direct",
                  self.lastLoadRequestedDirect,
                  let item = self.player.currentItem,
                  item.status == .readyToPlay else { return }
            if !self.directItemHasVideo(item) {
                _ = self.fallbackFromDirectFailure()
            }
        }
        directVideoCheckWorkItem = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0, execute: work)
    }

    private func directItemHasVideo(_ item: AVPlayerItem) -> Bool {
        let size = item.presentationSize
        guard size.width > 0, size.height > 0 else { return false }
        let videoTracks = item.tracks.compactMap { $0.assetTrack }.filter { $0.mediaType == .video }
        guard !videoTracks.isEmpty else { return false }
        return videoTracks.contains { $0.isPlayable }
    }

    private func apply(_ data: PlaybackResponse, requestedStart: Double, autoPlay: Bool) {
        response = data
        mode = data.kind
        let resolvedStart = data.start ?? requestedStart
        startOffset = data.kind == "hls" ? max(0, resolvedStart) : 0
        hlsWindowEnd = nil
        pendingSeek = data.kind == "direct" && requestedStart > 0 ? requestedStart : nil
        sessionToken = data.session
        autoPlayOnReady = autoPlay
        displayTime = data.kind == "hls" ? startOffset : requestedStart
        if data.kind == "hls" {
            // 当前默认使用持续 EVENT 会话，服务端不返回 window_end；
            // 保留对旧服务端有限窗口响应的兼容处理。
            hlsWindowEnd = data.windowEnd
            if let seek = data.seek, seek > 0.05 {
                pendingSeek = max(0, seek - startOffset)
                displayTime = seek
            }
        }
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
            self?.handlePlaybackEnded()
        }
        player.replaceCurrentItem(with: playerItem)
        player.isMuted = isMuted
        cancelDirectFallbackTimer()
        cancelDirectVideoCheck()
        if data.kind == "direct" {
            let work = DispatchWorkItem { [weak self] in
                guard let self = self,
                      !self.stopped,
                      self.isLoading,
                      self.mode == "direct",
                      self.lastLoadRequestedDirect else { return }
                _ = self.fallbackFromDirectFailure()
            }
            directFallbackWorkItem = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 5.0, execute: work)
        }
    }

    /// AVPlayer 播放到结尾。需要区分“当前窗口结束”和“整集播放结束”：
    /// 前者继续加载同一集的下一段 60 秒窗口，后者保存本集看完并推进系列队列。
    private func handlePlaybackEnded() {
        guard !stopped else { return }
        endFastForward()
        isPlaying = false
        isBuffering = false

        if mode == "hls",
           let windowEnd = hlsWindowEnd,
           windowEnd < duration - 0.5 {
            // 兼容仍返回有限窗口的旧服务端：窗口末尾自动接下一段，
            // 不能当成整个视频结束。持续 EVENT 会话没有 window_end，不会走这里。
            displayTime = windowEnd
            saveProgress(finished: false, force: true)
            if consumePrefetchedResponse(expectedStart: windowEnd) {
                return
            }
            load(quality: quality, start: windowEnd, autoPlay: true)
            return
        }

        // 真正的整集结尾：先按“已看完”保存当前视频进度。
        if duration > 0 {
            displayTime = duration
        }
        saveProgress(finished: true, force: true)
        advanceAfterEpisodeFinished()
    }

    /// 系列播放时自动切到下一集；单视频播放或最后一集结束后不切集。
    private func advanceAfterEpisodeFinished() {
        guard !stopped, isSeriesPlayback else { return }
        var nextIndex = playlistIndex + 1
        // 队列里可能混入无法识别的文件，跳过它们继续找下一集。
        while nextIndex < playlist.count && !playlist[nextIndex].isPlayable {
            nextIndex += 1
        }
        guard nextIndex < playlist.count else {
            playlistCompleted = true
            return
        }
        playlistIndex = nextIndex
        switchToEpisode(playlist[nextIndex])
    }

    /// 切换到队列中的下一集：从 0 开始播放，并重置为这一集自己的时长、字幕和画质。
    private func switchToEpisode(_ next: MediaItem) {
        endFastForward()
        item = next
        duration = max(0, next.media?.duration ?? 0)
        displayTime = 0
        playlistCompleted = false
        lastProgressSaveAt = .distantPast
        pendingSeek = nil

        // 取消上一集还在进行的字幕加载，清除字幕状态；后续 autoSelectSubtitleIfNeeded
        // 会按新一集的 item.id 读取各自记住的字幕开关/轨道。
        subtitleRequestSerial += 1
        selectedSubtitleID = nil
        subtitleCues = []
        subtitleOffset = 0
        subtitleError = nil
        subtitleLoading = false
        subtitleTracks = next.subtitles ?? []
        response = nil

        quality = qualityForNextEpisode(next)
        autoSelectSubtitleIfNeeded()
        load(quality: quality, start: 0, autoPlay: true)
    }

    private func qualityForNextEpisode(_ next: MediaItem) -> String {
        guard quality == "original" else { return quality }
        if allowDirectPlay && next.canDirectPlay { return "original" }
        let height = next.video?.displayHeight ?? next.video?.height ?? 0
        if height >= 1080 { return "1080" }
        if height >= 720 { return "720" }
        return "480"
    }

    private func cancelPrefetch() {
        prefetchSerial += 1
        prefetchInFlight = false
        prefetchStart = nil
        prefetchAttemptedFor = nil
        prefetchedResponse = nil
        if let token = prefetchedSessionToken {
            client.stopSession(token)
        }
        prefetchedSessionToken = nil
    }

    private func maybeScheduleNextWindowPrefetch() {
        guard mode == "hls",
              !prefetchInFlight,
              prefetchedResponse == nil,
              let windowEnd = hlsWindowEnd,
              windowEnd < duration - 0.5,
              prefetchAttemptedFor != windowEnd,
              displayTime >= windowEnd - 15.0,
              !stopped else { return }
        scheduleNextWindowPrefetch()
    }

    private func scheduleNextWindowPrefetch() {
        guard mode == "hls",
              let windowEnd = hlsWindowEnd,
              windowEnd < duration - 0.5,
              !stopped else { return }
        cancelPrefetch()
        let serial = prefetchSerial
        prefetchInFlight = true
        prefetchStart = windowEnd
        prefetchAttemptedFor = windowEnd
        client.play(
            itemID: item.id,
            mode: "transcode",
            quality: quality,
            start: windowEnd,
            window: 60.0
        ) { [weak self] result in
            DispatchQueue.main.async {
                guard let self = self else { return }
                if serial != self.prefetchSerial || self.stopped {
                    if case .success(let data) = result, let token = data.session {
                        self.client.stopSession(token)
                    }
                    return
                }
                switch result {
                case .success(let data):
                    self.prefetchInFlight = false
                    self.prefetchedResponse = data
                    self.prefetchStart = windowEnd
                    self.prefetchedSessionToken = data.session
                case .failure:
                    self.prefetchInFlight = false
                    self.prefetchedResponse = nil
                    self.prefetchStart = nil
                    self.prefetchedSessionToken = nil
                }
            }
        }
    }

    private func consumePrefetchedResponse(expectedStart: Double) -> Bool {
        guard let data = prefetchedResponse,
              let start = prefetchStart,
              abs(start - expectedStart) < 0.05 else {
            return false
        }
        prefetchSerial += 1
        prefetchInFlight = false
        prefetchedResponse = nil
        prefetchStart = nil
        prefetchAttemptedFor = nil
        prefetchedSessionToken = nil
        stopCurrentSession()
        apply(data, requestedStart: expectedStart, autoPlay: true)
        return true
    }

    private func handleStatus(_ status: AVPlayerItem.Status, item: AVPlayerItem) {
        guard currentItem === item else { return }
        switch status {
        case .readyToPlay:
            cancelDirectFallbackTimer()
            if mode == "direct" && lastLoadRequestedDirect {
                scheduleDirectVideoCheck()
            }
            if let seek = pendingSeek {
                pendingSeek = nil
                // 初始窗口从 0 生成、应用再 seek 到续播位置；seek 完成前保持 loading，
                // 避免进度条先闪到 0 再跳回目标时间。
                isLoading = true
                let time = CMTime(seconds: seek, preferredTimescale: 600)
                player.seek(to: time, toleranceBefore: .zero, toleranceAfter: .zero) { [weak self] _ in
                    DispatchQueue.main.async {
                        guard let self = self else { return }
                        self.isLoading = false
                        guard self.autoPlayOnReady else { return }
                        self.player.play()
                    }
                }
            } else {
                isLoading = false
                if autoPlayOnReady {
                    player.play()
                }
            }
        case .failed:
            cancelDirectFallbackTimer()
            cancelDirectVideoCheck()
            if fallbackFromDirectFailure() { return }
            isLoading = false
            errorMessage = item.error?.localizedDescription ?? "视频加载失败"
        default:
            break
        }
    }

    private func saveProgress(finished: Bool, force: Bool = false) {
        guard hasStarted, !stopped, !isLoading, currentItem != nil else { return }
        let position = max(0, displayTime)
        let total = max(0, duration)
        guard total > 0 else { return }
        let nearEnd = position / total >= 0.95 || (total > 10 && position >= total - 5)
        let complete = finished || nearEnd
        if !force && position <= 0 {
            return
        }
        let now = Date()
        if !force && now.timeIntervalSince(lastProgressSaveAt) < 5 {
            return
        }
        lastProgressSaveAt = now
        let savedPosition = complete ? total : min(position, total)
        client.saveProgress(
            itemID: item.id,
            position: savedPosition,
            duration: total,
            finished: complete
        )
    }

    private func stopCurrentSession() {
        guard let token = sessionToken else { return }
        sessionToken = nil
        client.stopSession(token)
    }
}
