"""Alligator (CharacterDef 7): 32 px profile, facing -Y, green ramp near Piccolo's."""
from dataclasses import dataclass
from math import cos, radians, sin

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import put, shade
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Pose:
    tail: float = 3.2
    sway: float = 0
    stride: float = 0
    step: float = 0
    rise: float = 0
    reach: float = 0
    pitch: float = 0
    gape: float = 0
    blink: bool = False
    flinch: bool = False


# The eye closes for idle 1 and throughout the recoil. Anim 6 starts
# wide open, snaps down in a lunge, then pulls back over two drawings.
POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(tail=4.4, rise=0.35, pitch=3, blink=True),
    "walk_0": Pose(tail=3.8, sway=-0.85, stride=2.2, pitch=2),
    "walk_1": Pose(tail=1, step=1.3, rise=-0.4, pitch=-3),
    "walk_2": Pose(tail=-3.8, sway=0.85, stride=-2.2, pitch=2),
    "walk_3": Pose(tail=-1, step=-1.3, rise=-0.4, pitch=-3),
    "hurt_0": Pose(blink=True, rise=-0.5, pitch=-4, flinch=True),
    "hurt_1": Pose(tail=4.4, blink=True, rise=2.1, reach=-1.2, pitch=27, flinch=True),
    "hurt_2": Pose(tail=5, blink=True, rise=3, reach=-1.8, pitch=36, flinch=True),
    "hurt_3": Pose(blink=True, rise=-0.35, pitch=-3),
    "bite_0": Pose(tail=4.6, rise=1.35, reach=-1.9, pitch=5, gape=49),
    "bite_1": Pose(tail=-3.7, rise=-0.7, reach=2.1, pitch=-5, stride=1.3),
    "bite_2": Pose(tail=-1.9, rise=-0.35, reach=1.4, pitch=-2, stride=0.75),
    "bite_3": Pose(tail=2.7, rise=0.15, reach=0.4, pitch=2),
}

_GREEN = tuple(P["PIC_" + name] for name in ("HI", "MID", "SH", "DEEP"))


def _skin(d):
    return shade(d, _GREEN, t=(0.68, 0.02, -0.62), curv_k=0.5)


def _body(p, x, y, z):
    # Taper the rump into the tail. Bend the skin and its two rows of
    # scutes together, with the largest lateral excursion at the tip.
    t = np.clip((y - 6) / 10, 0, 1)
    ax = np.abs(x - p.tail * t**2 + p.sway * np.clip(y / 5, -1, 1))
    h = z - p.rise * np.clip((6 - y) / 11, 0, 1)
    trunk = sd_ellipsoid(ax, y, h, 0, 0.8, 5, 5.85, 9.2, 4.35)
    tail = sd_capsule(ax, y, h, 0, 5.5, 4.5, 0, 15.6, 1.22, 4, 0.5)
    body = smin(trunk, tail, 0.95)
    col = put(np.zeros_like(x, dtype=np.uint8), body <= 0, _skin(body))
    # Row heights follow the arched back and converge at the tip.
    for cy, cz, width, radius in (
        (-3.4, 8.6, 1.9, 1.15), (-0.5, 9.05, 2, 1.26), (2.5, 9, 1.95, 1.22),
        (5.4, 8.3, 1.75, 1.15), (8.2, 6.55, 1.38, 0.98), (10.6, 4.6, 1, 0.84),
        (12.8, 3.23, 0.54, 0.64), (14.4, 2.26, 0, 0.55),
    ):
        ridge = sd_capsule(ax, y, h, width, cy - 0.6, cz - 0.6, width, cy + 0.85, cz + radius, radius, 0.33)
        col = put(col, ridge <= 0, _skin(ridge))
    return col


def _legs(p, x, y, z, col):
    for side in (-1, 1):
        for end in (-1, 1):
            # Diagonally opposite feet lift together. Recoil pulls the
            # elbows up with the chest while the back feet stay planted.
            front = end < 0
            phase = side * end
            lift = max(phase * p.step, 0) + (max(0, p.rise - 1.1) if front else 0)
            stride = phase * p.stride
            root = -4.25 if front else 5.52
            hip = (3.85 + side * p.sway * -end, root, 4.4 + (p.rise if front else 0))
            elbow = (6.28, root - end * 1.32 + stride * 0.45, 2.88 + lift)
            foot = (6.22, root + end * 0.85 + stride, 1 + lift)
            leg = smin(sd_capsule(side*x, y, z, *hip, *elbow, 1.87, 1.55),
                       sd_capsule(side*x, y, z, *elbow, *foot, 1.48, 1.22), 0.45)
            for toe in (-1, 0, 1):
                tip = (6.5 + toe * 1.1, foot[1] - 1.95 + abs(toe) * 0.52, 0.45 + lift)
                digit = sd_capsule(side*x, y, z, *foot, *tip, 0.81, 0.49)
                leg = np.minimum(leg, digit)
            col = put(col, leg <= 0, _skin(leg))
    return col


def _rotate(y, z, angle):
    c, s = cos(radians(angle)), sin(radians(angle))
    return c*y - s*z, s*y + c*z


def _jaw(x, y, z, upper, open_mouth, col):
    # Jaw-local origin is the hinge. Taper toward the nostrils while
    # keeping a broad, blunt end. Both tooth rows move with their jaws.
    ax = np.abs(x)
    w = ax + np.clip(-y - 1.5, 0, 6) * 0.17
    if upper:
        jaw = sd_round_box(w, y, z, 0, -4.1, 1.48, 4.04, 4.58, 1.33, 1.03)
        nose = sd_ellipsoid(x, y, z, 0, -7.52, 1.6, 3.1, 1.62, 1.65)
        jaw = smin(jaw, nose, 0.55)
        lip = z < 0.54
    else:
        jaw = sd_round_box(w, y, z, 0, -4.04, -1.02, 3.85, 4.44, 1.1, 0.98)
        lip = z > -0.28
    color = _skin(jaw)
    if open_mouth:
        color = np.where(lip & (w < 3.3), P["RED_SH"], color)
        if not upper:
            tongue = sd_ellipsoid(x, y, z, 0, -4.1, 0.14, 2.05, 3.28, 0.46)
            col = put(col, tongue <= 0, shade(tongue, (P["RED_HI"], P["RED_MID"], P["RED_SH"], P["RED_DEEP"])))
    else:
        color = np.where(lip, P["PIC_DEEP"], color)
    col = put(col, jaw <= 0, color)
    if upper:
        nostril = sd_ellipsoid(ax, y, z, 1.66, -8.36, 2.63, 0.61, 0.69, 0.65)
        col = put(col, (nostril <= 0) & (jaw <= 0), P["HAIR_BASE"])
        teeth = ((3.83, -3.2), (3.54, -5.7), (2.42, -8.1))
    else:
        teeth = ((3.62, -4.55), (2.91, -6.94))
    sign = 1 if upper else -1
    for tx, ty in teeth:
        d = sd_capsule(ax, y, z, tx, ty, sign * 0.69, tx, ty, -sign * 0.68, 0.53, 0.26)
        col = put(col, d <= 0, shade(d, (P["WHITE_HI"], P["NG_1"], P["NG_2"], P["NG_4"])))
    return col


def _head(p, x, y, z, col):
    # The recoil rotates the entire snout. The bite opens at the hinge
    # with most travel in the upper jaw, as in the profile drawing.
    x = x - p.sway
    y, z = _rotate(y + 4.6 + p.reach, z - 4.7 - p.rise, p.pitch)
    y = y + 2.35
    ly, lz = _rotate(y, z, -0.17 * p.gape)
    uy, uz = _rotate(y, z, 0.83 * p.gape)
    ax = np.abs(x)
    skull = sd_ellipsoid(x, uy, uz, 0, 0.36, 1.68, 5.13, 4, 3.64)
    cheek = sd_ellipsoid(ax, y, z, 3.15, 0.68, 0.32, 2.3, 3.3, 2.55)
    head = smin(skull, cheek, 0.65)
    col = put(col, head <= 0, _skin(head))
    if p.gape:
        throat = sd_ellipsoid(x, y, z, 0, -2.35, 0.96, 3.05, 1.53, 2.16)
        col = put(col, throat <= 0, P["RED_DEEP"])
    col = _jaw(x, ly, lz, False, p.gape, col)
    col = _jaw(x, uy, uz, True, p.gape, col)

    # Recessed red eyes under a sloping green brow, visible from the sides.
    orbit = sd_ellipsoid(ax, uy, uz, 2.62, -1.34, 3.65, 1.91, 2.08, 2.01)
    color = _skin(orbit)
    face = (ax - 2.62) * 0.4 - (uy + 1.34) * 0.92
    u = (ax - 2.62) * 0.92 + (uy + 1.34) * 0.4
    v = uz - 4.49 - 0.4 * u
    socket = (face > 0.32) & (np.abs(u) < 1.52) & (v < 1.03) & (v > -1.14)
    if p.blink:
        color = np.where(socket & (np.abs(v) < 0.29), P["PIC_DEEP"], color)
    else:
        color = np.where(socket, P["PIC_DEEP"], color)
        eye = socket & (np.abs(u) < 1.16) & (v > -0.87) & (v < 0.82)
        color = np.where(eye, P["EYE_GLOW_RED"], color)
        color = np.where(eye & (u < -0.45), P["HAIR_DEEP"], color)
        color = np.where(eye & (u > 0.3) & (v > 0.22), P["PINK_MID"], color)
    col = put(col, orbit <= 0, color)
    brow = sd_capsule(ax, uy, uz, 1.35, -2.57, 4.93, 3.65, -2.05, 5.41, 0.59, 0.46)
    col = put(col, brow <= 0, _skin(brow))
    if p.flinch:
        for i in (-1, 0, 1):
            tip = (-5.3, -9.85 + abs(i) * 0.65, 2.15 + i * 1.55)
            start = (-6, tip[1] - 0.84, tip[2] + i * 0.47)
            tick = sd_capsule(x, y, z, *start, *tip, 0.52, 0.42)
            col = put(col, tick <= 0, P["WHITE_HI"])
    return col


def build_alligator(pose_name, z, y, x):
    pose = POSES[pose_name]
    col = _body(pose, x, y, z)
    col = _legs(pose, x, y, z, col)
    return clean_isolated(_head(pose, x, y, z, col))
