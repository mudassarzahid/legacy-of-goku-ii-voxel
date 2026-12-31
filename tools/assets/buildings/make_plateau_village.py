#!/usr/bin/env python3
"""Generate the plateau village cabins for area 8/32 (plateau_cabin.vox, plateau_cabin_wing.vox).

Reuses the farm house shell from make_farm_village.py with a tan plank door,
raised window, stone step, and hipped east wing on the west house.

Run from the repository root:
  python3 tools/assets/buildings/make_plateau_village.py
"""
import os

from make_cabin_house import (GLINT, GROOVE, HI, M_HI, M_MAIN, MAIN, MID, RIDGE, SHADE, SILL,
                              ST_HI, ST_MAIN, ST_SHADE, W_HI, W_MAIN, W_MID, W_SEAM, plank,
                              window_front, window_side)
from make_farm_village import (FARM, PALETTE, Grid, fmt, house_roof, house_walls, stone_step,
                               stove_pipe)
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

DOOR_POSTS = ((6, 8), (31, 33))
DOOR_PANEL = (9, 30, 39)       # x0, x1, top h
DOOR_LINTEL = (4, 36, 40, 47)  # x0, x1, h0, h1
WINDOW = (41, 72, 16, 46)      # x0, x1, h0, h1
STEP = (8, 31, 40, 47, 6)      # x0, x1, z0, z1, height
# The west house's wing (walls x0, x1, back z, front z) and its roof and window.
WING = (80, 135, -24, 31)
WING_RIDGE_Z, WING_RIDGE_H, WING_SLOPE, WING_HIP_X = 3.5, 74.0, 1.0, 107.5
WING_WINDOW = (88, 119, 8, 39)


def plank_door(g, face):
    """The art's tan plank door: recessed 3 px between dark posts under a lit lintel."""
    px0, px1, top = DOOR_PANEL
    for x in range(px0, px1 + 1):
        u = x - px0
        for h in range(0, top + 1):
            for d in range(0, 3):
                g.set(x, h, face - d, 0)
            if u % 5 == 0:
                c = MID
            elif u % 5 == 1:
                c = GLINT
            else:
                c = HI if h3(x, h // 5, 0, 91) > 0.25 else GLINT
            g.set(x, h, face - 3, c)
            g.set(x, h, face - 4, SHADE)
    g.set(px0 + 2, 21, face - 2, ST_HI)  # knob
    g.set(px0 + 2, 20, face - 2, M_MAIN)
    g.set(px0 + 2, 22, face - 2, M_HI)
    for h0 in (11, 26):  # hinges on the east post side
        for h in range(h0, h0 + 3):
            g.set(px1 - 1, h, face - 2, GROOVE)
            g.set(px1, h, face - 2, GROOVE)
    for x0, x1 in DOOR_POSTS:
        inner = x1 if x1 < px0 else x0  # the post's side facing the panel lies in shadow
        for x in range(x0, x1 + 1):
            c = GROOVE if x == inner else (MID if abs(x - inner) == 2 else SHADE)
            for h in range(0, top + 1):
                g.set(x, h, face + 1, c)
                g.set(x, h, face, c)
    for x in range(px0, px1 + 1):  # shadowed threshold in the recess
        for d in range(0, 3):
            g.set(x, 0, face - d, ST_SHADE)
    lx0, lx1, lh0, lh1 = DOOR_LINTEL
    for x in range(lx0, lx1 + 1):
        for h in range(lh0, lh1 + 1):
            if h == lh1:
                c = GLINT
            elif h == lh0:
                c = SHADE
            elif h == lh0 + 1:
                c = MID
            else:
                c = HI if (x + h) % 7 else MAIN
            g.set(x, h, face + 1, c)
            g.set(x, h, face, c)
        g.set(x, lh1, face + 2, GLINT)
        g.set(x, lh0, face + 2, SHADE)


def white_window(g, x0, x1, h0, h1, face):
    """The west house's 4-pane window: the cabin window's frame and sill in white stone."""
    window_front(g, x0, x1, h0, h1, face)
    recolour = {GLINT: ST_HI, HI: ST_HI, MAIN: ST_MAIN, SHADE: ST_SHADE}
    box = [(x, h, z) for x in range(x0, x1 + 1) for h in range(h0, h1 + 1)
           for z in range(face - 1, face + 2)]
    box += [(x, h, z) for x in range(x0 - 1, x1 + 2) for h in (h0 - 1, h0)
            for z in range(face, face + 3)]
    for x, h, z in box:
        c = g.get(x, h, z)
        if c in recolour:
            g.set(x, h, z, recolour[c])


def wing_roof_top(x, z):
    """Gable along x, hipped at the east end (the art's diagonal east eave)."""
    gable = WING_RIDGE_H - abs(z + 0.5 - WING_RIDGE_Z) * WING_SLOPE
    hip = WING_RIDGE_H - max(0.0, x + 0.5 - WING_HIP_X) * WING_SLOPE
    return int(min(gable, hip))


def build_wing(g, house):
    """The west house's lower east wing: plank walls, a white window, a hipped shingle roof."""
    x0, x1, back, front = WING
    for x in range(x0, x1 + 1):
        for z in range(back, front + 1):
            outer = z in (back, front) or x == x1
            for h in range(0, wing_roof_top(x, z) - 2):
                if h <= 1:
                    c = SILL if h == 0 else GROOVE
                elif z >= front - 2:
                    c = plank(x + 100, h, 81)
                elif z <= back + 2:
                    c = plank(x + 100, h, 82)
                elif x >= x1 - 2:
                    c = plank(-z + 100, h, 83)
                else:
                    c = MAIN
                if outer and h > 1 and c == GROOVE:
                    continue
                g.set(x, h, z, c)
    for cx, cz in ((x1 - 2, front - 2), (x1 - 2, back - 1)):  # corner posts
        for x in range(cx, cx + 4):
            for z in range(cz, cz + 4):
                for h in range(0, wing_roof_top(x1, front) - 3):
                    edge = x in (cx, cx + 3) and z in (cz, cz + 3)
                    r = h3(x, h // 3, z, 85)
                    c = MID if edge else (SHADE if r < 0.3 else (MAIN if r > 0.75 else MID))
                    g.set(x, h, z, SILL if h <= 1 else c)
    for x in range(int(house.ridge_x), x1 + 4):
        for z in range(back - 3, front + 4):
            top = wing_roof_top(x, z)
            if x <= house.x1 + 6 and top <= house.roof_top(x) + 1:
                continue  # under the main roof: the valley
            d = abs(z + 0.5 - WING_RIDGE_Z)
            course = int(d / 5.0)
            frac = d - course * 5.0
            joint = (x + (course % 2) * 5) % 10 == 0
            r = h3(course, (x + (course % 2) * 5) // 10, 0, 87)
            body = W_HI if r > 0.7 else (W_MAIN if r > 0.2 else W_MID)
            if frac > 4.0 or joint:
                body = W_SEAM
            elif frac > 3.3:
                body = W_MID
            hip_line = x + 0.5 > WING_HIP_X and abs(x + 0.5 - WING_HIP_X - d) < 1.0
            if d < 1.5 or hip_line:
                body = RIDGE
            lo = top - 2 if x > house.x1 else max(house.roof_top(x), top - 2)
            for h in range(lo, top + 1):
                g.set(x, h, z, body if h == top else W_MID)
            if z in (back - 3, front + 3) or x == x1 + 3:
                g.set(x, top - 1, z, SHADE)
    white_window(g, *WING_WINDOW, front)


def build_cabin(white=False):
    house = FARM
    if white:  # widened east for the wing
        g = Grid(house.x0 - 6, house.back - 4, WING[1] + 5 - (house.x0 - 6),
                 house.front - house.back + 13, int(house.ridge_h) + 2)
    else:
        g = house.grid()
    house_walls(g, house)
    house_roof(g, house)
    if white:
        build_wing(g, house)
    cx, cz, top = house.chimney
    stove_pipe(g, house, cx, cz, top)
    (white_window if white else window_front)(g, *WINDOW, house.front)
    window_side(g, house.x0, -1, house.back + 10, house.back + 32, 12, 34)
    plank_door(g, house.front)
    stone_step(g, *STEP)
    return g


def main():
    for name, g in (("plateau_cabin", build_cabin()),
                    ("plateau_cabin_wing", build_cabin(white=True))):
        path = os.path.join("assets", "models", "buildings", name + ".vox")
        data = hollow_interior(g.sx, g.sy, g.sz, g.data)
        n = write_vox(path, g.sx, g.sy, g.sz, data, PALETTE)
        ox, oy, oz = g.origin()
        print(f"wrote {path} ({g.sx}x{g.sy}x{g.sz}, {n} voxels) origin={fmt(ox)},{oy},{fmt(oz)}")


if __name__ == "__main__":
    main()
