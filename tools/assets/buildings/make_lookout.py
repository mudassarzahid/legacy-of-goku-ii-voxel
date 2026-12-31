#!/usr/bin/env python3
"""Build the Lookout courtyard kit. Run from the repository root."""
import math
import sys
from pathlib import Path

import numpy as np

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS / "lib"), str(TOOLS / "nature"), str(TOOLS / "props")]
from make_palm_tree_city import PALM_CITY_PALETTE, build_palm_tree_city
from make_korin_tower import inlay
from make_field_fixtures import finial
from voxlib import RgbGrid, h2, h3, hollow_interior, write_vox, write_vox_list

# Marble, gold leaf, the rose arcade and the blue inlay on the landings.
RECESS, SILVER, STONE, IVORY, WHITE = (
    (125, 127, 148), (165, 169, 185), (196, 198, 208), (221, 222, 225), (247, 244, 236)
)
BRONZE, OCHRE, GOLD, LEMON, GLEAM = (
    (132, 66, 30), (206, 117, 38), (248, 175, 51), (255, 215, 72), (255, 240, 150)
)
WINE, ROSE, PINK, BLUSH = (146, 16, 79), (216, 32, 113), (249, 64, 148), (255, 128, 181)


def save(name, grid):
    path = f"assets/models/buildings/lookout_{name}.vox"
    count = write_vox(path, *grid.done())
    print(f"{path}  {count} voxels")


def bed(g, width, depth):
    x, y = (g.sx - width) // 2, (g.sy - depth) // 2
    for z, color in enumerate([SILVER, STONE, RECESS, STONE, STONE, STONE, STONE, IVORY, WHITE, IVORY]):
        i = int(2 <= z <= 6 or z == 9)
        g.box(x+i, x+width-1-i, y+i, y+depth-1-i, z, z, color)
    soil = [(104, 52, 23), (155, 83, 39), (185, 105, 50), (213, 135, 62)]
    g.erase(x+2, x+width-3, y+2, y+depth-3, 9, 9)
    g.box(x+3, x+width-4, y+3, y+depth-4, 8, 8, lambda a, b, _: soil[int(4*h2(a, b))])


def palms():
    # Four stamps five tiles apart. Rotate the common city palm around its
    # foot so the adjoining fronds interleave instead of repeating in lockstep.
    size, _, height, tree = build_palm_tree_city()
    g = RgbGrid(size, size + 120, height + 9)
    bed(g, 24, 152)
    for i in range(4):
        for x, y, z, c in tree:
            for _ in range(i):
                x, y = size-1-y, x
            g.set(x, y + 40*i, z+9, PALM_CITY_PALETTE[c-1])
    return g


def cypresses():
    g = RgbGrid(160, 32, 70)
    bed(g, 160, 24)
    leaves = [(8, 63, 24), (12, 88, 26), (18, 117, 30), (32, 150, 30),
              (51, 176, 31), (88, 199, 31), (143, 219, 44)]
    for i in range(4):
        cx = 20 + i*40
        g.box(cx-2, cx+1, 14, 17, 9, 21, (98, 56, 29))
        for z in range(13, 70):
            t = (z-13) / 57
            # A broad round skirt tapers to a single leader. Overlapping
            # sprays spiral up the surface, with shadow under each tier.
            radius = 14 * (1-t**1.65)**0.78 * min(1, (0.25+t*4)**0.55)
            for x in range(cx-17, cx+17):
                for y in range(32):
                    dx, dy = x-cx+0.5, y-15.5
                    a = math.atan2(dy, dx)
                    spray = math.sin(9*a + 3*i + z/3) + math.sin(5*a - z/5)
                    tier = math.cos(z*0.86 + spray)
                    noise = h3(x, y, z)
                    r = radius * (1 + spray*0.056 + tier*0.07)
                    if math.hypot(dx, dy) <= max(0.8, r + 1.6*noise - 0.8):
                        tone = int(1.0 + 2.8*t + spray*0.65 + tier + 2*noise)
                        g.set(x, y, z, leaves[max(0, min(6, tone))])
    return g


def column():
    g = RgbGrid(28, 28, 168, glow=(WHITE, IVORY, STONE, SILVER, RECESS))
    # Three matching bells, set 72 and 56 px apart.
    for z in range(g.sz):
        dz = z - max(h for h in (0, 72, 128) if h <= z)
        bell = (10, 12, 13, 14, 14, 14, 13, 13, 12, 11, 10, 9, 8)
        r = bell[dz] if dz < len(bell) else 8
        if z >= 164:
            r = (8, 7, 6, 4)[z-164]
        for y in range(28):
            for x in range(28):
                dx, dy = x-13.5, y-13.5
                if math.hypot(dx, dy) <= r:
                    t = (dx+.32*dy)/r
                    c = WHITE if -.76 < t < -.4 else IVORY if t < .3 else STONE if t < .8 else SILVER
                    g.set(x, y, z, RECESS if dz == 0 else SILVER if dz in (1, 12) else c)
    return g


def parapet():
    # Forty-three tiles per side, at two pixels per voxel.
    g = RgbGrid(172, 8, 11)
    g.box(0, 171, 1, 6, 0, 10, STONE)
    for z, c in [(0, SILVER), (1, IVORY), (9, SILVER), (10, WHITE)]:
        g.box(0, 171, 0, 7, z, z, c)
    for x in range(172):
        for z in range(2, 9):
            r = math.hypot((x-2) % 8 - 3.5, z-5)
            if r < 3.5:
                g.set(x, 0, z, IVORY if r > 2.5 else RECESS if r > 1.6 else STONE)
    return g


def landing():
    g = RgbGrid(240, 200, 24)
    for z, c in enumerate([SILVER, STONE, IVORY, RECESS, STONE, WHITE]):
        g.box(0, 239, 0, 199, z*4, z*4+3, c)
    inlay(g, 10, 230, 12, 192, 23, scale=2)
    return g


def pillar():
    """A flat capital takes the load of the canopy in place of a rounded cap."""
    return finial(capped=False)


def palace():
    """Octagonal drum with two deep lancets per bevel and a south door."""
    g = RgbGrid(240, 156, 90)
    for y in range(g.sy):
        for x in range(g.sx):
            dx, dy = abs(x-119.5), abs(y-77.5)
            # Trim the corners down to a 112 px wide front elevation.
            edge = min(115-dx, 74-dy, (130-dy-dx)*.707)
            if edge < -4:
                continue
            jamb = min(abs(dx-69), abs(dx-90)) if dy > 27 else abs(dy-14)
            if dy >= 70 and dx < 55:
                jamb = abs(dx-27) if y > 78 else 100
            for z in range(90):
                c = STONE
                if z < 9 or z >= 78:
                    band = z if z < 9 else 89-z
                    if edge < -max(0, 4-band//2):
                        continue
                    c = (SILVER, STONE, IVORY, IVORY, WHITE, SILVER, STONE,
                         IVORY, RECESS, IVORY, WHITE, SILVER)[band]
                elif edge < 0:
                    continue
                elif y < 15 and dx <= 32 and z < 68:
                    c = (49, 43, 53) if dx <= 29 else WHITE
                    if dx < 29 and edge < 5:
                        continue
                elif dx < 57 and dy >= 70 and y < 78:
                    c = WHITE if dx > 54 else IVORY
                else:
                    reveal = math.hypot(jamb, max(0, z-56)*.56)
                    if reveal < 6 and z >= 11:
                        if edge < 3:
                            continue
                        c = (44, 40, 46) if reveal < 5 else (97, 91, 89)
                    elif reveal < 7.5 and z >= 10:
                        c = LEMON if z > 55 else GOLD
                g.set(x, y, z, c)
    return g


def wing():
    """The back pillars are integral. Four sprite columns carry the front."""
    g = RgbGrid(240, 160, 166)
    for y in range(160):
        arch = math.sqrt(1-((y-79.5)/80)**2)
        top = 94+round(70*arch)
        color = BLUSH if 24 < y < 66 else PINK if arch > .55 else ROSE
        for x in range(240):
            rib = x % 32
            g.box(x, x, y, y, top-9, top-6, WINE)
            g.box(x, x, y, y, top-5, top+int(rib < 2), WINE if rib < 2 else color)
    for y in (0, 144):
        g.box(0, 239, y, y+15, 92, 111, GOLD)
        g.box(0, 239, y, y+15, 96, 102, LEMON)
    for x in (24, 88, 152, 216):
        for z in range(92):
            r = 9+max(0, 7-min(z, 91-z)//2)
            c = WHITE if r == 9 else SILVER if r == 12 else IVORY
            g.box(x-r, x+r-1, 150-r//2, 149+r//2, z, z, c)
    return g


def save_court(name, east, south):
    """One solid block of the southeast quadrant, with a curved coral underside."""
    colors = [(192, 52, 94), (229, 70, 107), (253, 97, 126), (255, 135, 146),
              GOLD, LEMON, (211, 234, 249), (94, 165, 237), WHITE, (157, 208, 251)]
    y, x = np.mgrid[:248, :248]
    u, v = east+x, south+247-y
    r = np.hypot(u+.5, v+.5)
    bottom = np.rint(44*(r/496)**16)
    grid = np.zeros((52, 248, 248), dtype=np.uint8)
    for z in range(50):
        grid[z, (r < 496) & (bottom <= z)] = 1 + sum(z >= step for step in (8, 24, 42, 48))
    grid[50, r < 496] = 5
    grout = np.minimum((u+8) % 16, (v+8) % 16)
    grid[51] = np.select([r >= 496, r >= 492, grout == 0, grout == 1, grout == 2],
                         [0, 6, 8, 9, 10], default=7)
    path = f"assets/models/buildings/lookout_court_{name}.vox"
    write_vox(path, 248, 248, 52, hollow_interior(248, 248, 52, grid.tobytes()), colors)


def arcade():
    """An open barrel vault with an embossed gold tympanum at its south end."""
    g = RgbGrid(112, 168, 84)
    # Walkable blue aisle. Keep the thin sill level with the plaza.
    g.box(8, 103, 0, 167, 0, 0, IVORY)
    inlay(g, 15, 97, 12, 168, 0)
    for x in (8, 96):
        g.box(x, x+7, 0, 167, 1, 2, STONE)
        g.box(x, x+7, 0, 167, 3, 3, WHITE)
    # Broad piers beside the door fill the blocked rear of the approach.
    for x in (0, 88):
        for z in range(51):
            c = {0: RECESS, 1: STONE, 2: WHITE, 6: GOLD, 45: SILVER, 49: WHITE}.get(z, STONE)
            g.box(x, x+23, 112, 167, z, z, c)
            if 8 <= z <= 42:
                g.box(x+3, x+20, 111, 111, z, z, IVORY)
    for y in range(20, 168):
        seam = (y-20) % 16
        for x in range(13, 99):
            dx = x-55.5
            arch = math.sqrt(max(0, 1 - (dx/43)**2))
            roof = 49 + round(33*arch)
            if y < 25:
                for z in range(47, roof+2):
                    edge = min(roof+1-z, z-47)
                    color = LEMON if edge <= 1 else GOLD if edge <= 4 else BRONZE
                    # Twin curling reliefs, with a central round boss.
                    u = abs(dx)
                    curl = math.hypot(u-21, z-60)
                    if edge > 4 and (6 <= curl <= 8 or curl < 3 or abs(12-u) < 2 and z < 61):
                        color = GOLD
                    boss = math.hypot(dx, z-67)
                    if boss < 8:
                        color = LEMON if boss < 5 else OCHRE
                    g.set(x, y, z, color)
                    if color in (LEMON, GOLD):
                        g.set(x, y-1, z, GLEAM if color == LEMON else GOLD)
            else:
                c = BLUSH if -.75 < dx/43 < -.14 else PINK if arch > 0.52 else ROSE
                if seam in (0, 1):
                    c = WINE if seam == 0 else ROSE
                for z in range(roof-4, roof+1+int(seam < 2)):
                    g.set(x, y, z, WINE if z < roof-2 else c)
        for x in (11, 89):
            g.box(x, x+11, y, y, 46, 51, GOLD)
            g.box(x, x+11, y, y, 47, 49, LEMON)
    return g


# The platform he walks on: an ellipse, px of the map, and the depth of the bowl under it, by the coral
# band the picture shows below its southern edge.
HALF_X, HALF_Z, DEPTH = 512, 446, 217
BOWL_VOXEL = 2.5
CORAL = [(255, 98, 123), (248, 91, 117), (238, 84, 111), (224, 76, 104), (207, 68, 97), (188, 60, 90), (168, 52, 83)]


def bowl(name, east):
    """The southern quarter of the bowl on one side; turned round it is the northern one of the other."""
    wide, long, deep = (round(r / BOWL_VOXEL) for r in (HALF_X, HALF_Z, DEPTH))

    def reach(x, y):  # voxels down from the rim, by the distance from the middle
        r = ((x + .5) / (wide - .8))**2 + ((y + .5) / (long - .8))**2
        return deep * math.sqrt(1 - r) if r < 1 else None

    voxels = []
    for x in range(wide):
        for y in range(long):
            down = reach(x, y)
            if down is None:
                continue
            beside = [reach(x + 1, y), reach(x, y + 1)]
            top = min(0 if b is None else b for b in beside)
            for d in range(int(min(top, down - 1)), int(down) + 1):
                tone = min(len(CORAL) - 1, int((d / deep)**1.5 * len(CORAL)))
                ring = d in (round(deep * .3), round(deep * .62))
                voxels.append((x if east else wide - 1 - x, long - 1 - y, deep - d, min(len(CORAL), tone + 1 + ring)))
    path = f"assets/models/buildings/lookout_bowl_{name}.vox"
    print(path, "", write_vox_list(path, wide, long, deep + 1, voxels, CORAL), "voxels")


def north_floor(name, x0, wide=248):
    """The paving behind the palace, which the map does not draw any more: from its first row to the lip."""
    first, thick, lip = 112 - 417, 3, 4  # px from the middle of the ellipse
    slab, line, dark, light = (213, 238, 255), (90, 172, 255), (0, 82, 172), (255, 255, 255)
    yellow, shade = (255, 238, 65), (222, 190, 48)
    long = HALF_Z + first
    g = RgbGrid(wide, long, thick, glow=(slab, line, dark, light, yellow, CORAL[0]))
    for i in range(wide):
        for j in range(long):
            x, z = x0 + i, first - 1 - j
            if (x + .5)**2 / HALF_X**2 + (z + .5)**2 / HALF_Z**2 >= 1:
                continue
            edge = (x + .5)**2 / (HALF_X - lip)**2 + (z + .5)**2 / (HALF_Z - lip)**2 >= 1
            across, down = (768 + x) % 16, (417 + z) % 16
            joint, seam = across == 15, down == 8
            paint = dark if joint and down in (7, 8) else line if joint or seam else light if across == 0 or down == 7 else slab
            g.box(i, i, j, j, 0, 1, shade if edge else CORAL[0])
            g.set(i, j, 2, yellow if edge else paint)
    save(f"floor_{name}", g)


if __name__ == "__main__":
    bowl("east", True)
    bowl("west", False)
    for part, at in (("west", -372), ("middle", -124), ("east", 124)):
        north_floor(part, at)
    for build in (palms, cypresses, column, parapet, landing, pillar, palace, wing, arcade):
        save(build.__name__, build())

    for name, x, y in (("centre", 0, 0), ("east", 248, 0), ("south", 0, 248), ("corner", 248, 248)):
        save_court(name, x, y)
