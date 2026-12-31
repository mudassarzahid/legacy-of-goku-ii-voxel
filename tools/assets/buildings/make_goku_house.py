#!/usr/bin/env python3
"""Generate Goku's house on Mount Paozu (assets/models/buildings/goku_house.vox).

Coordinates (1 voxel = 1 GBA px): vx = WX - 154, vy = 759 - WZ (y=0 south), vz = WY.

Run from the repository root:
  python3 tools/assets/buildings/make_goku_house.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import write_vox  # noqa: E402

SX, SY, SZ = 190, 144, 120
WX0 = 154
WZ_MAX = 759  # vy = WZ_MAX - WZ


# ---- Palette (1..255; index 0 is empty) ------------------------------------
PALETTE_LIST = [
    # 1..6: White Capsule dome (smooth warm-to-cool off-white tones)
    (255, 255, 255),  # 1: dome_hi
    (248, 245, 242),  # 2: dome_main
    (238, 238, 242),  # 3: dome_mid
    (222, 224, 230),  # 4: dome_shade
    (196, 200, 210),  # 5: dome_dark
    (162, 168, 178),  # 6: dome_seam

    # 7..11: Curved blue glass window (sleek glossy sky-to-deep blue)
    (224, 246, 255),  # 7: glass_glint
    (156, 214, 255),  # 8: glass_light
    (92, 174, 248),   # 9: glass_mid
    (46, 124, 218),   # 10: glass_deep
    (26, 76, 162),    # 11: glass_dark

    # 12..14: Red Son emblem & small round window
    (242, 28, 24),    # 12: red_bright
    (186, 18, 18),    # 13: red_dark
    (248, 148, 142),  # 14: red_soft

    # 15..19: Main roof terracotta brick-tiles
    (218, 136, 78),   # 15: roof_hi
    (198, 114, 56),   # 16: roof_main
    (176, 96, 48),    # 17: roof_mid
    (142, 74, 38),    # 18: roof_shade
    (94, 48, 24),     # 19: roof_mortar

    # 20..24: Cross-gable golden-tan shingles
    (230, 166, 80),   # 20: wing_roof_hi
    (206, 134, 68),   # 21: wing_roof_main
    (184, 108, 48),   # 22: wing_roof_mid
    (146, 84, 40),    # 23: wing_roof_shade
    (100, 56, 28),    # 24: wing_roof_seam

    # 25..28: Timber beams, planks, shutters
    (210, 142, 84),   # 25: wood_hi
    (182, 106, 48),   # 26: wood_main
    (138, 76, 36),    # 27: wood_dark
    (90, 48, 22),     # 28: wood_deep

    # 29..32: Cream plastered brick walls
    (254, 242, 220),  # 29: wall_hi
    (242, 224, 200),  # 30: wall_main
    (224, 202, 178),  # 31: wall_shade
    (202, 176, 152),  # 32: wall_mortar

    # 33..37: Stone steps, foundation, stove chimney
    (232, 232, 234),  # 33: stone_hi
    (202, 202, 206),  # 34: stone_main
    (164, 166, 172),  # 35: stone_shade
    (124, 128, 136),  # 36: stone_dark
    (40, 40, 46),     # 37: hollow_dark

    # 38..41: Recessed doorway interior & back/side windows
    (30, 22, 18),     # 38: interior_dark
    (176, 104, 48),   # 39: interior_floor
    (74, 108, 140),   # 40: win_pane_dark
    (128, 168, 204),  # 41: win_pane_light

    # 42..44: Warm window glow & accents
    (98, 128, 32),    # 42: moss_dark
    (128, 162, 36),   # 43: moss_mid
    (220, 188, 124),  # 44: win_warm_glow
]

DOME_HI, DOME_MAIN, DOME_MID, DOME_SHADE, DOME_DARK, DOME_SEAM = 1, 2, 3, 4, 5, 6
GLASS_GLINT, GLASS_LIGHT, GLASS_MID, GLASS_DEEP, GLASS_DARK = 7, 8, 9, 10, 11
RED_BRIGHT, RED_DARK, RED_SOFT = 12, 13, 14
ROOF_HI, ROOF_MAIN, ROOF_MID, ROOF_SHADE, ROOF_MORTAR = 15, 16, 17, 18, 19
WROOF_HI, WROOF_MAIN, WROOF_MID, WROOF_SHADE, WROOF_SEAM = 20, 21, 22, 23, 24
WOOD_HI, WOOD_MAIN, WOOD_DARK, WOOD_DEEP = 25, 26, 27, 28
WALL_HI, WALL_MAIN, WALL_SHADE, WALL_MORTAR = 29, 30, 31, 32
STONE_HI, STONE_MAIN, STONE_SHADE, STONE_DARK, HOLLOW_DARK = 33, 34, 35, 36, 37
INT_DARK, INT_FLOOR, WIN_DARK, WIN_LIGHT = 38, 39, 40, 41
MOSS_DARK, MOSS_MID, WIN_WARM = 42, 43, 44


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


def h2(a, b):
    """Deterministic small hash in [0, 1)."""
    n = (a * 374761393 + b * 668265263) ^ 0x5BF03635
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65536.0


def cream_brick(wx, wy, wz, axis="z"):
    """Warm running-bond cream plaster brick pattern matching Goku's house."""
    u = wx if axis == "z" else wz
    row = wy // 4
    in_row = wy % 4
    brick_x = (u + (row % 2) * 4) % 8
    if in_row == 0:
        return WALL_MORTAR if (u % 4 != 0) else WALL_SHADE
    if brick_x == 0:
        return WALL_SHADE
    r = h2(u // 8 + row * 17, row)
    if in_row == 3:
        return WALL_HI if r > 0.2 else WALL_MAIN
    return WALL_MAIN if r > 0.35 else WALL_HI


def plank_wood(u, wy):
    """Vertical brown wood planks matching Goku's house gables."""
    slot = u % 5
    if slot == 0:
        return WOOD_DEEP
    if slot == 1:
        return WOOD_DARK if (wy % 7 == 0) else WOOD_MAIN
    if slot == 2:
        return WOOD_HI if h2(u // 5, wy // 6) > 0.45 else WOOD_MAIN
    if slot == 3:
        return WOOD_MAIN
    return WOOD_DARK


def stone_foundation(wx, wy, wz):
    """Warm grey stone plinth along the bottom of the walls."""
    u = wx + wz
    row = wy // 3
    if wy == 0:
        return STONE_DARK if (u % 4 == 0) else STONE_SHADE
    if wy % 3 == 0:
        return STONE_DARK
    bx = (u + (row % 2) * 4) % 8
    if bx == 0:
        return STONE_DARK
    return STONE_MAIN if h2(u // 8, row) > 0.35 else STONE_HI


def main_roof_tile(wx, wy, wz, slope_sign):
    """Terracotta brick-shingle tiles on the main E-W roof (45 deg pitch)."""
    course = wy // 6
    in_c = wy % 6
    bx = (wx + (course % 2) * 5) % 10
    if in_c == 0:
        return ROOF_MORTAR
    if bx == 0:
        return ROOF_MORTAR
    if in_c == 5:
        return ROOF_HI if h2(wx // 10, course) > 0.35 else ROOF_MAIN
    r = h2(wx // 10 + course * 31, course + slope_sign * 7)
    if in_c == 1:
        return ROOF_SHADE if r < 0.6 else ROOF_MID
    if r < 0.25:
        return ROOF_SHADE
    if r < 0.65:
        return ROOF_MID
    return ROOF_MAIN


def wing_roof_tile(wx, wy, wz):
    """Golden-tan shingles on the N-S cross-gable wing roof."""
    course = wy // 5
    in_c = wy % 5
    bz = (wz + (course % 2) * 4) % 8
    if in_c == 0:
        return WROOF_SEAM
    if bz == 0:
        return WROOF_SEAM
    r = h2(wz // 8 + course * 23, course)
    if in_c == 4:
        return WROOF_HI if r > 0.3 else WROOF_MAIN
    if in_c == 1:
        return WROOF_SHADE
    return WROOF_MAIN if r > 0.45 else WROOF_MID


def draw_window_z(g, cx, y0, y1, wz, outward_dz, w_half=8, shutters=True):
    """Carve a cozy recessed wooden-framed window with shutters on a Z wall."""
    x0, x1 = cx - w_half, cx + w_half
    for d in (0, 1, 2):
        for wx in range(x0 - 2, x1 + 3):
            for wy in range(y0 - 2, y0):
                g.set_w(wx, wy, wz + outward_dz * d, WOOD_DARK if wy == y0 - 2 else WOOD_HI)
    for d in (0, 1):
        for wx in range(x0 - 2, x1 + 3):
            for wy in range(y1 + 1, y1 + 3):
                g.set_w(wx, wy, wz + outward_dz * d, WOOD_DEEP if wy == y1 + 1 else WOOD_DARK)
    for wy in range(y0, y1 + 1):
        for wx in range(x0, x1 + 1):
            is_frame = (wx in (x0, x0 + 1, x1 - 1, x1) or wy in (y0, y1))
            is_mullion = (wx == cx or wy == (y0 + y1) // 2)
            if is_frame:
                g.set_w(wx, wy, wz, WOOD_DARK)
                g.set_w(wx, wy, wz - outward_dz, WOOD_DEEP)
            else:
                g.set_w(wx, wy, wz, 0)
                if is_mullion:
                    g.set_w(wx, wy, wz - outward_dz, WOOD_MAIN)
                else:
                    diag = (wx - x0) + (wy - y0)
                    if diag % 7 in (1, 2):
                        pane = WIN_LIGHT
                    elif wy < y0 + (y1 - y0) // 2 and (wx + wy) % 3 == 0:
                        pane = WIN_WARM
                    else:
                        pane = WIN_DARK
                    g.set_w(wx, wy, wz - outward_dz, pane)
                    g.set_w(wx, wy, wz - 2 * outward_dz, INT_DARK)
    if shutters:
        sh_w = 5
        for side in (-1, 1):
            sx0 = x0 - 1 - sh_w if side < 0 else x1 + 2
            sx1 = sx0 + sh_w - 1
            for wy in range(y0, y1 + 1):
                for wx in range(sx0, sx1 + 1):
                    border = (wx in (sx0, sx1) or wy in (y0, y1))
                    slat = (wy % 3 == 0)
                    col = WOOD_DEEP if border else (WOOD_DARK if slat else WOOD_MAIN)
                    g.set_w(wx, wy, wz + outward_dz, col)


def draw_window_x(g, cz, y0, y1, wx, outward_dx, w_half=7, shutters=True):
    """Carve a recessed wooden-framed window with shutters on an X wall (east/west)."""
    z0, z1 = cz - w_half, cz + w_half
    for d in (0, 1, 2):
        for wz in range(z0 - 2, z1 + 3):
            for wy in range(y0 - 2, y0):
                g.set_w(wx + outward_dx * d, wy, wz, WOOD_DARK if wy == y0 - 2 else WOOD_HI)
    for d in (0, 1):
        for wz in range(z0 - 2, z1 + 3):
            for wy in range(y1 + 1, y1 + 3):
                g.set_w(wx + outward_dx * d, wy, wz, WOOD_DEEP if wy == y1 + 1 else WOOD_DARK)
    for wy in range(y0, y1 + 1):
        for wz in range(z0, z1 + 1):
            is_frame = (wz in (z0, z0 + 1, z1 - 1, z1) or wy in (y0, y1))
            is_mullion = (wz == cz or wy == (y0 + y1) // 2)
            if is_frame:
                g.set_w(wx, wy, wz, WOOD_DARK)
                g.set_w(wx - outward_dx, wy, wz, WOOD_DEEP)
            else:
                g.set_w(wx, wy, wz, 0)
                if is_mullion:
                    g.set_w(wx - outward_dx, wy, wz, WOOD_MAIN)
                else:
                    diag = (wz - z0) + (wy - y0)
                    pane = WIN_LIGHT if diag % 7 in (1, 2) else WIN_DARK
                    g.set_w(wx - outward_dx, wy, wz, pane)
                    g.set_w(wx - 2 * outward_dx, wy, wz, INT_DARK)
    if shutters:
        sh_w = 5
        for side in (-1, 1):
            sz0 = z0 - 1 - sh_w if side < 0 else z1 + 2
            sz1 = sz0 + sh_w - 1
            for wy in range(y0, y1 + 1):
                for wz in range(sz0, sz1 + 1):
                    border = (wz in (sz0, sz1) or wy in (y0, y1))
                    col = WOOD_DEEP if border else (WOOD_DARK if wy % 3 == 0 else WOOD_MAIN)
                    g.set_w(wx + outward_dx, wy, wz, col)


def draw_twin_chimney(g, x0, x1, z0, z1, base_fn, top_y, pipe_h=8):
    """Build one of the three iconic white boxy twin-pipe rooftop vents/chimneys."""
    cx = (x0 + x1) // 2
    cz = (z0 + z1) // 2
    for wz in range(z0, z1 + 1):
        for wx in range(x0, x1 + 1):
            y_start = base_fn(wx, wz)
            on_edge = (wx in (x0, x1) or wz in (z0, z1))
            for wy in range(y_start, top_y + 1):
                # Hollow interior except top 2 rows
                if not on_edge and wy < top_y - 1 and wy > y_start + 1:
                    continue
                if wy == top_y:
                    col = DOME_HI if not on_edge else DOME_MID
                elif wy == top_y - 1:
                    col = DOME_HI
                elif wy == top_y - 2:
                    col = DOME_SHADE if on_edge else DOME_MAIN
                elif (top_y - wy) in (10, 20) and on_edge:
                    # Subtle horizontal Capsule panel seams
                    col = DOME_DARK
                elif on_edge:
                    if wx == x0 or wz == z0:
                        col = DOME_HI if h2(wx, wy) > 0.35 else DOME_MAIN
                    elif wx == x1:
                        col = DOME_SHADE if (wz != cz) else DOME_DARK
                    else:
                        col = DOME_MID
                    if (wx == cx and wz in (z0, z1)) or (wz == cz and wx in (x0, x1)):
                        if wy < top_y - 2:
                            col = DOME_SHADE
                else:
                    col = DOME_MAIN
                g.set_w(wx, wy, wz, col)
    # Slight overhanging collar 1 px around top-1
    for wz in range(z0 - 1, z1 + 2):
        for wx in range(x0 - 1, x1 + 2):
            if x0 <= wx <= x1 and z0 <= wz <= z1:
                continue
            g.set_w(wx, top_y - 1, wz, DOME_MAIN if wz <= cz else DOME_SHADE)
            g.set_w(wx, top_y - 2, wz, DOME_SHADE)
    # Two cylindrical exhaust pipes on top
    pipe_r = 4.2
    for dx in (-6, 6):
        px = cx + dx
        for wy in range(top_y + 1, top_y + pipe_h + 1):
            for wz in range(cz - 5, cz + 6):
                for wx in range(px - 5, px + 6):
                    r = math.hypot(wx - px, wz - cz)
                    if r <= pipe_r:
                        if wy >= top_y + pipe_h - 1 and r <= pipe_r - 1.5:
                            g.set_w(wx, wy, wz, HOLLOW_DARK)
                        elif wy == top_y + pipe_h:
                            g.set_w(wx, wy, wz, DOME_HI if wx <= px else DOME_MID)
                        else:
                            if wx < px - 1:
                                col = DOME_HI
                            elif wx <= px + 1:
                                col = DOME_MAIN
                            else:
                                col = DOME_SHADE
                            if wy == top_y + pipe_h - 2 and r > pipe_r - 1.2:
                                col = DOME_DARK
                            g.set_w(wx, wy, wz, col)


def build_house():
    g = Grid(SX, SY, SZ)

    # =========================================================================
    # 1. MAIN EAST-WEST HOUSE (North wall WZ=624, South wall WZ=696, WX=166..334)
    # =========================================================================
    MAIN_X0, MAIN_X1 = 166, 334
    MAIN_Z0, MAIN_Z1 = 624, 696
    MAIN_WALL_H = 44
    MAIN_RIDGE_Z = 660
    MAIN_RIDGE_Y = 84  # 45 deg pitch: eave at Z=620/700 has Y=44 -> projects to art_y=576 (row 72)

    def main_roof_y(wz):
        return MAIN_RIDGE_Y - abs(wz - MAIN_RIDGE_Z)

    for wz in range(MAIN_Z0, MAIN_Z1 + 1):
        x_left = MAIN_X0 if wz <= 684 else 168
        roof_top = main_roof_y(wz)
        for wx in range(x_left, MAIN_X1 + 1):
            on_n = (wz <= MAIN_Z0 + 2)
            on_s = (wz >= MAIN_Z1 - 2)
            on_w = (wx <= x_left + 2)
            on_e = (wx >= MAIN_X1 - 2)
            for wy in range(0, min(roof_top, MAIN_RIDGE_Y) + 1):
                is_wall = (wy <= MAIN_WALL_H)
                is_shell = (on_n or on_s or on_w or on_e or wy == 0)
                if not is_shell:
                    continue
                if wy <= 5 and is_wall:
                    col = stone_foundation(wx, wy, wz)
                elif not is_wall:
                    if on_w or on_e:
                        col = plank_wood(wz, wy)
                        if wy == MAIN_WALL_H + 1:
                            col = WOOD_DEEP
                    else:
                        continue
                else:
                    if wy in (42, 43, 44):
                        col = WOOD_DEEP if wy == 42 else WOOD_DARK
                    elif wy == 6:
                        col = WOOD_DARK
                    elif (on_n or on_s) and (wx in (x_left, x_left + 1, x_left + 2, MAIN_X1, MAIN_X1 - 1, MAIN_X1 - 2)
                                             or any(abs(wx - px) <= 1 for px in (208, 250, 292))):
                        col = WOOD_DARK if (wx % 2 == 0) else WOOD_MAIN
                    elif (on_w or on_e) and (wz in (MAIN_Z0, MAIN_Z0 + 1, MAIN_Z0 + 2, MAIN_Z1, MAIN_Z1 - 1, MAIN_Z1 - 2)
                                             or abs(wz - MAIN_RIDGE_Z) <= 1):
                        col = WOOD_DARK if (wz % 2 == 0) else WOOD_MAIN
                    else:
                        axis = "z" if (on_n or on_s) else "x"
                        col = cream_brick(wx, wy, wz, axis)
                g.set_w(wx, wy, wz, col)

    # Decorative wooden knee braces under north eaves
    for px in (168, 208, 250, 292, 332):
        for step in range(1, 5):
            g.set_w(px, 43 - step, MAIN_Z0 - (5 - step), WOOD_DARK)
            g.set_w(px - 1, 43 - step, MAIN_Z0 - (5 - step), WOOD_DEEP)

    # Back (North) wall shuttered windows
    draw_window_z(g, cx=229, y0=16, y1=33, wz=MAIN_Z0, outward_dz=-1, w_half=9, shutters=True)
    draw_window_z(g, cx=271, y0=16, y1=33, wz=MAIN_Z0, outward_dz=-1, w_half=9, shutters=True)
    draw_window_z(g, cx=187, y0=18, y1=32, wz=MAIN_Z0, outward_dz=-1, w_half=7, shutters=True)

    # West gable wall cozy window + round attic vent
    draw_window_x(g, cz=654, y0=17, y1=32, wx=MAIN_X0, outward_dx=-1, w_half=7, shutters=True)
    for wy in range(54, 65):
        for wz in range(MAIN_RIDGE_Z - 5, MAIN_RIDGE_Z + 6):
            r = math.hypot(wz - MAIN_RIDGE_Z, wy - 59)
            if r <= 4.6:
                g.set_w(MAIN_X0, wy, wz, WOOD_DEEP if r > 3.2 else HOLLOW_DARK)
                if r <= 3.2:
                    g.set_w(MAIN_X0 + 1, wy, wz, HOLLOW_DARK)

    # Iconic little round RED framed window on south main wall beside dome (22, 83)
    for wy in range(27, 38):
        for wx in range(174, 185):
            r = math.hypot(wx - 179, wy - 32)
            if r <= 4.5:
                if r > 3.3:
                    g.set_w(wx, wy, MAIN_Z1, WOOD_DEEP)
                    g.set_w(wx, wy, MAIN_Z1 + 1, WOOD_DARK)
                else:
                    is_bar = (wx == 179 or wy == 32)
                    g.set_w(wx, wy, MAIN_Z1, WOOD_DEEP if is_bar else RED_BRIGHT)
                    g.set_w(wx, wy, MAIN_Z1 - 1, RED_DARK)

    # East gable attic vent
    for wy in range(54, 65):
        for wz in range(MAIN_RIDGE_Z - 5, MAIN_RIDGE_Z + 6):
            r = math.hypot(wz - MAIN_RIDGE_Z, wy - 59)
            if r <= 4.6:
                g.set_w(MAIN_X1, wy, wz, WOOD_DEEP if r > 3.2 else HOLLOW_DARK)
                if r <= 3.2:
                    g.set_w(MAIN_X1 - 1, wy, wz, HOLLOW_DARK)

    # =========================================================================
    # 2. MAIN EAST-WEST PITCHED ROOF (WX=159..340, WZ=618..702, 45 deg pitch)
    # =========================================================================
    ROOF_X0, ROOF_X1 = 159, 340
    ROOF_Z0, ROOF_Z1 = 618, 702
    for wz in range(ROOF_Z0, ROOF_Z1 + 1):
        ry = main_roof_y(wz)
        slope_sign = -1 if wz < MAIN_RIDGE_Z else 1
        for wx in range(ROOF_X0, ROOF_X1 + 1):
            for dy in range(0, 3):
                wy = ry - dy
                if wy < 38:
                    continue
                is_west_barge = (wx <= ROOF_X0 + 2)
                is_east_barge = (wx >= ROOF_X1 - 2)
                is_eave_edge = (wz <= ROOF_Z0 + 1 or wz >= ROOF_Z1 - 1)
                if abs(wz - MAIN_RIDGE_Z) <= 2 and dy == 0:
                    col = WOOD_HI if abs(wz - MAIN_RIDGE_Z) <= 1 else WOOD_DARK
                    g.set_w(wx, wy + 1, wz, col)
                    g.set_w(wx, wy, wz, WOOD_MAIN)
                elif is_west_barge or is_east_barge:
                    col = WOOD_HI if dy == 0 else (WOOD_MAIN if dy == 1 else WOOD_DARK)
                    g.set_w(wx, wy, wz, col)
                elif is_eave_edge:
                    col = WOOD_MAIN if dy == 0 else WOOD_DARK
                    g.set_w(wx, wy, wz, col)
                elif dy == 0:
                    col = main_roof_tile(wx, wy, wz, slope_sign)
                    g.set_w(wx, wy, wz, col)
                    if (wy % 6) == 5 and (wx % 10) != 0 and abs(wz - MAIN_RIDGE_Z) > 3:
                        g.set_w(wx, wy + 1, wz, col)
                else:
                    g.set_w(wx, wy, wz, WOOD_DEEP if dy == 2 else ROOF_MORTAR)
        if wz in (ROOF_Z0 + 1, ROOF_Z1 - 1):
            for wx in range(ROOF_X0 + 4, ROOF_X1 - 3, 8):
                g.set_w(wx, ry - 3, wz, WOOD_DARK)
                g.set_w(wx + 1, ry - 3, wz, WOOD_DEEP)

    # =========================================================================
    # 3. RIGHT CROSS-GABLE WOODEN WING (WX=266..334, WZ=696..740, ridge WX=300)
    # =========================================================================
    WING_X0, WING_X1 = 266, 334
    WING_CX = 300
    WING_Z0, WING_Z1 = 696, 740
    WING_WALL_H = 34
    WING_RIDGE_Y = 72

    def wing_roof_y(wx):
        return WING_RIDGE_Y - abs(wx - WING_CX)

    for wz in range(WING_Z0, WING_Z1 + 1):
        for wx in range(WING_X0, WING_X1 + 1):
            top_y = wing_roof_y(wx)
            on_s = (wz >= WING_Z1 - 2)
            on_w = (wx <= WING_X0 + 2)
            on_e = (wx >= WING_X1 - 2)
            if not (on_s or on_w or on_e):
                continue
            for wy in range(0, top_y + 1):
                # Carve south doorway opening for OAM sprite oam6 (WX=288..311, WY=0..31, WZ=740)
                if wz >= WING_Z1 - 8 and 288 <= wx <= 311 and 1 <= wy <= 31:
                    continue
                if wy == 0:
                    g.set_w(wx, wy, wz, INT_FLOOR if (286 <= wx <= 313 and wz >= WING_Z1 - 10) else stone_foundation(wx, wy, wz))
                    continue
                if wy > WING_WALL_H:
                    if on_s:
                        g.set_w(wx, wy, wz, plank_wood(wx, wy))
                    continue
                if wy <= 3 and not (on_s and 286 <= wx <= 313):
                    col = stone_foundation(wx, wy, wz)
                elif wy in (32, 33, 34):
                    col = WOOD_DEEP if wy == 32 else (WOOD_MAIN if wy == 33 else WOOD_DARK)
                elif on_s:
                    if wx in (WING_X0, WING_X0 + 1, WING_X0 + 2, WING_X1, WING_X1 - 1, WING_X1 - 2,
                              285, 286, 287, 312, 313, 314):
                        col = WOOD_DEEP if wx in (WING_X0, WING_X1, 287, 312) else (WOOD_HI if wx in (286, 313) else WOOD_MAIN)
                    else:
                        col = cream_brick(wx, wy, wz, "z")
                else:
                    if wz in (WING_Z1, WING_Z1 - 1, WING_Z1 - 2, 718, 719):
                        col = WOOD_DARK
                    else:
                        col = cream_brick(wx, wy, wz, "x")
                g.set_w(wx, wy, wz, col)

    # Dark recessed interior cavity behind wing doorway
    for wz in range(728, WING_Z1):
        for wx in range(286, 314):
            for wy in range(1, 32):
                if 288 <= wx <= 311 and wz > 729:
                    g.set_w(wx, wy, wz, 0)
            if wz in (728, 729):
                for wy in range(1, 32):
                    g.set_w(wx, wy, wz, INT_DARK)
            g.set_w(wx, 0, wz, INT_FLOOR)
            g.set_w(wx, 1, wz, INT_FLOOR if (wx + wz) % 3 != 0 else WOOD_DARK)
            if wx in (286, 287, 312, 313):
                for wy in range(1, 32):
                    g.set_w(wx, wy, wz, WOOD_DEEP)

    # Round dark attic hole in front wooden gable
    for wy in range(44, 57):
        for wx in range(WING_CX - 6, WING_CX + 7):
            r = math.hypot(wx - WING_CX, wy - 50)
            if r <= 5.2:
                if r > 3.6:
                    g.set_w(wx, wy, WING_Z1, WOOD_DEEP)
                else:
                    g.set_w(wx, wy, WING_Z1, 0)
                    g.set_w(wx, wy, WING_Z1 - 1, HOLLOW_DARK)
                    g.set_w(wx, wy, WING_Z1 - 2, INT_DARK)

    # East side shuttered windows (wing + main east wall)
    draw_window_x(g, cz=716, y0=12, y1=26, wx=WING_X1, outward_dx=+1, w_half=7, shutters=True)
    draw_window_x(g, cz=658, y0=16, y1=32, wx=MAIN_X1, outward_dx=+1, w_half=8, shutters=True)

    # Crisp 3D Stepped Grey Stone Stairs in front of wing door (WX=287..312, WZ=741..756)
    for wz in range(741, 757):
        step_h = 3 if wz <= 745 else (2 if wz <= 751 else 1)
        for wx in range(287, 313):
            for wy in range(0, step_h):
                is_front_edge = (wz in (745, 751, 756))
                is_side = (wx in (287, 312))
                if wy == step_h - 1:
                    if is_front_edge or is_side:
                        col = STONE_MAIN
                    elif (wx - 287) % 8 == 0:
                        col = STONE_MAIN
                    else:
                        col = STONE_HI
                else:
                    col = STONE_SHADE if is_front_edge else STONE_MAIN
                g.set_w(wx, wy, wz, col)

    # Cross-gable Pitched Roof (N-S ridge at WX=300, sloping west & east)
    WROOF_X0, WROOF_X1 = 260, 340
    WROOF_Z_SOUTH = 743  # 3 px front overhang (keeps front gable & door crisp & bright!)
    for wx in range(WROOF_X0, WROOF_X1 + 1):
        wy_wing = wing_roof_y(wx)
        for wz in range(MAIN_RIDGE_Z, WROOF_Z_SOUTH + 1):
            wy_main = main_roof_y(wz)
            if wy_wing < wy_main - 1:
                continue
            for dy in range(0, 3):
                wy = wy_wing - dy
                if wy < 28:
                    continue
                is_south_barge = (wz >= WROOF_Z_SOUTH - 2)
                is_side_eave = (wx <= WROOF_X0 + 1 or wx >= WROOF_X1 - 1)
                if abs(wx - WING_CX) <= 2 and dy == 0:
                    col = WOOD_HI if abs(wx - WING_CX) <= 1 else WOOD_DARK
                    g.set_w(wx, wy + 1, wz, col)
                    g.set_w(wx, wy, wz, WOOD_MAIN)
                elif is_south_barge:
                    col = WOOD_HI if dy == 0 else (WOOD_MAIN if dy == 1 else WOOD_DARK)
                    g.set_w(wx, wy, wz, col)
                elif is_side_eave:
                    col = WOOD_MAIN if dy == 0 else WOOD_DARK
                    g.set_w(wx, wy, wz, col)
                elif dy == 0:
                    col = wing_roof_tile(wx, wy, wz)
                    g.set_w(wx, wy, wz, col)
                    if (wy % 5) == 4 and (wz % 8) != 0 and abs(wx - WING_CX) > 3:
                        g.set_w(wx, wy + 1, wz, col)
                else:
                    g.set_w(wx, wy, wz, WOOD_DEEP if dy == 2 else WROOF_SEAM)
        if wx in (WROOF_X0 + 1, WROOF_X1 - 1):
            for wz in range(MAIN_Z1 + 2, WROOF_Z_SOUTH - 2, 7):
                if wy_wing >= main_roof_y(wz):
                    g.set_w(wx, wy_wing - 3, wz, WOOD_DARK)

    # =========================================================================
    # 4. ICONIC WHITE CAPSULE-CORP DOME (fuller, smooth round hemisphere!)
    # =========================================================================
    DOME_CX = 211.0
    DOME_CZ = 708.0
    DOME_RX = 51.0   # west 160, east 262
    DOME_RZ = 42.0   # south 750, north 666
    DOME_H = 59.0    # fuller round Capsule hemisphere so Son kanji sits cleanly above arch!

    def dome_profile_r(t):
        if t < 0.0 or t > 1.0:
            return 0.0
        u = (t - 0.11) / 0.89
        val = 1.0 - u * u
        return math.sqrt(max(0.0, val))

    # Crisp 21x21 diamond Son ("孫") kanji evaluated in spherical tangent coords (su, sv)
    # so it wraps cleanly across the curved upper dome WITHOUT any distortion or arch clipping!
    def son_kanji_surface(ang_deg, wy):
        # Center on front-upper dome: ang=0 (south), wy=48 (cleanly above arch crown wy=39!)
        # Horizontal tangent arc length in px ~ ang_rad * rx_at_48 (~26 px) -> 1 deg ~ 0.50 px
        # Vertical tangent along meridian: dy_surf ~ (wy - 48) * 1.45
        su = int(round(ang_deg * 0.48))
        sv = int(round((wy - 48.0) * 1.38))
        md = abs(su) + abs(sv)
        if md > 10:
            return 0
        # Crisp red diamond outer frame
        if md in (9, 10):
            return RED_BRIGHT
        if md == 8:
            return DOME_HI
        # Stylized "孫" (Son) kanji strokes inside diamond (md <= 7)
        if (
            # Left radical 子 (su in -6..-1)
            (sv == 4 and -4 <= su <= -1) or
            (su == -2 and -4 <= sv <= 4) or
            (sv == 0 and -5 <= su <= 0) or
            (sv == -4 and -4 <= su <= -2) or
            # Right radical 系 (su in 1..6)
            (sv == 5 and 1 <= su <= 4) or
            (sv == 2 and 1 <= su <= 5) or
            (sv == -1 and 1 <= su <= 5) or
            (su == 3 and -4 <= sv <= 4) or
            (su == 1 and -3 <= sv <= 1) or
            (su == 5 and -3 <= sv <= -1) or
            (sv == -4 and 2 <= su <= 4)
        ):
            return RED_BRIGHT
        return DOME_HI

    def side_emblem_surface(ang_deg, wy):
        # Secondary smaller red diamond emblem on upper-left curve (above blue window)
        su = int(round((ang_deg + 46.0) * 0.50))
        sv = int(round((wy - 45.0) * 1.35))
        md = abs(su) + abs(sv)
        if md > 7:
            return 0
        if md in (6, 7):
            return RED_BRIGHT
        if md == 5:
            return DOME_HI
        if (su == 0 and -3 <= sv <= 3) or (sv == 0 and -3 <= su <= 3) or (abs(su) == 2 and abs(sv) <= 2):
            return RED_BRIGHT
        return DOME_HI

    for wy in range(0, int(DOME_H) + 2):
        t = wy / DOME_H
        pr = dome_profile_r(t)
        if pr <= 0.0:
            continue
        rx_y = DOME_RX * pr
        rz_y = DOME_RZ * pr
        for wz in range(int(DOME_CZ - rz_y) - 1, int(DOME_CZ + rz_y) + 2):
            for wx in range(int(DOME_CX - rx_y) - 1, int(DOME_CX + rx_y) + 2):
                nx = (wx - DOME_CX) / max(rx_y, 0.01)
                nz = (wz - DOME_CZ) / max(rz_y, 0.01)
                r2 = nx * nx + nz * nz
                if r2 > 1.0:
                    continue
                # Hollow shell ~4 px thick
                if r2 < 0.74 and 1 <= wy <= int(DOME_H) - 4:
                    continue

                ang = math.degrees(math.atan2(wx - DOME_CX, wz - DOME_CZ))

                # ---- Sleek Curved Blue Panorama Window (-82..-26 deg, WY=18..35) ----
                in_win = (-82.0 <= ang <= -26.0 and 18 <= wy <= 35)
                in_win_frame = (-84.5 <= ang <= -23.5 and 16 <= wy <= 37) and not in_win
                if in_win:
                    if r2 > 0.90:
                        continue  # 2 px recessed curved glass!
                    u_win = (ang + 82.0) / 56.0
                    v_win = (wy - 18) / 17.0
                    # Smooth continuous diagonal sky-blue specular highlights (no clunky divider!)
                    diag = u_win * 1.15 - v_win * 0.85
                    if abs(diag - 0.12) < 0.09 or abs(diag - 0.56) < 0.06:
                        col = GLASS_GLINT
                    elif v_win > 0.74 or (abs(diag - 0.12) < 0.17):
                        col = GLASS_LIGHT
                    elif v_win > 0.44:
                        col = GLASS_MID
                    elif v_win > 0.18:
                        col = GLASS_DEEP
                    else:
                        col = GLASS_DARK
                    g.set_w(wx, wy, wz, col)
                    continue

                if in_win_frame and r2 > 0.86:
                    g.set_w(wx, wy, wz, DOME_MID if wy < 19 else DOME_HI)
                    continue

                # ---- Subtle stone base plinth (WY=0..2) ----
                if wy <= 2:
                    col = STONE_MAIN if wy == 2 else (STONE_SHADE if wy == 1 else STONE_DARK)
                    g.set_w(wx, wy, wz, col)
                    continue

                # ---- Red Son kanji & side emblem (spherical tangent mapped, 100% unclipped!) ----
                if r2 > 0.85 and wz > DOME_CZ and wy >= 38:
                    k_col = son_kanji_surface(ang, wy)
                    if k_col:
                        g.set_w(wx, wy, wz, k_col)
                        continue
                    s_col = side_emblem_surface(ang, wy)
                    if s_col:
                        g.set_w(wx, wy, wz, s_col)
                        continue

                # ---- Silky-smooth white Capsule dome shading (lit from NW) ----
                ny = (t - 0.11) / 0.89
                sun_dot = (-0.42 * nx + 0.84 * max(0.0, ny) - 0.18 * nz)
                dith = (((wx & 1) * 2 + (wy & 1) + (wz & 1)) - 1.5) * 0.022
                v_lit = sun_dot + dith
                if v_lit > 0.36:
                    col = DOME_HI
                elif v_lit > 0.08:
                    col = DOME_MAIN
                elif v_lit > -0.18:
                    col = DOME_MID
                elif v_lit > -0.40:
                    col = DOME_SHADE
                else:
                    col = DOME_DARK
                g.set_w(wx, wy, wz, col)

    # =========================================================================
    # 5. DOME PROTRUDING WHITE ARCHED VESTIBULE / ENTRANCE PORCH
    # =========================================================================
    # Snug frame right around dome door sprite oam5 (WX=201..222, WZ=752, WY=0..35)!
    PORCH_CX = 211.5
    PORCH_Z0, PORCH_Z1 = 732, 753
    OUTER_HALF_W = 15.8   # WX = 196..227
    INNER_HALF_W = 11.3   # WX = 200..223
    ARCH_SPRING_Y = 23.5  # arch crown at WY=39.3 -> leaves entire Son kanji unclipped above!

    for wz in range(PORCH_Z0, PORCH_Z1 + 1):
        for wy in range(0, 42):
            for wx in range(195, 229):
                dx = abs(wx - PORCH_CX)
                if wy <= ARCH_SPRING_Y:
                    in_outer = (dx <= OUTER_HALF_W)
                    in_inner = (dx <= INNER_HALF_W)
                else:
                    dy = wy - ARCH_SPRING_Y
                    r_arch = math.hypot(dx, dy)
                    in_outer = (r_arch <= OUTER_HALF_W)
                    in_inner = (r_arch <= INNER_HALF_W)

                if not in_outer:
                    continue
                if in_inner:
                    if wy == 0:
                        g.set_w(wx, wy, wz, INT_FLOOR if wz < 751 else STONE_MAIN)
                    elif wy == 1 and wz < 750:
                        g.set_w(wx, wy, wz, INT_FLOOR if (wx + wz) % 3 != 0 else WOOD_DARK)
                    elif wz <= 740:
                        g.set_w(wx, wy, wz, INT_DARK)
                    else:
                        g.set_w(wx, wy, wz, 0)
                    continue

                is_front_rim = (wz == PORCH_Z1)
                if wy <= ARCH_SPRING_Y:
                    is_outer_edge = (dx >= OUTER_HALF_W - 1.2)
                    is_inner_edge = (dx <= INNER_HALF_W + 1.4)
                else:
                    r_a = math.hypot(dx, wy - ARCH_SPRING_Y)
                    is_outer_edge = (r_a >= OUTER_HALF_W - 1.2)
                    is_inner_edge = (r_a <= INNER_HALF_W + 1.4)

                if is_front_rim:
                    if is_inner_edge:
                        col = DOME_SHADE
                    elif is_outer_edge:
                        col = DOME_HI if wx < PORCH_CX else DOME_MID
                    else:
                        col = DOME_HI
                elif wy <= 2:
                    col = STONE_MAIN if wy == 2 else STONE_SHADE
                else:
                    col = DOME_HI if wx < PORCH_CX - 4 else (DOME_MAIN if wx < PORCH_CX + 6 else DOME_MID)
                g.set_w(wx, wy, wz, col)

    # Crisp 1-px front arch molding lip at WZ=754
    for wy in range(0, 41):
        for wx in range(195, 229):
            dx = abs(wx - PORCH_CX)
            if wy <= ARCH_SPRING_Y:
                band = (OUTER_HALF_W - 1.8 <= dx <= OUTER_HALF_W)
            else:
                r_arch = math.hypot(dx, wy - ARCH_SPRING_Y)
                band = (OUTER_HALF_W - 1.8 <= r_arch <= OUTER_HALF_W)
            if band:
                g.set_w(wx, wy, PORCH_Z1 + 1, DOME_HI if wx < PORCH_CX else DOME_MID)

    # Low grey stone doorstep threshold in front of dome door
    for wz in range(752, 757):
        for wx in range(196, 228):
            if wz == 756:
                g.set_w(wx, 0, wz, STONE_MAIN)
            else:
                g.set_w(wx, 0, wz, STONE_HI if wz <= 754 else STONE_MAIN)
                if wz <= 754 and (wx < 200 or wx > 223):
                    g.set_w(wx, 1, wz, STONE_HI)

    # =========================================================================
    # 6. ROUND GREY STOVE CHIMNEY ON TOP OF THE DOME (211, 708, WY=54..68)
    # =========================================================================
    STOVE_CX, STOVE_CZ = 211.0, 708.0
    for wy in range(54, 69):
        if wy <= 56:
            r_out = 10.4 - (wy - 54) * 0.7
        elif wy <= 63:
            r_out = 7.6
        elif wy <= 65:
            r_out = 9.4
        else:
            r_out = 10.2
        r_in = r_out - 2.3 if wy >= 63 else 0.0
        for wz in range(int(STOVE_CZ) - 12, int(STOVE_CZ) + 13):
            for wx in range(int(STOVE_CX) - 12, int(STOVE_CX) + 13):
                r = math.hypot(wx - STOVE_CX, wz - STOVE_CZ)
                if r > r_out:
                    continue
                if r < r_in:
                    g.set_w(wx, wy, wz, HOLLOW_DARK if wy <= 65 else 0)
                    continue
                if wy == 68:
                    col = STONE_HI if wx <= STOVE_CX else STONE_MAIN
                elif wy in (64, 57):
                    col = STONE_DARK
                else:
                    nx = (wx - STOVE_CX) / max(r_out, 1.0)
                    nz = (wz - STOVE_CZ) / max(r_out, 1.0)
                    lit = -0.6 * nx - 0.3 * nz
                    if lit > 0.32:
                        col = STONE_HI
                    elif lit > -0.05:
                        col = STONE_MAIN
                    elif lit > -0.35:
                        col = STONE_SHADE
                    else:
                        col = STONE_DARK
                g.set_w(wx, wy, wz, col)

    # =========================================================================
    # 7. THREE WHITE TWIN-PIPE ROOFTOP CHIMNEYS / VENTS
    # =========================================================================
    draw_twin_chimney(
        g, x0=186, x1=214, z0=637, z1=655,
        base_fn=lambda wx, wz: main_roof_y(wz) - 3,
        top_y=96, pipe_h=8
    )
    draw_twin_chimney(
        g, x0=218, x1=246, z0=666, z1=684,
        base_fn=lambda wx, wz: main_roof_y(wz) - 3,
        top_y=90, pipe_h=8
    )
    draw_twin_chimney(
        g, x0=307, x1=333, z0=689, z1=707,
        base_fn=lambda wx, wz: max(wing_roof_y(wx), main_roof_y(wz)) - 3,
        top_y=82, pipe_h=8
    )

    seat = entrances.indexed(g.data, SX, SY, PALETTE_LIST)
    entrances.ajar(seat, 201 - WX0, WZ_MAX - 744, 22, 35, 12, entrances.BOARDS, arch=11)
    entrances.ajar(seat, 288 - WX0, WZ_MAX - 733, 24, 32, 12, entrances.BOARDS)
    return g


def strip_deep_interior(grid):
    """Remove voxels whose entire 3x3x3 neighborhood is solid (keeps 2-px watertight shells)."""
    sx, sy, sz = grid.sx, grid.sy, grid.sz
    src = bytes(grid.data)
    out = bytearray(src)
    stride_z = sx * sy
    removed = 0
    for vz in range(1, sz - 1):
        z_off = vz * stride_z
        for vy in range(1, sy - 1):
            row = z_off + vy * sx
            for vx in range(1, sx - 1):
                i = row + vx
                if not src[i]:
                    continue
                if (src[i - 1] and src[i + 1] and
                    src[i - sx] and src[i + sx] and
                    src[i - stride_z] and src[i + stride_z]):
                    # Check 2-step shell along cardinal axes so rays never slip through
                    if (vx >= 2 and vx < sx - 2 and vy >= 2 and vy < sy - 2 and vz >= 2 and vz < sz - 2 and
                        src[i - 2] and src[i + 2] and
                        src[i - 2 * sx] and src[i + 2 * sx] and
                        src[i - 2 * stride_z] and src[i + 2 * stride_z]):
                        out[i] = 0
                        removed += 1
    grid.data = out
    return removed


def save(path, grid):
    n = write_vox(path, grid.sx, grid.sy, grid.sz, grid.data, PALETTE_LIST + entrances.COLORS)
    print(f"wrote {path}: {grid.sx}x{grid.sy}x{grid.sz}, {n} voxels, {os.path.getsize(path)} bytes")


if __name__ == "__main__":
    grid = build_house()
    removed = strip_deep_interior(grid)
    print(f"stripped {removed} buried interior voxels")
    save("assets/models/buildings/goku_house.vox", grid)
