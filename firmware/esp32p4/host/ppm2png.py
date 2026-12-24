#!/usr/bin/env python3
"""Joins screenshots side by side in one PNG: ppm2png.py out.png a.ppm b.ppm..."""

import struct
import sys
import zlib


def read_ppm(path):
    with open(path, "rb") as f:
        _, width, height, _ = f.readline().split()
        return int(width), int(height), f.read()


def chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))


images = [read_ppm(p) for p in sys.argv[2:]]
gap = b"\x80\x80\x80" * 8
height = images[0][1]
rows = b"".join(
    b"\x00" + b"".join(d[y * w * 3 : (y + 1) * w * 3] + gap for w, _, d in images)
    for y in range(height)
)
width = sum(w + 8 for w, _, _ in images)
with open(sys.argv[1], "wb") as out:
    out.write(b"\x89PNG\r\n\x1a\n")
    out.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
    out.write(chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
