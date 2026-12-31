#!/usr/bin/env python3
"""Furniture of the wood-panelled lounge (assets/models/interiors/lounge_*.vox), 2 voxels to an art pixel.

x = east, y = north (0 is the front), z = up. RgbGrid shades by the art's light.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "assets", "models", "interiors",
)


WHITE, PEARL, SILVER, STEEL = (255, 255, 255), (222, 222, 222), (189, 189, 189), (156, 156, 156)
GREY, SLATE, COAL, BLACK = (123, 123, 123), (90, 90, 90), (41, 41, 41), (12, 12, 14)
IVORY, TAN, UMBER = (246, 238, 230), (205, 172, 148), (98, 74, 65)
GLASS = (185, 228, 255, 90)
PLEATS = [(67, 67, 200), (94, 94, 235), (119, 119, 251), (143, 143, 255), (164, 164, 255)]


def streak(base, along, across):
    if h3((along + 7 * across) // 25, across, 0, 3) < .3:
        return tuple(round(v * .94) for v in base)
    return base


def metal(cx):
    def polish(x, y, z):
        offset = x - cx
        return WHITE if -2 < offset < 0 else PEARL if offset < 1 else SILVER if offset < 2 else GREY
    return polish


def tablecloth(g):
    """The folds open out from the rim. Their valleys pull the hem up."""
    for y in range(64):
        for x in range(96):
            u, v = (x - 47.5) / 46, (y - 31.5) / 29
            d = math.hypot(u, v)
            angle = math.atan2(v, u)
            phase = angle * 16 + .8 * math.sin(5 * angle)
            fold = math.cos(phase)
            hem = round(6 - 2 * fold + 2.8 * math.sin(7 * angle))
            if d < .98:
                g.box(x, x, y, y, 31, 33, UMBER)
            if d < 1:
                top = (138, 192, 242) if d < .94 else (135, 168, 251)
                g.box(x, x, y, y, 34, 35, streak(top, x, y))
            if .78 < d < 1.09:
                for z in range(hem, 35):
                    fall = (35 - z) / 32
                    radius = 1 + fall * (.054 * fold - .008)
                    if radius - .08 <= d <= radius:
                        shine = math.cos(phase + .95) + .25 * fold
                        i = round(2.8 + 1.3 * shine - .55 * fall - .3 * u)
                        if z == hem or d < radius - .048:
                            i -= 1
                        c = PLEATS[max(0, min(4, i))]
                        g.set(x, y, z, streak(c, z, x + y))


def settings(g):
    green = [(22, 62, 0), (44, 80, 0), (65, 102, 0), (121, 157, 12)]

    def bottle(x, y, z):
        if z >= 66:
            return TAN if x < 49 else (164, 131, 106)
        if 40 <= z <= 47 and y < 21:
            if z in (42, 43):
                return UMBER
            return IVORY if x < 49 else TAN
        return green[3 if x == 47 and y < 22 else 2 if x < 49 else 0 if x > 50 else 1]

    cylinder(g, 49.5, 21.5, lambda z: 5 if z < 51 else max(2, 55 - z), 36, 69, bottle)
    cylinder(g, 49.5, 21.5, 2.8, 63, 65, green[1])
    # Stemware with a shallow drink and a bright rim.
    cylinder(g, 30.5, 15.5, 3.5, 36, 36, PEARL)
    cylinder(g, 30.5, 15.5, 1.1, 37, 43, WHITE)
    for z in range(44, 54):
        r = min(4.4, 2 + (z - 44) * .8)
        cylinder(g, 30.5, 15.5, r, z, z, WHITE if z == 53 else GLASS)
        cylinder(g, 30.5, 15.5, r - 1, z, z, (0, 213, 230) if z < 49 else None)
    rounded(g, 6, 21, 25, 37, 36, 40, 2, lambda x, y, z: WHITE if z == 40 else PEARL)
    g.erase(8, 19, 27, 35, 38, 40)
    g.box(8, 19, 27, 35, 37, 37, STEEL)
    for x, y in ((9, 30), (15, 32)):
        g.box(x, x + 3, y, y + 1, 38, 39, IVORY)
        g.box(x, x, y, y + 1, 38, 39, GREY)


def build_dining_table():
    g = RgbGrid(96, 64, 70)
    for x in (20, 75):
        for y in (13, 50):
            cylinder(g, x, y, lambda z: 4.1 if z < 4 or z > 25 else 2.6, 0, 30, metal(x))
    tablecloth(g)
    settings(g)
    return g


GILT, GOLD, BRASS = (255, 246, 91), (237, 193, 65), (207, 142, 52)
WINE, RUBY, RED, CORAL, BLUSH = (128, 0, 0), (198, 0, 4), (255, 0, 0), (255, 81, 87), (255, 147, 147)


def tube(g, points, radius, paint):
    for a, b in zip(points, points[1:]):
        steps = math.ceil(math.dist(a, b) * 2)
        for i in range(steps + 1):
            p = [v + (w - v) * i / steps for v, w in zip(a, b)]
            ball(g, *p, radius, paint)


def gilt(x, y, z):
    return BRASS if z < 4 else GILT if x in (3, 34) else GOLD if x in (2, 4, 33, 35) else BRASS


def medallion(g):
    for z in range(29, 64):
        for x in range(2, 38):
            u, v = (x - 19.5) / 17, (z - 46) / 17.5
            r = math.hypot(u, v)
            if r > 1:
                continue
            mid = 34 + round(2 * v - u * u)
            if r > .72:
                width = 3 if .79 < r < .95 else 2
                c = GILT if v - u > .6 else GOLD if v > -.45 else BRASS
                g.box(x, x, mid - width, mid + width, z, z, c if width == 3 else BRASS)
            else:
                shine = math.hypot(u + .21, v - .23)
                c = BLUSH if shine < .14 else CORAL if shine < .28 else RED if r < .6 else RUBY
                bulge = round(6 * math.sqrt(1 - (r / .76) ** 2))
                g.box(x, x, mid - bulge, mid + bulge // 2, z, z, streak(c, z, x))
    for x in (9, 19.5, 30):
        ball(g, x, 34, 61 - abs(x - 19.5) * .35, 2.5, GOLD)


def build_chair():
    g = RgbGrid(40, 40, 64)
    for x, s in ((4, -1), (35, 1)):
        for y, t in ((4, -1), (33, 1)):
            tube(g, [(x, y, 1), (x - s, y - t, 6), (x + s, y, 19), (x, y, 23)], 1.8, gilt)
            ball(g, x, y, 2, 2.5, GOLD)
            cylinder(g, x, y, 2.6, 19, 20, BRASS)
        tube(g, [(x, 32, 21), (x, 32, 34), (x - s * 3, 32, 39)], 2, gilt)
        tube(g, [(x, 5, 22), (x, 6, 29), (x, 4, 33), (x, 8, 35),
                 (x, 19, 34), (x, 26, 35), (x, 32, 40)], 1.65, gilt)
        ball(g, x, 4, 33, 2.65, GILT)
        ball(g, x, 2, 33, 1.5, BRASS)
    rounded(g, 2, 37, 2, 35, 21, 25, 2, lambda x, y, z: GILT if z == 24 else GOLD if z > 21 else BRASS)
    for x in (12, 19.5, 27):
        ball(g, x, 3, 21, 2.5 if x != 19.5 else 3.3, GOLD)

    def velvet(x, y, z):
        if z <= 26:
            return CORAL if z == 26 else RUBY
        shine = math.hypot((x - 16) / 10, (y - 12) / 10)
        c = BLUSH if shine < .42 else CORAL if shine < .93 else RED if z >= 28 else RUBY
        return streak(c, x, y)

    rounded(g, 4, 35, 2, 32, 24, 30, 4, velvet)
    rounded(g, 7, 32, 5, 29, 26, 31, 3, velvet)
    medallion(g)
    return g


def shell_color(u, v, w):
    light = .81 * w - .43 * u - .32 * v
    if (u + .52) ** 2 + (w - .65) ** 2 < .04:
        return WHITE
    if light > .27:
        return WHITE if light > .71 else (237, 237, 240)
    return PEARL if light > -.2 else SILVER if light > -.6 else STEEL


def build_egg_chair():
    g = RgbGrid(48, 48, 64)
    for z, r in enumerate((13, 14, 13, 11, 8, 6, 4, 4, 4, 5, 6, 8, 9)):
        cylinder(g, 23.5, 23.5, r, z, z, PEARL if z in (2, 3) else metal(23.5) if z != 8 else GREY)
    for z in range(10, 64):
        w = (z - 36.5) / 27
        for y in range(48):
            v = (y - 22.5) / 25
            cut = -v + .4 * w
            if cut > .43:
                continue
            for x in range(48):
                u = (x - 23.5) / 23.8
                radius = math.hypot(u, v, w)
                if radius > 1:
                    continue
                if radius >= .89:
                    c = shell_color(u, v, w)
                elif radius > .80 or cut > .27:
                    if radius < .80:
                        continue
                    c = GREY if w > 0 else STEEL if w > -.45 else PEARL
                else:
                    # Each roll bulges into the bowl and curls down at the ends.
                    t = (z + 4 * u * u) % 7
                    if radius < .72 - .085 * math.sin(math.pi * t / 7):
                        continue
                    c = WINE if t < 1.5 or w > .44 else RUBY if t > 4 or w > .13 else RED
                    if 2 <= t < 3 and abs(u - .15) < .22 and w < .22:
                        c = CORAL
                    c = streak(c, x, z)
                if cut > .32 and radius > .83:
                    c = WHITE if radius > .87 else PEARL
                g.set(x, y, z, c)
    rounded(g, 11, 36, 10, 32, 18, 22, 2, WINE)
    for y in (14, 21, 28):
        rounded(g, 11, 36, y - 3, y + 3, 19, 24, 3,
                lambda x, v, z: streak(RED if z == 24 and x < 24 else RUBY if z > 22 else WINE, x, v))
    return g


DARK, WALNUT, OAK, RUST = (98, 57, 32), (139, 82, 41), (189, 106, 41), (172, 98, 65)
AMBER, FLAME, CORE = (255, 164, 47), (255, 230, 41), (255, 255, 189)


def lantern(g, x, y, z):
    def iron(a, b, h):
        return STEEL if a < x - 2 else GREY if a < x else UMBER

    for dz, radius in enumerate((5, 6, 6, 5, 5.3)):
        cylinder(g, x, y, radius, z + dz, z + dz, iron)
    cylinder(g, x, y, 2, z + 5, z + 6, COAL)
    for dz in range(5, 15):
        r = 5.25 if dz < 10 else 4.5 if dz < 13 else 3.6
        cylinder(g, x, y, r, z + dz, z + dz, (255, 242, 190, 65))
        cylinder(g, x, y, r - 1, z + dz, z + dz, None)
    for dz, radius in enumerate((2.7, 3.5, 3.5, 3.4, 3, 2.4, 1.75, 1.2)):
        cylinder(g, x + (dz > 5), y, radius, z + 6 + dz, z + 6 + dz, AMBER if dz < 2 else FLAME)
    ball(g, x - 1, y - 2, z + 9, 1.8, CORE)
    for s in (-1, 1):
        tube(g, [(x + 5*s, y, z + 2), (x + 7*s, y, z + 6), (x + 7*s, y, z + 10),
                 (x + 4*s, y, z + 15)], 1.2, iron)
    for dz, radius in enumerate((4, 5, 3, 2)):
        cylinder(g, x, y, radius, z + 15 + dz, z + 15 + dz, iron)
    tube(g, [(x - 5, y, z + 16), (x - 5, y, z + 21), (x, y, z + 23),
             (x + 5, y, z + 21), (x + 5, y, z + 16)], 1, iron)


def build_coffee_table():
    g = RgbGrid(96, 64, 42, glow=(AMBER, FLAME, CORE))
    for cx in (22, 73):
        for cy in (9, 54):
            def leg(x, y, z):
                if z in (0, 3, 11):
                    return DARK
                return OAK if x == cx - 1 else WALNUT if x < cx + 1 else DARK
            cylinder(g, cx, cy, lambda z: 4.25 if z < 3 or z > 9 else 3.7, 0, 13, leg)
    for y in range(64):
        for x in range(96):
            r = math.hypot((x - 47.5) / 48, (y - 31.5) / 32)
            if r <= 1:
                if .79 < r < .93:
                    g.box(x, x, y, y, 10, 13, streak(DARK, x, y))
                g.box(x, x, y, y, 13, 15, DARK)
                g.set(x, y, 16, OAK)
                if r < .98:
                    g.set(x, y, 17, streak(WALNUT, x, y))
    lantern(g, 47.5, 24.5, 18)
    return g


APRICOT, TANGERINE, COPPER = (255, 172, 90), (255, 139, 24), (191, 101, 39)
ASH, HONEY, BEECH = (221, 161, 125), (255, 205, 148), (205, 131, 82)
BLUE, ICE, SNOW = (123, 164, 230), (172, 213, 230), (216, 240, 255)


def headboard(g):
    for x in range(5, 75):
        arch = round(43 - 4 * ((x - 39.5) / 34) ** 2)
        g.box(x, x, 74, 78, 9, arch, lambda a, y, z: streak(ASH, a, z))
        g.box(x, x, 73, 79, arch - 5, arch - 4, WALNUT)
        g.box(x, x, 72, 79, arch - 3, arch, BEECH)
        g.box(x, x, 72, 79, arch, arch + 1, HONEY)
        if 11 <= x <= 68:
            g.box(x, x, 73, 73, arch - 7, arch - 7, RUST)
    for x in (4, 75):
        rounded(g, x - 3, x + 3, 72, 79, 0, 42, 2,
                lambda a, y, z: streak(ASH if a < x else BEECH, z, a))
        cylinder(g, x, 75, 4, 40, 42, RUST)
        ball(g, x, 75, 44, 3.8, lambda a, y, z: HONEY if z > 45 else ASH if a < x else BEECH)


def leopard(u, v, lit):
    """Irregular broken rosettes on the unfolded cover."""
    along, across = u, v
    u += 1.4 * math.sin(v * .43)
    v += 1.2 * math.cos(u * .4)
    for row in range(math.floor(v / 16) - 1, math.floor(v / 16) + 2):
        a = u + (row % 2) * 9
        for col in range(math.floor(a / 19) - 1, math.floor(a / 19) + 2):
            dx = a - col * 19 - 6 - h3(col, row, 0, 5) * 7
            dy = v - row * 16 - 4 - h3(col, row, 1, 5) * 7
            if abs(dx) > 10 or abs(dy) > 9:
                continue
            r = math.hypot(dx, dy * 1.21) + math.sin(dx + dy) * .55
            size = 5 + h3(col, row, 2, 5) * 3
            if r < size:
                if r > size * .45 and math.cos(math.atan2(dy, dx) + col * 4 + row) < .82:
                    return (64, 57, 48) if dy > 2 and lit else COAL
                return COPPER if lit else WALNUT
    return streak(APRICOT if lit > 1 else TANGERINE if lit else COPPER, along, across)


def quilt(g):
    for x in range(80):
        edge = min(x, 79 - x)
        for y in range(46):
            fold = math.sin(x * .35 + y * .08) + .6 * math.cos(y * .39 - x * .085)
            top = round(23 + fold - max(0, 5 - min(edge, y)) * .96)
            hem = round(4 + fold)
            if min(edge, y) < 2 and fold < -.65:
                continue
            bottom = hem if min(edge, y) < 5 else 18
            for z in range(bottom, top + 1):
                drop = top - z
                u = x + (drop if x > 40 else -drop) if edge < 5 else x
                v = y - drop if y < 5 else y
                light = 0 if drop > 3 or edge < 2 else 2 if fold > .88 else 1
                g.set(x, y, z, DARK if z == hem else leopard(u, v, light))
        # The white sheet doubles back across the print and sags over each side.
        z = round(27 - max(0, 9 - edge) * .7 + .7 * math.sin(x * .32))
        y = 42 - max(0, 8 - edge) // 2
        g.box(x, x, y, 50, 15, z - 3, BLUE)
        g.box(x, x, y, 50, z - 2, z - 1, ICE)
        g.box(x, x, y + 1, 49, z, z, streak(WHITE if edge > 5 else SNOW, x, y))
        g.box(x, x, y + 1, y + 1, z, z, SNOW)
        g.box(x, x, 49, 50, z, z, ICE if edge < 17 else SNOW)


def pillow(g):
    for x in range(17, 63):
        for y in range(49, 72):
            u, v = (x - 39.5) / 23, (y - 60) / 11.5
            full = 1 - u**4 - v**4
            if full < 0:
                continue
            top = round(25 + 12 * full**.45 - 2 * math.cos(8 * v) * u**4)
            for z in range(20, top + 1):
                c = WHITE if z >= 28 else ICE if z > 24 else BLUE
                if abs(u) < .72:
                    c = leopard(x + 14, y - (top - z), 2 if z >= 33 else 1 if z > 25 else 0)
                g.set(x, y, z, c)


def build_bed():
    g = RgbGrid(80, 80, 48)
    headboard(g)
    for x in (6, 73):
        cylinder(g, x, 6, 3.6, 0, 7, DARK)
    rounded(g, 2, 77, 2, 73, 4, 10, 2, lambda x, y, z: streak(WALNUT, x, z))
    rounded(g, 3, 76, 3, 72, 10, 20, 4, lambda x, y, z: SNOW if z >= 18 else ICE if z != 12 else BLUE)
    quilt(g)
    pillow(g)
    return g


MAHOGANY, RECESS, SHADE = (123, 57, 0), (40, 35, 33), (73, 47, 33)
MOSS, OLIVE, LIME = (44, 71, 0), (74, 105, 0), (137, 155, 22)


def pot(g):
    for h, r in enumerate((5, 6, 6, 7, 7, 7, 6, 5, 4, 4, 5, 4, 2)):
        cylinder(g, 21, 8, r, 33 + h, 33 + h,
                 lambda x, y, z: SLATE if h in (0, 9) else STEEL if 17 <= x <= 20 else GREY if x < 23 else SLATE)
    ball(g, 21, 8, 47, 1.65, SILVER)
    tube(g, [(16, 8, 37), (13, 8, 39), (11, 8, 42), (10, 8, 42)], 1.65, STEEL)
    cylinder(g, 10, 8, 2, 43, 43, STEEL)
    g.set(10, 8, 43, SLATE)
    tube(g, [(25, 8, 42), (30, 8, 44), (33, 8, 42), (33, 8, 37), (27, 8, 35)], 1.15, SLATE)


def ornaments(g):
    pot(g)
    cylinder(g, 41, 8, lambda z: 5.9 if 34 <= z < 44 else 4.5, 33, 46,
             lambda x, y, z: LIME if x == 39 and z >= 39 else OLIVE if x <= 42 else MOSS)
    cylinder(g, 41, 8, 5, 47, 48, MOSS)
    cylinder(g, 41, 8, 4, 49, 49, OLIVE)
    rounded(g, 16, 31, 2, 15, 6, 19, 2, lambda x, y, z: RUBY if z < 10 else TAN)
    g.box(19, 28, 1, 1, 7, 10, RUBY)
    g.box(22, 25, 1, 1, 11, 12, RUBY)
    rounded(g, 15, 32, 1, 16, 19, 22, 2, lambda x, y, z: UMBER if z == 19 else (131, 106, 82))
    for x in (19, 25):
        g.box(x, x + 1, 1, 15, 21, 22, UMBER)
    cylinder(g, 43, 14, 5, 6, 13, UMBER)
    cylinder(g, 43, 14, 5.4, 14, 15, (131, 106, 82))
    cylinder(g, 43, 14, 4.5, 16, 16, TAN)
    cylinder(g, 37.5, 4.5, lambda z: 3.8 if z < 15 else 2.4, 6, 17,
             lambda x, y, z: (181, 181, 20) if x < 37 else LIME if x < 39 else MOSS)
    cylinder(g, 37.5, 4.5, 2.8, 18, 20, RUST)
    cylinder(g, 37.5, 4.5, 2, 21, 21, BEECH)


def build_cabinet():
    g = RgbGrid(64, 32, 64)
    g.box(2, 61, 28, 30, 2, 60, lambda x, y, z: streak(DARK, z, x))
    g.box(5, 58, 28, 28, 4, 58, RECESS)
    for x in (3, 32):
        rounded(g, x, x + 28, 30, 31, 4, 57, 1, lambda a, y, z: streak(WALNUT, z, a))
    for x in (0, 59):
        g.box(x + 1, x + 3, 1, 30, 0, 59, lambda a, y, z: streak(WALNUT, z, y))
        for y in (0, 27):
            rounded(g, x, x + 4, y, y + 4, 0, 59, 1, lambda a, b, z: streak(MAHOGANY, z, a))
        for z in (4, 29, 55):
            g.box(x, x + 4, 4, 27, z, z + 2, DARK)
    for z in (2, 29):
        g.box(3, 60, 1, 28, z, z + 3, lambda x, y, h: streak(RECESS if y > 11 else SHADE, x, y))
        g.box(1, 62, 0, 1, z, z + 3, lambda x, y, h: streak(MAHOGANY if h != z + 3 else RUST, x, h))
    g.box(3, 60, 2, 29, 0, 1, DARK)
    rounded(g, 0, 63, 0, 31, 58, 63, 2, lambda x, y, z: streak(RUST if z > 60 else MAHOGANY, x, z))
    g.box(2, 61, 2, 29, 63, 63, lambda x, y, z: streak((132, 76, 38), x, y))
    ornaments(g)
    return g


GRAPHITE, RUBBER, INK = (34, 34, 36), (20, 20, 22), (4, 4, 6)


def driver(g, center, size):
    """Raised surround, conical diaphragm and convex dust cap."""
    for z in range(center - 12, center + 12):
        for x in range(3, 29):
            dx, dz = x - 15.5, z - center + .5
            r = math.hypot(dx, dz) / size
            if r > 1:
                continue
            lit = dz - dx
            if r > .91:
                front, c = 2, SLATE if lit > 7 else BLACK
            elif r > .71:
                front = 0 if .76 < r < .88 else 1
                c = GRAPHITE if lit > 7 else INK
            elif r > .3:
                front = 3 + round((.71 - r) * 11)
                c = INK if lit > -3 else RUBBER
            else:
                front = 6 - round(4 * math.sqrt(1 - (r / .3) ** 2))
                c = SLATE if lit > 2 else (54, 54, 54) if lit > -2 else COAL
            g.erase(x, x, 0, front - 1, z, z)
            g.box(x, x, front, 8, z, z, c)
    for x in (7, 24):
        for z in (center - 9, center + 8):
            ball(g, x, 2, z, 1, BLACK)
            g.set(x, 1, z, SLATE)


def build_speaker():
    g = RgbGrid(32, 28, 68)
    rounded(g, 2, 29, 4, 25, 0, 3, 1, BLACK)
    rounded(g, 0, 31, 3, 27, 2, 66, 2, GRAPHITE)
    rounded(g, 0, 31, 2, 5, 2, 66, 2, lambda x, y, z: SLATE if x == 1 else BLACK if x > 29 else COAL)
    rounded(g, 0, 31, 2, 27, 65, 67, 1.5, lambda x, y, z: GREY if min(x, y - 2) < 2 else SLATE)
    for z in (51, 26):
        driver(g, z, 10.5)
    for z in range(3, 15):
        for x in range(10, 22):
            r = math.hypot(x - 15.5, z - 9)
            if r < 3.6:
                g.erase(x, x, 1, 10, z, z)
                g.set(x, 11, z, INK)
            elif r < 4.7:
                g.box(x, x, 1, 11, z, z, INK)
    # Recessed terminal plate on the back.
    g.erase(6, 25, 26, 27, 6, 19)
    rounded(g, 7, 24, 25, 26, 7, 18, 1, BLACK)
    for x in (11, 20):
        ball(g, x, 25, 12, 2.5, GREY)
        g.set(x, 27, 12, INK)
    return g


INDIGO, WAX, LILAC = (68, 61, 190), (115, 115, 255), (148, 148, 255)


def lava_lamp(g):
    cx, cy = 22.5, 17.5
    for z, r in enumerate((6, 6, 5, 4, 4, 4, 5, 6), 27):
        cylinder(g, cx, cy, r, z, z, metal(cx))
    # The middle tile is absent in the map dump. Keep the existing blue wax.
    for z in range(35, 54):
        r = 6.5 - (z - 35) * .15
        cylinder(g, cx, cy, r, z, z, (196, 209, 255, 63))
        cylinder(g, cx, cy, r - 1, z, z, None)
    cylinder(g, cx, cy, 5.3, 35, 36, INDIGO)
    ball(g, 21, 17, 37, 3.2, WAX)
    ball(g, 23, 18, 40, 2.45, LILAC)
    ball(g, 22, 18, 46, 2.8, lambda x, y, z: LILAC if z > 46 else WAX if x < 24 else INDIGO)
    ball(g, 23, 17, 52, 1.8, WAX)
    cylinder(g, cx, cy, lambda z: 4.25 - .21 * (z - 54), 54, 61, metal(cx))
    cylinder(g, cx, cy, 4.25, 55, 55, GREY)
    tube(g, [(27, 19, 28), (32, 19, 28), (38, 17, 28), (42, 17, 28),
             (46, 20, 28), (46, 21, 23), (46, 20, 15), (45, 22, 1)], .83, COAL)


def build_side_table():
    g = RgbGrid(48, 32, 62)
    for x in (4, 40):
        for y in (3, 24):
            rounded(g, x, x + 3, y, y + 4, 0, 23, 1,
                    lambda a, b, z: DARK if z < 2 else streak(WALNUT if a != x else RUST, z, a))
            g.box(x, x + 3, y, y + 4, 13, 14, DARK)
        g.box(x, x + 3, 7, 24, 16, 23, lambda a, y, z: streak(DARK, y, z))
        g.box(x - 1, x + 4, 9, 22, 17, 21, lambda a, y, z: streak(WALNUT, y, z))
    g.box(7, 40, 5, 27, 15, 23, lambda x, y, z: streak(DARK if y < 25 else WALNUT, x, z))
    g.box(7, 40, 4, 5, 15, 23, (61, 34, 20))
    rounded(g, 8, 39, 3, 5, 16, 22, 1, lambda x, y, z: streak(WALNUT if z < 22 else RUST, x, z))
    for x in (18, 29):
        ball(g, x, 3, 20, 1.75, BRASS)
    tube(g, [(18, 2, 20), (19, 1, 16), (28, 1, 16), (29, 2, 20)], 1.15,
         lambda x, y, z: GOLD if x < 25 else BRASS)
    rounded(g, 0, 45, 0, 31, 23, 26, 2,
            lambda x, y, z: streak(WALNUT, x, y) if z == 26 else OAK if z == 25 else DARK)
    lava_lamp(g)
    return g


BULB, LEMON = (255, 255, 128), (255, 225, 75)


def spotlight(g, side, height):
    """Swivelling cone on a knuckle, with a rolled lip around a rounded bulb."""
    cx, cy = 15.5 + 4 * side, 15.5
    cylinder(g, 15.5, cy, 2.8, height - 2, height + 2, GREY)
    ball(g, cx, cy, height, 3.2, STEEL)
    ball(g, cx, cy - 2, height, 1.65, SLATE)
    axis = (.51 * side, -.56, -.65)
    for z in range(height - 15, height + 4):
        for y in range(4, 21):
            for x in range(32):
                dx, dy, dz = x - cx, y - cy, z - height
                t = dx * axis[0] + dy * axis[1] + dz * axis[2]
                if not 1 <= t < 13:
                    continue
                a, b, c = dx - t * axis[0], dy - t * axis[1], dz - t * axis[2]
                r = math.hypot(a, b, c)
                outer = 2.5 + .245 * t + (.55 if t > 11 else 0)
                if r > outer:
                    continue
                shine = .8 * c - .53 * a - .26 * b
                if t > 9 and r < outer - 1.3:
                    if t < 10:
                        paint = IVORY
                    else:
                        continue
                elif t > 11:
                    paint = PEARL if shine > 0 else STEEL
                elif t < 3:
                    paint = GREY
                else:
                    paint = SILVER if shine > 3 else STEEL if shine > 0 else GREY if shine > -3 else SLATE
                g.set(x, y, z, paint)
    ball(g, cx + 13.1 * axis[0], cy + 13.1 * axis[1], height + 13.1 * axis[2], 3.7,
         lambda x, y, z: BULB if z <= height - 8 else LEMON)


def build_floor_lamp():
    g = RgbGrid(32, 32, 102, glow=(BULB, LEMON))
    for z, r in enumerate((14, 15.8, 15.8, 15, 13, 9, 6, 4, 4)):
        def brushed(x, y, h):
            angle = math.atan2(y - 15.5, x - 15.5)
            gleam = math.cos(2 * angle - .9)
            if h == 0:
                return GREY
            return PEARL if gleam > .72 and x < 16 else SILVER if gleam > -.53 else STEEL

        cylinder(g, 15.5, 15.5, r, z, z, brushed)
    cylinder(g, 15.5, 15.5, 3.6, 8, 10, metal(15.5))
    cylinder(g, 15.5, 15.5, 2.1, 11, 100,
             lambda x, y, z: (STEEL, PEARL, SILVER, GREY)[x - 14])
    cylinder(g, 15.5, 15.5, 2, 101, 101, WHITE)
    for z, side in ((83, -1), (67, 1), (51, -1)):
        spotlight(g, side, z)
    return g


MODELS = [
    ("lounge_dining_table.vox", build_dining_table),
    ("lounge_chair.vox", build_chair),
    ("lounge_egg_chair.vox", build_egg_chair),
    ("lounge_coffee_table.vox", build_coffee_table),
    ("lounge_bed.vox", build_bed),
    ("lounge_cabinet.vox", build_cabinet),
    ("lounge_speaker.vox", build_speaker),
    ("lounge_side_table.vox", build_side_table),
    ("lounge_floor_lamp.vox", build_floor_lamp),
]


def main():
    for name, fn in MODELS:
        sx, sy, sz, data, pal = fn().done()
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data, pal)
        print(f"wrote {name}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
