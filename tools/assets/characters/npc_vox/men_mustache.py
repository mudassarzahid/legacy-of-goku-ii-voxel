"""Bearded townsmen with big hair (CharacterDefs 85 and 86): one drawing, two sets of clothes."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, sdf_light_and_crease, smin

_SKIN = ramp("SKIN_HI", "SKIN_MID", "CHESTNUT_HI", "TAN_MID")
_BARE = ramp("SKIN_HI", "SKIN_MID", "CHESTNUT_HI", "HAT_DEEP")
_HAIR = ramp("CHESTNUT_MID", "DINO_RED_MID", "BROWN_MID", "CHESTNUT_SH", "DINO_RED_SH")
_PINK, _TAN = P["DINO_RED_HI"], P["TAN_MID"]
_SOFT = (0, -0.48, 0.88)  # no side component, so both halves shade alike
# Shirt from light to its dark lining, then trousers from light to dark.
_CLOTHES = {
    "man_mustache_green": (ramp("NG_1", "NG_2", "BOAR_GREY", "NG_4", "NG_6"),
                           ramp("GREEN_HI", "GREEN_MID", "GREEN_SH", "GREEN_DEEP")),
    "man_mustache_yellow": (ramp("FIRE_HI", "MF_ORANGE", "AMBER_MID", "GI_ORG_MID", "BOOT_MID"),
                            ramp("CB_MID", "CB_SH", "CB_DEEP", "MF_NAVY")),
}


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    drop: float = 0
    shift: float = 0
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    # Per side, his right then his left: ankle and foot pitch (toes up is positive), elbow, hand.
    feet: tuple = ((-2.6, 0.3, 2.1, 0), (2.6, 0.3, 2.1, 0))
    arms: tuple = (((-5.3, 0.4, 10.3), (-6.0, -0.2, 7.5)), ((5.3, 0.4, 10.3), (6.0, -0.2, 7.5)))
    sway: tuple = (0, 0)


def _pair(lead, front, back):
    """Order a front and a back limb by the side that leads (-1 his right, 1 his left)."""
    return tuple((side * a[0], *a[1:]) for side, a in ((-1, front if lead < 0 else back),
                                                       (1, front if lead > 0 else back)))


def _step(lead):
    elbows = _pair(-lead, (4.9, -1.5, 10.0), (5.2, 2.2, 10.4))
    hands = _pair(-lead, (4.4, -4.3, 8.5), (6.0, 3.5, 8.6))
    return Pose(drop=1, turn=(4, 9 * lead, 0), look=(1, 0, 0), sway=(0.35 * lead, 0.5),
                feet=_pair(lead, (2.2, -4.2, 2.7, 24), (2.3, 4.0, 3.7, -48)),
                arms=tuple(zip(elbows, hands, strict=True)))


def _pass(lead, front):
    """`lead` is the foot swinging through. The front drawing already shows it reaching
    out, the rear and side ones still show it lifted behind."""
    swing, stance = ((1.9, -2.4, 2.75, -14), (2.1, 1.3, 2.1, 0)) if front else ((2.4, 2.3, 4.0, -42), (2.4, -0.2, 2.1, 0))
    return replace(Pose(), shift=-0.35 * lead, turn=(1, 2 * lead, -1.2 * lead), look=(-1, 0, 0),
                   sway=(-0.4 * lead, -0.35), feet=_pair(lead, swing, stance),
                   arms=tuple(zip(_pair(-lead, (5.3, 0.0, 10.3), (5.3, 0.7, 10.3)),
                                  _pair(-lead, (6.0, -0.8, 7.6), (6.0, 0.5, 7.5)), strict=True)))


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True),
    "walk_0": _step(-1),
    "walk_1": _pass(1, False),
    "walk_2": _step(1),
    "walk_3": _pass(-1, False),
    "walk_front_0": _pass(1, True),
    "walk_front_1": _pass(-1, True),
}

_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
ANIMATIONS = {}
# The rear view has nothing to blink with, and is drawn still.
DIRECTIONS = {
    0: (("idle_0", "idle_1"), ("idle_0", "idle_0"), ("idle_0", "idle_1"), ("idle_0", "idle_1")),
    1: (("walk_0", "walk_front_0", "walk_2", "walk_front_1"), _WALK, _WALK[2:] + _WALK[:2], _WALK),
}


def _rig(p):
    rig = Rig(_default_pose(torso_offset=(p.shift, 0, 0.6 - p.drop), torso_rot=p.turn, head_rot=p.look,
                            grid_pad=(44, 44, 66)))
    for i, side in enumerate((-1, 1)):
        hip = rig.world_of_torso((side * 1.35, 0, 8.3))
        x, y, z, pitch = p.feet[i]
        knee = (0.4 * hip[0] + 0.6 * x + 0.1 * side, 0.5 * (hip[1] + y) - 0.35 - 0.55 * (z - 2.1),
                0.5 * (hip[2] + z) + 0.25)
        rig.legs[i] = hip, knee, (x, y, z), pitch, side
        rig.arms[i] = rig.world_of_torso((side * 3.9, 0, 12.6)), *(np.add(j, (p.shift, 0, -p.drop)) for j in p.arms[i])
    return rig


def _legs(rig, cloth):
    x, y, z = xyz = rig.X, rig.Y, rig.Z
    seat = sd_round_box(rig.Tx, rig.Ty, rig.Tz, 0, 0, 8.3, 2.95, 2.2, 1.3, 1.0)
    col = put(rig.col, seat <= 0, shade(seat, cloth, light=(0, 0, 1), t=(0.7, -0.5, -0.9)))
    for hip, knee, ankle, pitch, side in rig.legs:
        col = put(col, *_foot(xyz, ankle, pitch, side))
        # Bell bottoms: tight on the thigh, twice as wide over the foot.
        hem = np.add(ankle, np.subtract(ankle, knee) * 0.1)
        t = Rig.along(*xyz, knee, hem)
        d = smin(sd_capsule(*xyz, *hip, *knee, 1.7, 1.75), sd_capsule(*xyz, *knee, *hem, 1.75, 2.35), 0.4)
        d = np.maximum(d, 3 * (t - 0.86))
        color = shade(d, cloth, light=(0, -0.25, 0.97), t=(0.8, -0.35, -0.8))
        crease = side * (x - knee[0] - (hem[0] - knee[0]) * np.clip(t, 0, 1))
        front = np.abs(y - knee[1] - (hem[1] - knee[1]) * np.clip(t, 0, 1)) > 0.9
        color = put(color, front & (np.abs(crease - 0.25) < 0.55) & (z < hip[2] - 0.6), cloth[0])
        color = put(color, front & (np.abs(crease + 0.75) < 0.45), cloth[1])
        color = put(color, (np.abs(crease) > 1.45) | (t > 0.72), cloth[2])
        col = put(col, d <= 0, color)
    rig.col = col


def _foot(xyz, ankle, pitch, side):
    """Bare foot on a thin sandal sole with one strap over the instep."""
    x, y, z = _inv_transform(*xyz, ankle, (pitch, 14 * side, 0), (0, 0, 2.1))
    sole = sd_round_box(x, y, z, 0, -1.0, 0.45, 1.6, 2.75, 0.45, 0.3)
    foot = smin(sd_capsule(x, y, z, 0, 0.6, 1.5, 0, -2.2, 1.15, 1.35, 1.2), sd_capsule(x, y, z, 0, 0.3, 1.5, 0, 0.3, 3.4, 1.2), 0.3)
    color = shade(foot, _SKIN, light=_SOFT, t=(0.6, 0.0, -0.6))
    color = put(color, np.abs(y + 1.2 + 0.35 * np.abs(x)) < 0.5, P["HAT_DEEP"])
    d = np.minimum(sole, np.maximum(foot, 0.7 - z))
    return d <= 0, np.where(sole <= 0, P["HAT_DEEP"], color)


def _shirt(rig, cloth):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    wide = np.interp(z, (8.6, 9.6, 11.4, 12.8, 14), (2.85, 2.95, 3.7, 4.0, 3.2))
    deep = np.interp(z, (8.6, 10, 12, 14), (2.35, 2.35, 2.6, 2.2))
    d = np.maximum((np.hypot(x / wide, y / deep) - 1) * 2.4, np.abs(z - 11.3) - 2.9)
    belt = (d <= 0.2) & (z < 9.9)
    col = put(rig.col, belt & (z > 8.7), put(np.full_like(rig.col, P["DINO_RED_MID"]), ax > 2.3, P["DINO_RED_SH"]))

    neck = sd_capsule(x, y, z, 0, 0.1, 13, 0, -0.3, 15.5, 2.1)
    # The scoop is lowest over the breastbone and climbs to the shoulders.
    scoop = np.where(y < 0, 12.0 + 0.16 * ax**2, 13.2 + 0.03 * ax**2)
    below = scoop - z
    cowl = d - 0.55 * np.clip(1 - np.abs(below - 0.9) / 1.3, 0, 1)
    caps = sd_ellipsoid(ax, y, z, 4.0, 0, 12.75, 1.95, 2.15, 1.5)
    top = smin(cowl, caps, 0.3)
    hem = np.where(y < 0, 8.9 + 0.55 * ax, 10.0)
    color = shade(top, cloth[:4], light=(0, -0.2, 0.98), t=(0.85, -0.2, -0.7))
    color = put(color, (below > 0.6) & (below < 1.9) & (ax < 3.4), np.where(ax < 2, cloth[0], cloth[1]))
    fold = np.abs(below - 2.3 + 0.12 * ax)
    color = put(color, (fold < 0.35) & (ax < 3.6), cloth[2])
    color = put(color, below < 0.6, cloth[3])
    color = put(color, (y > 0) & (ax < 0.4), cloth[2])
    color = put(color, (below > 2.6) & (ax > 1.7), cloth[2])
    color = put(color, (below > 2.6) & (np.abs(ax - 0.9) < 0.35), cloth[2])
    color = put(color, (caps < cowl) & (z < 12.3), cloth[4])
    skin = shade(np.minimum(d, neck), _SKIN, light=_SOFT, t=(0.9, 0.5, -0.4))
    col = put(col, (neck <= 0) | ((d <= -0.2) & (z > 11)), skin)
    rig.col = put(col, (top <= 0) & (below > 0) & (z > hem), color)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        bicep = np.add(shoulder, elbow) / 2
        d = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.4, 1.3), sd_ellipsoid(*xyz, *bicep, 1.65, 1.7, 1.4), 0.3)
        d = smin(d, sd_capsule(*xyz, *elbow, *hand, 1.4, 1.1), 0.3)
        fist = sd_round_box(*xyz, *hand, 1.35, 1.4, 1.3, 0.9)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.7 * side, hand[1] - 1.15, hand[2] + 0.25, 0.6, 0.6, 0.8)
        d = smin(d, smin(fist, thumb, 0.2), 0.25)
        color = shade(d, _BARE, light=(0, -0.12, 0.99), t=(0.88, 0.25, -0.45))
        col = put(col, (d <= 0) & (col == 0), color)
    rig.col = col


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.4, 20.2, 5.4, 5.3, 5.2)
    jaw = sd_round_box(x, y, z, 0, -0.6, 18.0, 4.9, 5.3, 3.9, 2.6)
    # Flat planes either side of the nose, so each eye turns the corner once.
    jaw = np.maximum(jaw, 0.78 * (0.78 * np.maximum(ax - 0.5, 0) - y - 5.8))
    head = smin(skull, jaw, 0.5)
    color = shade(head, _SKIN, light=(0, -0.85, 0.5), t=(0.4, -0.2, -0.6))
    # Tanned cheeks, so the whites of the eyes stay narrow.
    color = put(color, (ax > 2.5) & (y < 0), np.where(ax < 3.8, P["SKIN_MID"], P["CHESTNUT_HI"]))
    # The far end of each eye is drawn lower: seen from above, a level line round
    # the corner of the face climbs outwards and would look like a scowl.
    high = z + 0.25 * np.clip(ax - 0.5, 0, 3)
    front = (y < -2.6) & (ax > 0.5) & (ax < 2.5) & (high < 19.7)
    if p.blink:
        # Lids a shade under the nose: any paler and they pass for open whites.
        color = put(color, front, P["SKIN_MID"])
        color = put(color, front & (np.abs(high - 17.35) < 0.3), P["TAN_SH"])
        color = put(color, front & (np.abs(high - 19.35) < 0.3), P["CHESTNUT_HI"])
    else:
        eye = front & (high > 16.6)
        color = put(color, eye, np.where(high > 19.1, P["SNOUT_HI"], P["EYE_WHITE"]))
        color = put(color, eye & (ax < 1.5), P["EYE_PUPIL"])
    # The roots of the fringe lie on the brow, so no camera looks under them at bare skin.
    root = 20.0 + 0.3 * np.cos(4.2 * x) - 0.3 * np.maximum(ax - 2.7, 0)**2
    color = put(color, high > root, np.where(np.sin(4.2 * x + 1) > 0.3, _HAIR[2], _HAIR[4]))
    col = put(rig.col, head <= 0, color)
    nose = sd_ellipsoid(x, y, z, 0, -5.95, 17.2, 0.75, 0.85, 0.75)
    col = put(col, nose <= 0, np.where(z < 16.9, P["CHESTNUT_HI"], P["SKIN_HI"]))
    ear = sd_ellipsoid(ax, y, z, 6.0, 0.9, 17.7, 1.25, 1.35, 1.65)
    color = shade(ear, _SKIN, light=_SOFT, t=(0.3, -0.3, -0.8))
    color = put(color, (np.hypot(y - 0.8, z - 17.5) < 0.6) & (ax > 6.4), P["TAN_MID"])
    rig.col = put(col, ear <= 0, color)


def _beard(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    chin = sd_ellipsoid(x, y, z, 0, -2.6, 15.0, 3.5, 3.1, 1.55)
    strap = sd_bezier_spike(ax, y, z, (2.4, -3.9, 15.0), (4.6, -2.6, 14.6), (5.0, -0.6, 17.6), 0.8, 0.75, 0.6, steps=6)
    tache = sd_bezier_spike(ax, y, z, (0, -5.45, 16.2), (1.5, -5.3, 16.35), (3.2, -3.8, 15.1), 0.5, 0.75, 0.45, steps=6)
    d = np.minimum(np.minimum(chin, strap), tache)
    hair = np.sin(3.6 * ax + 0.7) > 0.25
    color = np.where(hair, _HAIR[2], _HAIR[4])
    color = put(color, tache <= 0, np.where(hair, _HAIR[1], _HAIR[3]))
    color = put(color, (z < 14.5) & (tache > 0), _HAIR[4])
    rig.col = put(rig.col, d <= 0, color)
    lip = (y < -4.0) & (ax < 1.2) & (np.abs(z - 15.1 - 0.25 * ax) < 0.35) & (rig.col != 0)
    rig.col = put(rig.col, lip, _PINK)


# Fringe and temple locks: root, bend, tip, and the three radii. The tips are
# uneven on purpose, as drawn, and climb at the temples: from the raised camera
# anything lower there would hide the eye in profile.
_FRINGE = (
    ((0.4, -3.5, 25.0), (-0.3, -7.2, 24.0), (-0.2, -6.2, 20.0), 1.3, 1.4, 0.45),
    ((-1.2, -3.4, 25.0), (-2.8, -7.1, 23.8), (-2.2, -5.7, 20.5), 1.3, 1.5, 0.45),
    ((1.6, -3.4, 25.0), (2.6, -7.1, 24.0), (2.0, -5.8, 20.8), 1.3, 1.5, 0.45),
    ((-2.6, -2.8, 24.6), (-5.0, -5.6, 23.8), (-4.2, -4.2, 20.3), 1.4, 1.5, 0.45),
    ((2.8, -2.8, 24.6), (4.9, -5.7, 23.9), (4.1, -4.3, 20.6), 1.4, 1.5, 0.45),
    ((-3.6, -1.2, 24.4), (-7.2, -2.6, 23.6), (-6.1, -1.9, 19.0), 1.5, 1.5, 0.5),
    ((3.6, -1.2, 24.4), (7.2, -2.6, 23.6), (6.1, -2.0, 19.3), 1.5, 1.5, 0.5),
)
_SIDES = (
    ((4.2, 0.6, 24.0), (8.0, 0.6, 22.8), (6.95, 0.8, 19.4), 1.6, 1.7, 0.7),
    ((4.8, -1.3, 21.5), (6.1, -1.9, 20.0), (4.7, -1.6, 16.6), 1.2, 1.1, 0.5),
)
# (degrees round from the face, highest point, length, colour): the ring of light,
# which dips towards the middle of the back.
_GLINTS = (
    (4, 25.0, 1.0, _TAN), (6, 24.0, 1.6, _PINK), (15, 24.2, 0.9, _PINK), (-19, 24.2, 1.7, _PINK),
    (-36, 23.2, 1.6, _PINK), (-49, 23.6, 1.1, _TAN), (34, 23.6, 1.1, _PINK), (58, 23.0, 1.2, _TAN),
    (-72, 24.0, 1.7, _PINK), (74, 24.0, 1.7, _PINK), (-98, 22.8, 1.2, _TAN), (98, 22.8, 1.2, _TAN),
    (128, 23.4, 3.0, _TAN), (136, 22.4, 2.0, _PINK), (150, 21.4, 1.1, _PINK), (166, 21.2, 1.0, _TAN), (166, 20.2, 1.0, _PINK),
    (-128, 23.6, 2.8, _TAN), (-139, 22.4, 2.0, _PINK), (-152, 22.0, 1.1, _TAN), (-157, 21.0, 1.0, _PINK),
    (-172, 21.0, 1.9, _PINK),
)


def _hair(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    low = np.clip((22 - z) / 7, 0, 1)
    u, v = x - p.sway[0] * low, y - p.sway[1] * low * np.clip(0.5 + y / 5, 0, 1)
    au = np.abs(u)
    az = np.arctan2(u, 0.9 - v)
    turn = np.degrees(np.abs(az))
    # Combs run down from the crown and deepen towards the ends.
    comb = np.sin(11 * az + 0.7 * np.sin(3 * az))
    ridge = (0.08 + 0.2 * np.clip((26 - z) / 6, 0, 1)) * comb
    cap = sd_ellipsoid(u, v - 0.14 * np.clip(z - 21, 0, 9), z, 0, 0.6, 21.3, 7.3, 6.3, 6.7) - ridge
    edge = np.interp(turn, (0, 70, 90, 105, 125), (22.2, 22.2, 20.0, 19.2, 15))
    back = sd_ellipsoid(u, v, z, 0, 1.4, 18.9, 6.75, 5.35, 5.9) - ridge
    d = np.minimum(np.maximum(cap, edge - z), np.maximum(back, 2.4 - y))
    for lock in _FRINGE:
        d = smin(d, sd_bezier_spike(u, v, z, *lock, steps=6), 0.15)
    for lock in _SIDES:
        d = np.minimum(d, sd_bezier_spike(au, v, z, *lock, steps=6))
    for side in (-1, 1):
        tuft = sd_bezier_spike(u * side, v, z, (1.9, 1.6, 26.6), (1.9, 1.5, 28.2), (1.2, 1.2, 29.1), 1.6, 1.1, 0.6, steps=5)
        d = np.minimum(d, tuft)

    top, curve = sdf_light_and_crease(d, light=(0, 0, 1))
    under = z - np.interp(turn, (0, 60, 110, 180), (22.8, 22.6, 21.0, 18.5))
    # Copper and chestnut strands side by side mix to the drawn colour.
    copper = np.where(np.sin(29 * az + 2 * comb) > -0.1, _HAIR[1], _HAIR[0])
    crown = np.where((comb > -0.85) | (z > 26), copper, _HAIR[2])
    ends = np.where(comb > 0.4, copper, np.where(comb > -0.35, _HAIR[2], np.where(turn < 115, _HAIR[4], _HAIR[3])))
    color = np.where(under > 0, crown, ends)
    color = put(color, (curve < -0.06) | (top < -0.45), _HAIR[4])
    color = put(color, (au < 0.45) & (z > 26), _HAIR[3])
    deg = np.degrees(az)
    for at, high, length, tone in _GLINTS:
        if tone == _PINK and abs(at) > 115:
            tone = P["SKIN_MID"]  # the back of the head is in shade
        gap = np.abs((deg - at + 180) % 360 - 180)
        color = put(color, (gap < 3.9) & (z < high) & (z > high - length), tone)
    rig.col = put(rig.col, d <= 0, color)


def build(char_name, pose_name):
    shirt, trousers = _CLOTHES[char_name]
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig, trousers)
    _shirt(rig, shirt)
    _arms(rig)
    _face(rig, p)
    _beard(rig)
    _hair(rig, p)
    return rig.finish()
