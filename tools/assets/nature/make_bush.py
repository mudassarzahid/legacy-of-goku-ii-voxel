#!/usr/bin/env python3
"""Generate the wasteland leafy bush (assets/models/nature/bush_wasteland.vox).

Run from the repository root:
  python3 tools/assets/nature/make_bush.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox  # noqa: E402

OUT = os.path.join("assets", "models", "nature", "bush_wasteland.vox")
SX, SY, SZ = 28, 16, 14

# The bush's greens, darkest to brightest, then the saturated blade greens.
PALETTE = [
    (24, 65, 0),     # 1 deep shade inside the clumps
    (41, 65, 32),    # 2 shade
    (65, 106, 0),    # 3 dark leaf
    (98, 131, 0),    # 4 leaf
    (123, 148, 0),   # 5 olive leaf
    (139, 180, 41),  # 6 lit leaf
    (172, 213, 65),  # 7 sunlit leaf
    (205, 238, 65),  # 8 leaf tip highlight
    (0, 123, 0),     # 9 blade green
    (0, 156, 0),     # 10 bright blade green
    (32, 164, 65),   # 11 cool blade green
]

# Leafy lobes (cx, cy, cz, rx, ry, rz) in voxel units: a crown in the middle,
# lower clumps at the sides and the front, one behind.
LOBES = [
    (14.0, 8.5, 3.5, 8.5, 6.6, 6.4),
    (7.0, 8.0, 2.5, 6.0, 5.7, 5.0),
    (21.0, 8.0, 3.0, 6.5, 5.7, 5.5),
    (10.0, 4.5, 1.5, 5.0, 4.1, 3.9),
    (18.5, 4.5, 2.0, 5.0, 4.1, 4.2),
    (14.0, 11.5, 3.5, 7.0, 4.1, 5.5),
]

# Leaf tips rising from the crown (x, y, extra height): the picture's spikes.
TIPS = [(13, 9, 3), (14, 8, 2), (20, 10, 2), (8, 9, 2), (17, 7, 2), (11, 7, 1), (22, 7, 1)]


def field(x, y, z):
    """Smallest normalised lobe distance at a voxel centre (< 1 inside)."""
    best = 9.0
    for cx, cy, cz, rx, ry, rz in LOBES:
        dx, dy, dz = (x - cx) / rx, (y - cy) / ry, (z - cz) / rz
        best = min(best, math.sqrt(dx * dx + dy * dy + dz * dz))
    return best


def clump_noise(x, y, z):
    """Leaf clumps about 3 voxels across: one random value per clump cell."""
    return h3(x // 3, y // 3, z // 3, 11)


def build():
    data = bytearray(SX * SY * SZ)
    solid = set()
    for z in range(SZ):
        for y in range(SY):
            for x in range(SX):
                px, py, pz = x + 0.5, y + 0.5, z + 0.5
                # Ragged leafy surface: clumps push out or in by up to ~1 voxel.
                limit = 1.0 + (clump_noise(x, y, z) - 0.5) * 0.24 + (h3(x, y, z, 3) - 0.5) * 0.10
                if field(px, py, pz) < limit:
                    solid.add((x, y, z))
    # Leaf tips on the crown.
    for tx, ty, extra in TIPS:
        top = max((z for z in range(SZ) if (tx, ty, z) in solid), default=-1)
        for z in range(top + 1, min(SZ, top + 1 + extra)):
            solid.add((tx, ty, z))

    def exposed(x, y, z):
        for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)):
            if (x + dx, y + dy, z + dz) not in solid:
                return True
        return False

    for (x, y, z) in solid:
        if not exposed(x, y, z):
            c = 1
        else:
            # Brighter up the crown and on clumps facing up; the renderer adds
            # the sun, corner occlusion and self-shadow on top.
            up = 1.0 if (x, y, z + 1) not in solid else 0.0
            t = 0.12 + 0.50 * (z / (SZ - 1)) + 0.18 * up
            t += (clump_noise(x, y, z) - 0.5) * 0.45 + (h3(x, y, z, 7) - 0.5) * 0.20
            if z <= 1:
                t -= 0.25
            t = max(0.0, min(0.999, t))
            c = 1 + int(t * 8)  # 1..8
            if 3 <= c <= 6 and h3(x, y, z, 5) < 0.14:
                c = 9 + int(h3(x, y, z, 6) * 3)  # 9..11
        data[z * SX * SY + y * SX + x] = c
    return data


def main():
    n = write_vox(OUT, SX, SY, SZ, build(), PALETTE)
    print(f"wrote {OUT}: {SX}x{SY}x{SZ}, {n} voxels")


if __name__ == "__main__":
    main()
