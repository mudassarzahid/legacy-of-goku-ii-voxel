#!/usr/bin/env python3
"""Generate the fallen castle gate leaf for area 4/79 in assets/models/props/.

Replaces the ground-lying gate leaf with a flat slab so the height solver does
not extrude it upright alongside the touching turret wall.

Run from the repository root:
  python3 tools/assets/props/make_fallen_door.py
"""

import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox  # noqa: E402

OUT = os.path.join("assets", "models", "props", "fallen_castle_door.vox")
SX, SY, SZ = 32, 44, 5

# Sampled from the castle gate's wood planks and brass half-disc emblem.
PALETTE = [
    (96, 54, 24),     # 1 deep wood shadow / groove
    (139, 82, 41),    # 2 dark wood seam / side shade
    (164, 94, 41),    # 3 shaded plank
    (189, 106, 41),   # 4 main mid wood plank
    (205, 131, 82),   # 5 lit wood plank / worn board
    (222, 152, 102),  # 6 wood highlight / chamfer
    (196, 136, 46),   # 7 brass shadow
    (230, 164, 65),   # 8 brass shade
    (230, 189, 65),   # 9 brass mid
    (230, 238, 65),   # 10 brass highlight
]
(
    WOOD_DEEP,
    WOOD_DARK,
    WOOD_SHADE,
    WOOD_MID,
    WOOD_LIT,
    WOOD_HI,
    BRASS_DEEP,
    BRASS_SHADE,
    BRASS_MID,
    BRASS_HI,
) = range(1, 11)

PLANK_SEAMS = {5, 11, 17, 23, 28}


def build():
    data = bytearray(SX * SY * SZ)

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            data[z * SX * SY + y * SX + x] = c

    # Heavy timber slab (z = 0..3): slightly chamfered on north/south/east/west.
    for y in range(SY):
        for x in range(SX):
            edge_x = x == 0 or x == SX - 1
            edge_y = y == 0 or y == SY - 1
            seam = x in PLANK_SEAMS
            grain = h3(x, y // 4, 0, 73) % 5
            worn = 18 <= x <= 27 and 8 <= y <= 21

            for z in range(4):
                # Soften extreme outer corners on top layer.
                if z == 3 and edge_x and edge_y:
                    continue
                if z == 3 and seam and 2 <= y <= SY - 3:
                    # Plank seam recessed one voxel into the top face.
                    continue

                if z == 0:
                    c = WOOD_DEEP if (edge_x or edge_y) else WOOD_DARK
                elif z == 1:
                    c = WOOD_DARK if (edge_x or y <= 1) else WOOD_SHADE
                elif z == 2:
                    if seam:
                        c = WOOD_DEEP
                    elif y <= 1:
                        c = WOOD_DARK
                    elif edge_x or edge_y:
                        c = WOOD_SHADE
                    else:
                        c = WOOD_MID
                else:
                    # Top wood surface (z = 3).
                    if y == SY - 1 or x == 0:
                        c = WOOD_HI
                    elif y == 0 or x == SX - 1:
                        c = WOOD_DARK
                    elif y == 1 or y == SY - 2:
                        c = WOOD_SHADE if y == 1 else WOOD_LIT
                    elif worn:
                        c = WOOD_HI if grain == 0 else (WOOD_LIT if grain <= 3 else WOOD_MID)
                    else:
                        if x in (6, 12, 18, 24, 29):
                            c = WOOD_LIT if grain <= 2 else WOOD_MID
                        elif x in (4, 10, 16, 22, 27):
                            c = WOOD_SHADE if grain <= 2 else WOOD_MID
                        else:
                            c = WOOD_LIT if grain == 0 else (WOOD_SHADE if grain == 4 else WOOD_MID)
                put(x, y, z, c)

    # Raised semicircular brass door plate / handle on the west edge (x >= 0).
    cy = SY * 0.5
    r_outer = 9.0
    r_inner = 6.2
    for y in range(SY):
        for x in range(10):
            dx = x + 0.5
            dy = y + 0.5 - cy
            r = math.hypot(dx, dy)
            if r > r_outer:
                continue
            # Solid brass disc on z = 3 and raised rim/dome on z = 4.
            rim = r >= r_inner
            nw = dy > 0.0 and dx < 5.5
            se = dy < -2.0 or dx > 6.5
            if rim:
                put(x, y, 3, BRASS_SHADE if se else BRASS_MID)
                if r <= r_outer - 0.8:
                    put(x, y, 4, BRASS_HI if nw else (BRASS_SHADE if se else BRASS_MID))
            else:
                put(x, y, 3, BRASS_DEEP if r > r_inner - 1.2 else BRASS_MID)
                if r <= r_inner - 1.5:
                    put(x, y, 4, BRASS_HI if nw else BRASS_MID)

    # Iron/wood corner nail studs along top and bottom end-beams.
    for ny in (3, SY - 4):
        for nx in (2, 8, 14, 20, 25, 30):
            put(nx, ny, 3, WOOD_DEEP)

    return data


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    write_vox(OUT, SX, SY, SZ, build(), PALETTE)
    print(f"wrote {OUT} ({SX}x{SY}x{SZ})")


if __name__ == "__main__":
    main()
