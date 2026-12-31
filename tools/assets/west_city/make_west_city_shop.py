#!/usr/bin/env python3
"""Generate the West City window shop and east wing (area 4/4) into assets/models/west_city/.

Split into two models to stay within the 256-voxel .vox limit.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_shop.py
"""
import math

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import h3, write_vox_list  # noqa: E402

# Sampled from area 4/4's 2D shop art.
PALETTE = [
    (246, 238, 230),  # 1: cream wall
    (238, 229, 220),  # 2: cream wall shade
    (255, 255, 255),  # 3: white
    (222, 222, 222),  # 4: light grey
    (189, 189, 189),  # 5: grey
    (156, 156, 156),  # 6: mid grey
    (123, 123, 123),  # 7: dark grey (eave shadow, mullion edge)
    (189, 115, 255),  # 8: purple roof
    (175, 102, 242),  # 9: purple roof shade / panel seam
    (222, 180, 255),  # 10: lilac fascia
    (238, 213, 255),  # 11: pale lilac fascia lip
    (123, 0, 255),    # 12: violet fascia end shade
    (0, 0, 123),      # 13: navy fascia slit / end edge
    (0, 189, 0),      # 14: frame green
    (24, 255, 24),    # 15: frame green lit
    (148, 255, 148),  # 16: frame green highlight
    (32, 98, 255),    # 17: glass deep blue
    (24, 139, 255),   # 18: glass blue
    (32, 189, 255),   # 19: glass light blue
    (90, 172, 255),   # 20: glass soft blue
    (32, 213, 255),   # 21: glass streak
    (148, 205, 255),  # 22: glass streak pale
    (0, 0, 255),      # 23: glass fleck
    (0, 156, 0),      # 24: awning green shade
    (41, 41, 41),     # 25: doorway dark / sign ink
    (90, 90, 90),     # 26: doorway floor
    (255, 255, 0),    # 27: sign yellow
    (189, 106, 41),   # 28: sign frame
    (139, 82, 41),    # 29: sign frame dark
    (230, 164, 65),   # 30: sign frame lit
    (255, 0, 0),      # 31: mouth red
    (189, 0, 0),      # 32: mouth dark
    (255, 148, 148),  # 33: tongue pink
    (255, 90, 90),    # 34: tongue
    (98, 57, 32),     # 35: sign underside
    (208, 208, 214),  # 36: roof vent metal
    (128, 128, 138),  # 37: roof vent shadow
    (172, 122, 250),  # 38: fascia end in shade
]
GLASS = range(17, 24)   # windows=17-23 in the pack line

WALL_H = 57             # top of the cream wall
ROOF_H = 70             # top of the fascia and the flat roof
OVER = 3                # fascia overhang past the walls
BACK = 304              # north face of both blocks (world z px)
WIN_Z = (6, 42)         # window frame bottom/top (outer)


class Grid:
    """Voxels addressed in world px: x east, z south, h up."""

    def __init__(self, x0, x1, z0, z1, height):
        self.x0, self.z1 = x0, z1
        self.sx, self.sy, self.sz = x1 - x0, z1 - z0, height
        self.vox = {}

    def put(self, x, z, h, c):
        vx, vy = x - self.x0, self.z1 - 1 - z
        if 0 <= vx < self.sx and 0 <= vy < self.sy and 0 <= h < self.sz:
            self.vox[(vx, vy, h)] = c

    def drop(self, x, z, h):
        self.vox.pop((x - self.x0, self.z1 - 1 - z, h), None)

    def write(self, path, palette=PALETTE):
        voxels = [(x, y, z, c) for (x, y, z), c in sorted(self.vox.items())]
        count = write_vox_list(path, self.sx, self.sy, self.sz, voxels, palette)
        print(f"wrote {path}: {self.sx}x{self.sy}x{self.sz}, {count} voxels")


def rounded(x0, x1, z0, z1, r):
    """Plan test for a rectangle [x0, x1) x [z0, z1) with corners of radius r."""
    def inside(x, z):
        if not (x0 <= x < x1 and z0 <= z < z1):
            return False
        cx = x0 + r if x < x0 + r else (x1 - 1 - r if x > x1 - 1 - r else None)
        cz = z0 + r if z < z0 + r else (z1 - 1 - r if z > z1 - 1 - r else None)
        if cx is None or cz is None:
            return True
        return math.hypot(x - cx, z - cz) <= r + 0.35
    return inside


def on_rim(inside, x, z):
    """An inside cell with an outside 8-neighbour: the shell of a plan shape."""
    return inside(x, z) and not all(inside(x + dx, z + dz)
                                    for dx in (-1, 0, 1) for dz in (-1, 0, 1))


def wall_colour(x, z, h, corner):
    """Cream wall with the art's baked eave shadow, base strip and corner shade."""
    if h <= 1:
        return 5
    if h == 2:
        return 4
    if h >= WALL_H - 1:
        return 7
    if h >= WALL_H - 2:
        return 6
    if h >= WALL_H - 4:
        return 5
    if h >= WALL_H - 6:
        return 4
    if corner:
        return 4
    return 2 if h3(x, z, h, 11) < 0.12 else 1


def build_block(g, wx0, wx1, front, east_lip=True, west_lip=True):
    """Shell of one block: rounded cream walls, overhanging fascia and flat roof.

    Returns the z just south of the fascia front face."""
    r = 4
    wall = rounded(wx0, wx1, BACK, front, r)
    for x in range(wx0, wx1):
        for z in range(BACK, front):
            if not on_rim(wall, x, z):
                continue
            corner = min(x - wx0, wx1 - 1 - x) < r and min(z - BACK, front - 1 - z) < r
            for h in range(WALL_H):
                g.put(x, z, h, wall_colour(x, z, h, corner))

    # Fascia: a lilac band all round, overhanging the walls, with a pale lower
    # lip, violet-shaded ends and a stepped top edge onto the purple roof. A
    # side that meets the other block does not overhang (no coincident faces).
    fx0 = wx0 - (OVER if west_lip else 0)
    fx1 = wx1 + (OVER if east_lip else 0)
    fz0, fz1 = BACK - OVER, front + OVER
    band = rounded(fx0, fx1, fz0, fz1, 5)
    roof = rounded(fx0 + (1 if west_lip else 0), fx1 - (1 if east_lip else 0), fz0 + 1, fz1 - 1, 4)
    for x in range(fx0, fx1):
        for z in range(fz0, fz1):
            if not band(x, z):
                continue
            under = not wall(x, z)
            side = (x - fx0 < 2 and west_lip) or (fx1 - 1 - x < 2 and east_lip)
            if under:  # underside of the overhang
                g.put(x, z, WALL_H, 11)
            if on_rim(band, x, z):
                for h in range(WALL_H, ROOF_H - 1):
                    if h <= WALL_H + 1:
                        c = 11
                    elif side:
                        c = 38 if h < ROOF_H - 3 else 12
                    else:
                        c = 10
                    g.put(x, z, h, c)
            if not roof(x, z):
                continue
            rim = min(x - fx0 if west_lip else 99, fx1 - 1 - x if east_lip else 99,
                      z - fz0, fz1 - 1 - z)
            if on_rim(roof, x, z) or rim <= 1:
                c = 10
            elif rim == 2:
                c = 10 if h3(x, z, 0, 4) < 0.5 else 8
            else:
                c = 9 if (x - fx0) % 32 == 0 or h3(x, z, 0, 5) < 0.06 else 8
            g.put(x, z, ROOF_H - 1, c)
    return fz1


def slits(g, xs, z, h):
    """Dark vent slits on the fascia front."""
    for sx in xs:
        for x in range(sx, sx + 4):
            g.put(x, z, h, 12 if x == sx else 13)
            g.put(x, z, h + 1, 12)


def glass_colour(u, v, w, hgt, seed):
    """Blue pane with the art's diagonal light streaks and a few dark flecks."""
    s = (u - v) % 24
    if s in (5, 6, 7):
        c = 21 if s != 6 else 22
    elif s in (12, 13):
        c = 19
    elif u < 3 or v > hgt - 4:
        c = 17
    elif s < 5 or s > 18:
        c = 18
    else:
        c = 20 if h3(u, v, seed, 8) < 0.3 else 19
    if h3(u, v, seed, 9) < 0.025 and u < w // 2:
        c = 23
    return c


def window_bank(g, x0, x1, front, panes):
    """Green-framed bank of `panes` recessed panes on a south face at z=front-1."""
    zf = front - 1
    z0, z1 = WIN_Z
    pw = (x1 - x0 - 4) // panes
    for x in range(x0, x1):
        for h in range(z0, z1):
            frame = x < x0 + 2 or x >= x1 - 2 or h < z0 + 2 or h >= z1 - 2
            if frame:
                lit = h == z1 - 1 or x == x0
                c = 16 if (lit and h == z1 - 1 and x == x0) else (15 if lit else 14)
                g.put(x, zf + 1, h, c)  # the frame stands 1 px proud of the wall
                g.put(x, zf, h, 14)
                continue
            g.drop(x, zf, h)
            u = (x - x0 - 2) % pw
            v = h - z0 - 2
            hgt = z1 - z0 - 4
            if u < 2 or u >= pw - 2 or v < 1 or v >= hgt - 2:
                # pane border: grey on the left and top, white sill and right edge
                if u >= pw - 2 or v < 1:
                    c = 3 if (u == pw - 2 or v == 0) else 4
                else:
                    c = 6 if u == 0 or v == hgt - 1 else 7
                g.put(x, zf - 1, h, c)
                continue
            g.put(x, zf - 2, h, glass_colour(u, v, pw, hgt, (x - x0 - 2) // pw))


def doorway(g, x0, x1, front, height):
    put = entrances.indexed(g.vox, g.sx, g.sy, PALETTE)
    entrances.ajar(put, x0 - g.x0, g.z1 - front, x1 - x0, height, 14, entrances.TILES, leaf=entrances.STEEL)
    for x in (x0 - 1, x1):
        for h in range(height + 1):
            g.put(x, front, h, 4)


def awning(g, x0, x1, front):
    """Rounded striped awning: from z=50 at the wall, 6 px out, valance to 39."""
    depth = 7
    for x in range(x0, x1):
        green = ((x - x0) // 2) % 2 == 0
        end = x in (x0, x1 - 1)
        for d in range(depth):
            top = 40 + int(round(10 * math.sqrt(max(0.0, 1.0 - (d / depth) ** 2))))
            nxt = 40 + int(round(10 * math.sqrt(max(0.0, 1.0 - ((d + 1) / depth) ** 2))))
            for h in range(min(nxt, top), top + 1):
                lit = h >= 46
                if green or end:
                    c = (16 if h == 47 and not end else 15 if h == 46 else 14) if lit else 24
                else:
                    c = 3 if lit else 4
                g.put(x, front + d, h, c)
            if end:
                for h in range(39, top + 1):
                    g.put(x, front + d, h, 14)
        for h in range(39, 45):
            c = (24 if green else 4) if h > 39 else 6
            g.put(x, front + depth - 1, h, c)


def smiley_sign(g, x0, x1, z, h0, h1):
    """Yellow smiley sign, 2 px thick, standing on the fascia front."""
    w, hh = x1 - x0, h1 - h0
    cx, cy = (w - 1) / 2.0, (hh - 1) / 2.0
    for i in range(w):
        for j in range(hh):
            x, h = x0 + i, h0 + j
            v = hh - 1 - j  # rows from the top
            if i == 0 or i == w - 1 or v == hh - 1:
                c = 29
            elif v == 0:
                c = 30
            elif i == 1 or i == w - 2 or v == hh - 2:
                c = 28
            else:
                c = 27
                # closed happy eyes: little arcs
                for ex in (cx - 5.5, cx + 5.5):
                    dx, dy = i - ex, v - 7.0
                    if abs(math.hypot(dx, dy * 1.4) - 2.6) < 0.7 and dy <= 0.3:
                        c = 25
                # wide grin: red mouth with a pink tongue, dark outline
                mx, my = i - cx, v - 12.5
                rr = math.hypot(mx / 8.5, my / 5.5)
                if my >= -1.0 and rr <= 1.0:
                    c = 31
                    if rr > 0.8:
                        c = 32
                    elif math.hypot((mx + 1.5) / 3.2, (my - 2.2) / 2.0) <= 1.0:
                        c = 33 if my < 2.5 else 34
                elif -1.6 < my < -1.0 and abs(mx) < 8.0:
                    c = 32
            g.put(x, z + 1, h, c)  # the face looks south
            g.put(x, z, h, c if c in (28, 29, 30) else (28 if i in (0, w - 1) else 29))
    for i in range(w):
        g.put(x0 + i, z + 1, h0, 35)


def roof_vent(g, cx, cz, r):
    """Round roof vent: a low metal drum with a dark mouth."""
    for x in range(cx - r - 1, cx + r + 2):
        for z in range(cz - r - 1, cz + r + 2):
            d = math.hypot(x - cx, z - cz)
            if d > r + 0.5:
                continue
            for h in range(ROOF_H, ROOF_H + 4):
                if d > r - 1.2 or h == ROOF_H:
                    g.put(x, z, h, 36 if (h == ROOF_H + 3 or x - cx < 0) else 37)
            if d <= r - 1.2:
                g.put(x, z, ROOF_H + 1, 25)


def build_main():
    front = 440
    g = Grid(-675, -449, 300, 448, 86)
    fz1 = build_block(g, -670, -449, front, east_lip=False)
    slits(g, (-639, -607, -535, -511, -479), fz1 - 1, 64)
    window_bank(g, -650, -574, front, 3)
    window_bank(g, -538, -462, front, 3)
    doorway(g, -568, -544, front, 32)
    awning(g, -575, -537, front)
    smiley_sign(g, -568, -544, fz1, 61, 85)
    roof_vent(g, -647, 345, 6)
    return g


def build_wing():
    front = 424
    g = Grid(-449, -399, 300, 428, 72)
    fz1 = build_block(g, -449, -402, front, west_lip=False)
    slits(g, (-432,), fz1 - 1, 64)
    window_bank(g, -442, -416, front, 1)
    return g


def main():
    build_main().write("assets/models/west_city/west_city_shop.vox", PALETTE + entrances.COLORS)
    build_wing().write("assets/models/west_city/west_city_shop_wing.vox")


if __name__ == "__main__":
    main()
