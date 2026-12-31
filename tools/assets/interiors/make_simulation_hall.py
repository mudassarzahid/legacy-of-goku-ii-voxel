#!/usr/bin/env python3
"""Build the simulation hall (area 6/10): its dome over a pit, the robot crane, the glass walkway
and the pillars, bound in interiors/simulation_hall.ini. Lengths within each part are in game pixels."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "lib"))
from voxlib import rgba_palette, write_vox_raw

OUTPUT = Path("assets/models/interiors")


def ramp(count, *keys):
    stops = np.linspace(0, 1, len(keys))
    return [tuple(round(float(np.interp(t, stops, channel))) for channel in zip(*keys))
            for t in np.linspace(0, 1, count)]


class Model:
    def __init__(self, width, depth, height, bottom=0, scale=0.5):
        self.data = np.zeros((height, depth, width), dtype=np.uint8)
        self.palette = []
        self.x, self.y, self.z = np.ogrid[:width, :depth, :height]
        self.x = ((self.x.ravel() + .5 - width / 2) * scale)[None, None, :]
        self.y = ((self.y.ravel() + .5 - depth / 2) * scale)[None, :, None]
        self.z = ((self.z.ravel() + .5) * scale + bottom)[:, None, None]

    def colours(self, palette):
        first = len(self.palette) + 1
        self.palette.extend(palette)
        assert len(self.palette) <= 255
        return np.arange(first, first + len(palette), dtype=np.uint8)

    def paint(self, where, colour):
        np.copyto(self.data, colour, where=where)

    def surface(self, data):
        """What can be seen: the voxels next to air or glass, and the glass."""
        opaque = np.array([True] + [len(c) < 4 for c in self.palette])[data] & (data != 0)
        inner = np.pad(opaque, 1)
        for axis in range(3):
            inner = inner & np.roll(np.pad(opaque, 1), 1, axis) & np.roll(np.pad(opaque, 1), -1, axis)
        return np.where(inner[1:-1, 1:-1, 1:-1], 0, data)

    def save(self, name, data=None):
        data = self.surface(self.data if data is None else data)
        assert max(data.shape) <= 250
        z, y, x = np.nonzero(data)
        packed = np.column_stack((x, y, z, data[z, y, x])).astype(np.uint8)
        path = str(OUTPUT / f"simhall_{name}.vox")
        write_vox_raw(path, data.shape[::-1], packed.tobytes(), len(x), rgba_palette(self.palette))
        print(path, data.shape[::-1], len(x), len(self.palette))


def shade(palette, amount):
    return palette[np.rint(np.clip(amount, 0, 1) * (len(palette) - 1)).astype(int)]


def pit_floor(m, x, y, radius, metal):
    blue = m.colours(ramp(36, (1, 2, 8), (1, 35, 83), (8, 77, 165),
                          (29, 91, 254), (24, 158, 255), (68, 229, 255)))
    line = m.colours(ramp(30, (2, 5, 11), (19, 84, 146), (49, 157, 250),
                          (78, 239, 255), (193, 255, 255)))
    dark = m.colours(ramp(20, (0, 0, 4), (0, 7, 85), (8, 21, 217), (12, 96, 255)))
    # Tile bevels and the light transmitted by the striped deck.
    u, v = (x + 9) % 18, (y + 9) % 18
    grout = (u < 1) | (v < 1)
    light = np.clip(1 - radius ** 1.35, 0, 1) ** 1.44
    light += .055 * ((u < 2) | (v < 2)) - .05 * ((u > 17) | (v > 17))
    bay = np.abs((x % 48) - 24)
    rails = np.abs(np.abs(y) - 16) < 5
    posts = (bay < 4) & (y < 18)
    stripes = (x - y) % 16
    tint = (np.abs(y) < 12) & (stripes < 8)
    tile = np.where(rails | posts, shade(dark, light), shade(blue, light + .15 * tint))
    tile = np.where(grout, shade(line, light * np.where(rails | posts, .55, 1)), tile)
    m.data[0] = np.where(radius <= 1, metal[0], 0)
    m.data[1] = np.where(radius <= .94, tile, m.data[0])
    m.data[2:4, (radius >= .94) & (radius < .99)] = metal[1]


def hall():
    m = Model(480, 250, 242, -112, 1)
    metal = m.colours([(3, 2, 9), (7, 5, 16), (15, 10, 28), (27, 21, 46),
                       (39, 31, 62), (51, 42, 75), (76, 63, 107), (109, 91, 139)])
    purple = m.colours(ramp(64, (26, 4, 57), (89, 8, 164), (141, 27, 254),
                            (161, 67, 255), (203, 125, 255), (234, 187, 255), (252, 227, 255)))
    glass = m.colours(ramp(20, (78, 9, 166, 112), (176, 65, 255, 72), (255, 238, 255, 44)))
    # Join two half ellipses at the bridge. The north arc clears the hoist.
    x, y = m.x[0], m.y[0] + 37
    ry = np.where(y < 0, 88, 162)
    pit_floor(m, x, y, np.hypot(x / 240, y / ry), metal)
    levels = [-86, -27, 44, 130]
    for k, h in enumerate(m.z.ravel()):
        if h < -110:
            continue
        t = max(0, (h + 86) / 216)
        a = 240 - 71 * t ** 2.45
        b = 162 - 34 * t ** 3.5
        # Work only in a narrow band around the vault.
        norm = np.hypot(x / a, y / b)
        j, i = np.nonzero((norm <= 1) & (norm >= .9) & (y >= 0))
        u, v = x[0, i] / a, y[j, 0] / b
        distance = (1 - norm[j, i]) * norm[j, i] / np.hypot(u / a, v / b)
        angle = np.arctan2(u, v)
        bay = angle * 15 / np.pi
        side = np.abs(bay - np.round(bay))
        row = max(0, np.searchsorted(levels, h) - 1)
        high = (h - levels[row]) / (levels[row + 1] - levels[row])
        seam = min(abs(h - level) for level in levels)
        rib = (side > .445) | (seam < 2.5) | (np.abs(v) < .024)
        rim = (side > .475) | (seam < 1.25)
        # Diffuser behind one skin of tinted glass, thick enough to hide the armoured
        # outside where the shell steps.
        falloff = ((2.2 * side) ** 2 + (2.34 * (high - .5)) ** 2)
        glow = 1.12 - .57 * np.abs(np.sin(angle)) ** .9 - .46 * falloff ** 1.65
        pane = np.where(distance >= 3.75, shade(glass, glow), shade(purple, glow))
        skin = np.where(distance < 1.93, metal[4 + row % 2], pane)
        steel = np.where(rim, metal[0], metal[2])
        steel = np.where(distance < 1.5, np.where(rim, metal[6], metal[1]), steel)
        colours = np.where(rib, steel, skin)
        colours = np.where((distance < .8) & ~rib, 0, colours)
        width = np.where(rib, 5, 4.75)
        if h < -86:
            width = 8 if h < -104 or h > -92 else 5
            colours = np.where((h < -103 and h > -106) or h > -88, metal[3], metal[0])
        m.data[k, j, i] = np.where(distance <= width, colours, 0)
    for name, data in zip(("west", "east"), np.split(m.data, 2, axis=2)):
        m.save("dome_" + name, data)


STEEL = [(9, 8, 14), (26, 25, 30), (51, 50, 56), (74, 73, 78), (94, 94, 99),
         (119, 118, 122), (141, 141, 145), (168, 168, 171), (195, 195, 199),
         (220, 220, 224), (254, 254, 255)]


def pillar(m, s, cy):
    x, y, z = m.x, m.y - cy, m.z
    r = np.hypot(x, y)
    phase = (-z - 4) % 24
    band = (phase < 6) | (z < -105)
    sheen = .43 + .35 * np.cos(np.arctan2(x, -y) * 2 + .75) ** 4
    m.paint((r < 4.45) & (z <= 0), shade(s, sheen))
    m.paint((r < 4.9) & band & (z < 0), shade(s, sheen * .32))
    for lip in (0, 4.5):
        ring = (phase >= lip) & (phase < lip + 1.5)
        m.paint((r < 5.2) & ring & (z < 0), shade(s, sheen * .95 - .13))
    # Keyed sleeves with twin retaining pins on each face.
    key = (np.abs(x) < 1.4) | (np.abs(y) < 1.4)
    m.paint((r < 5.1) & key & band & (z < -4), s[0])
    stud = (r < 5.25) & (np.minimum(np.abs(x), np.abs(y)) < .65)
    m.paint(stud & ((phase - 3) ** 2 < 1) & (z < -4), s[6])
    m.paint((r < 5.7) & (z < -107), s[2])
    m.paint((r < 5.4) & (z < -108), s[1])


def post(m, s, cy):
    pillar(m, s, cy)
    x, y, z = m.x, m.y - cy, m.z
    ax, ay = np.abs(x), np.abs(y)
    cut = (ax <= 7) & (ay <= 6) & (ax + ay <= 11.5)
    m.paint(cut & (z >= -4) & (z < 3), s[5])
    m.paint(cut & (z >= 2) & (z < 3), s[6])
    m.paint(cut & (z >= -4) & (z < -3), s[1])
    for dx in (-3, 0, 3):
        m.paint((np.abs(x - dx) <= 1.1) & (ay > 5) & (ay < 6) & (z > -2) & (z < 0), s[0])
    r = np.hypot(x, y)
    m.paint((r < 5.1) & (z > 2.5) & (z < 4), s[1])
    lens = (x / 4.25) ** 2 + (y / 4.25) ** 2 + ((z - 4) / 2) ** 2
    m.paint((lens < 1) & (z > 3.5), shade(s, .55 + .17 * (z - 4) - .025 * x))
    m.paint((lens < 1) & (z > 5) & (np.hypot(x + 1.6, y + .9) < 1.3), s[-1])


def rail(m, s, cy):
    x, y, z = np.abs(m.x), m.y - cy, m.z
    m.paint((np.abs(y) < 3) & (z > -2) & (z < 2), s[1])
    m.paint((np.abs(y) < 2) & (z > 1) & (z < 2), s[3])
    for centre in (11, 19.5):
        dx = x - centre
        r = np.hypot(dx, y)
        m.paint((r < 4) & (z > -.5) & (z < 4.5), shade(s, .59 - .055 * dx))
        m.paint((r < 4.1) & (z > 3) & (z < 5), s[2])
        m.paint((r < 3.65) & (z > 4) & (z < 5.5), s[7])
        m.paint((r < 1.85) & (z > 4.5) & (z < 5.5), s[1])
        m.paint((r < .85) & (z > 4.5) & (z < 5.5), s[4])
    post(m, s, cy)


def walkway():
    m = Model(96, 88, 232, -110)
    s = m.colours(STEEL)
    glass = m.colours([(0, 175, 9, 112), (0, 221, 12, 110), (24, 252, 51, 110),
                       (137, 255, 158, 110), (223, 255, 227, 119), (21, 240, 98, 130)])
    x, y, z = m.x, m.y, m.z
    phase = np.abs((x - y + 8) % 16 - 8)
    pane = (np.abs(y) < 15) & (z < 0) & (z > -.5)
    m.paint(pane, shade(glass[:5], (phase - 2) / 3.3))
    m.paint(pane & (np.abs(y) > 14), glass[-1])
    m.paint(pane & (phase > 7.5) & (np.abs(y - 8) < 2), s[-1])
    # Box girder, with a recessed spine and transverse cleats.
    m.paint((np.abs(x) < 4.5) & (z > -4) & (z < 0), s[2])
    m.paint((np.abs(x) < 3.5) & (z > -1) & (z < 0), s[6])
    m.paint((np.abs(x) < 1.5) & (z > -1) & (z < 0), np.where(y % 4 < 2.5, s[1], s[5]))
    for cy in (-16, 16):
        rail(m, s, cy)
    m.save("walk_segment")
    # The deck begins and ends a third of a piece beside its outer posts.
    third = m.data.shape[2] // 3
    m.save("walk_end_west", m.data[:, :, -third:])
    m.save("walk_end_east", m.data[:, :, :third])
    m = Model(28, 24, 232, -110)
    post(m, m.colours(STEEL), 0)
    m.save("platform_post")


def edge():
    m = Model(48, 12, 20, -10)
    s = m.colours(STEEL)
    x, y, z = m.x, m.y, m.z
    m.data[:] = s[6]
    m.paint(z < -8.5, s[2])
    m.paint(z > -1, s[5])
    m.paint((np.abs(x) > 10) & (np.abs(z + 5) < .75), s[3])
    m.paint((z > -2) & (z <= -1), s[7])
    u = np.maximum(0, np.abs(x) - 6.5)
    r = np.hypot(u, z + 5)
    m.paint((r < 3) & (np.abs(y) > 2), np.where(z < -5, s[7], s[3]))
    m.paint((r < 2.25) & (np.abs(y) > 1.5), s[0])
    m.paint((r < 2.25) & (np.abs(y) > 2), 0)
    m.save("platform_edge")


def cable(m, steel, start):
    r = np.hypot(m.x, m.y)
    angle = np.arctan2(m.x, -m.y)
    value = .56 + .4 * np.cos(angle * 2 + .45) ** 4
    value += .10 * np.cos(angle * 10)
    m.paint((r <= 6.5) & (m.z >= start), shade(steel, value))


def casing(m, purple):
    # Lathed cowling, raised top cap, inset sensor belt and bellows.
    profile = [(12, 4), (14, 8), (24, 13), (26, 13), (27, 16), (32, 24),
               (35, 29), (37, 29), (38, 27), (48, 27), (49, 29), (51, 29),
               (55, 25), (57, 17), (58, 17), (60, 12)]
    x, y = m.x, m.y
    for k, h in enumerate(m.z.ravel()[:120]):
        if h < 12:
            continue
        radius = np.interp(h, *zip(*profile))
        ratio = np.interp(h, (12, 26, 35, 51, 60), (1, .84, .64, .64, .9))
        r = np.hypot(x, y / ratio)
        angle = np.arctan2(x, -y / ratio)
        bay = np.abs((angle * 3 / np.pi + .5) % 1 - .5)
        spec = np.cos(angle + .72) ** 10
        value = .27 + .17 * spec + .09 * np.cos(angle)
        if h < 26:
            ring = (h - 12) % 3.5
            radius += 1.0 if ring > 1 else 0
            value += .36 if ring > 2.5 else -.17 if ring < 1 else .05
        elif h < 35:
            value += .11 * (bay > .2) - .22 * (bay > .47)
            if 31 < h < 32 or h < 28:
                value *= .28
        elif h < 38:
            value += .49 if h > 36.5 else .01
        elif h < 49:
            panel = np.maximum(np.abs(h - 43) / 4, (.5 - bay) / .265)
            value = np.where(panel < 1, .56 + .09 * spec, .14)
            value = np.where((panel > .8) & (panel < 1) & (h > 42), .96, value)
            radius += np.where(panel < 1.14, 1, 0)
        else:
            value += .23
            if (51 < h < 52.5) or (57 < h < 58.5):
                value += .32
            if 56.5 < h < 57 or h < 50:
                value *= .38
            value = np.where((r < 8) & (h >= 59), .14, value)
        m.data[k] = np.where(r < radius, shade(purple, value), 0)


def link(m, start, end, r1, r2, material):
    a = np.array(start)
    d = np.subtract(end, a)
    x, y, z = m.x - a[0], m.y - a[1], m.z - a[2]
    t = np.clip((x*d[0] + y*d[1] + z*d[2]) / (d @ d), 0, 1)
    dx, dy, dz = x - d[0]*t, y - d[1]*t, z - d[2]*t
    radius = r1 + (r2-r1)*t
    light = (-.48*dx - .52*dy + .71*dz) / radius
    m.paint(dx*dx + dy*dy + dz*dz <= radius**2, shade(material, .38 + .47*light + .18*(light > .78)))


def claw(m, purple, silver):
    for dx in (1, -1):
        shoulder = (16*dx, -2, 28)
        elbow = (30*dx, -4, 13)
        wrist = (23*dx, -6, 6)
        tip = (15*dx, -6, .5)
        link(m, shoulder, elbow, 3.1, 2.4, purple)
        link(m, elbow, wrist, 2.1, 1.55, silver)
        link(m, wrist, tip, 1.55, .55, silver)
        link(m, elbow, (elbow[0], elbow[1], 12), 3.2, 3.2, purple)
        link(m, (elbow[0], elbow[1]+dx*3, 12.5),
             (elbow[0], elbow[1]-dx*3, 12.5), 1.35, 1.35, silver)
    link(m, (0, -3, 17), (0, -10, 9), 3.7, 3.0, purple)
    link(m, (0, -10, 9), (0, -12, 4), 2.75, 1.4, silver)
    link(m, (0, -12, 4), (0, -10, 2), 1.4, 2.3, silver)


def lamps(m, purple, red):
    z = m.z[64:112] - 43
    belt = m.data[64:112]
    for i in range(6):
        angle = i * np.pi / 3
        dx, dy = np.sin(angle), -np.cos(angle)
        x = m.x - (26 if dy > 0 else 36)*dx
        y = m.y - (23 if dy > 0 else 20)*dy
        r = x*x + y*y + z*z
        axial = x*dx + y*dy
        socket = (x*dy - y*dx)**2 + (axial + 5)**2 * 1.8 + z*z
        np.copyto(belt, shade(purple, .20 + .64 * (z > 7.5) - .11 * (z < -4)), where=socket < 86)
        normal = (-.18*x + .75*axial + .62*z) / 7.8
        value = .36 + .26 * normal + .38 * (normal > .89)
        value -= .16 * (normal < .05)
        np.copyto(belt, shade(red, value), where=r < 7.8**2)


def crane():
    violet = ramp(24, (9, 0, 21), (48, 0, 106), (95, 0, 248),
                  (125, 22, 255), (240, 197, 255))
    wire = ramp(16, (26, 8, 63), (97, 39, 193), (193, 148, 255), (248, 229, 255))
    m = Model(160, 124, 250)
    purple = m.colours(violet)
    cable(m, m.colours(wire), 59)
    casing(m, purple)
    claw(m, purple, m.colours(STEEL))
    frames = [
        [(27, 0, 0), (93, 0, 0), (150, 0, 0), (220, 4, 0)],
        [(62, 0, 0), (151, 0, 0), (233, 3, 0), (255, 91, 61)],
        [(85, 0, 0), (223, 0, 0), (255, 55, 40), (255, 205, 190)],
        [(134, 0, 0), (255, 12, 16), (255, 76, 80), (255, 255, 255)]
    ]
    red = m.colours(ramp(24, *frames[0]))
    lamps(m, purple, red)
    for i, stops in enumerate(frames):
        m.palette[-len(red):] = ramp(len(red), *stops)
        m.save(f"crane_f{i}")
    extension = Model(26, 26, 50)
    cable(extension, extension.colours(wire), 0)
    extension.save("crane_cable")


def tower(name, door, keys):
    """The block a platform's door is in: `door` from its left side, `keys` the key pads' places."""
    width, depth, height = 72, 40, 184
    m = Model(width, depth, height, 0, 1)
    wall = m.colours(ramp(8, (104, 104, 104), (164, 164, 166), (189, 189, 189), (206, 206, 208)))
    steel = m.colours(STEEL)
    pad = m.colours([(8, 90, 214), (74, 156, 255), (178, 12, 20), (10, 12, 26), (0, 126, 126), (0, 172, 172)])
    floor = m.colours(ramp(6, (0, 0, 0), (0, 10, 150), (32, 104, 255)))
    x, y, z = m.x + width / 2, m.y + depth / 2, m.z
    m.data[:] = wall[5]
    # Cast panels with a shadow gap, and the pits of the art's plaster.
    grid = np.arange(width * height).reshape(height, 1, width)
    pits = (grid * 7919 + grid // 53 * 104729) % 1009
    skin = (x < 1) | (x > width - 1) | (y < 1) | (y > depth - 1)
    m.paint(skin & (pits < 9), wall[7])
    m.paint(skin & (pits > 1001), wall[2])
    m.paint(skin & (np.abs(z % 46 - 45.5) < .6), wall[2])
    m.paint((z > height - 5), steel[6])
    m.paint((z > height - 5) & (z < height - 4), steel[2])
    # The doorway: chamfered head, steel frame, the leaf drawn back into its left side.
    across = np.abs(x - door)
    head = np.minimum(41, 41 - (across - 13))
    frame = (across < 19) & (z < head + 2)
    hole = (across < 17) & (z < head)
    m.paint(frame & (y < 1), steel[3])
    m.paint(frame & (y < 1) & (across > 18), steel[8])
    m.paint(hole & (y < 22), 0)
    inside = hole & (y >= 22)
    m.paint(inside, floor[0])
    m.paint((across < 17) & (z < 1) & (y < 22), shade(floor, 1 - y / 14))
    m.paint((x > door - 17) & (x < door - 14) & (z < head - 1) & (y > 2) & (y < 5), pad[4])
    m.paint((x > door - 15) & (x < door - 14) & (z < head - 1) & (y > 2) & (y < 5), pad[5])
    for at_x, at_z in keys:
        m.paint((np.abs(x - at_x) < 3) & (np.abs(z - at_z) < 3) & (y < 1), pad[0])
        m.paint((np.abs(x - at_x) < 2) & (np.abs(z - at_z) < 2) & (y < 1), pad[3])
        m.paint((np.abs(x - at_x) < 1.2) & (np.abs(z - at_z) < 1.2) & (y < 1), pad[2])
        m.paint((np.abs(x - at_x) < 3) & (np.abs(z - at_z - 2.5) < .6) & (y < 1), pad[1])
    m.save("tower_" + name)


if __name__ == "__main__":
    hall()
    tower("west", 40, [(13, 21)])
    tower("east", 32, [(60, 21), (60, 15)])
    walkway()
    edge()
    crane()
