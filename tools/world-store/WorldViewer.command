#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
cd "$(dirname "$0")" || exit 1
exec python3 serve.py --open "$@"
