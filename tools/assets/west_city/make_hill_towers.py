#!/usr/bin/env python3
"""Generate the red and purple flat-roofed hill road office towers (area 10/18) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_hill_towers.py [output directory]
"""
import math
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

SX, SY, HEIGHT = 96, 88, 176
VENT_H = 3
SLAB_Z = HEIGHT - 6       # leaves a strip of wall between the slab and the top ribbon
RIBBONS = tuple(40 + 24 * k for k in range(6))
WINDOWS = ((26, 45), (50, 69))
WINDOW_Z = (2, 29)
VENT = (24.5, 74.0, 9.0)
SLITS = (50, 58, 66)

BASE = [
    (246, 238, 230),  # 1 cream wall
    (222, 222, 222),  # 2 light grey
    (189, 189, 189),  # 3 grey
    (156, 156, 156),  # 4 mid grey
    (123, 123, 123),  # 5 dark grey
    (255, 255, 255),  # 6 white
]
CREAM, LGREY, GREY, MGREY, DGREY, WHITE = range(1, 7)
ROOF, ROOF_SHADE, ROOF_DARK, RIM, RIM_LIGHT = range(7, 12)
ROOFS = {
    "red": [(255, 0, 0), (189, 0, 0), (123, 0, 0), (255, 90, 90), (255, 148, 148)],
    "purple": [(189, 115, 255), (123, 0, 255), (0, 0, 123), (222, 180, 255), (238, 213, 255)],
}
GLASS = [
    (0, 0, 205),      # 12 ribbon frame (windows=12-19 glow at night)
    (32, 98, 255),    # 13 glass
    (115, 115, 255),  # 14 glass mid
    (148, 148, 255),  # 15 glass light
    (213, 213, 255),  # 16 glass streak
    (32, 189, 255),   # 17 pane
    (90, 172, 255),   # 18 pane light
    (148, 205, 255),  # 19 pane glint
]
G_EDGE, G_BLUE, G_MID, G_LIGHT, G_STREAK, P_BLUE, P_LIGHT, P_GLINT = range(12, 20)


def corner_distance(x, y, inset, radius):
    """Depth inside a rounded rectangle `inset` from the plan's edge (< 0 outside),
    and whether the cell is on a corner's arc."""
    dx = min(x - inset, SX - 1 - inset - x)
    dy = min(y - inset, SY - 1 - inset - y)
    if dx < 0 or dy < 0:
        return -1.0, False
    if dx < radius and dy < radius:
        return radius - math.hypot(radius - dx - 0.5, radius - dy - 0.5), True
    return float(min(dx, dy)), False


def ribbon(s, k):
    """Glass ribbon: a dark frame above and below, slanted streaks along the run s."""
    if k in (0, 7):
        return G_EDGE
    d = (s - k // 2) % 16
    if d in (4, 5):
        return G_STREAK
    if d in (3, 6):
        return G_LIGHT
    if d in (2, 10):
        return G_MID
    return G_STREAK if d == 11 else G_BLUE


def pane(x, z, x0, x1):
    """Ground floor window: blue at the frame, lit by slanted reflections."""
    if x in (x0, x1) or z in WINDOW_Z:
        return G_BLUE
    d = (x - x0 + (z - WINDOW_Z[0]) // 2) % 20
    if d in (9, 10):
        return P_GLINT
    if 6 <= d <= 13:
        return P_LIGHT
    return P_BLUE if 3 <= d <= 16 else G_BLUE


def roof_colour(x, y):
    """Flat roof: a pale rim, lightest at the west and front, dark on the east."""
    west, east, front, back = x, SX - 1 - x, y, SY - 1 - y
    n = h3(x, y, 0, 21)
    if east < 8:
        return ROOF_SHADE if east < 6 or n < 0.6 else RIM
    if front < 2 or west < 2:
        return RIM_LIGHT
    if front < 12 or west < 9:
        return RIM
    if front < 14 or west < 12 or back < 4 or east < 14:
        return RIM if n < 0.5 else ROOF
    return ROOF


def build():
    sz = HEIGHT + VENT_H
    data = bytearray(SX * SY * sz)

    def put(x, y, z, c):
        data[(z * SY + y) * SX + x] = c

    for y in range(SY):
        for x in range(SX):
            depth, arc = corner_distance(x, y, 2, 6)
            if depth >= 0:
                shade = (LGREY if min(x, SX - 1 - x) > 3 else GREY) if arc else CREAM
                for z in range(SLAB_Z):
                    put(x, y, z, shade)
            if corner_distance(x, y, 1, 7)[0] >= 0:  # ribbons stand one voxel proud
                for z0 in RIBBONS:
                    for k in range(8):
                        put(x, y, z0 + k, ribbon(x + y, k))
            if corner_distance(x, y, 0, 8)[0] >= 0:
                for z in range(SLAB_Z, HEIGHT):
                    put(x, y, z, DGREY if z == SLAB_Z else RIM)
                put(x, y, HEIGHT - 1, roof_colour(x, y))

    for x0, x1 in WINDOWS:
        for x in range(x0 - 1, x1 + 2):
            for z in range(WINDOW_Z[0] - 1, WINDOW_Z[1] + 2):
                inside = x0 <= x <= x1 and WINDOW_Z[0] <= z <= WINDOW_Z[1]
                put(x, 2, z, pane(x, z, x0, x1) if inside else (GREY if x > x1 else WHITE))

    for x0 in SLITS:
        for x in range(x0, x0 + 5):
            put(x, 5, HEIGHT - 1, ROOF_SHADE)
            put(x, 4, HEIGHT - 1, ROOF_DARK)

    vx, vy, vr = VENT
    for y in range(SY):
        for x in range(SX):
            d = math.hypot(x + 0.5 - vx, y + 0.5 - vy)
            if d < vr:
                for z in range(HEIGHT, sz):
                    put(x, y, z, MGREY if d > vr - 1.5 else GREY)
                if vr - 3 < d <= vr - 1.5 and y + 0.5 > vy:
                    put(x, y, sz - 1, LGREY)
            elif d < vr + 1.5:
                put(x, y, HEIGHT - 1, ROOF_SHADE)
    return sz, hollow_interior(SX, SY, sz, data)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join("assets", "models", "west_city")
    sz, data = build()
    for name, roof in ROOFS.items():
        path = os.path.join(out, f"hill_tower_{name}.vox")
        n = write_vox(path, SX, SY, sz, data, BASE + roof + GLASS)
        print(f"wrote {path}: {SX}x{SY}x{sz}, {n} voxels")


if __name__ == "__main__":
    main()
