"""Stocky townsmen (CharacterDefs 83 and 84): one drawing in two colourings. Pixels, facing -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    sdf_light_and_crease,
    smin,
)


@dataclass(frozen=True)
class Colours:
    hair: tuple  # gleam, light, body, shadow, parting
    shirt: tuple
    trousers: tuple


_COLOURS = {
    "man_chubby_blonde": Colours(
        ramp("BLONDE_HI", "FIRE_HI", "TAN_HI", "CHESTNUT_HI", "BROWN_HI"),
        ramp("WHITE_HI", "NG_1", "NG_2", "NG_3"),
        ramp("BANDANA_B_MID", "CB_MID", "CB_SH", "CB_DEEP")),
    "man_chubby_orange": Colours(
        ramp("OCHRE_HI", "TAN_MID", "HAT_DEEP", "OCHRE_SH", "TAN_SH"),
        ramp("FIRE_MID", "BOOT_HI", "GI_ORG_MID", "BOOT_MID"),
        ramp("NG_2", "NG_3", "NG_4", "NG_5")),
}
_SKIN = ramp("SKIN_HI", "SKIN_MID", "SKIN_SHADE", "SKIN_EAR")
_SOFT = (0, -0.5, 0.86)  # nothing sideways, so both halves shade alike


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    breath: float = 0
    rise: float = 0
    shift: float = 0
    roll: float = 0
    turn: float = 0
    lag: float = 0
    lead: int = 0  # side of the foot in front (or planted, when passing)
    passing: bool = False
    alarm: int = 0
    view: str = "front"

    @property
    def raised(self):
        return self.alarm >= 3


def _walk(lead, passing):
    if passing:
        return Pose(rise=0.2, shift=0.6 * lead, roll=-3 * lead, turn=2 * lead, lag=-0.5 * lead, lead=lead, passing=True)
    return Pose(rise=-0.8, shift=0.2 * lead, roll=2 * lead, turn=8 * lead, lag=0.45 * lead, lead=lead)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, breath=1),
    "walk_0": _walk(-1, False),
    "walk_1": _walk(-1, True),
    "walk_2": _walk(1, False),
    "walk_3": _walk(1, True),
    "startled_0": Pose(alarm=1),
    "startled_1": Pose(alarm=2, breath=0.6),
    "startled_2": Pose(alarm=3, rise=1),
    "startled_3": Pose(alarm=4, rise=1),
}


def _views(view):
    names = []
    for i in range(3):
        names.append(f"startled_{view}_{i}")
        POSES[names[-1]] = replace(POSES[f"startled_{i}"], view=view)
    return *names, "startled_3"


_IDLE = ("idle_0", "idle_1")
_WALK = tuple(f"walk_{i}" for i in range(4))
_ALARM = tuple(f"startled_{i}" for i in range(4))
_SIDE = _views("side")
ANIMATIONS = {}
DIRECTIONS = {
    # The back drawing holds still through the blink.
    0: (_IDLE, ("idle_0", "idle_0"), _IDLE, _IDLE),
    # East is west flipped, so there the other foot leads.
    1: (_WALK, _WALK, _WALK, _WALK[2:] + _WALK[:2]),
    # The marks stand to the right of the picture, except facing east.
    4: (_ALARM, _views("back"), _SIDE, _SIDE),
}


def _rig(p):
    rig = Rig(_default_pose(torso_offset=(p.shift, 0, p.rise), torso_rot=(0, p.turn, p.roll),
                            head_rot=(0, 0, -0.6 * p.roll), grid_pad=(40, 40, 64)))
    for i, side in enumerate((-1, 1)):
        front = side * p.lead
        lift = 1.3 if p.passing and front < 0 else 0
        stride, x = side * 0.9, 1.75
        if p.passing:
            stride = 0.1 if front > 0 else 0.8
        elif p.lead:
            stride = -3.0 * front
        elif p.alarm:
            stride = 0
        ankle = (side * x, stride, 2 + lift + (0.5 if p.lead and not p.passing and front < 0 else 0))
        hip = rig.world_of_torso((side * 2.0, -0.2, 6.9))
        knee = (side * 2.05 + 0.4 * p.shift, 0.5 * stride - 0.5 - lift, 4.3 + 0.5 * p.rise + 0.5 * lift)
        rig.legs[i] = hip, knee, ankle, front, ankle[2] == 2
        shoulder = rig.world_of_torso((side * 4.0, 0, 12.0 + 0.2 * p.breath))
        elbow, hand = (side * 5.8, 0.2, 9.6), (side * 6.0, -0.7, 7.0)
        if p.raised:
            elbow, hand = (side * 7.5, -0.7, 13.2), (side * 6.7, -1.8, 18.2)
        elif p.alarm:
            elbow, hand = (side * 6.2, 0.2, 9.5), (side * 6.7, -0.6, 6.8)
        elif p.lead:
            # Each arm swings with the opposite foot, wide around the belly.
            swing = front * (0.8 if p.passing else 2.8)
            elbow = (side * 5.8 + p.shift, 0.6 * swing, 9.5 + p.rise)
            hand = (side * 5.7 + p.shift, 1.1 * swing - 0.6, 7.1 + p.rise + 0.1 * abs(swing))
        rig.arms[i] = shoulder, elbow, hand
    return rig


def _legs(rig, cloth):
    x, y, z = xyz = rig.X, rig.Y, rig.Z
    seat = sd_round_box(rig.Tx, rig.Ty, rig.Tz, 0, 0, 6.5, 4.0, 2.4, 1.35, 1.1)
    col = put(rig.col, seat <= 0, shade(seat, cloth, light=(0, 0, 1), t=(0.9, -0.5, -0.8)))
    for hip, knee, ankle, _, planted in rig.legs:
        side = np.sign(hip[0])
        thigh = sd_capsule(*xyz, *hip, *knee, 2.4, 2.05)
        shin = sd_capsule(*xyz, *knee, *ankle, 2.0, 1.6)
        # The hems bunch over shoes of the same dark colour.
        bunch = sd_ellipsoid(*xyz, ankle[0], ankle[1] - 0.1, ankle[2] + 0.5, 1.95, 2.0, 0.85)
        d = smin(smin(thigh, shin, 0.4), bunch, 0.35)
        u = (x - knee[0]) * side
        color = np.full_like(col, cloth[1])
        color = put(color, u < -1.0, cloth[3])
        color = put(color, bunch < np.minimum(thigh, shin), cloth[2])
        # The crease catches the light further down his right leg.
        color = put(color, (np.abs(u - 0.1) < 0.75) & (z > ankle[2] + (1.0 if side < 0 else 2.2)), cloth[0])
        col = put(col, d <= 0, color)
        shoe = sd_round_box(*xyz, ankle[0] + 0.2 * side, ankle[1] - 0.9, ankle[2] - 0.95, 1.6, 2.4, 1.1, 0.85)
        if planted:
            shoe = np.maximum(shoe, -z)
        color = put(np.full_like(col, cloth[3]), z < ankle[2] - 1.5, P["DARK_DEEP"])
        col = put(col, (shoe <= 0) & (d > 0), color)
    rig.col = col


def _shirt(rig, p, cloth):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    neck = sd_capsule(x, y, z, 0, 0, 12.5, 0, 0, 15, 2.2)
    col = put(rig.col, neck <= 0, P["SKIN_SHADE"])
    chest = sd_round_box(x, y, z, 0, 0, 11.1, 4.3, 2.9, 2.6, 1.7)
    belly = sd_ellipsoid(x, y, z, 0, -0.75, 9.3, 4.65, 3.6 + 0.25 * p.breath, 2.9)
    d = smin(chest, belly, 0.7)
    color = shade(d, cloth, light=(0, -0.3, 0.95), t=(0.25, -0.35, -0.75))
    # Soft folds hang from the shoulders and pull towards the tucked waist.
    fold = np.abs(ax - 2.7 + 0.35 * (z - 9)) < 0.3
    color = put(color, fold & (z < 11) & (np.abs(y) > 1.5), cloth[2])
    color = put(color, (ax > 3.5) | ((ax < 0.3) & (y < 0)), cloth[2])
    color = put(color, (ax < 0.3) & (y < 0) & (np.abs(np.mod(z, 1.5) - 0.75) < 0.26), cloth[3])
    col = put(col, (d <= 0) & (z > 7.3), color)
    for side in (-1, 1):
        flap = sd_capsule(side * x, y, z, 1.9, -2.0, 13.3, 0.8, -3.3, 12.4, 0.75, 0.4)
        col = put(col, flap <= 0, cloth[0])
    belt = sd_round_box(x, y, z, 0, -0.45, 7.55, 4.45, 3.55 + 0.25 * p.breath, 0.5, 0.4)
    col = put(col, belt <= 0, put(np.full_like(col, P["NG_6"]), (ax < 0.8) & (y < -3), P["FW_1"]))
    rig.col = col


def _arms(rig, p, cloth):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        fore = sd_capsule(*xyz, *elbow, *hand, 1.3, 1.05)
        arm = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.45, 1.3), fore, 0.3)
        col = put(col, arm <= 0, shade(arm, _SKIN, light=_SOFT, t=(0.3, -0.45, -0.9)))
        palm = sd_round_box(*xyz, *hand, 1.2, 1.25, 1.2, 0.85)
        thumb = sd_ellipsoid(*xyz, hand[0] - side * 0.7, hand[1] - 0.95, hand[2] + 0.3, 0.6, 0.6, 0.7)
        fist = smin(palm, thumb, 0.2)
        if p.raised:
            for dy in (-0.9, 0, 0.9):
                tip = hand[0] - side * 0.5, hand[1] + 1.2 * dy, hand[2] + 2.0 - 0.3 * abs(dy)
                fist = np.minimum(fist, sd_capsule(*xyz, hand[0], hand[1] + dy, hand[2], *tip, 0.5))
        col = put(col, fist <= 0, shade(fist, _SKIN, light=_SOFT, t=(0.3, -0.45, -0.9)))
        t = Rig.along(*xyz, elbow, hand)
        if side == 1:
            band = np.maximum(sd_capsule(*xyz, *elbow, *hand, 1.55, 1.4), np.abs(t - 0.55) * 4 - 0.75)
            dial = (rig.X > hand[0] + 0.95) & (np.abs(rig.Y - hand[1]) < 0.7)
            col = put(col, band <= 0, put(np.full_like(col, P["HAIR_BASE"]), dial, P["DARK_HI"]))
        u = Rig.along(*xyz, shoulder, elbow)
        sleeve = sd_capsule(*xyz, *shoulder, *elbow, 1.75, 1.9)
        cuff = 1.4 if p.raised else 0.8
        color = shade(sleeve, cloth, light=_SOFT, t=(0.45, -0.3, -0.75))
        color = put(color, u > cuff - 0.2, cloth[2])
        col = put(col, (sleeve <= 0) & (u < cuff), color)
    rig.col = col


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.3, 19.6, 5.3, 5.2, 5.0)
    jaw = sd_round_box(x, y, z, 0, -0.6, 17.2, 5.0, 5.0, 3.6, 2.9)
    # Two flat facets meet at the nose, so one eye shows on the front and in profile.
    jaw = np.maximum(jaw, (-y - 5.5 + np.maximum(ax - 0.5, 0)) * 0.71)
    cheek = sd_ellipsoid(ax, y, z, 3.0, -2.5, 15.3, 2.0, 1.9, 1.45)
    chin = sd_ellipsoid(x, y, z, 0, -2.6, 14.6, 2.9, 2.6, 1.3)
    d = smin(smin(smin(skull, jaw, 0.5), cheek, 0.4), chin, 0.5)
    d = smin(d, sd_ellipsoid(x, y, z, 0, -5.5, 16.5, 0.65, 0.8, 0.6), 0.2)
    color = shade(d, _SKIN, light=_SOFT, t=(-0.1, -0.5, -0.85))
    color = put(color, cheek < -0.02, P["SKIN_HI"])
    front = (y < -2.8) & (ax > 0.5) & (ax < 2.5)
    # Seen from above, the receding outer corner climbs: let brow and eye drop with depth.
    level = z + (0.75 if p.alarm else 0.95) * np.clip(y + 5.4, 0, 2)
    color = put(color, front & (np.abs(level - 19.7) < 0.27), P["BLINK_LASH" if p.blink else "EYE_BROW"])
    if p.blink:
        color = put(color, front & (np.abs(level - 17.2 - 0.3 * (ax - 1.5)**2) < 0.3), P["BLINK_LASH"])
    else:
        eye = front & (level > 16.45) & (level < 19.43)
        color = put(color, eye, put(np.full_like(color, P["EYE_WHITE"]), level > 18.9, P["EYE_WHITE_S"]))
        pupil = eye & (ax < 1.5)
        if p.alarm:
            color = put(color, pupil & (np.abs(level - 17.7) < 0.55), P["EYE_PUPIL"])
        else:
            color = put(color, pupil, P["EYE_PUPIL"])
            color = put(color, pupil & (ax > 1) & (np.abs(level - 17.9) < 0.5), P["FW_1"])
    smile = (y < -3.5) & (ax < 1.3) & (np.abs(z - 14.9 - 0.3 * ax**2) < 0.28)
    if not p.alarm:
        color = put(color, smile, P["MOUTH"])
    col = put(rig.col, d <= 0, color)
    ear = sd_ellipsoid(ax, y, z, 5.4, -0.2, 16.6, 1.2, 1.3, 1.6)
    color = put(np.full_like(col, P["SKIN_HI"]), np.hypot(y + 0.3, z - 16.6) < 0.7, P["SKIN_MID"])
    rig.col = put(col, ear <= 0, color)


# Locks fall from the crown: azimuth of root and tip in degrees (0 is the face, + his left),
# tip radius and height, thickness, and the reach of the curve between them.
_LOCKS = (
    # Nape, then the back of the mop, each row shingled over the one below.
    (176, 172, 4.7, 15.7, 1.8, 6.4), (-158, -154, 5.0, 15.8, 1.7, 6.4), (150, 145, 5.0, 15.4, 1.7, 6.4),
    (-132, -125, 5.4, 17.0, 1.7, 6.4), (124, 117, 5.5, 16.6, 1.7, 6.4),
    (178, -176, 6.5, 18.2, 2.2, 7.3), (146, 155, 6.6, 19.3, 2.3, 7.7), (-140, -150, 6.5, 18.6, 2.3, 7.6),
    (112, 126, 6.7, 19.7, 2.1, 7.2), (-108, -121, 6.7, 18.9, 2.1, 7.2),
    # Sideburns hug the cheek; the sides sweep back over the ears.
    (76, 70, 5.3, 16.8, 1.1, 6.2), (-76, -70, 5.3, 16.6, 1.1, 6.2),
    (78, 98, 6.9, 19.6, 2.2, 7.7), (-76, -96, 6.9, 20.0, 2.2, 7.7),
    (54, 70, 6.8, 20.4, 1.8, 7.2), (-54, -72, 6.8, 19.9, 1.8, 7.2),
    # Fringe: uneven points either side of one lock hanging between the brows.
    (38, 48, 7.2, 21.2, 2.0, 8.0), (-36, -49, 7.2, 21.5, 2.0, 8.0),
    (20, 28, 7.2, 21.7, 1.7, 7.5), (-22, -29, 7.3, 21.4, 1.7, 7.5),
    (8, 12, 7.2, 22.2, 1.5, 7.9), (-12, -3, 7.1, 20.5, 1.7, 8.1),
)
_GLEAM = (6, 7, 12, 13, 16, 17)  # the widest lock in each quarter


def _polar(azimuth, radius, height):
    a = np.radians(azimuth)
    return radius * np.sin(a), 0.4 - radius * np.cos(a), height


def _hair(rig, p, tones):
    low = slice(24, None)
    x, y, z = (axis[low] for axis in (rig.Hx, rig.Hy, rig.Hz))
    x = x - p.lag * np.clip((23 - z) / 6, 0, 1)
    scalp = sd_ellipsoid(x, y, z, 0, 0.5, 20.8, 5.9, 5.9, 5.3)
    edge = np.interp(y, (-6, -3, -1, 1.5, 3.5), (23, 22, 19.5, 18.0, 15.5))
    nape = np.maximum(sd_ellipsoid(x, y, z, 0, 1.9, 18.4, 5.0, 3.9, 3.8), 1.2 - y)
    best = np.minimum(np.maximum(scalp, edge - z), nape)
    second = np.full_like(best, 9.0)
    owner = np.full(best.shape, -1)
    for i, (root, tip, radius, height, width, reach) in enumerate(_LOCKS):
        # Uneven roots ruffle the crown instead of closing it into a cap.
        crown = _polar(root, 0.9 + 0.7 * np.sin(2.7 * i), 26.1 + 0.5 * np.sin(4.3 * i))
        d = sd_bezier_spike(x, y, z, crown, _polar((root + tip) / 2, reach, 25.4),
                            _polar(tip, radius, height), 1.0, width, 0.45, steps=8)
        second = np.minimum(second, np.maximum(d, best))
        owner = np.where(d < best, i, owner)
        best = np.minimum(best, d)
    top, _ = sdf_light_and_crease(best, light=(0, 0, 1))
    gap = second - best
    parting = (gap < 0.22) & (z < 26.4)
    # The front stays bright to its tips; the back darkens towards the nape.
    tone = top + 0.08 * (z - 19.5) + 0.07 * np.clip(-y, -1, 6) + 0.1 * np.sin(2.4 * owner)
    tone -= 0.9 * np.clip(19 - z, 0, 2) * (y > 1)
    color = np.where((tone > 0.35) & (z > 20), tones[1], np.where(tone > -0.3, tones[2], tones[3]))
    color = put(color, parting, np.where(tone > 0.6, tones[2], np.where(tone > 0, tones[3], tones[4])))
    r = np.hypot(x, y - 0.4)
    for i in _GLEAM:
        u, v, _ = _polar((_LOCKS[i][0] + _LOCKS[i][1]) / 2, 1, 0)
        streak = (np.abs(x * (v - 0.4) - (y - 0.4) * u) < 0.55) & (np.abs(r - 5.7) < 1.4)
        color = put(color, streak & (owner == i) & (top > -0.2), tones[0])
    rig.col[low] = put(rig.col[low], best <= 0, color)


def _marks(rig, p):
    """Three alarm strokes fanned over the crown, upright in the plane the camera sees."""
    u = {"front": rig.X, "back": -rig.X, "side": rig.Y}[p.view]
    v = rig.X if p.view == "side" else rig.Y
    start, stop = ((0, 1.0), (0.3, 2.2), (2.3, 2.6))[p.alarm - 1]
    for a, b, du, dw in ((3.6, 29.7, 0.3, 1.0), (6.1, 27.9, 0.85, 0.75), (7.9, 25.4, 1.0, 0.25)):
        tick = sd_capsule(u, v, rig.Z, a + start * du, 0, b + start * dw, a + stop * du, 0, b + stop * dw, 0.55)
        rig.col = put(rig.col, tick <= 0, P["WHITE_HI"])


def build(char_name, pose_name):
    colours, p = _COLOURS[char_name], POSES[pose_name]
    rig = _rig(p)
    _legs(rig, colours.trousers)
    _shirt(rig, p, colours.shirt)
    _face(rig, p)
    _hair(rig, p, colours.hair)
    _arms(rig, p, colours.shirt)
    if 1 <= p.alarm <= 3:
        _marks(rig, p)
    return rig.finish().astype(np.uint8, copy=False)
