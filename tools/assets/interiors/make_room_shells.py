#!/usr/bin/env python3
"""Fittings of several interiors: the bars and door of a lift, a throne, a gallery, a sluice, doorways."""

import math
from math import hypot
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets/models/interiors'
CREAM, WHITE, GREY = (212, 206, 200), (243, 244, 246), (151, 147, 156)
DARK = (77, 73, 84)
WOOD, TRIM, OAK = (168, 89, 49), (95, 55, 33), (213, 132, 83)
BRASS, GOLD = (247, 179, 78), (198, 116, 44)


def cell_bars():
    """Three beams of light between a socket in the floor and one overhead, 8 px apart."""
    beam, core, haze = (0, 255, 49), (189, 255, 198), (0, 255, 49, 60)
    pale, grey, dark = (222, 222, 222), (160, 160, 160), (75, 82, 78)
    g = RgbGrid(42, 9, 80, glow=(beam, core, haze))
    for cx in (5, 21, 37):
        for z in range(6, 76):
            for x in range(cx-3, cx+4):
                for y in range(1, 8):
                    r = (x-cx)**2 + (y-4)**2
                    if r <= 9:
                        g.set(x, y, z, core if r <= 1 else beam if r <= 3 else haze if 7 < r else None)
        for z0, up in ((0, 1), (79, -1)):
            for k in range(8 if up > 0 else 5):
                r = (4.3, 4.3, 3.6, 3.6, 4.3, 4.6, 4.6, 4.6)[k] if up > 0 else (4.5, 4.5, 3.8, 3.4, 3.4)[k]
                for x in range(cx-4, cx+5):
                    for y in range(9):
                        d = ((x-cx)**2 + (y-4)**2)**0.5
                        if d <= r and not (up > 0 and k > 5 and (d < 3.2 or abs(x-cx) == abs(y-4))):
                            g.set(x, y, z0+up*k, dark if k == 2 else pale if x <= cx-1 else grey)
    return g


def cell():
    """The room behind the bars: a lit floor that runs off into the dark, seen through an arch."""
    from voxlib import h2
    line, joint, tile = (148, 206, 255), (0, 57, 123), (33, 99, 255)
    wall, edge = (193, 103, 255), (57, 0, 123)
    w, d, h = 66, 36, 82
    g = RgbGrid(w, d, h, glow=(wall,))

    def fade(c, t):
        return tuple(int(v*max(0.0, min(1.0, t))) for v in c)

    def floor(x, y, _):
        u, back = x-2, y
        t = 1.15-back/22 - (0.12 if h2(x//2, y//2) > 0.6 else 0) - abs(x-32.5)/110
        c = line if u % 32 < 2 or back % 32 < 2 else joint if u % 32 > 29 or back % 32 > 29 else tile
        return fade(c, round(t*7)/7)

    def dark(x, y, z):
        near = max(0.0, 1-((x-32.5)/30)**2-((z-40)/46)**2)
        return (0, 6+int(near*5)*8, 2)

    g.box(0, w-1, 0, d-1, 0, 0, floor)
    g.box(0, w-1, d-2, d-1, 1, h-1, dark)
    for x0 in (0, w-2):
        g.box(x0, x0+1, 3, d-3, 1, h-1, lambda x, y, z: fade((103, 46, 169), 0.9-y/30))
    g.box(0, w-1, 3, d-3, h-2, h-1, (6, 2, 14))
    for x in range(w):  # the upper corners of the arch, with the dark edge of the wall
        for z in range(h-22, h-2):
            u, v = 18-min(x, w-1-x), z-(h-22)
            r = (u*u+v*v)**0.5 if u > 0 and v > 0 else 0
            if r >= 18.5:
                g.box(x, x, 0, 2, z, z, wall if r >= 21.5 else edge)
    return g


def lift_door():
    g = RgbGrid(32, 4, 40)
    g.box(0, 31, 0, 3, 0, 39, (2, 107, 99))
    for z in (2, 21):
        g.box(2, 29, 0, 0, z, z+16, (26, 179, 144))
        for x in range(4, 28):
            for h in range(2, 15):
                i = (x-h//2) % 18
                color = WHITE if i < 2 else (137, 255, 170) if i < 7 else (32, 216, 92)
                g.set(x, 0, z+h, color)
    return g



def dining_chair(g, cx, cy, dx, dy):
    from make_westcity_house_furniture import streak

    def piece(u0, u1, v0, v1, bottom, top, color):
        x0, x1 = cx+dx*u0+dy*v0, cx+dx*u1+dy*v1
        y0, y1 = cy+dy*u0+dx*v0, cy+dy*u1+dx*v1
        g.box(min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), bottom, top, color)

    for v in (-14, 11):
        for u in (-12, 10):
            piece(u, u+3, v, v+3, 0, 16, TRIM)
        piece(10, 13, v, v+3, 17, 43, WOOD)
    piece(-13, 13, -14, 14, 16, 19, WOOD)
    for u in range(-12, 10):
        for v in range(-13, 14):
            seam = min(abs(v-6), abs(v+6))**2 + (u+2)**2
            c = TRIM if seam < 4 else OAK if seam < 10 else (186, 104, 49)
            piece(u, u, v, v, 20, 20+int(seam > 4), streak(c, u, v))
    piece(10, 13, -11, 11, 29, 42, lambda x, y, z: streak(WOOD, x+y, z))
    piece(9, 14, -15, 15, 42, 45, (211, 170, 135))
    for v in (-6, 5):
        piece(9, 9, v, v+2, 33, 37, OAK)


def dining_set():
    """Six chairs and diagonal satin stripes on the two opposite corners."""
    from home_shapes import rounded
    from make_westcity_house_furniture import streak

    g = RgbGrid(96, 224, 56)
    for x in (22, 68):
        for y in (35, 182):
            rounded(g, x, x+5, y, y+5, 0, 31, 1, lambda u, v, z: streak((109, 6, 46), z, u))
    rounded(g, 21, 74, 34, 189, 26, 33, 3, TRIM)
    for x in range(16, 80):
        for y in range(28, 196):
            corner = max(0, 26-x, x-69)+max(0, 38-y, y-185)
            if corner > 12:
                continue
            edge = min(x-16, 79-x, y-28, 195-y, 12-corner)
            w = abs(x-47.5)
            c = (119, 2, 48) if w < 17 else (164, 15, 64) if w < 21 else (198, 29, 64)
            if w < 18 and (y+int(w))%8 in (0, 1):
                c = (139, 13, 54)
            stripe = min(abs(x+y-k) for k in (69, 251))
            if stripe < 5 or 8 <= stripe < 10:
                c = (242, 210, 253) if stripe < 4 else (220, 159, 236)
            hem = 24+(x+y)//3%2 if edge < 2 else 32
            g.box(x, x, y, y, hem, 35, streak(c, y, x))
    for x, y, dx, dy in ((48, 15, 0, -1), (48, 208, 0, 1), (15, 80, -1, 0),
                         (15, 144, -1, 0), (80, 80, 1, 0), (80, 144, 1, 0)):
        dining_chair(g, x, y, dx, dy)
    return g


def gallery():
    # The two rooms share an opening. Continue the baseboard around
    # the cutaway instead of projecting the arch onto the divider.
    g = RgbGrid(32, 136, 48)
    for x in range(32):
        for y in range(104):
            color = GREY if x % 8 == 0 or y % 8 == 1 else CREAM
            g.box(x, x, y, y, 0, 3, color)
    g.box(0, 31, 0, 3, 3, 6, DARK)
    g.box(0, 31, 1, 2, 6, 6, GREY)
    # The dresser stands against a narrow pier north of the opening.
    g.box(0, 31, 66, 135, 0, 43, WHITE)
    for z in (4, 5, 40, 42):
        g.box(0, 31, 66, 135, z, z, GREY)
    g.box(0, 31, 66, 135, 43, 44, DARK)
    g.box(1, 30, 67, 134, 45, 45, GREY)
    return g


def throne():
    """The dark hall's 30 px chair. The back accounts for 34 of the 47 projected pixels."""
    from home_shapes import rounded

    black, steel, grey, pewter, silver, pearl, white = ((v,) * 3 for v in (0, 90, 123, 156, 189, 222, 255))
    blue = (0, 0, 123)
    leather = (62, 62, 70)  # black in the art, grey in the beam of light it always stands in
    g = RgbGrid(60, 28, 68)

    # The cushion sits just behind the white lip.
    rounded(g, 9, 50, 3, 24, 4, 10, 3,
            lambda x, y, z: steel if z < 5 else pearl if 6 <= z <= 8 and y < 5 else silver)
    rounded(g, 13, 46, 6, 21, 9, 13, 2.5, blue)

    for x in range(10, 50):
        u = abs(x - 29.5)
        shoulder = max(0, u - 10)
        crown = round(60 - .10 * shoulder**2 + math.sqrt(max(0, 36 - u*u)))
        inner = round(54 - .065 * shoulder**2)
        for z in range(6, crown + 1):
            # The dark back bows away from the sitter and leans towards the crest.
            y = 18 + z // 17 + round(2 * (1 - (u / 20)**2))
            if u < 16 and z < inner:
                g.box(x, x, y + 1, y + 3, z, z, leather)
                continue
            edge = min(19.5 - u, crown - z)
            bevel = int(edge == 0) + int(z == inner and u < 16)
            c = pearl if edge == 1 else silver if edge < 3 else grey
            if z >= inner:
                c = grey if z == inner else silver if edge < 2 else pewter
            if u < 6 and z > 55:
                r = math.hypot(u, z - 60)
                c = white if r < 4 else pearl if r < 5 else silver
                bevel -= int(r < 5)
            g.box(x, x, y - 2 + bevel, y + 4 - max(0, bevel), z, z, c)

    for side in (-1, 1):
        # The horns sweep out of the shoulders and narrow all the way to the tips.
        for z in range(55, 68):
            t = (z - 55) / 12
            cx = 29.5 + side * (13 + 8*t + t*t)
            radius = 4.4 - 3.35*t
            for y in range(17, 28):
                for x in range(round(cx)-5, round(cx)+6):
                    r = math.hypot((x-cx)*.82, y-22-4*t)
                    if r <= radius:
                        c = white if (x-cx)*side < 0 else pearl if y < 23+4*t else silver
                        g.set(x, y, z, c)

        # The upper ends of the rails swell where they meet the curved head.
        cx = round(29.5 + side * 18.5)
        rounded(g, cx-3, cx+3, 16, 24, 43, 52, 3,
                lambda x, y, z: grey if z < 46 else pearl if z > 49 else silver)

        for y in range(25):
            # Round the nose of each arm and draw its tail back into the upright.
            t = max(0, (y - 5) / 19)
            cx = 29.5 + side * (23 - 5*t)
            radius = 7 - 3.1*t
            cz = 14 + 5*t
            for x in range(round(cx)-8, round(cx)+9):
                u = (x-cx) * side
                for z in range(27):
                    r = math.sqrt(u*u + (z-cz)**2 + max(0, 5-y, y-20)**2)
                    if r <= radius:
                        c = steel if z < cz-4 else pewter if z < cz else silver
                        if z > cz+2:
                            c = white if abs(u) < 2 else pearl
                        if y < 2:
                            ring = math.hypot(u, z-cz)
                            c = grey if ring < 2.5 else silver if ring < 4 else pewter
                            if y == 0 and ring < 2.5:
                                continue
                        g.set(x, y, z, c)

        # The supports narrow to points below the rounded fronts.
        for z in range(12):
            for y in range(23):
                cx = 29.5 + side * (25 - .17*z - .26*y)
                for x in range(round(cx)-7, round(cx)+8):
                    u = (x-cx) * side
                    r = math.hypot(u, max(0, 4-y, y-18))
                    if r < 1.4 + .4*z and (y < 6 + z or z >= 5 or y > 16):
                        g.set(x, y, z, pearl if y < 5 and -2 < u < 2 else silver if u > 0 else grey)
    return g


def sluice_gate():
    """The barred arch in the wall below the floor's edge, out of which the channel runs."""
    brick, dark, lit = (139, 74, 33), (90, 49, 24), (164, 98, 49)
    rim_lit, rim_dark, iron = (255, 164, 98), (57, 41, 33), (28, 28, 28)
    g = RgbGrid(96, 14, 48)
    middle, centre, outer = 47.5, -1.0, 46.5  # a half circle on the water, as high as the channel is deep
    for x in range(96):
        for z in range(48):
            away = ((x-middle)**2 + (z-centre)**2)**0.5
            if away > outer:
                course = z // 8
                joint = z % 8 == 7 or (x + 12 * (course % 2)) % 24 == 0
                g.box(x, x, 2, 13, z, z, dark if joint else lit if z % 8 == 6 else brick)
            elif away > outer - 4:
                g.box(x, x, 0, 13, z, z, rim_lit if x < middle else rim_dark if away > outer - 2 else dark)
            elif away > outer - 12:
                stone = int((x - middle) / (z - centre) * 9 + 99) % 4  # the ring's own stones
                g.box(x, x, 1, 13, z, z, dark if stone == 0 else brick if x < middle else (115, 61, 29))
            else:
                g.box(x, x, 13, 13, z, z, (12, 10, 10))
                if x % 16 in (7, 8) or z in (17, 18):
                    g.box(x, x, 5, 6, z, z, iron)
    return g


def sluice_channel(tick):
    """The channel from the grate to the south wall: stone sides, and water a step above its bed."""
    from voxlib import h2
    w, d, deep, water, end = 48, 192, 32, 8, 8
    stone, joint, light, dark = (148, 148, 148), (98, 98, 98), (189, 189, 189), (3, 3, 4)
    teal, foam, streak = (0, 172, 172, 190), (230, 255, 246, 255), (82, 213, 197, 235)
    g = RgbGrid(w, d, deep)
    g.box(0, w-1, 0, d-1, 0, 0, lambda x, y, z: (24, 74, 78) if (x % 16 and y % 16) else (16, 53, 57))

    def side(x, y, z):
        if z == deep-1:
            return light
        if x in (0, w-1):
            return dark  # outside
        if z % 8 == 0 or (y + 8 * (z // 8 % 2)) % 16 == 0:
            return joint
        return (131, 123, 115) if h2(y // 3, z, 7) < 0.2 else stone

    g.box(0, 1, end, d-1, 0, deep-1, side)
    g.box(w-2, w-1, end, d-1, 0, deep-1, side)
    g.box(2, w-3, end, d-1, water, water, teal)
    # The south wall is cut away like the room's: its coping, and the dark below it.
    g.box(0, w-1, 0, end-1, 0, deep-2, dark)
    coping, seam = (230, 164, 131), (189, 115, 82)
    g.box(0, w-1, 0, end-1, deep-1, deep-1,
          lambda x, y, z: seam if x % 24 == 7 or y == 0 else (246, 180, 148) if h2(x, y, 3) < 0.3 else coping)
    # The current's streaks drift south and fade in and out.
    for n in range(46):
        x0, y0 = 4 + int(h2(n, 1) * 38), int(h2(n, 2) * d)
        phase = (n + tick) % 4
        for k in range((3, 6, 5, 2)[phase]):
            x, y = x0 + k, (y0 - 3 * tick - k) % d
            if 1 < x < w-2 and end < y < d-1:
                g.set(x, y, water, foam if phase in (1, 2) and k in (2, 3) and n % 3 == 0 else streak)
    return g


def side_wall(length, pillar):
    """The west wall of a castle cellar, cut away over a brick's height, with a round pillar in it. Half px."""
    from voxlib import h2
    top = ((230, 164, 131), (238, 180, 156), (222, 148, 106))
    brick, dark, lit = (139, 74, 33), (90, 49, 24), (164, 98, 49)
    wide, high, tall = 32, 34, 42
    g = RgbGrid(wide, length, tall)

    def stones(along, z):
        course = z // 9
        return dark if z % 9 == 8 or (along + 11 * (course % 2)) % 22 == 0 else lit if z % 9 == 7 else brick

    def coping(x, y):
        return top[int(h2(x // 2, y // 2) * 2.99)]

    for y in range(length):
        for x in range(8, 32):
            for z in range(high):
                if x >= 25 and z >= 5:
                    continue
                edge = z >= high - 6 and x < 26
                g.set(x, y, z, top[2] if edge and y % 16 == 0 else coping(x, y) if edge else stones(y, z))
    for y in range(max(0, pillar - 17), min(length, pillar + 17)):
        for x in range(wide):
            r = ((x - 15.5) ** 2 + (y - pillar + .5) ** 2) ** 0.5
            if r > 15.8:
                continue
            for z in range(tall):
                cap = z >= tall - 6
                if cap or r <= 14:
                    g.set(x, y, z, coping(x, y) if cap else stones(int(x + y), z))
    return g


def mirrored(g):
    m = RgbGrid(g.sx, g.sy, g.sz, glow=g.glow)
    for z in range(g.sz):
        for y in range(g.sy):
            for x in range(g.sx):
                m.set(g.sx - 1 - x, y, z, g.get(x, y, z))
    return m


def niche(deep, high, below=0):
    """A passage 32 px wide behind a doorway: walls that run off into the dark, black to whoever looks from outside."""
    from voxlib import h2
    g = RgbGrid(36, deep, below + high)
    black = (4, 4, 5)

    def wall(x, y, z):
        c = 126 - 9 * (h2(y // 2, z // 2) > 0.7) - 14 * ((z - below) % 16 == 15)
        return tuple(int(c * niche_light(y, deep)) for _ in range(3))

    for x0, x1, inner in ((0, 1, 1), (34, 35, 34)):
        g.box(x0, x1, 0, deep - 1, 0, below + high - 1, lambda x, y, z, i=inner: wall(x, y, z) if x == i else black)
    g.box(0, 35, deep - 2, deep - 1, 0, below + high - 1, black)
    g.box(0, 35, 0, deep - 1, below + high - 2, below + high - 1, black)
    return g


def niche_light(y, deep):
    return max(0.03, min(1.0, 1.12 - 1.15 * y / (deep - 6)))


def stairs(up):
    """Stone steps 3 px high and 5 deep, light treads over dark risers, up or down into the dark."""
    from voxlib import h2
    run, rise, count = 5, 3, 9
    deep, below = run * count + 3, 0 if up else rise * count + 2
    g = niche(deep, 50, below)
    for n in range(count):
        top = below + (rise * n + 2 if up else -rise * n - 1)
        light = niche_light(run * n * (1.25 if up else 1.05), deep)

        def paint(x, y, z, top=top, light=light, n=n):
            if z < top or (not up and y == run * n + run - 1):
                c = 88
            else:
                c = 214 - 40 * (h2(x // 2, y + 7 * n) > 0.55) - 5 * abs(x - 17.5) * (h2(x, y + n) > 0.4) / 2
            return (int(c * light),) * 3
        g.box(2, 33, run * n, run * n + run - 1, 0 if up else max(0, top - 5), top, paint)
    return g


def open_door():
    """The dark behind the round wall's doorway, its door swung in against the right-hand side."""
    from voxlib import h2
    deep = 42
    g = niche(deep, 50)
    blue, spot = (90, 172, 255), (24, 140, 255)
    g.box(2, 33, 0, deep - 3, 0, 0, lambda x, y, z: tuple(int(v * max(0.02, 1.0 - y / 14)) for v in (spot if h2(x // 4, y // 3) > 0.85 else blue)))
    face, light, edge, brass, iron = (206, 132, 82), (231, 165, 123), (99, 57, 33), (255, 181, 90), (123, 123, 123)
    for y in range(31):
        x = 31 - (y * 4 + 15) // 30
        for z in range(2, 48):
            panel = 4 < y < 26 and (5 < z < 23 or 26 < z < 45)
            rim = panel and (y in (5, 25) or z in (6, 22, 27, 44))
            c = edge if rim else light if y in (0, 30) else face
            for k in range(3):
                g.set(x + k, y, z, c if k < 2 else edge)
            if panel and not rim:
                g.set(x, y, z, None)
    for z in (9, 40):
        g.box(31, 33, 0, 1, z, z + 3, iron)
    g.box(25, 26, 27, 29, 23, 26, brass)
    return g


def daylight():
    """The way out of a cave into the day: a short bright tunnel under an arch, rock to whoever looks at it from outside."""
    from voxlib import h2, h3
    day, near = (255, 255, 222), (238, 230, 189)
    rock = ((99, 57, 33), (74, 41, 24), (132, 74, 41), (41, 41, 41))
    w, deep, high = 44, 36, 40
    g = RgbGrid(w, deep, high, glow=(day, near))
    for x in range(w):
        for z in range(high):
            u, v = abs(x - 21.5), z
            inside = u <= 14.5 and (v < 14 or hypot(u, (v - 14) * 1.05) <= 14.5)
            edge = 3 * (h2(x // 4, z // 4) - 0.5)
            if u > 20 + edge or hypot(u * 0.95, max(0, v - 14)) > 21.5 + edge:
                continue
            for y in range(deep):
                if inside and 0 < z and y < deep - 3:
                    continue
                lit = (inside and z == 0) or (u <= 16.5 and hypot(u, max(0, v - 14) * 1.05) <= 17) or (inside and y == deep - 3)
                g.set(x, y, z, (near if y < 3 else day) if lit and y > 0 else rock[int(h3(x // 3, y // 3, z // 3) * 3.99)])
    return g


def main():
    for name, grid in [('cell_bars', cell_bars()), ('cell', cell()),
                       ('lift_door', lift_door()), ('throne', throne()), ('gallery', gallery()),
                       ('gallery_dining', dining_set()), ('sluice_gate', sluice_gate()),
                       ('stairs_up', stairs(True)), ('stairs_down', stairs(False)), ('open_door', open_door()),
                       ('daylight', daylight()),
                       *((f'castle_{part}_{side}', wall if side == 'west' else mirrored(wall))
                         for part, wall in (('side', side_wall(144, 144 - 34)), ('corner', side_wall(84, 18)))
                         for side in ('west', 'east')),
                       *((f'sluice_channel_f{n}', sluice_channel(n)) for n in range(4))]:
        write_vox(str(ROOT / f'{name}.vox'), *grid.done())


if __name__ == '__main__':
    main()
