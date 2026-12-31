#!/usr/bin/env python3
"""Build the highway rockslide and the smaller stones scattered ahead of it."""
import sys
from pathlib import Path

from make_stones import LARGE_FACETS, MEDIUM_FACETS, SMALL_FACETS, build_boulder

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox


# Use the boulder sculpt's ten shade levels, but in the roadside cliff's
# burnt sienna, ochre and pale sandstone instead of the loose granite's grey.
SANDSTONE = [
    (69, 36, 22), (96, 46, 24), (119, 60, 30), (139, 73, 37), (161, 87, 48),
    (180, 99, 53), (197, 118, 71), (216, 139, 90), (235, 167, 118), (252, 205, 157),
]

# Boxes measured from the north-west corner, in road pixels (east, south,
# height, width, depth, rise). The foot follows the stepped walk boundary.
EAST = [
    (2, 4, 0, 29, 25, 20),
    (24, 0, 0, 32, 30, 24),
    (7, 23, 0, 31, 26, 22),
    (30, 21, 0, 26, 28, 27),
    (10, 4, 12, 35, 29, 22),
    (29, 9, 20, 27, 24, 20),
    (21, 25, 14, 26, 24, 18),
    (14, 41, 0, 20, 23, 16),
    (26, 39, 0, 30, 31, 23),
    (17, 54, 0, 21, 17, 13),
    (41, 67, 0, 15, 20, 10),
]

WEST = [
    (0, 0, 0, 33, 31, 26),
    (24, 2, 0, 31, 30, 21),
    (45, 13, 0, 27, 21, 17),
    (0, 24, 0, 30, 30, 24),
    (22, 23, 0, 34, 30, 27),
    (9, 8, 15, 33, 29, 26),
    (36, 16, 13, 23, 19, 16),
    (2, 30, 15, 30, 22, 18),
    (0, 48, 0, 32, 32, 21),
    (26, 45, 0, 31, 27, 21),
    (18, 60, 0, 28, 24, 16),
    (0, 70, 0, 21, 16, 13),
]

CLUSTER = [
    (1, 3, 0, 18, 15, 13),
    (13, 0, 0, 23, 18, 16),
    (24, 7, 0, 16, 13, 11),
    (6, 9, 0, 14, 12, 10),
    (16, 12, 0, 13, 10, 8),
]


def build(name, width, depth, height, stones):
    data = bytearray(width * depth * height)
    for seed, (east, south, base, w, d, h) in enumerate(stones, start=1):
        facets = SMALL_FACETS if w < 17 else MEDIUM_FACETS if w < 26 else LARGE_FACETS
        _, _, _, rock = build_boulder(w, d, h, w * 0.49, d * 0.49, h * 0.98, 0.30, facets, seed)
        north = depth - south - d
        for i, colour in enumerate(rock):
            if colour:
                z, xy = divmod(i, w * d)
                y, x = divmod(xy, w)
                data[((base + z) * depth + north + y) * width + east + x] = colour
    write_vox(f"assets/models/nature/rockfall_{name}.vox", width, depth, height, data, SANDSTONE)


if __name__ == "__main__":
    build("east", 56, 88, 40, EAST)
    build("west", 72, 88, 41, WEST)
    build("cluster", 40, 22, 16, CLUSTER)
    build("stone", 16, 12, 10, [(0, 0, 0, 16, 12, 10)])
