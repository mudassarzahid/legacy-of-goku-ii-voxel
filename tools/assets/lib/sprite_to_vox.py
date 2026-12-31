#!/usr/bin/env python3
"""Turn a dumped sprite PNG (assets/dump/<time>/sprites/<sig>.png) into a .vox base model.

Builds the renderer's rounded chamfer volume without the contact shadow and prints
its pack.ini line.

    python3 tools/assets/lib/sprite_to_vox.py SPRITE.png OUT.vox [--max-half-depth 5]
"""
import argparse
import math
import struct
import sys
from pathlib import Path

from PIL import Image


def split_shadow(px, w, h):
    """Match split_actor() in src/render/RendererActors.cpp: find feet at the contact ellipse midline."""
    def opaque(x, y):
        return px[x, y][3] != 0

    def dark(x, y):
        r, g, b, a = px[x, y]
        return a != 0 and r + g + b < 100

    bottom = next((y for y in range(h - 1, -1, -1) if any(opaque(x, y) for x in range(w))), -1)
    if bottom < 0:
        sys.exit("empty sprite")
    band_top, total = bottom + 1, 0
    for y in range(bottom, max(0, bottom - 6) - 1, -1):
        count = sum(dark(x, y) for x in range(w))
        if count < 2:
            break
        band_top, total = y, total + count
    shadow = set()
    if bottom - band_top + 1 >= 2 and total >= 8:
        feet = (band_top + bottom + 1) // 2
        shadow = {(x, y) for y in range(band_top, bottom + 1) for x in range(w) if dark(x, y)}
    else:
        feet = bottom + 1
    return feet, shadow


def half_depths(mask, w, h, max_half):
    """Chamfer distance to transparent pixels -> half thickness (matches emit_volume() in src/render/RendererActors.cpp)."""
    big = 1 << 20
    d = [[big if mask[y][x] else 0 for x in range(w)] for y in range(h)]

    def at(x, y):
        return d[y][x] if 0 <= x < w and 0 <= y < h else 0

    for y in range(h):
        for x in range(w):
            if d[y][x]:
                d[y][x] = min(d[y][x], at(x - 1, y) + 10, at(x, y - 1) + 10,
                              at(x - 1, y - 1) + 14, at(x + 1, y - 1) + 14)
    for y in range(h - 1, -1, -1):
        for x in range(w - 1, -1, -1):
            if d[y][x]:
                d[y][x] = min(d[y][x], at(x + 1, y) + 10, at(x, y + 1) + 10,
                              at(x + 1, y + 1) + 14, at(x - 1, y + 1) + 14)
    return [[0 if not d[y][x] else max(1, min(max_half, int(2.2 * math.sqrt(d[y][x] / 10) - 0.7)))
             for x in range(w)] for y in range(h)]


def chunk(cid, content, children=b""):
    return cid + struct.pack("<II", len(content), len(children)) + content + children


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sprite")
    ap.add_argument("out")
    ap.add_argument("--max-half-depth", type=int, default=5)
    a = ap.parse_args()

    img = Image.open(a.sprite).convert("RGBA")
    w, h = img.size
    px = img.load()
    feet, shadow = split_shadow(px, w, h)
    body = [[px[x, y][3] != 0 and (x, y) not in shadow for x in range(w)] for y in range(h)]
    half = half_depths(body, w, h, a.max_half_depth)

    rows = [y for y in range(h) if any(body[y])]
    lowest = max(rows)
    palette, voxels = {}, []
    depth = 2 * a.max_half_depth
    for y in range(h):
        for x in range(w):
            if not body[y][x]:
                continue
            colour = px[x, y][:3]
            if colour not in palette:
                if len(palette) == 255:
                    sys.exit("more than 255 colours")
                palette[colour] = len(palette) + 1
            z = lowest - y                     # image rows up, lowest body row on z = 0
            for d in range(a.max_half_depth - half[y][x], a.max_half_depth + half[y][x]):
                # The sprite as drawn faces -y (the model's front, Vox.h).
                voxels.append((x, d, z, palette[colour]))
    size = struct.pack("<iii", w, depth, lowest + 1)
    xyzi = struct.pack("<i", len(voxels)) + b"".join(struct.pack("<BBBB", *v) for v in voxels)
    rgba = bytearray(256 * 4)
    for (r, g, b), i in palette.items():
        rgba[(i - 1) * 4:(i - 1) * 4 + 4] = bytes((r, g, b, 255))
    main_children = chunk(b"SIZE", size) + chunk(b"XYZI", xyzi) + chunk(b"RGBA", bytes(rgba))
    Path(a.out).write_bytes(b"VOX " + struct.pack("<i", 150) + chunk(b"MAIN", b"", main_children))

    # The model's z = 0 is the lowest body row; the renderer puts z = 0 on the
    # feet, which are this many pixels higher in the sprite.
    drop = lowest + 1 - feet
    signature = Path(a.sprite).stem
    # Paths in pack.ini are relative to the pack (the folder holding models/).
    out = Path(a.out)
    rel = Path(out.parent.name) / out.name if out.parent.name == "models" else out
    print(f"{len(voxels)} voxels, {w}x{depth}x{lowest + 1}, {len(palette)} colours -> {a.out}")
    print("pack.ini line (the sprite as drawn faces the default camera, hence south):")
    print(f"sprite {signature} model={rel} facing=south offset=0,{-drop},0")


if __name__ == "__main__":
    main()
