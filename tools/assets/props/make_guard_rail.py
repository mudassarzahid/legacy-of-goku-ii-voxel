#!/usr/bin/env python3
"""Generate one 5-tile segment of the roadside W-beam guard rail (area 56).

Covers world px -8..32 from the post tile's west edge so consecutive post-anchored
segments meet without overlap.

Run from the repository root:
  python3 tools/assets/props/make_guard_rail.py
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox_list  # noqa: E402

X0, X1 = -8, 32          # px from the post tile's west edge
Z_SOUTH, Z_NORTH = 128, 118  # world px (z grows south) relative to the rail row's tile (row 13 -> 104)
HEIGHT = 16

SX, SY, SZ = X1 - X0, Z_SOUTH - Z_NORTH, HEIGHT

# Exact GBA colours from the rail and post tiles.
PALETTE = [
    (222, 222, 222),  # 1 rail lip highlight
    (156, 156, 156),  # 2 rail face
    (41, 41, 41),     # 3 rail groove / bolt shadow
    (222, 197, 180),  # 4 post cap
    (164, 131, 106),  # 5 post face
    (98, 74, 65),     # 6 post shade
    (205, 172, 148),  # 7 post cap edge
]
LIP, FACE, GROOVE, CAP, POST, POST_DARK, CAP_EDGE = 1, 2, 3, 4, 5, 6, 7


def build():
    grid = {}

    def put(wx, wz, h, c):
        x, y = wx - X0, Z_SOUTH - 1 - wz
        if 0 <= x < SX and 0 <= y < SY and 0 <= h < SZ:
            grid[(x, y, h)] = c

    # Post: art columns 2-5, standing on z 122..125, cap at 15 px.
    for wx in range(2, 6):
        for wz in range(122, 126):
            for h in range(0, 15):
                put(wx, wz, h, POST_DARK if wx == 5 or wz == 122 else POST)
            put(wx, wz, 15, CAP_EDGE if wx in (2, 5) or wz in (122, 125) else CAP)

    # Spacer block between post and beam.
    for wx in range(3, 5):
        for wz in range(120, 122):
            for h in range(9, 13):
                put(wx, wz, h, GROOVE)

    # W-beam: two ridges (the art's grey bands) and two grooves (its dark rows).
    profile = {13: (LIP, 118), 12: (FACE, 118), 11: (GROOVE, 119), 10: (FACE, 118), 9: (GROOVE, 119), 8: (FACE, 118)}
    for wx in range(X0, X1):
        for h, (colour, z_front) in profile.items():
            for wz in range(z_front, 120):
                put(wx, wz, h, colour)
        # A bolt head on the beam at each post.
        if wx in (3, 4):
            put(wx, 118, 11, FACE)

    return [(x, y, z, c) for (x, y, z), c in grid.items()]


def main():
    voxels = build()
    out_path = "assets/models/props/guard_rail_segment.vox"
    write_vox_list(out_path, SX, SY, SZ, voxels, PALETTE)
    print(f"wrote {out_path}: {SX}x{SY}x{SZ}, {len(voxels)} voxels")
    print("origin=%g,0,%g" % ((X0 + X1) / 2, (Z_SOUTH + Z_NORTH) / 2 - 104))


if __name__ == "__main__":
    main()
