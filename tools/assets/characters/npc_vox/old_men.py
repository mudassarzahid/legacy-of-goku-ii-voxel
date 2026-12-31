"""Old townsmen with canes (CharacterDefs 99 and 100, one drawing in two colours).

Pixels, facing -Y, his left at +X. The cane never leaves his right hand.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

_WOOL = {  # lit, plain, rib
    "old_man_blue": ramp("GEM_BLUE", "AZURE_SH", "CB_DEEP"),
    "old_man_red": ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH"),
}
_SKIN = ramp("CREAM", "TAN_HI", "OCHRE_MID", "HAT_DEEP")
_SLACKS = ramp("BOAR_GREY", "NG_3", "NG_3", "NG_5")
_WOOD = ramp("BOAR_DUN", "BOAR_DUN", "BOAR_DUN", "BROWN_SH")
_SOFT = (0.0, -0.4, 0.92)  # no side component, so both halves shade alike


@dataclass(frozen=True)
class Pose:
    turn: tuple = (9, 0, 0)
    look: tuple = (0, 0, 0)
    lift: float = 0
    shift: float = 0
    # Elbow and fist, right then left. The cane runs from the right fist to `tip`.
    right: tuple = ((-5.0, -0.5, 10.1), (-2.9, -5.6, 8.7))
    left: tuple = ((5.0, -0.7, 9.8), (0.1, -5.0, 7.3))
    tip: tuple = (1.9, -3.9, 0.7)
    feet: tuple = ((-2.6, 0.2, 2.0), (2.6, 0.2, 2.0))
    blink: bool = False
    sway: tuple = (0, 0)  # how far the whisker ends trail the head


def _walk(lead, beat):
    """One of four beats; `lead` is the side (-1 right, 1 left) of the foot that lands with the cane."""
    step = lead if beat < 2 else -lead
    cane = (
        ((-5.1, -1.6, 10.6), (-5.3, -4.9, 10.0), (-5.5, -5.7, 0.7)),
        ((-5.1, -1.3, 10.6), (-5.3, -4.0, 9.7), (-5.5, -2.7, 0.7)),
        ((-5.1, 0.7, 10.2), (-5.6, -1.4, 8.1), (-5.6, 4.0, 0.9)),
        ((-5.1, 0.4, 10.4), (-5.5, -2.5, 8.5), (-5.8, 4.9, 2.9)),
    )[beat]
    left = (
        ((5.1, 1.7, 10.3), (5.7, 2.1, 7.3)),
        ((5.1, 0.9, 10.2), (5.9, 0.4, 7.5)),
        ((5.1, -0.2, 9.9), (5.5, -2.1, 7.5)),
        ((5.1, 0.4, 10.1), (5.9, -0.4, 7.5)),
    )[beat]
    if beat % 2:
        planted, swung = (step * 2.3, -0.1, 2.0), (-step * 2.4, 1.0, 3.0)
        return Pose(turn=(8, 0, 1.6 * step), look=(1, 0, -step), lift=0.55, shift=0.45 * step,
                    right=cane[:2], left=left, tip=cane[2], sway=(-0.3 * step, 1.3),
                    feet=(planted, swung) if step < 0 else (swung, planted))
    feet = tuple((s * 2.4, -2.5 if s == step else 2.5, 2.0 if s == step else 2.4) for s in (-1, 1))
    return Pose(turn=(11, 4 if beat else -4, -step), look=(-2, 0, step), lift=-0.15, right=cane[:2], left=left,
                tip=cane[2], feet=feet, sway=(0.4 * step, 0.7))


_IDLE = Pose()
POSES = {
    "idle_0": _IDLE,
    "idle_1": replace(_IDLE, blink=True, look=(2.2, 0, 0), turn=(10, 0, 0), sway=(0, 0.4)),
    **{f"walk_{i}": _walk(1, i) for i in range(4)},
    **{f"walk_{i + 4}": _walk(-1, i) for i in range(4)},
}
_LEFT = tuple(f"walk_{i}" for i in range(4))
_RIGHT = tuple(f"walk_{i}" for i in range(4, 8))
ANIMATIONS = {0: ("idle_0", "idle_1")}
# Facing south and east the drawing lands the cane with the foot on its own side,
# facing north and west with the opposite foot.
DIRECTIONS = {1: (_RIGHT, _LEFT, _LEFT, _RIGHT)}


def _rig(p):
    rig = Rig(_default_pose(torso_offset=(p.shift, 0.9, p.lift), torso_rot=p.turn, head_rot=p.look,
                            head_offset=(0, -0.5, 0.35), grid_pad=(52, 56, 68)))
    rig.arms = [(rig.world_of_torso((side * 3.7, 0.2, 12.7)), *arm)
                for side, arm in ((-1, p.right), (1, p.left))]
    return rig


def _legs(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, ankle in zip((-1, 1), p.feet, strict=True):
        hip = rig.world_of_torso((side * 2.1, 0.2, 7.6))
        raised = ankle[2] - 2.0
        heel = np.add(ankle, (0, 1.0, -0.75 + 0.5 * raised))
        toe = np.add(ankle, (side * 0.5, -2.2, -0.8 - 0.4 * raised))
        shoe = smin(sd_capsule(*xyz, *heel, *toe, 1.55, 1.6),
                    sd_ellipsoid(*xyz, ankle[0], ankle[1], ankle[2] - 0.2, 1.8, 1.9, 1.2), 0.4)
        shoe = np.maximum(shoe, -rig.Z)
        color = shade(shoe, _WOOD, light=_SOFT, t=(0.6, -0.2, -0.55))
        color = put(color, rig.Z < 0.5 + max(0, raised - 0.5), P["BROWN_SH"])
        col = put(col, shoe <= 0, color)

        knee = 0.5 * np.add(hip, ankle) + (side * 0.2, -0.7 - 0.5 * raised, 0)
        d = smin(sd_capsule(*xyz, *hip, *knee, 2.35, 2.0), sd_capsule(*xyz, *knee, *ankle, 2.0, 1.95), 0.5)
        d = np.maximum(d, ankle[2] - 0.1 - rig.Z)
        color = shade(d, _SLACKS, light=(0, 0, 1), t=(0.1, -0.5, -0.9))
        # The drawing keeps the inside of each leg and the turn-ups dark, with a lit knee.
        inner = (rig.X - knee[0]) * side
        color = put(color, (inner < -1.35) | (rig.Z < ankle[2] + 0.5), P["NG_5"])
        fold = np.abs(rig.Z - knee[2] - 0.5 * inner + 0.9) < 0.3
        color = put(color, fold & (np.abs(inner - 0.3) < 1.2), P["NG_5"])
        col = put(col, d <= 0, color)
    rig.col = col


def _jumper(rig, wool):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    lit, plain, rib = wool
    body = sd_round_box(x, y, z, 0, 0, 10.2, 4.5, 2.9, 3.9, 1.7)
    hump = sd_ellipsoid(x, y, z, 0, 1.3, 12.2, 4.3, 2.6, 2.9)
    belly = sd_ellipsoid(x, y, z, 0, -0.9, 9.4, 4.1, 2.6, 2.6)
    d = smin(smin(body, hump, 0.8), belly, 0.6)
    color = shade(d, (lit, plain, plain, rib), light=(0, 0, 1), t=(0.9, 0, -0.6))
    # Pulled wool: a lit fold over each shoulder blade, slanting in to the spine.
    blade = np.abs(ax - 2.5 - 0.4 * (z - 11)) < 0.45 + 0.25 * (z - 9.4)
    color = put(color, (y > 1) & blade & (z > 9.4) & (z < 12.9), lit)
    front = y < -1
    color = put(color, front & (np.abs(ax - 1.8 - 0.4 * (z - 9.7)) < 0.8) & (np.abs(z - 9.7) < 0.6), lit)
    color = put(color, z > 13.3, rib)
    # Ribbed hem: two dark courses with a row of stitches between.
    around = np.where(ax < 3.4, x, y)
    color = put(color, z < 8.6, rib)
    color = put(color, (np.abs(z - 7.65) < 0.45) & (np.mod(around + 0.5, 2.0) < 1.0), plain)
    rig.col = put(rig.col, d <= 0, color)
    neck = sd_capsule(*(rig.X, rig.Y, rig.Z), *rig.world_of_torso((0, 0, 13)), *np.add(rig.head_pivot, (0, 0.6, 1.4)),
                      2.7, 2.6)
    rig.col = put(rig.col, (neck <= 0) & (rig.col == 0), P["HAT_DEEP"])


def _arms(rig, wool):
    xyz = rig.X, rig.Y, rig.Z
    lit, plain, rib = wool
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        cuff = np.add(elbow, 0.68 * np.subtract(hand, elbow))
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.6, 1.5)
        fore = sd_capsule(*xyz, *elbow, *cuff, 1.5, 1.45)
        t = Rig.along(*xyz, elbow, cuff)
        d = np.maximum(smin(upper, fore, 0.4), 2 * (t - 1.12))
        color = shade(d, (lit, plain, plain, rib), light=(0, -0.2, 0.97), t=(0.72, 0, -0.5))
        color = put(color, (t > 0.74) & (fore < 0.3), rib)
        fist = smin(sd_round_box(*xyz, *hand, 1.5, 1.45, 1.4, 0.9),
                    sd_ellipsoid(*xyz, hand[0] - 0.9 * side, hand[1] - 0.6, hand[2] + 0.7, 0.75, 0.8, 0.7), 0.25)
        skin = shade(fist, _SKIN, light=_SOFT, t=(0.55, 0.05, -0.45))
        # Knuckle lines across the front of the fist.
        lines = (np.abs(np.mod(rig.Z - hand[2] + 0.25, 1.0) - 0.5) < 0.2) & (rig.Y < hand[1] - 0.9)
        skin = put(skin, lines & (np.abs(rig.X - hand[0]) < 1.1), P["OCHRE_MID"])
        col = put(col, d <= 0, color)
        col = put(col, fist <= 0, skin)
    rig.col = col


def _cane(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    top = np.array(rig.arms[0][2])
    d = sd_capsule(*xyz, *top, *p.tip, 1.1, 0.75)
    t = Rig.along(*xyz, top, p.tip)
    color = shade(d, _WOOD, light=_SOFT, t=(0.6, 0, -0.75))
    # A polished streak runs down the shaft wherever it catches the light.
    u, v = (axis - top[i] - t * (p.tip[i] - top[i]) for i, axis in enumerate(xyz[:2]))
    streak = np.where(np.abs(u) < 0.6, np.abs(u + 0.25), np.abs(v + 0.25)) < 0.25
    color = put(color, streak & (t > 0.38) & (t < 0.78), P["CHESTNUT_HI"])
    color = put(color, t > 0.94, P["BROWN_SH"])
    rig.col = put(rig.col, (d <= 0) & (rig.col == 0), color)


def _head(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.1, 20.7, 5.5, 5.5, 5.2)
    face = sd_round_box(x, y, z, 0, -0.9, 17.6, 4.9, 4.4, 2.7, 2.3)
    d = smin(skull, face, 0.9)
    # The cheeks slope back from the nose, so front and profile show the same eye.
    plane = np.interp(ax, (0.5, 1.5, 2.5, 4.4, 5.5), (-5.3, -4.25, -3.4, -1.7, 0.5))
    socket = 1.6 * np.clip((z - 19.2) / 1.6, 0, 1)
    solid = (d <= 0) & ((y >= plane - socket) | (y > 0))
    color = shade(d, _SKIN, light=(0, -0.1, 0.99), t=(0.66, 0.0, -0.6))
    color = put(color, (z > 16) & (z < 20.5) & (y < plane + 0.9), _SKIN[1])
    color = put(color, (z < 15.6) & (y > -3.4), P["HAT_DEEP"])
    # Heights as the camera sees them: from above, whatever recedes also climbs.
    level = z + 0.5 * (plane + 4.45)
    near = (y < plane + 0.9) & (y < 0)
    color = put(color, near & (ax > 1.5) & (ax < 3.2) & (np.abs(level - 16.3) < 0.5), _SKIN[0])
    # Upright eyes hard against the nose.
    if p.blink:
        color = put(color, near & (ax > 0.5) & (ax < 2.9) & (np.abs(level - 17.3) < 0.3), P["HAT_DEEP"])
    else:
        eye = near & (ax > 0.5) & (ax < 2.5) & (level > 16.8) & (level < 19)
        color = put(color, eye, np.where(level > 18, P["NG_2"], P["EYE_WHITE"]))
        color = put(color, eye & (ax < 1.5), P["EYE_PUPIL"])
        color = put(color, eye & (ax > 1) & (ax < 1.5) & (np.abs(level - 18.1) < 0.3), P["NG_5"])
    col = put(rig.col, solid, color)

    ear = sd_ellipsoid(ax, y, z, 5.35, 1.5, 17.5, 1.15, 1.4, 1.7)
    color = shade(ear, _SKIN, light=_SOFT, t=(0.45, -0.1, -0.6))
    color = put(color, (np.hypot(y - 1.3, z - 17.4) < 0.65) & (ax > 5.8), P["OCHRE_MID"])
    col = put(col, ear <= 0, color)

    bridge = sd_capsule(x, y, z, 0, -5.0, 19, 0, -6.1, 17.2, 0.6, 0.85)
    bulb = sd_ellipsoid(x, y, z, 0, -6.25, 16.8, 1.15, 1.15, 1.1)
    nose = smin(bridge, bulb, 0.4)
    color = shade(nose, _SKIN, light=_SOFT, t=(0.6, -0.1, -0.5))
    rig.col = put(col, nose <= 0, color)


def _hair(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    col = rig.col
    turn = np.degrees(np.abs(np.arctan2(x, -y)))
    # The fringe rises in front of the ear, passes over it and sags to the nape.
    top = np.interp(turn, (60, 78, 100, 130, 180), (20.6, 21.6, 21.2, 20.4, 19.8))
    low = np.interp(turn, (70, 79, 88, 95, 120, 135, 180), (19.4, 17.5, 17.8, 19.4, 18.6, 18.0, 17.6))
    shell = smin(sd_ellipsoid(x, y, z, 0, 0.2, 20.2, 5.75, 5.85, 5.6),
                 sd_ellipsoid(x, y, z, 0, 1.6, 17.8, 5.3, 4.55, 3.0), 0.5)
    tufts = 0.22 * np.sin(np.radians(turn) * 13) + 0.12
    mask = (shell + tufts * (z < 19.5) <= 0) & (z < top + 0.3 * np.sin(np.radians(turn) * 9)) & (z > low)
    mask &= turn > 74 - 1.5 * (z - 19)
    color = np.where(z > top - 0.9, P["BOAR_GREY"], P["NG_3"])
    # Hairs hang down the sideburns and run back along the band.
    strand = np.sin(np.radians(turn) * np.where(turn < 94, 26, 9) + np.where(turn < 94, 0.3, 3.2) * z)
    color = put(color, strand > 0.82, P["NG_4"])
    color = put(color, (z < low + 0.75) & (turn > 92), P["NG_5"])
    col = put(col, mask & (col != P["HAT_DEEP"]) | (mask & (y > 1)), color)
    for side in (-1, 1):
        # One lock kicks out behind each ear.
        wisp = sd_bezier_spike(side * x, y, z, (2.9, 4.4, 19.2), (3.0, 5.2, 18.6), (2.9, 5.9, 18.2), 1.0, 0.85, 0.5,
                               steps=8)
        col = put(col, wisp <= 0, np.where(z > 18.6, P["NG_3"], P["NG_5"]))
        # Kindly brows, high by the nose and drooping to the temple.
        brow = sd_bezier_spike(side * x, y, z, (0.95, -5.2, 20.5), (2.1, -4.8, 20.5), (3.5, -3.1, 18.4), 0.55, 0.75, 0.4,
                               steps=10)
        col = put(col, brow <= 0, np.where((z > 20.4) & (ax > 1.2) & (ax < 2.6), P["NG_4"], P["NG_5"]))

    # One combed-forward lock lies along the bald crown and curls off the brow.
    lock = sd_bezier_spike(x * np.interp(y, (-6.5, -2), (0.8, 0.5)), y, z, (0, 1.4, 26.3), (0, -4.2, 27.0), (0, -6.5, 24.0), 0.75, 0.95, 0.45, steps=14)
    color = np.where(z > 25.9 - 0.12 * (y + 2)**2 * (y < -2), P["NG_1"], P["NG_3"])
    color = put(color, np.abs(ax - 0.8) < 0.26, P["NG_3"])
    color = put(color, shade(lock, (1, 2, 3, 4), light=(0, 0, 1)) == 4, P["NG_5"])
    rig.col = put(col, lock <= 0, color)


def _whiskers(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    col = rig.col
    sx, sy = p.sway
    for side in (-1, 1):
        u = side * x
        # Each half sweeps from under the nose out over the chest, leaving the wool showing between.
        end = 3.5 + side * sx, -3.2 + sy, 10.6
        d = sd_bezier_spike(u, y, z, (0.6, -5.5, 15.6), (2.1, -6.3, 13.7), end, 0.95, 1.75, 0.9, steps=14)
        t = np.clip((15.8 - z) / 5, 0, 1)
        core = u - (0.8 + 2.6 * t**0.9 + side * sx * t)
        color = np.where(core < 0.1, P["BOAR_GREY"], P["NG_3"])
        color = put(color, (np.abs(core - 0.1) < 0.24) & (z < 14.2), P["NG_4"])
        color = put(color, (np.abs(core) > 1.15) | (z < 11.0), P["NG_5"])
        color = put(color, z > 15.9, P["NG_5"])
        col = put(col, d <= 0, color)
    beard = sd_ellipsoid(x, y, z, 0, -3.9, 15.0, 3.6, 2.0, 1.5)
    rig.col = put(col, (beard <= 0) & (z < 15.4) & ((col == 0) | (col == P["HAT_DEEP"]) | (col == P["OCHRE_MID"])),
                  P["NG_5"])


def build(char_name, pose_name):
    p = POSES[pose_name]
    wool = _WOOL[char_name]
    rig = _rig(p)
    _legs(rig, p)
    _jumper(rig, wool)
    _head(rig, p)
    _hair(rig, p)
    _whiskers(rig, p)
    _arms(rig, wool)
    _cane(rig, p)
    return rig.finish()
