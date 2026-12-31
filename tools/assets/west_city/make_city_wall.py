#!/usr/bin/env python3
"""Generate modular West City perimeter wall slices, corners, ends, and benches into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_city_wall.py
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox_list  # noqa: E402

# Sampled from West City's wall tiles (matching make_west_city_storefront.py).
PALETTE = [
    (255, 238, 213),  # 1: cream stucco wall
    (242, 222, 194),  # 2: cream stucco shade
    (255, 247, 234),  # 3: cream stucco highlight
    (246, 246, 246),  # 4: pilaster white
    (208, 208, 212),  # 5: pilaster shade
    (170, 170, 176),  # 6: pilaster edge / groove
    (238, 115, 0),    # 7: cornice orange
    (206, 95, 0),     # 8: cornice orange shade
    (255, 170, 86),   # 9: cornice sunlit lip
    (160, 70, 0),     # 10: cornice underside / deep bevel
    (255, 206, 150),  # 11: peach under-cornice strip
    (255, 180, 110),  # 12: peach upper trim
    (222, 218, 210),  # 13: stone base plinth
    (186, 182, 174),  # 14: stone base plinth shadow
    (224, 106, 0),    # 15: cornice top inner panel
]

TILE = 8
SZ = 5 * TILE        # 40 px tall
INSET = 1            # wall body inset inside overhanging cornice on exposed faces
CORNICE_Z = SZ - 8   # z = 32..39: orange coping band
STRIP_Z = CORNICE_Z - 4  # z = 28..31: peach under-cornice band


def _wall_color(x, y, z, exposed_faces, pilaster=False, pilaster_edge=False):
    if z < 3:
        return 14 if z == 0 else 13
    if z >= STRIP_Z:
        if z == CORNICE_Z - 1:
            return 12
        return 11
    if pilaster:
        return 6 if pilaster_edge else (5 if z < 5 else 4)
    n = h3(x, y, z, 11)
    if n < 0.14:
        return 2
    if n > 0.90:
        return 3
    return 1


def _cornice_color(x, y, z, on_outer_edge, is_top_inner):
    if z == CORNICE_Z:
        return 10 if on_outer_edge else 8
    if z == SZ - 1:
        return 9 if on_outer_edge else (15 if is_top_inner else 7)
    if z == SZ - 2 and on_outer_edge:
        return 9
    if on_outer_edge:
        return 8 if z <= CORNICE_Z + 2 else 7
    return 15


def build_ew(open_w=True, open_e=True, pilaster=False):
    sx, sy, sz = TILE, 3 * TILE, SZ
    grid = {}
    x0 = 0 if open_w else INSET
    x1 = sx if open_e else sx - INSET
    y0, y1 = INSET, sy - INSET

    # Wall body (hollow shell on exposed faces, open on joining sides).
    for z in range(0, CORNICE_Z):
        for x in range(x0, x1):
            for y in range(y0, y1):
                on_s = y == y0
                on_n = y == y1 - 1
                on_w = not open_w and x == x0
                on_e = not open_e and x == x1 - 1
                if not (on_s or on_n or on_w or on_e):
                    continue
                is_pil = pilaster and (on_s or on_n) and (2 <= x <= 5)
                pil_edge = is_pil and x in (2, 5)
                end_pil = (not open_e and x >= x1 - 3 and (on_s or on_n or on_e)) or (
                    not open_w and x < x0 + 3 and (on_s or on_n or on_w)
                )
                end_edge = (not open_e and x == x1 - 3) or (not open_w and x == x0 + 2)
                c = _wall_color(
                    x, y, z, (on_s, on_n, on_w, on_e),
                    pilaster=(is_pil or end_pil),
                    pilaster_edge=(pil_edge or end_edge),
                )
                grid[(x, y, z)] = c

    # Raised pilaster relief (1 voxel proud on south/north faces).
    if pilaster:
        for z in range(0, CORNICE_Z):
            for x in range(2, 6):
                c = 6 if x in (2, 5) else (14 if z == 0 else (13 if z < 3 else 4))
                grid[(x, 0, z)] = c
                grid[(x, sy - 1, z)] = c

    # Overhanging orange coping (z = 32..39).
    for z in range(CORNICE_Z, sz):
        for x in range(sx):
            for y in range(sy):
                on_s = y == 0
                on_n = y == sy - 1
                on_w = not open_w and x == 0
                on_e = not open_e and x == sx - 1
                on_top = z == sz - 1
                on_bot = z == CORNICE_Z
                if not (on_s or on_n or on_w or on_e or on_top or on_bot):
                    continue
                on_outer = on_s or on_n or on_w or on_e
                inner_panel = (
                    (2 <= y <= sy - 3)
                    and (open_w or x >= 2)
                    and (open_e or x <= sx - 3)
                )
                grid[(x, y, z)] = _cornice_color(x, y, z, on_outer, inner_panel)

    return sx, sy, sz, grid


def build_ns():
    sx, sy, sz = 2 * TILE, TILE, SZ
    grid = {}
    x0, x1 = INSET, sx - INSET

    for z in range(0, CORNICE_Z):
        for x in range(x0, x1):
            for y in range(sy):
                on_w = x == x0
                on_e = x == x1 - 1
                if not (on_w or on_e):
                    continue
                grid[(x, y, z)] = _wall_color(x, y, z, (False, False, on_w, on_e))

    for z in range(CORNICE_Z, sz):
        for x in range(sx):
            for y in range(sy):
                on_w = x == 0
                on_e = x == sx - 1
                on_top = z == sz - 1
                on_bot = z == CORNICE_Z
                if not (on_w or on_e or on_top or on_bot):
                    continue
                on_outer = on_w or on_e
                inner_panel = 2 <= x <= sx - 3
                grid[(x, y, z)] = _cornice_color(x, y, z, on_outer, inner_panel)

    return sx, sy, sz, grid


def build_corner_nw():
    """2x3 NW outer corner: joins N-S wall on South (y=0) and E-W wall on East (x=15)."""
    sx, sy, sz = 2 * TILE, 3 * TILE, SZ
    grid = {}
    x0, y1 = INSET, sy - INSET

    # Wall body: exposed on West (x=x0) and North (y=y1-1); the SE notch stays
    # flush because y=0 meets the N-S run and x=15 meets the E-W run.
    for z in range(0, CORNICE_Z):
        for x in range(x0, sx):
            for y in range(0, y1):
                on_w = x == x0
                on_n = y == y1 - 1
                on_s_inner = y == INSET and x == sx - 1  # meets E-W south face at x=15
                if not (on_w or on_n or on_s_inner):
                    continue
                grid[(x, y, z)] = _wall_color(x, y, z, (on_s_inner, on_n, on_w, False))

    for z in range(CORNICE_Z, sz):
        for x in range(sx):
            for y in range(sy):
                on_w = x == 0
                on_n = y == sy - 1
                on_top = z == sz - 1
                on_bot = z == CORNICE_Z
                if not (on_w or on_n or on_top or on_bot):
                    continue
                on_outer = on_w or on_n
                inner_panel = x >= 2 and y <= sy - 3
                grid[(x, y, z)] = _cornice_color(x, y, z, on_outer, inner_panel)

    return sx, sy, sz, grid


def build_corner_sw():
    """2x8 SW outer corner: north part (y=24..63) continues N-S wall, south part (y=0..23) turns East."""
    sx, sy, sz = 2 * TILE, 8 * TILE, SZ
    grid = {}
    x0, x1 = INSET, sx - INSET
    y0 = INSET
    ew_top_y = 3 * TILE  # y=0..23 is the 3-tile-deep E-W join; y=24..55 continues N-S

    for z in range(0, CORNICE_Z):
        for x in range(x0, sx):
            for y in range(y0, sy):
                in_ew = y < ew_top_y
                if not in_ew and x >= x1:
                    continue
                on_w = x == x0
                on_s = y == y0
                on_e_ns = (not in_ew) and (x == x1 - 1)
                on_n_ew = (y == ew_top_y - 1) and (x >= x1 - 1)
                if not (on_w or on_s or on_e_ns or on_n_ew):
                    continue
                is_pil = (x < x0 + 3) and (on_w or on_s) and (y < y0 + 6)
                pil_edge = is_pil and (x == x0 + 2 and on_s)
                grid[(x, y, z)] = _wall_color(
                    x, y, z, (on_s, on_n_ew, on_w, on_e_ns),
                    pilaster=is_pil, pilaster_edge=pil_edge,
                )

    for z in range(CORNICE_Z, sz):
        for x in range(sx):
            for y in range(sy):
                in_ew = y < ew_top_y
                on_w = x == 0
                on_s = y == 0
                on_e_ns = (not in_ew) and (x == sx - 1)
                on_top = z == sz - 1
                on_bot = z == CORNICE_Z
                if not (on_w or on_s or on_e_ns or on_top or on_bot):
                    continue
                on_outer = on_w or on_s or on_e_ns
                inner_panel = (
                    x >= 2
                    and y >= 2
                    and (in_ew or x <= sx - 3)
                )
                grid[(x, y, z)] = _cornice_color(x, y, z, on_outer, inner_panel)

    return sx, sy, sz, grid


def build_ns_end():
    """2x8 south end of a N-S wall, closed by a face with a pilaster at each corner."""
    sx, sy, sz = 2 * TILE, 8 * TILE, SZ
    grid = {}
    x0, x1 = INSET, sx - INSET
    for z in range(0, CORNICE_Z):
        for x in range(x0, x1):
            for y in range(INSET, sy):
                on_w, on_e, on_s = x == x0, x == x1 - 1, y == INSET
                if not (on_w or on_e or on_s):
                    continue
                post = y < INSET + 4 and (x < x0 + 3 or x >= x1 - 3)
                edge = post and on_s and x in (x0 + 2, x1 - 3)
                grid[x, y, z] = _wall_color(x, y, z, (on_s, False, on_w, on_e), pilaster=post, pilaster_edge=edge)
    for z in range(CORNICE_Z, sz):
        for x in range(sx):
            for y in range(sy):
                on_outer = x in (0, sx - 1) or y == 0
                if not (on_outer or z in (sz - 1, CORNICE_Z)):
                    continue
                grid[x, y, z] = _cornice_color(x, y, z, on_outer, 2 <= x <= sx - 3 and y >= 2)
    return sx, sy, sz, grid


def wall_run(count, pilaster=-1, end_e=False):
    plain = build_ew()
    detail = build_ew(pilaster=True)
    end = build_ew(open_e=False)
    grid = {}
    for i in range(count):
        section = end if end_e and i == count - 1 else detail if i == pilaster else plain
        for (x, y, z), color in section[3].items():
            grid[i*TILE+x, y, z] = color
    return count*TILE, plain[1], SZ, grid


def paving(width, depth, pitch=TILE):
    grid = {}
    for x in range(width):
        for y in range(depth):
            grid[x, y, 0] = 5 if x % pitch == 0 or y % pitch == pitch-1 else 4
    return width, depth, 1, grid


def build_passage():
    """The park path passes under a continuous coping between two jambs."""
    sx, sy, sz, grid = build_ew(pilaster=True)
    _, _, _, plain = build_ew()
    arch = {}
    for i, section in enumerate((grid, plain, plain, grid)):
        for (x, y, z), color in section.items():
            if i in (0, 3) or z >= STRIP_Z:
                arch[i*sx+x, y, z] = color
    for z in range(STRIP_Z):
        for y in range(INSET, sy-INSET):
            for x in (sx-1, 3*sx):
                arch[x, y, z] = 5 if z >= 3 else 14
    for x in range(sx, 3*sx):
        for y in range(INSET, sy-INSET):
            arch[x, y, STRIP_Z] = 2
    return 4*sx, sy, sz, arch


def build_bench():
    """5x2-tile orange slab bench: the game draws it as a seat over the wall's foot
    row, a front band and two pairs of stubby legs on the 2 walk-blocked rows."""
    sx, sy, sz = 5 * TILE, 2 * TILE, 14
    grid = {}
    seat_z = 9  # slab z = 9..13
    for z in range(seat_z, sz):
        for x in range(1, sx - 1):
            for y in range(1, sy - 1):
                edge = x in (1, sx - 2) or y in (1, sy - 2)
                if z == sz - 1:
                    c = 9 if edge else 7
                elif z == seat_z:
                    c = 10
                else:
                    c = 8 if edge else 7
                grid[(x, y, z)] = c
    for lx in (3, 4, sx - 5, sx - 4):
        for ly in (2, 3, sy - 4, sy - 3):
            for z in range(0, seat_z):
                grid[(lx, ly, z)] = 8 if z else 10
    return sx, sy, sz, grid


def build_bench_side():
    """2x3-tile side-on orange bench built facing east (backrest west); mirror_x faces west."""
    sx, sy, sz = 2 * TILE, 3 * TILE, 24
    grid = {}
    seat_z = 9  # slab z = 9..13, as the wall-side bench
    for z in range(seat_z, 14):
        for x in range(4, sx - 1):
            for y in range(1, sy - 1):
                edge = x in (4, sx - 2) or y in (1, sy - 2)
                if z == 13:
                    c = 9 if edge else 7
                elif z == seat_z:
                    c = 10
                else:
                    c = 8 if edge else 7
                grid[(x, y, z)] = c
    # Backrest: three slats with gaps, lit along the top, on two posts.
    for z in range(seat_z, sz):
        for x in range(1, 4):
            for y in range(1, sy - 1):
                post = y in (2, 3, sy - 4, sy - 3)
                if not post and z in (14, 18):
                    continue
                c = 9 if z == sz - 1 else (8 if x == 1 or post else 7)
                grid[(x, y, z)] = c
    for ly in (2, 3, sy - 4, sy - 3):
        for lx in (1, 2, 3, 12, 13):
            for z in range(0, seat_z):
                grid[(lx, ly, z)] = 8 if z else 10
    return sx, sy, sz, grid


def mirror_x(sx, sy, sz, grid):
    return sx, sy, sz, {(sx - 1 - x, y, z): c for (x, y, z), c in grid.items()}


def main():
    nw = build_corner_nw()
    sw = build_corner_sw()
    pieces = [
        ("assets/models/west_city/city_wall_park.vox", wall_run(30)),
        ("assets/models/west_city/city_wall_grove.vox", wall_run(12)),
        ("assets/models/west_city/city_wall_shops.vox", wall_run(15, 10)),
        ("assets/models/west_city/city_wall_garden.vox", wall_run(8, end_e=True)),
        ("assets/models/west_city/city_wall_ns_end.vox", build_ns_end()),
        ("assets/models/west_city/city_paving.vox", paving(160, 2)),
        ("assets/models/west_city/city_sidewalk.vox", paving(120, 2, 16)),
        ("assets/models/west_city/city_wall_passage.vox", build_passage()),
        ("assets/models/west_city/city_wall_ew.vox", build_ew(open_w=True, open_e=True, pilaster=False)),
        ("assets/models/west_city/city_wall_ew_pilaster.vox", build_ew(open_w=True, open_e=True, pilaster=True)),
        ("assets/models/west_city/city_wall_end_e.vox", build_ew(open_w=True, open_e=False, pilaster=False)),
        ("assets/models/west_city/city_wall_end_w.vox", build_ew(open_w=False, open_e=True, pilaster=False)),
        ("assets/models/west_city/city_wall_ns.vox", build_ns()),
        ("assets/models/west_city/city_wall_corner_nw.vox", nw),
        ("assets/models/west_city/city_wall_corner_ne.vox", mirror_x(*nw)),
        ("assets/models/west_city/city_wall_corner_sw.vox", sw),
        ("assets/models/west_city/city_wall_corner_se.vox", mirror_x(*sw)),
        ("assets/models/west_city/city_bench.vox", build_bench()),
        ("assets/models/west_city/city_bench_side_e.vox", build_bench_side()),
        ("assets/models/west_city/city_bench_side_w.vox", mirror_x(*build_bench_side())),
    ]
    for path, (sx, sy, sz, grid) in pieces:
        voxels = [(x, y, z, c) for (x, y, z), c in grid.items()]
        write_vox_list(path, sx, sy, sz, voxels, PALETTE)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {len(voxels)} voxels")


if __name__ == "__main__":
    main()
