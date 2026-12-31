"""Frieza's final form (CharacterDef 48) and Mecha Frieza (49). Joint targets are in pixels, facing -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, put, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

SKIN = RAMPS["fwhite"]
GEM = ramp("FP_MID", "FP_SH", "FP_DEEP", "FP_DEEP")
CHROME = ramp("WHITE_HI", "FW_1", "FW_2", "NG_5")
NAVY = ramp("JEAN_SH", "MF_NAVY", "MF_NAVY", "NAVY_DEEP")
BRASS = ramp("AMBER_SH", "CHESTNUT_MID", "HAT_DEEP", "BROWN_SH")
JOINT = ramp("NG_4", "NG_5", "NG_6", "DARK_DEEP")
# The drawings keep his body white from every side and the gems dark, so the
# tones break later than on the other villains.
TONES = {SKIN: (-0.3, -0.62, -0.85), CHROME: (0.1, -0.3, -0.7), GEM: (0.88, 0.3, -0.6)}
HIP, NECK = 7.7, 14.7


@dataclass(frozen=True)
class Pose:
    hip: tuple = (0, 0, HIP)
    turn: tuple = (0, 0, 0)
    look: tuple = (-9, 0, 0)
    # Elbow and hand.
    right: tuple = ((-6.3, 0.5, 10.4), (-5.9, -0.9, 7.1))
    left: tuple = ((6.3, 0.5, 10.4), (5.9, -0.9, 7.1))
    # Knee, ankle and direction of the toes. None plants the foot.
    legs: tuple = (None, None)
    width: float = 2.7
    stride: float = 0
    # Control points of the curve after its root. The last is the tip.
    tail: tuple = ((0, 7, -1), (7, 10, -1.5), (7.4, 6.6, 4.6))
    arc: tuple = ()
    palm: int = 0
    expr: str = "sneer"
    ticks: tuple = ()
    split: int = 0
    mirror: bool = False


def _walk(side, passing):
    if passing:
        return Pose(hip=(-0.5, 0, 8), turn=(3, -5, -1), width=1.9, stride=0.3,
                    legs=(None, ((1.9, 0.2, 5), (1.8, 3.6, 3.5), (0, -0.75, -0.75))),
                    right=((-6.1, 1, 10.7), (-5.8, -0.2, 7.5)), left=((6.1, -0.2, 10.5), (5.8, -2, 7.7)),
                    tail=((0, 7, 3), (-4, 9, 0), (-5.2, 11.2, 5.6)), mirror=side < 0)
    return Pose(hip=(0, 0, 6.8), turn=(8, 13, -2), look=(1, 0, 0), width=2.1, stride=1.8,
                legs=(((-2.2, -4, 5.7), (-2.2, -5.2, 2.5), (0, -1, 0.15)), None),
                right=((-6, 2.6, 10), (-5.8, 2.6, 7)), left=((5.3, -2.7, 9.9), (2.8, -6.3, 11.2)),
                tail=((1, 7, 1), (5.4, 10, 1), (6.6, 9.4, 6.8)), mirror=side < 0)


_WINCE = Pose(hip=(0, 0, 7), turn=(-5, -6, 3), look=(-8, -4, 5), width=3.4, stride=2, expr="wince",
              right=((-5.8, -2, 10), (-5.2, -5.4, 11.6)), left=((5.8, -2, 10), (5.2, -5.2, 11.8)),
              tail=((1, 7, -1), (8, 10, -1), (7.6, 7, 8)))
_TICKS = ((-8, -6, 28.4), (-9.4, -7.6, 27.2), (-6, -4.6, 31), (-9, -9, 29.6), (-6, -4.6, 30))
_COVER = Pose(hip=(0, 0.6, 6.5), turn=(-3, 5, 2), look=(8, 0, 4), width=3.7, stride=-2.8, expr="wince",
              right=((-5.2, -4, 11), (-2.4, -7.2, 15.4)), left=((5.2, -4, 10.8), (2.4, -7.2, 14.6)),
              tail=((0, 7, 0), (8, 9, -2), (7.6, 5, 9)))
_AIM = Pose(hip=(-0.5, 0, 6.7), turn=(3, 20, 3), look=(-8, -4, 0), width=3.6, stride=2.6,
            right=((-4.9, -4.8, 10.6), (-3.8, -8.9, 9.6)), left=((7.4, 3.8, 14.4), (7.4, 2.6, 19.2)),
            tail=((0, 7, 0), (-3, 9, -1), (-4, 11.6, 3.6)))
_CAST = Pose(hip=(0, 0, 6), turn=(7, 30, -2), look=(-7, 6, 0), width=3.6, stride=3, palm=-1,
             right=((-3.8, -6.7, 12.2), (-3, -11.3, 13.2)), left=((5.9, 2.7, 9.8), (6, 1.4, 6.5)),
             tail=((0, 7, 0), (5, 11, -1), (4, 11.4, 6.4)))

# Shared by both forms: Mecha Frieza is drawn over the same front frames.
_COMMON = {
    "idle_0": Pose(),
    # The tail tip lifts inside the bounds of idle_0, or the preview would zoom with it.
    "idle_1": Pose(turn=(0, 4, -1), look=(-9, -7, 4), expr="blink",
                   right=((-6.3, 0.6, 10.7), (-5.8, -1.3, 7.5)), left=((6.3, 0.2, 10.6), (5.9, -1.4, 7.4)),
                   tail=((-1, 7, -1), (8.5, 10.5, -3.2), (7.4, 6.1, 8.8))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    "ki_blast_0": _AIM,
    "ki_blast_1": _CAST,
    "ki_blast_2": replace(_CAST, hip=(0, 0, 6.4), turn=(4, 25, 2), mirror=True,
                          tail=((0, 7, 1), (-4, 10, 0), (-6, 11, 4.6))),
}
FINAL = dict(_COMMON)
FINAL.update({
    "hurt_0": replace(_WINCE, ticks=_TICKS),
    "hurt_1": replace(_COVER, ticks=_TICKS[2:4]),
    "hurt_2": replace(_COVER, look=(17, 0, 2), hip=(0, 0.9, 6.3), turn=(4, 8, 1),
                      right=((-5.4, -4.4, 11.6), (-2.6, -7.6, 16.4)), left=((5, -4.4, 11.4), (2, -7.7, 15.6)),
                      tail=((0, 7, 0), (8, 9, -2), (8.2, 6, 7))),
    "hurt_3": replace(_WINCE, expr="sneer", look=(-2, 0, 0), turn=(2, -3, 0),
                      tail=((1, 7, -1), (8, 10, -1), (8, 7.4, 5.4))),
    "recover_1": replace(_COVER, look=(4, -4, 4), turn=(-7, -5, 3)),
})
MECHA = dict(_COMMON)
_SHOCK = Pose(hip=(0, 0, 7.4), width=3.5, expr="shock", look=(-6, 0, 0),
              right=((-6.8, 0, 11), (-7.6, -1.6, 7.6)), left=((6.8, 0, 11), (7.6, -1.6, 7.6)))
MECHA.update({"ko_0": _SHOCK, "ko_1": replace(_SHOCK, split=1), "ko_2": replace(_SHOCK, split=2),
              "ko_3": replace(_SHOCK, split=3)})
# Seen from behind the casting hand rises past the crown.
_UP = replace(_CAST, turn=(-4, 22, -4), right=((-5.4, -4.8, 17), (-4, -8.6, 22.4)))


def _strike(stem, poses, mirror=False, start=0):
    names = tuple(f"{stem}_{i}" for i in range(start, start + len(poses)))
    FINAL.update((n, replace(p, mirror=p.mirror != mirror)) for n, p in zip(names, poses, strict=True))
    return names


# From the front his left hand drops through a full half circle. From behind the
# right hand passes over the crown, and in profile it cuts across his face.
_WIND = Pose(hip=(-0.8, 0, 7.8), turn=(-4, -16, -5), look=(-7, 4, 2), width=2,
             right=((-6, 0.6, 10), (-6.8, -2, 7.4)), left=((7, 1.6, 16.3), (6.8, 2, 21.6)),
             legs=(None, ((2.6, -4, 8.2), (3, -3, 4.8), (0, -0.8, -0.7))),
             tail=((0, 7, 0), (4, 9, 0), (6.4, 9, 5)))
_LOW = (
    _WIND,
    replace(_WIND, hip=(0, 0, 5.8), turn=(14, -24, 6), look=(4, -6, 0), width=4.4, stride=-1.8, legs=(None, None),
            right=((-7.2, 1, 14.4), (-6.8, 0.8, 19.4)), left=((7.2, -3.6, 8), (7.4, -6.8, 4.4)),
            tail=((0, 7, 0), (10, 9, 2), (8, 6, 15)),
            arc=((5, -4, 26), (16.5, -5, 24), (18.5, -8, 6), (6.6, -9.4, 1.4))),
    replace(_WIND, hip=(0, 0, 5.2), turn=(17, 17, 4), look=(3, 4, 0), width=4.6, stride=-1.8, legs=(None, None),
            right=((-6.8, 1, 13.4), (-6.4, 1, 18)), left=((3.6, -6.4, 7), (0, -8.8, 3.8)),
            tail=((0, 7, 1), (8, 9, 3), (12.4, 7, 9.4)),
            arc=((14, -5, 17), (15.5, -9, 3), (6, -11.6, 0.3), (-5, -10.6, 1.4))),
    replace(_WIND, hip=(0, 0, 6.4), turn=(10, 28, 1), look=(-1, 6, 0), width=4, stride=-1.8, legs=(None, None),
            right=((-6, 2.6, 11), (-6.6, 1, 8)), left=((1, -6.6, 9.4), (-3.8, -7.8, 7.2)),
            tail=((0, 7, 1), (7, 10, 0), (9.8, 8, 5.4)),
            arc=((-9.8, -7, 10), (-9.6, -9, 3), (-4, -11, 0.6), (3.4, -10.8, 1.2))),
)
_HIGH = (
    Pose(hip=(0, 0, 7), turn=(4, 14, 0), width=3.2, stride=1.6, right=((-6.8, 1.4, 9.4), (-7.4, -1, 11.4)),
         left=((5.9, 0, 9.8), (5, -2.2, 7.4)), tail=((0, 6, 0), (3, 8, -1), (6.4, 6, 4))),
    Pose(hip=(0, 0, 7.4), turn=(-5, -9, 3), width=3, stride=1.4, right=((-6.4, -2.6, 19), (-5.2, -5, 24.8)),
         left=((6.9, 0.8, 11.2), (9.4, -1, 9.4)), tail=((0, 6, 0), (-3, 8, -1), (-7, 6, 2.6)),
         arc=((-6, -4, 28), (-14, -3, 27), (-17, 0, 13), (-9.6, 2, 4))),
    Pose(hip=(0, 0, 7.6), turn=(-4, 20, -5), width=2.2, legs=(None, ((2.6, -3, 6.4), (3, -1, 3.4), (0, -0.8, -0.7))),
         right=((0, -6, 20), (5.8, -6.6, 24)), left=((6.9, 1.2, 11), (9, -0.4, 9)),
         tail=((0, 7, 4), (-9, 10, 3), (-12, 7, 14)),
         arc=((8.6, -8, 26.6), (3, -8, 32), (-10, -5, 31), (-13, -3, 18))),
    Pose(hip=(0, 0, 7), turn=(5, 34, -2), width=3.2, stride=1.6, right=((1.4, -6.6, 15), (7.2, -6.6, 18.2)),
         left=((6.4, 2, 10.2), (7, 0.4, 7.4)), tail=((0, 7, 2), (-7, 10, 2), (-9.4, 9, 3)),
         arc=((6, -8, 26.6), (8, -8, 25.6), (9.6, -7.6, 23.6), (10, -7, 20.6))),
)
_BACKFIST = replace(_AIM, stride=0.8, width=2.4, left=((6.6, 4.6, 12.6), (5.9, 3.7, 16.8)),
                    tail=((0, 7, 0), (0, 10, 0), (1, 13, 2)))
_SLASH = (
    _BACKFIST,
    Pose(hip=(0, 0, 7.2), turn=(8, 32, 0), look=(-7, 0, 0), width=2.2,
         legs=(((-2.2, -5, 7.2), (-2.2, -4.4, 3.2), (0, -0.9, -0.4)), None),
         right=((-3.4, -7.6, 13.4), (-2.6, -12.4, 13.6)), left=((6.4, 3.4, 10.6), (6, 2.2, 7.6)),
         tail=((0, 7, 2), (2, 12, -1), (2, 14, 7)),
         arc=((-6, 6, 18.8), (-9, -4, 19.4), (-7.6, -14, 19), (-2.6, -15.6, 16))),
    Pose(hip=(0, 0, 6.4), turn=(8, 52, 0), look=(-7, 6, 0), width=3, stride=3,
         right=((-1.6, -7.6, 10.6), (-1, -11, 7.6)), left=((6.4, 5.8, 11.4), (5.4, 3, 9.2)),
         tail=((0, 7, 1), (2, 11, 0), (3, 13, 4)),
         arc=((-2, -6, 18.4), (-2, -15, 18), (-1.6, -17.6, 11), (-1, -14, 7))),
    Pose(hip=(0, 0, 6.8), turn=(5, 42, 0), look=(-7, 4, 0), width=2.8, stride=2.4,
         right=((-4.6, -6.4, 10.8), (-2, -6.8, 8.4)), left=((6.4, 5, 11.4), (5, 2.6, 8.8)),
         tail=((0, 7, 1), (3, 10, 0), (4, 12, 3)),
         arc=((-1, -12.4, 12.6), (-1, -12.4, 11.4), (-1, -11.4, 10), (-1, -10.4, 8.8))),
)
_JAB = (
    Pose(hip=(0, 0, 6.6), turn=(4, 24, 0), look=(-8, 0, 0), width=3, stride=4.6,
         right=((-4.4, -5, 11), (-3.4, -8.8, 10)), left=((6.4, 5.2, 13.4), (5.6, 3.4, 17.6)),
         tail=((0, 7, 1), (-2, 11, 0), (-2, 13.4, 3))),
    Pose(hip=(0, 0, 7.8), turn=(3, 34, 0), look=(-7, 4, 0), width=1.8, stride=0.6, mirror=True,
         right=((-3, -8, 13.4), (-2, -13.4, 13.4)), left=((5.4, 4, 10.4), (4.6, 1.4, 8.8)),
         tail=((0, 7, 3), (2, 11, 0), (3, 14.6, 6)),
         arc=((-5.4, 8, 14.6), (-6, 2, 15.4), (-5.4, -8, 15.4), (-3, -13, 15))),
    Pose(hip=(0, 0, 6.6), turn=(5, 40, 0), look=(-7, 4, 0), width=2.8, stride=3.4, mirror=True,
         right=((-2.8, -7, 12.4), (-2, -11.8, 11.8)), left=((5.4, 4, 10.6), (4.6, 1.8, 8)),
         tail=((0, 7, 1), (0, 11, -1), (1, 12.4, 6)),
         arc=((-2.6, -7, 16.4), (-2.6, -17.6, 17.4), (-2.6, -18, 10.4), (-2, -10, 9.6))),
    Pose(hip=(0, 0, 6.8), turn=(4, 22, 0), look=(-7, 2, 0), width=3, stride=3, mirror=True,
         right=((-4.6, -4.8, 11), (-3, -8.4, 12)), left=((6, 3.6, 11.2), (5.6, 2.8, 8.6)),
         tail=((0, 7, 0), (0, 10, -1), (1, 13, 2.4)),
         arc=((-3, -10, 16.6), (-3, -11.4, 16.8), (-3, -12.6, 16.6), (-3, -14, 16.2))),
)
_SWEEP = (
    replace(_WIND, right=((-5.4, -3, 11), (-2.6, -6, 12.6)),
            legs=(None, ((4, -3.6, 8.4), (5.4, -1.2, 5.4), (0.4, -0.7, -0.6)))),
    replace(_LOW[1], left=((7.4, -1, 12), (8.6, -3.4, 9.4)), hip=(-0.6, 0, 6.4), width=2.2,
            legs=(None, ((4.6, -4.4, 5.6), (8, -7.4, 3), (0.5, -0.8, 0.1)))),
    replace(_LOW[2], left=((7, -0.6, 11.8), (8, -3, 9)), hip=(-0.6, 0, 6.4), width=2.4, turn=(8, 24, 6),
            legs=(None, ((1.8, -5.6, 5.4), (-0.4, -9.2, 2.6), (-0.6, -0.8, 0.1)))),
    replace(_LOW[3], hip=(0, 0, 7.4), turn=(2, 14, -3), width=2.4,
            right=((-7, 0.6, 12.4), (-8.8, -1.6, 10.4)), left=((7, -0.6, 12.4), (9, -2.4, 10.2)),
            legs=(None, ((0.6, -5, 7.6), (-3, -6.8, 5), (-0.5, -0.8, -0.3))),
            arc=((-9.8, -7, 8), (-10.4, -7, 9), (-10.4, -6.4, 10.6), (-9.8, -5.6, 12))),
)
_AXE = (
    replace(_HIGH[0], legs=(((-3.8, -2.4, 8), (-5.4, -1.2, 5), (-0.5, -0.7, -0.6)), None), width=1.8, turn=(1, 10, 3)),
    Pose(hip=(0.4, 0, 7.6), turn=(-20, -8, 5), look=(-8, 0, 2), width=1.8,
         legs=(((-3.6, -6, 14), (-4.6, -9.4, 20), (-0.1, -0.35, 0.95)), None),
         right=((-7, 2, 12.4), (-8.6, 0.6, 14.6)), left=((6.6, 1.4, 11), (9, 0, 9.4)),
         tail=((0, 7, 0), (-3, 8, -1), (-5, 6, 2)), arc=_HIGH[1].arc),
    Pose(hip=(0.4, 0, 7.6), turn=(-18, 16, -4), look=(-6, 4, 0), width=1.8,
         legs=(((2.6, -6.4, 14.4), (6.6, -9, 21), (0.2, -0.35, 0.95)), None),
         right=((-7, 0.6, 13), (-9.4, -0.6, 15)), left=((6.8, 1.4, 11), (9, 0.4, 9.2)),
         tail=((0, 7, 3), (-8, 10, 1), (-12, 7, 11)), arc=_HIGH[2].arc),
    Pose(hip=(0.2, 0, 7.4), turn=(-4, 26, -2), width=2, legs=(((0, -5, 8.6), (1.4, -5.4, 5), (0, -0.9, -0.4)), None),
         right=((-7, 0.4, 12.4), (-9, -1.4, 13)), left=((6.6, 1.6, 10.6), (7.6, 0, 7.8)),
         tail=((0, 7, 3), (-7, 10, 0), (-10.6, 8, 4)),
         arc=((3, -8, 29), (6, -8, 28.6), (8, -7.6, 27.2), (10, -7, 25))),
)
_THRUST = (
    replace(_BACKFIST, left=((6.4, 3, 11), (5.6, 5.2, 8.4))),
    Pose(hip=(0.3, 0.6, 7.4), turn=(-10, 30, 0), look=(-7, 0, 0), width=1.8,
         legs=(((-2.4, -6, 10), (-2.2, -12, 11.4), (0, -0.4, 0.9)), None),
         right=((-5.4, -5, 13), (-4.4, -7.6, 17)), left=((6, 4.4, 10.8), (5.4, 3.2, 7.6)),
         tail=((0, 7, 2), (1, 12, -1), (1, 14, 7)),
         arc=((-4, 6, 16), (-6, -2, 17.6), (-5, -10, 17), (-2.6, -15.4, 14.6))),
    Pose(hip=(0.3, 0, 7), turn=(4, 34, 0), look=(-7, 2, 0), width=1.8,
         legs=(((-2.2, -6.4, 8.8), (-2, -10.6, 5), (0, -0.9, -0.35)), None),
         right=((-3.6, -6.4, 12.4), (-2.6, -9.8, 13.8)), left=((6, 4, 11), (5.4, 3, 8)),
         tail=((0, 7, 2), (2, 11, 0), (2, 13, 5)),
         arc=((-3, -9, 16), (-3, -16, 16), (-3, -18.6, 9), (-2.4, -12, 2.4))),
    Pose(hip=(0.3, 0.4, 7.4), turn=(-3, 24, 0), look=(-7, 2, 0), width=1.8,
         legs=(((-2.4, -6.4, 9.8), (-2.2, -8.8, 7.8), (0, -0.85, 0.35)), None),
         right=((-4.6, -4.8, 12.4), (-3, -8.2, 14.4)), left=((6.2, 3, 10.8), (5.6, 2, 7.8)),
         tail=((0, 7, 1), (2, 10, 0), (2, 12, 3)),
         arc=((-2, -13, 11.4), (-2, -13.6, 10.4), (-2, -13.6, 8.8), (-2, -13, 7.6))),
)

# Behind him the marks hang nearer the camera to stay beside the crown.
_BEHIND = tuple((-x, y + 8, z - 1) for x, y, z in _TICKS)
_WALK = tuple(f"walk_{i}" for i in range(4))
_IDLE, _KI = ("idle_0", "idle_1"), ("ki_blast_0", "ki_blast_1", "ki_blast_2")
_HURT = tuple(f"hurt_{i}" for i in range(4))
_DIRECTIONS = {
    1: (_WALK, _WALK, _WALK, _WALK[2:] + _WALK[:2]),
    2: (_HURT, _strike("flinch", (replace(FINAL["hurt_0"], ticks=_BEHIND),
                                 replace(FINAL["hurt_1"], ticks=_BEHIND[2:4])))
        + ("recover_1", "hurt_3"), _HURT, _HURT),
    5: (_KI, ("overhead_r_0", *_strike("ki_high", (_UP, replace(_UP, mirror=True)), start=1)), _KI,
        _strike("ki_east", (_AIM,), True) + ("ki_blast_2", "ki_blast_1")),
}
for _anim, _hand, _side, _front, _back in (
        (6, "r", _SLASH, _LOW, _HIGH), (7, "l", _JAB, _LOW, _HIGH), (8, "", _THRUST, _SWEEP, _AXE)):
    _low, _far, _wide = {"r": ("punch_r", "overhead_r", "slash"), "l": ("punch_l", "overhead_l", "jab"),
                         "": ("kick", "axe_kick", "side_kick")}[_hand]
    # The east drawings mirror the west, so the open side of the body stays in view.
    _DIRECTIONS[_anim] = (_strike(_low, _front, _hand == "l"), _strike(_far, _back, _hand == "l"),
                          _strike(_wide, _side), _strike(_wide + "_east", _side, True))
POSES = {"frieza_final": FINAL, "mecha_frieza": MECHA}
BY_CID = {
    48: ({0: _IDLE}, _DIRECTIONS),
    49: ({0: _IDLE, 1: _WALK, 3: tuple(f"ko_{i}" for i in range(4)), 5: _KI}, {}),
}


def _unit(v):
    return np.asarray(v) / np.linalg.norm(v)


def _curve(points, count):
    a, b, c, d = np.asarray(points, dtype=float)
    for t in np.linspace(0, 1, count + 1):
        u = 1 - t
        yield t, u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d


def _targets(p):
    """Mirror the limb targets, leaving one-sided plating and the smirk on their own side."""
    if not p.mirror:
        return p

    def flip(points):
        return points and tuple((-x, *rest) for x, *rest in points)

    return replace(p, hip=(-p.hip[0], *p.hip[1:]), turn=(p.turn[0], -p.turn[1], -p.turn[2]),
                   look=(p.look[0], -p.look[1], -p.look[2]), right=flip(p.left), left=flip(p.right),
                   legs=(flip(p.legs[1]), flip(p.legs[0])), stride=-p.stride, tail=flip(p.tail), arc=flip(p.arc),
                   ticks=flip(p.ticks), palm=-p.palm)


def _tone(d, material, curv_k=0.3):
    return shade(d, material, TONES.get(material, (0.5, 0, -0.5)), (-0.3, -0.16, 0.94), curv_k)


class Frieza(Volume):
    def __init__(self, pose, mecha):
        super().__init__((72, 100, 88))
        self.p, self.mecha = pose, mecha

    @staticmethod
    def paint(col, d, material):
        color = _tone(d, material) if isinstance(material, tuple) else material
        np.copyto(col, color, where=d <= 0, casting="unsafe")

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z - HIP), self.p.turn))

    def local(self, center, radius, turn, pivot):
        col, x, y, z = self.region(center, (radius,) * 3)
        return col, *_inv_transform(x, y, z, center, turn, pivot)

    def head(self):
        p = self.p
        neck = self.body(0, -0.2, NECK)
        center = np.add(neck, _fwd_rotate((0, 0, 6), p.look))
        col, x, y, z = self.local(center, 9, p.look, (0, 0, NECK + 6))
        ax = np.abs(x)
        skull = sd_ellipsoid(x, y, z, 0, 0.1, 20.2, 5.15, 5.1, 5.5)
        cheeks = sd_ellipsoid(x, y, z, 0, -0.55, 17.9, 4.95, 4.7, 2.7)
        chin = sd_ellipsoid(x, y, z, 0, -1.7, 15.9, 2.9, 3.1, 1.5)
        face = smin(smin(skull, cheeks, 0.8), chin, 0.9)
        # Each eye lies on a facet between the nose and the temple. The front and the
        # profile then see the same narrow pupil.
        facet = (0.73 * (ax - 0.7) - 5.1 - y) / 1.24
        face = np.maximum(face, facet - 0.6 * np.maximum(np.abs(z - 18.2) - 1.9, 0))
        color = _tone(face, SKIN)
        # The muzzle under the eyes is blue, and creases run out from the brow to the ears.
        color = put(color, (y < -3) & (ax < 0.7) & (np.abs(z - 16.1) < 0.3), P["FW_2"])
        if self.mecha:
            color = self.half_mask(face, x, y, z, color)
        color = self.expression(x, y, z, color)
        self.paint(col, face, color)
        # The cap dips to a peak in front and behind, and lifts over the ears.
        edge = 20.6 + 0.55 * ax
        cap = np.maximum(sd_ellipsoid(x, y, z, 0, 0.25, 21.4, 5.65, 5.65, 5.45), edge - z)
        glow = 0.147 * (z - 21.4) + 0.097 * np.abs(y) - 0.04 * x
        color = np.where(glow > 0.92, P["FP_SH"], P["FP_DEEP"])
        color = put(color, np.abs(x + 1.5 - 0.35 * (z - 23)) < 1.7, P["FP_SH"])
        color = put(color, (glow > 0.8) & (np.abs(x + 1.1 - 0.4 * (z - 24)) < 1.3), P["FP_MID"])
        color = put(color, (glow > 0.87) & (np.abs(x + 0.9 - 0.4 * (z - 24)) < 0.8), P["FP_HI"])
        color = put(color, (x > 1.3) & (np.abs(z - 23.4 - 0.4 * x) < 0.6), P["FP_SH"])
        if self.mecha:
            color = self.half_cap(cap, x, y, z)
        self.paint(col, cap, color)
        for side in (-1, 1):
            ear = sd_ellipsoid(x, y, z, 4.9 * side, 0.1, 18.7, 1.5, 2.05, 2.2)
            ring = np.hypot(y - 0.1, (z - 18.7) * 0.9)
            tone = np.where(ring < 0.85, P["FW_1"], np.where(ring < 1.45, P["FW_3"], P["WHITE_HI"]))
            if self.mecha and side < 0:
                tone = np.where(ring < 0.85, P["MF_ORANGE"], np.where(ring < 1.45, P["NG_5"], P["FW_1"]))
            self.paint(col, ear, tone)

    def expression(self, x, y, z, color):
        ax, front, expr = np.abs(x), y < -1.6, self.p.expr
        metal = (x < 0) & self.mecha
        lid = 18 + 0.5 * (np.minimum(ax, 2.8) - 0.8)
        if expr == "shock":
            eye = front & (((ax - 1.95) / 1.6)**2 + ((z - 17.9) / 1.75)**2 < 1)
            color = put(color, eye, P["EYE_WHITE"])
            color = put(color, eye & (np.abs(ax - 1.25) < 0.75) & (np.abs(z - 17.7) < 0.95), P["EYE_PUPIL"])
            color = put(color, eye & metal & (np.abs(ax - 1.25) < 0.75) & (z > 17.2) & (z < 18.2), P["EYE_GLOW_RED"])
            return put(color, front & ((x / 1.7)**2 + ((z - 15.2) / 0.62)**2 < 1), P["HAIR_DEEP"])
        closed = expr in ("blink", "wince")
        if closed:
            bend = 0.35 * (ax - 1.6) if expr == "wince" else 0.12 * (ax - 1.8)**2
            color = put(color, front & (ax > 0.6) & (ax < 3.5) & (np.abs(z - 17 - bend) < 0.34), P["NG_6"])
        else:
            eye = front & (ax > 0.45) & (ax < 3.7) & (z < lid) & (z > 16.2 + 0.12 * (ax - 1.5)**2)
            color = put(color, eye, P["EYE_WHITE"])
            color = put(color, eye & (ax > 1) & (ax < 2) & (z > 16.85), P["EYE_PUPIL"])
            color = put(color, front & (ax > 2) & (ax < 3.5) & (np.abs(z - 16 - 0.4 * (ax - 1.5)) < 0.3), P["FW_2"])
            color = put(color, eye & metal & (ax > 1) & (ax < 2) & (z > 17) & (z < 18), P["EYE_GLOW_RED"])
        brow = front & (ax > 0.35) & (ax < 4) & (np.abs(z - lid - 0.25) < 0.35)
        color = put(color, brow, P["FW_3" if closed else "NG_6"])
        if not closed:
            crease = front & (ax > 2.2) & (ax < 4) & (np.abs(z - lid - 1.05) < 0.33)
            color = put(color, crease & ~metal, P["FW_3"])
        if expr == "wince":
            return put(color, front & (ax < 1.5) & (np.abs(z - 15.1) < 0.5), P["NG_6"])
        # Only his left corner of the mouth curls.
        smirk = 15.1 + 0.28 * np.maximum(x, 0)**1.6
        return put(color, front & (x > -1.2) & (x < 1.9) & (np.abs(z - smirk) < 0.3), P["NG_5"])

    @staticmethod
    def half_mask(face, x, y, z, color):
        metal = _tone(face, CHROME)
        metal = put(metal, (z < 16.3) & (y < 2.6), _tone(face, NAVY))
        metal = put(metal, (np.abs(z - 16.5) < 0.28) | (np.abs(y - 2.6) < 0.27), P["NG_5"])
        metal = put(metal, (y < 1) & (z > 18.7) & (z < 20.2), _tone(face, NAVY))
        metal = put(metal, (x < -2.4) & (x > -3.4) & (z < 16) & (y < 0), P["FW_1"])
        return put(color, x < -0.45, metal)

    @staticmethod
    def half_cap(cap, x, y, z):
        """Navy glass and steel over his right eye, a brass plate with lamps over the left."""
        color = _tone(cap, CHROME)
        color = put(color, (np.abs(y - 3.2) < 0.27) | (np.abs(x) < 0.27), P["NG_5"])
        color = put(color, (y < 3) & (x < 0.6), _tone(cap, NAVY))
        plates = (y < 2.6) & (x < -2.7) & (np.abs(np.mod(z, 2) - 1) > 0.3)
        color = put(color, plates, P["FW_1"])
        color = put(color, plates & (y < -2), P["WHITE_HI"])
        color = put(color, (y < 1) & (np.abs(x + 0.9) < 0.5) & (z > 23), P["FW_2"])
        brass = (x > 0.6) & (y < 3.4)
        color = put(color, brass, _tone(cap, BRASS))
        for cx, cz, lamp in ((1.6, 25.6, "MF_ORANGE"), (3.7, 24.6, "GINGER_HI"), (2.4, 23.3, "GINGER_HI")):
            color = put(color, brass & (y < 0) & ((x - cx)**2 + (z - cz)**2 < 0.75), P[lamp])
        color = put(color, brass & (np.abs(y - 0.8) < 0.8) & (z > 23) & (z < 24.6), P["MF_ORANGE"])
        return put(color, (x > 0.3) & (z < 21.7 + 0.55 * np.abs(x)) & (y < 2.4), P["MF_NAVY"])

    def torso(self):
        at = self.body
        center = at(0, 0, 11)
        col, x, y, z = self.local(center, 8, self.p.turn, (0, 0, 11))
        ax = np.abs(x)
        chest = sd_ellipsoid(x, y, z, 0, 0.1, 12.7, 4.05, 2.7, 2.6)
        waist = sd_capsule(x, y, z, 0, 0, 8, 0, 0, 11.5, 2.45, 2.7)
        pelvis = sd_ellipsoid(x, y, z, 0, 0, 7.5, 3.05, 2.4, 1.9)
        body = smin(smin(chest, waist, 0.9), pelvis, 0.8)
        color = _tone(body, SKIN)
        ahead = y < -0.7
        # Pectorals, ribs and the paired lines down his back.
        pecs = np.abs(z - 11.5 - 0.1 * ax**2) < 0.3
        color = put(color, ahead & pecs & (ax > 1.4), P["FW_2"])
        color = put(color, ahead & (np.abs(z - 9.3) < 0.27) & (ax < 2.2) & (ax > 0.5), P["FW_1"])
        color = put(color, (y > 0.7) & (np.abs(ax - 1.4 - 0.3 * np.abs(z - 11.6)) < 0.3) & (z > 9.4), P["FW_2"])
        gem = ahead & (ax < 0.45 + 0.52 * (z - 9.9)) & (ax < 1.4) & (z < 12.9)
        if self.mecha:
            metal = _tone(body, CHROME)
            metal = put(metal, np.abs(z - 9.9) < 0.6, _tone(body, JOINT))
            metal = put(metal, (np.abs(ax - 2.6) < 0.27) & (z > 10.4), P["NG_5"])
            metal = put(metal, (x > 0.6) & (z < 10.6) & (z > 7.4) & (y < 1.6), _tone(body, NAVY))
            metal = put(metal, (x > 1) & (np.abs(z - 15.4 + 0.72 * x) < 0.8), P["MF_NAVY"])
            belt = (z < 8.9) & (z > 7.2) & (x < 0.6)
            color = put(metal, belt, _tone(body, BRASS))
            color = put(color, ahead & ((x + 0.7)**2 + (z - 8.3)**2 < 0.6), P["GINGER_HI"])
        color = put(color, gem, _tone(body, GEM))
        self.paint(col, body, color)
        self.bar(at(0, 0, 13.6), at(0, -0.2, NECK + 1), 1.7, JOINT if self.mecha else ramp(
            "FW_1", "FW_2", "FW_3", "NG_5"))

    def arm(self, side, joints):
        elbow, hand = map(np.array, joints)
        shoulder = self.body(4 * side, 0, 13.1)
        brass = self.mecha and side > 0
        limb = CHROME if self.mecha else SKIN
        self.bar(shoulder, elbow, 1.42, limb, 1.2)
        along = _unit(hand - elbow)
        wrist = hand - 0.9 * along
        self.bar(elbow, wrist, 1.2, limb, 1.02)
        cap = self.body(4.35 * side, 0, 13.55)
        self.oval(cap, (1.95, 2.1, 1.75), BRASS if brass else GEM)
        if self.mecha:
            self.oval(elbow, (1.5, 1.5, 1.5), JOINT if brass else BRASS)
            for t in (0.4, 0.75):
                ring = elbow + t * (wrist - elbow)
                self.bar(ring, ring + 0.2 * along, 1.32, NAVY if brass else P["NG_5"])
            if brass:
                self.oval(self.body(4.6, -1.3, 14.2), (0.8, 0.9, 0.7), P["MF_ORANGE"])
                self.bar(self.body(3.2, -1.2, 12.4), self.body(6, -0.4, 11.4), 1.05, NAVY)
            else:
                self.oval(elbow + (0.5 * side, -1.05, 0), (0.6, 0.6, 0.6), P["GINGER_HI"])
        else:
            self.bar(elbow + 0.25 * along, wrist - 0.35 * along, 1.48, GEM, 1.32)
        self.oval(hand, (1.25, 1.2, 1.25), limb)
        if self.p.palm == side:
            for i in (-1, 0, 1):
                self.bar(hand + (0.8 * i, -0.2, 0.7), hand + (1.15 * i, -0.4, 3.5 - 0.5 * abs(i)), 0.66, limb, 0.5)
            self.bar(hand, hand + (-side * 2, -0.4, 0.9), 0.62, limb, 0.5)
        else:
            self.oval(hand + (-0.8 * side, -0.6, 0.3), (0.6, 0.6, 0.65), limb)

    def leg(self, side, targets):
        p = self.p
        hip = self.body(1.75 * side, 0, 7.1)
        if targets is None:
            y = side * p.stride
            ankle = np.array((side * p.width, y, 1.7))
            bend = HIP - p.hip[2]
            knee = np.array((side * (0.5 * p.width + 1.1 + 0.3 * bend), 0.5 * y - 0.6 - 0.9 * bend,
                             4.5 - 0.35 * bend))
            toes = (0.3 * side, -1, -0.24)
        else:
            knee, ankle, toes = map(np.array, targets)
        limb = CHROME if self.mecha else SKIN
        self.bar(hip, knee, 1.78, limb, 1.42)
        self.bar(knee, ankle, 1.38, limb, 1.12)
        along = ankle - knee
        if self.mecha:
            self.bar(hip + 0.45 * (knee - hip), knee, 1.78, BRASS, 1.6)
            self.oval(knee + (0, -1.2, 0.5), (0.75, 0.7, 0.7), P["MF_ORANGE"])
            self.bar(knee + 0.45 * along, knee + 0.6 * along, 1.45, GEM if side > 0 else JOINT)
        else:
            self.bar(knee + 0.22 * along, knee + 0.72 * along, 1.62, GEM, 1.48)
        aim = _unit(toes)
        across = _unit(np.cross(aim, (0, 0.25, 1)))
        heel = ankle + ((0, 0.2, -0.55) if targets is None else 0.3 * aim)
        self.oval(heel, (1.35, 1.45, 1.15), limb)
        for i in (-1, 0, 1):
            toe = heel + aim * (2.5 - 0.35 * abs(i)) + across * 1.05 * i
            self.bar(heel + 0.5 * i * across, toe, 0.8, limb, 0.6)
            self.oval(toe + 0.4 * aim, (0.42, 0.42, 0.42), P["NG_5" if self.mecha else "FW_3"])

    def tail(self):
        start = self.body(0, 1.7, 7.6)
        prev = start
        for t, pos in _curve((start, *self.p.tail), 26):
            r = 1.5 - 0.85 * t
            pos[2] = max(pos[2], r)
            if self.mecha:
                self.bar(prev, pos, r, JOINT if round(26 * t) % 4 == 0 else CHROME)
            else:
                self.bar(prev, pos, r, SKIN if t < 0.86 else ramp("FW_1", "FW_2", "FW_3", "FW_3"))
            prev = pos

    def effects(self):
        prev = None
        for t, pos in _curve(self.p.arc, 42) if self.p.arc else ():
            if prev is not None:
                length = np.linalg.norm(np.subtract(self.p.arc[0], self.p.arc[-1]))
                self.bar(prev, pos, 0.36 + min(1.1, 0.07 * length) * (4 * t * (1 - t))**2, P["WHITE_HI"])
            prev = pos
        for point in self.p.ticks:
            self.oval(point, (0.55, 0.55, 0.55), P["WHITE_HI"])

    def cleave(self):
        """The sword cut: a white line, then the halves fall away from it above the hips."""
        stage, mid = self.p.split, self.col.shape[2] // 2
        if stage == 1:
            solid = self.col[:, :, mid - 1:mid + 1].any(axis=2)
            solid[:10] = False
            shell = solid & ~np.roll(solid, 1, axis=1)
            for x in (mid - 1, mid):
                for shift in (0, 1):
                    self.col[:, :, x][np.roll(shell, -shift, axis=1)] = P["WHITE_HI"]
            return
        # Seen from the side, the cut shows steel ribs and a few live wires.
        core = np.full(self.col.shape[:2], P["HAIR_DEEP"], dtype=np.uint8)
        core[::7] = P["NG_5"]
        core[::9, ::5] = P["MF_ORANGE"]
        out = np.zeros_like(self.col)
        for z, layer in enumerate(self.col):
            gap = 1 if stage == 2 else round(3 + 0.1 * z)
            if stage == 2 and z < 11:
                gap = 0
            left, right = layer[:, :mid].copy(), layer[:, mid:].copy()
            if gap and (stage == 2 or z >= 11):
                for part, faces, edge in ((left, left[:, -2:], -1), (right, right[:, :2], 0)):
                    faces[faces > 0] = P["HAIR_DEEP"]
                    deep = np.convolve(part[:, edge] > 0, np.ones(5), "same") == 5
                    part[deep, edge] = core[z, deep]
            out[z, :, :mid - gap] = left[:, gap:]
            out[z, :, mid + gap:] = right[:, :mid - gap]
            if gap and 8 <= z < 14:
                bridge = layer[:, mid - 1] > 0
                out[z, bridge, mid - gap:mid + gap] = P["NG_6"]
        self.col = out


def build(char_name, pose_name):
    pose = _targets(POSES[char_name][pose_name])
    model = Frieza(pose, char_name == "mecha_frieza")
    model.tail()
    for side, leg, arm in zip((-1, 1), pose.legs, (pose.right, pose.left), strict=True):
        model.leg(side, leg)
        model.arm(side, arm)
    model.torso()
    model.head()
    if pose.split:
        model.cleave()
    model.effects()
    return clean_isolated(model.col)
