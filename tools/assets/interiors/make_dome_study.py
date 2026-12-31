#!/usr/bin/env python3
"""Generate West City dome-house study furniture and alcove stairs at scale 0.5.

The stairs match the flight down in make_dome_house_furniture.py.

Run from the repository root:
  python3 tools/assets/interiors/make_dome_study.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, h2, write_vox  # noqa: E402

OUT = Path('assets/models/interiors')
INK, COAL, SLATE = (12, 12, 14), (41, 41, 44), (99, 99, 104)
ASH, SILVER, WHITE = (148, 148, 153), (206, 206, 210), (247, 247, 247)


def save(name, grid):
    write_vox(str(OUT / f'dome_{name}.vox'), *grid.done())


def disc(g, cx, cy, r, z0, z1, color, squash=1.0):
    for x in range(math.floor(cx - r), math.ceil(cx + r) + 1):
        for y in range(math.floor(cy - r), math.ceil(cy + r) + 1):
            if math.hypot(x - cx, (y - cy) / squash) <= r:
                g.box(x, x, y, y, z0, z1, color)


def desk():
    w, d, top = 80, 120, 28
    birch, line, edge, leg = (206, 173, 148), (231, 206, 189), (132, 107, 82), (99, 74, 66)
    g = RgbGrid(w, d, top + 34, glow=((255, 255, 214), (255, 247, 173)))
    for x in (3, w - 9):
        for y in (3, d - 9):
            g.box(x, x + 5, y, y + 5, 0, top - 7, leg)
            g.box(x + 1, x + 4, y - 1, y - 1, 2, top - 8, edge)
    g.box(4, w - 5, 4, 5, top - 11, top - 7, edge)
    g.box(4, w - 5, d - 6, d - 5, top - 11, top - 7, edge)
    for x in (4, w - 6):
        g.box(x, x + 1, 4, d - 5, top - 11, top - 7, edge)
    g.box(0, w - 1, 0, d - 1, top - 6, top - 1, lambda x, y, z: edge if z < top - 1 or x > w - 3 else birch)
    for x in range(w):
        for y in range(d):
            inset = min(x, w - 1 - x, y, d - 1 - y)
            if inset in (6, 7):
                g.set(x, y, top - 1, line)
            elif inset > 7 and h2(x // 9, y // 2, 3) > .93:
                g.set(x, y, top - 1, (198, 164, 138))
    lamp(g, 26, d - 27, top)
    mug(g, 54, d - 45, top)
    typewriter(g, 16, d - 82, top)
    pens(g, 22, 15, top)
    save('study_desk', g)


def lamp(g, x, y, z):
    """A gooseneck lamp, its flex running off to the wall."""
    disc(g, x, y, 7, z, z + 1, SLATE)
    disc(g, x, y, 6, z + 2, z + 3, ASH)
    disc(g, x - 1, y + 1, 3, z + 4, z + 4, SILVER)
    for i in range(20):
        g.box(x, x + 1, y + 2, y + 3, z + 4 + i, z + 4 + i, ASH if i % 4 else SLATE)
    for i in range(17):
        a = math.pi * i / 16
        cx, cz = x + 9 - round(8.5 * math.cos(a)), z + 23 + round(5 * math.sin(a))
        g.box(cx, cx + 1, y + 2, y + 3, cz, cz + 1, ASH)
    for i in range(9):  # the shade opens to the south-east, down on the desk
        disc(g, x + 18 + i // 3, y + 2 - i // 3, 3 + i * .55, z + 22 - i, z + 22 - i, SILVER if i < 7 else WHITE)
    disc(g, x + 21, y - 1, 5, z + 13, z + 14, (255, 255, 214))
    disc(g, x + 21, y - 1, 3, z + 12, z + 12, (255, 247, 173))
    for i in range(x - 6):
        g.box(x - 7 - i, x - 7 - i, y + round(2 * math.sin(i / 3)), y + 1 + round(2 * math.sin(i / 3)), z, z, INK)


def mug(g, x, y, z):
    violet, light, dark = (181, 115, 255), (214, 181, 255), (115, 0, 255)
    for i in range(10):
        disc(g, x, y, 5, z + i, z + i, light if i == 9 else violet)
        if i > 1:
            disc(g, x, y, 3.4, z + i, z + i, None if i > 7 else (90, 57, 41))
    for i, reach in ((2, 7), (3, 8), (4, 8), (5, 8), (6, 7)):
        g.box(x + reach, x + reach, y - 1, y, z + i, z + i, dark)
    g.box(x + 5, x + 7, y - 1, y, z + 2, z + 2, dark)
    g.box(x + 5, x + 7, y - 1, y, z + 7, z + 7, dark)


def typewriter(g, x, y, z):
    """In its open black case: keys to the south, the carriage and a sheet at the back."""
    g.box(x, x + 31, y, y + 31, z, z + 2, COAL)
    for a, b, c, e in ((x, x + 31, y, y), (x, x + 31, y + 31, y + 31), (x, x, y, y + 31), (x + 31, x + 31, y, y + 31)):
        g.box(a, b, c, e, z, z + 4, INK)
    for j in range(24):  # the body steps down towards the keys
        half, height = 9 + min(4, j // 3), 10 if j > 13 else 5 + j // 3
        g.box(x + 16 - half, x + 15 + half, y + 4 + j, y + 4 + j, z + 3, z + height, SILVER)
    g.box(x + 6, x + 25, y + 2, y + 3, z + 3, z + 4, WHITE)
    for row in range(4):
        for key in range(8):
            kx, ky = x + 6 + key * 2 + (row % 2) + key // 4, y + 6 + row * 3
            g.box(kx, kx, ky, ky + 1, z + 6 + row, z + 7 + row, SLATE)
    g.box(x + 3, x + 28, y + 23, y + 26, z + 10, z + 13, ASH)
    for end in (x + 1, x + 29):
        g.box(end, end + 1, y + 23, y + 26, z + 10, z + 13, INK)
    g.box(x + 10, x + 21, y + 25, y + 25, z + 13, z + 23, WHITE)
    for line in range(3):
        g.box(x + 12, x + 19 - line % 2 * 3, y + 24, y + 24, z + 15 + line * 2, z + 15 + line * 2, ASH)


def pens(g, x, y, z):
    for i in range(11):
        disc(g, x, y, 4.4, z + i, z + i, SLATE if i % 5 else ASH)
        if i > 2:
            disc(g, x, y, 2.8, z + i, z + i, None)
    for dx, dy, high, color in ((-2, 1, 17, (222, 8, 16)), (1, 1, 16, (16, 24, 222)), (0, -2, 15, COAL)):
        g.box(x + dx, x + dx + 1, y + dy, y + dy + 1, z + 3, z + high, color)
        g.box(x + dx, x + dx + 1, y + dy, y + dy + 1, z + high - 2, z + high, WHITE if color is COAL else color)


def chair():
    """Green upholstery on a metal frame, a wooden back."""
    g = RgbGrid(32, 24, 40)
    greens = ((0, 115, 0), (0, 148, 0), (0, 189, 0), (0, 222, 8))
    wood, shade = (205, 131, 82), (139, 82, 41)

    def cloth(x, y, z):
        return greens[1 + int(h2(x // 2 + z, y // 2, 5) * 2.99)]

    for x in (2, 27):
        for y in (1, 21):
            g.box(x, x + 1, y, y + 1, 0, 13, SLATE)
    g.box(3, 28, 2, 2, 4, 5, SLATE)
    g.box(3, 28, 21, 21, 4, 5, SLATE)
    g.box(0, 28, 0, 23, 13, 14, shade)
    g.box(0, 27, 0, 23, 15, 19, cloth)
    g.box(1, 25, 1, 22, 20, 20, cloth)
    for x, y in ((0, 0), (0, 23)):
        g.erase(x, x, y, y, 15, 20)
    for z in range(14, 39):  # the back leans a little
        lean = (z - 14) // 9
        inset = max(0, z - 36)
        g.box(28 + lean, 29 + lean, inset, 23 - inset, z, z, wood if z > 20 else shade)
        if z > 19:
            pad = 2 if 23 < z < 35 else 1
            g.box(28 + lean - pad, 27 + lean, 2 + inset, 21 - inset, z, z, cloth)
    turned = RgbGrid(24, 32, 40)  # built facing west; a model's front is its south side
    for x in range(32):
        for y in range(24):
            for z in range(40):
                turned.set(y, x, z, g.get(x, y, z))
    save('study_chair', turned)


def basket():
    g = RgbGrid(32, 20, 25)
    tan, rim, dark, slit = (206, 173, 148), (226, 197, 174), (164, 131, 106), (90, 66, 57)
    for z in range(25):
        half, deep = 8.5 + z * .27, 5.5 + z * .16
        for x in range(32):
            for y in range(20):
                u, v = abs(x - 15.5), abs(y - 9.5)
                if u > half or v > deep or u + v > half + deep - 2:
                    continue
                shell = u > half - 1.6 or v > deep - 1.6 or u + v > half + deep - 4
                if z < 2 or shell:
                    rib = x % 4 == 1 and v > deep - 1.6
                    g.set(x, y, z, rim if z > 22 else dark if rib or z == 21 else tan)
                elif z < 15:
                    g.set(x, y, z, slit)
    for x, y, z, c in ((11, 8, 15, WHITE), (17, 11, 16, SILVER), (20, 7, 15, WHITE)):  # crumpled sheets
        for i in range(-3, 4):
            for j in range(-2, 3):
                for k in range(-2, 3):
                    if i * i / 9 + j * j / 5 + k * k / 5 < 1 and h2(i + k, j, x) < .9:
                        g.set(x + i, y + j, z + k, c if (i + j + k) % 3 else SILVER)
    save('study_basket', g)


def dresser():
    """Two tiers of drawers to the south; to the west two stand open, clothes over their edge."""
    d, high, body = 96, 64, 16
    g = RgbGrid(body + 32, d, high + 20)
    oak, light, mid, deep, hole = (197, 123, 74), (222, 156, 104), (139, 82, 41), (99, 57, 33), INK
    g.box(body, body + 31, 0, d - 1, 0, high - 1, mid)
    g.box(body, body + 31, 0, d - 1, high - 2, high - 1, oak)
    for x in range(32):
        for y in range(d):
            inset = min(x, 31 - x, y, d - 1 - y)
            if inset in (2, 3):
                g.set(body + x, y, high - 1, mid)
            elif inset > 3 and h2(x // 2, y // 14, 9) > .8:
                g.set(body + x, y, high - 1, (189, 115, 66))
    shades = (oak, light, mid, deep, hole)
    fronts(32, high, lambda u, z, c: g.set(body + u, 0, z, c), shades)
    for half in (0, d // 2):
        fronts(d // 2, high, lambda u, z, c, half=half: g.set(body, half + u, z, c), shades)
    for north, folds in ((d - 6, ((165, 0, 66), (222, 8, 99), (115, 0, 49))), (d - 54, ((33, 82, 222), (74, 165, 255), (115, 41, 255)))):
        south = north - 36
        g.box(0, body, south, north, 32, 34, deep)
        for y in (south, north):
            g.box(0, body, y, y + 1, 34, 44, mid)
        g.box(0, 1, south, north + 1, 32, 45, oak)
        g.box(0, 0, south + 14, south + 22, 38, 40, hole)
        for x in range(2, body):
            for y in range(south + 2, north):
                height = 43 + round(2.2 * math.sin(y * .45 + x * .2) + 1.4 * math.sin(x * .8))
                pick = folds[int(h2(x // 3, y // 4, 6) * 2.99)]
                g.box(x, x, y, y, 35, height, pick)
    z = high  # what stands on it: a blue jar and a grey one with brushes
    for i in range(14):
        disc(g, body + 9, 15, 4.5 if 1 < i < 10 else 3.4, z + i, z + i, (33, 115, 231) if i % 6 else (82, 173, 255))
    disc(g, body + 9, 15, 2, z + 13, z + 13, INK)
    for i in range(12):
        disc(g, body + 18, 10, 4.2, z + i, z + i, ASH if i in (4, 11) else SLATE)
    disc(g, body + 18, 10, 2.8, z + 10, z + 11, COAL)
    for dx, dy, c in ((-1, 1, (189, 123, 255)), (1, 0, (24, 173, 165)), (0, -2, SILVER)):
        g.box(body + 18 + dx, body + 18 + dx, 10 + dy, 10 + dy, z + 10, z + 18, c)
    save('study_dresser', g)


def fronts(width, high, put, shades):
    """Two drawer fronts, one over the other, in nested frames as the art has them."""
    oak, light, mid, deep, hole = shades
    tier = high // 2
    for k in range(2):
        for u in range(width):
            for z in range(tier):
                inset = min(u, width - 1 - u, z, tier - 1 - z)
                c = deep if inset < 3 else mid if inset < 6 else oak if inset < 8 else mid
                if inset in (6, 7) and z > tier // 2:
                    c = light
                pull = abs(u - width / 2 + .5) < 5 and abs(z - tier // 2) < 3
                put(u, k * tier + z, hole if pull else c)
                if inset == 0:
                    put(u, k * tier + z, (74, 41, 24))



def tread(g, x0, y0, height):
    """Two bordered diamonds, each spanning sixteen game pixels."""
    from make_westcity_house_furniture import streak

    oak, edge, light = (131, 106, 82), (98, 74, 65), (164, 131, 106)
    for x in range(16):
        for y in range(64):
            row = (63-y)%32
            distance = abs(x-abs(row-15.5))
            c = streak(oak, y, x)
            if x in (9, 10) and row in (3, 4, 25, 26):
                c = light
            if distance < 1.1:
                c = light if row < 16 else edge
            if row in (0, 31) or x in (0, 15):
                c = (54, 35, 29) if x == 15 else edge
            g.box(x0+x, x0+x, y0+y, y0+y, height-4, height-1,
                  lambda u, v, z: c if z == height-1 else light if z == height-2 else edge)


def stairs_up():
    """The three walking surfaces end at 2, 9 and 17 pixels."""
    from make_westcity_house_furniture import streak

    g = RgbGrid(48, 64, 36)
    for step, height in enumerate((4, 18, 34)):
        x0 = 16*step
        tread(g, x0, 0, height)
        if not step:
            continue
        low = 4 if step == 1 else 18
        g.box(x0+1, x0+15, 2, 61, 0, height-5, INK)
        g.box(x0, x0+1, 2, 61, low, height-5, lambda x, y, z: streak((93, 67, 55), y, z))
        if step == 2:
            for y in range(3, 61):
                for z in range(height-4):
                    if y%16 < 2 or z in (2, 15, 28) or (y+z)%16 < 2:
                        g.set(47, y, z, (49, 45, 43))
                    else:
                        g.set(47, y, z, None)
        for y in (0, 62):
            for x in range(16):
                for z in range(height-4):
                    if x in (0, 15) or z < 2 or (x+z)%16 < 2 or (x-z)%16 < 2:
                        g.box(x0+x, x0+x, y, y+1, z, z, (58, 55, 55))
    save('stairs_up', g)


if __name__ == '__main__':
    desk()
    chair()
    basket()
    dresser()
    stairs_up()
