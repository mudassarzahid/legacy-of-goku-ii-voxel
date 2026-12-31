#!/usr/bin/env python3
"""Generate Capsule Corp laboratory equipment and sprite props in assets/models/interiors/.

Run from the repository root:
  python3 tools/assets/interiors/make_lab_furniture.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from voxlib import h2, hollow_interior, write_vox

# Lab blue equipment palette (colour index = position + 1), sampled from the 2D art.
LAB_PAL = [
    (213, 238, 255),  # 1  HI   highlight rim
    (148, 205, 255),  # 2  LT   light top
    (90, 172, 255),   # 3  MN   main body
    (24, 139, 255),   # 4  MD   mid-dark seams
    (0, 82, 172),     # 5  DK   dark
    (0, 57, 123),     # 6  NV   navy recess / plinth
    (18, 22, 30),     # 7  BK   bezel black
    (6, 20, 10),      # 8  SCR  screen black-green
    (90, 255, 90),    # 9  GRN  glowing green
    (255, 90, 90),    # 10 RED  glowing red
    (255, 236, 60),   # 11 YEL  glowing yellow
    (230, 230, 230),  # 12 G1   key white-grey
    (189, 189, 189),  # 13 G2
    (156, 156, 156),  # 14 G3
    (123, 123, 123),  # 15 G4
    (90, 90, 90),     # 16 G5
    (41, 41, 41),     # 17 G6
    (255, 255, 255),  # 18 WHT
    (24, 65, 0),      # 19 DGR  dim green
    (0, 150, 0),      # 20 MGR
    (182, 224, 255),  # 21 SKY  slab under the rim
    (120, 190, 255),  # 22 MN2  lighter recessed panel
    (60, 150, 250),   # 23 MN3  side shade
    (150, 40, 40),    # 24 RDK  unlit red
    (30, 110, 40),    # 25 GDK  unlit green
    (255, 160, 40),   # 26 ORG  bar graph
    (180, 255, 160),  # 27 GHI  screen highlight
    (0, 40, 90),      # 28 NV2  deepest slot
]
HI, LT, MN, MD, DK, NV, BK, SCR, GRN, RED, YEL = range(1, 12)
G1, G2, G3, G4, G5, G6, WHT, DGR, MGR, SKY, MN2, MN3, RDK, GDK, ORG, GHI, NV2 = range(12, 29)


class Vox:
    """Flat voxel grid data[(z * sy + y) * sx + x] with clipped writes."""

    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def inside(self, x, y, z):
        return 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz

    def set(self, x, y, z, c):
        if self.inside(x, y, z):
            self.data[(z * self.sy + y) * self.sx + x] = c

    def get(self, x, y, z):
        if not self.inside(x, y, z):
            return 0
        return self.data[(z * self.sy + y) * self.sx + x]

    def box(self, x0, x1, y0, y1, z0, z1, c):
        for z in range(max(0, z0), min(self.sz - 1, z1) + 1):
            for y in range(max(0, y0), min(self.sy - 1, y1) + 1):
                off = (z * self.sy + y) * self.sx
                for x in range(max(0, x0), min(self.sx - 1, x1) + 1):
                    self.data[off + x] = c

    def paint(self, x0, x1, y0, y1, z0, z1, c):
        """Recolour only voxels that already exist."""
        for z in range(max(0, z0), min(self.sz - 1, z1) + 1):
            for y in range(max(0, y0), min(self.sy - 1, y1) + 1):
                off = (z * self.sy + y) * self.sx
                for x in range(max(0, x0), min(self.sx - 1, x1) + 1):
                    if self.data[off + x]:
                        self.data[off + x] = c

    def finish(self, pal):
        return self.sx, self.sy, self.sz, hollow_interior(self.sx, self.sy, self.sz, self.data), pal


def edge_dist(top, sx, sy, x, y, z, wall_sides, maxd=2):
    """Chebyshev distance to the nearest column lower than z+1; wall_sides never count as rims."""
    for r in range(maxd + 1):
        rr = r + 1
        for dy in range(-rr, rr + 1):
            for dx in range(-rr, rr + 1):
                if max(abs(dx), abs(dy)) != rr:
                    continue
                nx, ny = x + dx, y + dy
                if ny >= sy and 'n' in wall_sides:
                    continue
                if nx >= sx and 'e' in wall_sides:
                    continue
                if nx < 0 and 'w' in wall_sides:
                    continue
                if nx < 0 or ny < 0 or nx >= sx or ny >= sy or top.get((nx, ny), 0) <= z:
                    return r
    return maxd + 1


def cabinet(v, top, wall_sides='n', body=MN, slab=LT):
    """Fill a height field of furniture columns: a 2-voxel top slab overhanging the body by 1,
    and a dark plinth recessed by 2, so every block reads as machined equipment."""
    for (x, y), t in top.items():
        for z in range(t):
            d = edge_dist(top, v.sx, v.sy, x, y, z, wall_sides)
            if z >= t - 2:
                if d == 0:
                    c = HI if z == t - 1 else SKY
                else:
                    c = slab
                v.set(x, y, z, c)
            elif z >= 2:
                if d >= 1:
                    v.set(x, y, z, MD if (z == t - 3 and d == 1) else body)
            elif d >= 2:
                v.set(x, y, z, NV)


def rect_top(top, x0, x1, y0, y1, t):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            top[(x, y)] = t


def recess(v, x0, x1, z0, z1, y, frame=LT, inner=MN2):
    """A 1-voxel recessed panel on a south face whose surface is at depth y."""
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            if x in (x0, x1) or z in (z0, z1):
                v.set(x, y, z, frame)
            else:
                v.set(x, y, z, 0)
                v.set(x, y + 1, z, inner)


def led_grid(v, x0, z0, cols, rows, y, step=3, seed=0):
    """Red/green 2x2 indicator lights on a navy housing (south face at depth y)."""
    v.box(x0 - 1, x0 + step * (cols - 1) + 2, y, y, z0 - 1, z0 + step * (rows - 1) + 2, NV)
    for j in range(rows):
        for i in range(cols):
            lit = h2(i + seed * 7, j, seed) > 0.12
            c = (RED if (i + j) % 2 else GRN) if lit else (RDK if (i + j) % 2 else GDK)
            v.box(x0 + step * i, x0 + step * i + 1, y, y, z0 + step * j, z0 + step * j + 1, c)


def led_stripes(v, x0, z0, z1, cols, y):
    """Vertical columns of alternating red/green bars on a navy housing (south face at depth y)."""
    v.box(x0 - 1, x0 + 3 * cols - 1, y, y, z0 - 1, z1 + 1, NV)
    for i in range(cols):
        for z in range(z0, z1 + 1):
            c = RED if ((z - z0) // 2) % 2 == 0 else GRN
            v.box(x0 + 3 * i, x0 + 3 * i + 1, y, y, z, z, c)


def keyboard_top(v, x0, x1, y0, y1, z):
    """Flat keyboard on a desk top: dark frame, a white key row, a red/green LED row, a grey row."""
    v.box(x0, x1, y0, y1, z, z, G6)
    for x in range(x0 + 2, x1 - 1):
        if (x - x0) % 3 != 1:
            v.set(x, y1 - 2, z, WHT if (x - x0) % 3 == 2 else G1)
            v.set(x, y1 - 3, z, G2)
        if (x - x0) % 2 == 0:
            v.set(x, y0 + 3, z, RED if (x // 2) % 2 else GRN)
        v.set(x, y0 + 1, z, G4 if x % 2 else G5)
    v.box(x0, x1, y1, y1, z + 1, z + 1, G5)


def grey_keys(v, x0, x1, y0, y1, z):
    """Grey keyboard with a darker key grid, flat on a desk top."""
    v.box(x0, x1, y0, y1, z, z, G2)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if x % 2 == 0 and (y - y0) % 2 == 0:
                v.set(x, y, z, G4)
    v.box(x0, x1, y1, y1, z, z, G3)


def monitor(v, x0, y0, z0, w, d, h, screen):
    """Light-blue CRT monitor; screen(v, sx0, sz0, y) draws content on its recessed glass."""
    v.box(x0, x0 + w - 1, y0, y0 + d - 1, z0, z0 + h - 1, MN)
    v.box(x0, x0 + w - 1, y0, y0 + d - 1, z0 + h - 1, z0 + h - 1, LT)
    v.box(x0, x0 + w - 1, y0, y0, z0 + h - 1, z0 + h - 1, HI)
    v.box(x0 + 1, x0 + w - 2, y0 + d - 1, y0 + d - 1, z0 + 1, z0 + h - 2, MN3)
    # bezel ring and recessed glass
    for z in range(z0, z0 + h):
        for x in range(x0, x0 + w):
            inner = x0 + 2 <= x <= x0 + w - 3 and z0 + 2 <= z <= z0 + h - 3
            if inner:
                v.set(x, y0, z, 0)
                v.set(x, y0 + 1, z, SCR)
            elif x in (x0, x0 + w - 1) or z == z0 + h - 1:
                v.set(x, y0, z, LT)
            else:
                v.set(x, y0, z, SKY)
    screen(v, x0 + 2, z0 + 2, y0 + 1)


def screen_prompt(v, sx0, sz0, y):
    for dx, dz in ((1, 6), (2, 5), (3, 4), (2, 3), (1, 2)):
        v.set(sx0 + dx, y, sz0 + dz, GRN)
    v.box(sx0 + 5, sx0 + 6, y, y, sz0 + 2, sz0 + 2, GHI)
    v.box(sx0 + 1, sx0 + 9, y, y, sz0 + 0, sz0 + 0, DGR)


def screen_bars(v, sx0, sz0, y):
    v.box(sx0, sx0 + 13, y, y, sz0, sz0, DGR)
    for i, hgt in enumerate((4, 7, 5, 8, 3, 6)):
        x = sx0 + 1 + i * 2
        for z in range(hgt):
            c = GRN if z < 2 else (YEL if z < hgt - 1 else RED)
            v.set(x, y, sz0 + 1 + z, c)


def screen_text(v, sx0, sz0, y):
    for dz, spans in ((7, ((1, 10),)), (5, ((1, 5), (7, 11))), (3, ((1, 8),)), (1, ((1, 3), (5, 6)))):
        for a, b in spans:
            v.box(sx0 + a, sx0 + b, y, y, sz0 + dz, sz0 + dz, GRN)
    v.box(sx0 + 1, sx0 + 4, y, y, sz0 + 7, sz0 + 7, GHI)


def instrument_box(v, x0, x1, y0, y1, z0, z1):
    """Black instrument panel: white key row over a red/green LED row on its south face."""
    v.box(x0, x1, y0, y1, z0, z1, BK)
    v.box(x0, x1, y0, y1, z1, z1, G5)
    v.box(x0, x1, y0, y0, z1, z1, G4)
    for x in range(x0 + 2, x1 - 1, 2):
        v.set(x, y0, z1 - 1, WHT)
        v.set(x, y0, z1 - 3, RED if (x // 2) % 2 else GRN)
    for x in range(x0 + 2, x1 - 1, 3):
        v.set(x, y0 + 2, z1, G6)


# U-shaped control console (144 x 64 x 30); walk-in middle stays open at floor level.
def build_console():
    sx, sy, sz = 144, 64, 30
    v = Vox(sx, sy, sz)
    top = {}
    rect_top(top, 0, 63, 0, 39, 19)      # west wing (incl. the rail's front)
    rect_top(top, 96, 143, 0, 39, 19)    # east wing
    rect_top(top, 0, 15, 40, 63, 19)     # west rail
    rect_top(top, 128, 143, 40, 63, 19)  # east rail
    rect_top(top, 16, 127, 53, 63, 16)   # back desk against the wall
    cabinet(v, top, wall_sides='n')

    # West wing front: lighter inset panel, LED grid and "II" vent slots.
    recess(v, 6, 53, 3, 15, 1)
    led_grid(v, 24, 5, 4, 3, 1, seed=1)
    for vx in (12, 16):
        v.box(vx, vx + 1, 2, 2, 6, 11, 0)
        v.box(vx, vx + 1, 3, 3, 6, 11, NV2)
    # East wing front: inset panel with an L-shaped seam, tall LED stripes on the rail's front.
    recess(v, 98, 126, 3, 15, 1)
    v.box(114, 115, 2, 2, 9, 14, MD)
    v.box(114, 124, 2, 2, 9, 9, MD)
    led_stripes(v, 132, 3, 15, 3, 1)
    # Side seams where the rails meet the wings.
    for x in (16, 127):
        v.paint(x, x, 1, 1, 2, 16, MD)

    # Keyboards on the wing tops, next to the operator platform.
    keyboard_top(v, 17, 40, 27, 36, 19)
    keyboard_top(v, 99, 122, 27, 36, 19)
    # Rail tops: a recessed light strip with status lights near the back.
    for x0 in (4, 132):
        v.box(x0, x0 + 7, 44, 60, 18, 18, MN2)
        for y in (48, 52, 56):
            v.box(x0 + 2, x0 + 3, y, y + 1, 18, 18, GRN if y != 52 else RED)

    # Back desk: panel seams on its front, keyboards and monitors on top.
    for x in (48, 84, 112):
        v.paint(x, x, 54, 54, 2, 12, MD)
    v.paint(16, 21, 54, 54, 2, 12, DK)
    grey_keys(v, 22, 37, 53, 55, 16)
    grey_keys(v, 51, 66, 53, 55, 16)
    grey_keys(v, 110, 125, 53, 55, 16)
    monitor(v, 21, 56, 16, 18, 7, 14, screen_prompt)
    monitor(v, 50, 56, 16, 18, 7, 14, screen_bars)
    monitor(v, 109, 56, 16, 18, 7, 14, screen_text)
    instrument_box(v, 72, 101, 55, 61, 16, 21)
    return v.finish(LAB_PAL)


# Tall wall machine (64 x 48 x 60) with a hose dropping west into the console rail.
def bezier(p0, p1, p2, p3, n):
    pts = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        pts.append(tuple(a * p0[k] + b * p1[k] + c * p2[k] + d * p3[k] for k in range(3)))
    return pts


def tube(v, pts, r, rib=2.0, light=LT, dark=MD):
    """Ribbed hose along a dense point path: alternating light/dark rings, lit from above."""
    best = {}
    s = 0.0
    prev = pts[0]
    for p in pts:
        s += math.dist(prev, p)
        prev = p
        rr = int(math.ceil(r))
        for z in range(int(p[2]) - rr - 1, int(p[2]) + rr + 2):
            for y in range(int(p[1]) - rr - 1, int(p[1]) + rr + 2):
                for x in range(int(p[0]) - rr - 1, int(p[0]) + rr + 2):
                    dx, dy, dz = x + 0.5 - p[0], y + 0.5 - p[1], z + 0.5 - p[2]
                    d2 = dx * dx + dy * dy + dz * dz
                    if d2 <= r * r and d2 < best.get((x, y, z), (1e9,))[0]:
                        best[(x, y, z)] = (d2, s, dz)
    for (x, y, z), (_, s, dz) in best.items():
        ring = int(s / rib) % 2 == 0
        if dz > 0.55 * r:
            c = HI if ring else MN
        elif dz < -0.45 * r:
            c = MN if ring else DK
        else:
            c = light if ring else dark
        v.set(x, y, z, c)


def ring_y(v, cx, cz, y0, y1, r_out, r_in, c, fill=0):
    for y in range(y0, y1 + 1):
        for z in range(int(cz - r_out) - 1, int(cz + r_out) + 2):
            for x in range(int(cx - r_out) - 1, int(cx + r_out) + 2):
                d = math.hypot(x + 0.5 - cx, z + 0.5 - cz)
                if d <= r_out and (d >= r_in or fill):
                    v.set(x, y, z, c if d >= r_in else fill)


def ring_x(v, x0, x1, cy, cz, r_out, c):
    for x in range(x0, x1 + 1):
        for z in range(int(cz - r_out) - 1, int(cz + r_out) + 2):
            for y in range(int(cy - r_out) - 1, int(cy + r_out) + 2):
                if math.hypot(y + 0.5 - cy, z + 0.5 - cz) <= r_out:
                    v.set(x, y, z, c)


def build_wall_machine():
    sx, sy, sz = 64, 48, 60
    v = Vox(sx, sy, sz)
    top = {}
    rect_top(top, 0, 63, 39, 47, 60)     # tall block against the wall
    rect_top(top, 0, 15, 32, 38, 34)     # west column with the hose port
    rect_top(top, 16, 63, 32, 38, 28)    # lower front block
    for x in range(16, 24):              # chamfered west shoulder of the lower block
        for y in range(32, 39):
            top[(x, y)] = 21 + (x - 16)
    rect_top(top, 22, 41, 24, 31, 20)    # drawer cabinet stepping out
    cabinet(v, top, wall_sides='n')

    # Tall block front (surface at y=40): inset panel with LED grid and vents, seams.
    recess(v, 24, 54, 36, 53, 40)
    led_grid(v, 39, 40, 3, 4, 40, seed=2)
    for vx in (30, 33):
        v.box(vx, vx + 1, 41, 41, 41, 46, NV2)
    v.paint(18, 18, 40, 40, 34, 57, MD)
    v.paint(0, 63, 40, 40, 55, 55, MD)
    recess(v, 3, 11, 38, 54, 40, frame=MD, inner=MN3)
    # Vent slots on the tall block's top.
    for x0, x1 in ((8, 20), (40, 54)):
        for y in (42, 44):
            v.box(x0, x1, y, y, 59, 59, NV)
    # Lower block front (y=33): tall LED stripes.
    led_stripes(v, 44, 8, 24, 3, 33)
    # Drawer cabinet front (y=25): framed door with a slot handle.
    recess(v, 25, 38, 3, 17, 25)
    v.box(29, 34, 25, 25, 12, 13, NV2)
    v.box(29, 34, 26, 26, 12, 13, NV2)
    # West column front (y=33): hose port flange.
    ring_y(v, 9.5, 22.5, 31, 33, 6.0, 3.0, NV, fill=NV2)
    v.paint(0, 15, 33, 33, 30, 30, MD)

    path = (bezier((9.5, 31.0, 22.5), (9.5, 21.0, 22.5), (9.5, 13.0, 16.0), (9.5, 13.0, 9.0), 60)
            + bezier((9.5, 13.0, 9.0), (9.5, 13.0, 4.0), (6.0, 13.0, 3.5), (2.0, 13.0, 3.5), 30)
            + [(2.0 - i * 0.25, 13.0, 3.5) for i in range(1, 13)])
    tube(v, path, 3.5)
    ring_x(v, 0, 1, 13.0, 3.5, 4.5, NV)
    return v.finish(LAB_PAL)


# ---------------------------------------------------------------------------
# 3. Small computer desk with 2 monitors (lab_desk.vox), 80 x 24 x 27
# ---------------------------------------------------------------------------
def build_desk():
    sx, sy, sz = 80, 24, 27
    v = Vox(sx, sy, sz)
    top = {}
    rect_top(top, 0, 79, 0, 23, 14)
    cabinet(v, top, wall_sides='w')
    for x in (26, 53):
        v.paint(x, x, 1, 1, 2, 10, MD)
    recess(v, 4, 22, 3, 9, 1)
    recess(v, 57, 75, 3, 9, 1)
    led_grid(v, 33, 4, 4, 2, 1, seed=3)
    grey_keys(v, 2, 17, 9, 12, 14)
    grey_keys(v, 58, 73, 9, 12, 14)
    monitor(v, 2, 15, 14, 16, 7, 13, screen_prompt)
    monitor(v, 58, 15, 14, 16, 7, 13, screen_text)
    instrument_box(v, 23, 46, 7, 14, 14, 18)
    return v.finish(LAB_PAL)


# ---------------------------------------------------------------------------
# 4. Low lab bench with engraved top and grille skirt (lab_bench.vox), 48 x 24 x 10
# ---------------------------------------------------------------------------
def build_bench():
    sx, sy, sz = 48, 24, 10
    v = Vox(sx, sy, sz)
    for lx in (2, 43):
        for ly in (2, 19):
            v.box(lx, lx + 2, ly, ly + 2, 1, 6, MD)
            v.box(lx, lx + 2, ly, ly + 2, 0, 0, NV)
    v.box(3, 44, 3, 20, 3, 6, DK)
    for x in range(3, 45):
        v.box(x, x, 3, 3, 3, 6, NV if x % 2 else DK)
    v.box(3, 44, 3, 3, 6, 6, MD)
    v.box(0, 47, 0, 23, 7, 8, SKY)
    v.box(0, 47, 0, 23, 9, 9, LT)
    for x in range(sx):
        for y in range(sy):
            if x in (0, sx - 1) or y in (0, sy - 1):
                v.set(x, y, 9, HI)
                v.set(x, y, 8, MN2)
    # Engraved top: inset border groove, slots, small hatches and an arch.
    for x in range(3, 45):
        v.set(x, 3, 9, MN2)
        v.set(x, 20, 9, MN2)
    for y in range(3, 21):
        v.set(3, y, 9, MN2)
        v.set(44, y, 9, MN2)
    for y in (12, 15):
        v.box(6, 10, y, y, 9, 9, MD)
    for x0 in (13, 19, 25):
        for x in range(x0, x0 + 4):
            v.set(x, 5, 9, MN)
            v.set(x, 8, 9, MN)
        for y in range(5, 9):
            v.set(x0, y, 9, MN)
            v.set(x0 + 3, y, 9, MN)
    v.box(12, 33, 16, 16, 9, 9, MN2)
    for a in range(0, 181, 6):
        t = math.radians(a)
        v.set(int(round(38 + 5 * math.cos(t))), int(round(10 + 5 * math.sin(t))), 9, MN)
    v.box(33, 43, 10, 10, 9, 9, MN)
    return v.finish(LAB_PAL)


# ---------------------------------------------------------------------------
# 5. Big framed wall display with green UI windows (lab_wall_display.vox), 44 x 8 x 42
# ---------------------------------------------------------------------------
def ui_window(v, x0, x1, z0, z1, y):
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            edge = x in (x0, x1) or z in (z0, z1)
            v.set(x, y, z, GRN if edge else SCR)


def build_wall_display():
    sx, sy, sz = 44, 8, 42
    v = Vox(sx, sy, sz)
    v.box(0, 43, 1, 7, 0, 1, NV)
    v.box(0, 43, 0, 7, 2, 41, MN)
    v.box(0, 43, 0, 7, 41, 41, LT)
    v.box(0, 43, 0, 0, 41, 41, HI)
    v.box(0, 43, 0, 0, 2, 40, LT)
    v.box(0, 0, 0, 0, 2, 41, HI)
    v.box(43, 43, 0, 0, 2, 41, MD)
    v.box(3, 40, 0, 0, 4, 38, MD)
    v.box(4, 39, 0, 0, 5, 37, 0)
    v.box(4, 39, 1, 1, 5, 37, SCR)
    for z in range(5, 38, 3):
        v.box(4, 39, 1, 1, z, z, DGR if z < 14 else SCR)
    y = 1
    ui_window(v, 19, 37, 7, 35, y)
    for dx, dz in ((0, 2), (1, 1), (0, 0)):
        v.set(22 + dx, y, 30 + dz, GRN)
    v.box(25, 26, y, y, 30, 30, GHI)
    v.box(22, 34, y, y, 26, 26, DGR)
    v.box(22, 30, y, y, 23, 23, DGR)
    ui_window(v, 5, 19, 24, 34, y)
    for z, a, b in ((31, 7, 16), (29, 7, 12), (27, 7, 15)):
        v.box(a, b, y, y, z, z, GRN)
    ui_window(v, 5, 11, 7, 21, y)
    for z in (18, 15, 12):
        v.box(7, 9, y, y, z, z, GRN)
    ui_window(v, 12, 27, 7, 21, y)
    for i, hgt in enumerate((5, 9, 6, 11, 4, 8, 7)):
        x = 14 + i * 2
        for dz in range(hgt):
            v.set(x, y, 9 + dz, YEL if dz < hgt - 2 else RED)
    v.box(13, 26, y, y, 8, 8, GRN)
    v.box(40, 41, 0, 0, 3, 3, GRN)
    return v.finish(LAB_PAL)


# ---------------------------------------------------------------------------
# 6. Wall console with LED grid and a sagging ribbed hose (lab_hose_console.vox), 24 x 64 x 22
#    Console box against the east wall (y 0..23); hose runs north to a wall flange (y=63).
# ---------------------------------------------------------------------------
def build_hose_console():
    sx, sy, sz = 24, 64, 22
    v = Vox(sx, sy, sz)
    top = {}
    rect_top(top, 0, 23, 0, 23, 22)
    cabinet(v, top, wall_sides='e')
    led_grid(v, 8, 4, 4, 5, 1, seed=4)
    v.paint(1, 2, 1, 1, 2, 19, LT)
    path = []
    for i in range(0, 4 * 40 + 1):
        y = 22.0 + i * 0.25
        path.append((10.0, y, 13.5 - 2.5 * math.sin(math.pi * (y - 22.0) / 41.0)))
    tube(v, path, 3.5)
    ring_y(v, 10.0, 13.5, 22, 24, 5.0, 0.0, NV)
    ring_y(v, 10.0, 13.5, 61, 63, 6.5, 0.0, NV)
    ring_y(v, 10.0, 13.5, 60, 60, 5.0, 3.5, DK)
    for bx, bz in ((5.5, 9.0), (14.5, 9.0), (5.5, 18.0), (14.5, 18.0)):
        v.set(int(bx), 60, int(bz), G3)
    return v.finish(LAB_PAL)


# ---------------------------------------------------------------------------
# 7. Orange open-top hover car (lab_hover_car.vox), 80 x 32 x 27, nose to the west (x=0)
# ---------------------------------------------------------------------------
CAR_PAL = [
    (255, 206, 120),  # 1  OHI
    (255, 172, 90),   # 2  OLT
    (255, 139, 24),   # 3  OMN
    (238, 115, 0),    # 4  OMD
    (205, 98, 0),     # 5  OSH
    (123, 57, 0),     # 6  ODK
    (41, 41, 41),     # 7  SKIRT
    (72, 72, 80),     # 8  SKIRT2
    (170, 255, 255),  # 9  GLASS_HI
    (0, 205, 205),    # 10 GLASS
    (0, 156, 156),    # 11 GLASS_DK
    (24, 139, 255),   # 12 GLASS_BL
    (170, 170, 170),  # 13 SEAT_LT
    (123, 123, 123),  # 14 SEAT
    (90, 90, 90),     # 15 SEAT_DK
    (22, 22, 26),     # 16 BLACK
    (255, 70, 60),    # 17 RED
    (123, 0, 0),      # 18 RED_DK
    (255, 250, 200),  # 19 HEAD
    (205, 210, 220),  # 20 CHROME
    (88, 48, 14),     # 21 FLOOR
    (90, 230, 255),   # 22 HOVER glow
]
(OHI, OLT, OMN, OMD, OSH, ODK, SKIRT, SKIRT2, GLASS_HI, GLASS, GLASS_DK, GLASS_BL,
 SEAT_LT, SEAT, SEAT_DK, BLACK, CRED, CRED_DK, HEAD, CHROME, FLOOR, HOVER) = range(1, 23)


def car_plan(x, y, sx, sy, inset):
    """Rounded-rectangle plan of the car body (front corners round 7, rear 5)."""
    x0, x1, y0, y1 = inset, sx - 1 - inset, inset, sy - 1 - inset
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    r = (7 if x < sx // 2 else 5) - inset // 2
    cx = x0 + r if x < x0 + r else (x1 - r if x > x1 - r else x)
    cy = y0 + r if y < y0 + r else (y1 - r if y > y1 - r else y)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r + r


def build_hover_car():
    sx, sy, sz = 80, 32, 27
    v = Vox(sx, sy, sz)
    for y in range(sy):
        for x in range(sx):
            if car_plan(x, y, sx, sy, 3):
                v.box(x, x, y, y, 0, 1, SKIRT if (x + y) % 5 else SKIRT2)
            if car_plan(x, y, sx, sy, 2):
                v.set(x, y, 2, HOVER if (x % 6 == 0 and car_plan(x, y, sx, sy, 3) and
                                         not car_plan(x, y, sx, sy, 4)) else SKIRT)
            if not car_plan(x, y, sx, sy, 0):
                continue
            # Body height: nose rounds down at the west end, rear deck at z 14.
            top = 13 if x >= 6 else 9 + (x * 4) // 6
            for z in range(3, top + 1):
                if z >= 11 and not car_plan(x, y, sx, sy, 1):
                    continue
                if z == 3:
                    c = OSH
                elif z == top:
                    c = OLT if car_plan(x, y, sx, sy, 2) else OHI
                elif z == 8:
                    c = OMD
                else:
                    c = OMN
                v.set(x, y, z, c)
    # Cockpit tub: hollow from z 6 up between the windscreen (x 31) and the rear cowl (x 58).
    for y in range(3, 29):
        for x in range(32, 58):
            for z in range(6, 14):
                v.set(x, y, z, 0)
            v.set(x, y, 5, FLOOR)
    v.box(32, 34, 4, 27, 6, 14, BLACK)          # dashboard
    v.box(32, 34, 4, 27, 14, 14, SEAT_DK)
    for y in (9, 13, 18, 22):
        v.set(33, y, 14, CRED if y in (9, 22) else HOVER)
    # Two bucket seats facing the nose.
    for y0 in (5, 18):
        v.box(41, 52, y0, y0 + 8, 6, 9, SEAT)
        v.box(41, 52, y0, y0 + 8, 9, 9, SEAT_LT)
        v.box(42, 51, y0 + 1, y0 + 7, 9, 9, SEAT)
        v.box(41, 52, y0, y0, 6, 9, SEAT_DK)
        for z in range(10, 19):
            xb = 51 + (z - 10) // 4
            v.box(xb, xb + 3, y0, y0 + 8, z, z, SEAT if z < 18 else SEAT_LT)
            v.set(xb, y0, z, SEAT_DK)
    # Raked windscreen with a chrome frame.
    for z in range(14, 26):
        xw = 28 + (z - 14) // 4
        for y in range(3, 29):
            c = GLASS_BL if z < 17 else GLASS
            if (y - (z - 14) * 2) % 13 in (0, 1):
                c = GLASS_HI
            if y in (3, 28) or z == 25:
                c = CHROME
            v.box(xw, xw + 1, y, y, z, z, c)
    # Hood scoop and side intake.
    v.box(8, 22, 11, 20, 14, 14, OMD)
    v.box(9, 21, 12, 19, 14, 14, OLT)
    for x in range(12, 20):
        for z in range(5, 11):
            if 2.0 <= math.hypot(x + 0.5 - 16, z + 0.5 - 8.0) <= 3.4:
                v.set(x, 0, z, ODK)
                v.set(x, 31, z, ODK)
    # Nose: headlights and grille.
    for y0 in (6, 22):
        for x in range(0, 3):
            for y in range(y0, y0 + 4):
                if v.get(x, y, 8) and not v.get(x - 1, y, 8):
                    v.box(x, x, y, y, 7, 9, HEAD)
    for y in range(12, 20):
        for x in range(0, 3):
            if v.get(x, y, 6) and not v.get(x - 1, y, 6):
                v.box(x, x, y, y, 4, 7, BLACK if y % 2 else CHROME)
    # Side vent grille, door seams and handle on both flanks.
    for yy in (0, 31):
        for x in range(14, 27, 2):
            v.box(x, x, yy, yy, 4, 5, BLACK)
        for x in (31, 58):
            v.paint(x, x, yy, yy, 3, 12, ODK)
        v.box(52, 56, yy, yy, 10, 10, ODK)
    # Rear cowl: tall rounded hump with dark vents and a ring emblem.
    for x in range(58, 78):
        for y in range(5, 27):
            if x < 64:
                h = 14 + (x - 58) * 10 // 6
            elif x <= 73:
                h = 24
            else:
                h = 24 - (x - 73) * 2
            dy = min(y - 5, 26 - y)
            if dy < 3:
                h -= (3 - dy)
            for z in range(14, h + 1):
                c = OLT if z == h else (OMD if dy == 0 else OMN)
                v.set(x, y, z, c)
    for x in range(59, 64):
        for y in range(8, 24, 3):
            z = 14 + (x - 58) * 10 // 6
            v.set(x, y, z, BLACK)
    for x in range(65, 74):
        for z in range(14, 21):
            d = math.hypot((x + 0.5 - 69.5) / 1.1, z + 0.5 - 17.5)
            if 2.0 <= d <= 3.4:
                v.set(x, 5, z, ODK)
                v.set(x, 26, z, ODK)
    # Tail lights.
    for y0 in (4, 24):
        for y in range(y0, y0 + 4):
            for x in range(76, 80):
                if v.get(x, y, 8) and not v.get(x + 1, y, 8):
                    v.box(x, x, y, y, 6, 9, CRED)
    v.paint(70, 76, 0, 1, 6, 8, CRED_DK)
    v.paint(71, 75, 0, 0, 7, 7, CRED)
    return v.finish(CAR_PAL)


# ---------------------------------------------------------------------------
# 8. Green square stool with the Capsule Corp logo (lab_stool.vox), 16 x 15 x 10 (sprite model)
#    The seat top is the sprite's top-down art (rows 0..14), its front the sprite's side band.
# ---------------------------------------------------------------------------
STOOL_PAL = [
    (123, 255, 32),   # 1 rim bright green
    (0, 123, 8),      # 2 dark green
    (0, 172, 24),     # 3 mid green
    (0, 213, 41),     # 4 light green
    (172, 172, 172),  # 5 logo light grey
    (148, 148, 148),  # 6 logo grey / leg
    (115, 115, 115),  # 7 logo dark
    (90, 90, 90),     # 8 caster grey
    (16, 16, 16),     # 9 caster black
]
STOOL_TOP = [
    "1111111111111111",
    "1122222222222211",
    "1222222222222221",
    "1223444444443221",
    "1234454444444321",
    "1344536678564431",
    "1244363335384421",
    "1344434446834431",
    "1244444463344421",
    "1344444634454431",
    "1244544344568421",
    "1345684444383431",
    "1343834444434431",
    "1344344444444431",
    "1133333333333311",
]
STOOL_FRONT = [  # z 8 down to z 5
    "2111111111111112",
    "2333434343333322",
    "2333343434333322",
    "2233434333332222",
]


def build_stool():
    sx, sy, sz = 16, 15, 10
    v = Vox(sx, sy, sz)
    for (lx, ly) in ((1, 1), (14, 1), (1, 13), (14, 13)):
        v.box(lx - 1, lx + 1, ly - 1, ly + 1, 0, 1, 9)
        v.box(lx, lx, ly, ly, 0, 1, 8)
        v.box(lx, lx, ly, ly, 2, 4, 6)
    v.box(0, 15, 0, 14, 5, 8, 3)
    for i, row in enumerate(STOOL_FRONT):
        for x, ch in enumerate(row):
            v.set(x, 0, 8 - i, int(ch))
    for y in range(sy):
        for x in (0, 15):
            v.set(x, y, 8, 1)
            v.set(x, y, 5, 2)
    for r, row in enumerate(STOOL_TOP):
        for x, ch in enumerate(row):
            v.set(x, sy - 1 - r, 9, int(ch))
    return v.finish(STOOL_PAL)


# ---------------------------------------------------------------------------
# 9. Blue cylinder canister with a glowing green dome lid (lab_canister.vox), 16 x 16 x 17
# ---------------------------------------------------------------------------
CAN_PAL = [
    (0, 32, 139),     # 1 deep navy
    (0, 82, 222),     # 2 dark blue
    (0, 106, 255),    # 3 blue
    (32, 131, 255),   # 4 mid blue
    (74, 156, 255),   # 5 light blue
    (148, 197, 255),  # 6 pale blue
    (255, 255, 255),  # 7 specular
    (32, 98, 65),     # 8 dome shadow green
    (32, 164, 65),    # 9 dome green
    (32, 189, 123),   # 10 dome light
    (0, 255, 49),     # 11 glow green
    (148, 255, 74),   # 12 glow lime
    (255, 255, 123),  # 13 glow core
]


def build_canister():
    sx, sy, sz = 16, 16, 17
    v = Vox(sx, sy, sz)
    cx = cy = 8.0
    for z in range(0, 12):
        for y in range(sy):
            for x in range(sx):
                dx, dy = x + 0.5 - cx, y + 0.5 - cy
                if dx * dx + dy * dy > 7.6 * 7.6:
                    continue
                # Light comes from the front-left: shade by the surface normal's angle.
                a = math.degrees(math.atan2(-dy, dx))
                k = math.cos(math.radians(a + 120))
                c = 6 if k > 0.75 else (5 if k > 0.35 else (4 if k > -0.1 else (3 if k > -0.5 else 2)))
                if k > 0.93 and 3 <= z <= 9:
                    c = 7
                if z in (0, 1):
                    c = 1 if z == 0 else 2
                elif z in (9, 10):
                    c = 1 if z == 9 else 2
                elif z == 11:
                    c = 6 if dx * dx + dy * dy > 5.5 * 5.5 else 2
                v.set(x, y, z, c)
    for z in range(12, 17):
        rz = math.sqrt(max(0.0, 6.6 * 6.6 - (z - 11.5) ** 2 * 1.6))
        for y in range(sy):
            for x in range(sx):
                dx, dy = x + 0.5 - cx, y + 0.5 - cy
                d = math.hypot(dx, dy)
                if d > rz:
                    continue
                if d < 2.0 and z >= 15:
                    c = 13
                elif d < 3.2 and z >= 14:
                    c = 12
                elif d < 4.2 and z >= 13:
                    c = 11
                elif dx < -2 and dy < 1 and z >= 14:
                    c = 7 if d > 3.6 else 10
                elif dy > 3 or dx > 4:
                    c = 8
                else:
                    c = 9 if d < rz - 1 else 10
                v.set(x, y, z, c)
    return v.finish(CAN_PAL)


# ---------------------------------------------------------------------------
# 10. Keyboard terminal on a blue pedestal (lab_keyboard_stand.vox), 24 x 10 x 15 (sprite model)
#     A light-blue framed grey keyboard with a separate keypad, tilted toward the user (south).
# ---------------------------------------------------------------------------
def build_keyboard_stand():
    sx, sy, sz = 24, 10, 15
    v = Vox(sx, sy, sz)
    v.box(6, 17, 2, 8, 0, 0, NV)
    v.box(7, 16, 3, 7, 1, 1, DK)
    v.box(9, 14, 4, 7, 2, 8, MD)
    v.box(9, 9, 4, 7, 2, 8, MN)
    v.box(14, 14, 4, 7, 2, 8, DK)
    for y in range(sy):
        zt = 10 + (y * 4) // (sy - 1)
        v.box(0, 23, y, y, zt - 2, zt - 1, MN)
        for x in range(sx):
            rim = x in (0, sx - 1, 17) or y in (0, sy - 1)
            if rim:
                c = HI if y == 0 or x == 0 else LT
            elif x < 17:
                c = G4 if (x + y) % 2 else G2
                if (x * 3 + y * 5) % 7 == 0:
                    c = G6
            else:
                c = G3 if (x + y) % 2 else G1
            v.set(x, y, zt, c)
        v.set(0, y, zt - 1, LT)
    v.box(0, 23, 0, 0, 8, 10, SKY)
    v.box(19, 21, 1, 1, 10, 10, GRN)
    return v.finish(LAB_PAL)


def main():
    out_dir = os.path.join("assets", "models", "interiors")
    models = [
        ("lab_console.vox", build_console),
        ("lab_wall_machine.vox", build_wall_machine),
        ("lab_desk.vox", build_desk),
        ("lab_bench.vox", build_bench),
        ("lab_wall_display.vox", build_wall_display),
        ("lab_hose_console.vox", build_hose_console),
        ("lab_hover_car.vox", build_hover_car),
        ("lab_stool.vox", build_stool),
        ("lab_canister.vox", build_canister),
        ("lab_keyboard_stand.vox", build_keyboard_stand),
    ]
    for fname, fn in models:
        sx, sy, sz, data, pal = fn()
        path = os.path.join(out_dir, fname)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
