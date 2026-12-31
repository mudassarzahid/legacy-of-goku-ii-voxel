#!/usr/bin/env python3
"""Generate ancient cave ruin columns and the stone temple portal (area 6/61).

The columns use one voxel per pixel and the crypt uses two.

Run from the repository root:
  python3 tools/assets/props/make_cave_ruin_props.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, clamp, h2, h3, write_vox  # noqa: E402

# Sampled GBA stone palette from area 6/61 columns & temple door
STONE_HI = (224, 222, 220)
STONE_LT = (194, 192, 190)
STONE_MID = (158, 156, 156)
STONE_SH = (124, 122, 124)
STONE_DK = (90, 90, 92)
MORTAR = (62, 62, 66)
DEEP_SH = (40, 40, 44)


def stone_shade(base_rgb, delta):
    # Quantize to 12-step grey buckets so RgbGrid stays well inside the 255-colour .vox palette.
    def q(v):
        return int(round(clamp(v + delta, 0, 255) / 12.0) * 12)

    return (q(base_rgb[0]), q(base_rgb[1]), q(base_rgb[2]))


def build_column(sz, include_base=True):
    """Build a coursed ashlar cylindrical stone column with entasis and flat circular cap."""
    sx, sy = 40, 28
    g = RgbGrid(sx, sy, sz)
    cx, cy = (sx - 1) * 0.5, (sy - 1) * 0.5

    cap_h = 12
    collar_h = 4
    base_h = 10 if include_base else 0
    low_collar_h = 3 if include_base else 0
    shaft_z0 = base_h + low_collar_h
    shaft_z1 = sz - cap_h - collar_h

    for z in range(sz):
        # Determine horizontal ellipse semi-axes (rx, ry) at height z
        if z < base_h:
            # Circular stepped plinth base with top chamfer
            step = 1.0 if z < base_h - 3 else (1.0 - 0.14 * ((z - (base_h - 3)) / 3.0))
            rx = 19.2 * step
            ry = 13.4 * step
            part = "base"
        elif z < shaft_z0:
            # Recessed dark lower neck collar
            rx = 14.8
            ry = 10.2
            part = "collar"
        elif z < shaft_z1:
            # Entasis (barrel-bulging!) stone-brick shaft
            u = (z - shaft_z0) / float(max(1, shaft_z1 - shaft_z0 - 1))
            bulge = math.sin(u * math.pi)
            rx = 15.0 + 3.8 * bulge
            ry = 10.4 + 2.6 * bulge
            part = "shaft"
        elif z < sz - cap_h:
            # Recessed dark upper collar under capital slab
            rx = 14.8
            ry = 10.2
            part = "collar"
        else:
            # Wide circular beveled stone capital / abacus slab
            cz = z - (sz - cap_h)
            if cz == 0:
                rx, ry = 17.6, 12.2
            elif cz == 1:
                rx, ry = 18.8, 13.0
            elif cz == cap_h - 1:
                rx, ry = 18.8, 13.0
            else:
                rx, ry = 19.5, 13.6
            part = "cap"

        for y in range(sy):
            dy = (y - cy) / ry
            for x in range(sx):
                dx = (x - cx) / rx
                r2 = dx * dx + dy * dy
                if r2 > 1.0:
                    continue
                r = math.sqrt(r2)
                theta = math.atan2(dy, dx)
                n_micro = (h3(x, y, z, 31) - 0.5) * 14.0

                if part == "collar":
                    col = stone_shade(DEEP_SH if r > 0.85 else MORTAR, n_micro * 0.4)
                elif part == "base":
                    if z == base_h - 1 and r > 0.78:
                        col = stone_shade(STONE_LT, n_micro * 0.5)
                    elif z == 0:
                        col = stone_shade(STONE_DK, n_micro * 0.4)
                    else:
                        # Faint vertical base stone joints
                        ang_idx = int((theta + math.pi) / (2.0 * math.pi) * 8.0)
                        col = stone_shade(STONE_MID if (ang_idx % 2 == 0) else STONE_SH, n_micro * 0.5)
                elif part == "cap":
                    cz = z - (sz - cap_h)
                    if cz >= cap_h - 2:
                        # Weathered flat circular stone top with 2 subtle surface cracks/notches
                        crack = (
                            abs(x - 14) <= 1 and 8 <= y <= 14
                        ) or (
                            abs(x - 25) <= 1 and 12 <= y <= 18
                        ) or (
                            r > 0.90 and abs(theta + 1.1) < 0.14
                        )
                        if crack:
                            col = stone_shade(STONE_DK, n_micro * 0.3)
                        elif r > 0.88:
                            col = stone_shade(STONE_HI, n_micro * 0.4)
                        else:
                            col = stone_shade(STONE_LT, n_micro * 0.7)
                    elif cz <= 1:
                        col = stone_shade(STONE_DK, n_micro * 0.4)
                    else:
                        col = stone_shade(STONE_MID if cz < 5 else STONE_LT, n_micro * 0.5)
                else:
                    # Coursed running-bond ashlar stone blocks on the bulging shaft!
                    course_h = 7
                    course = (z - shaft_z0) // course_h
                    in_course = (z - shaft_z0) % course_h
                    # 8 blocks around circumference, alternating half-block offset per course
                    n_blocks = 8
                    u_ang = ((theta + math.pi) / (2.0 * math.pi)) * n_blocks + (0.5 if (course % 2) else 0.0)
                    blk_id = int(math.floor(u_ang)) % n_blocks
                    blk_frac = u_ang - math.floor(u_ang)

                    is_h_seam = (in_course == 0)
                    is_v_seam = (blk_frac < 0.08 or blk_frac > 0.92)
                    # Carve mortar seams 1 voxel deeper for real 3D block relief!
                    if (is_h_seam or is_v_seam) and r > 0.93:
                        continue
                    if is_h_seam or is_v_seam:
                        col = stone_shade(MORTAR, n_micro * 0.3)
                    else:
                        # Per-block tone variation + beveled top highlight of each stone course
                        blk_var = (h3(blk_id, course, 1, 77) - 0.5) * 26.0
                        if in_course == course_h - 1:
                            base = STONE_HI
                        elif in_course == 1:
                            base = STONE_SH
                        else:
                            base = STONE_LT
                        col = stone_shade(base, blk_var + n_micro * 0.6)
                g.set(x, y, z, col)

    return g


# The cave uses the same grey ramp for the joints, dressed faces and worn edges.
SOOT, JOINT, SHADE, SLATE, STONE, ASH, PALE, SILVER, LIGHT = (
    (v,) * 3 for v in (41, 65, 90, 123, 148, 156, 173, 189, 222)
)


def pier(g, right):
    """Measure along the octagon so the bond and the stone colour wrap each corner."""
    cut = 12
    diagonal = math.sqrt(2) * cut
    for row in range(7):
        outside, front = 2 + 2 * row, 2 + row
        cx, cy = (outside + 65) / 2, (front + 63) / 2
        half_face, half_side = cx - outside - cut, cy - front - cut
        quarter = half_face + diagonal + half_side
        tones = (ASH, PALE, SILVER, STONE)
        for x in range(outside, 66):
            u = g.sx - 1 - x if right else x
            for y in range(front, 64):
                a, b = min(x - outside, 65 - x), min(y - front, 63 - y)
                depth = min(a, b, (a + b - cut) / math.sqrt(2))
                if depth < 0:
                    continue
                if depth >= 3:
                    g.box(u, u, y, y, 16 * row, 16 * row + 15, SLATE)
                    continue
                if a >= cut:
                    along = abs(x - cx)
                elif b >= cut:
                    along = quarter - abs(y - cy)
                else:
                    along = half_face + (cut + b - a) / math.sqrt(2)
                if y > cy:
                    along = 2 * quarter - along
                if x < cx:
                    along = -along
                length = quarter / 2
                block, within = divmod(along + (length / 2 if row % 2 else 0), length)
                seam = min(within, length - within)
                tone = tones[int(h3(int(block) % 8, row, right, 7) * len(tones))]
                for k in range(16):
                    z = 16 * row + k
                    nick = h3(u // 2, y // 2, z // 2, 15)
                    edge = min(k, 16 - k, seam)
                    if edge < 1:
                        if depth < 1 and z:
                            continue
                        c = SOOT if k == 0 else JOINT
                    elif depth < 1 and (seam < 2 or (edge < 3 and nick < .10)):
                        continue
                    elif k == 1:
                        c = JOINT
                    elif k >= 14 or (within < 2.5 and k > 3):
                        c = LIGHT if tone >= PALE else SILVER
                    elif length - within < 2:
                        c = SHADE
                    else:
                        c = SLATE if nick < .025 else SILVER if nick > .95 else tone
                    g.set(u, y, z, c)


def roof(g):
    """A single slab with a shadow under the overhang and shallow pits in the top."""
    for x in range(g.sx):
        for y in range(g.sy):
            a, b = min(x, g.sx - 1 - x), min(y, g.sy - 1 - y)
            edge = min(a, b, (a + b - 14) / math.sqrt(2))
            if edge < 0:
                continue
            patch = h2(x // 6, y // 4, 17)
            grain = h2(x // 2, y // 2, 11)
            worn = patch + .55 * grain
            top = 143 - int(edge < 1) - int(worn > 1.37)
            base = 112 + max(0, 4 - int(edge))
            for z in range(base, top + 1):
                if z == top:
                    c = LIGHT if edge < 3 else SLATE if worn > 1.37 else ASH if worn > 1.01 else SILVER
                elif z >= 141:
                    c = LIGHT if grain > .13 else SILVER
                elif z <= 116:
                    c = SOOT if z < 115 else SHADE
                else:
                    fleck = h3(x // 3, y // 3, z // 2, 6)
                    c = SHADE if fleck < .018 else ASH if fleck > .985 else SLATE
                g.set(x, y, z, c)


def doorway(g):
    # Plain courses close the back between the piers.
    g.box(54, 153, 48, 63, 0, 111,
          lambda x, y, z: JOINT if z % 16 == 0 or (x + 12 * (z // 16 % 2)) % 24 == 0
          else SILVER if z % 16 == 15 else ASH)

    # Keep the leaves in front of the separate closed-door sprite.
    for x in range(64, 144):
        u = (x - 64) % 40
        for z in range(76):
            edge = min(u, 39 - u, z, 75 - z)
            inset = min(u - 8, 31 - u, z - 8, 65 - z)
            front = 27
            if edge < 2:
                front, c = 32, SOOT
            elif edge < 4:
                front, c = 29, SHADE
            elif inset >= 0:
                front += min(5, 1 + inset)
                if inset < 3:
                    c = LIGHT if z < 11 or u >= 29 else SLATE
                else:
                    vein = math.sin((u + z) / 5) + math.cos((x - z) / 7)
                    c = SILVER if vein + h2(x // 2, z // 2) > .25 else PALE
            else:
                c = SILVER if u < 6 or z > 69 else ASH
            g.box(x, x, front, 47, z, z, c)

    for z in range(76):
        lean = z // 15
        for i in range(12):
            x = 57 + lean + i
            front = 6 + lean + max(0, 2 - i, i - 8)
            c = SHADE if i in (0, 11) else LIGHT if i < 5 else SILVER if i < 9 else SLATE
            for u in (x, 207 - x):
                g.box(u, u, front, 46, z, z, c)

    # The lintel face steps back between two short posts.
    for x in range(60, 148):
        end = min(x - 60, 147 - x)
        for z in range(76, 112):
            rim = min(end - 14, z - 83, 106 - z)
            if end < 12:
                front = 9 + max(0, 3 - end, end - 8)
                c = SILVER if 2 <= end <= 4 else ASH if end < 9 else SHADE
            elif rim >= 0:
                front = 14 + min(5, rim + 1)
                c = SLATE if rim >= 3 else SOOT if z < 86 or end < 17 else SHADE
            else:
                front = 14
                c = SILVER if z == 82 else ASH
            if z < 78 or z >= 109:
                c = JOINT
            g.box(x, x, front, 47, z, z, c)


def build_door():
    """The 104 x 32 x 72 px crypt, facing south."""
    g = RgbGrid(208, 64, 144)
    pier(g, False)
    pier(g, True)
    doorway(g)
    roof(g)
    return g


def column_on_slab():
    """Square flagstones continue under the round bases in the side chamber."""
    column = build_column(82)
    g = RgbGrid(40, 48, 84)
    g.box(0, 39, 0, 47, 0, 0, MORTAR)
    for x in (0, 20):
        for y in (0, 16, 32):
            g.box(x, x + 18, y, y + 14, 1, 1, STONE_SH if (x + y) % 3 else STONE_MID)
    for z in range(column.sz):
        for y in range(column.sy):
            for x in range(column.sx):
                if color := column.get(x, y, z):
                    g.set(x, y, z + 2, color)
    return g


def main():
    out_dir = _Path("assets/models/props")
    out_dir.mkdir(parents=True, exist_ok=True)

    models = [
        ("cave_ruin_column_slab.vox", column_on_slab()),
        ("cave_ruin_column.vox", build_column(82, include_base=True)),
        ("cave_ruin_column_south.vox", build_column(76, include_base=False)),
        ("cave_ruin_door.vox", build_door()),
    ]
    for name, grid in models:
        path = out_dir / name
        sx, sy, sz, data, pal = grid.done()
        n = write_vox(str(path), sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels, {len(pal)} colors)")


if __name__ == "__main__":
    main()
