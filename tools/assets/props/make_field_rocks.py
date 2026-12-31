#!/usr/bin/env python3
"""Rocks, cave blockages and the furnace lamp the game places as sprites, bound in
world/field_rocks.ini. South is -Y."""

from itertools import product
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import clamp, h3, write_vox_list  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets'
STONE = tuple((v, v, v) for v in (65, 90, 115, 148, 172, 197, 222, 255))


def span(c, r):
    return range(math.ceil(c-r), math.floor(c+r)+1)


def oval(g, center, radii, value, power=2):
    """Cut broad planes of light and shade into the stone."""
    a, b, c = center
    rx, ry, rz = radii
    for z in span(c, rz):
        w = (z-c)/rz
        for y in span(b, ry):
            v = (y-b)/ry
            limit = 1 - abs(v)**power - abs(w)**power
            if limit < 0:
                continue
            for x in span(a, rx * limit**(1/power)):
                light = .81*w - .48*(x-a)/rx - .22*v
                tone = value + (light > .7) - (light < -.23) - (light < -.76)
                g[x, y, z] = STONE[clamp(tone, 0, 7)]


def planes(seed, sides):
    """Stagger rings of cutting planes to break up parallel edges."""
    faces = []
    for row, tilt in enumerate((-.86, -.15, .55, 1.12)):
        for i in range(sides):
            a = (i+row*.43+.28*h3(i, row, seed))*math.tau/sides
            b = tilt+.27*(h3(i, row, 1, seed)-.5)
            f = (.98+.13*h3(i, row, 2, seed))
            faces.append((math.cos(a)*math.cos(b)*f, math.sin(a)*math.cos(b)*f,
                          math.sin(b)*f))
    return faces + [(0, 0, 1), (0, 0, -1)]


def rock(g, center, radii, seed, paint, sides=6):
    a, b, c = center
    rx, ry, rz = radii
    faces = planes(seed, sides)
    for z in span(c, rz):
        if z < 0:
            continue
        for y in span(b, ry*1.25):
            for x in span(a, rx*1.25):
                u, v, w = (x-a)/rx, (y-b)/ry, (z-c)/rz
                distances = [i*u+j*v+k*w for i, j, k in faces]
                dist = max(distances)
                if dist > 1 or (sides >= 9 and u*u+v*v+w*w > 1.075):
                    continue
                face = distances.index(dist)
                nx, ny, nz = faces[face]
                light = .81*nz - .5*nx - .16*ny
                g[x, y, z] = paint(u, v, w, light, face, (nx, ny, nz))


def rubble_heap():
    g = {}
    slate = ((32, 32, 65), (65, 65, 65), (90, 90, 90), (115, 115, 115),
             (148, 148, 148), (172, 172, 172), (197, 197, 197))
    rust = ((106, 49, 16), (131, 65, 24), (131, 82, 24), (148, 98, 41),
            (172, 123, 57), (197, 148, 82), (205, 131, 98))
    # A packed core under the individual pieces. The last tier spills forward.
    rock(g, (0, 0, 3), (11, 6, 12), 21, lambda *args: slate[0])
    chunks = [
        (-10, 3, 3, 4, 4, 4), (-4, 5, 4, 5, 4, 5), (4, 5, 4, 5, 4, 5),
        (10, 3, 3, 4, 4, 4), (-7, 4, 11, 4, 4, 5), (0, 5, 11, 5, 4, 5),
        (7, 4, 11, 5, 4, 5), (-4, 1, 17, 4, 4, 4), (4, 1, 17, 5, 4, 4),
        (1, -1, 21, 4, 3, 4), (-9, 0, 12, 3, 4, 4), (9, -1, 11, 4, 4, 4),
        (-6, -2, 16, 4, 4, 4), (5, -2, 16, 4, 4, 4), (-1, -3, 16, 3, 3, 3),
        (-11, -2, 7, 4, 4, 4), (-5, -4, 9, 4, 3, 4), (1, -5, 10, 4, 3, 4),
        (7, -4, 7, 4, 4, 4), (12, -1, 6, 3, 3, 3), (-12, -3, 2, 3, 3, 3),
        (12, -3, 2, 3, 3, 3), (-8, -5, 3, 4, 3, 3), (6, -5, 2, 4, 3, 3),
        (-3, -6, 5, 4, 3, 2), (1, -6, 3, 4, 3, 3), (-2, -6, 1, 4, 2, 2),
        (6, -6, 2, 3, 2, 2), (-10, -6, 4, 2, 2, 2), (-6, -5, 13, 3, 2, 2),
        (4, -4, 14, 2, 2, 2), (-4, -2, 19, 2, 2, 3), (0, -5, 7, 3, 2, 2)]
    for i, (x, y, z, rx, ry, rz) in enumerate(chunks):
        palette = rust if i in (2, 5, 9, 15, 17, 25) else slate

        def paint(u, v, w, light, face, normal, seed=i, colors=palette):
            tone = round(2.1+2.4*light+1.1*w+h3(seed, face, 0)-.5)
            return colors[clamp(tone, 0, 6)]

        rock(g, (x, y, z), (rx, ry, rz), i, paint)
    return g


def sandstone():
    g = {}
    palette = ((106, 49, 16), (148, 98, 41), (180, 98, 57), (205, 131, 98),
               (230, 156, 131), (222, 172, 98), (246, 197, 115), (255, 189, 172),
               (246, 222, 172))

    def paint(u, v, w, light, face, normal):
        # A pair of lighter mineral bands around the darker heart.
        nz = normal[2]
        band = abs(u+.12*math.sin(5*w+v)) + .39*w + .08*math.cos(10*v+u*5)
        shade = 2+round(.75*light+.5*w+1.7*h3(face, 2, 3)-.35)
        if .51 < band < .93 and w > -.55:
            shade += 2 if face % 3 else 3
            if (v < -.35 or u < 0) and .65 < band < .84:
                shade = 7 if nz > 0 else 4
        if .37 < band < .51 and .2 < w < .8:
            shade -= 2
        if abs(u+.13*math.cos(w*7)) < .1 and w < .18:
            shade -= 1
        if w < -.48:
            shade -= 1
        return palette[clamp(shade, 0, 8)]

    rock(g, (0, 0, 7), (12.3, 9.2, 10.8), 53, paint, 10)
    return g


def snowy_cliff():
    g = {}
    earth = ((106, 49, 16), (123, 49, 0), (156, 74, 32), (172, 74, 0),
             (180, 98, 57), (205, 131, 98), (246, 197, 115))
    frost = ((148, 197, 255), (205, 238, 255), (255, 255, 255))
    # Irregular vertical joints separate long shards. Several widen into
    # pockets with snow banked against the lower lip.
    seeds = [(4, 8), (4, 25), (12, 4), (12, 18), (15, 31), (22, 7),
             (23, 24), (28, 16), (30, 33), (36, 4), (37, 22), (45, 13),
             (44, 30), (51, 5), (52, 23)]
    for x in range(53):
        for z in range(31):
            u = x + .21*z - 3 + .8*math.sin(z*.73+x*.18)
            v = z*1.1 + 1.4*math.sin(x*.45)
            hits = sorted((math.hypot(u-cx, (v-cz)*.56), i) for i, (cx, cz) in enumerate(seeds))
            (dist, i), (second, _) = hits[:2]
            seam = second-dist
            cx, cz = seeds[i]
            cut = round(min(6, dist*.53+max(0, 3.6-seam*1.6)))
            y0 = cut + (i % 2)
            y1 = 13 - cut//2 - (i % 2)
            tone = 2 + round((cx-u)*.41+(v-cz)*.22)
            if seam < 1:
                tone = 0
            elif v-cz > 5 and u < cx:
                tone += 1
            for y in range(y0, y1+1):
                # The broken tops of the columns level out inside the cliff.
                top = 28 + round(1.35*math.sin(.31*x+.42*y)+math.cos(.65*y-.16*x))
                # Towards the rear the cap slopes back into the cliff.
                top = min(top, 38-y+round(math.sin(x*.45)))
                if z > top:
                    continue
                color = earth[clamp(tone-(y > y0+1), 0, 6)]
                if x in (0, 52):
                    vein = math.sin(.65*y-.16*z) + .36*math.cos(.85*z)
                    color = earth[clamp(tone//2 + 1 + round(vein*1.7), 0, 5)]
                if seam < .65 and y < y0+2:
                    color = (32, 32, 65)
                if z == top:
                    color = earth[3+i%3]
                    if (y > 8 and math.sin(x*.23+y*.5) > .06) or (seam < 2 and y > 4):
                        color = frost[1 if y < 9 else 2]
                g[x, y, z] = color
            if (x, y0, z) not in g:
                continue
            bank = min(abs(u-10)+abs(z-10)*.28, abs(u-23)+abs(z-27)*.34,
                       abs(u-32)+abs(z-17)*.28, abs(u-18)+abs(z-33)*.4)
            if (bank < 4.2 and seam < 2.6) or z < 1+round(1.9*math.sin(x*.43)):
                for y in range(max(0, y0-3), y0+1):
                    g[x, y, z] = frost[2 if seam < 1.3 else 1 if u < cx else 0]
            elif z < 5 and seam < 3.7-z*.6:
                for y in range(max(0, y0-4), y0+1):
                    g[x, y, z] = frost[1 if y == y0 else 2]
    # Support the small projecting corners where two top ridges meet.
    for x, y, z in sorted(g, reverse=True):
        if z > 23:
            for below in range(z-1, 22, -1):
                if (x, y, below) in g:
                    break
                g[x, y, below] = earth[2]
    return g


def cave_masonry():
    g = {}
    dark, ochre, brick = (131, 82, 24), (148, 98, 41), (172, 123, 57)
    sand, gold, edge = (197, 148, 82), (246, 197, 115), (246, 222, 172)
    # The right end recedes up the passage. Two projecting string courses
    # hold staggered blocks, with a broken crown and softened corners.
    for x in range(28):
        high = min(18, 12+x, 11+(27-x)//2)
        for z in range(high+1):
            y0 = round(x*.27 + .07*z)
            course = (z+2)//8
            joint = (x+3*course)%9
            lip = z in (5, 6, 13, 14)
            bevel = z == high or x in (0, 27)
            reach = 1 if lip else -1 if joint == 0 or bevel else 0
            for y in range(y0-reach, y0+5+reach):
                color = brick if (x+3*course)//9 % 2 else sand
                if joint == 0:
                    color = ochre
                if joint == 1 and y <= y0:
                    color = gold
                if z in (4, 12, 0):
                    color = dark
                if lip:
                    color = gold if z in (6, 14) else sand
                    if y == y0-1 and joint < 3 and z in (6, 14):
                        color = edge
                if z == high:
                    color = gold if y <= y0+2 else sand
                g[x, y, z] = color
    return g


def orange_coil():
    g = {}
    amber = ((255, 115, 0), (255, 148, 24), (255, 180, 41), (255, 213, 65),
             (255, 238, 90), (255, 255, 123), (255, 255, 189))
    for z in range(31):
        dz = abs(z-15)
        radius = math.sqrt(1-(max(0, dz-7)/8.7)**2)
        ridge = min(abs(dz-i) for i in (0, 5, 9, 13))
        for x in range(16):
            u = (x-7.5)/8
            for y in range(8):
                v = (y-3.5)/4
                if u*u+v*v > (radius-.055*ridge)**2:
                    continue
                hot = 6.9 - .34*dz - 4.8*abs(u+.21)**1.4 - .81*ridge
                g[x, y, z] = amber[clamp(round(hot), 0, 6) if ridge < 2 else 0]
    return g


def flood(space, start):
    """Remove all face-connected cells reachable from start."""
    todo = [start]
    space.remove(start)
    while todo:
        x, y, z = todo.pop()
        for cell in ((x+1, y, z), (x-1, y, z), (x, y+1, z),
                     (x, y-1, z), (x, y, z+1), (x, y, z-1)):
            if cell in space:
                space.remove(cell)
                todo.append(cell)


def seal(g):
    # Sampling the turned faces can leave a few detached tips. Keep the
    # connected sculpture and fill pinholes enclosed between overlapping forms.
    spare = set(g)
    flood(spare, min(g, key=lambda p: p[2]))
    assert len(spare) < 5
    for p in spare:
        del g[p]
    bounds = [range(min(axis)-1, max(axis)+2) for axis in zip(*g)]
    air = set(product(*bounds)).difference(g)
    flood(air, tuple(axis.start for axis in bounds))
    fill = next(iter(g.values()))
    for p in air:
        g[p] = fill


def save(name, g):
    # Keep interiors filled. Each coordinate has a single owner even where
    # two forms meet. Crop to the true bounds before calculating placement.
    seal(g)
    lo = tuple(map(min, zip(*g)))
    size = tuple(max(axis)-a+1 for axis, a in zip(zip(*g), lo))
    assert max(size) < 256 and lo[2] == 0
    colors = sorted(set(g.values()))
    index = {color: i+1 for i, color in enumerate(colors)}
    voxels = [(x-lo[0], y-lo[1], z, index[c]) for (x, y, z), c in sorted(g.items())]
    path = f'models/props/rocks/{name}.vox'
    write_vox_list(str(ROOT/path), *size, voxels, colors)
    return path, size[1]


def main():
    # Signature, maker and horizontal displacement of the opaque centre.
    # All opaque boxes extend to the last row of the frame.
    sprites = (
        ('48075e4fd29415bf', rubble_heap, 0),
        ('97cb19a6f5af0e31', snowy_cliff, -1.5),
        ('886ca290158030af', sandstone, 3),
        ('59a0b86c9606c626', cave_masonry, 2),
        ('994dc17c754632d5', orange_coil, 0),
    )
    lines = ['# tools/assets/props/make_field_rocks.py\n']
    for sig, make, x in sprites:
        name = make.__name__
        path, depth = save(name, make())
        solid = ' solid=1' if make is sandstone else ''
        lines.append(f'sprite {sig} model={path} facing=south offset={x:g},0,{-depth/2:g}{solid}\n')
    (ROOT/'packs/world/field_rocks.ini').write_text(''.join(lines))


if __name__ == '__main__':
    main()
