#!/usr/bin/env python3
"""Sculpted 2x voxel generator for Vegeta (cids 137-140: Base, SSJ, and NPC forms)."""
import math

import numpy as np

from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.palette import P
from playable_vox.vegeta_poses import POSES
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

FORMS = {"vegeta_base", "vegeta_ssj"}

W_SC = 1.04
H_SC = 1.04
VOX = 0.50

_SKIN = (P["SKIN_W_HI"], P["SKIN_W_MID"], P["SKIN_W_SHADE"], P["SKIN_W_DEEP"])
_BLUE = (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"])
_WHITE = (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"])
_GOLD = (P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"])


def _shade(d, ramp, t=(0.36, -0.04, -0.40), light=None, curv_k=0.0):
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


def _world_of_torso(p_local, torso_pivot_w, t_rot, torso_local_p):
    rel = (p_local[0] - torso_local_p[0], p_local[1] - torso_local_p[1], p_local[2] - torso_local_p[2])
    r = _fwd_rotate(rel, t_rot)
    return (torso_pivot_w[0] + r[0], torso_pivot_w[1] + r[1], torso_pivot_w[2] + r[2])


def _leg_joints(pose, key):
    hip, knee, ank, toe = pose[key]
    fly = pose["fly_mode"]
    ko = pose["ko_flat"]
    if fly:
        hx_s, kx_s, ax_s, hz_drop = 0.58, 0.72, 0.82, 0.0
    elif ko:
        hx_s, kx_s, ax_s, hz_drop = 0.64, 0.86, 0.98, 0.0
    else:
        hx_s, kx_s, ax_s, hz_drop = 0.54, 0.82, 1.08, 0.15

    hx, hy, hz = hip[0] * hx_s * W_SC, hip[1], hip[2] * H_SC - hz_drop
    kx, ky, kz = knee[0] * kx_s * W_SC, knee[1], knee[2] * H_SC
    ax, ay, az = ank[0] * ax_s * W_SC, ank[1], ank[2] * H_SC
    grounded = (not fly) and (not ko) and (ank[2] < 2.75)
    if grounded:
        az = ank[2]
    tv = (toe[0] * (1.28 if not fly else 0.9), toe[1], toe[2])
    return (hx, hy, hz), (kx, ky, kz), (ax, ay, az), tv, grounded


def _paint_legs_and_boots(col, X, Y, Z, pose):
    """Sculpt royal-blue pelvis/thighs and tall white Saiyan boots with refined golden toe caps."""
    r_leg = _leg_joints(pose, "r_leg")
    l_leg = _leg_joints(pose, "l_leg")
    legs = (r_leg, l_leg)

    pelv_drop = 0.55 if not (pose["fly_mode"] or pose["ko_flat"]) else 0.15
    d_pelvis = sd_capsule(
        X, Y, Z,
        r_leg[0][0], r_leg[0][1], r_leg[0][2] - pelv_drop,
        l_leg[0][0], l_leg[0][1], l_leg[0][2] - pelv_drop,
        1.82 * W_SC, 1.82 * W_SC,
    )

    leg_sdfs = []
    for hip, knee, ank, _, _ in legs:
        d_th = sd_capsule(X, Y, Z, *hip, *knee, 1.88 * W_SC, 1.62 * W_SC)
        d_cf = sd_capsule(X, Y, Z, *knee, *ank, 1.58 * W_SC, 1.38 * W_SC)
        leg_sdfs.append(smin(d_th, d_cf, 0.35))
    d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.45), d_pelvis, 0.45)

    hz_avg = 0.5 * (r_leg[0][2] + l_leg[0][2])
    kz_avg = 0.5 * (r_leg[1][2] + l_leg[1][2])
    leg_c = _shade(d_legs, _BLUE, t=(0.34, -0.04, -0.38), curv_k=0.65)
    leg_c = np.where((np.abs(X) < 0.32) & (Z < hz_avg - 0.20) & (Z > kz_avg - 0.3), P["BLUE_DEEP"], leg_c)
    col = np.where(d_legs <= 0.0, leg_c, col)

    # Tall white shin-high Saiyan boots + flared top cuff + refined golden toe-tip cap
    for _, knee, ank, tv, grounded in legs:
        ax, ay, az = ank
        kx, ky, kz = knee
        # Boot shaft starts high on shin (t ~ 0.14 below knee) matching 2D tall white boots
        shaft_top = (kx + (ax - kx) * 0.12, ky + (ay - ky) * 0.12, kz + (az - kz) * 0.12)
        d_shaft = sd_capsule(X, Y, Z, *shaft_top, ax, ay, az, 1.66 * W_SC, 1.56 * W_SC)
        d_cuff = sd_ellipsoid(X, Y, Z, *shaft_top, 1.78 * W_SC, 1.78 * W_SC, 0.65)

        tx, ty, tz = ax + tv[0] * W_SC, ay + tv[1], az + tv[2]
        hx, hy, hz = ax - tv[0] * 0.32, ay - tv[1] * 0.42, az + tv[2] * 0.90
        d_foot = sd_capsule(X, Y, Z, hx, hy, hz, tx, ty, tz, 1.54 * W_SC, 1.46 * W_SC)
        d_boot = smin(smin(d_shaft, d_cuff, 0.25), d_foot, 0.38)
        if grounded:
            d_boot = np.maximum(d_boot, -Z)

        m_boot = d_boot <= 0.0
        ndl_b, _ = sdf_light_and_crease(d_boot)
        bc = cel_ramp_4(ndl_b, P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"], 0.34, -0.06, -0.48)

        # Crisp shadow rim at top boot cuff where white boot meets royal-blue thigh
        t_shin = _along(X, Y, Z, knee, ank)
        bc = np.where((t_shin < 0.20) & (d_cuff <= 0.25), P["WHITE_DEEP"], bc)

        # Refined golden toe-tip cap strictly on the very front nose of the boot
        toe_dist = np.sqrt((X - tx) ** 2 + (Y - ty) ** 2 + (Z - tz) ** 2)
        fwd_dir = (tx - hx, ty - hy, tz - hz)
        f_len = math.sqrt(fwd_dir[0] ** 2 + fwd_dir[1] ** 2 + fwd_dir[2] ** 2) + 1e-9
        t_foot = ((X - hx) * fwd_dir[0] + (Y - hy) * fwd_dir[1] + (Z - hz) * fwd_dir[2]) / (f_len * f_len)
        m_tip = (toe_dist < 1.48) & (t_foot > 0.68)
        gc = cel_ramp_4(ndl_b, P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"], 0.26, -0.10, -0.48)
        bc = np.where(m_tip, gc, bc)

        # Crisp dark sole grounding the boot cleanly
        if grounded:
            bc = np.where(Z < 0.78, P["DARK_DEEP"], bc)
        else:
            bc = np.where((Z - min(tz, hz)) < -0.72, P["DARK_DEEP"], bc)

        col = np.where(m_boot, bc, col)

    return col


def _paint_torso_and_armor(col, Tx, Ty, Tz):
    """Sculpt Cell-saga Bulma-made Saiyan battle armor (no shoulder pads) over royal-blue suit."""
    X0 = Tx / W_SC
    Y0 = Ty / (0.5 + 0.5 * W_SC)
    Z = Tz / H_SC

    taper = 1.0 - 0.14 * np.exp(-((Z - 8.95) / 2.20) ** 2)
    X = X0 / taper
    Y = Y0 / (taper * 0.88)

    # 1. Royal-blue athletic undersuit + neat neck collar
    d_suit = sd_round_box(X, Y, Z, 0.0, 0.0, 9.7, 4.10, 2.98, 4.05, 1.32)
    d_collar = sd_capsule(X, Y, Z, 0.0, 0.0, 12.8, 0.0, -0.05, 14.35, 2.25, 1.98)
    d_suit_all = smin(d_suit, d_collar, 0.45)
    m_suit = d_suit_all <= 0.0
    sc = _shade(d_suit_all, _BLUE, t=(0.34, -0.04, -0.38))
    sc = np.where((Z > 13.75) & (d_collar <= 0.10), P["BLUE_DEEP"], sc)
    col = np.where(m_suit, sc, col)

    # 2. Crisp white torso armor plate (NO shoulder pads — leaves royal-blue deltoids visible!)
    d_plate = sd_round_box(X, Y, Z, 0.0, 0.0, 11.15, 4.28, 3.22, 2.55, 0.82)
    # Sculpted slight pectoral relief on upper front chest
    d_pec_l = sd_ellipsoid(X, Y, Z, -1.70, -2.55, 12.15, 1.85, 0.95, 1.05)
    d_pec_r = sd_ellipsoid(X, Y, Z, 1.70, -2.55, 12.15, 1.85, 0.95, 1.05)
    d_plate = smin(d_plate, np.minimum(d_pec_l, d_pec_r), 0.35)
    # Trim shoulder armholes cleanly so blue sleeves emerge naturally
    d_arm_cut = np.minimum(
        sd_ellipsoid(X, Y, Z, -4.55, 0.0, 12.55, 1.35, 2.25, 1.55),
        sd_ellipsoid(X, Y, Z, 4.55, 0.0, 12.55, 1.35, 2.25, 1.55),
    )
    d_plate = np.maximum(d_plate, -d_arm_cut)

    m_plate = d_plate <= 0.0
    ndl_p, curv_p = sdf_light_and_crease(d_plate)
    # Compensate back-face armor lighting slightly so rear white plate & twin gold ribs stay crisp at 180 deg
    back_lift = np.where(Y > 1.8, 0.34, 0.0)
    pc = cel_ramp_4(
        ndl_p + back_lift + 0.45 * np.clip(curv_p, -0.45, 0.25),
        P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"],
        0.28, -0.10, -0.48,
    )

    # Crisp dark armor hem trim & subtle center sternum contour
    m_trim = (Z < 8.88) | (Z > 13.48) | ((np.abs(X) < 0.24) & (Y < -2.4) & (Z > 11.1) & (Z < 13.2))
    pc = np.where(m_trim, P["WHITE_DEEP"], pc)

    # Iconic Cell-saga Saiyan ribbed gold abdominal plate (front tapered + twin rear angled plates)
    ax = np.abs(X)
    # Front tapered gold rib panel.
    rib_half_w = 2.65 - 0.60 * np.clip((11.15 - Z) / 2.1, 0.0, 1.0)
    m_front_ribs = (Y < -2.25) & (Z >= 9.05) & (Z <= 11.20) & (ax <= rib_half_w)
    # Rear twin angled gold plates.
    m_back_ribs = (Y > 2.15) & (Z >= 9.35) & (Z <= 11.65) & (ax >= 0.40) & (ax <= 3.35)
    # Side horizontal wrap rib lines connecting front & back armor subtly
    m_side_rib = (ax > 3.20) & (Z >= 9.35) & (Z <= 10.75) & (np.abs(Y) <= 2.35)

    m_gold_ribs = m_front_ribs | m_back_ribs | m_side_rib
    gc_r = cel_ramp_4(ndl_p + back_lift, P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"], 0.22, -0.14, -0.50)
    pc = np.where(m_gold_ribs, gc_r, pc)
    # Crisp dark horizontal rib grooves separating two clean armor segments
    m_groove = m_gold_ribs & (
        (np.abs(Z - 10.12) < 0.24)
        | (np.abs(Z - 9.08) < 0.18)
        | (np.abs(Z - 11.18) < 0.18)
    )
    pc = np.where(m_groove, P["GOLD_DEEP"], pc)
    # Crisp white-deep border around rear spine gap
    pc = np.where((Y > 2.20) & (ax < 0.42) & (Z >= 9.25) & (Z <= 11.85), P["WHITE_DEEP"], pc)
    col = np.where(m_plate, pc, col)

    # 3. Gold shoulder straps hugging smoothly over both shoulders front-to-back
    d_straps = np.minimum(
        sd_round_box(X, Y, Z, -2.42, 0.0, 13.72, 0.92, 3.00, 0.52, 0.24),
        sd_round_box(X, Y, Z, 2.42, 0.0, 13.72, 0.92, 3.00, 0.52, 0.24),
    )
    # Front/back strap clasp tabs stepping onto upper chest/back
    d_clasps = np.minimum(
        sd_round_box(ax, Y, Z, 2.42, -2.85, 13.10, 0.88, 0.55, 0.72, 0.22),
        sd_round_box(ax, Y, Z, 2.42, 2.85, 13.10, 0.88, 0.55, 0.72, 0.22),
    )
    d_strap_all = smin(d_straps, d_clasps, 0.22)
    m_str = d_strap_all <= 0.0
    st_c = _shade(d_strap_all, _GOLD, t=(0.30, -0.06, -0.42))
    st_c = np.where(m_str & (np.abs(Z - 12.45) < 0.20) & (np.abs(Y) > 2.4), P["GOLD_DEEP"], st_c)
    col = np.where(m_str, st_c, col)

    return col, m_suit | m_plate | m_str


def _paint_arms_and_gauntlets(col, X, Y, Z, pose, torso_pivot_w, t_rot, torso_local_p):
    """Sculpt royal-blue arms, flared white Saiyan gauntlets/gloves, and fists/open palms."""
    for arm_key, hand_key, side in (("r_arm", "r_hand", -1.0), ("l_arm", "l_hand", 1.0)):
        sh_loc, el, hd = pose[arm_key]
        sh_l = (sh_loc[0] * W_SC, sh_loc[1], sh_loc[2] * H_SC)
        s = _world_of_torso(sh_l, torso_pivot_w, t_rot, torso_local_p)
        e = (el[0] * W_SC, el[1], el[2] * H_SC)
        h = (hd[0] * W_SC, hd[1], hd[2] * H_SC)

        # Royal-blue athletic upper arm + upper forearm
        d_up = sd_capsule(X, Y, Z, *s, *e, 1.48 * W_SC, 1.24 * W_SC)
        d_lo = sd_capsule(X, Y, Z, *e, *h, 1.24 * W_SC, 1.12 * W_SC)
        d_arm = smin(d_up, d_lo, 0.32)
        m_arm = d_arm <= 0.0
        ac = _shade(d_arm, _BLUE, t=(0.34, -0.04, -0.38))
        col = np.where(m_arm, ac, col)

        # Crisp white flared Saiyan gauntlet covering lower forearm (t >= 0.26 along elbow -> hand)
        cuff_p = (e[0] + (h[0] - e[0]) * 0.28, e[1] + (h[1] - e[1]) * 0.28, e[2] + (h[2] - e[2]) * 0.28)
        d_gaunt = sd_capsule(X, Y, Z, *cuff_p, *h, 1.40 * W_SC, 1.22 * W_SC)
        d_cuff_ring = sd_ellipsoid(X, Y, Z, *cuff_p, 1.48 * W_SC, 1.48 * W_SC, 0.72)
        d_glove_shaft = smin(d_gaunt, d_cuff_ring, 0.20)
        t_fore = _along(X, Y, Z, e, h)
        m_gaunt = (d_glove_shaft <= 0.0) & (t_fore >= 0.16)
        gc = _shade(d_glove_shaft, _WHITE, t=(0.34, -0.06, -0.46))
        gc = np.where((t_fore < 0.30) & (d_cuff_ring <= 0.22), P["WHITE_DEEP"], gc)
        col = np.where(m_gaunt, gc, col)

        # Sculpted white-gloved hand: clenched fist OR open splayed firing palm
        if pose[hand_key] == "palm":
            d_palm = sd_ellipsoid(X, Y, Z, *h, 1.38 * W_SC, 0.88 * W_SC, 1.52 * W_SC)
            d_thumb = sd_ellipsoid(X, Y, Z, h[0] - side * 1.05, h[1] - 0.15, h[2] + 0.55, 0.58, 0.55, 0.72)
            d_hand = smin(d_palm, d_thumb, 0.22)
        else:
            d_fist = sd_round_box(X, Y, Z, *h, 1.26 * W_SC, 1.28 * W_SC, 1.26 * W_SC, 0.78)
            d_thumb = sd_ellipsoid(X, Y, Z, h[0] - side * 0.75, h[1] - 0.65, h[2] + 0.35, 0.62, 0.58, 0.68)
            d_hand = smin(d_fist, d_thumb, 0.22)
        m_hand = d_hand <= 0.0
        hc = _shade(d_hand, _WHITE, t=(0.34, -0.06, -0.46))
        col = np.where(m_hand, hc, col)

    return col


def _paint_head_and_face(col, Hx, Hy, Hz, is_ssj, expr):
    """Sculpt Vegeta's determined chibi head, warm tan skin, and temple-wrapped fierce glare."""
    s_hi, s_mid, s_sh, s_deep = _SKIN
    s_ear = P["SKIN_W_EAR"]

    d_skull = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.10, 20.35, 5.38, 5.15, 5.20)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.78, 17.35, 5.18, 4.95, 2.75)
    d_chin = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.35, 15.55, 3.50, 3.65, 1.38)
    d_head = smin(smin(d_skull, d_cheeks, 0.85), d_chin, 0.65)
    # Crisp anime nose bridge/tip for unmistakable profile silhouette
    d_nose = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.54, 17.20, 0.62, 0.66, 0.56)
    d_head = smin(d_head, d_nose, 0.28)

    d_ear_l = sd_ellipsoid(Hx, Hy, Hz, -5.58, 0.25, 17.55, 1.08, 1.28, 1.65)
    d_ear_r = sd_ellipsoid(Hx, Hy, Hz, 5.58, 0.25, 17.55, 1.08, 1.28, 1.65)
    d_ears = np.minimum(d_ear_l, d_ear_r)
    d_all = smin(d_head, d_ears, 0.20)
    m_head = d_all <= 0.0

    ndl_h, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    hc = cel_ramp_4(ndl_h, s_hi, s_mid, s_sh, s_deep, t_hi=0.50, t_mid=0.06, t_sh=-0.30)
    # Keep front cheek/forehead plane crisp & bright for clear facial readability
    hc = np.where((Hy < -3.9) & (Hz >= 16.2) & (Hz <= 20.6) & (Hx < 2.6) & (Hx > -4.2), s_hi, hc)
    # Subtle brow-ridge & jawline shading
    hc = np.where((Hz < 15.60) & (Hy > -4.5), s_sh, hc)
    hc = np.where((Hz < 15.00) & (Hy > -3.4), s_deep, hc)
    hc = np.where((Hy < -5.1) & (np.abs(Hx) < 0.72) & (Hz >= 16.4) & (Hz <= 16.85), s_sh, hc)

    m_ear_z = (np.abs(Hx) > 5.05) & (d_ears <= 0.15)
    hc = np.where(m_ear_z, s_ear, hc)
    hc = np.where(m_ear_z & (Hy < 0.1) & (np.abs(Hz - 17.45) < 0.80) & (np.abs(Hx) < 6.1), s_deep, hc)
    hc = np.where(m_ear_z & (Hz > 18.1) & (Hy < 0.4), s_mid, hc)

    # Wrap facial features smoothly around the front-temple curve so Vegeta's glare survives 90 deg profile!
    ax = np.abs(Hx)
    # Angular wrap coordinate u (~ |Hx| at center, extending smoothly onto temple curve)
    ang = np.arctan2(ax, np.maximum(0.4, -(Hy + 0.45)))
    u = ang * 5.25
    m_face = m_head & (Hy < -2.05) & (u < 4.55)
    m_front = m_head & (Hy < -3.85)

    # Mouth (proud scowl / smirk, battle shout, clenched grit, or hurt/ko)
    if expr == "shout":
        m_mouth = m_front & ((Hx / 1.48) ** 2 + ((Hz - 15.65) / 0.88) ** 2 <= 1.0)
        hc = np.where(m_mouth, P["SHOUT_IN"], hc)
        hc = np.where(m_mouth & (Hz >= 16.02), P["EYE_WHITE"], hc)
    elif expr == "grit":
        m_mouth = m_front & (ax <= 1.45) & (np.abs(Hz - 15.72) < 0.42)
        hc = np.where(m_mouth, P["EYE_WHITE"], hc)
        hc = np.where(m_front & (ax <= 1.58) & (np.abs(np.abs(Hz - 15.72) - 0.40) < 0.18), s_deep, hc)
    elif expr == "hurt":
        m_mouth = m_front & ((Hx / 1.32) ** 2 + ((Hz - 15.60) / 0.72) ** 2 <= 1.0)
        hc = np.where(m_mouth, P["SHOUT_IN"], hc)
        hc = np.where(m_mouth & (Hz >= 15.92), P["EYE_WHITE"], hc)
    elif expr == "ko":
        hc = np.where(m_front & (ax <= 0.95) & (np.abs(Hz - 15.65) < 0.28), P["BLINK_LASH"], hc)
    else:
        # Proud Vegeta scowl / slight confident smirk
        smirk_z = 15.72 + 0.08 * Hx - 0.05 * Hx * Hx
        hc = np.where(m_front & (ax <= 1.35) & (np.abs(Hz - smirk_z) < 0.30), P["MOUTH"], hc)
        hc = np.where(m_front & (ax <= 0.65) & (np.abs(Hz - 15.18) < 0.18), s_sh, hc)

    # Eyes & fierce angled V-brows (wrapped cleanly onto temples via u!)
    brow_hi = P["SSJ_SH"] if is_ssj else P["EYE_BROW"]
    brow_lo = P["SSJ_DEEP"] if is_ssj else P["EYE_BROW"]
    brow_z = 19.08 + 0.40 * (u - 1.15)
    m_brow = m_face & (u >= 0.72) & (u <= 4.05) & (Hz >= brow_z - 0.44) & (Hz <= brow_z + 0.40)

    if expr == "blink":
        # Closed eyelids (front and profile).
        lid_z = 17.55 + 0.16 * (u - 2.15)
        m_lid = m_face & (u >= 0.95) & (u <= 3.75) & (np.abs(Hz - lid_z) < 0.34)
        lid_c = P["SKIN_W_DEEP"] if is_ssj else P["EYE_BROW"]
        hc = np.where(m_lid, lid_c, hc)
        hc = np.where(m_brow, np.where(Hz > brow_z + 0.02, brow_hi, brow_lo), hc)
    elif expr in ("hurt", "ko"):
        w_top = 18.00 + 0.44 * (u - 1.30)
        w_bot = 18.00 - 0.44 * (u - 1.30)
        m_w = m_face & (u >= 1.00) & (u <= 3.70) & ((np.abs(Hz - w_top) < 0.34) | (np.abs(Hz - w_bot) < 0.34))
        hc = np.where(m_w, brow_lo, hc)
        hc = np.where(m_brow, brow_lo, hc)
    else:
        # Sharp narrow Saiyan prince eyes tucked tightly beneath angled V-brows
        m_eye = (
            m_face
            & (((u - 2.38) / 1.48) ** 2 + ((Hz - 17.92) / 1.26) ** 2 <= 1.05)
            & (Hz < brow_z - 0.14)
            & (Hz > 16.82)
        )
        hc = np.where(m_eye, P["EYE_WHITE"], hc)
        hc = np.where(m_eye & (Hz < 17.15), P["EYE_WHITE_S"], hc)

        if is_ssj:
            # Vivid emerald-teal SSJ iris (visible front, 3/4, AND 90 deg profile!)
            m_iris = m_eye & (((u - 2.05) / 0.96) ** 2 + ((Hz - 17.85) / 1.18) ** 2 <= 1.0)
            m_core = m_eye & (((u - 1.98) / 0.42) ** 2 + ((Hz - 17.85) / 0.65) ** 2 <= 1.0)
            hc = np.where(m_iris, P["EYE_SSJ"], hc)
            hc = np.where(m_iris & (Hz > 18.35), P["EYE_SSJ_DEEP"], hc)
            hc = np.where(m_core, P["EYE_PUPIL"], hc)
        else:
            # Intense dark Saiyan pupil wrapped slightly toward temple for profile glare
            m_pupil = m_eye & (((u - 2.02) / 0.82) ** 2 + ((Hz - 17.88) / 1.15) ** 2 <= 1.0)
            hc = np.where(m_pupil, P["EYE_PUPIL"], hc)

        # Crisp dark upper lash/shadow under brow
        m_lash = m_face & (u >= 0.95) & (u <= 3.85) & (np.abs(Hz - (brow_z - 0.36)) < 0.22) & ~m_eye
        hc = np.where(m_lash, brow_lo, hc)
        hc = np.where(m_brow, np.where(Hz > brow_z + 0.04, brow_hi, brow_lo), hc)

    col = np.where(m_head, hc, col)
    return col, m_head, d_ears


def _paint_vegeta_hair(col, Hx, Hy, Hz, is_ssj, m_head, d_ears, m_torso, Ty, hair_wind=None):
    """Sculpt Vegeta's signature widow's peak & backward-raked flame crown (Base & SSJ)."""
    tall = 0.85 if is_ssj else 0.0

    # 1. Full rear-wrapped skull cap + tapered nape (zero bald spot at 180 deg!)
    d_cap_top = sd_ellipsoid(Hx, Hy, Hz, 0.0, 1.05, 22.15, 5.75, 5.60, 4.45)
    d_nape = sd_ellipsoid(Hx, Hy, Hz, 0.0, 2.35, 18.25, 4.95, 3.85, 3.45)
    d_skull_cap = smin(d_cap_top, d_nape, 0.75)

    # Open face & twin symmetric receding M-shaped temple bays
    d_face_open = sd_ellipsoid(Hx, Hy, Hz, 0.0, -3.25, 17.35, 6.55, 4.35, 3.40)
    d_bay_l = sd_ellipsoid(Hx, Hy, Hz, -2.55, -4.35, 21.65, 1.92, 2.75, 2.25)
    d_bay_r = sd_ellipsoid(Hx, Hy, Hz, 2.55, -4.35, 21.65, 1.92, 2.75, 2.25)
    d_ear_open = np.minimum(
        sd_ellipsoid(Hx, Hy, Hz, -5.75, -0.05, 17.35, 2.05, 2.25, 2.05),
        sd_ellipsoid(Hx, Hy, Hz, 5.75, -0.05, 17.35, 2.05, 2.25, 2.05),
    )

    d_cap = np.maximum(d_skull_cap, -d_face_open)
    d_cap = np.maximum(d_cap, -np.minimum(d_bay_l, d_bay_r))
    d_cap = np.maximum(d_cap, -d_ear_open)

    # Razor-sharp iconic center widow's peak descending cleanly between his V-brows
    d_peak = sd_bezier_spike(
        Hx, Hy, Hz,
        (0.0, -2.95, 24.35), (0.0, -4.95, 22.15), (0.0, -5.28, 19.65),
        1.48, 0.84, 0.22, steps=8,
    )
    d_cap = smin(d_cap, d_peak, 0.30)

    # 2. Iconic swept-up-and-back flame spikes (matching front flame + 35-40 deg backward-raked profile!)
    spikes = [
        # Central broad tapering flame crown (raked cleanly backward in profile!)
        ((0.0, 0.30, 24.4), (0.0, 2.20, 28.9 + tall * 0.45), (0.0, 4.00, 32.6 + tall), 3.15, 1.72, 0.28),
        # Twin upper-inner flame tongues curving inward smoothly into the flame crown
        ((-2.15, 0.25, 24.0), (-3.55, 1.90, 27.6 + tall * 0.35), (-2.10, 3.35, 30.8 + tall * 0.72), 2.50, 1.40, 0.26),
        ((2.15, 0.25, 24.0), (3.55, 1.90, 27.6 + tall * 0.35), (2.10, 3.35, 30.8 + tall * 0.72), 2.50, 1.40, 0.26),
        # Twin mid-side upward-swept flame flicks (classic Vegeta wide-to-tapered flame flare!)
        ((-4.25, 0.55, 22.0), (-6.10, 1.85, 25.0), (-4.70, 3.15, 28.2 + tall * 0.45), 2.25, 1.32, 0.26),
        ((4.25, 0.55, 22.0), (6.10, 1.85, 25.0), (4.70, 3.15, 28.2 + tall * 0.45), 2.25, 1.32, 0.26),
        # Twin lower-temple upturned tufts above ears
        ((-4.85, 0.95, 20.4), (-6.25, 2.05, 22.4), (-5.50, 2.95, 24.7), 1.70, 0.98, 0.24),
        ((4.85, 0.95, 20.4), (6.25, 2.05, 22.4), (5.50, 2.95, 24.7), 1.70, 0.98, 0.24),
        # Three stacked rear profile flame spikes.
        # (a) Upper-rear sweeping flame
        ((0.0, 2.45, 24.5), (0.0, 5.20, 27.1), (0.0, 7.15, 29.4 + tall * 0.50), 2.70, 1.50, 0.28),
        ((-2.35, 2.65, 23.3), (-3.65, 5.05, 25.3), (-2.85, 6.55, 27.1 + tall * 0.30), 2.15, 1.24, 0.26),
        ((2.35, 2.65, 23.3), (3.65, 5.05, 25.3), (2.85, 6.55, 27.1 + tall * 0.30), 2.15, 1.24, 0.26),
        # (b) Mid-rear jutting flame spike
        ((0.0, 3.25, 21.6), (0.0, 5.80, 22.8), (0.0, 7.45, 23.9), 2.50, 1.40, 0.28),
        ((-2.45, 3.15, 20.8), (-3.75, 4.95, 21.4), (-3.25, 6.05, 21.8), 1.95, 1.10, 0.26),
        ((2.45, 3.15, 20.8), (3.75, 4.95, 21.4), (3.25, 6.05, 21.8), 1.95, 1.10, 0.26),
        # (c) Lower-rear tapered nape spike
        ((0.0, 3.45, 19.0), (0.0, 5.25, 18.8), (0.0, 6.05, 17.5), 2.40, 1.40, 0.35),
        # Tight tapered sideburns framing ears cleanly
        ((-4.75, -1.25, 21.1), (-5.05, -1.35, 19.1), (-4.75, -1.15, 17.2), 1.02, 0.68, 0.22),
        ((4.75, -1.25, 21.1), (5.05, -1.35, 19.1), (4.75, -1.15, 17.2), 1.02, 0.68, 0.22),
    ]

    d_hair = d_cap
    for p0, p1, p2, r0, r1, r2 in spikes:
        if hair_wind is not None and p2[2] > 23.0:
            pitch, trail = hair_wind
            w_k = (p2[2] - 22.5) / 10.5
            drift = (0.75 * trail, 1.75 + 0.95 * pitch, -0.55 - 0.35 * pitch + 0.25 * trail)
            p1 = tuple(a + 0.35 * w_k * v for a, v in zip(p1, drift, strict=True))
            p2 = tuple(a + w_k * v for a, v in zip(p2, drift, strict=True))
        d_s = sd_bezier_spike(Hx, Hy, Hz, p0, p1, p2, r0, r1, r2, steps=9)
        d_hair = smin(d_hair, d_s, 0.42)

    m_ear_prot = (d_ears <= 0.10) & (Hy < 0.95) & (Hz < 19.2)
    m_hair = (d_hair <= 0.0) & ~m_ear_prot & ~(m_head & (Hy < -2.35) & (Hz < 20.1))
    m_hair = m_hair & ~(m_torso & (Ty < 2.8))

    # 3. High-contrast anime cel shading matching Base & SSJ 2D sprites
    ndl, curv = sdf_light_and_crease(d_hair)
    shade_v = ndl + 1.05 * np.clip(curv, -0.60, 0.35)

    if is_ssj:
        # SSJ gold ramp: bright inner core on front and back flames to bronze roots.
        core_r = np.sqrt((Hx / 4.3) ** 2 + ((Hy - 2.2) / 5.8) ** 2 + ((Hz - 25.0) / 5.8) ** 2)
        back_glow = np.where((Hy > 0.8) & (Hz >= 19.5), 0.72 * np.clip(1.15 - np.abs(Hx) / 5.2, 0.0, 1.0), 0.0)
        glow_boost = 0.62 * np.clip(1.20 - core_r, 0.0, 1.0) + back_glow + np.clip((Hz - 22.8) / 10.0, -0.22, 0.28)
        sv = shade_v + glow_boost
        hc = cel_ramp_4(sv, P["SSJ_HI"], P["SSJ_BASE"], P["SSJ_SH"], P["SSJ_DEEP"], t_hi=0.78, t_mid=0.06, t_sh=-0.42)
        # Crisp warm burnt-bronze hairline roots & lower nape crease
        hc = np.where((Hz < 17.4) | ((Hz < 21.0) & (Hy < -3.6)), P["SSJ_DEEP"], hc)
        # Bright white-gold inner core on the rear flame.
        m_back_core = (Hy > 2.4) & (Hz >= 21.5) & (Hz <= 28.5) & (np.abs(Hx) < 3.0) & (curv > -0.15)
        hc = np.where(m_back_core, P["SSJ_HI_B"], hc)
    else:
        # Sleek jet-black Saiyan hair: rich ink-black body, deep valleys, cohesive upper flame ridge sheen!
        hc = np.full(Hx.shape, P["HAIR_BASE"], dtype=np.uint8)
        hc = np.where((shade_v < -0.26) | ((Hz < 17.6) & (Hy > 1.0)) | ((Hz < 20.5) & (Hy < -3.8)), P["HAIR_DEEP"], hc)
        # Smooth, cohesive anime blue-slate bevel along upper flame ridges (NO pinpoint dots!)
        m_ridge = (Hz >= 23.0) & (curv > 0.06) & (ndl > 0.36)
        hc = np.where(m_ridge, P["HAIR_MID"], hc)
        m_gloss = (Hz >= 24.4) & (Hz <= 29.0) & (curv > 0.14) & (ndl > 0.64) & (Hy < 1.8)
        hc = np.where(m_gloss, P["HAIR_HI"], hc)
        # Subtle dark slate rim on upper rear flame silhouette (zero bright white dots!)
        m_back_ridge = (Hy > 2.8) & (Hz >= 23.2) & (Hz <= 29.2) & (curv > 0.12) & (np.abs(Hx) < 3.6)
        hc = np.where(m_back_ridge, P["HAIR_MID"], hc)

    return np.where(m_hair, hc, col)


def _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose):
    """Paint kinetic strike arcs, Big Bang cyan energy waves, fidget Ki orb, and strain/hurt marks."""
    if pose["slash_arc"] is not None:
        for p0, p1, p2, r0, r1, r2, cmode in pose["slash_arc"]:
            sp0 = (p0[0] * W_SC, p0[1], p0[2] * H_SC)
            sp1 = (p1[0] * W_SC, p1[1], p1[2] * H_SC)
            sp2 = (p2[0] * W_SC, p2[1], p2[2] * H_SC)
            d_arc = sd_bezier_spike(X, Y, Z, sp0, sp1, sp2, r0, r1, r2, steps=12)
            m_arc = (d_arc <= 0.0) & (col == 0)
            if cmode == "cyan":
                core_c, outer_c = P["KI_CORE"], P["KI_CYAN"]
            elif cmode == "gold":
                core_c, outer_c = P["KI_CORE"], P["ARC_GOLD"]
            else:
                core_c, outer_c = P["ARC_HI"], P["ARC_MID"]
            col = np.where(m_arc, np.where(d_arc <= -0.22, core_c, outer_c), col)

    if pose["ki_orb"] is not None:
        kx, ky, kz, kr, kstyle = pose["ki_orb"]
        kx *= W_SC
        kz *= H_SC
        d_orb = np.sqrt((X - kx) ** 2 + (Y - ky) ** 2 + (Z - kz) ** 2) - kr
        if kstyle == "star":
            # Crisp 3D cross-star Ki flare (fidget f1/f3 matching anim 14!)
            d_rx = sd_ellipsoid(X, Y, Z, kx, ky, kz, kr * 1.48, kr * 0.55, kr * 0.45)
            d_rz = sd_ellipsoid(X, Y, Z, kx, ky, kz, kr * 0.45, kr * 0.55, kr * 1.55)
            d_orb = np.minimum(d_orb, np.minimum(d_rx, d_rz))
        elif kstyle == "bigbang":
            # Swirling energy ring + dense core around Vegeta's open right palm (anim 18 f0!)
            d_ring = np.abs(np.sqrt((Y - ky) ** 2 + (Z - kz) ** 2) - kr * 0.82)
            d_torus = np.sqrt(d_ring ** 2 + (X - kx) ** 2) - 0.52
            d_orb = np.minimum(d_orb * 1.15, d_torus)
        m_orb = d_orb <= 0.0
        col = np.where(m_orb, np.where(d_orb <= -kr * 0.40, P["KI_CORE"], P["KI_CYAN"]), col)

    # Intentional small 2D-faithful impact / strain marks (matching anim 2 & anim 4)
    marks = pose.get("marks")
    if marks == "hurt_0":
        for p0, p1 in (
            ((-6.2, -2.5, 25.4), (-7.6, -2.8, 26.8)),
            ((-4.6, -2.5, 27.6), (-5.5, -2.8, 29.2)),
        ):
            d_t = sd_capsule(Hx, Hy, Hz, *p0, *p1, 0.46, 0.34)
            col = np.where((d_t <= 0.0) & (col == 0), P["WHITE_HI"], col)
    elif marks == "hurt_1":
        for p0, p1 in (
            ((6.0, -2.4, 25.0), (7.5, -2.7, 26.5)),
            ((4.5, -2.4, 27.2), (5.4, -2.7, 28.9)),
        ):
            d_t = sd_capsule(Hx, Hy, Hz, *p0, *p1, 0.46, 0.34)
            col = np.where((d_t <= 0.0) & (col == 0), P["WHITE_HI"], col)
    elif marks is not None and marks.startswith("strain_"):
        step = int(marks.split("_")[1])
        bob = (0.0, 0.65, -0.20, 0.90)[step % 4]
        d_drop = sd_capsule(Hx, Hy, Hz, -5.2, -2.8, 25.6 + bob, -5.8, -3.0, 27.6 + bob, 0.52, 0.28)
        col = np.where((d_drop <= 0.0) & (col == 0), P["WHITE_HI"], col)

    return col


def _prune_specks(col, min_size=4):
    """Remove tiny unintended disconnected 1..3 voxel specks while keeping intentional marks (>= 8 vox)."""
    left = set(zip(*(p.tolist() for p in np.nonzero(col)), strict=True))
    out = col.copy()
    while left:
        seed = left.pop()
        comp = [seed]
        q = [seed]
        while q:
            z, y, x = q.pop()
            for nb in ((z, y, x - 1), (z, y, x + 1), (z, y - 1, x), (z, y + 1, x), (z - 1, y, x), (z + 1, y, x)):
                if nb in left:
                    left.remove(nb)
                    comp.append(nb)
                    q.append(nb)
        if len(comp) < min_size:
            for z, y, x in comp:
                out[z, y, x] = 0
    return out


def _crop_symmetric(col):
    """Crop empty margins symmetrically about X/Y center with 1-voxel safety pad on top & sides."""
    col = _prune_specks(clean_isolated(col), min_size=4)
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
    x0 = max(0, sx // 2 - kx)
    y0 = max(0, sy // 2 - ky)
    x1 = min(sx, x0 + 2 * kx)
    y1 = min(sy, y0 + 2 * ky)
    z1 = min(sz, int(zs[-1]) + 2)
    out = col[:z1, y0:y1, x0:x1]
    assert max(out.shape) <= 255, f"Grid too large: {out.shape}"
    return np.ascontiguousarray(out)


def build(form_name, pose_name):
    """Build 2x sculpted voxel grid col[z, y, x] (uint8) for Vegeta (Base or SSJ)."""
    if form_name not in FORMS:
        raise ValueError(f"Unknown Vegeta form: {form_name}")
    if pose_name not in POSES:
        raise ValueError(f"Unknown Vegeta pose: {pose_name}")

    is_ssj = form_name == "vegeta_ssj"
    pose = POSES[pose_name]

    gx, gy, gz = pose["grid_pad"]
    sx = int(gx) + 12
    sy = int(gy) + 16
    sz = int(gz) + (12 if not pose["ko_flat"] else 6)
    sx += sx % 2
    sy += sy % 2

    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * VOX
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * VOX
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * VOX
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    col = np.zeros((sz, sy, sx), dtype=np.uint8)

    # 1. Torso & head pivots
    to = pose["torso_offset"]
    t_rot = pose["torso_rot"]
    torso_local_p = (0.0, 0.0, 10.5 * H_SC)
    if pose["fly_mode"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 11.4 + to[2])
    elif pose["ko_flat"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 3.05 + to[2])
    else:
        torso_pivot_w = (to[0], to[1], 10.5 * H_SC + to[2])
    Tx, Ty, Tz = _inv_transform(X, Y, Z, torso_pivot_w, t_rot, torso_local_p)

    neck_rel_w = _fwd_rotate((0.0, 0.0, (14.4 - 10.5) * H_SC), t_rot)
    ho = pose["head_offset"]
    if pose["fly_mode"]:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] - 1.15 + ho[1],
            torso_pivot_w[2] + neck_rel_w[2] + 1.35 + ho[2],
        )
    elif pose["ko_flat"]:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] - 1.35 + ho[1],
            3.95 + ho[2],
        )
    else:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] + ho[1],
            torso_pivot_w[2] + neck_rel_w[2] + ho[2],
        )
    Hx, Hy, Hz = _inv_transform(X, Y, Z, head_pivot_w, pose["head_rot"], (0.0, 0.0, 14.4))

    # 2. Legs & tall white boots with refined golden toe tips
    col = _paint_legs_and_boots(col, X, Y, Z, pose)

    # 3. Torso & Cell-saga Saiyan battle armor
    col, m_torso = _paint_torso_and_armor(col, Tx, Ty, Tz)

    # 4. Arms, white Saiyan gauntlets & fists/open palms
    col = _paint_arms_and_gauntlets(col, X, Y, Z, pose, torso_pivot_w, t_rot, torso_local_p)

    # 5. Neck (deep warm-tan anchor under chin)
    d_neck = sd_capsule(Tx, Ty, Tz, 0.0, 0.0, 13.0 * H_SC, 0.0, -0.10, 15.2 * H_SC, 1.68 * W_SC, 1.58 * W_SC)
    col = np.where((d_neck <= 0.0) & ~m_torso, P["SKIN_W_DEEP"], col)

    # 6. Head, face, ears & temple-wrapped fierce expression
    col, m_head, d_ears = _paint_head_and_face(col, Hx, Hy, Hz, is_ssj, pose["expr"])

    # 7. Signature swept-back flame hair & widow's peak
    col = _paint_vegeta_hair(col, Hx, Hy, Hz, is_ssj, m_head, d_ears, m_torso, Ty, pose.get("hair_wind"))

    # 8. Kinetic arcs, Big Bang energy waves, fidget Ki orb, & hurt/strain marks
    col = _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose)

    return _crop_symmetric(col)
