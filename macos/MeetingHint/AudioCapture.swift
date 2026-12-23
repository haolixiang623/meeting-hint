import Foundation
import ScreenCaptureKit
import AVFoundation
import CoreMedia

/// Dual-track capture without BlackHole:
/// - system audio via ScreenCaptureKit
/// - microphone via AVAudioEngine
///
/// Approach inspired by MIT projects MeetingRecorder and Recmeet (see NOTICE).
/// This file is original code written for meeting-hint; it adds pause/resume
/// by gating writes instead of tearing down the whole graph when possible.
final class AudioCapture: NSObject, SCStreamOutput, SCStreamDelegate {
    enum CaptureError: Error {
        case noDisplay
        case bothFailed
    }

    private let audioQueue = DispatchQueue(label: "meetinghint.systemAudio")
    private var stream: SCStream?
    private let engine = AVAudioEngine()
    private var micTapInstalled = false

    private var systemFile: AVAudioFile?
    private var micFile: AVAudioFile?
    private var systemURL: URL?
    private var micURL: URL?

    private let writeLock = NSLock()
    private var writingEnabled = false

    /// Optional PCM tap for streaming ASR (mono s16le 16k). Called on capture queues.
    var onPCM: ((Data, Int) -> Void)?

    var isRunning: Bool { stream != nil || micTapInstalled }

    func start(directory: URL) async throws {
        directory.createDirectoryIfNeeded()
        systemURL = directory.appendingPathComponent("system.caf")
        micURL = directory.appendingPathComponent("mic.caf")

        let micOK = startMic()
        var systemOK = false
        do {
            try await startSystem()
            systemOK = true
        } catch {
            NSLog("[AudioCapture] system audio failed: \(error)")
        }
        if !micOK && !systemOK {
            throw CaptureError.bothFailed
        }
        writeLock.lock()
        writingEnabled = true
        writeLock.unlock()
    }

    func pauseWriting() {
        writeLock.lock()
        writingEnabled = false
        writeLock.unlock()
    }

    func resumeWriting() {
        writeLock.lock()
        writingEnabled = true
        writeLock.unlock()
    }

    func stop() async {
        writeLock.lock()
        writingEnabled = false
        writeLock.unlock()
        if let s = stream {
            try? await s.stopCapture()
        }
        stream = nil
        if micTapInstalled {
            engine.inputNode.removeTap(onBus: 0)
            micTapInstalled = false
        }
        engine.stop()
        audioQueue.sync { systemFile = nil }
        micFile = nil
    }

    // MARK: - System (ScreenCaptureKit)

    private func startSystem() async throws {
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        guard let display = content.displays.first else { throw CaptureError.noDisplay }
        let filter = SCContentFilter(display: display, excludingWindows: [])
        let cfg = SCStreamConfiguration()
        cfg.capturesAudio = true
        cfg.sampleRate = 48_000
        cfg.channelCount = 1
        cfg.excludesCurrentProcessAudio = true
        cfg.width = 2
        cfg.height = 2
        cfg.minimumFrameInterval = CMTime(value: 1, timescale: 1)

        let s = SCStream(filter: filter, configuration: cfg, delegate: self)
        try s.addStreamOutput(self, type: .audio, sampleHandlerQueue: audioQueue)
        try await s.startCapture()
        stream = s
    }

    // MARK: - Microphone

    @discardableResult
    private func startMic() -> Bool {
        let input = engine.inputNode
        let fmt = input.outputFormat(forBus: 0)
        guard fmt.sampleRate > 0 else { return false }
        do {
            if let micURL {
                micFile = try AVAudioFile(forWriting: micURL, settings: fmt.settings)
            }
        } catch {
            NSLog("[AudioCapture] mic file error: \(error)")
            return false
        }
        input.installTap(onBus: 0, bufferSize: 4096, format: fmt) { [weak self] buffer, _ in
            guard let self else { return }
            self.writeLock.lock()
            let enabled = self.writingEnabled
            self.writeLock.unlock()
            guard enabled else { return }
            try? self.micFile?.write(from: buffer)
            if let data = Self.s16leMono16k(from: buffer) {
                self.onPCM?(data, 16_000)
            }
        }
        micTapInstalled = true
        engine.prepare()
        do {
            try engine.start()
            return true
        } catch {
            input.removeTap(onBus: 0)
            micTapInstalled = false
            return false
        }
    }

    // MARK: - SCStreamOutput

    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, CMSampleBufferDataIsReady(sampleBuffer) else { return }
        writeLock.lock()
        let enabled = writingEnabled
        writeLock.unlock()
        guard enabled, let pcm = Self.pcmBuffer(from: sampleBuffer) else { return }
        do {
            if systemFile == nil, let systemURL {
                systemFile = try AVAudioFile(forWriting: systemURL, settings: pcm.format.settings)
            }
            try systemFile?.write(from: pcm)
            if let data = Self.s16leMono16k(from: pcm) {
                onPCM?(data, 16_000)
            }
        } catch {
            NSLog("[AudioCapture] system write error: \(error)")
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        NSLog("[AudioCapture] stream stopped: \(error)")
    }

    // MARK: - Helpers

    private static func pcmBuffer(from sb: CMSampleBuffer) -> AVAudioPCMBuffer? {
        guard let fd = sb.formatDescription,
              var asbd = fd.audioStreamBasicDescription,
              let format = AVAudioFormat(streamDescription: &asbd) else { return nil }
        let frames = AVAudioFrameCount(CMSampleBufferGetNumSamples(sb))
        guard frames > 0, let buf = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames) else { return nil }
        buf.frameLength = frames
        let status = CMSampleBufferCopyPCMDataIntoAudioBufferList(
            sb, at: 0, frameCount: Int32(frames), into: buf.mutableAudioBufferList)
        guard status == noErr else { return nil }
        return buf
    }

    /// Best-effort convert to mono s16le @16k for the Python sidecar.
    private static func s16leMono16k(from buffer: AVAudioPCMBuffer) -> Data? {
        let format = buffer.format
        let frameCount = Int(buffer.frameLength)
        guard frameCount > 0 else { return nil }

        var floats: [Float] = Array(repeating: 0, count: frameCount)
        if let ch = buffer.floatChannelData {
            let channels = Int(format.channelCount)
            for i in 0..<frameCount {
                var sum: Float = 0
                for c in 0..<channels {
                    sum += ch[c][i]
                }
                floats[i] = sum / Float(max(channels, 1))
            }
        } else if let ch = buffer.int16ChannelData {
            let channels = Int(format.channelCount)
            for i in 0..<frameCount {
                var sum: Int = 0
                for c in 0..<channels {
                    sum += Int(ch[c][i])
                }
                floats[i] = Float(sum / max(channels, 1)) / 32768.0
            }
        } else {
            return nil
        }

        let srcRate = format.sampleRate
        let dstRate = 16_000.0
        let dstCount = max(1, Int(Double(frameCount) * dstRate / srcRate))
        var out = Data(capacity: dstCount * 2)
        for i in 0..<dstCount {
            let x = Double(i) * Double(frameCount - 1) / Double(max(dstCount - 1, 1))
            let j = Int(x)
            let frac = Float(x - Double(j))
            let a = floats[j]
            let b = floats[min(j + 1, frameCount - 1)]
            let sample = a + (b - a) * frac
            var v = Int16(max(-1.0, min(1.0, sample)) * 32767.0)
            withUnsafeBytes(of: &v) { out.append(contentsOf: $0) }
        }
        return out
    }
}

private extension URL {
    func createDirectoryIfNeeded() {
        try? FileManager.default.createDirectory(at: self, withIntermediateDirectories: true)
    }
}
