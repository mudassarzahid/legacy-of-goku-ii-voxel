#!/usr/bin/env python3
"""Generate the wrecked bus rolled onto its side (+Y undercarriage to roof, +Z across).

Run from the repository root:
  python3 tools/assets/props/make_crashed_bus.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402

YELLOW = (255, 197, 33)
GOLD = (238, 139, 24)
LIGHT = (255, 230, 82)
RUST = (148, 74, 24)
FLOOR = (238, 156, 66)
BLACK = (30, 30, 38)
TREAD = (55, 53, 56)
STEEL = (98, 98, 106)
CHROME = (189, 189, 197)
RED = (214, 41, 24)
GLASS = (32, 148, 222)
GLINT = (139, 222, 255)
SHADE = (24, 82, 148)


def windows(g):
    # Jagged rows of glass left in the rubber seals, with a dark recess below.
    for i, sill in enumerate((28, 45, 62, 79, 96)):
        g.box(sill, sill + 15, 32, 49, 42, 44, RUST)
        g.box(sill + 1, sill + 14, 33, 48, 42, 42, BLACK)
        g.erase(sill + 1, sill + 14, 33, 48, 43, 44)
        for u in range(14):
            edge = (u * 5 + i) % 7
            for v in range(16):
                if i in (1, 3) and edge + 1 < v < 14 - edge // 2:
                    continue
                c = GLINT if 2 * u - v in (2, 3, 5) else GLASS
                if v == 15 or u == 13:
                    c = SHADE
                g.set(sill + u + 1, v + 33, 43, c)
        g.box(sill, sill + 15, 39, 39, 44, 44, GOLD)
    for x in (24, 129):
        for z in (5, 24):
            g.box(x, x, 32, 48, z, z + 16, BLACK)
            g.box(x, x, 33, 47, z + 1, z + 15, GLASS)
            for v in range(15):
                g.set(x, 33 + v, z + 4 + v // 2, GLINT)
    for z in (5, 9, 34, 38):
        g.box(23, 24, 50, 51, z, z + 2, RED)
        g.box(129, 130, 50, 51, z, z + 2, RED)


def axle(g, cx):
    g.box(cx - 2, cx + 2, 7, 11, 6, 39, STEEL)
    for x in range(cx - 12, cx + 13):
        for y in range(23):
            r2 = (x - cx) ** 2 + (y - 10) ** 2
            if r2 > 144:
                continue
            for z, inward in ((0, 1), (45, -1)):
                if r2 > 116:
                    if y >= 10:
                        g.set(x, y, z, LIGHT if r2 > 132 else GOLD)
                    continue
                for d in range(8):
                    c = None
                    if r2 <= 105:
                        c = TREAD if d in (1, 5) and r2 >= 80 else BLACK
                        if d == 0:
                            c = STEEL if r2 <= 9 else CHROME if r2 <= 23 else TREAD
                    g.set(x, y, z + inward * d, c)


def undercarriage(g):
    # Orange floor panels, rails, gear case and stepped exhaust pipe visible
    # between the pairs of wheels on the south face.
    g.box(6, 129, 10, 10, 3, 42, FLOOR)
    for x in (31, 56, 87, 116):
        g.box(x, x, 9, 9, 4, 41, RUST)
    for z in (4, 39):
        g.box(7, 129, 8, 10, z, z + 1, RUST)
    g.box(19, 102, 7, 10, 20, 22, STEEL)
    g.box(48, 62, 4, 9, 15, 27, STEEL)
    g.box(49, 61, 3, 3, 16, 26, CHROME)
    for x in (50, 60):
        for z in (17, 25):
            g.set(x, 3, z, STEEL)
    g.box(8, 40, 4, 6, 11, 13, STEEL)
    g.box(38, 40, 4, 6, 8, 13, STEEL)
    g.box(38, 131, 4, 6, 8, 10, CHROME)
    g.box(72, 90, 2, 8, 6, 12, STEEL)
    g.box(73, 89, 2, 2, 9, 11, CHROME)
    for x in (9, 42, 69, 94, 126):
        g.box(x, x + 1, 6, 9, 9, 11, STEEL)


def build():
    g = RgbGrid(132, 56, 46)
    g.box(24, 129, 10, 51, 1, 44, YELLOW)
    g.box(24, 129, 52, 53, 2, 43, GOLD)
    g.box(25, 128, 54, 54, 4, 41, LIGHT)
    g.box(27, 126, 55, 55, 7, 38, LIGHT)
    for y in (25, 28):
        g.box(24, 129, y, y, 44, 45, RUST)
    g.box(24, 129, 30, 30, 45, 45, LIGHT)
    windows(g)

    # Short rounded engine hood, grille and lights.
    g.box(3, 23, 10, 24, 1, 44, GOLD)
    g.box(3, 23, 25, 27, 3, 42, YELLOW)
    g.box(5, 23, 28, 29, 6, 39, LIGHT)
    g.box(2, 2, 14, 26, 12, 33, BLACK)
    for y in range(15, 27, 2):
        g.box(1, 1, y, y, 13, 32, CHROME)
    for z in (5, 36):
        g.box(2, 2, 16, 20, z, z + 4, STEEL)
        g.box(1, 1, 17, 19, z + 1, z + 3, LIGHT)
        g.box(130, 130, 16, 21, z, z + 3, RED)
    for x in (0, 129):
        g.box(x, x + 2, 8, 12, 1, 44, STEEL)
        g.box(x, x + 2, 13, 13, 1, 44, CHROME)
    undercarriage(g)
    axle(g, 19)
    axle(g, 102)
    return g.done()


if __name__ == "__main__":
    print(write_vox("assets/models/props/crashed_bus.vox", *build()), "voxels")
