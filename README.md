# meeting-hint

腾讯会议场景下的 **macOS 本地录音转写 + 推送** 桌面工具：开始 / 暂停 / 停止，边录边出中文，把新增文字推送给可配置的 webhook（默认面向「会议提示 Bot」），由 Bot **私下**给 lxh 提示。

> 项目目标、背景、约束与当前进度（以实测为准）：见 [docs/项目目标与背景.md](docs/项目目标与背景.md)。

## 重要说明

- **助手不能直接加入腾讯会议**（只能进 Google Meet / Zoom / Microsoft Teams）。本工具在 Mac 本机采集声音。
- **录音会录到其他参会人**，正式开会前请先告知对方。
- 推送地址与密钥只放在本机配置 / 环境变量，**不要提交到仓库**。
- 在 Mac 真机双轨录音、真实模型与真实 webhook **验证之前**，不能声称已经能接近实时提示。
- 未经同意，不会在你的 Mac 上安装软件、开录音或改权限。

## 功能

| 能力 | 状态 |
|------|------|
| 开始 / 暂停 / 继续 / 停止 | Python 核心 + 测试已覆盖；macOS 菜单栏源码已写，待 Mac 编译验证 |
| 系统声音 + 麦克风双轨（无 BlackHole） | macOS ScreenCaptureKit + AVAudioEngine 源码已写，**仅能在 Mac 验证** |
| 中文转写 | `mock`（测试）、可选 `sherpa` / `whisper_chunk` |
| 按间隔推送新增文字 | 已实现；本地 mock webhook 可测 |
| 实时文字窗口 / 状态显示 | Tk 演示（Linux）；macOS 转写窗口源码已写 |
| 推送目标可配置 | `config.toml` / 环境变量 |

## 架构

```
MeetingHint.app (macOS)
  ├─ 菜单栏：开始 / 暂停 / 继续 / 停止
  ├─ AudioCapture：系统声音 (SCK) + 麦克风
  └─ SidecarProcess ──JSON-lines──► Python meeting_hint.sidecar
                                        ├─ ASR（mock / sherpa / …）
                                        ├─ Segmenter（约 25s 冲刷）
                                        └─ Pusher ──POST──► webhook
```

Linux 上用「文件/静音 wav + mock ASR + mock webhook」验证状态机与推送，不采集真实会议。

## 快速开始（Linux 开发 / 测试）

```bash
cd meeting-hint
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'

# 终端 1：本地接收端
python -m meeting_hint.mock_webhook --port 8765 --token test-token

# 终端 2：演示（含中途暂停）
export MEETING_HINT_WEBHOOK_URL=http://127.0.0.1:8765/hook
export MEETING_HINT_WEBHOOK_TOKEN=test-token
python -m meeting_hint.cli demo --interval 1.5 --duration 8 --pause-at 2 --pause-for 1

# 或一键脚本
bash scripts/run_linux_demo.sh

# 单元 + 集成测试
pytest -q
```

简易按钮窗口（Linux）：

```bash
MEETING_HINT_WEBHOOK_URL=http://127.0.0.1:8765/hook \
MEETING_HINT_WEBHOOK_TOKEN=test-token \
python -m meeting_hint.cli ui --interval 3
```

## 推送配置

复制示例后改本机文件（已被 `.gitignore` 忽略）：

```bash
cp config.example.toml config.toml
cp .env.example .env
```

环境变量优先：

| 变量 | 含义 |
|------|------|
| `MEETING_HINT_WEBHOOK_URL` | POST 地址 |
| `MEETING_HINT_WEBHOOK_TOKEN` | Bearer 密钥 |
| `MEETING_HINT_PUSH_INTERVAL_SEC` | 推送间隔（秒），默认约 25 |
| `MEETING_HINT_TARGET` | 目标标签，默认 `meeting-hint-bot` |
| `MEETING_HINT_CONFIG` | 自定义 config.toml 路径 |

请求体示例：

```json
{
  "session_id": "a1b2c3d4e5f6",
  "seq": 1,
  "text": "新增的转写文字",
  "is_final": false,
  "state": "recording",
  "target": "meeting-hint-bot",
  "ts": "2026-12-23T15:00:00+08:00"
}
```

停止时最后一包 `is_final` 为 `true`，`state` 为 `stopped`。

## macOS 安装与权限（需在你的 Mac 上操作）

1. 安装 Python 依赖：`pip install -e '.[dev]'`（可选 `[sherpa]` / `[whisper]`）。
2. 配置 webhook：写入 `~/.config/meeting-hint/config.toml` 或环境变量（**不要提交密钥**）。
3. 构建 App（需 Xcode Command Line Tools）：

   ```bash
   bash scripts/build_macos.sh
   open dist-macos/MeetingHint.app
   ```

4. 首次运行到 **系统设置 → 隐私与安全性** 勾选本 App：
   - **屏幕录制**（ScreenCaptureKit 采集系统声音需要）
   - **麦克风**
5. 授权后退出再打开一次，权限才会生效。
6. 菜单栏：开始 / 暂停 / 继续 / 停止；「显示转写窗口」可看实时文字。

> 当前仓库里的 macOS 工程**尚未在真机编译运行过**。上表步骤写的是预期流程；编译、权限与真实采集要通过后再更新 [项目目标与背景](docs/项目目标与背景.md) 的进度。

## 开源复用说明

双轨采集思路参考 MIT 项目 [MeetingRecorder](https://github.com/violasi/MeetingRecorder)、[Recmeet](https://github.com/Putzeys/Recmeet)；本仓库为原创实现，详见 [NOTICE](NOTICE)。可选 ASR：[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)（Apache-2.0）。未复制无明确许可证的 livecaption 代码。

## 已知限制

- Linux CI/开发机**不能**验证 macOS 系统声音采集。
- mock ASR 只用于链路测试，不是真实语音识别。
- 真实 webhook 延迟与用量未测；第三方桥接常见往返可能要数十秒量级。
- 远端多人说话暂不细分说话人（系统轨统一视为「对方」方向，后续可再做）。

## 许可证

MIT。见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。

## 铸剑行动 / 协作约定

本仓库已接入铸剑行动门禁与模板。代理协作入口见 [AGENTS.md](AGENTS.md)，不可违背原则见 [docs/constitution.md](docs/constitution.md)。
