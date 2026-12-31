#!/usr/bin/env python3
"""Generate furniture and balcony railing models for Capsule Corp interiors.

Writes capsule_*.vox into assets/models/interiors/.

Run from the repository root:
  python3 tools/assets/interiors/make_capsule_interior.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, h2, hollow_interior, write_vox  # noqa: E402


def set_vox(data, sx, sy, sz, x, y, z, c):
    if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
        data[(z * sy + y) * sx + x] = c


def fill_box(data, sx, sy, sz, x0, x1, y0, y1, z0, z1, c):
    for z in range(max(0, z0), min(sz - 1, z1) + 1):
        z_off = z * sx * sy
        for y in range(max(0, y0), min(sy - 1, y1) + 1):
            y_off = z_off + y * sx
            for x in range(max(0, x0), min(sx - 1, x1) + 1):
                data[y_off + x] = c


# ---------------------------------------------------------------------------
# 1. Plush purple sofa with 2 blue throw pillows (capsule_sofa.vox), facing east; two voxels to
#    a pixel, as the table and the lamp below.
# ---------------------------------------------------------------------------
VIOLET, LILAC, DEEP, NIGHT = (156, 57, 255), (189, 115, 255), (123, 0, 255), (90, 0, 189)


def build_sofa():
    w, d, h = 60, 96, 46
    g = RgbGrid(w, d, h)

    def cloth(y0, y1, z1, lit=2):
        """Lilac where the stuffing swells into the light, deep violet towards the seams."""
        def paint(x, y, z):
            side = min(y - y0, y1 - y) + 1.6 * (h2(x // 2, y // 2, z // 2) - .5)
            if z >= z1 - lit and side > 3.2:
                return LILAC
            return DEEP if side < 1.4 or z < z1 - 14 else VIOLET
        return paint

    for x in (5, w - 9):  # turned wooden feet
        for y in (5, d - 9):
            g.box(x, x + 3, y, y + 3, 0, 4, (98, 57, 32))
    rounded(g, 2, w - 3, 3, d - 4, 4, 16, 2, lambda x, y, z: NIGHT if z < 7 else DEEP)
    for y in range(4, d - 4, 3):  # a fringe of piping along the hem
        g.set(w - 3, y, 5, LILAC)
    # The back, a roll the whole length, tufted.
    rounded(g, 0, 17, 1, d - 2, 6, h - 1, 8, cloth(1, d - 2, h - 1))
    for k, y in enumerate(range(16, d - 10, 13)):
        for z in (28, 37):
            g.box(17, 18, y - 1, y + 1, z - 1, z + 1, None)
            g.set(16, y, z, NIGHT)
            for a, b in ((-2, 0), (2, 0), (0, 2), (0, -2)):
                g.set(17, y + a, z + b, DEEP)
    # Three seats, each with its own plump cushion and one behind it.
    for k in range(3):
        y0 = 15 + 22 * k
        rounded(g, 16, w - 3, y0, y0 + 21, 14, 25, 5, cloth(y0, y0 + 21, 25, 1))
        rounded(g, 13, 23, y0 + 1, y0 + 20, 22, 39, 5, cloth(y0 + 1, y0 + 20, 39))
        g.box(w - 3, w - 3, y0 + 3, y0 + 18, 19, 19, LILAC)
        for y in (y0, y0 + 21):
            g.box(20, w - 4, y, y, 24, 25, None)
    # Arms, rolled over outwards, a rosette of pleats on their fronts.
    for y0, y1 in ((0, 15), (d - 16, d - 1)):
        rounded(g, 4, w - 2, y0 + 2, y1 - 2, 5, 26, 3, cloth(y0, y1, 26))
        rounded(g, 3, w - 1, y0, y1, 20, 34, 7, cloth(y0, y1, 34, 1))
        cy, cz = (y0 + y1) / 2, 27
        for y in range(y0, y1 + 1):
            for z in range(20, 35):
                r, a = math.hypot(y - cy, z - cz), math.atan2(z - cz, y - cy)
                if g.get(w - 1, y, z) and r < 6.5:
                    g.set(w - 1, y, z, NIGHT if r < 1.3 else LILAC if int((a + math.pi) * 8 / math.pi) % 2 else DEEP)
        g.box(w - 2, w - 2, y0 + 4, y1 - 4, 8, 18, DEEP)
    # Two pillows thrown on it, each askew.
    sky, pale, sea = (90, 181, 255), (148, 205, 255), (24, 139, 255)
    for cy, turn in ((28, .5), (68, -.38)):
        for u in (n / 2 for n in range(-24, 25)):
            for v in (n / 2 for n in range(-24, 25)):
                for t in range(-4, 5):
                    thick = 4.2 * (1 - (u / 12.5) ** 4) * (1 - (v / 12.5) ** 4)
                    if abs(t) > max(.6, thick):
                        continue
                    y = u * math.cos(turn) - v * math.sin(turn)
                    z = u * math.sin(turn) + v * math.cos(turn)
                    lean = 28 + t - z * .55
                    piping = max(abs(u), abs(v)) >= 11
                    c = sea if piping else pale if z > 1 + 3 * h2(int(u // 2) + 20, int(v // 2) + 20, 7) and t > 0 else sky
                    g.set(int(round(lean)), int(round(cy + y)), int(round(37 + z * .84)), c)
    return g.done()


# ---------------------------------------------------------------------------
# 2. Round blue dining table with four green chairs (capsule_dining_table.vox), 64 x 64 px
# ---------------------------------------------------------------------------
def build_dining_table():
    w, h = 128, 50
    blue, rim, glint = (24, 139, 255), (0, 82, 172), (148, 205, 255)
    steel, grey, black = (156, 160, 168), (123, 123, 123), (65, 65, 70)
    oak, bark, dark = (205, 131, 82), (139, 82, 41), (98, 57, 32)
    leaf, fresh, moss = (0, 189, 0), (0, 222, 0), (0, 123, 0)
    g = RgbGrid(w, w, h)
    mid = (w - 1) / 2

    def chair(ux, uy):
        """Steel legs, a padded seat, a padded back between wooden posts; (ux, uy) looks to the table."""
        cx, cy = mid - ux * 50, mid - uy * 50

        def put(u, v, z, c):
            g.set(math.floor(cx + ux * u - uy * v + .5), math.floor(cy + uy * u + ux * v + .5), z, c)

        def slab(u0, u1, v0, v1, z0, z1, c):
            for z in range(z0, z1 + 1):
                for u in range(u0, u1 + 1):
                    for v in range(v0, v1 + 1):
                        put(u, v, z, c(u, v, z) if callable(c) else c)

        for v in (-13, 11):
            slab(-13, -11, v, v + 2, 0, 21, lambda u, v, z: black if z < 2 else steel if u == -11 else grey)
            slab(9, 11, v, v + 2, 0, 19, lambda u, v, z: black if z < 2 else steel if u == 11 else grey)
            slab(-10, 8, v + 1, v + 1, 7, 8, grey)
            slab(-13, -11, v, v + 2, 22, 47, lambda u, v, z: bark if u == -13 else oak)
        slab(-12, 11, -13, 13, 19, 21, lambda u, v, z: bark if z < 21 else oak)
        for u in range(-10, 12):  # the seat swells to its middle
            for v in range(-12, 13):
                edge = min(u + 10, 11 - u, v + 12, 12 - v)
                top = 22 + min(3, edge)
                for z in range(22, top + 1):
                    put(u, v, z, moss if edge == 0 else fresh if edge > 4 and h2(u // 2 + 20, v // 2 + 20, 4) > .62 else leaf)
        for u, v in ((-4, -5), (-4, 5), (4, -5), (4, 5)):
            put(u, v, 25, moss)
        slab(-13, -11, -13, 13, 45, 48, lambda u, v, z: oak if z > 46 else bark)
        slab(-13, -11, -10, 10, 27, 28, bark)
        for v in range(-10, 11):  # the pad of the back, its panel of wood behind
            for z in range(29, 45):
                edge = min(v + 10, 10 - v, z - 29, 44 - z)
                put(-13, v, z, dark if edge < 2 else bark)
                put(-12, v, z, moss)
                for t in range(min(2, edge) + 1):
                    put(-11 + t, v, z, moss if edge == 0 else fresh if z > 39 and edge > 1 else leaf)
        for v in (-5, 0, 5):
            put(-9, v, 36, moss)

    for ux, uy in ((0, -1), (0, 1), (1, 0), (-1, 0)):
        chair(ux, uy)
    # A chrome stem on a foot with a black sole, arms under the top.
    for z, r, c in ((0, 21, black), (1, 21, grey), (2, 20, steel), (3, 16, steel), (4, 11, (214, 218, 226))):
        cylinder(g, mid, mid, r, z, z, c)
    cylinder(g, mid, mid, lambda z: 4.5 + 6 * max(0, (8 - z) / 5) ** 2 + 5 * max(0, (z - 22) / 7) ** 2, 5, 29,
             lambda x, y, z: (231, 235, 239) if x < mid - 2 else steel if x < mid + 2 else grey)
    for x in range(w):
        for off in (-1, 0, 1):
            if 6 < abs(x - mid) < 36:
                g.box(x, x, int(mid) + off, int(mid) + off, 27, 29, grey)
                g.box(int(mid) + off, int(mid) + off, x, x, 27, 29, grey)
    # The top: thick glass, its rim deep blue, a glint along the front and the window's in its middle.
    for y in range(w):
        for x in range(w):
            r = math.hypot(x - mid, y - mid)
            if r > 43.4:
                continue
            g.box(x, x, y, y, 30, 34 if r < 42.4 else 33, rim if r > 40.6 else blue)
            a = math.atan2(y - mid, x - mid)
            streak = (x - mid) * .8 + (y - mid) * .6
            if r > 40.6:
                g.set(x, y, 34 if r < 42.4 else 33, glint if -2.6 < a < -.7 and r < 42.4 else rim)
            elif r < 33 and (-14 < streak < -9 or -6 < streak < -4) and y > mid - 14:
                g.set(x, y, 34, glint if h2(x // 2, y // 2, 6) > .25 else (74, 165, 255))
    return g.done()


# ---------------------------------------------------------------------------
# 3. Beige side table with a lamp of violet glass (capsule_lamp_table.vox), 24 x 24 px
# ---------------------------------------------------------------------------
def build_lamp_table():
    w, h, top = 48, 66, 24
    sand, cream, white = (205, 172, 148), (222, 197, 180), (246, 238, 230)
    tan, brown, dark = (164, 131, 106), (131, 106, 82), (98, 74, 65)
    lit = ((231, 206, 255), (189, 115, 255), (156, 57, 255), (255, 247, 222))
    g = RgbGrid(w, w, h, glow=(*lit, white, cream))
    mid = (w - 1) / 2
    for x in (4, w - 10):  # tapering legs
        for y in (4, w - 10):
            for z in range(0, top - 4):
                slim = 1 if z < 9 else 0
                g.box(x + slim, x + 5 - slim, y + slim, y + 5 - slim, z, z, dark if z < 2 else brown if x > mid else tan)
    g.box(4, w - 5, 4, w - 5, top - 9, top - 4, tan)
    g.box(12, w - 13, 3, 3, top - 9, top - 5, sand)  # a small drawer in front
    g.box(22, 25, 2, 2, top - 8, top - 7, dark)
    rounded(g, 0, w - 1, 0, w - 1, top - 4, top, 2, lambda x, y, z: sand if z > top - 2 else tan)
    for y in range(2, w - 2):  # the pool of its light on the top
        for x in range(2, w - 2):
            r = math.hypot(x - mid, y - mid) + 2.2 * h2(x // 2, y // 2, 2)
            g.set(x, y, top, white if r < 12 else cream if r < 18.5 else sand)
    # The foot, the glass, the neck.
    cylinder(g, mid, mid, lambda z: 6.5 - (z - top), top + 1, top + 2, NIGHT)
    for z in range(top + 3, top + 21):
        r = 3.4 + 5.4 * math.sin((z - top - 1) / 20 * math.pi) ** .8
        for y in range(w):
            for x in range(w):
                off = math.hypot(x - mid, y - mid)
                if off <= r:
                    glint = math.hypot(x - mid + 3, z - top - 14) < 2.2 and y < mid
                    g.set(x, y, z, lit[0] if glint or z > top + 18 else NIGHT if z < top + 6 else lit[2] if z < top + 11 else lit[1])
    cylinder(g, mid, mid, 1.6, top + 21, h - 4, (156, 156, 156))
    # The shade: a shell of pleats, open below, where the bulb shines.
    for z in range(top + 19, h - 2):
        u = (z - top - 19) / (h - 22 - top)
        r = 17.5 - 11.5 * u ** 1.5
        for y in range(w):
            for x in range(w):
                off, a = math.hypot(x - mid, y - mid), math.atan2(y - mid, x - mid)
                fold = math.sin(a * 14)
                scallop = 1.6 if z < top + 21 and fold < -.2 else 0
                if r - 2.6 < off <= r + .5 * fold - scallop * 2:
                    g.set(x, y, z, lit[3] if off < r - 1.3 else (246, 246, 246) if fold > .3 else (214, 214, 214) if fold > -.4 else (172, 172, 180))
    cylinder(g, mid, mid, 6.4, h - 3, h - 3, (246, 246, 246))
    ball(g, mid, mid, top + 26, 3.6, lit[3])
    cylinder(g, mid, mid, 1.6, h - 2, h - 1, VIOLET)
    return g.done()


# ---------------------------------------------------------------------------
# 4. Wardrobe, hall table, fridge, kitchen counter, coffee tables: two voxels to a pixel
# ---------------------------------------------------------------------------
BEIGE, CREAM, TAN, BROWN, DARK = (205, 172, 148), (222, 197, 180), (164, 131, 106), (131, 106, 82), (98, 74, 65)


def streaked(base, along, across, seed):
    """Fine streaks of wood, a voxel wide."""
    f = .94 if h2(int(along + 7 * across) // 24, int(across), seed) > .72 else 1.0
    return tuple(int(v * f) for v in base)


def beige_table(g, x0, x1, y0, y1, top):
    """The house's table: a thick board, rounded, a pale line along its edge, on tapering legs."""
    for x in (x0 + 3, x1 - 9):
        for y in (y0 + 3, y1 - 9):
            for z in range(top - 5):
                slim = 1 if z < top // 3 else 0
                g.box(x + slim, x + 6 - slim, y + slim, y + 6 - slim, z, z, DARK if z < 2 else BROWN)
    g.box(x0 + 5, x1 - 5, y0 + 5, y1 - 5, top - 8, top - 5, DARK)
    rounded(g, x0, x1, y0, y1, top - 5, top, 2, lambda x, y, z: TAN if z < top - 1 else BEIGE)

    def board(x, y, z):
        edge = min(x - x0, x1 - x, y - y0, y1 - y)
        return None if g.get(x, y, z) is None else CREAM if edge < 2 else streaked(BEIGE, x, y, 5)

    g.box(x0, x1, y0, y1, top, top, board)


def build_coffee_table(w, d):
    g = RgbGrid(2 * w, 2 * d, 24)
    beige_table(g, 0, 2 * w - 1, 0, 2 * d - 1, 23)
    return g.done()


def build_hall_table():
    """A red flower in a round green pot stands on it."""
    g = RgbGrid(48, 32, 60)
    beige_table(g, 0, 47, 0, 31, 23)
    green, bright, moss, cx, cy = (0, 131, 0), (0, 172, 0), (0, 90, 8), 24.5, 17.5
    for z in range(24, 38):
        r = 6.2 + 2.6 * math.sin((z - 24) / 13 * 2.7)
        cylinder(g, cx, cy, r, z, z, lambda x, y, z: moss if x > cx + 4 or z < 26 else bright if x < cx - 1 and z > 30 else green)
    cylinder(g, cx, cy, 5.4, 37, 37, (82, 49, 24))
    for k in range(7):  # leaves over the rim
        a = k * math.tau / 7
        for t in range(9):
            x, y = cx + (3 + t * .8) * math.cos(a), cy + (3 + t * .8) * math.sin(a)
            g.box(int(x), int(x) + 1, int(y), int(y), int(38 + 3 * math.sin(t / 3)), int(38 + 3 * math.sin(t / 3)), (165, 206, 107) if t < 6 else (107, 148, 41))
    g.box(24, 25, 17, 18, 38, 46, (57, 123, 16))
    red, deep, pink = (255, 0, 0), (189, 0, 0), (255, 107, 107)
    for k in range(5):  # five petals round a green heart, facing the room
        a = k * math.tau / 5 + .3
        ball(g, cx + 5 * math.cos(a), 15.5, 50 + 5 * math.sin(a), 3.7, lambda x, y, z, k=k: None if y > 17 else pink if k == 0 and x > cx + 4 else deep if y > 14 or (x + z) % 5 == 0 else red)
    ball(g, cx, 14.5, 50, 2.4, (140, 132, 0))
    return g.done()


def build_wardrobe():
    """A cornice with a scroll in its middle, two doors, a carved panel set in each."""
    w, d, h = 64, 32, 88
    wood, rim, orange, umber = (139, 82, 41), (172, 90, 57), (123, 57, 0), (98, 57, 32)
    black, frame, panel, carve = (41, 41, 41), (164, 131, 106), (98, 74, 65), (131, 106, 82)
    g = RgbGrid(w, d, h)
    for x0 in (1, w - 13):  # feet
        for y0 in (2, d - 9):
            rounded(g, x0, x0 + 11, y0, y0 + 6, 0, 6, 2, umber)
    rounded(g, 0, w - 1, 0, d - 1, 5, 9, 1, lambda x, y, z: rim if z == 9 else wood)
    g.box(2, w - 3, 3, d - 1, 9, h - 14, lambda x, y, z: streaked(orange if y < 5 else wood, z, x + y, 2))
    for x0, x1 in ((6, 29), (34, 57)):
        g.box(x0, x1, 2, 3, 12, 68, umber)
        g.box(x0 + 1, x1 - 1, 2, 2, 13, 67, black)
        g.box(x0 + 3, x1 - 3, 1, 2, 15, 65, frame)
        g.erase(x0 + 6, x1 - 6, 1, 2, 18, 62)
        g.box(x0 + 6, x1 - 6, 3, 3, 18, 62, panel)
        mid = (x0 + x1) / 2
        for x in range(x0 + 6, x1 - 5):  # fans in the upper corners, a wreath below, a garland under it
            for z in range(18, 63):
                corner = min(math.hypot(x - x0 - 6, z - 62), math.hypot(x - x1 + 6, z - 62))
                ring = math.hypot(x - mid, z - 35)
                if (corner < 7 and int(corner) % 2 == 0) or 3 < ring < 5.6 or abs(z - 24 - .12 * (x - mid) ** 2) < 1:
                    g.set(x, 2, z, frame if ring < 4.4 or corner < 3 else carve)
                elif ring <= 3:
                    g.set(x, 3, z, black)
        inner = x1 - 1 if x0 < 30 else x0 + 1
        g.box(inner, inner, 0, 1, 36, 41, (230, 180, 74))
    g.box(30, 33, 2, 3, 10, 70, orange)
    for z, out in ((h - 14, 3), (h - 13, 2), (h - 12, 2), (h - 11, 1)):  # the cornice in steps
        g.box(out, w - 1 - out, out, d - 1, z, z, orange if z % 2 else umber)
    rounded(g, 0, w - 1, 0, d - 1, h - 10, h - 5, 1, lambda x, y, z: rim if z > h - 7 else wood)
    g.box(2, w - 3, 2, d - 1, h - 5, h - 5, lambda x, y, z: streaked(wood, x, y, 6))
    for x in range(-13, 14):  # the scroll
        tall = int(round(7 * math.cos(x / 13 * math.pi / 2) ** 1.6))
        g.box(31 + x, 31 + x, 0, 2, h - 10, h - 9 + tall, umber if abs(x) < 4 and tall > 5 else rim if x % 5 else orange)
    ball(g, 31, 1, h - 6, 2.2, orange)
    return g.done()


def build_fridge():
    """Two doors with rounded edges and copper handles, a grey top, a grille at its back."""
    w, d, h = 48, 32, 78
    white, cool, grey, slate, black = (255, 255, 255), (222, 222, 222), (156, 156, 156), (123, 123, 123), (41, 41, 41)
    g = RgbGrid(w, d, h)
    g.box(3, w - 4, 6, d - 3, 0, 3, black)
    g.box(1, w - 2, 5, d - 3, 3, h - 5, cool)
    for z0, z1 in ((4, 40), (43, h - 7)):
        rounded(g, 0, w - 1, 0, 6, z0, z1, 3, lambda x, y, z: cool if x > w - 5 or z < z0 + 2 else white)
        g.box(5, 8, 0, 0, z1 - 21, z1 - 8, lambda x, y, z: (139, 82, 41) if x == 8 or z < z1 - 19 else (205, 131, 82))
    g.box(2, w - 3, 4, 5, 41, 42, black)
    g.box(30, 41, 0, 0, h - 14, h - 13, (164, 189, 222))
    rounded(g, 0, w - 1, 1, d - 1, h - 6, h - 1, 3, lambda x, y, z: slate if x > w - 7 or z < h - 4 else grey)
    for x in range(5, w - 5, 4):  # the condenser
        g.box(x, x + 1, d - 2, d - 2, 8, h - 14, slate)
    g.box(8, w - 9, d - 2, d - 1, 4, 14, black)
    return g.done()


def build_kitchen_counter():
    """Along the east wall, its doors to the west: two basins and the tap, the green hob, a free end."""
    w, d, top = 48, 176, 42
    white, cool, grey, slate, black = (246, 246, 246), (222, 222, 222), (156, 156, 156), (90, 90, 90), (41, 41, 41)
    green, bright, moss = (32, 164, 65), (0, 222, 0), (0, 123, 0)
    g = RgbGrid(w, d, 60)
    g.box(6, w - 1, 1, d - 2, 0, 4, slate)
    g.box(3, w - 1, 0, d - 1, 4, top - 4, cool)
    for k, (y0, y1) in enumerate(((2, 27), (30, 47), (100, 134), (138, 173))):  # doors with a groove and a bar
        g.box(2, 2, y0, y1, 7, top - 7, white)
        g.box(2, 2, y0 + 3, y1 - 3, 10, top - 10, cool)
        handle = y1 - 5 if k % 2 else y0 + 3
        g.box(0, 1, handle, handle + 1, 20, 30, grey)
    rounded(g, 0, w - 1, 0, d - 1, top - 4, top, 1, lambda x, y, z: grey if z < top - 2 else white)
    # The stove is let in: its oven, its knobs, four rings on the green plate, the splash behind.
    y0, y1 = 50, 97
    g.box(1, w - 1, y0, y1, 5, top + 1, lambda x, y, z: moss if y in (y0, y1) or x == 1 else green)
    g.box(0, 1, y0 + 5, y1 - 5, 9, 27, moss)
    g.box(0, 0, y0 + 9, y1 - 9, 13, 23, black)
    g.box(0, 0, y0 + 6, y1 - 6, 30, 31, grey)
    for y in range(y0 + 8, y1 - 5, 10):
        g.box(0, 0, y, y + 2, 35, 37, cool)
    g.box(w - 5, w - 1, y0, y1, top + 1, top + 13, lambda x, y, z: bright if x == w - 5 or z == top + 13 else green)
    for cx in (14, 32):
        for cy in (y0 + 13, y1 - 13):
            for y in range(-9, 10):
                for x in range(-9, 10):
                    r = math.hypot(x, y)
                    if r < 8.6:
                        g.set(cx + x, cy + y, top + 2, cool if 5.5 < r < 7.8 else (107, 123, 74) if r >= 7.8 or 4 < r <= 5.5 else green)
                    if 5.5 < r < 7.8 and (abs(x) < 1 or abs(y) < 1):
                        g.set(cx + x, cy + y, top + 3, grey)
    # Two basins in one steel sheet: water in the northern one, the drain in the other.
    g.box(4, 37, 104, 170, top, top + 1, grey)
    for y0, y1, wet in ((139, 167, True), (107, 135, False)):
        g.erase(8, 33, y0, y1, top - 14, top + 1)
        g.box(7, 34, y0 - 1, y1 + 1, top - 14, top, lambda x, y, z, a=y0, b=y1: cool if x in (7, 34) or y in (a - 1, b + 1) or z == top - 14 else None)
        if wet:
            g.box(8, 33, y0, y1, top - 5, top - 5, lambda x, y, z: (164, 255, 255) if y > 163 or h2(x // 3, y // 2, 1) > .86 else (0, 205, 205) if h2(x // 4, y // 3, 2) > .5 else (0, 156, 156))
        else:
            g.box(9, 32, y0 + 1, y1 - 1, top - 14, top - 14, slate)
            cylinder(g, 20.5, y0 + 14, 4.4, top - 13, top - 13, grey)
            cylinder(g, 20.5, y0 + 14, 2.4, top - 13, top - 13, black)
    for y in (126, 146):  # the tap: two wheels, a neck over the water
        cylinder(g, 42, y, 3, top + 1, top + 4, slate)
        g.box(38, 46, y, y + 1, top + 5, top + 6, grey)
        g.box(41, 42, y - 4, y + 5, top + 5, top + 6, grey)
    g.box(41, 43, 126, 146, top + 2, top + 3, grey)
    cylinder(g, 42, 137, 2, top + 1, top + 12, grey)
    g.box(20, 42, 136, 138, top + 11, top + 13, lambda x, y, z: cool if z == top + 13 else grey)
    g.box(20, 22, 136, 138, top + 7, top + 11, slate)
    return g.done()


# ---------------------------------------------------------------------------
# 10. The big television (capsule_tv_console.vox), 48 x 18 x 56 px at 2 voxels a px. Its screen is
#     an opening: the map's own moving picture hangs in it (`screen=` in the pack).
# ---------------------------------------------------------------------------
def build_tv_console():
    wide, deep, high = 96, 36, 112
    body, lit, dark, top = (132, 107, 82), (165, 132, 107), (99, 74, 66), (99, 74, 66)
    base, line, grey, button = (41, 41, 41), (8, 8, 8), (90, 90, 90), (24, 24, 24)
    g = RgbGrid(wide, deep, high)

    def cabinet(x, y, z):
        # Corners rounded by two voxels, as the drawn ones.
        edge = min(x, wide - 1 - x)
        if (y == 0 and edge < 2) or (y == 1 and edge < 1):
            return None
        if z < 18:
            return None if z < 3 and edge < 4 - z else base
        if z < 20:
            return line
        if z >= 94:
            return lit if y < 2 else top
        return lit if edge < 1 and y < 4 else body

    g.box(0, wide - 1, 0, deep - 1, 0, 95, cabinet)
    # The hood over the back of the tube, with vents.
    for x in range(6, 90):
        rise = int(16 * (1 - ((x - 47.5) / 43) ** 2) ** 0.7)
        for y in range(14, deep):
            up = min(rise, int(1.6 * (y - 13)))
            g.box(x, x, y, y, 96, 95 + up, line if y % 6 == 0 and 14 < abs(x - 47.5) < 26 else top)
    # The opening with its sunk frame.
    g.box(4, 91, 0, 0, 30, 81, dark)
    g.box(4, 91, 0, 0, 30, 30, lit)
    g.erase(6, 89, 0, 2, 32, 79)
    g.box(6, 89, 3, 3, 32, 79, line)
    # Loudspeaker slits beside the panel, the panel with its buttons, and the tray.
    for x in [*range(8, 34, 3), *range(64, 90, 3)]:
        g.box(x, x, 0, 0, 22, 27, dark)
    g.box(37, 58, 0, 0, 19, 29, lit)
    g.box(39, 56, 0, 0, 21, 28, grey)
    for x in (41, 44, 47, 50, 53):
        g.box(x, x + 1, 0, 0, 24, 25, button)
    g.set(55, 0, 27, (230, 40, 30))
    g.box(38, 57, 0, 1, 10, 17, body)
    g.box(40, 55, 0, 0, 11, 12, dark)
    g.box(38, 57, 0, 0, 17, 17, lit)
    return g.done()


# ---------------------------------------------------------------------------
# 11. White architectural balcony railings (EW, NS, NE corner)
#     16 x 6 x 16 px (2 tiles wide, 16 px tall)
# ---------------------------------------------------------------------------
def _rail_palette():
    return [
        (134, 146, 164),  # 1: cool shadow grey-blue
        (178, 188, 202),  # 2: mid cool grey
        (218, 224, 232),  # 3: off-white railing body
        (246, 248, 252),  # 4: bright crisp white top rail
    ]


def build_balcony_rail_ew():
    sx, sy, sz = 16, 6, 16
    data = bytearray(sx * sy * sz)
    pal = _rail_palette()
    # Bottom curb (z 0..1) and sleek top handrail (z 13..15).
    fill_box(data, sx, sy, sz, 0, sx - 1, 1, 4, 0, 1, 2)
    fill_box(data, sx, sy, sz, 0, sx - 1, 1, 4, 13, 14, 3)
    fill_box(data, sx, sy, sz, 0, sx - 1, 0, 5, 14, 15, 4)
    fill_box(data, sx, sy, sz, 0, sx - 1, 0, 0, 14, 14, 2)
    # 4 crisp vertical white balusters per 16px segment (every 4px, matching 2D!).
    for bx in (1, 5, 9, 13):
        fill_box(data, sx, sy, sz, bx, bx + 1, 2, 3, 2, 13, 3)
        fill_box(data, sx, sy, sz, bx, bx, 2, 2, 2, 13, 4)
        fill_box(data, sx, sy, sz, bx + 1, bx + 1, 3, 3, 2, 13, 1)
    return sx, sy, sz, data, pal


def build_balcony_rail_ns():
    sx, sy, sz = 6, 16, 16
    data = bytearray(sx * sy * sz)
    pal = _rail_palette()
    fill_box(data, sx, sy, sz, 1, 4, 0, sy - 1, 0, 1, 2)
    fill_box(data, sx, sy, sz, 1, 4, 0, sy - 1, 13, 14, 3)
    fill_box(data, sx, sy, sz, 0, 5, 0, sy - 1, 14, 15, 4)
    for by in (1, 5, 9, 13):
        fill_box(data, sx, sy, sz, 2, 3, by, by + 1, 2, 13, 3)
        fill_box(data, sx, sy, sz, 2, 2, by, by, 2, 13, 4)
        fill_box(data, sx, sy, sz, 3, 3, by + 1, by + 1, 2, 13, 1)
    return sx, sy, sz, data, pal


def build_balcony_rail_corner():
    sx, sy, sz = 8, 8, 16
    data = bytearray(sx * sy * sz)
    pal = _rail_palette()
    # Corner post (x 2..7, y 2..7, z 0..15) joining west (-x) and south (-y) rails.
    fill_box(data, sx, sy, sz, 0, 6, 2, 5, 0, 1, 2)
    fill_box(data, sx, sy, sz, 2, 5, 0, 6, 0, 1, 2)
    fill_box(data, sx, sy, sz, 2, 5, 2, 5, 2, 13, 3)
    fill_box(data, sx, sy, sz, 2, 3, 2, 3, 2, 13, 4)
    fill_box(data, sx, sy, sz, 0, 6, 1, 6, 14, 15, 4)
    fill_box(data, sx, sy, sz, 1, 6, 0, 6, 14, 15, 4)
    return sx, sy, sz, data, pal


def main():
    out_dir = os.path.join("assets", "models", "interiors")
    models = [
        ("capsule_sofa.vox", build_sofa),
        ("capsule_dining_table.vox", build_dining_table),
        ("capsule_lamp_table.vox", build_lamp_table),
        ("capsule_wardrobe.vox", build_wardrobe),
        ("capsule_hall_table.vox", build_hall_table),
        ("capsule_fridge.vox", build_fridge),
        ("capsule_kitchen_counter.vox", build_kitchen_counter),
        ("capsule_coffee_table_sm.vox", lambda: build_coffee_table(24, 24)),
        ("capsule_coffee_table_lg.vox", lambda: build_coffee_table(32, 24)),
        ("capsule_tv_console.vox", build_tv_console),
        ("capsule_balcony_rail_ew.vox", build_balcony_rail_ew),
        ("capsule_balcony_rail_ns.vox", build_balcony_rail_ns),
        ("capsule_balcony_rail_corner.vox", build_balcony_rail_corner),
    ]
    for fname, fn in models:
        sx, sy, sz, data, pal = fn()
        path = os.path.join(out_dir, fname)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
