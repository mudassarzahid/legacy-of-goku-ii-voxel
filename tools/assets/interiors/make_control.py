#!/usr/bin/env python3
"""Generate Capsule Corp control room console banks (control_west.vox, control_east.vox).

Run from the repository root:
  python3 tools/assets/interiors/make_control.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from voxlib import hollow_interior, write_vox  # noqa: E402

# Capsule Corp blue equipment palette (colour index = position + 1), matching the 2D art.
PAL = [
    (213, 238, 255),  # 1  HI   highlight rim
    (148, 205, 255),  # 2  LT   light top surface
    (90, 172, 255),   # 3  MN   main casing body
    (24, 139, 255),   # 4  MD   mid-dark seams & shading
    (0, 82, 172),     # 5  DK   deep blue shade
    (0, 57, 123),     # 6  NV   navy housing / plinth
    (0, 40, 90),      # 7  NV2  deepest recess / vent slot
    (182, 224, 255),  # 8  SKY  slab under-rim
    (120, 190, 255),  # 9  MN2  lighter recessed panel
    (60, 150, 250),   # 10 MN3  side panel shade
    (41, 41, 41),     # 11 G6   rack dark charcoal body
    (90, 90, 90),     # 12 G5   rack grey slats & trim
    (123, 123, 123),  # 13 G4   mid grey bezel
    (156, 156, 156),  # 14 G3   light grey bezel rim
    (255, 90, 90),    # 15 RED  glowing red indicator
    (90, 255, 90),    # 16 GRN  glowing green indicator
    (18, 22, 30),     # 17 BK   deep dark cavity
]
HI, LT, MN, MD, DK, NV, NV2, SKY, MN2, MN3, G6, G5, G4, G3, RED, GRN, BK = range(1, 18)


class Grid:
    """Flat voxel grid data[(z * sy + y) * sx + x] with bounds-checked writes."""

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
        for z in range(max(0, z0), min(self.sz - 1, z1) + 1):
            for y in range(max(0, y0), min(self.sy - 1, y1) + 1):
                off = (z * self.sy + y) * self.sx
                for x in range(max(0, x0), min(self.sx - 1, x1) + 1):
                    if self.data[off + x]:
                        self.data[off + x] = c

    def finish(self):
        return self.sx, self.sy, self.sz, hollow_interior(self.sx, self.sy, self.sz, self.data), PAL


def edge_dist(top, sx, sy, x, y, z, wall_sides, maxd=2):
    for r in range(maxd + 1):
        rr = r + 1
        for dy in range(-rr, rr + 1):
            for dx in range(-rr, rr + 1):
                if max(abs(dx), abs(dy)) != rr:
                    continue
                nx, ny = x + dx, y + dy
                if ny >= sy and "n" in wall_sides:
                    continue
                if nx >= sx and "e" in wall_sides:
                    continue
                if nx < 0 and "w" in wall_sides:
                    continue
                if ny < 0 and "s" in wall_sides:
                    continue
                if nx < 0 or ny < 0 or nx >= sx or ny >= sy or top.get((nx, ny), 0) <= z:
                    return r
    return maxd + 1


def cabinet(g, top, wall_sides="n"):
    """Build machined equipment blocks: 2-px overhanging top slab, 1-px inset body, 2-px navy plinth."""
    for (x, y), t in top.items():
        for z in range(t):
            d = edge_dist(top, g.sx, g.sy, x, y, z, wall_sides)
            if z >= t - 2:
                if d == 0:
                    c = HI if z == t - 1 else SKY
                else:
                    c = LT
                g.set(x, y, z, c)
            elif z >= 2:
                if d >= 1:
                    g.set(x, y, z, MD if (z == t - 3 and d == 1) else MN)
            elif d >= 2:
                g.set(x, y, z, NV)


def rect_top(top, x0, x1, y0, y1, h):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            top[(x, y)] = h


def bezier(p0, p1, p2, p3, n):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        pts.append(tuple(
            u * u * u * p0[k] + 3 * u * u * t * p1[k] + 3 * u * t * t * p2[k] + t * t * t * p3[k]
            for k in range(3)
        ))
    return pts


def ribbed_tube(g, pts, radius=3.5, rib=2.0):
    """Ribbed blue hose along a 3D path, alternating bright/dark rings lit from above."""
    best = {}
    s = 0.0
    prev = pts[0]
    for p in pts:
        s += math.dist(prev, p)
        prev = p
        rr = int(math.ceil(radius)) + 1
        for z in range(int(p[2]) - rr, int(p[2]) + rr + 1):
            for y in range(int(p[1]) - rr, int(p[1]) + rr + 1):
                for x in range(int(p[0]) - rr, int(p[0]) + rr + 1):
                    dx, dy, dz = x + 0.5 - p[0], y + 0.5 - p[1], z + 0.5 - p[2]
                    d2 = dx * dx + dy * dy + dz * dz
                    if d2 <= radius * radius and d2 < best.get((x, y, z), (1e9,))[0]:
                        best[(x, y, z)] = (d2, s, dz, dx)
    for (x, y, z), (_, s, dz, dx) in best.items():
        ring = int(s / rib) % 2 == 0
        if dz > 0.55 * radius:
            c = HI if ring else MN
        elif dz < -0.45 * radius:
            c = MD if ring else NV
        elif dx < -0.35 * radius:
            c = HI if ring else LT
        elif dx > 0.45 * radius:
            c = MN if ring else DK
        else:
            c = LT if ring else MD
        g.set(x, y, z, c)


def port_collar_y(g, cx, cz, y_face, facing_south=True, r_out=6.0, r_in=3.6):
    """Circular blue metallic hose flange mounted on a south or north vertical face."""
    dy_out = -1 if facing_south else 1
    y_ring0 = min(y_face, y_face + dy_out)
    y_ring1 = max(y_face, y_face + dy_out)
    for y in range(y_ring0, y_ring1 + 1):
        for z in range(int(cz - r_out) - 1, int(cz + r_out) + 2):
            for x in range(int(cx - r_out) - 1, int(cx + r_out) + 2):
                dx, dz = x + 0.5 - cx, z + 0.5 - cz
                d = math.hypot(dx, dz)
                if d <= r_out:
                    if d < r_in:
                        g.set(x, y, z, NV2)
                    elif d < r_in + 1.0:
                        g.set(x, y, z, NV)
                    else:
                        if dz - dx > 1.2:
                            c = HI if y == y_face + dy_out else LT
                        elif dz - dx < -1.8:
                            c = DK if y == y_face + dy_out else MD
                        else:
                            c = LT if y == y_face + dy_out else MN
                        g.set(x, y, z, c)


def port_collar_x(g, cy, cz, x_face, facing_west=True, r_out=5.8, r_in=3.6):
    """Circular blue metallic hose flange mounted on a west or east vertical face."""
    dx_out = -1 if facing_west else 1
    x0 = min(x_face, x_face + dx_out)
    x1 = max(x_face, x_face + dx_out)
    for x in range(x0, x1 + 1):
        for z in range(int(cz - r_out) - 1, int(cz + r_out) + 2):
            for y in range(int(cy - r_out) - 1, int(cy + r_out) + 2):
                dy, dz = y + 0.5 - cy, z + 0.5 - cz
                d = math.hypot(dy, dz)
                if d <= r_out:
                    if d < r_in:
                        g.set(x, y, z, NV2)
                    elif d < r_in + 1.0:
                        g.set(x, y, z, NV)
                    else:
                        if dz > 1.2:
                            c = HI if x == x_face + dx_out else LT
                        elif dz < -1.8:
                            c = DK if x == x_face + dx_out else MD
                        else:
                            c = LT if x == x_face + dx_out else MN
                        g.set(x, y, z, c)


def panel_3x5_leds(g, x0, z0, y_face):
    """3x5 red/green 2x2 LED grid in a recessed navy bezel matching the 2D console panel."""
    # Outer frame: x0..x0+11, z0..z0+17 (12 wide x 18 tall)
    g.box(x0, x0 + 11, y_face, y_face, z0, z0 + 17, MD)
    g.box(x0 + 1, x0 + 11, y_face, y_face, z0, z0, HI)
    g.box(x0 + 11, x0 + 11, y_face, y_face, z0, z0 + 16, HI)
    # Recessed navy inner housing at y_face + 1 (clear y_face inside frame)
    g.box(x0 + 1, x0 + 10, y_face, y_face, z0 + 1, z0 + 16, 0)
    g.box(x0 + 1, x0 + 10, y_face + 1, y_face + 1, z0 + 1, z0 + 16, NV)
    # 5 rows (bottom to top) x 3 cols of 2x2 glowing LEDs
    pattern = [
        (GRN, RED, GRN),
        (RED, RED, RED),
        (RED, RED, GRN),
        (RED, GRN, GRN),
        (RED, GRN, RED),
    ]
    for r, row in enumerate(pattern):
        zb = z0 + 2 + r * 3
        for col, c in enumerate(row):
            xb = x0 + 2 + col * 3
            g.box(xb, xb + 1, y_face + 1, y_face + 1, zb, zb + 1, c)


def top_rack(g, x0, x1, y0, y1, z_top, row1, row2):
    """Horizontal dark-charcoal top console rack with 16 grey vent/key slats and 2 LED rows."""
    # Outer grey bezel flush at z_top, dark recessed interior at z_top - 1
    g.box(x0, x1, y0, y1, z_top, z_top, G5)
    g.box(x0 + 1, x1, y1, y1, z_top, z_top, G3)
    g.box(x1, x1, y0 + 1, y1, z_top, z_top, G3)
    g.box(x0 + 1, x1 - 1, y0 + 1, y1 - 1, z_top, z_top, 0)
    g.box(x0 + 1, x1 - 1, y0 + 1, y1 - 1, z_top - 1, z_top - 1, G6)
    # 16 vertical grey key/vent slats along the rear half (x = x0+2, x0+4, ..., x0+32)
    for i in range(16):
        x = x0 + 2 + i * 2
        g.box(x, x, y0 + 6, y0 + 7, z_top - 1, z_top - 1, G5)
        g.set(x, y0 + 6, z_top, G4)
        g.set(x, y0 + 4, z_top - 1, GRN if row1[i] == "G" else RED)
        g.set(x, y0 + 2, z_top - 1, GRN if row2[i] == "G" else RED)


def side_recess_x(g, x_face, y0, y1, z0, z1, inward_dx):
    """Recessed inspection panel on an east or west vertical face."""
    for z in range(z0, z1 + 1):
        for y in range(y0, y1 + 1):
            if y in (y0, y1) or z in (z0, z1):
                c = HI if (z == z1 or y == y0) else MD
                g.set(x_face, y, z, c)
            else:
                g.set(x_face, y, z, 0)
                g.set(x_face + inward_dx, y, z, MN2)


def side_recess_y(g, y_face, x0, x1, z0, z1, inward_dy):
    """Recessed inspection panel on a north or south vertical face."""
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            if x in (x0, x1) or z in (z0, z1):
                c = HI if (z == z1 or x == x0) else MD
                g.set(x, y_face, z, c)
            else:
                g.set(x, y_face, z, 0)
                g.set(x, y_face + inward_dy, z, MN2)


# West console bank, sagging ribbed hose, and SW side unit (40 x 96 x 48).
def build_control_west():
    sx, sy, sz = 40, 96, 48
    g = Grid(sx, sy, sz)

    top = {}
    rect_top(top, 0, 39, 64, 95, 48)  # NW tall server console
    rect_top(top, 0, 23, 0, 23, 24)   # SW side console
    cabinet(g, top, wall_sides="n")

    # --- NW console top deck (z=47, y=64..95) ---
    g.paint(15, 15, 65, 95, 47, 47, MD)
    g.paint(39, 39, 65, 95, 47, 47, MD)
    top_rack(g, 2, 36, 83, 92, 47, "GRGGRRGGRRGGGRRR", "RRRRRGRRRGGGRRGG")
    top_rack(g, 2, 36, 67, 76, 47, "GRGGRRGGGRGGRRRR", "RRRRRGGGRRRRRGGG")

    # --- NW console front face (y=65, x=1..38, z=2..45) ---
    g.paint(1, 1, 65, 65, 2, 45, HI)
    g.paint(38, 38, 65, 65, 2, 45, MD)
    # Stepped panel seam lines matching the 2D art
    g.paint(15, 15, 65, 65, 35, 45, MD)
    g.paint(1, 15, 65, 65, 35, 35, MD)
    g.paint(6, 6, 65, 65, 21, 34, MD)
    g.paint(1, 6, 65, 65, 21, 21, MD)
    g.paint(32, 32, 65, 65, 21, 27, MD)
    g.paint(37, 38, 65, 65, 36, 36, MD)

    # Upper-right recessed access hatch with U-shaped handle (x=26..36, z=28..44)
    g.box(26, 36, 65, 65, 28, 44, MN)
    g.box(26, 35, 65, 65, 44, 44, HI)
    g.box(26, 26, 65, 65, 29, 44, HI)
    g.box(26, 36, 65, 65, 28, 28, MD)
    g.box(36, 36, 65, 65, 28, 44, MD)
    # Recessed handle pocket
    g.box(29, 33, 65, 65, 30, 32, 0)
    g.box(29, 33, 66, 66, 30, 32, MN2)
    g.box(29, 29, 65, 65, 31, 32, DK)
    g.box(33, 33, 65, 65, 31, 32, DK)
    g.box(30, 32, 65, 65, 30, 30, DK)
    g.box(30, 32, 66, 66, 32, 32, MD)

    # Lower-right 3x5 LED panel (x=24..35, z=3..20)
    panel_3x5_leds(g, 24, 3, 65)

    # --- NW console east exposed side face (x=38, y=65..95, z=2..45) ---
    g.paint(38, 38, 65, 95, 24, 24, MD)
    side_recess_x(g, 38, 69, 91, 27, 42, -1)
    side_recess_x(g, 38, 69, 91, 5, 21, -1)
    for z in (31, 34, 37, 39):
        g.box(37, 37, 73, 87, z, z, NV2)
    for z in (9, 12, 15):
        g.box(37, 37, 73, 87, z, z, NV2)

    # --- NW console west side face (x=1, y=65..95, z=2..45), visible from west orbits ---
    g.paint(1, 1, 65, 95, 24, 24, MD)
    side_recess_x(g, 1, 69, 91, 27, 42, 1)
    side_recess_x(g, 1, 69, 91, 5, 21, 1)
    for z in (31, 34, 37, 39):
        g.box(2, 2, 73, 87, z, z, NV2)
    for z in (9, 12, 15):
        g.box(2, 2, 73, 87, z, z, NV2)

    # --- SW side console (x=0..23, y=0..23, z=0..23) ---
    g.paint(1, 1, 1, 1, 2, 21, HI)
    g.paint(22, 22, 1, 1, 2, 21, MD)
    panel_3x5_leds(g, 8, 3, 1)
    # Subtle inset seam on top deck
    for x in range(3, 21):
        g.set(x, 3, 23, MN2)
        g.set(x, 20, 23, MN2)
    for y in range(3, 21):
        g.set(3, y, 23, MN2)
        g.set(20, y, 23, MN2)
    # East exposed side face (x=22, y=1..22, z=2..21)
    side_recess_x(g, 22, 4, 19, 5, 18, -1)
    for z in (8, 11, 14):
        g.box(21, 21, 7, 16, z, z, NV2)
    # West side face (x=1, y=1..22, z=2..21), visible from west orbits
    side_recess_x(g, 1, 4, 19, 5, 18, 1)
    for z in (8, 11, 14):
        g.box(2, 2, 7, 16, z, z, NV2)
    # North back face (y=22, x=1..22, z=2..21) around hose port
    g.paint(1, 22, 22, 22, 19, 19, MD)

    # --- Ribbed connecting hose (NW front port y=64 -> SW back port y=23) ---
    port_collar_y(g, 12.0, 12.5, 65, facing_south=True, r_out=6.0, r_in=3.6)
    port_collar_y(g, 12.0, 12.5, 22, facing_south=False, r_out=5.6, r_in=3.6)
    hose_pts = []
    n_steps = 160
    for i in range(n_steps + 1):
        t = i / n_steps
        y = 64.5 - t * 42.0
        z = 12.5 - 2.2 * math.sin(math.pi * t)
        hose_pts.append((12.0, y, z))
    ribbed_tube(g, hose_pts, radius=3.6, rib=2.0)

    # The two cabinets share a low cable tray under the exposed hose.
    g.box(8, 23, 40, 63, 0, 1, G6)
    g.box(0, 23, 24, 39, 0, 1, G6)
    g.box(0, 23, 24, 24, 1, 1, G5)
    return g.finish()


# East console bank, mid-east side unit, and L-shaped hose (48 x 88 x 32).
def build_control_east():
    sx, sy, sz = 48, 88, 32
    g = Grid(sx, sy, sz)

    top = {}
    rect_top(top, 24, 47, 0, 87, 32)   # long east bank
    rect_top(top, 0, 23, 40, 63, 24)   # mid-east side console
    cabinet(g, top, wall_sides="n")

    # --- Long east bank top deck (x=24..47, y=0..87, z=30..31) ---
    g.paint(47, 47, 0, 87, 31, 31, MD)
    g.paint(24, 24, 0, 87, 31, 31, HI)
    # Rear 4 segmented housing panels matching the 2D art (y=48, 56, 64, 72)
    for y_seam in (48, 56, 64, 72):
        g.box(25, 46, y_seam, y_seam, 31, 31, MD)
        g.box(25, 46, y_seam + 1, y_seam + 1, 31, 31, HI)
        g.paint(25, 25, y_seam, y_seam, 2, 29, MD)
        g.paint(46, 46, y_seam, y_seam, 2, 29, MD)

    # --- Long east bank south front face (y=1, x=25..46, z=2..29) ---
    g.paint(25, 25, 1, 1, 2, 29, HI)
    g.paint(46, 46, 1, 1, 2, 29, MD)
    # Tall 3-column LED stripe display (x=27..39, z=4..26)
    g.box(27, 39, 1, 1, 4, 26, MD)
    g.box(27, 27, 1, 1, 4, 25, HI)
    g.box(27, 38, 1, 1, 4, 4, HI)
    g.box(28, 38, 1, 1, 5, 25, 0)
    g.box(28, 38, 2, 2, 5, 25, NV)
    col_spans = ((29, 30), (32, 34), (36, 37))
    for band in range(9):
        zb = 7 + band * 2
        c = RED if band % 2 == 0 else GRN
        for xa, xb in col_spans:
            g.box(xa, xb, 2, 2, zb, zb + 1, c)

    # --- Long east bank exposed west side face (x=25, y=1..87, z=2..29) ---
    # Panel seams and recessed vents in the north alcove (y=64..86) and front stretch (y=2..39)
    side_recess_x(g, 25, 67, 84, 6, 26, 1)
    for z in (10, 13, 16, 19, 22):
        g.box(26, 26, 70, 81, z, z, NV2)
    g.paint(25, 25, 34, 34, 2, 29, MD)
    g.paint(25, 25, 8, 8, 2, 29, MD)
    # Clean recessed maintenance hatch above the elbow hose
    side_recess_x(g, 25, 12, 31, 19, 27, 1)

    # --- Long east bank east side face (x=46, y=1..87, z=2..29), visible from east orbits ---
    g.paint(46, 46, 24, 24, 2, 29, MD)
    side_recess_x(g, 46, 74, 84, 6, 26, -1)
    for z in (10, 13, 16, 19, 22):
        g.box(45, 45, 76, 82, z, z, NV2)
    side_recess_x(g, 46, 28, 44, 6, 26, -1)
    for z in (10, 13, 16, 19, 22):
        g.box(45, 45, 31, 41, z, z, NV2)
    side_recess_x(g, 46, 4, 20, 6, 26, -1)
    for z in (10, 13, 16, 19, 22):
        g.box(45, 45, 7, 17, z, z, NV2)

    # --- Mid-east side console (x=0..23, y=40..63, z=0..23) ---
    g.paint(1, 1, 41, 41, 2, 21, HI)
    # Subtle inset seam on top deck
    for x in range(3, 21):
        g.set(x, 43, 23, MN2)
        g.set(x, 60, 23, MN2)
    for y in range(43, 61):
        g.set(3, y, 23, MN2)
        g.set(20, y, 23, MN2)
    # West exposed side face (x=1, y=41..62, z=2..21)
    side_recess_x(g, 1, 44, 59, 5, 18, 1)
    for z in (8, 11, 14):
        g.box(2, 2, 47, 56, z, z, NV2)
    # North back face (y=62, x=1..23, z=2..21), visible from rear/side orbits
    side_recess_y(g, 62, 4, 20, 5, 18, -1)
    for z in (8, 11, 14):
        g.box(7, 17, 61, 61, z, z, NV2)

    # --- L-shaped ribbed hose (mid-east south port -> 90 deg bend -> east bank west flange) ---
    port_collar_y(g, 12.0, 11.5, 41, facing_south=True, r_out=6.0, r_in=3.6)
    port_collar_x(g, 19.5, 10.0, 25, facing_west=True, r_out=5.8, r_in=3.6)
    p_straight = [
        (12.0, 40.5 - i * 0.25, 11.5 - 1.5 * (i / 60.0))
        for i in range(61)  # y: 40.5 -> 25.5, z: 11.5 -> 10.0
    ]
    p_elbow = bezier(
        (12.0, 25.5, 10.0),
        (12.0, 19.5, 10.0),
        (12.0, 19.5, 10.0),
        (18.0, 19.5, 10.0),
        40,
    )
    p_east = [
        (18.0 + i * 0.25, 19.5, 10.0)
        for i in range(1, 27)  # x: 18.25 -> 24.5
    ]
    ribbed_tube(g, p_straight + p_elbow[1:] + p_east, radius=3.6, rib=2.0)

    # Match the stepped footprint at the elbow.
    g.box(0, 23, 32, 71, 0, 0, G6)
    g.box(8, 23, 16, 31, 0, 1, G6)
    g.box(8, 23, 16, 16, 1, 1, G5)
    return g.finish()


def main():
    out_dir = os.path.join("assets", "models", "interiors")
    for fname, builder in (
        ("control_west.vox", build_control_west),
        ("control_east.vox", build_control_east),
    ):
        sx, sy, sz, data, pal = builder()
        path = os.path.join(out_dir, fname)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
