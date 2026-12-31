"""Tiger bandits (CharacterDefs 17-19) in GBA pixels, facing -Y.

Strikes target the right arm; `mirror` swaps limbs for east profiles and rear frames.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

FUR = {
    "tiger_bandit": ramp("AMBER_HI", "AMBER_MID", "GI_ORG_MID", "BOOT_MID"),
    "tiger_bandit_purple": ramp("FP_HI", "KC_MID", "FP_SH", "CP_SH"),
    "tiger_bandit_red": ramp("BANDANA_MID", "RED_HI", "BANDANA_DEEP", "RED_SH"),
}
LEATHER = ramp("CHESTNUT_MID", "BROWN_MID", "DINO_RED_SH", "BROWN_DEEP")
CLOTH = ramp("NG_3", "NG_4", "NG_5", "NG_6")
JACKET = ramp("DARK_DEEP", "HAIR_BASE", "HAIR_DEEP", "HAIR_DEEP")
WHITE, BLACK = P["EYE_WHITE"], P["HAIR_DEEP"]


@dataclass(frozen=True)
class Pose:
    turn: tuple = (3, 0, 0)
    look: tuple = (-6, 0, 0)
    right: tuple = (-6.9, -2, 9.7)
    left: tuple = (6.9, -1.8, 9.7)
    # Ankle targets. Lifted feet carry their own toe direction.
    foot_r: tuple = (-4.4, -2.5, 2.35)
    foot_l: tuple = (4.4, 2.3, 2.35)
    toe_r: tuple = (-0.7, -2.1, -1)
    toe_l: tuple = (0.7, -2.1, -1)
    # Elbow offset directions for the right and the left arm.
    pole_r: tuple = (-0.75, 1, 0.1)
    pole_l: tuple = (0.75, 1, 0.1)
    claw_r: tuple = (0.25, -0.5, -1)
    claw_l: tuple = (-0.25, -0.5, -1)
    hip: tuple = (0, 0, 0)
    expr: str = "open"
    gaze: float = 0
    wind: float = 0
    arcs: tuple = ()
    ticks: tuple = ()
    bomb: tuple = ()
    shine: tuple = (0, -1, 0.3)
    mirror: bool = False


POSES = {}


def _add(stem, frames, twin=None):
    """Name the frames, and their left-handed copies when a twin stem is given."""
    for i, pose in enumerate(frames):
        POSES[f"{stem}_{i}"] = pose
        if twin:
            POSES[f"{twin}_{i}"] = replace(pose, mirror=not pose.mirror)


_add("idle", (
    Pose(),
    Pose(expr="blink", wind=0.8,
         right=(-6.8, -3.2, 10.6), left=(6.8, -2.9, 10.6),
         claw_r=(0.1, -1, -0.5), claw_l=(-0.1, -1, -0.5)),
), twin="idle_m")

# The left foot leads in the first contact frame. The weight then rolls over
# it while the right leg swings through.
_CONTACT = Pose(turn=(8, 13, 0), look=(-6, 3, 0), wind=0.9, hip=(0.5, 0, -0.9),
                right=(-3.9, -6, 10.6), left=(6.2, 3.4, 9.2), claw_r=(0.4, -1, -0.2), claw_l=(-0.1, 0.1, -1),
                foot_l=(2.2, -4, 2.35), foot_r=(-2.2, 4, 3.9), toe_r=(-0.3, -1.4, -1.9))
_PASS = Pose(turn=(5, 3, 2), look=(-7, 0, -2), wind=-0.6, hip=(0.8, 0, 0),
             right=(-6.2, -2.6, 8.4), left=(6.4, -0.8, 8.2),
             foot_l=(1.9, 0.4, 2.35), foot_r=(-1.9, -0.6, 4.3), toe_r=(-0.3, -1.9, -1.3))
_add("walk", (_CONTACT, _PASS, replace(_CONTACT, mirror=True), replace(_PASS, mirror=True)))

# Struck on the crown: he clutches his belly, doubles over and straightens up.
_CLUTCH = Pose(turn=(-3, 5, 2), look=(-9, 4, 5), expr="wince", hip=(0, 0, -0.4), wind=1,
               right=(-3, -4.3, 10.4), left=(3, -4.3, 10.4), claw_r=(1, -0.6, -0.2), claw_l=(-1, -0.6, -0.2))
_FOLD = Pose(turn=(17, 0, 0), look=(9, 0, -3), expr="groan", hip=(0, 0.6, -1.4), wind=-0.8,
             right=(-1.4, -5.8, 9.3), left=(1.4, -5.8, 9.3), claw_r=(0.2, -0.3, -1), claw_l=(-0.2, -0.3, -1))
_STARS = (((3.4, 0, 31.4), (3.4, 0, 32.6)), ((5.3, 0, 30), (5.4, 0, 30.3)),
          ((6.3, 0, 31.3), (6.5, 0, 31.5)), ((6.7, 0, 28.3), (7.8, 0, 28.3)))
_SPARSE = (((2.6, 0, 32.2), (2.8, 0, 32.4)), ((5.8, 0, 31.2), (6, 0, 31.4)), ((7, 0, 28.3), (7.2, 0, 28.6)))


def _behind(ticks):
    """The profile drawings show the impact at the back of the head."""
    return tuple(tuple((0, x, z) for x, _, z in tick) for tick in ticks)


_add("hurt", (
    replace(_CLUTCH, ticks=_STARS),
    replace(_FOLD, ticks=_SPARSE),
    replace(_FOLD, turn=(10, -3, 0), look=(4, -3, 2), expr="wince", hip=(0, 0.3, -0.9), wind=0.6,
            right=(-1.5, -5, 9.6), left=(1.5, -5, 9.6)),
    replace(_CLUTCH, turn=(5, -2, 0), look=(-5, 2, -1), expr="daze", hip=(0, 0, -0.3), wind=0.2,
            right=(-3.7, -4, 10.1), left=(3.7, -4, 10.1)),
), twin="hurt_m")
_add("hurt_side", (replace(_CLUTCH, ticks=_behind(_STARS)), replace(_FOLD, ticks=_behind(_SPARSE))), twin="hurt_side_m")

# Seen from the front: the paw comes down past his flank to the ground and
# rakes across it.
_LOW = (
    Pose(turn=(-3, -14, -5), look=(-6, 3, 3), hip=(0.9, 0, 0.2), wind=-0.7, expr="open",
         right=(-8, -0.3, 22), pole_r=(-1, 0.3, -0.8), claw_r=(-0.5, -0.3, 1),
         left=(0.8, -4.6, 10.4), claw_l=(-0.6, -0.4, -1),
         foot_l=(2.9, 0.2, 2.35), foot_r=(-3.1, -1.2, 5.2), toe_r=(-0.5, -1.4, -1.8)),
    Pose(turn=(24, 14, -6), look=(3, 0, -3), hip=(0, 1.2, -2.1), wind=1.4, expr="snarl",
         right=(-3, -7, 2.3), pole_r=(-1, 0, 0.3), claw_r=(0.3, -0.8, -0.6),
         left=(8.4, -0.5, 13.6), claw_l=(1, -0.3, 0.1), pole_l=(0.3, 0.6, -1),
         foot_r=(-6.8, -0.4, 2.35), foot_l=(5, -0.6, 2.35),
         arcs=(((-8.8, 1, 23.5), (-14.6, -1, 13), (-7.6, -6, 2)),)),
    Pose(turn=(26, 38, -3), look=(4, 5, 2), hip=(0.4, 1.4, -2.7), wind=1, expr="snarl",
         right=(4.4, -8, 2.5), pole_r=(-0.4, -0.4, 0.5), claw_r=(0.8, -0.8, -0.35),
         left=(6.4, 3.4, 10.2), claw_l=(0.4, 0.4, -1),
         foot_r=(-7.4, 0.6, 2.35), foot_l=(4.8, -0.4, 2.35),
         arcs=(((-11.6, -4, 11.5), (-9.4, -10, -0.6), (3.4, -10.6, 0.8)),)),
    Pose(turn=(10, 30, 0), look=(-3, 3, 0), hip=(0, 0.6, -1.7), wind=-0.5,
         right=(5, -6.6, 9.8), pole_r=(-0.5, -0.8, -0.3), claw_r=(1, -0.3, 0.1),
         left=(6.2, 2.6, 9.6), foot_r=(-7.2, 0.2, 2.35), foot_l=(4.6, -0.6, 2.35),
         arcs=(((6.6, -8, 1), (7.8, -7.6, 1.6), (8.4, -6.6, 3.6)),)),
)
_add("punch_r", _LOW, "punch_l")

# Seen from behind: the paw rises beside his ear, sweeps over his head and
# comes down on the far side.
_OVER_FEET = {"foot_l": (3.6, 2.4, 2.35), "foot_r": (-4, -3.6, 2.35)}
_HIGH = (
    Pose(turn=(5, -12, 0), look=(-4, -3, 0), hip=(0, 0, -0.4),
         right=(-8, -0.6, 11.2), claw_r=(-1, -0.2, -0.2), left=(5, -3.6, 9.4),
         foot_r=(-1.2, 1.8, 2.35), foot_l=(2.4, -2, 4.4), toe_l=(0.4, -1.9, -1.4)),
    Pose(turn=(-4, -10, 5), look=(-6, 0, 4), hip=(0, 0, 0.1), wind=1.4, expr="snarl", **_OVER_FEET,
         right=(-7.2, -1.2, 24.6), pole_r=(-1, 0.2, -0.7), claw_r=(0.2, -0.3, 1),
         left=(7.2, 0.2, 10), claw_l=(1, 0, 0),
         arcs=(((-8.4, 1.6, 28.6), (-12.4, 3, 21), (-9.6, 3, 11)),)),
    Pose(turn=(4, 32, 6), look=(-4, 4, -3), hip=(0, 0, -0.1), wind=0.7, expr="snarl", **_OVER_FEET,
         right=(8.4, -7.4, 22.6), pole_r=(-0.6, -1, -0.2), claw_r=(1, -0.3, 0.3),
         left=(7, 2.2, 10.6), claw_l=(1, 0, 0),
         arcs=(((6.4, -5, 28.5), (-6, 1.4, 35), (-9.6, 2.4, 18.6)),)),
    Pose(turn=(10, 40, 0), look=(-3, 5, 0), hip=(0, 0, -0.5), wind=-0.6, **_OVER_FEET,
         right=(8, -5.6, 14.6), pole_r=(-0.5, -1, -0.3), claw_r=(1, -0.2, -0.2),
         left=(7, 1.6, 9.6), claw_l=(1, 0, -0.6),
         arcs=(((9.4, -1.6, 20), (9.4, -1.8, 26), (4, -1.4, 30)),)),
)
_add("overhead_r", _HIGH, "overhead_l")

# Profile, far arm: a reach from behind the head that hooks down in front.
_LUNGE = {"foot_r": (-2.4, -4.2, 2.35), "foot_l": (2.4, 6.8, 2.35), "toe_l": (0.6, -1.9, -1.1)}
_RAKE = (
    Pose(turn=(3, -34, 0), look=(-4, -5, 0), hip=(0, 0.5, -0.6), wind=-0.5,
         right=(-5.4, 8.6, 20), pole_r=(-1, 0.6, -0.8), claw_r=(0, 0.2, 1),
         left=(4.4, -7, 10.8), claw_l=(-0.1, -1, 0.1), foot_r=(-2.4, -3, 2.35), foot_l=(2.4, 4.6, 2.35)),
    Pose(turn=(8, 30, 0), look=(-4, 3, 0), hip=(0, 0.6, 0.6), wind=1.5, expr="snarl",
         right=(-3.6, -11.4, 14.2), claw_r=(0, -1, 0), left=(5.4, 2.4, 11.8), pole_l=(0.6, 1, -0.2),
         claw_l=(0, -0.5, -1), foot_l=(1.4, 2.2, 2.35), foot_r=(-2.2, -1.6, 5.2), toe_r=(-0.3, -1.3, -1.8),
         arcs=(((-7, 11, 17), (-8.4, 0, 18.2), (-3.2, -13, 17)),)),
    Pose(turn=(15, 24, 0), look=(1, 3, 0), hip=(0, 0.4, -1.5), wind=1, expr="snarl", **_LUNGE,
         right=(-3.6, -8.4, 7), claw_r=(0, -0.6, -1), left=(6.2, 4.6, 13), claw_l=(0.1, 0, -1),
         arcs=(((-3.6, -6.4, 16.8), (-3.6, -21.5, 14.6), (-3.6, -9.8, 3.4)),)),
    Pose(turn=(8, 10, 0), look=(-4, 2, 0), hip=(0, 0.4, -1), wind=-0.5, **_LUNGE,
         right=(-2.8, -6.2, 9.4), claw_r=(0.3, -0.6, -1), left=(5, -3, 12.4), claw_l=(-0.2, -0.8, -0.8)),
)
_add("rake_r", _RAKE, "rake_l")

# Profile, near arm: a level slash across the chest that ends with his back
# turned to the viewer.
_SLASH = (
    Pose(turn=(4, -30, 0), look=(-4, -4, 0), hip=(0, 0.3, -0.9), wind=-0.6, **_LUNGE,
         right=(-5.6, 7.4, 16.6), pole_r=(-1, 0.3, -0.5), claw_r=(0.3, 0.7, 0.7),
         left=(2.8, -5.6, 10.6), claw_l=(-0.3, -0.7, -1)),
    Pose(turn=(8, 36, 0), look=(-3, 3, 0), hip=(0, 0.4, 0.3), wind=1.5, expr="snarl",
         right=(-3.6, -11.8, 13.2), claw_r=(0, -1, 0), left=(4.4, 0.6, 10.6),
         foot_l=(2, 1.8, 2.35), foot_r=(-2, 0.2, 4.7), toe_r=(-0.3, -1.9, -1.2),
         arcs=(((-6.8, 8.4, 14.4), (-8.2, 0, 15), (-5.4, -9.6, 14.7)),)),
    Pose(turn=(7, 52, 0), look=(-2, 4, 0), hip=(0, 0.3, -0.7), wind=1,
         right=(3, -7.4, 11.6), pole_r=(-0.6, -1, 0.1), claw_r=(1, -0.5, 0), left=(5, 2, 10.4),
         foot_r=(-2.4, -3.2, 2.35), foot_l=(2.4, 4.2, 2.35),
         arcs=(((-3, -7, 15.6), (-4, -13, 15.4), (-4, -14.2, 13.8)),
               ((-4, -14.2, 13.8), (-6.4, -10, 12), (-8, 2.4, 12.2)))),
    Pose(turn=(4, 46, 0), look=(-4, 4, 0), hip=(0, 0.2, -0.4), wind=-0.6,
         right=(1.8, -6.2, 11.2), pole_r=(-0.7, -0.9, 0.1), claw_r=(1, -0.4, -0.1), left=(4.6, 1, 10.4),
         foot_r=(-2.4, -3.2, 2.35), foot_l=(2.4, 4.2, 2.35),
         arcs=(((-4, -9.8, 15.6), (-4, -11.4, 15.6), (-4, -13.4, 14.4)),)),
)
_add("slash_r", _SLASH, "slash_l")

# The bomb: shown in front, cocked behind the head, then thrown. The flying
# bomb is the game's own object, so the last two frames are empty-handed.
_TOGETHER = {"foot_r": (-2, -0.5, 2.35), "foot_l": (2, 0.7, 2.35)}
_add("throw", (
    Pose(turn=(1, 10, 0), look=(-6, 3, 0), gaze=0.45, mirror=True, bomb=(5.2, -9.2, 20),
         right=(2.4, -8.4, 13.8), pole_r=(-0.4, -0.8, -0.6), claw_r=(0.8, -0.4, 0.4),
         left=(7, -6.4, 14.5), pole_l=(1, 0.2, -0.6), claw_l=(-0.2, -0.8, 0.8)),
    Pose(turn=(-2, -16, -2), look=(-6, -5, -2), gaze=-0.45, mirror=True, bomb=(-7, 5.4, 21.4), **_TOGETHER,
         right=(-7.4, 2.4, 16.2), pole_r=(-1, 0, -0.9), claw_r=(0, 0.6, 0.9),
         left=(2.2, -4.7, 10), claw_l=(-0.5, -0.5, -1), shine=(0, -0.9, 0.5)),
    replace(_LOW[1], mirror=True, arcs=(), wind=-0.4, look=(1, 3, -2), left=(8.2, -1.4, 14.4)),
))
_add("throw_back", (
    Pose(foot_r=(-4.4, 2.3, 2.35), foot_l=(4.4, -2.5, 2.35), turn=(0, 8, 0), look=(-6, -3, 0),
         bomb=(-6.2, -8, 19.2), shine=(-0.6, 0.6, 0.5), right=(-6.4, -6, 13.4), claw_r=(0.2, -0.8, 0.8),
         left=(-1, -7.4, 13), pole_l=(1, -0.6, -0.4), claw_l=(-0.8, -0.4, 0.5)),
    Pose(turn=(6, -30, 0), look=(-5, -4, 0), hip=(0, 0, -0.4), wind=0.6, bomb=(-10, 4.2, 14.8),
         shine=(0, 0.9, 0.5), right=(-9, 5.6, 9.8), pole_r=(-1, 0.4, 0.2), claw_r=(-0.5, 0.5, 0.8),
         left=(5, -3.6, 9.4), foot_r=(-1.2, 1.8, 2.35), foot_l=(2.4, -2, 4.4), toe_l=(0.4, -1.9, -1.4)),
    replace(_HIGH[1], arcs=(), wind=0.8, turn=(0, -4, 4), right=(-7, -2.4, 24.4)),
    replace(_HIGH[1], arcs=(), wind=-0.6, turn=(12, 24, 0), look=(-3, 3, 0), hip=(0, 0, -0.6),
            right=(-1.6, -9, 9.4), pole_r=(-1, 0, 0.1), claw_r=(0.2, -0.8, -0.8)),
))
_add("throw_side", (
    Pose(turn=(-2, 8, 0), look=(-6, 0, 0), **_TOGETHER, bomb=(-4.4, -9.8, 18.6), shine=(0.9, 0, 0.45),
         right=(-4, -7.8, 12.8), pole_r=(-0.6, 0, -1), claw_r=(0, -0.8, 0.5),
         left=(3.4, -5.4, 10.4), claw_l=(-0.4, -1, 0)),
    replace(_RAKE[0], bomb=(-4.4, 8.6, 21.6), shine=(0.7, 0.4, 0.6), right=(-5, 8.6, 16.2),
            pole_r=(-0.8, 0.5, -1), claw_r=(0, 0.7, 0.7)),
    replace(_RAKE[1], arcs=(), wind=1, turn=(0, 24, 0), right=(-3.8, -8.4, 22.4), pole_r=(-0.7, -0.2, -0.8),
            claw_r=(0, -0.7, 1)),
    replace(_RAKE[2], arcs=(), wind=-0.5, right=(-3.4, -9.2, 7.8), claw_r=(0, -1, -0.6)),
), twin="throw_side_m")


def _cycle(stem, count=4):
    return tuple(f"{stem}_{i}" for i in range(count))


ANIMATIONS = {}
DIRECTIONS = {
    0: (_cycle("idle", 2), _cycle("idle_m", 2), _cycle("idle", 2), _cycle("idle_m", 2)),
    # The far leg leads when he faces east.
    1: (_cycle("walk"), _cycle("walk"), _cycle("walk"), ("walk_2", "walk_3", "walk_0", "walk_1")),
    2: (_cycle("hurt"), _cycle("hurt_m"), _cycle("hurt_side", 2) + ("hurt_2", "hurt_3"),
        _cycle("hurt_side_m", 2) + ("hurt_m_2", "hurt_m_3")),
    6: (_cycle("punch_l"), _cycle("overhead_r"), _cycle("rake_r"), _cycle("rake_l")),
    7: (_cycle("punch_r"), _cycle("overhead_l"), _cycle("slash_l"), _cycle("slash_r")),
    8: (("throw_0", "throw_1", "punch_l_0", "throw_2"), _cycle("throw_back"),
        _cycle("throw_side"), _cycle("throw_side_m")),
}


def _bend(a, b, pole, reach):
    """Middle joint of a two-bone limb of the given bone length, bent towards `pole`."""
    a, b, pole = (np.asarray(v, dtype=float) for v in (a, b, pole))
    axis = b - a
    length = np.linalg.norm(axis)
    side = pole - axis * (pole @ axis) / length**2
    side /= np.linalg.norm(side) + 1e-6
    return tuple((a + b) / 2 + side * np.sqrt(max(0.15, reach**2 - (length / 2) ** 2)))


def _rig(pose):
    sign = -1 if pose.mirror else 1

    def flip(v):
        return sign * v[0], v[1], v[2]

    def turn(r):
        return r[0], sign * r[1], sign * r[2]

    x, y, z = flip(pose.hip)
    rig = Rig(_default_pose(torso_offset=(x, y, 2.1 + z), torso_rot=turn(pose.turn),
                            head_offset=(0, -0.3, -0.6), head_rot=turn(pose.look),
                            grid_pad=(76, 84, 72)), head_k=1.1)
    limbs = [(pose.right, pose.pole_r, pose.claw_r, pose.foot_r, pose.toe_r),
             (pose.left, pose.pole_l, pose.claw_l, pose.foot_l, pose.toe_l)]
    rig.claws = []
    for i, (hand, pole, claw, foot, toe) in enumerate(limbs[::sign]):
        side = 2 * i - 1
        shoulder = rig.world_of_torso((side * 4, 0, 13))
        hand = flip(hand)
        rig.arms[i] = shoulder, _bend(shoulder, hand, flip(pole), 3.35), hand
        rig.claws.append(flip(claw))
        hip = rig.world_of_torso((side * 1.9, 0, 8))
        ankle = flip(foot)
        rig.legs[i] = hip, _bend(hip, ankle, (side * 0.45, -1, 0), 3.1), ankle, flip(toe), ankle[2] == 2.35
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    hips = sd_ellipsoid(rig.Tx, rig.Ty, rig.Tz, 0, 0, 8.3, 3.7, 2.7, 2)
    rig.col = put(rig.col, hips <= 0, shade(hips, CLOTH))
    for (hip, knee, ankle, toe, planted), (boot, _, _) in zip(
            rig.legs, rig.boot_sdfs(r=(1.62, 1.6), cuff=(1.75, 1.75, 1.6)), strict=True):
        thigh = sd_capsule(*xyz, *hip, *knee, 2, 1.95)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.95, 1.6)
        leg = smin(thigh, shin, 0.5)
        color = shade(leg, CLOTH, t=(0.5, 0, -0.35), curv_k=0.6)
        t = Rig.along(*xyz, knee, ankle)
        # A dark gather where the baggy cloth is tucked into the boot.
        color = put(color, (shin < thigh) & (t > 0.42) & (t < 0.6), P["DARK_SH"])
        rig.col = put(rig.col, leg <= 0, color)
        shaft = sd_capsule(*xyz, *knee, *ankle, 1.85, 1.75)
        boot = smin(boot, np.maximum(shaft, 0.58 - t), 0.3)
        color = shade(boot, LEATHER)
        color = put(color, (t < 0.78) & (shaft < 0.2), LEATHER[2])
        low = rig.Z < 0.7 if planted else Rig.along(*xyz, ankle, np.add(ankle, toe)) > 1.4
        rig.col = put(rig.col, boot <= 0, put(color, low, LEATHER[3]))


def _torso(rig, pose, fur):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    chest = sd_round_box(x, y, z, 0, 0, 11.4, 3.7, 2.6, 3.6, 1.2)
    color = put(shade(chest, RAMPS["pale"]), z > 12.3, P["NG_2"])
    color = put(color, z > 12.9, fur[3])
    color = put(color, (z > 12.9) & (ax < 0.5) & (y < 0), fur[2])
    color = put(color, z < 9.2, P["DARK_DEEP"])
    rig.col = put(rig.col, chest <= 0, color)
    # The open halves of the jacket swing out at the hem and lag the body.
    flare = 0.1 * np.clip(11.5 - z, 0, 4) * (1 + 0.5 * abs(pose.wind))
    sway = -0.16 * pose.wind * np.clip(11 - z, 0, 4)
    coat = sd_round_box(x, y + sway, z, 0, 0.05, 11.55, 4.25 + flare, 3.15 + flare, 3.7, 1.45)
    gap = (y < -1) & (ax < 1.55 + 0.12 * np.clip(11.5 - z, 0, 4))
    color = shade(coat, JACKET, t=(0.62, 0.15, -0.4))
    front, back = y < -1.4, y > 1.4
    lapel = 1.95 + 0.62 * np.clip(z - 11.2, 0, 4)
    color = put(color, front & (np.abs(ax - lapel) < 0.32) & (z > 10.8), P["NG_5"])
    seams = back & (((np.abs(z - 13.7) < 0.3) & (ax < 3.7)) | ((ax < 0.3) & (z > 9.7) & (z < 12.2)))
    seams |= back & (np.abs(ax - 3.3) < 0.3) & (z > 9.2) & (z < 11.4)
    color = put(color, seams, P["NG_5"])
    rig.col = put(rig.col, (coat <= 0) & ~gap, color)
    collar = sd_round_box(x, y, z, 0, 0.3, 14.9, 3.5, 2.8, 0.95, 0.8)
    rig.col = put(rig.col, (collar <= 0) & ~((y < 0) & (ax < 1.9)), shade(collar, JACKET))


def _arms(rig, fur):
    xyz = rig.X, rig.Y, rig.Z
    for (shoulder, elbow, hand), claw in zip(rig.arms, rig.claws, strict=True):
        wrist = np.add(elbow, 0.78 * np.subtract(hand, elbow))
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.95, 1.75)
        fore = sd_capsule(*xyz, *elbow, *wrist, 1.75, 1.6)
        sleeve = smin(upper, fore, 0.4)
        u, v = Rig.along(*xyz, shoulder, elbow), Rig.along(*xyz, elbow, wrist)
        color = shade(sleeve, JACKET, t=(0.62, 0.15, -0.4))
        # Grey creases above the elbow and at the cuff, on the upper surface only.
        lit = shade(sleeve, (1, 1, 0, 0), t=(0.6, -0.1, -0.5)) == 1
        color = put(color, lit & (upper < fore) & (np.abs(u - 0.55) < 0.09), P["NG_5"])
        color = put(color, lit & (fore < upper) & (np.abs(v - 0.3) < 0.09), P["NG_5"])
        rig.col = put(rig.col, sleeve <= 0, color)
        claw = np.asarray(claw, dtype=float) / np.linalg.norm(claw)
        paw = smin(sd_ellipsoid(*xyz, *hand, 1.72, 1.72, 1.72),
                   sd_capsule(*xyz, *wrist, *hand, 1.35, 1.5), 0.4)
        # Fingers fan out across the paw, perpendicular to the forearm.
        across = np.cross(claw, np.subtract(hand, elbow))
        if np.linalg.norm(across) < 2:
            across = np.cross(claw, (0, 0, 1) if abs(claw[2]) < 0.8 else (0, 1, 0))
        across /= np.linalg.norm(across)
        tips = []
        for k in (-1, 0, 1):
            root = np.add(hand, 0.9 * claw + 1.05 * k * across)
            tip = np.add(hand, (2.0 - 0.2 * abs(k)) * claw + 1.3 * k * across)
            paw = smin(paw, sd_capsule(*xyz, *root, *tip, 0.62, 0.5), 0.2)
            tips.append((tip, tip + 1.0 * claw))
        rig.col = put(rig.col, paw <= 0, shade(paw, fur, t=(0.92, 0, -0.45), light=(0, -0.45, 0.89)))
        for a, b in tips:
            nail = sd_capsule(*xyz, *a, *b, 0.42, 0.28)
            rig.col = put(rig.col, (nail <= 0) & (paw > 0), WHITE)


# Stripes on one half of the head: bearing from the nose in degrees and height,
# start and end, then the radius at each end. The other half mirrors them.
STRIPES = (
    ((0, 21.9), (0, 22.7), 0.42, 0.36), ((0, 24.1), (0, 24.3), 0.34, 0.34),
    ((38, 23.4), (62, 23.9), 0.28, 0.42), ((50, 22), (74, 22.3), 0.28, 0.44),
    ((56, 19.9), (100, 20.4), 0.3, 0.48), ((46, 18), (106, 18.7), 0.28, 0.42),
    ((94, 24), (100, 22.2), 0.4, 0.3), ((116, 22), (142, 21.7), 0.3, 0.48), ((118, 19.5), (146, 19.8), 0.3, 0.48),
    ((124, 17.5), (156, 17.4), 0.3, 0.46), ((118, 23.8), (150, 23.6), 0.3, 0.44),
    ((160, 22.7), (180, 22.6), 0.34, 0.46), ((156, 20.7), (180, 20.7), 0.34, 0.48),
    ((164, 18.6), (180, 18.6), 0.34, 0.46), ((168, 24.4), (180, 24.4), 0.36, 0.46),
)
# Sunlit fur between the stripes, in the same coordinates.
GLINTS = (
    ((11, 22), (17, 24.3), 0.36, 0.3), ((29, 18.6), (38, 17.4), 0.55, 0.3), ((42, 21), (62, 21.2), 0.3, 0.2),
    ((78, 19.2), (100, 19.4), 0.26, 0.2), ((130, 20.6), (156, 21.7), 0.24, 0.3), ((150, 19.2), (172, 19.6), 0.3, 0.24),
    ((108, 21), (124, 22.9), 0.2, 0.3),
)


def _head(rig, pose, fur):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0, 20.6, 5.55, 4.9, 5.1)
    ruff = sd_ellipsoid(x, y, z, 0, 0.5, 19.5, 5.85, 5.2, 2.5)
    head = smin(skull, ruff, 0.8)
    # A wedge-shaped brow and snout, so an eye turns with the corner of the face.
    head = smin(head, sd_ellipsoid(x, y, z, 0, -1.7, 21.2, 4.4, 4.1, 3.5), 0.7)
    head = smin(head, sd_ellipsoid(x, y, z, 0, -2.5, 19.1, 3.7, 3.9, 2.8), 0.6)
    head = smin(head, sd_ellipsoid(x, y, z, 0, -4.4, 17, 2.8, 3.2, 2), 0.6)
    head = smin(head, sd_ellipsoid(x, y, z, 0, -4.2, 15.3, 1.9, 2.5, 1.4), 0.5)
    for a, b, r in (((4.6, 0.2, 20.2), (6.7, 0.8, 20.1), 1.1), ((4.5, -0.6, 18.6), (6.4, 0, 18.3), 1)):
        head = smin(head, sd_capsule(ax, y, z, *a, *b, r, 0.4), 0.4)
    color = shade(head, (fur[1], fur[1], fur[2], fur[3]), t=(0.9, 0, -0.5), light=(0, -0.45, 0.89))
    s = np.degrees(np.arctan2(ax, -y)) * 0.096
    for table, tone in ((GLINTS, fur[0]), (STRIPES, BLACK)):
        for (a0, z0), (a1, z1), r0, r1 in table:
            mark = sd_capsule(s, z, 0, a0 * 0.096, z0, 0, a1 * 0.096, z1, 0, r0, r1)
            color = put(color, mark <= 0, tone)
    # The bar over the crown stops short of both ears.
    color = put(color, (ax < 1.5) & (np.abs(y + 1.2) < 0.7) & (z > 24), BLACK)
    rig.col = put(rig.col, head <= 0, _face(color, x, y, z, pose, fur))
    ear = sd_ellipsoid(ax, y, z, 4.8, 1, 23.8, 1.9, 1.55, 1.9)
    inner = (np.hypot(ax - 4.8, z - 24) < 1.05) & (np.abs(y - 1) > 0.6)
    rim = np.hypot(ax - 4.8, z - 23.8) > 1.3
    color = put(shade(ear, (fur[1], fur[2], fur[2], fur[3])), rim & (z > 23.4), fur[3])
    # From the side the ear shows as the dark slit of the profile drawing.
    color = put(color, (ax > 5.6) & (np.abs(y - 1.6) < 0.45) & (np.abs(z - 23.4) < 1.1), BLACK)
    color = put(color, inner, fur[1])
    color = put(color, inner & (np.hypot(ax - 4.8, z - 23.9) < 0.6), fur[0])
    rig.col = put(rig.col, (ear <= 0) & (head > 0), color)


def _face(color, x, y, z, pose, fur):
    ax = np.abs(x)
    front = y < -2.6
    if pose.expr in ("snarl", "groan"):
        mouth = (y < -4.6) & (ax < 1.75) & (np.abs(z - 16.2) < 0.55)
        color = put(color, mouth, BLACK)
        color = put(color, mouth & (np.abs(ax - 1.2) < 0.3) & (pose.expr == "snarl"), WHITE)
    else:
        color = put(color, (y < -4.4) & (np.abs(ax - 1.05) < 0.42) & (np.abs(z - 16.4) < 0.42), WHITE)
    color = put(color, (y < -5) & (ax < 1.2) & (z > 17.7) & (z < 18.55), BLACK)
    slope = 0.42 * (ax - 1)
    if pose.expr in ("wince", "blink", "groan"):
        droop = -0.3 if pose.expr == "blink" else 0.32
        lid = front & (ax > 0.6) & (ax < 2.8) & (np.abs(z - 19.6 - droop * (ax - 1.5)) < 0.32)
        color = put(color, lid, BLACK)
    else:
        eye = front & (ax > 0.42) & (ax < 2.4) & (z > 18.7) & (z < 20.5 + 0.3 * slope)
        color = put(color, eye, WHITE)
        color = put(color, eye & (ax > 1.3) & (z > 19.9), P["NG_2"])
        shift = pose.gaze * np.sign(x) * (-1 if pose.mirror else 1)
        pupil = eye & (ax < 1.35 + shift) & (ax > 0.42 + shift)
        if pose.expr != "daze":
            color = put(color, pupil, BLACK)
        else:
            color = put(color, eye & ((ax < 1.25) | (z > 19.6)), fur[1])
    brow = front & (ax > 0.9) & (ax < 3.3) & (np.abs(z - 20.9 - slope) < 0.36)
    return put(color, brow, BLACK)


def _bomb(rig, pose):
    sign = -1 if pose.mirror else 1
    x, y, z = sign * rig.X - pose.bomb[0], rig.Y - pose.bomb[1], rig.Z - pose.bomb[2]
    ball = np.sqrt(x * x + y * y + z * z) - 4.6
    # Concentric tones around a highlight that faces the drawing's own viewer.
    shine = np.asarray(pose.shine) / np.linalg.norm(pose.shine)
    spot = np.linalg.norm([a - 4.6 * b for a, b in zip((x, y, z), shine, strict=True)], axis=0)
    color = np.full(rig.col.shape, P["HAIR_BASE"], dtype=np.uint8)
    for radius, tone in ((4.4, "NG_6"), (3.2, "NG_5"), (2.1, "NG_4"), (1.1, "NG_3")):
        color = put(color, spot < radius, P[tone])
    rig.col = put(rig.col, (ball <= 0) & (rig.col == 0), color)
    neck = sd_capsule(x, y, z, 0, 0, 4.2, 0, 0, 5.4, 1.35)
    rig.col = put(rig.col, (neck <= 0) & (rig.col == 0), shade(neck, ramp("NG_5", "NG_6", "DARK_SH", "DARK_DEEP")))
    fuse = sd_bezier_spike(x, y, z, (0, 0, 6), (0.3, 0, 8), (1.8, 0, 8.3), 0.4, 0.4, 0.6, steps=6)
    rig.col = put(rig.col, (fuse <= 0) & (rig.col == 0), put(P["NG_2"], x > 0.5, WHITE))


def build(char_name, pose_name):
    fur = FUR[char_name]
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _torso(rig, pose, fur)
    _arms(rig, fur)
    _head(rig, pose, fur)
    if pose.bomb:
        _bomb(rig, pose)
    sign = -1 if pose.mirror else 1
    for arc in pose.arcs:
        points = [(sign * x, y, z) for x, y, z in arc]
        streak = sd_bezier_spike(rig.X, rig.Y, rig.Z, *points, 0.3, 0.95, 0.4)
        rig.col = put(rig.col, (streak <= 0) & (rig.col == 0), WHITE)
    for a, b in pose.ticks:
        tick = sd_capsule(rig.X, rig.Y, rig.Z, sign * a[0], *a[1:], sign * b[0], *b[1:], 0.5)
        rig.col = put(rig.col, tick <= 0, WHITE)
    return rig.finish()
