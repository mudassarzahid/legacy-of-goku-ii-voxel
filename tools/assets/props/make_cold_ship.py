#!/usr/bin/env python3
"""Generate King Cold's landed ship (area 3/5) as quarters and a coarse core.

The 400x334 disc is quartered to stay within the 256-voxel .vox axis limit.

Run from the repository root:
  python3 tools/assets/props/make_cold_ship.py
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import write_vox  # noqa: E402

OUT = Path('assets/models/props')
RX, RZ = 200, 167           # of the deck
WIDE, DEEP, HIGH = 214, 188, 126  # a quarter with what sticks out of it
DECK, BELT, RING, FLOOR = 96, 90, 50, 40  # heights: the deck, the dark belt under its lip, the lower ring, the underside
LEGS = (15, 35, 55, 75)     # degrees from the front, the same in every quarter
WINDOWS, LAMPS, SENSORS = (9.8, 64, 83.6), (25.5, 48.3), (36.9,)

GREY, PALE, WHITE, EDGE = (189, 189, 189), (222, 222, 222), (255, 247, 239), (156, 156, 156)
SEAM, DARK, BLACK = (115, 115, 115), (57, 57, 57), (12, 12, 14)
AMBER, RUST = (231, 164, 66), (189, 98, 57)


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def ramp(stops, t):
    """Colour at t in 0..1 along (place, colour) stops, in a few flat steps like the art's dithers."""
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            k = (t - p0) / max(1e-6, p1 - p0)
            return lerp(c0, c1, round(max(0.0, k) * 5) / 5)
    return stops[-1][1]


class Grid:
    """One quarter: x outward from the middle to the side, y outward to the front (or the back)."""

    def __init__(self):
        self.on = np.zeros((HIGH, DEEP, WIDE), bool)
        self.rgb = np.zeros((HIGH, DEEP, WIDE, 3), np.float32)

    def put(self, x, y, z, colour):
        x, y, z = int(x), int(y), int(z)
        if 0 <= x < WIDE and 0 <= y < DEEP and 0 <= z < HIGH:
            self.on[z, y, x] = True
            self.rgb[z, y, x] = colour

    def drop(self, x, y, z):
        if 0 <= x < WIDE and 0 <= y < DEEP and 0 <= z < HIGH:
            self.on[int(z), int(y), int(x)] = False


def polar(x, y):
    """How far out a point is, 1 at the rim, and its angle from the front."""
    u, v = (x + .5) / RX, (y + .5) / RZ
    return math.hypot(u, v), math.degrees(math.atan2(u, v))


def deck_colour(x, y, front):
    r, a = polar(x, y)
    px = r * RX
    if r > .985:
        return WHITE
    if 138 < px < 172 and a > 51.5:  # the sunken panels at the sides, with ribs
        if px < 140 or a < 52.4 or px > 170:
            return PALE
        return RUST if (a - 51.5) % 9 < .8 or 1.7 < (a - 51.5) % 9 < 2.5 else AMBER
    if 46.8 < a < 48.6 and 131 < px < 176:
        return SEAM if a > 47.7 else EDGE
    if px < 57:  # the hatch, in two halves
        if y == 0 and px < 54 and front:
            return SEAM
        if y == 1 and px < 54 and not front:
            return PALE
        if px > 53:
            return SEAM if a > 40 or not front else EDGE
        return EDGE if px > 50 and a > 50 else GREY
    if 62 <= px < 63.6 and (a < 72 and front):
        return WHITE
    if r > .86:
        return PALE if r > .9 or (x + y) % 2 == 0 else GREY
    return GREY


def hull_colour(z, a):
    if z >= BELT:
        return WHITE if z > BELT + 1 else EDGE
    if z < RING:
        return ramp(((0, DARK), (.35, SEAM), (.7, EDGE), (1, SEAM)), (z - FLOOR) / (RING - FLOOR))
    tube = abs(z - 80) / 6  # a steel tube runs round the belt, brighter towards the front and the back
    if tube < 1:
        lit = ramp(((0, PALE), (.4, EDGE), (.8, DARK), (1, BLACK)), tube)
        return lerp(BLACK, lit, max(.25, abs(math.cos(math.radians(a * 2)))))
    return BLACK


def bulge(z):
    """How far the hull stands out at a height, px beyond the belt."""
    if z >= BELT:
        return 4 - max(0, z - (DECK - 3)) * .8
    if z < RING:
        t = (z - (FLOOR + RING) / 2) / ((RING - FLOOR) / 2)
        return 1 + 4 * math.sqrt(max(0.0, 1 - t * t))
    return 2.6 * math.sqrt(max(0.0, 1 - ((z - 80) / 5) ** 2)) if abs(z - 80) < 5 else 0


def hull(g, front):
    base = RX - 4
    for y in range(DEEP):
        for x in range(WIDE):
            r, a = polar(x, y)
            px = r * RX
            if px > RX + 4:
                continue
            for z in range(FLOOR, DECK):
                out = base + bulge(z)
                if out - 3.2 <= px < out:
                    g.put(x, y, z, hull_colour(z, a))
            if px < base + bulge(DECK - 1) + .4:
                sunk = 138 < px < 172 and a > 51.5
                for z in range(DECK - 5, DECK - (2 if sunk else 0)):
                    g.put(x, y, z, deck_colour(x, y, front))
                if px < 57 and px > 54:
                    g.drop(x, y, DECK - 1)
            if base - 14 < px < base:
                g.put(x, y, FLOOR, SEAM)


def dome(g, cx, cy, r, high, lit):
    """A round glass dome with a pale ring at its foot; (lit) is the way its highlight leans."""
    violet, deep, lilac = (123, 32, 206), (57, 0, 123), (239, 214, 255)
    for y in range(-r - 4, r + 5):
        for x in range(-r - 4, r + 5):
            d = math.hypot(x + .5, y + .5)
            if d <= r + 3.5 and d > r - 1:
                g.put(cx + x, cy + y, DECK, EDGE if d > r + 2.4 else PALE)
            if d > r:
                continue
            h = high * math.sqrt(max(0.0, 1 - (d / r) ** 2))
            shine = math.hypot(x - lit * r * .1, y + r * .28) / r
            gloom = y * .55 + x * lit * .8 > r * .28 and d < r * .93
            c = ramp(((0, lilac), (.24, (222, 197, 247)), (.42, (165, 90, 222)), (.62, violet), (1.4, (140, 50, 235))), shine)
            if gloom and shine > .4:
                c = lerp(c, deep, .85)
            below = high * math.sqrt(max(0.0, 1 - min(1.0, (d + 1.5) / r) ** 2))
            for z in range(max(0, int(below) - 1), int(h) + 1):
                light = z < 2 or (z < 5 and x * lit < 0 < y)  # the deck shines up into its foot
                g.put(cx + x, cy + y, DECK + z, (214, 172, 255) if light else c)


def on_hull(angle, out=0.0):
    """The point of the rim at an angle from the front, and the way out of the hull there."""
    a = math.radians(angle)
    x, y = (RX - 4 + out) * math.sin(a), (RX - 4 + out) * RZ / RX * math.cos(a)
    n = math.hypot(math.sin(a) / RX, math.cos(a) / RZ)
    return x, y, math.sin(a) / RX / n, math.cos(a) / RZ / n


def window(g, angle):
    cx, cy, nx, ny = on_hull(angle)
    for s in range(-24, 25):
        for z in range(56, 90):
            u, v = s / 2, (z - 56) / 33
            x, y = cx - ny * u, cy + nx * u
            sag = u * u / (2 * RX)
            rim = abs(u) > 10.6 or z in (56, 57, 88, 89)
            streak = math.sin(u * 1.3 + v * 5) * .5 + math.sin(u * .55 - v * 9) * .5
            c = (0, 24, 132) if rim else ramp(((0, (90, 172, 255)), (.35, (148, 206, 255)), (.6, (115, 156, 231)), (1, (24, 82, 189))), min(1.0, max(0.0, v + streak * .16)))
            for k in range(0, 5 if rim else 4):
                g.put(x + nx * (k - sag), y + ny * (k - sag), z, c)


def pod(g, angle, wide, tall, out, height, stops, shine):
    """An egg set into the hull; the colour goes by how far a point is from its highlight."""
    cx, cy, nx, ny = on_hull(angle)
    for z in range(-tall, tall + 1):
        for s in range(-2 * wide, 2 * wide + 1):
            u = s / 2
            q = 1 - (u / wide) ** 2 - (z / tall) ** 2
            if q < 0:
                continue
            d = out * math.sqrt(q)
            c = ramp(stops, math.hypot(u / wide, (z - tall * shine) / tall))
            for k in range(-2, int(2 * d) + 1):
                g.put(cx - ny * u + nx * k / 2, cy + nx * u + ny * k / 2, height + z, c)


def leg(g, angle):
    """A plated block that hangs under the rim and a spike that stands in the ground."""
    x0, y0, nx, ny = on_hull(angle, -12)
    tip = 26
    for z in range(0, FLOOR + 4):
        t = 1 - z / FLOOR
        cx, cy = x0 + nx * tip * t, y0 + ny * tip * t
        if z >= 19:
            for i in range(-26, 27):
                for j in range(-16, 17):
                    u, v = i / 2, j / 2
                    if abs(u) > 12 - (z > 32) or abs(v) > 7.5:
                        continue
                    row = (z - 19) // 7
                    joint = (z - 19) % 7 == 0 or abs((u + row * 5) % 11 - 5.5) < .5
                    c = PALE if z < 31 else GREY
                    if joint:
                        c = lerp(c, SEAM, .55)
                    if z in (31, 32):
                        c = WHITE
                    g.put(cx - ny * u + nx * v, cy + nx * u + ny * v, z, c)
        else:
            r = 1.1 + 5.6 * z / 19
            for i in range(-16, 17):
                for j in range(-16, 17):
                    u, v = i / 2, j / 2
                    if u * u + v * v <= r * r:
                        k = (u / r + 1) / 2
                        g.put(cx - ny * u + nx * v, cy + nx * u + ny * v, z, ramp(((0, EDGE), (.3, PALE), (.55, EDGE), (.8, SEAM), (1, DARK)), k))


def quarter(front, west):
    g = Grid()
    hull(g, front)
    lit = 1 if west else -1
    dome(g, 82, 100, 20, 15, -1 if front else 1)
    big(g, lit)
    for a in WINDOWS:
        window(g, a)
    yellow = ((0, (255, 255, 255)), (.22, (255, 255, 180)), (.45, (255, 255, 0)), (.95, (255, 239, 0)), (1.2, (231, 189, 57)), (1.5, (206, 115, 49)))
    blue = ((0, (214, 197, 247)), (.3, (115, 107, 206)), (.7, (49, 49, 255)), (1.2, (0, 0, 148)))
    for a in LAMPS:
        pod(g, a, 18, 27, 13, 67, yellow, .42)
    for a in SENSORS:
        pod(g, a, 9, 11, 8, 72, blue, .3)
        pod(g, a, 2, 2, 5, 58, ((0, (255, 90, 90)), (.8, (189, 0, 0)), (1.5, (107, 0, 0))), .3)
    for a in LEGS:
        leg(g, a)
    return g


def big(g, lit):
    """The half of the large dome that lies in a quarter."""
    whole = Grid()
    dome(whole, 100, 112, 41, 27, lit)
    g.on[:, :, :WIDE - 100] |= whole.on[:, :, 100:]
    there = whole.on[:, :, 100:]
    g.rgb[:, :, :WIDE - 100][there] = whole.rgb[:, :, 100:][there]


def save(name, on, rgb):
    """Only what can be seen, in 255 colours."""
    shut = np.pad(on, 1)
    inner = shut[2:, 1:-1, 1:-1] & shut[:-2, 1:-1, 1:-1] & shut[1:-1, 2:, 1:-1] & shut[1:-1, :-2, 1:-1] & shut[1:-1, 1:-1, 2:] & shut[1:-1, 1:-1, :-2]
    # The skin and one voxel under it: a corner must not open the shell.
    skin = on & ~inner
    near = np.pad(skin, 1)
    near = near[2:, 1:-1, 1:-1] | near[:-2, 1:-1, 1:-1] | near[1:-1, 2:, 1:-1] | near[1:-1, :-2, 1:-1] | near[1:-1, 1:-1, 2:] | near[1:-1, 1:-1, :-2]
    keep = skin | (on & near)
    step = 6
    while True:
        q = np.minimum(255, (rgb[keep] / step).round() * step).astype(int)
        colours, index = np.unique(q, axis=0, return_inverse=True)
        if len(colours) <= 255:
            break
        step += 2
    data = np.zeros(on.shape, np.uint8)
    data[keep] = index.reshape(-1) + 1
    sz, sy, sx = on.shape
    write_vox(str(OUT / f'cold_ship_{name}.vox'), sx, sy, sz, bytearray(data.tobytes()), [tuple(int(v) for v in c) for c in colours])


def core():
    """What fills the hull, four pixels to a voxel: its underside with a hatch and an engine ring."""
    w, d, h = RX // 2, RZ // 2, DECK // 4 - 2
    on, rgb = np.zeros((h, d, w), bool), np.zeros((h, d, w, 3), np.float32)
    for y in range(d):
        for x in range(w):
            r = math.hypot((x + .5) / w * 2 - 1, (y + .5) / d * 2 - 1)
            if r < .93:
                on[FLOOR // 4 - 1:, y, x] = True
                rgb[:, y, x] = SEAM if int(r * 14) % 3 else DARK
            for z in range(4, FLOOR // 4 - 1):
                if r < .30 + .015 * z:
                    on[z, y, x] = True
                    rgb[z, y, x] = EDGE if z % 3 else SEAM
            if on[4, y, x] and r < .22:
                rgb[4, y, x] = (165, 90, 222)
    return on, rgb


def main():
    for name, front, west in (('front_west', True, True), ('front_east', True, False), ('back_west', False, True), ('back_east', False, False)):
        g = quarter(front, west)
        on, rgb = g.on, g.rgb
        if west:
            on, rgb = on[:, :, ::-1], rgb[:, :, ::-1]
        if front:  # a model's y goes from the front to the back
            on, rgb = on[:, ::-1], rgb[:, ::-1]
        save(name, on, rgb)
    save('core', *core())


if __name__ == '__main__':
    main()
