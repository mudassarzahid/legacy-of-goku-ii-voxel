#!/usr/bin/env python3
"""Build the two walkable pads. Both decks finish at z = 6."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, clamp, h2, write_vox  # noqa: E402


def save(grid, name):
    # The curved bevels and recesses are shaded while cutting their profiles.
    path = f'assets/models/props/{name}.vox'
    index = {None: 0}
    data = bytearray(index.setdefault(c, len(index)) for c in grid.rgb)
    palette = list(index)[1:]
    w, d, h = grid.sx, grid.sy, grid.sz
    count = write_vox(path, w, d, h, data, palette)
    print(path, (w, d, h), count, len(palette))


def shade(colors, level):
    return colors[clamp(round(level), 0, len(colors)-1)]


def distance(x, y, line):
    best = math.inf
    for (a, b), (c, d) in zip(line, line[1:]):
        dx, dy = c-a, d-b
        t = clamp(((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy), 0, 1)
        best = min(best, math.hypot(x-a-t*dx, y-b-t*dy))
    return best


# Each fracture has a separate path so it can turn or fork at a bedding line.
CRACKS = [
    [(-16, 24), (-14, 21), (-14, 18), (-11, 16), (-11, 12)],
    [(-14, 18), (-17, 18), (-19, 16)],
    [(6, 28), (5, 24), (7, 22), (6, 20)],
    [(27, 8), (24, 8), (21, 5), (18, 5)],
    [(21, 5), (21, 2)],
    [(-29, -5), (-25, -4), (-22, -6), (-21, -9), (-17, -9)],
    [(-16, -24), (-16, -20), (-13, -19), (-12, -16)],
    [(15, -24), (16, -19), (14, -17), (16, -14)],
    [(-5, -28), (-6, -24), (-4, -22)],
]
CHIPS = [(-24, 15, 3.2), (-15, 24, 2.8), (-4, 28, 1.8), (19, 21, 2.6),
         (27, 7, 2.2), (25, -13, 3.9), (18, -21, 3), (-21, -18, 3),
         (-26, -6, 3.2), (-12, -25, 2.2), (2, -28, 2)]
SAND = [(56, 49, 50), (74, 65, 61), (103, 61, 31), (137, 74, 29),
        (162, 89, 39), (185, 110, 53), (201, 133, 71), (222, 154, 90),
        (240, 156, 120), (249, 184, 137), (255, 201, 122), (255, 209, 147),
        (255, 230, 187), (255, 243, 211)]
CLAY = [(100, 47, 22), (127, 66, 30), (151, 81, 41), (175, 95, 55),
        (190, 113, 71), (206, 132, 87), (217, 143, 98), (232, 157, 113),
        (246, 180, 139), (255, 200, 156)]


# The arrow sunk into the stone, by its sprite: two pairs of wings under a blunt tip, then
# the shaft, which runs out where the south rim has broken away. East half, from the tip.
ARROW = [(0, 19), (5, 17), (16, 4), (8, 3), (15, -7), (5.5, -5), (5.5, -18), (9, -22), (10, -30), (0, -30)]
ARROW += [(-x, y) for x, y in ARROW[-2:0:-1]]


def carving(x, y):
    """How far a point lies from the arrow's outline: less than 0 inside it."""
    inside = False
    for (a, b), (c, d) in zip(ARROW, ARROW[1:] + ARROW[:1]):
        if (b > y) != (d > y) and x < a + (c - a) * (y - b) / (d - b):
            inside = not inside
    away = distance(x, y, ARROW + ARROW[:1])
    return -away if inside else away


def wear(x, y):
    fleck = h2(math.floor(x), math.floor(y), 8)
    block = h2(math.floor((x+.38*y)/3), math.floor((y-.21*x)/3), 5)
    return (block-.5)*2 + (fleck-.5)*1.3


def sandstone(grid, i, j):
    x, y = i-27.5, j-27.5
    r = math.hypot(x, y)
    grain = wear(x, y)
    # A scuffed outside edge with deeper missing flakes at the top.
    edge = 27.75-r+.34*math.sin(.63*x+.52*y)+.22*grain
    # Fracture where the detached piece broke away.
    edge = min(edge, math.hypot(x-22.5, y+22.5)-5.9)
    if edge < 0:
        return
    chip = max(s-math.hypot(x-a, y-b) for a, b, s in CHIPS)
    crack = min(distance(x, y, line) for line in CRACKS)
    cut = carving(x + .5 * grain, y + .3 * grain)
    ring = min(cut, edge-1.1, 1.6-chip)
    height = 8 if ring >= 1.1 else 7 if ring > 0 else 5
    height = min(height, 4+int(edge*1.35), 8-math.ceil(chip))
    if crack < .6:
        height -= 1
    sun = (-x+.38*y)/max(1, r)
    side = 4+3.1*sun+.65*grain
    for z in range(height):
        if z == 0 and edge < .85:
            continue
        level = side + (z-3)*.51
        if z in (2, 4) and grain < -.45:
            level -= 1.2
        if crack < .65:
            level -= 2
        grid.set(i, j, z, shade(SAND, level))
    if height <= 0:
        return
    top = height-1
    if ring > 0 or edge < 1.6 or chip > 0:
        level = 10.3 + .8*sun + grain*1.65 + .55*math.sin(.65*y+.35*x)
        if cut < 2.2:
            # The sun stands in the north-west: the far lip of the cut catches it.
            level += 2.2 if carving(x - 1.5, y + 2.5) < 0 and y > -18 else 0
            level += 2.4 if carving(x, y + 2.5) >= 0 else 0
        if ring < 1.1:
            level -= 2.1
        if edge < 1.6 or chip > 0:
            level = side+grain+1.25
        if crack < .6:
            level -= 6.9
        elif crack < 1.45:
            level += 1
        color = shade(SAND, level)
    else:
        level = 5.4+1.1*grain+.5*sun
        shaft = -19 < y < -5
        wing = -7 < y < 3 and carving(x + math.copysign(4, x), y + 1) >= 0
        if (carving(x, y + 3.6) >= 0 or wing) and not shaft or shaft and abs(x) > 2.6:
            level = .9+.6*grain  # the shadow of the wall north of it; the shaft's two cuts
        elif shaft and abs(y + 11) < 1.1:
            level -= 2.6
        elif cut > -1.2 and y > -15:
            level += 1.2
        if crack < .6:
            level -= 3
        color = shade(CLAY, level)
    grid.set(i, j, top, color)


def fragment(grid):
    for i in range(46, 56):
        for j in range(0, 11):
            x, y = i-51.2, j-4.6
            grain = wear(x, y)
            edge = 4.1-math.hypot(x+.25*y, y*1.1)+.33*grain
            if edge <= 0:
                continue
            h = min(6, int(2+edge*1.45))
            for z in range(h):
                level = 4 + .74*z + grain - .66*x + 2*(z == h-1)
                grid.set(i, j, z, shade(SAND, level))


def flightpad():
    grid = RgbGrid(56, 56, 8)
    for j in range(56):
        for i in range(56):
            sandstone(grid, i, j)
    fragment(grid)
    save(grid, 'flightpad')


METAL = [(50, 56, 73), (72, 81, 98), (93, 99, 114), (115, 118, 128),
         (138, 142, 152), (162, 167, 174), (181, 184, 192), (194, 198, 205),
         (205, 209, 215), (219, 222, 228), (234, 237, 242), (249, 251, 255),
         (255, 255, 255)]
BLUE = [(4, 24, 92), (2, 39, 142), (0, 55, 175), (4, 68, 189), (17, 84, 199),
        (24, 103, 209), (26, 123, 221), (30, 144, 223), (30, 169, 227),
        (58, 200, 239), (106, 225, 251), (173, 246, 255), (246, 255, 255)]
GLASS = [(27, 106, 218, 48), (41, 154, 255, 62), (74, 212, 255, 74),
         (152, 238, 255, 97), (29, 103, 206, 117)]


def bezel(grid, i, j, r, angle, sun):
    seam = ((angle + math.pi/16) % (math.pi/8)-math.pi/16)*r
    lamp = abs(seam) < 3 and abs(r-51) < 1.9
    for z, outer in enumerate((58, 59, 60, 60, 59, 58, 56, 54)):
        if r > outer:
            continue
        level = (2, 4, 4, 5, 6, 7, 8, 8)[z] + sun*3.35
        if z == 7:
            level = 8.4+sun*2.1
            if r < 47:
                level = 2
            elif r < 48:
                level = 11-sun
            elif r > 53:
                level += 1.6
        if z in (4, 5, 6) and sun < -.38:
            level -= .95
        if abs(seam) < .67 and r >= 48:
            level -= 3.85
        color = shade(METAL, level)
        if lamp and z == 7:
            color = BLUE[11 if abs(seam)<1.9 else 7] if abs(r-51)<1 else METAL[2]
        grid.set(i, j, z, color)


def optics(r, angle, x, y):
    # Stagger the blue fan sectors on the two sides of the circular trace.
    phase = angle*8 + (.78 if r < 28 else -.3)
    level = 4.7-2.85*math.cos(phase)
    if r < 28:
        level -= .95
    if 36 < r < 38:
        level -= .86
    if 38 < r < 41:
        level += 1.9
    if r > 43 or abs(r-28) < 2:
        level -= 1.9
    if abs(r-42) < .64 or abs(r-30) < .58:
        level += 3
    if abs(r-44.5) < .45:
        level = 10
    reflection = x-.82*y
    shine = 0
    for center, width in ((-32, 2), (-23, 5), (10, 4), (32, 2.5)):
        d = abs(reflection-center)/width
        if d < 1:
            shine = 1 if d > .6 else 2
            level += 1.3
        if d < .13:
            shine = 3
            if abs(r-42) < 1.3 or abs(r-30) < .95:
                return BLUE[11], METAL[-1]
    return shade(BLUE, level), GLASS[4 if r > 45 else shine]


def deck(grid, i, j, x, y, r, angle, sun):
    hub = r < 15.6
    bar = x > 0 and abs(y) <= 5
    arc = abs(r-28) < 1.18 and (x < 0 or abs(y) >= 8)
    grid.box(i, i, j, j, 0, 3, METAL[2])
    if hub or bar or arc:
        level = 9-.012*x+.018*y
        if arc:
            level = 10 + sun
        elif hub and r > 14 and not bar:
            level += 2*sun
        elif bar and abs(y)>4 and not hub:
            level += 2 if y > 0 else -2
        grid.box(i, i, j, j, 4, 5, METAL[4])
        grid.set(i, j, 6, shade(METAL, level))
    else:
        light, glass = optics(r, angle, x, y)
        grid.set(i, j, 4, light)
        grid.set(i, j, 5, glass)


def savepoint():
    grid = RgbGrid(120, 120, 8)
    for j in range(120):
        for i in range(120):
            x, y = i-59.5, j-59.5
            r = math.hypot(x, y)
            angle = math.atan2(y, x)
            sun = (.46*y-.88*x)/r
            if r < 46:
                deck(grid, i, j, x, y, r, angle, sun)
            elif r < 60:
                bezel(grid, i, j, r, angle, sun)
    save(grid, 'savepoint')


if __name__ == '__main__':
    flightpad()
    savepoint()
