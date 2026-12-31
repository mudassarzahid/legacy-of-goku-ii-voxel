"""Namekian villager (CharacterDef 95): a calm, upright adult who blinks and walks.

Lengths are GBA pixels, facing -Y, his left at +X. Heights follow the drawing:
soles at 0, vest hem 4.5, scarf 12.5 to 17, eyes 18.5, crown 29.
"""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    cel_ramp_4,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sdf_light_and_crease,
    smin,
)

_SKIN = ramp("PIC_HI", "PIC_MID", "PIC_SH", "PIC_DEEP")
_CLOTH = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")
_SHIRT = ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_DEEP")
_SHOE = ramp("BOOT_MID", "BOOT_MID", "BOOT_SH", "BOOT_SOLE")
_ABOVE = (0, -0.25, 0.97)  # an even light keeps both halves of the skull alike

_REST = (6.1, 0.5, 10.6), (6.2, -0.4, 6.8)


@dataclass(frozen=True)
class Pose:
    rise: float = 0
    shift: float = 0
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    right: tuple = _REST  # elbow and hand in the torso's frame, X outward
    left: tuple = _REST
    lead: int = 0         # +1: his left foot is ahead
    passing: bool = False
    blink: bool = False
    sway: float = 0       # sideways swing of the hems, against the hips
    trail: float = 0      # the vest's tail streams behind
    droop: float = 0      # the antennae lag the head


def _walk(lead, passing):
    if passing:
        return Pose(shift=0.35 * lead, turn=(1, 2 * lead, lead), look=(0, 0, -lead), lead=lead,
                    passing=True, sway=0.45 * lead, trail=0.35, droop=0.5,
                    right=((6.1, 0.5 - 0.5 * lead, 10.6), (6.1, -0.4 - 0.9 * lead, 6.9)),
                    left=((6.1, 0.5 + 0.5 * lead, 10.6), (6.1, -0.4 + 0.9 * lead, 6.9)))
    ahead = (6.0, -1.7, 10.4), (4.9, -5.0, 7.8)
    behind = (6.1, 2.2, 10.8), (6.3, 3.6, 7.6)
    return Pose(rise=-1, turn=(3, 7 * lead, -1.5 * lead), look=(-2, 0, lead), lead=lead,
                sway=-0.7 * lead, trail=1, droop=-0.4,
                right=ahead if lead > 0 else behind, left=behind if lead > 0 else ahead)


# He stands still in the drawing. Only what hangs or closes moves with the blink.
_CALM = (6.1, 0.2, 10.6), (6.0, -1.0, 6.9)
POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, droop=0.7, right=_CALM, left=_CALM),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}
_STRIDE = ("walk_0", "walk_1", "walk_2", "walk_3")
ANIMATIONS = {0: ("idle_0", "idle_1")}
# The west drawings start on the other foot.
DIRECTIONS = {1: (_STRIDE, _STRIDE, _STRIDE[2:] + _STRIDE[:2], _STRIDE)}


def _drum(x, y, rx, ry):
    """Distance to an upright elliptical wall whose radii may vary with height."""
    return (np.hypot(x / rx, y / ry) - 1) * np.minimum(rx, ry)


def _rig(pose):
    rig = Rig(_default_pose(torso_offset=(pose.shift, 0, pose.rise), torso_rot=pose.turn,
                            head_rot=pose.look, grid_pad=(44, 44, 64)))
    for i, side in enumerate((-1, 1)):
        phase = side * pose.lead
        lift = 1.3 if pose.passing and phase < 0 else 0
        roll = 0.9 if pose.lead and not pose.passing and phase < 0 else 0
        reach = phase * (0.3 if pose.passing else 3.6)
        ankle = side * (2.3 if pose.lead else 2.9), 0.5 - reach + 0.8 * lift + 0.2 * roll, 1.5 + lift + roll
        hip = rig.world_of_torso((side * 2.2, 0.2, 7))
        knee = (hip[0] + ankle[0]) / 2, (hip[1] + ankle[1]) / 2 - 0.4 - 0.5 * lift - roll, 4.4 + 0.5 * lift
        toe = side * 0.65, -2.2, -0.45 - roll
        rig.legs[i] = hip, knee, ankle, toe, not (lift or roll)
        arm = pose.right if side < 0 else pose.left
        rig.arms[i] = tuple(rig.world_of_torso((side * x, y, z)) for x, y, z in ((5, 0.4, 12.8), *arm))
    return rig


def _legs(rig):
    x, y, z = xyz = rig.X, rig.Y, rig.Z
    for hip, knee, ankle, toe, planted in rig.legs:
        cuff = np.add(ankle, (0, 0.1, 1.1))
        leg = smin(sd_capsule(*xyz, *hip, *knee, 2.1, 1.95), sd_capsule(*xyz, *knee, *cuff, 1.95, 1.6), 0.4)
        color = shade(leg, _CLOTH, t=(0.5, -0.1, -0.7), light=_ABOVE)
        rig.col = put(rig.col, leg <= 0, put(color, z < cuff[2] - 0.9, P["NG_3"]))
        shoe = smin(sd_capsule(*xyz, *np.add(ankle, (0, 0.9, -0.3)), *np.add(ankle, toe), 1.4, 1.35),
                    sd_ellipsoid(*xyz, *ankle, 1.5, 1.6, 1.3), 0.4)
        color = shade(shoe, _SHOE, t=(0.5, 0.05, -0.75), light=_ABOVE)
        color = put(color, y > ankle[1] + 0.7, P["BOOT_SH"])
        if planted:
            shoe = np.maximum(shoe, -z)
            color = put(color, z < 0.5, P["BOOT_SOLE"])
        rig.col = put(rig.col, shoe <= 0, color)


def _robe(rig, pose):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    fall = np.clip((10 - z) / 7, 0, 1)
    x = x - 0.6 * pose.sway * fall
    lean = 0.35 * pose.lead * (not pose.passing) * fall * np.clip(x, -4, 4)  # the leading knee pushes the cloth out
    fold = np.cos(3.1 * (x - 1)) + 0.3 * x
    front = 4.0 + 0.2 * fall * fold + lean
    body = _drum(x, y, 4.2 + 1.0 * fall, np.where(y < 0, front, 3.8 - lean))
    body = np.maximum(body, np.maximum(z - 12.5, 2.6 + 0.8 * pose.trail - z))
    color = cel_ramp_4(fold - 0.4 * (z < 6), *_CLOTH, 0.85, 0.1, -0.7)
    color = put(color, z < 3.2 + 0.8 * pose.trail, P["NG_3"])
    rig.col = put(rig.col, body <= 0, color)
    # A short red shirt closed by a dark sash, seen through the open vest.
    shirt = np.maximum(body - 0.3, np.maximum(8 - z, z - 12))
    color = put(shade(shirt, _SHIRT, light=_ABOVE), z < 9, P["RED_DEEP"])
    color = put(color, (y < 0) & (abs(x) < 0.5) & (abs(z - 10) < 0.5), P["BANDANA_HI"])
    color = put(color, (y < 0) & (z > 9) & (abs(x) > 0.5), P["BANDANA_DEEP"])
    rig.col = put(rig.col, shirt <= 0, color)


def _vest(rig, pose):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    fall = np.clip((13 - z) / 9, 0, 1)
    x = x - pose.sway * fall**1.5
    back = 4.6 + (1.2 + 0.2 * pose.trail) * fall**1.6
    if not pose.passing:
        back = back + 1.1 * np.clip(-pose.lead * x / 2, 0, 1) * fall**1.6  # room for the trailing leg
    rx, ry = 4.9 + 1.2 * fall, np.where(y < 0, 4.9 + 0.3 * fall, back)
    outer = _drum(x, y, rx, ry)
    # The tail hangs a pixel lower than the fronts and lifts as it trails.
    hem = 4.3 - 0.8 * np.clip(y / 4, 0, 1) + 0.6 * pose.trail
    shell = np.maximum(np.maximum(outer, -_drum(x, y, rx - 1.2, ry - 1.2)), np.maximum(hem - z, z - 11.8))
    ax = abs(x)
    shell = np.maximum(shell, np.where(y < 0, 1.6 - ax, -1e3))
    drape = abs(ax - 3.8 - 0.12 * (8 - z)) < 0.75
    drape |= (y > -2.8) & (y < 1.5) & (np.cos(1.7 * y) > 0.3)
    color = np.where(drape & (z < 11), P["GEM_BLUE"], P["CB_MID"]).astype(np.uint8)
    # A narrow sheen down each front and flank, a broad one on the back, which the renderer lights less.
    behind = (y > 1.5) & (z < 13)
    sheen = (x / 3.9)**2 + ((z - 8) / 3.4)**2 < 1 + 0.2 * np.cos(2.6 * x)
    color = put(color, behind, np.where(sheen, P["BANDANA_B_MID"], P["GEM_BLUE"]))
    color = put(color, (y < -1) & (ax < 2.6), P["CB_SH"])
    color = put(color, z < hem + 1, P["CB_SH"])
    rig.col = put(rig.col, shell <= 0, color)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        wrist = np.add(elbow, 0.8 * np.subtract(hand, elbow))
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.75, 1.6)
        fore = sd_capsule(*xyz, *elbow, *wrist, 1.6, 1.3)
        arm = smin(upper, fore, 0.3)
        rig.col = put(rig.col, arm <= 0, shade(arm, _SKIN, light=_ABOVE))
        # Two raised muscle patches wrap the outside of the arm, with skin left in the elbow's crease.
        for a, b, lo, hi, limb in ((shoulder, elbow, -0.6, 0.8, upper), (elbow, wrist, 0.05, 0.95, fore)):
            t = Rig.along(*xyz, a, b)
            middle = np.add(a, 0.5 * np.subtract(b, a))
            out = side * (xyz[0] - middle[0]) + 0.9
            patch = np.maximum(limb - 0.35, np.maximum(np.maximum(lo - t, t - hi) * 3, -out))
            rib = np.mod((t - lo) / (hi - lo) * 3, 1)
            edge = ((t - (lo + hi) / 2) / (hi - lo) * 2.5)**2 + ((xyz[1] - middle[1] - (t - 0.5) * (b[1] - a[1])) / 1.35)**2 > 1
            color = np.where(rib < 0.55, P["BANDANA_HI"], P["ROSE"]).astype(np.uint8)
            rig.col = put(rig.col, patch <= 0, put(color, edge, P["BANDANA_DEEP"]))
        fist = sd_ellipsoid(*xyz, *hand, 1.5, 1.7, 1.55)
        thumb = np.add(hand, (-side * 0.8, -1.1, 0.4))
        fist = smin(fist, sd_capsule(*xyz, *thumb, *np.add(thumb, (0, -0.1, -0.9)), 0.6), 0.25)
        color = shade(fist, _SKIN, t=(0.5, -0.1, -0.8), light=_ABOVE)
        rig.col = put(rig.col, fist <= 0, color)


def _scarf(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = abs(x)
    ahead = np.clip(-y / 4, 0, 1) * np.clip(1 - (ax / 5.5)**2, 0, 1)
    behind = np.clip(y / 4.5, 0, 1) * np.clip(1 - (ax / 4)**2, 0, 1)
    # A roll that sinks well under the chin, over a looser fold ending in a point front and back.
    fold = np.hypot(_drum(x, y, 4.8, 4.3), 0.85 * (z - 12.7 + 0.8 * ahead + 0.9 * behind)) - 0.95
    roll = np.hypot(_drum(x, y, 4.9, 4.1), z - 14.4 + 1.3 * ahead) - 1.1
    # Its loose corners stand up behind the jaw.
    corner = sd_bezier_spike(ax, y, z, (4.8, 1.8, 14.4), (5.6, 2.8, 15.4), (6, 3.6, 17), 1.1, 0.95, 0.45, steps=6)
    roll = smin(roll, corner, 0.4)
    # Grey cloth with one white sheen in the middle of each side.
    sheen = (ax < np.where(y < 0, 1.6, 2.6)) | ((abs(y) < 1.3) & (ax < 5.6))
    color = shade(fold, ramp("NG_2", "NG_2", "NG_3", "NG_4"), light=_ABOVE)
    rig.col = put(rig.col, fold <= 0, put(color, sheen & (z > 11.8), P["NG_1"]))
    color = shade(roll, ramp("NG_1", "NG_2", "NG_3", "NG_4"), t=(0.75, 0, -0.6), light=_ABOVE)
    rig.col = put(rig.col, roll <= 0, put(color, sheen, P["WHITE_HI"]))


def _head(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = abs(x)
    # A tall egg from the front. In profile the skull swells out behind the ears.
    egg = sd_ellipsoid(x, y, z, 0, 0.7, 20.7, 6.1, 5.3, 8.2)
    swell = sd_ellipsoid(x, y, z, 0, 2.2, 23.2, 5.1, 5.1, 5.1)
    head = smin(egg, swell, 0.8)
    # Below the brow the face is a wedge, so each eye bends round the corner once.
    wedge = np.interp(ax, (0, 0.5, 2.5, 4.5, 6.3), (4.5, 4.2, 2.3, 0.6, -1.6))
    band = (z > 14) & (z < 20.6) & (y < 1)
    head = np.where(band, np.maximum(head, (-y - wedge) * 0.75), head)
    chin = sd_ellipsoid(x, y, z, 0, -2, 16, 2.7, 2.4, 1.5)
    nose = sd_capsule(x, y, z, 0, -4, 18.3, 0, -5.2, 17.5, 0.4, 0.85)
    brow = sd_capsule(ax, y, z, 0.8, -3.7, 21.4, 4.2, -2.2, 21.5, 0.8, 0.75)
    head = smin(smin(smin(head, chin, 0.8), brow, 0.5), nose, 0.4)
    light, curve = sdf_light_and_crease(head, light=_ABOVE)
    # The drawing keeps the back of the skull bright right down to the scarf.
    light += 0.3 * np.clip(curve, -0.4, 0.3) + 0.5 * np.clip((y - 1) / 5, 0, 1)
    color = cel_ramp_4(light, *_SKIN, 2, -0.55, -2)
    # The bright crown breaks into stripes, as drawn, so it never ends in a hard line like hair.
    stripe = np.where(np.floor(2 * z) % 2 < 1, 1.0, -1.0)
    sheen = z + stripe > 26 - 1.6 * np.clip((y + 2) / 4, 0, 1) + 0.09 * x**2
    sheen |= (y < 0) & (ax < 0.55 + 0.25 * (z > 23.5)) & (z > 21) & (z < 25)
    color = put(color, sheen, P["PIC_HI"])

    front = y < 0
    # Curled ridges round the antennae, the frown line, and a crease from temple to jaw.
    curl = np.hypot(ax - 2, 0.9 * (z - 23.4))
    lines = front & (abs(curl - 1.35) < 0.26) & ((ax < 2) | (z > 23.4))
    lines |= front & (ax < 0.9) & (abs(z - 25.4 - 0.4 * ax) < 0.27)
    lines |= front & (ax > 0.5) & (ax < 4.6) & (abs(z - 20.4) < 0.3)
    side = ax > 3.5
    lines |= side & (y > -2.8) & (y < 1) & (abs(z - 21.8 - 0.25 * y) < 0.3)
    lines |= side & (z > 16.8) & (z < 21.9) & (abs(y - 0.9 + 0.35 * (21.5 - z)) < 0.3)
    lines |= front & (ax > 1.5) & (ax < 2.8) & (abs(z - 17 + 0.6 * (ax - 1.5)) < 0.27)
    lines |= front & (ax < 1.1) & (abs(z - 16.1) < 0.26)
    color = put(color, lines, P["PIC_SH"])
    socket = front & (ax > 0.5) & (ax < 2.5)
    # The camera looks down, so the outer half, further back, needs lowering to look level.
    level = 19 - 0.5 * np.floor(ax - 0.5)
    if pose.blink:
        color = put(color, socket & (abs(z - level) < 1.1), P["PIC_MID"])
        color = put(color, socket & (abs(z - level + 0.7) < 0.27), P["PIC_DEEP"])
    else:
        eye = socket & (abs(z - level) < 1.1)
        color = put(color, eye, P["WHITE_HI"])
        color = put(color, eye & (z > level + 0.4), P["NG_2"])
        color = put(color, eye & (ax < 1.5), P["EYE_PUPIL"])
    neck = sd_capsule(x, y, z, 0, 0, 12.5, 0, 0, 16, 2.6)
    rig.col = put(rig.col, neck <= 0, P["PIC_SH"])
    rig.col = put(rig.col, head <= 0, color)

    ear = sd_bezier_spike(ax, y, z, (5.2, 1.5, 19.2), (6.4, 1.8, 20), (7.1, 2.3, 22), 1.4, 1.15, 0.45)
    color = shade(ear, _SKIN, t=(0.5, -0.2, -2), light=_ABOVE)
    hollow = (y < 1.4) & (abs(ax - 6.3 - 0.3 * (z - 20)) < 0.5) & (abs(z - 20) < 0.9)
    rig.col = put(rig.col, ear <= 0, put(color, hollow, P["PIC_SH"]))
    sink = pose.droop
    feeler = sd_bezier_spike(ax, y, z, (2, -3.2, 23.4), (2.1, -4.4, 24.3 - 0.4 * sink),
                             (2.3, -5, 24 - sink), 0.6, 0.45, 0.5, steps=8)
    rig.col = put(rig.col, feeler <= 0, shade(feeler, _SKIN, t=(0.6, 0, -2), light=_ABOVE))


def build(char_name, pose_name):
    assert char_name == "namekian_villager"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _robe(rig, pose)
    _vest(rig, pose)
    _arms(rig)
    _scarf(rig)
    _head(rig, pose)
    return rig.finish().astype(np.uint8, copy=False)
