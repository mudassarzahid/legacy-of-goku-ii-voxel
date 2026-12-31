#!/usr/bin/env python3
"""Generate the West City twin-tower house (area 4/4) as two models into assets/models/west_city/.

Split into tower and middle block to fit within the 256-voxel .vox limit.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_twin_house.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "buildings"))
import make_city_towers as towers  # noqa: E402
import entrances  # noqa: E402
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "west_city")

# ---- Towers -----------------------------------------------------------------
TOWER_WALL, TOWER_DOME = 80, 32
TOWER_SEAMS = (26, 58)

# ---- Middle block -----------------------------------------------------------
SX, SY = 112, 80          # x -608..-497, z -64..-144 (the walk map's rows -18..-9)
WALL_H = 49               # grey cornice line on top of the wall
LIP_H = 2                 # lavender eave lip
SLOPE_H = 6               # roof slope, 1 px in per px up
DECK_Z = WALL_H + LIP_H + SLOPE_H + 1
SZ = DECK_Z + 1
WINDOWS = ((24, 47), (64, 87))      # frame vx ranges
WIN_Z = (9, 40)                     # frame heights
VENTS = ((34, 37), (74, 77))
# The towers' plan ellipses in this model's continuous coordinates: axes at
# world x -652 / -452 and z -76 (= vy 12); the block is cut away inside them.
TOWER_AXES = (-44.0, 156.0)
TOWER_CY, TOWER_RX, TOWER_RY = 12.0, towers.RX, towers.RY

PALETTE = [
    (246, 238, 230),  # 1 cream wall
    (255, 255, 255),  # 2 white (lit window reveal)
    (222, 222, 222),  # 3 light grey
    (189, 189, 189),  # 4 grey
    (156, 156, 156),  # 5 mid grey (window frame shade)
    (123, 123, 123),  # 6 dark grey cornice line
    (238, 213, 255),  # 7 lavender lip
    (222, 180, 255),  # 8 roof slope
    (189, 115, 255),  # 9 roof deck
    (123, 0, 255),    # 10 deck outline
    (0, 0, 255),      # 11 glass: deepest (windows=11-16 glow at night)
    (32, 98, 255),    # 12
    (24, 139, 255),   # 13
    (90, 172, 255),   # 14
    (32, 189, 255),   # 15
    (32, 213, 255),   # 16 glass: brightest streak
    (57, 0, 123),     # 17 roof vent
]
CREAM, WHITE, LGREY, GREY, MGREY, DGREY, LIP, SLOPE, DECK, OUTLINE = range(1, 11)
GLASS0, VENT = 11, 17


def glass(u, t, x, z):
    """Window glass: deep corners, a bright diagonal streak, like the art."""
    streak = abs((u + t) - 1.05)
    if streak < 0.08:
        return 16
    if streak < 0.20:
        return 15 if h3(x, 0, z, 41) < 0.6 else 14
    if u + t < 0.45 or u + t > 1.7:
        return 12 if h3(x, 0, z, 43) < 0.85 else 11
    return 13 if (u + t) < 1.05 else 14


def build_block():
    sxy = SX * SY
    data = bytearray(sxy * SZ)

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            data[z * sxy + y * SX + x] = c

    # 1. Solid body: wall, cornice line, lip, stepped hip slope and deck.
    for z in range(SZ):
        inset = max(0, z - (WALL_H + LIP_H))
        x0, x1, y0, y1 = inset, SX - 1 - inset, inset, SY - 1 - inset
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if z < WALL_H:
                    c = CREAM if x < SX - 3 else LGREY      # the east end is in shade
                elif z == WALL_H:
                    c = DGREY
                elif z < WALL_H + LIP_H + 1:
                    c = LIP
                elif z < DECK_Z:
                    c = SLOPE if h3(x, y, z, 5) > 0.12 else LIP
                else:
                    border = min(x - x0, x1 - x, y - y0, y1 - y)
                    c = OUTLINE if border < 2 else DECK
                put(x, y, z, c)

    # 2. Roof vents: dark dashes on the front slope.
    for a, b in VENTS:
        for z in (WALL_H + LIP_H + 2, WALL_H + LIP_H + 3):
            inset = z - (WALL_H + LIP_H)
            for x in range(a, b + 1):
                put(x, inset, z, VENT)

    # 3. Recessed windows: frame on the face, glass two voxels in.
    for a, b in WINDOWS:
        g0, g1, h0, h1 = a + 2, b - 2, WIN_Z[0] + 2, WIN_Z[1] - 2
        for z in range(WIN_Z[0], WIN_Z[1] + 1):
            for x in range(a, b + 1):
                inner = g0 <= x <= g1 and h0 <= z <= h1
                if inner:
                    put(x, 0, z, 0)
                    put(x, 1, z, 0)
                    u, t = (x - g0) / (g1 - g0), (h1 - z) / (h1 - h0)
                    put(x, 2, z, glass(u, t, x, z))
                    continue
                ring = 0 if (x in (a, b) or z in WIN_Z) else 1   # 0 outer, 1 reveal
                if z > h1 or (x < g0 and z >= h0):
                    c = MGREY if ring == 0 else DGREY             # shaded top and west side
                else:
                    c = LGREY if ring == 0 else WHITE             # lit east side and sill
                put(x, 0, z, c)
                if ring == 1:
                    put(x, 1, z, c)

    data = hollow_interior(SX, SY, SZ, data)

    # 4. Cut the block away inside the towers (it runs into both).
    for y in range(SY):
        dv = (y + 0.5 - TOWER_CY) / TOWER_RY
        for x in range(SX):
            for ax in TOWER_AXES:
                if math.hypot((x + 0.5 - ax) / TOWER_RX, dv) < 0.96:
                    for z in range(SZ):
                        data[z * sxy + y * SX + x] = 0
                    break
    return data


def main():
    sz, body = towers.build(TOWER_WALL, TOWER_DOME, [], ribs=False, seams=TOWER_SEAMS)
    path = os.path.join(OUT_DIR, "west_city_twin_house_tower.vox")
    n = write_vox(path, towers.SX, towers.SY, sz, body, towers.PALETTE + entrances.COLORS)
    print(f"wrote {path}: {towers.SX}x{towers.SY}x{sz}, {n} voxels")
    path = os.path.join(OUT_DIR, "west_city_twin_house.vox")
    n = write_vox(path, SX, SY, SZ, build_block(), PALETTE)
    print(f"wrote {path}: {SX}x{SY}x{SZ}, {n} voxels")


if __name__ == "__main__":
    main()
