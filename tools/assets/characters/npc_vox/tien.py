"""Tien, CharacterDef 121. Joint positions in GBA pixels, left shoulder at +X."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

_GI = ramp("PIC_HI", "PIC_MID", "PIC_SH", "PIC_DEEP")
_RED = ramp("BANDANA_MID", "RED_HI", "BANDANA_SH", "RED_SH")
_BOOT = ramp("HAT_HI", "A16_MID", "A16_SH", "A16_DEEP")


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, -6, 0)
    look: tuple = (-3, 0, 0)
    right: tuple = ((-5.3, 0.9, 12.3), (-5.45, 0.45, 8.5))
    left: tuple = ((5.3, -0.5, 12.3), (5.45, -1.6, 8.4))
    width: float = 2.45
    stride: float = -0.75
    drop: float = 0
    shift: float = 0
    step: float = 0
    shut: bool = False
    wince: bool = False
    wind: float = 0
    kick: tuple = ()
    palm: int = 0
    ticks: tuple = ()
    arc: tuple = ()
    flip: int = 1
    flight: tuple = ()
    fall: tuple = ()
    head: tuple = (0, 0, 0)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(shut=True, turn=(-5, -2, 0), look=(2, 0, 0), wind=0.6,
                   right=((-5.3, 0.1, 12.6), (-5.45, -1.5, 9.1)),
                   left=((5.3, -0.1, 12.7), (5.45, -2.7, 9.8))),
}


def _sequence(stem, poses, flip=1):
    names = tuple(f"{stem}_{i}" for i in range(len(poses)))
    for name, pose in zip(names, poses, strict=True):
        POSES[name] = replace(pose, flip=pose.flip * flip)
    return names


def _profiles(stem, poses):
    return _sequence(stem, poses), _sequence(stem + "_e", poses, -1)


def _walk(sign, passing):
    if passing:
        return Pose(turn=(4, 3, 2), look=(-2, 0, -2), shift=-0.76, width=1.94, stride=-0.42, step=1.8,
                    right=((-5.1, 0.1, 12), (-5.15, -1.6, 8.5)), left=((5.45, 1, 12.1), (5.5, 0, 8.4)),
                    wind=-0.55 * sign, flip=-sign)
    return Pose(turn=(7, 17, -3), look=(-2, 4, 2), drop=1.18, stride=-3.85, width=1.84, shift=0.38,
                right=((-4.55, -3.2, 11.2), (-3.15, -6.2, 12.05)), left=((5, 2.4, 11.1), (5, 3.72, 8.1)),
                wind=1.55 * sign, flip=sign)


# The raised fist is beside the temple, clear of the ear in front of it.
_UP = Pose(turn=(-3, 0, 0), look=(-6, 0, 0), stride=0, width=2.9,
           right=((-6.85, -3.4, 18.55), (-7.38, -3.8, 24.05)), left=((6.85, -3.4, 18.55), (7.38, -3.8, 24.05)))
_DOWN = Pose(turn=(3, 0, 0), right=((-5.35, 0, 12), (-5.55, -1, 8.5)), left=((5.35, 0, 12), (5.55, -1, 8.5)),
             stride=0, width=2.9)
_CHEER = (replace(_UP, ticks=(-1, 0), wind=1.4), replace(_DOWN, ticks=(-1, 0), wind=-0.6, drop=0.7),
          replace(_UP, look=(-2, 0, 0), wind=0.8), _DOWN)
_HIT = Pose(turn=(-10, -14, 4), look=(-4, 0, 3), stride=-1.9, width=2.9, shut=True, wind=1.5,
            right=((-5.4, -1, 12), (-6, -3, 9.5)), left=((5.3, 1, 11), (6, -1.7, 9)))
_TWIST = Pose(turn=(14, -43, 9), look=(12, -54, 6), drop=3.1, width=3.15, stride=-2.2, shut=True,
              right=((-5, -0.5, 8), (-4.2, -3, 5)), left=((5, -2, 11), (8, -3, 9.7)), wind=-0.85)
_GUARD = replace(_DOWN, drop=0.5, width=3, stride=-1, look=(1, 0, 0))
_SIDE = replace(_HIT, wince=True, turn=(-11, 24, -4), look=(-6, 12, 1), stride=1.5,
                right=((-4.4, -2, 12), (-4.5, -5, 11)), left=((5.1, 2, 11.7), (5.4, 1, 8.1)))
_SINK = replace(_SIDE, wince=False, turn=(0, 59, -14), look=(11, 55, -7), shift=0.7, drop=3.85, step=1.75,
                right=((0, -5, 11), (0.5, -8, 8.9)), left=((4.6, 3.8, 7.6), (4.8, 3, 4)),
                wind=-0.55, ticks=(0, -1))
_RECOIL = (replace(_SIDE, ticks=(0, -1)), _SINK, replace(_SIDE, drop=0.6, wind=0.45))
# S/N/W are all authored west in the ROM and resolved as west by _dir_facings.
_FALL = (
    replace(_SINK, turn=(-6, 57, -22), look=(-1, 61, -8), flip=1, drop=4.2, step=1.2,
            right=((0, -5, 10.1), (1.3, -7.7, 8.2)), left=((4, 4.7, 6.5), (5.7, 4.9, 2.9))),
    Pose(turn=(-12, 75, -57), look=(-11, 90, 0), shut=True, wind=1, drop=6.9, head=(0, 4.15, -4.25),
         right=((-2.65, -4, 9.1), (-1.4, -8, 8.15)), left=((3.9, 3.3, 2.8), (6.6, 3.8, 1.3)),
         fall=((3, -5, 5.1), (2, -9, 3.86), (1.4, -1.4, -0.8))),
    Pose(turn=(-4, 87, -85), look=(-11, 90, 0), shut=True, drop=7.21, head=(0, 4.15, -5.15),
         right=((3.5, -1.65, 5.66), (5.4, -3.2, 1.3)), left=((3, 2.2, 1.64), (6.9, 3.4, 1.3)),
         fall=((0.6, -6.5, 4), (0, -10.4, 4), (1.4, -1.1, -0.5))),
)
# The first palm is held back above the shoulder. South strikes down,
# north reaches past the crown, and the profiles alternate horizontal palms.
_WIND = Pose(turn=(-4, 33, -1), look=(-2, 20, -3), width=3.45, stride=2.6,
             right=((-5.1, -3, 12.5), (-6.5, -5, 14)), left=((6, 2, 16), (8.9, 0, 18.9)))
_SPREAD = Pose(turn=(-3, -45, 0), look=(-4, 4, 0), width=3.2, stride=-3.6, drop=1,
               right=((-4, 5, 14), (-4, 7.5, 17.4)), left=((4, -5, 12), (4.4, -8.7, 13)), palm=2)
_LOW = Pose(turn=(13, -28, 2), look=(2, -4, 0), width=3.42, stride=-2.2, drop=1.7, palm=1, wind=1.2,
            right=((-5, 0, 11), (-5.5, -3, 13)), left=((4, -5, 9.5), (4, -8.2, 5.9)))
_SKY = Pose(turn=(-7, 23, -4), look=(-8, 0, 0), width=3.6, stride=-1, palm=-1,
            right=((-7.25, -3.5, 20), (-7.6, -4.1, 25.6)), left=((6.2, 1, 12), (5, -2, 10)))
_PUSH = replace(_SPREAD, turn=(5, 46, -3), right=((-3.2, -7, 14.2), (-2.85, -12.4, 14.1)),
                left=((5.4, 4, 11.6), (5, 1, 10.1)), palm=-1, wind=1.85)
_BLAST = (_SPREAD, _PUSH, replace(_PUSH, flip=-1, stride=3.6, drop=1.48, wind=-0.45))
_CHOP = (
    _WIND,
    replace(_LOW, palm=0, drop=2.4, left=((4.8, -4, 8.5), (5.2, -6.8, 4.3)),
            arc=((10, -1, 19), (17, -4, 9), (7.2, -7, 3.6))),
    replace(_LOW, palm=0, turn=(19, -53, 6), drop=3.5, look=(7, -21, 0), wind=2,
            right=((-6.4, 1, 10.4), (-7.3, -2.5, 11.6)),
            left=((-1, -6, 7), (-5, -7, 4)), arc=((10, -6, 6), (5, -8, -1.6), (-7.5, -8, 2.8))),
    replace(_LOW, palm=0, turn=(6, -41, 4), left=((-1, -5, 10), (-4, -5, 11)),
            arc=((-7, -8, 2.8), (-9, -6, 4), (-10, -5, 6))),
)
_OVER = (
    replace(_WIND, turn=(0, 24, 0), look=(-2, 3, 0), left=((5, 3, 12), (8.6, 1, 13)), flip=-1),
    replace(_SKY, palm=0, wind=1.1, arc=((-10, 0, 12), (-16, 1, 23), (-8, 0, 27.8))),
    replace(_SKY, palm=0, turn=(2, 50, 0), look=(-5, 16, 0), wind=1.9,
            right=((-1.4, -7.8, 19.65), (2.8, -9.6, 24.2)), arc=((-10, 0, 24), (-8, -3, 34), (6.4, -6, 29))),
    replace(_SKY, palm=0, turn=(9, 63, 2), right=((2, -6, 14), (7, -4, 15)),
            arc=((6, 0, 27), (9, -2, 25), (10, -3, 23))),
)
_SLASH = (
    replace(_PUSH, palm=0, stride=0.5, width=2.1, step=1,
            arc=((-7.8, 7, 16.4), (-7.7, -1, 17.2), (-4.2, -12.8, 16.4))),
    replace(_PUSH, palm=0, drop=2.25, look=(3, 0, 0), right=((-3.5, -6, 11), (-3.4, -10.2, 7.5)),
            arc=((-3, -6, 17), (-3, -17.5, 14), (-3, -12, 8.6))),
    replace(_PUSH, palm=0, turn=(9, 15, -3), right=((-5, -2, 10), (-3.5, -5.8, 10)), wind=0.5,
            arc=((-3, -12, 8.5), (-3, -10.6, 6), (-3, -7, 6))),
)

_TUCK = Pose(turn=(0, -17, -6), look=(-2, -5, -3), width=1.6, shift=1, stride=0,
             right=((-5.3, -1.6, 13), (-5.85, -4.7, 15.4)), left=((5.8, -1.3, 13), (4, -4.4, 11)),
             kick=((-3.6, -4.6, 11.5), (-6.5, -4, 9.8), (-1.9, -1, -0.5)))
_SWEEP = (
    replace(_TUCK, right=((-5.7, -0.5, 14.7), (-6.9, -3, 17.45))),
    replace(_TUCK, turn=(5, -27, -5), look=(4, -10, -3), drop=1.55, wind=1.6,
            right=((-5, -1, 14), (-9.3, -1, 15)), left=((6.7, 1, 11), (8.2, -2, 10.2)),
            kick=((-4, -3, 8), (-9, -4, 9), (-1, -0.6, 2)), arc=((-9, -5, 14), (-13, -5, 14), (-13, -6, 10))),
    replace(_TUCK, turn=(12, 34, 3), look=(0, 52, 0), drop=1.65, shift=1.5, wind=1,
            right=((-4, -3, 13), (-8, -4, 12)), kick=((-2, -4, 6), (-3, -6.5, 3.7), (0, -1.9, -0.7)),
            arc=((-12, -6, 11), (-13, -7, 0), (3.6, -8, 1.65))),
    replace(_TUCK, drop=0.45, kick=((-3, -4, 8), (-5, -4, 7.1), (-1.6, -1, -1)),
            arc=((1, -7, 1.5), (2, -7, 1.3), (4, -6, 1.5))),
)
_ROUND = (
    replace(_TUCK, kick=((-5, -2, 8), (-8, -1, 6.7), (-1, 1, 1.6))),
    replace(_TUCK, turn=(-16, 38, -7), shift=2, drop=-0.65, wind=1.8, right=((-5.5, 1.6, 15.6), (-8, 1, 18)),
            kick=((-4.25, -5.95, 15.4), (-6.2, -6.3, 23.15), (-0.3, 1.65, 1.9)),
            arc=((-12, 0, 16), (-12, -3, 28), (-4, -5, 30.8))),
    replace(_TUCK, turn=(-20, 66, -4), drop=-0.8, look=(-4, 14, 0), wind=1.1,
            right=((-3.3, -3, 16), (-6.2, -4, 18.8)), left=((5.45, 1, 13.8), (7.5, -1, 11.2)),
            kick=((3, -5.8, 16.4), (8, -7.6, 22.6), (1.7, 0, 1.8)),
            arc=((-10, 0, 26), (-4, -3, 33.25), (8.5, -6, 28.5))),
    replace(_TUCK, turn=(-8, 36, -4), kick=((-5, -4, 9), (-8, -4, 7), (-1.8, 1, 1))),
)
_KICK = (
    replace(_SPREAD, stride=0, width=1.8, shift=1, palm=0,
            right=((-6.15, 4.5, 15), (-6.5, 7.5, 18)), kick=((-1.5, 4.65, 9.5), (-0.65, 7.15, 13.2), (0, 1.6, 1.7))),
    replace(_TUCK, turn=(-13, 30, -4), look=(-6, 0, 0), wind=1.65, left=((5, 3, 12), (6, 6, 11)),
            kick=((-2.4, -6, 12.6), (-2, -11.9, 14.6), (0, -1, 2.2)),
            arc=((-8, 9, 15.7), (-8.7, -2, 17), (-4, -11, 15.6))),
    replace(_TUCK, turn=(-9, 20, -4), wind=0.9, kick=((-2, -6, 11), (-1.8, -12, 11.2), (0, -1.1, 2.2)),
            arc=((-3, -9, 16), (-3, -11, 16), (-3, -13, 14.4))),
    replace(_TUCK, turn=(-3, 15, -3), kick=((-2.6, -4.5, 10), (-2.5, -4.3, 6.3), (0, -2, -1.1))),
)


def _flight(view):
    return _sequence(view, tuple(Pose(flight=(view, bob, beat), wind=beat * 1.4)
                                 for bob, beat in ((0, -1), (0.65, 0), (0, 1), (0.65, 0.35))))


_WEST, _EAST = _profiles("flinch", _RECOIL)
_KO_W = (_WEST[0], *_sequence("ko", _FALL))
_KO_E = (_EAST[0], *_sequence("ko_e", _FALL, -1))
_WALK = tuple(_walk(sign, passing) for sign in (1, -1) for passing in (False, True))
_STRIDE = _sequence("walk", _WALK)
_CELEBRATE = _sequence("cheer", _CHEER)
_SIDE_CHEER = _profiles("cheer_side", (
    replace(_CHEER[0], ticks=(0, -1), left=((7.1, -3.1, 19), (7.85, -3.1, 24.7))),
    replace(_CHEER[1], ticks=(0, -1), left=((5.4, 0, 12.6), (5.6, -1.8, 9.5))),
))
_PALMS = _profiles("palm", _BLAST)
_CUT = _profiles("slash", _SLASH)
_FLY = _flight("fly")
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    1: (_STRIDE, _STRIDE, _STRIDE[2:] + _STRIDE[:2], _STRIDE),
    2: (_sequence("hurt", (_HIT, replace(_TWIST, ticks=(-1, 0)),
                           replace(_HIT, ticks=(-1, 0), drop=1.4, look=(5, -9, 0)), _GUARD)),
        _sequence("reel", (replace(_HIT, turn=(-4, 28, -5)), replace(_TWIST, ticks=(-1, 0)),
                           replace(_HIT, turn=(6, 23, -4), drop=1.1, ticks=(-1, 0)), _GUARD), -1),
        (*_WEST, "idle_0"), (*_EAST, "idle_0")),
    3: (_KO_W, _KO_W, _KO_W, _KO_E),
    4: (_CELEBRATE, _sequence("cheer_back", _CHEER[:2], -1) + _CELEBRATE[2:],
        *((s + _CELEBRATE[2:]) for s in _SIDE_CHEER)),
    5: (_sequence("ki_blast", (replace(_WIND, left=((5.5, 2.6, 14), (5.8, 2.8, 10.4))), _LOW,
                               replace(_LOW, flip=-1, stride=2.2, drop=1))),
        _sequence("sky", (replace(_GUARD, width=3.8, right=((-5.7, 0, 12), (-6.5, -1, 9.4)),
                                   left=((5.7, 0, 12), (6.5, -1, 9.4))), _SKY, replace(_SKY, flip=-1, wind=1.5))), *_PALMS),
    6: (_sequence("punch_r", _CHOP), _sequence("overhead", _OVER),
        *((a[0], *b) for a, b in zip(_PALMS, _CUT, strict=True))),
    8: (_sequence("kick", _SWEEP), _sequence("roundhouse", _ROUND, -1), *_profiles("high_kick", _KICK)),
    12: (_flight("dive"), _flight("rise"), _FLY, _FLY),
}


def _rig(p):
    def orient(a):
        return a[0], p.flip * a[1], p.flip * a[2]

    data = _default_pose(torso_offset=(p.flip * p.shift, 0, 2.05 - p.drop),
                         torso_rot=orient(p.turn), head_rot=orient(p.look), head_offset=p.head,
                         grid_pad=(54, 60, 62))
    if p.flight:
        view, bob, beat = p.flight
        tilt = {"dive": 105, "rise": 72, "fly": 88}[view] + 4 * beat
        data.update(fly_mode=True, torso_offset=(0, 0, 0.8 + bob), torso_rot=(tilt, 0, 0),
                    head_rot=(5 + beat * 5, 0, 0), head_offset=(0, -2.8, -2.7))
    rig = Rig(data, head_k=1.13)
    for i, side in enumerate((-1, 1)):
        sh = rig.world_of_torso((side * 3.94, 0, 12.9))
        hip = rig.world_of_torso((side * 1.75, 0, 7.45))
        s = side * p.flip
        arm = p.right if s < 0 else p.left
        elbow, hand = [(p.flip * x, y, z) for x, y, z in arm]
        if p.flight:
            elbow = (s * 5.3, -1, 8.8 + bob)
            hand = (s * (5.85 + 0.5 * beat), -5.8, 7.3 + bob + beat * 0.55)
            height = {"dive": 3.85, "rise": -2.55, "fly": 0.3}[view]
            knee = (s * 2.45, 7.5, 12 + height + bob)
            ankle = (s * (3.4 + beat * 0.55), 10.8, 12.4 + height * 1.57 + beat * 1.12 + s * 0.52)
            toe = (0, 1, -2.2)
            if view == "dive":
                ankle = (ankle[0], 4.5, 19.55 + beat * 0.45)
                toe = (0, -1, 2.25)
        elif p.fall:
            knee, ankle = [(p.flip * x, y, z - s * 1.66) for x, y, z in p.fall[:2]]
            toe = (p.flip * p.fall[2][0], *p.fall[2][1:])
        elif p.kick and s < 0:
            knee, ankle, toe = [(p.flip * x, y, z) for x, y, z in p.kick]
        else:
            lift = p.step if s > 0 else 0
            y = s * p.stride
            knee = (side * (p.width + 0.24) + p.flip * p.shift * 0.38, y * 0.5 - 1 - lift - p.drop * 0.4,
                    5.9 + lift - 0.52 * p.drop)
            ankle = (side * p.width, y, 2.45 + lift)
            toe = (side * 0.5, -1.9, -1.1)
        rig.arms[i] = sh, elbow, hand
        rig.legs[i] = hip, knee, ankle, toe, ankle[2] == 2.45
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    legs, seat = rig.leg_sdfs((2.26, 2.12), (2.12, 1.55), 2.26, 0.25)
    cloth = seat
    for upper, lower in legs:
        cloth = smin(cloth, smin(upper, lower, 0.42), 0.43)
    col = put(rig.col, cloth <= 0, shade(cloth, _GI))
    for _, knee, ankle, toe, planted in rig.legs:
        # Project onto the boot's sole normal so the tread turns with the foot.
        normal = np.subtract(ankle, knee) if not planted else np.array([0, 0, -1])
        normal = normal / np.linalg.norm(normal)
        depth = sum((v - c) * n for v, c, n in zip(xyz, ankle, normal, strict=True))
        heel = np.add(ankle, 1.1 * normal - 0.35 * np.array(toe))
        tip = np.add(ankle, toe)
        boot = sd_capsule(*xyz, *heel, *tip, 1.72, 1.63)
        cuff = sd_capsule(*xyz, *ankle, *np.subtract(ankle, 0.82 * normal), 1.77, 1.9)
        d = smin(boot, cuff, 0.26)
        color = shade(d, _BOOT, t=(0.66, 0.05, -0.52))
        color = put(color, depth > 0.65, P["NG_6"])
        color = put(color, (depth > 1.55) & (boot < -0.27), P["NG_4"])
        col = put(col, (d <= 0) & (depth < 2.5), color)
    rig.col = col


def _outfit(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    chest = sd_round_box(x, y, z, 0, 0, 11.35, 3.72 + (z - 11) * 0.19, 2.52, 3.14, 1.46)
    pec = sd_ellipsoid(abs(x), y, z, 1.8, -1.83, 12.8, 2.15, 1.25, 1.48)
    neck = sd_capsule(x, y, z, 0, 0, 13, 0, 0, 15.3, 2.4, 1.9)
    body = smin(smin(chest, pec, 0.36), neck, 0.7)
    col = put(rig.col, body <= 0, shade(body, RAMPS["flesh"]))
    edge = z - 11.45 - x * 0.88
    gi = np.maximum(smin(chest, pec, 0.36) - 0.41, edge * 0.7)
    color = put(shade(gi, _GI), edge > -0.63, P["PIC_MID"])
    col = put(col, gi <= 0, color)
    belt = sd_round_box(x, y, z - x * 0.07, 0, 0, 9, 3.87, 3.13, 0.96, 0.52)
    band = shade(belt, _RED)
    band = put(band, abs(z - 8.72 - 0.12 * x) < 0.2, P["BANDANA_SH"])
    col = put(col, belt <= 0, band)
    knot = sd_ellipsoid(x, y, z, 3.5, -0.85, 9.1, 0.92, 1.33, 1.13)
    tail = sd_capsule(x, y, z, 3.6, -1, 8.9, 4 + 0.33 * p.wind, 1 + p.wind, 6.5 + abs(p.wind), 0.66, 0.49)
    tie = np.minimum(knot, tail)
    rig.col = put(col, tie <= 0, shade(tie, _RED))


def _arms(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (sh, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *sh, *elbow, 1.84, 1.46)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.54, 1.15)
        d = smin(upper, fore, 0.3)
        color = shade(d, RAMPS["flesh"])
        if side > 0:
            color = put(color, (rig.Tx < 4.12) & (rig.Tz > 12) & (upper < fore), shade(d, _GI))
        col = put(col, d <= 0, color)
        length = np.linalg.norm(np.subtract(hand, elbow))
        v = (1 - Rig.along(*xyz, elbow, hand)) * length
        wrap = np.maximum(fore - 0.19, abs(v - 2.17) - 1.19)
        color = put(shade(wrap, _RED), abs(v - 2.17) < 0.39, shade(wrap, _GI))
        col = put(col, wrap <= 0, color)
        fist = sd_round_box(*xyz, *hand, 1.4, 1.43, 1.38, 0.83)
        thumb = sd_ellipsoid(*xyz, hand[0] - side * 1.1, hand[1] - 0.65, hand[2] + 0.35, 0.68, 0.75, 0.77)
        fist = smin(fist, thumb, 0.18)
        if p.palm in (side * p.flip, 2):
            for dx in (-0.85, 0, 0.85):
                offset = (dx, -0.35, 0.55)
                extension = (dx, -0.8, 2.45 - 0.5 * abs(dx))
                if hand[2] < 8:
                    extension = (dx, -2.4, -0.65)
                finger = sd_capsule(*xyz, *np.add(hand, offset), *np.add(hand, extension), 0.46)
                fist = np.minimum(fist, finger)
        col = put(col, fist <= 0, shade(fist, RAMPS["flesh"]))
    rig.col = col


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    mask, _, ear = chibi_head(x, y, z, RAMPS["flesh"])
    a, d, h = abs(x) * rig.head_k, -y * rig.head_k, (z - 14.4) * rig.head_k

    # Leave the dome to the renderer's lighting. Shade only the nape and ear folds.
    color = np.where(h + 0.44 * d < 1.65, P["SKIN_MID"], P["FLESH_HI"])
    outer = (ear <= 0) & (abs(x) > 5.4)
    color = put(color, outer, P["SKIN_MID"])
    color = put(color, outer & (np.hypot(y, z - 17.6) < 0.85), P["FLESH_SH"])

    # ROM columns +/-1 (pupil) and +/-2 (white) meet on a sloped cheek.
    # This gives one continuous eye the same width in both projections.
    offset = np.maximum(abs(h - 3.88) - 1.55, 0)
    plane = np.maximum(7.05 - a, 4.05 - 0.3 * (a - 3))
    mask &= (d <= plane + 0.55 * offset) | (a < 0.5)
    mask |= (a < 2.5) & (d > 3.5) & (offset < 1.25) & (d <= 7.05 - a - offset)
    front = (d > 3.25) & (a > 0.5)
    brow = 5.37 + 0.5 * a
    color = put(color, front & (a < 3.52) & (abs(h - brow) < 0.8), P["EYE_BROW"])
    if p.shut:
        color = put(color, front & (a < 2.75) & (abs(h - 4.04 - 0.18 * a) < 0.31), P["BLINK_LASH"])
    else:
        eye = front & (a < 2.5) & (abs(h - 3.88) < 1.5)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, eye & (h > 4.38), P["EYE_WHITE_S"])
        pupil = np.where(abs(h - 3.88) < 0.5, P["NG_6"], P["EYE_PUPIL"])
        color = put(color, eye & (a < 1.5), pupil)

    lid = 9.54 - 0.3 * a**2
    if p.shut and not p.wince:
        color = put(color, (d > 4) & (a < 1.5) & (abs(h - 8.48 - 0.18 * a) < 0.28), P["FLESH_SH"])
    else:
        third = (d > 4) & (a < 1.5) & (h < lid) & (h > 7.43 + 0.18 * a**2)
        color = put(color, (d > 4) & (a < 1.55) & (h >= lid) & (h < lid + 0.5), P["FLESH_SH"])
        color = put(color, third, P["EYE_WHITE"])
        color = put(color, third & (a < 0.5) & (h < 8.47), P["EYE_PUPIL"])
    color = put(color, (d > 4) & (a < 1.1) & (abs(h - 1.13 + a * 0.15) < 0.27), P["MOUTH"])
    rig.col = put(rig.col, mask, color)


def build(char_name, pose_name):
    assert char_name == "tien"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _outfit(rig, pose)
    _arms(rig, pose)
    _face(rig, pose)
    if pose.arc:
        points = [(pose.flip * x, y, z) for x, y, z in pose.arc]
        arc = sd_bezier_spike(rig.X, rig.Y, rig.Z, *points, 0.37, 1.12, 0.45)
        rig.col = put(rig.col, (arc <= 0) & (rig.col == 0), P["EYE_WHITE"])
    if pose.ticks:
        x, y, z = rig.head_pivot
        dx, dy = pose.ticks
        for i in range(3):
            reach = 8.35 - i * 1.57
            start = (x + dx * pose.flip * reach, y + dy * reach, z + 9.5 + 1.58 * i)
            size = 0.52 if pose.drop > 0 else 1
            span = (1.42 - i * 0.61) * size
            end = np.add(start, (dx * pose.flip * span, dy * span, (0.32 + i * 0.57) * size))
            tick = sd_capsule(rig.X, rig.Y, rig.Z, *start, *end, 0.49)
            rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])
    return rig.finish().astype(np.uint8, copy=False)
