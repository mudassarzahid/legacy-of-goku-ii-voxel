"""Dende, CharacterDef 36. Joint positions are in GBA pixels, facing -Y, his left at +X.

Small Namekian child (~24 px tall, half head) in a white long-sleeved robe,
purple waist sash, dark red open sleeveless vest/over-robe, and brown shoes.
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

# Palette ramps matched to CID 36's ROM LUT entries.
_SKIN = ramp("PIC_HI", "PIC_MID", "PIC_SH", "CG_SH")
_ROBE = ramp("WHITE_HI", "NG_1", "BOAR_GREY", "NG_3")
_SASH = ramp("FP_MID", "FP_MID", "FP_SH", "FP_DEEP")
_VEST = ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_DEEP")
_SHOE = ramp("BOOT_MID", "BOOT_MID", "BOOT_SH", "BOOT_SOLE")
# Overhead symmetric light keeps the smooth green egg skull bright from every angle.
_HEAD_LIGHT = (0.0, -0.14, 0.990)
_BODY_LIGHT = (0.0, -0.20, 0.980)


@dataclass(frozen=True)
class Pose:
    rise: float = 0.0
    shift: float = 0.0
    turn: tuple = (0.0, 0.0, 0.0)
    look: tuple = (0.0, 0.0, 0.0)
    right: tuple = ((-4.70, 1.05, 7.45), (-4.85, 1.00, 5.10))
    left: tuple = ((4.70, 1.05, 7.45), (4.85, 1.00, 5.10))
    lead: int = 0          # +1: left (+X) foot forward; -1: right (-X) foot forward
    passing: bool = False
    blink: bool = False
    sway: float = 0.0      # lateral vest/robe swing (+X)
    flare: float = 0.0     # lower vest hem swing during quick steps
    ant: float = 0.0       # vertical antenna bounce lagging body motion


def _walk(lead, passing):
    """Quick small child steps with opposite arm swing and lagging vest sway."""
    if passing:
        return Pose(
            rise=0.0,
            shift=0.30 * lead,
            turn=(1.5, 3.0 * lead, 1.5 * lead),
            look=(0.0, -1.5 * lead, -1.0 * lead),
            right=((-4.70, 0.85 - 0.55 * lead, 7.50), (-4.85, 0.80 - 0.90 * lead, 5.20)),
            left=((4.70, 0.85 + 0.55 * lead, 7.50), (4.85, 0.80 + 0.90 * lead, 5.20)),
            lead=lead,
            passing=True,
            sway=0.55 * lead,
            flare=0.25,
            ant=-0.20,
        )
    # Contact stride drops ~1 pixel (ROM anim 1 frames 0 & 2: h=23 vs idle h=24).
    # Forward arm reaches low & ahead; back arm tucks slightly inward and swings higher behind the vest.
    fwd = (4.60, -0.75, 6.95), (4.35, -2.65, 4.30)
    back = (4.50, 2.15, 7.65), (4.55, 3.20, 5.75)
    arms = [
        ((s * e[0], e[1], e[2]), (s * h[0], h[1], h[2]))
        for s in (-1, 1)
        for e, h in ((back if s == lead else fwd),)
    ]
    return Pose(
        rise=-0.85,
        shift=0.15 * lead,
        turn=(4.0, 9.0 * lead, -2.0 * lead),
        look=(-2.0, -3.5 * lead, 1.0 * lead),
        right=arms[0],
        left=arms[1],
        lead=lead,
        passing=False,
        sway=-1.05 * lead,
        flare=0.70,
        ant=0.28,
    )


_IDLE = Pose()
# Gentle attentive blink: feet planted, subtle hand/antenna settle, identical outer bounds to idle_0.
_BLINK = Pose(
    rise=0.0,
    turn=(0.0, 0.0, 0.0),
    look=(0.0, 0.0, 0.0),
    right=((-4.70, 0.75, 7.40), (-4.80, 0.50, 5.05)),
    left=((4.70, 0.75, 7.40), (4.80, 0.50, 5.05)),
    blink=True,
    ant=-0.22,
)

POSES = {
    "idle_0": _IDLE,
    "idle_1": _BLINK,
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}

_STRIDE = ("walk_0", "walk_1", "walk_2", "walk_3")
_OPPOSITE = ("walk_2", "walk_3", "walk_0", "walk_1")

ANIMATIONS = {
    0: ("idle_0", "idle_1"),
}
# Left foot leads first facing south and east; right foot leads first facing north and west.
DIRECTIONS = {
    1: (_STRIDE, _OPPOSITE, _OPPOSITE, _STRIDE),
}


def _rig(p):
    # Offset torso pivot from 10.5 to 6.5 and head pivot to 11.0 so z = Tz - 4.0 is world Z.
    data = _default_pose(
        torso_offset=(p.shift, 0.0, -4.0 + p.rise),
        torso_rot=p.turn,
        head_rot=p.look,
        grid_pad=(42, 42, 56),
    )
    rig = Rig(data, neck_up=0.6)
    for i, (s, arm) in enumerate(((-1, p.right), (1, p.left))):
        phase = p.lead * s
        if p.lead == 0:
            stride, lift, roll = 0.0, 0.0, 0.0
        elif p.passing:
            stride = 0.55 * phase
            lift = 1.25 if phase < 0 else 0.0
            roll = 0.45 if phase < 0 else 0.0
        else:
            stride = 2.55 * phase
            lift = 0.0
            roll = 0.45 if phase < 0 else 0.0
        hip = rig.world_of_torso((s * 1.90, 0.25, 5.5 + 4.0))
        ankle = (s * (2.60 if p.lead else 2.85), 0.15 - stride + 0.45 * lift, 1.30 + lift + roll)
        knee = (
            0.5 * (hip[0] + ankle[0]) + 0.15 * s,
            0.5 * (hip[1] + ankle[1]) - 0.55 - 0.5 * lift,
            3.55 + 0.4 * lift + 0.35 * p.rise,
        )
        toe = (s * 0.15, -1.95, -0.25 - 0.5 * roll)
        rig.legs[i] = hip, knee, ankle, toe, (lift == 0.0 and roll == 0.0)
        shoulder = rig.world_of_torso((s * 3.65, 1.00, 9.25 + 4.0))
        rig.arms[i] = shoulder, arm[0], arm[1]
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, grounded in rig.legs:
        # Inner legs stay hidden under the robe and keep lifted shoes attached with zero gaps.
        leg = smin(
            sd_capsule(*xyz, *hip, *knee, 1.40, 1.25),
            sd_capsule(*xyz, *knee, *ankle, 1.25, 1.05),
            0.35,
        )
        col = put(col, leg <= 0, shade(leg, ramp("NG_3", "NG_4", "NG_5", "NG_6"), light=_BODY_LIGHT))
        heel = np.add(ankle, (0.0, 1.05, -0.20))
        tip = np.add(ankle, toe)
        shoe = smin(
            sd_capsule(*xyz, *heel, *tip, 1.32, 1.28),
            sd_ellipsoid(*xyz, ankle[0], ankle[1] - 0.35, ankle[2] + 0.05, 1.38, 1.55, 1.05),
            0.30,
        )
        if grounded:
            shoe = np.maximum(shoe, -rig.Z)
        color = shade(shoe, _SHOE, t=(0.45, 0.02, -0.35), light=_BODY_LIGHT)
        sole_z = 0.55 if grounded else min(heel[2], tip[2]) - 0.65
        color = put(color, rig.Z < sole_z, P["BOOT_SOLE"])
        col = put(col, shoe <= 0, color)
    rig.col = col


def _robe_and_vest(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz - 4.0
    ax = np.abs(x)

    # 1. White long-sleeved inner robe. The front half spans y < -0.75 so profile views (0:W:0)
    # show the white robe & purple sash across the full front half of the body; the chest top
    # rounds gently inward toward the collar so the green chin rests free above it.
    t_skirt = np.clip((6.2 - z) / 4.1, 0.0, 1.0)
    t_top = np.clip((z - 9.0) / 1.65, 0.0, 1.0)
    sx = x - p.sway * 0.40 * t_skirt
    chest_bulge = 0.42 * np.exp(-((z - 8.3) / 1.5) ** 2)
    rx = np.where(y < -0.70, 2.55 + 0.25 * t_skirt, 3.55 + 0.45 * t_skirt)
    ry_f = (3.80 + chest_bulge + (0.15 + 0.30 * p.flare) * t_skirt) * (1.0 - 0.34 * t_top * t_top)
    ry_b = (3.00 + (0.25 + 0.30 * p.flare) * t_skirt) * (1.0 - 0.15 * t_top * t_top)
    ry = np.where(y < 0.0, ry_f, ry_b)
    robe_rad = (np.hypot(sx / rx, y / ry) - 1.0) * 3.2
    robe = np.maximum(robe_rad, np.maximum(2.05 - z, z - 10.65))
    robe_c = shade(robe, _ROBE, t=(0.40, -0.05, -0.48), light=_BODY_LIGHT)
    # Bright white front opening & small upper-back collar crescent (0:S:0 & 0:N:0).
    front_panel = (y < -1.0) & (ax < 2.45)
    robe_c = put(robe_c, front_panel & (z > 7.1) & (z < 9.3), P["WHITE_HI"])
    robe_c = put(robe_c, front_panel & (z > 3.0) & (z < 4.5), P["WHITE_HI"])
    robe_c = put(robe_c, (y > 1.2) & (ax < 2.35) & (z > 8.75) & (z < 10.25), P["WHITE_HI"])
    robe_c = put(robe_c, z < 2.65, P["NG_4"])
    robe_c = put(robe_c, (z > 9.95) & (ax < 3.2), P["NG_3"])
    col = put(rig.col, robe <= 0, robe_c)

    # 2. Purple waist sash hugging the front white robe cleanly up to the red vest opening.
    sash_rad = (np.hypot(sx / (rx + 0.22), y / (ry + 0.24)) - 1.0) * 3.2
    sash = np.maximum(sash_rad, np.abs(z - 5.55) - 1.02)
    sash_mask = (sash <= 0) & (y < -0.60)
    sash_c = shade(sash, _SASH, t=(0.45, 0.05, -0.32), light=_BODY_LIGHT)
    sash_c = put(sash_c, (y < -1.2) & (z > 5.50) & (z < 6.35), P["FP_MID"])
    sash_c = put(sash_c, (z < 4.90) | (z > 6.32), P["FP_DEEP"])
    col = put(col, sash_mask, sash_c)

    # 3. Dark red open vest / plain A-line back drape, widest at its straight slightly-flared hem.
    # The front opening sits back at y = -0.75 so profile views show the white robe & sash in front.
    t_v = np.clip((10.6 - z) / 8.5, 0.0, 1.0)
    vx = x - p.sway * t_v * t_v
    vax = np.abs(vx)
    vy = y - 0.45 * p.flare * t_v * np.where(y > 0.0, 1.0, 0.0)
    vrx = 4.45 + 1.05 * t_v
    vry_b = 3.50 + 0.70 * t_v
    # Superellipse back (p=3.2) creates a flat, straight-draping cloak widest at the hem, not a bulge.
    back_r = (np.power(vax / vrx, 3.2) + np.power(np.maximum(vy, 0.0) / vry_b, 3.2)) ** (1.0 / 3.2) - 1.0
    front_r = (vax / vrx) - 1.0
    outer = np.where(vy >= 0.0, back_r * 3.8, front_r * 3.8)
    inner_rx = vrx - 1.05
    inner_ry = vry_b - 1.05
    back_in = (np.power(vax / inner_rx, 3.2) + np.power(np.maximum(vy, 0.0) / inner_ry, 3.2)) ** (1.0 / 3.2) - 1.0
    inner = np.where(vy >= 0.0, back_in * 3.8, (vax / inner_rx) - 1.0) * 3.8
    shell = np.maximum(outer, -inner)
    shell = np.maximum(shell, np.maximum(2.05 - z, z - 10.75))

    # Open across the front half (vy < -0.75); red front edges flank |x| >= 2.35 at vy = -0.75..0.15.
    front_open = (vy < -0.75) | ((vy < 0.0) & (vax < 2.35))
    # Compact shallow white collar crescent at the back neck (0:N:0), full plain red drape below.
    back_collar = (vy > 0.0) & (z > 8.65) & (((vx / 2.35) ** 2 + ((10.75 - z) / 2.05) ** 2) < 1.0)
    # Armholes centered over the arms (y = 0.05..2.35), keeping red front edge & back shoulders intact.
    armhole = (vax > 3.65) & (vy > 0.05) & (vy < 2.35) & (z > 5.75) & (z < 9.75)
    collar_cut = (z > 10.20) & (vax < 2.40)
    vest_mask = (shell <= 0) & ~front_open & ~back_collar & ~armhole & ~collar_cut

    # Solidify front lapels from shoulder to hem at vy in [-0.75, 0.15] so front view shows full red panels.
    lapel = (
        (vy >= -0.75)
        & (vy <= 0.15)
        & (vax >= 2.35)
        & (vax <= vrx)
        & (z >= 2.05)
        & (z <= 10.70)
        & ~collar_cut
    )
    vest_mask |= lapel

    vest_c = shade(outer, _VEST, t=(0.42, -0.08, -0.52), light=_BODY_LIGHT)
    # Plain, even crimson back drape matching 0:N:0 (bright crimson face, dark hem & outer folds).
    back_panel = (vy > 1.8) & (z > 2.9)
    vest_c = put(vest_c, back_panel, P["BANDANA_DEEP"])
    vest_c = put(vest_c, back_panel & (vax < vrx - 0.80) & (z > 3.0) & (z < 8.6), P["BANDANA_SH"])
    vest_c = put(vest_c, (vy >= -0.75) & (vy < 0.2) & (vax > 2.75) & (z > 3.1), P["BANDANA_SH"])
    vest_c = put(vest_c, (z < 2.90) | ((vy < 0.1) & (vax < 2.75)), P["RED_SH"])
    vest_c = put(vest_c, z < 2.45, P["RED_DEEP"])
    rig.col = put(col, vest_mask, vest_c)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        t_fore = Rig.along(*xyz, elbow, hand)
        cuff = np.add(elbow, 0.58 * np.subtract(hand, elbow))
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.26, 1.24)
        fore = sd_capsule(*xyz, *elbow, *cuff, 1.24, 1.34)
        sleeve = smin(upper, np.maximum(fore, 2.2 * (t_fore - 0.65)), 0.30)
        sl_c = shade(sleeve, _ROBE, t=(0.40, -0.04, -0.48), light=_BODY_LIGHT)
        sl_c = put(sl_c, (t_fore > 0.45) & (fore < upper), P["NG_3"])
        col = put(col, sleeve <= 0, sl_c)

        wrist = np.add(elbow, 0.55 * np.subtract(hand, elbow))
        palm = smin(
            sd_capsule(*xyz, *wrist, *hand, 0.85, 0.98),
            sd_ellipsoid(*xyz, *hand, 1.02, 1.08, 1.06),
            0.25,
        )
        thumb = sd_ellipsoid(*xyz, hand[0] - s * 0.62, hand[1] - 0.46, hand[2] + 0.25, 0.45, 0.48, 0.48)
        palm = smin(palm, thumb, 0.18)
        col = put(col, palm <= 0, shade(palm, _SKIN, t=(0.48, 0.05, -0.35), light=_BODY_LIGHT))
    rig.col = col


def _head(rig, p):
    x, y, h = rig.Hx, rig.Hy, rig.Hz - 14.4
    ax = np.abs(x)

    # Neck joining the collar cleanly beneath the chin.
    neck = sd_capsule(x, y, h, 0.0, 0.15, -1.3, 0.0, 0.10, 1.2, 2.20, 2.10)
    col = put(rig.col, neck <= 0, P["CG_SH"])

    # One single smooth egg skull: widest above the ears (h~7.2), tapering smoothly to the chin/neck
    # with zero horizontal ridge or brim anywhere around the sides or back.
    t_down = np.clip((7.2 - h) / 7.4, 0.0, 1.0)
    taper_x = 1.0 - 0.25 * t_down * t_down
    taper_y = 1.0 - 0.18 * t_down * t_down
    # Smooth C1 front cheek taper (p transitions from 2.0 at sides/back to 1.28 across the front eye
    # band) so the exact same 1px black + 1px white eye reads openly in both front and profile views.
    eye_band = np.exp(-((h - 4.75) / 2.8) ** 2)
    w_front = np.clip(-y / 2.6, 0.0, 1.0)
    p_xy = 2.0 - 0.72 * w_front * w_front * eye_band
    rx = 5.55 * taper_x * (1.0 - 0.08 * eye_band * w_front * w_front)
    ry = 5.15 * taper_y
    ex = x / rx
    ey = (y - 0.35) / ry
    eh = (h - 6.25) / 6.20
    xy_norm = np.power(np.power(np.abs(ex), p_xy) + np.power(np.abs(ey), p_xy), 1.0 / p_xy)
    head = (np.hypot(xy_norm, eh) - 1.0) * 5.2

    # Soft stubby button nose sticking ~1 px ahead of the profile eye (0:W:0).
    nose = sd_ellipsoid(x, y, h, 0.0, -5.05, 4.15, 0.68, 0.76, 0.62)
    head = smin(head, nose, 0.34)

    # Two short thin antennae (~1 px thick) rising from the forehead, clearly visible ahead of the
    # face in profile and bending forward into a small round tip.
    ant_z = p.ant
    ant_pts = (
        (1.55, -3.95, 7.65 + ant_z * 0.25),
        (1.85, -5.20, 8.20 + ant_z * 0.65),
        (2.00, -5.80, 6.95 + ant_z),
    )
    ant_r = smin(
        sd_bezier_spike(x, y, h, *((-px, py, pz) for px, py, pz in ant_pts), 0.48, 0.42, 0.38, steps=8),
        sd_ellipsoid(x, y, h, -ant_pts[2][0], ant_pts[2][1], ant_pts[2][2], 0.52, 0.52, 0.52),
        0.14,
    )
    ant_l = smin(
        sd_bezier_spike(x, y, h, *ant_pts, 0.48, 0.42, 0.38, steps=8),
        sd_ellipsoid(x, y, h, ant_pts[2][0], ant_pts[2][1], ant_pts[2][2], 0.52, 0.52, 0.52),
        0.14,
    )
    ants = np.minimum(ant_r, ant_l)
    head = smin(head, ants, 0.14)

    # Sculpted pointed Namekian ears seated neatly below the widest dome (0:S:0 & 0:W:0).
    ear_r = smin(
        sd_capsule(x, y, h, -4.95, 0.85, 3.85, -5.45, 1.40, 5.40, 1.15, 1.00),
        sd_bezier_spike(x, y, h, (-5.00, 0.90, 4.60), (-5.95, 1.60, 5.60), (-6.65, 2.25, 6.35), 1.28, 0.95, 0.46, steps=7),
        0.30,
    )
    ear_l = smin(
        sd_capsule(x, y, h, 4.95, 0.85, 3.85, 5.45, 1.40, 5.40, 1.15, 1.00),
        sd_bezier_spike(x, y, h, (5.00, 0.90, 4.60), (5.95, 1.60, 5.60), (6.65, 2.25, 6.35), 1.28, 0.95, 0.46, steps=7),
        0.30,
    )
    all_head = smin(head, np.minimum(ear_r, ear_l), 0.25)

    # Pure smooth overhead shading (no curvature band): light green top blending softly to mid green.
    ndl, _ = sdf_light_and_crease(all_head, light=_HEAD_LIGHT)
    hc = cel_ramp_4(ndl, *_SKIN, t_hi=0.46, t_mid=-0.52, t_sh=-0.88)
    hc = put(hc, (h < 0.55) & (y < 1.2), P["PIC_SH"])
    inner_ear = (ax > 5.30) & (y < 1.45) & (h > 4.15) & (h < 5.75)
    hc = put(hc, inner_ear, P["PIC_SH"])

    # Raised, open upright child eyes leaving two clear rows of green chin/mouth below (0:S:0 & 0:W:0).
    # Exact 1 px black pupil (|x|=0.55..1.65) + 1 px white sclera (|x|=1.65..2.65), excluding antennae.
    front = (all_head <= 0) & (ants > 0.35) & (y < -2.0) & (ax > 0.55) & (ax < 2.65)
    eye_h = h + 0.36 * (4.75 + y)
    if p.blink:
        lid = front & (eye_h >= 3.85) & (eye_h <= 5.95)
        hc = put(hc, lid, P["PIC_HI"])
        arc = 4.05 + 0.14 * (ax - 1.60) ** 2
        crease = front & (np.abs(eye_h - arc) < 0.34)
        hc = put(hc, crease, P["PIC_SH"])
    else:
        eye = front & (eye_h >= 3.60) & (eye_h <= 6.50)
        pupil = eye & (ax < 1.65) & (eye_h <= 6.18)
        hc = put(hc, eye, P["EYE_WHITE"])
        hc = put(hc, eye & (eye_h > 6.12) & (ax >= 1.95), P["NG_2"])
        hc = put(hc, pupil, P["EYE_PUPIL"])

    # Subtle gentle mouth line cleanly between eyes and chin.
    mouth = (y < -3.4) & (ax < 0.72) & (np.abs(h - 2.20) < 0.22)
    hc = put(hc, mouth, P["PIC_SH"])

    rig.col = put(col, all_head <= 0, hc)


def build(char_name, pose_name):
    assert char_name == "dende"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _robe_and_vest(rig, p)
    _arms(rig)
    _head(rig, p)
    return rig.finish().astype(np.uint8, copy=False)
