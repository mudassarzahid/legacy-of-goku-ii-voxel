#!/usr/bin/env python3
"""Sculpt the pipe runs, doorways and stalagmites of the underground laboratory
(areas 8/61-8/65, 4/61), bound in interiors/cavelab_machines.ini.
"""

import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "tools", "assets", "lib"))
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

OUT_PROPS = os.path.join(ROOT, "assets", "models", "props")

# Palette sampled from 8/63 & 8/65 2D art
WHITE = (255, 255, 255)
BLUE_VHI = (213, 213, 255)
CORE_HI = (148, 205, 255)

# Purple lab conduit pipe palette (matching 8/61, 8/62, 8/64 2D art & cavelab furniture)
PIPE_HI = (208, 132, 252)
PIPE_LT = (172, 76, 245)
PIPE_MID = (132, 24, 220)
PIPE_SH = (92, 0, 176)
PIPE_DK = (56, 0, 112)
FLANGE_HI = (220, 176, 252)
FLANGE_MID = (156, 92, 212)
FLANGE_DK = (74, 24, 132)

# Teal laboratory doorway arch palette (sampled from 8/61, 8/62, 8/64 2D art)
TEAL_HI = (64, 224, 224)
TEAL_LT = (0, 205, 205)
TEAL_MID = (0, 156, 156)
TEAL_DK = (0, 123, 123)
TEAL_DEEP = (0, 72, 80)
DOOR_VOID = (8, 10, 18)

# Dark cave stalagmite palette (sampled from 4/61/1 2D art)
STALAG_HI = (176, 102, 44)
STALAG_MID = (139, 82, 41)
STALAG_DK = (98, 57, 32)
STALAG_SH = (66, 46, 36)
STALAG_DEEP = (41, 41, 41)

GLOW = {WHITE, CORE_HI, BLUE_VHI}


def draw_segment(g, p0, p1, r, paint):
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    steps = max(1, int(math.ceil(math.dist(p0, p1) * 2.5)))
    for i in range(steps + 1):
        t = i / steps
        px = x0 + (x1 - x0) * t
        py = y0 + (y1 - y0) * t
        pz = z0 + (z1 - z0) * t
        for z in range(int(math.floor(pz - r)), int(math.ceil(pz + r)) + 1):
            for y in range(int(math.floor(py - r)), int(math.ceil(py + r)) + 1):
                for x in range(int(math.floor(px - r)), int(math.ceil(px + r)) + 1):
                    dx, dy, dz = x - px, y - py, z - pz
                    if dx * dx + dy * dy + dz * dz <= r * r:
                        c = paint(dx, dy, dz, r) if callable(paint) else paint
                        if c is not None:
                            g.set(x, y, z, c)


def pipe_shade(u, v, r):
    t = (-u * 0.65 - v * 0.75) / max(1.0, r)
    if t > 0.55:
        return PIPE_HI
    if t > 0.15:
        return PIPE_LT
    if t > -0.25:
        return PIPE_MID
    if t > -0.60:
        return PIPE_SH
    return PIPE_DK


def draw_vpipe(g, cx, cy, z0, z1, r=2.4, flange_zs=()):
    for z in range(z0, z1 + 1):
        fl = any(abs(z - fz) <= 1 for fz in flange_zs)
        rr = r + 0.9 if fl else r
        for y in range(max(0, int(cy - rr - 1)), min(g.sy, int(cy + rr + 2))):
            for x in range(max(0, int(cx - rr - 1)), min(g.sx, int(cx + rr + 2))):
                dx, dy = x - cx, y - cy
                if dx * dx + dy * dy <= rr * rr:
                    if fl:
                        col = FLANGE_HI if (dx < -0.8 or dy < -0.8) else (FLANGE_MID if dy < 1.0 else FLANGE_DK)
                    else:
                        col = pipe_shade(dx, dy, rr)
                    g.set(x, y, z, col)


def draw_hpipe_x(g, x0, x1, cy, cz, r=2.4, flange_xs=()):
    for x in range(x0, x1 + 1):
        fl = any(abs(x - fx) <= 1 for fx in flange_xs)
        rr = r + 0.9 if fl else r
        for z in range(max(0, int(cz - rr - 1)), min(g.sz, int(cz + rr + 2))):
            for y in range(max(0, int(cy - rr - 1)), min(g.sy, int(cy + rr + 2))):
                dy, dz = y - cy, z - cz
                if dy * dy + dz * dz <= rr * rr:
                    if fl:
                        col = FLANGE_HI if (dz > 0.8 or dy < -0.8) else (FLANGE_MID if dz > -0.8 else FLANGE_DK)
                    else:
                        col = pipe_shade(-dz, dy, rr)
                    g.set(x, y, z, col)


def draw_hpipe_y(g, cx, y0, y1, cz, r=2.4, flange_ys=()):
    for y in range(min(y0, y1), max(y0, y1) + 1):
        fl = any(abs(y - fy) <= 1 for fy in flange_ys)
        rr = r + 0.9 if fl else r
        for z in range(max(0, int(cz - rr - 1)), min(g.sz, int(cz + rr + 2))):
            for x in range(max(0, int(cx - rr - 1)), min(g.sx, int(cx + rr + 2))):
                dx, dz = x - cx, z - cz
                if dx * dx + dz * dz <= rr * rr:
                    if fl:
                        col = FLANGE_HI if (dz > 0.8 or dx < -0.8) else (FLANGE_MID if dz > -0.8 else FLANGE_DK)
                    else:
                        col = pipe_shade(dx, -dz, rr)
                    g.set(x, y, z, col)


def draw_elbow_ball(g, cx, cy, cz, r=2.8):
    draw_segment(g, (cx, cy, cz), (cx, cy, cz), r,
                 lambda dx, dy, dz, rad: pipe_shade(dx - dz * 0.5, dy, rad))


def build_lab_pipes_61():
    """8/61 north wall overhead horizontal purple pipe with four drops to console and both tanks."""
    W, D, H = 140, 26, 64
    g = RgbGrid(W, D, H, glow=GLOW)
    wy = 4.0   # front pipe plane clearing the protruding cave-rock buttress between the two tanks
    ty = 14.0  # tank/wall plane 10 px north of wy (hits centerline of both storage tanks)
    hz = 59.5  # top horizontal header height

    # Main top horizontal header (x=4..132, tile 14.5..30.5)
    draw_hpipe_x(g, 4, 132, wy, hz, r=2.4, flange_xs=(46, 52, 80, 102, 108))

    # Subtle dark wall-mounting struts behind the header (kept below pipe top so they don't spike up)
    for bx in (4, 52, 92, 120):
        g.box(bx - 1, bx + 1, int(wy) + 2, D - 1, int(hz) - 2, int(hz), FLANGE_DK)

    # Drop 1 (westmost): down at x=4 to z=28, jog east to x=20, down to z=8, east into console
    draw_vpipe(g, 4.0, wy, 28, int(hz), r=2.4, flange_zs=(44,))
    draw_elbow_ball(g, 4.0, wy, hz)
    draw_elbow_ball(g, 4.0, wy, 28.0)
    draw_hpipe_x(g, 4, 20, wy, 28.0, r=2.4)
    draw_elbow_ball(g, 20.0, wy, 28.0)
    draw_vpipe(g, 20.0, wy, 8, 28, r=2.4, flange_zs=(19,))
    draw_elbow_ball(g, 20.0, wy, 8.0)
    draw_hpipe_x(g, 20, 28, wy, 8.0, r=2.3, flange_xs=(23,))

    # Drop 2: down at x=52 (tile 20.5) to z=18, then elbow north & east into left tank side
    draw_vpipe(g, 52.0, wy, 18, int(hz), r=2.4, flange_zs=(55, 36))
    draw_elbow_ball(g, 52.0, wy, hz, r=3.1)
    draw_elbow_ball(g, 52.0, wy, 18.0)
    draw_hpipe_y(g, 52.0, int(wy), int(ty), 18.0, r=2.3)
    draw_elbow_ball(g, 52.0, ty, 18.0)
    draw_hpipe_x(g, 52, 62, ty, 18.0, r=2.3, flange_xs=(56,))

    # Drop 3: down at x=108 (tile 27.5) all the way to the floor (z=0..59) in front of the rock buttress
    draw_vpipe(g, 108.0, wy, 0, int(hz), r=2.4, flange_zs=(1, 24, 55))
    draw_elbow_ball(g, 108.0, wy, hz, r=3.1)
    draw_hpipe_y(g, 108.0, int(wy) + 2, 16, 24.0, r=1.5)

    # Cross-tie horizontal bar connecting Drop 3 (x=108) and Drop 4 (x=132) at z=24
    draw_hpipe_x(g, 108, 132, wy, 24.0, r=2.3, flange_xs=(111, 129))

    # Drop 4: down at x=132 (tile 30.5) to z=10, then elbow north & east into right tank side
    draw_vpipe(g, 132.0, wy, 10, int(hz), r=2.4, flange_zs=(24, 42))
    draw_elbow_ball(g, 132.0, wy, hz)
    draw_elbow_ball(g, 132.0, wy, 10.0)
    draw_hpipe_y(g, 132.0, int(wy), int(ty), 10.0, r=2.3)
    draw_elbow_ball(g, 132.0, ty, 10.0)
    draw_hpipe_x(g, 132, 139, ty, 10.0, r=2.3, flange_xs=(135,))

    return g


def build_lab_pipes_nw():
    """8/62 & 8/64 NW pair of horizontal pipes from west wall joining a vertical drop to the jar."""
    W, D, H = 68, 22, 64
    g = RgbGrid(W, D, H, glow=GLOW)
    wy = 12.0

    # Two horizontal pipes emerging from the left cave wall (x=0..52)
    draw_hpipe_x(g, 0, 52, wy, 59.0, r=2.4, flange_xs=(22, 46))
    draw_hpipe_x(g, 0, 52, wy, 43.0, r=2.4, flange_xs=(22, 46))
    # Subtle dark back mounts anchoring into the north cave wall behind (below pipe tops)
    for bx in (12, 34, 52):
        for bz in (43, 59):
            g.box(bx - 1, bx + 1, int(wy) + 2, D - 1, bz - 2, bz, FLANGE_DK)

    # Vertical drop at x=52 (tile 13.5) down to z=10
    draw_vpipe(g, 52.0, wy, 10, 59, r=2.4, flange_zs=(26, 43))
    draw_elbow_ball(g, 52.0, wy, 59.0)
    draw_elbow_ball(g, 52.0, wy, 43.0, r=3.1)
    draw_elbow_ball(g, 52.0, wy, 10.0)

    # Bottom elbow bends south to jar centerline (y=4) and enters jar base east (x=52..67)
    draw_hpipe_y(g, 52.0, 4, int(wy), 10.0, r=2.3)
    draw_elbow_ball(g, 52.0, 4.0, 10.0)
    draw_hpipe_x(g, 52, 67, 4.0, 10.0, r=2.3, flange_xs=(58,))

    return g


def build_lab_pipe_mid():
    """8/62 & 8/64 short low purple pipe connecting the jar base to the north console with floor drop."""
    W, D, H = 34, 12, 16
    g = RgbGrid(W, D, H, glow=GLOW)
    cy = 5.5
    hz = 10.0

    # Horizontal connecting pipe from jar (x=0) to console (x=33)
    draw_hpipe_x(g, 0, W - 1, cy, hz, r=2.3, flange_xs=(6, 14, 24))
    # Short vertical drop into floor at x=14 (tile 20.5)
    draw_vpipe(g, 14.0, cy, 0, int(hz), r=2.3, flange_zs=(1,))
    draw_elbow_ball(g, 14.0, cy, hz, r=3.0)

    return g


def build_lab_pipe_se():
    """8/62 & 8/64 short low double horizontal purple pipe bridging the two SE consoles."""
    W, D, H = 30, 16, 15
    g = RgbGrid(W, D, H, glow=GLOW)

    # Upper/rear pipe and lower/front pipe bridging between the two consoles
    draw_hpipe_x(g, 0, W - 1, 10.5, 10.0, r=2.3, flange_xs=(7, 15, 22))
    draw_hpipe_x(g, 0, W - 1, 5.0, 5.0, r=2.3, flange_xs=(7, 15, 22))
    # Coupling tie bar joining the twin pipes at x=15
    draw_segment(g, (15.0, 5.0, 5.0), (15.0, 10.5, 10.0), 1.8,
                 lambda dx, dy, dz, r: FLANGE_MID if dz > 0 else FLANGE_DK)

    return g


def build_lab_door_arch():
    """Upright metallic teal lab doorway arch with bevelled bulkhead frame and recessed dark opening."""
    W, D, H = 46, 14, 46
    g = RgbGrid(W, D, H, glow=GLOW)
    cx = (W - 1) / 2.0
    arch_z0 = 26.0
    outer_rx, outer_rz = 22.5, 19.5
    inner_rx, inner_rz = 16.0, 14.0

    for z in range(H):
        for y in range(D):
            for x in range(W):
                dx = x - cx
                if z < arch_z0:
                    in_outer = abs(dx) <= outer_rx
                    in_inner = abs(dx) <= inner_rx
                else:
                    dz = z - arch_z0
                    in_outer = (dx / outer_rx) ** 2 + (dz / outer_rz) ** 2 <= 1.0
                    in_inner = (dx / inner_rx) ** 2 + (dz / inner_rz) ** 2 <= 1.0

                if not in_outer:
                    continue

                if in_inner:
                    # Deep pitch-black doorway opening recessed inside the arch tunnel (hollow y=0..9)
                    if y >= 10:
                        g.set(x, y, z, DOOR_VOID if y < D - 1 else TEAL_DEEP)
                    # Narrow riveted door-stop flange along the inner west jamb (matches 2D art)
                    elif x in (7, 8) and 2 <= y <= 9 and z < arch_z0 + 3:
                        is_rivet = (y == 2 and z % 5 == 2)
                        g.set(x, y, z, TEAL_HI if is_rivet else (TEAL_MID if x == 8 else TEAL_DK))
                    continue

                # Structural teal metallic arch casing (y = 0..13) with bevelled front & back rims
                if y in (0, D - 1):
                    if z < arch_z0:
                        if abs(dx) > outer_rx - 1.2:
                            continue
                    else:
                        dz = z - arch_z0
                        if (dx / (outer_rx - 1.0)) ** 2 + (dz / (outer_rz - 1.0)) ** 2 > 1.0:
                            continue

                if z < arch_z0:
                    near_inner = abs(dx) <= inner_rx + 1.5
                else:
                    dz = z - arch_z0
                    near_inner = (dx / (inner_rx + 1.5)) ** 2 + (dz / (inner_rz + 1.5)) ** 2 <= 1.0

                is_seam = (z in (9, 18, 26)) or (z >= arch_z0 and abs(dx) in (7, 8))
                is_bolt = (y in (1, 2) and z < arch_z0 and z % 6 == 3 and abs(abs(dx) - 19.0) < 0.8)

                if is_bolt:
                    col = TEAL_DEEP
                elif near_inner and y >= 3:
                    col = TEAL_DEEP if y >= 7 else TEAL_DK
                elif is_seam:
                    col = TEAL_DK
                elif y <= 1:
                    # Crisp bright teal front rim matching the 2D art's highlights
                    if z >= arch_z0 + 12 or dx < -15:
                        col = TEAL_HI if (y == 0 and z >= arch_z0 + 14) else TEAL_LT
                    elif dx > 15:
                        col = TEAL_MID
                    else:
                        col = TEAL_LT
                elif y >= D - 2:
                    col = TEAL_DK if dx > 0 else TEAL_MID
                else:
                    # Deep metallic teal casing top & sides (avoid glowing cyan awning look)
                    col = TEAL_MID if dx < 4 else TEAL_DK
                g.set(x, y, z, col)

    # Dark sill strip under the recessed tunnel floor
    g.box(int(cx - inner_rx), int(cx + inner_rx), 8, D - 1, 0, 0, DOOR_VOID)

    return g


def build_cave_stalagmite():
    """Slim pointed dark cave stalagmite spire with a smaller shoulder tooth (4/61/1)."""
    W, D, H = 14, 12, 37
    g = RgbGrid(W, D, H, glow=GLOW)

    # Tall slender primary spire (centered slightly east at x=8.5, y=5.5, rising to z=36)
    # plus a shorter jagged secondary dark tooth on the west shoulder (x=3.6, y=6.2, rising to z=18).
    def paint_spire(cx, cy, r_base_x, r_base_y, height, seed):
        for z in range(height):
            t = z / max(1.0, height - 1.0)
            flare = 0.22 * max(0.0, 1.0 - t * 4.0) ** 2
            rx = max(0.9, r_base_x * ((1.0 - t) ** 1.02 + flare))
            ry = max(0.9, r_base_y * ((1.0 - t) ** 1.02 + flare))
            for y in range(D):
                for x in range(W):
                    dx, dy = x - cx, y - cy
                    ang = math.atan2(dy, dx)
                    flute = 1.0 + 0.16 * math.sin(ang * 5.0 + seed) + 0.08 * math.cos(ang * 3.0 - z * 0.15)
                    d = math.hypot(dx / (rx * flute), dy / (ry * flute))
                    if d <= 1.0:
                        n = h3(x, y, z // 2, seed)
                        vein = (dx < -0.2 and (math.sin(ang * 4.0 + z * 0.12) > 0.15))
                        if vein or dx < -rx * 0.25:
                            col = STALAG_DEEP if n > 0.15 else STALAG_SH
                        elif dx > rx * 0.25 and dy < ry * 0.35:
                            col = STALAG_HI if (n > 0.75 and z > 4) else STALAG_MID
                        elif dy > ry * 0.35:
                            col = STALAG_SH if n > 0.45 else STALAG_DEEP
                        else:
                            col = STALAG_DK if n > 0.35 else STALAG_SH
                        g.set(x, y, z, col)

    paint_spire(3.6, 6.2, 2.9, 2.7, 18, seed=31)
    paint_spire(8.4, 5.5, 4.2, 3.6, 37, seed=17)

    for x, y, col in ((2, 4, STALAG_DEEP), (5, 3, STALAG_SH), (11, 7, STALAG_DK), (6, 8, STALAG_DEEP)):
        g.set(x, y, 0, col)
        g.set(x, y, 1, col)

    return g


MODELS = (
    (OUT_PROPS, "cavelab_pipes_header.vox", build_lab_pipes_61),
    (OUT_PROPS, "cavelab_pipes_wall.vox", build_lab_pipes_nw),
    (OUT_PROPS, "cavelab_pipe_short.vox", build_lab_pipe_mid),
    (OUT_PROPS, "cavelab_pipe_double.vox", build_lab_pipe_se),
    (OUT_PROPS, "cavelab_door_arch.vox", build_lab_door_arch),
    (OUT_PROPS, "cave_stalagmite.vox", build_cave_stalagmite),
)


def main():
    for folder, name, build in MODELS:
        os.makedirs(folder, exist_ok=True)
        sx, sy, sz, data, pal = build().done()
        path = os.path.join(folder, name)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"{name}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colors")


if __name__ == "__main__":
    main()
