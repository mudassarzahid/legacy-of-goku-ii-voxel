"""The dog mayor (CID 89), in GBA pixels about the midpoint of his shoes."""

from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, put, ramp, shade
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    stance: int = 0
    lead: int = 0
    passing: bool = False
    alarm: int = 0
    marks: tuple = ()

    @property
    def rise(self):
        return int(self.passing or self.alarm >= 3)

    @property
    def shift(self):
        return self.lead * 0.5 if self.passing else 0


def _series(stem, *poses):
    keys = tuple(f"{stem}_{i}" for i in range(len(poses)))
    POSES.update(zip(keys, poses, strict=True))
    return keys


POSES = {}
_IDLE = _series("idle", Pose(), Pose(blink=True))
_WEST = _series("idle_w", Pose(stance=-1), Pose(True, -1))
_EAST = _series("idle_e", Pose(stance=1), Pose(True, 1))
_WALK = _series("walk", *(Pose(lead=foot, passing=passing) for foot in (1, -1) for passing in (False, True)))


def _startle(stem, stance, marks):
    return _series(stem, *(Pose(stance=stance, alarm=i, marks=marks if i < 4 else ()) for i in range(1, 5)))


_SOUTH = _startle("startled", 0, (1, 0))
_NORTH = _series("startled_n", *(Pose(alarm=i, marks=(-1, 0)) for i in range(1, 4))) + _SOUTH[3:]
ANIMATIONS = {0: _IDLE, 1: _WALK, 4: _SOUTH}
DIRECTIONS = {
    0: (_IDLE, ("idle_0", "idle_0"), _WEST, _EAST),
    # The near foot trails on the first beat of both profile drawings.
    1: (_WALK, _WALK, _WALK[2:] + _WALK[:2], _WALK),
    4: (_SOUTH, _NORTH, _startle("startled_w", -1, (0, 1)), _startle("startled_e", 1, (0, 1))),
}

_FUR = ramp("HAT_SH", "OCHRE_MID", "TAN_MID", "HAT_DEEP")
_PAW = ramp("OCHRE_HI", "HAT_SH", "TAN_MID", "HAT_DEEP")
_EDGE = ramp("TAN_MID", "HAT_DEEP", "OCHRE_SH", "BROWN_SH")
_BLUE = ramp("GEM_BLUE", "CB_MID", "CB_MID", "CB_SH")
_CUFF = ramp("GEM_BLUE", "GEM_BLUE", "CB_MID", "CB_DEEP")
_GREY = ramp("BOAR_GREY", "NG_3", "NG_4", "NG_5")
_SHOE = ramp("TAN_MID", "HAT_DEEP", "OCHRE_SH", "CHESTNUT_DEEP")


def _tone(d, colors):
    return shade(d, colors, light=(0, -0.25, 1), t=(0.8, 0.1, -0.55))


def _legs(v, pose):
    for side in (-1, 1):
        col, x, y, z = v.region((side * 2.4, 0, 4), (3, 7, 5))
        lead = side * pose.lead
        lift = roll = 0
        # Only the far shoe advances in profile, preserving the heel radius.
        foot = -1.5 if side * pose.stance > 0 else 0.5
        if pose.passing:
            foot = 1.15 if lead < 0 else -0.3
            lift = 1.37 if lead < 0 else 0
            roll = 0.23 if lead < 0 else 0
        elif lead:
            foot = -lead * 2.92
            roll = 0.18 if lead < 0 else -0.06
        height = z - lift - roll * (y - foot + (3 if roll > 0 else -1.75))
        hip = 7.6 + pose.rise
        t = np.clip((hip - z) / (hip - 2.6 - lift), 0, 1)
        knee = foot * t - (0.25 + lift) * 4 * t * (1 - t)
        leg = sd_round_box(x - pose.shift * (1 - t), y - knee, z, side * 2.25, 0,
                           (hip + 2.7 + lift) / 2, 2.06, 2.35, (hip - 1.2 - lift) / 2, 1.05)
        cloth = _tone(leg, _GREY)
        cloth = put(cloth, (height < 3.55) | (np.abs(x) < 0.6), P["NG_6"])
        cloth = put(cloth, (np.abs(x - side * 2.7) < 0.35) & (y < 0) & (z > 4), P["BOAR_GREY"])
        v.paint(col, leg, cloth)
        shoe = sd_round_box(x, y, height, side * 2.8, foot - 0.55, 1.35, 2.32, 3.02, 1.5, 1.04)
        leather = _tone(shoe, _SHOE)
        glint = (np.abs(x - side * 2.8) < 0.87) & (y < foot - 2.5) & (height > 1.45)
        leather = put(leather, glint, P["OCHRE_HI"])
        v.paint(col, shoe, put(leather, height < 0.55, P["CHESTNUT_DEEP"]))


def _jacket(v, pose):
    col, x, y, z = v.region((0, 0, 10), (6, 5, 5))
    x, z = x - pose.shift, z - pose.rise
    y = y - x * pose.lead * (0.04 if pose.passing else 0.14)
    ax = np.abs(x)
    body = sd_round_box(x, y, z, 0, 0, 10.1, 4.68, 3.66, 2.7, 1.72)
    color = _tone(body, _BLUE)
    color = put(color, (z > 9.3) & (y < -2.6), P["GEM_BLUE"])
    fold = np.abs(x + 0.85 * (z - 10) - 0.65)
    color = put(color, (y > 2.75) & (fold < 0.83) & (z > 8.6), P["GEM_BLUE"])
    color = put(color, z < 8, P["CB_DEEP"])
    lapel = (y < -2.6) & (ax < 2.15 + 0.35 * (z - 9)) & (z > 8.5)
    color = put(color, lapel, P["CB_MID"])
    bib = sd_round_box(x, y, z, 0, -3.58, 10.1, 1.54, 0.61, 2.13, 0.33)
    body = np.minimum(body, bib)
    color = put(color, bib <= 0, P["WHITE_HI"])
    belt = (z < 8.05) & (y < -2.6) & (ax < 1.58)
    color = put(color, belt, np.where(ax < 0.57, P["NG_2"], P["NG_6"]))
    v.paint(col, body, color)
    sway = -pose.lead * (0.12 if pose.passing else -0.05)
    tie = sd_round_box(x + sway * (12 - z), y, z, 0, -4.23, 10.05, 0.63, 0.59, 1.85, 0.28)
    v.paint(col, tie, np.where(z > 11, P["BANDANA_HI"], P["EYE_GLOW_RED"]))


def _arms(v, pose):
    for side in (-1, 1):
        reach = side * pose.lead * (0.5 if pose.passing else 1.65)
        shoulder = (side * 4.2 + pose.shift, reach * 0.36, 11.6 + pose.rise)
        if pose.alarm >= 3:
            elbow = (side * 6.05, 0.35, 13.77)
            v.bar(shoulder, elbow, 1.77, _BLUE, 1.62)
            v.bar(elbow, (side * 5.94, -0.4, 15.43), 1.62, _CUFF, 1.78)
            v.oval((side * 5.89, -0.78, 17.15), (1.62, 1.98, 2.06), _FUR)
            for i in range(3):
                y = -2.0 + i * 1.16
                v.bar((side * 6.65, y, 17.72), (side * 5.42, y, 19.34 - 0.23 * (i - 1)**2),
                      0.64, _PAW, 0.55)
            v.oval((side * 5.47, -2.5, 16.95), (0.94, 0.84, 1.38), _PAW)
        else:
            hand = side * 5.82 + pose.shift
            high = 8.04 + pose.rise + max(0, -reach) * 0.37
            v.bar(shoulder, (hand, reach * 0.8, high + 1.71), 1.69, _BLUE, 1.57)
            v.oval((hand, reach - 0.55, high), (1.61, 2.03, 1.9), _FUR)
            v.oval((hand - side * 0.6, reach - 1.97, high + 0.58), (0.85, 0.82, 0.97), _PAW)


def _head(v, pose):
    col, x, y, z = v.region((0, 0, 17), (8, 8, 7))
    x, z = x - pose.shift, z - pose.rise
    ax = np.abs(x)
    crown = sd_ellipsoid(x, y, z, 0, 0.13, 17.25, 4.85, 5.05, 4.84)
    cheeks = sd_round_box(x, y, z, 0, 0.06, 15.92, 4.53, 4.91, 4.37, 3.74)
    head = smin(crown, cheeks, 1.68)
    head = np.maximum(head, y - 5.31 + 0.077 * (z - 16.9)**2 + 0.094 * ax**2)
    # A shallow ridge carries each single eye around the corner into profile.
    brow = sd_round_box(x, y, z, 0, -3.4, 17.42, 3.69, 2.61, 2.44, 1.66)
    head = smin(head, brow, 0.46)
    corner = np.maximum(0, ax - 1)
    head = -smin(-head, np.maximum(y + 5.57 - corner, y + 3.7), 0.34)
    fur = _tone(head, _FUR)
    fur = put(fur, (y > 1.2) & (z > 15) & (z < 20.25), P["OCHRE_MID"])
    sheen = (ax / 2.16)**2 + ((z - 19.9 + 0.34 * ax) / 1.38)**2
    fur = put(fur, (y > 2.9) & (sheen < 1), P["HAT_SH"])
    fur = put(fur, (z < 14.3) | ((ax > 3.5) & (z < 17)), P["HAT_DEEP"])
    mask = (y < -3.65) & (ax < 3.45) & (z > 15.5) & (z < 19.8 - 0.36 * (ax - 1.7)**2)
    fur = put(fur, mask, P["OCHRE_HI"])
    lid = 18.58 - 0.52 * corner
    eye = (y < -4) & (ax > 0.5) & (ax < 2.5) & (z > lid - 2.05) & (z < lid)
    lower = z < lid - 0.92
    if pose.alarm:
        fur = put(fur, eye, P["EYE_WHITE"])
        fur = put(fur, eye & (z > lid - 0.63) & (ax > 1.5), P["NG_2"])
        fur = put(fur, eye & lower & (ax < 1.5), P["EYE_PUPIL"])
    elif pose.blink:
        fur = put(fur, eye & ~lower, P["EYE_PUPIL"])
    else:
        fur = put(fur, eye, P["EYE_PUPIL"])
        fur = put(fur, eye & lower & (ax > 1.5), P["EYE_WHITE"])
    v.paint(col, head, fur)

    muzzle = sd_round_box(x, y, z, 0, -4.3, 13.72, 2.92, 2.26, 2.28, 1.78)
    v.paint(col, muzzle, _tone(muzzle, _FUR))
    if pose.alarm:
        mouth = sd_ellipsoid(x, y, z, 0, -6.39, 12.9, 0.61, 0.59, 0.71)
        v.paint(col, mouth, P["EYE_PUPIL"])
    nose = sd_round_box(x, y, z, 0, -6.72, 15.18, 1.52, 0.88, 0.53, 0.44)
    v.paint(col, nose, np.where((z > 15.15) & (y > -7.05), P["DARK_SH"], P["EYE_PUPIL"]))
    whiskers = sd_capsule(ax, y, z, 0.2, -6.78, 14.13, 1.42, -6.71, 14.13, 0.57)
    tips = sd_capsule(ax, y, z, 1.35, -6.71, 14, 2.28, -5.87, 12.95, 0.58, 0.48)
    v.paint(col, smin(whiskers, tips, 0.23), np.where(ax < 1.6, P["WHITE_HI"], P["NG_1"]))


def _ears(v, pose):
    col, x, y, z = v.region((0, 0, 17), (9, 7, 7))
    x, z = x - pose.shift, z - pose.rise
    ax = np.abs(x)
    if pose.alarm >= 3:
        # The tips flip up and back, above the paws in front of the ear folds.
        root = sd_capsule(ax, y * 0.67, z, 4.05, 0.74, 17.84, 5.44, 1.06, 18.59, 1.51, 1.72)
        tip = sd_capsule(ax, y * 0.7, z, 5.67, 1.18, 18.7, 6.74, 1.46, 20.86, 1.56, 1.17)
        ear = smin(root, tip, 0.52)
        color = _tone(ear, _EDGE)
        color = put(color, z > 19.98, P["TAN_MID"])
        color = put(color, z > 21.05, P["OCHRE_HI"])
        v.paint(col, ear, color)
        return
    # Carry the folds with the skull. The tips are still swinging on the passing beat.
    lag = np.clip((17 - z) / 6, 0, 1)
    y = y + lag * np.sign(x) * pose.lead * (1.53 if pose.passing else -0.55)
    ax = ax + lag * np.sign(x) * pose.shift
    z = z + lag * (0.49 if pose.passing else -0.28 * abs(pose.lead))
    fold = sd_capsule(ax, y * 0.77, z, 4, 0.48, 17.54, 5.62, 0.12, 16.4, 1.38, 1.43)
    flap = sd_ellipsoid(ax - (16 - z) * 0.21, y, z, 5.44, 0.1, 14.48, 1.49, 2.65, 3.55)
    ear = smin(fold, flap, 0.57)
    color = _tone(ear, _EDGE)
    inside = (np.abs(y - 0.3) < 2.1) & (z > 12.25) & (z < 17.82) & (ax > 5.2)
    color = put(color, inside, P["TAN_MID"])
    color = put(color, inside & (y < -0.35) & (z > 14.25), P["OCHRE_HI"])
    v.paint(col, ear, color)


_TICKS = (
    ((3, 27, 3, 28.2), (5, 26, 5.65, 27), (6.2, 24.3, 7, 25)),
    ((3, 27, 3.6, 29), (5, 25.9, 6.65, 28), (6.2, 24.3, 7.9, 25.2)),
    ((4, 28.65, 4, 28.65), (7.2, 27.8, 8, 28.7), (8, 24.8, 8, 24.8)),
)


def build(char_name, pose_name):
    assert char_name == "mayor_dog"
    pose = POSES[pose_name]
    v = Volume((64, 40, 40))
    _legs(v, pose)
    _jacket(v, pose)
    _head(v, pose)
    _ears(v, pose)
    _arms(v, pose)
    if pose.marks:
        dx, dy = pose.marks
        for a, z, b, top in _TICKS[pose.alarm - 1]:
            v.bar((dx * a, dy * a, z), (dx * b, dy * b, top), 0.52, P["EYE_WHITE"])
    return v.col
