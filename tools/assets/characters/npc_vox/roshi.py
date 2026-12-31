"""Master Roshi (CharacterDef 88). Joint targets are in field pixels, facing -Y."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import (
    cel_ramp_4, sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, sdf_light_and_crease, smin,
)

# Vertical symmetric light keeps the bald skull and orange coat smooth and bright
# from every direction without creating a hard left/right split.
LIGHT = (0.0, -0.04, 0.999)
COAT = ramp("FIRE_MID", "GINGER_HI", "GI_ORG_MID", "GI_ORG_SH")
PANTS = ramp("JEAN_HI", "BLUE_HI", "JEAN_MID", "JEAN_SH")
BEARD = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")
SHIRT = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")
FRAME = ramp("RED_HI", "BANDANA_MID", "BANDANA_DEEP", "RED_SH")
SANDAL = ramp("TAN_HI", "CHESTNUT_HI", "BROWN_MID", "BROWN_SH")
SOLE = ramp("NG_4", "NG_5", "DARK_SH", "BROWN_DEEP")


@dataclass(frozen=True)
class Pose:
    turn: tuple = (7.5, 0.0, 0.0)
    look: tuple = (-2.0, 0.0, 0.0)
    drop: float = 0.0
    shift: float = 0.0
    spread: float = 2.40
    stride: float = 0.0
    lift: float = 0.0
    sway: float = 0.0
    cuff_dz: float = 0.0
    mirror: bool = False


def _walk(side, passing):
    # Positive stride puts the left foot (+X) forward and the right foot (-X) back.
    if passing:
        return Pose(turn=(7.5, 2.5, -1.5), look=(-2.0, -1.5, 1.0), drop=0.0, shift=0.35,
                    spread=2.25, stride=0.25, lift=1.35, sway=-0.35, cuff_dz=0.20, mirror=side < 0)
    return Pose(turn=(10.0, 6.0, -2.0), look=(-2.5, -2.5, 1.0), drop=0.95, shift=0.25,
                spread=2.30, stride=2.30, lift=0.0, sway=0.55, cuff_dz=-0.25, mirror=side < 0)


# Idle keeps head, feet and coat silhouette stationary so bounds stay fixed
# while the beard tip sways gently and the clasped cuffs settle slightly.
POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(sway=0.45, cuff_dz=-0.20),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}

_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
_WALK_W = ("walk_2", "walk_3", "walk_0", "walk_1")
ANIMATIONS = {0: ("idle_0", "idle_1")}
# In profile the far foot steps forward first on frame 0; West is yaw 90 (+X near),
# so reversing the half-cycle aligns both West and East (exact mirror of West).
DIRECTIONS = {1: (_WALK, _WALK, _WALK_W, _WALK)}


def _rig(p):
    sign = -1 if p.mirror else 1
    turn = (p.turn[0], sign * p.turn[1], sign * p.turn[2])
    look = (p.look[0], sign * p.look[1], sign * p.look[2])
    data = _default_pose(
        torso_offset=(sign * p.shift, 0.35, -0.35 - p.drop),
        torso_rot=turn,
        head_offset=(0.0, -0.55, -0.15),
        head_rot=look,
        grid_pad=(42, 42, 66),
    )
    rig = Rig(data, head_k=1.0)
    for i, side in enumerate((-1, 1)):
        direction = sign * side
        hip = rig.world_of_torso((side * 1.85, 0.1, 6.95))
        step_up = p.lift if direction < 0 else 0.0
        if p.lift:
            # Passing foot lifts behind the planted foot, showing the raised heel in profile f1/f3.
            y = 1.75 if direction < 0 else -0.20
            knee_y = y * 0.40 - 0.65
            toe_z = -0.35 if direction < 0 else -0.95
        else:
            y = -direction * p.stride
            knee_y = y * 0.55 - 0.55 - 0.25 * p.drop
            toe_z = -0.95
        knee = (side * p.spread + 0.3 * sign * p.shift, knee_y, 4.45 - 0.35 * p.drop + 0.65 * step_up)
        ankle = (side * p.spread, y, 2.05 + step_up)
        toe = (side * 0.18, -1.65, toe_z)
        rig.legs[i] = hip, knee, ankle, toe, step_up == 0.0
    return rig


def _legs_and_sandals(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    (hr, _, _, _, _), (hl, _, _, _, _) = rig.legs
    pelvis = sd_capsule(*xyz, hr[0], hr[1], hr[2] - 0.40, hl[0], hl[1], hl[2] - 0.40, 2.25)
    # Slight waistband rise fills the center notch under the open white shirt hem.
    waist = sd_ellipsoid(rig.Tx, rig.Ty, rig.Tz, 0.0, -0.55, 7.15, 2.75, 2.70, 1.15)
    pants = smin(pelvis, waist, 0.30)
    for hip, knee, ankle, toe, grounded in rig.legs:
        thigh = sd_capsule(*xyz, *hip, *knee, 2.15, 1.95)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.92, 1.68)
        t = Rig.along(*xyz, knee, ankle)
        leg = np.maximum(smin(thigh, shin, 0.35), (t - 0.88) * 3.0)
        pants = smin(pants, leg, 0.35)

        foot_top = sd_capsule(*xyz, *np.add(ankle, (0.0, 0.15, 0.55)), *np.add(ankle, (0.0, -0.35, -0.60)), 1.25, 1.15)
        col = put(col, foot_top <= 0, shade(foot_top, RAMPS["flesh"], t=(0.35, -0.15, -0.55), light=LIGHT))

        # Brown sandal: dark charcoal-brown sole platform + warm amber-brown upper/strap.
        heel = np.add(ankle, (0.0, 1.00, -0.95))
        tip = np.add(ankle, (toe[0], toe[1] - 0.30, toe[2] - 0.15))
        sole = sd_capsule(*xyz, *heel, *tip, 1.50, 1.44)
        if grounded:
            sole = np.maximum(sole, -rig.Z)
        sole = np.maximum(sole, rig.Z - (ankle[2] - 0.65))
        col = put(col, sole <= 0, shade(sole, SOLE, t=(0.55, 0.05, -0.45), light=LIGHT))

        strap = sd_capsule(*xyz, *np.add(ankle, (0.0, 0.70, -0.30)), *np.add(ankle, (toe[0], toe[1] * 0.82, -0.50)),
                           1.46, 1.36)
        if grounded:
            strap = np.maximum(strap, -rig.Z + 0.78)
        strap = np.maximum(strap, (ankle[2] - 1.00) - rig.Z)
        scol = shade(strap, SANDAL, t=(0.35, -0.12, -0.52), light=LIGHT)
        along_s = Rig.along(*xyz, heel, tip)
        scol = put(scol, (rig.Z > ankle[2] - 0.42) & (along_s > 0.18) & (along_s < 0.78), P["TAN_HI"])
        col = put(col, strap <= 0, scol)

    pcol = shade(pants, PANTS, t=(0.25, -0.22, -0.60), light=LIGHT)
    rig.col = put(col, pants <= 0, pcol)


def _torso_and_arms(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    col = rig.col

    neck = sd_capsule(x, y, z, 0.0, -0.25, 13.6, 0.0, -0.55, 16.5, 2.00, 1.88)
    col = put(col, neck <= 0, shade(neck, RAMPS["flesh"], t=(0.35, -0.15, -0.58), light=LIGHT))

    # Rounded white undershirt curves forward at the center so it peeks cleanly in profile
    # while staying narrow enough in front for bold orange coat flaps on either side.
    shirt = sd_ellipsoid(x, y, z, 0.0, -0.45, 10.45, 2.70, 3.05, 4.45)
    shirt = np.maximum(shirt, np.abs(z - 10.45) - 4.10)
    hem_cut = (y < -1.2) & (z < 7.55) & (ax < 1.15 * (7.55 - z))
    scol = shade(shirt, SHIRT, t=(0.25, -0.22, -0.62), light=LIGHT)
    scol = put(scol, (y < -2.4) & (ax < 0.85) & (z > 7.5) & (z < 10.5), P["WHITE_HI"])
    scol = put(scol, (y < -1.8) & (ax < 1.55) & (z > 10.6) & (z < 12.6), P["NG_3"])
    col = put(col, (shirt <= 0) & ~hem_cut, scol)

    # Open orange coat: bold front flaps framing the narrow white shirt opening, curving cleanly around the back.
    coat_body = sd_round_box(x, y, z, 0.0, 0.50, 10.55, 4.80, 3.25, 4.35, 1.12)
    collar = sd_ellipsoid(x, y, z, 0.0, 0.50, 14.20, 4.25, 3.05, 1.28)
    coat = smin(coat_body, collar, 0.55)
    opening_w = 1.48 + 0.16 * np.maximum(0.0, 8.8 - z)
    front_open = (y < -0.9) & (ax < opening_w)

    # Arms hang close along the flanks and bend back behind the torso; wrist capsules end
    # inside the cuff depth while the elbows extend slightly further back for a clean orange profile.
    dz = p.cuff_dz
    sleeves = np.full_like(x, 1e6)
    cuffs = np.full_like(x, 1e6)
    hands = np.full_like(x, 1e6)
    for side in (-1, 1):
        sh = (side * 4.30, 0.35, 13.05)
        el = (side * 4.80, 2.65, 10.60 + 0.4 * dz)
        wr = (side * 3.65, 2.95, 9.45 + dz)
        hd = (side * 0.85, 3.65, 9.45 + dz)
        upper = sd_capsule(x, y, z, *sh, *el, 1.80, 1.72)
        fore = sd_capsule(x, y, z, *el, *wr, 1.58, 1.18)
        sleeves = np.minimum(sleeves, smin(upper, fore, 0.45))
        cuff = sd_round_box(x, y, z, side * 2.45, 3.45, 9.40 + dz, 1.16, 0.68, 1.78, 0.28)
        cuffs = np.minimum(cuffs, cuff)
        hand = sd_ellipsoid(x, y, z, *hd, 0.94, 0.66, 1.02)
        hands = np.minimum(hands, hand)

    all_coat = smin(coat, sleeves, 0.42)
    all_coat_mask = (all_coat <= 0) & ~(front_open & (sleeves > 0)) & (z >= 6.05)
    # Bright orange ramp prevents engine face-shading from muddying the sides and back.
    ccol = shade(all_coat, COAT, t=(0.30, -0.35, -0.78), light=LIGHT)
    ccol = put(ccol, (y < -2.0) & (ax < opening_w + 0.95) & (ax >= opening_w), P["FIRE_MID"])
    ccol = put(ccol, (y > 2.5) & (z > 11.2) & (ax < 3.6), P["FIRE_MID"])
    ccol = put(ccol, z < 6.65, P["GI_ORG_SH"])
    seam = (np.abs(ax - 4.35) < 0.30) & (z > 9.4) & (z < 13.4)
    ccol = put(ccol, seam, P["GI_ORG_SH"])
    col = put(col, all_coat_mask, ccol)

    # Rear pale cuffs with bright vertical center bar and grey rim, plus clasped tanned hands.
    cf_col = shade(cuffs, BEARD, t=(0.30, -0.15, -0.50), light=(0.0, 0.60, 0.80))
    cf_col = put(cf_col, (y > 3.6) & (np.abs(ax - 2.45) < 0.50) & (np.abs(z - (9.40 + dz)) < 1.25), P["WHITE_HI"])
    cf_col = put(cf_col, (np.abs(ax - 2.45) > 0.86) | (np.abs(z - (9.40 + dz)) > 1.48), P["NG_4"])
    col = put(col, cuffs <= 0, cf_col)

    h_col = shade(hands, RAMPS["flesh"], t=(0.35, -0.15, -0.55), light=(0.0, 0.60, 0.80))
    h_col = put(h_col, ax < 0.28, P["SKIN_DEEP"])
    rig.col = put(col, hands <= 0, h_col)


def _head_and_face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    col = rig.col

    # Smooth egg-shaped bald cranium built from clean ellipsoids (avoids SDF gradient banding).
    crown = sd_ellipsoid(x, y, z, 0.0, 0.0, 21.85, 4.60, 4.55, 4.80)
    mid = sd_ellipsoid(x, y, z, 0.0, -0.15, 19.65, 4.85, 4.78, 4.25)
    chin = sd_ellipsoid(x, y, z, 0.0, -0.85, 16.55, 3.55, 3.65, 1.55)
    nose = sd_ellipsoid(x, y, z, 0.0, -4.80, 17.00, 0.66, 0.78, 0.60)
    head = smin(smin(smin(crown, mid, 0.90), chin, 0.70), nose, 0.25)

    ears = np.minimum(sd_ellipsoid(x, y, z, -5.00, 0.55, 17.65, 0.88, 0.96, 1.26),
                      sd_ellipsoid(x, y, z, 5.00, 0.55, 17.65, 0.88, 0.96, 1.26))
    d_head = smin(head, ears, 0.20)

    # Smooth symmetric overhead shading: glossy crown highlight blending into a warm tanned dome.
    s_hi, s_mid, s_sh, s_deep = RAMPS["flesh"]
    ndl, _ = sdf_light_and_crease(head, light=LIGHT)
    hc = cel_ramp_4(ndl, s_hi, s_mid, s_sh, s_deep, t_hi=0.50, t_mid=-0.38, t_sh=-0.78)
    hc = put(hc, (z < 16.2) & (y > -3.2), s_sh)
    hc = put(hc, (z < 15.4) & (y > -2.4), s_deep)
    m_ear = (ax > 4.65) & (ears <= 0.15)
    hc = put(hc, m_ear, shade(ears, RAMPS["flesh"], t=(0.75, -0.12, -0.65), light=LIGHT))
    hc = put(hc, m_ear & (ax > 5.02) & (np.abs(y - 0.45) < 0.36) & (np.abs(z - 17.65) < 0.42), s_sh)
    col = put(col, d_head <= 0, hc)

    # Arched bushy white elder eyebrows set cleanly above the red sunglasses frame.
    brows = np.full_like(x, 1e6)
    for side in (-1, 1):
        b = sd_bezier_spike(x, y, z, (side * 0.85, -4.55, 19.70), (side * 2.05, -4.35, 20.85),
                            (side * 3.35, -3.50, 19.70), 0.44, 0.58, 0.42, steps=6)
        brows = np.minimum(brows, b)
    bcol = shade(brows, BEARD, t=(0.20, -0.25, -0.60), light=LIGHT)
    col = put(col, brows <= 0, bcol)

    # Red-framed dark sunglasses curving cleanly around the brow with sleek temple arms to the ears.
    y_wrap = -4.82 + 0.125 * x * x
    lens_cx = 2.08
    taper = np.clip((18.30 - z) * 0.16, 0.0, 0.36)
    lens_dx = (ax - lens_cx) / (1.72 - taper)
    lens_dz = (z - 17.40) / 1.32
    lens_2d = np.hypot(lens_dx, lens_dz)
    lens = np.maximum(lens_2d - 1.0, np.abs(y - y_wrap) - 0.58)

    # The sprite's lenses are three pixels wide under a one-pixel red rim, with a hairline bridge.
    frame_ring = np.maximum(np.maximum(lens_2d - 1.24, -(lens_2d - 0.94)), np.abs(y - (y_wrap - 0.04)) - 0.45)
    frame_ring = np.maximum(frame_ring, np.minimum(17.9 - z, 3.1 - ax))
    brow_bar = np.maximum(np.abs(z - 18.68) - 0.24, np.maximum(ax - 3.75, np.abs(y - (y_wrap - 0.05)) - 0.44))
    bridge = sd_round_box(x, y, z, 0.0, -4.92, 18.05, 0.40, 0.42, 0.30, 0.18)
    temples = np.full_like(x, 1e6)
    for side in (-1, 1):
        t_arm = sd_bezier_spike(x, y, z, (side * 3.50, -3.30, 18.45), (side * 4.78, -1.40, 18.45),
                                (side * 4.78, 0.40, 18.25), 0.35, 0.35, 0.33, steps=6)
        temples = np.minimum(temples, t_arm)
    frame_d = np.minimum(np.minimum(frame_ring, brow_bar), np.minimum(bridge, temples))
    fcol = shade(frame_d, FRAME, t=(0.35, -0.15, -0.55), light=LIGHT)
    col = put(col, frame_d <= 0, fcol)

    # Dark lenses with a crisp upper-outer dark-grey sheen matching the ROM sprite.
    lcol = np.where((z > 17.50) & (ax > 1.50), P["NG_5"], P["EYE_PUPIL"])
    col = put(col, lens <= 0, lcol)

    # Flared white mustache + sleek tapered white beard hanging ahead of the white shirt.
    sw = p.sway
    mustache = np.full_like(x, 1e6)
    for side in (-1, 1):
        m = sd_bezier_spike(x, y, z, (side * 0.35, -4.95, 15.85), (side * 1.65, -4.85, 15.10),
                            (side * 2.85, -3.85, 14.05), 0.65, 0.78, 0.48, steps=6)
        mustache = np.minimum(mustache, m)
    beard_main = sd_bezier_spike(x, y, z, (0.0, -4.35, 15.10), (0.35 * sw, -4.90, 13.15),
                                 (sw, -4.75, 11.20), 1.42, 1.15, 0.52, steps=8)
    beard_l = sd_bezier_spike(x, y, z, (-1.25, -4.20, 14.80), (-1.05 + 0.3 * sw, -4.55, 13.25),
                              (-0.35 + 0.75 * sw, -4.50, 11.80), 0.98, 0.80, 0.42, steps=6)
    beard_r = sd_bezier_spike(x, y, z, (1.25, -4.20, 14.80), (1.05 + 0.3 * sw, -4.55, 13.25),
                              (0.35 + 0.75 * sw, -4.50, 11.80), 0.98, 0.80, 0.42, steps=6)
    facial = smin(smin(mustache, beard_main, 0.30), np.minimum(beard_l, beard_r), 0.30)
    f_col = shade(facial, BEARD, t=(0.24, -0.18, -0.58), light=LIGHT)
    f_col = put(f_col, (y > -4.55) & (z < 12.2), P["NG_4"])
    rig.col = put(col, facial <= 0, f_col)


def build(char_name, pose_name):
    assert char_name == "roshi"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs_and_sandals(rig)
    _torso_and_arms(rig, p)
    _head_and_face(rig, p)
    return rig.finish()
