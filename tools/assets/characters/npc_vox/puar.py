"""Puar, CharacterDef 107. He never lands: z = 0 is his shadow and the tail tip hangs above it.

Lengths are GBA pixels. The neutral body sits where the first idle frame draws
it: ear tips 27.5 above the shadow, eyes at 20, soles at 10.5, tail tip at 5.5.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

_FUR = ramp("PLASMA_SH", "PLASMA_SH", "AZURE_MID", "DOME_SH")
_BACK = ramp("CYAN_HAIR_MID", "PLASMA_SH", "AZURE_MID", "DOME_SH")
_CREAM = ramp("CREAM", "BOAR_KHAKI", "BOAR_KHAKI", "BOAR_KHAKI")
_NECK = 14.4         # the rig's neck in torso coordinates
_EAR = 18.4, 25.6   # ear root and tip in head coordinates
_LIFT = 2.9          # raises that neck to his, 17.3 above the shadow


@dataclass(frozen=True)
class Pose:
    rise: float = 0        # the head against the first idle frame
    lean: float = 0        # torso pitch about the hips, head level
    root: float = 0        # hips along Y
    flip: int = 1          # his near side in profile: 1 left, -1 right
    side: bool = False     # drawn in profile: eyes wrap the muzzle corner, ears stagger
    rear: bool = False     # the back is drawn lit from his left
    ear: tuple = (0, 0)    # tip lag, outward and back
    swing: float = 0       # both feet pushed sideways by the tail
    # Offsets from the neck, the hip and the rump, for his left side.
    elbow: tuple = (4.8, -0.4, -1.5)
    paw: tuple = (5.6, -1.1, -2.6)
    foot: tuple = (2.1, -1.5, -2.2)
    tail: tuple = ((0, 1.6, -0.4), (-0.1, 0.7, -2.4), (-0.9, -0.1, -4.2), (-2, -0.7, -5.3))


_UP = Pose()
# The second frame sinks one pixel. Paws, soles, ears and tail tip arrive late.
_DOWN = replace(_UP, rise=-1, ear=(0.1, 0.45), elbow=(4.9, -0.3, -1.1), paw=(5.6, -1.1, -1.7), foot=(2.1, -1.2, -1.9),
                tail=((0, 1.7, -0.3), (0.4, 0.8, -2.2), (0.2, 0, -4.2), (-1, -0.7, -5.3)))
_REAR = replace(_UP, rear=True)
_REAR_LATE = replace(_REAR, ear=(0.1, 0.45), paw=(5.6, -1.1, -2.1),
                     tail=((0, 1.6, -0.4), (0.3, 0.7, -2.4), (-0.1, -0.1, -4.2), (-1.2, -0.7, -5.3)))
_PROFILE = dict(side=True, elbow=(4.1, 0.7, -2.5), paw=(4.2, -1, -3.2), foot=(1.2, -1.9, -1.9))
_SIDE = (replace(_UP, **_PROFILE, tail=((0, 3.2, 0.1), (0, 3.8, -2.2), (0, 2.4, -4.7), (0, 0.5, -4.4))),
         replace(_DOWN, **{**_PROFILE, "ear": (0.1, 0.2), "paw": (4.3, -1.2, -2.6), "foot": (1.2, -1.6, -1.6)},
                 tail=((0, 3.3, 0.3), (0, 3.8, -1.9), (0, 2.4, -4.7), (0, 0.5, -4))))

_FLY = Pose(rise=-2, lean=38, root=0.6, elbow=(4.7, 0.2, -1.1), paw=(6.5, 0.2, -1.1), foot=(1.7, 1.2, -1.7))
_GLIDE = replace(_FLY, rise=-3, side=True, lean=50, root=0.8,
                 elbow=(3.7, 1.8, -1.4), paw=(3.8, 3.2, -1.5), foot=(0.5, 1.8, -1.3))
_STREAM = (1.9, -0.4), (4, -0.2), (6, 1.2)    # tail behind the rump, back and up
_DROOP = (2.2, -0.5), (1.8, -2.7), (1.2, -5)


def _loop(base, wag=1.0, tail=_STREAM, lift=0.3):
    """Top, sinking, bottom, rising: the tail wags side to side and lifts as he sinks."""
    def beat(rise, sway, lift, lag):
        (ex, ey, ez), (px, py, pz), (fx, fy, fz) = base.elbow, base.paw, base.foot
        return replace(base, rise=base.rise + rise, swing=0.35 * sway,
                       ear=(0.4 * lag, 0.5 + 0.3 * lag), elbow=(ex, ey, ez + 0.4 * lag),
                       paw=(px - 0.1 * abs(lag), py, pz + 1.5 * lag), foot=(fx, fy, fz + 0.4 * lag),
                       tail=tuple((k * sway, y, z + k * k * lift) for k, (y, z) in zip((0.2, 0.6, 1), tail, strict=False)))
    return (beat(1, 2 * wag, 0, -0.5), beat(0, 0.9 * wag, 1.1 * lift, 0.6),
            beat(-1, -2 * wag, 2.4 * lift, 0.7), beat(0, -0.6 * wag, 1.3 * lift, -0.4))


def _named(stem, poses):
    return {f"{stem}_{i}": p for i, p in enumerate(poses)}


_EAST = {"flip": -1}
_CYCLES = {
    "idle": (_UP, _DOWN),
    "idle_back": (_REAR, _REAR_LATE),
    "idle_side": _SIDE,
    "idle_side_e": [replace(p, **_EAST) for p in _SIDE],
    "fly": _loop(_FLY),
    "fly_back": _loop(replace(_FLY, rear=True, lean=14, foot=(2.1, -0.4, -2.2)), 1, _DROOP),
    "fly_side": _loop(_GLIDE, 0.3, lift=1),
    "fly_side_e": _loop(replace(_GLIDE, **_EAST), 0.3, lift=1),
}
POSES = {name: p for stem, poses in _CYCLES.items() for name, p in _named(stem, poses).items()}
ANIMATIONS = {}
DIRECTIONS = {
    i: tuple(tuple(_named(stem + view, _CYCLES[stem + view])) for view in ("", "_back", "_side", "_side_e"))
    for i, stem in enumerate(("idle", "fly"))
}


def _rig(p):
    pitch = np.radians(p.lean)
    drop = (_NECK - 10.5) * (1 - np.cos(pitch))
    return Rig(_default_pose(torso_offset=(0, p.root, _LIFT + p.rise + drop), torso_rot=(p.lean, 0, 0),
                             grid_pad=(44, 52, 66)))


def _fur(d, p, y=None):
    """Fur tones. Rear poses pass depth `y` to keep the drawing's two-tone light behind the ears."""
    color = shade(d, _FUR, t=(0.93, 0.12, -0.6), light=(0, -0.35, 0.94))
    if not p.rear:
        return color
    back = shade(d, _BACK, t=(0.16, -0.06, -0.9), light=(0.95, 0, 0.3))
    return back if y is None else put(color, y > -1.5, back)


def _spline(points, steps=7):
    """Catmull-Rom samples through the control points."""
    pts = np.array(points, dtype=float)
    pts = np.vstack((2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]))
    out = []
    for a, b, c, d in zip(pts, pts[1:], pts[2:], pts[3:], strict=False):
        for t in np.arange(steps) / steps:
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return [*out, pts[-2]]


def _tail(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    rump = np.array(rig.world_of_torso((0, 0.5, 9.2)))
    path = _spline([rump, *(rump + np.multiply(q, (p.flip, 1, 1)) for q in p.tail)])
    n = len(path) - 1
    d = np.full_like(rig.X, 1e3)
    tip = np.full_like(rig.X, 1e3)
    for i, (a, b) in enumerate(zip(path, path[1:], strict=False)):
        seg = sd_capsule(*xyz, *a, *b, 1)
        if i / n < 0.85:
            d = np.minimum(d, seg)
        # The pale tuft swells, then closes to a point.
        if i / n > 0.79:
            u, v = (np.array((i, i + 1)) / n - 0.79) / 0.21
            tip = np.minimum(tip, sd_capsule(*xyz, *a, *b, *(1 + 0.1 * w - 0.6 * w * w for w in (u, v))))
    rig.col = put(rig.col, d <= 0, _fur(d, p))
    rig.col = put(rig.col, tip <= 0, shade(tip, _CREAM, light=(0, -0.35, 0.94)))


def _body(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    body = smin(sd_ellipsoid(x, y, z, 0, 0, 11.6, 3.7, 3.5, 2.9), sd_ellipsoid(x, y, z, 0, 0.1, 13.6, 2.9, 2.7, 1.8), 0.6)
    for side in (-1, 1):
        hip = np.array(rig.world_of_torso((side * 2, -0.2, 10.7)))
        foot = hip + np.multiply(p.foot, (side, 1, 1)) + (p.swing * p.flip, 0, 0)
        leg = sd_capsule(*xyz, *hip, *foot, 1.5, 1.05)
        body = smin(body, leg, 0.5)
    color = _fur(body, p, y)
    a = np.degrees(np.arctan2(abs(x) / 3.7, -y / 3.5))
    bib = np.hypot(a / 56, (z - 11.1) / 2.15)
    color = put(color, bib < 1, P["BOAR_KHAKI"])
    color = put(color, bib < (0.4 if p.lean > 20 else 0.78), P["CREAM"])
    rig.col = put(rig.col, body <= 0, color)


def _arms(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    neck = np.array(rig.world_of_torso((0, 0, _NECK)))
    for side in (-1, 1):
        shoulder, elbow, paw = (neck + np.multiply(q, (side, 1, 1)) for q in ((2.6, 0.1, -1.5), p.elbow, p.paw))
        arm = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.2, 1.1), sd_capsule(*xyz, *elbow, *paw, 1.1, 1), 0.3)
        rig.col = put(rig.col, arm <= 0, _fur(arm, p))
        tip = sd_ellipsoid(*xyz, *paw, 1.15, 1.15, 1.1)
        cut = Rig.along(*xyz, elbow, paw)
        rig.col = put(rig.col, (tip <= 0) & (cut > 0.75), shade(tip, _CREAM, light=(0, -0.35, 0.94)))


def _ears(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    for side in (-1, 1):
        near = side * p.flip if p.side else 0
        out, back = p.ear
        t = np.clip((z - _EAR[0]) / (_EAR[1] - _EAR[0]), 0, 1)
        cx = side * (3.75 - 0.5 * t + out * t * t)
        cy = -0.9 + 0.9 * t + near * (0.4 + 2 * t) + back * t * t
        face = np.radians(side * (12 + 40 * max(near, 0)))
        dx, dy = x - cx, y - cy
        u = dx * np.cos(face) + dy * np.sin(face)
        v = -dx * np.sin(face) + dy * np.cos(face)
        w = 2.5 * (1 - t)**0.7 + 0.15
        depth = 1.4 * (1 - t)**0.7 + 0.3
        ear = np.maximum((np.hypot(u / w, v / depth) - 1) * depth, np.maximum(_EAR[0] - z, z - _EAR[1]))
        inner = (abs(u) < w - 0.75) & (v < 0) & (t < 0.8)
        color = put(_fur(ear, p, y), t > 0.86, P["DOME_SH"])
        color = put(color, inner, P["CREAM"])
        color = put(color, inner & (side * u > w - 1.4), P["BOAR_KHAKI"])
        solid = (ear <= 0) & ~(inner & (v < 0.5 - depth))
        rig.col = put(rig.col, solid, color)


def _head(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.1, 18.2, 5.5, 4.2, 3.9)
    cheeks = sd_ellipsoid(ax, y, z, 3.1, -0.3, 16.9, 2.8, 3.3, 2.3)
    tuft = sd_capsule(ax, y, z, 4.4, 0, 17.3, 6, 0.3, 16.7, 1.3, 0.35)
    muzzle = sd_ellipsoid(ax, y, z, 0.8, -3.2, 15.9, 1.8, 1.4, 1.3)
    head = smin(smin(smin(skull, cheeks, 0.8), tuft, 0.5), muzzle, 0.5)
    if p.side:
        # The profile drawing has a pointed snout. The square corners beside it carry the
        # eyes under a pale lid, so the far eye never shows over the bridge.
        snout = sd_ellipsoid(x, y, z, 0, -3.4, 16.6, 1.9, 2.1, 2)
        head = np.minimum(smin(head, snout, 0.3), sd_round_box(x, y, z, 0, -2.65, 17.2, 2.5, 2.05, 1.85, 0.4))
    color = _fur(head, p, y)
    # Degrees round the head, so the mask and the eyes bend past the cheek.
    a = np.degrees(np.arctan2(ax / 5.5, -y / 4.2))
    wide = 48 if p.side else 33
    mask = np.minimum(np.hypot((a - 21) / wide, (z - 17.9) / 2.8), np.hypot(a / 48, (z - 16.4) / 2.1))
    color = put(color, mask < 1, P["BOAR_KHAKI"])
    color = put(color, mask < 0.82, P["CREAM"])
    color = put(color, (mask < 1) & (z > 19.3 - 0.012 * abs(a - 21)), P["BOAR_KHAKI"])
    eye = (y < -3) & (abs(ax - 2) < 0.5) if p.side else (y < 0) & (abs(ax - 1) < 0.5)
    eye &= abs(z - 17.5) < 0.9
    color = put(color, (y < 0) & (ax < 0.5) & (abs(z - 15.75) < 0.26), P["BOAR_DUN"])
    smile = 14.75 + 0.5 * (ax < 0.5)
    color = put(color, (y < 0) & (ax < 1.5) & (abs(z - smile) < 0.26), P["BOAR_KHAKI"])
    # The bridge stands one voxel proud, so a narrow front eye still shows edge-on.
    proud = 0 if p.side else 0.45 * ((y < 0) & (ax < 1.5) & (abs(z - 17.1) < 1.3))
    rig.col = put(rig.col, head <= proud, put(color, eye, P["EYE_PUPIL"]))


def build(char_name, pose_name):
    assert char_name == "puar"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _tail(rig, pose)
    _body(rig, pose)
    _arms(rig, pose)
    _ears(rig, pose)
    _head(rig, pose)
    return rig.finish().astype(np.uint8, copy=False)
