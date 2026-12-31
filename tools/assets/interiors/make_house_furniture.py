#!/usr/bin/env python3
"""Generate shared house furniture models (furniture_*.vox) in assets/models/interiors/.

Run from the repository root:
  python3 tools/assets/interiors/make_house_furniture.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from home_shapes import rounded, cylinder, ball  # noqa: E402
from voxlib import RgbGrid, h2, set_vox, write_vox  # noqa: E402


def draw_slatted_chair(data, sx, sy, sz, ox, oy, oz, facing, pal_map):
    """Stamp a 14x13x21 slatted oak chair; `facing` ('N','S','E','W') is the sitter's view."""
    cw, cd = 14, 13
    d_wood, m_wood, l_wood, hi_wood = pal_map

    def put(cx, cy, cz, c):
        if facing == "N":
            wx, wy = ox + cx, oy + cy
        elif facing == "S":
            wx, wy = ox + (cw - 1 - cx), oy + (cd - 1 - cy)
        elif facing == "E":
            wx, wy = ox + cy, oy + (cw - 1 - cx)
        else:  # 'W'
            wx, wy = ox + (cd - 1 - cy), oy + cx
        set_vox(data, sx, sy, sz, wx, wy, oz + cz, c)

    # Four tapered corner legs (cz 0..8)
    for lx in (1, cw - 2):
        for ly in (1, cd - 2):
            for z in range(0, 9):
                c = d_wood if (z < 2 or lx == 1) else m_wood
                put(lx, ly, z, c)
                # Slightly thicker upper leg near seat
                if z >= 5:
                    put(lx + (1 if lx == 1 else -1), ly, z, m_wood if lx > 1 else d_wood)
    # Side & back rung stretchers (cz 3)
    for x in range(2, cw - 2):
        put(x, 1, 3, d_wood)
        put(x, cd - 2, 3, d_wood)
    for y in range(2, cd - 2):
        put(1, y, 3, d_wood)
        put(cw - 2, y, 3, m_wood)

    # Seat apron & beveled seat plank (cz 8..10)
    for y in range(1, cd - 1):
        for x in range(1, cw - 1):
            put(x, y, 8, d_wood if (x in (1, cw - 2) or y in (1, cd - 2)) else m_wood)
    for y in range(0, cd):
        for x in range(0, cw):
            if (x in (0, cw - 1)) and (y in (0, cd - 1)):
                continue
            on_edge = x in (0, cw - 1) or y in (0, cd - 1)
            c = m_wood if on_edge else (hi_wood if (y >= cd - 3 or x % 4 == 2) else l_wood)
            put(x, y, 9, m_wood if on_edge else l_wood)
            put(x, y, 10, c)

    # Two upright back stiles (cz 11..20, cy 0..2)
    for sx_pos in (1, cw - 2):
        for z in range(11, 21):
            for dy in (0, 1):
                c = d_wood if (sx_pos == 1 or dy == 0) else l_wood
                if z == 20:
                    c = hi_wood
                put(sx_pos, dy, z, c)
                put(sx_pos + (1 if sx_pos == 1 else -1), dy, z, m_wood if dy == 0 else l_wood)

    # Curved top crest rail (cz 18..20) & lower rail (cz 12)
    for x in range(1, cw - 1):
        for z in (18, 19, 20):
            c = hi_wood if z == 20 else (l_wood if z == 19 else m_wood)
            put(x, 0, z, d_wood if z == 18 else m_wood)
            put(x, 1, z, c)
        put(x, 1, 12, m_wood)

    # Three vertical decorative backrest slats (cz 12..18)
    for slat_x in (4, 6, 7, 9):
        if slat_x == 7:
            continue
        for dx in (0, 1) if slat_x == 6 else (0,):
            for z in range(12, 18):
                put(slat_x + dx, 1, z, hi_wood if z >= 16 else l_wood)
                put(slat_x + dx, 0, z, m_wood)


# ---------------------------------------------------------------------------
# 1. Slatted Oak Desk / Dining Chair (furniture_chair_wood.vox)
#    Sprite 5592d49c658971b7 (Gohan's bedroom chair & any room reusing it)
# ---------------------------------------------------------------------------
def build_chair_wood():
    sx, sy, sz = 16, 15, 22
    data = bytearray(sx * sy * sz)
    pal = [
        (106, 49, 16),    # 1: GBA deep oak shadow
        (148, 98, 41),    # 2: GBA mid oak wood
        (205, 131, 98),   # 3: GBA warm oak light
        (222, 172, 98),   # 4: GBA honey oak highlight
    ]
    draw_slatted_chair(data, sx, sy, sz, 1, 1, 0, "N", (1, 2, 3, 4))
    return sx, sy, sz, data, pal


# ---------------------------------------------------------------------------
WALNUT, COCOA, BISCUIT, BLUSH = (98, 74, 65), (131, 106, 82), (164, 131, 106), (213, 163, 132)
INK, PAPER = (51, 49, 52), (243, 244, 241)


def desk_hutch(g):
    for left, right, top in ((8, 34, 56), (39, 73, 63)):
        g.box(left, right, 32, 34, 34, top, WALNUT)
        for x in (left, right-3):
            g.box(x, x+3, 19, 32, 34, top, COCOA)
        rounded(g, left, right, 18, 34, top-3, top, 2, BISCUIT)
    rounded(g, 14, 29, 21, 31, 34, 40, 1, (115, 36, 138))
    g.box(14, 29, 20, 20, 36, 39, (191, 55, 190))
    g.box(15, 28, 22, 30, 40, 40, (199, 101, 190))
    for i, color in enumerate(((112, 52, 164), (66, 94, 103), (48, 113, 55), (155, 140, 66), (70, 127, 53))):
        x = 44+5*i
        h = 18+(i*3)%5
        for z in range(h):
            u = x+(z//6 if i >= 3 else 0)
            g.box(u, u+4, 21+i%2, 31, z+34, z+34, color)
            if z in (4, h-4):
                g.box(u+1, u+3, 21+i%2, 21+i%2, z+34, z+34, BISCUIT)
        g.box(u+1, u+3, 23, 30, 33+h, 33+h, CREAM)


def desk_lamp(g):
    cylinder(g, 21, 26, 6, 57, 58, GOLD)
    cylinder(g, 21, 26, 2, 59, 70, GOLD)
    ball(g, 21, 26, 67, 4, CREAM)
    for z in range(64, 80):
        r = 9.5 * math.sqrt(1-((z-64)/16)**2)
        cylinder(g, 21, 26, r, z, z,
                 lambda x, y, z: (136, 223, 123) if x < 20 and y < 24 else (103, 207, 108) if z < 77 else (42, 136, 82))
        if z < 76:
            for y in range(16, 36):
                for x in range(11, 31):
                    if 4 < math.hypot(x-21, y-26) < r-2:
                        g.set(x, y, z, None)


def build_desk_study():
    g = RgbGrid(80, 36, 80)
    g.box(3, 75, 30, 34, 6, 30, WALNUT)
    rounded(g, 2, 7, 3, 34, 0, 30, 2, lambda x, y, z: grain(COCOA, z, y))
    g.box(46, 77, 4, 34, 0, 29, WALNUT)
    for z in (2, 11, 20):
        rounded(g, 48, 75, 2, 5, z, z+7, 2, COCOA)
        g.box(50, 73, 1, 1, z+1, z+6, BISCUIT)
        g.box(51, 53, 0, 0, z+2, z+5, CREAM)
    g.box(7, 45, 4, 32, 26, 29, COCOA)
    rounded(g, 0, 79, 0, 35, 29, 33, 2, lambda x, y, z: grain(BLUSH, x, y) if z > 30 else BISCUIT)
    desk_hutch(g)
    desk_lamp(g)
    rounded(g, 45, 56, 22, 30, 64, 74, 2, (94, 95, 98))
    g.box(47, 54, 21, 21, 66, 72, (182, 221, 231))
    g.box(50, 50, 20, 20, 69, 71, INK)
    g.box(51, 53, 20, 20, 69, 69, INK)
    cylinder(g, 64, 26, 4, 64, 78, PAPER)
    cylinder(g, 64, 26, 2.8, 78, 78, SILVER)
    for z in range(69, 78):
        for x in range(62, 67):
            g.erase(x, x, 24, 28, z, z)
    g.box(9, 70, 17, 18, 34, 36, BISCUIT)
    for x in (48, 57):
        g.box(x, x+7, 6, 15, 34, 34, PAPER)
    for i in range(12):
        g.box(51+i, 52+i, 14-i, 15-i, 35, 35, INK if i < 2 else COCOA)
    rounded(g, 68, 73, 11, 15, 34, 36, 1, SILVER)
    return g.done()



BED_WOOD = [(100, 54, 28), (149, 83, 47), (190, 115, 74), (226, 161, 117), (249, 203, 151)]
BED_STEEL = [(50, 50, 57), (92, 92, 98), (127, 127, 134), (161, 161, 165), (207, 207, 210)]


def headboard(g, modern):
    c = BED_STEEL if modern else BED_WOOD
    for x in (4, 69):
        for y in (5, 71):
            g.box(x, x+6, y, y+5, 0, 7, c[1])
            g.box(x, x+6, y, y+5, 2, 3, c[2])
    g.box(3, 76, 4, 75, 5, 10, c[2])
    g.box(3, 76, 4, 75, 6, 6, c[1])
    for x in range(80):
        edge = min(x, 79-x)
        top = 31 - (max(0, 3-edge) if modern else round(5*((x-39.5)/39)**2))
        g.box(x, x, 75, 79, 5, top-1, c[3])
        g.box(x, x, 74, 79, top-2, top, c[2])
        g.box(x, x, 74, 78, top, top, c[4])
        if modern:
            if edge in (19, 20):
                g.box(x, x, 74, 75, 11, 29, c[2])
        else:
            arch = top-5-max(0, 9-edge)**2//3
            if edge >= 6:
                g.box(x, x, 74, 74, arch-2, arch, c[1])
                g.set(x, 74, arch+1, c[4])
            else:
                g.box(x, x, 73, 79, 0, 27, c[2])
                g.box(x, x, 73, 78, 28, 29, c[4])
                if edge in (1, 2):
                    g.box(x, x, 73, 73, 4, 26, c[3])
    if modern:
        for x in (4, 60):
            g.box(x, x+15, 73, 74, 18, 27, c[4])
            g.box(x+2, x+13, 73, 73, 20, 25, c[1])
            for i in (3, 8):
                g.box(x+i, x+i+3, 73, 73, 22, 24, c[0])
        g.box(28, 51, 74, 74, 23, 28, c[1])
        for x in (30, 36, 44):
            g.box(x, x+3, 74, 74, 25, 26, c[4])


def bedding(g, green):
    quilt = ([(0, 99, 0), (0, 131, 0), (0, 157, 0), (0, 185, 0), (0, 210, 0), (16, 236, 10)]
             if green else [(0, 82, 172), (32, 98, 172), (32, 98, 221),
                            (24, 139, 247), (32, 164, 230), (32, 210, 255)])
    sheet = [(128, 164, 219), (189, 191, 226), (202, 232, 249), (255, 255, 255)]
    g.box(2, 77, 3, 73, 11, 16, sheet[1])
    for x in range(80):
        edge = min(x, 79-x)
        roll = max(0, 7-edge)**2//10
        end = 43 - roll + round(math.sin(x/12))
        for y in range(74):
            if y > end:
                z = 17-roll
                g.box(x, x, y, y, 10, z, sheet[1 if edge < 5 else 3])
                if y < end+7:
                    g.box(x, x, y, y, z, z+3, sheet[2 if y == end+1 or edge < 4 else 3])
                    g.set(x, y, z, sheet[0])
                continue
            # The long gathers fan out towards the foot. Each crest carries over the hem.
            wave = math.sin((x-40)/(2.9-y*.019) + .36*math.sin(y*.19))
            front = round(1.3*(1-wave))
            if y < front:
                continue
            rise = math.cos((y - .008*(x-40)**2)*.39)
            fold = wave if green else rise
            z = 18-roll+round(1.2*fold) - max(0, 6+front-y)**2//8
            shade = (3 if green else 4) + round(fold*.94)
            hem = y < front+3 or edge < 3
            lo = 1+round(1-wave) if hem else 10
            g.box(x, x, y, y, lo, z, quilt[max(0, 1+round(wave))])
            if not hem:
                g.set(x, y, z, quilt[max(1, shade-roll//2)])
            else:
                g.set(x, y, lo, quilt[0])
    # A piped cushion, plump in the middle and pinched at its four corners.
    for x in range(19, 61):
        for y in range(50, 74):
            u, v = (x-39.5)/20.5, (y-61.5)/12
            r = u**4+v**4
            if r > 1:
                continue
            loft = round(7*math.sqrt(1-r))
            g.box(x, x, y, y, 18, 21+loft, sheet[2])
            g.set(x, y, 21, sheet[3])
            if r < .65:
                g.box(x, x, y, y, 22, 21+loft, quilt[2])
                g.set(x, y, 21+loft, quilt[3+int(v > -.25)+int(v > .33)])


def build_bed(style):
    g = RgbGrid(80, 80, 32)
    headboard(g, style == "modern")
    bedding(g, style == "green")
    return g


def build_bed_at_wall(style):
    """The same bed where the picture has a straight wall behind it: that takes a tile of its
    length, and what shows over the mattress is a headboard as much higher."""
    head, shorter, taller, waist = 73, 16, 16, 14
    bed, g = build_bed(style), RgbGrid(80, 80 - shorter, 32 + taller)
    frame = set(BED_WOOD + BED_STEEL)
    for x in range(80):
        for z in range(32):
            for y in range(head + 1 - shorter):
                c = bed.get(x, round(y * head / (head - shorter)), z)
                if c and not (y == head - shorter and c in frame):
                    g.set(x, y, z, c)
            for y in range(head, 80):
                c = bed.get(x, y, z)
                if not c or c not in frame:
                    continue
                g.set(x, y - shorter, z + (taller if z > waist else 0), c)
                if z == waist:
                    g.box(x, x, y - shorter, y - shorter, z, z + taller, c)
    return g


# 5. Oak nightstand with teal lamp and alarm clock (furniture_nightstand.vox).
def build_nightstand():
    g = RgbGrid(48, 24, 64)
    rounded(g, 3, 44, 5, 21, 0, 3, 2, DARK)
    g.box(2, 45, 5, 22, 3, 26, lambda x, y, z: grain(DARK, y, z))
    for z in (4, 15):
        rounded(g, 3, 44, 3, 6, z, z+9, 2, OAK)
        g.box(5, 42, 2, 2, z+2, z+7, lambda x, y, z: grain(OAK, x, z))
        for x in (18, 28):
            g.box(x, x+1, 0, 2, z+5, z+7, GOLD)
        g.box(18, 29, 0, 0, z+4, z+5, GOLD)
    rounded(g, 0, 47, 1, 23, 26, 29, 2, lambda x, y, z: grain(RUST, x, y) if z == 29 else OAK)
    rounded(g, 1, 19, 3, 15, 30, 39, 2, lambda x, y, z: BISCUIT if z > 37 else WALNUT)
    rounded(g, 3, 17, 2, 3, 31, 37, 1, INK)
    for x in (5, 8, 12, 15):
        g.box(x, x, 2, 2, 33, 35, (134, 56, 45))
    g.box(5, 15, 6, 8, 40, 40, BLUSH)
    cylinder(g, 33, 12, lambda z: 5+2.6*math.cos((z-35)*.27), 30, 44,
             lambda x, y, z: CREAM if x < 32 else TAN)
    cylinder(g, 33, 12, 2, 43, 62, GOLD)
    ball(g, 33, 12, 49, 4, CREAM)
    for z in range(43, 64):
        r = 11.9-(z-43)*.19
        for y in range(24):
            for x in range(21, 46):
                if r-1.6 < math.hypot(x-33, y-12) <= r or z == 63 and math.hypot(x-33, y-12) < r:
                    g.set(x, y, z, (117, 244, 255) if x < 29 and y < 10 else
                          (32, 199, 249) if x < 36 and z > 44 else (30, 151, 218))
    return g.done()



# 6. Tall carved oak double-door wardrobe (furniture_wardrobe.vox).
def wardrobe_door(g, left):
    taupe, light, pearl = (131, 106, 82), (164, 131, 106), (205, 172, 148)
    x = 5 if left else 33
    rounded(g, x, x+25, 4, 8, 8, 78, 2, lambda x, y, z: grain(OAK, z, x))
    g.box(x+3, x+22, 3, 3, 12, 74, (44, 37, 32))
    for u in range(18):
        v = u if left else 17-u
        for z in range(15, 73):
            arch = 68 - max(0, 12-v)
            radius = math.hypot(v-8, z-33)
            color = taupe
            if v < 3 or z <= 17 or v > 16 or abs(z-arch) < 2:
                color = pearl
            elif 6 < radius < 10:
                color = light if z >= 28 else DARK
            elif z > arch:
                color = light if z < arch+5 else DARK
            g.box(x+4+u, x+4+u, 1 if color in (pearl, light) else 2, 3, z, z, color)
    for z in (16, 66):
        cylinder(g, x if left else x+25, 6, 1.7, z, z+6, DARK)


def build_wardrobe():
    g = RgbGrid(64, 40, 92)
    for x in (2, 54):
        for y in (4, 30):
            rounded(g, x, x+7, y, y+7, 0, 8, 2, DARK)
        rounded(g, x, x+7, 5, 37, 6, 81, 2, lambda x, y, z: grain(OAK, z, x+y))
        g.box(x, x+7, 9, 33, 12, 74, lambda x, y, z: grain(DARK, z, y))
    g.box(5, 58, 8, 36, 7, 80, SHADE)
    for x in (6, 33):
        g.box(x, x+24, 37, 37, 9, 78, lambda x, y, z: grain(OAK, z, x))
    rounded(g, 1, 62, 3, 38, 4, 8, 2, OAK)
    for left in (True, False):
        wardrobe_door(g, left)
    rounded(g, 0, 63, 1, 39, 79, 84, 2, lambda x, y, z: RUST if z == 84 else OAK)
    rounded(g, 2, 61, 4, 37, 84, 86, 2, lambda x, y, z: grain((187, 105, 42), x, y))
    for x in range(20, 44):
        top = 91-round((x-31.5)**2/14)
        g.box(x, x, 0, 5, 79, top, lambda x, y, z: RUST if z >= top-1 else DARK if z < 82 else OAK)
    return g.done()



# 7. Long oak dresser with potted plant and toiletries (furniture_dresser_plant.vox).
SHADE, DARK, OAK, RUST, TAN = (63, 31, 16), (98, 57, 32), (139, 82, 41), (201, 127, 78), (230, 171, 130)
GOLD, CREAM, SILVER = (229, 179, 68), (255, 227, 186), (174, 178, 182)


def grain(color, along, across):
    d = int(10*h2((along+across*5)//26, across, 17))-5
    return tuple(c+d for c in color)


def plant(g):
    cylinder(g, 15, 74, lambda z: 6+(z-32)*.27, 32, 42,
             lambda x, y, z: CREAM if x < 15 else TAN)
    cylinder(g, 15, 74, 10, 42, 44, CREAM)
    cylinder(g, 15, 74, 8, 44, 44, DARK)
    cylinder(g, 15, 74, 2, 45, 54, (51, 126, 14))
    for i in range(13):
        angle = i*2.4
        reach = 14 if i < 8 else 9
        for t in range(21):
            u = t/20
            x = 15 + reach*u*math.cos(angle)
            y = 74 + reach*u*math.sin(angle)
            z = 47 + (8 if i < 8 else 12)*math.sin(u*2.7)
            w = round(3.2*math.sin(u*math.pi))
            for v in range(-w, w+1):
                leaf = (176, 240, 114) if abs(v) <= 1 else (63, 194, 19) if v < 0 else (0, 152, 15)
                ball(g, round(x-v*math.sin(angle)), round(y+v*math.cos(angle)), round(z)-abs(v)//2, 1, leaf)


def build_dresser_plant():
    g = RgbGrid(32, 96, 60)
    rounded(g, 2, 28, 4, 93, 0, 4, 2, DARK)
    g.box(1, 25, 4, 94, 4, 27, lambda x, y, z: grain(DARK, y, z))
    for y in (5, 35, 65):
        rounded(g, 26, 28, y, y+28, 5, 26, 2, RUST)
        g.box(29, 29, y+2, y+26, 7, 24, DARK)
        g.box(29, 29, y+4, y+24, 9, 22, lambda x, y, z: grain(OAK, y, z))
        ball(g, 30, y+14, 19, 1.7, GOLD)
    for inset, color in enumerate((DARK, OAK, RUST, DARK, OAK)):
        edge = 2+2*inset
        g.erase(edge, 30-edge, 2, 3, edge+1, 29-edge)
        g.box(edge, 30-edge, 2+inset%2, 4, edge+1, 29-edge, color)
    g.box(9, 21, 0, 1, 15, 16, SHADE)
    for x in (9, 20):
        g.box(x, x+1, 0, 2, 12, 15, SHADE)
    rounded(g, 0, 31, 0, 95, 27, 31, 2,
            lambda x, y, z: DARK if z < 29 else TAN if x < 2 else grain(RUST, y, x))
    plant(g)
    cylinder(g, 9, 37, 4, 32, 43, lambda x, y, z: (20, 145, 251) if x < 9 else (0, 62, 148))
    cylinder(g, 9, 37, 3, 44, 46, (25, 108, 217))
    cylinder(g, 19, 32, 5, 32, 42, lambda x, y, z: SILVER if x < 18 else (118, 119, 122))
    cylinder(g, 19, 32, 4, 42, 42, SHADE)
    for dx, color in ((-2, (168, 115, 241)), (2, (8, 193, 184))):
        cylinder(g, 19+dx, 32, 1.6, 43, 48+dx, SILVER)
        cylinder(g, 19+dx, 32, 2, 48+dx, 51+dx, color)
    return g.done()



# 8. Pink upholstered parlor armchair (furniture_chair_pink.vox).
PLUM, ROSE, PINK, ORCHID = (122, 0, 57), (177, 24, 98), (207, 32, 123), (230, 98, 230)


def build_chair_pink():
    # Build facing south, then turn the back towards the alcove wall.
    seat = RgbGrid(32, 32, 56)
    for x in (3, 28):
        for y in (3, 28):
            cylinder(seat, x, y, lambda z: 2+math.cos(z*.7)*.6, 0, 18,
                     lambda x, y, z: DARK if z < 3 else OAK)
        cylinder(seat, x, 5, 2, 20, 32, OAK)
        rounded(seat, x-2, x+2, 3, 29, 30, 34, 2, lambda x, y, z: RUST if z == 34 else OAK)
        cylinder(seat, x, 27, 2, 19, 40, DARK)
    rounded(seat, 0, 31, 1, 30, 16, 20, 2, OAK)
    rounded(seat, 3, 28, 0, 26, 20, 26, 4,
            lambda x, y, z: PLUM if z == 20 else ORCHID if z in (23, 26) else PINK)
    for x in range(5, 27):
        for y in range(3, 24):
            r = ((x-15.5)/11)**2+((y-13)/11)**2
            if r < 1:
                seat.set(x, y, 27, ORCHID if y < 12 else PINK)
    for z in range(22, 56):
        for x in range(32):
            r = ((x-15.5)/15.5)**2+((z-38.5)/17)**2
            if r > 1:
                continue
            seat.box(x, x, 25, 30, z, z, RUST if r < .85 else OAK)
            if r < .67:
                tuft = min(math.hypot(x-u, z-v) for u, v in ((11, 42), (20, 42), (15, 33)))
                y = 24-round(5*(.67-r)) + (2 if tuft < 2 else 0)
                color = PLUM if tuft < 2.7 else ORCHID if z > 39 and x < 23 else PINK
                seat.box(x, x, y, 26, z, z, color)
                seat.set(x, 31, z, ROSE)
    g = RgbGrid(44, 44, 56)
    for x in range(44):
        for y in range(44):
            u = round(15.5+.56*(x-21.5)+.829*(y-21.5))
            v = round(15.5-.829*(x-21.5)+.56*(y-21.5))
            for z in range(56):
                g.set(x, y, z, seat.get(u, v, z))
    return g.done()



# 9. Striped round pedestal table (furniture_table_round.vox).
def build_table_round():
    g = RgbGrid(48, 44, 34)
    wine, lilac, pale = (81, 10, 47), (207, 159, 207), (238, 213, 252)
    for i in range(3):
        a = math.pi*(.5+2*i/3)
        for t in range(15):
            x = 23.5+math.cos(a)*t
            y = 21.5+math.sin(a)*t
            ball(g, x, y, 2+6*math.cos(t*.112), 2.6, PLUM if t < 12 else wine)
    cylinder(g, 23.5, 21.5, lambda z: 5+1.6*math.cos((z-6)*.52), 4, 27,
             lambda x, y, z: ROSE if x < 22 else PLUM)
    for z in range(26, 34):
        r = 24 - (2 if z == 26 else 1 if z in (27, 33) else 0)
        for x in range(48):
            u = abs(x-23.5)
            for y in range(44):
                if math.hypot(u, (y-21.5)*1.09) > r:
                    continue
                color = wine if z < 29 else (157, 17, 74) if z == 30 else PLUM
                if z >= 32:
                    if u < 2:
                        color = pale
                    elif u < 6 or 11 <= u < 15:
                        color = lilac
                    elif x%7 == 0:
                        color = (133, 5, 62)
                g.set(x, y, z, color)
    return g.done()



# 10. Oak dining table and four slatted chairs (furniture_dining_set.vox).
def dining_chair(g, cx, cy, dx, dy):
    # Local y points into the table. The two rear legs run up past the seat.
    chair = RgbGrid(32, 28, 44)
    for x in (0, 28):
        for y in (0, 24):
            rounded(chair, x, x+3, y, y+3, 0, 43 if y == 0 else 17, 2,
                    lambda x, y, z: DARK if z < 2 else grain(RUST, z, x))
        chair.box(x+1, x+2, 4, 23, 7, 8, OAK)
    rounded(chair, 0, 31, 1, 27, 15, 19, 2, lambda x, y, z: grain(RUST, y, x) if z == 19 else OAK)
    for x in (6, 14, 22):
        rounded(chair, x, x+3, 1, 3, 19, 40, 1, lambda x, y, z: TAN if x%8 == 6 else RUST)
    rounded(chair, 1, 30, 0, 4, 38, 43, 2, lambda x, y, z: TAN if z == 43 else RUST if z > 40 else OAK)
    for z in range(44):
        for y in range(28):
            for x in range(32):
                color = chair.get(x, y, z)
                if color:
                    g.set(cx+dy*(x-16)+dx*y, cy-dx*(x-16)+dy*y, z, color)


def plank(x, y, z, start):
    if z < 33 or x == start:
        return OAK
    base = TAN if x == start+1 or h2(y//13, x, 12) > .91 else RUST
    return grain(base, y, x)


def build_dining_set():
    g = RgbGrid(112, 136, 44)
    for x in (20, 84):
        for y in (27, 101):
            rounded(g, x, x+7, y, y+7, 0, 29, 2,
                    lambda x, y, z: DARK if z < 3 or z == 22 else grain(OAK, z, x+y))
        g.box(x+2, x+5, 28, 107, 24, 28, OAK)
    for y in (28, 104):
        g.box(23, 88, y, y+3, 24, 28, OAK)
    g.box(17, 94, 24, 111, 28, 31, DARK)
    for x in range(16, 96, 16):
        rounded(g, x, x+15, 23, 112, 29, 33, 2,
                lambda u, v, z: plank(u, v, z, x))
    dining_chair(g, 56, 0, 0, 1)
    dining_chair(g, 55, 135, 0, -1)
    dining_chair(g, 0, 67, 1, 0)
    dining_chair(g, 111, 68, -1, 0)
    return g.done()



# 11. Carved buffet sideboard with pitcher and roast (furniture_sideboard_feast.vox).
def pitcher(g):
    def glaze(x, y, z):
        if z >= 50 and x < 26 or x < 18 and y < 68:
            return (255, 249, 159)
        return (255, 193, 81) if x < 25 else (227, 139, 43) if x < 30 else (176, 88, 14)

    for z in range(30, 52):
        r = 6+4*math.sin(math.pi*(z-30)/18) if z < 48 else 7
        cylinder(g, 23, 68, r, z, z, glaze)
        if z > 33:
            for x in range(14, 33):
                for y in range(59, 78):
                    if math.hypot(x-23, y-68) < r-2:
                        g.set(x, y, z, None)
    for i in range(24):
        a = i*math.pi/23
        ball(g, 30+7*math.sin(a), 68, 43+6*math.cos(a), 1.8, glaze)
    rounded(g, 13, 17, 66, 70, 49, 51, 1, glaze)


def roast(g):
    for x in range(5, 42):
        for y in range(25, 50):
            r = ((x-23)/18)**2 + ((y-37)/12)**2
            if r <= 1:
                g.box(x, x, y, y, 30 if r < .7 else 32, 34 if r > .72 else 33, INK if r < .88 else SLATE)
    for i in range(5):
        cx = 12+i*5
        for y in range(28, 47):
            for x in range(cx-4, cx+5):
                f = 1 - ((x-cx-(y-37)*.23)/3.3)**2 - ((y-37)/9)**2
                if f < 0:
                    continue
                top = 35+round((9-abs(2-i)*2)*math.sqrt(f))
                g.box(x, x, y, y, 34, top, (189, 83, 112))
                g.set(x, y, top, (248, 157, 181) if x < cx else (228, 123, 151))


def build_sideboard_feast():
    g = RgbGrid(48, 88, 52)
    for x in (4, 37):
        for y in (3, 78):
            rounded(g, x, x+6, y, y+6, 0, 27, 2, lambda x, y, z: grain(OAK, z, x+y))
    g.box(6, 42, 4, 83, 18, 26, DARK)
    for x in range(8, 40):
        drop = round(14*(abs(x-23.5)/16)**2)
        g.box(x, x, 3, 6, 18-drop, 24, lambda x, y, z: OAK if z > 19-drop else DARK)
    for y in (6, 32, 58):
        rounded(g, 3, 6, y, y+23, 17, 25, 2, OAK)
        g.box(2, 2, y+2, y+21, 19, 23, RUST)
        g.box(0, 1, y+9, y+14, 20, 21, GOLD)
    rounded(g, 0, 47, 0, 87, 25, 29, 2,
            lambda x, y, z: DARK if z < 27 else OAK if x in (0, 15, 31, 47) else grain(RUST, y, x))
    pitcher(g)
    roast(g)
    return g.done()



STEEL, SLATE, ENAMEL = (119, 119, 128), (77, 77, 84), (255, 247, 239)


def kitchen_range(g):
    g.box(3, 125, 6, 32, 0, 25, DARK)
    rounded(g, 1, 126, 4, 33, 22, 28, 2, (127, 3, 5))
    rounded(g, 0, 127, 1, 34, 29, 32, 2, ENAMEL)
    for x in (13, 39):
        rounded(g, x-12, x+12, 3, 6, 2, 20, 2, PAPER)
        g.box(x-10, x+10, 2, 2, 5, 14, ENAMEL)
        for u in (-6, 6):
            g.box(x+u, x+u+1, 1, 3, 15, 17, STEEL)
            rounded(g, x+u-2, x+u+2, 1, 4, 23, 27, 2, SILVER)
            g.set(x+u, 1, 26, INK)
        g.box(x-7, x+8, 0, 0, 15, 17, SLATE)
        cylinder(g, x, 12, 9.5, 33, 33, SILVER)
        cylinder(g, x, 12, 7, 34, 34, INK)
        for u in range(-6, 7):
            for v in range(-6, 7):
                if 4 < math.hypot(u, v) < 5.5 or u == 0 or v == 0:
                    g.set(x+u, 12+v, 35, SLATE)
    for x in (55, 79, 103):
        rounded(g, x, x+21, 3, 6, 2, 21, 2, BISCUIT)
        g.box(x+2, x+19, 2, 2, 4, 19, lambda x, y, z: grain(BLUSH, z, x))
        ball(g, x+16, 1, 12, 1.7, DARK)
    rounded(g, 63, 117, 4, 22, 24, 33, 3, SILVER)
    rounded(g, 65, 115, 6, 20, 25, 39, 3, STEEL)
    rounded(g, 65, 115, 6, 20, 26, 40, 3, None)
    cylinder(g, 90, 13, 3, 26, 26, SLATE)


def dish_cupboard(g):
    lilac, sky, cyan = (129, 106, 170), (154, 224, 252), (95, 173, 221)
    g.box(58, 126, 31, 34, 40, 80, sky)
    for x in (58, 91, 124):
        g.box(x, x+2, 17, 31, 40, 80, ENAMEL)
    for z in (40, 53, 66, 79):
        g.box(58, 126, 17, 31, z, z+1, PAPER)
    for x in (61, 94):
        for z in (42, 55, 68):
            g.box(x, x+1, 17, 18, z, z+10, lilac)
            g.box(x, x+29, 17, 18, z+9, z+10, lilac)
            for u in (x+10, x+21):
                cylinder(g, u, 25, lambda h: 4+(h-z)*.2, z, z+6, cyan if u%2 else PAPER)
                cylinder(g, u, 25, 4, z+6, z+6, sky)
            g.box(x+2, x+29, 18, 18, z, z+8,
                  lambda u, v, w: (239, 251, 255, 124) if (u-w)%24 in (2, 3, 4, 7) else (100, 220, 255, 90))


def kitchen_rack(g):
    g.box(3, 56, 27, 31, 71, 73, SLATE)
    for i, x in enumerate((8, 19, 30, 41)):
        g.box(x, x+1, 26, 27, 56, 71, INK)
        if i%2:
            ball(g, x, 26, 54, 3, STEEL)
        else:
            rounded(g, x-2, x+3, 25, 27, 51, 57, 1, SLATE)
    g.box(48, 51, 22, 27, 65, 72, INK)
    for x in range(-12, 13):
        for z in range(-12, 13):
            r = math.hypot(x, z)
            if r < 12:
                g.box(50+x, 50+x, 19 if r > 10 else 21, 25, 57+z, 57+z,
                      STEEL if r > 9 and x < -3 else INK if r > 7 else (41, 41, 46))
    for x, color in ((10, PAPER), (26, (202, 97, 154))):
        cylinder(g, x, 27, 5, 33, 39, color)
        cylinder(g, x, 27, 4, 40, 41, SILVER)
        cylinder(g, x, 27, 3, 42, 42, (107, 184, 224))
    cylinder(g, 44, 26, lambda z: 5+z-33, 33, 36, INK)
    cylinder(g, 44, 26, 7, 37, 37, STEEL)
    g.box(50, 58, 25, 27, 36, 37, INK)


def build_kitchen_unit():
    g = RgbGrid(128, 36, 88)
    g.box(1, 126, 32, 35, 0, 77, BLUSH)
    for x in (2, 55, 123):
        g.box(x, x+2, 35, 35, 1, 76, BISCUIT)
    g.box(1, 58, 31, 31, 42, 75, ENAMEL)
    kitchen_range(g)
    dish_cupboard(g)
    kitchen_rack(g)
    rounded(g, 0, 57, 19, 35, 74, 77, 2, (120, 190, 173))
    for z in range(78, 88):
        d = (z-78)//2
        g.box(2+d, 55-d, 20+d, 35, z, z,
              lambda x, y, z: (207, 240, 250) if 8 < x-d < 16+d else (118, 237, 199))
    return g.done()



def build_oval_mirror():
    g = RgbGrid(28, 8, 42)
    amber, copper, glint = (230, 114, 20), (155, 59, 15), (255, 236, 136)
    for z in range(7, 42):
        for x in range(28):
            r = math.hypot((x-13.5)/14, (z-24)/17.5)
            if r > 1:
                continue
            g.box(x, x, 5, 7, z, z, copper)
            if r > .72:
                shade = glint if x < 11 and z > 26 else GOLD if z > 23 or x > 17 else amber
                g.box(x, x, 1, 4, z, z, copper if r > .92 else amber)
                if .77 < r < .93:
                    g.set(x, 0, z, shade)
            else:
                g.set(x, 4, z, (88, 158, 247) if z-x > 10 else (164, 230, 255))
                g.set(x, 3, z, (244, 252, 255, 130) if z-x in (1, 4, 5, 6, 7, 8, 17) else (92, 176, 255, 52))
    cylinder(g, 13.5, 3.5, 3.5, 1, 9, lambda x, y, z: GOLD if z in (2, 6) else amber)
    ball(g, 13.5, 3.5, 3, 3.4, copper)
    rounded(g, 8, 19, 0, 7, 4, 7, 2, GOLD)
    g.box(11, 16, 0, 0, 5, 7, (124, 190, 245))
    return g.done()



def main():
    models = [
        ("assets/models/interiors/furniture_chair_wood.vox", build_chair_wood),
        ("assets/models/interiors/furniture_desk_study.vox", build_desk_study),
        ("assets/models/interiors/furniture_bed_wood.vox", lambda: build_bed_at_wall("wood").done()),
        ("assets/models/interiors/furniture_bed_modern.vox", lambda: build_bed("modern").done()),
        ("assets/models/interiors/furniture_bed_modern_wall.vox", lambda: build_bed_at_wall("modern").done()),
        ("assets/models/interiors/furniture_nightstand.vox", build_nightstand),
        ("assets/models/interiors/furniture_wardrobe.vox", build_wardrobe),
        ("assets/models/interiors/furniture_dresser_plant.vox", build_dresser_plant),
        ("assets/models/interiors/furniture_chair_pink.vox", build_chair_pink),
        ("assets/models/interiors/furniture_table_round.vox", build_table_round),
        ("assets/models/interiors/furniture_dining_set.vox", build_dining_set),
        ("assets/models/interiors/furniture_sideboard_feast.vox", build_sideboard_feast),
        ("assets/models/interiors/furniture_kitchen_unit.vox", build_kitchen_unit),
        ("assets/models/interiors/furniture_oval_mirror.vox", build_oval_mirror),
    ]
    for path, builder in models:
        sx, sy, sz, data, pal = builder()
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
