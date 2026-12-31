"""Airborne hawk (CharacterDefs 63 brown, 64 gold, 65 red): painted once and recoloured."""
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

HI, MID, SH, LINE = PLUME = ramp("BROWN_HI", "DINO_RED_MID", "BROWN_MID", "BLINK_LASH")
BEAK, BEAK_SH, PUPIL = P["MF_ORANGE"], P["FIRE_MID"], P["HAIR_DEEP"]
TALON = ramp("FIRE_MID", "GI_ORG_MID", "GI_ORG_MID", "GI_ORG_SH")
CLAW = ramp("BOOT_MID", "BOOT_MID", "GI_ORG_SH", "GI_ORG_SH")

# The four plumage tones of each sheet. On gold the beak is yellow and the pupils brown.
RECOLOUR = {
    "hawk_gold": {HI: "FIRE_HI", MID: "AMBER_HI", SH: "MF_ORANGE", LINE: "FIRE_MID",
                  BEAK: "BLONDE_MID", PUPIL: "BOOT_MID"},
    "hawk_red": {HI: "EYE_GLOW_RED", MID: "BANDANA_SH", SH: "BANDANA_DEEP", LINE: "RED_SH"},
}

LIGHT = (0, -0.3, 0.95)  # level left to right, so both flanks match
ALTITUDE = 12.5
SHAPE = (90, 84, 84)
HUMERUS, FOREARM, HAND = 4, 4, 3.4


@dataclass(frozen=True)
class Wing:
    """Wing joint angles (sweep, rise) in degrees; feathers fan from `trail` to `hand`."""
    humerus: tuple = (-5, 10)
    forearm: tuple = (-15, 10)
    hand: tuple = (-75, 5)
    trail: tuple = (-92, 0)
    size: float = 1
    inner: float = 6.4  # length of the feathers next to the body


@dataclass(frozen=True)
class Pose:
    rot: tuple = (0, 0, 0)  # pitch (nose down), yaw, roll (right side up)
    lift: float = 0
    head: tuple = (4, 0, 0)  # in world axes
    neck: tuple = (0, -2.6, 0.9)
    tail: tuple = (0, 0, 1)  # rise, sway, spread
    wings: tuple = (Wing(),)  # right, left when they differ
    legs: tuple = ()  # thigh, shin, foot in world axes, tucked when empty
    grip: float = 1  # size of the leg and talon
    eyes: str = "open"
    ticks: tuple = ()
    mirror: bool = False


_NEAR = ((0.35, -0.8, -0.4), (0.25, -0.9, -0.4), (0.12, -0.9, -0.45))  # talons thrust forward
_SPLAY = ((0.7, -0.2, -0.7), (0.9, -0.2, 0), (0.75, -0.3, 0.45))  # seen past the flanks from behind
_REACH = ((-0.35, -0.8, -0.5), (-0.2, -0.95, -0.2), (0, -1, 0.1))
_DROP = ((0.4, -0.5, -0.6), (0.2, -0.7, -0.7), (0.15, -0.7, -0.7))
_PERCH = ((0, -0.9, -0.2), (0, -0.3, -0.9), (0, -0.9, -0.4))
_DIVE = Pose(rot=(18, 0, 0), head=(-8, 0, 0))
_BACK = Pose(rot=(-14, 0, 0), head=(-30, 0, 0))
_BANK = Pose(rot=(0, 0, -14))
_REAR = Pose(rot=(-52, 0, 0), lift=1, head=(12, 0, 0), tail=(-20, 0, 0.8), legs=_NEAR)
_CLOAK = Pose(rot=(-58, 0, 0), lift=3, head=(30, 0, 0), neck=(0, -1, 1), tail=(-4, 0, 0.8), legs=_DROP, eyes="shut")
_HUNCH = Pose(rot=(-50, 0, 0), head=(20, 0, 0), neck=(0, -2.3, 0), tail=(-24, 0, 0.6), legs=_PERCH, grip=0.6)

_S_TICKS = ((-2.5, 5, 1, 2), (-5.5, 3.6, 1, 1), (-4.5, 2.6, 1, 1))
_N_TICKS = ((4.5, 4.6, 1, 2), (7.5, 4.6, 1, 1), (6.5, 3.6, 1, 1))
_W_TICKS = ((-6.5, 5.5, 1, 1), (-5.5, 4, 1, 1), (-6, 1.5, 2, 1))

_WEST = {
    "idle_w_0": replace(_BANK, rot=(0, 0, -18),
                        wings=(Wing((8, -22), (6, -26), (-50, -26), (-100, -6), 0.92),
                               Wing((8, 14), (-8, 12), (-50, 6), (-100, 0), 0.88))),
    "idle_w_1": replace(_BANK, rot=(0, 0, -8), lift=1, tail=(8, 0, 1),
                        wings=(Wing((0, -24), (-6, -34), (-55, -26), (-97, -10)),)),
    "fly_w_0": replace(_BANK,
                       wings=(Wing((8, 0), (4, 4), (-50, 0), (-100, 0), 0.88),
                              Wing((8, 24), (4, 24), (-50, 18), (-100, 0), 0.88))),
    "fly_w_1": replace(_BANK, rot=(0, 0, -8), lift=3,
                       wings=(Wing((0, -36), (-20, -58), (-60, -50), (-95, -14), 0.88),)),
    "fly_w_2": replace(_BANK,
                       wings=(Wing((-10, -16), (-40, -30), (-75, -20), (-100, 0), 0.85),
                              Wing((-10, 20), (-30, 24), (-75, 12), (-100, 0), 0.8))),
    "fly_w_3": replace(_BANK, lift=-1,
                       wings=(Wing((10, 62), (20, 72), (-70, 40), (-95, 10), 0.88),
                              Wing((10, 50), (20, 60), (-70, 30), (-95, 10), 0.88))),
    "hurt_w_0": replace(_HUNCH, eyes="shut", ticks=("side", _W_TICKS),
                        wings=(Wing((-72, 26), (-84, -24), (-87, -76), (58, -70), 1.12, 10.5),)),
    "hurt_w_1": replace(_HUNCH, eyes="shut", ticks=("side", _W_TICKS[:1] + ((-7, 1.5, 1, 1),)), lift=1,
                        wings=(Wing((-72, 32), (-84, -18), (-87, -70), (58, -66), 1.12, 10.5),)),
    "hurt_w_2": replace(_REAR, legs=_REACH, eyes="shut", head=(26, 0, 0),
                        wings=(Wing((-40, 70), (-50, 72), (-88, 8), (-92, -34)),)),
    "hurt_w_3": replace(_BANK, rot=(0, 0, -8), lift=1, eyes="shut",
                        wings=(Wing((0, -28), (-20, -45), (-60, -42), (-95, -10), 0.88),)),
    "swoop_w_1": replace(_REAR, legs=_REACH, wings=(Wing((-40, 70), (-50, 72), (-88, 8), (-92, -34)),)),
    "swoop_w_2": replace(_REAR, rot=(-56, 0, 0), lift=0.5, legs=_REACH,
                         wings=(Wing((-40, 74), (-50, 78), (-88, 16), (-92, -26)),)),
    "swoop_w_3": replace(_HUNCH, head=(8, 0, 0),
                        wings=(Wing((-72, 26), (-84, -24), (-87, -76), (58, -70), 1.12, 10.5),)),
}

POSES = {
    "idle_0": replace(_DIVE, rot=(20, 0, 0), tail=(5, 0, 1),
                      wings=(Wing((6, 16), (-2, 14), (-64, 34), (-106, 22), 0.9),)),
    "idle_1": replace(_DIVE, rot=(20, 0, 0), lift=2, tail=(9, 0, 1),
                      wings=(Wing((14, -14), (50, -34), (-58, -8), (-112, 10), 0.96),)),
    "idle_n_0": replace(_BACK, tail=(1, 0, 1), wings=(Wing((8, 8), (-10, 0), (-60, -16), (-100, -8), 0.84),)),
    "idle_n_1": replace(_BACK, tail=(-3, 0, 1.12), head=(-30, 16, 0),
                        wings=(Wing((8, 8), (-10, 0), (-60, -16), (-100, -8), 0.84),)),
    "fly_0": replace(_DIVE, lift=-1, wings=(Wing((-8, 24), (-22, 34), (-60, 40), (-100, 24)),)),
    "fly_1": replace(_DIVE, lift=1, wings=(Wing((8, -20), (50, -44), (-55, -8), (-112, 14), 0.94),)),
    "fly_2": replace(_DIVE, lift=0.5, wings=(Wing((2, -16), (30, -34), (-60, 6), (-108, 22), 0.92),)),
    "fly_3": replace(_DIVE, wings=(Wing((-4, 4), (-8, 6), (-65, 22), (-100, 24), 0.92),)),
    "fly_n_0": replace(_BACK, wings=(Wing((8, 10), (-6, 4), (-60, -14), (-100, -8), 0.87),)),
    "fly_n_1": replace(_BACK, lift=-1, wings=(Wing((20, 40), (30, 36), (-55, -20), (-100, -20), 0.87),)),
    "fly_n_2": replace(_BACK, lift=1.5, wings=(Wing((-14, -10), (-30, -24), (-60, -36), (-100, -14), 0.87),)),
    "fly_n_3": replace(_BACK, lift=0.5, wings=(Wing((4, 4), (-14, -4), (-58, -22), (-100, -10), 0.87),)),
    "hurt_0": replace(_CLOAK, ticks=("front", _S_TICKS), wings=(Wing((0, -36), (0, -52), (0, -66), (-60, -84), 0.94),)),
    "hurt_1": replace(_CLOAK, ticks=("front", (_S_TICKS[0][:3] + (1,), _S_TICKS[1])), lift=4,
                      wings=(Wing((0, -30), (0, -48), (0, -60), (-60, -80), 0.94),)),
    "hurt_2": replace(_REAR, head=(32, 0, 0), eyes="shut",
                      wings=(Wing((0, 84), (0, 78), (-6, 46), (-10, -8), 1.05),)),
    "hurt_3": Pose(rot=(4, 0, 0), neck=(0, -2, -0.8), tail=(-30, 0, 1), legs=_DROP, grip=0.6, head=(52, 0, 0),
                   eyes="shut",
                   wings=(Wing((10, -20), (30, -52), (-50, -20), (-108, 10)),)),
    "hurt_n_0": replace(_CLOAK, ticks=("front", _N_TICKS),
                        wings=(Wing((-10, -30), (-10, -50), (-20, -60), (-80, -76), 0.94),)),
    "hurt_n_1": replace(_CLOAK, ticks=("front", (_N_TICKS[0][:3] + (1,), _N_TICKS[1])), lift=4,
                        wings=(Wing((-10, -26), (-10, -46), (-20, -56), (-80, -72), 0.94),)),
    "hurt_n_2": replace(_REAR, legs=_SPLAY, head=(40, 0, 0), eyes="shut",
                        wings=(Wing((0, 84), (0, 78), (-6, 46), (-10, -8), 1.05),)),
    "hurt_n_3": replace(_BACK, lift=1.5, eyes="shut",
                        wings=(Wing((-14, -10), (-30, -24), (-60, -36), (-100, -14), 0.87),)),
    "swoop_0": replace(_DIVE, rot=(30, 0, 0), wings=(Wing((0, 20), (-10, 26), (-80, 50), (-95, 40), 0.9),)),
    "swoop_1": replace(_REAR, wings=(Wing((0, 84), (0, 78), (-6, 46), (-10, -8), 1.05),)),
    "swoop_2": replace(_REAR, rot=(-58, 0, 0), lift=0.5, wings=(Wing((0, 86), (0, 86), (-6, 62), (-10, 4), 1.05),)),
    "swoop_3": Pose(rot=(4, 0, 0), neck=(0, -2, -0.8), tail=(-30, 0, 1), legs=_DROP, grip=0.6, head=(46, 0, 0),
                    wings=(Wing((10, -20), (30, -52), (-50, -20), (-108, 10)),)),
    "swoop_n_1": replace(_REAR, legs=_SPLAY, wings=(Wing((0, 84), (0, 78), (-6, 46), (-10, -8), 1.05),)),
    "swoop_n_2": replace(_REAR, rot=(-58, 0, 0), lift=0.5, legs=_SPLAY,
                         wings=(Wing((0, 86), (0, 86), (-6, 62), (-10, 4), 1.05),)),
    "swoop_n_3": replace(_CLOAK, eyes="open", wings=(Wing((-10, -30), (-10, -50), (-20, -60), (-80, -76), 0.94),)),
    **_WEST,
    **{name.replace("_w_", "_e_"): replace(pose, mirror=True) for name, pose in _WEST.items()},
}


def _four(stem, first=None):
    return (first or f"{stem}_0", *(f"{stem}_{i}" for i in (1, 2, 3)))


ANIMATIONS = {0: ("idle_0", "idle_1"), 1: _four("fly"), 2: _four("hurt"), 6: _four("swoop")}
DIRECTIONS = {
    0: tuple((f"idle{d}_0", f"idle{d}_1") for d in ("", "_n", "_w", "_e")),
    1: tuple(_four("fly" + d) for d in ("", "_n", "_w", "_e")),
    2: tuple(_four("hurt" + d) for d in ("", "_n", "_w", "_e")),
    # The rear and profile dives gather out of a drawing of the wingbeat.
    6: (_four("swoop"), _four("swoop_n", "fly_n_1"), _four("swoop_w", "fly_w_2"), _four("swoop_e", "fly_e_2")),
}


def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def _aim(sweep, rise):
    a, e = np.radians((sweep, rise))
    return np.array((np.cos(e) * np.cos(a), -np.cos(e) * np.sin(a), np.sin(e)))


class _Bird:
    def __init__(self, pose):
        self.model = Volume(SHAPE)
        self.pose = pose
        self.origin = np.array((0, 0, ALTITUDE + pose.lift))
        self._tail()
        for i, side in enumerate((1, -1)):
            self._leg(side)
            self._wing(pose.wings[i % len(pose.wings)], side)
        self._trunk()
        self._head()
        self._ticks()

    def turn(self, v):
        return np.array(_fwd_rotate(tuple(v), self.pose.rot))

    def world(self, p):
        return self.turn(p) + self.origin

    def blade(self, root, way, normal, length, half, tones, thick=0.5):
        """One flat feather: a lit shaft, one shaded vane, dark rim and tip."""
        way = _unit(way)
        normal = _unit(normal - (normal @ way) * way)
        across = np.cross(normal, way)
        mid = root + way * length / 2
        reach = np.abs(way) * length / 2 + np.abs(across) * half + np.abs(normal) * thick
        col, x, y, z = self.model.region(mid, reach + 0.3)
        off = [g - root[i] for i, g in enumerate((x, y, z))]
        t, s, n = (sum(o * v[i] for i, o in enumerate(off)) for v in (way, across, normal))
        nose = np.clip((t - length + 1.5 * half) / (1.5 * half), 0, 1)
        width = half * np.sqrt(1 - nose ** 2) * np.clip(0.75 + t / length, 0, 1)
        lit, vane, dark = tones
        tone = np.where(np.abs(s - 0.1) < 0.3, lit, vane)
        rim = (s < -half + 0.55) | (np.abs(s) > half - 0.45) & (t > 0.6 * length) | (t > length - 0.8)
        tone = np.where(rim, dark, tone)
        inside = (np.abs(s) <= width) & (t > -0.3) & (t < length) & (np.abs(n) <= thick)
        np.copyto(col, tone, where=inside, casting="unsafe")

    def limb(self, a, b, r, end, tones):
        a, b = np.asarray(a), np.asarray(b)
        col, x, y, z = self.model.region((a + b) / 2, np.abs(b - a) / 2 + max(r, end))
        d = sd_capsule(x, y, z, *a, *b, r, end)
        self.model.paint(col, d, shade(d, tones, t=(0.6, 0.05, -0.6), light=LIGHT))

    def sleeve(self, a, b, r, end):
        """An arm bone under two rows of small overlapping coverts."""
        col, x, y, z = self.model.region((a + b) / 2, np.abs(b - a) / 2 + r)
        axis = b - a
        t = (sum((g - a[i]) * axis[i] for i, g in enumerate((x, y, z)))) / np.sqrt(axis @ axis)
        d = sd_capsule(x, y, z, *a, *b, r, end)
        top = np.floor(z - a[2] - t * axis[2] / np.sqrt(axis @ axis) + 20.4)
        scale = (t + 20 + 0.75 * (top % 2)) % 1.5
        self.model.paint(col, d, np.where(scale < 0.5, SH, np.where(top % 2 < 1, HI, MID)))

    def _tail(self):
        rise, sway, spread = self.pose.tail
        rump = np.array((0, 4.4, 0.3))
        e, a = np.radians((rise, sway))
        way = np.array((np.cos(e) * np.sin(a), np.cos(e) * np.cos(a), np.sin(e)))
        normal = _unit(np.cross((1, 0, 0), way))
        across = np.cross(way, normal)
        for k, (length, half, tones) in enumerate(((9.2, 1.15, (HI, SH, LINE)), (5, 1.4, (HI, MID, LINE)))):
            for i in (-5, 5, -3, 3, -1, 1):
                fan = np.radians(6.8 * i * spread)
                line = np.cos(fan) * way + np.sin(fan) * across
                root = rump + across * i * 0.42 + normal * (0.16 * (3 - abs(i)) + 0.4 * k)
                self.blade(self.world(root), self.turn(line), self.turn(normal),
                           length - 0.12 * abs(i), half, tones, 0.55 + 0.35 * k)

    def _wing(self, w, side):
        flip = np.array((side, 1, 1))
        shoulder = self.world(np.array((2.5, -3.1, 1.2)) * flip) * flip
        arm, fore, hand, trail = (_aim(*v) for v in (w.humerus, w.forearm, w.hand, w.trail))
        elbow = shoulder + HUMERUS * w.size * arm
        wrist = elbow + FOREARM * w.size * fore
        knuckle = wrist + HAND * w.size * _unit(fore + 0.5 * hand)
        feathers = []
        for i in range(5):  # from the body to the wrist
            k = i / 5
            root = shoulder + 2 * k * (elbow - shoulder) if k < 0.5 else elbow + (2 * k - 1) * (wrist - elbow)
            way = _unit(trail + 0.35 * k * (hand - trail))
            feathers.append((root, way, _unit(arm + fore), w.inner + (9.8 - w.inner) * k))
        for i, length in enumerate((10.6, 11.8, 12, 11.6, 9.4)):
            k = 0.32 + 0.17 * i
            across = _unit((1 - k) * fore + k * _unit(hand - trail))
            feathers.append((wrist + i / 4 * (knuckle - wrist), _unit(trail + k * (hand - trail)), across, length))
        for size, half, tones, thick in ((1, 1, None, 0.45), (0.5, 1.15, (HI, MID, LINE), 0.8),
                                         (0.24, 1.2, (HI, MID, SH), 1.1)):
            for i, (root, way, across, length) in enumerate(feathers):
                normal = np.cross(across, way)
                narrow = 0.22 if size == 1 and i > 4 else 0  # daylight between the primaries
                self.blade(root * flip, way * flip, normal * flip, length * size * w.size, half - narrow,
                           tones or ((MID, SH, LINE) if i % 2 else (HI, SH, LINE)), thick)
        for a, b, r, end in ((shoulder, elbow, 1.7, 1.35), (elbow, wrist, 1.35, 1.15), (wrist, knuckle, 1.15, 0.8)):
            self.sleeve(a * flip, b * flip, r, end)

    def _trunk(self):
        spine = ((0, -5.4, 0.9), (0, -2.4, 0), (0, 1.4, 0), (0, 5.4, 0.3))
        radii = (2.5, 3.6, 3.4, 1.7)
        col, x, y, z = self.model.region(self.world((0, 0, 0)), (9, 9, 9))
        x, y, z = _inv_transform(x, y, z, self.origin, self.pose.rot, (0, 0, 0))
        d = np.full(col.shape, 1e6, dtype=np.float32)
        for a, b, r, end in zip(spine, spine[1:], radii, radii[1:], strict=False):
            d = smin(d, sd_capsule(x, y, z, *a, *b, r, end), 0.8)
        ax = np.abs(x)
        # Rows of scallops, their points toward the tail, lit down the middle.
        row = (y + 0.5 * ax + 9) / 2
        across = ax / 0.9 + np.floor(row) % 2
        colour = np.where(across % 2 < 1, np.where(ax < 2.4, HI, MID), SH)
        colour = np.where((row % 1 > 0.72) & (across % 2 < 1), np.where(ax < 1.2, SH, LINE), colour)
        self.model.paint(col, d, colour)

    def _head(self):
        nod = self.pose.head
        neck = self.world((0, -5.4, 0.9))
        center = neck + self.turn(self.pose.neck)
        self.limb(neck, center, 2.4, 2.4, (MID, SH, SH, LINE))
        center[1:] = np.round(2 * center[1:]) / 2  # on the voxel grid, for crisp eyes
        self.brow = center
        col, x, y, z = self.model.region(center, (8, 8, 8))
        x, y, z = _inv_transform(x, y, z, center, nod, (0, 0, 0))
        ax = np.abs(x)
        skull = smin(sd_ellipsoid(x, y, z, 0, 0.1, 0.1, 2.85, 3.2, 2.6),
                     sd_ellipsoid(x, y, z, 0, -1.5, -0.3, 2.2, 2.1, 1.9), 0.6)
        colour = np.where((np.floor(y + 0.4 * ax + 20) + np.floor(ax / 0.95)) % 2 < 1, MID, SH)
        colour = np.where((ax < 1.1) & (y > -2.2) & (y < 2.2) & (z > 1.5), HI, colour)
        # One eye bends round the corner of the face: pupil toward the beak, red behind.
        around = np.degrees(np.arctan2(ax, -y - 0.2))
        black = (around > 13) & (around < 38) & (np.abs(z - 0.5) < 0.6)
        red = (around >= 38) & (around < 74) & (np.abs(z - 0.75) < 0.8)
        if self.pose.eyes == "open":
            colour = np.where(black, PUPIL, colour)
            colour = np.where(red, np.where(z > 0.6, P["BANDANA_SH"], P["EYE_GLOW_RED"]), colour)
        else:
            colour = np.where((around > 13) & (around < 74) & (np.abs(z - 0.4) < 0.3), LINE, colour)
        self.model.paint(col, skull, colour)
        ridge = sd_capsule(ax, y, z, 0.7, -2.6, 1.45, 2.2, -1.5, 1.6, 0.35, 0.4)
        self.model.paint(col, ridge, LINE)
        beak = smin(sd_capsule(x, y, z, 0, -2.6, -0.5, 0, -4.1, -0.6, 1.15, 0.85),
                    sd_capsule(x, y, z, 0, -4.1, -0.7, 0, -4.6, -1.8, 0.8, 0.35), 0.3)
        self.model.paint(col, beak, np.where((z > -0.6) & (ax < 0.9), BEAK, BEAK_SH))

    def _leg(self, side):
        if not self.pose.legs:  # tucked back under the tail
            thigh, shin, foot = (self.turn(_unit(v)) for v in ((0, 0.8, -0.6), (0, 1, 0), (0, 1, 0.1)))
        else:
            thigh, shin, foot = (_unit(v) * (side, 1, 1) for v in self.pose.legs)
        reach = self.pose.grip if self.pose.legs else 0.5
        hip = self.world((1.9 * side, 1.6, -1.7) if self.pose.legs else (1.1 * side, 1.6, -1.4))
        knee = hip + 2.6 * reach * thigh
        ankle = knee + 2 * reach * shin
        self.limb(hip, knee, 1.9, 1.3, (HI, MID, SH, LINE))
        self.limb(knee, ankle, 0.95, 0.85, TALON)
        across = _unit(np.cross(foot, shin + (0, 0, 0.01)) if abs(foot @ shin) < 0.97 else (side, 0, 0))
        if across[0] * side < 0:
            across = -across
        grip = np.cross(across, foot) * side
        for spread, length in ((-0.7, 3.4), (0, 4.2), (0.7, 3.4), (np.pi, 1.8)):
            way = _unit(np.cos(spread) * foot + np.sin(spread) * across)
            joint = ankle + reach * length * way + 0.4 * grip
            self.limb(ankle, joint, 0.85, 0.85, TALON)
            self.limb(joint, joint + reach * 2 * _unit(way + 1.6 * grip), 0.7, 0.3, CLAW)

    def _ticks(self):
        if not self.pose.ticks:
            return
        view, marks = self.pose.ticks
        for along, up, w, h in marks:
            cx, cy, cz = np.round(2 * self.brow) / 2 + ((along, 0, up) if view == "front" else (0, along, up))
            half = (w / 2, 0.5, h / 2) if view == "front" else (0.5, w / 2, h / 2)
            col, *_ = self.model.region((cx, cy, cz), np.array(half) - 1)
            col[:] = P["WHITE_HI"]


@lru_cache(maxsize=None)
def _sculpt(pose_name):
    pose = POSES[pose_name]
    model = clean_isolated(_Bird(pose).model.col)
    return model[:, :, ::-1] if pose.mirror else model


def build(char_name, pose_name):
    lut = np.arange(256, dtype=np.uint8)
    for brown, other in RECOLOUR.get(char_name, {}).items():
        lut[brown] = P[other]
    return lut[_sculpt(pose_name)]
