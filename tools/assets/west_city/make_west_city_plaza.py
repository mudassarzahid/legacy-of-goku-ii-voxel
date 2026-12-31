#!/usr/bin/env python3
"""Generate the West City plaza office tower, ZZTV studio, and NEWS kiosk (area 4/5) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_plaza.py
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox_list  # noqa: E402

# Sampled from area 4/5's map art.
TOWER_PALETTE = [
    (246, 238, 230),  # 1: wall white
    (230, 222, 214),  # 2: wall white, worn
    (189, 189, 189),  # 3: plinth grey
    (0, 0, 205),      # 4: ribbon frame dark blue
    (32, 98, 255),    # 5: ribbon glass
    (115, 115, 255),  # 6: ribbon glass light
    (213, 213, 255),  # 7: ribbon glare
    (57, 57, 255),    # 8: roof top
    (115, 115, 255),  # 9: roof rim
    (148, 148, 255),  # 10: roof lip
    (0, 0, 123),      # 11: roof underside
    (255, 0, 0),      # 12: letter red
    (255, 90, 90),    # 13: letter highlight
    (0, 0, 0),        # 14: doorway dark
    (189, 189, 189),  # 15: door frame / dome grid
    (123, 123, 123),  # 16: dome grid shade
    (222, 222, 222),  # 17: dome glass light
    (65, 65, 65),     # 18: doorway shadow
]

TILE = 8


def l_plan(x, y, w_full, d_full, w_west, d_east, inset, radius):
    """Inside test for the towers' L plan: the west wing runs the full depth,
    the whole width only the south `d_east` voxels; convex corners rounded."""
    def rounded(x0, y0, x1, y1):
        if not (x0 <= x < x1 and y0 <= y < y1):
            return False
        cx = min(max(x, x0 + radius), x1 - 1 - radius)
        cy = min(max(y, y0 + radius), y1 - 1 - radius)
        return (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius + radius
    west = rounded(inset, inset, w_west - inset, d_full - inset)
    south = rounded(inset, inset, w_full - inset, d_east - inset)
    return west or south


def build_tower(height, ribbons, letters=False, door=None):
    sx, sy, sz = 12 * TILE, 11 * TILE, height
    w_west, d_east = 8 * TILE, 7 * TILE
    # The roof's top face fills rows 117..127 of the art and the first ribbon
    # sits on row 129, one row under it: an 8-voxel slab leaves it clear.
    roof_z = sz - 8
    grid = {}

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            grid[(x, y, z)] = c

    def wall(x, y):
        return l_plan(x, y, sx, sy, w_west, d_east, 2, 8)

    def band(x, y):  # the ribbons stand one voxel proud of the wall
        return l_plan(x, y, sx, sy, w_west, d_east, 1, 9)

    def shell(test, x, y, t):
        return test(x, y) and not all(test(x + dx, y + dy)
                                      for dx, dy in ((t, 0), (-t, 0), (0, t), (0, -t)))

    ribbon_z = {}
    for base in ribbons:
        for k in range(7):
            ribbon_z[base + k] = k

    for x in range(sx):
        for y in range(sy):
            in_wall = shell(wall, x, y, 2)
            in_band = shell(band, x, y, 3)
            for z in range(roof_z):
                k = ribbon_z.get(z)
                if k is not None and in_band:
                    if k in (0, 6):
                        c = 4
                    else:
                        d = (x + y + z) % 9
                        c = 7 if d in (0, 1) else (6 if d == 2 else 5)
                    put(x, y, z, c)
                elif in_wall:
                    if z < 3:
                        c = 3
                    else:
                        c = 2 if h3(x, y, z, 11) < 0.12 else 1
                    put(x, y, z, c)

    # Roof: a bevelled blue slab overhanging the walls by two voxels.
    def roof(x, y, shrink=0):
        return l_plan(x, y, sx, sy, w_west, d_east, shrink, 10)
    for x in range(sx):
        for y in range(sy):
            if not roof(x, y):
                continue
            edge = not roof(x, y, 3)
            for z in range(roof_z, sz):
                top_layers = sz - z
                if top_layers <= 2 and not roof(x, y, 3 - top_layers):
                    continue  # rounded top edge
                if z == roof_z:
                    c = 11
                elif top_layers == 1:
                    c = 9 if edge or not roof(x, y, 5) else 8
                elif edge:
                    c = 10 if z >= roof_z + 3 else 4
                else:
                    continue  # hollow
                put(x, y, z, c)

    if letters:
        draw_zztv(put, sx)
    if door:
        carve_door(grid, put, *door)
    return sx, sy, sz, grid


# 9 x 12 strokes of the ZZTV sign (row 0 = top).
def _letter(ch):
    w, h = 9, 12
    cells = set()
    for r in range(h):
        for c in range(w):
            if ch == "Z":
                diag = round((h - 1 - r) * (w - 1) / (h - 1))
                on = r < 2 or r >= h - 2 or abs(c - diag) <= 1
            elif ch == "T":
                on = r < 2 or 3 <= c <= 5
            else:  # V
                off = round(r * 3.5 / (h - 1))
                on = abs(c - off) <= 1 or abs(c - (w - 1 - off)) <= 1
            if on:
                cells.add((c, r))
    return cells


def draw_zztv(put, sx):
    x0, ztop = 28, 46   # art: x 12.5..17.5, rows 143.6..145.1
    for i, ch in enumerate("ZZTV"):
        for c, r in _letter(ch):
            col = 13 if r < 2 and ch != "V" else 12
            put(x0 + i * 10 + c, 1, ztop - r, col)


def carve_door(grid, put, x0, x1, top):
    """A recessed dark doorway with the lobby's glass half-dome glimpsed inside."""
    depth = 5
    mid = (x0 + x1 - 1) / 2.0
    half = (x1 - x0) / 2.0 - 2
    for x in range(x0, x1):
        for z in range(0, top):
            for y in range(0, depth):
                grid.pop((x, y, z), None)
            frame = x < x0 + 2 or x >= x1 - 2
            if frame:
                put(x, 2, z, 15)
                continue
            dx = (x - mid) / half
            dome = dx * dx + (z / 14.0) ** 2 <= 1.0
            if dome:
                lat = (x - x0) % 5 == 0 or z % 4 == 0
                c = 16 if lat else (17 if z > 8 and dx < 0 else 15)
            else:
                c = 18 if z < 3 else 14
            put(x, depth, z, c)
        put(x, 2, top, 11)


# ---- News stand ----
STAND_PALETTE = [
    (255, 0, 0),      # 1: kiosk red
    (189, 0, 0),      # 2: red shade
    (123, 0, 0),      # 3: inside dark red / emblem
    (255, 90, 90),    # 4: counter lip
    (164, 131, 106),  # 5: roof top brown
    (131, 106, 82),   # 6: eave brown
    (205, 172, 148),  # 7: roof rim
    (222, 197, 180),  # 8: floor beige
    (189, 106, 41),   # 9: NEWS board
    (255, 139, 24),   # 10: NEWS board top strip
    (246, 238, 230),  # 11: NEWS letters / paper white
    (222, 222, 222),  # 12: paper light
    (189, 189, 189),  # 13: paper mid
    (156, 156, 156),  # 14: paper shade
    (90, 90, 90),     # 15: hanging paper dark
    (123, 123, 123),  # 16: hanging paper print
    (41, 41, 41),     # 17: poster black
    (255, 24, 139),   # 18: magazine pink
    (255, 222, 0),    # 19: magazine yellow
    (255, 205, 148),  # 20: poster stripe peach
    (82, 156, 255),   # 21: bundle tag blue
    (139, 82, 41),    # 22: bundle string
]

NEWS_FONT = {  # 7 x 9, row 0 = top
    "N": ["X....XX", "XX...XX", "XXX..XX", "XX.X.XX", "XX..XXX", "XX...XX",
          "XX...XX", "XX...XX", "XX...XX"],
    "E": ["XXXXXXX", "XX.....", "XX.....", "XX.....", "XXXXXX.", "XX.....",
          "XX.....", "XX.....", "XXXXXXX"],
    "W": ["XX...XX", "XX...XX", "XX...XX", "XX...XX", "XX.X.XX", "XX.X.XX",
          "XXXXXXX", "XXX.XXX", "XX...XX"],
    "S": [".XXXXXX", "XX.....", "XX.....", "XXX....", ".XXXXX.", "....XXX",
          ".....XX", ".....XX", "XXXXXX."],
}


def build_news_stand():
    sx, sy, sz = 12 * TILE, 8 * TILE, 7 * TILE
    grid = {}

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            grid[(x, y, z)] = c

    def box(x0, x1, y0, y1, z0, z1, c):
        for x in range(x0, x1):
            for y in range(y0, y1):
                for z in range(z0, z1):
                    put(x, y, z, c(x, y, z) if callable(c) else c)

    bx0, bx1 = 0, 80          # x -9..0
    by0, by1 = 8, 64          # rows 163..157
    roof_y0 = 32              # the roof covers rows 157..160
    counter_y1 = 14
    roof_z0, roof_z1 = 32, 40

    box(bx0, bx1, by0, by1, 0, 2, 8)                                   # floor
    box(bx0, bx1, by1 - 3, by1, 0, roof_z0, lambda x, y, z: 3 if y == by1 - 3 else 2)  # back wall
    for x0 in (bx0, bx1 - 4):                                          # side walls
        box(x0, x0 + 4, roof_y0, by1, 0, roof_z0, lambda x, y, z: 1 if h3(x, y, z, 3) > 0.1 else 2)
        box(x0, x0 + 4, by0, roof_y0, 0, 22, 1)
        box(x0, x0 + 4, roof_y0 - 3, roof_y0, 22, roof_z0, 1)        # corner posts
    box(bx0, bx1, by0, counter_y1, 0, 20, lambda x, y, z: 2 if y > by0 else 1)  # counter
    box(bx0, bx1, by0, counter_y1, 20, 22, 4)
    # Counter emblem: a dark red net-ball (art x -6..-3).
    for x in range(26, 54):
        for z in range(3, 18):
            u, v = (x - 40) / 13.0, (z - 10) / 7.0
            if u * u + v * v <= 1.0 and ((x + z) % 3 == 0 or (x - z) % 3 == 0 or u * u + v * v > 0.8):
                put(x, by0 - 1, z, 3)

    # Roof slab over the back four rows, then the NEWS board on its front edge.
    for x in range(bx0 - 1, bx1 + 1):
        for y in range(roof_y0 - 2, by1):
            for z in range(roof_z0, roof_z1):
                rim = x in (bx0 - 1, bx1) or y in (roof_y0 - 2, by1 - 1)
                if z == roof_z1 - 1:
                    put(x, y, z, 7 if rim else 5)
                elif rim:
                    put(x, y, z, 6)
                elif z == roof_z0:
                    put(x, y, z, 6)
    nx0 = 24
    box(nx0, nx0 + 32, roof_y0, roof_y0 + 2, roof_z1, roof_z1 + 14, 9)
    box(nx0, nx0 + 32, roof_y0, roof_y0 + 2, roof_z1 + 14, roof_z1 + 16, 10)
    for i, ch in enumerate("NEWS"):
        for r, line in enumerate(NEWS_FONT[ch]):
            for c, bit in enumerate(line):
                if bit == "X":
                    put(nx0 + 1 + i * 8 + c, roof_y0 - 1, roof_z1 + 11 - r, 11)

    # Inside: hanging papers along the back wall, a poster and a magazine rack.
    for i in range(4):
        x0 = 8 + i * 17
        box(x0, x0 + 12, by1 - 4, by1 - 3, 18, 28,
            lambda x, y, z: 16 if (z % 3 == 0 and 1 < x - x0 < 10) else 15)
    box(6, 18, by1 - 6, by1 - 3, 2, 20,
        lambda x, y, z: 20 if z < 9 and z % 2 == 0 else (17 if z >= 9 else 15))
    box(48, 58, by1 - 8, by1 - 3, 2, 20,
        lambda x, y, z: 18 if z < 9 and z % 2 == 0 else (19 if h3(x, y, z, 7) < 0.3 and z >= 9 else 18))

    # Newspaper bundles: stacked sheets, a string band and a blue tag.
    def bundle(x0, y0, z1=18):
        def col(x, y, z):
            if z == 13:
                return 22
            if z >= z1 - 3 and x >= x0 + 10 and y <= y0 + 2:
                return 21
            return (12, 13, 14)[z % 3] if z < z1 - 1 else 11
        box(x0, x0 + 14, y0, y0 + 7, 0, z1, col)
    bundle(9, 0)            # x -8..-7, row 164
    bundle(57, 0)           # x -2..-1, row 164
    bundle(81, 18, 20)      # x 1..2, rows 160..162
    bundle(57, 34)          # inside, beside the magazine rack
    return sx, sy, sz, grid


def write(name, sx, sy, sz, grid, palette):
    out = f"assets/models/west_city/{name}.vox"
    voxels = [(x, y, z, c) for (x, y, z), c in grid.items()]
    count = write_vox_list(out, sx, sy, sz, voxels, palette)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {count} voxels")


def main():
    # Ribbon tiles sit on map rows 129..144 (tower) and 135..141 (ZZTV): a
    # ribbon on row r spans z (149 - r) * 8 .. +7 above the front's foot.
    write("west_city_ribbon_tower",
          *build_tower(22 * TILE, [(149 - r) * TILE for r in range(129, 145, 3)]),
          TOWER_PALETTE)
    write("west_city_zztv",
          *build_tower(16 * TILE, [(149 - r) * TILE for r in range(135, 142, 3)],
                       letters=True, door=(26, 70, 33)),
          TOWER_PALETTE)
    write("west_city_news_stand", *build_news_stand(), STAND_PALETTE)


if __name__ == "__main__":
    main()
