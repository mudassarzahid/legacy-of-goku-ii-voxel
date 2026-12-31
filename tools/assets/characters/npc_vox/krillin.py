"""Krillin (CharacterDef 76). Joint targets are in field pixels, facing -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    cel_ramp_4, sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, sdf_light_and_crease, smin,
)

GI_ORG = ramp("GI_ORG_HI", "GI_ORG_MID", "GI_ORG_SH", "GI_ORG_DEEP")
GI_BLUE = ramp("BLUE_HI", "JEAN_MID", "JEAN_SH", "JEAN_DEEP")
BOOT_BLUE = ramp("CB_MID", "JEAN_MID", "JEAN_SH", "JEAN_DEEP")
# Overhead-biased light keeps the bald dome and orange gi bright from behind too.
LIGHT = (-0.20, -0.18, 0.96)


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (-2, 0, 0)
    right: tuple = ((-5.0, 0.1, 11.4), (-5.3, -0.3, 8.6))
    left: tuple = ((5.0, 0.1, 11.4), (5.3, -0.3, 8.6))
    spread: float = 2.4
    stride: float = 0.35
    step: float = 0.0
    drop: float = 0.0
    shift: float = 0.0
    r_leg: tuple = ()
    l_leg: tuple = ()
    expr: str = "open"
    wind: float = 0.0
    marks: int = 0
    marks_x: int = -1
    arc: tuple = ()
    arc_r: tuple = (0.34, 0.90, 0.34)
    palm: int = 0
    mirror: bool = False
    fly: tuple = ()
    ko: int = 0


def _walk(side, passing):
    # Positive stride leads with the right boot (-X) and swings the left arm forward.
    if passing:
        return Pose(turn=(4, -4, -1), look=(-2, 0, 1), spread=2.1, stride=0.35, step=1.45, drop=-0.25,
                    shift=-0.35, right=((-4.9, -0.9, 11.4), (-5.0, -1.9, 8.9)),
                    left=((5.0, 1.0, 11.4), (5.1, 1.8, 8.8)), wind=-0.35, mirror=side < 0)
    return Pose(turn=(7, -12, -2), look=(-2, -2, 1), spread=2.15, stride=3.75, drop=0.7,
                right=((-4.9, 1.8, 10.8), (-5.1, 3.5, 8.6)),
                left=((4.9, -2.3, 11.1), (4.4, -4.6, 10.6)), wind=0.85, mirror=side < 0)


# Idle keeps planted feet and near-identical bounds while blinking and shifting weight.
POSES = {
    "idle_0": Pose(turn=(0, 0, 0), look=(-2, 0, 0), stride=0.4),
    "idle_1": Pose(turn=(2, -2, 1), look=(2, -2, 1), stride=0.4, expr="blink", wind=0.25,
                   right=((-5.0, -0.35, 11.4), (-5.3, -0.95, 8.8)),
                   left=((5.0, 0.35, 11.4), (5.3, 0.25, 8.65))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}

# Anim 2 (recoil) & Anim 3 (KO): S/N twist in place, W/E hop back and reuse frames 0-1 for KO.
_FALL_0 = Pose(turn=(-12, 8, 3), look=(-10, -4, 4), spread=2.5, stride=-1.0, drop=0.25, expr="wince",
               marks=1, wind=-0.8, right=((-4.8, -1.8, 11.6), (-3.8, -4.9, 12.9)),
               left=((5.2, 1.2, 10.8), (5.1, 1.6, 8.3)))
_FALL_1 = Pose(turn=(10, 14, -4), look=(4, 52, -4), spread=2.4, stride=0.0, drop=1.25, expr="wince",
               marks=2, wind=-1.1, right=((-4.6, -2.8, 11.5), (-3.8, -6.4, 13.7)),
               left=((5.3, 1.8, 9.8), (5.3, 2.6, 6.8)),
               l_leg=((2.5, -4.7, 9.2), (2.4, -4.5, 5.2), (0.0, -1.4, -0.7), False))
_STAGGER_2 = Pose(turn=(6, 6, 0), look=(2, 0, 0), spread=2.7, stride=-1.4, drop=0.5, expr="wince",
                  wind=-0.3, right=((-4.9, -1.4, 11.1), (-4.0, -4.1, 11.9)),
                  left=((5.1, 0.8, 10.9), (4.8, -0.5, 8.6)))
_KO_0 = Pose(ko=1, expr="wince", wind=-0.8)
_KO_1 = Pose(ko=2, expr="wince", wind=-0.6)

POSES.update({
    "hurt_0": Pose(turn=(4, 8, 1), look=(1, 3, 1), spread=3.0, stride=0.5, drop=0.5, expr="wince", wind=0.35,
                   right=((-5.1, -0.7, 10.9), (-4.8, -2.3, 8.7)), left=((5.1, -0.5, 10.9), (4.9, -2.0, 8.8))),
    "hurt_1": Pose(turn=(10, -46, 4), look=(4, -52, 6), spread=3.4, stride=1.1, drop=1.35, expr="wince",
                   marks=1, wind=1.4, right=((-4.2, -2.6, 10.2), (-2.2, -5.0, 9.8)),
                   left=((5.4, 2.4, 11.0), (7.0, 2.8, 11.4))),
    "hurt_2": Pose(turn=(12, -8, -2), look=(8, -4, -2), spread=3.3, stride=0.7, drop=1.2, expr="wince",
                   marks=2, wind=-0.5, right=((-4.8, -1.4, 10.2), (-4.2, -3.4, 8.9)),
                   left=((4.8, -1.4, 10.2), (4.2, -3.4, 8.9))),
    "hurt_3": Pose(turn=(2, 0, 0), look=(0, 0, 0), spread=2.65, stride=0.25, drop=0.15,
                   right=((-5.0, -0.3, 11.2), (-5.2, -1.0, 8.6)), left=((5.0, -0.3, 11.2), (5.2, -1.0, 8.6))),
    "fall_0": _FALL_0, "fall_1": _FALL_1, "stagger_2": _STAGGER_2,
    "fall_m_0": replace(_FALL_0, mirror=True), "fall_m_1": replace(_FALL_1, mirror=True),
    "stagger_m_2": replace(_STAGGER_2, mirror=True),
    "ko_0": _KO_0, "ko_1": _KO_1, "ko_m_0": replace(_KO_0, mirror=True), "ko_m_1": replace(_KO_1, mirror=True),
    # Anim 4: startled alarm / cheer with raised arched brows and white burst ticks.
    "cheer_0": Pose(look=(-3, 0, 0), spread=2.5, stride=0.1, expr="alarm"),
    "cheer_1": Pose(turn=(-4, 0, 0), look=(-7, 0, 0), spread=2.6, stride=0.0, drop=-0.35, expr="alarm",
                    marks=1, wind=0.5, right=((-5.7, 0.9, 16.4), (-5.7, 2.0, 23.0)),
                    left=((5.7, 0.9, 16.4), (5.7, 2.0, 23.0))),
    "cheer_2": Pose(turn=(2, 0, 0), look=(-2, 0, 0), spread=2.5, stride=0.1, drop=0.15, expr="alarm",
                    marks=2, wind=-0.25),
    "cheer_3": Pose(turn=(-5, 2, 0), look=(-8, 0, 1), spread=2.6, stride=0.0, drop=-0.45, expr="alarm",
                    wind=0.35, right=((-5.8, 0.8, 16.7), (-5.8, 1.8, 23.5)),
                    left=((5.8, 0.8, 16.7), (5.8, 1.8, 23.5))),
})
# Facing north puts the alarm burst ticks on +X so they stay at the upper left of the frame.
POSES["cheer_n_1"] = replace(POSES["cheer_1"], marks_x=1)
POSES["cheer_n_2"] = replace(POSES["cheer_2"], marks_x=1)

# Anim 5 (ki blast): front thrusts forward-down, rear reaches overhead, profile lunges palm-out.
_KI_SIDE = (
    # Yaw -54 exposes the back turtle emblem in profile while the right shoulder swings back cleanly.
    Pose(turn=(6, -54, 0), look=(-2, -16, 0), spread=2.4, stride=-3.5, drop=0.75, wind=0.8,
         right=((-2.4, 5.2, 14.5), (-1.6, 6.2, 18.8)), left=((2.6, -4.6, 10.6), (1.4, -7.2, 10.2))),
    Pose(turn=(12, 24, 0), look=(-2, 12, 0), spread=2.4, stride=3.8, drop=1.1, palm=-1, wind=1.4,
         right=((-3.6, -5.2, 12.2), (-2.6, -10.5, 12.5)), left=((5.2, 2.6, 11.0), (5.0, 5.2, 9.5))),
    Pose(turn=(12, -38, 0), look=(-2, -16, 0), spread=2.4, stride=-3.8, drop=1.1, palm=1, wind=1.4,
         right=((-5.2, 2.6, 11.0), (-5.0, 5.2, 9.5)), left=((3.6, -5.2, 12.2), (2.6, -10.5, 12.5))),
)
_KI_F1 = Pose(turn=(16, 14, 0), look=(2, 4, 0), spread=4.0, stride=1.4, drop=2.1, palm=-1, wind=1.1,
              right=((-4.3, -4.6, 9.2), (-4.0, -9.2, 6.2)), left=((4.6, -2.0, 10.8), (3.0, -4.5, 12.0)))
_KI_U1 = Pose(turn=(-4, 10, -2), look=(-6, 0, 0), spread=3.2, stride=1.2, drop=0.4, palm=-1, wind=0.9,
              right=((-4.8, -1.2, 17.8), (-4.2, -2.0, 25.0)), left=((4.9, -0.6, 10.6), (4.2, -2.4, 9.2)))
POSES.update({
    "ki_blast_0": Pose(turn=(4, -18, 0), look=(-2, -6, 0), spread=3.1, stride=-1.8, drop=0.5, palm=-1,
                       right=((-6.6, -0.5, 13.8), (-8.4, -2.6, 15.6)), left=((4.8, -1.6, 10.6), (2.6, -4.0, 10.6))),
    "ki_blast_1": _KI_F1, "ki_blast_2": replace(_KI_F1, wind=-1.1, mirror=True),
    "ki_up_0": Pose(turn=(4, -14, 0), look=(-2, 0, 0), spread=3.2, stride=-1.4, drop=0.6,
                    right=((-5.8, -0.4, 11.4), (-6.3, -2.2, 12.6)), left=((4.8, -1.4, 10.8), (3.2, -3.4, 10.6))),
    "ki_up_1": _KI_U1, "ki_up_2": replace(_KI_U1, wind=-0.9, mirror=True),
})

# Anim 6 (chop): low front sweep, rear overhead crown arc, profile flat-then-downward chop.
_CHOP_FRONT = (
    Pose(turn=(2, -24, 2), look=(-2, -6, 0), spread=3.1, stride=-1.6, drop=0.4,
         right=((-6.6, -0.2, 13.8), (-8.8, -2.0, 15.6)), left=((4.8, -1.8, 10.8), (2.8, -4.2, 11.2))),
    Pose(turn=(16, 14, -3), look=(2, 2, -2), spread=3.8, stride=1.6, drop=1.8, wind=1.6,
         right=((-5.2, -3.6, 8.6), (-5.0, -6.2, 4.6)), left=((4.8, -1.5, 11.4), (3.2, -4.0, 12.6)),
         arc=((-10.2, -1.8, 17.5), (-11.6, -5.8, 6.8), (-6.8, -6.8, 1.8)), arc_r=(0.38, 0.96, 0.36)),
    Pose(turn=(18, 38, 2), look=(0, 8, 0), spread=4.0, stride=1.2, drop=2.2, wind=1.1,
         right=((-1.8, -5.2, 7.6), (2.2, -6.2, 4.6)), left=((5.2, 2.0, 10.6), (5.0, -0.2, 9.4)),
         arc=((-10.0, -4.6, 7.4), (-3.5, -8.5, 0.2), (4.8, -7.8, 2.2)), arc_r=(0.38, 0.96, 0.36)),
    Pose(turn=(8, 44, 2), look=(-2, 8, 1), spread=3.9, stride=1.0, drop=1.2, wind=-0.3,
         right=((-0.8, -4.8, 9.6), (3.6, -5.6, 9.4)), left=((5.0, 1.8, 10.8), (4.8, -0.4, 9.2)),
         arc=((3.0, -7.2, 2.4), (5.2, -6.6, 3.6), (6.6, -6.0, 5.6)), arc_r=(0.32, 0.72, 0.28)),
)
_CHOP_REAR = (
    Pose(turn=(2, -16, 0), look=(-2, 0, 0), spread=3.2, stride=-1.4, drop=0.4,
         right=((-6.0, 0.6, 11.2), (-7.0, -1.0, 10.2)), left=((4.8, -1.2, 10.8), (3.6, -3.4, 10.6))),
    Pose(turn=(-6, -12, -3), look=(-4, -4, 0), spread=3.0, stride=1.2, step=-1.4, drop=0.2, wind=1.5,
         right=((-5.2, -0.6, 18.4), (-4.4, -1.6, 26.0)), left=((4.8, -1.2, 11.2), (3.8, -3.2, 10.0)),
         arc=((-8.8, 1.0, 7.6), (-11.6, -0.8, 18.4), (-6.0, -2.0, 27.0)), arc_r=(0.38, 0.98, 0.36)),
    Pose(turn=(6, 22, 3), look=(-2, 6, 0), spread=3.2, stride=1.6, drop=0.5, wind=1.0,
         right=((-2.4, -2.8, 19.6), (0.8, -3.6, 26.2)), left=((5.0, 1.4, 10.6), (4.6, -1.0, 9.0)),
         arc=((-9.2, -1.4, 22.4), (-0.6, -3.4, 29.8), (7.6, -4.6, 25.0)), arc_r=(0.38, 0.98, 0.36)),
    Pose(turn=(6, 36, 2), look=(-2, 8, 0), spread=3.2, stride=1.6, drop=0.5, wind=-0.3,
         right=((-0.6, -4.2, 15.2), (6.6, -3.2, 16.8)), left=((4.8, 1.4, 10.8), (4.4, -1.2, 9.2)),
         arc=((5.6, -4.4, 25.2), (7.6, -4.0, 24.6), (8.8, -3.4, 23.2)), arc_r=(0.32, 0.72, 0.28)),
)
_CHOP_SIDE = (
    # High slender streak past the near side (+X) so it trails behind the head cleanly in profile.
    Pose(turn=(8, 26, 0), look=(-2, 8, 0), spread=2.3, stride=1.6, step=-1.5, drop=0.4, wind=1.7,
         right=((-3.6, -5.4, 13.4), (-2.6, -11.0, 14.0)), left=((4.8, 2.2, 11.2), (4.4, -0.4, 9.8)),
         arc=((3.8, 7.2, 17.0), (3.4, -0.5, 18.0), (-1.8, -11.4, 15.6)), arc_r=(0.24, 0.56, 0.28)),
    Pose(turn=(16, 22, -2), look=(2, 6, 0), spread=2.4, stride=3.8, drop=1.4, wind=1.2,
         right=((-4.0, -5.2, 10.4), (-3.2, -9.2, 7.6)), left=((5.0, 2.4, 10.4), (4.8, 4.4, 8.8)),
         arc=((-2.0, -6.2, 17.8), (-1.6, -14.8, 11.4), (-2.6, -9.2, 6.2)), arc_r=(0.40, 1.04, 0.38)),
    Pose(turn=(8, 10, 0), look=(0, 2, 0), spread=2.5, stride=3.4, drop=0.8, wind=-0.3,
         right=((-4.4, -3.0, 10.0), (-3.6, -6.2, 7.8)), left=((5.0, 1.8, 10.6), (4.8, 0.2, 8.8)),
         arc=((-2.8, -11.2, 7.2), (-2.8, -9.2, 5.2), (-3.6, -6.8, 6.2)), arc_r=(0.30, 0.72, 0.26)),
)


def _add_seq(stem, seq, mirror=False):
    for i, pose in enumerate(seq):
        POSES[f"{stem}_{i}"] = replace(pose, mirror=mirror)


_add_seq("ki_side", _KI_SIDE)
_add_seq("ki_side_m", _KI_SIDE, True)
_add_seq("punch_r", _CHOP_FRONT)
_add_seq("overhead", _CHOP_REAR)
_add_seq("chop", _CHOP_SIDE)
_add_seq("chop_m", _CHOP_SIDE, True)

# Anim 12 (flight): front shows boots above crown, rear foreshortens boots below back emblem.
for _i, (_bob, _wave, _beat) in enumerate(((0.0, -1.0, -1.0), (0.65, 0.0, 1.0),
                                           (0.95, 1.0, 0.5), (0.3, 0.0, -0.5))):
    POSES[f"fly_{_i}"] = Pose(fly=("side", _bob, _wave, _beat), wind=1.6 + 0.65 * _wave)
    POSES[f"fly_front_{_i}"] = Pose(fly=("front", _bob, _wave, _beat), wind=1.2 + 0.4 * _wave)
    POSES[f"fly_back_{_i}"] = Pose(fly=("back", _bob, _wave, _beat), wind=1.2 + 0.4 * _wave)


def _cyc(stem, n=4):
    return tuple(f"{stem}_{i}" for i in range(n))


_FALL = ("fall_0", "fall_1", "ko_0", "ko_1")
_FALL_M = ("fall_m_0", "fall_m_1", "ko_m_0", "ko_m_1")
_WALK_W = ("walk_2", "walk_3", "walk_0", "walk_1")
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    1: (_cyc("walk"), _cyc("walk"), _WALK_W, _WALK_W),
    2: (_cyc("hurt"), _cyc("hurt"), ("fall_0", "fall_1", "stagger_2", "hurt_3"),
        ("fall_m_0", "fall_m_1", "stagger_m_2", "hurt_3")),
    3: (_FALL, _FALL, _FALL, _FALL_M),
    4: (_cyc("cheer"), ("cheer_0", "cheer_n_1", "cheer_n_2", "cheer_3"), _cyc("cheer"), _cyc("cheer")),
    5: (_cyc("ki_blast", 3), _cyc("ki_up", 3), _cyc("ki_side", 3), _cyc("ki_side_m", 3)),
    6: (_cyc("punch_r"), _cyc("overhead"), ("ki_side_0", "chop_0", "chop_1", "chop_2"),
        ("ki_side_m_0", "chop_m_0", "chop_m_1", "chop_m_2")),
    12: (_cyc("fly_front"), _cyc("fly_back"), _cyc("fly"), _cyc("fly")),
}


def _rig(pose):
    sign = -1 if pose.mirror else 1

    def turn(r):
        return r[0], sign * r[1], sign * r[2]

    if pose.fly:
        mode, bob, wave, beat = pose.fly
        fly_cfg = {
            "back": ((0.0, 0.4, -1.0 + bob * 0.6), (56 + 3 * wave, 0.0, 0.0),
                     (0.0, -0.6, 1.9), (-4 + 3 * wave, 0.0, 0.0), (46, 62, 60)),
            "front": ((0.0, 0.5, -2.0 + bob * 0.6), (90 + 4 * wave, 0.0, 0.0),
                      (0.0, -1.4, 0.3), (-4 + 3 * wave, 0.0, 0.0), (46, 68, 56)),
            "side": ((0.0, 0.5, -0.8 + bob), (85 + 3 * wave, 0.0, 0.0),
                     (0.0, -1.2, -0.3), (4 + 3 * wave, 0.0, 0.0), (46, 72, 56)),
        }
        to, tr, ho, hr, pad = fly_cfg[mode]
        data = _default_pose(torso_offset=to, torso_rot=tr, head_offset=ho, head_rot=hr, grid_pad=pad, expr="open")
    elif pose.ko:
        # Collapse with head at +Y (screen right in West) and face turned toward the camera.
        to, tr, ho, hr, pad = (
            ((0.0, 0.4, -4.6), (76.0, 180.0, 0.0), (0.0, 0.5, 1.1), (-6.0, sign * 84.0, -3.0 * sign), (52, 66, 46))
            if pose.ko == 1 else
            ((0.0, 0.0, -7.8), (88.0, 180.0, 0.0), (0.0, 1.0, 0.1), (-6.0, sign * 85.0, -2.0 * sign), (52, 68, 36))
        )
        data = _default_pose(torso_offset=to, torso_rot=tr, head_offset=ho, head_rot=hr, grid_pad=pad, expr="wince")
    else:
        data = _default_pose(torso_offset=(sign * pose.shift, 0.0, 0.35 - pose.drop), torso_rot=turn(pose.turn),
                             head_rot=turn(pose.look), grid_pad=(64, 68, 70), expr=pose.expr)

    rig = Rig(data, head_k=1.0)
    for i, side in enumerate((-1, 1)):
        direction = sign * side
        shoulder = rig.world_of_torso((side * 3.85, 0.0, 13.7))
        hip = rig.world_of_torso((side * 1.75, 0.0, 8.2))
        if pose.fly:
            mode, bob, wave, beat = pose.fly
            limbs = {
                "back": ((side * 4.8, -1.6, 9.4 + bob * 0.6), (side * 4.0, -4.2, 8.4 + bob * 0.6 + 0.35 * wave),
                         (side * 2.0, 4.7, 9.0 + bob * 0.5 + 0.45 * side * beat),
                         (side * 2.1, 7.6, 7.4 + bob * 0.6 + 0.9 * side * beat), (0.0, 1.6, -1.2 + 0.3 * wave)),
                "front": ((side * 4.9, -3.5, 7.0 + bob * 0.5), (side * 3.6, -5.8, 5.4 + bob * 0.5 + 0.35 * wave),
                          (side * 2.5, 5.0, 10.3 + bob * 0.6 + 0.5 * side * beat),
                          (side * 2.9, 8.0, 12.6 + bob * 0.6 + 1.1 * side * beat), (side * 0.3, 1.2, 1.5 + 0.3 * wave)),
                "side": ((side * 4.3, -2.0, 7.8 + bob), (side * 3.2, -4.5, 6.2 + bob + 0.35 * wave),
                         (side * 1.9, 5.4, 9.7 + bob + 0.45 * side * beat),
                         (side * 2.1, 9.3, 9.9 + bob + 0.95 * side * beat), (0.0, 2.1, -0.35 + 0.45 * wave)),
            }
            elbow, hand, knee, ankle, toe = limbs[mode]
            grounded = False
        elif pose.ko:
            elbow, hand, knee, ankle, toe = (
                ((side * 4.1, 4.2, 4.1), (side * 3.3, 4.9, 1.25), (side * 2.3, -2.6, 2.2),
                 (side * 2.5, -6.4, 2.1), (0.0, -1.6, -0.8)) if pose.ko == 1 else
                ((side * 4.2, 3.6, 1.8), (side * 3.4, 6.2, 1.25), (side * 2.0, -4.2, 2.1),
                 (side * 2.2, -8.0, 1.9), (0.0, -1.6, -0.7))
            )
            grounded = False
        else:
            arm = pose.right if direction < 0 else pose.left
            elbow, hand = [(sign * x, y, z) for x, y, z in arm]
            leg_ovr = pose.r_leg if direction < 0 else pose.l_leg
            if leg_ovr:
                kn, an, to, grounded = leg_ovr
                knee = (sign * kn[0], kn[1], kn[2])
                ankle, toe = (sign * an[0], an[1], an[2]), (sign * to[0], to[1], to[2])
            else:
                lift = max(0.0, direction * pose.step)
                y = direction * pose.stride + lift * 0.7
                knee = (side * (pose.spread + 0.25) + 0.35 * sign * pose.shift,
                        y * 0.55 - 0.65 - 0.45 * pose.drop - 1.5 * lift, 5.3 - 0.55 * pose.drop + lift)
                ankle = (side * pose.spread, y, 2.25 + lift)
                toe, grounded = (side * 0.25, -1.75, -1.05 + 0.45 * lift), lift == 0.0
        rig.arms[i] = shoulder, elbow, hand
        rig.legs[i] = hip, knee, ankle, toe, grounded
    return rig


def _legs_and_boots(rig, pose):
    xyz, col = (rig.X, rig.Y, rig.Z), rig.col
    (hr, _, _, _, _), (hl, _, _, _, _) = rig.legs
    pelvis = sd_capsule(*xyz, hr[0], hr[1], hr[2] - 0.5, hl[0], hl[1], hl[2] - 0.5, 2.05)
    col = put(col, pelvis <= 0, shade(pelvis, GI_ORG, t=(0.30, -0.15, -0.52), light=LIGHT))
    for (hip, knee, ankle, toe, grounded), (boot, _, _) in zip(
            rig.legs, rig.boot_sdfs(r=(1.46, 1.40), cuff=(1.54, 1.56, 1.15)), strict=True):
        pants = smin(sd_capsule(*xyz, *hip, *knee, 2.08, 1.88), sd_capsule(*xyz, *knee, *ankle, 1.86, 1.50), 0.45)
        col = put(col, pants <= 0, shade(pants, GI_ORG, t=(0.30, -0.15, -0.52), light=LIGHT))
        t = Rig.along(*xyz, knee, ankle)
        shaft = sd_capsule(*xyz, *knee, *ankle, 1.62, 1.48)
        boot = smin(boot, np.maximum(shaft, 0.58 - t), 0.22)
        bcol = shade(boot, BOOT_BLUE, t=(0.32, -0.10, -0.45), light=LIGHT)
        along_f = Rig.along(*xyz, ankle, np.add(ankle, toe))
        if grounded:
            bcol = put(bcol, (along_f > 0.52) & (along_f < 0.92) & (rig.Z > 1.35) & (rig.Z < 2.25), P["NG_2"])
            bcol = put(bcol, rig.Z < 0.65, P["HAIR_DEEP"])
        elif not pose.fly:
            bcol = put(bcol, along_f > 1.25, P["JEAN_DEEP"])
        col = put(col, boot <= 0, bcol)
    rig.col = col


def _torso_and_belt(rig, pose):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    tunic = sd_round_box(x, y, z, 0.0, 0.0, 11.9, 3.65, 2.65, 3.55, 1.15)
    neck = sd_capsule(x, y, z, 0.0, 0.0, 13.8, 0.0, 0.0, 16.8, 2.05, 1.95)
    col = put(rig.col, neck <= 0, shade(neck, RAMPS["flesh"], t=(0.24, -0.18, -0.56), light=LIGHT))

    gcol = shade(tunic, GI_ORG, t=(0.30, -0.15, -0.52), light=LIGHT)
    vneck = (y < -1.4) & (z > 13.5) & (ax < 0.65 + 0.42 * (z - 13.6))
    gcol = put(gcol, vneck, P["JEAN_MID"])
    gcol = put(gcol, vneck & (z > 14.3), P["CB_MID"])
    gcol = put(gcol, (y < -2.0) & (z > 10.6) & (z < 14.2) & (np.abs(x + 0.45 * (z - 12.2)) < 0.28), P["GI_ORG_SH"])
    # Small grey front Turtle School badge strictly on his left chest (+X).
    chest_r = np.hypot(x - 1.95, z - 13.35)
    gcol = put(gcol, (y < -1.8) & (chest_r < 1.0), P["NG_5"])
    gcol = put(gcol, (y < -1.8) & (chest_r < 0.72), P["NG_3"])
    # Back Turtle emblem: crisp black circle around light grey center as drawn in the ROM.
    back_r, back = np.hypot(x, z - 13.4), y > 1.65
    gcol = put(gcol, back & (back_r < 2.25), P["HAIR_DEEP"])
    gcol = put(gcol, back & (back_r < 1.40), P["NG_3"])
    gcol = put(gcol, back & (back_r < 0.98), P["NG_1"])
    gcol = put(gcol, back & (back_r < 1.15) & ((ax < 0.30) | (np.abs(z - 13.4) < 0.28)), P["NG_5"])
    col = put(col, tunic <= 0, gcol)

    belt = sd_round_box(x, y, z, 0.0, 0.0, 10.35, 3.85, 2.88, 0.72, 0.34)
    knot = sd_ellipsoid(x, y, z, -0.45, -2.95, 10.3, 1.05, 0.80, 0.85)
    w = pose.wind
    if pose.fly:
        # Torso pitches ~85 deg, so -Z in torso space streams straight back along +Y world.
        t1 = sd_bezier_spike(x, y, z, (-0.6, -2.8, 9.8), (-0.9, -3.7 - 0.35 * w, 6.6),
                             (-0.8, -3.5 - 0.9 * w, 3.6), 0.72, 0.62, 0.40, steps=6)
        t2 = sd_bezier_spike(x, y, z, (0.45, -2.8, 9.8), (0.9, -3.6 - 0.3 * w, 6.8),
                             (1.0, -3.4 - 0.8 * w, 4.0), 0.68, 0.58, 0.38, steps=6)
    else:
        t1 = sd_bezier_spike(x, y, z, (-0.70, -2.85, 10.0), (-1.15 - 0.25 * w, -3.15, 8.1),
                             (-1.35 - 0.55 * w, -3.25 + 0.3 * abs(w), 6.1), 0.80, 0.74, 0.54, steps=6)
        t2 = sd_bezier_spike(x, y, z, (0.30, -2.85, 10.0), (0.95 - 0.2 * w, -3.1, 8.2),
                             (1.35 - 0.45 * w, -3.15 + 0.25 * abs(w), 6.3), 0.74, 0.68, 0.50, steps=6)
    sash = smin(smin(belt, knot, 0.25), np.minimum(t1, t2), 0.22)
    scol = shade(sash, GI_BLUE, t=(0.30, -0.10, -0.48), light=LIGHT)
    scol = put(scol, (y < -2.7) & (np.abs(x + 0.45) < 0.85) & (z < 10.7) & (z > 6.5), P["CB_MID"])
    rig.col = put(col, sash <= 0, scol)


def _arms(rig, pose):
    xyz, col = (rig.X, rig.Y, rig.Z), rig.col
    palm_side = (-1 if pose.mirror else 1) * pose.palm
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        arm = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.46, 1.34), sd_capsule(*xyz, *elbow, *hand, 1.34, 1.18), 0.32)
        col = put(col, arm <= 0, shade(arm, RAMPS["flesh"], t=(0.24, -0.18, -0.56), light=LIGHT))
        t = Rig.along(*xyz, elbow, hand)
        band = np.maximum(sd_capsule(*xyz, *elbow, *hand, 1.44, 1.32), np.maximum(0.42 - t, t - 0.88))
        col = put(col, band <= 0, shade(band, GI_BLUE, t=(0.30, -0.10, -0.48), light=LIGHT))
        fist = smin(sd_round_box(*xyz, *hand, 1.18, 1.16, 1.16, 0.62),
                    sd_ellipsoid(*xyz, hand[0] - side * 0.85, hand[1] - 0.4, hand[2] + 0.35, 0.58, 0.52, 0.56), 0.22)
        if side == palm_side:
            up = hand[2] > 18.0
            for dx in (-0.68, 0.0, 0.68):
                start = np.add(hand, (dx, -0.3, 0.4) if up else (dx * 0.7, -0.7, 0.3))
                end = np.add(hand, (dx, -0.4, 2.0) if up else (dx * 0.7, -1.2, 2.05 - 0.25 * abs(dx)))
                fist = np.minimum(fist, sd_capsule(*xyz, *start, *end, 0.42))
        col = put(col, fist <= 0, shade(fist, RAMPS["flesh"], t=(0.24, -0.18, -0.56), light=LIGHT))
    rig.col = col


def _head_and_face(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    # Smooth nose-free bald dome; cheeks taper smoothly so profile views expose the pupil cleanly.
    head = smin(smin(sd_ellipsoid(x, y, z, 0.0, -0.1, 21.15, 5.15, 4.90, 5.55),
                     sd_ellipsoid(x, y, z, 0.0, -0.42, 18.35, 4.95, 4.82, 2.95), 0.85),
                sd_ellipsoid(x, y, z, 0.0, -0.80, 16.55, 3.70, 3.80, 1.45), 0.72)
    ears = np.minimum(sd_ellipsoid(x, y, z, -5.35, 0.35, 19.3, 1.05, 1.15, 1.55),
                      sd_ellipsoid(x, y, z, 5.35, 0.35, 19.3, 1.05, 1.15, 1.55))
    d_all = smin(head, ears, 0.24)

    s_hi, s_mid, s_sh, s_deep = RAMPS["flesh"]
    # Symmetric vertical shading keeps the bald crown smooth without a mid-skull band.
    ndl, _ = sdf_light_and_crease(head, light=(0.0, -0.06, 0.998))
    hc = cel_ramp_4(ndl, s_hi, s_mid, s_sh, s_deep, t_hi=-0.30, t_mid=-0.62, t_sh=-0.86)
    hc = put(hc, (z < 16.3) & (y > -3.5), s_sh)
    m_ear = (ax > 4.85) & (ears <= 0.15)
    hc = put(hc, m_ear, shade(ears, RAMPS["flesh"], t=(-0.25, -0.62, -0.88), light=(0.0, -0.06, 0.998)))
    hollow = m_ear & (ax > 5.30) & (np.abs(y - 0.15) < 0.42) & (np.abs(z - 19.20) < 0.46)
    hc = put(hc, hollow, s_sh)

    # Six small, uniform forehead dots in two symmetric columns of three (1.5 px = 3-voxel pitch).
    forehead_shell = (head > -0.52) & (y < -2.0)
    for sx in (-1.25, 1.25):
        for sz in (21.30, 22.80, 24.30):
            hc = put(hc, forehead_shell & (np.abs(x - sx) < 0.30) & (np.abs(z - sz) < 0.30), s_sh)

    # Narrow upright eyes set close to the centre line (1 px gap, plain skin out to the temples).
    front = (y < -2.60) & (ax > 0.52) & (ax < 3.20)
    expr = pose.expr
    if expr == "alarm":
        brow = 21.55 - 0.65 * (ax - 1.75) ** 2
        hc = put(hc, front & (ax > 0.72) & (ax < 2.85) & (np.abs(z - brow) < 0.34), P["EYE_BROW"])
        eye = front & (ax > 0.56) & (ax < 1.98) & (z > 17.70) & (z < 19.75)
        pupil = eye & (ax > 0.72) & (ax < 1.46) & (z > 18.00) & (z < 19.30)
        hc = put(hc, eye, P["EYE_WHITE"])
        hc = put(hc, pupil, P["EYE_PUPIL"])
        hc = put(hc, (y < -4.2) & (ax < 0.72) & (np.abs(z - 16.95) < 0.32), P["MOUTH"])
    elif expr == "wince":
        squint = 19.15 + 0.22 * (ax - 1.50)
        hc = put(hc, front & (ax > 0.65) & (ax < 2.95) & (np.abs(z - squint) < 0.46), P["EYE_BROW"])
        hc = put(hc, front & (ax > 0.90) & (ax < 2.40) & (np.abs(z - (squint - 0.60)) < 0.22), s_sh)
    else:
        brow = 20.15 + 0.24 * (ax - 1.50)
        hc = put(hc, front & (ax > 0.68) & (ax < 2.95) & (np.abs(z - brow) < 0.42), P["EYE_BROW"])
        if expr == "blink":
            lid = 18.50 + 0.08 * (ax - 1.50) ** 2
            hc = put(hc, front & (ax > 0.65) & (ax < 2.15) & (np.abs(z - lid) < 0.32), P["BLINK_LASH"])
        else:
            eye = front & (ax > 0.56) & (ax < 1.98) & (z > 17.75) & (z < 19.65) & (z < brow - 0.12)
            hc = put(hc, eye, P["EYE_PUPIL"])
            hc = put(hc, eye & (ax >= 1.48), P["EYE_WHITE_S"])
            hc = put(hc, eye & (ax >= 1.48) & (z > 18.55), P["EYE_WHITE"])
    rig.col = put(rig.col, d_all <= 0, hc)


def _effects(rig, pose):
    sign = -1 if pose.mirror else 1
    if pose.arc:
        pts = [(sign * x, y, z) for x, y, z in pose.arc]
        arc = sd_bezier_spike(rig.X, rig.Y, rig.Z, *pts, *pose.arc_r)
        rig.col = put(rig.col, (arc <= 0) & (rig.col == 0), P["WHITE_HI"])
    if pose.marks:
        # Fan radially above the crown in both X and Y so ticks never cross the face from any view.
        mx = -pose.marks_x * sign
        specs = (
            ((-5.6, -5.2, 27.1), (-7.2, -6.8, 27.7)),
            ((-4.4, -4.4, 28.5), (-5.6, -5.6, 30.1)),
            ((-2.2, -2.4, 29.3), (-2.4, -2.6, 31.3)),
        )
        for p0, p1 in specs:
            a, b = (mx * p0[0], p0[1], p0[2]), (mx * p1[0], p1[1], p1[2])
            d = (sd_capsule(rig.Hx, rig.Hy, rig.Hz, *a, *b, 0.42) if pose.marks == 1 else
                 sd_ellipsoid(rig.Hx, rig.Hy, rig.Hz, b[0], b[1], b[2] + 0.4, 0.55, 0.55, 0.55))
            rig.col = put(rig.col, (d <= 0) & (rig.col == 0), P["WHITE_HI"])


def build(char_name, pose_name):
    assert char_name == "krillin"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs_and_boots(rig, pose)
    _torso_and_belt(rig, pose)
    _arms(rig, pose)
    _head_and_face(rig, pose)
    _effects(rig, pose)
    return rig.finish()
