#!/usr/bin/env python3
"""Generate Namek Ajisa trees (namek_tree_h08.vox .. namek_tree_h16.vox) for map 6/60.

Each tree has height SZ = H * 8 - 2 in assets/models/nature/; the engine picks
the variant that matches the painted trunk height.

Run from the repository root:
  python3 tools/assets/nature/make_namek_trees.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

ROOT = _Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "assets" / "models" / "nature"
HEIGHTS = range(8, 17)

SX = SY = 25
CX = CY = 12.5          # plan centre; trunk voxels 11..13
CROWN_R = 7.6           # core sphere; lobes push the outline to ~20 voxels

# Sampled from the GBA Namek tree tiles.
BLUE_GLINT = (148, 255, 255)
BLUE_CYAN = (0, 205, 205)
BLUE_SKY = (32, 164, 230)
BLUE_LIGHT = (24, 139, 255)
BLUE_TEAL = (32, 164, 205)
BLUE_MID = (32, 98, 205)
BLUE_MID2 = (32, 98, 230)
BLUE_SHADE = (0, 82, 172)
BLUE_DEEP = (0, 57, 123)
BLUE_DEEP_TEAL = (0, 156, 156)
BARK_LIGHT = (255, 172, 90)
BARK_MID = (205, 131, 82)
BARK_DARK = (172, 98, 65)
BARK_DEEP = (139, 82, 41)

# Light from the art: top-left-front (west, south, up) in .vox axes.
_L = (-0.60, -0.30, 0.75)
_LN = math.sqrt(sum(c * c for c in _L))
LIGHT = tuple(c / _LN for c in _L)


def crown_lobes():
    """Core sphere plus lumps on a Fibonacci shell: deterministic cauliflower outline."""
    lobes = [(0.0, 0.0, 0.0, CROWN_R)]
    n = 18
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n):
        z = 1.0 - 2.0 * (i + 0.5) / n
        r = math.sqrt(1.0 - z * z)
        a = golden * i
        d = 5.0 + 0.9 * h3(i, 3, 7, 228)
        rad = 3.3 + 1.1 * h3(i, 5, 11, 228)
        lobes.append((math.cos(a) * r * d, math.sin(a) * r * d, z * d * 0.92, rad))
    return lobes


def crown_cells():
    """{(dx, dy, dz): (nx, ny, nz)} offsets from the crown centre with an outward normal."""
    lobes = crown_lobes()
    cells = {}
    for dz in range(-12, 13):
        for dy in range(-12, 13):
            for dx in range(-12, 13):
                px, py, pz = float(dx), float(dy), dz + 0.5
                best = None
                for lx, ly, lz, lr in lobes:
                    q = math.sqrt((px - lx) ** 2 + (py - ly) ** 2 + (pz - lz) ** 2)
                    if q <= lr and (best is None or q - lr < best[0]):
                        best = (q - lr, lx, ly, lz)
                if best is None:
                    continue
                # Normal blends the lump's own curvature with the overall ball.
                _, lx, ly, lz = best
                ax, ay, az = px - lx, py - ly, pz - lz
                al = math.sqrt(ax * ax + ay * ay + az * az) or 1.0
                bl = math.sqrt(px * px + py * py + pz * pz) or 1.0
                nx = 0.55 * ax / al + 0.45 * px / bl
                ny = 0.55 * ay / al + 0.45 * py / bl
                nz = 0.55 * az / al + 0.45 * pz / bl
                cells[(dx, dy, dz)] = (nx, ny, nz)
    # Clamp to the art's 19 px width (voxel centres at 12.5 +- 9) and 20 px height.
    return {k: v for k, v in cells.items()
            if k[0] * k[0] + k[1] * k[1] <= 9.6 * 9.6 and -10 <= k[2] <= 9}


def blue_for(lit, x, y, z):
    """Banded blue from the art's ramp, dithered so the bands break into speckles."""
    n = h3(x, y, z, 60)
    v = lit + (n - 0.5) * 0.35
    if v > 0.9:
        return BLUE_GLINT if n > 0.8 else BLUE_CYAN
    if v > 0.6:
        return BLUE_SKY if n > 0.25 else BLUE_CYAN
    if v > 0.35:
        return BLUE_LIGHT if n > 0.45 else BLUE_SKY
    if v > 0.1:
        return BLUE_LIGHT if n > 0.55 else (BLUE_MID2 if n > 0.3 else BLUE_TEAL)
    if v > -0.3:
        return BLUE_MID if n > 0.15 else BLUE_MID2
    if v > -0.6:
        return BLUE_SHADE if n > 0.1 else BLUE_DEEP_TEAL
    return BLUE_DEEP


def paint_ball(g, cells, ox, oy, oz):
    for (dx, dy, dz), (nx, ny, nz) in cells.items():
        lit = nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]
        x, y, z = ox + dx, oy + dy, oz + dz
        g.set(x, y, z, blue_for(lit, x, y, z))


def bud_cells(r=3.0):
    cells = {}
    for dz in range(-3, 3):
        for dy in range(-3, 3):
            for dx in range(-3, 3):
                px, py, pz = dx + 0.5, dy + 0.5, dz + 0.5
                q = math.sqrt(px * px + py * py + pz * pz)
                if q <= r:
                    cells[(dx, dy, dz)] = (px / q, py / q, pz / q)
    return cells


def bark(x, y, z, x0, x1):
    """West face light, east face dark (art columns), with the art's dark knots."""
    if h3(x, y, z, 17) > 0.94:
        return BARK_DEEP
    if x == x0:
        return BARK_LIGHT
    if x == x1:
        return BARK_DARK
    return BARK_MID


def build(h_tiles):
    sz = h_tiles * 8 - 2
    g = RgbGrid(SX, SY, sz)
    cells = crown_cells()
    top = max(k[2] for k in cells)
    bottom = min(k[2] for k in cells)
    crown_z = sz - 1 - top                 # crown centre voxel row
    crown_bottom = crown_z + bottom

    # Trunk: 3x3 up into the crown centre, 4x4 over the bottom 10 voxels.
    for z in range(0, crown_z + 1):
        if z < 10:
            x0, x1, y0, y1 = 10, 13, 11, 14
        else:
            x0, x1, y0, y1 = 11, 13, 11, 13
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                g.set(x, y, z, bark(x, y, z, x0, x1))

    # Root flare at vz 0..2: arms out to 8 wide, darkest at the ground.
    roots = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (1, -1), (-1, 1)]
    for i, (ax, ay) in enumerate(roots):
        diag = ax != 0 and ay != 0
        reach = (3.0 if diag else 4.0) + (1.0 if h3(i, 1, 2, 228) > 0.5 else 0.0)
        for z in range(0, 3):
            length = reach * (1.0 - z / 4.0)
            steps = int(length * 2) + 1
            for s in range(steps):
                t = s / 2.0
                x = int(math.floor(11.5 + ax * t))
                y = int(math.floor(12.5 + ay * t))
                c = BARK_DEEP if z == 0 or t > 3.0 else (BARK_DARK if ax > 0 or ay > 0 else BARK_MID)
                if g.get(x, y, z) is None or z == 0:
                    g.set(x, y, z, c)

    # Crown on top, centred on the trunk.
    paint_ball(g, cells, 12, 12, crown_z)

    # Bud: east of the trunk, slightly south, 4 voxels under the crown.
    paint_ball(g, bud_cells(), 15, 11, crown_bottom - 7)
    return g


def main():
    for h in HEIGHTS:
        g = build(h)
        sx, sy, sz, data, pal = g.done()
        path = OUT_DIR / f"namek_tree_h{h:02d}.vox"
        n = write_vox(str(path), sx, sy, sz, data, pal)
        print(f"{path.relative_to(ROOT)}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
