"""Yamcha (156). Joint targets in GBA pixels, facing -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

_GI = ramp("GI_ORG_HI", "GI_ORG_MID", "GI_ORG_SH", "GI_ORG_DEEP")
_BLUE = ramp("BLUE_HI", "JEAN_MID", "BLUE_SH", "BLUE_DEEP")
_SKIN = ramp("TAN_HI", "SKIN_W_MID", "TAN_MID", "HAT_DEEP")


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (-7, 0, 0)
    stance: tuple = (2.35, 0)
    right: tuple = ((-5.7, 0, 11.6), (-5.85, -0.65, 7.6))
    left: tuple = ((5.7, 0, 11.6), (5.85, -0.65, 7.6))
    drop: float = 0
    shift: float = 0
    wind: float = 0
    expr: str = "focus"
    leg_r: tuple = ()
    leg_l: tuple = ()
    palm: int = 0
    marks: int = 0  # 1/2 for recoil rays/dots, 3/4 for surprise. Negate to switch sides.
    arc: tuple = ()
    mirror: bool = False
    offset: tuple = (0, 0, 0)
    neck: tuple = (0, 0, 0)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(turn=(0, -6, 0), expr="blink",
                   right=((-5.7, 0.6, 11.4), (-5.9, 0.2, 7.4)),
                   left=((5.7, -0.6, 12), (5.65, -2.25, 8.6))),
}
ANIMATIONS = {0: tuple(POSES)}
DIRECTIONS = {}


def _sequence(stem, *poses, mirror=False):
    names = tuple(f"{stem}_{i}" for i in range(len(poses)))
    for key, pose in zip(names, poses, strict=True):
        POSES[key] = replace(pose, mirror=mirror or pose.mirror)
    return names


def _sides(stem, poses):
    return _sequence(stem, *poses), _sequence(stem + "_east", *poses, mirror=True)


_contact = Pose((10, 23, 3), (-4, 3, 0), (2, -4.25), drop=1.5, wind=1.5,
                right=((-5, -3.2, 10.1), (-3.5, -6.8, 9.1)), left=((5, 3.2, 10.7), (5, 5, 7.7)),
                leg_r=((-2, 1, 5.2), (-2, 4.7, 3.42), (-0.3, -0.85, -1.96)))
_pass = Pose((3, -4, -2), (-6, -2, 1), (2, 0.3), shift=0.66, wind=-0.65,
             right=((-5.2, -0.7, 11.4), (-5.1, -1.5, 7.9)), left=((5.9, 0.4, 11.4), (6.2, 0, 7.7)),
             leg_r=((-2, -2.35, 7.1), (-2, 1.6, 4), (-0.2, -2, -1.2)))
_walk = _sequence("walk", _contact, _pass, replace(_contact, mirror=True), replace(_pass, mirror=True))
DIRECTIONS[1] = (_walk, _walk, _walk, _walk[2:] + _walk[:2])

_hurt = (
    Pose((22, 3, 6), (12, -4, 3), (3.45, -2.6), drop=3.65, expr="hurt",
         right=((-5, -2, 8), (-4.2, -4, 6.2)), left=((5.5, -2, 7.1), (5.5, -5.3, 3.7))),
    Pose((-15, -12, -5), (-26, -6, -4), (3, 1.3), expr="hurt", marks=1, wind=-1.2,
         right=((-5.8, 1.4, 11.8), (-6.6, 2, 8.6)), left=((5.8, 2.4, 11), (6.6, 4.2, 7.6))),
    Pose((13, -11, 3), (9, -4, 0), (3.9, -3), drop=4.2, wind=1.45, expr="hurt", marks=2,
         right=((-5, -2.5, 8.3), (-5.2, -4.8, 6)), left=((5.8, 0, 7), (5.4, -2.7, 3.6))),
    Pose((6, -11, 0), (-4, 1, 0), (3.9, -3), drop=2, wind=0.4,
         right=((-5.3, -1.6, 9.5), (-5.4, -3.7, 7)), left=((5.4, 0.3, 9), (5.6, -1.1, 5.7))),
)
_south = _sequence("hurt", *_hurt)
_rear = _sequence("reel",
    replace(_hurt[0], drop=2.2, turn=(14, -27, 4), stance=(2.7, 3.2)),
    replace(_hurt[1], marks=-1), replace(_hurt[2], marks=-2),
    replace(_hurt[3], stance=(3.1, 2.45), turn=(9, 21, -2)))
_recoil = _sides("recoil", (
    replace(_hurt[0], look=(8, 8, 3), left=((5.2, -3.4, 7.7), (4.8, -7, 4))),
    replace(_hurt[1], look=(-22, 12, 0), left=((5.8, 3.4, 11), (6.2, 6.5, 8.6)), marks=-1),
    replace(_hurt[2], look=(8, 9, 0), left=((5.8, 1, 7), (5.4, -1.7, 4.4)), marks=-2),
    replace(_hurt[3], look=(-4, 9, 0), left=((5.6, 1, 9), (5.8, 0.6, 6.4)))))
DIRECTIONS[2] = (_south, _rear, *_recoil)

# The first three slots all face west in the pack. He lands on the near
# forearm first, with the other arm and both heels still in the air.
_dive = Pose((59, -4, 2), (8, 9, 1), drop=3.85, wind=1.65,
             right=((-4.8, -4.3, 7), (-5, -8, 7.4)), left=((5, -4, 6.6), (5.3, -7, 4.1)),
             leg_r=((-2, 6.6, 5), (-2, 10.6, 2.25), (0, 2.4, -1)),
             leg_l=((2, 7, 5.7), (2, 10.7, 3), (0, 2.3, -1.25)))
_flat = Pose((90, 0, -6), (3, 14, 6), offset=(0, 1.1, -8.7), neck=(0, -1, -1.32), expr="ko",
             right=((-6.3, -6, 2.3), (-5.85, -11.9, 2.4)), left=((5.65, -6, 1.48), (5.1, -11.8, 1.42)),
             leg_r=((-2.2, 7.7, 2.44), (-2.4, 11.4, 2.2), (-0.4, 2, -0.55)),
             leg_l=((2.2, 8, 2.1), (2.5, 12, 2.05), (0.6, 2, -0.46)))
_bounce = replace(_flat, turn=(87, 0, -11), look=(5, 13, 6), wind=-1.24, neck=(0, -1, -1.4),
                  right=((-6.5, -5.3, 4.1), (-6.2, -11.4, 7.4)),
                  leg_r=((-2.3, 7.6, 3.1), (-2.4, 10, 8.4), (0, 2.2, -0.7)),
                  leg_l=((2.1, 7.5, 2.5), (2.5, 10.5, 6.7), (0.5, 2.2, -0.8)))
_ko, _east = (("idle_0", *seq) for seq in _sides("ko", (_dive, _bounce, _flat)))
DIRECTIONS[3] = (_ko, _ko, _ko, _east)

_up = Pose((-7, 0, 0), (-14, 0, 0), (1.97, 0), expr="alert", wind=-0.9,
           right=((-7.45, -2, 20), (-7.68, -2.8, 29.5)), left=((7.45, -2, 20), (7.68, -2.8, 29.5)))
_profile = replace(_up, right=((-6.6, -2, 18), (-7, -1, 23)), left=((6.6, -2, 18), (7, -1, 23)))
_cheer = (*_sequence("cheer", replace(_up, marks=3), Pose(expr="alert", marks=4), replace(_up, wind=0.5)), "idle_0")
_sequence("startled", replace(_profile, marks=3), replace(_profile, wind=0.5))
_side = ("startled_0", "cheer_1", "startled_1", "idle_0")
DIRECTIONS[4] = (_cheer, _cheer, _side, _side)


def _fly(wave, beat):
    def arm(s):
        return (5.45 * s, -6.4, 7.65 + beat), (s * (4.85 + 0.48 * beat), -14.1, 7.38 + 0.5 * beat + 0.22 * s)

    def leg(s):
        return ((s * 2.4, 7.1, 9.5 - s), (s * 3.55, 11.28 - s * 0.45, 10.68 - s + 0.62 * wave),
                (s * 0.45, 2.6, -1.3 + 0.64 * beat))

    return Pose((87 + beat * 4, 0, 0), (-9 + 3 * beat, 0, 0), wind=wave * 2.52,
                offset=(0, 0, -2.35 + 0.48 * beat), neck=(0, -2.95, -1.36),
                right=arm(-1), left=arm(1), leg_r=leg(-1), leg_l=leg(1))


ANIMATIONS[12] = _sequence("fly", _fly(-1, 0), _fly(0, 1), _fly(1, 0), _fly(0, -1))


_guard = Pose((3, 32, 0), (-6, 8, 0), (3.1, 2.4),
              right=((-5, -3, 11), (-2.2, -6, 11.6)), left=((5.4, 2, 13.6), (6.6, 0, 16)),
              leg_l=((3.5, -2, 9.6), (3.7, 0.4, 5.5), (0, -1.35, -1.3)))
_low = Pose((15, -27, -4), (0, -8, 1), (3.74, -3.1), drop=2.1, wind=1.6,
            right=((-6.4, 1, 13.7), (-7.6, -2, 15.6)), left=((4, -4.5, 8), (4.6, -7, 4)), palm=1)
_high = Pose((-8, 21, 2), (-10, 4, 0), (3.7, 2.6), wind=-1.1,
             right=((-7.45, -2, 20.5), (-7.7, -4, 26.1)), left=((5.7, 1.5, 11), (4.8, -1.3, 10)), palm=-1)
_wind = Pose((2, -44, -3), (-5, 3, 0), (3, -3.2),
             right=((-4.3, 6.6, 13.6), (-3.6, 9.1, 15.6)), left=((4.7, -4.6, 11), (4, -7, 9.5)))
_palm = Pose((8, 43, 1), (-5, 7, 0), (3, 4.27), wind=1.6, drop=1,
             right=((-3.9, -7.5, 13), (-3.35, -13.1, 13.2)), left=((4.7, 6.8, 12.1), (5.4, 5, 13.6)), palm=-1)
_blast = _sequence("ki_blast", _guard, _low, replace(_low, wind=0.48, mirror=True))
_sequence("cast_up", _high, replace(_high, wind=0.6, mirror=True))
_sequence("cast", _wind, _palm, replace(_palm, wind=0.5))
_sequence("cast_east", _wind, _palm, replace(_palm, wind=0.5), mirror=True)
DIRECTIONS[5] = (_blast, ("ki_blast_0", "cast_up_0", "cast_up_1"),
                 ("cast_0", "cast_1", "cast_east_2"), ("cast_east_0", "cast_east_1", "cast_2"))

# The low strike travels from Yamcha's left to his right. From behind,
# the right fist clears the crown and finishes over his left shoulder.
_sweep = _sequence("punch_l",
    replace(_guard, left=((6.7, 1.5, 16), (7.5, -1, 21.3))),
    replace(_low, palm=0, arc=((10.8, -3, 24), (16, -6, 10), (5.4, -8.7, 2.8))),
    Pose((16, -48, -5), (0, -12, 0), (4.6, -3), drop=2.35, wind=2.1,
         right=((-6, 2.7, 11.1), (-5.8, -0.5, 10)), left=((-1, -6.3, 8.6), (-5.4, -7.2, 5.24)),
         arc=((12, -6, 15), (10, -10, -2.6), (-6.7, -8, 2.24))),
    Pose((6, -43, -1), (-5, -8, 2), (4.6, -3), drop=1.4, wind=0.4,
         right=((-6.3, 3, 11), (-5.8, 0, 9)), left=((-0.6, -5.7, 10.1), (-5.1, -6.6, 11.6)),
         arc=((-6.1, -8, 2.6), (-8, -8.3, 3.1), (-9.8, -8, 5.5))))
_over = _sequence("punch_r",
    replace(_guard, turn=(0, -38, -1), right=((-6, 3.4, 12), (-7, 1.7, 14)), left=((4, -4, 11), (4.5, -6, 12))),
    replace(_high, palm=0, right=((-7.7, -1, 21), (-7.8, -3, 29)),
            arc=((-10.5, 1, 12), (-14, 0, 25), (-8.4, -2, 30.5))),
    Pose((9, 40, -5), (4, 10, 0), (3.7, 2.6), drop=1.2, wind=1.4,
         right=((-2.2, -9, 17.4), (6.8, -8.6, 25.8)), left=((6, 3, 11), (6.3, 0, 9)),
         arc=((-11, 0, 21), (-11, 1, 36.5), (8.5, 0, 29.5))),
    Pose((12, 53, -4), (1, 12, 0), (3.7, 2.6), drop=1.7, wind=0.7,
         right=((0.6, -7, 15), (8.5, -6.8, 16)), left=((5.1, 3.3, 10), (6, 0.3, 9)),
         arc=((4, -3, 31), (9, -4, 30), (11.4, -5, 26))))
_cross = _sides("cross", (
    replace(_wind, stance=(3.3, -4.3), right=((-4.3, 6.8, 14.6), (-3.1, 9.7, 18.6))),
    replace(_palm, palm=0, drop=0, leg_r=((-2, -4.4, 9.8), (-2, -2, 5.7), (0, -1, -1.7)),
            right=((-3.8, -7.4, 14.1), (-3.3, -13, 14.4)), arc=((-5, 11.6, 15.8), (-6, -4, 17), (-4, -13, 15.4))),
    Pose((17, 43, 0), (0, 5, 0), (3.1, 4.4), drop=2, wind=1.9,
         right=((-4, -6.9, 10.1), (-3.2, -10.6, 6.5)), left=((4, 5, 13.4), (4.7, 8.5, 11.6)),
         arc=((-4, -6, 16), (-4, -22, 14), (-3.5, -11.2, 5))),
    Pose((8, 30, 0), (-5, 6, 0), (3.1, 4.4), drop=1, wind=0.5,
         right=((-5, -5, 10), (-4.5, -7.5, 9.8)), left=((4.8, 5, 12), (5.2, 4, 10)))))
DIRECTIONS[6] = DIRECTIONS[7] = (_sweep, _over, *_cross)

_knee = Pose((-5, 19, -4), (-3, 4, 1), (2, 0), shift=1,
             right=((-6.7, -1, 14.4), (-8.2, -3, 17.5)), left=((5.7, 1, 11.2), (5.3, -2, 9.5)),
             leg_r=((-5, -3, 10.2), (-7.6, -2.5, 11), (-1.9, -0.4, 0.1)))
_kick = _sequence("kick", _knee,
    replace(_knee, turn=(4, 35, -9), shift=1.8, drop=1.64, wind=1.5,
            right=((-6, -3, 14.7), (-10, -5, 14.3)), left=((6, 0, 12), (8, -2, 11)),
            leg_r=((-5.7, -2.5, 10), (-10.9, -3, 10.6), (-2, -1, 0.2)),
            arc=((-10.7, -4, 15), (-13.9, -4, 14), (-14, -4, 10.6))),
    Pose((16, 59, -1), (1, 54, 2), (2.8, -2), drop=2.9, wind=1.8,
         right=((-6.7, -4, 12), (-10, -4, 10.5)), left=((5, 2, 12), (7, -1, 11.7)),
         leg_r=((-3, -4, 5.6), (-1, -6.4, 3.6), (2, -0.3, -0.6)),
         arc=((-12, -6, 11), (-11, -9, -2), (5.5, -8, 1.85))),
    replace(_knee, turn=(4, 38, 0), right=((-6, -3, 12), (-6.5, -4, 10)), left=((5, 1, 12), (6, -3, 12)),
            leg_r=((-4.6, -4, 8), (-5.5, -2.7, 5.7), (-1.3, -0.5, -1.5)),
            arc=((0, -8, 1.5), (2.6, -7, 2), (4.3, -7, 3.4))))
_round = _sequence("roundhouse",
    replace(_knee, turn=(0, 42, -4), leg_r=((-6, -2, 8.4), (-10, -1, 8.4), (-2, 0, 0))),
    replace(_knee, turn=(-23, 45, -7), wind=1.7, leg_r=((-5.5, -4, 15.6), (-6.5, -7, 24.7), (0, -1, 2.5)),
            arc=((-11, -4, 18), (-10, -4, 28), (-4, -6, 30))),
    replace(_knee, turn=(-22, 68, 0), wind=0.9, leg_r=((-1, -6, 16), (6.9, -7.5, 23.8), (1, -0.4, 2)),
            arc=((-10, -4, 25), (-4, -5, 34), (8, -5, 29))),
    replace(_knee, turn=(4, 30, -1), leg_r=((-6, -3, 9.7), (-11, -3.4, 10), (-2, 0, -0.45))), mirror=True)
_high_kick = _sides("high_kick", (
    replace(_wind, stance=(2, 0), right=((-5.1, 5.6, 16), (-4.5, 8.7, 20.6)),
            leg_r=((-2, 4.8, 11), (-2, 8.2, 16), (0, 1.6, 0.8))),
    replace(_knee, turn=(-14, 34, 3), wind=1.4, stance=(2.4, 3.3), right=((-5, -6, 15.5), (-4, -9, 17.8)),
            left=((5.6, 3.8, 12), (5.6, 6, 9.8)), leg_r=((-2, -5.5, 11), (-2, -11, 12.5), (0, -2.3, 0.4)),
            arc=((-4, 10.1, 18), (-4, -4, 23), (-4, -13.4, 14))),
    replace(_knee, turn=(-7, 28, -1), stance=(2.4, 3.3), right=((-4, -4, 12), (-4, -7.5, 14)),
            leg_r=((-2.5, -6, 9.5), (-2.6, -11.8, 9), (0, -2, -0.1)),
            arc=((-3, -8, 15), (-3, -13, 14), (-3, -14.5, 12))),
    replace(_knee, turn=(5, 16, 0), stance=(2.4, 2), right=((-5, -3, 11), (-4, -6, 11.8)),
            leg_r=((-2.5, -5.8, 10.1), (-2, -3.6, 8.7), (0, -2, -0.5)))))
DIRECTIONS[8] = (_kick, _round, *_high_kick)


def _rig(p):
    sign = -1 if p.mirror else 1

    def turn(a):
        return a[0], a[1] * sign, a[2] * sign

    data = _default_pose(torso_offset=np.add((sign * p.shift, 0, 1.15 - p.drop), p.offset),
                         torso_rot=turn(p.turn), head_rot=turn(p.look), head_offset=p.neck,
                         grid_pad=(56, 68, 66))
    r = Rig(data)
    width, stride = p.stance
    # Reflect the joints in the sagittal plane, never the facial scars.
    for i, s in enumerate((-1, 1)):
        side = sign * s
        arm, leg = (p.right, p.leg_r) if s < 0 else (p.left, p.leg_l)
        r.arms[i] = (r.world_of_torso((side * 4.1, 0, 12.75)), *((sign * x, y, z) for x, y, z in arm))
        if not leg:
            leg = ((s * (width + 0.18), s * stride * 0.6 - 0.6 - 0.54 * p.drop, 5.6 - 0.45 * p.drop),
                   (s * width, s * stride, 2.25), (s * 0.36, -1.65, -1))
        r.legs[i] = (r.world_of_torso((side * 1.82, 0, 7.55)),
                     *((sign * x, y, z) for x, y, z in leg), leg[1][2] == 2.25)
    return r


def _legs(r):
    xyz = r.X, r.Y, r.Z
    parts, pelvis = r.leg_sdfs(thigh=(2.18, 2.04), calf=(2.08, 1.82), pelvis=2.14)
    d = pelvis
    for thigh, calf in parts:
        d = smin(d, smin(thigh, calf, 0.35), 0.28)
    r.col = put(r.col, d <= 0, shade(d, _GI, t=(0.23, -0.34, -0.82)))
    for (_, knee, ankle, _, planted), (boot, _, _) in zip(r.legs, r.boot_sdfs(r=(1.68, 1.65)), strict=True):
        cuff = sd_capsule(*xyz, *knee, *ankle, 1.76, 1.84)
        along = Rig.along(*xyz, knee, ankle)
        boot = smin(boot, np.maximum(cuff, (0.78 - along) * 3), 0.18)
        color = shade(boot, _BLUE)
        color = put(color, (along < 1) & (cuff < 0.05), P["STEEL_MID"])
        if planted:
            color = put(color, r.Z < 0.55, P["BLUE_DEEP"])
        r.col = put(r.col, boot <= 0, color)


def _outfit(r, p):
    x, y, z = r.Tx, r.Ty, r.Tz
    ax = np.abs(x)
    body = sd_round_box(x, y, z, 0, 0, 11.35, 3.8 + (z - 11.4) * 0.21, 2.72, 3.53, 1.1)
    color = shade(body, _GI, t=(0.28, -0.46, -0.88))
    edge = z - 12.05 - 0.86 * ax
    color = put(color, (y < 0) & (edge > -0.52), P["GI_ORG_SH"])
    color = put(color, (y < 0) & (edge > 0), _SKIN[1])
    color = put(color, (y < 0) & (np.abs(z - 12.05 + x * 0.86) < 0.26) & (x > 0), P["GI_ORG_SH"])
    badge = np.hypot(x, z - 11.85)
    color = put(color, (y > 1.7) & (badge < 1.53), P["HAIR_DEEP"])
    color = put(color, (y > 1.7) & (badge < 0.91), P["NG_2"])
    r.col = put(r.col, body <= 0, color)
    belt = sd_round_box(x, y, z, 0, 0, 9.16, 3.85, 2.96, 0.97, 0.55)
    belt = smin(belt, sd_ellipsoid(x, y, z, 0, -3, 9.1, 1.18, 0.89, 0.95), 0.25)
    sway = -0.75 * np.sin(np.deg2rad(p.turn[1])) + 0.6 * p.wind
    for s in (-1, 1):
        tip = (s * 1.6 + sway * (-1 if p.mirror else 1), -3.4 - abs(p.wind), 4.85 + 0.7 * s * p.wind)
        if p.turn[0] > 45:
            tip = (s * 1.55, -4.55 + 0.25 * s * p.wind, 4 + 0.42 * p.wind)
        if p.offset[2] < -5:
            continue  # The knot is pressed into the floor when he lands.
        tail = sd_bezier_spike(x, y, z, (0, -3.1, 9), (s * 1.45, -3.9, 7), tip, 0.64, 0.85, 0.62, steps=4)
        belt = smin(belt, tail, 0.1)
    r.col = put(r.col, belt <= 0, shade(belt, _BLUE))


def _arms(r, p):
    xyz = r.X, r.Y, r.Z
    for s, (a, b, hand) in zip((-1, 1), r.arms, strict=True):
        upper = sd_capsule(*xyz, *a, *b, 1.72, 1.45)
        fore = sd_capsule(*xyz, *b, *hand, 1.51, 1.29)
        t = Rig.along(*xyz, b, hand)
        length = float(np.linalg.norm(np.subtract(hand, b)))
        band = np.maximum(fore - 0.17, np.abs((1 - t) * length - 2.14) - 0.97)
        arm = smin(upper, fore, 0.25)
        r.col = put(r.col, arm <= 0, shade(arm, _SKIN))
        r.col = put(r.col, (band <= 0) & (fore < upper), shade(fore, _BLUE))
        fist = sd_round_box(*xyz, *hand, 1.36, 1.4, 1.4, 0.71)
        thumb = np.add(hand, (-s * (-1 if p.mirror else 1) * 1.12, -0.76, 0.32))
        fist = smin(fist, sd_ellipsoid(*xyz, *thumb, 0.62, 0.63, 0.7), 0.13)
        if p.palm == s:
            down = hand[2] < 7
            for dx in (-0.85, 0, 0.85):
                origin = np.add(hand, (dx, -0.5, 0.6))
                end = np.add(origin, (0, -1.5 if down else -0.5, -2.3 if down else 2.4))
                fist = np.minimum(fist, sd_capsule(*xyz, *origin, *end, 0.43))
        r.col = put(r.col, fist <= 0, shade(fist, _SKIN))


def _face(r, p):
    x, y, z = r.Hx, r.Hy, r.Hz
    ax = np.abs(x)
    mask, color, ear = chibi_head(x, y, z, _SKIN)
    # A bevel beneath each brow carries one continuous eye around to profile.
    plane = np.clip(ax, 0.32, 2.5) - 6.72
    fade = np.maximum(np.abs(z - 18.2) - 1.55, 0)
    mask |= (ax < 2.5) & (y >= plane + 0.9 * fade) & (y < 0) & (fade < 1.4)
    mask &= y >= plane - fade
    nose = sd_ellipsoid(x, y, z, 0, -6.32, 17.45, 0.51, 0.95, 0.5)
    mask |= nose <= 0
    color = put(color, (ax < 2.5) & (y < -5.3), _SKIN[0])
    shell = (ear <= 0) & (ax > 5.2)
    color = put(color, shell, _SKIN[1])
    fold = np.hypot(y - 0.11, (z - 17.65) * 0.78)
    color = put(color, shell & (fold < 0.85), _SKIN[0])
    color = put(color, shell & (fold < 0.68) & ((y > 0) | (z > 18)), _SKIN[2])
    front = (y < -2.8) & (ax >= 0.5) & (ax < 3.85)
    brow = 20.15 if p.expr == "alert" else 19.8 + 0.14 * (ax - 1.2)
    color = put(color, front & (np.abs(z - brow) < 0.5), P["EYE_BROW"])
    if p.expr in ("blink", "hurt", "ko"):
        line = 17.65 + (0.36 * (ax - 2) if p.expr == "hurt" else 0.1 * (ax - 2.25)**2)
        color = put(color, front & (np.abs(z - line) < 0.37), P["EYE_PUPIL"])
    else:
        # Sprite 156:0:0:0, rows 11–13. A one-pixel bridge, then one
        # dark and one white column on each side, each two voxels wide.
        eye = front & (ax < 2.5) & (z >= 16.8) & (z < 19.8)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, eye & (z > 18.95), P["NG_2"])
        color = put(color, eye & (ax < 1.5), P["EYE_PUPIL"])
    scar = (np.abs(x + 2.95 + 0.5 * (z - 16.65)) < 0.26) & (np.abs(z - 16.65) < 0.85)
    color = put(color, (y < -2.7) & scar, _SKIN[2])
    color = put(color, (y < -4) & (ax < 1.1) & (np.abs(z - 15.6) < 0.28), P["BLINK_LASH"])
    if p.expr == "hurt":
        color = put(color, (y < -4) & (ax < 1.16) & (np.abs(z - 15.72) < 0.63), P["BROWN_DEEP"])
    r.col = put(r.col, mask, color)


def _hair(r, p):
    x, y, z = r.Hx, r.Hy, r.Hz
    ax = np.abs(x)
    cap = sd_ellipsoid(x, y, z, 0, 0.2, 23.55, 6.93, 6.22, 5.34)
    back = sd_ellipsoid(x, y, z, 0, 3.25, 21.3, 5.95, 3.75, 5.3)
    d = smin(cap, back, 0.68)
    d = np.maximum(d, np.minimum(21.74 - 0.1 * ax - z, -2.89 - y))
    # Widow's peak is very shallow. Behind the ears the hair comes to a low V.
    for root, tip, radius in (
        ((0, -4.55, 23.8), (0, -5.42, 21), 1.62),
        ((4.65, -1.95, 22.6), (5.1, -2.1, 18.15), 1.66),
        ((0, 4.45, 20.7), (0, 4.25, 14.55), 3.38),
        ((4.2, 3.5, 22), (6.2, 6.85, 21), 2.12),
        ((4.4, 1.35, 23.3), (7.28, 3.8, 27.22), 2.62),
        ((3.4, -0.65, 24.7), (4.72, -1.62, 30.15), 2.84),
        ((1.25, 0.55, 25.3), (1.54, 0.52, 30.72), 2.8),
        ((2.5, 3.46, 24.1), (3.4, 5.6, 29.25), 2.38),
        ((0, -2.92, 24), (0, -4.22, 29.6), 2.36),
        ((0, 4.7, 23.2), (0, 7.58, 26.9), 2.51),
    ):
        tx, ty, tz = tip
        flow = p.wind * max(0, (tz - 21) / 8)
        lock = sd_capsule(ax, y, z, *root, tx, ty + flow, tz, radius, 0.5)
        d = smin(d, lock, 0.21)
    color = shade(d, RAMPS["hair_blk"], t=(1.01, 0.43, -0.36), curv_k=0.22)
    r.col = put(r.col, d <= 0, color)


def _effects(r, p):
    if p.arc:
        points = [(-x if p.mirror else x, y, z) for x, y, z in p.arc]
        slash = sd_bezier_spike(r.X, r.Y, r.Z, *points, 0.39, 0.93, 0.6, steps=14)
        r.col = put(r.col, (slash <= 0) & (r.col == 0), P["EYE_WHITE"])
    if p.marks:
        dots = abs(p.marks) in (2, 4)
        side = 1 if (p.marks < 0 or p.marks > 2) != p.mirror else -1
        reach = 1.8 if dots else 0
        for i in range(3):
            start = np.add(r.head_pivot, (side * (8.6 - 1.95 * i + reach), -6.8 + i - reach, 13.5 + 1.82 * i))
            end = np.add(start, (side * (1.7 - 0.7 * i), -1.6 + 0.57 * i, 0.28 + i * 0.66))
            tick = sd_capsule(r.X, r.Y, r.Z, *start, *(start if dots else end), 0.52)
            r.col = put(r.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    assert char_name == "yamcha"
    p = POSES[pose_name]
    r = _rig(p)
    _legs(r)
    _outfit(r, p)
    _arms(r, p)
    _face(r, p)
    _hair(r, p)
    _effects(r, p)
    return r.finish()
