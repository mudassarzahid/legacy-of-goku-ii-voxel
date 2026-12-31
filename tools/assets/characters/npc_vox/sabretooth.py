"""Sabretooths, CharacterDefs 108–110. The three coats share all drawings."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.spots import spots
from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin


COATS = {
    "sabretooth": ramp("HAT_HI", "HAT_MID", "HAT_SH", "TAN_MID", "OCHRE_SH"),
    "sabretooth_silver": ramp("NG_2", "BOAR_GREY", "NG_3", "NG_4", "NG_5"),
    "sabretooth_red": ramp("BANDANA_HI", "BANDANA_MID", "EYE_GLOW_RED", "BANDANA_SH", "BANDANA_DEEP"),
}
IVORY = ramp("WHITE_HI", "WHITE_HI", "NG_1", "BOAR_GREY")
INK = P["EYE_PUPIL"]


@dataclass(frozen=True)
class Pose:
    # Sagittal landmarks (y, z) and head pitch. Paw targets are
    # (y, sole height, pitch), right then left for each pair.
    head: tuple = (-8, 11.65, -7)
    shoulder: tuple = (-2.7, 11.7)
    hip: tuple = (7.2, 8.3)
    front: tuple = ((-8.8, 0, 0), (-3.9, 0, 0))
    rear: tuple = ((3.4, 0, 0), (9.6, 0, 0))
    tail: str = "hook"
    shut: bool = False
    gape: float = 0
    ticks: tuple = ()


# Both hooks share the outer bend. Move the free end, keeping the
# orbit's centre and framing steady. North draws the curl by the hocks.
TAILS = {
    "hook": ((0, 12, 11), (-1, 14.7, 14), (-2, 14.8, 18), (-1, 13, 18.8),
             (1, 10.6, 19.55), (2, 8.5, 18.35), (2.7, 7.4, 16.4)),
    "wave": ((0, 12, 11), (-1, 14.7, 14), (-2, 14.8, 18), (-3.8, 13, 18.8),
             (-5.5, 11, 17.9), (-5.5, 10, 19.0), (-3.2, 10, 20.0)),
    "low": ((0, 12, 8), (-2, 14.5, 6), (-3, 14.7, 4), (-4, 14.45, 3.15), (-4.2, 13, 3.8), (-2.3, 13, 5.2)),
    "low_out": ((0, 12, 8), (-2, 14.5, 6), (-3, 14.7, 4), (-4, 14.45, 3.15), (-5.6, 12.6, 2.6), (-7.3, 12, 4.1)),
    "loop": ((0, 11, 13), (1, 14, 14), (2, 14, 17), (1, 11.6, 18.5), (-2, 9.5, 18.5), (-4, 10.1, 16.8)),
    "whip": ((0, 12, 12), (1, 15, 15), (3, 15, 19), (4, 12, 22), (3, 9, 22), (1, 8, 20)),
    "high": ((0, 12, 12), (0, 15.6, 16), (-1, 16, 20), (-3, 15, 22), (-4.8, 13, 23.8), (-1.6, 11, 24.9)),
    "trail": ((0, 12, 12), (0, 15.6, 15), (1, 16, 19), (0, 15, 20.5), (-3, 12, 22.2), (-5, 11, 19.8)),
    "strike": ((0, 12, 11), (0, 15.4, 15), (-1, 16, 20), (-3, 14, 23), (-5, 13, 26), (-3, 14, 29)),
    "tuck": ((0, 12, 8), (-3, 13.2, 6), (-5, 14, 7), (-5, 14, 10), (-3, 13, 12), (-1, 12, 13)),
    "drop": ((0, 12, 8), (-2, 14, 5), (-4, 14, 4), (-4, 13, 2.6), (-2, 12, 2.4), (0, 13, 2.7)),
    "sweep": ((0, 12, 10), (-2, 14, 7), (-5, 14, 5), (-6, 13, 6), (-5, 13, 8), (-3, 12, 8.5)),
}


def _mirror(p):
    return replace(p, front=p.front[::-1], rear=p.rear[::-1])


STAND = Pose(front=((-6, 0, 0),)*2)
BACK = Pose(shoulder=(-2.7, 13.3), head=(-8, 13.7, -7), tail="low")
BOUND = (
    Pose(head=(-8.4, 11, -9), shoulder=(-3.3, 11.1), hip=(6.3, 11.5), tail="loop",
         front=((-8, 0, 0), (-3.8, 0, 0)), rear=((5.4, 2.2, 36), (12.7, 5.9, 113))),
    Pose(head=(-7.6, 10.6, -6), shoulder=(-2.4, 10.5), hip=(5.4, 8.7), tail="whip",
         front=((-6, 1.8, 39), (-2.4, 2, 66)), rear=((1, 0, 0), (4.7, 0, 0))),
    Pose(head=(-8.4, 15.6, -8), shoulder=(-3.3, 14.8), hip=(7.1, 11.2), tail="high",
         front=((-7.3, 4.8, 45), (-11.6, 4.1, 17)), rear=((3.9, 2.6, 20), (10.4, 2.2, 51))),
    Pose(head=(-8.6, 12.5, -8), shoulder=(-3.6, 12.1), hip=(7.8, 10.1), tail="trail",
         front=((-10.3, 1.3, 20), (-6.6, 0, 0)), rear=((4.1, 1.3, 21), (11.5, 0, 0))),
)
FLINCH = Pose(head=(-7, 11.2, -6), shut=True, gape=9, ticks=("side", 0))
REAR = Pose(head=(-4.7, 21, -22), shoulder=(-0.6, 15.9), hip=(7.5, 9), shut=True,
            front=((-3.9, 6.9, 70), (-4.7, 6.2, 78)), rear=((3.3, 1.5, 35), (9.5, 0, 0)), ticks=("side", 1))
DIP = Pose(head=(-8.7, 9.1, 3), shoulder=(-3.2, 10), hip=(7.2, 8.5), tail="trail", shut=True,
           front=((-5, 0, 0), (-5.8, 0, 0)), rear=((3.6, 0, 0), (12.2, 0, 0)))
POUNCE = (
    Pose(head=(-7.7, 10.6, -4), shoulder=(-3, 9.7), hip=(6.7, 7.8), gape=13,
         front=((-7, 0, 0), (-5.8, 0, 0)), rear=((4, 0, 0), (8.5, 0, 0))),
    Pose(head=(-8.6, 18.9, -23), shoulder=(-3.5, 14.9), hip=(7.8, 9.4), tail="strike", gape=47,
         front=((-10.3, 5.4, 56), (-7.8, 4.5, 70)), rear=((5.8, 1.8, 44), (12.6, 0, 0))),
    Pose(head=(-9.6, 10, 0), shoulder=(-4.7, 10.1), hip=(7.4, 9.8), tail="high", shut=True,
         front=((-14, 0, 0), (-10.7, 0, 0)), rear=((7.6, 1.8, 55), (15.6, 1.3, 104))),
    Pose(head=(-8.3, 11.3, -6), shoulder=(-3.4, 11), hip=(7.2, 10), tail="trail",
         front=((-11.4, 0, 0), (-7.5, 0, 0)), rear=((5, 1.7, 42), (12.5, 1.2, 95))),
)


POSES = {}


def _sequence(stem, frames):
    names = tuple(f"{stem}_{i}" for i in range(len(frames)))
    POSES.update(zip(names, frames, strict=True))
    return names


def _profiles(stem, frames):
    return _sequence(stem, frames), _sequence(stem+"_east", [_mirror(p) for p in frames])


IDLE = _sequence("idle", (STAND, replace(STAND, tail="wave")))
IDLE_N = _sequence("idle_back", (BACK, replace(BACK, tail="low_out")))
IDLE_W, IDLE_E = _profiles("idle_side", (Pose(), Pose(tail="wave")))
WALK, WALK_E = _profiles("walk", BOUND)
WALK_N = _sequence("walk_back", [replace(p, tail=t) for p, t in zip(BOUND, ("drop", "tuck", "sweep", "low_out"), strict=True)])
HURT, HURT_E = _profiles("hurt", (FLINCH, REAR, DIP))
HURT_S = _sequence("hurt_front", (
    replace(STAND, head=(-7.6, 10.5, 11), tail="wave", shut=True, ticks=("south", 0)),
    replace(REAR, head=(-6.5, 17.8, -20), tail="strike", gape=31, ticks=("south", 1)),
    replace(DIP, front=((-6.7, 0, 0),)*2),
))
HURT_N = _sequence("hurt_back", (
    replace(FLINCH, tail="low", ticks=("north", 0)),
    replace(REAR, tail="low_out", ticks=("north", 1)),
    replace(DIP, tail="tuck", rear=((4.1, 3.5, 39), (8, 0, 0))),
))
LEAP, LEAP_E = _profiles("lunge", POUNCE)
LEAP_S = _sequence("lunge_front", (
    replace(POUNCE[0], tail="high", head=(-8, 12.4, -11), gape=21),
    replace(POUNCE[1], head=(-8, 17.1, -24), front=((-10.5, 6, 37),)*2),
    replace(POUNCE[2], head=(-8.6, 10, 9), front=((-7, 0, 0),)*2),
))
LEAP_N = _sequence("lunge_back", (
    replace(POUNCE[0], tail="low"),
    replace(POUNCE[1], tail="low_out", head=(-8.6, 17, -15), rear=((6.5, 1.2, 38), (11.6, 0, 0))),
    replace(POUNCE[2], tail="drop", rear=((7.1, 4, 59), (10.8, 4, 74))),
    replace(POUNCE[3], tail="tuck", rear=((3.9, 3.6, 48), (7.5, 3.1, 64))),
))

# The last recoil drawing returns to standing in profile, but straight
# on it matches the last stride, also used to finish the south pounce.
ANIMATIONS = {}
DIRECTIONS = {
    0: (IDLE, IDLE_N, IDLE_W, IDLE_E),
    1: (WALK, WALK_N, WALK, WALK_E),
    2: (HURT_S+WALK[3:], HURT_N+WALK_N[3:], HURT+IDLE_W[:1], HURT_E+IDLE_E[:1]),
    6: (LEAP_S+WALK[3:], LEAP_N, LEAP, LEAP_E),
}


def _tone(d, colors):
    return shade(d, colors, light=(0, -0.24, 0.97), t=(0.56, -0.38, -0.76))


class Cat(Volume):
    def __init__(self, coat):
        super().__init__((72, 96, 48))
        self.fur = coat
        self.base = (coat[1], coat[1], coat[2], coat[3])
        self.light = coat[:4]

    @staticmethod
    def paint(col, d, material):
        Volume.paint(col, d, _tone(d, material) if isinstance(material, tuple) else material)


def _body(cat, p):
    col, x, y, z = cat.region((0, 0, 12), (9, 17, 15))
    sy, sz = p.shoulder
    hy, hz = p.hip
    t = np.clip((y-sy)/(hy-sy), 0, 1)
    h = z - (sz + t*(hz-sz))
    a = np.abs(x)
    chest = sd_ellipsoid(x, y, z, 0, sy, sz+0.9, 5.95, 5.6, 6.3)
    rib = sd_ellipsoid(x, y, h, 0, (sy+hy)/2, 1, 5.6, (hy-sy)/2+2, 5.2)
    rump = sd_ellipsoid(x, y, z, 0, hy, hz, 5.1, 4.65, 4.4)
    neck = sd_capsule(x, y, z, 0, sy, sz+0.5, 0, *p.head[:2], 5.1, 4.3)
    body = smin(smin(chest, neck, 1), smin(rib, rump, 1.6), 1.2)
    # The sprite scatters pale gold and brown tufts over the coat, never one solid saddle.
    # They sit in body coordinates, so they travel with the hide from pose to pose.
    tuft = spots(x, y - sy, h, 2.3, 1.05, 0.62, 3)
    shaded = spots(x, y - sy, h, 2.9, 1.1, 0.34, 8)
    patch = np.hypot((t-0.44)*2.5, (h-3.5+1.5*t)/2.6) + 0.11*np.sin(2*y+h)
    color = _tone(body, cat.base)
    color = np.where(shaded & (h < 3.2) & (a > 1.35), cat.fur[2], color)
    color = np.where((a > 1.35) & (patch < 1.06) & tuft, cat.fur[0], color)
    dapple = np.hypot((a-2.22)/1.94, (y-sy-3.1)/5.1)
    color = np.where((h > 4) & (dapple+0.13*np.cos(y*2) < 1) & tuft, cat.fur[0], color)
    cat.paint(col, body, color)


def _tail(cat, p):
    pts = ((0, p.hip[0]+2, p.hip[1]+1), *TAILS[p.tail])
    for i, (start, end) in enumerate(zip(pts, pts[1:], strict=False)):
        k = len(pts)-i-1
        radius, tip = {1: (1.3, 0.46), 2: (0.85, 1.3)}.get(k, (1.26 if not i else 0.84, 0.84))
        cat.bar(start, end, radius, cat.fur[2:]+(cat.fur[4],) if k <= 2 else cat.base, tip)


def _paw(cat, x0, foot):
    y0, lift, angle = foot
    center = (x0, y0, lift + (1.05 if angle == 0 else 1.9))
    col, x, y, z = cat.region(center, (3, 4, 4))
    u, v, h = _inv_transform(x, y, z, center, (angle, 0, 0), (0, 0, 0))
    pad = sd_ellipsoid(u, v, h, 0, 0.25, 0.28, 2.06, 2.1, 1.67)
    for toe in (-1, 0, 1):
        tx, ty = 1.38*toe, -1.35+0.46*abs(toe)
        digit = sd_ellipsoid(u, v, h, tx, ty, -0.16, 0.97, 1.32, 1.11)
        pad = smin(pad, digit, 0.24)
    cat.paint(col, pad, cat.base)
    for toe in (-1, 0, 1):
        nail = sd_ellipsoid(u, v, h, 1.45*toe, -2.37+0.5*abs(toe), -0.56, 0.44, 0.66, 0.55)
        cat.paint(col, nail, P["NG_6"])


def _legs(cat, p):
    for i, foot in enumerate(p.front + p.rear):
        front = i < 2
        side = 1 if i % 2 else -1
        y, lift, angle = foot
        x = side*(4.7 if front else 4.15)
        root, top = p.shoulder if front else p.hip
        attach = (side*3.65, root, top)
        lean = np.sin(np.radians(angle))
        ankle = (x, y+0.7-lean, lift+2+lean)
        if front:
            elbow = (x, 0.55*root+0.45*y+1.2+lean, 0.53*top+0.47*ankle[2]-lean)
            cat.oval(attach, (3.15, 3.95, 4.8), cat.light)
            cat.bar(attach, elbow, 2.93, cat.base, 2.14)
            cat.bar(elbow, ankle, 2.1, cat.base, 1.51)
        else:
            stretch = np.clip((y-root)/8, 0, 1)
            knee = (x, 0.65*root+0.35*y-1.6+stretch, top-2.45)
            hock = (x, y+1.6-3.1*stretch, lift+4.1)
            cat.bar(attach, knee, 3.2, cat.light, 2.62)
            cat.bar(knee, hock, 2.14, cat.base, 1.55)
            cat.bar(hock, ankle, 1.54, cat.base, 1.31)
        _paw(cat, x, foot)


def _head(cat, p):
    y0, z0, pitch = p.head
    center = (0, y0, z0)
    col, x, y, z = cat.region(center, (9, 11, 12))
    x, y, z = _inv_transform(x, y, z, center, (pitch, 0, 0), (0, 0, 0))
    a = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0, 0.78, 5.74, 4.56, 4.91)
    cheek = sd_ellipsoid(a, y, z, 4.31, -0.72, -1.24, 2.78, 3.58, 2.56)
    head = smin(skull, cheek, 0.6)
    bridge = sd_capsule(a, y, z, 0, -3.2, 1.14, 0, -5.54, -1.47, 2.39, 1.54)
    head = smin(head, bridge, 0.51)
    for height, width in ((-1, 7.86), (-2.72, 7.3)):
        tuft = sd_capsule(a, y, z, 4.9, -1, height, width, 0.4, height-0.55, 1.74, 0.28)
        head = smin(head, tuft, 0.39)
    color = _tone(head, cat.base)
    patch = np.hypot((a-5.01)/2.45, (z+0.97-0.18*y)/1.89)
    cat.paint(col, head, np.where((y < 0.5) & (patch < 0.72), cat.fur[0], color))

    ear = sd_ellipsoid(a, y, z, 5.24, 0.85, 4.55, 2.18, 1.52, 2.13)
    inside = sd_ellipsoid(a, y, z, 5.50, -0.36, 4.75, 1.44, 1.14, 1.41)
    ear = np.maximum(ear, -inside)
    cat.paint(col, ear, np.where(inside < 0.44, cat.fur[3], _tone(ear, cat.base)))
    _face(cat, col, a, y, z, p)


def _face(cat, col, a, y, z, p):
    # Tangent to the front corner so the same pupil reads at every yaw.
    eye = sd_ellipsoid(a, y, z, 2.04, -3.60, 1.08, 3.05, 2.14, 1.95)
    t = (a-3.46)*0.8+(y+5.18)*0.56
    lid = 2.04+0.47*t
    color = _tone(eye, cat.base)
    inner = (np.abs(t) < 1.39) & (z > 0) & (z < lid)
    if not p.shut:
        white = np.where(z > 1.42, P["NG_2"], P["EYE_WHITE"])
        color = np.where(inner, np.where(t < 0.08, INK, white), color)
    else:
        color = np.where((np.abs(t) < 1.52) & (np.abs(z-0.91-0.18*t) < 0.36), INK, color)
    color = np.where((np.abs(t) < 2.26) & (np.abs(z-lid-0.22) < 0.36), cat.fur[4], color)
    cat.paint(col, eye, color)

    # The upper canines stay with the skull while the chin drops.
    _, v, h = _inv_transform(a, y, z, (0, -1.5, -2.6), (p.gape, 0, 0), (0, -1.5, -2.6))
    chin = sd_ellipsoid(a, v, h, 0, -4.05, -3.87, 2.84, 2.74, 1.26)
    cat.paint(col, chin, cat.base)
    if p.gape:
        throat = sd_ellipsoid(a, y, z, 0, -3.72, -3.89, 2.96, 1.7, 2.18)
        cat.paint(col, throat, P["RED_SH"])
        tongue = sd_ellipsoid(a, v, h, 0, -4.89, -2.93, 2.23, 1.83, 0.56)
        cat.paint(col, tongue, P["RED_HI"])
    lip = sd_ellipsoid(a, y, z, 1.54, -5.21, -2.05, 2.21, 2.19, 1.65)
    cream = (z < -2.97) | ((a > 2.57) & (np.abs(z+2.06-0.43*(a-2.8)) < 0.38))
    cat.paint(col, lip, np.where(cream, P["NG_1"], _tone(lip, cat.light)))
    nose = sd_ellipsoid(a, y, z, 0, -7, -1.03, np.clip(1.32+0.7*(z+1), 0.4, 1.54), 0.92, 0.99)
    cat.paint(col, nose, INK)
    for dz, dy, end in ((-3.04, -6.26, 0.89), (-5.05, -6.19, 0.66)):
        tooth = sd_capsule(a, y, z, 2.25, dy, dz, 2.12, dy+0.50, dz-2.33, end, end-0.30)
        cat.paint(col, tooth, IVORY)


def _ticks(cat, p):
    side, late = p.ticks
    for i in (-1, 0, 1):
        if side == "side":
            start = (0, -16.3+abs(i)+late, 16+i*2.35+0.9*late)
            delta = (0, -1.2, i*0.69)
        elif side == "south":
            start = (8.1+i*1.5, -7, 18.6-i*1.48+5*late)
            delta = (0.87+i*0.57, 0, 0.87-i*0.57)
        else:
            start = (5.4+i*1.98, 0, 20.2-i*1.4+7*late)
            delta = (0.87+i*0.57, 0, 0.87-i*0.57)
        end = np.add(start, np.multiply(delta, 0.16 if late else 1))
        cat.bar(start, end, 0.54, P["WHITE_HI"])


def build(char_name, pose_name):
    cat = Cat(COATS[char_name])
    p = POSES[pose_name]
    _tail(cat, p)
    _body(cat, p)
    _legs(cat, p)
    _head(cat, p)
    if p.ticks:
        _ticks(cat, p)
    return clean_isolated(cat.col)
