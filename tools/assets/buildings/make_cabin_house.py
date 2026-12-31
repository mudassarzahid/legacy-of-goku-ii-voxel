#!/usr/bin/env python3
"""Generate the wooden log cabin exterior (assets/models/buildings/cabin_house.vox).

Run from the repository root:
  python3 tools/assets/buildings/make_cabin_house.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

WX0, WZ_S = 536, -589
SX, SY, SZ = 156, 72, 100

PALETTE = [
    (98, 57, 32),     # 1: plank groove
    (139, 82, 41),    # 2: plank shade
    (189, 106, 41),   # 3: plank mid
    (205, 131, 82),   # 4: plank main
    (230, 164, 65),   # 5: plank highlight
    (230, 189, 65),   # 6: trim glint
    (72, 40, 22),     # 7: sill / deep shadow
    (214, 140, 76),   # 8: main roof light
    (196, 116, 52),   # 9: main roof main
    (172, 98, 65),    # 10: main roof mid
    (139, 82, 41),    # 11: main roof shade
    (98, 57, 32),     # 12: main roof seam
    (172, 98, 65),    # 13: wing roof highlight
    (139, 82, 41),    # 14: wing roof main
    (124, 72, 38),    # 15: wing roof mid
    (98, 57, 32),     # 16: wing roof seam
    (41, 41, 41),     # 17: glass dark      (windows=17-20 glow at night)
    (65, 65, 65),     # 18: glass mid
    (98, 74, 65),     # 19: glass streak
    (131, 106, 82),   # 20: glass glint
    (222, 222, 222),  # 21: stone highlight
    (189, 189, 189),  # 22: stone main
    (156, 156, 156),  # 23: stone shade
    (128, 128, 132),  # 24: stone speck
    (28, 18, 12),     # 25: interior dark
    (70, 42, 24),     # 26: interior floor
    (48, 30, 18),     # 27: interior wall
    (196, 198, 204),  # 28: metal highlight
    (150, 152, 160),  # 29: metal main
    (112, 114, 122),  # 30: metal mid
    (74, 76, 84),     # 31: metal dark
    (238, 196, 96),   # 32: barge board top
    (120, 68, 34),    # 33: ridge cap
]
(GROOVE, SHADE, MID, MAIN, HI, GLINT, SILL, R_LIGHT, R_MAIN, R_MID, R_SHADE, R_SEAM,
 W_HI, W_MAIN, W_MID, W_SEAM, G_DARK, G_MID, G_STREAK, G_GLINT,
 ST_HI, ST_MAIN, ST_SHADE, ST_SPECK, INT_DARK, INT_FLOOR, INT_WALL,
 M_HI, M_MAIN, M_MID, M_DARK, BARGE, RIDGE) = range(1, 34)

# Main block and wing (inclusive voxel ranges, world px).
MX0, MX1, MZ0, MZ1 = 544, 635, -656, -601
WGX0, WGX1, WGZ0, WGZ1 = 636, 687, -640, -601
MAIN_RIDGE_X, MAIN_RIDGE_H, MAIN_SLOPE = 590.0, 78.0, 0.857
WING_RIDGE_Z, WING_RIDGE_H, WING_SLOPE = -620.0, 68.0, 1.1
DOOR_X0, DOOR_X1, DOOR_H, DOOR_BACK = 560, 583, 31, -640


class Grid:
    def __init__(self):
        self.data = bytearray(SX * SY * SZ)

    @staticmethod
    def index(wx, h, wz):
        vx, vy = wx - WX0, WZ_S - wz
        if 0 <= vx < SX and 0 <= vy < SY and 0 <= h < SZ:
            return (h * SY + vy) * SX + vx
        return -1

    def set(self, wx, h, wz, c):
        i = self.index(wx, h, wz)
        if i >= 0:
            self.data[i] = c

    def get(self, wx, h, wz):
        i = self.index(wx, h, wz)
        return self.data[i] if i >= 0 else 0


def main_roof_top(wx):
    return int(MAIN_RIDGE_H - abs(wx + 0.5 - MAIN_RIDGE_X) * MAIN_SLOPE)


def wing_roof_top(wz):
    return int(WING_RIDGE_H - abs(wz + 0.5 - WING_RIDGE_Z) * WING_SLOPE)


def plank(u, h, seed):
    """Vertical board siding: 6 px boards, dark groove, lit edge, streaked grain."""
    board, col = u // 6, u % 6
    if col == 0:
        return GROOVE
    if col == 1:
        return SHADE
    if col == 5:
        return HI if h3(u, h, seed + 1) > 0.25 else MAIN
    tone = MAIN if h3(board, seed, 3) > 0.45 else MID
    grain = h3(u, h // 5 + board, seed)
    if grain < 0.10:
        return SHADE
    if grain > 0.90:
        return HI
    return tone


def wall_colour(wx, h, wz, faces, seed):
    """Colour a wall voxel by the face it shows on: (front_z, back_z, west_x, east_x)."""
    front, back, west, east = faces
    if h <= 1:
        return SILL if h == 0 else GROOVE
    if wz >= front - 2:
        return plank(wx - WX0, h, seed)
    if wz <= back + 2:
        return plank(wx - WX0, h, seed + 10)
    if west is not None and wx <= west + 2:
        return plank(-wz, h, seed + 20)
    if east is not None and wx >= east - 2:
        return plank(-wz, h, seed + 30)
    return MAIN


def build_main_block(g):
    faces = (MZ1, MZ0, MX0, MX1)
    for wx in range(MX0, MX1 + 1):
        top = main_roof_top(wx) - 3
        for wz in range(MZ0, MZ1 + 1):
            outer = wz in (MZ0, MZ1) or wx in (MX0, MX1)
            for h in range(0, top + 1):
                c = wall_colour(wx, h, wz, faces, 1)
                # Recessed board grooves on the outermost layer.
                if outer and h > 1 and c == GROOVE:
                    continue
                g.set(wx, h, wz, c)


def build_wing_block(g):
    faces = (WGZ1, WGZ0, None, WGX1)
    for wz in range(WGZ0, WGZ1 + 1):
        top = wing_roof_top(wz) - 3
        for wx in range(WGX0, WGX1 + 1):
            outer = wz in (WGZ0, WGZ1) or wx == WGX1
            for h in range(0, top + 1):
                c = wall_colour(wx, h, wz, faces, 41)
                if outer and h > 1 and c == GROOVE:
                    continue
                g.set(wx, h, wz, c)


def corner_post(g, x0, z0, top, seed):
    """4x4 corner post standing 1 px proud of both walls it joins."""
    for wx in range(x0, x0 + 4):
        for wz in range(z0, z0 + 4):
            for h in range(0, top + 1):
                edge = wx in (x0, x0 + 3) and wz in (z0, z0 + 3)
                r = h3(wx, h // 3, wz, seed)
                c = MID if edge else (SHADE if r < 0.3 else (MAIN if r > 0.75 else MID))
                if h <= 1:
                    c = SILL
                g.set(wx, h, wz, c)


def eave_beam(g, x0, x1, z0, z1, h):
    for wx in range(x0, x1 + 1):
        for wz in range(z0, z1 + 1):
            g.set(wx, h, wz, SHADE)
            g.set(wx, h + 1, wz, MID if h3(wx, wz, 0, 7) > 0.3 else SHADE)


def build_main_roof(g):
    for wx in range(MX0 - 6, MX1 + 7):
        d = abs(wx + 0.5 - MAIN_RIDGE_X)
        top = main_roof_top(wx)
        course = int(d / 5.2)
        frac = d - course * 5.2
        for wz in range(MZ0 - 4, MZ1 + 5):
            if wx > MX1 and wz >= WGZ0 - 2:
                continue  # the wing owns the eave east of the main block
            stagger = (wz + (course % 2) * 4) // 8
            r = h3(course, stagger, 0, 11)
            body = R_LIGHT if r > 0.66 else (R_MAIN if r > 0.25 else R_MID)
            if (wz + (course % 2) * 4) % 8 == 0:
                body = R_SHADE
            lip = frac > 4.1
            if lip:
                body = R_SEAM if frac > 4.7 else R_SHADE
            if d < 2.0:
                body = RIDGE
            elif h3(wx, wz, top, 12) > 0.94:
                body = R_SHADE
            thick_top = top + (1 if (lip or d < 2.0) else 0)
            for h in range(top - 2, thick_top + 1):
                c = body if h >= top else R_SHADE
                g.set(wx, h, wz, c)
            # Barge boards along the front and back gable edges.
            if wz >= MZ1 + 3 or wz <= MZ0 - 3:
                for i, c in enumerate((BARGE, HI, MID, SHADE)):
                    g.set(wx, top - i + 1, wz, c)
            # Fascia under the side eaves.
            if wx in (MX0 - 6, MX0 - 5, MX1 + 5, MX1 + 6):
                g.set(wx, top - 3, wz, SHADE)


def build_wing_roof(g):
    for wz in range(WGZ0 - 2, WGZ1 + 3):
        d = abs(wz + 0.5 - WING_RIDGE_Z)
        top = wing_roof_top(wz)
        course = int(d / 5.0)
        frac = d - course * 5.0
        for wx in range(600, WGX1 + 4):
            main_top = main_roof_top(wx) if wx <= MX1 + 6 else -1
            if wx <= MX1 and top <= main_top + 1:
                continue  # inside the main roof: the valley
            joint = (wx + (course % 2) * 5) % 10 == 0
            r = h3(course, (wx + (course % 2) * 5) // 10, 0, 21)
            body = W_HI if r > 0.7 else (W_MAIN if r > 0.2 else W_MID)
            if frac > 4.0:
                body = W_SEAM
            elif frac > 3.3 or joint:
                body = W_MID if not joint else W_SEAM
            if d < 1.5:
                body = RIDGE
            thick_top = top + (1 if (frac > 4.0 or d < 1.5) else 0)
            lo = top - 2 if wx > MX1 else max(main_top, 0)
            for h in range(lo, thick_top + 1):
                g.set(wx, h, wz, body if h >= top else W_MID)
            if wx >= WGX1 + 2:
                for i, c in enumerate((BARGE, HI, MID, SHADE)):
                    g.set(wx, top - i + 1, wz, c)
            if wz in (WGZ0 - 2, WGZ1 + 2) and wx > MX1:
                g.set(wx, top - 3, wz, SHADE)


def window_front(g, x0, x1, h0, h1, face):
    """Square framed 4-pane window on a south face whose outer layer is `face`."""
    xm, hm = (x0 + x1) // 2, (h0 + h1) // 2
    for wx in range(x0, x1 + 1):
        for h in range(h0, h1 + 1):
            border = wx < x0 + 2 or wx > x1 - 2 or h < h0 + 2 or h > h1 - 2
            if border:
                if h > h1 - 2 or wx < x0 + 2:
                    c = GLINT if (h == h1 or wx == x0) else HI
                else:
                    c = SHADE if (h == h0 or wx == x1) else HI
                g.set(wx, h, face + 1, c)
                g.set(wx, h, face, c)
                continue
            mullion = wx in (xm, xm + 1) or h in (hm, hm + 1)
            g.set(wx, h, face + 1, 0)
            if mullion:
                g.set(wx, h, face, HI if (wx == xm or h == hm + 1) else SHADE)
                g.set(wx, h, face - 1, SHADE)
            else:
                g.set(wx, h, face, 0)
                s = (wx + h) % 11
                if s in (0, 1):
                    c = G_STREAK
                elif s == 2:
                    c = G_GLINT
                else:
                    c = G_MID if h3(wx, h, 0, 31) > 0.55 else G_DARK
                g.set(wx, h, face - 1, c)
                g.set(wx, h, face - 2, G_DARK)
    # Sill: 2 px proud.
    for wx in range(x0 - 1, x1 + 2):
        g.set(wx, h0 - 1, face + 1, SHADE)
        g.set(wx, h0 - 1, face + 2, SHADE)
        g.set(wx, h0, face + 2, HI)


def window_side(g, wx_face, outward, z0, z1, h0, h1):
    """Smaller 4-pane window on an east/west face (outer layer x = wx_face)."""
    zm, hm = (z0 + z1) // 2, (h0 + h1) // 2
    for wz in range(z0, z1 + 1):
        for h in range(h0, h1 + 1):
            border = wz < z0 + 2 or wz > z1 - 2 or h < h0 + 2 or h > h1 - 2
            if border:
                c = HI if h > h0 + 1 else SHADE
                g.set(wx_face, h, wz, c)
                g.set(wx_face + outward, h, wz, c)
                continue
            if wz in (zm, zm + 1) or h in (hm, hm + 1):
                g.set(wx_face, h, wz, HI)
                continue
            g.set(wx_face, h, wz, 0)
            s = (h - wz) % 11
            c = G_STREAK if s in (0, 1) else (G_MID if h3(wz, h, 0, 33) > 0.55 else G_DARK)
            g.set(wx_face - outward, h, wz, c)
    for wz in range(z0 - 1, z1 + 2):
        g.set(wx_face + outward, h0 - 1, wz, SHADE)
        g.set(wx_face + 2 * outward, h0 - 1, wz, SHADE)


def build_doorway(g):
    # Carve the opening and a dark passage as deep as the walk map's open door cells.
    for wz in range(DOOR_BACK, MZ1 + 1):
        for wx in range(DOOR_X0, DOOR_X1 + 1):
            for h in range(1, DOOR_H + 1):
                g.set(wx, h, wz, 0)
            plank_floor = (wx - DOOR_X0) % 6 == 0
            g.set(wx, 0, wz, INT_DARK if plank_floor else INT_FLOOR)
        if wz <= MZ1 - 3:
            for h in range(0, DOOR_H + 2):
                g.set(DOOR_X0 - 1, h, wz, INT_WALL)
                g.set(DOOR_X1 + 1, h, wz, INT_WALL)
            for wx in range(DOOR_X0, DOOR_X1 + 1):
                g.set(wx, DOOR_H + 1, wz, INT_WALL)
    for wx in range(DOOR_X0 - 1, DOOR_X1 + 2):
        for h in range(0, DOOR_H + 2):
            g.set(wx, h, DOOR_BACK - 1, INT_DARK)
    # Frame: jambs and a wide lintel 1 px proud of the wall.
    face = MZ1 + 1
    for h in range(0, DOOR_H + 4):
        for wx, c in ((DOOR_X0 - 3, HI), (DOOR_X0 - 2, MAIN), (DOOR_X0 - 1, SHADE),
                      (DOOR_X1 + 1, HI), (DOOR_X1 + 2, MAIN), (DOOR_X1 + 3, SHADE)):
            g.set(wx, h, face, c)
            g.set(wx, h, face - 1, c)
    for wx in range(DOOR_X0 - 4, DOOR_X1 + 5):
        for h, c in ((DOOR_H + 1, SHADE), (DOOR_H + 2, MAIN), (DOOR_H + 3, HI),
                     (DOOR_H + 4, HI), (DOOR_H + 5, GLINT)):
            g.set(wx, h, face, c)
            g.set(wx, h, face - 1, c)
        g.set(wx, DOOR_H + 5, face + 1, GLINT)


def build_step(g):
    for wz in range(MZ1 + 1, MZ1 + 13):
        for wx in range(DOOR_X0, DOOR_X1 + 1):
            for h in range(0, 3):
                edge = wx in (DOOR_X0, DOOR_X1) or wz == MZ1 + 12
                if h == 2:
                    c = ST_MAIN if edge else ST_HI
                    if h3(wx, wz, 0, 41) > 0.88:
                        c = ST_SPECK if not edge else ST_SHADE
                else:
                    c = ST_SHADE if h3(wx, wz, h, 42) > 0.2 else ST_SPECK
                g.set(wx, h, wz, c)


def build_chimney(g, cx, cz):
    """Metal stove pipe through the east roof slope with a flashing collar and rain hat."""
    base = main_roof_top(int(cx)) - 3
    for wx in range(int(cx) - 5, int(cx) + 6):
        for wz in range(int(cz) - 5, int(cz) + 6):
            r = math.hypot(wx + 0.5 - cx, wz + 0.5 - cz)
            shade = M_HI if (wx + 0.5 - cx) < -1.0 else (M_DARK if (wx + 0.5 - cx) > 1.4 else M_MAIN)
            if r <= 2.6:
                for h in range(base, 93):
                    c = M_MID if h % 9 == 0 else shade
                    g.set(wx, h, wz, c)
            if r <= 3.7:
                roof = main_roof_top(wx)
                for h in range(roof - 1, roof + 2):
                    g.set(wx, h, wz, M_MID)
                g.set(wx, 89, wz, M_MID)
            if r <= 4.6:
                g.set(wx, 95, wz, M_DARK if r > 3.6 else M_MAIN)
            if r <= 3.0:
                g.set(wx, 96, wz, M_MAIN)
            if r <= 1.6:
                g.set(wx, 97, wz, M_HI)
    for wx in range(int(cx) - 1, int(cx) + 2):
        for wz in range(int(cz) - 1, int(cz) + 2):
            for h in range(93, 95):
                g.set(wx, h, wz, M_DARK)


def build():
    g = Grid()
    build_main_block(g)
    build_wing_block(g)
    for x0, z0, top in ((MX0 - 1, MZ1 - 2, 39), (MX0 - 1, MZ0 - 1, 39),
                        (WGX1 - 2, WGZ1 - 2, 44), (WGX1 - 2, WGZ0 - 1, 44),
                        (MX1 - 2, MZ0 - 1, 39)):
        corner_post(g, x0, z0, top, x0 + z0)
    eave_beam(g, MX0 - 1, MX0 - 1, MZ0, MZ1, 38)
    eave_beam(g, MX1 + 1, MX1 + 1, MZ0, WGZ0 - 1, 38)
    eave_beam(g, WGX1 + 1, WGX1 + 1, WGZ0, WGZ1, 44)
    build_main_roof(g)
    build_wing_roof(g)
    build_chimney(g, 614.5, -646.5)
    window_front(g, 592, 622, 8, 39, MZ1)
    window_front(g, 641, 671, 8, 39, WGZ1)
    window_side(g, MX0, -1, -640, -616, 12, 34)
    build_doorway(g)
    seat = entrances.indexed(g.data, SX, SY, PALETTE)
    entrances.ajar(seat, DOOR_X0 - WX0, WZ_S - MZ1 + 2, 24, 32, 14, entrances.BOARDS, leaf=entrances.LIME)
    build_step(g)
    return hollow_interior(SX, SY, SZ, g.data)


def main():
    path = os.path.join("assets", "models", "buildings", "cabin_house.vox")
    n = write_vox(path, SX, SY, SZ, build(), PALETTE + entrances.COLORS)
    print(f"wrote {path} ({SX}x{SY}x{SZ}, {n} voxels)")


if __name__ == "__main__":
    main()
