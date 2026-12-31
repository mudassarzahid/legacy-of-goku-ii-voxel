"""Wolves, CharacterDefs 146 to 149. Four coats over one set of drawings."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp
from playable_vox.engine import _inv_transform
from playable_vox.vox_io import (
    clean_isolated, sd_bezier_spike, sd_capsule, sd_ellipsoid, sdf_light_and_crease, smin,
)

# Dark, middle and light streaks as the sun falls on them from above, then on upright
# faces. The orbit light dims those by a fifth, so they start from a brighter tone.
# The tan jaw and the cream lips follow.
COATS = {
    "wolf": (ramp("CHESTNUT_SH", "OCHRE_SH", "TAN_MID"), ramp("BROWN_MID", "CHESTNUT_MID", "CHESTNUT_HI"), ramp("TAN_HI", "SKIN_W_HI")),
    "wolf_gold": (ramp("BOOT_HI", "MF_ORANGE", "FIRE_HI"), ramp("GI_ORG_HI", "MF_ORANGE", "AMBER_HI"), ramp("GOLD_HI", "FIRE_CORE")),
    "wolf_grey": (ramp("NG_6", "NG_5", "NG_4"), ramp("NG_5", "NG_4", "NG_3"), ramp("BOAR_GREY", "NG_2")),
    "wolf_white": (ramp("NG_4", "BOAR_GREY", "NG_2"), ramp("NG_3", "NG_1", "WHITE_HI"), ramp("WHITE_HI", "WHITE_HI")),
}
DARK, MID, LIGHT, TAN, CREAM = range(5)
INK = P["EYE_PUPIL"]


@dataclass(frozen=True)
class Pose:
    # Joints as (y, z). The spine runs from hip to shoulder and tips the trunk.
    shoulder: tuple = (-2.5, 10.4)
    hip: tuple = (8.4, 9.6)
    head: tuple = (-5.5, 14)
    turn: tuple = (0, 0, 0)  # head pitch (nose down), yaw and roll
    # (y, lift, heel up) for his left paw (the near one facing west), then the right.
    front: tuple = ((-4.6, 0, 0), (-9.8, 0, 0))
    rear: tuple = ((9.4, 0, 0), (4, 0, 0))
    tail: str = "up"
    gape: float = 0
    grit: bool = False
    eyes: bool = True
    ticks: tuple = ()


# Tail points from the root, as offsets from the hip.
TAILS = {
    "up": ((0, 3.6, 3), (0, 4.9, 6), (0.2, 4.5, 9.4), (0.8, 4.7, 12.6), (3, 6.2, 15.2)),
    "sway": ((0, 3.6, 3), (0, 4.7, 6), (-0.2, 4.2, 9.4), (0, 4.6, 12.7), (1.4, 6.2, 15.2)),
    "lean": ((0, 3.6, 3), (0.2, 5, 6), (0.7, 4.8, 9.6), (1.4, 5.4, 12.8), (3.4, 7, 15.2)),
    "stream": ((0, 3.6, 2.6), (0, 5.6, 5), (0.2, 6, 8.6), (0.5, 6, 12), (0.8, 7.2, 15)),
    "tight": ((0, 3.4, 3), (0, 4.4, 6), (0, 2.6, 9.2), (0.2, 2.2, 12.2), (0.5, 3.6, 15)),
    "curl": ((0, 3.6, 3), (0, 5.2, 5.4), (0.2, 5, 8.2), (0.6, 3.2, 10.6), (1, 0.2, 12)),
    "snake": ((0, 3.2, 3), (0, 5, 5.4), (0, 3.6, 8.6), (0.2, 2.6, 11.6), (0.6, 4.4, 14.8)),
}


def _level(p):
    """Both hind paws abreast, as every stride is drawn from behind."""
    (y0, lift0, heel0), (y1, lift1, heel1) = p.rear
    y, lift, heel = 0.65*y0+0.35*y1, (lift0+lift1)/2, (heel0+heel1)/2
    return replace(p, rear=((y+0.4, lift, heel), (y-0.4, lift, heel)))


def _swap(p):
    return replace(p, front=p.front[::-1], rear=p.rear[::-1], turn=(p.turn[0], -p.turn[1], -p.turn[2]))


STAND = Pose()
PANT = Pose(head=(-5.4, 13.2), turn=(1, 0, 0), gape=6, tail="sway")
LOPE = (
    Pose(front=((-1.6, 0, 0), (-8.6, 0, 0)), rear=((10.2, 0, 8), (4.6, 0, 0)), tail="lean"),
    Pose(shoulder=(-2.5, 11.2), hip=(8.4, 11.2), head=(-5.5, 15), tail="stream",
         front=((-0.8, 0, 0), (-6.4, 0, 0)), rear=((11, 4.4, 62), (6.4, 3.8, 50))),
    Pose(shoulder=(-2.8, 13.8), hip=(8, 12.6), head=(-6, 16.8), turn=(-3, 0, 0), tail="stream",
         front=((0.4, 4.4, 70), (-2, 5, 60)), rear=((2.6, 2, 10), (5.2, 2.6, 26))),
    Pose(shoulder=(-3, 10.2), hip=(6.8, 9.4), head=(-6, 13.8), turn=(1, 0, 0), tail="tight",
         front=((-12, 1.4, -14), (-8, 0, 0)), rear=((2, 0, 0), (6.4, 0, 14))),
)
RECOIL = Pose(shoulder=(-1.4, 17), hip=(8.2, 11), head=(-5.3, 19.7), turn=(41, 0, 0), eyes=False, tail="curl",
              front=((-2, 4.6, 66), (-4.4, 5.8, 74)), rear=((9.6, 0, 0), (4.2, 0, 0)), ticks=("side", 0))
SINK = replace(RECOIL, shoulder=(-2, 15), hip=(8.6, 10.4), head=(-6.2, 17.2), turn=(36, 0, 0), tail="up",
               front=((-0.8, 1, 40), (-4.4, 2.4, 56)), ticks=("side", 1))
SHAKE = (
    Pose(head=(-5.6, 13.8), turn=(2, -24, -5), eyes=False, tail="lean"),
    Pose(head=(-5.5, 13.6), turn=(1, 12, 3), eyes=False),
)
ROAR = Pose(shoulder=(-1, 14.4), hip=(7.4, 9.8), head=(-2.7, 18.1), turn=(-26, 0, 0), gape=36, tail="snake",
            front=((-4.4, 3.4, 58), (-7.4, 5, 48)), rear=((8.4, 0, 0), (3, 0, 0)))
SNAP = Pose(shoulder=(-3.2, 10.2), hip=(8, 9.8), head=(-6.4, 13.8), grit=True, tail="snake",
            front=((-4.8, 0, 0), (-10.4, 0, 0)), rear=((9.8, 0, 0), (4.4, 0, 0)))
CHEW = replace(SNAP, head=(-6.2, 14), turn=(-2, -18, 0), eyes=False, tail="up")
SWALLOW = replace(SNAP, head=(-6.3, 13.7), turn=(2, 0, 0), eyes=False, tail="lean")
# Straight on, he snaps at the viewer's feet. From behind, he stretches out of sight.
LOW = replace(SNAP, shoulder=(-4, 9.2), head=(-8.6, 10.6), turn=(4, 0, 0), tail="up")
FAR = replace(SNAP, shoulder=(-4, 11), head=(-8.8, 17), turn=(-26, 0, 0), tail="up", rear=((9.2, 0, 0), (8, 0, 0)))

POSES = {}


def _sequence(stem, frames):
    names = tuple(f"{stem}_{i}" for i in range(len(frames)))
    POSES.update(zip(names, frames, strict=True))
    return names


def _profiles(stem, frames):
    return _sequence(stem, frames), _sequence(stem+"_east", [_swap(p) for p in frames])


IDLE, IDLE_E = _profiles("idle", (STAND, PANT))
WALK, WALK_E = _profiles("walk", LOPE)
IDLE_N = _sequence("idle_back", (_level(STAND),))
WALK_N = _sequence("walk_back", [_level(p) for p in LOPE])
HURT, HURT_E = _profiles("hurt", (RECOIL, SINK, *SHAKE))
BITE, BITE_E = _profiles("lunge", (ROAR, SNAP, CHEW, SWALLOW))
# The white ticks fly off the same side of the picture from the front and from behind.
HURT_S = _sequence("hurt_front", [replace(p, ticks=("south", i)) for i, p in enumerate((RECOIL, SINK))])
HURT_N = _sequence("hurt_back", [replace(_level(p), ticks=("north", i)) for i, p in enumerate((RECOIL, SINK))])
BITE_S = _sequence("lunge_front", (LOW, replace(LOW, head=(-8.4, 11), turn=(3, 7, 3), tail="lean")))
BITE_N = _sequence("lunge_back", (_level(ROAR), FAR, replace(FAR, head=(-8.6, 16.6), turn=(-25, 7, 4), tail="lean")))

ANIMATIONS = {}
DIRECTIONS = {
    # Drawn still from behind. Straight on, the lower paw is the one the east view leads with.
    0: (IDLE_E, IDLE_N*2, IDLE, IDLE_E),
    1: (WALK_E, WALK_N, WALK, WALK_E),
    2: (HURT_S+HURT[2:], HURT_N+HURT[2:], HURT, HURT_E),
    # Straight on and from behind, the last bite repeats the second.
    6: ((BITE[0], *BITE_S, BITE_S[0]), (*BITE_N, BITE_N[1]), BITE, BITE_E),
}


def _locks(along, across, length, width):
    """Pointed locks of hair: 0 at the root to 1 at the tip, and a stable number for each."""
    row = np.floor(across/width)
    edge = np.abs(2*(across/width-row)-1)
    s = along/length + row*0.382 + 0.4*edge
    cell = np.floor(s)
    pick = (np.sin(row*12.99+cell*78.23)*437.58) % 1
    return s-cell, edge, pick


class Wolf(Volume):
    def __init__(self, coat):
        super().__init__((72, 88, 48))
        self.coats = np.array([side+coat[2] for side in coat[:2]], np.uint8)
        self.coat = self.coats[1]

    def fur(self, d, tone):
        """Lay a coat tone over a surface, a step darker where it turns away from the light."""
        light, crease = sdf_light_and_crease(d, light=(0, -0.3, 0.95))
        light = light + 0.5*np.clip(crease, -0.5, 0.3)
        tone = np.broadcast_to(tone, d.shape)
        return self.coats[np.where(light > 0.62, 0, 1), np.maximum(tone-(light < -0.5), DARK)]

    def lay(self, col, d, tone):
        self.paint(col, d, self.fur(d, tone))

    def limb(self, a, b, r, end, tone):
        center = tuple((u+v)/2 for u, v in zip(a, b, strict=True))
        bounds = tuple(abs(u-v)/2+max(r, end)+0.6 for u, v in zip(a, b, strict=True))
        col, x, y, z = self.region(center, bounds)
        d = sd_capsule(x, y, z, *a, *b, r, end)
        # Streaks run down the leg.
        t = np.clip((z-a[2])/min(b[2]-a[2], -0.1), 0, 1)
        lock, edge, pick = _locks(-z, y-a[1]-t*(b[1]-a[1])+np.abs(x-a[0]), 5, 1.7)
        self.lay(col, d-0.35+0.7*edge*lock, np.where(pick < 0.3, tone-1, np.where(pick > 0.72, tone+1, tone)))


def _spine(p):
    (sy, sz), (hy, hz) = p.shoulder, p.hip
    return float(np.degrees(np.arctan2(hz-sz, hy-sy)))


def _trunk(wolf, p):
    (sy, sz), (hy, hz) = p.shoulder, p.hip
    mid = (0, (sy+hy)/2, (sz+hz)/2)
    half = np.hypot(hy-sy, hz-sz)/2
    col, x, y, z = wolf.region(mid, (9, 13, 12))
    u, v, h = _inv_transform(x, y, z, mid, (_spine(p), 0, 0), (0, 0, 0))
    a = np.abs(u)
    chest = sd_ellipsoid(a, v, h, 0.8, -half, -0.2, 5.8, 5.6, 5.1)
    waist = sd_ellipsoid(a, v, h, 0.6, 0.5, 0.3, 5, half+2, 4.1)
    haunch = sd_ellipsoid(a, v, h, 2.7, half, -0.3, 4, 4.7, 5.2)
    withers = sd_ellipsoid(a, v, h, 3.6, -half-0.4, -0.6, 3.6, 3.2, 5)
    d = smin(smin(chest, waist, 1.4), smin(haunch, withers, 0.8), 1.2)
    neck = sd_capsule(x, y, z, 0, sy, sz+0.6, 0, p.head[0]+1.5, p.head[1]-1.2, 5.6, 5.4)
    d = smin(d, neck, 1.2)
    # Long streaks sweep back and down the flanks.
    round_ = 6*np.arctan2(a, h+4)
    lock, edge, pick = _locks(v+0.45*round_, round_-0.35*v, 6.5, 2.5)
    d = d + 0.45 - 1.1*lock*(1-0.6*edge)
    # The drawing lights the shoulder, the ribs and the curve of the thigh, with dark folds between.
    glow = np.minimum(np.hypot((v-half-0.6-0.25*h)/1.9, (h-0.6)/4), np.hypot((v+half-1.6)/1.5, (h+0.4)/4.4))
    glow = np.minimum(glow, np.hypot((v-0.6+0.8*h)/1.6, (h-1.4)/2.4))
    fold = np.minimum(np.abs(v+half-4.4+0.25*h), np.abs(v-half+3.2-0.35*h))
    tone = np.where((pick < 0.24) & (edge > 0.3), DARK, np.where(pick > 0.8, LIGHT, MID))
    tone = np.where((fold < 0.7) & (h < 3) & (a > 2), DARK, tone)
    tone = np.where((glow < 1) & (edge < 0.75), LIGHT, tone)
    tone = np.where((edge > 0.86) | (lock < 0.08), DARK, tone)
    # Every lock ends in a lighter tip.
    tone = np.where((lock > 0.72) & (edge < 0.7) & (tone == DARK), MID, tone)
    wolf.lay(col, d, tone)


def _tail(wolf, p):
    hy, hz = p.hip
    points = np.array([(0, hy+2, hz+1.6), *((x, hy+y, hz+z) for x, y, z in TAILS[p.tail])])
    radii = (1.5, 1.4, 1.7, 1.8, 1.25, 0.35)
    lo, hi = points.min(0)-2.6, points.max(0)+2.6
    col, x, y, z = wolf.region((lo+hi)/2, (hi-lo)/2)
    d = np.full(np.broadcast_shapes(x.shape, y.shape, z.shape), 1e6, np.float32)
    ring = np.zeros_like(d)
    for a, b, r0, r1 in zip(points, points[1:], radii, radii[1:], strict=False):
        piece = sd_capsule(x, y, z, *a, *b, r0, r1)
        t = np.clip((z-a[2])/max(b[2]-a[2], 0.1), 0, 1)
        cx, cy = a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1])
        ring = np.where(piece < d, np.arctan2(np.abs(x-cx), y-cy), ring)
        d = smin(d, piece, 0.4)
    lock, edge, _ = _locks(z, 2.4*ring+0.6, 4.2, 1.9)
    # A light core between dark edges on every side.
    core = np.abs(np.sin(2*ring))
    tone = np.where(core < 0.42, LIGHT, np.where(core < 0.72, MID, DARK))
    tone = np.where(z > points[-1][2]-1.2, DARK, tone)
    wolf.lay(col, d+0.3-0.9*lock*(1-0.5*edge), tone)


def _paw(wolf, x0, foot, size):
    y0, lift, heel = foot
    center = (x0, y0, lift+1.2+1.1*abs(np.sin(np.radians(heel))))
    col, x, y, z = wolf.region(center, (3.6, 4.4, 4.4))
    u, v, h = _inv_transform(x, y, z, center, (heel, 0, 0), (0, 0, 0))
    pad = np.maximum(sd_ellipsoid(u, v, h, 0, 0.6, 0.1, 2.3*size, 2.3, 1.6), -1.2-h)
    wolf.lay(col, pad, MID)
    for toe in (-1, 0, 1):
        tx, ty = 1.55*toe*size, -1.1+0.45*abs(toe)
        digit = np.maximum(sd_ellipsoid(u, v, h, tx, ty, -0.2, 0.86*size, 1.5, 1.15), -1.2-h)
        wolf.lay(col, digit, LIGHT)
        claw = sd_capsule(u, v, h, tx, ty-1.2, -0.4, tx, ty-1.9, -0.8, 0.45, 0.3)
        wolf.paint(col, np.maximum(claw, -1.2-h), P["NG_6"])


def _legs(wolf, p):
    for i, foot in enumerate(p.front+p.rear):
        y, lift, heel = foot
        front, side = i < 2, -1 if i % 2 else 1
        lean = np.sin(np.radians(heel))
        x = side*(5 if front else 4.4)
        top, tz = p.shoulder if front else p.hip
        ankle = (x, y+0.9-0.6*lean, lift+2.1+1.3*lean)
        if front:
            root = (side*4, top-0.4, tz-1.5)
            elbow = (side*5, 0.55*root[1]+0.45*ankle[1]+0.8, 0.5*root[2]+0.5*ankle[2])
            wolf.limb(root, elbow, 2.9, 2.2, MID)
            wolf.limb(elbow, ankle, 2.1, 1.6, MID)
        else:
            root = (side*3.6, top, tz-1)
            knee = (side*4.6, 0.6*root[1]+0.4*y-1.4, 0.55*root[2]+0.45*ankle[2])
            hock = (x, y+2.2-1.2*lean, lift+3.4+1.6*lean)
            wolf.limb(root, knee, 3.4, 2.5, MID)
            wolf.limb(knee, hock, 2.3, 1.5, MID)
            wolf.limb(hock, ankle, 1.5, 1.5, MID)
        _paw(wolf, x, foot, 1 if front else 0.9)


# Mane, in the head's frame: an egg of hair with locks combed back from the brow.
MANE = (0, 1.3, 1)
EGG = (5.5, 5, 5)
# Rings of locks from nape to brow, so each overlaps the roots behind it:
# angle off the nose, sweep, lift at the tip and root radius.
RINGS = ((150, 22, 1.62, 1.3), (126, 24, 1.62, 1.35), (102, 24, 1.62, 1.35), (78, 24, 1.58, 1.3), (54, 26, 1.46, 1.3))
# Streaks around the head from the crown to the jowl: angle and tone.
STREAKS = ((0, LIGHT), (23, DARK), (45, LIGHT), (67, MID), (90, DARK), (113, MID), (136, LIGHT))


def _on_mane(polar, around, k):
    s, c = np.sin(np.radians(polar)), np.cos(np.radians(polar))
    return (MANE[0]+k*EGG[0]*s*np.sin(np.radians(around)), MANE[1]-k*EGG[1]*c,
            MANE[2]+k*EGG[2]*s*np.cos(np.radians(around)))


def _mane(wolf, col, a, v, h):
    # The hair narrows to its crest, as drawn from the front.
    a = a*(1+0.045*np.clip(h-1, 0, 7))
    egg = sd_ellipsoid(a, v, h, *MANE, *EGG)
    # Keep the face clear.
    face = (v < -2.6) & (h < 2.2)
    wolf.lay(col, np.where(face, 1, egg), DARK)
    for j, (around, tone) in enumerate(STREAKS):
        for i, (polar, sweep, lift, r) in enumerate(RINGS):
            if around > 80 and i == 4:
                continue
            shift = 12*(j % 2)
            # The sides are dappled, the crown runs in unbroken stripes.
            tone = (DARK, MID, LIGHT)[(i+j) % 3] if around > 60 else tone
            root, mid, tip = (_on_mane(polar+shift+t*sweep, around, k) for t, k in ((0, 0.86), (0.35, 1.12), (1, lift if around < 60 else lift-0.28)))
            d = sd_bezier_spike(a, v, h, root, mid, tip, r, 0.85*r, 0.25, steps=5)
            wolf.lay(col, np.where(face & (v < -3.4), 1, d), tone)


def _ears(wolf, col, a, v, h):
    # A small leaf flared out past the mane, black inside.
    u, w, t = _inv_transform(a, v, h, (6.1, 1.5, 1.8), (0, 42, -30), (0, 0, 0))
    ear = sd_ellipsoid(u*(1+0.13*t), w, t, 0, 0, 1.3, 2.1, 1, 3.1)
    inner = np.hypot((u-0.1)/0.95, (t-0.9)/1.7) < 1
    wolf.paint(col, ear, np.where(inner & (w < -0.3), INK, wolf.fur(ear, np.where(t > 1.4, LIGHT, MID))))


def _eyes(wolf, col, skin, a, v, h, open_):
    # Measured along the skin from the bridge, so one eye bends around the brow's corner.
    arc = 3.6*np.arctan2(a, -(v+0.6))
    near = (skin <= 0) & (skin > -1.4) & (v < 0.4)
    lid = 0.2+0.3*np.clip(arc-1, -0.4, 3)
    brow = near & (arc > 0.35) & (arc < 3.8) & (h > lid) & (h < lid+0.9)
    np.copyto(col, wolf.coat[DARK], where=brow)
    if not open_:
        np.copyto(col, INK, where=near & (arc > 1) & (arc < 3.7) & (np.abs(h+0.7+0.12*arc) < 0.3))
        return
    ball = near & (arc > 0.5) & (arc < 3) & (h > -1.6) & (h < lid)
    np.copyto(col, INK, where=ball)
    red = ball & (arc > 1.75)
    np.copyto(col, P["BANDANA_SH"], where=red)
    np.copyto(col, P["EYE_GLOW_RED"], where=red & (h > -0.7))


def _muzzle(a, v, h, grow=0.0):
    # Broad and flat, squared off at the lips.
    d = sd_capsule(a*0.76, v, h, 0, -1, -4.3, 0, -6.9, -4.5, 3.4+grow, 2.5+grow)
    return smin(d, sd_ellipsoid(a, v, h, 1.9, -6.9, -4.4, 1.7+grow, 1.8+grow, 2+grow), 0.4)


# Where the lips part, and the teeth around them: (x, y, length, radius).
LIPS = -4.7
TEETH = ((0.7, -8.7, 0.8, 0.45), (2.3, -8.1, 1.9, 0.6), (3.1, -6.5, 0.8, 0.5), (3.4, -4.9, 1.5, 0.55), (3.6, -3.3, 0.8, 0.45))
JAW = (0, -1, LIPS)


def _jaws(wolf, col, a, v, h, p):
    _, jv, jh = _inv_transform(a, v, h, JAW, (p.gape, 0, 0), JAW)
    shape = _muzzle(a, v, h)
    lower = _muzzle(a, jv, jh+0.7, -0.1)
    gap = P["NG_3"] if p.grit else P["BANDANA_DEEP"]
    if p.gape > 20:
        # The cheek skin and the red throat span the open hinge.
        throat = np.maximum(sd_ellipsoid(a, v, h, 0, -3.2, -6, 2.9, 3, 3.4), v+1-0.2*h-9)
        wolf.paint(col, throat, P["RED_SH"])
    wolf.paint(col, np.maximum(_muzzle(a, v, h, -0.45), np.maximum(h-LIPS-0.8, LIPS-0.8-h)), gap)
    wolf.paint(col, np.maximum(_muzzle(a, jv, jh, -0.55), np.maximum(jh-LIPS+0.2, -9-jh)), gap)
    if p.gape > 20:
        tongue = sd_ellipsoid(a, jv, jh, 0, -4.4, LIPS-0.3, 1.5, 3.1, 0.7)
        wolf.paint(col, tongue, P["RED_HI"])
    upper = np.maximum(shape, LIPS+0.55-h)
    lip = np.where(h < LIPS+1.7, CREAM, np.where(h < LIPS+2.5, TAN, MID))
    wolf.paint(col, upper, wolf.coat[lip])
    jaw = np.maximum(lower, jh-LIPS+0.75)
    wolf.paint(col, jaw, wolf.coat[np.where(jh > LIPS-2.4, CREAM, TAN)])
    for x, y, size, r in TEETH:
        wolf.paint(col, sd_capsule(a, v, h, x, y, LIPS+0.6, x, y, LIPS+0.6-0.8*size, r, 0.3), P["WHITE_HI"])
    for x, y, size, r in TEETH[1:4] if p.gape > 20 else ():
        wolf.paint(col, sd_capsule(a, jv, jh, x-0.3, y+0.5, LIPS-0.8, x-0.3, y+0.5, LIPS-0.8+0.8*size, r, 0.3), P["WHITE_HI"])


def _head(wolf, p):
    center = (0, *p.head)
    col, x, y, z = wolf.region(center, (11, 13, 13))
    u, v, h = _inv_transform(x, y, z, center, p.turn, (0, 0, 0))
    a = np.abs(u)
    _mane(wolf, col, a, v, h)
    skull = sd_ellipsoid(a, v, h, 0.9, -0.8, -0.4, 3.2, 3.8, 3.6)
    cheek = sd_ellipsoid(a, v, h, 3, 0.4, -3.6, 2.7, 3.2, 2.7)
    bridge = sd_capsule(a, v, h, 0, -3, -1.6, 0, -7.4, -3.2, 1.9, 1.2)
    skin = smin(smin(skull, cheek, 0.8), bridge, 0.7)
    wolf.lay(col, skin, np.where((a > 1.2) & (a < 2.4) & (h > 0.9), LIGHT, MID))
    for z0, x1, y1, z1, tone in ((-1.6, 6.3, 3, -2.6, MID), (-3.6, 6, 2.4, -5.6, LIGHT), (-5, 4.4, 2, -8.2, TAN)):
        wolf.lay(col, sd_capsule(a, v, h, 3.4, -0.6, z0, x1, y1, z1, 1.7, 0.35), tone)
    _eyes(wolf, col, skin, a, v, h, p.eyes)
    _jaws(wolf, col, a, v, h, p)
    nose = sd_ellipsoid(a, v, h, 0.35, -8.4, -2, 1.05, 1.1, 1)
    wolf.paint(col, nose, INK)
    _ears(wolf, col, a, v, h)


# Impact ticks as (across, up) from the brow, start to end. They shrink to specks as they fly.
TICKS = (((-1.5, 25.8), (-1.5, 24.2)), ((-4.2, 23), (-3, 21.8)), ((-5.6, 18.6), (-4.2, 18.6)))


def _ticks(wolf, p):
    view, late = p.ticks
    for start, end in TICKS:
        points = []
        for across, up in (start, start if late else end):
            across, up = across*(1.25 if late else 1), up-1.2*late
            points.append({"side": (0, -10.8+across, up), "south": (-4.4+across, -4, up+3.6), "north": (4.4-across, -4, up+3.6)}[view])
        wolf.bar(*points, 0.6, P["WHITE_HI"])


def build(char_name, pose_name):
    wolf = Wolf(COATS[char_name])
    p = POSES[pose_name]
    _tail(wolf, p)
    _legs(wolf, p)
    _trunk(wolf, p)
    _head(wolf, p)
    if p.ticks:
        _ticks(wolf, p)
    return clean_isolated(wolf.col)
