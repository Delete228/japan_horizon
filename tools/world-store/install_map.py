#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Copy the latest desktop bake to one local development app over ADB."""

import argparse
import hashlib
import os
from pathlib import Path
import secrets
import struct
import subprocess
import zlib

from bake import installed_map, require
import bake_studio as detail


PACKAGE = "org.japanhorizon.engine"
DIRECTORY = f"/sdcard/Android/data/{PACKAGE}/files/maps"
DESTINATION = f"{DIRECTORY}/tokyo.jhmap"


def payloads(index, models):
    offset, cuts = 0, 0
    for _ in range(models):
        require(offset+detail.MODEL.size <= len(index), "Truncated Studio index")
        *_, count = detail.MODEL.unpack_from(index, offset)
        cuts += count
        offset += detail.MODEL.size+detail.CUT.size*count
        require(count <= 4096 and cuts <= 64000 and offset+3*detail.LOD.size <= len(index),
                "Invalid Studio clearance index")
        for _ in detail.LEVELS:
            packed, raw, vertices = detail.LOD.unpack_from(index, offset)
            headers = raw-20*vertices
            require(0 < packed <= detail.MAX_PACKED and 0 < raw <= detail.MAX_SECTION
                    and vertices > 0 and vertices % 3 == 0
                    and 0 < headers <= (vertices//3)*detail.GROUP.size
                    and headers % detail.GROUP.size == 0, "Invalid Studio LOD")
            offset += detail.LOD.size
            yield packed, raw
    require(offset == len(index), "Extra Studio index bytes")


def checksum(path):
    """Hash the exact local bytes, validating both CRCs and each zlib stream with bounded memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        require(16 < size <= detail.MAX_MAP, "Expected a local game map of at most 4 GiB")

        def read(n):
            part = stream.read(n)
            require(len(part) == n, "Truncated game map")
            digest.update(part)
            return part

        magic = read(8)
        models = index_size = index_crc = 0
        if magic == b"JHMAP002":
            _, core_size, index_size, index_crc, models = detail.HEADER.unpack(magic+read(detail.HEADER.size-8))
            require(index_size <= detail.MAX_SECTION and models <= 64000, "Invalid Studio index")
            magic = read(8)
        else:
            core_size = size
        road_only = magic == b"JHMAP003" and core_size == size
        require(16 < core_size and ((road_only and core_size <= 96<<20) or
                (magic == b"JHMAP001" and core_size <= detail.MAX_SECTION)), "Invalid game map core")
        expected, = struct.unpack("<I", read(4))
        require(zlib.crc32(read(core_size-12)) == expected, "Map checksum mismatch. Bake the grid again.")
        index = read(index_size)
        require(zlib.crc32(index) == index_crc, "Studio index checksum mismatch")
        for packed, raw in payloads(index, models):
            decoder = zlib.decompressobj()
            try:
                length = len(decoder.decompress(read(packed), raw+1))
            except zlib.error as error:
                raise ValueError("Studio payload checksum mismatch") from error
            require(length == raw and decoder.eof and not decoder.unused_data,
                    "Invalid Studio compressed stream")
        require(stream.tell() == size and not stream.read(1), "Unexpected game map length")
    return digest.hexdigest()


def install(path: Path, serial: str):
    digest = checksum(path)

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
    parser.add_argument("--map", type=Path, help="Explicit local bake, including road-only JHMAP003")
    args = parser.parse_args()
    try:
        result = install(args.map or installed_map(), args.serial)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Map installation failed. {exc}\n")
    print(f"Installed {DESTINATION} (SHA-256 {result}). Reopen the pause menu and select World.")
