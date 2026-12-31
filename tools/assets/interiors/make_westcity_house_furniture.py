#!/usr/bin/env python3
"""Generate shared furniture for West City dome houses (4/13, 4/30-4/39, 4/44, 4/49).

Writes westcity_*.vox into assets/models/interiors/; depths stay inside each
piece's walk-blocked cells.

Run from the repository root:
  python3 tools/assets/interiors/make_westcity_house_furniture.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from home_shapes import rounded, cylinder, ball
from voxlib import RgbGrid, h2, write_vox

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
                   "assets", "models", "interiors")

# Palette, measured from the rooms' tiles.
WHITE = (255, 255, 255)
OFFWHITE = (240, 240, 240)
SHEET_BLUE = (192, 233, 255)
CREAM = (255, 233, 200)
CREAM_DK = (229, 187, 163)
GREEN = (51, 240, 51)
GREEN_MID = (51, 207, 51)
GREEN_DK = (0, 181, 0)
GREEN_DEEP = (0, 123, 0)
RED = (255, 0, 0)
RED_MID = (255, 90, 90)
RED_LT = (255, 148, 148)
RED_DK = (181, 0, 0)
RED_DEEP = (123, 0, 0)
FRIDGE = (204, 228, 245)
FRIDGE_DK = (142, 197, 245)
FRIDGE_EDGE = (102, 142, 176)
HANDLE = (197, 126, 79)
HANDLE_DK = (133, 79, 39)
TABLE = (242, 209, 185)
TABLE_LT = (255, 223, 199)
TABLE_EDGE = (228, 195, 171)
TABLE_SIDE = (157, 126, 102)
TABLE_LEG = (113, 91, 73)
COUNTER_SIDE = (154, 129, 105)
COUNTER_DK = (94, 71, 62)
COUNTER_MID = (131, 106, 82)
GOLD = (255, 205, 57)
GOLD_DK = (197, 140, 24)
SPEAKER = (197, 126, 79)
SPEAKER_DK = (181, 102, 39)
SPEAKER_DEEP = (133, 79, 39)
SPEAKER_LT = (213, 157, 126)
G1 = (39, 39, 39)
G2 = (62, 62, 62)
G3 = (86, 86, 86)
G4 = (118, 118, 118)
G5 = (150, 150, 150)
G6 = (181, 181, 181)
G7 = (213, 213, 213)
BLACK = (0, 0, 0)
DESK = (197, 165, 142)
DESK_LT = (213, 189, 173)
DESK_DK = (126, 102, 79)
CHAIR = (184, 130, 90)
STRIPE_DK = (222, 180, 255)
ROUND_DK = (110, 110, 245)
ROUND_DEEP = (55, 55, 245)
YELLOW = (255, 230, 40)
TULIP = (240, 30, 40)
STEM = (0, 150, 0)
PURPLE = (150, 60, 230)
PURPLE_DK = (100, 30, 170)
BUN = (230, 160, 70)
PATTY = (120, 60, 30)
LETTUCE = (90, 200, 40)
SCREEN = (40, 46, 52)
SCREEN_TXT = (225, 225, 225)
WATER = (90, 225, 235)
BLUE = (23, 133, 245)

# Screens and lamps keep their colour whatever face they are on.
GLOW = {SCREEN, SCREEN_TXT, WATER}


def grid(sx, sy, sz):
    return RgbGrid(sx, sy, sz, glow=GLOW)


def mirror_x(g):
    """The same model seen in a mirror east-west (shading is applied later, so stays lit from the left)."""
    m = grid(g.sx, g.sy, g.sz)
    for z in range(g.sz):
        for y in range(g.sy):
            for x in range(g.sx):
                m.set(g.sx - 1 - x, y, z, g.get(x, y, z))
    return m


def disc(g, cx, cy, rx, ry, z0, z1, paint):
    """An elliptic cylinder centred on (cx, cy) (centres may be half-integers)."""
    for z in range(z0, z1 + 1):
        for y in range(int(math.floor(cy - ry)), int(math.ceil(cy + ry)) + 1):
            for x in range(int(math.floor(cx - rx)), int(math.ceil(cx + rx)) + 1):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    c = paint(x, y, z) if callable(paint) else paint
                    if c is not None:
                        g.set(x, y, z, c)


# ---------------------------------------------------------------- bed

# ---------------------------------------------------------------- sofa

def build_sofa_red_e():
    from home_shapes import sofa

    g = grid(62, 94, 35)
    sofa(g, (RED_DEEP, RED_DK, (235, 8, 15), RED_MID, (255, 125, 125), RED_LT), 3, 13, 14, 18)
    return g


# ---------------------------------------------------------------- fridge

def build_fridge():
    from home_shapes import rounded

    g = grid(47, 30, 70)
    blue, pearl = (27, 128, 232), (246, 254, 255)
    for x in (4, 38):
        for y in (8, 22):
            rounded(g, x, x+4, y, y+4, 0, 3, 1, G3)
    rounded(g, 1, 45, 7, 27, 2, 68, 3, FRIDGE)
    rounded(g, 0, 46, 5, 28, 65, 69, 2, pearl)
    g.box(2, 44, 5, 7, 3, 66, FRIDGE_EDGE)
    for lo, hi, grip, end in ((3, 36, 12, 25), (39, 65, 44, 53)):
        rounded(g, 0, 46, 3, 6, lo, hi, 2, FRIDGE_DK)
        rounded(g, 1, 42, 3, 6, lo+1, hi-1, 2, (218, 243, 255))
        g.box(3, 30, 3, 3, hi-2, hi-1, pearl)
        g.box(1, 2, 3, 3, lo+3, hi-3, pearl)
        for z in range(lo+5, hi-3, 4):
            g.box(42, 43, 3, 3, z, z+1, FRIDGE_DK)
        for z in (grip, end-2):
            rounded(g, 3, 5, 0, 4, z, z+2, 1, HANDLE_DK)
        rounded(g, 3, 5, 0, 1, grip, end, 1, (236, 148, 72))
        g.box(3, 3, 0, 0, grip+2, end-1, (255, 198, 111))
        for z in (lo, hi-4):
            rounded(g, 44, 46, 5, 9, z, z+4, 1, FRIDGE_DK)
    for z in (37, 66):
        g.box(2, 44, 4, 6, z, z+1, blue)
    # Rear condenser and a low vented compressor cover.
    g.box(5, 41, 28, 28, 15, 62, FRIDGE_EDGE)
    for x in range(8, 41, 4):
        g.box(x, x, 29, 29, 16, 61, G4)
    for z in range(17, 62, 6):
        g.box(7, 39, 29, 29, z, z+1, G6)
    rounded(g, 4, 42, 26, 29, 3, 14, 2, FRIDGE_DK)
    for x in range(9, 39, 3):
        g.erase(x, x, 29, 29, 6, 11)
        g.box(x, x, 28, 28, 6, 11, G3)
    return g


# ---------------------------------------------------------------- tables


def wood_table(w, d, top, height):
    g = grid(w, d, height)
    for x in (4, w-11):
        for y in (4, d-11):
            rounded(g, x, x+6, y, y+6, 0, top-5, 2,
                    lambda u, v, z: COUNTER_DK if z < 2 else streak(TABLE_LEG, z, u+v))
    rounded(g, 4, w-5, 4, d-5, top-9, top-5, 1, COUNTER_MID)

    def board(x, y, z):
        edge = min(x, w-1-x, y, d-1-y)
        if z < top-2:
            return streak(DESK_DK, x if d < w else y, z)
        if edge in (5, 6):
            return DESK_LT
        return streak((199, 165, 141), x, y)

    rounded(g, 0, w-1, 0, d-1, top-5, top-1, 2, board)
    return g


def spray(g, cx, cy, base, height):
    """Three red flower spikes, two bare twigs and yellow buds over a star-shaped mat."""
    leaf, moss, lime = (34, 86, 2), (104, 132, 0), (196, 209, 0)
    for i in range(-13, 14):
        for j in range(-11, 12):
            r = math.hypot(i, 1.24*j)
            if r < 8+5*math.cos(3.5*math.atan2(j, i))**6:
                g.set(cx+i, cy+j, base, ROUND_DEEP if r > 6 else ROUND_DK)
    cylinder(g, cx, cy, lambda z: 4+2*math.sin((z-base)*.39), base+1, base+9,
             lambda x, y, z: G6 if x == cx-3 else G3 if x > cx else G4)
    cylinder(g, cx, cy, 4, base+9, base+9, G1)
    for i, (dx, dy, end) in enumerate(((5, 4, height-4), (-3, -1, height-13), (7, -5, height-19),
                                         (11, 2, height-7), (-10, 3, height-6), (-5, 5, height-5))):
        for z in range(base+10, end+1):
            t = (z-base-10)/(end-base-10)
            x, y = cx+round(dx*t*t), cy+round(dy*t)
            g.box(x, x+int(i < 4), y, y+1, z, z, TABLE_LEG if i > 3 else leaf)
            if i in (0, 3) and z%5 == 0 and t < .85:
                ball(g, x+1, y, z, 1.6, YELLOW)
        if i < 3:
            for j in range(8):
                r = 2.2-.13*j
                ball(g, x+1.4*math.cos(j*2.4), y+1.4*math.sin(j*2.4), end-5+j, r,
                     (RED_DK, RED, TULIP, RED)[j%4])
    for i in range(13):
        for j in range(11):
            angle = i*2.4
            x, y = cx+round(j*math.cos(angle)), cy+round(.8*j*math.sin(angle))
            z = base+9+round((6+i%5)*math.sin(j*.24))
            g.box(x, x+1, y, y+1, z-1, z+1, (moss, leaf, GREEN_DEEP, lime)[i%4])


def place(g, x, y, z):
    cylinder(g, x, y, 9.5, z, z+1, G6)
    cylinder(g, x, y, 9, z+1, z+2, WHITE)
    cylinder(g, x, y, 6.7, z+2, z+2, (160, 246, 251))
    cylinder(g, x, y, 5, z+2, z+2, OFFWHITE)
    for v in (y-13, y+13):
        rounded(g, x-8, x+6, v, v+1, z, z+1, 1, G7)
        if v < y:
            g.box(x+3, x+8, v, v+2, z+1, z+1, WHITE)
        else:
            for k in (-1, 1, 3):
                g.box(x+3, x+8, v+k, v+k, z, z+1, WHITE)
            g.box(x+3, x+4, v-1, v+3, z, z+1, G6)



def hardcover(g, cx, cy, z, half, turn, cover, dark, crest=False):
    """A book lying flat, its spine to the west and its pages showing at the other three sides."""
    pages, shade = (255, 255, 148), (222, 164, 130)
    w, d = half
    for x in range(cx-w-6, cx+w+7):
        for y in range(cy-d-6, cy+d+7):
            u = round((x-cx)*math.cos(turn)+(y-cy)*math.sin(turn))
            v = round((y-cy)*math.cos(turn)-(x-cx)*math.sin(turn))
            if abs(u) > w or abs(v) > d:
                continue
            edge = u == -w or abs(v) == d or u == w
            g.set(x, y, z, dark if edge else cover)
            g.set(x, y, z+4, dark if u < 3-w else cover)
            if u < 2-w:
                g.box(x, x, y, y, z+1, z+3, dark)
            elif u < w and abs(v) < d:
                for k in range(1, 4):
                    g.set(x, y, z+k, shade if u < 5-w or k == 2 and h2(x, y) > .7 else pages)
            if crest and abs(u-3)+abs(v-1) < 4:
                g.set(x, y, z+4, YELLOW if u > 3 else (255, 140, 24))


def build_table_books():
    g = wood_table(64, 46, 18, 32)
    hardcover(g, 32, 24, 18, (11, 9), 0, (0, 0, 255), (0, 0, 123))
    hardcover(g, 31, 26, 23, (10, 8), .24, RED, (123, 0, 0), True)
    return g


def build_table_plain():
    return wood_table(64, 46, 18, 18)


def build_table_flowers():
    g = wood_table(64, 46, 18, 44)
    cylinder(g, 38, 14, lambda z: 5+(z-18)*.23, 18, 27,
             lambda x, y, z: GREEN_DEEP if x > 40 else GREEN if x == 34 else GREEN_DK)
    cylinder(g, 38, 14, 8, 27, 29, GREEN_MID)
    cylinder(g, 38, 14, 6, 29, 29, TABLE_LEG)
    cylinder(g, 38, 14, 1.4, 30, 40, STEM)
    for i in range(6):
        for j in range(6):
            ball(g, 38+1.26*j*math.cos(i*2.4), 14+j*math.sin(i*2.4), 30+j*.7,
                 1.2+math.sin(j*.6), (LETTUCE, GREEN_MID, GREEN_DEEP)[i%3])
    for i in range(5):
        ball(g, 38+4*math.cos(i*1.257), 14+4*math.sin(i*1.257), 40, 3.0,
             lambda x, y, z: RED_LT if z > 42 else RED if z >= 40 else RED_DK)
    ball(g, 38, 13, 41, 2.4, GOLD)
    return g


def build_table_meal():
    g = wood_table(64, 54, 16, 44)
    # Purple portable with a recessed dial and pale side switches.
    rounded(g, 18, 35, 2, 20, 16, 26, 4, PURPLE_DK)
    rounded(g, 18, 35, 2, 20, 23, 29, 3, PURPLE)
    for y in (6, 15):
        rounded(g, 34, 36, y, y+3, 21, 28, 1, STRIPE_DK)
    cylinder(g, 27, 11, 6, 29, 30, G1)
    cylinder(g, 27, 11, 3.8, 30, 31, G3)
    g.box(25, 26, 11, 13, 31, 31, G5)
    for x in range(22, 34, 3):
        g.box(x, x, 2, 2, 19, 24, PURPLE_DK)
    rounded(g, 20, 33, 3, 5, 26, 30, 1, STRIPE_DK)
    # Toasted bun, cheese, patty and lettuce.
    for i, radius in enumerate((5, 6, 6, 7, 7, 6, 6, 7, 6, 6, 5, 4)):
        c = (BUN, CREAM, BUN, PATTY, PATTY, GOLD, GOLD, LETTUCE, BUN, BUN, (255, 195, 129), CREAM)[i]
        cylinder(g, 40, 30, radius, 16+i, 16+i, c)
    for x, y in ((37, 29), (40, 32), (43, 30)):
        g.set(x, y, 27, WHITE)
    rounded(g, 39, 49, 39, 45, 16, 25, 1, (222, 78, 162))
    for k in range(5):
        g.box(40+k*2, 41+k*2, 41+k%2, 42+k%2, 26, 28+k*3%5, YELLOW if k%2 else GOLD)
    cylinder(g, 56, 38, lambda z: 4+(z-16)//7, 16, 27, OFFWHITE)
    cylinder(g, 56, 38, 5.7, 27, 28, WHITE)
    cylinder(g, 56, 38, 4, 28, 28, PATTY)
    cylinder(g, 58, 38, 1.2, 29, 39, WHITE)
    g.box(57, 59, 37, 39, 40, 43, TULIP)
    return g



def build_table_mug():
    g = wood_table(64, 60, 20, 32)
    cylinder(g, 55, 40, 4, 20, 21, G6)
    cylinder(g, 55, 40, 5, 21, 29,
             lambda x, y, z: WHITE if x < 54 else G7 if x >= 57 else OFFWHITE)
    cylinder(g, 55, 40, 5.3, 29, 30, WHITE)
    cylinder(g, 55, 40, 3.9, 29, 29, PATTY)
    cylinder(g, 55, 40, 3.9, 30, 30, PATTY)
    for i in range(13):
        t = i*math.pi/12
        ball(g, 51-3.5*math.sin(t), 40, 25+3*math.cos(t), 1.15, OFFWHITE)
    g.box(57, 58, 41, 42, 30, 31, WHITE)
    return g


def build_table_vase():
    g = wood_table(96, 80, 20, 60)
    place(g, 16, 32, 20)
    spray(g, 47, 32, 20, 60)
    return g


# ---------------------------------------------------------------- chairs


def green_chair(width, depth):
    """North-facing padded chair with tubular legs and a curved wooden back."""
    g = grid(width, depth, 28)
    for x in (3, width-4):
        for y in (4, depth-4):
            cylinder(g, x, y, 1.7, 0, 12, lambda u, v, z: G3 if z < 2 else G5 if u < x else G4)
        g.box(x-1, x+1, 3, 5, 11, 24, G3)
    rounded(g, 0, width-1, 3, depth-1, 10, 12, 1, HANDLE_DK)
    rounded(g, 0, width-1, 4, depth-1, 13, 17, 2,
            lambda x, y, z: GREEN_DEEP if z == 14 else streak(GREEN_DK, y, x))
    for x in range(2, width-2):
        for y in range(6, depth-2):
            r = math.hypot((x-3)%12-6, (y-6)%11-5)
            if r < 1.6:
                g.set(x, y, 17, GREEN_DEEP)
            elif r > 2.2:
                g.set(x, y, 18, streak((4, 192, 4) if r < 5 else GREEN_DK, y, x))
    for x in range(width):
        y = round(2*((x+.5-width/2)/(width/2))**2)
        g.box(x, x, y, y+3, 18, 27,
              lambda u, v, z: streak(HANDLE if z > 25 or x in (0, width-1) else HANDLE_DK, x, z))
        if 1 < x < width-2:
            g.box(x, x, y+4, y+5, 19, 26, lambda u, v, z: streak(GREEN_DK, x, z))
    return g


def build_chair_green_n():
    return green_chair(32, 28)


def build_chair_green_e():
    seat = green_chair(32, 32)
    g = grid(32, 44, 28)
    for z in range(g.sz):
        for y in range(g.sy):
            for x in range(g.sx):
                g.set(x, y, z, seat.get(y-6, x, z))
    return g


# ---------------------------------------------------------------- counter


def counter_body():
    """The clerk stands in the cutout between the two short returns."""
    g = grid(160, 42, 60)
    for x0, x1, depth in ((0, 159, 28), (0, 31, 41), (128, 159, 41)):
        rounded(g, x0+3, x1-3, 3, depth-2, 0, 5, 1, COUNTER_DK)
        rounded(g, x0+2, x1-2, 2, depth-2, 5, 16, 1, lambda x, y, z: streak(COUNTER_MID, x, z))
        rounded(g, x0, x1, 0, depth, 16, 20, 1,
                lambda x, y, z: streak(DESK if z == 20 else COUNTER_SIDE, x, y if z == 20 else z))
    for x in range(5, 152, 25):
        rounded(g, x, x+23, 1, 2, 6, 14, 1, lambda u, v, z: streak(COUNTER_SIDE, u, z))
    g.box(5, 154, 4, 5, 20, 20, DESK_LT)
    for x in (5, 153):
        g.box(x, x+1, 5, 36, 20, 20, DESK_LT)
    for x in (5, 128):
        g.box(x, x+26, 35, 36, 20, 20, DESK_LT)
    rounded(g, 60, 99, 5, 25, 21, 24, 2,
            lambda x, y, z: RED_DK if z == 24 else RED_DEEP)
    for y in (6, 23):
        g.box(61, 98, y, y+1, 24, 24, GOLD_DK)
        for x in range(63, 99, 8):
            rounded(g, x, x+3, y-1, y+1, 24, 25, 1, GOLD)
    for x in (60, 98):
        g.box(x, x+1, 7, 23, 24, 24, GOLD)
    return g


def service_bell(g, cx):
    for i, radius in enumerate((6, 6.4, 5, 5.4, 5, 4.4, 3, 1.4, 1.4, 2.6, 2.5)):
        cylinder(g, cx, 7, radius, 21+i, 21+i,
                 lambda x, y, z: HANDLE_DK if i < 2 else (255, 240, 145) if x == cx-2
                 else GOLD if x < cx else GOLD_DK if i < 7 else HANDLE)


def build_counter_book():
    g = counter_body()
    service_bell(g, 23)
    ledger(g, 128, 15, 21, 16, 10, (61, 57, 245))
    cylinder(g, 149, 30, 4.5, 21, 30, lambda x, y, z: G5 if x < 148 else G3)
    cylinder(g, 149, 30, 3.2, 30, 30, G1)
    for dx, dy, c in ((-2, 0, RED), (1, 1, BLUE), (1, -2, G1)):
        cylinder(g, 149+dx, 30+dy, 1.1, 31, 35+dy, c)
    return g


def build_counter_bell():
    g = counter_body()
    service_bell(g, 118)
    return g


# ---------------------------------------------------------------- hi-fi


def speaker(g, start):
    cx = start+23.5
    rounded(g, start, start+47, 2, 31, 0, 61, 2,
            lambda x, y, z: streak(SPEAKER_DK if z < 59 else SPEAKER_LT, y, z))
    g.box(start+2, start+45, 4, 29, 61, 61, lambda x, y, z: streak(SPEAKER, x, y))
    g.box(start+2, start+45, 2, 2, 2, 58, lambda x, y, z: streak((183, 108, 44), z, x))
    g.box(start+4, start+43, 31, 31, 4, 56, lambda x, y, z: streak(SPEAKER_DEEP, z, x))
    rounded(g, start+30, start+41, 1, 2, 51, 56, 1, SPEAKER)
    g.box(start+32, start+39, 1, 1, 53, 55, SPEAKER_DEEP)
    for x in range(start+3, start+45):
        for z in range(5, 47):
            u, v = x-cx, z-25.5
            r = math.hypot(u, v)
            if r > 20:
                continue
            g.erase(x, x, 0, 10, z, z)
            if r > 18:
                y, color = 1, G6 if v > u else G4
            elif r > 16:
                y, color = 0, G1
            elif r > 5:
                y = 2+round((16-r)*.58)
                light = (u-v)/r
                color = (BLACK, G1, G2, G3, G5, G6)[int(6*(light+1.42)/2.84)]
                if light > 1.37 and r > 9:
                    color = SHEET_BLUE
            else:
                y = 6-round(math.sqrt(25-r*r))
                color = WHITE if u < 0 and v > 1 else G3 if v > 0 else G1
            g.box(x, x, y, 10, z, z, color)
    rounded(g, start+16, start+31, 30, 31, 8, 17, 1, G1)
    for dx, c in ((20, RED_DK), (26, G3)):
        g.box(start+dx, start+dx+2, 31, 31, 11, 14, c)


def build_hifi():
    g = grid(144, 32, 62)
    for start in (0, 96):
        speaker(g, start)
    # The small white bend on the left cabinet ends in a red tip.
    for i in range(14):
        y = 5+round(5*math.sin(i*.22))
        g.box(17+i, 18+i, y, y+3, 60, 61, TULIP if i < 2 else WHITE)
    for bottom, top in ((0, 14), (15, 29), (30, 43), (44, 51)):
        rounded(g, 48, 95, 4, 30, bottom, top, 2,
                lambda x, y, z: G6 if z == top else G2 if z == bottom else G4)
        for x in range(52, 94, 4):
            g.box(x, x+1, 30, 30, bottom+2, top-2, G2)
    for x in (51, 81):
        rounded(g, x, x+12, 3, 5, 17, 26, 1, G3)
        for u in (x+3, x+8):
            g.box(u, u+2, 3, 3, 21, 23, G1)
    for x in range(66, 79, 4):
        g.box(x, x+2, 2, 4, 17, 19, RED_DK if x == 74 else G6)
    for x in (55, 66):
        ball(g, x, 4, 36, 4, G3)
        g.box(x-1, x, 0, 2, 36, 39, G6)
    g.box(73, 93, 3, 4, 32, 41, G1)
    for i, level in enumerate((3, 6, 4, 1, 4, 2, 8)):
        x = 75+i*2
        for j in range(level):
            g.set(x, 3, 33+j, RED if j > 6 else YELLOW if j > 4 else GREEN)
    g.box(66, 77, 3, 4, 46, 48, (0, 222, 222))
    rounded(g, 56, 87, 7, 27, 51, 52, 1, G5)
    cylinder(g, 71, 17, 8, 52, 52, G6)
    cylinder(g, 71, 17, 3, 52, 52, G4)
    for x in (53, 90):
        g.box(x, x+1, 7, 26, 51, 51, G4)
    return g


# ---------------------------------------------------------------- desk


def ledger(g, x, y, z, width, depth, cover):
    rounded(g, x-width, x+width, y-depth, y+depth, z, z+1, 1, cover)
    for side in (-1, 1):
        for i in range(1, width):
            u = x+i*side
            lift = round(2*math.sin(math.pi*i/width))
            g.box(u, u, y-depth+1, y+depth-1, z+2, z+3+lift, CREAM)
            g.box(u, u, y-depth+1, y+depth-1, z+3+lift, z+3+lift, (255, 254, 226))
            if 2 < i < width-2:
                for j in range(3, depth*2-2, 4):
                    if (i+j*side)%7 != 0 and i+j//4 < width:
                        g.set(u, y-depth+j, z+3+lift, G2)
    g.box(x, x, y-depth, y+depth, z+2, z+3, DESK_LT)


def desk_lamp(g):
    for x in range(25):
        y = 52+round(3*math.sin(.31*x))
        g.box(x, x, y, y+1, 20, 21, G1)
    cylinder(g, 24, 52, lambda z: 6-.6*(z-20), 20, 25,
             lambda x, y, z: G7 if x < 23 else G4)
    cylinder(g, 24, 52, 1.6, 25, 39, G3)
    for i in range(23):
        angle = math.pi*i/22
        ball(g, 31-7*math.cos(angle), 52, 39+7*math.sin(angle), 1.6, G4)
    for i in range(8):
        cylinder(g, 38+i*.65, 52-i*.65, 2+.55*i, 40-i, 40-i,
                 lambda x, y, z: G6 if x < 40 else G4)
    ball(g, 44, 46, 34, 4.1, (255, 245, 200))
    GLOW.add((255, 245, 200))


def writing_chair(g):
    for x in (33, 59):
        for y in (1, 18):
            rounded(g, x, x+3, y, y+3, 0, 18, 1, COUNTER_DK)
        rounded(g, x, x+3, 18, 21, 18, 50, 1, G3)
    rounded(g, 33, 62, 1, 21, 15, 19, 2, CHAIR)
    rounded(g, 35, 60, 2, 18, 19, 21, 1, lambda x, y, z: streak(HANDLE, x, y))
    for y in (6, 14):
        for x in (40, 54):
            g.box(x, x+1, y, y+1, 21, 21, HANDLE_DK)
    for z in (32, 42):
        rounded(g, 36, 59, 18, 21, z, z+7, 1, lambda x, y, h: streak(HANDLE_DK, x, h))
    rounded(g, 32, 63, 17, 22, 50, 55, 2, lambda x, y, z: CHAIR if z < 54 else DESK_LT)


def build_desk():
    g = grid(96, 80, 56)
    for x in (5, 85):
        for y in (35, 72):
            rounded(g, x, x+5, y, y+5, 0, 17, 1, lambda u, v, z: streak(TABLE_LEG, z, u))
    rounded(g, 6, 89, 36, 76, 11, 16, 1, DESK_DK)
    rounded(g, 0, 95, 32, 79, 16, 19, 2,
            lambda x, y, z: DESK_DK if z < 19 else DESK_LT if min(x, 95-x, y-32, 79-y) in (5, 6)
            else streak(DESK, x, y))
    desk_lamp(g)
    ledger(g, 64, 53, 20, 16, 10, (51, 58, 231))
    writing_chair(g)
    return g


# ---------------------------------------------------------------- televisions


def crt(g, base, on):
    """Tapered rear housing and a convex faceplate over the phosphor."""
    mid, top = g.sx//2, g.sz-1
    rounded(g, mid-18, mid+17, 5, 25, base, base+3, 2, G2)
    for y in range(10, 30):
        cut = max(0, y-14)//2
        left, right = mid-21+cut, mid+20-cut
        high = top-1-cut
        g.box(left, right, y, y, base+4+cut//2, high, G4)
        g.box(left+1, right-1, y, y, high, high, G5)
        if 14 <= y <= 24:
            for z in range(base+11, base+24, 3):
                for x in (left, right):
                    g.set(x, y, z, G2)
            if y%2 == 0:
                g.box(mid-10, mid+9, y, y, high, high, G3)
    rounded(g, mid-10, mid+9, 29, 30, base+10, base+18, 1, G3)
    for x, c in ((mid-6, RED_DK), (mid, WHITE), (mid+6, GOLD)):
        g.box(x-1, x+1, 30, 30, base+13, base+15, c)
        g.set(x, 30, base+14, G1)
    rounded(g, mid-22, mid+21, 4, 12, base+2, top, 4,
            lambda x, y, z: G6 if z == top else G5 if z >= top-2 else G4)
    for x in range(mid-18, mid+18):
        for z in range(base+10, top-2):
            u, v = x-mid+.5, z-(base+top+8)/2
            r = (u/16)**4+(v/((top-base-12)/2))**4
            if r > 1.6:
                continue
            if r > 1:
                g.box(x, x, 2, 4, z, z, G1)
                continue
            y = 1+round(2*r)
            color = SCREEN if on else (182, 183, 184)
            if on and z-base in (18, 19, 23, 24) and abs(u) < 12 and (x+z//4)%6 not in (0, 1):
                color = SCREEN_TXT
            g.box(x, x, y+1, 5, z, z, color)
            g.set(x, y, z, (183, 212, 231, 75) if 10 < v-u < 13 else (71, 96, 114, 55))
    rounded(g, mid-15, mid+14, 3, 5, base+3, base+9, 1, G2)
    g.box(mid-12, mid+11, 3, 3, base+4, base+6, G5)
    for x in (mid-8, mid+3, mid+9):
        rounded(g, x, x+2, 2, 3, base+6, base+8, 1, G1)
    for x in (mid-18, mid+16):
        for z in range(base+5, base+11, 2):
            g.box(x, x+2, 4, 4, z, z, G2)



def build_tv_fridge():
    g = grid(48, 32, 82)
    rounded(g, 3, 44, 6, 28, 0, 4, 1, BLUE)
    rounded(g, 1, 46, 6, 29, 2, 42, 3, FRIDGE_DK)
    rounded(g, 0, 47, 4, 30, 39, 43, 2, WHITE)
    g.box(2, 45, 5, 6, 30, 33, BLUE)
    rounded(g, 0, 47, 4, 8, 2, 30, 2, FRIDGE_DK)
    rounded(g, 2, 42, 3, 7, 4, 29, 2, (211, 240, 255))
    g.box(3, 32, 3, 3, 26, 27, WHITE)
    for z in (10, 20):
        g.box(4, 6, 0, 4, z, z+2, HANDLE_DK)
    rounded(g, 4, 6, 0, 1, 10, 22, 1, HANDLE)
    g.box(4, 4, 0, 0, 12, 21, (255, 176, 88))
    for z in (6, 23):
        rounded(g, 44, 47, 4, 9, z, z+4, 1, FRIDGE_DK)
    rounded(g, 6, 41, 29, 30, 5, 36, 1, FRIDGE_EDGE)
    for z in range(8, 36, 4):
        g.box(9, 38, 31, 31, z, z+1, G4)
    crt(g, 44, False)
    return g


def build_tv_stand():
    g = grid(46, 32, 62)
    for x in (4, 36):
        for y in (4, 22):
            rounded(g, x, x+5, y, y+5, 0, 9, 1, TABLE_LEG)
    rounded(g, 1, 44, 5, 30, 7, 23, 2, lambda x, y, z: streak(DESK_DK, y, z))
    rounded(g, 0, 45, 0, 31, 23, 27, 2, lambda x, y, z: streak(DESK_LT, x, y))
    g.box(3, 42, 4, 5, 9, 21, COUNTER_DK)
    rounded(g, 4, 41, 3, 4, 10, 20, 1, lambda x, y, z: streak(DESK, x, z))
    for x in (17, 27):
        g.box(x, x+1, 0, 3, 15, 17, G3)
    rounded(g, 17, 28, 0, 1, 15, 17, 1, lambda x, y, z: G6 if z == 17 else G3)
    crt(g, 28, True)
    return g


# ---------------------------------------------------------------- kitchen

def build_sink():
    from home_shapes import rounded

    g = grid(47, 94, 48)
    steel, chrome, slate = (159, 169, 178), (233, 241, 246), (83, 91, 98)
    for x in (4, 36):
        for y in (5, 83):
            rounded(g, x, x+5, y, y+5, 0, 5, 2, slate)
    rounded(g, 2, 41, 2, 91, 4, 26, 2, G6)
    for x in (1, 41):
        for y in (4, 33, 62):
            rounded(g, x, x+2, y, y+27, 5, 25, 1, OFFWHITE)
            if x == 41:
                for v in (y+8, y+18):
                    g.box(43, 45, v, v+1, 20, 22, slate)
                rounded(g, 45, 46, y+8, y+19, 20, 22, 1, chrome)
    for y in (1, 90):
        rounded(g, 3, 41, y, y+2, 5, 25, 1, (165, 165, 169))
        rounded(g, 6, 38, y, y+2, 7, 23, 1, G4)
    rounded(g, 0, 46, 0, 93, 26, 31, 2, WHITE)
    g.box(2, 44, 0, 0, 27, 28, steel)
    rounded(g, 10, 39, 15, 77, 29, 32, 2, steel)
    # Two pressed bowls with rolled corners and a raised divider.
    for cy in (31, 61):
        for x in range(12, 38):
            for y in range(cy-13, cy+14):
                r = math.hypot(max(0, abs(x-24.5)-8), max(0, abs(y-cy)-9))
                if r > 4.5:
                    continue
                floor = 23+round(r) if r > 0 else 23
                g.erase(x, x, y, y, floor+1, 32)
                g.box(x, x, y, y, floor, floor, G4 if r < 2 else G6)
                if cy == 61:
                    wave = (x+round(2*math.cos(y*.55))+y+round(1.7*math.sin(x*.65)))//4 % 4
                    tint = [(0, 149, 161), (5, 190, 196), (19, 212, 215), WATER][wave]
                    g.set(x, y, 29, (179, 255, 255) if y >= 71 and 16 < x < 32 else tint)
    disc(g, 24.5, 31, 5, 5, 23, 24, steel)
    disc(g, 24.5, 31, 3.5, 3.5, 24, 24, G2)
    for x in (23, 26):
        g.box(x, x, 29, 33, 24, 24, G4)
    # Bridge mixer and two short cross handles.
    disc(g, 5, 41, 3.5, 4, 32, 34, slate)
    disc(g, 5, 41, 2.5, 2.5, 34, 45, steel)
    rounded(g, 3, 25, 39, 43, 43, 47, 2, steel)
    g.box(6, 23, 45, 41, 47, 47, chrome)
    disc(g, 23, 41, 2.5, 2.5, 39, 44, chrome)
    disc(g, 23, 41, 2, 2, 38, 39, slate)
    for y, cap in ((32, (240, 104, 80)), (50, (60, 153, 212))):
        disc(g, 5, y, 2.5, 2.5, 32, 37, slate)
        rounded(g, 3, 7, y-4, y+4, 37, 39, 1, chrome)
        g.box(4, 6, y-1, y+1, 39, 39, cap)
    return g


# ---------------------------------------------------------------- wall pieces

BEIGE = (194, 163, 139)
BEIGE_LT = (220, 188, 165)
BEIGE_DK = (157, 126, 102)
FUTON = (255, 241, 217)
FUTON_FOLD = (230, 214, 196)


def hotplate(g, cx, cy):
    for radius, h, color in ((11, 26, G7), (10, 27, G3), (8, 28, G1), (6, 28, G3), (4, 29, G1), (2, 29, G3)):
        cylinder(g, cx, cy, radius, 26, h, color)
    for i in range(4):
        t = i*math.pi/2
        for r in range(6, 11):
            x, y = cx+round(r*math.cos(t)), cy+round(r*math.sin(t))
            g.box(x, x+1, y, y+1, 27, 29, G2)


def build_laundry():
    """The mirrored kitchen unit has two dark rings and a green indicator."""
    g = grid(48, 96, 30)
    rounded(g, 4, 44, 3, 92, 0, 4, 1, TABLE_LEG)
    rounded(g, 2, 46, 1, 94, 4, 23, 2, lambda x, y, z: streak(BEIGE_DK, y if x < 5 else x, z))
    for y in (4, 34, 64):
        rounded(g, 1, 3, y, y+27, 5, 21, 1, BEIGE)
        for v in (y+8, y+18):
            g.box(0, 1, v, v+1, 16, 18, G3)
        g.box(0, 0, y+8, y+19, 17, 18, G6)
    rounded(g, 0, 47, 0, 95, 22, 25, 2, lambda x, y, z: streak(BEIGE if z == 25 else BEIGE_LT, y, x))
    rounded(g, 4, 32, 4, 64, 25, 26, 1, G5)
    for cy in (18, 50):
        hotplate(g, 16, cy)
    rounded(g, 34, 44, 8, 39, 25, 28, 2, G4)
    for y in (16, 28):
        cylinder(g, 39, y, 3.5, 28, 29, G7)
        g.box(39, 39, y, y+3, 29, 29, G2)
    g.box(36, 41, 33, 39, 28, 28, G1)
    g.box(37, 39, 34, 37, 28, 28, (15, 221, 40))
    rounded(g, 21, 47, 41, 94, 25, 29, 2, BEIGE_DK)
    g.box(32, 46, 70, 88, 29, 29, G2)
    g.box(23, 45, 43, 65, 29, 29, TABLE_LEG)
    g.box(25, 43, 45, 63, 29, 29, BEIGE)
    for y in range(71, 89, 3):
        g.box(33, 46, y, y, 29, 29, G5)
    return g


def build_futon():
    """A rolled hem follows the rise and fall of the folded cotton."""
    g = grid(56, 122, 32)
    rounded(g, 2, 53, 39, 120, 0, 6, 3, lambda x, y, z: streak(TABLE_LEG, y, z))
    rounded(g, 0, 55, 38, 121, 6, 16, 5, lambda x, y, z: FUTON_FOLD if z == 10 else OFFWHITE)
    rounded(g, 9, 46, 99, 119, 17, 31, 7, lambda x, y, z: CREAM if z == 24 else WHITE)
    for x in range(56):
        for y in range(38, 102):
            end = 97+round(2*math.cos(x*.17)+math.sin(.48*x))
            d = min(x, 55-x, y-38, end-y)
            if d < 0:
                continue
            wave = math.sin(.25*x+.053*y) + .55*math.cos(.34*y-.14*x)
            roll = max(0, 5-abs(end-y-4))
            high = 21+round(wave*1.3)+roll-max(0, 4-d)
            tint = WHITE if wave > .85 or roll > 3 else FUTON_FOLD if wave < -.81 else FUTON
            g.box(x, x, y, y, 13, high-1, CREAM if d == 0 else FUTON_FOLD)
            g.set(x, y, high, CREAM_DK if d == 1 or end-y == 9 else streak(tint, y, x))
    for x in (27, 49):
        for y in (4, 25):
            cylinder(g, x+1, y+1, 2.5, 0, 6, TABLE_LEG)
    rounded(g, 24, 55, 2, 31, 6, 9, 2,
            lambda x, y, z: TABLE_SIDE if z < 9 else streak(TABLE, x, y))
    cylinder(g, 39, 17, 4, 10, 11, CREAM_DK)
    ball(g, 39, 17, 15, 5.5, lambda x, y, z: OFFWHITE if x > 40 else WHITE)
    cylinder(g, 39, 17, 4, 19, 20, FUTON_FOLD)
    ball(g, 39, 17, 21, 1.7, WHITE)
    for i in range(7):
        ball(g, 43+i, 17, 14+i*i/7, 1.9, OFFWHITE)
    for i in range(18):
        t = i*.22
        ball(g, 35-4*math.sin(t), 17, 15+4*math.cos(t), 1.2, CREAM)
    return g


def streak(base, along, across):
    if h2((along + 7*across)//29, across, 17) > .72:
        return tuple(v*95//100 for v in base)
    return base


def gate_post(g, beam):
    pearl, steel = (230, 229, 228), (149, 149, 153)
    rounded(g, 50, 63, 0, 13, 0, 3, 1, lambda x, y, z: WHITE if z == 3 else G6)
    rounded(g, 52, 61, 1, 11, 4, 51, 2,
            lambda x, y, z: WHITE if x < 55 else steel if x > 58 or (y == 1 and x == 56) else pearl)
    for z in (4, 48):
        rounded(g, 51, 62, 1, 12, z, z+3, 1, lambda x, y, h: G6 if h == z else pearl)
    if not beam:
        rounded(g, 50, 63, 0, 13, 49, 51, 1, pearl)
    if beam:
        rounded(g, 52, 107, 2, 11, 52, 57, 2,
                lambda x, y, z: WHITE if z >= 56 else pearl if z > 52 else steel)
        for x in (73, 86):
            rounded(g, x-5, x+5, 3, 10, 57, 58, 1, G3)
            rounded(g, x-4, x+4, 3, 9, 58, 59, 1,
                    lambda u, y, z: RED_DK if z == 58 else RED_MID if u < x-2 else RED)


def build_gate_cabinet(beam):
    g = grid(108 if beam else 64, 24, 60)
    rounded(g, 2, 60, 4, 21, 0, 5, 1, COUNTER_DK)
    rounded(g, 1, 60, 3, 22, 5, 20, 1, COUNTER_MID)
    for y in (2, 22):
        for x in (2, 27):
            rounded(g, x, x+23, y, y+1, 7, 18, 1, COUNTER_SIDE)
            g.box(x+2, x+21, y, y+1, 9, 16, lambda u, v, z: streak((169, 141, 115), u, z))
    rounded(g, 0, 62, 1, 23, 19, 23, 2,
            lambda x, y, z: TABLE_SIDE if z < 22 else TABLE_LT if y < 4 else streak(TABLE_EDGE, x, y))
    gate_post(g, beam)
    return g


MODELS = (
    ("westcity_sofa_red_e.vox", build_sofa_red_e),
    ("westcity_sofa_red_w.vox", lambda: mirror_x(build_sofa_red_e())),
    ("westcity_fridge.vox", build_fridge),
    ("westcity_table_books.vox", build_table_books),
    ("westcity_table_plain.vox", build_table_plain),
    ("westcity_table_flowers.vox", build_table_flowers),
    ("westcity_table_meal.vox", build_table_meal),
    ("westcity_table_mug.vox", build_table_mug),
    ("westcity_table_vase.vox", build_table_vase),
    ("westcity_chair_green_e.vox", build_chair_green_e),
    ("westcity_chair_green_n.vox", build_chair_green_n),
    ("westcity_counter_bell.vox", build_counter_bell),
    ("westcity_counter_book.vox", build_counter_book),
    ("westcity_hifi.vox", build_hifi),
    ("westcity_desk.vox", build_desk),
    ("westcity_tv_fridge.vox", build_tv_fridge),
    ("westcity_tv_stand.vox", build_tv_stand),
    ("westcity_sink.vox", build_sink),
    ("westcity_laundry.vox", build_laundry),
    ("westcity_futon.vox", build_futon),
    ("westcity_gate_cabinet_l.vox", lambda: build_gate_cabinet(True)),
    ("westcity_gate_cabinet_r.vox", lambda: mirror_x(build_gate_cabinet(False))),
)


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, build in MODELS:
        g = build()
        g.glow = set(GLOW)
        sx, sy, sz, data, pal = g.done()
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data, pal)
        print(f"{name}: {sx}x{sy}x{sz}, {n} voxels")


if __name__ == "__main__":
    main()
