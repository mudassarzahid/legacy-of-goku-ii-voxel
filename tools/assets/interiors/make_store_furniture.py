#!/usr/bin/env python3
"""West City general store. Two voxels per pixel, south at y=0, z up.

The stele also stands in the dome house.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from voxlib import RgbGrid, h3, hollow_interior, write_vox
from home_shapes import ball, cylinder, rounded


class Grid:
    """A voxel volume painted with RGB colours; the palette is built as colours are used."""

    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)
        self.pal = []
        self.index = {}

    def colour(self, rgb):
        rgb = tuple(max(0, min(255, int(round(v)))) for v in rgb)
        idx = self.index.get(rgb)
        if idx is None:
            self.pal.append(rgb)
            idx = len(self.pal)
            if idx > 255:
                raise ValueError("palette overflow")
            self.index[rgb] = idx
        return idx

    def inside(self, x, y, z):
        return 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz

    def set(self, x, y, z, rgb):
        if self.inside(x, y, z):
            self.data[(z * self.sy + y) * self.sx + x] = self.colour(rgb)

    def erase(self, x, y, z):
        if self.inside(x, y, z):
            self.data[(z * self.sy + y) * self.sx + x] = 0

    def box(self, x0, x1, y0, y1, z0, z1, paint):
        """Fill an inclusive box; paint is an RGB tuple or f(x, y, z) -> RGB (None skips)."""
        for z in range(max(0, z0), min(self.sz - 1, z1) + 1):
            for y in range(max(0, y0), min(self.sy - 1, y1) + 1):
                for x in range(max(0, x0), min(self.sx - 1, x1) + 1):
                    c = paint(x, y, z) if callable(paint) else paint
                    if c is not None:
                        self.set(x, y, z, c)

    def done(self):
        data = hollow_interior(self.sx, self.sy, self.sz, self.data)
        return self.sx, self.sy, self.sz, data, self.pal


def shade(rgb, f):
    return tuple(v * f for v in rgb)


# The shop's wood (sampled from its shelves, counters and wardrobes).
WOOD_LT = (205, 131, 82)
WOOD_HI = (172, 98, 65)
WOOD = (139, 82, 41)
WOOD_FRONT = (123, 57, 0)
WOOD_DK = (98, 57, 32)
WOOD_DEEP = (70, 40, 22)
OUTLINE = (41, 41, 41)
SHELF_BACK = (48, 38, 32)
TAN_HI = (222, 197, 180)
TAN_LT = (205, 172, 148)
TAN = (164, 131, 106)
TAN_MID = (131, 106, 82)
TAN_DK = (98, 74, 65)
GREY_HI = (189, 189, 189)
GREY_LT = (156, 156, 156)
GREY = (123, 123, 123)
GREY_MID = (90, 90, 90)
GREY_DK = (65, 65, 65)
BRASS = (214, 172, 70)


def _cyl(g, cx, cy, r, z0, z1, paint, ry=None):
    ry = r if ry is None else ry
    for z in range(z0, z1 + 1):
        for y in range(int(cy - ry - 1), int(cy + ry + 2)):
            for x in range(int(cx - r - 1), int(cx + r + 2)):
                dx, dy = (x + 0.5 - cx) / r, (y + 0.5 - cy) / ry
                if dx * dx + dy * dy <= 1.0:
                    c = paint(x, y, z, dx, dy) if callable(paint) else paint
                    if c is not None:
                        g.set(x, y, z, c)


def _lit(dx, dy, ramp):
    """Pick a ramp colour from a surface normal (light from the front-left)."""
    lum = 0.55 - 0.35 * dx - 0.45 * dy
    i = int(max(0, min(len(ramp) - 1, lum * len(ramp))))
    return ramp[i]


OLIVE = ((74, 73, 2), (109, 109, 0), (152, 151, 0), (190, 186, 36))
IRON = (GREY_DK, GREY_MID, GREY, GREY_LT, GREY_HI)
COBALT = ((0, 0, 96), (0, 6, 148), (5, 57, 187), (47, 100, 242))
CLAY = (WOOD_DK, WOOD_FRONT, (199, 89, 49), (240, 151, 93))


def vessel(g, cx, z, radius, profile, ramp):
    for k, width in enumerate(profile):
        r = radius*width
        _cyl(g, cx, 1.5+radius, r, z+k, z+k,
             lambda x, y, h, dx, dy: _lit(dx, dy, ramp))


def shelf_goods(g, item, x, z):
    if item in ("red", "olive"):
        vessel(g, x, z, 3, [.8]+[1]*9+[.85, .65, .54, .54, .68],
               CLAY if item == "red" else OLIVE)
        cylinder(g, x-.5, 4.5, 1.7, z+15, z+16, WOOD_DK)
    elif item == "bag":
        for k in range(18):
            r = 7-min(4, max(0, k-10)*.75) if k < 16 else 5
            _cyl(g, x, 8, r, z+k, z+k, lambda a, b, h, u, v:
                 WOOD_DK if k == 15 else _lit(u, v, ((127, 0, 0), (180, 0, 0),
                 (210, 0, 0), (238, 29, 18)) if k < 8 else (TAN_DK, TAN_MID, TAN, TAN_LT)), ry=r*.9)
    elif item == "kettle":
        vessel(g, x, z, 6.5, [.72, .9, 1, 1, 1, 1, .95, .82, .67, .82, .61], IRON)
        ball(g, x, 8, z+11, 1.7, OUTLINE)
        for t in range(7):
            ball(g, x+5+t*.82, 8, z+4+t, 1.55, GREY_LT if t == 6 else GREY)
        for t in range(36):
            a = math.pi*t/35
            ball(g, x+6*math.cos(a), 8, z+7+10*math.sin(a), 1.15, GREY_DK)
    elif item == "green":
        rounded(g, x-4, x+3, 3, 13, z, z+11, 2, lambda a, b, h:
                (41, 82, 0) if h >= z+9 else (96, 129, 0) if a < x else (74, 106, 0))
        g.box(x-3, x+2, 6, 9, z+12, z+13, (26, 65, 0))
    elif item in ("jar", "can"):
        vessel(g, x, z, 5.5, [.86]+[1]*8, OLIVE if item == "jar" else IRON)
        vessel(g, x, z+9, 5.5, [.8, 1, 1, .86], IRON)
        if item == "can":
            cylinder(g, x, 8, 2.2, z+13, z+14, OUTLINE)
            g.box(x-2, x+1, 2, 3, z+3, z+7, GREY_DK)
    elif item == "blue":
        vessel(g, x, z, 6, [.6, .75, .9, 1, 1, 1, 1, 1, 1, .96, .8, .83], COBALT)
        cylinder(g, x, 9, 4, z+12, z+12, (58, 11, 115))
        cylinder(g, x, 9, 3, z+13, z+13, COBALT[0])
    elif item == "dish":
        vessel(g, x, z, 9, [.6, .8, .92, .95, 1, .94, 1, .9, .8, .65, .4], IRON)
        for t in range(12):
            a = t*math.tau/12
            ball(g, x+8.5*math.cos(a), 10.5+8.5*math.sin(a), z+5, 1.45, GREY_HI)
        ball(g, x, 10, z+12, 2, GREY_MID)
    elif item == "frame":
        for k in range(18):
            y = (4 if z < 10 else 6)+k//5
            g.box(x-6, x+6, y, y+3, z+k, z+k, WOOD_FRONT)
            if 1 < k < 16:
                g.box(x-4, x+4, y, y, z+k, z+k, lambda a, b, h:
                      (47, 117, 18) if k < 7+(a-x)//2 else COBALT[2] if a < x+2 else GREY_LT)
            for a in (x-6, x+6):
                g.box(a, a, y-1, y, z+k, z+k, WOOD_LT if z < 10 else WOOD_HI)
    elif item == "basket":
        for k in range(10):
            _cyl(g, x, 10, 7 if k < 8 else 7.5, z+k, z+k, lambda a, b, h, u, v:
                 None if k > 1 and u*u+v*v < .65 else TAN_LT if k == 9 else
                 TAN if ((a+b)//3+k//2)%2 else TAN_MID)


STRIPS = {
    "A": [("red", 8), ("bag", 23), ("olive", 36), ("kettle", 50), ("green", 72), ("jar", 85)],
    "B": [("can", 11), ("blue", 24), ("dish", 42), ("frame", 61), ("basket", 82)],
    "C": [("jar", 11), ("kettle", 26), ("green", 44), ("bag", 58), ("olive", 72), ("red", 85)],
    "D": [("red", 8), ("bag", 23), ("kettle", 41), ("can", 59), ("blue", 72)],
    "E": [],
}


def build_shelf(strips):
    g = Grid(96, 32, 96)
    g.box(2, 93, 28, 30, 2, 91, lambda x, y, z:
          streak(WOOD_DK, z, x) if y == 30 else (31, 26, 22) if x % 15 else WOOD_DEEP)
    for x in (0, 91):
        rounded(g, x, x+4, 1, 30, 0, 92, 2, lambda a, y, z: streak(WOOD, z, y))
        g.box(x+1, x+2, 0, 0, 3, 91, WOOD_HI)
    rounded(g, 0, 95, 0, 31, 91, 95, 2, lambda x, y, z: WOOD_HI if y == 1
            else streak(WOOD, x, y) if z == 95 else WOOD_FRONT)
    for i, strip in enumerate(strips):
        z = 64-32*i
        g.box(4, 91, 1, 28, z, z+5, lambda x, y, h: streak(WOOD_DK, x, y) if h == z+5 else WOOD_FRONT)
        rounded(g, 3, 92, 0, 2, z+1, z+6, 1, lambda x, y, h: WOOD_HI if h == z+5 else WOOD_FRONT)
        if strip == "E":
            g.box(5, 90, 4, 27, z+5, z+5, lambda x, y, h: streak(
                SHELF_BACK if y > 18 else WOOD_DEEP if y > 11 else WOOD_DK, x, y))
            for side in (5, 89):
                for d in range(10):
                    g.box(side, side+1, 17+d, 17+d, 31-d, 31, WOOD_DEEP)
        for item, x in STRIPS[strip]:
            shelf_goods(g, item, x, z+6)
    return g.done()


# ---------------------------------------------------------------------------
# Two-plank display partition (32 x 64 x 48)
# ---------------------------------------------------------------------------
def build_partition():
    g = Grid(64, 128, 96)
    cabinet(g, 96)
    for y in (2, 124):
        g.box(31, 32, y, y+1, 4, 90, WOOD_DK)
    g.box(31, 32, 1, 126, 91, 94, WOOD_DK)
    return g.done()


def wardrobe_door(g, cx, side):
    rounded(g, cx-13, cx+13, 3, 7, 10, 76, 2, lambda x, y, z:
            WOOD_HI if x == cx-12 else streak(WOOD_FRONT, z, x))
    g.box(cx-10, cx+10, 3, 4, 13, 73, OUTLINE)
    g.box(cx-7, cx+7, 3, 3, 17, 69, lambda x, y, z: streak(TAN_DK, z, x))
    for z in range(15, 72):
        for x in range(cx-8, cx+9):
            edge = min(8-abs(x-cx), z-15, 71-z)
            if edge < 2:
                g.box(x, x, 2, 3, z, z, TAN if z >= 70 or x == cx-8 else TAN_MID)
    for t in range(70):
        a = t*math.tau/70
        ball(g, cx+side*2+5.4*math.cos(a), 3, 33+6*math.sin(a), 1.7, OUTLINE)
        ball(g, cx+side*2+5.4*math.cos(a), 1.5, 35+6*math.sin(a), 1.55,
             TAN if a < math.pi else TAN_MID)
        r = 6-t*.065
        ball(g, cx+side*(1+r*math.cos(a*1.25)), 3, 64+r*math.sin(a*1.25), 1.3, TAN)
    ball(g, cx+side*2, 2, 42, 2.45, TAN_MID)
    for z in (19, 62):
        cylinder(g, cx-side*13, 4, 1.7, z, z+7, lambda x, y, h: TAN if h == z+6 else WOOD_DK)


def build_wardrobe():
    g = Grid(64, 24, 90)
    for x in (5, 58):
        for y in (5, 18):
            cylinder(g, x, y, lambda z: 4.7 if z in (1, 2, 5) else 4, 0, 6,
                     lambda a, b, z: WOOD_HI if z == 5 else WOOD_DK)
    rounded(g, 0, 63, 1, 23, 6, 10, 2, lambda x, y, z: WOOD_HI if z == 9 else WOOD_FRONT)
    g.box(2, 61, 7, 22, 10, 78, lambda x, y, z: WOOD_DK if y == 7 or x % 15 == 1 else streak(WOOD, z, x+y))
    for x in (0, 60):
        rounded(g, x, x+3, 3, 22, 10, 78, 2, lambda a, y, z: WOOD_DK if y in (8, 18)
                else streak(WOOD_FRONT, z, y))
    wardrobe_door(g, 17, 1)
    wardrobe_door(g, 46, -1)
    rounded(g, 1, 62, 2, 22, 76, 80, 2, WOOD_DK)
    rounded(g, 0, 63, 0, 23, 79, 83, 2, lambda x, y, z:
            WOOD_HI if min(x, 63-x, y, 23-y) == 1 and z >= 82 else streak(WOOD, x, y) if z == 83 else WOOD_FRONT)
    for x in range(21, 43):
        h = 82+round(7*math.sqrt(1-((x-31.5)/11)**2))
        g.box(x, x, 0, 4, 79, h, lambda a, b, z: WOOD_HI if z >= h-1 else WOOD_FRONT)
    return g.done()


VASE_RAMPS = {
    "blue": ((6, 6, 130), (12, 12, 192), (25, 25, 252), (70, 70, 255), (123, 123, 255), (153, 153, 255)),
    "pink": ((104, 0, 57), (166, 0, 87), (218, 0, 111), (255, 22, 132), (255, 94, 173), (255, 154, 204)),
    "beige": ((82, 59, 49), (108, 78, 63), (139, 106, 82), (179, 143, 115), (212, 175, 149), (240, 212, 190)),
}


def build_vase(name):
    g = Grid(24, 20, 46)
    glazed_urn(g, 12, 10, 0, VASE_RAMPS[name])
    return g.done()


GILT = ((139, 82, 41), (205, 98, 0), (220, 125, 30), (205, 131, 82), (240, 170, 110))
VELVET = ((100, 0, 0), (150, 0, 0), (189, 0, 0), (230, 0, 0), (255, 8, 4), (255, 110, 100))


def build_chair():
    g = Grid(32, 28, 58)
    for x in (3, 28):
        for y in (4, 22):
            cylinder(g, x, y, lambda z: 2+int(z in (1, 2, 9, 10, 11)), 0, 15, lambda a, b, z:
                     GILT[3] if z in (2, 11) or a < x else GILT[0] if z < 2 else GILT[1])
        cylinder(g, x, 4, 1.9, 15, 29, GILT[2])
        rounded(g, x-2, x+2, 2, 24, 28, 31, 2, lambda a, b, z:
                GILT[3] if z == 31 else GILT[1])
        ball(g, x, 4, 29, 2.8, lambda a, b, z: GILT[4] if z > 30 else GILT[2])
        for z in range(15, 44):
            u = x+(1 if x < 16 else -1)*max(0, (z-26)//4)
            cylinder(g, u, 22, 2.5, z, z, lambda a, b, h: GILT[3] if a < u else GILT[0])
    rounded(g, 0, 31, 0, 25, 13, 17, 2, lambda x, y, z:
            GILT[4] if z == 16 else GILT[1] if z > 13 else GILT[0])
    rounded(g, 4, 27, 0, 22, 17, 24, 4, lambda x, y, z:
            VELVET[0] if z < 19 else VELVET[3] if z == 20 else streak(
                VELVET[3] if z == 24 and y < 15 else VELVET[2] if z > 21 else VELVET[1], x, y))
    for z in range(30, 58):
        for x in range(32):
            r = math.hypot((x-15.5)/13, (z-43.5)/14)
            if r > 1:
                continue
            if r > .76:
                g.box(x, x, 20+int(r > .94), 26, z, z,
                      GILT[0] if r < .78 else GILT[3] if z > 51 or x < 7 else GILT[1])
            else:
                bulge = round(5*math.sqrt(1-(r/.76)**2))
                tone = 4 if math.hypot(x-14, z-47) < 4 else 3 if r < .52 else 2 if z >= 40 else 1
                g.box(x, x, 21-bulge, 25+bulge//2, z, z, VELVET[tone])
                g.box(x, x, 25, 25+bulge//2, z, z, VELVET[1 if r > .61 else 2])
    return g.done()


LEAF = ((0, 82, 0), (0, 123, 0), (0, 156, 0), (0, 189, 0), (32, 189, 65), (123, 213, 65))


def frond(g, angle, reach, tip, arch, width):
    u, v = math.cos(angle), math.sin(angle)
    for k in range(91):
        t = k/90
        h = 30+(tip-30)*t+4*arch*t*(1-t)
        spread = width*math.sin(math.pi*t)**.73
        for j in range(-width, width+1):
            if abs(j) > spread:
                continue
            x = round(29.5+u*t*reach-v*j)
            y = round(21.5+.72*(v*t*reach+u*j))
            z = round(h-abs(j)*.62)
            tone = 5 if j == 0 else (3 if j < 0 else 2) if arch > 12 else (2 if j < 0 else 1)
            if t > .72 and u < 0:
                tone += 1
            g.box(x, x, y, y, z-1, z, LEAF[min(5, tone)])
            g.set(x, y, z-2, LEAF[max(0, tone-2)])


def build_palm():
    g = Grid(60, 44, 54)
    rose = VASE_RAMPS["pink"]
    for k in range(26):
        r = 9+6.6*math.sin(k*.087) if k < 23 else 15
        def pot(x, y, z, u, v):
            dot = math.cos(8*math.atan2(v, u)+(k//9)*math.pi) > .6 and 2 <= k%9 <= 6
            return rose[max(0, min(5, int(2-1.6*u-v+(k > 20)-dot*2)))]
        _cyl(g, 30, 22, r, k, k, pot)
    cylinder(g, 29.5, 21.5, 12, 25, 25, WOOD_DEEP)
    cylinder(g, 29.5, 21.5, 3.4, 25, 34, LEAF[0])
    for i in range(10):
        frond(g, i*math.tau/10-.12, 29-i%3, 20+i%4*4, 8+i%3, 4)
    for i in range(7):
        frond(g, i*math.tau/7+.25, 22+i%3*3, 35+i%4*3, 9+i%3, 3)
    for i in range(4):
        frond(g, i*math.pi/2+.5, 12+i, 47+i, 7, 3)
    return g.done()


def draw_flowerpot(g, cx, cy, z0):
    green = ((12, 72, 0), (0, 115, 0), (0, 159, 0), (52, 198, 29))
    for k in range(12):
        r = 5 + k*.22 if k < 9 else 8
        cylinder(g, cx, cy, r, z0+k, z0+k,
                 lambda x, y, z: green[3 if k == 11 or x == cx-3 else
                                       0 if k in (0, 8) or x > cx+3 else 2 if x < cx else 1])
    cylinder(g, cx, cy, 6, z0+11, z0+11, WOOD_DEEP)
    cylinder(g, cx, cy, 1.4, z0+12, z0+21, green[1])
    for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1)):
        for t in range(8):
            z = z0+13+round(t*(8-t)*.22)
            for w in range(-2, 3):
                if abs(w) <= min(t, 8-t):
                    x, y = cx+dx*t+dy*w, cy+dy*t-dx*w
                    g.box(x, x, y, y, z-1, z, (135, 174, 28) if w == 0 else (174, 193, 52) if w > 0 else green[3])
    for i in range(5):
        a = i*math.tau/5
        ball(g, cx+4*math.cos(a), cy+2*math.sin(a), z0+21+2.9*math.sin(a), 3.25,
             lambda x, y, z: (255, 108, 108) if z >= z0+24 else (246, 8, 18)
             if z > z0+20 and x > cx else (192, 0, 0) if z > z0+17 else (138, 0, 0))
    ball(g, cx, cy-3, z0+22, 2.1, (225, 197, 15))


def shop_till(g):
    rounded(g, 16, 47, 32, 60, 32, 39, 2, lambda x, y, z:
            GREY_DK if z in (32, 38) else GREY_HI if z == 39 else GREY)
    rounded(g, 47, 48, 34, 58, 34, 37, 1, GREY_LT)
    g.box(49, 49, 42, 50, 35, 36, GREY_DK)
    rounded(g, 16, 32, 33, 59, 40, 46, 3, lambda x, y, z: GREY_LT if z > 42 else GREY)
    for i in range(14):
        top = 46-i//2
        g.box(33+i, 33+i, 34, 58, 40, top, GREY_DK if i < 12 else GREY_LT)
    for i in (1, 5, 9):
        top = 46-i//2
        for j in range(5):
            c = (106, 138, 0) if j == 4 and i == 1 else GREY_HI if i == 9 else GREY
            g.box(33+i, 35+i, 36+4*j, 38+4*j, top, top+2, c)
    rounded(g, 17, 30, 52, 58, 46, 54, 2, GREY)
    g.box(19, 28, 51, 52, 48, 52, (28, 62, 0))
    g.box(20, 27, 51, 51, 53, 53, GREY_HI)
    for i in (23, 26):
        g.box(i, i+1, 50, 50, 49, 51, (194, 248, 105))
    g.box(19, 28, 44, 46, 46, 46, OUTLINE)
    g.box(20, 27, 45, 45, 47, 49, TAN_HI)
    for i in range(4):
        g.box(16, 16, 37+i*3, 37+i*3, 41, 44, GREY_DK)


def shop_goods(g):
    draw_flowerpot(g, 24, 166, 32)
    amber = ((149, 76, 24), (204, 123, 61), (236, 166, 74), (255, 222, 130))
    for k, r in enumerate((5, 6, 7, 7, 7, 6, 5, 3, 2, 2, 2, 3, 3, 2)):
        cylinder(g, 23, 116, r, 32+k, 32+k, lambda x, y, z: amber[
            3 if x in (20, 21) and k > 2 else 2 if k == 12 or x < 23 else 1 if x < 27 else 0])
    rounded(g, 16, 23, 72, 84, 32, 34, 1, TAN_HI)
    for y in (74, 79, 82):
        g.box(17, 21, y, y, 34, 34, TAN)
    cylinder(g, 35, 77, 4, 32, 39, lambda x, y, z: GREY_LT if x < 35 else GREY_MID)
    cylinder(g, 35, 77, 3, 40, 41, OUTLINE)
    for x, color in ((34, (207, 8, 8)), (36, (25, 30, 136))):
        g.box(x, x+1, 76, 77, 41, 45, color)
    shop_till(g)


def build_counter():
    g = Grid(64, 208, 58)
    g.box(4, 59, 4, 203, 0, 3, WOOD_DEEP)
    g.box(3, 60, 2, 205, 4, 27, lambda x, y, z: WOOD_DK if z == 19 else streak(WOOD_FRONT, z, x))
    for i in range(6):
        y = 8+32*i
        for x in (2, 61):
            rounded(g, x-1, x+1, y, y+29, 5, 25, 1,
                    lambda a, b, z: WOOD_HI if z == 25 or b == y else WOOD_DK)
            g.box(x-1, x+1, y+2, y+27, 7, 23, lambda a, b, z: streak(WOOD_FRONT, b, z))
            rounded(g, x-2, x+2, y+4, y+25, 9, 21, 2, lambda a, b, z: streak(WOOD, b, z))
    rounded(g, 0, 63, 0, 207, 27, 31, 2, lambda x, y, z:
            WOOD_HI if z == 31 and min(x, 63-x, y, 207-y) in (1, 6, 7)
            else streak(WOOD, y, x) if z == 31 else WOOD_DK if z < 29 else WOOD_FRONT)
    shop_goods(g)
    return g.done()


def build_flowerpot():
    g = Grid(20, 20, 28)
    draw_flowerpot(g, 10, 10, 0)
    return g.done()


# ---------------------------------------------------------------------------
# Long low sideboard against the west wall (16 x 64 x 55), rose vase on top
# ---------------------------------------------------------------------------
def glazed_urn(g, cx, cy, base, ramp):
    """Turned foot, scrolling relief around the belly and a flared hollow mouth."""
    for k in range(46):
        if k < 6:
            r = (7, 8, 8, 7, 6, 6)[k]
        elif k <= 31:
            r = 5+6*math.sqrt(max(0, 1-((k-18)/13)**2))
        else:
            r = (5, 6, 6, 5, 5, 5, 6, 7, 8, 9, 10, 10, 10, 9.5)[k-32]
        for j in range(-10, 10):
            for i in range(-12, 12):
                u, v = i+.5, (j+.5)*1.2
                d = math.hypot(u, v)
                a = math.atan2(v, u)+math.pi/2
                t = (a+math.pi/3) % (math.tau/3)-math.pi/3
                curl = math.hypot(8*t, k-18)
                band = abs(curl-5-math.sin(math.atan2(k-18, t*8)*2)) < 1.15
                relief = 7 < k < 29 and (band or curl < 2 or abs(k-18-9*math.cos(3*a)) < 1)
                edge = r+int(relief)
                if d > edge or (k > 5 and d < r-3):
                    continue
                tone = 2.45-1.6*u/r-.78*v/r
                if relief or k in (2, 33, 43, 45):
                    tone += 1.15
                if k in (4, 29, 34, 41) or 8 < k < 28 and not relief:
                    tone -= .55
                if d < edge-1.6 and k > 37:
                    tone = .9+v/r
                if 24 <= k <= 27 and -6 < u < -1 and v < -4:
                    tone = 5
                g.set(cx+i, cy+j, base+k, ramp[max(0, min(5, int(tone)))])


def cabinet(g, height):
    w = g.sx
    g.box(3, w-4, 3, 124, 0, 5, WOOD_DEEP)
    g.box(4, w-5, 2, 125, 6, height-6, WOOD_DK)
    for x in range(0, w, 32):
        for y in (1, 124):
            rounded(g, x+1, x+30, y, y+2, 4, height-5, 1, lambda a, b, z:
                    WOOD_HI if a == x+2 else streak(WOOD_FRONT, z, a))
        rounded(g, x, x+31, 0, 127, height-6, height-1, 2, lambda a, y, z:
                WOOD_HI if y == 1 or a in (x+2, x+3) else streak(WOOD, y, a)
                if z == height-1 else WOOD_DK if z < height-3 else WOOD_FRONT)
    for x in (2, w-5):
        for i in range(4):
            y = 4+30*i
            rounded(g, x, x+2, y, y+28, 6, height-8, 1, lambda a, b, z:
                    WOOD_HI if b == y or z == height-8 else streak(WOOD, z, b))
            lo = x-1 if x == 2 else x+1
            for z in range(10, height-11):
                for b in range(y+4, y+25):
                    edge = min(z-10, height-12-z, b-y-4, y+24-b)
                    if edge < 2:
                        g.box(lo, lo+2, b, b, z, z, WOOD_DK if edge == 1 else WOOD_HI)
                    else:
                        g.box(x, x+2, b, b, z, z, streak(WOOD_FRONT, z, b))


def build_sideboard():
    g = Grid(32, 128, 110)
    cabinet(g, 64)
    for i in range(4):
        y = 4+30*i+(23 if i%2 == 0 else 5)
        g.box(29, 30, y-1, y+1, 28, 38, WOOD_DEEP)
        ball(g, 30, y, 33, 1.9, lambda x, b, z: (255, 215, 91) if z > 33 else BRASS)
    glazed_urn(g, 16, 114, 64, VASE_RAMPS["pink"])
    return g.done()


def streak(c, along, across):
    n = h3((along + 7 * across) // 27, across, 0, 51)
    return c if n < .64 else shade(c, .91 if n < .88 else 1.07)


def display_stack(g, cx, y, z, count, bands):
    """Thin upright sleeves with two dark bindings and a round black face."""
    for k in range(count):
        back = y + 4*k
        top = z + 36 + (k % 3 == 1)
        color = bands.get(k, GREY_LT)
        rounded(g, cx-20, cx+20, back, back+3, z, top, 2,
                lambda x, v, h: OUTLINE if abs(x-cx) in (14, 15) else
                shade(color, .60) if v == back+3 else shade(color, 1.2) if h == top else color)
    for x in range(-14, 15):
        for h in range(-14, 15):
            r = math.hypot(x, h)
            if r > 14:
                continue
            shine = abs(x+h) < 3 or abs(x-h) < 2
            c = OUTLINE if r < 2 else GREY_HI if r < 5 else GREY_DK if r < 6 else (
                GREY_MID if shine and r > 8 else (30, 29, 33) if int(r) % 3 else OUTLINE)
            g.box(cx+x, cx+x, y-3+int(r > 13), y-1, z+18+h, z+18+h, c)


def display_bin(g, y, end, z):
    for x in (2, 88):
        for v in (y+2, end-6):
            rounded(g, x, x+5, v, v+5, 0, z-1, 2,
                    lambda a, b, h: GREY_DK if h < 3 or a == x else OUTLINE)
        g.box(x, x+4, y+3, end-2, z-10, z-3, WOOD_DEEP)
    rounded(g, 0, 95, y, end, z-5, z-1, 2, WOOD_DK)
    for x in (0, 46, 92):
        h = z + (27 if x == 46 else 13)
        rounded(g, x, x+3, y, end, z, h, 2,
                lambda a, b, v: WOOD_LT if v == h else streak(WOOD, b, v))
    for v in (y, end-3):
        for x in range(96):
            peak = z+9+round((47.5-abs(x-47.5))*.3)
            if v != y:
                peak = z+9
            g.box(x, x, v, v+3, z-5, peak, lambda a, b, h: WOOD_LT if h == peak else
                  WOOD_HI if h >= peak-3 or 46 <= a <= 49 else streak(WOOD_FRONT, a, h))


def open_carton(g):
    g.box(32, 63, 0, 26, 0, 23, lambda x, y, z: TAN_LT if z == 23 else
          TAN if x in (32, 47, 48, 62) else TAN_MID)
    for y in range(2, 25):
        for x in range(34, 62):
            for z in range(10, 24):
                g.erase(x, y, z)
    for i in range(11):
        for x in (32-i, 63+i):
            g.box(x, x, 1, 25, 23+i, 24+i, TAN_LT if x > 40 else TAN)
    g.box(33, 62, 26, 27, 24, 28, TAN)
    for layer in range(2):
        for row in range(3):
            for col in range(4):
                cx, cy = 37+7*col, 6+7*row
                cz = 13+6*layer+(col+row)%2
                ball(g, cx, cy, cz, 3.95, lambda x, y, z: (136, 245, 239) if z >= cz+2 and x < cx
                     else (0, 199, 197) if z > cz else (0, 157, 157) if x <= cx else (0, 108, 116))


def build_display_stand():
    g = Grid(96, 176, 76)
    red, yellow, blue = (207, 10, 14), (157, 157, 0), (12, 118, 213)
    display_bin(g, 32, 97, 21)
    display_bin(g, 98, 175, 38)
    display_stack(g, 24, 43, 21, 12, {3: red, 6: yellow})
    display_stack(g, 71, 43, 21, 12, {4: yellow})
    display_stack(g, 24, 110, 38, 9, {3: blue, 7: blue})
    display_stack(g, 71, 110, 38, 15, {2: yellow, 7: red, 13: yellow})
    open_carton(g)
    return g.done()


# Cardboard cartons


def carton(g, front, back, base, height, cross=False, stencil=False):
    top = base+height-1
    mid = front+3 if cross else front+6 if stencil else (front+back)//2
    rounded(g, 0, 31, front, back, base, top-2, 2, lambda x, y, z:
            TAN_DK if z == base or x == 31 else TAN if x in (0, 1, 29) else TAN_MID)
    for x in (0, 16):
        rounded(g, x, x+15, front, back, top-3, top-1, 1,
                lambda a, b, z: TAN_LT if b == front or a == 0 else TAN_MID if a in (15, 16)
                else TAN if z > top-3 else TAN_MID)
    if cross:
        g.box(14, 17, front+1, back-1, top, top, TAN_LT)
        g.box(14, 17, front, front, top-5, top-1, TAN)
    else:
        g.box(1, 30, mid-2, mid+1, top, top, lambda x, y, z: TAN_LT if y != mid else TAN)
        for x in (0, 31):
            g.box(x, x, mid-2, mid+1, top-6, top-1, TAN_LT)
    g.box(20, 26, mid-2, mid+2, top-1, top, lambda x, y, z:
          OLIVE[1] if x < 22 or y == mid-2 or (cross and y >= mid+2) else (0, 121, 119) if x < 26 else (0, 91, 87))
    if stencil:
        for i, marks in enumerate((((6, 8), (11, 16), (19, 20), (24, 25)),
                                   ((6, 7), (10, 15), (18, 24)), ((16, 18), (20, 24)))):
            for a, b in marks:
                g.box(a, b, front, front, base+13-4*i, base+14-4*i, GREY_DK)


def build_box():
    g = Grid(32, 24, 24)
    carton(g, 0, 23, 0, 24)
    return g.done()


def build_boxes_2():
    g = Grid(32, 28, 52)
    carton(g, 0, 27, 0, 26, stencil=True)
    carton(g, 13, 27, 26, 26)
    return g.done()


def build_boxes_3():
    g = Grid(32, 32, 84)
    carton(g, 0, 31, 0, 28, cross=True)
    carton(g, 7, 31, 28, 28, cross=True)
    carton(g, 15, 31, 56, 28, stencil=True)
    return g.done()


def build_stele():
    """A carved upright set into a slate block on a narrow timber stand."""
    g = RgbGrid(32, 20, 80)
    black, pit, dark, stone, glint = (31, 31, 31), (41, 41, 41), (65, 65, 65), (90, 90, 90), (119, 119, 119)
    for x in (0, 29):
        for y in (1, 15):
            rounded(g, x, x + 2, y, y + 3, 0, 17, 1, lambda x, y, z: TAN_DK if z < 2 else streak(TAN, z, y))
        g.box(x, x + 2, 4, 15, 11, 16, lambda x, y, z: streak(TAN_MID, y, z))
    rounded(g, 0, 31, 1, 18, 15, 18, 1, lambda x, y, z: streak(TAN if z != 16 else TAN_LT, x, z))
    rounded(g, 2, 29, 0, 19, 18, 23, 3,
            lambda x, y, z: pit if z == 18 or x > 27 else stone if z > 20 else dark)
    rounded(g, 4, 27, 1, 18, 23, 24, 1, lambda x, y, z: glint if x < 6 else stone)
    rounded(g, 4, 27, 10, 17, 24, 79, 2,
            lambda x, y, z: stone if x <= 5 or z > 77 else pit if x >= 26 else dark)
    # A shallow rebate on the back and a chamfer along each upright.
    g.erase(8, 23, 17, 17, 30, 74)
    g.box(8, 23, 16, 16, 30, 74, pit)
    g.box(9, 22, 16, 16, 31, 73, dark)
    for x in (4, 27):
        g.box(x, x, 12, 12, 27, 76, glint if x == 4 else dark)
        g.box(x, x, 15, 15, 27, 76, pit)
    rounded(g, 4, 27, 10, 17, 77, 79, 1, lambda x, y, z: pit if z == 77 else stone)
    for x in (6, 9, 20, 25):
        g.box(x, x + 1, 10, 12, 79, 79, glint if x == 9 else dark)
        g.box(x, x + 1, 0, 0, 20, 21, stone if x == 6 else pit)
    for x in (2, 27):
        for i in range(4):
            u = x + i if x < 16 else x - i
            g.box(u, u + 2, 2, 3, 11 + i, 11 + i, TAN_MID)

    def cut(x0, x1, z0, z1):
        g.erase(x0, x1, 9, 11, z0, z1)
        g.box(x0, x1, 12, 12, z0, z1, black)
        g.box(x0, x1, 11, 11, z0, z0, pit)

    # The upper surround encloses a lintel and a square within a square.
    for z in (55, 67, 75):
        g.box(8, 23, 9, 10, z, z + 1, stone if z != 75 else dark)
    for x in (8, 22):
        g.box(x, x + 1, 9, 10, 55, 76, stone)
    cut(12, 19, 69, 72)
    g.box(12, 19, 9, 10, 73, 73, stone)
    cut(10, 21, 57, 66)
    g.box(12, 19, 10, 12, 59, 66, stone)
    cut(14, 17, 62, 65)
    # Three deeply cut channels in a U-shaped rim.
    for x in (8, 22):
        g.box(x, x + 1, 9, 10, 43, 52, stone)
    g.box(8, 23, 9, 10, 43, 44, stone)
    for x in (10, 14, 20):
        cut(x, x + (3 if x == 14 else 1), 45, 50)
    for x in (12, 18):
        g.box(x, x + 1, 9, 10, 45, 50, stone)
    for a, b in ((10, 11), (14, 15), (18, 25)):
        cut(a, b, 31, 32)
    return g.done()


def main():
    out_dir = os.path.join("assets", "models", "interiors")
    models = [
        ("store_stele.vox", build_stele),
        ("store_shelf_acb.vox", lambda: build_shelf("ACB")),
        ("store_shelf_bda.vox", lambda: build_shelf("BDA")),
        ("store_shelf_ace.vox", lambda: build_shelf("ACE")),
        ("store_partition.vox", build_partition),
        ("store_wardrobe.vox", build_wardrobe),
        ("store_vase_blue.vox", lambda: build_vase("blue")),
        ("store_vase_pink.vox", lambda: build_vase("pink")),
        ("store_vase_beige.vox", lambda: build_vase("beige")),
        ("store_chair_red.vox", build_chair),
        ("store_palm_pink.vox", build_palm),
        ("store_counter.vox", build_counter),
        ("store_sideboard.vox", build_sideboard),
        ("store_display_stand.vox", build_display_stand),
        ("store_box.vox", build_box),
        ("store_boxes_2.vox", build_boxes_2),
        ("store_boxes_3.vox", build_boxes_3),
        ("store_flowerpot.vox", build_flowerpot),
    ]
    for fname, fn in models:
        sx, sy, sz, data, pal = fn()
        path = os.path.join(out_dir, fname)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours)")


if __name__ == "__main__":
    main()
