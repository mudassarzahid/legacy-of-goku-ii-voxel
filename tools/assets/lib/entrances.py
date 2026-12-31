"""Doors of buildings, in local voxel coordinates: y runs into the building, z up.

Most of the game's doors are sprites over an opening its map draws open: `ajar`. Only what
the map itself paints shut is closed here: `plank` and `glass`."""

import math

from voxlib import h3

STEEL = [(42, 54, 91), (88, 106, 142), (152, 174, 202), (208, 222, 238), (252, 254, 255)]
OAK = [(81, 40, 23), (127, 61, 26), (165, 83, 37), (191, 102, 47), (223, 145, 78)]
LIME = [(70, 76, 11), (102, 115, 10), (122, 147, 11), (145, 174, 28), (179, 201, 60)]
BRASS = [(100, 54, 23), (172, 91, 24), (235, 155, 40), (255, 207, 89), (255, 242, 174)]
BLUE = [(22, 46, 151), (21, 86, 217), (34, 128, 251), (57, 178, 255), (112, 221, 255)]
GLASS = [(34, 94, 255, 73), (45, 154, 255, 93), (45, 207, 255, 108),
         (114, 232, 255, 118), (215, 254, 255, 130)]


DARK = (41, 41, 41)
# Floors as they run from the sill into the dark, by the game's own dithered doorways.
TILES = [(230, 230, 230), (205, 205, 213), (148, 140, 172), (74, 57, 107), DARK]
BOARDS = [(197, 106, 57), (164, 82, 41), (115, 57, 33), (74, 49, 41), DARK]
CARPET = [(222, 24, 41), (189, 8, 24), (139, 0, 8), (82, 8, 16), DARK]

COLORS = (STEEL + OAK + LIME + BRASS + BLUE + GLASS + TILES + BOARDS[:4] + CARPET[:4] +
          [(57, 0, 123)])


def indexed(data, sx, sy, palette):
    """Append joinery colours after the original window indices."""
    indices = {c: len(palette) + i + 1 for i, c in enumerate(COLORS)}
    indices[None] = 0

    def put(x, y, z, color):
        if isinstance(data, dict):
            if color is None:
                data.pop((x, y, z), None)
            else:
                data[x, y, z] = indices[color]
        else:
            data[(z * sy + y) * sx + x] = indices[color]

    return put


def pulls(put, center, front, height, metal, unit=1, track=0):
    """Two bent vertical pulls with stand-offs and mounting plates."""
    for side in (-1, 1):
        x = center + side * 3 * unit - (side < 0)
        low = height // 2 - 4 * unit
        mount = front + (track if side > 0 else 0)
        for i in range(8 * unit):
            z = low + i
            if i < unit or i >= 7 * unit:
                for y in range(front - 3 * unit, mount):
                    put(x, y, z, metal[1 if i < unit else 3])
            for j in range(unit):
                put(x, front - 3 * unit + j, z, metal[4 if j == 0 else 2])
                if unit > 1:
                    put(x + side, front - 3 * unit + j, z, metal[2 if j == 0 else 1])


def glass(put, left, front, width, height, unit=1, broken=False):
    """Glazing in two tracks. A tiled lobby and blue wall sit behind the clear leaves."""
    half = width // 2
    for u in range(width):
        x = left + u
        edge = min(u, width - u - 1)
        pane = front + (3 + (u >= half)) * unit
        rear = front + 8 * unit
        for z in range(height):
            rim = min(edge, height - 1 - z, z)
            join = min(u % half, half - 1 - u % half)
            band = (u - .39 * z + (half * .21 if u >= half else 0)) % half / half
            shine = 4 if .24 < band < .32 else 3 if .32 <= band < .50 else 2 if .57 < band < .64 else 1
            if band > .82:
                shine = 0
            crack = broken and (z < height * .32 + 3 * math.cos(u * .62) or
                                abs(z - .68 * (u % half) - 13) < .8)
            for y in range(front, rear + 1):
                color = None
                if rim < unit:
                    color = STEEL[3 if y == front else 2 if y != front + unit else 4]
                elif rim < 2 * unit and y >= front + unit:
                    color = STEEL[1 if y == front + unit else 0]
                elif join < unit and pane - unit <= y <= pane + unit:
                    color = STEEL[3 if u < half else 1]
                elif y == pane and not crack:
                    color = GLASS[shine]
                elif y == rear:
                    color = BLUE[max(0, shine - (z < height * .21))]
                    if z > height * .83 and shine == 3:
                        color = BLUE[4]
                    if broken and crack:
                        color = (57, 0, 123)
                elif y > pane and z < 3 * unit:
                    color = STEEL[1 if x % (7 * unit) == 0 else 2]
                put(x, y, z, color)
    pulls(put, left + half, front + 3 * unit, height, STEEL, unit, track=unit)


def rise(u, width, arch):
    """How far an arched head comes down over column `u`."""
    half = width / 2
    return arch * (1 - math.sqrt(max(0, 1 - ((u + .5 - half) / half) ** 2)))


def plank(put, left, front, width, height, arch=0, wood=OAK):
    """One leaf of upright planks, shut: two cross bars, the knob on its west side."""
    for u in range(width):
        for z in range(round(height - rise(u, width, arch))):
            bar = z % 21 - 5
            shade = 1 if u % 4 == 3 else 3
            if 0 <= bar < 3 and z < 42:
                shade = 1 if bar == 0 else 4 if bar == 2 else 3
            for y in range(front, front + 2):
                put(left + u, y, z, wood[shade])
    for u in (2, 3):
        for z in (16, 17):
            put(left + u, front - 1, z, STEEL[4])


def ajar(put, left, front, width, height, depth, floor, arch=0, leaf=OAK, pair=False):
    """Open doorway behind a sprite door, closed on all sides so ground never shows through."""
    tops = [round(height - rise(u, width, arch)) for u in range(width)]
    tops = [tops[0], *tops, tops[-1]]
    for u in range(-1, width + 1):
        inside = 0 <= u < width
        top = tops[u + 1]
        for y in range(front, front + depth + 1):
            back = y == front + depth
            if inside:
                for z in range(1, top):
                    put(left + u, y, z, DARK if back else None)
                fade = (y - front) / depth * 5 + h3(left + u, y, 0, 7) - .5
                put(left + u, y, 0, DARK if back else floor[max(0, min(4, int(fade)))])
            if y > front + 1:
                for z in range(top if inside else 0, max(tops[max(0, u):u + 3]) + 1):
                    put(left + u, y, z, DARK)
    if not leaf:
        return
    for y in range(front + 1, front + depth):
        lean = (y - front) // 7
        for z in range(1, tops[-2 - lean]):
            shade = 1 if (y - front) % 4 == 3 else 3
            if 5 <= z < 8 or 25 <= z < 28:
                shade = 4 if z in (7, 27) else 2
            for t in range(2):
                put(left + width - 1 - lean - t, y, z, leaf[shade if t else 1])
                if pair:
                    put(left + lean + t, y, z, leaf[shade if t else 1])
    knob = front + depth - 3
    lean = (depth - 3) // 7
    for z in (15, 16, 17) if pair else (16, 17):
        put(left + width - 3 - lean, knob, z, BRASS[3] if pair else STEEL[4])
        if pair:
            put(left + lean + 2, knob, z, BRASS[3])
