"""The small blue longhair, CharacterDef 40: a cat's face and pink pads on a fox-like muzzle."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

# The middle tone is lighter than the drawing's because the sides of a model
# render about a quarter darker. A deep blue edges the coat.
FUR = ramp("FW_1", "BANDANA_B_HI", "FW_3", "FW_3")
PALE = ramp("FW_1", "FW_1", "BANDANA_B_HI", "FW_3")
BLUE = P["SKY_SH"]
INK = P["NG_6"]


@dataclass(frozen=True)
class Pose:
    # Sagittal landmarks (y, z). Paws are (x, y, sole height, pitch), right
    # then left, with x measured outwards from the middle of the body.
    head: tuple = (-4.5, 11.1, 0)
    shoulder: tuple = (-2.9, 6.8)
    hip: tuple = (5.2, 6.9)
    front: tuple = ((2.6, -3.6, 0, 0), (2.6, -3.6, 0, 0))
    rear: tuple = ((2.7, 5.6, 0, 0), (2.7, 5.6, 0, 0))
    tail: str = "hook"
    blink: bool = False


# Offsets from the root of the tail. Spikes grow from the marked bends.
TAILS = {
    "hook": ((0, 1.8, 2.2), (0, 2.3, 4.6), (0, 1.4, 6.9), (-1, -0.6, 8.4), (-2.3, -3, 9.1)),
    "flick": ((0, 1.8, 2.2), (0, 2.3, 4.6), (0, 1.4, 6.9), (1, -0.6, 8.4), (2.3, -3, 9.1)),
    "short": ((0, 1.6, 1.4), (0, 2.4, 3.2), (0, 1, 5.2), (-1.2, -1.2, 6.2), (-2.8, -3, 5.8)),
    "short_flick": ((0, 1.6, 1.4), (0, 2.4, 3.2), (0, 1, 5.2), (1.2, -1.2, 6.2), (2.8, -2.8, 6.4)),
    "tall": ((0, 1.6, 2.8), (0, 2.1, 5.6), (-0.4, 1.3, 8.5), (-1.7, -0.2, 10.2), (-3.4, -0.9, 9.4)),
    "tall_flick": ((0, 1.6, 2.8), (0, 2.1, 5.6), (0.4, 1.3, 8.5), (1.7, -0.2, 10.2), (3.2, -0.7, 10.2)),
    "trot": ((0, 2, 1.8), (0, 2.9, 4.2), (0, 2, 6.6), (-0.6, 0, 7.8), (-1.3, -2.4, 8.3)),
    "gather": ((0, 2, 1.6), (0, 3, 3.9), (0, 2.1, 6.2), (0.4, 0.1, 7.4), (0.9, -2.3, 7.8)),
    "stream": ((0, 1.2, 2), (0, 1.9, 4.4), (0, 1.6, 6.8), (0, 0.6, 8.6), (0, -1.2, 9.4)),
    "high": ((0, 1.2, 2.4), (0, 1.9, 5), (0, 1.7, 7.8), (-0.2, 0.9, 10), (-0.8, -0.8, 11.2)),
    "lash": ((0, 1.6, 3), (0.7, 2, 6), (1.6, 1.6, 9.2), (2.5, 0.8, 12), (3.8, -0.4, 13.8)),
    "trail": ((0, 2, -0.4), (0, 4.2, -0.9), (0, 6.2, -0.8), (0, 8, 0), (-0.3, 9.2, 1.4)),
    "hang": ((0, 1.7, -0.8), (0, 3.2, -2.2), (0, 4.5, -3.7), (0, 5.8, -4.5), (0.2, 7.3, -4.5)),
}

STAND = Pose()
SIDE = Pose(front=((2.2, -4.7, 0, 0), (2.2, -2.7, 0, 0)), rear=((2.3, 3.4, 0, 0), (2.4, 6, 0, 0)))
BOUND = (
    Pose(head=(-4.5, 10.3, 0), shoulder=(-2.9, 6.3), hip=(4.9, 6.7), tail="trot",
         front=((2.2, -4.3, 1.4, 30), (2.2, -2.4, 0, 0)), rear=((2.3, 5.9, 1.3, 40), (2.3, 3.4, 0.3, 0))),
    Pose(head=(-4.5, 11, -4), shoulder=(-2.8, 7.1), hip=(5, 6.5), tail="gather",
         front=((2.2, -4.2, 2.7, 50), (2.2, -1.6, 2.3, 60)), rear=((2.3, 2.6, 0, 0), (2.3, 4.7, 0, 0))),
    Pose(head=(-5, 12.2, -4), shoulder=(-3.2, 8.4), hip=(4.9, 8.4), tail="stream",
         front=((2.1, -6.3, 3.6, -15), (2.1, -8.2, 2.4, -20)), rear=((2.3, 7, 2.9, 70), (2.3, 8.8, 1.9, 60))),
    Pose(head=(-5, 9.6, 5), shoulder=(-3, 6.3), hip=(4.6, 9.4), tail="high",
         front=((2.1, -5.5, 1, 0), (2.1, -7.4, 0, 0)), rear=((2.3, 6, 4, 60), (2.3, 7.6, 3.3, 70))),
)


def _pair(foot):
    return (foot, foot)


FRONT = (
    replace(BOUND[3], hip=(3.8, 6.3), tail="hook",
            front=_pair((1.7, -5.6, 0, 0)), rear=_pair((4.1, 0.2, 0.7, 20))),
    Pose(head=(-4.7, 12.6, -4), shoulder=(-2.9, 8), hip=(5, 7.3), tail="hang",
         front=_pair((3.6, -4, 0.6, 0)), rear=_pair((2.6, 4.6, 0, 0))),
    Pose(head=(-4.9, 12.2, -4), shoulder=(-3, 8.2), hip=(5, 7.4), tail="trail",
         front=((4, -6.1, 3.1, -50), (4.4, -6.3, 2.8, -50)), rear=_pair((2, 3.6, 0.6, 0))),
    Pose(head=(-4.5, 11.4, 0), tail="short", front=((2.6, -4.2, 0, 0), (2.6, -3.2, 0, 0)),
         rear=((2.7, 4.6, 0, 0), (2.7, 5.9, 0, 0))),
)
BACK = (
    Pose(head=(-4.7, 11.1, 0), shoulder=(-2.9, 7.2), hip=(4.8, 7.6), tail="tall", front=_pair((2, -4.6, 0.6, 0)),
         rear=_pair((4.1, 5.6, 1.8, 35))),
    Pose(head=(-4.5, 11.6, -4), shoulder=(-2.9, 7.4), hip=(5, 6.8), tail="lash",
         front=_pair((2.4, -3.8, 1.3, 30)), rear=((2.7, 4.8, 0, 0), (2.7, 5.7, 0, 0))),
    Pose(head=(-5, 13.6, -8), shoulder=(-3.2, 9.4), hip=(4.7, 7.2), tail="stream",
         front=_pair((2.2, -6.4, 4, -15)), rear=_pair((2.1, 5.7, 0, 25))),
    Pose(head=(-5, 12.6, -4), shoulder=(-3.2, 8.7), hip=(4.9, 8.4), tail="hang",
         front=_pair((2.2, -7.6, 3, -15)), rear=_pair((3, 7.2, 2.4, 80))),
)

POSES = {}


def _sequence(stem, frames):
    names = tuple(f"{stem}_{i}" for i in range(len(frames)))
    POSES.update(zip(names, frames, strict=True))
    return names


def _east(p):
    return replace(p, front=p.front[::-1], rear=p.rear[::-1])


def _blink(p, tail):
    return replace(p, tail=tail), replace(p, tail="flick" if tail == "hook" else tail + "_flick", blink=True)


# The tail stands behind the head from the front and before it from the rear.
# The drawings give each view the length that keeps its tip near the ears.
IDLE = _sequence("idle", _blink(STAND, "short"))
IDLE_N = _sequence("idle_back", _blink(STAND, "tall"))
IDLE_W = _sequence("idle_side", _blink(SIDE, "hook"))
IDLE_E = _sequence("idle_side_east", _blink(_east(SIDE), "hook"))
WALK = _sequence("walk", BOUND)
WALK_E = _sequence("walk_east", [_east(p) for p in BOUND])
WALK_S = _sequence("walk_front", FRONT)
WALK_N = _sequence("walk_back", BACK)

ANIMATIONS = {}
DIRECTIONS = {0: (IDLE, IDLE_N, IDLE_W, IDLE_E), 1: (WALK_S, WALK_N, WALK, WALK_E)}


def _tone(d, colors):
    # Lit from straight ahead so the coat stays even left to right.
    return shade(d, colors, light=(0, -0.24, 0.97), t=(0.45, -0.08, -0.8))


class Fur(Volume):
    @staticmethod
    def paint(col, d, material):
        Volume.paint(col, d, _tone(d, material) if isinstance(material, tuple) else material)


def _body(cat, p):
    (sy, sz), (hy, hz) = p.shoulder, p.hip
    col, x, y, z = cat.region((0, 0, 8), (6, 13, 9))
    chest = sd_ellipsoid(x, y, z, 0, sy, sz, 2.8, 2.9, 2.9)
    trunk = sd_capsule(x, y, z, 0, sy + 1, sz + 0.2, 0, hy, hz + 0.1, 2.35, 2.3)
    neck = sd_capsule(x, y, z, 0, sy, sz + 0.6, 0, p.head[0] + 0.6, p.head[1] - 1.6, 2.3, 2.2)
    body = smin(smin(chest, trunk, 1), neck, 1)
    back = (y - sy) / (hy - sy)
    ridge = (z > sz + back * (hz - sz) + 1) & (np.abs(x) < 1.3 - 1.4 * np.abs(back - 0.35)) & (back > -0.6)
    cat.paint(col, body, np.where(ridge, BLUE, _tone(body, FUR)))

    # The bib hangs in one point off the breast, brightest in the middle.
    top = (0, p.head[0] - 0.6, p.head[1] - 3.6)
    tip = (0, sy - 3, sz - 2.1)
    bib = smin(sd_capsule(x, y, z, *top, 0, sy - 2.5, sz - 0.5, 2.1, 1.9),
               sd_capsule(x, y, z, 0, sy - 2.5, sz - 0.5, *tip, 1.9, 0.5), 0.4)
    drop = z - sz
    color = np.where(np.abs(x) + 0.35 * np.abs(drop + 0.6) < 1.4, P["PALE_HI"], _tone(bib, PALE))
    cat.paint(col, bib, np.where(z > p.head[1] - 3.3, BLUE, color))


def _tail(cat, p):
    root = (0, p.hip[0] + 1.6, p.hip[1] + 1)
    pts = [root] + [tuple(np.add(root, q)) for q in TAILS[p.tail]]
    radii = (0.85, 0.95, 1.4, 1.5, 1.2, 0.4)
    for i in range(1, 4):
        # Swept back from the outside of the curve, like the drawing's three barbs.
        along = np.subtract(pts[i + 1], pts[i - 1])
        out = np.array((0, along[2] / np.hypot(along[1], along[2]) + 0.9, -0.5 * along[1] / np.hypot(*along[1:])))
        out /= np.hypot(*out[1:])
        start = np.add(pts[i], pts[i + 1]) / 2 if i < 3 else np.array(pts[i])
        middle, tip = start + 1.5 * out - 0.1 * along, start + 3 * out - 0.24 * along
        cat.bar(tuple(start), tuple(middle), 1.2, PALE, 0.8)
        cat.bar(tuple(middle), tuple(tip), 0.8, BLUE, 0.3)
    for i in range(5):
        cat.bar(pts[i], pts[i + 1], radii[i] + 0.1 * (i == 4), BLUE if i == 4 else PALE, radii[i + 1])


def _paw(cat, center, angle):
    col, x, y, z = cat.region(center, (2.6, 2.8, 2.8))
    u, v, h = _inv_transform(x, y, z, center, (angle, 0, 0), (0, 0, 0))
    paw = sd_ellipsoid(u, v, h, 0, -0.3, 0, 1.2, 1.6, 1.1)
    pad = (h < -0.45) & (np.hypot(u, v + 0.3) < 1.05)
    cat.paint(col, paw, np.where(pad, P["PINK_MID"], _tone(paw, PALE)))


def _legs(cat, p):
    for i, (out, y, lift, angle) in enumerate(p.front + p.rear):
        side = 1 if i % 2 else -1
        x = side * out
        paw = (x, y, lift + 1.1)
        if i < 2:
            sy, sz = p.shoulder
            top = (side * 1.7, sy, sz - 0.4)
            elbow = (side * (0.5 * out + 0.95), 0.5 * (sy + y) + 0.9, 0.5 * (sz + lift) + 0.6)
            wrist = (x, y + 0.5, lift + 1.7)
            cat.bar(top, elbow, 1.55, FUR, 1.15)
            cat.bar(elbow, wrist, 1.1, FUR, 0.9)
        else:
            hy, hz = p.hip
            top = (side * 1.6, hy, hz - 0.2)
            reach = np.clip((y - hy) / 4, -0.6, 1)
            knee = (side * (0.5 * out + 0.9), hy - 1 + 0.8 * reach, hz - 2.4)
            hock = (x, y + 1.5 - 1.6 * max(reach, 0), lift + 2.7)
            cat.oval(top, (1.75, 2.3, 2.5), FUR)
            cat.bar((side * 1.9, hy + 1, hz - 0.6), (side * 2.2, hy + 3, hz - 2.6), 1.4, FUR, 0.3)
            cat.bar(top, knee, 1.75, FUR, 1.35)
            cat.bar(knee, hock, 1.25, FUR, 0.9)
            cat.bar(hock, (x, y + 0.6, lift + 1.2), 0.9, FUR, 0.9)
        _paw(cat, paw, angle)


def _head(cat, p):
    y0, z0, pitch = p.head
    center = (0, y0, z0)
    col, x, y, z = cat.region(center, (7, 9, 8))
    x, y, z = _inv_transform(x, y, z, center, (pitch, 0, 0), (0, 0, 0))
    a = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0, 0.2, 4.15, 3.35, 2.95)
    cheek = sd_capsule(a, y, z, 2.9, -0.2, -0.9, 5.2, 1.2, -0.5, 1.7, 0.35)
    lower = sd_capsule(a, y, z, 2.6, -0.3, -1.4, 4.4, 1, -2.1, 1.4, 0.3)
    head = smin(smin(skull, cheek, 0.5), lower, 0.4)
    muzzle = sd_capsule(a, y, z, 0, -2, -0.7, 0, -5.9, 0.2, 2, 0.75)
    head = smin(head, muzzle, 0.6)
    color = _tone(head, FUR)
    color = np.where(a > 4.6, BLUE, color)
    color = np.where((y < -3.3) & (z > 0.1 - 0.1 * y - 0.35) & (a < 1.1), BLUE, color)
    color = np.where((y < -5.6) & (z < 0.3), INK, color)
    cat.paint(col, head, _eyes(color, a, y, z, p.blink))

    for side in (-1, 1):
        # One ear swivels out as the cat blinks. The other keeps the height.
        turn = 1.0 if p.blink and side > 0 else 0
        base = (2.7, 0.2, 2.6)
        tip = (3.9 + turn, -0.3 + 0.5 * turn, 6.1 - 0.7 * turn)
        s = x * side
        ear = sd_capsule(s, y, z, *base, *tip, 1.3, 0.3)
        lining = sd_capsule(s, y, z, 3.35, -0.85, 3.4, tip[0] + 0.2, tip[1] - 0.4, tip[2] - 1.1, 0.7, 0.3)
        edge = s - base[0] - (z - base[2]) * (tip[0] - base[0]) / (tip[2] - base[2])
        color = np.where(((edge > 0.5) & (y > 0.1)) | (z > tip[2] - 1.3), BLUE, _tone(ear, FUR))
        color = np.where(lining < 0.1, P["PINK_MID"], color)
        cat.paint(col, ear, np.where((lining < 0.1) & (z < 3.3), P["SNOUT_MID"], color))


def _eyes(color, a, y, z, blink):
    # Drawn along the bend of the face, so a side view shows the same eye.
    t = a + 0.9 * (y + 3.2)
    front = (y < -0.1) & (a > 0.8)
    if blink:
        color = np.where(front & (t > 1.2) & (t < 4.4) & (np.abs(z - 0.6) < 0.3), BLUE, color)
    else:
        lit = front & (z > 0.35) & (z < 1.35)
        color = np.where(lit & (t > 1) & (t < 2.4), P["EYE_PUPIL"], color)
        color = np.where(lit & (t >= 2.4) & (t < 4.6), P["EYE_SPARK"], color)
    brow = 1.6 + 0.16 * (t - 1.4)
    return np.where(front & (t > 0.6) & (t < 5) & (np.abs(z - brow) < 0.36), BLUE, color)


def build(char_name, pose_name):
    del char_name  # one coat
    cat = Fur((54, 64, 36))
    p = POSES[pose_name]
    _tail(cat, p)
    _body(cat, p)
    _legs(cat, p)
    _head(cat, p)
    return clean_isolated(cat.col)
