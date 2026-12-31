#!/usr/bin/env python3
"""Generate the horned, moss-covered stone beside the jungle path.

Run from the repository root:
  python3 tools/assets/nature/make_moss_stone.py
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h2, h3, hollow_interior, write_vox  # noqa: E402

SX, SY, SZ = 56, 32, 68
PALETTE = [
    (65, 65, 65), (90, 90, 90), (123, 123, 123), (156, 156, 156),
    (189, 189, 189), (222, 222, 222),
    (98, 74, 65), (131, 106, 82), (164, 131, 106), (205, 172, 148),
    (41, 65, 32), (65, 106, 0), (98, 131, 0), (139, 164, 32),
]
STONE, BROWN, MOSS = 1, 7, 11
# The art's light comes from the upper south-west.
LIGHT = (-0.4, -0.5, 0.77)

# Plane normals of a faceted chunk: faces, edges and corners of a cube.
DIRS = []
for _i in range(-1, 2):
    for _j in range(-1, 2):
        for _k in range(-1, 2):
            if _i or _j or _k:
                _n = math.sqrt(_i * _i + _j * _j + _k * _k)
                DIRS.append((_i / _n, _j / _n, _k / _n, _i * _i + _j * _j + _k * _k))


def main():
    solid = bytearray(SX * SY * SZ)
    tint = bytearray(SX * SY * SZ)

    def put(x, y, z, t=0):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            solid[(z * SY + y) * SX + x] = 1
            tint[(z * SY + y) * SX + x] = t

    def chunk(cx, cy, cz, rx, ry, rz, seed, t=0):
        # Intersected half-spaces with jittered offsets, turned a little about
        # z, cut irregular flat facets where ellipsoids read as a smooth pill.
        cuts = []
        for i, (nx, ny, nz, kind) in enumerate(DIRS):
            base = (0.97, 1.03, 1.14)[kind - 1]
            cuts.append((nx, ny, nz, base + 0.24 * (h2(i, seed, 7) - 0.5)))
        turn = 0.8 * (h2(seed, 3) - 0.5)
        cs, sn = math.cos(turn), math.sin(turn)
        reach = max(rx, ry) + 1
        for z in range(max(0, cz - rz), min(SZ, cz + rz + 1)):
            qz = (z - cz) / rz
            for y in range(max(0, cy - reach), min(SY, cy + reach + 1)):
                for x in range(max(0, cx - reach), min(SX, cx + reach + 1)):
                    qx = (cs * (x - cx) + sn * (y - cy)) / rx
                    qy = (cs * (y - cy) - sn * (x - cx)) / ry
                    if all(nx * qx + ny * qy + nz * qz <= d for nx, ny, nz, d in cuts):
                        put(x, y, z, t)

    # Broad flared base, a narrower waist, then the chest and head.
    chunk(24, 15, 4, 20, 13, 5, 1)
    chunk(24, 15, 13, 18, 12, 11, 2)
    chunk(23, 15, 32, 13, 10, 10, 3)
    chunk(27, 15, 45, 16, 11, 9, 4)
    chunk(26, 16, 55, 14, 10, 6, 5)
    # West shoulder bulging out to a blunt point.
    chunk(13, 13, 45, 10, 9, 8, 6)
    chunk(5, 11, 45, 5, 5, 5, 7)
    chunk(2, 10, 43, 2, 3, 3, 8)
    # Beak: a wedge tapering east from the head, drooping toward its tip.
    for x in range(36, SX - 2):
        t = (x - 36) / (SX - 39)
        hz, hy, cz = 8 * (1 - t) + 0.6, 9 * (1 - t) + 0.6, 54 - 3 * t
        for z in range(int(cz - hz), int(cz + hz) + 1):
            for y in range(int(13 - hy), int(13 + hy) + 1):
                dz, dy = abs(z - cz) / hz, abs(y - 13) / hy
                if max(dz, dy, (dz + dy) / 1.4) <= 1:
                    put(x, y, z, BROWN if dz < 0.5 and t > 0.2 else 0)
    # Horn rising back and west from the head; a small point on the crown.
    for i in range(24):
        t = i / 23
        r = max(1, round(6 * (1 - t) ** 0.8 + 0.4))
        chunk(round(16 - 6 * t), round(14 + 12 * t), round(54 + 12 * t), r, r, 2, 20 + i)
    for i in range(6):
        r = max(1, round(2 * (1 - i / 5) + 0.4))
        chunk(29, 19, 59 + i, r, r, 1, 40 + i)

    def full(x, y, z):
        return 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ and solid[(z * SY + y) * SX + x]

    data = bytearray(SX * SY * SZ)
    for z in range(SZ):
        for y in range(SY):
            for x in range(SX):
                if not full(x, y, z):
                    continue
                if all(full(x + a, y + b, z + c) for a, b, c in
                       ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))):
                    data[(z * SY + y) * SX + x] = STONE + 1
                    continue
                # Normal from the occupancy gradient keeps each facet flat-lit;
                # the same count darkens the creases into the art's outlines.
                gx = gy = gz = 0
                count = 0
                for c in range(-2, 3):
                    for b in range(-2, 3):
                        for a in range(-2, 3):
                            if full(x + a, y + b, z + c):
                                gx -= a
                                gy -= b
                                gz -= c
                                count += 1
                n = math.sqrt(gx * gx + gy * gy + gz * gz) or 1
                lum = (gx * LIGHT[0] + gy * LIGHT[1] + gz * LIGHT[2]) / n
                lum += 0.2 * (h3(x // 3, y // 3, z // 3) - 0.5) - 0.5 * max(0, count / 125 - 0.6)
                # Body stays 90..156; 189 only on the most sunward tops.
                level = 0 if lum < -0.15 else 1 if lum < 0.3 else 2 if lum < 0.72 else 3 if lum < 0.96 else 4
                k = (z * SY + y) * SX + x
                if tint[k] == BROWN:
                    data[k] = BROWN + clamp(level - 1, 0, 2)
                else:
                    data[k] = STONE + level

    # Moss: a ragged collar over the chest and vines hanging from it down the
    # south face, painted on the first stone met looking north. A few strands
    # wrap the west shoulder so the moss still reads from the side.
    def mossy(k, u, z):
        data[k] = MOSS + clamp(round(data[k] - STONE - 1 + h2(u, z, 13)), 0, 3)

    def hangs(strands, u, z):
        return any(z0 <= z <= z1 and abs(u - u0 - 1.6 * math.sin(z * 0.42 + p) - 0.08 * (z1 - z)) < 0.9
                   for u0, z1, z0, p in strands)

    south = [(9, 50, 20, 0.0), (14, 54, 2, 1.3), (19, 46, 8, 2.1), (24, 52, 0, 0.7),
             (29, 48, 14, 2.9), (33, 55, 4, 1.9), (37, 50, 24, 0.4), (21, 60, 40, 1.1)]
    west = [(8, 50, 16, 0.9), (15, 48, 30, 2.4), (21, 52, 6, 1.6)]
    for z in range(SZ):
        for x in range(SX):
            collar = 36 < z < 50 and h2(x // 2, z // 2, 11) + 0.4 * h2(x // 5, z // 4, 12) > 0.95
            if not (collar or hangs(south, x, z)):
                continue
            for y in range(SY):
                k = (z * SY + y) * SX + x
                if data[k]:
                    mossy(k, x, z)
                    break
        for y in range(SY):
            if not hangs(west, y, z):
                continue
            for x in range(SX):
                k = (z * SY + y) * SX + x
                if data[k]:
                    mossy(k, y + 64, z)
                    break

    out = "assets/models/nature/moss_stone.vox"
    count = write_vox(out, SX, SY, SZ, hollow_interior(SX, SY, SZ, data), PALETTE)
    print(f"{out}: {count} voxels")


if __name__ == "__main__":
    main()
