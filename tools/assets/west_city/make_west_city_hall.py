#!/usr/bin/env python3
"""Generate the West City blue hall, twin towers, and cypress planters (area 4/3) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_hall.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "west_city")

PALETTE = [
    (246, 238, 230),  # 1 cream wall
    (222, 222, 222),  # 2 light grey
    (189, 189, 189),  # 3 grey
    (156, 156, 156),  # 4 mid grey
    (123, 123, 123),  # 5 dark grey
    (255, 255, 255),  # 6 white
    (0, 0, 205),      # 7 dark blue
    (57, 57, 255),    # 8 roof blue
    (115, 115, 255),  # 9 light blue
    (0, 0, 123),      # 10 navy
    (189, 0, 0),      # 11 carpet red
    (230, 32, 65),    # 12 carpet light
    (123, 0, 0),      # 13 carpet dark
    (255, 213, 65),   # 14 gold handle
    (139, 82, 41),    # 15 door frame
    (24, 65, 0),      # 16 cypress shadow
    (0, 123, 0),      # 17 cypress
    (0, 156, 0),      # 18 cypress lit
    (0, 189, 0),      # 19 cypress bright
    (123, 213, 65),   # 20 cypress tip highlight
    (189, 106, 41),   # 21 soil
    (98, 74, 65),     # 22 soil dark / trunk
    (0, 0, 205),      # 23 glass edge  (windows=23-27 glow at night)
    (115, 115, 255),  # 24 glass
    (148, 148, 255),  # 25 glass light
    (213, 213, 255),  # 26 glass streak
    (232, 236, 244),  # 27 dome glass
]
CREAM, LGREY, GREY, MGREY, DGREY, WHITE = 1, 2, 3, 4, 5, 6
DBLUE, BLUE, LBLUE, NAVY = 7, 8, 9, 10
RED, RED_L, RED_D, GOLD, FRAME = 11, 12, 13, 14, 15
LEAF_D, LEAF, LEAF_L, LEAF_B, LEAF_T = 16, 17, 18, 19, 20
SOIL, SOIL_D = 21, 22
G_EDGE, G_MID, G_LIGHT, G_STREAK, G_DOME = 23, 24, 25, 26, 27


class Grid:
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def put(self, x, y, z, c):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            self.data[(z * self.sy + y) * self.sx + x] = c

    def get(self, x, y, z):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            return self.data[(z * self.sy + y) * self.sx + x]
        return 0

    def write(self, name, hollow=True):
        data = hollow_interior(self.sx, self.sy, self.sz, self.data) if hollow else self.data
        path = os.path.join(OUT_DIR, name)
        n = write_vox(path, self.sx, self.sy, self.sz, data, PALETTE + (entrances.COLORS if name == "west_city_hall.vox" else []))
        print(f"wrote {path}: {self.sx}x{self.sy}x{self.sz}, {n} voxels")


def ribbon(s, z, z0, z1):
    """Blue glass ribbon: dark edges, diagonal light streaks along the run s."""
    if z in (z0, z1):
        return G_EDGE
    k = int(s + (z - z0)) % 9
    if k == 0:
        return G_STREAK
    if k in (1, 8):
        return G_LIGHT
    return G_MID


# ---- Tower ------------------------------------------------------------------
T_SX, T_SY = 68, 116      # x -706..-639 (axis -672), z -608 (vy 0)..-723
T_CX, T_CY = 34.0, 33.0   # plan centre of the round front
T_R = 31.0                # white body radius
BANDS = (60, 92, 124, 156)
BODY_H, CAP_H = 170, 12


def build_tower():
    g = Grid(T_SX, T_SY, BODY_H + CAP_H)

    def inside(x, y, r):
        dx, dy = x + 0.5 - T_CX, y + 0.5 - T_CY
        if dy > 0 and abs(dx) < r:               # straight sides run back into the hall
            return True
        return math.hypot(dx, dy) < r

    for y in range(T_SY):
        for x in range(T_SX):
            dx, dy = x + 0.5 - T_CX, y + 0.5 - T_CY
            nx = dx / T_R if dy > 0 else dx / max(1e-6, math.hypot(dx, dy))
            ang = math.atan2(dx, -dy) if dy <= 0 else math.copysign(math.pi / 2, dx)
            s = ang * T_R + (dy if dy > 0 else 0)
            body = inside(x, y, T_R)
            band = inside(x, y, T_R + 1)
            cap = inside(x, y, T_R + 2)
            for z in range(BODY_H + CAP_H):
                c = 0
                if z < BODY_H:
                    on_band = any(b - 4 <= z <= b + 3 for b in BANDS)
                    if on_band and band:
                        b0 = next(b for b in BANDS if b - 4 <= z <= b + 3)
                        c = ribbon(s, z, b0 - 4, b0 + 3)
                    elif body:
                        a = abs(nx)
                        c = GREY if a > 0.9 else (LGREY if a > 0.7 else CREAM)
                elif cap:
                    top = z == BODY_H + CAP_H - 1
                    rim = not inside(x, y, T_R - 1)
                    if z == BODY_H:
                        c = DBLUE
                    elif top:
                        c = LBLUE if rim else BLUE
                    else:
                        c = BLUE if abs(nx) < 0.8 else DBLUE
                if c:
                    g.put(x, y, z, c)
    return g


# ---- Block ------------------------------------------------------------------
# PORCH rows south of the facade hold the beams over the plaza columns, so the
# block's origin z is -34 + PORCH / 2 (the facade keeps z -688).
PORCH = 40
B_SX, B_SY = 224, 92 + PORCH  # x -656..-433 (axis -544 = vx 112), z -644 (vy 0)..-775
FACE = PORCH + 4          # facade row (z -688)
GROUND_H, EAVE_H, UPPER_H, ROOF_H = 30, 44, 86, 94
AXIS = 112
PILASTERS = ((37, 46), (67, 78), (146, 156), (177, 188))
DOOR = (96, 127)
DOOR_DEPTH = 40
# The closed door is a 25 px tall OAM sprite; a taller opening leaves a gap above it.
DOOR_H = 25
# Plaza columns (capsule_pillar.vox, 36 high) stand at x -618, -586, -506, -474, z -656;
# beams carry each column's top back into the eave band as in the 2D art.
COLUMNS_X = (-74, -42, 38, 70)    # column centres relative to the axis
COLUMN_Y = PORCH - 28             # column centre, vy (z -656)
COLUMN_R, COLUMN_TOP = 7, 36
WINDOWS = (((16, 82), (71, 78)), ((16, 75), (55, 62)),
           ((142, 207), (71, 78)), ((149, 207), (55, 62)))
DOME_RX, DOME_RZ, DOME_Z0, DOME_BULGE = 33.0, 38.0, 46, 6.0
VENT = (30, PORCH + 76, 6.0)


def build_block():
    g = Grid(B_SX, B_SY, ROOF_H + 3)

    # Walls and roof slab (rounded roof corners).
    for y in range(FACE, B_SY):
        for x in range(B_SX):
            for z in range(ROOF_H):
                if z < UPPER_H:
                    if 4 <= x < B_SX - 4:
                        g.put(x, y, z, CREAM if z >= EAVE_H else GREY)
                    continue
                cx = min(max(x + 0.5, 8.0), B_SX - 8.0)
                cy = min(max(y + 0.5, FACE + 8.0), B_SY - 8.0)
                if math.hypot(x + 0.5 - cx, y + 0.5 - cy) > 8.0:
                    continue
                edge = (x < 2 or x >= B_SX - 2 or y < FACE + 1 or y >= B_SY - 2)
                if z == UPPER_H:
                    c = DBLUE
                elif z == ROOF_H - 1:
                    c = LBLUE if edge else BLUE
                else:
                    c = BLUE if z < ROOF_H - 2 else LBLUE
                g.put(x, y, z, c)
    # Roof fascia overhangs the facade by one voxel.
    for x in range(2, B_SX - 2):
        for z in range(UPPER_H, ROOF_H):
            g.put(x, FACE - 1, z, DBLUE if z == UPPER_H else (LBLUE if z == ROOF_H - 1 else BLUE))

    # Ground floor: grey panels, light pilasters standing one voxel proud.
    for x in range(4, B_SX - 4):
        pil = any(a <= x <= b for a, b in PILASTERS)
        for z in range(GROUND_H):
            if pil:
                a, b = next(p for p in PILASTERS if p[0] <= x <= p[1])
                c = MGREY if x in (a, b) else (WHITE if x == a + 2 else LGREY)
                g.put(x, FACE - 1, z, c)
                g.put(x, FACE, z, c)
            else:
                c = DGREY if z == GROUND_H - 1 else (MGREY if z == GROUND_H - 2 else GREY)
                g.put(x, FACE, z, c)
    # Eave band, three voxels proud: light underside, blue face.
    for x in range(4, B_SX - 4):
        for z in range(GROUND_H, EAVE_H):
            for y in range(FACE - 3, FACE + 1):
                c = LBLUE if z < GROUND_H + 4 else (DBLUE if z == EAVE_H - 1 else BLUE)
                g.put(x, y, z, c)

    # Beams from each plaza column's top into the eave band, styled like it.
    for cx in COLUMNS_X:
        for x in range(AXIS + cx - COLUMN_R, AXIS + cx + COLUMN_R):
            for y in range(COLUMN_Y - COLUMN_R, FACE - 3):
                for z in range(COLUMN_TOP, EAVE_H):
                    edge = x in (AXIS + cx - COLUMN_R, AXIS + cx + COLUMN_R - 1)
                    c = LBLUE if z == COLUMN_TOP else (DBLUE if z == EAVE_H - 1 or edge else BLUE)
                    g.put(x, y, z, c)

    # Door: a red-carpet recess the walker steps into, brown posts, gold handles,
    # under a brown lintel at the door sprite's top.
    d0, d1 = DOOR
    for x in range(d0, d1 + 1):
        g.put(x, FACE, DOOR_H, FRAME)
        g.put(x, FACE - 1, DOOR_H, FRAME)
        for z in range(DOOR_H):
            post = x - d0 < 3 or d1 - x < 3
            if post:
                g.put(x, FACE, z, FRAME)
                g.put(x, FACE - 1, z, FRAME)
                continue
            for y in range(FACE, FACE + DOOR_DEPTH):
                g.put(x, y, z, 0)
            side = x - d0 == 3 or d1 - x == 3
            for y in range(FACE, FACE + DOOR_DEPTH):
                if side:
                    g.put(x, y, z, RED_D)
            g.put(x, FACE + DOOR_DEPTH, z, RED if h3(x, 0, z, 7) < 0.6 else RED_L)
            if z == DOOR_H - 1:
                for y in range(FACE, FACE + DOOR_DEPTH):
                    g.put(x, y, z, RED_D)
    for x in (d0 + 3, d1 - 3):
        for z in (13, 14, 15):
            g.put(x, FACE - 1, z, GOLD)

    entrances.ajar(entrances.indexed(g.data, g.sx, g.sy, PALETTE), d0 + 4, FACE, 24, DOOR_H, 16, entrances.CARPET, pair=True)
    # Ribbon windows, recessed one voxel.
    for (a, b), (z0, z1) in WINDOWS:
        for x in range(a, b + 1):
            for z in range(z0, z1 + 1):
                if x in (a, b):
                    g.put(x, FACE, z, G_EDGE)
                    continue
                g.put(x, FACE, z, 0)
                g.put(x, FACE + 1, z, ribbon(x, z, z0, z1))

    # Glass half-dome over the door, bulging out of the facade.
    for x in range(B_SX):
        u = (x + 0.5 - AXIS) / DOME_RX
        for z in range(DOME_Z0, UPPER_H):
            t = (z + 0.5 - DOME_Z0) / DOME_RZ
            r = u * u + t * t
            if r >= 1.0:
                continue
            depth = int(round(DOME_BULGE * math.sqrt(1.0 - r)))
            rim = r > 0.86
            for k in range(depth + 1):
                y = FACE - k
                if rim:
                    c = MGREY
                elif k < depth:
                    c = LGREY
                else:
                    hi = u < -0.2 and t > 0.35
                    strut = abs(u) < 0.04 or abs(t - 0.55) < 0.03
                    c = WHITE if hi else (GREY if strut else G_DOME)
                g.put(x, y, z, c)
        if abs(u) <= 1.05:
            for z in (DOME_Z0 - 2, DOME_Z0 - 1):
                g.put(x, FACE - 1, z, GREY if z == DOME_Z0 - 1 else MGREY)

    # Round roof vent near the north-west corner.
    vx, vy, vr = VENT
    for y in range(B_SY):
        for x in range(B_SX):
            d = math.hypot(x + 0.5 - vx, y + 0.5 - vy)
            if d < vr:
                for z in (ROOF_H, ROOF_H + 1):
                    g.put(x, y, z, DGREY if d > vr - 1.2 else (LGREY if z == ROOF_H + 1 else GREY))

    return g


# ---- Cypress in its planter ---------------------------------------------------
C_SX, C_SY = 24, 24
POT = (0, 23, 4, 19, 14)  # x0, x1, y0, y1, height
FOLIAGE_Z0, FOLIAGE_H, FOLIAGE_R = 14, 66, 11.5


def build_cypress():
    sz = FOLIAGE_Z0 + FOLIAGE_H + 1
    g = Grid(C_SX, C_SY, sz)
    x0, x1, y0, y1, ph = POT
    cx, cy = (x0 + x1 + 1) / 2.0, (y0 + y1 + 1) / 2.0
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            rim = x in (x0, x0 + 1, x1 - 1, x1) or y in (y0, y0 + 1, y1 - 1, y1)
            for z in range(ph):
                if z == ph - 1:
                    c = WHITE if rim else (SOIL if h3(x, y, z, 3) < 0.7 else SOIL_D)
                elif not rim and z < ph - 2:
                    continue
                elif not rim:
                    c = SOIL_D
                else:
                    c = GREY if z < 2 else (LGREY if x >= x1 - 1 else WHITE)
                g.put(x, y, z, c)
    for z in range(ph, FOLIAGE_Z0 + 3):          # short trunk
        for y in range(int(cy) - 1, int(cy) + 1):
            for x in range(int(cx) - 1, int(cx) + 1):
                g.put(x, y, z, SOIL_D)
    # Spindle canopy: widest a third of the way up, a pointed tip, tufted edge.
    for z in range(FOLIAGE_Z0, FOLIAGE_Z0 + FOLIAGE_H + 1):
        t = (z - FOLIAGE_Z0) / FOLIAGE_H
        r = FOLIAGE_R * min(1.0, (t + 0.12) * 2.6) * (1.0 - t) ** 0.75
        for y in range(C_SY):
            for x in range(C_SX):
                dx, dy = x + 0.5 - cx, y + 0.5 - cy
                d = math.hypot(dx, dy)
                tuft = 0.8 + 0.35 * h3(x // 2, y // 2, z // 3, 11)
                if d > r * tuft + 0.3:
                    continue
                lit = (-dx * 0.6 + dy * 0.5) / max(d, 1e-6) if d > 0.5 else 0.0
                n = h3(x, y, z, 13)
                outer = d > r * tuft - 1.6
                if not outer:
                    c = LEAF_D
                elif lit > 0.45 and n < 0.35:
                    c = LEAF_T if n < 0.12 else LEAF_B
                elif lit > 0.0:
                    c = LEAF_L if n < 0.6 else LEAF
                elif lit > -0.5:
                    c = LEAF if n < 0.7 else LEAF_D
                else:
                    c = LEAF_D if n < 0.6 else LEAF
                g.put(x, y, z, c)
    return g


def main():
    build_tower().write("west_city_hall_tower.vox")
    build_block().write("west_city_hall.vox")
    build_cypress().write("west_city_cypress.vox")


if __name__ == "__main__":
    main()
