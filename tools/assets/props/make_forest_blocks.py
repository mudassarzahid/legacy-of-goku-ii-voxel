#!/usr/bin/env python3
"""Square pale stone breakables in the autumn forest, two voxels per pixel."""
import sys
from itertools import pairwise
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, hollow_interior, write_vox  # noqa: E402

STONE = [(65, 65, 68), (90, 90, 94), (115, 115, 118), (148, 148, 150),
         (172, 172, 174), (197, 197, 197), (222, 222, 222), (255, 255, 246)]


def fracture():
    # Unroll the upper and front faces across their shared lip. The fissure
    # turns at the lip and narrows as it runs down the block.
    points = [(-62, 16), (-49, 23), (-40, 22), (-37, 33), (-31, 39),
              (-18, 46), (-10, 43), (0, 40), (8, 44), (15, 41), (23, 42)]
    return {s: round(x + (xx - x) * (s - a) / (b - a))
            for (a, x), (b, xx) in pairwise(points)
            for s in range(a, b)}


def build(stack):
    # The 32px-wide sprite holds either a single broad stone or three half-width
    # stones. The top course bridges the joint in the lower pair.
    width, height = (32, 22) if stack else (62, 38)
    offsets = [(0, 0), (width, 0), (width // 2, height)] if stack else [(0, 0)]
    size = (2 * width, width, 2 * height) if stack else (width, width, height)
    sx, sy, sz = size
    data = bytearray(sx * sy * sz)
    crack = {} if stack else fracture()
    bevel = 2 if stack else 3
    for x0, z0 in offsets:
        for z in range(height):
            top = height - 1 - z
            for y in range(width):
                line = crack.get(top - y, -10)
                for x in range(width):
                    u, v = x + x0, z + z0
                    dx = min(x, width - x - 1)
                    dy = min(y, width - y - 1)
                    dz = min(top, z)
                    edge = min(dx + dy, dx + dz, dy + dz)
                    chip = h3(u // 5, y // 5, v // 5)
                    if edge < bevel + 2 * (chip > 0.88) or dx + dy + dz < 3 * bevel:
                        continue
                    cut = abs(x - line)
                    if cut + min(y, top) < 2:
                        continue
                    grain = h3(u // 7, y // 7, v // 6) + h3(u, y, v) - 1
                    tone = 6.8 if top <= bevel else 5.3
                    tone += (edge == bevel) - (z < 3)
                    if min(y, top) <= bevel:
                        tone += -4 if cut < 2 else int(cut == 2)
                    data[(v * sy + y) * sx + u] = clamp(round(tone + 1.5 * grain), 1, len(STONE))
    name = "forest_block_stack" if stack else "forest_block"
    path = Path("assets/models/props") / f"{name}.vox"
    print(path, write_vox(str(path), *size, hollow_interior(*size, data), STONE))


if __name__ == "__main__":
    build(False)
    build(True)
