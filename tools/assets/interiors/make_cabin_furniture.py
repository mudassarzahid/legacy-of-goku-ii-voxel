#!/usr/bin/env python3
"""Furniture of the cabin (assets/models/interiors/cabin_*.vox), 2 voxels to an art pixel.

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

SAND, SEAM, CLAY, BINDING = (201, 168, 144), (183, 147, 120), (156, 122, 98), (117, 91, 73)
CHALK, THREAD = (245, 237, 228), (217, 189, 167)
BRASS, AMBER, LEMON = (174, 108, 38), (227, 161, 52), (254, 211, 96)
BLACK, CAST, GRAPHITE, POLISH = (13, 12, 14), (41, 40, 42), (63, 62, 65), (94, 93, 94)
COAL, IRON, STEEL, SILVER, NICKEL = (38, 35, 33), (73, 70, 67), (118, 116, 113), (161, 160, 157), (216, 213, 207)
FIRE = ((246, 145, 22), (255, 219, 40), (255, 255, 58), (255, 255, 224))
OAK_DARK, OAK, RUSSET, HONEY = (92, 48, 23), (139, 82, 41), (185, 102, 43), (210, 135, 80)
PEACH, GOLD, GLINT = (222, 164, 131), (255, 202, 143), (255, 234, 192)
WINE, DEEP, RED, SCARLET, ROSE = (85, 0, 3), (135, 0, 0), (188, 0, 0), (249, 4, 6), (255, 88, 88)
BLUE, SKY, ICE, WHITE = (121, 158, 220), (162, 209, 236), (212, 234, 255), (250, 250, 255)


def mat(g):
    # The window light lies at 2.4 px, just above the canvas.
    for x in range(144):
        for y in range(160):
            if 48 <= x < 96 and y < 15:
                continue
            if y < 13:
                scallop = round(3-2*math.cos((x-7.5)*math.pi/8))
                g.box(x, x, y, y, 0, 1, BINDING)
                if y >= scallop:
                    g.set(x, y, 2, CLAY)
                if y >= scallop+5:
                    g.set(x, y, 3, SEAM)
                continue
            r = math.hypot((x-71.5)/54, (y-91.5)/43)
            edge = min(x, 143-x, y-13, 159-y)
            c = (195, 162, 138) if h3(x//17, y, 4) < .24 else SAND
            if edge <= 1:
                c = CLAY if edge == 0 else THREAD
            elif .971 <= r <= 1.031 or (66 <= x <= 77 and y in (65, 66, 67, 117, 118, 119)):
                c = CHALK
            elif abs(r-1) < .043:
                c = THREAD
            g.box(x, x, y, y, 0, 2, BINDING if edge == 0 else CLAY)
            g.set(x, y, 3, c)
    for x in (8, 24, 40, 104, 120, 136):
        cylinder(g, x-.5, 6, 2.5, 2, 3, STEEL)
        cylinder(g, x-.5, 6, 1.6, 4, 4, SILVER)
    rounded(g, 48, 95, 8, 15, 0, 1, 1, BINDING)
    g.box(48, 95, 11, 15, 1, 2, CLAY)
    for x in range(49, 96, 4):
        g.box(x, x+1, 21, 24, 3, 3, CLAY)
        g.box(x, x+1, 20, 20, 3, 3, THREAD)


def fence(g):
    for x, y in ((8, 135), (136, 135), (8, 39), (40, 39), (104, 39), (136, 39)):
        for z, r in ((4, 5), (5, 4.5), (6, 4), (24, 4), (25, 5), (26, 5), (27, 4), (28, 3)):
            cylinder(g, x, y, r, z, z, lambda u, v, h: IRON if h in (4, 24) else WHITE if u < x and h > 25
                     else NICKEL if u <= x else STEEL)
        cylinder(g, x, y, 3.2, 7, 23, lambda u, v, h: WHITE if u == x-2 else NICKEL if u <= x else SILVER if u == x+1 else STEEL)
        cylinder(g, x, y, 4, 19, 19, BRASS)
    for x0, x1, y0, y1 in ((8, 136, 135, 135), (8, 40, 39, 39), (104, 136, 39, 39),
                           (8, 8, 39, 135), (136, 136, 39, 135)):
        for off in range(-2, 3):
            dx, dy = (0, off) if y0 == y1 else (off, 0)
            for z in range(20, 24):
                if off*off+(z-21.5)**2 < 5:
                    g.box(x0+dx, x1+dx, y0+dy, y1+dy, z, z, LEMON if z == 23 else AMBER if z > 20 else BRASS)


def bag_stand(g):
    cx, cy = 40, 100
    for z, r in ((4, 9), (5, 9), (6, 8), (7, 7), (8, 6), (9, 6)):
        cylinder(g, cx, cy, r, z, z, lambda x, y, h: COAL if h == 4 else STEEL if x < cx else IRON)
    for dx, dy in ((-7, 0), (7, 0), (0, -7), (0, 7)):
        cylinder(g, cx+dx, cy+dy, 1.2, 6, 7, SILVER)
    cylinder(g, cx, cy, 5, 10, 59, lambda x, y, z: NICKEL if x == 37 else SILVER if x < 40 else STEEL if x < 43 else IRON)
    for i in range(15):
        a = i*math.pi/28
        ball(g, 48-8*math.cos(a), cy, 59+8*math.sin(a), 4.7,
             lambda x, y, z: NICKEL if z > 69 else SILVER if x < 40 or z >= 67 else STEEL)
    for x in range(48, 72):
        for z in range(63, 72):
            for y in range(96, 105):
                if math.hypot(y-cy, z-67) <= (4.1 if x < 69 else 3.6):
                    g.set(x, y, z, COAL if x >= 69 else NICKEL if z >= 70 else STEEL if z >= 66 else IRON)
    # The bag is a separate moving sprite.
    for x in range(61, 70):
        for z in range(58, 65):
            if 2 <= math.hypot(x-65, z-62) <= 4:
                g.box(x, x, 99, 101, z, z, IRON)


def build_bath():
    g = RgbGrid(144, 160, 72)
    mat(g)
    fence(g)
    bag_stand(g)
    return g


def stove_body(g):
    for z in range(10, 64):
        rx, ry = 19.8, 11.6
        if z < 22:
            rx = 21 - max(0, 15-z)*1.25
            ry = 12 - max(0, 15-z)*.85
        elif z > 55:
            rx, ry = 19-(z-56)*1.6, 11-(z-56)*.8
        band = z in (18, 19, 20, 27, 28, 51, 52, 53, 54)
        for x in range(3, 49):
            for y in range(1, 27):
                u, v = (x-25.5)/rx, (y-13.5)/ry
                r = math.hypot(u, v)
                if r > (1.08 if band else 1):
                    continue
                if 22 <= z <= 50 and (r < .83 or abs(x-25.5) <= 8):
                    continue
                shine = abs(u+.46)
                c = STEEL if shine < .12 else GRAPHITE if shine < .29 else CAST if u < .7 else BLACK
                if r < .84 and 23 <= z <= 50:
                    c = BLACK
                elif 51 <= z <= 54:
                    c = WHITE if shine < .19 else NICKEL if u < .48 else SILVER
                elif band or z == 55:
                    c = SILVER if shine < .12 else GRAPHITE if u < .7 else CAST
                g.set(x, y, z, c)
    # The wall shows through the open firebox. Rolled jambs frame it on both sides.
    for x in (16, 35):
        for y in (4, 23):
            cylinder(g, x, y, 2, 21, 51, lambda u, v, z: SILVER if u == 15 else POLISH if u < 18 else CAST)
    rounded(g, 11, 40, 6, 21, 6, 11, 2, BLACK)
    for sx in (-1, 1):
        for sy in (-1, 1):
            for z in range(13):
                x = 25.5 + sx*(18-.48*z)
                y = 13.5 + sy*(8-.17*z)
                cylinder(g, x, y, 4 if z < 3 else 3.2, z, z,
                         lambda u, v, h: BLACK if h < 2 else GRAPHITE if u < x-1 else CAST)


def build_stove():
    g = RgbGrid(52, 28, 100)
    stove_body(g)
    for z in range(61, 93):
        r = 6 if z < 66 else 4.9 if z in (82, 83) else 4.2
        cylinder(g, 25.5, 16, r, z, z, lambda x, y, h: POLISH if x == 24 or h in (65, 83)
                 else GRAPHITE if x < 26 else CAST)
    for i in range(12):
        t = i*math.pi/22
        ball(g, 25.5, 20-4*math.cos(t), 91+4*math.sin(t), 4.3,
             lambda x, y, z: POLISH if x == 24 else GRAPHITE if x < 26 else CAST)
    for x in range(19, 33):
        for z in range(89, 100):
            d = math.hypot(x-25.5, z-94.5)
            if d <= 5.5:
                g.box(x, x, 20 if d < 4.4 else 25, 27, z, z, GRAPHITE if z > 96 else CAST)
    return g


def log_seat(g, cx):
    for x in range(cx-16, cx+16):
        for y in range(23, 55):
            u, v = x-cx+.5, y-38.5
            angle = math.atan2(v, u)
            r = math.hypot(u, v)
            bark = math.cos(14*angle + .4*math.sin(5*angle))
            if r > 15.1 + .85*bark:
                continue
            for z in range(19):
                c = RUSSET if bark > .26 else OAK if bark > -.69 else OAK_DARK
                if z == 0:
                    c = OAK_DARK
                if z == 18:
                    ring = math.hypot(u+1, v-2)+.55*math.sin(angle*3)
                    c = OAK if ring % 4 < 1.4 or r > 13 else RUSSET
                    if 12 < r <= 13 or (ring % 4 > 3 and u < 0):
                        c = HONEY
                    if r > 7 and abs(angle+.83) < .05:
                        c = OAK_DARK
                g.set(x, y, z, c)


def round_table(g):
    for x in (64, 112):
        for y in (16, 57):
            cylinder(g, x, y, lambda z: 4.9 if z in (1, 2, 13, 14) else 4.2, 0, 19,
                     lambda u, v, z: OAK_DARK if z in (0, 3, 12) else grain(RUSSET if u < x else OAK, z, u+v))
    for x in range(40, 136):
        for y in range(2, 70):
            r = math.hypot((x-87.5)/48, (y-35.5)/34)
            if r > 1:
                continue
            if .78 < r < .89:
                g.box(x, x, y, y, 13, 18, OAK_DARK if r < .8 else OAK)
            g.box(x, x, y, y, 19 if r > .97 else 18, 22, OAK_DARK if y > 37 else OAK)
            if r < .985:
                c = RUSSET if r > .944 and y < 36 else (119, 68, 34) if y % 13 == 4 else OAK
                g.set(x, y, 23, grain(c, x, y))


def roast(g):
    for x in range(42, 70):
        for y in range(15, 36):
            r = math.hypot((x-55.5)/14, (y-25)/10.5)
            if r <= 1:
                g.box(x, x, y, y, 24 + int(r > .7), 26 + int(r > .8), WHITE if r > .77 else NICKEL)
    # A tapered joint with the cut turned towards the near left corner of the plate.
    for x in range(43, 69):
        for y in range(16, 36):
            for z in range(27, 44):
                u, v = x-51, y-24
                length, side = .85*u+.53*v, .85*v-.53*u
                radius = 7.7 - .014*(length-3)**2 - .28*max(0, length-9)
                d = math.hypot(side, z-33+.15*length)
                if d > radius or length < 0:
                    continue
                c = (240, 117, 5) if z > 36 else (203, 92, 0) if z > 31 else (132, 58, 0)
                if 6 < length < 7 or 10 < length < 11:
                    c = (182, 73, 0)
                if length < 1.1:
                    c = (245, 109, 99) if z > 31 else RED
                    if d < 4.8:
                        c = (255, 153, 154)
                    if d < 2:
                        c = WHITE
                g.set(x, y, z, c)


def table_light(g):
    cx, cy = 88, 22
    for z, r in ((24, 6), (25, 7), (26, 7), (27, 6), (28, 5), (42, 6), (43, 7), (44, 6), (45, 5), (46, 3)):
        cylinder(g, cx, cy, r, z, z, lambda x, y, h: SILVER if x < 86 and h in (26, 43, 46) else STEEL if x < 89 else IRON)
    for sx in (-4, 4):
        for sy in (-4, 4):
            cylinder(g, cx+sx, cy+sy, 1.2, 27, 43, STEEL if sx < 0 else IRON)
    for z in range(29, 42):
        r = 4.0 - .29*max(0, z-33)
        cylinder(g, cx+(z-29)//8, cy, r, z, z,
                 lambda x, y, h: FIRE[3] if abs(x-cx) < 2 and h < 39 else FIRE[2 if h > 32 else 1 if h > 29 else 0])
        for x in range(-5, 6):
            for y in range(-5, 6):
                if 4.45 <= math.hypot(x, y) < 5.45:
                    g.set(cx+x, cy+y, z, (255, 237, 177, 52))
    for x in range(-5, 6):
        for z in range(45, 56):
            if 3.5 <= math.hypot(x, z-50) <= 5.1:
                g.box(cx+x, cx+x, cy+abs(x)//2, cy+abs(x)//2+1, z, z, SILVER if x < -2 or z == 55 else IRON)


def build_table_set():
    g = RgbGrid(176, 100, 56, glow=FIRE)
    for cx in (24, 152):
        log_seat(g, cx)
    round_table(g)
    roast(g)
    table_light(g)
    return g


def grain(c, along, across):
    if h3(along // 21, across, 3) < .31:
        return tuple(v * 93 // 100 for v in c)
    return c


def bed_frame(g):
    for x in (4, 75):
        for y in (5, 75):
            cylinder(g, x, y, lambda z: 3.4 if z in (0, 1, 6) else 2.7, 0, 9, OAK_DARK)
        cylinder(g, x, 75, 2.8, 8, 42, lambda u, y, z: GOLD if u == x-1 else PEACH if u <= x else HONEY)
        for z in (17, 39):
            cylinder(g, x, 75, 3.4, z, z+1, HONEY)
        ball(g, x, 75, 44, 3.5, lambda u, y, z: GLINT if u < x and z > 44 else PEACH if z > 42 else HONEY)
    rounded(g, 2, 77, 2, 76, 4, 11, 2, lambda x, y, z: grain(OAK, max(x, y), z))
    rounded(g, 1, 78, 1, 77, 3, 5, 1, (131, 122, 114))
    for x in range(5, 75):
        arch = round(35 + 8 * math.sin(math.pi * (x-4) / 71) ** .45)
        g.box(x, x, 74, 76, 11, arch-2, lambda u, y, z: grain(HONEY if z > 24 else OAK, u, z))
        for y in range(72, 79):
            for z in range(arch-3, arch+3):
                if (y-75)**2 + (z-arch)**2 <= 8:
                    g.set(x, y, z, GLINT if z == arch+2 else GOLD if z >= arch else PEACH)


def pillow(g):
    for x in range(23, 57):
        for y in range(46, 69):
            u, v = (x-39.5)/17, (y-57)/11.5
            edge = abs(u)**5 + abs(v)**5
            if edge > 1:
                continue
            loft = (1-edge)**.55
            top = round(27 + 8*loft - 1.8*math.exp(-((v+.28)*5)**2))
            g.box(x, x, y, y, 24-round(3*loft), top, DEEP)
            g.set(x, y, 26, RED)
            c = RED if edge > .46 or -.45 < v < -.19 else SCARLET
            if (u+.12)**2 + 5*(v-.27)**2 < .33 or abs(u-.48) < .14 and .04 < v < .24:
                c = ROSE
            g.set(x, y, top, grain(c, x, y))


def blanket(g):
    for x in range(80):
        for y in range(46):
            edge = min(x, 79-x, y)
            t = (x-39.5)/(1.0+.009*(45-y))
            wave = math.sin(.48*t+.7*math.sin(y*.12)) + .45*math.cos(.23*t+y*.09)
            fold = wave*(1-y/70)
            if edge == 0 and fold < -.4:
                continue
            top = round(24 + 1.65*fold - .30*max(0, 5-edge)**2)
            hem = round(3 + 1.6*wave + .7*math.cos((x+y)*.7))
            low = hem if edge < 4 else 16
            for z in range(low, top+1):
                c = DEEP if fold > -.45 else WINE
                if z >= top-1 or z > 15:
                    c = SCARLET if fold > .54 else RED if fold > -.52 else DEEP
                    if fold > .81 and z == top and x < 49:
                        c = ROSE
                elif z == hem or z == hem+2:
                    c = WINE
                g.set(x, y, z, grain(c, y+z, x))


def build_bed():
    g = RgbGrid(80, 80, 48)
    bed_frame(g)
    rounded(g, 2, 77, 3, 72, 11, 22, 4, lambda x, y, z: ICE if z >= 21 else SKY if z == 17 else BLUE)
    g.erase(0, 79, 0, 40, 16, 22)
    blanket(g)
    for x in range(80):
        top = round(27 - .22*max(0, 6-min(x, 79-x))**2 + math.sin(.1*x))
        for y in range(37, 51):
            lip = top - round(((y-44)/3)**2)
            g.box(x, x, y, y, 15, lip, SKY if y == 37 else ICE)
            g.set(x, y, lip, WHITE if y > 38 and 3 < x < 76 else ICE)
    for x in (5, 49):
        rounded(g, x, x+25, 50, 67, 21, 28, 4, lambda u, y, z: WHITE if z >= 27 else (185, 186, 233))
    pillow(g)
    return g


def build_nightstand():
    g = RgbGrid(48, 32, 28)
    for x in (2, 41):
        for y in (4, 26):
            for z in range(24):
                inset = int(z < 9)
                rounded(g, x+inset, x+4, y, y+4-inset, z, z, 1,
                        lambda u, v, h: grain(OAK_DARK if h < 2 else OAK if u < x+3 else (112, 62, 33), h, u+v))
        rounded(g, x, x+4, 6, 28, 14, 23, 1, OAK_DARK)
        rounded(g, x-1, x+5, 8, 24, 16, 22, 1, lambda u, v, z: grain(OAK, v, z))
    g.box(6, 41, 5, 29, 14, 23, OAK_DARK)
    g.box(7, 40, 30, 30, 16, 21, lambda x, y, z: grain(OAK, x, z))
    g.box(5, 42, 3, 4, 14, 23, COAL)
    rounded(g, 8, 39, 3, 4, 15, 22, 1, lambda x, y, z: RUSSET if z == 22 else grain(OAK, x, z))
    rounded(g, 10, 37, 2, 3, 16, 20, 1, lambda x, y, z: grain((117, 63, 31), x, z))
    for x in (16, 31):
        ball(g, x, 2, 19, 1.8, BRASS)
        g.box(x, x, 0, 2, 18, 19, LEMON)
    for x in range(16, 32):
        z = round(16+3*((x-23.5)/7.5)**2)
        g.box(x, x, 0, 1, z, z+1, LEMON if x < 24 else AMBER)
        g.set(x, 0, z+1, GLINT if 19 <= x <= 23 else LEMON)
    rounded(g, 0, 47, 3, 31, 23, 27, 2,
            lambda x, y, z: OAK_DARK if z == 23 else RUSSET if z == 26 else grain(OAK, x, y if z == 27 else z))
    return g


MODELS = [
    ("cabin_bed.vox", build_bed),
    ("cabin_table_set.vox", build_table_set),
    ("cabin_bath.vox", build_bath),
    ("cabin_stove.vox", build_stove),
    ("cabin_nightstand.vox", build_nightstand),
]


def main():
    for name, fn in MODELS:
        sx, sy, sz, data, pal = fn().done()
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data, pal)
        print(f"wrote {name}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
