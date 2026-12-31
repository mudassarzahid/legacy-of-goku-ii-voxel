#!/usr/bin/env python3
"""The autumn fortress shares masonry and slate turrets with the ruined keep."""

from make_forest_ruins import (
    C_BLACK, C_BRK_DARK, C_CAP_HI, C_CAP_LT, C_CAP_MD,
    C_MORTAR, C_ROOF_RIM, C_ROOF_S, C_ROOF_TOP, C_ROOF_W,
    Grid, add_turret, brick_color, coping_color,
)
from voxlib import h2, hollow_interior, write_vox


def curtain(g):
    # The 2D pitch is eleven tiles per tower. Continue the parapet and
    # stone walk through both ends of each module, without end caps.
    for x in range(g.sx):
        for z in range(49):
            g.fill(x, 8, z, x + 1, 38, z + 1, brick_color(x, z, under_lip=z >= 47))
        for y in range(6, 40):
            for z in range(49, 56):
                color = coping_color(x, y, is_hi_edge=z == 55, is_lo_edge=z == 49)
                if z == 49 or x % 16 == 0:
                    color = C_CAP_MD
                g.set(x, y, z, color)
            edge = min(y - 6, 39 - y)
            block = h2(x // 8, y // 6)
            shade = C_ROOF_TOP if block < 0.65 else C_ROOF_W
            if (x + (y // 6 % 2) * 4) % 8 == 0 or y % 6 == 0:
                shade = C_ROOF_S
            g.set(x, y, 56, shade)
            if edge < 3:
                g.fill(x, y, 57, x + 1, y + 1, 60, shade)
                g.set(x, y, 60, C_ROOF_RIM if x % 8 else C_ROOF_S)


def embrasure(g, cx):
    # The walker can stand under the parapet. Splay the reveal down and
    # out towards the court so the wall walk doesn't seal off the sightline.
    for y in range(8, 38):
        half = min(16, 10 + y - 8)
        sill = max(0, 27 - (y - 8) * 2)
        g.fill(cx - half, y, sill, cx + half, y + 1, 44, 0)
    g.fill(cx - 11, 6, 22, cx + 11, 9, 27, C_CAP_LT)
    g.fill(cx - 11, 6, 22, cx + 11, 9, 23, C_CAP_MD)
    g.fill(cx - 11, 6, 26, cx + 11, 9, 27, C_CAP_HI)


def portal(g):
    # The gate is an actor. A deep black reveal remains if it opens.
    g.fill(80, 8, 0, 112, 31, 32, 0)
    g.fill(80, 31, 0, 112, 32, 32, C_BLACK)
    for x in (74, 112):
        for z in range(0, 32, 8):
            g.fill(x, 6, z, x + 6, 10, z + 8, C_MORTAR)
            g.fill(x, 5, z + 1, x + 6, 10, z + 8, C_CAP_MD)
    g.fill(74, 5, 32, 118, 10, 39, C_BRK_DARK)
    for x in range(74, 118, 11):
        g.fill(x, 4, 33, x + 10, 9, 39, C_CAP_MD)
    g.fill(92, 3, 32, 100, 8, 40, C_CAP_LT)


def section(gate):
    g = Grid(176, 40, 80)
    curtain(g)
    for x in (48, 136):
        add_turret(g, x, 9, 0, 61, spire_h=19, r_shaft=7.8, seed=x)
    for x in (16, 160) if gate else (16, 72, 104, 160):
        embrasure(g, x)
    if gate:
        portal(g)
    g.save("autumn_gatehouse.vox" if gate else "autumn_curtain.vox")


def door():
    # Keep the face shallower than the game's floating door emblem.
    palette = [(75, 73, 75), (122, 120, 122), (155, 155, 155), (187, 187, 187),
               (208, 208, 208), (223, 223, 223), (255, 255, 255)]
    g = Grid(32, 3, 32)
    g.fill(0, 2, 0, 32, 3, 32, 1)
    for x in range(32):
        for z in range(32):
            edge = min(x % 16, 15 - x % 16, z, 31 - z)
            if edge < 3:
                g.set(x, 1, z, (2, 4, 6)[edge])
            else:
                g.set(x, 2, z, 6 if (x - z) % 18 < 5 else 5)
    for x in (1, 14, 17, 30):
        for z in range(3, 32, 5):
            g.set(x, 0, z, 7)
    shell = hollow_interior(g.sx, g.sy, g.sz, g.data)
    write_vox("assets/models/ruins/autumn_gate.vox", g.sx, g.sy, g.sz, shell, palette)


if __name__ == "__main__":
    section(True)
    section(False)
    door()
