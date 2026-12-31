#!/usr/bin/env python3
"""Generate West City's round capsule towers (area 5/2) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_capsule_tower.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "west_city")

PALETTE = [
    (250, 250, 252),  # 1 white wall
    (236, 236, 240),  # 2 wall
    (222, 222, 228),  # 3 wall shade
    (198, 198, 206),  # 4 light grey (lips, hatch rim)
    (164, 164, 174),  # 5 groove grey
    (128, 128, 140),  # 6 dark grey (hood undersides, frame)
    (96, 96, 108),    # 7 charcoal (recess shadow)
    (150, 92, 52),    # 8 door wood
    (118, 70, 38),    # 9 door wood dark
    (182, 120, 70),   # 10 door wood light
    (230, 196, 90),   # 11 brass handle
    (210, 210, 216),  # 12 porch stone
    (186, 186, 194),  # 13 porch edge
    (0, 0, 0),        # 14 (unused)
    (0, 0, 0),        # 15 (unused)
    (0, 0, 0),        # 16 (unused)
    (0, 0, 0),        # 17 (unused)
    (0, 0, 205),      # 18 glass edge  (windows=18-22 glow at night, as the red buildings)
    (32, 98, 255),    # 19 glass
    (115, 115, 255),  # 20 glass mid
    (148, 148, 255),  # 21 glass light
    (213, 213, 255),  # 22 glass streak
]
WHITE, WALL, WALL_S, LGREY, GROOVE, DGREY, CHAR = 1, 2, 3, 4, 5, 6, 7
WOOD, WOOD_D, WOOD_L, BRASS, PORCH, PORCH_E = 8, 9, 10, 11, 12, 13
G_EDGE, G_MID, G_SOFT, G_LIGHT, G_STREAK = 18, 19, 20, 21, 22


class Grid:
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def put(self, x, y, z, c):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            self.data[(z * self.sy + y) * self.sx + x] = c

    def get(self, x, y, z):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            return self.data[(z * self.sy + y) * self.sx + x]
        return 0

    def write(self, name):
        data = hollow_interior(self.sx, self.sy, self.sz, self.data)
        path = os.path.join(OUT_DIR, name)
        n = write_vox(path, self.sx, self.sy, self.sz, data, PALETTE + entrances.COLORS)
        print(f"wrote {path}: {self.sx}x{self.sy}x{self.sz}, {n} voxels")


def _angle(dx, dy):
    """Degrees round the axis from the front: 0 south, +90 east, -90 west."""
    return math.degrees(math.atan2(dx, -dy))


def _wall_colour(x, y, z, ang):
    # The art lights the towers from the west: the east flank is a shade darker.
    n = h3(x, y, z, 11)
    if ang > 60:
        return WALL_S if n < 0.7 else WALL
    if ang < -40:
        return WHITE if n < 0.6 else WALL
    return WALL if n < 0.7 else WHITE


class Tower:
    """One capsule: cylinder radius r centred (cx, cy), `tiers` window storeys over a base storey."""

    def __init__(self, sx, sy, r, base_h, tier_h, tiers, dome_h):
        self.cx, self.cy, self.r = sx / 2.0, sy / 2.0, r
        self.base_h, self.tier_h, self.tiers, self.dome_h = base_h, tier_h, tiers, dome_h
        self.wall_h = base_h + tier_h * tiers
        self.g = Grid(sx, sy, self.wall_h + dome_h + 3)

    def radius_at(self, z):
        """Outer radius at height z: the cylinder, then the ellipsoid dome."""
        if z < self.wall_h:
            return self.r
        k = (z - self.wall_h + 0.5) / self.dome_h
        return self.r * math.sqrt(max(0.0, 1.0 - k * k))

    def build(self, window_arcs):
        g, r = self.g, self.r
        cap_r = r * 0.42
        top = self.wall_h + self.dome_h
        hatch_z = None
        for z in range(top):
            rz = self.radius_at(z)
            if rz < cap_r:
                hatch_z = z
                break
            ring = self._is_groove(z)
            for y in range(int(self.cy - rz) - 1, int(self.cy + rz) + 2):
                for x in range(int(self.cx - rz) - 1, int(self.cx + rz) + 2):
                    dx, dy = x + 0.5 - self.cx, y + 0.5 - self.cy
                    d = math.hypot(dx, dy)
                    lim = rz - 1.0 if ring else rz
                    if d > lim:
                        continue
                    ang = _angle(dx, dy)
                    if ring:
                        c = GROOVE
                    elif z == self.wall_h and d > rz - 1.6:
                        c = LGREY
                    else:
                        c = _wall_colour(x, y, z, ang)
                    g.put(x, y, z, c)
            # A proud lip over each groove: the art's tiers step out a voxel.
            if self._is_lip(z):
                for y in range(int(self.cy - r) - 2, int(self.cy + r) + 3):
                    for x in range(int(self.cx - r) - 2, int(self.cx + r) + 3):
                        d = math.hypot(x + 0.5 - self.cx, y + 0.5 - self.cy)
                        if r - 0.5 < d <= r + 1.0:
                            g.put(x, y, z, LGREY)
        if hatch_z is not None:
            self._hatch(hatch_z, cap_r)
        for k in range(self.tiers):
            self._window_band(self.base_h + k * self.tier_h + 7, 10, window_arcs)
        self._dome_windows(window_arcs)

    def _is_groove(self, z):
        if z >= self.wall_h or z < self.base_h - 1:
            return False
        return (z - self.base_h) % self.tier_h == self.tier_h - 1 or z == self.base_h - 1

    def _is_lip(self, z):
        if z >= self.wall_h or z < self.base_h:
            return z == self.wall_h - 1
        return (z - self.base_h) % self.tier_h == 0

    def _hatch(self, z0, cap_r):
        """Flat roof inside a raised rim (the art's small ellipse on the dome top)."""
        g = self.g
        for y in range(int(self.cy - cap_r) - 1, int(self.cy + cap_r) + 2):
            for x in range(int(self.cx - cap_r) - 1, int(self.cx + cap_r) + 2):
                d = math.hypot(x + 0.5 - self.cx, y + 0.5 - self.cy)
                if d > cap_r:
                    continue
                if d > cap_r - 2.0:
                    g.put(x, y, z0, LGREY)
                    g.put(x, y, z0 + 1, WHITE)
                else:
                    g.put(x, y, z0, GROOVE if h3(x, y, 0, 5) < 0.3 else LGREY)

    def _window(self, ang_deg, z0, h, w, rz):
        """One recessed pane at angle ang on radius rz, with a hood above and a sill below."""
        g = self.g
        half = w / 2.0
        a = math.radians(ang_deg)
        # Walk the arc in small steps so the pane stays continuous on the curve.
        steps = int(w * 3)
        for i in range(steps + 1):
            s = -half + w * i / steps
            t = a + s / rz
            ux, uy = math.sin(t), -math.cos(t)
            edge = abs(s) > half - 1.0
            for z in range(z0 - 1, z0 + h + 2):
                for depth in range(0, 4):
                    rr = rz - depth
                    x = int(math.floor(self.cx + ux * rr))
                    y = int(math.floor(self.cy + uy * rr))
                    if z == z0 - 1:
                        if depth == 0:
                            g.put(x, y, z, LGREY)
                        continue
                    if z > z0 + h:
                        continue
                    if depth < 2:
                        g.put(x, y, z, 0)
                    elif depth == 2:
                        g.put(x, y, z, _glass(i, z - z0, h, edge))
                    else:
                        g.put(x, y, z, CHAR)
            # Hood: a slab sticking out over the pane, dark below, white on top.
            for out in range(0, 3):
                rr = rz + out
                x = int(math.floor(self.cx + ux * rr))
                y = int(math.floor(self.cy + uy * rr))
                g.put(x, y, z0 + h + 1, DGREY if out == 2 else WHITE)

    def _window_band(self, z0, h, arcs):
        for lo, hi, w, gap in arcs:
            self.arc(lo, hi, w, gap, z0, h, self.r - 0.5)

    def arc(self, lo, hi, w, gap, z0, h, rz):
        """Windows spread evenly between angles lo..hi on both flanks."""
        pitch = math.degrees((w + gap) / rz)
        n = max(1, int((hi - lo) / pitch) + 1)
        span = (n - 1) * pitch
        start = (lo + hi) / 2.0 - span / 2.0
        for i in range(n):
            ang = start + i * pitch
            self._window(ang, z0, h, w, rz)
            self._window(-ang, z0, h, w, rz)

    def _dome_windows(self, arcs):
        # One storey up the dome: the art puts a window arc on each flank there.
        z0 = self.wall_h + 4
        rz = self.radius_at(z0 + 4) - 0.5
        for lo, hi, w, gap in arcs:
            self.arc(lo, hi, w * 0.9, gap, z0, 7, rz)

    def door(self, w, h):
        """Arched wooden double door on the front, recessed in a grey frame."""
        g = self.g
        half = w / 2.0
        arch_c = h - half
        for x in range(int(self.cx - half) - 3, int(self.cx + half) + 4):
            dx = x + 0.5 - self.cx
            for z in range(0, h + 4):
                inside = abs(dx) <= half and (z < arch_c or math.hypot(dx, z + 0.5 - arch_c) <= half)
                frame = abs(dx) <= half + 2.5 and (
                    z < arch_c or math.hypot(dx, z + 0.5 - arch_c) <= half + 2.5)
                if not frame:
                    continue
                front = self.cy - math.sqrt(max(0.0, self.r * self.r - dx * dx))
                yf = int(math.floor(front))
                if inside:
                    for y in range(yf - 1, yf + 3):
                        g.put(x, y, z, 0)
                else:
                    g.put(x, yf - 1, z, DGREY if z < 2 else LGREY)
                    g.put(x, yf, z, LGREY)
        seat = entrances.indexed(g.data, g.sx, g.sy, PALETTE)
        entrances.plank(seat, int(self.cx - half), int(self.cy - self.r) + 3, w, h, arch=half)

    def porch(self, w, depth):
        g = self.g
        y_front = int(math.floor(self.cy - self.r)) - depth
        for y in range(y_front, int(self.cy - self.r) + 3):
            for x in range(int(self.cx - w / 2), int(self.cx + w / 2)):
                edge = y == y_front or x in (int(self.cx - w / 2), int(self.cx + w / 2) - 1)
                for z in range(2):
                    if g.get(x, y, z) == 0 or y < self.cy - self.r + 1:
                        g.put(x, y, z, PORCH_E if edge else PORCH)


def _glass(i, k, h, edge):
    if edge or k == 0:
        return G_EDGE
    if k == h:
        return G_LIGHT
    d = (i // 3 + k) % 9
    if d == 0:
        return G_STREAK
    if d in (1, 8):
        return G_SOFT
    return G_MID


# ---- Plaza towers -----------------------------------------------------------
R = 52              # 6.5 tiles
PORCH_D = 8         # rows 57..58 blocked a door wide: 8 px past the circle
SX = 2 * R + 6
SY = 2 * R + 6 + 2 * PORCH_D  # centred cylinder, room for the porch on the south side
BASE_H, TIER_H, DOME_H = 32, 24, 40
# Two arcs per flank (front quarter and back quarter); the front stays plain
# round the door, as the art draws it.
ARCS = ((30.0, 80.0, 9.0, 4.0), (100.0, 150.0, 9.0, 4.0))


def build_tower(tiers):
    t = Tower(SX, SY, R, BASE_H, TIER_H, tiers, DOME_H)
    t.build(ARCS)
    t.door(22, 34)
    t.porch(30, PORCH_D)
    return t.g


def main():
    build_tower(3).write("capsule_tower_tall.vox")
    build_tower(2).write("capsule_tower_short.vox")


if __name__ == "__main__":
    main()
