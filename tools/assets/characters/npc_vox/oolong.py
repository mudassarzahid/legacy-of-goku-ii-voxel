"""Oolong (CharacterDef 102). Joints are in GBA pixels, facing -Y, his left at +X.

21 px tall and more than half of it head: folded leaf ears, a blunt two-hole
snout, sleepy eyes against the nose, braces on forked leather tabs, bare feet.
"""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, sdf_light_and_crease, smin,
)

# Overhead and symmetric, so the bald head has no light side and dark side.
LIGHT = (0.0, -0.10, 0.995)
SKIN = ramp("SALMON_HI", "SALMON_HI", "SNOUT_MID", "SALMON_SH")
FOOT = ramp("SALMON_HI", "SNOUT_MID", "SNOUT_MID", "SALMON_SH")
SHIRT = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")
SLEEVE = ramp("NG_1", "NG_2", "NG_3", "NG_4")
PANTS = ramp("JEAN_MID", "JEAN_SH", "JEAN_SH", "MF_NAVY")
LEATHER = ramp("HAT_SH", "HAT_DEEP", "HAT_DEEP", "BROWN_SH")

NECK = 9.0      # height of the chin line, where the head turns
HIP = 4.6
ANKLE = 0.95
EAR_FACE = (0.74, -0.54, 0.40)   # normal of the folded leaf


@dataclass(frozen=True)
class Pose:
    rise: float = 0.0
    shift: float = 0.0
    turn: tuple = (0.0, 0.0, 0.0)
    look: tuple = (0.0, 0.0, 0.0)
    right: tuple = ((-6.0, 0.0, 7.2), (-6.35, -0.6, 5.6))
    left: tuple = ((6.0, 0.0, 7.2), (6.35, -0.6, 5.6))
    lead: int = 0           # the foot in front (contact) or planted (passing), +1 his left
    passing: bool = False
    scrunch: bool = False
    ears: tuple = (0.0, 0.0)  # (right, left): 0 hangs, 1 thrown out level, late by half a step


def _walk(lead, passing):
    if passing:
        # The free foot trails toe-down and the weight rolls over the planted one.
        arms = [((s * 5.95, -0.25 * s * lead, 7.25), (s * 6.3, -0.4 - 0.8 * s * lead, 5.65)) for s in (-1, 1)]
        return Pose(shift=0.5 * lead, turn=(1, 4 * lead, 3 * lead), look=(0, -3 * lead, -5 * lead),
                    right=arms[0], left=arms[1], lead=lead, passing=True,
                    ears=(0.12 + 0.12 * lead, 0.12 - 0.12 * lead))
    forward, back = ((5.9, -1.7, 6.5), (5.75, -3.3, 5.2)), ((6.1, 1.6, 6.9), (6.5, 2.7, 5.75))
    arms = [tuple((s * x, y, z) for x, y, z in (back if s == lead else forward)) for s in (-1, 1)]
    return Pose(rise=-1.0, shift=0.25 * lead, turn=(5, 10 * lead, -2 * lead), look=(-3, -8 * lead, 4 * lead),
                right=arms[0], left=arms[1], lead=lead, ears=(0.95 - 0.1 * lead, 0.95 + 0.1 * lead))


WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
POSES = {
    "idle_0": Pose(ears=(-0.1, -0.1)),
    # Only the face moves in the drawing: a hard squint that pulls the snout up.
    # The fists and ears tense inside the silhouette of idle_0.
    "idle_1": Pose(scrunch=True, ears=(-0.3, -0.3),
                   right=((-6.0, -0.2, 7.25), (-6.35, -1.05, 5.75)), left=((6.0, -0.2, 7.25), (6.35, -1.05, 5.75))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}
ANIMATIONS = {0: ("idle_0", "idle_1")}
# Both profiles are drawn starting with the far foot in front.
DIRECTIONS = {1: (WALK, WALK, WALK[2:] + WALK[:2], WALK)}


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0.0, HIP - 10.5 + p.rise), torso_rot=p.turn, head_rot=p.look,
                         head_offset=(0.0, 0.0, NECK - HIP - 3.9), grid_pad=(44, 44, 52))
    rig = Rig(data)
    for i, (s, arm) in enumerate(((-1, p.right), (1, p.left))):
        front = s * p.lead
        y, lift, toe = 0.0, 0.0, (0.12 * s, -1.25, 0.0)
        if p.passing and front < 0:
            y, lift, toe = 1.7, 1.55, (0.0, -1.0, -1.05)
        elif p.passing:
            y = -0.25
        elif front > 0:
            y, lift, toe = -3.9, 0.12, (0.1 * s, -1.2, 0.5)   # landing on the heel
        elif front < 0:
            y, lift, toe = 3.4, 0.55, (0.05 * s, -1.2, -0.45)   # pushing off the toe
        ankle = (s * (1.95 if p.lead else 2.05) + 0.4 * p.shift, y, ANKLE + lift)
        hip = rig.world_of_torso((s * 1.9, 0.1, 10.5))
        knee = (0.5 * (hip[0] + ankle[0]) + 0.1 * s, 0.5 * (hip[1] + ankle[1]) - 0.35, 0.5 * (hip[2] + ankle[2]))
        rig.legs[i] = hip, knee, ankle, toe, lift == 0.0
        rig.arms[i] = rig.world_of_torso((s * 4.3, 0.1, 14.35)), arm[0], arm[1]
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    seat = sd_ellipsoid(rig.Tx, rig.Ty, rig.Tz, 0.0, 0.2, 10.75, 4.35, 3.95, 2.2)
    pants, stripe = seat, np.zeros(rig.X.shape, dtype=bool)
    for hip, knee, ankle, toe, _ in rig.legs:
        foot = sd_capsule(*xyz, *np.add(ankle, (0.0, 0.7, -0.05 - 0.6 * toe[2])), *np.add(ankle, toe), 1.12, 1.2)
        foot = np.maximum(foot, -rig.Z)
        tone = shade(foot, FOOT, t=(0.6, 0.0, -0.6), light=LIGHT)
        # The cleft of the trotter, one voxel wide at the toe.
        cleft = (np.abs(rig.X - ankle[0] - toe[0]) < 0.3) & (rig.Y < ankle[1] + toe[1] - 0.55)
        col = put(col, foot <= 0, put(tone, cleft, P["SALMON_SH"]))

        shin = sd_capsule(*xyz, *knee, *ankle, 1.9, 1.62)
        leg = smin(sd_capsule(*xyz, *hip, *knee, 2.1, 1.95), shin, 0.35)
        t = Rig.along(*xyz, knee, np.add(ankle, (0.0, 0.0, 0.2)))
        pants = smin(pants, np.maximum(leg, 1.6 * (t - 1.0)), 0.3)
        centre = hip[0] + (ankle[0] - hip[0]) * np.clip((hip[2] - rig.Z) / (hip[2] - ankle[2]), 0, 1)
        stripe |= (np.abs(rig.X - centre) < 0.55) & (rig.Z > ankle[2] + 0.9)
    tone = shade(pants, PANTS, t=(0.72, 0.1, -0.35), light=LIGHT)
    # One bright crease per leg, front and back, with the inseam left dark.
    tone = put(tone, stripe & (rig.Tz < 11.0), P["JEAN_MID"])
    tone = put(tone, (np.abs(rig.Tx) < 0.5) & (rig.Tz < 11.0), P["MF_NAVY"])
    rig.col = put(col, pants <= 0, tone)


def _torso(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz - 10.5 + HIP
    ax = np.abs(x)
    belly = 0.5 * np.exp(-((z - 6.3) / 1.8) ** 2)
    shirt = sd_round_box(x, y, z, 0.0, 0.05, 7.2, 4.1 + belly, 3.35 + belly, 2.6, 2.0)
    tone = shade(shirt, SHIRT, t=(0.45, -0.12, -0.6), light=LIGHT)
    tone = put(tone, ax > 3.5, P["NG_3"])   # the folds under the sleeves
    col = put(rig.col, shirt <= 0, tone)

    # High waist: navy between the leather tabs in front, plain behind.
    waist = np.maximum(shirt - 0.3, np.abs(z - 5.4) - 0.75)
    col = put(col, waist <= 0, P["MF_NAVY"])

    # Each brace meets a ring and forks into two tabs in front. Behind it ends in one.
    shell = shirt - 0.42
    front = y < 0.0
    brace = (np.abs(ax - 2.25) < 0.5) & (z > np.where(front, 7.9, 6.9))
    col = put(col, (shell <= 0) & brace, P["MF_NAVY"])
    spread = np.clip((7.8 - z) / 1.2, 0.0, 1.0)
    fork = front & (np.abs(np.abs(ax - 2.25) - 1.05 * spread) < 0.5) & (z > 5.1) & (z <= 7.9)
    tab = ~front & (np.abs(ax - 2.25) < 0.55) & (z > 5.6) & (z <= 6.9)
    leather = put(shade(shell, LEATHER, light=LIGHT), front & (z > 7.2), P["HAT_SH"])
    rig.col = put(col, (shell - 0.12 <= 0) & (shirt > -0.8) & (fork | tab), leather)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        arm = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.25, 1.22), sd_capsule(*xyz, *elbow, *hand, 1.2, 1.02), 0.3)
        fist = sd_ellipsoid(*xyz, *hand, 1.13, 1.2, 1.1)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.75 * s, hand[1] - 0.7, hand[2] + 0.3, 0.5, 0.55, 0.55)
        arm = smin(arm, smin(fist, thumb, 0.2), 0.25)
        tone = shade(arm, SKIN, t=(0.3, -0.1, -0.6), light=LIGHT)
        tone = put(tone, rig.Z < hand[2] - 0.55, P["SNOUT_MID"])
        col = put(col, arm <= 0, tone)
        t = Rig.along(*xyz, shoulder, elbow)
        sleeve = np.maximum(sd_capsule(*xyz, *shoulder, *elbow, 1.6, 1.62), 1.8 * (t - 0.4))
        tone = shade(sleeve, SLEEVE, t=(0.55, 0.0, -0.5), light=LIGHT)
        col = put(col, sleeve <= 0, put(tone, t > 0.2, P["NG_4"]))
    rig.col = col


def _ear(x, y, h, side, swing):
    """A broad leaf folded over at the crown. `swing` throws the tip up and back."""
    out, up = min(swing, 1.0), max(swing, 0.0)
    crest = (side * (5.8 + 0.5 * up), 2.2 + 0.4 * out, 11.4 - 0.2 * up)
    tip = (side * (6.75 + 0.45 * up), 3.7 + 1.8 * out, 7.5 + 1.8 * out)
    return sd_bezier_spike(x, y, h, (side * 3.9, 1.3, 9.9), crest, tip, 1.6, 2.75, 0.8, steps=9,
                           flat_axis=(side * EAR_FACE[0], *EAR_FACE[1:]), flat_scale=1.75)


def _head(rig, p):
    x, y, h = rig.Hx, rig.Hy, rig.Hz - 14.4
    ax = np.abs(x)
    neck = sd_capsule(x, y, h, 0.0, 0.2, -0.8, 0.0, 0.2, 1.5, 2.9)
    col = put(rig.col, neck <= 0, P["SALMON_SH"])

    # A loaf of a head, flat on top and full in the jowls. At eye height the face
    # narrows to a wedge, so each eye lies on a flank seen from front and side.
    plan = np.hypot(x / 6.05, (y - 0.1) / 5.4)
    skull = 5.5 * ((plan ** 2.6 + (np.abs(h - 5.95) / 5.95) ** 2.6) ** (1 / 2.6) - 1.0)
    band = np.exp(-((h - 4.8) / np.where(h > 4.8, 2.7, 2.3)) ** 2)
    skull = np.maximum(skull, (1.05 * band * np.maximum(ax - 0.4, 0.0) - 5.5 - y) / np.sqrt(1 + band * band))
    lift = 0.45 if p.scrunch else 0.0
    snout = sd_ellipsoid(x, y, h, 0.0, -4.2, 2.5 + lift, 2.7, 2.5, 1.6 - 0.2 * lift)
    snout = np.maximum(snout, -6.05 - y)
    head = smin(skull, snout, 0.45)
    ears = np.minimum(_ear(x, y, h, -1, p.ears[0]), _ear(x, y, h, 1, p.ears[1]))

    tone = shade(head, SKIN, t=(0.1, -0.8, -0.93), light=LIGHT)
    tone = put(tone, h < 1.1, P["SNOUT_MID"])
    # The drawing outlines each ear with a dark crease against the skull.
    tone = put(tone, (ears < 0.55) & (h < 10.6), P["SALMON_SH"])
    # Two soft brow folds, and the flushed skin round the outer corner of the eye.
    face = (y < -1.0) & (head > -0.8)
    # The camera looks down, so a level line on the receding flank reads as a
    # scowl. Dropping it outward keeps the drawn, sleepy look.
    level = h + 0.2 * (ax - 1.5)
    tone = put(tone, face & (ax > 0.5) & (ax < 2.9) & (np.abs(level - 8.5) < 0.5), P["SNOUT_MID"])
    tone = put(tone, face & (ax > 2.5) & (ax < 3.6) & (np.abs(level - 5.2) < 1.0), P["SNOUT_MID"])
    disc = (snout < 0.2) & (y < -5.55)
    tone = put(tone, disc, P["SNOUT_MID"])
    nostril = (np.abs(ax - 1.0) < 0.5) & (np.abs(h - 2.5 - lift) < 0.5)
    tone = put(tone, disc & nostril, P["PINK_DEEP"])

    eyes = face & (snout > 0.1) & (ax > 0.5) & (ax < 2.5)
    if p.scrunch:
        # Lids clamp together under a bulge: two short dark folds, and the bridge
        # of the snout crinkles up between them.
        tone = put(tone, eyes & (level > 4.2) & (level < 6.7), P["SNOUT_MID"])
        tone = put(tone, eyes & ((np.abs(level - 6.45) < 0.5) | (np.abs(level - 4.45) < 0.45)), P["SALMON_SH"])
        tone = put(tone, face & (ax < 0.9) & (snout > 0.05) & (np.abs(h - 4.6) < 0.3), P["SALMON_SH"])
    else:
        # Drawn 2 px wide and 3 high: grey, black, grey against the nose, then
        # the white under a heavy pink lid.
        pupil = eyes & (ax < 1.5)
        white = eyes & (ax >= 1.5)
        for low, high, inner, outer in ((4.2, 4.7, "NG_4", "WHITE_HI"), (4.7, 5.2, "EYE_PUPIL", "WHITE_HI"),
                                        (5.2, 6.2, "EYE_PUPIL", "NG_1"), (6.2, 6.7, "NG_4", "SALMON_SH")):
            row = (level > low) & (level <= high)
            tone = put(put(tone, pupil & row, P[inner]), white & row, P[outer])
    # The gloss drawn on the back of the bald crown, on his left.
    gloss = (y > 0) & (np.maximum(np.abs(x - 1.5), np.abs(h - 8.5)) < 1.0)
    tone = put(tone, gloss, P["WHITE_HI"])
    col = put(col, head <= 0, tone)

    tone = shade(ears, SKIN, t=(0.1, -0.3, -0.7), light=LIGHT)
    # The rim of the leaf is where its surface turns away from the flat.
    for s in (-1, 1):
        facing, _ = sdf_light_and_crease(ears, light=(s * EAR_FACE[0], *EAR_FACE[1:]))
        tone = put(tone, (s * x > 0) & (np.abs(facing) < 0.6), P["SNOUT_MID"])
    # Inside of the fold, facing the cheek.
    tone = put(tone, (skull < 0.75) & (h < 9.6), P["SALMON_SH"])
    rig.col = put(col, (ears <= 0) & (head > 0), tone)


def build(char_name, pose_name):
    assert char_name == "oolong"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _torso(rig)
    _arms(rig)
    _head(rig, pose)
    return rig.finish().astype(np.uint8, copy=False)
