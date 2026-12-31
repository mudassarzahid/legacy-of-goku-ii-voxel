"""Kami (CharacterDef 73): an old Namekian who only stands and blinks.

Lengths are GBA pixels, facing -Y. The staff belongs to his right hand (-X)
and stands ahead of him, so it leads the figure in both profiles.
"""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    cel_ramp_4,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sdf_light_and_crease,
    smin,
)

_SKIN = ramp("PIC_HI", "PIC_MID", "PIC_SH", "PIC_DEEP")
_CLOAK = ramp("JEAN_MID", "JEAN_SH", "MF_NAVY", "MF_NAVY")
_CLOAK_BACK = ramp("BLUE_HI", "JEAN_MID", "JEAN_SH", "MF_NAVY")
_ROBE = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")
_SLEEVE = ramp("BANDANA_HI", "BANDANA_SH", "BANDANA_DEEP", "RED_SH")
_WOOD = ramp("CHESTNUT_HI", "CHESTNUT_MID", "OCHRE_SH", "BROWN_SH")
_SHOE = ramp("CHESTNUT_MID", "OCHRE_SH", "BROWN_SH", "BROWN_DEEP")
_ABOVE = (0, -0.3, 0.95)  # an even light: no hard edge down one side of the skull


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    drift: float = 0  # the cloak's folds slide sideways inside a fixed outline
    droop: float = 0  # the antennae sink with the eyelids


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, drift=0.55, droop=0.5),
}
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {}

_LEFT = (4.6, 0.2, 12.6), (5.2, -0.3, 9.6), (5.1, -0.9, 7.1)
_RIGHT = (-4.6, 0, 12.6), (-5.2, -2, 10), (-6.5, -5.5, 11.6)
_STAFF = (-6.1, -5.9, 0.2), (-6.5, -6, 11), (-6.2, -5.9, 21)


def _drum(x, y, rx, ry):
    """Distance to an upright elliptical wall whose radii may vary with height."""
    return (np.hypot(x / rx, y / ry) - 1) * np.minimum(rx, ry)


def _robe(rig):
    x, y, z = rig.X, rig.Y, rig.Z
    for side in (-1, 1):
        shoe = np.maximum(sd_ellipsoid(x, y, z, side * 3.2, -3, 0.6, 1.5, 2.4, 1.1), -z)
        rig.col = put(rig.col, shoe <= 0, shade(shoe, _SHOE))
    flare = np.clip((9 - z) / 8, 0, 1)**1.4
    angle = np.arctan2(x, -y)
    fold = np.cos(6 * angle) * flare
    body = _drum(x, y, 3.9 + 1.7 * flare + 0.3 * fold, 3.4 + 1.8 * flare + 0.3 * fold)
    body = np.maximum(body, np.maximum(z - 14, 1.3 - z))
    # Flat light: the renderer shades the cloth, the paint only marks folds and the bib under the cowl.
    color = cel_ramp_4(fold - 0.6 * np.clip((z - 9.5) / 2, 0, 1), *_ROBE, -0.2, -0.55, -2)
    # Cloth gathers toward the hanging hand, as the grey strokes below the emblem do.
    pull = abs(z - 6.7 - 0.42 * x) < 0.28
    color = put(color, pull & (y < 0) & (x > 1) & (x < 3.6), P["NG_2"])
    color = put(color, z < 2.1, P["NG_4"])
    # The emblem in the ROM's own rows, 3, 7, 5, 3 and 1 pixels wide.
    row = np.floor(11.8 - z).astype(int)
    half = np.select([row == i for i in range(5)], (1.5, 3.5, 2.5, 1.5, 0.5), 0)
    front, ax = y < 0, abs(x)
    color = put(color, front & (ax < half), P["BANDANA_SH"])
    color = put(color, front & (ax < 1.5) & ((row == 1) | (row == 2)), P["BANDANA_HI"])
    color = put(color, front & (ax < 0.5) & (row == 2), P["NG_1"])
    rig.col = put(rig.col, body <= 0, color)


def _cloak(rig, pose):
    x, y, z = rig.X, rig.Y, rig.Z
    fall = np.clip((13 - z) / 12, 0, 1)
    angle = np.arctan2(x, y + 1)
    # Folds only cut inward and fade at the extremes, which keeps the bounds still.
    ripple = np.cos(8 * angle + pose.drift * np.sin(angle * 2) * fall + 0.3 * np.sin(z * 0.5))
    rx, ry = 6.9 + 1.0 * fall**0.5, 4.2 + 2.7 * fall
    drape = _drum(x, y, rx, ry) + 0.34 * fall * (1 - ripple)
    shoulder = sd_ellipsoid(x, y, z, 0, 0.3, 12.4, 6.9, 4.4, 3)
    # Open in front of the arms below the shoulders, closed behind down to the floor.
    edge = 1.4 - 5.5 * np.clip((z - 11.8) / 1.8, 0, 1)
    drape = np.maximum(np.maximum(drape, z - 12.8), 0.5 - z)
    cloth = np.maximum(smin(drape, shoulder, 0.6), edge - y)
    light, _ = sdf_light_and_crease(cloth, light=(-0.3, 0.1, 0.9))
    color = cel_ramp_4(light + 0.5 * ripple * fall**0.5 - 0.1, *_CLOAK, 0.33, -0.25, -2)
    # The renderer lights faces turned north less, so the back carries a brighter ramp.
    back = cel_ramp_4(light + 0.5 * ripple * fall**0.5 - 0.1, *_CLOAK_BACK, 0.4, -0.3, -2)
    color = put(color, y > 3, back)
    color = put(color, (y < edge + 0.8) & (z < 12.8), P["MF_NAVY"])
    color = put(color, z < 1.2, P["MF_NAVY"])
    rig.col = put(rig.col, cloth <= 0, color)


def _cowl(rig):
    x, y, z = rig.X, rig.Y, rig.Z
    front = np.clip(-y / 4.5, 0, 1) * np.clip(1 - (x / 5.4)**2, 0, 1)
    # Two loose rolls of cloth. The lower one sags to a point over the emblem.
    for rx, ry, top, sag, r in ((4.6, 3.7, 13.3, 0.55, 1.25), (3.7, 3.1, 14.6, 0.35, 1.15)):
        ring = np.hypot(_drum(x, y, rx, ry), z - top + sag * front) - r
        rig.col = put(rig.col, ring <= 0, shade(ring, _CLOAK, t=(0.55, -0.05, -2), light=_ABOVE))


def _arms(rig):
    x, y, z = xyz = rig.X, rig.Y, rig.Z
    for side, (shoulder, elbow, hand) in ((1, _LEFT), (-1, _RIGHT)):
        cuff = tuple(np.add(elbow, np.subtract(hand, elbow) * 0.4))
        sleeve = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.5, 1.55), sd_capsule(*xyz, *elbow, *cuff, 1.55, 1.6), 0.4)
        along = Rig.along(*xyz, elbow, hand)
        sleeve = np.maximum(sleeve, (along - 0.45) * 2.5)
        color = shade(sleeve, _SLEEVE, t=(0.62, 0.1, -0.7))
        color = put(color, along > 0.2, P["BANDANA_DEEP"])
        # The slit on the inner front of the sleeve shows his arm.
        slit = (side * x < 5.2) & (y < -0.6) & (abs(z - 10.6 + 0.6 * (side * x - 4.4)) < 0.5)
        color = put(color, slit, P["PIC_SH"])
        rig.col = put(rig.col, sleeve <= 0, color)
        fist = sd_ellipsoid(*xyz, *hand, 1.55, 1.55, 1.5)
        thumb = sd_capsule(*xyz, *np.add(hand, (-side * 0.9, -0.9, 0.7)), *np.add(hand, (-side * 0.9, -1.1, -0.4)), 0.6)
        arm = smin(sd_capsule(*xyz, *elbow, *hand, 1.1, 1.0), smin(fist, thumb, 0.3), 0.3)
        rig.col = put(rig.col, arm <= 0, shade(arm, _SKIN))


def _staff(rig):
    x, y, z = rig.X, rig.Y, rig.Z
    foot, grip, neck = _STAFF
    shaft = smin(sd_capsule(x, y, z, *foot, *grip, 0.7, 0.8), sd_capsule(x, y, z, *grip, *neck, 0.8, 0.9), 0.3)
    knob = sd_ellipsoid(x, y, z, -6.9, -6.4, 23.4, 2.0, 1.9, 2.3)
    knob = smin(knob, sd_capsule(x, y, z, -6.7, -6.2, 24.6, -6.3, -5.8, 26.2, 1.1, 0.5), 0.6)
    knob = smin(knob, sd_capsule(x, y, z, -6.6, -6, 24.2, -5.9, -4.4, 25, 1, 0.7), 0.5)
    wood = np.maximum(smin(shaft, knob, 0.9), -z)
    # The grain winds round the shaft and up over the knob.
    grain = np.sin(np.arctan2(y + 6, x + 6.4) + 1.5 * z)
    color = shade(wood, _WOOD, t=(0.72, 0, -0.6))
    color = put(color, grain > 0.72, P["OCHRE_SH"])
    rig.col = put(rig.col, wood <= 0, color)


def _head(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.6, 21.5, 5.6, 5.4, 5)
    # A narrow muzzle ahead of the cheeks turns the outer half of each eye to the side.
    face = smin(sd_ellipsoid(x, y, z, 0, -0.6, 17.7, 4.5, 3.6, 3.3), sd_ellipsoid(x, y, z, 0, -2.2, 17.7, 3, 3, 3.2), 0.4)
    chin = sd_ellipsoid(x, y, z, 0, -2.6, 15.2, 2.4, 2.2, 1.3)
    head = smin(smin(skull, face, 0.8), chin, 0.8)
    brow = sd_capsule(ax, y, z, 0.7, -4.4, 20.1, 3.6, -3.1, 20, 0.85, 0.7)
    nose = sd_ellipsoid(x, y, z, 0, -5.1, 17.2, 0.75, 0.75, 0.75)
    head = smin(smin(head, brow, 0.45), nose, 0.35)
    light, curve = sdf_light_and_crease(head, light=_ABOVE)
    # The light patch grows toward the back, where the drawing brings it down to the ears.
    light += 0.5 * np.clip(curve, -0.5, 0.3) + 0.45 * np.clip((y + 2) / 6, 0, 1)
    color = cel_ramp_4(light, *_SKIN, 0.6, -0.72, -2)

    front = y < -1.5

    def crease(a, b, line):
        return front & (ax > a) & (ax < b) & (abs(z - line) < 0.27)

    lines = crease(0.6, 3.3, 22.2 + 0.09 * ax * ax) | crease(0.5, 2.6, 24 - 0.14 * ax * ax)
    lines |= crease(0, 4.2, 19.3 - 0.02 * ax)          # under the brow
    lines |= crease(1.2, 2.8, 17.1 - 0.75 * ax)        # beside the mouth
    lines |= crease(3.2, 4.6, 18.2 - 0.5 * (ax - 3.2))  # crow's feet
    lines |= crease(0, 1.2, 15.35 - 0.12 * ax * ax)
    # Two folds at the temple, the longer one running down and forward to the cheek.
    side = (ax > 3) & (z > 18.5) & (z < 21.3)
    lines |= side & (abs(y - 2.2 + 1.2 * (21 - z)) < 0.35)
    lines |= side & (z > 19.7) & (abs(y + 2.3) < 0.27)
    color = put(color, lines, P["PIC_SH"])
    # A hooked seam on the back of the skull.
    hook = (y > 0) & (((abs(x) < 0.5) & (abs(z - 22.2) < 1.3)) | ((x > 0) & (x < 2) & (abs(z - 23.2) < 0.3)))
    color = put(color, hook, P["PIC_SH"])
    socket = front & (ax > 0.5) & (ax < 2.5)
    # Seen from above, the outer corner lies further back and so looks higher. Lowering it keeps
    # the tired eyes level instead of angry.
    level = 18 - 0.5 * np.floor(ax - 0.5)
    if pose.blink:
        color = put(color, socket & (abs(z - level) < 1), P["PIC_MID"])
        color = put(color, socket & (abs(z - level + 0.75) < 0.26), P["PIC_DEEP"])
    else:
        eye = socket & (abs(z - level) < 1)
        color = put(color, crease(0.9, 3, level - 1.25), P["PIC_SH"])
        color = put(color, eye, P["WHITE_HI"])
        color = put(color, eye & (z > level + 0.5), P["NG_2"])
        color = put(color, eye & (ax < 1.5), P["EYE_PUPIL"])
    rig.col = put(rig.col, head <= 0, color)

    ear = sd_bezier_spike(ax, y, z, (4.4, 0.3, 17.2), (6.2, 0.4, 17.8), (7.6, 1.2, 19.9), 1.5, 1.5, 0.45)
    color = shade(ear, _SKIN, t=(0.5, -0.1, -0.8), light=_ABOVE)
    hollow = (y < 0) & (abs(ax - 5.9 - 0.3 * (z - 18)) < 0.55) & (abs(z - 18.2) < 1.1)
    rig.col = put(rig.col, ear <= 0, put(color, hollow, P["PIC_SH"]))
    sink = pose.droop
    feeler = sd_bezier_spike(ax, y, z, (1.6, -4.4, 20.6), (2.3, -6, 22), (3.9, -6.1, 23.2 - sink), 0.6, 0.5, 0.6)
    rig.col = put(rig.col, feeler <= 0, shade(feeler, _SKIN, t=(0.75, 0.2, -0.8), light=_ABOVE))


def build(char_name, pose_name):
    assert char_name == "kami"
    pose = POSES[pose_name]
    rig = Rig(_default_pose(grid_pad=(44, 44, 60)))
    _robe(rig)
    _cloak(rig, pose)
    _arms(rig)
    _cowl(rig)
    _staff(rig)
    _head(rig, pose)
    return rig.finish().astype(np.uint8, copy=False)
