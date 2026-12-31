"""Two alien guards in Frieza's armour: finned cyan (CharacterDefs 66, 68, 70), horned lime (67, 69, 71).

Lengths are GBA pixels, facing -Y, his left at +X. Heights follow the drawing:
soles at 0, boot tops 5, armour hem 10, pads 18, eyes 20, fin 30 and horn 31.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    cel_ramp_4,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    sdf_light_and_crease,
    smin,
)

_CYAN = ramp("TURQ_MID", "DOME_MID", "MINT_SH", "MINT_SH")
_BLACK = ramp("HAIR_MID", "HAIR_BASE", "HAIR_DEEP", "HAIR_DEEP")
_PLATE = ramp("WHITE_HI", "NG_2", "NG_3", "NG_3")
_GOLD = ramp("A16_HI", "A16_MID", "A16_SH", "A16_SH")
_ABOVE = (0, -0.25, 0.97)  # an even light keeps both halves of a head alike

_REST = (6.3, 0.4, 11.6), (5.9, -0.7, 7.5)


@dataclass(frozen=True)
class Pose:
    rise: float = 0
    back: float = 0
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    right: tuple = _REST  # elbow and hand in the torso's frame, X outward
    left: tuple = _REST
    lead: int = 0         # +1: his left foot is ahead, or bears his weight in passing
    passing: bool = False
    blink: bool = False
    chest: float = 0
    ticks: tuple = ()     # impact marks: how many, and which way the picture's left points


def _walk(lead, passing):
    if passing:
        return Pose(turn=(1, 3 * lead, lead), look=(0, -2 * lead, -lead), lead=lead, passing=True,
                    right=((6.1, 0.5 - 0.6 * lead, 11.9), (5.8, -0.6 - 1.2 * lead, 7.8)),
                    left=((6.1, 0.5 + 0.6 * lead, 11.9), (5.8, -0.6 + 1.2 * lead, 7.8)))
    ahead = (6.1, -1.5, 11.7), (5.3, -4.7, 8.7)
    behind = (6.2, 2.0, 12.0), (6.2, 2.9, 8.0)
    return Pose(rise=-1, turn=(3, 8 * lead, -1.5 * lead), look=(-2, -6 * lead, lead), lead=lead,
                right=ahead if lead > 0 else behind, left=behind if lead > 0 else ahead)


_STEPS = _walk(-1, False), _walk(-1, True), _walk(1, False), _walk(1, True)
_STRIDE = "walk_0", "walk_1", "walk_2", "walk_3"


def _recoil(legs, side, face):
    """Knocked back, then doubled up behind both fists. `legs` index the walk's steps."""
    high, low = ((6.6, -1.9, 12.6), (5.9, -5.0, 13.4)), ((6.6, -1.2, 11.8), (6.0, -5.2, 10.4))
    guard = (6.4, -2.0, 12.2), (2.7, -6.2, 17)
    arms = {"right": low, "left": high} if side > 0 else {"right": high, "left": low}
    jolt = Pose(rise=-1, back=0.6, turn=(-6, 5 * side, 0), look=(-5, -3 * side, 2 * side), blink=True, **arms)
    fold = Pose(rise=-1.5, back=0.9, turn=(9, 5 * side, 0), look=(4, -3 * side, 0), blink=True, right=guard, left=guard)
    settle = Pose(rise=-0.5, back=0.3, turn=(2, 4 * side, 0), look=(-2, -2 * side, 0), **arms)
    beats = (replace(jolt, ticks=(6, *face)), replace(fold, ticks=(3, *face)),
             replace(fold, rise=-1.1, look=(7, 0, 0)), settle)
    return [replace(beat, lead=_STEPS[n].lead, passing=_STEPS[n].passing) for beat, n in zip(beats, legs, strict=True)]


# The guards stand to attention. Besides the blink only the chest fills and the fists tighten.
_BREATH = (6.2, 0.2, 12.1), (5.8, -1.2, 8.3)
_COMMON = {"idle_0": Pose(), "idle_1": Pose(blink=True, chest=0.35, right=_BREATH, left=_BREATH),
           **dict(zip(_STRIDE, _STEPS, strict=True))}
# Every facing draws the recoil over other steps, with the marks on the picture's near side.
_RECOILS = {
    "hurt": _recoil((0, 1, 1, 0), -1, (-1, 0)),
    "hurt_back": _recoil((1, 0, 0, 1), -1, (1, 0)),
    "hurt_west": _recoil((1, 2, 2, 3), -1, (0, -1)),
    "hurt_east": _recoil((3, 0, 0, 1), 1, (0, -1)),
}
POSES = {
    "cyborg_cyan": _COMMON | {f"{stem}_{i}": pose for stem, beats in _RECOILS.items() for i, pose in enumerate(beats)},
    "cyborg_lime": _COMMON,
}
_WALKS = _STRIDE, _STRIDE, _STRIDE, _STRIDE[2:] + _STRIDE[:2]  # east starts on the other foot
_BLINK = {0: ("idle_0", "idle_1")}
_HURTS = tuple(tuple(f"{stem}_{i}" for i in range(4)) for stem in _RECOILS)
BY_CID = {cid: (_BLINK, {1: _WALKS, 2: _WALKS if cid % 2 else _HURTS}) for cid in range(66, 72)}


def _drum(x, y, rx, ry):
    """Distance to an upright elliptical wall whose radii may vary with height."""
    return (np.hypot(x / rx, y / ry) - 1) * np.minimum(rx, ry)


def _rig(pose):
    rig = Rig(_default_pose(torso_offset=(0, pose.back, pose.rise), torso_rot=pose.turn,
                            head_rot=pose.look, grid_pad=(48, 48, 72)))
    for i, side in enumerate((-1, 1)):
        arm = pose.right if side < 0 else pose.left
        rig.arms[i] = tuple(rig.world_of_torso((side * x, y, z)) for x, y, z in ((5.6, 0.1, 14.8), *arm))
    return rig


def _legs(rig, pose, lime):
    xyz = rig.X, rig.Y, rig.Z
    for side in (-1, 1):
        phase = side * pose.lead
        lift = 1.7 if pose.passing and phase < 0 else 0
        roll = np.radians(26 if lift else 24 if pose.lead and not pose.passing and phase < 0 else 0)
        reach = 0.4 * phase if pose.passing else 3.5 * phase
        splay = side * (0.15 if pose.lead else 0.28)
        foot = side * (2.3 if pose.lead else 2.6), 0.6 - reach + 1.2 * bool(lift), lift
        # The foot's own frame: turned out, and rolled up over the ball when the heel leaves the ground.
        dx, dy = xyz[0] - foot[0], xyz[1] - foot[1]
        x, y, z = dx * np.cos(splay) + dy * np.sin(splay), dy * np.cos(splay) - dx * np.sin(splay), xyz[2] - lift
        y, z = (y + 2) * np.cos(roll) + z * np.sin(roll) - 2, z * np.cos(roll) - (y + 2) * np.sin(roll)
        cuff = (foot[0], foot[1] - 2 + 2.4 * np.cos(roll) - 4.2 * np.sin(roll),
                lift + 4.2 * np.cos(roll) + 2.4 * np.sin(roll))
        hip = rig.world_of_torso((side * 1.95, 0.2, 8.8))
        bend = 0.5 + 1.3 * bool(lift) + 0.8 * (pose.rise < 0)
        knee = (hip[0] + cuff[0]) / 2, (hip[1] + cuff[1]) / 2 - bend, (hip[2] + cuff[2]) / 2 + 0.2
        thigh, shin = sd_capsule(*xyz, *hip, *knee, 1.95, 1.75), sd_capsule(*xyz, *knee, *cuff, 1.75, 1.6)
        leg = smin(thigh, shin, 0.4)
        color = shade(leg, _BLACK, light=_ABOVE)
        if not lime:
            # The trunks ride up his thighs in motion. Standing, they all but meet the boots.
            hem = Rig.along(*xyz, hip, knee) > (0.45 if pose.lead else 1.05)
            color = put(color, hem, shade(leg, _CYAN, light=_ABOVE))
        rig.col = put(rig.col, leg <= 0, color)
        shaft = np.maximum(sd_round_box(x, y, z, 0, 0.5, 2.6, 1.95, 2.35, 2.5, 1.1), -z)
        toe = np.maximum(sd_capsule(x, y, z, 0.3 * side, -0.6, 1.0, 0.7 * side, -2.9, 0.9, 1.6, 1.4), -z)
        color = shade(shaft, _PLATE, t=(0.8, -0.3, -0.7), light=_ABOVE)
        color = put(color, (z > 1.2) & (z < 4) & (abs(x) < 0.9), P["WHITE_HI"])
        color = put(color, (abs(y - 0.4) < 0.7) & (z < 4), P["WHITE_HI"])
        color = put(color, (z > 4.3) | (z < 0.5) | (side * x < -1.4), P["NG_3"])
        rig.col = put(rig.col, shaft <= 0, color)
        color = put(np.full_like(rig.col, P["BOAR_DUN"]), (z > 1.5) & (y < -1.6) & (abs(x) < 1), P["OCHRE_MID"])
        rig.col = put(rig.col, (toe <= 0) & (shaft > -0.3) & (y < 0), color)


def _armour(rig, pose):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = abs(x)
    pelvis = sd_round_box(x, y, z, 0, 0.2, 9.2, 3.6, 3.0, 2.2, 1.3)
    rig.col = put(rig.col, pelvis <= 0, shade(pelvis, _BLACK, light=_ABOVE))
    waist = np.clip((14 - z) / 4, 0, 1)
    body = _drum(x, y, 4.6 - 0.5 * waist, 3.6 + 0.4 * pose.chest - 0.4 * waist)
    body = np.maximum(body, np.maximum(10 - z, z - 15.9)) + 0.15
    pecs = sd_ellipsoid(ax, y, z, 1.9, -2.4 - pose.chest, 14, 2.1, 1.7, 1.8)
    body = smin(body, np.minimum(pecs, sd_ellipsoid(ax, y, z, 2, 2.5, 13.7, 2.2, 1.6, 2.1)), 0.4)
    color = np.full_like(rig.col, P["NG_2"])
    front, rear = y < -1.2, y > 1.2
    color = put(color, ~front & ~rear | (ax > 3.9), P["NG_3"])
    color = put(color, front & (ax > 0.55) & (ax < 3.5) & (z > 13.2 + 0.25 * abs(ax - 2)) & (z < 15.5), P["WHITE_HI"])
    color = put(color, front & (ax < 3.4) & (z > 12.3) & (z < 13.2), P["NG_3"])
    color = put(color, front & (ax > 1.5) & (ax < 2.8) & (z > 11) & (z < 12.3), P["WHITE_HI"])
    color = put(color, rear & (ax > 0.5) & (ax < 3.5) & (z < 15.3) & (z > 11 + 0.9 * abs(ax - 1.6)), P["WHITE_HI"])
    # One small brown chevron with a lit centre sits over the belly.
    color = put(color, front & (ax < 1.6 - 0.75 * (z - 11)) & (z > 11), P["BOAR_DUN"])
    color = put(color, front & (ax < 0.55) & (z > 11) & (z < 12.1), P["OCHRE_MID"])
    rig.col = put(rig.col, body <= 0, color)
    for side in (-1, 1):
        sx = side * x
        # A yoke rises beside the neck and carries the ribbed brown guard, edged in white.
        yoke = sd_round_box(sx, y, z, 3.5, 0.3, 15.9, 1.1, 2.9, 1.2, 0.6)
        rig.col = put(rig.col, yoke <= 0, P["NG_2"])
        slope = z + 0.3 * (sx - 5.4)
        rim = np.maximum(sd_ellipsoid(sx, y, slope, 5.3, 0.4, 16.3, 2.4, 3.9, 1.7), 15.8 - slope)
        guard = np.maximum(sd_ellipsoid(sx, y, slope, 5.2, 0.4, 16.8, 1.9, 3.2, 1.9), 16 - slope)
        rig.col = put(rig.col, rim <= 0, P["NG_1"])
        color = np.where((abs(sx - 5.6) < 0.55) & (y > -2.2) & (y < 2.6), P["OCHRE_MID"], P["BOAR_DUN"])
        rig.col = put(rig.col, guard <= 0, color)


def _arms(rig, lime):
    xyz = rig.X, rig.Y, rig.Z
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.6, 1.5)
        rig.col = put(rig.col, upper <= 0, shade(upper, _BLACK if lime else _CYAN, light=_ABOVE))
        wrist = np.add(elbow, 0.72 * np.subtract(hand, elbow))
        cuff = np.add(elbow, 0.2 * np.subtract(hand, elbow))
        fore = sd_capsule(*xyz, *elbow, *wrist, 1.55, 1.5)
        sleeve = sd_capsule(*xyz, *cuff, *wrist, 1.75, 1.75)
        fist = sd_round_box(*xyz, *hand, 1.75, 1.8, 1.65, 1.1)
        thumb = np.add(hand, (-side * 1.0, -1.2, 0.5))
        fist = smin(fist, sd_capsule(*xyz, *thumb, *np.add(thumb, (0, -0.1, -1)), 0.65), 0.25)
        if lime:
            glove = smin(smin(fore, sleeve, 0.2), fist, 0.5)
            t = Rig.along(*xyz, elbow, hand)
            color = shade(glove, _PLATE, t=(0.45, -0.35, -0.75), light=_ABOVE)
            color = put(color, (t > 0.75) & (abs(xyz[2] - hand[2] - 0.4) < 1), P["WHITE_HI"])
            rig.col = put(rig.col, glove <= 0, put(color, t < 0.12, P["NG_3"]))
            continue
        rig.col = put(rig.col, fore <= 0, shade(fore, _CYAN, light=_ABOVE))
        rig.col = put(rig.col, sleeve <= 0, shade(sleeve, _BLACK, light=_ABOVE))
        rig.col = put(rig.col, fist <= 0, shade(fist, _CYAN, t=(0.45, -0.25, -0.8), light=_ABOVE))


def _eyes(color, x, y, z, level, lid, pose, half):
    """A bare right eye, and a green lens bending from the nose round his left temple."""
    front = y < -0.4
    # The camera looks down, so the outer half, further back, needs lowering to look level.
    low = level - 0.35 * np.clip(abs(x) - 1, 0, 3)
    right = front & (x < -0.55) & (x > -2.6) & (abs(z - low) < half)
    lens = front & (x > -0.5) & (x < 3.4) & (abs(z - low) < half + 0.35)
    color = put(color, lens, P["CG_SH"])
    color = put(color, lens & (x > 1.55) & (z < low + half - 0.2), P["CG_MID"])
    pupil = lens & (x > 0.55) & (x < 1.5) & (z < low + half - 0.1)
    if pose.blink:
        color = put(color, right, lid[0])
        color = put(color, right & (z < low - half + 0.6), lid[1])
        color = put(color, lens & (x > 0.55) & (z < low + half - 0.2), P["CG_MID"])
        return put(color, lens & (x > 0.55) & (x < 2.7) & (abs(z - low + half - 0.4) < 0.3), lid[1])
    color = put(color, right, P["WHITE_HI"])
    color = put(color, right & (x > -1.6), P["EYE_PUPIL"])
    return put(color, pupil, P["EYE_PUPIL"])


def _wedge(head, ax, y, z, low, high, reach):
    """Plane the face back from the nose, so each eye bends round the corner once."""
    depth = np.interp(ax, (0, 0.5, 1.5, 2.6, 3.8), np.add((0, -0.2, -1.2, -2.4, -4.2), reach))
    band = (z > low) & (z < high) & (y < 0)
    return np.where(band, np.maximum(head, (-y - depth) * 0.75), head)


def _cyan_head(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = abs(x)
    neck = sd_capsule(x, y, z, 0, 0.2, 14, 0, 0.2, 17, 2.7)
    rig.col = put(rig.col, neck <= 0, P["MINT_SH"])
    face = sd_ellipsoid(x, y, z, 0, -0.8, 19.6, 3.9, 4.6, 4.6)
    face = _wedge(face, ax, y, z, 15, 24, 4.5)
    muzzle = sd_ellipsoid(x, y, z, 0, -4, 18, 2.0, 1.7, 1.3)
    face = smin(face, muzzle, 0.6)
    ridge = sd_capsule(x, y, z, 0, -4.4, 20, 0, -5.5, 17.8, 0.35, 0.6)
    face = smin(face, ridge, 0.3)
    color = put(np.full_like(rig.col, P["DOME_MID"]), (ax > 3) | (z < 16.4) | (y > -1), P["MINT_SH"])
    front = y < -1.5
    # Bright cheeks meet the nose in a T. The dark notches either side of it are the nostrils.
    color = put(color, front & (x < 0.6) & (x > -2.6) & (z > 18.3), P["TURQ_MID"])
    color = put(color, front & (ax < 0.6) & (z > 16.6), P["TURQ_MID"])
    color = put(color, front & (ax > 0.6) & (ax < 1.5) & (abs(z - 17.7) < 0.45), P["MINT_SH"])
    color = _eyes(color, x, y, z, 20.4, (P["TURQ_MID"], P["MINT_SH"]), pose, 1.05)
    rig.col = put(rig.col, face <= 0, color)

    shell = sd_ellipsoid(x, y, z, 0, 1.4, 21.7, 5.3, 4.9, 5.3)
    roll = sd_ellipsoid(x, y, z, 0, 1.9, 18.4, 4.6, 3.6, 1.9)
    shell = smin(shell, roll, 0.8)
    opening = np.maximum(np.maximum(y + 0.3, z - 22.1 - 0.12 * ax), ax - 9)
    shell = np.maximum(shell, -opening)
    light, _ = sdf_light_and_crease(shell, light=(0, -0.05, 1))
    light += 0.8 * np.clip((y + 1) / 5, 0, 1) * (z > 18.6)
    color = cel_ramp_4(light, *_PLATE, 0.45, -0.3, -0.6)
    color = put(color, (y < 0.4) & (z < 22.8), P["NG_3"])
    rig.col = put(rig.col, shell <= 0, color)
    pod = sd_ellipsoid(ax, y, z, 5, 0.9, 20.3, 1.45, 1.8, 1.9)
    seam = np.maximum(pod - 0.5, shell - 0.1)
    rig.col = put(rig.col, (seam <= 0) & (shell <= 0), P["NG_3"])
    color = np.where((y - 0.4)**2 + (z - 20.8)**2 < 1, P["WHITE_HI"], P["NG_2"])
    rig.col = put(rig.col, pod <= 0, put(color, z < 19.2, P["NG_3"]))

    # The upright fin: a rounded shield from the front, a thin slab from the side.
    fin = _drum(x, z - 26.3, 2.6, 4.1)
    fin = np.maximum(fin, abs(y + 3.4) - 1.05)
    fin = smin(fin, sd_ellipsoid(x, y, z, 0, -2.4, 24, 2.3, 1.7, 1.6), 0.5)
    gleam = (y < -3.5) & (x > -1.6) & (x < 0.4) & (z > 25.8 - 0.8 * x) & (z < 29.3)
    flank = (abs(y + 3.5) < 0.5) & (ax > 1) & (z > 25.4) & (z < 28.9)
    color = shade(fin, _BLACK, t=(0.9, 0.2, -0.5), light=_ABOVE)
    color = put(color, gleam | flank, P["NG_2"])
    color = put(color, gleam & (x > -0.6) | flank & (z > 28.3), P["NG_3"])
    rig.col = put(rig.col, fin <= 0, color)


# Rust spots by direction from the skull's centre: azimuth from the face and height, mirrored loosely.
_RUST = ((-14, 24.7, 1), (17, 25, 0.75), (-38, 23.6, 0.8), (42, 24.2, 1), (68, 22.6, 0.9), (-62, 24.8, 1),
         (-84, 22.8, 0.8), (98, 24.6, 1), (-112, 24, 1), (128, 22.4, 0.8), (-140, 22.2, 1), (152, 24.6, 0.9),
         (-166, 24.4, 1), (165, 21.8, 0.85))


def _lime_head(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = abs(x)
    neck = sd_capsule(x, y, z, 0, 0.2, 14, 0, 0.2, 17, 2.7)
    rig.col = put(rig.col, neck <= 0, P["HAIR_DEEP"])
    skull = sd_ellipsoid(x, y, z, 0, 0.3, 21.6, 4.8, 4.9, 4.9)
    jaw = sd_ellipsoid(x, y, z, 0, -0.4, 18, 3.9, 4.2, 2.6)
    head = smin(skull, jaw, 0.9)
    head = _wedge(head, ax, y, z, 15, 21.6, 4.7)
    muzzle = sd_ellipsoid(x, y, z, 0, -3.9, 17.4, 2.2, 1.6, 1.2)
    brow = sd_capsule(ax, y, z, 0, -4.1, 22.2, 3, -1.9, 22, 0.65, 0.7)
    temple = sd_ellipsoid(ax, y, z, 4.4, 1, 20.8, 1.7, 2.6, 2.3)
    head = smin(smin(smin(head, muzzle, 0.6), brow, 0.4), temple, 0.5)
    light, _ = sdf_light_and_crease(head, light=(0, -0.2, 0.98))
    light += 0.15 * np.clip(y / 5, 0, 1)
    color = cel_ramp_4(light, *_GOLD, 0.66, -0.3, -0.62)
    # Plates: a seam over the crown, a second one under the horn, rust spots between them.
    color = put(color, (ax < 0.4) & (z > 21.5), P["A16_SH"])
    azimuth = np.degrees(np.arctan2(x, 0.3 - y))
    for a, height, size in _RUST:
        turn = np.radians((azimuth - a + 180) % 360 - 180) * 4.4
        spot = np.maximum(abs(turn), abs(z - height)) < 0.85 * size
        color = put(color, spot, P["CHESTNUT_MID"])
    front = y < -0.5
    color = put(color, front & (abs(z - 21.9) < 0.45) & (ax < 4), P["A16_SH"])
    color = put(color, front & (z > 17.9) & (z < 19) & (ax < 2.6), P["A16_MID"])
    color = put(color, front & (z > 18) & (z < 18.9) & (x < 0.6) & (x > -2.6), P["A16_HI"])
    color = put(color, z < 16.6, P["A16_SH"])
    lips = (y < -3.4) & (ax < 1.7) & (abs(z - 17.3) < 0.55)
    color = put(color, lips, P["CG_SH"])
    color = put(color, lips & (ax < 0.6), P["CG_MID"])
    color = _eyes(color, x, y, z, 20, (P["A16_MID"], P["EYE_PUPIL"]), pose, 1.05)
    rig.col = put(rig.col, head <= 0, color)

    # A star of horns: a swept fin on top, one out over each ear, three down the back.
    fin = sd_bezier_spike(x, y, z, (0, -1.4, 25.6), (0, -1.5, 29), (0, 1.2, 30.8), 2.6, 1.9, 0.45,
                          steps=10, flat_axis=(1, 0, 0), flat_scale=1.6)
    ear = sd_bezier_spike(ax, y, z, (3.6, 0.6, 22.4), (5.4, 0.5, 22.8), (7.2, 0.4, 23.6), 1.9, 1.2, 0.5, steps=8)
    tails = [sd_bezier_spike(x, y, z, *points, 1.5, 1.1, 0.4, steps=6) for points in (
        ((0, 2.8, 25.2), (0, 5, 26.2), (0, 6.9, 26.9)), ((0, 4, 22.4), (0, 5.6, 22.5), (0, 7.2, 22.9)),
        ((0, 3.6, 19.8), (0, 5, 19.6), (0, 6.6, 19.7)))]
    for horn, lit in ((fin, (z > 27) & (y < -0.4)), (ear, (z > 22.7) & (ax > 5.6)),
                      *((tail, (y > 4.6) & (z > level)) for tail, level in zip(tails, (26, 24, 24), strict=True))):
        color = shade(horn, _GOLD, t=(2, -0.1, -0.7), light=_ABOVE)
        color = put(color, lit & (horn < -0.1) | lit & (color == P["A16_MID"]), P["A16_HI"])
        rig.col = put(rig.col, (horn <= 0) & (head > -0.3), color)

    # The scouter's round cup covers his left ear and carries the lens.
    cup = sd_ellipsoid(x, y, z, 4.6, 0.6, 19.6, 1.7, 2.4, 2.4)
    ring = np.hypot(y - 0.6, z - 19.6)
    color = np.where(ring > 1.7, P["NG_3"], P["NG_2"])
    color = put(color, (abs(y - 0.1) < 0.6) & (abs(z - 20.3) < 0.6), P["WHITE_HI"])
    color = put(color, ring < 0.5, P["NG_3"])
    rig.col = put(rig.col, cup <= 0, color)
    strut = sd_capsule(x, y, z, 3.2, -1.7, 20.3, 4.4, 0, 20.2, 0.6)
    rig.col = put(rig.col, strut <= 0, P["WHITE_HI"])


_MARKS = ((-4, 29.5, 0, 0.5), (-4, 31, 0, 0.5), (-7, 29.6, 0, 0), (-6, 28.5, 0, 0), (-8, 26.5, 0.5, 0), (-7.5, 26.5, 0.5, 0))
_FADING = ((-4, 30.8, 0, 0), (-7, 29.6, 0, 0), (-8, 26.5, 0, 0))


def _ticks(rig, ticks):
    count, dx, dy = ticks
    for out, height, *_ in _MARKS if count > 3 else _FADING:
        spot = np.array((-out * dx, -out * dy))
        tick = sd_round_box(rig.X, rig.Y, rig.Z, *spot, height, 0.55, 0.55, 0.55, 0.05)
        rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    pose = POSES[char_name][pose_name]
    lime = char_name == "cyborg_lime"
    rig = _rig(pose)
    _legs(rig, pose, lime)
    _armour(rig, pose)
    _arms(rig, lime)
    (_lime_head if lime else _cyan_head)(rig, pose)
    if pose.ticks:
        _ticks(rig, pose.ticks)
    return rig.finish().astype(np.uint8, copy=False)
