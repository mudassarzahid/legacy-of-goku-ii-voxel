"""Horned T. rex (CharacterDefs 122-124, 64x64 sprites at 1 unit = 1 GBA px).

Head parts are authored in idle pose and rotated about NECK for roar and attack frames.
"""
from dataclasses import dataclass, replace
from functools import lru_cache
from math import cos, radians, sin

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import (
    clean_isolated,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    smin,
)

# The orbit light keeps about three quarters of a colour, so each tone sits that much above the sprite's.
HIDE = ramp("BROWN_HI", "AMBER_SH", "BROWN_MID", "BROWN_SH")
HI, MID, SH, DEEP = HIDE
COATS = {
    "trex": HIDE,
    "trex_grey": ramp("NG_3", "NG_4", "NG_5", "DARK_DEEP"),
    "trex_blue": ramp("GEM_BLUE", "AZURE_MID", "AZURE_SH", "CB_SH"),
}
CLAW = ramp("WHITE_HI", "WHITE_HI", "NG_2", "NG_3")
TONGUE = ramp("BANDANA_SH", "BANDANA_SH", "BANDANA_DEEP", "RED_SH")
LIGHT = (0, -0.25, 0.97)
NECK = (0, -0.5, 31.2)
SHAPE = (140, 156, 144)

# Hands as (elbow, wrist, claw direction), x measured outward from the spine.
PLANTED = ((11.8, -5, 12.5), (8, -7.6, 4.3), (0, -3.2, -2.6))
TUCKED = ((14.2, -5.5, 14), (9.6, -16, 12.5), (0, -4.1, -2.4))
FLUNG = ((14.8, -6.5, 17.5), (10.4, -16.5, 18), (0, -4.6, 0.6))


@dataclass(frozen=True)
class Pose:
    head: tuple = (-6, 0, 0)     # pitch, yaw, roll
    move: tuple = (0, 0)         # head travel along y and z
    gape: float = 0
    rise: float = 0
    swell: float = 0
    tail: float = -29            # x of the tip; it lies to the animal's right in idle
    feet: tuple = ((0, 0), (0, 0))  # right (-x) then left: travel forward, lift
    arms: tuple = (TUCKED, TUCKED)
    blink: bool = False
    ticks: tuple = ()


def _swap(p):
    """The same instant on the other foot."""
    pitch, yaw, roll = p.head
    return replace(p, head=(pitch, -yaw, -roll), tail=-p.tail, feet=p.feet[::-1], arms=p.arms[::-1])


def _hand(arm, dy, dz):
    return arm[0], (arm[1][0], arm[1][1] + dy, arm[1][2] + dz), arm[2]


STEP = Pose(head=(-7, 5, -2), rise=-1.6, tail=-27, feet=((8, 0), (-7, 0)), arms=(_hand(TUCKED, 1.4, -0.6), _hand(TUCKED, -1.4, 0.4)))
PASS = Pose(rise=1.2, tail=-14, feet=((5, 0), (-9, 4.5)), head=(-4, 2, 1))
SHUT = Pose(blink=True, rise=0.6)
# Three ticks fly off the blow, then shrink to dots. Each entry is a segment.
SPARK_S = (((-17, -20, 55), (-17, -20, 57.6)), ((-22.6, -20, 54.6), (-20.5, -20, 52.4)), ((-24, -20, 49), (-21.5, -20, 49)))
DOTS_S = tuple((p, p) for p in ((-17.5, -20, 59), (-22.5, -20, 57), (-23.5, -20, 52)))
SPARK_N = tuple(tuple((-x, 12, z) for x, _, z in s) for s in SPARK_S)
DOTS_N = tuple(tuple((-x, 12, z) for x, _, z in s) for s in DOTS_S)
SPARK_W = (((0, -32.5, 42), (0, -31, 40)), ((0, -34, 36.2), (0, -31.6, 36.2)))
DOTS_W = tuple((p, p) for p in ((0, -33.5, 43.5), (0, -34.5, 38.5)))

THROWN = replace(SHUT, head=(-45, 0, 5), gape=4, rise=1.8, tail=-17, arms=(FLUNG, FLUNG), feet=((-6, 4.5), (3, 0)))
ROAR = replace(PASS, head=(-45, 0, 0), gape=54, rise=1.8, arms=(FLUNG, FLUNG))
LUNGE = replace(_swap(STEP), head=(-6, 0, 0), move=(-1, -7.5), rise=-2.6)
POSES = {
    "idle_0": Pose(arms=(PLANTED, PLANTED)),
    # Breathing in, it cocks its head and the tail heaves behind it.
    "idle_1": Pose(head=(-6, 4, -2), arms=(PLANTED, PLANTED), swell=0.8, blink=True),
    "walk_0": STEP,
    "walk_1": PASS,
    "walk_2": _swap(STEP),
    "walk_3": _swap(PASS),
    "hurt_0": replace(SHUT, ticks=SPARK_S),
    "hurt_1": replace(THROWN, ticks=DOTS_S),
    "hurt_2": replace(SHUT, head=(-10, 0, 0), tail=-22),
    "hurt_north_0": replace(SHUT, rise=-1.6, move=(0, -1.5), ticks=SPARK_N),
    "hurt_north_1": replace(_swap(THROWN), tail=-17, ticks=DOTS_N),
    "hurt_north_2": replace(STEP, head=(-7, 0, 0), rise=0, blink=True),
    "hurt_north_3": replace(PASS, tail=-20, blink=True),
    "hurt_side_0": replace(SHUT, ticks=SPARK_W),
    "hurt_west_1": replace(THROWN, ticks=DOTS_W),
    "hurt_east_1": replace(_swap(THROWN), tail=-17, ticks=DOTS_W),
    "roar_0": Pose(head=(-15, 0, 0), gape=22, rise=0.6),
    "roar_1": ROAR,
    "roar_2": replace(LUNGE, head=(-34, 0, 0), move=(-3, -10), gape=54),
    "roar_3": replace(_swap(PASS), head=(-13, 0, 0), move=(-2, -10), rise=-2.4),
    "roar_side_2": LUNGE,
    "roar_side_3": replace(_swap(PASS), head=(-2, 0, 0), tail=20),
    "roar_west_1": _swap(ROAR),
    "roar_west_2": _swap(LUNGE),
    "roar_west_3": replace(PASS, head=(-2, 0, 0), tail=-20),
}

# West draws the opposite foot leading, so it plays the other half of the cycle.
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    1: (("walk_0", "walk_1", "walk_2", "walk_3"),) * 2
       + (("walk_2", "walk_3", "walk_0", "walk_1"), ("walk_0", "walk_1", "walk_2", "walk_3")),
    2: (("hurt_0", "hurt_1", "hurt_2", "idle_0"),
        ("hurt_north_0", "hurt_north_1", "hurt_north_2", "hurt_north_3"),
        ("hurt_side_0", "hurt_west_1", "hurt_2", "idle_1"),
        ("hurt_side_0", "hurt_east_1", "hurt_2", "idle_1")),
    # From the front the lunge still gapes and the head stays down for the last
    # frame. The other views show it snapped shut, then lifted again.
    6: (("roar_0", "roar_1", "roar_2", "roar_3"),
        ("roar_0", "roar_1", "roar_side_2", "roar_side_3"),
        ("roar_0", "roar_west_1", "roar_west_2", "roar_west_3"),
        ("roar_0", "roar_1", "roar_side_2", "roar_side_3")),
}


def _skin(d, curve=0.5):
    return shade(d, HIDE, t=(0.93, -0.45, -0.9), light=LIGHT, curv_k=curve)


def _layer(col, d, colour=None, edge=0.9):
    """Paint a muscle over the hide, with the sprite's dark contour around it."""
    if edge:
        np.copyto(col, DEEP, where=(d <= edge) & (d > 0) & (col != 0))
    np.copyto(col, _skin(d) if colour is None else colour, where=d <= 0, casting="unsafe")


def _claw(model, a, b, r=0.95):
    model.bar(a, b, r, CLAW, 0.4)


def _body(model, p):
    col, x, y, z = model.region((0, 0, 36), (34, 38, 36))
    h = z - p.rise * np.clip(z / 20, 0, 1)
    s = p.swell
    hump = sd_ellipsoid(x, y, h, 0, 7.5, 27, 18.3 + s, 18.6 + s, 20.6)
    rump = sd_ellipsoid(x, y, h, 0, 13, 18, 17, 14.2, 13)
    chest = sd_ellipsoid(x, y, h, 0, -1, 23, 14.5 + s, 9.5 + s, 14)
    trunk = smin(smin(hump, rump, 2), chest, 2.5)
    turn_x = p.tail * 0.14
    drop = ((0, 19, 18), (0, 28, 13), (turn_x, 25.5, 5.2)), (9.5, 7.8, 5.6)
    sweep = ((turn_x, 25.5, 5.2), (p.tail * 0.4, 27.5 - 3 * s, 1.5 + 4 * s), (p.tail, 20.5, 1.4)), (5.6, 3.9, 0.7)
    tail = np.minimum(*(sd_bezier_spike(x, y, z, *points, *radii, steps=12) for points, radii in (drop, sweep)))
    d = smin(trunk, np.maximum(tail, -z), 2.2)
    ax = np.abs(x)
    colour = _skin(d)
    # One serrated keel from the shoulders to the tail root, between two dark lines.
    turn = np.degrees(np.arctan2(h - 20, y - 5))
    along = (turn > -12) & (turn < 125)
    colour = np.where(along & (ax < 2.7), DEEP, colour)
    np.copyto(col, colour, where=d <= 0, casting="unsafe")
    crown = 0.75 + 1.5 * ((turn / 9.5) % 1)
    keel = (d <= crown) & (d > -1.6) & along & (ax < 1.5 - 0.35 * np.clip(d, 0, 2))
    np.copyto(col, np.where(d > crown - 0.8, HI, MID), where=keel, casting="unsafe")
    for (points, radii), ts in ((drop, (0.45, 0.63, 0.81, 0.99)), (sweep, (0.14, 0.28, 0.42, 0.56, 0.7, 0.84))):
        for t in ts:
            mix = (1 - t)**2, 2 * t * (1 - t), t * t
            px, py, pz = (sum(k * q[i] for k, q in zip(mix, points, strict=True)) for i in range(3))
            r = sum(k * q for k, q in zip(mix, radii, strict=True))
            back = 0.85 - 0.45 * t if points is drop[0] else 0.4 * (1 - t)
            size = 0.65 + 0.11 * r
            model.oval((px, py + r * back, pz + r * np.sqrt(1 - back**2)), (size, 1.4 * size, 1.4 * size), (HI, HI, SH, DEEP))


def _legs(model, p):
    for side, (step, lift) in zip((-1, 1), p.feet, strict=True):
        hip = (19.7 * side, 9.5 - 0.35 * step, 18 + p.rise * 0.8 + 0.2 * lift)
        col, x, y, z = model.region(hip, (10, 13, 16))
        thigh = smin(sd_ellipsoid(x, y, z, *hip, 7.6, 9, 10.5),
                     sd_ellipsoid(x, y, z, 16 * side, hip[1], hip[2] + 6, 6.5, 8.2, 8.5), 2)
        ankle = (21.5 * side, 9 - step, 4.4 + lift)
        knee = (21 * side, 2.5 - 0.7 * step, 11 + p.rise * 0.5 + 0.7 * lift)
        shin = sd_capsule(x, y, z, *knee, *ankle, 5.4, 4)
        _layer(col, smin(thigh, shin, 1.8))
        # A lifted foot hangs from the ankle with its toes pointing at the ground.
        droop = min(lift / 6, 0.75)
        ball = (22.3 * side, ankle[1] - 4.5 * (1 - droop) - 0.6, ankle[2] - 1.6 - 1.6 * droop)
        col, x, y, z = model.region(ball, (11, 13, 9))
        foot = sd_capsule(x, y, z, *ankle, *ball, 4, 3)
        tips = []
        for spread, reach in ((-6, 5), (0.7, 6.8), (6.6, 4.8)):
            toe = (ball[0] + spread * side, ball[1] - reach * (1 - 0.8 * droop), 1.5 + (ball[2] - 2.6) * (1 - 0.72 * droop))
            foot = smin(foot, sd_capsule(x, y, z, *ball, *toe, 2.4, 1.6), 0.4)
            tips.append(toe)
        _layer(col, np.maximum(foot, -z))
        for toe in tips:
            end = (toe[0] + 0.12 * (toe[0] - ball[0]), toe[1] - 2.6 * (1 - 0.7 * droop), max(toe[2] - 0.6 - droop, 0.6))
            _claw(model, (toe[0], toe[1] - 0.6, toe[2]), end)


def _arms(model, p):
    for side, (elbow, wrist, reach) in zip((-1, 1), p.arms, strict=True):
        lift = p.rise if wrist[2] > 6 else 0
        elbow = (elbow[0] * side, elbow[1], elbow[2] + lift)
        wrist = (wrist[0] * side, wrist[1], wrist[2] + lift)
        top = (13.2 * side, -2.5, 26 + p.rise)
        col, x, y, z = model.region((11 * side, -9, 18), (12, 18, 19))
        upper = smin(sd_ellipsoid(x, y, z, *top, 5.4, 6.4, 8), sd_capsule(x, y, z, *top, *elbow, 4.7, 3.5), 1.5)
        arm = smin(upper, sd_capsule(x, y, z, *elbow, *wrist, 3.3, 2.5), 0.8)
        fingers = []
        for spread in (-3.4, 0, 3.4):
            curl = 0.75 if spread else 1
            tip = (wrist[0] + spread, wrist[1] + reach[1] * curl, wrist[2] + reach[2] * (1.1 - 0.1 * curl))
            arm = smin(arm, sd_capsule(x, y, z, *wrist, *tip, 1.8, 1.25), 0.35)
            fingers.append((spread, tip))
        _layer(col, np.maximum(arm, -z))
        for spread, (tx, ty, tz) in fingers:
            _claw(model, (tx, ty - 0.4, tz), (tx + 0.16 * spread, ty - 1.9, max(tz - 1.5, 0.55)), 0.9)


def _jaw_frame(y, z, gape):
    """Distance along the 35 degree mouth line from its corner, and height over it."""
    a = radians(35 + gape)
    dy, dz = y + 13, z - 26.5
    return -(dy * cos(a) + dz * sin(a)), dz * cos(a) - dy * sin(a)


def _mouth(col, x, y, z, p):
    ax = np.abs(x)
    white = P["WHITE_HI"], P["NG_2"], P["NG_3"]
    s, t = _jaw_frame(y, z, p.gape)
    parted = p.gape > 10
    fall = np.clip(s - 4, 0, 14)
    w = ax + 0.1 * fall
    lower = sd_round_box(w, s, t * (1 + 0.055 * fall), 0, 7.4, -3, 8.1, 11.3, 3.4, 2.6)
    colour = _skin(lower)
    if parted:
        gum = (t > -1.1) & (w < 6.3)
        colour = np.where(gum, P["RED_SH"], colour)
    _layer(col, lower, colour)
    if parted:
        tongue = sd_ellipsoid(x, s, t, 0, 7.4, -0.2, 4.3, 7, 1.5)
        _layer(col, tongue, np.where(ax < 0.5, P["RED_SH"], shade(tongue, TONGUE, light=LIGHT)), edge=0)
    # The lower canines stand proud of the lip, the rest shrink towards the corner.
    for tx, ts, r, tall in ((1.3, 18.2, 1.25, 1.9), (3.8, 17.8, 1.2, 1.9), (6.4, 16.2, 1.4, 3.7),
                            (6.9, 12, 0.85, 1.5), (7.4, 9, 0.8, 1.3), (7.9, 6, 0.75, 1.1)):
        d = sd_capsule(ax, s, t, tx, ts, -0.6, tx, ts + 0.3, tall * (0.65 if parted else 0.4 if p.gape else 1), r, 0.35)
        _layer(col, d, np.where(t > 0.2, white[0 if ts > 12 else 1], white[1]), edge=0)
    if p.gape > 25:
        a = radians(p.gape / 2)
        u, v = s * cos(a) - t * sin(a), s * sin(a) + t * cos(a)
        throat = sd_ellipsoid(x, u, v, 0, 2.6, 0.4, 6.3, 4.6, 6)
        _layer(col, throat, np.where(ax < 0.9, P["BANDANA_DEEP"], P["HAIR_DEEP"]), edge=0)

    s, t = _jaw_frame(y, z, 0)
    fall = np.clip(s - 4, 0, 14)
    w = ax + 0.11 * fall
    upper = sd_round_box(w, s, t * (1 + 0.075 * fall), 0, 7.4, 5.2, 8.3, 10.6, 5.6, 4)
    colour = _skin(upper)
    colour = np.where((t < 0.7) & (w < 7), P["BANDANA_DEEP"], colour) if parted else colour
    nostril = (np.abs(ax - 4.4) < 2) & (s > 11.5) & (np.abs(t - 4.4 - 0.35 * (ax - 3.9)) < 0.75)
    bridge = (ax < 0.55) & (s > 5) & (s < 14.5) & (t > 6)
    _layer(col, upper, np.where(nostril | bridge, DEEP, colour))
    for tx, ts, r in ((1.1, 15.6, 0.8), (3.2, 15.4, 0.8), (5.3, 14.6, 0.9), (6.9, 11.8, 0.75), (7.3, 9.1, 0.7), (7.6, 6.6, 0.65)):
        d = sd_capsule(ax, s, t, tx, ts, 0.9, tx, ts, -1.1 if parted else -0.5, r, 0.4)
        _layer(col, d, white[0 if ts > 12 else 2], edge=0)


def _crest(col, x, y, z):
    # A flat blade: upright leading edge, blunt tip, long slope down to the nape.
    ring = ((-23.5, 36), (-22.8, 55.5), (-20.6, 58.4), (-17.6, 58), (-15.8, 55), (-8, 42), (-9, 35))
    d = np.abs(x) - 1.9
    edge = np.full_like(d + y + z, -99)
    for (y0, z0), (y1, z1) in zip(ring, ring[1:] + ring[:1], strict=True):
        n = np.hypot(y1 - y0, z1 - z0)
        edge = np.maximum(edge, ((y - y0) * (z0 - z1) + (z - z0) * (y1 - y0)) / n)
    d = np.maximum(np.maximum(d, edge), (np.abs(x) + edge) * 0.7 - 0.6)
    colour = np.where(edge > -1.3, DEEP, np.where((y < -20.3) | (np.abs(x) < 1), HI, np.where(y < -17, SH, MID)))
    _layer(col, d, np.where((np.abs(x) < 1) & (edge > -1.3), HI, colour))


def _horn(col, x, y, z, base, tip, r):
    d = sd_capsule(x, y, z, *base, *tip, r, 0.75)
    along = sum((g - a) * (b - a) for g, a, b in zip((x, y, z), base, tip, strict=True))
    along = along / sum((b - a)**2 for a, b in zip(base, tip, strict=True))
    _layer(col, d, np.where(along > 0.93, DEEP, shade(d, (HI, MID, SH, DEEP), t=(0.6, -0.4, -0.9), light=LIGHT)))


def _head(model, p):
    pivot = (0, NECK[1] + p.move[0], NECK[2] + p.move[1] + p.rise)
    centre = tuple(a + b for a, b in zip(pivot, _fwd_rotate((0, -14, 4), p.head), strict=True))
    col, x, y, z = model.region(centre, (25, 27, 30))
    x, y, z = _inv_transform(x, y, z, pivot, p.head, NECK)
    ax = np.abs(x)
    neck = sd_capsule(x, y, z, 0, 0, 31, 0, -10, 32, 12, 9.6)
    _layer(col, neck, edge=0)
    _mouth(col, x, y, z, p)
    skull = sd_ellipsoid(x, y, z, 0, -13, 33.5, 9.8, 9.6, 8.3)
    cheek = sd_ellipsoid(ax, y, z, 6, -10.5, 28.5, 4.4, 6.6, 6.6)
    _layer(col, smin(skull, cheek, 1.6), edge=0.7)

    # One red slit per side, bent around the corner between brow and temple.
    orbit = sd_ellipsoid(ax, y, z, 5, -18.8, 32.8, 3.8, 3.9, 3.4)
    u = 0.8 * (ax - 5.3) + 0.6 * (y + 21.6)
    v = z - 32.9 - 0.45 * u
    socket = (np.abs(u) < 2.9) & (np.abs(v) < (0.55 if p.blink else 1.9))
    colour = np.where(socket, DEEP, _skin(orbit))
    if not p.blink:
        eye = (np.abs(u) < 2) & (np.abs(v) < 1.35)
        colour = np.where(eye, np.where(np.abs(v) < 0.5, P["BANDANA_HI"], P["EYE_GLOW_RED"]), colour)
        colour = np.where(eye & (u < -1) & (v < 0.2), P["HAIR_DEEP"], colour)
    _layer(col, orbit, colour, edge=0)
    # The bridge hides the far eye once the head is thrown back.
    _layer(col, sd_ellipsoid(x, y, z, 0, -21, 35, 3, 4, 3.6), edge=0)
    brow = sd_capsule(ax, y, z, 1.4, -21.4, 35, 8.4, -17, 38, 1.5, 1.35)
    _layer(col, brow, edge=0)
    _crest(col, x, y, z)
    _horn(col, x, y, z, (0, -22, 40), (0, -29.3, 46), 1.8)
    _horn(col, ax, y, z, (6.8, -10, 38), (15, 0.5, 52.5), 2.5)
    _horn(col, ax, y, z, (9.5, -8, 31.5), (20, 3, 37.5), 2.6)


@lru_cache(maxsize=None)
def _sculpt(pose_name):
    p = POSES[pose_name]
    model = Volume(SHAPE)
    _body(model, p)
    _legs(model, p)
    _head(model, p)
    _arms(model, p)
    for a, b in p.ticks:
        model.bar(a, b, 0.62, P["WHITE_HI"])
    return clean_isolated(model.col)


def build(char_name, pose_name):
    table = np.arange(256, dtype=np.uint8)
    table[list(HIDE)] = COATS[char_name]
    return table[_sculpt(pose_name)]
