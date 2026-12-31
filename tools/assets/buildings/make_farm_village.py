#!/usr/bin/env python3
"""Generate the farm village buildings and props for area 4/56.

Writes farm_house, farm_house_wide, farm_house_annex, farm_silo, farm_hay_stack,
farm_pitchfork, and farm_log, reusing siding and roof builders from make_cabin_house.py.

Run from the repository root:
  python3 tools/assets/buildings/make_farm_village.py
"""
import math
import os

from make_cabin_house import (BARGE, GLINT, GROOVE, HI, M_DARK, M_HI, M_MAIN,
                              M_MID, MAIN, MID, PALETTE as CABIN_PALETTE, R_LIGHT, R_MAIN, R_MID,
                              R_SEAM, R_SHADE, RIDGE, SHADE, SILL, ST_HI, ST_MAIN, ST_SHADE,
                              ST_SPECK, W_HI, W_MAIN, W_MID, W_SEAM, plank, window_front, window_side)
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, h3, hollow_interior, write_vox  # noqa: E402

PALETTE = CABIN_PALETTE + [
    (139, 180, 41),   # 34: door green light
    (123, 148, 0),    # 35: door green main
    (98, 131, 0),     # 36: door green shade
    (222, 197, 180),  # 37: brick highlight
    (205, 172, 148),  # 38: brick main
    (164, 131, 106),  # 39: brick mid
    (131, 106, 82),   # 40: brick shade
    (98, 74, 65),     # 41: mortar
    (255, 255, 65),   # 42: straw highlight
    (255, 238, 65),   # 43: straw main
    (255, 213, 65),   # 44: straw mid
    (205, 164, 65),   # 45: straw shade
    (139, 82, 41),    # 46: twine / handle
    (189, 106, 41),   # 47: twine light
    (123, 123, 123),  # 48: concrete dark
]
(D_LIGHT, D_MAIN, D_SHADE, B_HI, B_MAIN, B_MID, B_SHADE, MORTAR,
 S_HI, S_MAIN, S_MID, S_SHADE, TWINE, TWINE_HI, CONC_DARK) = range(34, 49)
CONC, CONC_HI = ST_SHADE, ST_MAIN
assert len(PALETTE) == CONC_DARK


class Grid:
    def __init__(self, x0, z0, sx, sy, sz):
        self.x0, self.z0, self.sx, self.sy, self.sz = x0, z0, sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def index(self, x, h, z):
        vx, vy = x - self.x0, self.z0 + self.sy - 1 - z
        if 0 <= vx < self.sx and 0 <= vy < self.sy and 0 <= h < self.sz:
            return (h * self.sy + vy) * self.sx + vx
        return -1

    def set(self, x, h, z, c):
        i = self.index(x, h, z)
        if i >= 0:
            self.data[i] = c

    def get(self, x, h, z):
        i = self.index(x, h, z)
        return self.data[i] if i >= 0 else 0

    def origin(self):
        return (self.x0 + self.sx / 2, 0, self.z0 + self.sy / 2)


def fmt(v):
    return str(int(v)) if v == int(v) else str(v)


# --------------------------------------------------------------- gable houses

class House:
    """A gable-fronted plank house: ridge runs north-south, gables face the front."""

    def __init__(self, x0, x1, back, front, ridge_x, ridge_h, slope, chimney, seed):
        self.x0, self.x1, self.back, self.front = x0, x1, back, front
        self.ridge_x, self.ridge_h, self.slope = ridge_x, ridge_h, slope
        self.chimney, self.seed = chimney, seed

    def roof_top(self, x):
        return int(self.ridge_h - abs(x + 0.5 - self.ridge_x) * self.slope)

    def grid(self):
        top = int(self.ridge_h) + 2
        if self.chimney:
            top = max(top, self.chimney[2] + 5)
        return Grid(self.x0 - 6, self.back - 4, self.x1 - self.x0 + 13, self.front - self.back + 13, top)


def house_walls(g, house):
    seed = house.seed
    for x in range(house.x0, house.x1 + 1):
        top = house.roof_top(x) - 3
        for z in range(house.back, house.front + 1):
            outer = z in (house.back, house.front) or x in (house.x0, house.x1)
            for h in range(0, top + 1):
                if h <= 1:
                    c = SILL if h == 0 else GROOVE
                elif z >= house.front - 2:
                    c = plank(x + 100, h, seed)
                elif z <= house.back + 2:
                    c = plank(x + 100, h, seed + 10)
                elif x <= house.x0 + 2:
                    c = plank(-z + 100, h, seed + 20)
                elif x >= house.x1 - 2:
                    c = plank(-z + 100, h, seed + 30)
                else:
                    c = MAIN
                if outer and h > 1 and c == GROOVE:
                    continue  # recessed board grooves on the outermost layer
                g.set(x, h, z, c)
    eave = house.roof_top(house.x0) - 4
    for x0, z0 in ((house.x0 - 1, house.front - 2), (house.x0 - 1, house.back - 1),
                   (house.x1 - 2, house.front - 2), (house.x1 - 2, house.back - 1)):
        for x in range(x0, x0 + 4):
            for z in range(z0, z0 + 4):
                for h in range(0, eave + 1):
                    edge = x in (x0, x0 + 3) and z in (z0, z0 + 3)
                    r = h3(x, h // 3, z, seed + 5)
                    c = MID if edge else (SHADE if r < 0.3 else (MAIN if r > 0.75 else MID))
                    g.set(x, h, z, SILL if h <= 1 else c)
    for x in (house.x0 - 1, house.x1 + 1):
        for z in range(house.back, house.front + 1):
            g.set(x, eave - 1, z, SHADE)
            g.set(x, eave, z, MID if h3(x, z, 0, 7) > 0.3 else SHADE)


def house_roof(g, house, skip=None):
    """Shingle courses parallel to the ridge, barge boards on both gables."""
    for x in range(house.x0 - 6, house.x1 + 7):
        d = abs(x + 0.5 - house.ridge_x)
        top = house.roof_top(x)
        course = int(d / 5.2)
        frac = d - course * 5.2
        for z in range(house.back - 4, house.front + 5):
            stagger = (z + (course % 2) * 4) // 8
            r = h3(course, stagger, 0, house.seed + 11)
            body = R_LIGHT if r > 0.66 else (R_MAIN if r > 0.25 else R_MID)
            if (z + (course % 2) * 4) % 8 == 0:
                body = R_SHADE
            lip = frac > 4.1
            if lip:
                body = R_SEAM if frac > 4.7 else R_SHADE
            if d < 2.0:
                body = RIDGE
            elif h3(x, z, top, house.seed + 12) > 0.94:
                body = R_SHADE
            thick_top = top + (1 if (lip or d < 2.0) else 0)
            for h in range(top - 2, thick_top + 1):
                g.set(x, h, z, body if h >= top else R_SHADE)
            if z >= house.front + 3 or z <= house.back - 3:
                for i, c in enumerate((BARGE, HI, MID, SHADE)):
                    g.set(x, top - i + 1, z, c)
            if x in (house.x0 - 6, house.x0 - 5, house.x1 + 5, house.x1 + 6):
                g.set(x, top - 3, z, SHADE)


def stove_pipe(g, house, cx, cz, top):
    """Metal stove pipe through the roof with a flashing collar and rain hat."""
    base = house.roof_top(int(cx)) - 3
    for x in range(int(cx) - 5, int(cx) + 6):
        for z in range(int(cz) - 5, int(cz) + 6):
            r = math.hypot(x + 0.5 - cx, z + 0.5 - cz)
            shade = M_HI if (x + 0.5 - cx) < -1.0 else (M_DARK if (x + 0.5 - cx) > 1.4 else M_MAIN)
            if r <= 2.6:
                for h in range(base, top):
                    g.set(x, h, z, M_MID if h % 9 == 0 else shade)
            if r <= 3.7:
                roof = house.roof_top(x)
                for h in range(roof - 1, roof + 2):
                    g.set(x, h, z, M_MID)
            if r <= 4.6:
                g.set(x, top + 2, z, M_DARK if r > 3.6 else M_MAIN)
            if r <= 3.0:
                g.set(x, top + 3, z, M_MAIN)
            if r <= 1.6:
                g.set(x, top + 4, z, M_HI)
    for x in range(int(cx) - 1, int(cx) + 2):
        for z in range(int(cz) - 1, int(cz) + 2):
            for h in range(top, top + 2):
                g.set(x, h, z, M_DARK)


def green_door(g, face, x0=5, x1=33, panel_h=38):
    """The art's closed green plank door, 3 px deep in a gold-trimmed frame."""
    px0, px1 = x0 + 4, x1 - 4
    for x in range(px0, px1 + 1):
        for h in range(0, panel_h + 1):
            g.set(x, h, face, 0)
            g.set(x, h, face - 1, 0)
            g.set(x, h, face - 2, 0)
            u = x - px0
            if u % 7 == 0:
                c = D_SHADE
            elif u % 7 == 1 or h in (6, 7, panel_h - 6, panel_h - 5):
                c = D_LIGHT
            else:
                c = D_MAIN if h3(x, h // 4, 0, 61) > 0.2 else D_LIGHT
            if h in (8, panel_h - 4):
                c = D_SHADE
            g.set(x, h, face - 3, c)
            g.set(x, h, face - 4, D_SHADE)
        g.set(x, 0, face, ST_SHADE)
        g.set(x, 0, face - 1, ST_SHADE)
        g.set(x, 0, face - 2, ST_SHADE)
    for h in range(16, 21):  # knob plate and knob
        g.set(px1 - 3, h, face - 2, M_MAIN)
    g.set(px1 - 3, 18, face - 1, M_HI)
    g.set(px1 - 4, 18, face - 1, ST_HI)
    for h in range(0, panel_h + 5):
        for x, c in ((x0, GLINT), (x0 + 1, HI), (x0 + 2, MAIN), (x0 + 3, SHADE),
                     (x1 - 3, HI), (x1 - 2, MAIN), (x1 - 1, MID), (x1, SHADE)):
            g.set(x, h, face + 1, c)
            g.set(x, h, face, c)
    for x in range(x0 - 1, x1 + 2):
        for h, c in ((panel_h + 1, SHADE), (panel_h + 2, MAIN), (panel_h + 3, HI),
                     (panel_h + 4, HI), (panel_h + 5, GLINT)):
            g.set(x, h, face + 1, c)
            g.set(x, h, face, c)
        g.set(x, panel_h + 5, face + 2, GLINT)


def stone_step(g, x0, x1, z0, z1, height=3):
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            for h in range(0, height):
                edge = x in (x0, x1) or z == z1
                if h == height - 1:
                    c = ST_MAIN if edge else ST_HI
                    if h3(x, z, 0, 41) > 0.88:
                        c = ST_SPECK if not edge else ST_SHADE
                else:
                    c = ST_SHADE if h3(x, z, h, 42) > 0.2 else ST_SPECK
                g.set(x, h, z, c)


FARM = House(-8, 79, -24, 39, 35.5, 90.0, 0.95, (60.5, -19.5, 86), 1)
WIDE = House(-40, 79, -24, 39, 19.5, 104.0, 0.95, (58.5, -16.5, 98), 71)


def build_house(house, windows):
    g = house.grid()
    house_walls(g, house)
    house_roof(g, house)
    cx, cz, top = house.chimney
    stove_pipe(g, house, cx, cz, top)
    for x0, x1 in windows:
        window_front(g, x0 + 1, x1 - 1, 10, 40, house.front)
    window_side(g, house.x0, -1, house.back + 10, house.back + 32, 12, 34)
    green_door(g, house.front)
    stone_step(g, 8, 31, house.front + 1, house.front + 8)
    return g


# ------------------------------------------------------------------ the annex

ANNEX_X0, ANNEX_X1, ANNEX_BACK, ANNEX_FRONT = 0, 55, -4, 39
ANNEX_TO_FARM = (80, -8)  # annex anchor (4,110) is 10 tiles east, 1 row north of the farm anchor (-6,111)


def annex_roof_h(z):
    """Shed roof falling 47 -> 42 px from its back to its front edge."""
    return int(round(47 - (z - (ANNEX_BACK - 2)) * 5.0 / (ANNEX_FRONT + 4 - (ANNEX_BACK - 2))))


def under_farm_roof(x, h):
    """The farm roof's east overhang already covers these voxels: leave them to it."""
    fx = x + ANNEX_TO_FARM[0]
    return fx <= FARM.x1 + 6 and h >= FARM.roof_top(fx) - 3


def build_annex():
    g = Grid(ANNEX_X0, ANNEX_BACK - 2, 60, 50, 50)
    for x in range(ANNEX_X0, ANNEX_X1 + 1):
        for z in range(ANNEX_BACK, ANNEX_FRONT + 1):
            outer = z in (ANNEX_BACK, ANNEX_FRONT) or x == ANNEX_X1
            for h in range(0, annex_roof_h(z) - 1):
                if under_farm_roof(x, h):
                    continue
                if h <= 1:
                    c = SILL if h == 0 else GROOVE
                elif z >= ANNEX_FRONT - 2:
                    c = plank(x + 100, h, 81)
                elif x >= ANNEX_X1 - 2:
                    c = plank(-z + 100, h, 82)
                else:
                    c = plank(x + 100, h, 83)
                if outer and h > 1 and c == GROOVE:
                    continue
                g.set(x, h, z, c)
    for x0, z0 in ((ANNEX_X1 - 2, ANNEX_FRONT - 2), (ANNEX_X1 - 2, ANNEX_BACK - 1)):
        for x in range(x0, x0 + 4):
            for z in range(z0, z0 + 4):
                for h in range(0, annex_roof_h(z) - 1):
                    r = h3(x, h // 3, z, 85)
                    c = SHADE if r < 0.3 else (MAIN if r > 0.75 else MID)
                    g.set(x, h, z, SILL if h <= 1 else c)
    # Shed roof: the art's staggered 16x8 px shingles, brown with a dark shadow seam.
    for z in range(ANNEX_BACK - 2, ANNEX_FRONT + 5):
        top = annex_roof_h(z)
        d = z - (ANNEX_BACK - 2)
        course, frac = d // 8, d % 8
        for x in range(ANNEX_X0, ANNEX_X1 + 5):
            if under_farm_roof(x, top - 1):
                continue
            joint = (x + (course % 2) * 8) % 16 == 0
            r = h3(course, (x + (course % 2) * 8) // 16, 0, 87)
            body = W_MAIN if r > 0.3 else W_MID
            if frac == 7 or joint:
                body = W_SEAM
            elif frac == 0 and r > 0.5:
                body = W_HI
            elif h3(x, z, 0, 88) > 0.93:
                body = W_MID
            lip = 1 if frac >= 6 else 0  # each course's lower edge laps over the next
            for h in range(top - 1, top + 1 + lip):
                g.set(x, h, z, body if h >= top else W_MID)
            if z >= ANNEX_FRONT + 3:
                g.set(x, top - 1, z, BARGE if z == ANNEX_FRONT + 4 else HI)
                g.set(x, top - 2, z, SHADE)
            if x >= ANNEX_X1 + 3:
                g.set(x, top - 1, z, BARGE if x == ANNEX_X1 + 4 else MID)
    window_front(g, 9, 38, 10, 34, ANNEX_FRONT)
    return g


# ------------------------------------------------------------------- the silo

SILO_CX, SILO_CZ, SILO_R, SILO_H, SILO_CONE = 40.0, -38.5, 46.0, 136, 30


def silo_brick(x, h, z):
    """8 px brick courses, 16 px bricks staggered half a brick per course."""
    a = math.atan2(z + 0.5 - SILO_CZ, x + 0.5 - SILO_CX)
    arc = a * SILO_R
    course = h // 8
    u = arc + (course % 2) * 8
    if h % 8 == 0 or int(math.floor(u)) % 16 == 0:
        return MORTAR if h3(int(u), h, course, 91) > 0.15 else CONC_DARK
    brick = int(math.floor(u / 16))
    r = h3(brick, course, 0, 92)
    side = math.cos(a)  # -1 on the west, lit side of the art
    if side < -0.45:
        c = B_HI if r > 0.55 else B_MAIN
    elif side < 0.45:
        c = B_MAIN if r > 0.4 else B_MID
    else:
        c = B_MID if r > 0.45 else B_SHADE
    if h % 8 == 7 and c in (B_HI, B_MAIN):
        c = B_MID  # the course's shaded bottom edge
    return c


def build_silo():
    g = Grid(-8, -88, 98, 98, SILO_H + SILO_CONE + 5)
    for x in range(-8, 90):
        for z in range(-88, 10):
            r = math.hypot(x + 0.5 - SILO_CX, z + 0.5 - SILO_CZ)
            if r <= SILO_R + 2.0:  # concrete footing
                for h in range(0, 4):
                    c = CONC if h3(x, z, h, 93) > 0.25 else CONC_DARK
                    g.set(x, h, z, CONC_HI if h == 3 and r > SILO_R else c)
            if r <= SILO_R:
                for h in range(4, SILO_H - 4):
                    g.set(x, h, z, silo_brick(x, h, z))
            if r <= SILO_R + 1.0:  # top band
                for h in range(SILO_H - 4, SILO_H):
                    g.set(x, h, z, MORTAR if h == SILO_H - 4 else (B_SHADE if h3(x, z, h, 94) > 0.3 else B_MID))
            # Cone: speckled weathered roof from the eave ring to the apex.
            cone_r = SILO_R + 2.5
            if r <= cone_r:
                top = SILO_H + int(SILO_CONE * (1.0 - r / cone_r))
                for h in range(max(SILO_H, top - 3), top + 1):
                    n = h3(x, h, z, 95)
                    if r > cone_r - 1.5:
                        c = M_DARK
                    elif n > 0.85:
                        c = CONC
                    elif n > 0.55:
                        c = B_MID
                    elif n > 0.2:
                        c = B_SHADE
                    else:
                        c = MORTAR
                    g.set(x, h, z, c)
            if r <= 3.5:  # vent cap on the apex
                for h in range(SILO_H + SILO_CONE - 1, SILO_H + SILO_CONE + 4):
                    g.set(x, h, z, M_HI if (x + 0.5 - SILO_CX) < 0 else M_MAIN)
            if r <= 5.0:
                g.set(x, SILO_H + SILO_CONE + 1, z, M_DARK)
    return g


# ------------------------------------------------------------------ hay stack

def bale(g, x0, x1, z0, z1, h0, h1, along_x, seed):
    """A tied straw bale: rounded edges, straw streaks along its length, two twine bands."""
    length = (x1 - x0 + 1) if along_x else (z1 - z0 + 1)
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            for h in range(h0, h1 + 1):
                ex = x in (x0, x1)
                ez = z in (z0, z1)
                eh = h in (h0, h1)
                if (ex + ez + eh) >= 2 and not (h == h0 and not (ex and ez)):
                    continue  # rounded edges; the bottom keeps its full footprint
                u = (x - x0) if along_x else (z - z0)
                v = (z - z0) if along_x else (x - x0)
                if u in (length // 4, length // 4 + 1, length - 1 - length // 4, length - 2 - length // 4):
                    c = TWINE if (u + h) % 3 else TWINE_HI
                else:
                    n = h3(v, h, u // 5, seed)
                    c = S_MAIN if n > 0.5 else (S_MID if n > 0.2 else S_SHADE)
                    if h3(x, h, z, seed + 1) > 0.9:
                        c = S_HI
                    if h == h1 and n > 0.75:
                        c = S_HI
                    if h <= h0 + 1:
                        c = S_SHADE if n > 0.3 else S_MID
                g.set(x, h, z, c)


def build_hay():
    g = Grid(-26, -34, 52, 44, 30)
    bale(g, -24, -1, -32, -9, 0, 13, False, 101)
    bale(g, 0, 23, -32, -9, 0, 13, False, 103)
    bale(g, -8, 15, -30, -11, 14, 27, True, 105)
    bale(g, -7, 14, -8, 7, 0, 13, True, 107)
    return g


# ------------------------------------------------------------------ pitchfork

def build_pitchfork():
    g = Grid(-6, -9, 32, 30, 24)
    head = (6.0, 9.0, 1.0)
    top = (22.0, -4.0, 20.0)
    dx, dz, dh = top[0] - head[0], top[1] - head[1], top[2] - head[2]
    length = math.sqrt(dx * dx + dz * dz + dh * dh)
    steps = int(length * 3)
    for i in range(steps + 1):
        t = i / steps
        x, z, h = head[0] + dx * t, head[1] + dz * t, head[2] + dh * t
        c = TWINE if h3(int(t * 40), 0, 0, 111) > 0.3 else GROOVE
        for ox in (0, 1):
            g.set(int(math.floor(x)) + ox, int(math.floor(h)), int(math.floor(z)), c)
    # Ferrule and crossbar, perpendicular to the handle on the ground.
    flat = math.hypot(dx, dz)
    ux, uz = dx / flat, dz / flat
    px, pz = -uz, ux
    for s in range(-4, 5):
        g.set(int(math.floor(head[0] + px * s)), 1, int(math.floor(head[1] + pz * s)), ST_SHADE)
        g.set(int(math.floor(head[0] + px * s)), 0, int(math.floor(head[1] + pz * s)), M_MID)
    for t in range(0, 3):
        g.set(int(math.floor(head[0] + ux * t)), 2, int(math.floor(head[1] + uz * t)), M_MAIN)
    # Four tines running away from the handle, tips curling up.
    for s in (-4, -1, 2, 4):
        for t in range(1, 10):
            x = head[0] + px * s - ux * t
            z = head[1] + pz * s - uz * t
            h = 0 if t < 8 else t - 7
            c = ST_HI if t < 4 else (ST_MAIN if t < 8 else ST_SHADE)
            g.set(int(math.floor(x)), h, int(math.floor(z)), c)
    return g


# ------------------------------------------------------------------ split log

def build_log():
    """A split log lying east-west: furrowed bark, pale end grain with growth rings."""
    g = Grid(-16, -8, 32, 16, 15)
    cz, ch, rad = 0.0, 7.0, 7.3
    for x in range(-16, 16):
        for z in range(-8, 8):
            for h in range(0, 15):
                dz, dh = z + 0.5 - cz, h + 0.5 - ch
                r = math.hypot(dz, dh)
                if r > rad:
                    continue
                end = x in (-16, 15)
                if end:
                    ring = int(r * 1.3 + h3(x, z, h, 121) * 0.6)
                    c = S_SHADE if ring % 3 == 0 else (TWINE_HI if r > rad - 1.2 else S_MID)
                    if r < 1.0:
                        c = TWINE
                    if h3(x, z, h, 122) > 0.93:
                        c = S_SHADE  # radial checks in the cut face
                elif r > rad - 1.5:
                    furrow = (int(math.atan2(dh, dz) * 9) + (x // 6)) % 3 == 0
                    n = h3(x // 2, z, h, 123)
                    c = GROOVE if furrow else (TWINE if n > 0.35 else MID)
                    if dh > 3.5 and n > 0.8:
                        c = MAIN  # sunlit bark ridges along the top
                else:
                    c = SHADE
                g.set(x, h, z, c)
    return g


def main():
    models = (
        ("farm_house", build_house(FARM, ((40, 71),))),
        ("farm_house_wide", build_house(WIDE, ((-32, -1), (40, 71)))),
        ("farm_house_annex", build_annex()),
        ("farm_silo", build_silo()),
        ("farm_hay_stack", build_hay()),
        ("farm_pitchfork", build_pitchfork()),
        ("farm_log", build_log()),
    )
    for name, g in models:
        sub = "buildings" if name.startswith(("farm_house", "farm_silo")) else "props"
        path = os.path.join("assets", "models", sub, name + ".vox")
        data = hollow_interior(g.sx, g.sy, g.sz, g.data)
        n = write_vox(path, g.sx, g.sy, g.sz, data, PALETTE)
        ox, oy, oz = g.origin()
        print(f"wrote {path} ({g.sx}x{g.sy}x{g.sz}, {n} voxels) origin={fmt(ox)},{oy},{fmt(oz)}")


# ------------------------------------------------------------------ the chimneys' smoke

SMOKE_FRAMES = 6
SMOKE = [(255, 255, 255, 215), (255, 252, 246, 175), (252, 246, 238, 140), (246, 238, 230, 105)]


def smoke(phase):
    """Puffs rising from a chimney's mouth, a step of the way for each phase: the last leads to the first.
    As drawn, 16 px wide and 52 high, white at the mouth, loose at the top."""
    g = RgbGrid(18, 18, 58, glow=SMOKE)
    step = 7.5
    for i in range(8):
        up = (i + phase) * step
        way = up / (7.8 * step)
        if way >= 1:
            continue
        swell = min(1, .28 + 1.9 * way)
        radius = 6.4 * swell * (1 if way < .72 else math.cos((way - .72) / .28 * math.pi / 2)**.7)
        turn = 2.4 * i
        for side in (0, 1):  # two puffs beside each other, turned a little against the last two
            off = radius * .42 * (1 if side else -1)
            cx = 7.5 + 2.2 * math.sin(way * 7) * way + off * math.cos(turn)
            cy = 8.5 + 1.4 * math.sin(way * 5 + 1) * way + off * math.sin(turn)
            size = radius * (.86 if side else .72)
            tone = SMOKE[min(3, int(way * 5))]
            for x in range(18):
                for y in range(18):
                    for z in range(58):
                        d = math.hypot(x - cx, y - cy, (z - up - 1) * .95)
                        if d <= size and g.get(x, y, z) is None:
                            g.set(x, y, z, tone)
    return g


def build_smoke():
    for frame in range(SMOKE_FRAMES):
        g = smoke(frame / SMOKE_FRAMES)
        path = f"assets/models/props/farm/chimney_smoke_{frame}.vox"
        print(path, write_vox(path, *g.done()), "voxels")


if __name__ == "__main__":
    main()
    build_smoke()
