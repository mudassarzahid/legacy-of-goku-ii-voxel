#!/usr/bin/env python3
"""Generate the beach umbrella, empty pole mask, and sun lounger beside Kame House.

Writes beach_umbrella.vox, beach_umbrella_pole_hidden.vox (hides the flat pole
sprite because the umbrella prop includes the pole), and beach_lounger.vox.

Run from the repository root:
  python3 tools/assets/props/make_island_props.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox  # noqa: E402

MODELS = os.path.join("assets", "models", "props")

UMBRELLA_PALETTE = [
    (255, 90, 90),    # 1 lit red
    (255, 0, 0),      # 2 red
    (189, 0, 0),      # 3 red shade
    (123, 0, 0),      # 4 deep red
    (255, 255, 148),  # 5 lit yellow
    (255, 238, 65),   # 6 yellow
    (230, 213, 65),   # 7 yellow shade
    (205, 164, 65),   # 8 deep yellow
    (189, 106, 41),   # 9 underside
    (139, 82, 41),    # 10 underside shade
    (230, 164, 65),   # 11 pole highlight
    (180, 98, 57),    # 12 pole
    (148, 98, 41),    # 13 pole shade
    (90, 90, 90),     # 14 ferrule / ribs
    (255, 98, 123),   # 15 pink highlight
]

LOUNGER_PALETTE = [
    (0, 82, 172),     # 1 frame shade
    (24, 139, 255),   # 2 frame
    (90, 172, 255),   # 3 frame highlight
    (255, 255, 255),  # 4 slat
    (213, 238, 255),  # 5 slat edge
    (148, 205, 255),  # 6 slat underside
]


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def norm(a):
    n = math.sqrt(dot(a, a))
    return scale(a, 1.0 / n)


def seg_dist(p, a, b):
    """Distance from p to segment ab and the segment parameter in [0, 1]."""
    ab = sub(b, a)
    t = max(0.0, min(1.0, dot(sub(p, a), ab) / dot(ab, ab)))
    d = sub(p, add(a, scale(ab, t)))
    return math.sqrt(dot(d, d)), t


def voxelise(colour_at, x_range, z_range, h_range):
    """Sample colour_at(x, z, h) at cell centres; returns {(x, z, h): colour}."""
    cells = {}
    for h in range(*h_range):
        for z in range(*z_range):
            for x in range(*x_range):
                c = colour_at(x + 0.5, z + 0.5, h + 0.5)
                if c:
                    cells[(x, z, h)] = c
    return cells


def write_cells(name, cells, palette):
    """Crop to the voxels, write the .vox and return the pack origin (px from the anchor NW corner)."""
    x0 = min(k[0] for k in cells)
    x1 = max(k[0] for k in cells) + 1
    z0 = min(k[1] for k in cells)
    z1 = max(k[1] for k in cells) + 1
    sz = max(k[2] for k in cells) + 1
    sx, sy = x1 - x0, z1 - z0
    data = bytearray(sx * sy * sz)
    for (x, z, h), c in cells.items():
        vy = sy - 1 - (z - z0)  # vy=0 is the south edge
        data[(h * sy + vy) * sx + (x - x0)] = c
    path = os.path.join(MODELS, name)
    n = write_vox(path, sx, sy, sz, data, palette)
    origin = (x0 + sx / 2.0, 0, z0 + sy / 2.0)
    print(f"wrote {path}: {sx}x{sy}x{sz}, {n} voxels, origin={origin[0]:g},0,{origin[2]:g}")
    return origin


# --- Umbrella (anchor: BG0 tile x=21 row 197, NW corner world px 168,1576) ---

FOOT = (27.0, 51.5, 0.0)       # pole foot: world (195, 1627.5) on the grass
RIM = (16.0, 51.5, 36.0)       # canopy rim centre, straight up the pole's line
RADIUS = 15.5                  # canopy radius: 31 px wide like the art
DOME = 8.0                     # apex height above the rim plane
SHELL = 0.95                   # half thickness of the canopy cloth
GORES = 8
AXIS = norm(sub(RIM, FOOT))    # tipped ~17 degrees west
E1 = norm((AXIS[2], 0.0, -AXIS[0]))  # in the x-h plane, across the tilt
E2 = (0.0, 1.0, 0.0)                 # south
LIGHT = norm((-0.6, -0.5, 1.0))      # the art's light: from the north-west, above


def canopy_w(r):
    """Height of the canopy cloth above the rim plane at radius r."""
    q = min(1.0, r / RADIUS)
    return DOME * (1.0 - q ** 1.45)


def umbrella_colour(x, z, h):
    p = (x, z, h)
    d = sub(p, RIM)
    w, u, v = dot(d, AXIS), dot(d, E1), dot(d, E2)
    r = math.hypot(u, v)
    ang = math.atan2(v, u)
    gore = int(math.floor((ang + math.pi) / (2 * math.pi / GORES) + 0.5)) % GORES
    red = gore % 2 == 0
    # Cloth: a shallow dome over the rim plane.
    if r <= RADIUS + 0.4:
        surf = canopy_w(r)
        if abs(w - surf) <= SHELL:
            if w < surf - 0.2:
                return 10 if r < RADIUS * 0.45 else 9
            slope = DOME * 1.45 * (min(1.0, r / RADIUS) ** 0.45) / RADIUS
            radial = norm(add(scale(E1, u), scale(E2, v))) if r > 1e-3 else (0.0, 0.0, 0.0)
            n = norm(add(AXIS, scale(radial, slope)))
            lit = dot(n, LIGHT) + (h3(int(x), int(z), int(h), 5) - 0.5) * 0.12
            if red:
                return 15 if lit > 0.93 else 1 if lit > 0.78 else 2 if lit > 0.45 else 3
            return 5 if lit > 0.78 else 6 if lit > 0.45 else 7
        # Valance: a scalloped skirt hanging from the rim, deepest mid-gore.
        if RADIUS - 0.7 <= r <= RADIUS + 0.4:
            mid = abs(((ang + math.pi) / (2 * math.pi / GORES) + 0.5) % 1.0 - 0.5) * 2  # 0 mid, 1 seam
            depth = 2.6 - 1.6 * mid
            if -depth <= w <= 0.0:
                return 4 if red else 8
    # Finial on the apex.
    tip = add(RIM, scale(AXIS, DOME + 1.0))
    dd = sub(p, tip)
    if dot(dd, dd) <= 1.3:
        return 14
    # Pole: foot to the canopy's underside, grey ferrule near the top.
    dist, t = seg_dist(p, FOOT, add(RIM, scale(AXIS, DOME - 1.0)))
    if dist <= 0.75:
        if w > -6.0:
            return 14
        side = dot(norm(sub(p, add(FOOT, scale(sub(RIM, FOOT), t)))) if dist > 1e-3 else (0, 0, 1), LIGHT)
        return 11 if side > 0.45 else 12 if side > -0.2 else 13
    # Ribs: thin stretchers from the runner to the canopy's underside.
    runner = add(RIM, scale(AXIS, -5.0))
    for k in range(GORES):
        a = (k + 0.5) * 2 * math.pi / GORES - math.pi
        rr = RADIUS * 0.62
        end = add(RIM, add(add(scale(E1, rr * math.cos(a)), scale(E2, rr * math.sin(a))),
                           scale(AXIS, canopy_w(rr) - 1.2)))
        dist, _ = seg_dist(p, runner, end)
        if dist <= 0.5:
            return 14
    return 0


# --- Lounger (anchor: BG1 tile x=19 row 203, NW corner world px 152,1624) ---

HINGE = (20.0, 12.5)                 # backrest/seat joint, mid-width
YAW = math.radians(28.0)             # long axis: east, turned toward south
LONG = (math.cos(YAW), math.sin(YAW))
WIDE = (-math.sin(YAW), math.cos(YAW))
SEAT_H = 6.0                         # seat top
SEAT_LEN = 28.0                      # hinge to foot end
BACK_LEN = 15.0
BACK_TILT = math.radians(52.0)
HALF_W = 7.0                         # rail centre lines at +-HALF_W
BASE_BACK = -9.5                     # base frame runs under the backrest
TUBE = 0.75
SLAT_PITCH = 3.6
SLAT_GAP = 1.2


def lounger_local(x, z):
    dx, dz = x - HINGE[0], z - HINGE[1]
    return dx * LONG[0] + dz * LONG[1], dx * WIDE[0] + dz * WIDE[1]


def lounger_colour(x, z, h):
    s, t = lounger_local(x, z)
    rail_h = SEAT_H - 0.6
    p = (s, t, h)
    back_top = (-BACK_LEN * math.cos(BACK_TILT), SEAT_H + BACK_LEN * math.sin(BACK_TILT) - 0.6)
    tubes = []
    for side in (-1, 1):
        tw = side * HALF_W
        tubes.append(((BASE_BACK, tw, rail_h), (SEAT_LEN, tw, rail_h), 2))                 # side rail
        tubes.append(((0.0, tw, rail_h), (back_top[0], tw, back_top[1]), 2))               # backrest side
        tubes.append(((BASE_BACK + 0.6, tw, rail_h), (back_top[0] - 0.4, tw, back_top[1] - 4.5), 1))  # prop strut
        for leg_s in (BASE_BACK + 1.0, SEAT_LEN - 1.0):
            tubes.append(((leg_s, tw, 0.4), (leg_s, tw, rail_h), 1))                        # leg
    tubes.append(((SEAT_LEN, -HALF_W, rail_h), (SEAT_LEN, HALF_W, rail_h), 2))             # foot rail
    tubes.append(((back_top[0], -HALF_W, back_top[1]), (back_top[0], HALF_W, back_top[1]), 2))  # head rail
    tubes.append(((BASE_BACK, -HALF_W, rail_h), (BASE_BACK, HALF_W, rail_h), 1))           # rear rail
    for a, b, c in tubes:
        if seg_dist(p, a, b)[0] <= TUBE:
            if c == 2 and h > rail_h + 0.3:
                return 3
            if c == 2 and h < rail_h - 0.3:
                return 1
            return c
    if abs(t) > HALF_W - 0.6:
        return 0
    # Seat slats: across the bed, one voxel thick, grass showing between them.
    if 0.6 <= s <= SEAT_LEN - 0.6 and SEAT_H - 1.0 <= h < SEAT_H:
        if (s - 0.6) % SLAT_PITCH < SLAT_PITCH - SLAT_GAP:
            return 5 if abs(t) > HALF_W - 1.6 else 4
        return 0
    # Backrest slats: the same boards on the incline.
    along = -s * math.cos(BACK_TILT) + (h - SEAT_H) * math.sin(BACK_TILT)
    off = s * math.sin(BACK_TILT) + (h - SEAT_H) * math.cos(BACK_TILT)
    if 0.6 <= along <= BACK_LEN - 0.4 and -0.95 <= off <= 0.15:
        if (along - 0.6) % SLAT_PITCH < SLAT_PITCH - SLAT_GAP:
            return 6 if off < -0.5 else (5 if abs(t) > HALF_W - 1.6 else 4)
    return 0


def main():
    o = write_cells("beach_umbrella.vox", voxelise(umbrella_colour, (-6, 40), (28, 76), (0, 52)),
                    UMBRELLA_PALETTE)
    print(f"  prop origin={o[0]:g},0,{o[2]:g}")
    path = os.path.join(MODELS, "beach_umbrella_pole_hidden.vox")
    write_vox(path, 1, 1, 1, bytearray(1), UMBRELLA_PALETTE)
    print(f"wrote {path}: empty")
    o = write_cells("beach_lounger.vox", voxelise(lounger_colour, (0, 56), (-4, 44), (0, 24)),
                    LOUNGER_PALETTE)
    print(f"  prop origin={o[0]:g},0,{o[2]:g}")


if __name__ == "__main__":
    main()
