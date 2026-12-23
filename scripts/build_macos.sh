#!/usr/bin/env bash
# Build MeetingHint.app on a Mac (requires Xcode CLT). Not runnable on Linux.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/macos"

echo "Building MeetingHint with SwiftPM..."
swift build -c release

BIN=".build/release/MeetingHint"
APP="$ROOT/dist-macos/MeetingHint.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/MeetingHint"
cp "$ROOT/macos/MeetingHint/Resources/Info.plist" "$APP/Contents/Info.plist"
chmod +x "$APP/Contents/MacOS/MeetingHint"

codesign --force --deep --sign - "$APP" || true

echo "Built: $APP"
echo "First launch: open \"$APP\""
echo "Grant screen recording + microphone, then quit and reopen."
