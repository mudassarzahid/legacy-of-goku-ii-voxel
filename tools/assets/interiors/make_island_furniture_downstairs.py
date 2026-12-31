#!/usr/bin/env python3
"""Kame House downstairs. Coordinates run east, north and up from the floor."""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from home_shapes import rounded, cylinder  # noqa: E402
from voxlib import RgbGrid, set_vox, write_vox  # noqa: E402

MODELS = os.path.join("assets", "models", "interiors")


# ---------------------------------------------------------------------------
GREEN, LEAF, PINE, LIME = (32, 158, 63), (23, 196, 44), (8, 100, 25), (30, 238, 35)


def microwave(g):
    rounded(g, 0, 31, 185, 207, 34, 55, 3,
            lambda x, y, z: GREEN if z >= 53 else LEAF if z > 36 else PINE)
    for y in range(188, 205, 4):
        g.box(2, 11, y, y+1, 54, 54, PINE)
        g.erase(2, 11, y, y+1, 55, 55)
    rounded(g, 0, 31, 182, 186, 34, 51, 2, LIME)
    rounded(g, 2, 23, 181, 184, 36, 49, 2, GREY)
    g.erase(4, 21, 181, 192, 38, 47)
    g.box(4, 21, 193, 193, 38, 47, STEEL)
    cylinder(g, 12, 187, 5, 38, 38, PEARL)
    g.box(4, 21, 181, 181, 38, 47, (17, 26, 34, 130))
    for z in (39, 45):
        rounded(g, 26, 29, 180, 181, z, z+3, 1, lambda x, y, z: WHITE if x < 28 else PINE)


def coffee_pot(g):
    def chrome(x, y, z):
        return WHITE if x in (11, 12) else PEARL if x < 16 else TIN if x < 20 else STEEL

    cylinder(g, 15, 151, lambda z: 7.7 if z in (34, 48) else 7, 34, 48, chrome)
    cylinder(g, 15, 151, lambda z: 9-(z-49)*1.3, 49, 53,
             lambda x, y, z: BLACK if y < 162 else GRAPHITE)
    cylinder(g, 15, 151, 3, 54, 55, BLACK)
    rounded(g, 21, 29, 149, 153, 36, 48, 2, GRAPHITE)
    g.erase(23, 26, 149, 153, 39, 45)
    for t in range(7):
        cylinder(g, 10-t, 151, 2.5, 40+t, 45+t, chrome)


def spoon(g):
    # A shallow spoon with a polished edge, lying diagonally.
    for i in range(13):
        g.box(21+i, 23+i, 132+i, 134+i, 34, 34, STEEL)
        g.set(22+i, 133+i, 35, GREY)
    cylinder(g, 35, 147, 4, 34, 35, TIN)
    cylinder(g, 35, 147, 4, 36, 36,
             lambda x, y, z: PEARL if math.hypot(x-35, y-147) > 3 else None)


def stove(g):
    rounded(g, 0, 45, 80, 127, 30, 33, 2, GREEN)
    rounded(g, 0, 5, 80, 127, 34, 41, 2, lambda x, y, z: LEAF if z > 39 else PINE)
    for y in (94, 114):
        for x in (16, 34):
            cylinder(g, x, y, 7.5, 34, 34, PINE)
            for u in range(-7, 8):
                for v in range(-7, 8):
                    r = math.hypot(u, v)
                    if 3.3 < r <= 7:
                        g.set(x+u, y+v, 35, PEARL if u+v < -2 else GREY if r > 5 else STEEL)
                    elif r < 3.4:
                        g.set(x+u, y+v, 34, GREEN)
    rounded(g, 38, 42, 80, 127, 4, 29, 2, GREEN)
    rounded(g, 42, 43, 82, 125, 6, 23, 1, PINE)
    g.box(19, 42, 86, 121, 8, 19, GRAPHITE)
    g.erase(20, 42, 87, 120, 9, 18)
    for y in range(88, 121, 4):
        g.box(19, 38, y, y, 12, 12, GREY)
    g.box(38, 38, 87, 120, 12, 12, GREY)
    g.box(43, 43, 86, 121, 8, 19, (31, 51, 55, 121))
    for y in (85, 120):
        g.box(44, 44, y, y+2, 21, 22, STEEL)
    rounded(g, 45, 45, 85, 122, 21, 22, 1, PEARL)
    for y in (88, 98, 109, 119):
        rounded(g, 42, 44, y-2, y+2, 25, 29, 2, GRAPHITE)
        g.box(44, 44, y, y, 27, 29, WHITE)


def sink(g):
    rounded(g, 10, 38, 11, 74, 30, 34, 2, GREY)
    for cy in (27, 58):
        rounded(g, 12, 36, cy-14, cy+14, 21, 36, 4, TIN)
        rounded(g, 12, 36, cy-14, cy+14, 22, 39, 4, None)
        cylinder(g, 24, cy, 5, 22, 22, GREY)
        cylinder(g, 24, cy, 3, 22, 22, GRAPHITE)
    for y in range(46, 71):
        for x in range(13, 36):
            ripple = math.sin(x*.48+y*.65) + math.cos(y*.94-x*.17)
            g.set(x, y, 30, (10, 145, 153) if ripple < .5 else (0, 179, 185))
            g.set(x, y, 31, (136, 248, 251, 114) if ripple > 1.5 else (11, 193, 202, 68))
    for y in (33, 52):
        cylinder(g, 5, y, 3.6, 34, 36, TIN)
        cylinder(g, 5, y, 2.5, 37, 39, PEARL)
        g.box(3, 7, y, y+1, 40, 40, STEEL)
    cylinder(g, 5, 43, 3, 34, 37, STEEL)
    cylinder(g, 5, 43, 2, 38, 47, GREY)
    rounded(g, 3, 23, 41, 45, 46, 50, 2, lambda x, y, z: PEARL if z > 48 else TIN)
    cylinder(g, 21, 43, 2, 43, 46, GREY)


def build_kame_kitchen():
    g = RgbGrid(46, 208, 56)
    rounded(g, 2, 37, 2, 205, 0, 4, 2, STEEL)
    g.box(1, 39, 1, 206, 5, 29, GREY)
    for y in (0, 40, 128, 168):
        rounded(g, 40, 42, y+1, y+39, 5, 29, 2, MILK)
        g.box(43, 43, y+4, y+36, 8, 26, PEARL)
        g.box(43, 43, y+5, y+35, 9, 25, MILK)
        v = y + (33 if y in (0, 128) else 7)
        for z in (16, 24):
            g.box(44, 44, v, v+1, z, z, STEEL)
        g.box(45, 45, v, v+1, 16, 24, GREY)
    rounded(g, 0, 45, 0, 207, 30, 33, 2, lambda x, y, z: MILK if z == 33 and x < 44 else PEARL)
    microwave(g)
    coffee_pot(g)
    spoon(g)
    stove(g)
    sink(g)
    return g.done()



def build_kame_fridge():
    g = RgbGrid(44, 32, 76)
    rounded(g, 3, 40, 8, 28, 0, 5, 2, STEEL)
    rounded(g, 0, 43, 10, 30, 3, 75, 4,
            lambda x, y, z: GREY if z == 75 and x < 35 else TIN if z == 75 else PEARL if z > 72 else MILK)
    for x in range(6, 39, 4):
        g.box(x, x+1, 31, 31, 9, 68, STEEL)
    for z in (10, 38, 66):
        g.box(5, 39, 31, 31, z, z+1, TIN)
    rounded(g, 1, 42, 6, 12, 38, 43, 2, GRAPHITE)
    for low, high, handle in ((3, 39, 19), (42, 75, 50)):
        rounded(g, 1, 42, 8, 12, low, high, 2, GRAPHITE)
        rounded(g, 0, 43, 4, 9, low, high, 3,
                lambda x, y, z: GREY if z == high else PEARL if z <= low+1 else MILK if y > 4 else WHITE)
        for z in (low+4, high-6):
            cylinder(g, 42, 10, 1.5, z, z+3, GREY)
        for z in (handle, handle+9):
            rounded(g, 3, 7, 1, 4, z, z+2, 1, TAN)
        rounded(g, 3, 7, 0, 2, handle, handle+11, 2,
                lambda x, y, z: (214, 137, 83) if x <= 5 else (165, 91, 48))
    return g.done()



# Two runs of six, with three more seats joining the corners.
WINE, OXBLOOD, RUBY = (84, 5, 14), (137, 4, 13), (191, 6, 12)
RED, SCARLET, CORAL, PINK = (231, 6, 9), (247, 25, 27), (255, 87, 90), (255, 152, 149)


def sofa_back(g, x0, x1, y0, y1):
    def leather(x, y, z):
        end = min(x-x0, x1-x, y-y0, y1-y)
        if z >= 34:
            return PINK if z >= 36 and end >= 3 else CORAL if end >= 1 else SCARLET
        if z == 31 or z == 10:
            return SCARLET
        if z < 9 or min(x-x0, x1-x) == 0 and min(y-y0, y1-y) == 0:
            return OXBLOOD
        return RUBY if z < 16 else RED

    rounded(g, x0, x1, y0, y1, 5, 37, 6, leather)


def sofa_section(g, x, y, west, north, south):
    for u in (8, 23):
        for v in (8, 23):
            cylinder(g, x+u, y+v, lambda z: 2.6 if z < 2 else 3.3, 0, 5, WINE)
    rounded(g, x+1, x+30, y+1, y+30, 4, 14, 4,
            lambda x, y, z: WINE if z < 6 else OXBLOOD if z < 9 or z == 14 else RUBY)
    left = x + (10 if west else 0)
    front = y + (10 if south else 0)
    rear = y + (21 if north else 31)

    def seat(u, v, z):
        edge = min(u-left, x+31-u, v-front, rear-v)
        if z < 16:
            return OXBLOOD if z < 15 else RUBY
        if z == 17:
            return SCARLET
        if z >= 21 and edge == 3:
            return (255, 58, 60)
        return RED if z < 21 else SCARLET

    rounded(g, left, x+31, front, rear, 13, 22, 5, seat)
    if west:
        sofa_back(g, x, x+11, y, y+31)
    if north or south:
        v = y+20 if north else y
        sofa_back(g, x, x+31, v, v+11)


def build_kame_sofa():
    g = RgbGrid(192, 160, 38)
    # A continuous rail keeps daylight out of the cracks between seats.
    rounded(g, 2, 29, 2, 157, 3, 15, 5, OXBLOOD)
    for v in (0, 128):
        rounded(g, 2, 189, v+2, v+29, 3, 15, 5, OXBLOOD)
    for y in range(0, 160, 32):
        for x in range(0, 192 if y in (0, 128) else 32, 32):
            sofa_section(g, x, y, x == 0, y == 128, y == 0)
    return g.done()



OAK, SAND, TAN, WALNUT = (166, 132, 108), (206, 173, 147), (135, 101, 80), (88, 59, 45)


def timber(base, length, across):
    t = (length + across*13)//29
    delta = (t*5+across*17+across**2) % 9 - 4
    return tuple(c+delta for c in base)


def build_kame_table():
    g = RgbGrid(108, 60, 26)
    for x in (2, 100):
        for y in (2, 52):
            rounded(g, x, x+5, y, y+5, 0, 20, 2,
                    lambda u, v, z: WALNUT if z < 2 else SAND if u == x+1 and v == y else timber(OAK, z, u+v))
            g.box(x, x+5, y, y+5, 2, 2, TAN)
    for y in (2, 54):
        g.box(3, 104, y, y+3, 14, 20,
              lambda x, y, z: TAN if z == 14 else SAND if z == 18 else timber(OAK, x, z))
    for x in (2, 102):
        g.box(x, x+3, 5, 54, 14, 20,
              lambda x, y, z: TAN if z == 14 else SAND if z == 18 else timber(OAK, y, z))
    rounded(g, 0, 107, 0, 59, 20, 25, 2,
            lambda x, y, z: SAND if z == 21 else OAK if z < 23 else (68, 51, 45))

    def top(x, y, z):
        edge = min(x, 107-x, y, 59-y)
        if edge <= 1:
            return (128, 103, 83) if x < 2 or y < 2 else (59, 47, 42)
        # Opposite corners catch the light and shade of the painted bevel.
        if x + y < 31 and y in (4, 8, 15, 21) and (x+2*y) % 12 < 5:
            return (136, 108, 86)
        if x + y > 138 and y in (45, 50, 55) and (x+y) % 10 < 6:
            return (62, 49, 43)
        return timber((95, 73, 64), x, y)

    g.box(1, 106, 1, 58, 25, 25, top)
    return g.done()



WHITE, MILK, PEARL, GREY = (249, 249, 249), (231, 231, 233), (203, 203, 206), (161, 161, 165)
TIN, STEEL, GRAPHITE, BLACK = (131, 132, 134), (86, 88, 91), (49, 50, 54), (23, 24, 28)


def media_console(g):
    rounded(g, 5, 28, 4, 147, 0, 4, 2, STEEL)
    rounded(g, 2, 30, 1, 150, 4, 7, 2, PEARL)
    rounded(g, 0, 31, 0, 151, 28, 31, 2, lambda x, y, z: WHITE if z >= 30 else MILK)
    g.box(27, 30, 1, 150, 8, 27, GREY)
    for y in (1, 42, 106, 147):
        g.box(2, 27, y, y+3, 8, 27, MILK)
    g.box(4, 26, 46, 105, 17, 18, PEARL)
    for y, pull in ((2, 37), (107, 113)):
        rounded(g, 2, 5, y, y+42, 8, 27, 2, MILK)
        g.box(1, 1, pull, pull+1, 15, 21, TIN)
        g.box(0, 0, pull, pull+1, 16, 20, PEARL)


def picture_tube(g):
    # The phosphor sits just behind a curved, one-voxel glass face.
    for y in range(50, 95):
        for z in range(42, 70):
            u, v = abs(y-72), abs(z-55.5)
            if max(u-16, 0)**2 + max(v-8, 0)**2 > 36:
                continue
            x = 1 + int(1.7*(u/22)**2 + 1.4*(v/14)**2)
            shade = (70, 111, 143) if z < 47 or u > 20 else (110, 168, 201) if z < 57 else (151, 200, 219)
            g.erase(0, x-1, y, y, z, z)
            g.box(x+1, 5, y, y, z, z, shade)
            shine = y-z in range(22, 27) or y-z == 19
            g.set(x, y, z, (239, 251, 255, 125) if shine else (155, 219, 251, 52))


def build_kame_tv():
    g = RgbGrid(32, 152, 76)
    media_console(g)
    rounded(g, 4, 26, 48, 103, 32, 35, 2, GRAPHITE)
    rounded(g, 3, 18, 44, 107, 36, 75, 4, lambda x, y, z: GREY if z > 72 else TIN if z > 41 else STEEL)
    for x in range(17, 32):
        t = min(9, x-17)
        g.box(x, x, 45+t, 106-t, 37+t//2, 74-t, lambda x, y, z: GREY if z >= 74-t else STEEL)
    for y in (44, 106):
        for z in range(48, 63, 4):
            g.box(8, 16, y, y+1, z, z+1, GRAPHITE)
            g.erase(8, 16, 44 if y == 44 else 107, 44 if y == 44 else 107, z, z+1)
    for z in range(46, 63, 4):
        g.box(30, 30, 58, 93, z, z+1, BLACK)
        g.erase(31, 31, 58, 93, z, z+1)
    rounded(g, 1, 6, 44, 107, 36, 75, 3, GREY)
    rounded(g, 0, 5, 47, 97, 39, 72, 3, GRAPHITE)
    g.box(0, 4, 50, 94, 42, 69, GRAPHITE)
    for y in range(47, 105):
        for x in range(5, 16):
            if (y + 2*x) % 42 in (0, 1, 2, 5):
                g.set(x, y, 75, PEARL)
    picture_tube(g)
    for z in range(51, 69, 2):
        g.box(1, 1, 99, 104, z, z, GRAPHITE)
    for z in (44, 47):
        g.box(0, 0, 100, 103, z, z+1, PEARL)
    g.box(0, 0, 101, 102, 40, 41, RED)
    # The set sits south of centre so its raised lid projects over the middle of the stand.
    for z in range(32, 76):
        for x in range(32):
            row = [g.get(x, y, z) for y in range(44, 108)]
            for y in range(32, 108):
                g.set(x, y, z, row[round((y-39)*63/49)] if 39 <= y <= 88 else None)
    return g.done()



# 6. Terracotta Potted Tropical Plant (furniture_potted_plant.vox)
#    replaces sprite 4135bb1e784ab7af (32x32, bottom-right of Kame House & others)
#    SX=28, SY=28, SZ=30
# ---------------------------------------------------------------------------
def build_potted_plant():
    sx, sy, sz = 28, 28, 30
    data = bytearray(sx * sy * sz)
    pal = [
        # 1..4: Warm terracotta clay pot
        (224, 152, 102),  # 1: pot_hi
        (190, 118, 72),   # 2: pot_main
        (146, 82, 46),    # 3: pot_shade
        (96, 52, 28),     # 4: pot_dark
        # 5..6: Rich dark potting soil
        (78, 52, 34),     # 5: soil_mid
        (52, 34, 22),     # 6: soil_dark
        # 7..11: Lush tropical green palm/fern fronds
        (86, 248, 86),    # 7: leaf_hi
        (46, 214, 62),    # 8: leaf_bright
        (28, 170, 44),    # 9: leaf_main
        (16, 126, 28),    # 10: leaf_shade
        (10, 86, 18),     # 11: leaf_deep
    ]
    cx, cy = 13.5, 13.5

    # Tapered terracotta pot (z 0..10) + rolled rim (z 9..11) + soil bed (z 9)
    for z in range(0, 12):
        r = 5.0 + (z / 10.0) * 2.4
        if z in (9, 10, 11):
            r = 8.0 if z == 10 else 7.6
        for y in range(sy):
            for x in range(sx):
                d = math.hypot(x - cx, y - cy)
                if d > r:
                    continue
                if z >= 10 and d < r - 1.5:
                    if z == 10:
                        set_vox(data, sx, sy, sz, x, y, z, 5 if (x + y) % 2 == 0 else 6)
                    continue
                if z == 0:
                    c = 4
                else:
                    lit = (cx - x) * 0.6 + (cy - y) * 0.4
                    if lit > 2.8:
                        c = 1
                    elif lit > -0.5:
                        c = 2
                    elif lit > -3.5:
                        c = 3
                    else:
                        c = 4
                set_vox(data, sx, sy, sz, x, y, z, c)

    # Central woody/green stem crown (z 10..15)
    for z in range(10, 16):
        for y in range(12, 16):
            for x in range(12, 16):
                if math.hypot(x - cx, y - cy) <= 1.8:
                    set_vox(data, sx, sy, sz, x, y, z, 11 if z < 13 else 10)

    # 12 graceful arching tropical fronds radiating in 2 tiers (upper upright + lower drooping)
    fronds = [
        # (azimuth_deg, reach_r, peak_z, tip_z, width)
        # Upper tier (6 tall arching fronds)
        (15,  10.5, 28.0, 21.0, 2.3),
        (75,  10.0, 27.5, 20.5, 2.3),
        (135, 10.5, 28.5, 21.5, 2.3),
        (195, 10.0, 27.0, 20.0, 2.3),
        (255, 10.5, 28.0, 21.0, 2.3),
        (315, 10.0, 27.5, 20.5, 2.3),
        # Lower tier (6 fuller outward-arching fronds)
        (45,  12.5, 21.5, 12.5, 2.6),
        (105, 12.0, 21.0, 12.0, 2.6),
        (165, 12.5, 22.0, 13.0, 2.6),
        (225, 12.0, 21.0, 12.5, 2.6),
        (285, 12.5, 21.5, 12.0, 2.6),
        (345, 12.0, 21.0, 13.0, 2.6),
    ]

    for deg, reach, peak_z, tip_z, half_w in fronds:
        a = math.radians(deg)
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        steps = 28
        for i in range(steps + 1):
            t = i / float(steps)
            r = 1.0 + t * reach
            # Parabolic arch from stem (z=12) up to peak_z at t=0.45, then drooping to tip_z
            if t < 0.45:
                u = t / 0.45
                fz = 12.0 + (peak_z - 12.0) * (1.0 - (1.0 - u) ** 2)
            else:
                u = (t - 0.45) / 0.55
                fz = peak_z - (peak_z - tip_z) * (u * u)
            # Taper width at stem and pointed tip
            w = half_w * math.sin(t * math.pi) ** 0.7
            n_lat = int(math.ceil(w))
            for lat in range(-n_lat, n_lat + 1):
                if abs(lat) > w + 0.25:
                    continue
                # Slight V-cup along leaf blade
                vx = int(round(cx + ux * r + px * lat))
                vy = int(round(cy + uy * r + py * lat))
                vz = int(round(fz - abs(lat) * 0.25))
                if not (0 <= vx < sx and 0 <= vy < sy and 0 <= vz < sz):
                    continue
                # Bright sun-kissed tips & upper blades, deeper green near center
                if t > 0.72 and abs(lat) <= 1:
                    c = 7
                elif fz > 22.0 or (t > 0.45 and lat <= 0):
                    c = 8
                elif t > 0.25:
                    c = 9
                else:
                    c = 10 if abs(lat) <= 1 else 11
                set_vox(data, sx, sy, sz, vx, vy, vz, c)

    return sx, sy, sz, data, pal


def main():
    models = [
        ("furniture_kame_kitchen.vox", build_kame_kitchen),
        ("furniture_kame_fridge.vox", build_kame_fridge),
        ("furniture_kame_sofa.vox", build_kame_sofa),
        ("furniture_kame_table.vox", build_kame_table),
        ("furniture_kame_tv.vox", build_kame_tv),
        ("furniture_potted_plant.vox", build_potted_plant),
    ]
    for name, builder in models:
        path = os.path.join(MODELS, name)
        sx, sy, sz, data, pal = builder()
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
