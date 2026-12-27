import SwiftUI
import Combine
import AVFoundation
import UIKit

struct PlayerScreen: View {
    @ObservedObject var model: PlayerModel
    @State private var sliderValue: Double = 0
    @State private var isScrubbing = false
    @State private var showInfo = false

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            PlayerSurface(player: model.player)
                .ignoresSafeArea()

            VStack(spacing: 0) {
                topBar
                Spacer(minLength: 0)
                if let error = model.errorMessage {
                    errorView(error)
                } else if model.isLoading {
                    loadingView
                }
                Spacer(minLength: 0)
                controls
            }
        }
        .onAppear {
            model.start()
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

            Text(model.item.displayTitle)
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
            .accessibilityLabel(model.isFullscreen ? "退出全屏" : "全屏")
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
        )
    }

    private var controls: some View {
        VStack(spacing: 10) {
            Slider(
                value: $sliderValue,
                in: 0...max(model.duration, 0.1),
                onEditingChanged: { editing in
                    if editing {
                        isScrubbing = true
                    } else {
                        isScrubbing = false
                        model.seek(to: sliderValue)
                    }
                }
            )
            .accentColor(.white)
            .disabled(model.isLoading || model.errorMessage != nil)

            HStack(spacing: 14) {
                Button {
                    model.togglePlay()
                } label: {
                    Image(systemName: model.isPlaying ? "pause.fill" : "play.fill")
                        .font(.system(size: 21, weight: .semibold))
                        .foregroundColor(.white)
                        .frame(width: 42, height: 42)
                }
                .disabled(model.isLoading || model.errorMessage != nil)
                .accessibilityLabel(model.isPlaying ? "暂停" : "播放")

                Text(formatDuration(model.displayTime))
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
                    model.toggleMute()
                } label: {
                    Image(systemName: model.isMuted ? "speaker.slash.fill" : "speaker.wave.2.fill")
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundColor(.white)
                        .frame(width: 38, height: 38)
                }
                .accessibilityLabel(model.isMuted ? "取消静音" : "静音")
            }
        }
        .padding(.horizontal, 14)
        .padding(.top, 26)
        .padding(.bottom, 10)
        .background(
            LinearGradient(
                gradient: Gradient(colors: [.clear, .black.opacity(0.85)]),
                startPoint: .top,
                endPoint: .bottom
            )
        )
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
