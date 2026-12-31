"""Town boys (CharacterDefs 21 and 22). Dimensions in GBA pixels."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Outfit:
    hair: tuple
    tee: tuple
    pants: tuple


_OUTFITS = {
    "boy_brown": Outfit(ramp("HAT_SH", "TAN_MID", "BROWN_MID", "CHESTNUT_SH"),
                        ramp("WHITE_HI", "NG_1", "NG_3", "NG_4"),
                        ramp("GEM_BLUE", "JEAN_MID", "JEAN_SH", "MF_NAVY")),
    "boy_red": Outfit(ramp("SSJ_HI_B", "TAN_HI", "HAT_DEEP", "CHESTNUT_SH"),
                      ramp("EYE_GLOW_RED", "BANDANA_SH", "BANDANA_DEEP", "RED_SH"),
                      ramp("GEM_BLUE", "CB_MID", "CB_SH", "CB_DEEP")),
}
_SKIN = ramp("SKIN_HI", "SKIN_MID", "SKIN_SHADE", "SKIN_EAR")


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    lift: float = 0
    shift: float = 0
    fringe: float = 0
    lead: int = 0
    passing: bool = False
    startle: int = 0
    view: str = ""
    pitch: float = -11

    @property
    def raised(self):
        return self.startle >= 3


def _step(lead, passing):
    if passing:
        return Pose(lead=lead, passing=True, lift=1, shift=0.5 * lead, fringe=-0.3)
    return Pose(lead=lead, fringe=0.24)


def _reaction(view, i):
    return Pose(startle=i + 1, view=view, lift=(0, 0, 1, 1)[i],
                fringe=(0.12, -0.07, -0.31, 0)[i], pitch=(-12, -14, -12, -12)[i])


def _cycle(stem):
    return tuple(f"{stem}_{i}" for i in range(4))


POSES = {"idle_0": Pose(), "idle_1": Pose(blink=True, fringe=-0.26)}
_WALK = _cycle("walk")
_REVERSE = _WALK[2:] + _WALK[:2]
for index, name in enumerate(_WALK):
    POSES[name] = _step(1 if index < 2 else -1, index % 2 == 1)

# In profile the flashes trail behind the head. North still draws them on
# screen right, so the marks move to the opposite shoulder.
_FRONT, _BACK, _SIDE = map(_cycle, ("startled", "startled_back", "startled_side"))
for view, names in (("front", _FRONT), ("back", _BACK), ("side", _SIDE)):
    for index, name in enumerate(names):
        POSES[name] = _reaction(view, index)

ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    1: (_WALK, _REVERSE, _REVERSE, _WALK),
    4: (_FRONT, _BACK, _SIDE, _SIDE),
}


def _face(rig, pose):
    x, y, z = rig.X - pose.shift, rig.Y, rig.Z - pose.lift
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0, 12.21, 5.19, 4.93, 5.09)
    cheeks = sd_round_box(x, y, z, 0, -0.54, 11.48, 4.68, 3.65, 3.56, 3.35)
    jaw = sd_ellipsoid(x, y, z, 0, -0.92, 9.41, 3.84, 3.18, 1.93)
    head = smin(smin(skull, cheeks, 0.6), jaw, 0.55)
    # A single diagonal surface gives each column the same width in front
    # and in profile. The central skin bridge occupies two voxels.
    bevel = np.clip(ax - 0.5, 0, 2) + 0.23 * np.maximum(ax - 2.5, 0)
    plane = -3.98 + bevel
    head = np.maximum(head, plane - y)
    nose = sd_ellipsoid(x, y, z, 0, -4.07, 10.34, 0.53, 0.71, 0.42)
    head = smin(head, nose, 0.28)
    skin = np.where((y < -0.75) & (z > 7.72), _SKIN[0], _SKIN[1]).astype(np.uint8)
    eye = (ax > 0.5) & (ax < 2.5) & (y < -1.55) & (z > 9.5) & (z < (12.5 if pose.startle else 12))
    if pose.blink:
        skin = put(skin, eye & (z < 10), P["BLINK_LASH"])
    elif pose.startle:
        skin = put(skin, eye, P["EYE_WHITE"])
        ink = "CHESTNUT_SH" if pose.view == "side" and pose.startle == 1 else "EYE_PUPIL"
        dot = (ax > 1) & (ax < 1.5) & (np.abs(z - 11) < 0.5)
        skin = put(skin, eye & dot, P[ink])
    else:
        skin = put(skin, eye, P["EYE_WHITE"])
        skin = put(skin, eye & (ax < 1.5), P["EYE_PUPIL"])
    lip = (y < -3.1) & (ax < 0.6) & (z > 8.5) & (z < (9.5 if pose.startle else 9))
    skin = put(skin, lip, P["SHOUT_IN" if pose.startle else "MOUTH"])
    rig.col = put(rig.col, head <= 0, skin)
    ear = sd_ellipsoid(ax, y, z, 5.32, 0.58, 10.98, 1.22, 1.29, 1.4)
    inner = (ax > 5.94) & (np.hypot(y - 0.55, z - 10.96) < 0.56)
    color = np.where(inner, _SKIN[1], _SKIN[0]).astype(np.uint8)
    rig.col = put(rig.col, ear <= 0, color)


def _bowl(rig, pose, hair):
    x, y, z = rig.X - pose.shift, rig.Y, rig.Z - pose.lift
    ax = np.abs(x)
    # The crown flattens into the sides before the cut rolls in under the ears.
    levels = (7, 9, 10.5, 12, 14, 16, 17.5, 18.5, 19.5, 20, 21)
    width = np.interp(z, levels, (1.9, 3.58, 4.85, 5.75, 6.52, 6.24, 5.5, 4.82, 3.47, 1.89, 0))
    depth = np.interp(z, levels, (2, 4.07, 4.98, 5.76, 6.25, 6.11, 5.58, 4.78, 3.38, 1.95, 0))
    centre = np.interp(z, levels, (1.3, 1.28, 1.21, 0.68, 0.28, 0.22, 0.26, 0.3, 0.31, 0.35, 0))
    radius = np.hypot(x, y - centre)
    angle = np.arctan2(x, centre - y)
    rim = np.hypot(width * np.sin(angle), depth * np.cos(angle))
    # The front locks end at different heights. A short point dips into
    # the gap between the eyes, with the longer side locks ahead of the ears.
    fringe = np.interp(x, (-7, -5, -4, -3, -2, -1, 0, 0.6, 1.8, 2.8, 4, 5, 7),
                       (11.9, 14.1, 12.95, 14.43, 13.32, 14.42, 12.28, 14.4, 13.65, 14.52, 13.04, 14.11, 12.1))
    fringe += pose.fringe + (-11 - pose.pitch) * 0.07
    fringe += np.clip((-y - 2.4) / 1.6, 0, 1) * np.clip((ax - 0.27) * 2.3, 0, 0.59)
    nape = np.interp(x, (-6, -5, -4, -3, -2, -0.7, 0.3, 1.3, 2, 3, 4.4, 5.2, 6),
                     (12.4, 11.85, 10.1, 12.13, 9.09, 11.92, 9.55, 11.95, 9.3, 12, 10.03, 11.8, 12.2))
    hem = np.where(y < 1.68, fringe, nape - 1.16 * np.clip(5.12 - radius, 0, 1.2))
    # Grooves converge toward the crown and taper out at the top.
    phase = angle * 8 + 0.24 * np.sin(z * 0.64 + angle * 3)
    groove = np.clip((np.cos(phase * 2) - 0.56) * 2.3, 0, 1)
    groove *= np.clip((18 - z) / 3, 0, 1)
    tuck = np.clip(14.55 - z, 0, 1.92) * np.clip(-y - 3, 0, 1) * 0.65
    cut = np.maximum(radius - rim + 0.45 * groove + tuck, hem - z)
    cut = np.maximum(cut, z - 20)
    side = sd_capsule(ax, y, z, 5.32, -1.14, 13.5, 4.59, -0.98, 10.44 + pose.fringe, 1.07, 0.57)
    cut = smin(cut, side, 0.32)
    shadow = (z < hem + 0.58) | (groove > 0.51) | (z < 10.76)
    shadow |= (y > 1.68) & (z < 12.3 + 0.9 * np.cos(x * 2.4))
    color = np.where(shadow, hair[3], hair[2]).astype(np.uint8)
    axis = x + 1.54
    glint = z - 17.93 + 0.078 * axis**2
    band = (y < -2.42) & (np.abs(axis) < 3.15)
    color = put(color, band & (np.abs(glint) < 0.93), hair[1])
    color = put(color, band & (np.abs(glint) < 0.5) & (np.abs(axis) < 2.04), hair[0])
    rig.col = put(rig.col, cut <= 0, color)


def _legs(rig, pose, pants):
    xyz = rig.X, rig.Y, rig.Z
    seat = sd_round_box(*xyz, pose.shift, 0, 4.25 + pose.lift, 3.24, 2.07, 1.35, 0.88)
    col = put(rig.col, seat <= 0, pants[2])
    for side in (-1, 1):
        hip = (pose.shift + side * 1.52, 0, 4.52 + pose.lift)
        stride = side * pose.lead
        spread = 0.57 if pose.raised and pose.view == "front" else 0
        # The trailing foot lifts as the weight comes over the other ankle.
        lift = 1.02 if pose.passing and stride < 0 else 0
        depth = -stride * (0.53 if pose.passing else 1.88)
        knee = (side * (1.75 + spread) + pose.shift * 0.6, depth * 0.65 - 0.25 - lift, 3.2 + 0.47 * pose.lift + lift)
        ankle = (side * (1.68 + spread), depth + 0.15, (2.28 if stride < 0 else 1.6) + lift)
        thigh = sd_capsule(*xyz, *hip, *knee, 1.69, 1.55)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.56, 1.38)
        leg = np.maximum(smin(thigh, shin, 0.36), ankle[2] - 0.58 - rig.Z)
        color = shade(leg, pants, light=(0, -0.7, 0.71), t=(0.95, 0.49, -0.4))
        color = put(color, rig.Z < 2.45 + lift, pants[3])
        if stride > 0:
            fold = (np.abs(rig.Z - knee[2] - 0.28 * side * (rig.X - knee[0])) < 0.46)
            color = put(color, fold & (rig.Y < knee[1] - 0.48), pants[0])
        if stride < 0:
            crease = np.abs(rig.Z - knee[2] + side * (rig.X - knee[0]) * 0.21) < 0.4
            color = put(color, crease & (rig.Y > knee[1] + 1.15), pants[0])
        col = put(col, leg <= 0, color)
        x, y, z = rig.X - ankle[0], rig.Y - ankle[1], rig.Z - lift
        if stride < 0:
            z = z - (0.21 if lift else 0.28) * (y + 2.23)
        shoe = sd_round_box(x - side * 0.09, y, z, 0, -0.55, 0.94, 1.66, 2.22, 1.04, 0.8)
        leather = np.where(z < 0.55, P["TAN_DEEP"], P["BOAR_DUN"]).astype(np.uint8)
        leather = put(leather, (z > 1.23) & (np.abs(x) < 0.84), P["TAN_HI"])
        leather = put(leather, (z > 1.47) & (y < -1.8) & (np.abs(x) < 0.5), P["SKIN_W_HI"])
        col = put(col, shoe <= 0, leather)
    rig.col = col


def _arm_targets(pose, side):
    swing = side * pose.lead
    if pose.raised:
        if pose.view == "back":
            return (side * 5.67, 1.29, 9.16), (side * 6.36, 1.18, 11.35)
        if pose.view == "side":
            return (side * 5.38, -1.91, 9.28), (side * 5.84, -0.94, 11.43)
        return (side * 5.65, -0.8, 9.14), (side * 6.32, -1.08, 11.24)
    if pose.startle:
        reach = 0.19 * (pose.startle - 1)
        return (side * 4.93, -0.24, 6.38), (side * (6.14 + reach), -0.91, 5.02 + reach)
    if pose.passing:
        return (side * 4.41 + pose.shift, 0.57 * swing, 6.63), (side * 5.04 + pose.shift, swing * 0.63 - 0.47, 5.37)
    if swing:
        return (side * 4.35, 0.98 * swing, 5.9), (side * 4.8, 1.92 * swing - 0.45, 4.68)
    return (side * 4.4, 0, 5.75), (side * 5.1, -0.48, 4.75)


def _shirt(rig, pose, tee):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    hem = 5.05 + 0.12 * np.cos(x * 1.84) - 0.08 * pose.lead * x
    body = sd_round_box(x, y, z, 0, 0, 6.6, 3.38, 2.48, 1.81, 1.06)
    color = shade(body, tee, light=(0, -0.93, 0.37), t=(0.68, 0, -0.58))
    color = put(color, y > 1.8, tee[1])
    color = put(color, (z < hem + 0.76) & (np.abs(x) < 2.35), tee[0])
    color = put(color, (y > 1.8) & (z > 6.52 + 0.16 * np.abs(x)), tee[2])
    color = put(color, (np.abs(x) > 2.3) & (z < 6.55), tee[2])
    rig.col = put(rig.col, (body <= 0) & (z > hem), color)
    for side in (-1, 1):
        shoulder = rig.world_of_torso((side * 2.95, 0, 7.19))
        elbow, hand = _arm_targets(pose, side)
        xyz = rig.X, rig.Y, rig.Z
        fore = sd_capsule(*xyz, *elbow, *hand, 0.95, 0.88)
        fist = sd_ellipsoid(*xyz, *hand, 1.12, 1.14, 1.16)
        thumb = sd_ellipsoid(*xyz, hand[0] - side * 0.55, hand[1] - 0.81, hand[2] + 0.18, 0.6, 0.57, 0.65)
        arm = smin(smin(fore, fist, 0.15), thumb, 0.16)
        rig.col = put(rig.col, arm <= 0, shade(arm, _SKIN, light=(0, -0.8, 0.6)))
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.33, 1.41)
        t = Rig.along(*xyz, shoulder, elbow)
        color = shade(upper, tee, light=(0, -0.84, 0.54))
        color = put(color, t > 0.8, tee[2])
        rig.col = put(rig.col, (upper <= 0) & (t < 1.03), color)
        if pose.raised:
            cuff = sd_capsule(*xyz, *elbow, *hand, 1.38, 1.19)
            u = Rig.along(*xyz, elbow, hand)
            edge = (u < 0.42) & (u > -0.3)
            cloth = shade(cuff, tee, light=(0, -0.86, 0.51))
            cloth = put(cloth, u > 0.21, tee[2])
            rig.col = put(rig.col, edge & (cuff <= 0), cloth)


def _ticks(rig, pose):
    # Three short strokes, three long ones, then only their scattered ends.
    rays = (
        ((3, 21.86, 3, 23), (4.72, 21.12, 5.69, 22.27), (6.55, 19.39, 7.63, 20.12)),
        ((3, 22.21, 3.24, 24), (4.63, 21.26, 6.17, 23.41), (6.55, 19.48, 8.26, 20.32)),
        ((3, 24, 3, 24), (6, 23.19, 6.97, 24.03), (7.48, 20.4, 8.3, 20.4)),
    )
    for u, z, v, top in rays[pose.startle - 1]:
        if pose.view == "side":
            a, b = (0, u, z), (0, v, top)
        else:
            sign = 1 if pose.view == "front" else -1
            a, b = (sign * u, 0, z), (sign * v, 0, top)
        tick = sd_capsule(rig.X, rig.Y, rig.Z, *a, *b, 0.51)
        rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    outfit, pose = _OUTFITS[char_name], POSES[pose_name]
    data = _default_pose(torso_offset=(pose.shift, 0, pose.lift), head_rot=(pose.pitch, 0, 0),
                         torso_rot=(0, pose.lead * (3 if pose.passing else 10), 0), grid_pad=(36, 36, 48))
    # Pivot through the middle of the bowl at 13.5 px instead of the adult neck.
    rig = Rig(data, h_sc=0.6, neck_up=4.86)
    _legs(rig, pose, outfit.pants)
    _shirt(rig, pose, outfit.tee)
    _face(rig, pose)
    _bowl(rig, pose, outfit.hair)
    if 0 < pose.startle < 4:
        _ticks(rig, pose)
    return rig.finish()
