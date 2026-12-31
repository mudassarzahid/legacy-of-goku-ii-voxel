#!/usr/bin/env python3
"""Kame House bedroom furniture, two voxels per game pixel. The lamp stands
on the chest at 17 px, separately bound to leave the wall poster intact."""


import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from home_shapes import rounded, cylinder, ball  # noqa: E402
from voxlib import RgbGrid, write_vox  # noqa: E402

# Sampled from the room's tiles (unfaded field palette).
WHITE = (255, 255, 255)
PALE = (222, 222, 222)
LIGHT_GREY = (189, 189, 189)
GREY = (156, 156, 156)
MID_GREY = (123, 123, 123)
DARK_GREY = (90, 90, 90)


# ---------------------------------------------------------------------------
# 1. White 2-drawer chest with lace doily (furniture_dresser_white.vox)
#    tiles x 9..12, front on floor row 203, wall art rows 200..202
# ---------------------------------------------------------------------------
def build_dresser_white():
    g = RgbGrid(64, 24, 34)
    for x in (2, 55):
        for y in (5, 16):
            rounded(g, x, x+6, y, y+5, 0, 4, 2, PALE)
    rounded(g, 0, 63, 3, 23, 2, 5, 2, WHITE)
    g.box(2, 61, 6, 21, 5, 28, DARK_GREY)
    g.box(3, 60, 22, 22, 5, 28, PALE)
    for x in (1, 59):
        rounded(g, x, x+3, 3, 23, 4, 29, 1, WHITE)
        g.box(x, x+3, 8, 18, 8, 25, PALE)
    for z in (5, 16, 27):
        g.box(4, 59, 4, 5, z, z, MID_GREY)
    for z in (6, 17):
        rounded(g, 4, 59, 3, 6, z, z+9, 2, lambda x, y, v: LIGHT_GREY if v == z else WHITE)
        for x in (14, 48):
            g.box(x-1, x+1, 1, 2, z+4, z+6, MID_GREY)
            for u in range(-3, 4):
                for v in range(-3, 4):
                    if abs(u)+abs(v) <= 3:
                        g.box(x+u, x+u, 0, 1, z+5+v, z+5+v, WHITE if abs(u)+abs(v) < 2 else LIGHT_GREY)
    rounded(g, 0, 63, 1, 23, 28, 31, 2,
            lambda x, y, z: WHITE if y <= 3 else LIGHT_GREY if z == 31 else PALE)
    for y in range(2, 22):
        for x in range(2, 30):
            u, v = x-15.5, (y-11.5)*1.4
            r = math.hypot(u, v)
            if r < 12.5 + math.cos(14*math.atan2(v, u)):
                g.set(x, y, 32, PALE)
                if r < 9 or (x+y) % 3:
                    g.set(x, y, 33, WHITE)
    return g.done()



# 2. Blue pagoda-shade table lamp on an orange globe (furniture_lamp_blue.vox)
#    stands on the chest's doily: 8 px in from its west end, at mid-depth
# ---------------------------------------------------------------------------
def build_lamp_blue():
    g = RgbGrid(28, 28, 44)
    c = 13.5
    gold = (236, 212, 16)
    navy, blue, iris = (21, 21, 192), (58, 60, 248), (116, 117, 252)

    def glaze(x, y, z):
        if (x-10)**2 + (y-7)**2 + (z-12)**2 < 9:
            return (255, 185, 103)
        light = z-x-y
        return (255, 138, 29) if light > -15 else (236, 113, 6) if light > -22 else (193, 81, 3)

    cylinder(g, c, c, 5, 0, 2, (188, 81, 7))
    ball(g, c, c, 9, 8.7, glaze)
    cylinder(g, c, c, lambda z: 4 if z < 19 else 2, 16, 25, gold)
    ball(g, c, c, 27, 4.5, (255, 250, 195))
    for z in range(20, 44):
        r = 12 if z <= 24 else 5.8 + 5.8*((43-z)/19)**1.4
        for x in range(28):
            for y in range(28):
                u, v = x-c, y-c
                radius = math.hypot(u, v)
                if r-1.6 < radius <= r:
                    light = -(u+.5*v)/r
                    fabric = iris if light > .48 else blue if light > -.58 else navy
                    if z in (23, 24):
                        fabric = gold if light > -.3 else (183, 145, 10)
                    g.set(x, y, z, fabric)
    for x in (11, 16):
        g.box(x, x, 12, 15, 29, 41, gold)
    cylinder(g, c, c, 5.6, 41, 43, lambda x, y, z: (207, 208, 255) if z == 43 and y < 12 and 11 <= x <= 15 else iris)
    return g.done()



# 3. Low white futon with pillow & quilted blanket (furniture_futon.vox)
#    tiles x 9..15, rows 209..212 (walk map blocked cells)
# ---------------------------------------------------------------------------
def quilt(x, y, z):
    # Three soft ridges across the width of the bed.
    offset = min(abs(x-peak) for peak in (55, 84, 107))
    if z < 7 or min(y, 59-y) < 1:
        return MID_GREY
    if offset < 1:
        return PALE if y % 7 < 5 else LIGHT_GREY
    if offset < 6:
        return LIGHT_GREY
    return (164, 164, 164) if (x + y//19) % 7 == 2 else GREY


def build_futon():
    g = RgbGrid(112, 60, 14)
    rounded(g, 0, 111, 1, 58, 0, 7, 4,
            lambda x, y, z: LIGHT_GREY if z == 0 else WHITE if z in (2, 3, 5) else PALE if z < 7 else GREY)
    rounded(g, 33, 111, 0, 59, 5, 9, 3, quilt)
    for x in (55, 84, 107):
        rounded(g, x-5, min(110, x+5), 3, 56, 8, 10, 2, quilt)
    rounded(g, 30, 42, 0, 59, 3, 11, 4,
            lambda x, y, z: MID_GREY if x >= 40 else PALE if x in (31, 32, 33) else LIGHT_GREY)
    rounded(g, 4, 26, 10, 49, 8, 10, 2, lambda x, y, z: DARK_GREY if z < 10 else WHITE)
    for x in range(5, 26):
        for y in range(11, 49):
            r = ((x-15)/11)**2 + ((y-29.5)/21)**2
            top = 13 - int(2*r)
            g.box(x, x, y, y, 11, top, WHITE if x < 19 and r < 1 else PALE if r < 1.15 else LIGHT_GREY)
    return g.done()



def main():
    models = [
        ("assets/models/interiors/furniture_dresser_white.vox", build_dresser_white),
        ("assets/models/interiors/furniture_lamp_blue.vox", build_lamp_blue),
        ("assets/models/interiors/furniture_futon.vox", build_futon),
    ]
    for path, builder in models:
        sx, sy, sz, data, pal = builder()
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
