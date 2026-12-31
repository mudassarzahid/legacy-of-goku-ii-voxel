#!/usr/bin/env python3
"""Generate modular white picket fence slices and corner posts for Capsule Corp and West City.

Run from the repository root:
  python3 tools/assets/west_city/make_picket_fence.py
"""
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox_list  # noqa: E402

# Crisp painted white wood palette matching the 2D white picket fence.
PALETTE = [
    (252, 254, 255),  # 1: white_peak (picket tips & sunlit tops)
    (242, 245, 248),  # 2: white_main (front picket faces)
    (220, 226, 234),  # 3: white_side (picket sides & back)
    (194, 202, 212),  # 4: white_rail (horizontal rails & underside)
    (158, 168, 180),  # 5: white_base (grass-contact shadow plinth)
]

W_PEAK, W_MAIN, W_SIDE, W_RAIL, W_BASE = 1, 2, 3, 4, 5


def _draw_post(grid, cx0, cy0, height=15):
    """Draw a sturdy 3x3 corner/end fence post with a beveled cap."""
    for z in range(height):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if z == height - 1 and abs(dx) == 1 and abs(dy) == 1:
                    continue
                if z == 0:
                    c = W_BASE
                elif z >= height - 2:
                    c = W_PEAK if z == height - 1 else W_MAIN
                elif dy == -1 or dx == -1:
                    c = W_MAIN
                else:
                    c = W_SIDE
                grid[(cx0 + dx, cy0 + dy, z)] = c


def _draw_ew_picket(grid, x0, y_face):
    """Draw one 2-px-wide pointed white picket facing south at y_face..y_face+1."""
    for z in range(14):
        if z == 13:
            # Pointed tip
            grid[(x0, y_face, z)] = W_PEAK
            grid[(x0 + 1, y_face, z)] = W_PEAK
            continue
        for dy in (0, 1):
            for dx in (0, 1):
                if z == 0:
                    c = W_BASE
                elif z == 12:
                    c = W_PEAK if dy == 0 else W_MAIN
                elif dy == 0:
                    c = W_MAIN
                else:
                    c = W_SIDE
                grid[(x0 + dx, y_face + dy, z)] = c


def _draw_ns_picket(grid, x_face, y0):
    """Draw one 2-px-deep pointed white picket along an N-S run at x_face..x_face+1."""
    for z in range(14):
        if z == 13:
            grid[(x_face, y0, z)] = W_PEAK
            grid[(x_face, y0 + 1, z)] = W_PEAK
            continue
        for dy in (0, 1):
            for dx in (0, 1):
                if z == 0:
                    c = W_BASE
                elif z == 12:
                    c = W_PEAK if dx == 0 else W_MAIN
                elif dx == 0:
                    c = W_MAIN
                else:
                    c = W_SIDE
                grid[(x_face + dx, y0 + dy, z)] = c


def build_ew():
    """1-tile E-W picket fence slice (8 x 6 x 14). Origin (4, 0, 11) -> world_z centered at +11."""
    SX, SY, SZ = 8, 6, 14
    grid = {}
    # Two horizontal rails behind the pickets (y = 3..4) at z = 3..4 and z = 9..10
    for x in range(SX):
        for z in (3, 4, 9, 10):
            grid[(x, 3, z)] = W_MAIN if z in (4, 10) else W_RAIL
            grid[(x, 4, z)] = W_SIDE if z in (4, 10) else W_RAIL
    # Two pointed pickets per 8-px tile (matching 2D spacing: x=1..2 and x=5..6)
    _draw_ew_picket(grid, 1, 1)
    _draw_ew_picket(grid, 5, 1)
    return SX, SY, SZ, [(x, y, z, c) for (x, y, z), c in grid.items()]


def build_ns():
    """1-tile N-S picket fence slice (6 x 8 x 14). Origin (post_x, 0, 4)."""
    SX, SY, SZ = 6, 8, 14
    grid = {}
    # Two horizontal rails along N-S (x = 3..4)
    for y in range(SY):
        for z in (3, 4, 9, 10):
            grid[(3, y, z)] = W_MAIN if z in (4, 10) else W_RAIL
            grid[(4, y, z)] = W_SIDE if z in (4, 10) else W_RAIL
    # Two pointed pickets per 8-px N-S tile (y=1..2 and y=5..6)
    _draw_ns_picket(grid, 1, 1)
    _draw_ns_picket(grid, 1, 5)
    return SX, SY, SZ, [(x, y, z, c) for (x, y, z), c in grid.items()]


def build_corner(ew_dir, ns_dir, post_x):
    """2-row corner piece (8 x 16 x 15) joining an E-W fence line at vy=5 with an N-S line at post_x."""
    SX, SY, SZ = 8, 16, 15
    grid = {}
    post_y = 5  # world_z = 8 - (5 - 8) = +11, exact match with E-W fence!

    # E-W arm rails & pickets
    x_range = range(0, post_x) if ew_dir == "w" else range(post_x + 1, SX)
    for x in x_range:
        for z in (3, 4, 9, 10):
            grid[(x, post_y, z)] = W_MAIN if z in (4, 10) else W_RAIL
            grid[(x, post_y + 1, z)] = W_SIDE if z in (4, 10) else W_RAIL
    for px in (1, 5):
        if (ew_dir == "w" and px + 1 < post_x - 1) or (ew_dir == "e" and px > post_x + 1):
            _draw_ew_picket(grid, px, post_y - 2)

    # N-S arm rails & pickets
    y_range = range(post_y + 1, SY) if ns_dir == "n" else range(0, post_y)
    for y in y_range:
        for z in (3, 4, 9, 10):
            if 0 <= post_x < SX:
                grid[(post_x, y, z)] = W_MAIN if z in (4, 10) else W_RAIL
            if 0 <= post_x + 1 < SX:
                grid[(post_x + 1, y, z)] = W_SIDE if z in (4, 10) else W_RAIL
    for py in (1, 5, 9, 13):
        if (ns_dir == "n" and py > post_y + 1 and py + 1 < SY) or (ns_dir == "s" and py + 1 < post_y - 1):
            _draw_ns_picket(grid, max(0, post_x - 2), py)

    # Sturdy corner post at (post_x, post_y)
    _draw_post(grid, post_x, post_y, height=15)

    # Clamp to box bounds
    voxels = [(x, y, z, c) for (x, y, z), c in grid.items() if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ]
    return SX, SY, SZ, voxels


def main():
    pieces = [
        ("assets/models/west_city/picket_fence_ew.vox", build_ew()),
        ("assets/models/west_city/picket_fence_ns.vox", build_ns()),
        ("assets/models/west_city/picket_fence_corner_se.vox", build_corner("w", "n", 5)),
        ("assets/models/west_city/picket_fence_corner_se2.vox", build_corner("w", "n", 3)),
        ("assets/models/west_city/picket_fence_corner_sw.vox", build_corner("e", "n", 5)),
        ("assets/models/west_city/picket_fence_corner_nw.vox", build_corner("e", "s", 3)),
        ("assets/models/west_city/picket_fence_corner_ne.vox", build_corner("w", "s", 5)),
    ]
    for path, (sx, sy, sz, voxels) in pieces:
        write_vox_list(path, sx, sy, sz, voxels, PALETTE)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {len(voxels)} voxels")


if __name__ == "__main__":
    main()
