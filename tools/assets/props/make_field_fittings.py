#!/usr/bin/env python3
"""Library bays, woodland palisade logs and a striped traffic barrier."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / "assets/models"


def bookcase(rows):
    g = RgbGrid(32, 16, 34)
    oak, edge, shade = (201, 159, 134), (235, 199, 171), (122, 85, 67)
    g.box(0, 31, 14, 15, 0, 33, shade)
    for x in (0, 30):
        g.box(x, x + 1, 1, 15, 0, 32, oak)
        g.box(x, x, 1, 1, 0, 32, edge)
    for z in (0, 15, 30):
        g.box(0, 31, 0, 15, z, z + 2, oak)
        g.box(0, 31, 0, 0, z, z, shade)
        g.box(0, 31, 0, 0, z + 2, z + 2, edge)
    g.box(0, 31, 0, 15, 33, 33, oak)
    colors = [(187, 39, 43), (237, 181, 43), (25, 129, 188), (79, 160, 76),
              (231, 219, 199), (78, 64, 87), (178, 98, 56)]
    for z, row in zip((18, 3), rows):
        x = 2
        for i, index in enumerate(map(int, row)):
            width = (3, 4, 3, 4, 3, 3, 4, 4)[i]
            front = 2 + i % 2
            top = z + 11 - (i + index) % 3
            g.box(x, x + width - 1, front, 13, z, top, colors[index])
            g.box(x, x, front, front, z, top, shade)
            g.box(x + 1, x + width - 1, front, front, top - 2, top - 2, edge)
            if i % 3 == 0:
                g.box(x + 1, x + width - 1, front, front, z + 1, z + 1, edge)
            x += width
    return g


def barrier():
    amber = (255, 139, 20)
    g = RgbGrid(88, 12, 24, glow=[amber])
    dark, steel, silver = (52, 48, 47), (127, 131, 146), (207, 213, 219)
    g.box(6, 81, 4, 7, 2, 17, steel)
    g.box(6, 81, 4, 7, 17, 17, silver)
    for y in (3, 8):
        g.box(6, 81, y, y, 3, 16, lambda x, y, z: dark if (x - z // 3) % 12 < 6 else (245, 178, 59))
    for x in (0, 80):
        g.box(x, x + 7, 0, 11, 0, 2, steel)
        g.box(x + 1, x + 6, 3, 8, 3, 18, steel)
        g.box(x + 2, x + 3, 3, 3, 3, 18, silver)
        g.box(x, x + 7, 2, 9, 18, 18, dark)
        g.box(x + 1, x + 6, 3, 8, 19, 22, amber)
        g.box(x + 2, x + 5, 4, 7, 23, 23, amber)
        g.box(x + 2, x + 3, 3, 3, 21, 22, (255, 233, 142))
    return g


def log_post():
    g = RgbGrid(8, 8, 30)
    for y in range(8):
        for x in range(8):
            radius = (2 * x - 7) ** 2 + (2 * y - 7) ** 2
            if radius > 62:
                continue
            bark = [(126, 67, 43), (166, 84, 48), (181, 99, 55)][(x + y * 2) % 3]
            g.box(x, x, y, y, 0, 28, bark)
            if radius < 34:
                g.set(x, y, 29, (221, 148, 79) if radius > 10 else (194, 115, 59))
    return g


def main():
    bright, warm, cool = '32401402', '64165405', '06213262'
    for name, rows in [('library', (bright, bright)), ('library_open', (bright, '')),
                       ('archive', (warm, cool)), ('archive_alt', (cool, warm))]:
        write_vox(str(ROOT / f'interiors/{name}.vox'), *bookcase(rows).done())
    for name, grid in [('stockade_post', log_post()), ('traffic_barrier', barrier())]:
        write_vox(str(ROOT / f'props/{name}.vox'), *grid.done())


if __name__ == '__main__':
    main()
