#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
cd "$(dirname "$0")" || exit 1
for python in python3.14 /opt/homebrew/bin/python3.14 python3.13 python3.12 python3.11 python3; do
    if command -v "$python" >/dev/null 2>&1; then
        exec "$python" serve.py --open "$@"
    fi
done
echo "Install Python 3.11 or newer for the viewer and Studio." >&2
exit 1
