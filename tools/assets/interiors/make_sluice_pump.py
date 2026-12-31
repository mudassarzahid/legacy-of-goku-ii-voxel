#!/usr/bin/env python3
"""Generate the industrial sluice pump (areas 2/51, 3/0) at scale 0.5.

Includes a 1-voxel brick backing at y = sy - 1 to replace the cleared wall rows
behind the pump while leaving the coping and top brick course intact.

Run from the repository root:
  python3 tools/assets/interiors/make_sluice_pump.py
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "tools", "assets", "lib"))

import voxlib  # noqa: E402

# Brushed steel palette for pipes, control cabinet, and plinth.
PIPE_SPEC = (218, 218, 222)
PIPE_HI = (188, 188, 192)
PIPE_LT = (160, 160, 164)
PIPE_MID = (132, 132, 136)
PIPE_DK = (104, 104, 108)
PIPE_SHAD = (78, 78, 82)

# Darker gunmetal iron palette for the riveted spherical pressure boiler.
BOILER_SPEC = (224, 224, 228)
BOILER_HI = (176, 176, 180)
BOILER_LT = (142, 142, 146)
BOILER_MID = (114, 114, 118)
BOILER_DK = (90, 90, 94)
BOILER_SHAD = (68, 68, 72)

STEEL_DEEP = (54, 54, 58)
CHARCOAL = (36, 36, 40)
SCREEN_BLK = (14, 14, 18)

LED_BRIGHT = (0, 255, 0)
LED_DARK = (0, 145, 0)

# Autumn courtyard brick palette, tuned slightly deeper so direct sun matches y=4 seamlessly.
BRICK_HI = (154, 88, 56)
BRICK_MID = (126, 72, 36)
BRICK_WARM = (108, 50, 8)
BRICK_DK = (88, 50, 26)
BRICK_MORTAR = (58, 34, 20)

# Top-front-left metallic light direction (in .vox coords: +x east, -y south/front, +z up).
_LX, _LY, _LZ = -0.52, -0.58, 0.63
_LL = math.sqrt(_LX * _LX + _LY * _LY + _LZ * _LZ)
LX, LY, LZ = _LX / _LL, _LY / _LL, _LZ / _LL


def pipe_shade(nx, ny, nz):
    """Quantize a surface normal into gleaming galvanized pipe steel tones."""
    ndotl = nx * LX + ny * LY + nz * LZ
    if ndotl >= 0.84:
        return PIPE_SPEC
    if ndotl >= 0.54:
        return PIPE_HI
    if ndotl >= 0.22:
        return PIPE_LT
    if ndotl >= -0.10:
        return PIPE_MID
    if ndotl >= -0.42:
        return PIPE_DK
    return PIPE_SHAD


def boiler_shade(nx, ny, nz, spec_boost=0.0):
    """Quantize a surface normal into darker gunmetal boiler steel with tight highlights."""
    ndotl = nx * LX + ny * LY + nz * LZ + spec_boost
    if ndotl >= 0.96:
        return BOILER_SPEC
    if ndotl >= 0.72:
        return BOILER_HI
    if ndotl >= 0.34:
        return BOILER_LT
    if ndotl >= -0.02:
        return BOILER_MID
    if ndotl >= -0.36:
        return BOILER_DK
    return BOILER_SHAD


def paint_brick_backing(g, y_back, z_top):
    """Paint the 1-voxel-thick rear brick wall backing matching the castle masonry."""
    for z in range(0, z_top):
        course = z // 16
        cz = z % 16
        stagger = 16 if (course % 2 == 0) else 0
        lower_bias = -0.14 if z < 24 else (-0.06 if z < 44 else 0.0)
        for x in range(g.sx):
            bx = (x + stagger) % 32
            brick_id = (x + stagger) // 32
            n = voxlib.h3(x // 2, course, z // 2, seed=41) + lower_bias
            bn = voxlib.h2(brick_id, course, seed=97)
            if cz == 0 or bx == 0:
                c = BRICK_MORTAR if (voxlib.h2(x, z, seed=7) < 0.70) else BRICK_DK
            elif cz == 15:
                c = BRICK_HI if (n + bn * 0.25 > 0.46) else BRICK_MID
            elif cz == 14 and bx > 1:
                c = BRICK_HI if (n > 0.66) else BRICK_MID
            elif cz == 1 or bx == 1:
                c = BRICK_DK if (n < 0.56) else BRICK_WARM
            else:
                v = n * 0.65 + bn * 0.35
                if v > 0.80:
                    c = BRICK_HI
                elif v > 0.45:
                    c = BRICK_MID
                elif v > 0.22:
                    c = BRICK_WARM
                else:
                    c = BRICK_DK
            g.set(x, y_back, z, c)


def paint_plinth(g, y_front, y_back):
    """Heavy industrial steel base plinth with 9 recessed front vent bays & anchor bolts."""
    # Solid inner plinth core.
    g.box(0, g.sx - 1, y_front + 3, y_back, 0, 7, PIPE_MID)
    # Front upper overhanging deck & chamfer.
    g.box(0, g.sx - 1, y_front, y_back, 5, 7, PIPE_MID)
    # Crisp bright steel front deck bevel & dark shadow strip beneath.
    g.box(0, g.sx - 1, y_front, y_front, 7, 7, PIPE_HI)
    g.box(0, g.sx - 1, y_front, y_front, 6, 6, PIPE_LT)
    g.box(0, g.sx - 1, y_front, y_front, 5, 5, PIPE_SHAD)
    # Subtle side bevels.
    g.box(0, 0, y_front, y_back, 5, 7, PIPE_LT)
    g.box(g.sx - 1, g.sx - 1, y_front, y_back, 5, 7, PIPE_DK)
    # Lower front face with 9 dark rectangular ventilation slots (pitch = 16 vox = 8 world px).
    g.box(0, g.sx - 1, y_front, y_front + 2, 0, 4, PIPE_SHAD)
    g.box(0, g.sx - 1, y_front, y_front, 0, 0, STEEL_DEEP)
    for bay in range(9):
        bx0 = bay * 16 + 2
        bx1 = bx0 + 11
        g.erase(bx0, bx1, y_front, y_front + 1, 1, 3)
        g.box(bx0, bx1, y_front + 2, y_front + 2, 1, 3, CHARCOAL)
        g.box(bx0, bx1, y_front + 1, y_front + 1, 0, 0, CHARCOAL)
    # 4 raised front corner/frame anchor bolts matching the 2D rivets on the plinth deck.
    for bx in (4, 58, 118, 138):
        g.box(bx, bx + 1, y_front + 1, y_front + 2, 8, 8, PIPE_HI)
        g.set(bx, y_front + 1, 8, PIPE_SPEC)
        g.box(bx, bx + 1, y_back - 3, y_back - 2, 8, 8, PIPE_LT)


def paint_boiler_sphere(g, cx, cy, cz, rx, ry, rz, y_pipe):
    """Riveted gunmetal spherical pressure boiler seated low on a flanged collar."""
    # Low circular steel mounting collar anchoring the bottom belly onto the plinth (z = 8..10).
    for z in range(8, 11):
        crx = 20.5 - 0.8 * (z - 8)
        cry = 12.5 - 0.5 * (z - 8)
        for y in range(int(cy - cry) - 1, int(cy + cry) + 2):
            for x in range(int(cx - crx) - 1, int(cx + crx) + 2):
                d = ((x - cx) / crx) ** 2 + ((y - cy) / cry) ** 2
                if d <= 1.0:
                    g.set(x, y, z, STEEL_DEEP if z == 8 else BOILER_SHAD)

    # Main ellipsoidal gunmetal vessel with recessed equatorial weld seam & twin specular glints.
    seam_z = cz - 7
    for z in range(max(8, int(cz - rz) - 1), int(cz + rz) + 2):
        dz = (z - cz) / float(rz)
        if abs(dz) > 1.02:
            continue
        in_seam = (z == seam_z or z == seam_z + 1)
        near_lip = (z == seam_z + 2)
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            if y >= g.sy - 1:
                continue
            dy = (y - cy) / float(ry)
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
                dx = (x - cx) / float(rx)
                r2 = dx * dx + dy * dy + dz * dz
                r_lim = 0.94 if in_seam else 1.0
                if r2 <= r_lim:
                    nx = dx / rx
                    ny = dy / ry
                    nz = dz / rz
                    nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                    nx, ny, nz = nx / nl, ny / nl, nz / nl
                    if in_seam:
                        c = CHARCOAL if r2 > 0.80 else STEEL_DEEP
                    else:
                        # Primary & secondary glossy highlights on upper-front-left shoulder
                        # matching the twin bright glints in the 2D art.
                        h1 = (dx + 0.42) ** 2 + (dy + 0.68) ** 2 + (dz - 0.36) ** 2
                        h2 = (dx + 0.16) ** 2 + (dy + 0.82) ** 2 + (dz - 0.24) ** 2
                        if h1 < 0.042 or h2 < 0.018:
                            boost = 0.45
                        elif h1 < 0.10 or h2 < 0.045:
                            boost = 0.20
                        else:
                            boost = 0.0
                        c = boiler_shade(nx, ny, nz, spec_boost=boost)
                        if near_lip and nz < 0.25 and c in (BOILER_MID, BOILER_DK):
                            c = BOILER_SHAD
                    g.set(x, y, z, c)

    # Ring of precision machined metallic rivets just above the equatorial seam.
    rivet_z = seam_z + 4
    dz_r = (rivet_z - cz) / float(rz)
    ring_scale = math.sqrt(max(0.0, 1.0 - dz_r * dz_r))
    for i in range(8):
        # Offset angles so front rivets fall cleanly at ~(-135, -90, -45 deg) without spiking outer edges.
        ang = -math.pi * 0.88 + i * (2.0 * math.pi / 8.0)
        ux = math.cos(ang)
        uy = math.sin(ang)
        px = cx + ux * rx * ring_scale
        py = cy + uy * ry * ring_scale
        bx = int(round(px + ux * 0.45))
        by = int(round(py + uy * 0.45))
        if by >= g.sy - 1:
            continue
        for oz in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for ox in (-1, 0, 1):
                    if ox * ox + oy * oy + oz * oz <= 1:
                        rc = BOILER_SPEC if oz > 0 else (BOILER_HI if oz == 0 else BOILER_SHAD)
                        g.set(bx + ox, by + oy, rivet_z + oz, rc)

    # Concentric top flanged collar where Pipe #1 mounts onto the crown of the boiler.
    for z in range(cz + rz - 2, cz + rz + 4):
        cr = 9.8 if z <= cz + rz else 8.4
        for y in range(y_pipe - 11, y_pipe + 12):
            if y >= g.sy - 1:
                continue
            for x in range(cx - 11, cx + 12):
                d2 = (x - cx) ** 2 + (y - y_pipe) ** 2
                if d2 <= cr * cr:
                    if z == cz + rz - 2:
                        c = STEEL_DEEP
                    elif z == cz + rz + 3:
                        c = PIPE_HI if (x < cx) else PIPE_MID
                    else:
                        dl = math.sqrt(d2) or 1.0
                        c = pipe_shade((x - cx) / dl, (y - y_pipe) / dl, 0.25)
                    g.set(x, y, z, c)


def paint_control_panel(g, x0, x1, y_front, y_back, z0, z1):
    """Industrial control cabinet with 3 louvers, dark recessed CRT+green bar, & green LEDs."""
    # Main cabinet shell.
    g.box(x0, x1, y_front, y_back, z0, z1, PIPE_MID)
    # Dark recessed kickplate along base.
    g.box(x0, x1, y_front, y_front + 1, z0, z0 + 1, CHARCOAL)
    g.box(x0, x1, y_front + 2, y_back, z0, z0 + 1, STEEL_DEEP)

    # Side panel bevels.
    g.box(x0, x0, y_front, y_back, z0 + 2, z1 - 1, PIPE_LT)
    g.box(x1, x1, y_front, y_back, z0 + 2, z1 - 1, PIPE_DK)
    g.box(x0 + 1, x1 - 1, y_front, y_front, z0 + 2, z1 - 2, PIPE_MID)

    # Crisp bright metallic top bezel & overhanging cap rim.
    g.box(x0, x1, y_front, y_back, z1 - 1, z1, PIPE_LT)
    g.box(x0, x1, y_front, y_front, z1, z1, PIPE_SPEC)
    g.box(x0, x1, y_front, y_front, z1 - 1, z1 - 1, PIPE_HI)
    g.box(x0 + 1, x1 - 1, y_front, y_front, z1 - 2, z1 - 2, PIPE_SHAD)

    # Subtle textured inspection grating along front strip of top deck (matching 2D checkered top).
    for x in range(x0 + 2, x1 - 1):
        for y in range(y_front + 1, y_front + 5):
            if (x // 2 + y // 2) % 2 == 0:
                g.set(x, y, z1, PIPE_MID)

    # Raised rear upper manifold step (where Pipes #1 and #2 plug into the cabinet top).
    g.box(x0 + 1, x1 - 1, y_front + 5, y_back, z1 + 1, z1 + 4, PIPE_LT)
    g.box(x0 + 1, x1 - 1, y_front + 5, y_front + 5, z1 + 4, z1 + 4, PIPE_HI)
    g.box(x0 + 1, x1 - 1, y_front + 5, y_front + 5, z1 + 1, z1 + 1, PIPE_SHAD)

    # Left column: 3 horizontal ventilation louvers (x0+4..x0+11).
    lx0, lx1 = x0 + 4, x0 + 11
    for lz in (z0 + 5, z0 + 12, z0 + 19):
        g.erase(lx0, lx1, y_front, y_front, lz, lz + 1)
        g.box(lx0, lx1, y_front + 1, y_front + 1, lz, lz + 1, CHARCOAL)
        g.box(lx0, lx1, y_front, y_front, lz + 2, lz + 2, PIPE_SPEC)

    # Center column: dark recessed gauge / CRT compartment (x0+14..x0+27, z0+4..z0+26).
    mx0, mx1 = x0 + 14, x0 + 27
    mz0, mz1 = z0 + 4, z0 + 26
    g.box(mx0, mx1, y_front, y_front, mz0, mz1, STEEL_DEEP)
    g.erase(mx0 + 1, mx1 - 1, y_front, y_front + 1, mz0 + 1, mz1 - 1)
    g.box(mx0 + 1, mx1 - 1, y_front + 2, y_front + 2, mz0 + 1, mz1 - 1, SCREEN_BLK)
    # Upper glowing green status meter module inside the bay.
    g.box(mx0 + 2, mx1 - 2, y_front + 1, y_front + 1, mz1 - 8, mz1 - 2, PIPE_HI)
    g.box(mx0 + 3, mx1 - 3, y_front + 1, y_front + 1, mz1 - 7, mz1 - 3, LED_DARK)
    g.box(mx0 + 3, mx1 - 3, y_front + 1, y_front + 1, mz1 - 6, mz1 - 4, LED_BRIGHT)
    g.box(mx0 + 1, mx1 - 1, y_front + 1, y_front + 1, mz1 - 9, mz1 - 9, STEEL_DEEP)

    # Right column: glowing green indicator pad + 3 lower status LEDs (x0+30..x0+38).
    rx0, rx1 = x0 + 30, x0 + 38
    g.box(rx0, rx1, y_front, y_front, z0 + 16, z0 + 24, PIPE_HI)
    g.box(rx0 + 1, rx1 - 1, y_front, y_front, z0 + 17, z0 + 23, LED_BRIGHT)
    g.box(rx0 + 4, rx0 + 4, y_front, y_front, z0 + 17, z0 + 23, LED_DARK)
    g.box(rx0 + 1, rx1 - 1, y_front, y_front, z0 + 20, z0 + 20, LED_DARK)
    g.box(rx0, rx1, y_front, y_front, z0 + 5, z0 + 11, CHARCOAL)
    for ex in (rx0 + 1, rx0 + 4, rx0 + 7):
        g.box(ex, ex + 1, y_front, y_front, z0 + 6, z0 + 10, LED_BRIGHT)


def paint_pipe_segment(g, p0, p1, radius, y_center):
    """Draw a straight circular steel pipe in the X-Z plane between p0=(x0,z0) and p1=(x1,z1)."""
    x0, z0 = p0
    x1, z1 = p1
    dx, dz = x1 - x0, z1 - z0
    seg_len = math.hypot(dx, dz) or 1.0
    tx, tz = dx / seg_len, dz / seg_len
    px, pz = -tz, tx

    min_x = int(math.floor(min(x0, x1) - radius - 1))
    max_x = int(math.ceil(max(x0, x1) + radius + 1))
    min_z = int(math.floor(min(z0, z1) - radius - 1))
    max_z = int(math.ceil(max(z0, z1) + radius + 1))
    min_y = int(math.floor(y_center - radius - 1))
    max_y = int(math.ceil(y_center + radius + 1))

    r2_lim = radius * radius
    for z in range(max(0, min_z), min(g.sz, max_z + 1)):
        for x in range(max(0, min_x), min(g.sx, max_x + 1)):
            vx, vz = x - x0, z - z0
            along = vx * tx + vz * tz
            if along < -0.5 or along > seg_len + 0.5:
                continue
            perp = vx * px + vz * pz
            if abs(perp) > radius + 0.5:
                continue
            for y in range(max(0, min_y), min(g.sy - 1, max_y + 1)):
                vy = y - y_center
                d2 = perp * perp + vy * vy
                if d2 <= r2_lim:
                    dl = math.sqrt(d2) or 1.0
                    nx = (perp * px) / dl
                    ny = vy / dl
                    nz = (perp * pz) / dl
                    g.set(x, y, z, pipe_shade(nx, ny, nz))


def paint_pipe_elbow(g, cx, cz, bend_r, a0, a1, pipe_r, y_center):
    """Draw a smooth 90-degree torus elbow in the X-Z plane centered at (cx, cz)."""
    min_x = int(math.floor(cx - bend_r - pipe_r - 1))
    max_x = int(math.ceil(cx + bend_r + pipe_r + 1))
    min_z = int(math.floor(cz - bend_r - pipe_r - 1))
    max_z = int(math.ceil(cz + bend_r + pipe_r + 1))
    min_y = int(math.floor(y_center - pipe_r - 1))
    max_y = int(math.ceil(y_center + pipe_r + 1))
    r2_lim = pipe_r * pipe_r

    for z in range(max(0, min_z), min(g.sz, max_z + 1)):
        for x in range(max(0, min_x), min(g.sx, max_x + 1)):
            rx, rz = x - cx, z - cz
            ang = math.atan2(rz, rx)
            if ang < a0 - 0.04 or ang > a1 + 0.04:
                continue
            rad = math.hypot(rx, rz)
            dr = rad - bend_r
            if abs(dr) > pipe_r + 0.5:
                continue
            ux, uz = (rx / rad, rz / rad) if rad > 1e-6 else (1.0, 0.0)
            for y in range(max(0, min_y), min(g.sy - 1, max_y + 1)):
                vy = y - y_center
                d2 = dr * dr + vy * vy
                if d2 <= r2_lim:
                    dl = math.sqrt(d2) or 1.0
                    nx = (dr * ux) / dl
                    ny = vy / dl
                    nz = (dr * uz) / dl
                    g.set(x, y, z, pipe_shade(nx, ny, nz))


def paint_pipe_collar(g, x0, x1, z0, z1, radius, y_center, axis="x", dark=True):
    """Draw a machined pipe coupling ring or stepped base flange."""
    r2_lim = radius * radius
    if axis == "x":
        zc = 0.5 * (z0 + z1)
        for x in range(x0, x1 + 1):
            for z in range(int(zc - radius) - 1, int(zc + radius) + 2):
                for y in range(int(y_center - radius) - 1, int(y_center + radius) + 2):
                    if y >= g.sy - 1:
                        continue
                    d2 = (z - zc) ** 2 + (y - y_center) ** 2
                    if d2 <= r2_lim:
                        if dark:
                            c = STEEL_DEEP if (x == x0 or x == x1) else PIPE_SHAD
                        else:
                            dl = math.sqrt(d2) or 1.0
                            c = pipe_shade(0.0, (y - y_center) / dl, (z - zc) / dl)
                        g.set(x, y, z, c)
    else:
        xc = 0.5 * (x0 + x1)
        for z in range(z0, z1 + 1):
            for x in range(int(xc - radius) - 1, int(xc + radius) + 2):
                for y in range(int(y_center - radius) - 1, int(y_center + radius) + 2):
                    if y >= g.sy - 1:
                        continue
                    d2 = (x - xc) ** 2 + (y - y_center) ** 2
                    if d2 <= r2_lim:
                        if dark:
                            c = STEEL_DEEP if (z == z0 or z == z1) else PIPE_SHAD
                        else:
                            dl = math.sqrt(d2) or 1.0
                            c = pipe_shade((x - xc) / dl, (y - y_center) / dl, 0.2)
                        g.set(x, y, z, c)


def build_sluice_pump():
    sx, sy, sz = 144, 38, 80
    g = voxlib.RgbGrid(sx, sy, sz, glow=(LED_BRIGHT, LED_DARK))

    y_wall = sy - 1  # y = 37: flush against the standing rear brick wall
    y_plinth_front = 2
    y_pipe = 23

    # 1. Rear terracotta brick wall backing covering the 5 cleared wall rows (y=5..9).
    paint_brick_backing(g, y_wall, sz)

    # 2. Heavy steel base plinth with 9 recessed vent bays and deck bolts.
    paint_plinth(g, y_plinth_front, y_wall - 1)

    # 3. Left riveted gunmetal spherical pressure boiler seated low on the plinth.
    paint_boiler_sphere(g, cx=31, cy=20, cz=31, rx=29, ry=17, rz=25, y_pipe=y_pipe)

    # 4. Center-right industrial control panel cabinet.
    paint_control_panel(g, x0=64, x1=105, y_front=10, y_back=y_wall - 1, z0=8, z1=40)

    # 5. Tall overhead Pipe #1 (boiler crown -> left top of control cabinet).
    pipe_r = 6.6
    bend_r = 8.0
    # Vertical riser from boiler collar (z=57) up to elbow start (z=64).
    paint_pipe_segment(g, (31, 57), (31, 64), pipe_r, y_pipe)
    paint_pipe_elbow(g, 39, 64, bend_r, math.pi / 2.0, math.pi, pipe_r, y_pipe)
    paint_pipe_segment(g, (39, 72), (68, 72), pipe_r, y_pipe)
    paint_pipe_elbow(g, 68, 64, bend_r, 0.0, math.pi / 2.0, pipe_r, y_pipe)
    paint_pipe_segment(g, (76, 44), (76, 64), pipe_r, y_pipe)
    # Crisp machined coupling rings & cabinet socket flange.
    paint_pipe_collar(g, 46, 47, 72, 72, pipe_r + 0.5, y_pipe, axis="x", dark=True)
    paint_pipe_collar(g, 60, 61, 72, 72, pipe_r + 0.5, y_pipe, axis="x", dark=True)
    paint_pipe_collar(g, 76, 76, 54, 55, pipe_r + 0.4, y_pipe, axis="z", dark=True)
    paint_pipe_collar(g, 76, 76, 44, 48, pipe_r + 1.8, y_pipe, axis="z", dark=False)
    paint_pipe_collar(g, 76, 76, 44, 44, pipe_r + 2.0, y_pipe, axis="z", dark=True)

    # 6. Lower overhead Pipe #2 (right top of control cabinet -> floor plinth drain).
    paint_pipe_segment(g, (93, 44), (93, 49), pipe_r, y_pipe)
    paint_pipe_elbow(g, 101, 49, bend_r, math.pi / 2.0, math.pi, pipe_r, y_pipe)
    paint_pipe_segment(g, (101, 57), (119, 57), pipe_r, y_pipe)
    paint_pipe_elbow(g, 119, 49, bend_r, 0.0, math.pi / 2.0, pipe_r, y_pipe)
    paint_pipe_segment(g, (127, 8), (127, 49), pipe_r, y_pipe)
    # Coupling rings, cabinet socket flange, floor drain flange, and subtle rear wall clamp.
    paint_pipe_collar(g, 109, 110, 57, 57, pipe_r + 0.5, y_pipe, axis="x", dark=True)
    paint_pipe_collar(g, 93, 93, 44, 48, pipe_r + 1.8, y_pipe, axis="z", dark=False)
    paint_pipe_collar(g, 93, 93, 44, 44, pipe_r + 2.0, y_pipe, axis="z", dark=True)
    paint_pipe_collar(g, 127, 127, 34, 35, pipe_r + 0.4, y_pipe, axis="z", dark=True)
    paint_pipe_collar(g, 127, 127, 20, 21, pipe_r + 0.4, y_pipe, axis="z", dark=True)
    paint_pipe_collar(g, 127, 127, 8, 12, pipe_r + 2.2, y_pipe, axis="z", dark=False)
    paint_pipe_collar(g, 127, 127, 8, 8, pipe_r + 2.4, y_pipe, axis="z", dark=True)
    # Discreet rear wall anchor strap behind vertical downcomer.
    g.box(125, 129, y_pipe + 5, y_wall - 1, 26, 28, STEEL_DEEP)

    return g.done()


def main():
    out = os.path.join(ROOT, "assets", "models", "interiors", "sluice_pump.vox")
    sx, sy, sz, data, pal = build_sluice_pump()
    n = voxlib.write_vox(out, sx, sy, sz, data, pal)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} palette colors")


if __name__ == "__main__":
    main()
