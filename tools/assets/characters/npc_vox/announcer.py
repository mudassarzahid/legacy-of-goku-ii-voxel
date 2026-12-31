"""Tournament announcer, CharacterDef 16. The microphone stays in his right hand."""

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

POSES = ("idle_0", "talk_0")
ANIMATIONS = {}
# Both north slots show the same drawing, including the shoulders and hair.
DIRECTIONS = {0: (POSES, ("idle_0", "idle_0"), POSES, POSES)}

_SUIT = ramp("JEAN_DEEP", "NAVY_MID", "NAVY_SH", "NAVY_DEEP")
_SKIN = ramp("SKIN_W_HI", "SKIN_W_MID", "CHESTNUT_HI", "HAT_DEEP")
_LIGHT = (0, -0.75, 0.66)


def _trousers(rig):
    x, y, z = rig.X, rig.Y, rig.Z
    col = rig.col
    for side in (-1, 1):
        # The shoe with the warm toe reflection stands a little further forward.
        dx = side * x - 2.06
        dy = y + side * 0.62
        toe = dx + 0.23 * dy
        shoe = sd_round_box(toe, dy, z, 0, -0.86, 1.1, 2.04, 3.26, 1.18, 0.86)
        color = shade(shoe, ramp("NG_5", "NG_6", "DARK_SH", "DARK_DEEP"), light=_LIGHT)
        color = put(color, (z < 0.6) | ((dy < -3.25) & (z < 1.38)), P["HAIR_DEEP"])
        color = put(color, (z > 1.4) & (dy < -2.35), P["NG_6"])
        if side > 0:
            shine = (z > 1.5) & (dy < -2.35) & (np.abs(toe + 0.6) < 1)
            color = put(color, shine, np.where(toe < 0, P["BOAR_KHAKI"], P["BOAR_DUN"]))
        col = put(col, shoe <= 0, color)
        leg = sd_round_box(dx + 0.06 * (z - 4), dy, z, 0, 0, 5.46, 1.77, 1.99, 3.64, 0.64)
        color = shade(leg, _SUIT, light=_LIGHT)
        color = put(color, (dy > 1.25) & (dx < 0.27), P["JEAN_DEEP"])
        color = put(color, (dx < -1.25) | (z < 2.35), P["NAVY_DEEP"])
        color = put(color, (np.abs(dx) < 0.32) & (dy < -1.55), P["JEAN_DEEP"])
        col = put(col, leg <= 0, color)
    rig.col = col


def _jacket(rig):
    x, y, z = rig.X, rig.Y, rig.Z
    ax = np.abs(x)
    width = 3.76 + 0.13 * np.abs(z - 10.1)
    coat = sd_round_box(x, y, z, 0, 0, 11.76, width, 2.7, 3.9, 0.82)
    color = shade(coat, _SUIT, light=(0, -0.24, 0.97))
    seam = (ax < 0.3) & ((y > 2.2) | (z < 10.6))
    color = put(color, seam | (z < 8.45), P["NAVY_DEEP"])
    fold = (ax > 2.3 - 0.12 * (z - 10)) | ((x > 0.6) & (x < 1.4) & (z > 11))
    color = put(color, (y > 2.1) & fold & (z < 14.5), P["JEAN_DEEP"])
    front = y < -2
    opening = 0.43 * (z - 10)
    lapel = front & (ax < opening + 1.1) & (ax > opening) & (z > 10)
    color = put(color, lapel, P["NAVY_HI"])
    color = put(color, lapel & (ax < opening + 0.42), P["NAVY_DEEP"])
    color = put(color, front & (ax <= opening), P["WHITE_HI"])
    knot = (z > 14.1) & (ax < 0.89)
    tie = (ax < 0.42 + 0.09 * (14 - z)) & (z > 10.35 + ax)
    color = put(color, front & (knot | tie), np.where(knot, P["BROWN_SH"], P["BROWN_DEEP"]))
    color = put(color, front & (ax < 0.48) & (np.abs(z - 9.5) < 0.35), P["STEEL_SH"])
    rig.col = put(rig.col, coat <= 0, color)
    neck = sd_ellipsoid(x, y, z, 0, 0, 15.9, 2.4, 2, 1.86)
    rig.col = put(rig.col, neck <= 0, P["SKIN_W_SHADE"])


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for shoulder, elbow, hand in rig.arms:
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.57, 1.41)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.43, 1.26)
        t = Rig.along(*xyz, elbow, hand)
        sleeve = smin(upper, fore, 0.24)
        color = shade(sleeve, _SUIT, light=_LIGHT)
        color = put(color, (upper < fore) & (rig.Y > -0.5) & (rig.Y < 0.95), P["JEAN_DEEP"])
        color = put(color, t > 0.55, P["NAVY_DEEP"])
        color = put(color, t > 0.69, P["NG_2"])
        col = put(col, (sleeve <= 0) & ((t < 0.78) | (upper < fore)), color)
        fist = sd_round_box(*xyz, *hand, 1.14, 1.13, 0.97, 0.72)
        thumb = sd_ellipsoid(*xyz, hand[0] - np.sign(hand[0]), hand[1] - 0.46, hand[2] + 0.2, 0.6, 0.7, 0.73)
        skin = smin(fist, thumb, 0.2)
        col = put(col, skin <= 0, shade(skin, _SKIN, light=_LIGHT))
    rig.col = col


def _microphone(rig):
    x, y, z = (axis - c for axis, c in zip((rig.X, rig.Y, rig.Z), rig.arms[0][2], strict=True))
    stem = sd_capsule(x, y, z, -0.32, 0, -2.14, 0.4, 0, 2.5, 0.58, 0.8)
    color = put(shade(stem, RAMPS["black"]), z > 1.46, P["NG_5"])
    # Pass the shaft all the way through the fist so the grille stays attached at subpixel lifts.
    col = put(rig.col, stem <= 0, color)
    grille = sd_ellipsoid(x, y, z, 0.39, 0, 2.7, 1.44, 1.44, 1.53)
    color = shade(grille, RAMPS["metal"], light=_LIGHT)
    color = put(color, np.abs(z - 2.47) <= 0.25, P["NG_4"])
    rig.col = put(col, grille <= 0, color)


def _face(rig, speaking):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_round_box(x, y, z, 0, -0.48, 20.25, 5, 4.65, 4.8, 3.48)
    jaw = sd_round_box(x, y, z, 0, -1.74, 16.92, 4.54, 3.53, 2.45, 1.87)
    chin = sd_ellipsoid(x, y, z, 0, -3.68, 15.95, 2.9, 1.99, 1.52)
    head = smin(skull, smin(jaw, chin, 0.65), 0.84)
    ear = sd_ellipsoid(ax, y, z, 5.31, 0.12, 17.92, 1.24, 1.46, 1.6)
    head = smin(head, ear, 0.34)
    nose = sd_ellipsoid(x, y, z, 0, -5.62, 17.58, 0.77, 1.21, 0.79)
    head = smin(head, nose, 0.24)
    color = shade(head, _SKIN, light=_LIGHT, t=(0.5, 0.08, -0.72))
    color = put(color, (ear < 0.1) & (np.abs(y) < 0.65) & (np.abs(z - 17.91) < 0.77), P["SKIN_W_SHADE"])
    if speaking:
        mouth = (y < -4.65) & ((ax / 1.22)**2 + ((z - 15.44) / 0.64)**2 < 1)
        color = put(color, mouth, P["SHOUT_IN"])
        color = put(color, mouth & (z > 15.7), P["WHITE_HI"])
    else:
        lip = (y < -4.65) & (ax < 1.27) & (np.abs(z - 15.43 - 0.16 * ax) < 0.32)
        color = put(color, lip, P["MOUTH"])
    col = put(rig.col, head <= 0, color)
    whisker = sd_capsule(ax, y, z, 0.62, -5.71, 16.58, 2.23, -5.09, 16.39, 0.38, 0.33)
    rig.col = put(col, whisker <= 0, P["HAIR_BASE"])


def _glasses(rig, speaking):
    ax, y, z = np.abs(rig.Hx), rig.Hy, rig.Hz
    # Round smoked lenses bend back toward the hinges at the sides.
    u = ax - 2.11
    v = z - 19.27
    distance = np.hypot(u, v)
    curved = y + 5.68 - 0.089 * ax**2
    rim = (distance < 1.93) & (np.abs(curved) < 0.54)
    arm = sd_capsule(ax, y, z, 3.72, -4.57, 19.19, 5.11, 0.28, 18.56, 0.39)
    bridge = (ax < 1.05) & (np.abs(v - 0.3) < 0.34) & (np.abs(curved) < 0.57)
    col = put(rig.col, (arm <= 0) | bridge | rim, P["EYE_PUPIL"])
    glass = rim & (distance < 1.24) & (curved < 0)
    # Each white pixel goes cream as the reflected light slides toward the nose.
    glint, outer = ramp("SKIN_W_HI", "HAT_SH") if speaking else ramp("EYE_WHITE", "NG_2")
    color = np.where(v < 0, P["NG_4"], P["DARK_SH"])
    color = put(color, (u > 0) & (v < 0), outer)
    color = put(color, (u > -0.15) & (u < 0.86) & (v >= 0), glint)
    rig.col = put(col, glass, color)


def _hair(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    cap = sd_round_box(x, y, z, 0, 0.3, 21.66, 5.39, 4.99, 4.52, 3.98)
    hairline = 21.55 - 0.47 * np.maximum(ax - 1.6, 0) - 0.32 * (y + 4)
    cap = np.maximum(cap, hairline - z)
    # Twin swept rolls overhang the forehead and meet the short cut at the nape.
    wave = sd_ellipsoid(ax, y, z, 1.64, -2.68, 23.37, 3.7, 3.8, 2.78)
    temple = sd_capsule(ax, y, z, 4, -2.66, 22.56, 4.85, -1.59, 18.48, 1.58, 0.64)
    d = smin(smin(cap, wave, 0.51), temple, 0.4)
    color = shade(d, ramp("HAIR_MID", "HAIR_BASE", "HAIR_BASE", "HAIR_DEEP"),
                  t=(0.94, 0, -0.46), light=(0, 0, 1))
    streak = (np.abs(ax - 1.18) < 0.43) & (z > 22.27) & (z < 25.83) & (np.abs(y) > 3.8)
    gloss = (ax > 3.2) & (y < 1.65) & (y > -4.7) & (np.abs(z - 25.11 + 0.128 * (y + 0.4)**2) < 0.38)
    color = put(color, gloss, P["HAIR_MID"])
    color = put(color, streak, P["NG_6"])
    rig.col = put(rig.col, d <= 0, color)


def build(char_name, pose_name):
    assert char_name == "announcer" and pose_name in POSES
    speaking = pose_name == "talk_0"
    pitch, offset = (-13, -0.86) if speaking else (-9, -0.32)
    pose = _default_pose(head_offset=(0, offset, 1.35), head_rot=(pitch, 0, 0))
    rig = Rig(pose)
    rig.arms = (
        ((-4.17, 0, 13.89), (-4.91, -3.49, 9.54), (-2.95 + 0.22 * speaking, -7.53, 11.15 + 0.27 * speaking)),
        ((4.17, 0, 13.89), (5.27, 0.43, 10.88), (5.45, -0.47, 6.65)),
    )
    _trousers(rig)
    _jacket(rig)
    _microphone(rig)
    _arms(rig)
    _face(rig, speaking)
    _glasses(rig, speaking)
    _hair(rig)
    return rig.finish().astype(np.uint8, copy=False)
