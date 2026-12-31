"""Android 19, CharacterDef 12. Joint targets are in field pixels, facing -Y."""
import numpy as np

from npc_vox.androids import rr_badge
from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin


def _stance(*, spread=2.45, stride=0, step=0, drop=0, shift=0, turn=(0, 0, 0),
            look=(-3, 0, 0), right=None, left=None, kick=None, palm=0, expr="open", marks=0, arc=None):
    """Signed stride leads with the right boot. A passing step lifts the trailing foot."""
    pose = _default_pose(torso_offset=(shift, 0, -drop), torso_rot=turn, head_rot=look,
                         expr=expr, slash_arc=arc, grid_pad=(44, 54, 64))
    pose.update(palm=palm, marks=marks)
    for side, limb, arm in ((-1, "r", right), (1, "l", left)):
        y = side * stride
        lift = max(0, -side * step)
        knee = (side * spread, y * 0.6 - 0.5 - lift, 5.2 - drop * 0.4 + lift)
        ankle = (side * spread, y + lift, 2.2 + lift)
        toe = (side * 0.18, -1.65, -1.12 + lift * 0.35)
        if side == -1 and kick:
            knee, ankle, toe = kick
        pose[limb + "_leg"] = (
            (side * 4.1 + 2 * shift, y * 0.18, 7.8 - drop),
            (knee[0] / 0.8, *knee[1:]), (ankle[0] / 1.12, *ankle[1:]), toe,
        )
        if arm is None:
            swing = -y - side * step * 0.65
            arm = ((side * 5.9, swing * 0.5, 10.35 - drop),
                   (side * 6.1, swing - 0.9, 7.9 - drop + abs(swing) * 0.55))
        pose[limb + "_arm"] = ((side * 5, 0, 13), *arm)
    return pose


def _flight(bob, pitch, trail):
    # The feet and sleeves lag behind the cap through the two repeated heights.
    pose = _default_pose(fly_mode=True, torso_offset=(0, 0, -2.6 + bob),
                         torso_rot=(84 + 4 * pitch, 0, 0), head_offset=(0, -2.2, -2.4),
                         head_rot=(5 + pitch * 4, 0, 0), grid_pad=(40, 64, 54))
    pose.update(palm=0, marks=0)
    for side, limb in ((-1, "r"), (1, "l")):
        z = 8.8 + bob + side * 0.48
        pose[limb + "_leg"] = ((side * 4, 3.2, z), (side * 3, 6, z - 0.7 + 0.45 * trail),
                               (side * 3.4, 8.6, z + 1.2 * trail), (0, 1.7, 0.65 + 0.45 * pitch))
        pose[limb + "_arm"] = ((side * 5, -2, z), (side * 6, 0.7, z - 0.8),
                               (side * (6 + 0.4 * pitch), 3.8, z + 0.8 * trail))
    return pose


POSES = {
    "idle_0": _stance(),
    "idle_1": _stance(expr="blink", look=(0, 0, 0),
                      right=((-5.9, -0.5, 10.4), (-6.1, -1.4, 8.45)),
                      left=((5.9, -0.5, 10.4), (6.1, -1.4, 8.45))),
    "walk_0": _stance(stride=2.8, drop=0.85, turn=(4, -10, -3), shift=0.3),
    "walk_1": _stance(step=-1.05, turn=(2, -4, 0), shift=-0.35),
    "walk_2": _stance(stride=-2.8, drop=0.85, turn=(4, 10, 3), shift=-0.3),
    "walk_3": _stance(step=1.05, turn=(2, 4, 0), shift=0.35),
    "hurt_0": _stance(spread=2.85, step=1.5, shift=0.8, turn=(-9, -12, 4), look=(-12, 0, 3),
                      right=((-6.15, 0, 10.2), (-6.7, -2.3, 9.5)),
                      left=((6, -1, 11), (4.8, -4.1, 13.1)), marks=1, expr="wince"),
    "hurt_1": _stance(spread=3.1, step=2.2, shift=0.9, drop=1.5, turn=(7, -20, 6), look=(12, -9, 5),
                      right=((-5.8, -1, 9.1), (-5.1, -3.4, 10.5)),
                      left=((6.1, -2, 10.6), (4.1, -5.3, 12.8)), marks=2, expr="wince"),
    "hurt_2": _stance(spread=2.85, step=1.1, shift=0.6, turn=(-3, -10, 3), look=(-9, 0, 2),
                      left=((5.85, -1.1, 11.4), (4.95, -4.6, 12.3)), expr="wince"),
    "hurt_3": _stance(),
    "ki_blast_0": _stance(stride=2, turn=(0, -17, -4), look=(-7, 0, 0), palm=-1,
                          right=((-7, -0.5, 14), (-8.1, -3, 17.4))),
    "ki_blast_1": _stance(spread=3, stride=-2.6, drop=1.2, turn=(7, -25, 4), look=(1, 4, 0), palm=1,
                          right=((-6.3, 2, 9.2), (-5.8, -0.3, 7)),
                          left=((5.7, -5.2, 12.4), (4.9, -9.2, 13.2))),
    "ki_blast_2": _stance(spread=3, stride=2.6, drop=1.2, turn=(7, 25, -4), look=(1, -4, 0), palm=-1,
                          left=((6.3, 2, 9.2), (5.8, -0.3, 7)),
                          right=((-5.7, -5.2, 12.4), (-4.9, -9.2, 13.2))),
    "fly_0": _flight(0, -1, 0),
    "fly_1": _flight(0.7, 0, -1),
    "fly_2": _flight(0, 1, 0),
    "fly_3": _flight(0.7, 0, 1),
}
ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    1: ("walk_0", "walk_1", "walk_2", "walk_3"),
    2: ("hurt_0", "hurt_1", "hurt_2", "hurt_3"),
    5: ("ki_blast_0", "ki_blast_1", "ki_blast_2"),
    12: ("fly_0", "fly_1", "fly_2", "fly_3"),
}


def _mirror(pose):
    mirror = pose.copy()
    for part in ("arm", "leg"):
        for new, old in (("l", "r"), ("r", "l")):
            mirror[f"{new}_{part}"] = tuple((-x, y, z) for x, y, z in pose[f"{old}_{part}"])
    for key in ("torso_rot", "head_rot"):
        pitch, yaw, roll = pose[key]
        mirror[key] = (pitch, -yaw, -roll)
    x, y, z = pose["torso_offset"]
    mirror["torso_offset"] = (-x, y, z)
    if pose["slash_arc"]:
        a, b, c, *style = pose["slash_arc"]
        mirror["slash_arc"] = (*((-x, y, z) for x, y, z in (a, b, c)), *style)
    return mirror


def _arc(a, b, c):
    return a, b, c, 0.28, 0.67, 0.45, "white"


# From the front his fist cuts low. The back drawings carry it above
# the cap. In profile the other hand comes up on the return stroke.
_READY = _stance(spread=3.4, stride=-1, turn=(0, -21, 0),
                 right=((-7.4, 0.6, 14), (-10.9, -1.5, 15.1)))
_DOWN = (
    _READY,
    _stance(spread=3.8, drop=1.5, turn=(16, 8, 0), look=(6, 0, 0),
            right=((-6.8, -3.1, 8.6), (-7.6, -5.8, 5.2)), left=((6.5, 1, 11), (8.5, -1, 10.1)),
            arc=_arc((-11, -1, 15), (-13, -5, 10), (-7, -7, 4))),
    _stance(spread=3.8, drop=2.3, turn=(19, 38, 0), look=(6, 4, 0),
            right=((-3.2, -6.2, 6.7), (0.8, -8, 4)), left=((5.4, 3.8, 9.5), (7.5, 1, 11)),
            arc=_arc((-10, -5, 8), (-6, -9, 1), (2, -9, 3.4))),
    _stance(spread=3.8, drop=1.45, turn=(12, 49, 0), look=(3, 5, 0),
            right=((-1.7, -6.4, 9.2), (2.1, -6.8, 9.4)), left=((5, 2.8, 10.8), (6.2, 0.5, 9.3)),
            arc=_arc((3, -9, 3.6), (6, -8, 5), (7.3, -7, 7.8))),
)
_OVERHEAD = (
    _stance(spread=3.5, turn=(1, 7, 8), look=(0, 0, 4),
            right=((-7.7, -2.6, 15.3), (-7.6, -4.7, 19.3)),
            arc=_arc((-10, -2, 12), (-13, -4, 21), (-8, -5, 25))),
    _stance(spread=3.5, drop=0.8, turn=(4, 37, 7), look=(3, 0, 2),
            right=((-5.1, -5.9, 16.4), (-2.4, -7.5, 20.5)),
            arc=_arc((-9, -6, 22), (-4, -7, 32), (6, -6, 26))),
    _stance(spread=3.5, drop=1.2, turn=(6, 52, 1),
            right=((-2, -6.3, 14.1), (2.5, -7.4, 17.1)),
            arc=_arc((5, -6, 26), (9, -5, 24), (10.4, -5, 20.3))),
)
_ACROSS = (
    _stance(stride=-2.3, turn=(0, -29, 0),
            right=((-6.6, 3.1, 10.7), (-6, 0.2, 8.3)), left=((5.9, -3, 11.6), (4.7, -5.6, 13.1))),
    _stance(stride=2.6, drop=0.5, turn=(5, 24, 0), right=((-5.4, -5.9, 12.6), (-4.2, -10.2, 12.3)),
            left=((6.7, 3, 10.6), (6.2, 0.6, 8)), arc=_arc((-9, 4, 12), (-10, -7, 12), (-4, -11.8, 12))),
    _stance(stride=2.6, drop=0.7, turn=(6, 45, 0), right=((-3.8, -7.3, 12.1), (0.6, -10.1, 11.5)),
            left=((5.9, 4.3, 10.3), (5.7, 2.1, 8)), arc=_arc((-8, -4, 12), (-2, -16, 11), (8, -8, 11))),
    _stance(stride=2.6, drop=0.7, turn=(5, 58, 0), right=((-1.4, -6.2, 11), (3.3, -7.6, 11.6)),
            left=((5.4, 4.9, 10.2), (5.6, 3, 8)), arc=_arc((5, -11, 11), (8, -9, 11), (9.5, -6, 11))),
)
_RETURN = (
    _stance(stride=-2.6, turn=(0, 28, 0), left=((5.7, 4, 12), (5.1, 6.9, 12.2)),
            right=((-6, -3.2, 11), (-5.1, -5, 12.4))),
    _stance(stride=-2.6, turn=(4, -12, 0), left=((6.3, -2.7, 12), (6.3, -6.9, 12.5)),
            arc=_arc((9, 6, 11), (11, -3, 12), (7, -8.7, 12.7))),
    _stance(stride=-2.6, drop=0.7, turn=(4, -33, 0), left=((4.9, -5.6, 11.3), (2.8, -9.8, 10.2)),
            arc=_arc((8, -2, 12), (8, -13, 12), (2, -11, 9.5))),
    _stance(stride=-2.6, drop=0.45, turn=(3, -45, 0), left=((2, -6.1, 10.7), (-2, -7.4, 10.4))),
)

_KICK = _stance(spread=2.4, shift=1.4, turn=(-6, -18, 5), look=(-6, 0, 1),
                right=((-7.2, 0.4, 12.8), (-8.4, -2.5, 11.8)),
                left=((6.7, -2.1, 10.4), (7.4, -4.1, 8)),
                kick=((-4, -1.2, 6.9), (-5.9, 0, 5.4), (-0.55, -0.5, -1.1)))
_LOW = (
    _KICK,
    _stance(spread=1.9, shift=1.05, drop=1.35, turn=(15, 5, 5), look=(6, 0, 0),
            right=((-6, -3.9, 9.7), (-7.2, -6.7, 7.9)), left=((6.2, 0, 11), (7.2, -2.6, 12.5)),
            kick=((-2.2, -3.2, 5.6), (-0.8, -5, 3.7), (0, -1, -1.5)),
            arc=_arc((-8, -4, 9), (-6, -6, 0.7), (-1, -7, 1.5))),
    _stance(spread=1.9, shift=1, drop=1.55, turn=(13, 10, 4), look=(4, 0, 0),
            right=((-6.4, -3.7, 9.6), (-7.6, -6.8, 8.1)), left=((6.1, 0.5, 11), (7.3, -2, 12.4)),
            kick=((-1.8, -3.7, 6.1), (0.5, -5.9, 4.6), (0.3, -1.3, -1.1)),
            arc=_arc((-4, -6, 1.8), (0, -8, 0.1), (4.8, -6, 6))),
    _KICK,
)
_HIGH = (
    _stance(spread=2.1, shift=1.1, turn=(-15, -29, 7), look=(-7, 0, 0),
            kick=((-3.4, -3.4, 10.7), (-4.7, -6.1, 15.1), (0, -0.7, 1.7)),
            arc=_arc((-10, -3, 10), (-10, -6, 23), (-5, -6, 27))),
    _stance(spread=2.1, shift=1.1, turn=(-17, -34, 8), look=(-9, 0, 0),
            kick=((-2.4, -4.2, 11.4), (-2.6, -6.3, 16.5), (0, -0.6, 1.85)),
            arc=_arc((-6, -6, 25), (-1, -6, 31), (4.7, -6, 26))),
)
_SIDE = (
    _KICK,
    _stance(spread=2.1, shift=1.2, turn=(-10, -32, 6), look=(-4, 0, 0),
            right=((-6.3, 2.1, 10), (-6.7, 0.3, 7.2)), left=((6.2, -3, 11), (5.5, -6.1, 12)),
            kick=((-1.8, -4.2, 9.2), (-2.7, -8.6, 10.5), (0, -1.65, 0.15)),
            arc=_arc((-4, -2, 4.5), (-4, -9, 5), (-3, -11.6, 10))),
    _stance(spread=2.1, shift=1.2, turn=(-13, -37, 7), look=(-5, 0, 0),
            right=((-6.4, 2.8, 10.8), (-6.5, 0.5, 8.2)), left=((6, -3.2, 11.8), (5.1, -6.3, 13)),
            kick=((-1.8, -4.1, 10.1), (-2.4, -7.7, 12.7), (0, -1.7, 0.65)),
            arc=_arc((-3, -10, 7), (-3, -13.1, 12), (-3, -9.1, 16.2))),
    _stance(spread=2.1, shift=1, turn=(-5, -17, 3),
            kick=((-3.8, -2, 6.3), (-4.6, 0.1, 4.2), (0, -0.7, -1.6))),
)


def _sequence(stem, poses, mirror=False, start=0):
    names = tuple(f"{stem}_{i}" for i in range(start, start + len(poses)))
    for name, pose in zip(names, poses, strict=True):
        POSES[name] = _mirror(pose) if mirror else pose
    return names


DIRECTIONS = {}
for anim, hand, profile in ((6, "r", _ACROSS), (7, "l", _RETURN)):
    front = _sequence("punch_" + hand, _DOWN, mirror=anim == 7)
    back = front[:1] + _sequence("overhead_" + hand, _OVERHEAD, mirror=anim == 7, start=1)
    side = _sequence("slash_" + hand, profile)
    DIRECTIONS[anim] = (front, back, side, side)
front = _sequence("kick", _LOW)
back = front[:1] + _sequence("high_kick", _HIGH, start=1) + front[3:]
side = _sequence("roundhouse", _SIDE)
DIRECTIONS[8] = (front, back, side, side)


def _head(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0, 19.2, 5.28, 4.93, 4.82)
    cheeks = sd_ellipsoid(x, y, z, 0, -0.75, 17.4, 5.35, 4.6, 2.85)
    head = smin(skull, cheeks, 0.9)
    head = smin(head, sd_ellipsoid(x, y, z, 0, -1.65, 15.9, 3.6, 3.8, 1.65), 0.5)
    nose = sd_ellipsoid(x, y, z, 0, -5.23, 17.7, 0.71, 0.68, 0.56)
    head = smin(head, nose, 0.22)
    face = shade(head, RAMPS["pale"], light=(-0.25, -0.75, 0.52), t=(0.38, -0.04, -0.55))
    face = put(face, (y > 2.5) & (ax < 3.5) & (z > 16.4), P["WHITE_HI"])
    face = put(face, (y < -3.1) & (ax < 3.2) & (z > 16), P["WHITE_HI"])
    face = put(face, (nose < 0.22) & (z < 17.55), P["NG_3"])
    # The gray seams curve around the cheeks and join the temple panels.
    seam = (y < -2.05) & (np.abs(ax - (3.4 + (z - 16.1) * 0.68)) < 0.29)
    face = put(face, seam & (z < 18.4) & (z > 15.6), P["NG_4"])
    face = put(face, (ax < 1.4) & (y < -4.7) & (np.abs(z - 16.3 - 0.12 * ax**2) < 0.27), P["NG_6"])
    eye = (y < -2.55) & (ax > 0.83) & (ax < 4.1)
    brow = 19.32 + 0.26 * (ax - 1.1)
    face = put(face, eye & (abs(z - brow) < 0.48), P["DARK_DEEP"])
    expr = rig.pose["expr"]
    if expr in ("blink", "wince"):
        lid = 18.1 + (0.33 * (ax - 2) if expr == "wince" else 0.14 * (ax - 2.4)**2)
        face = put(face, eye & (abs(z - lid) < 0.36), P["DARK_DEEP"])
    else:
        iris = eye & (((ax - 2.07) / 0.88)**2 + ((z - 18.19) / 1.13)**2 < 1)
        face = put(face, iris, P["SKY_SH"])
        face = put(face, iris & (z < 18), P["SKY_MID"])
        face = put(face, iris & (z > 18.08) & (ax < 2.46), P["DARK_DEEP"])
        face = put(face, iris & (z > 18.45) & (ax > 2.08), P["WHITE_HI"])
    col = put(rig.col, head <= 0, face)
    ear = sd_ellipsoid(ax, y, z, 5.38, 0.2, 17.6, 1.02, 1.18, 1.7)
    ear_color = put(shade(ear, RAMPS["pale"]), (ax > 5.6) & (abs(z - 17.7) < 0.7), P["NG_5"])
    col = put(col, ear <= 0, ear_color)
    stud = sd_ellipsoid(ax, y, z, 5.67, -0.25, 16, 0.61, 0.64, 0.62)
    col = put(col, stud <= 0, shade(stud, RAMPS["hat"]))

    # Taper the cap above the tall band. Its two red tabs straddle a black seam.
    band = sd_round_box(x, y, z, 0, 0, 22.42, 5.15, 5.34, 1.65, 0.75)
    crown = sd_ellipsoid(x, y, z, 0, 0.1, 23.55, 5.11, 5.05, 4.2)
    point = sd_capsule(x, y, z, 0, 0.1, 25.45, 0, 0.4, 28.7, 2.7, 0.46)
    cap = np.maximum(smin(crown, point, 0.74), 23.8 - z)
    brim = np.maximum(sd_ellipsoid(x, y, z, 0, 0.15, 23.95, 5.35, 5.46, 1.1), 23.35 - z)
    cap = np.minimum(cap, brim)
    cap_color = shade(cap, RAMPS["hat"], t=(0.7, 0.13, -0.46))
    cap_color = put(cap_color, (z < 24) | (z > 28.2), P["HAT_DEEP"])
    col = put(col, cap <= 0, cap_color)
    band_color = shade(band, RAMPS["black"], t=(0.88, 0.47, -0.14))
    band_color = rr_badge(band_color, y < -4.75, x, z - 22.45, size=1.38)
    rig.col = put(col, (band <= 0) & (cap > 0), band_color)


def _coat(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = abs(x)
    body = sd_ellipsoid(x, y, z, 0, -0.1, 10.1, 4.94, 4.2, 4.65)
    coat = shade(body, RAMPS["hat"], t=(0.47, -0.03, -0.65))
    # White lapels and red lining converge just above the double sash.
    front = y < -1.75
    v = ax - 0.67 * (z - 9.15)
    coat = put(coat, front & (v < 0.96), P["DARK_DEEP"])
    coat = put(coat, front & (abs(v) < 0.66), P["WHITE_HI"])
    coat = put(coat, front & (abs(v - 1.24) < 0.33), P["RED_MID"])
    coat = put(coat, front & (ax < 0.5) & (z > 9.3) & (z < 11.6), P["RED_HI"])
    col = put(rig.col, body <= 0, coat)
    sash = sd_round_box(x, y, z, 0, -0.1, 7.7, 4.83, 4.15, 1.22, 0.85)
    red = shade(sash, RAMPS["red"], t=(0.76, 0.21, -0.41))
    red = put(red, abs(z - 7.5) < 0.3, P["RED_SH"])
    col = put(col, (sash <= 0) | ((body <= 0) & (z < 8.5)), red)
    collar = sd_ellipsoid(x, y, z, 0, 0, 13.35, 4.45, 3.82, 1.55)
    rig.col = put(col, collar <= 0, shade(collar, RAMPS["black"]))


def _limbs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for (hip, knee, ankle, _, _), (boot, _, planted) in zip(
            rig.legs, rig.boot_sdfs(r=(1.34, 1.42), cuff=(1.48, 1.46, 1.1)), strict=True):
        thigh = sd_capsule(*xyz, *hip, *knee, 2.15, 2.1)
        calf = sd_capsule(*xyz, *knee, *ankle, 1.92, 1.43)
        t = Rig.along(*xyz, knee, ankle)
        pants = smin(thigh, calf, 0.38)
        stripe = abs(rig.X - knee[0]) < 0.5
        fabric = put(shade(pants, RAMPS["orange"]), stripe, shade(pants, RAMPS["hat"]))
        col = put(col, (pants <= 0) & (t < 0.55), fabric)
        shoe = shade(boot, RAMPS["pale"])
        if planted:
            shoe = put(shoe, rig.Z < 0.53, P["NG_5"])
        col = put(col, boot <= 0, shoe)
        sock = put(shade(calf, RAMPS["hat"]), (t > 0.86) | (t < 0.53), P["HAT_DEEP"])
        col = put(col, (calf < 0.14) & (t > 0.43) & (t < 1.03), sock)

    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.57, 1.33)
        sleeve = sd_capsule(*xyz, *elbow, *hand, 1.47, 1.22)
        arm = smin(upper, sleeve, 0.46)
        t = Rig.along(*xyz, elbow, hand)
        col = put(col, arm <= 0, shade(arm, RAMPS["hat"]))
        puff = sd_ellipsoid(*xyz, *shoulder, 2.27, 2.1, 1.76)
        col = put(col, puff <= 0, shade(puff, RAMPS["black"]))
        col = put(col, (sleeve < 0.17) & (t > 0.55) & (t < 0.78), P["HAT_DEEP"])
        fist = sd_round_box(*xyz, *hand, 1.37, 1.33, 1.33, 0.74)
        thumb = sd_ellipsoid(*xyz, hand[0] - side, hand[1] - 0.55, hand[2] + 0.24, 0.68, 0.73, 0.72)
        fist = np.minimum(fist, thumb)
        if rig.pose["palm"] == side:
            fingers = sd_round_box(*xyz, hand[0], hand[1], hand[2] + 1.1, 1.45, 0.72, 1.48, 0.51)
            fist = np.minimum(fist, fingers)
        color = shade(fist, RAMPS["pale"])
        if rig.pose["palm"] == side:
            disk = sd_ellipsoid(*xyz, hand[0], hand[1] - 1.23, hand[2], 0.84, 0.45, 0.8)
            color = put(color, disk <= 0, P["RED_HI"])
        col = put(col, fist <= 0, color)
    rig.col = col


def build(char_name, pose_name):
    pose = POSES[pose_name]
    rig = Rig(pose)
    rig.arms = [(rig.world_of_torso((side * 5.15, 0, 12.9)), elbow, hand)
                for side, (_, elbow, hand) in zip((-1, 1), rig.arms, strict=True)]
    _limbs(rig)
    _coat(rig)
    _head(rig)
    rig.effects()
    if marks := pose["marks"]:
        for i in range(2):
            x = -6.5 + i * 2.2 - marks * 0.65
            z = 25.65 + i * 1.9 + marks
            tick = sd_capsule(rig.Hx, rig.Hy, rig.Hz, x, -3.4, z, x + 1.1 / marks,
                              -3.5, z - 1.1 / marks, 0.51, 0.32)
            rig.col = put(rig.col, tick <= 0, P["WHITE_HI"])
    return rig.finish()
