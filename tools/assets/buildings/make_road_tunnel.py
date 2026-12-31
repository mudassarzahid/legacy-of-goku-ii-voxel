"""West City road portal. The eleven open cells end under the first vault rib."""

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import fill_box, h3, hollow_interior, write_vox  # noqa: E402

SIZE = (120, 104, 92)
CONCRETE = [(100, 103, 110), (149, 152, 159), (184, 187, 190),
            (213, 214, 216), (244, 238, 232), (255, 254, 250)]
ROCK = [(71, 41, 28), (100, 54, 25), (132, 72, 32), (159, 87, 41),
        (187, 108, 57), (205, 132, 82), (228, 163, 115), (252, 205, 151)]
LINING = [(116, 127, 144), (88, 98, 116), (67, 74, 90), (50, 56, 70),
          (38, 42, 52), (28, 31, 40), (19, 21, 29), (12, 14, 20)]
ROAD = [(172, 212, 246), (126, 171, 224), (90, 130, 185), (68, 96, 142),
        (47, 68, 101), (33, 47, 69), (24, 31, 47), (15, 19, 27)]


def masonry(data):
    # Thirteen cap blocks. The wing walls taper to the last blocked row.
    for y in range(104):
        for x in range(8, 112):
            edge = min(x - 8, 111 - x)
            if y < 40 and edge >= 8:
                continue
            if y < 40:
                top = 14 + (y // 8) * 4
                base = 1
            else:
                top = 49
                base = 1 if edge < 8 else 32 + round(7 * math.sqrt(1 - ((x - 59.5) / 44) ** 2))
            depth = max(0, y - 40)
            rib = depth % 16 < 2
            if edge >= 8 and rib:
                base -= 1
            for z in range(base, top + 1):
                if y < 40:
                    joint = y % 8 == 0 or (top - z) % 8 == 0
                    shade = 3 if joint else 6 if z == top - 1 else 5 if z == top else 4
                elif y < 48 and (edge < 8 or z >= 40):
                    joint = (x - 8) % 8 == 0 or z in (40, 48)
                    shade = 3 if joint else 6 if z in (47, 49) else 4
                    if y == 40 and (joint or z == 49):
                        continue
                    if y == 41 and joint:
                        shade = 2
                else:
                    shade = 15 + min(7, depth // 9 + (z > 29) + rib)
                data[(z * 104 + y) * 120 + x] = shade


def roadway(data):
    # Keep the approach clear. Blue road and reflective kerbs fade into the bore.
    for y in range(40, 104):
        level = min(7, 1 + (y - 40) // 5)
        for x in range(16, 104):
            side = min(x - 16, 103 - x)
            c = 23 + min(7, level + (side < 8))
            if side == 3 or (59 <= x <= 60 and y % 23 < 10):
                c = 22 + level
            data[120 * (104 + y) + x] = c
        for x in (16, 101):
            fill_box(data, *SIZE, x, x + 2, y, y, 2, 3, 15 + level)
            if y % 16 == 12:
                fill_box(data, *SIZE, x, x + 2, y, y + 2, 4, 5, 23 + level)
    fill_box(data, *SIZE, 16, 103, 102, 103, 1, 39, 22)


def stones(a, b, wide, tall, seed):
    """The stone a point of the rock belongs to: how far it lies from the crack to the
    next one, and where on the stone it is (-1..1, east and up)."""
    near = []
    for i in range(math.floor(a / wide) - 1, math.floor(a / wide) + 2):
        for j in range(math.floor(b / tall) - 1, math.floor(b / tall) + 2):
            u = (a - (i + .15 + .7 * h3(i, j, seed)) * wide) / wide
            v = (b - (j + .15 + .7 * h3(i, j, seed + 1)) * tall) / tall
            near.append((math.hypot(u, v), u, v))
    near.sort()
    return near[1][0] - near[0][0], near[0][1], near[0][2]


def overburden(data):
    # The bank the bore goes into, one slope of cracked stones as the cliff round it:
    # it climbs from the collar into the hill, and comes down to the grass on the west.
    # The cheeks beside the bore reach the ground.
    height = {}
    for x in range(120):
        flank = not 8 <= x < 112
        for y in range(30 if flank else 47, 104):
            climb = min(1, (y - (30 if flank else 44)) / 46)
            crack, u, v = stones(x, y, 13, 11, 5)
            lump = 5 * min(1, crack * 2.4) - 3 * u - 2 * v
            top = (20 if flank else 47) + (60 if flank else 34) * climb ** .6 + lump
            height[x, y] = min(86, round(min(top, 46 + x * 1.3 + lump)))
    for (x, y), top in height.items():
        base = 1 if not 8 <= x < 112 else 44
        for z in range(base, top + 1):
            bend = 2.5 * math.sin(.21 * (z + y) + .1 * x)
            crack, u, v = stones(x + .3 * y + bend, z + .8 * y, 7, 18, 11)
            light = 4 - 2.4 * u + 2.8 * v + 1.8 * h3(x // 2, y // 2, z // 2, 3)
            if crack < .1:
                light = h3(x, y, z, 4) * 1.6
            elif crack < .2:
                light -= 1.6
            data[(z * 104 + y) * 120 + x] = 7 + max(0, min(7, int(light)))


def rockslide(data):
    # On the blocked approach, fallen stone packs the bore behind the
    # separate loose boulders on the road.
    for j in range(5):
        for i in range(9):
            cx = 15 + i * 11 + (j % 2) * 4
            cz = j * 9 + 1
            r = 8 + h3(i, j, 9) * 4
            for z in range(max(2, cz - 11), min(41, cz + 12)):
                for x in range(max(16, cx - 11), min(104, cx + 12)):
                    u, v = (x - cx) / r, (z - cz) / r
                    if abs(u) + abs(v) > 1.27 or max(abs(u), abs(v)) > .94:
                        continue
                    depth = round(26 + z * .49 + 6 * (u*u + v*v) + 4 * h3(i, j, 3))
                    shade = min(5, max(0, int(2.4 + 2 * v - 1.7 * u + h3(i, j, 4))))
                    fill_box(data, *SIZE, x, x, depth, 62, z, z, 1 + shade)


def main():
    data = bytearray(math.prod(SIZE))
    masonry(data)
    roadway(data)
    overburden(data)
    for name in ("road_tunnel", "road_tunnel_blocked"):
        if name.endswith("_blocked"):
            rockslide(data)
        write_vox(f"assets/models/buildings/{name}.vox", *SIZE,
                  hollow_interior(*SIZE, data), CONCRETE + ROCK + LINING + ROAD)


if __name__ == "__main__":
    main()
