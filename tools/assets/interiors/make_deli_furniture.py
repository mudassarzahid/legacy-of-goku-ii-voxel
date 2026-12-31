#!/usr/bin/env python3
"""West City deli furniture. Two voxels per pixel except the long counter,
produce stand and original cafe chair, which use one. The front is at y=0.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from home_shapes import ball, cylinder, rounded
from voxlib import RgbGrid, clamp, h3, hollow_interior, write_vox


class Grid:
    """A dense voxel grid with its own palette (colour index i + 1 = palette[i])."""

    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)
        self.pal = []
        self.index = {}

    def col(self, rgb):
        if rgb not in self.index:
            self.pal.append(rgb)
            self.index[rgb] = len(self.pal)
        return self.index[rgb]

    def inside(self, x, y, z):
        return 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz

    def set(self, x, y, z, rgb):
        if self.inside(x, y, z):
            self.data[(z * self.sy + y) * self.sx + x] = self.col(rgb) if rgb else 0

    def box(self, x0, x1, y0, y1, z0, z1, rgb):
        for z in range(z0, z1 + 1):
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    self.set(x, y, z, rgb)

    def done(self):
        return self.sx, self.sy, self.sz, hollow_interior(self.sx, self.sy, self.sz, self.data), self.pal


LIGHT = (-0.42, -0.48, 0.77)  # from the top-front-left, like the 2D art's highlights


def shade(nx, ny, nz, ramp):
    """Pick a colour of `ramp` (darkest first) by how much the normal faces the light."""
    n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    d = (nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]) / n
    i = int((d + 0.35) / 1.35 * len(ramp))
    return ramp[clamp(i, 0, len(ramp) - 1)]


def blob(g, cx, cy, cz, rx, ry, rz, ramp):
    """A shaded ellipsoid (fruit, loaf, lettuce head)."""
    for z in range(int(cz - rz) - 1, int(cz + rz) + 2):
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
                dx, dy, dz = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry, (z + 0.5 - cz) / rz
                if dx * dx + dy * dy + dz * dz > 1.0:
                    continue
                c = shade(dx, dy, dz, ramp)
                g.set(x, y, z, c)


# Wooden cafe chair (14 x 13 x 21, front toward -y) for the three chair sprites.
WOOD_HI = (230, 156, 131)
WOOD = (205, 131, 98)
WOOD_GRAIN = (172, 123, 57)
WOOD_EDGE = (148, 98, 41)
WOOD_DARK = (131, 82, 24)
WOOD_DEEP = (106, 49, 16)
STEEL = (115, 115, 115)
STEEL_DARK = (90, 90, 90)
STEEL_FOOT = (32, 32, 65)


def build_chair():
    g = Grid(14, 13, 21)
    # Four square steel legs with dark rubber feet; the far side is the shadowed one.
    for lx in (1, 11):
        for ly in (1, 10):
            g.box(lx, lx + 1, ly, ly + 1, 0, 6, STEEL)
            g.box(lx + 1, lx + 1, ly + 1, ly + 1, 0, 6, STEEL_DARK)
            g.box(lx, lx + 1, ly, ly + 1, 0, 0, STEEL_FOOT)
    # Stretchers between the legs.
    g.box(2, 11, 1, 1, 2, 2, STEEL_DARK)
    g.box(2, 11, 10, 10, 2, 2, STEEL_DARK)
    # Seat: a 2-voxel slab with a light front edge and a carved inset on top.
    g.box(0, 13, 0, 11, 7, 7, WOOD_EDGE)
    for y in range(0, 12):
        for x in range(0, 14):
            edge = x in (0, 13) or y in (0, 11)
            if y == 0:
                c = WOOD_HI
            elif edge:
                c = WOOD_EDGE
            elif x in (2, 11) or y in (2, 9):
                c = WOOD_GRAIN
            elif (x + 2 * y) % 7 == 0 and 3 <= x <= 10 and 3 <= y <= 8:
                c = WOOD_DARK
            else:
                c = WOOD
            g.set(x, y, 8, c)
    g.box(0, 13, 0, 0, 7, 7, WOOD_GRAIN)
    # Steel back posts rising from the seat to the panel.
    for px in (1, 11):
        g.box(px, px + 1, 11, 12, 9, 12, STEEL)
        g.box(px + 1, px + 1, 12, 12, 9, 12, STEEL_DARK)
    # Back panel (2 thick) with a carved border and a light top rail.
    for z in range(13, 21):
        for x in range(0, 14):
            for y in (11, 12):
                if z == 20:
                    c = WOOD_HI if y == 11 else WOOD_EDGE
                elif y == 12:
                    c = WOOD_EDGE if z > 13 else WOOD_DEEP
                elif x in (0, 13) or z == 13:
                    c = WOOD_EDGE
                elif x in (2, 11) or z in (15, 18):
                    c = WOOD_GRAIN if 2 <= x <= 11 and 15 <= z <= 18 else WOOD
                elif 4 <= x <= 9 and z in (16, 17) and (x + z) % 3 == 0:
                    c = WOOD_DARK
                else:
                    c = WOOD
                g.set(x, y, z, c)
    return g.done()


# ---------------------------------------------------------------------------
# Oval table under a blue tablecloth: 48 x 34 x 20 (the game's walk box is 6 x 4
# tiles; the drawn top is an ellipse 48 px wide).
# ---------------------------------------------------------------------------
CLOTH_TOP = (148, 205, 255)
CLOTH_RIM = (148, 148, 255)
CLOTH_MID = (123, 164, 230)
CLOTH_FOLD = (115, 115, 255)
CLOTH_DEEP = (57, 57, 255)
RUNNER_EDGE = (255, 90, 90)
RUNNER = (255, 148, 148)
RUNNER_HI = (255, 213, 213)
PLATE = (255, 255, 255)
PLATE_RIM = (189, 189, 189)
PLATE_MID = (222, 222, 222)
GLASS = (0, 205, 205)
GLASS_HI = (0, 238, 238)
ROAST = (164, 131, 106)
ROAST_DARK = (131, 106, 82)
ROAST_HI = (222, 197, 180)
ROAST_DEEP = (98, 74, 65)


def drape(g):
    for y in range(68):
        for x in range(96):
            dx, dy = (x-47.5)/44, (y-33.5)/30.5
            r = math.hypot(dx, dy)
            angle = math.atan2(dy, dx)
            wave = math.sin(15*angle+.4*math.cos(5*angle))
            if r < .98:
                g.box(x, x, y, y, 25, 28, WOOD_DEEP)
            if r <= 1:
                g.box(x, x, y, y, 29, 30, CLOTH_RIM if r > .95 else streak(CLOTH_TOP, x, y))
                diamond = abs(x-47.5)/31+abs(y-33.5)/26
                if diamond < 1:
                    g.set(x, y, 31, RUNNER_HI if .79 < diamond < .87 else RUNNER_EDGE
                          if diamond > .94 else streak(RUNNER, x+y, x-y))
            if r < .89:
                continue
            for z in range(7+round(2*wave+2.6*math.cos(3*angle)), 30):
                t = (30-z)/25
                fold = 1+t*(.017+.068*wave)
                if fold-.09 <= r <= fold:
                    c = CLOTH_DEEP if wave < -.81 else CLOTH_FOLD if wave < .05 else (
                        CLOTH_MID if wave < .6 else CLOTH_RIM)
                    if z < 10+round(2*wave+2.6*math.cos(3*angle)):
                        c = CLOTH_MID if wave > .25 else CLOTH_FOLD
                    g.set(x, y, z, streak(c, z, round(angle*42)))


def tumbler(g, x, y):
    shell = (188, 241, 252, 96)
    cylinder(g, x, y, 3.8, 32, 39, lambda a, b, z:
             WHITE if z == 39 and math.hypot(a-x, b-y) > 2.7 else shell)
    cylinder(g, x, y, 2.7, 33, 37, lambda a, b, z: GLASS_HI if z == 37 else GLASS)
    cylinder(g, x, y, 2.7, 38, 39, None)


def build_table():
    g = RgbGrid(96, 68, 40)
    for x in (21, 74):
        for y in (14, 53):
            cylinder(g, x, y, lambda z: 3.2+math.cos(z*.65), 0, 25, lambda a, b, z:
                     ROAST_DEEP if z < 2 else ROAST if a < x else ROAST_DARK)
            ball(g, x, y, 6, 4.2, lambda a, b, z: ROAST_HI if z > 8 else ROAST_DARK)
    drape(g)
    for x, y in ((48, 54), (48, 13), (15, 34), (80, 34)):
        plate(g, x, y, 31, 8)
        cylinder(g, x, y, 5, 33, 33, lambda a, b, z: PLATE_RIM if math.hypot(a-x, b-y) > 4
                 else PLATE_MID if a < x else PLATE)
    for x, y in ((34, 45), (67, 41), (28, 27), (62, 23)):
        tumbler(g, x, y)
    # The long brown roll runs diagonally across the pink cloth.
    for i in range(-10, 11):
        cx, cy = 47+i, 33+i*.55
        ball(g, cx, cy, 35, 4.94, lambda a, b, z: ROAST_HI if 4 <= a-47+(b-33)*.55 <= 7 or a < 37
             else ROAST_DEEP if z < 34 else ROAST if z > 36 else ROAST_DARK)
    return g.done()


TOP = (205, 172, 148)
TOP_HI = (222, 197, 180)
TOP_SHADE = (164, 131, 106)
FRONT = (131, 106, 82)
FRONT_DARK = (98, 74, 65)
FRONT_HI = (150, 124, 98)
WHITE = (255, 255, 255)
GREY_1 = (222, 222, 222)
GREY_2 = (189, 189, 189)
GREY_3 = (156, 156, 156)
GREY_4 = (123, 123, 123)
GREY_5 = (90, 90, 90)


def streak(c, along, across):
    if h3((along+7*across)//29, across, 0, 4) < .7:
        return c
    return tuple(round(v*.94) for v in c)


def counter_body(g, scale):
    w, d, h = g.sx, g.sy, 16*scale
    g.box(2*scale, w-2*scale-1, 2*scale, d-3*scale, 0, scale, FRONT_DARK)
    g.box(scale, w-scale-1, scale, d-8*scale, scale, h-2*scale,
          lambda x, y, z: FRONT_DARK if z == 10*scale else streak(FRONT, x, z))
    for lo, hi in ((scale, 10*scale-1), (11*scale, 14*scale)):
        rounded(g, scale, w-scale-1, 0, 2*scale, lo, hi, scale,
                lambda x, y, z: FRONT_DARK if z == 11*scale else FRONT_HI if z == hi else streak(FRONT, x, z))
    # Open compartments along the clerk's side.
    for i in range(w//(28*scale)+1):
        x = max(scale, min(w-3*scale, i*28*scale))
        g.box(x, x+2*scale-1, scale, d-scale-1, scale, h-2*scale, FRONT)
    for z in (scale, 7*scale):
        g.box(scale, w-scale-1, d-9*scale, d-scale-1, z, z+scale-1, FRONT_HI)
    rounded(g, 0, w-1, 0, d-1, h-2*scale, h-1, scale,
            lambda x, y, z: TOP_SHADE if z < h-scale else TOP_HI
            if min(x, w-1-x, y, d-1-y)//scale in (0, 2) else streak(TOP, x, y))


def register(g, x):
    """The clerk faces south. Only the pale housing and display show above the counter."""
    rounded(g, x, x+15, 8, 21, 16, 20, 1, lambda a, y, z:
            GREY_3 if z == 16 else WHITE if z == 20 else GREY_2)
    g.box(x+1, x+14, 22, 22, 17, 19, GREY_4)
    g.box(x+2, x+13, 23, 23, 17, 19, GREY_2)
    g.box(x+5, x+10, 24, 24, 18, 18, GREY_5)
    rounded(g, x, x+15, 8, 14, 21, 26, 2,
            lambda a, y, z: WHITE if a <= x+1 or z == 26 else GREY_2)
    for i in range(7):
        z = 24-i//2
        g.box(x+1, x+14, 15+i, 15+i, 21, z, GREY_4)
        if i%2 == 0:
            for j in range(5):
                a = x+1+3*j
                g.box(a, a+1, 15+i, 15+i, z+1, z+1, GREY_1 if j < 4 else GREY_3)
    g.box(x+2, x+6, 12, 12, 26, 26, GREY_5)
    g.box(x+3, x+6, 12, 12, 27, 27, WHITE)
    rounded(g, x+8, x+15, 11, 14, 25, 27, 1, GREY_2)
    g.box(x+9, x+14, 11, 14, 27, 27, (0, 115, 121))
    g.box(x+10, x+11, 13, 13, 27, 27, (0, 143, 143))
    g.box(x+9, x+14, 11, 11, 26, 26, (0, 91, 94))


def display_case(g):
    """The art shows a pale uninterrupted tray under the pane."""
    rounded(g, 24, 86, 7, 22, 16, 17, 1, GREY_2)
    g.box(26, 84, 9, 20, 17, 17, GREY_1)
    pane = (203, 224, 242, 64)
    for y in (7, 22):
        g.box(24, 86, y, y, 18, 19, pane)
    for x in (24, 86):
        g.box(x, x, 7, 22, 18, 19, pane)
        for y in (7, 22):
            g.box(x, x, y, y, 18, 20, WHITE)
    g.box(24, 86, 7, 22, 20, 20, lambda x, y, z: GREY_2 if x in (24, 86)
          or y in (7, 22) else (245, 250, 255, 108) if x-y in (23, 24, 27) else pane)


def build_counter():
    g = RgbGrid(224, 32, 28)
    counter_body(g, 1)
    display_case(g)
    for k, r in enumerate((2.5, 3.4, 3.6, 3, 1.5, 1, 1.6)):
        cylinder(g, 12, 10, r, 16+k, 16+k, lambda x, y, z:
                 (255, 216, 112) if x < 12 and z > 16 else (225, 159, 64)
                 if x == 12 else (203, 125, 68) if x <= 14 else (165, 90, 50))
    for x in (112, 152, 192):
        register(g, x)
        g.box(x-16, x-9, 8, 12, 16, 16, lambda a, y, z: GREY_2 if y == 12 else (242, 235, 227))
        for dx, y in ((1, 10), (4, 10), (5, 10), (2, 8), (6, 8)):
            g.set(x-16+dx, y, 16, GREY_2)
    return g.done()


def plate(g, cx, cy, z, r):
    cylinder(g, cx, cy, r-2, z, z, GREY_2)
    cylinder(g, cx, cy, r-1, z+1, z+1, GREY_1)
    cylinder(g, cx, cy, r, z+2, z+2, lambda x, y, h:
             WHITE if math.hypot(x-cx, y-cy) > r-2 else (231, 231, 231))


def dessert(g, cx, cy, color):
    amber = ((177, 105, 51), (205, 132, 71), (228, 166, 56), (246, 198, 83))
    for k, r in enumerate((5, 5, 4, 5, 6, 7, 7, 8, 8)):
        cylinder(g, cx, cy, r, 32+k, 32+k, lambda x, y, z:
                 amber[3 if k == 8 or x == cx-4 else 0 if k == 2 or x > cx+4 else 2 if x < cx else 1])
    cylinder(g, cx, cy, 6.3, 40, 40, color[0])
    ball(g, cx, cy, 40, 5.3, lambda x, y, z:
         color[2] if z >= 44 and x < cx else color[1] if x <= cx+2 else color[0])
    for i in range(10):
        ball(g, cx+2+i*.45, cy+1+i*.36, 42+i, 1.15, GREY_2 if i%3 else GREY_3)
    ball(g, cx+6, cy+4, 51, 1.5, GREY_4)


def parcel(g):
    rounded(g, 48, 78, 10, 29, 32, 44, 2, lambda x, y, z:
            WHITE if z == 44 else GREY_3 if z in (33, 41) else GREY_1)
    for x in (53, 63, 73):
        rounded(g, x-4, x+4, 10, 29, 43, 48, 3,
                lambda a, y, z: WHITE if a < x+2 else GREY_2)
    for x in range(48, 79):
        z = 45+round(4*math.cos((x-63)*.16))
        g.box(x, x, 9, 12, z-3, z-1, (232, 0, 0))
    for side in (-1, 1):
        for i in range(48):
            a = i*math.tau/48
            ball(g, 63+side*(4+4*math.cos(a)), 16+2*math.sin(a),
                 50+2*math.sin(a), 1.25, WHITE if i < 24 else GREY_2)
    ball(g, 63, 14, 49, 2.1, (247, 0, 0))


def build_side_counter():
    g = RgbGrid(224, 48, 56)
    counter_body(g, 2)
    for cx, cy, count in ((22, 21, 5), (37, 27, 8), (37, 11, 5)):
        for k in range(count):
            plate(g, cx, cy, 32+3*k, 7.8)
    parcel(g)
    for i, ramp in enumerate((((185, 0, 0), (250, 12, 8), (255, 112, 90)),
                              ((182, 170, 0), (250, 232, 0), (255, 255, 132)),
                              ((88, 125, 0), (143, 180, 0), (194, 221, 78)),
                              (GREY_2, GREY_1, WHITE))):
        dessert(g, 104+32*i, 15, ramp)
    return g.done()


# ---------------------------------------------------------------------------
# Produce shelf against the wall: six 32 px bins on a legged stand, 192 x 16 x 24.
# ---------------------------------------------------------------------------
BIN = (189, 106, 41)
BIN_DARK = (139, 82, 41)
BIN_RIM = (255, 205, 148)
BIN_LIP = (205, 131, 82)
STAND = (98, 57, 32)
LABEL = (222, 222, 222)


def bread(g):
    crust = ((172, 103, 51), (225, 146, 79), (255, 201, 140), (255, 227, 181))
    for cx, y, z in ((8, 3, 16), (8, 7, 17), (8, 11, 18), (8, 6, 20),
                     (23, 4, 17), (23, 8, 18)):
        rounded(g, cx-6, cx+6, y-2, y+1, z-2, z+1, 2, lambda x, b, h:
                crust[0] if h == z-2 else crust[1] if h == z-1 else crust[2] if h == z else crust[3])
        for x in (cx-3, cx, cx+3):
            g.box(x, x, y-1, y, z+1, z+1, crust[1])
            g.set(x-1, y-2, z, crust[1])


def greens(g):
    leaf = ((74, 109, 0), (106, 134, 0), (139, 179, 36), (166, 205, 62), (185, 231, 82))
    for i, (x, y) in enumerate(((38, 5), (47, 5), (56, 5), (39, 10), (49, 10), (58, 10))):
        z = 17+y//5
        blob(g, x, y, z, 4.7, 3.8, 4, leaf)
        for j in range(5):
            a = (i+j*2)*math.pi/5
            blob(g, x+2.6*math.cos(a), y+2.2*math.sin(a), z+.2, 2.4, 2, 3, leaf)
            g.set(round(x+2*math.cos(a)), round(y+2*math.sin(a)), z+2, leaf[4])
    cucumber = ((32, 63, 0), (62, 94, 0), (91, 117, 0), (108, 139, 3))
    for cx, y, z in ((137, 4, 17), (151, 4, 16), (140, 8, 17), (150, 10, 19), (138, 12, 19),
                     (143, 6, 20)):
        for t in range(-6, 7):
            cy = y+round(t*t/32)
            ball(g, cx+t, cy, z, 1.4 if abs(t) == 6 else 1.9, lambda x, b, h:
                 cucumber[3 if h > z and b == cy else 2 if h > z else 1 if h == z else 0])


def fruit(g):
    red = ((117, 0, 0), (183, 0, 0), (224, 0, 0), (255, 25, 30))
    onion = (TOP_SHADE, TOP, TOP_HI, (255, 238, 213))
    for x0, ramp in ((64, red), (96, onion)):
        for row in range(3):
            for i in range(5-row%2):
                x = x0+5+i*5+row%2*2
                y = 4+row*4
                z = 17+row+(i+row)%2
                blob(g, x, y, z, 3.1, 2.7, 2.9, ramp)
                g.set(x-1, y-1, z+2, (255, 106, 95) if x0 == 64 else WHITE)
                if x0 == 96:
                    cylinder(g, x, y, 1, z+2, z+3, TOP_HI)
                g.set(x, y, z+3, (20, 167, 0) if x0 == 64 else (132, 156, 29))
                g.set(x-1, y, z+3, (75, 141, 0))
    orange = ((186, 79, 0), (229, 110, 0), (255, 147, 11), (255, 179, 33))
    for x, y, z in ((168, 5, 18), (177, 5, 18), (185, 8, 19), (166, 11, 19),
                    (178, 11, 19), (171, 8, 20)):
        blob(g, x, y, z, 4.5, 3.6, 3.8, orange)
        g.box(x-3, x-2, y-2, y, z+2, z+2, (255, 235, 0))
        g.set(x, y, z+3, (174, 87, 0))


def build_produce_shelf():
    g = RgbGrid(192, 16, 24)
    for i in range(7):
        x = min(189, max(0, 32*i-1))
        for y in (1, 13):
            g.box(x, x+2, y, y+1, 0, 13, lambda a, b, z: STAND if a == x else streak(BIN_DARK, z, a))
        g.box(x, x+2, 1, 14, 6, 7, BIN_DARK)
    g.box(0, 191, 1, 15, 9, 12, lambda x, y, z: streak(BIN_DARK, x, z))
    for y in range(16):
        floor = 13+y//4
        g.box(0, 191, y, y, 12, floor, lambda x, b, z: streak(BIN, x, y))
        for i in range(7):
            x = max(0, min(190, 32*i-1))
            g.box(x, x+1, y, y, floor, floor+4, lambda a, b, z:
                  BIN_RIM if z == floor+4 else BIN_LIP)
    for y, h in ((0, 16), (15, 22)):
        g.box(0, 191, y, y, 13, h, lambda x, b, z: BIN_RIM if z == h else streak(BIN_LIP, x, z))
    for x in range(4, 192, 32):
        g.box(x-1, x+5, 0, 0, 10, 13, STAND)
        g.box(x, x+4, 0, 0, 11, 13, LABEL)
    bread(g)
    greens(g)
    fruit(g)
    return g.done()


POT = [(123, 0, 57), (189, 0, 90), (230, 32, 123), (255, 24, 139), (255, 90, 172), (255, 148, 205)]
FROND = [(32, 98, 65), (0, 123, 0), (0, 156, 0), (0, 189, 0), (32, 213, 65), (123, 213, 65)]


def fern_leaf(g, a, length, lift, drop, width):
    u, v = math.cos(a), math.sin(a)
    for k in range(101):
        t = k*.01
        h = 32+lift*(2*t-t*t)-drop*t*t
        spread = width*math.sin(math.pi*t)**.65
        for j in range(-width, width+1):
            if abs(j) > spread:
                continue
            x = round(39.5+u*length*t-v*j)
            y = round(39.5+v*length*t*.77+u*j)
            z = round(h-abs(j)*.7)
            tone = 4 if j == 0 else 3 if j < 0 else 1
            if t > .63 and u < 0:
                tone += 1
            if lift < 25:
                tone = max(0, tone-1)
            g.box(x, x, y, y, z-2, z, FROND[tone])


def build_fern():
    g = RgbGrid(80, 80, 64)
    for k in range(30):
        r = 9+8*math.sin(k*.09) if k < 26 else 15
        cylinder(g, 39.5, 39.5, r, k, k, lambda x, y, z: POT[
            max(0, min(5, int(1.9-(x-40)*.105-(y-40)*.052+(k > 16)-(k == 25)
                             +int(28 <= x <= 32 and 13 < k < 20))))])
    cylinder(g, 39.5, 39.5, 12.5, 29, 29, WOOD_DEEP)
    cylinder(g, 39.5, 39.5, 4, 30, 38, FROND[0])
    for i in range(10):
        fern_leaf(g, i*math.tau/10+.16, 31+i%3, 17+i%4, 28-i%5, 4)
    for i in range(8):
        fern_leaf(g, i*math.tau/8+.42, 26+i%5, 26+i%4, 15+i%3, 4)
    for i in range(5):
        fern_leaf(g, i*math.tau/5+.1, 13+i, 33+i, 7, 3)
    return g.done()


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "assets", "models", "interiors")
    models = [
        ("deli_table.vox", build_table),
        ("deli_chair.vox", build_chair),
        ("deli_counter.vox", build_counter),
        ("deli_side_counter.vox", build_side_counter),
        ("deli_produce_shelf.vox", build_produce_shelf),
        ("deli_fern.vox", build_fern),
    ]
    for fname, fn in models:
        sx, sy, sz, data, pal = fn()
        path = os.path.normpath(os.path.join(out_dir, fname))
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours)")


if __name__ == "__main__":
    main()
