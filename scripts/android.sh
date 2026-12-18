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
if [[ ${JH_DEBUG:-0} == 1 ]]; then
  if [[ ! ${JH_DEBUG_TOKEN:-} =~ ^[0-9a-fA-F]{32,128}$ ]]; then
    echo 'Set JH_DEBUG_TOKEN to a random hex string (32–128 digits).' >&2
    exit 2
  fi
  suffix=-debug
  set -- --features debug-api "$@"
  sed '/<uses-sdk/i\
    <uses-permission android:name="android.permission.INTERNET"/>
' "$manifest" > "$work/AndroidManifest.xml"
  manifest=$work/AndroidManifest.xml
fi
build_abi() {
  local triple=$1 abi=$2
  cargo rustc --locked --release -p client --lib --crate-type cdylib --target "$triple" "${@:3}"
  mkdir -p "$work/lib/$abi"
  "$bin/llvm-strip" --strip-unneeded "target/$triple/release/libjh_client.so" -o "$work/lib/$abi/libjh_client.so"
  "$bin/llvm-nm" -D "$work/lib/$abi/libjh_client.so" | grep ' T ANativeActivity_onCreate$'
}
build_abi aarch64-linux-android arm64-v8a "$@"
build_abi armv7-linux-androideabi armeabi-v7a "$@"
build_abi x86_64-linux-android x86_64 "$@"
build_abi i686-linux-android x86 "$@"
"$bt/aapt2" compile --dir android/res -o "$work/res.zip"
"$bt/aapt2" link --manifest "$manifest" -I "$sdk/platforms/android-36/android.jar" \
    -o "$work/base.apk" "$work/res.zip"
mkdir -p "$work/classes"
platform="$sdk/platforms/android-36/android.jar"
javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -bootclasspath "$platform" -d "$work/classes" android/DriveActivity.java
"$bt/d8" --min-api 26 --lib "$platform" --output "$work" "$work"/classes/org/japanhorizon/engine/*.class
(cd "$work" && zip -q -0 base.apk classes.dex lib/*/libjh_client.so)
"$bt/zipalign" -P 16 -f 4 "$work/base.apk" "$work/aligned.apk"
key="$root/.tools/android-dev.keystore"
if [[ ! -f "$key" ]]; then
  mkdir -p "$root/.tools"
  keytool -genkeypair -keystore "$key" -alias debug -storepass android -keypass android \
    -keyalg RSA -keysize 2048 -validity 3650 -dname "CN=Japan Horizon Local Development"
fi
out="$root/dist/japan-horizon-0.1.11-universal${suffix}.apk"
"$bt/apksigner" sign --ks "$key" --ks-pass pass:android --out "$out" "$work/aligned.apk"
"$bt/apksigner" verify --verbose "$out"
"$bt/zipalign" -c -P 16 4 "$out"
echo "$out"
