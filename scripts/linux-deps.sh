#!/usr/bin/env bash
# Build dependencies for the two disposable Ubuntu runners.
set -euo pipefail
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  pkg-config libasound2-dev libudev-dev libxkbcommon-dev libwayland-dev
