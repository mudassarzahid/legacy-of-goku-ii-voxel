#!/usr/bin/env python3
"""Generate West City's red tower, wings, topiaries, and avenue ribbon blocks into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_red_building.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "west_city")

PALETTE = [
    (246, 238, 230),  # 1 cream wall
    (222, 222, 222),  # 2 light grey
    (189, 189, 189),  # 3 grey
    (156, 156, 156),  # 4 mid grey
    (123, 123, 123),  # 5 dark grey
    (255, 255, 255),  # 6 white
    (65, 65, 65),     # 7 charcoal
    (255, 0, 0),      # 8 roof red
    (189, 0, 0),      # 9 roof shade
    (123, 0, 0),      # 10 roof dark / slits
    (255, 90, 90),    # 11 lip pink
    (255, 148, 148),  # 12 lip light pink
    (24, 65, 0),      # 13 leaf shadow
    (0, 123, 0),      # 14 leaf
    (0, 156, 0),      # 15 leaf lit
    (0, 222, 0),      # 16 leaf bright
    (98, 74, 65),     # 17 soil
    (0, 0, 205),      # 18 glass edge  (windows=18-22 glow at night)
    (32, 98, 255),    # 19 glass
    (115, 115, 255),  # 20 glass mid
    (148, 148, 255),  # 21 glass light
    (213, 213, 255),  # 22 glass streak
]
CREAM, LGREY, GREY, MGREY, DGREY, WHITE, CHAR = 1, 2, 3, 4, 5, 6, 7
RED, RED_S, RED_D, PINK, PINK_L = 8, 9, 10, 11, 12
LEAF_D, LEAF, LEAF_L, LEAF_B, SOIL = 13, 14, 15, 16, 17
G_EDGE, G_MID, G_SOFT, G_LIGHT, G_STREAK = 18, 19, 20, 21, 22


class Grid:
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def put(self, x, y, z, c):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            self.data[(z * self.sy + y) * self.sx + x] = c

    def write(self, name):
        data = hollow_interior(self.sx, self.sy, self.sz, self.data)
        path = os.path.join(OUT_DIR, name)
        n = write_vox(path, self.sx, self.sy, self.sz, data, PALETTE)
        print(f"wrote {path}: {self.sx}x{self.sy}x{self.sz}, {n} voxels")


def ribbon(s, z, z0):
    """Blue glass ribbon 8 high: dark sill, light head, diagonal streaks along the run s."""
    k = z - z0
    if k <= 1:
        return G_EDGE
    if k == 7:
        return G_LIGHT
    d = int(s + k) % 11
    if d == 0:
        return G_STREAK
    if d in (1, 10):
        return G_SOFT
    return G_MID


class Plan:
    """Rounded rectangle x0..x1, y0..y1 (inclusive voxels), corners rounded by r unless square."""

    def __init__(self, x0, y0, x1, y1, r, square=()):
        self.x0, self.y0, self.x1, self.y1, self.r = x0, y0, x1, y1, r
        self.square = square  # corner names kept sharp: "sw", "se", "nw", "ne" (n = high vy)

    def grow(self, d):
        return Plan(self.x0 - d, self.y0 - d, self.x1 + d, self.y1 + d, self.r + d, self.square)

    def inside(self, x, y):
        if not (self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1):
            return False
        r = self.r
        px, py = x + 0.5, y + 0.5
        for name, cx, cy, west, south in (
            ("sw", self.x0 + r, self.y0 + r, True, True),
            ("se", self.x1 + 1 - r, self.y0 + r, False, True),
            ("nw", self.x0 + r, self.y1 + 1 - r, True, False),
            ("ne", self.x1 + 1 - r, self.y1 + 1 - r, False, False),
        ):
            if name in self.square:
                continue
            if (px < cx if west else px > cx) and (py < cy if south else py > cy):
                return math.hypot(px - cx, py - cy) <= r
        return True

    def ring(self):
        """Boundary cells with the run length s along the outline (for ribbon streaks)."""
        out = []
        for y in range(self.y0, self.y1 + 1):
            for x in range(self.x0, self.x1 + 1):
                if not self.inside(x, y):
                    continue
                if all(self.inside(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    continue
                out.append((x, y, x + y))
        return out


def build_block(sx, sy, walls, slab, wall_h, ribbons, vents=(), slits=()):
    """Walls (plan `walls`) ringed by ribbons, under a slab (plan `slab`) 16 high."""
    slab_h = 16
    g = Grid(sx, sy, wall_h + slab_h + 2)
    bands = [(z0, z0 + 7) for z0 in ribbons]

    for x, y, _s in walls.ring():
        shade = LGREY if _near_corner(walls, x, y) else CREAM
        for z in range(wall_h):
            g.put(x, y, z, shade)
    glass = walls.grow(1)
    for x, y, s in glass.ring():
        for z0, z1 in bands:
            for z in range(z0, z1 + 1):
                g.put(x, y, z, ribbon(s, z, z0))
    # Fill the gap between the wall shell and the proud ribbon ring.
    for x, y, s in walls.ring():
        for z0, z1 in bands:
            for z in range(z0, z1 + 1):
                g.put(x, y, z, ribbon(s, z, z0))

    top = wall_h + slab_h - 1
    for y in range(slab.y0, slab.y1 + 1):
        for x in range(slab.x0, slab.x1 + 1):
            if not slab.inside(x, y):
                continue
            g.put(x, y, wall_h, DGREY)
            g.put(x, y, top, _roof(slab, x, y))
    for x, y, _s in slab.ring():
        for z in range(wall_h, top):
            k = z - wall_h
            g.put(x, y, z, DGREY if k == 0 else (PINK_L if k <= 2 else PINK))

    for vx, vy, vr in vents:
        for y in range(int(vy - vr) - 1, int(vy + vr) + 2):
            for x in range(int(vx - vr) - 1, int(vx + vr) + 2):
                d = math.hypot(x + 0.5 - vx, y + 0.5 - vy)
                if d >= vr:
                    continue
                for z in (top + 1, top + 2):
                    rim = d > vr - 1.3
                    hi = (x + 0.5 - vx) < -vr * 0.3 and (y + 0.5 - vy) > vr * 0.2
                    c = MGREY if rim else (WHITE if hi and z == top + 2 else (LGREY if z == top + 2 else GREY))
                    g.put(x, y, z, c)
    for x0, z0 in slits:
        for x in range(x0, x0 + 5):
            for z in (z0, z0 + 1):
                g.put(x, slab.y0, z, RED_D)
    return g


def _near_corner(p, x, y):
    """On a rounded corner's arc (the art shades the tower's turning edges grey)."""
    r = p.r
    west, south = x < p.x0 + r, y < p.y0 + r
    east, north = x > p.x1 - r, y > p.y1 - r
    for name, a, b in (("sw", west, south), ("se", east, south), ("nw", west, north), ("ne", east, north)):
        if a and b and name not in p.square:
            return True
    return False


def _roof(p, x, y):
    """Red top: dithered pink highlight on the west and back edges, shade on the east."""
    n = h3(x, y, 0, 21)
    dw, de = x - p.x0, p.x1 - x
    dn = p.y1 - y
    if dw < 2 or dn < 2:
        return PINK_L if n < 0.5 else PINK
    if dw < 4 or dn < 4:
        return PINK if n < 0.6 else RED
    if de < 2:
        return RED_D if n < 0.5 else RED_S
    if de < 5:
        return RED_S if n < 0.6 else RED
    return RED


def bush(g, cx, cy, cz, r, seed):
    """A clipped round bush: lit from the north-west, darker underneath."""
    for z in range(int(cz - r) - 1, int(cz + r) + 2):
        for y in range(int(cy - r) - 1, int(cy + r) + 2):
            for x in range(int(cx - r) - 1, int(cx + r) + 2):
                dx, dy, dz = x + 0.5 - cx, y + 0.5 - cy, z + 0.5 - cz
                d = math.sqrt(dx * dx + dy * dy + dz * dz)
                tuft = 0.86 + 0.2 * h3(x // 2, y // 2, z // 2, seed)
                if d > r * tuft:
                    continue
                lit = (-dx * 0.45 + dy * 0.35 + dz * 0.8) / max(d, 1e-6)
                n = h3(x, y, z, seed + 1)
                if lit > 0.55 and n < 0.4:
                    c = LEAF_B
                elif lit > 0.1:
                    c = LEAF_L if n < 0.65 else LEAF
                elif lit > -0.4:
                    c = LEAF if n < 0.75 else LEAF_D
                else:
                    c = LEAF_D
                g.put(x, y, z, c)


def planter(g, x0, x1, y0, y1, n_bushes, seed):
    """Long stone hedge box, 8 high, a row of round bushes standing in its soil."""
    h = 8
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            rim = x in (x0, x1) or y in (y0, y1)
            for z in range(h):
                if z == h - 1:
                    c = WHITE if rim else SOIL
                elif z == 0:
                    c = GREY
                else:
                    c = LGREY if y == y0 else GREY
                g.put(x, y, z, c)
    step = (x1 - x0 + 1) / n_bushes
    cy = (y0 + y1 + 1) / 2.0
    for i in range(n_bushes):
        cx = x0 + step * (i + 0.5)
        bush(g, cx, cy, h + 4.0, min(step * 0.62, 7.0), seed + 7 * i)


# ---- Tower ------------------------------------------------------------------
T_SX, T_SY = 160, 256     # x -112..47, z -768 (vy 0)..-1023
T_WALL_H = 200
T_RIBBONS = tuple(40 + 24 * k for k in range(7))
T_VENT = (24.0, 226.0, 9.0)            # art: grey disc near the roof's north-west
T_SLITS = ((114, 207), (121, 207), (128, 207))  # dark-red slits on the lip, east of the axis


def build_tower(sx, sy, wall_h, ribbons, vent, slits):
    slab = Plan(0, 0, sx - 1, sy - 1, 10)
    walls = Plan(2, 2, sx - 3, sy - 3, 8)
    return build_block(sx, sy, walls, slab, wall_h, ribbons, (vent,), slits)


def avenue_blocks():
    # West facade ends on row 114 with windows every third row from 112
    # up to 100. Its roof lip on row 98 is 16 tiles above the pavement.
    build_tower(160, 232, 128, range(16, 128, 24), (24, 208, 9),
                ((114, 135), (121, 135), (128, 135))).write("avenue_west.vox")
    # Only the stepped roof shows at the south edge. The first blocked
    # row (117) is eight tiles below its back edge (109). Repeat the same
    # low block six rows farther south for the 21-tile eastern section.
    build_tower(168, 128, 48, (16, 40), (48, 114, 9), ()).write("avenue_low.vox")
    # Behind the capsule towers north of the avenue (area 5/2) two stepped
    # blocks show ribbons on rows 42, 39, 36 and 33 above a front on row 48
    # (43 for the west block) and their lips two rows higher: 128 px walls,
    # ribbons from 40 every 24, as deep as the .vox allows (roofs run off-map).
    build_tower(160, 256, 128, (40, 64, 88, 112), T_VENT,
                ((114, 135), (121, 135), (128, 135))).write("plaza_block.vox")


# ---- Wings ------------------------------------------------------------------
# Inner ends run 3 voxels into the tower's wall shell so no seam shows.
W_SX = 148
W_WALL_H = 80
W_RIBBONS = (16, 40, 64)
W_FACE = 16               # facade row (z -824); the planter fills vy 0..15
W_PLANTER = (16, 140, 1, 14)  # west wing: x from the outer end, y; mirrored for the east


def build_wing(sy, west, vents=(), slits=()):
    if west:
        slab = Plan(0, W_FACE - 2, W_SX - 1, sy - 1, 10, square=("se", "ne"))
        walls = Plan(2, W_FACE, W_SX - 1, sy - 3, 8, square=("se", "ne"))
    else:
        slab = Plan(0, W_FACE - 2, W_SX - 1, sy - 1, 10, square=("sw", "nw"))
        walls = Plan(0, W_FACE, W_SX - 3, sy - 3, 8, square=("sw", "nw"))
    g = build_block(W_SX, sy, walls, slab, W_WALL_H, W_RIBBONS, vents, slits)
    a, b, y0, y1 = W_PLANTER
    if not west:
        a, b = W_SX - 1 - b, W_SX - 1 - a
    planter(g, a, b, y0, y1, 7, 31 if west else 47)
    return g


# ---- Topiary ----------------------------------------------------------------
P_S = 16


def build_topiary():
    g = Grid(P_S, P_S, 46)
    for y in range(1, P_S - 1):
        for x in range(1, P_S - 1):
            rim = x in (1, P_S - 2) or y in (1, P_S - 2)
            for z in range(7):
                if z == 6:
                    c = WHITE if rim else SOIL
                else:
                    c = GREY if z == 0 else (LGREY if x >= P_S - 3 else WHITE)
                g.put(x, y, z, c)
    # A clipped column: stacked lobes, a rounded crown.
    c = P_S / 2.0
    for i, (z, r) in enumerate(((11, 6.6), (18, 6.9), (25, 6.9), (32, 6.5), (38, 5.6))):
        bush(g, c, c, z, r, 61 + 5 * i)
    return g


def main():
    build_tower(T_SX, T_SY, T_WALL_H, T_RIBBONS, T_VENT, T_SLITS).write("west_city_red_tower.vox")
    avenue_blocks()
    build_wing(168, True, vents=((22.0, 150.0, 8.0),)).write("west_city_red_wing_west.vox")
    build_wing(144, False, slits=((66, 87), (73, 87), (80, 87))).write("west_city_red_wing_east.vox")
    build_topiary().write("west_city_topiary.vox")


if __name__ == "__main__":
    main()
