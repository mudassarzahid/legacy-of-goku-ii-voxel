#!/usr/bin/env python3
"""Generate shared furniture and potted palms for Capsule interiors in assets/models/interiors/.

Writes furniture_armchair_green, furniture_bookshelf, furniture_kitchen_compact,
furniture_dresser_books, and furniture_potted_palm.

Run from the repository root:
  python3 tools/assets/interiors/make_capsule_furniture.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from home_shapes import ball, cylinder, rounded  # noqa: E402
from voxlib import RgbGrid, h2, write_vox  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Plush emerald-green tufted parlor armchair (furniture_armchair_green.vox)
#    Half-pixel upholstery, backrest rising against the north wall
# ---------------------------------------------------------------------------
def build_armchair_green():
    from voxlib import RgbGrid

    g = RgbGrid(64, 52, 46)
    dark, welt, green = (0, 100, 8), (0, 145, 7), (0, 190, 9)
    lime, light, glint = (0, 219, 8), (43, 244, 33), (121, 255, 91)
    for x in (6, 51):
        for y in (5, 41):
            rounded(g, x, x+6, y, y+5, 0, 5, 2, (91, 56, 38))
    rounded(g, 1, 62, 2, 50, 3, 15, 4, lambda x, y, z: dark if z < 6 else welt)
    rounded(g, 6, 57, 35, 51, 5, 45, 8, green)
    rounded(g, 9, 54, 31, 44, 13, 45, 7,
            lambda x, y, z: lime if z > 39 else green)
    # Pull the front of the upholstery into four button holes.
    for x in range(14, 50):
        for z in range(16, 41):
            r = math.hypot(abs(x-31.5)-8, abs(z-32)-5)
            y = 28+round(2*max(0, 1-r/5))
            g.erase(x, x, 27, y-1, z, z)
            g.box(x, x, y, 35, z, z, welt if r < 2 else green if r < 4 else lime)
    rounded(g, 11, 52, 1, 33, 9, 19, 6,
            lambda x, y, z: light if z == 16 else lime if z > 16 else green)
    for cx in (8, 55):
        rounded(g, cx-7, cx+7, 2, 50, 4, 28, 5, green)
        rounded(g, cx-7, cx+7, 29, 50, 17, 44, 7, lime)
        for x in range(cx-8, cx+9):
            for z in range(17, 35):
                r = math.hypot(x-cx, z-25.5)
                if r > 8.5:
                    continue
                tint = glint if x < cx-2 and z >= 32 else light if z > 30 else lime if z > 26 else green
                g.box(x, x, 2, 39, z, z, tint)
                g.box(x, x, 0 if r < 6 else 1, 2, z, z,
                      welt if 4 < r < 6 else light if r < 3 and z > 25 else green)
    return g.done()


# ---------------------------------------------------------------------------
# 2. Tall oak bookshelf filled with colorful books (furniture_bookshelf.vox)
#    32 x 14 x 48 px (4 tiles wide, 6 tiles tall against north wall)
# ---------------------------------------------------------------------------
MOCHA, UMBER, FAWN, BEIGE, IVORY = (98, 74, 65), (131, 106, 82), (164, 131, 106), (205, 172, 148), (222, 197, 180)


def book_row(g, base, colors, widths):
    x = 6
    for i, (color, width) in enumerate(zip(colors, widths, strict=True)):
        y = 2+(i*3+base)%5
        top = base + 18 + (5*i+base)%6
        right = x+width-1
        g.box(x, right, y+1, 21, base, top, color)
        g.box(x+1, right-1, y+2, 20, base, top, PAGES)
        rounded(g, x, right, y, y+3, base, top, 2, color)
        g.box(x, x, y, y, base+2, top-2, tuple(v*3//4 for v in color))
        if i % 3:
            for z in (base+3, top-3):
                g.box(x+1, right-1, y, y, z, z, PAGES if i%2 else (238, 190, 62))
        else:
            g.box(x+1, right-1, y, y, top-8, top-5, IVORY)
        x += width


def build_bookshelf():
    g = RgbGrid(64, 28, 96)
    rounded(g, 1, 62, 2, 26, 0, 5, 2, UMBER)
    g.box(3, 60, 22, 26, 6, 90, lambda x, y, z: streak(MOCHA, z, x))
    for x in (3, 31, 58):
        g.box(x, x+2, 27, 27, 4, 91, UMBER)
    for x in (1, 58):
        rounded(g, x, x+4, 1, 27, 4, 91, 2, lambda x, y, z: streak(FAWN, z, x+y))
        g.box(x+1, x+3, 0, 0, 5, 89, BEIGE)
    for z in (3, 31, 59, 89):
        rounded(g, 4, 59, 1, 22, z, z+2, 1, lambda x, y, z: BEIGE if y == 1 else streak(FAWN, x, y))
    rounded(g, 0, 63, 0, 27, 91, 95, 2, lambda x, y, z: UMBER if z == 91 else streak(BEIGE, x, y))
    g.box(3, 60, 3, 24, 95, 95, lambda x, y, z: streak(IVORY, x, y))
    gray, white, black = (156, 156, 156), (233, 233, 231), (83, 82, 81)
    yellow, green, blue = (238, 197, 32), (52, 164, 64), (40, 112, 214)
    book_row(g, 6, (gray, white, black, white, HONEY, gray, white, HONEY, white, gray, black, white),
             (4, 4, 4, 6, 4, 4, 4, 4, 6, 4, 4, 4))
    book_row(g, 34, (RED, blue, RED, gray, yellow, white, yellow, green, white, HONEY, blue),
             (4, 6, 4, 4, 6, 4, 4, 4, 6, 4, 6))
    return g.done()



# 3. Compact west-wall kitchen counter + 2-burner stove + upper unit
#    (furniture_kitchen_compact.vox): 22 x 46 x 32 px, facing east (+x)
# ---------------------------------------------------------------------------
IRON, STEEL, CHROME = (38, 38, 44), (117, 118, 121), (197, 197, 201)


def oven(g, x, y, z, width, height):
    g.box(x-17, x, y, y+width, z, z+height, STEEL)
    g.erase(x-16, x, y+2, y+width-2, z+2, z+height-2)
    g.box(x-16, x-16, y+2, y+width-2, z+2, z+height-2, IRON)
    for v in range(y+3, y+width-1, 3):
        g.box(x-15, x-4, v, v, z+4, z+4, CHROME)
    g.box(x-4, x-4, y+1, y+width-1, z+4, z+4, CHROME)
    g.box(x, x, y+2, y+width-2, z+2, z+height-2, (29, 46, 61, 130))
    for v in (y+2, y+width-3):
        g.box(x+1, x+2, v, v+1, z+height, z+height+1, IRON)
    g.box(x+3, x+3, y+2, y+width-2, z+height, z+height+1, CHROME)


def build_kitchen_compact():
    g = RgbGrid(44, 92, 64)
    rounded(g, 2, 36, 2, 89, 0, 4, 2, MOCHA)
    g.box(1, 38, 1, 90, 4, 35, lambda x, y, z: streak(UMBER, y, z))
    for y in (1, 68):
        rounded(g, 38, 40, y, y+22, 5, 35, 2, BEIGE)
        g.box(41, 41, y+2, y+20, 7, 33, lambda x, y, z: streak(FAWN, z, y))
        for v in (y+6, y+16):
            g.box(42, 42, v, v, 26, 27, STEEL)
        g.box(43, 43, y+6, y+16, 26, 27, CHROME)
        g.box(3, 35, y, y+21, 6, 33, lambda x, y, z: streak(FAWN, z, x))
    g.box(38, 40, 25, 66, 4, 35, STEEL)
    oven(g, 40, 26, 7, 39, 19)
    for y in (30, 40, 51, 61):
        rounded(g, 41, 43, y-2, y+2, 30, 34, 2, IRON)
        g.set(43, y, 33, CHROME)
    rounded(g, 0, 43, 0, 91, 36, 39, 2, IVORY)
    rounded(g, 6, 37, 22, 68, 38, 39, 1, STEEL)
    g.box(7, 36, 23, 67, 39, 39, (153, 154, 156))
    for y in (35, 55):
        cylinder(g, 21, y, 9, 40, 40, CHROME)
        cylinder(g, 21, y, 7, 41, 41, IRON)
        cylinder(g, 21, y, 5, 42, 42, STEEL)
        cylinder(g, 21, y, 3, 42, 43, IRON)
    rounded(g, 0, 27, 68, 91, 40, 63, 2, lambda x, y, z: BEIGE if z < 61 else IVORY)
    for x in range(5, 21, 3):
        g.box(x, x, 68, 68, 47, 55, STEEL)
        g.box(x, x, 73, 83, 63, 63, FAWN)
    oven(g, 27, 69, 43, 15, 14)
    for z in (46, 51, 56):
        g.box(28, 29, 86, 88, z, z+2, CHROME if z < 56 else (36, 168, 76))
    return g.done()



# 4. East-wall wooden sideboard / dresser with stacked red & blue books
#    (furniture_dresser_books.vox): 16 x 64 x 23 px, facing west (-x)
# ---------------------------------------------------------------------------
DARK, OAK, HONEY, EDGE = (83, 43, 26), (144, 82, 42), (189, 106, 41), (222, 164, 120)
PAGES, RED, BLUE = (247, 232, 198), (227, 12, 17), (25, 32, 205)


def streak(base, along, across):
    shift = int(h2((along+7*across)//23, across, 3)*12)-6
    return tuple(c+shift for c in base)


def hardcover(g, cy, z, angle, cover, spine):
    for x in range(32):
        for y in range(cy-13, cy+14):
            u = round((x-15.5)*math.cos(angle)+(y-cy)*math.sin(angle))
            v = round((y-cy)*math.cos(angle)-(x-15.5)*math.sin(angle))
            if abs(u) > 10 or abs(v) > 8:
                continue
            g.set(x, y, z, cover)
            g.set(x, y, z+3, (253, 194, 31) if cover == RED and 3 <= u <= 5 and abs(v) <= 3 else cover)
            if u < -8:
                g.box(x, x, y, y, z+1, z+2, spine)
            elif u < 10 and abs(v) < 8:
                g.box(x, x, y, y, z+1, z+2, PAGES)


def build_dresser_books():
    g = RgbGrid(32, 128, 46)
    rounded(g, 4, 29, 2, 125, 0, 4, 2, DARK)
    g.box(6, 30, 2, 126, 4, 33, lambda x, y, z: streak(DARK, y, z))
    for y in (2, 33, 64, 95):
        for z in ((5, 19) if y < 64 else (5,)):
            top = 31 if y >= 64 else z+12
            rounded(g, 3, 5, y, y+29, z, top, 2, HONEY)
            g.box(2, 2, y+2, y+27, z+2, top-2, lambda x, y, z: streak(OAK, y, z))
            ball(g, 1, y+15, (z+top)//2, 1.7, EDGE)
    for z in (4, 19):
        rounded(g, 2, 30, 0, 2, z, z+13, 1, lambda x, y, z: streak(OAK, x, z))
    rounded(g, 0, 31, 0, 127, 33, 37, 2, DARK)
    for y in (1, 17):
        rounded(g, 1, 30, y, y+13, 36, 37, 1, lambda x, y, z: streak(OAK, x, y))
    rounded(g, 1, 30, 33, 126, 35, 37, 2,
            lambda x, y, z: EDGE if x in (2, 29) or y in (34, 125) else streak(HONEY, y, x))
    hardcover(g, 93, 38, .04, BLUE, (20, 32, 120))
    hardcover(g, 98, 42, .24, RED, (147, 11, 12))
    return g.done()



# 5. Palm in a grey pot (furniture_potted_palm.vox), two voxels to a pixel: a ringed trunk that
#    leans a little, fronds that arch and hang, leaflets on both sides of each.
# ---------------------------------------------------------------------------
def build_potted_palm():
    w, d, h = 72, 64, 112
    grey, light, pale, dim, dark = (156, 156, 156), (189, 189, 189), (230, 230, 230), (123, 123, 123), (90, 90, 90)
    soil, rust, bark, warm, deep = (123, 65, 24), (189, 90, 16), (139, 65, 16), (222, 115, 41), (82, 41, 24)
    greens = ((0, 74, 8), (0, 123, 0), (0, 156, 0), (0, 197, 16), (24, 238, 24), (123, 230, 74))
    g = RgbGrid(w, d, h)
    cx, cy = (w - 1) / 2, (d - 1) / 2
    for z in range(30):  # the pot, narrower at its foot, a white lip
        r = 15.4 + 3.4 * min(1, z / 14) + (1 if z > 26 else 0)
        for y in range(d):
            for x in range(w):
                off = math.hypot(x - cx, y - cy)
                if off > r or (z > 24 and off < r - 2.6):
                    continue
                side = (x - cx) / r
                g.set(x, y, z, pale if z > 27 else dark if z == 26 else dim if side < -.7 or side > .62 else pale if -.36 < side < -.22 else light if side < -.05 else grey)
    for y in range(d):
        for x in range(w):
            if math.hypot(x - cx, y - cy) < 17.2:
                k = h2(x // 2, y // 2, 4)
                g.set(x, y, 24 + (1 if k > .7 else 0), rust if k > .82 else deep if k < .2 else soil)

    def lean(z):
        return cx + 3.2 * math.sin((z - 24) / 50 * 1.9) - 1

    for z in range(24, 80):
        ring = (z - 24) % 6
        r = 5.4 - (z - 24) * .035 + (.9 if ring == 5 else 0)
        cylinder(g, lean(z), cy, r, z, z, lambda x, y, z: deep if ring == 0 or x > lean(z) + 3 else warm if x < lean(z) - 1 and ring > 2 else bark)
    top, mx = 80, lean(80)

    def frond(a, reach, rise, fall, seed):
        steps = int(reach * 1.6)
        for t in range(steps):
            f = t / steps
            r = reach * math.sin(f * 1.45)
            z = top + rise * math.sin(f * 2.4) - fall * f * f
            x, y = mx + r * math.cos(a), cy + r * math.sin(a)
            g.box(int(round(x)), int(round(x)), int(round(y)), int(round(y)) + 1, int(round(z)), int(round(z)), greens[1] if f < .7 else greens[2])
            long = 11 * math.sin(min(1, .25 + f) * math.pi * .8)
            for side in (-1, 1):
                b = a + side * (1.15 - .55 * f)
                for k in range(int(long)):
                    u = k / max(1, long)
                    shade = 2 + int(2.4 * u + h2(t, side, seed)) + (1 if rise > 14 else 0)
                    g.set(int(round(x + k * math.cos(b))), int(round(y + k * math.sin(b))), int(round(z - .5 - 6 * u * u)),
                          greens[0] if t % 3 == 0 and u < .7 else greens[min(5, shade)])

    for ring, (count, reach, rise, fall) in enumerate(((9, 33, 9, 34), (8, 29, 17, 20), (6, 21, 24, 8))):
        for n in range(count):
            a = (n + .4 * ring + .3 * h2(n, ring, 2)) * math.tau / count
            frond(a, reach * (.9 + .16 * h2(n, ring, 3)), rise, fall * (.8 + .4 * h2(n, ring, 5)), 7 * ring + n)
    ball(g, mx, cy, top + 2, 4, greens[1])
    return g.done()


def main():
    out_dir = os.path.join("assets", "models", "interiors")
    models = [
        ("furniture_armchair_green.vox", build_armchair_green),
        ("furniture_bookshelf.vox", build_bookshelf),
        ("furniture_kitchen_compact.vox", build_kitchen_compact),
        ("furniture_dresser_books.vox", build_dresser_books),
        ("furniture_potted_palm.vox", build_potted_palm),
    ]
    for fname, fn in models:
        sx, sy, sz, data, pal = fn()
        path = os.path.join(out_dir, fname)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
