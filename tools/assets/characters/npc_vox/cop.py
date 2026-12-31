"""Town police officer (CharacterDef 35). His left is +X, forward is -Y."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

_CLOTH = ramp("GEM_BLUE", "AZURE_SH", "CB_SH", "CB_DEEP")
_SKIN = ramp("SKIN_W_HI", "TAN_HI", "HAT_SH", "OCHRE_MID")
_SOFT = (0, -0.5, 0.87)


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    lead: int = 0
    passing: bool = False


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True),
    "walk_0": Pose(lead=1),
    "walk_1": Pose(lead=1, passing=True),
    "walk_2": Pose(lead=-1),
    "walk_3": Pose(lead=-1, passing=True),
}
ANIMATIONS = {0: ("idle_0", "idle_1")}
_LEFT = ("walk_0", "walk_1", "walk_2", "walk_3")
_RIGHT = _LEFT[2:] + _LEFT[:2]
# North starts with the left heel behind. The near hand swings forward
# first in both mirrored profiles, so the leading foot changes sides.
DIRECTIONS = {1: (_LEFT, _RIGHT, _RIGHT, _LEFT)}


def _rig(pose):
    lead = pose.lead
    passing = pose.passing
    shift = lead * (0.55 if passing else 0)
    bob = 1 if passing else 0
    swing = lead * (2 if passing else 8)
    # Keep the officer's gaze steady while the shoulders counter the stride.
    rig = Rig(_default_pose(torso_offset=(shift, 0, 1 + bob), torso_rot=(0, swing, 0),
                            head_offset=(-0.1 * shift, 0, 0), grid_pad=(32, 36, 58)))
    for i, side in enumerate((-1, 1)):
        phase = side * lead
        shoulder = rig.world_of_torso((4.65 * side, 0, 12.95))
        reach = phase * (0.4 if passing else 2.45)
        elbow = (5.9 * side + shift, 0.35 + reach * 0.55, 11.1 + bob)
        hand = (6 * side + shift, -0.55 + reach, 8.3 + bob + abs(reach) * 0.18)
        rig.arms[i] = shoulder, elbow, hand
        hip = (1.95 * side + shift, -0.48 * phase, 8.4 + bob)
        if passing:
            # Weight is on the foot that just stepped. The other heel folds up.
            lift = 1.65 if phase < 0 else 0
            knee = (2.18 * side + shift, -0.35 - lift, 5.65 + lift * 0.63)
            ankle = (2.13 * side, lift * 0.55, 2.45 + lift)
            toe = (0.35 * side, -1.95, -1.25 - lift * 0.52)
        elif lead:
            lift = 0.7 if phase < 0 else 0
            knee = (side * 2.25, -phase * 2.05 - 0.67, 5.24 + lift)
            ankle = (side * 2.25, -phase * 3.56, 2.45 + lift)
            toe = (side * 0.3, -1.96, -1.25 - lift * 0.76)
        else:
            lift = 0
            knee = (2.3 * side, -0.35, 5.2)
            ankle = (2.55 * side, 0, 2.45)
            toe = (side * 0.6, -2.05, -1.25)
        rig.legs[i] = hip, knee, ankle, toe, lift == 0
    return rig


def _legs(rig):
    x, y, z = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, planted in rig.legs:
        side = np.sign(hip[0])
        thigh = sd_capsule(x, y, z, *hip, *knee, 2.13, 1.86)
        t = Rig.along(x, y, z, knee, ankle)
        fold = np.abs(t + 0.08 * (x - knee[0]) * side - 0.64)
        calf = sd_capsule(x, y, z, *knee, *ankle, 1.86, 1.88)
        leg = smin(thigh, calf + np.maximum(0, 0.24 - 1.6 * fold), 0.28)
        fabric = shade(leg, _CLOTH, light=_SOFT, t=(0.31, -0.43, -0.75))
        fabric = put(fabric, ((x - knee[0]) * side < -1.28) | (t > 0.89), P["CB_DEEP"])
        fabric = put(fabric, (fold < 0.1) & (y < ankle[1]), P["CB_SH"])
        col = put(col, leg <= 0, fabric)

        heel = np.add(ankle, (0, 1.05, -1.2))
        tip = np.add(ankle, toe)
        u = Rig.along(x, y, z, heel, tip)
        h = z - heel[2] - u * (tip[2] - heel[2])
        leather = sd_capsule(x, y, h * 1.49, *heel[:2], 0, *tip[:2], 0, 1.86, 2.12)
        shoe = np.maximum(leather, -h - 1.25)
        if planted:
            shoe = np.maximum(shoe, -z)
        color = put(P["BOAR_DUN"], h > 0.18, P["BOAR_KHAKI"])
        shine = (u > 1.06) & (h > 0.76) & (np.abs(x - tip[0]) < 0.51)
        color = put(color, shine, P["WHITE_HI"])
        color = put(color, h < -0.78, P["TAN_DEEP"])
        col = put(col, shoe <= 0, color)
    rig.col = col


def _uniform(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    body = sd_round_box(x, y, z, 0, 0, 10.1, 4.12, 3.15, 4.12, 1.32)
    color = shade(body, _CLOTH, light=_SOFT, t=(0.33, -0.6, -0.86))
    color = put(color, (ax > 3.55) | (z < 7.1), P["CB_SH"])
    seam = (y < -2.5) & (ax < 0.52)
    color = put(color, seam, np.where(z > 9.0, P["FW_2"], P["CB_SH"]))
    folds = (y > 2.7) & (np.abs(z - 10.55 - 0.28 * ax) < 0.53) & (ax > 0.7)
    color = put(color, folds, P["GEM_BLUE"])
    col = put(rig.col, body <= 0, color)
    collar = sd_round_box(x, y, z, 0, -0.35, 13.95, 2.95, 2.78, 0.92, 0.8)
    col = put(col, collar <= 0, P["CB_DEEP"])
    lapel = (np.abs(ax - (z - 11.65) * 0.85) < 0.62) & (z > 12) & (y < -2.1)
    col = put(col, lapel & (body < 0.24), P["AZURE_SH"])
    badge = sd_round_box(x, y, z, 2.1, -3.1, 11.65, 1.13, 0.48, 0.96, 0.3)
    shield = (badge <= 0) & (np.abs(x - 2.1) < 1.25 + 0.68 * (z - 11.65))
    silver = put(P["NG_4"], z > 11.5, P["NG_2"])
    col = put(col, shield, put(silver, np.abs(x - 2.1) < 0.45, P["STEEL_HI"]))
    belt = sd_round_box(x, y, z, 0, 0, 9.05, 4.32, 3.45, 0.62, 0.5)
    color = put(P["BOAR_DUN"], z < 8.8, P["TAN_DEEP"])
    color = put(color, (y < -2) & (ax < 1.32), np.where(ax < 0.55, P["NG_2"], P["NG_4"]))
    col = put(col, belt <= 0, color)
    pouch = sd_round_box(x, y, z, 3.84, 1.94, 8.23, 0.81, 1.35, 1.56, 0.45)
    color = shade(pouch, RAMPS["brown"], light=_SOFT)
    color = put(color, z > 8.6, P["BOAR_DUN"])
    color = put(color, (np.abs(y - 1.82) < 0.32) & (np.abs(z - 8.85) < 0.29), P["NG_3"])
    rig.col = put(col, pouch <= 0, color)


def _arms(rig):
    x, y, z = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        u = Rig.along(x, y, z, shoulder, elbow)
        v = Rig.along(x, y, z, elbow, hand)
        upper = sd_capsule(x, y, z, *shoulder, *elbow, 1.52, 1.36)
        fore = sd_capsule(x, y, z, *elbow, *hand, 1.36, 1.25)
        fist = sd_round_box(x, y, z, *hand, 1.43, 1.56, 1.42, 0.95)
        thumb = sd_ellipsoid(x, y, z, hand[0] - side, hand[1] - 1.17, hand[2] + 0.45, 0.64, 0.73, 0.9)
        arm = smin(smin(upper, fore), smin(fist, thumb), 0.23)
        col = put(col, arm <= 0, shade(arm, _SKIN, light=_SOFT))
        sleeve = sd_capsule(x, y, z, *shoulder, *elbow, 2.12, 1.87)
        color = put(shade(sleeve, _CLOTH, light=_SOFT), u > 0.31, P["CB_DEEP"])
        col = put(col, (sleeve <= 0) & (u < 0.64), color)
        if side > 0:
            # The black strip moves with the wrist in the profile drawings.
            watch = (fore < 0.24) & (np.abs(v - 0.4) < 0.19)
            dial = (x > hand[0] + 1.2) & (np.abs(y - hand[1] - 0.54) < 0.62)
            col = put(col, watch, np.where(dial, P["NG_3"], P["HAIR_BASE"]))
    rig.col = col


def _head(rig, blink):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_round_box(x, y, z, 0, -0.14, 19.8, 5.58, 5.85, 5.57, 3.74)
    jaw = sd_ellipsoid(x, y, z, 0, -1.65, 16.42, 4.72, 4.32, 2.67)
    # A chamfer running from the bridge to each cheek lets the single
    # two-pixel eye turn through the corner and read in profile.
    cheek = smin(skull, jaw, 0.42)
    corner = -y + np.minimum(1.15 * ax, 3.48) - 7.07 - np.maximum(0, 17.45 - z)
    cheek = np.maximum(cheek, corner * 0.7)
    nose = sd_ellipsoid(x, y, z, 0, -5.91, 16.88, 0.72, 1.0, 0.64)
    face = smin(cheek, nose, 0.31)
    color = shade(face, _SKIN, t=(0.49, -0.03, -0.45), light=_SOFT)
    color = put(color, (z > 19.7) & (y < -3), P["HAT_SH"])
    eye = (y < -3.45) & (ax > 0.5) & (ax < 2.5)
    # Level the lids in the elevated view as the outer corners turn away.
    level = z + 0.42 * (ax - 1.5)
    brow = (y < -2.7) & (ax > 0.5) & (ax < 3.35) & (np.abs(level - 20.28) < 0.43)
    color = put(color, brow, P["EYE_BROW"])
    if blink:
        lid = np.abs(level - 18.58 + 0.32 * (ax - 1.5)**2) < 0.42
        color = put(color, eye & lid, P["EYE_PUPIL"])
    else:
        white = np.where(level > 19.35, P["NG_2"], P["EYE_WHITE"])
        pupil = np.where((z < 19) & (z > 18.5), P["NG_5"], P["EYE_PUPIL"])
        color = put(color, eye & (level >= 17.12) & (level < 19.9), np.where(ax < 1.5, pupil, white))
    smile = (ax < 1.12) & (y < -4) & (np.abs(z - 15.28 - 0.45 * x**2) < 0.28)
    col = put(rig.col, face <= 0, put(color, smile, P["TAN_SH"]))

    crop = sd_round_box(x, y, z, 0, 1.8, 19.5, 5.75, 4.25, 5.4, 3.3)
    line = np.maximum(14.78, 16.7 - 0.53 * y + 0.14 * ax)
    hair = np.maximum(crop, line - z)
    lock = sd_capsule(ax, y, z, 4.45, -2.6, 21.3, 5.11, -1.75, 17.5, 1.82, 0.77)
    hair = np.maximum(smin(hair, lock, 0.45), z + 0.12 * y - 21.87)
    col = put(col, hair <= 0, np.where(z < line + 0.75, P["HAIR_DEEP"], P["HAIR_BASE"]))
    ear = sd_ellipsoid(ax, y, z, 6, 0.17, 18.37, 1.48, 1.4, 1.94)
    color = shade(ear, _SKIN, light=_SOFT)
    color = put(color, (np.abs(z - 18.32) < 0.78) & (np.abs(y) < 0.65), P["OCHRE_MID"])
    rig.col = put(col, ear <= 0, color)


def _cap(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    # The crown rises above the badge and slopes down into the nape.
    h = z + 0.12 * y
    band = np.hypot(x, y * 1.02) - 6.38
    top = z + 0.32 * y
    peak = sd_ellipsoid(x, y, top, 0, 0, 23.8, 6.78, 6.42, 4.0)
    peak = np.maximum(peak, top - 27.01)
    crown = np.maximum(smin(peak, np.maximum(band, h - 23.9), 0.36), 21.52 - h)
    color = shade(peak, _CLOTH, t=(0.61, -0.4, -0.8), light=(0, -0.33, 0.94))
    color = put(color, h < 23.08, P["CB_DEEP"])
    col = put(rig.col, crown <= 0, color)
    pin = sd_round_box(x, y, h, 0, -6.21, 25.57, 1.44, 0.59, 1.45, 0.42)
    cross = (pin <= 0) & ((ax < 0.6) | (np.abs(h - 25.57) < 0.56))
    col = put(col, cross, np.where((ax < 0.6) & (h < 26.1), P["NG_1"], P["FW_2"]))
    bill = np.hypot(x / 5.06, (y + 5.43) / 4.26)
    rise = z - 23.58 + 0.16 * (y + 5.5) + 0.017 * x**2
    visor = (bill < 1) & (y < -3) & (np.abs(rise) < 0.81 - 0.26 * bill)
    leather = put(P["HAIR_DEEP"], rise > 0.1, P["DARK_DEEP"])
    glint = (np.abs(x + 2.1 - (y + 7) * 0.5) < 1.28) & (np.abs(y + 7.43) < 1.03)
    leather = put(leather, glint & (rise >= -0.2), np.where(bill < 0.76, P["NG_2"], P["NG_4"]))
    rig.col = put(col, visor, leather)


def build(char_name, pose_name):
    assert char_name == "cop"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _uniform(rig)
    _arms(rig)
    _head(rig, pose.blink)
    _cap(rig)
    return rig.finish()
