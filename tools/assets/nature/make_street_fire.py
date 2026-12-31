#!/usr/bin/env python3
"""Generate the fires of the burning city street as looping flame volumes.

Writes fire_front_w_*.vox, fire_front_e_*.vox (the blaze along the storefronts),
fire_street_*.vox (the small fires on the road) and planter_fire_*.vox (the
charred palm of make_low_rocks.py, alight) to assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_street_fire.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_low_rocks import charred_planter  # noqa: E402
from voxlib import h2, hollow_interior, write_vox  # noqa: E402

OUT = "assets/models/nature/"
FRAMES = 8
# From the heart of a flame to its rim, in the art's colours.
FLAME = [(255, 246, 150), (255, 222, 61), (255, 180, 24), (255, 131, 8), (238, 82, 0), (189, 32, 8), (131, 8, 8)]
TURN = 2 * np.pi


def tongues(width, depth, height, spacing, seed):
    """(x, y, height, radius, phase, phase) of each flame of a bed; `height` maps x to voxels."""
    out = []
    for i in range(int(width / spacing)):
        for row in range(max(1, round(depth / 14))):
            x = (i + 0.2 + 0.6 * h2(i, row, seed)) * spacing
            y = (row + 0.25 + 0.5 * h2(i, row, seed + 1)) * depth / max(1, round(depth / 14))
            h = height(x) * (0.62 + 0.48 * h2(i, row, seed + 2))
            r = min(5.0 + 0.075 * h, depth / 2 - 0.5) * (0.8 + 0.35 * h2(i, row, seed + 3))
            out.append((min(max(x, r + 1), width - r - 1), min(max(y, r), depth - r), h, r,
                        h2(i, row, seed + 4), h2(i, row, seed + 5)))
    return out


def burn(shape, bed, t):
    """Colour indices (1..) of the bed at loop time `t` in [0, 1), as a (z, y, x) grid, 0 = air."""
    sz, sy, sx = shape
    data = np.zeros(shape, np.uint8)
    heat = np.full(shape, -1.0)
    yy, xx = np.mgrid[0:sy, 0:sx] + 0.5
    for x, y, h, r, p, q in bed:
        top = h * (0.84 + 0.13 * np.sin(TURN * (t + p)) + 0.07 * np.sin(TURN * (2 * t + q)))
        for z in range(min(sz, int(top) + 1)):
            s = z / top
            lean = 0.13 * r * s * (z / 9) ** 0.6
            cx = x + 1.5 * lean * np.sin(TURN * (t - 1.2 * s + p))
            cy = y + 0.6 * lean * np.sin(TURN * (t - 1.0 * s + q))
            lick = 1 + 0.26 * np.sin(TURN * (2 * t - z / 17 + q)) * min(1.0, 3 * s)
            rim = max(0.55, r * (1 - s) ** 0.72 * lick)
            d = np.hypot(xx - cx, (yy - cy) * 1.1) / rim
            flicker = 0.10 * np.sin(TURN * (t + (xx + 1.7 * yy) / 11 - z / 13))
            here = np.where(d <= 1, 1.16 - 0.98 * s - 0.16 * d + flicker, -1)
            heat[z] = np.maximum(heat[z], here)
        # An ember torn off the tip: it rises once a loop and burns out.
        rise = (t + q) % 1.0
        if p < 0.4 and rise < 0.6:
            z = int(h * (0.92 + 0.4 * rise))
            ex, ey = int(x + 3 * np.sin(TURN * (rise + p))), int(y)
            n = 2 if rise < 0.35 else 1
            heat[z:z + n + 1, ey:ey + n, ex:ex + n] = np.maximum(heat[z:z + n + 1, ey:ey + n, ex:ex + n], 0.3 - 0.4 * rise)
    steps = np.array([0.03, 0.12, 0.26, 0.44, 0.66, 0.86])
    lit = heat > -1
    data[lit] = len(FLAME) - np.searchsorted(steps, heat[lit])
    return data


def write(name, data, palette):
    sz, sy, sx = data.shape
    flat = bytearray(data[:, ::-1].tobytes())  # the grid's south is y = 0 of the file
    return write_vox(OUT + name + ".vox", sx, sy, sz, hollow_interior(sx, sy, sz, flat), palette)


def blaze(name, sx, sy, sz, height, spacing, seed):
    bed = tongues(sx, sy, height, spacing, seed)
    total = sum(write(f"{name}_{f}", burn((sz, sy, sx), bed, f / FRAMES), FLAME) for f in range(FRAMES))
    print(name, FRAMES, "frames,", total, "voxels")


def along(points):
    xs, hs = zip(*points)
    return lambda x: float(np.interp(x, xs, hs))


def planter():
    base, palette = charred_planter()
    bed = [(14, 21, 34, 6, 0.1, 0.4), (20, 25, 46, 6.5, 0.45, 0.8), (27, 23, 40, 6, 0.75, 0.15),
           (30, 16, 30, 5, 0.3, 0.6), (19, 8, 30, 5.5, 0.9, 0.3), (12, 13, 26, 5, 0.6, 0.95)]
    bed = [(x, y, h, r, p, q) for x, y, h, r, p, q in bed]
    for f in range(FRAMES):
        fire = np.zeros(base.shape, np.uint8)
        fire[10:] = burn(base.shape, bed, f / FRAMES)[:-10]
        fire[:16, :, :5] = fire[:16, :, -5:] = fire[:16, :5] = fire[:16, -5:] = 0
        data = np.where((fire > 0) & (base == 0), fire + len(palette), base).astype(np.uint8)
        write(f"planter_fire_{f}", data, palette + FLAME)
    print("planter_fire", FRAMES, "frames")


if __name__ == "__main__":
    # Heights in half pixels: the art's blaze is highest where the west facade gave way.
    blaze("fire_front_w", 192, 40, 124, along([(0, 20), (30, 46), (62, 40), (92, 62), (122, 74), (148, 96), (170, 66), (192, 56)]), 12, 11)
    blaze("fire_front_e", 184, 40, 100, along([(0, 56), (30, 62), (60, 44), (92, 58), (118, 66), (146, 40), (164, 48), (184, 18)]), 12, 37)
    blaze("fire_street", 36, 28, 76, along([(0, 26), (15, 50), (26, 42), (36, 22)]), 9, 5)
    planter()
