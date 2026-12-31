#!/usr/bin/env python3
"""Build both time machines. Measurements are game pixels about the cockpit lip."""
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/assets/lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

OUT = ROOT / "assets/models/props/lab_debris"
BLACK = (7, 7, 13)
IRON = ((17, 16, 23), (36, 35, 40), (54, 53, 57), (76, 75, 79), (101, 100, 103))
STEEL = ((70, 71, 76), (101, 103, 107), (146, 148, 153), (184, 187, 190), (222, 222, 220))
BLUE = ((9, 29, 100), (0, 68, 153), (6, 105, 202), (37, 151, 255), (106, 192, 255))
RED = ((79, 0, 7), (134, 0, 0), (198, 0, 0), (247, 0, 0), (255, 35, 28), (255, 108, 99))
COPPER = ((102, 43, 0), (154, 68, 0), (213, 100, 2), (255, 142, 17), (255, 180, 51))
GOLD = ((188, 118, 4), (239, 177, 24), (255, 221, 42), (255, 252, 22), (255, 255, 108), (255, 255, 218))
MOSS = ((17, 53, 1), (12, 81, 0), (0, 115, 1), (0, 151, 4), (0, 192, 0), (6, 229, 6), (64, 255, 29))
WHITE = (255, 255, 255)
GREEN = (20, 255, 54)
SCARLET = (255, 29, 47)


def span(lo, hi):
    """Voxel centres in a closed interval."""
    return ((i + 0.5) / 2 for i in range(math.ceil(2 * lo - .5), math.floor(2 * hi - .5) + 1))


class Machine:
    def __init__(self, aged):
        self.aged = aged
        self.height = 52 if aged else 54
        # In both guides the collar centre is on row 40 and side hips above row 94.
        self.offset = 94 - (82 if aged else 84)
        self.depth = 35 if aged else 37
        self.grid = np.zeros((2 * (self.height + 28), self.depth * 4, 146), dtype=np.uint8)
        self.palette = {}

    def put(self, x, y, z, color):
        index = self.palette.setdefault(color, len(self.palette) + 1)
        i, j, k = int(2*(z+self.height)), int(2*(y-self.offset+self.depth)), int(2*(x+36.5))
        assert i >= 0 and j >= 0 and k >= 0
        self.grid[i, j, k] = index

    def pad(self, center, size, radius, paint):
        """Rounded box, with local coordinates for piping and highlights."""
        cx, cy, cz = center
        a, b, c = size
        for z in span(cz - c, cz + c):
            dz = max(0, abs(z - cz) - c + radius)
            for y in span(cy - b, cy + b):
                dy = max(0, abs(y - cy) - b + radius)
                for x in span(cx - a, cx + a):
                    dx = max(0, abs(x - cx) - a + radius)
                    if dx*dx + dy*dy + dz*dz <= radius*radius:
                        color = paint(x-cx, y-cy, z-cz) if callable(paint) else paint
                        self.put(x, y, z, color)

    def save(self):
        # Keep a face-connected skin even at diagonal steps and behind the glass.
        data = self.grid
        opaque = np.array([False] + [len(c) == 3 for c in self.palette])[data]
        inner = opaque.copy()
        for axis in range(3):
            inner &= np.roll(inner, 1, axis) & np.roll(inner, -1, axis)
            inner.swapaxes(axis, 0)[[0, -1]] = False
        data[inner] = 0
        if self.aged:
            trim_shards(data)
        name = "overgrown" if self.aged else "fresh"
        path = OUT / f"time_machine_{name}.vox"
        size = data.shape[::-1]
        count = write_vox(str(path), *size, data.tobytes(), list(self.palette))
        print(path.relative_to(ROOT), size, count, "voxels,", len(self.palette), "colors")


def trim_shards(data):
    """Discard pieces freed by the ragged cut in the glass."""
    unseen = set(zip(*(axis.tolist() for axis in np.nonzero(data))))
    rear_foot = max(unseen, key=lambda p: p[1])
    queue = [rear_foot]
    unseen.remove(rear_foot)
    for z, y, x in queue:
        for point in ((z+1, y, x), (z-1, y, x), (z, y+1, x), (z, y-1, x), (z, y, x+1), (z, y, x-1)):
            if point in unseen:
                queue.append(point)
                unseen.remove(point)
    for point in unseen:
        data[point] = 0


def collar(m):
    for z in span(-12, 0):
        for y in span(-16, 16):
            for x in span(-24, 24):
                r = math.hypot(x, y * 1.5)
                if r > 24:
                    continue
                angle = math.atan2(y * 1.5, x)
                light = -x / 26 - y / 30
                level = 4 if light > .48 else 3 if light > .05 else 2 if light > -.5 else 1
                if z > -2:
                    if r < 18.65:
                        continue
                    if r < 21.4:
                        color = BLUE[min(level+1, 4) if z > -.65 else level - 1]
                    else:
                        color = STEEL[min(level, 3) if z > -.65 else level - 1]
                elif z > -10.5:
                    if r < 18.5 and z > -6:
                        continue
                    rib = math.cos(32 * angle)
                    if r > 22.8 and rib < .13:
                        continue
                    color = IRON[level] if rib >= .13 and r > 21.5 else BLACK
                else:
                    if r > 22.8 + (z + 10.5) * 1.7:
                        continue
                    color = COPPER[level - 1] if z < -11 else IRON[1]
                m.put(x, y, z, color)


def chair(m):
    m.pad((0, 5, 1), (7.5, 1.75, 6), 1.2, IRON[1])
    for side in (-1, 1):
        m.pad((side*4, 6.5, 1), (.7, .5, 5.5), .45, IRON[3])
    m.pad((0, 0, -4), (8, 6, 2.5), 1.5, IRON[1])
    m.pad((0, -1.5, -1), (7, 5.5, 2), 1.5,
          lambda x, y, z: RED[1 if z < -.6 else 5 if z > .9 and y < -4 else 3 if z > .6 else 2])
    m.pad((0, 3, 3), (8, 2, 5), 1.5,
          lambda x, y, z: RED[4 if z > 4.25 else 1 if y > 1 or z < -3 else 3 if x < -5 else 2])
    for s in (-1, 1):
        m.pad((s * 6.5, 1.75, 4), (1.5, 1.75, 4.5), 1.3,
              lambda x, y, z: RED[5 if z > 4 else 4 if x < -.5 else 2 if z > -3 else 1])
        m.pad((s * 9.25, -.75, -.5), (1, 3, 3), .8, IRON[2])
        m.pad((s * 9.5, -2, 1.5), (1.5, 3, 1.5), 1.25,
              lambda x, y, z: RED[5 if z > .8 and x < 0 else 4 if z > .5 else 3])
        m.pad((s * 3, 3.5, 9), (.65, .65, 2.25), .3, STEEL[3])
    m.pad((0, -.5, .75), (7, .5, .55), .45, RED[0])
    for z in (1.5, 4, 6.5):
        m.pad((0, .75, z), (3.25, .75, 1.25), .6,
              lambda x, y, z: RED[3 if z > .65 else 0 if z < -.65 else 2])
    m.pad((0, 4, 11.75), (6, 2.25, 2.75), 1.25,
          lambda x, y, z: RED[5 if z > 2 and x < 1 else 4 if z > 1.75 else 1 if x > 5 or y > 1 else 2])


def instruments(m):
    for s in (-1, 1):
        for x, y, a, b, z in ((12, 4.5, 1.8, 2.6, 1.5), (15.25, 0, 2.25, 4, 1), (11.5, -6.5, 2.75, 1.5, .5)):
            m.pad((s*x, y, z/2 - 3), (a, b, 3 + z/2), .6, IRON[2])
            m.pad((s*x, y, z), (a-.35, b-.35, .45), .35, STEEL[2])
            for i, lamp in enumerate((GREEN, STEEL[4], SCARLET)):
                u, v = (0, (i-1)*(b-.9)) if b > a else ((i-1)*1.5, 0)
                m.pad((s*(x+u), y+v, z+.6), (.7, .7, .4), .15, lamp)
    m.pad((0, -9.5, -3), (7, 1.75, 3.5), .7, IRON[3])
    m.pad((0, -9.5, .5), (6.5, 1.35, .5), .4, STEEL[1])
    for i in range(12):
        m.pad((i-5.5, -9.5, 1.15), (.45, .6, .25), 0, GREEN if i % 3 != 1 else SCARLET)


def hull(m):
    for z in span(-46, -11):
        radius = 17.1 + (z+12)*.083 + min(0, z+41)*1.6
        for y in span(-14, 14):
            for x in span(-18, 18):
                r = math.hypot(x, y*1.25)
                angle = math.atan2(y*1.25, x)
                u = math.sin(4*angle)
                strut = abs(u) < .56
                if r > radius + (.8 if strut else 0):
                    continue
                if strut or -40 < z < -37 or z > -14:
                    color = COPPER[3 if u < -.15 else 2 if u < .2 else 1]
                    if strut and -.45 < u < -.25 and z > -37:
                        color = GOLD[2]
                elif -.95 < u < -.62 and -37 < z < -17:
                    color = IRON[4 if z % 2 < 1 else 2]
                elif abs(u) < .71:
                    color = BLACK
                else:
                    color = IRON[2 if u > .91 else 1 if u > 0 else 0]
                if z < -44:
                    color = IRON[2] if r > 6 else BLACK
                m.put(x, y, z, color)


def booster(m, sx, sy):
    cx, cy = 19*sx, 14*sy
    m.pad((14*sx, 10*sy, -23), (4, 4, 8), 1, IRON[2])
    for height in (-17, -29):
        m.pad((13.5*sx, 9.5*sy, height), (5, 4.5, 1.5), .75, COPPER[2])
    m.pad((17*sx, 11*sy, -12), (1.5, 1.5, 4), .8, COPPER[2])
    m.pad((17*sx, 11*sy, -9), (3.25, 3, 2.75), 2.5,
          lambda x, y, z: GOLD[5 if x < -1 else 3] if z > -.75 else COPPER[3])
    for z in span(-38.5, -11):
        if z < -34:
            radius = 3.8 if z < -37 else 3.35
        elif z < -33:
            radius = 6.5 + .8*(z+33)
        elif z > -18:
            radius = 6.5 * math.sqrt(1 - ((z+18)/7)**2)
        else:
            radius = 6.5
        for x in span(-radius, radius):
            for y in span(-radius, radius):
                r = math.hypot(x, y)
                if r > radius:
                    continue
                light = (-.58*x + .82*y*sy) / radius
                level = 4 if light > .9 else 3 if light > .08 else 2 if light > -.6 else 1
                if z < -34:
                    if z < -36.5 and r < 2.45:
                        continue
                    color = BLUE[level-1] if z > -38 else BLUE[2]
                elif z < -33 or -18.5 < z < -17.5:
                    color = COPPER[level]
                else:
                    color = GOLD[level] if level > 1 else COPPER[3]
                    if z > -18:
                        color = GOLD[5 if light > .93 else 3] if light > .23 else COPPER[level+1]
                    # The numeral wraps slightly towards the outboard side.
                    u = (-sy*x + sx*y*.23)
                    if sy*y + sx*x*.23 > 4 and -30.5 < z < -20.5:
                        if abs(u) < 1.22 or (z < -28.75 and abs(u) < 2.35) or (-2.4 < u < 0 and abs(z+20.75-u) < 1.0):
                            color = (74, 64, 255)
                m.put(cx+x, cy+y, z, color)


def glass(m):
    # Take the outermost layer of the ellipsoid, including the crown.
    z, y, x = np.ogrid[.25:28:.5, -14.75:15:.5, -19.75:20:.5]
    inside = (x/19.2)**2 + (y/13.6)**2 + (z/28)**2 <= 1
    # Include the diagonal steps so neighbouring panes share edges.
    core = inside.copy()
    for sign in (-1, 1):
        for axis in (1, 2):
            core &= np.roll(inside, (-1, sign), (0, axis))
        for other in (-1, 1):
            core &= np.roll(inside, (sign, other), (1, 2))
    core[-1] = False
    for i, j, k in zip(*np.nonzero(inside & ~core)):
        x, y, z = (int(k)-39.5)/2, (int(j)-29.5)/2, (int(i)+.5)/2
        tangent = y/13.6**2 - z/28**2
        color = (158, 211, 255, 42)
        if abs(tangent) < .009:
            color = (54, 117, 251, 76)
        if abs(tangent) < .006:
            color = (43, 62, 255, 128) if x < 0 else (3, 10, 124, 130)
        if z < 1:
            color = (51, 142, 255, 110)
        if -13 < x < -11 and y < 0 and abs(z - 20 - (x+12)) < .34:
            color = WHITE
        if m.aged and tangent < 0:
            # Oblique break across the upper left, with two running cracks.
            u, v = x + 5.5, z+y - 19.5 - .36*(x+5.5)
            a = math.atan2(v, u)
            d = math.hypot(u/12.3, v/11) + .043*math.sin(7*a) + .035*math.cos(13*a)
            if d < .91:
                continue
            if d < 1.16:
                color = (127, 163, 255) if d < 1 else BLUE[3]
                if math.sin(15*a) > .84:
                    color = WHITE
            elif (z+y < 9 and abs(x+3+.35*abs((z+y)%7-3.5)) < .52) or (
                    2 < z+y < 20 and abs(x-10+.25*(z+y-10)+.55*math.sin(z+y)) < .53):
                color = WHITE if x < -3 or x > 10 else BLUE[4]
        m.put(x, y, z, color)


def sweep(m, path, paint):
    """Sweep a circular section of varying radius through each bend."""
    for a, b in zip(path, path[1:]):
        dx, dy, dz = (v-u for u, v in zip(a[:3], b[:3]))
        length_sq = dx*dx + dy*dy + dz*dz
        r = max(a[3], b[3])
        for z in span(max(-m.height, min(a[2], b[2])-r), max(a[2], b[2])+r):
            for y in span(min(a[1], b[1])-r, max(a[1], b[1])+r):
                for x in span(min(a[0], b[0])-r, max(a[0], b[0])+r):
                    u, v, w = x-a[0], y-a[1], z-a[2]
                    t = clamp((u*dx + v*dy + w*dz) / length_sq, 0, 1)
                    radius = a[3] + t*(b[3]-a[3])
                    nx, ny, nz = (u-dx*t)/radius, (v-dy*t)/radius, (w-dz*t)/radius
                    if nx*nx + ny*ny + nz*nz <= 1:
                        m.put(x, y, z, paint(x, y, z, nx, ny, nz))


def leg(m, dx, dy):
    if dx:
        path = [(22*dx, 0, -13, 2.8), (31*dx, 0, -27, 1.85),
                (35.5*dx, -1 if m.aged else -5, -m.height+.35, .68)]
    elif dy < 0:
        path = [(0, -15, -8, 2.7), (0, -19 if m.aged else -23, -30, 1.14),
                (0, -17 if m.aged else -26, -m.height+.35, .72)]
    else:
        path = [(0, 15, -8, 2.7), (0, 31, -27, 1.8),
                (0, 35 if m.aged else 40, -m.height+.35, .75)]

    def paint(x, y, z, nx, ny, nz):
        light = -.55*nx - .65*ny + .5*nz
        if z > path[0][2]-3:
            return COPPER[4 if light > .45 else 3 if light > -.25 else 1]
        return GOLD[5 if light > .73 else 3 if light > -.54 else 2]

    sweep(m, path, paint)
    if dy < 0:
        m.pad(path[1][:3], (1.45, 1.5, 1.65), 1.25,
              lambda x, y, z: GOLD[3] if z > -.25 else COPPER[3])
    x, y = dx*23, dy*15.25
    m.pad((x, y, -9), (3, 3, 5), 1.75, COPPER[2])
    m.pad((dx*25, dy*17, -7.5 if dx else -8.5), (3, 3, 2.75), 2.3,
          lambda x, y, z: GOLD[5 if x < -1 else 3] if z > -1 else COPPER[3])
    return path


def moss(x, y, z, nx, ny, nz):
    light = .56*nz - .19*nx - .13*ny
    variation = h3(math.floor(x), math.floor(y), math.floor(z), 71)
    level = int(2.7 + 4.6*light + 3.1*(variation-.5))
    return MOSS[clamp(level, 0, 6)]


def leg_moss(m, legs):
    for i, leg_path in enumerate(legs):
        a, b, c = leg_path
        t = (.34, .18, .07, .36)[i]
        end = [u+(v-u)*t for u, v in zip(b, c)]
        sweep(m, [(*a[:3], 3.35), (*b[:3], b[3]+.48), (*end[:3], 1.6)], moss)
        x, y, z = b[:3]
        if i != 2:
            sweep(m, [(x, y-1, z, 1.7), (x+.8, y-2, z-6, 1.2), (x, y-2, z-10, .55)], moss)
        else:
            sweep(m, [(x, y-1, z+3, 1.6), (x-1, y-1, z, 1.45), (x-2, y-1, z-4, .55)], moss)


def collar_moss(m):
    # Mats spill across the front lip, then split into hanging strands.
    sweep(m, [(-11, -13, -.5, 1.6), (-5, -15.5, -1, 2.4), (1, -16, -.25, 2),
              (7, -15, -1, 2.1), (12, -14, -4, 1.2)], moss)
    sweep(m, [(-19, -10, -5, 2.2), (-15, -15, -12, 2.25), (-9, -17, -14, 1.4),
              (-4, -18, -15, 2), (1, -19, -13, 1.7), (6, -17, -11, 1.5)], moss)
    sweep(m, [(-3, -18, -14, 1.5), (-2, -19, -20, 1.2), (-3, -19, -23, .6)], moss)
    sweep(m, [(4, -12, -30, 2.5), (1, -13, -38, 3.2), (-5, -11, -40, 2.8),
              (-9, -10, -36, 1.7)], moss)
    sweep(m, [(11, -13, -7, 2), (15, -12, -9, 2.6), (16, -12, -14, 2.3),
              (17, -14, -17, 1.1)], moss)
    for i in range(39):
        a = i * math.tau / 39
        if i in (1, 2, 6, 9, 10, 14, 17, 22, 24, 31, 35, 36, 37, 38):
            continue
        x, y = 24*math.cos(a), 16*math.sin(a)
        length = 5 + 15*h3(i, 3, 4)
        width = 1.2 + 1.45*h3(i, 5, 6)
        sweep(m, [(.92*x, .92*y, -1, width), (x, y, -3, width),
                  (x+.6, y, -length*.65, width*.76), (x-.7, y, -length, .65)], moss)


def booster_moss(m, sx, sy):
    x, y = sx*19, sy*14
    twist = 1 if sx == sy else -1
    sweep(m, [(x-sx*3, y-sy*3, -9, 3), (x+sx*2, y, -13, 3.2),
              (x+sx*4, y+sy*4, -18, 2.6), (x, y+sy*6, -23+twist, 2.7),
              (x-sx*4, y+sy*5, -28, 2.1), (x-sx*4, y+sy*5, -35, .55)], moss)
    sweep(m, [(x-sx*4, y, -14, 2), (x-sx*5, y+sy*4, -20, 2.5),
              (x-sx*3, y+sy*6, -23, 2), (x+sx, y+sy*6, -26+twist, 1.4),
              (x+sx*2, y+sy*6, -31-twist*4, .55)], moss)
    if twist < 0:
        sweep(m, [(x+sx*2, y, -13, 2.9), (x+sx*2, y+sy*4, -14, 2.4),
                  (x+sx, y+sy*6, -18, 2.2), (x-sx, y+sy*7, -21, 1.5)], moss)
    for i in range(9):
        a = i*math.tau/9
        u, v = 6.4*math.cos(a), 6.4*math.sin(a)
        z = -16 - 8*h3(i, sx, sy)
        length = 4 + 10*h3(i, sy, sx, 3)
        if v*sy > 3 and twist < 0:
            continue
        sweep(m, [(x+u*.88, y+v*.88, z, 2.2), (x+u, y+v, z-3, 1.8),
                  (x+u+.8, y+v-.4, z-length, .65)], moss)
    sweep(m, [(sx*8, sy*14, -10, 2.2), (sx*10, sy*10, -22, 2),
              (sx*6, sy*11, -34, 1.4), (sx*2, sy*9, -38, 1)], moss)


def build(aged):
    m = Machine(aged)
    hull(m)
    collar(m)
    mounts = ((-1, -1), (-1, 1), (1, -1), (1, 1))
    for sx, sy in mounts:
        booster(m, sx, sy)
    legs = [leg(m, dx, dy) for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))]
    instruments(m)
    chair(m)
    glass(m)
    if aged:
        leg_moss(m, legs)
        collar_moss(m)
        for sx, sy in mounts:
            booster_moss(m, sx, sy)
    m.save()


if __name__ == "__main__":
    build(False)
    build(True)
