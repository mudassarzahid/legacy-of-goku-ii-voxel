"""Town men (CharacterDefs 80–82). The three drawings share a cut and a pose set."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, sdf_light_and_crease, smin


@dataclass(frozen=True)
class Colours:
    hair: tuple
    shirt: tuple
    tie: int
    trousers: tuple


_BROWN = ramp("NG_2", "BOAR_KHAKI", "BOAR_DUN", "BROWN_SH")
_BLOND = ramp("BLONDE_HI", "BLONDE_MID", "TAN_HI", "OCHRE_SH")
_BLUE = ramp("GEM_BLUE", "AZURE_MID", "CB_SH", "CB_DEEP")
_DENIM = ramp("GEM_BLUE", "AZURE_SH", "CB_SH", "CB_DEEP")
_GREEN = ramp("PIC_HI", "PIC_MID", "CG_SH", "PIC_DEEP")
_WHITE = ramp("WHITE_HI", "NG_1", "NG_3", "NG_4")
_GREY = ramp("NG_4", "NG_5", "NG_6", "DARK_SH")
_SKIN = ramp("SKIN_HI", "SKIN_MID", "SKIN_SHADE", "SKIN_DEEP")
_LEATHER = ramp("HAT_DEEP", "BOAR_DUN", "NG_6", "DARK_SH")
_CLOTHES = {
    "man_blue_green": Colours(_BROWN, _BLUE, P["BANDANA_DEEP"], _GREEN),
    "man_white_grey": Colours(_BROWN, _WHITE, P["NG_6"], _GREY),
    "man_blonde_green": Colours(_BLOND, _GREEN, P["GEM_BLUE"], _DENIM),
}
_SOFT = (0, -0.48, 0.88)


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    rise: float = 0
    shift: float = 0
    swing: float = 0
    lag: float = 0
    lead: int = 0
    passing: bool = False
    alarm: int = 0
    profile: bool = False

    @property
    def raised(self):
        return self.alarm >= 3


def _walk(lead, passing):
    if passing:
        return Pose(rise=1, shift=0.5 * lead, swing=3 * lead, lag=-0.59 * lead, lead=lead, passing=True)
    return Pose(swing=9 * lead, lag=0.37 * lead, lead=lead)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    "startled_0": Pose(alarm=1),
    "startled_1": Pose(alarm=2),
    "startled_2": Pose(alarm=3, rise=1, lag=0.92),
    "startled_3": Pose(alarm=4, rise=1, lag=0.28),
}

_IDLE = ("idle_0", "idle_1")
_WALK = tuple(f"walk_{i}" for i in range(4))
_OTHER = _WALK[2:] + _WALK[:2]
_ALARM = tuple(f"startled_{i}" for i in range(4))
_SIDE = tuple(f"startled_side_{i}" for i in range(3)) + (_ALARM[-1],)
for side_name, name in zip(_SIDE[:3], _ALARM[:3], strict=True):
    POSES[side_name] = replace(POSES[name], profile=True)

ANIMATIONS = {}
# The back drawing holds through the blink. The near sleeve leads the
# first profile step in both directions, so exchange limbs for the east.
DIRECTIONS = {
    0: (_IDLE, ("idle_0", "idle_0"), _IDLE, _IDLE),
    1: (_WALK, _OTHER, _OTHER, _WALK),
    4: (_ALARM, _ALARM, _SIDE, _SIDE),
}


def _rig(p):
    rig = Rig(_default_pose(torso_offset=(p.shift, 0, 1 + p.rise),
                            torso_rot=(0, p.swing, 0), grid_pad=(38, 38, 66)))
    for i, side in enumerate((-1, 1)):
        hip = rig.world_of_torso((side * 1.85, 0, 7.3))
        step = side * p.lead
        lift = 1.24 if p.passing and step < 0 else 0
        if p.lead:
            stride = (0.12 if step > 0 else 1.1) if p.passing else -2.91 * step
        else:
            stride = 0 if p.alarm else -side * 0.8
        knee = (side * 2.05 + p.shift * 0.55, -0.45 + stride * 0.5 - lift * 1.03,
                5.2 + 0.5 * (p.rise + lift))
        ankle = (side * 2.1, stride, 2.2 + lift)
        rig.legs[i] = hip, knee, ankle, (side * 0.28, -1.65, -1 - 0.4 * lift), not lift
        shoulder = rig.world_of_torso((side * 4.0, 0, 12.9))
        elbow = (side * 5.35, 0.4, 10.8)
        hand = (side * 5.6, -0.55 + side * 0.55, 6.85)
        if p.raised:
            elbow = (side * 6.07, -1.77, 18.38)
            hand = (side * 6.01, -3.08, 23.33)
        elif p.lead and not p.passing:
            elbow = (side * 5.24, step * 1.55, 10.96)
            hand = (side * 5.23, -0.38 + step * 2.67, 7.82 + 0.24 * step)
        elif p.passing or p.alarm:
            elbow = (side * 5.51 + p.shift, 0.24, 10.74 + p.rise)
            hand = (side * 5.87 + p.shift, -0.37 + 0.64 * step, 6.74 + p.rise)
        rig.arms[i] = shoulder, elbow, hand
    return rig


def _legs(rig, cloth):
    x, y, z = xyz = rig.X, rig.Y, rig.Z
    seat = sd_round_box(rig.Tx, rig.Ty, rig.Tz, 0, 0, 7.69, 3.86, 2.34, 1.67, 1.0)
    col = put(rig.col, seat <= 0, shade(seat, cloth, light=(0, 0, 1)))
    for hip, knee, ankle, toe, planted in rig.legs:
        thigh = sd_capsule(*xyz, *hip, *knee, 2.19, 1.92)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.91, 1.8)
        t = Rig.along(*xyz, knee, ankle)
        crease = t + 0.1 * (x - ankle[0]) * np.sign(ankle[0])
        d = smin(thigh, shin, 0.52) - 0.17 * np.exp(-((crease - 0.67) / 0.16)**2)
        color = shade(d, cloth, light=(0, -0.2, 0.98), t=(0.76, -0.28, -0.72))
        pleat = np.abs(x - knee[0] + np.sign(ankle[0]) * (0.32 - 0.24 * t))
        color = put(color, (pleat < 0.63) & (t < 0.46) & (z < hip[2] - 0.42), cloth[0])
        color = put(color, np.abs(x - knee[0]) > 1.38, cloth[2])
        color = put(color, (np.abs(y - knee[1]) < 0.78) & (t < 0.68) & (z < hip[2]), cloth[1])
        color = put(color, (crease > 0.71) & (crease < 0.9), cloth[2])
        col = put(col, (d <= 0) & (z > ankle[2] - 0.15), color)
        tip = np.add(ankle, toe)
        heel = np.add(ankle, (0, 0.65, -1 if planted else -0.47))
        shoe = sd_round_box(x, y, z, heel[0], heel[1], heel[2], 1.72, 1.2, 1.34, 0.65)
        shoe = smin(shoe, sd_capsule(*xyz, *heel, *tip, 1.57, 1.68), 0.25)
        color = shade(shoe, _LEATHER, t=(0.87, 0.54, -0.56), light=_SOFT)
        color = put(color, z < (0.55 if planted else tip[2] - 0.65), P["DARK_SH"])
        col = put(col, shoe <= 0, color)
    rig.col = col


def _shirt(rig, p, colours):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    body = sd_round_box(x, y, z, 0, 0, 11.6, 3.92, 2.7, 2.75, 1.2)
    fold = z - 10.1 - 0.22 * ax
    body -= 0.16 * np.exp(-(fold / 0.36)**2)
    cloth = colours.shirt
    color = shade(body, cloth, t=(0.7, -0.45, -0.85), light=(0, 0, 1))
    color = put(color, (ax > 3.15) | (z < 9.7), cloth[2])
    color = put(color, (ax > 1.2) & (ax < 2.65) & (np.abs(fold) < 0.38), cloth[0])
    col = put(rig.col, body <= 0, color)
    neck = sd_capsule(x, y, z, 0, 0, 13.5, 0, 0, 15.6, 2.05)
    col = put(col, neck <= 0, P["SKIN_SHADE"])
    belt = sd_round_box(x, y, z, 0, 0, 9.15, 4.04, 2.72, 0.58, 0.35)
    buckle = sd_round_box(x, y, z, 0, -2.76, 9.15, 1.17, 0.36, 0.65, 0.2)
    col = put(col, belt <= 0, P["HAIR_BASE"])
    col = put(col, buckle <= 0, np.where(ax < 0.55, P["NG_2"], P["NG_4"]))
    collar = sd_capsule(ax, y, z, 2.2, -2.0, 14, 1.35, -2.78, 12.65, 0.85, 0.38)
    col = put(col, collar <= 0, shade(collar, cloth, light=_SOFT))
    swing = np.clip((13.5 - z) / 3.5, 0, 1)
    tie = sd_round_box(x - p.lag * swing, y, z, 0, -2.81, 11.82, 0.6, 0.48, 2.06, 0.23)
    knot = sd_round_box(x, y, z, 0, -2.74, 13.65, 0.84, 0.55, 0.63, 0.32)
    rig.col = put(col, np.minimum(tie, knot) <= 0, colours.tie)


def _arms(rig, p, cloth):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        t = Rig.along(*xyz, elbow, hand)
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.7, 1.48)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.51, 1.64)
        sleeve = smin(upper, np.maximum(fore, (t - (0.82 if p.raised else 0.76)) * 4), 0.35)
        color = shade(sleeve, cloth, light=_SOFT, t=(0.49, -0.39, -0.8))
        color = put(color, (fore < upper) & (t > 0.54), cloth[2])
        col = put(col, sleeve <= 0, color)
        palm = sd_round_box(*xyz, *hand, 1.26, 1.32, 1.25, 0.9)
        thumb = sd_ellipsoid(*xyz, hand[0] - side * 0.65, hand[1] - 1.02, hand[2], 0.68, 0.62, 0.71)
        d = smin(palm, thumb, 0.23)
        if p.raised:
            for offset in (-0.75, 0, 0.75):
                finger = sd_capsule(*xyz, side * 6.88, hand[1] + offset, hand[2],
                                    side * 5.76, hand[1] + offset - 1.25, hand[2] + 1.63 - 0.44 * abs(offset), 0.44)
                d = np.minimum(d, finger)
        col = put(col, d <= 0, shade(d, _SKIN, light=_SOFT, t=(0.7, -0.25, -0.86)))
    rig.col = col


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.68, 20.25, 5.5, 4.88, 5.2)
    jaw = sd_round_box(x, y, z, 0, -0.75, 18.52, 5.0, 5.63, 4.12, 3.07)
    # Each pupil spans two voxels on the front and two on the return.
    ridge = -y - 6.17 + np.maximum(ax - 0.46, 0) + 0.21 * np.clip(ax - 1.25, 0, 1.4)
    jaw = np.maximum(jaw, ridge * 0.71)
    jaw = np.maximum(jaw, 14.32 + 0.094 * ax**2 - z)
    d = smin(skull, jaw, 0.5)
    nose = sd_ellipsoid(x, y, z, 0, -5.98, 16.91, 0.65, 0.81, 0.62)
    d = smin(d, nose, 0.18)
    color = shade(d, _SKIN, light=(0, -0.88, 0.47), t=(0.44, -0.32, -0.79))
    front = (y < -3.4) & (ax > 0.5) & (ax < 2.5)
    # Seen from above the receding outer corner climbs, so eye and brow drop with depth to look level.
    level = z + 0.5 * np.clip(y + 6, 0, 2.6)
    lash = 20.2
    color = put(color, front & (np.abs(level - lash) < 0.32), P["BROWN_DEEP"] if p.blink else P["EYE_BROW"])
    if p.blink:
        color = put(color, front & (np.abs(level - 17.78 - 0.3 * (ax - 1.5)**2) < 0.29), P["BLINK_LASH"])
    else:
        eye = front & (level >= 16.85) & (level < lash - 0.32)
        color = put(color, eye, np.where(level > 19, P["EYE_WHITE_S"], P["EYE_WHITE"]))
        pupil = eye & (ax < 1.5)
        if p.alarm:
            pupil &= (level >= 18) & (level < 19)
        color = put(color, pupil, P["EYE_PUPIL"])
        if not p.alarm:
            color = put(color, pupil & (level > 17.8) & (level < 18.8) & (y < -5.5), P["OCHRE_SH"])
    smile = (y < -4) & (ax < 1.1) & (np.abs(z - 15.55 - ax * 0.8) < 0.28)
    if not p.alarm:
        color = put(color, smile, P["BLINK_LASH"])
    col = put(rig.col, d <= 0, color)
    ear = sd_ellipsoid(ax, y, z, 5.65, 0.55, 17.46, 1.32, 1.5, 1.55)
    color = shade(ear, _SKIN, light=_SOFT, t=(0.6, -0.47, -0.99))
    color = put(color, np.hypot(y - 0.45, z - 17.8) < 0.66, P["SKIN_SHADE"])
    rig.col = put(col, ear <= 0, color)


# Roots run from the off-centre part. The large wave breaks up into
# separate ends as it clears the brow, then sweeps back above the ear.
_FRINGE = (
    ((1, 0, 25.3), (0.77, -1.12, 29.56), (-2.06, -1.52, 27.1), 1.65, 1.3, 0.53),
    ((1, -1, 25.7), (-0.21, -6.65, 24.44), (-4.2, -4.16, 21.82), 1.66, 2.23, 0.49),
    ((0.95, -2.2, 24.9), (-2.74, -6.52, 23.97), (-6.96, -1.78, 20.92), 1.76, 2.34, 0.54),
    ((-0.7, -1.45, 25.6), (-4.72, -4.34, 23.46), (-7.59, -2.3, 22.88), 1.82, 2.33, 0.53),
    ((0.84, -2.8, 25.2), (0.95, -5.85, 24.4), (-1.24, -5.54, 21.67), 1.25, 1.53, 0.5),
    ((2.34, -0.5, 25.38), (3.44, -5.46, 25.22), (3.66, -4.31, 22.63), 1.53, 2.08, 0.53),
    ((2.45, -1.46, 25.44), (4.63, -4.38, 23.84), (6.86, -1.64, 21.43), 1.57, 2.02, 0.53),
)

_BACK = (
    ((-1, 1, 25.5), (-4.74, 4.4, 25.6), (-6.4, 3.19, 20.48), 1.8, 2.63, 0.72),
    ((1.24, 0.55, 25.88), (0.68, 5.84, 26.1), (-2.3, 6.14, 21.08), 1.7, 2.38, 0.64),
    ((1.38, 1.45, 25.2), (4.19, 4.52, 25.82), (6.58, 3.52, 21.1), 1.7, 2.63, 0.58),
    ((-1.6, 2.45, 24.7), (-4.3, 6.7, 22.07), (-5.35, 4.3, 17.76), 1.66, 2.3, 0.49),
    ((-1.1, 4.43, 23.88), (-3.63, 6.83, 20.6), (-3.94, 4.62, 16.65), 1.84, 2.12, 0.61),
    ((0.73, 4.14, 23.98), (-0.16, 7.22, 21.5), (-1.88, 5.6, 17.36), 1.81, 2.19, 0.6),
    ((1.71, 3.58, 23.58), (3.89, 6.52, 21.3), (3.91, 4.83, 16.23), 1.72, 2.48, 0.49),
    ((0.67, 3.78, 21.3), (1.84, 6.71, 19.57), (0.27, 5.3, 15.72), 1.6, 2.12, 0.52),
    ((3.1, 2.65, 24.3), (6.16, 5.15, 21.3), (5.17, 3.74, 17.03), 1.83, 2.31, 0.53),
)

_TEMPLE = (
    ((2.2, 0.3, 24.91), (6.1, -2.23, 24.59), (6.8, 1.52, 21.75), 1.96, 2.5, 0.68),
    ((3.4, 0.6, 24.46), (7.32, 1.55, 22.76), (6.1, 3.48, 18.42), 1.92, 2.09, 0.65),
    ((5.52, 0.3, 22.75), (5.86, -0.36, 20.95), (5.57, -1.13, 19.4), 1.2, 1.24, 0.52),
)


def _hair(rig, p, hair):
    # The temple rises steeply above the cheek. The lowered camera-side
    # edge of a flat fringe would cover the eye when seen in profile.
    sl = slice(24, 64)
    x, y, z = rig.Hx[sl], rig.Hy[sl], rig.Hz[sl]
    ax = np.abs(x)
    scalp = sd_ellipsoid(x, y, z, 0, 0.7, 22.43, 6.08, 5.97, 4.79)
    edge = np.interp(y, (-6, -2.6, -0.5, 1.22, 3.8), (23.5, 22.75, 20.5, 19.7, 16))
    scalp = np.maximum(scalp, edge - z)
    nape = sd_ellipsoid(x, y, z, 0, 2.52, 19.52, 5.52, 4.09, 5.06)
    d = np.minimum(scalp, np.maximum(nape, 1.75 - y))

    u = x - p.lag * np.clip((25 - z) / 5, 0, 1)
    for lock in _FRINGE + _BACK:
        d = smin(d, sd_bezier_spike(u, y, z, *lock, steps=6), 0.39)
    for lock in _TEMPLE:
        d = smin(d, sd_bezier_spike(ax, y, z, *lock, steps=6), 0.48)

    top, curve = sdf_light_and_crease(d, light=(0, 0, 1))
    fleck = np.sin(2.4 * u + 1.3 * z) * np.sin(y * 2.7 - 0.83 * z)
    light = top + 0.25 * fleck
    color = np.where((light > -0.28) & (curve > -0.027), hair[2], hair[3])
    glint = (light > 0.55) & (z > 21.26) & (curve > -0.016)
    color = put(color, glint, hair[1])
    color = put(color, glint & (fleck > 0.57), hair[0])
    rig.col[sl] = put(rig.col[sl], d <= 0, color)


def _ticks(rig, p):
    # Keep the fan in the crown's vertical plane. A diagonal placement
    # hides the inner stroke behind the hair from two of the four views.
    u, v = (rig.Y, rig.X) if p.profile else (rig.X, rig.Y)
    start, stop = ((0, 0.6), (0, 1.24), (1.1, 1.37))[p.alarm - 1]
    for x, z, dx, dz in ((2.68, 30.14, 0.14, 1.64), (5.03, 29.32, 1.25, 1.37), (6.94, 27.3, 1.45, 0.78)):
        a = (x + start * dx, 0, z + start * dz)
        b = (x + stop * dx, 0, z + stop * dz)
        tick = sd_capsule(u, v, rig.Z, *a, *b, 0.54)
        rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    colours = _CLOTHES[char_name]
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig, colours.trousers)
    _shirt(rig, p, colours)
    _face(rig, p)
    _hair(rig, p, colours.hair)
    _arms(rig, p, colours.shirt)
    if 1 <= p.alarm <= 3:
        _ticks(rig, p)
    return rig.finish().astype(np.uint8, copy=False)
