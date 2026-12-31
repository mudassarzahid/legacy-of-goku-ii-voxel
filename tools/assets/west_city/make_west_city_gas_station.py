#!/usr/bin/env python3
"""Generate the West City street front, ONION petrol station, garage, and fuel pumps (area 5/3) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_gas_station.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
_sys.path.insert(0, str(_Path(__file__).resolve().parent))
import make_west_city_red_building as red  # noqa: E402
import entrances  # noqa: E402
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "west_city")

# Indices 1..22 match the red building (glass 18..22 glows at night); the rest
# are sampled from area 5/3's GBA frame.
PALETTE = list(red.PALETTE) + [
    (222, 198, 181),  # 23 tan stone
    (189, 165, 148),  # 24 tan shade
    (239, 222, 206),  # 25 tan light
    (148, 206, 255),  # 26 shutter light
    (90, 173, 255),   # 27 shutter mid
    (24, 140, 255),   # 28 shutter
    (0, 82, 173),     # 29 shutter groove
    (41, 41, 41),     # 30 near black
    (90, 90, 90),     # 31 dark grey
    (57, 57, 255),    # 32 sign blue
    (0, 82, 173),     # 33 pane deep      (windows=33-38 glow with 18-22)
    (24, 140, 255),   # 34 pane
    (90, 173, 255),   # 35 pane light
    (33, 189, 255),   # 36 pane cyan
    (57, 57, 255),    # 37 pane violet
    (214, 239, 255),  # 38 pane streak
    (222, 206, 57),   # 39 pump yellow
    (156, 140, 24),   # 40 pump yellow shade
]
CREAM, LGREY, GREY, MGREY, DGREY, WHITE, CHAR = 1, 2, 3, 4, 5, 6, 7
PINK, PINK_L = 11, 12
TAN, TAN_S, TAN_L = 23, 24, 25
SH_L, SH_M, SH, SH_D = 26, 27, 28, 29
BLACK, DARK = 30, 31
SIGN_BLUE = 32
P_DEEP, P_MID, P_LIGHT, P_CYAN, P_VIOLET, P_STREAK = 33, 34, 35, 36, 37, 38
YELLOW, YELLOW_D = 39, 40

FOOT_X = 160    # pavement cell (20,16) the pack places every model from


def save(g, name):
    data = hollow_interior(g.sx, g.sy, g.sz, g.data)
    path = os.path.join(OUT_DIR, name)
    n = write_vox(path, g.sx, g.sy, g.sz, data, PALETTE + (entrances.COLORS if name == "west_city_gas_station.vox" else []))
    print(f"wrote {path}: {g.sx}x{g.sy}x{g.sz}, {n} voxels (origin_x {FOOT_X_ORIGIN.get(name, '?')})")


FOOT_X_ORIGIN = {}


def place(name, x0, sx):
    """Remember the pack origin_x that puts vx 0 on world x0."""
    FOOT_X_ORIGIN[name] = x0 - FOOT_X + sx // 2


def box(g, x0, x1, y0, y1, z0, z1, c):
    for z in range(z0, z1 + 1):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                g.put(x, y, z, c(x, y, z) if callable(c) else c)


def pane(x, z, x0, z0):
    """Shop glass: dark sill, light head, the art's diagonal sky streaks."""
    k = (x - x0) + (z - z0)
    if z == z0:
        return P_DEEP
    d = k % 13
    if d in (0, 1):
        return P_STREAK if (z + x) % 3 else P_LIGHT
    if d in (2, 12):
        return P_CYAN
    return P_MID if h3(x, z, 0, 5) < 0.75 else P_VIOLET


def roof(g, x0, x1, y0, y1, z, seed):
    """Gravel roof: grey with sparse darker and lighter grains."""
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            n = h3(x, y, z, seed)
            g.put(x, y, z, MGREY if n < 0.18 else (LGREY if n > 0.9 else GREY))


def parapet(g, x0, x1, y0, y1, z0, h):
    """Two-voxel coping ring round the roof, white on top."""
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if x0 + 1 < x < x1 - 1 and y0 + 1 < y < y1 - 1:
                continue
            for z in range(z0, z0 + h):
                g.put(x, y, z, WHITE if z == z0 + h - 1 else LGREY)


def ac_unit(g, x0, y0, z0, w, d, h):
    """Rooftop condenser: grey cabinet, dark fan grille on top."""
    box(g, x0, x0 + w - 1, y0, y0 + d - 1, z0, z0 + h - 1,
        lambda x, y, z: MGREY if z == z0 else (LGREY if y == y0 else GREY))
    cx, cy, r = x0 + w / 2.0, y0 + d / 2.0, min(w, d) / 2.0 - 1.5
    for y in range(y0, y0 + d):
        for x in range(x0, x0 + w):
            dd = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
            if dd < r:
                g.put(x, y, z0 + h - 1, DARK if dd > r - 1.2 or (x + y) % 2 else BLACK)


def hatch(g, x0, y0, z0):
    box(g, x0, x0 + 9, y0, y0 + 9, z0, z0 + 3, lambda x, y, z: LGREY if z == z0 + 3 else GREY)
    box(g, x0 + 2, x0 + 7, y0 + 2, y0 + 7, z0 + 4, z0 + 4, MGREY)


def stone(x, y, z, front_y, x0, x1, z_joint=16, x_joint=0):
    """Tan ashlar: grey joints every z_joint (and x_joint) px, light left edge, shaded right."""
    if z % z_joint == z_joint - 1 or (x_joint and x % x_joint == 0):
        return MGREY
    if x == x0:
        return TAN_L
    if x == x1:
        return TAN_S
    return TAN_L if y < front_y and h3(x, y, z, 77) > 0.93 else TAN


# ---- Ribbon blocks ----------------------------------------------------------
R_SX, R_SY = 94, 192
R_WALL_H = 200
R_RIBBONS = tuple(40 + 24 * k for k in range(7))
R_GLASS_TOP = 31


def build_ribbon(x0_world, glass_x, vent, units):
    """A red-roofed ribbon tower with a glazed ground floor between glass_x (world)."""
    slab = red.Plan(0, 0, R_SX - 1, R_SY - 1, 10)
    walls = red.Plan(2, 2, R_SX - 3, R_SY - 3, 8)
    block = red.build_block(R_SX, R_SY, walls, slab, R_WALL_H, R_RIBBONS, (vent,))
    g = red.Grid(R_SX, R_SY, block.sz + 8)    # headroom for the rooftop units
    g.data[:len(block.data)] = block.data
    # Grey plinth course under the cream.
    for x, y, _s in walls.ring():
        for z in range(2):
            g.put(x, y, z, LGREY)
    # Ground-floor shop glass, set two voxels into the wall with lit reveals.
    gx0, gx1 = glass_x[0] - x0_world, glass_x[1] - x0_world
    fy = walls.y0
    for x in range(gx0, gx1 + 1):
        for z in range(2, R_GLASS_TOP + 1):
            g.put(x, fy, z, 0)
            mull = (x - gx0) % 16 == 0 or x == gx1
            if mull or z in (2, R_GLASS_TOP):
                g.put(x, fy + 1, z, LGREY if z != 2 else GREY)
                g.put(x, fy + 2, z, LGREY)
            else:
                g.put(x, fy + 2, z, pane(x, z, gx0, 3))
            if x in (gx0, gx1):
                g.put(x, fy + 1, z, LGREY)
    # A cream lintel lip over the glass, a sill under it.
    for x in range(gx0 - 1, gx1 + 2):
        g.put(x, fy - 1, R_GLASS_TOP + 1, WHITE)
        g.put(x, fy - 1, 1, GREY)
    top = R_WALL_H + 15
    for ux, uy in units:
        ac_unit(g, ux, uy, top + 1, 14, 10, 7)
    hatch(g, R_SX // 2 - 5, R_SY - 40, top + 1)
    return g


# ---- Garage -----------------------------------------------------------------
GA_X0, GA_SX, GA_SY, GA_H = 38, 74, 160, 136
GA_WALL = 3        # wall plane vy; pilaster and frieze stand 2 proud of it


def build_garage():
    g = red.Grid(GA_SX, GA_SY, GA_H + 4)
    box(g, 0, GA_SX - 1, GA_WALL, GA_SY - 1, 0, GA_H - 1, CREAM)
    box(g, 0, GA_SX - 1, GA_WALL, GA_WALL, 0, 1, LGREY)
    # Light string course on row 9 (z 56).
    box(g, 10, GA_SX - 1, GA_WALL - 1, GA_WALL - 1, 56, 57, lambda x, y, z: WHITE if z == 57 else LGREY)
    # Tan pilaster x 38..47 and frieze z 104..123; grey shadow line under the frieze.
    box(g, 0, 9, 1, GA_WALL - 1, 0, 123, lambda x, y, z: stone(x, y, z, 2, 0, 9))
    box(g, 10, GA_SX - 1, 1, GA_WALL - 1, 104, 123,
        lambda x, y, z: MGREY if z == 104 else stone(x + GA_X0, y, z, 2, -1, 10 ** 6, 10 ** 6, 16))
    # Cornice and parapet.
    box(g, 0, GA_SX - 1, 0, GA_WALL - 1, 124, GA_H - 1,
        lambda x, y, z: WHITE if z == GA_H - 1 else (GREY if z == 124 else LGREY))
    roof(g, 0, GA_SX - 1, GA_WALL, GA_SY - 1, GA_H - 1, 11)
    parapet(g, 0, GA_SX - 1, 0, GA_SY - 1, GA_H, 4)
    ac_unit(g, 12, 40, GA_H, 16, 12, 8)
    ac_unit(g, 40, 70, GA_H, 14, 10, 7)
    hatch(g, 20, 110, GA_H)

    # Roller shutter: frame x 54..106 (lx 16..68), opening lx 18..66, z 0..47.
    sx0, sx1, s_top = 18, 66, 47
    box(g, sx0 - 2, sx1 + 2, GA_WALL - 1, GA_WALL - 1, 0, s_top + 4,
        lambda x, y, z: WHITE if z == s_top + 4 else LGREY)
    box(g, sx0, sx1, 0, GA_SY - 1, 0, s_top + 2, 0)        # carve the opening
    box(g, sx0, sx1, GA_WALL - 1, GA_WALL + 2, s_top + 1, s_top + 3,
        lambda x, y, z: GREY if z == s_top + 1 else MGREY)  # roll box under the head
    box(g, sx0, sx1, GA_WALL + 4, GA_SY - 1, 0, s_top + 3, CREAM)  # inner wall behind
    for z in range(0, s_top + 1):
        for x in range(sx0, sx1 + 1):
            k = z % 4
            if x in (sx0, sx1):
                g.put(x, GA_WALL - 1, z, MGREY)       # guide rails in the reveal
                g.put(x, GA_WALL, z, MGREY)
                g.put(x, GA_WALL + 1, z, MGREY)
                g.put(x, GA_WALL + 2, z, MGREY)
                continue
            rail = (x + GA_X0) in (72, 88)
            if z <= 1:
                g.put(x, GA_WALL + 2, z, DGREY)       # bottom bar
            elif k == 0:
                g.put(x, GA_WALL + 3, z, SH_D)        # groove between slats
            else:
                c = (SH_L, SH_M, SH)[k - 1]
                g.put(x, GA_WALL + 2, z, SH_D if rail else c)
        for y in (GA_WALL, GA_WALL + 1, GA_WALL + 2):
            for x in (sx0 - 1, sx1 + 1):
                g.put(x, y, z, LGREY)
    return g


# ---- Petrol station ---------------------------------------------------------
GS_X0, GS_SX, GS_SY, GS_H = 112, 146, 160, 132
GS_WALL = 3        # upper wall plane vy
GS_GLASS = 14      # shop glass vy, 11 under the canopy
GS_CANOPY = (32, 43)
GS_STORE_X1 = 117  # shop front lx 0..117 (x 112..229)
GS_PANES = ((26, 45), (50, 69), (74, 93), (98, 117))
GS_POSTS = (9, 83)
GS_PILASTER = (126, 145)

FUEL_SIGN = (9, 30, 44, 69)            # lx 9..30 (x 121..142), z 44..69
ONION = (74, 102, 34, 40)              # x 186..214
GLYPHS = {
    "O": ("###", "#.#", "#.#", "#.#", "###"),
    "N": ("#..#", "##.#", "#.##", "#..#", "#..#"),
    "I": ("#", "#", "#", "#", "#"),
}


def build_gas_station():
    g = red.Grid(GS_SX, GS_SY, GS_H + 4)
    c0, c1 = GS_CANOPY
    # Upper wall; the shop's back wall behind the glass; the east pier.
    box(g, 0, GS_SX - 1, GS_WALL, GS_SY - 1, c1 + 1, GS_H - 1, CREAM)
    box(g, 0, GS_STORE_X1 + 4, GS_GLASS, GS_SY - 1, 0, c1, CREAM)
    box(g, GS_STORE_X1 + 1, GS_PILASTER[0] - 1, GS_WALL, GS_SY - 1, 0, c1,
        lambda x, y, z: GREY if z < 2 else LGREY)

    # Light top band (row 1) and cornice.
    box(g, 0, GS_PILASTER[0] - 1, GS_WALL - 1, GS_WALL - 1, 112, 121, LGREY)
    box(g, 0, GS_SX - 1, 0, GS_WALL - 1, 122, GS_H - 1,
        lambda x, y, z: WHITE if z == GS_H - 1 else (GREY if z == 122 else LGREY))
    roof(g, 0, GS_SX - 1, GS_WALL, GS_SY - 1, GS_H - 1, 13)
    parapet(g, 0, GS_SX - 1, 0, GS_SY - 1, GS_H, 4)
    ac_unit(g, 20, 30, GS_H, 18, 12, 8)
    ac_unit(g, 50, 30, GS_H, 18, 12, 8)
    ac_unit(g, 100, 80, GS_H, 14, 10, 7)
    hatch(g, 70, 120, GS_H)

    # Recessed light panel x 117..216 (lx 5..104), z 46..109, in a light-grey frame.
    px0, px1, pz0, pz1 = 5, 104, 46, 109
    box(g, px0 - 2, px1 + 2, GS_WALL - 1, GS_WALL - 1, pz0 - 2, pz1 + 2, LGREY)
    box(g, px0, px1, GS_WALL - 1, GS_WALL + 1, pz0, pz1, 0)
    box(g, px0, px1, GS_WALL + 2, GS_WALL + 2, pz0, pz1, lambda x, y, z: WHITE if z == pz1 else CREAM)

    # East end: tan pilaster x 238..257, a lit edge on its west side.
    a, b = GS_PILASTER
    box(g, a, b, 1, GS_WALL - 1, 0, 121, lambda x, y, z: WHITE if x == a else stone(x, y, z, 2, a, b))
    box(g, a, b, GS_WALL, GS_SY - 1, 0, 121, CREAM)

    # Canopy: fascia at vy 1, soffit z 32 back to the glass, lights in the soffit.
    box(g, 0, GS_STORE_X1 + 4, 1, GS_GLASS - 1, c0, c1,
        lambda x, y, z: (WHITE if z == c1 else (GREY if z <= c0 + 1 else LGREY)) if y == 1 else
        (LGREY if z == c1 else GREY))
    for x in range(4, GS_STORE_X1, 24):
        box(g, x, x + 12, 5, 8, c0, c0, WHITE)

    # Shop front at vy 14: frosted door glass, a dark glass door, four panes.
    for x in range(0, GS_STORE_X1 + 1):
        for z in range(0, c0):
            if z < 2:
                c = GREY
            elif x <= 7:
                c = P_STREAK if h3(x, z, 0, 3) < 0.35 else SH_L
            elif x <= 13 or z >= c0 - 2:
                c = LGREY
            elif x <= 25:
                c = WHITE if x in (14, 19, 20, 25) else (P_DEEP if z > 4 else DGREY)
            else:
                c = LGREY
                for p0, p1 in GS_PANES:
                    if p0 <= x <= p1:
                        c = pane(x, z, p0, 2)
            g.put(x, GS_GLASS, z, c)
            if c == LGREY or c == WHITE:
                g.put(x, GS_GLASS - 1, z, c)          # mullions stand proud of the glass
    entrances.glass(entrances.indexed(g.data, g.sx, g.sy, PALETTE), 9, GS_GLASS - 1, 18, 32)

    # Canopy posts x 121..124 and 195..198.
    for p in GS_POSTS:
        box(g, p, p + 3, 1, 4, 0, c0 - 1,
            lambda x, y, z: GREY if z < 3 else (WHITE if x == p else LGREY))

    # Fuel brand sign: a box projecting from the panel to vy 1, the drop in relief at vy 0.
    sx0, sx1, sz0, sz1 = FUEL_SIGN
    box(g, sx0, sx1, 1, GS_WALL + 2, sz0, sz1, LGREY)
    for z in range(sz0, sz1 + 1):
        for x in range(sx0, sx1 + 1):
            if z >= sz1 - 1:
                c = WHITE
            elif z <= sz0 + 5:
                c = WHITE if (z in (sz0 + 2, sz0 + 3) and (x - sx0) % 4 in (1, 2) and sx0 + 2 < x < sx1 - 2) \
                    else PINK
            elif x <= sx0 + 1 or x >= sx1 - 1 or z <= sz0 + 7 or z >= sz1 - 3:
                c = SIGN_BLUE
            else:
                c = WHITE
            g.put(x, 1, z, c)
    cx, cz = (sx0 + sx1 + 1) / 2.0, sz0 + 14.5
    for z in range(sz0 + 8, sz1 - 3):
        for x in range(sx0 + 2, sx1 - 1):
            dx, dz = x + 0.5 - cx, z + 0.5 - cz
            # A drop: a circle below, a point above.
            r = 6.0 if dz <= 0 else 6.0 * max(0.0, 1.0 - dz / 9.0)
            d = abs(dx) / max(r, 1e-6) if dz > 0 else math.hypot(dx, dz) / 6.0
            if d <= 1.0:
                inner = math.hypot(dx, dz + 1.0) <= 2.6
                g.put(x, 0, z, SIGN_BLUE if inner else (PINK if d > 0.55 else PINK_L))

    # ONION bar on the fascia.
    ox0, ox1, oz0, oz1 = ONION
    box(g, ox0, ox1, 0, 0, oz0, oz1, PINK)
    x = ox1 - 2 - sum(len(GLYPHS[ch][0]) + 1 for ch in "ONION") + 1
    for ch in "ONION":
        rows = GLYPHS[ch]
        for i, row in enumerate(rows):
            for j, bit in enumerate(row):
                if bit == "#":
                    g.put(x + j, 0, oz1 - 1 - i, WHITE)
        x += len(rows[0]) + 1
    return g


# ---- Fuel pump --------------------------------------------------------------
# Walk-blocked 3x3 tiles (x 128..151 / 168..191, rows 17..19); the art's front
# face spans z 138..160 under a 12 px top face, so the cabinet is shallow and
# stands at the back of a plinth that fills the blocked footprint.
PU_S, PU_H = 24, 30


def build_pump():
    g = red.Grid(PU_S, PU_S, PU_H)
    box(g, 0, PU_S - 1, 0, PU_S - 1, 0, 1,
        lambda x, y, z: GREY if z == 0 else (WHITE if x in (0, PU_S - 1) or y in (0, PU_S - 1) else LGREY))
    # Cabinet under a wider cap, a dark band under the cap's front edge.
    box(g, 3, 20, 3, 13, 2, 21, lambda x, y, z: DGREY if x in (3, 20) else MGREY)
    box(g, 1, 22, 1, 14, 22, 27,
        lambda x, y, z: (DGREY if z == 27 else (DARK if z <= 23 and y == 1 else MGREY)))
    box(g, 5, 18, 2, 2, 4, 20, lambda x, y, z: DGREY if x in (5, 18) or z in (4, 20) else MGREY)
    for lx in (7, 10, 13, 16):
        box(g, lx - 1, lx, 1, 1, 18, 19, YELLOW)
    box(g, 7, 12, 1, 1, 11, 15, lambda x, y, z: BLACK if z in (11, 15) or x in (7, 12) else DARK)
    box(g, 8, 11, 0, 0, 13, 13, YELLOW)                       # price digits
    # Nozzle in a yellow holster on the right, its black hose looping down the left side.
    box(g, 15, 17, 0, 1, 7, 12, lambda x, y, z: YELLOW_D if x == 17 else YELLOW)
    box(g, 16, 16, 0, 0, 9, 13, BLACK)
    for z in range(4, 20):
        g.put(2, 8, z, BLACK)
    for y in range(3, 9):
        g.put(1, y, 4, BLACK)
    box(g, 1, 2, 2, 3, 4, 7, CHAR)
    return g


# ---- Placement ----------------------------------------------------------------
WEST_X0 = -56     # the west block's slab ends on x 38 (tile 4.75)
EAST_X0 = 258     # the east block starts on x 258 (tile 32.2)


def main():
    place("west_city_ribbon_west.vox", WEST_X0, R_SX)
    place("west_city_garage.vox", GA_X0, GA_SX)
    place("west_city_gas_station.vox", GS_X0, GS_SX)
    place("west_city_ribbon_east.vox", EAST_X0, R_SX)
    save(build_ribbon(WEST_X0, (-44, 6), (24.0, 150.0, 8.0), ((50, 40), (20, 90))),
         "west_city_ribbon_west.vox")
    save(build_garage(), "west_city_garage.vox")
    save(build_gas_station(), "west_city_gas_station.vox")
    place("west_city_fuel_pump.vox", 128, PU_S)
    save(build_pump(), "west_city_fuel_pump.vox")
    save(build_ribbon(EAST_X0, (286, 334), (68.0, 150.0, 8.0), ((26, 40), (58, 90))),
         "west_city_ribbon_east.vox")


if __name__ == "__main__":
    main()
