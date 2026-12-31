#!/usr/bin/env python3
"""The window front of the tower's upper floors (6/11, 6/12): a parapet and a lintel band in one curve, nothing between."""

from math import hypot
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, h2, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets/models/interiors'
INNER, OUTER = 48, 56      # px from the corner's centre: the room's side of the wall, and its back
HALF, DEEP, HIGH = 156, 56, 88
WHITE, PALE, GREY, SLATE, DARK = (240,) * 3, (204,) * 3, (168,) * 3, (132,) * 3, (90,) * 3
BLACK, ORANGE, RUST, BROWN = (41,) * 3, (230, 165, 66), (206, 132, 82), (140, 82, 41)


def tone(z, x):
    """The painted wall, row by row from the floor up."""
    if z < 24:
        return SLATE if z == 0 else GREY if z < 5 else PALE if z < 7 else WHITE
    from_top = HIGH - 1 - z
    if from_top == 0:
        return DARK
    c = SLATE if from_top < 3 else GREY if from_top < 9 else PALE if from_top < 15 else WHITE
    return PALE if c == WHITE and h2(x, z) > .93 else c


def half(west):
    """One half, from its corner to the middle; the other is its mirror image."""
    g = RgbGrid(HALF, DEEP, HIGH, glow=(WHITE, PALE, GREY, SLATE))  # shaded faces would groove the curve
    for x in range(HALF):
        for back in range(DEEP):
            r = curve(x, back)
            if r is None:
                continue
            px, py = (x if west else HALF - 1 - x), back
            for z in (*range(24), *range(64, HIGH)):
                c = tone(z, x)
                if z == 23:
                    c = BLACK if r in (0, 7) else DARK if r in (1, 6) else PALE
                if z == HIGH - 1:
                    c = BROWN if r in (0, 7) else RUST if r in (1, 6) else ORANGE
                g.set(px, py, z, c)
    return g


def curve(x, back):
    """0..7 through the wall from the room's side, None beside it; `back` counts north from the south end of the corner."""
    r = back - INNER if x >= OUTER else hypot(OUTER - x - .5, back + .5) - INNER
    return int(r) if 0 <= r < OUTER - INNER else None


def main():
    for name, west in (('tower_window_west', True), ('tower_window_east', False)):
        write_vox(str(ROOT / f'{name}.vox'), *half(west).done())


if __name__ == '__main__':
    main()
