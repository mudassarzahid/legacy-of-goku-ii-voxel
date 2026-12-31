"""Inclined sleeping pods, sliding covers and their supply manifold."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "lib"))
from voxlib import write_vox


def erode(mask):
    """Faces exposed to air are the difference between two successive solids."""
    core = mask.copy()
    for axis in range(3):
        core &= np.roll(core, 1, axis) & np.roll(core, -1, axis)
        core.swapaxes(0, axis)[[0, -1]] = False
    return core


class Model:
    """Distances in game pixels, with (0, 0, 0) at the bottom centre."""

    def __init__(self, width, depth, height):
        self.data = np.zeros((2*height, 2*depth, 2*width), dtype=np.uint8)
        z, y, x = np.ogrid[:2*height, :2*depth, :2*width]
        self.xyz = (x*.5 + .25 - width/2, y*.5 + .25 - depth/2, z*.5 + .25)
        self.palette = []

    def paint(self, mask, color):
        if color is None:
            self.data[np.broadcast_to(mask, self.data.shape)] = 0
            return
        if color not in self.palette:
            self.palette.append(color)
        self.data[np.broadcast_to(mask, self.data.shape)] = self.palette.index(color) + 1

    def save(self, name):
        folder = "interiors" if name.startswith("cavelab") else "props/lab_debris"
        path = Path("assets/models") / folder / (name + ".vox")
        opaque = np.array([False] + [len(c) == 3 for c in self.palette])[self.data]
        # Keep the corner neighbours too, so sloped walls stay connected.
        self.data[erode(opaque)] = 0
        count = write_vox(str(path), *self.data.shape[::-1], self.data.tobytes(), self.palette)
        print(path, self.data.shape[::-1], len(self.palette), count)


INK = (7, 7, 17)
DEEP = (4, 53, 49)
TEAL = (7, 110, 108)
JADE = (24, 173, 159)
AQUA = (0, 234, 232)
ICE = (42, 255, 255)
WHITE = (255, 255, 255)
STEEL = (106, 105, 113)
SILVER = (190, 188, 193)
VIOLET = (100, 8, 201)
LILAC = (211, 142, 255)


def cradle(m, x, y, z, s, n):
    a = abs(x)
    body = (a < 15.8) & (abs(y) < 16) & (a + abs(y) < 31) & (n <= 0)
    body &= (s < 56) | (a < 10)
    body &= (y > -5) | (z >= 11)
    m.paint(body, TEAL)
    m.paint(body & (z < 1.5), DEEP)
    # Recessed service panels on the side cheeks and rear spine.
    side = body & (a > 15) & (n < -2) & (z > 3) & (abs(y) < 10)
    m.paint(side, DEEP)
    m.paint(side & (n < -3) & (z > 4) & (abs(y) < 9), JADE)
    m.paint(side & (y > 2) & (y < 7) & (z < 12) & (z > 5) & (z % 2 < 1), DEEP)
    back = body & (y > 15) & (a < 8) & (z > 3) & (z < 22)
    m.paint(back, DEEP)
    m.paint(back & (a < 7) & (z > 4) & (z < 21), JADE)
    m.paint(back & (a < 5) & (z > 8) & (z < 17) & (z % 2 < 1), DEEP)
    m.paint(body & (n > -1), (12, 57, 25))
    rail = (a >= 11) & (a < 15.7) & (s >= 12) & (s < 56) & (n > -1) & (n < 2)
    m.paint(rail, TEAL)
    m.paint(rail & (a < 15.1) & (n > .5), AQUA)
    m.paint(rail & ((abs(s-17) < 1.2) | (abs(s-54) < 1)), ICE)
    m.paint(rail & (abs(s-54) < .55), (155, 255, 255))
    vent = rail & (x < -11.5) & (abs(s-34.5) < 5) & (s % 2 < 1)
    m.paint(vent, DEEP)
    key = (x > 11.6) & (x < 15.3) & (abs(s-45.5) < 4.5) & (n > 1) & (n < 2.5)
    m.paint(key, DEEP)
    m.paint(key & (abs(s-44) < 2), VIOLET)
    m.paint(key & (abs(s-45) < .7), LILAC)
    m.paint(key & (abs(s-49) < .7), WHITE)


def foot(m, x, y, z):
    a = abs(x)
    apron = (a < 15.8) & (y >= -16) & (y < -5) & (z < 11) & (a-y < 31)
    m.paint(apron, TEAL)
    m.paint(apron & (z < 2), (25, 99, 69))
    m.paint(apron & (z > 3) & (a < 15) & (y < -15), AQUA)
    m.paint(apron & (z >= 10) & (y > -15), (26, 70, 27))
    m.paint(apron & (z >= 10) & (y > -15) & (a > 11) & (a < 15), AQUA)
    m.paint(apron & (z > 10.5) & (abs(y+12) < .75) & (a > 11) & (a < 15), (143, 255, 255))
    grill = apron & (a < 13) & (z >= 3) & (z < 10) & (y < -14)
    m.paint(grill, INK)
    m.paint(grill & (z % 2 < 1), STEEL)
    m.paint(apron & (a < 11) & (a > 4) & (z < 1) & (y < -15), INK)
    tap = (x*x + (z-2.0)**2 < 2.6) & (y < -15) & (y > -21)
    m.paint(tap, TEAL)
    m.paint(tap & (x < .7), AQUA)
    m.paint(tap & (abs(x+.5) < .5), ICE)
    m.paint(tap & (y < -20.5), DEEP)


def tube(m, x, s, n, r):
    # The long glow is a tapered diffuser beneath the transparent canopy.
    a = abs(x)
    volume = (r < 8) & (n >= 0)
    window = (s >= 25) & (s < 57)
    m.paint(volume & window, None)
    liner = volume & window & (n < 1)
    m.paint(liner, (144, 1, 13))
    beam = volume & window & ((x/(7.8-.005*(s-25)**2))**2 + ((n-1)/5.5)**2 < 1)
    m.paint(beam, (255, 67, 69))
    m.paint(beam & (a < 6-.005*(s-25)**2), (255, 152, 150))
    m.paint(beam & (a < 2.4), (255, 222, 214))
    m.paint(beam & (a < 5) & (s < 35), (255, 195, 188))
    skin = volume & ~erode(volume) & window & (n > 1)
    m.paint(skin, (255, 17, 26, 43))
    m.paint(skin & (a < 3) & (s < 44), (255, 94, 90, 43))
    m.paint(skin & (a > 4), (252, 5, 10, 66))
    m.paint(skin & ((a > 6.5) | (s > 55)), (184, 0, 8, 120))
    m.paint(skin & (abs(x+2) < .3) & (abs(s-52) < 2), WHITE)
    ends = volume & ~window
    m.paint(ends, (39, 36, 44))
    m.paint(ends & (n > 4), STEEL)
    m.paint(ends & (n > 7.6), SILVER)
    m.paint(ends & (s < 23) & (abs(a-2.5) < .6), INK)
    m.paint(ends & (abs(s-25) < 1), (65, 36, 44))
    m.paint(ends & (abs(s-57) < 1) & (a < 3), (227, 216, 212))


def jewel(m, x, s, n):
    d = x*x + ((s-51)/1.35)**2
    holder = (d < 17) & (n >= 9) & (n < 10.5)
    m.paint(holder, TEAL)
    m.paint(holder & (d < 12), (24, 112, 7))
    sphere = (d + (n-10)**2 < 10) & (n > 10)
    glass = sphere & ~erode(sphere)
    m.paint(sphere & (d < 6) & (n < 12), (81, 234, 11))
    m.paint(sphere & (d < 3) & (n < 12), (186, 255, 49))
    m.paint(glass, (0, 218, 1, 80))
    m.paint(glass & (x < 0), (111, 254, 31, 78))
    m.paint(glass & (s < 50), (22, 198, 13, 98))
    m.paint(glass & (d > 6), (0, 144, 0, 124))
    m.paint(glass & (abs(x+1) < 1) & (abs(s-52) < 1.2), WHITE)


def label(m, x, s, surface, number):
    band = surface & (abs(s-38) <= 4.5)
    m.paint(band, TEAL)
    m.paint(band & (abs(s-38) <= 3.5), (221, 255, 255))
    # Five-row engraved digits. The 1 is a single upright stroke.
    row = np.floor(41 - s)
    upright = (row >= 0) & (row < 5)
    digit = (x >= 2) & (x < 3) & upright
    if number == 17:
        digit |= (x >= 0) & (x < 3) & (row == 0)
    else:
        digit &= (row >= 2) | (number == 18)
        digit |= (x >= 0) & (x < 1)
        digit |= (x >= 0) & (x < 3) & (row % 2 == 0)
    m.paint(band & upright & (digit | ((x >= -2) & (x < -1))), (1, 6, 9))


def cover(m, x, s, n, r, number):
    # One half-pixel clearance for the sliding shell. Its lip sits on the saddle.
    shell = ~erode(r >= 8) & (r < 9.2)
    rim = (r < 10) & (n < 6)
    part = (rim | shell | (r < 8.5)) & (r >= 8) & (n > 0)
    a = abs(x)
    m.paint(part, AQUA)
    m.paint(part & (n < 1), JADE)
    m.paint(part & (a > 8) & (n < 3), (0, 204, 207))
    m.paint(part & (n > 6) & (n < 7.45), TEAL)
    m.paint(part & (n >= 7.45) & (x < -4.2), ICE)
    m.paint(part & (s < 34) & (a < 1), TEAL)
    m.paint(part & (s < 34) & (a < 1) & (s % 2 < 1), INK)
    label(m, x, s, part, number)
    jewel(m, x, s, n)


def raised_cover(m, x, s, n):
    # Retracted sections nest at the head, leaving the glass exposed.
    runners = (abs(x) > 7.5) & (abs(x) < 9.5) & (n > -2) & (n <= 5) & (abs(s-63) < 7)
    m.paint(runners, JADE)
    for i in range(3):
        t = s-61-3*i
        r = np.hypot(x, n-2-i*.6)
        edge = (r > 8) & (r < 10) & (n > 2) & (t >= 0) & (t < 5)
        m.paint(edge, TEAL)
        m.paint(edge & (t > .6), AQUA)
        m.paint(edge & (abs(t-2) < .6), ICE)
    jewel(m, x, s-20, n-2)


def pod(m, offset=0, number=None, raised=False):
    x, y, z = m.xyz
    x = x - offset
    # Along a 45 degree slide, a step up and north advances two art rows.
    s = y + z + 16
    n = (z - y - 16) / np.sqrt(2)
    r = np.sqrt(x*x + (n-1)**2 + (np.maximum(abs(s-41)-16, 0)/.91)**2)
    if number in (17, 18):
        cover(m, x, s, n, r, number)
        return
    foot(m, x, y, z)
    cradle(m, x, y, z, s, n)
    seat = (r < 10) & (n >= -3) & (n <= 0)
    m.paint((s >= 14) & (n > 0) & (r < 10), None)
    m.paint(seat, JADE)
    m.paint(seat & (abs(x) > 8) & (s % 4 < 3) & (abs(s-41) < 16), (21, 95, 63))
    tube(m, x, s, n, r)
    if number:
        # The closed unit has a narrower plinth under the common chassis.
        m.paint((z < 3) & (abs(y) > 12+1.5*(z-.25)) & (y > -16.1), None)
        cover(m, x, s, n, r, number)
    if raised:
        raised_cover(m, x, s, n)


def manifold(m):
    x, y, z = m.xyz
    d = y-26.75  # against the wall, clear of the pods
    cross = (np.hypot(d, z-60) < 1.5) & (x < 58)
    m.paint(cross, (60, 2, 114))
    m.paint(cross & (z > 59.7), VIOLET)
    for cx in (-31, 1, 33, 58):
        u = x - cx
        bottom = 4 if cx == 58 else 28
        line = (np.hypot(u, d) < 1.5) & (z > bottom) & (z <= 60)
        m.paint(line, (54, 2, 109))
        m.paint(line & (u < 0), VIOLET)
        joint = (np.hypot(d, z-60) < 2.1) & (abs(u) < 2.4)
        m.paint(joint, (76, 0, 172))
        m.paint(joint & (z >= 59.5), (135, 9, 254))
        if cx != 58:
            elbow = (np.hypot(u, z-29) < 1.8) & (y > 14) & (y < 28)
            m.paint(elbow, VIOLET)
        else:
            # The return runs into the outer cheek above the floor.
            return_pipe = np.hypot(d-.38*(x-58), z-5) < 1.5
            m.paint(return_pipe & (x > 46) & (x < 59), VIOLET)


def main():
    for name, number in (("lab_pod_red", None), ("cavelab_pod", 16),
                         ("cavelab_chamber_17", 17), ("cavelab_chamber_18", 18)):
        m = Model(32 if number in (None, 16) else 20, 42, 38)
        pod(m, number=number)
        m.save(name)
    bank = Model(124, 58, 62)
    for offset in (-32, 0, 32):
        pod(bank, offset, raised=offset == -32)
    manifold(bank)
    bank.save("cavelab_capsules")


if __name__ == "__main__":
    main()
