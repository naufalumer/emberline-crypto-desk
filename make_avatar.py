#!/usr/bin/env python3
"""Generate the Emberline avatar PNG with the standard library only.

A dark slate disc with a rising ember-orange arc and three candle
bars: the desk in one mark. Written by hand (zlib + struct) so the
repository needs no image dependencies.
"""

import math
import struct
import zlib
from pathlib import Path

SIZE = 512


def pixel(x: int, y: int) -> tuple[int, int, int]:
    cx, cy = SIZE / 2, SIZE / 2
    dist = math.hypot(x - cx, y - cy)
    # Background: deep slate, slightly lighter toward the centre.
    glow = max(0.0, 1.0 - dist / (SIZE * 0.72))
    r, g, b = int(18 + 26 * glow), int(24 + 30 * glow), int(38 + 40 * glow)
    # Ember ring.
    if abs(dist - SIZE * 0.40) < 7:
        return (240, 120, 48)
    # Three rising bars inside the ring.
    bars = [(0.34, 0.30), (0.47, 0.44), (0.60, 0.58)]
    for fx, height in bars:
        bx = SIZE * fx
        if abs(x - bx) < SIZE * 0.045:
            top = SIZE * (0.72 - height)
            if top <= y <= SIZE * 0.72:
                return (245, 158, 66)
    # Rising line over the bars.
    line_y = SIZE * 0.78 - (x / SIZE) * SIZE * 0.42
    if SIZE * 0.24 < x < SIZE * 0.78 and abs(y - line_y) < 6:
        return (255, 214, 150)
    return (r, g, b)


def write_png(path: Path) -> None:
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)
        for x in range(SIZE):
            raw.extend(pixel(x, y))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)
    print(f"wrote {path} ({len(png)} bytes)")


if __name__ == "__main__":
    write_png(Path(__file__).resolve().parent / "avatar.png")
