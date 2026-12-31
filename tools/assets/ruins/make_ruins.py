#!/usr/bin/env python3
"""Generate ruined city buildings and street debris into assets/models/ruins/.

Uses half-pixel voxels for the burning square and whole pixels for larger city blocks.

Run from the repository root:
  python3 tools/assets/ruins/make_ruins.py
"""
import argparse
import math
import os
import random

import numpy as np

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from nature.make_low_rocks import planter  # noqa: E402
import entrances  # noqa: E402
from voxlib import clamp, h2, h3, write_vox  # noqa: E402

# Normalized sun direction in local (+x east, +y north, +z up) matching renderer
# world sun_direction() = normalize(-0.45, 1.0, -0.25) (west-north-up)
_SL = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _SL, 0.25 / _SL, 1.0 / _SL

# Palette (1..255; index 0 is empty), sampled from ruined city BG2 tiles.
PALETTE = [
    # 1..10: Concrete & masonry greyscale (bright sunlit white -> deep blast soot)
    (255, 255, 255),  # 1:  conc_bright (pure white concrete highlight)
    (246, 238, 230),  # 2:  conc_cream  (warm off-white GBA facade)
    (222, 222, 222),  # 3:  conc_light  (light concrete / sunlit wall)
    (189, 189, 189),  # 4:  conc_mid    (mid concrete / curved shade)
    (156, 156, 156),  # 5:  conc_shade  (shaded concrete / rubble mid)
    (123, 123, 123),  # 6:  conc_dark   (dark concrete / deep rubble)
    (90,  90,  90),   # 7:  conc_soot   (blast-scorched masonry)
    (65,  65,  65),   # 8:  soot_dark   (crater shadow / deep fracture)
    (41,  41,  41),   # 9:  void_dark   (shattered window interior / rebar)
    (24,  24,  28),   # 10: void_black  (deep recessed interior shadow)

    # 11..15: Warm weathered sandstone/dust tints (rubble crevices & worn base)
    (246, 230, 222),  # 11: dust_hi
    (222, 197, 180),  # 12: dust_light
    (205, 172, 148),  # 13: dust_mid
    (131, 106, 82),   # 14: dust_dark
    (92,  74,  58),   # 15: dust_deep

    # 16..24: Reflective cobalt & sky-blue windows / glass door
    (213, 238, 255),  # 16: glass_glare (bright specular diagonal reflection)
    (213, 213, 255),  # 17: glass_pale  (soft lavender-blue reflection)
    (148, 205, 255),  # 18: glass_sky   (round-tower sky-blue glass)
    (148, 148, 255),  # 19: glass_hi    (ribbon-window light cobalt)
    (115, 115, 255),  # 20: glass_mid   (ribbon-window mid cobalt)
    (90,  172, 255),  # 21: glass_cyan  (door / tower bright cyan)
    (32,  98,  255),  # 22: glass_blue  (vibrant cobalt glass)
    (32,  98,  172),  # 23: glass_slate (shaded glass blue)
    (0,   0,   205),  # 24: glass_deep  (deep cobalt shadow stripe)

    # 25..26: Deep indigo door accent & frame
    (18,  18,  128),  # 25: door_indigo
    (64,  156, 240),  # 26: door_cyan_mid

    # 27..32: Crimson red rounded roof (Building 1)
    (255, 76,  72),   # 27: red_glint   (sunlit front lip bevel)
    (255, 28,  28),   # 28: red_bright  (sunlit top crown)
    (238, 8,   8),    # 29: red_main    (main crimson roof)
    (204, 0,   0),    # 30: red_mid     (shaded slope)
    (168, 0,   0),    # 31: red_dark    (east/north shadow)
    (116, 4,   8),    # 32: red_deep    (recessed roof slot / underside lip)

    # 33..38: Wooden barricade planks (Building 2 doorway) & rusted iron pipe
    (205, 131, 82),   # 33: wood_hi     (sunlit plank edge)
    (189, 106, 41),   # 34: wood_main   (warm plank body)
    (156, 86,  36),   # 35: wood_mid    (shaded wood)
    (139, 82,  41),   # 36: wood_dark   (plank grain / bevel)
    (98,  57,  32),   # 37: wood_deep   (plank seam shadow)
    (68,  38,  20),   # 38: wood_void   (deep recess behind planks)

    # 39..42: Rusted steel & exposed dark iron rebar
    (162, 102, 56),   # 39: rust_hi
    (118, 68,  38),   # 40: rust_dark
    (74,  78,  86),   # 41: steel_mid
    (46,  48,  54),   # 42: steel_dark
]

# Named color indices (1-based)
C_WHITE   = 1
C_CREAM   = 2
C_LIGHT   = 3
C_MID     = 4
C_SHADE   = 5
C_DARK    = 6
C_SOOT    = 7
C_SOOT2   = 8
C_VOID    = 9
C_BLACK   = 10

C_DUST_HI = 11
C_DUST_LT = 12
C_DUST_MD = 13
C_DUST_DK = 14
C_DUST_DP = 15

C_GLARE   = 16
C_GPALE   = 17
C_GSKY    = 18
C_GHI     = 19
C_GMID    = 20
C_GCYAN   = 21
C_GBLUE   = 22
C_GSLATE  = 23
C_GDEEP   = 24
C_DINDIGO = 25
C_DCYAN   = 26

C_RED_GL  = 27
C_RED_BR  = 28
C_RED_MN  = 29
C_RED_MD  = 30
C_RED_DK  = 31
C_RED_DP  = 32

C_WOOD_HI = 33
C_WOOD_MN = 34
C_WOOD_MD = 35
C_WOOD_DK = 36
C_WOOD_DP = 37
C_WOOD_VD = 38

C_RUST_HI = 39
C_RUST_DK = 40
C_STL_MD  = 41
C_STL_DK  = 42


class Grid:
    """Simple dense 3D voxel buffer with helper primitives."""
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.sxy = sx * sy
        self.data = bytearray(sx * sy * sz)

    def set(self, x, y, z, col):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            self.data[z * self.sxy + y * self.sx + x] = col

    def get(self, x, y, z):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            return self.data[z * self.sxy + y * self.sx + x]
        return 0

    def fill(self, x0, y0, z0, x1, y1, z1, col):
        x0 = max(0, int(x0)); x1 = min(self.sx, int(x1))
        y0 = max(0, int(y0)); y1 = min(self.sy, int(y1))
        z0 = max(0, int(z0)); z1 = min(self.sz, int(z1))
        sx, sxy, data = self.sx, self.sxy, self.data
        for z in range(z0, z1):
            zo = z * sxy
            for y in range(y0, y1):
                yo = zo + y * sx
                for x in range(x0, x1):
                    data[yo + x] = col

    def draw_rebar(self, p0, p1, col=C_VOID, thickness=1):
        """Draw a thin 3D iron rebar rod between two float 3D points."""
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        dz = p1[2] - p0[2]
        steps = max(1, int(math.ceil(max(abs(dx), abs(dy), abs(dz)) * 2.0)))
        for i in range(steps + 1):
            t = i / float(steps)
            rx = int(round(p0[0] + dx * t))
            ry = int(round(p0[1] + dy * t))
            rz = int(round(p0[2] + dz * t))
            c = C_STL_MD if (i % 4 == 0 and col == C_VOID) else col
            self.set(rx, ry, rz, c)
            if thickness > 1:
                self.set(rx, ry, rz + 1, col)

    def write_vox(self, path):
        return write_vox(path, self.sx, self.sy, self.sz, self.data, PALETTE + (entrances.COLORS if path.endswith("ruin_blasted_building.vox") else []))


def ribbon_glass_color(u, z, seed=0):
    """Reflective cobalt-blue ribbon window stripe with GBA diagonal sky glare."""
    diag = (u + z * 1.15) % 16.0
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


def tower_glass_color(u, z, seed=0):
    """Sky-blue curved window glass for the cylindrical white tower."""
    diag = (u + z * 0.9) % 14.0
    if diag < 2.4:
        return C_GLARE
    if diag < 5.5:
        return C_GSKY
    if diag < 9.0:
        return C_GCYAN
    if diag < 11.8:
        return C_GBLUE
    return C_GSLATE if h2(int(u), int(z), seed) > 0.4 else C_GDEEP


def concrete_tone(x, y, z, base_col=C_CREAM, seed=11):
    """Clean GBA concrete wall tone with restrained architectural panel seams."""
    # Subtle horizontal floor-panel seam lines instead of noisy voxel speckling
    r = h3(x // 4, y // 4, z // 4, seed)
    if base_col == C_WHITE:
        return C_WHITE if r > 0.15 else C_CREAM
    if base_col == C_CREAM:
        if r > 0.86: return C_WHITE
        if r < 0.08: return C_LIGHT
        return C_CREAM
    if base_col == C_LIGHT:
        if r > 0.88: return C_CREAM
        if r < 0.08: return C_MID
        return C_LIGHT
    if base_col == C_MID:
        if r > 0.88: return C_LIGHT
        if r < 0.08: return C_SHADE
        return C_MID
    return base_col


def add_rubble_chunk(g, cx, cy, cz, rx, ry, rz, yaw_deg=0.0, seed=1,
                     dark_bias=0.0, add_crack=True, crack_dir=(0.6, -0.35, 0.7)):
    """Sculpt a solid angular broken-concrete architectural rubble block into Grid g."""
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    # Crisp flat-topped angular broken-slab concrete planes (architectural debris, not round rocks)
    raw_planes = [
        ( 0.00,  0.00,  1.00, 0.86),  # flat broken concrete top slab
        ( 0.00,  0.00, -1.00, 0.90),  # grounded flat bottom
        (-0.94, -0.22,  0.18, 0.92),  # steep west fracture face
        ( 0.94, -0.25,  0.20, 0.92),  # steep east fracture face
        (-0.28,  0.94,  0.18, 0.92),  # NW rear broken wall face
        ( 0.30,  0.93,  0.18, 0.92),  # NE rear broken wall face
        ( 0.04, -0.96,  0.22, 0.90),  # crisp south broken slab edge
        (-0.55, -0.35,  0.76, 0.95),  # chipped sunlit top-west bevel
        ( 0.55, -0.25,  0.80, 0.95),  # chipped east bevel
    ]
    planes = []
    for px, py, pz, dist in raw_planes:
        pl = math.sqrt(px * px + py * py + pz * pz) or 1.0
        planes.append((px / pl, py / pl, pz / pl, dist))

    cl = math.sqrt(crack_dir[0]**2 + crack_dir[1]**2 + crack_dir[2]**2) or 1.0
    cnx, cny, cnz = crack_dir[0]/cl, crack_dir[1]/cl, crack_dir[2]/cl

    x0 = max(0, int(math.floor(cx - max(rx, ry) * 1.35)))
    x1 = min(g.sx, int(math.ceil(cx + max(rx, ry) * 1.35)) + 1)
    y0 = max(0, int(math.floor(cy - max(rx, ry) * 1.35)))
    y1 = min(g.sy, int(math.ceil(cy + max(rx, ry) * 1.35)) + 1)
    z0 = max(0, int(math.floor(cz)))
    z1 = min(g.sz, int(math.ceil(cz + rz * 1.15)) + 1)

    cz_mid = cz + rz * 0.46
    for z in range(z0, z1):
        fz = clamp((z - cz + 0.5) / max(1.0, rz), 0.0, 1.0)
        taper = 1.0 - 0.14 * (fz ** 1.5)
        for y in range(y0, y1):
            for x in range(x0, x1):
                dx = x + 0.5 - cx
                dy = y + 0.5 - cy
                lx = dx * ca + dy * sa
                ly = -dx * sa + dy * ca
                ux = lx / max(1.0, rx * taper)
                uy = ly / max(1.0, ry * taper)
                uz = (z + 0.5 - cz_mid) / max(1.0, rz * 0.56)
                if ux * ux + uy * uy + uz * uz > 1.85:
                    continue
                max_p = -99.0
                sec_p = -99.0
                best_n = (ux, uy, uz)
                for pnx, pny, pnz, pdist in planes:
                    d = (ux * pnx + uy * pny + uz * pnz) / pdist
                    if d > max_p:
                        sec_p = max_p
                        max_p = d
                        best_n = (pnx, pny, pnz)
                    elif d > sec_p:
                        sec_p = d
                rough = (h3(x // 2, y // 2, z // 2, seed) - 0.5) * 0.11
                if max_p + rough > 1.0:
                    continue

                wnx = best_n[0] * ca - best_n[1] * sa
                wny = best_n[0] * sa + best_n[1] * ca
                wnz = best_n[2]
                ndotl = wnx * SUN_X + wny * SUN_Y + wnz * SUN_Z
                seam = clamp(1.0 - (max_p - sec_p) * 5.0, 0.0, 1.0)
                crack = 0.0
                if add_crack:
                    # Thin wiggly concrete hairline fissure (never a thick black band!)
                    wig = math.sin(ux * 5.0 + seed) * 0.08 + math.cos(uy * 4.5 + seed) * 0.06
                    cd = abs(ux * cnx + uy * cny + (uz - 0.12) * cnz + wig)
                    if cd < 0.042 and fz > 0.22 and abs(ux) < 0.78:
                        crack = 0.22
                ao_base = 0.20 * (1.0 - clamp(fz / 0.20, 0.0, 1.0))
                grain = (h3(x // 2, y // 2, z // 2, seed + 29) - 0.5) * 0.07
                shade = 0.58 + 0.42 * ndotl - 0.12 * seam - crack - ao_base - dark_bias + grain

                if crack > 0.15:
                    col = C_DARK if shade > 0.35 else C_SOOT
                elif shade > 0.86:
                    col = C_WHITE
                elif shade > 0.72:
                    col = C_CREAM
                elif shade > 0.57:
                    col = C_LIGHT
                elif shade > 0.44:
                    col = C_DUST_LT if (h3(x // 2, y // 2, z // 2, seed + 53) > 0.84 and dark_bias < 0.08) else C_MID
                elif shade > 0.32:
                    col = C_SHADE
                elif shade > 0.20:
                    col = C_DARK
                elif shade > 0.10:
                    col = C_SOOT
                else:
                    col = C_SOOT2
                g.set(x, y, z, col)


# =============================================================================
# MODEL 1: Red-Roofed Ruined Office Building (x = -1..9, y = -136..-120)
# =============================================================================
def build_red_building():
    """88x48x88 damaged red-roofed office block with 3 cobalt window bands & blast craters."""
    SX, SY, SZ = 88, 48, 88
    g = Grid(SX, SY, SZ)
    wall_h = 80
    r_corner = 5.5

    def in_plan(x, y, pad=0.0):
        """Rounded-rectangle building plan (curved vertical corners like GBA art)."""
        rx0, rx1 = pad, SX - 1 - pad
        ry0, ry1 = pad, SY - 1 - pad
        if x < rx0 or x > rx1 or y < ry0 or y > ry1:
            return False
        rc = max(0.0, r_corner - pad * 0.5)
        cx = clamp(x, rx0 + rc, rx1 - rc)
        cy = clamp(y, ry0 + rc, ry1 - rc)
        return (x - cx) ** 2 + (y - cy) ** 2 <= (rc + 0.35) ** 2

    # Carve helper: blast craters on front/side walls
    def is_crater(x, y, z):
        # Bottom-left deep crater.
        if y < 14 and x < 24 and z < 31:
            d = math.hypot((x - 5.0) / 14.5, (z - 8.0) / 19.5) + (h3(x // 2, y // 2, z // 2, 101) - 0.5) * 0.22
            if d < 1.0 - y * 0.055:
                return True
        # Bottom-right deep crater (matches x=6..9, y=-123..-120)
        if y < 14 and x > 62 and z < 28:
            d = math.hypot((x - 79.0) / 13.5, (z - 9.0) / 16.5) + (h3(x // 2, y // 2, z // 2, 107) - 0.5) * 0.22
            if d < 1.0 - y * 0.055:
                return True
        # Mid-right window blast crater (matches x=7..9, y=-127..-125)
        if y < 12 and x > 64 and 40 <= z <= 66:
            d = math.hypot((x - 78.0) / 12.0, (z - 53.0) / 12.0) + (h3(x // 2, y // 2, z // 2, 113) - 0.5) * 0.22
            if d < 1.0 - y * 0.065:
                return True
        # Upper-mid scorch hole on left-center window (x=2..4, z=48..66)
        if y < 6 and 28 <= x <= 44 and 44 <= z <= 68:
            d = math.hypot((x - 36.0) / 4.2, (z - 56.0) / 11.5) + (h3(x // 2, y // 2, z // 2, 119) - 0.5) * 0.25
            if d < 1.0 - y * 0.14:
                return True
        return False

    def is_crack(x, z, face_seed=0):
        # Vertical & branching cracks on front/back concrete walls
        branches = [
            (18.0, 4.0, 32.0, 0.25),
            (37.0, 4.0, 30.0, -0.18),
            (54.0, 44.0, 62.0, 0.20),
            (66.0, 22.0, 46.0, -0.25),
            (22.0, 50.0, 72.0, 0.15),
        ]
        for bx, zb0, zb1, slope in branches:
            if zb0 <= z <= zb1:
                cx = bx + (z - zb0) * slope + math.sin(z * 0.45 + face_seed) * 1.4
                if abs(x - cx) < 1.15:
                    return True
        return False

    # Window band Z ranges.
    win_bands = [(32, 40), (48, 56), (64, 72)]

    # 1. Build concrete shell + recessed window bands + dark interior backing behind craters
    for z in range(wall_h):
        in_win = any(a <= z < b for a, b in win_bands)
        for y in range(SY):
            for x in range(SX):
                if not in_plan(x, y, 0.0):
                    continue
                inner = in_plan(x, y, 6.0)
                if inner:
                    # Dark scorched interior backing behind craters/windows & floor slabs
                    if z in (0, 1, 30, 31, 46, 47, 62, 63, wall_h - 2, wall_h - 1):
                        g.set(x, y, z, C_SOOT2)
                    elif not in_plan(x, y, 10.0) and (y < 14 or y > SY - 14):
                        g.set(x, y, z, C_VOID if (z % 2 == 0) else C_BLACK)
                    continue

                # Carve blast craters (leaving dark scorched interior visible inside)
                if is_crater(x, y, z):
                    continue

                outer_skin = not in_plan(x, y, 2.0)
                on_front = (y < 3)
                on_back = (y >= SY - 3)
                on_west = (x < 3)
                on_east = (x >= SX - 3)

                # Recessed blue ribbon window bands (recessed 1 voxel deep on all 4 sides)
                if in_win and (on_front or on_back or on_west or on_east):
                    if not in_plan(x, y, 1.0):
                        # Carve outer 1-voxel window recess (except thin vertical mullions)
                        u = x if (on_front or on_back) else y
                        if (u % 14) == 0 and (on_front or on_back):
                            g.set(x, y, z, C_MID)
                        continue
                    # Glass pane at depth 1
                    u = x if (on_front or on_back) else y
                    col = ribbon_glass_color(u, z, seed=31)
                    # Darken glass near blast craters or scorch tears
                    if on_front and (
                        (26 <= x <= 44 and 46 <= z <= 68 and abs(x - 36) < 6) or
                        (50 <= x <= 58 and 46 <= z <= 58) or
                        (x > 64 and 44 <= z <= 68) or
                        (x < 22 and 46 <= z <= 68 and h2(x // 2, z // 2, 77) < 0.45)
                    ):
                        col = C_SOOT if h2(x, z, 81) > 0.4 else C_SOOT2
                    g.set(x, y, z, col)
                    continue

                # Concrete facade color (subtle curved edge shading like GBA art)
                base = C_CREAM
                if on_east or (x >= SX - 6):
                    base = C_SHADE if x >= SX - 3 else C_MID
                elif on_west or x < 5:
                    base = C_LIGHT if x < 3 else C_CREAM
                elif on_back:
                    base = C_MID
                if z < 2:
                    base = C_SHADE  # ground foundation plinth
                elif z >= wall_h - 3:
                    base = C_MID    # under-roof overhang shadow

                col = concrete_tone(x, y, z, base, seed=17)

                # Scorch halo around craters & cracks on front facade
                if on_front and outer_skin:
                    d_bl = math.hypot((x - 5.0) / 18.0, (z - 8.0) / 23.0)
                    d_br = math.hypot((x - 79.0) / 16.5, (z - 9.0) / 20.0)
                    d_mr = math.hypot((x - 78.0) / 15.0, (z - 53.0) / 15.0)
                    if min(d_bl, d_br, d_mr) < 1.15:
                        col = C_SOOT if min(d_bl, d_br, d_mr) < 1.02 else C_DARK
                    elif is_crack(x, z, 1):
                        col = C_DARK if h2(x, z, 19) > 0.35 else C_SOOT
                elif (on_west or on_east or on_back) and outer_skin:
                    u = x if on_back else y
                    if is_crack(u + 12, z, 5):
                        col = C_DARK

                g.set(x, y, z, col)

    # Interior tumbled rubble chunks peeking inside bottom-left and bottom-right craters
    add_rubble_chunk(g, 9, 6, 0, 7, 5, 11, yaw_deg=18, seed=131, dark_bias=0.22)
    add_rubble_chunk(g, 77, 6, 0, 6, 5, 10, yaw_deg=-24, seed=137, dark_bias=0.24)
    # Exposed rebar in craters
    g.draw_rebar((4, 3, 18), (11, 2, 12), C_VOID)
    g.draw_rebar((74, 3, 20), (80, 2, 14), C_VOID)
    g.draw_rebar((75, 2, 56), (82, 1, 50), C_VOID)

    # 2. Iconic rounded overhanging crimson-red roof (vz = 79..87, slight +1px overhang)
    for z in range(wall_h - 1, SZ):
        fz = (z - (wall_h - 1)) / float(SZ - (wall_h - 1))  # 0..1
        # Rounded dome-bevel profile: slight flare at bottom lip, tapering smoothly at top
        inset = 0.0 if fz < 0.35 else ((fz - 0.35) / 0.65) ** 1.6 * 4.5
        for y in range(SY):
            for x in range(SX):
                if not in_plan(x, y, inset):
                    continue
                # Front center recessed dark vent notch.
                if 41 <= x <= 46 and y <= 2 and wall_h <= z <= wall_h + 2:
                    g.set(x, y, z, C_RED_DP)
                    continue
                # Smooth crimson shading: bright sunlit front/top-west, deep crimson east/north
                if z == wall_h - 1:
                    col = C_RED_DP
                elif y < 5 and z <= wall_h + 3:
                    col = C_RED_GL if (x < SX - 8 and z >= wall_h + 1) else C_RED_MN
                elif x >= SX - 7 - inset:
                    col = C_RED_DK if x >= SX - 4 - inset else C_RED_MD
                elif y >= SY - 6 - inset:
                    col = C_RED_MD
                elif z >= SZ - 2:
                    col = C_RED_BR if (x < SX * 0.62 and y < SY * 0.68) else C_RED_MN
                else:
                    col = C_RED_MN if h3(x // 2, y // 2, z, 151) > 0.25 else C_RED_MD
                g.set(x, y, z, col)

    # Circular grey rooftop vent / hatch on back-left of red roof.
    hx, hy, hr = 24.5, 34.5, 7.5
    for z in range(SZ - 5, SZ):
        for y in range(SY):
            for x in range(SX):
                d = math.hypot(x - hx, y - hy)
                if d <= hr + 0.6 and z == SZ - 5:
                    g.set(x, y, z, C_RED_DP)  # base shadow ring on roof
                elif d <= hr:
                    if z == SZ - 1:
                        if d > hr - 1.5:
                            col = C_LIGHT if (x < hx and y < hy) else C_SHADE
                        else:
                            col = C_MID if (x < hx + 1) else C_SHADE
                    else:
                        col = C_CREAM if x < hx - 1 else (C_DARK if x > hx + 2 else C_MID)
                    g.set(x, y, z, col)

    return g


# =============================================================================
# MODEL 2: Cylindrical White Ruined Tower with Boarded Doorway (x = 11..22)
# =============================================================================
def build_round_tower():
    """96x88x98 hollow blown-out cylindrical white tower with boarded arched doorway."""
    SX, SY, SZ = 96, 88, 98
    g = Grid(SX, SY, SZ)

    # Pivot maps vy=0 to row -120 step (-952), vy=9 to doorway (-961), vy=51 to centre (-1003).
    cx = SX * 0.5  # 48.0 -> world_x = 136
    cy = 51.0      # world_z = -1003
    rx_out, ry_out = 47.2, 35.0
    rx_in,  ry_in  = 39.5, 27.5

    # Jagged blown-off rim height around the cylinder.
    def rim_height(theta):
        # theta = -pi/2 is south (front), 0 is east, pi is west, +pi/2 is north (back)
        # Quantize into stepped broken concrete masonry blocks (crenellated ruin look)
        step = int(round(theta / 0.24))
        s_ang = step * 0.24
        # High side shoulders.
        side_boost = 10.0 * (math.cos(s_ang) ** 2)
        # Stepped dip across front center.
        front_dip = 11.0 * max(0.0, -math.sin(s_ang)) ** 1.4
        # Back jagged ruin dip
        back_dip = 8.0 * max(0.0, math.sin(s_ang)) ** 1.6
        jag = (h2(step + 50, 7, 211) - 0.5) * 9.0
        return int(round(86.0 + side_boost - front_dip - back_dip + jag))

    # Three window tiers (vz ranges).
    win_tiers = [(14, 29), (41, 56), (67, 81)]

    # 1. Build hollow elliptical cylinder shell + curved shattered blue windows
    for y in range(SY):
        dy = y + 0.5 - cy
        for x in range(SX):
            dx = x + 0.5 - cx
            e_out = math.sqrt((dx / rx_out) ** 2 + (dy / ry_out) ** 2)
            if e_out > 1.0:
                continue
            e_in = math.sqrt((dx / rx_in) ** 2 + (dy / ry_in) ** 2)
            theta = math.atan2(dy, dx)
            h_top = min(SZ - 1, rim_height(theta))

            # Interior hollow floors (ground rubble floor + dark ground-floor shadow baffle + broken upper slabs)
            if e_in < 1.0:
                g.set(x, y, 0, C_DARK if h2(x, y, 223) > 0.35 else C_SOOT)
                g.set(x, y, 1, C_SOOT2 if h2(x, y, 227) > 0.5 else C_DARK)
                # Dark shadowed interior core on the ground floor behind shattered windows
                # Broken collapsed upper floor ledges hugging the inner wall
                for fz, fseed in ((32, 233), (60, 239)):
                    edge_n = 0.54 + 0.20 * math.sin(theta * 3.0 + fseed) + (h2(x // 3, y // 3, fseed) - 0.5) * 0.18
                    if e_in > edge_n and fz < h_top - 6:
                        g.set(x, y, fz, C_SHADE)
                        g.set(x, y, fz - 1, C_SOOT)
                # Dark interior ground-floor shadow wall so blown-out windows read as deep black voids
                if 0.68 <= e_in <= 0.80 and dy < 10.0:
                    for iz in range(2, 31):
                        g.set(x, y, iz, C_BLACK if iz < 28 else C_VOID)
                continue

            # Angle checks for window bays (left front, right front, left back, right back)
            # Front doorway occupies dx in [-15, +15], dy < 0 -> no windows in center front!
            in_front_win_l = (dy < 4.0 and -45.0 <= dx <= -17.0)
            in_front_win_r = (dy < 4.0 and  17.0 <= dx <=  45.0)
            in_back_win_l  = (dy > 6.0 and -40.0 <= dx <= -12.0)
            in_back_win_r  = (dy > 6.0 and  12.0 <= dx <=  40.0)
            in_win_arc = in_front_win_l or in_front_win_r or in_back_win_l or in_back_win_r

            # Smooth cylindrical shading from sunlit white west-center to shaded grey flanks
            nx_c = dx / rx_out
            ny_c = dy / ry_out
            nl = math.hypot(nx_c, ny_c) or 1.0
            nx_c /= nl; ny_c /= nl
            sun_cyl = nx_c * (-0.55) + ny_c * (-0.35)  # sunlit west & front-center
            if sun_cyl > 0.25:
                wall_base = C_WHITE
            elif sun_cyl > -0.05:
                wall_base = C_CREAM
            elif sun_cyl > -0.35:
                wall_base = C_LIGHT
            elif sun_cyl > -0.62:
                wall_base = C_MID
            else:
                wall_base = C_SHADE

            is_outer = (e_out > 0.945)
            is_glass_layer = (0.895 < e_out <= 0.945)

            for z in range(h_top):
                # Check if inside window tier
                tier_idx = -1
                for ti, (za, zb) in enumerate(win_tiers):
                    if za <= z < zb and zb <= h_top - 2:
                        tier_idx = ti
                        break

                if tier_idx >= 0 and in_win_arc:
                    # Horizontal window sill / frame at bottom and top of pane
                    za, zb = win_tiers[tier_idx]
                    if z == za or z == zb - 1:
                        g.set(x, y, z, C_MID if is_outer else C_SHADE)
                        continue
                    # Ground-floor windows (tier 0) are mostly blasted out dark jagged holes!
                    if tier_idx == 0:
                        shatter = (h3(x // 2, y // 2, z // 2, 241) + (z - za) / 15.0 * 0.45)
                        # Keep jagged blue shards near the left/right edges and lower corners
                        shard_zone = (abs(dx) > 36 and z < za + 8) or (abs(dx) < 25 and z < za + 6)
                        if is_outer:
                            continue  # recessed opening
                        if is_glass_layer and shard_zone and shatter < 0.72:
                            g.set(x, y, z, tower_glass_color(dx, z, 251))
                        elif e_out <= 0.895:
                            continue  # blown right through into hollow dark tower!
                        continue
                    # Upper-floor windows (tiers 1 & 2): recessed shattered blue glass panes
                    if is_outer:
                        # Thin concrete vertical mullions between panes
                        if abs(abs(dx) - 31.0) < 1.2:
                            g.set(x, y, z, C_MID)
                        continue
                    if is_glass_layer:
                        # Occasional broken dark glass corner
                        broken = (tier_idx == 2 and dx > 34 and z > zb - 6) or (
                            h3(x // 3, y // 3, z // 3, 257 + tier_idx) < 0.14
                        )
                        if broken:
                            g.set(x, y, z, C_VOID)
                        else:
                            g.set(x, y, z, tower_glass_color(dx * 1.1, z, 263 + tier_idx))
                        continue
                    continue  # inner side of window recessed open

                # Solid cylindrical concrete wall
                col = concrete_tone(x, y, z, wall_base, seed=271)
                if e_in < 1.07:
                    col = C_DARK if z < h_top - 4 else C_SHADE  # dark interior shell lining
                elif z >= h_top - 2:
                    # Broken jagged masonry top edge
                    col = C_LIGHT if (x < cx) else C_SHADE
                elif z < 3:
                    col = C_SHADE  # ground contact base shadow
                elif is_outer:
                    # Horizontal structural concrete floor seams (like GBA art!)
                    if z in (34, 62):
                        col = C_MID if wall_base <= C_CREAM else C_SHADE
                    # Crisp angular structural cracks.
                    if dy < 0:
                        seg_x = int(dx + 50) // 5
                        zig1 = 37.0 + ((seg_x % 3) - 1) * 1.4 - abs(dx) * 0.06
                        if abs(z - zig1) < 0.75 and -22 < dx < 24 and abs(dx) > 4:
                            col = C_SHADE if wall_base <= C_CREAM else C_DARK
                        if abs(dx + 28.0 + ((z // 5) % 2) * 1.2) < 0.8 and 14 < z < 44:
                            col = C_DARK
                        if abs(dx - 29.0 - ((z // 6) % 2) * 1.0) < 0.8 and 14 < z < 36:
                            col = C_DARK
                g.set(x, y, z, col)

    # Interior rubble mound inside the hollow blown-out tower floor
    add_rubble_chunk(g, cx - 12, cy + 4, 1, 14, 10, 12, yaw_deg=25, seed=281, dark_bias=0.22)
    add_rubble_chunk(g, cx + 10, cy - 2, 1, 12, 9, 10, yaw_deg=-30, seed=283, dark_bias=0.26)
    # Exposed rebar jutting from the jagged broken top rim
    g.draw_rebar((cx - 30, cy - 24, 82), (cx - 28, cy - 23, 92), C_VOID)
    g.draw_rebar((cx + 26, cy - 25, 80), (cx + 28, cy - 24, 90), C_VOID)
    g.draw_rebar((cx - 8,  cy + 29, 76), (cx - 6,  cy + 27, 86), C_VOID)

    # 2. Protruding Arched Concrete Doorway + Boarded Diagonal Wooden Planks
    # vy = 9 -> world_z = -961 (exact south face of blocked row -121!)
    # Flat concrete threshold step extends vy = 1..9 at vz = 0..1 (row -120 walkable!)
    door_y_front = 9
    door_y_back = 24  # merges seamlessly into the curved cylinder wall
    door_half_w = 15  # 30 px wide total (x = 33..63)
    arch_cz = 22.0
    arch_r_out = 15.0
    arch_r_in  = 11.2

    for z in range(0, 39):
        for y in range(door_y_front, door_y_back):
            for x in range(int(cx - door_half_w), int(cx + door_half_w)):
                ddx = x + 0.5 - cx
                if z < arch_cz:
                    in_out = abs(ddx) <= arch_r_out
                    in_open = abs(ddx) <= arch_r_in
                else:
                    r = math.hypot(ddx, z - arch_cz)
                    in_out = r <= arch_r_out
                    in_open = r <= arch_r_in
                if not in_out:
                    continue
                if in_open:
                    # Deep dark doorway opening (clears cylinder wall behind it!)
                    if y >= door_y_back - 3:
                        g.set(x, y, z, C_BLACK)
                    else:
                        g.set(x, y, z, 0)
                    continue
                # Arched concrete doorway surround (thick beveled rim)
                on_front_face = (y == door_y_front)
                on_inner_reveal = (
                    (z < arch_cz and abs(ddx) <= arch_r_in + 1.5) or
                    (z >= arch_cz and math.hypot(ddx, z - arch_cz) <= arch_r_in + 1.5)
                )
                if on_inner_reveal:
                    col = C_SHADE if on_front_face else C_DARK
                elif on_front_face:
                    col = C_WHITE if ddx < 4 else C_LIGHT
                elif ddx > 0:
                    col = C_MID
                else:
                    col = C_CREAM
                g.set(x, y, z, col)

    # Recessed dark interior backing inside doorway (so you never see through to hollow light)
    for z in range(1, 34):
        for x in range(int(cx - arch_r_in), int(cx + arch_r_in) + 1):
            ddx = x + 0.5 - cx
            if z < arch_cz or math.hypot(ddx, z - arch_cz) <= arch_r_in:
                g.set(x, door_y_back - 2, z, C_BLACK)
                g.set(x, door_y_back - 1, z, C_VOID)

    # Diagonal wooden barricade planks nailed across the arched doorway (matches GBA art!)
    # Plank group 1: tall vertical-ish tilted boards behind
    for z in range(2, 33):
        for x in range(int(cx - 10), int(cx + 9)):
            ddx = x + 0.5 - cx
            if z >= arch_cz and math.hypot(ddx, z - arch_cz) > arch_r_in - 0.5:
                continue
            # Left/center vertical damaged wood door frame remaining inside archway
            if -10.5 <= ddx <= 2.5:
                plank_seam = ((int(ddx + 12) % 4) == 0)
                col = C_WOOD_DP if plank_seam else (C_WOOD_DK if ddx > -2 else C_WOOD_MD)
                g.set(x, door_y_front + 5, z, col)
                g.set(x, door_y_front + 6, z, C_WOOD_VD)

    # Diagonal barricade boards sloping down-right across the archway (+42 deg).
    ang = math.radians(42.0)
    ca, sa = math.cos(ang), math.sin(ang)
    for y_off in (2, 3, 4):
        y = door_y_front + y_off
        for z in range(2, 29):
            for x in range(int(cx - 12), int(cx + 13)):
                ddx = x + 0.5 - cx
                ddz = z + 0.5 - 14.5
                # Local coords along (u) and across (v) the diagonal barricade bundle
                u = ddx * ca - ddz * sa
                v = ddx * sa + ddz * ca
                if abs(u) > 13.5 or abs(v) > 8.2:
                    continue
                # Staggered ragged plank ends
                plank_id = int(math.floor((v + 8.5) / 4.2))
                end_l = -12.5 + (plank_id % 2) * 1.8
                end_r = 12.8 - ((plank_id + 1) % 2) * 1.4
                if u < end_l or u > end_r:
                    continue
                # Stay inside or just overlapping the doorway jambs
                if z >= arch_cz and math.hypot(ddx, z - arch_cz) > arch_r_in + 1.2:
                    continue
                if abs(ddx) > arch_r_in + 1.6:
                    continue
                seam = abs(((v + 8.5) % 4.2) - 0.2) < 0.45
                if y_off == 4:
                    col = C_WOOD_VD
                elif seam:
                    col = C_WOOD_DP
                else:
                    # Sunlit upper plank edge, rich brown wood body, subtle grain
                    sub_v = (v + 8.5) % 4.2
                    if sub_v > 3.2:
                        col = C_WOOD_HI
                    elif h2(int(u), int(v) + plank_id * 7, 293) > 0.72:
                        col = C_WOOD_MD
                    else:
                        col = C_WOOD_MN
                # Pale metallic nail heads near the plank ends
                if y_off == 2 and not seam and (abs(u - (end_l + 2.2)) < 0.7 or abs(u - (end_r - 2.2)) < 0.7):
                    if abs(((v + 8.5) % 4.2) - 2.1) < 0.7:
                        col = C_LIGHT
                g.set(x, y, z, col)

    # Flat pale concrete threshold step in front of doorway (vz = 0..1, vy = 1..7)
    for y in range(1, door_y_front + 2):
        for x in range(int(cx - 15), int(cx + 15)):
            border = (x == int(cx - 15) or x == int(cx + 14) or y == 1)
            tile_seam = ((x - int(cx)) % 8 == 0)
            col = C_MID if border else (C_LIGHT if tile_seam else C_CREAM)
            g.set(x, y, 0, col)
            if y >= 2 and not border:
                g.set(x, y, 1, C_WHITE if y == 2 else C_CREAM)

    return g


# =============================================================================
# MODEL 3: Wide Blasted Commercial Building (x = 24..50, y = -138..-120)
# =============================================================================
def build_blasted_building():
    """216x64x92 wide ruined commercial building: massive 3D rubble crater + standing 3-story wing."""
    SX, SY, SZ = 216, 64, 92
    g = Grid(SX, SY, SZ)

    # Local X (tiles 24..50): 0..95 blast crater, 96..215 standing wing (door 136..160, SE crater 192..215).
    wing_h = 76
    split_x = 96  # where intact right wing meets the blast crater

    def front_crater_height(x):
        """Jagged front concrete ruin wall profile across the crater (x = 0..96)."""
        # Jagged front crater wall profile (tiles 24..35).
        if x < 9:
            return 68 + int(math.sin(x * 0.7) * 4)  # tall left ruined corner pillar
        if x < 18:
            t = (x - 9) / 9.0
            return int(62 * (1.0 - t) + 16 * t + (h2(x // 2, 1, 307) - 0.5) * 5)
        if x < 38:
            # Rises to jagged concrete peak at x=28..29 (vx ~ 32..40 -> height ~34)
            t = (x - 18) / 20.0
            return int(16 + 19 * t + (h2(x // 3, 2, 311) - 0.5) * 4)
        if x < 64:
            # Dips down into blast notch around tile 32..33 (vx ~ 62..70 -> height ~18)
            t = (x - 38) / 26.0
            return int(35 - 17 * t + (h2(x // 3, 3, 313) - 0.5) * 4)
        if x < 84:
            # Rises sharply toward standing wing
            t = (x - 64) / 20.0
            return int(18 + 20 * t + (h2(x // 3, 4, 317) - 0.5) * 5)
        # Transition into standing right wing (vx 84..96)
        t = (x - 84) / 12.0
        return int(38 + 38 * t + (h2(x // 2, 5, 331) - 0.5) * 4)

    def back_crater_height(x):
        """Jagged dark scorched rear wall framing the blasted crater (x = 0..96)."""
        if x < 12:
            return 66 + int(math.sin(x * 0.5) * 3)
        if x < 48:
            return int(58 + math.sin(x * 0.14) * 7 + (h2(x // 4, 9, 337) - 0.5) * 8)
        if x < 82:
            return int(64 + math.cos(x * 0.16) * 8 + (h2(x // 4, 11, 347) - 0.5) * 8)
        return int(72 + (x - 82) * 0.3)

    # Rounded east corners on right wing (x > 208)
    def in_building_plan(x, y):
        if x < 0 or x >= SX or y < 0 or y >= SY:
            return False
        if x >= SX - 5:
            # Slightly curved NE and SE east corners.
            cx = SX - 5
            cy = clamp(y, 5, SY - 6)
            return (x - cx) ** 2 + (y - cy) ** 2 <= 25.5
        return True

    win_bands = [(32, 40), (48, 56), (64, 72)]

    # 1. Standing Right Wing (x = 84..215) + Sheared Blast Edge + Blue Glass Door
    for y in range(SY):
        for x in range(split_x - 12, SX):
            if not in_building_plan(x, y):
                continue
            # Jagged diagonal shear plane where the explosion tore off the left half
            shear_x = split_x + int(math.sin(y * 0.19) * 5.0 + (h2(y // 3, 17, 353) - 0.5) * 6.0)
            # Upper stories sheared slightly further right than ground floor (dramatic jagged overhang)
            for z in range(wing_h + 6):
                z_shear = shear_x - int(max(0, 48 - z) * 0.25) + int(max(0, z - 52) * 0.35)
                if x < z_shear:
                    continue

                # Parapet rim above wing_h
                on_front = (y < 3)
                on_back = (y >= SY - 3)
                on_east = (x >= SX - 4) or (x >= SX - 6 and not in_building_plan(x + 2, y))
                on_shear = (x < z_shear + 3)

                if z >= wing_h:
                    # Low roof parapet around outer perimeter + east penthouse wall at x=206..215
                    if x >= 206 and z < SZ - 2 and y >= 8:
                        g.set(x, y, z, C_MID if x >= 212 else C_LIGHT)
                    elif (on_front or on_back or on_east) and z < wing_h + 4:
                        g.set(x, y, z, C_LIGHT if on_front else C_MID)
                    continue

                # SE corner blast crater (tiles 48..50 -> vx 192..215, z=0..28, front)
                if y < 12 and x >= 190 and z < 30:
                    d = math.hypot((x - 205.0) / 14.0, (z - 11.0) / 17.0) + (h3(x // 2, y // 2, z // 2, 359) - 0.5) * 0.22
                    if d < 1.0 - y * 0.06:
                        continue
                # Mid-east window crater (vx 192..215, z=42..62)
                if y < 10 and x >= 190 and 40 <= z <= 64:
                    d = math.hypot((x - 204.0) / 13.0, (z - 52.0) / 11.0) + (h3(x // 2, y // 2, z // 2, 367) - 0.5) * 0.22
                    if d < 1.0 - y * 0.07:
                        continue

                # Hollow interior of standing right wing (keep solid floor slabs + roof + walls)
                is_interior = (y >= 5 and y < SY - 5 and x < SX - 5 and x >= z_shear + 5)
                if is_interior:
                    if z in (0, 1, wing_h - 2, wing_h - 1):
                        g.set(x, y, z, C_LIGHT if z >= wing_h - 2 else C_DARK)
                    elif z in (30, 31, 46, 47, 62, 63) and x < z_shear + 18:
                        # Visible broken concrete floor slabs near the sheared blast edge
                        g.set(x, y, z, C_SHADE if z % 2 == 1 else C_SOOT)
                    elif (y == 5 or y == SY - 6) and x < z_shear + 16:
                        g.set(x, y, z, C_SOOT2)
                    continue

                # Roof slab top (vz = wing_h - 2 .. wing_h - 1)
                if z >= wing_h - 2:
                    # Weathered flat concrete roof with panel seams & slight soot near blast
                    seam = (x % 24 == 0) or (y % 24 == 0)
                    near_blast = (x < z_shear + 14)
                    col = C_SOOT if near_blast and h2(x // 2, y // 2, 373) < 0.45 else (
                        C_MID if seam else concrete_tone(x, y, z, C_LIGHT, 379)
                    )
                    g.set(x, y, z, col)
                    continue

                # Three horizontal cobalt-blue reflective window bands
                in_win = any(a <= z < b for a, b in win_bands)
                if in_win and (on_front or on_back or on_east) and not on_shear:
                    outer1 = (y == 0) or (y == SY - 1) or (x >= SX - 2) or not in_building_plan(x + 1, y)
                    if outer1:
                        u = x if (on_front or on_back) else y
                        if (u % 16) == 0 and (on_front or on_back):
                            g.set(x, y, z, C_MID)
                        continue
                    u = x if (on_front or on_back) else y
                    col = ribbon_glass_color(u, z, seed=389)
                    # Scorch tears at vx ~ 106..114 and vx ~ 124..132.
                    if on_front and (
                        (104 <= x <= 113 and 46 <= z <= 72 and abs(x - 108) < 4) or
                        (124 <= x <= 132 and 48 <= z <= 64 and abs(x - 128) < 3) or
                        (x < z_shear + 10) or
                        (x >= 190 and 42 <= z <= 62)
                    ):
                        col = C_SOOT if h2(x, z, 397) > 0.4 else C_SOOT2
                    g.set(x, y, z, col)
                    continue

                # Concrete exterior & sheared edge
                if on_shear:
                    col = C_SOOT if h3(x, y, z, 401) > 0.35 else C_DARK
                elif on_east:
                    col = concrete_tone(x, y, z, C_SHADE if x >= SX - 3 else C_MID, 409)
                elif on_back:
                    col = concrete_tone(x, y, z, C_MID, 419)
                else:
                    col = concrete_tone(x, y, z, C_CREAM, 421)
                    if z < 2:
                        col = C_SHADE
                    # Vertical blast scorches and cracks on front facade.
                    if y == 0:
                        if (abs(x - 108 + math.sin(z * 0.3) * 1.5) < 1.8 and 46 <= z <= 72):
                            col = C_SOOT
                        elif (abs(x - 114 + math.sin(z * 0.35) * 1.4) < 1.1 and 2 <= z <= 28):
                            col = C_DARK
                        elif (abs(x - 183 + math.cos(z * 0.3) * 1.4) < 1.1 and 2 <= z <= 30):
                            col = C_DARK
                        elif x < z_shear + 8 and h2(x, z, 431) < 0.45:
                            col = C_SOOT
                        elif x >= 186 and z < 32 and math.hypot((x - 205.0) / 18.0, (z - 11.0) / 21.0) < 1.15:
                            col = C_SOOT

                g.set(x, y, z, col)

    # Extra rubble & rebar in SE corner crater + roof debris on standing wing
    add_rubble_chunk(g, 204, 6, 0, 7, 5, 11, yaw_deg=-20, seed=433, dark_bias=0.22)
    add_rubble_chunk(g, 116, 28, wing_h - 1, 7, 6, 5, yaw_deg=15, seed=439, dark_bias=0.05)
    add_rubble_chunk(g, 184, 38, wing_h - 1, 6, 5, 4, yaw_deg=-25, seed=443, dark_bias=0.08)

    # 2. Blasted Left Wing (x = 0..split_x + 4): Ruined Concrete Shell + MASSIVE 3D Rubble Mound!
    # Left end ruined concrete wall (x = 0..5, y = 0..SY-1)
    for y in range(SY):
        t_y = y / float(SY - 1)
        h_west = int(68 - 10 * t_y + math.sin(y * 0.28) * 6 + (h2(y // 3, 21, 449) - 0.5) * 6)
        for z in range(h_west):
            for x in range(0, 6):
                # Jagged top bevel on west ruined wall
                if z > h_west - 3 and x > 2:
                    continue
                col = concrete_tone(x, y, z, C_LIGHT if x < 2 else (C_SOOT if x >= 4 else C_MID), 457)
                if z < 3:
                    col = C_SHADE
                g.set(x, y, z, col)

    # Back scorched ruined concrete wall framing the crater (x = 0..split_x + 4, y = SY-6..SY-1)
    for x in range(0, split_x + 4):
        h_back = back_crater_height(x)
        for z in range(h_back):
            for y in range(SY - 6, SY):
                if z > h_back - 3 and y < SY - 3:
                    continue
                is_inner_face = (y < SY - 3)
                col = C_SOOT2 if (is_inner_face and h3(x // 2, y, z // 2, 461) < 0.65) else (
                    C_SOOT if is_inner_face else concrete_tone(x, y, z, C_MID, 463)
                )
                g.set(x, y, z, col)

    # Crater floor (dark scorched concrete base slab so ground never shows holes)
    for y in range(0, SY):
        for x in range(0, split_x + 4):
            g.set(x, y, 0, C_SOOT2 if h2(x, y, 467) > 0.35 else C_DARK)
            g.set(x, y, 1, C_SOOT if h2(x, y, 479) > 0.55 else C_SOOT2)

    # Front jagged broken white concrete wall across the crater (x = 0..split_x + 4, y = 0..4)
    for x in range(0, split_x + 4):
        hf = front_crater_height(x)
        for z in range(hf):
            thick = 4 if z < hf - 4 else 2
            for y in range(0, thick):
                if y == 0:
                    # Bright white lower concrete wall with scorched blast lip & stress cracks!
                    if z >= hf - 4:
                        col = C_SOOT if z >= hf - 2 else C_DARK
                    elif z < 2:
                        col = C_SHADE
                    else:
                        col = concrete_tone(x, y, z, C_CREAM, 487)
                        # Diagonal branching cracks in the lower white wall.
                        if (abs(x - 16 - (16 - z) * 0.5) < 1.1 and z < 16) or \
                           (abs(x - 34 + (28 - z) * 0.35) < 1.1 and 4 < z < 28) or \
                           (abs(x - 62 - (16 - z) * 0.4) < 1.1 and 3 < z < 18) or \
                           (abs(x - 84 + (32 - z) * 0.25) < 1.1 and 4 < z < 32):
                            col = C_DARK
                else:
                    col = C_SOOT if y >= 2 else C_SHADE
                g.set(x, y, z, col)

    # MASSIVE 3D CASCADING RUBBLE MOUND FILLING THE BLAST CRATER (x = 6..96, y = 4..SY-6)!
    # Layered dark crushed-masonry core + dozens of sunlit/shaded faceted concrete slabs
    for y in range(4, SY - 5):
        for x in range(5, split_x + 2):
            # Mound rises toward back-center-right of crater.
            t_back = (y - 4.0) / float(SY - 10)  # 0 front .. 1 back
            peak1 = 44.0 * math.exp(-((x - 56.0) / 34.0) ** 2 - ((y - 28.0) / 22.0) ** 2)
            peak2 = 36.0 * math.exp(-((x - 28.0) / 22.0) ** 2 - ((y - 34.0) / 20.0) ** 2)
            peak3 = 48.0 * math.exp(-((x - 82.0) / 22.0) ** 2 - ((y - 32.0) / 24.0) ** 2)
            mound_h = int(10.0 + 14.0 * t_back + max(peak1, peak2, peak3) +
                          (h2(x // 3, y // 3, 491) - 0.5) * 9.0)
            mound_h = min(mound_h, 62)
            # Keep front rim behind jagged white wall
            if y < 9:
                mound_h = min(mound_h, front_crater_height(x) + (y - 4) * 4)
            for z in range(2, mound_h):
                # Only populate surface crust + solid base so voxel count stays lean!
                if z < mound_h - 4 and y > 8 and y < SY - 9 and x > 9 and x < split_x - 3:
                    continue
                # Lit concrete rubble core: brighter near crest, dark soot deep in crater
                fz = z / max(1.0, float(mound_h))
                n = h3(x // 2, y // 2, z // 2, 499)
                if fz > 0.82 and n > 0.55 and x > 30:
                    col = C_MID if n > 0.75 else C_SHADE
                elif fz > 0.55:
                    col = C_DARK if n > 0.4 else C_SOOT
                else:
                    col = C_SOOT if n > 0.45 else C_SOOT2
                g.set(x, y, z, col)

    # Sculpted 3D broken concrete slabs & fallen wall chunks tumbled across the crater mound!
    crater_blocks = [
        # (cx, cy, cz, rx, ry, rz, yaw, seed, dark_bias)
        (24, 18, 16, 11, 8, 13,  22, 503, 0.16),
        (44, 16, 22, 12, 9, 15, -18, 509, 0.08),
        (60, 22, 28, 14, 10, 17, 32, 521, 0.04),
        (76, 18, 22, 13, 9, 16, -28, 523, 0.08),
        (36, 32, 26, 14, 11, 18, 12, 541, 0.14),
        (56, 36, 34, 15, 11, 19,-15, 547, 0.08),
        (78, 34, 32, 14, 10, 20, 25, 557, 0.10),
        (18, 30, 18, 10, 9, 14, -35, 563, 0.22),
        (66, 12, 18, 10, 7, 13,  40, 569, 0.06),
        (86, 26, 38, 11, 9, 16, -12, 571, 0.12),
        (48, 24, 32, 11, 8, 14,  48, 577, 0.02),
    ]
    for cx_b, cy_b, cz_b, rx_b, ry_b, rz_b, yaw_b, sd_b, db_b in crater_blocks:
        add_rubble_chunk(g, cx_b, cy_b, cz_b, rx_b, ry_b, rz_b,
                         yaw_deg=yaw_b, seed=sd_b, dark_bias=db_b)

    # Exposed jagged steel rebar rods sticking out of the sheared wing & broken crater walls!
    rebar_rods = [
        ((94, 8,  46), (82, 10, 42)),
        ((96, 16, 46), (84, 18, 48)),
        ((96, 10, 62), (85, 11, 58)),
        ((98, 28, 62), (87, 26, 65)),
        ((92, 6,  30), (81, 8,  26)),
        ((7,  14, 60), (15, 16, 56)),
        ((6,  32, 54), (16, 30, 50)),
        ((38, 3,  34), (41, 5,  42)),
        ((68, 22, 46), (62, 20, 56)),
    ]
    for p0, p1 in rebar_rods:
        g.draw_rebar(p0, p1, C_VOID)

    seat = entrances.indexed(g.data, g.sx, g.sy, PALETTE)
    entrances.glass(seat, 136, 0, 24, 30, broken=True)
    return g


# The burning square. Work at two samples per pixel, with x east, y north.
# Indices run from the unlit core through soot, aggregate and warm plaster.
CITY = [
    (24, 23, 28), (40, 39, 43), (56, 55, 59), (73, 72, 75),
    (90, 89, 92), (111, 109, 111), (131, 129, 128), (152, 148, 147),
    (176, 173, 171), (197, 194, 192), (218, 214, 211), (235, 230, 226),
    (249, 242, 235), (255, 253, 250), (149, 124, 109), (218, 193, 176),
    # Dark reveals, blue enamel, daylight reflected from a pane.
    (16, 16, 68), (15, 23, 139), (16, 26, 222), (35, 54, 255),
    (48, 101, 255), (31, 151, 255), (62, 187, 255), (124, 224, 255),
    (107, 120, 255), (158, 162, 255), (205, 198, 255),
    (18, 30, 255, 130), (18, 86, 255, 126), (9, 185, 255, 116), (144, 239, 255, 125),
    # Roller door, oxide and steel.
    (7, 58, 112), (15, 98, 182), (28, 140, 240), (84, 169, 255),
    (141, 206, 255), (191, 232, 255), (71, 39, 28), (126, 67, 41),
    (180, 96, 46), (227, 140, 70)
]


def stone(g, center, radii, yaw, tilt, roll, tone, split=False):
    """Chip the corners of a tipped slab in its own frame before embedding it."""
    a, b, c = np.radians([yaw, tilt, roll])
    radius = math.ceil(math.hypot(*radii))
    cuts = tuple(slice(max(0, p-radius), p+radius+1) for p in center)
    view = g[cuts]
    x, y, z = np.ogrid[tuple(slice(s.start-p, s.start-p+n) for p, s, n in zip(center, cuts, view.shape))]
    u, v = x*math.cos(a)+y*math.sin(a), y*math.cos(a)-x*math.sin(a)
    u, w = u*math.cos(b)+z*math.sin(b), z*math.cos(b)-u*math.sin(b)
    v, w = v*math.cos(c)+w*math.sin(c), w*math.cos(c)-v*math.sin(c)
    du, dv, dw = [r-abs(t) for r, t in zip(radii, (u, v, w))]
    chip = min(radii)*0.38
    edge = np.minimum(np.minimum(du+dv, dv+dw), du+dw)
    inside = (du >= 0) & (dv >= 0) & (dw >= 0) & (edge >= chip)
    inside &= (du+dv+dw > 1.85*chip) & (u-v+w < sum(radii)-3*chip)
    top = (dw <= np.minimum(du, dv)) & (w > 0)
    color = np.where(top, tone+2, np.where(du < dv, tone-3, tone-1))
    color = np.where(edge < chip+1.35, np.where(w > 0, tone+1, tone-3), color)
    color = np.where((dw < 2) & (w > 0) & (u < 3-radii[0]), min(14, tone+4), color)
    if split:
        # A fault runs around the corner from the top into the front face.
        line = u+0.27*v-0.18*w+np.minimum(3, abs(v+2))
        color = np.where(abs(line) < 1.9, np.where(line < 0, tone-4, 16), color)
        inside &= (abs(line) > 0.85) | ((dw > 2) & (dv > 2))
    view[inside] = color[inside]


def rod(g, points, tone=3):
    for start, end in zip(points, points[1:]):
        for x, y, z in np.rint(np.linspace(start, end, 2*max(abs(a-b) for a,b in zip(start,end))+1)).astype(int):
            g[x:x+2, y:y+2, z:z+2] = tone
            g[x, y, z] = tone+1


def wreckage(g, x0, x1, y0, y1, floor, seed, layers):
    """Stagger courses of broken beams; sink the foot of each into the one below."""
    rng = random.Random(seed)
    for k in range(layers):
        for j, y in enumerate(range(y0+8, y1, 16)):
            x = x0+6+rng.randrange(9)
            while x < x1:
                r = rng.randint(8, 17)
                h = rng.randint(6, 11)
                z = floor+k*10+rng.randint(0, 5)
                if (x+y)//38 % 2:
                    z += k*6
                tone = rng.randint(5, 9) if k else rng.randint(5, 6)
                stone(g, (x, y+rng.randint(-3, 3), z), (r, rng.randint(6, 11), h),
                      rng.randint(12, 49) if (j+k)%3 else -32, rng.randint(-28, 35),
                      rng.randint(-28, 28), tone, rng.random() < 0.35)
                x += r+rng.randrange(5, 10)


def fracture(g, points):
    """Jagged hairline with a chipped light lip, on the south face."""
    for a, b in zip(points, points[1:]):
        for x, z in np.rint(np.linspace(a, b, 1+2*max(abs(a[0]-b[0]), abs(a[1]-b[1])))).astype(int):
            y = np.argmax(g[x, :, z] != 0)
            if g[x, y, z]:
                g[x, y, z] = 6
                if g[x+1, y, z] > 9:
                    g[x+1, y, z] = 14


def shell(g, floor, crest):
    """Load-bearing perimeter, fire-black inside. Floors show in the outer walls."""
    w, d, h = g.shape
    x, y, z = np.ogrid[:w, :d, :h]
    edge = np.minimum(np.minimum(x, w-1-x), d-1-y)
    end = np.minimum(x, w-1-x)
    crestline = crest - (abs((x+10) % 81 - 40)//3) + ((x//3*11)%5-2)
    height = np.where(end < 10, crest+5 - (d-y)//5 + (y//4*7)%9, crestline)
    scorch = np.minimum(5, np.maximum(0, (z-height+20)//4))
    wall = np.where(edge < 2, 12, np.where(edge < 6, 10, 5))
    wall = np.where(z%48 < 3, wall-2, wall)
    wall = np.where((edge > 5) & (z < height-11), 6, wall)
    g[:] = np.where((edge < 9) & (z <= height), np.maximum(2, wall-scorch), 0)
    g[6:-6, 5:-6, :4] = 4
    g[6:-6, 6:-6, floor-6:floor] = 5
    # Deep blue back and side lights, separated by piers.
    for face in (g, g.transpose(1, 0, 2), g[::-1].transpose(1, 0, 2)):
        for p in range(16, face.shape[0]-30, 40):
            for i in range(24):
                face[p+i, -5:, 14:40] = 0
                face[p+i, -6, 14:40] = 19+(i//4)%4
                if i in (0, 11, 12, 23):
                    face[p+i, -5:, 14:40] = 9
                    continue
                face[p+i, -4, 14:40] = 28+i//6
            face[p:p+24, -4:, 12:14] = 10
            face[p-1:p+25, -2:, 40:42] = 13
            face[p:p+24, -4:, 30:32] = 7
        fracture(face[:, ::-1], [(15, 51), (10, 46), (12, 41), (8, 39), (10, 31)])
    for p in range(26, w-10, 83):
        rod(g, [(p, d-5, crest-16), (p, d-5, crest+2), (p+4, d-6, crest+6)], 38)


def arcade(g):
    # Four openings on a 24 px pitch; the spandrels survive in pairs.
    for bay in range(4):
        mid = 72+48*bay
        for i in range(-24, 24):
            x = mid+i
            arch = 57-int(9*(abs(i)/21)**4)
            crown = 60+max(0, 14-abs(i)) if bay%2 == 0 else 57-abs(i)//6
            if abs(i) >= 21:
                g[x, :9, :crown] = 14 if i < 0 else 12
                g[x, :12, :4] = 11
                continue
            g[x, 1:11, arch:crown] = 13
            g[x, 1:9, arch-2:arch] = 14
            if bay%2 and crown < arch+4:
                g[x, 1:10, arch:crown] = 5
            g[x, 2:10, :3] = 14
            # Recessed mullions, reflective blue inner reveal, torn glazing.
            for z in range(3, arch-2):
                ray = (i-z//2+bay*9) % 38
                band = 0 if ray < 4 else 1 if ray < 12 else 2 if ray < 21 else 3 if ray < 28 else 1
                broken = (5, 24, 19, 26)[bay]+int(0.52*i*(-1)**bay)+(i//3*7)%6
                if z > broken-4:
                    g[x, 11:13, z] = (18, 20, 23, 24)[band]
                if z > broken:
                    g[x, 4, z] = 28+band
                if z == broken+1:
                    g[x, 4, z] = 24 if i%7 else 27
            if abs(i) == 20:
                g[x, 3:14, 3:arch] = 17
        for i in (-12, 0, 12):
            stone(g, (mid+i, 16, 10), (9, 8, (5, 13, 10, 14)[bay]), 40, -i, 30, 5)
            stone(g, (mid+i, 8, 4), (9, 6, (6, 15, 12, 16)[bay]), 24, i, 12, 6, True)
    for x in list(range(48)) + list(range(240, g.shape[0])):
        inset = max(0, 9-min(x, g.shape[0]-1-x))
        top = 60+int(5*math.sin(x/6))+(x//3)%4
        g[x, inset:16, :top] = 11 if inset else 13
        g[x, inset:16, top-6:top] = 5
    g[14:20, :10, :66] = 14
    g[20:22, :10, :65] = 10
    fracture(g, [(23, 37), (30, 28), (28, 22), (37, 17), (40, 12)])
    fracture(g, [(30, 28), (38, 29), (43, 26)])


def apartments():
    g = np.zeros((268, 120, 104), np.uint8)
    shell(g, 58, 84)
    for p in range(44, 240, 48):
        g[p:p+8, 8:112, :56] = 5
    arcade(g)
    wreckage(g, 27, 249, 7, 94, 55, 202, 2)
    for x, y, z, angle in [(60, 33, 75, 38), (98, 61, 78, 28), (135, 23, 72, 31),
                            (179, 54, 80, 29), (215, 72, 78, 33), (213, 14, 66, 26)]:
        stone(g, (x, y, z), (23, 8, 7), angle, 15, -12, 9, True)
    for i in range(29):
        x, y = 28+(i*73)%213, 13+(i*31)%67
        z = np.flatnonzero(g[x, y])[-1]
        stone(g, (x, y, z), (5, 4, 4), 35, -22, 29, 6+i%5)
    for x in (24, 114, 205, 250):
        stone(g, (x, 7, 58), (13, 7, 8), 18, -17, 15, 5)
    # Charred returns on the two exposed flanks.
    for wall in (g, g[::-1]):
        wall[:9, :, 55:] = np.minimum(wall[:9, :, 55:], 6)
    return g


def garage():
    g = np.zeros((128, 96, 112), np.uint8)
    g[1:-1, 4:, :104] = 12
    g[3:-3, 6:-2, 104:106] = 14
    g[6:-6, 9:-6, 106:] = 11
    g[10:-10, 13:-10, 106:] = 0
    g[10:-10, 13:-10, 104:106] = 13
    g[11:-11, 14:-11, 105] = 13
    for x in (11, 116):
        for y in (14, 84):
            g[x-1:x+1, y-1:y+1, 105] = 9
    g[16:-16, :38, :94] = 0
    g[16:-16, 38, :94] = 2
    g[2:-2, 2:6, 95:110] = 11
    g[1:-1, 1:7, 107:111] = 14
    g[1:-1, 1:6, 94:96] = 8
    for wall in (g, g[::-1]):
        wall[:16, 1:9, :95] = 11
        wall[13:16, :8, :95] = 8
        wall[:4, 10:95, 92:96] = 10
        for y in range(18, 90, 24):
            wall[:3, y:y+14, 26:69] = 7
            wall[:2, y+1:y+13, 27:68] = 10
            for z in range(30, 68, 6):
                wall[:3, y+1:y+13, z:z+2] = 9
    for x in range(20, 119, 22):
        g[x:x+1, -2:, :102] = 10
    g[16:112, 6:40, :3] = 3
    wreckage(g, 71, 100, 14, 37, 3, 301, 3)
    stone(g, (96, 17, 19), (15, 7, 9), 28, 11, -16, 6, True)
    stone(g, (100, 21, 32), (10, 8, 10), 31, 16, 7, 5)
    stone(g, (104, 11, 7), (9, 7, 6), 16, -24, 7, 9)
    for i in range(96):
        top = max(0, min(94, int(104-i*1.24+5*math.sin(i/9))+(i//3*11)%6))
        for z in range(top):
            y = 5+int(z%8 < 2)+max(0, 10-top+z)//3
            color = (33, 34, 35, 35, 35, 36, 36, 36)[z%8]
            if i in (31, 32, 63, 64):
                color -= 1
            g[16+i, y:y+4, z] = color if top-z > 5 else 32+(top-z)//2
        if 8 < top < 89 and i%19 == 0:
            rod(g, [(16+i, 8, top-3), (18+i, 11, top+5)], 33)
    fracture(g, [(118, 94), (115, 86), (119, 81), (117, 75)])
    fracture(g, [(119, 81), (125, 78)])
    for x, h in ((54, 13), (80, 8), (92, 26)):
        rod(g, [(x, 13, 96), (x, 14, 94-h)], 6)
    return g


def west():
    g = np.zeros((76, 76, 250), np.uint8)
    x, y = np.ogrid[:76, :76]
    u, v = np.minimum(x, 75-x), np.minimum(y, 75-y)
    edge = np.minimum(np.minimum(u, v), (u+v-10)/1.42)
    for z in range(250):
        band = next((z-base for base in (64, 96, 128, 176, 224) if base <= z < base+16), None)
        if band is None:
            wall = np.where((u+v < 12) | (z < 3), 10, 13)
            if z >= 244:
                wall = np.where(edge < 4, 14, 0)
            elif z >= 241:
                wall = 10
        else:
            ray = (x+y-band+4)%32
            blue = np.select([ray < 2, ray < 7, ray < 10, ray < 17, ray < 22], [19, 20, 25, 26, 25], 21)
            wall = np.where(edge < 1, 0, np.where(edge < 2, 28+ray//8, np.where(edge < 4, 0, blue)))
            if band in (0, 15):
                wall = np.where(edge < 1, 18, 19)
        g[:, :, z] = np.where(edge < 0, 0, wall)
        # The blast tears through both sides of the corner.
        for cx, cy, cz, rx, ry, rz in [(68, 0, 13, 30, 26, 47), (71, 5, 101, 28, 22, 30),
                                      (13, 0, 102, 6, 9, 13), (1, 59, 174, 18, 15, 17)]:
            if abs(z-cz) > rz*1.35:
                continue
            r = ((x-cx)/rx)**2+((y-cy)/ry)**2+((z-cz)/rz)**2
            r += 0.15*np.sin(x//3+z//4)+0.13*np.cos(y//4-z//5)+0.4*np.sin((x+z)/8)
            g[:, :, z] = np.where((edge < 0) | (r < 0.55), 0,
                                  np.where(r < 1.29, 3+np.floor((r-0.52)*8), g[:, :, z]))
    wreckage(g, 50, 64, 6, 17, 1, 91, 1)
    for z in (14, 21, 88, 97):
        rod(g, [(46, 7, z), (57, 8, z+3), (61, 13, z+2)], 38)
    fracture(g, [(51, 40), (44, 49), (46, 55), (40, 62)])
    fracture(g, [(51, 113), (39, 121), (42, 133), (35, 140)])
    rod(g, [(68, 23, 14), (69, 13, 21), (65, 12, 26)], 38)
    g[14:34, 41:61, 244:] = 11
    for x in range(25, 68, 11):
        g[x:x+1, 16:40, 243] = 9
    g[13:35, 40:62, 249] = 13
    for p in (15, 21, 27):
        g[p:p+4, 40:42, 245:248] = 7
    fracture(g, [(14, 109), (7, 117), (10, 124)])
    return g


def east():
    g = np.zeros((60, 74, 106), np.uint8)
    shell(g, 46, 95)
    for x in range(60):
        high = 44+int(5*math.sin(x/6))+(x//3)%4
        burnt = min(42, 2+x)
        g[x, :9, :high] = 12
        g[x, :9, burnt:high] = 4
        g[x, :9, high-3:high] = 7
    g[:10, :10, :71] = 4
    g[3:7, :4, :52] = 3
    fracture(g, [(13, 32), (23, 24), (20, 19), (27, 16), (25, 9)])
    fracture(g, [(23, 24), (32, 23), (38, 18)])
    wreckage(g, 10, 49, 12, 57, 44, 81, 3)
    stone(g, (37, 27, 63), (18, 9, 9), 31, 14, 17, 6, True)
    stone(g, (37, 16, 50), (14, 10, 9), 27, -16, 15, 5, True)
    for x in range(14):
        h = 47+(14-x)*2+(x//3)%3
        g[x, 4:16, 29:h] = 3+x//5
    # Keep the broken concrete lighter than the burnt perimeter.
    x, y, z = np.ogrid[:60, :74, :106]
    rim = np.minimum(np.minimum(x, 59-x), 73-y) < 9
    start = 32 + 11*np.sin((x+y)/9) + 6*np.cos((x-y)/4)
    soot = np.clip(10 - (z-start)//3, 3, 10)
    g[:] = np.where(rim & (z > start), np.minimum(g, soot), g)
    g[:9, :, 51:] = np.minimum(g[:9, :, 51:], 5)
    fracture(g.transpose(1, 0, 2), [(41, 79), (38, 73), (44, 67), (39, 61), (32, 58)])
    return g


def pavement(east_edge):
    g = np.zeros((44, 42, 40), np.uint8)
    stone(g, (11, 17, 4), (13, 14, 8), 27, -7, 11, 8, True)
    stone(g, (13, 23, 14), (8, 15, 18), 30, -22, 18, 7, True)
    if east_edge:
        stone(g, (10, 14, 16), (9, 6, 14), -18, 21, -19, 11, True)
    stone(g, (6, 9, 6), (9, 8, 8), 20, 10, 25, 11)
    rod(g, [(10, 23, 14), (26, 13, 7), (35, 9, 3), (42, 10, 3)])
    rod(g, [(21, 13, 6), (34, 6, 2), (36, 1, 1)])
    return g[::-1] if east_edge else g


def fallen():
    g = np.zeros((64, 48, 24), np.uint8)
    stone(g, (32, 24, 4), (23, 19, 8), 41, -4, 3, 11, True)
    stone(g, (39, 29, 9), (12, 14, 7), 40, -8, 6, 11, True)
    stone(g, (21, 19, 11), (12, 10, 7), 41, 12, 3, 10, True)
    stone(g, (32, 40, 10), (6, 5, 6), 41, -21, 21, 8)
    return g


def pile():
    g = np.zeros((64, 32, 28), np.uint8)
    stone(g, (31, 15, 3), (27, 10, 8), 13, 2, -3, 8, True)
    stone(g, (15, 10, 6), (12, 9, 8), 16, -5, 8, 11, True)
    stone(g, (46, 19, 11), (9, 8, 14), 27, 22, -9, 11)
    stone(g, (32, 18, 10), (10, 8, 6), 21, 15, 23, 9, True)
    stone(g, (25, 7, 7), (6, 5, 5), 27, -22, 25, 7)
    return g


def curb():
    g = np.zeros((48, 32, 24), np.uint8)
    stone(g, (24, 15, 4), (17, 12, 6), 38, 0, 6, 10, True)
    stone(g, (18, 14, 9), (12, 10, 8), -32, 9, -8, 10, True)
    stone(g, (18, 23, 15), (7, 7, 6), -31, -15, 3, 10)
    stone(g, (32, 23, 10), (7, 5, 6), 27, -15, 9, 8, True)
    return g


def chip():
    g = np.zeros((22, 16, 16), np.uint8)
    stone(g, (11, 8, 4), (9, 7, 8), 22, 18, 16, 8, True)
    stone(g, (15, 9, 7), (4, 4, 5), 36, 11, 15, 9)
    return g


def connected(solid):
    """Flood from the bottom plane through shared faces."""
    fixed = np.zeros_like(solid)
    fixed[:, :, 0] = solid[:, :, 0]
    while True:
        old = fixed.sum()
        for axis in (0, 1, 2):
            a = fixed.swapaxes(0, axis)
            b = solid.swapaxes(0, axis)
            a[1:] |= a[:-1] & b[1:]
            a[:-1] |= a[1:] & b[:-1]
        if fixed.sum() == old:
            break
    return fixed


def save_city(name, g):
    fixed = connected(g != 0)
    g[~fixed] = 0
    opaque = fixed & ((g < 28) | (g > 31))
    # Keep the diagonal neighbours as well, so sloping faces stay connected.
    # Sealed voids inside a rubble pile don't need their own inner shells.
    outside = connected(np.pad(~opaque, 1, constant_values=True))
    inside = ~outside[1:-1, 1:-1, 1:-1]
    for axis in range(3):
        a = inside.swapaxes(0, axis)
        b = a.copy()
        a[0] = a[-1] = False
        a[1:-1] &= b[:-2] & b[2:]
    surface = np.where(inside, 0, g)
    data = surface.T.tobytes()
    print(name, g.shape, write_vox('assets/models/ruins/ruin_'+name+'.vox', *g.shape, data, CITY))


def square():
    planter()
    flats = apartments()
    save_city("arcade_w", flats[:136])
    save_city("arcade_e", flats[136:])
    save_city("shutter", garage())
    save_city("west", west())
    save_city("east", east())
    save_city("rubble_block_a", fallen())
    save_city("rubble_block_b", pile())
    save_city("rubble_sidewalk", curb())
    save_city("rubble_small", chip())
    save_city("pavement_w", pavement(False))
    save_city("pavement_e", pavement(True))


def build_ruin_pipe():
    """P1 (10x10x16): Small rusted broken iron pipe / twisted rebar sticking out of dirt."""
    g = Grid(10, 10, 16)
    # Small dirt/rubble collar at base
    add_rubble_chunk(g, 5, 5, 0, 3.0, 2.8, 2.8, yaw_deg=12, seed=691, dark_bias=0.15, add_crack=False)
    # Rusted broken pipe shaft rising slightly angled
    for z in range(1, 9):
        for dx in (0, 1):
            for dy in (0, 1):
                col = C_RUST_HI if (dx == 0 and z > 2) else C_RUST_DK
                g.set(4 + dx, 4 + dy, z, col)
    # Twisted dark steel rebar tip bent out of the broken pipe top
    g.draw_rebar((5, 5, 8), (7, 6, 14), C_VOID)
    g.draw_rebar((4, 5, 7), (3, 4, 12), C_STL_DK)
    return g


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--square", action="store_true", help="only the burning square and its planters")
    args = parser.parse_args()
    square()
    if args.square:
        return
    out_dir = os.path.join("assets", "models", "ruins")
    os.makedirs(out_dir, exist_ok=True)
    builders = [
        ("ruin_red_building.vox",     build_red_building),
        ("ruin_round_tower.vox",      build_round_tower),
        ("ruin_blasted_building.vox", build_blasted_building),
        ("ruin_pipe.vox",             build_ruin_pipe),
    ]
    for name, fn in builders:
        grid = fn()
        path = os.path.join(out_dir, name)
        n = grid.write_vox(path)
        print(f"wrote {path}: {grid.sx}x{grid.sy}x{grid.sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
