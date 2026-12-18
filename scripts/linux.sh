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
target=x86_64-unknown-linux-gnu
cargo build --locked --release -p client --bin japan-horizon --no-default-features --target "$target"
mkdir -p dist
bin="${CARGO_TARGET_DIR:-target}/$target/release"
test -x "$bin/japan-horizon"
tar --numeric-owner --owner=0 --group=0 -czf "dist/japan-horizon-$release-linux-x64.tar.gz" \
  LICENSE AUTHORS -C "$bin" japan-horizon
