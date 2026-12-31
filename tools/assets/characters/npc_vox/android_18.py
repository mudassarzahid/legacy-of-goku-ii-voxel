"""Android 18 (CharacterDef 11). Joint targets are in pixels, facing -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Pose:
    turn: tuple = (1, 0, 0)
    look: tuple = (-4, 0, 0)
    right: tuple = ((-5.3, 0, 11), (-5.7, -0.5, 8.3))
    left: tuple = ((5.3, 0, 11), (5.7, -0.5, 8.3))
    width: float = 2.45
    stride: float = 0.6
    drop: float = 0
    shift: float = 0
    step: float = 0
    kick: tuple = ()
    expr: str = "open"
    wind: float = 0
    marks: int = 0
    arc: tuple = ()
    palm: int = 0
    mirror: bool = False
    flight: tuple = ()


def _walk(side, passing):
    if passing:
        return Pose(turn=(4, -5, -2), look=(-4, 0, 2), width=1.95, stride=0.7, step=1.15,
                    drop=0.45, shift=-0.65, right=((-5, -1.3, 10.7), (-5, -3.2, 8.9)),
                    left=((5.4, 1.1, 10.7), (5.5, 1.5, 8.1)), wind=-0.6, mirror=side < 0)
    return Pose(turn=(7, -12, -3), look=(-3, -3, 1), width=2.1, stride=3.55, drop=1.2,
                right=((-5.1, 1.6, 10), (-5.5, 3.2, 7.6)),
                left=((5.3, -2.7, 10.6), (4.2, -5.3, 11.6)), wind=0.85, mirror=side < 0)


_WINCE = Pose(turn=(-6, -8, 4), look=(-5, -6, 7), drop=0.7, width=3, stride=-1.9, expr="wince",
              right=((-5.5, -1.6, 10.5), (-6.5, -3, 8.2)), left=((5.5, -2, 10), (6.2, -4, 9.5)))
_FOLD = Pose(turn=(12, -6, 1), look=(12, -2, 3), drop=2.3, width=3.2, stride=-1.9, expr="wince",
             right=((-4, -3.1, 8.7), (-1.5, -5.4, 10.6)), left=((4, -3, 8.5), (1.3, -5.4, 10.5)))

POSES = {
    "idle_0": Pose(look=(-4, 1, -3), turn=(1, 4, -2), shift=0.2),
    "idle_1": Pose(look=(3, -4, 2), turn=(3, -3, 1), shift=-0.2, expr="blink", wind=0.35,
                   right=((-5.4, -0.9, 10.8), (-5.7, -1.7, 8.6)), left=((5.1, 0.5, 11.2), (5.6, 0.1, 8.3))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    "hurt_0": replace(_WINCE, marks=1, wind=1),
    "hurt_1": replace(_FOLD, marks=2, wind=-0.7),
    "hurt_2": replace(_FOLD, drop=3.7, turn=(18, 3, 0), look=(18, 2, 1), wind=0.9,
                      right=((-4, -4.4, 7.6), (-1.6, -6.6, 10)), left=((4, -4, 7.3), (1.2, -6.6, 10))),
    "hurt_3": Pose(turn=(6, 4, -2), look=(4, 0, 1), drop=2.2, width=3.3, stride=-1.9,
                   right=((-5, -1, 9.3), (-5.7, -3, 7.2)), left=((4.5, -2, 9.1), (4.1, -4, 8.5))),
    "stagger_0": replace(_WINCE, marks=3, wind=0.6),
    "stagger_1": replace(_FOLD, drop=3.1, look=(17, -3, 1)),
    "stagger_2": Pose(turn=(19, 3, 2), look=(21, 0, 4), drop=4.4, width=3.4, stride=-1.9, expr="wince",
                      right=((-4.8, -2, 7.1), (-5.5, -3.7, 5)), left=((4.5, -2, 7.4), (5.2, -3.5, 5.3)),
                      wind=1.6),
    "stagger_3": Pose(turn=(9, 3, 1), look=(5, 0, 0), drop=3.3, width=3.4, stride=-1.9,
                      right=((-5.2, -1, 8), (-5.7, -3, 6)), left=((5.1, -1, 8.2), (5.7, -3, 6.4))),
    "startled_0": Pose(expr="alert", turn=(-5, 1, 0), look=(-9, 0, 0), marks=2, wind=0.5),
    "startled_1": Pose(expr="alert", turn=(7, -8, 0), look=(0, 0, 0), width=2.6, stride=2.25, marks=3,
                       right=((-5.1, 1, 10), (-5, -2, 11.6)), left=((5.3, 0, 10), (5.1, -2.7, 11.1))),
    "ki_blast_0": Pose(turn=(-5, 16, -5), look=(-6, 0, -4), width=3, stride=1.6, palm=-1,
                       right=((-6.7, -1, 17.4), (-7.7, -1, 22.4)), left=((5.1, -2, 10), (1, -4.5, 9.6))),
    "ki_blast_1": Pose(turn=(7, -25, -2), look=(-5, -2, 0), width=3.2, stride=1.6, palm=1, wind=1.3,
                       right=((-5.1, 2.5, 10.4), (-4.2, 0.5, 8)), left=((5.1, -6.7, 12.9), (4.2, -12.4, 13.2))),
    "ki_blast_2": Pose(turn=(6, 24, 4), look=(-3, 0, 0), width=3.2, stride=-1.6, palm=-1, wind=-1.3,
                       right=((-5.1, -6.7, 13.2), (-4.2, -12.4, 14)), left=((5.2, 2, 10), (4.5, -0.9, 7.7))),
}

POSES["alert_0"] = Pose(expr="alert", look=(-3, 0, 0))
POSES["alert_3"] = replace(POSES["startled_1"], marks=0, wind=-0.4)
for index, flight in enumerate(((0, -1, 0), (0.5, 0, 1), (0.5, 1, 0), (0.5, 0, -1))):
    POSES[f"fly_{index}"] = Pose(flight=flight, wind=flight[1])

# A low sweep seen from the front, an overhead swing from behind. In profile
# the first hand cuts down through the guard and the second fires straight.
_LOW = (
    Pose(turn=(-5, -24, 4), look=(-5, -3, 0), width=3.6, stride=-2.7,
         right=((-7, 1, 15), (-9.5, -1, 17.9)), left=((5, 0, 10), (4.2, -2, 7.9))),
    Pose(turn=(11, 19, -4), look=(0, 0, -3), width=4.1, stride=-2.7, drop=1.3, wind=2.1,
         right=((-5.8, -4, 8.1), (-6, -6.6, 4.7)), left=((6.4, 2, 12), (7.5, -1, 11.6)),
         arc=((-11, -2, 17), (-12, -7, 5), (-6, -7.5, 3))),
    Pose(turn=(12, 39, 3), look=(-2, 7, 0), width=4.4, stride=-2, drop=1.8, wind=1,
         right=((-2, -5.6, 8), (2, -6.5, 5.1)), left=((5, 3, 10), (5, 0, 8.7)),
         arc=((-9, -5, 7), (-4, -8, -1), (4, -8, 4.6))),
    Pose(turn=(6, 47, 3), look=(-4, 8, 2), width=4.4, stride=-2, drop=1.1,
         right=((-1.4, -5, 9.6), (3.4, -5.8, 10.4)), left=((4.8, 2, 10), (5, 0, 8.7)),
         arc=((3, -7, 4), (5, -6, 5), (6.3, -6, 7))),
)
_HIGH = (
    replace(_LOW[0], right=((-7, 0, 14.5), (-10, 0, 16)), left=((5.7, -1, 11), (5, -3, 13))),
    Pose(turn=(-5, -18, 3), look=(-3, -7, 1), width=3.6, stride=-2.7, wind=2,
         right=((-7, 1, 17), (-8, 0, 22.4)), left=((4.5, -1, 11), (4, -3, 8)),
         arc=((-12, 1, 15), (-12, 2, 21), (-8.5, 1, 24.7))),
    Pose(turn=(4, 17, -4), look=(-2, 7, 0), width=3.6, stride=-2.7, wind=1,
         right=((-6, -2, 17), (-6, -6, 21)), left=((5.4, 1, 11), (5.1, -2, 8)),
         arc=((-10, 0, 21), (-9, -3, 27), (-5, -7, 22.8))),
    Pose(turn=(7, 34, 3), look=(-2, 7, 0), width=3.7, stride=-2.7, wind=-0.4,
         right=((-4, -5, 14), (-2.5, -8, 16)), left=((4.4, 1, 11), (4, -2, 9)),
         arc=((-6, -5, 23), (-4, -8, 21), (-2.7, -9, 19))),
)
_CROSS = (
    Pose(turn=(2, -28, 1), width=3, stride=-2.3, right=((-6, 1, 10.7), (-5, -2, 9.3)),
         left=((4, -4, 10), (2.9, -6.5, 11.2))),
    Pose(turn=(6, 36, 0), look=(-4, 6, 0), width=2.6, stride=-2.3, wind=1.8,
         right=((-4, -6, 13.1), (-2.8, -11.2, 13.9)), left=((4, 2, 10.6), (3.2, -2, 10.2)),
         arc=((-4, 3, 14.1), (-5, -6, 14.7), (-3.5, -11.2, 14.8))),
    Pose(turn=(11, 27, -2), look=(-3, 6, 1), drop=1.1, width=3.2, stride=-2.3,
         right=((-4, -5.7, 10.3), (-2.9, -8, 8.4)), left=((4, 2, 10.4), (3.1, -1, 10)),
         arc=((-3.5, -9, 14.7), (-3, -14, 11), (-2.9, -9, 7.3))),
    Pose(turn=(6, 8, -1), width=3.5, stride=-2.3, right=((-4.9, -2.8, 10), (-4, -4.5, 7.7)),
         left=((4.6, 1, 10.2), (3.7, -2, 9.2)), arc=((-3, -10, 7.8), (-3, -8, 5), (-4.5, -5, 6))),
)
_JAB = (
    replace(_CROSS[0], right=((-6.6, 1, 13.6), (-7.2, 2, 16.7))),
    replace(_CROSS[1], right=((-4, -6, 12.2), (-2.8, -11.5, 12.2)),
            arc=((-6, 2, 13.6), (-6, -6, 13.9), (-4, -12.4, 13.1))),
    replace(_CROSS[2], turn=(1, 44, -3), drop=0, right=((-4, -6, 12.7), (-2.4, -11.7, 12.3)),
            arc=((-5.4, -2, 14.1), (-4.2, -16.5, 14.4), (-3.3, -12.8, 12.1))),
    replace(_CROSS[3], right=((-4.6, -3, 11), (-4, -6.4, 12.6)),
            arc=((-4, -10.6, 14), (-4, -13.1, 14.6), (-4, -14.7, 12.5))),
)


def _strike(stem, poses, mirror=False):
    for i, pose in enumerate(poses):
        POSES[f"{stem}_{i}"] = replace(pose, mirror=mirror)


_strike("punch_r", _LOW)
_strike("punch_l", _LOW, True)
_strike("overhead_r", _HIGH)
_strike("overhead_l", _HIGH, True)
_strike("cross", _CROSS)
_strike("jab", _JAB, True)


# The raised knee stays on her right in the front drawing. Profile shows the
# straight extension and the bent-knee return. Change the foot, not the bob.
_KICK = Pose(turn=(-7, -19, -8), look=(-3, -4, -3), width=1.8, shift=1.2, stride=0,
             right=((-4, -2, 11), (-4, -4, 9.8)), left=((5.8, 0, 15.3), (6.4, -2, 17.2)),
             kick=((-2.5, -3.9, 9.8), (-2.5, -4.6, 5.8), (0, -1.2, -2.3)))
_strike("kick", (
    _KICK,
    replace(_KICK, turn=(6, 12, 2), shift=1.5, drop=1.1, wind=1.8,
            kick=((-3.2, -4, 5.3), (-5.2, -6.5, 2.8), (-1, -1.8, -1)),
            arc=((-8, -5, 11), (-11, -7, 4), (-6, -8, 1.7))),
    replace(_KICK, turn=(8, 25, 4), drop=1.1, wind=1.2,
            kick=((-1, -4, 5), (1.6, -7, 2.6), (1.3, -1.8, -1.4)),
            arc=((-8, -6, 4), (-4, -9, -0.6), (4, -9, 1.3))),
    replace(_KICK, turn=(3, 22, 3), drop=0.4, kick=((0, -4, 7.8), (0.5, -5, 4.8), (0, -1.2, -2)),
            arc=((3, -8, 1.6), (5, -7, 2), (6, -7, 3.4))),
))
_strike("high_kick", (
    _KICK,
    replace(_KICK, turn=(-16, 21, -7), look=(-6, -3, 0), wind=1.8,
            kick=((-2.6, -5.5, 10.8), (-2.6, -10.5, 14), (0, -2.25, 0.9)),
            arc=((-2.8, -8, 7), (-2.7, -15.7, 9), (-2.5, -13.8, 15))),
    replace(_KICK, turn=(-13, 30, -4), look=(-6, -3, 0), wind=1,
            kick=((-2.4, -5.5, 11.3), (-2.4, -10.8, 14.1), (0, -2.3, 0.8)),
            arc=((-2.5, -12.5, 10), (-2.6, -16.5, 12.5), (-2.3, -14.7, 15.4))),
    replace(_KICK, turn=(-3, 18, -4), look=(-4, 2, -4), kick=((-1, -4.5, 9), (-1.2, -5, 5.4), (0, -1, -2))),
))
_strike("roundhouse", (
    replace(_KICK, turn=(0, 14, -4), kick=((-3.9, -1.6, 8), (-5.9, 0, 5), (-1.6, 0.3, -1.7))),
    replace(_KICK, turn=(-11, 40, -7), wind=2, shift=2, look=(-6, 5, 0),
            kick=((-4.4, -2.6, 11), (-8.1, -3.1, 15.6), (-1.6, 0, 2.45)),
            arc=((-8, -2.6, 8), (-12, -3.5, 16), (-8.5, -4.5, 20.5))),
    replace(_KICK, turn=(-12, 59, -6), wind=1, shift=2, look=(-6, 11, 0),
            kick=((-2.5, -4.1, 12.6), (-4, -6.5, 17.1), (-0.8, -1.5, 1.8)),
            arc=((-9.4, -4, 17), (-8, -6, 23), (-3.4, -7.5, 20.5))),
    replace(_KICK, turn=(-4, 36, -4), kick=((-1.4, -4.6, 8), (-2.4, -6.8, 5), (0, -0.5, -2.1))),
))


def _cycle(stem):
    return tuple(f"{stem}_{i}" for i in range(4))


ANIMATIONS = {
    3: _cycle("stagger"),
    4: ("alert_0", "startled_0", "startled_1", "alert_3"),
}
DIRECTIONS = {
    2: (_cycle("hurt"), ("idle_0", "hurt_1", "hurt_2", "hurt_3"), _cycle("hurt"), _cycle("hurt")),
    5: (("ki_blast_0", "ki_blast_1", "ki_blast_2"), ("ki_blast_0", "ki_blast_2", "ki_blast_1"),
        ("ki_blast_0", "ki_blast_1", "ki_blast_2"), ("ki_blast_0", "ki_blast_1", "ki_blast_2")),
    6: (_cycle("punch_r"), _cycle("overhead_r"), _cycle("cross"), _cycle("cross")),
    7: (_cycle("punch_l"), _cycle("overhead_l"), _cycle("jab"), _cycle("jab")),
    8: (_cycle("kick"), _cycle("roundhouse"), _cycle("high_kick"), _cycle("high_kick")),
}


def _rig(pose):
    # Mirror targets before fitting the costume to preserve the side part.
    sign = -1 if pose.mirror else 1

    def turn(rotation):
        return rotation[0], sign * rotation[1], sign * rotation[2]

    data = _default_pose(torso_offset=(sign * pose.shift, 0, 1.35 - pose.drop),
                         torso_rot=turn(pose.turn), head_rot=turn(pose.look),
                         grid_pad=(64, 64, 70), expr=pose.expr)
    if pose.flight:
        bob, wave, beat = pose.flight
        data.update(fly_mode=True, torso_offset=(0, 0, -2 + bob), torso_rot=(83 + 4 * wave, 0, 0),
                    head_offset=(0, -2.2, -2), head_rot=(5 + 3 * wave, 0, 0))
    rig = Rig(data, head_k=1.14)
    for i, side in enumerate((-1, 1)):
        direction = sign * side
        shoulder = rig.world_of_torso((side * 3.94, 0, 12.35))
        hip = rig.world_of_torso((side * 1.68, 0, 7.3))
        if pose.flight:
            elbow = (side * 5.8, -5.5, 8 + bob)
            hand = (side * (6 + 0.3 * beat), -12.3, 7.65 + bob + 0.5 * wave)
            knee = (side * 1.95, 6.7, 9.5 + bob - 1.1 * side)
            ankle = (side * 2.45, 10.1 + 0.65 * side, 10.5 + bob + 1.3 * beat - 1.6 * side)
            toe = (0, 2.3, 0.7 + 0.5 * wave)
        else:
            arm = pose.right if direction < 0 else pose.left
            elbow, hand = [(sign * x, y, z) for x, y, z in arm]
            if pose.kick and direction < 0:
                knee, ankle, toe = [(sign * x, y, z) for x, y, z in pose.kick]
            else:
                lift = pose.step if direction > 0 else 0
                y = direction * pose.stride + lift
                knee = (side * (pose.width + 0.35) + 0.4 * sign * pose.shift,
                        y * 0.55 - 0.7 - 0.4 * pose.drop - 1.75 * lift, 5.4 - 0.6 * pose.drop + lift)
                ankle = (side * pose.width, y, 2.35 + lift)
                toe = (side * 0.35, -1.65, -1 + 0.5 * lift)
        rig.arms[i] = shoulder, elbow, hand
        rig.legs[i] = hip, knee, ankle, toe, ankle[2] == 2.35
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for (hip, knee, ankle, toe, planted), (boot, _, _) in zip(
            rig.legs, rig.boot_sdfs(r=(1.34, 1.43), cuff=(1.45, 1.52, 1.3)), strict=True):
        thigh = sd_capsule(*xyz, *hip, *knee, 1.55, 1.25)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.26, 1.04)
        leggings = smin(thigh, shin, 0.38)
        col = put(col, leggings <= 0, shade(leggings, RAMPS["black"]))
        # The dark edging wraps the top of the boot even when the leg is horizontal.
        t = Rig.along(*xyz, knee, ankle)
        shaft = sd_capsule(*xyz, *knee, *ankle, 1.6, 1.42)
        boot = smin(boot, np.maximum(shaft, 0.36 - t), 0.24)
        color = shade(boot, ramp("AMBER_SH", "BROWN_HI", "BROWN_MID", "BROWN_SH"))
        color = put(color, (t < 0.52) & (shaft < 0.25), P["BROWN_DEEP"])
        if planted:
            color = put(color, rig.Z < 0.6, P["BROWN_DEEP"])
        else:
            color = put(color, Rig.along(*xyz, ankle, np.add(ankle, toe)) > 1.35, P["BROWN_SH"])
        col = put(col, boot <= 0, color)
    rig.col = col


def _outfit(rig, pose):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    body = sd_round_box(x, y, z, 0, 0, 10.45, 3.38, 2.5, 3.75, 1.15)
    col = put(rig.col, body <= 0, shade(body, RAMPS["black"]))
    # The cropped vest's lapels form a V around the black shirt. The offset
    # edge of the opening continues into the skirt fly on her left.
    vest = sd_round_box(x, y, z, 0, 0, 11.6, 3.92, 2.95, 2.8, 0.85)
    gap = (y < -1.6) & (ax < 0.7 + 0.33 * (z - 9))
    color = shade(vest, RAMPS["jeans"])
    color = put(color, (y < -2.1) & (ax < 1.6 + 0.33 * (z - 9)), P["JEAN_HI"])
    color = put(color, (y < -2) & (z < 9.4), P["MF_NAVY"])
    # Two red wings and a dark centre bar on the back of the jacket.
    wing = (y > 2.2) & (ax < 2.4) & (np.abs(z - 11.8) < 0.68 + 0.28 * ax)
    color = put(color, wing, P["RED_HI"])
    color = put(color, wing & (ax < 0.44), P["DARK_DEEP"])
    col = put(col, (vest <= 0) & ~gap, color)
    hem = 5.1 + 0.2 * x * pose.wind + (0.6 * y if pose.flight else 0)
    skirt = sd_round_box(x, y, z, 0, 0, 6.9, 3.95 + 0.28 * (7.5 - z),
                         3.06 + 0.2 * (7.5 - z), 2.25, 0.65)
    color = shade(skirt, RAMPS["jeans"])
    color = put(color, (np.abs(x - 0.6) < 0.25) & (y < -2.4), P["JEAN_DEEP"])
    color = put(color, z < hem + 0.55, P["MF_NAVY"])
    col = put(col, (skirt <= 0) & (z >= hem), color)
    belt = sd_round_box(x, y, z, 0, 0, 8.55, 3.75, 3.2, 0.54, 0.27)
    leather = put(shade(belt, RAMPS["brown"]), (y < -2.6) & (ax < 0.95), P["GOLD_HI"])
    rig.col = put(col, belt <= 0, leather)


def _arms(rig, pose):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.44, 1.38)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.36, 1.23)
        sleeve = smin(upper, fore, 0.35)
        u = Rig.along(*xyz, shoulder, elbow)
        v = Rig.along(*xyz, elbow, hand)
        stripe = np.where(upper < fore, u, v + 1)
        color = shade(sleeve, RAMPS["grey"])
        color = put(color, np.mod(stripe, 0.56) < 0.23, shade(sleeve, RAMPS["pale"]))
        color = put(color, (v > 0.71) & (fore < upper), P["NG_5"])
        col = put(col, sleeve <= 0, color)
        fist = sd_round_box(*xyz, *hand, 1.14, 1.16, 1.12, 0.62)
        thumb = sd_ellipsoid(*xyz, hand[0] - side * 0.9, hand[1] - 0.5, hand[2] + 0.35, 0.62, 0.55, 0.6)
        fist = smin(fist, thumb, 0.2)
        if side == pose.palm:
            # Open fingers along the casting direction.
            up = hand[2] > 20
            for dx in (-0.68, 0, 0.68):
                end = np.add(hand, (dx, -0.5 if up else -1.8, 1.8 if up else 0.25))
                start = np.add(hand, (dx, -0.4, 0.4))
                fist = np.minimum(fist, sd_capsule(*xyz, *start, *end, 0.38))
        col = put(col, fist <= 0, shade(fist, RAMPS["skin"]))
    rig.col = col


def _face(rig, pose):
    y, z = rig.Hy, rig.Hz
    # Her face is narrower than the common head and tapers to the chin.
    x = rig.Hx / (0.83 - 0.05 * np.clip(17.6 - z, 0, 3))
    ax = np.abs(x)
    surprise = pose.expr == "alert"
    skin = RAMPS["skin_w" if surprise else "skin"]
    mask, color, _ = chibi_head(x, y, z, skin, ears=False)
    front = (y < -3.1) & (ax < 4.1) & (ax > 0.8)
    brow = 19.6 + (0.55 if surprise else 0.18 * (ax - 2))
    color = put(color, front & (np.abs(z - brow) < 0.27), P["BROWN_SH"])
    if pose.expr in ("blink", "wince"):
        lid = 17.5 + (0.28 * (ax - 2) if pose.expr == "wince" else 0.11 * (ax - 2.3)**2)
        color = put(color, front & (np.abs(z - lid) < 0.36), P["EYE_PUPIL"])
    else:
        lash = 18.7 + (0.34 if surprise else 0.2 * (ax - 2))
        eye = front & (z > 16.7 + 0.15 * (ax - 2.3)**2) & (z < lash)
        color = put(color, eye, P["EYE_WHITE"])
        iris = eye & (ax > 1.2) & (ax < 2.75) & (z > 16.95)
        color = put(color, iris, P["EYE_PUPIL"] if surprise else P["GEM_BLUE"])
        color = put(color, iris & (z > 17.9), P["CYAN_HAIR_DEEP"])
        color = put(color, iris & (ax > 2.25) & (z > 17.5), P["EYE_SPARK"])
        color = put(color, front & (np.abs(z - lash) < 0.32), P["EYE_PUPIL"])
    mouth = (y < -4.7) & (ax < 0.9) & (np.abs(z - 15.6) < 0.31)
    color = put(color, mouth, P["MOUTH"])
    if surprise or pose.expr == "wince":
        color = put(color, (y < -4.5) & (ax < 1.25) & (np.abs(z - 15.9) < 0.74), P["SHOUT_IN"])
    rig.col = put(rig.col, mask, color)


def _bob(rig, pose):
    # The drawing parts the hair high on her left, tucks it behind that ear and
    # lets it fall in front of the other one. The back is one smooth curtain.
    y, z = rig.Hy, rig.Hz
    fall = np.clip((21 - z) / 7, 0, 1.3)
    x = rig.Hx - pose.wind * 0.9 * fall**1.5
    if pose.flight:
        y = y - 4.4 * fall**1.4
    crown = sd_ellipsoid(x, y, z, 0, 0.5, 22, 5.15, 5.05, 5.1)
    for side, height in ((-1.9, 25.1), (3, 24.4)):
        crown = smin(crown, sd_ellipsoid(x, y, z, side, 0, height, 2.5, 3.9, 2.35), 0.7)
    curtain = sd_round_box(x, y, z, 0, 2.95, 18.4, 5.05 - 0.07 * np.clip(20 - z, 0, 7), 2.45, 4.9, 1.5)
    d = smin(crown, curtain, 0.9)
    bangs = (
        # From the parting over the forehead to her right, down beside the cheek:
        # far enough back that the profile keeps her eye.
        ((1.7, -2.2, 25.6), (-2.2, -6.3, 24.9), (-4.6, -3, 22), 2, 1.75, 1),
        ((-3.4, -1.4, 23.2), (-5.7, -1.3, 19.4), (-5, -1.1, 14.4), 1.75, 1.3, 0.9),
        ((-3.9, -0.4, 22.4), (-5.5, -0.8, 18.6), (-4.9, -0.2, 14.1), 1.75, 1.6, 1.25),
        # The short side sweeps back over the tucked ear.
        ((2, -2.4, 25.2), (4.4, -5.4, 24.2), (4.9, -2.3, 20.4), 1.7, 1.5, 0.95),
        ((3.9, -0.6, 22.8), (5.3, 0.4, 20.6), (4.7, 2.4, 17.6), 1.6, 1.5, 1.2),
    )
    for lock in bangs:
        d = smin(d, sd_bezier_spike(x, y, z, *lock, steps=8), 0.3)
    part = sd_capsule(x, y, z, 1.5, -5.6, 24.4, 1.1, 3.6, 27.4, 0.5, 0.42)
    # Fine grooves between the strands of the straight fall.
    strand = np.where(np.abs(x) / 5 > np.abs(y - 0.5) / 4.9, y, x)
    groove = 0.16 * np.cos(strand * np.pi / 0.95) * np.clip((23.5 - z) / 3, 0, 1)
    d = np.maximum(d + groove, -part)
    # The profile-only reaction (animation 4) switches to a yellow-green
    # palette with olive shadows and a muted brown outline.
    hair = (ramp("ARC_GOLD", "HAT_MID", "A16_MID", "BOAR_DUN") if pose.expr == "alert"
            else ramp("BLONDE_HI", "BLONDE_MID", "BLONDE_SH", "BLONDE_DEEP"))
    color = shade(d, hair, t=(0.78, -0.72, -1.2))
    # Long light and dark strands, uneven in length, as the sprite draws them.
    index = np.floor(strand / 0.95 + 0.5).astype(int)
    light = np.isin(index, (-4, -2, 1, 3))
    dark = np.isin(index, (-3, 0, 4))
    low = 15.2 + 0.9 * np.mod(index * 2, 3)
    color = put(color, light & (z > low) & (z < low + 6.6), hair[0])
    color = put(color, dark & (z < low + 2.6), hair[2])
    # A light band across the crown, broken by the zigzag of the parting.
    sweep = z + 0.45 * np.abs(x - 1.2)
    color = put(color, (sweep > 25.2) & (sweep < 26.5) & (np.mod(index, 3) != 1), hair[0])
    zigzag = np.abs(x - 1.2 - 0.55 * np.sign(np.sin(z * 2.1))) < 0.42
    color = put(color, zigzag & (y > 1) & (z > 21.3), hair[2])
    color = put(color, part < 0.24, hair[2])
    color = put(color, (z < 14.1) & (y > 0), hair[2])
    rig.col = put(rig.col, d <= 0, color)
    x, y = rig.Hx, rig.Hy
    ear = sd_ellipsoid(x, y, z, 4.7, -0.7, 17.6, 0.75, 0.9, 1.25)
    rig.col = put(rig.col, ear <= 0, shade(ear, RAMPS["skin"]))
    hoop = np.hypot(np.hypot(y + 0.8, z - 15.5) - 0.6, x - 4.95)
    rig.col = put(rig.col, hoop < 0.37, P["GOLD_HI"])


def build(char_name, pose_name):
    assert char_name == "android_18"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _outfit(rig, pose)
    _arms(rig, pose)
    _face(rig, pose)
    _bob(rig, pose)
    if pose.arc:
        points = [(-x if pose.mirror else x, y, z) for x, y, z in pose.arc]
        arc = sd_bezier_spike(rig.X, rig.Y, rig.Z, *points, 0.26, 0.83, 0.32)
        rig.col = put(rig.col, (arc <= 0) & (rig.col == 0), P["EYE_WHITE"])
    if pose.marks:
        for i in range(pose.marks):
            start = (-7.7 + 1.9 * i, -3.2, 24.2 + i * 1.2)
            end = (start[0] - 1.5 + 0.7 * i, -3.2, start[2] + 1.1 + 0.5 * i)
            tick = sd_capsule(rig.Hx, rig.Hy, rig.Hz, *start, *end, 0.42)
            rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])
    return rig.finish()
