#!/usr/bin/env bash
# Build MeetingHint.app on a Mac (requires Xcode CLT). Not runnable on Linux.
#
# Workaround: some Macs have mixed Command Line Tools installs (a stale
# usr/include/swift/module.modulemap left next to bridging.modulemap), which
# breaks swiftc with "redefinition of module 'SwiftBridging'" and breaks
# SwiftPM manifest linking. If that is detected, compile with a VFS overlay
# that hides the stale file; if SwiftPM still fails, compile the sources
# directly with swiftc. Nothing under /Library/Developer is modified.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/macos"

CLT="$(xcode-select -p 2>/dev/null || echo /Library/Developer/CommandLineTools)"
OVERLAY=""
if [[ -f "$CLT/usr/include/swift/module.modulemap" && -f "$CLT/usr/include/swift/bridging.modulemap" ]] \
   && grep -q "module SwiftBridging" "$CLT/usr/include/swift/module.modulemap" \
   && grep -q "module SwiftBridging" "$CLT/usr/include/swift/bridging.modulemap"; then
  echo "Detected duplicate SwiftBridging modulemap in $CLT; using VFS overlay workaround."
  ODIR="$(mktemp -d)"
  : > "$ODIR/empty.modulemap"
  OVERLAY="$ODIR/overlay.json"
  cat > "$OVERLAY" <<JSON
{ "version": 0, "roots": [
  { "name": "$CLT/usr/include/swift/module.modulemap", "type": "file",
    "external-contents": "$ODIR/empty.modulemap" } ] }
JSON
fi

BIN=""
echo "Building MeetingHint with SwiftPM..."
if [[ -n "$OVERLAY" ]]; then
  SPM_OK=0
  swift build -c release -Xswiftc -vfsoverlay -Xswiftc "$OVERLAY" && SPM_OK=1 || true
else
  SPM_OK=0
  swift build -c release && SPM_OK=1 || true
fi

if [[ "$SPM_OK" == 1 && -x .build/release/MeetingHint ]]; then
  BIN=".build/release/MeetingHint"
else
  echo "SwiftPM build failed; compiling sources directly with swiftc..."
  mkdir -p .build/direct
  if [[ -n "$OVERLAY" ]]; then
    swiftc -vfsoverlay "$OVERLAY" -O -target arm64-apple-macosx13.0 -swift-version 5 \
      MeetingHint/*.swift -o .build/direct/MeetingHint
  else
    swiftc -O -target arm64-apple-macosx13.0 -swift-version 5 \
      MeetingHint/*.swift -o .build/direct/MeetingHint
  fi
  BIN=".build/direct/MeetingHint"
fi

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
