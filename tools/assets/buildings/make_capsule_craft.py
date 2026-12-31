#!/usr/bin/env python3
"""Build the Capsule Corp landing craft and its independently deployed boarding stairs."""

import math
import sys
from pathlib import Path

from make_capsule_corp import rasterize_glyph

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import hollow_interior, set_vox, write_vox  # noqa: E402

# Neutral whites and greys for the shell (the GBA hull carries no blue
# tint), a near-black navy belt and saturated blues for every glass part.
PALETTE = [
    (18, 18, 24), (12, 14, 34), (46, 50, 66), (118, 120, 128),
    (170, 172, 178), (210, 211, 214), (236, 236, 236), (252, 252, 252),
    (6, 12, 56), (14, 32, 122), (28, 64, 188), (54, 114, 240),
    (124, 190, 255), (234, 246, 255), (22, 44, 170), (40, 92, 236),
]
INK, NAVY, RIM, GREY, STEEL, SILVER, PEARL, WHITE = range(1, 9)
NIGHT, DEPTH, GLASS, AZURE, SKY, GLINT, COBALT, BLUE = range(9, 17)
# The GBA silhouette is 112 px across, with 108 px from the glass crown to
# the underside. The player asked for a slightly wider craft: the equator
# grows 11% while the height stays, so the shell is a squat oblate sphere.
RADIUS = 62
EQUATOR = 54
POLAR_RADIUS = 51
# The glass cap stands proud of the shell by this much at its crown.
CAP_RISE = 2
HEIGHT = EQUATOR + POLAR_RADIUS + CAP_RISE
DIAMETER = 2 * RADIUS
BAND = (23, 42)       # dark belt latitudes (inclusive)
PORT_Z = 33           # porthole centre latitude, mid-belt
RIM_Z = (81, 84)      # glass lip latitudes (inclusive); glass starts above
SILL = 14             # top of the door sill = top tread of the ramp


def shell(x, y, z, grow=0.0):
    """Ellipsoid parameter of a voxel centre for the hull inflated by `grow` px (<= 1 is inside)."""
    return math.hypot(math.hypot(x, y) / (RADIUS + grow), (z + 0.5 - EQUATOR) / (POLAR_RADIUS + grow))


def lettering():
    """Lay out both lines in arc length so the end letters wrap around the hull."""
    ink = set()
    for word, w, h, stroke, top in (("CAPSULE 3", 8, 11, 2, 77), ("CORP", 6, 7, 1.4, 63)):
        # The GBA art spaces the hull number off the name by half a letter.
        left = -(len(word.replace(" ", "")) * (w + 1) + word.count(" ") * (w // 2)) // 2
        for char in word:
            if char == " ":
                left += w // 2
                continue
            if char == "3":
                rows = (0x7C, 0xFE, 0xC3, 0x03, 0x1E, 0x1E, 0x03, 0x03, 0xC3, 0xFE, 0x7C)
                mask = [[bits & (0x80 >> i) for i in range(w)] for bits in rows]
            else:
                mask = rasterize_glyph(char, w, h, stroke)
            for j, row in enumerate(mask):
                for i, pixel in enumerate(row):
                    if pixel:
                        ink.add((left + i, top - j))
            left += w + 1
    return ink


def glow(z):
    # The GBA doorway is brightest at the floor and darkens toward the arch.
    return SKY if z < 18 else AZURE if z < 26 else BLUE if z < 34 else COBALT


def door(x, y, z):
    """Recessed arched doorway at the hull front; None where the door does not reach."""
    if y >= -30 or abs(x) >= 12.5:
        return None
    arch = math.hypot(x, max(0, z - 34))
    if z < 12:
        # The ramp's top tread spans 32..36 px south of centre: keep the
        # widened belly from reaching under it.
        return 0 if y < -31 and abs(x) < 12 else None
    if arch >= 12.5:
        return None
    if z < SILL:
        # Sill flush with the top tread, ending where the tread ends.
        if y <= -36:
            return 0
        return STEEL if z == 12 else SILVER
    if shell(x, y, z, 2) > 1 and y <= -36:
        return 0
    if arch >= 9:
        # A frame lip proud of the hull, lit blue lining inside the vestibule.
        if shell(x, y, z) > 1:
            return STEEL if arch < 10 else WHITE
        return glow(z) if arch < 10 else SILVER
    # The vestibule stays open back to 31 px so the walker on the top
    # tread is never buried in the shell; its back wall glows.
    if y < -32:
        if -36 <= y and 1.5 < abs(x) < 3 and 23 <= z <= 31:
            return GLINT if y < -35 else STEEL if z in (23, 31) else 0
        return 0
    if abs(x) < 1:
        return SILVER if x < 0 else NAVY
    band = (x - .36 * z) % 9
    return GLINT if band < 1 else SKY if band < 3 else glow(z)


def dome(x, y, z):
    """Raised glass cap with a dark rim lip; None below the lip."""
    if z > RIM_Z[1]:
        if shell(x, y, z, CAP_RISE) > 1:
            return 0
        highlight = math.hypot((x + 17) / 33, (y + 28) / 28)
        if highlight < 0.1 or math.hypot(x + 25, y + 32) < 1.6:
            return GLINT
        return AZURE if highlight < 0.45 else GLASS if highlight < 1.15 else DEPTH if highlight < 1.9 else NIGHT
    if z >= RIM_Z[0]:
        if shell(x, y, z, CAP_RISE + 1) > 1:
            return 0
        # Dark outer ring with a pale inner edge against the glass, as drawn.
        return SILVER if z == RIM_Z[1] and shell(x, y, z, CAP_RISE) <= 1 else RIM
    return None


def hull(x, y, z, ink):
    c = door(x, y, z)
    if c is not None:
        return c
    c = dome(x, y, z)
    if c is not None:
        return c
    if BAND[0] <= z <= BAND[1]:
        # The belt stands a pixel proud of the shell.
        q = shell(x, y, z, 1)
        if q > 1:
            return 0
        return RIM if z in BAND and shell(x, y, z) > 1 else NAVY
    if shell(x, y, z) > 1:
        return 0
    if z < BAND[0]:
        return GREY if z < 16 else STEEL if z < 20 else SILVER
    if y < 0 and (round(math.atan2(x, -y) * RADIUS), z) in ink:
        return INK
    return WHITE if z > 70 else PEARL


def portholes(data):
    """Stamp glass bulbs, each in a metal collar, round the belt (none over the door)."""
    lat = (PORT_Z + 0.5 - EQUATOR) / (POLAR_RADIUS + 1)
    reach = (RADIUS + 1) * math.sqrt(1 - lat * lat)
    for k in range(1, 16):
        theta = k * math.pi / 8
        sx, sy = reach * math.sin(theta), -reach * math.cos(theta)
        sz = PORT_Z + 0.5
        n = (sx / (RADIUS + 1) ** 2, sy / (RADIUS + 1) ** 2, (sz - EQUATOR) / (POLAR_RADIUS + 1) ** 2)
        ln = math.sqrt(sum(a * a for a in n))
        n = tuple(a / ln for a in n)
        t1 = (math.cos(theta), math.sin(theta), 0.0)
        t2 = (n[1] * t1[2] - n[2] * t1[1], n[2] * t1[0] - n[0] * t1[2], n[0] * t1[1] - n[1] * t1[0])
        if t2[2] < 0:
            t2 = tuple(-a for a in t2)
        # The sun sits up and to the west: one bright voxel on that shoulder.
        glint = tuple(n[a] * 2.2 + t2[a] * 2.0 - t1[a] * 1.6 for a in range(3))
        for z in range(int(sz) - 8, int(sz) + 9):
            for j in range(int(sy + RADIUS) - 8, int(sy + RADIUS) + 9):
                for i in range(int(sx + RADIUS) - 8, int(sx + RADIUS) + 9):
                    v = (i + 0.5 - RADIUS - sx, j + 0.5 - RADIUS - sy, z + 0.5 - sz)
                    a = sum(v[m] * n[m] for m in range(3))
                    u = sum(v[m] * t1[m] for m in range(3))
                    w = sum(v[m] * t2[m] for m in range(3))
                    rho = math.hypot(u, w)
                    if a < -2.5:
                        continue
                    if (rho / 4.6) ** 2 + ((a + 1) / 4.2) ** 2 <= 1:
                        if math.dist(v, glint) < 1.3:
                            c = GLINT
                        else:
                            c = SKY if w > 2 else BLUE if w > -1.5 else COBALT
                    elif rho <= 6.4 and a <= 1.2:
                        c = STEEL if w > 3 else GREY
                    else:
                        continue
                    set_vox(data, DIAMETER, DIAMETER, HEIGHT, i, j, z, c)


def landing_gear(x, y, z):
    # The forward pair ends three tiles either side of the ramp. The outer
    # pair lands two rows further back. Mirror both pairs around the hull.
    for dx, dy in ((24, 40), (48, 16)):
        inset = max(0, z - 5) / 40
        r = math.hypot(x - dx * (1 - inset), y - dy * (1 - inset))
        if z < 5 and r <= 7.5:
            return (COBALT, BLUE, BLUE, SKY, SILVER)[z]
        if 5 <= z < 10 and r <= 4:
            return GREY
        if 10 <= z <= 22 and r <= 6.5:
            return STEEL if z == 10 else SILVER if z <= 12 else WHITE
    return 0


def craft():
    ink = lettering()
    data = bytearray(DIAMETER * DIAMETER * HEIGHT)
    for z in range(HEIGHT):
        for j in range(DIAMETER):
            y = j + 0.5 - RADIUS
            for i in range(DIAMETER):
                x = i + 0.5 - RADIUS
                c = landing_gear(abs(x), abs(y), z) if z <= 22 else 0
                if z >= 11:
                    c = hull(x, y, z, ink) or c
                data[(z * DIAMETER + j) * DIAMETER + i] = c
    portholes(data)
    return DIAMETER, DIAMETER, HEIGHT, hollow_interior(DIAMETER, DIAMETER, HEIGHT, data)


def ramp():
    # Seven four-pixel treads meet the 14 px sill. The bright side cheeks
    # follow the stairs, ending in rounded blue feet like the sprite.
    sx, sy, sz = 22, 28, 17
    data = bytearray(sx * sy * sz)
    for y in range(sy):
        top = 2 * (1 + y // 4)
        for x in range(sx):
            edge = min(x, sx - x - 1)
            if edge + y < 4:
                continue
            rail = edge < 2
            for z in range(top + (3 if rail else 0)):
                if rail:
                    c = SKY if z == top + 2 else BLUE if z >= top else COBALT
                else:
                    c = SILVER if z == top - 1 else STEEL if z == top - 2 else GREY
                data[(z * sy + y) * sx + x] = c
    return sx, sy, sz, data


if __name__ == "__main__":
    for name, build in (("craft", craft), ("ramp", ramp)):
        path = f"assets/models/buildings/capsule_{name}.vox"
        count = write_vox(path, *build(), PALETTE)
        print(f"Wrote {path} ({count} voxels)")
