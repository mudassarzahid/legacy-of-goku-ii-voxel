"""Chiaotzu, CharacterDef 32. He never lands: z = 0 is his shadow and the feet hang above it.

Lengths are GBA pixels. The torso and head are drawn where the first front idle
frame puts them (soles 4.5 above the shadow, pompom top at 27.5).
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

_WHITE = ramp("WHITE_HI", "WHITE_HI", "NG_1", "NG_2")
_CAP = ramp("HAIR_MID", "HAIR_BASE", "HAIR_DEEP", "HAIR_DEEP")
_POMPOM = ramp("BANDANA_MID", "BANDANA_SH", "BANDANA_DEEP", "RED_SH")
_SASH = ramp("EYE_GLOW_RED", "BANDANA_SH", "BANDANA_DEEP", "RED_SH")
_SKY = ramp("BANDANA_B_HI", "CB_HI", "CB_HI", "BANDANA_B_MID")
_VIOLET = ramp("BLUE_HI", "BLUE_HI", "BLUE_HI", "JEAN_MID")
_GREEN = ramp("CG_MID", "CG_MID", "CG_SH", "CG_SH")
_TROUSERS = ramp("NG_6", "DARK_SH", "DARK_DEEP", "HAIR_DEEP")
_SOCK = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")


@dataclass(frozen=True)
class Pose:
    rise: float = 0      # the whole figure against the first front idle frame
    lean: float = 0      # torso pitch, head forward
    tug: float = 0       # cap pulled down over the brow
    head: tuple = (0, 0, 0)
    root: float = 0      # torso shift along Y
    elbow: tuple = (4.95, 0.35, 12.3)
    hand: tuple = (5.25, 0, 10.35)
    trail: float = 4     # legs swept back from the hip, in degrees
    leg: float = 3.4
    toe: float = 50      # degrees the slipper hangs below level
    hem: float = 1.5     # bare sock below the trouser
    split: tuple = (0, 0)  # one foot ahead of and above the other
    puff: tuple = (0, 0)   # pompom lag, back and up
    side: bool = False   # drawn in profile: the eye sits further round the cheek
    flip: int = 1


# The body sinks one pixel on the second frame. Hands, toes and pompom arrive late.
_UP = Pose()
_DOWN = replace(_UP, rise=-1, elbow=(5.05, 0.1, 12.7), hand=(5.4, -0.55, 11), toe=66, trail=7, puff=(0.25, 0.12))
# The rear drawing holds its height, so only the loose parts settle.
_REAR = replace(_DOWN, rise=0, hand=(5.35, -0.4, 10.7))
_PROFILE = dict(side=True, head=(0, 0.6, 0), split=(1.15, 0.55), elbow=(4.75, 1, 12.2), hand=(4.75, 0.5, 10.1))
_SIDE = (replace(_UP, **_PROFILE, rise=-1),
         replace(_DOWN, **{**_PROFILE, "hand": (4.9, -0.1, 10.5), "split": (1.5, 0.8)}, rise=-2))

_HOVER = Pose(rise=-1, lean=7, tug=0.6, head=(0, -0.5, 0), trail=12, leg=2.3, toe=25, hem=1.6,
              elbow=(5, 0.9, 12.3), hand=(5.35, 0.8, 10.5))
_GLIDE = Pose(rise=-2, lean=20, head=(0, -0.6, 0.35), root=0.1, trail=46, leg=4.5, toe=40, side=True,
              elbow=(4.75, 1.3, 12.2), hand=(4.7, 2.1, 10.9))


def _bob(base):
    """Middle rising, top, middle sinking, bottom: the ROM repeats the middle drawing."""
    def beat(rise, lag):
        (ex, ey, ez), (hx, hy, hz) = base.elbow, base.hand
        return replace(base, rise=base.rise + rise, trail=base.trail + 4 * lag,
                       toe=base.toe - 9 * lag, puff=(0.3 * abs(lag), -0.12 * lag),
                       elbow=(ex - 0.1 * lag, ey, ez - 0.2 * lag), hand=(hx - 0.15 * lag, hy + 0.2 * lag, hz - 0.5 * lag))
    return beat(0, 1), beat(1, 0.3), beat(0, -1), beat(-1, -0.3)


POSES = {
    "idle_0": _UP, "idle_1": _DOWN, "idle_2": _REAR,
    **{f"idle_side_{i}": p for i, p in enumerate(_SIDE)},
    **{f"idle_side_e_{i}": replace(p, flip=-1) for i, p in enumerate(_SIDE)},
    **{f"hover_{i}": p for i, p in enumerate(_bob(_HOVER))},
    **{f"glide_{i}": p for i, p in enumerate(_bob(_GLIDE))},
}


def _cycle(stem, count):
    return tuple(f"{stem}_{i}" for i in range(count))


ANIMATIONS = {}
DIRECTIONS = {
    0: (("idle_0", "idle_1"), ("idle_0", "idle_2"), _cycle("idle_side", 2), _cycle("idle_side_e", 2)),
    1: (_cycle("hover", 4), _cycle("hover", 4), _cycle("glide", 4), _cycle("glide", 4)),
}


def _rig(p):
    rig = Rig(_default_pose(torso_offset=(0, p.root, p.rise), torso_rot=(p.lean, 0, 0), head_offset=p.head,
                            grid_pad=(44, 44, 66)))
    sweep, dip = np.radians(p.trail), np.radians(p.toe)
    for i, side in enumerate((-1, 1)):
        near = side * p.flip
        rig.arms[i] = tuple(rig.world_of_torso((side * x, y, z)) for x, y, z in ((3.7, 0.1, 13.6), p.elbow, p.hand))
        hip = rig.world_of_torso((side * 1.95, 0.1, 9.6))
        stretch = p.leg - max(0, near) * p.split[1]
        reach = np.array((side * 0.45, np.sin(sweep) * stretch - near * p.split[0], -np.cos(sweep) * stretch))
        knee = np.add(hip, reach * 0.5) - (0, 0.45, 0)
        toe = (0, -0.8 * np.cos(dip), -0.4 - 0.7 * np.sin(dip))
        rig.legs[i] = hip, tuple(knee), tuple(np.add(hip, reach)), toe, False
    return rig


def _legs(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    cloth = sd_ellipsoid(rig.Tx, rig.Ty, rig.Tz, 0, 0.1, 9.9, 4.1, 2.9, 1.5)
    for hip, knee, ankle, toe, _ in rig.legs:
        down = (Rig.along(*xyz, knee, ankle) - 1) * np.linalg.norm(np.subtract(ankle, knee))
        sock = np.maximum(sd_capsule(*xyz, *knee, *ankle, 1.6, 1.6), down)
        rig.col = put(rig.col, sock <= 0, shade(sock, _SOCK))
        shoe = sd_capsule(*xyz, *np.add(ankle, (0, 0.2, -0.55)), *np.add(ankle, toe), 1.05, 0.9)
        rig.col = put(rig.col, shoe <= 0, shade(shoe, _TROUSERS, t=(0.75, 0.2, -0.3)))
        leg = smin(sd_capsule(*xyz, *hip, *knee, 2.15, 2.1), sd_capsule(*xyz, *knee, *ankle, 2.1, 1.8), 0.4)
        # The baggy trouser ends in a flat hem above the sock.
        leg = np.maximum(leg, down + p.hem)
        cloth = smin(cloth, leg, 0.35)
    rig.col = put(rig.col, cloth <= 0, shade(cloth, _TROUSERS, t=(0.42, -0.05, -0.55)))


def _torso(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    shirt = sd_round_box(x, y, z, 0, 0, 12.6, 3.75, 2.75, 2.5, 1.2)
    color = shade(shirt, _VIOLET)
    panel = (abs(x) < 2.35) & (z < 14.4)
    color = put(color, panel & (y < 0), shade(shirt, _SKY))
    color = put(color, panel & (y > 0) & (z < 13.4), P["CB_HI"])
    col = put(rig.col, shirt <= 0, color)
    sash = sd_round_box(x, y, z, 0, 0, 11.3, 4.05, 3.05, 1.05, 0.7)
    color = shade(sash, _SASH)
    color = put(color, (abs(x) < 1.6) & (y < 0) & (z > 11.3), P["EYE_GLOW_RED"])
    color = put(color, abs(z - 11.2 - 0.12 * x) < 0.18, P["BANDANA_DEEP"])
    rig.col = put(col, sash <= 0, color)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    for shoulder, elbow, hand in rig.arms:
        sleeve = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.35, 1.3), sd_capsule(*xyz, *elbow, *hand, 1.3, 1.0), 0.3)
        col = put(rig.col, sleeve <= 0, shade(sleeve, _WHITE))
        fist = sd_ellipsoid(*xyz, *hand, 1.2, 1.25, 1.2)
        col = put(col, fist <= 0, shade(fist, _WHITE))
        along = Rig.along(*xyz, elbow, hand)
        cuff = np.maximum(sd_capsule(*xyz, *elbow, *hand, 1.5, 1.42), abs(along - 0.2) * 2 - 0.85)
        rig.col = put(col, cuff <= 0, shade(cuff, _GREEN))


def _head(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.3, 19.6, 4.9, 4.7, 5.2)
    # An upright drum keeps the doll face smooth. Its curve lets the narrow front eyes show edge-on.
    drum = (np.hypot(x / 4.95, (y + 0.1) / 4.85) - 1) * 4.9 + 2.2
    face = np.hypot(np.maximum(drum, 0), np.maximum(abs(z - 18.2) - 1.6, 0)) - 2.2
    face = smin(face, skull, 0.5)
    color = put(shade(face, _WHITE, t=(0.3, -0.1, -0.5)), y < -2, P["WHITE_HI"])
    # Angle around the head: one mark bends past the corner of the face.
    a = np.degrees(np.arctan2(ax, -y))
    up = 0.3 if p.side else 0
    centre = 70 if p.side else 46
    blush = ((a - centre) / 24)**2 + ((z - 17.1 - up) / 1.6)**2
    color = put(color, blush < 1, P["SNOUT_HI"])
    color = put(color, (blush < 1) & (a > centre - 9), P["BANDANA_MID"])
    color = put(color, (blush < 1) & (a > centre + 7), P["BANDANA_DEEP"])
    eye = (y < 0) & (ax > 2.5) & (ax < 3.5) if p.side else (y < 0) & (ax > 0.5) & (ax < 1.5)
    brow = (a > 24) & (a < 55) if p.side else (y < 0) & (ax > 1) & (ax < 2.5)
    color = put(color, brow & (abs(z - 21 - up) < 0.3), P["NG_3"])
    color = put(color, eye & (abs(z - 18.25 - up) < 1.25), P["EYE_PUPIL"])
    color = put(color, (y < 0) & (ax < 0.5) & (abs(z - 15.75) < 0.26), P["SNOUT_SH"])
    col = put(rig.col, face <= 0, color)

    ear = sd_ellipsoid(ax, y, z, 5.3, 1.3, 17.8, 1.3, 1.2, 1.6)
    color = put(shade(ear, _WHITE), (ax > 5.6) & (np.hypot(y - 1, z - 17.8) < 0.7), P["NG_3"])
    col = put(col, ear <= 0, color)

    # The brim runs level over the brow, then down to the nape.
    brim = z + p.tug - np.minimum(20.6 - 0.66 * y - 0.02 * y * y, 22.6)
    dome = sd_ellipsoid(x, y, z, 0, 0.3, 20, 5.65, 5.5, 5.8)
    cap = np.maximum(dome, -brim * 0.8)
    roll = np.maximum(dome - 0.22, (abs(brim - 0.55) - 0.5) * 0.8)
    col = put(col, cap <= 0, shade(cap, _CAP, t=(0.8, 0.1, -0.4), light=(0, -0.35, 0.94)))
    col = put(col, roll <= 0, P["HAIR_MID"])
    back, lift = p.puff
    puff = sd_ellipsoid(x, y, z, 0, 2.9 + back, 24.95 + lift, 2.4, 2.4, 2.4)
    rig.col = put(col, puff <= 0, shade(puff, _POMPOM, t=(0.8, 0.1, -0.35)))


def build(char_name, pose_name):
    assert char_name == "chiaotzu"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig, pose)
    _torso(rig)
    _arms(rig)
    _head(rig, pose)
    return rig.finish().astype(np.uint8, copy=False)
