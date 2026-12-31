"""Shoulder gunners, CharacterDefs 141–143. Distances are in GBA pixels."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

_CLOTH = {
    "gunner": ramp("SNOUT_MID", "BANDANA_HI", "BANDANA_MID", "BANDANA_SH", "BANDANA_DEEP"),
    "gunner_blue": ramp("ARC_MID", "BANDANA_B_HI", "BANDANA_B_MID", "GEM_BLUE", "CB_SH"),
    "gunner_green": ramp("A16_SH", "A16_MID", "PIC_MID", "CG_SH", "NG_6"),
}
_TAN = ramp("TAN_HI", "SKIN_W_MID", "TAN_MID", "SKIN_W_DEEP")
_GREY = ramp("NG_4", "NG_5", "NG_6", "DARK_SH")


@dataclass(frozen=True)
class Pose:
    eyes: str = "open"
    drop: float = 0
    shift: float = 0
    lean: float = 0
    pitch: float = -8
    stride: float = 0
    lift: float = 0
    tail: float = 0
    elbow: tuple = (5.53, 0, 13)
    fist: tuple = (5.75, -0.8, 9.35)
    tilt: float = 0.05
    kick: float = 0
    ticks: int = 0
    profile: bool = False
    kneel: bool = False
    flash: int = 0
    smoke: int = 0
    exhaust: bool = False


# Positive stride leads with the right boot. The profile drawing leads with
# the near leg, so the west view starts half a cycle later.
_WALK = (
    Pose(drop=1, stride=3.65, lean=4, tail=1.2, elbow=(5.4, -2.4, 12.6), fist=(4.8, -5, 10.1)),
    Pose(shift=-0.68, stride=0.59, lift=1.72, tail=0.28, elbow=(5, -0.5, 13), fist=(5.1, -1.6, 9.4)),
    Pose(drop=1, stride=-3.65, lean=4, tail=1.85, elbow=(5.3, 1.4, 12.3), fist=(5.7, 2.85, 8.9)),
    Pose(shift=0.68, stride=-0.59, lift=-1.72, tail=-0.32, elbow=(6.1, 0.6, 13), fist=(6.25, 0.3, 9.4)),
)
_HURT = (
    Pose("hurt", drop=0.95, shift=-0.6, lean=-6, pitch=-16, stride=1.4, lift=1.55, tail=0.8, ticks=1,
         elbow=(5.3, 0, 12.4), fist=(4.3, -3.4, 9.7)),
    Pose("hurt", drop=2.83, lean=8, pitch=2, stride=3.1, tilt=-0.09, tail=-1, ticks=2,
         elbow=(5.86, -2.1, 10), fist=(3.3, -4.7, 9)),
    Pose("hurt", drop=1.16, shift=-0.46, lean=-2, pitch=-13, stride=1.45, lift=1.25, tail=1.46,
         elbow=(5.3, -1.4, 11.6), fist=(4.7, -3.4, 9.4)),
)
_AIM = Pose(drop=3.5, kneel=True, tilt=0.02, elbow=(4.77, -2.3, 10.2), fist=(0.24, -4.85, 9.62))
_GLOW = replace(_AIM, eyes="blink", tilt=-0.1, tail=0.65, flash=1, elbow=(2.55, -4.1, 11.3),
                fist=(-3.17, -5.67, 12.42))
_FIRE = replace(_GLOW, drop=3, lean=-6, pitch=-15, kick=0.68, tilt=0.31, tail=-0.72, flash=2,
                smoke=1, elbow=(2.61, -3.42, 12.55), fist=(-3.26, -4.6, 14.24))
_SETTLE = replace(_GLOW, tail=1.08, smoke=2, pitch=-5)

POSES = {"idle_0": Pose(), "idle_1": Pose("blink")}


def _series(stem, poses):
    names = tuple(f"{stem}_{i}" for i in range(len(poses)))
    POSES.update(zip(names, poses, strict=True))
    return names


_walk = _series("bazooka_walk", _WALK)
_hurt = _series("hurt", _HURT) + ("idle_0",)
_side = _series("stumble", (
    replace(_HURT[0], profile=True, stride=2.54, lift=2.18, elbow=(5.65, -1.6, 12.35), fist=(5, -4.1, 10.1)),
    replace(_HURT[1], profile=True, stride=3.97, elbow=(5.26, 0, 10.64), fist=(4.8, -2.35, 7.64)),
    replace(_HURT[2], profile=True, stride=2.21, lift=0, elbow=(5.42, -1.95, 11.6), fist=(4.91, -4.3, 10)),
)) + ("idle_0",)
_aim = _series("bazooka_aim", (_AIM,))
_fire = _aim + _series("bazooka_fire", (_GLOW, _FIRE, _SETTLE))
# The rear and side drawings curl the smoke above the back of the tube.
_vent = _fire[:2] + _series("exhaust", [replace(p, exhaust=True) for p in (_FIRE, _SETTLE)])
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    1: (_walk, _walk, _walk[2:] + _walk[:2], _walk),
    2: (_hurt, _hurt, _side, _side),
    6: (_fire, _vent, _vent, _vent),
}


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0, 2.25 - p.drop), torso_rot=(p.lean, 0, 0),
                         head_offset=(1, -0.8, 0.15), head_rot=(p.pitch, 0, 0), grid_pad=(46, 52, 66))
    rig = Rig(data)
    for i, side in enumerate((-1, 1)):
        hip = rig.world_of_torso((1.95 * side, 0, 7.1))
        lift = max(0, p.lift * side)
        y = 0.4 + p.stride * side
        knee = (side * 2.7 + p.shift * 0.6, y * 0.58 - 0.95 - lift, 6.3 - p.drop * 0.5 + lift)
        ankle = (side * 2.65, y, 2.5 + lift)
        rig.legs[i] = hip, knee, ankle, (side * 0.45, -1.65, -1.15), lift == 0
    if p.ticks == 2 and not p.profile:
        for i, side in enumerate((-1, 1)):
            hip, _, _, toe, _ = rig.legs[i]
            knee = (side * 3.74, -1.86, 4.81)
            rig.legs[i] = hip, knee, (side * 3.34, side * 0.95, 2.5), toe, True
    if p.profile:
        # The right boot swings clear on the first hit, planted again by recovery.
        hip, _, _, toe, _ = rig.legs[1]
        rig.legs[1] = hip, (2.8, 0.67, 5.76 - p.drop * 0.31), (2.8, p.stride, 2.5), toe, True
        if p.lift:
            hip, _, _, toe, _ = rig.legs[0]
            rig.legs[0] = hip, (-2.74, -3.1, 6.7), (-2.7, -1.05, 2.5 + p.lift), toe, False
    if p.kneel:
        rig.legs[0] = rig.legs[0][0], (-2.72, -4.6, 6.7), (-2.7, -4.1, 2.5), (-0.35, -1.5, -1), True
        rig.legs[1] = rig.legs[1][0], (2.6, -0.67, 1.97), (2.68, 3.6, 2.2), (0, 1, -2), False
    return rig


def _legs(rig, p):
    x, y, z = rig.X, rig.Y, rig.Z
    legs, pants = rig.leg_sdfs(thigh=(2.32, 2.08), calf=(2.1, 1.78), pelvis=2.15, pelvis_drop=-0.55)
    for thigh, calf in legs:
        pants = smin(pants, smin(thigh, calf, 0.5), 0.3)
    # Interlocking patches follow the folds up the trouser legs.
    u = x - p.shift + 0.52 * np.sin(y * 1.25)
    v = rig.Tz + 0.55 * np.cos(x * 1.75 + y)
    patch = np.sin(u * 1.13 + v * 0.86) + 0.6 * np.sin(v * 1.55 - u + y)
    color = np.where(patch > 0, P["PIC_SH"], P["A16_SH"])
    color = put(color, patch > 0.82, P["PIC_MID"])
    color = put(color, patch < -0.99, P["A16_MID"])
    rig.col = put(rig.col, pants <= 0, color)
    if p.kneel:
        pad = sd_ellipsoid(x, y, z, -2.72, -4.7, 7.96, 2.4, 2.06, 1.3)
        rig.col = put(rig.col, pad <= 0, np.where(z > 8.55, P["GEM_BLUE"], P["CB_SH"]))
    for _, _, (a, b, c), (dx, dy, _), _ in rig.legs:
        toe = sd_round_box(x, y, z, a + dx * 1.4, b + dy * 0.65, c - 1.05, 2.29, 2.96, 1.57, 1)
        shaft = sd_round_box(x, y, z, a, b, c + 0.5, 2, 1.98, 1.85, 0.65)
        if p.kneel and a > 0:
            toe = sd_round_box(x, y, z, a, b + 1.7, 2.4, 2.08, 1.53, 2.5, 1)
            shaft = sd_round_box(x, y, z, a, b - 0.25, 2.34, 1.92, 1.7, 1.9, 0.62)
        boot = smin(toe, shaft, 0.4)
        leather = shade(boot, ramp("NG_4", "NG_5", "NG_6", "NG_6"), t=(0.92, 0.62, -0.4))
        leather = put(leather, (z < c - 1.8) | (z > c + 1.68), P["DARK_SH"])
        rig.col = put(rig.col, boot <= 0, leather)


def _vest(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    shirt = sd_round_box(x, y, z, 0, 0, 11.6, 4.15, 2.86, 3.18, 1.3)
    rig.col = put(rig.col, shirt <= 0, shade(shirt, ramp("BROWN_MID", "CHESTNUT_SH", "BROWN_SH", "CHESTNUT_DEEP")))
    vest = sd_round_box(x, y, z, 0, 0, 11.96, 4.95, 3.27, 3.39, 0.94)
    gap = (y < 0) & (ax < 1.55)
    color = shade(vest, _GREY, t=(0.95, 0.58, -0.55), light=(0, -0.4, 0.92))
    web = ((ax > 2.1) & (ax < 4.1) & (y < -2.6)) | ((y > 2.6) & (ax < 4.14))
    for height in (10.3, 12.35):
        strap = web & (np.abs(z - height) < 0.5)
        color = put(color, strap, np.where(np.abs(ax - 2.6) < 0.55, P["NG_4"], P["NG_5"]))
    rig.col = put(rig.col, (vest <= 0) & ~gap, color)


def _arms(rig, p, gun):
    xyz = rig.X, rig.Y, rig.Z
    x, y, z = gun
    grip = sd_round_box(*xyz, x, y - 4.7, z - 3.2 + 4.7 * p.tilt, 0.8, 0.89, 2.1, 0.3)
    pad = sd_round_box(*xyz, x + 0.4, y, z - 2.1, 1.48, 2.73, 1.02, 0.45)
    rig.col = put(rig.col, (grip <= 0) | (pad <= 0), P["DARK_SH"])
    rig.arms[0] = (rig.world_of_torso((-4.55, 0, 13.95)), (x, y - 1.4, z - 5.5),
                   (x, y - 4.7, z - 3.54 + 4.7 * p.tilt))
    rig.arms[1] = rig.world_of_torso((4.55, 0, 13.4)), p.elbow, p.fist
    for upper, fore, _, (_, elbow, hand) in rig.arm_sdfs(upper=(1.84, 1.58), fore=(1.62, 1.32)):
        arm = smin(upper, fore, 0.25)
        skin = shade(arm, _TAN, t=(0.64, 0.08, -0.52), light=(0.43, -0.79, 0.43))
        skin = put(skin, (Rig.along(*xyz, elbow, hand) > 0.71) & (fore < upper), P["NG_6"])
        rig.col = put(rig.col, arm <= 0, skin)
        glove = sd_round_box(*xyz, *hand, 1.54, 1.55, 1.55, 0.73)
        color = shade(glove, _GREY)
        stud = (np.abs(rig.X - hand[0]) < 0.52) & (np.abs(rig.Z - hand[2]) < 0.5)
        rig.col = put(rig.col, glove <= 0, put(color, stud, P["TAN_MID"]))


def _head(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    a = np.abs(x)
    # A chamfer across the cheek carries one eye continuously into profile.
    skull = sd_round_box(x, y, z, 0, 0, 19.25, 4.98, 5.69, 5.2, 2.65)
    cheek = -y - 5.68 + np.maximum(0, a - 0.44) * 0.99 + np.maximum(0, 16.4 - z) * 0.46
    nape = y - x - 8.29
    face = np.maximum(np.maximum(skull, cheek), nape)
    nose = sd_ellipsoid(x, y, z, 0, -5.44, 17.26, 0.6, 0.73, 0.77)
    face = smin(face, nose, 0.2)
    color = shade(face, _TAN, light=(0, -0.93, 0.37), t=(0.99, 0.76, 0.07))
    front = (y < -3.34) & (a > 0.5) & (a < 2.56)
    brow = 19.18 + 0.07 * (a - 1)
    color = put(color, front & (z > brow) & (z < brow + 0.73), P["HAIR_BASE"])
    if p.eyes == "hurt":
        lid = 18.16 - 0.32 * (a - 1.4)
        color = put(color, front & (np.abs(z - lid) < 0.38), P["EYE_BROW"])
    elif p.eyes == "open":
        eye = front & (z < brow) & (z > 17.25)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, eye & (a < 1.54) & (z > 18.18), P["EYE_PUPIL"])
    else:
        color = put(color, front & (np.abs(z - 18.3) < 0.3), P["BLINK_LASH"])
    color = put(color, (y < -4) & (a < 1.46) & (np.abs(z - 16.4) < 0.3), P["CHESTNUT_DEEP"])
    rig.col = put(rig.col, face <= 0, color)
    # The right ear lies flat under the tube, and the nape clears its flared end.
    ear = sd_ellipsoid(a, y, z, 4.88, -0.55, 18.2, np.where(x < 0, 0.33, 1.04), 1.26, 1.38)
    hollow = ((y + 0.58)**2 + (z - 18.1)**2) < 0.48
    rig.col = put(rig.col, ear <= 0, np.where(hollow, P["TAN_MID"], P["SKIN_W_MID"]))
    hair = sd_round_box(x, y, z, 0, 1.65, 18.72, 5.12, 4.24, 4.4, 2.24)
    hair = np.maximum(hair, nape)
    fringe = (y > 0.4) | ((z > 19.55 + 0.13 * y) & (y > -1.73))
    locks = ((hair <= 0) | ((face <= 0) & (y > 2))) & fringe
    rig.col = put(rig.col, locks, shade(hair, RAMPS["hair_blk"], t=(0.93, 0.47, -0.42)))
    beard = sd_capsule(x, y, z, 0, -4.1, 15.3, 0, -3.58, 13.5, 1.43, 0.36)
    rig.col = put(rig.col, beard <= 0, P["HAIR_BASE"])


def _bandana(rig, p, cloth):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    glint, high, mid, low, dark = cloth
    hem = 21.38 - 0.24 * x + 0.13 * np.maximum(0, -y - 2)
    crown = sd_ellipsoid(x, y, z, 0, 0, 20.91, 6.1, 6.35, 5.89)
    fold = sd_ellipsoid(x, y, z - hem, 0, 0, 0.91, 6.27, 6.33, 1.84)
    cap = np.minimum(crown, fold)
    color = np.where(z > 22.7, mid, low)
    color = put(color, (z > 24.62 + 0.4 * np.cos(x * 1.34)) & (np.abs(y) > 1.25), high)
    color = put(color, ((np.abs(x) - 2.14)**2 + (z - 25.4)**2 < 0.87) & (np.abs(y) > 2), glint)
    color = put(color, (z < hem + 1.84) & (z > hem + 0.63), mid)
    color = put(color, (z < hem + 0.59) | (np.abs(z - hem - 2) < 0.32), dark)
    rig.col = put(rig.col, ((cap <= 0) | (rig.col != 0)) & (z > hem), color)
    knot = sd_ellipsoid(x, y, z, 4.92, 3.48, 19.64, 1.88, 1.75, 1.7)
    u = y - p.tail * np.clip((20 - z) / 5, 0, 1)
    tail = sd_capsule(x, u, z, 5.28, 3.91, 19.7, 6.47, 5.01, 12.78, 1.44, 0.57)
    cloth_d = np.minimum(knot, tail)
    rig.col = put(rig.col, cloth_d <= 0, shade(cloth_d, (high, mid, low, dark), light=(0.68, 0.7, 0.2)))


def _launcher(rig, p, gun):
    x, y, z = rig.X - gun[0], rig.Y - gun[1], rig.Z - gun[2]
    length = np.hypot(1, p.tilt)
    u, h = (y - p.tilt * z) / length, (z + p.tilt * y) / length
    r = np.hypot(x, h)
    shell = np.where(h > 0.8, P["NG_4"], P["NG_6"])
    shell = put(shell, (np.abs(h - 0.82) < 0.28), P["NG_3"])
    shell = put(shell, np.abs(u - 2.7) < 0.55, P["STEEL_SH"])
    shell = put(shell, (u < -2.6) & (u > -6), np.where(h > 0, P["PIC_SH"], P["PIC_DEEP"]))
    rig.col = put(rig.col, (r < 1.78) & (u > -8) & (u < 6), shell)
    for front in (False, True):
        depth = 9.5 + u if front else 7 - u
        collar = 3.24 if front else 2.26
        rim = (r < 3.12) & (depth >= 0) & (depth < collar)
        metal = np.where(h > 0, P["BOAR_GREY"], P["NG_4"])
        metal = put(metal, (depth > collar - 0.6) | (r > 2.8), P["NG_5"])
        if front:
            band = (np.minimum(np.abs(x), np.abs(h)) < 0.53) & (depth < 1.1)
            band |= (np.abs(h) > 1.17) & (np.abs(h) < 1.94) & (depth < 2.65) & (depth > 0.55)
            metal = put(metal, band, P["GEM_BLUE"])
            metal = put(metal, r < 1.89, P["DARK_SH"])
            metal = put(metal, r < 1.47, P["HAIR_BASE"])
            if p.flash:
                metal = put(metal, r < 1.67, P["FIRE_MID"])
                metal = put(metal, r < 0.98, P["MF_ORANGE"])
            if p.flash == 2:
                metal = put(metal, r < 2.07, P["MF_ORANGE"])
                metal = put(metal, r < 1.48, P["KI_GOLD"])
                metal = put(metal, r < 0.92, P["KI_CORE"])
        else:
            metal = put(metal, (r < 2.4) & (depth < 1.6), P["WHITE_HI"])
            metal = put(metal, (r < 1.2) & (depth < 1.6), P["NG_4"])
        rig.col = put(rig.col, rim & ((r > 1.68) | (depth > 0.5)), metal)


def _smoke(rig, p, gun):
    end = 5.85 if p.exhaust else -8.55
    x, y, z = gun
    base = z - end * p.tilt + (2.29 if p.exhaust else 2.83)
    tip = (27.8, 32.2) if p.exhaust else (31.2, 34.35)
    height = tip[p.smoke - 1] - base
    t = np.clip((rig.Z - base) / height, 0, 1)
    phase = t * (4 if p.smoke == 1 else 8)
    curl = np.sin(phase)
    dx = rig.X - x - (0.84 * curl + 1.96 if p.exhaust else 1.14 * curl)
    dy = rig.Y - y - end - 0.87 * np.sin(phase + 0.47)
    wisp = (np.hypot(dx, dy) < 0.62 - t * 0.16) & (rig.Z >= base) & (rig.Z < base + height)
    rig.col = put(rig.col, wisp & (rig.col == 0), np.where(dx < 0, P["NG_1"], P["SMOKE_MID"]))


def _ticks(rig, p):
    for i, (offset, h, dx, dz) in enumerate(((6.4, 24.7, 1.65, 0), (5.17, 26, 1.24, 1.24), (3.4, 27, 0, 1.65))):
        if p.profile:
            xyz = -rig.Y, rig.X, rig.Z
            offset += 0.6
        else:
            xyz = rig.X, rig.Y, rig.Z
            offset += 1.15
        a = offset, 0, h + (2.15 if p.ticks == 1 else 1.6) - p.drop
        b = offset + dx, 0, a[2] + dz
        if p.ticks == 2:
            a = b = (b[0] + 0.65, 0, b[2] + i * 0.73)
        tick = sd_capsule(*xyz, *a, *b, 0.49 if p.ticks == 1 else 0.57)
        rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    p = POSES[pose_name]
    rig = _rig(p)
    gun = rig.world_of_torso((-6, p.kick, 17.78))
    _legs(rig, p)
    _vest(rig)
    _arms(rig, p, gun)
    _head(rig, p)
    _bandana(rig, p, _CLOTH[char_name])
    _launcher(rig, p, gun)
    if p.smoke:
        _smoke(rig, p, gun)
    if p.ticks:
        _ticks(rig, p)
    return rig.finish().astype(np.uint8, copy=False)
