"""Townswoman in teal, CharacterDef 154. Joints in GBA pixels, facing -Y, her left at +X."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

_LIGHT = (0.0, -0.5, 0.87)  # no side component, so both halves shade alike
SKIN = ramp("SKIN_HI", "SKIN_MID", "SKIN_MID", "SKIN_MID")
CLOTH = ramp("DOME_MID", "DOME_MID", "DOME_SH", "DOME_SH")
GLINT, LOCK, STRAND, EDGE = ramp("TAN_HI", "TAN_MID", "BROWN_MID", "BLINK_LASH")
PART = 1.0  # the parting runs over the crown left of centre

# Where the hair catches the light, off the sheet: across, height, half sizes.
_GLINTS_FRONT = ((-4.2, 8.6, 0.5, 0.5), (-5, 7.6, 0.5, 1), (-1.6, 8.7, 0.9, 0.5), (-2, 7.7, 0.5, 0.6),
                 (-2.9, 6.8, 0.5, 0.6), (4.3, 6.9, 0.5, 0.6))
_GLINTS_BACK = ((4.1, 9.3, 0.5, 0.5), (3.6, 8.4, 0.9, 0.5), (2.6, 7.4, 1, 0.5), (3, 6.5, 0.5, 0.5),
                (-3, 9.3, 0.5, 0.5), (-1, 8.4, 0.5, 0.5), (-3.5, 8.4, 1, 0.5), (-1.9, 7.4, 1.5, 0.5), (-1.5, 6.5, 1, 0.5))
_GLINTS_SIDE = ((-0.7, 8.5, 0.9, 0.5), (-1.2, 7.6, 0.5, 0.5), (2.9, 8, 0.5, 1), (4.9, 7.5, 0.5, 0.5))


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    blink: bool = False
    shift: float = 0
    drop: float = 0
    lead: int = 0  # the side whose foot is ahead, or planted while the other passes
    passing: bool = False
    sway: float = 0  # sideways swing of the hair ends
    trail: float = 0  # and how far they hang back
    spread: float = 0  # arms held wider, to show past the hair from behind


def _stride(lead, half, spread=0):
    # The hair answers the half of the cycle, not the foot: out to her left and
    # close in on the first step, to her right and streaming on the second.
    return Pose(lead=lead, drop=1, shift=0.2 * lead, turn=(3, 7 * lead, 1.5 * lead),
                sway=0.9 * half, trail=-0.5 if half > 0 else 0.8, spread=spread)


def _pass(lead, half):
    return Pose(lead=lead, passing=True, shift=0.4 * lead, turn=(1, -2 * lead, lead), sway=0.35 * half, trail=0.15)


POSES = {
    "idle_0": Pose(),
    # The head stays level, as drawn: shoulders, hem and hair turn a little under it.
    "idle_1": Pose(blink=True, turn=(0, 7, 0), sway=0.6),
    "walk_0": _stride(1, 1),
    "walk_1": _pass(1, 1),
    "walk_2": _stride(-1, -1),
    "walk_3": _pass(-1, -1),
    "walk_4": _stride(-1, 1, 1.3),
    "walk_5": _stride(1, -1, 1.3),
}
ANIMATIONS = {0: ("idle_0", "idle_1")}
# Facing north and east she starts on the other foot, with the same swing of the hair.
_NEAR = tuple(f"walk_{i}" for i in (0, 1, 2, 3))
_FAR = tuple(f"walk_{i}" for i in (4, 3, 5, 1))
DIRECTIONS = {1: (_NEAR, _FAR, _NEAR, _FAR)}


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0, 1 - p.drop), torso_rot=p.turn, grid_pad=(48, 48, 66))
    rig = Rig(data)
    # Chin at zero. The head stays on the voxel grid, or a small lean would tear the eyes.
    pivot = (round(p.shift * 2) / 2, 0, 15.6 - p.drop)
    rig.Hx, rig.Hy, rig.Hz = rig.X - pivot[0], rig.Y - pivot[1], rig.Z - pivot[2]
    for i, s in enumerate((-1, 1)):
        phase = p.lead * s
        lift = 1.5 if p.passing and phase < 0 else 0
        if p.passing:
            stride = 1.5 if phase < 0 else -0.2
        else:
            stride = -3.1 * phase if p.lead else -0.35 * s
        heel = 0.7 if phase < 0 and not p.passing else 0
        hip = rig.world_of_torso((1.4 * s, 0, 6.6))
        ankle = (1.6 * s + p.shift * 0.5, stride + 0.3, 1.3 + lift + heel)
        knee = (1.55 * s + p.shift * 0.7, 0.5 * stride - 0.35 - 0.5 * lift, 4.4 + 0.4 * lift - 0.3 * p.drop)
        rig.legs[i] = hip, knee, ankle, (0.6 * s, -1.6, -0.45 - heel), not lift
        swing = 0 if p.passing else phase
        shoulder = rig.world_of_torso((3.3 * s, 0.5, 12.3))
        elbow = rig.world_of_torso(((5.2 + 0.7 * p.spread) * s, 0.9 + 1.0 * swing, 9.9))
        hand = rig.world_of_torso(((6.5 - 0.9 * abs(swing) + p.spread) * s, 0.1 + 2.7 * swing, 7.5 + 0.3 * swing))
        rig.arms[i] = shoulder, elbow, hand
    return rig


def _limb(rig, d, extra=None):
    color = shade(d, SKIN, t=(0.94, 0, -0.5), light=(0, -0.97, 0.25))
    if extra is not None:
        color = put(color, *extra)
    rig.col = put(rig.col, d <= 0, color)


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    for hip, knee, ankle, toe, _ in rig.legs:
        leg = smin(sd_capsule(*xyz, *hip, *knee, 1.35, 1.15), sd_capsule(*xyz, *knee, *ankle, 1.15, 0.95), 0.2)
        tip = np.add(ankle, toe)
        back = np.add(ankle, (0, 0.4, -0.35))
        foot = sd_capsule(*xyz, *back, *tip, 0.9, 0.95)
        d = np.maximum(smin(leg, foot, 0.35), -rig.Z)
        _limb(rig, d, ((rig.Z < tip[2] - 0.35) & (rig.Y < ankle[1]), P["SKIN_SHADE"]))


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        arm = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.15, 1.0), sd_capsule(*xyz, *elbow, *hand, 1.0, 0.85), 0.3)
        palm = sd_round_box(*xyz, *hand, 0.95, 1.05, 1.25, 0.7)
        thumb = sd_ellipsoid(*xyz, hand[0] - s * 0.8, hand[1] - 0.6, hand[2] + 0.35, 0.5, 0.6, 0.65)
        _limb(rig, smin(arm, smin(palm, thumb, 0.2), 0.25))


def _dress(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    neck = sd_capsule(x, y, z, 0, 0.2, 11.5, 0, 0.2, 15, 1.6)
    rig.col = put(rig.col, neck <= 0, np.where(z > 12.8, P["SKIN_SHADE"], P["SKIN_MID"]))

    # The skirt flares to a dark hem, with soft folds that open at the bottom.
    t = np.clip((9.3 - z) / 4.3, 0, 1)
    turn = np.arctan2(x, -y)
    fold = np.cos(7 * turn)
    bell = np.hypot(x / (2.55 + 1.15 * t), y / (2.1 + 0.9 * t)) - 1
    skirt = np.maximum(bell * 2.7 - 0.12 * fold * t, np.maximum(z - 10, 5 - z))
    color = np.where((fold > 0.35) & (z < 8.4) & (z > 6), P["DOME_MID"], P["DOME_SH"])
    color = put(color, z < 6, P["GREEN_SH"])
    rig.col = put(rig.col, skirt <= 0, color)

    # A wide draped collar over the shoulders, gathered into the belt.
    wide = np.interp(z, (9.6, 10.4, 11.4, 12.6, 13.4), (2.6, 3.5, 4.7, 5.2, 4.4))
    deep = np.interp(z, (9.6, 11, 12.6, 13.4), (2.1, 2.6, 2.7, 2.2))
    drape = np.maximum((np.hypot(x / wide, y / deep) - 1) * 2.8, np.maximum(z - 13.6, 9.6 - z))
    cut = (y < 0) & (z > 11.7 + 0.8 * ax)
    drape = np.where(cut, np.maximum(drape, 0.1), drape)
    # Folds hang in a V from both shoulders and catch the light.
    hang = z - 0.62 * ax
    color = shade(drape, CLOTH, light=_LIGHT, t=(0.9, 0.0, -0.6))
    light = (np.abs(hang - 9.4) < 0.7) & (ax > 0.4) & (ax < 3.6) | (np.abs(hang - 11.2) < 0.4) & (np.abs(ax - 2.6) < 0.6)
    color = put(color, light, P["TURQ_MID"])
    color = put(color, (np.abs(hang - 10.5) < 0.35) & (ax < 3.4) | (z < 10.6) & (ax > 2.6), P["DOME_SH"])
    rig.col = put(rig.col, drape <= 0, color)

    belt = np.maximum((np.hypot(x / 2.85, y / 2.4) - 1) * 2.6, np.abs(z - 9.5) - 0.55)
    color = np.where((ax < 1.6) | (np.abs(y) < 0.8), P["DINO_RED_MID"], P["SKIN_DEEP"])
    rig.col = put(rig.col, belt <= 0, color)


def _face(rig, p):
    a, d, h = np.abs(rig.Hx), -rig.Hy, rig.Hz
    # The cheek is bevelled, so one eye bends round it: pupil in front, white beside.
    plane = np.interp(a, (0, 0.5, 1.5, 2.5, 3.5, 4.6), (4.6, 4.5, 3.9, 3.0, 1.7, 0.2))
    jaw = 0.2 * np.maximum(1.8 - h, 0) ** 2
    mask = (d <= plane - jaw) & (d > -4) & (a < 4.8 - 0.8 * jaw - 0.4 * np.maximum(h - 5, 0)) & (h > -0.1) & (h < 9)
    nose = sd_ellipsoid(a, d, h, 0, 4.6, 2.3, 0.6, 0.95, 0.6)
    ear = sd_ellipsoid(a, d, h, 5.1, -1.6, 2.7, 0.9, 0.8, 1.15)
    mask |= (nose <= 0) | (ear <= 0)
    color = np.where((h < 0.5) | (h > 8.5), P["SKIN_MID"], P["SKIN_HI"])
    color = put(color, (nose <= 0) & (h < 2.1), P["SKIN_MID"])
    color = put(color, (ear <= 0) & (h < 2.2), P["SKIN_MID"])
    # Seen from above, a line that recedes along the cheek climbs. Lower it by whole
    # voxels toward the temple, or the lids slope.
    level = h + np.select([a < 1.5, a < 2, a < 3], [0, 0.5, 1], 1.5)
    front = d > plane - 1.2
    span = front & (a >= 0.5) & (a < 2.5)
    if p.blink:
        lid = 2.5 - 0.5 * (a > 1.5)
        color = put(color, front & (a >= 0.5) & (a < 3) & (np.abs(level - lid) < 0.5), P["BLINK_LASH"])
    else:
        eye = span & (level >= 1.2) & (level < 4.2)
        color = put(color, eye, np.where(level > 3.2, P["NG_2"], P["EYE_WHITE"]))
        color = put(color, eye & (a < 1.5), P["EYE_PUPIL"])
    color = put(color, span & (level >= 4.2) & (level < 5.2), STRAND)
    # The sheet leaves the mouth out. A short soft line keeps her friendly.
    color = put(color, front & (a < 1) & (np.abs(h - 0.75) < 0.25), P["SKIN_SHADE"])
    rig.col = put(rig.col, mask, color)


def _hair(rig, p):
    h = rig.Hz
    # The length swings from the crown down, late against the head.
    fall = np.clip((7 - h) / 10, 0, 1.1) ** 1.3
    x, y = rig.Hx - p.sway * fall, rig.Hy - p.trail * fall
    ax = np.abs(x)
    turn = np.arctan2(x, y - 1)  # zero at the back
    strand = 0.6 * np.cos(9 * turn) + 0.4 * np.cos(17 * turn)

    dome = sd_ellipsoid(x, y, h, 0, 0.8, 6.2, 6.6, 6.5, 6.3)
    # A curtain to the lower back, fullest at the shoulders, its hem rounded in.
    spread = np.clip((8 - h) / 5, 0, 1)
    shell = (np.hypot(x / (6.5 + 0.95 * spread), (y - 1) / (6.2 + 0.9 * spread)) - 1) * 6.8 - 0.14 * strand * spread
    hem = -4.4 + 0.3 * strand + 0.4 * np.clip(6 - y, 0, 4)
    curtain = -smin(-np.maximum(shell, h - 7), h - hem, 2)
    # Its front edge falls behind the ears and draws back under the chin.
    curtain = -smin(-curtain, y - 2.1 - 0.12 * np.clip(2 - h, 0, 6), 0.8)
    d = smin(dome, curtain, 0.8)
    # The parting notches the crown from front to back.
    d = d + 1.1 * np.exp(-(((x - PART) / 0.55) ** 2)) * np.clip((h - 8.5) / 2, 0, 1)

    # Clear the face below the fringe, which opens to the forehead beside the parting.
    edge = 5.3 + 0.35 * np.cos(2.6 * x)
    edge = edge + 3.4 * np.clip(1.7 - np.abs(x - 1.5), 0, 1) + 1.6 * np.clip(1 - np.abs(x), 0, 1)
    d = np.maximum(d, np.where(y < 0.9, edge - h, -9))
    for root, tip, r0, r1 in (
        ((0.2, -3.2, 10.4), (-1.6, -5.4, 5.7), 1.5, 0.6),
        ((-1.6, -3.0, 10), (-3.7, -4.5, 5.2), 1.6, 0.6),
        ((2.6, -3.0, 10), (3.5, -4.4, 5.2), 1.4, 0.6),
        ((-4.2, -0.4, 8), (-4.5, -0.5, 1.4), 1.6, 0.4),
        ((4.2, -0.4, 8), (4.5, -0.5, 1.4), 1.6, 0.4),
        # Below the ears it closes in behind the jaw.
        ((-4.6, 0.1, 0.8), (-5.5, 3, 0.5), 0.8, 1),
        ((4.6, 0.1, 0.8), (5.5, 3, 0.5), 0.8, 1),
    ):
        d = smin(d, sd_capsule(x, y, h, *root, *tip, r0, r1), 0.25)

    wave = np.cos(9 * turn)
    line = np.cos(16 * turn)
    fan = np.cos(9 * np.arctan2(x - PART, y - 0.5))
    # Strands gather from the shoulders down, the hem darkest.
    color = np.where((h > 7.5) & (fan > 0.88) & (np.hypot(x - PART, y - 0.5) > 1.5), STRAND, LOCK)
    color = put(color, (h < 4 + 3 * wave) & (line > 0.1), STRAND)
    color = put(color, (h < -1.5 + 1.2 * wave) & (line > -0.7), STRAND)
    color = put(color, h < hem + 1, EDGE)
    # Outlined where it frames the neck, as in both the front and the side view.
    rim = (h < 5) & (h > hem + 1) & (y < 2.9 + 0.12 * np.clip(2 - h, 0, 6)) & (ax > 5)
    color = put(color, rim, np.where(ax > 6.6, EDGE, LOCK))
    bangs = y < 0.8
    color = put(color, bangs & (np.cos(12 * turn) > 0.6) & (h < 9.2 + wave), EDGE)
    color = put(color, bangs & (h < edge + 0.5) & (h > 3), EDGE)
    color = put(color, bangs & (h < 4.5), STRAND)
    # The renderer shades her back, so the glints there start lighter.
    views = (ax - 2.6, y, _GLINTS_SIDE, GLINT), (-y, x, _GLINTS_FRONT, GLINT), (y, x, _GLINTS_BACK, P["SKIN_W_HI"])
    for toward, across, spots, light in views:
        for u, v, w, tall in spots:
            color = put(color, (toward > 2.2) & (np.abs(across - u) < w) & (np.abs(h - v) < tall), light)
    color = put(color, (np.abs(x - PART) < 0.4) & (h > 7.5), np.where(h > 10, EDGE, STRAND))
    rig.col = put(rig.col, d <= 0, color)


def build(char_name, pose_name):
    assert char_name == "woman_teal"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _arms(rig)
    _dress(rig)
    _face(rig, p)
    _hair(rig, p)
    return rig.finish()
