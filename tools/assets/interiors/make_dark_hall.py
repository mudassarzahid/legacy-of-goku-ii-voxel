#!/usr/bin/env python3
"""The dark hall under the lookout (9/6): a black floor in a gold ring, a pool of light on it, and the shaft it falls from."""

from math import hypot, sqrt
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, h2, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets/models/interiors'
GOLD, SHINE = (230, 189, 65), (255, 238, 65)
# Radius in px along the pool's wide axis up to which each tone reaches.
POOL = ((3, (222, 222, 255)), (7, (172, 189, 238)), (11, (148, 148, 255)), (16, (115, 115, 255)),
        (31, (57, 57, 255)), (43, (0, 0, 255)), (54, (0, 0, 205)), (61, (0, 0, 123)))
W, D, MX, POOL_Y = 204, 228, 101.5, 90  # y counts from the front, where the way out is
NORTH, SOUTH, MIDDLE = 94, 113, 133     # he walks further south than the ring is drawn: its front half is longer


def inside(x, y, grow=0):
    """Within the hall or its way out, `grow` px wider."""
    dy = y - MIDDLE
    if hypot((x - MX) / (99 + grow), dy / ((NORTH if dy > 0 else SOUTH) + grow)) <= 1:
        return True
    return abs(x - MX) <= 21 + grow and 5 - grow <= y < 40


def floor():
    g = RgbGrid(W, D, 4, glow=tuple(c for _, c in POOL))
    for y in range(D):
        for x in range(W):
            if not inside(x, y):
                continue
            if inside(x, y, -5):
                r = hypot(x - MX, (y - POOL_Y) * 1.25) + 3.0 * (h2(x, y) - 0.5)
                tone = next((c for reach, c in POOL if r <= reach), (0, 0, 0))
                g.box(x, x, y, y, 0, 1, tone)
            else:
                edge = not inside(x, y, -1) or inside(x, y, -4)
                g.box(x, x, y, y, 0, 3, SHINE if edge else GOLD)
    return g


def shaft():
    """Two sleeves of light one in another, wider and fainter towards the top."""
    high, wide = 116, 52
    tones = [(190 + 6 * k, 196 + 6 * k, 255, 34 - 3 * k) for k in range(10)]
    g = RgbGrid(wide, wide, high, glow=tones)
    mid = (wide - 1) / 2
    for z in range(high):
        tone = tones[min(9, z * 10 // high)]
        for part in (0.6, 1.0):
            r = part * (13 + z * 0.1)
            for x in range(wide):
                for y in range(wide):
                    if r - 1 < sqrt((x - mid) ** 2 + (y - mid) ** 2) <= r:
                        g.set(x, y, z, tone)
    return g


def main():
    for name, grid in (('dark_hall', floor()), ('light_shaft', shaft())):
        write_vox(str(ROOT / f'{name}.vox'), *grid.done())


if __name__ == '__main__':
    main()
