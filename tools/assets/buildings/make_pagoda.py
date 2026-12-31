#!/usr/bin/env python3
"""Generate the Mount Paozu pagoda (assets/models/buildings/pagoda.vox).

Run from the repository root:
  python3 tools/assets/buildings/make_pagoda.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h2, write_vox  # noqa: E402

SX, SY, SZ = 136, 124, 102
CX = SX * 0.5
CY = SY * 0.5  # dz = CY - (vy + 0.5) => vy = CY - dz

# Normalized sun direction in local (+dx east, +dy up, +dz south):
# Renderer sun_direction() = normalize(-0.45, 1.0, -0.25) (west-north-up)
_slen = math.sqrt(0.45 * 0.45 + 1.0 + 0.25 * 0.25)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 1.0 / _slen, -0.25 / _slen


# ---- Palette (1..255; index 0 is empty), sampled from 0037 pagoda tiles ----
PALETTE_LIST = [
    # 1..7: Royal purple pagoda ceramic roof tiles (sunlit violet -> deep indigo shadow)
    (168, 92, 255),   # 1: roof_glint (ridge / finial highlight)
    (140, 42, 252),   # 2: roof_hi
    (122, 12, 242),   # 3: roof_bright
    (94, 4, 198),     # 4: roof_main
    (64, 0, 146),     # 5: roof_mid_shade
    (36, 0, 124),     # 6: roof_deep
    (10, 4, 118),     # 7: roof_indigo_dark (east shadow & tile grooves)

    # 8..13: Red brick lower walls & pinkish-white mortar
    (255, 178, 174),  # 8: brick_mortar_hi
    (244, 146, 144),  # 9: brick_mortar
    (252, 92, 90),    # 10: brick_hi
    (226, 52, 54),    # 11: brick_main
    (184, 30, 44),    # 12: brick_shade
    (132, 22, 38),    # 13: brick_dark

    # 14..18: White plaster upper wall frieze
    (246, 238, 232),  # 14: plaster_hi
    (224, 218, 216),  # 15: plaster_main
    (194, 188, 192),  # 16: plaster_shade
    (160, 154, 166),  # 17: plaster_dark
    (124, 116, 136),  # 18: plaster_eave_shadow

    # 19..23: Timber doorframe, beams, rafters, lattice window frames
    (226, 160, 72),   # 19: wood_hi
    (198, 126, 62),   # 20: wood_main
    (156, 88, 38),    # 21: wood_dark
    (112, 58, 24),    # 22: wood_deep
    (68, 34, 16),     # 23: wood_shadow

    # 24..28: Blue double doors
    (152, 152, 255),  # 24: door_hi
    (115, 115, 255),  # 25: door_main
    (68, 68, 246),    # 26: door_mid
    (42, 42, 206),    # 27: door_shade
    (18, 18, 134),    # 28: door_seam

    # 29..31: Red door diamond emblems & white kanji details
    (246, 20, 20),    # 29: emblem_red
    (180, 10, 18),    # 30: emblem_dark
    (248, 244, 240),  # 31: emblem_white

    # 32..36: Grey stone threshold step, sills & foundation plinth
    (238, 238, 242),  # 32: stone_hi
    (212, 212, 218),  # 33: stone_main
    (176, 178, 186),  # 34: stone_shade
    (138, 140, 150),  # 35: stone_dark
    (96, 98, 110),    # 36: stone_seam

    # 37..40: Base grass tufts matching Mount Paozu grass
    (142, 182, 42),   # 37: grass_hi
    (120, 150, 10),   # 38: grass_main
    (94, 128, 4),     # 39: grass_mid
    (64, 104, 4),     # 40: grass_dark

    # 41..44: Side/back recessed window glass & brass door handles
    (242, 202, 86),   # 41: brass_gold
    (56, 86, 122),    # 42: win_dark
    (92, 132, 174),   # 43: win_mid
    (144, 186, 222),  # 44: win_light
]

(ROOF_GLINT, ROOF_HI, ROOF_BRIGHT, ROOF_MAIN, ROOF_MID, ROOF_DEEP, ROOF_DARK) = range(1, 8)
(MORTAR_HI, MORTAR, BRICK_HI, BRICK_MAIN, BRICK_SHADE, BRICK_DARK) = range(8, 14)
(PLASTER_HI, PLASTER_MAIN, PLASTER_SHADE, PLASTER_DARK, PLASTER_SHADOW) = range(14, 19)
(WOOD_HI, WOOD_MAIN, WOOD_DARK, WOOD_DEEP, WOOD_SHADOW) = range(19, 24)
(DOOR_HI, DOOR_MAIN, DOOR_MID, DOOR_SHADE, DOOR_SEAM) = range(24, 29)
(EMBLEM_RED, EMBLEM_DARK, EMBLEM_WHITE) = range(29, 32)
(STONE_HI, STONE_MAIN, STONE_SHADE, STONE_DARK, STONE_SEAM) = range(32, 37)
(GRASS_HI, GRASS_MAIN, GRASS_MID, GRASS_DARK) = range(37, 41)
(BRASS, WIN_DARK, WIN_MID, WIN_LIGHT) = range(41, 45)


class Grid:
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def set_l(self, dx, y, dz, col):
        """Set voxel at local offset (dx east, y up, dz south) from centre."""
        vx = int(dx + self.sx // 2)
        vy = int(self.sy // 2 - 1 - dz)
        vz = int(y)
        if 0 <= vx < self.sx and 0 <= vy < self.sy and 0 <= vz < self.sz:
            self.data[(vz * self.sy + vy) * self.sx + vx] = col

    def fill_box(self, x0, x1, y0, y1, z0, z1, col_fn):
        for y in range(y0, y1 + 1):
            for dz in range(z0, z1 + 1):
                for dx in range(x0, x1 + 1):
                    c = col_fn(dx, y, dz) if callable(col_fn) else col_fn
                    if c is not None:
                        self.set_l(dx, y, dz, c)


def red_brick_color(u, y, shade_bias=0.0):
    """Authentic running-bond red brick pattern with crisp pinkish-white mortar."""
    # 4 courses from y=4..31 -> 7 px per course (1 px mortar + 6 px brick)
    course = (y - 4) // 7
    in_course = (y - 4) % 7
    stagger = (course % 2) * 8
    bu = (u + 200 + stagger) % 16
    brick_id = (u + 200 + stagger) // 16
    if in_course == 0 or bu == 0:
        if shade_bias < -0.25:
            return MORTAR
        return MORTAR_HI if in_course == 0 and (u % 3 != 0) else MORTAR
    # Slight highlight along top edge of each brick, darker bottom & east edge
    r = h2(brick_id, course, 11)
    if in_course == 6 and r > 0.2:
        return BRICK_HI if shade_bias >= -0.15 else BRICK_MAIN
    if in_course == 1 or bu == 15:
        return BRICK_DARK if shade_bias < -0.1 else BRICK_SHADE
    if shade_bias < -0.25:
        return BRICK_SHADE if r > 0.4 else BRICK_DARK
    if r > 0.65:
        return BRICK_HI
    if r < 0.25:
        return BRICK_SHADE
    return BRICK_MAIN


def plaster_color(u, y, y_top, shade_bias=0.0):
    """Textured off-white stucco plaster with subtle under-eave shadow."""
    under_eave = y_top - y
    r = h2(u // 2, y // 2, 29)
    if under_eave <= 2:
        return PLASTER_SHADOW
    if under_eave <= 4:
        return PLASTER_DARK if r < 0.7 else PLASTER_SHADOW
    if shade_bias < -0.25:
        return PLASTER_DARK if r < 0.5 else PLASTER_SHADE
    if r > 0.72:
        return PLASTER_HI
    if r > 0.30:
        return PLASTER_MAIN
    return PLASTER_SHADE


def roof_eave_boundary(dx, dz):
    """Return (in_roof, edge_t, horn_t, y_eave) for the 4-way symmetric pagoda roof."""
    ax = abs(dx)
    az = abs(dz)
    if ax > 65.0 or az > 44.5:
        return False, 0.0, 0.0, 0.0

    # Along front/back edges (parameterized by ax in [0, 64]):
    # z_max bows from 43.0 at ax=0 back to 31.0 at ax=64 (with gentle S-curve).
    tx = clamp(ax / 64.0, 0.0, 1.0)
    z_max = 43.0 - 12.0 * (tx ** 1.65)
    # Near the tip (tx > 0.80) the horn tapers sharply to a pointed tip at (64, 30.5)
    if tx > 0.80:
        tip = (tx - 0.80) / 0.20
        z_tip_min = 30.5 - 6.5 * (1.0 - tip) ** 1.4
        z_tip_max = 31.5 + 3.0 * (1.0 - tip) ** 1.4
    else:
        z_tip_min = 0.0
        z_tip_max = z_max

    # Along west/east edges (parameterized by az in [0, 31]):
    # x_max flares outward from 53.0 at az=0 out to 64.0 at az=31 (the horns!)
    tz = clamp(az / 31.0, 0.0, 1.0)
    x_max = 53.0 + 11.0 * (tz ** 2.1)

    if az > z_max:
        return False, 0.0, 0.0, 0.0
    if ax > x_max:
        return False, 0.0, 0.0, 0.0
    if tx > 0.80 and (az < z_tip_min or az > z_tip_max):
        return False, 0.0, 0.0, 0.0

    # Normalized radial distance from centre to boundary in [0, 1]
    u = ax / max(x_max, 1.0)
    v = az / max(z_max, 1.0)
    # Smooth-max norm so hip ridges meet cleanly along the 4 diagonals (u == v)
    edge_t = max(u, v)

    # Corner-ness (1 at the 4 diagonal horn tips, 0 at the 4 mid-eaves)
    horn_t = clamp(min(u, v) / max(edge_t, 1e-4), 0.0, 1.0) ** 1.8

    # Eave height around the perimeter: 41 at front/back centre (draping right
    # over the wooden door lintel as in the GBA art), 45 at side waist, curling
    # smoothly upward to 66 at all 4 upturned corner horn tips.
    mid_h = 41.0 + 4.0 * clamp((u - v) * 2.0, 0.0, 1.0)
    # Dramatic upturned corner curl sweeping smoothly into all 4 pagoda horns
    curl = (horn_t * (edge_t ** 2.0)) * 22.5
    # Gentle arch rising from front door centre (41) toward wall corners (46)
    front_arch = 5.0 * (clamp(ax / 44.0, 0.0, 1.0) ** 1.7) * (1.0 - horn_t * 0.45)
    y_eave = mid_h + front_arch + curl
    return True, edge_t, horn_t, y_eave


def roof_surface_y(dx, dz):
    """Return (valid, y_surf, rib_phase, ridge_dist, edge_t, horn_t)."""
    ok, edge_t, horn_t, y_eave = roof_eave_boundary(dx, dz)
    if not ok:
        return False, 0.0, 0.0, 99.0, 0.0, 0.0

    # Concave tent curve from central peak (y=85) down to perimeter y_eave.
    # Classic pagoda concave catenary: rises steeply near apex, flattens toward eaves.
    y_peak = 85.0
    slope_curve = (1.0 - edge_t) ** 1.72
    y_surf = y_eave + (y_peak - y_eave) * slope_curve

    # Distance to the 4 curved diagonal hip ridges (where |dx|/64 == |dz|/31)
    # Using exact corner ray (64, 31) so ridges sweep straight into all 4 upturned horn tips!
    ax, az = abs(dx), abs(dz)
    nx_r, nz_r = 31.0 / math.hypot(64.0, 31.0), 64.0 / math.hypot(64.0, 31.0)
    ridge_dist = abs(ax * nx_r - az * nz_r)

    # Raised ceramic hip-ridge tiles running from apex to all 4 horn tips
    if ridge_dist < 2.4 and edge_t > 0.05:
        ridge_bump = 2.6 * max(0.0, 1.0 - (ridge_dist / 2.4) ** 2)
        y_surf += ridge_bump

    # Barrel-tile ribs running radially down each of the 4 roof faces
    # Determine which face (south/north vs east/west) by diagonal
    if az * 64.0 >= ax * 31.0:
        # Front (south) or back (north) face: ribs fan slightly from centre
        fan = dx / (0.35 + 0.65 * max(edge_t, 0.12))
        rib_phase = abs((fan % 4.0) - 2.0) / 2.0  # 1 at crest, 0 in trough
    else:
        # West or east face: ribs run east-west
        fan = dz / (0.35 + 0.65 * max(edge_t, 0.12))
        rib_phase = abs((fan % 4.0) - 2.0) / 2.0

    if ridge_dist >= 2.2 and edge_t > 0.10:
        y_surf += 0.95 * (rib_phase ** 1.4)

    return True, y_surf, rib_phase, ridge_dist, edge_t, horn_t


def hollow_interior(sx, sy, sz, grid):
    """Keep an airtight 2-voxel shell for fast meshing with identical AO & self-shadows."""
    n = sx * sy * sz
    sxy = sx * sy
    shell1 = bytearray(n)
    for z in range(sz):
        z_off = z * sxy
        z_edge = (z == 0 or z == sz - 1)
        for y in range(sy):
            y_off = z_off + y * sx
            y_edge = (y == 0 or y == sy - 1)
            for x in range(sx):
                i = y_off + x
                if not grid[i]:
                    continue
                if (z_edge or y_edge or x == 0 or x == sx - 1 or
                        not grid[i - 1] or not grid[i + 1] or
                        not grid[i - sx] or not grid[i + sx] or
                        not grid[i - sxy] or not grid[i + sxy]):
                    shell1[i] = 1
    out = bytearray(n)
    for z in range(sz):
        z_off = z * sxy
        for y in range(sy):
            y_off = z_off + y * sx
            for x in range(sx):
                i = y_off + x
                if not grid[i]:
                    continue
                if shell1[i]:
                    out[i] = grid[i]
                    continue
                keep = False
                for dz in (-1, 0, 1):
                    nz = z + dz
                    if nz < 0 or nz >= sz:
                        keep = True
                        break
                    nz_off = nz * sxy
                    for dy in (-1, 0, 1):
                        ny = y + dy
                        if ny < 0 or ny >= sy:
                            keep = True
                            break
                        ny_off = nz_off + ny * sx
                        for dx in (-1, 0, 1):
                            nx = x + dx
                            if nx < 0 or nx >= sx or shell1[ny_off + nx]:
                                keep = True
                                break
                        if keep:
                            break
                    if keep:
                        break
                if keep:
                    out[i] = grid[i]
    return out


def build_pagoda():
    g = Grid(SX, SY, SZ)

    # Main wall body bounds: width 80 px (dx in [-40, +39]), depth 68 px (dz in [-34, +33])
    # Wait: symmetric integer bounds [-40, +39] has center -0.5; use [-40, +39] (80 px wide)
    # and [-33, +34] (68 px deep, front wall at dz=+34 -> WZ=674, step to WZ=680!).
    WX0, WX1 = -40, 39
    WZ0, WZ1 = -33, 34
    WALL_TOP = 50
    BRICK_TOP = 31

    # ---- 1. Solid interior core + stone foundation plinth (y = 0..3) -------
    for y in range(0, 4):
        for dz in range(WZ0 - 1, WZ1 + 2):
            for dx in range(WX0 - 1, WX1 + 2):
                # Keep doorway opening clear for the entrance step
                if dz >= WZ1 and -16 <= dx <= 15:
                    continue
                is_edge = (dx <= WX0 or dx >= WX1 or dz <= WZ0 or dz >= WZ1)
                if not is_edge and y > 0:
                    continue
                if y == 3:
                    col = STONE_HI if dx < 0 else STONE_MAIN
                elif y == 0:
                    col = STONE_DARK
                else:
                    joint = ((dx + dz + y * 5) % 9 == 0)
                    col = STONE_SEAM if joint else (STONE_MAIN if dx < 10 else STONE_SHADE)
                g.set_l(dx, y, dz, col)

    # ---- 2. Four main walls (red brick y=4..31, white plaster y=32..y_cap) ----
    # Clamp wall height beneath the concave roof surface at every (dx, dz) so
    # the wooden cornice beam never pokes through the sweeping purple roof tiles.
    for dz in range(WZ0, WZ1 + 1):
        for dx in range(WX0, WX1 + 1):
            on_s = (dz >= WZ1 - 2)
            on_n = (dz <= WZ0 + 2)
            on_w = (dx <= WX0 + 2)
            on_e = (dx >= WX1 - 2)
            if not (on_s or on_n or on_w or on_e):
                continue
            ok_r, ys_r, _, _, _, _ = roof_surface_y(dx, dz)
            y_cap = min(WALL_TOP, int(math.floor(ys_r)) - 3) if ok_r else WALL_TOP
            is_corner = ((dx <= WX0 + 1 or dx >= WX1 - 1) and
                         (dz <= WZ0 + 1 or dz >= WZ1 - 1))
            if on_s or on_n:
                u = dx
                bias = 0.0 if on_s else -0.35
            else:
                u = dz
                bias = 0.15 if on_w else -0.35
            for y in range(4, y_cap + 1):
                # Timber corner pilasters on all 4 corners (2 px wide)
                if is_corner and y >= 32:
                    g.set_l(dx, y, dz, WOOD_DARK if dx > 0 else WOOD_MAIN)
                    continue
                # Horizontal mortar cap dividing red brick and white plaster
                if y == BRICK_TOP + 1 and (dz == WZ1 or dz == WZ0 or dx == WX0 or dx == WX1):
                    g.set_l(dx, y, dz, MORTAR_HI if dx < 0 else MORTAR)
                    continue
                # Dark wooden wall-plate beam tucked cleanly under the eaves
                if y >= y_cap - 1:
                    g.set_l(dx, y, dz, WOOD_DEEP if (y == y_cap) else WOOD_DARK)
                    continue
                if y <= BRICK_TOP:
                    col = red_brick_color(u, y, bias)
                else:
                    col = plaster_color(u, y, y_cap - 1, bias)
                g.set_l(dx, y, dz, col)

    # ---- 3. Front recessed wooden doorframe, blue double doors & stone step ----
    # Doorway spans dx in [-16, +15] (32 px), y in [4, 36]
    # Heavy protruding timber jambs & lintel
    for y in range(4, 38):
        for dz in range(WZ1 - 2, WZ1 + 2):
            for dx in (-18, -17, -16, 15, 16, 17):
                col = WOOD_HI if (dx in (-18, 15) and dz >= WZ1) else (WOOD_MAIN if dz >= WZ1 else WOOD_DARK)
                if y % 6 == 0:
                    col = WOOD_DEEP
                g.set_l(dx, y, dz, col)
    for y in range(36, 39):
        for dz in range(WZ1 - 2, WZ1 + 2):
            for dx in range(-19, 19):
                col = WOOD_DARK if y == 36 else (WOOD_HI if (y == 38 and dz == WZ1 + 1) else WOOD_MAIN)
                g.set_l(dx, y, dz, col)

    # Recessed blue double doors sitting at dz = WZ1 - 2 .. WZ1 - 1
    for y in range(4, 36):
        for dx in range(-15, 15):
            # Clear front 2 layers to create true 2-px door recess
            g.set_l(dx, y, WZ1, 0)
            g.set_l(dx, y, WZ1 + 1, 0)
            # Solid blue door panel at WZ1 - 1 and WZ1 - 2
            is_center_gap = (dx in (-1, 0))
            is_panel_border = (dx in (-15, -2, 1, 14) or y in (4, 5, 34, 35))
            # Subtle vertical wood-plank bevel on each door leaf
            if is_center_gap:
                col = DOOR_SEAM
            elif y >= 33:
                col = DOOR_SHADE  # shadow under lintel
            elif is_panel_border:
                col = DOOR_MID
            else:
                # Subtle upper-left blue gradient matching GBA door shading
                col = DOOR_HI if (y < 14 and dx < 6) else (DOOR_MAIN if y < 27 else DOOR_MID)
                # Subtle inset rectangle trim on lower half of each leaf
                lx = abs(dx + 0.5)  # 0.5..14.5
                if (4.5 <= lx <= 11.5 and y in (8, 17)) or (lx in (4.5, 11.5) and 8 <= y <= 17):
                    col = DOOR_SHADE
            g.set_l(dx, y, WZ1 - 1, col)
            g.set_l(dx, y, WZ1 - 2, DOOR_SEAM)

    # Iconic red diamond talisman emblems with delicate white kanji detail on both doors!
    for ecx in (-8, 7):
        ecy = 24
        for dy in range(-6, 7):
            for ddx in range(-5, 6):
                manh = abs(ddx) * 1.05 + abs(dy) * 0.92
                if manh <= 5.1:
                    px = ecx + ddx
                    py = ecy + dy
                    # Crisp GBA-style calligraphic strokes inside the red diamond
                    is_white = (
                        (ddx == 0 and dy in (-3, -2, 2)) or
                        (abs(ddx) == 2 and dy in (0, 1)) or
                        (abs(ddx) == 1 and dy == 1)
                    )
                    if is_white:
                        col = EMBLEM_WHITE
                    elif manh > 4.1 or ddx > 2 or dy < -3:
                        col = EMBLEM_DARK
                    else:
                        col = EMBLEM_RED
                    g.set_l(px, py, WZ1 - 1, col)
                    if manh <= 4.2:
                        g.set_l(px, py, WZ1, col)
        # Small brass ring handle below each emblem
        hx = -3 if ecx < 0 else 2
        g.set_l(hx, 15, WZ1, BRASS)
        g.set_l(hx, 14, WZ1, BRASS)

    # Beveled grey stone entrance step (dx in [-16, +15], dz in [WZ1, WZ1 + 6], y in [0, 3])
    for y in range(0, 4):
        for dz in range(WZ1 - 1, WZ1 + 7):
            for dx in range(-16, 16):
                if y == 3 and (dz == WZ1 + 6 or abs(dx + 0.5) > 15.0):
                    continue  # slight chamfer on front step edge
                if y == 3:
                    col = STONE_HI if (dz < WZ1 + 4 and dx < 8) else STONE_MAIN
                    if dx in (-1, 0) or (dx in (-9, 8) and dz >= WZ1 + 2):
                        col = STONE_SHADE
                elif dz == WZ1 + 6:
                    col = STONE_SHADE if y == 2 else STONE_DARK
                else:
                    col = STONE_MAIN if y >= 2 else STONE_DARK
                g.set_l(dx, y, dz, col)

    # ---- 4. Side & back recessed traditional wooden lattice windows --------
    def add_lattice_window(face, center_u, y0, y1, half_w):
        # Carve recess and build wooden frame + cross lattice + shaded panes
        for y in range(y0 - 2, y1 + 3):
            for du in range(-half_w - 2, half_w + 3):
                u = center_u + du
                in_pane = (abs(du) <= half_w and y0 <= y <= y1)
                is_sill = (y == y0 - 2)
                is_frame = not in_pane
                # Lattice bars inside pane
                is_mullion = in_pane and (du == 0 or abs(du) == half_w // 2 or y == (y0 + y1) // 2)
                if face == "west":
                    x_out, x_in = WX0, WX0 + 2
                    if is_sill:
                        for ox in range(x_out - 2, x_out + 1):
                            g.set_l(ox, y, u, STONE_HI if ox == x_out - 2 else STONE_MAIN)
                    elif is_frame:
                        for ox in range(x_out - 1, x_out + 1):
                            g.set_l(ox, y, u, WOOD_HI if y > y1 else WOOD_MAIN)
                    else:
                        g.set_l(x_out, y, u, WOOD_DARK if is_mullion else 0)
                        g.set_l(x_out + 1, y, u, WOOD_DEEP if is_mullion else (WIN_LIGHT if y > (y0 + y1) // 2 else WIN_MID))
                        g.set_l(x_in, y, u, WIN_DARK)
                elif face == "east":
                    x_out, x_in = WX1, WX1 - 2
                    if is_sill:
                        for ox in range(x_out, x_out + 3):
                            g.set_l(ox, y, u, STONE_SHADE)
                    elif is_frame:
                        for ox in range(x_out, x_out + 2):
                            g.set_l(ox, y, u, WOOD_DARK)
                    else:
                        g.set_l(x_out, y, u, WOOD_DEEP if is_mullion else 0)
                        g.set_l(x_out - 1, y, u, WOOD_SHADOW if is_mullion else WIN_DARK)
                        g.set_l(x_in, y, u, WIN_DARK)
                elif face == "north":
                    z_out, z_in = WZ0, WZ0 + 2
                    if is_sill:
                        for oz in range(z_out - 2, z_out + 1):
                            g.set_l(u, y, oz, STONE_SHADE)
                    elif is_frame:
                        for oz in range(z_out - 1, z_out + 1):
                            g.set_l(u, y, oz, WOOD_DARK)
                    else:
                        g.set_l(u, y, z_out, WOOD_DEEP if is_mullion else 0)
                        g.set_l(u, y, z_out + 1, WOOD_SHADOW if is_mullion else (WIN_MID if y > (y0 + y1) // 2 else WIN_DARK))
                        g.set_l(u, y, z_in, WIN_DARK)

    add_lattice_window("west", 0, 14, 29, 7)
    add_lattice_window("east", 0, 14, 29, 7)
    add_lattice_window("north", -18, 14, 29, 6)
    add_lattice_window("north", 18, 14, 29, 6)

    # ---- 5. Lush grass tufts tucked around the base corners (matching 2D art) ----
    def add_grass_tufts(x0, x1, z_base, z_dir):
        for dx in range(x0, x1 + 1):
            r = h2(dx, z_base, 71)
            h_tuft = int(2 + 4 * r + (1.5 if abs(dx) > 35 else 0))
            for y in range(0, h_tuft + 1):
                for d_out in (1, 2):
                    if d_out == 2 and y > h_tuft - 2:
                        continue
                    if y == h_tuft and h2(dx, y, 73) < 0.35:
                        continue
                    col = GRASS_HI if (y >= h_tuft - 1 and dx < 10) else (GRASS_MAIN if y >= 2 else GRASS_DARK)
                    if h2(dx, y + d_out, 79) < 0.3:
                        col = GRASS_MID
                    g.set_l(dx, y, z_base + z_dir * d_out, col)

    # Front left and front right grass beds (matching 0037_pagoda_bg2 row 84!)
    add_grass_tufts(-42, -18, WZ1, +1)
    add_grass_tufts(17, 41, WZ1, +1)
    # Subtle grass tufts at back corners too
    add_grass_tufts(-41, -28, WZ0, -1)
    add_grass_tufts(27, 40, WZ0, -1)

    # ---- 6. Timber under-eave brackets / exposed rafters (dougong style) ---
    for dx in range(WX0, WX1 + 1, 8):
        for dz in (WZ1 + 1, WZ1 + 2, WZ1 + 3, WZ0 - 1, WZ0 - 2, WZ0 - 3):
            ok, ys, _, _, _, _ = roof_surface_y(dx, dz)
            if not ok:
                continue
            y_b = min(int(math.floor(ys)) - 4, WALL_TOP - 2)
            if y_b < 38:
                continue
            for bx in (dx, dx + 1):
                g.set_l(bx, y_b, dz, WOOD_DEEP)
                g.set_l(bx, y_b - 1, dz, WOOD_SHADOW)
    for dz in range(WZ0, WZ1 + 1, 8):
        for dx in (WX0 - 1, WX0 - 2, WX0 - 3, WX1 + 1, WX1 + 2, WX1 + 3):
            ok, ys, _, _, _, _ = roof_surface_y(dx, dz)
            if not ok:
                continue
            y_b = min(int(math.floor(ys)) - 4, WALL_TOP - 2)
            if y_b < 38:
                continue
            for bz in (dz, dz + 1):
                g.set_l(dx, y_b, bz, WOOD_DEEP)
                g.set_l(dx, y_b - 1, bz, WOOD_SHADOW)

    # ---- 7. Sweeping 4-way curved royal-purple pagoda roof -----------------
    # Precompute surface height map for accurate surface normals -> GBA-authentic
    # sunlit purple west slope + rich deep indigo-blue shaded east slope!
    surf = {}
    for dz in range(-46, 47):
        for dx in range(-66, 67):
            ok, ys, rib, rdist, et, ht = roof_surface_y(dx, dz)
            if ok:
                surf[(dx, dz)] = (ys, rib, rdist, et, ht)

    for (dx, dz), (ys, rib, rdist, et, ht) in surf.items():
        # Finite-difference surface normal
        yl = surf[(dx - 1, dz)][0] if (dx - 1, dz) in surf else ys
        yr = surf[(dx + 1, dz)][0] if (dx + 1, dz) in surf else ys
        yn = surf[(dx, dz - 1)][0] if (dx, dz - 1) in surf else ys
        yso = surf[(dx, dz + 1)][0] if (dx, dz + 1) in surf else ys
        nx = (yl - yr) * 0.5
        nz = (yn - yso) * 0.5
        ny = 1.0
        nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        nx, ny, nz = nx / nl, ny / nl, nz / nl

        # Directional lighting matching LoG2's dramatic purple-west / deep-indigo-east pagoda roof!
        ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
        # East half of the roof (and the east face) falls into rich royal indigo shadow
        east_face = (dx > 2 and abs(dx) * 34.0 > abs(dz) * 32.0)
        is_ridge = (rdist < 2.3 and et > 0.06)
        is_eave_lip = (et > 0.93)

        if is_ridge:
            # Raised sweeping hip ridges catch crisp bright violet highlights
            if dx <= 4 or ht > 0.65:
                top_col = ROOF_GLINT if (ndotl > 0.42 or rdist < 1.1) else ROOF_HI
            else:
                top_col = ROOF_BRIGHT if rdist < 1.1 else ROOF_MAIN
        elif is_eave_lip:
            # Upturned ceramic eave fascia trim
            if dx <= 2 or ht > 0.65:
                top_col = ROOF_HI if rib > 0.42 else ROOF_BRIGHT
            else:
                top_col = ROOF_MAIN if ht > 0.50 else ROOF_DEEP
        else:
            # Ceramic barrel-tile shading with subtle horizontal tile-lap seams
            lap_seam = (int(et * 16.0) % 2 == 0) and ((et * 16.0) % 1.0 < 0.14)
            lit = ndotl + 0.20 * (rib - 0.5) - (0.14 if lap_seam else 0.0)
            # Subtle pixel-art dithering matching the GBA purple roof texture
            dither = (h2(dx, dz, 43) - 0.5) * 0.11
            lit += dither
            if east_face:
                # Deep shaded royal indigo east roof slope (iconic in GBA art!)
                if rib < 0.30 or lit < 0.35:
                    top_col = ROOF_DARK
                elif lit < 0.52:
                    top_col = ROOF_DEEP
                else:
                    top_col = ROOF_MID
            else:
                # Subtle cool shade on front-right quadrant approaching the east ridge
                if dx > 2 and dz > 0:
                    lit -= 0.12
                if lit > 0.66:
                    top_col = ROOF_HI
                elif lit > 0.52:
                    top_col = ROOF_BRIGHT
                elif lit > 0.36:
                    top_col = ROOF_MAIN
                elif lit > 0.22:
                    top_col = ROOF_MID
                elif lit > 0.10:
                    top_col = ROOF_DEEP
                else:
                    top_col = ROOF_DARK

        iy = int(round(ys))
        # Roof shell thickness: 4 voxels thick, 3 at horn tips so tips stay solid & crisp
        thick = 3 if (ht > 0.72 and et > 0.85) else 4
        # Close off attic ceiling cleanly over the walls
        inside_walls = (WX0 <= dx <= WX1 and WZ0 <= dz <= WZ1)
        y_bot = min(iy - thick + 1, WALL_TOP - 4) if inside_walls else (iy - thick + 1)

        for y in range(max(37, y_bot), iy + 1):
            if y == iy:
                col = top_col
            elif y == iy - 1:
                col = ROOF_MAIN if (dx < 0 and not east_face) else ROOF_DEEP
            elif y == y_bot and not inside_walls:
                # Warm dark timber soffit visible under the sweeping eaves from low orbits!
                col = WOOD_DEEP if ((dx + dz) % 4 == 0) else WOOD_SHADOW
            else:
                col = ROOF_DARK if east_face else ROOF_MID
            g.set_l(dx, y, dz, col)

        # Decorative dark-purple/gold underside fascia bead right along outer eave edge
        if is_eave_lip and not (ht > 0.80 and et > 0.94):
            g.set_l(dx, iy - thick, dz, ROOF_DEEP if dx > 0 else ROOF_MAIN)

    # Turned purple lotus-bud finial spire (y = 83..98).
    finial_profile = [
        # (y, radius)
        (83, 7.5), (84, 7.0), (85, 6.2), (86, 5.2), (87, 4.4),
        (88, 5.0), (89, 5.2), (90, 4.5), (91, 3.6), (92, 2.8),
        (93, 2.2), (94, 1.8), (95, 1.4), (96, 1.1), (97, 0.8), (98, 0.6),
    ]
    for y, rad in finial_profile:
        r_int = int(math.ceil(rad))
        for dz in range(-r_int, r_int + 1):
            for dx in range(-r_int, r_int + 1):
                d = math.hypot(dx + 0.2, dz)
                if d <= rad:
                    if dx <= -1:
                        col = ROOF_GLINT if (y >= 92 or d > rad - 1.2) else ROOF_HI
                    elif dx <= 1:
                        col = ROOF_BRIGHT if y >= 90 else ROOF_MAIN
                    else:
                        col = ROOF_DEEP if d > rad - 1.3 else ROOF_MID
                    g.set_l(dx, y, dz, col)

    data = hollow_interior(SX, SY, SZ, g.data)
    return SX, SY, SZ, data


def main():
    sx, sy, sz, data = build_pagoda()
    out_path = os.path.join("assets", "models", "buildings", "pagoda.vox")
    n = write_vox(out_path, sx, sy, sz, data, PALETTE_LIST)
    print(f"wrote {out_path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(out_path):,} bytes)")


if __name__ == "__main__":
    main()
