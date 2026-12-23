import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var statusItem: NSStatusItem!
    private var controller: SessionController!
    private var window: TranscriptWindowController?

    func applicationDidFinishLaunching(_ notification: Notification) {
        controller = SessionController()
        controller.onStateChange = { [weak self] state in
            DispatchQueue.main.async { self?.refreshMenu(state: state) }
        }
        controller.onTranscript = { [weak self] text in
            DispatchQueue.main.async { self?.window?.setTranscript(text) }
        }

        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "🎙"
        statusItem.menu = NSMenu()
        refreshMenu(state: .idle)

        window = TranscriptWindowController()
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(showWindow),
            name: NSApplication.didFinishLaunchingNotification,
            object: nil
        )
    }

    private func refreshMenu(state: SessionController.State) {
        let menu = NSMenu()
        let stateItem = NSMenuItem(title: "状态：\(state.labelZH)", action: nil, keyEquivalent: "")
        stateItem.isEnabled = false
        menu.addItem(stateItem)
        menu.addItem(.separator())

        menu.addItem(NSMenuItem(title: "开始", action: #selector(start), keyEquivalent: "s"))
        menu.addItem(NSMenuItem(title: "暂停", action: #selector(pause), keyEquivalent: "p"))
        menu.addItem(NSMenuItem(title: "继续", action: #selector(resume), keyEquivalent: "r"))
        menu.addItem(NSMenuItem(title: "停止", action: #selector(stop), keyEquivalent: "e"))
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "显示转写窗口", action: #selector(showWindow), keyEquivalent: "w"))
        menu.addItem(NSMenuItem(title: "退出", action: #selector(quit), keyEquivalent: "q"))
        for item in menu.items {
            item.target = self
        }
        statusItem.menu = menu
        statusItem.button?.title = state.icon
    }

    @objc private func start() { controller.start() }
    @objc private func pause() { controller.pause() }
    @objc private func resume() { controller.resume() }
    @objc private func stop() { controller.stop() }
    @objc private func showWindow() { window?.show() }
    @objc private func quit() {
        controller.stop()
        NSApp.terminate(nil)
    }
}
