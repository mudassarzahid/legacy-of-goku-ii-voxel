#!/usr/bin/env python3
"""Generate pine, oak, and stump tree models in assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_trees.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402


# Normalized sun vector in .vox coordinates (-x west, +y north, +z up)
_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen


# ---- Curated GBA-authentic palettes (indices 1..255; 0 is empty) -----------
# Sampled directly from Mount Paozu's pine & oak tiles with lush deep forest shadows.

PINE_PALETTE = [
    # 1..10: Pine needles (deep evergreen shadow -> crisp sunlit lime-green tip)
    (26, 48, 34),    # 1: deep cool forest under-bough shadow
    (20, 66, 22),    # 2: dark evergreen shadow
    (12, 92, 18),    # 3: shaded interior pine
    (4, 120, 12),    # 4: deep emerald pine
    (0, 148, 10),    # 5: rich pine mid-dark (dominant shaded body)
    (0, 178, 12),    # 6: vibrant pine emerald (dominant mid body)
    (4, 208, 16),    # 7: bright emerald frond
    (32, 236, 32),   # 8: sunlit green needle
    (108, 248, 56),  # 9: bright lime-green needle tip
    (170, 255, 92),  # 10: peak sunlit needle highlight

    # 11..17: Pine bark (dark east shadow -> warm sunlit amber)
    (40, 34, 34),    # 11: deep shaded bark / root crevice
    (66, 50, 42),    # 12: dark east bark
    (96, 62, 40),    # 13: bark furrow dark
    (138, 80, 40),   # 14: mid redwood bark
    (178, 102, 44),  # 15: warm sunlit bark
    (208, 134, 60),  # 16: bright bark ridge
    (232, 168, 80),  # 17: sunlit west bark highlight

    # 18..20: Base moss / grass tufts at roots
    (66, 106, 10),   # 18: dark root moss
    (112, 146, 16),  # 19: mid grass tuft
    (144, 182, 42),  # 20: sunlit grass tuft
]

OAK_PALETTE = [
    # 1..10: Oak foliage (deep lush forest under-canopy -> crisp sunlit leaf sparkle)
    (22, 50, 24),    # 1: deep forest under-canopy shadow (lush dark green, never flat grey)
    (16, 74, 14),    # 2: deep leafy crevice
    (8, 102, 10),    # 3: shaded leaf pocket
    (0, 132, 8),     # 4: rich dark emerald
    (0, 162, 10),    # 5: lush mid-dark oak green
    (0, 192, 12),    # 6: vibrant oak green
    (8, 222, 18),    # 7: bright emerald leaf
    (44, 246, 38),   # 8: sunlit leaf cluster
    (128, 254, 74),  # 9: bright lime-green crest
    (218, 255, 154), # 10: crisp GBA sunlit sparkle

    # 11..18: Oak bark & gnarled roots (deep shadow -> warm cream-tan highlight)
    (36, 32, 32),    # 11: deep east bark shadow
    (62, 50, 44),    # 12: shaded east bark
    (96, 58, 34),    # 13: dark bark groove
    (138, 82, 42),   # 14: mid oak bark
    (180, 108, 48),  # 15: warm amber bark
    (210, 146, 94),  # 16: sunlit root ridge
    (230, 176, 136), # 17: warm cream-tan highlight
    (252, 208, 156), # 18: peak sunlit bark ridge

    # 19..21: Moss / grass tufts tucked between gnarled roots
    (66, 106, 10),   # 19: dark moss
    (118, 148, 12),  # 20: mid grass
    (142, 182, 42),  # 21: bright grass tuft

    (16, 12, 12),    # 22: unused (kept so the palette bytes stay the same)
]

OAK_AUTUMN_PALETTE = [
    # 1..10: Autumn oak foliage (sampled from autumn Mount Paozu oak tiles:
    # deep russet shadow -> crimson/burnt orange -> warm golden sunlit sparkle)
    (56, 36, 30),    # 1: deep warm under-canopy shadow
    (84, 42, 24),    # 2: deep russet crevice
    (118, 48, 14),   # 3: shaded mahogany leaf pocket
    (158, 36, 8),    # 4: deep crimson-rust foliage
    (198, 44, 6),    # 5: rich autumn crimson-orange
    (214, 92, 6),    # 6: vibrant burnt orange (dominant body)
    (238, 128, 16),  # 7: bright tangerine leaf
    (246, 174, 34),  # 8: warm golden-amber cluster
    (255, 224, 64),  # 9: bright sunlit autumn gold crest
    (248, 252, 164), # 10: crisp GBA sunlit sparkle

    # 11..18: Oak bark & gnarled roots (same warm furrowed bark as summer oak)
    (36, 32, 32),    # 11: deep east bark shadow
    (62, 50, 44),    # 12: shaded east bark
    (96, 58, 34),    # 13: dark bark groove
    (138, 82, 42),   # 14: mid oak bark
    (180, 108, 48),  # 15: warm amber bark
    (210, 146, 94),  # 16: sunlit root ridge
    (230, 176, 136), # 17: warm cream-tan highlight
    (252, 208, 156), # 18: peak sunlit bark ridge

    # 19..21: Autumn grass tufts tucked between gnarled roots
    (114, 96, 20),   # 19: dark autumn grass moss
    (164, 144, 24),  # 20: mid autumn golden grass
    (204, 184, 48),  # 21: bright sunlit autumn grass tuft

    (16, 12, 12),    # 22: unused (kept aligned with OAK_PALETTE)
]


def smooth_noise3(x, y, z, scale, seed):
    """Trilinear smoothstep value noise in [-1, 1]."""
    fx, fy, fz = x / scale, y / scale, z / scale
    ix, iy, iz = math.floor(fx), math.floor(fy), math.floor(fz)
    tx, ty, tz = fx - ix, fy - iy, fz - iz
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    tz = tz * tz * (3.0 - 2.0 * tz)

    def v(dx, dy, dz):
        return h3(ix + dx, iy + dy, iz + dz, seed) * 2.0 - 1.0

    c00 = v(0, 0, 0) * (1 - tx) + v(1, 0, 0) * tx
    c10 = v(0, 1, 0) * (1 - tx) + v(1, 1, 0) * tx
    c01 = v(0, 0, 1) * (1 - tx) + v(1, 0, 1) * tx
    c11 = v(0, 1, 1) * (1 - tx) + v(1, 1, 1) * tx
    c0 = c00 * (1 - ty) + c10 * ty
    c1 = c01 * (1 - ty) + c11 * ty
    return c0 * (1 - tz) + c1 * tz


def hollow_interior(sx, sy, sz, grid):
    """Keep a 2-voxel airtight shell (preserves distance-2 corner AO and ray shadows)."""
    n = sx * sy * sz
    sxy = sx * sy
    # Pass 1: mark every voxel with an empty 6-neighbor (distance 1 from air)
    shell1 = bytearray(n)
    for z in range(sz):
        z_off = z * sxy
        z_edge = (z == 0 or z == sz - 1)
        for y in range(sy):
            y_off = z_off + y * sx
            y_edge = (y == 0 or y == sy - 1)
            for x in range(sx):
                i = y_off + x
                if not grid[i]:
                    continue
                if (z_edge or y_edge or x == 0 or x == sx - 1 or
                        not grid[i - 1] or not grid[i + 1] or
                        not grid[i - sx] or not grid[i + sx] or
                        not grid[i - sxy] or not grid[i + sxy]):
                    shell1[i] = 1
    # Pass 2: dilate shell1 by 1 in 26-neighborhood -> airtight 2-voxel shell
    out = bytearray(n)
    for z in range(sz):
        z_off = z * sxy
        for y in range(sy):
            y_off = z_off + y * sx
            for x in range(sx):
                i = y_off + x
                if not grid[i]:
                    continue
                if shell1[i]:
                    out[i] = grid[i]
                    continue
                keep = False
                for dz in (-1, 0, 1):
                    zz = z + dz
                    if zz < 0 or zz >= sz:
                        continue
                    zo = zz * sxy
                    for dy in (-1, 0, 1):
                        yy = y + dy
                        if yy < 0 or yy >= sy:
                            continue
                        yo = zo + yy * sx
                        for dx in (-1, 0, 1):
                            xx = x + dx
                            if 0 <= xx < sx and shell1[yo + xx]:
                                keep = True
                                break
                        if keep:
                            break
                    if keep:
                        break
                if keep:
                    out[i] = grid[i]
    return out


class VoxelGrid:
    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.data = bytearray(sx * sy * sz)

    def set(self, x, y, z, col):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            self.data[(z * self.sy + y) * self.sx + x] = col

    def get(self, x, y, z):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            return self.data[(z * self.sy + y) * self.sx + x]
        return 0

    def fill_ellipsoid(self, cx, cy, cz, rx, ry, rz, col_fn, overwrite=True):
        x0 = max(0, int(math.floor(cx - rx - 1)))
        x1 = min(self.sx - 1, int(math.ceil(cx + rx + 1)))
        y0 = max(0, int(math.floor(cy - ry - 1)))
        y1 = min(self.sy - 1, int(math.ceil(cy + ry + 1)))
        z0 = max(0, int(math.floor(cz - rz - 1)))
        z1 = min(self.sz - 1, int(math.ceil(cz + rz + 1)))
        inv_x = 1.0 / max(0.5, rx)
        inv_y = 1.0 / max(0.5, ry)
        inv_z = 1.0 / max(0.5, rz)
        for z in range(z0, z1 + 1):
            dz = (z + 0.5 - cz) * inv_z
            dz2 = dz * dz
            if dz2 > 1.0:
                continue
            for y in range(y0, y1 + 1):
                dy = (y + 0.5 - cy) * inv_y
                dyz2 = dy * dy + dz2
                if dyz2 > 1.0:
                    continue
                for x in range(x0, x1 + 1):
                    dx = (x + 0.5 - cx) * inv_x
                    if dx * dx + dyz2 <= 1.0:
                        if not overwrite and self.get(x, y, z):
                            continue
                        c = col_fn(x, y, z, dx, dy, dz)
                        if c:
                            self.set(x, y, z, c)


# ============================================================================
# 1. PINE TREE (slender tiered evergreen conifer with lush drooping boughs)
# ============================================================================

def pine_bark_color(x, y, z, nx, ny, seed):
    """Warm furrowed pine bark lit from upper-left."""
    ndotl = nx * SUN_X + ny * SUN_Y
    ang = math.atan2(ny, nx)
    furrow = math.sin(ang * 7.0 + smooth_noise3(x, y, z * 0.35, 3.0, seed + 11) * 1.4)
    h_shade = 0.0
    if z < 5:
        h_shade -= 0.14 * (1.0 - z / 5.0)
    if z > 22:
        h_shade -= 0.24 * clamp((z - 22.0) / 14.0, 0.0, 1.0)
    lit = 0.52 + 0.44 * ndotl + 0.14 * furrow + h_shade
    lit += 0.06 * smooth_noise3(x, y, z * 0.5, 2.2, seed + 23)
    idx = int(round(clamp(lit, 0.0, 1.0) * 6.0))  # 0..6 -> palette 11..17
    return 11 + idx


def pine_needle_color(x, y, z, nx, ny, nz, frac_out, tier_t, seed):
    """Rich GBA evergreen needle shading: deep forest emerald body, dark under-boughs, crisp NW highlights."""
    ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
    # Deeper base lighting (0.34 vs 0.46) so the pine reads rich forest emerald instead of pastel lime
    lit = 0.33 + 0.40 * ndotl
    lit += 0.19 * (frac_out ** 1.2)  # outer needle tips catch the light
    lit += 0.08 * tier_t             # upper crown catches slightly more sun
    lit += 0.07 * smooth_noise3(x, y, z, 2.8, seed + 71)
    # Crisp dark evergreen shadow under every bough and inside inner whorls
    if nz < -0.05:
        lit -= 0.34 * (-nz + 0.05)
    # Iconic GBA pine east-side shadow contrast (dark right half vs bright left half)
    if nx > 0.05:
        lit -= 0.22 * (nx - 0.05)
    # Keep brightest lime-yellow highlights strictly for sunlit NW upper tips
    if lit > 0.84 and (nx > 0.0 or nz < 0.2):
        lit = 0.82
    idx = int(round(clamp(lit, 0.0, 1.0) * 9.0))  # 0..9 -> palette 1..10
    return 1 + idx


def build_pine(seed=101, variant=0):
    sx, sy, sz = 72, 72, 136
    cx, cy = sx * 0.5, sy * 0.5
    g = VoxelGrid(sx, sy, sz)

    # ---- Trunk: slender tapering stem with slight organic curve ----
    trunk_top = 123
    wobble_ph = seed * 0.73

    def trunk_center(z):
        t = z / float(trunk_top)
        wx = math.sin(t * 2.6 + wobble_ph) * 0.85 * t * (1.0 - t * 0.5)
        wy = math.cos(t * 2.2 + wobble_ph * 1.3) * 0.75 * t * (1.0 - t * 0.5)
        return cx + wx, cy + wy

    for z in range(0, trunk_top + 1):
        tcx, tcy = trunk_center(z)
        t = z / float(trunk_top)
        r = 3.8 * (1.0 - 0.72 * t)
        if z < 9:
            r += 1.25 * ((9.0 - z) / 9.0) ** 1.7
        ir = int(math.ceil(r + 1.5))
        for y in range(int(tcy - ir), int(tcy + ir) + 1):
            for x in range(int(tcx - ir), int(tcx + ir) + 1):
                dx, dy = x + 0.5 - tcx, y + 0.5 - tcy
                dist = math.hypot(dx, dy)
                if dist <= r:
                    nx, ny = (dx / dist, dy / dist) if dist > 0.01 else (0.0, -1.0)
                    g.set(x, y, z, pine_bark_color(x, y, z, nx, ny, seed))

    # ---- Spreading pine roots (tight on south so cliff-edge pines never overhang thin air) ----
    n_roots = 5
    base_ang = 0.25 if variant == 0 else 0.78
    for ri in range(n_roots):
        ang = base_ang + (2.0 * math.pi * ri) / n_roots + (h3(ri, 1, 0, seed) - 0.5) * 0.30
        ca, sa = math.cos(ang), math.sin(ang)
        max_len = 5.2 if sa < -0.35 else (7.8 + h3(ri, 2, 0, seed) * 2.0)
        steps = 16
        for s in range(steps + 1):
            f = s / float(steps)
            r_dist = 2.0 + f * max_len
            rx = cx + ca * r_dist
            ry = cy + sa * r_dist
            rz = (1.0 - f) ** 1.45 * 7.8
            rad_xy = 2.0 * (1.0 - 0.58 * f)
            rad_z = 2.2 * (1.0 - 0.62 * f)

            def root_col(x, y, z, dx, dy, dz, ca=ca, sa=sa):
                nx = dx * 0.6 + ca * 0.4
                ny = dy * 0.6 + sa * 0.4
                l = math.hypot(nx, ny) or 1.0
                return pine_bark_color(x, y, z, nx / l, ny / l, seed + 5)

            g.fill_ellipsoid(rx, ry, rz, rad_xy, rad_xy, rad_z, root_col)
        if sa > -0.25:
            gx = int(round(cx + ca * (max_len * 0.72) + (-sa) * 1.8))
            gy = int(round(cy + sa * (max_len * 0.72) + ca * 1.8))
            if not g.get(gx, gy, 0):
                g.set(gx, gy, 0, 18 if ca > 0 else 19)

    # ---- Dense dark-emerald inner foliage core so low-angle orbits read lush, not twiggy ----
    for z in range(36, 124):
        tcx, tcy = trunk_center(z)
        t = (z - 36.0) / 88.0
        # Fuller inner spine (radius ~10.5 at lower-mid tapering smoothly to spire)
        core_r = (10.8 * (1.0 - 0.84 * t)) * (0.72 + 0.28 * clamp((z - 36.0) / 14.0, 0.0, 1.0))
        if core_r < 1.0:
            continue
        ir = int(math.ceil(core_r + 1.5))
        for y in range(int(tcy - ir), int(tcy + ir) + 1):
            for x in range(int(tcx - ir), int(tcx + ir) + 1):
                dx, dy = x + 0.5 - tcx, y + 0.5 - tcy
                d = math.hypot(dx, dy)
                lim = core_r * (1.0 + 0.14 * smooth_noise3(x, y, z, 3.0, seed + 19))
                if d <= lim and not g.get(x, y, z):
                    nx, ny = (dx / d, dy / d) if d > 0.01 else (0.0, -1.0)
                    # Inner core is deeply shaded by the overhanging outer boughs
                    g.set(x, y, z, pine_needle_color(x, y, z, nx, ny, -0.20, 0.12, t, seed))

    # ---- 11 overlapping whorled tiers of lush drooping feathery evergreen boughs ----
    # Tighter 8-px spacing and fuller arched fronds eliminate sparse gaps at low pitch
    # while keeping crisp layered spruce tiers and pointed jagged needle tips.
    whorls = [
        # (z_attach, length, droop, n_boughs, thickness, tip_curl)
        (35,  19.5,  9.5, 7, 2.7, 0.8),   # lowest hanging bough skirt framing trunk
        (43,  24.5, 11.2, 8, 2.9, 1.1),   # wide sweeping lower boughs
        (52,  26.5, 11.8, 8, 3.0, 1.3),   # broadest iconic lower-mid boughs
        (61,  25.0, 11.0, 8, 2.9, 1.3),   # main mid boughs
        (70,  22.0,  9.6, 8, 2.7, 1.2),   # mid boughs
        (79,  19.0,  8.2, 7, 2.6, 1.1),   # upper-mid boughs
        (88,  15.6,  6.8, 7, 2.4, 1.0),   # upper boughs
        (96,  12.4,  5.2, 6, 2.2, 0.9),   # upper crown boughs
        (104,  9.4,  3.8, 6, 2.0, 0.7),   # high crown boughs
        (111,  6.8,  2.4, 5, 1.8, 0.5),   # sub-spire boughs
        (118,  4.4,  1.2, 5, 1.4, 0.3),   # top sprigs
    ]

    def paint_bough(bx0, by0, bz0, ang, length, droop, thick, curl, tier_t, b_seed):
        ca, sa = math.cos(ang), math.sin(ang)
        steps = max(9, int(length * 1.45))
        for s in range(steps + 1):
            f = s / float(steps)
            r = f * length
            dz = -droop * (f ** 1.30) + curl * (f ** 3.2)
            px = bx0 + ca * r
            py = by0 + sa * r
            pz = bz0 + dz
            taper = (1.0 - f) ** 0.68
            rx = max(0.80, thick * taper * 1.22)
            rz = max(0.75, thick * taper * 1.05)

            def col_fn(x, y, z, dx, dy, dz_l, f=f, ca=ca, sa=sa, tier_t=tier_t):
                nx = dx * 0.50 + ca * 0.50
                ny = dy * 0.50 + sa * 0.50
                nz = dz_l * 0.80 + (0.20 if dz_l >= 0 else -0.40)
                l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                return pine_needle_color(x, y, z, nx / l, ny / l, nz / l, f, tier_t, seed)

            g.fill_ellipsoid(px, py, pz, rx, rx, rz, col_fn)

            # Dense paired drooping needle sub-sprigs along the bough for lush feathered fronds
            if length >= 8.0 and 0.18 <= f <= 0.82 and s % 3 == 1:
                sub_len = length * 0.40 * (1.08 - 0.65 * f)
                for side in (-1.0, 1.0):
                    sub_ang = ang + side * (0.58 + 0.14 * (h3(s, int(side + 2), b_seed, seed) - 0.5))
                    sca, ssa = math.cos(sub_ang), math.sin(sub_ang)
                    sub_steps = max(4, int(sub_len * 1.3))
                    for ss in range(1, sub_steps + 1):
                        sf = ss / float(sub_steps)
                        sr = sf * sub_len
                        spx = px + sca * sr
                        spy = py + ssa * sr
                        spz = pz - sub_len * 0.28 * (sf ** 1.3)
                        st = max(0.70, thick * 0.66 * (1.0 - 0.68 * sf))

                        def scol(x, y, z, dx, dy, dz_l,
                                 f_tot=clamp(f * 0.55 + sf * 0.55, 0.0, 1.0),
                                 sca=sca, ssa=ssa, tier_t=tier_t):
                            nx = dx * 0.45 + sca * 0.55
                            ny = dy * 0.45 + ssa * 0.55
                            nz = dz_l * 0.80 + (0.16 if dz_l >= 0 else -0.35)
                            l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                            return pine_needle_color(x, y, z, nx / l, ny / l, nz / l, f_tot, tier_t, seed)

                        g.fill_ellipsoid(spx, spy, spz, st, st, max(0.70, st * 0.90), scol)

    for ti, (z_att, length, droop, n_b, thick, curl) in enumerate(whorls):
        tier_t = ti / float(len(whorls) - 1)
        tcx, tcy = trunk_center(z_att)
        phase = (ti * 0.58 + (0.0 if variant == 0 else 0.95)) * math.pi / n_b
        for bi in range(n_b):
            jitter_a = (h3(ti, bi, 1, seed) - 0.5) * (0.42 / n_b) * math.pi
            ang = phase + (2.0 * math.pi * bi) / n_b + jitter_a
            sa = math.sin(ang)
            ca = math.cos(ang)
            # Keep south-facing boughs slightly trimmer (~0.84x) so at 45 deg pitch the pine
            # stays sleek beside Gohan while east/west boughs sweep gracefully outward.
            south_trim = 0.84 if sa < -0.45 else (1.05 if ca > 0.45 and ti in (1, 2) else 1.0)
            b_len = length * south_trim * (0.90 + 0.18 * h3(ti, bi, 2, seed))
            b_droop = droop * (0.90 + 0.20 * h3(ti, bi, 3, seed))
            b_z = z_att + (h3(ti, bi, 4, seed) - 0.5) * 2.4
            paint_bough(tcx, tcy, b_z, ang, b_len, b_droop, thick, curl, tier_t, ti * 31 + bi)

    # ---- Crisp pointed evergreen spire at the very top (z = 119..132) ----
    for z in range(119, 133):
        tcx, tcy = trunk_center(min(z, trunk_top))
        f = (z - 119.0) / 13.0
        r = max(0.55, 3.2 * (1.0 - f) ** 1.15)
        for y in range(int(tcy - 4), int(tcy + 5)):
            for x in range(int(tcx - 4), int(tcx + 5)):
                dx, dy = x + 0.5 - tcx, y + 0.5 - tcy
                d = math.hypot(dx, dy)
                if d <= r:
                    nx, ny = (dx / d, dy / d) if d > 0.01 else (-0.3, 0.2)
                    g.set(x, y, z, pine_needle_color(x, y, z, nx, ny, 0.62, 0.92, 1.0, seed))

    return sx, sy, sz, hollow_interior(sx, sy, sz, g.data)


def build_pine_forest(seed=131, variant=0):
    """Build a forest spruce with ~22 px trunk clearance and interlocking 58-60 px tiers."""
    sx, sy, sz = 72, 72, 112
    cx, cy = sx * 0.5, sy * 0.5
    g = VoxelGrid(sx, sy, sz)

    trunk_top = 98
    wobble_ph = seed * 0.61 + variant * 1.1

    def trunk_center(z):
        t = z / float(trunk_top)
        wx = math.sin(t * 2.4 + wobble_ph) * 0.9 * t * (1.0 - t * 0.5)
        wy = math.cos(t * 2.1 + wobble_ph * 1.2) * 0.8 * t * (1.0 - t * 0.5)
        return cx + wx, cy + wy

    # ---- Trunk and low flared roots ----
    for z in range(0, trunk_top + 1):
        tcx, tcy = trunk_center(z)
        t = z / float(trunk_top)
        r = 3.9 * (1.0 - 0.72 * t)
        if z < 8:
            r += 1.25 * ((8.0 - z) / 8.0) ** 1.6
        ir = int(math.ceil(r + 1.5))
        for y in range(int(tcy - ir), int(tcy + ir) + 1):
            for x in range(int(tcx - ir), int(tcx + ir) + 1):
                dx, dy = x + 0.5 - tcx, y + 0.5 - tcy
                dist = math.hypot(dx, dy)
                if dist <= r:
                    nx, ny = (dx / dist, dy / dist) if dist > 0.01 else (0.0, -1.0)
                    g.set(x, y, z, pine_bark_color(x, y, z, nx, ny, seed))

    n_roots = 5
    base_ang = 0.2 + variant * 0.45
    for ri in range(n_roots):
        ang = base_ang + (2.0 * math.pi * ri) / n_roots + (h3(ri, 1, 0, seed) - 0.5) * 0.28
        ca, sa = math.cos(ang), math.sin(ang)
        max_len = 5.6 + h3(ri, 2, 0, seed) * 1.6
        steps = 14
        for s in range(steps + 1):
            f = s / float(steps)
            r_dist = 2.0 + f * max_len
            rx = cx + ca * r_dist
            ry = cy + sa * r_dist
            rz = (1.0 - f) ** 1.45 * 6.8
            rad_xy = 1.9 * (1.0 - 0.56 * f)
            rad_z = 2.0 * (1.0 - 0.60 * f)

            def root_col(x, y, z, dx, dy, dz, ca=ca, sa=sa):
                nx = dx * 0.6 + ca * 0.4
                ny = dy * 0.6 + sa * 0.4
                l = math.hypot(nx, ny) or 1.0
                return pine_bark_color(x, y, z, nx / l, ny / l, seed + 5)

            g.fill_ellipsoid(rx, ry, rz, rad_xy, rad_xy, rad_z, root_col)

    # ---- Full dark-emerald inner foliage core above the exposed trunk ----
    for z in range(29, 98):
        tcx, tcy = trunk_center(z)
        t = (z - 29.0) / 69.0
        core_r = (14.0 * (1.0 - 0.85 * t)) * (0.68 + 0.32 * clamp((z - 29.0) / 10.0, 0.0, 1.0))
        if core_r < 1.0:
            continue
        ir = int(math.ceil(core_r + 1.5))
        for y in range(int(tcy - ir), int(tcy + ir) + 1):
            for x in range(int(tcx - ir), int(tcx + ir) + 1):
                dx, dy = x + 0.5 - tcx, y + 0.5 - tcy
                d = math.hypot(dx, dy)
                lim = core_r * (1.0 + 0.14 * smooth_noise3(x, y, z, 3.2, seed + 19))
                if d <= lim and not g.get(x, y, z):
                    nx, ny = (dx / d, dy / d) if d > 0.01 else (0.0, -1.0)
                    g.set(x, y, z, pine_needle_color(x, y, z, nx, ny, -0.22, 0.12, t, seed))

    # ---- 10 overlapping whorls: lifted ~22 px above ground, broadest (~58-60 px) mid-low ----
    whorls = [
        # (z_attach, length, droop, n_boughs, thickness, tip_curl)
        (29,  21.5,  6.5,  8, 2.8, 0.8),
        (36,  27.5,  8.8,  9, 3.0, 1.0),
        (43,  29.0,  9.5,  9, 3.0, 1.1),
        (51,  27.0,  9.2,  9, 2.9, 1.1),
        (59,  23.5,  8.4,  8, 2.8, 1.0),
        (67,  19.8,  7.2,  8, 2.6, 1.0),
        (74,  16.0,  6.0,  7, 2.4, 0.9),
        (81,  12.4,  4.6,  6, 2.2, 0.8),
        (88,   8.8,  3.2,  6, 1.9, 0.6),
        (94,   5.4,  1.6,  5, 1.5, 0.4),
    ]

    def paint_bough(bx0, by0, bz0, ang, length, droop, thick, curl, tier_t, b_seed):
        ca, sa = math.cos(ang), math.sin(ang)
        steps = max(9, int(length * 1.4))
        for s in range(steps + 1):
            f = s / float(steps)
            r = f * length
            dz = -droop * (f ** 1.28) + curl * (f ** 3.2)
            px = bx0 + ca * r
            py = by0 + sa * r
            pz = bz0 + dz
            taper = (1.0 - f) ** 0.66
            rx = max(0.85, thick * taper * 1.24)
            rz = max(0.75, thick * taper * 1.05)

            def col_fn(x, y, z, dx, dy, dz_l, f=f, ca=ca, sa=sa, tier_t=tier_t):
                nx = dx * 0.50 + ca * 0.50
                ny = dy * 0.50 + sa * 0.50
                nz = dz_l * 0.80 + (0.20 if dz_l >= 0 else -0.40)
                l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                return pine_needle_color(x, y, z, nx / l, ny / l, nz / l, f, tier_t, seed)

            g.fill_ellipsoid(px, py, pz, rx, rx, rz, col_fn)

            if length >= 8.0 and 0.16 <= f <= 0.84 and s % 3 == 1:
                sub_len = length * 0.42 * (1.08 - 0.62 * f)
                for side in (-1.0, 1.0):
                    sub_ang = ang + side * (0.60 + 0.14 * (h3(s, int(side + 2), b_seed, seed) - 0.5))
                    sca, ssa = math.cos(sub_ang), math.sin(sub_ang)
                    sub_steps = max(4, int(sub_len * 1.25))
                    for ss in range(1, sub_steps + 1):
                        sf = ss / float(sub_steps)
                        sr = sf * sub_len
                        spx = px + sca * sr
                        spy = py + ssa * sr
                        spz = pz - sub_len * 0.26 * (sf ** 1.3)
                        st = max(0.75, thick * 0.68 * (1.0 - 0.66 * sf))

                        def scol(x, y, z, dx, dy, dz_l,
                                 f_tot=clamp(f * 0.55 + sf * 0.55, 0.0, 1.0),
                                 sca=sca, ssa=ssa, tier_t=tier_t):
                            nx = dx * 0.45 + sca * 0.55
                            ny = dy * 0.45 + ssa * 0.55
                            nz = dz_l * 0.80 + (0.16 if dz_l >= 0 else -0.35)
                            l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                            return pine_needle_color(x, y, z, nx / l, ny / l, nz / l, f_tot, tier_t, seed)

                        g.fill_ellipsoid(spx, spy, spz, st, st, max(0.70, st * 0.90), scol)

    for ti, (z_att, length, droop, n_b, thick, curl) in enumerate(whorls):
        tier_t = ti / float(len(whorls) - 1)
        tcx, tcy = trunk_center(z_att)
        phase = (ti * 0.62 + variant * 0.85) * math.pi / n_b
        for bi in range(n_b):
            jitter_a = (h3(ti, bi, 1, seed) - 0.5) * (0.40 / n_b) * math.pi
            ang = phase + (2.0 * math.pi * bi) / n_b + jitter_a
            b_len = length * (0.91 + 0.16 * h3(ti, bi, 2, seed))
            b_droop = droop * (0.90 + 0.20 * h3(ti, bi, 3, seed))
            b_z = z_att + (h3(ti, bi, 4, seed) - 0.5) * 2.2
            paint_bough(tcx, tcy, b_z, ang, b_len, b_droop, thick, curl, tier_t, ti * 31 + bi)

    # ---- Pointed evergreen spire (z = 96..109) ----
    for z in range(96, 110):
        tcx, tcy = trunk_center(min(z, trunk_top))
        f = (z - 96.0) / 13.0
        r = max(0.55, 3.6 * (1.0 - f) ** 1.15)
        for y in range(int(tcy - 5), int(tcy + 6)):
            for x in range(int(tcx - 5), int(tcx + 6)):
                dx, dy = x + 0.5 - tcx, y + 0.5 - tcy
                d = math.hypot(dx, dy)
                if d <= r:
                    nx, ny = (dx / d, dy / d) if d > 0.01 else (-0.3, 0.2)
                    g.set(x, y, z, pine_needle_color(x, y, z, nx, ny, 0.62, 0.92, 1.0, seed))

    return sx, sy, sz, hollow_interior(sx, sy, sz, g.data)


# ============================================================================
# 2. OAK / BROADLEAF TREE (gnarled buttress roots + sculpted leafy canopy)
# ============================================================================

def oak_bark_color(x, y, z, nx, ny, nz, seed):
    """Warm gnarled oak bark matching GBA Mount Paozu oak stumps."""
    ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z * 0.45
    ang = math.atan2(ny, nx)
    ridge = math.sin(ang * 9.0 + smooth_noise3(x, y, z * 0.35, 3.2, seed + 17) * 1.8)
    lit = 0.48 + 0.42 * ndotl + 0.13 * ridge + 0.10 * max(0.0, nz)
    if z > 24:
        lit -= 0.28 * clamp((z - 24.0) / 14.0, 0.0, 1.0)
    lit += 0.06 * smooth_noise3(x, y, z * 0.6, 2.5, seed + 31)
    idx = int(round(clamp(lit, 0.0, 1.0) * 7.0))  # 0..7 -> palette 11..18
    return 11 + idx


def oak_leaf_color(x, y, z, g_nx, g_ny, g_nz, l_nx, l_ny, l_nz, depth_crevice, seed):
    """Rich pixel-art oak foliage: sculpted leafy tufts, emerald crevices, sunlit NW sparkle."""
    nx = g_nx * 0.48 + l_nx * 0.52
    ny = g_ny * 0.48 + l_ny * 0.52
    nz = g_nz * 0.42 + l_nz * 0.58
    nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

    ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
    # Two-scale cohesive pixel-art leaf-cluster texture (chunky leaf groups + crisp leaf edge)
    clump = smooth_noise3(x, y, z, 3.8, seed + 89)
    leaf = smooth_noise3(x, y, z, 1.85, seed + 131)

    lit = 0.44 + 0.42 * ndotl + 0.15 * clump + 0.09 * leaf
    # Deep emerald pockets where adjacent leaf billows meet
    lit -= 0.24 * clamp(depth_crevice, 0.0, 1.0)
    # Lush shaded underside (deep green, not flat grey)
    if nz < -0.10:
        lit -= 0.26 * (-nz - 0.10)
    if g_nx > 0.28 and g_nz < 0.25:
        lit -= 0.14 * (g_nx - 0.28)

    # Crisp GBA leaf-tip sparkle ONLY on sunlit NW billow crowns
    if lit > 0.90 and l_nz > 0.28 and clump > 0.10 and leaf > 0.05:
        return 10  # bright GBA sunlit sparkle (218,255,154)
    idx = int(round(clamp(lit, 0.0, 0.94) * 9.0))  # 0..8 -> palette 1..9
    return 1 + clamp(idx, 0, 8)


def build_oak(seed=201, variant=0):
    sx, sy, sz = 88, 84, 92
    cx, cy = sx * 0.5, sy * 0.5
    g = VoxelGrid(sx, sy, sz)

    # ---- 1. Sturdy gnarled oak trunk (z = 0..42) ----
    lean_x = (-1.2 if variant == 1 else (1.0 if variant == 2 else 0.0))
    lean_y = (0.8 if variant == 1 else (-0.6 if variant == 2 else 0.0))

    def trunk_center(z):
        t = clamp(z / 40.0, 0.0, 1.0)
        return cx + lean_x * t, cy + lean_y * t

    for z in range(0, 42):
        tcx, tcy = trunk_center(z)
        t = z / 41.0
        base_r = 8.4 + 2.8 * ((1.0 - clamp(z / 14.0, 0.0, 1.0)) ** 1.8)
        if z > 28:
            base_r += 1.6 * ((z - 28.0) / 13.0)
        ir = int(math.ceil(base_r + 3.0))
        for y in range(int(tcy - ir), int(tcy + ir) + 1):
            for x in range(int(tcx - ir), int(tcx + ir) + 1):
                dx, dy = x + 0.5 - tcx, y + 0.5 - tcy
                ang = math.atan2(dy, dx)
                flute = 0.85 * math.cos(ang * 7.0 + variant * 1.1 + z * 0.04) * (1.0 - 0.4 * t)
                r = base_r + flute
                dist = math.hypot(dx, dy)
                if dist <= r:
                    nx, ny = (dx / dist, dy / dist) if dist > 0.01 else (0.0, -1.0)
                    g.set(x, y, z, oak_bark_color(x, y, z, nx, ny, 0.0, seed))

    # ---- 2. Iconic wide gnarled buttress roots (z = 0..17, spreading to r=16..20 px) ----
    n_roots = 7 if variant != 1 else 8
    root_phase = 0.18 + variant * 0.47
    for ri in range(n_roots):
        ang = root_phase + (2.0 * math.pi * ri) / n_roots + (h3(ri, 1, 0, seed) - 0.5) * 0.28
        ca, sa = math.cos(ang), math.sin(ang)
        ellip = 1.0 if abs(ca) > abs(sa) else 0.82
        r_len = (16.5 + 4.0 * h3(ri, 2, 0, seed)) * ellip
        bend = (h3(ri, 3, 0, seed) - 0.5) * 0.45
        start_z = 11.5 + 4.5 * h3(ri, 4, 0, seed)

        def draw_root_curve(a0, length, z_top, rad_base, bend_amt, r_seed):
            steps = 22
            for s in range(steps + 1):
                f = s / float(steps)
                cur_a = a0 + bend_amt * (f ** 1.4)
                cca, csa = math.cos(cur_a), math.sin(cur_a)
                dist = 5.5 + f * (length - 5.5)
                rx = cx + cca * dist
                ry = cy + csa * dist
                rz = z_top * ((1.0 - f) ** 1.75) + 0.6 * math.sin(f * math.pi)
                r_w = max(1.1, rad_base * (1.0 - 0.65 * f))
                r_h = max(1.1, rad_base * 1.45 * (1.0 - 0.72 * f))

                def rcol(x, y, z, dx, dy, dz, cca=cca, csa=csa):
                    nx = dx * 0.55 + cca * 0.45
                    ny = dy * 0.55 + csa * 0.45
                    nz = max(-0.2, dz * 0.8 + 0.25)
                    l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                    return oak_bark_color(x, y, z, nx / l, ny / l, nz / l, r_seed)

                g.fill_ellipsoid(rx, ry, rz, r_w, r_w, r_h, rcol)

                if rad_base > 2.1 and s == 10:
                    fork_side = 1.0 if (ri % 2 == 0) else -1.0
                    fork_a = cur_a + fork_side * 0.46
                    fca, fsa = math.cos(fork_a), math.sin(fork_a)
                    for fs in range(1, 10):
                        ff = fs / 9.0
                        fd = ff * (length * 0.42)
                        frx = rx + fca * fd
                        fry = ry + fsa * fd
                        frz = rz * ((1.0 - ff) ** 1.5)
                        fr = max(0.85, 1.7 * (1.0 - 0.55 * ff))

                        def fcol(x, y, z, dx, dy, dz, fca=fca, fsa=fsa):
                            nx = dx * 0.5 + fca * 0.5
                            ny = dy * 0.5 + fsa * 0.5
                            l = math.sqrt(nx * nx + ny * ny + dz * dz) or 1.0
                            return oak_bark_color(x, y, z, nx / l, ny / l, max(0.0, dz / l), r_seed + 9)

                        g.fill_ellipsoid(frx, fry, frz, fr, fr, fr * 1.05, fcol)

        draw_root_curve(ang, r_len, start_z, 2.5 + 0.5 * h3(ri, 5, 0, seed), bend, seed + ri * 7)

        mid_a = ang + math.pi / n_roots
        md = 11.0 + 3.0 * h3(ri, 6, 0, seed)
        mx = int(round(cx + math.cos(mid_a) * md))
        my = int(round(cy + math.sin(mid_a) * md))
        for dz_m in range(2):
            for dy_m in (-1, 0, 1):
                for dx_m in (-1, 0, 1):
                    if abs(dx_m) + abs(dy_m) + dz_m <= 2 and not g.get(mx + dx_m, my + dy_m, dz_m):
                        if h3(mx + dx_m, my + dy_m, dz_m, seed + 55) > 0.35:
                            col_m = 21 if (mx + dx_m < cx and dz_m == 1) else (20 if mx + dx_m < cx + 2 else 19)
                            g.set(mx + dx_m, my + dy_m, dz_m, col_m)

    # ---- 3. Thick supporting wooden canopy boughs visible from low camera angles ----
    n_boughs = 5
    for bi in range(n_boughs):
        ang = variant * 0.6 + (2.0 * math.pi * bi) / n_boughs + 0.3
        ca, sa = math.cos(ang), math.sin(ang)
        tcx0, tcy0 = trunk_center(29)
        for s in range(16):
            f = s / 15.0
            bx = tcx0 + ca * (3.0 + f * 17.0)
            by = tcy0 + sa * (3.0 + f * 15.0)
            bz = 29.0 + f * 22.0 + math.sin(f * math.pi) * 2.0
            br = 4.2 * (1.0 - 0.45 * f)

            def bcol(x, y, z, dx, dy, dz, ca=ca, sa=sa):
                return oak_bark_color(x, y, z, dx * 0.6 + ca * 0.4, dy * 0.6 + sa * 0.4, dz * 0.5, seed + 41)

            g.fill_ellipsoid(bx, by, bz, br, br, br, bcol)

    # ---- 4. Sculpted billowy pixel-art oak canopy with organic leaf-cluster silhouette ----
    ccx, ccy, ccz = cx + lean_x * 0.7, cy + lean_y * 0.7, 56.0
    billows = [(0.0, 0.0, 2.0, 22.0, 19.5, 16.0)]  # inner core

    # Peak crown billows
    peak_n = 4
    for i in range(peak_n):
        a = variant * 1.05 + i * (2.0 * math.pi / peak_n) + 0.4
        r = 10.5 + 3.5 * h3(i, 1, variant, seed)
        dz = 12.5 + 3.0 * h3(i, 2, variant, seed)
        if i == 0:
            r *= 0.45
            dz += 3.5
        billows.append((math.cos(a) * r - 1.5, math.sin(a) * r + 1.0, dz,
                        14.0 + 2.5 * h3(i, 3, variant, seed),
                        13.0 + 2.0 * h3(i, 4, variant, seed),
                        11.0 + 2.0 * h3(i, 5, variant, seed)))

    # Mid shoulder billows
    mid_n = 8
    for i in range(mid_n):
        a = variant * 0.72 + i * (2.0 * math.pi / mid_n) + (h3(i, 10, variant, seed) - 0.5) * 0.25
        rx_ring = 23.0 + 3.0 * h3(i, 11, variant, seed)
        ry_ring = 20.0 + 2.5 * h3(i, 12, variant, seed)
        dz = 2.0 + 5.0 * (h3(i, 13, variant, seed) - 0.4)
        rad = 13.5 + 2.8 * h3(i, 14, variant, seed)
        billows.append((math.cos(a) * rx_ring, math.sin(a) * ry_ring, dz,
                        rad * 1.05, rad * 0.96, rad * 0.88))

    # Lower overhanging skirt billows
    low_n = 9
    for i in range(low_n):
        a = variant * 0.91 + (i + 0.5) * (2.0 * math.pi / low_n) + (h3(i, 20, variant, seed) - 0.5) * 0.22
        rx_ring = 24.5 + 3.2 * h3(i, 21, variant, seed)
        ry_ring = 21.0 + 2.8 * h3(i, 22, variant, seed)
        dz = -10.0 + 3.5 * (h3(i, 23, variant, seed) - 0.5)
        rad = 11.5 + 2.4 * h3(i, 24, variant, seed)
        billows.append((math.cos(a) * rx_ring, math.sin(a) * ry_ring, dz,
                        rad * 1.05, rad * 0.95, rad * 0.84))

    # Smaller outer leaf-tuft clusters across top & sides for crisp organic foliage detail
    tuft_n = 18
    for i in range(tuft_n):
        a = variant * 1.3 + i * 2.3999632 + 0.2
        elev = -0.22 + 1.08 * ((i + 0.5) / float(tuft_n))
        hr = math.sqrt(max(0.0, 1.0 - elev * elev))
        bx = math.cos(a) * hr * 30.5
        by = math.sin(a) * hr * 26.5
        bz = elev * 20.5
        rad = 5.6 + 2.2 * h3(i, 31, variant, seed)
        billows.append((bx, by, bz, rad, rad * 0.95, rad * 0.86))

    bx0, bx1 = 2, sx - 2
    by0, by1 = 2, sy - 2
    bz0, bz1 = 31, sz - 2
    abs_b = [(ccx + dx, ccy + dy, ccz + dz, rx, ry, rz, 1.0 / (rx * rx), 1.0 / (ry * ry), 1.0 / (rz * rz))
             for (dx, dy, dz, rx, ry, rz) in billows]

    for z in range(bz0, bz1):
        gz_n = (z + 0.5 - ccz) / 24.0
        for y in range(by0, by1):
            gy_n = (y + 0.5 - ccy) / 33.0
            for x in range(bx0, bx1):
                gx_n = (x + 0.5 - ccx) / 37.0
                if gx_n * gx_n + gy_n * gy_n + gz_n * gz_n > 1.55:
                    continue
                d1 = 999.0
                d2 = 999.0
                best_b = None
                for b in abs_b:
                    ddx = x + 0.5 - b[0]
                    ddy = y + 0.5 - b[1]
                    ddz = z + 0.5 - b[2]
                    q = ddx * ddx * b[6] + ddy * ddy * b[7] + ddz * ddz * b[8]
                    if q < d1:
                        d2 = d1
                        d1 = q
                        best_b = b
                    elif q < d2:
                        d2 = q
                if d1 > 1.24:
                    continue
                # Crisp multi-scale leafy scalloping (chunky leaf tufts, never smooth plastic)
                scallop = (1.0 + 0.11 * smooth_noise3(x, y, z, 3.0, seed + 211)
                           + 0.05 * smooth_noise3(x, y, z, 1.6, seed + 307))
                if d1 > scallop * scallop:
                    continue
                # Concave shaded under-canopy vault around upper trunk/boughs
                r_under = math.hypot(x + 0.5 - ccx, y + 0.5 - ccy)
                if z < 40 and r_under < 14.5:
                    vault_z = 40.0 - 0.45 * max(0.0, 14.5 - r_under)
                    if z < vault_z and not g.get(x, y, z):
                        continue

                ldx = (x + 0.5 - best_b[0]) / best_b[3]
                ldy = (y + 0.5 - best_b[1]) / best_b[4]
                ldz = (z + 0.5 - best_b[2]) / best_b[5]
                ll = math.sqrt(ldx * ldx + ldy * ldy + ldz * ldz) or 1.0
                l_nx, l_ny, l_nz = ldx / ll, ldy / ll, ldz / ll

                gl = math.sqrt(gx_n * gx_n + gy_n * gy_n + gz_n * gz_n) or 1.0
                g_nx, g_ny, g_nz = gx_n / gl, gy_n / gl, gz_n / gl

                crevice = clamp(1.0 - (d2 - d1) * 2.5, 0.0, 1.0) if d2 < 1.38 else 0.0
                col = oak_leaf_color(x, y, z, g_nx, g_ny, g_nz, l_nx, l_ny, l_nz, crevice, seed)
                g.set(x, y, z, col)

    return sx, sy, sz, hollow_interior(sx, sy, sz, g.data)


def build_oak_stump(seed=613):
    """Build an oak stump using only bark indices (11..18) for summer and autumn ground."""
    sx, sy, sz = 44, 42, 24
    cx, cy = sx * 0.5, sy * 0.5
    g = VoxelGrid(sx, sy, sz)

    def cut_height(dx, dy, ang):
        # Gently sloped, slightly uneven saw cut around z=17 with higher outer bark rim
        return 17.2 + 0.55 * math.sin(ang * 2.0 + 0.4) - 0.04 * dx + 0.03 * dy

    # 1. Sturdy fluted oak stump body (z = 0..18) with flat ringed saw-cut top
    for z in range(0, 20):
        t = clamp(z / 17.0, 0.0, 1.0)
        base_r = 8.1 + 3.0 * ((1.0 - clamp(z / 13.0, 0.0, 1.0)) ** 1.75)
        ir = int(math.ceil(base_r + 3.0))
        for y in range(int(cy - ir), int(cy + ir) + 1):
            for x in range(int(cx - ir), int(cx + ir) + 1):
                dx, dy = x + 0.5 - cx, y + 0.5 - cy
                ang = math.atan2(dy, dx)
                top_z = cut_height(dx, dy, ang)
                if z > top_z:
                    continue
                flute = 0.85 * math.cos(ang * 7.0 + 0.5 + z * 0.04) * (1.0 - 0.45 * t)
                r = base_r + flute
                dist = math.hypot(dx, dy)
                if dist > r:
                    continue
                is_top = (z + 1 > top_z)
                if is_top and dist < r - 1.35:
                    # Concentric growth rings on saw-cut face with darker heartwood core
                    ring_r = dist + 0.45 * smooth_noise3(x, y, z, 2.8, seed + 41)
                    frac = ring_r / max(1.0, r - 1.35)
                    if frac < 0.34:
                        col = 11 if frac < 0.16 else 12
                    elif frac < 0.52:
                        col = 13
                    elif frac < 0.68:
                        col = 15 if math.sin(ring_r * 2.6) > -0.2 else 13
                    elif frac < 0.86:
                        col = 16 if (dx < 1.5 and math.sin(ring_r * 2.6) > -0.1) else 14
                    else:
                        col = 15 if dx < 1.0 else 13
                    g.set(x, y, z, col)
                else:
                    nx, ny = (dx / dist, dy / dist) if dist > 0.01 else (0.0, -1.0)
                    nz = 0.55 if is_top else 0.0
                    g.set(x, y, z, oak_bark_color(x, y, z, nx, ny, nz, seed))

    # 2. Wide gnarled buttress roots (z = 0..12, spreading out to r=16..19 px)
    n_roots = 8
    root_phase = 0.22
    for ri in range(n_roots):
        ang = root_phase + (2.0 * math.pi * ri) / n_roots + (h3(ri, 1, 0, seed) - 0.5) * 0.24
        ca, sa = math.cos(ang), math.sin(ang)
        ellip = 1.0 if abs(ca) > abs(sa) else 0.86
        r_len = (16.5 + 3.2 * h3(ri, 2, 0, seed)) * ellip
        bend = (h3(ri, 3, 0, seed) - 0.5) * 0.48
        start_z = 9.5 + 3.5 * h3(ri, 4, 0, seed)
        rad_base = 2.4 + 0.45 * h3(ri, 5, 0, seed)
        r_seed = seed + ri * 7

        steps = 22
        for s in range(steps + 1):
            f = s / float(steps)
            cur_a = ang + bend * (f ** 1.4)
            cca, csa = math.cos(cur_a), math.sin(cur_a)
            dist = 5.2 + f * (r_len - 5.2)
            rx = cx + cca * dist
            ry = cy + csa * dist
            rz = start_z * ((1.0 - f) ** 1.7) + 0.5 * math.sin(f * math.pi)
            r_w = max(1.05, rad_base * (1.0 - 0.65 * f))
            r_h = max(1.05, rad_base * 1.35 * (1.0 - 0.72 * f))

            def rcol(x, y, z, dx, dy, dz, cca=cca, csa=csa, r_seed=r_seed):
                nx = dx * 0.55 + cca * 0.45
                ny = dy * 0.55 + csa * 0.45
                nz = max(-0.2, dz * 0.8 + 0.25)
                l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                return oak_bark_color(x, y, z, nx / l, ny / l, nz / l, r_seed)

            g.fill_ellipsoid(rx, ry, rz, r_w, r_w, r_h, rcol)

            if rad_base > 2.1 and s == 10:
                fork_side = 1.0 if (ri % 2 == 0) else -1.0
                fork_a = cur_a + fork_side * 0.46
                fca, fsa = math.cos(fork_a), math.sin(fork_a)
                for fs in range(1, 9):
                    ff = fs / 8.0
                    fd = ff * (r_len * 0.38)
                    frx = rx + fca * fd
                    fry = ry + fsa * fd
                    frz = rz * ((1.0 - ff) ** 1.5)
                    fr = max(0.85, 1.55 * (1.0 - 0.55 * ff))

                    def fcol(x, y, z, dx, dy, dz, fca=fca, fsa=fsa, r_seed=r_seed):
                        nx = dx * 0.5 + fca * 0.5
                        ny = dy * 0.5 + fsa * 0.5
                        l = math.sqrt(nx * nx + ny * ny + dz * dz) or 1.0
                        return oak_bark_color(x, y, z, nx / l, ny / l, max(0.0, dz / l), r_seed + 9)

                    g.fill_ellipsoid(frx, fry, frz, fr, fr, fr * 1.05, fcol)

    return sx, sy, sz, hollow_interior(sx, sy, sz, g.data)


def main():
    out_dir = os.path.join("assets", "models", "nature")
    os.makedirs(out_dir, exist_ok=True)
    oak_models = [
        ("a", build_oak(seed=301, variant=0)),
        ("b", build_oak(seed=409, variant=1)),
        ("c", build_oak(seed=523, variant=2)),
    ]
    jobs = [
        ("pine_tree_a.vox", PINE_PALETTE, build_pine(seed=101, variant=0)),
        ("pine_tree_b.vox", PINE_PALETTE, build_pine(seed=207, variant=1)),
        ("pine_forest_a.vox", PINE_PALETTE, build_pine_forest(seed=131, variant=0)),
        ("pine_forest_b.vox", PINE_PALETTE, build_pine_forest(seed=239, variant=1)),
        ("pine_forest_c.vox", PINE_PALETTE, build_pine_forest(seed=347, variant=2)),
        ("oak_stump.vox", OAK_PALETTE, build_oak_stump(seed=613)),
    ]
    for suffix, model in oak_models:
        jobs.append((f"oak_tree_{suffix}.vox", OAK_PALETTE, model))
        jobs.append((f"oak_tree_autumn_{suffix}.vox", OAK_AUTUMN_PALETTE, model))
    for name, pal, (sx, sy, sz, data) in jobs:
        path = os.path.join(out_dir, name)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
