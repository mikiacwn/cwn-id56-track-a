#!/usr/bin/env python3
"""Draw the BloodCount logo (512x512 flat medical icon) and write logo.png.

Pillow is not installed in this environment, so the PNG is encoded with the
standard library only (zlib + struct). Anti-aliasing is done by supersampling
each pixel on a 4x4 grid and averaging the colours.

Design: a dark-red blood drop (#8B1E2D) on a white background, containing
four pale white-pink cells with a darker nucleus each. No text.
"""
import os
import struct
import zlib

SIZE = 512
SS = 4  # supersampling factor per axis (16 samples per pixel)

BG = (255, 255, 255)
DROP = (0x8B, 0x1E, 0x2D)
CELL = (0xF8, 0xE1, 0xE6)
NUCLEUS = (0xD0, 0x7A, 0x8C)

# Drop geometry: tip at the top, round bottom centred on the circle.
TIP_X, TIP_Y = 256.0, 40.0
CX, CY, R = 256.0, 330.0, 150.0

# Cells: (x, y, radius) — all fully inside the drop.
CELLS = [
    (232.0, 262.0, 40.0),
    (300.0, 220.0, 30.0),
    (276.0, 322.0, 34.0),
    (206.0, 350.0, 26.0),
]


def in_drop(x, y):
    if y >= CY:
        dx = x - CX
        dy = y - CY
        return dx * dx + dy * dy <= R * R
    if y <= TIP_Y:
        return False
    # Cone from the tip down to the widest point of the circle.
    half_w = R * (y - TIP_Y) / (CY - TIP_Y)
    return abs(x - CX) <= half_w


def color_at(x, y):
    for cx, cy, cr in CELLS:
        dx = x - cx
        dy = y - cy
        d2 = dx * dx + dy * dy
        if d2 <= (cr * 0.45) ** 2:
            return NUCLEUS
        if d2 <= cr * cr:
            return CELL
    if in_drop(x, y):
        return DROP
    return BG


def render():
    rows = []
    n = SS * SS
    for py in range(SIZE):
        row = bytearray([0])  # PNG filter type 0 (None)
        for px in range(SIZE):
            r = g = b = 0
            for sy in range(SS):
                y = py + (sy + 0.5) / SS
                for sx in range(SS):
                    x = px + (sx + 0.5) / SS
                    c = color_at(x, y)
                    r += c[0]
                    g += c[1]
                    b += c[2]
            row.extend((r // n, g // n, b // n))
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)  # 8-bit RGB
    idat = zlib.compress(b"".join(rows), 9)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)


def main():
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
    write_png(out, render())
    print("wrote", out)


if __name__ == "__main__":
    main()
