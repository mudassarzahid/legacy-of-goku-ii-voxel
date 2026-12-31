"""Airborne crested pterodactyl (CharacterDefs 105-106): painted once and recoloured."""
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

# #00a4a4, #20627b, #414141 and #202041 of the sheet are exact pack colours.
HIDE = ramp("DOME_MID", "MINT_SH", "TEAL_SH", "NAVY_SH")
BELLY = ramp("HAT_HI", "HAT_HI", "A16_MID", "A16_SH")
SINEW = ramp("DOME_MID", "DOME_MID", "MINT_SH", "TEAL_SH")
CLAW = ramp("NG_1", "NG_2", "NG_3", "NG_5")
HI, MID, DIM, LINE = P["DOME_MID"], P["MINT_SH"], P["NG_6"], P["NAVY_SH"]
RED = {"DOME_MID": "BANDANA_SH", "MINT_SH": "BANDANA_DEEP", "TEAL_SH": "RED_SH", "NG_6": "RED_SH"}

LIGHT = (0, -0.3, 0.95)  # level left to right, so both flanks match
ALTITUDE = 22.5
SHAPE = (170, 150, 160)


@dataclass(frozen=True)
class Wing:
    """(sweep, rise) of the three spars in degrees: forward and up are positive."""
    humerus: tuple = (0, 4)
    forearm: tuple = (-2, 5)
    finger: tuple = (-65, 0)
    reach: float = 17
    cut: float = 0.24
    bulge: float = 6


@dataclass(frozen=True)
class Pose:
    rot: tuple = (0, 0, 0)  # pitch (nose down), yaw, roll (right side up)
    lift: float = 0
    head: tuple = (4, 0, 0)  # in world axes
    arch: float = 0
    tail: tuple = (-2, 0, 0, 5)  # rise and rise per joint, sway and sway per joint
    wings: tuple = (Wing(),)  # right, left when they differ
    legs: tuple = (((0.62, 0.5, -0.5), (0.25, 1, -0.2), (0.04, 1, 0.02)),)
    eyes: str = "open"
    ticks: tuple = ()
    mirror: bool = False


def _wing(humerus, forearm, finger, reach=17, **shape):
    return Wing(humerus, forearm, finger, reach, **shape)


_BROAD = _wing((-5, 4), (-9, 5), (-71.5, -3), 19.8, cut=0.38)
_LEVEL = _wing((-1, 6), (-1, 4), (-69, -3), 17, cut=0.42, bulge=7.5)
_TUCK = ((0.55, 0.2, -0.75), (0.25, 0.8, -0.5), (0.2, 0.5, -0.8))
_GLIDE = Pose(wings=(_LEVEL,))

_HURT = Pose(rot=(-58, 0, 0), lift=6, head=(38, 0, 0), tail=(18, 7, 0, 5), legs=(_TUCK,), eyes="shut")
_REAR = Pose(rot=(-76, 0, 0), lift=17, head=(6, 0, 0), tail=(4, 3, 0, 0))
_BACK = Pose(rot=(-34, 0, 0), lift=6, head=(-6, 0, 0), tail=(2, 2, 6, 14), legs=(_TUCK,), eyes="shut")

# The profile recoil and dive bank their back toward the viewer. The poses
# below face west. East mirrors them so the bank follows the camera.
_ROLL = Pose(rot=(-6, 0, -31), lift=9.5, head=(8, 0, -14), tail=(4, 5, 0, 0), legs=(_TUCK,), eyes="shut",
             wings=(_wing((8, 2), (42, -6), (-28, -8), 18), _wing((14, 2), (48, 6), (-28, 4), 18)))

_FRONT_TICKS = (((-5, 12), (1, 2)), ((-9, 11.5), (1, 1)), ((-10, 12.5), (1, 1)), ((-11.5, 8), (2, 1)))
_FRONT_SPARKS = (((-5, 12), (1, 1)), ((-10, 11), (1, 1)), ((-12, 7), (1, 1)))
_SIDE_TICKS = (((-9.5, 8), (1, 2)), ((-13, 6), (1, 1)), ((-14, 7), (1, 1)), ((-14.5, 3), (2, 1)))
_SIDE_SPARKS = (((-10, 7), (1, 1)), ((-14, 6), (1, 1)), ((-15, 2), (1, 1)))

_WEST = {
    "hurt_w_0": replace(_ROLL, ticks=("side", _SIDE_TICKS)),
    "hurt_w_1": replace(_ROLL, arch=12, tail=(-10, -12, 0, 0), ticks=("side", _SIDE_SPARKS),
                        wings=(_wing((14, -8), (32, -14), (24, -20), 18, cut=-0.35), _wing((10, -45), (30, -50), (-50, -50), 14))),
    "hurt_w_2": replace(_ROLL, arch=14, tail=(-14, -17, 0, 0), head=(14, 0, -14),
                        wings=(_wing((2, -8), (14, -14), (12, -18), 19, cut=-0.4), _wing((10, -45), (30, -50), (-50, -50), 14))),
    "hurt_w_3": replace(_ROLL, rot=(-12, 0, -30), arch=12, tail=(-12, -9, 0, 0),
                        wings=(_wing((6, -16), (86, -4), (-24, -30), 24, cut=-0.2), _wing((20, -20), (84, -14), (-62, -22), 15))),
    "dive_w_0": replace(_ROLL, eyes="open"),
    "dive_w_1": Pose(rot=(-8, 0, 6), lift=4, head=(8, 0, 0), arch=8, tail=(-10, -2, 0, 0), legs=(_TUCK,),
                     wings=(_wing((-40, 26), (-62, 34), (-78, 8), 22), _wing((-40, 34), (-58, 36), (-76, 20), 22))),
    "dive_w_2": Pose(rot=(-48, 0, 4), lift=14, head=(6, 0, 0), arch=8, tail=(-12, -10, 0, 0),
                     legs=(((0.4, 0.1, -1), (0.1, -0.2, -1), (0, -0.4, -1)),),
                     wings=(_wing((34, 28), (12, 46), (-80, 2), 30, cut=0.05, bulge=9), _wing((44, 30), (58, 26), (-40, 24), 20))),
    "dive_w_3": Pose(rot=(-18, 0, -18), lift=8, head=(12, 0, -8), tail=(24, 20, 0, 0),
                     legs=(((0.4, 0, -1), (0.1, 0.1, -1), (0, -0.4, -1)),),
                     wings=(_wing((-10, -14), (-28, -22), (-72, -6), 24, cut=0.1), _wing((6, 52), (10, 58), (-50, 44), 18))),
}

POSES = {
    "idle_0": replace(_GLIDE, wings=(_BROAD,), tail=(0, 1, 4, 5)),
    "idle_1": replace(_GLIDE, tail=(0, 1, 4, 6), head=(4, 5, 0)),
    "idle_2": replace(_GLIDE, tail=(0, 1, -4, -5), head=(4, -5, 0)),
    "fly_0": Pose(lift=-1, head=(8, 0, 0), tail=(6, 3, -3, -5),
                  wings=(_wing((-14, 36), (-24, 66), (-64, 56), 19),)),
    "fly_1": replace(_GLIDE, lift=1, tail=(2, 0, 4, 6)),
    "fly_2": Pose(lift=7, head=(0, 0, 0), tail=(-6, -2, 3, 6),
                  wings=(_wing((26, -26), (52, -36), (-14, -28), 19),)),
    "fly_3": Pose(lift=2, tail=(-1, 1, -4, -6), wings=(_wing((-3, 18), (-8, 8), (-66, -14), 20, cut=0.08, bulge=9),)),
    "fly_side_0": Pose(lift=-1, head=(6, 0, 0), tail=(4, 3, -4, -6),
                       wings=(_wing((42, 11), (50, 12), (-22, 6), 18),)),
    "fly_side_1": replace(_GLIDE, lift=1, tail=(1, 0, 0, -1)),
    "fly_side_2": Pose(lift=4, head=(1, 0, 0), tail=(-4, -2, 4, 6),
                       wings=(_wing((-40, -11), (-44, -17), (-52, -12), 20, bulge=3),)),
    "fly_side_3": Pose(lift=2, tail=(0, 1, 1, 1), wings=(_wing((-4, 12), (-4, 4), (-62, -8), 17),)),
    "hurt_0": replace(_HURT, ticks=("front", _FRONT_TICKS), wings=(_wing((2, 6), (0, 2), (-62, 0), 17),)),
    "hurt_1": replace(_HURT, lift=8, ticks=("front", _FRONT_SPARKS), arch=6,
                      wings=(_wing((-14, -20), (-22, -30), (-48, -26), 18),)),
    "hurt_2": replace(_HURT, lift=10, head=(44, 0, 0), arch=9,
                      wings=(_wing((-10, -20), (-24, -34), (-102, -30), 20, bulge=11, cut=0.05),)),
    "hurt_3": replace(_HURT, rot=(-48, 0, 0), head=(20, 0, 0), eyes="dazed",
                      wings=(_wing((36, 14), (88, 14), (14, 6), 21, bulge=2, cut=-0.45),)),
    "hurt_n_0": replace(_BACK, ticks=("front", _FRONT_TICKS), mirror=True, tail=(2, 2, -6, -14),
                        wings=(_wing((44, 6), (50, 8), (-24, 0), 20),)),
    "hurt_n_1": replace(_BACK, ticks=("front", _FRONT_SPARKS), mirror=True, tail=(2, 2, -10, -20), lift=7,
                        wings=(_wing((50, 8), (72, 10), (4, 6), 22),)),
    "hurt_n_2": replace(_BACK, wings=(_wing((48, 10), (62, 12), (24, 10), 17),)),
    "hurt_n_3": replace(_BACK, rot=(-16, 0, 0), lift=1, tail=(0, 0, 3, 4), wings=(_LEVEL,)),
    "dive_0": replace(_HURT, head=(12, 0, 0), eyes="open", wings=(_wing((2, 6), (0, 2), (-62, 0), 17),)),
    "dive_1": replace(_REAR, legs=(((0.9, 0.3, -0.3), (0.5, -0.5, -0.6), (0.5, -0.8, -0.3)),),
                      wings=(_wing((46, 6), (76, 6), (-32, 2), 23),)),
    "dive_2": replace(_REAR, rot=(-64, 0, 0), lift=15, tail=(-6, -9, 5, 12),
                      legs=(((0.9, 0.1, -0.5), (0.4, -0.5, -0.8), (0.3, -0.7, -0.7)),),
                      wings=(_wing((46, 8), (72, 12), (-14, 8), 22),)),
    "dive_3": Pose(rot=(-54, 0, 0), lift=8, head=(8, 0, 0), tail=(12, 15, 0, 0),
                   legs=(((0.6, 0.1, -0.9), (0.15, 0.3, -1), (0.2, -0.3, -0.9)),),
                   wings=(_wing((40, 14), (92, 14), (20, 6), 21, bulge=2, cut=-0.45),)),
    **_WEST,
    **{name.replace("_w_", "_e_"): replace(pose, mirror=True) for name, pose in _WEST.items()},
}


def _names(stem):
    return tuple(f"{stem}_{i}" for i in range(4))


# The profile glide holds one drawing. Its wings hold too, only the tail and head stir.
ANIMATIONS = {0: ("idle_0", "idle_1"), 1: _names("fly"), 2: _names("hurt"), 6: _names("dive")}
DIRECTIONS = {
    0: (("idle_0", "idle_1"),) * 2 + (("idle_1", "idle_2"),) * 2,
    1: (_names("fly"),) + (_names("fly_side"),) * 3,
    2: tuple(map(_names, ("hurt", "hurt_n", "hurt_w", "hurt_e"))),
    6: tuple(map(_names, ("dive", "dive", "dive_w", "dive_e"))),
}


def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def _aim(sweep, rise):
    a, e = np.radians((sweep, rise))
    return np.array((np.cos(e) * np.cos(a), -np.cos(e) * np.sin(a), np.sin(e)))


def _curve(a, b, c, t):
    t = t[:, None]
    return (1-t)**2 * a + 2*t*(1-t) * b + t*t * c


class _Beast:
    def __init__(self, pose):
        self.model = Volume(SHAPE)
        self.pose = pose
        self.origin = np.array((0, 0, ALTITUDE + pose.lift))
        self._trunk()
        for i, side in enumerate((1, -1)):
            self._wing(pose.wings[i % len(pose.wings)], side)
            self._leg(pose.legs[i % len(pose.legs)], side)
        self._head()
        self._ticks()

    def turn(self, v):
        return np.array(_fwd_rotate(tuple(v), self.pose.rot))

    def world(self, p):
        return self.turn(p) + self.origin

    def limb(self, a, b, r, end, up, top=HIDE, below=BELLY, split=-0.2):
        """A capsule in world space with its own underside colour."""
        mid, bounds = (a + b) / 2, np.abs(b - a) / 2 + max(r, end)
        col, x, y, z = self.model.region(mid, bounds)
        d = sd_capsule(x, y, z, *a, *b, r, end)
        axis = b - a
        t = np.clip(((x-a[0])*axis[0] + (y-a[1])*axis[1] + (z-a[2])*axis[2]) / (axis @ axis), 0, 1)
        q = sum((g - a[i] - t*axis[i]) * up[i] for i, g in enumerate((x, y, z)))
        colour = np.where(q < split * r, shade(d, below, light=LIGHT), shade(d, top, t=(0.8, 0.1, -0.6), light=LIGHT))
        self.model.paint(col, d, colour)

    def _spine(self):
        """Neck, barrel and tail as one centreline, in the body's own axes."""
        points = [(0, -19, 2.2), (0, -15, 1.7), (0, -10, 0.8), (0, -4, 0.1), (0, 2, 0)]
        radii = [3.1, 3.9, 5.4, 6.7, 6.8]
        rise, bend, sway, swing = self.pose.tail
        steps = [(5, -self.pose.arch, 0, 5.7), (5, -2*self.pose.arch, 0, 3.7)]
        steps += [(4.2, -2*self.pose.arch + rise + bend*i, sway + swing*i, r)
                  for i, r in enumerate((2.6, 2.1, 1.7, 1.25, 0.65))]
        for length, up, turn, r in steps:
            e, a = np.radians((up, turn))
            points.append(np.add(points[-1], (length*np.cos(e)*np.sin(a), length*np.cos(e)*np.cos(a), length*np.sin(e))))
            radii.append(r)
        return np.array(points, dtype=float), radii

    def _trunk(self):
        points, radii = self._spine()
        world = np.array([self.world(p) for p in points])
        lo, hi = world.min(0) - 8, world.max(0) + 8
        col, x, y, z = self.model.region((lo+hi)/2, (hi-lo)/2)
        d = np.full(col.shape, 1e6, dtype=np.float32)
        q, s = np.zeros_like(d), np.zeros_like(d)
        up = self.turn((0, 0, 1))
        for i, (a, b) in enumerate(zip(world, world[1:], strict=False)):
            axis = b - a
            tangent = _unit(axis)
            up = _unit(up - (up @ tangent) * tangent)  # carried along, so a curled tail keeps its underside
            t = np.clip(((x-a[0])*axis[0] + (y-a[1])*axis[1] + (z-a[2])*axis[2]) / (axis @ axis), 0, 1)
            off = [g - a[k] - t*axis[k] for k, g in enumerate((x, y, z))]
            r = radii[i] + (radii[i+1] - radii[i]) * t
            part = np.sqrt(sum(o*o for o in off)) - r
            near = part < d
            q = np.where(near, sum(o*k for o, k in zip(off, up, strict=True)) / r, q)
            s = np.where(near, i + t, s)
            d = smin(d, part, 0.9)
        colour = shade(d, HIDE, t=(1.1, 0.05, -0.55), light=LIGHT)
        px, py, _ = _inv_transform(x, y, z, self.origin, self.pose.rot, (0, 0, 0))
        hatch = (np.floor(py + 0.5*np.abs(px)) % 3 < 2) & (np.floor(py/3 + np.abs(px)) % 3 != 1)
        shine = (q > 0.88) & (s > 1.6) & (s < 6.6) & hatch | (q > 0.86) & (s >= 6.6)
        colour = np.where(shine, HI, colour)
        belly = shade(d, BELLY, t=(0.5, -0.75, -0.96), light=LIGHT)
        belly = np.where(q > -0.42, P["A16_SH"], belly)
        self.model.paint(col, d, np.where(q < -0.34, belly, colour))
        self.neck = world[0]
        self.hip = points[5]

    def _wing(self, w, side):
        flip = np.array((side, 1, 1))
        shoulder = np.array((3.9, -11.6, 2))
        elbow = shoulder + 10.6 * _aim(*w.humerus)
        fore = _aim(*w.forearm)
        wrist = elbow + 11.2 * fore
        tip = wrist + w.reach * _aim(*w.finger)
        root = np.array((4.2, 0, 0)) + self.hip * (0, 1, 1)
        u, v = np.linspace(0, 1, 120), np.linspace(0, 1, 90)
        lead = np.where(u[:, None] < 0.5, shoulder + 2*u[:, None]*(elbow-shoulder),
                        elbow + (2*u[:, None]-1)*(wrist-elbow))
        edge = _curve(wrist, (wrist+tip)/2 + w.bulge*0.5*fore, tip, v)
        rear = _curve(root, (root+tip)/2 + w.cut*((shoulder+wrist)/2 - (root+tip)/2), tip, u)
        flank = shoulder + v[:, None]*(root-shoulder)
        uu, vv = u[:, None, None], v[None, :, None]
        sheet = ((1-vv)*lead[:, None] + vv*rear[:, None] + (1-uu)*flank[None] + uu*edge[None]
                 - (1-uu)*(1-vv)*shoulder - uu*(1-vv)*wrist - (1-uu)*vv*root - uu*vv*tip)
        normal = np.cross(np.gradient(sheet, axis=0), np.gradient(sheet, axis=1))
        normal /= np.linalg.norm(normal, axis=2, keepdims=True) + 1e-9
        sheet = sheet + normal * (1.7*np.sin(np.pi*uu)*np.sin(np.pi*vv))

        bones = [np.stack([_at(sheet, 1 - (1-k)*t, t) for t in np.linspace(0, 1, 9)]) for k in (0.7, 0.4)]
        gap = np.min([np.linalg.norm(sheet[:, :, None] - b[None, None], axis=3).min(2)
                      for b in (_dense(b) for b in bones)], axis=0)
        top, under = _patterns(u[:, None], v[None], gap)
        half = 0.8 - 0.25*np.maximum(uu, vv)**4
        for k in (0, -0.5, 0.5, -1, 1):
            self._splat((sheet + normal*k*half)*flip, top if k > 0 else under)

        spars = [(edge[::11], 0.95, 0.55)] + [(b, 0.95, 0.6) for b in bones]
        up = self.turn(normal[80, 40] * flip)
        for line, r, end in spars:
            line = [self.world(p*flip) for p in line]
            for i, (a, b) in enumerate(zip(line, line[1:], strict=False)):
                k = r + (end-r)*i/len(line)
                self.limb(a, b, k, k, up, split=-0.3)
        up = self.turn(normal[40, 12] * flip)
        a, b, c = (self.world(p*flip) for p in (shoulder, elbow, wrist))
        self.limb(a - self.turn((side*1.5, 0, 0.4)), b, 2.3, 1.5, up, split=-0.5)
        self.limb(b, c, 1.55, 1.2, up, split=-0.5)
        for start, stop in ((a, b), (b, c)):  # the lit muscle of each arm bone
            self.limb(start*0.8 + stop*0.2 + 0.55*up, start*0.35 + stop*0.65 + 0.4*up, 1.35, 1.05, up, SINEW, split=-2)
        along = _unit(c - b)
        across = _unit(np.cross(along, up)) * side
        for spread, length in ((-0.35, 3.1), (0.35, 3.5), (1.1, 2.9)):
            end = c + length*_unit(along + spread*across)
            self.limb(c, end, 0.95, 0.6, up)
            self.limb(end, end + 0.9*_unit(along + spread*across - 0.4*up), 0.55, 0.3, up, CLAW, CLAW)

    def _splat(self, points, colour):
        p = (points.reshape(-1, 3) @ np.array([self.turn(e) for e in np.eye(3)]) + self.origin) * 2
        x, y, z = np.floor(p).astype(int).T
        self.model.col[z, y + SHAPE[1]//2, x + SHAPE[2]//2] = colour.ravel()

    def _leg(self, leg, side):
        flip = np.array((side, 1, 1))
        thigh, shin, foot = (_unit(v) for v in leg)
        hip = np.array((4.4, -0.8, -2)) + self.hip * (0, 1, 1)
        knee = hip + 4.8*thigh
        ankle = knee + 3.8*shin
        ball = ankle + 2.2*foot
        out = self.turn(_unit(np.cross(np.cross(thigh, shin), shin) + (0.7, 0, 0.5)) * flip)
        a, b, c, e = (self.world(p*flip) for p in (hip, knee, ankle, ball))
        self.limb(a, b, 2.9, 2.2, self.turn((0.93*side, 0, 0.37)), split=-0.15)
        self.limb(b, c, 1.95, 1.3, out, split=2)
        self.limb(c, e, 1.25, 1.2, out, split=-2)
        ahead = _unit(e - c)
        across = self.turn((side, 0, 0))
        across = _unit(across - (across @ ahead)*ahead)
        for spread, length in ((-0.62, 3.2), (0.02, 4), (0.66, 3.2)):
            way = _unit(ahead + spread*across)
            end = e + length*way
            self.limb(e, end, 1, 0.72, out, split=-2)
            self.limb(end, end + 1.1*way - 0.4*out, 0.62, 0.3, out, CLAW, CLAW)

    def _head(self):
        nod = self.pose.head
        center = self.neck + np.array(_fwd_rotate((0, -3.4, 1.2), nod))
        self.brow = center
        col, x, y, z = self.model.region(center, (15, 15, 15))
        x, y, z = _inv_transform(x, y, z, center, nod, (0, 0, 0))
        ax = np.abs(x)
        # The crest is a thin blade, swept back from between the eyes.
        crest = np.minimum(sd_capsule(1.9*x, y, z, 0, -3.8, 2.6, 0, 4.2, 6.1, 1.2, 2.1),
                           sd_capsule(1.9*x, y, z, 0, 4.2, 6.1, 0, 12.6, 8.4, 2.1, 0.7))
        crest = np.minimum(crest, sd_capsule(1.9*x, y, z, 0, 0.5, 2.5, 0, 7.5, 5.6, 2.2, 1.4))
        rim = z > 3.7 + 0.33*(y+3.8) + 0.9
        self.model.paint(col, crest, np.where(rim, HI, np.where(y > -2.4, MID, HI)))
        skull = sd_ellipsoid(x, y, z, 0, 0.4, 0, 4.5, 5.6, 4)
        beak = sd_capsule(x, y, z, 0, -3.2, -0.3, 0, -11.2, -2.9, 3.35, 0.85)
        head = smin(skull, beak, 0.9)
        colour = shade(head, HIDE, t=(0.9, 0.05, -0.55), light=LIGHT)
        seam = -1.2 + 0.27*(y + 4)
        mouth = (y < -2.2) & (np.abs(z - seam) < 0.36)
        cheek = (np.abs(ax - 2.6 - 0.12*y) < 0.8) & (y > -0.8) & (y < 3.6) & (z > 1)
        ridge = (ax < 1.1) & (y < -6.4) & (z > seam + 1)
        colour = np.where(cheek | ridge, HI, colour)
        colour = np.where(mouth | ((ax < 1.9) & (ax > 0.9) & (y > -2.4) & (z > 2.6)), LINE, colour)
        nostril = (np.abs(ax - 0.9) < 0.45) & (np.abs(y + 9.3) < 0.7) & (z > seam + 0.6)
        self.model.paint(col, head, np.where(nostril, LINE, colour))

        # Two rows of red under a black brow. The pupil sits toward the beak, so
        # the same eye reads from the front and in profile.
        socket = sd_ellipsoid(ax, y, z, 1.9, -4.6, 1.1, 1.65, 1.75, 1.15)
        around = 0.75*(ax - 1.9) + 0.66*(y + 4.6)
        eye = np.where(around < -0.25, P["HAIR_DEEP"], np.where((around < 0.55) & (z > 0.6), P["BANDANA_HI"], P["EYE_GLOW_RED"]))
        if self.pose.eyes == "dazed":
            eye = np.where(around < -0.25, P["HAIR_DEEP"], np.where(z > 1, P["HAT_HI"], P["A16_SH"]))
        elif self.pose.eyes == "shut":
            eye = np.where(np.abs(z - 1.1) < 0.5, P["HAIR_DEEP"], MID)
        eye = np.where((z < 0.3) | (around > 1.3), DIM, eye)
        self.model.paint(col, socket, eye)
        lid = sd_capsule(ax, y, z, 0.9, -5.7, 1.85, 3.2, -3.4, 2.2, 0.4, 0.45)
        self.model.paint(col, lid, np.where(ax > 2.2, P["HAIR_DEEP"], LINE))

    def _ticks(self):
        if not self.pose.ticks:
            return
        view, marks = self.pose.ticks
        for (across, up), (w, h) in marks:
            cx = int(2*(self.brow[0 if view == "front" else 1] + across)) + SHAPE[2]//2
            other = int(2*(self.brow[1 if view == "front" else 0])) + SHAPE[1]//2
            cz = int(2*(self.brow[2] + up))
            span, deep, tall = slice(cx, cx + 2*w), slice(other, other + 2), slice(cz, cz + 2*h)
            self.model.col[(tall, deep, span) if view == "front" else (tall, span, deep)] = P["WHITE_HI"]


def _at(sheet, u, v):
    return sheet[round(u * (sheet.shape[0]-1)), round(v * (sheet.shape[1]-1))]


def _dense(line):
    t = np.linspace(0, len(line) - 1, 33)
    return np.stack([np.interp(t, range(len(line)), line[:, i]) for i in range(3)], axis=1)


def _patterns(u, v, gap):
    """Sheen, root shadow and tip bands of the sail, then its pale underside."""
    a, b = np.floor(u*25), np.floor(v*17)
    top = np.full(gap.shape, MID)
    sheen = ((u-0.5)/0.23)**2 + ((v-0.4)/0.24)**2 < 1
    top = np.where(sheen & ((a + b) % 4 < 2) & (b % 4 != 3), HI, top)
    top = np.where((u < 0.17 - 0.06*v) | (u > 0.8) & (v > 0.28) & (np.abs(u - 1.08 + 0.2*v) < 0.05), DIM, top)
    top = np.where(gap < 1.3, P["TEAL_SH"], top)
    under = np.where(u < 0.34 + 0.08*np.sin(9*v), P["A16_MID"], P["HAT_HI"])
    under = np.where((gap < 1.25) | (v > 0.95) & (u < 0.9), P["A16_SH"], under)
    return top, np.where((u > 0.975) | (v > 0.975), MID, under)


@lru_cache(maxsize=None)
def _sculpt(pose_name):
    pose = POSES[pose_name]
    model = clean_isolated(_Beast(pose).model.col)
    return model[:, :, ::-1] if pose.mirror else model


def build(char_name, pose_name):
    model = _sculpt(pose_name)
    if char_name != "pterodactyl_red":
        return model.copy()
    lut = np.arange(256, dtype=np.uint8)
    for teal, red in RED.items():
        lut[P[teal]] = P[red]
    return lut[model]
