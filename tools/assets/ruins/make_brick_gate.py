#!/usr/bin/env python3
"""Generate assets/models/ruins/brick_gate.vox for the grassy valley brick gate (area 14/1).

Built taller by HEADROOM so the player model clears the lintel, with masonry extending under both ends.

Run from the repository root:
  python3 tools/assets/ruins/make_brick_gate.py
"""
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox  # noqa: E402

PALETTE = [
    (41, 41, 41),  # 1: open joints
    (98, 57, 32),  # 2: dark brick, the pillars' own
    (123, 57, 0),  # 3: rust specks
    (139, 82, 41),  # 4: brick
    (172, 98, 65),  # 5: worn edges
    (205, 131, 82),  # 6: lit edges, the coping's joints
    (222, 164, 131),  # 7: coping
    (230, 164, 172),  # 8: its pink specks
]
JOINT, DARK, RUST, BRICK, WORN, LIT, COPING, PINK = range(1, 9)

TILE = 8
HEADROOM = 6
DEPTH = 10
WIDTH = 18 * TILE
PILLARS = ((3 * TILE, 7 * TILE), (11 * TILE, 15 * TILE))  # columns, end excluded
OPENING = (7 * TILE, 11 * TILE)
UNDER = 4 * TILE + HEADROOM  # of the beam
HEIGHT = UNDER + 2 * TILE


def block(along, up, long, tall, seed):
    """A voxel of a wall of blocks laid in turn: how far it lies from its block's edges, and that block's name."""
    row = up // tall
    along += (row % 2) * long // 2
    return along % long, up % tall, h3(along // long, row, seed, 14)


def beam_colour(x, y, along, up):
    if up >= HEIGHT:
        return COPING
    left, low, shade = block(along, up - UNDER, 2 * TILE, TILE, 1)
    grain = h3(x, y, up, 141)
    if left == 0:
        return LIT if grain < 0.35 else WORN
    if low == TILE - 1:
        return WORN if grain < 0.7 else LIT
    if grain < 0.13:
        return RUST
    return DARK if grain < 0.27 + 0.12 * shade else BRICK


def pillar_colour(x, y, along, up):
    left, low, shade = block(along, up, 2 * TILE, TILE, 2)
    grain = h3(x, y, up, 142)
    if low == TILE - 1:
        return JOINT if grain < 0.35 else WORN if grain < 0.5 else DARK
    if left == 0 and grain < 0.6:
        return WORN
    dark = 0.75 - 0.5 * up / UNDER + 0.15 * shade  # the lower the darker, as painted
    if grain < 0.06:
        return JOINT
    if grain > 0.93:
        return RUST
    return DARK if grain < dark else BRICK


def coping_colour(x, y, along):
    grain = h3(x, y, 7, 143)
    if along % (2 * TILE) == 0:
        return LIT
    if y in (0, DEPTH - 1):
        return LIT if grain < 0.75 else COPING
    return LIT if grain < 0.3 else PINK if grain > 0.94 else COPING


def build():
    sx, sy, sz = WIDTH, DEPTH, HEIGHT
    data = bytearray(sx * sy * sz)
    for x in range(sx):
        pillar = any(a <= x < b for a, b in PILLARS)
        opening = OPENING[0] <= x < OPENING[1]
        top = HEIGHT if TILE <= x < sx - TILE else HEIGHT - TILE
        for y in range(sy):
            for z in range(top):
                if opening and z < UNDER:
                    continue
                if not pillar and not opening and z < UNDER - 2 * TILE:
                    continue  # in the ground beside the valley
                recessed = z < UNDER and y in (0, sy - 1)
                if recessed:
                    continue
                along = x if y in (0, 1, sy - 2, sy - 1) else y
                if z == top - 1:
                    c = coping_colour(x, y, x)
                elif z >= UNDER:
                    c = beam_colour(x, y, along, z)
                else:
                    c = pillar_colour(x, y, along, z)
                data[(z * sy + y) * sx + x] = c
    return sx, sy, sz, data


def main():
    sx, sy, sz, data = build()
    path = "assets/models/ruins/brick_gate.vox"
    print(path, write_vox(path, sx, sy, sz, data, PALETTE))


if __name__ == "__main__":
    main()
