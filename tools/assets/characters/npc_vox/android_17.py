"""Android 17. CharacterDef 10 carries the silver remote in his right hand."""
import numpy as np

from npc_vox.androids import arms_and_hands, legs_and_boots
from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin


def _stance(*, spread=3, stride=0, step=0, drop=0, lean=0, turn=0, tilt=0,
            look=(-3, 0, 0), right=None, left=None, expr="open", wind=0,
            arc=None, marks=0, palm=0, shift=0):
    """The hip follows the supporting boot. Hand targets are in field pixels."""
    pose = _default_pose(torso_offset=(shift, 0, 0.65-drop), torso_rot=(lean, turn, tilt),
                         head_rot=look, expr=expr, grid_pad=(54, 58, 68))
    pose.update(wind=wind, arc=arc, marks=marks, palm=palm)
    for side, limb, arm in ((-1, "r", right), (1, "l", left)):
        y = side * stride
        lift = max(0, -side * step)
        pose[limb + "_leg"] = (
            (side * 3.8, 0, 8.6),
            (side * (spread + 0.35*drop) / 0.8, y*0.52 - 0.6 - drop*0.75 - lift, 5.2-drop*0.5+lift),
            (side * spread / 1.12, y+lift, 2.45+lift),
            (side * 0.36, -2.0, -1.05+lift*0.32),
        )
        if arm is None:
            swing = -y - side*step
            arm = ((side * 5.45, swing * 0.6, 10.75-drop),
                   (side * 5.36, swing - 0.7, 7.7-drop+abs(swing)*0.46))
        pose[limb + "_arm"] = ((side*4, 0, 13), *arm)
    return pose


def _mirror(pose):
    # Only the joints reverse. Keep the hair part and belt on their usual sides.
    result = dict(pose, palm=-pose["palm"])
    for key in ("torso_rot", "head_rot"):
        pitch, yaw, roll = pose[key]
        result[key] = (pitch, -yaw, -roll)
    for part in ("arm", "leg"):
        for new, old in (("l", "r"), ("r", "l")):
            result[f"{new}_{part}"] = tuple((-x, y, z) for x, y, z in pose[f"{old}_{part}"])
    if pose["arc"]:
        result["arc"] = tuple((-x, y, z) for x, y, z in pose["arc"])
    return result


def _flight(bob, pitch, trail):
    # The four frames alternate two heights. The heels and hair trail the head.
    h = 8.9 + bob
    pose = _default_pose(fly_mode=True, torso_offset=(0, 0, h-11.4), torso_rot=(84+pitch*4, 0, 0),
                         head_offset=(0, -2.5, -1.3), head_rot=(5+pitch*2, 0, 0), grid_pad=(42, 76, 48))
    pose.update(wind=2+trail, arc=None, marks=0, palm=0)
    for side, limb in ((-1, "r"), (1, "l")):
        z = h + side*0.45
        pose[limb + "_leg"] = ((side*3.8, 3.2, z), (side*3, 6.1, z-0.8+trail*0.4),
                               (side*3.4, 9.6, z+0.9+trail*0.9), (0, 1.85+pitch*0.35, 1.1))
        pose[limb + "_arm"] = ((side*4, -2, z), (side*5, 0.8, z-1.2+pitch*0.4),
                               (side*5.2, 4, z-0.8+pitch*0.7))
    return pose


def _collapse(last):
    # Facing west in the source. He drops to a seated sprawl, then bows.
    pose = _stance(drop=4.8, lean=38 if last else 25, look=(47 if last else 25, 0, 3),
                   expr="blink", right=((-5.7, -1, 4.3), (-7.2, -3.2, 1.35)),
                   left=((5.6, 1.7, 4.2), (6.6, 2.4, 1.36)), wind=-1)
    pose["torso_offset"] = (0, 1.6, -4.15)
    pose["r_leg"] = ((-3.8, 1.5, 3.7), (-5.3, -2.7, 3.55), (-3.9, -6.5, 2.15), (-0.3, -1.6, -0.8))
    pose["l_leg"] = ((3.8, 1.5, 3.7), (5.8, -2.6, 3.65), (4.4, -5.8, 2.15), (0.25, -1.6, -0.8))
    return pose


def _kick(knee, ankle, toe, **kwargs):
    pose = _stance(**kwargs)
    pose["r_leg"] = ((-3.8, 0, 8.6), knee, ankle, toe)
    pose["l_leg"] = ((3.8, 0, 8.6), (2.1, -0.8, 5.1), (0.75, 0, 2.45), (0.15, -2, -1.05))
    return pose


POSES = {
    # A slow blink and a small hitch of the wrist. The crown and heels hold.
    "idle_0": _stance(stride=0.55),
    "idle_1": _stance(stride=0.55, expr="blink", wind=1, right=((-5.6, -0.4, 11), (-5.1, -2.1, 8.6))),
    "walk_0": _stance(spread=2.55, stride=3.45, lean=6, turn=-10, drop=0.55, wind=1),
    "walk_1": _stance(spread=2.3, step=-1.2, lean=4, drop=-0.3, shift=-0.55),
    "walk_2": _stance(spread=2.55, stride=-3.45, lean=6, turn=10, drop=0.55, wind=1),
    "walk_3": _stance(spread=2.3, step=1.2, lean=4, drop=-0.3, shift=0.55),
    "hurt_0": _stance(spread=3.4, stride=1.4, lean=-12, look=(-12, 0, 6), expr="wince", marks=1,
                      left=((6, -1.8, 11.6), (4.2, -5, 14.5)), wind=1),
    "hurt_1": _stance(spread=4.6, stride=-1, lean=-18, turn=-15, look=(-18, -12, 9),
                      expr="wince", marks=2, left=((5.4, -3.2, 12.5), (3.4, -6.5, 15.7)), wind=2),
    "hurt_2": _stance(spread=4.3, lean=-8, look=(-9, 0, 7), expr="wince",
                      left=((5.6, -2, 11.8), (4.6, -5.3, 14.4)), wind=1),
    "hurt_3": _stance(spread=3.5, lean=3, expr="blink", left=((5, -0.7, 11), (4.4, -3.4, 10.4))),
    "fall_0": _stance(spread=3.2, stride=1.2, lean=-8, look=(-10, 0, 0), expr="wince",
                      right=((-5.2, -3.4, 12), (-5, -6.5, 13.4))),
    "fall_1": _stance(spread=3.8, stride=2, drop=2.6, lean=-29, look=(-25, -7, 3), expr="wince",
                      right=((-5, -3.4, 10.8), (-4.2, -7.5, 12.2)), left=((5.3, 3.1, 7), (5, 5, 3.6)), wind=-1),
    "ko_0": _collapse(False),
    "ko_1": _collapse(True),
    "fly_0": _flight(0, -1, 0),
    "fly_1": _flight(1, 0, 1),
    "fly_2": _flight(0, 1, 0),
    "fly_3": _flight(1, 0, -1),
}

# The remote follows the right fist through the passing and contact drawings.
REMOTE = {a: tuple("remote_" + k for k in keys) for a, keys in (
    (0, ("idle_0", "idle_1")), (1, ("walk_0", "walk_1", "walk_2", "walk_3"))
)}
for name, base, angle in zip(REMOTE[0]+REMOTE[1], ("idle_0", "idle_1", "walk_1", "walk_2", "walk_3", "walk_0"),
                             (0, 0, 0, 1, 0, -0.5), strict=True):
    POSES[name] = dict(POSES[base], remote=angle)


def _strike_poses():
    guard = ((-5.3, -2.8, 10.8), (-3.4, -5.6, 12.7))
    ready = _stance(spread=4.1, stride=-1, turn=27, right=guard,
                    left=((6.6, 2.1, 14), (8, 1.6, 17.4)), wind=1)
    # Front: two opposing downward strikes. The wrist crosses the knees.
    low = (
        ready,
        _stance(spread=4.6, lean=13, turn=-12, drop=1.3, wind=2,
                left=((6.8, -1.9, 10.3), (7.4, -4.8, 7.5)),
                arc=((9, 0, 16), (12, -5, 8), (8, -6, 4))),
        _stance(spread=4.8, lean=22, turn=-37, drop=2.5, wind=1,
                left=((3.2, -5.5, 8.3), (-0.7, -7.6, 5.4)),
                arc=((10, -5, 9), (7, -8, 1.4), (-2.4, -9, 3.5))),
        _stance(spread=4.4, lean=7, turn=-48, drop=1, wind=-1,
                left=((1, -6.6, 11), (-2.6, -6.3, 11.3)),
                arc=((-1.4, -8, 4), (-3.7, -7, 4.8), (-5, -7, 6.2))),
    )
    # Rear: the arm winds up past the crown instead of sweeping low.
    high = (
        ready,
        _stance(spread=4.3, turn=4, lean=-8, left=((6.3, -3, 16), (5.9, -6.8, 19.8)),
                arc=((10, -1, 15), (11, -5, 21), (6, -7, 27))),
        _stance(spread=4.5, turn=-34, lean=10, left=((2, -6.1, 16), (-1.9, -7.5, 19.6)),
                arc=((9, -6, 23), (0, -10, 36), (-9, -6, 23))),
        _stance(spread=4.7, turn=-57, lean=8, left=((-1, -6, 14), (-6.2, -5.6, 15.9)),
                arc=((-7, -6, 22), (-8, -5, 20), (-9, -4, 18))),
    )
    side = (
        ready,
        _stance(spread=3.3, stride=2, lean=8, turn=-28, wind=2,
                left=((5, -5.2, 13), (4.4, -9.1, 13.5)), arc=((6, 0, 18), (6, -5, 16), (6, -9, 15.4))),
        _stance(spread=3.2, stride=3, lean=15, turn=-30, drop=1.7,
                left=((4, -5, 9.7), (3, -8, 6.4)), arc=((6, -9, 15), (6, -12, 10), (5, -9, 6.5))),
        _stance(spread=3.5, stride=2, lean=6, turn=-12, left=((5, -2.4, 10), (5, -5.5, 8.1)),
                arc=((5, -9, 6), (5, -8, 5), (5, -6.1, 4.7))),
    )
    hook = (
        _stance(spread=3.5, stride=-2, turn=31, left=((6, 3.6, 12), (5, 6, 13.5)), right=guard),
        _stance(spread=3.2, stride=-2, turn=-33, lean=7, left=((5, -5.2, 13), (2.6, -9.5, 13.2)),
                arc=((8, 4, 14), (10, -9, 14), (3, -11.8, 13))),
        _stance(spread=3.3, stride=2, turn=-74, look=(0, -25, 0),
                left=((-1, -6.8, 13.4), (-5.6, -6, 13.1)), arc=((7, -7, 14), (0, -17, 13), (-8, -5, 13))),
        _stance(spread=3.7, stride=1, turn=-64, look=(0, -28, 0), left=((-2, -4.6, 12), (-5.8, -3.6, 11))),
    )
    return low, high, side, hook


def _kicks():
    start = _kick((-7, -3, 12), (-8.8, -4, 16.7), (-1.1, 0, 1.65), lean=-8, tilt=-12,
                  left=((5.4, -1, 11), (5.3, -3.7, 8.6)), wind=1)
    low = (
        start,
        _kick((-6, -4, 7), (-7.8, -6, 4.7), (-1, -1.5, -0.5), lean=11, tilt=-12,
              arc=((-10, -4, 14), (-12, -6, 8), (-8, -7, 2.7))),
        _kick((-3, -5.7, 5.2), (1.3, -8, 3.2), (0.9, -1.5, -0.4), lean=9, turn=35, tilt=-6,
              arc=((-9, -6, 3), (-4, -10, -1), (6.5, -9, 2.9))),
        _kick((-4, -3.2, 6.8), (-2.8, 1.3, 4.7), (0, -1.5, -1), lean=3, turn=12,
              arc=((5, -7, 3), (7, -7, 4), (8, -6, 5))),
    )
    high = (
        start,
        _kick((-5, -4, 13), (-6, -6.4, 18), (-0.7, -0.3, 1.9), lean=-9, tilt=-13,
              arc=((-10, -5, 10), (-11, -7, 18), (-7, -8, 25))),
        _kick((-2, -6, 12), (2, -8, 17), (1, -0.3, 1.5), turn=24, lean=-10, tilt=-8,
              arc=((-8, -8, 25), (0, -10, 36), (9, -8, 23))),
        low[-1],
    )
    side = (
        _kick((-4, 2, 6), (-4, 6.2, 8.6), (0, 1, 1), lean=15),
        _kick((-4, -5, 9.7), (-4, -10, 11), (0, -1, 1), lean=-10, wind=2,
              arc=((-5, 5, 12), (-6, -8, 16), (-5, -12, 11))),
        _kick((-4, -5.6, 10.5), (-4, -10.2, 12), (0, -1.6, 0.3), lean=-14, wind=1,
              arc=((-5, -12, 12), (-5, -13.2, 13.1), (-5, -12.7, 14.6))),
        low[-1],
    )
    return low, high, side


def _sequence(prefix, frames):
    keys = tuple(f"{prefix}_{i}" for i in range(len(frames)))
    POSES.update(zip(keys, frames, strict=True))
    return keys


ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    1: ("walk_0", "walk_1", "walk_2", "walk_3"),
    2: ("hurt_0", "hurt_1", "hurt_2", "hurt_3"),
    3: ("fall_0", "fall_1", "ko_0", "ko_1"),
    12: ("fly_0", "fly_1", "fly_2", "fly_3"),
}
_low, _high, _side, _hook = _strike_poses()
_kick_low, _kick_high, _kick_side = _kicks()
_west_walk = ("walk_1", "walk_2", "walk_3", "walk_0")
_cast = _sequence("ki_blast", (
    _stance(spread=3.5, turn=22, right=((-6, -1, 11.5), (-4.8, -4, 12.1)),
            left=((5.7, -3, 12.2), (3, -6, 13.4))),
    _stance(spread=4.5, turn=-20, lean=8, drop=1, palm=1, wind=2,
            left=((5.1, -5.2, 11.6), (4.6, -9, 11.8))),
    _stance(spread=4.5, turn=20, lean=8, drop=1, palm=-1, wind=1,
            right=((-5.1, -5.2, 11.6), (-4.6, -9, 11.8))),
))
DIRECTIONS = {
    1: (ANIMATIONS[1], ANIMATIONS[1], _west_walk, _west_walk),
    5: (_cast, _cast, _cast, _cast),
    6: (_sequence("punch_l", _low), _sequence("over_l", _high), *[_sequence("swing", _side)] * 2),
    7: (_sequence("punch_r", tuple(map(_mirror, _low))), _sequence("over_r", tuple(map(_mirror, _high))),
        *[_sequence("hook", _hook)] * 2),
    8: (_sequence("kick", _kick_low), _sequence("kick_high", _kick_high), *[_sequence("kick_side", _kick_side)] * 2),
}

def _head(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    mask, color, _ = chibi_head(x, y, z, RAMPS["skin_w"], ears=False)
    jaw = sd_round_box(x, y, z, 0, -2.4, 17.1, 4.3, 3.35, 2.45, 1.48)
    mask |= jaw <= 0
    color = put(color, jaw <= 0, shade(jaw, RAMPS["skin_w"]))
    front = (y < -3.4) & (ax > 0.75) & (ax < 3.7)
    brow = 18.95 + 0.38 * (ax - 1.2)
    if rig.pose["expr"] == "open":
        eye = front & (z < brow - 0.2) & (z > 16.9 + 0.19 * (ax-2.1)**2)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, eye & (ax < 2.36), P["PLASMA_SH"])
        color = put(color, eye & (ax < 2.1) & (z > 17.7), P["EYE_PUPIL"])
    else:
        lash = 17.75 + (0.32 * (ax - 2) if rig.pose["expr"] == "wince" else 0.13 * (ax - 2)**2)
        color = put(color, front & (np.abs(z - lash) < 0.31), P["EYE_PUPIL"])
    color = put(color, front & (np.abs(z - brow) < 0.46), P["EYE_BROW"])
    color = put(color, (y < -5.35) & (ax < 1.26) & (np.abs(z - 15.95 - x*0.1) < 0.31), P["MOUTH"])
    rig.col = put(rig.col, mask, color)

    # A divided crown and a wide, straight curtain. The ends lift away
    # from the scarf in flight. Shape the hairline around the eyes in profile.
    wind = rig.pose["wind"]
    lift = np.clip((22-z)/9, 0, 1)
    depth = y - wind * lift * 0.78
    crown = sd_ellipsoid(x, y, z, 0, 0, 22.65, 6.28, 6.03, 5.57)
    back = sd_round_box(x, depth, z, 0, 2.65, 20.25, 6.18, 3.74, 5.9, 2.75)
    lock = sd_capsule(ax, depth, z, 4.55, -3.4, 22.25, 5.44, -1.85, 14.65, 2.18, 1.43)
    hair = smin(smin(crown, back, 0.72), lock, 0.69)
    hair = np.maximum(hair, 14.7 - 0.35*ax + 0.45*wind - z)
    hair = np.maximum(hair, -4.2 + 0.45*(20-z) - depth)
    hair = np.maximum(hair, np.minimum(4.05 - ax, np.minimum(-1.9 - y, 22.8 - ax*0.57 - z)))
    part = sd_capsule(x, y, z, 0, -5.6, 21.75, 0, -0.5, 28.7, 0.45, 0.82)
    hair = np.maximum(hair, -part)
    color = shade(hair, RAMPS["hair_blk"], t=(1.1, 0.65, -0.24), curv_k=0.5)
    shine = (ax > 1.27) & (ax < 3.05) & (y < -1.7)
    color = put(color, shine & (np.abs(z - 25.85 + ax*0.16) < 0.55), P["NG_5"])
    color = put(color, shine & (np.abs(z - 23.7 + ax*0.2) < 0.48), P["NG_4"])
    color = put(color, (ax > 1.3) & (ax < 3.3) & (y > 2.3) & (np.abs(z-26.1) < 0.44), P["NG_5"])
    rig.col = put(rig.col, hair <= 0, color)


def _clothes(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    body = sd_round_box(x, y, z, 0, 0, 10.6, 3.47, 2.45, 3.34, 1.16)
    rig.col = put(rig.col, body <= 0, shade(body, RAMPS["black"]))
    belt = sd_round_box(x, y, z, 0, 0, 8.18, 3.6, 2.6, 0.62, 0.36)
    buckle = (np.abs(x) < 0.8) & (y < -2.32)
    rig.col = put(rig.col, belt <= 0, np.where(buckle, P["TAN_HI"], shade(belt, RAMPS["brown"])))

    def shoe(color, d, ankle, grounded):
        # The narrow green stripe sits above the violet toe and white trim.
        knee, toe = next((k, t) for _, k, a, t, _ in rig.legs if a == ankle)
        along = Rig.along(rig.X, rig.Y, rig.Z, ankle, knee)
        tip = np.add(ankle, toe)
        length = Rig.along(rig.X, rig.Y, rig.Z, ankle, tip)
        color = put(color, (along > 0.09) & (length < 0.2), P["CG_SH"])
        color = put(color, (along <= 0.09) & (along > -0.13), P["JEAN_MID"])
        return put(color, (along < -0.14) | (length > 0.88), P["NG_3"])

    legs_and_boots(rig, RAMPS["jeans"], RAMPS["black"], thigh=(1.95, 1.8), calf=(1.78, 1.52),
                   boot_fn=shoe, boot_r=(1.55, 1.45))
    arms_and_hands(rig, RAMPS["black"], RAMPS["skin_w"], upper=(1.55, 1.45), fore=(1.45, 1.3),
                   hand_r=(1.47, 1.32, 1.4), cuff=RAMPS["metal"], cuff_at=0.28)
    if rig.pose["palm"]:
        side = rig.pose["palm"]
        hand = rig.arms[side > 0][2]
        for finger in (-1, 0, 1):
            x, y, z = hand
            tip = (x+0.69*finger, y-0.42, z+2.55-0.34*abs(finger))
            d = sd_capsule(rig.X, rig.Y, rig.Z, *hand, *tip, 0.62, 0.49)
            rig.col = put(rig.col, d <= 0, shade(d, RAMPS["skin_w"]))


def _scarf(rig):
    xyz = rig.Tx, rig.Ty, rig.Tz
    wind = rig.pose["wind"]
    # Folded triangular kerchief in front, two pointed ends behind the neck.
    ring = sd_ellipsoid(*xyz, 0, -0.2, 14.15, 4.25, 3.78, 1.88)
    bib = sd_bezier_spike(*xyz, (0, -2.8, 14.3), (0, -4.1, 12.7), (0, -3.4, 10.3),
                          3.1, 2.3, 0.4, flat_axis=(0, 1, 0), flat_scale=2.2, steps=6)
    scarf = smin(ring, bib, 0.38)
    for side in (-1, 1):
        tip = (side*7.45, 7.68 + wind*0.36, 14.65 + wind*0.58*side)
        tail = sd_bezier_spike(*xyz, (side*1.6, 2.5, 14.2), (side*4.4, 6.35, 12.95), tip,
                               1.45, 1.45, 0.42, steps=6)
        scarf = np.minimum(scarf, tail)
    color = shade(scarf, RAMPS["orange"], t=(0.72, 0.18, -0.6))
    fold = (rig.Ty < -3.9) & (np.abs(rig.Tz - 12.7 - 0.36 * np.abs(rig.Tx)) < 0.23)
    rig.col = put(rig.col, scarf <= 0, np.where(fold, P["GINGER_SH"], color))


def _remote(rig):
    x, y, z = rig.arms[0][2]
    # The remote turns upward through the forward swing of the walk.
    angle = rig.pose["remote"] * 1.94 + 0.54
    c, s = np.cos(angle), np.sin(angle)
    u = rig.X - x
    v = (rig.Y-y)*c - (rig.Z-z)*s
    w = (rig.Z-z)*c + (rig.Y-y)*s
    d = sd_round_box(u, v, w, 0.45, -0.45, -2, 1.32, 0.77, 2.04, 0.4)
    paint = shade(d, RAMPS["metal"])
    bright = (w > -2.65) & (w < -1.18)
    paint = np.where(bright, P["WHITE_HI"], paint)
    button = (np.abs(w + 2.84) < 0.54) & (np.abs(u - 0.4) < 0.66)
    rig.col = put(rig.col, d <= 0, np.where(button, P["EYE_GLOW_RED"], paint))


def _effects(rig):
    arc = rig.pose["arc"]
    if arc:
        streak = sd_bezier_spike(rig.X, rig.Y, rig.Z, *arc, 0.28, 0.84, 0.36)
        rig.col = put(rig.col, (streak <= 0) & (rig.col == 0), P["WHITE_HI"])
    marks = rig.pose["marks"]
    if marks:
        for i in range(3):
            x, z = 4.8 + i*1.35 + marks*0.65, 29.5 - i*1.15
            tick = sd_capsule(rig.Hx, rig.Hy, rig.Hz, x, -3, z, x+0.6, -3, z+1-i*0.6, 0.39)
            rig.col = put(rig.col, tick <= 0, P["WHITE_HI"])


def build(char_name, pose_name):
    pose = POSES[pose_name]
    rig = Rig(pose)
    rig.arms = [(rig.world_of_torso((side*4.12, 0, 12.85)), elbow, hand)
                for side, (_, elbow, hand) in zip((-1, 1), rig.arms, strict=True)]
    _clothes(rig)
    _scarf(rig)
    _head(rig)
    if "remote" in pose:
        _remote(rig)
    _effects(rig)
    return rig.finish()
