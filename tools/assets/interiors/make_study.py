#!/usr/bin/env python3
"""Furniture of the Mount Paozu study (assets/models/interiors/study_*.vox), 2 voxels to an art pixel.

x = east, y = north (0 is the front), z = up. RgbGrid shades by the art's light.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "assets", "models", "interiors",
)

BLUE, BLUE_HI, BLUE_MID, BLUE_DEEP = (0, 0, 246), (57, 57, 255), (0, 0, 205), (0, 0, 139)
LAVENDER, LAVENDER_DK = (148, 148, 255), (116, 116, 224)
GOLD_LT, GOLD, GOLD_DK = (255, 255, 148), (189, 189, 0), (123, 123, 0)
PINK_DEEP, PINK, PINK_HOT = (189, 0, 90), (255, 0, 123), (255, 24, 139)
PINK_MID, PINK_LT = (255, 90, 172), (255, 148, 205)
CRIMSON, CRIMSON_MID, BURGUNDY = (205, 32, 65), (172, 32, 65), (123, 0, 57)
STITCH, GLARE, GLARE_HI = (189, 0, 98), (222, 180, 255), (238, 213, 255)
CREAM_HI, CREAM, TAN = (246, 238, 230), (222, 197, 180), (205, 172, 148)
STRAW, STRAW_DK, PITH = (164, 131, 106), (131, 106, 82), (106, 98, 90)
OAK_HI, OAK_LT, OAK, OAK_WARM = (230, 164, 65), (205, 131, 82), (189, 106, 41), (172, 98, 65)
OAK_DK, OAK_DEEP, INSIDE = (139, 82, 41), (98, 57, 32), (22, 14, 10)
HOOP, HOOP_HI = (41, 41, 41), (82, 78, 74)
IRON, IRON_HI = (28, 28, 30), (90, 90, 90)
FLAME, FLAME_MID, FLAME_EDGE = (255, 255, 230), (255, 255, 148), (255, 255, 0)
ROD, ROD_LT, ROD_GRIP = (123, 57, 0), (205, 98, 0), (90, 41, 16)
LINE, LINE_LT, FLOAT_RED = (222, 197, 180), (246, 238, 230), (238, 0, 0)


def cushion(g, x0, y0, z0, side):
    """A square cushion quilted into four, with the button that pulls its middle down."""
    for y in range(side):
        for x in range(side):
            u, v = (2 * x + 1) / side - 1, (2 * y + 1) / side - 1
            if (abs(u) ** 6 + abs(v) ** 6) > 1.0:
                continue
            full = (1 - abs(u) ** 5) * (1 - abs(v) ** 5)
            seam = min(abs(u), abs(v))
            top = 2.4 + 4.6 * full ** 0.6 - 1.8 * max(0.0, 1 - seam / 0.16)
            if u * u + v * v < 0.02:
                top -= 1.0
            lu, lv = abs(u) - 0.45, abs(v) - 0.45  # from the middle of its own quarter
            shine = math.hypot(lu + (0.1 if u > 0 else -0.1), lv - (0.1 if v > 0 else -0.1))
            for z in range(max(2, round(top))):
                if z == round(top) - 1:
                    c = PINK_LT if shine < 0.17 else PINK_MID if shine < 0.32 else PINK if seam > 0.1 else PINK_DEEP
                else:
                    c = PINK_DEEP if z != 3 else (222, 0, 106)  # the piping round its edge
                g.set(x0 + x, y0 + y, z0 + z, c)


def build_cabinet():
    """Two royal-blue drawers in gold trim and a lavender frame, a pink cushion on top."""
    g = RgbGrid(64, 34, 42)
    g.box(0, 63, 3, 33, 0, 31, BLUE)
    g.box(0, 63, 2, 2, 0, 31, LAVENDER)
    g.box(0, 63, 2, 2, 0, 0, LAVENDER_DK)
    # Each drawer sits a voxel back from its gold trim, with a raised panel.
    g.box(2, 61, 1, 2, 4, 29, GOLD)
    g.box(2, 61, 1, 2, 28, 29, GOLD_LT)
    g.box(2, 3, 1, 2, 6, 29, GOLD_LT)
    g.box(2, 61, 1, 2, 16, 17, GOLD_DK)
    for z0, z1 in ((6, 15), (18, 27)):
        g.erase(4, 59, 1, 2, z0, z1)
        g.box(4, 59, 3, 3, z0, z1, BLUE_DEEP)
        g.box(5, 58, 2, 2, z0 + 1, z1 - 1, BLUE)
        g.box(5, 58, 2, 2, z1 - 1, z1 - 1, BLUE_HI)
        g.box(5, 5, 2, 2, z0 + 1, z1 - 1, BLUE_HI)
        for cx in (14, 48):
            cz = (z0 + z1) // 2
            for a, b, c, d in ((-3, 2, 0, 1), (0, 1, -3, 4)):
                g.box(cx + a + (1 if a else 0), cx + b, 1, 1, cz + c + (1 if c else 0), cz + d - (1 if d > 1 else 0), GOLD)
            g.box(cx - 2, cx - 2, 1, 1, cz, cz + 1, GOLD_LT)
            g.box(cx, cx + 1, 0, 0, cz, cz + 1, GOLD_LT)
            g.box(cx, cx + 1, 1, 1, cz - 2, cz - 2, GOLD_DK)
    # The sides: a frame round a sunk panel.
    for x, inner in ((0, 1), (63, 62)):
        g.box(x, x, 3, 33, 0, 31, BLUE)
        g.erase(x, x, 8, 29, 5, 26)
        g.box(inner, inner, 8, 29, 5, 26, BLUE_MID)
        g.box(inner, inner, 8, 29, 5, 5, BLUE_HI)
        g.box(inner, inner, 8, 29, 26, 26, BLUE_DEEP)
        g.box(x, x, 2, 2, 0, 31, LAVENDER)
        g.box(x, x, 3, 33, 0, 1, BLUE_MID)
    g.box(0, 63, 33, 33, 0, 31, BLUE_MID)
    # The top board: a lighter edge where the light comes from.
    g.box(0, 63, 2, 33, 31, 31, BLUE)
    g.box(0, 1, 2, 33, 31, 31, BLUE_HI)
    g.box(0, 63, 2, 3, 31, 31, BLUE_HI)
    g.box(62, 63, 4, 33, 31, 31, BLUE_DEEP)
    g.box(2, 61, 32, 33, 31, 31, BLUE_MID)
    cushion(g, 32, 6, 32, 24)
    return g


def build_red_table():
    """A crimson lacquer table with a woven runner under its glaze, on a pink frame."""
    W, D, H = 48, 48, 16
    g = RgbGrid(W, D, H)
    for x0 in (0, W - 6):
        for y0 in (0, D - 6):
            for z in range(10):
                in_x = x0 if x0 else 0
                foot = 1 if z < 4 else 0  # a leg slimmer at its foot
                a, b = (in_x, in_x + 5 - foot) if not x0 else (in_x + foot, in_x + 5)
                c, d = (y0, y0 + 5 - foot) if not y0 else (y0 + foot, y0 + 5)
                g.box(a, b, c, d, z, z, PINK_MID)
                g.set(0 if not x0 else W - 1, 0 if not y0 else D - 1, z, PINK_HOT)
                g.box(a, a, c, d, z, z, PINK_HOT if not x0 else PINK_MID)
                g.box(b, b, c, d, z, z, PINK_HOT if x0 else PINK_MID)
    # The apron, arched where it meets the legs.
    for along in range(W):
        rise = 10 - (1 if min(along, W - 1 - along) < 9 else 0) - (1 if min(along, W - 1 - along) < 7 else 0)
        for z in range(rise, 14):
            c = PINK_LT if z == 13 else PINK_HOT if z == rise else PINK_MID
            for y in (0, 1, D - 2, D - 1):
                g.set(along, y, z, c)
            for x in (0, 1, W - 2, W - 1):
                g.set(x, along, z, c)
    g.box(0, W - 1, 0, D - 1, 13, 14, PINK_DEEP)
    g.box(0, W - 1, 0, 1, 13, 14, PINK_LT)
    g.box(0, 1, 0, D - 1, 13, 14, PINK_LT)

    def top(x, y, _z):
        if x < 2 or y < 1:
            return PINK_LT
        if x > W - 3 or y > D - 3:
            return PINK_HOT if x > W - 3 and y > D - 3 else BURGUNDY
        off = abs(x - 24.5)
        weave = 1 if y // 2 % 2 else -1  # the runner's threads end in turn
        c = CRIMSON
        if off < 6 + weave:
            c = BURGUNDY
        elif off < 11 + weave:
            c = CRIMSON_MID if (x // 2 + y // 2) % 5 else BURGUNDY
        elif off < 12.6 and y // 2 % 3 == 0:
            c = STITCH
        across = x + y
        if (19 <= across <= 24 and y < 26) or (28 <= across <= 29 and y < 26):
            c = GLARE_HI if across in (21, 22) else GLARE
        if 77 <= across <= 82 and x > 33:
            c = GLARE_HI if across in (79, 80) else GLARE
        return c

    g.box(0, W - 1, 0, D - 1, 15, 15, top)
    return g


def build_stool():
    """A drum of coiled straw rope under a woven seat."""
    W, D, H = 22, 20, 17
    g = RgbGrid(W, D, H)
    cx, cy = (W - 1) / 2, (D - 1) / 2
    for z in range(H):
        coil = z % 4
        r = 1.0 - (0.07 if coil == 3 and z < 14 else 0.0) - (0.05 if z == 0 or z == H - 1 else 0.0)
        for y in range(D):
            for x in range(W):
                u, v = (x - cx) / (W / 2), (y - cy) / (D / 2)
                d = math.hypot(u, v)
                if d > r:
                    continue
                lit = u * 0.8 - v * 0.2  # west to east
                if z == H - 1:  # the rolled rim stands over the seat
                    if d < 0.78:
                        continue
                    c = CREAM_HI if lit < 0.35 else CREAM if lit < 0.65 else TAN
                elif z == H - 2 and d < 0.8:
                    weave = (x // 2 + y // 2) % 2
                    c = PITH if d < 0.14 else STRAW_DK if d < 0.27 else STRAW if weave or lit > 0.3 else TAN
                elif coil == 3 and z < 14:
                    c = TAN if lit < 0.2 else STRAW
                else:
                    twist = (int((math.atan2(v, u) + math.pi) * 9) + z // 4) % 4 == 0  # the rope's strands
                    c = CREAM_HI if lit < -0.45 else CREAM if lit < 0.35 else TAN
                    if twist:
                        c = CREAM if c == CREAM_HI else TAN if c == CREAM else STRAW
                g.set(x, y, z, c)
    return g


def build_barrel():
    """An open oak barrel: bulging staves, two iron hoops, dark inside."""
    W, D, H = 32, 30, 24
    g = RgbGrid(W, D, H)
    cx, cy = (W - 1) / 2, (D - 1) / 2
    for z in range(H):
        r = 14.6 - 1.7 * ((z - 11) / 11.5) ** 2
        hoop = z in (3, 4, 5, 17, 18, 19)
        for y in range(D):
            for x in range(W):
                dx, dy = x - cx, (y - cy) * W / D
                d = math.hypot(dx, dy)
                if d > r + (0.5 if hoop else -0.2):
                    continue
                if z >= 4 and d < r - 3:
                    if z < 6:
                        g.set(x, y, z, INSIDE)
                    continue
                turn = (math.atan2(dy, dx) + math.pi) / (2 * math.pi) * 16
                stave, seam = int(turn), abs(turn % 1 - 0.5) > 0.42
                lit = dx * 0.8 - dy * 0.3
                if z >= 5 and d < 12.4 and z < H - 1:
                    c = INSIDE if z < 15 else OAK_DEEP
                elif hoop and d > r - 1.4:
                    c = HOOP_HI if z in (5, 19) and lit < 3 else HOOP
                    if stave % 8 == 5 and abs(turn % 1 - 0.5) < 0.16 and z in (4, 18):
                        c = STRAW  # a rivet
                elif z == H - 1:
                    c = OAK_DK if seam or d > r - 0.9 else OAK_LT if lit < 2 else OAK
                elif seam:
                    c = OAK_DK if lit < 0 else OAK_DEEP
                else:
                    grain = h3(stave, z // 3, stave * 7, 23)
                    if lit < -5:
                        c = OAK_HI if grain < 0.55 else OAK_LT
                    elif lit < 5:
                        c = OAK_LT if grain < 0.35 else OAK
                    else:
                        c = OAK_WARM if grain < 0.5 else OAK_DK
                g.set(x, y, z, c)
    return g


def build_lantern():
    """An iron lantern with a curled roof, on a chain from an arm in the wall's top."""
    W, D, H = 22, 22, 54
    g = RgbGrid(W, D, H, glow=(FLAME, FLAME_MID, FLAME_EDGE))
    c0, c1 = 10, 11  # the two voxels of the middle

    def square(half, z, paint, hollow=False):
        for y in range(c0 - half + 1, c1 + half):
            for x in range(c0 - half + 1, c1 + half):
                if hollow and max(abs(x - 10.5), abs(y - 10.5)) < half - 1:
                    continue
                g.set(x, y, z, paint(x, y) if callable(paint) else paint)

    def iron(x, _y):
        return IRON_HI if x < 8 else IRON

    square(1, 0, IRON)  # the drop under its floor
    square(2, 1, IRON)
    square(5, 2, iron)
    square(7, 3, iron)
    for x in (4, 17):  # its feet curl out
        for y in (4, 17):
            g.box(x - (x == 4), x + (x == 17), y - (y == 4), y + (y == 17), 2, 3, IRON_HI if x == 4 else IRON)
            g.set(x - (x == 4) * 2 + (x == 17) * 2, y - (y == 4) * 2 + (y == 17) * 2, 4, IRON_HI if x == 4 else IRON)

    def pane(x, y):
        off = min(abs(x - 10.5), abs(y - 10.5))  # along the pane from its bar
        if max(abs(x - 10.5), abs(y - 10.5)) > 6 and off > 5:
            return iron(x, y)
        return IRON if off < 1 else FLAME if off < 3 else FLAME_MID if off < 4 else FLAME_EDGE

    for z in range(4, 18):
        square(6, z, FLAME_EDGE)
        square(7, z, pane if z not in (4, 17) else iron, hollow=True)
    # A roof of four curves that turn up at their corners.
    for z, half in ((18, 8), (19, 6), (20, 4), (21, 3), (22, 2), (23, 2)):
        square(half, z, iron)
    for x, sx in ((3, -1), (18, 1)):
        for y, sy in ((3, -1), (18, 1)):
            for step, z in ((0, 18), (1, 19), (2, 20), (2, 21)):
                g.box(*sorted((x + sx * step, x + sx * max(0, step - 1))), *sorted((y + sy * step, y + sy * max(0, step - 1))),
                      z, z, IRON_HI if sx < 0 else IRON)
    square(2, 24, IRON)
    square(3, 25, iron)
    square(2, 26, IRON)
    for z in range(27, 50):  # the links lie crosswise in turn
        link, at = (z - 27) // 4, (z - 27) % 4
        c = IRON if link % 2 else IRON_HI
        wide = [(-1, 1), (2, 1)] if at in (1, 2) else [(0, 1), (1, 1)]
        for off, _ in wide:
            g.set(*((c0 + off, c0) if link % 2 else (c0, c0 + off)), z, c)
            g.set(*((c0 + off, c1) if link % 2 else (c1, c0 + off)), z, c)
    g.box(c0, c1, c0 - 1, D - 1, 50, 51, IRON)
    g.box(c0, c1, c0 - 1, c0 - 1, 52, 52, IRON_HI)
    g.box(c0 - 2, c1 + 2, D - 1, D - 1, 47, 53, IRON)
    for z in range(5):  # a strut under the arm
        g.box(c0, c1, D - 2 - z, D - 2 - z, 45 + z, 46 + z, IRON)
    return g


def build_rod():
    """A fishing rod in the corner, its line looped over the floor to a red and white float."""
    X0, Y0 = 142, 89  # the art column of x = 0 and the row of y = 0
    g = RgbGrid(54, 19, 72)

    def at(p):  # art column, height and art row of the ground under it -> voxels
        return (p[0] - X0) * 2, (Y0 - p[2]) * 2, p[1] * 2

    def draw(points, radius, paint):
        spots = [at(p) for p in points]
        total = sum(math.dist(a, b) for a, b in zip(spots, spots[1:]))
        gone = 0.0
        for a, b in zip(spots, spots[1:]):
            n = max(1, int(math.dist(a, b) * 3))
            for i in range(n + 1):
                t = (gone + math.dist(a, b) * i / n) / total
                x, y, z = (a[k] + (b[k] - a[k]) * i / n for k in range(3))
                r = radius(t)
                for zz in range(math.floor(z - r), math.ceil(z + r) + 1):
                    for yy in range(math.floor(y - r), math.ceil(y + r) + 1):
                        for xx in range(math.floor(x - r), math.ceil(x + r) + 1):
                            if math.dist((xx, yy, zz), (x, y, z)) <= r:
                                g.set(xx, yy, max(0, zz), paint(t, xx - x, zz))
            gone += math.dist(a, b)

    line = [(168, 34, 80.9), (165.5, 29.5, 81), (163.5, 23, 81), (162, 17, 81), (160.3, 11.5, 81), (159.6, 8, 81),
            (160.6, 6, 81.3), (162.4, 3.4, 82), (163.7, 1, 83.4), (164, 0, 85), (162.4, 0, 86.6), (159, 0, 87.6),
            (154, 0, 88), (149, 0, 87.6), (145, 0, 86.4), (143.4, 0, 84.8), (144.6, 0, 83.2), (147.6, 0, 82.4), (150, 0, 82.4)]
    draw(line, lambda t: 0.75, lambda t, dx, z: LINE_LT if t < 0.35 or z == 0 and h3(int(t * 90), 0, 0, 5) < 0.4 else LINE)

    def wood(t, dx, _z):
        if t < 0.24:  # the grip, bound with cord
            return ROD_GRIP if int(t * 100) % 5 < 2 else ROD
        if int(t * 100) in (40, 41, 62, 63, 82, 83):
            return HOOP_HI  # a guide for the line
        return ROD_LT if dx > 0.1 and t > 0.45 else ROD

    draw([(156.2, 0.8, 85), (168, 34.4, 80.9)], lambda t: 2.0 - 1.15 * t if t < 0.95 else 0.8, wood)
    fx, fy, fz = at((151.3, 1.2, 82.4))
    for z in range(0, 6):
        for y in range(int(fy) - 3, int(fy) + 4):
            for x in range(int(fx) - 3, int(fx) + 4):
                if math.dist((x, y, z), (fx, fy, fz)) <= 2.5:
                    g.set(x, y, z, FLOAT_RED if z < 3 else (255, 255, 255))
    g.box(int(fx), int(fx), int(fy), int(fy), 5, 6, FLOAT_RED)
    return g


MODELS = [
    ("study_cabinet.vox", build_cabinet),
    ("study_red_table.vox", build_red_table),
    ("study_stool.vox", build_stool),
    ("study_barrel.vox", build_barrel),
    ("study_lantern.vox", build_lantern),
    ("study_fishing_rod.vox", build_rod),
]


def main():
    for name, fn in MODELS:
        sx, sy, sz, data, pal = fn().done()
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data, pal)
        print(f"wrote {name}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
