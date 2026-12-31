#!/usr/bin/env python3
"""Generate the Capsule Corp courtyard fountain and stone columns in assets/models/buildings/.

Run from the repository root:
  python3 tools/assets/buildings/make_capsule_fountain.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h2, h3, write_vox  # noqa: E402

OUT_FOUNTAIN = os.path.join("assets", "models", "buildings", "capsule_fountain.vox")
OUT_COLUMN = os.path.join("assets", "models", "buildings", "capsule_column.vox")

# Sampled from Capsule Corp courtyard marble and fountain tiles.
PALETTE = [
    # 1..8: Cool carved marble / cut stone ramp (darkest crevice -> bright specular rim)
    (41, 41, 43),     # 1: deep shadow / plinth crevice
    (65, 65, 68),     # 2: dark carved stone / drop shadow
    (90, 90, 94),     # 3: shaded stone recess
    (123, 123, 126),  # 4: mid-dark marble
    (156, 156, 158),  # 5: mid marble
    (189, 189, 192),  # 6: main light GBA stone
    (222, 222, 224),  # 7: sunlit marble coping
    (246, 242, 238),  # 8: bright marble rim highlight

    # 9..15: Sparkling fountain water & white spray froth
    (28, 84, 162),    # 9: deep pool blue
    (48, 122, 206),   # 10: mid pool blue
    (78, 162, 238),   # 11: bright azure water
    (128, 202, 250),  # 12: sunlit cyan ripple
    (178, 226, 255),  # 13: pale sky-blue shimmer
    (213, 238, 255),  # 14: bright GBA water glint
    (252, 254, 255),  # 15: white splash foam
]

(ST_CREV, ST_DARK, ST_SHADE, ST_MIDDARK, ST_MID, ST_LIGHT, ST_HI, ST_SPEC) = range(1, 9)
(W_DEEP, W_MID, W_AZURE, W_CYAN, W_PALE, W_GLINT, W_FOAM) = range(9, 16)

_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen


def stone_col(shade):
    idx = int(round(clamp(shade, 0.0, 1.0) * 6.0)) + 2
    return int(clamp(idx, ST_DARK, ST_SPEC))


def build_column():
    """Classical stepped stone pedestal/column (32x26x24 px)."""
    sx, sy, sz = 32, 26, 24
    data = bytearray(sx * sy * sz)
    sxy = sx * sy
    cx, cy = sx * 0.5, sy * 0.5

    def put(x, y, z, col):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[z * sxy + y * sx + x] = col

    for z in range(sz):
        # Determine half-widths (hx, hy) per architectural tier
        if z == 0:
            hx, hy, bevel = 15.2, 12.2, 1.5
        elif z <= 4:
            hx, hy, bevel = 14.0, 11.0, 1.2
        elif z == 5:
            # Beveled plinth top step
            hx, hy, bevel = 12.8, 10.0, 1.0
        elif z == 6:
            # Recessed shadow neck groove above plinth
            hx, hy, bevel = 9.2, 7.6, 0.8
        elif z <= 14:
            # Central classical pedestal shaft
            hx, hy, bevel = 9.8, 8.0, 1.2
        elif z == 15:
            # Flared collar under capital
            hx, hy, bevel = 11.8, 9.6, 1.2
        elif z == 16:
            # Lower architrave molding
            hx, hy, bevel = 14.2, 11.2, 1.2
        elif z <= 21:
            # Bold overhanging square classical capital slab
            hx, hy, bevel = 15.5, 11.8, 1.0
        elif z == 22:
            hx, hy, bevel = 15.0, 11.4, 1.2
        else:
            # Top beveled cap surface (z == 23)
            hx, hy, bevel = 14.2, 10.6, 1.4

        for y in range(sy):
            dy = (y + 0.5) - cy
            ay = abs(dy)
            for x in range(sx):
                dx = (x + 0.5) - cx
                ax = abs(dx)
                if ax > hx or ay > hy:
                    continue
                # Chamfer corners cleanly
                if (ax - (hx - bevel)) + (ay - (hy - bevel)) > bevel * 1.15:
                    continue

                # Hollow interior seal (keep solid floor/cap + 2 px shell)
                on_edge = (ax > hx - 2.0 or ay > hy - 2.0)
                if not on_edge and z not in (0, 5, 15, 16, 22, 23):
                    put(x, y, z, ST_CREV)
                    continue

                # Recessed decorative panels on the central shaft (z=8..13)
                in_panel = False
                if 8 <= z <= 13:
                    if ax > hx - 1.1 and ay < hy - 2.4:
                        in_panel = True
                    elif ay > hy - 1.1 and ax < hx - 2.6:
                        in_panel = True
                    if in_panel and (ax > hx - 0.65 or ay > hy - 0.65):
                        # Carve 1-px shallow recess inside panel
                        continue

                # Compute lighting shade
                nx = (1.0 if dx > 0 else -1.0) if ax >= hx - 1.2 else 0.0
                ny = (1.0 if dy > 0 else -1.0) if ay >= hy - 1.2 else 0.0
                nz = 1.0 if z in (5, 22, 23) else (0.35 if z in (15, 16) else 0.05)
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
                ndotl = (nx * SUN_X + ny * SUN_Y + nz * SUN_Z) / nl

                grain = (h3(x, y, z, 23) - 0.5) * 0.08
                shade = 0.58 + 0.30 * ndotl + grain

                # Crisp architectural trim & shadow grooves matching GBA art
                if z == 0:
                    col = ST_DARK
                elif z == 6:
                    col = ST_SHADE if ndotl > 0.0 else ST_DARK
                elif z == 16 and on_edge:
                    col = ST_MIDDARK if dy < 0 else ST_MID
                elif z == 19 and on_edge:
                    # Subtle horizontal reveal line across the capital face
                    col = ST_MIDDARK if dy < 0 else ST_MID
                elif z == 23:
                    # Bright sunlit top slab with recessed inner square line
                    inner_line = (abs(ax - (hx - 2.6)) < 0.65 and ay <= hy - 2.2) or (
                        abs(ay - (hy - 2.4)) < 0.65 and ax <= hx - 2.4
                    )
                    col = ST_MID if inner_line else (ST_SPEC if ndotl > 0.45 else ST_HI)
                elif in_panel:
                    col = ST_SHADE if (z in (8, 13)) else ST_MIDDARK
                else:
                    col = stone_col(shade)
                put(x, y, z, col)

    return sx, sy, sz, data


def build_fountain():
    """Two-tiered circular Capsule Corp marble fountain (64x54x23 px)."""
    sx, sy, sz = 64, 54, 23
    data = bytearray(sx * sy * sz)
    sxy = sx * sy
    cx, cy = sx * 0.5, sy * 0.5

    def put(x, y, z, col):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[z * sxy + y * sx + x] = col

    def water_color(r, dx, dy, x, y, foam_r=0.0):
        ripple = math.sin(r * 1.15)
        sky = clamp((dy + 8.0) / 26.0 - dx * 0.015, 0.0, 1.0)
        n = (h2(x, y, 47) - 0.5) * 0.18
        if foam_r > 0.0 and r < foam_r + (h2(x, y, 11) - 0.5) * 2.2:
            return W_FOAM if r < foam_r - 1.2 else W_GLINT
        v = 0.38 + 0.36 * sky + 0.16 * ripple + n
        if v > 0.84:
            return W_GLINT
        if v > 0.70:
            return W_PALE
        if v > 0.55:
            return W_CYAN
        if v > 0.38:
            return W_AZURE
        if v > 0.22:
            return W_MID
        return W_DEEP

    # ---- 1. Outer lower circular stone basin (z=0..10) ----
    # Elliptical slightly in Y (ry=25.5 vs rx=31.0) to match the 8x7-tile walk footprint cleanly.
    for z in range(0, 11):
        if z == 0:
            rx_o, ry_o, rx_i, ry_i = 31.2, 25.5, 0.0, 0.0
        elif z == 1:
            rx_o, ry_o, rx_i, ry_i = 30.6, 25.0, 0.0, 0.0
        elif z <= 7:
            rx_o, ry_o, rx_i, ry_i = 29.4, 24.0, 24.6, 19.6
        elif z == 8:
            # Corbel step out under coping rim
            rx_o, ry_o, rx_i, ry_i = 30.4, 24.8, 24.6, 19.6
        elif z == 9:
            # Thick rounded outer marble coping rim
            rx_o, ry_o, rx_i, ry_i = 31.2, 25.5, 24.0, 19.2
        else:
            # z == 10: beveled top crown of outer coping rim
            rx_o, ry_o, rx_i, ry_i = 30.2, 24.6, 24.8, 19.8

        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                d_out = math.hypot(dx / rx_o, dy / ry_o)
                if d_out > 1.0:
                    continue
                d_in = math.hypot(dx / rx_i, dy / ry_i) if rx_i > 0.0 else 2.0
                if d_in < 1.0:
                    # Lower basin pool water at z=7, solid dark floor below
                    if z < 7:
                        put(x, y, z, ST_CREV if z <= 1 else W_DEEP)
                    elif z == 7:
                        r = math.hypot(dx, dy)
                        # White splash foam ring where water cascades from the upper bowl (r~19..21)
                        cascade = abs(math.hypot(dx / 20.5, dy / 16.5) - 1.0) < 0.11
                        if cascade and h2(x, y, 31) > 0.35:
                            put(x, y, z, W_FOAM if h2(x, y, 5) > 0.45 else W_GLINT)
                        else:
                            put(x, y, z, water_color(r, dx, dy, x, y))
                    continue

                ang = math.atan2(dy, dx)
                ang01 = (ang + math.pi) / (2.0 * math.pi)
                flute = math.sin(ang * 16.0)
                nx, ny = math.cos(ang), math.sin(ang)
                nz = 0.90 if z == 10 else (0.30 if z == 9 else 0.05)
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
                ndotl = (nx * SUN_X + ny * SUN_Y + nz * SUN_Z) / nl

                # Subtle stone block seams around the basin & coping wedges
                n_blk = 16
                bf = ang01 * n_blk + (0.5 if (z // 4) % 2 else 0.0)
                frac = bf - math.floor(bf)
                seam = (frac < 0.07 or frac > 0.93) and (z <= 7 or z >= 9)
                shade = 0.62 + 0.28 * ndotl + 0.05 * flute + (h3(x, y, z, 7) - 0.5) * 0.06
                if seam:
                    shade -= 0.16
                if z == 0:
                    col = ST_DARK
                elif z == 10:
                    col = ST_SPEC if ndotl > 0.35 else ST_HI
                elif z == 9 and d_out > 0.92:
                    col = stone_col(shade + 0.08)
                else:
                    col = stone_col(shade)
                put(x, y, z, col)

    # ---- 2. Elevated central upper stone bowl (z=7..22) ----
    # Slightly shifted 2 px north (cy_up = cy + 2.0) to match the 2D art's composition.
    cy_up = cy + 2.0
    for z in range(7, sz):
        if z <= 11:
            # Fluted supporting central pedestal rising from the lower pool
            rx_o, ry_o, rx_i, ry_i = 17.5, 14.2, 0.0, 0.0
        elif z <= 14:
            # Graceful curved flare outward to the upper basin
            t = (z - 11) / 3.0
            rx_o = 17.5 + 3.0 * t
            ry_o = 14.2 + 2.4 * t
            rx_i = 14.5 + 1.5 * t
            ry_i = 11.5 + 1.2 * t
        elif z <= 19:
            # Upper circular stone bowl wall
            rx_o, ry_o, rx_i, ry_i = 20.5, 16.6, 16.2, 13.0
        elif z == 20:
            # Overhanging upper bowl lip
            rx_o, ry_o, rx_i, ry_i = 21.4, 17.4, 15.8, 12.6
        elif z == 21:
            rx_o, ry_o, rx_i, ry_i = 21.2, 17.2, 16.0, 12.8
        else:
            # z == 22: bright beveled top rim of upper bowl
            rx_o, ry_o, rx_i, ry_i = 20.2, 16.4, 16.6, 13.4

        for y in range(sy):
            dy = (y + 0.5) - cy_up
            for x in range(sx):
                dx = (x + 0.5) - cx
                d_out = math.hypot(dx / rx_o, dy / ry_o)
                if d_out > 1.0:
                    continue
                d_in = math.hypot(dx / rx_i, dy / ry_i) if rx_i > 0.0 else 2.0
                if d_in < 1.0:
                    # Upper water basin surface at z=19 (recessed 3 px below z=22 rim)
                    if z < 19:
                        put(x, y, z, ST_CREV if z <= 12 else W_DEEP)
                    elif z == 19:
                        r = math.hypot(dx, dy)
                        put(x, y, z, water_color(r, dx, dy, x, y, foam_r=6.8))
                    continue

                ang = math.atan2(dy, dx)
                flute = math.sin(ang * 12.0)
                nx, ny = math.cos(ang), math.sin(ang)
                nz = 0.95 if z == 22 else (0.35 if z >= 20 else 0.08)
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
                ndotl = (nx * SUN_X + ny * SUN_Y + nz * SUN_Z) / nl
                shade = 0.64 + 0.28 * ndotl + 0.05 * flute + (h3(x, y, z, 17) - 0.5) * 0.05
                if z == 22:
                    col = ST_SPEC if ndotl > 0.30 else ST_HI
                elif z in (15, 20) and d_out > 0.90:
                    col = stone_col(shade - 0.10 if z == 15 else shade + 0.08)
                else:
                    col = stone_col(shade)
                put(x, y, z, col)

    # ---- 3. Carved East & West vertical stone brackets / side spouts (matching 2D art!) ----
    for side in (-1, 1):
        bx = cx + side * 20.5
        for z in range(10, 21):
            for y in range(int(cy_up - 3), int(cy_up + 4)):
                for x in range(int(bx - 2), int(bx + 3)):
                    dx = x + 0.5 - bx
                    dy = y + 0.5 - cy_up
                    if abs(dy) > 2.4 or abs(dx) > 2.0:
                        continue
                    col = ST_DARK if (z in (10, 20) or abs(dy) > 1.7) else (
                        ST_MID if side > 0 else ST_LIGHT
                    )
                    put(x, y, z, col)

    # ---- 4. Central carved stone water nozzle rising from the upper pool ----
    for z in range(18, 23):
        r_noz = 4.6 - 0.45 * (z - 18)
        for y in range(int(cy_up - 6), int(cy_up + 7)):
            dy = (y + 0.5) - cy_up
            for x in range(int(cx - 6), int(cx + 7)):
                dx = (x + 0.5) - cx
                r = math.hypot(dx, dy)
                if r > r_noz:
                    continue
                if z == 22 and r < 2.2:
                    put(x, y, z, W_FOAM)
                elif z >= 21 and r < 3.0:
                    put(x, y, z, W_GLINT)
                else:
                    put(x, y, z, ST_HI if dx <= 0 else ST_MID)

    return sx, sy, sz, data


def main():
    sx, sy, sz, data = build_fountain()
    nf = write_vox(OUT_FOUNTAIN, sx, sy, sz, data, PALETTE)
    print(f"wrote {OUT_FOUNTAIN}: {sx}x{sy}x{sz}, {nf} voxels")

    cx, cy, cz, cdata = build_column()
    nc = write_vox(OUT_COLUMN, cx, cy, cz, cdata, PALETTE)
    print(f"wrote {OUT_COLUMN}: {cx}x{cy}x{cz}, {nc} voxels")


if __name__ == "__main__":
    main()
