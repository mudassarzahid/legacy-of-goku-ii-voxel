"""CharacterDef 20. A small brown songbird, 12 px tall standing and 16 px across the wings.

One unit is one GBA pixel.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

# The sheet's three browns, and a lighter one for upright faces, which the renderer shades.
PALE, TAN, DARK = P["HAT_SH"], P["OCHRE_MID"], P["OCHRE_SH"]
BRIGHT = P["SKIN_W_MID"]
PLUME = (PALE, PALE, TAN, DARK)
SHANK, TOE = P["FIRE_HI"], P["MF_ORANGE"]
EYE, LID = P["HAIR_DEEP"], P["BROWN_SH"]
FOOT = ramp("FIRE_HI", "MF_ORANGE", "MF_ORANGE", "MF_ORANGE")

LIGHT = (0, -0.35, 0.94)  # level left to right, so both flanks match
SHAPE = (48, 48, 48)
ALTITUDE = 8


@dataclass(frozen=True)
class Wing:
    """(sweep, rise) in degrees, in world axes: forward and up are positive."""
    arm: tuple = (5, 0)
    hand: tuple = (-20, 0)
    trail: tuple = (-85, 0)
    size: float = 1


@dataclass(frozen=True)
class Pose:
    rot: tuple = (0, 0, 0)  # pitch (nose down), yaw, roll (right side up)
    lift: float = 0
    head: tuple = (0, 0, 0)  # in world axes
    beak: float = 0  # the drawn tip flicks from side to side with each beat
    tail: tuple = (0, 1)  # rise, spread
    wings: tuple = ()  # right, left when they differ; folded when empty
    blink: bool = False
    mirror: bool = False


_SOUTH = Pose(rot=(28, 0, 0), head=(14, 0, 0), beak=0.5)
_NORTH = Pose(rot=(-28, 0, 0), head=(-28, 0, 0), beak=0.5)
_SIDE = Pose(rot=(0, 0, -12))

_WEST = {
    "fly_w_0": replace(_SIDE, wings=(Wing((-65, 58), (-80, 48), (-90, 12), 1.1),)),
    "fly_w_1": replace(_SIDE, wings=(Wing((-30, 24), (-68, 14), (-90, 0), 0.8), Wing((-30, -30), (-68, -24), (-90, -8), 0.8))),
    "fly_w_2": replace(_SIDE, wings=(Wing((-30, -40), (-68, -46), (-88, -22), 1.05),)),
    "fly_w_3": replace(_SIDE, wings=(Wing((-30, 16), (-68, 4), (-90, -4), 0.8), Wing((-30, -38), (-68, -36), (-90, -12), 0.8))),
}

POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, head=(0, 0, 10)),
    "fly_0": replace(_SOUTH, wings=(Wing((-8, 30), (-25, 42), (-85, 25)),)),
    "fly_1": replace(_SOUTH, lift=0.5, beak=-0.5, wings=(Wing((4, -4), (-8, 6), (-88, 22)),)),
    "fly_2": replace(_SOUTH, wings=(Wing((8, -28), (10, -40), (-80, 0)),)),
    "fly_3": replace(_SOUTH, lift=-0.5, beak=-0.5, wings=(Wing((4, 4), (-8, -6), (-88, 22)),)),
    "fly_n_0": replace(_NORTH, wings=(Wing((8, 28), (12, 34), (-85, 0)),)),
    "fly_n_1": replace(_NORTH, lift=0.5, beak=-0.5, wings=(Wing((0, -4), (-5, 6), (-88, -16)),)),
    "fly_n_2": replace(_NORTH, wings=(Wing((-5, -28), (-22, -38), (-88, -20)),)),
    "fly_n_3": replace(_NORTH, lift=-0.5, beak=-0.5, wings=(Wing((0, 4), (-5, -6), (-88, -16)),)),
    **_WEST,
    **{name.replace("_w_", "_e_"): replace(pose, mirror=True) for name, pose in _WEST.items()},
}


def _four(stem):
    return tuple(f"{stem}_{i}" for i in range(4))


ANIMATIONS = {0: ("idle_0", "idle_1"), 1: _four("fly")}
DIRECTIONS = {1: (_four("fly"), _four("fly_n"), _four("fly_w"), _four("fly_e"))}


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
        if pose.wings:
            self.origin, self.rot = np.array((0, 0, ALTITUDE + pose.lift)), pose.rot
            self._tail(np.array((0, 1.6, 0.2)), 4.4, *pose.tail)
            self._tucked_feet()
            for i, side in enumerate((1, -1)):
                self._wing(pose.wings[i % len(pose.wings)], side)
            self._trunk((0, -1.6, 0), (0, 1.9, 0.2), 2.25, 1.2)
            self._head(self.world((0, -2.2, 0.5)))
        else:  # upright on the ground
            self.origin, self.rot = np.array((0, 0.5, 4.8)), (-68, 0, 0)
            self._tail(np.array((0, 1.4, 0.8)), 3.9, 36, 0.6)
            for side in (1, -1):
                self._standing_leg(side)
            self._trunk((0, -1.6, -0.1), (0, 1.2, -0.2), 2.5, 2.3)
            for side in (1, -1):
                self._folded_wing(side)
            self.limb((0, -0.5, 9.3), (0, 0.6, 7.2), 1.9, 2, (PALE, PALE, PALE, TAN))  # nape
            self._head(np.array((0, -1.5, 9.8)))

    def turn(self, v):
        return np.array(_fwd_rotate(tuple(v), self.rot))

    def world(self, p):
        return self.turn(p) + self.origin

    def local(self, center, radii, rot, pivot):
        col, x, y, z = self.model.region(center, radii)
        return col, *_inv_transform(x, y, z, pivot, rot, (0, 0, 0))

    def blade(self, root, way, normal, length, half, tones, thick):
        """One flat feather with a rounded, dark tip."""
        way = _unit(way)
        normal = _unit(normal - (normal @ way) * way)
        across = np.cross(normal, way)
        reach = np.abs(way) * length / 2 + np.abs(across) * half + np.abs(normal) * thick
        col, x, y, z = self.model.region(root + way * length / 2, reach)
        off = [g - root[i] for i, g in enumerate((x, y, z))]
        t, s, n = (sum(o * v[i] for i, o in enumerate(off)) for v in (way, across, normal))
        nose = np.clip((t - length + half) / half, 0, 1)
        vane, dark = tones
        colour = np.where(t > length - 0.9, dark, vane)
        inside = (np.abs(s) <= half * np.sqrt(1 - nose ** 2)) & (t > -0.4) & (t < length) & (np.abs(n) <= thick)
        np.copyto(col, colour, where=inside, casting="unsafe")

    def _tail(self, rump, length, rise, spread):
        e = np.radians(rise)
        way = np.array((0, np.cos(e), np.sin(e)))
        normal = np.array((0, -np.sin(e), np.cos(e)))
        for i, tones in ((-1, (TAN, DARK)), (1, (TAN, DARK)), (0, (PALE, TAN))):
            fan = np.radians(20 * i * spread)
            line = np.cos(fan) * way + np.sin(fan) * np.array((1, 0, 0))
            self.blade(self.world(rump + (0.3 * i, 0, 0)), self.turn(line), self.turn(normal),
                       length - 0.7 * abs(i), 0.75, tones, 0.5)

    def _wing(self, w, side):
        flip = np.array((side, 1, 1))
        shoulder = self.world(np.array((1.3, -1.3, 0.9)) * flip) * flip
        arm, hand, trail = (_aim(*v) for v in (w.arm, w.hand, w.trail))
        wrist = shoulder + 2.7 * w.size * arm
        knuckle = wrist + 1.7 * w.size * hand
        for i in range(7):  # three secondaries, then the primaries fanning to the tip
            k = max(0, i - 2) / 4
            root = shoulder + (i + 0.6) / 3 * (wrist - shoulder) if i < 3 else wrist + k * (knuckle - wrist)
            way = _unit((1 - k) * trail + k * hand)
            normal = np.cross(_unit(arm + hand), way) if k < 1 else np.cross(hand, trail)
            self.blade(root * flip, way * flip, normal * flip, (2.8 + 0.3 * k) * w.size, 0.8 - 0.2 * k,
                       (PALE if i % 2 else TAN, DARK), 0.5)
        for a, b, r, end in ((shoulder, wrist, 0.95, 0.8), (wrist, knuckle, 0.8, 0.6)):
            self.limb(a * flip, b * flip, r, end, (PALE, PALE, TAN, DARK))

    def limb(self, a, b, r, end, tones):
        a, b = np.asarray(a), np.asarray(b)
        col, x, y, z = self.model.region((a + b) / 2, np.abs(b - a) / 2 + max(r, end))
        d = sd_capsule(x, y, z, *a, *b, r, end)
        self.model.paint(col, d, shade(d, tones, t=(0.6, 0.05, -0.6), light=LIGHT))

    @staticmethod
    def seam(x, z):
        """The dark inner edges of the closed wings, framing the pale back."""
        return (z > 1.1) & (np.abs(np.abs(x) - 1.25) < 0.3)

    def _trunk(self, chest, rump, r, end):
        col, x, y, z = self.local(self.origin, (6, 6, 6), self.rot, self.origin)
        d = sd_capsule(x, y, z, *chest, *rump, r, end)
        colour = shade(d, PLUME, t=(0.6, 0.05, -0.5), light=LIGHT)
        if not self.pose.wings:
            colour = np.where((z < 0.1) & (y < 1.6), BRIGHT, np.where((z < 0.9) & (y < 2.4) | self.seam(x, z), DARK, PALE))
        self.model.paint(col, d, colour)

    def _folded_wing(self, side):
        """Closed over the flank, its dark leading edge set off against the pale breast."""
        col, x, y, z = self.local(self.origin, (6, 6, 6), self.rot, self.origin)
        d = sd_ellipsoid(x * side, y, z, 2.1 - 0.16 * np.maximum(y, 0), -0.2, 0.7, 1, 3.7, 1.8)
        low = z + 0.18 * y
        colour = np.where((low < -0.25) | (y < -2.9), DARK, np.where((low > 0.1) & (low < 0.8) & (y > -1), BRIGHT, PALE))
        colour = np.where((y > 2.6) | self.seam(x, z), DARK, colour)
        self.model.paint(col, d, colour)

    def _head(self, center):
        center = np.array((0, *np.round(2 * center[1:]) / 2))  # on the voxel grid, for crisp eyes
        col, x, y, z = self.local(center, (6, 6, 6), self.pose.head, center)
        ax = np.abs(x)
        skull = smin(sd_ellipsoid(x, y, z, 0, 0, 0, 2.1, 2.5, 2.1), sd_ellipsoid(x, y, z, 0, -1.3, -0.5, 1.5, 1.6, 1.3), 0.4)
        colour = shade(skull, PLUME, t=(0.45, 0, -0.55), light=LIGHT)
        eye = (y > -1.9) & (y < -0.9) & (z > 0) & (z < (0.5 if self.pose.blink else 1)) & (ax > 1)
        if self.rot[0] and self.pose.wings:  # from above, drawn just outside the narrow head
            skull = np.where(eye & (ax < 2), np.minimum(skull, 0), skull)
        self.model.paint(col, skull, np.where(eye, LID if self.pose.blink else EYE, colour))
        beak = sd_capsule(x, y, z, 0, -2.2, -0.7, self.pose.beak, -4.1, -0.7, 0.95, 0.45)
        self.model.paint(col, beak, np.where(z > -0.8, SHANK, TOE))

    def _standing_leg(self, side):
        x = 1.5 * side
        self.model.bar((x, 0.2, 2.8), (x, -0.4, 0.9), 0.5, SHANK)
        self.model.bar((x, -0.4, 0.25), (x, -1.6, 0.25), 0.45, TOE)

    def _tucked_feet(self):
        for side in (1, -1):
            hip = np.array((0.8 * side, 0.2, -2.1))
            self.limb(self.world(hip), self.world(hip + (0, 1.6, -0.1)), 0.55, 0.45, FOOT)


def build(char_name, pose_name):
    pose = POSES[pose_name]
    model = clean_isolated(_Bird(pose).model.col)
    return model[:, :, ::-1] if pose.mirror else model
