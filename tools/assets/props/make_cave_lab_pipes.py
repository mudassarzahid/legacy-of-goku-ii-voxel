#!/usr/bin/env python3
"""Generate Dr. Gero's purple cave-lab conduit pipes (area 8/60) in assets/models/props/.

Writes cavelab_pipes_left.vox (56x10x58) and cavelab_pipe_vert.vox (10x10x58).

Run from the repository root:
  python3 tools/assets/props/make_cave_lab_pipes.py
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402

PIPE_HI = (224, 128, 252)
PIPE_LT = (196, 84, 232)
PIPE_MID = (156, 48, 196)
PIPE_SH = (112, 24, 148)
PIPE_DK = (68, 16, 88)

FLANGE_HI = (204, 180, 224)
FLANGE_MID = (140, 120, 164)
FLANGE_DK = (76, 64, 96)


def pipe_shade(dx, dy, r):
    """Shade a cylindrical pipe cross-section with a bright top-left specular highlight."""
    t = (-dx * 0.6 - dy * 0.8) / max(1.0, r)
    if t > 0.55:
        return PIPE_HI
    if t > 0.15:
        return PIPE_LT
    if t > -0.25:
        return PIPE_MID
    if t > -0.65:
        return PIPE_SH
    return PIPE_DK


def draw_vpipe(g, cx, cy, z0, z1, r=2.6, flange_zs=()):
    """Draw a vertical cylindrical purple pipe with bolted flange rings."""
    for z in range(z0, z1 + 1):
        is_flange = any(abs(z - fz) <= 1 for fz in flange_zs)
        rr = r + 0.9 if is_flange else r
        for y in range(max(0, int(cy - rr - 1)), min(g.sy, int(cy + rr + 2))):
            for x in range(max(0, int(cx - rr - 1)), min(g.sx, int(cx + rr + 2))):
                dx, dy = x - cx, y - cy
                if dx * dx + dy * dy <= rr * rr:
                    if is_flange:
                        col = FLANGE_HI if (dy < -1.0 or dx < -1.0) else (FLANGE_MID if dy < 1.0 else FLANGE_DK)
                    else:
                        col = pipe_shade(dx, dy, rr)
                    g.set(x, y, z, col)


def draw_hpipe(g, x0, x1, cy, cz, r=2.6, flange_xs=()):
    """Draw a horizontal cylindrical purple pipe along X with flange rings."""
    for x in range(x0, x1 + 1):
        is_flange = any(abs(x - fx) <= 1 for fx in flange_xs)
        rr = r + 0.9 if is_flange else r
        for z in range(max(0, int(cz - rr - 1)), min(g.sz, int(cz + rr + 2))):
            for y in range(max(0, int(cy - rr - 1)), min(g.sy, int(cy + rr + 2))):
                dy, dz = y - cy, z - cz
                if dy * dy + dz * dz <= rr * rr:
                    if is_flange:
                        col = FLANGE_HI if (dz > 1.0 or dy < -1.0) else (FLANGE_MID if dz > -1.0 else FLANGE_DK)
                    else:
                        col = pipe_shade(-dz, dy, rr)
                    g.set(x, y, z, col)


def build_left_manifold():
    """Build the 56x10x58 wall-mounted purple conduit manifold (area 8/60 left wall)."""
    sx, sy, sz = 56, 10, 58
    g = RgbGrid(sx, sy, sz)
    cy = 4.5  # slightly forward of wall back (y=9)

    # Left vertical riser (x ~ 4, z = 0..56) & Right vertical riser (x ~ 51, z = 0..46)
    draw_vpipe(g, 4.0, cy, 0, 56, r=2.6, flange_zs=(1, 14, 30, 44, 54))
    draw_vpipe(g, 51.0, cy, 0, 45, r=2.6, flange_zs=(1, 14, 30, 44))
    # Center upper feeder riser (x ~ 27.5, z = 40..57) going up into the cavern rock
    draw_vpipe(g, 27.5, cy, 40, 57, r=2.6, flange_zs=(44, 54))

    # Two horizontal collector rails connecting left & right risers (matching y=16 & y=18)
    draw_hpipe(g, 4, 51, cy, 40.5, r=2.5, flange_xs=(14, 27, 40))
    draw_hpipe(g, 4, 51, cy, 24.5, r=2.5, flange_xs=(14, 27, 40))

    # Wall mounting brackets anchoring the rails into the cave rock behind (y = 6..9)
    for bx in (14, 27, 40):
        for bz in (24, 40):
            for y in range(6, sy):
                for z in range(bz - 2, bz + 3):
                    g.set(bx, y, z, FLANGE_DK)

    return g


def build_vert_pipe():
    """Build the 10x10x58 single vertical purple conduit pipe (area 8/60 right wall)."""
    sx, sy, sz = 10, 10, 58
    g = RgbGrid(sx, sy, sz)
    cy = 4.5
    draw_vpipe(g, 4.5, cy, 0, 57, r=2.6, flange_zs=(1, 14, 28, 42, 54))
    for bz in (14, 28, 42):
        for y in range(6, sy):
            for z in range(bz - 1, bz + 2):
                g.set(4, y, z, FLANGE_DK)
                g.set(5, y, z, FLANGE_DK)
    return g


def main():
    out_dir = _Path("assets/models/props")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, grid in (
        ("cavelab_pipes_left.vox", build_left_manifold()),
        ("cavelab_pipe_vert.vox", build_vert_pipe()),
    ):
        path = out_dir / name
        sx, sy, sz, data, pal = grid.done()
        n = write_vox(str(path), sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels, {len(pal)} colors)")


if __name__ == "__main__":
    main()
