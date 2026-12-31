#!/usr/bin/env python3
"""Generate the 64x64 level-gate boulder barricade (sprite b5b9aedc51724874).

Run from the repository root:
  python3 tools/assets/nature/make_level_gate_rocks.py
"""
import math
import sys
from pathlib import Path

from make_stones import LARGE_FACETS, MEDIUM_FACETS, SMALL_FACETS, build_boulder

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

SX, SY, SZ = 62, 38, 58

_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen

# Sampled from sprite b5b9aedc51724874 (indices 1..10).
PALETTE = [
    (32, 32, 65),     # 1: GBA deep indigo crevice shadow (sampled)
    (123, 49, 0),     # 2: GBA dark terracotta shade (sampled)
    (131, 82, 24),    # 3: GBA warm ochre shadow (sampled)
    (148, 98, 41),    # 4: GBA mid-dark earthy sandstone (sampled)
    (180, 98, 57),    # 5: GBA main terracotta rock midtone (sampled)
    (197, 148, 82),   # 6: GBA warm golden-ochre rock (sampled)
    (205, 131, 98),   # 7: GBA warm salmon-tan rock (sampled)
    (230, 156, 131),  # 8: GBA sunlit rosy-tan rock face (sampled)
    (255, 189, 172),  # 9: GBA bright peach sunlit rim (sampled)
    (246, 222, 172),  # 10: GBA pale cream-gold crown highlight (sampled)
]


def add_monolith(data, cx, cy, rx, ry, height, seed):
    """Sculpt a tall fluted rounded sandstone monolith pillar matching the GBA gate art."""
    x0 = max(0, int(math.floor(cx - rx - 2)))
    x1 = min(SX, int(math.ceil(cx + rx + 2)))
    y0 = max(0, int(math.floor(cy - ry - 2)))
    y1 = min(SY, int(math.ceil(cy + ry + 2)))
    z1 = min(SZ, int(math.ceil(height)))
    for z in range(z1):
        fz = (z + 0.5) / float(height)
        # Taper gently upward, rounding smoothly over the top 22% into a dome cap.
        if fz > 0.76:
            t = (fz - 0.76) / 0.24
            dome = math.sqrt(max(0.0, 1.0 - t * t))
        else:
            dome = 1.0 - 0.14 * fz
        # Slight sturdy base flare near the ground.
        flare = 1.0 + 0.08 * max(0.0, 1.0 - fz / 0.22)
        srx = rx * dome * flare
        sry = ry * dome * flare
        if srx < 0.8 or sry < 0.8:
            continue
        for y in range(y0, y1):
            for x in range(x0, x1):
                dx = (x + 0.5 - cx) / srx
                dy = (y + 0.5 - cy) / sry
                angle = math.atan2(dy, dx)
                # Vertical rock flutes / clefts along the column shaft (weaker on crown).
                shaft = clamp((0.86 - fz) / 0.30, 0.0, 1.0)
                flute = (math.sin(angle * 7.0 + seed * 1.3) * 0.065 +
                         math.sin(angle * 13.0 - seed * 0.7) * 0.035) * shaft
                rough = (h3(x // 2, y // 2, z // 3, seed) - 0.5) * 0.06
                r = math.sqrt(dx * dx + dy * dy)
                if r + flute + rough > 1.0:
                    continue
                # Normal vector combining radial shaft + dome crown slope.
                nx = dx
                ny = dy
                nz = 0.22 if fz <= 0.76 else 0.22 + 2.2 * ((fz - 0.76) / 0.24)
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                nx, ny, nz = nx / nl, ny / nl, nz / nl

                ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
                # Vertical groove darkening where flute recesses sit.
                groove = clamp(-flute * 5.0, 0.0, 0.35)
                # Horizontal crown strata rim line near top of monolith.
                strata = 0.18 if abs(fz - 0.80) < 0.035 and ny < 0.3 else 0.0
                grain = (h3(x, y, z, seed + 41) - 0.5) * 0.10
                base_ao = 0.22 * max(0.0, 1.0 - fz / 0.18)
                shade = 0.54 + 0.44 * ndotl - groove - strata - base_ao + grain
                if fz > 0.84 and ndotl > 0.15:
                    shade += 0.14
                idx = int(round(clamp(shade, 0.0, 1.0) * 8.0)) + 2
                data[(z * SY + y) * SX + x] = int(clamp(idx, 2, 10))


def build_gate_rocks():
    data = bytearray(SX * SY * SZ)

    # 1. Dark recessed rock-pile core buried deep inside the boulder heap.
    for z in range(15):
        fz = z / 15.0
        for y in range(13, 28):
            for x in range(12, 50):
                nx = (x - 31.0) / (19.0 * (1.0 - 0.35 * fz))
                ny = (y - 20.0) / (8.0 * (1.0 - 0.35 * fz))
                if nx * nx + ny * ny <= 1.0:
                    data[(z * SY + y) * SX + x] = 1 if (z < 9 or h3(x, y, z, 9) < 0.6) else 2

    # 2. Twin tall fluted rear sandstone monoliths (center-right tallest, left second tallest).
    add_monolith(data, cx=35.0, cy=26.0, rx=13.0, ry=10.5, height=58, seed=11)
    add_monolith(data, cx=16.5, cy=21.5, rx=10.5, ry=9.5, height=46, seed=23)

    # 3. Clustered faceted boulders piled in front and along the flanks.
    # Tuple: (east_x, south_y, base_z, w, d, h) — south_y=0 is the front face (vy=0).
    boulders = [
        # Right flank mid-tall shoulder rock
        (42, 13, 0, 17, 15, 30),
        # Center filler boulders closing the front hollow between the twin pillars
        (21, 9, 4, 18, 15, 22),
        (32, 11, 7, 16, 14, 21),
        # Mid-tier boulders wedged between the pillars and front slope
        (10, 8, 9, 15, 13, 17),
        (36, 8, 5, 15, 13, 18),
        (45, 7, 5, 14, 12, 17),
        # Front-row tumbled boulders across the full 62-px barricade foot
        (2, 4, 0, 15, 13, 15),
        (13, 2, 0, 14, 12, 15),
        (24, 2, 0, 19, 15, 18),
        (41, 2, 0, 15, 13, 14),
        (49, 4, 0, 13, 12, 15),
        # Small foreground rubble cobbles at the very front edge
        (0, 1, 0, 10, 9, 9),
        (8, 0, 0, 10, 9, 10),
        (17, 0, 0, 10, 8, 9),
        (42, 0, 0, 11, 9, 9),
        (51, 0, 0, 11, 9, 10),
    ]
    for seed, (east, south, base, w, d, h) in enumerate(boulders, start=1):
        facets = SMALL_FACETS if w < 14 else MEDIUM_FACETS if w < 18 else LARGE_FACETS
        _, _, _, rock = build_boulder(w, d, h, w * 0.49, d * 0.49, h * 0.96, 0.24, facets, seed + 30)
        for i, col in enumerate(rock):
            if not col:
                continue
            z, xy = divmod(i, w * d)
            y, x = divmod(xy, w)
            wx, wy, wz = east + x, south + y, base + z
            if 0 <= wx < SX and 0 <= wy < SY and 0 <= wz < SZ:
                # Map stone ramp (1..10) into terracotta-sandstone ramp (1..10).
                mapped = 1 if col == 1 else int(clamp(col, 2, 10))
                data[(wz * SY + wy) * SX + wx] = mapped

    return data


def main():
    data = build_gate_rocks()
    out_path = "assets/models/nature/level_gate_rocks.vox"
    write_vox(out_path, SX, SY, SZ, data, PALETTE)
    print(f"wrote {out_path}: {SX}x{SY}x{SZ}")


if __name__ == "__main__":
    main()
