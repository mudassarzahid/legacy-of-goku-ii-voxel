"""Frazzled lab scientist (CharacterDef 111). Pixels, facing -Y, his left at +X."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    sdf_light_and_crease,
    smin,
)

_SKIN = ramp("TAN_HI", "HAT_SH", "OCHRE_MID", "HAT_DEEP")
_COAT = ramp("WHITE_HI", "WHITE_HI", "SMOKE_HI", "NG_2")
_JEANS = ramp("SKY_HI", "SKY_HI", "FW_2", "MINT_SH")
_SHOE = ramp("NG_5", "NG_6", "NG_6", "DARK_SH")
_SOFT = (0.0, -0.45, 0.89)  # no side component, so both halves shade alike


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (-4, 0, 0)
    drop: float = 0
    shift: float = 0
    right: tuple = ((-5.5, 0.1, 10.4), (-6.0, -0.5, 7.9))
    left: tuple = ((5.5, 0.1, 10.4), (6.0, -0.5, 7.9))
    # (ankle, toe roll) per foot, right then left; None bends the knee by hand below.
    feet: tuple = ((-2.35, 0.1, 2.0), (2.35, 0.1, 2.0))
    knees: tuple = (None, None)
    eyes: str = "open"
    wind: tuple = (0, 0)
    flare: float = 0
    calm: bool = False
    vial: tuple = ()
    ticks: int = 0
    arc: tuple = ()
    drops: tuple = ()


def _walk(lead, passing):
    """`lead` is the side (-1 right, 1 left) of the foot in front."""
    if passing:
        swing = (-lead * 2.0, 0.9, 3.7)
        stance = (lead * 2.0, -0.1, 2.0)
        feet = (swing, stance) if lead > 0 else (stance, swing)
        arms = [((s * 5.5, 0.35 * s * lead, 10.7), (s * 5.9, 0.7 * s * lead - 0.4, 8.2)) for s in (-1, 1)]
        return Pose(turn=(2, -2 * lead, 1.5 * lead), look=(-3, 0, -2 * lead), drop=-0.85, shift=0.4 * lead,
                    feet=feet, right=arms[0], left=arms[1], wind=(-0.55 * lead, -0.55))
    feet = tuple((s * 2.2, -2.9 * s * lead + 0.2, 2.0 if s == lead else 2.45) for s in (-1, 1))
    arms = [((s * 5.4, 1.2 * s * lead, 10.2), (s * (5.5 - 0.35 * (s != lead)), 3.1 * s * lead - 0.3, 8.3))
            for s in (-1, 1)]
    return Pose(turn=(4, -7 * lead, -1.5 * lead), look=(-5, 4 * lead, 2 * lead), drop=0.25,
                feet=feet, right=arms[0], left=arms[1], wind=(0.6 * lead, 0.85))


_HOLD = Pose(calm=True, right=((-5.6, 0.0, 10.2), (-5.7, -1.7, 8.0)), vial=(0, 0, 0))
_STARTLED = Pose(eyes="wide", turn=(-3, 0, 0), look=(-6, 0, 0), ticks=1, flare=0.25,
                 right=((-5.9, 0.4, 10.6), (-6.4, -0.4, 8.2)), left=((5.9, 0.4, 10.6), (6.4, -0.4, 8.2)))
_PANIC = Pose(eyes="wide", turn=(-4, 0, 0), look=(-6, 0, 0), drop=-0.6, ticks=3, flare=0.7, wind=(0, -0.4),
              right=((-7.4, -0.6, 15.6), (-7.0, -0.8, 23.4)), left=((7.4, -0.6, 15.6), (7.0, -0.8, 23.4)))
_LUNGE = ((-7.6, 0.4, 2.0), (4.6, -0.8, 2.0))

POSES = {
    "idle_0": Pose(calm=True),
    "idle_1": Pose(calm=True, eyes="blink", turn=(2, 3, 0), look=(-1, -4, 2), wind=(0.7, -0.4),
                   right=((-5.6, -0.3, 10.5), (-6.0, -1.3, 8.4)), left=((5.5, 0.2, 10.4), (6.0, 0, 7.9))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    "startled_0": _STARTLED,
    "startled_1": replace(_STARTLED, ticks=2, turn=(-5, 0, 0), look=(-8, 0, 0), drop=-0.5, flare=0.6,
                          wind=(0, -0.8)),
    "startled_2": _PANIC,
    "startled_3": replace(_PANIC, ticks=0, drop=-0.1, turn=(2, 0, 3), look=(-2, 0, -4), flare=0.4, wind=(0.6, 0.5)),
    "hold_0": _HOLD,
    "hold_1": replace(_HOLD, eyes="blink", look=(-2, -3, 2), vial=(4, 0, 0), wind=(0.4, 0)),
    "hold_2": replace(_HOLD, eyes="blink", look=(0, -6, 3), vial=(10, 1, 0), wind=(0.7, -0.3),
                      right=((-5.6, 0.0, 10.4), (-5.6, -1.9, 8.4))),
    "hold_3": replace(_HOLD, eyes="blink", look=(-2, -3, 1), vial=(-6, 1, 0), wind=(-0.5, 0.2)),
    "flask_0": Pose(eyes="fierce", turn=(-5, -14, -5), look=(-4, 2, 4), wind=(1.1, 0.9), vial=(-6, 0, 0),
                    right=((-7.8, -0.4, 15.4), (-9.6, -1.1, 21.6)), left=((5.9, -1.5, 10.2), (1.0, -5.0, 9.6)),
                    feet=((-3.4, 2.4, 4.6), (3.0, -0.6, 2.0)), knees=((-4.4, -3.1, 7.0), None)),
    "flask_1": Pose(eyes="fierce", turn=(13, 12, 5), look=(-9, 0, -4), drop=2.3, shift=-0.6, feet=_LUNGE,
                    wind=(1.2, -1.2), flare=1, vial=(180, 0, 2.2), right=((-5.4, -3.4, 7.2), (-4.4, -5.6, 3.6)),
                    left=((6.6, 0.4, 10.6), (7.4, -1.0, 14.4)),
                    arc=((-11.5, -2, 21.5), (-16.5, -4, 8), (-6.8, -6, 1.2)),
                    drops=((-9.6, -4.6, 2.4), (-7.4, -5.6, 3.6))),
    "flask_2": Pose(eyes="fierce", turn=(17, 30, 3), look=(-12, 3, -3), drop=3.5, shift=-0.4, feet=_LUNGE,
                    wind=(-1.4, 0.4), right=((-2.0, -6.4, 6.0), (3.3, -7.2, 2.6)),
                    left=((4.9, 4.2, 9.0), (3.4, 5.0, 7.2)),
                    arc=((-12.5, -3, 12.5), (-10, -9, -2), (8.5, -9.5, 1.6))),
    "flask_3": Pose(eyes="fierce", turn=(11, 34, 2), look=(-9, 4, -2), drop=2.8, shift=-0.3, feet=_LUNGE,
                    wind=(-0.7, -0.6), right=((-1.6, -6.2, 8.6), (3.6, -5.8, 11.2)),
                    left=((5.0, 4.0, 9.4), (4.2, 4.4, 7.2)),
                    arc=((3.6, -8.6, 0.6), (6.6, -8.2, 1.2), (8.0, -7.4, 4.8))),
}

_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
_OTHER = ("walk_2", "walk_3", "walk_0", "walk_1")
ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    4: ("startled_0", "startled_1", "startled_2", "startled_3"),
    6: ("flask_0", "flask_1", "flask_2", "flask_3"),
    7: ("hold_0", "hold_1", "hold_2", "hold_3"),
    22: ("hold_0", "hold_1"),
}
# Facing south and east he opens on the left foot, facing north and west on the right.
DIRECTIONS = {1: (_WALK, _OTHER, _OTHER, _WALK)}


def _rig(p):
    rig = Rig(_default_pose(torso_offset=(p.shift, 0, 0.6 - p.drop), torso_rot=p.turn, head_rot=p.look,
                            grid_pad=(72, 64, 72)))
    for i, side in enumerate((-1, 1)):
        hip = rig.world_of_torso((side * 1.8, 0, 7.4))
        ankle = p.feet[i]
        lift = ankle[2] - 2.0
        knee = p.knees[i] or (0.45 * hip[0] + 0.55 * ankle[0] + side * 0.15,
                              0.5 * ankle[1] - 0.6 - 0.3 * max(p.drop, 0) - 1.2 * lift,
                              0.5 * (hip[2] + ankle[2]) + 0.2)
        toe = (side * 0.35, -1.9, -0.95 - 0.5 * lift)
        rig.legs[i] = hip, knee, ankle, toe, lift == 0
        elbow, hand = (p.right, p.left)[i]
        rig.arms[i] = rig.world_of_torso((side * 4.0, 0, 12.7)), elbow, hand
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, grounded in rig.legs:
        d = smin(sd_capsule(*xyz, *hip, *knee, 2.0, 1.75), sd_capsule(*xyz, *knee, *ankle, 1.75, 1.6), 0.4)
        color = shade(d, _JEANS, light=(0, 0, 1), t=(0.3, -0.5, -0.8))
        color = put(color, np.abs(rig.X - knee[0]) > 1.0, P["FW_2"])
        side = np.sign(hip[0])
        color = put(color, (rig.X - knee[0]) * side < -1.05, P["MINT_SH"])
        color = put(color, Rig.along(*xyz, knee, ankle) > 0.86, P["MINT_SH"])
        col = put(col, d <= 0, color)
        heel = np.add(ankle, (0, 0.95, -0.6 + 0.2 * toe[2] + 0.2))
        tip = np.add(ankle, toe)
        shoe = smin(sd_capsule(*xyz, *heel, *tip, 1.5, 1.5),
                    sd_ellipsoid(*xyz, ankle[0], ankle[1] - 0.1, ankle[2] - 0.35, 1.7, 1.9, 1.15), 0.3)
        if grounded:
            shoe = np.maximum(shoe, -rig.Z)
        color = shade(shoe, _SHOE, light=_SOFT, t=(0.75, 0, -0.5))
        t = Rig.along(*xyz, heel, tip)
        # Worn leather catches the light in one patch on each toe cap.
        cap = (t > 0.85) & (rig.Z > tip[2] + 0.8) & (np.abs(rig.X - tip[0] - 0.2 * side) < 1.2)
        color = put(color, cap, P["BOAR_DUN"])
        color = put(color, cap & (np.abs(rig.X - tip[0]) < 0.6), P["BOAR_KHAKI"])
        col = put(col, shoe <= 0, color)
    rig.col = col


def _shirt(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    body = sd_round_box(x, y, z, 0, -0.3, 10.4, 3.3, 2.4, 3.9, 0.9)
    color = np.where(z > 9.7, P["WHITE_HI"], np.where(ax < 1.6, P["SKY_HI"], P["FW_2"]))
    color = put(color, (z < 9.0) & (ax < 0.5), P["MINT_SH"])
    belt = np.abs(z - 9.35) < 0.5
    color = put(color, belt, P["EYE_PUPIL"])
    color = put(color, belt & (ax < 0.5), P["NG_2"])
    color = put(color, (z > 13.4) & (y < 0), P["SNOUT_MID"])
    col = put(rig.col, body <= 0, color)
    neck = sd_capsule(x, y, z, 0, -0.1, 13, 0, -0.1, 15, 2.0, 1.9)
    col = put(col, neck <= 0, P["HAT_DEEP"])
    # The tie bulges past the coat, which is how the profile drawing shows it.
    swing = np.clip((13.4 - z) / 3.4, 0, 1)
    tx, ty = x - 0.5 * p.wind[0] * swing, y + 0.75 * max(p.wind[1], 0) * swing
    tie = sd_round_box(tx, ty, z, 0, -3.35, 11.75, 0.55, 0.75, 1.8, 0.1)
    knot = sd_round_box(x, y, z, 0, -3.1, 13.4, 0.8, 0.8, 0.5, 0.2)
    d = np.minimum(tie, knot)
    color = np.where((knot < tie) | (tx < 0.25), P["EYE_GLOW_RED"], P["RED_HI"])
    rig.col = put(col, d <= 0, color)


def _coat(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    low = np.clip((11.5 - z) / 6, 0, 1.2) ** 1.2
    cx = x - 0.75 * p.wind[0] * low
    cy = y - 0.6 * p.wind[1] * low * np.clip(0.5 + y / 4, 0, 1)
    coat = sd_round_box(cx, cy, z, 0, 0.1, 9.6, 3.95 + 0.75 * low, 2.95 + 0.45 * low, 4.6, 1.1)
    yoke = sd_round_box(x, y, z, 0, 0.1, 12.95, 4.6, 2.75, 1.3, 1.0)
    collar = sd_round_box(x, y, z, 0, 0.6, 14.1, 3.3, 2.7, 0.85, 0.6)
    d = smin(smin(coat, yoke, 0.5), collar, 0.3)
    gap = 1.3 + 0.22 * np.clip(10 - z, 0, 4)
    hem = 5.2 + 0.25 * np.cos(1.7 * x)
    mask = (d <= 0) & ~((y < -1.2) & (np.abs(cx) < gap)) & (z > hem)
    color = shade(d, _COAT, light=(0, -0.3, 0.95), t=(0.42, -0.1, -0.35))
    front, back = y < -1.6, y > 1.6
    # Soft folds: two creases down the back, a stitched half belt, grey seams.
    color = put(color, front, P["SMOKE_HI"])
    color = put(color, front & (np.abs(cx) < gap + 0.85), P["BOAR_GREY"])
    color = put(color, front & (np.abs(cx) > gap + 0.85) & (np.abs(cx) < gap + 1.4), P["WHITE_HI"])
    color = put(color, back & (np.abs(ax - 1.4) < 0.3) & (z > 9.4) & (z < 12.2), P["NG_1"])
    color = put(color, back & (np.abs(z - 8.4) < 0.3) & (ax < 2.3), P["NG_2"])
    color = put(color, back & (ax < 0.3) & (z < 7.8), P["NG_2"])
    color = put(color, (front | back) & (np.abs(cx) > 3.9 + 0.6 * low), P["NG_2"])
    color = put(color, z < hem + 0.6, P["BOAR_GREY"])
    # Pen clip and pocket mouth on his left breast.
    pocket = front & (np.abs(x - 3.2) < 0.6)
    color = put(color, pocket & (np.abs(z - 10.7) < 0.3), P["WHITE_HI"])
    color = put(color, pocket & (np.abs(z - 11.5) < 0.55), P["EYE_PUPIL"])
    rig.col = put(rig.col, mask, color)


def _arms(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        cuff = np.add(elbow, 0.66 * np.subtract(hand, elbow))
        fore = sd_capsule(*xyz, *elbow, *cuff, 1.5, 1.62)
        d = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.55, 1.5), fore, 0.4)
        t = Rig.along(*xyz, elbow, cuff)
        d = np.maximum(d, 2 * (t - 1.1))  # flat cuff, so the fist is never sunk in it
        color = shade(d, _COAT, light=(0, -0.3, 0.95), t=(0.4, -0.1, -0.5))
        color = put(color, (t > 0.8) & (fore < 0.3), P["BOAR_GREY"])
        fist = smin(sd_round_box(*xyz, *hand, 1.25, 1.25, 1.25, 0.8),
                    sd_ellipsoid(*xyz, hand[0] - 0.8 * side, hand[1] - 0.7, hand[2] + 0.4, 0.6, 0.6, 0.6), 0.2)
        col = put(col, fist <= 0, shade(fist, _SKIN, light=_SOFT, t=(0.3, -0.1, -0.5)))
        col = put(col, d <= 0, color)
    rig.col = col
    if p.vial:
        _vial(rig, p, rig.arms[0][2])


def _vial(rig, p, hand):
    """Stoppered tube standing in his right fist. `vial` is its tilt, the liquid's slosh
    and how far the fist has slid up the glass."""
    tilt, slosh, grip = p.vial
    a = np.radians(tilt)
    dx, dz = rig.X - hand[0], rig.Z - hand[2]
    u = dx * np.cos(a) - dz * np.sin(a)
    t = dx * np.sin(a) + dz * np.cos(a) + grip
    v = rig.Y - hand[1] + (0 if grip else 0.9)
    d = np.maximum(np.hypot(u, v) - 1.05, np.abs(t - 2.6) - 2.9)
    light = u < 0
    level = t + 0.4 * slosh * u
    color = np.where(light, P["CB_MID"], P["MF_NAVY"])
    color = put(color, level > 2.3, np.where(light, P["AMBER_HI"], P["GI_ORG_MID"]))
    color = put(color, t > 3.6, P["NG_5"])
    color = put(color, t > 4.4, np.where(light, P["CB_HI"], P["GEM_BLUE"]))
    rig.col = put(rig.col, (d <= 0) & (t > 0.9 + grip), color)


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, -0.1, 20.2, 5.1, 5.1, 5.2)
    cheeks = sd_ellipsoid(x, y, z, 0, -0.75, 17.3, 5.15, 4.85, 2.7)
    chin = sd_ellipsoid(x, y, z, 0, -1.5, 15.5, 3.5, 3.6, 1.4)
    head = smin(smin(skull, cheeks, 0.9), chin, 0.7)
    color = shade(head, _SKIN, light=_SOFT, t=(0.36, 0.0, -0.4))
    color = put(color, (z < 15.3) & (y > -4.4), P["HAT_DEEP"])
    col = put(rig.col, head <= 0, color)
    nose = sd_bezier_spike(x, y, z, (0, -5.3, 17.7), (0, -6.3, 16.9), (0, -5.0, 16.1), 0.55, 0.9, 0.6, steps=6)
    col = put(col, nose <= 0, put(np.full_like(col, P["SKIN_W_HI"]), z < 16.15, P["OCHRE_MID"]))
    mouth = (head <= 0) & (y < -4) & (ax < 1.1) & (np.abs(z - 15.25) < 0.26)
    col = put(col, mouth, P["TAN_SH"])
    for side in (-1, 1):
        ear = sd_ellipsoid(x * side, y, z, 5.3, 0.6, 17.2, 1.0, 1.25, 1.6)
        ecol = shade(ear, _SKIN, light=_SOFT, t=(0.2, -0.2, -0.6))
        ecol = put(ecol, (np.hypot(y - 0.4, z - 17.1) < 0.6) & (x * side > 5.7), P["HAT_DEEP"])
        col = put(col, ear <= 0, ecol)
    rig.col = col


def _glasses(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    # The lenses wrap with the brow, so the profile still sees glass and rim.
    plane = np.interp(ax, (0, 1.2, 2.4, 3.4, 4.3, 5.2), (-5.7, -5.45, -4.75, -4.0, -2.9, -0.4))
    arc = np.interp(ax, (0, 1.2, 2.4, 3.4, 4.3), (0, 1.22, 2.61, 3.86, 5.28))
    u, v = arc - 2.5, z - 18.6
    r = np.hypot(u, 0.88 * v)
    lens = (r < 1.35) & (y > plane - 0.25) & (y < plane + 1.4)
    glass = np.where(v > 0.5, P["NG_2"], P["EYE_WHITE"])
    inner = u < 0.0
    if p.eyes == "blink":
        glass = put(np.full_like(glass, P["HAT_SH"]), np.abs(v + 0.25) < 0.26, P["TAN_SH"])
        glass = put(glass, v < -0.5, P["TAN_HI"])
    elif p.eyes == "wide":
        glass = put(glass, inner, P["EYE_WHITE"])
        glass = put(glass, inner & (v < 0.0) & (u > -1.0), P["EYE_PUPIL"])
    else:
        pupil = (u > -0.95) & (u < 0.05)
        glass = put(glass, pupil, P["BOAR_DUN"])
        glass = put(glass, pupil & (v > -0.45) & (v < 0.8), P["EYE_PUPIL"])
        if p.eyes == "fierce":
            glass = put(glass, v > 0.8 + 0.4 * u, P["EYE_PUPIL"])
    rim = np.maximum(np.abs(r - 1.68) - 0.4, np.abs(y - plane - 0.3) - 0.55)
    bridge = sd_capsule(x, y, z, -0.9, -5.75, 19.0, 0.9, -5.75, 19.0, 0.36)
    frame = np.minimum(rim, bridge)
    for side in (-1, 1):
        frame = np.minimum(frame, sd_bezier_spike(x * side, y, z, (3.6, -4.0, 18.8), (5.5, -2.7, 18.6),
                                                  (5.5, 0.2, 18.2), 0.36, 0.3, 0.3, steps=6))
    rig.col = put(put(rig.col, lens, glass), frame <= 0, P["EYE_PUPIL"])


_NECK = (0, 0, 14.4)
# Loose hairs: root, tip. Uneven on purpose, as drawn.
_STRANDS = (
    ((0.6, -0.4, 26.6), (3.0, 3.0, 29.6)),
    ((-2.2, -1.6, 26.2), (-4.0, -3.4, 28.0)),
    ((-4.4, -0.5, 24.6), (-7.2, 0.6, 26.2)),
    ((4.4, 0.6, 24.6), (7.2, 1.0, 25.4)),
    ((0.3, -4.0, 25.0), (-0.8, -7.6, 26.0)),
    ((1.0, 5.0, 25.0), (1.8, 7.9, 26.4)),
)
# Short frizz around the outline: azimuth in degrees (0 is his face), height, length.
_FRIZZ = tuple((a, 22 + 2.3 * np.sin(2.1 * i), 1.0 + 0.5 * np.sin(3.7 * i + 1))
               for i, a in enumerate((-62, -84, -108, -131, -158, 176, 151, 127, 104, 79, 57, -22, 31)))


def _hair(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    wx, wy = p.wind
    nape = sd_ellipsoid(x, y, z, 0, 1.7, 18.6, 4.9, 4.3, 4.4)
    # The mop shears after the head and its lower edge fans out in a shock.
    high = np.clip((z - 21) / 5, 0, 1)
    fan = 1 + 0.2 * p.flare * np.clip(1 - np.abs(z - 21.8) / 2.6, 0, 1)
    u, v = (x - 0.4 * wx * high) / fan, (y - 0.4 * wy * high) / fan
    au = np.abs(u)
    az = np.arctan2(u, -v)
    frizz = 0.12 * np.sin(9 * az + 1.3 * np.sin(z)) + 0.08 * np.sin(17 * az + z)
    dome = sd_ellipsoid(u, v, z, 0, 0.8, 22.4, 6.2, 5.9, 4.7)
    quiff = sd_ellipsoid(u, v, z, 0, -3.4, 23.2, 4.9, 2.4, 2.7)
    mop = smin(dome, quiff, 0.35) + frizz
    smooth = mop - frizz
    for deg, height, length in _FRIZZ:
        a = np.radians(deg)
        out = np.array((np.sin(a), -np.cos(a), 0.3))
        base = np.array((0, 0.7, height)) + out * 5.3
        mop = smin(mop, sd_capsule(u, v, z, *base, *(base + out * (0.2 + length)), 0.8, 0.3), 0.3)
    turn = np.degrees(np.abs(az))
    edge = np.interp(turn, (0, 40, 62, 105, 125, 180), (21.3, 20.7, 20.0, 19.4, 16.6, 15.6))
    edge = edge + 0.55 * np.sin(13 * az) * np.interp(turn, (0, 110, 130), (0.6, 0.6, 1.6))
    mask = (mop <= 0) & (z > edge)

    lit, _ = sdf_light_and_crease(smooth, light=(0, -0.1, 0.99))
    comb = np.sin(11 * az + 1.2 * np.sin(0.7 * z))
    patch = np.hypot((au - 3.4) / 2.3, (v - 1.0) / 3.4) + 0.3 * comb
    color = np.where((lit > 0.45) & (patch < 1), P["BOAR_KHAKI"], P["BOAR_DUN"])
    color = put(color, (lit > 0) & (comb > np.where(z < 24.5, 0.95, 0.8)), P["NG_6"])
    color = put(color, z < edge + 0.6, P["NG_6"])
    # Combed back off the brow: a light streak climbs to the crown on each side.
    front = (v < -3.4) & (au < 5.6)
    streak = au - 4.7 + 0.62 * (z - 21.2)
    color = put(color, front, P["NG_6"])
    color = put(color, front & (np.abs(streak + 1.7) < 0.4), P["BOAR_DUN"])
    color = put(color, front & (np.abs(streak) < 0.75), P["BOAR_KHAKI"])
    color = put(color, front & (np.abs(streak) < 0.45) & (z > 23), P["NG_2"])
    color = put(color, (np.abs(v + 3.2 - 0.25 * (24 - z)) < 0.35) & (au > 1.5), P["NG_6"])
    # Dappled light and a dark parting on the back of the head.
    back = v > 3
    color = put(color, back & (np.abs(au - 2.4 - 0.4 * (23 - z)) < 0.5) & (z > 21) & (comb < 0.2), P["BOAR_KHAKI"])
    color = put(color, back & (au < 0.5) & (z > 22.5), P["NG_6"])

    ears = (np.abs(x) > 4.2) & (np.abs(y - 0.3) < 2.0) & (z < 19.3)
    col = put(rig.col, (nape <= 0) & (y > 0.9) & ~ears & (z > 14.2), P["NG_6"])
    col = put(col, mask, color)
    for i, (root, tip) in enumerate(_STRANDS):
        lag = 1 if i % 2 else 0.8
        end = tip[0] + lag * wx, tip[1] + lag * wy, tip[2] + 1.2 * p.flare
        if p.calm:
            # The free ends hang in the air where they were while the head nods,
            # which also keeps the outline of the standing loops the same size.
            rest = Pose()
            still = np.add(_fwd_rotate(np.subtract(tip, _NECK), rest.look), (0, 0, _NECK[2] + 0.6))
            end = _inv_transform(*still, rig.head_pivot, p.look, _NECK)
        mid = (0.5 * (root[0] + tip[0]) - 0.7 * wx, 0.5 * (root[1] + tip[1]) - 0.7 * wy,
               max(root[2], tip[2]) + 0.4)
        d = sd_bezier_spike(x, y, z, root, mid, end, 0.5, 0.42, 0.4, steps=6)
        t = Rig.along(x, y, z, root, end)
        col = put(col, (d <= 0) & (col == 0), np.where(t > 0.72, P["BOAR_DUN"], P["NG_6"]))
    rig.col = col


def _effects(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    if p.arc:
        d = sd_bezier_spike(*xyz, *p.arc, 0.3, 0.9, 0.55, steps=16)
        col = put(col, (d <= 0) & (col == 0), P["WHITE_HI"])
    for spot in p.drops:
        col = put(col, (sd_ellipsoid(*xyz, *spot, 0.7, 0.7, 0.7) <= 0), P["JEAN_SH"])
    # Alarm ticks sit behind his left temple: the one corner that lands on the
    # drawn side of the picture from all four directions.
    reach = (0, 0.4, 1.3, 2.6)[p.ticks]
    for dx, dy, dz in ((2.0, 1.6, 4.6), (4.0, 3.4, 4.4), (5.6, 4.6, 2.6)) if p.ticks else ():
        unit = np.array((dx, dy, dz)) / np.hypot(np.hypot(dx, dy), dz)
        base = np.array((1.8, 3.0, 23.6 - p.drop)) + unit * (6.6 + reach)
        d = sd_capsule(*xyz, *base, *(base + unit * (1.3 if p.ticks == 3 else 1.6 + reach)), 0.5)
        col = put(col, (d <= 0) & (col == 0), P["WHITE_HI"])
    rig.col = col


def build(char_name, pose_name):
    assert char_name == "scientist"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _shirt(rig, p)
    _coat(rig, p)
    _face(rig, p)
    _glasses(rig, p)
    _hair(rig, p)
    _arms(rig, p)
    _effects(rig, p)
    return rig.finish()
