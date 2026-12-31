#!/usr/bin/env python3
"""Generate the red-roofed West City record shop (area 4/1) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_record_shop.py
"""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import entrances  # noqa: E402
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

OUT = Path(__file__).resolve().parents[3] / 'assets/models/west_city/west_city_record_shop.vox'
RED, PINK, ROSE, BLOOD, WINE = (255, 0, 0), (255, 90, 90), (255, 148, 148), (189, 0, 0), (139, 0, 0)
CREAM, SHADE = (246, 238, 230), (238, 229, 220)
WHITE, PEARL, SILVER, STEEL, IRON, DARK = [(v, v, v) for v in (255, 222, 189, 156, 115, 41)]
STRAW, LILAC = (255, 222, 172), (205, 197, 238)
W, FRONT, DEEP = 178, 8, 167           # fascia to fascia; front face; wall to wall
WALL, ROOF, OVER = 57, 70, 3
DOOR = range(41, 65)


def rounded(x, y, x0, y0, x1, y1, r):
    """Whether (x, y) lies in a rectangle, both ends included, with round corners."""
    dx = max(x0 + r - x, x - x1 + r, 0)
    dy = max(y0 + r - y, y - y1 + r, 0)
    return x0 <= x <= x1 and y0 <= y <= y1 and dx * dx + dy * dy <= (r + 0.35) ** 2


def walls(g):
    box = OVER, FRONT, W - OVER - 1, FRONT + DEEP - 1
    for x in range(W):
        for y in range(FRONT, FRONT + DEEP):
            if not rounded(x, y, *box, 4) or all(rounded(x + i, y + j, *box, 4) for i in (-2, 0, 2) for j in (-2, 0, 2)):
                continue
            corner = min(x - box[0], box[2] - x) < 4 and min(y - box[1], box[3] - y) < 4
            for z in range(WALL):
                if y < FRONT + 6 and x in DOOR and z < 32:
                    continue
                tone = {0: SILVER, 1: SILVER, 2: PEARL, WALL - 1: IRON, WALL - 2: STEEL, WALL - 3: SILVER, WALL - 4: PEARL}.get(z)
                g.set(x, y, z, tone or (PEARL if corner else SHADE if h3(x, y, z, 11) < 0.12 else CREAM))


def roof(g):
    box = 0, FRONT - OVER, W - 1, FRONT + DEEP - 1 + OVER
    for x in range(W):
        for y in range(box[1], box[3] + 1):
            if not rounded(x, y, *box, 6):
                continue
            edge = not all(rounded(x + i, y + j, *box, 6) for i in (-1, 0, 1) for j in (-1, 0, 1))
            east = W - 1 - x
            g.set(x, y, WALL, WINE)
            for z in range(WALL, ROOF - 1) if edge else ():
                slit = z in (WALL + 4, WALL + 5) and y < FRONT and (17 <= x < 22 or 145 <= x < 150 or 153 <= x < 158)
                g.set(x, y, z, WINE if slit else BLOOD if east < 3 else ROSE if z < WALL + 2 else PINK)
            if rounded(x, y, 1, box[1] + 1, W - 2, box[3] - 1, 5):
                # A bevel of light on three sides, of shade on the east, scattered into the red.
                near = min(x, y - box[1], box[3] - y)
                lit = near < 3 or (near < 9 and h3(x, y, 0, 5) < (9 - near) / 9)
                dull = east < 4 or (east < 12 and h3(x, y, 0, 6) < (12 - east) / 12)
                g.set(x, y, ROOF - 1, BLOOD if dull else PINK if lit else RED)
    # The vent near the north-west corner.
    for x in range(14, 36):
        for y in range(150, 172):
            d = math.hypot(x - 25, y - 161)
            if d <= 9:
                g.box(x, x, y, y, ROOF, ROOF + 2, STEEL if d > 8 else PEARL if d > 6.5 else SILVER)


def doorway(g):
    entrances.ajar(g.set, DOOR[0], FRONT, len(DOOR), 33, 14, entrances.TILES, leaf=entrances.STEEL)
    for x in (DOOR[0] - 1, DOOR[-1] + 1):
        g.box(x, x, FRONT - 1, FRONT + 6, 0, 32, IRON)


def awning(g):
    for x in range(33, 73):
        end = min(x - 33, 72 - x)
        drop = 3 if end < 1 else 1 if end < 4 else 0
        stripe = STRAW if (x // 2) % 3 == 0 else RED if (x // 2) % 3 == 1 else PINK
        for out in range(8):
            top = 48 - drop - round(out * out / 6)
            g.box(x, x, FRONT - 1 - out, FRONT - 1 - out, top - 2, top, stripe)
        g.box(x, x, 0, 1, 34 + (x % 4 == 0), 40 - drop, stripe)


def sign(g):
    face = FRONT - OVER - 2
    g.box(25, 80, face, face + 1, 56, 71, PEARL)
    g.box(25, 80, face, face, 70, 71, WHITE)
    for z in (59, 62, 65):
        g.box(26, 79, face, face, z, z, SILVER)
    for x, z in ((38, 57), (45, 59), (54, 57), (62, 59), (69, 57)):
        g.box(x - 3, x - 1, face - 1, face - 1, z, z + 1, IRON)
        g.box(x, x, face - 1, face - 1, z, z + 7, IRON)
        g.box(x, x + 1, face - 1, face - 1, z + 7, z + 7, IRON)


def main():
    g = RgbGrid(W, FRONT + DEEP + OVER, ROOF + 3)
    for part in (walls, roof, doorway, awning, sign):
        part(g)
    print(OUT.name, write_vox(str(OUT), *g.done()), 'voxels')


if __name__ == '__main__':
    main()
