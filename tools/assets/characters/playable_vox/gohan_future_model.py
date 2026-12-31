"""Sculpted 2x voxel generator for Future Gohan (cid 54; SSJ, Base KO, and NPC forms)."""
import math

import numpy as np

from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.gohan_future_poses import POSES
from playable_vox.palette import P
from playable_vox.vox_io import (
    cel_ramp_4,
    clean_isolated,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    sdf_light_and_crease,
    smin,
)

FORMS = {"gohan_future_ssj", "gohan_future_base"}

_SCALE = 0.50
_W_SC = 1.04
_H_SC = 1.06

_SKIN_RAMP = (P["SKIN_HI"], P["SKIN_MID"], P["SKIN_SHADE"], P["SKIN_DEEP"])
_GI_RAMP = (P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"])
_BLUE_RAMP = (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"])


def _shade(d, ramp, t=(0.36, -0.02, -0.38), light=None, curv_k=0.0):
    if light is None:
        ndl, curv = sdf_light_and_crease(d)
    else:
        ndl, curv = sdf_light_and_crease(d, light=light)
    sv = ndl + curv_k * np.clip(curv, -0.5, 0.3) if curv_k else ndl
    return cel_ramp_4(sv, *ramp, *t)


def _along(X, Y, Z, a, b):
    bx, by, bz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    l2 = bx * bx + by * by + bz * bz + 1e-9
    return ((X - a[0]) * bx + (Y - a[1]) * by + (Z - a[2]) * bz) / l2


def _leg_joints(pose, leg_key):
    hip, knee, ankle, toe_v = pose[leg_key]
    if pose["fly_mode"]:
        hx_s, kx_s, ax_s = 0.58, 0.72, 0.82
        hz_drop = 0.0
    elif pose["ko_flat"]:
        hx_s, kx_s, ax_s = 0.62, 0.84, 0.98
        hz_drop = 0.0
    else:
        hx_s, kx_s, ax_s = 0.52, 0.82, 1.10
        hz_drop = 0.18

    kx_raw = knee[0]
    if abs(kx_raw) > 3.0:
        kx_eff = float(np.sign(kx_raw)) * (3.0 * kx_s + (abs(kx_raw) - 3.0))
    else:
        kx_eff = kx_raw * kx_s

    hx, hy, hz = hip[0] * hx_s * _W_SC, hip[1], hip[2] * _H_SC - hz_drop
    kx, ky, kz = kx_eff * _W_SC, knee[1], knee[2] * _H_SC
    ax, ay, az = ankle[0] * ax_s * _W_SC, ankle[1], ankle[2] * _H_SC
    grounded = (not pose["fly_mode"]) and (not pose["ko_flat"]) and (ankle[2] < 2.75)
    if grounded:
        az = ankle[2]
    tvx = toe_v[0] * (1.32 if not pose["fly_mode"] else 0.95)
    return (hx, hy, hz), (kx, ky, kz), (ax, ay, az), (tvx, toe_v[1], toe_v[2]), grounded


def _paint_legs_and_boots(col, X, Y, Z, pose):
    """Sculpt baggy orange gi trousers and royal-blue boots with warm orange cuff band."""
    r_hip, r_knee, r_ank, r_toe, r_gnd = _leg_joints(pose, "r_leg")
    l_hip, l_knee, l_ank, l_toe, l_gnd = _leg_joints(pose, "l_leg")
    legs = (
        (r_hip, r_knee, r_ank, r_toe, r_gnd),
        (l_hip, l_knee, l_ank, l_toe, l_gnd),
    )

    pelv_drop = 0.58 if not (pose["fly_mode"] or pose["ko_flat"]) else 0.15
    d_pelvis = sd_capsule(
        X, Y, Z,
        r_hip[0], r_hip[1], r_hip[2] - pelv_drop,
        l_hip[0], l_hip[1], l_hip[2] - pelv_drop,
        2.06 * _W_SC, 2.06 * _W_SC,
    )
    leg_sdfs = []
    for hip, knee, ank, _, _ in legs:
        d_th = sd_capsule(X, Y, Z, *hip, *knee, 2.18 * _W_SC, 2.02 * _W_SC)
        d_cf = sd_capsule(X, Y, Z, *knee, *ank, 2.00 * _W_SC, 1.60 * _W_SC)
        leg_sdfs.append(smin(d_th, d_cf, 0.42))
    d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.46), d_pelvis, 0.46)
    if pose["puddle_splash"] == 1:
        # Clamp kneeling knees cleanly at ground plane Z=0
        d_legs = np.maximum(d_legs, -Z)
    m_legs = d_legs <= 0.0

    pant_col = _shade(d_legs, _GI_RAMP, t=(0.34, -0.04, -0.38), curv_k=0.68)
    hz_avg = 0.5 * (r_hip[2] + l_hip[2])
    kz_avg = 0.5 * (r_knee[2] + l_knee[2])
    if not (pose["fly_mode"] or pose["ko_flat"]):
        pant_col = np.where((np.abs(X) < 0.34) & (Z < hz_avg - 0.15) & (Z > kz_avg - 0.5), P["GI_ORG_DEEP"], pant_col)
    col = np.where(m_legs, pant_col, col)

    # Future Gohan's authentic GBA boots (S0/N0/W0):
    # Royal-blue upper cuff -> warm orange horizontal cuff strap -> royal-blue foot -> dark sole!
    for _, knee, ank, toe_v, grounded in legs:
        ax, ay, az = ank
        tx, ty, tz = ax + toe_v[0] * _W_SC, ay + toe_v[1], az + toe_v[2]
        heel_x, heel_y, heel_z = ax - toe_v[0] * 0.35, ay - toe_v[1] * 0.45, az + toe_v[2] * 0.88
        d_foot = sd_capsule(X, Y, Z, heel_x, heel_y, heel_z, tx, ty, tz, 1.54 * _W_SC, 1.46 * _W_SC)
        d_cuff = sd_ellipsoid(X, Y, Z, ax, ay, az + 0.40, 1.66 * _W_SC, 1.72 * _W_SC, 1.50)
        d_boot = smin(d_foot, d_cuff, 0.38)
        if grounded:
            d_boot = np.maximum(d_boot, -Z)

        m_boot = d_boot <= 0.0
        ndl_b, _ = sdf_light_and_crease(d_boot)
        bc = cel_ramp_4(ndl_b, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.36, -0.04, -0.46)

        # Warm orange horizontal ankle strap band (matches y=28 `.OO.` in S0, N0, W0!)
        t_leg = _along(X, Y, Z, knee, ank)
        if grounded:
            m_band = (Z >= 1.70) & (Z <= 2.65)
            m_top_cuff = (Z > 2.65) & (Z <= 3.55)
        else:
            m_band = (t_leg >= 0.72) & (t_leg <= 0.96)
            m_top_cuff = (t_leg >= 0.56) & (t_leg < 0.72)
        band_c = cel_ramp_4(ndl_b, P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"], 0.34, -0.04, -0.42)
        bc = np.where(m_band, band_c, bc)
        bc = np.where(m_top_cuff, np.where(ndl_b > 0.05, P["BLUE_HI"], P["BLUE_MID"]), bc)

        # Crisp dark sole grounding the boot cleanly at Z=0
        if grounded:
            bc = np.where(Z < 0.78, P["DARK_DEEP"], bc)
        else:
            bc = np.where((Z - min(tz, heel_z)) < -0.68, P["DARK_DEEP"], bc)
        col = np.where(m_boot, bc, col)

    return col


def _paint_torso_and_outfit(col, Tx, Ty, Tz, pose):
    """Sculpt Future Gohan's orange gi, blue undershirt V-neck, back Han kanji, and twin-tail sash."""
    X0 = Tx / _W_SC
    Y0 = Ty / (0.5 + 0.5 * _W_SC)
    Z = Tz / _H_SC

    # Lean athletic V-taper waist
    taper = 1.0 - 0.16 * np.exp(-((Z - 8.95) / 2.20) ** 2)
    X = X0 / taper
    Y = Y0 / (taper * 0.88)

    trail = pose["sash_trail"]

    # 1. Royal-blue undershirt visible cleanly at front V-neck & back nape rim
    d_under = sd_round_box(X, Y, Z, 0.0, 0.0, 12.15, 3.65, 2.85, 1.85, 1.05)
    m_under = d_under <= 0.0
    col = np.where(m_under, _shade(d_under, _BLUE_RAMP, t=(0.34, -0.04, -0.38)), col)

    # 2. Sleeveless orange Turtle School gi tunic with crisp V-neck & back Han kanji!
    d_gi = sd_round_box(X, Y, Z, 0.0, 0.0, 9.95, 4.42, 3.30, 3.95, 1.15)
    d_vneck = sd_ellipsoid(X, Y, Z, 0.0, -3.15, 13.15, 1.98, 1.55, 2.40)
    d_gi = np.maximum(d_gi, -d_vneck)
    # Clean back nape collar dip showing royal-blue undershirt rim (matches N0 y=15!)
    d_bneck = sd_ellipsoid(X, Y, Z, 0.0, 2.95, 14.25, 2.15, 1.35, 1.05)
    d_gi = np.maximum(d_gi, -d_bneck)
    m_gi = d_gi <= 0.0

    gc = _shade(d_gi, _GI_RAMP, t=(0.36, -0.02, -0.38), curv_k=0.55)
    # Diagonal gi lapel overlap & V-neck rim accent
    m_lapel = (Y < -2.25) & (Z >= 9.05) & (Z <= 13.10) & (np.abs(X - (Z - 10.65) * 0.56) < 0.30)
    m_vrim = (Y < -2.25) & (Z >= 10.65) & (Z <= 13.45) & (np.abs(np.abs(X) - (Z - 10.30) * 0.62) < 0.28)
    gc = np.where(m_lapel | m_vrim | (Z < 6.45), P["GI_ORG_DEEP"], gc)

    # Iconic circular white "飯" (Han) kanji badge centered on Future Gohan's back!
    # Verified on N0, hurt_N0..3, ko_0, a5_0..2, and a12_0..3!
    kx = X
    kz = Z - 11.45
    kr2 = kx * kx + kz * kz
    m_back_surf = m_gi & (Y > 2.25)
    m_kanji_ring = m_back_surf & (kr2 <= 2.12 * 2.12)
    m_kanji_disk = m_back_surf & (kr2 <= 1.68 * 1.68)
    # Stylized high-contrast "飯" (Han) kanji strokes readable at gameplay & closeup scale
    m_glyph = m_kanji_disk & (
        # Left radical vertical + top roof + mid bars
        ((np.abs(kx + 0.68) < 0.24) & (kz >= -0.90) & (kz <= 0.80))
        | ((kx >= -1.15) & (kx <= -0.22) & (np.abs(kz - 0.72) < 0.22))
        | ((kx >= -1.05) & (kx <= -0.30) & (np.abs(kz - 0.05) < 0.22))
        # Right "反" radical: top bar + left drop + cross X-strokes
        | ((kx >= 0.05) & (kx <= 1.18) & (np.abs(kz - 0.78) < 0.24))
        | ((np.abs(kx - 0.18) < 0.24) & (kz >= -0.86) & (kz <= 0.78))
        | ((kx >= 0.20) & (kx <= 1.10) & (np.abs(kz - 0.16) < 0.22))
        | ((kx >= 0.24) & (kx <= 1.10) & (np.abs((kz + 0.34) - 0.75 * (kx - 0.68)) < 0.26))
        | ((kx >= 0.24) & (kx <= 1.10) & (np.abs((kz + 0.34) + 0.75 * (kx - 0.68)) < 0.26))
    )
    gc = np.where(m_kanji_ring, P["DARK_DEEP"], gc)
    gc = np.where(m_kanji_disk, np.where(kz > -0.35, P["WHITE_HI"], P["WHITE_MID"]), gc)
    gc = np.where(m_glyph, P["DARK_DEEP"], gc)
    col = np.where(m_gi, gc, col)

    # 3. Royal-blue waist sash (obi) + center-front knot & TWO front dangling tails (matches S0!)
    d_sash = sd_round_box(X, Y, Z, 0.0, 0.0, 8.65, 4.56, 3.48, 0.82, 0.36)
    d_knot = sd_ellipsoid(X, Y, Z, 0.0, -3.45, 8.55, 1.18, 0.72, 0.88)
    t_back = 1.05 * trail
    t_lift = 0.65 * trail
    d_tail_r = sd_bezier_spike(
        X, Y, Z,
        (-0.85, -3.35, 8.20),
        (-1.25 - 0.22 * trail, -3.40 + 0.75 * t_back, 6.65 + 0.45 * t_lift),
        (-1.50 - 0.35 * trail, -3.20 + 1.65 * t_back, 5.25 + 1.05 * t_lift),
        0.64, 0.54, 0.32, steps=6,
    )
    d_tail_l = sd_bezier_spike(
        X, Y, Z,
        (0.85, -3.35, 8.20),
        (1.25 + 0.22 * trail, -3.40 + 0.75 * t_back, 6.65 + 0.45 * t_lift),
        (1.50 + 0.35 * trail, -3.20 + 1.65 * t_back, 5.25 + 1.05 * t_lift),
        0.64, 0.54, 0.32, steps=6,
    )
    d_obi = smin(smin(d_sash, d_knot, 0.28), np.minimum(d_tail_r, d_tail_l), 0.24)
    m_sash = d_obi <= 0.0
    sa_c = _shade(d_obi, _BLUE_RAMP, t=(0.34, -0.02, -0.36))
    sa_c = np.where((d_sash <= 0.0) & ((Z < 8.00) | (Z > 9.30)), P["BLUE_DEEP"], sa_c)
    col = np.where(m_sash, sa_c, col)

    return col, (m_under | m_gi | m_sash)


def _paint_arms_and_empty_sleeve(col, X, Y, Z, pose):
    """Sculpt the intact right arm (-X) and empty dangling left sleeve (+X)."""
    # =========================================================================
    # 1. INTACT RIGHT ARM (-X): blue short sleeve, muscular forearm, blue wristband, hand
    # =========================================================================
    sh, el, hd = pose["r_arm"]
    s = (sh[0] * _W_SC, sh[1], sh[2] * _H_SC)
    e = (el[0] * _W_SC, el[1], el[2] * _H_SC)
    h = (hd[0] * _W_SC, hd[1], hd[2] * _H_SC)

    d_up = sd_capsule(X, Y, Z, *s, *e, 1.38 * _W_SC, 1.18 * _W_SC)
    d_lo = sd_capsule(X, Y, Z, *e, *h, 1.18 * _W_SC, 1.06 * _W_SC)
    d_arm = smin(d_up, d_lo, 0.36)
    m_bare = d_arm <= 0.0
    col = np.where(m_bare, _shade(d_arm, _SKIN_RAMP, t=(0.34, -0.04, -0.40)), col)

    # Chunky royal-blue wristband above the right hand (matches S0, N0, W0, a10!)
    wx = e[0] + (h[0] - e[0]) * 0.50
    wy = e[1] + (h[1] - e[1]) * 0.50
    wz = e[2] + (h[2] - e[2]) * 0.50
    d_wr = sd_capsule(X, Y, Z, wx, wy, wz, *h, 1.30 * _W_SC, 1.24 * _W_SC)
    m_wr = d_wr <= 0.0
    col = np.where(m_wr, _shade(d_wr, _BLUE_RAMP, t=(0.34, -0.04, -0.38)), col)

    # Royal-blue short undershirt sleeve covering right shoulder & upper arm
    mx = s[0] + (e[0] - s[0]) * 0.78
    my = s[1] + (e[1] - s[1]) * 0.78
    mz = s[2] + (e[2] - s[2]) * 0.78
    d_rsl = sd_capsule(X, Y, Z, *s, mx, my, mz, 1.56 * _W_SC, 1.40 * _W_SC)
    m_rsl = d_rsl <= 0.0
    sc = _shade(d_rsl, _BLUE_RAMP, t=(0.34, -0.04, -0.38))
    cuff_d = np.sqrt((X - mx) ** 2 + (Y - my) ** 2 + (Z - mz) ** 2)
    sc = np.where(cuff_d < 1.48, P["BLUE_DEEP"], sc)
    col = np.where(m_rsl, sc, col)

    # Sculpted right hand (fist | open | open_thumb | head_rub)
    hand_mode = pose["hand_mode"]
    if hand_mode == "open_thumb":
        # Warm mentor open hand with prominent upward thumb (matches talk_gesture / a10:f1!)
        d_palm = sd_round_box(X, Y, Z, h[0], h[1] - 0.35, h[2], 0.92 * _W_SC, 1.48, 1.12, 0.45)
        d_thumb = sd_capsule(
            X, Y, Z,
            h[0], h[1] + 0.15, h[2] + 0.55,
            h[0], h[1] - 0.15, h[2] + 1.85,
            0.52, 0.38,
        )
        d_hand = smin(d_palm, d_thumb, 0.25)
    elif hand_mode == "open":
        d_hand = sd_round_box(X, Y, Z, *h, 1.18 * _W_SC, 1.18 * _W_SC, 1.28 * _W_SC, 0.52)
    elif hand_mode == "head_rub":
        # Curved open fingers resting gently against the back-side of his head (a10:f0!)
        d_hand = sd_ellipsoid(X, Y, Z, h[0] + 0.25, h[1] + 0.15, h[2] + 0.15, 1.15 * _W_SC, 1.32, 1.25)
    else:
        d_fist = sd_round_box(X, Y, Z, *h, 1.24 * _W_SC, 1.24 * _W_SC, 1.24 * _W_SC, 0.66)
        d_thumb = sd_ellipsoid(
            X, Y, Z,
            h[0] + 0.72 * _W_SC, h[1] - 0.56, h[2] + 0.35,
            0.60 * _W_SC, 0.60 * _W_SC, 0.64 * _W_SC,
        )
        d_hand = smin(d_fist, d_thumb, 0.24)
    col = np.where(d_hand <= 0.0, _shade(d_hand, _SKIN_RAMP, t=(0.34, -0.04, -0.42)), col)

    # =========================================================================
    # 2. MISSING LEFT ARM (+X): EMPTY DANGLING ROYAL-BLUE SLEEVE (NO orange sleeve!)
    #    Audited directly against S0, N0, walk S/N, hurt N, a5, a12!
    # =========================================================================
    l_sh, sway_y, sway_x, lift_z = pose["l_sleeve"]
    p0 = (l_sh[0] * _W_SC, l_sh[1], l_sh[2] * _H_SC)
    p1 = (
        (l_sh[0] + 0.65 + 0.45 * sway_x) * _W_SC,
        l_sh[1] + 0.42 * sway_y,
        (l_sh[2] - 1.75 + 0.45 * lift_z) * _H_SC,
    )
    p2 = (
        (l_sh[0] + 0.40 + sway_x) * _W_SC,
        l_sh[1] + sway_y,
        (l_sh[2] - 3.65 + lift_z) * _H_SC,
    )
    # Tapered, gently flattened empty cloth sleeve hanging down to upper-waist / belt height
    d_lsl = sd_bezier_spike(
        X, Y, Z, p0, p1, p2,
        1.56 * _W_SC, 1.22 * _W_SC, 0.68 * _W_SC,
        steps=8,
        flat_axis=(1.0, 0.0, 0.0),
        flat_scale=1.22,
    )
    # Shoulder deltoid cap blending seamlessly into torso
    d_lcap = sd_ellipsoid(X, Y, Z, p0[0], p0[1], p0[2], 1.58 * _W_SC, 1.62 * _W_SC, 1.48 * _W_SC)
    d_empty = smin(d_lsl, d_lcap, 0.35)
    m_empty = d_empty <= 0.0
    ec = _shade(d_empty, _BLUE_RAMP, t=(0.34, -0.04, -0.38), curv_k=0.55)
    # Deep shadow crease at the pinched open bottom hem so it unmistakably reads as an empty sleeve!
    tip_d = np.sqrt((X - p2[0]) ** 2 + (Y - p2[1]) ** 2 + (Z - p2[2]) ** 2)
    ec = np.where(tip_d < 1.05, P["BLUE_DEEP"], ec)
    col = np.where(m_empty, ec, col)

    return col


def _paint_head_and_face(col, Hx, Hy, Hz, is_ssj, expr):
    """Sculpt Future Gohan's battle-hardened face, wrapped emerald SSJ eyes & left-cheek scar."""
    d_skull = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.15, 20.4, 5.42, 5.14, 5.18)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.78, 17.45, 5.30, 5.00, 2.82)
    d_chin = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.28, 15.65, 3.74, 3.78, 1.44)
    d_head = smin(smin(d_skull, d_cheeks, 0.88), d_chin, 0.68)

    d_nose = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.76, 17.20, 0.72, 0.74, 0.58)
    d_head = smin(d_head, d_nose, 0.34)

    d_ear_r = sd_ellipsoid(Hx, Hy, Hz, -5.70, 0.25, 17.65, 1.12, 1.30, 1.68)
    d_ear_l = sd_ellipsoid(Hx, Hy, Hz,  5.70, 0.25, 17.65, 1.12, 1.30, 1.68)
    d_ears = np.minimum(d_ear_r, d_ear_l)
    d_head_all = smin(d_head, d_ears, 0.22)
    m_head = d_head_all <= 0.0

    s_hi, s_mid, s_sh, s_deep = _SKIN_RAMP
    ndl_h, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    head_col = cel_ramp_4(ndl_h, s_hi, s_mid, s_sh, s_deep, t_hi=0.52, t_mid=0.08, t_sh=-0.28)
    head_col = np.where((Hy < -4.1) & (Hz >= 16.3) & (Hz <= 20.5) & (Hx < 2.8) & (Hx > -4.3), s_hi, head_col)
    head_col = np.where((Hy < -3.6) & (Hz >= 20.65) & (Hz <= 21.4) & (np.abs(Hx) < 4.4), s_mid, head_col)
    head_col = np.where((Hz < 15.65) & (Hy > -4.6), s_sh, head_col)
    head_col = np.where((Hz < 15.05) & (Hy > -3.4), s_deep, head_col)
    head_col = np.where((Hy < -5.2) & (np.abs(Hx) < 0.75) & (Hz >= 16.4) & (Hz <= 16.85), s_sh, head_col)

    m_ear_zone = (np.abs(Hx) > 5.15) & (d_ears <= 0.15)
    head_col = np.where(m_ear_zone, P["SKIN_EAR"], head_col)
    head_col = np.where(m_ear_zone & (Hy < 0.1) & (np.abs(Hz - 17.55) < 0.85) & (np.abs(Hx) < 6.30), s_deep, head_col)
    head_col = np.where(m_ear_zone & (Hz > 18.25) & (Hy < 0.4), s_mid, head_col)

    # Iconic Future Gohan diagonal facial scar across his LEFT cheek (+X, viewer's right from South!)
    # Verified on GBA S0 (y=13..14 right cheek): starts below left eye and slashes diagonally down-outward!
    m_scar = (
        m_head & (Hy < -2.6)
        & (Hx >= 1.50) & (Hx <= 3.95)
        & (np.abs((Hz - 16.65) + 0.65 * (Hx - 2.65)) < 0.42)
    )
    head_col = np.where(m_scar, P["SCAR"], head_col)

    # =========================================================================
    # WRAPPED ANIME EXPRESSIONS (cleanly readable at 0 deg, 40 deg, AND 90 deg!)
    # =========================================================================
    m_front = m_head & (Hy < -2.60)
    m_mouth_zone = m_head & (Hy < -3.90)
    ax = np.abs(Hx)

    # Mouth
    if expr in ("shout", "hurt"):
        mx = Hx / 1.46
        mz = (Hz - 15.68) / 0.88
        m_mouth = m_mouth_zone & ((mx * mx + mz * mz) <= 1.0)
        head_col = np.where(m_mouth, P["SHOUT_IN"], head_col)
        head_col = np.where(m_mouth & (Hz >= 16.06), P["EYE_WHITE"], head_col)
    elif expr == "ko":
        m_mouth = m_mouth_zone & (ax <= 0.98) & (np.abs(Hz - 15.65) < 0.30)
        head_col = np.where(m_mouth, P["BLINK_LASH"], head_col)
    elif expr == "gentle":
        # Calm, warm mentor half-smile when speaking to Kid Trunks!
        m_mouth = m_mouth_zone & (ax <= 1.18) & (np.abs(Hz - (15.68 + 0.13 * Hx * Hx)) < 0.30)
        head_col = np.where(m_mouth, P["MOUTH"], head_col)
    else:
        # Stoic, resolute warrior expression
        m_mouth = m_mouth_zone & (ax <= 1.24) & (np.abs(Hz - 15.72) < 0.28)
        head_col = np.where(m_mouth, P["MOUTH"], head_col)

    brow_c = P["SSJ_DEEP"] if is_ssj else P["EYE_BROW"]

    if expr == "blink":
        lash_z = 17.42 + 0.12 * (ax - 2.35) ** 2
        m_lash = m_front & (ax >= 1.05) & (ax <= 3.95) & (np.abs(Hz - lash_z) < 0.32)
        brow_z = 19.35 + 0.22 * (ax - 1.65)
        m_brow = m_front & (ax >= 0.90) & (ax <= 4.00) & (np.abs(Hz - brow_z) < 0.32)
        head_col = np.where(m_lash, P["BLINK_LASH"], head_col)
        head_col = np.where(m_brow, brow_c, head_col)
    elif expr in ("hurt", "ko"):
        w_top = 18.10 + 0.44 * (ax - 1.35)
        w_bot = 18.10 - 0.44 * (ax - 1.35)
        m_wince = m_front & (ax >= 1.15) & (ax <= 3.85) & ((np.abs(Hz - w_top) < 0.34) | (np.abs(Hz - w_bot) < 0.34))
        head_col = np.where(m_wince, brow_c, head_col)
    else:
        fierce = expr in ("fierce", "shout")
        if fierce:
            brow_z = 19.22 + 0.36 * (ax - 1.50)
            m_brow = m_front & (ax >= 0.85) & (ax <= 4.15) & (Hz >= brow_z - 0.46) & (Hz <= brow_z + 0.38)
            ex = (ax - 2.40) / 1.48
            ez = (Hz - 17.95) / 1.38
            m_eye = m_front & ((ex * ex + ez * ez) <= 1.04) & (Hz < brow_z - 0.10)
        else:
            # Gentle mentor gaze (talk_0..3) — slightly softer brow angle, bright green eyes
            brow_z = 19.55 + 0.12 * (ax - 2.00) - 0.06 * (ax - 2.20) ** 2
            m_brow = m_front & (ax >= 0.90) & (ax <= 4.10) & (Hz >= brow_z - 0.44) & (Hz <= brow_z + 0.34)
            ex = (ax - 2.40) / 1.48
            ez = (Hz - 18.06) / 1.52
            m_eye = m_front & ((ex * ex + ez * ez) <= 1.04) & (Hz < brow_z - 0.12)

        head_col = np.where(m_eye, P["EYE_WHITE"], head_col)
        head_col = np.where(m_eye & (Hz < 17.05), P["EYE_WHITE_S"], head_col)
        if is_ssj:
            # Vivid emerald-teal SSJ iris wrapped smoothly around the temple!
            m_iris = m_eye & (((ax - 2.15) / 1.06) ** 2 + ((Hz - 17.98) / 1.28) ** 2 <= 1.0)
            head_col = np.where(m_iris, P["EYE_SSJ"], head_col)
            m_core = m_eye & (((ax - 1.98) / 0.42) ** 2 + ((Hz - 18.00) / 0.68) ** 2 <= 1.0)
            head_col = np.where(m_core, P["EYE_PUPIL"], head_col)
        else:
            m_pupil = m_eye & (((ax - 2.02) / 0.88) ** 2 + ((Hz - 18.02) / 1.24) ** 2 <= 1.0)
            head_col = np.where(m_pupil, P["EYE_PUPIL"], head_col)
        head_col = np.where(m_brow, brow_c, head_col)

    col = np.where(m_head, head_col, col)
    return col, m_head, d_ears


def _bend_spike(p0, p1, p2, hair_wind):
    pitch, flutter = hair_wind
    if pitch == 0.0 and flutter == 0.0:
        return p0, p1, p2
    if p2[2] < 20.8 and p2[1] < 1.5:
        return p0, p1, p2
    strength = max(0.0, min(1.0, (p2[2] - 20.0) / 9.5))
    drift = (
        1.10 * flutter * strength,
        2.35 * pitch * strength,
        (-0.80 * pitch + 0.35 * abs(flutter)) * strength,
    )
    p1_b = tuple(a + 0.35 * d for a, d in zip(p1, drift, strict=True))
    p2_b = tuple(a + d for a, d in zip(p2, drift, strict=True))
    return p0, p1_b, p2_b


def _paint_hair(col, Hx, Hy, Hz, is_ssj, m_head, d_ears, m_torso, Ty, hair_wind):
    """Sculpt Future Gohan's spiky crown, forward bang tuft, and back dome."""
    d_face_open = sd_ellipsoid(Hx, Hy, Hz, 0.0, -3.15, 17.55, 6.75, 4.40, 3.50)
    d_ear_open = np.minimum(
        sd_ellipsoid(Hx, Hy, Hz, -5.80, -0.1, 17.45, 2.05, 2.25, 2.10),
        sd_ellipsoid(Hx, Hy, Hz,  5.80, -0.1, 17.45, 2.05, 2.25, 2.10),
    )

    d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.65, 22.55, 6.22, 5.88, 4.95)
    d_v_notch = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.15, 21.35, 2.20, 2.45, 2.35)
    d_cap = np.maximum(np.maximum(np.maximum(d_dome, -d_face_open), -d_v_notch), -d_ear_open)

    # Compact, jagged Future Gohan spiky crown (matches S0/N0/W0 16x32 silhouette!)
    spikes = [
        # Upper crown bristly upright spikes (compact height ~30.5 px, matching GBA y=0!)
        ((-0.3,  0.3, 25.5), (-0.4,  0.7, 28.4), (-0.5,  1.2, 30.8), 2.35, 1.38, 0.28),
        ((-2.5,  0.2, 25.0), (-3.7,  0.6, 27.8), (-4.6,  1.1, 30.1), 2.15, 1.28, 0.26),
        (( 2.4,  0.2, 25.0), ( 3.6,  0.6, 27.8), ( 4.5,  1.1, 30.0), 2.15, 1.28, 0.26),
        # Upper-mid outer spikes (angled sharply up-outward, tighter than Goku!)
        ((-4.2,  0.4, 23.4), (-6.0,  0.7, 25.4), (-7.1,  1.0, 27.0), 1.95, 1.18, 0.26),
        (( 4.2,  0.4, 23.4), ( 6.0,  0.7, 25.4), ( 7.1,  1.0, 27.0), 1.95, 1.18, 0.26),
        # Mid-lower side tufts framing temples/ears
        ((-4.7,  0.6, 21.4), (-6.3,  0.8, 22.2), (-7.2,  1.0, 22.5), 1.78, 1.05, 0.26),
        (( 4.7,  0.6, 21.4), ( 6.3,  0.8, 22.2), ( 7.2,  1.0, 22.5), 1.78, 1.05, 0.26),
        # Forward crown spikes (gives W0 profile its unmistakable jagged brow silhouette!)
        ((-1.2, -1.6, 25.2), (-1.8, -4.3, 25.7), (-2.1, -6.4, 24.9), 1.72, 1.08, 0.26),
        (( 1.5, -1.6, 25.2), ( 2.2, -4.1, 25.6), ( 2.5, -6.1, 24.8), 1.65, 1.02, 0.26),
        # Iconic Future Gohan single prominent hanging forelock + side brow locks!
        ((-0.4, -3.1, 24.8), (-0.7, -5.2, 23.1), (-0.9, -5.6, 20.5), 1.38, 0.88, 0.24),
        ((-2.2, -3.1, 24.4), (-3.5, -4.7, 22.6), (-4.1, -4.8, 20.4), 1.32, 0.85, 0.24),
        (( 2.1, -3.1, 24.4), ( 3.4, -4.7, 22.6), ( 4.0, -4.8, 20.4), 1.32, 0.85, 0.24),
        # Dense spiky rear crown & nape (matches N0 & W0 back silhouette — no bald nape!)
        (( 0.0,  2.5, 25.4), ( 0.0,  4.9, 27.6), ( 0.0,  6.7, 29.0), 2.35, 1.38, 0.28),
        ((-2.6,  2.7, 24.4), (-4.3,  4.8, 26.2), (-5.5,  6.0, 27.2), 2.08, 1.22, 0.26),
        (( 2.6,  2.7, 24.4), ( 4.3,  4.8, 26.2), ( 5.5,  6.0, 27.2), 2.08, 1.22, 0.26),
        (( 0.0,  3.7, 22.2), ( 0.0,  5.9, 22.4), ( 0.0,  7.2, 21.4), 2.25, 1.32, 0.28),
        ((-2.7,  3.5, 21.2), (-4.2,  5.2, 21.0), (-5.1,  6.2, 19.9), 1.88, 1.12, 0.26),
        (( 2.7,  3.5, 21.2), ( 4.2,  5.2, 21.0), ( 5.1,  6.2, 19.9), 1.88, 1.12, 0.26),
        # Lower nape taper cleanly meeting the royal-blue collar
        (( 0.0,  3.6, 18.8), ( 0.0,  4.9, 17.6), ( 0.0,  5.3, 16.3), 2.15, 1.35, 0.35),
        ((-2.4,  3.2, 18.8), (-3.5,  4.2, 17.7), (-4.0,  4.4, 16.6), 1.65, 1.05, 0.30),
        (( 2.4,  3.2, 18.8), ( 3.5,  4.2, 17.7), ( 4.0,  4.4, 16.6), 1.65, 1.05, 0.30),
        # Sideburns framing temples
        ((-4.7, -1.4, 20.4), (-5.0, -1.5, 18.8), (-4.7, -1.3, 17.4), 1.00, 0.68, 0.24),
        (( 4.7, -1.4, 20.4), ( 5.0, -1.5, 18.8), ( 4.7, -1.3, 17.4), 1.00, 0.68, 0.24),
    ]

    d_hair = d_cap.copy()
    for p0, p1, p2, r0, r1, r2 in spikes:
        bp0, bp1, bp2 = _bend_spike(p0, p1, p2, hair_wind)
        d_s = sd_bezier_spike(Hx, Hy, Hz, bp0, bp1, bp2, r0, r1, r2, steps=9)
        d_hair = smin(d_hair, d_s, 0.34)

    m_ear_prot = (d_ears <= 0.1) & (Hy < 1.0) & (Hz < 19.3)
    m_hair = (d_hair <= 0.0) & ~m_ear_prot & ~(m_head & (Hy < -2.25) & (Hz < 20.3))
    m_hair = m_hair & ~(m_torso & (Ty < 3.0))

    pad_h = np.pad(m_hair, 1)
    m_surf = m_hair & ~(
        pad_h[2:, 1:-1, 1:-1] & pad_h[:-2, 1:-1, 1:-1]
        & pad_h[1:-1, 2:, 1:-1] & pad_h[1:-1, :-2, 1:-1]
        & pad_h[1:-1, 1:-1, 2:] & pad_h[1:-1, 1:-1, :-2]
    )
    rear_exp = m_hair & ~pad_h[1:-1, 2:, 1:-1]
    top_exp = m_hair & ~pad_h[2:, 1:-1, 1:-1]

    ndl, curv = sdf_light_and_crease(d_hair)
    shade_val = ndl + 1.15 * np.clip(curv, -0.65, 0.35)

    if is_ssj:
        elev_bias = np.clip((Hz - 24.0) / 8.5, -0.46, 0.26)
        sv = shade_val + elev_bias
        hair_col = cel_ramp_4(sv, P["SSJ_HI"], P["SSJ_BASE"], P["SSJ_SH"], P["SSJ_DEEP"], 0.90, 0.16, -0.22)
        hair_col = np.where((Hz < 20.8) | ((Hz < 22.4) & (Hy < -3.2)), P["SSJ_DEEP"], hair_col)
        hair_col = np.where((Hz >= 28.0) & m_surf & (ndl > 0.25), P["SSJ_HI"], hair_col)
        hi, hi_b = P["SSJ_HI"], P["SSJ_HI_B"]
    else:
        hair_col = np.full(Hx.shape, P["HAIR_BASE"], dtype=np.uint8)
        m_dark = (shade_val < -0.22) | ((Hz < 16.5) & (Hy < 4.5)) | ((Hz < 20.4) & (Hy < -3.6))
        hair_col = np.where(m_dark, P["HAIR_DEEP"], hair_col)
        hair_col = np.where(m_surf & (shade_val > 0.75) & (Hz >= 22.4), P["HAIR_MID"], hair_col)
        hi, hi_b = P["HAIR_HI"], P["HAIR_HI_B"]

    # Crisp anime hair sheen bands
    front_sheen = (
        m_surf & (Hy < -1.8) & (np.abs(Hx) < 4.2)
        & (
            ((np.abs((Hx + 2.35) + 0.26 * (Hz - 24.0)) < 0.50) & (Hz >= 23.2) & (Hz <= 25.2))
            | ((np.abs(Hx - 0.10) < 0.45) & (Hz >= 23.8) & (Hz <= 25.8))
            | ((np.abs((Hx - 2.45) - 0.26 * (Hz - 24.0)) < 0.50) & (Hz >= 23.2) & (Hz <= 25.2))
        )
    )
    side_sheen = (
        m_surf & (np.abs(Hx) >= 3.5) & (np.abs(Hx) <= 6.2)
        & (
            ((np.abs(Hy + 1.55) < 0.48) & (Hz >= 22.6) & (Hz <= 24.6))
            | ((np.abs(Hy - 0.65) < 0.48) & (Hz >= 22.8) & (Hz <= 24.8))
        )
    )
    back_crown = (
        m_surf & (Hy > 1.5) & (np.abs(Hx) < 3.8)
        & (
            ((np.abs((Hx + 1.65) + 0.24 * (Hz - 25.4)) < 0.54) & (Hz >= 24.2) & (Hz <= 26.6))
            | ((np.abs((Hx - 1.55) - 0.24 * (Hz - 25.4)) < 0.54) & (Hz >= 24.2) & (Hz <= 26.6))
        )
    )
    hair_col = np.where(front_sheen | side_sheen, hi, hair_col)
    hair_col = np.where(back_crown & top_exp, hi, hair_col)
    hair_col = np.where(back_crown & rear_exp & ~top_exp, hi_b, hair_col)

    return np.where(m_hair, hair_col, col)


def _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, is_ssj):
    """Paint tight palm ki glow, hurt shock marks, rain-puddle ripples, and power-up wisps."""
    # 1. Tight Ki glow attached cleanly at intact right hand (ki_blast_0..2)
    if pose["ki_spark"] is not None and pose["ki_spark"][3] > 0.0:
        kx, ky, kz, kr = pose["ki_spark"]
        kx *= _W_SC
        kz *= _H_SC
        d_ki = np.sqrt((X - kx) ** 2 + (Y - ky) ** 2 + (Z - kz) ** 2)
        m_ki = d_ki <= kr
        ki_outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        col = np.where(m_ki, np.where(d_ki <= kr * 0.58, P["KI_CORE"], ki_outer), col)

    # 2. Crisp white shock/sweat burst ticks cleanly above top-right of crown (hurt_0..2, matches a2:d1!)
    # Note: from North view (facing=north), character's RIGHT (-X) is on viewer's RIGHT!
    if pose["marks"]:
        d_m1 = sd_capsule(Hx, Hy, Hz, -6.2, 0.2, 30.0, -7.8, 0.2, 32.0, 0.50, 0.36)
        d_m2 = sd_capsule(Hx, Hy, Hz, -7.6, 0.2, 27.6, -9.4, 0.2, 28.4, 0.46, 0.34)
        d_marks = np.minimum(d_m1, d_m2)
        if pose["marks"] >= 2:
            d_m3 = sd_capsule(Hx, Hy, Hz, -3.4, 0.2, 31.6, -4.0, 0.2, 33.8, 0.50, 0.36)
            d_marks = np.minimum(d_marks, d_m3)
        col = np.where((d_marks <= 0.0) & (col == 0), P["ARC_HI"], col)

    # 3. Ground-contact rain puddle splash rings (ko_1 knees & ko_3 flat rain collapse!)
    if pose["puddle_splash"] == 1:
        # Compact cyan/white splash rim right under grounded knees (Z=0..1.2, 6-connected to knees!)
        d_sp1 = sd_ellipsoid(X, Y, Z, -2.55, -1.55, 0.45, 2.35, 2.25, 0.65)
        d_sp2 = sd_ellipsoid(X, Y, Z,  2.55, -1.15, 0.45, 2.35, 2.25, 0.65)
        d_sp = np.maximum(np.minimum(d_sp1, d_sp2), -Z)
        m_sp = (d_sp <= 0.0) & (col == 0)
        col = np.where(m_sp, np.where(Z > 0.55, P["ARC_HI"], P["KI_CYAN"]), col)
    elif pose["puddle_splash"] == 2:
        # Thin flat rain puddle halo hugging Z=0 around collapsed Future Gohan (matches ko_3!)
        d_pud1 = sd_ellipsoid(X, Y, Z, 0.0, -2.0, 0.35, 5.4, 8.8, 0.55)
        d_pud2 = sd_ellipsoid(X, Y, Z, 0.0,  5.5, 0.35, 4.4, 6.2, 0.50)
        d_pud = np.maximum(smin(d_pud1, d_pud2, 0.8), -Z)
        m_pud = (d_pud <= 0.0) & (col == 0)
        # Crisp white specular splash flecks along puddle rim
        rim = (d_pud > -0.65) & ((np.sin(X * 1.9 + Y * 1.3) > 0.35))
        col = np.where(m_pud, np.where(rim, P["ARC_HI"], P["KI_CYAN"]), col)

    # 4. Ground-anchored flared golden power-up wisps (transform_1 / transform_2)
    if pose["aura_wisps"]:
        aura_outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        w, h = _W_SC, _H_SC
        wisps = [
            ((-3.6 * w, 0.2, 1.0), (-7.4 * w, 0.8, 8.4 * h), (-6.6 * w, 1.2, 17.5 * h), 1.60, 1.00, 0.35),
            (( 3.6 * w, 0.2, 1.0), ( 7.4 * w, 0.8, 8.8 * h), ( 6.6 * w, 1.2, 18.2 * h), 1.60, 1.00, 0.35),
            ((-2.8 * w, 1.5, 2.2), (-5.0 * w, 3.6, 11.8 * h), (-3.6 * w, 4.2, 20.8 * h), 1.40, 0.85, 0.34),
            (( 2.8 * w, 1.5, 2.2), ( 5.0 * w, 3.6, 11.8 * h), ( 3.6 * w, 4.2, 20.8 * h), 1.40, 0.85, 0.34),
            (( 0.0,     2.6, 5.0), ( 0.2 * w, 5.2, 13.8 * h), ( 0.0,     5.2, 22.5 * h), 1.40, 0.80, 0.34),
        ]
        d_aura = np.full_like(X, 1e6)
        for fp0, fp1, fp2, r0, r1, r2 in wisps:
            d_aura = np.minimum(d_aura, sd_bezier_spike(X, Y, Z, fp0, fp1, fp2, r0, r1, r2, steps=9))
        m_aura = (d_aura <= 0.0) & (col == 0)
        col = np.where(m_aura, np.where(d_aura <= -0.35, P["KI_CORE"], aura_outer), col)

    return col


def _crop_symmetric(col):
    """Crop empty X/Y margin symmetrically while keeping a 1-voxel border and Z=0 ground."""
    col = clean_isolated(col)
    occ = col != 0
    if not occ.any():
        return col
    sz, sy, sx = col.shape
    xs = np.flatnonzero(occ.any(axis=(0, 1)))
    ys = np.flatnonzero(occ.any(axis=(0, 2)))
    zs = np.flatnonzero(occ.any(axis=(1, 2)))

    hx = max(sx / 2.0 - xs[0], xs[-1] + 1 - sx / 2.0)
    hy = max(sy / 2.0 - ys[0], ys[-1] + 1 - sy / 2.0)
    kx = int(math.ceil(hx)) + 1
    ky = int(math.ceil(hy)) + 1

    new_sx = 2 * kx
    new_sy = 2 * ky
    new_sz = int(zs[-1]) + 2
    out = np.zeros((new_sz, new_sy, new_sx), dtype=np.uint8)

    dx = (new_sx - sx) // 2
    dy = (new_sy - sy) // 2
    src_x0 = max(0, -dx)
    src_x1 = min(sx, new_sx - dx)
    dst_x0 = max(0, dx)
    dst_x1 = dst_x0 + (src_x1 - src_x0)

    src_y0 = max(0, -dy)
    src_y1 = min(sy, new_sy - dy)
    dst_y0 = max(0, dy)
    dst_y1 = dst_y0 + (src_y1 - src_y0)

    copy_z = min(sz, new_sz)
    out[:copy_z, dst_y0:dst_y1, dst_x0:dst_x1] = col[:copy_z, src_y0:src_y1, src_x0:src_x1]
    assert max(out.shape) <= 255, f"Grid too large: {out.shape}"
    return np.ascontiguousarray(out)


def build(form_name, pose_name):
    """Build 2x sculpted voxel grid col[z, y, x] (uint8) for Future Gohan."""
    if form_name not in FORMS:
        raise ValueError(f"Unknown Future Gohan form: {form_name!r} (expected one of {sorted(FORMS)})")
    if pose_name not in POSES:
        raise ValueError(f"Unknown Future Gohan pose: {pose_name!r}")

    is_ssj = form_name == "gohan_future_ssj"
    pose = POSES[pose_name]

    gx, gy, gz = pose["grid_pad"]
    sx = int(gx + 10)
    sy = int(gy + 10)
    sz = int(gz + 8)
    sx += sx % 2
    sy += sy % 2

    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * _SCALE
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * _SCALE
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * _SCALE
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    col = np.zeros((sz, sy, sx), dtype=np.uint8)

    # 1. Torso & Head transforms
    to = pose["torso_offset"]
    t_rot = pose["torso_rot"]
    if pose["fly_mode"]:
        torso_pivot_w = (to[0], to[1] + 0.35, 11.4 + to[2])
    elif pose["ko_flat"]:
        torso_pivot_w = (to[0], to[1] + 0.50, 3.05 + to[2])
    else:
        torso_pivot_w = (to[0], to[1], 10.5 * _H_SC + to[2])
    torso_local_p = (0.0, 0.0, 10.5 * _H_SC)
    Tx, Ty, Tz = _inv_transform(X, Y, Z, torso_pivot_w, t_rot, torso_local_p)

    neck_rel_w = _fwd_rotate((0.0, 0.0, (14.4 - 10.5) * _H_SC), t_rot)
    ho = pose["head_offset"]
    if pose["fly_mode"]:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] - 0.90 + ho[1],
            torso_pivot_w[2] + neck_rel_w[2] + 0.80 + ho[2],
        )
    elif pose["ko_flat"]:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] - 1.35 + ho[1],
            3.75 + ho[2],
        )
    else:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] + ho[1],
            torso_pivot_w[2] + neck_rel_w[2] + ho[2],
        )
    Hx, Hy, Hz = _inv_transform(X, Y, Z, head_pivot_w, pose["head_rot"], (0.0, 0.0, 14.4))

    # 2. Legs & Boots (orange trousers + blue/orange-band boots)
    col = _paint_legs_and_boots(col, X, Y, Z, pose)

    # 3. Torso & Outfit (orange gi + blue V-neck + back Han kanji + twin-tail blue sash)
    col, m_torso = _paint_torso_and_outfit(col, Tx, Ty, Tz, pose)

    # 4. Intact Right Arm (-X) & Empty Dangling Royal-Blue Left Sleeve (+X)
    col = _paint_arms_and_empty_sleeve(col, X, Y, Z, pose)

    # 5. Neck (deep shaded under-chin anchor)
    d_neck = sd_capsule(Tx, Ty, Tz, 0.0, 0.0, 13.0 * _H_SC, 0.0, -0.1, 15.2 * _H_SC, 1.70 * _W_SC, 1.60 * _W_SC)
    col = np.where((d_neck <= 0.0) & ~m_torso, P["SKIN_DEEP"], col)

    # 6. Head, Face, Left-Cheek Scar & Wrapped Expressions
    col, m_head, d_ears = _paint_head_and_face(col, Hx, Hy, Hz, is_ssj, pose["expr"])

    # 7. Future Gohan's Compact Spiky Hair (SSJ Gold or Base Black)
    col = _paint_hair(col, Hx, Hy, Hz, is_ssj, m_head, d_ears, m_torso, Ty, pose["hair_wind"])

    # 8. Palm Ki Flare, Hurt Shock Marks, Rain Puddle Ripples & Power-Up Wisps
    col = _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, is_ssj)

    # Ground-clamp ko_flat poses so no hair/chin/puddle drops below Z=0
    return _crop_symmetric(col)
