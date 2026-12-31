"""Dr. Brief and his shoulder cat Scratch (CharacterDef 41). Pixels, facing -Y, left at +X."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    sdf_light_and_crease,
    smin,
)

_COAT = ramp("WHITE_HI", "WHITE_HI", "NG_1", "NG_2")
_PANTS = ramp("NG_5", "NG_6", "DARK_SH", "DARK_DEEP")
_SANDAL = ramp("BROWN_MID", "BROWN_SH", "BROWN_DEEP", "DARK_DEEP")
_CAT = ramp("DARK_SH", "DARK_DEEP", "HAIR_BASE", "HAIR_DEEP")
_STACHE = ramp("FW_1", "FW_2", "FW_3", "FW_3")

# 14 overlapping tapered Bezier locks radiating outward from the top center parting:
# (p0, p1, p2, r0, r1, r2). Thick enough to overlap smoothly across the upper mop
# while breaking into uneven zigzag tips, wide floppy sides, a forward-jutting brow
# fringe in profile, and a pointed nape behind exposing the coat collar on both sides.
_HAIR_LOCKS = (
    # Front & temple fringe (5 overlapping locks; shorter center-left lock leaves forehead peek)
    ((-1.3, -0.4, 26.6), (-5.4, -1.3, 24.0), (-7.0, -1.5, 21.0), 2.1, 1.85, 0.94),
    ((-1.1, -1.7, 26.6), (-4.0, -4.4, 23.7), (-4.5, -4.6, 20.1), 2.05, 1.76, 0.9),
    ((-0.8, -2.2, 26.5), (-1.4, -5.6, 23.6), (-0.9, -6.2, 19.9), 2.05, 1.78, 0.88),
    ((0.9, -2.1, 26.5), (1.7, -5.4, 23.9), (1.8, -5.6, 20.8), 2.0, 1.72, 0.85),
    ((1.2, -1.6, 26.6), (4.0, -4.2, 23.9), (4.4, -4.3, 20.5), 2.0, 1.7, 0.86),
    # Wide floppy side locks (wider at z=21..23 than at the crown; lifted slightly above cat ears)
    ((1.3, -0.3, 26.6), (5.2, -1.1, 24.1), (6.5, -1.2, 21.4), 2.05, 1.78, 0.9),
    ((-1.4, 0.9, 26.5), (-5.8, 1.2, 23.4), (-6.8, 1.7, 20.6), 2.15, 1.85, 0.94),
    ((1.4, 0.9, 26.5), (5.5, 1.2, 23.5), (6.3, 1.8, 21.1), 2.1, 1.8, 0.9),
    ((-1.4, 2.0, 26.3), (-4.9, 3.6, 22.8), (-4.5, 4.1, 19.4), 2.05, 1.74, 0.86),
    ((1.4, 2.0, 26.3), (4.7, 3.6, 22.8), (4.3, 4.1, 19.5), 2.05, 1.74, 0.86),
    # Rear locks converging cleanly to a pointed nape, leaving the white collar visible on both sides
    ((-1.1, 2.5, 26.2), (-3.4, 5.0, 22.4), (-2.1, 4.8, 18.0), 2.05, 1.7, 0.84),
    ((1.1, 2.5, 26.2), (3.4, 5.0, 22.4), (2.1, 4.8, 18.0), 2.05, 1.7, 0.84),
    ((-0.7, 2.8, 26.0), (-1.4, 5.5, 21.7), (-0.45, 4.5, 16.3), 1.98, 1.62, 0.78),
    ((0.7, 2.8, 26.0), (1.4, 5.5, 21.7), (0.45, 4.5, 16.3), 1.98, 1.62, 0.78),
)


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    turn: tuple = (0, 0, 0)
    look: tuple = (-4, 0, 0)
    rise: float = 0.0
    shift: float = 0.0
    lead: int = 0
    passing: bool = False
    sway: float = 0.0
    coat_flare: float = 0.0
    cat_bob: float = 0.0
    cat_yaw: float = 0.0
    tail_mid: tuple = (6.7, 5.25, 13.1)
    tail_tip: tuple = (7.65, 7.1, 15.5)


def _walk(lead, passing):
    """`lead` is -1 when the right foot leads, +1 when the left foot leads."""
    if passing:
        return Pose(
            lead=lead, passing=True, rise=0.85, shift=-0.35 * lead,
            turn=(1.5, -2.5 * lead, 0.8 * lead), look=(-3, 0, -0.8 * lead),
            sway=-0.35 * lead, coat_flare=0.25, cat_bob=-0.45, cat_yaw=-0.08 * lead,
            tail_mid=(6.65 + 0.15 * lead, 5.35, 13.95),
            tail_tip=(7.65 + 0.15 * lead, 7.2, 16.45),
        )
    curl = -0.6 if lead < 0 else 0.55
    return Pose(
        lead=lead, rise=-0.25, shift=-0.12 * lead,
        turn=(3.0, -6.0 * lead, -1.2 * lead), look=(-4.5, 1.5 * lead, 0.8 * lead),
        sway=0.75 * lead, coat_flare=0.75, cat_bob=0.52, cat_yaw=0.14 * lead,
        tail_mid=(6.8 + 0.15 * lead, 5.45 - 0.35 * curl, 12.8 + 0.55 * curl),
        tail_tip=(7.65 - 0.15 * lead, 7.25 - 0.65 * curl, 14.6 + 1.2 * curl),
    )


POSES = {
    "idle_0": Pose(),
    # Synchronized blink (Dr. Brief + Scratch) and an upward tail curl within identical idle bounds.
    "idle_1": Pose(
        blink=True, turn=(0, 0, 0), look=(-4, 0, 0),
        cat_bob=-0.1, tail_mid=(6.85, 5.75, 14.1), tail_tip=(7.65, 7.1, 16.95),
    ),
    "walk_0": _walk(-1, False),
    "walk_1": _walk(-1, True),
    "walk_2": _walk(1, False),
    "walk_3": _walk(1, True),
}

_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
_WALK_W = ("walk_2", "walk_3", "walk_0", "walk_1")
ANIMATIONS = {0: ("idle_0", "idle_1")}
# West profile leads with the near (left) foot and swings the near arm back on f0.
DIRECTIONS = {1: (_WALK, _WALK, _WALK_W, _WALK)}


def _rig(p):
    data = _default_pose(
        torso_offset=(p.shift, 0.0, 0.75 + p.rise),
        torso_rot=p.turn, head_rot=p.look, grid_pad=(48, 48, 70),
    )
    rig = Rig(data, head_k=1.0)
    for i, s in enumerate((-1, 1)):
        phase = p.lead * s
        lift = 1.2 if p.passing and phase < 0 else 0.0
        stride = (-0.45 * phase if p.passing else -2.35 * phase) if p.lead else 0.0
        roll = 0.55 if phase < 0 and not p.passing else 0.0
        hip = rig.world_of_torso((s * 1.85, 0.0, 7.4))
        width = 2.5 if p.lead else 2.6
        ankle = (s * width, 0.25 + stride + 0.4 * lift, 1.85 + lift + roll)
        knee = (
            s * (width - 0.1) + 0.25 * p.shift,
            ankle[1] * 0.5 - 0.45 - 0.8 * lift,
            4.8 + 0.5 * lift + 0.3 * p.rise,
        )
        toe = (s * 0.2, -1.85, -0.85 - roll)
        rig.legs[i] = hip, knee, ankle, toe, not lift and not roll

        shoulder = rig.world_of_torso((s * 4.3, 0.0, 12.6))
        if p.lead and not p.passing:
            elbow = rig.world_of_torso((s * 5.15, 0.95 * phase, 9.95))
            hand = rig.world_of_torso((s * 5.15, 2.25 * phase + 0.2, 7.75 + 0.2 * abs(phase)))
        elif p.passing:
            elbow = rig.world_of_torso((s * 5.2, -0.25 * phase, 10.0))
            hand = rig.world_of_torso((s * 5.25, -0.6 * phase + 0.2, 7.65))
        else:
            elbow = rig.world_of_torso((s * 5.25, 0.2, 10.1))
            hand = rig.world_of_torso((s * 5.3, 0.35 + (0.1 if p.blink else 0.0), 7.65))
        rig.arms[i] = shoulder, elbow, hand
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, grounded in rig.legs:
        thigh = sd_capsule(*xyz, *hip, *knee, 1.85, 1.72)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.72, 1.56)
        pants = np.maximum(smin(thigh, shin, 0.35), ankle[2] + 0.55 - rig.Z)
        col = put(col, pants <= 0, shade(pants, _PANTS, light=(0.0, -0.5, 0.86), t=(0.48, -0.05, -0.45)))

        heel = np.add(ankle, (0.0, 0.85, -0.75))
        tip = np.add(ankle, toe)
        sandal = smin(
            sd_capsule(*xyz, *heel, *tip, 1.48, 1.44),
            sd_ellipsoid(*xyz, ankle[0], ankle[1] - 0.15, ankle[2] - 0.45, 1.62, 1.8, 1.08),
            0.25,
        )
        if grounded:
            sandal = np.maximum(sandal, -rig.Z)
        t_foot = Rig.along(*xyz, heel, tip)
        sole_z = tip[2] + (heel[2] - tip[2]) * np.clip(1.0 - t_foot, 0.0, 1.0) - 0.28
        color = shade(sandal, _SANDAL, light=(0.0, -0.5, 0.86), t=(0.45, -0.05, -0.5))
        sock = (rig.Z >= sole_z + 0.25) & (rig.Z <= sole_z + 1.38) & (t_foot > 0.08) & (t_foot < 0.92)
        color = put(color, sock, P["WHITE_MID"])
        color = put(color, sock & (rig.Z < sole_z + 0.65), P["NG_2"])
        strap = (rig.Z > sole_z + 1.22) & (t_foot > 0.16) & (t_foot < 0.78)
        color = put(color, strap, P["BROWN_SH"])
        color = put(color, strap & (rig.Z > sole_z + 1.65), P["BROWN_MID"])
        color = put(color, rig.Z < sole_z + 0.25, P["DARK_DEEP"])
        col = put(col, sandal <= 0, color)
    rig.col = col


def _coat(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)

    neck = sd_capsule(x, y, z, 0.0, -0.1, 12.6, 0.0, -0.1, 14.9, 1.95, 1.65)
    col = put(rig.col, neck <= 0, P["SKIN_W_SHADE"])

    core = sd_round_box(x, y, z, 0.0, -0.3, 9.5, 3.3, 2.75, 4.15, 1.0)
    tie_bar = sd_round_box(x, y, z, 0.0, -2.55, 11.2, 0.72, 0.85, 1.45, 0.35)
    core = smin(core, tie_bar, 0.25)
    inner = shade(core, _PANTS, light=(0.0, -0.6, 0.8), t=(0.55, 0.0, -0.45))
    front = y < -1.1
    inner = put(inner, front & (z > 9.9), P["NG_1"])
    inner = put(inner, front & (z > 12.25) & (ax < 1.2), P["SKIN_W_SHADE"])
    belt = front & (z >= 8.85) & (z <= 9.95)
    inner = put(inner, belt, P["BROWN_SH"])
    inner = put(inner, belt & (ax < 0.65), P["BROWN_MID"])
    tie = front & (ax < 0.72) & (z >= 9.95) & (z <= 12.45)
    inner = put(inner, tie, P["CYAN_HAIR_HI"])
    inner = put(inner, tie & (z > 11.35), P["PLASMA_MID"])
    col = put(col, core <= 0, inner)

    # Long white lab coat with continuous hem swing and a gentle A-line back slope so
    # overhead lighting catches +Z steps and keeps the back luminous white.
    t_hem = np.clip((11.2 - z) / 6.4, 0.0, 1.0) ** 1.15
    front_blend = np.clip(-y / 2.2, -1.0, 1.0)
    side_blend = np.tanh(x / 1.7)
    back_drape = np.where(y > 0.5, 0.3 * np.exp(-((ax - 1.35) / 1.25) ** 2) - 0.16 * np.exp(-(x / 0.55) ** 2), 0.0)
    back_slope = np.where(y > 0.5, 0.68 * t_hem, 0.0)
    cy = y + p.coat_flare * t_hem * 0.45 * front_blend - side_blend * p.sway * 0.55 * t_hem - back_drape - back_slope
    cx = x - p.sway * 0.28 * t_hem
    coat = sd_round_box(cx, cy, z, 0.0, 0.08, 9.35, 4.12 + 0.22 * t_hem, 2.82 + 0.22 * t_hem, 4.7, 0.92)
    shoulders = sd_round_box(x, y, z, 0.0, 0.1, 13.0, 4.75, 2.75, 1.35, 0.85)
    collar = sd_round_box(x, y, z, 0.0, 0.7, 14.1, 3.65, 2.45, 0.9, 0.55)
    perch = sd_ellipsoid(x, y, z, 4.65, 0.45, 13.35, 1.6, 1.85, 1.0)
    coat = smin(smin(smin(coat, shoulders, 0.45), collar, 0.35), perch, 0.35)

    split = (y < -1.45) & (ax < 0.82 + 0.1 * np.clip(10.0 - z, 0.0, 3.0))
    mask = (coat <= 0) & ~split & (z >= 4.7)

    color = shade(coat, _COAT, light=(0.0, -0.05, 0.99), t=(0.15, -0.35, -0.75), curv_k=0.25)
    # Bright snow-white back center with a soft vertical center fold and grey only at the edges.
    back = y > 1.3
    color = put(color, back, P["WHITE_HI"])
    color = put(color, back & (ax > 2.95), P["NG_2"])
    color = put(color, back & (ax > 3.55), P["NG_3"])
    color = put(color, back & (ax < 0.48) & (z < 11.4) & (z > 5.3), P["NG_1"])
    color = put(color, back & (ax < 0.28) & (z < 7.0), P["NG_2"])
    color = put(color, back & (np.abs(z - 12.7) < 0.25) & (ax > 2.0), P["NG_2"])
    lapel = (y < -1.55) & (ax >= 0.72) & (ax < 1.35)
    color = put(color, lapel, P["NG_3"])
    color = put(color, (y < -1.55) & (ax > 3.25) & (z < 12.2), P["NG_2"])
    color = put(color, z < 5.3, P["NG_3"])
    color = put(color, (x > 2.8) & (z > 12.55) & (y > -1.0), P["NG_3"])
    rig.col = put(col, mask, color)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        cuff = np.add(elbow, 0.68 * np.subtract(hand, elbow))
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.46, 1.38)
        fore = sd_capsule(*xyz, *elbow, *cuff, 1.38, 1.34)
        sleeve = smin(upper, fore, 0.32)
        t = Rig.along(*xyz, elbow, hand)
        scol = shade(sleeve, _COAT, light=(0.0, -0.2, 0.98), t=(0.25, -0.25, -0.7))
        scol = put(scol, (t > 0.54) & (fore < upper), P["NG_3"])
        col = put(col, sleeve <= 0, scol)

        fist = sd_round_box(*xyz, *hand, 1.24, 1.2, 1.26, 0.74)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.85 * s, hand[1] - 0.55, hand[2] + 0.35, 0.58, 0.58, 0.64)
        hand_d = smin(fist, thumb, 0.22)
        col = put(col, hand_d <= 0, shade(hand_d, RAMPS["skin_w"], light=(0.0, -0.5, 0.86), t=(0.45, -0.05, -0.45)))
    rig.col = col


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    mask, _, _ = chibi_head(x, y, z, RAMPS["skin_w"], ears=False, wide=0.86)
    jaw = sd_ellipsoid(x, y, z, 0.0, -0.7, 16.35, 4.35, 4.75, 3.15)
    mask |= jaw <= 0
    plane = np.interp(ax, (0.0, 1.4, 2.8, 4.15), (-5.35, -5.22, -4.62, -2.35))
    zone = (z > 14.8) & (z < 20.8) & (ax < 4.1)
    mask = (mask & ((y >= plane) | ~zone)) | (zone & (y < 0.0) & (y >= plane))
    nose = sd_ellipsoid(x, y, z, 0.0, -5.6, 16.85, 0.52, 0.68, 0.5)
    mask |= nose <= 0

    head_d = smin(sd_ellipsoid(x, y, z, 0.0, -0.2, 19.4, 4.65, 4.9, 4.8), jaw, 0.85)
    color = shade(head_d, RAMPS["skin_w"], light=(0.0, -0.74, 0.67), t=(0.48, 0.02, -0.38))
    color = put(color, (y < plane + 0.75) & (ax < 3.4) & (z > 15.0) & (z < 20.6), P["SKIN_W_HI"])
    color = put(color, (z < 14.65) & (y > -4.6), P["SKIN_W_MID"])
    color = put(color, (z < 13.85) & (y > -3.8), P["SKIN_W_SHADE"])
    rig.col = put(rig.col, mask, color)

    # Small, level round spectacles on a nearly flat front plane so overhead view stays calm.
    u = ax - 1.88
    v = (z - 17.95) + 0.18 * u
    lens_y = -5.48 + 0.14 * np.maximum(ax - 1.5, 0.0) ** 2
    r_lens = np.hypot(u, v)

    lens_mask = (ax > 0.72) & (r_lens <= 0.96) & (y >= lens_y - 0.2) & (y <= plane + 0.35)
    if p.blink:
        lcol = np.full_like(rig.col, P["SKIN_W_HI"])
        lcol = put(lcol, (v <= 0.05) & (v > -0.48), P["SKIN_W_SHADE"])
        lcol = put(lcol, v <= -0.48, P["SKIN_W_MID"])
    else:
        lcol = np.full_like(rig.col, P["SKIN_W_HI"])
        lcol = put(lcol, v > -0.15, P["NG_1"])
        lcol = put(lcol, (v > 0.05) & (u > -0.45), P["EYE_WHITE"])
        pupil = ((u + 0.05) / 0.42) ** 2 + ((v + 0.15) / 0.44) ** 2 <= 1.0
        lcol = put(lcol, pupil, P["EYE_PUPIL"])
    rig.col = put(rig.col, lens_mask, lcol)

    rim_d = np.hypot(r_lens - 1.08, y - (lens_y - 0.16)) - 0.26
    rim_d = np.where(ax > 0.62, rim_d, 1e3)
    bridge = sd_capsule(x, y, z, -0.82, -5.62, 18.08, 0.82, -5.62, 18.08, 0.24)
    temple_r = sd_bezier_spike(x, y, z, (-2.96, -5.1, 17.85), (-4.95, -3.1, 17.95), (-4.95, 0.15, 18.0), 0.28, 0.28, 0.28, steps=8)
    temple_l = sd_bezier_spike(x, y, z, (2.96, -5.1, 17.85), (4.95, -3.1, 17.95), (4.95, 0.15, 18.0), 0.28, 0.28, 0.28, steps=8)
    frames = np.minimum(np.minimum(rim_d, bridge), np.minimum(temple_r, temple_l))
    rig.col = put(rig.col, frames <= 0, P["EYE_PUPIL"])

    for s in (-1, 1):
        ear = sd_ellipsoid(x * s, y, z, 4.78, 0.2, 17.45, 0.92, 1.08, 1.48)
        ecol = shade(ear, RAMPS["skin_w"], light=(0.0, -0.6, 0.8), t=(0.4, -0.05, -0.45))
        ecol = put(ecol, np.hypot(y - 0.1, z - 17.4) < 0.5, P["SKIN_W_SHADE"])
        rig.col = put(rig.col, ear <= 0, ecol)

    stache = np.full_like(x, 1e6)
    for s in (-1, 1):
        half = sd_bezier_spike(
            x, y, z,
            (0.22 * s, -5.58, 15.95),
            (1.32 * s, -5.48, 15.7),
            (2.38 * s, -4.48, 14.9),
            0.88, 0.84, 0.54, steps=8,
        )
        stache = smin(stache, half, 0.25)
    stache = smin(stache, sd_ellipsoid(x, y, z, 0.0, -5.48, 16.0, 0.9, 0.84, 0.72), 0.22)
    scol = shade(stache, _STACHE, light=(0.0, -0.55, 0.83), t=(0.3, -0.2, -0.65))
    rig.col = put(rig.col, stache <= 0, scol)


def _hair(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    # Inner scalp base prevents forehead/crown slits while the 14 locks own the outer silhouette.
    base = sd_ellipsoid(x, y, z, 0.0, 0.2, 22.95, 5.0, 4.7, 3.85)
    d_blend = base.copy()
    d1 = np.full_like(x, 1e6)
    d2 = np.full_like(x, 1e6)
    lock_t = np.zeros_like(x)

    for p0, p1, p2, r0, r1, r2 in _HAIR_LOCKS:
        dk = sd_bezier_spike(x, y, z, p0, p1, p2, r0, r1, r2, steps=8)
        t_k = np.clip(Rig.along(x, y, z, p0, p2), 0.0, 1.0)
        better = dk < d1
        d2 = np.where(better, d1, np.minimum(d2, dk))
        d1 = np.where(better, dk, d1)
        lock_t = np.where(better, t_k, lock_t)
        d_blend = smin(d_blend, dk, 0.14)

    # Distinct small parting notch at top center between the left and right root arches.
    part = sd_capsule(x, y, z, 0.0, -2.0, 28.25, 0.0, 2.0, 28.25, 1.08)
    d = np.maximum(d_blend, -part)

    ear_open = (np.abs(x) > 3.9) & (y < 1.3) & (y > -2.5) & (z < 19.6)
    cat_clear = (x > 3.6) & (y < 0.7) & (y > -3.0) & (z < 20.5)
    mask = (d <= 0) & ~ear_open & ~cat_clear

    # Pure overhead light keeps BOTH front and rear upper locks bright light lavender-blue (FW_1).
    ndl, curv = sdf_light_and_crease(d, light=(0.0, -0.04, 0.999))
    p_d = np.pad(d, 1, mode="edge")
    dz = p_d[2:, 1:-1, 1:-1] - p_d[:-2, 1:-1, 1:-1]
    dy = p_d[1:-1, 2:, 1:-1] - p_d[1:-1, :-2, 1:-1]
    dx = p_d[1:-1, 1:-1, 2:] - p_d[1:-1, 1:-1, :-2]
    inv_l = 1.0 / np.sqrt(dx * dx + dy * dy + dz * dz + 1e-8)
    nx, nz = dx * inv_l, dz * inv_l

    groove = d2 - d1
    color = np.full_like(rig.col, P["FW_1"])
    # Mid blue strictly in the valleys between overlapping locks and on lower-lit flanks.
    color = put(color, (groove < 0.36) | (ndl < 0.28) | (curv < -0.18), P["FW_2"])
    # Compact near-white highlights on individual upper locks (front, sides and rear crown).
    spec = (lock_t > 0.24) & (lock_t < 0.44) & (groove > 0.44) & (ndl > 0.56) & (z > 23.6) & (z < 26.4)
    color = put(color, spec, P["WHITE_HI"])
    # Purple ONLY in shadowed undersides and tapered lock tips (no continuous band).
    purple = ((lock_t > 0.79) & (ndl < 0.42)) | ((nz < -0.4) & (z < 22.6)) | ((lock_t > 0.74) & (y > 2.6) & (z < 19.6))
    color = put(color, purple, P["FW_3"])
    # Delicate dark-teal rim accent along the outermost edge of the locks on one side only.
    teal_rim = (
        ((nx > 0.78) & (x > 4.6) & (lock_t > 0.52) & (ndl < 0.34))
        | ((x < -6.2) & (nz < -0.24) & (lock_t > 0.74))
        | ((y > 4.0) & (nx > 0.68) & (ndl < 0.26) & (z < 24.0))
    )
    color = put(color, teal_rim, P["MINT_SH"])
    rig.col = put(rig.col, mask, color)


def _cat(rig, p):
    """Scratch, Dr. Brief's small black cat perched on his left shoulder (+X)."""
    x, y, z = rig.Tx, rig.Ty, rig.Tz - p.cat_bob
    cx0, cy0 = 5.55, -0.3
    dx, dy = x - cx0, y - cy0
    cy = dy * np.cos(p.cat_yaw) - dx * np.sin(p.cat_yaw) + cy0
    cx = dx * np.cos(p.cat_yaw) + dy * np.sin(p.cat_yaw) + cx0

    body = sd_ellipsoid(cx, cy, z, 5.55, 0.9, 14.8, 1.85, 2.35, 1.75)
    haunch = sd_ellipsoid(cx, cy, z, 5.6, 2.25, 14.3, 1.65, 1.75, 1.48)
    paws = np.minimum(
        sd_ellipsoid(cx, cy, z, 4.85, -0.95, 13.7, 0.72, 0.95, 0.78),
        sd_ellipsoid(cx, cy, z, 6.25, -0.95, 13.7, 0.72, 0.95, 0.78),
    )
    head = sd_ellipsoid(cx, cy, z, 5.55, -1.15, 17.05, 1.98, 1.85, 1.68)
    ear_in = sd_capsule(cx, cy, z, 4.58, -0.95, 18.05, 4.35, -0.8, 20.1, 0.72, 0.22)
    ear_out = sd_capsule(cx, cy, z, 6.52, -0.95, 18.05, 6.78, -0.8, 20.1, 0.72, 0.22)
    cat_d = smin(smin(body, haunch, 0.45), paws, 0.3)
    cat_d = smin(cat_d, head, 0.38)
    cat_d = smin(cat_d, np.minimum(ear_in, ear_out), 0.16)

    tail = sd_bezier_spike(
        x, y, z,
        (5.7, 2.8, 14.25),
        p.tail_mid,
        p.tail_tip,
        0.74, 0.62, 0.48, steps=11,
    )
    cat_d = smin(cat_d, tail, 0.25)

    color = shade(cat_d, _CAT, light=(0.0, -0.4, 0.91), t=(0.72, 0.18, -0.45), curv_k=0.35)
    if not p.blink:
        eye_in = sd_ellipsoid(cx, cy, z, 4.72, -2.72, 17.1, 0.56, 0.55, 0.58)
        eye_out = sd_ellipsoid(cx, cy, z, 6.55, -2.42, 17.1, 0.68, 0.65, 0.58)
        color = put(color, (eye_in <= 0) | (eye_out <= 0), P["EYE_WHITE"])
    rig.col = put(rig.col, cat_d <= 0, color)


def build(char_name, pose_name):
    assert char_name == "dr_brief"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _coat(rig, p)
    _arms(rig)
    _face(rig, p)
    _hair(rig)
    _cat(rig, p)
    return rig.finish()
