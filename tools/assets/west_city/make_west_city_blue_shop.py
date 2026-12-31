#!/usr/bin/env python3
"""Generate West City's blue-roofed shop (area 4/2) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_blue_shop.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import fill_box, hollow_interior, write_vox  # noqa: E402

SIZE = (176, 184, 94)
PALETTE = [
    (246, 238, 230), (226, 218, 210), (255, 255, 255),  # cream, trim, white
    (189, 189, 189), (123, 123, 123), (49, 49, 65),     # steel
    (57, 57, 255), (115, 115, 255), (148, 148, 255),   # roof, rim, highlight
    (0, 0, 146), (32, 32, 77), (25, 25, 42),           # fascia, frame, doorway
    (32, 98, 255), (32, 156, 255), (32, 213, 255),     # glass (13-17)
    (90, 255, 255), (180, 246, 255),
    (206, 35, 29), (255, 96, 24), (255, 189, 32),      # wall panel
]


def build():
    grid = bytearray(math.prod(SIZE))

    def box(x0, x1, y0, y1, z0, z1, color):
        fill_box(grid, *SIZE, x0, x1, y0, y1, z0, z1, color)

    def slab(inset, radius, bottom, top, color):
        # Concentric rounded courses keep the eave profile around all four corners.
        for y in range(inset, SIZE[1] - inset):
            dy = max(0, radius + inset - min(y, SIZE[1] - 1 - y))
            edge = inset + radius - round(math.sqrt(radius**2 - dy**2))
            box(edge, SIZE[0] - 1 - edge, y, y, bottom, top, color)

    slab(2, 7, 0, 2, 4)
    slab(2, 7, 3, 74, 1)
    slab(2, 7, 75, 78, 2)
    slab(2, 7, 79, 79, 5)
    slab(0, 9, 80, 81, 10)
    slab(0, 9, 82, 85, 8)
    slab(1, 8, 86, 86, 9)
    slab(2, 7, 87, 87, 8)
    slab(6, 6, 87, 87, 7)
    box(138, 142, 0, 0, 83, 84, 10)

    # Round silver vent just inside the north-west lip.
    for z, radius, color in [(88, 9, 10), (89, 8, 5), (90, 8, 4),
                             (91, 8, 4), (92, 7, 3), (93, 6, 4)]:
        for dy in range(-radius, radius + 1):
            dx = math.isqrt(radius**2 - dy**2)
            box(24 - dx, 24 + dx, 170 + dy, 170 + dy, z, z, color)

    # The upper storey bridges the entrance. Leave the walkable strip clear
    # all the way to the inset portal, including its two step-backs.
    box(40, 151, 0, 15, 0, 41, 0)
    box(40, 151, 16, 16, 0, 41, 4)
    box(53, 82, 15, 32, 0, 37, 5)
    box(54, 81, 14, 31, 0, 36, 3)
    box(56, 79, 14, 32, 0, 34, 0)
    box(56, 79, 17, 32, 0, 0, 4)
    # The game's own glass doors stand at y=16; behind them the two-cell vestibule.
    entrances.ajar(entrances.indexed(grid, *SIZE[:2], PALETTE), 56, 17, 24, 35, 15, entrances.TILES,
                   leaf=entrances.STEEL)
    box(52, 83, 7, 16, 38, 40, 2)
    box(54, 81, 8, 8, 39, 39, 10)
    box(58, 77, 9, 12, 37, 37, 3)

    # Six recessed display bays. The two outer panes are plain glass and
    # the centre four have stacked cyan displays behind dark mullions.
    for bay in range(6):
        x = 16 + 24 * bay
        box(x, x + 23, 1, 2, 48, 79, 3)
        box(x + 1, x + 22, 1, 1, 49, 78, 10)
        for u in range(2, 22):
            for h in range(50, 78):
                stripe = (u - h // 3) % 22
                shade = 13 if stripe < 10 else 14 if stripe < 17 else 15
                box(x + u, x + u, 1, 1, h, h, shade)
        if bay in (0, 5):
            continue
        for base in (50, 64):
            margin = 6 if base == 64 and bay in (1, 4) else 3
            left, right = x + margin, x + 23 - margin
            box(left, right, 0, 1, base, base + 13, 11)
            box(left + 1, right - 1, 0, 0, base + 1, base + 12, 8)
            box(left + 2, right - 2, 0, 0, base + 3, base + 11, 15)
            box(left + 3, right - 3, 0, 0, base + 4, base + 10, 16)
            box(left + 3, left + 5, 0, 0, base + 8, base + 10, 17)

    # Red and gold panel set into the broad west pillar.
    box(10, 29, 0, 1, 12, 31, 18)
    box(11, 28, 0, 0, 13, 30, 19)
    box(12, 27, 0, 0, 14, 23, 10)
    box(12, 27, 0, 0, 24, 27, 20)
    box(16, 23, 0, 0, 18, 26, 6)
    box(18, 21, 0, 0, 24, 24, 3)
    return hollow_interior(*SIZE, grid)


if __name__ == "__main__":
    path = "assets/models/west_city/west_city_blue_shop.vox"
    count = write_vox(path, *SIZE, build(), PALETTE + entrances.COLORS)
    print(f"wrote {path}, {count} voxels")
