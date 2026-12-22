#!/usr/bin/env bash
# Universal native APK and a small secondary display adapter. No Gradle daemon.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
sdk=${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK}
ndk=${ANDROID_NDK_HOME:-"$sdk/ndk/28.2.13676358"}
case "$(uname -s)" in
  Darwin) host=darwin-x86_64 ;;
  Linux) host=linux-x86_64 ;;
  *) echo "Use a macOS or Linux host" >&2; exit 1 ;;
esac
bin="$ndk/toolchains/llvm/prebuilt/$host/bin"
bt="$sdk/build-tools/36.0.0"
version=$(cargo metadata --locked --no-deps --format-version 1 | python3 -c '
import json, sys
print(next(p["version"] for p in json.load(sys.stdin)["packages"] if p["name"] == "client"))
')
link_flags=(--replace-version --version-name "$version")
pilot=${JH_KANTO:-0}
if [[ -n ${JH_BUILD_NUMBER+x} ]]; then
  if [[ $pilot != 0 ]]; then
    echo 'Kanto is a local playtest only.' >&2
    exit 2
  fi
  if [[ ! $JH_BUILD_NUMBER =~ ^[1-9][0-9]{0,9}$ ]] || (( JH_BUILD_NUMBER > 2100000000 )); then
    echo 'JH_BUILD_NUMBER must be an integer from 1 to 2100000000.' >&2
    exit 2
  fi
  if [[ ${JH_DEBUG:-0} != 0 ]]; then
    echo 'Numbered builds cannot enable JH_DEBUG.' >&2
    exit 2
  fi
  # AAPT expands .DriveActivity using its original Java package, retaining
  # the JNI names while allowing the release and local apps to coexist.
  version="$version-build.$JH_BUILD_NUMBER"
  link_flags=(--replace-version --version-name "$version" --version-code "$JH_BUILD_NUMBER"
              --rename-manifest-package org.japanhorizon.game)
fi
export CARGO_TARGET_DIR="$root/target"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$bin/aarch64-linux-android26-clang"
export CARGO_TARGET_X86_64_LINUX_ANDROID_LINKER="$bin/x86_64-linux-android26-clang"
export CARGO_TARGET_ARMV7_LINUX_ANDROIDEABI_LINKER="$bin/armv7a-linux-androideabi26-clang"
export CARGO_TARGET_I686_LINUX_ANDROID_LINKER="$bin/i686-linux-android26-clang"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384"
export CARGO_TARGET_X86_64_LINUX_ANDROID_RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384"
mkdir -p target dist
work=$(mktemp -d "$root/target/apk.XXXXXX")
trap 'rm -rf "$work"' EXIT
manifest=android/AndroidManifest.xml
suffix=""
sources=(android/DriveActivity.java)
if [[ $pilot == 1 ]]; then
  manifest=android/PilotManifest.xml
  sources+=(android/PilotActivity.java)
  suffix=-kanto
fi
if [[ ${JH_DEBUG:-0} == 1 ]]; then
  if [[ ! ${JH_DEBUG_TOKEN:-} =~ ^[0-9a-fA-F]{32,128}$ ]]; then
    echo 'Set JH_DEBUG_TOKEN to a random hex string (32–128 digits).' >&2
    exit 2
  fi
  suffix+=-debug
  set -- --features debug-api "$@"
  sed '/<uses-sdk/i\
    <uses-permission android:name="android.permission.INTERNET"/>
' "$manifest" > "$work/AndroidManifest.xml"
  manifest=$work/AndroidManifest.xml
  if [[ $pilot == 1 ]]; then
    # Local MCP checks launch a particular drive before claiming control.
    sed 's/android:exported="false"/android:exported="true"/' "$manifest" > "$work/PilotDebug.xml"
    manifest=$work/PilotDebug.xml
  fi
fi
build_abi() {
  local triple=$1 abi=$2
  cargo rustc --locked --release -p client --lib --crate-type cdylib --target "$triple" "${@:3}"
  mkdir -p "$work/lib/$abi"
  "$bin/llvm-strip" --strip-unneeded "target/$triple/release/libjh_client.so" -o "$work/lib/$abi/libjh_client.so"
  "$bin/llvm-nm" -D "$work/lib/$abi/libjh_client.so" | grep ' T ANativeActivity_onCreate$'
}
build_abi aarch64-linux-android arm64-v8a "$@"
if [[ $pilot != 1 ]]; then
  build_abi armv7-linux-androideabi armeabi-v7a "$@"
  build_abi x86_64-linux-android x86_64 "$@"
  build_abi i686-linux-android x86 "$@"
fi
"$bt/aapt2" compile --dir android/res -o "$work/res.zip"
"$bt/aapt2" link --manifest "$manifest" -I "$sdk/platforms/android-36/android.jar" \
    "${link_flags[@]}" -o "$work/base.apk" "$work/res.zip"
mkdir -p "$work/classes"
platform="$sdk/platforms/android-36/android.jar"
javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -bootclasspath "$platform" -d "$work/classes" "${sources[@]}"
"$bt/d8" --min-api 26 --lib "$platform" --output "$work" "$work"/classes/org/japanhorizon/engine/*.class
(cd "$work" && zip -q -0 base.apk classes.dex lib/*/libjh_client.so)
"$bt/zipalign" -P 16 -f 4 "$work/base.apk" "$work/aligned.apk"
if [[ -n ${JH_BUILD_NUMBER+x} ]]; then
  # Only the separate signing job needs access to the release key.
  "$bt/zipalign" -c -P 16 4 "$work/aligned.apk"
  "$bt/aapt2" dump badging "$work/aligned.apk" > "$work/badging"
  grep -F "package: name='org.japanhorizon.game' versionCode='$JH_BUILD_NUMBER' versionName='$version'" "$work/badging"
  grep -F "launchable-activity: name='org.japanhorizon.engine.DriveActivity'" "$work/badging"
  grep -Fx "native-code: 'arm64-v8a' 'armeabi-v7a' 'x86' 'x86_64'" "$work/badging"
  permissions=$("$bt/aapt2" dump permissions "$work/aligned.apk")
  if [[ $permissions == *android.permission.INTERNET* ]] ||
      LC_ALL=C grep -aEq 'JH_DEBUG_TOKEN|agent_claim' "$work"/lib/*/libjh_client.so; then
    echo 'Unexpected network permission or debug API in release APK.' >&2
    exit 1
  fi
  out="$root/dist/japan-horizon-$version-universal-unsigned.apk"
  mv "$work/aligned.apk" "$out"
  echo "$out"
  exit 0
fi
key="$root/.tools/android-dev.keystore"
if [[ ! -f "$key" ]]; then
  mkdir -p "$root/.tools"
  keytool -genkeypair -keystore "$key" -alias debug -storepass android -keypass android \
    -keyalg RSA -keysize 2048 -validity 3650 -dname "CN=Japan Horizon Local Development"
fi
arch=universal
if [[ $pilot == 1 ]]; then arch=arm64; fi
out="$root/dist/japan-horizon-$version-$arch${suffix}.apk"
"$bt/apksigner" sign --ks "$key" --ks-pass pass:android --out "$out" "$work/aligned.apk"
"$bt/apksigner" verify --verbose "$out"
"$bt/zipalign" -c -P 16 4 "$out"
echo "$out"
