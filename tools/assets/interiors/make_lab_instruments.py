"""Cave laboratory instruments. Lengths are game pixels, sampled at half pixels."""
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox


OUT = Path("assets/models/interiors")
WHITE = (255, 255, 255)
STEEL = [(24, 24, 31), (48, 48, 54), (80, 80, 86), (112, 112, 117),
         (153, 153, 155), (187, 187, 190), (222, 222, 222), WHITE]
BLUE = [(6, 6, 57), (6, 6, 108), (4, 4, 169), (10, 10, 255),
        (70, 70, 255), (124, 124, 255), (164, 164, 255), (226, 226, 255)]
GREEN = [(1, 24, 4), (0, 62, 3), (0, 103, 1), (0, 148, 1),
         (0, 193, 5), (10, 245, 23), (95, 255, 104), (212, 255, 221)]


def neighbours(mask):
    """Six face neighbours, with air outside the volume."""
    pad = np.pad(mask, 1)
    for axis in range(3):
        for side in (slice(None, -2), slice(2, None)):
            where = [slice(1, -1)] * 3
            where[axis] = side
            yield pad[tuple(where)]


def surface(mask):
    return mask & ~np.logical_and.reduce(list(neighbours(mask)))


def glass_skin(volume):
    # A one-voxel staircase, including the risers between adjacent terraces.
    inner = np.pad(volume, 1)
    for axis in range(volume.ndim):
        inner = inner & np.roll(inner, 1, axis) & np.roll(inner, -1, axis)
    return volume & ~inner[(slice(1, -1),) * volume.ndim]


def level(light, ramp):
    return np.clip(((light + 1) * (len(ramp) / 2)).astype(int), 0, len(ramp) - 1)


class Model:
    def __init__(self, width, depth, height):
        self.data = np.zeros((2 * height, 2 * depth, 2 * width), np.uint8)
        self.palette = []
        self.x, self.y, self.z = [(np.arange(2 * n) + .5) / 2 - offset
                                 for n, offset in ((width, width / 2), (depth, depth / 2), (height, 0))]
        self.X = self.x[None, None, :]
        self.Y = self.y[None, :, None]
        self.Z = self.z[:, None, None]

    def index(self, color):
        if color not in self.palette:
            self.palette.append(color)
            assert len(self.palette) <= 255
        return self.palette.index(color) + 1

    def shades(self, ramp, indices):
        return np.array([self.index(c) for c in ramp], np.uint8)[indices]

    def region(self, low, high):
        slices = tuple(slice(*np.searchsorted(axis, [a, b]))
                       for axis, a, b in zip((self.x, self.y, self.z), low, high))
        i, j, k = slices
        return self.data[k, j, i], self.X[:, :, i], self.Y[:, j], self.Z[k]

    def box(self, low, high, color):
        self.region(low, high)[0][:] = self.index(color)

    def drum(self, rx, ry, bottom, top, color, cx=0, cy=0):
        part, x, y, _ = self.region((cx-rx, cy-ry, bottom), (cx+rx, cy+ry, top))
        inside = ((x-cx)/rx)**2 + ((y-cy)/ry)**2 <= 1
        part[:, inside[0]] = self.index(color)

    def ball(self, center, radii, ramp):
        center, radii = np.array(center), np.array(radii)
        part, *coords = self.region(center - radii, center + radii)
        x, y, z = [(v-c)/r for v, c, r in zip(coords, center, radii)]
        light = .74*z - .48*y - .45*x
        mask = x*x + y*y + z*z <= 1
        part[mask] = self.shades(ramp, level(light[mask], ramp))

    def pipe(self, points, radius, ramp):
        for a, b in zip(points, points[1:]):
            a, b = np.array(a), np.array(b)
            part, *coords = self.region(np.minimum(a, b)-radius, np.maximum(a, b)+radius)
            v = b - a
            ds = [p-c for p, c in zip(coords, a)]
            t = np.clip(sum(d*k for d, k in zip(ds, v)) / (v @ v), 0, 1)
            x, y, z = [(d-t*k)/radius for d, k in zip(ds, v)]
            mask = x*x + y*y + z*z <= 1
            light = (.74*z - .48*y - .45*x)[mask]
            part[mask] = self.shades(ramp, level(light, ramp))

    def save(self, name):
        # Keep a closed skin even where sloping faces meet along a step.
        opaque = np.array([False] + [len(c) == 3 for c in self.palette])[self.data]
        core = np.logical_and.reduce(list(neighbours(opaque)))
        data = self.data.copy()
        data[core & ~surface(core) & opaque] = 0
        count = write_vox(str(OUT / f"cavelab_{name}.vox"), *data.shape[::-1],
                          data.tobytes(), self.palette)
        print(name, data.shape[::-1], count, len(self.palette))


def schematic(m):
    # Local drawing coordinates run down the tabletop from its north-west corner.
    x, y = m.X[0] + 20, 20 - m.Y[0]
    face = m.data[-1]
    ink = [(7, 7, 255), (60, 60, 255), (96, 96, 255), (134, 134, 255),
           (172, 172, 255), (210, 210, 255), (233, 233, 255), WHITE]
    face[(x >= 3) & (x < 36) & (y >= 7) & (y < 31)] = m.index(ink[0])

    def stroke(points, width, shade):
        for (u, v), (s, t) in zip(points, points[1:]):
            dx, dy = s-u, t-v
            f = np.clip(((x-u)*dx + (y-v)*dy)/(dx*dx + dy*dy), 0, 1)
            d = np.hypot(x-u-dx*f, y-v-dy*f)
            edge = np.clip((width/2 + .6 - d)/1.1, 0, 1)
            mask = edge > .08
            face[mask] = m.shades(ink, np.rint(edge[mask]*shade).astype(int))

    def oval(cx, cy, rx, ry, peak=7):
        u, v = (x-cx)/rx, (y-cy)/ry
        d = u*u + v*v
        shade = np.clip(peak - 4.5*d - 1.4*u - 1.7*v, 1, 7)
        face[d <= 1] = m.shades(ink, np.rint(shade[d <= 1]).astype(int))

    for sign in (-1, 1):
        def limb(path, width, shade):
            stroke([(u, 15.5 + sign*v) for u, v in path], width, shade)

        limb([(14, 1.4), (10, 2.3), (6, 2.4), (5.4, 5.9)], 1.9, 3)
        limb([(13, 1.8), (9.5, 2.1), (8, 3.8)], 1.2, 6)
        limb([(15.5, 1.6), (14.2, 4.1), (12.6, 6.8), (16, 6.8)], 1.7, 4)
        limb([(18, 1), (18.2, 4.4), (19.8, 5.6)], 1.6, 4)
        limb([(14, 6.4), (18.5, 5.7), (20.4, 5.7)], 1.5, 6)
        oval(10.5, 15.5 + sign*2.1, 2.2, 1.4, 6)
        limb([(12.7, 1.4), (14.2, 2.7), (15.7, 3.2)], 1.05, 5)
    for u, rx, ry in [(15, 2, 2.8), (18.2, 1.8, 2.3), (21.6, 1.55, 2.55),
                      (25.1, 3.3, 4.1), (29, 3.6, 4.1), (32, 2.1, 2.6)]:
        oval(u, 15.5, rx, ry, 6 if u < 20 else 7)
    for u in (16.6, 20, 27.1):
        stroke([(u, 13.5), (u+.4, 15.4), (u+.2, 17.6)], .55, 1)
    for v in (13.8, 17.2):
        oval(30, v, 1.15, .95, 1)
        oval(31.3, v-.3, .9, .7)
    stroke([(26, 13.2), (26.4, 19.5)], .95, 6)
    stroke([(31, 14), (33.4, 14.3)], .95, 7)
    stroke([(31, 17), (33.4, 17.1)], .85, 6)
    oval(24.4, 14.5, 1.65, 1.1, 7)
    oval(24.2, 16.8, 1.5, 1.0, 6)
    oval(32, 15.4, 1.33, 1.6, 7)
    stroke([(24, 11.6), (30.4, 11.6)], 1.22, 7)
    stroke([(23, 18.3), (30.4, 18.3)], 1.03, 6)

    def bar(left, row, width, height):
        face[(x >= left) & (x < left+width) & (y >= row) & (y < row+height)] = m.index(WHITE)

    for row, left, width in [(24, 15, 1), (25, 10, 7), (27, 10, 7), (28, 16, 1),
                             (29, 12, 2), (29, 16, 1), (29.5, 14, 3)]:
        bar(left, row, width, 1)
    for column, spans in enumerate([[(23, 2), (26, 2), (29, 1)], [(25, 1), (27, 3)],
                                    [(23, 2), (26, 2), (29, 1)], [(23, 4), (28, 2)],
                                    [(23, 1), (25, 2), (28, 2)]]):
        for row, length in spans:
            bar(21 + 2*column, row, 1, length)


def table(display):
    m = Model(40, 40, 8 if display else 10)
    cyan = [(0, 152, 157), (0, 187, 187), (0, 223, 223), (5, 255, 255)]
    purple = [(70, 0, 130), (120, 9, 248), (163, 63, 255), (208, 146, 255)]
    for x in (-18, 18):
        for y in (-18.5, 18.5):
            m.box((x-1.5, y-1.5, 0), (x+1.5, y+1.5, 6), purple[1])
            m.box((x-1.5, y-1.5, 0), (x-.5, y+1.5, 6), purple[2])
            m.box((x-1, y-1.5, 0), (x-.5, y-1, 6), purple[3])
            m.box((x-1.5, y-1.5, 5.5), (x+1.5, y+1.5, 6), purple[0])
    m.box((-20, -20, 6), (20, 20, 7.5), cyan[1])
    m.box((-19.5, -19.5, 7.5), (19.5, 19.5, 8), cyan[2])
    for side in (-1, 1):
        col = cyan[3 if (side > 0) == display else 0]
        q = side*18.5
        m.box((q-.5, -19, 7.5), (q+.5, 19, 8), col)
        m.box((-19, q-.5, 7.5), (19, q+.5, 8), col)
    m.box((-19, -19, 6), (19, 19, 6.5), cyan[0])
    if display:
        schematic(m)
    else:
        navy = [(0, 40, 95), (0, 71, 151), (0, 102, 190), (41, 154, 255)]
        gold = [(168, 96, 2), (255, 182, 0), (255, 240, 16), (255, 255, 121)]
        m.ball((-7, .5, 9), (2, 1.7, 1.05), navy)
        m.pipe([(-7, 0, 9), (-5.5, -2, 9), (-7.5, -4, 8.6), (-7.5, -6.5, 8.6),
                (-5.5, -9.5, 8.6), (-6.5, -11, 8.6), (-8, -11, 8.6)], .61, navy)
        m.pipe([(-5.5, -2, 9), (-2.8, -1.7, 8.7), (-1, 0, 8.6)], .67, navy)
        m.pipe([(-1.3, -.3, 8.6), (-.6, .3, 8.6)], .69, gold)
        m.pipe([(-8, -11, 8.6), (-9, -11, 8.6)], .71, gold)
        m.pipe([(6.5, 8, 8.5), (8, 8.6, 8.5), (12.6, 8.6, 8.5)], .53, navy)
        for u in (7.5, 11):
            m.pipe([(u, 6.35, 8.6), (u+1, 9.45, 8.6)], .56, navy)
    return m


def jar_base(m, broken):
    for k, z in enumerate(m.z):
        if z >= 24:
            break
        if z < 1:
            rx, ry = 16, 12
        elif z < 5:
            rx, ry = 19, 16
        elif z < 6:
            rx, ry = 19.5, 16.8
        elif z < 16:
            rx, ry = 20, 17
        elif z < 17:
            rx, ry = 19.5, 16.5
        else:
            rx, ry = 15, 11.5
        x, y = m.X[0]/rx, m.Y[0]/ry
        r = np.hypot(x, y)
        a = np.arctan2(x, -y)
        shade = np.select([x < -.83, x < .55, x < .85], [5, 4, 3], 2)
        shade = shade + (r < .95)
        if z < 1 or 5 < z < 6:
            shade[:] = 1
        elif z < 5:
            shade = np.where(z > 4.5, 5, shade-1)
        elif 16 < z < 17:
            shade = np.where((r > .94) & (x < .5), 7, 6)
        elif z > 17:
            gap = np.abs(np.sin(8*a)) < .49
            shade = np.where(gap & (r > .8) & (z < 23), 0, shade)
        else:
            slot = (np.abs(np.cos(3*a)) < .33) & (r > .82) & (7 < z < 14)
            shade = np.where(slot, 0 if (z < 10 or z > 11) else 4, shade)
        mask = r <= 1
        if z < 1:
            mask &= (m.Y[0] > -5) | (abs(m.X[0]) < 8)
        m.data[k, mask] = m.shades(STEEL, shade[mask])
    for x, y in [(-19.5, -8), (19.5, -8), (0, -19)]:
        m.pipe([(x*.65, y*.65, 3), (x, y, 3)], 2.25, STEEL[:5])
        m.ball((x, y, 3.5), (3.25, 3.25, 3), STEEL[:6])
        m.ball((x-.9, y-1.7, 5.4), (1.1, 1, 1), STEEL[4:])
    m.drum(15.5, 12, 24, 25, GREEN[2])
    m.drum(13, 10, 25, 25.5, GREEN[1])
    m.drum(10, 8, 25, 27, (2, 4, 5))
    light = [(211, 166, 0), (255, 242, 0), (255, 255, 128), WHITE] if broken else [GREEN[5], GREEN[6], GREEN[7], WHITE]
    for i, color in enumerate(light):
        m.drum(9-i*1.12, 4.7-i*.69, 27, 27.5, color)


def embryo(m):
    # The tail coils back towards the cheek, with a bright belly facing the lamp.
    dark = GREEN[0:5]
    pale = GREEN[4:] + [WHITE]
    m.pipe([(-2, 1, 40), (1, 1, 42), (3, 1, 40), (4, 0, 37),
            (3, -1, 35), (.5, -1, 35)], 2.4, dark)
    for center, radii in [((1, 1, 42), (3.7, 2.9, 3)), ((3.4, .5, 39), (3, 2.6, 3.6)),
                          ((3, -.5, 36), (2.6, 2, 2.5))]:
        m.ball(center, radii, GREEN[:6])
    m.pipe([(4, -1.5, 39), (4, -2, 36.5), (2, -2, 35),
            (0, -2, 35), (-1, -2, 36)], 1.21, pale)
    m.pipe([(2, 1, 42), (5, 1, 44), (6.5, 0, 47), (5, 0, 49)], 1.35, dark)
    m.ball((-3, 0, 41), (4.4, 3.7, 4.8), GREEN[:6])
    m.ball((-3, -2.6, 41.7), (3.5, 2.2, 3), pale)
    for side in (-1, 1):
        m.pipe([(-3+side*2, 0, 44), (-3+side*2.7, .5, 46.5),
                (-3+side*3.4, 1, 47)], .83, GREEN[:5])
        x = -3 + side*1.55
        m.ball((x, -4.1, 42), (1.21, 1.05, 1.45), GREEN[:2])
        m.ball((x-.25, -4.85, 42.6), (.55, .55, .62), [WHITE])
    m.pipe([(-3.8, -4.5, 40.1), (-2.5, -4.5, 40.1)], .41, dark)
    m.pipe([(2, -1.5, 41), (1, -3, 39), (-.5, -3.2, 39.4)], .92, pale)
    m.pipe([(1, 0, 35), (2, -.5, 32.5), (4, -1, 32)], .78, pale)
    for x, y, z, r in [(-6, 2, 48, 1.2), (-4, 2, 51, .75), (-5, 3, 54, 1),
                       (9, 1, 34, .9), (8, 2, 38, .68), (-9, -1, 33, .85),
                       (2, 3, 51, 1.25), (4, 3, 54, .7), (-8, 4, 43, .73)]:
        m.ball((x, y, z), (r, r, r), GREEN[1:6])
        m.ball((x-.3*r, y-.5*r, z+.6*r), (.54*r, .54*r, .54*r), GREEN[6:])


def dome(m):
    x, y, z = m.X/15.5, m.Y/12, m.Z
    cap = np.maximum(0, (z-48)/13)
    # Only the outer liquid/glass interface is drawn, leaving the view into the tank clear.
    shell = glass_skin(x*x + y*y + cap*cap <= 1) & (z >= 25)
    glass = [(0, 214, 0, 40), (0, 193, 0, 54), (0, 156, 2, 63),
             (0, 100, 0, 94), (64, 227, 66, 65), WHITE]
    shade = np.select([z < 26, x > .78, y > 0, x < -.7, z > 51], [3, 3, 2, 4, 1], 0)
    stripe = ((x < -.755) & (x > -.9) & (y < 0) & ((z > 37) | ((z > 28) & (z < 34)))
              & (z < 49))
    glint = ((z > 49) & (y < 0) & (abs(x+.81-.046*(z-49)) < .07)) | (
        (z > 60) & (abs(x) < .13) & (y < 0))
    stripe |= (x < -.78) & (x > -.85) & (y < 0) & (z > 25) & (z < 27)
    shade = np.where(stripe | glint, 5, shade)
    m.data[shell] = m.shades(glass, shade[shell])


def torn_height(angle, heights):
    return np.interp(angle, np.linspace(-np.pi, np.pi, len(heights)), heights)


def shards(m):
    x, y, z = m.X/15.5, m.Y/12, m.Z
    shell = glass_skin((x*x + y*y <= 1)[0])
    height = torn_height(np.arctan2(x, -y), [26, 25, 28, 25, 25, 31, 25, 26, 33, 30, 25, 34, 26, 28,
                                            25, 25, 31, 25, 25, 26, 34, 30, 25, 34, 25, 28, 25, 32,
                                            25, 26, 25, 26, 30, 25, 26])
    mask = shell & (z > 25) & (z < height)
    glass = [(0, 183, 15, 95), (0, 127, 9, 126), (68, 255, 98, 130), GREEN[6], WHITE]
    shade = np.select([(x < -.75) & (y < 0) & (z > 26), z > height-.65, x < -.4,
                       y > 0], [4, 3, 2, 1], 0)
    m.data[mask] = m.shades(glass, shade[mask])
    for side in (-1, 1):
        m.ball((side*8, -9.5, 25), (2.4, 1.65, .95), GREEN[1:6])
        m.ball((side*11, -13.5, 16.9), (1.8, 1.95, .7), GREEN[1:6])
        m.pipe([(side*7, -9, 25), (side*8, -10.5, 23), (side*9, -10, 17.5),
                (side*11, -14.5, 16.5), (side*12, -14, 14), (side*12, -14, 9),
                (side*11, -13, 6), (side*12, -13, 4), (side*12.5, -12, 2)], .97, GREEN[:6])


def jar(broken):
    m = Model(45, 45, 34 if broken else 61)
    jar_base(m, broken)
    if broken:
        shards(m)
    else:
        embryo(m)
        dome(m)
    return m


def pedestal(m, broken):
    for k, z in enumerate(m.z):
        if z >= 26:
            break
        if z < 1:
            rx, ry = 28, 15
        elif z < 5:
            rx, ry = 32, 23
        elif z < 16:
            rx, ry = 26, 18
        elif z < 24:
            rx, ry = 27.5-(z-16)*.85, 20-(z-16)*.75
        else:
            rx, ry = 20.5, 14
        x, y = m.X[0]/rx, m.Y[0]/ry
        r = np.hypot(x, y)
        angle = np.arctan2(x, -y)
        shade = np.select([x < -.8, x < .55, x < .86], [5, 4, 3], 2).repeat(len(m.y), axis=0)
        ramp = STEEL
        if z < 1:
            shade[:] = 2
        elif z < 5:
            if z > 4:
                shade = np.where(r > .98, 4, 6)
        elif z < 16:
            shade = np.where((z > 14) & (r > .8) & (abs(x) < .11), 0, shade)
        elif z < 24:
            ramp = BLUE
            # The panels meet along narrow blue seams, brightest one west of centre.
            a = angle * 14/(2*np.pi)
            panel = np.rint(a).astype(int)
            shade = np.array([5, 4, 3, 2, 2, 3, 4, 5, 5, 6, 6, 6, 7, 6])[panel]
            shade -= (abs(a-panel) > .462)
            if broken:
                crack = (abs(x+.53+.06*np.sin(1.5*z)) < .023) | (
                    (abs(x-.24+.08*np.cos(.75*z)) < .024) & (z < 21))
                shade -= crack & (y < 0)
        else:
            shade = np.where(r > .92, 6, 2 if broken else 4)
        mask = r <= 1
        if z < 1:
            mask &= (m.Y[0] > -8) | (abs(m.X[0]) < 16)
            mask &= (m.Y[0] < 8) | (abs(m.X[0]) < 24)
        m.data[k, mask] = m.shades(ramp, shade[mask])
    for side in (-1, 1):
        for end in (-1, 1):
            for cx, cy, dx, dy in [(14, 16.5, 4.5, 4), (27, 5, 3.5, 4.5)]:
                x, y = side*cx, end*cy
                if end > 0 and cx == 27:
                    continue
                part, u, v, h = m.region((x-dx, y-dy, 4), (x+dx, y+dy, 11))
                a, b = (u-x)/dx, (v-y)/dy
                edge = np.maximum(np.maximum(abs(a), abs(b)), (abs(a)+abs(b))*.65)
                mask = edge + np.maximum(0, h-9.5)*.24 <= 1
                shade = np.select([(edge > .9) & (a < -.4), h > 10, h > 9.5,
                                   a > .6, a < -.55], [7, 6, 5, 2, 6], 4)
                part[mask] = m.shades(STEEL, shade[mask])
                m.drum(1.25, 1.25, 11, 11.5, STEEL[4], x, y)
                m.box((x-1, y-.25, 11), (x+1, y+.25, 11.5), STEEL[2])
    for y in (-18, 18):
        m.box((-4, y-1, 5), (4, y+1, 13), STEEL[1])
        m.box((-3, y-1, 6), (3, y+1, 12), STEEL[4])
        m.box((-1.5, y-1, 7), (1.5, y+1, 8), STEEL[1])


def stump(m):
    x, y, z = m.X/19, m.Y/13, m.Z
    r = np.hypot(x, y)
    angle = np.arctan2(x, -y)
    height = torn_height(angle, [34, 29, 35, 32, 37, 30, 30, 34, 32, 29, 36, 30,
                                 31, 34, 29, 33, 35, 28, 36, 31, 30, 33, 36, 30, 34])
    mask = (r < 1) & (r >= .885) & (z > 26) & (z < height)
    shade = np.select([z > height-.65, r < .95, x > .54, abs(np.sin(angle*5)) < .08],
                      [5, 1, 3, 5], 4)
    m.data[mask] = m.shades(STEEL, shade[mask])
    m.drum(16.5, 11.5, 25, 26, STEEL[0])
    m.drum(11, 8, 26, 26.5, (31, 31, 33))


BUTTONS = ("RGRGRGGRG", "GRGRGRRGR", "RGRGRRRGG", "GRGRGRGRR",
           "GRGGRGRGR", "RGRGRGRGR", "GRGRGRGRG")
PULSE = (0, .26, .64, 1, .77, .39, .09)


def neck(m, frame):
    for k, z in enumerate(m.z):
        if not 26 <= z < 46:
            continue
        x, y = m.X[0]/19, m.Y[0]/13
        mask = x*x + y*y <= 1
        shade = np.select([x < -.75, x < .68], [5, 4], 3)
        vent = (abs(x) > .41) & (abs(x) < .59) & (32 < z < 39) & (z % 2 < 1)
        if z > 42:
            shade[:] = 2 if z < 45 else 1
        shade = np.where(vent & mask, 0, shade)
        m.data[k, mask] = m.shades(STEEL, shade[mask])
    m.box((-6, -14, 27), (6, -11, 38), STEEL[1])
    m.box((-5, -14, 27), (6, -11, 37), STEEL[6])
    m.box((-5, -14, 28), (5, -11, 37), STEEL[3])
    for i, button in enumerate(BUTTONS[frame]):
        row, col = divmod(i, 3)
        x, z = (col-1)*3, 35-row*3
        color = (255, 6, 6) if button == "R" else (0, 255, 0)
        m.box((x-1, -14, z-1), (x+1, -13.5, z+1), color)


def arms(m):
    for side in (-1, 1):
        points = [(15*side, -8, 33), (17*side, -8, 33), (23*side, -10, 29),
                  (34*side, -7, 38), (46*side, -10, 27)]
        m.pipe(points, .83, BLUE[:6])
        for point, radius in zip(points[1:], (2, 1.65, 1.4, 1.6)):
            m.ball(point, (radius, radius, radius), BLUE[:5])
            x, y, z = point
            m.ball((x, y-.7*radius, z+.4*radius), (.7, .55, .7), BLUE[3:7])
        for dx, dy, dz in [(5, 0, -1), (3, -2, -4)]:
            m.pipe([points[-1], ((46+dx-1)*side, -10+dy, 27+dz+1),
                    ((46+dx)*side, -10+dy, 27+dz)], .73, BLUE[:7])


def collar(m):
    for k, z in enumerate(m.z):
        if not 45 <= z < 63:
            continue
        if z < 47:
            rx, ry = 22, 14
        elif z < 54:
            rx, ry = 25.5, 16.5
        else:
            rx, ry = 25.5-(z-54)*.5, 16.5-(z-54)*.42
        x, y = m.X[0]/rx, m.Y[0]/ry
        r = np.hypot(x, y)
        seam = abs(np.cos(np.arctan2(x, -y)*5)) < .1
        shade = np.select([x < -.85, x < .56, x < .87], [5, 4, 3], 2).repeat(len(m.y), axis=0)
        ramp = STEEL
        if z < 47:
            ramp = BLUE
            shade -= 2
        elif z < 54:
            shade += 2
            shade -= 2*seam
            if z < 48:
                shade -= 1
        elif z > 61:
            shade = np.where(r > .95, 4, 6)
        m.data[k, r <= 1] = m.shades(ramp, shade[r <= 1])
    for side in (-1, 1):
        for a, b, low, high, shade in [(23, 31, 50, 54, 2), (25, 30, 51, 54, 4),
                                        (29, 32, 49.5, 55, 1), (29, 31, 53, 55, 4)]:
            u, v = sorted((side*a, side*b))
            m.box((u, -2.5, low), (v, 2.5, high), STEEL[shade])
        u, v = sorted((side*28, side*31))
        m.box((u, -3, 50.5), (v, -2.5, 52.5), STEEL[0])
    m.drum(21, 13, 63, 64, STEEL[2])
    m.drum(19, 11.5, 64, 64.5, BLUE[3])


def dish(m):
    # A flared open bowl. Strip the lid from the boundary of the filled shape.
    z = m.Z
    f = np.sqrt(np.clip((z-63)/11, 0, 1))
    x, y = m.X/(20+17*f), m.Y/(12+10*f)
    shell = glass_skin(x*x + y*y <= 1) & (z >= 63) & (z < 74)
    glass = [(163, 163, 164, 40), (181, 181, 182, 59), (221, 221, 233, 81),
             (113, 113, 123, 92), (230, 230, 238, 120), WHITE]
    shade = np.select([z > 73.5, z < 64, x < -.8, y > 0], [3, 4, 2, 1], 0)
    angle = np.arctan2(x, -y)
    glint = ((abs(angle+1.53) < .49) & (z > 67) & (z < 71.5)) | (
        (z > 71) & (z < 73) & (y > 0) & ((abs(x+.47) < .09) |
        (abs(x+.23) < .048) | (abs(x+.03) < .03)))
    m.data[shell] = m.shades(glass, np.where(glint, 5, shade)[shell])


def instruments(m):
    m.pipe([(-10.5, 1, 65), (-10.5, 1, 78), (-9.5, 1, 79.5), (-5, 1, 79.5),
            (-4, 1, 78), (-4, 1, 65)], .79, STEEL[1:])
    for x, h in [(8.5, 74), (12, 77)]:
        m.pipe([(x, 1, 65), (x, 1, h)], .56, STEEL[1:6])
        m.ball((x, 1, h), (1, 1, 1.2), [(135, 0, 0), (210, 0, 0), (255, 0, 0), (255, 52, 33)])
    m.drum(5, 4.5, 64.5, 68, STEEL[2], 0, 2)
    m.drum(5.2, 4.5, 68, 69, STEEL[6], 0, 2)
    m.drum(3, 2.6, 69, 69.5, STEEL[0], 0, 2)
    m.ball((0, 2, 69.5), (2.6, 2.35, 1), STEEL[:3])
    m.ball((-.9, 2, 70.25), (.75, .7, .4), STEEL[3:6])
    for x, y, radius in [(6.5, 3, 3.4), (7, -2, 4), (11.5, -1, 3.6), (11, -6, 2)]:
        m.ball((x, y, 64+radius), (radius, radius, radius), STEEL[:4])
        m.ball((x-.6, y-radius*.65, 64+radius*1.57), (radius*.4, radius*.32, radius*.36), STEEL[2:6])
    # Round vent angled up towards the operator.
    m.drum(4.5, 3.5, 64, 68, STEEL[2], -10, -3)
    part, x, y, z = m.region((-16, -10, 64), (-4, 2, 75))
    up, depth = (z-68+y+3)/math.sqrt(2), (z-68-y-3)/math.sqrt(2)
    r = np.hypot(x+10, up)
    mask = (r < 5.3) & (abs(depth) <= 2.8)
    shade = np.select([depth < 2, r > 4.1, abs(up-np.round(up/2)*2) < .63],
                      [2, 5, 0], 3)
    part[mask] = m.shades(STEEL, shade[mask])


def lamp(m, frame):
    pulse = PULSE[frame]
    m.drum(5.5, 4, 64, 65.5, STEEL[1], 0, -7)
    part, x, y, z = m.region((-5, -11.5, 64.5), (5, -2.5, 74))
    u, v, w = x/5, (y+7)/4.5, (z-69)/5
    mask = u*u + v*v + w*w <= 1
    light = .81*w - .48*v - .28*u
    shade = np.clip(np.floor(2.4+2.1*light+3.1*pulse), 1, 7).astype(int)
    shine = abs(v+w-.26)
    star = ((abs(u+.16) < .13) & (shine < .75)) | ((abs(u+.16) < .6) & (shine < .17))
    if pulse == 1:
        shade[star & (w > v)] = 8
    part[mask] = m.shades(GREEN[:7]+[(137, 255, 137), WHITE], shade[mask])


def incubator(frame):
    broken = frame is None
    m = Model(64, 46, 37) if broken else Model(103, 46, 80)
    pedestal(m, broken)
    if broken:
        stump(m)
    else:
        neck(m, frame)
        arms(m)
        collar(m)
        dish(m)
        instruments(m)
        lamp(m, frame)
    return m


def main():
    table(True).save("display")
    table(False).save("table")
    jar(False).save("jar")
    jar(True).save("jar_broken")
    incubator(None).save("incubator_broken")
    for frame in range(7):
        incubator(frame).save(f"incubator_f{frame}")


if __name__ == "__main__":
    main()
