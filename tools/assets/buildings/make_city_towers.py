#!/usr/bin/env python3
"""Generate the three lettered white city towers (A, B, C) for area 4/6.

With origin=4,0,-28 on the door anchor, vx=52 is the door centre and vy=0 is
the south edge of the walk map's door row.

Run from the repository root:
  python3 tools/assets/buildings/make_city_towers.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import clamp, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "buildings")
SX, SY = 104, 88
CX, CY = 52.0, 52.0     # body ellipse centre (world z = 308)
RX, RY = 50.0, 32.0     # body ellipse semi-axes

# Sampled from the area 4/6 tower tiles.
PALETTE = [
    # 1..8: white -> grey wall/dome ramp
    (255, 255, 255),  # 1
    (246, 246, 246),  # 2
    (238, 238, 238),  # 3
    (222, 222, 222),  # 4
    (206, 206, 206),  # 5
    (189, 189, 189),  # 6
    (172, 172, 172),  # 7
    (156, 156, 156),  # 8
    (123, 123, 123),  # 9: seam / base shadow
    # 10..14: blue glass (windows=10-14, glows at night)
    (213, 238, 255),  # 10
    (148, 205, 255),  # 11
    (90, 172, 255),   # 12
    (32, 98, 205),    # 13
    (32, 98, 172),    # 14
    (0, 57, 123),     # 15: navy window frame
    (255, 32, 65),    # 16: red letter
    (41, 41, 41),     # 17: dark door opening
    (65, 65, 65),     # 18: opening shadow
    (213, 213, 255),  # 19: lit opening floor
    (148, 148, 255),  # 20: opening floor shade
]
WHITE0, SEAM, GLASS0, FRAME, RED, DARK, DARK2, FLOOR_HI, FLOOR_LO = 1, 9, 10, 15, 16, 17, 18, 19, 20
WINDOWS = "10-14"

# Light from the upper west-south, as the art shades the towers.
_L = (-0.45, -0.55, 0.70)
_LN = math.sqrt(sum(c * c for c in _L))
LX, LY, LZ = (c / _LN for c in _L)

PANELS = 10                   # pilaster ribs between the window panels
PANEL_DEG = 360.0 / PANELS    # the front panel is centred on the door
LETTER_TOP = 65

# Red letters from the art (row 0 = top), 24 columns with column 12 on the door axis.
LETTERS = {
    "a": [
        "........#########.......",
        "........#########.......",
        "........#########.......",
        "........####.#####......",
        "........####.#####......",
        "........####.#####......",
        "........####.#####......",
        "........###...#####.....",
        "........###...#####.....",
        "........###...#####.....",
        "........###########.....",
        "........###########.....",
        "........############....",
        "........##.....#####....",
        "........##.....#####....",
        "........##.....#####....",
    ],
    "b": [
        "......###########.......",
        "......############......",
        "......#############.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#############.....",
        "......##########........",
        "......############......",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#############.....",
        "......#############.....",
        "......############......",
    ],
    "c": [
        ".........#######........",
        ".......###########......",
        "......#############.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####.............",
        "......#####.............",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......#####...#####.....",
        "......############......",
        ".......###########......",
        ".........#######........",
    ],
}


def shade(nx, ny, nz, bias=0.0):
    """White ramp index for a surface normal (vox axes: +x east, +y north, +z up)."""
    d = nx * LX + ny * LY + nz * LZ
    v = clamp(0.62 + 0.42 * d + bias, 0.0, 1.0)
    return WHITE0 + min(7, int((1.0 - v) * 8.0))


def glass(z, b0, b1, t_off):
    """Glass ramp: bright sky reflection at the top of a tier, deep blue below, a diagonal glint."""
    f = (z - b0) / max(1.0, b1 - b0 - 1.0)
    if abs((1.0 - f) * 6.0 - t_off) < 0.9:
        return GLASS0
    return GLASS0 + 1 + min(3, int(f * 4.0))


def plan_angle(dx, dy):
    """Parametric ellipse angle in degrees, 0 = south (door), positive east."""
    return math.degrees(math.atan2(dx / RX, -dy / RY))


def to_panel(t):
    """Degrees from the nearest rib, and the panel's centre angle."""
    k = math.floor((t + PANEL_DEG / 2.0) / PANEL_DEG)
    centre = k * PANEL_DEG
    return PANEL_DEG / 2.0 - abs(t - centre), centre


def build(wall, dome_h, tiers, ribs=True, seams=(), cornice=True):
    """Build tower voxels; `ribs` adds pilasters and `seams` places 1-px grey band lines."""
    sz = wall + dome_h + 2
    data = bytearray(SX * SY * sz)
    sxy = SX * SY

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < sz:
            data[z * sxy + y * SX + x] = c

    # 1. Round body, ribs and base, column by column (the plan repeats up the wall).
    for y in range(SY):
        dy = (y + 0.5) - CY
        for x in range(SX):
            dx = (x + 0.5) - CX
            e = math.hypot(dx / RX, dy / RY)
            if e > 1.08:
                continue
            r_loc = math.hypot(dx, dy) / max(e, 1e-6)
            depth = (1.0 - e) * r_loc        # px inside the wall surface (< 0: outside)
            gx, gy = dx / (RX * RX), dy / (RY * RY)
            gl = math.hypot(gx, gy) or 1.0
            nx, ny = gx / gl, gy / gl
            t = plan_angle(dx, dy)
            rib_deg, centre = to_panel(t)
            rib = ribs and rib_deg < 3.2
            front = abs(centre) < 1.0
            for z in range(sz):
                if z < 6:
                    # Grey plinth, 2 px proud of the wall.
                    if depth < -2.2:
                        continue
                    c = 6 if z == 5 else (9 if z == 0 else 7)
                    put(x, y, z, c)
                    continue
                if z >= wall + 6 or (z >= wall and not rib):
                    continue
                if rib:
                    if depth < -2.0:
                        continue
                    c = shade(nx, ny, 0.05, -0.10)
                    if rib_deg > 2.6:
                        c = min(9, c + 1)          # crisp rib edge line
                    if z >= wall + 4:
                        c = shade(0.0, 0.0, 1.0, -0.05)  # rib cap
                    put(x, y, z, c)
                    continue
                if depth < 0.0:
                    continue
                c = shade(nx, ny, 0.0)
                if cornice and wall - 4 <= z < wall - 1:
                    c = min(9, c + 1)              # cornice band under the dome
                if z in seams:
                    c = min(9, c + 3)              # band line round a plain wall
                # Ribbon window tiers in every panel but the plain front one.
                if not front and depth < 2.6:
                    for b0, b1 in tiers:
                        if b0 <= z < b1 and rib_deg > 5.0:
                            edge = z in (b0, b1 - 1) or rib_deg < 6.2
                            if depth < 1.5:
                                c = FRAME if edge else 0
                            else:
                                c = glass(z, b0, b1, (t - centre) / 3.0)
                            break
                put(x, y, z, c)

    # 2. Dome on the wall: half ellipsoid with its own windows and a cap ring.
    for z in range(wall, wall + dome_h + 1):
        dzn = (z + 0.5 - wall) / dome_h
        if dzn >= 1.0:
            continue
        s = math.sqrt(1.0 - dzn * dzn)
        for y in range(SY):
            dy = (y + 0.5) - CY
            if abs(dy) > RY * s + 1:
                continue
            for x in range(SX):
                dx = (x + 0.5) - CX
                ep = math.hypot(dx / RX, dy / RY)
                e3 = math.sqrt(ep * ep + dzn * dzn)
                if e3 > 1.0:
                    continue
                depth = (1.0 - e3) * 40.0
                gx, gy, gz = dx / (RX * RX), dy / (RY * RY), (z + 0.5 - wall) / (dome_h * dome_h)
                gl = math.sqrt(gx * gx + gy * gy + gz * gz) or 1.0
                c = shade(gx / gl, gy / gl, gz / gl, 0.10)
                if depth < 1.5 and 0.50 <= ep <= 0.54:
                    c = min(9, c + 2)              # cap ring
                t = plan_angle(dx, dy)
                for wt in (-54.0, 54.0, -126.0, 126.0):
                    off = abs(t - wt)
                    if off < 13.0 and wall + 4 <= z < wall + 16 and depth < 2.6:
                        edge = z in (wall + 4, wall + 15) or off > 11.6
                        if depth < 1.5:
                            c = FRAME if edge else 0
                        else:
                            c = glass(z, wall + 4, wall + 16, (t - wt) / 4.0)
                        break
                put(x, y, z, c)

    # 3. South arched door portal: the walk map's door frame (x -5..-1 tiles,
    #    rows 42..44) with a hollow dark opening for the game's door sprite.
    spring = 27.0
    half_out, half_in = 17.0, 11.0
    vy_front, vy_back, vy_wall = 1, 26, 12     # opening recess runs vy 1..11

    def arch(dx, zc, half):
        if zc <= spring:
            return abs(dx) / half
        return math.hypot(dx / half, (zc - spring) / half)

    for y in range(vy_front, vy_back + 1):
        for z in range(0, int(spring + half_out) + 1):
            zc = z + 0.5
            for x in range(int(CX - half_out) - 1, int(CX + half_out) + 2):
                dx = (x + 0.5) - CX
                d_out = arch(dx, zc, half_out - (0.8 if y == vy_front else 0.0))
                if d_out > 1.0:
                    continue
                d_in = arch(dx, zc, half_in)
                if d_in < 1.0:
                    if y < vy_wall:
                        if z == 0:
                            c = FLOOR_HI if y < 5 else FLOOR_LO
                        elif z == 1 and y == vy_front:
                            c = 6                  # grey threshold step
                        else:
                            c = 0
                    else:
                        c = DARK if z > 0 else DARK2
                    put(x, y, z, c)
                    continue
                if zc > spring:
                    a = math.atan2(zc - spring, dx)
                    nx, nz = math.cos(a), math.sin(a)
                else:
                    nx, nz = (1.0 if dx > 0 else -1.0), 0.0
                ny = -1.0 if y == vy_front else -0.15
                nl = math.sqrt(nx * nx + ny * ny + nz * nz)
                c = shade(nx / nl, ny / nl, nz / nl)
                if y == vy_front and d_in < 1.16:
                    c = 7                          # grey reveal round the opening
                elif y > vy_front and d_in < 1.12:
                    c = DARK2 if y < vy_wall else c
                elif y == vy_front and d_out > 0.93:
                    c = 6                          # outer moulding
                if z < 2:
                    c = 8
                put(x, y, z, c)

    entrances.ajar(entrances.indexed(data, SX, SY, PALETTE), 41, 6, 22, 38, 14, entrances.TILES, arch=11)
    return sz, hollow_interior(SX, SY, sz, data)


def paint_letter(data, sz, letter):
    """Paint the red letter on the front panel's frontmost surface, like the GBA art."""
    out = bytearray(data)
    sxy = SX * SY
    for row, line in enumerate(LETTERS[letter]):
        z = LETTER_TOP - row
        for col, ch in enumerate(line):
            if ch != "#":
                continue
            x = int(CX) + col - 12
            for y in range(SY):
                i = z * sxy + y * SX + x
                if out[i]:
                    out[i] = RED
                    break
    assert z >= 0 and sz > LETTER_TOP
    return out


def main():
    tall_sz, tall = build(144, 34, [(52, 64), (84, 96), (116, 128)])
    short_sz, short = build(88, 30, [(52, 64)])
    for name, sz, body in (("a", short_sz, short), ("b", tall_sz, tall), ("c", tall_sz, tall)):
        path = os.path.join(OUT_DIR, f"city_tower_{name}.vox")
        n = write_vox(path, SX, SY, sz, paint_letter(body, sz, name), PALETTE + entrances.COLORS)
        print(f"wrote {path}: {SX}x{SY}x{sz}, {n} voxels")


if __name__ == "__main__":
    main()
