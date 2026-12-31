#!/usr/bin/env python3
"""Generate Kame House on Master Roshi's island (assets/models/buildings/kame_house.vox).

Run from the repository root:
  python3 tools/assets/buildings/make_kame_house.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import clamp, h3, hollow_interior, write_vox  # noqa: E402

OUT = os.path.join("assets", "models", "buildings", "kame_house.vox")

# World-coordinate bounding box (1 voxel = 1 GBA pixel):
#   WX in [240, 404) -> SX = 164   (center WX = 322.0)
#   WZ in [1512, 1632) -> SY = 120 (center WZ = 1572.0; vy = 1631 - WZ)
#   WY in [0, 120) -> SZ = 120
WX0 = 240
WZ_MAX = 1631
SX, SY, SZ = 164, 120, 120

# Anchor tile (32, 198) NW corner = (256, 1584):
#   origin_x = 322.0 - 256 = 66.0
#   origin_z = 1572.0 - 1584 = -12.0
ANCHOR_WX, ANCHOR_WZ = 256, 1584

# Palette (indices 1..38; sampled from Kame House GBA tiles)
PALETTE = [
    # 1..5: Pink clapboard siding
    (255, 224, 244),  # 1: pink_hi (sunlit clapboard top)
    (255, 214, 239),  # 2: pink_main
    (255, 178, 220),  # 3: pink_mid
    (255, 148, 206),  # 4: pink_groove (clapboard seam)
    (232, 102, 174),  # 5: pink_shade (under-eave / deep groove)

    # 6..10: Bright red roof tiles & porch shingles
    (255, 110, 106),  # 6: roof_hi
    (255, 36, 36),    # 7: roof_bright
    (226, 14, 14),    # 8: roof_main
    (178, 8, 12),     # 9: roof_shade
    (122, 4, 10),     # 10: roof_mortar

    # 11..15: White trim, shutters, porch columns & steps
    (255, 255, 255),  # 11: white_hi
    (238, 238, 242),  # 12: white_main
    (214, 214, 220),  # 13: white_mid
    (184, 184, 192),  # 14: white_shade
    (144, 144, 154),  # 15: white_dark (louver slot / step shadow)

    # 16..20: Sky-reflecting window glass (mark 16-20 in pack.ini windows= for night glow!)
    (236, 248, 255),  # 16: glass_glint
    (188, 226, 255),  # 17: glass_light
    (140, 196, 252),  # 18: glass_mid
    (102, 154, 232),  # 19: glass_deep
    (74, 114, 198),   # 20: glass_dark

    # 21..23: "KAME HOUSE" crimson lettering
    (224, 34, 48),    # 21: letter_bright
    (189, 8, 20),     # 22: letter_main
    (142, 4, 14),     # 23: letter_dark

    # 24..27: Dark recessed interior & wooden doorway threshold
    (26, 20, 18),     # 24: int_dark
    (52, 36, 26),     # 25: int_wall
    (148, 92, 48),    # 26: int_floor
    (106, 62, 30),    # 27: int_floor_dark

    # 28..31: Warm brick chimney & vent cap
    (216, 138, 112),  # 28: brick_hi
    (188, 98, 76),    # 29: brick_main
    (148, 68, 52),    # 30: brick_shade
    (96, 92, 98),     # 31: chimney_cap
]

PINK_HI, PINK_MAIN, PINK_MID, PINK_GROOVE, PINK_SHADE = 1, 2, 3, 4, 5
ROOF_HI, ROOF_BRIGHT, ROOF_MAIN, ROOF_SHADE, ROOF_MORTAR = 6, 7, 8, 9, 10
WHITE_HI, WHITE_MAIN, WHITE_MID, WHITE_SHADE, WHITE_DARK = 11, 12, 13, 14, 15
GLASS_GLINT, GLASS_LIGHT, GLASS_MID, GLASS_DEEP, GLASS_DARK = 16, 17, 18, 19, 20
LET_BRIGHT, LET_MAIN, LET_DARK = 21, 22, 23
INT_DARK, INT_WALL, INT_FLOOR, INT_FLOOR_DARK = 24, 25, 26, 27
BRICK_HI, BRICK_MAIN, BRICK_SHADE, CHIMNEY_CAP = 28, 29, 30, 31


# 5x7 crisp pixel font for "KAME" and "HOUSE"
FONT_5X7 = {
    "K": [
        "10001",
        "10010",
        "10100",
        "11000",
        "10100",
        "10010",
        "10001",
    ],
    "A": [
        "01110",
        "10001",
        "10001",
        "11111",
        "10001",
        "10001",
        "10001",
    ],
    "M": [
        "10001",
        "11011",
        "10101",
        "10101",
        "10001",
        "10001",
        "10001",
    ],
    "E": [
        "11111",
        "10000",
        "10000",
        "11110",
        "10000",
        "10000",
        "11111",
    ],
    "H": [
        "10001",
        "10001",
        "10001",
        "11111",
        "10001",
        "10001",
        "10001",
    ],
    "O": [
        "01110",
        "10001",
        "10001",
        "10001",
        "10001",
        "10001",
        "01110",
    ],
    "U": [
        "10001",
        "10001",
        "10001",
        "10001",
        "10001",
        "10001",
        "01110",
    ],
    "S": [
        "01111",
        "10000",
        "10000",
        "01110",
        "00001",
        "00001",
        "11110",
    ],
}


class Grid:
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def set_w(self, wx, wy, wz, col):
        vx = wx - WX0
        vy = WZ_MAX - wz
        vz = wy
        if 0 <= vx < self.sx and 0 <= vy < self.sy and 0 <= vz < self.sz:
            self.data[(vz * self.sy + vy) * self.sx + vx] = col

    def get_w(self, wx, wy, wz):
        vx = wx - WX0
        vy = WZ_MAX - wz
        vz = wy
        if 0 <= vx < self.sx and 0 <= vy < self.sy and 0 <= vz < self.sz:
            return self.data[(vz * self.sy + vy) * self.sx + vx]
        return 0


def clapboard_pink(wx, wy, wz, shaded=False):
    """Horizontal pink clapboard siding with crisp 4-px plank courses."""
    row = wy % 4
    n = h3(wx, wy, wz, 17)
    if row == 0:
        return PINK_SHADE if shaded else PINK_GROOVE
    if row == 1:
        return PINK_GROOVE if shaded else PINK_MID
    if shaded:
        return PINK_MID if row == 2 else PINK_MAIN
    if row == 3 and n > 0.65:
        return PINK_HI
    return PINK_MAIN


def glass_pane_color(u, v, w, h):
    """Sky-reflecting pale-blue window glass with diagonal sunlit glare streaks."""
    # u in [0, w-1], v in [0, h-1] (v=0 bottom, v=h-1 top)
    diag = (u / max(1.0, w - 1)) * 0.72 + (v / max(1.0, h - 1)) * 0.55
    streak = abs((u - v * 0.85) - w * 0.25)
    streak2 = abs((u - v * 0.85) - w * 0.58)
    if streak < 2.2 or streak2 < 1.3:
        return GLASS_GLINT if v > h * 0.35 else GLASS_LIGHT
    if diag > 0.92:
        return GLASS_LIGHT
    if diag > 0.64:
        return GLASS_MID
    if diag > 0.36:
        return GLASS_DEEP
    return GLASS_DARK


def draw_shuttered_window(g, face, center_u, y0, y1, glass_w, shutter_w, wall_coord, out_dir):
    """Draw a recessed glass window with frame, sill, and louvered shutters on face 'x' or 'z'."""
    gh = y1 - y0 + 1
    u0 = center_u - glass_w // 2
    u1 = u0 + glass_w - 1

    def put(u, wy, depth, col):
        # depth=0 is flush with wall_coord, +1 protrudes outward, -1 recessed inward
        c = wall_coord + depth * out_dir
        if face == "z":
            g.set_w(u, wy, c, col)
        else:
            g.set_w(c, wy, u, col)

    # Clear wall opening and set recessed glass at depth=-1
    for wy in range(y0, y1 + 1):
        for u in range(u0, u1 + 1):
            put(u, wy, 0, 0)
            put(u, wy, 1, 0)
            # Central vertical mullion & subtle horizontal bar
            mid_u = (u0 + u1) // 2
            mid_y = (y0 + y1) // 2
            if u in (mid_u, mid_u + 1):
                put(u, wy, -1, WHITE_MID if u == mid_u else WHITE_SHADE)
                put(u, wy, 0, WHITE_MAIN if u == mid_u else WHITE_MID)
            elif wy == mid_y and glass_w >= 24:
                put(u, wy, -1, WHITE_MID)
            else:
                put(u, wy, -1, glass_pane_color(u - u0, wy - y0, glass_w, gh))
            put(u, wy, -2, INT_DARK)

    # White window casing (border around glass) + proud sill at bottom
    for u in range(u0 - 2, u1 + 3):
        for d in (0, 1):
            put(u, y1 + 1, d, WHITE_HI if d == 1 else WHITE_MAIN)
            put(u, y0 - 1, d, WHITE_MID if d == 1 else WHITE_SHADE)
        put(u, y0 - 2, 1, WHITE_SHADE)
        put(u, y0 - 1, 2, WHITE_HI)
    for wy in range(y0 - 1, y1 + 2):
        for u in (u0 - 1, u1 + 1):
            put(u, wy, 0, WHITE_MAIN)
            put(u, wy, 1, WHITE_HI)

    # White louvered shutters flanking left and right of the window
    if shutter_w > 0:
        for side_u0, side_u1 in ((u0 - 1 - shutter_w, u0 - 2), (u1 + 2, u1 + 1 + shutter_w)):
            for wy in range(y0, y1 + 1):
                for u in range(side_u0, side_u1 + 1):
                    border = (u in (side_u0, side_u1) or wy in (y0, y1))
                    if border:
                        col = WHITE_HI if (wy == y1 or u == side_u0) else WHITE_MID
                        put(u, wy, 1, col)
                        put(u, wy, 2, WHITE_MAIN if wy > y0 else WHITE_SHADE)
                    else:
                        louver = (wy - y0) % 3
                        put(u, wy, 1, WHITE_SHADE if louver == 0 else WHITE_MAIN)
                        if louver != 0:
                            put(u, wy, 2, WHITE_HI if louver == 2 else WHITE_MID)


def roof_tile_color(s_along, s_slope, east_side):
    """Sculpted red terracotta roof tile pattern matching Kame House art."""
    # Courses along the slope (every 6 px) and staggered vertical ribs (every 6 px)
    course = int(math.floor(s_slope / 6.0))
    c_mod = s_slope % 6.0
    rib = (s_along + (course % 2) * 3) % 6
    n = h3(int(s_along), int(s_slope), 1 if east_side else 0, 29)
    if c_mod < 0.9:
        return ROOF_MORTAR
    if rib == 0:
        return ROOF_MORTAR if east_side else ROOF_SHADE
    if east_side:
        if rib == 1 and c_mod > 2.2:
            return ROOF_MAIN
        return ROOF_SHADE if n < 0.65 else ROOF_MORTAR
    # Lit west slope: brighter coral-red terracotta tiles with crisp highlights
    if rib in (2, 3) and c_mod > 2.5:
        return ROOF_HI if n > 0.35 else ROOF_BRIGHT
    if rib == 4:
        return ROOF_BRIGHT
    return ROOF_MAIN


def draw_kame_house_letters(g, wz_face):
    """Paint tilted red 'KAME' / 'HOUSE' lettering onto the pink front gable."""
    # Tilted ~14 deg upward to the right, matching the iconic GBA front gable art.
    ang = math.radians(13.5)
    ca, sa = math.cos(ang), math.sin(ang)

    def stamp_word(word, cx, cy, scale_x=1.55, scale_y=1.65, spacing=6.4):
        total_w = len(word) * spacing - (spacing - 5.0)
        # Iterate over a generous bounding box around (cx, cy) and inverse-map into glyph coords
        for wy in range(int(cy - 18), int(cy + 20)):
            for wx in range(int(cx - 38), int(cx + 42)):
                # Only paint on existing pink front gable siding
                if g.get_w(wx, wy, wz_face) not in (PINK_HI, PINK_MAIN, PINK_MID, PINK_GROOVE, PINK_SHADE):
                    continue
                dx = wx - cx
                dy = wy - cy
                # Rotate back by -ang into word local space
                lx = (dx * ca + dy * sa) / scale_x + total_w * 0.5
                ly = (-dx * sa + dy * ca) / scale_y + 3.5  # 0..7 top-to-bottom flipped
                row_f = 6.5 - ly
                if row_f < -0.35 or row_f > 6.85:
                    continue
                idx = int(math.floor(lx / spacing))
                if idx < 0 or idx >= len(word):
                    continue
                gx = lx - idx * spacing
                if gx < -0.25 or gx > 4.85:
                    continue
                glyph = FONT_5X7[word[idx]]
                # Check nearest pixel in 5x7 glyph (slight thickness for readability)
                ri = clamp(int(round(row_f)), 0, 6)
                ci = clamp(int(round(gx)), 0, 4)
                if glyph[ri][ci] == "1":
                    # Subtle shadow/highlight variation on clapboard grooves
                    is_groove = (wy % 4 == 0)
                    col = LET_DARK if is_groove else (LET_BRIGHT if wy % 4 == 3 else LET_MAIN)
                    g.set_w(wx, wy, wz_face, col)

    stamp_word("KAME", cx=319.5, cy=88.5, scale_x=1.55, scale_y=1.65, spacing=6.5)
    stamp_word("HOUSE", cx=325.0, cy=72.5, scale_x=1.55, scale_y=1.65, spacing=6.4)


def build_kame_house():
    g = Grid(SX, SY, SZ)

    # Core body dimensions (world px)
    X0, X1 = 248, 395          # 148 px wide; center = 321.5
    Z0, Z1 = 1520, 1604        # 85 px deep (north-south)
    CX = 321.5
    HALF_W = (X1 - X0) * 0.5   # 73.5
    WALL_H = 46                # eaves height on west/east walls
    RIDGE_H = 112              # gable peak height at WX=CX
    SLOPE = (RIDGE_H - WALL_H) / HALF_W  # ~0.898

    def gable_y(wx):
        return int(round(RIDGE_H - abs(wx - CX) * SLOPE))

    # --- 1. Main house shell: foundation plinth + pink clapboard walls + gables ---
    WALL_T = 3
    for wz in range(Z0, Z1 + 1):
        for wx in range(X0, X1 + 1):
            top_y = gable_y(wx)
            on_s = (wz >= Z1 - WALL_T + 1)
            on_n = (wz <= Z0 + WALL_T - 1)
            on_w = (wx <= X0 + WALL_T - 1)
            on_e = (wx >= X1 - WALL_T + 1)
            if not (on_s or on_n or on_w or on_e):
                continue
            for wy in range(0, top_y + 1):
                # Carve south doorway opening for animated green door sprite c2deeab2f99fe74e
                # (WX 352..375, WY 2..29, sprite stands at WZ=1600)
                if on_s and 352 <= wx <= 375 and 2 <= wy <= 29:
                    continue
                # White wooden corner trim boards at all 4 vertical corners
                corner = ((wx <= X0 + 2 or wx >= X1 - 2) and (wz <= Z0 + 2 or wz >= Z1 - 2))
                if corner and wy <= WALL_H + 1:
                    col = WHITE_HI if (on_s or on_w) else WHITE_MID
                elif wy <= 2:
                    # Subtle white/grey skirt foundation
                    col = WHITE_MID if wy == 2 else WHITE_SHADE
                else:
                    # Slight under-eave shadow on side walls and right under roof line
                    shaded = (wy >= top_y - 3) or (on_e and not on_s)
                    col = clapboard_pink(wx, wy, wz, shaded=shaded)
                g.set_w(wx, wy, wz, col)

    # --- 2. Recessed doorway interior & white doorframe (WX 350..377, WZ 1592..1604) ---
    # Back interior box behind the animated door sprite at WZ=1600
    for wy in range(0, 32):
        for wz in range(1591, 1602):
            for wx in range(349, 379):
                if wz == 1591:
                    g.set_w(wx, wy, wz, INT_DARK)
                elif wx in (349, 350, 377, 378) or wy >= 30:
                    g.set_w(wx, wy, wz, INT_WALL)
                elif wy <= 2:
                    g.set_w(wx, wy, wz, INT_FLOOR if (wx + wz) % 2 == 0 else INT_FLOOR_DARK)
    # Crisp white exterior doorframe moulding around the recessed doorway on south wall
    for wy in range(2, 32):
        for wx in (350, 351, 376, 377):
            g.set_w(wx, wy, Z1, WHITE_HI)
            g.set_w(wx, wy, Z1 + 1, WHITE_MAIN)
    for wx in range(350, 378):
        for wy in (30, 31):
            g.set_w(wx, wy, Z1, WHITE_HI)
            g.set_w(wx, wy, Z1 + 1, WHITE_MAIN)

    # --- 3. Windows with white louvered shutters on all 4 facades ---
    # Front south window (exact match to 2D frame: glass WX 276..307, WY 21..44, shutters 260..274 & 309..323)
    draw_shuttered_window(g, "z", center_u=292, y0=21, y1=43, glass_w=32, shutter_w=14,
                          wall_coord=Z1, out_dir=1)
    # West side wall: two shuttered windows
    draw_shuttered_window(g, "x", center_u=1544, y0=20, y1=40, glass_w=20, shutter_w=7,
                          wall_coord=X0, out_dir=-1)
    draw_shuttered_window(g, "x", center_u=1580, y0=20, y1=40, glass_w=20, shutter_w=7,
                          wall_coord=X0, out_dir=-1)
    # East side wall: two shuttered windows
    draw_shuttered_window(g, "x", center_u=1544, y0=20, y1=40, glass_w=20, shutter_w=7,
                          wall_coord=X1, out_dir=1)
    draw_shuttered_window(g, "x", center_u=1580, y0=20, y1=40, glass_w=20, shutter_w=7,
                          wall_coord=X1, out_dir=1)
    # North back wall: two ground-floor shuttered windows + small gable attic window
    draw_shuttered_window(g, "z", center_u=288, y0=20, y1=40, glass_w=24, shutter_w=9,
                          wall_coord=Z0, out_dir=-1)
    draw_shuttered_window(g, "z", center_u=356, y0=20, y1=40, glass_w=24, shutter_w=9,
                          wall_coord=Z0, out_dir=-1)
    draw_shuttered_window(g, "z", center_u=322, y0=64, y1=82, glass_w=18, shutter_w=6,
                          wall_coord=Z0, out_dir=-1)

    # --- 4. Iconic tilted crimson "KAME HOUSE" lettering on front pink gable ---
    draw_kame_house_letters(g, Z1)

    # --- 5. Main sculpted red terracotta pitched roof (WX 241..402, WZ 1514..1610) ---
    ROOF_X0, ROOF_X1 = X0 - 7, X1 + 7      # 241..402 (overhangs 7 px west/east)
    ROOF_Z0, ROOF_Z1 = Z0 - 6, Z1 + 6      # 1514..1610 (overhangs 6 px north/south)
    for wz in range(ROOF_Z0, ROOF_Z1 + 1):
        for wx in range(ROOF_X0, ROOF_X1 + 1):
            dx = wx - CX
            adx = abs(dx)
            east_side = dx > 0
            # Roof surface height at wx (follows gable slope out to eaves)
            surf_y = int(round(RIDGE_H + 2 - adx * SLOPE))
            # Slope distance from ridge (for staggered terracotta tile courses)
            s_slope = adx * math.sqrt(1.0 + SLOPE * SLOPE)
            is_gable_verge = (wz <= ROOF_Z0 + 1 or wz >= ROOF_Z1 - 1)
            is_eave_edge = (wx <= ROOF_X0 + 1 or wx >= ROOF_X1 - 1)

            # White fascia soffit trim under roof edges
            for dy in range(-4, 0):
                wy = surf_y + dy
                if wy < 36:
                    continue
                if is_gable_verge and dy in (-3, -2):
                    g.set_w(wx, wy, wz, WHITE_HI if wz >= ROOF_Z1 - 1 else WHITE_MID)
                elif is_eave_edge and dy in (-3, -2):
                    g.set_w(wx, wy, wz, WHITE_MAIN if not east_side else WHITE_SHADE)
                elif dy == -1:
                    # Solid roof deck backing so no gaps appear from underneath
                    g.set_w(wx, wy, wz, ROOF_MORTAR)

            # Sculpted red terracotta tiles (2-3 voxels thick, rippled along courses)
            c_mod = s_slope % 6.0
            rib = (wz + (int(s_slope // 6.0) % 2) * 3) % 6
            tile_bump = 1 if (c_mod >= 1.5 and rib in (2, 3)) else 0
            for dy in range(0, 2 + tile_bump):
                wy = surf_y + dy
                if adx <= 2.5:
                    # Rounded ridge cap tiles along the roof spine
                    col = ROOF_HI if dy == 2 else (ROOF_BRIGHT if not east_side else ROOF_MAIN)
                    if wz % 4 == 0:
                        col = ROOF_SHADE
                elif is_gable_verge:
                    col = ROOF_BRIGHT if not east_side else ROOF_SHADE
                else:
                    col = roof_tile_color(wz, s_slope, east_side)
                g.set_w(wx, wy, wz, col)

    # --- 6. Rooftop brick chimney on the back-east slope (WX 348..360, WZ 1532..1544) ---
    chim_top = RIDGE_H - 1
    for wz in range(1532, 1545):
        for wx in range(348, 361):
            base_y = int(round(RIDGE_H - abs(wx - CX) * SLOPE)) - 2
            on_rim = (wx in (348, 360) or wz in (1532, 1544))
            for wy in range(base_y, chim_top + 1):
                if wy >= chim_top - 1:
                    if not on_rim and 351 <= wx <= 357 and 1535 <= wz <= 1541:
                        g.set_w(wx, wy, wz, INT_DARK)
                    else:
                        g.set_w(wx, wy, wz, WHITE_MID if wy == chim_top else CHIMNEY_CAP)
                elif on_rim:
                    brick_row = (wy // 3)
                    seam = (wy % 3 == 0) or (((wx + wz) + (brick_row % 2) * 3) % 6 == 0)
                    col = BRICK_SHADE if seam else (BRICK_HI if (wx == 348 or wz == 1544) else BRICK_MAIN)
                    g.set_w(wx, wy, wz, col)
    # Wider crown lip
    for wz in range(1531, 1546):
        for wx in range(347, 362):
            if wx in (347, 361) or wz in (1531, 1545):
                g.set_w(wx, chim_top, wz, WHITE_MAIN)
                g.set_w(wx, chim_top - 1, wz, WHITE_SHADE)

    # --- 7. Front Porch: white landing & 3 low walkable steps (WX 340..387, WZ 1600..1631) ---
    # Keep steps low (WY 0..4) so the player walks smoothly up to the doorway without sinking.
    PORCH_X0, PORCH_X1 = 340, 387
    for wz in range(1601, 1632):
        if wz <= 1618:
            step_h = 4
        elif wz <= 1622:
            step_h = 3
        elif wz <= 1626:
            step_h = 2
        else:
            step_h = 1
        for wx in range(PORCH_X0, PORCH_X1 + 1):
            is_curb = (wx <= PORCH_X0 + 2 or wx >= PORCH_X1 - 2)
            h = (step_h + 1) if (is_curb and wz <= 1626) else step_h
            for wy in range(0, h + 1):
                if wy == h:
                    # Crisp tread top with subtle riser nose line
                    nose = wz in (1618, 1622, 1626, 1631)
                    col = WHITE_HI if not nose else WHITE_MID
                elif wy == 0:
                    col = WHITE_DARK
                else:
                    col = WHITE_MAIN if (wz in (1618, 1622, 1626, 1631) or wx == PORCH_X0) else WHITE_SHADE
                g.set_w(wx, wy, wz, col)

    # --- 8. Two turned white wooden porch columns (replaces flat 2D sprite 871e8a7d560b9308) ---
    # Standing at WX=343 & 384, WZ=1615, rising from porch deck (WY=4) to awning beam (WY=36)
    for col_cx in (343, 384):
        col_cz = 1615
        for wy in range(4, 37):
            if wy <= 7 or wy >= 34:
                # Square moulded plinth base & capital (7x7)
                rad = 3 if (wy in (4, 5, 35, 36)) else 2
                for dz in range(-rad, rad + 1):
                    for dx in range(-rad, rad + 1):
                        edge = (abs(dx) == rad or abs(dz) == rad)
                        c = WHITE_HI if (dz > 0 or dx < 0) else (WHITE_MID if edge else WHITE_MAIN)
                        if wy in (7, 34):
                            c = WHITE_SHADE if edge else WHITE_MID
                        g.set_w(col_cx + dx, wy, col_cz + dz, c)
            else:
                # Round fluted shaft (radius ~2.1)
                for dz in range(-2, 3):
                    for dx in range(-2, 3):
                        if dx * dx + dz * dz <= 5:
                            if dx < 0 or dz > 0:
                                c = WHITE_HI if (dx + dz) % 2 == 0 else WHITE_MAIN
                            else:
                                c = WHITE_MID if dx == 0 else WHITE_SHADE
                            g.set_w(col_cx + dx, wy, col_cz + dz, c)

    # --- 9. Porch awning architrave & red brick-shingled shed roof (WX 338..389, WZ 1604..1619) ---
    AWN_X0, AWN_X1 = 338, 389
    AWN_Z0, AWN_Z1 = 1604, 1619
    # White architrave beam tying the columns to the front wall (WY 35..38)
    for wz in range(AWN_Z0, AWN_Z1 - 1):
        for wx in range(AWN_X0 + 1, AWN_X1):
            on_front = (wz >= AWN_Z1 - 3)
            on_side = (wx <= AWN_X0 + 3 or wx >= AWN_X1 - 3)
            if not (on_front or on_side):
                continue
            for wy in range(35, 39):
                c = WHITE_HI if wy == 38 else (WHITE_MAIN if wy == 37 else (WHITE_MID if wy == 36 else WHITE_SHADE))
                g.set_w(wx, wy, wz, c)

    # Sloped bright-red brick-shingled porch roof (WY 38 at south front -> WY 56 at house wall)
    for wz in range(AWN_Z0, AWN_Z1 + 1):
        frac = (wz - AWN_Z0) / float(AWN_Z1 - AWN_Z0)  # 0 at wall, 1 at south front
        top_y = int(round(56.0 - frac * 17.5))
        course = int(frac * 5.0)
        for wx in range(AWN_X0, AWN_X1 + 1):
            is_edge = (wx in (AWN_X0, AWN_X1) or wz == AWN_Z1)
            # Solid underside backing + red shingles on top
            for wy in range(top_y - 2, top_y + 2):
                if wy < 38:
                    continue
                if wy == top_y - 2:
                    g.set_w(wx, wy, wz, WHITE_MID if is_edge else ROOF_MORTAR)
                else:
                    # Staggered brick-shingle courses matching the GBA porch roof tiles
                    seam_z = (wz - AWN_Z0) % 4 == 0
                    seam_x = ((wx - AWN_X0) + (course % 2) * 4) % 8 == 0
                    if seam_z or seam_x:
                        c = ROOF_MORTAR
                    elif wy == top_y + 1:
                        c = ROOF_HI if ((wx + wz) % 3 != 0) else ROOF_BRIGHT
                    else:
                        c = ROOF_BRIGHT if frac < 0.7 else ROOF_MAIN
                    g.set_w(wx, wy, wz, c)

    seat = entrances.indexed(g.data, SX, SY, PALETTE)
    entrances.ajar(seat, 352 - WX0, WZ_MAX - 1594, 24, 30, 14, entrances.BOARDS, leaf=entrances.LIME)
    return hollow_interior(SX, SY, SZ, g.data)


def main():
    data = build_kame_house()
    n = write_vox(OUT, SX, SY, SZ, data, PALETTE + entrances.COLORS)
    origin_x = (WX0 + SX * 0.5) - ANCHOR_WX
    origin_z = (WZ_MAX + 1 - SY * 0.5) - ANCHOR_WZ
    print(f"wrote {OUT}: {SX}x{SY}x{SZ}, {n:,} voxels ({os.path.getsize(OUT):,} bytes)")
    print(f"  prop origin={origin_x:g},0,{origin_z:g}")


if __name__ == "__main__":
    main()
