#!/usr/bin/env python3
"""Generate the wasteland cave-gate columns and sandstone boulder in assets/models/props/.

Writes gate_column_w.vox, gate_column_e.vox, and sandstone_boulder.vox.

Run from the repository root:
  python3 tools/assets/props/make_canyon_gate.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

# --- gate column -----------------------------------------------------------

COLUMN_PALETTE = [
    (41, 41, 41),     # 1: emblem tips, bracket groove
    (90, 90, 90),     # 2: plinth shadow, deep mortar
    (123, 123, 123),  # 3: plinth, mortar seams
    (156, 156, 156),  # 4: shaded (east) stone, brackets
    (189, 189, 189),  # 5: dominant pillar stone
    (222, 222, 222),  # 6: lit (west) stone, cap
    (255, 255, 255),  # 7: emblem halo, cap top highlight
    (123, 0, 0),      # 8: emblem dark red
    (189, 0, 0),      # 9: emblem red centre
    (255, 98, 123),   # 10: emblem glint
    (205, 32, 65),    # 11: emblem mid red
]

COL_SX, COL_SY, COL_SZ = 23, 17, 48
COL_CX, COL_CY = 11, 8  # odd widths stay centred on these voxels

# (z0, z1 inclusive, width): plinth, then the shaft narrowing in three courses as
# the art's west edge steps in every ~10 px, then the overhanging cap.
COURSES = [
    (0, 2, 17),
    (3, 15, 15),
    (16, 28, 13),
    (29, 41, 11),
    (42, 46, 13),
]
MERLON_Z = (47, 47)
EMBLEM_Z = (9, 22, 35)       # one diamond per shaft course, as stacked in the art
BRACKET_Z = ((5, 13), (18, 26), (31, 39))


def course_at(z):
    for z0, z1, w in COURSES:
        if z0 <= z <= z1:
            return z0, z1, w
    return None


def diamond_colour(dx, dz):
    """Emblem colour at (dx, dz) from its centre, or 0 outside: 9 wide x 13 tall with halo."""
    r = abs(dx) + abs(dz) * 4.0 / 6.0
    if r > 4.4:
        return 0
    if r > 3.4:
        return 7                       # white halo the diamond is set in
    if abs(dz) >= 4 and dx == 0:
        return 1                       # dark tips above and below, as drawn
    if dx == 0 and dz == -1:
        return 10
    if abs(dx) <= 1 and abs(dz) <= 1:
        return 9
    if r > 2.6:
        return 8
    return 11


def build_column(bracket_side):
    """The pillar with its brackets on bracket_side (+1 east, -1 west)."""
    sx, sy, sz = COL_SX, COL_SY, COL_SZ
    data = bytearray(sx * sy * sz)

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[(z * sy + y) * sx + x] = c

    for z in range(sz):
        course = course_at(z)
        if course is None:
            continue
        z0, z1, w = course
        hw = w // 2
        for y in range(COL_CY - hw, COL_CY + hw + 1):
            for x in range(COL_CX - hw, COL_CX + hw + 1):
                edge_w = x == COL_CX - hw
                edge_e = x == COL_CX + hw
                edge_n = y == COL_CY + hw
                edge_s = y == COL_CY - hw
                grain = h3(x, y, z, 182)
                if w == 17:
                    c = 2 if z == 0 else 3
                elif z0 == 42:
                    # Cap: lighter dressed stone with a white lip on its top edge
                    c = 7 if z == z1 else 6
                    if z == z0:
                        c = 4  # underside shadow line where it overhangs the shaft
                elif z == z0:
                    c = 3  # mortar seam at each course step
                elif edge_w or (edge_s and x <= COL_CX - hw + 1):
                    c = 6  # sunlit west arris, as the art's bright left edge
                elif edge_e or edge_n:
                    c = 4
                else:
                    c = 5 if grain > 0.12 else 6
                put(x, y, z, c)

    # Notched cap: corner and mid-edge merlons on the cap's rim
    hw = 13 // 2
    for z in range(MERLON_Z[0], MERLON_Z[1] + 1):
        for y in range(COL_CY - hw, COL_CY + hw + 1):
            for x in range(COL_CX - hw, COL_CX + hw + 1):
                rim = (x in (COL_CX - hw, COL_CX + hw)) or (y in (COL_CY - hw, COL_CY + hw))
                if not rim:
                    continue
                u = x - COL_CX if y in (COL_CY - hw, COL_CY + hw) else y - COL_CY
                if abs(u) in (0, 1, 5, 6):
                    put(x, y, z, 7 if z == MERLON_Z[1] else 6)

    # Diamond emblems in 1-voxel relief on the front (south, y=0 side) and back
    for ez in EMBLEM_Z:
        _, _, w = course_at(ez)
        hw = w // 2
        for dz in range(-6, 7):
            for dx in range(-4, 5):
                c = diamond_colour(dx, dz)
                if not c:
                    continue
                x = COL_CX + dx
                inset = c == 7  # halo flush with the face, red stands proud
                put(x, COL_CY - hw - (0 if inset else 1), ez + dz, c)
                put(x, COL_CY + hw + (0 if inset else 1), ez + dz, c)

    # Bracket blocks on the path side, as drawn: a plate 4 px out with a dark groove.
    for bz0, bz1 in BRACKET_Z:
        _, _, w = course_at(bz0)
        hw = w // 2
        face = COL_CX + bracket_side * hw
        for k in range(1, 5):
            x = face + bracket_side * k
            for y in range(COL_CY - 3, COL_CY + 4):
                for z in range(bz0, bz1 + 1):
                    if k < 4 and bz0 + 2 <= z <= bz1 - 2 and abs(y - COL_CY) <= 1:
                        # Groove between the upper and lower lugs of the bracket
                        if k >= 2:
                            continue
                        c = 1
                    elif z == bz1:
                        c = 6
                    elif z == bz0:
                        c = 2
                    elif k == 4:
                        c = 4 if bracket_side > 0 else 5
                    else:
                        c = 4
                    put(x, y, z, c)
    return sx, sy, sz, data


# --- sandstone boulder ---------------------------------------------------------

BOULDER_PALETTE = [
    (41, 41, 41),     # 1: crack / ground-contact shadow
    (98, 57, 32),     # 2: deep umber underside
    (123, 57, 0),     # 3: shaded east flank
    (139, 82, 41),    # 4: dark sandstone
    (172, 98, 65),    # 5: mid-shade
    (189, 106, 41),   # 6: ochre
    (205, 131, 82),   # 7: dominant sandstone
    (222, 164, 131),  # 8: dusty lit face
    (255, 205, 148),  # 9: sunlit top
    (255, 238, 213),  # 10: crest highlight
    (230, 164, 65),   # 11: warm fleck
]

BOULDER_SX, BOULDER_SY, BOULDER_SZ = 22, 18, 14

# Sun in .vox axes (+x east, +y north, +z up), as the other rock generators bake it
_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN = (-0.45 / _slen, 0.25 / _slen, 1.0 / _slen)


def build_boulder():
    sx, sy, sz = BOULDER_SX, BOULDER_SY, BOULDER_SZ
    data = bytearray(sx * sy * sz)
    cx, cy = sx * 0.5, sy * 0.5
    rx, ry, rz = sx * 0.5, sy * 0.5, sz * 1.0
    seed = 1820
    for z in range(sz):
        for y in range(sy):
            for x in range(sx):
                ux = (x + 0.5 - cx) / rx
                uy = (y + 0.5 - cy) / ry
                uz = (z + 0.5) / rz
                # Squat dome flattened on the ground, lumpy from coarse noise
                lump = (h3(x // 3, y // 3, z // 3, seed) - 0.5) * 0.22
                d = math.sqrt(ux * ux + uy * uy + (uz * 1.02) ** 2) + lump
                if uz < 0.2:
                    d -= 0.08 * (1.0 - uz / 0.2)  # slight tuck stops it floating
                if d > 1.0:
                    continue
                n = (ux, uy, uz * 0.9)
                nl = math.sqrt(sum(v * v for v in n)) or 1.0
                ndl = (n[0] * SUN[0] + n[1] * SUN[1] + n[2] * SUN[2]) / nl
                shade = 0.5 + 0.55 * ndl + (h3(x, y, z, seed + 1) - 0.5) * 0.16
                shade -= 0.3 * (1.0 - clamp(uz / 0.3, 0.0, 1.0))  # shaded underside
                # Dark crack running down the sunlit front-west face, as drawn
                crack = abs((x - cx) * 0.8 + (z - sz * 0.55) * 0.9) < 0.7 and y < cy and 0.25 < uz < 0.85
                if crack:
                    c = 1
                elif shade < 0.12:
                    c = 1 if uz < 0.2 else 2
                else:
                    # Mostly mid tan as drawn; the pale crest tone only on the brightest specks
                    c = int(clamp(round(2.5 + shade * 6.5), 2, 9))
                    if shade > 1.0 and h3(x, y, z, seed + 3) > 0.5:
                        c = 10
                    elif c in (6, 7) and h3(x, y, z, seed + 2) > 0.9:
                        c = 11
                data[(z * sy + y) * sx + x] = c
    return sx, sy, sz, data


def main():
    out_dir = os.path.join("assets", "models")
    os.makedirs(out_dir, exist_ok=True)
    for name, build, palette in (("props/gate_column_w.vox", lambda: build_column(1), COLUMN_PALETTE),
                                 ("props/gate_column_e.vox", lambda: build_column(-1), COLUMN_PALETTE),
                                 ("nature/sandstone_boulder.vox", build_boulder, BOULDER_PALETTE)):
        sx, sy, sz, data = build()
        path = os.path.join(out_dir, name)
        n = write_vox(path, sx, sy, sz, data, palette)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
