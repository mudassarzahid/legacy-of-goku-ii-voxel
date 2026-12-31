#!/usr/bin/env python3
"""The three fireboxes of the power house, also seen in the wasteland.

One voxel to an art pixel. x east, y north from the plinth lip, z up.
The pack pivot is eight pixels east of the centre firebox.
"""
import math
import os
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TOOLS, "lib"))
sys.path.insert(0, os.path.join(TOOLS, "interiors"))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, write_vox  # noqa: E402

OUT = os.path.join("assets", "models", "buildings")
BLACK, SOOT, IRON, GROOVE, STEEL, GREY, CASE, LIGHT, WHITE = (
    (v, v, v) for v in (8, 41, 65, 90, 123, 156, 189, 222, 251)
)
NEEDLE, LAMP_RED, LAMP_GREEN = (205, 0, 0), (255, 0, 0), (28, 255, 28)
FIRE = (
    (172, 74, 0), (205, 98, 0), (246, 115, 0), (255, 164, 24), (255, 213, 65)
)


def plinth(g):
    """The last blocked row narrows to sixteen tiles under the front lip."""
    for y in range(63):
        end = min(y, 62 - y)
        cut = round(10 - math.sqrt(100 - max(0, 9.5 - end) ** 2))
        for z in range(7):
            a = 32 if z == 0 and y < 8 else 24 + cut + int(z == 0)
            g.box(a, 191 - a, y, y, z, z, STEEL if z == 0 else LIGHT if z == 6 else GREY)
    rounded(g, 24, 167, 7, 62, 6, 31, 7, lambda x, y, z: LIGHT if x < 26 else CASE if z >= 30 else GREY)
    rounded(g, 26, 165, 6, 60, 29, 33, 2, CASE)


def slope(z):
    """Depth of the three folds of the pressed front."""
    if z <= 30:
        return 4
    if z <= 44:
        return z - 26
    return 18 + max(0, z - 54)


def casing(g):
    plinth(g)
    for z in range(6, 64):
        face = slope(z)
        rear = 56 if z < 44 else 49
        for x in range(32, 160):
            edge = min(x - 32, 159 - x)
            if (z > 42 and edge < 8) or (z > 55 and edge < 16):
                continue
            c = (172, 172, 172) if z < 30 or 44 < z < 49 else CASE
            if z in (30, 44, 54, 63):
                c = LIGHT
            if edge <= 2:
                c = LIGHT if x < 96 else STEEL
            g.box(x, x, face + max(0, 2 - edge), rear, z, z, c)
    # Continuous folded returns and a rolled seam around the rear cover.
    for cx in (56, 96, 136):
        rounded(g, cx - 16, cx + 15, 62, 63, 10, 27, 1, STEEL)
        rounded(g, cx - 15, cx + 14, 63, 64, 11, 26, 1, GREY)
        for z in range(14, 25, 3):
            g.erase(cx - 10, cx + 9, 64, 64, z, z)
            g.box(cx - 10, cx + 9, 63, 63, z, z, IRON)
            g.box(cx - 10, cx + 9, 65, 65, z + 1, z + 1, CASE)
    for x in (24, 167):
        side = x - 1 if x == 24 else x + 1
        for y in (22, 39):
            g.box(side, side, y, y + 14, 11, 26, STEEL)
            g.box(side, side, y + 1, y + 13, 12, 25, GREY)
            for u in (y + 2, y + 12):
                for z in (13, 24):
                    g.set(side, u, z, LIGHT)
    for z in (9, 29, 36, 41):
        rounded(g, 34, 157, 55, 57, z, z + 1, 1, GREY if z != 29 else STEEL)
    for x in (41, 71, 96, 123, 150):
        g.box(x, x + 1, 56, 57, 34, 41, GREY)
    for x in (45, 98):
        rounded(g, x, x + 20, 49, 50, 45, 60, 1, STEEL)
        rounded(g, x + 1, x + 19, 50, 51, 46, 59, 1, GREY)
        for u in (x + 2, x + 18):
            for z in (47, 58):
                g.set(u, 52, z, LIGHT)
    for x in (32, 159):
        for z in range(9, 29, 2):
            g.box(x, x, 5, 6, z, z, CASE if x == 32 else GREY)


def conduit(g, path):
    """A channel with a bright lip follows the bends of the front sheet."""
    for (x0, z0), (x1, z1) in zip(path, path[1:]):
        for z in range(min(z0, z1), max(z0, z1) + 1):
            y = slope(z)
            for x in range(min(x0, x1), max(x0, x1) + 1):
                g.box(x, x, y - 1, y, z, z, STEEL)
                if z0 == z1:
                    g.set(x, y - 1, z + 1, LIGHT)
                else:
                    g.box(x + 1, x + 1, y - 1, y, z, z, LIGHT)


def dial(g, cx):
    """A round gauge on the upright band; the pack hangs the game's own needle in it."""
    for u in range(-3, 4):
        for v in range(-3, 4):
            if abs(u) + abs(v) > 4:
                continue
            x, z = cx + u, 49 + v
            y = slope(z)
            if max(abs(u), abs(v)) == 3 or abs(u) + abs(v) == 4:
                g.box(x, x, y - 1, y, z, z, STEEL)
            else:
                g.set(x, y, z, GREY if v == -1 else LIGHT)
    g.set(cx, slope(49), 49, NEEDLE)
    g.set(cx + 1, slope(50), 50, NEEDLE)


def light_panel(g):
    """A console on the roof: two rows of lights in a sunken face, louvres on its back."""
    for z in range(64, 73):
        g.box(77, 91, 36, 41 - (z - 64) // 3, z, z, CASE if z < 72 else LIGHT)
    g.box(77, 91, 35, 35, 72, 72, WHITE)
    g.box(77, 91, 35, 35, 64, 65, STEEL)
    g.box(77, 77, 35, 35, 65, 72, STEEL)
    g.box(91, 91, 35, 35, 66, 72, WHITE)
    g.box(78, 90, 36, 36, 66, 71, GREY)
    for k in range(4):
        for row in (0, 1):
            x = 79 + 3 * k
            g.box(x, x + 1, 36, 36, 69 - 3 * row, 70 - 3 * row, LAMP_RED if (k + row) % 2 == 0 else LAMP_GREEN)
    for z in (65, 67, 69):
        back = 41 - (z - 64) // 3
        g.box(80, 88, back, back, z, z, IRON)


def controls(g):
    for path in (
        [(76, 46), (76, 43), (72, 43), (72, 37), (56, 37), (56, 34)],
        [(72, 37), (72, 30), (76, 30), (76, 24), (86, 24)],
        [(92, 46), (92, 43), (89, 43), (89, 34)],
        [(92, 43), (92, 40), (94, 40), (94, 35)],
        [(108, 46), (108, 43), (116, 43), (116, 40), (124, 40), (124, 37), (136, 37)],
        [(124, 40), (131, 40), (131, 44), (125, 44), (125, 41)],
    ):
        conduit(g, path)
    for x in (76, 92, 108):
        dial(g, x)
    light_panel(g)
    for cx in (80, 96):
        # The two caps face out along the normal of the short sloped panel.
        for u in range(-6, 6):
            for v in range(-6, 6):
                d = math.hypot(u + .5, (v + .5) * 1.4)
                if d > 5.9:
                    continue
                z = 59 + v
                y = slope(z)
                lip = 1 if d > 5 else 3 if d > 3.8 else 2 if d > 2.4 else 4
                c = STEEL if d > 5 else LIGHT if d > 4.2 else STEEL if d > 2.4 else CASE
                g.box(cx + u, cx + u, y - lip, y, z, z, c)
                if u < 0 and d < 2:
                    g.set(cx + u, y - lip, z, WHITE)
    for x, y, w, d in ((73, 25, 16, 7), (94, 28, 11, 9)):
        rounded(g, x, x + w, y, y + d, 62, 64, 1, GREY)
        g.box(x + 1, x + w - 1, y + 1, y + d - 1, 65, 65, CASE)
        g.box(x + 1, x + w - 1, y + 1, y + 1, 65, 65, LIGHT)


def shoulders(g):
    """Pale fin on the west, two banks of sunken flutes in the east wedge."""
    for x in range(40, 72):
        crest = 57 + min(9, (x - 40) // 2)
        front = 7 + (x - 40) // 3
        for z in range(32, crest + 1):
            face = max(front, slope(z) - 6)
            c = LIGHT if z > 43 else GREY
            if x in (41, 44, 58, 60, 66, 70):
                c = WHITE if x % 2 == 0 else CASE
            g.box(x, x, face, 46, z, z, c)
        g.box(x, x, max(front, slope(crest) - 6), 46, crest, crest, CASE if x < 57 else LIGHT)
    for x in (49, 53, 57):
        for z in range(38, 46):
            y = 7 + (x - 40) // 3
            g.box(x, x + 1, y - 1, y, z, z, STEEL)
            g.set(x + 1, y - 1, z, WHITE)
    for x in (60, 68):
        g.box(x, x + 1, 25, 41, 66, 66, GREY)
        g.box(x - 1, x - 1, 25, 41, 67, 67, WHITE)
    for x in range(120, 152):
        top = 65 - (x - 120) * 3 // 4
        front = 15 - (x - 120) // 5
        g.erase(x, x, 0, 56, top + 1, 63)
        g.box(x, x, front, 48, 32, top, GREY)
        g.box(x, x, front, 48, top, top, CASE)
        for start in (128, 144):
            if start <= x < start + 7:
                rib = (x - start) % 2
                g.erase(x, x, front, front + 26, top - 1, top)
                g.box(x, x, front, front + 26, top - 3, top - 2, SOOT)
                if rib:
                    g.box(x, x, front, front + 26, top - 1, top, STEEL)
                g.box(x, x, front, front, top - 7, top - 3, STEEL if rib else IRON)
    for x in (43, 52):
        z = 57 + (x - 40) // 2
        g.box(x, x + 1, 18, 33, z, z + 1, WHITE)
    for x in range(46, 58):
        z = 57 + (x - 40) // 2
        g.box(x, x, 24, 25, z, z + 1, GREY)
        g.set(x, 24, z + 1, WHITE)
    for y in (28, 44):
        for x in range(106, 121):
            g.set(x, y, 64, LIGHT)
            g.set(x, y + 1, 64, GREY)
    g.box(115, 115, 28, 44, 64, 64, LIGHT)


def flame(g, cx, side, bottom, height, phase):
    """A curled tongue, broad and hot at its root, dwindles into the jamb."""
    for k in range(height):
        t = k / height
        sway = math.sin(phase + 7 * t) * 1.6
        width = 2.65 * (1 - t) ** .65
        for u in range(1, 9):
            d = abs(u - 6.4 - sway)
            if d > width:
                continue
            x = cx + side * u - (side == 1)
            z = bottom + k
            y = 5 + round(1.3 * t + .8 * math.sin(t * 9))
            intensity = (1 - t * .6) * (1 - d / (width + 1))
            g.box(x, x, y, 10, z, z, SOOT)
            g.set(x, y + 1, z, FIRE[0] if d > width * .7 else FIRE[2])
            g.set(x, y, z, FIRE[min(4, int(intensity * 5.5))])


def firebox(g, cx):
    for x in range(cx - 12, cx + 12):
        for z in range(4, 45):
            # Two rolled rings around an oblong opening with semicircular ends.
            d = math.hypot(x + .5 - cx, max(0, 15 - z, z - 32))
            if d > 11.6:
                continue
            y = slope(z)
            if d < 8.4:
                g.erase(x, x, 0, 13, z, z)
                g.set(x, 14, z, BLACK)
                g.box(x, x, 11, 13, z, z, SOOT if d > 7 else BLACK)
                if d > 7.6:
                    g.box(x, x, 4, 11, z, z, IRON)
                continue
            c = GREY if d > 10.7 else LIGHT if d > 9.4 else STEEL if d > 8.9 else SOOT
            front = 2 if d > 10.7 else 1 if d > 9.4 else 3
            g.box(x, x, front, max(5, y), z, z, c)
            if z > 31 and d > 10.7:
                g.set(x, front, z, LIGHT)
    for side in (-1, 1):
        for z, h, phase in ((10, 11 if side > 0 else 8, 2), (22, 11, 4), (28, 7, 3)):
            flame(g, cx, side, z, h, phase + side * .9)
    for i in range(-4, 5):
        g.box(cx + i, cx + i, 7, 10, 8, 10 - abs(i) // 2, IRON if i % 2 else GROOVE)


def tube(g, path):
    """Sweep a corrugated tube through the bends, spacing ribs by arc length."""
    distance = 0
    for a, b in zip(path, path[1:]):
        length = math.dist(a, b)
        count = math.ceil(length * 2)
        for k in range(count):
            t = k / count
            p = tuple(u + (v - u) * t for u, v in zip(a, b))
            ball(g, *p, 3.5, STEEL)
            distance += length / count
            if distance < 3.8:
                continue
            distance -= 3.8
            axis = tuple((v - u) / length for u, v in zip(a, b))
            for z in range(round(p[2]) - 5, round(p[2]) + 6):
                for y in range(round(p[1]) - 5, round(p[1]) + 6):
                    for x in range(round(p[0]) - 5, round(p[0]) + 6):
                        delta = (x - p[0], y - p[1], z - p[2])
                        along = sum(d * n for d, n in zip(delta, axis))
                        if abs(along) > 1.25 or math.hypot(*delta) > 4.55:
                            continue
                        light = delta[2] - .65 * delta[0] - .45 * delta[1]
                        c = LIGHT if light > 2.5 else CASE if light > 0 else GREY if light > -2 else STEEL
                        g.set(x, y, z, c)


def arch(g, left, right, y, top, base):
    """The return leans forward over the crown, with both ends socketed into it."""
    for x in (left, right):
        cylinder(g, x, y + 15, 5, base - 13, base + 1, GREY)
        cylinder(g, x, y + 15, 5.6, base, base + 2, lambda x, y, z: STEEL if z == base else CASE)
    path = [(left, y + 15, base), (left, y + 15, base + 5), (left, y + 2, top - 8)]
    for i in range(5):
        a = i * math.pi / 8
        path.append((left + 6 - 6 * math.cos(a), y, top - 6 + 6 * math.sin(a)))
    for i in range(5):
        a = i * math.pi / 8
        path.append((right - 6 + 6 * math.sin(a), y, top - 6 + 6 * math.cos(a)))
    path.extend([(right, y + 2, top - 8), (right, y + 15, base + 5), (right, y + 15, base)])
    tube(g, path)


def riser(g, x, levels, sign):
    y = 11
    for radius, low, high, c in ((3.5, 0, 0, STEEL), (6, 1, 3, GREY), (5, 4, 4, LIGHT), (4, 5, 6, STEEL)):
        cylinder(g, x, y, radius, low, high, c)
    top = levels[-1]
    tube(g, [(x, y, 5), (x, y, top - 6), (x, y + 1, top - 3),
             (x + 2 * sign, y + 2, top - 1), (x + 5 * sign, y + 3, top)])
    for z in levels:
        start = 5 if z == top else 0
        dz = 0 if z < 40 else 7 if z < 60 else 16
        end = 16 if z < 30 else 24 if z < 50 else 33
        tube(g, [(x + sign * start, y + (3 if start else 0), z), (x + sign * 11, y + 3, z),
                 (x + sign * (end - 4), y + 3 + dz, z - dz), (x + sign * end, y + 3 + dz, z - dz)])
        socket = x + sign * (end - 3)
        for dx in range(4):
            for u in range(-5, 6):
                for v in range(-5, 6):
                    if u * u + v * v <= 31:
                        g.set(socket + sign * dx, y + 3 + dz + u, z - dz + v, STEEL if dx == 1 else CASE)
        if not start:
            ball(g, x, y, z, 5.2, CASE)
            for h in (z - 4, z + 4):
                cylinder(g, x, y, 4.8, h, h, STEEL)


def build():
    g = RgbGrid(208, 84, 106, glow=FIRE)
    casing(g)
    shoulders(g)
    controls(g)
    for cx in (56, 96, 136):
        firebox(g, cx)
    arch(g, 43, 67, 24, 90, 62)
    arch(g, 107, 131, 21, 101, 63)
    arch(g, 134, 148, 25, 82, 54)
    riser(g, 11, (24, 48, 70), 1)
    riser(g, 179, (24, 55), -1)
    return g


MODELS = [("generator_building.vox", build)]


def main():
    for name, fn in MODELS:
        sx, sy, sz, data, pal = fn().done()
        # Stable one-based windows= range, independent of the order the case is painted.
        palette = list(FIRE) + [c for c in pal if c not in FIRE]
        remap = bytes([0] + [1 + palette.index(c) for c in pal]).ljust(256, b'\0')
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data.translate(remap), palette)
        print(f"wrote {name}: {sx}x{sy}x{sz}, {n} voxels, {len(palette)} colours")


if __name__ == "__main__":
    main()
