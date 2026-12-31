"""Hercule (CharacterDef 72). Joint targets are in field pixels, facing -Y."""
import math
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

SKIN = ramp("SKIN_W_HI", "TAN_HI", "TAN_MID", "TAN_SH")
GI = ramp("CHESTNUT_MID", "BROWN_MID", "CHESTNUT_SH", "BROWN_SH")
GI_LIGHT = (0.66, 0.12, -0.4)
CLOTH = ramp("WHITE_HI", "NG_2", "NG_3", "NG_5")
CLOTH_LIGHT = (0.74, 0.26, -0.24)
AFRO = ramp("HAIR_MID", "HAIR_BASE", "HAIR_DEEP", "HAIR_DEEP")
STEEL = ramp("WHITE_HI", "NG_1", "BOAR_GREY", "NG_4")


@dataclass(frozen=True)
class Pose:
    turn: tuple = (-3, 0, 0)
    look: tuple = (-2, 0, 0)
    at: tuple = (0, 0, 0)
    neck: tuple = (0, 0, 0)
    right: tuple = ((-7.3, 1.4, 11.7), (-5.3, -1.5, 9.5))
    left: tuple = ((7.3, 1.4, 11.7), (5.3, -1.5, 9.5))
    # Each leg is (knee, ankle, toe); an empty tuple plants it under the hip.
    r_leg: tuple = ()
    l_leg: tuple = ()
    expr: str = "open"
    wind: tuple = (0, 0)
    arc: tuple = ()
    arc_r: tuple = (0.35, 0.95, 0.35)
    ticks: tuple = ()
    palm: int = 0
    heading: float = 0
    jet: int = -1
    dust: int = -1
    mirror: bool = False


def _foot(x, y, z=2.3, splay=0.8, bend=-1.2):
    """A leg planted at (x, y): the knee bends forward of the hip-ankle line."""
    return (x * 0.92, y * 0.5 + bend, 5.1 + (z - 2.3) * 0.6), (x, y, z), (math.copysign(splay, x), -2, -0.9)


_HIPS = Pose()
_LOW_ARMS = dict(right=((-6.5, 0.5, 11), (-6.6, -0.7, 7.1)), left=((6.5, 0.5, 11), (6.6, -0.7, 7.1)))
_BOAST = Pose(turn=(-6, 0, 0), look=(-9, 0, 0), at=(0, 0, 0.3), expr="shout", **_LOW_ARMS)

POSES = {
    # He puffs his chest and lifts his chin with his eyes shut, fists on the belt.
    "idle_0": _HIPS,
    "idle_1": replace(_HIPS, turn=(-7, 0, 0), look=(-6, 0, 0), at=(0, -0.6, 0), expr="blink", wind=(0, 0.1),
                      right=((-7.4, 1, 12.1), (-5.3, -1.6, 9.7)), left=((7.4, 1, 12.1), (5.3, -1.6, 9.7))),
    "wave_0": replace(_HIPS, turn=(-5, 0, -2), look=(-4, 0, 2), expr="grin", palm=1,
                      left=((8.3, -0.3, 15.3), (11.4, -1.2, 20))),
    "cheer_0": _BOAST,
    "cheer_1": replace(_BOAST, turn=(5, 0, 0), look=(-7, 0, 0), at=(0, 0, -0.9), expr="roar", wind=(0, 0.7),
                       right=((-7, 0.2, 10.8), (-6.9, -1.4, 7)), left=((7, 0.2, 10.8), (6.9, -1.4, 7))),
    "victory_0": Pose(turn=(10, 0, 0), look=(6, 0, 0), at=(0, 0, -1.4), expr="stare", wind=(0, -0.4),
                      right=((-6.7, -1.2, 10.1), (-2, -4.9, 8.2)), left=((6.7, -1.2, 10.1), (2, -4.9, 8.2))),
    "victory_1": Pose(turn=(-6, 0, 0), look=(-6, 0, 0), at=(0, 0, 0.4), expr="grin", wind=(0, 0.5),
                      right=((-7.8, 0, 20.5), (-7.4, -0.6, 28.8)), left=((7.8, 0, 20.5), (7.4, -0.6, 28.8))),
}

# Animation 1: a barrel-chested swagger. The leading fist crosses the belt.
_STRIDE = Pose(turn=(3, 15, 3), look=(-2, 2, -1), at=(0, -0.4, -0.5), wind=(0, 0.6),
               right=((-6.6, -2.2, 11.4), (-3.6, -6.8, 12.2)), left=((6.7, 2, 11.2), (6.3, 3.8, 8)),
               r_leg=((-2.1, 1.4, 5.3), (-2.3, 4.6, 3.6), (-0.3, -1.4, -1.7)),
               l_leg=((2.2, -3.2, 5.8), (2.4, -4.9, 1.75), (0.5, -2.1, -0.3)))
_PASS = Pose(turn=(-2, 3, -2), look=(-3, 0, 1), at=(0.4, 0, 0.5), wind=(0, -0.4),
             right=((-7, 0.7, 11.4), (-6.7, -0.9, 7.8)), left=((7, 0.7, 11.4), (6.7, 0.3, 7.8)),
             r_leg=((-2, -2.6, 6.4), (-2.1, 0.6, 4.4), (-0.4, -1.6, -1.4)), l_leg=_foot(2.2, 0.2))

# Animation 2: from the front he hugs his ribs; in profile he shields his face.
_HURT = Pose(turn=(6, -5, 3), look=(3, -4, 4), at=(0, 0, -0.7), expr="wince", wind=(-0.6, 0.5),
             right=((-7.4, -1.7, 13.2), (-2.4, -5.6, 10.6)), left=((7.4, -1.7, 13.6), (2, -5.8, 13.2)),
             r_leg=_foot(-2.9, 1), l_leg=_foot(3, -1),
             ticks=((3.5, -2, 31.5), (5.4, -2, 30.6), (6.9, -2, 28.8)))
_FLINCH = Pose(turn=(4, -28, 0), look=(-4, -5, 0), at=(0, 0.6, -0.8),
               right=((-6.2, -3.6, 12.6), (-3.2, -7.7, 13.6)), left=((6.4, -3.2, 13), (3.2, -7.9, 13.7)),
               l_leg=((2.4, -4.2, 5.7), (2.4, -3.6, 2.3), (0.4, -2, -0.9)), r_leg=_foot(-2.3, 3.6, bend=-1.6))
_SHIELD = replace(_FLINCH, turn=(-9, -42, 0), look=(-13, -6, 0), at=(0, 1.8, -1.2), expr="wince", wind=(0, 1.8),
                  left=((5.6, -5.4, 16.4), (3.4, -7.6, 11.2)), right=((-5.8, -3.8, 11.6), (-2.6, -7.4, 10.2)),
                  ticks=((1, -7, 29.5), (0, -9, 27.6), (0.5, -9.7, 24.2)))

# Animation 3: slack-jawed, he topples onto his face with his hair flung back.
_FAINT = Pose(turn=(-5, -4, 0), look=(-8, 0, 0), expr="faint", wind=(0, 0.3),
              right=((-6.3, 1.7, 10.6), (-5.8, 1.6, 6.8)), left=((6.3, 2.2, 10.6), (5.9, 3.2, 6.9)))
_TOPPLE = Pose(turn=(58, 0, 0), look=(2, 6, 0), at=(0, 2.3, -2.6), expr="faint", wind=(0, 4.2),
               right=((-6, -5.4, 9.6), (-4.4, -9.8, 9.8)), left=((6, -4, 7.2), (4.6, -7.4, 4.3)),
               r_leg=((-2.5, 7.4, 2), (-2.5, 11.7, 2), (0, 1.3, -0.9)),
               l_leg=((2.5, 8.6, 2), (2.5, 13, 2), (0, 1.3, -0.9)))
_PRONE = Pose(turn=(84, 0, 0), look=(8, 24, -4), at=(0, 2.4, -7.3), neck=(0, 0.4, 0.1), expr="blink", wind=(0, 1.2),
              right=((-6.3, -4.6, 2), (-4.6, -9.6, 1.8)), left=((6.5, -4.4, 2.2), (3.8, -9.5, 1.8)),
              r_leg=((-2.6, 9.7, 2.2), (-2.6, 11.9, 6.2), (0, 1.8, 1)),
              l_leg=((2.8, 9.9, 2.2), (2.8, 12.6, 6.8), (0, 1.8, 1)))

POSES.update({
    "walk_0": _STRIDE, "walk_1": _PASS, "walk_2": replace(_STRIDE, mirror=True), "walk_3": replace(_PASS, mirror=True),
    "hurt_0": _HURT,
    "hurt_1": replace(_HURT, turn=(13, 4, -2), look=(12, 5, -3), at=(0, 0, -1.9), wind=(0.6, -0.5),
                      right=((-7.2, -2.6, 11.6), (-1, -6, 13)), left=((7.2, -2.6, 11), (2.6, -5.8, 10)),
                      ticks=((3.6, -2, 31), (7.4, -2, 29.4), (8.6, -2, 27))),
    "hurt_2": replace(_HURT, turn=(20, -2, 0), look=(17, 0, 2), at=(0, 0, -3), wind=(0, -0.9), ticks=(),
                      right=((-7, -3.4, 10), (-0.9, -7, 11.5)), left=((7, -3.4, 9.6), (2.4, -6.7, 8.8))),
    "hurt_3": replace(_HURT, turn=(4, 3, 0), look=(0, 0, 0), at=(0, 0, -1), expr="open", wind=(0, 0.2), ticks=(),
                      right=((-7.1, -1, 11.7), (-1.7, -5.1, 9.1)), left=((7.1, -1.4, 12.2), (1.7, -5.4, 11.4))),
    "ko_0": _PRONE,
    "ko_1": replace(_PRONE, turn=(88, 0, 0), look=(13, 24, -6), at=(0, 2.4, -7.8), wind=(0, 0.3),
                    r_leg=((-2.8, 9.4, 2), (-3.3, 13.4, 1.9), (-0.5, 1.7, -0.7)),
                    l_leg=((2.9, 9.4, 2), (3.4, 13.8, 1.9), (0.5, 1.7, -0.7))),
})


def _strike(stem, poses, mirror=False):
    for i, pose in enumerate(poses):
        POSES[f"{stem}_{i}"] = replace(pose, mirror=mirror)


def _both(right, left, poses):
    """Authored poses as `right`, limbs and arcs swapped to the other side as `left`."""
    _strike(right, poses)
    _strike(left, poses, True)


_both("flinch_l", "flinch_r", (
    _FLINCH, _SHIELD,
    replace(_SHIELD, turn=(3, -40, 0), look=(-2, -6, 0), at=(0, 0.4, -2), wind=(0, 0.6),
            left=((5.8, -5.5, 14.8), (3.6, -8, 10.4)), ticks=((1, -8, 28), (0, -10, 25.2))),
    replace(_FLINCH, at=(0, 0.3, -0.4), left=((6.4, -2.4, 12.4), (3.6, -7, 12.2)))))
_both("faint_l", "faint_r", (_FAINT, _TOPPLE))
_both("ko_l", "ko_r", (POSES.pop("ko_0"), POSES.pop("ko_1")))

# Animations 6 and 7. The front view hammers the ground with the other arm than
# the rear and side views do. Authored striking arm: front left, rear right.
_WIDE = dict(l_leg=_foot(8.2, -0.8, splay=1.4), r_leg=_foot(-3, 0.4, splay=1))
_both("punch_l", "punch_r", (
    Pose(turn=(-4, 18, 5), look=(-3, 14, 3), at=(-0.6, 0, 0.2), wind=(0.9, 0),
         left=((8, 0.8, 17), (8.8, 0, 22.8)), right=((-6.8, -1.5, 11.6), (-0.8, -5.1, 11)),
         r_leg=_foot(-2.4, 0), l_leg=((4.6, -3.6, 8.3), (5.6, -1.2, 5), (0.9, -1.7, -1))),
    Pose(turn=(9, -14, -4), look=(1, -3, 0), at=(0.8, 0, -2.2), wind=(-1, 0.6), **_WIDE,
         left=((8, -2.8, 9.3), (6.8, -5.3, 4.4)), right=((-7.4, 0.2, 12.2), (-7.4, -2.2, 15.8)),
         arc=((10.7, -1, 24), (15, -4, 11), (8.6, -7.5, 2.4))),
    Pose(turn=(19, -36, -3), look=(9, -8, 0), at=(0.2, -0.5, -3.9), expr="blink", wind=(1, 0.8), **_WIDE,
         left=((2.6, -6.6, 8.5), (-3.6, -8.4, 4.6)), right=((-6.6, 1.4, 10), (-7.6, -0.8, 7.2)),
         arc=((12, -3, 13), (8, -13, -4.5), (-6.8, -9.4, 3)), arc_r=(0.5, 1.5, 0.35)),
    Pose(turn=(8, -8, 0), look=(1, -2, 0), at=(0, 0, -2.8), wind=(-0.6, 0),
         l_leg=_foot(7.6, -0.6, splay=1.4), r_leg=_foot(-6.4, 0.4, splay=1.4),
         left=((6.4, -3.7, 9.6), (0.9, -6.3, 9.6)), right=((-7, -1.7, 10.4), (-4.7, -5.4, 11.8)),
         arc=((-9.8, -5, 6.8), (-9.4, -6, 4.8), (-7.6, -7, 3)), arc_r=(0.3, 0.55, 0.4))))
_STEP = dict(l_leg=_foot(3.1, 3.4), r_leg=((-4, -4.4, 6), (-4.4, -4.4, 2.6), (-0.7, -2, -0.9)))
_both("over_r", "over_l", (
    Pose(turn=(7, -20, -4), look=(2, -4, -3), at=(0.8, 0, -0.6), wind=(-0.6, 0),
         right=((-7.4, 1.4, 11.6), (-8, -1.2, 11.8)), left=((6.3, -3.4, 12), (3, -6.4, 13.4)),
         l_leg=_foot(1.7, 1), r_leg=((-2.5, -4.6, 7.4), (-2.4, -3, 4.2), (-0.3, -1.8, -1.1))),
    Pose(turn=(-3, 8, 4), look=(-5, 0, 2), at=(0.4, 0, 0), wind=(0.9, 0), **_STEP,
         right=((-8.3, -1.4, 20.4), (-6, -3.2, 27.6)), left=((7.3, 0.6, 11.4), (7.4, -1.3, 9.4)),
         arc=((-9, -2, 28.5), (-13.6, 0, 22), (-10.4, 1, 12.5))),
    Pose(turn=(4, 26, -2), look=(-2, 5, 0), at=(0, 0, -0.2), wind=(-1.2, 0), **_STEP,
         right=((1.6, -9, 20), (9.2, -5, 25)), left=((7.4, 1.6, 11.8), (7.4, -0.4, 9.4)),
         arc=((-11, -1, 20), (-7, -1, 41.5), (8.6, -3.5, 28)), arc_r=(0.35, 0.7, 0.6)),
    Pose(turn=(9, 32, -4), look=(0, 5, -2), at=(0.3, 0, -0.5), wind=(-0.5, 0), **_STEP,
         right=((0.6, -7.4, 14), (9.8, -4.8, 15.4)), left=((7, 1, 11.2), (6, -1.8, 9.4)),
         arc=((8.6, -2, 29), (12, -3, 26.4), (11.6, -4, 21.8)), arc_r=(0.3, 0.6, 0.35))))
# In profile the first fist drives through and hooks down, the second swats flat.
_BACK_L = dict(r_leg=((-2.7, -5.2, 5.4), (-2.8, -6.3, 2.3), (-0.3, -2.1, -0.9)),
               l_leg=((3, 4.2, 4.9), (3.2, 7.4, 2.3), (1.6, -1.4, -0.9)))
_BACK_R = dict(l_leg=((2.7, -5.2, 5.4), (2.8, -6.3, 2.3), (0.3, -2.1, -0.9)),
               r_leg=((-3, 4.2, 4.9), (-3.2, 7.4, 2.3), (-1.6, -1.4, -0.9)))
_both("chop_r", "chop_l", (
    Pose(turn=(-3, -38, 0), look=(-3, -5, 0), at=(0, 1.8, -0.9), wind=(0, -0.6), **_BACK_R,
         right=((-5.2, 7.8, 15.6), (-3.6, 11.6, 20.4)), left=((6, -3, 11.4), (3.6, -6.8, 12.6))),
    Pose(turn=(8, 40, 0), look=(-1, 5, 0), at=(0, -0.4, 0.4), wind=(0, 1.8),
         right=((-3.8, -6.6, 15.4), (-2.2, -12.4, 16.2)), left=((6.8, 4.6, 13.8), (5.8, -0.4, 13)),
         r_leg=((-2.2, -4.6, 8.6), (-2.2, -2, 5.6), (0, -1.9, -0.8)), l_leg=_foot(2.4, 2),
         arc=((-2, 13, 18), (-20, 1, 12.5), (-2, -12, 18.4)), arc_r=(0.3, 0.8, 0.45)),
    Pose(turn=(15, 34, 0), look=(4, 6, 0), at=(0, -2, -1.6), wind=(0, -1.2), **_BACK_L,
         right=((-3.4, -7.4, 11.3), (-2, -10.8, 7.8)), left=((6.8, 5.4, 14), (5.8, 7.4, 11.4)),
         arc=((-2.2, -9.4, 19), (-2.2, -23, 14.5), (-2, -10.8, 5)), arc_r=(0.45, 1.15, 0.35)),
    Pose(turn=(9, 22, 0), look=(0, 2, 0), at=(0, -0.6, -1.5), wind=(0, -0.4), **_BACK_L,
         right=((-5.4, -4.4, 11.4), (-1.2, -7, 9.9)), left=((7.1, 1.6, 11.4), (4.4, -3, 10.2)))))
_both("swipe_l", "swipe_r", (
    Pose(turn=(-2, 38, 0), look=(-2, 5, 0), at=(0, 1.6, -0.9), wind=(0, -0.6), **_BACK_L,
         left=((6.6, 6.2, 13.4), (5.6, 9.6, 17.6)), right=((-5.4, -4.4, 11.8), (-1.2, -6.2, 13))),
    Pose(turn=(7, -34, 0), look=(-1, -5, 0), at=(0, -0.2, 0.6), wind=(0, 1.6),
         left=((5.4, -5, 13.8), (3.6, -10.6, 14)), right=((-6.4, 3.4, 12.6), (-4.4, 0.2, 10.6)),
         l_leg=((2.4, -3.2, 8.2), (2.5, 0.4, 5.2), (0.2, -1.8, -1)), r_leg=_foot(-2.2, 1),
         arc=((6.6, 9, 15), (10.2, -1, 18.4), (5, -12.4, 14.8)), arc_r=(0.3, 0.6, 0.5)),
    Pose(turn=(8, -52, 0), look=(1, -7, 0), at=(0, -1.6, -1.2), wind=(0, -1.2), **_BACK_R,
         left=((2.6, -7.2, 13.1), (-3.6, -8.4, 12.6)), right=((-7, 4.6, 13.6), (-5, 7.8, 14.6)),
         arc=((-1.4, -9, 17.4), (1, -28, 14.4), (6.4, 3.4, 11.4)), arc_r=(0.45, 0.95, 0.4)),
    Pose(turn=(7, -24, 0), look=(0, -2, 0), at=(0, -0.4, -1.3), wind=(0, -0.3), **_BACK_R,
         left=((6.4, -4.2, 12.4), (0.8, -6.8, 11.6)), right=((-7, 1.6, 12), (-3.4, -4.2, 11.6)),
         arc=((2.4, -10, 16.8), (2.4, -11.6, 16.6), (2, -14, 15.4)), arc_r=(0.45, 0.5, 0.3))))

# Animation 8: a shin-high sweep seen from the front, a crescent over his head
# from behind, a thrust kick in profile.
_POST = _foot(-2, 0.3)
_strike("kick", (
    Pose(turn=(-3, 24, 7), look=(-2, 12, 3), at=(-1, 0, 0), wind=(0.8, 0), r_leg=_POST,
         l_leg=((4.8, -1.4, 10.6), (8.6, -1.6, 11.6), (2, -0.5, 0.1)),
         left=((8, 0, 15), (7.6, -2.8, 18.4)), right=((-6.6, -1.8, 11.4), (-1.2, -5.2, 10.6))),
    Pose(turn=(-5, -24, -4), look=(-1, -8, 0), at=(-0.2, 0, -0.4), wind=(-1.6, 0.6), r_leg=_POST,
         l_leg=((4.4, -4.6, 7.4), (6, -7.8, 4), (0.5, -2, -0.5)),
         left=((7.8, -0.8, 15), (12.4, -1.6, 15.4)), right=((-7.4, 0.4, 13), (-6.8, -2.6, 16)),
         arc=((13.4, -3, 10.4), (13.2, -9.5, 0.6), (6.6, -11.2, 2.2))),
    Pose(turn=(-7, -34, -8), look=(0, -8, -2), at=(0.9, 0.6, -0.5), wind=(-1, 0.6), r_leg=_foot(-1.2, 1.6),
         l_leg=((0, -5.4, 6.8), (-4, -9.6, 4.6), (-1.7, -1.4, 0)),
         left=((8, 0.2, 14.4), (10.6, -1.4, 17.2)), right=((-6.8, -1.4, 12.4), (-5.4, -4.6, 15)),
         arc=((13, -5, 7.8), (4, -19.5, -4), (-11, -7.5, 7)), arc_r=(0.35, 1.2, 0.35)),
    Pose(turn=(0, 10, 4), look=(-1, 2, 0), at=(-0.6, 0, -0.2), wind=(0.6, 0), r_leg=_POST,
         l_leg=((5, -3, 8.6), (7.6, 0.6, 7.2), (1, -0.6, -1.7)),
         left=((8, -0.4, 12.4), (7.2, -3.4, 15.8)), right=((-8, -0.4, 12.4), (-7.2, -3.4, 15.4)),
         arc=((-13, -3, 9.6), (-12.4, -4.6, 7), (-10, -6, 4.8)), arc_r=(0.3, 0.6, 0.35))))
_LPOST = _foot(1.8, 0.4)
_strike("crescent", (
    Pose(turn=(3, -26, -6), look=(0, -5, -3), at=(1, 0, 0), wind=(-0.7, 0), l_leg=_LPOST,
         r_leg=((-5, -1, 8.8), (-9, -0.8, 9), (-2.1, 0, 0.1)),
         right=((-7.2, 1.6, 12.4), (-7.6, 0, 13.6)), left=((6.5, -3, 12), (3, -6.2, 13.6))),
    Pose(turn=(-13, 6, -6), look=(-5, 0, -3), at=(0.8, 0.4, 0), wind=(-1.4, 0), l_leg=_LPOST,
         r_leg=((-5, -6.6, 14.6), (-6.2, -8, 21), (-0.4, 0.4, 2.2)),
         right=((-8, 1.2, 17), (-10, -0.4, 21)), left=((7.4, 0.8, 12), (8, -1.2, 12.6)),
         arc=((-8.4, -6, 28), (-15, -2, 25), (-13, 0, 17))),
    Pose(turn=(-13, 24, 5), look=(-4, 6, 2), at=(0.4, 0.6, 0), wind=(1.4, 0), l_leg=_LPOST,
         r_leg=((2.2, -9.2, 15.4), (9.2, -7.6, 22.2), (1.4, 0.2, 1.8)),
         right=((-7.4, 1.6, 12.6), (-7.6, -1.2, 13.4)), left=((7.4, 1.2, 12), (7.2, -0.6, 9.8)),
         arc=((-12.6, -2, 22), (-6, -3, 41), (9, -7, 28))),
    Pose(turn=(0, -8, -5), look=(-2, -2, -2), at=(0.8, 0, 0), wind=(0.6, 0), l_leg=_LPOST,
         r_leg=((-5, -1.6, 8.8), (-8.8, -1.2, 9.6), (-2, 0, 0.2)),
         right=((-7, 0.8, 13), (-7.8, -1.6, 16.6)), left=((7.4, 0.8, 13), (9, -1.6, 13)))))
_both("thrust_r", "thrust_l", (
    Pose(turn=(4, -44, 0), look=(-1, -5, 0), at=(0, -0.2, 0), wind=(0, -0.7), l_leg=_foot(1.6, -1.6),
         r_leg=((-3.8, 3.4, 9.8), (-4.6, 7.4, 12.6), (-0.4, 1.6, 1.4)),
         right=((-5.2, 7.6, 16), (-4, 11, 21.4)), left=((6.2, -3.4, 12), (3.6, -7.4, 12.6))),
    Pose(turn=(-16, 40, 0), look=(-1, 5, 0), at=(0, 1, -0.2), wind=(0, 1.8), l_leg=_foot(1.8, 1.8),
         r_leg=((-2.1, -5, 11), (-2.1, -11, 13), (0, -2.2, 0.7)),
         right=((-5.8, -4.8, 16.4), (-3.4, -9, 18.4)), left=((6.8, 5, 13.6), (5.8, 7, 10.4)),
         arc=((-3, 9.4, 20), (-19, 0, 13), (-2.2, -13, 17.4)), arc_r=(0.35, 0.8, 0.6)),
    Pose(turn=(-10, 46, 0), look=(0, 6, 0), at=(0, 0.4, -0.5), wind=(0, -1), l_leg=_foot(1.8, 1.8),
         r_leg=((-2.1, -6, 10), (-2.1, -12, 10.4), (0, -2.2, 0.5)),
         right=((-5.4, -4.6, 12), (-1.8, -7, 13.6)), left=((6.8, 4.4, 12.8), (5.6, 4.6, 9)),
         arc=((-2.6, -10, 18.6), (-2.4, -12.4, 18.2), (-2.2, -14.4, 16)), arc_r=(0.4, 0.55, 0.3)),
    Pose(turn=(-3, 18, 0), look=(-2, 2, 0), at=(0, 0.2, 0), wind=(0, -0.4), l_leg=_foot(1.8, 0.8),
         r_leg=((-2.2, -4.4, 10.6), (-2.2, -6.4, 8.4), (0, -1.9, 0.2)),
         right=((-6.4, -1.4, 12.2), (-3.4, -5.8, 12.6)), left=((6.8, 1.2, 11.8), (5.4, -3, 10.8)))))

# Animation 13: a bug-eyed sprint. The dust drifts off behind his left heel.
_RUN = Pose(turn=(10, 20, 3), look=(-5, 2, 0), at=(0, -0.6, 0.6), expr="shout", wind=(0, 1.4),
            right=((-6.4, -3.4, 13.4), (-3.4, -8, 15.6)), left=((6.8, 4, 13.2), (5.8, 7.4, 11)),
            l_leg=((2.3, -4.6, 7.4), (2.3, -5.6, 1.75), (0.3, -2.1, -0.4)),
            r_leg=((-2.2, 3.2, 6), (-2.3, 7.8, 6.2), (-0.1, 0.2, -2.1)))
_DASH = Pose(turn=(5, 3, -1), look=(-6, 0, 0), at=(0, 0, -0.3), expr="roar", wind=(0, 0.5),
             right=((-7, -0.8, 11.6), (-4.8, -5, 11)), left=((7, -0.8, 11.6), (4.8, -5, 11)),
             l_leg=_foot(2.2, -0.4), r_leg=((-2.1, -2.2, 6.2), (-2.2, 2.2, 5), (-0.2, -1, -1.8)))
_strike("run", (replace(_RUN, dust=0), replace(_DASH, dust=1)))
POSES["run_2"] = replace(_RUN, dust=2, mirror=True)
POSES["run_3"] = replace(_DASH, dust=3, mirror=True)
POSES["run_m_0"] = replace(_RUN, dust=0, mirror=True)
POSES["run_m_1"] = replace(_DASH, dust=1, mirror=True)
POSES["run_m_2"] = replace(_RUN, dust=2)
POSES["run_m_3"] = replace(_DASH, dust=3)

# Animations 12 and 20: he hangs prone from the jetpack, boots trailing.
for _i, (_bob, _sway) in enumerate(((0, 0.8), (0.5, 0), (0.6, -0.8), (0.2, 0))):
    _fly = Pose(turn=(72, 0, _sway * 2), look=(4, 0, -_sway * 2), at=(0, 0.8, 0.4 + _bob), neck=(0, -0.8, -0.6),
                wind=(_sway * 0.5, 1.5 + _sway * 0.4), jet=_i,
                right=((-6.6, -6.6, 9 + _bob), (-5.9, -12, 7.4 + _bob - _sway * 0.3)),
                left=((6.6, -6.6, 9 + _bob), (5.9, -12, 7.4 + _bob + _sway * 0.3)),
                r_leg=((-2.2, 6.6, 7 + _bob), (-2.6, 9.6, 7.8 + _bob + _sway * 0.7), (-0.4, 2, -0.7)),
                l_leg=((2.2, 6.6, 7 + _bob), (2.6, 9.6, 7.8 + _bob - _sway * 0.7), (0.4, 2, -0.7)))
    POSES[f"fly_{_i}"] = _fly
    # The four drawings climb along the map's diagonals, leading with one fist.
    _climb = replace(_fly, right=((-6.2, -7.4, 9.4 + _bob), (-4.4, -14.6, 9.4 + _bob)),
                     left=((7, -3.6, 8.6 + _bob), (6.6, -8.4, 8 + _bob)))
    _gaze = replace(_climb, look=(2, -32, 0))  # He mugs at the viewer when he comes closer.
    POSES[f"climb_se_{_i}"] = replace(_gaze, heading=45)
    POSES[f"climb_ne_{_i}"] = replace(_climb, heading=-45)
    POSES[f"climb_sw_{_i}"] = replace(_gaze, heading=45, mirror=True)
    POSES[f"climb_nw_{_i}"] = replace(_climb, heading=135, mirror=True)

_HALO = {
    "idle_0": replace(_BOAST, look=(-5, 0, 0), at=(0, 0, 0), expr="sob"),
    "idle_1": replace(_BOAST, look=(-9, 0, 0), at=(0, -0.7, 0), expr="bawl",
                      right=((-6.7, 0.3, 11.3), (-6.8, -1.1, 7.4)), left=((6.7, 0.3, 11.3), (6.8, -1.1, 7.4))),
}
POSES = {"hercule": POSES, "hercule_halo": _HALO}


def _cycle(stem, order=(0, 1, 2, 3)):
    return tuple(f"{stem}_{i}" for i in order)


_FALL = [_cycle(f"faint_{s}", (0, 1)) + _cycle(f"ko_{s}", (0, 1)) for s in "lr"]
BY_CID = {72: (
    {4: _cycle("cheer", (0, 1, 1, 0)), 5: ("wave_0",) * 3, 11: _cycle("victory", (0, 1)), 12: _cycle("fly")},
    {
        1: (_cycle("walk"), _cycle("walk"), _cycle("walk"), _cycle("walk", (2, 3, 0, 1))),
        2: (_cycle("hurt"), _cycle("hurt"), _cycle("flinch_l"), _cycle("flinch_r")),
        3: (_FALL[0], _FALL[0], _FALL[0], _FALL[1]),
        6: (_cycle("punch_l"), _cycle("over_r"), _cycle("chop_r"), _cycle("chop_l")),
        7: (_cycle("punch_r"), _cycle("over_l"), _cycle("swipe_l"), _cycle("swipe_r")),
        8: (_cycle("kick"), _cycle("crescent"), _cycle("thrust_r"), _cycle("thrust_l")),
        13: (_cycle("run"), _cycle("run"), _cycle("run"), _cycle("run_m")),
        20: (_cycle("climb_se"), _cycle("climb_ne"), _cycle("climb_sw"), _cycle("climb_nw")),
    },
    {17: ("humanoid", "hercule_halo", ("idle_0", "idle_1"))},
)}


def _tall(point, sign=1):
    """Mirror a target and stretch the legs: the drawn body fills half the height."""
    x, y, z = point
    return sign * x, y, z + 1.3 * min(max((z - 2.3) / 5, 0), 1)


def _rig(pose):
    # Mirror the targets, never the volume: light and gi fold keep their side.
    sign = -1 if pose.mirror else 1
    data = _default_pose(
        torso_offset=(sign * pose.at[0], pose.at[1], _tall((0, 0, 10.5 + pose.at[2]))[2] - 10.5), head_offset=(sign * pose.neck[0], *pose.neck[1:]),
        torso_rot=(pose.turn[0], sign * pose.turn[1], sign * pose.turn[2]),
        head_rot=(pose.look[0], sign * pose.look[1], sign * pose.look[2]), grid_pad=(72, 80, 72))
    rig = Rig(data)
    if pose.heading:
        a = math.radians(pose.heading)
        x, y = rig.X, rig.Y
        rig.X, rig.Y = x * math.cos(a) + y * math.sin(a), y * math.cos(a) - x * math.sin(a)
        rig.Tx, rig.Ty, rig.Tz = _inv_transform(rig.X, rig.Y, rig.Z, rig.torso_pivot, rig.t_rot, (0, 0, 10.5))
        rig.Hx, rig.Hy, rig.Hz = _inv_transform(rig.X, rig.Y, rig.Z, rig.head_pivot, data["head_rot"], (0, 0, 14.4))
    for i, side in enumerate((-1, 1)):
        arm, leg = (pose.right, pose.r_leg) if sign * side < 0 else (pose.left, pose.l_leg)
        knee, ankle, toe = leg or _foot(sign * side * 2.35, 0)
        elbow, hand, knee, ankle = [_tall(p, sign) for p in (*arm, knee, ankle)]
        toe = (sign * toe[0], *toe[1:])
        rig.arms[i] = rig.world_of_torso((side * 4.5, 0, 13.4)), elbow, hand
        rig.legs[i] = rig.world_of_torso((side * 1.9, 0, 7.6)), knee, ankle, toe, ankle[2] <= 2.35
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    for hip, knee, ankle, toe, planted in rig.legs:
        thigh = sd_capsule(*xyz, *hip, *knee, 2.05, 1.85)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.8, 1.55)
        baggy = smin(thigh, shin, 0.4)
        rig.col = put(rig.col, baggy <= 0, shade(baggy, CLOTH, CLOTH_LIGHT))
        ball, heel = np.add(ankle, toe), np.subtract(ankle, np.multiply(toe, (0.3, 0.35, -0.8)))
        t = Rig.along(*xyz, knee, ankle)
        shaft = np.maximum(sd_capsule(*xyz, *knee, *ankle, 1.6, 1.62), 0.62 - t)
        foot = sd_capsule(*xyz, *heel, *ball, 1.42, 1.5)
        boot = smin(shaft, foot, 0.4)
        if planted:
            boot = np.maximum(boot, -rig.Z)
        color = put(shade(boot, GI, GI_LIGHT), (np.abs(t - 0.68) < 0.07) & (shaft < 0.2), P["BROWN_SH"])
        # A white lace runs down the shin and over the instep to the toe.
        along = np.subtract(ball, ankle)
        up = np.subtract(knee, ankle)
        across = np.cross(along, up)
        across = across / (np.linalg.norm(across) + 1e-6)
        out = np.cross(up, across)
        out = out / (np.linalg.norm(out) + 1e-6)
        rel = [axis - c for axis, c in zip(xyz, ankle, strict=True)]
        side = sum(r * c for r, c in zip(rel, across, strict=True))
        ahead = sum(r * c for r, c in zip(rel, out, strict=True))
        if np.dot(out, along) < 0:
            ahead = -ahead
        lace = (np.abs(side) < 0.5) & (ahead > 0.7)
        color = put(color, lace, P["NG_1"])
        color = put(color, lace & (np.mod(ahead + 2 * t, 1.3) < 0.36), P["NG_3"])
        if planted:
            color = put(color, rig.Z < 0.5, P["BROWN_DEEP"])
        rig.col = put(rig.col, boot <= 0, color)


def _outfit(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    neck = sd_capsule(x, y, z, 0, 0.2, 13, 0, -0.2, 16, 2.1, 2)
    rig.col = put(rig.col, neck <= 0, shade(neck, SKIN))
    skirt = sd_round_box(x, y, z, 0, 0, 8.6, 3.95 + 0.16 * (9.5 - z), 3.05 + 0.16 * (9.5 - z), 1.75, 0.6)
    color = put(shade(skirt, GI, GI_LIGHT), (np.abs(x - 0.35) < 0.26) & (y < -2), P["BROWN_DEEP"])
    color = put(color, z < 7.35, P["BROWN_SH"])
    slit = (np.abs(ax - 1.9) < 0.45) & (z < 7.6) & (y < 0)
    rig.col = put(rig.col, (skirt <= 0) & ~slit, color)
    chest = sd_round_box(x, y, z, 0, 0.1, 12.3, 4.35 + 0.16 * (z - 11.5), 2.95, 3.05, 1.5)
    for side in (-1, 1):
        chest = smin(chest, sd_ellipsoid(x, y, z, side * 1.9, -1.5, 13, 2.4, 1.9, 1.7), 0.5)
    vee = 0.42 * (z - 11.6)
    color = put(shade(chest, GI, GI_LIGHT), (y < 0) & (np.abs(ax - vee - 0.4) < 0.36) & (z > 11.4), P["CHESTNUT_SH"])
    color = put(color, (y < 0) & (ax < vee), shade(chest, SKIN))
    color = put(color, (y > 1.8) & (ax < 0.3) & (z < 14), P["CHESTNUT_SH"])
    rig.col = put(rig.col, chest <= 0, color)
    # The champion's sash: a bright band, a white knot and two hanging ends.
    belt = sd_round_box(x, y, z, 0, 0.1, 10.1, 4.35, 3.4, 0.95, 0.35)
    color = put(shade(belt, CLOTH, CLOTH_LIGHT), z < 9.75, P["NG_6"])
    color = put(color, (z >= 9.75) & (np.mod(x + 0.5, 2) < 0.5), P["NG_3"])
    rig.col = put(rig.col, belt <= 0, color)
    rig.col = put(rig.col, (belt <= 0) & (y > 2) & (ax < 1.8) & (z >= 9.75), P["WHITE_HI"])
    knot = sd_round_box(x, y, z, 0, -3.5, 10.3, 1.15, 0.75, 1, 0.4)
    rig.col = put(rig.col, knot <= 0, put(shade(knot, CLOTH, CLOTH_LIGHT), np.maximum(ax, np.abs(z - 10.3)) < 0.45, P["GOLD_HI"]))
    for side in (-1, 1):
        tail = sd_round_box(x, y, z, side * (1.25 + 0.1 * (10 - z)), -3.55, 8.6, 0.6, 0.45, 1.35, 0.2)
        rig.col = put(rig.col, tail <= 0, put(shade(tail, CLOTH, CLOTH_LIGHT), z < 7.8, P["NG_3"]))


def _arms(rig, pose):
    xyz = rig.X, rig.Y, rig.Z
    palm = -pose.palm if pose.mirror else pose.palm
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.95, 1.62)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.6, 1.42)
        v = Rig.along(*xyz, elbow, hand)
        sleeve = smin(upper, fore, 0.4)
        reach = np.linalg.norm(np.subtract(hand, elbow))
        wrist = 1 - 1.25 / reach
        color = put(shade(sleeve, GI, GI_LIGHT), (v > wrist - 0.7 / reach) & (fore < upper), P["BROWN_SH"])
        rig.col = put(rig.col, (sleeve <= 0) & ((v < wrist) | (upper < fore)), color)
        fist = sd_round_box(*xyz, *hand, 1.5, 1.45, 1.45, 0.8)
        thumb = sd_ellipsoid(*xyz, hand[0] - side * 1.1, hand[1] - 0.8, hand[2] + 0.4, 0.75, 0.7, 0.7)
        fist = smin(smin(fist, thumb, 0.25), np.maximum(fore + 0.25, v - 1), 0.3)
        fist = np.maximum(fist, wrist - 0.05 - v)
        if side == palm:
            for spread, rise in ((-1.35, 2.7), (-0.35, 3.4), (0.75, 3.1), (1.9, 1.9)):
                tip = np.add(hand, (spread * 1.25, -0.3, rise))
                fist = np.minimum(fist, sd_capsule(*xyz, *np.add(hand, (spread * 0.6, 0, 0.6)), *tip, 0.58, 0.5))
        rig.col = put(rig.col, fist <= 0, shade(fist, SKIN))


def _face(rig, expr):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    gape = {"roar": 1.5, "bawl": 1.5, "shout": 0.8, "sob": 0.8, "faint": 0.7}.get(expr, 0)
    # The cheeks close towards the nose, so each eye shows from the side as well.
    wedge = x / (1 - 0.115 * np.clip(-0.8 - y, 0, 4.6))
    skull = sd_ellipsoid(wedge, y, z, 0, 0, 19.8, 4.85, 5, 5)
    jaw = sd_round_box(wedge, y, z, 0, -1.2, 16.7 - gape / 2, 4.4, 3.8, 2.55 + gape / 2, 1.6)
    nose = sd_ellipsoid(x, y, z, 0, -5.1, 18.8, 0.7, 1.05, 0.95)
    ears = np.minimum(*(sd_ellipsoid(x, y, z, s * 5.3, 1, 18.7, 1.15, 1.35, 1.9) for s in (-1, 1)))
    head = smin(smin(skull, jaw, 0.8), nose, 0.35)
    color = put(shade(head, SKIN, t=(0.62, 0, -0.45)), (ax < 0.8) & (y < -4.6) & (np.abs(z - 17.4) < 0.3), P["TAN_MID"])
    front = y < -1.9
    wide = expr in ("shout", "roar", "stare", "faint", "sob")
    lid = z - 20 - 0.5 * (ax - 1)
    if wide:
        lid -= 0.75
    if expr in ("blink", "wince", "bawl"):
        slope = 0.32 * (ax - 1.5) if expr == "wince" else 0.12 * (ax - 1.5)**2
        color = put(color, front & (ax > 0.45) & (ax < 2.75) & (np.abs(z - 18.7 - slope) < 0.36), P["EYE_PUPIL"])
    else:
        eye = front & (ax > 0.45) & (ax < 2.5) & (z > (17.7 if wide else 17.95)) & (lid < 0)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, eye & (lid > -0.55) & (ax > 1.4), P["NG_2"])
        small = wide and expr != "stare"
        pupil = eye & (ax < (1.2 if small else 1.5)) & (np.abs(z - 19.1) < (0.6 if small else 9))
        color = put(color, pupil, P["EYE_PUPIL"])
        color = put(color, pupil & (z > 19.3), P["NG_5"])
    color = put(color, front & (ax > 0.4) & (np.abs(lid - 0.42) < 0.5), P["EYE_PUPIL"])
    if expr == "grin":
        teeth = (y < -3) & (ax < 1.75) & (z > 15.5 + 0.12 * ax**2) & (z < 16.9)
        color = put(color, teeth, P["EYE_WHITE"])
    elif gape:
        top, low = 17.1, 14.9 - gape
        mouth = (y < -2.6) & (((z - (top + low) / 2) / ((top - low) / 2))**4 + (x / 1.8)**4 < 1)
        color = put(color, mouth, P["SHOUT_IN"])
        color = put(color, mouth & (z > 16.35), P["EYE_WHITE"])
        color = put(color, mouth & (z < low + 0.95) & (ax < 1.1), P["RED_HI"])
        teeth = sd_round_box(x, y, z, 0, -4.75, 16.55, 1.55, 0.95, 0.42, 0.25)
        rig.col = put(rig.col, teeth <= 0, P["EYE_WHITE"])
    else:
        color = put(color, (y < -3) & (ax < 0.95) & (np.abs(z - 15.6) < 0.27), P["TAN_SH"])
    if expr in ("sob", "bawl"):
        well = front & (ax > 0.5) & (ax < 2.6) & (np.abs(z - 17.9) < 0.42)
        stream = front & (np.abs(ax - 3.1 + 0.05 * (z - 15)) < 0.45) & (z < 18.4)
        color = put(color, stream | (well if expr == "sob" else False), P["PLASMA_MID"])
        color = put(color, stream & (np.mod(z, 1.9) < 0.5), P["PLASMA_HI"])
    rig.col = put(rig.col, head <= 0, color)
    rig.col = put(rig.col, ears <= 0, put(shade(ears, SKIN), (np.abs(z - 18.6) < 0.7) & (np.abs(y - 0.9) < 0.45), P["TAN_SH"]))
    if expr == "bawl":
        for s in (-1, 1):
            for px, pz in ((6.6, 18.6), (7.6, 20), (6.2, 16.6)):
                drop = sd_ellipsoid(x, y, z, s * px, -3, pz, 0.55, 0.55, 0.62)
                rig.col = put(rig.col, drop <= 0, P["PLASMA_MID"])
    # Moustache: a bar under the nose with both ends falling past the chin.
    hair = np.full_like(x, 1e3)
    end = 14.5 - gape
    for s in (-1, 1):
        bar = sd_capsule(x, y, z, 0, -5.4, 17.1, s * 1.8, -4.75, 16.95, 0.72, 0.62)
        fall = sd_capsule(x, y, z, s * 2.1, -4.5, 17, s * (2.3 if gape else 2.15), -4.2, end, 0.58, 0.46)
        burn = sd_round_box(x, y, z, s * 4.45, -1, 18.6, 0.55, 0.95, 3.4, 0.35)
        curl = sd_ellipsoid(x, y, z, s * 4.7, 1.2, 16.2, 1.5, 1.7, 1.1)
        hair = np.minimum(hair, np.minimum(np.minimum(bar, fall), np.minimum(burn, curl)))
    rig.col = put(rig.col, hair <= 0, P["HAIR_DEEP"])


# Even spread of curls over the afro (golden-angle spiral).
_CURLS = [(math.cos(i * 2.39996) * math.sqrt(1 - u * u), math.sin(i * 2.39996) * math.sqrt(1 - u * u), u)
          for i, u in ((i, 1 - (2 * i + 1) / 130) for i in range(130))]


def _afro(rig, pose):
    sign = -1 if pose.mirror else 1
    lag = np.clip((rig.Hz - 19) / 9, 0, 1.4)
    x, y, z = rig.Hx - sign * pose.wind[0] * lag, rig.Hy - pose.wind[1] * lag, rig.Hz
    ball = sd_ellipsoid(x, y, z, 0, 1.6, 22.9, 7.1, 6.2, 6.2)
    for side in (-1, 1):
        ball = smin(ball, sd_ellipsoid(x, y, z, side * 4.6, 3.2, 19.6, 2.9, 3.3, 3.6), 0.8)
    d = smin(ball, sd_ellipsoid(x, y, z, 0, 4, 18.4, 4.6, 3.3, 3.2), 0.6)
    for i, (u, v, w) in enumerate(_CURLS):
        if v < -0.35 and w < -0.15:
            continue
        r = 1.45 + 0.4 * ((i * 7) % 5) / 4
        d = smin(d, np.sqrt((x - 6.9 * u)**2 + (y - 1.6 - 5.9 * v)**2 + (z - 22.9 - 5.9 * w)**2) - r, 0.25)
    # The hairline peaks over the nose and arches back above each brow.
    ax = np.abs(rig.Hx)
    line = np.where(ax < 3, 22.2 + 0.6 * ax, 24 + 0.25 * (ax - 3))
    face = (rig.Hy < -1.6) & (rig.Hz < line)
    ear = (rig.Hy < 2.5) & (rig.Hz < 21.2 + 0.5 * np.maximum(ax - 5, 0)) & (ax > 3)
    keep = (d <= 0) & ~face & ~ear
    rig.col = put(rig.col, keep & (rig.col == 0), shade(d, AFRO, t=(0.72, 0.2, -0.3), curv_k=0.9))


def _jetpack(rig, phase):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    plate = sd_round_box(x, y, z, 0, 3.5, 11.6, 2.4, 0.8, 1.9, 0.3)
    rig.col = put(rig.col, plate <= 0, shade(plate, STEEL))
    strap = (np.abs(np.abs(x) - 2.7) < 0.55) & (z > 11.4) & (y < 0) & (rig.col != 0)
    strap &= sd_round_box(x, y, z, 0, 0.1, 12.3, 4.8, 3.4, 3.2, 1.2) <= 0
    rig.col = put(rig.col, strap, P["NG_4"])
    flame = "FIRE_MID" if phase % 2 else "FIRE_HI"
    for side in (-1, 1):
        tank = sd_capsule(x, y, z, side * 2.1, 5, 10.2, side * 2.1, 5, 13.8, 1.95)
        rig.col = put(rig.col, tank <= 0, put(shade(tank, STEEL), np.abs(z - 10.7) < 0.3, P["NG_4"]))
        nozzle = np.maximum(np.hypot(x - side * 2.1, y - 5) - 1.35 - 0.2 * (8.8 - z), np.abs(z - 8) - 0.9)
        rig.col = put(rig.col, nozzle <= 0, P["NG_4"])
        fire = sd_capsule(x, y, z, side * 2.1, 5, 7.6, side * 2.1, 5.2, 6.6 - 0.8 * (phase % 2), 1.15, 0.5)
        rig.col = put(rig.col, fire <= 0, put(P[flame], fire < -0.6, P["FIRE_CORE"]))
        # Crossed sparks burn out into single embers as they fall behind.
        near = np.sort(np.stack([np.abs(rig.X - side * (2.8 + 0.5 * phase)), np.abs(rig.Y - (8.5, 13, 17.5, 21)[phase]),
                                 np.abs(rig.Z - (16.2, 18, 19.5, 20.5)[phase])]), axis=0)
        size = 2.3 if phase < 2 else 0.6
        spark = (near[2] < size) & (near[1] < 0.6)
        tint = P[("FIRE_HI", "FIRE_MID", "FIRE_SH", "GINGER_SH")[phase]]
        rig.col = put(rig.col, spark & (rig.col == 0), put(tint, near[2] < 0.6, P["FIRE_HI"]) if phase < 2 else tint)


_DUST = (
    ((2.4, 9.5, 1.2, 0.6),),
    ((3, 10.4, 2.6, 1.9), (3.9, 11.6, 3.7, 1.2)),
    ((4.4, 12.6, 4.2, 2.6), (5.6, 14.8, 3.2, 1.9), (3.2, 13.8, 6, 1.5), (5, 10.2, 2.6, 1.1)),
    ((6.2, 15.4, 6.2, 1.25), (4.6, 12.4, 5, 0.8), (5.8, 15, 3.2, 0.85)),
)


def build(char_name, pose_name):
    pose = POSES[char_name][pose_name]
    rig = _rig(pose)
    xyz = rig.X, rig.Y, rig.Z
    _legs(rig)
    _outfit(rig)
    if pose.jet >= 0:
        _jetpack(rig, pose.jet)
    _arms(rig, pose)
    _face(rig, pose.expr)
    _afro(rig, pose)
    sign = -1 if pose.mirror else 1
    if pose.arc:
        arc = sd_bezier_spike(*xyz, *(_tall(p, sign) for p in pose.arc), *pose.arc_r)
        rig.col = put(rig.col, (arc <= 0) & (rig.col == 0), P["EYE_WHITE"])
    for x, y, z in pose.ticks:
        tick = np.maximum(np.maximum(np.abs(rig.X - sign * x), np.abs(rig.Y - y)), np.abs(rig.Z - z - pose.at[2] - 0.6))
        rig.col = put(rig.col, (tick < 0.6) & (rig.col == 0), P["EYE_WHITE"])
    if pose.dust >= 0:
        cloud = np.full_like(rig.X, 1e3)
        for x, y, z, r in _DUST[pose.dust]:
            cloud = np.minimum(cloud, np.sqrt((rig.X - x)**2 + (rig.Y - y)**2 + (rig.Z - z)**2) - r)
        rig.col = put(rig.col, (cloud <= 0) & (rig.col == 0), shade(cloud, ramp("TAN_HI", "HAT_SH", "TAN_MID", "TAN_MID")))
    if char_name == "hercule_halo":
        ring = np.hypot(np.hypot(rig.Hx, rig.Hy - 1.2) - 5.9, rig.Hz - 29.8) - 0.72
        rig.col = put(rig.col, ring <= 0, shade(ring, ramp("SSJ_HI", "ARC_GOLD", "SSJ_BASE", "AMBER_HI")))
    return rig.finish()
