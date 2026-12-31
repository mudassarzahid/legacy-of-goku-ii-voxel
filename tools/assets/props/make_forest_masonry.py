#!/usr/bin/env python3
"""Mountain ruins in the autumn forest. Two voxels per game pixel."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, hollow_interior, write_vox  # noqa: E402

STONE = [(70, 38, 29), (94, 50, 29), (118, 63, 34), (142, 76, 37),
         (164, 92, 48), (181, 108, 61), (197, 126, 76), (215, 150, 100),
         (231, 173, 125), (244, 198, 149)]
SLATE = [(29, 28, 33), (45, 43, 46), (62, 60, 62), (81, 80, 83),
         (104, 104, 106), (129, 128, 128), (163, 159, 151)]


def save(name, size, data):
    path = Path("assets/models/props") / f"forest_{name}.vox"
    print(path, write_vox(str(path), *size, hollow_interior(*size, data), STONE + SLATE))


def sandstone(x, y, z, tone):
    grain = h3(x // 3, y // 3, z // 2) + h3(x, y, z) - 1
    return clamp(round(tone + 1.6 * grain), 1, len(STONE))


def pillar(broken, submerged=False):
    # The short column ends in a sheared course. The tall ones have a
    # ring of dark stone supporting a faceted conical finial.
    # Four tile rows disappear beneath the waterline in the flooded court.
    sink = 64 if submerged else 0
    size = 36, 36, (104 if broken else 152) - sink
    sx, sy, sz = size
    data = bytearray(sx * sy * sz)
    for y in range(sy):
        for x in range(sx):
            dx, dy = x + 0.5 - sx / 2, y + 0.5 - sy / 2
            radius = math.hypot(dx, dy)
            angle = math.atan2(dy, dx) / math.tau + 0.5
            top = int(92 + dx * 0.5 + 6 * h3(x // 4, y // 4, 0)) if broken else 120
            top -= sink
            for z in range(sz):
                if z >= top:
                    if broken:
                        break
                    facet = abs((angle * 10) % 1 - 0.5)
                    r = 17 if z < top + 5 else 16.5 * (sz - z) / 27
                    if radius * (1 - 0.10 * facet) > r:
                        continue
                    tone = 2 if z < top + 2 else 4 + int(facet * 5) - int(z == top + 5)
                    color = len(STONE) + tone
                else:
                    row, level = divmod(z, 12)
                    sector = (angle * 6 + 0.5 * (row % 2)) % 6
                    joint = level == 0 or sector % 1 < 0.065
                    bevel = level in (1, 11) or sector % 1 > 0.92
                    r = 15.5 + (z < 5) - joint - 0.6 * bevel
                    if radius > r + 0.5 * h3(x, y, z):
                        continue
                    tone = 5 + 2 * h3(int(sector), row, 0) - 3 * joint + (level == 11)
                    if broken and z >= top - 2:
                        tone = 8
                    color = sandstone(x, y, z, tone)
                data[(z * sy + y) * sx + x] = color
    name = "broken_column" if broken else "column"
    save("lake_" + name if submerged else name, size, data)


def rubble(name, blocks):
    # Broad sun-bleached upper faces, chipped arrises and darker bed joints.
    sx = max(x + w for x, y, z, w, depth in blocks)
    sy = max(y + depth for x, y, z, w, depth in blocks)
    sz = max(z + 16 for x, y, z, w, depth in blocks)
    data = bytearray(sx * sy * sz)
    for x0, y0, z0, width, depth in blocks:
        for z in range(16):
            for y in range(depth):
                for x in range(width):
                    edges = [min(x, width - x - 1), min(y, depth - 1 - y), min(z, 15 - z)]
                    chip = h3((x + x0) // 4, (y + y0) // 4, (z + z0) // 4)
                    if sum(edges) - max(edges) < 1 + 3 * (chip > 0.86):
                        continue
                    tone = 8.5 if z >= 14 else 6 - (z < 3)
                    i = ((z + z0) * sy + y + y0) * sx + x + x0
                    data[i] = sandstone(x, y, z, tone)
    save(name, (sx, sy, sz), data)


if __name__ == "__main__":
    pillar(False)
    pillar(True)
    pillar(False, submerged=True)
    pillar(True, submerged=True)
    rubble("brick", [(0, 0, 0, 32, 20)])
    rubble("brick_stack", [(0, 0, 0, 32, 20), (32, 1, 0, 32, 20), (16, 1, 16, 32, 20)])
    rubble("brick_pair", [(0, 0, 0, 16, 20), (16, 11, 0, 32, 20)])
    rubble("brick_end", [(0, 0, 0, 16, 36)])
    rubble("brick_heap", [(0, 0, 0, 32, 23), (32, 0, 0, 16, 22), (48, 1, 0, 32, 23),
                          (16, 23, 0, 32, 25), (32, 15, 16, 32, 20)])
    # Six surviving piers, joined by two staggered courses of side wall.
    court = [(x, y, 0, 32, 26) for x in (0, 64, 128) for y in (0, 112)]
    for x in (0, 144):
        for z, joints in [(0, (26, 54, 84, 112)), (16, (26, 40, 69, 98, 112))]:
            court.extend((x, a, z, 16, b - a) for a, b in zip(joints[:-1], joints[1:], strict=True))
    court.extend((x, y, 16, 32, 26) for x in (0, 64, 128) for y in (0, 112))
    rubble("lake_ruins", court)
