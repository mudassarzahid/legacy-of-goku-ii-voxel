#!/usr/bin/env python3
"""Generate sprite door models bound in assets/packs/world/doors.ini at scale 0.5.

Run from the repository root:
  python3 tools/assets/props/make_doors.py
"""

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, h2, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets'
FOLDER = Path('models/props/doors')


def colors(s):
    return [tuple(bytes.fromhex(c)) for c in s.split()]


WHITE, PEARL, SILVER, NICKEL, IRON, LEAD, INK = colors('ffffff dedede c5c5c5 949494 737373 5a5a5a 202041')
END, NOTCH, RUST, CEDAR, CUT = colors('6a3110 834118 9c4a20 b46239 cd8362')
UMBER, OAK, HONEY, AMBER, GOLD, LEMON = colors('835218 a46a31 c59452 ff9418 ffb429 ffd541')


def arch(x, width, rise):
    u = 2*x/width - 1
    return rise*(1 - math.sqrt(max(0, 1-u*u)))


def inset(x, t, left, top, right, bottom):
    return min(x-left, right-x, t-top, bottom-t)


class Door:
    def __init__(self, w, h, depth=5):
        self.w, self.h = w, h
        self.grid = RgbGrid(2*w, 2*depth, 2*h)

    def points(self):
        for i in range(self.grid.sx):
            for j in range(self.grid.sz):
                yield i/2+.25, j/2+.25

    def bar(self, x, t, w, h, front, rear, color):
        self.grid.box(round(2*x), round(2*(x+w))-1, round(2*front), round(2*rear)-1,
                      round(2*(self.h-t-h)), round(2*(self.h-t))-1, color)

    def stock(self, x, t, front, color, body=None, back=None):
        """One solid half-pixel square of stock with an independent finish on each face."""
        i, j, k = int(2*x), round(2*front), self.grid.sz-1-int(2*t)
        self.grid.box(i, i, j, self.grid.sy-1, k, k, body or color)
        self.grid.set(i, j, k, color)
        if back:
            self.grid.set(i, self.grid.sy-1, k, back)

    def boss(self, x, t, radius, front, base, shades):
        """Turn a domed fastener or knob on the axis normal to the door."""
        dark, mid, light = shades
        n = math.ceil(radius*2)
        for i in range(-n, n):
            for j in range(-n, n):
                u, v = (i+.5)/(2*radius), (j+.5)/(2*radius)
                r = u*u+v*v
                if r > 1:
                    continue
                y = min(base-.5, base-round(2*(base-front)*math.sqrt(1-r))/2)
                color = light if u+v < -.35 else dark if u+v > .45 else mid
                self.bar(x+i/2, t+j/2, .5, .5, y, base, color)

    def knob(self, x, t, shade):
        # A flush collar bridges the groove when the spindle falls on
        # a plank joint. Seat the knob on the collar's flat front.
        self.bar(x-1.5, t-.5, 3, 2, 1.5, 3, shade)
        self.bar(x-1, t-1, 2, 3, 1.5, 3, shade)
        self.boss(x, t, 1.35, 0, 2, (SILVER, SILVER, WHITE))

    def pull(self, x, t, h, shades, base=3):
        dark, mid, light = shades
        for dy in (0, h-1):
            self.bar(x-1, t+dy, 2, 1, .5, base, dark)
        self.bar(x-1, t+.5, 2, h-1, .5, 1.5, mid)
        self.bar(x-.5, t+.5, 1, h-1, 0, .5, mid)
        self.bar(x-.5, t+.5, .5, h-1.5, 0, .5, light)
        self.bar(x-1, t+1, 2, .5, 0, 1, light)


def planks(arched=False, sign=False, green=False):
    d = Door(22, 36) if arched else Door(24, 32)
    groove, wood, edge = colors('9c9c00 7bbd41 6a6a00') if green else (NOTCH, CEDAR, NOTCH)
    for x, t in d.points():
        top = arch(x, d.w, 6.5) if arched else 0
        if t < top:
            continue
        joint = int(x + (1 if arched else 0)) % 4 == 0
        rim = t < top+1 or x < 1 or (not green and t > d.h-1)
        color = edge if x < 1 else groove if joint or rim else wood
        d.stock(x, t, 2.5 if joint or rim else 2, color, wood, color)
    if green:
        for t in (7, 23):
            d.bar(22, t, 2, 3, 1, 3, END)
            d.bar(22, t, 2, 2, .5, 2, colors('946229')[0])
            d.bar(22, t, .5, 2, .5, 1, CUT)
    else:
        for t in (d.h-26, d.h-10):
            d.bar(0, t, d.w, 5, 1.5, 3, NOTCH)
            d.bar(0, t, d.w, 4, 1, 2, RUST)
            d.bar(.5, t+1, d.w-1, 3, .5, 1.5, CEDAR)
            d.bar(1, t+1, d.w-1.5, 2, .5, 1, CUT)
            for x in (2, d.w-2):
                d.boss(x, t+2, .65, 0, 1, (CEDAR, CEDAR, CUT))
    d.knob(2.5 if arched else 3.5, d.h-14.5, groove)
    if sign:
        ink = (65, 65, 65)
        for step in range(3):
            for x in (10-step*.5, 11+step*.5):
                d.bar(x, 13+step*.5, 1, 1.5, 0, 1, ink)
        d.bar(7, 15, 8, 8, .5, 2.5, NOTCH)
        d.bar(7, 15, 8, 7.5, .5, 1, PEARL)
        d.bar(7, 15, 8, 1, .5, 1, WHITE)
        for t, w in ((17, 6), (19, 6), (21, 3)):
            d.bar(11-w/2, t, w, 1, .5, 1, ink)
    return d.grid


def oak_door(tall):
    d = Door(32, 48 if tall else 24)
    sunny, grain, glint = colors('deac62 ac7b39 ffee5a')
    for x, t in d.points():
        if tall:
            # Six square pyramids, each cut with four differently lit facets.
            u, v = (x-3)%13-6.5, (t-3)%14-7
            r = max(abs(u), abs(v))
            relief, c = 0, OAK
            if r < 5.75 and 4 < x < 28 and 4 < t < 44:
                relief = .5+int((6-r)*.8)/2
                c = (grain if u < 0 else UMBER) if abs(u) > abs(v) else (sunny if v < 0 else END)
            d.stock(x, t, 2.5-relief, c, OAK)
        else:
            u = x%16
            r = min(u-2, 14-u, 21-t)
            c = END if u > 15 or t > 23 else UMBER if u < 1 else OAK
            if 0 < r < 1:
                c = UMBER if u < 3 else HONEY
            d.stock(x, t, 2.5 if r > 0 else 1.5, c, OAK, END if u > 15 else OAK)
    if tall:
        d.pull(2.5, 24, 7, (END, LEMON, glint))
    else:
        for x in (11, 21):
            d.pull(x, 6, 5, (AMBER, GOLD, LEMON))
    return d.grid


def sky_glass(arched):
    # The low ones close the entrance of Capsule Corp: what of them lies behind its gable in the art
    # is there too, up to the beam (make_capsule_corp.py).
    d = Door(64, 56 if arched else 35, 4)
    deep, blue, sky, cyan, ice, shine, white = colors('2083ff 4a9cff 73acff 7bd5ff 94c5ff acd5ff acffff')
    # The low doors share the last rows of the high doors' reflections.
    for x, t in d.points():
        top = arch(x, 64, 26) if arched else 0
        if t < top:
            continue
        row = t+56-d.h
        noise = h2(int(x), int(row))
        s = x+.87*row+(noise-.5)*1.5
        # The narrow, interrupted ribbons between the two broad highlights
        # leave more blue exposed on the right-hand leaf.
        c = sky if s < 46 or 52 < s < 63 or 72 < s < 79 or 86 < s < 93 or s > 98 else blue
        if abs(s-30) < 4.7 or abs(s-59) < 3.8 or abs(s-90) < 2.8 or abs(s-101) < 2.5:
            c = ice if noise < .54 else cyan
            if (s > 55 or row < 31) and noise < .22:
                c = shine
        if abs(s-42) < 2.6 or abs(s-76) < 2.6:
            c = cyan if noise < .55 else sky
        if 35 < s < 46 and row > 33 and noise < .32:
            c = sky
        if row > 43 and 52 < s < 64 and noise < (row-43)*.068:
            c = sky
        seam = abs(x-32) < 1
        # A second ellipse keeps the reveal continuous even on a steep step.
        inner = arch(x-1, 62, 25)+1 if arched else .5
        rim = min(x, 64-x, d.h-t) < .5 or t < inner
        if seam:
            c = white if x < 32 else deep
        d.stock(x, t, 0 if seam or rim else 1, c, sky, deep if seam else sky)
    return d.grid


def shop_glass(double=False, green=False):
    d = Door(48 if double else 24, 29 if green else 32)
    violet, cobalt, blue, azure, sky, aqua, ice, cyan, flash = colors(
        '5a31ff 0000ff 2062ff 2083ff 4a9cff 20bdff 94c5ff 31ffff acffff')
    pine, leaf, navy, indigo, lilac = colors('007b08 00ac18 200083 2020cd 8b6aff')
    ivory = (255, 255, 246)
    for x, t in d.points():
        u = x % 24
        noise = h2(int(u), int(t))
        if green:
            edge = min(u-3, 21-u, 27-t, abs(t-13.5)-1.5)
            frame = pine if u < 1 or u > 23 or t < 7 or 14 < t < 15 else leaf
            s = u+.32*t+noise
            if t < 12:
                c = navy if s < 8 else indigo if noise < .58 else cobalt
                if 8 < s < 12 or 15 < s < 19:
                    c = lilac if noise < .47 else violet if noise < .78 else blue
            else:
                c = blue if s < 16 else azure if s < 21 else sky
                if u < 7 and noise < .64:
                    c = violet
                if abs(s-17) < 2.2 or abs(s-25) < 1.8:
                    c = ice if noise < .6 else lilac if t < 19 else sky
        else:
            edge = inset(u, t, 2, 2, 22, 30)
            frame = SILVER if u > 23 or t > 31 else WHITE if u < 1 or t < 1 else ivory
            s = u+.4*t+noise*.9
            c = blue if s < 14 or (21 < s < 24 and t < 16) else azure
            if s < 8 or s > 29:
                c = azure if s < 8 else sky
            if (abs(s-10) < .8 and noise < .6) or u < 3:
                c = violet if noise < .5 else cobalt
            if 13.5 < s < 21.5:
                c = sky if noise < .35 else aqua if noise < .79 else cyan
                if s < 16 and t < 14:
                    c = flash if noise < .34 else ice
            if t > 15 and s > 28 and noise < .55:
                c = sky
        if edge < 0:
            joint = double and abs(x-24) < .5
            d.stock(x, t, 2 if joint else 1 if edge < -.5 else 1.5, SILVER if joint else frame, frame)
        else:
            d.stock(x, t, 2.5, c, blue, azure if not green or t > 12 else indigo)
    if green:
        d.knob(2.5, 13.5, pine)
    else:
        for x in ((19, 29) if double else (5,)):
            d.pull(x, 14, 5, (LEAD, IRON, SILVER))
    return d.grid


def cave_gate():
    # The steel door occupies the rear five pixels. The crags project
    # farther south, with overlapping wedges biting into the lintel.
    d = Door(56, 48, 10)
    navy, blue, trim, steel, glint = colors('00208b 0052de 0039b4 2083ff 73acff')
    root, earth, pink, light = colors('7b3100 946229 e69c83 ffbdac')
    rocks = ((1, 3, 5, 6), (10, -1, 6, 6), (20, 0, 5, 4), (38, -1, 6, 3),
             (53, 0, 8, 8), (56, 6, 4, 4), (57, 19, 3, 7),
             (1, 12, 6, 7), (0, 23, 5.5, 9), (0, 34, 5, 10), (2, 40, 4, 6))
    for x, t in d.points():
        c, y = blue, 6.5
        if t < 4 or x < 3 or x >= 55:
            c, y = navy, 7.5
        elif t < 5:
            c, y = glint, 6
        elif t >= 47:
            c, y = navy, 7
        if abs(x-28) < 1:
            c, y = (navy, 7.5) if x < 28 else (steel, 6)
        d.stock(x, t, y, c, trim, navy if abs(x-28) < .75 else blue)
        if x < 3 or t < 1.5 or (x < 5 and t < 26) or (x > 53 and t < 12):
            d.stock(x, t, 5, INK, root, earth)
        best = value = 0
        for i, (cx, ct, rx, rt) in enumerate(rocks):
            a, b = (x-cx)/rx, (t-ct)/rt
            a += (.32 if i%2 else -.23)*b
            r = max(abs(a), abs(b), .69*abs(a)+.72*abs(b))
            extent = (1-r)*(7+i%4) + (h2(int(x), int(t), i)-.5)*.8
            if extent <= best:
                continue
            best = extent
            value = -.7*a-.8*b + .2*(i%3) + (.36 if t < 4 else 0)
        if best:
            y = max(0, 5.5-round(best*2)/2)
            c = root if best < .7 or value < -.56 else earth if value < .02 else CEDAR
            if value > .42:
                c = CUT if value < .78 else pink if value < 1.04 else light
            # Continue each rock's facets round the return so a side or
            # high camera sees separate pieces of stone above the steel.
            flank = root if best < 1 else CEDAR if value > -.12 else earth
            d.stock(x, t, y, c, flank, earth)
            i, k = int(2*x), d.grid.sz-1-int(2*t)
            for j in range(round(2*y)+1, d.grid.sy-1):
                band = (j-2*y)/max(1, d.grid.sy-2*y)
                side = c if band < .25 else flank if band < .68 else earth
                if best < .8 or (best < 1.65 and band > .48):
                    side = root
                d.grid.set(i, j, k, side)
    for start, stop in ((8, 24), (31, 52)):
        for x in range(start, stop, 5):
            for t in range(8, 45, 4):
                if t in (8, 16, 36, 44) or x in (23, 31, 51):
                    d.boss(x+1, t, 1, 5.5, 7, (navy, steel, glint))
    d.bar(31, 21, 13, 10, 5.5, 7, navy)
    d.bar(31, 21, 12, 9, 5, 6, steel)
    d.bar(32, 22, 11, 8, 5, 6, blue)
    d.bar(33, 23, 9, 6, 4.5, 5.5, NICKEL)
    d.bar(33, 25, 2, 2, 4, 5, WHITE)
    for x in (36, 38, 40):
        for t in (24, 26):
            d.bar(x, t, 1, 2, 4, 5, IRON)
            d.bar(x, t, 1, 1, 3.5, 4.5, SILVER)
    join_crags(d.grid)
    return d.grid


def raised(g, tall):
    """The same door, taller. Caves open 37 px high for the walker, more than the art has."""
    out = RgbGrid(g.sx, g.sy, 2*tall)
    for z in range(out.sz):
        for y in range(g.sy):
            for x in range(g.sx):
                c = g.get(x, y, z*g.sz//out.sz)
                if c:
                    out.set(x, y, z, c)
    return out


def join_crags(g):
    # Where two facets would touch along a diagonal edge, bridge their
    # inside corner with the stone immediately underneath it.
    for y in range(12, -1, -1):
        for z in range(g.sz-1):
            for x in range(g.sx-1):
                a, b = g.get(x, y, z), g.get(x+1, y, z+1)
                c, d = g.get(x+1, y, z), g.get(x, y, z+1)
                if a and b and not c and not d:
                    g.set(x+1, y, z, g.get(x+1, y+1, z) or a)
                elif c and d and not a and not b:
                    g.set(x, y, z, g.get(x, y+1, z) or c)


def teal_hatch():
    d = Door(32, 39)
    black, teal, cyan = colors('000000 007373 00d5d5')
    for x, t in d.points():
        head = arch(x, 32, 11)
        if t < head:
            continue
        rim = min(t-head, x, 32-x, 39-t)
        inner = min(t-4-arch(x-4, 24, 9), x-4, 28-x, 34-t)
        if rim < 1:
            d.stock(x, t, 1.5, black, INK)
        elif inner < 0:
            d.stock(x, t, 1, teal)
        elif inner < 1:
            d.stock(x, t, 1.5, cyan if t > 33 or x > 26 else INK, teal)
        else:
            d.stock(x, t, 2.5, teal)
    for x in (2.5, 29.5):
        for t in range(11, 36, 3):
            d.boss(x, t+.5, .8, 0, 1.5, (INK, cyan, cyan))
    for x in range(5, 29, 3):
        d.boss(x+.5, 35.5, .8, 0, 1.5, (INK, cyan, cyan))
    for x, t in ((3.5, 8), (5, 5.5), (8, 3.5), (11, 2.5), (14.5, 2.5)):
        for cx in (x, 32-x):
            d.boss(cx, t, .8, 0, 1.5, (INK, cyan, cyan))
    return d.grid


def gold_gate():
    d = Door(32, 32, 4)
    orange, yellow, pale = colors('ff7300 ffee5a ffff7b')
    for x, t in d.points():
        u = x%16
        r = inset(u, t, 3, 4, 13, 29)
        if r < 0:
            c = pale if t < 2 or u < 1 else GOLD if u > 15 or t > 31 else yellow
            d.stock(x, t, 1.5 if u > 15 else 1, c, yellow, GOLD if u > 15 else yellow)
        elif r < 1:
            d.stock(x, t, 1.5, GOLD if u < 4 or t < 5 else pale, yellow)
        else:
            s = u+t
            c = pale if 12 < s < 14 or 21 < s < 25 or 26 < s < 29 else LEMON if 29 < s < 35 else yellow
            d.stock(x, t, 2, c, yellow)
    for x in (0, 16):
        for u in (2, 14):
            for t in range(4, 30, 5):
                d.boss(x+u, t, 1.1, 0, 1.5, (orange, GOLD, WHITE))
        for u in (6, 10):
            for t in (3, 30):
                d.boss(x+u, t, 1.1, 0, 1.5, (orange, GOLD, WHITE))
    return d.grid


def vault():
    d = Door(24, 32)
    for x, t in d.points():
        outside = inset(x, t, 3, 0, 24, 32)
        inner = inset(x, t, 6, 3, 21, 29)
        panel = max(inset(x, t, 9, 6, 18, 15), inset(x, t, 9, 17, 18, 26))
        c, y = NICKEL, 1
        if x < 3:
            c, y = (SILVER if x < 2 else LEAD), 2
        elif outside < 1:
            c = SILVER if x < 4 or t < 1 else LEAD
            y = 1.5
        elif inner > 0:
            y = 2 if panel < 0 else 3
            if inner < 1:
                c = SILVER if x > 20 or t > 28 else IRON
            if 0 < panel < 1:
                c = SILVER if x > 17 or 14 < t < 15 or t > 25 else IRON
        d.stock(x, t, y, c, NICKEL, LEAD if 2 < x < 3 else NICKEL)
    for t in (4, 20):
        d.bar(2, t+2, 5, 5, .5, 3, INK)
        d.bar(2, t+2, 4, 3, .5, 2, LEAD)
        d.boss(5, t+3.5, 1, 0, 1, (INK, IRON, NICKEL))
        for j in range(8):
            for i in range(6):
                a = (i-2.5)/3
                y = 1.5-round(3*math.sqrt(1-a*a))/2
                c = WHITE if i < 2 else SILVER if i < 5 else IRON
                d.bar(i/2, t+j, .5, 1, y, 3, c if j not in (0, 7) else PEARL)
    for x, rows in ((5, (2, 12, 19, 30)), (22, (2, 8, 12, 20, 25, 30))):
        for t in rows:
            d.boss(x, t, 1, 0, 1.5, (LEAD, NICKEL, PEARL))
    return d.grid


def masonry(cracked):
    d = Door(32 if cracked else 40, 32)
    charcoal, grey = colors('414141 acacac')
    for x, t in d.points():
        if cracked:
            head = 6-math.sqrt(max(0, 36-max(0, abs(x-16)-10)**2))
            if t < head or min(x, 32-x) + 32-t < 1:
                continue
            rim = min(x, 32-x, t-head, 32-t)
            seam = abs(x-15.5+(.45*math.sin(t*1.6) if t < 10 else 0))
            y, c = 1, NICKEL
            if rim < 1:
                y, c = 2, SILVER if x < 1 else IRON
            elif t < 7 or rim < 2:
                y, c = .5, grey if x < 28 else NICKEL
            elif t < 8:
                y, c = 0, SILVER
            if seam < .55:
                y, c = 2, IRON
            elif seam < 1.35 and x > 15.5:
                c = grey
            d.stock(x, t, y, c, NICKEL, IRON if seam < .5 else NICKEL)
        else:
            u = x%20
            outer = inset(u, t, 0, 0, 20, 32)
            lip = inset(u, t, 4, 5, 16, 28)
            y, c = 0, NICKEL
            if outer < 2:
                y, c = 1.5, charcoal if outer < 1 else LEAD
            elif outer < 3 or t < 4:
                y, c = .5, IRON
            elif lip > 0:
                y, c = 1, charcoal if t < 6 or u < 5 else PEARL
                if lip > 1:
                    y = 2
                    vein = math.sin(.48*u+.24*t+x*.12)+math.cos(.51*u-.29*t)
                    c = SILVER if vein+.09*(t-18)+.55*h2(int(x), int(t)) > .2 else grey
                    if t < 7 or u < 6:
                        c = NICKEL
            elif t > 27 or u < 4:
                c = grey if h2(int(x/2), int(t/3)) < .47 else NICKEL
            d.stock(x, t, y, c, IRON, charcoal if outer < 1 else NICKEL)
    if cracked:
        # Fractures fork at the joint and chip the adjoining lip.
        for path in (((0, 23), (5, 27), (8, 26), (12, 22)), ((8, 26), (7, 32)),
                     ((21, 0), (22, 10), (26, 16)), ((16, 26), (20, 22), (24, 21), (31, 15))):
            for (x, t), (u, v) in zip(path, path[1:]):
                n = max(abs(x-u), abs(t-v))*2
                for j in range(n):
                    a, b = x+(u-x)*j/n, t+(v-t)*j/n
                    i, k = round(2*a), round(2*(32-b))-2
                    d.grid.erase(i, i+1, 0, 3, k, k+1)
                    d.grid.box(i, i+1, 4, 5, k, k+1, IRON)
                    if 1 <= a <= 30 and b < 29:
                        d.grid.box(i, i+1, 2, 3, k-1, k-1, grey)
        for x, t in ((5, 10), (11, 11), (7, 13), (11, 17), (4, 18), (7, 19), (12, 26),
                     (18, 13), (21, 17), (27, 11), (28, 26), (23, 25), (24, 11)):
            d.grid.erase(x*2, x*2+1, 0, 2, 62-t*2, 63-t*2)
            d.bar(x, t, 1, 1, 1.5, 2, IRON)
            d.bar(x, t+1, 1, 1, 1, 2, grey)
    return d.grid


def lime_hatch():
    d = Door(32, 32, 4)
    black, forest, moss, lime, glint = colors('000000 107b00 31ac00 52d500 acee41')
    for x, t in d.points():
        head = arch(x, 32, 6)
        if t < head:
            continue
        if t < head+2 or min(x, 32-x) < 1:
            d.stock(x, t, 2, black, forest)
            continue
        bow = max(0, abs(t-16.5)-5)
        shoulder = 11-bow*bow*.16
        slot = min(7-x, t-10, 23-t, 7-x-max(0, abs(t-16.5)-4)*.55)
        panel = max(inset(x, t, shoulder-1, 6, 28, 14), inset(x, t, shoulder-1, 18, 28, 27))
        step = min(x-4+(.6*(t-32)), t-29, 28-x+.6*(t-32))
        badge = inset(x, t, 16, 21, 24, 25)
        lip = max(slot, panel, step)
        y, c = 1, lime
        if t < head+4 and t < 6:
            y, c = 1.5, forest if t < head+3 else moss
        elif badge > 0:
            y, c = (1, forest) if badge < 1 else (.5, glint if t < 23 else lime)
        elif lip > 0:
            y = 2 if lip > 1 else 1.5
            if lip < 1:
                c = forest
            elif lip < 2:
                c = glint if min(abs(t-7), abs(t-19), abs(t-11), abs(t-30)) < 1 or x < 12 else moss
        elif 6 < t < 27 and x < shoulder:
            y = 0
            c = forest if x > shoulder-1 or t < 7 or t > 26 else glint if t < 8 or 23 < t < 24 else lime
        elif 14 < t < 15 or 27 < t < 28:
            c = glint
        d.stock(x, t, y, c, lime)
    return d.grid


def temple_doors():
    d = Door(32, 32)
    night, blue, violet, lilac, lavender = colors('200083 2020cd 5a31ff 8b6aff 9c83ff')
    wine, ruby, red, pink, pearl, shine = colors('7b0000 ac0810 ff0000 cd627b cdbde6 cdeeff')
    bronze, brass = colors('946229 e6a441')
    for x, t in d.points():
        u = min(x, 32-x)
        if u < 4:
            y = .5 if 1 < u < 3 else 1
            color = brass if u < 1.5 else CUT if u < 3 else CEDAR
            if t < 5+u*1.6:
                color = END if t < 2 else bronze if t < 5 else CEDAR
            d.stock(x, t, y, color, CEDAR)
            continue
        seam = min(u-4, 16-u) < 1
        color = lilac if t > 13 else violet if t > 2 else blue if t > 1 else night
        if 1 < t < 5 and h2(int(u), int(t)) < (t-1)/4:
            color = violet
        if t > 28 and h2(int(u), int(t)) < (t-28)/4:
            color = lavender
        if seam:
            color = violet if t > 12 else blue
        d.stock(x, t, 3 if seam else 2.5, color, violet, violet if seam else lilac)
        # Faceted lozenges with a red central cross and pale enamel inlays.
        a, b = u-10, t-11
        r = abs(a)+abs(b)
        if r < 5.7:
            y = min(2, int(r*.85)*.5)
            color = wine if b < -2 else ruby if b < 1 else red
            if (2 < abs(a) < 3 and abs(b) < 2) or (abs(a) < 1 and -4 < b < -2):
                color = pink
            if -2 < b < -1 and abs(a) < 2:
                color = pearl if a > 0 else pink
            if (abs(a+.25) < .9 and 0 < b < 4) or (abs(a) > 3 and -1 < b < 0):
                color = shine if b > 1 else pearl
            if r > 5.2:
                color = night if b < -1 else violet
            d.stock(x, t, y, color, ruby, violet if seam else lilac)
    return d.grid


def open_leaf(west):
    # Three exposed board tops recede along +Y. The long outside rail
    # and the iron latch on the passage side swap sides at the other jamb.
    w, length, height = (5 if west else 4), 12, 20
    g = RgbGrid(2*w, 2*length, 2*height)
    oak, salmon = colors('946229 e69c83')

    def fit(x, y0, y1, z0, z1, color):
        i = x if west else g.sx-1-x
        g.box(i, i, y0, y1, z0, z1, color)

    for y in range(g.sy):
        joint = y in (8, 9, 17, 18)
        for x in range(2, 6):
            top = 38 if joint else 39
            fit(x, y, y, 0, top, oak if joint and x in (2, 5) else CEDAR)
            fit(x, y, y, top, top, oak if joint else salmon)
    for x in (0, 1):
        fit(x, 0, 23, 16, 27, CEDAR)
        fit(x, 0, 23, 18, 27, CUT)
        fit(x, 0, 23, 27, 27, salmon)
        for y in (3, 13, 21):
            fit(x, y, y+1, 21, 22, oak)
    # Round off the end of the sliding bolt above the keeper.
    for x in (6, 7):
        fit(x, 15, 20, 21, 28, IRON)
        fit(x, 15, 20, 23, 28, NICKEL)
    if west:
        for x in (8, 9):
            bevel = x-8
            fit(x, 15+bevel, 20-bevel, 18+bevel, 27-bevel, IRON)
            fit(x, 15+bevel, 20-bevel, 20, 26-bevel, NICKEL)
    return g


def models():
    # Signature, basename, horizontal shift from the frame centre, geometry.
    # All opaque boxes extend to the last row of their frames.
    yield '35e4c1dbbc479d76', 'arched_glass_sliders', 0, sky_glass(True)
    yield '04c6f6f4d9f22846', 'rock_set_keypad_gate', 4, cave_gate()
    yield 'f0cbbc7f0a790a45', 'six_pyramid_oak_door', 0, oak_door(True)
    yield '6b1a38832dfea96e', 'low_glass_sliders', 0, sky_glass(False)
    yield 'b260b5f8f6d548c0', 'double_glass_shop_doors', 8, shop_glass(double=True)
    yield '727e58e28c942e89', 'carved_stone_double_doors', 12, masonry(False)
    yield '9ae63f9187f68888', 'arched_teal_hatch', 0, teal_hatch()
    yield '038d20f1a36a0567', 'gilded_rivet_gate', 0, raised(gold_gate(), 41)
    yield '45d700faef254713', 'fractured_stone_gate', 0, raised(masonry(True), 41)
    yield '9586e0437c7a84af', 'lime_panel_hatch', 0, lime_hatch()
    yield 'cf3b4dd8956e9a73', 'ruby_lozenge_doors', 0, temple_doors()
    yield '466584f76b3f6693', 'arched_plank_door', 5, planks(arched=True)
    yield '378897ff6bd2f1ae', 'arched_plank_door_notice', 5, planks(arched=True, sign=True)
    yield '83cd4acf80a01fcf', 'steel_vault_door', 4, vault()
    yield 'ed00317f6462238e', 'green_cabin_door', 4, planks(green=True)
    yield 'ed62e0fe219f2487', 'single_glass_shop_door', 4, shop_glass()
    yield 'fd10df64b99bd7e5', 'oak_double_doors', 0, oak_door(False)
    yield 'ef2f9498a44020c2', 'square_plank_door', 4, planks()
    yield 'c2deeab2f99fe74e', 'green_transom_door', 4, shop_glass(green=True)
    yield '64bdecd4470ae27f', 'open_gate_west_leaf', 1.5, open_leaf(True)
    yield '5e651712291f3a8e', 'open_gate_east_leaf', 2, open_leaf(False)


def main():
    lines = ['# tools/assets/props/make_doors.py\n']
    for sig, name, shift, g in models():
        path = FOLDER / f'{name}.vox'
        # Keep the solid cores and sampled material colours. The renderer
        # lights the carved faces, including the sides of each half-pixel lip.
        palette = list(dict.fromkeys(c for c in g.rgb if c is not None))
        indices = {c: i+1 for i, c in enumerate(palette)}
        data = bytearray(indices.get(c, 0) for c in g.rgb)
        write_vox(str(ROOT / path), g.sx, g.sy, g.sz, data, palette)
        # A plain sprite is carved 5 px deep to either side of its foot, and the frames of
        # the houses are made for that. The open leaves run back from it.
        z = -g.sy/4 if name.endswith('_leaf') else 5 - g.sy/4
        lines.append(f'sprite {sig} model={path.as_posix()} facing=south scale=0.5 offset={shift:g},0,{z:g}\n')
    (ROOT / 'packs/world/doors.ini').write_text(''.join(lines))


if __name__ == '__main__':
    main()
