#!/usr/bin/env python3
"""Furniture of the Mount Paozu living room (assets/models/interiors/living_*.vox), 2 voxels to an art pixel.

x = east, y = north (0 is the front), z = up. RgbGrid shades by the art's light.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, write_vox  # noqa: E402

OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "assets", "models", "interiors",
)


def h2(x, y, seed=0):
    n = (x * 374761393 + y * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


WALNUT, DARK, OAK, RUST, TAN = (73, 37, 22), (99, 55, 30), (139, 79, 39), (205, 131, 80), (239, 177, 115)
BLACK, IRON, SLATE, GREY, SILVER, WHITE = (26, 26, 29), (48, 48, 51), (89, 89, 93), (151, 151, 155), (189, 189, 192), (248, 246, 243)


def oak(color, along, across):
    d = int(h2((along+7*across)//22, across, 7)*12)-6
    return tuple(c+d for c in color)


def cabinet(g, height):
    w, d = g.sx, g.sy
    rounded(g, 3, w-4, 4, d-4, 0, 4, 2, WALNUT)
    g.box(2, w-3, 5, d-2, 4, height-5, lambda x, y, z: oak(DARK, y, z))
    for k, color in enumerate((DARK, OAK, RUST, OAK, DARK)):
        cut = 2+k*2
        rounded(g, cut, w-1-cut, 2+k%2, 5, 3+k*2, height-5-k*2, 2, color)
    rounded(g, w//2-3, w//2+2, 0, 2, height//2-2, height//2+1, 2, RUST)
    rounded(g, 0, w-1, 0, d-1, height-5, height-1, 2,
            lambda x, y, z: oak(RUST, y, x) if z == height-1 else TAN if z == height-2 else OAK)


def build_tv():
    g = RgbGrid(32, 52, 68)
    cabinet(g, 32)
    for y in (6, 28):
        rounded(g, 29, 30, y, y+20, 5, 25, 1, OAK)
        g.box(31, 31, y+7, y+13, 19, 20, TAN)
    rounded(g, 4, 27, 18, 45, 32, 34, 2, IRON)
    rounded(g, 5, 28, 15, 48, 35, 67, 3,
            lambda x, y, z: GREY if z > 65 else SLATE if x < 23 else IRON)
    rounded(g, 0, 7, 19, 44, 38, 63, 3, IRON)
    for z in range(44, 60, 4):
        for y in (15, 48):
            g.erase(12, 21, y, y, z, z+1)
            g.box(12, 21, 16 if y == 15 else 47, 16 if y == 15 else 47, z, z+1, BLACK)
        g.box(0, 0, 23, 40, z, z+1, BLACK)
    rounded(g, 26, 30, 15, 48, 35, 67, 2, SILVER)
    for y in range(18, 46):
        for z in range(41, 65):
            r = ((y-31.5)/14)**2 + ((z-52.5)/12)**2
            x = 30-int(2*r)
            g.box(x, 30, y, y, z, z, IRON)
            if r < 1.55:
                g.erase(x+1, 30, y, y, z, z)
                g.set(x, y, z, (78, 118, 144) if z > 48 else (57, 84, 105))
                g.set(x+1, y, z, (221, 240, 255, 104) if z-y in (11, 14, 15, 16) else (133, 186, 212, 55))
    for y in range(20, 36, 2):
        g.box(30, 30, y, y, 37, 39, IRON)
    g.set(31, 37, 38, (222, 38, 29))
    for y in (40, 43):
        g.box(31, 31, y, y+1, 37, 38, GREY)
    for y in range(18, 46):
        for x in range(8, 24):
            if (y-2*x)%27 in (1, 2, 3, 6):
                g.set(x, y, 67, SILVER)
    return g


WELT, FOLD, SMOKE, DOVE = (63, 63, 67), (98, 98, 101), (131, 131, 134), (162, 162, 165)
PEARL, LINEN, IVORY = (198, 198, 200), (227, 226, 225), (248, 242, 235)


def weave(c, along, across):
    d = -6 if h2((along + 7 * across) // 19, across, 3) < .31 else 0
    return tuple(v + d for v in c)


def seat(g, start, end):
    """The cushion falls into the binding at both ends and under the back."""
    for y in range(start, end + 1):
        for x in range(1, 35):
            edge = min(y - start, end - y)
            fold = min(edge, x - 1, 34 - x)
            top = 15 - max(0, 2 - fold) - int(abs(x - 16) > 11)
            for z in range(7, top + 1):
                if z == top:
                    c = FOLD if not edge else PEARL if fold < 2 else LINEN if fold < 4 else WHITE
                    if x > 26:
                        c = DOVE if x > 29 else LINEN
                elif z == 10:
                    c = LINEN
                else:
                    c = SMOKE if z < 9 or not edge else PEARL
                g.set(x, y, z, weave(c, x, y))


def arm(g, north):
    """A rolled arm with a sewn end panel below the crest."""
    for x in range(1, 45):
        rise = (5 if north else 0) - round(7 * max(0, (x - 31) / 13) ** 1.6)
        for t in range(9):
            y = 75 - t if north else t
            top = 15 + rise - max(0, 3 - min(t, 8 - t)) - max(0, 4 - x)
            for z in range(4, top + 1):
                inset = min(x - 1, 44 - x, z - 4, top - z)
                if t == 0 and inset < 1 or t == 8 and x < 3:
                    continue
                if t == 0:
                    c = FOLD if inset == 1 else DOVE if inset == 2 or x < 5 else SMOKE
                elif z == top:
                    c = WHITE if 2 <= t < 6 else PEARL
                else:
                    c = PEARL if x <= 3 and z < top - 3 else LINEN if z >= top - 2 else DOVE
                g.set(x, y, z, weave(c, x, z))


def build_couch():
    g = RgbGrid(48, 76, 38)
    for x in (6, 39):
        for y in (5, 70):
            cylinder(g, x, y, lambda z: 2.4 + z * .24, 0, 5, lambda x, y, z: BLACK if z < 2 else WELT)
    rounded(g, 2, 44, 1, 74, 3, 8, 2, lambda x, y, z: WELT if z <= 4 else SMOKE if z == 5 else DOVE)
    for start, end in ((8, 24), (25, 55), (56, 68)):
        seat(g, start, end)
    for north in (False, True):
        arm(g, north)

    def back(x, y, z):
        edge = min(y - 3, 75 - y, 37 - z, z - 4)
        if z >= 33:
            c = WHITE if 35 <= x <= 40 else IVORY if x < 42 else PEARL
            if edge > 1 and x in (33, 44):
                c = DOVE
        elif x <= 32:
            c = PEARL if z < 18 else LINEN
        elif x >= 44:
            c = SMOKE if edge == 5 else DOVE if edge <= 6 else PEARL
        else:
            c = WELT if z in (29, 30) else DOVE if z < 26 else PEARL
        return weave(c, y, x if z >= 33 else z)

    rounded(g, 32, 46, 3, 75, 4, 37, 6, back)
    rounded(g, 31, 34, 5, 73, 14, 33, 2, lambda x, y, z: DOVE if z in (14, 33) else weave(LINEN, y, z))
    return g


HONEY, MAPLE, SIENNA = (200, 125, 78), (221, 159, 119), (170, 97, 60)
CHESTNUT, AMBER = (123, 61, 13), (165, 87, 28)


def phone_stand(g):
    for x in (3, 38):
        for y in (3, 46):
            rounded(g, x, x + 5, y, y + 6, 0, 5, 1, lambda x, y, z: WALNUT if not z else DARK)
    rounded(g, 2, 45, 2, 53, 3, 6, 1, lambda x, y, z: oak(OAK if z == 6 else DARK, x, z))
    g.box(4, 43, 5, 50, 7, 22, lambda x, y, z: oak(DARK, x, z))
    for x in (2, 43):
        for y in (3, 48):
            g.box(x, x + 2, y, y + 4, 6, 22, lambda x, y, z: oak(OAK, z, y))
        for y in (9, 29):
            g.box(x, x + 2, y, y + 17, 7, 20, CHESTNUT)
            g.box(x + 1, x + 1, y + 2, y + 15, 9, 18, lambda x, y, z: oak(SIENNA, y, z))
            outer = x if x == 2 else x + 2
            g.erase(outer, outer, y + 2, y + 15, 9, 18)
    for x in (6, 18, 30):
        g.box(x, x + 10, 51, 52, 7, 21, lambda x, y, z: oak(OAK, z, x))
        g.box(x, x + 10, 3, 4, 7, 16, WALNUT)
        rounded(g, x, x + 10, 2, 4, 8, 15, 1, lambda x, y, z: OAK if z == 15 else CHESTNUT)
        g.erase(x + 2, x + 8, 2, 2, 9, 13)
        g.box(x + 2, x + 8, 3, 3, 9, 13, AMBER)
        ball(g, x + 5, 1.5, 11, 1.6, lambda x, y, z: SIENNA if z >= 12 else DARK)
    g.box(2, 45, 3, 53, 17, 20, lambda x, y, z: oak(OAK if z > 17 else DARK, x, z))
    rounded(g, 1, 46, 1, 54, 21, 24, 1, lambda x, y, z: oak(SIENNA if z == 23 else DARK, x, z))
    for x0 in (0, 16, 32):
        def board(x, y, z):
            if z < 26:
                return OAK if z == 24 else SIENNA
            if x == x0 + 15 or y == 55:
                return OAK
            edge = x == x0 or y == 0
            return oak(MAPLE if edge or h2((y + x * 3) // 12, x, 6) < .11 else HONEY, y, x)

        rounded(g, x0, x0 + 15, 0, 55, 24, 26, 1, board)


def telephone(g):
    """The handset lies diagonally across the high side of the cradle."""
    rounded(g, 5, 22, 4, 23, 27, 29, 1, IRON)
    for y in range(4, 24):
        top = 30 + (y - 4) // 6
        cut = max(0, 2 - min(y - 4, 23 - y))
        g.box(5 + cut, 22 - cut, y, y, 29, top, SLATE)
        g.box(6 + cut, 21 - cut, y, y, top, top, (133, 133, 136))
        if 7 <= y <= 18:
            g.box(12, 20, y, y, top, top, SLATE)
            if y % 3 != 0:
                for x in (13, 16, 19):
                    g.box(x, x + 1, y, y, top + 1, top + 1, GREY)
    for y in range(7, 24):
        x = 6 + (y - 7) // 3
        z = 34 + min(2, (y - 7) // 5)
        rounded(g, x - 1, x + 2, y - 1, y + 1, z - 1, z + 1, 1, BLACK)
        g.set(x, y, z + 1, (65, 65, 68))
    for x, y, z in ((6, 7, 30), (11, 22, 33)):
        rounded(g, x - 3, x + 3, y - 3, y + 3, z, z + 4, 2,
                lambda u, v, w: IRON if w == z + 4 else BLACK)
    for t in range(80):
        a = math.pi * t / 79
        x, y = round(5 - 4 * math.sin(a)), round(11 - 7 * math.cos(a))
        ball(g, x, y, 28 + .6 * math.sin(14 * a), 1, IRON)
    g.box(4, 6, 5, 6, 28, 31, BLACK)


def build_phone_table():
    g = RgbGrid(48, 56, 38)
    phone_stand(g)
    telephone(g)
    return g


MODELS = [
    ("living_tv.vox", build_tv),
    ("living_couch.vox", build_couch),
    ("living_phone.vox", build_phone_table),
]


def main():
    for name, fn in MODELS:
        sx, sy, sz, data, pal = fn().done()
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data, pal)
        print(f"wrote {name}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
