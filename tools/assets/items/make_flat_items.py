#!/usr/bin/env python3
"""Build the pause inventory and quest markers. Run from the project root."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "lib"))
from voxlib import hollow_interior, write_vox  # noqa: E402

OUT = Path("assets/models/items")


def grid(width, depth, height):
    # Sparse coordinates, integral centres for odd lengths.
    xyz = np.ogrid[:width, :depth, :height]
    return (np.zeros((width, depth, height), dtype=np.uint32),
            *(a - (n - 1) / 2 for a, n in zip(xyz, (width, depth, height))))


def save(name, model):
    # Trim to the occupied bounds so the menu turns each model about its centre.
    points = np.nonzero(model)
    model = model[tuple(slice(a.min(), a.max() + 1) for a in points)]
    size = model.shape
    colours, data = np.unique(model.T.ravel(), return_inverse=True)
    if colours[0]:
        colours = np.insert(colours, 0, 0)
        data += 1
    assert len(colours) <= 256 and 48 <= max(size) <= 60, (name, size, len(colours))
    palette = [tuple(bytes.fromhex(f"{c:06x}")) for c in colours[1:]]
    shell = hollow_interior(*size, data.astype(np.uint8).tobytes())
    count = write_vox(str(OUT / (name + ".vox")), *size, shell, palette)
    print(f"{name:18} {str(size):14} {len(palette):3} colours  {count:5} voxels")


def paint(m, mask, colour):
    np.copyto(m, colour, where=mask, casting="unsafe")


def ramp(codes):
    return np.array([int(c, 16) for c in codes.split()], dtype=np.uint32)


def band(pal, index):
    return pal[np.clip(np.rint(index).astype(int), 0, len(pal) - 1)]


def rect(x, z, w, h, r):
    """Signed distance to a rounded rectangle of half-extents w and h."""
    a, b = abs(x) - w + r, abs(z) - h + r
    return np.hypot(a.clip(0), b.clip(0)) + np.minimum(np.maximum(a, b), 0) - r


def line(coords, points):
    """Distance to a polyline in two or three dimensions."""
    best = np.inf
    for p, q in zip(points, points[1:]):
        v = np.subtract(q, p)
        delta = [a - b for a, b in zip(coords, p)]
        t = np.clip(sum(d * k for d, k in zip(delta, v)) / (v @ v), 0, 1)
        best = np.minimum(best, sum((d - k*t)**2 for d, k in zip(delta, v)))
    return np.sqrt(best)


def curve(*points, steps=18):
    t = np.linspace(0, 1, steps)[:, None]
    n = len(points) - 1
    return sum(math.comb(n, k) * t**k * (1-t)**(n-k) * p for k, p in enumerate(points))


STEEL = ramp("353743 51535e 737580 93969f acafb4 c6c8c8 e2e4de f7fae6")
RUBBER = ramp("14161e 242731 363941 494c56 60636b")
GREEN = ramp("045835 06883b 0fb843 16d93b 37f64c 86ff66 ccff91 ebffcf")
RED = ramp("68132f 981532 c51a38 eb142c ff303a ff6261 ffaba0")
PAPER = ramp("928d90 b4b2b4 cdcbcb e2e1de f3f2ea fffff9")


def scouter():
    m, x, y, z = grid(65, 65, 49)
    # The earpad faces in towards the temple. The lens wraps around to the front.
    u = .64*(x-16) + .768*(y-8)
    n = .768*(x-16) - .64*(y-8)
    d = rect(u, z, 14, 19, 13)
    for centre, half, inset, radius, pal, level in [
        (-8, 4, 1, 3.5, RUBBER, 4), (-4, 1.5, 0, 1, STEEL, 3),
        (-2, 1.2, .5, 1, RUBBER, 2), (2, 3.6, 0, 2, STEEL, 7),
        (6, 2.6, 2.4, 2.5, STEEL, 6),
    ]:
        edge = rect(d+22+inset, n-centre, 22, half, radius)
        paint(m, edge <= 0, band(pal, level - (edge > -.9) - (edge > -.35)))
    inner = rect(u, z, 7.5, 12, 7)
    paint(m, (inner < 0) & (n < -9), 0)
    paint(m, (inner < 0) & (abs(n+9) <= 1), band(RUBBER, np.where(inner > -1.4, 3, 1)))
    pad = rect(u, z, 10.6, 15.6, 10)
    paint(m, (abs(pad) < .7) & (n < -10) & (m > 0), RUBBER[2])
    for h in range(-6, 7, 3):
        for i in (-3, 0, 3):
            paint(m, (np.hypot(u-i, z-h) < .88) & (abs(n+10) < 1), RUBBER[0])
    # Recessed grille and an outer sliding control.
    vent = rect(u-1, z, 5.2, 11, 5)
    paint(m, (n > 7) & (n <= 9), np.where(vent <= 0,
          band(STEEL, np.where(vent > -1.4, 3, np.where(vent > -2.6, 1, 2))), m))
    paint(m, (abs(n-8.6) < 1) & (vent < -3) & (z % 3 == 0), RUBBER[1])
    for h in (-13, 13):
        r = np.hypot(u, z-h)
        paint(m, (abs(n-8) < .9) & (r <= 1.6), np.where(abs(u) < .45, STEEL[1], STEEL[3]))
    w = rect(n-1, z+6, 4.8, 6, 2)
    paint(m, (w <= 0) & (abs(u+13) < 3), band(STEEL, np.where(w > -1, 3, 5)))
    paint(m, (w < -2) & (abs(u+16) <= 1), STEEL[2])
    arm = line((x, y), [(9, -5), (9, -11), (6, -16), (-3, -20)])
    paint(m, (arm <= 2.6) & (abs(z+6) < 4), band(GREEN, np.where(
        (arm > 1.6) | (abs(z+6) == 3), 1, np.where(abs(z+6) == 2, 3, 2))))
    # Two moulded ribs around the translucent green bridge.
    rib = (abs(x-2) < 1) | (abs(y+13) < .7)
    paint(m, (arm <= 2.85) & (abs(z+6) < 4) & rib,
          band(GREEN, np.where(abs(z+6) < 3, 3, 2)))
    for a, b, level in [(9, -9, 3), (-2, -20, 2)]:
        cap = rect(x-a, y-b, 3, 3, 1.5)
        paint(m, (cap <= 0) & (abs(z+6) <= 4), band(STEEL, level + (abs(z+6) == 4)*2))
    lens = rect(x+15.5, z+4+.13*(x+15), 14, 11.5, 5)
    glass = y+24 - .017*(x+15)**2 - .09*z
    gleam = x + 15 - .68*(z+4)
    tone = np.select([lens > -1.1, lens > -2, (abs(gleam+6) < 1.35) & (z > -12),
                      abs(gleam+2) < .85, abs(gleam+5) < 4, z < -10, z > 2],
                     [2, 5, 6, 5, 4, 2, 4], 3)
    paint(m, (lens <= 0) & (abs(glass) < 1.5), band(GREEN, tone))
    return m


def scouter_part():
    m, x, y, z = grid(65, 65, 61)
    # Face the two indicator panels south together.
    x, y = np.rint((x-y)/math.sqrt(2)), np.rint((x+y)/math.sqrt(2))
    body = rect(x, y, 19, 16, 3)
    edge = rect(body+20, z+8, 20, 15, 2.6)
    paint(m, edge <= 0, band(STEEL, np.select(
        [z == 4, z == -20, edge > -1.2, z > 4], [1, 2, 5, 6], 5)))
    # Recessed boards on four faces, with plated corner rails.
    for a, b, face, width in [(x, y, 16, 15), (y, x, 19, 12)]:
        panel = rect(a, z+8, width, 10.5, 2)
        paint(m, (panel <= 0) & (abs(b) == face),
              band(STEEL, np.where(panel > -1, 2, np.where(panel > -2, 6, 5))))
        for side in (-1, 1):
            for h in (-16, 0):
                r = np.hypot(a-side*(width-3), z-h)
                paint(m, (r <= 1.4) & (abs(b) == face), np.where(r < 1, STEEL[2], STEEL[6]))
        # The two forward panels carry indicators. The others dissipate heat.
        side = -1 if face == 16 else 1
        bank = rect(a, z+8, width-6, 7.5, 1)
        paint(m, (bank < 0) & (b*side == -face), RUBBER[1])
        paint(m, (bank < -.7) & (b*side == -face-1) & ((z+8) % 3 < 2),
              np.where((z+8) % 3 == 0, STEEL[3], STEEL[6]))
        lamps = [(-3, 6, GREEN)] if face == 16 else [(-4, 3.6, RED), (4, 3.6, RED)]
        for pos, half_width, pal in lamps:
            led = rect(a-pos, z+4, half_width, 3.1, 1.6)
            paint(m, (led <= 0) & (b*side == face), RUBBER[1])
            paint(m, (led <= -1) & (b*side == face+1),
                  band(pal, np.select([led > -1.25, z == -3, z == -4, z < -4], [2, 6, 5, 3], 5)))
        for sign in (-1, 1):
            trace = line((a*sign, z), [(4, -7), (4, -10), (7, -13), (7, -18)])
            paint(m, (trace < 1) & (b*side == face), STEEL[2])
            paint(m, (trace < .6) & (b*side == face) & (z < -10), STEEL[6])
        for h in (-12, -15):
            paint(m, (abs(a) <= 3) & (b*side == face) & (z == h), RUBBER[2])
    plate = rect(x, y, 12, 9, 2)
    paint(m, (plate <= 0) & (abs(z-7) <= 1), np.where(plate > -1, STEEL[3], RUBBER[2]))
    for a in (-8, 0, 8):
        pin = rect(x-a, y, 2, 3.5, 1.5)
        paint(m, (pin <= 0) & (z >= 9) & (z <= 22),
              band(STEEL, np.select([z == 22, z < 11, abs(y) == 3, x == a], [7, 2, 6, 5], 3)))
        paint(m, (abs(x-a) <= 1) & (abs(y) <= 2) & (z == 22), STEEL[4])
    for s in (-1, 1):
        # Lower return on the left folds down beside the casing.
        height = 18 if s == 1 else 11
        wire = line((x*s, y*s, z), [(15, 10, 7), (15, 10, height-3), (18, 10, height),
                                     (22, 10, height), (26, 10, height-4), (26, 10, -9),
                                     (23, 10, -12), (19, 10, -12)])
        paint(m, wire <= 1.8, band(RUBBER, np.select([wire > 1.45, wire > 1.25, z > 10], [1, 2, 4], 3)))
        for r, depth in [(np.hypot(x*s-15, y*s-10), z-7), (np.hypot(z+12, y*s-10), x*s-19)]:
            paint(m, (r <= 2.8) & (depth >= 0) & (depth <= 3),
                  band(STEEL, np.where(depth == 2, 2, 4)))
    return m


def newspaper():
    m, x, y, z = grid(65, 65, 61)
    # Present the spiral at the left end as in the inventory art.
    x, y = (x+y)/math.sqrt(2), (y-x)/math.sqrt(2)
    h = z + 6
    r = np.hypot(y, h)
    angle = np.arctan2(y, h)
    # A spiral packet, with a folded edge and space down the centre.
    phase = (r - angle*3.6/math.tau) % 3.6
    end = 28.5 - .08*r + .55*np.cos(angle+1) - .55*(phase < 1.25)
    sheet = (r >= 2.2) & (r <= 11.45 + angle*.55) & (abs(x) < end)
    ink = ramp("595861 74747b 888891 9e9ea4 b6b5b7 d1cfcf e4e2de")
    column = (x+24) % 12
    row = ((angle+math.pi)*11 + .13*x) % 22
    text = (column < 9.5) & (row % 3 < 1.25) & (row >= 4) & (row < 20)
    title = (column < 9) & (row < 2)
    tone = np.select([abs(x) > end-1.2, title, text, r < 5, phase < .85],
                     [np.select([phase < 1.35, phase < 2, r < 4], [1, 6, 2], 4), 1, 2, 1, 4], 5)
    paint(m, sheet, band(ink, tone))
    # Binding comes over the uneven outer edge of the roll.
    paint(m, (abs(x) <= 3) & (r <= 13.5) & (r > 10),
          band(RED, np.select([abs(x) > 2.45, abs(x) > 1.65, r < 12], [1, 4, 2], 3)))
    for side in (-1, 1):
        a = side*x
        b = h-15 - .52*a
        # Each loop is an open, slightly twisted ribbon.
        loop = ((a-7)/7.6)**2 + (b/4.7)**2
        cross = y - side*(.28*a-2) - b*.32
        paint(m, (abs(loop-1)*3 < 1.5) & (abs(cross) < 2.7) & (a > 0),
              band(RED, np.select([abs(cross) > 2.4, loop < 1, b > 1], [4, 1, 3], 2)))
        t = -y - 1
        tail = a - (.78*t + 1)
        paint(m, (abs(tail) < 3.2) & (abs(h-(16-.037*t*t+side*.18*t)) < 1.68)
              & (t > 0) & (t < 11.6 + abs(tail)*.3),
              band(RED, np.where(abs(tail) > 2, 4, 2)))
    knot = (x/4.3)**2 + ((y+1)/4.3)**2 + ((h-15)/4.3)**2
    paint(m, knot <= 1, band(RED, np.where(abs(x) > 2, 2, np.where(abs(x+1) < .7, 5, 3))))
    return m


def signature(x, z):
    # A looped initial, two quick pen strokes, a long finishing flourish.
    return np.minimum.reduce([
        line((x, z), curve((0, 0), (4, 15), (7, 4), (0, 3))),
        line((x, z), curve((0, 3), (-2, 8), (1, 7), (5, .8))),
        line((x, z), [(5, .8), (8, 6), (7, 1), (11, 5), (10, 2), (14, 4), (15, 3), (18, 5)]),
        line((x, z), curve((1, -1), (5, 1), (14, -.5), (21, 2.5))),
    ])


def scouter_note():
    m, x, y, z = grid(45, 37, 65)
    # Extended sheet coordinate follows both rolled ends.
    h = z - .063*x + .002*x*x
    dy = y+6 - .0015*x*x
    upper = h > 18
    lower = h < -17
    bend = upper | lower
    radius = np.where(upper, 8, 9)
    rise = np.where(upper, h-18, -17-h)
    arc = np.arctan2(rise, radius-dy)
    v = np.where(bend, np.where(upper, 18+8*arc, -17-9*arc), h)
    offset = np.where(bend, radius - np.hypot(radius-dy, rise), dy)
    width = 21.3 - np.maximum(0, abs(v)-32)*.17
    sheet = (abs(x) <= width) & (abs(offset) < 1.18) & (v <= 33+.2*x) & (v > -38+.18*x)
    paint(m, sheet, band(PAPER, np.select(
        [abs(x) > width-1, abs(v) > 32, offset > .55], [2, 3, 4], 5)))
    # Keep ink off the reverse, including the stepped edges of a bend.
    front = sheet & (offset < .25) & np.roll(sheet, -1, axis=1)
    # Alternating long and short lines with word gaps.
    ink = ramp("5a5862 7e7780 9695a0 a69ca1 abb0b6 bbb0aa c0bbbe")
    for i, length in enumerate((16, 31, 33, 25, 30, 21)):
        t = v - 21 + i*5 + .22*np.sin(.8*x+i)
        word = (x+16 + i*4) % (6 + i % 4)
        written = (word > .85) & (x >= -16) & (x <= length-16)
        paint(m, front & (abs(t) < .91) & written,
              band(ink, np.where(i == 0, 2, 4 + (x//7+i) % 3)))
    pen = signature((x+12)/1.2, (v+18)/1.15)
    paint(m, front & (pen < .76), band(ink, np.where(pen < .43, 0, 2)))
    return m


def rune():
    m, x, y, z = grid(61, 35, 61)
    stone = ramp("302e34 46454a 56565b 65666b 74757a 868687 949392 a5a39e b9b8af deddd1")
    a = np.arctan2(z, x)
    r = np.hypot(x, z) + .55*np.cos(5*a) + .32*np.sin(8*a)
    # A river stone dressed flat, then cut with a diamond chisel.
    bevel = rect(r, y, 28, 12.5, 9)
    face = 12.5 - .0015*r*r + np.minimum(0, 20-r)**2 * -.08
    stone_mask = (bevel <= 0) & (abs(y) <= face)
    cut = (abs(x)*1.12 + abs(z+2)*.86 - 9)*.74
    arch = np.maximum(abs(np.hypot(x, (z-4)*1.24)-15.3)-2.95, 7.5-z)
    carving = np.minimum(cut, arch)
    depth = np.maximum(np.clip(2.2-1.6*cut, 0, 10), np.clip(2-1.3*arch, 0, 5))
    stone_mask &= y >= depth-face
    vein = np.sin(.19*x+.12*y+.35*z+.9*np.cos(.2*x-.32*z)) + np.sin(.52*x+.29*y+.43*z)*.3
    tone = np.select([r > 26, r > 23, r > 21, vein > 1.14, vein < -1.18],
                     [4, 5, 6, 7, 5], 6)
    tone = np.where((y < 0) & (carving < 2.8),
                    np.select([carving < -3, carving < -1, carving < .5, carving < 1.7],
                              [0, 1, 3, 9], 7), tone)
    paint(m, stone_mask, band(stone, tone))
    return m


def autograph():
    m, x, y, z = grid(53, 21, 60)
    # The backing board sits inside the folded white rim.
    border = rect(x, z, 25.5, 30, 1.6)
    blue = ramp("117ac7 1998ee 22acff 48c0ff 80d9ff")
    paint(m, (border < 0) & (abs(y-4) < 2), band(PAPER,
          np.where(border > -1, 2, np.where(y == 5, 3, 4))))
    paint(m, (border < 0) & (border > -3) & (abs(y-3) <= 3),
          band(PAPER, np.select([y == 0, y == 5, border > -1], [5, 2, 3], 4)))
    # Fold-over tabs on the back of the frame.
    for a, b, length in [(x, z, 30), (z, x, 25.5)]:
        tab = rect(a, abs(b)-length+4, 3.5, 3, 1)
        paint(m, (tab <= 0) & (y == 6), band(STEEL, np.where(tab > -1, 2, np.where(tab > -2, 3, 4))))
        paint(m, (y == 6) & (abs(a) < 1) & (abs(abs(b)-length+4) <= .51), STEEL[1])
    paint(m, (border < -3) & (y == 2), band(blue, np.select(
        [border > -4, z > 1, z < -21], [0, 3, 1], 2)))
    hair = ramp("100e19 1c1824 252435 353246 484559")
    skin = ramp("622f23 884223 a3572c c07646 dc9367 f4af84 ffc39c ffd3af")
    inside = border < -3
    a = abs(x)

    def relief(mask, front, colour):
        paint(m, inside & mask & (y <= 1) & (-y <= front) & (m == 0), colour)

    # Scalloped mass of curls with a widow's peak.
    crown = np.hypot(x/1.16, z-14)
    curls = 1.1*np.cos(np.arctan2(z-14, x)*17) + .45*np.cos(.73*x+z)
    hairline = 19 + .32*a - .09*(a-5)**2
    afro = (crown < 22+curls) & ((z > hairline) | (a > 12))
    relief(afro, np.where(crown < 18+curls, 2, 1),
           band(hair, np.where(crown > 20+curls, 0, np.where(crown > 17+curls, 3, 1))))
    relief((z < -3) & (z > -17) & (a < 6), 1, skin[2])
    ear = ((a-14)/3.1)**2 + ((z-2)/5.9)**2
    relief(ear < 1, 2, band(skin, np.where(ear < .4, 2, np.where(ear < .7, 4, 1))))
    jaw = np.maximum(a-13.8+np.maximum(0, 1-z)*.47, abs(z-5)-16)
    face = (jaw <= 0) & (z <= hairline+1)
    relief(face, np.rint(5 - .016*a*a),
           band(skin, np.select([jaw > -1, a > 10, z < -1, z > 16], [2, 4, 4, 5], 6)))
    # Square chin, clipped sideburns and beard.
    beard = rect(x, z+6, 9.3, 10, 4.8)
    relief(beard < 0, 5, band(hair, np.where(a > 7, 2, 0)))
    chin = rect(x, z+7, 5.9, 7.3, 3)
    relief(chin < 0, 6, band(skin, np.where(chin > -1, 3, np.where(z < -11, 5, 6))))
    mouth = line((a, z), [(0, -5.3), (2, -5.3), (4, -6.5)])
    relief(mouth < .94, 7, skin[0])
    relief((a < 3) & (abs(z+7.5) <= .6), 7, skin[4])
    relief((a < 1.6) & (abs(z+10.5) < 1), 7, skin[3])
    cheek = ((a-8)/5.2)**2 + ((z-1.6)/3.6)**2
    relief(cheek <= 1, 6, band(skin, np.where(cheek < .6, 5, 4)))
    for i in (0, 1):
        wrinkle = line((a, z), [(2, 13+i*3), (6, 14+i*3), (9, 13+i*3)])
        relief(wrinkle < .58, 6, skin[3])
    eye = ((a-6)/4.9)**2 + ((z-6.7-.16*(a-6))/3.25)**2
    relief(eye < 1.25, 6, np.where(eye < .88, PAPER[5], skin[1]))
    relief((eye < .8) & (abs(a-5) < 1.35) & (z > 5), 7, hair[0])
    brow = line((a, z), [(1.5, 8.8), (5, 10), (9, 11.6), (11, 11.6)])
    relief(brow < 1.35, 7, band(hair, np.where(brow < 1, 0, 2)))
    nose = rect(x, z-4, 2.7, 3.3, 2)
    relief(nose <= 0, np.where(z < 5, 9, 8),
           band(skin, np.where(z < 3, 2, np.where(a < 1.5, 7, 5))))
    whisker = line((a, z), curve((1, .6), (8, 1.3), (9, -1), (10, -5.5)))
    relief((whisker < 2.2) & (a < 12.5+.47*z), 8,
           band(hair, np.where(whisker < 1.4, 0, 2)))
    # Red enamel heart and ink on the lower margin.
    u, v = abs(x+15), z+16
    heart = np.where(v >= 0, np.hypot(u-3, v)-3.4, u-.85*v-6.3)
    relief(heart < 0, 0, band(RED, np.select([heart > -1, v > 1, v < -4], [2, 5, 3], 4)))
    pen = signature((x+4)/1.12, (z+25)/.86)
    paint(m, inside & (pen < .78) & (y == 2), np.where(pen < .52, hair[0], hair[3]))
    return m


def album():
    m, x, y, z = grid(60, 2, 60)
    vinyl = ramp("101017 191a21 22232a 2b2c33 35363e 404149 505158 62636c 7f8086 a1a1a5 c6c6c6")
    r = np.hypot(x, z)
    theta = np.arctan2(z, x)
    # Opposite glints run across the grooves, separated by the wider lead-outs.
    beam = np.abs(np.sin(theta-.85))
    shine = np.select([beam < .065, beam < .18, beam < .29, beam < .48], [6, 5, 3, 1], 0)
    track = np.where((r-12) % 4.25 < 1.1, 1, np.where(r % 2.12 < 1, 3, 4))
    paint(m, (r <= 30) & (r > 1.6) & (abs(y) < 1),
          band(vinyl, np.select([r > 29, r > 28, r < 11.6], [2, 4+shine, 1+shine//2], track+shine)))
    label = ramp("751533 9a1230 ba1736 db1839 f82a3c ff675d ff9781")
    paint(m, (r < 9.8) & (r > 1.6) & (abs(y) < 1),
          band(label, np.select([r > 8.9, r < 2.5, r < 3.6, r < 5, z > 5.5],
                                [1, 0, 1, 2, 4], 3)))
    for side in (-1, 1):
        paint(m, (r > 6.7) & (r < 7.7) & (z*side > 4) & (y*side == -.5), label[5])
    return m


GOLD = ramp("833807 b35504 db7804 f69808 ffb808 ffce12 ffe334 fff074 fffda4 fffff2")
IRON = ramp("393840 525259 67656a 828086 99989a aeaeac c3c4c0 ddded9 f3f2e7")


def key(city):
    m, x, y, z = grid(60, 15, 59)
    pal = GOLD if city else IRON
    # Round shank and a succession of turned collars.
    r = np.hypot(y, z)
    profile = np.select([x < -28, x < -22, x < -20, x < -3, x < 0, x < 2, x < 5],
                        [3, 4.6, 4, 3.6, 4.3, 5.5, 4.3], 5.5)
    paint(m, (x <= 8) & (r <= profile),
          band(pal, np.select([r > profile-.35, abs(z-1) < 1, z < -1], [3, 7, 2], 5)))
    for lo, hi in [(-23, -22), (-1, 0), (3, 4)]:
        paint(m, (x >= lo) & (x <= hi) & (r < 5.3), band(pal, np.where(r > 4.5, 6, 3)))
    # Wards extend from the bit. A raised lip on the gilt key matches the broad tip.
    teeth = [(-26, 3.5, 11), (-15, 2, 9)] if city else [(-26, 3, 11), (-17, 1.9, 8), (-10, 1.5, 7)]
    for centre, width, length in teeth:
        d = rect(x-centre, z+length/2, width, length/2+.5, 1)
        paint(m, (d <= 0) & (abs(y) <= 2.4) & (z < -2),
              band(pal, np.select([z < -length+1, d > -1, z > -5], [6, 3, 2], 5)))
    if city:
        paint(m, (x < -21) & (abs(y) < 2.4) & (z >= 3) & (z < 8),
              band(pal, np.where((z == 7) | (x < -28), 7, 5)))
        # Sculpt the bow from a section revolved about each lobe.
        for sign in (-1, 1):
            u, v = x-14, z*sign-18
            d = np.hypot(u, v)
            lip = rect(d, y, 8.3, 4.5, 3)
            paint(m, lip <= 0, band(pal, np.select(
                [d < 2.2, d < 3.5, d < 5, d > 7, u < -3], [7, 3, 5, 3, 7], 4)))
            gem = abs(u)+abs(v)
            paint(m, (gem <= 4.5) & (abs(y) <= 6.5-.43*gem),
                  band(pal, np.select([gem >= 4, u < 0, v < 0], [2, 8, 6], 5)))
        paint(m, (abs(x-12) <= 5.5) & (abs(z) < 17) & (abs(y) <= 3), pal[4])
    radius = np.hypot(x-15, z)
    hole = 6.9 if city else 3.6
    section = rect(radius-(15+hole)/2, y, (15-hole)/2, 4, 2.3)
    ridge = np.minimum(abs(radius-13), abs(radius-hole-2))
    edge = np.minimum(radius-hole, 15-radius)
    tone = np.select([edge < .8, edge < 1.6, ridge < .65, ridge < 1.5, abs(x-15-z*.6) < 3],
                     [2, 4, 7, 6, 6], 5)
    paint(m, (section <= 0) | ((ridge < .88) & (abs(y) <= 5.4)), band(pal, tone))
    if city:
        # A bright wire runs around each rim, with dark chased recesses.
        paint(m, (ridge >= .9) & (ridge <= 1.6) & (abs(y) == 4) & (edge > 1.6), pal[3])
    else:
        # Worn iron around the bow. A darkened gutter separates the rims.
        paint(m, (abs(radius-7.5) < 1) & (abs(y) == 4), pal[2])
        paint(m, (abs(radius-10) < 1.4) & (abs(y) == 4), pal[4])
        paint(m, (abs(y) <= 2) & (radius > 14) & (radius < 15), pal[3])
        # A trace of oxide in the channels and at the roots of the teeth.
        stain = np.sin(.56*x + .17*z) + .55*np.cos(.55*z-.23*y)
        gutter = (abs(radius-7.5) <= 1.2) & (abs(y) == 4)
        roots = (z < -2) & (z > -6) & (x < -7) & (abs(y) <= 2)
        paint(m, ((gutter & (stain > .2)) | (roots & (stain > -.4))) & (m > 0),
              np.where(stain > .85, 0x70615A, 0x82736B))
    paint(m, radius < hole, 0)
    return m


COBALT = ramp("251767 2e1d99 2429c6 2446e7 245eff 278aff 26b6fc 59dafa")
VIOLET = ramp("64146a 812281 a132a2 ba40b9 d858d6 ee93ec")
IVORY = ramp("af865c d7b884 efdaac ffeec8 fff8df fffff5")


def card(apt, second):
    m, x, y, z = grid(60, 3, 41)
    edge = rect(x, z, 30, 20.5, 5.4)
    front = (y == -1) & (edge < 0)
    back = (y == 1) & (edge < 0)
    stripe = RED if second else COBALT
    paint(m, edge < 0, band(PAPER, np.select(
        [edge > -.85, y == 0, edge > -1.65], [1, 2, 4], 5)))
    # The coloured laminate shows as a fine seam around the cut edge.
    core = (COBALT if second else VIOLET) if apt else stripe
    paint(m, (y == 0) & (edge < 0) & (edge > -1.5), core[4])
    # Reverse side has a magnetic strip, signature field and alignment marks.
    paint(m, back & (abs(z-11) < 4.5), band(RUBBER, np.select(
        [z == 15, z == 14, z == 7], [3, 2, 0], 1)))
    field = rect(x+3, z+1, 21, 4, 1.5)
    paint(m, back & (field < 0), band(PAPER, np.where(field > -1, 2, 4)))
    for i in range(3):
        paint(m, back & (abs(x-20.5-i*2) < .75) & (abs(z+1) <= 2), STEEL[3])
    paint(m, back & (abs(z+12) <= 1), STEEL[4] if apt else band(stripe, np.where(z == -13, 2, 4)))
    if apt:
        # Printed guide lines run behind the letter and form an open arrow.
        arrow = line((x, z), [(19, -12), (27, 0), (19, 12), (19, -12)])
        guides = (x < 19) & ((abs(z) == 5) | (abs(z) == 7) | (abs(z) == 9))
        paint(m, front & ((arrow < 1.15) | guides), PAPER[2])
        paint(m, front & (arrow < .7), STEEL[3])
        for a, offset in [(-21, 0), (-15, -1)]:
            marker = (abs(x-a) <= 2) & (abs(z-offset) <= 15) & ((z-offset+15) % 11 < 9)
            paint(m, front & marker, band(RED, np.select(
                [x < a-1, x > a+1, (z-offset+15) % 11 == 8], [5, 2, 4], 3)))
        u = x-1
        if second:
            # The bowls have different radii so the bottom one projects further.
            shape = np.minimum(rect(u+1, z-5, 7.8, 7.5, 6), rect(u, z+5.25, 8.8, 7.75, 6))
            shape = np.minimum(shape, rect(u+5, z, 3.8, 12.75, .7))
            counters = np.minimum(rect(u+.8, z-5.3, 3.4, 2.8, 1.6), rect(u, z+5.1, 4, 3.1, 1.8))
            d = np.maximum(shape, -counters)
            pal = COBALT
        else:
            d = np.where(z >= 4, abs(np.hypot(u, z-4)-6.3)-2.5,
                         np.maximum(abs(abs(u)-6.3)-2.5, -12.5-z))
            d = np.minimum(d, rect(u, z+2, 6.4, 2.25, .6))
            pal = VIOLET
        paint(m, front & (d < .5), band(pal, np.select(
            [d > -.1, d > -1.15, d > -1.8], [5, 1, 2], 4 if second else 3)))
        paint(m, back & (field < -1) & (z == -2), pal[4])
    else:
        paint(m, front & (z >= 4), band(stripe, np.select(
            [edge > -1.5, z == 4, z > 17], [1, 2, 3], 4)))
        paint(m, front & (abs(z+10) <= 4), band(RUBBER, np.where(abs(z+10) < 4, 2, 3)))
        # Circular emblem, twin bars and a gold direction marker.
        u, v = x+20, z-12
        brand = COBALT if second else RED
        c = (abs(np.hypot(u, v)-5.8) < 1.65) & ((u <= 0) | (abs(v) > 2.8))
        bars = ((abs(v) >= 2) & (abs(v) <= 4) & (x > -10) & (x < 12)
                & (abs(x+v*1.25) > 1.6))
        mark = c | bars | ((abs(u-1) < 3.5) & (abs(v) < 1.5))
        tones = np.select([v >= 5, v >= 3, v < -4], [4 if second else 5, 3, 1], 2 if second else 4)
        paint(m, front & mark, band(brand, tones))
        paint(m, front & (abs(z+1) <= 2) & (x < 4) & (x > -24) &
              (((x+23) % 7) < 4) & (z != -1), STEEL[3])
        badge = rect(x-9, z+1, 5.2, 3.4, 1)
        paint(m, front & (abs(badge+1) < 1), STEEL[3])
        arrow = np.maximum(16-x, x+abs(z)*.9-28.6)
        paint(m, front & (arrow < 0), band(GOLD, np.select(
            [arrow > -1, arrow > -2, x < 19], [4, 8, 7], 6)))
        paint(m, front & (abs(x+24) <= 1.5) & (z <= -12) & (z >= -16), RUBBER[1])
    return m


def mathbook():
    m, x, y, z = grid(51, 19, 58)
    pages = rect(x-1, z, 22, 27, 1.5)
    paint(m, (pages <= 0) & (abs(y) <= 5),
          band(IVORY, np.select([abs(y) == 5, y % 4 == 2, y % 3 == 0], [1, 2, 4], 3)))
    cover = rect(x-1, z, 24.5, 29, 2.8)
    paint(m, (cover < 0) & (abs(y) >= 6) & (abs(y) <= 8),
          band(COBALT, np.select([cover > -1.3, abs(y) == 6, x == -17], [2, 3, 2], 4)))
    spine = rect(x+20, y, 5.5, 8.6, 5)
    paint(m, (spine <= 0) & (abs(z) < 29),
          band(COBALT, np.select([abs(z) > 27, abs(z) > 23, x > -17, x == -21],
                                 [2, 3, 2, 6], 5)))
    for h in (20, 23):
        paint(m, (spine >= -1) & (spine <= 0) & (abs(abs(z)-h) < .6), COBALT[6])
    # Round-ended geometric type. Fit the title as a single line.
    paths = [
        [(-14, 8), (-14, 20), (-10.25, 13.5), (-6.5, 20), (-6.5, 8)],
        [(-2.5, 8), (-2.5, 18), (-1, 20), (2.5, 20), (4, 18), (4, 8)],
        [(-2.5, 13), (4, 13)],
        [(7.5, 20), (13, 20)], [(10.25, 20), (10.25, 8)],
        [(16.5, 20), (16.5, 8)], [(22, 20), (22, 8)], [(16.5, 14), (22, 14)],
    ]
    title = np.minimum.reduce([line((x, z), p) for p in paths])
    plus = np.minimum(rect(x+6, z+9, 7, 2, .6), rect(x+6, z+9, 2, 7, .6))
    minus = rect(x-13, z+9, 6.5, 2, .6)
    d = np.minimum(title-1.21, np.minimum(plus, minus))
    # Partial coverage only at the type outline.
    lettering = ramp("2d69ff 6387f9 9baef0 cecfe9 ffeec8 fff8df")
    paint(m, (y == -8) & (d < .48), band(lettering, 2.5-4*d))
    paint(m, (abs(y) == 8) & (abs(z+23) < .6) & (x > -16) & (x < 23), COBALT[6])
    # A shallow joint where the cover turns under the cloth.
    paint(m, (abs(y) == 8) & (x == -16) & (abs(z) < 27), COBALT[3])
    paint(m, (abs(y) == 8) & (x == -17) & (abs(z) < 27), COBALT[2])
    panel = rect(x-4, z, 17, 23, 3)
    paint(m, (y == 8) & (abs(panel) < .7), COBALT[3])
    return m


def quest_star(bronze):
    m, x, y, z = grid(61, 33, 61)
    pal = (ramp("693320 874221 a85023 b96029 ce7430 e38a40 ee9e50 f6af69 ffc580 ffda99")
           if bronze else GOLD)
    # Fold all ten facets into one triangular sector. The thickness falls off
    # faster towards the valleys, giving every ray its own central ridge.
    step = math.pi/5
    angle = np.arctan2(x, z)
    t = (angle+step) % (2*step) - step
    radial = np.hypot(x, z)
    u, v = radial*np.sin(abs(t)), radial*np.cos(t)
    valley = u/(13.6*math.sin(step))
    tip = (v - 13.6*math.cos(step)*valley) / 28.5
    edge = 1-valley-tip
    # Round off the points with a small spherical fillet.
    offset = line((u, v), [(0, 28.5), (13.6*math.sin(step), 13.6*math.cos(step))])
    d = np.where(edge > 0, offset, -offset) + 2.4
    depth = 12.6 - 8.5*tip - 8.0*valley
    depth = np.minimum(depth, 1.65 + 1.15*d)
    depth = np.minimum(depth, 12.4 - radial**2*.0085)
    face = np.cos(angle-t+1.14*np.sign(t)+.78)
    tone = np.select([abs(y) < 1.5, d < 1, d < 2.35, u < .85, valley > .94],
                     [2, 4, 7+face, 7, 4], 5.5+1.86*face)
    paint(m, (d >= 0) & (abs(y) <= depth), band(pal, tone))
    return m


def quest_done():
    m, x, y, z = grid(61, 27, 61)
    # A recessed porcelain face inside a rounded square lip.
    edge = rect(x+3, z+3, 26, 26, 6)
    d = rect(edge+26, y-3, 26, 6, 2.8)
    porcelain = ramp("707889 9ba6b7 bdc9d6 d9e2e8 ebf1f3 ffffff")
    paint(m, (d <= 0) & ((y >= 0) | (edge > -5)),
          band(porcelain, np.select([y == 9, edge > -1, edge > -2, edge > -4,
                                     edge > -5.5, y == 0], [3, 2, 4, 5, 2, 5], 4)))
    tick = line((x, z), [(-18, -1), (-6, -14), (25, 24)])
    raised = rect(tick, y+4, 4.9, 4.5, 2.3)
    paint(m, raised <= 0, band(RED, np.select(
        [y >= -2, y >= -5, y >= -7, tick >= 2.5], [1, 2, 3, 5], 4)))
    return m


def main():
    for model in (album, newspaper, scouter, scouter_note, scouter_part,
                  mathbook, rune, autograph, quest_done):
        save(model.__name__, model())
    save("mathbook_flat", np.rot90(mathbook(), -1, axes=(1, 2)))
    save("grandpas_key", key(city=False))
    save("city_key", key(city=True))
    save("apt_a_card", card(apt=True, second=False))
    save("apt_b_card", card(apt=True, second=True))
    save("blue_card", card(apt=False, second=False))
    save("red_card", card(apt=False, second=True))
    save("quest_star_gold", quest_star(bronze=False))
    save("quest_star_bronze", quest_star(bronze=True))


if __name__ == "__main__":
    main()
