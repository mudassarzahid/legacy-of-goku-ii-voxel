#!/usr/bin/env python3
"""Generate West City record store furniture (area 4/45) at scale 0.5.

Run from the repository root:
  python3 tools/assets/interiors/make_recordstore_furniture.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, h2, write_vox  # noqa: E402

OUT = Path('assets/models/interiors')
WHITE, PAPER, GREY, INK = (247, 247, 247), (222, 222, 222), (165, 165, 165), (38, 38, 40)
RED, BLUE, YELLOW, SAND = (231, 8, 16), (24, 140, 255), (206, 198, 57), (222, 189, 165)
BIRCH, EDGE, SHADE, BACK = (206, 173, 148), (231, 206, 189), (165, 130, 106), (99, 74, 66)
OAK, LIGHT, DARK, LEG = (189, 107, 41), (255, 173, 90), (139, 82, 41), (99, 57, 33)
SPINE = {'W': WHITE, 'K': INK, 'R': RED, 'B': BLUE, 'Y': YELLOW, 'S': SAND}


def save(name, grid):
    write_vox(str(OUT / f'recordstore_{name}.vox'), *grid.done())


def bookcase(name, rows):
    """`rows` from the top: a letter for each record's spine, '.' a gap, '=' sleeves lying."""
    w, d, h = 96, 28, 100
    g = RgbGrid(w, d, h)
    g.box(0, w - 1, d - 2, d - 1, 0, h - 1, BACK)
    for x in (0, w - 3):
        g.box(x, x + 2, 0, d - 1, 0, h - 1, BIRCH)
        g.box(x, x, 0, 0, 0, h - 1, EDGE)
    g.box(0, w - 1, 0, d - 1, h - 4, h - 1, BIRCH)
    g.box(0, w - 1, 0, 0, h - 1, h - 1, EDGE)
    floors = (68, 36, 4)
    for z in floors:
        g.box(0, w - 1, 0, d - 1, z - 4, z - 1, BIRCH)
        g.box(0, w - 1, 0, 0, z - 1, z - 1, EDGE)
        g.box(0, w - 1, 0, 0, z - 4, z - 4, SHADE)
    g.box(0, w - 1, 0, d - 1, 0, 0, SHADE)
    for z, row in zip(floors, rows):
        for i, spine in enumerate(row):
            x = 4 + 4 * i
            if spine in SPINE:
                tall = 22 + int(h2(i, z, 4) * 2)
                front = 4 + int(h2(i, z, 7) * 2.99)
                g.box(x, x + 3, front, d - 4, z, z + tall, SPINE[spine])
                g.box(x + 3, x + 3, front, front, z, z + tall - 1, GREY if spine == 'W' else INK)
                g.box(x, x + 2, front + 2, d - 5, z + tall, z + tall, GREY)
            elif spine == '=':
                for k, colour in enumerate((WHITE, GREY, WHITE, BLUE, WHITE, GREY, BLUE, WHITE)):
                    g.box(x, x + 3, 5 + k % 2, d - 5, z + k, z + k, colour)
    save(f'case_{name}', g)


class Rack:
    """A trough on legs along a side wall, `length` px from its south end, high towards the
    wall; `flip`: the wall is on the east. Cut in two, a model's side being 256 at most."""

    WIDTH, LENGTH, FLOOR, TOP = 24, 176, 9, 22

    def __init__(self, flip):
        self.flip = flip
        self.g = RgbGrid(2 * self.WIDTH, 2 * self.LENGTH, 50)
        w, n, g = 2 * self.WIDTH, 2 * self.LENGTH, self
        floor = 2 * self.FLOOR
        for y in (0, 58, 118, 176, 234, 292, n - 4):
            for x in (2, w - 6):
                g.box(x, x + 3, y, y + 3, 0, floor - 5, LEG)
        g.box(0, w - 1, 0, n - 1, floor - 4, floor - 1, DARK)
        g.box(2, w - 3, 2, n - 3, floor, floor, LIGHT)
        for x, high in ((0, 45), (w - 2, 31)):
            g.box(x, x + 1, 0, n - 1, floor, high, OAK)
            g.box(x, x + 1, 0, n - 1, high, high, LIGHT)
        self.board(self.LENGTH - 1)
        self.board(0)

    def box(self, x0, x1, y0, y1, z0, z1, paint):
        if self.flip:
            x0, x1 = 2 * self.WIDTH - 1 - x1, 2 * self.WIDTH - 1 - x0
        self.g.box(x0, x1, y0, y1, z0, z1, paint)

    def board(self, at):
        """A partition, cut slanting from the wall down to the aisle."""
        w = 2 * self.WIDTH
        for x in range(w):
            high = 45 - round(14 * x / (w - 1))
            self.box(x, x, 2 * at, 2 * at + 1, 2 * self.FLOOR - 4, high - 1, OAK if x % 11 else DARK)
            self.box(x, x, 2 * at, 2 * at + 1, high, high, LIGHT)

    def sleeves(self, north, south, marks=()):
        """Records upright one behind the other, seen on edge; `marks`: {px: colour}."""
        marks = dict(marks)
        for at in range(south, north, 2):
            colour = next((c for px, c in marks.items() if at <= px < at + 2), WHITE)
            tall = 2 * self.TOP - 1 + int(h2(at, 3, 1) * 2)
            self.box(5, 42, 2 * at, 2 * at + 1, 2 * self.FLOOR + 1, tall, colour)
            self.box(9, 38, 2 * at + 2, 2 * at + 3, 2 * self.FLOOR + 1, tall - 3, INK)
            for x in (6, 40):
                self.box(x, x + 1, 2 * at + 2, 2 * at + 3, 2 * self.FLOOR + 1, tall - 2, PAPER)

    def shown(self, at):
        """The front record leans back and shows its disc in the cut of the sleeve."""
        for t in range(27):
            y, z = 2 * at - round(t * .62), 2 * self.TOP - 1 - round(t * .86)
            for x in range(5, 43):
                r = math.hypot(x - 23.5, (t - 15) * 1.05)
                colour = PAPER if t else WHITE
                if r < 13.5:
                    colour = INK if r > 5.5 and int(r) % 4 else (66, 66, 70) if r > 5.5 else WHITE if r > 1.6 else INK
                self.box(x, x, y, y + 1, z, z, colour)

    def note(self, at):
        self.box(18, 29, 2 * at, 2 * at + 23, 2 * self.FLOOR + 1, 2 * self.FLOOR + 1, PAPER)
        for row in range(5):
            self.box(20, 27 - row % 2 * 3, 2 * at + 3 + row * 4, 2 * at + 4 + row * 4, 2 * self.FLOOR + 1, 2 * self.FLOOR + 1, GREY)

    def save(self, name):
        half = self.LENGTH
        for part, y0 in (('south', 0), ('north', half)):
            g = RgbGrid(self.g.sx, half, self.g.sz)
            for z in range(g.sz):
                for y in range(half):
                    for x in range(g.sx):
                        g.set(x, y, z, self.g.get(x, y0 + y, z))
            save(f'rack_{name}_{part}', g)


def racks():
    west = Rack(False)
    west.sleeves(173, 160)
    west.shown(158)
    west.sleeves(144, 138, {142: BLUE, 139: BLUE})
    west.shown(136)
    west.board(127)
    west.sleeves(114, 105)
    west.shown(104)
    west.board(97)
    west.sleeves(90, 41, {76: YELLOW, 57: RED, 42: YELLOW})
    west.shown(40)
    west.board(32)
    west.sleeves(26, 10, {12: YELLOW})
    west.shown(9)
    west.save('west')
    east = Rack(True)
    east.sleeves(173, 127, {154: BLUE, 149: SAND, 130: RED})
    east.shown(125)
    east.board(97)
    east.sleeves(92, 75, {90: BLUE, 83: BLUE, 78: SAND})
    east.shown(74)
    east.board(64)
    east.sleeves(59, 42, {51: YELLOW, 44: RED})
    east.shown(41)
    east.board(32)
    east.note(12)
    east.save('east')


def island():
    """Two tiers of upright records, faces to the sides, the back one higher."""
    w, d = 128, 56
    g = RgbGrid(w, d, 54)
    for x in (0, 62, w - 4):
        for y in (0, d - 4):
            g.box(x, x + 3, y, y + 3, 0, 14, LEG)
    for y0, y1, floor, front in ((0, 27, 16, 30), (28, d - 1, 24, 38)):
        g.box(0, w - 1, y0, y1, floor - 4, floor - 1, DARK)
        g.box(2, w - 3, y0 + 2, y1, floor, floor, LIGHT)
        g.box(0, w - 1, y0, y0 + 1, floor - 4, front, DARK if y0 == 0 else OAK)
        g.box(0, w - 1, y0, y0 + 1, front, front, LIGHT)
        for x in (0, 63, w - 2):
            g.box(x, x + 1, y0, y1, floor, front + 6, OAK)
            g.box(x, x + 1, y0, y1, front + 6, front + 6, LIGHT)
    g.box(0, w - 1, d - 2, d - 1, 20, 50, OAK)
    g.box(0, w - 1, d - 2, d - 1, 50, 50, LIGHT)
    for x in (8, 70):
        g.box(x, x + 9, 0, 0, 20, 25, WHITE)
        g.box(x + 2, x + 7, 0, 0, 22, 22, GREY)

    def upright(x, y0, y1, floor, high, colour):
        g.box(x, x + 1, y0, y1, floor + 1, high, colour)
        g.box(x + 2, x + 3, y0 + 2, y1 - 2, floor + 1, high - 3, INK)
        g.box(x + 2, x + 3, y0, y0 + 1, floor + 1, high - 1, PAPER)
        g.box(x + 2, x + 3, y1 - 1, y1, floor + 1, high - 1, PAPER)

    def leaning(x, y0, floor, high):
        for t in range(high - floor - 1):
            for y in range(24):
                r = math.hypot(y - 11.5, t - 11)
                c = INK if 3 < r < 10 and int(r) % 4 else WHITE if r < 3 else PAPER
                g.box(x + round(t * -.45) + 12, x + round(t * -.45) + 13, y0 + y, y0 + y, floor + 1 + t, floor + 1 + t, c)

    low = 'BWWRWWWRWWW'
    for i, c in enumerate(low):
        upright(3 + 4 * i, 5, 25, 16, 42, SPINE[c])
    leaning(48, 4, 16, 40)
    for i in range(2):
        upright(66 + 4 * i, 5, 25, 16, 42, WHITE)
    leaning(74, 4, 16, 40)
    for i in range(11):
        upright(17 + 4 * i, 31, 51, 24, 49 + int(h2(i, 2, 5) * 2), RED if i == 6 else WHITE)
    for i in range(14):
        upright(67 + 4 * i, 31, 51, 24, 49 + int(h2(i, 9, 5) * 2), YELLOW if i == 6 else WHITE)
    save('island', g)


def parcels():
    g = RgbGrid(64, 32, 64)
    card, light, dark, tape = (198, 164, 138), (214, 181, 156), (148, 115, 95), (231, 222, 41)
    for x0, w, d, h in ((0, 32, 24, 64), (32, 32, 24, 32)):
        g.box(x0, x0 + w - 1, 0, d - 1, 0, h - 1, card)
        g.box(x0, x0 + w - 1, 0, d - 1, h - 1, h - 1, light)
        g.box(x0 + w // 2 - 3, x0 + w // 2 + 2, 0, d - 1, h - 1, h - 1, (222, 197, 173))
        g.box(x0 + w // 2 - 3, x0 + w // 2 + 2, 0, 0, h - 12, h - 1, (222, 197, 173))
        for z in range(h):
            for x in (x0, x0 + w - 1):
                g.set(x, 0, z, dark)
        g.box(x0, x0 + w - 1, 0, 0, 0, 0, dark)
        g.box(x0 + w - 11, x0 + w - 5, 4, 10, h - 1, h - 1, tape)
        g.box(x0 + w - 9, x0 + w - 5, 5, 9, h - 1, h - 1, (231, 255, 247))
    for z, words in ((38, (6, 10, 5)), (34, (8, 5, 8)), (28, (5, 12, 3))):
        x = 4
        for word in words:
            g.box(x, x + word - 2, 0, 0, z, z + 1, dark)
            x += word
    save('parcels', g)


def disc(g, cx, cy, r, z0, z1, paint):
    for x in range(math.floor(cx - r), math.ceil(cx + r) + 1):
        for y in range(math.floor(cy - r), math.ceil(cy + r) + 1):
            away = math.hypot(x - cx, y - cy)
            if away <= r:
                g.box(x, x, y, y, z0, z1, paint(away) if callable(paint) else paint)


def counter():
    """An L: the bar before the bookcases and an arm along the east, three records on it."""
    w, d, top = 256, 240, 32
    front, seam, line = (132, 107, 82), (107, 82, 66), (222, 197, 181)
    g = RgbGrid(w, d, top + 60)
    bar, arm = (0, w - 1, d - 64, d - 1), (w - 64, w - 1, 0, d - 1)
    for x0, x1, y0, y1 in (bar, arm):
        g.box(x0 + 2, x1 - 2, y0 + 3, y1 - 2, 0, top - 5, front)
        g.box(x0 + 2, x1 - 2, y0 + 3, y1 - 2, top - 14, top - 13, seam)
        g.box(x0 + 2, x1 - 2, y0 + 3, y1 - 2, 0, 1, seam)
        g.box(x0, x1, y0, y1, top - 4, top - 1, lambda x, y, z: BIRCH if z == top - 1 else SHADE)
    for x in range(w):
        for y in range(d):
            inside = [min(x - a, b - x, y - c, e - y) for a, b, c, e in (bar, arm)]
            if max(inside) in (6, 7):
                g.set(x, y, top - 1, line)
    for y in (140, 92, 44):
        record(g, w - 32, y, top)
    plant(g, 31, d - 44, top)
    for i in range(8):  # a brass bell
        disc(g, 70, d - 46, (7, 7, 6, 6, 5, 4, 2, 1)[i], top + i, top + i, (231, 165, 74) if i % 3 else (255, 222, 132))
    g.box(112, 127, d - 47, d - 46, top, top + 9, WHITE)  # a folded card
    g.box(114, 124, d - 48, d - 48, top + 5, top + 6, GREY)
    g.box(114, 121, d - 48, d - 48, top + 2, top + 3, GREY)
    register(g, 144, d - 48, top)
    save('counter', g)


def record(g, cx, cy, z):
    def groove(r):
        return INK if r < 1.6 else WHITE if r < 5 else INK if r < 7 or int(r / 1.5) % 3 else (74, 74, 78)
    disc(g, cx, cy, 20, z, z, groove)


def register(g, x, y, z):
    """The till: a keyboard sloping to the south, a small lit display standing on its top."""
    pale, side, dark = (231, 231, 231), (198, 198, 198), (148, 148, 152)
    g.box(x, x + 31, y, y + 30, z, z + 5, side)
    g.box(x, x + 31, y, y, z + 1, z + 4, dark)
    for j in range(31):
        g.box(x, x + 31, y + j, y + j, z + 6, z + 8 + (j // 2 if j < 18 else 14), pale)
    for row in range(4):
        for key in range(6):
            g.box(x + 3 + key * 4, x + 5 + key * 4, y + 3 + row * 4, y + 4 + row * 4, z + 10 + row * 2, z + 11 + row * 2, dark if key % 5 else WHITE)
    g.box(x + 18, x + 27, y + 22, y + 24, z + 22, z + 23, side)
    g.box(x + 16, x + 29, y + 21, y + 24, z + 24, z + 32, WHITE)
    g.box(x + 16, x + 29, y + 25, y + 25, z + 25, z + 31, side)
    g.box(x + 18, x + 27, y + 21, y + 21, z + 26, z + 31, INK)
    lime, green = (206, 255, 107), (107, 165, 41)
    for k, rows in enumerate(((green, (255, 33, 49)), (lime, green), (green, green), (green, green))):
        for up, colour in enumerate(reversed(rows)):
            g.box(x + 19 + 2 * k, x + 20 + 2 * k, y + 20, y + 20, z + 27 + 2 * up, z + 28 + 2 * up, colour)


def plant(g, cx, cy, z):
    rose, deep, pale = (222, 0, 107), (148, 0, 66), (255, 74, 148)
    for i in range(27):
        r = 10 + 7.5 * math.sin(math.pi * (i + 3) / 30)
        disc(g, cx, cy, r, z + i, z + i, lambda away, i=i: pale if h2(int(away * 3), i, 2) > .82 else deep if h2(int(away * 2), i, 5) > .74 else rose)
    greens = ((0, 74, 8), (0, 123, 16), (0, 173, 24), (41, 214, 49))
    for blade in range(26):
        turn, reach, lift = blade * 2.4, 15 + 13 * h2(blade, 1, 3), 12 + 15 * h2(blade, 2, 3)
        for t in range(34):
            u = t / 33
            x = cx + math.cos(turn) * (4 + reach * u)
            y = cy + math.sin(turn) * (4 + reach * u) * .8
            up = z + 25 + lift * math.sin(u * 2.5)
            wide = 1 if u < .75 else 0
            g.box(round(x) - wide, round(x) + wide, round(y), round(y) + wide, round(up), round(up) + 1, greens[(blade + t // 9) % 4])


def jukebox(step):
    """A walnut arch round tubes of light, a record behind the window, cards, keys and the grille. In
    the tubes at its sides, green, red and blue, bubbles rise: `step` of 4."""
    w, d, h = 64, 30, 88
    wood, dark, sheen = (132, 74, 24), (90, 49, 16), (189, 115, 57)
    chrome, steel, black = (231, 231, 239), (156, 156, 165), (24, 24, 28)
    red, rose, gold, straw = (239, 16, 24), (255, 115, 107), (255, 206, 74), (255, 239, 132)
    amber, glow = (247, 140, 24), (255, 181, 57)
    tubes = {'green': ((24, 222, 41), (165, 255, 148)), 'red': ((231, 24, 41), (255, 156, 156)), 'blue': ((24, 107, 214), (132, 206, 255))}
    lights = {red, rose, gold, straw, amber, glow, *(c for pair in tubes.values() for c in pair)}
    g = RgbGrid(w, d, h, glow=lights)
    cx, spring = 31.5, 54

    def arch(x, z):
        return math.hypot(x - cx, z - spring) if z > spring else abs(x - cx)

    # The body, a barrel of walnut staves behind everything.
    for z in range(8, h):
        for x in range(w):
            r = arch(x, z)
            if r > 31.8:
                continue
            a = math.atan2(z - spring, x - cx) if z > spring else 0
            grain = h2(int(a * 26) + 40, z // 9 if z <= spring else 0, 3)
            colour = dark if grain > .74 else sheen if grain < .2 and x < cx else wood
            bevel = 2 if r > 30.4 else 0
            g.box(x, x, 9 + bevel, d - 1, z, z, colour)
    g.box(4, 59, 10, d - 2, 2, 8, black)

    def bow(radius, thick, front, paint):
        """A tube of light bent along the arch, down to the shoulders."""
        for z in range(spring - 1, h):
            for x in range(w):
                r = math.hypot(x - cx, z - spring) if z >= spring else abs(x - cx)
                off = (r - radius) / thick
                if abs(off) < 1:
                    out = int(round(thick * math.sqrt(1 - off * off)))
                    a = math.atan2(max(0, z - spring), x - cx)
                    g.box(x, x, front - out, 11, z, z, paint(a, off))

    bow(26.5, 3.6, 9, lambda a, off: rose if (int(a * 16 + step * .5) % 4 == 0 and off < .4) else red)
    bow(20.0, 2.8, 9, lambda a, off: straw if off < -.1 else gold)
    # The keystone, held by chrome claws.
    g.box(26, 37, 4, 11, h - 14, h - 3, red)
    g.box(28, 35, 3, 3, h - 12, h - 5, lambda x, y, z: rose if x + z < h + 20 else red)
    for x0, x1 in ((23, 25), (38, 40)):
        g.box(x0, x1, 3, 11, h - 15, h - 6, chrome)
        g.box(x0, x1, 3, 11, h - 11, h - 10, steel)
    # The window: a rack of records, one of them on the plate under the arm.
    for z in range(spring + 1, spring + 18):
        for x in range(14, 50):
            if math.hypot(x - cx, z - spring) < 16.6:
                g.erase(x, x, 0, 12, z, z)
                g.set(x, 13, z, black)
                if z < spring + 13 and 17 <= x <= 32 and x % 3 != 2:
                    g.box(x, x, 11, 12, z, z, (66, 66, 74) if x % 3 else steel)
                r = math.hypot(x - 39, (z - spring - 6) * 1.6)
                if r < 8:
                    g.box(x, x, 10, 11, z, z, red if r < 3 else (181, 0, 16) if (int(r) + step) % 3 == 0 else (99, 8, 16))
    for k in range(9):
        g.box(44 - k // 2, 45 - k // 2, 9, 9, spring + 15 - k, spring + 15 - k, chrome)
    # The title cards in two chrome frames, and the shelf over them.
    g.box(14, 49, 6, 11, spring - 1, spring, amber)
    g.box(14, 49, 7, 12, 42, 53, dark)
    for x0 in (16, 34):
        g.box(x0, x0 + 13, 5, 8, 43, 52, steel)
        g.box(x0 + 1, x0 + 12, 5, 5, 44, 51, lambda x, y, z: (165, 74, 8) if z in (46, 49) and x % 5 else amber)
        g.box(x0, x0 + 13, 5, 5, 47, 47, (107, 66, 24))
    # The keys on their chrome sill.
    g.box(16, 47, 3, 10, 36, 40, chrome)
    g.box(16, 47, 2, 3, 36, 36, steel)
    for x in range(18, 46, 3):
        g.box(x, x + 1, 2, 3, 38, 39, red if (x // 3 + step) % 5 == 0 else WHITE)
    g.box(26, 37, 2, 2, 40, 40, amber)
    # The grille: light behind chrome bars, a ring of it brighter.
    for z in range(9, 36):
        for x in range(15, 49):
            r = math.hypot((x - cx) / 16.4, (z - 24) / 13.6)
            if r < 1.06:
                g.erase(x, x, 0, 9, z, z)
                g.box(x, x, 8, 10, z, z, dark if r > 1 else gold if r > .82 else straw if r > .64 else glow if (x + z) % 2 else amber)
    for k, x in enumerate(range(21, 44, 5)):
        for z in range(12, 36):
            if math.hypot((x + .5 - cx) / 16.4, (z - 24) / 13.6) < .9:
                g.box(x, x + 1, 5, 7, z, z, chrome if k % 2 else steel)
                g.set(x + 1, 5, z, (140, 82, 41))
    # Three tubes stand at either side between gold rings, on walnut feet.
    for side in (0, 1):
        for n, name in enumerate(('green', 'red', 'blue')):
            base, bubble = tubes[name]
            centre = 3.0 + 4.1 * n
            for z in range(20, 43):
                for x in range(int(centre) - 2, int(centre) + 4):
                    off = (x + .5 - centre - .5) / 2.3
                    if abs(off) >= 1:
                        continue
                    out = int(round(2.6 * math.sqrt(1 - off * off)))
                    rise = (z - 3 * step - 4 * n) % 12
                    round_bubble = (rise == 5 and abs(off) < .3) or (rise in (4, 6) and abs(off) < .75) or rise == 11
                    at = w - 1 - x if side else x
                    g.box(at, at, 7 - out, 12, z, z, bubble if round_bubble else base)
        x0, x1 = (w - 14, w - 1) if side else (0, 13)
        for z0, z1 in ((18, 19), (43, 44)):
            g.box(x0, x1, 3, 13, z0, z1, straw if z1 > 40 else gold)
        for k in range(3):  # chrome cuffs with a red band between
            g.box(x0, x1, 4, 14, 45 + 4 * k, 46 + 4 * k, chrome)
            g.box(x0 + 1, x1 - 1, 5, 14, 47 + 4 * k, 48 + 4 * k, red if k < 2 else steel)
        g.box(x0 + 1, x1 - 1, 5, 22, 9, 17, lambda x, y, z: dark if (x * 5 + z) % 7 == 0 else wood)
        g.box(x0, x1, 4, 22, 7, 8, gold)
        g.box(x0 + 2, x1 - 2, 6, 20, 0, 6, lambda x, y, z: chrome if x % 4 == 1 else steel)
    return g


if __name__ == '__main__':
    counter()
    for frame in range(4):
        save(f'jukebox_{frame}' if frame else 'jukebox', jukebox(frame))
    bookcase('west', ('KWWKRKWWB..===..===.'[:12] + '====..', 'WWWBWWKWKWWBWWKRK..', 'WKWWKWKWWWWWWWWWWBWWKW'))
    bookcase('middle', ('KWWWWWWWKRKWWBWWWWW..', 'KWWWBWWWWWWWKWKWKRKWKW', 'KWWWWWWWKRKWWBWWWWW..'))
    bookcase('east', ('KWWWWWWWKWKWKWKWWB...', 'KWWWWWWBWWWBWWKWK....', 'KWWKRK..WWWWWWWW....'))
    racks()
    island()
    parcels()
