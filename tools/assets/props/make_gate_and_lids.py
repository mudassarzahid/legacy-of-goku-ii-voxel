"""Cave barricade and the moving covers for the inclined laboratory cradles."""
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "lib"))
from voxlib import write_vox


def erode(mask):
    core = mask.copy()
    for axis in range(3):
        core &= np.roll(core, 1, axis) & np.roll(core, -1, axis)
        core.swapaxes(0, axis)[[0, -1]] = False
    return core


class Model:
    """Pixel coordinates from the bottom centre, sampled at half-pixel intervals."""

    def __init__(self, width, depth, height):
        self.data = np.zeros((2*height, 2*depth, 2*width), dtype=np.uint8)
        z, y, x = np.ogrid[:2*height, :2*depth, :2*width]
        self.xyz = (x*.5 + .25 - width/2, y*.5 + .25 - depth/2, z*.5 + .25)
        self.palette = []

    def paint(self, mask, color):
        if color not in self.palette:
            self.palette.append(color)
        self.data[np.broadcast_to(mask, self.data.shape)] = self.palette.index(color) + 1

    def save(self, name):
        path = Path("assets/models/props") / (name + ".vox")
        opaque = np.array([False] + [len(c) == 3 for c in self.palette])[self.data]
        self.data[erode(opaque)] = 0
        count = write_vox(str(path), *self.data.shape[::-1], self.data.tobytes(), self.palette)
        print(path, self.data.shape[::-1], len(self.palette), count)


BARK = (106, 52, 23)
OCHRE = (151, 81, 32)
RUSSET = (185, 95, 44)
CEDAR = (212, 118, 66)
GRAIN = (218, 132, 83)
CUT = (241, 154, 118)
SPLINTER = (255, 188, 148)


def nail(m, u, v, face):
    d = u*u + v*v
    m.paint(face & (d < 1.15), BARK)
    m.paint(face & (d < .83), (83, 61, 43))
    m.paint(face & (d < .51), (58, 42, 34))
    m.paint(face & (d < .57) & (v > .1) & (u < .2), (143, 111, 87))


def slats(m, x, y, z):
    # Width, rake and the broken ends differ even on adjacent boards.
    boards = [
        (1.75, 4, -2.5, 1, 29.5, RUSSET),
        (8.5, 5, -1, 0, 30, CEDAR),
        (14, 4, -.35, .5, 29, RUSSET),
        (18.5, 4, -.25, 0, 29.5, CEDAR),
        (24, 4.5, .6, .5, 32, RUSSET),
        (30, 4.5, 1.8, 0, 29.5, CEDAR),
    ]
    for i, (centre, width, lean, base, height, wood) in enumerate(boards):
        u = x - centre + lean*(1-z/height)
        edge = width/2 - abs(u)
        foot = base + (i % 3)*.32*abs(u) + np.maximum(0, 2.5-4*abs(u+.65))
        if i == 0:
            foot = foot + np.maximum(0, 3-2*u)
        if i in (1, 3, 5):
            foot = foot + np.maximum(0, 1.8-2.25*abs(u-1.6))
        tip = height - np.maximum(0, .8-2*abs(u-.7)) - .17*(u+1)
        if i == 4:
            tip = tip - .9*y
        board = (y >= 0) & (y < 3) & (edge >= 0) & (z > foot) & (z < tip)
        m.paint(board, wood)
        m.paint(board & (u > width/2-1), OCHRE)
        m.paint(board & (u > width/2-.45), BARK)
        m.paint(board & (edge < .45) & (u < 0), GRAIN)
        stripe = u + .55 + .26*np.sin(z*.39+i)
        m.paint(board & (abs(stripe) < .24) & (abs(z-14) > 5), RUSSET)
        m.paint(board & ((z < foot+1) | (z > tip-.6)), OCHRE)
        m.paint(board & (z > tip-.6) & (y < 1.2), CEDAR)
        m.paint(board & (abs(u+.65) < .3) & (z < base+5), BARK)


def rails(m, x, y, z):
    for level, slope in ((7, .03), (23, -.04)):
        v = z-level-slope*(x-16)
        rail = (y > 3) & (x > 2) & (x < 30) & (abs(v) < 1.8)
        m.paint(rail, RUSSET)
        m.paint(rail & (v < -.95), OCHRE)
        m.paint(rail & (v > 1), GRAIN)
        m.paint(rail & (abs(v-.42) < .21) & (x > 8), CEDAR)
        for cx in (3.5, 9, 14, 18, 24, 28):
            nail(m, x-cx, v, rail & (y > 4.5))


def brace(m, x, y, z, slope, centre, front):
    c = 1/math.hypot(1, slope)
    u = c*((x-16) + slope*(z-centre))
    v = c*((z-centre) - slope*(x-16))
    end = 13.65 - abs(u) + .43*np.sin(1.9*v+slope)
    edge = 3.55-abs(v)
    chip = (v > 2.2+abs(u+7)*.7) | (v < -2.35-abs(u-6)*.75)
    plank = (y > front) & (y < front+2.5) & (end > 0) & (edge > 0) & ~chip
    m.paint(plank, CEDAR)
    m.paint(plank & (v < -1.55), RUSSET)
    m.paint(plank & (edge < .5) & (v < 0), OCHRE)
    grain = v - .2*np.sin(.52*u)
    m.paint(plank & (abs(grain+.7) < .32) & (abs(u-3) > 4), RUSSET)
    m.paint(plank & (abs(grain-.7) < .38) & (u < 9), GRAIN)
    m.paint(plank & (end < 1.3), OCHRE)
    for along, across in ((-6, -1), (-2, 1.6), (7.5, .5)):
        scar = abs(u-along)*.35 + abs(v-across)
        m.paint(plank & (scar < .92), RUSSET)
        m.paint(plank & (scar < .44), OCHRE)
    m.paint(plank & (v > 2.05), CUT)
    m.paint(plank & (v > 2.85) & (y > front+1.5), SPLINTER)
    for along in (-11, -7, 4, 9.5):
        cut = abs(u-along) + (2.5-v)*.58
        m.paint(plank & (cut < 1.1), GRAIN)
        m.paint(plank & (cut < .45), CEDAR)
    m.paint(plank & (end < 3) & (abs(v-.35) < .26), BARK)
    for pos in (-10.5, 10.5):
        nail(m, u-pos, v, plank & (y < front+.5))


def planks():
    m = Model(32, 10, 32)
    x, y, z = m.xyz
    x = x + 16
    slats(m, x, y, z)
    rails(m, x, y, z)
    brace(m, x, y, z, -.60, 18.5, -2.5)
    brace(m, x, y, z, .65, 20, -5)
    m.save("fixtures/planks")


INK = (7, 7, 17)
TEAL = (7, 110, 108)
JADE = (24, 173, 159)
AQUA = (0, 234, 232)
ICE = (42, 255, 255)
WHITE = (255, 255, 255)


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
        digit &= row >= 2
        digit |= (x >= 0) & (x < 1)
        digit |= (x >= 0) & (x < 3) & (row % 2 == 0)
    m.paint(band & upright & (digit | ((x >= -2) & (x < -1))), (1, 6, 9))


def latch(m, x, q, n, part):
    a = abs(x)
    # A squared return on the end rail carries the lock and two inset lights.
    rim = (q > 16) & (q < 22.5-.053*a*a) & (a < 9.75) & (n > 0) & (n < 8.3)
    rim &= (q > 19-.045*a*a) | (a > 8)
    rim &= (a+n < 16.6) & (q+n < 29.7) & (n > a-8.3)
    m.paint(rim, AQUA)
    m.paint(rim & (a > 8.5), (0, 195, 199))
    nose = (part & (q > 19)) | rim
    m.paint(nose & (n > 3.7) & (n < 7.8), AQUA)
    m.paint(nose & (a < 1.05) & (n < 7.8), TEAL)
    m.paint(nose & (a > 6.1) & (a < 7.1), TEAL)
    m.paint(nose & (n < 3.7), TEAL)
    vent = nose & (n > 1.7) & (n < 2.95) & (a > 2.4) & (a < 8)
    m.paint(vent, (10, 203, 209))
    m.paint(vent & (a > 5), (124, 255, 246))
    m.paint(nose & (a < 1.1) & (n < 3.4), INK)
    m.paint((nose | (part & (q > 8))) & (n < .75), INK)
    m.paint(nose & (a < .85) & (n > 4) & (n < 4.9), (34, 146, 144))


def cover(m, x, s, n, number, swing):
    q = 66 - s
    if swing:
        # The sliding leaves nest at the head as on the open lab cradle.
        end = np.maximum(abs(q-11.5)-5, 0)/.65
        bulb = 51 + 8.2 - q
        band = 38 + (16.55 - q - .8*np.maximum(9-n, 0))*1.18
    else:
        end = np.maximum(abs(s-41)-16, 0)/.91
        bulb = band = s
    r = np.sqrt(x*x + (n-1)**2 + end*end)
    frame(m, x, q, n, r, band, number, swing)
    jewel(m, x, bulb, n)


def frame(m, x, q, n, r, band, number, swing):
    # A half-pixel sliding shell with a heavier lip on the saddle.
    shell = ~erode(r >= 8) & (r < 9.2)
    rim = (r < 10) & (n < 6)
    part = (rim | shell | (r < 8.5)) & (r >= 8) & (n > 0)
    a = abs(x)
    if swing:
        # Rounded shoulders of the stacked rails.
        shoulder = (a > 5.5) & (a < 9.7) & (n >= 4) & (n < 8.15)
        shoulder = shoulder & (a+n < 16.7) & (r > 8.1)
        part |= shoulder & (q > 2.7+.17*(a-6)**2) & (q < 19)
        part &= n > a-8.6
    m.paint(part, AQUA)
    m.paint(part & (n < 1), JADE)
    m.paint(part & (a > 8) & (n < 3), (0, 204, 207))
    m.paint(part & (n > 6) & (n < 7.45), TEAL)
    m.paint(part & (n >= 7.45) & (x < -4.2), ICE)
    if swing:
        seam = part & (a > 7.5) & (n > 1) & (n < 6)
        m.paint(seam & (abs(q-6.5) < .44), TEAL)
        m.paint(seam & (abs(q-7.3) < .35), ICE)
    m.paint(part & (band < 34) & (a < 1), TEAL)
    m.paint(part & (band < 34) & (a < 1) & (band % 2 < 1), INK)
    if swing:
        latch(m, x, q, n, part)
        # A sliding cuff keeps the enamelled stripe clear of the end casting.
        sleeve = (abs(band-38) <= 4.5) & (n >= 0) & (r > 8) & (r < 9.4)
        sleeve &= (n > a-8.6) & ((a > 3.2) | (n > 6))
        label(m, x, band, part | sleeve, number)
        m.paint((part | sleeve) & (a > 6) & (a < 7.1) & (n > 5), TEAL)
    else:
        label(m, x, band, part, number)


def lid(name, number, swing, size, origin, head):
    # Head follows the round end of the cradle as the leaves nest.
    south, lift = origin
    north, height = head
    m = Model(20, *size)
    x, y, z = m.xyz
    dy = y - south - north
    dz = z + lift - height
    # Inverse rotation into the lid's length (art rows) and normal (pixels).
    angle = math.radians(45-swing)
    c, t = math.cos(angle), math.sin(angle)
    s = 66 + math.sqrt(2)*(c*dy + t*dz)
    n = c*dz - t*dy
    # Avoid flipping a whole digit row on a floating-point boundary.
    cover(m, x, np.round(s, 8), n, number, swing)
    m.save("fittings/" + name)


def drawn_back():
    """The lid slid up over the head of the cradle: three leaves nested in one hood, the
    lamp on top. It lies on the cradle's slope, so it is one machine from every side."""
    north, base = 10, 23  # px from the pod's centre
    m = Model(26, 24, 22)
    x, y, z = m.xyz
    y, z = y + north, z + base
    s, n = y + z + 16, (z - y - 16) / math.sqrt(2)
    a = abs(x)
    end = np.maximum(s-59, 0)/.91
    r = np.sqrt(x*x + (n-1)**2 + end*end)
    # The carriage it slides on, down over both rails of the cradle.
    m.paint((a > 8.6) & (a < 11.8) & (n > .5) & (n < 3.2) & (s > 47) & (s < 63), TEAL)
    m.paint((a > 9.2) & (a < 11.2) & (n > 2.2) & (n < 3.2) & (s > 48) & (s < 62), JADE)
    for start, size in ((56.5, 9.0), (53, 9.7), (49.5, 10.4)):
        leaf = (r >= 8) & (r < size) & (n > .5) & (s >= start) & (s < 69)
        m.paint(leaf, AQUA)
        m.paint(leaf & (n < 2.4), (0, 204, 207))
        m.paint(leaf & (a > 6.2) & (a < 7.2) & (n > 5), TEAL)
        lip = leaf & (s < start+1.2)
        m.paint(lip, TEAL)
        m.paint(leaf & (s >= start+1.2) & (s < start+2.1), ICE)
    front = (r >= 8) & (r < 10.4) & (n > .5) & (s >= 49.5) & (s < 50.6)
    m.paint(front & (a < 1.3) & (n > 7), INK)
    m.paint(front & (a >= 1.3) & (a < 5) & (n > 9.6), WHITE)
    jewel(m, x, s-9.5, n-.6)
    m.save("fittings/pod_lid_top")


def main():
    planks()
    lid("pod_chamber_16", 16, 0, (42, 38), (0, 0), (17, 33))
    for number in (17, 16):
        lid(f"pod_lid_open_{number}", number, 35, (20, 18), (-6.5, 29.5), (15.5, 33.5))
    drawn_back()


if __name__ == "__main__":
    main()
