#!/usr/bin/env python3
"""Generate West City Hall (4/40) and mayor's house (4/49) furniture, plus pillar_cap_hidden.vox.

Models use scale 0.5 except the aquarium, which uses 1 px per voxel so the map's
own water picture shows through.

Run from the repository root:
  python3 tools/assets/interiors/make_mayor_furniture.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, fill_box, h2, hollow_interior, set_vox, write_vox  # noqa: E402

BEIGE, CREAM, TAUPE, UMBER, COCOA = (205, 172, 148), (222, 197, 180), (164, 131, 106), (131, 106, 82), (98, 74, 65)
WALNUT, RUST, BROWN, SADDLE = (139, 82, 41), (172, 90, 57), (123, 57, 0), (82, 41, 24)
TAN, CARAMEL, HONEY = (189, 106, 41), (205, 131, 82), (230, 172, 140)
COAL, SLATE, STEEL, PAPER, WHITE = (41, 41, 41), (90, 90, 90), (156, 156, 156), (222, 222, 222), (255, 255, 255)


def grain(base, along, across, seed):
    """Shade wood grain one voxel wide with occasional darker streaks."""
    f = 0.95 if h2(int(along + 7 * across) // 26, int(across), seed) > .7 else 1.0
    return tuple(min(255, int(v * f)) for v in base)


def table(g, x0, x1, y0, y1, top, leg=5, apron=7):
    """A board with a cream line let into it all round, an apron and square legs."""
    for x in (x0 + 4, x1 - 4 - leg):
        for y in (y0 + 4, y1 - 4 - leg):
            g.box(x, x + leg, y, y + leg, 0, top - 4, lambda x, y, z: SADDLE if z < 3 else COCOA)
    g.box(x0 + 4, x1 - 4, y0 + 4, y1 - 4, top - 3 - apron, top - 4, lambda x, y, z: UMBER if z > top - 6 else COCOA)
    rounded(g, x0, x1, y0, y1, top - 3, top, 1, lambda x, y, z: TAUPE if z < top - 1 else UMBER if z < top else BEIGE)

    def board(x, y, z):
        edge = min(x - x0, x1 - x, y - y0, y1 - y)
        return CREAM if edge in (0, 1, 6, 7) else grain(BEIGE, x, y, 3)

    g.box(x0, x1, y0, y1, top, top, board)


def chair(g, cx, cy, ux, uy):
    """A small wooden chair with a leather seat; (ux, uy) is the way it looks."""
    def put(u, v, z, c):
        g.set(math.floor(cx + ux * u - uy * v + .5), math.floor(cy + uy * u + ux * v + .5), z, c)

    for v in range(-14, 15):
        for u in range(-14, 13):
            edge = min(u + 14, 12 - u, v + 14, 14 - v)
            corner = (u < -10 or u > 8) and abs(v) > 10
            for z in range(0, 16):
                if corner:
                    put(u, v, z, SADDLE if z < 2 or edge == 0 else COCOA)
            for z in range(16, 19):
                put(u, v, z, SADDLE if z < 18 else WALNUT)
            if u > -11 and edge > 0:  # the seat, buttoned in its middle
                r = math.hypot(u, v)
                put(u, v, 19, TAN)
                if edge > 1:
                    put(u, v, 20, SADDLE if r < 1.6 else CARAMEL if h2(u // 3 + 9, v // 3 + 9, 4) > .55 else WALNUT if 3 < r < 5 else TAN)
    for v in range(-14, 15):  # the back leans a little
        for z in range(19, 46):
            lean = (z - 19) // 9
            post, rail = abs(v) > 11, z > 41 or 26 <= z <= 28
            for t in range(3):
                u = -13 - lean + t
                if z > 41:
                    put(u, v, z, CREAM if z == 45 else CARAMEL)
                elif post:
                    put(u, v, z, CARAMEL if v < 0 else BROWN)
                elif rail or t == 1:
                    put(u, v, z, TAN if z > 37 else SADDLE if abs(abs(v) - 5) < 1 and 31 < z < 37 else WALNUT)


def build_mayor_aquarium():
    """The tank round its water: that is the map's own picture (overlay= in the pack), whose fish swim."""
    sx, sy, sz = 68, 7, 45
    data = bytearray(sx * sy * sz)
    pal = [
        (24, 28, 32),     # 1: dark frame
        (52, 58, 64),     # 2: its lit edges
        (96, 104, 112),   # 3: steel lip round the pane
        (12, 60, 70),     # 4: the back, behind the picture
        (214, 255, 255),  # 5: lamp under the hood
        (41, 65, 32),     # 6: dark gravel
        (32, 98, 65),     # 7: teal gravel
        (32, 164, 123),   # 8: weed
        (90, 206, 140),   # 9: tips of it
        (150, 158, 164),  # 10: screws
        (120, 112, 92),   # 11: pebbles
    ]
    hood, sill = 5, 3

    def put(x, y, z, c):
        set_vox(data, sx, sy, sz, x, y, z, c)

    x0, x1, z0, z1 = 4, sx - 5, sill, sz - hood - 1  # the pane, 60 by 37
    for z in range(sz):
        for x in range(sx):
            pane = x0 <= x <= x1 and z0 <= z <= z1
            if pane:
                for y in (3, 4, 5, 6):
                    put(x, y, z, 4)
                continue
            # A steel lip runs round the pane, a little behind the front.
            lip = x0 - 1 <= x <= x1 + 1 and z0 - 1 <= z <= z1 + 1
            for y in range(1 if lip else 0, sy):
                put(x, y, z, 3 if lip and y == 1 else 1)
            if not lip and (x in (0, sx - 1) or z == sz - 1):
                put(x, 0, z, 2)
    # The hood stands out over it, with a lamp on its under side and a slot for the food.
    for x in range(sx):
        for z in range(sz - hood, sz):
            if z < sz - 1 or 1 <= x < sx - 1:
                put(x, 0, z, 2 if z == sz - hood else 1)
    for x in range(x0 + 3, x1 - 2):
        put(x, 2, z1, 5)
    for x in range(sx // 2 - 7, sx // 2 + 7):
        put(x, 0, sz - 3, 3)
    for x in (2, sx - 3):
        for z in (2, sz - 3):
            put(x, 0, z, 10)
    # Gravel lies against the pane, with weed in the corners only: the fish swim between.
    for x in range(x0, x1 + 1):
        heap = 1 + (1 if (x * 7) % 5 < 2 else 0)
        for z in range(z0, z0 + heap):
            put(x, 2, z, 6 if (x + z) % 3 else 7)
        if (x * 11) % 17 == 0:
            put(x, 1, z0, 11)
    for px, tall, lean in ((x0 + 1, 13, 1), (x0 + 4, 8, -1), (x0 + 6, 5, 1), (x1 - 2, 11, -1), (x1 - 5, 7, 1)):
        for k in range(tall):
            wx = px + int(round(math.sin(k * 0.55) * 0.9 * lean))
            put(wx, 2, z0 + 1 + k, 9 if k >= tall - 2 else 8 if k % 3 else 7)
            if k % 3 == 1 and k < tall - 2:
                put(wx + lean, 2, z0 + 1 + k, 8)
    return sx, sy, sz, data, pal


# ---------------------------------------------------------------------------
# 5 & 6. Tall walnut bookshelf & matching open dark cabinet
#        32 x 16 x 42 px
# ---------------------------------------------------------------------------


def books(g, x0, x1, y0, y1, z, row, seed):
    """A row of books; each of them (colour or None, width, height, band)."""
    x = x0
    for k, (colour, wide, tall, band) in enumerate(row):
        if x + wide - 1 > x1:
            break
        if colour is None:  # a gap
            x += wide
            continue
        back = y0 + int(h2(k, seed, 5) * 3)
        g.box(x, x + wide - 1, back, y1, z, z + tall - 1, colour)
        g.box(x + (1 if wide > 2 else 0), x + wide - (2 if wide > 2 else 1), back + 1, y1, z + tall - 1, z + tall - 1, PAPER)
        if band:
            for at in (z + 3, z + tall - 5):
                g.box(x, x + wide - 1, back, back, at, at + 1, band)
        x += wide


def walnut_case(stock):
    w, d, h = 64, 32, 76
    g = RgbGrid(w, d, h)
    g.box(2, w - 3, d - 3, d - 1, 0, h - 4, SADDLE)
    for x0, x1 in ((0, 3), (w - 4, w - 1)):
        g.box(x0, x1, 1, d - 1, 0, h - 5, lambda x, y, z: grain(WALNUT, z, y // 2, 5))
        g.box(x0, x1, 0, 0, 0, h - 5, lambda x, y, z: RUST if x in (x0,) else BROWN)
    g.box(4, w - 5, 2, d - 1, 0, 7, WALNUT)
    g.box(4, w - 5, 1, 1, 1, 6, BROWN)
    rounded(g, 0, w - 1, 0, d - 1, h - 5, h - 1, 1, RUST)
    g.box(2, w - 3, 2, d - 1, h - 1, h - 1, lambda x, y, z: grain(WALNUT, x, y // 2, 8))
    floors = (8, 39)
    for z in floors:
        g.box(4, w - 5, 1, d - 3, z, z + 1, lambda x, y, z: RUST if y == 1 else grain(WALNUT, x, y // 2, 6))
    g.box(4, w - 5, 1, d - 1, 67, 70, lambda x, y, z: BROWN if y < 3 else SADDLE)
    red, orange, blue, sky, yellow = (222, 0, 0), (205, 115, 49), (0, 90, 180), (24, 140, 255), (255, 239, 0)
    grey, light, ivory = (90, 90, 90), (190, 190, 190), (246, 238, 230)
    if stock:
        books(g, 5, w - 6, 5, d - 5, 41, ((red, 6, 24, None), (orange, 6, 22, light), (sky, 3, 24, None), (blue, 5, 24, None), (light, 3, 20, grey),
              (yellow, 7, 24, (239, 107, 0)), (grey, 5, 21, None), (light, 4, 23, None), (orange, 5, 20, light), (sky, 3, 24, None), (blue, 6, 24, None)), 1)
        books(g, 5, w - 6, 5, d - 5, 10, ((grey, 3, 22, None), (orange, 4, 24, None), (yellow, 4, 23, (205, 115, 49)), (grey, 5, 24, light), (light, 5, 20, None),
              (orange, 4, 23, light), (ivory, 5, 24, None), (ivory, 4, 23, grey), (red, 8, 24, ivory), (ivory, 5, 24, None), (light, 4, 21, None), (ivory, 4, 24, grey)), 2)
    return g.done()


def build_mayor_bookshelf():
    return walnut_case(True)


def build_mayor_cabinet():
    return walnut_case(False)


RED, ORANGE, BLUE, SKY, YELLOW = (222, 0, 0), (205, 115, 49), (0, 82, 172), (24, 140, 255), (255, 255, 0)
LIGHT, IVORY, INSIDE = (189, 189, 189), (246, 246, 246), (99, 57, 33)


def gallery_case():
    """A low wide case with three shelves; its boards show a light edge."""
    w, d, h = 96, 28, 100
    g = RgbGrid(w, d, h)
    g.box(2, w - 3, d - 2, d - 1, 0, h - 3, lambda x, y, z: COAL if h2(x // 2, z // 2, 3) > .25 else (31, 27, 27))
    for x0, x1, edge in ((0, 3, WALNUT), (w - 4, w - 1, INSIDE)):
        g.box(x0, x1, 1, d - 1, 0, h - 4, lambda x, y, z: grain(WALNUT, z, y // 2, 5))
        g.box(x0, x1, 0, 0, 0, h - 4, BROWN)
        g.box(x0 if x0 == 0 else x1, x0 if x0 == 0 else x1, 0, 0, 0, h - 4, edge)
    rounded(g, 0, w - 1, 0, d - 1, h - 6, h - 1, 1, BROWN)
    g.box(1, w - 2, 1, d - 1, h - 1, h - 1, lambda x, y, z: RUST if x < 3 or y < 3 else grain(WALNUT, x, y // 2, 8))
    for z in CASE_FLOORS:
        g.box(4, w - 5, 1, d - 3, z - 2, z - 1, lambda x, y, z: grain(INSIDE, x, y // 2, 6))
        g.box(4, w - 5, 0, 2, z - 10, z - 1, BROWN)
        g.box(4, w - 5, 0, 0, z - 6, z - 5, WALNUT)
    return g


CASE_FLOORS = (10, 42, 74)


def build_gallery_books():
    """The rows in the order the art has them; short red ones stand before some."""
    g = gallery_case()
    rows = (
        (((156, 156, 156), 4, 21, SLATE), (ORANGE, 5, 22, (189, 189, 0)), (None, 3, 0, None), (SKY, 2, 22, None), (BLUE, 6, 22, None), (LIGHT, 4, 20, None),
         (YELLOW, 8, 22, (239, 107, 0)), (SLATE, 6, 21, STEEL), (LIGHT, 4, 22, None), (ORANGE, 3, 20, LIGHT), (STEEL, 4, 21, None), (LIGHT, 4, 22, None),
         (ORANGE, 6, 21, LIGHT), (None, 2, 0, None), (IVORY, 4, 22, None), (None, 2, 0, None), (IVORY, 4, 21, None), (SLATE, 7, 22, None),
         (IVORY, 4, 22, None), (None, 2, 0, None), (IVORY, 4, 21, None)),
        ((RED, 6, 22, None), (ORANGE, 6, 21, LIGHT), (SKY, 2, 22, None), (BLUE, 6, 22, None), (LIGHT, 4, 21, None), (YELLOW, 4, 20, None), (IVORY, 4, 22, None),
         (None, 2, 0, None), (IVORY, 4, 21, None), (SLATE, 6, 22, None), (SKY, 2, 22, None), (BLUE, 6, 22, None), (LIGHT, 4, 20, None),
         (YELLOW, 8, 22, (239, 107, 0)), (SLATE, 6, 21, STEEL), (LIGHT, 4, 22, None), (ORANGE, 6, 21, LIGHT), (SKY, 2, 22, None), (BLUE, 6, 22, None)),
        ((RED, 6, 22, None), (ORANGE, 6, 21, LIGHT), (IVORY, 4, 22, None), (None, 2, 0, None), (IVORY, 4, 21, None), (SLATE, 10, 22, None), (LIGHT, 4, 20, None),
         (ORANGE, 6, 22, LIGHT), (None, 2, 0, None), (IVORY, 4, 21, None), (None, 2, 0, None), (IVORY, 4, 22, None), (SLATE, 6, 22, None), (SKY, 2, 22, None),
         (BLUE, 6, 22, None), (LIGHT, 4, 21, None), (YELLOW, 4, 20, None), (None, 2, 0, None), (IVORY, 4, 22, None), (None, 2, 0, None), (IVORY, 4, 21, None)))
    before = ((74,), (42,), (26, 58))
    for k, (z, row) in enumerate(zip(CASE_FLOORS, rows)):
        books(g, 4, 91, 5, 24, z, row, 11 + k)
        for x in before[k]:
            g.box(x, x + 5, 2, 4, z, z + 7, RED)
            g.box(x + 2, x + 4, 2, 2, z + 2, z + 5, STEEL)
    return g.done()


def build_gallery_ornaments():
    """Two shelves are empty; a stone jug, a vase, a stone bowl, a picture and a clay bowl stand on the third."""
    g = gallery_case()
    z = CASE_FLOORS[2]
    stone = lambda x, y, k: (189, 189, 189) if h2(x // 2, k // 2, 5) > .85 else (123, 123, 123) if x < 10 else SLATE  # noqa: E731
    cylinder(g, 10, 12, lambda k: 4.6 if k < z + 3 else 5.4 if k < z + 8 else 4.4, z, z + 12, stone)
    cylinder(g, 10, 12, 3, z + 10, z + 13, COAL)
    navy, purple = (0, 57, 123), (57, 0, 123)
    cylinder(g, 24, 13, lambda k: 3.4 + 3.2 * math.sin(min(1.0, (k - z) / 13) * math.pi) + (.8 if k > z + 13 else 0), z, z + 15,
             lambda x, y, k: purple if z + 10 <= k <= z + 11 else (0, 82, 172) if z + 7 <= k <= z + 9 or x < 21 else navy)
    cylinder(g, 42, 13, lambda k: 5 + 5.4 * math.sin(min(1.0, (k - z + 2) / 14) * 1.9), z, z + 14,
             lambda x, y, k: (156, 156, 156) if k < z + 2 or k > z + 12 else (123, 123, 123) if h2(x // 2, k // 2, 9) > .45 else SLATE)
    cylinder(g, 42, 13, 7.4, z + 10, z + 15, lambda x, y, k: None if k > z + 11 else COAL)
    for x in range(56, 72):  # the picture leans back in its frame
        for k in range(18):
            y = 9 + k // 5
            rim = x < 59 or x > 68 or k < 3 or k > 14
            view = SLATE if x > 66 else (24, 66, 0) if k < 8 - (x > 63) * 2 else (0, 0, 123) if k > 11 else (0, 82, 172)
            g.box(x, x, y - int(rim), y + 2, z + k, z + k, (WALNUT if x % 5 else BROWN) if rim else view)
    clay = ((165, 131, 107), (132, 107, 82), (99, 74, 66))
    cylinder(g, 81, 12, lambda k: 5 + 3.4 * math.sin(min(1.0, (k - z + 2) / 12) * 1.8), z, z + 12,
             lambda x, y, k: clay[0] if k < z + 3 or k > z + 10 else clay[2 if h2(x // 2, k // 2, 4) > .6 else 1])
    cylinder(g, 81, 12, 5.8, z + 8, z + 13, lambda x, y, k: None if k > z + 9 else COAL)
    return g.done()


def build_mayor_desk():
    """The front is a panel, set back under the board; drawers on his side. Tray, pens, telephone."""
    w, d, top = 188, 68, 34
    g = RgbGrid(w, d, 48)
    g.box(12, w - 13, 8, d - 5, 0, 3, SADDLE)
    g.box(10, w - 11, 6, d - 5, 4, top - 5, lambda x, y, z: grain(COCOA, x, z, 2))
    for x0 in range(16, w - 40, 40):  # panels of the front
        g.box(x0, x0 + 33, 5, 5, 8, top - 9, UMBER)
        g.box(x0 + 3, x0 + 30, 5, 5, 11, top - 12, COCOA)
    g.erase(64, 123, 24, d - 1, 0, top - 6)  # room for his knees
    for x0 in (12, 126):
        for z in (6, 15):
            g.box(x0, x0 + 49, d - 4, d - 4, z, z + 7, UMBER)
            g.box(x0 + 20, x0 + 29, d - 3, d - 3, z + 3, z + 4, (230, 180, 57))
    rounded(g, 0, w - 1, 0, d - 1, top - 5, top, 1, lambda x, y, z: TAUPE if z < top - 2 else UMBER if z < top else BEIGE)

    def board(x, y, z):
        edge = min(x, w - 1 - x, y, d - 1 - y)
        return CREAM if edge in (0, 1, 6, 7) else grain(BEIGE, x, y, 3)

    g.box(0, w - 1, 0, d - 1, top, top, board)
    # The tray: a letter over others.
    x0, y0 = 32, 20
    g.box(x0, x0 + 31, y0, y0 + 31, top + 1, top + 6, lambda x, y, z: SLATE if min(x - x0, x0 + 31 - x) < 2 or y > y0 + 29 else COAL if z < top + 3 else None)
    g.box(x0 + 5, x0 + 26, y0 + 3, y0 + 27, top + 3, top + 3, PAPER)
    g.box(x0 + 4, x0 + 27, y0 + 7, y0 + 24, top + 4, top + 4, WHITE)
    for y in range(y0 + 10, y0 + 23, 3):
        g.box(x0 + 7, x0 + 7 + int(9 + 9 * h2(y, 1, 1)), y, y, top + 4, top + 4, STEEL)
    # The pens.
    cylinder(g, 69.5, 45.5, 4.4, top + 1, top + 9, lambda x, y, z: STEEL if x < 69 else SLATE)
    cylinder(g, 69.5, 45.5, 3.0, top + 9, top + 9, COAL)
    for x, y, tall, c in ((68, 46, 14, (231, 8, 16)), (71, 45, 13, (24, 41, 222)), (70, 47, 12, COAL)):
        g.box(x, x + 1, y, y, top + 9, top + tall, c)
    # The telephone, its dial and the receiver on the fork.
    cx, y0 = 144, 20
    for z in range(8):
        half = 10 - z // 2
        g.box(cx - half, cx + half, y0 + z // 2, y0 + 15 - z // 3, top + 1 + z, top + 1 + z, COAL if z != 2 else SLATE)
    for a in range(10):
        g.set(int(round(cx + 4 * math.cos(a * .55 - .9))), y0 + 3, top + 5 + int(round(2 * math.sin(a * .55 - .9))), PAPER)
    ball(g, cx, y0 + 3, top + 5, 1.2, STEEL)
    g.box(cx - 5, cx + 5, y0 + 9, y0 + 11, top + 9, top + 10, SLATE)
    g.box(cx - 13, cx + 13, y0 + 8, y0 + 12, top + 11, top + 12, lambda x, y, z: SLATE if z == top + 12 and y == y0 + 10 else COAL)
    for side in (-11, 11):
        rounded(g, cx + side - 3, cx + side + 3, y0 + 7, y0 + 13, top + 8, top + 12, 2, COAL)
    for k in range(34):  # the cord
        g.set(int(round(cx - 13 - k * .28)), int(round(y0 + 9 + 2 * math.sin(k * 1.3))), top + 1, SLATE)
    return g.done()


def build_mayor_chair():
    """Tufted caramel leather between two rolled wings; it looks to the south."""
    w, d, h = 64, 40, 60
    g = RgbGrid(w, d, h)
    cylinder(g, 31.5, 20, 3, 3, 14, SLATE)
    for a in range(5):  # a star on castors
        for r in range(15):
            x, y = int(round(31.5 + r * math.cos(a * 1.2566 + .3))), int(round(20 + r * math.sin(a * 1.2566 + .3)))
            g.box(x - 1, x + 1, y - 1, y + 1, 3 if r < 13 else 0, 4, COAL)
    rounded(g, 8, w - 9, 4, 33, 14, 20, 3, WALNUT)
    rounded(g, 12, w - 13, 2, 31, 19, 26, 4, lambda x, y, z: CARAMEL if z > 24 and h2(x // 4, y // 3, 2) > .3 else TAN)

    def hide(x, y, z):  # the back, buttons in a lozenge, darker in the folds
        if y > 32:
            return WALNUT
        u, v = (x - 31.5) / 11, (z - 40) / 9
        fold = min(abs((u + v) % 1 - .5), abs((u - v) % 1 - .5))
        return WALNUT if fold > .44 else CARAMEL if z > 52 or fold < .12 else TAN

    rounded(g, 12, w - 13, 26, 37, 22, h - 3, 5, hide)
    for bx, bz in ((23, 34), (39, 34), (23, 46), (39, 46), (31, 40)):
        g.box(bx, bx + 1, 24, 27, bz, bz + 1, None)
        g.box(bx, bx + 1, 27, 27, bz, bz + 1, SADDLE)
    for x0, x1 in ((1, 14), (w - 15, w - 2)):  # the wings, and the arms with their pale fronts
        rounded(g, x0, x1, 23, 37, 18, h - 1, 6, lambda x, y, z: HONEY if z > h - 9 and x - x0 < 7 else CARAMEL if x - x0 < 9 else TAN)
        rounded(g, x0 + 1, x1 - 1, 2, 30, 18, 33, 5, lambda x, y, z: HONEY if y < 5 else CARAMEL if z > 30 else TAN)
        g.box(x0 + 5, x1 - 5, 2, 2, 24, 27, WALNUT)
    return g.done()


def build_mayor_cafe():
    g = RgbGrid(64, 108, 48)
    chair(g, 31.5, 85.5, 0, -1)
    chair(g, 31.5, 21.5, 0, 1)
    table(g, 0, 63, 24, 83, 28)
    # The mug and what is left in it.
    lilac, violet, deep = (222, 172, 255), (173, 82, 255), (123, 0, 255)
    cylinder(g, 40, 46, 5.4, 29, 29, violet)
    cylinder(g, 40, 46, 4.6, 30, 37, lambda x, y, z: lilac if x < 41 else violet)
    cylinder(g, 40, 46, 3.4, 37, 37, (66, 33, 16))
    for a in range(20):
        t = a / 19 * math.pi - math.pi / 2
        g.box(int(round(44 + 4 * math.cos(t))), int(round(45 + 4 * math.cos(t))), 45, 46, int(round(33.5 + 3 * math.sin(t))), int(round(33.5 + 3 * math.sin(t))), deep)
    return g.done()


def build_mayor_conference():
    g = RgbGrid(224, 152, 48)
    for x in (64, 112, 160):
        chair(g, x - .5, 121.5, 0, -1)
        chair(g, x - .5, 30.5, 0, 1)
    chair(g, 20.5, 75.5, 1, 0)
    chair(g, 203.5, 75.5, -1, 0)
    table(g, 32, 191, 38, 113, 28)
    # The open book: two bulging leaves over blue boards, lines and a picture on them.
    ivory, blue = (255, 251, 222), (57, 65, 255)
    x0, y0 = 144, 50
    g.box(x0, x0 + 31, y0, y0 + 21, 29, 29, blue)
    for x in range(32):
        rise = 31 + int(round(1.6 * math.sin(abs(x - 15.5) / 16 * 2.7)))
        g.box(x0 + x, x0 + x, y0 + 2, y0 + 21, 30, rise, ivory if x not in (15, 16) else TAUPE)
        for y in range(y0 + 6, y0 + 19, 3):
            if 2 < x < 13 - int(3 * h2(y, 2, 2)) or (x > 24 and x < 29):
                g.set(x0 + x, y, rise, SLATE)
        if 18 < x < 23:
            g.box(x0 + x, x0 + x, y0 + 9, y0 + 16, rise, rise, lambda x, y, z: SLATE if x in (x0 + 19, x0 + 22) or y in (y0 + 9, y0 + 16) else STEEL)
    return g.done()


def build_mayor_diorama():
    """The city in small on its table: streets of pale blue, in the blocks what the picture has there."""
    w, d, top = 144, 176, 30
    g = RgbGrid(w, d, 66)
    frame, street, kerb = (205, 98, 0), (205, 255, 255), (246, 238, 230)
    table(g, 0, w - 1, 0, d - 1, top, leg=6)
    bx0, bx1, by0, by1 = 16, 127, 14, 157  # the board, sunk in a frame of orange wood
    g.box(bx0 - 2, bx1 + 2, by0 - 2, by1 + 2, top + 1, top + 3, frame)
    g.box(bx0, bx1, by0, by1, top + 1, top + 3, lambda x, y, z: street if z == top + 1 else None)
    g.erase(bx0, bx1, by0, by1, top + 2, top + 3)
    base = top + 2
    grass, olive, forest = (98, 131, 0), (66, 98, 0), (0, 98, 24)

    def ground(x, y, wide, deep, paint=kerb):
        """A block with rounded corners and a hedge along it; (x, y) its middle, from the picture's top."""
        x, y = int(x * 2), int(d - y * 2)
        x0, x1, y0, y1 = x - wide, x + wide - 1, y - deep, y + deep - 1
        for yy in range(y0, y1 + 1):
            for xx in range(x0, x1 + 1):
                corner = max(0, 3 - min(xx - x0, x1 - xx)) + max(0, 3 - min(yy - y0, y1 - yy))
                if corner < 4 and bx0 <= xx <= bx1 and by0 <= yy <= by1:
                    rim = min(xx - x0, x1 - xx, yy - y0, y1 - yy) == 0
                    g.set(xx, yy, base, forest if rim and h2(xx // 2, yy // 2, 3) > .45 else paint)
        return x, y

    def tree(x, y, r=2.2, c=(0, 156, 0)):
        g.set(int(x), int(y), base + 1, SADDLE)
        ball(g, x, y, base + 2 + r, r, lambda xx, yy, zz: c if zz > base + 3 or xx < x else forest)

    def dome(x, y, r, wall, roof, shade):
        cylinder(g, x, y, r, base + 1, base + 4, lambda xx, yy, zz: shade if zz == base + 3 and (xx + yy) % 3 else wall)
        for z in range(int(r) + 1):
            cylinder(g, x, y, lambda zz: math.sqrt(max(0, r * r - (zz - base - 5) ** 2)), base + 5 + z, base + 5 + z, lambda xx, yy, zz: roof if xx < x + r / 3 else shade)
        g.box(int(x), int(x), int(y), int(y), base + 5 + int(r), base + 8 + int(r), WHITE)

    def house(x, y, wide, deep, tall, wall, roof, glass=(156, 172, 255)):
        x0, x1, y0, y1 = int(x - wide), int(x + wide), int(y - deep), int(y + deep)
        g.box(x0, x1, y0, y1, base + 1, base + tall, lambda xx, yy, zz: glass if (zz - base) % 3 == 2 and (xx + yy) % 3 and (xx in (x0, x1) or yy in (y0, y1)) else wall)
        g.box(x0, x1, y0, y1, base + tall, base + tall + 1, roof)

    violet, plum, red, wine = (156, 57, 255), (98, 24, 189), (255, 0, 0), (172, 0, 0)
    blue, navy, haze, lime = (0, 0, 255), (0, 0, 156), (156, 164, 255), (0, 189, 0)
    x, y = ground(19.5, 12, 12, 7)  # a hall with a violet roof
    house(x, y + 1, 9, 4, 8, kerb, violet)
    for xx, yy, ww, dd in ((38, 10, 13, 8), (51, 12, 12, 7)):  # the park on the hill
        x, y = ground(xx, yy, ww, dd, grass)
        rounded(g, x - ww + 2, x + ww - 3, y - dd + 2, y + dd - 2, base, base + 4, 3, lambda a, b, c: olive if h2(a // 2, b // 2, c) > .6 else grass)
        for k in range(5):
            ball(g, x - ww + 5 + 4 * k, y - 2 + 5 * h2(k, xx, 1), base + 6, 2.2, (0, 156, 0) if k % 2 else forest)
    x, y = ground(53, 22, 13, 9, (239, 156, 57))  # red roofs, the middle one higher
    house(x, y + 2, 11, 4, 6, haze, red)
    house(x, y + 2, 4, 5, 10, haze, wine)
    for k in (-9, 9):
        tree(x + k, y - 5)
    x, y = ground(19.5, 25, 13, 10, grass)  # two green domes
    dome(x - 5, y, 5.4, kerb, lime, (0, 123, 0))
    dome(x + 6, y + 1, 4.6, kerb, (148, 172, 0), olive)
    x, y = ground(36, 30, 13, 21, kerb)  # the great hall: a blue vault, wings round a court with a pool
    for z in range(9):
        half = int(round(math.sqrt(max(0, 81 - z * z))))
        g.box(x - half, x + half, y + 6, y + 16, base + 6 + z, base + 6 + z, blue if z > 2 else navy)
    g.box(x - 9, x + 9, y + 6, y + 16, base + 1, base + 6, lambda a, b, c: haze if (a + c) % 3 else kerb)
    for side in (-11, 9):
        g.box(x + side, x + side + 2, y - 17, y + 5, base + 1, base + 4, (205, 131, 82))
        for k in range(4):
            tree(x + side + 1, y - 16 + 6 * k, 1.7)
    g.box(x - 4, x + 4, y - 9, y - 3, base + 1, base + 1, (24, 172, 239))
    x, y = ground(18, 39, 12, 9)  # a red cube
    house(x, y + 1, 5, 5, 10, kerb, red)
    tree(x + 9, y - 4)
    x, y = ground(54, 40, 12, 11)  # blue towers in steps
    for k, (dx, dy, tall) in enumerate(((-3, 6, 17), (3, 3, 13), (-1, -3, 8))):
        house(x + dx, y + dy, 3, 3, tall, haze, blue)
    ball(g, x - 6, y - 7, base + 2, 2, red)
    x, y = ground(20, 53, 12, 9)  # a blue tower
    house(x + 3, y + 1, 5, 5, 14, haze, blue)
    g.box(x - 9, x - 5, y - 4, y + 4, base + 1, base + 3, WHITE)
    x, y = ground(36, 55, 13, 9, grass)  # a violet dome in a ring of hedge
    dome(x, y, 5.6, kerb, violet, plum)
    for k in range(10):
        ball(g, x + 11 * math.cos(k * .628), y + 6.5 * math.sin(k * .628), base + 1, 1.6, olive)
    for xx, yy, n in ((53, 55, 9), (19, 70, 7)):  # two gardens
        x, y = ground(xx, yy, 13, 9, grass)
        for k in range(n):
            tree(x - 9 + 19 * h2(k, xx, 2), y - 5 + 11 * h2(k, xx, 3), 1.6 + h2(k, xx, 4), lime if k % 3 else (222, 57, 66))
    x, y = ground(36.5, 69, 13, 9)  # a violet block over blue glass
    house(x, y + 1, 8, 5, 9, haze, violet)
    x, y = ground(53, 70, 13, 9, grass)  # white towers among trees
    for dx, tall in ((-7, 12), (1, 17), (7, 10)):
        house(x + dx, y + 1, 2, 2, tall, WHITE, PAPER)
    for k in range(6):
        tree(x - 10 + 4 * k, y - 5, 1.6)
    return g.done()


def build_mayor_plant():
    """A round crimson pot; pointed blades arch out of it on all sides, the outer ones the lowest."""
    w, h = 64, 62
    g = RgbGrid(w, w, h)
    mid = (w - 1) / 2
    wine, crimson, shine = (123, 0, 0), (205, 24, 49), (255, 115, 131)
    for z in range(24):
        r = 13.6 * math.sin(math.pi * (z + 6) / 34) ** .7
        for y in range(w):
            for x in range(w):
                off = math.hypot(x - mid, y - mid)
                if off > r or (z > 20 and off < r - 2.5):
                    continue
                lit = math.hypot(x - mid + 6, z - 15) < 2.6 and y < mid
                g.set(x, y, z, shine if lit else crimson if x < mid + 5 and z > 4 else wine)
    cylinder(g, mid, mid, 9.5, 20, 20, (74, 49, 28))
    greens = ((0, 82, 0), (0, 123, 0), (0, 172, 16), (57, 222, 57))
    for ring, (count, reach, rise, seed) in enumerate(((13, 29, 13, 1), (11, 24, 22, 2), (9, 17, 31, 3), (5, 8, 36, 4))):
        for n in range(count):
            a = (n + .6 * h2(n, ring, seed)) * math.tau / count
            far = reach * (.82 + .22 * h2(n, seed, 6))
            for t in range(int(far * 2.4)):
                f = t / (far * 2.4)
                r = far * f
                z = 21 + rise * math.sin(f * 2.2) - (6 * f * f if ring < 2 else 0)
                half = 2.3 * (1 - f) ** .6 * min(1, .4 + 3 * f)
                for s in range(-4, 5):
                    if abs(s) / 2 > half:
                        continue
                    x, y = mid + r * math.cos(a) - s / 2 * math.sin(a), mid + r * math.sin(a) + s / 2 * math.cos(a)
                    c = greens[0] if s == 0 and f < .8 else greens[min(3, 1 + int(f * 2.6) + (1 if ring > 1 and s < 0 else 0))]
                    g.set(int(round(x)), int(round(y)), int(round(z + abs(s) * .18)), c)
    return g.done()


# The hall's columns are OAM sprites drawn by capsule_pillar.vox, 36 px tall like the plaza's; the hall
# paints a taller shaft over each, up to a dark block.
def build_mayor_pillar_top():
    w, shaft, block = 32, 25, 18
    h = shaft + 3 + block
    marble, shade, dim = (244, 252, 255), (205, 222, 230), (156, 168, 176)
    g = RgbGrid(w, w, h)
    mid = (w - 1) / 2

    def stone(r, z0, z1, fluted=False):
        for z in range(z0, z1 + 1):
            for y in range(w):
                for x in range(w):
                    off, a = math.hypot(x - mid, y - mid), math.atan2(y - mid, x - mid)
                    if off <= r - (.9 if fluted and math.cos(a * 16) > .35 else 0):
                        g.set(x, y, z, marble if x < mid + r * .1 else shade if x < mid + r * .62 else dim)

    stone(11.6, 0, shaft - 1, True)
    stone(13.4, shaft, shaft + 2)
    rounded(g, 0, w - 1, 0, w - 1, h - block, h - 1, 1,
            lambda x, y, z: COAL if x in (0, w - 1) or z < h - block + 2 else SLATE if h2(x // 3, y // 3, z // 4) > .25 else (107, 107, 107))
    return g.done()


MODELS = [
    ("furniture_mayor_plant.vox", build_mayor_plant),
    ("furniture_mayor_desk.vox", build_mayor_desk),
    ("furniture_mayor_chair.vox", build_mayor_chair),
    ("furniture_mayor_aquarium.vox", build_mayor_aquarium),
    ("furniture_mayor_bookshelf.vox", build_mayor_bookshelf),
    ("furniture_mayor_cabinet.vox", build_mayor_cabinet),
    ("gallery_case_books.vox", build_gallery_books),
    ("gallery_case_ornaments.vox", build_gallery_ornaments),
    ("furniture_mayor_cafe.vox", build_mayor_cafe),
    ("furniture_mayor_conference.vox", build_mayor_conference),
    ("furniture_mayor_diorama.vox", build_mayor_diorama),
    ("furniture_mayor_pillar_top.vox", build_mayor_pillar_top),
]


def main():
    out_dir = os.path.join("assets", "models", "interiors")
    os.makedirs(out_dir, exist_ok=True)
    # The shared empty cap still clears the Capsule Corp pillar art.
    prop_dir = os.path.join("assets", "models", "props")
    os.makedirs(prop_dir, exist_ok=True)
    empty_path = os.path.join(prop_dir, "pillar_cap_hidden.vox")
    write_vox(empty_path, 1, 1, 1, bytearray(1), [(128, 128, 128)])
    print(f"wrote {empty_path}: empty")

    for filename, builder in MODELS:
        sx, sy, sz, data, pal = builder()
        path = os.path.join(out_dir, filename)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n} voxels")


if __name__ == "__main__":
    main()
