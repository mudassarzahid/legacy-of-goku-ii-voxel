#!/usr/bin/env python3
"""Generate the West City electronics / TV store's furniture (ROM area 4/41) as authored
3D voxel models.

Models written to assets/models/interiors/ (1 voxel = 0.5 px on the long counters, cartons and big TV, 1 elsewhere, sized to the 2D art's
footprint; sizes x * y * z):
  electronics_tv_wall.vox        216x32x80  grey steel shelving along the north wall: three
                                            tiers of CRT TVs on VCR decks (beach picture or
                                            static), the middle 2 x 2 left open for the big TV
  electronics_big_tv.vox          94x58x93  the big widescreen TV in that opening: tan wood
                                            cabinet on a black stand, a live picture on
                                            its screen, a grey control box under the picture
  electronics_cartons.vox         96x88x104 stepped pile of nine taped, labelled cartons
                                            (north-west corner)
  electronics_counter_av.vox      64x250x60 long tan display counter with a still camera, a
                                            camcorder, a VCR with its remote and a player
  electronics_counter_pc.vox      64x250x67 the same counter with three desktop computers
                                            (monitor, keyboard, mouse) and a purple handheld
  electronics_counter_till.vox    80x32x34  shop counter with a cash register, a brass desk
                                            bell, a receipt printer with a green display and
                                            a calculator; open shelves on the clerk's side
  electronics_game_table.vox      64x64x32  display table: six game boxes, six standing
                                            cartridges and a centre divider
  electronics_tall_shelf.vox      16x64x48  tall tan display cabinet against the east wall,
                                            open shelves of boxed goods, radios and portable
                                            TVs facing the room
  electronics_tall_shelf_low.vox  16x80x48  the same cabinet with a low cupboard at its north
                                            end (fills the gap to the cabinet north of it)

Axes as every .vox here: x east, y north (y = 0 is the front, facing the default
camera), z up; the pivot is the bottom-face centre. Colours are the shop's own 2D
palette (tan wood 222,197,180 .. 98,74,65, steel greys, sky/sea/sand screen colours);
every face is tinted by a fixed top-front-left light, screens and LEDs are left bright.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from home_shapes import ball, cylinder, rounded as bevel
from make_deli_furniture import counter_body, streak
from voxlib import RgbGrid, h3, write_vox

# ---------------------------------------------------------------------------
# Palette (sampled from the room's tiles)
# ---------------------------------------------------------------------------
TAN_HI = (222, 197, 180)
TAN_LT = (205, 172, 148)
TAN = (164, 131, 106)
TAN_MID = (131, 106, 82)
TAN_DK = (98, 74, 65)
WHITE = (246, 238, 230)
G1 = (222, 222, 222)
G2 = (189, 189, 189)
G3 = (156, 156, 156)
G4 = (123, 123, 123)
G5 = (90, 90, 90)
G6 = (65, 65, 65)
BLACK = (41, 41, 41)
INK = (24, 24, 28)

# Screen colours (glowing: never relit)
SKY_DEEP = (24, 139, 255)
SKY = (32, 164, 230)
SKY_MID = (90, 172, 255)
SKY_LT = (123, 189, 230)
SKY_PALE = (172, 213, 230)
CLOUD = (246, 246, 250)
CLOUD_SH = (205, 222, 238)
SEA = (32, 98, 205)
SEA_DK = (32, 98, 172)
SEA_FOAM = (123, 213, 230)
SAND = (255, 205, 148)
SAND_LT = (255, 222, 180)
LED_RED = (255, 64, 48)
LED_GREEN = (90, 255, 90)
LCD_GREEN = (150, 230, 90)
LCD_DARK = (40, 120, 40)
DESK_BLUE = (40, 110, 240)
DESK_WIN = (190, 225, 255)

GLOW = {SKY_DEEP, SKY, SKY_MID, SKY_LT, SKY_PALE, CLOUD, CLOUD_SH, SEA, SEA_DK, SEA_FOAM,
        SAND, SAND_LT, LED_RED, LED_GREEN, LCD_GREEN, LCD_DARK, DESK_BLUE, DESK_WIN}


def Grid(sx, sy, sz):
    return RgbGrid(sx, sy, sz, glow=GLOW)


def cyl_x(g, x0, x1, cy, cz, r, paint):
    """A cylinder along x (lens barrels, paper rolls)."""
    for x in range(x0, x1 + 1):
        for y in range(int(cy - r - 1), int(cy + r + 2)):
            for z in range(int(cz - r - 1), int(cz + r + 2)):
                dy, dz = y + 0.5 - cy, z + 0.5 - cz
                if dy * dy + dz * dz <= r * r:
                    g.set(x, y, z, paint(x, y, z, dy, dz) if callable(paint) else paint)


def cyl_y(g, y0, y1, cx, cz, r, paint):
    """A cylinder along y (a lens pointing south)."""
    for y in range(y0, y1 + 1):
        for x in range(int(cx - r - 1), int(cx + r + 2)):
            for z in range(int(cz - r - 1), int(cz + r + 2)):
                dx, dz = x + 0.5 - cx, z + 0.5 - cz
                if dx * dx + dz * dz <= r * r:
                    g.set(x, y, z, paint(x, y, z, dx, dz) if callable(paint) else paint)


# ---------------------------------------------------------------------------
# Screens (procedural: a beach under a clouded sky, as the shop's TVs show; portable sets)
# ---------------------------------------------------------------------------
def beach_picture(w, h, seed=0):
    """Rows top to bottom of RGB: sky gradient with a cloud, the sea, the sand."""
    sea_top = int(round(h * 0.6))
    sand_top = int(round(h * 0.8))
    cx, cy = w * (0.28 + 0.1 * h3(seed, 1, 2)), h * 0.28
    rx, ry = max(2.0, w * 0.24), max(1.2, h * 0.16)
    rows = []
    for v in range(h):
        row = []
        for u in range(w):
            if v >= sand_top:
                c = SAND_LT if (v == sand_top and h3(u, v, seed) > 0.6) else SAND
            elif v >= sea_top:
                c = SEA_FOAM if (v == sea_top and h3(u, v, seed + 3) > 0.7) else (SEA if v == sea_top else SEA_DK)
                if v > sea_top and h3(u, v, seed + 5) > 0.85:
                    c = SEA_FOAM
            else:
                t = v / max(1, sea_top - 1)
                c = SKY_DEEP if t < 0.25 else SKY if t < 0.5 else SKY_MID if t < 0.8 else SKY_LT
                du, dv = (u + 0.5 - cx) / rx, (v + 0.5 - cy) / ry
                d = du * du + dv * dv
                if d <= 1.0:
                    c = CLOUD if dv < 0.3 else CLOUD_SH
                elif d <= 1.6:
                    c = SKY_PALE
            row.append(c)
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# The TV wall: 9 columns x 3 tiers of 24 px cubbies (216 x 32 x 80)
# ---------------------------------------------------------------------------
TV_COLS, TV_TIERS = 9, 3
BIG_TV_CELLS = {(2, 0), (3, 0), (2, 1), (3, 1)}  # (column, tier from the bottom)


def vcr_deck(g, x0, x1, y0, y1, z0, z1, seed):
    """A grey VCR: front slot, a green LED and a row of buttons."""
    g.box(x0, x1, y0, y1, z0, z1, G4)
    g.box(x0, x1, y0, y1, z1, z1, G3)
    g.box(x0, x1, y0, y0, z0, z1, G3)
    g.box(x0 + 3, x1 - 4, y0, y0, z1 - 2, z1 - 1, BLACK)       # cassette door
    g.box(x0 + 4, x1 - 5, y0, y0, z1 - 1, z1 - 1, G5)
    g.set(x1 - 2, y0, z1 - 1, LED_GREEN if h3(seed, 0, 1) > 0.3 else LED_RED)
    for x in range(x0 + 3, x1 - 3, 2):
        g.set(x, y0, z0 + 1, G2)


def crt_tv(g, x0, x1, y0, z0, z1, depth=20):
    """A CRT set facing south: grey housing with rounded top corners, black bezel, a
    recessed glowing screen, a tapered tube behind."""
    front = 11
    g.box(x0, x1, y0, y0 + front, z0, z1, G3)
    g.box(x0 + 3, x1 - 3, y0 + front + 1, y0 + depth - 1, z0 + 1, z1 - 3, G4)
    g.box(x0 + 5, x1 - 5, y0 + depth - 3, y0 + depth - 1, z0 + 2, z1 - 5, G5)
    # rounded top corners and a lit top edge
    for y in range(y0, y0 + front + 1):
        g.set(x0, y, z1, None)
        g.set(x1, y, z1, None)
        g.set(x0, y, z1 - 1, G4)
        g.set(x1, y, z1 - 1, G4)
    g.box(x0 + 1, x1 - 1, y0, y0, z1, z1, G2)
    # vents on top
    for x in range(x0 + 4, x1 - 3, 2):
        g.set(x, y0 + 6, z1, G5)
        g.set(x, y0 + 7, z1, G5)
    # The picture is hung 0.3 px in front of this dark backing.
    g.box(x0 + 2, x1 - 2, y0, y0, z0 + 1, z1 - 1, BLACK)
    g.erase(x0 + 3, x1 - 3, y0, y0, z0 + 2, z1 - 2)
    g.box(x0 + 3, x1 - 3, y0 + 1, y0 + 1, z0 + 2, z1 - 2, INK)
    g.set(x1 - 2, y0, z0 + 1, LED_RED)
    g.set(x1 - 4, y0, z0 + 1, G2)


def build_tv_wall():
    W, D, H = 216, 32, 80
    g = Grid(W, D, H)

    # back panel, plinth, top cap
    g.box(0, W - 1, D - 2, D - 1, 0, H - 1, G6)
    g.box(0, W - 1, 0, D - 3, 0, 1, G5)
    g.box(0, W - 1, 0, 0, 0, 1, BLACK)
    g.box(0, W - 1, 0, D - 1, 72, H - 1, G4)
    g.box(0, W - 1, 0, D - 1, H - 1, H - 1, G3)
    for b in range(1, TV_COLS):
        g.box(24 * b - 1, 24 * b, 0, D - 1, H - 1, H - 1, G4)
    g.box(0, W - 1, D - 3, D - 1, H - 1, H - 1, G4)
    g.box(0, W - 1, 0, 0, 73, H - 2, G4)
    g.box(0, W - 1, 0, 0, H - 2, H - 2, G2)
    for x in range(3, W - 3, 6):
        g.set(x, 0, 75, G5)
    # tier boards
    for k in (1, 2):
        z = 24 * k
        g.box(0, W - 1, 0, D - 3, z - 1, z, G3)
        g.box(0, W - 1, 0, 0, z - 1, z, G2)
    # uprights between cubbies, with bolt heads
    for b in range(TV_COLS + 1):
        xa, xb = max(0, 24 * b - 2), min(W - 1, 24 * b + 1)
        g.box(xa, xb, 0, D - 3, 0, 72, G4)
        g.box(xa, xb, 0, 0, 0, 72, G3)
        for z in range(5, 72, 8):
            g.set((xa + xb) // 2, 0, z, G5)
    # rounded top corners of every cubby opening
    for c in range(TV_COLS):
        for k in range(TV_TIERS):
            top = 24 * k + 22
            xl, xr = 24 * c + 2, 24 * c + 21
            for y in range(0, D - 2):
                g.set(xl, y, top, G4)
                g.set(xr, y, top, G4)
            g.set(xl, 0, top, G3)
            g.set(xr, 0, top, G3)
    # the opening for the big TV: no board or upright inside it
    g.erase(48, 95, 0, D - 3, 0, 46)
    # contents
    for c in range(TV_COLS):
        for k in range(TV_TIERS):
            if (c, k) in BIG_TV_CELLS:
                continue
            x0, z0 = 24 * c, 24 * k
            seed = c * 7 + k
            vcr_deck(g, x0 + 3, x0 + 20, 3, 24, z0 + 1, z0 + 6, seed)
            crt_tv(g, x0 + 2, x0 + 21, 1, z0 + 7, z0 + 21)
    for side in (0, W - 1):
        for z in range(0, 72, 24):
            g.box(side, side, 3, 28, z + 2, z + 21, G3)
            g.box(side, side, 4, 27, z + 3, z + 20, G4)
            for k in range(7, 18, 3):
                g.box(side, side, 10, 23, z + k, z + k, G5)
            for y in (5, 26):
                g.set(side, y, z + 4, G2)
                g.set(side, y, z + 19, G2)
    for x in range(5, W, 24):
        for k in range(0, 15, 3):
            g.box(x + k, x + k, 19, 26, 79, 79, G4)
        g.box(x - 2, x + 15, 31, 31, 3, 71, G5)
        for z in range(7, 72, 24):
            g.box(x, x + 12, 31, 31, z, z + 1, BLACK)
    return g.done()


def build_big_tv():
    # Clear the surrounding boards by half a pixel on each side.
    g = Grid(94, 58, 93)
    rounded(g, 0, 93, 1, 57, 0, 3, 3, TAN_DK)
    rounded(g, 2, 91, 2, 56, 4, 17, 3, BLACK)
    g.box(3, 90, 2, 2, 16, 17, G6)
    for x in (6, 55):
        g.box(x, x + 32, 1, 1, 6, 14, INK)
        for z in range(7, 15, 2):
            g.box(x, x + 32, 1, 1, z, z, BLACK)
    rounded(g, 0, 93, 1, 56, 18, 91, 2, TAN_MID)
    rounded(g, 1, 92, 2, 55, 92, 92, 2, TAN)
    g.box(1, 92, 1, 1, 90, 91, TAN_LT)
    g.box(1, 92, 1, 1, 18, 19, TAN_DK)
    g.box(3, 90, 1, 1, 30, 81, TAN_DK)
    g.erase(5, 88, 1, 3, 32, 79)
    g.box(5, 88, 4, 4, 32, 79, INK)
    for x in (0, 93):
        for y in range(32, 53, 3):
            g.box(x, x, y, y, 34, 75, TAN_DK)
    for x in (11, 72):
        for y in range(30, 50, 3):
            g.box(x, x + 10, y, y, 92, 92, TAN_MID)
    g.box(9, 84, 56, 57, 23, 80, G6)
    g.box(14, 33, 57, 57, 30, 39, BLACK)
    for x, color in ((18, G2), (24, LED_RED), (30, TAN_LT)):
        cyl_y(g, 57, 57, x, 35, 2, color)
        cyl_y(g, 57, 57, x, 35, 1, INK)
    for x in range(13, 81, 3):
        g.box(x, x, 57, 57, 60, 76, BLACK)
    g.box(38, 55, 1, 2, 15, 21, TAN_DK)
    g.box(35, 58, 0, 1, 22, 28, G4)
    g.box(36, 57, 0, 0, 28, 28, G3)
    for x in (37, 42, 48, 53):
        g.box(x, x + 2, 0, 0, 24, 25, BLACK)
    return g.done()


# ---------------------------------------------------------------------------
# The two orientations of the tape distinguish the ends from the printed sides.
def carton(g, x, front, back, bottom, top, lengthwise=False):
    a, b = 2 * x + 1, 2 * x + 30
    f, r = 2 * front + 1, 2 * back - 1
    low, lid = 2 * bottom, 2 * top - 1
    fold = f + 7

    def paper(u, v, z):
        edge = min(u - a, b - u, v - f, r - v)
        if z == low:
            return TAN_MID
        if z == lid - 1:
            return TAN if not edge else TAN_LT
        if z == lid - 2 or u == a + 1 and v == f:
            return TAN_LT
        if edge == 0 and min(u - a, b - u) == min(v - f, r - v):
            return TAN_LT
        return TAN

    bevel(g, a, b, f, r, low, lid - 1, 2, paper)
    # The far flap supports the next carton behind the raised tape.
    if not lengthwise:
        g.box(a + 1, b - 1, fold + 6, r - 1, lid, lid, TAN_LT)
    # A thin raised seal, split over the join between the flaps.
    for i in range(7):
        c = TAN_LT if i == 3 else WHITE if i == 1 else TAN_HI
        end = TAN if i == 3 else TAN_LT
        if lengthwise:
            u = a + 11 + i
            g.box(u, u, f, r, lid, lid, c)
            for v in (f - 1, r + 1):
                g.box(u, u, v, v, lid - 15 + i % 2, lid - 1, end)
        else:
            v = fold + i - 3
            g.box(a, b, v, v, lid, lid, c)
            for u in (a - 1, b + 1):
                g.box(u, u, v, v, max(low + 2, lid - 13), lid - 1, end)

    # The label folds over the tape, yellow along two edges.
    for u in range(11):
        for v in range(6):
            c = (239, 230, 10) if v >= 4 or u < 3 else (205, 246, 246)
            if lengthwise:
                g.set(a + 13 + u, f + 3 + v, lid, c)
            else:
                g.set(a + 19 + v, f + 3 + u, lid, c)
    if not lengthwise and top - bottom >= 16:
        marks = (((3, 5), (7, 13), (15, 17), (21, 24)), ((3, 5), (7, 13), (15, 21)), ((13, 15), (17, 23)))
        for i, groups in enumerate(marks):
            z = low + 6 + (2 - i) * 4
            for start, end in groups:
                g.box(a + start, a + end, f, f, z, z + 1, (90, 62, 53))


def build_cartons():
    """Nine visible lids, stepped back so the cartons below support the full stack."""
    g = Grid(96, 88, 104)
    carton(g, 0, 0, 8, 0, 16, True)
    carton(g, 0, 8, 40, 0, 16)
    carton(g, 0, 16, 40, 16, 24)
    carton(g, 0, 24, 34, 24, 40)
    carton(g, 16, 16, 43, 0, 18)
    carton(g, 16, 23, 42, 18, 34)
    carton(g, 16, 30, 38, 34, 52, True)
    carton(g, 32, 24, 43, 0, 16)
    carton(g, 32, 32, 40, 16, 32, True)
    return g.done()


# ---------------------------------------------------------------------------
# Long tan display counters (32 x 128 x 16 and 80 x 32 x 16) and their goods
# ---------------------------------------------------------------------------
# Flat profiles on the older electronics use a radius in the XY plane only.


def rounded(g, x0, x1, y0, y1, z0, z1, radius, color):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            dx = max(0, x0 + radius - x, x - x1 + radius)
            dy = max(0, y0 + radius - y, y - y1 + radius)
            if dx * dx + dy * dy <= (radius + 0.3) ** 2:
                g.box(x, x, y, y, z0, z1, color)


def display_counter(height):
    # Recess the kick and panels, leaving a continuous bullnose around the top.
    g = Grid(64, 250, height)
    g.box(4, 59, 4, 245, 0, 4, TAN_DK)
    g.box(2, 61, 2, 247, 4, 27, TAN_MID)
    for x in (1, 61):
        for y in range(5, 245, 40):
            g.box(x, x + 1, y, y + 37, 6, 25, TAN)
            g.box(x, x + 1, y, y + 37, 25, 25, TAN_LT)
            for k in (y + 3, y + 34):
                g.box(x - 1, x + 2, k, k + 1, 18, 19, TAN_DK)
    for y in (1, 248):
        for x in (4, 33):
            g.box(x, x + 26, y, y, 6, 25, TAN)
            g.box(x + 2, x + 24, y, y, 8, 23, TAN_MID)
            g.box(x + 3, x + 23, y, y, 9, 22, TAN)
    rounded(g, 0, 63, 0, 249, 27, 30, 2, TAN)
    rounded(g, 0, 63, 0, 249, 30, 30, 2, TAN_HI)
    rounded(g, 1, 62, 1, 248, 31, 31, 2, TAN_LT)
    rounded(g, 5, 58, 5, 244, 31, 31, 2, TAN_HI)
    rounded(g, 7, 56, 7, 242, 31, 31, 2, TAN_LT)
    return g


def camera(g):
    # High central finder, left-hand grip and a long silver-ringed objective.
    rounded(g, 16, 36, 225, 235, 32, 44, 2, BLACK)
    rounded(g, 16, 23, 221, 234, 32, 43, 3, G6)
    rounded(g, 17, 22, 222, 233, 44, 44, 2, G4)
    rounded(g, 18, 21, 223, 226, 45, 45, 1, G2)
    for z in (34, 37, 40):
        g.box(16, 22, 221, 222, z, z, G5)
    # The lens points diagonally down the aisle. Turn the barrel and
    # its inset glass together, including the thin specular crescent.
    for x in range(28, 48):
        for y in range(216, 236):
            u = (x - 30) * 0.83 - (y - 230) * 0.56
            v = (x - 30) * 0.56 + (y - 230) * 0.83
            if not 0 <= u < 16:
                continue
            for z in range(32, 44):
                r = math.hypot(v, z - 37.5)
                if r > (6 if u < 8 or u > 12 else 5.3):
                    continue
                color = G6 if int(u) in (2, 4, 6, 10, 11) else BLACK
                if 12 <= u < 14:
                    color = G4
                if u >= 14 and r < 4.5:
                    color = G2 if v < -1 else G4 if z >= 38 else G6
                    if r < 2:
                        color = INK
                    if -3 < v < -1 and z in (38, 39):
                        color = G1
                g.set(x, y, z, color)
    g.box(21, 30, 227, 234, 45, 47, G6)
    cyl_x(g, 20, 30, 231, 47, 3, BLACK)
    cyl_x(g, 19, 20, 231, 47, 3.5, G5)
    cyl_x(g, 19, 19, 231, 47, 2, INK)
    g.box(23, 28, 230, 231, 50, 50, G3)
    g.box(24, 33, 235, 235, 35, 41, G4)
    g.box(25, 32, 235, 235, 36, 40, INK)
    g.set(21, 235, 41, LED_RED)


def camcorder(g):
    rounded(g, 9, 45, 183, 196, 32, 44, 3, G3)
    rounded(g, 10, 43, 184, 195, 45, 45, 2, G2)
    rounded(g, 6, 12, 184, 194, 33, 41, 2, G6)
    g.box(14, 33, 182, 183, 33, 42, G5)
    g.box(15, 32, 181, 182, 34, 41, G3)
    g.box(16, 31, 181, 181, 41, 41, G1)
    g.box(18, 27, 181, 181, 36, 38, G4)
    g.box(35, 42, 182, 183, 35, 39, G2)
    for x in (36, 39, 42):
        g.box(x, x + 1, 181, 181, 36, 37, G6)
    for x in (21, 38):
        g.box(x, x + 3, 187, 191, 46, 50, BLACK)
    rounded(g, 20, 42, 187, 192, 51, 53, 2, G6)
    g.box(23, 40, 188, 189, 53, 53, G5)
    cyl_x(g, 36, 51, 194, 48, 2.5, BLACK)
    cyl_x(g, 48, 52, 194, 48, 2, G4)
    for x in range(43, 56):
        cyl_x(g, x, x, 189, 38, 5 if 46 <= x <= 51 else 6,
              G6 if x in (46, 49, 52, 55) else G4 if x < 52 else BLACK)
    cyl_x(g, 55, 55, 189, 38, 4.3, (62, 89, 113))
    cyl_x(g, 55, 55, 189, 38, 3, INK)
    g.box(55, 55, 187, 188, 39, 40, G1)
    g.box(13, 39, 196, 197, 35, 39, BLACK)
    g.box(32, 37, 186, 190, 46, 46, G5)
    g.box(16, 36, 198, 198, 36, 38, G6)
    g.box(14, 16, 188, 190, 46, 46, LED_RED)


def remote(g):
    # Rotate the whole shell and its keypad across the deck.
    for x in range(15, 49):
        for y in range(130, 155):
            u = round((x - 32) * 0.894 + (y - 142) * 0.447)
            v = round((y - 142) * 0.894 - (x - 32) * 0.447)
            if abs(u) > 11 or abs(v) > 3 or abs(u) + abs(v) > 13:
                continue
            g.box(x, x, y, y, 42, 43, G6)
            g.set(x, y, 44, G1 if u < 11 else BLACK)
            if -10 <= u <= -8 and abs(v) <= 1:
                g.set(x, y, 45, LED_RED)
            if -6 <= u <= 9 and (u + 6) % 4 < 2 and abs(v) in (1, 2):
                g.set(x, y, 45, G4 if u < 6 else G3)


def recorder(g):
    for x in (18, 43):
        for y in (128, 158):
            g.box(x, x + 2, y, y + 2, 32, 32, BLACK)
    rounded(g, 16, 47, 125, 162, 33, 40, 1, G4)
    rounded(g, 16, 47, 125, 162, 41, 41, 2, G3)
    g.box(17, 46, 124, 124, 34, 40, G3)
    g.box(18, 45, 123, 123, 40, 40, G2)
    g.box(19, 38, 124, 124, 36, 39, BLACK)
    g.box(20, 37, 124, 124, 37, 38, G5)
    for x in range(22, 39, 3):
        g.box(x, x + 1, 123, 123, 34, 35, G6)
    cyl_y(g, 122, 124, 43, 37, 2.2, G5)
    g.set(40, 123, 35, LED_GREEN)
    for x in (19, 22, 25, 36, 39, 42):
        g.box(x, x, 154, 159, 41, 41, G4)
        g.box(x, x + 1, 162, 162, 35, 36, BLACK)
    for y in range(144, 160, 3):
        for x in (16, 47):
            g.box(x, x, y, y, 35, 38, G5)
    remote(g)


def player(g):
    # Dark base, silver deck with a hinged lid and a bank of side controls.
    rounded(g, 16, 41, 45, 75, 32, 42, 2, G6)
    rounded(g, 16, 44, 45, 75, 42, 49, 2, G4)
    rounded(g, 16, 44, 46, 75, 50, 56, 2, G3)
    g.box(17, 41, 45, 45, 50, 51, G5)
    g.box(18, 40, 44, 44, 52, 53, G2)
    g.box(18, 40, 45, 45, 52, 53, G3)
    g.box(18, 39, 45, 45, 37, 39, BLACK)
    g.box(19, 38, 45, 45, 38, 38, G6)
    for x in range(19, 41, 4):
        g.box(x, x + 1, 44, 44, 44, 46, G5)
    for y in range(48, 73, 4):
        g.box(44, 45, y, y + 1, 46, 49, G5)
        g.box(16, 16, y, y, 35, 40, G6)
    g.box(19, 39, 50, 70, 57, 57, G1)
    rounded(g, 20, 38, 51, 69, 58, 58, 2, G2)
    rounded(g, 22, 36, 53, 67, 59, 59, 2, G1)
    rounded(g, 25, 34, 57, 63, 59, 59, 2, G3)
    g.box(27, 32, 59, 61, 59, 59, WHITE)
    cyl_x(g, 17, 40, 73, 58, 2, G4)
    g.box(19, 36, 75, 75, 44, 48, G6)
    for x in (21, 26, 31):
        g.box(x, x + 2, 76, 76, 45, 47, G2)


def build_counter_av():
    g = display_counter(60)
    camera(g)
    camcorder(g)
    recorder(g)
    player(g)
    return g.done()


def desktop_pc(g, y):
    # The drive unit sits behind the tube, leaving the keyboard along the east edge.
    rounded(g, 7, 42, y + 26, y + 55, 32, 42, 2, G2)
    rounded(g, 7, 42, y + 26, y + 55, 43, 43, 2, G1)
    g.box(8, 41, y + 54, y + 54, 43, 43, WHITE)
    g.box(8, 41, y + 26, y + 26, 40, 41, G3)
    for x in range(12, 39, 3):
        g.box(x, x, y + 39, y + 44, 43, 43, G3)
        g.box(x, x, y + 55, y + 55, 34, 39, G4)
    for k in (36, 40):
        g.box(42, 43, y + 35, y + 50, k - 1, k + 1, G1)
        g.box(43, 43, y + 37, y + 48, k, k, G5)
        g.set(43, y + 49, k, LED_GREEN)
    keyboard(g, y)
    y -= 9
    # Tilt base and flared CRT housing.
    rounded(g, 16, 40, y + 3, y + 21, 32, 34, 4, G3)
    rounded(g, 18, 38, y + 5, y + 20, 35, 37, 5, G2)
    for x in range(13, 30):
        inset = (29 - x) // 2
        g.box(x, x, y + inset, y + 26 - inset, 38 + inset, 65 - inset, G1)
        g.box(x, x, y + inset, y + inset, 39 + inset, 64 - inset, G2)
        if x % 2:
            g.box(x, x, y + 9, y + 20, 65 - inset, 65 - inset, G3)
    g.box(13, 13, y + 10, y + 18, 48, 54, G4)
    for x in range(30, 43):
        bevel = int(x in (30, 42))
        g.box(x, x, y - 1 + bevel, y + 27 - bevel, 38 + bevel, 66 - bevel, WHITE)
        g.box(x, x, y - 1 + bevel, y - 1 + bevel, 40, 63, G2)
    for x in (33, 35, 37, 39):
        g.box(x, x, y - 1, y - 1, 44, 53, G3)
    g.box(30, 30, y, y + 26, 39, 65, G3)
    for k in range(4, 25, 3):
        g.box(32, 36, y + k, y + k, 66, 66, G2)
    g.erase(40, 42, y + 2, y + 26, 44, 63)
    g.box(39, 39, y + 2, y + 26, 44, 63, G5)
    rounded_screen(g, y)
    for k in (4, 7, 10, 13):
        g.box(43, 43, y + k, y + k + 1, 41, 41, G3)
    cyl_x(g, 43, 43, y + 24, 41, 1.6, G4)
    g.set(43, y + 20, 41, LED_GREEN)
    # A cable descends at the neck and turns into the rear of the drive unit.
    g.box(5, 13, y + 14, y + 15, 50, 51, G4)
    g.box(5, 6, y + 14, y + 15, 33, 50, G4)
    g.box(5, 6, y + 15, y + 39, 32, 33, G4)


def rounded_screen(g, y):
    for k in range(-11, 12):
        corner = max(0, abs(k) - 9)
        x = 40 if corner else 41
        g.box(40, x, y + 14 + k, y + 14 + k, 45 + corner, 62 - corner, DESK_BLUE)
    g.box(41, 41, y + 6, y + 20, 50, 60, DESK_WIN)
    g.box(41, 41, y + 6, y + 20, 59, 59, SEA_DK)
    for k in (52, 54, 56):
        g.box(41, 41, y + 8, y + 14, k, k, SKY_MID)
    g.box(41, 41, y + 22, y + 23, 55, 56, CLOUD)


def keyboard(g, y):
    rounded(g, 46, 57, y + 5, y + 36, 32, 33, 2, G2)
    for row in range(5):
        x = 47 + 2 * row
        for k in range(14):
            if row == 4 and 3 <= k <= 8:
                continue
            v = y + 7 + k * 2
            g.box(x, x, v, v, 34, 35, G3 if k >= 11 or row == 0 else G1)
    g.box(55, 55, y + 13, y + 23, 34, 35, WHITE)
    g.box(43, 46, y + 29, y + 29, 32, 32, G4)
    rounded(g, 48, 56, y + 42, y + 48, 32, 34, 3, G1)
    rounded(g, 49, 55, y + 43, y + 47, 35, 35, 2, WHITE)
    g.box(48, 52, y + 45, y + 45, 35, 35, G3)
    g.box(49, 50, y + 45, y + 45, 36, 36, G5)
    g.box(43, 48, y + 45, y + 45, 32, 32, G4)


def handheld(g):
    plum, violet, lilac, shine = (79, 24, 141), (148, 50, 230), (191, 108, 255), (230, 188, 255)
    rounded(g, 20, 39, 13, 41, 32, 33, 5, plum)
    rounded(g, 20, 39, 13, 41, 34, 36, 5, violet)
    rounded(g, 21, 38, 14, 40, 37, 37, 5, lilac)
    rounded(g, 22, 38, 15, 40, 37, 37, 4, violet)
    rounded(g, 22, 36, 25, 37, 37, 37, 2, INK)
    g.box(24, 34, 27, 35, 37, 37, (57, 55, 74))
    for k in range(5):
        g.box(25 + k, 26 + k, 29 + k, 30 + k, 37, 37, G3)
    g.box(23, 28, 20, 21, 38, 38, plum)
    g.box(25, 26, 18, 23, 38, 38, plum)
    for x, y in ((32, 20), (35, 22)):
        g.box(x, x + 1, y, y + 1, 38, 38, shine)
        g.set(x, y, 38, lilac)
    for x in (28, 31):
        g.box(x, x + 1, 17, 17, 38, 38, plum)
    for y in range(26, 34, 2):
        g.set(38, y, 37, shine)
    g.box(26, 33, 41, 41, 34, 35, BLACK)


def build_counter_pc():
    g = display_counter(67)
    for y in (190, 126, 62):
        desktop_pc(g, y)
    handheld(g)
    return g.done()


def keypad(g):
    bevel(g, 16, 47, 15, 41, 32, 38, 2, lambda x, y, z:
          INK if z in (32, 36) else BLACK if z < 38 or y == 41 else G6)
    bevel(g, 20, 43, 18, 38, 38, 40, 2, G3)
    for x in range(22, 42, 4):
        for y in range(21, 33, 4):
            bevel(g, x, x+2, y, y+2, 41, 43, 1, G1 if (x+y)%3 else WHITE)
    g.box(22, 41, 33, 37, 41, 41, G5)
    g.box(24, 39, 34, 36, 41, 41, G3)
    cyl_x(g, 22, 41, 17, 40, 3.4, lambda x, y, z, u, v: WHITE if v > .2 else G2)
    for x in (17, 42):
        bevel(g, x, x+4, 14, 21, 36, 43, 2, BLACK)


def desk_bell(g):
    brass = ((158, 85, 32), (206, 126, 54), (239, 167, 63), (255, 224, 120))
    cylinder(g, 87, 19, 8, 32, 33, brass[0])
    cylinder(g, 87, 19, 7, 34, 34, brass[2])
    cylinder(g, 87, 19, lambda z: math.sqrt(52-(z-34)**2), 35, 41,
             lambda x, y, z: brass[3 if x in (83, 84) and z >= 37 else 2 if x < 87 else 1 if x < 91 else 0])
    cylinder(g, 87, 19, 1.5, 41, 44, brass[0])
    cylinder(g, 87, 19, 3, 45, 46, lambda x, y, z: brass[2] if z == 46 else brass[1])


def checkout(g):
    bevel(g, 96, 125, 31, 57, 32, 42, 2, lambda x, y, z:
          G3 if z in (32, 40) else WHITE if x == 97 or z == 42 else G2)
    bevel(g, 98, 123, 58, 60, 33, 39, 1, G3)
    g.box(100, 121, 61, 61, 34, 38, G1)
    g.box(106, 115, 62, 63, 35, 36, G5)
    bevel(g, 96, 125, 32, 43, 42, 58, 3, lambda x, y, z:
          G1 if z >= 56 else WHITE if x < 98 else G2 if x < 124 else G3)
    for y in range(44, 58):
        h = 55-(y-44)*7//9
        g.box(97, 124, y, y, 42, h, G3 if y%3 else G4)
        if y%3 == 2:
            for x in range(99, 123, 4):
                g.box(x, x+2, y, y+1, h-1, h+1, G1 if x < 119 else G2)
    g.box(98, 123, 32, 32, 45, 45, G3)
    for y in (35, 38, 41):
        g.box(96, 96, y, y, 47, 54, G4)
    g.box(99, 109, 37, 39, 58, 58, G5)
    for z in range(59, 68):
        y = 38+(z-59)//4
        g.box(100, 108, y, y+1, z, z, WHITE if z%3 or z == 67 else G1)
    bevel(g, 112, 125, 36, 43, 58, 65, 2, G2)
    g.box(114, 123, 43, 43, 60, 63, LCD_DARK)
    for x in (116, 119, 122):
        g.box(x, x+1, 44, 44, 61, 62, LCD_GREEN)


def build_counter_till():
    g = Grid(160, 64, 68)
    counter_body(g, 2)
    keypad(g)
    desk_bell(g)
    checkout(g)
    # The small white slip has the same marks as those beside the deli tills.
    g.box(128, 143, 15, 26, 32, 33, lambda x, y, z: G3 if y >= 25 else WHITE if z == 33 else G2)
    for x, y, w in ((130, 22, 1), (135, 22, 4), (132, 18, 4), (140, 18, 1)):
        g.box(x, x+w, y, y+1, 33, 33, G2)
    return g.done()


def cover_art(i, x, y):
    """Six abstract jackets, each with its own colour blocks and spine."""
    red, gold, sky = (240, 13, 6), (255, 195, 0), (89, 169, 255)
    if i == 0:
        return (255, 133, 16) if x in (6, 7) or abs(y-10) < 2 and 3 < x < 8 else (
            G2 if x < 4 and 6 < y < 9 else red)
    if i == 1:
        return gold if y < 3 or x == 10 else red if x > 6 and y > x-5 else TAN_MID if x < 6 else G4
    if i == 2:
        return (255, 132, 0) if x == 8 else sky if y > 11 else G5 if abs(x-y) < 3 else G1
    if i == 3:
        return (0, 187, 190) if x < 3 or y < 2 else gold if x == 4 or y > 15 else (
            (36, 216, 79) if abs(x-7) < 2 and y < 11 else (0, 53, 109))
    if i == 4:
        return (223, 240, 31) if x < 3 or y > 15 else red if x > 9 or x == 4 and y < 9 else (
            (106, 138, 0) if (x+y)//4%2 else (66, 104, 0))
    return (143, 13, 215) if y < 4 else red if abs(x-6)+abs(y-10) < 6 else (
        gold if x < 4 else (44, 68, 160) if x+y < 21 else (93, 0, 81))


def game_case(g, x, y, i):
    bevel(g, x, x+15, y, y+21, 32, 38, 2, lambda a, b, z:
          G5 if a == x else INK if z == 35 else BLACK)
    g.box(x+3, x+13, y+1, y+19, 38, 38, lambda a, b, z: cover_art(i, a-x-3, b-y-1))
    g.box(x+1, x+2, y+2, y+19, 38, 38, G4)
    for h in (33, 36):
        g.box(x+6, x+9, y, y, h, h, G6)


def cartridge(g, x, y, sign):
    """The two banks stand back to back with their labels facing out."""
    bevel(g, x-4, x+4, y-6, y+6, 32, 34, 1, TAN)
    for k in range(13):
        w = 6-max(0, k-9)
        g.box(x-2, x+2, y-w, y+w, 34+k, 34+k,
              lambda a, b, z: WHITE if (a == x-2 or k == 12) and sign < 0 else G2 if a > x or sign > 0 else G1)
    g.box(x+2*sign, x+2*sign, y-4, y+4, 36, 42, G3)
    g.box(x+2*sign, x+2*sign, y-3, y+3, 37, 41, G1)
    for k in (-2, 0, 2):
        g.box(x-2*sign, x-2*sign, y+k, y+k, 37, 42, G3)


def build_game_table():
    g = Grid(128, 128, 64)
    for x in (11, 116):
        for y in (8, 119):
            bevel(g, x-3, x+3, y-4, y+4, 0, 25, 2, lambda a, b, z:
                  BLACK if z < 3 else TAN_DK if a > x else streak(TAN_MID, z, a))
            bevel(g, x-4, x+4, y-5, y+5, 18, 24, 2, TAN_DK)
    g.box(5, 122, 5, 122, 21, 26, lambda x, y, z:
          streak(TAN_MID, x+y, z) if min(x, y, 127-x, 127-y) < 9 else None)
    bevel(g, 0, 127, 0, 127, 26, 31, 2, lambda x, y, z:
          TAN_HI if z == 31 and min(x, y, 127-x, 127-y) in (1, 6, 7)
          else streak(TAN_LT if x < 64 else (181, 149, 124), y, x) if z == 31 else TAN if z > 27 else TAN_MID)
    bevel(g, 62, 65, 1, 126, 32, 63, 2,
          lambda x, y, z: TAN_HI if z >= 62 else streak(TAN if x == 65 else TAN_LT, y, z))
    for i, y in enumerate((82, 50, 18)):
        game_case(g, 16, y, i)
        game_case(g, 96, y, i+3)
        cartridge(g, 52, y+8, -1)
        cartridge(g, 75, y+8, 1)
    return g.done()


def boxed_good(g, y, z, width, height, tone):
    pale = tuple(min(255, v+55) for v in tone)
    bevel(g, 4, 24, y, y+width-1, z, z+height-1, 1, lambda x, b, h:
          pale if h == z+height-1 or b == y else tone)
    g.box(4, 4, y+2, y+width-3, z+height-7, z+height-4, pale)
    g.box(4, 4, y+3, y+width-4, z+height-6, z+height-6, WHITE)
    g.box(4, 4, y+2, y+6, z+2, z+5, G1)
    g.box(4, 24, y+width//2, y+width//2, z+height-1, z+height-1, G3)
    for k in range(3):
        g.box(7, 15-k, y, y, z+4+2*k, z+4+2*k, pale)


def radio(g, y, z):
    bevel(g, 4, 23, y, y+22, z, z+15, 3,
          lambda x, b, h: G3 if h > z+12 else G5 if h <= z+1 else G4)
    for b in (y+4, y+18):
        bevel(g, 11, 14, b-1, b+1, z+15, z+20, 1, G6)
    bevel(g, 11, 14, y+3, y+19, z+19, z+21, 1, BLACK)
    for b in range(-5, 6):
        for h in range(-5, 6):
            r = math.hypot(b, h)
            if r < 5.6:
                g.box(2, 4, y+7+b, y+7+b, z+7+h, z+7+h,
                      G2 if r >= 4.7 else INK if (b+h)%2 else G5)
    g.box(3, 4, y+14, y+20, z+9, z+12, BLACK)
    g.box(3, 3, y+15, y+19, z+10, z+11, G2)
    g.box(3, 3, y+16, y+16, z+10, z+11, LED_RED)
    for b in (y+15, y+19):
        cyl_x(g, 1, 4, b, z+5, 1.9, G1)
        g.set(1, b, z+5, G5)
    for i in range(4):
        g.box(6, 8, y+3+3*i, y+4+3*i, z+15, z+16, G6)


def portable_tv(g, y, z, seed):
    for b in (y+4, y+20):
        g.box(6, 20, b-1, b+1, z, z+1, G6)
    bevel(g, 7, 24, y+2, y+22, z+2, z+18, 3, G4)
    bevel(g, 3, 12, y, y+24, z+1, z+20, 3, G3)
    bevel(g, 2, 4, y+2, y+22, z+4, z+18, 1, BLACK)
    for v, row in enumerate(beach_picture(19, 13, seed)):
        for u, c in enumerate(row):
            if (u-9)**2+(v-6)**2 < 114:
                g.set(2, y+21-u, z+17-v, c)
    for i in range(6):
        g.box(13, 19, y+5+i*3, y+5+i*3, z+18, z+18, G6)
    for b in (y+5, y+9, y+13):
        g.box(2, 3, b, b+1, z+3, z+3, G1)
    g.set(3, y+19, z+3, LED_RED)
    cylinder(g, 10, y+17, 1.25, z+20, z+22, G5)
    ball(g, 10, y+17, z+22, 1.4, G2)


def tall_cabinet(g, seed):
    """Two bays open to the west. Retain the stock behind the end panels."""
    g.box(3, 28, 2, 125, 0, 5, TAN_DK)
    g.box(27, 30, 2, 125, 5, 91, lambda x, y, z:
          streak(TAN_MID, z, y) if x != 30 else streak(TAN, y, z))
    for y in (6, 67):
        bevel(g, 29, 31, y, y+54, 8, 87, 1, lambda x, b, z:
              TAN_MID if min(b-y, y+54-b, z-8, 87-z) < 2 else streak(TAN, z, b))
    for y in (1, 62, 123):
        bevel(g, 1, 30, y, y+3, 3, 92, 1, lambda x, b, z:
              TAN_LT if x == 1 else streak(TAN, z, x))
    for z in (5, 34, 62):
        bevel(g, 0, 27, 2, 125, z, z+3, 1, lambda x, y, h:
              TAN_HI if x == 0 and h == z+3 else TAN_MID if h == z else streak(TAN_LT, y, x))
    bevel(g, 0, 31, 0, 127, 90, 95, 2, lambda x, y, z:
          TAN_HI if z == 95 and min(x, 31-x, y, 127-y) <= 1 else
          streak(TAN_LT, y, x) if z == 95 else TAN_MID if z == 90 else TAN)
    tones = ((60, 90, 170), (200, 60, 50), G1, (40, 120, 90), (230, 160, 40), (90, 90, 110))
    for i, z in enumerate((9, 38, 66)):
        for bay, y in enumerate((7, 68)):
            kind = (i+bay+seed)%3
            if kind == 0:
                portable_tv(g, y, z, seed+2*i+bay)
                radio(g, y+29, z)
            elif kind == 1:
                for j in range(3):
                    boxed_good(g, y+j*18, z, 16, 20+3*(j%2), tones[(seed+3*i+bay+j)%6])
            else:
                radio(g, y, z)
                boxed_good(g, y+27, z, 25, 22, tones[(seed+i+bay)%6])


def build_tall_shelf():
    g = Grid(32, 128, 96)
    tall_cabinet(g, 0)
    return g.done()


def build_tall_shelf_low():
    g = Grid(32, 160, 96)
    tall_cabinet(g, 1)
    g.box(4, 28, 128, 157, 0, 4, TAN_DK)
    bevel(g, 5, 30, 128, 158, 4, 44, 2, lambda x, y, z:
          TAN_DK if x == 5 else streak(TAN, z, y))
    for y in (129, 144):
        bevel(g, 2, 5, y, y+13, 5, 42, 1, lambda x, b, z:
              TAN_LT if b == y or z == 42 else streak(TAN_MID, z, b))
        g.box(2, 2, y+2, y+11, 8, 39, lambda x, b, z: streak(TAN, z, b))
        ball(g, 1.5, 140 if y == 129 else 147, 24, 1.8, G6)
    bevel(g, 0, 31, 128, 159, 43, 47, 2, lambda x, y, z:
          TAN_HI if x == 1 else streak(TAN_LT, y, x) if z == 47 else TAN)
    boxed_good(g, 129, 48, 7, 16, (60, 90, 170))
    radio(g, 136, 48)
    return g.done()


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "assets", "models", "interiors")
    models = [
        ("electronics_tv_wall.vox", build_tv_wall),
        ("electronics_big_tv.vox", build_big_tv),
        ("electronics_cartons.vox", build_cartons),
        ("electronics_counter_av.vox", build_counter_av),
        ("electronics_counter_pc.vox", build_counter_pc),
        ("electronics_counter_till.vox", build_counter_till),
        ("electronics_game_table.vox", build_game_table),
        ("electronics_tall_shelf.vox", build_tall_shelf),
        ("electronics_tall_shelf_low.vox", build_tall_shelf_low),
    ]
    for fname, fn in models:
        sx, sy, sz, data, pal = fn()
        path = os.path.normpath(os.path.join(out_dir, fname))
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours)")


if __name__ == "__main__":
    main()
