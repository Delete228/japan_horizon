#!/bin/sh
# Open the isolated building studio. Closing this terminal stops the server.
set -eu
cd "$(dirname "$0")"
PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
for py in python3 python3.14 python3.13 python3.12 python3.11; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import tomllib' 2>/dev/null; then
        exec "$py" -B server.py --open --port 0
    fi
done
echo "Building Studio requires Python 3.11 or later." >&2
exit 1
