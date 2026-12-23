import Foundation

/// Launches the Python meeting-hint sidecar and talks JSON-lines over stdin/stdout.
/// PCM is base64-encoded in JSON for simplicity (v0.1).
final class SidecarProcess {
    private let process = Process()
    private let stdinPipe = Pipe()
    private let stdoutPipe = Pipe()
    private let queue = DispatchQueue(label: "meetinghint.sidecar")
    var onTranscriptLine: ((String) -> Void)?

    init() throws {
        let env = ProcessInfo.processInfo.environment
        let python = env["MEETING_HINT_PYTHON"] ?? "python3"
        // Prefer installed module; fall back to repo-relative path via env.
        let args: [String]
        if let script = env["MEETING_HINT_SIDECAR"] {
            args = [script]
        } else {
            args = ["-m", "meeting_hint.sidecar"]
        }
        process.executableURL = URL(fileURLWithPath: which(python) ?? "/usr/bin/python3")
        process.arguments = args
        process.standardInput = stdinPipe
        process.standardOutput = stdoutPipe
        process.standardError = FileHandle.standardError

        stdoutPipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty, let text = String(data: data, encoding: .utf8) else { return }
            for line in text.split(separator: "\n") {
                self?.handleStdout(String(line))
            }
        }
        try process.run()
    }

    func sendPCM(_ data: Data, sampleRate: Int) {
        let b64 = data.base64EncodedString()
        sendCommand(["cmd": "pcm", "sr": sampleRate, "data": b64])
    }

    func sendCommand(_ obj: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: obj),
              var line = String(data: data, encoding: .utf8) else { return }
        line.append("\n")
        queue.async {
            self.stdinPipe.fileHandleForWriting.write(Data(line.utf8))
        }
    }

    /// Ask the sidecar to stop gracefully: the queued "stop" command is written
    /// first, then stdin is closed so the sidecar flushes its final push and
    /// exits on EOF. Only if it does not exit within timeoutSeconds is it killed.
    func finishAndTerminate(timeoutSeconds: Double = 5.0) {
        queue.async {
            try? self.stdinPipe.fileHandleForWriting.close()
        }
        let deadline = Date().addingTimeInterval(timeoutSeconds)
        while process.isRunning && Date() < deadline {
            Thread.sleep(forTimeInterval: 0.05)
        }
        stdoutPipe.fileHandleForReading.readabilityHandler = nil
        if process.isRunning {
            NSLog("[SidecarProcess] sidecar did not exit in \(timeoutSeconds)s; terminating")
            process.terminate()
        }
    }

    func terminate() {
        stdoutPipe.fileHandleForReading.readabilityHandler = nil
        if process.isRunning {
            process.terminate()
        }
    }

    private func handleStdout(_ line: String) {
        guard let data = line.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let type = obj["type"] as? String else { return }
        if type == "transcript", let text = obj["text"] as? String {
            onTranscriptLine?(text)
        }
    }

    private func which(_ cmd: String) -> String? {
        if cmd.hasPrefix("/") { return cmd }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/which")
        p.arguments = [cmd]
        let out = Pipe()
        p.standardOutput = out
        try? p.run()
        p.waitUntilExit()
        let data = out.fileHandleForReading.readDataToEndOfFile()
        let s = String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
        return (s?.isEmpty == false) ? s : nil
    }
}
