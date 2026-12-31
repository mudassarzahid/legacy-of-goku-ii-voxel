#!/usr/bin/env python3
"""Generate the Mount Paozu stone well (assets/models/props/well.vox).

Run from the repository root:
  python3 tools/assets/props/make_well.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h2, write_vox  # noqa: E402

SX, SY, SZ = 30, 30, 13
CX = SX * 0.5
CY = SY * 0.5

# Normalized sun direction in .vox axes (+x east, +y north, +z up)
_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen

# Sampled from Mount Paozu stone well tiles.
PALETTE = [
    # 1..7: Weathered cut-stone grey blocks & dark mortar
    (46, 48, 52),     # 1: deep shaft shadow / mortar crevice
    (65, 65, 68),     # 2: dark mortar / wet inner stone
    (90, 90, 94),     # 3: shaded masonry stone
    (123, 123, 126),  # 4: mid-dark stone
    (156, 156, 158),  # 5: mid ashlar stone
    (189, 189, 190),  # 6: main light GBA well stone
    (222, 222, 224),  # 7: sunlit coping crest highlight
    (242, 242, 244),  # 8: crisp rim specular glint

    # 9..15: Recessed well water (dark slate shade -> sky-blue & lavender shimmer)
    (44, 52, 58),     # 9: deep shaded water
    (66, 78, 86),     # 10: dark slate water
    (92, 114, 126),   # 11: mid cool well water
    (123, 164, 172),  # 12: GBA cyan-teal water shimmer
    (152, 186, 196),  # 13: bright ripple reflection
    (172, 164, 205),  # 14: GBA lavender sky glint
    (205, 198, 232),  # 15: bright specular water sparkle

    # 16..19: Mount Paozu base moss & grass tufts
    (65, 106, 8),     # 16: deep moss shadow
    (74, 98, 49),     # 17: olive stone moss
    (106, 131, 65),   # 18: mossy stone blend
    (123, 148, 8),    # 19: Mount Paozu grass tuft
    (156, 180, 41),   # 20: sunlit grass tip
]

(STONE_CREVICE, STONE_MORTAR, STONE_DARK, STONE_MIDDARK, STONE_MID, STONE_MAIN, STONE_HI, STONE_GLINT) = range(1, 9)
(WATER_DEEP, WATER_DARK, WATER_MID, WATER_TEAL, WATER_BRIGHT, WATER_LAV, WATER_SPARKLE) = range(9, 16)
(MOSS_DEEP, MOSS_OLIVE, MOSS_STONE, GRASS_MAIN, GRASS_HI) = range(16, 21)


def stone_color(shade):
    idx = int(round(clamp(shade, 0.0, 1.0) * 6.0)) + 2
    return int(clamp(idx, STONE_MORTAR, STONE_GLINT))


def build_well():
    data = bytearray(SX * SY * SZ)
    sxy = SX * SY

    water_z = 7  # recessed 5 px below top rim (z=12): clearly deep yet visible at low pitch

    for z in range(SZ):
        z_off = z * sxy
        for y in range(SY):
            dy = (y + 0.5) - CY  # +y north, -y south
            y_off = z_off + y * SX
            for x in range(SX):
                dx = (x + 0.5) - CX  # +x east, -x west
                r = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)  # [-pi, pi]
                ang01 = (ang + math.pi) / (2.0 * math.pi)  # [0, 1)

                # ---- Interior shaft & recessed water surface ----
                if r <= 8.7:
                    if z < water_z:
                        # Solid dark plug underneath the water so there are never hollow bottom leaks
                        data[y_off + x] = STONE_CREVICE if z == 0 else WATER_DEEP
                    elif z == water_z:
                        # Shimmering recessed water matching the GBA art:
                        # dark cool slate near the shadowed south/east walls, bright cyan &
                        # lavender sky reflections across the central & northern pool.
                        # Concentric ripple ring
                        ripple = math.sin(r * 1.45 - 0.6)
                        # Sky reflection bias towards the sunlit north/NW half (dy > -2)
                        sky = clamp((dy + 3.5) / 10.5 - dx * 0.03, 0.0, 1.0)
                        noise = (h2(x, y, 71) - 0.5) * 0.22
                        # Edge shadow right against the stone wall
                        edge_ao = clamp((8.7 - r) / 2.2, 0.0, 1.0)
                        v = sky * 0.68 + (ripple * 0.16 + 0.16) * edge_ao + noise
                        if r > 7.6 and dy < 1.5:
                            col = WATER_DEEP
                        elif v > 0.80 and dy > 1.5 and r < 7.0:
                            col = WATER_SPARKLE
                        elif v > 0.68 and dy > 0.5:
                            col = WATER_LAV if h2(x, y, 13) > 0.45 else WATER_BRIGHT
                        elif v > 0.52:
                            col = WATER_TEAL
                        elif v > 0.34:
                            col = WATER_MID
                        elif v > 0.18:
                            col = WATER_DARK
                        else:
                            col = WATER_DEEP
                        data[y_off + x] = col
                    continue

                # ---- Cylindrical well masonry & overhanging coping rim ----
                # Determine outer & inner radius per vertical band
                if z == 0:
                    r_out_base, r_in = 13.8, 8.7
                elif z <= 9:
                    r_out_base, r_in = 13.1, 8.7
                elif z == 10:
                    # Corbel step out under the coping lip
                    r_out_base, r_in = 14.0, 8.7
                elif z == 11:
                    # Main thick overhanging stone coping rim
                    r_out_base, r_in = 14.5, 8.5
                else:
                    # z == 12: top beveled crown of the coping rim
                    r_out_base, r_in = 13.8, 8.9

                # Ashlar block coordinates
                if z <= 9:
                    course = z // 3
                    n_blocks = 12
                    phase = (course & 1) * 0.5
                    bf = ang01 * n_blocks + phase
                    bi = int(math.floor(bf)) % n_blocks
                    frac = bf - math.floor(bf)
                    is_h_mortar = (z in (3, 6, 9))
                    is_v_mortar = (frac < 0.09 or frac > 0.91)
                    # Subtle per-stone radial bump for genuine sculpted voxel masonry
                    bump = (h2(bi, course, 31) - 0.5) * 0.55
                    if is_v_mortar or is_h_mortar:
                        bump -= 0.35
                else:
                    # Coping rim: 12 radial wedge capstones
                    course = 4
                    n_blocks = 12
                    bf = ang01 * n_blocks + 0.25
                    bi = int(math.floor(bf)) % n_blocks
                    frac = bf - math.floor(bf)
                    is_h_mortar = (z == 10)
                    is_v_mortar = (frac < 0.08 or frac > 0.92)
                    bump = (h2(bi, 99, 17) - 0.5) * 0.30
                    if is_v_mortar and z >= 11:
                        bump -= 0.25

                r_out = r_out_base + bump

                # ---- Small mossy grass tufts tucked around the stone footing ----
                if z <= 2 and r > r_out and r <= 14.8:
                    # Organic patchy tufts, especially along the SW & SE base as in 2D art
                    tuft_noise = h2(x, y, 109)
                    south_bias = 0.22 if dy < 1.0 else -0.05
                    max_r = 14.8 if z == 0 else (14.2 if z == 1 else 13.6)
                    if r <= max_r and tuft_noise + south_bias > (0.48 + z * 0.22):
                        if z == 2 or tuft_noise > 0.78:
                            col = GRASS_HI if (-dx + dy > 0) else GRASS_MAIN
                        elif tuft_noise > 0.60:
                            col = MOSS_STONE
                        else:
                            col = MOSS_OLIVE if z == 1 else MOSS_DEEP
                        data[y_off + x] = col
                    continue

                if r < r_in or r > r_out:
                    continue

                # ---- Surface lighting & weathered stone coloration ----
                nx = dx / max(r, 1e-4)
                ny = dy / max(r, 1e-4)
                # Inner shaft wall faces inward; outer wall faces outward; top coping faces up
                if r <= r_in + 1.1 and z < 11:
                    # Shaded damp interior stone shaft
                    in_ndotl = (-nx) * SUN_X + (-ny) * SUN_Y + 0.25 * SUN_Z
                    depth_fade = clamp((z - water_z + 1.5) / 5.0, 0.0, 1.0)
                    if z == water_z + 1:
                        # Damp dark waterline band right above the water
                        col = STONE_CREVICE if in_ndotl < 0.1 else STONE_MORTAR
                    else:
                        s = 0.12 + 0.38 * depth_fade + 0.22 * in_ndotl
                        if is_v_mortar or is_h_mortar:
                            s -= 0.18
                        col = stone_color(s)
                elif z == 12 or (z == 11 and r <= 13.7):
                    # Top of the curved stone coping rim
                    sun_side = nx * SUN_X + ny * SUN_Y
                    block_var = (h2(bi, 5, 43) - 0.5) * 0.14
                    grain = (h2(x, y, 59) - 0.5) * 0.08
                    s = 0.68 + 0.22 * sun_side + block_var + grain
                    if is_v_mortar:
                        s -= 0.28
                    if r < r_in + 0.9:
                        # Subtle beveled inner lip highlight
                        s += 0.06
                    col = stone_color(s)
                else:
                    # Exterior cylindrical ashlar stone wall & coping rim outer face
                    nz = 0.25 if z == 11 else (-0.25 if z == 10 else 0.05)
                    ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
                    block_var = (h2(bi, course, 23) - 0.5) * 0.18
                    grain = (h2(x, y, z * 13 + 7) - 0.5) * 0.09
                    base_ao = 0.22 * (1.0 - clamp(z / 3.0, 0.0, 1.0))
                    # Under-lip shadow just below the overhanging coping rim
                    lip_shadow = 0.20 if z == 9 else 0.0
                    s = 0.52 + 0.36 * ndotl + block_var + grain - base_ao - lip_shadow
                    if is_v_mortar:
                        s -= 0.24
                    if is_h_mortar and z <= 9:
                        s -= 0.16
                    # Subtle moss specks creeping onto the lowest stone course
                    if z <= 1 and h2(x, y, 211) > 0.72 and r > r_out - 1.3:
                        col = MOSS_STONE if s > 0.38 else MOSS_OLIVE
                    else:
                        col = stone_color(s)

                data[y_off + x] = col

    return data


def main():
    out = os.path.join("assets", "models", "props", "well.vox")
    data = build_well()
    n = write_vox(out, SX, SY, SZ, data, PALETTE)
    print(f"wrote {out}: {SX}x{SY}x{SZ}, {n:,} voxels ({os.path.getsize(out):,} bytes)")


if __name__ == "__main__":
    main()
