#!/usr/bin/env python3
"""Pieces of the broken jar on the floor of the cave laboratory (8/65)."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets/models/interiors'
WHITE, TOP, SIDE, DARK = (255,) * 3, (198,) * 3, (140,) * 3, (99,) * 3
# Outline from above and height, both in px of the game's art; the models have two voxels to one.
PIECES = {
    'slab': (((0, 6), (7, 0), (13, 0), (15, 2), (11, 6), (9, 10), (5, 10), (3, 7)), 2),
    'chip': (((0, 1), (4, 0), (7, 0), (10, 3), (8, 6), (4, 6), (2, 3)), 2),
    'block': (((0, 4), (5, 3), (6, 0), (11, 0), (13, 3), (9, 6), (7, 8), (3, 8)), 5),
    'lump': (((0, 2), (5, 0), (9, 0), (9, 5), (6, 7), (3, 7), (0, 4)), 5),
}


def inside(shape, x, y):
    odd = False
    for (ax, ay), (bx, by) in zip(shape, shape[1:] + shape[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            odd = not odd
    return odd


def piece(shape, high):
    w, d = (2 * max(p[k] for p in shape) for k in (0, 1))
    g = RgbGrid(w, d, 2 * high + 2)

    def holds(x, y):
        return inside(shape, (x + .5) / 2, (d - y - .5) / 2)

    for x in range(w):
        for y in range(d):
            if not holds(x, y):
                continue
            tall = 2 * high - (h3(x // 3, y // 3, high) > .7) + (y > d // 2)
            rim = not (holds(x - 1, y) and holds(x, y + 1))
            for z in range(tall):
                stone = SIDE if h3(x // 2, y // 2, z // 2) > .4 else DARK
                g.set(x, y, z, stone if z < tall - 1 else WHITE if rim else TOP)
    return g


def main():
    for name, (shape, high) in PIECES.items():
        write_vox(str(ROOT / f'rubble_{name}.vox'), *piece(shape, high).done())


if __name__ == '__main__':
    main()
