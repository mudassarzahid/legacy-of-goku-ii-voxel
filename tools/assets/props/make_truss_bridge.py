#!/usr/bin/env python3
"""Generate the red steel through-truss road bridge (area 56) at 2 px per voxel.

Uses scale=2 because the 304 px span exceeds the 256-voxel .vox axis limit.

Run from the repository root:
  python3 tools/assets/props/make_truss_bridge.py
"""
import math

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, write_vox_list  # noqa: E402

PX = 2                       # world px per voxel
X0, X1 = 148, 452            # world px, west and east ends
Z_SOUTH, Z_NORTH = 132, 28   # world px (z grows south): model's south and north faces
Y_LOW, Y_HIGH = -96, 68      # world px above the deck

APRON = 24  # extend to both ends of the road cut, including the seam at x=128
SX = (X1 - X0 + 2 * APRON) // PX
SY = (Z_SOUTH - Z_NORTH) // PX
SZ = (Y_HIGH - Y_LOW) // PX

# GBA bridge colours (sampled from the truss tiles: lit face, shade, rivets, lattice gaps)
PALETTE = [
    (255, 0, 0),      # 1 lit red steel
    (189, 0, 0),      # 2 shaded red web
    (255, 90, 90),    # 3 rivet highlight
    (24, 0, 0),       # 4 lattice shadow
    (150, 0, 0),      # 5 deep underside red
    (120, 120, 128),  # 6 deck slab underside (concrete)
    (90, 90, 98),     # 7 deck slab shade
    (218, 237, 255),  # 8 road surface at the abutment
]
RED, WEB, RIVET, DARK, DEEP, SLAB, SLAB_DARK = 1, 2, 3, 4, 5, 6, 7


def vx(wx):
    return int(math.floor((wx - X0 + APRON) / PX))


def vy(wz):
    return int(math.floor((Z_SOUTH - wz) / PX))


def vz(wy):
    return int(math.floor((wy - Y_LOW) / PX))


def build():
    grid = {}

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            grid[(x, y, z)] = c

    def box(wx0, wx1, wz0, wz1, wy0, wy1, colour):
        """Axis-aligned box in world px (x east, z south, y up), half-open."""
        for x in range(vx(wx0), vx(wx1 - 1) + 1):
            for y in range(vy(wz1 - 1), vy(wz0) + 1):
                for z in range(vz(wy0), vz(wy1 - 1) + 1):
                    put(x, y, z, colour(x, y, z) if callable(colour) else colour)

    def member(ax, ay, bx, by, width, wz0, wz1):
        """Draw an I-beam truss member across z wz0..wz1 with a shaded web groove."""
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        ux, uy = dx / length, dy / length
        half = width / 2.0
        ys = range(vy(wz1 - 1), vy(wz0) + 1)
        y_lo, y_hi = min(ys), max(ys)
        for x in range(vx(min(ax, bx) - width), vx(max(ax, bx) + width) + 1):
            for z in range(vz(min(ay, by) - width), vz(max(ay, by) + width) + 1):
                px = X0 - APRON + (x + 0.5) * PX - ax
                py = Y_LOW + (z + 0.5) * PX - ay
                t = px * ux + py * uy
                if t < -half * 0.5 or t > length + half * 0.5:
                    continue
                d = abs(px * uy - py * ux)
                if d > half:
                    continue
                core = d < half - PX
                for y in ys:
                    outer = y in (y_lo, y_hi)
                    c = WEB if (outer and core and abs(d) < PX * 0.75) else RED
                    if outer and not core and int(t) % 12 < PX and h3(x, y, z, 5) < 0.7:
                        c = RIVET
                    put(x, y, z, c)

    def truss(wz0, wz1):
        # Chords: the bottom one rides on the deck edge, the top one between the top joints.
        box(X0 + 4, X1 - 4, wz0, wz1, 0, 10,
            lambda x, y, z: RIVET if z == vz(7) and x % 6 == 0 else RED)
        box(220, 380, wz0, wz1, 56, 66,
            lambda x, y, z: RIVET if z == vz(63) and x % 6 == 0 else (WEB if z == vz(58) else RED))
        # Warren diagonals between the joints, end posts included.
        joints = [(156, 5), (228, 61), (300, 5), (372, 61), (444, 5)]
        for (ax, ay), (bx, by) in zip(joints, joints[1:]):
            member(ax, ay, bx, by, 8, wz0, wz1)
        # Gusset plates at the joints (a little proud of the members).
        for jx, jy in joints:
            box(jx - 4, jx + 4, wz0 - 2, wz1 + 2, max(0, jy - 4), jy + 4,
                lambda x, y, z: RIVET if (x + z) % 2 == 0 else WEB)
        # Slanted legs under the deck, leaving it below the top joints.
        member(228, -8, 200, -42, 8, wz0, wz1)
        member(372, -8, 400, -42, 8, wz0, wz1)
        # Seat each brace on the inside face of the abutment. Carrying
        # the same diagonal lower pokes through the irregular rock.
        for x in (200, 400):
            box(x-6, x+6, wz0-1, wz1+1, -46, -40, WEB)
            lo, hi = (193, 206) if x < 300 else (394, 407)
            box(lo, hi, wz0, wz1, -54, -46, SLAB_DARK)

    # The two trusses on the deck's edge beams (art rows 15 and 4).
    truss(122, 128)
    truss(32, 38)

    # Deck edge girders: a red plate over an X-lattice band, as the art's
    # rows 15-16 draw the south one (the north one is the same, unseen).
    for g0, g1 in ((120, 132), (28, 40)):
        box(X0, X1, g0, g1, -6, 0, RED)

        def lattice(x, y, z):
            lx = (x * PX - 2) % 16
            lz = (z - vz(-16)) * PX
            on_x = abs(lx - lz) <= 1 or abs(lx - (10 - lz)) <= 1 or lz <= 0
            return RED if on_x else DARK

        box(X0, X1, g0, g1, -16, -6, lattice)

    # Deck slab and floor beams under the road (seen from a low camera).
    box(X0 + 8, X1 - 8, 40, 120, -6, -2, lambda x, y, z: SLAB if (x + y) % 7 else SLAB_DARK)
    for fx in range(X0 + 12, X1 - 8, 24):
        box(fx, fx + 6, 40, 120, -14, -6, DEEP)

    for end in (X0, X1):
        box(end - APRON, end + APRON, 40, 120, -4, 2, 8)

    # Overhead portals and a mid strut between the top chords.
    for sx in (228, 300, 372):
        box(sx - 3, sx + 3, 38, 122, 58, 64, RED)

    return [(x, y, z, c) for (x, y, z), c in grid.items()]


def main():
    voxels = build()
    out_path = "assets/models/props/bridge_truss_red.vox"
    write_vox_list(out_path, SX, SY, SZ, voxels, PALETTE)
    print(f"wrote {out_path}: {SX}x{SY}x{SZ}, {len(voxels)} voxels")
    # Pivot (bottom centre) relative to the anchor tile's north-west corner (216, 56).
    print("origin=%g,%g,%g scale=%d" % ((X0 + X1) / 2 - 216, Y_LOW, (Z_SOUTH + Z_NORTH) / 2 - 56, PX))


if __name__ == "__main__":
    main()
