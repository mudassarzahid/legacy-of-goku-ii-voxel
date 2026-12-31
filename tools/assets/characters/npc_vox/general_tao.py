"""General Tao / Cyborg Mercenary Tao (CharacterDef 50). Joint targets in pixels, facing -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

_NAVY = ramp("NAVY_MID", "NAVY_SH", "NAVY_DEEP", "HAIR_DEEP")
_BOOT = ramp("NG_4", "NG_5", "NG_6", "DARK_DEEP")
_DOME = ramp("NG_3", "NG_5", "NG_6", "DARK_DEEP")
_BRIM = ramp("WHITE_HI", "NG_1", "NG_2", "NG_4")
_GAUNTLET = ramp("NG_1", "NG_3", "NG_5", "NG_6")
_TABARD_PINK = ramp("PINK_HI", "SNOUT_MID", "BANDANA_HI", "PINK_SH")
_TABARD_RED = ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_DEEP")
_SKIN_TAO = ramp("SKIN_W_HI", "TAN_HI", "HAT_SH", "SKIN_W_DEEP")
_EAR_PURP = ramp("JEAN_HI", "FW_3", "JEAN_DEEP", "NAVY_DEEP")


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    right: tuple = ((-5.15, 0.2, 10.2), (-5.25, -0.4, 7.2))
    left: tuple = ((5.15, 0.2, 10.2), (5.25, -0.4, 6.8))
    width: float = 2.1
    stride: float = 0.0
    drop: float = 0.0
    shift: float = 0.0
    step_r: float = 0.0
    step_l: float = 0.0
    braid: tuple = ((0.0, 4.1, 14.4), (0.0, 4.95, 11.4))
    flap_f: tuple = (0.0, 0.0)
    flap_b: tuple = (0.0, 0.0)
    mouth: str = "closed"
    cannon: int = 0
    flash: bool = False
    marks: int = 0
    arc: tuple = ()
    trail: tuple = ()
    mirror: bool = False


def _walk(mirror=False):
    stride = Pose(turn=(6, 10, 2), look=(2, 0, 0), width=2.0, stride=-3.05, drop=0.9, shift=0.35,
                  right=((-5.1, -1.6, 10.2), (-4.7, -4.1, 8.8)), left=((5.1, 1.8, 9.8), (5.2, 3.6, 7.6)),
                  flap_f=(0.0, -2.4), flap_b=(0.0, 2.5), braid=((0.0, 5.8, 15.6), (0.0, 8.6, 14.2)), mirror=mirror)
    passing = Pose(turn=(3, 4, 1), width=2.05, stride=-0.4, step_r=1.0, shift=0.45,
                   right=((-5.15, 0.2, 10.3), (-5.2, -0.8, 7.4)), left=((5.15, 0.4, 10.3), (5.2, 0.4, 7.2)),
                   flap_f=(0.0, -0.4), flap_b=(0.0, 0.6), braid=((0.0, 4.4, 14.8), (0.0, 5.5, 11.8)), mirror=mirror)
    return stride, passing


_W0, _W1 = _walk(False)
_W2, _W3 = _walk(True)

_HURT_0 = Pose(turn=(-7, 0, 0), look=(-6, 0, 0), width=2.3, stride=0.4, drop=-0.3, mouth="shout", marks=1,
               right=((-5.7, -0.5, 10.8), (-6.3, -1.9, 9.1)), left=((5.7, -0.5, 10.8), (6.3, -1.9, 9.1)),
               flap_f=(0.0, -0.7), flap_b=(0.0, 1.0), braid=((0.0, 4.8, 15.2), (0.0, 6.4, 12.6)))
_HURT_1 = Pose(turn=(16, 0, 0), look=(10, 0, 0), width=2.4, stride=-2.6, drop=1.9, mouth="shout", marks=2,
               right=((-4.7, -2.5, 9.2), (-1.3, -4.6, 8.6)), left=((4.7, -2.5, 9.2), (1.3, -4.6, 8.6)),
               flap_f=(0.0, -1.9), flap_b=(0.0, 3.2), braid=((0.0, 5.6, 15.6), (0.0, 7.6, 14.0)))
_HURT_2 = Pose(turn=(12, 0, 0), look=(6, 0, 0), width=2.3, stride=-1.4, drop=1.3,
               right=((-4.7, -2.2, 9.4), (-1.3, -4.4, 8.2)), left=((4.7, -2.2, 9.4), (1.3, -4.4, 8.2)),
               flap_f=(0.0, -1.1), flap_b=(0.0, 1.9), braid=((0.0, 5.0, 15.0), (0.0, 6.6, 12.8)))
_HURT_3 = Pose(turn=(5, 0, 0), look=(2, 0, 0), width=2.2, stride=-0.5, drop=0.5,
               right=((-4.8, -1.9, 9.8), (-1.5, -4.1, 8.3)), left=((4.8, -1.9, 9.8), (1.5, -4.1, 8.3)),
               flap_f=(0.0, -0.5), flap_b=(0.0, 0.8), braid=((0.0, 4.4, 14.6), (0.0, 5.4, 11.8)))

# Anim 5 opens the wrist cannon at a different pitch per facing so it reads in oblique view.
_BLAST_0 = Pose(turn=(-4, -10, 0), look=(-4, 0, 0), width=4.2, stride=-0.3, drop=0.5, mouth="shout", cannon=1,
                right=((-5.4, 0.3, 10.6), (-4.8, -1.6, 8.8)), left=((5.8, -0.5, 16.0), (7.6, -1.4, 19.8)),
                braid=((0.5, 4.4, 14.5), (0.8, 5.6, 11.8)))
_BLAST_1 = Pose(turn=(8, 12, 0), look=(2, 0, 0), width=4.3, stride=-0.4, drop=1.7, cannon=1,
                right=((-6.0, 0.8, 10.4), (-7.0, -0.8, 8.6)), left=((4.9, -2.2, 9.8), (4.8, -6.4, 8.8)),
                braid=((0.0, 4.8, 14.8), (0.0, 6.0, 12.2)))
_BLAST_2 = replace(_BLAST_1, drop=1.9, turn=(5, 16, -2), look=(-2, 0, 0), flash=True,
                   left=((5.0, -2.0, 9.6), (4.9, -6.2, 8.6)), right=((-6.4, 1.2, 10.6), (-7.6, -0.4, 9.2)),
                   flap_f=(-4.2, -1.2), flap_b=(-2.4, 2.2), braid=((-2.4, 5.2, 15.2), (-4.6, 6.8, 13.8)))
_BLAST_N_1 = Pose(turn=(6, -10, 0), width=4.3, stride=0.4, drop=1.3, cannon=1,
                  right=((-5.4, 1.2, 10.4), (-4.4, 1.5, 8.4)), left=((4.8, -2.4, 16.2), (4.5, -5.8, 21.4)),
                  braid=((0.4, 4.6, 14.6), (0.8, 5.8, 12.0)))
_BLAST_N_2 = replace(_BLAST_N_1, drop=1.5, flash=True, flap_b=(1.2, 2.4),
                     braid=((1.5, 5.2, 15.4), (3.0, 7.0, 14.0)))
# Profile cannon poses extend the far arm while the near arm braces at the hip.
_BLAST_W = (
    Pose(turn=(0, -8, 0), look=(-2, 0, 0), width=2.05, stride=-3.1, drop=0.5, mouth="shout", cannon=-1,
         right=((-4.3, -2.5, 18.2), (-3.9, -4.6, 25.4)), left=((5.0, 1.2, 10.4), (4.9, -0.5, 8.2)),
         flap_f=(0.0, -2.2), flap_b=(0.0, 2.0), braid=((0.0, 4.6, 14.8), (0.0, 5.8, 12.2))),
    Pose(turn=(10, -12, 0), width=2.05, stride=-3.5, drop=1.8, cannon=-1,
         right=((-3.8, -4.0, 13.8), (-3.2, -9.2, 14.0)), left=((4.9, 2.2, 10.2), (4.5, 0.6, 8.6)),
         flap_f=(0.0, -2.4), flap_b=(0.0, 2.2), braid=((0.0, 5.6, 15.2), (0.0, 8.4, 13.4))),
    Pose(turn=(10, -12, 0), width=2.05, stride=-3.5, drop=2.0, cannon=-1, flash=True,
         right=((-3.8, -4.0, 13.8), (-3.2, -9.2, 14.0)), left=((4.9, 2.2, 10.2), (4.5, 0.6, 8.6)),
         flap_f=(0.0, -2.2), flap_b=(0.0, 6.4), braid=((0.0, 5.8, 16.0), (0.0, 8.6, 18.4))),
)

# Anim 6 draws bare metal-hand sweeps with white arcs (no sword in ROM art).
_PUNCH_R = (
    Pose(turn=(-3, -18, 0), look=(-2, 0, 0), width=3.8, stride=-1.0, drop=0.6,
         right=((-6.8, -0.5, 14.6), (-9.6, -1.8, 16.4)), left=((4.6, -2.5, 10.4), (2.4, -4.5, 9.6)),
         braid=((1.2, 4.4, 14.8), (3.4, 5.2, 13.8))),
    Pose(turn=(14, 12, -3), look=(4, 0, 0), width=4.2, stride=-1.2, drop=2.4,
         right=((-5.6, -3.5, 7.6), (-5.4, -6.2, 3.6)), left=((6.2, 0.8, 10.2), (8.2, -1.0, 8.4)),
         flap_f=(1.6, -1.4), braid=((-0.6, 5.0, 14.8), (-1.4, 6.4, 13.6)),
         arc=((-8.2, -3.5, 21.0), (-10.8, -6.0, 11.5), (-5.8, -6.8, 2.2), 0.40, 0.92, 0.48)),
    Pose(turn=(16, 36, 3), look=(2, 0, 0), width=4.2, stride=-1.2, drop=2.5,
         right=((-2.5, -5.2, 6.4), (0.8, -6.8, 3.2)), left=((6.0, 2.2, 10.2), (7.6, 0.2, 8.6)),
         flap_f=(3.8, -1.6), braid=((-2.8, 4.6, 15.6), (-6.8, 4.8, 17.8)),
         arc=((-9.0, -5.8, 8.0), (-3.0, -8.6, 0.9), (5.6, -7.2, 4.0), 0.42, 0.98, 0.48)),
    Pose(turn=(10, 42, 2), width=4.2, stride=-1.0, drop=1.5,
         right=((-1.8, -4.8, 8.2), (1.8, -5.8, 7.2)), left=((6.0, 2.0, 11.4), (7.6, -0.2, 11.4)),
         flap_f=(2.0, -1.2), braid=((-3.0, 4.4, 15.4), (-6.8, 4.6, 16.8)),
         trail=((5.8, -6.0, 3.8, 0.60), (6.7, -5.6, 4.6, 0.45))),
)
_OVERHEAD = (
    Pose(turn=(3, -14, 0), width=3.6, stride=0.8, drop=0.8,
         right=((-5.6, -1.2, 11.2), (-7.6, -2.8, 11.8)), left=((5.1, 1.0, 10.2), (4.5, 0.2, 8.4))),
    Pose(turn=(-4, -20, 4), look=(-3, 0, 0), width=3.6, stride=1.0, drop=0.8,
         right=((-6.0, -1.8, 17.5), (-5.5, -2.5, 25.0)), left=((5.3, 0.6, 10.8), (6.1, -1.0, 9.2)),
         arc=((-8.2, 0.5, 9.5), (-9.4, -1.0, 22.5), (-4.0, -2.0, 29.8), 0.42, 0.92, 0.52)),
    Pose(turn=(6, 26, -4), width=3.7, stride=0.8, drop=1.0,
         right=((-4.6, -3.4, 21.8), (3.8, -3.8, 27.4)), left=((5.5, 1.5, 10.2), (6.5, 0.0, 8.6)),
         flap_b=(-4.4, 2.2), braid=((-2.4, 4.8, 15.6), (-5.8, 5.2, 16.8)),
         arc=((-7.8, -1.5, 21.5), (-1.2, -2.5, 32.8), (7.0, -2.8, 26.8), 0.45, 1.05, 0.50)),
    Pose(turn=(6, 40, -2), width=3.5, stride=1.0, drop=0.8,
         right=((1.2, -6.8, 17.6), (6.8, -4.8, 20.6)), left=((5.1, 1.8, 10.2), (5.5, 0.6, 8.4)),
         flap_b=(-2.0, 1.4), braid=((-1.8, 4.8, 15.2), (-4.4, 5.2, 16.0)),
         trail=((8.0, -2.5, 25.4, 0.65), (9.0, -2.2, 26.6, 0.52))),
)
_SWIPE = (
    Pose(turn=(6, -24, 0), width=2.05, stride=-3.3, drop=1.1,
         left=((5.4, 2.6, 10.8), (5.4, 4.7, 10.4)), right=((-4.5, -2.5, 10.8), (-3.8, -5.2, 10.2)),
         flap_f=(0.0, -2.2), flap_b=(0.0, 2.0)),
    Pose(turn=(10, 28, 0), width=2.0, stride=-3.2, step_r=1.5, drop=1.4,
         left=((4.4, -4.5, 12.5), (3.8, -11.2, 12.5)), right=((-4.9, 2.5, 10.2), (-4.7, 4.5, 8.6)),
         flap_f=(0.0, -2.2), flap_b=(0.0, 5.0), braid=((0.0, 5.4, 15.2), (0.0, 7.8, 14.8)),
         # Placed outboard (+X) so the straight speed-line stays clear of the sleeve in profile.
         arc=((6.2, 2.0, 12.7), (6.0, -4.4, 12.7), (5.2, -10.8, 12.7), 0.42, 0.66, 0.44),
         trail=((6.2, 3.8, 12.7, 0.55),)),
    Pose(turn=(8, 52, 0), width=2.05, stride=-3.3, drop=1.8,
         left=((3.2, -5.0, 12.0), (0.8, -6.4, 12.6)), right=((-5.1, 2.2, 10.4), (-5.5, 4.0, 9.2)),
         flap_f=(1.4, -2.6), flap_b=(0.0, 4.0), braid=((0.0, 5.2, 15.0), (0.0, 7.2, 14.0)),
         arc=((5.4, -1.0, 13.4), (5.2, -13.6, 14.8), (4.6, -6.8, 18.6), 0.52, 1.15, 0.62)),
    Pose(turn=(4, 78, 0), width=2.05, stride=-2.9, drop=0.8,
         left=((2.8, -3.5, 11.0), (-0.8, -5.2, 11.4)), right=((-5.1, 1.4, 10.6), (-4.7, -0.5, 8.6)),
         flap_f=(0.4, -1.8), flap_b=(0.0, 1.4), trail=((4.2, -7.8, 17.4, 0.58),)),
)

POSES = {
    "idle_0": Pose(),
    # Deliberate still idle; only mid-braid and hem sway inside idle_0's bounds.
    "idle_1": Pose(braid=((0.42, 4.1, 14.4), (0.30, 4.95, 11.4)), flap_f=(0.20, 0.0)),
    "walk_0": _W0, "walk_1": _W1, "walk_2": _W2, "walk_3": _W3,
    "hurt_0": _HURT_0, "hurt_1": _HURT_1, "hurt_2": _HURT_2, "hurt_3": _HURT_3,
    "hurt_n_0": replace(_HURT_0, mirror=True), "hurt_n_1": replace(_HURT_1, mirror=True),
    "blaster_0": _BLAST_0, "blaster_1": _BLAST_1, "blaster_2": _BLAST_2,
    "blaster_n_1": _BLAST_N_1, "blaster_n_2": _BLAST_N_2,
}


def _add_seq(stem, seq, mirror=False):
    names = tuple(f"{stem}_{i}" for i in range(len(seq)))
    for name, pose in zip(names, seq, strict=True):
        POSES[name] = replace(pose, mirror=mirror) if mirror else pose
    return names


_BW, _BE = _add_seq("blaster_w", _BLAST_W), _add_seq("blaster_e", _BLAST_W, mirror=True)
_PR, _OV = _add_seq("punch_r", _PUNCH_R), _add_seq("overhead", _OVERHEAD)
_SW, _SE = _add_seq("swipe", _SWIPE), _add_seq("swipe_e", _SWIPE, mirror=True)

_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
_HURT = ("hurt_0", "hurt_1", "hurt_2", "hurt_3")
ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    1: _WALK,
    2: _HURT,
    5: ("blaster_0", "blaster_1", "blaster_2"),
    6: _PR,
}
DIRECTIONS = {
    # East profile is horizontally flipped in the ROM; shift walk phase to match.
    1: (_WALK, _WALK, _WALK, ("walk_2", "walk_3", "walk_0", "walk_1")),
    2: (_HURT, ("hurt_n_0", "hurt_n_1", "hurt_2", "hurt_3"), _HURT, _HURT),
    5: (("blaster_0", "blaster_1", "blaster_2"), ("blaster_0", "blaster_n_1", "blaster_n_2"), _BW, _BE),
    6: (_PR, _OV, _SW, _SE),
}


def _rig(pose):
    sign = -1 if pose.mirror else 1

    def turn(rot):
        return rot[0], sign * rot[1], sign * rot[2]

    data = _default_pose(torso_offset=(sign * pose.shift, 0.0, -pose.drop), torso_rot=turn(pose.turn),
                         head_rot=turn(pose.look), grid_pad=(68, 68, 72))
    rig = Rig(data, head_k=1.0)
    for i, side in enumerate((-1, 1)):
        direction = sign * side
        shoulder = rig.world_of_torso((side * 4.15, 0.0, 13.0))
        hip = rig.world_of_torso((side * 1.85, 0.0, 7.6))
        arm = pose.right if direction < 0 else pose.left
        elbow, hand = [(sign * x, y, z) for x, y, z in arm]
        lift = pose.step_r if direction < 0 else pose.step_l
        y = direction * pose.stride
        knee = (side * (pose.width + 0.25) + 0.35 * sign * pose.shift,
                y * 0.55 - 0.55 - 0.4 * pose.drop - 1.1 * lift, 4.8 - 0.5 * pose.drop + lift)
        ankle = (side * pose.width, y + 0.6 * lift, 2.15 + lift)
        toe = (side * 0.22, -1.75, -1.0 + 0.45 * lift)
        rig.arms[i] = shoulder, elbow, hand
        rig.legs[i] = hip, knee, ankle, toe, lift == 0.0
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for (hip, knee, ankle, toe, planted), (boot, _, _) in zip(
            rig.legs, rig.boot_sdfs(r=(1.32, 1.28), cuff=(1.45, 1.48, 1.05)), strict=True):
        trouser = smin(sd_capsule(*xyz, *hip, *knee, 1.62, 1.38), sd_capsule(*xyz, *knee, *ankle, 1.38, 1.18), 0.35)
        col = put(col, trouser <= 0, shade(trouser, _NAVY, t=(0.55, 0.05, -0.35)))
        color = shade(boot, _BOOT, t=(0.50, 0.05, -0.35))
        if planted:
            color = put(color, rig.Z < 0.55, P["HAIR_DEEP"])
        else:
            color = put(color, Rig.along(*xyz, ankle, np.add(ankle, toe)) > 1.25, P["DARK_DEEP"])
        col = put(col, boot <= 0, color)
    rig.col = col


def _torso_and_tabard(rig, pose):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax, sign = np.abs(x), (-1 if pose.mirror else 1)

    tunic = sd_round_box(x, y, z, 0.0, 0.0, 10.6, 3.65, 2.55, 3.65, 1.05)
    body = smin(smin(tunic, sd_ellipsoid(x, y, z, 0.0, 0.0, 7.4, 3.4, 2.4, 1.8), 0.6),
                sd_capsule(x, y, z, 0.0, 0.0, 13.6, 0.0, 0.0, 15.6, 2.05), 0.4)
    col = put(rig.col, body <= 0, shade(body, _NAVY, t=(0.55, 0.05, -0.35)))

    yoke = np.maximum(sd_round_box(x, y, z, 0.0, 0.0, 13.15, 4.25, 2.95, 1.90, 0.72), 11.2 - z)
    armpit = (ax > 3.15) & (np.abs(y) < 1.35) & (z < 13.70)
    y_col = shade(yoke, _TABARD_PINK, t=(0.62, -0.15, -0.60))
    red_top = (z > 14.50) | (ax > 3.45) | ((y < -1.5) & (z > 14.15))
    y_col = put(y_col, red_top, shade(yoke, _TABARD_RED, t=(0.45, -0.05, -0.45)))
    front_bib = (y < -1.8) & (z >= 11.4) & (z <= 14.3)
    lapel = front_bib & ((np.abs(ax - (2.35 - 0.55 * (14.2 - z))) < 0.34)
                         | ((ax < 0.38) & (z > 12.9) & (z < 14.3))
                         | ((np.abs(z - 12.60) < 0.28) & (ax < 2.1)))
    y_col = put(y_col, lapel, P["BANDANA_SH"])
    y_col = put(y_col, front_bib & (x > 0.75) & (x < 1.50) & (z > 12.35) & (z < 13.00), P["WHITE_HI"])
    col = put(col, (yoke <= 0) & ~armpit, y_col)

    sash = sd_round_box(x, y, z, 0.0, 0.0, 11.10, 3.65, 3.05, 0.48, 0.22)
    col = put(col, sash <= 0, shade(sash, _TABARD_RED, t=(0.50, 0.0, -0.45)))

    for is_front, (dx_h, dy_h) in ((True, pose.flap_f), (False, pose.flap_b)):
        dx_hem = sign * dx_h
        stretch = float(np.hypot(dx_hem, dy_h))
        z_hem = 3.15 + min(3.4, 0.44 * stretch)
        t = np.clip((11.1 - z) / max(11.1 - z_hem, 2.0), 0.0, 1.0)
        # Linear-plus-quadratic curve clears the upper thigh smoothly on strides.
        cx = dx_hem * (t * t)
        cy = (-2.65 if is_front else 2.65) + dy_h * (0.45 * t + 0.55 * t * t)
        half_w = 2.62 - 0.38 * t
        qx = np.abs(x - cx) - half_w
        qy = np.abs(y - cy) - (0.52 + 0.14 * min(stretch, 4.0) * t)
        qz = np.maximum(z - 11.25, z_hem - z)
        d_flap = np.maximum(np.maximum(qx, qy), qz)
        d_corner = np.maximum(qy, np.hypot(np.maximum(qx + 0.4, 0.0), np.maximum(qz + 0.4, 0.0)) - 0.4)
        d_flap = np.where((qx > -0.4) & (qz > -0.4), d_corner, d_flap)
        f_col = shade(d_flap, _TABARD_PINK, t=(0.62, -0.18, -0.60))
        if pose.flash and is_front:
            f_col = put(f_col, (t > 0.30) & (t < 0.72) & (np.abs(x - cx) < half_w - 1.05), P["WHITE_HI"])
        border = (np.abs(x - cx) > half_w - 0.65) | (z < z_hem + 0.72)
        f_col = put(f_col, border, shade(d_flap, _TABARD_RED, t=(0.45, -0.05, -0.45)))
        col = put(col, d_flap <= 0, f_col)
    rig.col = col


def _arms(rig, pose):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    cannon_side = (-1 if pose.mirror else 1) * pose.cannon
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.35, 1.24)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.26, 1.20)
        sleeve = smin(upper, fore, 0.30)
        t_f = Rig.along(*xyz, elbow, hand)
        col = put(col, (sleeve <= 0) & ((upper < fore) | (t_f < 0.35)),
                  shade(sleeve, _NAVY, t=(0.55, 0.05, -0.35)))

        if side == cannon_side and pose.cannon != 0:
            ev, hv = np.array(elbow, dtype=np.float32), np.array(hand, dtype=np.float32)
            axis = hv - ev
            axis /= float(np.linalg.norm(axis) + 1e-6)
            cuff_a, cuff_b = tuple(ev + 0.34 * (hv - ev)), tuple(hv + 0.95 * axis)
            barrel = sd_capsule(*xyz, *cuff_a, *cuff_b, 1.48, 1.62)
            # Flat-cut front lip and wide dark bore so the open muzzle reads clearly.
            proj = (rig.X - cuff_b[0]) * axis[0] + (rig.Y - cuff_b[1]) * axis[1] + (rig.Z - cuff_b[2]) * axis[2]
            barrel = np.maximum(barrel, proj)
            bore = sd_capsule(*xyz, *tuple(hv - 0.3 * axis), *tuple(hv + 2.0 * axis), 0.90, 0.96)
            metal = np.maximum(barrel, -bore)
            m_col = shade(metal, _GAUNTLET, t=(0.72, 0.18, -0.34))
            if pose.flash:
                m_col = put(m_col, Rig.along(*xyz, cuff_a, cuff_b) > 0.45, P["WHITE_HI"])
            col = put(col, metal <= 0, m_col)
            plug = sd_capsule(*xyz, *tuple(hv - 0.6 * axis), *tuple(hv + 0.25 * axis), 0.88, 0.88)
            col = put(col, plug <= 0, P["HAIR_DEEP"])
        else:
            cuff = sd_capsule(*xyz, *elbow, *hand, 1.38, 1.34)
            gauntlet = smin(np.maximum(cuff, 0.30 - t_f), sd_ellipsoid(*xyz, *hand, 1.34, 1.34, 1.42), 0.25)
            g_col = shade(gauntlet, _GAUNTLET, t=(0.76, 0.24, -0.32))
            glint = sd_ellipsoid(*xyz, hand[0] + side * 0.45, hand[1] - 0.55, hand[2] + 0.55, 0.55, 0.55, 0.55) <= 0
            g_col = put(g_col, glint, P["WHITE_HI"])
            g_col = put(g_col, (np.abs(t_f - 0.36) < 0.08) & (cuff <= 0.1), P["NG_6"])
            col = put(col, gauntlet <= 0, g_col)
    rig.col = col


def _head_and_helmet(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax, col = np.abs(x), rig.col

    skull = sd_ellipsoid(x, y, z, 0.0, 0.05, 20.1, 4.75, 4.65, 4.65)
    head = smin(smin(skull, sd_ellipsoid(x, y, z, 0.0, -0.70, 17.15, 4.05, 3.85, 2.35), 0.70),
                sd_ellipsoid(x, y, z, 0.0, -1.55, 15.65, 2.75, 2.85, 1.15), 0.55)
    head = smin(head, sd_ellipsoid(x, y, z, 0.0, -4.65, 17.85, 0.65, 0.65, 0.58), 0.22)

    face_c = shade(head, _SKIN_TAO, light=(-0.30, -0.70, 0.60), t=(0.48, 0.06, -0.38))
    nose_patch = (y < -3.3) & (ax < 0.78) & (z >= 17.25) & (z <= 18.65)
    visor_c = shade(head, _NAVY, t=(0.68, 0.14, -0.35))
    visor_c = put(visor_c, (y > 2.0) & (z > 17.6) & (z < 20.3) & (ax < 3.4), P["NAVY_SH"])
    visor_c = put(visor_c, (y > 1.6) & ((z <= 17.6) | (z >= 20.3)), P["HAIR_DEEP"])
    face_c = put(face_c, ((z > 17.80) | (y > -1.05)) & ~nose_patch, visor_c)

    moust_z = 17.20 - 0.13 * np.maximum(ax - 1.1, 0.0) ** 2
    face_c = put(face_c, (y < -2.9) & (ax < 3.15) & (np.abs(z - moust_z) < 0.38), P["HAIR_DEEP"])
    if pose.mouth == "shout":
        face_c = put(face_c, (y < -3.3) & (ax < 1.85) & (z > 15.20) & (z < 16.90), P["HAIR_DEEP"])

    eye = (y < -2.25) & (ax > 0.72) & (ax < 3.45) & (z > 18.30) & (z < 20.75)
    if pose.flash:
        face_c = put(face_c, eye, P["SNOUT_MID"])
        face_c = put(face_c, eye & (ax > 1.1) & (ax < 2.95) & (z > 18.75) & (z < 20.35), P["WHITE_HI"])
    else:
        face_c = put(face_c, eye, P["BANDANA_DEEP"])
        face_c = put(face_c, eye & (ax > 0.98) & (ax < 3.15) & (z > 18.6) & (z < 20.45), P["EYE_GLOW_RED"])
        face_c = put(face_c, eye & (ax > 1.65) & (ax < 2.85) & (z > 18.85) & (z < 19.9), P["BANDANA_HI"])
    col = put(col, head <= 0, face_c)

    ear = sd_ellipsoid(ax, y, z, 4.95, 0.30, 19.15, 1.12, 1.48, 1.48)
    ear_c = put(shade(ear, _EAR_PURP), (ax < 5.45) & (np.hypot(y - 0.30, z - 19.15) > 1.05), P["NG_5"])
    ear_c = put(ear_c, (ax > 5.35) & (np.hypot(y - 0.30, z - 19.15) < 0.85), P["JEAN_HI"])
    if pose.flash:
        ear_c = put(ear_c, y < 0.2, P["WHITE_HI"])
    col = put(col, ear <= 0, ear_c)

    brim = np.maximum((np.hypot(x / 5.08, (y - 0.05) / 4.95) - 1.0) * 5.0, np.abs(z - 22.30) - 1.28)
    brim_c = shade(brim, _BRIM, t=(0.45, -0.05, -0.45))
    brim_c = put(brim_c, (z >= 21.65) & (z <= 22.70), P["WHITE_HI"])
    brim_c = put(brim_c, z < 21.45, P["NG_5"])
    brim_c = put(brim_c, z > 23.10, P["NG_4"])
    if pose.flash:
        brim_c = put(brim_c, (y < 1.2) & (z >= 21.5), P["WHITE_HI"])
        brim_c = put(brim_c, y >= 2.0, P["HAIR_DEEP"])

    t_h = np.clip((z - 23.2) / 6.45, 0.0, 1.0)
    taper = 1.0 - 0.74 * t_h ** 2.05
    rad_x, rad_y = np.maximum(4.95 * taper, 0.35), np.maximum(4.82 * taper, 0.35)
    dome_r = (np.hypot(x / rad_x, (y - 0.05) / rad_y) - 1.0) * np.maximum(4.95 * taper, 0.8)
    dome = np.maximum(dome_r, np.maximum(23.15 - z, z - 29.50))
    dome_c = shade(dome, _DOME, t=(0.60, 0.12, -0.35))
    if pose.flash:
        # High-contrast muzzle lighting: bright front lip, inked-black dome shell.
        dome_c = put(dome_c, z > 23.4, P["HAIR_DEEP"])
        dome_c = put(dome_c, (y < -2.6) & (z < 26.8), P["NG_2"])

    slit_lo = (z >= 24.50) & (z <= 25.45) & (ax > 1.50) & (np.abs(y) < 4.10)
    slit_hi = (z >= 26.60) & (z <= 27.45) & (ax > 1.15) & (np.abs(y) < 3.45)
    slit_c = put(np.full(x.shape, P["FW_3"], dtype=np.uint8), (ax > 1.75) & (np.abs(y) < 2.8), P["JEAN_HI"])
    dome_c = put(dome_c, slit_lo | slit_hi, slit_c)

    ridge_w = 0.65 + 0.18 * (1.0 - t_h)
    ridge = np.maximum(np.maximum(ax - ridge_w, dome - 0.62), np.maximum(21.65 - z, z - 29.95))
    ridge_c = put(shade(ridge, _BRIM, t=(0.30, -0.25, -0.65)), (ax < 0.45) & (z > 21.8), P["WHITE_HI"])
    if pose.flash:
        ridge_c = put(ridge_c, y < 0.5, P["WHITE_HI"])

    col = put(put(put(col, dome <= 0, dome_c), brim <= 0, brim_c), ridge <= 0, ridge_c)

    sign = -1 if pose.mirror else 1
    root = rig.world_of_torso((0.0, 3.25, 17.1))
    mid = rig.world_of_torso((sign * pose.braid[0][0], pose.braid[0][1], pose.braid[0][2]))
    tip = rig.world_of_torso((sign * pose.braid[1][0], pose.braid[1][1], pose.braid[1][2]))
    braid = sd_bezier_spike(rig.X, rig.Y, rig.Z, root, mid, tip, 1.30, 1.02, 0.50, steps=10)
    braid = braid - 0.14 * np.sin(Rig.along(rig.X, rig.Y, rig.Z, root, tip) * 16.0)
    rig.col = put(col, braid <= 0, shade(braid, RAMPS["hair_blk"], t=(0.75, 0.30, -0.15)))


def _fx(rig, pose):
    sign = -1 if pose.mirror else 1
    if pose.arc:
        p0, p1, p2, r0, r1, r2 = pose.arc
        pts = [(sign * x, y, z) for x, y, z in (p0, p1, p2)]
        d_arc = sd_bezier_spike(rig.X, rig.Y, rig.Z, *pts, r0, r1, r2, steps=12)
        rig.col = put(rig.col, (d_arc <= 0) & (rig.col == 0), P["WHITE_HI"])
    for x, y, z, r in pose.trail:
        d_dot = sd_ellipsoid(rig.X, rig.Y, rig.Z, sign * x, y, z, r, r, r)
        rig.col = put(rig.col, (d_dot <= 0) & (rig.col == 0), P["WHITE_HI"])
    if pose.marks:
        # Placed clear in front of the helmet (-Y) so ticks read cleanly in profile too.
        bold = pose.marks == 1
        ticks = (
            ((-6.4, -6.6, 25.4), (-8.2, -8.4, 25.6)),
            ((-5.7, -5.8, 27.6), (-7.2, -7.4, 29.1)),
            ((-3.6, -4.4, 29.4), (-4.1, -5.2, 31.3)),
        ) if bold else (
            ((-7.2, -7.6, 25.6), (-7.8, -8.1, 25.8)),
            ((-6.3, -6.7, 28.4), (-6.8, -7.2, 28.9)),
            ((-3.8, -4.8, 30.2), (-4.1, -5.2, 30.8)),
        )
        rad = 0.48 if bold else 0.44
        for a, b in ticks:
            d_t = sd_capsule(rig.Hx, rig.Hy, rig.Hz, sign * a[0], a[1], a[2], sign * b[0], b[1], b[2], rad)
            rig.col = put(rig.col, d_t <= 0, P["WHITE_HI"])


def build(char_name, pose_name):
    assert char_name == "general_tao"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _torso_and_tabard(rig, pose)
    _arms(rig, pose)
    _head_and_helmet(rig, pose)
    _fx(rig, pose)
    return rig.finish()
