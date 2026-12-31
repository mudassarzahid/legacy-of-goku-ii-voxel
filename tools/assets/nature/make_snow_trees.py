#!/usr/bin/env python3
"""Build snow-laden variants of the mountain pine and autumn oak."""
import sys
from pathlib import Path

from make_trees import OAK_PALETTE, PINE_PALETTE, build_oak, build_pine, smooth_noise3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

# The snow line leaves the copper undersides of the leaf clusters visible.
WINTER_OAK = [(55, 35, 29), (78, 42, 21), (115, 57, 14), (150, 73, 16),
              (184, 86, 13), (216, 107, 12), (244, 136, 19), (255, 164, 40),
              (255, 197, 90), (255, 228, 166)] + OAK_PALETTE[10:]
SNOW = [(107, 139, 173), (144, 178, 210), (178, 207, 233),
        (209, 232, 247), (235, 248, 255), (255, 255, 255)]


def snow_cover(model, palette, seed, pine):
    # Read the original shell so added snow cannot shade the next branch.
    sx, sy, sz, skin = model
    stride = sx * sy
    out = bytearray(skin) + bytearray(4 * stride)
    first = len(palette) + 1
    for y in range(sy):
        for x in range(sx):
            above = sz + 30
            for z in reversed(range(sz)):
                i = z * stride + y * sx + x
                if not skin[i]:
                    continue
                gap = above - z
                above = z
                if gap < 4 or skin[i] > 10:
                    continue
                # A pine catches snow tier by tier, while the oak collects a
                # continuous, deeper blanket on the exposed crown.
                exposed = gap >= 12
                if not pine and not exposed:
                    continue
                drift = smooth_noise3(x, y, z, 6, seed)
                depth = round((1.6 if pine else 3.1) + 2.4 * drift - (0 if exposed else 1))
                if depth < 1:
                    continue
                light = drift + (sx / 2 - x) / sx + h3(x, y, z, seed) * 0.6
                for dz in range(min(depth, 4, gap - 2) + 1):
                    edge = min(2, depth - dz)
                    shade = round(4 + light - edge - (0 if exposed else 1))
                    out[i + dz * stride] = first + clamp(shade, 0, len(SNOW) - 1)
    return sx, sy, sz + 4, out


def main():
    folder = Path("assets/models/nature")
    for name, build, palette, seed in (("pine", build_pine, PINE_PALETTE, 151),
                                       ("oak", build_oak, WINTER_OAK, 359)):
        for variant, suffix in enumerate("ab"):
            key = seed + variant * 106
            model = snow_cover(build(key, variant), palette, key, name == "pine")
            path = folder / f"snow_{name}_{suffix}.vox"
            print(path, write_vox(str(path), *model, palette + SNOW))


if __name__ == "__main__":
    main()
