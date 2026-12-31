#!/usr/bin/env python3
"""Furniture of the cabin (assets/models/interiors/cabin_*.vox), 2 voxels to an art pixel.

x = east, y = north (0 is the front), z = up. RgbGrid shades by the art's light.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, h2, h3, write_vox  # noqa: E402

OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "assets", "models", "interiors",
)

DARK, BROWN, CHESTNUT, COPPER, MAPLE = (73, 37, 19), (100, 54, 28), (132, 66, 17), (186, 101, 43), (222, 141, 80)
FELT, IRON, STEEL, SILVER, EDGE, GLINT = (39, 38, 38), (78, 75, 74), (122, 122, 122), (160, 159, 159), (196, 196, 196), (243, 241, 238)


def streak(base, along, cross):
    return tuple(v*91//100 for v in base) if h2((along+cross*3)//19, cross, 8) < .3 else base


def display(g):
    rounded(g, 4, 91, 1, 22, 1, 21, 2, lambda x, y, z: streak(BROWN if z < 20 else CHESTNUT, x+y, z))
    for x in (4, 85):
        for y in (2, 15):
            rounded(g, x, x+6, y, y+6, 0, 3, 1, DARK)
    for x in (4, 90):
        g.erase(x, x+1, 5, 18, 5, 16)
        g.box(6 if x == 4 else 89, 6 if x == 4 else 89, 5, 18, 5, 16, CHESTNUT)
    g.erase(6, 89, 0, 3, 3, 16)
    g.box(6, 89, 4, 4, 3, 16, FELT)
    # Four swept points round a pierced boss.
    for u in range(-6, 7):
        for v in range(-6, 7):
            if 1.75 < math.hypot(u, v) < 3.2 or (2 <= u <= 6 and 0 <= v <= (6-u)*.55):
                for i in range(4):
                    g.box(23+u, 23+u, 1 if u < 3 else 2, 3, 9+v, 9+v, (EDGE, GLINT, SILVER, STEEL)[i])
                    u, v = -v, u
    for x in range(49, 61):
        z = 10-(x-49)//4
        g.box(x, x, 1, 3, z-1, z+1, CHESTNUT if x % 3 else BROWN)
    g.box(59, 60, 1, 3, 5, 11, COPPER)
    for x in range(61, 81):
        t = (x-61)/19
        z = round(6+7*t**2.5)
        g.box(x, x, 2, 3, z, z+1+int(.2 < t < .85), SILVER)
        g.set(x, 2, z, GLINT if x > 70 else EDGE)
    for y in (1, 19):
        rounded(g, 4, 91, y, y+3, 19, 26, 1, lambda x, v, z: streak(COPPER if z == 26 else CHESTNUT, x, z))
    g.box(7, 88, 5, 18, 21, 21, FELT)
    for x in (6, 85):
        rounded(g, x, x+4, 4, 17, 21, 26, 1, CHESTNUT)
        rounded(g, x, x+4, 6, 11, 24, 60, 1, lambda u, y, z: streak(COPPER if u == x else CHESTNUT, z, u))
        cylinder(g, x+2, 8, 3, 59, 61, COPPER)
    rounded(g, 7, 88, 6, 9, 50, 53, 1, lambda x, y, z: streak(COPPER if z == 53 else CHESTNUT, x, z))
    for x in (8, 87):
        ball(g, x, 6, 52, 1.4, BROWN)


def halberd(g):
    cylinder(g, 23, 12, 2.3, 22, 78, lambda x, y, z: SILVER if x < 23 else IRON)
    for z in range(61, 81):
        t = (z-61)/19
        left = round(16-1.6*math.sin(math.pi*t)+6*t**4)
        right = round(16+8*min(1, t*1.8))
        for x in range(left, right+1):
            thick = min(2, (x-left)//2)
            g.box(x, x, 12-thick, 12+thick, z, z, GLINT if x == left and z < 76 else EDGE if thick < 2 else SILVER)
    for x in range(24, 30):
        g.box(x, x, 11, 13, 74-(29-x)//2, 76, EDGE if x > 27 else STEEL)
    for z in (68, 77):
        cylinder(g, 23, 12, 2.8, z, z+1, STEEL)
    cylinder(g, 23, 12, lambda z: (85-z)*.42, 79, 83, GLINT)


def sword(g):
    for z in range(22, 65):
        for x in range(37, 43):
            if z < 21+abs(x-39.5):
                continue
            bevel = int(2.5-abs(x-39.5))
            g.box(x, x, 11-bevel//2, 12+bevel//2, z, z, GLINT if x <= 38 else EDGE if x == 39 else STEEL if x < 42 else SILVER)
    for x in range(32, 48):
        z = round(65-2*((x-39.5)/8)**2)
        g.box(x, x, 9, 14, z-1, z+1, STEEL)
        g.box(x, x, 9, 14, z+1, z+1, EDGE)
    cylinder(g, 39.5, 11.5, 2.1, 66, 78, lambda x, y, z: BROWN if (z+x//2)%3 else CHESTNUT)
    ball(g, 39.5, 11.5, 79, 3.1, CHESTNUT)
    cylinder(g, 39.5, 11.5, 2.9, 76, 77, BROWN)


def double_axe(g):
    cylinder(g, 64, 12, 2.5, 29, 68, lambda x, y, z: streak(CHESTNUT if x <= 64 else BROWN, z, x))
    cylinder(g, 64, 12, 3, 28, 42, lambda x, y, z: SILVER if x == 63 else STEEL if x <= 64 else IRON)
    rounded(g, 53, 75, 10, 14, 33, 38, 2, IRON)
    ball(g, 64, 10, 36, 2.5, STEEL)
    for z in range(22, 50):
        t = abs((z-35.5)/14)
        outer = round(16-7*t*t)
        inner = round(7+t)
        for side in (-1, 1):
            for d in range(inner, outer+1):
                x = 64 + side*d
                thick = min(2, (outer-d)//2)
                c = GLINT if d == outer and z > 37 else EDGE if thick == 0 else SILVER if thick == 1 else STEEL
                g.box(x, x, 12-thick, 12+thick, z, z, c)


def build_weapon_rack():
    g = RgbGrid(96, 24, 84)
    display(g)
    halberd(g)
    sword(g)
    double_axe(g)
    return g


def build_bench_chest():
    g = RgbGrid(96, 48, 24)
    walnut, oak, rim = (112, 60, 29), (140, 80, 40), (222, 164, 131)
    rounded(g, 3, 92, 9, 38, 0, 3, 1, lambda x, y, z: DARK if z == 0 else CHESTNUT)
    rounded(g, 2, 93, 10, 37, 3, 16, 1, walnut)
    for x in (2, 89):
        rounded(g, x, x+4, 9, 38, 2, 16, 1, lambda u, y, z: streak(BROWN, z, y+u))
        side = 1 if x == 2 else 92
        rounded(g, side, side+2, 13, 34, 5, 14, 1, lambda u, y, z: streak(oak, y, z))
    for y in (9, 36):
        rounded(g, 7, 88, y, y+2, 4, 15, 1, lambda x, v, z: streak(oak, x, z))
    # The lid overhangs a dark reveal. A bevel slopes into the sunken field.
    g.box(3, 92, 9, 38, 17, 18, (23, 12, 6))
    rounded(g, 0, 95, 8, 39, 19, 22, 2, lambda x, y, z: streak(DARK if z < 21 else CHESTNUT, x, z))
    for x in range(96):
        for y in range(8, 40):
            edge = min(x, 95-x, y-8, 39-y)
            if edge <= 2:
                if x in (0, 95) and y in (8, 39):
                    continue
                c = rim if x < 94 else COPPER
                if edge == 2:
                    c = MAPLE if y == 10 or x == 2 else oak
                g.box(x, x, y, y, 22, 23, c)
            else:
                c = oak if y > 35 or x >= 89 else MAPLE if y < 12 else (183, 99, 39)
                if edge > 3:
                    g.set(x, y, 22, None)
                g.set(x, y, 21 if edge > 3 else 22, streak(c, x, y))
    for x in (15, 73):
        g.box(x, x+7, 38, 39, 13, 20, IRON)
        rounded(g, x-1, x+8, 38, 41, 16, 19, 2, lambda u, y, z: STEEL if z == 19 else FELT if u == x+4 else IRON)
        for u in (x+1, x+6):
            g.set(u, 40, 14, STEEL)
    return g


HIDE, MINK, UMBER, RUST, FUR, FAWN, TIP = ((66, 34, 20), (106, 56, 27), (139, 75, 38), (172, 98, 65),
                                          (201, 127, 80), (217, 150, 103), (224, 168, 130))
NOSE, MOUTH, GUM, TONGUE = (39, 36, 36), (14, 8, 10), (154, 26, 63), (244, 83, 128)


def pelt_edge(u, y):
    side = 27.5 + 2.4*math.cos((y-39)*.126)
    body = (1-((u/side)**5+abs((y-56)/34)**5)**.2)*28
    tail = 7-math.hypot(u, (y-91)*.54)
    edge = max(body, tail)
    for start, end in ((39, 11), (74, 95)):
        dx, dy = 23, end-start
        t = min(1, max(0, ((u-15)*dx+(y-start)*dy)/(dx*dx+dy*dy)))
        limb = 11-3.6*t-math.hypot(u-15-dx*t, y-start-dy*t)
        edge = max(edge, limb, 8.6-math.hypot(u-38, y-end))
    return edge


def hide(g):
    for x in range(5, 107):
        u = abs(x-55.5)
        for y in range(5, 107):
            d = pelt_edge(u, y)
            # Locks part at the spine and fan out towards the feet.
            strand = round(x+math.copysign(min(1, u/20)*3*math.sin(y*.08), x-55.5))
            tuft = h3(strand//2, (y+strand//2*5)//6, 1)
            hair = h2(strand, (y+strand*2)//6, 6)
            d += (tuft-.5)*2 + .75*math.sin(y*1.1 + x*.33)
            if d <= 0:
                continue
            c = UMBER if d < 1.5 else RUST if d < 5 or tuft < .22 else FUR
            if d > 3 and tuft > .67:
                c = TIP if hair > .82 else FAWN if hair > .25 else FUR
            top = 1+int(d > 2)+int(d > 5 and tuft > .48)+int(d > 7 and hair > .82)
            g.set(x, y, 0, HIDE)
            g.box(x, x, y, y, 1, top, c)


def paws(g):
    for sx in (-1, 1):
        for sy in (-1, 1):
            for i in (-1, 0, 1):
                x = 55.5+sx*(42+i*4)
                y = 53+sy*(46-i*3)
                ball(g, x, y, 2.4, 3.2, lambda u, v, z: RUST if z > 3 else MINK)
                for k, r in enumerate((1.65, 1.65, 1.4, 1.15, .95)):
                    ball(g, x+sx*k*.61, y+sy*k, 4.4-.58*k, r, GLINT if k < 4 else SILVER)


def bear_head(g):
    for x in range(37, 75):
        for y in range(4, 32):
            u = abs(x-55.5)
            d = (u/17)**2 + ((y-17)/13)**2
            if d >= 1:
                continue
            top = round(16*(1-d)**.45)
            g.box(x, x, y, y, 0, top, MINK if u > 12 else UMBER)
            g.set(x, y, top, RUST if u < 11 and y > 11 else UMBER)
    rounded(g, 47, 64, 1, 13, 0, 6, 3, MOUTH)
    rounded(g, 51, 60, 0, 6, 2, 5, 2, GUM)
    rounded(g, 52, 59, 0, 4, 2, 4, 1, lambda x, y, z: GUM if x == 56 else TONGUE)
    for side in (-1, 1):
        ear = 55.5+side*11
        ball(g, ear, 17, 15, 4.8, MINK)
        ball(g, ear, 15, 16, 3.5, HIDE)
        ball(g, ear, 14, 16, 2.5, UMBER)
        ball(g, ear, 10, 8, 5.3, UMBER)
        ball(g, 55.5+side*8, 7, 11, 3, HIDE)
        ball(g, 55.5+side*8, 5, 12, 2.6, MOUTH)
        g.set(55+side*8, 4, 14, SILVER)
        for i in range(7):
            ball(g, 55.5+side*(5+i), 7+i*.22, 14+i*.36, 2.2, FAWN if i < 5 else RUST)
        for z in range(4, 10):
            cylinder(g, 55.5+side*5, 2.5, .82+.21*(z-4), z, z, GLINT)
    rounded(g, 50, 61, 3, 12, 8, 14, 3, lambda x, y, z: FAWN if z > 13 else MINK if z < 11 else RUST)
    rounded(g, 53, 58, 4, 10, 14, 16, 2, TIP)
    rounded(g, 54, 57, 4, 6, 15, 16, 1, (251, 203, 165))
    rounded(g, 51, 60, 0, 6, 8, 13, 2, lambda x, y, z: IRON if z == 13 else NOSE)
    for x in (53, 58):
        ball(g, x, 0, 10, 1.25, MOUTH)


def build_bear_rug():
    g = RgbGrid(112, 112, 20)
    hide(g)
    paws(g)
    bear_head(g)
    return g


BRASS = [(165, 84, 16), (222, 141, 35), (255, 208, 53), (255, 248, 112)]
OAK = [(68, 24, 8), (112, 45, 14), (150, 72, 30), (181, 98, 50), (215, 136, 88)]


def plank(x, y, z, seed, light=0):
    """A board's own shade, streaks of grain in it, a dark seam under it."""
    board, along = z // 6, x + y
    if z % 6 == 0:
        return OAK[0]
    shade = 1 + light + int(h2(board, seed, 3) * 1.99)
    if h2(along // 6, z, seed) > .8:
        shade += 1
    elif h2(along // 9, z, seed + 1) > .84:
        shade -= 1
    return OAK[max(0, min(4, shade))]


def rivet(g, x, y, z, dx, dy):
    g.set(x + dx, y + dy, z, BRASS[3])
    g.set(x + dx, y + dy, z - 1, BRASS[0])


def chest_body(g):
    """Boards in a frame of brass: angles on the corners, a rim, a band over the plinth."""
    def boards(x, y, z):
        edge = min(x - 1, 62 - x, y - 3, 32 - y)
        if edge >= 3 and z < 5:  # the floor inside
            return OAK[1 if (x // 7) % 2 else 0]
        if edge >= 3:
            return None
        if edge == 2:  # the lining, darker the deeper
            return OAK[0] if z < 26 or x % 8 == 0 else OAK[1]
        return plank(x, y, z, 5 if z > 14 else 9, 1 if z < 13 else 0)

    g.box(1, 62, 3, 32, 2, 39, boards)
    g.box(0, 63, 2, 33, 0, 2, OAK[1])  # the plinth
    for z0, z1 in ((13, 16), (39, 41)):  # the bands and the rim, bright along the upper edge
        g.box(0, 63, 2, 33, z0, z1, lambda x, y, z, top=z1: None if 4 <= x <= 59 and 6 <= y <= 29 else BRASS[3 if z == top else 2 if z > top - 2 else 1])
    for x0, x1 in ((0, 3), (60, 63)):  # the angles
        for y0, y1 in ((2, 5), (30, 33)):
            g.box(x0, x1, y0, y1, 0, 39, lambda x, y, z: BRASS[2 if x in (0, 63) or y in (2, 33) else 1])
    for z in (4, 10, 20, 28, 35):
        for x in (2, 61):
            rivet(g, x, 2, z, 0, -1)
        for y in (5, 30):
            rivet(g, 0, y, z, 0, 0)
            rivet(g, 63, y, z, 0, 0)
    for x in (9, 17, 46, 54):
        rivet(g, x, 2, 15, 0, -1)
    # The lock: a plate with a keyhole, a steel hasp hanging open over it.
    rounded(g, 25, 38, 0, 2, 5, 19, 2, lambda x, y, z: BRASS[3] if z == 19 or x == 25 else BRASS[1] if z < 7 or x == 38 else BRASS[2])
    g.box(31, 32, 0, 0, 11, 14, (24, 16, 12))
    g.box(30, 33, 0, 0, 13, 14, (24, 16, 12))
    g.box(31, 32, 0, 0, 8, 10, (24, 16, 12))
    g.box(29, 34, 0, 1, 20, 23, (123, 123, 131))
    g.box(30, 33, 0, 0, 21, 22, (65, 65, 74))
    # A ring in a boss on either side to carry it by.
    for x in (0, 63):
        g.box(x, x, 14, 21, 25, 31, BRASS[1])
        for k in range(48):
            a = k / 48 * math.tau
            g.set(x, int(round(17.5 + 4.6 * math.cos(a))), int(round(25 + 4.6 * math.sin(a))), BRASS[3 if math.sin(a) > 0 else 2])


def chest_lid(g):
    """A barrel lid thrown back, its hollow to the front. Three brass straps go over the crown."""
    straps = ((0, 4), (59, 63))
    for x in range(64):
        strap = any(a <= x <= b for a, b in straps)
        for z in range(42, 74):
            v = (z - 42) / 31
            crown = 10.4 * math.sin(math.pi * v) ** .62
            back = 34 + int(round(crown))
            cheek = x < 3 or x > 60
            inner = 34 if cheek else max(34, back - 3)
            rim = min(z - 42, 73 - z) < 2
            if rim or cheek:
                g.box(x, x, 32, back, z, z, lambda x, y, z: BRASS[3 if y == 32 and (z in (43, 73) or x in (0, 63)) else 2])
                if cheek and not rim:
                    g.box(x, x, 34, back - 1, z, z, plank(x, 0, z, 2))
            else:
                g.box(x, x, inner, back, z, z, lambda x, y, z: plank(x, 0, z, 7 if y == inner else 4, 1))
            if strap:
                g.box(x, x, back, min(44, back + 1), z, z, BRASS[2 if x in (0, 4, 59, 63) else 3])
                if z % 8 == 5 and x in (2, 61):
                    g.set(x, min(44, back + 1), z, BRASS[0])
    for x in (15, 47):  # ribs of the lid inside
        for z in range(44, 72):
            back = 34 + int(round(10.4 * math.sin(math.pi * (z - 42) / 31) ** .62))
            g.box(x, x + 2, max(33, back - 5), back - 3, z, z, OAK[3 if x % 2 else 2])
    g.box(29, 34, 31, 33, 70, 73, (123, 123, 131))  # the staple the hasp goes on
    for x in (10, 48):  # hinges
        g.box(x, x + 5, 33, 36, 37, 45, BRASS[1])
        g.box(x, x + 5, 34, 35, 41, 42, BRASS[3])


def build_chest_open():
    g = RgbGrid(64, 45, 74)
    chest_body(g)
    chest_lid(g)
    return g


MODELS = [
    ("cabin_weapon_rack.vox", build_weapon_rack),
    ("cabin_bear_rug.vox", build_bear_rug),
    ("cabin_bench_chest.vox", build_bench_chest),
    ("cabin_chest_open.vox", build_chest_open),
]


def main():
    for name, fn in MODELS:
        sx, sy, sz, data, pal = fn().done()
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data, pal)
        print(f"wrote {name}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
