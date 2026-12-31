#!/usr/bin/env python3
"""Generate shared cave, lab, and storage props in assets/models/props/.

Writes cave_generator_tank, cave_generator_pipes, cave_barrel_green,
cave_crate_wood, and cave_barrel_wood.

Run from the repository root:
  python3 tools/assets/props/make_cave_props.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, fill_box, h3, hollow_interior, set_vox, write_vox  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Green cylindrical laboratory generator tank with red dome
#    (cave_generator_tank.vox): 32 x 32 x 64 px
# ---------------------------------------------------------------------------
def build_generator_tank():
    sx, sy, sz = 32, 32, 64
    data = bytearray(sx * sy * sz)
    pal = [
        (24, 65, 0),      # 1: darkest olive groove / shadow
        (65, 106, 0),     # 2: deep olive shade
        (98, 131, 0),     # 3: main olive metal
        (139, 180, 41),   # 4: bright olive highlight
        (172, 205, 98),   # 5: specular olive sheen
        (205, 255, 172),  # 6: crisp rim glint
        (16, 16, 18),     # 7: recessed dark panel / vent
        (0, 238, 32),     # 8: glowing green indicator switch
        (238, 24, 24),    # 9: glowing red indicator switch
        (115, 12, 12),    # 10: deep crimson dome base
        (172, 18, 18),    # 11: mid crimson dome
        (222, 32, 32),    # 12: bright ruby dome
        (255, 88, 88),    # 13: warm red specular
        (255, 210, 210),  # 14: crisp dome glint
    ]
    cx, cy = sx * 0.5, sy * 0.5

    # Main cylindrical body (z 0..49, radius 14.5 with recessed seam rings).
    for z in range(0, 50):
        seam = z in (2, 28, 29, 48)
        flange = z in (0, 1, 3, 30, 49)
        rad = 14.8 if flange else (13.9 if seam else 14.5)
        for y in range(0, sy):
            for x in range(0, sx):
                dx, dy = (x + 0.5) - cx, (y + 0.5) - cy
                d = math.hypot(dx, dy)
                if d > rad:
                    continue
                if seam:
                    c = 1
                elif z == 0:
                    c = 1
                elif z == 49 and d < 12.6:
                    c = 2
                else:
                    # Smooth directional metallic shading across cylinder.
                    lit = (-dx * 0.55 - dy * 0.45) / max(1.0, rad)
                    if lit > 0.52:
                        c = 5
                    elif lit > 0.12:
                        c = 4
                    elif lit > -0.32:
                        c = 3
                    else:
                        c = 2
                    if flange and lit > 0.25:
                        c = min(6, c + 1)
                set_vox(data, sx, sy, sz, x, y, z, c)

    # Rivets around the upper & mid flanges.
    for rz in (3, 30, 49):
        for k in range(12):
            ang = k * (2.0 * math.pi / 12.0)
            rx = int(round(cx + 14.6 * math.cos(ang)))
            ry = int(round(cy + 14.6 * math.sin(ang)))
            if 0 <= rx < sx and 0 <= ry < sy:
                set_vox(data, sx, sy, sz, rx, ry, rz, 1)

    # Front recessed control switch panel (facing south, vy near 1..3, z 13..22).
    for z in range(13, 23):
        for x in range(13, 19):
            # Find cylinder front surface at this x.
            dx = (x + 0.5) - cx
            fy = int(round(cy - math.sqrt(max(0.0, 14.5 * 14.5 - dx * dx))))
            border = x in (13, 18) or z in (13, 22)
            if border:
                set_vox(data, sx, sy, sz, x, max(0, fy), z, 7)
            else:
                set_vox(data, sx, sy, sz, x, max(0, fy), z, 7)
                if 18 <= z <= 20:
                    set_vox(data, sx, sy, sz, x, max(0, fy - 1), z, 8)
                elif 14 <= z <= 16:
                    set_vox(data, sx, sy, sz, x, max(0, fy - 1), z, 9)

    # Twin dark vertical vent slots on upper south face (z 34..39).
    for vx in (14, 17):
        dx = (vx + 0.5) - cx
        fy = int(round(cy - math.sqrt(max(0.0, 14.5 * 14.5 - dx * dx))))
        for z in range(34, 40):
            set_vox(data, sx, sy, sz, vx, max(0, fy), z, 7)

    # Glossy crimson-red dome cap on top (z 50..63, r 12.8).
    for z in range(50, sz):
        dz = (z - 49.5) / 13.5
        if dz > 1.0:
            continue
        r_slice = 12.8 * math.sqrt(max(0.0, 1.0 - dz * dz))
        for y in range(0, sy):
            for x in range(0, sx):
                dx, dy = (x + 0.5) - cx, (y + 0.5) - cy
                d = math.hypot(dx, dy)
                if d > r_slice:
                    continue
                # Specular glint on NW/upper dome lobe.
                glint = math.hypot((dx + 3.8) / 3.8, (dy + 3.5) / 3.5, (dz - 0.65) / 0.35)
                if glint < 0.85:
                    c = 14
                elif glint < 1.35:
                    c = 13
                elif dz > 0.45 and dx < 4.0:
                    c = 12
                elif dz > 0.20:
                    c = 11
                else:
                    c = 10
                set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# ---------------------------------------------------------------------------
# 2. Connecting green industrial pipe manifold (cave_generator_pipes.vox)
#    40 x 12 x 44 px (bridges twin generator tanks)
# ---------------------------------------------------------------------------
def build_generator_pipes():
    sx, sy, sz = 40, 12, 44
    data = bytearray(sx * sy * sz)
    pal = [
        (24, 65, 0),      # 1: dark olive shadow
        (65, 106, 0),     # 2: deep olive
        (98, 131, 0),     # 3: main pipe olive
        (139, 180, 41),   # 4: highlight olive
        (172, 205, 98),   # 5: bright rim highlight
    ]
    cy = sy * 0.5

    def h_pipe(x0, x1, cz, rad=2.1):
        for x in range(x0, x1 + 1):
            collar = x in (x0 + 10, x0 + 22)
            rr = rad + 0.8 if collar else rad
            for y in range(0, sy):
                for z in range(max(0, int(cz - rr - 1)), min(sz, int(cz + rr + 2))):
                    dy, dz = (y + 0.5) - cy, (z + 0.5) - cz
                    if math.hypot(dy, dz) <= rr:
                        c = 5 if dz > 1.0 else (4 if dz > -0.4 else (3 if dz > -1.3 else 2))
                        if collar and abs(dz) < 1.0:
                            c = 1 if (x % 2 == 0) else 4
                        set_vox(data, sx, sy, sz, x, y, z, c)

    def v_pipe(cx_p, z0, z1, rad=2.1):
        for z in range(z0, z1 + 1):
            collar = z in (z0, z0 + 1, 20, 36)
            rr = rad + (1.2 if z <= z0 + 1 else 0.7) if collar else rad
            for y in range(0, sy):
                for x in range(max(0, int(cx_p - rr - 1)), min(sx, int(cx_p + rr + 2))):
                    dx, dy = (x + 0.5) - cx_p, (y + 0.5) - cy
                    if math.hypot(dx, dy) <= rr:
                        c = 4 if dx < 0 else (3 if dx < 1.2 else 2)
                        if z == z0:
                            c = 1
                        set_vox(data, sx, sy, sz, x, y, z, c)

    # Upper & lower horizontal bridge pipes + vertical drop leg.
    h_pipe(0, 31, 36.0, 2.0)
    h_pipe(0, 31, 21.0, 2.0)
    v_pipe(31.0, 0, 37, 2.0)
    # Short horizontal stub connecting right-hand tank at upper/lower elbows.
    h_pipe(30, sx - 1, 36.0, 1.9)
    h_pipe(30, sx - 1, 21.0, 1.9)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# ---------------------------------------------------------------------------
# 3. Ribbed olive-green metal industrial oil drum (cave_barrel_green.vox)
#    16 x 16 x 22 px
# ---------------------------------------------------------------------------
def build_drum_stack():
    """Three staggered rows above the four individually bound drums."""
    sx, sy, sz, drum, pal = build_barrel_green()
    width = sx * 3
    data = bytearray(width * sy * sz * 3)
    for tier in range(3):
        for i in range(3 - tier):
            for row in range(sy * sz):
                start = (tier * sy * sz + row) * width + sx * i + tier * sx // 2
                data[start:start+sx] = drum[row*sx:(row+1)*sx]
    return width, sy, sz * 3, data, pal


def build_gate_post():
    """Three hazard bands on the green pillars flanking the pass."""
    sx, sy, sz = 14, 14, 39
    pal = [(24, 56, 8), (57, 148, 0), (98, 229, 8), (164, 255, 49), (238, 255, 37)]
    data = bytearray(sx * sy * sz)
    for z in range(sz):
        h = z % 13
        for y in range(sy):
            for x in range(sx):
                if x in (0, 13) and y in (0, 13):
                    continue
                c = 4 if h == 12 else 3 if h >= 8 else 2
                if 3 <= h < 7:
                    c = 5 if (x + y - h) % 8 < 4 else 1
                set_vox(data, sx, sy, sz, x, y, z, c)
    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


def build_barrel_green():
    sx, sy, sz = 16, 16, 22
    data = bytearray(sx * sy * sz)
    pal = [
        (24, 65, 0),      # 1: dark groove
        (65, 106, 0),     # 2: shaded olive
        (98, 131, 0),     # 3: main drum olive
        (139, 180, 41),   # 4: lit olive
        (172, 205, 98),   # 5: bright rim highlight
        (205, 255, 172),  # 6: crisp glint
    ]
    cx, cy = sx * 0.5, sy * 0.5

    for z in range(0, sz):
        rib = z in (0, 1, 7, 14, 20, 21)
        rad = 7.5 if rib else 7.0
        for y in range(0, sy):
            for x in range(0, sx):
                dx, dy = (x + 0.5) - cx, (y + 0.5) - cy
                d = math.hypot(dx, dy)
                if d > rad:
                    continue
                if z == sz - 1 and d < 5.7:
                    continue  # recessed top lid
                if z == sz - 2 and d < 5.7:
                    # Top drum lid with two small dark bung caps.
                    bung1 = math.hypot(dx + 2.2, dy + 1.5) < 1.3
                    bung2 = math.hypot(dx - 2.4, dy - 1.8) < 1.0
                    c = 1 if (bung1 or bung2) else (4 if dx < 1.0 else 3)
                else:
                    lit = (-dx * 0.6 - dy * 0.4) / max(1.0, rad)
                    if lit > 0.45:
                        c = 5 if rib else 4
                    elif lit > 0.0:
                        c = 4 if rib else 3
                    elif lit > -0.45:
                        c = 3 if rib else 2
                    else:
                        c = 2 if rib else 1
                    if z in (6, 13, 19):
                        c = max(1, c - 1)
                set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# ---------------------------------------------------------------------------
# 4. Diagonal-braced wooden shipping crate (cave_crate_wood.vox)
#    24 x 16 x 22 px (3 tiles wide x 2 tiles deep; tiles flush in clusters)
# ---------------------------------------------------------------------------
def build_crate_wood():
    sx, sy, sz = 24, 16, 22
    data = bytearray(sx * sy * sz)
    pal = [
        (74, 42, 22),     # 1: dark crevice / nail head
        (98, 57, 32),     # 2: deep shadow wood
        (139, 82, 41),    # 3: dark plank wood
        (172, 98, 65),    # 4: mid cedar plank
        (189, 106, 41),   # 5: warm frame timber
        (205, 131, 82),   # 6: lit frame timber
        (222, 164, 131),  # 7: bright bevel highlight
        (246, 238, 230),  # 8: crisp top-edge glint
    ]

    # Solid inner plank core (inset 1 px from outer frame beams).
    for z in range(1, sz - 1):
        for y in range(1, sy - 1):
            for x in range(1, sx - 1):
                # Vertical planks on front/back, horizontal planks on top.
                seam_x = (x % 4 == 0)
                grain = h3(x, y, z, 23)
                if z == sz - 2:
                    c = 3 if seam_x else (5 if grain > 0.5 else 4)
                else:
                    c = 2 if seam_x else (4 if grain > 0.45 else 3)
                set_vox(data, sx, sy, sz, x, y, z, c)

    # Chunky 2-px perimeter frame stiles & rails on all 12 edges.
    for z in range(0, sz):
        for y in range(0, sy):
            for x in range(0, sx):
                ex = x < 2 or x >= sx - 2
                ey = y < 2 or y >= sy - 2
                ez = z < 2 or z >= sz - 2
                if (ex and ey) or (ex and ez) or (ey and ez):
                    if z == sz - 1:
                        c = 7 if (y < 2 or x < 2) else 6
                        if x == 0 or y == 0:
                            c = 8 if (x + y) % 5 != 0 else 7
                    elif z == 0:
                        c = 2
                    elif y == 0:
                        c = 6 if (ex or z >= sz - 2) else 5
                    else:
                        c = 5 if z > 8 else 4
                    set_vox(data, sx, sy, sz, x, y, z, c)

    # Diagonal cross-brace planks on front (y=0), back (y=sy-1), top (z=sz-1),
    # and left/right sides (x=0, sx-1).
    for z in range(2, sz - 2):
        u = (z - 2) / float(sz - 5)
        bx_f = 2 + u * (sx - 5)
        for x in range(2, sx - 2):
            if abs(x - bx_f) <= 1.5:
                set_vox(data, sx, sy, sz, x, 0, z, 6 if x < bx_f else 5)
                set_vox(data, sx, sy, sz, x, sy - 1, z, 4)
        by_s = 2 + u * (sy - 5)
        for y in range(2, sy - 2):
            if abs(y - by_s) <= 1.4:
                set_vox(data, sx, sy, sz, 0, y, z, 5)
                set_vox(data, sx, sy, sz, sx - 1, y, z, 4)
    # Top diagonal brace (SW to NE matching GBA crate top!).
    for y in range(2, sy - 2):
        u = (y - 2) / float(sy - 5)
        bx_t = 2 + u * (sx - 5)
        for x in range(2, sx - 2):
            if abs(x - bx_t) <= 1.6:
                set_vox(data, sx, sy, sz, x, y, sz - 1, 7 if x < bx_t else 6)

    # Dark iron corner nail dots on front & top frame corners.
    for nx in (1, sx - 2):
        for nz in (1, sz - 2):
            set_vox(data, sx, sy, sz, nx, 0, nz, 1)
        for ny in (1, sy - 2):
            set_vox(data, sx, sy, sz, nx, ny, sz - 1, 1)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# ---------------------------------------------------------------------------
# 5. Iron-hooped coopered wooden barrel (cave_barrel_wood.vox)
#    16 x 16 x 20 px
# ---------------------------------------------------------------------------
def build_barrel_wood():
    sx, sy, sz = 16, 16, 20
    data = bytearray(sx * sy * sz)
    pal = [
        (68, 38, 20),     # 1: dark stave seam
        (98, 57, 32),     # 2: deep cedar stave
        (139, 82, 41),    # 3: main barrel wood
        (172, 98, 65),    # 4: warm lit wood
        (205, 131, 82),   # 5: bright rim wood
        (48, 48, 52),     # 6: dark iron band
        (90, 90, 96),     # 7: mid iron band
        (132, 132, 138),  # 8: lit iron band
        (184, 184, 190),  # 9: metal rivet highlight
    ]
    cx, cy = sx * 0.5, sy * 0.5

    for z in range(0, sz):
        # Classic coopered belly curve: wider in the middle, tapered at ends.
        t = (z - (sz - 1) * 0.5) / ((sz - 1) * 0.5)
        bulge = 1.0 - 0.14 * (t * t)
        hoop = z in (4, 5, 13, 14)
        rad = 7.4 * bulge + (0.35 if hoop else 0.0)
        for y in range(0, sy):
            for x in range(0, sx):
                dx, dy = (x + 0.5) - cx, (y + 0.5) - cy
                d = math.hypot(dx, dy)
                if d > rad:
                    continue
                if z == sz - 1 and d < rad - 1.3:
                    continue  # recessed top lid
                if z == sz - 2 and d < rad - 1.3:
                    # Horizontal top lid planks.
                    plank_seam = (y % 3 == 0)
                    c = 1 if plank_seam else (4 if dy < 0 else 3)
                elif hoop:
                    lit = (-dx * 0.55 - dy * 0.45) / max(1.0, rad)
                    ang = math.atan2(dy, dx)
                    rivet = abs(math.sin(ang * 4.0)) > 0.96 and z in (4, 14)
                    if rivet:
                        c = 9
                    elif lit > 0.25:
                        c = 8
                    elif lit > -0.25:
                        c = 7
                    else:
                        c = 6
                else:
                    ang = math.atan2(dy, dx)
                    stave = int(math.floor((ang + math.pi) / (2.0 * math.pi) * 12.0))
                    seam = abs(((ang + math.pi) / (2.0 * math.pi) * 12.0) - stave - 0.5) > 0.43
                    lit = (-dx * 0.55 - dy * 0.45) / max(1.0, rad)
                    if seam:
                        c = 1
                    elif z == sz - 1:
                        c = 5 if lit > 0 else 4
                    elif lit > 0.35:
                        c = 4
                    elif lit > -0.25:
                        c = 3
                    else:
                        c = 2
                set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


def shipping_case(grid, left, front, bottom, width=47, height=44):
    """Recessed tongue-and-groove panels in a mitred frame, with diagonal battens."""
    depth = 31
    seam, shadow, cedar, honey, light, edge = (
        (103, 50, 23), (143, 71, 34), (183, 99, 48),
        (213, 132, 74), (232, 161, 106), (255, 207, 165),
    )

    def panel(u, v, w, h, lid):
        a, b = min(u, w-1-u), min(v, h-1-v)
        if min(a, b) < 4:
            if a == b == 2:
                return seam
            if u == 0 or v == h-1:
                return edge if lid else light
            if u == w-1 or v == 0:
                return shadow
            return light if lid else honey
        slope = (h-9) / (w-9)
        brace = (v-4 - (u-4)*slope) / math.hypot(slope, 1)
        if -2 <= brace < 2:
            if brace < -0.5:
                return shadow
            if brace >= 1:
                return light if lid else honey
            return cedar
        return None

    def timber(x, y, z):
        x, y, z = x-left, y-front, z-bottom
        if (z == 0 and bottom) or (z == height-1 and height == 20):
            return shadow
        if z in (0, height-1):
            return panel(x, y, width, depth, True)
        if y in (0, depth-1):
            return panel(x, z, width, height, False)
        if x in (0, width-1):
            return panel(y, z, depth, height, False)
        u = y if x in (1, width-2) else x
        grain = (u-3) % 8
        if grain == 0:
            return shadow if z == height-2 else seam
        if grain == 1:
            return light
        if grain == 7:
            return cedar
        if z == height-2:
            return light if (u//8)%2 else honey
        return honey if (u//8)%2 else cedar

    grid.box(left, left+width-1, front, front+depth-1, bottom, bottom+height-1, timber)


def build_store_crates():
    # Six lids, staggered two tiles east. At the exposed east end the top
    # case spans two smaller packing boxes, the narrow one on the outside.
    g = RgbGrid(175, 63, 44)
    for x in (0, 48, 96):
        shipping_case(g, x, 0, 0)
    for x in (32, 80):
        shipping_case(g, x, 32, 0)
    shipping_case(g, 128, 32, 0, 29, 20)
    shipping_case(g, 158, 32, 0, 17, 20)
    shipping_case(g, 128, 32, 20, 47, 24)
    return g.done()


def build_wall_lamp():
    brass = [(91, 48, 27), (158, 85, 32), (223, 142, 49), (255, 205, 87)]
    bulb = [(255, 165, 37), (255, 208, 64), (255, 242, 122), (255, 255, 229)]
    g = RgbGrid(16, 20, 28, glow=bulb)
    # Backplate, bent arm and stepped socket.
    g.box(3, 12, 14, 19, 9, 25, brass[0])
    g.box(4, 11, 13, 14, 10, 24, brass[1])
    g.box(6, 9, 4, 15, 23, 26, brass[2])
    g.box(6, 9, 4, 9, 20, 27, brass[1])
    for y in range(14):
        for x in range(16):
            r = math.hypot(x-7.5, y-6.5)
            if r < 7:
                g.box(x, x, y, y, 1, 2, brass[2])
                g.box(x, x, y, y, 19, 20, brass[3])
            if r < 5.5:
                g.set(x, y, 0, brass[0])
                g.box(x, x, y, y, 21, 22, brass[1])
            for z in range(3, 19):
                d = math.hypot(r, max(0, abs(z-11)-5))
                if d < 5.1:
                    g.set(x, y, z, bulb[min(3, z-2, 20-z)])
                if 5.2 <= r < 7.2 and (z == 8 or x in (4, 11) or y in (6, 7)):
                    g.set(x, y, z, brass[1 if z == 8 else 2])
    return g.done()


def main():
    out_dir = os.path.join("assets", "models", "props")
    models = [
        ("cave_generator_tank.vox", build_generator_tank),
        ("cave_generator_pipes.vox", build_generator_pipes),
        ("cave_barrel_green.vox", build_barrel_green),
        ("cave_drum_stack.vox", build_drum_stack),
        ("cave_gate_post.vox", build_gate_post),
        ("cave_store_crates.vox", build_store_crates),
        ("cave_wall_lamp.vox", build_wall_lamp),
        ("cave_crate_wood.vox", build_crate_wood),
        ("cave_barrel_wood.vox", build_barrel_wood),
    ]
    for fname, fn in models:
        sx, sy, sz, data, pal = fn()
        path = os.path.join(out_dir, fname)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
