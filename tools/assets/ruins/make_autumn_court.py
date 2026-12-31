#!/usr/bin/env python3
"""The autumn castle's sluice court. Units are game pixels, +y is north."""

from autumn_mask import spout
from make_autumn_castle import curtain, embrasure
from make_forest_ruins import (
    C_BLACK, C_BRK_DARK, C_CAP_LT, C_CAP_MD,
    C_IRON_MD, C_MORTAR, C_ROOF_DK, C_ROOF_RIM, C_ROOF_S, C_ROOF_TOP,
    C_ROOF_W, C_SLATE_DK, C_SLATE_MD, C_VOID, Grid, add_turret, brick_color,
)
from voxlib import h2


def return_wall(south, east=False):
    # The passage separates the two returns. The south bay meets the
    # gatehouse on a straight joint, half a bay beyond the second spire.
    south_width, north_width = (176, 52) if east else (160, 44)
    width = south_width if south else north_width
    g = Grid(width, 184, 80)
    # The east passage runs four tiles past the tower, the west three.
    axis = 40 if east else 32
    if south:
        curtain(g)
        g.fill(0, 0, 0, axis - 8, 40, 61, 0)
        for cx in (64, 96, 152 if east else 144):
            embrasure(g, cx)
        add_turret(g, axis + 88, 9, 0, 61, spire_h=19, r_shaft=7.8, seed=120)
    start = g.sy - 16 if south else 0
    for x in range(axis):
        for z in range(56):
            c = brick_color(x, z) if z < 49 else C_CAP_MD if z == 49 else C_CAP_LT
            g.fill(x, start, z, x + 1, start + 16, z + 1, c)
        g.fill(x, start, 56, x + 1, start + 16, 57, C_ROOF_S if x % 8 == 0 else C_ROOF_TOP)
    for y in range(9 if south else 0, g.sy):
        for z in range(49):
            g.fill(axis - 7, y, z, axis + 7, y + 1, z + 1, brick_color(y, z, under_lip=z >= 47))
        g.fill(axis - 8, y, 49, axis + 8, y + 1, 56, C_CAP_LT if y % 16 else C_CAP_MD)
        g.fill(axis - 8, y, 49, axis + 8, y + 1, 50, C_CAP_MD)
        for x in range(axis - 8, axis + 8):
            edge = x < axis - 6 or x >= axis + 6
            top = 60 if edge else 56
            joint = (y + 4 * (x // 6 % 2)) % 8 == 0 or x % 6 == 0
            g.fill(x, y, 56, x + 1, y + 1, top + 1, C_ROOF_S if joint else C_ROOF_TOP)
            if edge:
                g.set(x, y, top, C_ROOF_RIM if y % 8 else C_ROOF_S)
    for cy in (9, 92, 174):
        add_turret(g, axis, cy, 0, 61, spire_h=19, r_shaft=7.8, seed=cy)
    if east:
        for i in range(0, len(g.data), width):
            g.data[i:i + width] = g.data[i:i + width][::-1]
    corner = ("south" if south else "north") + ("east" if east else "west")
    g.save(f"autumn_{corner}.vox")


def fence(front=False):
    # The front rail spans eight bays, with posts every four tiles.
    length, pitch = (256, 32) if front else (216, 35)
    g = Grid(6, length, 24)
    for z in (4, 11, 18):
        g.fill(2, 1, z, 4, length - 1, z + 2, C_BLACK)
        g.fill(2, 1, z + 2, 4, length - 1, z + 3, C_SLATE_MD)
    for y in range(4, length - 4, 8):
        g.fill(2, y, 5, 4, y + 2, 19, C_VOID)
        for z in (8, 15):
            g.fill(2, y, z, 4, y + 5, z + 1, C_SLATE_DK)
            g.fill(2, y + 4, z, 4, y + 5, z + 2, C_VOID)
    # The side models already supply both corner posts.
    for y in range(pitch if front else 3, length, pitch):
        g.fill(1, y - 2, 0, 5, y + 2, 22, C_VOID)
        g.fill(1, y - 2, 1, 5, y - 1, 22, C_SLATE_DK)
        for z in (1, 19):
            g.fill(0, y - 3, z, 6, y + 3, z + 2, C_BLACK)
            g.fill(0, y - 3, z + 2, 6, y + 3, z + 3, C_SLATE_MD)
        g.fill(2, y - 1, 22, 4, y + 1, 24, C_IRON_MD)
    g.save("autumn_front_rail.vox" if front else "autumn_railing.vox")


def tunnel():
    # Three tiles of masonry on either side of a four-tile passage.
    g = Grid(84, 68, 49)
    for z in range(36):
        for y in range(2, 66):
            g.fill(2, y, z, 82, y + 1, z + 1, brick_color(y, z, face="E"))
        for x in range(2, 82):
            g.set(x, 2, z, brick_color(x, z, under_lip=z >= 33))
        if z < 32:
            g.fill(26, 2, z, 58, 34, z + 1, 0)
            g.fill(26, 34, z, 58, 35, z + 1, C_BLACK)
            for x in (25, 58):
                for y in range(2, 34):
                    g.set(x, y, z, brick_color(y, z, face="E") if y < 14 else C_MORTAR)
    for x in (21, 58):
        for z in range(0, 32, 8):
            g.fill(x, 1, z + 1, x + 5, 3, z + 8, C_CAP_MD)
    g.fill(20, 1, 32, 64, 3, 36, C_BRK_DARK)
    for x in range(21, 64, 7):
        g.fill(x, 0, 32, x + 6, 3, 36, C_CAP_MD)
    g.fill(39, 0, 30, 45, 3, 36, C_CAP_LT)
    # Hipped stone roof with an inset flagstone deck and raised border.
    for y in range(g.sy):
        for x in range(g.sx):
            edge = min(x, g.sx - 1 - x, y, g.sy - 1 - y)
            top = 37 + min(9, edge)
            c = C_ROOF_W if x < 9 or y >= 59 else C_ROOF_S
            g.fill(x, y, 36, x + 1, y + 1, top, c)
            if edge < 2:
                c = C_ROOF_DK if not edge else C_ROOF_RIM
            elif edge in (9, 10):
                top += 2
                c = C_ROOF_RIM
            elif edge > 10:
                joint = (x + (y // 10 % 2) * 8) % 16 == 0 or y % 10 == 0
                c = C_ROOF_S if joint else C_ROOF_W if h2(x // 16, y // 10) < 0.2 else C_ROOF_TOP
            g.fill(x, y, 37, x + 1, y + 1, top + 1, c)
    g.save("autumn_sluice.vox")


if __name__ == "__main__":
    return_wall(True)
    return_wall(False)
    return_wall(True, east=True)
    return_wall(False, east=True)
    fence()
    fence(front=True)
    tunnel()
    spout()
