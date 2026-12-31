#!/usr/bin/env python3
"""The side walls of the road tunnel (4/84): a coping, a wall that leans out, a lamp let into it, and a kerb.

One piece is twelve tiles long, from lamp to lamp. In the art the wall's foot and top lie 16 px apart both ways."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets/models/interiors'
STONE, WHITE, JOINT, LINE, FRAME = (246, 238, 230), (255, 255, 255), (189, 189, 189), (123, 123, 123), (41, 41, 41)
YELLOW, CORE = (255, 255, 115), (255, 255, 230)
HIGH, KERB = 68, 10     # half px, as all below
COPING, FOOT, WIDE = 16, 48, 64  # across: the coping ends, the wall's foot, the kerb ends


def block(y):
    """Slabs 16 px long with a light edge and a joint."""
    return WHITE if y % 32 == 0 else JOINT if y % 32 == 31 else STONE


def piece(length, face, lamp=None):
    """The west wall; y runs north from its south end."""
    g = RgbGrid(WIDE, length, HIGH, glow=(YELLOW, CORE))
    for y in range(length):
        for x in range(WIDE):
            if x < COPING:
                top = HIGH
            elif x < FOOT:
                top = round(HIGH - 2 - (HIGH - 2 - KERB / 2) * (x - COPING + .5) / (FOOT - COPING))
            else:
                top = KERB
            for z in range(top):
                skin = z == top - 1 or x < 2 or x == WIDE - 1 or y in (0, length - 1) or COPING <= x < FOOT and z >= top - 4
                if not skin:
                    g.set(x, y, z, JOINT)
                elif x < COPING or x >= FOOT:
                    g.set(x, y, z, block(y) if z >= top - 6 or x >= FOOT else JOINT)
                else:
                    c = LINE if x in (COPING, COPING + 1, FOOT - 1) or y % 96 in (0, 1) else face
                    if lamp and lamp[0] <= y <= lamp[1] and COPING + 7 <= x <= FOOT - 8:
                        deep = min(y - lamp[0], lamp[1] - y, (x - COPING - 7), (FOOT - 8 - x))
                        c = FRAME if deep < 3 else YELLOW if deep < 5 else CORE
                        if deep >= 3 and z >= top - 2:
                            continue
                    g.set(x, y, z, c)
    return g


def mirrored(g):
    m = RgbGrid(g.sx, g.sy, g.sz, glow=g.glow)
    for z in range(g.sz):
        for y in range(g.sy):
            for x in range(g.sx):
                m.set(g.sx - 1 - x, y, z, g.get(x, y, z))
    return m


def main():
    shade, light = (156, 156, 156), (222, 222, 222)
    lamp = (8, 86)
    for name, grid in (('west', piece(192, shade, lamp)), ('east', mirrored(piece(192, light, lamp))),
                       ('end_west', piece(48, LINE)), ('end_east', mirrored(piece(48, LINE)))):
        write_vox(str(ROOT / f'tunnel_wall_{name}.vox'), *grid.done())


if __name__ == '__main__':
    main()
