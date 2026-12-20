#!/usr/bin/env python3
# SPDX-License-License-Identifier: GPL-3.0-only
"""Copy the latest desktop bake to one local development app over ADB."""

import argparse
import hashlib
from pathlib import Path
import secrets
import struct
import subprocess
import zlib

from bake import installed_map, require


PACKAGE = "org.japanhorizon.engine"
DIRECTORY = f"/sdcard/Android/data/{PACKAGE}/files/maps"
DESTINATION = f"{DIRECTORY}/tokyo.jhmap"


def install(path: Path, serial: str):
    with path.open("rb") as stream:
        data = stream.read(16 * 1024 * 1024 + 1)
    require(16 < len(data) <= 16 * 1024 * 1024 and data[:8] == b"JHMAP001",
            "Expected a local game map of at most 16 MiB")
    require(zlib.crc32(data[12:]) == struct.unpack_from("<I", data, 8)[0],
            "Map checksum mismatch. Bake the grid again.")
    digest = hashlib.sha256(data).hexdigest()

    def adb(*args, check=True):
        return subprocess.run(["adb", "-s", serial, *args], check=check, text=True,
                              stdout=subprocess.PIPE).stdout.strip()

    require(adb("shell", "pm", "path", PACKAGE).startswith("package:"),
            "Install the local APK on this device first")
    adb("shell", "mkdir", "-p", DIRECTORY)
    pending = f"{DESTINATION}.{secrets.token_hex(8)}.pending"
    try:
        adb("push", str(path), pending)
        # A concurrent bake may have replaced the desktop file during the copy.
        require(adb("shell", "sha256sum", pending).split()[:1] == [digest],
                "Transfer mismatch. The previous device map is unchanged.")
        adb("shell", "mv", "-f", pending, DESTINATION)
    except (OSError, ValueError, subprocess.CalledProcessError):
        adb("shell", "rm", "-f", pending, check=False)
        raise
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Device serial from adb devices")
    args = parser.parse_args()
    try:
        result = install(installed_map(), args.serial)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Map installation failed. {exc}\n")
    print(f"Installed {DESTINATION} (SHA-256 {result}). Reopen the pause menu and select World.")
