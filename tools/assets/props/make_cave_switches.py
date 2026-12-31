#!/usr/bin/env python3
"""Generate the six colour-coded wall-mounted cave switches (area 8/37), OFF and ON overlays.

Run from the repository root:
  python3 tools/assets/props/make_cave_switches.py
"""

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402

# Industrial steel housing & conduit pipe palette (sampled from GBA BG2 tiles)
METAL_HI = (248, 248, 248)
METAL_LT = (220, 220, 224)
METAL_MID = (182, 182, 188)
METAL_SH = (128, 128, 134)
METAL_DK = (84, 84, 90)
METAL_DEEP = (46, 46, 52)
CAVITY = (22, 22, 26)
RIVET = (64, 64, 70)

# Indicator LED / label colours
ON_LIT = (115, 255, 0)
ON_GLOW = (56, 192, 0)
ON_DIM = (58, 72, 54)
OFF_LIT = (255, 36, 36)
OFF_GLOW = (196, 16, 16)
OFF_DIM = (86, 48, 48)

# 6 switch colour variants: (highlight, mid, shadow)
SWITCH_COLORS = {
    "red": ((255, 156, 156), (255, 72, 72), (180, 20, 28)),
    "black": ((96, 96, 104), (52, 52, 58), (24, 24, 28)),
    "purple": ((226, 180, 255), (188, 108, 255), (120, 48, 186)),
    "yellow": ((255, 255, 160), (255, 236, 24), (192, 160, 0)),
    "green": ((156, 255, 156), (32, 236, 40), (0, 152, 24)),
    "blue": ((156, 208, 255), (32, 140, 255), (16, 80, 184)),
}

# Crisp 3x5 bitmap glyphs for "O", "N", "F"
GLYPHS = {
    "O": [
        "111",
        "101",
        "101",
        "101",
        "111",
    ],
    "N": [
        "101",
        "111",
        "111",
        "101",
        "101",
    ],
    "F": [
        "111",
        "100",
        "110",
        "100",
        "100",
    ],
}


def draw_text(g, text, x0, y_face, z_top, col):
    """Stamp crisp 3x5 pixel letters onto the front face y=y_face."""
    cx = x0
    for ch in text:
        rows = GLYPHS[ch]
        for rz, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    g.set(cx + rx, y_face, z_top - rz, col)
        cx += 4


def paint_housing(g, z_base, y_front, depth, col_hi, col_mid, col_dk, is_on):
    """Build the 18x(depth)x32 beveled industrial switch box starting at z=z_base."""
    sx = g.sx
    box_h = 32
    y_back = y_front + depth - 1

    # 1. Outer beveled brushed-steel chassis
    for z in range(z_base, z_base + box_h):
        lz = z - z_base  # 0..31
        for y in range(y_front, y_back + 1):
            for x in range(sx):
                # Chamfer outer 4 corners of the front bezel
                if y == y_front and ((x in (0, sx - 1) and lz in (0, box_h - 1))):
                    continue
                # Leave 2-voxel deep recessed toggle cavity open inside central bay
                if (
                    y in (y_front, y_front + 1)
                    and 4 <= x <= sx - 5
                    and 10 <= lz <= 21
                ):
                    continue
                if lz == box_h - 1:
                    col = METAL_HI if y <= y_front + 2 else METAL_LT
                elif lz == 0:
                    col = METAL_DK
                elif x == 0:
                    col = METAL_LT if y <= y_front + 2 else METAL_MID
                elif x == sx - 1:
                    col = METAL_SH if y <= y_front + 2 else METAL_DK
                elif y == y_front:
                    # Raised outer frame rim (2 px border)
                    if x in (1, sx - 2) or lz in (1, box_h - 2):
                        col = METAL_HI if (lz == box_h - 2 or x == 1) else METAL_MID
                    else:
                        col = METAL_LT
                else:
                    col = METAL_MID if y < y_front + 3 else METAL_SH
                g.set(x, y, z, col)

    # Corner mounting bolts on front bezel
    for bx in (2, sx - 3):
        for bz in (z_base + 2, z_base + box_h - 3):
            g.set(bx, y_front, bz, RIVET)

    # 2. Top "ON" status bar (lz = 24..29, x = 3..14)
    on_bg = (24, 52, 20) if is_on else METAL_DEEP
    on_fg = ON_LIT if is_on else ON_DIM
    for z in range(z_base + 24, z_base + 30):
        for x in range(3, sx - 3):
            g.set(x, y_front, z, on_bg)
            g.set(x, y_front + 1, z, on_bg)
    draw_text(g, "ON", 5, y_front, z_base + 28, on_fg)
    if is_on:
        # Subtle lit green edge pips flanking "ON"
        g.set(3, y_front, z_base + 26, ON_GLOW)
        g.set(sx - 4, y_front, z_base + 26, ON_GLOW)

    # 3. Bottom "OFF" status bar (lz = 2..7, x = 2..15)
    off_bg = METAL_DEEP if is_on else (56, 18, 18)
    off_fg = OFF_DIM if is_on else OFF_LIT
    for z in range(z_base + 2, z_base + 8):
        for x in range(2, sx - 2):
            g.set(x, y_front, z, off_bg)
            g.set(x, y_front + 1, z, off_bg)
    draw_text(g, "OFF", 3, y_front, z_base + 6, off_fg)
    if not is_on:
        g.set(2, y_front, z_base + 4, OFF_GLOW)
        g.set(sx - 3, y_front, z_base + 4, OFF_GLOW)

    # 4. Central colored switch bezel + recessed dark toggle cavity (lz = 9..22, x = 3..14)
    for z in range(z_base + 9, z_base + 23):
        for x in range(3, sx - 3):
            is_border = x in (3, sx - 4) or z in (z_base + 9, z_base + 22)
            if is_border:
                if z == z_base + 22 or x == 3:
                    bcol = col_hi
                elif z == z_base + 9 or x == sx - 4:
                    bcol = col_dk
                else:
                    bcol = col_mid
                g.set(x, y_front, z, bcol)
                g.set(x, y_front + 1, z, col_mid)
            else:
                # 2-voxel deep dark cavity behind the toggle lever (y_front..y_front+1 left empty)
                g.set(x, y_front + 2, z, CAVITY)
                g.set(x, y_front + 3, z, CAVITY)

    # Metallic pivot hinge bar across the center of the cavity (lz = 15..16)
    for z in (z_base + 15, z_base + 16):
        for x in range(5, sx - 5):
            g.set(x, y_front + 1, z, METAL_SH if z == z_base + 15 else METAL_LT)
            g.set(x, y_front + 2, z, METAL_DK)

    # 5. Sculpted 3D colored toggle paddle (angled UP when ON, angled DOWN when OFF!)
    # Projects proudly forward in front of y_front so the state is unmistakable from any angle.
    if is_on:
        # Lever sweeps UP (lz = 16..22) and OUTWARD (y_front+1 -> y_front-3)
        steps = [
            (z_base + 16, y_front + 1, y_front + 2),
            (z_base + 17, y_front, y_front + 1),
            (z_base + 18, y_front - 1, y_front),
            (z_base + 19, y_front - 2, y_front - 1),
            (z_base + 20, y_front - 3, y_front - 1),
            (z_base + 21, y_front - 3, y_front - 1),
            (z_base + 22, y_front - 2, y_front - 1),
        ]
    else:
        # Lever sweeps DOWN (lz = 15..9) and OUTWARD (y_front+1 -> y_front-2)
        steps = [
            (z_base + 15, y_front + 1, y_front + 2),
            (z_base + 14, y_front, y_front + 1),
            (z_base + 13, y_front - 1, y_front),
            (z_base + 12, y_front - 2, y_front - 1),
            (z_base + 11, y_front - 2, y_front - 1),
            (z_base + 10, y_front - 2, y_front - 1),
            (z_base + 9, y_front - 1, y_front),
        ]

    for idx, (z, y0, y1) in enumerate(steps):
        for y in range(max(0, y0), y1 + 1):
            for x in range(5, sx - 5):
                # Grip handle wider/brighter at the outer tip
                if idx >= 4:
                    col = col_hi if (y == max(0, y0) or idx == 6) else col_mid
                elif idx >= 2:
                    col = col_mid if x not in (5, sx - 6) else col_dk
                else:
                    col = col_dk
                g.set(x, y, z, col)


def build_switch_off(col_hi, col_mid, col_dk):
    """Build the 18x12x44 OFF wall switch (housing + twin floor conduit pipes)."""
    sx, sy, sz = 18, 12, 44
    g = RgbGrid(sx, sy, sz)

    # Twin brushed-steel conduit pipes running vertically from cave floor (z=0..12)
    # Placed at x=4..6 and x=11..13, y=5..8 (flush against the cave wall)
    for px0 in (4, 11):
        for z in range(0, 13):
            is_collar = z in (0, 1, 11)
            for y in range(4 if is_collar else 5, 10 if is_collar else 9):
                for x in range(px0 - (1 if is_collar else 0), px0 + (4 if is_collar else 3)):
                    if is_collar:
                        col = METAL_MID if y <= 5 else METAL_DK
                    else:
                        if x == px0:
                            col = METAL_HI if y == 5 else METAL_LT
                        elif x == px0 + 1:
                            col = METAL_LT if y == 5 else METAL_MID
                        else:
                            col = METAL_SH if y <= 6 else METAL_DK
                    g.set(x, y, z, col)

    # Housing sits at z = 12..43, front bezel at y = 3, back embedded into cave wall at y = 11
    paint_housing(g, z_base=12, y_front=3, depth=9, col_hi=col_hi, col_mid=col_mid, col_dk=col_dk, is_on=False)
    return g


def build_switch_on(col_hi, col_mid, col_dk):
    """Build the 18x13x32 ON switch housing overlay (drawn over OFF housing when active)."""
    sx, sy, sz = 18, 13, 32
    g = RgbGrid(sx, sy, sz)

    # Housing fills z = 0..31, front bezel at y = 3 (lever extends out to y = 0!),
    # depth = 10 (y = 3..12) so when positioned slightly proud of the OFF housing it
    # completely covers the OFF faceplate and down-lever with zero Z-fighting.
    paint_housing(g, z_base=0, y_front=3, depth=10, col_hi=col_hi, col_mid=col_mid, col_dk=col_dk, is_on=True)
    return g


def main():
    out_dir = _Path("assets/models/props")
    out_dir.mkdir(parents=True, exist_ok=True)

    for name, (hi, mid, dk) in SWITCH_COLORS.items():
        for state, builder in (("off", build_switch_off), ("on", build_switch_on)):
            grid = builder(hi, mid, dk)
            path = out_dir / f"cave_switch_{name}_{state}.vox"
            sx, sy, sz, data, pal = grid.done()
            n = write_vox(str(path), sx, sy, sz, data, pal)
            print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels, {len(pal)} colors)")


if __name__ == "__main__":
    main()
