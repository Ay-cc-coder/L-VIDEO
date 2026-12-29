import SwiftUI
import Combine
import AVFoundation
import UIKit
import Foundation

struct PlayerScreen: View {
    @ObservedObject var model: PlayerModel
    @ObservedObject private var translations = TitleTranslationStore.shared
    @State private var sliderValue: Double = 0
    @State private var isScrubbing = false
    @State private var screenScrubStart: Double = 0
    @State private var screenGestureActive = false
    @State private var screenGestureMoved = false
    @State private var longPressTriggered = false
    @State private var longPressWorkItem: DispatchWorkItem?
    @State private var controlsVisible = true
    @State private var hideWorkItem: DispatchWorkItem?
    @State private var lastTapAt = Date.distantPast
    @State private var showInfo = false

    private var displayedTime: Double {
        isScrubbing ? sliderValue : model.displayTime
    }

    private var currentSubtitleText: String? {
        model.subtitleText(at: displayedTime)
    }

    private var subtitleOffsetLabel: String {
        let value = model.subtitleOffset
        if abs(value) < 0.05 { return "同步" }
        let amount = String(format: "%.1f", abs(value))
        return value > 0 ? "延后 \(amount) 秒" : "提前 \(amount) 秒"
    }

    private var canScrub: Bool {
        !model.isLoading && model.errorMessage == nil && model.duration > 0
    }

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            PlayerSurface(player: model.player)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .ignoresSafeArea()

            GeometryReader { proxy in
                Color.clear
                    .contentShape(Rectangle())
                    .gesture(
                        DragGesture(minimumDistance: 0)
                            .onChanged { value in
                                handleScreenGestureChanged(value, width: proxy.size.width)
                            }
                            .onEnded { value in
                                handleScreenGestureEnded(value, width: proxy.size.width)
                            }
                    )
            }
            .ignoresSafeArea()

            VStack(spacing: 0) {
                if controlsVisible {
                    topBar
                        .transition(.opacity)
                }
                Spacer(minLength: 0)
                if let error = model.errorMessage {
                    errorView(error)
                } else if model.isLoading {
                    loadingView
                }
                Spacer(minLength: 0)
                if controlsVisible {
                    controls
                        .transition(.opacity)
                }
            }

            if let text = currentSubtitleText {
                subtitleView(text)
                    .transition(.opacity)
            }

            if isScrubbing {
                scrubPreview
                    .transition(.opacity)
            }

            if model.isFastForwarding {
                fastForwardBadge
                    .transition(.opacity)
            }

            if model.playlistCompleted {
                playlistCompletionOverlay
                    .transition(.opacity)
            }
        }
        .animation(.easeInOut(duration: 0.18), value: controlsVisible)
        .animation(.easeInOut(duration: 0.15), value: isScrubbing)
        .animation(.easeInOut(duration: 0.15), value: model.isFastForwarding)
        .onAppear {
            model.start()
            showControls(scheduleHide: false)
        }
        .onDisappear {
            hideWorkItem?.cancel()
            cancelLongPress()
        }
        .onReceive(model.$displayTime) { value in
            if !isScrubbing {
                sliderValue = value
            }
        }
        .onReceive(model.$duration) { _ in
            if !isScrubbing {
                sliderValue = min(model.displayTime, max(model.duration, 0.1))
            }
        }
        .onReceive(model.$isPlaying.removeDuplicates()) { playing in
            if playing {
                scheduleHideControls()
            } else {
                showControls(scheduleHide: false)
            }
        }
        .onReceive(model.$isLoading.removeDuplicates()) { loading in
            if loading {
                showControls(scheduleHide: false)
            } else if model.isPlaying {
                scheduleHideControls()
            } else {
                showControls(scheduleHide: false)
            }
        }
        .onReceive(model.$errorMessage) { message in
            if message != nil {
                showControls(scheduleHide: false)
            }
        }
        .onChange(of: showInfo) { shown in
            if shown {
                hideWorkItem?.cancel()
            } else {
                showControls()
            }
        }
        .sheet(isPresented: $showInfo) {
            PlaybackInfoView(model: model)
        }
    }

    private var topBar: some View {
        HStack(spacing: 12) {
            Button {
                model.close()
            } label: {
                Image(systemName: "xmark")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundColor(.white)
                    .frame(width: 36, height: 36)
                    .background(Color.black.opacity(0.45))
                    .clipShape(Circle())
            }
            .accessibilityLabel("关闭播放器")

            Text(translations.translated(model.item.displayTitle))
                .font(.subheadline.weight(.semibold))
                .foregroundColor(.white)
                .lineLimit(1)
                .minimumScaleFactor(0.72)

            Spacer(minLength: 8)

            Button {
                showInfo = true
            } label: {
                Image(systemName: "info.circle")
                    .font(.system(size: 18, weight: .semibold))
                    .foregroundColor(.white)
                    .frame(width: 36, height: 36)
                    .background(Color.black.opacity(0.45))
                    .clipShape(Circle())
            }
            .accessibilityLabel("播放信息")

            Button {
                model.toggleFullscreen()
            } label: {
                Image(systemName: model.isFullscreen
                      ? "arrow.down.right.and.arrow.up.left"
                      : "arrow.up.left.and.arrow.down.right")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundColor(.white)
                    .frame(width: 36, height: 36)
                    .background(Color.black.opacity(0.45))
                    .clipShape(Circle())
            }
            .accessibilityLabel(model.isFullscreen ? "退出全屏，恢复竖屏继续播放" : "全屏播放")
        }
        .padding(.horizontal, 14)
        .padding(.top, 10)
        .padding(.bottom, 24)
        .background(
            LinearGradient(
                gradient: Gradient(colors: [.black.opacity(0.8), .clear]),
                startPoint: .top,
                endPoint: .bottom
            )
            .ignoresSafeArea(edges: .top)
        )
    }

    private func subtitleView(_ text: String) -> some View {
        VStack {
            Spacer(minLength: 0)
            Text(text)
                .font(.system(size: 18, weight: .semibold))
                .foregroundColor(.white)
                .multilineTextAlignment(.center)
                .lineSpacing(2)
                .padding(.horizontal, 10)
                .padding(.vertical, 5)
                .background(Color.black.opacity(0.58))
                .cornerRadius(7)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.horizontal, 20)
        .padding(.bottom, controlsVisible ? 124 : 26)
        .allowsHitTesting(false)
    }

    private var subtitleMenu: some View {
        Menu {
            Button {
                model.selectSubtitle(nil)
            } label: {
                if model.selectedSubtitleID == nil {
                    Label("关闭字幕", systemImage: "checkmark")
                } else {
                    Text("关闭字幕")
                }
            }
            Divider()
            ForEach(model.subtitleTracks) { track in
                Button {
                    model.selectSubtitle(track)
                } label: {
                    if model.selectedSubtitleID == track.id {
                        Label(track.label, systemImage: "checkmark")
                    } else {
                        Text(track.label)
                    }
                }
            }
            if model.subtitleLoading {
                Divider()
                Text("字幕加载中…")
            }
            if let error = model.subtitleError {
                Divider()
                Text(error)
            }
            if model.selectedSubtitleID != nil {
                Divider()
                Text("字幕时间：\(subtitleOffsetLabel)")
                Button("字幕提前 0.1 秒") {
                    model.adjustSubtitleOffset(by: -0.1)
                }
                Button("字幕延后 0.1 秒") {
                    model.adjustSubtitleOffset(by: 0.1)
                }
                Button("字幕提前 0.5 秒") {
                    model.adjustSubtitleOffset(by: -0.5)
                }
                Button("字幕延后 0.5 秒") {
                    model.adjustSubtitleOffset(by: 0.5)
                }
                Button("恢复字幕同步") {
                    model.resetSubtitleOffset()
                }
            }
        } label: {
            Group {
                if model.subtitleLoading {
                    ProgressView()
                        .progressViewStyle(CircularProgressViewStyle(tint: .white))
                        .scaleEffect(0.7)
                } else {
                    Image(systemName: model.selectedSubtitleID == nil ? "captions.bubble" : "captions.bubble.fill")
                        .font(.system(size: 16, weight: .semibold))
                        .foregroundColor(model.selectedSubtitleID == nil ? Color.white : Color.accentColor)
                }
            }
            .frame(width: 34, height: 34)
            .background(Color.white.opacity(0.14))
            .cornerRadius(8)
        }
        .accessibilityLabel("字幕")
    }

    private var controls: some View {
        VStack(spacing: 10) {
            ScrubberView(
                value: $sliderValue,
                duration: model.duration,
                enabled: canScrub,
                onScrubStarted: beginScrub,
                onScrubEnded: commitScrub
            )

            HStack(spacing: 10) {
                Button {
                    showControls()
                    model.togglePlay()
                } label: {
                    Image(systemName: model.isPlaying ? "pause.fill" : "play.fill")
                        .font(.system(size: 21, weight: .semibold))
                        .foregroundColor(.white)
                        .frame(width: 42, height: 42)
                }
                .disabled(model.isLoading || model.errorMessage != nil)
                .accessibilityLabel(model.isPlaying ? "暂停" : "播放")

                Text(formatDuration(displayedTime))
                    .font(.caption.monospacedDigit())
                    .foregroundColor(.white)
                    .lineLimit(1)
                    .minimumScaleFactor(0.72)
                Text("/")
                    .font(.caption)
                    .foregroundColor(.white.opacity(0.55))
                Text(formatDuration(model.duration))
                    .font(.caption.monospacedDigit())
                    .foregroundColor(.white.opacity(0.75))
                    .lineLimit(1)
                    .minimumScaleFactor(0.72)

                Spacer(minLength: 4)

                Menu {
                    ForEach(["original", "1080", "720", "480"], id: \.self) { value in
                        Button {
                            showControls()
                            model.setQuality(value)
                        } label: {
                            if value == model.quality {
                                Label(qualityLabel(value), systemImage: "checkmark")
                            } else {
                                Text(qualityLabel(value))
                            }
                        }
                    }
                } label: {
                    Text(qualityLabel(model.quality))
                        .font(.caption.weight(.semibold))
                        .foregroundColor(.white)
                        .padding(.horizontal, 9)
                        .padding(.vertical, 6)
                        .background(Color.white.opacity(0.14))
                        .cornerRadius(8)
                }

                Button {
                    showControls()
                    model.toggleMute()
                } label: {
                    Image(systemName: model.isMuted ? "speaker.slash.fill" : "speaker.wave.2.fill")
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundColor(.white)
                        .frame(width: 38, height: 38)
                }
                .accessibilityLabel(model.isMuted ? "取消静音" : "静音")

                if !model.subtitleTracks.isEmpty {
                    subtitleMenu
                }
            }
        }
        .padding(.horizontal, 14)
        .padding(.top, 26)
        .padding(.bottom, 10)
        .background(
            LinearGradient(
                gradient: Gradient(colors: [.clear, .black.opacity(0.88)]),
                startPoint: .top,
                endPoint: .bottom
            )
            .ignoresSafeArea(edges: .bottom)
        )
    }

    private var scrubPreview: some View {
        VStack(spacing: 4) {
            Text("即将播放")
                .font(.caption)
                .foregroundColor(.white.opacity(0.72))
            Text(formatDuration(sliderValue))
                .font(.title2.monospacedDigit().weight(.semibold))
                .foregroundColor(.white)
            Text("总时长 \(formatDuration(model.duration))")
                .font(.caption.monospacedDigit())
                .foregroundColor(.white.opacity(0.72))
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 12)
        .background(Color.black.opacity(0.68))
        .cornerRadius(14)
    }

    private var fastForwardBadge: some View {
        HStack(spacing: 7) {
            Image(systemName: "forward.fill")
            Text("2× 快进")
        }
        .font(.footnote.weight(.semibold))
        .foregroundColor(.white)
        .padding(.horizontal, 13)
        .padding(.vertical, 8)
        .background(Color.black.opacity(0.68))
        .cornerRadius(12)
    }

    /// 系列最后一集播放完毕后的完成界面。播放器本身不会在 VOD 窗口结束时关闭，
    /// 只有这里或用户手动关闭才会退出。
    private var playlistCompletionOverlay: some View {
        let seriesName = (model.seriesTitle ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return ZStack {
            Color.black.opacity(0.72)
                .ignoresSafeArea()
            VStack(spacing: 14) {
                Image(systemName: "checkmark.circle.fill")
                    .font(.system(size: 46))
                    .foregroundColor(Color.accentColor)
                Text(seriesName.isEmpty ? "播放完毕" : seriesName)
                    .font(.title3.weight(.bold))
                    .foregroundColor(.white)
                    .multilineTextAlignment(.center)
                    .lineLimit(3)
                Text("已播放完最后一集，观看记录已保存。")
                    .font(.footnote)
                    .foregroundColor(.white.opacity(0.78))
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                Button {
                    model.close()
                } label: {
                    Text("返回")
                        .font(.headline)
                        .foregroundColor(.white)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 12)
                        .background(Color.accentColor)
                        .cornerRadius(12)
                }
                .padding(.top, 4)
            }
            .padding(22)
            .frame(maxWidth: 320)
            .background(Color.black.opacity(0.86))
            .cornerRadius(18)
            .padding(.horizontal, 28)
        }
        .accessibilityElement(children: .contain)
    }

    private var loadingView: some View {
        VStack(spacing: 10) {
            ProgressView()
                .progressViewStyle(CircularProgressViewStyle(tint: .white))
            Text("正在准备视频…")
                .font(.footnote)
                .foregroundColor(.white.opacity(0.8))
        }
        .padding(.horizontal, 22)
        .padding(.vertical, 16)
        .background(Color.black.opacity(0.55))
        .cornerRadius(14)
    }

    private func errorView(_ message: String) -> some View {
        VStack(spacing: 12) {
            Image(systemName: "exclamationmark.triangle.fill")
                .font(.system(size: 32))
                .foregroundColor(.orange)
            Text("无法播放")
                .font(.headline)
                .foregroundColor(.white)
            Text(message)
                .font(.footnote)
                .foregroundColor(.white.opacity(0.82))
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 12) {
                Button("重试") {
                    showControls(scheduleHide: false)
                    model.retry()
                }
                .foregroundColor(.white)
                .padding(.horizontal, 16)
                .padding(.vertical, 8)
                .background(Color.white.opacity(0.16))
                .cornerRadius(9)
                Button("关闭") {
                    model.close()
                }
                .foregroundColor(.white)
                .padding(.horizontal, 16)
                .padding(.vertical, 8)
                .background(Color.white.opacity(0.16))
                .cornerRadius(9)
            }
        }
        .padding(20)
        .frame(maxWidth: 320)
        .background(Color.black.opacity(0.76))
        .cornerRadius(16)
        .padding(.horizontal, 24)
    }

    private func showControls(scheduleHide: Bool = true) {
        withAnimation(.easeInOut(duration: 0.18)) {
            controlsVisible = true
        }
        hideWorkItem?.cancel()
        if scheduleHide {
            scheduleHideControls()
        }
    }

    private func scheduleHideControls() {
        hideWorkItem?.cancel()
        guard model.isPlaying, !isScrubbing, !showInfo, model.errorMessage == nil, !model.isLoading else {
            return
        }
        let work = DispatchWorkItem {
            guard !isScrubbing, !showInfo, model.isPlaying else { return }
            withAnimation(.easeInOut(duration: 0.18)) {
                controlsVisible = false
            }
        }
        hideWorkItem = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 3.0, execute: work)
    }

    private func toggleControls() {
        if isScrubbing || showInfo { return }
        if controlsVisible {
            hideWorkItem?.cancel()
            withAnimation(.easeInOut(duration: 0.18)) {
                controlsVisible = false
            }
        } else {
            showControls()
        }
    }

    private func beginScrub() {
        guard canScrub else { return }
        model.endFastForward()
        lastTapAt = .distantPast
        isScrubbing = true
        controlsVisible = true
        hideWorkItem?.cancel()
    }

    private func commitScrub(_ value: Double) {
        isScrubbing = false
        sliderValue = value
        controlsVisible = true
        model.seek(to: value)
        if model.isPlaying {
            scheduleHideControls()
        } else {
            showControls(scheduleHide: false)
        }
    }

    private func handleScreenGestureChanged(_ value: DragGesture.Value, width: CGFloat) {
        if !screenGestureActive {
            screenGestureActive = true
            screenGestureMoved = false
            longPressTriggered = false
            scheduleLongPress()
        }

        guard !model.isFastForwarding else { return }
        let dx = value.translation.width
        let dy = value.translation.height

        if abs(dx) > 8 && abs(dx) > abs(dy) {
            screenGestureMoved = true
            lastTapAt = .distantPast
            cancelLongPress()
            guard canScrub, width > 1 else { return }
            if !isScrubbing {
                isScrubbing = true
                screenScrubStart = model.displayTime
                controlsVisible = true
                hideWorkItem?.cancel()
            }
            // 非线性拖动：小幅拖动按秒微调，大幅拖动才按分钟跳转。
            // 0.5 次方以上会明显偏向精细控制；2.5 次方在本地测试中兼顾手感与大跨度。
            let fraction = min(1.0, abs(Double(dx / width)))
            let magnitude = model.duration * pow(fraction, 2.5)
            let delta = dx >= 0 ? magnitude : -magnitude
            let upper = max(0, model.duration - 0.2)
            let target = min(max(screenScrubStart + delta, 0), upper)
            sliderValue = target
        } else if abs(dy) > 12 {
            screenGestureMoved = true
            lastTapAt = .distantPast
            cancelLongPress()
        }
    }

    private func handleScreenGestureEnded(_ value: DragGesture.Value, width: CGFloat) {
        cancelLongPress()
        if isScrubbing {
            finishScrub()
        } else if model.isFastForwarding {
            model.endFastForward()
        } else if !screenGestureMoved && !longPressTriggered {
            handleVideoTap()
        }
        screenGestureActive = false
        screenGestureMoved = false
        longPressTriggered = false
    }

    private func handleVideoTap() {
        let now = Date()
        if now.timeIntervalSince(lastTapAt) < 0.35 {
            lastTapAt = .distantPast
            model.togglePlay()
            showControls()
        } else {
            lastTapAt = now
            toggleControls()
        }
    }

    private func scheduleLongPress() {
        cancelLongPress()
        let work = DispatchWorkItem {
            guard screenGestureActive, !isScrubbing, !model.isLoading, model.errorMessage == nil else { return }
            longPressTriggered = true
            lastTapAt = .distantPast
            _ = model.beginFastForward()
        }
        longPressWorkItem = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.45, execute: work)
    }

    private func cancelLongPress() {
        longPressWorkItem?.cancel()
        longPressWorkItem = nil
    }

    private func finishScrub() {
        guard isScrubbing else { return }
        isScrubbing = false
        controlsVisible = true
        model.seek(to: sliderValue)
        if model.isPlaying {
            scheduleHideControls()
        } else {
            showControls(scheduleHide: false)
        }
    }
}

private struct ScrubberView: View {
    @Binding var value: Double
    let duration: Double
    let enabled: Bool
    let onScrubStarted: () -> Void
    let onScrubEnded: (Double) -> Void

    @State private var dragging = false

    var body: some View {
        GeometryReader { proxy in
            let width = max(proxy.size.width, 1)
            let fraction = duration > 0 ? min(1, max(0, value / duration)) : 0
            ZStack(alignment: .leading) {
                Capsule()
                    .fill(Color.white.opacity(0.28))
                    .frame(height: 4)
                Capsule()
                    .fill(Color.white)
                    .frame(width: max(6, width * fraction), height: 4)
            }
            .frame(height: 24)
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { gesture in
                        guard enabled, duration > 0 else { return }
                        if !dragging {
                            dragging = true
                            onScrubStarted()
                        }
                        value = target(for: gesture.location.x, width: width)
                    }
                    .onEnded { gesture in
                        guard enabled, duration > 0 else { return }
                        let finalValue = target(for: gesture.location.x, width: width)
                        value = finalValue
                        dragging = false
                        onScrubEnded(finalValue)
                    }
            )
            .opacity(enabled ? 1 : 0.45)
        }
        .frame(height: 24)
        .accessibilityElement()
        .accessibilityLabel("播放进度")
        .accessibilityValue("\(formatDuration(value)) / \(formatDuration(duration))")
        .accessibilityAdjustableAction { direction in
            guard enabled, duration > 0 else { return }
            let step = max(duration * 0.02, 5)
            let next: Double
            if direction == .increment {
                next = min(duration, value + step)
            } else {
                next = max(0, value - step)
            }
            onScrubStarted()
            value = next
            onScrubEnded(next)
        }
    }

    private func target(for x: CGFloat, width: CGFloat) -> Double {
        guard duration > 0 else { return 0 }
        let fraction = min(1, max(0, x / width))
        return min(max(0, duration * Double(fraction)), max(0, duration - 0.2))
    }
}

struct PlayerSurface: UIViewRepresentable {
    let player: AVPlayer

    func makeUIView(context: Context) -> PlayerSurfaceView {
        let view = PlayerSurfaceView()
        view.playerLayer.player = player
        return view
    }

    func updateUIView(_ uiView: PlayerSurfaceView, context: Context) {
        if uiView.playerLayer.player !== player {
            uiView.playerLayer.player = player
        }
    }
}

final class PlayerSurfaceView: UIView {
    override class var layerClass: AnyClass {
        AVPlayerLayer.self
    }

    var playerLayer: AVPlayerLayer {
        layer as! AVPlayerLayer
    }

    override init(frame: CGRect) {
        super.init(frame: frame)
        backgroundColor = .black
        playerLayer.videoGravity = .resizeAspect
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }
}
