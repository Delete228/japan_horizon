#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(cargo metadata --locked --no-deps --format-version 1 | python3 -c '
import json, sys
print(next(p["version"] for p in json.load(sys.stdin)["packages"] if p["name"] == "client"))
')
if [[ -n ${JH_BUILD_NUMBER:-} && ! $JH_BUILD_NUMBER =~ ^[1-9][0-9]*$ ]]; then
  echo 'JH_BUILD_NUMBER must be a positive integer' >&2
  exit 2
fi
release="$version${JH_BUILD_NUMBER:+-build.$JH_BUILD_NUMBER}"
target=aarch64-apple-darwin
cargo build --locked --release -p client --bin japan-horizon --no-default-features --target "$target"

# Always sign and archive a fresh bundle, even when a local build already exists.
mkdir -p dist
work=$(mktemp -d dist/macos.XXXXXX)
trap 'rm -rf "$work"' EXIT
app="$work/Japan Horizon.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp "${CARGO_TARGET_DIR:-target}/$target/release/japan-horizon" "$app/Contents/MacOS/"
cp LICENSE AUTHORS "$app/Contents/Resources/"
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>japan-horizon</string>
  <key>CFBundleName</key><string>Japan Horizon</string>
  <key>CFBundleIdentifier</key><string>org.japanhorizon.engine</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>${version%%[-+]*}</string>
  <key>CFBundleVersion</key><string>${JH_BUILD_NUMBER:-14}</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$app"
codesign --verify --strict "$app"
ditto -c -k --norsrc --keepParent "$app" "dist/japan-horizon-$release-macos-arm64.zip"
ditto "$app" "dist/Japan Horizon.app"
