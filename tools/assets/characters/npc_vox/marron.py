"""Maron, CharacterDef 87. Joint positions in GBA pixels, facing -Y, her left at +X."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (-6, 0, 0)
    blink: bool = False
    shift: float = 0
    drop: float = 0
    lead: int = 0  # the side whose foot is ahead, or planted while the other passes
    passing: bool = False
    sway: float = 0  # sideways swing at the tips of the hair
    trail: float = 0  # and how far they hang back


def _walk(lead, passing):
    # The hair swings away from the leading foot and is still settling as
    # the other foot passes.
    if passing:
        return Pose(lead=lead, passing=True, shift=0.5 * lead, turn=(1, -2 * lead, lead),
                    look=(-5, 0, -0.6 * lead), sway=-0.35 * lead, trail=0.2)
    return Pose(lead=lead, drop=1, shift=0.2 * lead, turn=(3, 8 * lead, 2 * lead),
                look=(-6, -2 * lead, 0), sway=-1.3 * lead, trail=0.9)


WALK = tuple(f"walk_{i}" for i in range(4))
POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, look=(-4, 3, 0), sway=-0.2),
    **{name: _walk(1 if i < 2 else -1, i % 2 == 1) for i, name in enumerate(WALK)},
}
ANIMATIONS = {0: ("idle_0", "idle_1")}
# Both profiles start with the near foot ahead, so east begins half a cycle on.
DIRECTIONS = {1: (WALK, WALK, WALK, WALK[2:] + WALK[:2])}

SKIN = ramp("SKIN_HI", "SKIN_MID", "SKIN_MID", "SKIN_MID")
SUIT = ramp("A16_HI", "GOLD_HI", "A16_MID", "A16_SH")
HAIR = ramp("CB_HI", "BANDANA_B_MID", "GEM_BLUE", "MINT_SH")


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0, 2.85 - p.drop), torso_rot=p.turn,
                         head_offset=(0, (p.look[0] + 6) * 0.11, 0), head_rot=p.look, grid_pad=(44, 44, 66))
    rig = Rig(data, head_k=0.96)
    for i, s in enumerate((-1, 1)):
        phase = p.lead * s
        lift = 1.7 if p.passing and phase < 0 else 0
        if p.passing:
            stride = 1.9 if phase < 0 else -0.3
        else:
            stride = -3.6 * phase
        heel = 0.7 if phase < 0 and not p.passing else 0
        hip = rig.world_of_torso((1.45 * s, 0, 7.6))
        ankle = (1.45 * s + p.shift * 0.6, stride, 2 + lift + heel)
        knee = (1.55 * s + p.shift * 0.8, 0.5 * stride - 0.5 - 0.7 * lift - 0.4 * p.drop, 6 + 0.35 * lift - 0.4 * p.drop)
        rig.legs[i] = hip, knee, ankle, (0.35 * s, -1.75, -1 - heel), not lift
        shoulder = rig.world_of_torso((3.75 * s, 0, 12.3))
        swing = 0 if p.passing else phase
        elbow = rig.world_of_torso((4.75 * s, 0.4 + 1.5 * swing, 9.7))
        hand = rig.world_of_torso((5.15 * s, -0.4 + 2.5 * swing, 7.2 + 0.3 * abs(swing)))
        rig.arms[i] = shoulder, elbow, hand
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    for hip, knee, ankle, toe, _ in rig.legs:
        leg = smin(sd_capsule(*xyz, *hip, *knee, 1.45, 1.22), sd_capsule(*xyz, *knee, *ankle, 1.22, 1.02), 0.1)
        tip = np.add(ankle, toe)
        back = np.add(ankle, (0, 0.45, toe[2] + 0.1))
        foot = sd_capsule(*xyz, *back, *tip, 1.02, 1.08)
        d = np.maximum(smin(leg, foot, 0.35), -rig.Z)
        color = shade(d, SKIN, t=(0.93, 0, -0.5), light=(0, -0.8, 0.6))
        color = put(color, rig.Z < tip[2] - 0.5, P["SKIN_SHADE"])
        rig.col = put(rig.col, d <= 0, color)


def _body(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    neck = sd_capsule(x, y, z, 0, 0, 12.5, 0, 0, 15.5, 1.5)
    rig.col = put(rig.col, neck <= 0, P["SKIN_SHADE"])
    body = sd_round_box(x, y, z, 0, 0, 10.6, 3.2, 2.15, 3.3, 1.1)
    color = shade(body, SKIN, t=(0.93, 0, -0.5), light=(0, -0.8, 0.6))
    # A plain suit: round neck, wide straps, lower at the back under the hair.
    neckline = np.where(y < 0, 12.9 + 0.35 * ax**2, 10.6 + 0.5 * ax**2)
    suit = (z < neckline) & (z > 7.2 + 0.25 * ax)
    cloth = shade(body, SUIT)
    cloth = put(cloth, (ax > 1.2) & (np.abs(y) > 1.2), P["GOLD_HI"])
    cloth = put(cloth, (ax > 2.4) | (z > neckline - 0.5) | (z < 7.75 + 0.25 * ax), P["A16_MID"])
    rig.col = put(rig.col, body <= 0, put(color, suit, cloth))


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        arm = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.2, 1.05), sd_capsule(*xyz, *elbow, *hand, 1.05, 0.92), 0.3)
        palm = sd_round_box(*xyz, *hand, 1.05, 1.1, 1.2, 0.75)
        thumb = sd_ellipsoid(*xyz, hand[0] - s * 0.8, hand[1] - 0.65, hand[2] + 0.4, 0.55, 0.6, 0.65)
        d = smin(arm, smin(palm, thumb, 0.2), 0.25)
        rig.col = put(rig.col, d <= 0, shade(d, SKIN, t=(0.93, 0, -0.5), light=(0, -0.8, 0.6)))


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    mask, color, _ = chibi_head(x, y, z, RAMPS["skin"], ears=False, wide=0.95)
    # One eye bends around a bevel, so every yaw sees one pupil per side.
    plane = -5.6 + 0.68 * ax - 0.39 * np.maximum(ax - 2.45, 0)
    nose = sd_ellipsoid(x, y, z, 0, -5.2, 17, 0.6, 0.85, 0.6)
    mask = (mask & (y >= plane - 0.35 * np.clip(17.2 - z, 0, 1.8))) | (nose <= 0)
    color = put(color, (y < plane + 1.1) & (z > 14.9), P["SKIN_HI"])
    # Front rows 10-13, two voxels per pixel: a one-pixel gap at the centre,
    # iris, white, then the outer lash one row lower.
    u = ax * rig.head_k
    # The bevel lifts the outer lash when seen from above, so drop it to look level.
    v = (z - 16.4) * rig.head_k + 0.2 * (u - 1.5)
    lash = v + 0.16 * np.minimum(u - 1.5, 1) - 3
    skim = y < plane + 0.75
    front = skim & (u >= 0.5) & (u < 2.5)
    wing = skim & (u >= 2.5) & (u < 3.5)
    if p.blink:
        lid = (front & (lash >= -2.8) & (lash < -1.7)) | (wing & (lash >= -2.4) & (lash < -1.3))
        color = put(color, lid, P["EYE_PUPIL"])
    else:
        eye = front & (v >= 0.25) & (lash < 0)
        iris = eye & (u < 1.5)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, eye & (v >= 2), P["EYE_WHITE_S"])
        color = put(color, iris, P["JEAN_HI"])
        color = put(color, iris & (v >= 0.9) & (v < 2.1), P["EYE_PUPIL"])
        lid = (front & (lash >= 0) & (lash < 1.1 - 0.4 * np.clip(u - 1.2, 0, 1))) | (wing & (lash >= -0.6) & (lash < 0.5))
        color = put(color, lid, P["EYE_PUPIL"])
    mouth = (y < -3.8) & (ax < 1) & (np.abs(z - 15.6) < 0.27)
    color = put(color, mouth, P["MOUTH"])
    rig.col = put(rig.col, mask, color)


def _hair(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    # The length swings from the crown down, late against the head.
    fall = np.clip((21.5 - z) / 10, 0, 1.1)
    x = x - p.sway * fall**1.3
    y = y - p.trail * fall**1.3
    ax = np.abs(x)
    # Two lobes meet at a part left of centre, grooved toward the ends.
    groove = 0.16 * np.cos(9 * np.arctan2(x - 0.8, y - 0.3)) * np.clip((27.4 - z) / 3, 0, 1)
    crown = smin(sd_ellipsoid(x, y, z, -1.25, 0.3, 21.6, 5.05, 5.9, 6.2),
                 sd_ellipsoid(x, y, z, 2.05, 0.3, 21.5, 4.25, 5.7, 6), 0.35) + groove
    # A straight curtain down to the lower back. Its hem climbs toward the
    # cheeks, so the arms show in profile.
    strand = np.cos(2.6 * x + 0.3 * y)
    back = y - 0.9 * fall
    radius = 6.1 + 0.12 * strand
    hem = 12.6 + 0.35 * strand + 0.28 * np.clip(3.5 - y, 0, 4.5)
    curtain = np.maximum(np.hypot(x, back - 0.4) - radius, np.maximum(hem - z, z - 22))
    curtain = np.maximum(curtain, -0.9 - back)
    d = smin(crown, curtain, 0.6)
    # Clear the face. Her left temple shows higher than the right.
    brow = 20.7 + 1.3 * np.clip(1.6 - np.abs(x - 3), 0, 1)
    d = np.maximum(d, np.minimum(brow - z, -1.1 - y))
    for root, tip, r in (
        (-3.6, (-5, -1.7, 17.4), 0.6),
        (-1.8, (-3, -4.5, 21.3), 0.6),
        (-0.4, (-1, -5.4, 21.5), 0.6),
        (0.9, (1, -5.4, 21.7), 0.5),
        (3.6, (5, -1.6, 17.2), 0.6),
    ):
        lock = sd_capsule(x, y, z, root, -3.3 + 0.12 * root**2, 24.6, *tip, 1.8, r)
        d = smin(d, lock, 0.25)
    color = shade(d, HAIR, t=(-0.1, -0.75, -0.95), curv_k=0.5)
    color = put(color, (y > 1) & (z < 24), P["CB_HI"])
    # Strands gather at the ends into the darker blues of the drawing.
    across = np.where(y > 3.2, x, back)
    line = np.abs(np.sin(1.4 * across + 0.2))
    low = (y > -1.3) & (z < 22)
    color = put(color, low & (line < 0.5) & (z < 19 + 1.5 * np.sin(across)), P["GEM_BLUE"])
    color = put(color, low & ((z < hem + 0.7) | ((line < 0.22) & (z < 16))), P["MINT_SH"])
    # Dark gaps between the fringe locks, longest next to the part.
    bangs = y < -1.3
    color = put(color, bangs & (z < 22.6 + 0.8 * np.sin(1.9 * x)), P["GEM_BLUE"])
    for gx, top in ((-4.6, 22), (-2.4, 22.6), (-0.4, 24), (1.8, 23), (3.9, 23.2)):
        color = put(color, bangs & (np.abs(x - gx - 0.12 * gx * (22 - z) / 3) < 0.4) & (z < top), P["MINT_SH"])
    # Strands fan out from the part and thin toward the top.
    fan = np.abs(np.sin(4.5 * np.arctan2(x - 0.8, y - 0.3) + 0.6))
    color = put(color, (z > 22.4) & (z < 26.8) & (fan < 0.055 * (27.4 - z)), P["GEM_BLUE"])
    # A few square glints on each side of the crown, brightest on her right.
    for gx, gz, w in ((-2.6, 26.1, 0.55), (-3.2, 24.9, 0.95), (0.6, 25.1, 0.5), (3.1, 25.8, 0.5)):
        color = put(color, (np.abs(x - gx) < w) & (np.abs(z - gz) < 0.6) & (np.abs(y) > 2.8), P["WHITE_HI"])
    for gy, gz in ((-2.2, 25.1), (0.2, 25.8), (2.4, 25.1)):
        color = put(color, (np.abs(y - gy) < 0.5) & (np.abs(z - gz) < 0.6) & (ax > 3.4), P["WHITE_HI"])
    rig.col = put(rig.col, d <= 0, color)


def build(char_name, pose_name):
    assert char_name == "marron"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig)
    _body(rig)
    _arms(rig)
    _face(rig, pose)
    _hair(rig, pose)
    return rig.finish()
