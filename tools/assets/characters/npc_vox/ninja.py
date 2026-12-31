"""The three ninjas (CharacterDefs 96, 97, 98): one body, three colourings.

Positions are in GBA pixels from the feet, facing -Y. Limbs are placed by the
hand and the ankle, elbows and knees follow. His right side is -X.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

SOLE = 2.35  # ankle height of a planted foot
BLACK = ramp("DARK_DEEP", "HAIR_DEEP", "HAIR_DEEP", "EYE_PUPIL")


@dataclass(frozen=True)
class Colours:
    """Light to dark. The gold sheet maps the greys to yellows and oranges."""
    grey: tuple = ramp("BOAR_GREY", "NG_3", "NG_4", "NG_5", "NG_6")
    band: tuple = ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH")
    scarf: tuple = ramp("JEAN_SH", "MF_NAVY")


COLOURS = {
    "ninja": Colours(),
    "ninja_gold": Colours(ramp("AMBER_HI", "FIRE_HI", "MF_ORANGE", "FIRE_MID", "GI_ORG_MID"),
                          ramp("BOOT_HI", "GI_ORG_MID", "AMBER_DEEP"), ramp("GI_ORG_MID", "AMBER_DEEP")),
    "ninja_red": Colours(scarf=ramp("BANDANA_DEEP", "RED_SH")),
}


@dataclass(frozen=True)
class Pose:
    turn: tuple = (2, 0, 0)     # pitch forward, yaw (right shoulder forward), roll
    look: tuple = (0, 0, 0)     # of the head, independent of the torso
    drop: float = 0
    shift: tuple = (0, 0)
    hands: tuple = ((-6.3, -0.4, 8.2), (6.3, -0.4, 8.2))
    elbows: tuple = ((-1, 0.5, -0.2), (1, 0.5, -0.2))
    feet: tuple = ((-2.5, -1.1, SOLE), (2.6, 1, SOLE))
    knees: tuple = ((-0.35, -1, 0), (0.35, -1, 0))
    toes: tuple = ((), ())
    wind: tuple = (0, 0, 0)     # headband tails
    sash: tuple = (0, 0, 0)     # strap ends at the hips
    shut: bool = False
    arcs: tuple = ()
    ticks: tuple = ()
    mirror: bool = False


def _walk(side, passing):
    if passing:
        return Pose(turn=(4, -4, -1), look=(-2, 0, 1), drop=-0.35, hands=((-6, -1.6, 8.6), (6, 0.6, 8.2)),
                    feet=((-1.7, 0, SOLE), (1.9, 1.6, 4.1)), knees=((-0.2, -1, 0), (0.2, -1, 0.3)),
                    toes=((), (0.2, -1.5, -1.3)), wind=(0.3, 0.3, -1), sash=(0, 0.3, 0), mirror=side < 0)
    return Pose(turn=(9, -13, -2), look=(-4, 2, 1), drop=0.8, hands=((-6.2, 2.6, 8.8), (4.6, -4.4, 10.6)),
                feet=((-1.7, -4.4, SOLE), (1.9, 4.9, 4)), toes=((), (0.2, -1.1, -1.7)),
                wind=(-0.4, 1.7, 0.8 - 0.9 * side), sash=(0, 1.6, 0.9), mirror=side < 0)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(turn=(3, 3, 0), look=(0, 5, 0), drop=0.4, shut=True, wind=(1.2, 0, -0.5), sash=(0.7, 0.3, 0.3),
                   hands=((-6, -1.6, 8.7), (6, -1.2, 8.5)), elbows=((-0.7, 0.8, -0.2), (0.7, 0.8, -0.2))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}


def _sequence(stem, *poses, east=False):
    """Name the poses of one move. `east` adds the mirrored set for the opposite profile."""
    for i, pose in enumerate(poses):
        POSES[f"{stem}_{i}"] = pose
        if east:
            POSES[f"{stem}_e_{i}"] = replace(pose, mirror=not pose.mirror)


# Recoil: both forearms fold over the stomach, eyes shut until he is back on guard.
_HUG = Pose(turn=(10, 6, 0), look=(-4, 0, 0), drop=0.8, shut=True, hands=((-2, -5.6, 8.6), (2, -5.2, 9.4)),
            elbows=((-1, 0, -0.5), (1, 0, -0.5)), feet=((-3.2, -0.6, SOLE), (3.2, 0.6, SOLE)))
_BURST = (((-5.6, 30), (-5.6, 31)), ((-8.4, 29.4), (-8.4, 29.6)), ((-7, 28), (-7, 28.2)),
          ((-9.6, 26.4), (-8.5, 26.4)))
_SPARSE = (((-5.5, 30.4), (-5.5, 30.6)), ((-9, 26.9), (-9, 27.1)))


def _recoil(stem, *poses, side=False, east=False):
    flat = [tuple(tuple((0, u, z) if side else (u, 0, z) for u, z in tick) for tick in m) for m in (_BURST, _SPARSE)]
    _sequence(stem, *(replace(p, ticks=m) for p, m in zip(poses, (*flat, (), ()), strict=True)), east=east)


_FRONT_RECOIL = (
    replace(_HUG, turn=(-7, 8, 3), look=(-6, -1, 5), wind=(-1.4, 0, -4.6)),
    replace(_HUG, turn=(15, -7, -2), look=(-7, 1, 0), drop=2.4, hands=((-2, -5.8, 7), (2, -5.4, 7.8)),
            feet=((-3.4, 0.9, SOLE), (2.8, -1.2, SOLE)), wind=(0.4, 1, 1.6)),
    replace(_HUG, turn=(12, 3, 1), look=(-6, 0, -3), drop=1.6, hands=((-2.4, -5.8, 7.8), (2.2, -5.4, 8.4)),
            feet=((-3.4, 0.9, SOLE), (3, -0.6, SOLE)), wind=(0.2, 0.4, -0.6)),
    replace(_HUG, turn=(4, -5, 0), look=(-3, 1, 0), drop=0, feet=((-2.2, -1.8, SOLE), (2.7, 1, SOLE)),
            hands=((-3.8, -4, 8.8), (4.2, -3.6, 9.4))))
_recoil("hurt", *_FRONT_RECOIL)
# Seen from behind, the blow throws the tails up over the crown.
_recoil("hurt_back", *(replace(p, mirror=True, wind=wind) for p, wind in zip(
    _FRONT_RECOIL, ((-5, 0, 4), (-4, 0.4, 5), (-1, 0.4, 0), (0, 0, 0)), strict=True)))
_recoil("hurt_side", *(
    replace(_HUG, turn=(-6, 0, 0), look=(-5, 0, 0), drop=0, feet=((-1.7, -0.7, SOLE), (1.7, 0.7, SOLE)),
            wind=(-0.4, 0.6, 0.6)),
    replace(_HUG, turn=(12, 0, 0), drop=1.6, feet=((-1.8, -5.6, SOLE), (1.9, 5.2, SOLE)), wind=(0, -0.4, 1.8)),
    replace(_HUG, turn=(16, 0, 0), look=(4, 0, 0), drop=2.4, feet=((-1.8, -5.4, SOLE), (1.9, 5.8, SOLE)),
            wind=(0, 0.4, -0.8), sash=(0, 0.8, 0)),
    replace(_HUG, turn=(6, 0, 0), look=(3, 0, 0), drop=0.2, feet=((-1.7, -0.6, SOLE), (1.7, 0.9, SOLE)),
            hands=((-3, -4.4, 9.2), (3.4, -4, 9.8))),
), side=True, east=True)

# Hand chop. From the front it falls down his right side and sweeps the ground,
# from behind it swings over the head, in profile it stabs and hooks forward.
_WIDE = Pose(feet=((-4.1, -0.7, SOLE), (4.1, 0.8, SOLE)), drop=1)
_sequence(
    "chop",
    replace(_WIDE, turn=(0, -14, 3), look=(0, 2, -3), hands=((-10, -0.6, 14.4), (3.4, -4, 9.6)), drop=0.2,
            elbows=((0, 1, -0.4), (1, 0, -0.5))),
    replace(_WIDE, turn=(10, 14, -7), look=(-6, -2, 4), drop=2.6, hands=((-6.6, -2.4, 4.6), (8, -1.8, 12.4)),
            elbows=((-1, 0, 0), (0.6, 1, -0.4)), wind=(0.4, -1.4, 4),
            arcs=(((-12.4, -1, 19), (-11.8, -2.4, 9), (-8, -3.4, 2.4)),)),
    replace(_WIDE, turn=(20, 34, -5), look=(-9, -5, 3), drop=3.8, hands=((0.6, -7.2, 4.2), (6.4, 1, 8.2)),
            wind=(-1, 0.6, 0), arcs=(((-11, -4, 8.4), (-4, -10, -2.6), (6.6, -7, 3)),)),
    replace(_WIDE, turn=(8, 26, -2), look=(-3, -4, 1), drop=1.4, hands=((1.4, -5.6, 7.4), (6.2, 0.6, 8.4)),
            arcs=(((7.4, -5, 3.4), (9, -4.4, 4.2), (9.8, -4, 6.4)),)))
_sequence(
    "overhead",
    replace(_WIDE, turn=(6, -14, -2), look=(-2, 2, 1), drop=1.4, hands=((-7.6, 0.4, 9), (4, -4, 9)), wind=(0, 0, 0.4)),
    replace(_WIDE, turn=(-3, -8, 4), look=(-3, 1, -2), drop=0, hands=((-6.8, 0.4, 24.2), (7.2, -0.6, 9.4)),
            elbows=((-1, 0.6, 0), (1, 0.5, 0)), wind=(0, 0.3, -1.2),
            arcs=(((-7.6, 1, 27.2), (-11.4, 1, 26), (-11.2, 1, 11.6)),)),
    replace(_WIDE, turn=(4, 30, 5), look=(-2, -6, -4), drop=0.6, hands=((7.6, -3, 20.4), (6.6, 0.6, 8)),
            elbows=((0, -1, 0.6), (1, 0.5, 0)), wind=(0.6, 0.2, 0.6),
            arcs=(((8.8, -2.4, 22.4), (1.4, -2.4, 32.4), (-10.6, -2.4, 22)),)),
    replace(_WIDE, turn=(9, 24, 2), look=(-3, -4, -1), drop=1.2, hands=((2.4, -5.6, 10), (7, 0, 9.6)),
            arcs=(((10.8, -1, 21.4), (10.4, -1, 23.2), (8.8, -1, 25)),)))
_LUNGE = Pose(turn=(8, 0, 0), feet=((-2.2, -5.8, SOLE), (2.3, 5.6, SOLE)), drop=1.8)
_sequence(
    "stab",
    replace(_LUNGE, turn=(6, -22, 0), look=(-3, 4, 0), hands=((-1.4, -6, 9.6), (4.4, -4.6, 11)), wind=(0, 0.6, 1.2)),
    replace(_LUNGE, turn=(3, -30, 0), look=(-3, 6, 0), drop=-0.2, feet=((-1.6, -0.6, SOLE), (1.7, 0.5, SOLE)),
            hands=((-5.8, 0.6, 9), (3, -10.6, 13.6)), elbows=((-1, 0.6, 0), (0.6, 0.2, -1)), wind=(0, 1, -0.8),
            arcs=(((3.4, -4.6, 16.4), (3.4, -9, 16.6), (3.4, -12.6, 15)),)),
    replace(_LUNGE, turn=(12, -34, 0), look=(-6, 7, 0), drop=2.4, hands=((-5.6, 1.4, 8.4), (2.8, -10.4, 9.6)),
            wind=(0, 1.8, 2), sash=(0, 1.2, 0.6), arcs=(((3.2, -5.6, 16.2), (3.2, -20.4, 15.4), (3.2, -9.6, 6.4)),)),
    replace(_LUNGE, turn=(7, -12, 0), look=(-3, 2, 0), hands=((-4, -4.4, 9), (5.6, 1.8, 9.4)), wind=(0, 0.2, 0.4),
            arcs=(((3, -10, 6.4), (3, -12.4, 7), (3, -14, 8.6)),)), east=True)

# Spinning kicks with the left leg: a low hook in front, a crescent beside the
# head from behind, a straight side kick with the back turned in profile.
_CRANE = Pose(turn=(-2, 10, 4), look=(-1, -2, -3), drop=-0.4, shift=(-0.9, 0), hands=((-1.6, -4.4, 10), (3.4, -4, 12)),
              feet=((-1.5, 0, SOLE), (7.6, -1, 7.6)), knees=((-0.2, -1, 0), (0.5, -0.6, 0.6)),
              toes=((), (1.7, -0.6, -0.4)))
_sequence(
    "low_kick", _CRANE,
    replace(_CRANE, turn=(8, -16, 5), look=(-5, 3, -4), drop=2.4, shift=(0, 0), wind=(0.4, -1.4, 4),
            hands=((-7.8, -1.4, 12.2), (9.4, -2.6, 9.4)), feet=((-3, -0.6, SOLE), (2.6, -0.8, SOLE)), toes=((), ()),
            elbows=((-0.6, 1, -0.3), (0.3, 0.6, 0.6)), arcs=(((11.6, -1, 19), (11.4, -2.4, 10), (7.6, -3.6, 2.6)),)),
    replace(_CRANE, turn=(12, -28, -3), look=(-6, 6, 2), drop=2.2, hands=((-6.4, -2, 9.8), (4.6, -3.6, 10)),
            feet=((-2.8, -1, SOLE), (3.4, 2.8, 4.6)), knees=((-0.3, -1, 0), (0.7, -1, 0)), toes=((), (0.6, 1, -1.4)),
            sash=(1, 0.4, 0), arcs=(((-9.4, -4, 5.4), (1, -10.4, -4.6), (10.4, -4, 9.6)),)),
    replace(_CRANE, turn=(1, 4, 3), look=(-1, -1, -2), feet=((-1.5, 0, SOLE), (7.8, -1.6, 5)), wind=(0.2, 0.4, -0.6),
            arcs=(((-10.6, -3, 3.6), (-10, -3, 3.4), (-9.4, -3, 2.6)),)))
_sequence(
    "crescent",
    replace(_WIDE, turn=(8, 16, 0), look=(-3, -2, 0), drop=1.6, hands=((-3.4, -4, 9.4), (7.4, 0, 9)),
            feet=((-3.2, 1, SOLE), (3.4, -1.4, SOLE))),
    replace(_CRANE, turn=(-3, 12, 2), look=(0, -2, -1), drop=-0.2, hands=((-7.4, 0, 9.6), (6.6, -2.4, 14.6)),
            elbows=((-1, 0.5, 0), (1, 0.6, -0.4)), feet=((-1.7, 0.4, SOLE), (7.2, 0.4, 7.4)),
            toes=((), (1.3, -0.6, -0.9)), arcs=(((8, 1, 17.2), (10.8, 1, 13.6), (10.4, 1, 7.4)),)),
    replace(_CRANE, turn=(-8, 16, -11), look=(4, -2, -6), drop=0.4, hands=((-7.4, 0.4, 8.8), (5.6, 0.6, 9.4)),
            elbows=((-1, 0.5, 0), (1, 0.6, -0.4)), feet=((-1.7, 0.4, SOLE), (6.8, -3.4, 22.6)),
            knees=((-0.2, -1, 0), (1, 0.2, 0)), toes=((), (-0.6, -0.4, 2.1)), wind=(-0.8, 0.4, 1.4), sash=(0.8, 0.4, 0),
            arcs=(((5.4, -4, 26.8), (11, -3, 26.6), (10.4, 1, 8.4)),)),
    replace(_CRANE, turn=(0, 8, 1), look=(-1, -1, 0), drop=-0.2, hands=((-7.4, 0, 9.4), (6.4, -2.6, 13.8)),
            elbows=((-1, 0.5, 0), (1, 0.6, -0.4)), feet=((-1.7, 0.4, SOLE), (7, -1, 6.6)), toes=((), (1.3, -0.8, -0.9)),
            arcs=(((4.6, -3, 28), (2.6, -3, 29.2), (-0.6, -3, 29)),)))
_SIDE = replace(_CRANE, shift=(0, 0.6))
_sequence(
    "side_kick",
    replace(_SIDE, turn=(0, -12, 0), look=(-2, 2, 0), hands=((-3, -5.4, 9.2), (4.6, 1.4, 12)),
            feet=((-1.2, 0, SOLE), (2.4, 2.8, 6.4)), knees=((-0.2, -1, 0), (0.4, -1, 0.4)), toes=((), (0.2, 0.8, -1.7)),
            wind=(0, 0.8, 0.8)),
    replace(_SIDE, turn=(-9, -68, 0), look=(0, 0, 0), hands=((-3.6, -5.4, 11), (3.6, -6.8, 13)), drop=0.4,
            feet=((-0.8, 1, SOLE), (2, -13.4, 8)), toes=((), (0.2, -0.8, 1.7)), wind=(5, 9, 1.6), sash=(0, 1.6, 0.8),
            arcs=(((4.6, -12, 8.6), (4.8, -2, 8.6), (4.8, 6, 8.6)), ((4.8, 7.4, 8.6), (4.8, 8.2, 8.6), (4.8, 9, 8.6)))),
    replace(_SIDE, turn=(-6, -52, 0), look=(0, 0, 0), hands=((-3.6, -4.8, 10.8), (3.8, -5.6, 13)), drop=0.4,
            feet=((-0.8, 1, SOLE), (2.2, -8.6, 13)), knees=((-0.2, -1, 0), (0.2, -1, -1)), toes=((), (0.2, -0.6, 1.8)),
            wind=(0, 1, -0.6), sash=(0, 1, 0.4),
            arcs=(((3, -8, 16.6), (3, -14.6, 15.4), (3, -10.6, 8)), ((3, -10.6, 8), (4, -8, 7), (4.8, 3, 7)))),
    replace(_SIDE, turn=(1, -6, 0), look=(-1, 1, 0), hands=((-3.4, -4.4, 8.8), (4.4, -3.4, 9.2)),
            feet=((-1.2, 0, SOLE), (2, 1.4, 4.4)), knees=((-0.2, -1, 0), (0.2, -1, 0)), toes=((), (0.2, -0.8, -1.7)),
            wind=(0, 0.3, 0)), east=True)

# Throw: the hand draws from the belt, the spin releases, and the arm stays out.
_DRAW = Pose(turn=(5, 14, 0), look=(-2, -2, 0), drop=0.3, hands=((1.6, -4.4, 9.4), (3.6, -3.6, 11.4)),
             feet=((-3.4, -1, SOLE), (3.8, 1, SOLE)))
_CAST = replace(_DRAW, turn=(5, -16, 6), look=(-3, 3, -4), drop=0.9, shift=(-0.4, 0),
                hands=((-10.2, 0.6, 19.6), (6, -2.4, 9.4)), elbows=((0, 0.6, -1), (1, 0.4, 0)),
                feet=((-2, -1.8, SOLE), (7, 1.6, SOLE)), wind=(-1.4, 0.6, -0.8))
_sequence(
    "throw", _DRAW,
    replace(_DRAW, turn=(17, -20, 0), look=(-9, 4, 0), drop=3.8, hands=((-8, -3, 5.2), (7.4, -1.4, 8.2)),
            feet=((-4, -1, SOLE), (4.8, 0.4, SOLE)), wind=(0.6, -1.2, 3.4),
            arcs=(((-5, -5.6, 2.6), (0.6, -8.4, 0.4), (6, -4.6, 5.6)),)),
    _CAST,
    replace(_CAST, turn=(3, -13, 5), drop=0.7, hands=((-10, 0.8, 20.6), (6.2, -1.6, 9)), wind=(-0.2, 0.2, 0.2)))
_RELEASE = replace(_DRAW, turn=(9, 10, -4), look=(-3, -2, 3), drop=0.8, hands=((-7.2, -1, 5.4), (3.6, -4, 8.8)))
_sequence(
    "throw_back",
    replace(_DRAW, turn=(4, 8, 0), look=(-1, -1, 0), hands=((-2.4, -4.2, 9), (6, -0.6, 8.4))),
    replace(_DRAW, turn=(-2, -10, 3), look=(-3, 2, -2), drop=-0.4, hands=((-10.8, 0.4, 13.8), (8.4, 0, 10.6)),
            elbows=((0, 1, -0.4), (0.5, 1, 0)), wind=(0.8, 0.2, 0.8),
            arcs=(((1, 0, 28.8), (-6, 0, 30), (-11.4, 0, 21.4)),)),
    _RELEASE,
    replace(_RELEASE, turn=(7, 7, -3), drop=0.6, hands=((-7.2, -0.6, 5.8), (3.8, -3.8, 9)), wind=(-0.4, 0.3, 0.4)))
_WOUND = replace(_LUNGE, turn=(5, 24, 0), look=(-2, -5, 0), drop=1.3, hands=((-3.6, -4.4, 9), (5.6, 6.2, 17.6)),
                 elbows=((-1, 0, -0.4), (0.8, 0.6, -0.4)), feet=((-2.1, -4.8, SOLE), (2.3, 4.6, SOLE)))
_sequence(
    "throw_side",
    replace(_WOUND, turn=(5, -8, 0), look=(-2, 2, 0), drop=1, hands=((-1.6, -5, 9.6), (3.8, -4, 11)),
            feet=((-2.1, -3.2, SOLE), (2.3, 3, SOLE))),
    replace(_WOUND, turn=(3, -26, 0), look=(-3, 6, 0), drop=-0.1, hands=((-5.4, 4.6, 9.6), (3.2, -10.8, 13)),
            elbows=((-1, 0.6, 0), (0.6, 0.2, -1)), feet=((-1.6, -0.9, SOLE), (1.8, 0.8, SOLE)), wind=(4, 7, 0.6),
            sash=(0, 0.8, 0.4), arcs=(((3.4, -11, 10.6), (3.4, -8, 6.4), (3.4, -3.2, 9.6)),)),
    _WOUND,
    replace(_WOUND, turn=(4, 20, 0), look=(-2, -4, 0), drop=1.1, hands=((-3.6, -4.2, 9.2), (5.8, 7, 18.4)),
            wind=(0, 0.4, 0.8)), east=True)


def _cycle(stem):
    return tuple(f"{stem}_{i}" for i in range(4))


ANIMATIONS = {0: ("idle_0", "idle_1"), 1: _cycle("walk")}
DIRECTIONS = {
    2: (_cycle("hurt"), _cycle("hurt_back"), _cycle("hurt_side"), _cycle("hurt_side_e")),
    6: (_cycle("chop"), _cycle("overhead"), _cycle("stab"), _cycle("stab_e")),
    7: (_cycle("low_kick"), _cycle("crescent"), _cycle("side_kick"), _cycle("side_kick_e")),
    8: (_cycle("throw"), _cycle("throw_back"), _cycle("throw_side"), _cycle("throw_side_e")),
}


def _joint(root, end, upper, lower, pole):
    """Bend one limb towards `pole`. A reach beyond its length stretches it straight."""
    root, end, pole = (np.asarray(v, dtype=float) for v in (root, end, pole))
    span = end - root
    reach = np.linalg.norm(span)
    axis = span / reach
    if reach >= upper + lower:
        return tuple(root + span * upper / (upper + lower))
    along = (upper**2 - lower**2 + reach**2) / (2 * reach)
    side = pole - axis * (pole @ axis)
    side /= max(np.linalg.norm(side), 1e-6)
    return tuple(root + axis * along + side * np.sqrt(max(upper**2 - along**2, 0)))


def _flip(points, sign):
    return tuple((sign * x, y, z) for x, y, z in points)


def _rig(pose):
    # Mirror the targets: the tails stay knotted on his right in either profile.
    sign = -1 if pose.mirror else 1

    def turn(rotation):
        return rotation[0], sign * rotation[1], sign * rotation[2]

    rig = Rig(_default_pose(torso_offset=(sign * pose.shift[0], pose.shift[1], 0.5 - pose.drop),
                            torso_rot=turn(pose.turn), head_rot=turn(pose.look), grid_pad=(68, 72, 66)), neck_up=0.9)
    for i, side in enumerate((-1, 1)):
        j = i if sign > 0 else 1 - i
        (hand, elbow), (foot, knee) = (_flip(p, sign) for p in ((pose.hands[j], pose.elbows[j]),
                                                              (pose.feet[j], pose.knees[j])))
        shoulder = rig.world_of_torso((side * 3.8, 0, 12.6))
        hip = rig.world_of_torso((side * 1.7, 0, 7.4))
        toe = _flip((pose.toes[j],), sign)[0] if pose.toes[j] else (side * 0.4, -1.6, -1)
        rig.arms[i] = shoulder, _joint(shoulder, hand, 3.4, 3.4, elbow), hand
        rig.legs[i] = hip, _joint(hip, foot, 3.1, 3, knee), foot, toe, foot[2] == SOLE
    return rig


def _cloth(d, colours):
    return shade(d, colours.grey[2:] + (P["DARK_DEEP"],), t=(0.6, 0.12, -0.42))


def _limb(xyz, a, b, c, radii, colours, bands):
    """Grey cloth bound with black, and a light guard over the elbow or knee."""
    upper = sd_capsule(*xyz, *a, *b, radii[0], radii[1])
    lower = sd_capsule(*xyz, *b, *c, radii[1], radii[2])
    d = smin(upper, lower, 0.3)
    color = _cloth(d, colours)
    t = np.where(upper < lower, Rig.along(*xyz, a, b), 1 + Rig.along(*xyz, b, c))
    for start, stop in bands:
        color = put(color, (t > start) & (t < stop), P["HAIR_DEEP"])
    out = np.subtract(b, np.add(a, c) / 2)
    pad = b + 0.6 * out / max(np.linalg.norm(out), 0.6)
    guard = sd_ellipsoid(*xyz, *pad, radii[1], radii[1], radii[1])
    color = put(color, guard < d, shade(guard, colours.grey[:1] + colours.grey[2:]))
    return np.minimum(d, guard), color


def _legs(rig, colours):
    xyz = rig.X, rig.Y, rig.Z
    for (hip, knee, ankle, toe, planted), (boot, _, _) in zip(
            rig.legs, rig.boot_sdfs(r=(1.35, 1.4), cuff=(1.4, 1.5, 1.2)), strict=True):
        leg, color = _limb(xyz, hip, knee, ankle, (1.65, 1.4, 1.2), colours, ((0.3, 0.45), (1.6, 1.75)))
        rig.col = put(rig.col, leg <= 0, color)
        color = _cloth(boot, colours)
        # Split-toed boots: a dark seam runs back from the tip.
        along = Rig.along(*xyz, ankle, np.add(ankle, toe))
        side = (rig.X - ankle[0]) - toe[0] * along
        color = put(color, (along > 1.1) & (np.abs(side) < 0.26), P["HAIR_DEEP"])
        if planted:
            color = put(color, rig.Z < 0.5, P["HAIR_DEEP"])
        rig.col = put(rig.col, boot <= 0, color)


def _torso(rig, pose, colours):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    chest = sd_round_box(x, y, z, 0, 0, 11.2, 3.7, 2.6, 3.2, 1.4)
    hips = sd_ellipsoid(x, y, z, 0, 0, 7.9, 3.4, 2.7, 1.9)
    d = smin(chest, hips, 0.5)
    color = shade(d, BLACK)
    # The jacket crosses over a light collar and leaves black at the flanks.
    cloth = _cloth(d, colours)
    lapel = (y < -0.8) & (np.abs(ax - 0.5 * (z - 9.4)) < 0.95) & (z > 9)
    color = put(color, lapel, cloth)
    color = put(color, (y < 0) & (ax < 0.45 * (z - 10.6)) & (z > 11), colours.grey[2])
    color = put(color, (y < 0) & (ax < 0.55) & (z > 11.6), colours.grey[0])
    color = put(color, (y > 0.6) & (ax > 1.6) & (z > 11.4), cloth)
    rig.col = put(rig.col, d <= 0, color)

    belt = sd_round_box(x, y, z, 0, 0, 8.7, 3.7, 2.9, 0.75, 0.45)
    knot = sd_round_box(x, y, z, -0.6, -2.7, 7.6, 1, 0.7, 0.9, 0.4)
    color = put(shade(belt, (colours.scarf[0],) * 2 + (colours.scarf[1],) * 2), (z < 8.6) | (ax > 2.4), colours.scarf[1])
    color = put(color, (y > 1.6) & (ax < 2.6), P["HAIR_DEEP"])
    rig.col = put(rig.col, belt <= 0, color)
    rig.col = put(rig.col, knot <= 0, colours.scarf[1])


def _straps(rig, pose, colours):
    """The red cord knots at the shoulders, crosses the back and hangs over the hips."""
    xyz = x, _, z = rig.Tx, rig.Ty, rig.Tz
    light, mid, dark = colours.band
    drift = np.array(pose.sash) * (-1 if pose.mirror else 1, 1, 1)
    for side in (-1, 1):
        cross = np.array((0, 2.7, 10.4))
        strands = (
            (sd_capsule(*xyz, side * 3.9, 1.9, 14.3, *cross, 0.75, 0.65), 0.15),
            (sd_bezier_spike(*xyz, cross, (side * 1.9, 3.7, 8.7), np.add((side * 3.2, 3.7, 6.6), drift),
                             0.7, 0.95, 0.85, steps=6), 0.25),
            (sd_bezier_spike(*xyz, (side * 3, -2.4, 9), (side * 3.6, -2.7, 7.8),
                             np.add((side * 3.6, -2.5, 7.3 + 0.6 * side), drift * 0.4), 0.6, 0.75, 0.5, steps=4), 0.3),
        )
        for d, core in strands:
            color = np.where(d < -core, mid, dark)
            color = put(color, (d < -core) & (np.sin(3 * x + 2.4 * z) > 0.5), light)
            rig.col = put(rig.col, d <= 0, color)
        # Two loops of the bow above each shoulder guard.
        pad = sd_ellipsoid(*xyz, side * 4.7, 1.9, 13, 1.25, 1.35, 1.2)
        rig.col = put(rig.col, pad <= 0, shade(pad, colours.grey[:1] + colours.grey[2:]))
        bow = np.minimum(sd_ellipsoid(*xyz, side * 4.7, 2.7, 14.8, 1.35, 1.15, 0.95),
                         sd_ellipsoid(*xyz, side * 4, 3.4, 13.7, 0.95, 1, 1.2))
        rig.col = put(rig.col, bow <= 0, shade(bow, (light, mid, dark, dark)))


def _arms(rig, colours):
    xyz = rig.X, rig.Y, rig.Z
    for shoulder, elbow, hand in rig.arms:
        arm, color = _limb(xyz, shoulder, elbow, hand, (1.4, 1.25, 1.1), colours, ((0.35, 0.55), (1.6, 1.75)))
        rig.col = put(rig.col, arm <= 0, color)
        fist = sd_round_box(*xyz, *hand, 1.25, 1.25, 1.2, 0.7)
        rig.col = put(rig.col, fist <= 0, shade(fist, (colours.grey[3], colours.grey[4], P["DARK_DEEP"], P["HAIR_DEEP"])))


def _head(rig, pose, colours):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    grey = colours.grey
    light, mid, dark = colours.band

    # Black hood. The face turns sharply back beside the nose, and each eye bends
    # around that corner: one upright eye from the front and from its own side.
    hood = sd_ellipsoid(x, y, z, 0, 0.2, 16.8, 5.2, 5.2, 4)
    visor = sd_round_box(x, y, z, 0, -1.4, 16.2, 4.9, 4.3, 2.4, 0.2)
    hood = np.maximum(np.minimum(hood, visor), 0.93 * ax - 0.36 * y - 4.05)
    rig.col = put(rig.col, hood <= 0, shade(hood, BLACK))
    front = (hood <= 0) & (y < -1.2)
    if pose.shut:
        rig.col = put(rig.col, front & (ax > 0.9) & (y < -3.6) & (np.abs(z - 15.6) < 0.5), grey[4])
    else:
        eye = front & (ax > 1.45) & (y < -4.4)
        rig.col = put(rig.col, front & (ax > 0.4) & (ax < 1.45) & (np.abs(z - 16.4) < 0.5), grey[4])
        rig.col = put(rig.col, eye & (z > 14.5) & (z < 16), P["EYE_WHITE"])
        rig.col = put(rig.col, eye & (z >= 16) & (z < 17.1), grey[0])

    # The mask covers the nose and narrows to a point under the chin.
    mask = sd_ellipsoid(x, y, z, 0, -1.1, 13.7, 5.3, 4.9, 2.5)
    point = sd_ellipsoid(x, y, z, 0, -3.1, 12.7, 2.6, 2, 1.1)
    mask = np.maximum(smin(mask, point, 0.7), z - 14.5 - 0.4 * np.maximum(ax - 3.6, 0))
    mask = np.maximum(mask, y - 1.6)
    color = np.where((ax < 3.3) & (np.abs(z - 13.3) < 0.9) & (y < -1), colours.scarf[0], colours.scarf[1])
    rig.col = put(rig.col, mask <= 0, color)

    # Mesh crest over the crown, dark plates at the sides inside a lighter rim.
    cap = sd_ellipsoid(x, y, z, 0, 0, 20.9, 5.4, 5.5, 5.4)
    around = np.arctan2(y, z - 19.5) * 6
    mesh = np.where(np.floor(around) % 4 < 2, grey[0], grey[1])
    color = np.where((np.floor(x + 1.5) + np.floor(around)) % 2 == 0, mesh, grey[2])
    color = put(color, ax > 1.5, grey[2])
    rim = np.hypot(y, z - 21.4)
    color = put(color, (ax > 2.4) & (rim < 3.3), grey[4])
    color = put(color, (ax > 2.4) & (rim < 3.3) & (y < -1.6), grey[3])
    glint = np.abs(np.abs(np.arctan2(y, z - 21.4)) - 0.95) < 0.15
    color = put(color, (ax > 1.5) & (rim >= 3.3) & glint, grey[0])
    rig.col = put(rig.col, (cap <= 0) & (z > 18), color)

    band = np.maximum(sd_ellipsoid(x, y, z, 0, 0, 19.7, 6.4, 6, 4.6), np.abs(z - 19.7) - 1.8)
    folds = (y > 2.5) & (np.sin(2.1 * x + 1.9 * z) > 0.55)
    bright = (np.abs(z - 19.7) < 0.9) & (((y < -3) & (ax > 1.9) & (ax < 4.4)) | ((np.abs(y) < 2.7) & (z < 19.8)))
    color = np.where(np.abs(z - 19.7) > 1, dark, mid)
    color = put(color, bright | folds, light)
    rig.col = put(rig.col, band <= 0, color)
    plate = sd_round_box(x, y, z, 0, -5.4, 19.8, 1.5, 1.25, 1.05, 0.15)
    color = np.where(z > 19.8, np.where(ax < 0.5, P["EYE_WHITE"], grey[0]), np.where(ax < 0.5, grey[0], grey[2]))
    rig.col = put(rig.col, plate <= 0, color)

    knot = sd_ellipsoid(x, y, z, -1.3, 5.7, 18.7, 1.9, 1.3, 1.9)
    rig.col = put(rig.col, knot <= 0, shade(knot, (light, mid, dark, dark)))
    gust = np.array(pose.wind) * (-1 if pose.mirror else 1, 1, 1)
    root = np.array((-1.6, 6, 19))
    for bend, tip in (((-6.2, 9.6, 18), (-6.4, 7.4, 22.6)), ((-1.8, 9.6, 18.6), (-3.2, 7.4, 13.6))):
        reach = np.add(tip, gust) - root
        reach *= min(1, 8 / np.linalg.norm(reach))  # cloth does not stretch in a gust
        tail = sd_bezier_spike(x, y, z, root, np.add(bend, gust * 0.4), root + reach, 0.9, 1.35, 1.05, steps=8)
        rig.col = put(rig.col, tail <= 0, shade(tail, (mid, mid, dark, dark)))


def build(char_name, pose_name):
    pose = POSES[pose_name]
    colours = COLOURS[char_name]
    rig = _rig(pose)
    _legs(rig, colours)
    _torso(rig, pose, colours)
    _straps(rig, pose, colours)
    _arms(rig, colours)
    _head(rig, pose, colours)
    sign = -1 if pose.mirror else 1
    xyz = rig.X, rig.Y, rig.Z
    for arc in pose.arcs:
        d = sd_bezier_spike(*xyz, *_flip(arc, sign), 0.35, 0.95, 0.4)
        rig.col = put(rig.col, (d <= 0) & (rig.col == 0), P["EYE_WHITE"])
    for start, end in pose.ticks:
        a, b = _flip((start, end), sign)
        d = sd_capsule(*xyz, *a, *b, 0.62)
        rig.col = put(rig.col, d <= 0, P["EYE_WHITE"])
    return rig.finish()
