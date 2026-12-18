#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cargo build --locked --release --bin japan-horizon --target aarch64-apple-darwin
app="dist/Japan Horizon.app"
mkdir -p "$app/Contents/MacOS"
cp "${CARGO_TARGET_DIR:-target}/aarch64-apple-darwin/release/japan-horizon" "$app/Contents/MacOS/"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>japan-horizon</string>
  <key>CFBundleName</key><string>Japan Horizon</string>
  <key>CFBundleIdentifier</key><string>org.japanhorizon.engine</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.11</string>
  <key>CFBundleVersion</key><string>13</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$app"
codesign --verify "$app"
ditto -c -k --keepParent "$app" dist/japan-horizon-0.1.11-macos-arm64.zip
