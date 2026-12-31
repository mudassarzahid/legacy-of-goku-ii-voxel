"""Generate West City dome-house room furniture (areas 4/29, 4/39) at scale 0.5.

Run from the repository root:
  python3 tools/assets/interiors/make_dome_rooms.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, h2, write_vox  # noqa: E402

OUT = Path('assets/models/interiors')
WINE, PLUM, ROSE, STRIPE, PALE = (206, 32, 66), (123, 0, 49), (173, 33, 66), (239, 206, 247), (222, 173, 239)
OAK, RUST, BROWN, DARK, CREAM = (189, 107, 41), (206, 132, 82), (139, 82, 41), (99, 57, 33), (222, 165, 123)
STEEL, SILVER, WHITE, INK = (132, 132, 140), (214, 218, 226), (247, 247, 247), (28, 24, 24)
GOLD, BRASS, HONEY = (247, 206, 66), (198, 148, 33), (255, 239, 115)


def save(name, grid):
    write_vox(str(OUT / f'{name}.vox'), *grid.done())


def grain(base, x, y, z, seed):
    """Wood: long streaks along the longer way, a shade apart."""
    f = 0.93 + 0.14 * int(h2(int(x // 7), int(y * 3 + z), seed) * 3.99) / 3
    return tuple(min(255, int(v * f)) for v in base)


# ---- the striped cloth ------------------------------------------------------

def cloth(x, y, w, d):
    """Its colour at a place of the top: dark down the middle, two bands of white across the corners."""
    away = abs(x - (w - 1) / 2) / (w / 2)
    slant = x + y
    for at in (d * 0.30, d + w * 0.42):
        off = slant - at
        if -5 <= off < 5:
            return STRIPE if h2(x // 2, y // 2, 5) > .25 else PALE
        if 7 <= off < 10 or -10 <= off < -8:
            return PALE
    if away < .28 + .07 * (h2(x // 2, y // 2, 1) - .5):
        return PLUM
    return ROSE if away < .62 + .16 * (h2(x // 2, y // 2, 2) - .5) else WINE


def table_top(g, y0, d, z, corner):
    """An oblong top with its corners cut round, the cloth hanging a little over the edge."""
    w = g.sx
    for y in range(d):
        for x in range(w):
            dx, dy = max(0, corner - 1 - min(x, w - 1 - x)), max(0, corner - 1 - min(y, d - 1 - y))
            r = math.hypot(dx, dy)
            if r > corner:
                continue
            edge = min(x, w - 1 - x, y, d - 1 - y, corner - r)
            g.set(x, y0 + y, z, cloth(x, y, w, d))
            g.set(x, y0 + y, z - 1, cloth(x, y, w, d) if edge < 3 else DARK)
            if edge < 1.6:
                fold = 5 + (1 if (x + y) % 7 < 3 else 0) + (1 if math.sin((x - y) * .9) > .4 else 0)
                for k in range(2, fold):
                    g.set(x, y0 + y, z - k, WINE if (x + y) % 7 < 4 else ROSE)
            elif edge < 4:
                g.box(x, x, y0 + y, y0 + y, z - 3, z - 2, DARK)


def long_table():
    """Two turned posts carry it, each on a red ball."""
    w, d, top = 48, 74, 23
    g = RgbGrid(w, d, top + 1)
    table_top(g, 0, d, top, 15)
    for cy in (11, d - 12):
        cylinder(g, 23.5, cy, lambda z: 3.2 + 1.3 * math.cos(z * .55), 6, top - 2, lambda x, y, z: PLUM if x > 24 else ROSE)
        ball(g, 23.5, cy, 4.6, 5.0, lambda x, y, z: (255, 173, 189) if x < 22 and z > 6 and y < cy else WINE if x < 26 else PLUM)
    g.box(21, 26, 12, d - 13, 12, 14, DARK)
    save('dome_table_maroon', g)


def plate(g, cx, cy, z):
    for y in range(int(cy) - 9, int(cy) + 10):
        for x in range(int(cx) - 11, int(cx) + 12):
            r = math.hypot((x - cx) / 10.4, (y - cy) / 8.4)
            if r < 1:
                g.set(x, y, z, (255, 239, 66) if r > .68 else (239, 206, 41))
                if r > .74:
                    g.set(x, y, z + 1, HONEY if r > .88 else (255, 239, 66))
    for k in range(10):  # an omelette on it
        x, y = cx - 4 + 8 * h2(k, 1, int(cx)), cy - 3 + 6 * h2(k, 2, int(cx))
        ball(g, x, y, z + 1, 1.7, (255, 222, 90) if k % 3 else (255, 247, 189))


def cutlery(g, cx, cy, z, fork):
    g.box(int(cx) - 9, int(cx) + 5, cy, cy, z, z, SILVER)
    if fork:
        for y in (cy - 1, cy + 1):
            g.box(int(cx) + 5, int(cx) + 9, y, y, z, z, WHITE)
        g.box(int(cx) + 4, int(cx) + 5, cy - 1, cy + 1, z, z, WHITE)
    else:
        g.box(int(cx) + 4, int(cx) + 9, cy, cy + 1, z, z, WHITE)


def bouquet(g, cx, cy, z):
    """Gladioli, reeds and bare twigs in a grey bowl on a blue star of a doily."""
    blue, leaf, dark = (49, 57, 255), (99, 132, 0), (24, 74, 16)
    for y in range(-11, 12):
        for x in range(-13, 14):
            r, a = math.hypot(x, y * 1.15), math.atan2(y, x)
            if r < 8.5 + 4 * abs(math.cos(a * 3.5)):
                g.set(int(cx + x), int(cy + y), z, blue if r > 4 else (74, 99, 255))
    cylinder(g, cx, cy, lambda h: 3.6 + 2.4 * math.sin((h - z) * .42), z + 1, z + 8, lambda x, y, h: STEEL if x < cx + 1 else (90, 90, 99))

    def stalk(lean_x, lean_y, tall, paint, thick=0):
        for k in range(tall):
            t = k / tall
            x, y = cx + lean_x * t ** 1.4, cy + lean_y * t ** 1.4
            g.box(int(x), int(x) + thick, int(y), int(y), z + 7 + k, z + 7 + k, paint(k) if callable(paint) else paint)
        return cx + lean_x, cy + lean_y, z + 7 + tall

    for n, (lx, ly, tall) in enumerate(((3, 1, 42), (-3, -3, 28), (6, -4, 22))):
        x, y, top = stalk(lx, ly, tall, dark)
        for k in range(14):  # blossoms up the stem, the lowest the widest
            a = k * 2.4
            r = 2.6 - k * .12
            ball(g, x + math.cos(a) * r - lx * k * .012, y + math.sin(a) * r, top - 13 + k, 1.8 - k * .06, (255, 8, 8) if (k + n) % 3 else (198, 0, 24))
        ball(g, x, y, top + 1, 1.0, (255, 74, 57))
    for lx, ly, tall in ((9, 2, 34), (7, 5, 26)):  # reeds, speckled yellow
        stalk(lx, ly, tall, lambda k: (222, 222, 16) if k % 3 == 1 else leaf, 1)
    for lx, ly, tall in ((-9, 3, 32), (-6, 5, 38)):
        stalk(lx, ly, tall, (107, 66, 57))
    for k in range(18):  # leaves fall over the rim
        a, long = k * 2.39996, 8 + 5 * h2(k, 3, 8)
        for t in range(int(long)):
            x, y = cx + math.cos(a) * (2 + t), cy + math.sin(a) * (2 + t) * .9
            h = z + 9 + 6 * math.sin(t / long * 2.6)
            g.set(int(x), int(y), int(h), leaf if k % 3 else dark)
            g.set(int(x), int(y), int(h) + 1, (132, 165, 0) if k % 2 else leaf)


def candelabrum(g, cx, cy, z):
    """Five arms of brass, a candle burning on each."""
    cylinder(g, cx, cy, lambda h: 4.6 - (h - z) * 1.1, z, z + 2, lambda x, y, h: GOLD if x < cx + 1 else BRASS)
    cylinder(g, cx, cy, lambda h: 1.4 + (.9 if h - z in (5, 9) else 0), z + 3, z + 13, lambda x, y, h: GOLD if x < cx + 1 else BRASS)
    for arm in (-2, -1, 0, 1, 2):
        reach, foot = arm * 4.6, z + 14
        for k in range(24):  # the arm swings out and up
            t = k / 23 * math.pi / 2
            g.set(int(round(cx + reach * math.sin(t))), int(cy), int(round(foot - 5 + (1 - math.cos(t)) * 6)), GOLD)
        x = int(round(cx + reach))
        g.box(x - 1, x + 1, int(cy) - 1, int(cy) + 1, foot + 1, foot + 1, BRASS)
        g.box(x, x + (1 if arm else 0), int(cy), int(cy) + 1, foot + 2, foot + 10, (255, 251, 239))
        for h, c in ((11, (255, 115, 24)), (12, (255, 198, 49)), (13, (255, 247, 165)), (14, (255, 198, 49))):
            g.set(x, int(cy), foot + h, c)
            if h == 12:
                g.set(x + 1, int(cy), foot + h, (255, 148, 33))


def dining_table():
    w, d, top = 64, 100, 23
    flames = ((255, 115, 24), (255, 198, 49), (255, 247, 165), (255, 148, 33))
    g = RgbGrid(w, d, 88, glow=flames)
    for x in (9, w - 13):
        for y in (6, d - 10):
            rounded(g, x, x + 3, y, y + 3, 0, top - 5, 1, lambda x, y, z: PLUM if z < 3 else ROSE)
    g.box(12, w - 13, 10, d - 11, top - 5, top - 3, DARK)
    table_top(g, 0, d, top, 16)
    for cx in (16.5, 46.5):
        plate(g, cx, 52, top + 1)
        cutlery(g, cx, 64, top + 1, True)
        cutlery(g, cx, 40, top + 1, False)
    bouquet(g, 32, 80, top + 1)
    candelabrum(g, 31.5, 15, top + 1)
    save('dome_dining_table', g)


# ---- chests of drawers ------------------------------------------------------

def drawer(g, x0, x1, z0, z1, body, frame, hole):
    """A front on the south side: a raised panel, framed, with a dark pull."""
    g.box(x0, x1, 0, 1, z0, z1, frame)
    g.box(x0 + 1, x1 - 1, 0, 0, z0 + 1, z1 - 1, lambda x, y, z: grain(body, x, y, z, z0))
    g.box(x0, x1, 0, 0, z1, z1, CREAM)
    mid, half = (x0 + x1) // 2, 3 if hole else 1
    if hole:
        for k, c in enumerate((DARK, RUST, BROWN)):
            g.box(x0 + 3 + 2 * k, x1 - 3 - 2 * k, 0, 0, z0 + 3 + 2 * k, z1 - 3 - 2 * k, c)
        g.box(mid - half, mid + half + 1, 0, 1, (z0 + z1) // 2 - 1, (z0 + z1) // 2 + 1, INK)
        g.erase(mid - half, mid + half + 1, 0, 0, (z0 + z1) // 2 - 1, (z0 + z1) // 2 + 1)
        g.box(mid - half, mid + half + 1, 0, 0, (z0 + z1) // 2 + 2, (z0 + z1) // 2 + 2, GOLD)
    else:
        for x in (x0 + 7, x1 - 8):
            g.box(x, x + 1, 0, 0, (z0 + z1) // 2, (z0 + z1) // 2 + 1, INK)


def chest(g, d, h, drawers, body, top, hole):
    """Drawers in its south end, panelled doors along its side, a rimmed top."""
    w = 32
    g.box(1, w - 2, 2, d - 1, 3, h - 4, lambda x, y, z: grain(body, y, x, z, 3))
    for x in (1, w - 4):  # feet and corner posts
        for y in (2, d - 4):
            g.box(x, x + 2, y, y + 2, 0, 3, DARK)
    g.box(2, w - 3, 3, d - 2, 2, 3, DARK)
    each = (h - 7) // drawers
    for k in range(drawers):
        z = 4 + k * each
        drawer(g, 2, w - 3, z, z + each - 2, body, BROWN, hole)
        g.box(2, w - 3, 1, 1, z + each - 1, z + each - 1, INK)
    for side, x in ((-1, 0), (1, w - 1)):  # doors, seen from the room
        count = 3
        for k in range(count):
            y0, y1 = 5 + k * (d - 8) // count, 5 + (k + 1) * (d - 8) // count - 3
            g.box(x, x, y0, y1, 6, h - 7, lambda x, y, z: grain(RUST if body == OAK else OAK, y, x, z, 9))
            g.box(x - side, x - side, y0 + 3, y1 - 3, 9, h - 10, BROWN)
            g.erase(x, x, y0 + 3, y1 - 3, 9, h - 10)
            g.box(x, x, y0 + 5, y1 - 5, 11, h - 12, lambda x, y, z: grain(body, y, x, z, 4))
            g.box(x, x, y1 - 2, y1 - 1, h // 2 - 1, h // 2 + 1, GOLD)
    rounded(g, 0, w - 1, 0, d - 1, h - 3, h - 1, 1, CREAM)
    g.box(2, w - 3, 2, d - 3, h - 1, h - 1, lambda x, y, z: grain(top, y, x, z, 6))


def tall_dresser():
    d, h = 96, 64
    g = RgbGrid(32, d, h)
    chest(g, d, h, 4, OAK, (198, 107, 33), False)
    save('westcity_dresser_tall', g)


def dresser_with_duck():
    """A silver jug and a yellow bath duck stand on it."""
    d, h = 96, 64
    g = RgbGrid(32, d, h + 26)
    chest(g, d, h, 2, BROWN, RUST, True)
    # The jug, its lid and spout.
    cx, cy = 10, 70
    cylinder(g, cx, cy, lambda z: 4.6 - .12 * abs(z - h - 5), h, h + 12, lambda x, y, z: WHITE if x < cx - 2 else SILVER if x < cx + 2 else STEEL)
    cylinder(g, cx, cy, lambda z: 4.0 - (z - h - 13) * 1.2, h + 13, h + 15, SILVER)
    ball(g, cx, cy, h + 17, 1.4, INK)
    for k in range(6):
        g.box(cx + 4 + k // 2, cx + 5 + k // 2, cy - 1, cy, h + 5 + k, h + 6 + k, SILVER)
    for k in range(-5, 6):
        x = cx - 5 - int(round(3.4 * math.sqrt(max(0, 1 - (k / 5) ** 2))))
        g.box(x, x + 1, cy, cy + 1, h + 7 + k, h + 7 + k, STEEL)
    # The duck looks out into the room.
    yellow, shade = (255, 214, 41), (222, 156, 24)
    cx, cy = 19, 56
    for z in range(11):
        for y in range(-7, 8):
            for x in range(-7, 10):
                if (x / 7.4) ** 2 + (y / 5.4) ** 2 + ((z - 4) / 5) ** 2 <= 1 or (x < -3 and abs(y) < 3 and 4 <= z < 8 + (-x - 3) // 2 and x > -8):
                    g.set(cx + x, cy + y, h + z, shade if z < 2 or x < -5 else yellow)
    ball(g, cx + 4, cy, h + 13, 4.7, lambda x, y, z: yellow if x > cx + 1 else shade)
    g.box(cx + 8, cx + 11, cy - 2, cy + 1, h + 11, h + 12, (247, 90, 24))
    for y in (cy - 4, cy + 3):
        g.box(cx + 6, cx + 7, y, y, h + 14, h + 15, INK)
    for side in (-6, 5):
        g.box(cx - 4, cx + 3, cy + side, cy + side, h + 4, h + 7, (255, 239, 115))
    for k in range(3):  # a red tuft on its head
        g.box(cx + 2 - k, cx + 4 - k, cy - 1, cy, h + 17 + k, h + 18 + k, (239, 24, 24))
    save('dome_dresser_duck', g)


def low_dresser():
    """Broad and low against the wall, a leafy plant in a clay pot at one end."""
    w, d, h = 96, 34, 32
    g = RgbGrid(w, d, h + 32)
    g.box(1, w - 2, 2, d - 1, 3, h - 4, lambda x, y, z: grain(BROWN, x, y, z, 3))
    for x in (2, w - 6):
        for y in (3, d - 6):
            g.box(x, x + 3, y, y + 3, 0, 3, DARK)
    for k in range(3):
        x0 = 3 + 30 * k
        for z in (4, 16):
            drawer(g, x0, x0 + 28, z, z + 10, BROWN, DARK, False)
    rounded(g, 0, w - 1, 0, d - 1, h - 3, h - 1, 1, CREAM)
    g.box(2, w - 3, 2, d - 3, h - 1, h - 1, lambda x, y, z: grain((198, 107, 33), x, y, z, 6))
    cx, cy, clay = 80, 14, (239, 198, 165)
    cylinder(g, cx, cy, lambda z: 4.4 + (z - h) * .26, h, h + 12, lambda x, y, z: (255, 231, 206) if x < cx - 2 else clay if x < cx + 3 else (206, 148, 115))
    cylinder(g, cx, cy, lambda z: 8.4, h + 12, h + 13, clay)
    cylinder(g, cx, cy, lambda z: 6.6, h + 13, h + 13, DARK)
    light, mid, deep = (189, 247, 140), (123, 222, 82), (66, 148, 24)
    for ring, (count, reach, rise) in enumerate(((11, 14.5, 5), (9, 11, 10), (6, 6.5, 14))):
        for n in range(count):  # broad leaves that curl at the rim
            a = (n + .5 * ring) * math.tau / count
            for t in range(int(reach * 2)):
                r = t / 2
                f = r / reach
                z = h + 13 + rise * math.sin(f * 2.3) + 2
                half = 3.6 * math.sin(min(1, f + .22) * math.pi * .86)
                for s in range(int(-half * 2), int(half * 2) + 1):
                    x, y = cx + math.cos(a) * r - math.sin(a) * s / 2, cy + math.sin(a) * r + math.cos(a) * s / 2
                    g.set(int(round(x)), int(round(y)), int(round(z + abs(s) * .12)), deep if abs(s) < 1 else light if f > .72 or abs(s) > half * 1.5 else mid)
    save('dome_dresser_low', g)


# ---- the television and the stove ------------------------------------------

def television(mirrored):
    """On a beige cabinet by the wall. Its screen looks into the room, the housing narrows to the wall."""
    w, d = 32, 50
    grey, dark, light, beige = (99, 99, 107), (57, 57, 66), (148, 148, 156), (206, 173, 148)
    lamp = (90, 255, 90)
    g = RgbGrid(w, d, 72, glow=(lamp,))
    # The cabinet: two drawers in its front, a plinth, a rimmed top.
    g.box(1, w - 1, 2, d - 1, 2, 30, beige)
    g.box(3, w - 1, 4, d - 1, 0, 2, (132, 99, 82))
    for z in (4, 17):
        g.box(3, w - 3, 1, 1, z, z + 11, (222, 189, 165))
        g.box(3, w - 3, 1, 1, z + 11, z + 11, (247, 222, 206))
        g.box(5, w - 5, 0, 0, z + 2, z + 9, (189, 156, 132))
        g.box(w // 2 - 4, w // 2 + 3, 0, 0, z + 6, z + 7, (82, 66, 57))
    for y0 in (5, 28):
        g.box(0, 0, y0, y0 + 19, 5, 27, (222, 189, 165))
        g.box(0, 0, y0 + 3, y0 + 16, 8, 24, (189, 156, 132))
        g.box(0, 0, y0 + (17 if y0 < 20 else 1), y0 + (18 if y0 < 20 else 2), 14, 18, (82, 66, 57))
    rounded(g, 0, w - 1, 0, d - 1, 30, 32, 1, (231, 206, 189))
    # The housing, tapering back from its bezel.
    y0, y1, z0, z1 = 7, 44, 35, 69
    g.box(4, 26, 14, 37, 33, 35, dark)
    for x in range(1, w):
        t = max(0, x - 9) / (w - 9)
        a, b, c, e = y0 + int(8 * t), y1 - int(8 * t), z0 + int(3 * t), z1 - int(13 * t)
        rounded(g, x, x, a, b, c, e, 1, grey if x > 7 else dark)
        for y in (a, b):
            g.set(x, y, e, light if x > 7 else grey)
        g.box(x, x, a + 1, b - 1, e, e, light if x > 9 else grey)
    g.box(0, 0, y0, y1, z0, z1, dark)
    # The tube bulges a little and mirrors the window.
    for y in range(y0 + 4, y1 - 9):
        for z in range(z0 + 5, z1 - 3):
            dy, dz = (y - (y0 + y1 - 5) / 2) / 14, (z - (z0 + z1) / 2) / 14
            if abs(dy) ** 4 + abs(dz) ** 4 < 1:
                shine = -7 < (y - y0) - (z - z0) + 6 < -2 or 0 < (y - y0) - (z - z0) + 6 < 3
                g.set(0, y, z, (90, 115, 123) if shine else (33, 49, 57))
    for k, z in enumerate((60, 54)):
        g.box(0, 0, y1 - 6, y1 - 3, z, z + 3, light if k else SILVER)
    for z in range(38, 50, 2):
        g.box(0, 0, y1 - 7, y1 - 2, z, z, INK)
    g.set(0, y1 - 4, 51, lamp)
    # Vents in its flank and its top.
    for k in range(5):
        g.box(12, 23, y0, 12, 44 + 3 * k, 44 + 3 * k, INK)
    for k in range(6):
        g.box(12 + 2 * k, 12 + 2 * k, 18, 33, 56, 70, lambda x, y, z: INK if g.get(x, y, z) == light else None)
    for k in range(9):  # rabbit ears
        g.set(16, 24 - k // 2, 66 + k // 2, STEEL)
    if mirrored:
        turned = RgbGrid(g.sx, g.sy, g.sz, glow=(lamp,))
        for z in range(g.sz):
            for y in range(g.sy):
                for x in range(g.sx):
                    turned.set(g.sx - 1 - x, y, z, g.get(x, y, z))
        g = turned
    save('westcity_heater_e' if mirrored else 'westcity_heater_w', g)


# ---- the bed ------------------------------------------------------------

def green_bed():
    """An arched oak headboard, a white sheet turned down, a green quilt that falls in folds."""
    w, d, h = 80, 80, 40
    quilt, lit, shade, hem = (0, 198, 0), (41, 239, 41), (0, 156, 0), (0, 115, 8)
    g = RgbGrid(w, d, h)
    for x in (2, w - 7):
        for y in (2, d - 7):
            g.box(x, x + 4, y, y + 4, 0, 5, DARK)
    g.box(2, w - 3, 2, d - 5, 4, 8, BROWN)
    for x in range(w):  # the headboard
        arch = 28 + 9 * math.sin(math.pi * x / (w - 1)) ** .7
        for z in range(4, int(arch) + 1):
            rim = z > arch - 3 or x < 4 or x > w - 5
            g.box(x, x, d - (5 if rim else 4), d - 1, z, z, CREAM if z > arch - 1 else OAK if rim else grain(RUST, x, 0, z, 2))
    rounded(g, 1, w - 2, 1, d - 6, 8, 18, 4, WHITE)
    top = d - 28
    for x in range(w):
        for y in range(0, top):
            edge = min(x, w - 1 - x, y)
            # Creases run up from the foot and flatten towards the pillow.
            crease = math.sin((x - 39.5) * (.30 + .0012 * (top - y)) + .8 * math.sin(y * .045 + x * .02))
            fold = crease * (.35 + .65 * (1 - y / top))
            z = max(19, 20.4 + fold) - max(0, 5 - edge) ** 1.7 * .4
            c = lit if fold > .72 else shade if fold < -.74 else quilt
            g.box(x, x, y, y, 14 if edge > 2 else 6, max(18, int(round(z))) if edge > 1 else int(round(z)), c)
    for x in range(w):  # it hangs to the floor in pleats, darker below the seam
        for y in list(range(0, top)):
            if min(x, w - 1 - x, y) > 1:
                continue
            along = x if y <= 1 else y
            pleat = math.sin(along * .62) + .5 * math.sin(along * .23)
            for z in range(3, 17):
                if pleat < -.9 and min(x, w - 1 - x, y) == 0:
                    g.set(x, y, z, None)
                    continue
                g.set(x, y, z, (hem if z < 9 else shade) if pleat < 0 else (shade if z < 9 else quilt))
            if pleat >= -.9:
                g.set(x, y, 9, hem)
    rounded(g, 0, w - 1, top - 2, top + 5, 9, 22, 3, lambda x, y, z: (222, 231, 255) if (x + z) % 9 == 0 else WHITE)
    for x0, x1 in ((3, 22), (w - 23, w - 4)):
        rounded(g, x0, x1, d - 21, d - 7, 17, 24, 4, (222, 222, 247))
    rounded(g, 19, w - 20, d - 23, d - 7, 18, 28, 5,
            lambda x, y, z: shade if min(x - 19, w - 20 - x) < 2 else lit if z > 26 and (x + y) % 13 < 5 else quilt)
    save('westcity_bed_green', g)


if __name__ == '__main__':
    long_table()
    dining_table()
    tall_dresser()
    dresser_with_duck()
    low_dresser()
    television(False)
    television(True)
    green_bed()
