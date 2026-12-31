#!/usr/bin/env python3
"""Sculpt the ground pickups at four voxels per game pixel."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox  # noqa: E402


class Model:
    def __init__(self, width, height):
        self.data = np.zeros((height, width, width), dtype=np.uint8)
        z, y, x = np.indices(self.data.shape, dtype=float) + .5
        self.xyz = x - width / 2, y - width / 2, z
        self.palette = []
        self.offsets = {}

    def swatch(self, colors):
        if colors not in self.offsets:
            self.offsets[colors] = len(self.palette) + 1
            self.palette.extend(colors)
            assert len(self.palette) <= 255
        return self.offsets[colors]

    def paint(self, mask, colors, tone):
        start = self.swatch(tuple(colors))
        index = np.clip(np.asarray(tone) * len(colors), 0, len(colors) - 1).astype(int)
        self.data[mask] = start + np.broadcast_to(index, mask.shape)[mask]

    def save(self, name):
        # Keep a solid volume so the thin joins on the wings and leaves survive.
        box = tuple(slice(a.min(), a.max() + 1) for a in np.nonzero(self.data))
        data = self.data[box]
        path = f'assets/models/items/{name}.vox'
        count = write_vox(path, *data.shape[::-1], data.tobytes(), self.palette)
        print(path, data.shape[::-1], count, len(self.palette))


def oval(xyz, center, radii, angle=0, power=2):
    x, y, z = (p - c for p, c in zip(xyz, center))
    a, b, c = radii
    co, si = math.cos(angle), math.sin(angle)
    u = (x * co + y * si) / a
    v = (y * co - x * si) / b
    d = abs(u)**power + abs(v)**power + abs(z / c)**power
    return (d**(1 / power) - 1) * min(radii)


def blend(a, b, width):
    overlap = np.maximum(0, width - abs(a - b))
    return np.minimum(a, b) - overlap**2 / (4 * width)


def stroke(xyz, start, end, r0, r1):
    delta = [b - a for a, b in zip(start, end)]
    p = [v - a for a, v in zip(start, xyz)]
    length2 = sum(v*v for v in delta)
    t = np.clip(sum(v*d for v, d in zip(p, delta)) / length2, 0, 1)
    return np.sqrt(sum((v-t*d)**2 for v, d in zip(p, delta))) - r0 - (r1-r0)*t


def lighting(field):
    dz, dy, dx = np.gradient(field)
    length = np.maximum(.001, np.sqrt(dx*dx + dy*dy + dz*dz))
    diffuse = (-.52*dx + .21*dy + .83*dz) / length
    gloss = np.maximum(0, (-.37*dx - .28*dy + .885*dz) / length)
    return diffuse, gloss


SKIN = [(78, 26, 8), (106, 34, 6), (131, 46, 4), (154, 56, 4),
        (177, 68, 3), (196, 79, 2), (217, 91, 2), (236, 104, 3),
        (249, 119, 5), (255, 139, 14), (255, 167, 47), (255, 207, 100),
        (255, 232, 161)]
BONE = [(131, 101, 83), (168, 145, 130), (198, 185, 171), (226, 218, 204),
        (248, 243, 230), (255, 255, 254)]
TOASTED = [(132, 66, 17), (171, 100, 34), (200, 145, 72), (231, 173, 88),
           (255, 204, 125), (255, 230, 169)]


def roast(model, parts, browning=0):
    # The valley between two pieces gets a narrow band of darker caramel.
    x, y, z = model.xyz
    nearest, second = np.partition(parts, 1, axis=0)[:2]
    light, gloss = lighting(nearest)
    folds = np.maximum(0, 1 - (second - nearest) / 3.8)
    ripple = np.sin(.56*x + .37*z) * np.sin(.38*y - .24*z)
    tone = .393 + .28*light + .046*ripple + .30*gloss**19
    tone -= browning + .31*folds + .12*np.maximum(0, 1-z/6)
    # The glaze also catches a strip of light along the outside of each leg.
    dz, dy, dx = np.gradient(nearest)
    grazing = (.58*dx - .29*dy + .76*dz) / np.maximum(.01, np.sqrt(dx*dx+dy*dy+dz*dz))
    tone += .19*np.maximum(0, grazing)**24
    model.paint(nearest <= 0, SKIN, tone)


def bone(model, start, end, radius, colors):
    dx, dy, _ = np.subtract(end, start)
    lateral = np.array([dy, -dx, 0]) / math.hypot(dx, dy)
    neck = stroke(model.xyz, start, end, radius*.70, radius*.59)
    knobs = [oval(model.xyz, end + lateral*radius*s, (radius, radius, radius*1.03))
             for s in (-.68, .68)]
    tip = np.minimum(*knobs)
    bone_field = blend(neck, tip, 1.3)
    light, gloss = lighting(bone_field)
    split = np.maximum(0, 1 - abs(knobs[0]-knobs[1])/1.5)
    tone = .59 + .39*light + .18*gloss**8 - .22*split*(tip < 1)
    model.paint(bone_field <= 0, colors, tone)


def leg(xyz, thigh, joint, size):
    # A full haunch tapering into a tighter cuff of skin at the joint.
    meat = oval(xyz, thigh, (size*1.17, size, size*.97), .81)
    shank = stroke(xyz, thigh, joint, size*.92, size*.4)
    return blend(meat, shank, size*.38), oval(xyz, joint, (size*.5, size*.47, size*.46))


def wing(xyz, side):
    # Fold the tip back over the first joint.
    def point(u, v, h):
        return (.65*u + .76*v*side - 4, .76*u - .65*v*side - 4, h)

    root = point(-5, 14, 8)
    elbow = point(-14, 12, 10)
    wrist = point(-10, 15, 16)
    tip = point(-2, 17, 12)
    arm = stroke(xyz, root, elbow, 5, 4)
    forearm = stroke(xyz, elbow, wrist, 4.1, 3.3)
    return blend(arm, forearm, 1), stroke(xyz, wrist, tip, 3.3, 1.6)


def chicken():
    model = Model(64, 34)
    x, y, z = model.xyz
    breast = oval(model.xyz, (-4, -4, 12.2), (22, 16.7, 15.9), .86, 2.25)
    breast += .65*np.exp(-((.76*x-.65*y)/2.5)**2) * np.clip((z-17)/10, 0, 1)
    parts = [breast, *wing(model.xyz, 1), *wing(model.xyz, -1)]
    legs = [((12, -8, 10), (17, 3, 16), (22, 9, 20)),
            ((-9, 12, 9), (0, 19, 16), (2, 21, 20))]
    for thigh, joint, _ in legs:
        parts.extend(leg(model.xyz, thigh, joint, 10.1))
    roast(model, parts)
    for _, joint, tip in legs:
        bone(model, joint, tip, 3.25, BONE)
    model.save('roast_chicken')


def drumstick():
    model = Model(62, 28)
    joint = (7, 7, 7)
    roast(model, leg(model.xyz, (-12, -11, 11), joint, 12.6), browning=.065)
    bone(model, joint, (19, 19, 5), 4.1, TOASTED)
    model.save('drumstick')


def plate(model):
    x, y, z = model.xyz
    r = np.hypot(x, y)
    base = np.interp(r, [0, 14, 14.5, 17, 18, 22, 26, 28],
                     [1, 1, 0, 0, 1, 1.5, 3.5, 4.7])
    lip = np.interp(r, [0, 18, 22, 25, 27, 28], [4, 4, 5, 6.5, 7, 6])
    porcelain = [(104, 105, 117), (138, 140, 151), (165, 168, 178), (192, 194, 198),
                 (213, 214, 216), (232, 232, 229), (249, 249, 245), (255, 255, 255)]
    tone = np.where(z < lip - 1, .29, .72) - .16*x/28
    tone += np.where(r > 26, .19, np.where(r > 23, .03, -.22))
    model.paint((r <= 28) & (z <= lip) & (z >= base), porcelain, tone)


def rice(model):
    z = model.xyz[2]
    cream = [(161, 98, 42), (187, 129, 65), (210, 149, 73), (230, 170, 91),
             (244, 191, 118), (249, 210, 144), (255, 226, 168), (255, 243, 202)]
    mound = oval(model.xyz, (-10, 2, 4), (12, 16, 10), -.29, 2.45)
    light, _ = lighting(mound)
    model.paint((mound <= 0) & (z > 4), cream, .43+.27*light)
    grains(model, model.swatch(tuple(cream)))


def grains(model, start):
    # Lay individual short grains into the surface, following its slope.
    rng = np.random.default_rng(413)
    for j in range(192):
        a = j * 2.4
        r = math.sqrt((j+.5)/192)
        u, v = 11.6*r*math.cos(a), 15.6*r*math.sin(a)
        px, py = -10+.958*u+.286*v, 2-.286*u+.958*v
        pz = 4 + 10*(1-abs(u/12)**2.45-abs(v/16)**2.45)**(1/2.45)
        box = tuple(slice(int(t)-3, int(t)+4) for t in (pz, py+28, px+28))
        grain = oval(tuple(c[box] for c in model.xyz), (px, py, pz),
                     (2.15, 1.23, 1.48), rng.uniform(0, math.pi))
        tone = .56 + .3*(pz-5)/10 + rng.uniform(-.2, .19)
        index = (7*tone + .96*(model.xyz[2][box]-pz)).astype(int)
        model.data[box][grain <= 0] = start + index[grain <= 0].clip(0, 7)


def curry(model):
    x, y, z = model.xyz
    sauce = [(110, 39, 6), (135, 49, 5), (153, 58, 5), (171, 68, 4),
             (187, 78, 5), (206, 93, 7), (227, 112, 12), (244, 144, 31)]
    r = np.hypot(x, y)
    edge = r + .62*np.sin(.53*x) + .45*np.cos(.74*y)
    pool = (edge < 22.8) & (x > -4+.46*y+1.3*np.cos(.48*y))
    level = 6.7 + .32*np.sin(.46*x+.41*y) - .7*np.maximum(0, edge-21)
    model.paint(pool & (z > 4) & (z < level), sauce, .43+.13*(level-6)+.06*np.cos(.5*y))
    chunks(model)


def chunks(model):
    z = model.xyz[2]
    beef = [(93, 30, 7), (128, 42, 4), (151, 51, 4), (175, 65, 6),
            (197, 78, 7), (221, 100, 12), (254, 153, 48)]
    carrot = [(155, 46, 0), (200, 62, 1), (228, 81, 3), (254, 110, 7), (255, 154, 36)]
    potato = [(167, 72, 4), (204, 102, 9), (233, 136, 24), (253, 165, 50), (255, 195, 86)]
    pieces = [(beef, 10, 10, 5, 4, .5), (beef, 14, -4, 5, 4.1, -.62),
              (beef, 1, -13, 4.8, 3.7, .35), (beef, 5, -4, 3.4, 3.3, .7),
              (potato, 3, 14, 3.3, 3, -.37), (potato, 10, -12, 3, 3, .28),
              (carrot, 17, 4, 3.7, 2.3, 1.32), (carrot, -6, -13, 3.5, 2.4, .8),
              (carrot, 8, 3, 3, 2, .5)]
    for colors, px, py, w, d, angle in pieces:
        piece = oval(model.xyz, (px, py, 6.7), (w, d, d*.98), angle, 3.25)
        light, gloss = lighting(piece)
        model.paint((piece <= 0) & (z > 5), colors, .39+.32*light+.39*gloss**9)


def garnish(model):
    x, y, z = model.xyz
    greens = [(0, 75, 12), (3, 106, 16), (0, 133, 16), (0, 160, 24),
              (9, 190, 33), (40, 216, 45), (107, 227, 60)]
    stem = stroke(model.xyz, (0, 0, 6), (1, -2, 12), 1.1, .85)
    model.paint(stem < 0, greens, .38+.025*z)
    for angle, length, rise in [(-.69, 7, 1), (.47, 8, 3), (1.66, 6, 5), (3.08, 7, 4)]:
        u = (x-1)*math.cos(angle) + (y+2)*math.sin(angle)
        v = (y+2)*math.cos(angle) - (x-1)*math.sin(angle)
        width = 2.55*np.sin(np.pi*np.clip(u/length, 0, 1))**.63
        h = 11.95 + rise*u/length - .42*abs(v)
        leaf = (abs(v) < width) & (abs(z-h) < 1)
        model.paint(leaf, greens, .5 + .13*np.sign(v)+.29*(abs(v)<.55)+.13*(z-h))


def curry_plate():
    model = Model(56, 20)
    plate(model)
    curry(model)
    rice(model)
    garnish(model)
    model.save('curry_plate')


def orb():
    model = Model(40, 40)
    x, y, z = model.xyz
    r = np.sqrt(x*x+y*y+(z-20)**2)
    core = [(255, 255, 255), (255, 255, 248), (255, 255, 240), (255, 255, 226)]
    shell = [(255, 255, 214, 110), (255, 255, 145, 90), (255, 253, 84, 72), (255, 233, 32, 50)]
    model.paint(r < 18, core, (r-17.5)/1.1)
    model.paint((r >= 18) & (r <= 20), shell, (r-18)/2)
    # The crown is paler, leaving the strongest gold around the equator.
    crown = (-.18*x-.67*y+.72*(z-20))/20
    model.paint((r >= 18) & (r <= 20) & (crown > .6), shell,
                (r-18)/2 - 1.8*(crown-.6))
    # A curved reflection near the upper left of the glass.
    gleam = oval((x, (y+z-20)*.707, (z-20-y)*.707), (-7, 10, 15), (4.5, 1.35, 5), .55)
    model.paint((gleam < 0) & (r > 19) & (r <= 20), core, 0)
    model.save('energy_orb')


if __name__ == '__main__':
    chicken()
    curry_plate()
    drumstick()
    orb()
