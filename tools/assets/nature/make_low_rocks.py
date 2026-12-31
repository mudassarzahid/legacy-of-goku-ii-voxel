#!/usr/bin/env python3
"""Generate floor rocks and mountain road rails, and shape the charred palm planter.

Writes garden_rock.vox, snow_rock.vox, snow_stone.vox, road_rail.vox, and
road_rail_post.vox to assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_low_rocks.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h2, h3, hollow_interior, write_vox  # noqa: E402

OUT = "assets/models/nature/"
# Light to dark, from the art; then snow in light and in shade.
ROCK = [(255, 222, 180), (238, 180, 131), (222, 148, 98), (205, 123, 74), (172, 98, 49), (131, 65, 16), (90, 41, 8), (41, 41, 41)]
SNOW = [(255, 255, 255), (222, 238, 255), (180, 213, 255)]
STONE = [(238, 230, 222), (222, 222, 222), (189, 189, 189), (148, 148, 148)]


def slabs(sx, sy, sz, parts, snow):
    """parts: (centre x, centre y, half width, half depth, height, lean per voxel), west to east."""
    owner = {}
    for z in range(sz):
        for y in range(sy):
            for x in range(sx):
                for k, (cx, cy, rx, ry, h, lean) in enumerate(parts):
                    if z >= h + 1.5 * h2(x // 2, k, 5):
                        continue
                    t = z / h
                    narrow = 1.0 - 0.45 * t * t
                    dx, dy = (x + 0.5 - cx - lean * z) / (rx * narrow), (y + 0.5 - cy) / (ry * narrow)
                    if dx * dx + dy * dy <= 1.0 + 0.18 * (h3(x // 2, y // 2, z // 3, k) - 0.5):
                        owner[x, y, z] = (k, dx)
                        break
    data = bytearray(sx * sy * sz)
    for (x, y, z), (k, dx) in owner.items():
        shade = 2.4 + 2.2 * dx + 2.0 * (x / sx - 0.45) + 0.8 * (h3(x, y // 2, z // 4, 9) - 0.5)
        beside = owner.get((x + 1, y, z))
        if beside and beside[0] != k:
            shade += 2.0  # the cleft between two slabs
        if (x, y, z + 1) not in owner:
            shade -= 1.2
        colour = 1 + max(0, min(len(ROCK) - 1, round(shade)))
        bare = 3.0 + 2.0 * h2(x // 3, y // 2, k)
        top = next((d for d in range(1, 8) if (x, y, z + d) not in owner), 9)
        if snow and top <= snow and top < bare:
            colour = len(ROCK) + (1 if dx < 0.2 else 2)
        data[(z * sy + y) * sx + x] = colour
    return hollow_interior(sx, sy, sz, data)


def write(name, sx, sy, sz, data, palette):
    print(name, write_vox(OUT + name + ".vox", sx, sy, sz, data, palette), "voxels")


def rocks():
    tall = [(5, 6, 5, 5, 11, 0.12), (10, 7, 5.5, 6, 18, 0.1), (16, 7.5, 5.5, 6.5, 22, 0.02), (22, 7, 6, 6, 18, -0.14)]
    write("garden_rock", 30, 15, 25, slabs(30, 15, 25, tall, 0), ROCK)
    write("snow_rock", 30, 15, 25, slabs(30, 15, 25, tall, 3), ROCK + SNOW)
    low = [(5, 6, 5, 5, 6, 0.1), (10, 6, 5, 5.5, 8, 0.0), (15, 6, 4.5, 5, 7, -0.1)]
    write("snow_stone", 20, 12, 10, slabs(20, 12, 10, low, 4), ROCK + SNOW)


def charred_planter():
    """The planter as a (z, y, x) grid, north first, and its palette; make_street_fire.py sets it alight."""
    # The upper part of the scorched palm was drawn against the facade.
    sx, sy, sz = 44, 32, 80
    palette = STONE + [(54, 32, 22), (79, 45, 22), (107, 57, 26), (137, 71, 23),
                       (36, 27, 24), (58, 36, 25), (104, 55, 22), (155, 75, 25),
                       (183, 59, 12), (237, 93, 10), (255, 158, 20), (255, 222, 61)]
    data = bytearray(sx*sy*sz)
    for y in range(sy):
        for x in range(sx):
            edge = min(x, y, sx-1-x, sy-1-y)
            dx, dy = x-21.5, y-15.5
            for z in range(sz):
                if edge < 5:
                    if z >= 16:
                        break
                    c = 1 if z == 15 else 3 if z < 2 else 4 if edge == 4 else 2
                elif z <= 9:
                    c = 5+int(h2(x//4, y//3)*3)
                else:
                    # Fluted roots, a split charred crown and glowing bark seams.
                    u = dx + (z//20-1)
                    radius = max(4.5, 6.8-z/34)+max(0, 20-z)*0.65
                    r = (u*u+dy*dy)**0.5
                    seam = (int(abs(u)*3+abs(dy))+z//14)%9
                    if r > radius+int(seam < 3) or z > 79-int(abs(u+1)+abs(dy))%6:
                        continue
                    c = 9+int(seam < 6)+int(z < 57)+int(z < 31)
                    if (seam < 2 and z < 38) or (71 <= z < 74 and seam == 3):
                        c = 15+int(z > 70)
                    if z < 14:
                        c = 7
                data[(z*sy+y)*sx+x] = c
    # Exposed yellow seams in the blackened upper bark.
    for x, z in ((17, 69), (22, 70), (25, 62)):
        for y in range(sy):
            i = (z*sy+y)*sx+x
            if data[i]:
                data[i] = data[i+1] = 16
                data[i+sx*sy] = 15
                break
    return np.frombuffer(bytes(data), np.uint8).reshape(sz, sy, sx)[:, ::-1], palette


def rails():
    paving = [(246, 238, 230), (189, 189, 189)]
    palette = paving + [(238, 238, 238), (189, 189, 189), (156, 156, 156)]
    for name, length, post in (("road_rail", 16, 0), ("road_rail_post", 24, 10)):
        sx, sz = 16, 13
        data = bytearray(sx * length * sz)
        for y in range(length):  # from the south
            for x in range(sx):
                data[y * sx + x] = 2 if (x == 15 or (length - 1 - y) % 16 == 15) else 1
                in_post = post and y >= length - post and 3 <= x < 13
                top = 12 if in_post else 9 if 5 <= x < 11 and y < length - post else 0
                west = 3 if in_post else 5
                east = 12 if in_post else 10
                for z in range(1, top + 1):
                    data[(z * length + y) * sx + x] = 3 if x == west else 5 if x == east or (in_post and y == length - post) else 4
        write(name, sx, length, sz, hollow_interior(sx, length, sz, data), palette)


if __name__ == "__main__":
    rocks()
    rails()
