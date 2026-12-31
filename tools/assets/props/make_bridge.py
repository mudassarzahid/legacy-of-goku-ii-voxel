#!/usr/bin/env python3
"""Generate stone arched bridges and wooden rope suspension bridges in assets/models/props/.

Run from the repository root:
  python3 tools/assets/props/make_bridge.py
"""
import math

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3_xor, write_vox_list  # noqa: E402

SX = 72   # 9 tiles wide  (x=3..11)
SY = 208  # 26 tiles long (y=-87..-62; vy=0 south edge of -62, vy=207 north edge of -87)
SZ = 64   # vz=0 lakebed, vz=48 deck surface, vz=49..63 balustrades & corner posts
DECK_Z = 48

# Normalized sun direction in .vox coordinates (-x west, +y north, +z up)
_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen

# Exact GBA white stone bridge palette (sampled from the bridge tiles)
PALETTE = [
    # 1..8: Warm cream/beige marble & stone (deep arch shadow -> crisp sunlit white)
    (82, 64, 52),     # 1: deep arch soffit / mortar shadow
    (112, 88, 70),    # 2: dark shaded cut-stone underside
    (138, 108, 86),   # 3: shaded pier / arch stone
    (164, 131, 106),  # 4: GBA dark warm stone shadow (sampled)
    (186, 154, 128),  # 5: mid warm beige stone
    (205, 172, 148),  # 6: GBA warm beige marble (sampled)
    (222, 197, 180),  # 7: GBA light warm marble (sampled)
    (240, 224, 212),  # 8: bright sunlit stone edge

    # 9..13: Ivory ashlar deck flagstones (exact GBA deck colors)
    (234, 218, 206),  # 9: deeper flagstone mortar / edge shade
    (246, 230, 222),  # 10: GBA flagstone mortar / recess (sampled)
    (246, 238, 230),  # 11: GBA main ivory flagstone (sampled)
    (252, 248, 244),  # 12: warm off-white highlight
    (255, 255, 255),  # 13: GBA crisp white highlight (sampled)

    # 14..18: Damp waterline moss & lake algae on pier bases
    (52, 84, 58),     # 14: deep wet moss shadow
    (68, 110, 68),    # 15: wet waterline moss
    (92, 134, 78),    # 16: olive stone moss
    (118, 142, 92),   # 17: damp mossy limestone
    (74, 132, 126),   # 18: cool turquoise water reflection at base

    # 19..23: Weathered earth / dirt apron stains at north/south entrances
    (168, 118, 74),   # 19: shaded dirt dust
    (205, 131, 82),   # 20: GBA warm earth (sampled)
    (222, 164, 131),  # 21: dusty stone blend (sampled)
    (230, 184, 148),  # 22: light dusty sandstone
    (188, 142, 102),  # 23: mid earth transition
]


def stone_tone(nx, ny, nz, base=5.5, jitter=0.0):
    dot = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
    val = base + dot * 1.9 + jitter
    return max(1, min(8, int(round(val))))


def build_bridge():
    grid = {}  # (x, y, z) -> color_index

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            grid[(x, y, z)] = c

    # Stone undercarriage: central arch spans vy in [64, 132] so the walkable
    # grass underpass (rows y=-71..-64) passes beneath it without pier collision.
    arches = [
        (36, 16.0, 24, 19.0),
        (98, 34.0, 26, 17.0),
        (164, 20.0, 23, 20.0),
    ]
    deck_bottom_z = 44  # solid deck slab from z=44..48

    # Inner bridge body x-bounds beneath the deck: slightly recessed (vx in [2..69])
    # so the overhanging cornice beam (vx in [0..71]) casts a crisp architectural shadow.
    body_x0, body_x1 = 2, SX - 3

    for y in range(SY):
        # Determine if y falls inside one of the three arch openings
        hit_arch = None
        for cy, ry, sp_z, rz in arches:
            if abs(y - cy) < ry:
                hit_arch = (cy, ry, sp_z, rz)
                break

        for z in range(0, DECK_Z):
            # Solid deck slab & overhanging cornice beam (z = 44..47)
            if z >= deck_bottom_z:
                # Overhanging cornice molding at z=46..47, slight step at z=44..45
                x_lo = 0 if z >= 46 else 1
                x_hi = SX - 1 if z >= 46 else SX - 2
                for x in range(x_lo, x_hi + 1):
                    # Hollow out interior below deck surface to keep voxel count fast
                    is_shell = (x <= x_lo + 1 or x >= x_hi - 1 or
                                y <= 1 or y >= SY - 2 or z == deck_bottom_z)
                    if not is_shell:
                        continue
                    # Carved corbel dentils along the underside of the cornice (z=45)
                    if z == 45 and (x == 1 or x == SX - 2) and (y % 8 in (2, 3, 4)):
                        # protrude 1 px outward as stone corbel
                        cx = 0 if x == 1 else SX - 1
                        nx = -1.0 if cx == 0 else 1.0
                        put(cx, y, z, stone_tone(nx, 0.0, -0.3, base=5.2))
                    nx = -1.0 if x == x_lo else (1.0 if x == x_hi else 0.0)
                    nz = -0.7 if z == deck_bottom_z else 0.1
                    block_idx = (y // 10) + z
                    jt = (h3_xor(x // 2, block_idx, z // 2) - 0.5) * 0.7
                    # Mortar seam every 10 px along cornice
                    if (x == x_lo or x == x_hi) and (y % 10 == 0):
                        c = 3 if nx < 0 else 2
                    else:
                        c = stone_tone(nx, 0.0, nz, base=5.8 if z >= 46 else 4.9, jitter=jt)
                    put(x, y, z, c)
                continue

            # Below z=44: arches, piers, and abutments
            if hit_arch is not None:
                cy, ry, arch_spring_z, rz = hit_arch
                dy_arch = y - cy
                # Open arch vault above springline; vertical opening below
                if z < arch_spring_z:
                    continue
                dz_arch = z - arch_spring_z
                norm_d = math.hypot(dy_arch / ry, dz_arch / rz)
                if norm_d < 1.0:
                    continue
                # Approximate radial pixel distance outside the arch intrados
                px_out = (norm_d - 1.0) * ((ry + rz) * 0.5)
                is_voussoir = px_out < 4.2
                is_keystone = is_voussoir and abs(dy_arch) <= 2.5 and dz_arch > 0
                for x in range(body_x0, body_x1 + 1):
                    on_outer = (x == body_x0 or x == body_x1)
                    on_intrados = px_out < 1.6
                    if not (on_outer or on_intrados):
                        continue
                    nx = -1.0 if x == body_x0 else (1.0 if x == body_x1 else 0.0)
                    # Normal pointing into the arch opening for intrados shading
                    gy_n = dy_arch / (ry * ry)
                    gz_n = dz_arch / (rz * rz)
                    glen = max(1e-5, math.hypot(gy_n, gz_n))
                    ny = -gy_n / glen if on_intrados else 0.0
                    nz = -gz_n / glen if on_intrados else 0.0
                    if on_outer:
                        angle = math.atan2(dz_arch / rz, dy_arch / ry)
                        v_seg = int((angle + math.pi) * 6.0)
                        jt = (h3_xor(x, v_seg, z // 4) - 0.5) * 0.8
                        if is_voussoir:
                            radial_seam = abs(((angle + math.pi) * 6.0) % 1.0) < 0.09
                            if radial_seam and not is_keystone:
                                c = 3 if nx < 0 else 2
                            else:
                                c = stone_tone(nx, 0.0, 0.2, base=6.1 if is_keystone else 5.6, jitter=jt)
                            ox = x - 1 if x == body_x0 else x + 1
                            put(ox, y, z, c)
                            if is_keystone and z >= arch_spring_z + int(rz) + 1:
                                put(ox, y, z, min(8, c + 1))
                        else:
                            course = z // 5
                            stagger = (course % 2) * 5
                            mortar = (z % 5 == 0) or ((y + stagger) % 10 == 0)
                            if mortar:
                                c = 3 if nx < 0 else 2
                            else:
                                jt2 = (h3_xor(x, (y + stagger) // 10, course) - 0.5) * 0.9
                                c = stone_tone(nx, 0.0, 0.0, base=5.2, jitter=jt2)
                            put(x, y, z, c)
                    else:
                        c = stone_tone(0.0, ny, nz, base=2.4, jitter=(h3_xor(x // 4, y // 4, z // 4) - 0.5) * 0.5)
                        put(x, y, z, max(1, min(4, c)))
            else:
                # Solid piers (y in [52..64], [132..144]) & abutments ([0..20], [184..207])
                is_pier = (51 <= y <= 65) or (131 <= y <= 145)
                pier_cy = 58 if abs(y - 58) < abs(y - 138) else 138
                # Flared stone footing plinth at base (z <= 9) and cap molding at springline (z in 22..24)
                flare = 1 if z <= 8 else (1 if z in (22, 23) and is_pier else 0)
                x0_eff = body_x0 - flare
                x1_eff = body_x1 + flare

                # Pointed triangular cutwaters on west/east sides of the two river piers (z <= 24)
                cutwater_ext = 0
                if is_pier and z <= 24:
                    dy_p = abs(y - pier_cy)
                    cw = max(0, 6 - int(dy_p * 0.9))
                    if z >= 21:
                        cw = max(0, cw - (z - 20))
                    cutwater_ext = cw

                x_min = max(0, x0_eff - cutwater_ext)
                x_max = min(SX - 1, x1_eff + cutwater_ext)

                # Determine north/south exposed faces of piers & abutments
                on_south_face = (y == 0 or y == 52 or y == 132 or y == 184)
                on_north_face = (y == SY - 1 or y == 20 or y == 64 or y == 144)

                for x in range(x_min, x_max + 1):
                    on_west = (x == x_min)
                    on_east = (x == x_max)
                    # Keep pier/abutment walls 2 voxels thick on exterior shell
                    if not (on_west or on_east or x == x_min + 1 or x == x_max - 1 or
                            on_south_face or on_north_face or z == 0 or z == 21):
                        continue
                    nx = -1.0 if on_west else (1.0 if on_east else 0.0)
                    ny = -1.0 if on_south_face else (1.0 if on_north_face else 0.0)
                    nz = 0.4 if (is_pier and z in (21, 22) and cutwater_ext > 0) else 0.0
                    # Ashlar cut-stone blocks
                    course = z // 5
                    stagger = (course % 2) * 5
                    coord_h = y if (on_west or on_east) else x
                    mortar = (z % 5 == 0) or ((coord_h + stagger) % 10 == 0)
                    if z <= 6:
                        # Damp mossy waterline courses right where piers meet the turquoise lake
                        mh = h3_xor(x, y, z)
                        if z <= 2 and mh < 0.45:
                            c = 18 if nx <= 0 else 14
                        elif z <= 4 and mh < 0.65:
                            c = 15 if nx <= 0 else 14
                        elif mh < 0.50:
                            c = 16 if nx <= 0 else 15
                        else:
                            c = 17 if not mortar else 14
                    elif mortar:
                        c = 3 if (nx <= 0 and ny >= 0) else 2
                    else:
                        jt = (h3_xor(x // 4, (coord_h + stagger) // 10, course) - 0.5) * 0.9
                        base_t = 5.4 if (z in (20, 21) and is_pier) else 4.8
                        c = stone_tone(nx, ny, nz, base=base_t, jitter=jt)
                    put(x, y, z, c)

    # Walkable flagstone deck (z=48): 4-tile-row (32 px) repeating GBA ashlar pattern.
    horiz_seams = {0, 8, 16, 24}
    band_v_seams = [
        {0, 16, 32, 40, 48},
        {0, 16, 32, 48},
        {0, 8, 24, 32, 40, 48},
        {0, 8, 24, 32, 48},
    ]

    for y in range(SY):
        ry = y % 32
        band = ry // 8
        vseams = band_v_seams[band]
        for x in range(8, SX - 8):
            lx = x - 8  # 0..55 (7 tiles)
            on_h = (ry in horiz_seams)
            on_h_hi = ((ry - 1) % 32 in horiz_seams)
            on_v = (lx in vseams)
            on_v_hi = ((lx - 1) in vseams)

            # Subtle flagstone bevel: crisp white highlight line, warm beige mortar seam, ivory body
            if on_h or on_v:
                c = 10  # GBA mortar beige (246, 230, 222)
            elif on_h_hi or on_v_hi:
                c = 13  # GBA bright bevel highlight (255, 255, 255)
            else:
                # Subtle warm variation between individual flagstones
                slab_id = (y // 8) * 13 + (lx // 8)
                v = h3_xor(slab_id, band, 7)
                c = 11 if v < 0.72 else (12 if v < 0.90 else 10)

            # Slight inner parapet cast-shadow strip right next to the walls
            if lx == 0:
                c = 9 if c == 10 else 10
            elif lx == SX - 17:
                c = 10

            # Authentic weathered earth-to-stone transition at the north entrance
            # (y=-87 in GBA art); the south end (y=-62) stays clean white flagstones
            # so it flows seamlessly into the existing GBA dirt-stone apron at y=-61.
            north_dist = SY - 1 - y
            if north_dist <= 5:
                n = h3_xor(x, y, 99)
                wave = 2.0 * math.sin(lx * 0.28 + 1.7) + 2.0
                if north_dist < wave * 0.65 and n < 0.75:
                    c = 20 if n < 0.35 else (21 if n < 0.60 else 22)
                elif north_dist < wave and n < 0.45:
                    c = 21 if n < 0.25 else 22

            put(x, y, DECK_Z, c)
            # Also fill z=DECK_Z-1 directly beneath deck seams so no pinhole shows at grazing angles
            put(x, y, DECK_Z - 1, 9)

    # Cream-marble parapets (z=48..58) with corner posts (z=62) and pier pilasters (z=60).
    post_spans = [
        (0, 7, 62),            # South corner end-posts (matching GBA bcfaf26509ca54a3!)
        (54, 61, 60),          # Pier 1 pilaster
        (134, 141, 60),        # Pier 2 pilaster
        (SY - 8, SY - 1, 62),  # North corner end-posts
    ]

    def post_height_at(y):
        for y0, y1, ph in post_spans:
            if y0 <= y <= y1:
                return ph, y - y0, y1 - y
        return 0, 0, 0

    for side in (0, 1):  # 0 = west (x=0..7), 1 = east (x=64..71)
        wx0 = 0 if side == 0 else SX - 8
        for y in range(SY):
            ph, dy0, dy1 = post_height_at(y)
            if ph > 0:
                # Carved square stone post / pilaster (8x8 footprint)
                for z in range(DECK_Z, ph + 1):
                    # Stepped pedestal cap at top 3 layers
                    inset = 0
                    if z == ph:
                        inset = 2  # small central finial cap
                    elif z == ph - 1:
                        inset = 1  # beveled cap shoulder
                    elif z == ph - 3:
                        inset = 0  # overhanging cap collar
                    elif DECK_Z + 2 <= z <= ph - 4:
                        # Subtle shaft recess
                        inset = 0
                    for lx in range(inset, 8 - inset):
                        if dy0 < inset or dy1 < inset:
                            continue
                        x = wx0 + lx
                        on_edge_x = (lx == inset or lx == 7 - inset)
                        on_edge_y = (dy0 == inset or dy1 == inset)
                        on_top = (z == ph) or (z == ph - 1 and (lx in (1, 6) or dy0 == 1 or dy1 == 1))
                        if not (on_edge_x or on_edge_y or z >= ph - 2 or z == DECK_Z):
                            continue
                        if on_top:
                            # Bright sunlit top cap matching GBA post highlights
                            if lx <= 3 and dy1 <= 3:
                                c = 13
                            elif lx == 7 - inset or dy0 == inset:
                                c = 6
                            else:
                                c = 7
                        else:
                            nx = -1.0 if lx == inset else (1.0 if lx == 7 - inset else 0.0)
                            ny = -1.0 if dy0 == inset else (1.0 if dy1 == inset else 0.0)
                            # Decorative grooved collar right below cap
                            if z == ph - 4:
                                c = 4 if nx <= 0 else 3
                            elif z == ph - 2:
                                c = 8 if nx <= 0 else 6
                            else:
                                jt = (h3_xor(x, y, z) - 0.5) * 0.5
                                c = stone_tone(nx, ny, 0.15, base=5.7, jitter=jt)
                        put(x, y, z, c)
            else:
                # Continuous beveled stone parapet wall (z = 48..58)
                # Inner panel bay modulation between posts
                in_bay_panel = (y % 14 not in (0, 1, 13))
                for z in range(DECK_Z, 59):
                    for lx in range(8):
                        # Coping top bevel at z=58 tapers inward by 1 px on each side
                        if z == 58 and lx in (0, 7):
                            continue
                        # Recessed decorative side panel on outer/inner shaft (z=51..54)
                        if 51 <= z <= 54 and in_bay_panel and lx in (0, 7):
                            continue
                        # Slightly narrower shaft between plinth (z=48..49) and coping (z=56..58)
                        if 50 <= z <= 55 and lx in (0, 7) and not in_bay_panel:
                            # Raised vertical pilaster rib every 14 px
                            pass
                        x = wx0 + lx
                        # Top surface colors reproduce exact GBA railing cross-section:
                        # outer-to-inner gradient of warm shadow -> beige -> crisp white -> beige -> shadow
                        if z == 58:
                            # Crown of coping rail (lx=1..6): matches GBA ec0db92a9743675b!
                            if side == 0:
                                col_map = {1: 6, 2: 7, 3: 13, 4: 13, 5: 13, 6: 7}
                            else:
                                col_map = {1: 7, 2: 13, 3: 13, 4: 13, 5: 7, 6: 6}
                            put(x, y, z, col_map[lx])
                        elif z == 57:
                            # Coping bevel shoulders (lx=0 and lx=7)
                            if lx == 0:
                                put(x, y, z, 6 if side == 0 else 7)
                            elif lx == 7:
                                put(x, y, z, 7 if side == 0 else 4)
                            else:
                                put(x, y, z, 7)
                        elif z == 56:
                            # Underside overhang of coping molding
                            if lx == 0:
                                put(x, y, z, 5 if side == 0 else 6)
                            elif lx == 7:
                                put(x, y, z, 6 if side == 0 else 4)
                        else:
                            # Shaft & plinth shell
                            on_l = (lx == 0) or (51 <= z <= 54 and in_bay_panel and lx == 1)
                            on_r = (lx == 7) or (51 <= z <= 54 and in_bay_panel and lx == 6)
                            if not (on_l or on_r or z == DECK_Z):
                                continue
                            nx = -1.0 if on_l else (1.0 if on_r else 0.0)
                            # Recessed panel slightly darker for crisp 3D depth
                            recess = -0.7 if (51 <= z <= 54 and in_bay_panel) else 0.0
                            # Subtle vertical joint every 14 px
                            joint = (y % 14 == 0)
                            if joint and (on_l or on_r):
                                c = 4 if nx < 0 else 3
                            else:
                                jt = (h3_xor(x, y // 7, z // 3) - 0.5) * 0.5
                                c = stone_tone(nx, 0.0, 0.1, base=5.7 + recess, jitter=jt)
                            put(x, y, z, c)

    voxels = [(x, y, z, c) for (x, y, z), c in grid.items()]
    return voxels


def build_bridge_ew():
    """Build the east-west stone arched river bridge (136x48x72, deck flush with lift=7)."""
    ex, ey, ez = 136, 48, 72
    deck_z = 56
    deck_bottom_z = 52
    arch_cx = 68.0
    arch_rx = 46.0      # 92 px clear river opening (vx in [22, 114])
    arch_spring_z = 16
    arch_rz = 35.0      # crown reaches z=51 right below deck_bottom_z=52
    body_y0, body_y1 = 2, ey - 3

    grid = {}

    def put(x, y, z, c):
        if 0 <= x < ex and 0 <= y < ey and 0 <= z < ez:
            grid[(x, y, z)] = c

    # ---- 1. Structural stone undercarriage: abutments, grand arch & cornice ----
    for x in range(ex):
        dx_arch = x - arch_cx
        in_arch_x = abs(dx_arch) < arch_rx

        for z in range(0, deck_z):
            if z >= deck_bottom_z:
                y_lo = 0 if z >= 54 else 1
                y_hi = ey - 1 if z >= 54 else ey - 2
                for y in range(y_lo, y_hi + 1):
                    is_shell = (y <= y_lo + 1 or y >= y_hi - 1 or
                                x <= 1 or x >= ex - 2 or z == deck_bottom_z)
                    if not is_shell:
                        continue
                    # Carved stone corbel dentils along south & north cornice underside
                    if z == 53 and (y == 1 or y == ey - 2) and (x % 8 in (2, 3, 4)):
                        cy = 0 if y == 1 else ey - 1
                        ny = -1.0 if cy == 0 else 1.0
                        put(x, cy, z, stone_tone(0.0, ny, -0.3, base=5.2))
                    ny = -1.0 if y == y_lo else (1.0 if y == y_hi else 0.0)
                    nz = -0.7 if z == deck_bottom_z else 0.1
                    block_idx = (x // 10) + z
                    jt = (h3_xor(block_idx, y // 2, z // 2) - 0.5) * 0.7
                    if (y == y_lo or y == y_hi) and (x % 10 == 0):
                        c = 3 if ny < 0 else 2
                    else:
                        c = stone_tone(0.0, ny, nz, base=5.8 if z >= 54 else 4.9, jitter=jt)
                    put(x, y, z, c)
                continue

            if in_arch_x:
                if z < arch_spring_z:
                    continue
                dz_arch = z - arch_spring_z
                norm_d = math.hypot(dx_arch / arch_rx, dz_arch / arch_rz)
                if norm_d < 1.0:
                    continue
                px_out = (norm_d - 1.0) * ((arch_rx + arch_rz) * 0.5)
                is_voussoir = px_out < 4.5
                is_keystone = is_voussoir and abs(dx_arch) <= 3.0 and dz_arch > 0
                for y in range(body_y0, body_y1 + 1):
                    on_outer = (y == body_y0 or y == body_y1)
                    on_intrados = px_out < 1.8
                    if not (on_outer or on_intrados):
                        continue
                    ny = -1.0 if y == body_y0 else (1.0 if y == body_y1 else 0.0)
                    gx_n = dx_arch / (arch_rx * arch_rx)
                    gz_n = dz_arch / (arch_rz * arch_rz)
                    glen = max(1e-5, math.hypot(gx_n, gz_n))
                    nx = -gx_n / glen if on_intrados else 0.0
                    nz = -gz_n / glen if on_intrados else 0.0
                    if on_outer:
                        angle = math.atan2(dz_arch / arch_rz, dx_arch / arch_rx)
                        v_seg = int((angle + math.pi) * 8.0)
                        jt = (h3_xor(v_seg, y, z // 4) - 0.5) * 0.8
                        if is_voussoir:
                            radial_seam = abs(((angle + math.pi) * 8.0) % 1.0) < 0.08
                            if radial_seam and not is_keystone:
                                c = 3 if ny < 0 else 2
                            else:
                                c = stone_tone(0.0, ny, 0.2,
                                               base=6.1 if is_keystone else 5.6, jitter=jt)
                            oy = y - 1 if y == body_y0 else y + 1
                            put(x, oy, z, c)
                            if is_keystone and z >= arch_spring_z + int(arch_rz) + 1:
                                put(x, oy, z, min(8, c + 1))
                        else:
                            course = z // 5
                            stagger = (course % 2) * 5
                            mortar = (z % 5 == 0) or ((x + stagger) % 10 == 0)
                            if mortar:
                                c = 3 if ny < 0 else 2
                            else:
                                jt2 = (h3_xor((x + stagger) // 10, y, course) - 0.5) * 0.9
                                c = stone_tone(0.0, ny, 0.0, base=5.2, jitter=jt2)
                            put(x, y, z, c)
                    else:
                        c = stone_tone(nx, 0.0, nz, base=2.4,
                                       jitter=(h3_xor(x // 4, y // 4, z // 4) - 0.5) * 0.5)
                        put(x, y, z, max(1, min(4, c)))
            else:
                # West abutment (x in [0..22]) & east abutment (x in [114..135])
                flare = 1 if z <= 8 else (1 if z in (15, 16) else 0)
                y_min = max(0, body_y0 - flare)
                y_max = min(ey - 1, body_y1 + flare)
                on_west_face = (x == 0 or x == 114)
                on_east_face = (x == ex - 1 or x == 22)
                for y in range(y_min, y_max + 1):
                    on_south = (y == y_min)
                    on_north = (y == y_max)
                    if not (on_south or on_north or y == y_min + 1 or y == y_max - 1 or
                            on_west_face or on_east_face or z == 0 or z == 16):
                        continue
                    nx = -1.0 if on_west_face else (1.0 if on_east_face else 0.0)
                    ny = -1.0 if on_south else (1.0 if on_north else 0.0)
                    course = z // 5
                    stagger = (course % 2) * 5
                    coord_h = x if (on_south or on_north) else y
                    mortar = (z % 5 == 0) or ((coord_h + stagger) % 10 == 0)
                    if z <= 7:
                        mh = h3_xor(x, y, z)
                        if z <= 2 and mh < 0.45:
                            c = 18 if ny <= 0 else 14
                        elif z <= 5 and mh < 0.65:
                            c = 15 if ny <= 0 else 14
                        elif mh < 0.50:
                            c = 16 if ny <= 0 else 15
                        else:
                            c = 17 if not mortar else 14
                    elif mortar:
                        c = 3 if (ny <= 0 and nx <= 0) else 2
                    else:
                        jt = (h3_xor((coord_h + stagger) // 10, y // 4, course) - 0.5) * 0.9
                        c = stone_tone(nx, ny, 0.0, base=4.9, jitter=jt)
                    put(x, y, z, c)

    # ---- 2. Walkable ivory ashlar flagstone deck (z = 56, vy = 8..39) ----
    # Exact GBA 4-tile-tall (32 px) flagstone pattern across vx=0..135
    h_seams = {0, 8, 16, 24}
    band_x_seams = [
        {0, 16, 24},
        {0, 8, 24},
        {0, 16},
        {0, 8, 16},
    ]
    for x in range(ex):
        rx = x % 32
        for y in range(8, ey - 8):
            ly = y - 8  # 0..31 (4 tiles)
            band = ly // 8
            on_h = (ly in h_seams)
            on_h_hi = ((ly - 1) % 32 in h_seams)
            on_v = (rx in band_x_seams[band])
            on_v_hi = ((rx - 1) % 32 in band_x_seams[band])
            if on_h or on_v:
                c = 10
            elif on_h_hi or on_v_hi:
                c = 13
            else:
                slab_id = (x // 8) * 11 + band
                v = h3_xor(slab_id, x // 16, 13)
                c = 11 if v < 0.72 else (12 if v < 0.90 else 10)
            if ly == 0 or ly == 31:
                c = 9 if c == 10 else 10
            # Subtle weathered dust speckles at west & east road entries (matching GBA BG1 speckles)
            edge_dist = min(x, ex - 1 - x)
            if edge_dist <= 6:
                n = h3_xor(x, y, 77)
                wave = 2.2 * math.sin(ly * 0.35 + 1.1) + 2.5
                if edge_dist < wave * 0.55 and n < 0.55:
                    c = 21 if n < 0.30 else 22
            put(x, y, deck_z, c)
            put(x, y, deck_z - 1, 9)

    # ---- 3. Raised 3D cream-marble parapets (vy=0..7 south, vy=40..47 north) ----
    post_spans = [
        (0, 7, 70),            # West end-posts
        (64, 71, 68),          # Central keystone pilasters
        (ex - 8, ex - 1, 70),  # East end-posts
    ]

    def post_height_at(x):
        for x0, x1, ph in post_spans:
            if x0 <= x <= x1:
                return ph, x - x0, x1 - x
        return 0, 0, 0

    for side in (0, 1):  # 0 = south (vy=0..7), 1 = north (vy=40..47)
        wy0 = 0 if side == 0 else ey - 8
        for x in range(ex):
            ph, dx0, dx1 = post_height_at(x)
            if ph > 0:
                for z in range(deck_z, ph + 1):
                    inset = 2 if z == ph else (1 if z == ph - 1 else 0)
                    for ly in range(inset, 8 - inset):
                        if dx0 < inset or dx1 < inset:
                            continue
                        y = wy0 + ly
                        on_edge_y = (ly == inset or ly == 7 - inset)
                        on_edge_x = (dx0 == inset or dx1 == inset)
                        on_top = (z == ph) or (z == ph - 1 and (ly in (1, 6) or dx0 == 1 or dx1 == 1))
                        if not (on_edge_x or on_edge_y or z >= ph - 2 or z == deck_z):
                            continue
                        if on_top:
                            if dx0 <= 3 and ly >= 4:
                                c = 13
                            elif dx1 == inset or ly == inset:
                                c = 6
                            else:
                                c = 7
                        else:
                            nx = -1.0 if dx0 == inset else (1.0 if dx1 == inset else 0.0)
                            ny = -1.0 if ly == inset else (1.0 if ly == 7 - inset else 0.0)
                            if z == ph - 4:
                                c = 4 if ny <= 0 else 3
                            elif z == ph - 2:
                                c = 8 if ny <= 0 else 6
                            else:
                                jt = (h3_xor(x, y, z) - 0.5) * 0.5
                                c = stone_tone(nx, ny, 0.15, base=5.7, jitter=jt)
                        put(x, y, z, c)
            else:
                in_bay_panel = (x % 14 not in (0, 1, 13))
                for z in range(deck_z, 67):
                    for ly in range(8):
                        if z == 66 and ly in (0, 7):
                            continue
                        if 59 <= z <= 62 and in_bay_panel and ly in (0, 7):
                            continue
                        y = wy0 + ly
                        if z == 66:
                            if side == 0:
                                col_map = {1: 6, 2: 7, 3: 13, 4: 13, 5: 13, 6: 7}
                            else:
                                col_map = {1: 7, 2: 13, 3: 13, 4: 13, 5: 7, 6: 6}
                            put(x, y, z, col_map[ly])
                        elif z == 65:
                            if ly == 0:
                                put(x, y, z, 6 if side == 0 else 7)
                            elif ly == 7:
                                put(x, y, z, 7 if side == 0 else 4)
                            else:
                                put(x, y, z, 7)
                        elif z == 64:
                            if ly == 0:
                                put(x, y, z, 5 if side == 0 else 6)
                            elif ly == 7:
                                put(x, y, z, 6 if side == 0 else 4)
                        else:
                            on_s = (ly == 0) or (59 <= z <= 62 and in_bay_panel and ly == 1)
                            on_n = (ly == 7) or (59 <= z <= 62 and in_bay_panel and ly == 6)
                            if not (on_s or on_n or z == deck_z):
                                continue
                            ny = -1.0 if on_s else (1.0 if on_n else 0.0)
                            recess = -0.7 if (59 <= z <= 62 and in_bay_panel) else 0.0
                            joint = (x % 14 == 0)
                            if joint and (on_s or on_n):
                                c = 4 if ny < 0 else 3
                            else:
                                jt = (h3_xor(x // 7, y, z // 3) - 0.5) * 0.5
                                c = stone_tone(0.0, ny, 0.1, base=5.7 + recess, jitter=jt)
                            put(x, y, z, c)

    return ex, ey, ez, [(x, y, z, c) for (x, y, z), c in grid.items()]


# Sampled from the Area 205 wooden rope suspension bridge tiles.
ROPE_BRIDGE_PALETTE = [
    # 1..7: Warm cedar/oak timber planks (deep underside shadow -> sunlit plank highlight)
    (68, 38, 22),     # 1: deep plank underside / lash shadow
    (99, 57, 33),     # 2: GBA dark wood grain / plank bevel (sampled)
    (140, 82, 41),    # 3: GBA shaded cedar wood (sampled)
    (173, 99, 66),    # 4: GBA mid warm plank edge (sampled)
    (189, 107, 41),   # 5: GBA primary warm cedar plank (sampled)
    (206, 132, 82),   # 6: GBA sunlit oak plank surface (sampled)
    (222, 165, 132),  # 7: GBA warm wood highlight (sampled)

    # 8..11: Braided hemp suspension ropes & plank lashings
    (96, 84, 70),     # 8: dark rope crease
    (128, 114, 96),   # 9: shaded hemp rope
    (165, 148, 126),  # 10: mid hemp rope
    (194, 178, 154),  # 11: sunlit hemp rope highlight

    # 12..16: Four carved grey stone anchor bollards at bridge ends (sampled)
    (92, 92, 96),     # 12: deep stone shadow / base
    (126, 126, 130),  # 13: shaded stone side
    (156, 156, 156),  # 14: GBA mid grey stone post (sampled)
    (190, 190, 192),  # 15: light grey stone face
    (222, 222, 222),  # 16: GBA sunlit stone post cap (sampled)
]


def build_rope_bridge_ew(planks=8, west_posts=True, east_posts=True):
    """Build an east-west wooden rope bridge (whole span for Area 205, the long one over a chasm in 7/20, or seam halves for 12/15-12/16)."""
    plank_x0 = 8 if west_posts else 0
    rx = plank_x0 + planks * 16 + (8 if east_posts else 0)
    ry, rz = 40, 12
    grid = {}

    def put(x, y, z, c):
        if 0 <= x < rx and 0 <= y < ry and 0 <= z < rz:
            grid[(x, y, z)] = c

    # ---- 1. Two taut braided hemp suspension ropes (north vy=35..36, south vy=3..4) ----
    rope_x0 = 4 if west_posts else 0
    rope_x1 = (rx - 4) if east_posts else rx
    for rope_y in (4, 35):
        for x in range(rope_x0, rope_x1):
            # Subtle braided rope texture along x
            braid = (x // 2) % 2
            put(x, rope_y, 1, 8 if braid == 0 else 9)
            put(x, rope_y, 2, 10 if braid == 0 else 11)
            # Slightly thicker rope strand on the outer face
            out_y = rope_y - 1 if rope_y < 10 else rope_y + 1
            if x % 3 != 0:
                put(x, out_y, 1, 8)

    # ---- 2. Vertical cedar/oak timber planks (12 px wide, 16 px stride, 4 px water gaps) ----
    for plank in range(planks):
        px0 = plank_x0 + plank * 16
        px1 = px0 + 11  # 12 px wide, inclusive
        # Slight organic per-plank length variation (1 px) at the ends
        y_lo = 1 + (plank % 2)
        y_hi = 38 - ((plank + 1) % 2)
        for x in range(px0, px1 + 1):
            lx = x - px0  # 0..11 across plank width
            on_edge = (lx == 0 or lx == 11)
            # Vertical wood-grain streak varies smoothly per plank & column
            grain_col = h3_xor(plank * 7 + lx, 13, 5)
            for y in range(y_lo, y_hi + 1):
                on_end = (y == y_lo or y == y_hi)
                # Underside dark structural thickness (vz=0..1)
                if on_edge or on_end:
                    put(x, y, 0, 1)
                    put(x, y, 1, 2)
                else:
                    put(x, y, 0, 2)
                    put(x, y, 1, 3)

                # Walkable top plank surface (vz=2) with wood grain, bevels, and subtle knots
                if on_edge:
                    c = 2 if lx == 11 else 3
                elif on_end:
                    c = 2 if y == y_lo else 4
                else:
                    # Longitudinal grain bands along y (north-south plank fibers)
                    streak = h3_xor(plank * 19 + lx, y // 4, 29)
                    knot = (lx in (4, 5, 6) and abs(y - (11 + (plank * 7) % 19)) <= 1 and
                            h3_xor(plank, lx, y) < 0.45)
                    if knot:
                        c = 3
                    elif lx == 1:
                        c = 7 if grain_col > 0.45 else 6
                    elif lx == 10:
                        c = 4 if streak < 0.6 else 3
                    elif grain_col < 0.28:
                        c = 4 if streak < 0.5 else 5
                    elif grain_col < 0.72:
                        c = 5 if streak < 0.55 else 6
                    else:
                        c = 6 if streak < 0.75 else 7
                put(x, y, 2, c)

        # Rope lashings binding each plank to the north and south suspension ropes
        for rope_y in (4, 35):
            for lx in (1, 2, 9, 10):
                put(px0 + lx, rope_y, 3, 10 if lx in (1, 9) else 9)
                put(px0 + lx, rope_y - 1 if rope_y < 10 else rope_y + 1, 2, 9)

    # ---- 3. Carved grey stone anchor posts at whichever ends terminate on land ----
    post_xs = []
    if west_posts:
        post_xs.append(1)
    if east_posts:
        post_xs.append(rx - 7)
    for post_x0 in post_xs:
        for post_y0 in (2, 33):
            for z in range(0, 10):
                # Slight chamfer on top cap (z=8..9) and wider base plinth (z=0..2)
                inset = 1 if z == 9 else 0
                for lx in range(inset, 6 - inset):
                    for ly in range(inset, 6 - inset):
                        # Octagonal chamfer on corners
                        if z >= 3 and (lx in (0, 5) and ly in (0, 5)):
                            continue
                        x = post_x0 + lx
                        y = post_y0 + ly
                        if z == 9:
                            c = 16 if (lx <= 3 and ly >= 2) else 15
                        elif z == 8:
                            c = 16 if ly >= 4 else (15 if lx <= 2 else 14)
                        elif z in (2, 3) and (lx in (0, 5) or ly in (0, 5)):
                            # Hemp rope wrapped firmly around the stone bollard
                            c = 10 if (lx == 0 or ly == 5) else 8
                        elif z <= 1:
                            c = 12 if (lx == 5 or ly == 0) else 13
                        else:
                            jt = h3_xor(x, y, z)
                            if lx <= 1 or ly >= 4:
                                c = 15 if jt > 0.35 else 14
                            elif lx >= 4 or ly <= 1:
                                c = 13 if jt > 0.3 else 12
                            else:
                                c = 14
                        put(x, y, z, c)

    return rx, ry, rz, [(x, y, z, c) for (x, y, z), c in grid.items()]


def main():
    voxels = build_bridge()
    out_path = "assets/models/props/bridge_white.vox"
    write_vox_list(out_path, SX, SY, SZ, voxels, PALETTE)
    print(f"wrote {out_path}: {SX}x{SY}x{SZ}, {len(voxels)} voxels")

    ex, ey, ez, ew_voxels = build_bridge_ew()
    ew_path = "assets/models/props/bridge_white_ew.vox"
    write_vox_list(ew_path, ex, ey, ez, ew_voxels, PALETTE)
    print(f"wrote {ew_path}: {ex}x{ey}x{ez}, {len(ew_voxels)} voxels")

    rx, ry, rz, rope_voxels = build_rope_bridge_ew()
    rope_path = "assets/models/props/bridge_rope_ew.vox"
    write_vox_list(rope_path, rx, ry, rz, rope_voxels, ROPE_BRIDGE_PALETTE)
    print(f"wrote {rope_path}: {rx}x{ry}x{rz}, {len(rope_voxels)} voxels")

    for suffix, planks, wp, ep in (("w", 7, True, False), ("e", 7, False, True), ("long", 14, True, True)):
        hx, hy, hz, half_voxels = build_rope_bridge_ew(planks=planks, west_posts=wp, east_posts=ep)
        half_path = f"assets/models/props/bridge_rope_ew_{suffix}.vox"
        write_vox_list(half_path, hx, hy, hz, half_voxels, ROPE_BRIDGE_PALETTE)
        print(f"wrote {half_path}: {hx}x{hy}x{hz}, {len(half_voxels)} voxels")


if __name__ == "__main__":
    main()
