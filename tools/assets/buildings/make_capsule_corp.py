#!/usr/bin/env python3
"""Generate Capsule Corporation HQ models in assets/models/buildings/.

Writes the dome halves, logo, entrance portico, and front pillar; glass uses
palette indices 15..19 so windows glow at night.

Run from the repository root:
  python3 tools/assets/buildings/make_capsule_corp.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

import numpy as np

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, rgba_palette, write_vox, write_vox_raw  # noqa: E402

PALETTE = [
    # 1..7: the yellow shell, light to dark
    (255, 242, 86), (255, 230, 60), (252, 210, 50), (236, 188, 42), (214, 162, 36), (184, 134, 28), (148, 104, 22),
    # 8..14: silver and white, light to dark
    (244, 252, 255), (218, 240, 252), (196, 218, 230), (172, 190, 202), (148, 160, 170), (116, 126, 136), (22, 26, 36),
    # 15..19: glass, light to dark
    (198, 238, 255), (148, 205, 255), (90, 172, 255), (36, 188, 255), (32, 98, 255),
    # 20..22: the lettering, its sides, the bars of the doors
    (32, 98, 205), (18, 64, 152), (0, 58, 130),
    # 23..26: window posts, sills, the wall beside the doors, the beam over them
    (230, 165, 62), (255, 255, 148), (232, 187, 64), (255, 170, 92),
]
SHELL, SILVER = range(1, 8), range(8, 14)
GLINT, PALE, SKY, BRIGHT, COBALT = range(15, 20)
BLUE, NAVY, BAR, POST, SILL, WALL, BEAM = range(20, 27)

# The dome in px: half as wide, half as deep and as high as this over a foot of 6.
WIDE, DEEP, HIGH, FOOT = 252.0, 112.0, 142.0, 6.0
ROUND = 2.45  # of its plan: 2 is an ellipse
CAP = 116     # px up the white cap begins


def narrowing(z):
    """How much of its full width the dome has z px up."""
    t = np.clip((np.asarray(z, float) - FOOT) / HIGH, 0, 1)
    return np.where(np.asarray(z) < FOOT, 1.0, (1 - t ** 2.25) ** (1 / 2.25))


def tone(sun, tones, steps):
    """The tone for a light of `sun`, one of `tones` from light to dark."""
    return np.asarray(list(tones), np.uint8)[np.digitize(-sun, [-s for s in steps])]


def yellow(sun):
    return tone(sun, list(SHELL)[:6], (0.65, 0.36, 0.06, -0.22, -0.50))


def silver(sun):
    return tone(sun, SILVER, (0.64, 0.34, 0.04, -0.26, -0.54))


def streaks(u, v):
    """The light in a pane, in slanted bands."""
    band = np.mod(u + v * 0.55, 46.0)
    return np.select([band < 5, band < 9, band < 20, band < 24, band < 27], [BRIGHT, PALE, SKY, BRIGHT, PALE], SKY).astype(np.uint8)


def surface(grid):
    """Only the voxels that touch air."""
    full = np.pad(grid != 0, 1)
    hidden = full[1:-1, 1:-1, 1:-1].copy()
    for axis in range(3):
        for step in (-1, 1):
            hidden &= np.roll(full, step, axis)[1:-1, 1:-1, 1:-1]
    return np.where(hidden, 0, grid)


def write_grid(path, grid):
    """Write a [z, y, x] grid of palette indices."""
    z, y, x = np.nonzero(grid)
    voxels = np.stack([x, y, z, grid[z, y, x]], 1).astype(np.uint8)
    write_vox_raw(path, grid.shape[::-1], voxels.tobytes(), len(voxels), rgba_palette(PALETTE))
    print(f"wrote {path}: {grid.shape[2]}x{grid.shape[1]}x{grid.shape[0]}, {len(voxels)} voxels")


def build_dome():
    sx, sy, sz = 510, 248, 204
    grid = np.zeros((sz, sy, sx), np.uint8)
    dx, dy = np.meshgrid(np.arange(sx) + 0.5 - sx / 2, np.arange(sy) + 0.5 - sy / 2)
    plan = ((np.abs(dx) / WIDE) ** ROUND + (np.abs(dy) / DEEP) ** ROUND) ** (1 / ROUND)
    aside = np.abs(dx)
    for z in range(int(FOOT + HIGH)):
        s = float(narrowing(z))
        if s < 0.02:
            continue
        inside = (s - plan) * DEEP  # px behind the surface
        steep = max(0.0, (z - 24) / 124)
        length = np.sqrt((dx / WIDE) ** 2 + (dy / DEEP) ** 2 + (steep * s) ** 2) + 1e-6
        sun = (-dx / WIDE * 0.42 - dy / DEEP * 0.48 + steep * s * 0.76) / length
        layer, colour = grid[z], yellow(sun)
        out = 0.0
        if z < FOOT:
            out, colour = 1.6 if z < 4 else 0.6, silver(sun - (0.3 if z < 2 else 0))
        elif CAP - 4 <= z < CAP - 1:
            colour = np.maximum(colour, 4)
        elif CAP - 1 <= z < CAP + 2:
            out, colour = 2.0, silver(sun)
        elif z >= CAP:
            colour = silver(sun + 0.14)
        # The windows: level, one long pane each. Behind the house they come nearer to each other.
        first = np.where(dy < 0, 88, 34)
        here = (aside >= first) & (aside < 199)
        if 25 <= z < 27:
            layer[(inside >= -1.4) & here] = SILL
        if 27 <= z < 51:
            glass = here & (inside >= 2)
            layer[glass] = streaks(aside, np.full_like(aside, z))[glass]
            post = (aside >= 199) & (aside < 202)
            layer[(inside >= -0.6) & post] = POST
            shell = (inside >= 0) & ~here & ~post
        else:
            shell = (inside >= -out) & (layer == 0)
        # The doors of the entrance stand in an opening.
        shell &= ~((dy < 0) & (aside <= 34) & (z <= 37) & (inside < 12))
        layer[shell] = colour[shell]
    for tx, ty in ((92.0, -28.0), (-100.0, 24.0)):
        add_tower(grid, dx - tx, dy - ty, plan)
    return surface(grid)


def add_tower(grid, dx, dy, plan):
    """A round tower that stands on the shoulder of the dome, with four windows and a white cap."""
    radius, top, cap = 30.0, 168, 19.0
    off, around = np.hypot(dx, dy), np.arctan2(dy, dx)
    side = (-dx * 0.45 - dy * 0.50) / np.maximum(off, 0.5)
    bay = np.abs(np.mod(around / (2 * math.pi) * 4 + 0.5, 1.0) - 0.5) * 2 * math.pi / 4 * radius  # px from the middle of a pier
    for z in range(96, int(top + cap)):
        up = max(0.0, (z - top) / cap)
        r = radius * math.sqrt(1 - up * up)
        out = 1.5 if top - 3 <= z < top else 0.0
        here = (off < r + out) & (plan > float(narrowing(z)) - 0.05)
        layer = grid[z]
        colour = silver(side + 0.16 + up * 0.7) if z >= top - 3 else yellow(side + 0.12)
        window = here & (bay >= 5) if 136 <= z < 152 else np.zeros_like(here)
        layer[here & ~window] = colour[here & ~window]
        glass = window & (off < r - 2)
        layer[glass] = streaks(around[glass] * radius, z)
        if 134 <= z < 136:
            sill = (off < r + 1.2) & (bay >= 5) & (plan > float(narrowing(z)))
            layer[sill] = SILL


def rasterize_glyph(ch, w, h, stroke):
    """Return a w x h boolean mask for uppercase letter ch with thick uniform strokes."""
    grid = [[False] * w for _ in range(h)]
    t = stroke
    cx = (w - 1) * 0.5
    cy = (h - 1) * 0.5

    def fill_rect(x0, y0, x1, y1):
        for y in range(max(0, int(round(y0))), min(h, int(round(y1)))):
            for x in range(max(0, int(round(x0))), min(w, int(round(x1)))):
                grid[y][x] = True

    def fill_ring_arc(rx, ry, inner_rx, inner_ry, x_cut_min=-999.0, y_cut_lo=999.0, y_cut_hi=-999.0):
        for y in range(h):
            for x in range(w):
                dx = x - cx
                dy = y - cy
                ro = math.hypot(dx / rx, dy / ry)
                ri = math.hypot(dx / inner_rx, dy / inner_ry)
                if ro <= 1.0 and ri >= 1.0:
                    if dx > x_cut_min and y_cut_lo <= y <= y_cut_hi:
                        continue
                    grid[y][x] = True

    def fill_seg(x0, y0, x1, y1, half_t):
        dx = x1 - x0
        dy = y1 - y0
        seg_len2 = dx * dx + dy * dy + 1e-6
        for y in range(h):
            for x in range(w):
                u = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / seg_len2))
                px = x0 + u * dx
                py = y0 + u * dy
                if math.hypot(x - px, y - py) <= half_t:
                    grid[y][x] = True

    if ch == "C":
        fill_ring_arc(w * 0.5, h * 0.5, w * 0.5 - t, h * 0.5 - t,
                      x_cut_min=0.5, y_cut_lo=h * 0.28, y_cut_hi=h * 0.72)
    elif ch == "O":
        fill_ring_arc(w * 0.5, h * 0.5, w * 0.5 - t, h * 0.5 - t)
    elif ch == "A":
        fill_seg(cx, t * 0.45, t * 0.45, h - 1, t * 0.55)
        fill_seg(cx, t * 0.45, w - 1 - t * 0.45, h - 1, t * 0.55)
        fill_rect(w * 0.22, h * 0.60, w * 0.78, h * 0.60 + t)
    elif ch == "P":
        fill_rect(0, 0, t, h)
        bowl_h = int(round(h * 0.58))
        fill_rect(0, 0, w - t * 0.8, t)
        fill_rect(0, bowl_h - t, w - t * 0.8, bowl_h)
        bcx = w - bowl_h * 0.5
        bcy = (bowl_h - 1) * 0.5
        br = bowl_h * 0.5
        for y in range(bowl_h):
            for x in range(int(bcx), w):
                d = math.hypot(x - bcx, y - bcy)
                if br - t <= d <= br + 0.15:
                    grid[y][x] = True
    elif ch == "R":
        fill_rect(0, 0, t, h)
        bowl_h = int(round(h * 0.56))
        fill_rect(0, 0, w - t * 0.8, t)
        fill_rect(0, bowl_h - t, w - t * 0.8, bowl_h)
        bcx = w - bowl_h * 0.5
        bcy = (bowl_h - 1) * 0.5
        br = bowl_h * 0.5
        for y in range(bowl_h):
            for x in range(int(bcx), w):
                d = math.hypot(x - bcx, y - bcy)
                if br - t <= d <= br + 0.15:
                    grid[y][x] = True
        fill_seg(w * 0.48, bowl_h - t * 0.5, w - t * 0.5, h - t * 0.35, t * 0.56)
    elif ch == "S":
        # Smooth double-loop rounded geometric S
        r_hi = (h + t) * 0.25
        cy_top = r_hi - 0.5
        cy_bot = h - r_hi - 0.5
        rx = w * 0.5
        for y in range(h):
            for x in range(w):
                dx = x - cx
                # Upper loop (open bottom-right)
                if y <= cy + t * 0.5:
                    dy = y - cy_top
                    ro = math.hypot(dx / rx, dy / r_hi)
                    ri = math.hypot(dx / (rx - t), dy / (r_hi - t))
                    if ro <= 1.0 and ri >= 1.0 and not (dx > 1.0 and dy > 0.2):
                        grid[y][x] = True
                # Lower loop (open top-left)
                if y >= cy - t * 0.5:
                    dy = y - cy_bot
                    ro = math.hypot(dx / rx, dy / r_hi)
                    ri = math.hypot(dx / (rx - t), dy / (r_hi - t))
                    if ro <= 1.0 and ri >= 1.0 and not (dx < -1.0 and dy < -0.2):
                        grid[y][x] = True
    elif ch == "U":
        fill_rect(0, 0, t, h - w * 0.42)
        fill_rect(w - t, 0, w, h - w * 0.42)
        ucy = h - w * 0.5
        for y in range(int(ucy), h):
            for x in range(w):
                d = math.hypot(x - cx, y - ucy)
                if w * 0.5 - t <= d <= w * 0.5 + 0.15:
                    grid[y][x] = True
    elif ch == "L":
        fill_rect(0, 0, t, h)
        fill_rect(0, h - t, w, h)
    elif ch == "E":
        fill_rect(0, 0, t, h)
        fill_rect(0, 0, w, t)
        fill_rect(0, cy - t * 0.5, w - t * 0.35, cy + t * 0.5)
        fill_rect(0, h - t, w, h)
    elif ch == "N":
        fill_rect(0, 0, t, h)
        fill_rect(w - t, 0, w, h)
        fill_seg(t * 0.5, t * 0.3, w - 1 - t * 0.5, h - 1 - t * 0.3, t * 0.5)
    elif ch == "T":
        fill_rect(0, 0, w, t)
        fill_rect((w - t) * 0.5, 0, (w + t) * 0.5, h)
    elif ch == "I":
        fill_rect((w - t) * 0.5, 0, (w + t) * 0.5, h)
    elif ch == ".":
        fill_rect(0, h - w, w, h)

    return grid


FINE = 4  # samples a voxel each way, for the outline of a letter


class Word:
    """A line of letters. `wide`: of one letter, `gap` between two, all in voxels."""

    def __init__(self, text, wide, high, stroke, gap):
        self.high, self.letters, at = high, [], 0.0
        for ch in text:
            w = stroke if ch in ".I" else wide
            mask = np.array(rasterize_glyph(ch, round(w * FINE), round(high * FINE), stroke * FINE))
            self.letters.append((at, w, mask))
            at += w + gap
        self.length = at - gap

    def inked(self, along, up):
        """Whether a letter covers a place, from the middle of the word."""
        along, row = along + self.length / 2, int((self.high / 2 - up) * FINE)
        if not 0 <= row < round(self.high * FINE):
            return False
        for at, w, mask in self.letters:
            if at <= along < at + w:
                return bool(mask[row, min(int((along - at) * FINE), mask.shape[1] - 1)])
        return False

    def covers(self, x, z, radius=None):
        """Whether it covers most of the voxel whose middle is (x, z), on an arc of `radius` or a line."""
        hits = 0
        for sx in (-0.25, 0.25):
            for sz in (-0.25, 0.25):
                u, v = x + sx, z + sz
                if radius:
                    u, v = math.atan2(u, v + radius) * radius, math.hypot(u, v + radius) - radius
                hits += self.inked(u, v)
        return hits >= 2


def build_logo():
    """'CAPSULE CORP.' as it follows the front of the dome, two px proud of it."""
    sx, sy, sz = 240, 48, 40
    grid = np.zeros((sz, sy, sx), np.uint8)
    foot, middle = 66.0, 212.0  # px: up the dome; the model's own middle from the north, the dome's is 116
    for word, at in ((Word("CAPSULE", 15, 23, 4, 4), -45.0), (Word("CORP.", 12, 16, 3.2, 3), 73.0)):
        for vx in range(sx):
            for up in range(int(word.high)):
                x = vx + 0.5 - sx / 2
                if not word.covers(x - at, up + 0.5 - word.high / 2):
                    continue
                s = float(narrowing(foot + up))
                front = 116 + DEEP * s * max(0.0, 1 - (abs(x) / (WIDE * s)) ** ROUND) ** (1 / ROUND)
                for out in range(-3, 2):
                    vy = math.floor(middle - (front + out) + sy / 2)
                    if 0 <= vy < sy:
                        grid[int(foot - 62) + up, vy, vx] = BLUE if out == 1 else NAVY
    return grid


def build_portico():
    sx, sy, sz = 240, 108, 134
    z, y, x = np.indices((sz, sy, sx)).astype(np.float32)
    x, y, z = (x + 0.5) / 2 - 60, (y + 0.5) / 2, (z + 0.5) / 2  # px: from the middle, from the front, up
    grid = np.zeros((sz, sy, sx), np.uint8)
    eaves, rise, half = 37.0, 28.0, 56.0
    arch = np.hypot(x / half, np.maximum(z - eaves, 0) / rise)
    vault = (z >= eaves) & (arch < 1)

    def fill(where, colour):
        grid[where] = colour if np.isscalar(colour) else colour[where]

    # The wall behind, and the doors set into it: three panes of cobalt, a bar across, a light on either side.
    doorway = (np.abs(x) < 32) & (z < 35.5)
    fill((y >= 34) & (z < eaves) & (np.abs(x) < 54) & ~doorway, WALL)
    fill((y >= 34) & (z < 3) & (np.abs(x) < 54) & ~doorway, 12)
    fill(doorway & (y >= 34) & (y < 40) & (z < 0.6), 11)
    fill(doorway & (y >= 40) & (y < 42), COBALT)
    lights = doorway & (y >= 39.5) & (y < 42) & (np.abs(x) >= 24)
    fill(lights, streaks(x * 2.2, z * 2.2))
    pane = np.mod(x + 24, 16)
    leaf = doorway & (y >= 39.5) & (y < 42) & (np.abs(x) < 24)
    fill(leaf & ((pane < 1) | (z < 1) | ((z >= 23) & (z < 24))), PALE)
    fill(leaf & ((pane >= 15) | ((z >= 22) & (z < 23))), BAR)
    # The ceiling, with three lamps that shine at night.
    fill((z >= eaves - 1.5) & (z < eaves) & (y >= 3) & (y < 48) & (np.abs(x) < half), 10)
    for lamp in (-20, 0, 20):
        fill((z >= eaves - 1.5) & (z < eaves) & (np.hypot(x - lamp, y - 18) < 4), GLINT)
    # The barrel roof: silver, brightest left of its top. Seams run across it.
    nx, nz = x / half, np.maximum(z - eaves, 0) / rise * 1.4
    sun = (-nx * 0.75 + nz * 0.62) / (np.hypot(nx, nz) + 1e-6)
    fill(vault & (arch >= 0.9) & (y >= 3) & (y < 48), silver(sun + 0.12))
    fill(vault & (arch >= 0.985) & (y >= 3) & (np.mod(y, 11) < 0.5), silver(sun - 0.25))
    # The gable before it, in a pale rim over an orange beam.
    fill(vault & (y >= 3) & (y < 5), yellow(0.42 - nx * 0.25))
    fill(vault & (arch >= 0.955) & (y >= 1.5) & (y < 5), SILL)
    fill((z >= eaves - 1) & (z < eaves) & (y >= 1.5) & (y < 5) & (np.abs(x) < half), BEAM)
    for word, up, radius in ((Word("CAPSULE", 20, 23, 5.2, 4), 16.5, 132.0), (Word("CORP.", 9.5, 13, 2.4, 2.6), 4.9, None)):
        for vx in range(sx):
            for vz in range(int(eaves * 2), sz):
                if word.covers(vx + 0.5 - sx / 2, vz + 0.5 - (eaves + up) * 2, radius):
                    grid[vz, 5, vx] = BLUE
                    grid[vz, 6, vx] = NAVY
    # What the columns carry it with.
    for px in (-50.0, 46.0):
        off = np.hypot(x - px, y - 4.5)
        for low, high, r in ((33, 34.5, 6.0), (34.5, 35.5, 6.6), (35.5, 36.5, 7.2)):
            fill((off < r) & (z >= low) & (z < high), silver((px - x) / 7 * 0.65 + (4.5 - y) / 7 * 0.55 + 0.15))
    return surface(grid)


def build_pillar():
    """A column of white stone, two voxels to a pixel: a base in two steps, a fluted shaft, a ring under
    its top. 14 x 14 x 36 px. The city hall sets a second shaft on it (make_mayor_furniture.py)."""
    w, h = 28, 72
    lit, shade, dim, joint = (244, 252, 255), (205, 222, 230), (164, 176, 184), (123, 132, 140)
    g = RgbGrid(w, w, h)
    mid = (w - 1) / 2
    for z in range(h):
        if z < 5 or z >= h - 3:
            r = 13.4 if z < 3 or z >= h - 2 else 12.4
        elif z < 8 or z >= h - 6:
            r = 12.0
        else:
            r = 11.4
        fluted = 8 <= z < h - 6
        for y in range(w):
            for x in range(w):
                off, a = math.hypot(x - mid, y - mid), math.atan2(y - mid, x - mid)
                if off > r - (.9 if fluted and math.cos(a * 16) > .35 else 0):
                    continue
                side = x - mid + (y - mid) * .5
                g.set(x, y, z, joint if z in (3, h - 3) else lit if side < 2 else shade if side < 9 else dim)
    return g.done()


def main():
    folder = "assets/models/buildings/"
    dome = build_dome()
    write_grid(folder + "capsule_corp_dome_west.vox", dome[:, :, :255])
    write_grid(folder + "capsule_corp_dome_east.vox", dome[:, :, 255:])
    write_grid(folder + "capsule_corp_logo.vox", build_logo())
    write_grid(folder + "capsule_corp_portico.vox", build_portico())
    sx, sy, sz, data, palette = build_pillar()
    write_vox(folder + "capsule_pillar.vox", sx, sy, sz, data, palette)


if __name__ == "__main__":
    main()
