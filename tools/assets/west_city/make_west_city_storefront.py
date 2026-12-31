#!/usr/bin/env python3
"""Generate the West City storefront model behind the plaza palms into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_storefront.py
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox_list  # noqa: E402

# Sampled from the storefront's 2D art.
PALETTE = [
    (255, 238, 213),  # 1: cream wall
    (240, 220, 192),  # 2: cream wall shade
    (255, 255, 255),  # 3: pilaster
    (189, 189, 189),  # 4: pilaster edge
    (238, 115, 0),    # 5: cornice orange
    (205, 98, 0),     # 6: cornice shade
    (255, 172, 90),   # 7: cornice lip / peach strip
    (255, 206, 150),  # 8: peach under-strip
    (255, 0, 0),      # 9: window frame red
    (176, 0, 0),      # 10: window frame shade
    (60, 52, 58),     # 11: window glass dark
    (102, 102, 102),  # 12: window glass mid
    (248, 200, 210),  # 13: display goods pink
    (222, 222, 222),  # 14: base plinth
    (150, 70, 0),     # 15: cornice deep shade (underside)
]

TILE = 8
SX, SY, SZ = 15 * TILE, 3 * TILE, 5 * TILE
INSET = 2                    # walls stand this far inside the cornice
CORNICE_Z = SZ - 8           # cornice band: top 8 voxels
STRIP_Z = CORNICE_Z - 4      # peach strip under the cornice
WINDOWS = ((6, 34), (74, 102))   # vx ranges of the two display windows
WIN_Z = (6, 27)
PILASTERS = ((INSET, INSET + 6), (52, 58), (SX - INSET - 6, SX - INSET))


def build_storefront():
    grid = {}

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            grid[(x, y, z)] = c

    def in_ranges(v, ranges):
        return any(a <= v < b for a, b in ranges)

    # ---- Walls (shell only: the interior is never seen) ----
    x0, x1 = INSET, SX - INSET
    y0, y1 = INSET, SY - INSET
    for z in range(0, CORNICE_Z):
        for x in range(x0, x1):
            for y in range(y0, y1):
                if x not in (x0, x1 - 1) and y not in (y0, y1 - 1):
                    continue
                south = y == y0
                if z < 3:
                    c = 14
                elif z >= STRIP_Z:
                    c = 8 if z < CORNICE_Z - 1 else 7
                elif south and in_ranges(x, PILASTERS):
                    a, b = next(r for r in PILASTERS if r[0] <= x < r[1])
                    c = 4 if x in (a, b - 1) else 3
                else:
                    c = 2 if h3(x, y, z, 5) < 0.18 else 1
                put(x, y, z, c)

    # ---- Display windows on the south face: red frame, recessed glass ----
    for a, b in WINDOWS:
        for x in range(a, b):
            for z in range(WIN_Z[0], WIN_Z[1]):
                frame = x in (a, a + 1, b - 2, b - 1) or z in (WIN_Z[0], WIN_Z[0] + 1,
                                                              WIN_Z[1] - 2, WIN_Z[1] - 1)
                if frame:
                    put(x, y0, z, 10 if z < WIN_Z[0] + 2 or x >= b - 2 else 9)
                    continue
                grid.pop((x, y0, z), None)  # the glass sits two voxels in
                u = (x - a) / float(b - a)
                shelf = (z - WIN_Z[0]) % 7 == 0
                if shelf:
                    c = 14
                elif 0.2 < u < 0.8 and (z - WIN_Z[0]) % 7 in (2, 3, 4) and h3(x, 0, z, 9) < 0.6:
                    c = 13
                else:
                    c = 12 if (z + x) % 5 == 0 else 11
                put(x, y0 + 2, z, c)
                put(x, y0 + 1, z, 11 if c == 11 else 12)

    # ---- Cornice band and flat orange roof ----
    for z in range(CORNICE_Z, SZ):
        for x in range(0, SX):
            for y in range(0, SY):
                edge = x in (0, SX - 1) or y in (0, SY - 1)
                top = z == SZ - 1
                if not (edge or top):
                    continue
                if z == CORNICE_Z:
                    c = 15
                elif top:
                    rim = x < 2 or x >= SX - 2 or y < 2 or y >= SY - 2
                    c = 7 if rim and y < 2 else (6 if rim else (5 if h3(x, y, z, 3) > 0.12 else 6))
                elif z >= SZ - 3:
                    c = 5
                else:
                    c = 6
                put(x, y, z, c)

    voxels = [(x, y, z, c) for (x, y, z), c in grid.items()]
    return voxels


def main():
    voxels = build_storefront()
    out = "assets/models/west_city/west_city_storefront.vox"
    count = write_vox_list(out, SX, SY, SZ, voxels, PALETTE)
    print(f"wrote {out}: {SX}x{SY}x{SZ}, {count} voxels")


if __name__ == "__main__":
    main()
