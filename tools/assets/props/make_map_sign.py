#!/usr/bin/env python3
"""Generate the wooden map signboard (sprite f35285d489d9c0e5) outside Capsule Corp.

Run from the repository root:
  python3 tools/assets/props/make_map_sign.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox_list  # noqa: E402

# Sampled from sprite f35285d489d9c0e5.
PALETTE = [
    (172, 114, 52),   # 1: wood_hi (warm sunlit wood edge)
    (148, 92, 38),    # 2: wood_main (frame & post front)
    (118, 66, 24),    # 3: wood_mid (wood planks / side)
    (88, 44, 14),     # 4: wood_dark (bevel / grain / post shadow)
    (255, 206, 186),  # 5: paper_hi (bright peach-parchment)
    (242, 178, 152),  # 6: paper_main (warm peach map parchment)
    (216, 148, 122),  # 7: paper_shade (map crease / border)
    (246, 218, 156),  # 8: map_sand (cream/tan landmass tint)
    (162, 168, 112),  # 9: map_green (sage map park/forest tint)
    (248, 18, 18),    # 10: red_x_bright (bold red X)
    (196, 12, 18),    # 11: red_x_shade (X depth/edge)
    (36, 42, 62),     # 12: trail_dot (dark navy dotted path)
    (216, 224, 232),  # 13: nail_hi (silver nail head highlight)
    (142, 152, 164),  # 14: nail_shade (silver nail shadow)
]

WOOD_HI, WOOD_MAIN, WOOD_MID, WOOD_DARK = 1, 2, 3, 4
PAPER_HI, PAPER_MAIN, PAPER_SHADE = 5, 6, 7
MAP_SAND, MAP_GREEN = 8, 9
RED_HI, RED_SHADE = 10, 11
TRAIL_DOT = 12
NAIL_HI, NAIL_SHADE = 13, 14

SX, SY, SZ = 32, 10, 32


def build():
    grid = {}

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            grid[(x, y, z)] = c

    # ---- 1. Sturdy wooden support post (centered slightly right as in 2D sprite) ----
    # Post stands at x=16..20, y=4..7, z=0..18 (anchored cleanly into the board back)
    for z in range(0, 19):
        for y in range(4, 8):
            for x in range(16, 21):
                # Round off corners of the post slightly
                if x in (16, 20) and y in (4, 7):
                    continue
                if z == 0:
                    c = WOOD_DARK
                elif x == 16 or y == 4:
                    c = WOOD_HI if (z % 4 == 1) else WOOD_MAIN
                elif x == 20 or y == 7:
                    c = WOOD_DARK
                else:
                    c = WOOD_MID if (x + z) % 3 == 0 else WOOD_MAIN
                put(x, y, z, c)

    # Diagonal cross-brace behind the board connecting post to frame
    for z in range(10, 22):
        for x in range(11, 24):
            if z in (12, 13, 19, 20):
                put(x, 6, z, WOOD_DARK if z in (12, 19) else WOOD_MID)

    # ---- 2. Tilted rustic wooden signboard (tilted ~10 deg CCW like 2D sprite) ----
    # Board center in world (x, z) = (15.5, 18.5), rotated +10 deg so right side is slightly higher.
    bcx, bcz = 15.5, 18.5
    ang = math.radians(10.0)
    ca, sa = math.cos(ang), math.sin(ang)

    half_w = 12.2  # local u in [-12.2, 12.2] -> ~25 px wide
    half_h = 9.4   # local v in [-9.4, 9.4]   -> ~19 px tall

    # Board thickness: y = 2..5 (front paper at y=2, wood frame y=2..5, nails & X proud at y=1)
    for z in range(5, SZ):
        for x in range(1, SX - 1):
            dx = x - bcx
            dz = z - bcz
            # Local board coordinates (u right, v up)
            u = dx * ca + dz * sa
            v = -dx * sa + dz * ca

            # Slightly organic rustic timber edge (not overly mechanical)
            notch = 0.35 * math.sin(u * 0.45)
            if abs(u) > half_w + (0.4 if abs(v) < 6.0 else 0.0) or abs(v) > half_h + notch:
                continue

            # Cut slight rustic notch at bottom-right / top-left corners to match sprite silhouette
            if abs(u) > half_w - 1.3 and abs(v) > half_h - 1.2:
                continue

            in_paper = (abs(u) <= half_w - 2.2) and (abs(v) <= half_h - 1.9)
            in_frame_inner = (abs(u) <= half_w - 1.5) and (abs(v) <= half_h - 1.3)

            # Wooden backing & edges (y = 3..5)
            for y in range(3, 6):
                if y == 5:
                    # Back planks with horizontal seam lines
                    seam = abs((v + 9.0) % 4.5) < 0.7
                    c = WOOD_DARK if seam else (WOOD_MID if (int(u) + y) % 3 else WOOD_MAIN)
                elif not in_frame_inner:
                    # Exposed outer timber rim
                    if v > half_h - 1.8 or u < -half_w + 1.8:
                        c = WOOD_HI
                    elif v < -half_h + 1.8 or u > half_w - 1.8:
                        c = WOOD_DARK
                    else:
                        c = WOOD_MAIN
                else:
                    c = WOOD_MID
                put(x, y, z, c)

            # Front surface (y = 2)
            if not in_paper:
                if v > half_h - 1.6 or u < -half_w + 1.6:
                    c = WOOD_HI
                elif v < -half_h + 1.6 or u > half_w - 1.6:
                    c = WOOD_DARK
                else:
                    c = WOOD_MAIN if (int(u + v) % 4 != 0) else WOOD_MID
                put(x, 2, z, c)
            else:
                # Parchment map sheet base color with subtle terrain patches
                c = PAPER_MAIN
                if v > 3.5 or (u < -3.0 and v > 0.0):
                    c = PAPER_HI
                elif v < -4.8 or u > 7.5:
                    c = PAPER_SHADE

                # Subtle tan/green map regions (matching 2D sprite map art)
                if -7.5 <= u <= -1.5 and -3.5 <= v <= 2.5 and ((int(u + 15) + int(v + 15)) % 3 != 0):
                    c = MAP_SAND
                if -2.5 <= u <= 3.5 and -5.0 <= v <= 4.0 and (abs(u + 0.5) + abs(v - 0.2) < 5.2):
                    if ((int(u * 1.3) ^ int(v * 1.3)) & 1) == 0:
                        c = MAP_GREEN
                if 2.0 <= u <= 8.5 and -6.5 <= v <= -2.0:
                    c = MAP_SAND if (int(u) % 2 == 0) else PAPER_MAIN

                # Curved dark-blue dotted trail on the right side of the map
                trail_pts = [
                    (3.2, 0.5),
                    (5.0, -0.5),
                    (6.2, -2.2),
                    (6.0, -4.1),
                    (4.8, -5.6),
                ]
                for tx, ty in trail_pts:
                    if math.hypot(u - tx, v - ty) <= 0.85:
                        c = TRAIL_DOT
                        break

                # Bold bright red 'X' in the center of the map!
                xc, yc = -0.3, 0.6
                du, dv = u - xc, v - yc
                if abs(du) <= 3.8 and abs(dv) <= 3.8:
                    d1 = abs(du - dv)
                    d2 = abs(du + dv)
                    if min(d1, d2) <= 1.25:
                        c = RED_HI if min(d1, d2) <= 0.85 else RED_SHADE
                        put(x, 1, z, c)  # slightly raised crisp red X!

                put(x, 2, z, c)

    # ---- 3. Silver nail heads pinning the map at the 4 corners + top-center ----
    nails = [
        (-9.6, 6.2),
        (-1.2, 6.8),
        (8.6, 6.4),
        (-8.6, -6.4),
        (1.8, -6.6),
        (9.2, -5.6),
    ]
    for nu, nv in nails:
        nx = int(round(bcx + nu * ca - nv * sa))
        nz = int(round(bcz + nu * sa + nv * ca))
        put(nx, 1, nz, NAIL_HI)
        put(nx + 1, 1, nz, NAIL_SHADE)
        put(nx, 1, nz - 1, NAIL_SHADE)

    return [(x, y, z, c) for (x, y, z), c in grid.items()]


def main():
    voxels = build()
    out_path = "assets/models/props/west_city_map_sign.vox"
    write_vox_list(out_path, SX, SY, SZ, voxels, PALETTE)
    print(f"wrote {out_path}: {SX}x{SY}x{SZ}, {len(voxels)} voxels")


if __name__ == "__main__":
    main()
