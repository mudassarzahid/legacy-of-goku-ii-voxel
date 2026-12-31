#!/usr/bin/env python3
"""Generate the terrace handrail on the road out of West City (area 4/50), bound in assets/packs/west_city/terrace.ini.

Run from the repository root:
  python3 tools/assets/west_city/make_terrace_rail.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox_list  # noqa: E402

OUT = Path(__file__).resolve().parents[3] / "assets/models/west_city/city_terrace_rail.vox"
PALETTE = [(255, 255, 255), (222, 222, 226), (156, 156, 162), (74, 74, 82)]
WHITE, PALE, GREY, DARK = 1, 2, 3, 4
SX, SY, SZ = 166, 56, 16
RAIL = SZ - 3  # its underside


def main():
    grid = {}

    def rail(x0, x1, y0, y1):
        for x in range(x0, x1):
            for y in range(y0, y1):
                edge = x in (x0, x1 - 1) or y in (y0, y1 - 1)
                grid[x, y, RAIL] = GREY
                grid[x, y, RAIL + 1] = PALE if edge else WHITE
                grid[x, y, RAIL + 2] = WHITE

    def post(x, y):
        for z in range(RAIL):
            for dx in range(2):
                for dy in range(2):
                    grid[x + dx, y + dy, z] = DARK if z == RAIL - 1 else GREY if dx or z == 0 else WHITE

    front = 8  # of the long run; the last piece stands at 0
    rail(0, 3, front, SY)
    rail(0, 155, front, front + 4)
    rail(152, 155, 0, front + 4)
    rail(152, SX, 0, 4)
    for x in range(1, 150, 8):
        post(x, front + 1)
    for y in range(front + 9, SY - 2, 8):
        post(1, y)
    for x in (153, 161):
        post(x, 1)
    write_vox_list(str(OUT), SX, SY, SZ, [(x, y, z, c) for (x, y, z), c in grid.items()], PALETTE)
    print(f"{OUT.name}: {SX}x{SY}x{SZ}, {len(grid)} voxels")


if __name__ == "__main__":
    main()
