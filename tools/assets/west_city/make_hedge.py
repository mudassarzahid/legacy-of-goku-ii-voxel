#!/usr/bin/env python3
"""Generate modular city park box hedges (area 4/6) and garden dome hedges (area 6/3) into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_hedge.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "west_city")
SX, SZ = 16, 15          # two tiles wide; tallest leaf tip
ROW = 8                  # one tile row: the segment's length and the leaf noise period
PLANTER = 3              # planter height (px)
TOP = 13                 # hedge crown height (px)
HALF_W = 7.0             # foliage half width: 14 px inside the 16 px planter
CORNER = 4.0             # crown edge rounding radius
END_R = 6.5              # rounding radius of the hedge's ends

# Sampled from the hedge tiles: leaf ramp darkest to brightest, then the planter.
PALETTE = [
    (24, 65, 0),      # 1 deep shade inside the clumps
    (0, 123, 0),      # 2 dark leaf
    (0, 156, 0),      # 3 leaf
    (0, 189, 0),      # 4 mid leaf
    (0, 222, 0),      # 5 lit leaf
    (24, 255, 24),    # 6 bright leaf
    (123, 255, 65),   # 7 sunlit leaf
    (230, 255, 172),  # 8 leaf highlight
    (189, 189, 189),  # 9 planter foot line
    (222, 222, 222),  # 10 planter face
    (246, 238, 230),  # 11 planter rim (cream)
    (255, 255, 255),  # 12 rim highlight
]
DEEP, FOOT, FACE, RIM, RIM_HI = 1, 9, 10, 11, 12


def leaf_noise(u, s, h):
    """Clump-sized bumps (clumps 3 across, 4 along, 3 high) plus a fine flutter, in [-1, 1]."""
    s8 = s % ROW
    clump = h3(u // 3, s8 // 4, h // 3, 21)
    fine = h3(u, s8, h, 22)
    return (clump - 0.5) * 1.5 + (fine - 0.5) * 0.6


def section_distance(pu, ph, half_w, top, corner):
    """Signed distance (px, < 0 inside) to the hedge's cross-section: straight sides, rounded crown."""
    ax = abs(pu - SX / 2) - (half_w - corner)
    ay = ph - (top - corner)
    if ay <= 0:
        return max(abs(pu - SX / 2) - half_w, ph - top)
    if ax <= 0:
        return ph - top
    return math.hypot(ax, ay) - corner


def end_shrink(e):
    """How far the section pulls in at distance e (px) from a rounded end (e < 0: beyond it)."""
    if e >= END_R:
        return 0.0
    if e <= 0:
        return END_R
    return END_R - math.sqrt(END_R * END_R - (END_R - e) ** 2)


def build(length, north_end=None, south_end=None, planter=PLANTER, crown=TOP):
    """Build a hedge piece `length` px long (`s` 0 north..length south); None end continues seamlessly."""
    sy = length
    data = bytearray(SX * sy * SZ)
    solid = {}

    for s in range(length):
        ps = s + 0.5
        e = 99.0
        if north_end is not None:
            e = min(e, ps - north_end)
        if south_end is not None:
            e = min(e, south_end - ps)
        k = end_shrink(e)
        half_w = HALF_W - k
        top = crown - k * (crown - planter) / END_R
        corner = min(CORNER, max(1.0, half_w))
        for h in range(SZ):
            for u in range(SX):
                if h < planter:
                    solid[(u, s, h)] = "planter"
                    continue
                if half_w <= 0.5 or top <= planter or u < 1 or u > SX - 2:
                    continue
                d = section_distance(u + 0.5, h + 0.5, half_w, top, corner)
                # Ragged leafy surface: clumps push out or in by about a voxel.
                if d < 0.35 * leaf_noise(u, s, h):
                    solid[(u, s, h)] = "leaf"

    # A few leaf tips standing up from the crown (repeat every row like the clumps).
    for s in range(length):
        for u in range(2, SX - 2):
            if h3(u, s % ROW, 0, 23) < 0.07:
                tops = [h for h in range(SZ) if solid.get((u, s, h)) == "leaf"]
                if tops and max(tops) >= crown - 2 and max(tops) + 1 < SZ:
                    solid[(u, s, max(tops) + 1)] = "leaf"

    def empty(u, s, h):
        # The pieces' joins are not air: a neighbour piece continues the hedge there.
        if not (0 <= u < SX and 0 <= h < SZ):
            return True
        if s < 0 or s >= length:
            return False
        return (u, s, h) not in solid

    for (u, s, h), kind in solid.items():
        exposed = (empty(u + 1, s, h) or empty(u - 1, s, h) or empty(u, s + 1, h)
                   or empty(u, s - 1, h) or empty(u, s, h + 1))
        if kind == "planter":
            if h == 0:
                c = FOOT
            elif h == planter - 1 and empty(u, s, h + 1):
                c = RIM_HI if h3(u, s % ROW, h, 24) < 0.2 else RIM
            else:
                c = FACE
        elif not exposed:
            c = DEEP
        else:
            # Brighter up the crown and on clumps facing up; the renderer adds the
            # sun, corner occlusion and self-shadow on top.
            up = 1.0 if empty(u, s, h + 1) else 0.0
            # Sides stay mid green (the deep shade only at the foot) so the row's
            # repeating clumps read as leaves, not as a dotted band.
            t = 0.15 + 0.55 * (h - planter) / (crown - planter) + 0.15 * up
            t += (h3(u // 3, s % ROW // 4, h // 3, 25) - 0.5) * 0.30 + (h3(u, s % ROW, h, 26) - 0.5) * 0.30
            t = clamp(t, 0.0, 0.999)
            c = 1 if h == planter else 2 + int(t * 6)  # 2..7
            if up and h >= crown - 3 and h3(u, s % ROW, h, 27) < 0.12:
                c = 8
        vy = sy - 1 - s
        data[h * SX * sy + vy * SX + u] = c
    return data, sy


PIECES = [
    # One body row: runs through both joins.
    ("hedge_segment.vox", dict(length=ROW)),
    # First blocked row: the planter's north wall at s=0, the leaves round off behind it.
    ("hedge_cap_north.vox", dict(length=ROW, north_end=1.0)),
    # Last two blocked rows: the foot rounds off 10 px in; the planter runs on to the edge.
    ("hedge_end_south.vox", dict(length=2 * ROW, south_end=10.0)),
    # The hedge behind the flower beds of the garden dome (6/3): the same leaves, low, no planter.
    ("garden_hedge.vox", dict(length=ROW, planter=0, crown=9)),
    ("garden_hedge_6.vox", dict(length=6 * ROW, planter=0, crown=9)),
]


def main():
    for name, kw in PIECES:
        data, sy = build(**kw)
        path = os.path.join(OUT_DIR, name)
        n = write_vox(path, SX, sy, SZ, data, PALETTE)
        print(f"wrote {path}: {SX}x{sy}x{SZ}, {n} voxels")


if __name__ == "__main__":
    main()
