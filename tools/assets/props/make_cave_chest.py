#!/usr/bin/env python3
"""Generate the gold and purple supply chest (closed and open) at scale 0.5.

Writes cave_chest_gold_closed.vox and cave_chest_gold_open.vox in assets/models/props/.

Run from the repository root:
  python3 tools/assets/props/make_cave_chest.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import fill_box, h3, hollow_interior, set_vox, write_vox  # noqa: E402

PAL = [
    (255, 255, 123),  # 1: gold glint
    (255, 238, 90),   # 2: gold bright
    (255, 213, 65),   # 3: gold
    (255, 180, 41),   # 4: gold mid
    (255, 148, 24),   # 5: gold shade
    (213, 98, 0),     # 6: gold dark
    (172, 74, 0),     # 7: gold deep
    (123, 0, 172),    # 8: violet deep
    (156, 0, 213),    # 9: violet
    (148, 65, 255),   # 10: violet mid
    (172, 90, 255),   # 11: violet light
    (189, 123, 255),  # 12: violet pale
    (90, 90, 90),     # 13: steel dark
    (115, 115, 115),  # 14: steel
    (148, 148, 148),  # 15: steel mid
    (172, 172, 172),  # 16: steel light
    (24, 8, 32),      # 17: keyhole black
    (58, 52, 66),     # 18: interior shadow
]

W, D = 32, 20          # body footprint (16 x 10 px)
BODY_H = 10            # body height (5 px); the lid adds LID_H
LID_H = 6              # lid thickness at its crown (3 px)
FRAME = 2              # gold frame width round every face


def body(data, sx, sy, sz, y0, open_top):
    """Violet body with a gold frame, recessed front panels and a foot band."""
    y1 = y0 + D - 1
    for z in range(BODY_H):
        for y in range(y0, y1 + 1):
            for x in range(W):
                edge_x = x < FRAME or x >= W - FRAME
                edge_y = y < y0 + FRAME or y > y1 - FRAME
                if (edge_x and edge_y) or z < 2 or z >= BODY_H - 2:
                    # Corner posts, foot band and the seam under the lid.
                    c = 3 if z >= BODY_H - 1 else (4 if z >= 1 else 6)
                    if (edge_x and edge_y) and 2 <= z < BODY_H - 2:
                        c = 3 if (x in (0, W - 1) or y == y0) else 5
                else:
                    c = 9 if h3(x, y, z, 5) > 0.2 else 8
                set_vox(data, sx, sy, sz, x, y, z, c)
    # Front: two panels recessed one voxel behind the frame, a gold strap
    # between them and violet-light bevels on their upper edges.
    for x0, x1 in ((FRAME + 1, 13), (18, W - FRAME - 2)):
        fill_box(data, sx, sy, sz, x0, x1, y0, y0, 3, BODY_H - 4, 0)
        fill_box(data, sx, sy, sz, x0, x1, y0 + 1, y0 + 1, 3, BODY_H - 4, 9)
        fill_box(data, sx, sy, sz, x0, x1, y0 + 1, y0 + 1, BODY_H - 4, BODY_H - 4, 11)
    fill_box(data, sx, sy, sz, 14, 17, y0, y0, 2, BODY_H - 3, 4)
    # Side panels share the recess so the chest reads as framed from any yaw.
    for x in (0, W - 1):
        fill_box(data, sx, sy, sz, x, x, y0 + FRAME + 1, y1 - FRAME - 1, 3, BODY_H - 4, 0)
        xi = 1 if x == 0 else W - 2
        fill_box(data, sx, sy, sz, xi, xi, y0 + FRAME + 1, y1 - FRAME - 1, 3, BODY_H - 4, 9)
    if open_top:
        # Hollow box: 3-voxel walls (the recessed panels stay solid violet
        # outside), a ribbed steel floor and shadow deepening downwards.
        lo_x, hi_x, lo_y, hi_y = FRAME + 1, W - FRAME - 2, y0 + FRAME + 1, y1 - FRAME - 1
        fill_box(data, sx, sy, sz, lo_x, hi_x, lo_y, hi_y, 3, BODY_H - 1, 0)
        for y in range(lo_y, hi_y + 1):
            for x in range(lo_x, hi_x + 1):
                rib = (x - lo_x) % 6 == 0
                set_vox(data, sx, sy, sz, x, y, 2, 13 if rib else (15 if h3(x, y, 2, 9) > 0.5 else 14))
        for z in range(3, BODY_H - 1):
            c = 18 if z < 6 else 14
            fill_box(data, sx, sy, sz, lo_x - 1, lo_x - 1, lo_y - 1, hi_y + 1, z, z, c)
            fill_box(data, sx, sy, sz, hi_x + 1, hi_x + 1, lo_y - 1, hi_y + 1, z, z, c)
            fill_box(data, sx, sy, sz, lo_x - 1, hi_x + 1, lo_y - 1, lo_y - 1, z, z, c)
            fill_box(data, sx, sy, sz, lo_x - 1, hi_x + 1, hi_y + 1, hi_y + 1, z, z, c)
        fill_box(data, sx, sy, sz, 0, W - 1, y0, y1, BODY_H - 1, BODY_H - 1, 2)
        fill_box(data, sx, sy, sz, lo_x, hi_x, lo_y, hi_y, BODY_H - 1, BODY_H - 1, 0)


def lid_colour(x, w, t, t_max, inner):
    """Lid voxel colour in lid space: x east, w from the hinge to the front lip, t up."""
    top = t > t_max - 1.0
    frame = x < FRAME or x >= W - FRAME or w < FRAME or w >= D - FRAME
    if inner and t < 1.0 and not frame:
        # Steel inner face with a lighter panel, like the open sprite.
        panel = 4 <= x < W - 4 and 4 <= w < D - 4
        return 16 if panel and (x + w) % 7 else (15 if panel else 14)
    if frame:
        if top:
            return 1 if (x in (0, W - 1) or w == D - 1) and (x + w) % 5 == 0 else 2
        return 3 if (w >= D - 1 or x in (0, W - 1)) else 4
    if not top:
        return 8
    # Violet top panel tiled with pale diamonds, as the sprite's lid.
    u, v = (x - FRAME) % 7 - 3, (w - FRAME) % 8 - 3.5
    d = abs(u) / 3.0 + abs(v) / 3.5
    if d < 0.45:
        return 12
    if d < 0.9:
        return 11
    return 10 if h3(x, w, 0, 13) > 0.85 else 9


def lid(data, sx, sy, sz, hinge_y, hinge_z, angle_deg):
    """Crowned lid built in its own frame and swung `angle_deg` back about the hinge."""
    a = math.radians(angle_deg)
    dw = (-math.cos(a), math.sin(a))   # lid's south axis in (vy, vz)
    dt = (math.sin(a), math.cos(a))    # lid's up axis in (vy, vz)
    for z in range(sz):
        for y in range(sy):
            ry, rz = y + 0.5 - hinge_y, z + 0.5 - hinge_z
            w = ry * dw[0] + rz * dw[1]
            t = ry * dt[0] + rz * dt[1]
            if w < 0.0 or w >= D or t < 0.0:
                continue
            # Flat for the middle, rounding down to a 3-voxel lip front and back.
            k = abs(w - D * 0.5) / (D * 0.5)
            t_max = LID_H if k < 0.6 else LID_H - (LID_H - 3.0) * ((k - 0.6) / 0.4) ** 2
            if t >= t_max:
                continue
            wi = int(w)
            for x in range(W):
                set_vox(data, sx, sy, sz, x, y, z, lid_colour(x, wi, t, t_max, angle_deg > 1.0))


def clasp(data, sx, sy, sz, y0, z_top):
    """Gold hasp hanging from the lid lip over the body seam, with a keyhole."""
    fill_box(data, sx, sy, sz, 13, 18, y0 - 1, y0 - 1, z_top - 7, z_top, 3)
    fill_box(data, sx, sy, sz, 13, 18, y0 - 1, y0 - 1, z_top, z_top, 1)
    fill_box(data, sx, sy, sz, 13, 13, y0 - 1, y0 - 1, z_top - 7, z_top - 1, 5)
    fill_box(data, sx, sy, sz, 18, 18, y0 - 1, y0 - 1, z_top - 7, z_top - 1, 5)
    fill_box(data, sx, sy, sz, 15, 16, y0 - 1, y0 - 1, z_top - 5, z_top - 3, 17)
    set_vox(data, sx, sy, sz, 15, y0 - 1, z_top - 6, 17)
    set_vox(data, sx, sy, sz, 16, y0 - 1, z_top - 6, 17)


def build_closed():
    sx, sy, sz = W, D + 1, BODY_H + LID_H
    data = bytearray(sx * sy * sz)
    body(data, sx, sy, sz, 1, False)
    lid(data, sx, sy, sz, 1 + D, BODY_H, 0.0)
    # The lid lip overhangs the body front by one voxel.
    for z in range(BODY_H, BODY_H + 3):
        for x in range(W):
            set_vox(data, sx, sy, sz, x, 0, z, 4 if z < BODY_H + 2 else 3)
    clasp(data, sx, sy, sz, 1, BODY_H + 2)
    return sx, sy, sz, hollow_interior(sx, sy, sz, data), PAL


def build_open():
    angle = 105.0
    back = int(math.ceil(D * -math.cos(math.radians(angle)) + LID_H)) + 1
    sx, sy, sz = W, 1 + D + back, BODY_H + D + 2
    data = bytearray(sx * sy * sz)
    body(data, sx, sy, sz, 1, True)
    lid(data, sx, sy, sz, 1 + D, BODY_H, angle)
    clasp(data, sx, sy, sz, 1, BODY_H - 1)
    # Gold hinge knuckles where the lid meets the body's back edge.
    for x0 in (4, W - 8):
        fill_box(data, sx, sy, sz, x0, x0 + 3, D, D + 1, BODY_H - 1, BODY_H, 5)
    return sx, sy, sz, hollow_interior(sx, sy, sz, data), PAL


def main():
    out_dir = os.path.join("assets", "models", "props")
    for fname, fn in (("cave_chest_gold_closed.vox", build_closed),
                      ("cave_chest_gold_open.vox", build_open)):
        sx, sy, sz, data, pal = fn()
        path = os.path.join(out_dir, fname)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
