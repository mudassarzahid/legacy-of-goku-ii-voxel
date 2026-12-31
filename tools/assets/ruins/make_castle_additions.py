#!/usr/bin/env python3
"""Generate intact autumn castle models (keep, connecting walls, turrets, and south bay) into assets/models/ruins/.

Run from the repository root:
  python3 tools/assets/ruins/make_castle_additions.py
"""

import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parent))
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))

from make_forest_ruins import (  # noqa: E402
    C_BLACK,
    C_BRK_DARK,
    C_BRK_LT,
    C_BRK_MAIN,
    C_BRK_RUST,
    C_BRK_WARM,
    C_CAP_MD,
    C_CREST_HI,
    C_MORTAR,
    C_SLATE_DK,
    OUT_DIR,
    Grid,
    add_mansard_roof,
    add_turret,
    brick_color,
    coping_color,
)


def build_autumn_keep():
    """208x152x122 intact autumn castle keep for areas 2/39, 2/40, 2/41."""
    SX, SY, SZ = 208, 152, 122
    g = Grid(SX, SY, SZ)

    # Flush 24-tile (192 px) main block: vx=8..199 (tx=8.0..32.0), vy=10..146
    bx0, bx1 = 8, 199
    by0, by1 = 10, 146
    wall_h = 56
    cx = 104

    arch_r_in = 24.0
    arch_r_out = 30.5
    arch_cz = 22.0
    arch_back_y = 34  # behind walkable archway rows (ty=14..16 -> vy=8..32)

    # 1. Main brick shell + recessed open archway corridor + embrasures
    for z in range(wall_h):
        for y in range(by0, by1 + 1):
            on_s = y <= by0 + 6
            on_n = y >= by1 - 5
            for x in range(bx0, bx1 + 1):
                on_w = x <= bx0 + 5
                on_e = x >= bx1 - 5

                ddx = x + 0.5 - cx
                in_arch_open = (
                    (z < arch_cz and abs(ddx) <= arch_r_in)
                    or (z >= arch_cz and math.hypot(ddx, z - arch_cz) <= arch_r_in)
                )

                if not (on_s or on_n or on_w or on_e):
                    # Deep dark archway corridor walls, vault ceiling, and rear wall
                    if by0 + 6 < y <= arch_back_y and abs(ddx) <= arch_r_in + 4 and z < 50:
                        if y >= arch_back_y - 1 and in_arch_open:
                            g.set(x, y, z, C_BLACK)
                        elif not in_arch_open:
                            # Dark interior side jambs and vault surround
                            depth = y - by0
                            if depth < 12:
                                g.set(x, y, z, C_BRK_DARK if (z % 5 != 0) else C_MORTAR)
                            elif depth < 20:
                                g.set(x, y, z, C_MORTAR)
                            else:
                                g.set(x, y, z, C_BLACK)
                    elif y in (by0 + 13, by0 + 14) and z >= 42 and (
                        18 <= x <= 68 or 140 <= x <= 190
                    ):
                        g.set(x, y, z, C_BLACK)
                    continue

                # --- South facade openings ---
                if on_s:
                    if in_arch_open:
                        continue

                    # Upper horizontal recessed embrasure slits (left & right)
                    in_slit_l = 21 <= x <= 65 and 46 <= z <= 53
                    in_slit_r = 142 <= x <= 186 and 46 <= z <= 53
                    if in_slit_l or in_slit_r:
                        if y == by0 + 6:
                            g.set(x, y, z, C_BLACK)
                        continue

                # --- North (rear) facade recessed arched windows for 360-degree view ---
                if on_n and y >= by1 - 2:
                    in_nw = False
                    for nwx in (44, 104, 164):
                        ndx = x - nwx
                        if abs(ndx) <= 7 and 18 <= z <= 36:
                            if z <= 30 or math.hypot(ndx, z - 30) <= 7.2:
                                if y == by1 - 2:
                                    g.set(x, y, z, C_BLACK)
                                in_nw = True
                                break
                    if in_nw:
                        continue

                if on_s and y == by0:
                    face, u = "S", x
                elif on_n and y == by1:
                    face, u = "N", x
                elif on_w and x == bx0:
                    face, u = "W", y
                elif on_e and x == bx1:
                    face, u = "E", y
                elif on_s:
                    face, u = "S", x
                elif on_n:
                    face, u = "N", x
                elif on_w:
                    face, u = "W", y
                else:
                    face, u = "E", y

                quoin = ((x <= bx0 + 3 or x >= bx1 - 3) and (y <= by0 + 3 or y >= by1 - 3)) and (
                    ((z // 5) & 1) == 0
                )
                under_lip = z >= wall_h - 2

                if on_s and 43 <= z <= 45 and (20 <= x <= 66 or 141 <= x <= 187):
                    c = coping_color(
                        x, y, is_hi_edge=(z == 45 and y == by0), is_lo_edge=(z == 43), seed=29
                    )
                else:
                    c = brick_color(u, z, face=face, seed=11, quoin=quoin, under_lip=under_lip)
                g.set(x, y, z, c)

    # 2. Raised stone voussoir archway surround + carved central keystone crest
    for z in range(0, 52):
        for x in range(cx - 32, cx + 33):
            ddx = x + 0.5 - cx
            d_arch = abs(ddx) if z < arch_cz else math.hypot(ddx, z - arch_cz)
            if arch_r_in < d_arch <= arch_r_out:
                ang = math.atan2(max(0.0, z - arch_cz), ddx)
                stone_idx = int(round(ang * 9.0)) if z >= arch_cz else (z // 5)
                is_joint = (
                    (z >= arch_cz and abs((ang * 9.0) - round(ang * 9.0)) < 0.08)
                    or (z < arch_cz and z % 5 == 0)
                )
                for y in range(by0 - 1, by0 + 5):
                    if y == by0 - 1 and d_arch > arch_r_out - 1.2:
                        continue
                    if is_joint:
                        c = C_MORTAR
                    elif d_arch < arch_r_in + 1.6:
                        c = C_BRK_DARK if y > by0 else C_BRK_MAIN
                    elif ddx < -4:
                        c = C_BRK_LT if (stone_idx & 1) == 0 else C_BRK_WARM
                    elif ddx > 8:
                        c = C_BRK_RUST if (stone_idx & 1) == 0 else C_BRK_DARK
                    else:
                        c = C_BRK_MAIN if (stone_idx & 1) == 0 else C_BRK_LT
                    g.set(x, y, z, c)

    # Carved central keystone shield/crest at arch apex
    for z in range(44, 55):
        for x in range(cx - 6, cx + 6):
            dx = abs(x + 0.5 - cx)
            max_dx = 5.5 if z >= 48 else 2.2 + (z - 44) * 0.9
            if dx > max_dx:
                continue
            for y in range(by0 - 2, by0 + 1):
                if y == by0 - 2 and (dx > max_dx - 1.0 or z == 44 or z == 54):
                    continue
                v_line = abs((z - 46.5) - dx * 1.15) < 0.95 or abs((z - 49.5) - dx * 1.15) < 0.9
                if y == by0 - 2 and v_line and dx < 4.5:
                    c = C_MORTAR
                elif z == 54 or (y == by0 - 2 and x < cx):
                    c = C_CREST_HI
                elif x > cx + 2:
                    c = C_BRK_DARK
                else:
                    c = C_BRK_LT if y == by0 - 2 else C_BRK_MAIN
                g.set(x, y, z, c)

    # Dark threshold shadow strip at rear of open archway corridor
    for y in range(by0 + 16, arch_back_y):
        for x in range(cx - 24, cx + 25):
            g.set(x, y, 0, C_BLACK if y > by0 + 22 else C_SLATE_DK)

    # 3. Clean main keep beveled grey-tan mansard roof (no rubble pebbles)
    add_mansard_roof(
        g,
        x0=bx0 - 2,
        x1=bx1 + 2,
        y0=by0 - 2,
        y1=by1 + 2,
        z0=wall_h,
        z1=wall_h + 12,
        bevel=8,
        s_ports=(36, 76, 132, 172),
        side_slits=(34, 64, 94, 124),
        seed=83,
    )

    # 4. Four INTACT corner cylindrical keep turrets
    add_turret(g, cx=8.0,   cy=11.0,  z_base=0, shaft_h=56, spire_h=18, r_shaft=7.6, broken=False, seed=11)
    add_turret(g, cx=200.0, cy=11.0,  z_base=0, shaft_h=56, spire_h=18, r_shaft=7.6, broken=False, seed=22)
    add_turret(g, cx=8.0,   cy=136.0, z_base=0, shaft_h=56, spire_h=18, r_shaft=7.6, broken=False, seed=33)
    add_turret(g, cx=200.0, cy=136.0, z_base=0, shaft_h=56, spire_h=18, r_shaft=7.6, broken=False, seed=44)

    # 5. Second-story central upper tower (clean sills & clean mansard roof)
    ux0, ux1 = 64, 143
    uy0, uy1 = 54, 106
    uz0 = wall_h + 10
    ut_wall_h = 38
    uz1 = uz0 + ut_wall_h

    for z in range(uz0, uz1):
        dz = z - uz0
        for y in range(uy0, uy1 + 1):
            on_s = y <= uy0 + 4
            on_n = y >= uy1 - 4
            for x in range(ux0, ux1 + 1):
                on_w = x <= ux0 + 4
                on_e = x >= ux1 - 4
                if not (on_s or on_n or on_w or on_e):
                    if y in (uy0 + 8, uy1 - 8) and dz >= 14:
                        g.set(x, y, z, C_BLACK)
                    continue

                in_win_l = 77 <= x <= 97 and 22 <= dz <= 34
                in_win_r = 110 <= x <= 130 and 22 <= dz <= 34
                if (on_s or on_n) and (in_win_l or in_win_r):
                    if (on_s and y == uy0 + 4) or (on_n and y == uy1 - 4):
                        g.set(x, y, z, C_BLACK)
                    continue

                if on_s:
                    face, u = "S", x
                elif on_n:
                    face, u = "N", x
                elif on_w:
                    face, u = "W", y
                else:
                    face, u = "E", y

                quoin = ((x <= ux0 + 2 or x >= ux1 - 2) and (y <= uy0 + 2 or y >= uy1 - 2)) and (
                    ((dz // 5) & 1) == 0
                )
                if (on_s or on_n) and 19 <= dz <= 21 and (76 <= x <= 98 or 109 <= x <= 131):
                    c = coping_color(x, y, is_hi_edge=(dz == 21), is_lo_edge=(dz == 19), seed=91)
                else:
                    c = brick_color(u, dz, face=face, seed=97, quoin=quoin, under_lip=(dz >= ut_wall_h - 2))
                g.set(x, y, z, c)

    add_mansard_roof(
        g,
        x0=ux0 - 2,
        x1=ux1 + 2,
        y0=uy0 - 2,
        y1=uy1 + 2,
        z0=uz1,
        z1=uz1 + 14,
        bevel=7,
        s_ports=(86, 121),
        side_slits=(68, 92),
        seed=109,
    )
    return g


def build_ew_wall(width, seed=801):
    """Solid 6-tile-tall (48 px) east-west castle brick wall with peach coping."""
    SX, SY, SZ = width, 16, 48
    g = Grid(SX, SY, SZ)
    for z in range(SZ):
        for y in range(SY):
            for x in range(SX):
                if z >= 42:
                    if z == 42:
                        c = C_CAP_MD if (x % 8 != 0) else C_BRK_DARK
                    else:
                        c = coping_color(
                            x, y, is_hi_edge=(y >= SY - 2), is_lo_edge=(y <= 1), seed=seed
                        )
                else:
                    if y <= 1:
                        face, u = "S", x
                    elif y >= SY - 2:
                        face, u = "N", x
                    elif x <= 1:
                        face, u = "W", y
                    else:
                        face, u = "E", y
                    c = brick_color(u, z, face=face, seed=seed + 7, under_lip=(z >= 40))
                g.set(x, y, z, c)
    return g


def build_ns_wall_tower():
    """10-tile north-south perimeter brick wall with both corner and passage turrets."""
    SX, SY, SZ = 18, 104, 76
    g = Grid(SX, SY, SZ)

    # N-S brick wall (16 px thick, 48 px tall) running between south passage
    # turret (cy=11, world_z=157) and north corner turret (cy=91, world_z=77).
    for z in range(48):
        for y in range(11, 92):
            for x in range(1, 17):
                if z >= 42:
                    if z == 42:
                        c = C_CAP_MD if (y % 8 != 0) else C_BRK_DARK
                    else:
                        c = coping_color(
                            x, y, is_hi_edge=(x <= 2), is_lo_edge=(x >= 15), seed=821
                        )
                else:
                    face = "W" if x <= 3 else ("E" if x >= 14 else "N")
                    c = brick_color(y, z, face=face, seed=827, under_lip=(z >= 40))
                g.set(x, y, z, c)

    # South passage turret and north corner turret matching forest_column.vox
    add_turret(g, cx=9.0, cy=11.0, z_base=0, shaft_h=60, spire_h=16, r_shaft=8.0, broken=False, seed=839)
    add_turret(g, cx=9.0, cy=91.0, z_base=0, shaft_h=60, spire_h=16, r_shaft=8.0, broken=False, seed=841)
    return g


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    build_autumn_keep().save("autumn_keep.vox")
    build_ew_wall(20, seed=797).save("autumn_conn_wall_2.vox")
    build_ew_wall(32, seed=801).save("autumn_conn_wall_3.vox")
    build_ew_wall(40, seed=809).save("autumn_conn_wall_4.vox")
    build_ew_wall(48, seed=851).save("autumn_bay_west.vox")
    build_ew_wall(80, seed=853).save("autumn_south_bay.vox")
    build_ns_wall_tower().save("autumn_ns_wall_tower.vox")


if __name__ == "__main__":
    main()
