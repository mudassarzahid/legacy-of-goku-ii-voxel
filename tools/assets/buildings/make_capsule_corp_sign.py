#!/usr/bin/env python3
"""Generate the Capsule Corporation south entrance archway sign at scale 0.5.

Run from the repository root:
  python3 tools/assets/buildings/make_capsule_corp_sign.py
"""
import math

from make_capsule_corp import Word
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import hollow_interior, write_vox  # noqa: E402

SX, SY, SZ = 228, 48, 180

PALETTE = [
    # 1..7: Royal-blue fluted metallic gateposts (sampled from GBA map_gate_bg1)
    (12, 34, 92),     # 1: deepest navy shadow
    (18, 56, 146),    # 2: deep cobalt shade
    (26, 84, 198),    # 3: rich royal blue
    (36, 118, 234),   # 4: bright royal blue mid
    (66, 156, 250),   # 5: sunlit sky-cobalt rib
    (124, 198, 255),  # 6: bright metallic specular stripe
    (194, 232, 255),  # 7: peak blue-white glint

    # 8..13: White metallic signboard & silver-grey beveled rim
    (252, 254, 255),  # 8: pure bright white panel
    (238, 244, 250),  # 9: cool soft white
    (212, 224, 236),  # 10: light silver-blue edge shade
    (176, 188, 202),  # 11: metallic silver rim
    (138, 148, 162),  # 12: shaded grey bevel
    (96, 106, 120),   # 13: dark rim underside / crease

    # 14..16: Crisp dark lettering & subtle blue arch accents
    (14, 18, 26),     # 14: crisp pure black lettering
    (44, 52, 64),     # 15: charcoal side bevel / accent slot
    (152, 206, 248),  # 16: subtle pale-blue inner arch highlight
]


def build_sign():
    data = bytearray(SX * SY * SZ)
    sxy = SX * SY

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            data[z * sxy + y * SX + x] = c

    cx = SX * 0.5
    cy = SY * 0.5

    # ---- 1. Two royal-blue fluted cylindrical gateposts (scale=0.5) ----
    post_xs = (10.0, SX - 10.0)
    post_h = 112
    for px in post_xs:
        for z in range(0, post_h + 12):
            if z <= 6:
                rad = 10.8 - 0.15 * z
            elif z <= post_h:
                rad = 9.8
            else:
                dz = (z - post_h) / 11.0
                if dz >= 1.0:
                    continue
                rad = 9.8 * math.sqrt(max(0.0, 1.0 - dz * dz))

            for y in range(int(cy - 13), int(cy + 14)):
                for x in range(int(px - 13), int(px + 14)):
                    dx = x - px
                    dy = y - cy
                    dist = math.hypot(dx, dy)
                    if dist <= rad:
                        ang = math.atan2(dy, dx)
                        flute = 0.22 * math.cos(ang * 8.0) if (8 <= z <= post_h) else 0.0
                        nx = dx / max(dist, 0.5)
                        ny = dy / max(dist, 0.5)
                        sun = -nx * 0.65 - ny * 0.55 + flute
                        if z <= 6:
                            c = 1 if sun < 0.0 else (2 if sun < 0.45 else 3)
                        elif z in (7, 8, post_h - 1, post_h):
                            c = 2 if sun < 0.1 else (4 if sun < 0.5 else 6)
                        elif z > post_h:
                            sun_cap = sun + 0.35 * ((z - post_h) / 11.0)
                            c = 7 if sun_cap > 0.7 else (6 if sun_cap > 0.4 else (4 if sun_cap > 0.0 else 2))
                        else:
                            if sun > 0.72:
                                c = 7
                            elif sun > 0.48:
                                c = 6
                            elif sun > 0.22:
                                c = 5
                            elif sun > -0.05:
                                c = 4
                            elif sun > -0.35:
                                c = 3
                            elif sun > -0.65:
                                c = 2
                            else:
                                c = 1
                        put(x, y, z, c)

        # Horizontal wall-connector collar on outer side meeting perimeter wall (z=0..80)
        is_left = px < cx
        wall_x0 = 0 if is_left else int(px)
        wall_x1 = int(px) if is_left else SX
        for z in range(0, 80):
            for y in range(8, SY - 8):
                for x in range(wall_x0, wall_x1):
                    if z <= 1 or z >= 78:
                        c = 2
                    elif y <= 12 or y >= SY - 13:
                        c = 4 if y < cy else 2
                    else:
                        c = 3
                    put(x, y, z, c)

    # ---- 2. Smooth arched white metallic signboard (roomy 82-voxel = 41-px band!) ----
    def arch_bounds(x):
        u = (x - cx) / 96.0
        u2 = min(1.0, u * u)
        z_top = 118.0 + 58.0 * math.sqrt(max(0.0, 1.0 - 0.88 * u2))
        z_bot = 56.0 + 38.0 * math.sqrt(max(0.0, 1.0 - 0.94 * u2))
        return z_bot, z_top

    y_south = 14
    y_north = 33
    for x in range(18, SX - 18):
        zb, zt = arch_bounds(x)
        izb, izt = int(math.floor(zb)), int(math.ceil(zt))
        for z in range(izb, izt + 1):
            if z < zb or z > zt:
                continue
            d_top = zt - z
            d_bot = z - zb
            near_side = (x <= 24) or (x >= SX - 25)
            for y in range(y_south, y_north + 1):
                is_face = (y == y_south) or (y == y_north)
                is_rim_y = (y == y_south + 1) or (y == y_north - 1)
                if d_top < 5.0:
                    if d_top < 2.4:
                        c = 11 if y < cy else 12
                    else:
                        c = 10 if is_face else 11
                elif d_bot < 4.4:
                    if d_bot < 2.2:
                        c = 13 if not is_face else 12
                    else:
                        c = 16 if is_face else 12
                elif near_side and (x <= 20 or x >= SX - 21):
                    c = 11 if is_face else 12
                elif near_side and (22 <= x <= 24 or SX - 25 <= x <= SX - 23) and (zb + 8 < z < zt - 8):
                    c = 15 if is_face else 10
                else:
                    if y == y_south:
                        c = 8
                    elif y == y_north:
                        c = 9
                    elif is_rim_y:
                        c = 9
                    else:
                        c = 10
                put(x, y, z, c)

        # Slightly proud top & bottom silver metallic molding lips
        for z in range(izb, izt + 1):
            if z < zb or z > zt:
                continue
            if (zt - z) < 3.8:
                put(x, y_south - 1, z, 11)
                put(x, y_south - 2, z, 11)
                put(x, y_north + 1, z, 12)
                put(x, y_north + 2, z, 12)
            elif (z - zb) < 3.2:
                put(x, y_south - 1, z, 12)
                put(x, y_south - 2, z, 12)
                put(x, y_north + 1, z, 13)
                put(x, y_north + 2, z, 13)

    # ---- 3. The lettering on both faces, along the arch, a voxel proud of the board ----
    for word, middle, radius in ((Word("CAPSULE", 21, 29, 6.4, 4.5), 149.0, 150.0), (Word("CORPORATION", 10.4, 17, 3.0, 3.2), 116.0, 140.0)):
        for x in range(26, SX - 26):
            for z in range(60, SZ):
                if not word.covers(x + 0.5 - cx, z + 0.5 - middle, radius):
                    continue
                for y, across in ((y_south, x), (y_north, SX - 1 - x)):
                    put(across, y, z, 14)
                    put(across, y - 1 if y == y_south else y + 1, z, 14)

    return hollow_interior(SX, SY, SZ, data)


def main():
    data = build_sign()
    out = "assets/models/buildings/capsule_corp_sign.vox"
    count = write_vox(out, SX, SY, SZ, data, PALETTE)
    print(f"wrote {out}: {SX}x{SY}x{SZ}, {count} voxels")


if __name__ == "__main__":
    main()
