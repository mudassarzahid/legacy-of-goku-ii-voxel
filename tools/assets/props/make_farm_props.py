#!/usr/bin/env python3
"""Generate West City sign, area 4/53 rock bridge, and farm props for farm_props.ini.

Run from the repository root:
  python3 tools/assets/props/make_farm_props.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, clamp, h3, hollow_interior, write_vox  # noqa: E402

ROOT = _Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "assets" / "models" / "props" / "farm"

# West City wooden signboard (area 4/5, draft 0231 attach-42):
# 5x5 tiles (40x40 px) on the lawn east of the red building steps.
# Sampled directly from BG1+BG2 ROM tiles of area 4/5 (ALFE & ALFP identical).
SIGN_COLOURS = {
    "a": (189, 106, 41),   # main warm brown timber
    "b": (255, 238, 213),  # bright cream lettering / hands / A B C
    "c": (205, 131, 82),   # sunlit wood edge / cap
    "d": (139, 82, 41),    # shaded wood / drop shadow / underside
    "e": (255, 172, 90),   # bright top cap highlight
    "f": (222, 164, 131),  # soft cream-tan bevel
    "g": (98, 57, 32),     # deep carved shadow
    "h": (123, 57, 0),     # dark wood crevice
    "i": (255, 255, 213),  # brightest cream highlight
    "j": (246, 230, 222),  # pale off-white
}

SIGN_RELIEF = set("bfij")

SIGN_ART = [
    "ecccccccccccccccccccccccccccccccccccccca",
    "ecccccccccccccccccccccccccccccccccccccca",
    "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeec",
    "cccccccffccfcccffcaaaacffccffccffcccfcad",
    "cciacicbbbcbbacbbbdaaacbbbabbbabbbcbcbad",
    "ccbacbabdddbbbaabddaaacbdddabddabddbbbdd",
    "ccbbcbabbaccabdcbdaaaacbacccbaacbdaaabdd",
    "cabbbbdbbbabbbdabacffccbbbabbjaabhaabbhd",
    "cadgggddghddhdaccabbbbcccadhddhgddaadgdd",
    "caaaaaaaaaaacccbbbaaaabbbcccaaaaaaaaaaad",
    "caaaaaaaaaaccbbaaabbbbaaabbccaaaaaaaaaad",
    "caaaaaaacfccbaabbbdggdbbbaabccfcaaaaaaad",
    "caaaaaaacbbcaajdgghaaddgdjaacbbcaaaaaaad",
    "caaaacffcccbbadhaaaaaaaahdabbcccccaaaaad",
    "caaaacbbbbbbbdaaaaaaaaaaaadbbbbbibdaaaad",
    "caaaaaaabbbbbbaaaaaaaaaaaabbbbbbdddaaaad",
    "caaacfcbbbbbbbdaaaaaaaaaacbbbbbbbccaaaad",
    "caaacbbaabbbbbhaaaaaaaaaaabbbbbddbbdaaad",
    "caaaaaaabbbbbgdaaaaaaaaaaadbbbbbcaddaaad",
    "caaaaabbadbbgdaacfffffcaaaadbbddbbdaaaad",
    "caaaaadgabdhdaaacbbbbbbaaaaaadbddhdaaaad",
    "caaaaaaadadaaaaacbdhdbbacffcccddaaaaaaad",
    "caaaaaaaacccfffccbaccababbbibbaaaaaaaaad",
    "caaaaaaaacbibbbbcbdbbcbabdaaabdaaaaaaaad",
    "caaaaaaaacbdadababacacbababbbbdaaaaaaaad",
    "caaaaaaaacbabbabdbbbbbbabdbbbbdaaaaaaaad",
    "caaaaaaaacbaaaabddggggdabacaabdaaaaaaaad",
    "caaaaaaaacbcbbcbdaaaaaaabbbbbbhaaaaaaaad",
    "caaaaaaaaabbbbbbdaaaaaaadgggggdaaaaaaaad",
    "caaaaaaaaadgggghdaaaaaaaaaaaaaaaaaaaaaad",
    "caaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaad",
    "caadddddddddddddddddddddddddddddddddaaad",
]


def build_west_city_sign():
    sx, sy, sz = 40, 9, 40
    g = RgbGrid(sx, sy, sz)

    wood_main = SIGN_COLOURS["a"]
    wood_hi = SIGN_COLOURS["c"]
    wood_shade = SIGN_COLOURS["d"]
    wood_dark = SIGN_COLOURS["g"]
    cap_hi = SIGN_COLOURS["e"]

    # 1. Two sturdy vertical timber support posts (left vx=0..3, right vx=36..39, vz=0..36)
    for x0 in (0, 36):
        for z in range(0, 37):
            for y in range(2, 7):
                for x in range(x0, x0 + 4):
                    if y == 2 and z < 8:
                        # Front face of exposed legs matches 2D art: caad
                        col = (wood_hi, wood_main, wood_main, wood_shade)[x - x0]
                    elif x == x0:
                        col = wood_hi
                    elif x == x0 + 3 or y == 6:
                        col = wood_shade
                    else:
                        col = wood_main if h3(x, y, z, 42) > 0.2 else wood_shade
                    g.set(x, y, z, col)

    # Horizontal cross-battens on the back connecting the two posts
    for bz in (13, 14, 15, 29, 30, 31):
        for x in range(3, 37):
            col = wood_hi if bz in (15, 31) else (wood_dark if bz in (13, 29) else wood_shade)
            g.set(x, 6, bz, col)

    # 2. Main signboard panel (rows 3..31 -> vz=36..8, vy=2..5)
    for row in range(3, 32):
        vz = 39 - row
        line = SIGN_ART[row]
        for vx, ch in enumerate(line):
            col = SIGN_COLOURS[ch]
            # Front painted surface at vy=2; lettering / emblem / ABC plaques stand proud at vy=1
            g.set(vx, 2, vz, col)
            if ch in SIGN_RELIEF:
                g.set(vx, 1, vz, col)
            # Solid timber core & planked back (vy=3..5)
            for vy in range(3, 6):
                if vy == 5:
                    seam = vz in (14, 20, 26, 32)
                    bc = wood_dark if seam else (wood_shade if (vx + vz) % 5 == 0 else wood_main)
                elif vx == 0:
                    bc = wood_hi
                elif vx == sx - 1:
                    bc = wood_shade
                elif vz == 8:
                    bc = wood_shade
                else:
                    bc = wood_main
                g.set(vx, vy, vz, bc)

    # 3. Overhanging beveled wooden top cap (rows 0..2 -> vz=37..39)
    for vz in range(37, 40):
        y_lo = 1 if vz == 37 else 2
        y_hi = 7 if vz == 37 else 6
        for vy in range(y_lo, y_hi + 1):
            for vx in range(sx):
                if vz == 37 and vy == 1:
                    col = cap_hi if vx < sx - 1 else wood_hi
                elif vz == 39:
                    col = cap_hi if vx == 0 else (wood_main if vx == sx - 1 else wood_hi)
                elif vx == 0:
                    col = cap_hi
                elif vx == sx - 1 or vy == y_hi:
                    col = wood_shade
                else:
                    col = wood_hi
                g.set(vx, vy, vz, col)

    return g


# Natural sandstone arch bridge over the waterfall in area 4/53; sand deck sits
# flush with TerrainPlan's walkable ramp. Palette harmonised with cliff_wall_a.vox.
BRIDGE_PALETTE = [
    # 1..5: Pale orange sand path (warm orange-tan -> sunlit pale sand, matches 2D trail & banks)
    (194, 124, 74),    # 1: warm orange-tan sand mottle
    (212, 146, 98),    # 2: main pale orange sand
    (226, 166, 122),   # 3: lighter pale orange sand
    (242, 190, 140),   # 4: sunlit pale sand fleck
    (208, 158, 72),    # 5: warm ochre sand grain (from 2D trail)
    # 6..11: Rounded edge boulders (shaded light-brown base -> warm cream crest)
    (118, 66, 32),     # 6: dark brown boulder crevice / contact base
    (156, 90, 50),     # 7: light-brown shaded boulder side
    (190, 120, 74),    # 8: warm light-brown boulder mid
    (216, 158, 118),   # 9: pale buff-tan boulder
    (240, 192, 144),   # 10: warm cream-sandstone lit face
    (254, 228, 192),   # 11: soft cream boulder crest
    # 12..21: Upright brown rock columns & dark cracks (matches cliff_wall_a.vox & 2D art)
    (42, 32, 26),      # 12: deep crack / fissure dark brown-black
    (70, 40, 22),      # 13: dark crevice / arch soffit shadow
    (108, 54, 18),     # 14: deep umber rock shade
    (138, 78, 36),     # 15: dark brown column flank
    (164, 94, 50),     # 16: mid-dark sandstone column
    (188, 106, 44),    # 17: warm brown sandstone column
    (206, 132, 80),    # 18: lit sandstone column face
    (224, 162, 120),   # 19: bright ochre-tan column ridge
    (244, 194, 138),   # 20: sunlit upper column shoulder
    (92, 50, 26),      # 21: dark arch vault underside
]

# Measured TerrainPlan walkable surface heights (top-of-ground vz in model coords
# with origin=-36,-47,21) across vx=0..151 (tx=23.0..41.9). Keeps the path surface
# within <= 1 px of the walker's feet, clears the NW waterfall lip, and runs flush
# into both west (27.8) and east (60.0) banks.
_WALK_PROFILE = (
    (0.0, 28.0),
    (6.0, 29.6),
    (14.0, 31.8),
    (24.0, 33.8),
    (36.0, 36.2),
    (52.0, 39.4),
    (68.0, 42.5),
    (84.0, 45.6),
    (100.0, 48.7),
    (116.0, 51.8),
    (128.0, 54.4),
    (138.0, 57.1),
    (147.0, 59.6),
    (151.0, 60.0),
)

# Irregular vertical rock column widths and crack widths (no periodic ribbing)
_SOUTH_COLS = (
    (10, 2), (6, 1), (12, 3), (7, 1), (9, 2), (8, 3), (11, 1), (6, 2),
    (10, 3), (7, 1), (12, 2), (8, 2), (9, 3), (6, 1), (11, 2), (8, 2),
)
_NORTH_COLS = (
    (8, 2), (11, 1), (7, 3), (9, 2), (6, 1), (12, 2), (8, 3), (10, 1),
    (7, 2), (11, 2), (6, 3), (9, 1), (10, 2), (8, 2), (11, 1), (9, 2),
)


def _smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _walk_height(x):
    if x <= _WALK_PROFILE[0][0]:
        return _WALK_PROFILE[0][1]
    for i in range(len(_WALK_PROFILE) - 1):
        x0, z0 = _WALK_PROFILE[i]
        x1, z1 = _WALK_PROFILE[i + 1]
        if x <= x1:
            t = (x - x0) / (x1 - x0)
            return z0 + (z1 - z0) * t
    return _WALK_PROFILE[-1][1]


def _make_column_table(spec, length):
    """Build per-pixel lookup (col_id, u_in_col_or_None, crack_depth) across [0..length)."""
    entries = []
    pos = 0
    cid = 0
    for cw, kw in spec:
        entries.append((cid, pos, pos + cw, kw))
        pos += cw + kw
        cid += 1
    scale = length / float(pos)
    scaled = []
    for cid, a, b, kw in entries:
        scaled.append((cid, a * scale, b * scale, max(1.0, kw * scale)))
    return scaled


def _sample_column(scaled_cols, xw):
    """Return (col_id, u in [-1, 1] or None if in crack, crack_norm in [0, 1])."""
    for cid, a, b, kw in scaled_cols:
        if xw < a:
            # Inside crack before first column
            return cid, None, 1.0
        if a <= xw <= b:
            mid = 0.5 * (a + b)
            half = max(0.5, 0.5 * (b - a))
            return cid, (xw - mid) / half, 0.0
        if xw < b + kw:
            # Inside crack between this column and next
            t = (xw - b) / kw
            depth = math.sin(t * math.pi)
            return cid, None, depth
    return len(scaled_cols), None, 0.5


def _build_boulder_row(sx, y_curve_fn, deck_fn, seed, size_scale=1.0):
    """Place a chain of discrete uneven rounded boulders (4..7 px) along one edge."""
    boulders = []
    x = 3.0
    idx = 0
    while x < sx - 3.0:
        r1 = h3(idx, 1, seed, 701)
        r2 = h3(idx, 2, seed, 702)
        r3 = h3(idx, 3, seed, 703)
        r4 = h3(idx, 4, seed, 704)
        # Gentle size taper at the very bank joins so stones run smoothly into the cliffs
        end_t = _smoothstep(0.0, 14.0, x) * _smoothstep(sx, sx - 14.0, x)
        s = (0.72 + 0.28 * end_t) * size_scale
        rx = (2.0 + 2.45 * r1) * s         # diameter ~4.6..7.5 px (uneven)
        ry = (2.2 + 1.15 * r2) * s         # depth ~4.4..6.7 px
        rz = (2.0 + 2.25 * r3) * s         # dome height ~2.3..3.7 px above deck
        bx = x + rx
        if bx > sx - 2.0:
            break
        by = y_curve_fn(bx) + (r4 - 0.5) * 1.4
        bz = deck_fn(round(bx), round(by)) - 0.2
        # Vary individual boulder warmth from creamier to light brown
        tint = (h3(idx, 5, seed, 705) - 0.55) * 1.35
        boulders.append((bx, by, bz, rx, ry, rz, idx, tint))
        # Tight uneven spacing (-0.3..+0.9 px) with dark seam between individual stones
        gap = -0.3 + 1.2 * h3(idx, 6, seed, 706)
        x = bx + rx + gap
        idx += 1
    return boulders


def build_waterfall_rock_bridge():
    # With the pivot at map y=389, vy=0 faces row 53. Through the
    # narrows rows 46..48 (vy=32..55) must remain entirely underfoot.
    sx, sy, sz = 152, 70, 74
    data = bytearray(sx * sy * sz)

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[(z * sy + y) * sx + x] = c

    south_cols = _make_column_table(_SOUTH_COLS, sx)
    north_cols = _make_column_table(_NORTH_COLS, sx)

    def north_rim_y(x):
        return 58.5 - 11 * _smoothstep(39, 3, x) - 15 * _smoothstep(127, 149, x)

    def south_rim_y(x):
        return 28 - 26 * _smoothstep(51, 0, x) - 26 * _smoothstep(99, 151, x)

    def deck_center_z(x):
        # Top voxel index so top surface (z + 1) matches _walk_height(x)
        return _walk_height(x) - 0.85

    def deck_surface_z(x, y):
        # Break up cross-bridge 1-voxel elevation steps with organic multi-scale dither
        # (<= 0.55 px, never moving path height by more than 1 px) right up to the bank
        # joins so no straight plank lines form even on the steeper east approach.
        fade = _smoothstep(1.0, 5.0, x) * _smoothstep(150.0, 146.0, x)
        bend = 0.24 * math.sin(y * 0.21 + x * 0.05)
        coarse = (h3(x // 4, y // 4, 1, 560) - 0.5) * 0.54
        fine = (h3(x // 2, y // 2, 2, 561) - 0.5) * 0.34
        # The waterfall clips the rock behind the north shoulder at both landings.
        bank = max(_smoothstep(39, 11, x), _smoothstep(117, 139, x))
        lip = 3.2 * bank * _smoothstep(39, 50, y)
        return round(deck_center_z(x) + fade * (bend + coarse + fine + lip))

    deck_grid = [[deck_surface_z(x, y) for x in range(sx)] for y in range(sy)]

    cx = (sx - 1) * 0.5
    arch_rx = 54.0

    # 1. Core arched rock body, upright south & north rock column faces, and sand deck
    for x in range(sx):
        dz_c = deck_center_z(x)
        yn_rim = north_rim_y(x)
        ys_rim = south_rim_y(x)

        # Arch opening underneath: thinner in the middle (~15 px) than at the banks
        u_arch = (x - cx) / arch_rx
        if abs(u_arch) < 1.0:
            arch_peak = dz_c - 23
            arch_curve = arch_peak * ((1.0 - u_arch * u_arch) ** 0.52)
            cid_s, _, _ = _sample_column(south_cols, x)
            crag = (h3(cid_s, 11, 0, 530) - 0.5) * 2.4 + 0.8 * math.sin(x * 0.19)
            arch_z_base = int(round(clamp(arch_curve + crag, 0.0, dz_c - 20.0)))
        else:
            arch_z_base = 0

        # The two low shoulders merge into the banks.
        at_bank = (x < 22 or x > 130)

        for y in range(sy):
            y_south_edge = ys_rim - 6
            y_north_edge = min(float(sy - 1), yn_rim + 5.0)
            if y > y_north_edge + 1 or y < y_south_edge - 4:
                continue

            # Gentle organic feathering on the outer 0..3 px of the west overlap (x=23)
            if x < 4 and ys_rim + 2.0 < y < yn_rim - 2.0:
                w_cut = 0.8 + 1.8 * h3(0, y // 2, 1, 535)
                if x < w_cut:
                    continue

            top_z = deck_grid[y][x]
            # Slight downward rock shoulder only outside the boulder crests (not at bank joins)
            if not at_bank:
                if y < ys_rim - 2.5:
                    top_z -= int(round(clamp((ys_rim - 2.5 - y) * 0.40, 0.0, 2.0)))
                elif y > yn_rim + 1.5:
                    top_z -= int(round(clamp((y - (yn_rim + 1.5)) * 0.45, 0.0, 2.0)))

            arch_y_lift = 1 if (ys_rim + 4 <= y <= yn_rim - 4 and arch_z_base > 2) else 0
            z_lo = max(0, arch_z_base + arch_y_lift)
            z_hi = min(sz - 1, top_z)
            if z_lo > z_hi:
                continue

            in_south_face = y <= ys_rim - 0.5
            in_north_face = y >= yn_rim + 0.5
            on_sand = not in_south_face and not in_north_face

            for z in range(z_lo, z_hi + 1):
                # Undercut the shoulders between rounded pillars.
                if in_south_face:
                    wander = 0.85 * math.sin(z * 0.16 + x * 0.04) + 0.45 * math.cos(z * 0.31)
                    cid, u_col, c_depth = _sample_column(south_cols, x + wander)
                    col_j = (h3(cid, 3, 0, 531) - 0.5) * 0.85
                    ledge = 0.45 * math.sin((z - top_z) * 0.28 + cid * 1.3)
                    if u_col is not None:
                        bulge = 4.5 * math.sqrt(max(0.0, 1.0 - u_col * u_col)) + col_j + ledge
                        face_y = y_south_edge + 2.0 - bulge
                    else:
                        # Deep dark vertical crack of uneven width
                        face_y = y_south_edge + 2.4 + 2.2 * c_depth
                    if y < face_y:
                        continue

                    if z <= z_lo + 1 and z_lo > 0:
                        c = 13 if h3(x, y, z, 532) < 0.65 else 21
                    elif u_col is None:
                        c = 12 if c_depth > 0.35 else 13
                    else:
                        n_j = (h3(x // 2, y, z // 2, 533) - 0.5) * 0.65
                        shade = -0.65 * u_col + 0.22 * ledge + n_j
                        if z >= z_hi - 2:
                            shade += 0.25
                        if abs(u_col) > 0.84:
                            c = 12 if u_col > 0.88 else (13 if u_col > 0 else 14)
                        elif shade > 0.68:
                            c = 20 if z >= z_hi - 4 else 19
                        elif shade > 0.32:
                            c = 19 if n_j > 0.05 else 18
                        elif shade > -0.05:
                            c = 18 if n_j > 0.0 else 17
                        elif shade > -0.38:
                            c = 16 if n_j > -0.1 else 15
                        else:
                            c = 15 if n_j > -0.05 else 14
                    put(x, y, z, c)
                    continue

                # Sculpted upright north rock column face (real depth from behind!)
                if in_north_face:
                    wander = 0.85 * math.sin(z * 0.17 + x * 0.05 + 2.0) + 0.45 * math.cos(z * 0.29)
                    cid, u_col, c_depth = _sample_column(north_cols, x + wander)
                    col_j = (h3(cid, 7, 0, 541) - 0.5) * 0.9
                    ledge = 0.45 * math.sin((z - top_z) * 0.27 + cid * 1.7)
                    if u_col is not None:
                        bulge = 2.4 * math.sqrt(max(0.0, 1.0 - u_col * u_col)) + col_j + ledge
                        face_y = y_north_edge - 2.3 + bulge
                    else:
                        face_y = y_north_edge - 2.7 - 1.8 * c_depth
                    if y > face_y:
                        continue

                    if z <= z_lo + 1 and z_lo > 0:
                        c = 13 if h3(x, y, z, 542) < 0.65 else 21
                    elif u_col is None:
                        c = 12 if c_depth > 0.35 else 13
                    else:
                        n_j = (h3(x // 2, y, z // 2, 543) - 0.5) * 0.65
                        shade = -0.60 * u_col + 0.22 * ledge + n_j
                        if z >= z_hi - 2:
                            shade += 0.25
                        if abs(u_col) > 0.84:
                            c = 12 if u_col > 0.88 else (13 if u_col > 0 else 14)
                        elif shade > 0.65:
                            c = 20 if z >= z_hi - 4 else 19
                        elif shade > 0.28:
                            c = 19 if n_j > 0.05 else 18
                        elif shade > -0.08:
                            c = 18 if n_j > 0.0 else 17
                        elif shade > -0.40:
                            c = 16 if n_j > -0.1 else 15
                        else:
                            c = 15 if n_j > -0.05 else 14
                    put(x, y, z, c)
                    continue

                if z < z_hi - 1 and (x <= 3 or x >= sx - 3):
                    # Return the flutes around each abutment.
                    u = (y + 1.4 * math.sin(.28 * z)) % 10
                    put(x, y, z, 13 + round(5 * math.sin(math.pi * u / 10)))
                    continue

                # Smooth pale orange sand path (natural 2D sand grain matching the banks, zero stripes)
                if on_sand and z >= z_hi - 1:
                    patch = (
                        0.50 * math.sin(x * 0.17 + y * 0.21) * math.cos(x * 0.11 - y * 0.19)
                        + 0.35 * (h3(x // 3, y // 3, 0, 551) - 0.5)
                    )
                    grain = h3(x, y, 0, 550)
                    bank_blend = max(_smoothstep(18.0, 0.0, x), _smoothstep(134.0, 151.0, x))
                    if grain > 0.92:
                        c = 5  # warm ochre trail fleck
                    elif grain > 0.80 and patch > 0.05:
                        c = 4 if bank_blend < 0.4 else 3
                    elif patch > 0.12 or grain > 0.62:
                        c = 3 if bank_blend < 0.55 else 2
                    elif patch < -0.18 or grain < (0.24 + 0.18 * bank_blend):
                        c = 1
                    else:
                        c = 2
                    put(x, y, z, c)
                elif z <= z_lo + 2 and z_lo > 0:
                    put(x, y, z, 13 if z == z_lo else 21)
                else:
                    put(x, y, z, 15)

    # 2. Both long edges lined with a row of single rounded pale boulders (4..7 px each)
    south_boulders = _build_boulder_row(sx, south_rim_y, deck_surface_z, seed=101, size_scale=1.46)
    north_boulders = _build_boulder_row(sx, north_rim_y, deck_surface_z, seed=202, size_scale=1.1)

    # Sun vector in .vox coords: top + west + slightly south
    _sl = math.sqrt(0.42 * 0.42 + 0.25 * 0.25 + 0.87 * 0.87)
    sun_x, sun_y, sun_z = -0.42 / _sl, -0.25 / _sl, 0.87 / _sl

    # Track boulder ownership so adjacent touching stones get a dark crease between them
    b_owner = {}

    for row_id, row in enumerate((south_boulders, north_boulders)):
        for bx, by, bz, rx, ry, rz, b_idx, tint in row:
            uid = row_id * 1000 + b_idx
            x0 = max(0, int(math.floor(bx - rx - 1)))
            x1 = min(sx - 1, int(math.ceil(bx + rx + 1)))
            y0 = max(0, int(math.floor(by - ry - 1)))
            y1 = min(sy - 1, int(math.ceil(by + ry + 1)))
            z0 = max(0, int(math.floor(bz - 2)))
            z1 = min(sz - 1, int(math.ceil(bz + rz + 1)))
            for z in range(z0, z1 + 1):
                uz = (z - bz) / rz
                if uz < -0.85 or uz > 1.1:
                    continue
                for y in range(y0, y1 + 1):
                    uy = (y - by) / ry
                    for x in range(x0, x1 + 1):
                        ux = (x - bx) / rx
                        lump = (h3(x // 2, y // 2, z // 2, 600 + b_idx) - 0.5) * 0.14
                        uz_s = uz * (0.85 if uz < 0.0 else 1.0)
                        d = math.sqrt(ux * ux + uy * uy + uz_s * uz_s) + lump
                        if d > 1.0:
                            continue
                        key = (x, y, z)
                        if key in b_owner and b_owner[key] != uid:
                            # Contact crease between two neighboring stones -> shaded brown
                            put(x, y, z, 6)
                            continue
                        b_owner[key] = uid
                        nl = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
                        ndl = (ux * sun_x + uy * sun_y + uz * sun_z) / nl
                        shade = ndl + 0.25 * tint + (h3(x, y, z, 650 + b_idx) - 0.5) * 0.12
                        if uz < 0.0:
                            c = 6 if shade < 0.2 else 7
                        elif shade > 0.72 and uz > 0.55:
                            c = 11  # soft cream highlight crest
                        elif shade > 0.40:
                            c = 10  # warm cream-sandstone
                        elif shade > 0.10:
                            c = 9   # pale buff stone
                        elif shade > -0.18:
                            c = 8   # light brown-tan
                        elif shade > -0.45:
                            c = 7   # shaded light brown
                        else:
                            c = 6   # dark brown underside
                        put(x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), BRIDGE_PALETTE


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # West City sign (unchanged)
    sign_out = OUT_DIR / "west_city_sign.vox"
    sx, sy, sz, data, pal = build_west_city_sign().done()
    n = write_vox(str(sign_out), sx, sy, sz, data, pal)
    print(f"{sign_out.relative_to(ROOT)}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")

    # Waterfall rock bridge
    bridge_out = OUT_DIR / "waterfall_rock_bridge.vox"
    sx, sy, sz, data, pal = build_waterfall_rock_bridge()
    n = write_vox(str(bridge_out), sx, sy, sz, data, pal)
    print(f"{bridge_out.relative_to(ROOT)}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
