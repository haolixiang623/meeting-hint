import Foundation

/// Coordinates capture, local sidecar ASR/push, and UI state.
final class SessionController {
    enum State: String {
        case idle, recording, paused, stopped

        var labelZH: String {
            switch self {
            case .idle: return "空闲"
            case .recording: return "录音中"
            case .paused: return "已暂停"
            case .stopped: return "已停止"
            }
        }

        var icon: String {
            switch self {
            case .idle, .stopped: return "🎙"
            case .recording: return "🔴"
            case .paused: return "⏸"
            }
        }
    }

    private let capture = AudioCapture()
    private var sidecar: SidecarProcess?
    private(set) var state: State = .idle
    private var sessionDir: URL?

    var onStateChange: ((State) -> Void)?
    var onTranscript: ((String) -> Void)?

    func start() {
        guard state == .idle || state == .stopped else { return }
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("meeting-hint-\(UUID().uuidString)", isDirectory: true)
        sessionDir = dir
        Task {
            do {
                self.sidecar = try SidecarProcess()
                self.sidecar?.onTranscriptLine = { [weak self] line in
                    self?.onTranscript?(line)
                }
                try await capture.start(directory: dir)
                capture.onPCM = { [weak self] data, sr in
                    self?.sidecar?.sendPCM(data, sampleRate: sr)
                }
                self.sidecar?.sendCommand(["cmd": "start"])
                self.setState(.recording)
            } catch {
                NSLog("[SessionController] start failed: \(error)")
                self.setState(.idle)
            }
        }
    }

    func pause() {
        guard state == .recording else { return }
        capture.pauseWriting()
        sidecar?.sendCommand(["cmd": "pause"])
        setState(.paused)
    }

    func resume() {
        guard state == .paused else { return }
        capture.resumeWriting()
        sidecar?.sendCommand(["cmd": "resume"])
        setState(.recording)
    }

    func stop() {
        guard state == .recording || state == .paused else { return }
        Task {
            await capture.stop()
            sidecar?.sendCommand(["cmd": "stop"])
            // Wait for the final push instead of killing the sidecar immediately.
            let sc = sidecar
            sidecar = nil
            await Task.detached { sc?.finishAndTerminate() }.value
            setState(.stopped)
        }
    }

    private func setState(_ s: State) {
        state = s
        onStateChange?(s)
    }
}
