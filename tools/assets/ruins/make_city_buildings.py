#!/usr/bin/env python3
"""Generate ruined city wall slices, tall skyscraper, and awning shop models into assets/models/ruins/.

Run from the repository root:
  python3 tools/assets/ruins/make_city_buildings.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h2, h3, write_vox_list  # noqa: E402

# Indices 1..42 match tools/assets/ruins/make_ruins.py (16..24 are window indices
# matching `windows=16-24` in assets/packs/biomes/ruins.ini).
PALETTE = [
    # 1..10: Concrete & masonry greyscale
    (255, 255, 255),  # 1:  conc_bright
    (246, 238, 230),  # 2:  conc_cream  (exact GBA facade cream)
    (222, 222, 222),  # 3:  conc_light
    (189, 189, 189),  # 4:  conc_mid
    (156, 156, 156),  # 5:  conc_shade
    (123, 123, 123),  # 6:  conc_dark
    (90,  90,  90),   # 7:  conc_soot
    (65,  65,  65),   # 8:  soot_dark
    (41,  41,  41),   # 9:  void_dark
    (24,  24,  28),   # 10: void_black

    # 11..15: Warm weathered sandstone/dust tints
    (246, 230, 222),  # 11: dust_hi
    (222, 197, 180),  # 12: dust_light
    (205, 172, 148),  # 13: dust_mid
    (131, 106, 82),   # 14: dust_dark
    (92,  74,  58),   # 15: dust_deep

    # 16..24: Reflective cobalt & sky-blue windows (windows=16-24)
    (213, 238, 255),  # 16: glass_glare
    (213, 213, 255),  # 17: glass_pale
    (148, 205, 255),  # 18: glass_sky
    (148, 148, 255),  # 19: glass_hi    (also wall coping bright edge)
    (115, 115, 255),  # 20: glass_mid   (also wall coping flat top)
    (90,  172, 255),  # 21: glass_cyan
    (32,  98,  255),  # 22: glass_blue
    (32,  98,  172),  # 23: glass_slate
    (0,   0,   205),  # 24: glass_deep

    # 25..26: Deep indigo accent
    (18,  18,  128),  # 25: door_indigo
    (64,  156, 240),  # 26: door_cyan_mid

    # 27..32: Crimson accents
    (255, 76,  72),   # 27: red_glint
    (255, 28,  28),   # 28: red_bright
    (238, 8,   8),    # 29: red_main
    (204, 0,   0),    # 30: red_mid
    (168, 0,   0),    # 31: red_dark
    (116, 4,   8),    # 32: red_deep

    # 33..38: Warm wood / trim
    (205, 131, 82),   # 33: wood_hi
    (189, 106, 41),   # 34: wood_main
    (156, 86,  36),   # 35: wood_mid
    (139, 82,  41),   # 36: wood_dark
    (98,  57,  32),   # 37: wood_deep
    (68,  38,  20),   # 38: wood_void

    # 39..42: Steel / rooftop mechanicals
    (162, 102, 56),   # 39: rust_hi
    (118, 68,  38),   # 40: rust_dark
    (74,  78,  86),   # 41: steel_mid
    (46,  48,  54),   # 42: steel_dark

    # 43..55: Shop scalloped awning & cracked glass door exact GBA palette
    (255, 32,  65),   # 43: awn_red_hi
    (230, 98,  65),   # 44: awn_red_md
    (189, 0,   0),    # 45: awn_red_dk
    (255, 205, 148),  # 46: awn_crm_hi
    (255, 172, 90),   # 47: awn_crm_md
    (230, 164, 65),   # 48: awn_crm_dk
    (255, 90,  90),   # 49: awn_red_lt
    (57,  0,   123),  # 50: door_purp    (exact GBA lower door interior)
    (90,  0,   189),  # 51: door_purp_hi
    (32,  0,   74),   # 52: door_void
    (32,  213, 255),  # 53: door_cyan_hi
    (32,  164, 230),  # 54: door_cyan_md
    (148, 255, 255),  # 55: door_spec
    (148, 148, 255),  # 56: wall_cap_hi  (non-window copy for wall coping)
    (115, 115, 255),  # 57: wall_cap_mid (non-window copy for wall coping)
    (90,  90,  220),  # 58: wall_cap_dk  (non-window copy for wall coping side)
]

C_WHITE = 1
C_CREAM = 2
C_LIGHT = 3
C_MID = 4
C_SHADE = 5
C_DARK = 6
C_SOOT = 7
C_SOOT2 = 8
C_VOID = 9
C_BLACK = 10

C_DUST_HI = 11
C_DUST_LT = 12
C_DUST_MD = 13

C_GLARE = 16
C_GPALE = 17
C_GSKY = 18
C_GHI = 19
C_GMID = 20
C_GCYAN = 21
C_GBLUE = 22
C_GSLATE = 23
C_GDEEP = 24
C_DINDIGO = 25

C_STL_MD = 41
C_STL_DK = 42

C_AWN_RED_HI = 43
C_AWN_RED_MD = 44
C_AWN_RED_DK = 45
C_AWN_CRM_HI = 46
C_AWN_CRM_MD = 47
C_AWN_CRM_DK = 48
C_AWN_RED_LT = 49
C_DOOR_PURP = 50
C_DOOR_PURP_HI = 51
C_DOOR_VOID = 52
C_DOOR_CYAN_HI = 53
C_DOOR_CYAN_MD = 54
C_DOOR_SPEC = 55
C_WCAP_HI = 56
C_WCAP_MID = 57
C_WCAP_DK = 58


class SparseGrid:
    """Fast sparse voxel buffer for large hollow architectural models."""
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.sxy = sx * sy
        self.voxels = {}

    def set(self, x, y, z, col):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            k = z * self.sxy + y * self.sx + x
            if col:
                self.voxels[k] = col
            else:
                self.voxels.pop(k, None)

    def get(self, x, y, z):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            return self.voxels.get(z * self.sxy + y * self.sx + x, 0)
        return 0

    def fill(self, x0, y0, z0, x1, y1, z1, col):
        x0 = max(0, int(x0))
        x1 = min(self.sx, int(x1))
        y0 = max(0, int(y0))
        y1 = min(self.sy, int(y1))
        z0 = max(0, int(z0))
        z1 = min(self.sz, int(z1))
        sx, sxy, vox = self.sx, self.sxy, self.voxels
        if col:
            for z in range(z0, z1):
                zo = z * sxy
                for y in range(y0, y1):
                    yo = zo + y * sx
                    for x in range(x0, x1):
                        vox[yo + x] = col
        else:
            for z in range(z0, z1):
                zo = z * sxy
                for y in range(y0, y1):
                    yo = zo + y * sx
                    for x in range(x0, x1):
                        vox.pop(yo + x, None)

    def write_vox(self, path):
        sx, sxy = self.sx, self.sxy
        voxels = [(k % sx, k % sxy // sx, k // sxy, c) for k, c in sorted(self.voxels.items())]
        return write_vox_list(path, sx, self.sy, self.sz, voxels, PALETTE)


def ribbon_glass_color(u, z, seed=0):
    """Reflective cobalt-blue ribbon window matching GBA diagonal sky glare."""
    # Match GBA 8-px window band: rows 0..1 near sill have soft pale highlight,
    # diagonal bright cyan/glare reflection across cobalt-blue body.
    local_z = z % 8
    diag = (u + z * 1.15) % 16.0
    if local_z == 1 and diag < 10.0:
        return C_GPALE
    if local_z == 0:
        return C_GDEEP if diag > 8.0 else C_GBLUE
    if diag < 2.2:
        return C_GLARE
    if diag < 4.5:
        return C_GHI
    if diag < 7.0:
        return C_GMID
    if diag < 11.2:
        return C_GBLUE
    if diag < 13.5:
        return C_GDEEP
    return C_GBLUE if h2(int(u), int(z), seed) > 0.35 else C_GSLATE


def concrete_tone(x, y, z, base_col=C_CREAM, seed=11):
    """Clean GBA concrete wall tone with restrained architectural texture."""
    r = h3(x // 4, y // 4, z // 4, seed)
    if base_col == C_CREAM:
        if r > 0.90:
            return C_WHITE
        if r < 0.06:
            return C_LIGHT
        return C_CREAM
    if base_col == C_LIGHT:
        if r > 0.88:
            return C_CREAM
        if r < 0.08:
            return C_MID
        return C_LIGHT
    if base_col == C_MID:
        if r > 0.88:
            return C_LIGHT
        if r < 0.08:
            return C_SHADE
        return C_MID
    return base_col


# =============================================================================
# MODEL 1..3: Modular City Perimeter Wall (y = -100..-93 in Area 11)
# =============================================================================
def _wall_color(x, y, z, is_end_outer=False):
    """Exact GBA city-wall palette by height z in [0..47] and depth y in [0..15]."""
    # Blue periwinkle coping cap (top 3 px: z = 45..47)
    if z == 47:
        if y == 0 or y == 15 or is_end_outer:
            return C_DARK
        if y <= 2 or y >= 13:
            return C_WCAP_HI
        return C_WCAP_MID
    if z == 46:
        if y == 0 or y == 15 or is_end_outer:
            return C_WCAP_HI if (y == 0 or y == 15) else C_WCAP_DK
        return C_WCAP_MID
    if z == 45:
        if y == 0 or y == 15 or is_end_outer:
            return C_DARK
        return C_WCAP_DK

    # Under-coping bevel and shadow gradient.
    if z == 44:
        return C_SHADE
    if z >= 42:
        return C_MID
    if z >= 40:
        return C_LIGHT
    if z == 0:
        return C_LIGHT
    if z == 1 and (y == 0 or y == 15):
        return C_DUST_HI
    return C_CREAM


def build_wall_slice():
    """8x16x48 seamless modular 1-tile slice of the blue-capped concrete city wall."""
    SX, SY, SZ = 8, 16, 48
    g = SparseGrid(SX, SY, SZ)
    # Flush south/north profiles guarantee identical corner AO and sun self-shadow
    # across vx=0 and vx=7 so repeating tiles merge with zero 8-px seams.
    for z in range(SZ):
        for y in range(SY):
            on_surface = (y == 0 or y == SY - 1 or z == 0 or z >= SZ - 3)
            if not on_surface:
                continue
            col = _wall_color(0, y, z, False)
            for x in range(SX):
                g.set(x, y, z, col)
    # Cap interior east/west faces with solid 1-px ends so back/angled views never peek inside
    for z in range(1, SZ - 3):
        col = _wall_color(0, 8, z, False)
        for y in range(1, SY - 1):
            g.set(0, y, z, col)
            g.set(SX - 1, y, z, col)
    return g


def build_wall_end(east_end=True):
    """8x16x48 rounded end cap of the city wall under an overhanging blue coping."""
    SX, SY, SZ = 8, 16, 48
    g = SparseGrid(SX, SY, SZ)

    def place_x(lx):
        return lx if east_end else (SX - 1 - lx)

    # 1. Blue coping cap (z = 45..47) overhangs the rounded concrete body by 2 px.
    for z in range(45, SZ):
        for y in range(SY):
            for lx in range(SX):
                is_outer = (lx == SX - 1)
                if z == 45 or z == 46 or z == 47 or y == 0 or y == SY - 1 or lx == 0 or is_outer:
                    col = _wall_color(lx, y, z, is_outer)
                    if z == 46 and is_outer:
                        col = C_MID if (y == 0 or y == SY - 1) else C_WCAP_HI
                    if z == 47 and is_outer and 1 <= y <= SY - 2:
                        col = C_MID
                    g.set(place_x(lx), y, z, col)

    # 2. Rounded concrete body (z = 0..44): inset 2 px from outer cap (lx = 0..5),
    #    curving smoothly around the nose in (lx, y) and tapering 1 px at the very bottom.
    for z in range(0, 45):
        bot_inset = 1.0 if z == 0 else (0.5 if z == 1 else 0.0)
        max_lx = 5.0 - bot_inset
        for y in range(SY):
            # Distance from horizontal centerline (y = 7.5)
            dy = abs(y - 7.5)
            for lx in range(0, 6):
                # Rounded end radius r = 3.2 along lx in [2.5..max_lx]
                in_body = True
                if lx > max_lx - 2.8 and dy > 4.8:
                    dx = lx - (max_lx - 2.8)
                    cy = dy - 4.8
                    if dx * dx + cy * cy > 2.95 * 2.95:
                        in_body = False
                if lx > max_lx + 0.15:
                    in_body = False
                if not in_body:
                    continue
                # Shade the rounded end nose cleanly like the 2D art (LLMMDD)
                col = _wall_color(lx, y, z, False)
                if col == C_CREAM or col == C_LIGHT or col == C_DUST_HI:
                    if lx >= max_lx - 0.5:
                        col = C_DARK
                    elif lx >= max_lx - 1.5:
                        col = C_SHADE if (y <= 1 or y >= SY - 2) else C_MID
                    elif lx >= max_lx - 2.5:
                        col = C_MID if (y <= 1 or y >= SY - 2) else C_LIGHT
                    elif lx >= max_lx - 3.5 and (y == 0 or y == SY - 1):
                        col = C_LIGHT
                elif z >= 40 and lx >= max_lx - 1.5:
                    col = C_DARK if lx >= max_lx - 0.5 else C_SHADE
                g.set(place_x(lx), y, z, col)
    return g


# =============================================================================
# MODEL 4: Tall West Blue-Window Skyscraper (x = -40..-27, y = -151..-119)
# =============================================================================
def build_tall_tower():
    """112x128x256 tall modernist skyscraper with 3 groups of 4 cobalt ribbon bands."""
    SX, SY, SZ = 112, 128, 256
    g = SparseGrid(SX, SY, SZ)

    # Exact GBA east edge leaves a 2-px dirt margin on tile -27 (vx = 0..109).
    x_min, x_max = 0, 109
    y_min, y_max = 0, SY - 1
    r_corner = 6.0

    # Precompute 2D plan mask + signed inset depth for fast hollow shell generation
    # shell_dist[y][x] = 0 outside, 1 outer skin, 2 inner backing (recessed windows), 3+ interior
    plan_dist = [[0] * SX for _ in range(SY)]
    for y in range(SY):
        for x in range(SX):
            if x < x_min or x > x_max or y < y_min or y > y_max:
                continue
            # Rounded corners on east & west (west keeps clean architectural rounding too)
            cx = clamp(x, x_min + r_corner, x_max - r_corner)
            cy = clamp(y, y_min + r_corner, y_max - r_corner)
            dx = x - cx
            dy = y - cy
            d_corner = math.hypot(dx, dy)
            if d_corner > r_corner + 0.35:
                continue
            d_edge = min(x - x_min, x_max - x, y - y_min, y_max - y)
            if dx != 0 or dy != 0:
                d_edge = min(d_edge, r_corner + 0.35 - d_corner)
            plan_dist[y][x] = int(math.floor(d_edge)) + 1

    outer_pts = []
    inner_pts = []
    roof_pts = []
    for y in range(SY):
        for x in range(SX):
            d = plan_dist[y][x]
            if d >= 1:
                roof_pts.append((x, y, d))
            if d == 1:
                outer_pts.append((x, y))
            elif d == 2:
                inner_pts.append((x, y))

    # 12 GBA window bands (3 groups of 4, separated by 16-px cream belts).
    win_bands = [
        (56, 64), (72, 80), (88, 96), (104, 112),
        (128, 136), (144, 152), (160, 168), (176, 184),
        (200, 208), (216, 224), (232, 240), (247, 254),
    ]
    win_z = [False] * SZ
    for a, b in win_bands:
        for z in range(a, min(b, SZ)):
            win_z[z] = True

    # Subtle base weathering cracks.
    def is_base_crack(x, y, z):
        if z > 18 or z < 1:
            return False
        if y <= 1:
            for cx, h_top, sl in ((86.0, 14, -0.15), (96.0, 11, 0.2), (38.0, 8, -0.1)):
                if z <= h_top and abs(x - (cx + z * sl + math.sin(z * 0.7) * 0.8)) < 0.85:
                    return True
        if x >= x_max - 1:
            for cy, h_top, sl in ((22.0, 15, 0.2), (68.0, 12, -0.15), (104.0, 14, 0.1)):
                if z <= h_top and abs(y - (cy + z * sl + math.sin(z * 0.6) * 0.8)) < 0.85:
                    return True
        return False

    # 1. Outer wall shell (z = 0..255)
    wall_top = 254  # parapet rises to 255
    for z in range(0, wall_top):
        in_w = win_z[z]
        is_belt = (112 <= z < 128) or (184 <= z < 200)
        is_sill = (z > 0 and win_z[z - 1] and not in_w) or (z + 1 < SZ and win_z[z + 1] and not in_w)
        for x, y in outer_pts:
            on_curve = (x < x_min + r_corner or x > x_max - r_corner) and (
                y < y_min + r_corner or y > y_max - r_corner
            )
            if in_w:
                # Recessed ribbon windows: omit outer voxel on flat wall runs,
                # keep solid glass wrapping smoothly around curved corners
                if on_curve:
                    u = x + y
                    col = ribbon_glass_color(u, z, seed=41)
                    if x >= x_max - 1:
                        col = C_GDEEP if col == C_GBLUE else (C_GSLATE if col == C_GMID else col)
                    g.set(x, y, z, col)
                continue

            # Concrete facade & curved corner shading
            if is_base_crack(x, y, z):
                col = C_SHADE if z > 4 else C_DARK
            elif z == 0:
                col = C_LIGHT
            elif is_sill and (y == y_min or x == x_max):
                col = C_LIGHT
            elif x >= x_max - 1 and y >= y_min + 2:
                # Subtle GBA shaded east-corner curve
                col = C_MID if x == x_max else C_LIGHT
            elif x >= x_max - 3 and y == y_min:
                col = C_LIGHT if x == x_max - 3 else C_MID
            elif is_belt and (z == 119 or z == 191):
                # Subtle mid-belt architectural joint line
                col = C_LIGHT
            else:
                col = concrete_tone(x, y, z, C_CREAM, seed=71)
            g.set(x, y, z, col)

        # Inner backing layer: recessed cobalt glass on window rows, solid concrete behind curves
        for x, y in inner_pts:
            if in_w:
                u = (x if (y <= y_min + 3 or y >= y_max - 3) else y)
                col = ribbon_glass_color(u, z, seed=41)
                g.set(x, y, z, col)
            elif z == 0 or z == wall_top - 1:
                g.set(x, y, z, C_CREAM)

    # 2. Clean parapet rim & recessed architectural rooftop (z = 250..255)
    roof_deck_z = 251
    for x, y, d in roof_pts:
        if d <= 2:
            # Raised cream parapet with crisp light coping edge
            g.set(x, y, 254, C_LIGHT if d == 1 else C_CREAM)
            g.set(x, y, 255, C_WHITE if (d == 1 and (y == y_min or x == x_min)) else C_LIGHT)
        else:
            # Gravel/concrete roof membrane
            r = h2(x // 3, y // 3, 83)
            g.set(x, y, roof_deck_z, C_MID if r > 0.3 else C_SHADE)
            if d == 3:
                # Parapet inner curb
                g.set(x, y, roof_deck_z + 1, C_SHADE)
                g.set(x, y, roof_deck_z + 2, C_MID)

    # Rooftop mechanical penthouse & HVAC units (tucked low inside parapet so they
    # never protrude past the 2D silhouette at yaw 0, pitch 45)
    g.fill(26, 42, roof_deck_z + 1, 74, 84, roof_deck_z + 4, C_MID)
    for y in range(42, 84):
        for x in range(26, 74):
            border = (x == 26 or x == 73 or y == 42 or y == 83)
            g.set(x, y, roof_deck_z + 4, C_LIGHT if border else C_SHADE)
    # Two HVAC blower boxes
    for bx in (32, 54):
        g.fill(bx, 90, roof_deck_z + 1, bx + 14, 104, roof_deck_z + 4, C_LIGHT)
        g.fill(bx + 2, 92, roof_deck_z + 4, bx + 12, 102, roof_deck_z + 4, C_DARK)

    # 3. Ground floor perimeter skirt so bottom never shows gaps
    for x, y, d in roof_pts:
        if d <= 3:
            g.set(x, y, 0, C_LIGHT if d == 1 else C_MID)

    return g


# =============================================================================
# MODEL 5: Commercial Awning Shop Building (x = -23..-4, y = -152..-136)
# =============================================================================
def build_shop_building():
    """160x68x136 storefront with 5 cobalt window bands, triple striped awnings & cracked doors."""
    SX, SY, SZ = 160, 68, 136
    g = SparseGrid(SX, SY, SZ)

    # Main concrete building footprint:
    #   vx in [2..157] (exact GBA rounded body with 2-px dirt margins on tiles -23 & -4)
    #   vy in [4..67]  (64 px = 8 tiles deep; vy=0..3 is reserved in front for the 3D awnings!)
    x_min, x_max = 2, 157
    y_front, y_back = 4, SY - 1
    r_corner = 6.0
    wall_top = 132

    plan_dist = [[0] * SX for _ in range(SY)]
    for y in range(y_front, y_back + 1):
        for x in range(x_min, x_max + 1):
            cx = clamp(x, x_min + r_corner, x_max - r_corner)
            cy = clamp(y, y_front + r_corner, y_back - r_corner)
            dx = x - cx
            dy = y - cy
            d_corner = math.hypot(dx, dy)
            if d_corner > r_corner + 0.35:
                continue
            d_edge = min(x - x_min, x_max - x, y - y_front, y_back - y)
            if dx != 0 or dy != 0:
                d_edge = min(d_edge, r_corner + 0.35 - d_corner)
            plan_dist[y][x] = int(math.floor(d_edge)) + 1

    outer_pts = []
    inner_pts = []
    roof_pts = []
    for y in range(y_front, y_back + 1):
        for x in range(x_min, x_max + 1):
            d = plan_dist[y][x]
            if d >= 1:
                roof_pts.append((x, y, d))
            if d == 1:
                outer_pts.append((x, y))
            elif d == 2:
                inner_pts.append((x, y))

    # 5 cobalt ribbon window bands.
    win_bands = [(56, 64), (72, 80), (88, 96), (104, 112), (120, 128)]
    win_z = [False] * SZ
    for a, b in win_bands:
        for z in range(a, min(b, SZ)):
            win_z[z] = True

    # Base cracks on west and east lower facade.
    def is_shop_crack(x, y, z):
        if y > y_front + 1 or z < 1 or z > 22:
            return False
        # West SW diagonal crack (lx = 4..26, z = 4..14)
        if 4 <= x <= 26 and 3 <= z <= 14:
            target_z = 11.5 - (x - 4) * 0.35 + math.sin(x * 0.55) * 1.6
            if abs(z - target_z) < 0.9:
                return True
            if 10 <= x <= 18 and abs(z - (target_z + (x - 10) * 0.6)) < 0.8:
                return True
        # Minor hairline cracks near base corners (lx = 36, 48, 128, 146)
        for cx, h_top, sl in ((148.0, 12, -0.15), (132.0, 8, 0.25), (36.0, 7, -0.2)):
            if z <= h_top and abs(x - (cx + z * sl + math.sin(z * 0.8) * 0.6)) < 0.8:
                return True
        return False

    # 1. Main building shell + recessed wrap-around cobalt ribbon windows
    for z in range(0, wall_top):
        in_w = win_z[z]
        is_sill = (z > 0 and win_z[z - 1] and not in_w) or (z + 1 < SZ and win_z[z + 1] and not in_w)
        for x, y in outer_pts:
            # Leave doorway opening on south facade (vx = 56..103, z = 0..31)
            if y == y_front and 56 <= x <= 103 and z <= 31:
                continue
            on_curve = (x < x_min + r_corner or x > x_max - r_corner) and (
                y < y_front + r_corner or y > y_back - r_corner
            )
            if in_w:
                if on_curve:
                    u = x + y
                    col = ribbon_glass_color(u, z, seed=53)
                    if x <= x_min + 1 or x >= x_max - 1:
                        col = C_GDEEP if col == C_GBLUE else (C_GSLATE if col == C_GMID else col)
                    g.set(x, y, z, col)
                continue

            if is_shop_crack(x, y, z):
                col = C_DARK if z < 8 else C_SHADE
            elif z == 0:
                col = C_LIGHT
            elif is_sill and y == y_front:
                col = C_LIGHT
            elif (x <= x_min + 2 or x >= x_max - 2) and y <= y_front + 2:
                # Curved vertical GBA facade edge shading
                dist_x = min(x - x_min, x_max - x)
                col = C_MID if dist_x <= 1 else C_LIGHT
            elif x <= x_min + 1 or x >= x_max - 1:
                col = C_LIGHT if x <= x_min + 1 else C_MID
            else:
                col = concrete_tone(x, y, z, C_CREAM, seed=91)
            g.set(x, y, z, col)

        for x, y in inner_pts:
            if y == y_front + 1 and 56 <= x <= 103 and z <= 31:
                continue
            if in_w:
                u = (x if (y <= y_front + 3 or y >= y_back - 3) else y)
                g.set(x, y, z, ribbon_glass_color(u, z, seed=53))
            elif z == 0 or z == wall_top - 1:
                g.set(x, y, z, C_CREAM)

    # 2. Recessed double cracked glass doors with white frames and dark violet lower interior.
    door_x0, door_x1 = 56, 103
    door_top = 31
    # Deep dark interior recess behind doors (vy = y_front+3 .. y_front+5)
    for z in range(0, door_top + 1):
        for x in range(door_x0, door_x1 + 1):
            g.set(x, y_front + 4, z, C_DOOR_VOID)
            g.set(x, y_front + 5, z, C_BLACK)
    # Side jambs & lintel reveal (vy = y_front .. y_front+3)
    for z in range(0, door_top + 1):
        for y in range(y_front, y_front + 4):
            g.set(door_x0, y, z, C_WHITE if y == y_front else C_LIGHT)
            g.set(door_x0 + 1, y, z, C_LIGHT if y == y_front else C_MID)
            g.set(door_x1 - 1, y, z, C_LIGHT if y == y_front else C_MID)
            g.set(door_x1, y, z, C_MID if y == y_front else C_SHADE)
            # Center mullion between the two doors (vx = 79..80)
            g.set(79, y, z, C_MID if y == y_front else C_SHADE)
            g.set(80, y, z, C_WHITE if y == y_front else C_LIGHT)
    for x in range(door_x0, door_x1 + 1):
        for y in range(y_front, y_front + 4):
            g.set(x, y, door_top, C_WHITE if y == y_front else C_LIGHT)
            g.set(x, y, door_top - 1, C_LIGHT if y == y_front else C_MID)
            g.set(x, y, 0, C_MID if y == y_front else C_LIGHT)
            g.set(x, y, 1, C_WHITE if y == y_front else C_CREAM)

    # Glass panels recessed at vy = y_front + 2 (with dark violet interior behind at vy = y_front + 3)
    for door_idx, (px0, px1) in enumerate(((58, 78), (81, 101))):
        pw = px1 - px0
        for z in range(2, door_top - 1):
            for x in range(px0, px1 + 1):
                u = (x - px0) / float(pw)  # 0..1 across this door leaf
                # Jagged crack boundary separating lower deep-purple void from upper cyan glass.
                if door_idx == 0:
                    crack_z = 11.0 + 7.5 * math.exp(-((u - 0.15) / 0.25) ** 2) + 4.0 * math.sin(u * 13.0)
                    if u < 0.12:
                        crack_z += 5.0
                else:
                    crack_z = 11.5 + 8.0 * math.exp(-((u - 0.85) / 0.25) ** 2) + 3.5 * math.cos(u * 12.0)
                    if u > 0.88:
                        crack_z += 5.0
                # Extra jagged crack line running diagonally through upper glass
                if z < crack_z:
                    # Broken-out / shadowed purple interior (exact GBA (57,0,123))
                    col = C_DOOR_PURP_HI if abs(z - crack_z) < 1.3 else C_DOOR_PURP
                    g.set(x, y_front + 3, z, col)
                else:
                    # Reflective blue & cyan upper glass pane
                    diag = (x - px0) * 0.85 + z * 0.95
                    crack_line = abs((x - px0) * 0.7 - (z - 16.0)) < 0.85 and z < 26
                    if crack_line:
                        col = C_DINDIGO
                    elif (diag % 18.0) < 2.4:
                        col = C_DOOR_SPEC
                    elif (diag % 18.0) < 6.0:
                        col = C_DOOR_CYAN_HI
                    elif (diag % 18.0) < 10.0:
                        col = C_DOOR_CYAN_MD
                    elif (diag % 18.0) < 14.5:
                        col = C_GBLUE
                    else:
                        col = C_GDEEP
                    g.set(x, y_front + 2, z, col)

    # Retain the jagged violet break. Steel pulls stand off the two
    # surviving centre stiles and the sill projects beyond the glass.
    for x in range(56, 104):
        g.set(x, y_front - 1, 0, C_STL_MD)
        g.set(x, y_front - 1, 1, C_WHITE)
    for x in (75, 84):
        for z in range(12, 21):
            if z in (12, 20):
                for y in range(y_front - 1, y_front + 4):
                    g.set(x, y, z, C_STL_DK)
            g.set(x, y_front - 2, z, C_WHITE if z >= 14 else C_LIGHT)

    # 3. Protruding triple red-and-cream striped awnings (lx = 48..111, vz = 35..47).
    domes = [
        (55.5, 8.0,  35.0, 42.2, 4.0),
        (79.5, 16.0, 35.0, 47.4, 4.5),
        (103.5, 8.0, 35.0, 42.2, 4.0),
    ]
    for cx, rx, z_base, z_peak, proj in domes:
        rz = z_peak - z_base
        for x in range(int(math.floor(cx - rx)), int(math.ceil(cx + rx)) + 1):
            nx = (x + 0.5 - cx) / rx
            if abs(nx) > 1.0:
                continue
            arch_top = z_base + rz * math.sqrt(max(0.0, 1.0 - nx * nx))
            # Outward dome protrusion (curved barrel/dome bulge in front of y_front)
            for z in range(int(z_base), int(math.floor(arch_top)) + 1):
                nz = clamp((z - z_base) / max(1.0, rz), 0.0, 1.0)
                # Quarter-ellipsoid dome profile: full overhang at valence (z=35),
                # curving smoothly back to the wall at the top crest (z=arch_top)
                dom_rad = math.sqrt(max(0.0, 1.0 - nx * nx * 0.72 - nz * nz * 0.85))
                y_out = int(round(y_front - proj * dom_rad))
                y_out = clamp(y_out, 0, y_front - 1)
                # Alternating vertical red & warm cream stripes (4-px period like GBA art!)
                stripe_phase = ((x - int(cx)) % 4 + 4) % 4
                is_red = (stripe_phase < 2)
                for y in range(y_out, y_front):
                    # Leave hollow underside except the front curved shell & valence lip
                    is_skin = (y == y_out or z == int(z_base) or z >= int(math.floor(arch_top)) - 1)
                    if not is_skin:
                        continue
                    if z == int(z_base):
                        # Crisp dark crimson scalloped bottom valence trim
                        col = C_AWN_RED_DK if y == y_out else C_AWN_CRM_DK
                    elif is_red:
                        if nz > 0.65:
                            col = C_AWN_RED_LT if stripe_phase == 0 else C_AWN_RED_HI
                        elif nz > 0.25:
                            col = C_AWN_RED_HI if stripe_phase == 0 else C_AWN_RED_MD
                        else:
                            col = C_AWN_RED_MD
                    else:
                        if nz > 0.55:
                            col = C_AWN_CRM_HI
                        elif nz > 0.20:
                            col = C_AWN_CRM_MD
                        else:
                            col = C_AWN_CRM_DK
                    g.set(x, y, z, col)

    # Subtle warm cast-shadow band on facade right under the awnings (vz = 32..34)
    for x in range(49, 111):
        for z in (32, 33, 34):
            if g.get(x, y_front, z) == C_CREAM:
                g.set(x, y_front, z, C_DUST_MD if z == 34 else C_DUST_LT)

    # 4. Rooftop parapet rim, dark coping, and mechanical details (z = 128..135).
    roof_deck_z = 129
    for x, y, d in roof_pts:
        if d <= 2:
            g.set(x, y, 132, C_DARK if d == 1 else C_SHADE)
            g.set(x, y, 133, C_SOOT if d == 1 else C_DARK)
            g.set(x, y, 134, C_DARK if d == 1 else C_SHADE)
        else:
            r = h2(x // 3, y // 3, 137)
            g.set(x, y, roof_deck_z, C_SHADE if r > 0.35 else C_DARK)
            if d == 3:
                g.set(x, y, roof_deck_z + 1, C_DARK)
                g.set(x, y, roof_deck_z + 2, C_SHADE)

    # Low rooftop HVAC units & skylight hatch (recessed below parapet top)
    g.fill(22, 22, roof_deck_z + 1, 56, 46, roof_deck_z + 4, C_MID)
    for y in range(22, 46):
        for x in range(22, 56):
            border = (x == 22 or x == 55 or y == 22 or y == 45)
            g.set(x, y, roof_deck_z + 4, C_LIGHT if border else C_STL_MD)
    for bx in (104, 126):
        g.fill(bx, 24, roof_deck_z + 1, bx + 16, 42, roof_deck_z + 4, C_LIGHT)
        g.fill(bx + 2, 26, roof_deck_z + 4, bx + 14, 40, roof_deck_z + 4, C_STL_DK)
    # Roof access stairhead at center-back
    g.fill(68, 36, roof_deck_z + 1, 92, 54, roof_deck_z + 5, C_LIGHT)
    g.fill(69, 37, roof_deck_z + 5, 91, 53, roof_deck_z + 5, C_MID)

    # Ground perimeter footing
    for x, y, d in roof_pts:
        if d <= 3 and not (y == y_front and 56 <= x <= 103):
            g.set(x, y, 0, C_LIGHT if d == 1 else C_MID)

    return g


def main():
    out_dir = os.path.join("assets", "models", "ruins")
    os.makedirs(out_dir, exist_ok=True)
    builders = [
        ("ruin_wall_slice.vox", build_wall_slice),
        ("ruin_wall_end_e.vox", lambda: build_wall_end(east_end=True)),
        ("ruin_wall_end_w.vox", lambda: build_wall_end(east_end=False)),
        ("ruin_tall_tower.vox", build_tall_tower),
        ("ruin_shop_building.vox", build_shop_building),
    ]
    for name, fn in builders:
        g = fn()
        path = os.path.join(out_dir, name)
        n = g.write_vox(path)
        print(f"wrote {path}: {g.sx}x{g.sy}x{g.sz}, {n} voxels")


if __name__ == "__main__":
    main()
