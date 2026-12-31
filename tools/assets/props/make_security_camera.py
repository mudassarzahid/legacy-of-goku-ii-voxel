#!/usr/bin/env python3
"""The castle's security cameras: a hooded head on a bent arm that pans to and fro, its red light blinking."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / "assets"
FOLDER = Path("models/props/fittings")
FINE = 4  # voxels a game pixel
WIDE, DEEP, TALL = 20, 15, 18  # px
RED, UNLIT = (255, 24, 24), (110, 112, 118)
SHELL, SHADE, RIM = (246, 238, 230), (214, 192, 176), (160, 128, 104)
LENS, GLINT, BARREL = (14, 14, 18), (255, 255, 255), (120, 124, 134)
ARM, JOINT, PLATE = (206, 208, 214), (92, 92, 96), (158, 160, 166)
NECK = (8.5, 7.0, 7.5)  # px: where the head turns
PANS = (62, 40, 14)     # degrees from straight ahead to the right


def tube(g, a, b, radius, paint):
    """A round bar between two points, px."""
    steps = int(max(abs(q - p) for p, q in zip(a, b)) * FINE * 2) + 1
    for i in range(steps + 1):
        ball(g, [p + (q - p) * i / steps for p, q in zip(a, b)], radius, paint)


def ball(g, at, radius, paint):
    x, y, z = (v * FINE for v in at)
    r = radius * FINE
    for k in range(int(z - r), int(z + r) + 1):
        for j in range(int(y - r), int(y + r) + 1):
            for i in range(int(x - r), int(x + r) + 1):
                if (i + .5 - x) ** 2 + (j + .5 - y) ** 2 + (k + .5 - z) ** 2 <= r * r:
                    g.set(i, j, k, paint)


def mount(g):
    """The plate on the wall and the arm that bends up from it."""
    back = DEEP * FINE - 1
    g.box(11 * FINE, 16 * FINE - 1, back - 5, back, 0, 5 * FINE - 1, PLATE)
    g.box(11 * FINE + 1, 16 * FINE - 2, back - 6, back - 6, 1, 5 * FINE - 2, (182, 184, 190))
    for x in (11 * FINE + 2, 16 * FINE - 4):
        for z in (2, 5 * FINE - 4):
            g.box(x, x + 1, back - 7, back - 7, z, z + 1, JOINT)
    elbow = (10.0, 8.5, 4.5)
    tube(g, (13.5, 13.4, 2.4), elbow, .85, ARM)
    tube(g, elbow, NECK, .8, ARM)
    ball(g, (13.5, 13.0, 2.4), 1.3, JOINT)
    ball(g, elbow, 1.15, JOINT)
    ball(g, NECK, 1.2, JOINT)


def head_paint(along, side, up, lit):
    """What the head has there: px along its axis (the lens ahead), aside and up from the neck."""
    if -4.5 <= along <= 6.6 and abs(side) <= 3.1 and up <= 7:
        roof = 6.1 - .28 * max(0.0, abs(side) - 1.4) ** 2
        if roof - 1.0 <= up <= roof or (abs(side) >= 2.4 and 3.0 <= up <= roof):  # the hood, longer than the body
            if lit is not None and -3.4 <= along <= -1.6 and .4 <= side <= 2.0 and up > roof - .4:
                return RED if lit else UNLIT
            return RIM if along > 6.1 else SHELL
    ring = math.hypot(side, up - 3.0)
    if -3.8 <= along <= 4.2 and abs(side) <= 2.3 and 1.0 <= up <= 5.2:
        return SHADE if up > 1.6 else RIM
    if 4.2 < along <= 6.0 and ring <= 2.1:
        if along > 5.4 and ring <= 1.55:
            return GLINT if math.hypot(side + .6, up - 3.6) < .5 else LENS
        return BARREL
    return None


def camera(pan, lit):
    g = RgbGrid(WIDE * FINE, DEEP * FINE, TALL * FINE, glow=[RED])
    mount(g)
    turn, dip = math.radians(pan), math.radians(16)
    for k in range(g.sz):
        for j in range(g.sy):
            for i in range(g.sx):
                x, y, z = ((v + .5) / FINE - o for v, o in zip((i, j, k), NECK))
                ahead, side = x * math.sin(turn) - y * math.cos(turn), x * math.cos(turn) + y * math.sin(turn)
                along, up = ahead * math.cos(dip) - z * math.sin(dip), ahead * math.sin(dip) + z * math.cos(dip)
                paint = head_paint(along, side, up, lit)
                if paint:
                    g.set(i, j, k, paint)
    return g


def mirrored(g):
    out = RgbGrid(g.sx, g.sy, g.sz, glow=[RED])
    for k in range(g.sz):
        for j in range(g.sy):
            for i in range(g.sx):
                paint = g.get(i, j, k)
                if paint:
                    out.set(g.sx - 1 - i, j, k, paint)
    return out


def main():
    for n, pan in enumerate(PANS):
        for lit in (True, False):
            g = camera(pan, lit)
            for hand, shown in (("", g), ("_mirrored", mirrored(g))):
                write_vox(str(ROOT / FOLDER / f"security_camera{hand}_{n}{'on' if lit else 'off'}.vox"), *shown.done())


if __name__ == "__main__":
    main()
