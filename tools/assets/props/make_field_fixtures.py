#!/usr/bin/env python3
"""Sculpt the field fixtures bound in world/field_fixtures.ini. +Y points north."""

from itertools import pairwise
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from voxlib import RgbGrid, write_vox  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'buildings'))
from make_korin_tower import inlay  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / 'assets/models/props/fixtures'
WHITE, SILVER, STEEL, IRON = (240, 240, 240), (192, 194, 198), (123, 129, 137), (64, 66, 75)
GOLD, LEMON = (243, 163, 40), (255, 236, 98)
BLUE, CYAN = (41, 143, 254), (83, 242, 255)
WOOD, GRAIN, CUT = (167, 89, 49), (135, 66, 33), (213, 132, 83)


def turn(g, z, radius, color):
    cx, cy = (g.sx-1)/2, (g.sy-1)/2
    for y in range(math.ceil(cy-radius), math.floor(cy+radius)+1):
        for x in range(math.ceil(cx-radius), math.floor(cx+radius)+1):
            if (x-cx)**2+(y-cy)**2 <= radius**2:
                g.set(x, y, z, color)


def profile(z, points):
    """Linear sections between the shoulders of a turned part."""
    for (lo, r), (hi, s) in pairwise(points):
        if lo <= z <= hi:
            return r + (s-r)*(z-lo)/(hi-lo)
    raise ValueError(z)


def finial(capped=True):
    # The low ring, bulb and high ring are 16 px apart on the shaft.
    g = RgbGrid(24, 20, 108 if capped else 98)
    radii = [(0, 9), (1, 10), (4, 10), (7, 8), (9, 7), (10, 7), (11, 6),
             (26, 6), (27, 8), (29, 10), (31, 10), (33, 8), (34, 6),
             (53, 6), (54, 7), (56, 7), (57, 9), (60, 10), (62, 12),
             (65, 12), (68, 9), (70, 7), (71, 6), (88, 6), (89, 8),
             (91, 10), (93, 10)]
    if capped:
        radii.extend([(95, 8), (96, 6), (102, 6), (105, 5), (106, 4), (107, 2.5)])
    else:
        radii.extend([(94, 8), (95, 6), (97, 6)])
    trim = {0, 9, 26, 27, 33, 54, 57, 58, 69, 88, 89, 95, 102}
    for z in range(g.sz):
        radius = profile(z, radii)
        for y in range(20):
            for x in range(24):
                dx, dy = x-11.5, (y-9.5)*1.2
                if math.hypot(dx, dy) > radius:
                    continue
                t = (dx+.36*dy)/radius
                value = 247 if -.78 < t < -.36 else 220 if t < .22 else 196 if t < .7 else 172
                if z in trim:
                    value -= 55
                elif z in (4, 31, 64, 93, 104):
                    value += 8
                if not capped and z == 97:
                    value = 227
                g.set(x, y, z, (value, value, value))
                g.glow.add((value, value, value))
    return g


def stone_base(g):
    # The collision island occupies three cells across and two deep.
    foot = [(0, 20), (2, 24), (5, 24), (7, 21), (9, 21), (15, 17),
            (18, 12), (20, 12), (21, 9), (23, 9), (25, 11), (27, 11),
            (29, 8), (31, 8), (33, 11), (36, 12), (38, 11), (40, 8),
            (49, 8), (51, 10), (54, 12)]
    for z in range(55):
        base = profile(z, foot)
        for y in range(g.sy):
            for x in range(g.sx):
                dx, dy = x-23.5, (y-15.5)*1.5
                a = math.atan2(dx, -dy)
                rib = math.cos(16*a)
                radius = base
                value = 131 if z < 32 else 164
                if 8 <= z <= 18:
                    radius -= (1-rib)*1.25
                    value += round(rib*24)
                if z in (0, 6, 7, 19, 21, 29, 32, 39, 50):
                    value -= 39
                elif z in (5, 18, 26, 37, 49):
                    value += 25
                if 40 <= z < 49 and math.cos(10*a) < -.5:
                    value -= 23
                if math.hypot(dx, dy) <= radius:
                    v = 8*round((value - 13*math.sin(a))/8)
                    g.set(x, y, z, (v, v, v+2))


def bowl(g):
    # Six folded leaves curl up around an open socket.
    for y in range(g.sy):
        for x in range(g.sx):
            dx, dy = x-23.5, (y-15.5)*1.34
            r = math.hypot(dx, dy)
            fold = abs(math.remainder(math.atan2(dx, -dy)*6, math.tau))/math.pi
            top = 81 - round(15*fold**.75)
            for z in range(53, top+1):
                outer = profile(z, [(53, 11), (57, 16), (62, 20), (65, 20),
                                    (70, 17), (81, 10)]) - fold*2
                if max(0, min(outer-3, (z-58)*1.4)) <= r <= outer:
                    c = STEEL if fold > .8 else SILVER if fold > .49 or z < 57 else WHITE
                    if fold < .12 and z >= 58:
                        c = (213, 215, 216)
                    if z >= top-1:
                        c = (255, 254, 250)
                    g.set(x, y, z, c)


def bottle(g):
    # One voxel of glass around a turquoise liquid core and an empty neck.
    glass = [(0, 95, 145, 128), (3, 170, 212, 110), (24, 241, 252, 92), (165, 255, 255, 126)]
    water = [(0, 137, 193), (0, 195, 220), (13, 221, 231), (87, 255, 255)]
    brass = [(168, 90, 12), GOLD, LEMON, (255, 248, 172)]
    radii = [4, 6, 7, 8, 9, 9, 9, 9, 9, 8, 7, 6, 5, 4, 4, 4, 4, 5, 5, 4]
    for i, radius in enumerate(radii):
        # Include the horizontal shelves where the bulb widens or narrows.
        border = min(radii[i-1:i+2]) if i else 0
        for y in range(6, 26):
            for x in range(14, 34):
                dx, dy = x-23.5, y-15.5
                r = math.hypot(dx, dy)
                if r > radius:
                    continue
                tone = 3 if -6 < dx < -3 else 2 if dx < 2 else 1 if dx < 6 else 0
                shell = r > border or math.hypot(max(abs(dx), abs(dy))+1, min(abs(dx), abs(dy))) > radius
                if shell:
                    c = glass[tone]
                    if i in (5, 6):
                        c = brass[tone] if 3 < abs(dx) < 7 else (13, 96, 207)
                elif i <= 9:
                    c = water[3 if i == 9 else tone]
                else:
                    continue
                g.set(x, y, 73+i, c)
    for i, radius in enumerate((3, 3, 3, 3, 4, 5, 5, 4, 3, 2)):
        turn(g, 90+i, radius, brass[(0, 0, 1, 1, 0, 1, 2, 2, 3, 2)[i]])


def chalice():
    g = RgbGrid(48, 32, 100)
    stone_base(g)
    bowl(g)
    for z in range(60, 71):
        turn(g, z, 11, SILVER if z < 70 else STEEL)
    turn(g, 71, 9, WHITE)
    turn(g, 72, 7, GOLD)
    bottle(g)
    return g


def arrow_pad():
    g = RgbGrid(60, 56, 6)
    for y in range(g.sy):
        for x in range(g.sx):
            dx, dy = abs(x-29.5), y-27.5
            edge = min(30-dx, 28-abs(dy), (41-dx-abs(dy))*.707)
            if edge < 0:
                continue
            # Stepped double barb, with a bright lip on the cut stone.
            arrow = min(max(dx-5, -17-dy, dy-16), max(dx-14, dy+dx-19, 10-dx-dy),
                        max(dx-12, dy+dx-8, 1-dx-dy))
            if arrow <= 0:
                g.box(x, x, y, y, 0, 3, (174, 175, 177) if arrow < -1 else (149, 150, 152))
                continue
            top = 3 if edge < 1 else 4 if edge < 3 or edge >= 5 else 5
            color = (193, 194, 196) if edge < 3 else WHITE if edge < 5 else (203, 204, 206)
            g.box(x, x, y, y, 0, top-1, STEEL if edge < 1 else SILVER)
            g.set(x, y, top, color if arrow > 1 else (136, 137, 140) if dy > 0 else WHITE)
    return g


def ladder():
    g = RgbGrid(32, 84, 45)
    brass, lime, edge = (131, 146, 44), (184, 209, 66), (80, 95, 29)
    for x in (0, 28):
        g.box(x, x+3, 0, 6, 0, 42, brass)
        g.box(x, x+3, 5, 83, 39, 43, brass)
        g.box(x, x, 0, 0, 2, 41, edge)
        g.box(x, x+3, 0, 83, 43, 43, lime)
    for z in range(2, 42, 5):
        g.box(4, 27, 1, 4, z, z+2, edge)
        g.box(4, 27, 1, 4, z+2, z+2, lime)
    for y in range(2, 80, 5):
        g.box(4, 27, y, y+3, 40, 42, edge)
        g.box(4, 27, y+1, y+3, 42, 42, lime)
    for y in (0, 76):
        g.box(0, 31, y, y+7, 40, 44, brass)
        for x in (2, 29):
            g.set(x, y+4, 44, STEEL)
    return g


def picket():
    g = RgbGrid(8, 4, 16)
    for z in (3, 10):
        g.box(0, 7, 2, 3, z, z+1, GRAIN)
    g.box(2, 5, 0, 1, 0, 13, WOOD)
    g.box(3, 4, 0, 1, 14, 15, CUT)
    g.box(2, 2, 0, 0, 0, 13, CUT)
    g.set(4, 0, 11, IRON)
    return g


def warning_post(g, cx):
    # A flared cast shoe, raised diamond tread and a socket for the beacon.
    edge, mid, light = (97, 96, 101), (147, 147, 149), (211, 210, 210)
    for z, half in enumerate((6, 7, 7, 6, 5)):
        g.box(cx-half, cx+half-1, 0, 15, z, z, (edge, mid, mid, SILVER, light)[z])
    g.box(cx-6, cx+5, 2, 13, 5, 28, mid)
    g.box(cx-5, cx+4, 3, 12, 29, 30, edge)
    for side in (1, 14):
        g.box(cx-5, cx+4, side, side, 5, 27, edge)
        for dx in (-5, 4):
            g.box(cx+dx, cx+dx, side, side, 5, 28, light)
        for z in range(6, 23):
            for x in range(cx-4, cx+4):
                if (x + z) % 6 == 0 or (x - z) % 6 == 0:
                    g.set(x, side, z, SILVER)
                else:
                    g.set(x, side, z, mid)
        for z in (7, 24):
            g.box(cx-2, cx+1, side, side, z, z+2, IRON)
            face = 0 if side == 1 else 15
            g.box(cx-1, cx, face, face, z+1, z+2, light)

    # The outer cap is visible end-on down the road.
    end = cx-7 if cx == 8 else cx+6
    for z in range(6, 28):
        for y in range(3, 13):
            if y in (3, 12) or z in (6, 27):
                g.set(end, y, z, SILVER)
            if (y-7.5)**2 + (z-22)**2 <= 7:
                g.set(end, y, z, edge)
            if (y-7.5)**2 + (z-22)**2 <= 2:
                g.set(end, y, z, light)

    amber = [(153, 71, 16), (194, 84, 0), (231, 103, 0), (255, 131, 0),
             (255, 158, 33), (255, 195, 86), (255, 234, 155)]
    for x in range(cx-6, cx+6):
        for y in range(2, 14):
            dx, dy = x+.5-cx, y-7.5
            for z in range(28, 40):
                dz = z-33.5
                if dx*dx + dy*dy + dz*dz <= 36:
                    shine = 3 + (.65*dz-.42*dx-.45*dy)*.44
                    if dx < -1 and dy < -2 and dz > 1:
                        shine += 1
                    g.set(x, y, z, amber[min(6, max(0, round(shine)))])


def striped_rail(width):
    g = RgbGrid(width, 16, 40)
    warning = ((170, 101, 42), (227, 161, 67), (246, 191, 61), (255, 221, 100))
    tar = ((34, 31, 31), (44, 41, 41), (64, 60, 57), (87, 81, 77))
    for x in range(14, width-14):
        for y in range(2, 14):
            for z in range(5, 29):
                if y in (2, 13) and z in (5, 28):
                    continue
                # A continuous chevron over the top, diagonal bands down both faces.
                if z == 28 and width == 80:
                    band = (x + abs(y-7.5)*.8) % 8 < 4
                else:
                    band = (x - (z-28)*.5) % 16 < 8
                paint = warning if band else tar
                shade = 0 if z < 7 else 1 if z < 25 else 2 if z < 28 else 3
                g.set(x, y, z, paint[shade])
        for y in (1, 14):
            g.set(x, y, 6, tar[1])
            g.set(x, y, 26, warning[3] if x % 16 < 8 else tar[3])
    for cx in (8, width-8):
        warning_post(g, cx)
    return g


def barrier():
    return striped_rail(128)


def barrier_short():
    return striped_rail(80)


def arena():
    # The ring stays coarse. The four corner carvings use a finer grid.
    g = RgbGrid(160, 164, 4)
    cream = (236, 224, 214)
    g.box(0, 159, 0, 163, 0, 2, SILVER)
    g.box(0, 159, 0, 163, 3, 3, cream)
    for i in range(16, 144, 8):
        for j in range(20, 148, 8):
            g.box(i, i+7, j, j+7, 3, 3, SILVER)
            g.box(i, i+6, j+1, j+7, 3, 3, WHITE)
    return g


def arena_obelisk():
    """Square plinth, turned urn and slender fluted marble finial."""
    g = RgbGrid(48, 48, 168)
    marble = [(174, 173, 177), (192, 191, 194), (207, 206, 208), (221, 220, 221),
              (231, 229, 228), (241, 238, 235), (249, 246, 242), (255, 254, 250)]
    for z, half in enumerate((23, 24, 24, 23, 22, 22, 22, 22, 22, 23, 24, 24, 23)):
        for y in range(24-half, 24+half):
            for x in range(24-half, 24+half):
                if abs(x-23.5)+abs(y-23.5) <= 2*half-2:
                    g.set(x, y, z, marble[(1, 3, 5, 2, 2, 4, 4, 4, 4, 3, 5, 6, 7)[z]])

    urn = [(13, 14), (14, 17), (16, 18), (18, 17), (19, 15), (20, 15),
           (22, 17), (25, 18), (28, 17), (31, 14), (34, 10), (36, 10),
           (37, 13), (39, 13), (40, 11), (42, 11), (47, 17), (48, 18),
           (49, 16), (50, 19), (52, 21), (55, 22), (60, 22),
           (80, 19), (113, 12), (146, 6), (164, 3), (166, 2.5), (167, 1.5)]
    for z in range(13, g.sz):
        radius = profile(z, urn)
        for y in range(48):
            for x in range(48):
                dx, dy = x-23.5, y-23.5
                r = math.hypot(dx, dy)
                if r > radius:
                    continue
                theta = math.atan2(dy, dx)
                # The grooves rise out of a ring of pointed petals, then
                # fade as the shaft narrows to a smooth rounded point.
                rib = .5 + .5*math.cos(12*theta)
                cut = 0
                if 21 <= z <= 34 or 41 <= z <= 47:
                    cut = 1.45*rib
                if z > 55:
                    start = 56 + 15*(1-rib)
                    cut = 1.65*rib*max(0, min(1, (z-start)/6, (132-z)/54))
                if r > radius-cut:
                    continue
                shade = 4.7 - (1.9*dx+1.6*dy)/radius - cut*.58
                if z in (13, 19, 34, 36, 40, 48, 49, 50):
                    shade -= 3
                if 32 <= z <= 47:
                    shade -= 1.4
                if z in (17, 29, 38, 53) or z > 164:
                    shade += 1
                vein = z + .48*dx + 2.3*math.sin(.23*dy+.14*dx) + .21*dy
                if vein % 32 < 1.4:
                    shade -= .88
                g.set(x, y, z, marble[max(0, min(7, round(shade)))])
    return g


def gold_roof():
    # A cropped ellipsoid. The terrace spans 176 by 112 over the last
    # 56 px of the gold curve. Its centre sits directly above the drum.
    panels = [(235, 162, 63), (237, 191, 61), (241, 216, 67), (255, 236, 70),
              (255, 252, 144), (255, 255, 212)]
    seam, edge = (212, 124, 51), (238, 162, 56)
    g = RgbGrid(224, 144, 60, glow=panels+[seam, edge])
    tones = (3, 2, 1, 0, 0, 1, 2, 3, 4, 5, 4, 3, 2, 1, 1, 2, 3, 4, 5, 4)
    for y in range(g.sy):
        for x in range(g.sx):
            dx, dy = x-111.5, (y-71.5)*112/72
            r = math.hypot(dx, dy)
            if r > 112:
                continue
            angle = math.atan2(dx, -dy)
            # Twenty meridians, brightest one panel west of the centre.
            panel = math.floor(angle*10/math.pi) % 20
            tone = tones[panel]
            rib = abs(math.remainder(angle, math.pi/10))*r < 1
            color = (seam if tone < 3 else edge) if rib else panels[tone]
            top = 7 + round(76*math.sqrt(1-(r/112)**2))
            g.box(x, x, y, y, 0, 1, seam)
            g.box(x, x, y, y, 2, 6, panels[min(5, tone+1)])
            g.box(x, x, y, y, 7, min(top, 55), color)
            if r < 88:
                g.box(x, x, y, y, 56, 58, SILVER)
                g.set(x, y, 59, WHITE if r < 86 else SILVER)
    inlay(g, 35, 189, 24, 120, 59, oval=True)
    # A small arched opening above the gilt cornice faces the court.
    for x in range(96, 128):
        for z in range(10, 35):
            radius = math.hypot(x-111.5, max(0, z-18))
            if radius <= 15:
                c = (44, 39, 38) if radius < 12 and z >= 13 else GOLD
                g.box(x, x, 0 if c == GOLD else 3, 6, z, z, c)
                if c != GOLD:
                    g.erase(x, x, 0, 2, z, z)
    stairwell(g)
    return g


def stairwell(g):
    g.box(60, 91, 52, 87, 58, 59, SILVER)
    g.box(61, 90, 53, 87, 59, 59, (214, 215, 217))
    g.box(63, 88, 55, 88, 39, 58, STEEL)
    g.erase(64, 87, 56, 87, 39, 59)
    for i, c in enumerate((IRON, (92, 95, 98), STEEL, SILVER)):
        y = 56 + i*8
        g.box(64, 87, y, y+7, 39, 43+i*4, IRON)
        g.box(64, 87, y, y+7, 44+i*4, 44+i*4, c)
        g.box(64, 87, y, y, 44+i*4, 44+i*4, IRON)


def rotunda():
    # A cutaway into the round room. Red tiles are 16 px square and
    # the rear shell follows the ellipse of the walkable floor.
    red, grout, cobalt = (226, 13, 30), (246, 145, 148), (28, 62, 195)
    g = RgbGrid(144, 84, 105, glow=(CYAN, BLUE))
    for x in range(g.sx):
        for y in range(g.sy):
            r = math.hypot((x-71.5)/58, (y-41.5)/34)
            if r < 1:
                g.box(x, x, y, y, 0, 3, grout if x%8 == 0 or y%8 == 2 else red)
            if 1 <= r < 1.10:
                g.box(x, x, y, y, 0, 4, STEEL)
            if y >= 38 and .99 < r < 1.18:
                for z in range(4, 87):
                    radius = 1.03 + .11*math.sin(math.pi*(z-4)/82)
                    if abs(r-radius) < .034:
                        g.set(x, y, z, STEEL if z in (4, 5, 58, 84, 85) else WHITE)
    for z in range(4, 105):
        if z < 22:
            turn(g, z, 12, BLUE if z%5 else CYAN)
            for x, y in ((59, 41), (83, 41), (71, 29), (71, 53)):
                g.box(x-1, x+1, y-1, y+1, z, z, SILVER)
        elif z in (22, 23, 24):
            turn(g, z, 12, STEEL if z == 23 else SILVER)
        elif 34 <= z <= 47:
            turn(g, z, 21-(z-34)*.94, cobalt if z > 35 else BLUE)
        else:
            turn(g, z, 8, BLUE)
            g.box(70, 72, 34, 34, z, z, CYAN)
    turn(g, 104, 8, IRON)
    g.box(11, 24, 50, 59, 4, 24, STEEL)
    g.box(12, 23, 49, 50, 14, 23, IRON)
    for z in (16, 18, 19, 21):
        g.box(14, 16+z%5, 49, 49, z, z, (121, 218, 73))
    g.box(60, 83, 0, 11, 0, 3, SILVER)
    for y in range(0, 11, 3):
        g.box(60, 83, y, y, 3, 3, STEEL)
    return g


def main():
    for make in (finial, chalice, arrow_pad, ladder, picket, barrier, barrier_short, arena, arena_obelisk, gold_roof, rotunda):
        write_vox(str(ROOT / f'{make.__name__}.vox'), *make().done())


if __name__ == '__main__':
    main()
