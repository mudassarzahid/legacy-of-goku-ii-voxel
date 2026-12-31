"""Cooler, CharacterDef 34. Joint targets are in field pixels, looking down -Y."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Pose:
    hip: tuple = (0, 0, 16)
    turn: tuple = (0, 0, 0)
    look: tuple = (-4, 0, 0)
    # Elbow and hand centres, in world space so the hand can cross the chest.
    right: tuple = ((-8.63, -0.8, 21.3), (-6.4, -2.2, 15.9))
    left: tuple = ((8.63, -0.8, 21.3), (6.4, -2.2, 15.9))
    # Knee, ankle and direction of the toes. None uses the planted stance.
    legs: tuple = (None, None)
    width: float = 6.4
    stride: float = 0
    # Signed lateral curve, depth, tip height, inward curl.
    tail: tuple = (-23, 19, 33, 7)
    arc: tuple = ()
    palm: int = 0
    recoil: bool = False
    flight: float | None = None
    mirror: bool = False


def _walk(side, passing):
    if passing:
        lifted = (3, -5, 14), (3, 2, 8), (0, -0.5, -1)
        arms = ((-6, -2, 23), (-5, -6, 21)), ((7, 4, 23), (7, 1, 18))
        return Pose(turn=(7, -8, 0), legs=(None, lifted), width=3, right=arms[0], left=arms[1],
                    tail=(-7, 20, 32, 5), mirror=side < 0)
    return Pose(hip=(0, 0, 14), turn=(9, -23, -4), width=3.5, stride=9.6,
                right=((-8, 6, 21), (-8, 3, 16)), left=((6, -8, 21), (6, -12, 25)),
                tail=(17, 25, 32, 5), mirror=side < 0)


def _fly(bob, wave, beat):
    h = 13 + bob
    limbs = []
    arms = []
    for side in (-1, 1):
        z = h - side * (1.8 + beat)
        limbs.append(((side * 3, 5, z - 1), (side * 3.8, 12, z + wave + 1), (side * 0.3, 1, 0.5)))
        arms.append(((side * (9 + beat), -5, h - 1), (side * (11 + beat), 0, h + 1 + wave)))
    return Pose(hip=(0, -2, h), turn=(82 + 3*wave, 0, 0), look=(12 + 4*wave, 0, 0),
                right=arms[0], left=arms[1], legs=tuple(limbs), flight=wave)


_RECOIL = Pose(hip=(1, 0, 15), turn=(-7, -22, 6), look=(-10, -12, 6), width=7, stride=-3,
               right=((-8, -1, 21), (-4, -6, 24)), left=((7, -6, 20), (1, -8, 25)),
               tail=(-9, 19, 39, 3), recoil=True)
_READY = Pose(turn=(0, -34, -4), width=3, stride=-7, right=((-11, 4, 27), (-12, -1, 25)),
              left=((6, -4, 21), (5, -6, 16)), tail=(19, 16, 36, 7))
_CROUCH = Pose(hip=(3, 0, 12), turn=(10, 0, -4), look=(-8, 0, 0), width=10, stride=-5,
               right=((-5, -3, 16), (-5, -6, 10)), left=((12, 0, 22), (15, -4, 19)),
               tail=(-11, 16, 42, 15))
_FOLLOW = Pose(hip=(2, 0, 12.5), turn=(11, 46, 9), look=(-6, 10, 1), width=10, stride=-5,
               right=((1, -8, 18), (6, -11, 13)), left=((10, 6, 24), (13, 3, 21)),
               tail=(-21, 17, 35, 7))
_GUARD = ((4, -8, 25), (-1, -11, 29))
_KICK = Pose(hip=(0, 0, 16), turn=(-8, -44, -7), right=((-7, 6, 22), (-8, 3, 18)),
             left=_GUARD, width=2, tail=(22, 14, 33, 6))

POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(turn=(0, 15, -4), look=(-5, -12, 4),
                   right=((-9, -3, 22.5), (-4, -5.35, 25.8)), left=((8.7, 2, 22), (6.6, -1, 16.3)),
                   tail=(-23, 19, 40, 13)),
    "walk_0": _walk(1, True),
    "walk_1": _walk(1, False),
    "walk_2": _walk(-1, True),
    "walk_3": _walk(-1, False),
    "hurt_0": replace(_walk(1, True), recoil=True, look=(-9, 0, 0)),
    "hurt_1": _RECOIL,
    "hurt_2": replace(_RECOIL, turn=(-14, -32, 10), look=(-15, -18, 8), width=9, stride=-6,
                      right=((-8, 0, 22), (-3, -6, 27)), left=((6, -6, 23), (0, -8, 28)),
                      tail=(3, 20, 46, 6)),
    "hurt_3": replace(_RECOIL, tail=(-4, 18, 39, 6)),
    "ki_blast_0": replace(_READY, right=((-11, 4, 26), (-13, 1, 31)), palm=-1),
    "ki_blast_1": replace(_CROUCH, turn=(8, -28, 4), left=((10, -9, 22), (12, -15, 23)), palm=1,
                          tail=(-19, 17, 37, 8)),
    "ki_blast_2": replace(_CROUCH, turn=(7, 31, -6), right=((-6, -9, 23), (-8, -15, 23)),
                          left=((10, 3, 17), (9, -1, 12)), palm=-1, tail=(2, 20, 44, 6)),
    "fly_0": _fly(0, -1, 0),
    "fly_1": _fly(1, 0, 1),
    "fly_2": _fly(2, 1, 0),
    "fly_3": _fly(1, 0, -1),
}

# The same four slots have different swing planes in the front and side art.
# Control points describe the white edge of the swing, in time order.
_DOWN = (
    _READY,
    replace(_CROUCH, arc=((-21, -2, 39), (-23, -10, 24), (-17, -15, 11), (-6, -13, 7))),
    replace(_FOLLOW, arc=((-15, -8, 14), (-9, -16, 1), (7, -16, 1), (16, -6, 9))),
    replace(_FOLLOW, hip=(2, 0, 13.5), right=((2, -8, 20), (8, -10, 17)),
            tail=(-21, 15, 29, 9), arc=((11, -9, 7), (15, -9, 8), (17, -7, 10), (18, -5, 12))),
)
_ACROSS = (
    replace(_READY, right=((-9, 6, 21), (-6, 3, 16)), left=((5, -4, 21), (3, -8, 22))),
    Pose(hip=(0, 0, 14), turn=(7, 27, -5), width=4, stride=10,
         right=((-7, -10, 26), (-6, -17, 26)), left=((9, 5, 21), (9, 1, 17)),
         tail=(6, 25, 37, -5), arc=((-16, 2, 28), (-19, -6, 29), (-14, -16, 28), (-7, -19, 26))),
    Pose(hip=(0, 0, 13.5), turn=(9, 40, -2), width=5, stride=10,
         right=((-5, -10, 24), (1, -16, 21)), left=((10, 9, 23), (11, 9, 18)),
         tail=(11, 24, 40, -3), arc=((-16, -6, 28), (-10, -29, 27), (10, -29, 20), (15, -5, 19))),
    Pose(hip=(0, 0, 14), turn=(7, 56, 1), width=5, stride=10,
         right=((-1, -10, 23), (5, -11, 20)), left=((8, 8, 22), (10, 7, 17)),
         tail=(14, 18, 31, 8), arc=((9, -19, 21), (13, -17, 20), (14, -13, 20), (16, -9, 20))),
)
_KICKS = (
    replace(_READY, mirror=True, width=3, stride=0,
            legs=(((-9, -4, 13), (-6, 2, 8), (0, -0.4, -1)), None)),
    replace(_KICK, legs=(None, ((-6, -5, 15), (-13, -10, 15), (-1, -0.5, 0))),
            arc=((-14, -10, 9), (-9, -12, 1), (10, -12, 1), (13, -8, 9))),
    replace(_KICK, turn=(-12, -54, -13), legs=(None, ((-6, -6, 19), (-13, -11, 23), (-1, -0.5, 0.5))),
            tail=(24, 13, 27, 4), arc=((-14, -10, 14), (-18, -11, 16), (-20, -11, 20), (-21, -11, 24))),
    replace(_KICK, turn=(3, 10, -3), left=((9, 1, 24), (12, -3, 21)), width=5,
            legs=(None, ((9, -3, 12), (15, -4, 7), (0.7, -0.2, -1))), tail=(-21, 17, 33, 8)),
)
_SIDE_KICKS = (
    _KICKS[0],
    replace(_KICK, legs=(None, ((2, -8, 15), (3, -16, 15), (0, -1, 0))),
            arc=((6, -3, 7), (7, -16, 6), (7, -20, 10), (6, -21, 15))),
    replace(_KICK, turn=(-16, -37, -8), legs=(None, ((2, -7, 19), (3, -15, 22), (0, -1, 0.4))),
            tail=(13, 22, 11, -5), arc=((6, -12, 11), (6, -24, 15), (6, -24, 24), (5, -15, 31))),
    replace(_KICK, turn=(5, -9, 0), left=((8, 2, 21), (6, -4, 20)),
            legs=(None, ((3, -6, 12), (4, 0, 8), (0, 0.5, -1))), tail=(16, 21, 7, 6)),
)


# The other bracer comes up to guard his face on the return stroke.
_RISING = (
    _ACROSS[0],
    replace(_ACROSS[1], right=((-7, -10, 23), (-6, -17, 22)),
            arc=((-12, 0, 22), (-10, -8, 21), (-8, -14, 21), (-5, -18, 22))),
    replace(_ACROSS[2], right=((-6, -10, 24), (-2, -17, 26)),
            arc=((-15, -4, 21), (-10, -29, 21), (10, -29, 28), (12, -6, 28))),
    replace(_ACROSS[3], right=((-3, -9, 25), (2, -13, 30)),
            arc=((10, -19, 28), (12, -16, 31), (14, -12, 33), (16, -9, 34))),
)

# In the rear view the white arcs rise above the helmet. The upstage
# hand and foot have to clear it to read against the silhouette.
_OVERHEAD = (
    replace(_CROUCH, right=((-10, -6, 25), (-12, -9, 31)), tail=(14, 11, 12, 6),
            arc=((-20, -5, 15), (-22, -9, 32), (-15, -10, 45), (-5, -9, 48))),
    replace(_FOLLOW, right=((-4, -10, 26), (1, -12, 33)), tail=(-21, 19, 22, -5),
            arc=((-16, -9, 38), (-13, -11, 53), (9, -11, 55), (16, -8, 39))),
    replace(_FOLLOW, right=((1, -9, 25), (8, -11, 27)), tail=(-21, 14, 30, 8),
            arc=((12, -9, 42), (14, -9, 41), (16, -7, 39), (16, -5, 36))),
)
_HIGH_KICKS = (
    replace(_KICK, turn=(-21, -48, -11), legs=(None, ((2, -6, 23), (5, -8, 31), (0, -0.5, 1))),
            arc=((3, -10, 45), (-7, -12, 40), (-14, -11, 31), (-17, -8, 23))),
    replace(_KICK, turn=(-16, -38, -7), legs=(None, ((3, -4, 24), (3, -7, 33), (0, -0.2, 1))),
            tail=(-17, 19, 29, -3), arc=((9, -10, 43), (3, -11, 48), (-6, -11, 46), (-10, -9, 44))),
)


def _sequence(name, poses, mirror=False, start=0):
    names = tuple(f"{name}_{i}" for i in range(start, start+len(poses)))
    for key, pose in zip(names, poses, strict=True):
        POSES[key] = replace(pose, mirror=pose.mirror != mirror)
    return names


DIRECTIONS = {}
for anim, hand, swing in ((6, "r", _ACROSS), (7, "l", _RISING)):
    front = _sequence("punch_" + hand, _DOWN, mirror=anim == 7)
    back = front[:1] + _sequence("overhead_" + hand, _OVERHEAD, mirror=anim == 7, start=1)
    profile = _sequence("slash_" + hand, swing, mirror=anim == 7)
    DIRECTIONS[anim] = (front, back, profile, profile)
front = _sequence("kick", _KICKS)
back = front[:1] + _sequence("high_kick", _HIGH_KICKS, start=1) + front[3:]
profile = _sequence("roundhouse", _SIDE_KICKS)
DIRECTIONS[8] = (front, back, profile, profile)
