#!/usr/bin/env python3
"""Sculpted 2x voxel generator for all seven Trunks forms (cids 128-135) and NPC variants.

Uses playable_vox.palette.P; jacket forms keep an empty scabbard when the sword is drawn.
"""
import math

import numpy as np

from playable_vox import trunks_intro
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.palette import P
from playable_vox.trunks_poses import POSES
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

FORMS = {
    "trunks_jacket_base",
    "trunks_jacket_ssj",
    "trunks_armor_base",
    "trunks_armor_ssj",
    "trunks_long_jacket",
    "trunks_intro_base",
    "trunks_intro_ssj",
}

_FORM_SPECS = {
    "trunks_jacket_base": {
        "w_sc": 1.03, "h_sc": 1.05, "outfit": "jacket",
        "hair": "bob_base", "is_ssj": False, "has_scabbard": True,
    },
    "trunks_jacket_ssj": {
        "w_sc": 1.03, "h_sc": 1.05, "outfit": "jacket",
        "hair": "bob_ssj", "is_ssj": True, "has_scabbard": True,
    },
    "trunks_long_jacket": {
        "w_sc": 1.03, "h_sc": 1.05, "outfit": "jacket",
        "hair": "long_base", "is_ssj": False, "has_scabbard": True,
    },
    "trunks_armor_base": {
        "w_sc": 1.04, "h_sc": 1.05, "outfit": "armor",
        "hair": "long_base", "is_ssj": False, "has_scabbard": False,
    },
    "trunks_armor_ssj": {
        "w_sc": 1.04, "h_sc": 1.05, "outfit": "armor",
        "hair": "long_ssj", "is_ssj": True, "has_scabbard": False,
    },
    "trunks_intro_base": {
        "w_sc": 1.00, "h_sc": 1.02, "outfit": "intro",
        "hair": "intro_base", "is_ssj": False, "has_scabbard": False,
    },
    "trunks_intro_ssj": {
        "w_sc": 1.00, "h_sc": 1.02, "outfit": "intro",
        "hair": "intro_ssj", "is_ssj": True, "has_scabbard": False,
    },
}

VOX = 0.50

_SKIN = (P["SKIN_W_HI"], P["SKIN_W_MID"], P["SKIN_W_SHADE"], P["SKIN_W_DEEP"])
_BLUE = (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"])
_WHITE = (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"])
_GOLD = (P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"])
_DARK = (P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"])
_TAN = (P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], P["TAN_DEEP"])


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


def _norm3(v):
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) + 1e-9
    return (v[0] / ln, v[1] / ln, v[2] / ln)


def _cross3(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _world_of_torso(p_local, torso_pivot_w, t_rot, torso_local_p):
    rel = (p_local[0] - torso_local_p[0], p_local[1] - torso_local_p[1], p_local[2] - torso_local_p[2])
    r = _fwd_rotate(rel, t_rot)
    return (torso_pivot_w[0] + r[0], torso_pivot_w[1] + r[1], torso_pivot_w[2] + r[2])


def _leg_joints(pose, key, w_sc, h_sc):
    hip, knee, ank, toe = pose[key]
    fly = pose["fly_mode"]
    ko = pose["ko_flat"]
    if fly:
        hx_s, kx_s, ax_s, hz_drop = 0.58, 0.72, 0.82, 0.0
    elif ko:
        hx_s, kx_s, ax_s, hz_drop = 0.64, 0.86, 0.98, 0.0
    else:
        hx_s, kx_s, ax_s, hz_drop = 0.54, 0.82, 1.08, 0.15

    kx_raw = knee[0]
    if abs(kx_raw) > 3.0:
        kx_eff = float(np.sign(kx_raw)) * (3.0 * kx_s + (abs(kx_raw) - 3.0))
    else:
        kx_eff = kx_raw * kx_s

    hx, hy, hz = hip[0] * hx_s * w_sc, hip[1], hip[2] * h_sc - hz_drop
    kx, ky, kz = kx_eff * w_sc, knee[1], knee[2] * h_sc
    ax, ay, az = ank[0] * ax_s * w_sc, ank[1], ank[2] * h_sc
    grounded = (not fly) and (not ko) and (ank[2] < 2.75)
    if grounded:
        az = ank[2]
    tv = (toe[0] * (1.28 if not fly else 0.9), toe[1], toe[2])
    return (hx, hy, hz), (kx, ky, kz), (ax, ay, az), tv, grounded


def _paint_legs_and_boots(col, X, Y, Z, pose, outfit, w_sc, h_sc):
    """Sculpt trousers/undersuit legs and outfit-specific boots (tan strapped / Saiyan / charcoal)."""
    r_leg = _leg_joints(pose, "r_leg", w_sc, h_sc)
    l_leg = _leg_joints(pose, "l_leg", w_sc, h_sc)
    legs = (r_leg, l_leg)

    is_armor = outfit == "armor"
    is_intro = outfit == "intro"

    pelv_drop = 0.55 if not (pose["fly_mode"] or pose["ko_flat"]) else 0.15
    th_r = 1.88 if is_armor else 2.02
    cf_r = 1.58 if is_armor else 1.72
    d_pelvis = sd_capsule(
        X, Y, Z,
        r_leg[0][0], r_leg[0][1], r_leg[0][2] - pelv_drop,
        l_leg[0][0], l_leg[0][1], l_leg[0][2] - pelv_drop,
        (th_r - 0.06) * w_sc, (th_r - 0.06) * w_sc,
    )

    leg_sdfs = []
    for hip, knee, ank, _, _ in legs:
        d_th = sd_capsule(X, Y, Z, *hip, *knee, th_r * w_sc, (th_r - 0.22) * w_sc)
        d_cf = sd_capsule(X, Y, Z, *knee, *ank, cf_r * w_sc, (cf_r - 0.20) * w_sc)
        leg_sdfs.append(smin(d_th, d_cf, 0.36))
    d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.45), d_pelvis, 0.45)

    hz_avg = 0.5 * (r_leg[0][2] + l_leg[0][2])
    kz_avg = 0.5 * (r_leg[1][2] + l_leg[1][2])
    if is_armor:
        leg_c = _shade(d_legs, _BLUE, t=(0.34, -0.04, -0.38), curv_k=0.65)
        seam_c = P["BLUE_DEEP"]
    else:
        # Steel-grey highlights on front thighs/knees matching 128/131/135 2D trousers!
        leg_c = _shade(d_legs, _DARK, t=(0.24, -0.14, -0.46), curv_k=0.70)
        seam_c = P["DARK_DEEP"]
    leg_c = np.where((np.abs(X) < 0.32) & (Z < hz_avg - 0.20) & (Z > kz_avg - 0.35), seam_c, leg_c)
    col = np.where(d_legs <= 0.0, leg_c, col)

    for _, knee, ank, tv, grounded in legs:
        ax, ay, az = ank
        kx, ky, kz = knee
        shaft_frac = 0.14 if is_armor else (0.34 if not is_intro else 0.45)
        shaft_top = (
            kx + (ax - kx) * shaft_frac,
            ky + (ay - ky) * shaft_frac,
            kz + (az - kz) * shaft_frac,
        )
        d_shaft = sd_capsule(X, Y, Z, *shaft_top, ax, ay, az, 1.66 * w_sc, 1.56 * w_sc)
        d_cuff = sd_ellipsoid(X, Y, Z, *shaft_top, 1.78 * w_sc, 1.78 * w_sc, 0.65)

        tx, ty, tz = ax + tv[0] * w_sc, ay + tv[1], az + tv[2]
        hx, hy, hz = ax - tv[0] * 0.32, ay - tv[1] * 0.42, az + tv[2] * 0.90
        d_foot = sd_capsule(X, Y, Z, hx, hy, hz, tx, ty, tz, 1.54 * w_sc, 1.46 * w_sc)
        d_boot = smin(smin(d_shaft, d_cuff, 0.25), d_foot, 0.38)
        if grounded:
            d_boot = np.maximum(d_boot, -Z)

        m_boot = d_boot <= 0.0
        ndl_b, _ = sdf_light_and_crease(d_boot)
        t_shin = _along(X, Y, Z, knee, ank)

        if is_armor:
            bc = cel_ramp_4(ndl_b, *_WHITE, 0.34, -0.06, -0.48)
            bc = np.where((t_shin < shaft_frac + 0.08) & (d_cuff <= 0.25), P["WHITE_DEEP"], bc)
            # Refined golden toe-tip cap matching 129/130 2D Saiyan boots
            toe_dist = np.sqrt((X - tx) ** 2 + (Y - ty) ** 2 + (Z - tz) ** 2)
            fwd_dir = (tx - hx, ty - hy, tz - hz)
            f_len = math.sqrt(fwd_dir[0] ** 2 + fwd_dir[1] ** 2 + fwd_dir[2] ** 2) + 1e-9
            t_foot = ((X - hx) * fwd_dir[0] + (Y - hy) * fwd_dir[1] + (Z - hz) * fwd_dir[2]) / (f_len * f_len)
            m_tip = (toe_dist < 1.48) & (t_foot > 0.68)
            gc = cel_ramp_4(ndl_b, *_GOLD, 0.26, -0.10, -0.48)
            bc = np.where(m_tip, gc, bc)
            sole_c = P["DARK_DEEP"]
        elif is_intro:
            # Dark charcoal-grey teen boots/sneakers with bright grey vamp sheen (135 S0/W0!)
            bc = cel_ramp_4(ndl_b, *_DARK, 0.28, -0.12, -0.48)
            bc = np.where((t_shin < shaft_frac + 0.08) & (d_cuff <= 0.25), P["DARK_DEEP"], bc)
            sole_c = P["HAIR_BASE"]
        else:
            # Iconic Future Trunks golden-tan leather boots with crisp silver-grey mid strap!
            bc = cel_ramp_4(ndl_b, P["GOLD_HI"], P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], 0.44, 0.04, -0.34)
            # Upper dark-brown boot cuff rim
            bc = np.where((t_shin < shaft_frac + 0.09) & (d_cuff <= 0.25), P["TAN_DEEP"], bc)
            # Crisp horizontal silver-grey buckle strap across lower shin (128 S0 row y=3!)
            m_strap = (t_shin >= 0.56) & (t_shin <= 0.78)
            bc = np.where(m_strap, np.where(ndl_b > 0.0, P["DARK_HI"], P["DARK_MID"]), bc)
            sole_c = P["BOOT_SOLE"]

        if grounded:
            bc = np.where(Z < 0.78, sole_c, bc)
        else:
            bc = np.where((Z - min(tz, hz)) < -0.72, sole_c, bc)

        col = np.where(m_boot, bc, col)

    return col


def _paint_torso_and_outfit(col, Tx, Ty, Tz, spec, pose):
    """Sculpt outfit torso (Capsule Corp jacket / Bulma Saiyan armor / intro teen jacket) + back scabbard."""
    w_sc, h_sc = spec["w_sc"], spec["h_sc"]
    outfit = spec["outfit"]
    X0 = Tx / w_sc
    Y0 = Ty / (0.5 + 0.5 * w_sc)
    Z = Tz / h_sc

    taper = 1.0 - 0.14 * np.exp(-((Z - 8.95) / 2.20) ** 2)
    X = X0 / taper
    Y = Y0 / (taper * 0.88)

    if outfit == "armor":
        # Bulma Cell-saga Saiyan battle armor (no shoulder pads, matching 129/130!)
        d_suit = sd_round_box(X, Y, Z, 0.0, 0.0, 9.7, 4.08, 2.96, 4.05, 1.32)
        d_collar = sd_capsule(X, Y, Z, 0.0, 0.0, 12.8, 0.0, -0.05, 14.35, 2.20, 1.94)
        d_suit_all = smin(d_suit, d_collar, 0.45)
        m_suit = d_suit_all <= 0.0
        sc = _shade(d_suit_all, _BLUE, t=(0.34, -0.04, -0.38))
        sc = np.where((Z > 13.75) & (d_collar <= 0.10), P["BLUE_DEEP"], sc)
        col = np.where(m_suit, sc, col)

        d_plate = sd_round_box(X, Y, Z, 0.0, 0.0, 11.15, 4.25, 3.20, 2.55, 0.82)
        d_pec_l = sd_ellipsoid(X, Y, Z, -1.65, -2.52, 12.15, 1.80, 0.92, 1.02)
        d_pec_r = sd_ellipsoid(X, Y, Z, 1.65, -2.52, 12.15, 1.80, 0.92, 1.02)
        d_plate = smin(d_plate, np.minimum(d_pec_l, d_pec_r), 0.35)
        d_arm_cut = np.minimum(
            sd_ellipsoid(X, Y, Z, -4.52, 0.0, 12.55, 1.35, 2.25, 1.55),
            sd_ellipsoid(X, Y, Z, 4.52, 0.0, 12.55, 1.35, 2.25, 1.55),
        )
        d_plate = np.maximum(d_plate, -d_arm_cut)

        m_plate = d_plate <= 0.0
        ndl_p, curv_p = sdf_light_and_crease(d_plate)
        back_lift = np.where(Y > 1.8, 0.34, 0.0)
        pc = cel_ramp_4(
            ndl_p + back_lift + 0.45 * np.clip(curv_p, -0.45, 0.25),
            *_WHITE, 0.28, -0.10, -0.48,
        )
        m_trim = (Z < 8.88) | (Z > 13.48) | ((np.abs(X) < 0.24) & (Y < -2.4) & (Z > 11.1) & (Z < 13.2))
        pc = np.where(m_trim, P["WHITE_DEEP"], pc)

        ax = np.abs(X)
        rib_half_w = 2.60 - 0.58 * np.clip((11.15 - Z) / 2.1, 0.0, 1.0)
        m_front_ribs = (Y < -2.25) & (Z >= 9.05) & (Z <= 11.20) & (ax <= rib_half_w)
        m_back_ribs = (Y > 2.15) & (Z >= 9.35) & (Z <= 11.65) & (ax >= 0.40) & (ax <= 3.30)
        m_side_rib = (ax > 3.18) & (Z >= 9.35) & (Z <= 10.75) & (np.abs(Y) <= 2.35)
        m_gold_ribs = m_front_ribs | m_back_ribs | m_side_rib
        gc_r = cel_ramp_4(ndl_p + back_lift, *_GOLD, 0.22, -0.14, -0.50)
        pc = np.where(m_gold_ribs, gc_r, pc)
        m_groove = m_gold_ribs & (
            (np.abs(Z - 10.12) < 0.24)
            | (np.abs(Z - 9.08) < 0.18)
            | (np.abs(Z - 11.18) < 0.18)
        )
        pc = np.where(m_groove, P["GOLD_DEEP"], pc)
        pc = np.where((Y > 2.20) & (ax < 0.42) & (Z >= 9.25) & (Z <= 11.85), P["WHITE_DEEP"], pc)
        col = np.where(m_plate, pc, col)

        d_straps = np.minimum(
            sd_round_box(X, Y, Z, -2.40, 0.0, 13.72, 0.90, 2.98, 0.52, 0.24),
            sd_round_box(X, Y, Z, 2.40, 0.0, 13.72, 0.90, 2.98, 0.52, 0.24),
        )
        d_clasps = np.minimum(
            sd_round_box(ax, Y, Z, 2.40, -2.82, 13.10, 0.86, 0.54, 0.72, 0.22),
            sd_round_box(ax, Y, Z, 2.40, 2.82, 13.10, 0.86, 0.54, 0.72, 0.22),
        )
        d_strap_all = smin(d_straps, d_clasps, 0.22)
        m_str = d_strap_all <= 0.0
        st_c = _shade(d_strap_all, _GOLD, t=(0.30, -0.06, -0.42))
        st_c = np.where(m_str & (np.abs(Z - 12.45) < 0.20) & (np.abs(Y) > 2.4), P["GOLD_DEEP"], st_c)
        col = np.where(m_str, st_c, col)
        return col, m_suit | m_plate | m_str

    # =========================================================================
    # CAPSULE CORP CROPPED DENIM JACKET (`jacket` & `intro`)
    # =========================================================================
    is_intro = outfit == "intro"

    # 1. Inner shirt + upper pelvis trousers
    waist = 1 + 0.12 * np.clip(10 - Z, 0, 2) if is_intro else 1
    d_inner = sd_round_box(X * waist, Y * waist, Z, 0.0, 0.0, 10.05, 4.10, 3.00, 3.85, 1.15)
    m_inner = d_inner <= 0.0
    ndl_i, _ = sdf_light_and_crease(d_inner)
    if is_intro:
        # Bright white crewneck tee above waist, grey trousers below (135 S0/N0!)
        ic_top = cel_ramp_4(ndl_i, *_WHITE, 0.30, -0.08, -0.44)
        ic_bot = cel_ramp_4(ndl_i, *_DARK, 0.24, -0.14, -0.46)
        fold = np.abs(Z - 10.95 - 0.22 * X) < 0.39
        ic_top = np.where(fold & (Y < -2.5), P["WHITE_SH"], ic_top)
        ic = np.where(Z >= 9.05, ic_top, ic_bot)
        # Subtle white tee collar rim at neck
        ic = np.where((Z >= 13.55) & (Y < -1.5), P["WHITE_SH"], ic)
    else:
        # Dark charcoal tank top above belt, steel-grey trousers below (128 S0!)
        ic_top = cel_ramp_4(ndl_i, P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"], P["HAIR_BASE"], 0.36, -0.02, -0.38)
        ic_bot = cel_ramp_4(ndl_i, *_DARK, 0.22, -0.14, -0.46)
        ic = np.where(Z >= 8.95, ic_top, ic_bot)
    col = np.where(m_inner, ic, col)

    # 2. Iconic cropped royal-blue Capsule Corp jacket with neat collar & open front
    jkt_z = 11.95 if is_intro else 11.75
    jkt_hz = 2.15 if is_intro else 2.25
    open_hw = 2.45 if is_intro else 1.48
    d_jkt = sd_round_box(X, Y, Z, 0.0, 0.15, jkt_z, 4.46, 3.32, jkt_hz, 0.85)
    d_collar = sd_capsule(X, Y, Z, -2.25, 0.85, 13.95, 2.25, 0.85, 13.95, 1.15, 1.15)
    d_jkt = smin(d_jkt, d_collar, 0.35)
    d_open = sd_round_box(X, Y, Z, 0.0, -3.15, jkt_z - 0.15, open_hw, 1.55, jkt_hz + 0.45, 0.24)
    d_jkt = np.maximum(d_jkt, -d_open)
    m_jkt = d_jkt <= 0.0
    ndl_j, curv_j = sdf_light_and_crease(d_jkt)
    back_lift = np.where(Y > 1.8, 0.26, 0.0)
    jc = cel_ramp_4(
        ndl_j + back_lift + 0.45 * np.clip(curv_j, -0.4, 0.3),
        *_BLUE, 0.34, -0.04, -0.38,
    )
    # Crisp jacket bottom hem, front lapel edges & twin chest pocket seams
    m_jseam = (
        (Z < (jkt_z - jkt_hz + 0.38))
        | ((Y < -2.25) & (np.abs(np.abs(X) - (open_hw + 0.12)) < 0.26))
        | ((Y < -2.35) & (np.abs(Z - 11.65) < 0.20) & (np.abs(X) > open_hw + 0.35) & (np.abs(X) < 3.45))
    )
    jc = np.where(m_jseam, P["BLUE_DEEP"], jc)
    # Bright jacket collar highlight rim
    jc = np.where((Z >= 13.65) & (np.abs(X) < 2.75) & (Y < -0.6), P["BLUE_HI"], jc)
    if is_intro:
        # Turned-back lapels frame the wider white shirt.
        lapel = (Y < -2.35) & (np.abs(X) < 3.2 + 0.35 * (Z - 12)) & (Z > 11.6)
        jc = np.where(lapel, P["AZURE_MID"] if pose["expr"] == "scream" else P["BLUE_HI"], jc)
    col = np.where(m_jkt, jc, col)

    # 3. Waist belt (128: tan/dark belt + bright cyan/white center buckle; 135: dark charcoal belt)
    belt_w, belt_d = (3.72, 2.82) if is_intro else (4.30, 3.22)
    d_belt = sd_round_box(X, Y, Z, 0.0, 0.0, 8.85, belt_w, belt_d, 0.56, 0.24)
    m_belt = d_belt <= 0.0
    ndl_bl, _ = sdf_light_and_crease(d_belt)
    if is_intro:
        bc = cel_ramp_4(ndl_bl, P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"], P["HAIR_BASE"], 0.32, -0.04, -0.40)
        bc = np.where((Y < -2.55) & (np.abs(X) < 0.95), P["DARK_MID"], bc)
    else:
        bc = cel_ramp_4(ndl_bl, *_TAN, 0.36, -0.02, -0.36)
        # Bright silver-white + cyan-blue front buckle matching 128 S0 row y=10!
        m_buck_out = (Y < -2.55) & (np.abs(X) < 1.25)
        m_buck_in = (Y < -2.65) & (np.abs(X) < 0.65) & (np.abs(Z - 8.85) < 0.34)
        bc = np.where(m_buck_out, np.where(Z >= 8.85, P["WHITE_HI"], P["SWORD_MID"]), bc)
        bc = np.where(m_buck_in, P["KI_CYAN"], bc)
    col = np.where(m_belt, bc, col)
    m_torso = m_inner | m_jkt | m_belt

    # 4. Diagonal sword strap + warm brown-tan back scabbard + (-X) right-shoulder hilt!
    #    Audited directly from 128 S0/N0/W0, 134 S0/N0, 131 S0/W0:
    #      - Hilt rises behind RIGHT shoulder (-X side = viewer's LEFT in South, viewer's RIGHT in North!)
    #      - Brown-tan scabbard angles from (-X, high) down to (+X, low hip) across his back!
    if spec["has_scabbard"]:
        # Diagonal leather strap: right shoulder (-X, Z=14) -> left hip (+X, Z=8.5)
        strap_eq = (Z - 11.20) + 0.78 * X
        m_strap = m_torso & (np.abs(strap_eq) < 0.58) & (np.abs(Y) > 2.35) & (Z >= 8.65)
        m_strap_edge = m_torso & (np.abs(np.abs(strap_eq) - 0.52) < 0.14) & (np.abs(Y) > 2.35) & (Z >= 8.65)
        col = np.where(m_strap, P["TAN_HI"], col)
        col = np.where(m_strap_edge, P["TAN_DEEP"], col)

        # Back scabbard pushed slightly deeper (+Y) on long_jacket so it nests cleanly with long hair
        scab_y = 4.35 if spec["hair"] == "long_base" else 3.90
        d_scab = sd_capsule(X, Y, Z, -4.15, scab_y, 14.55, 4.15, scab_y - 0.15, 5.55, 0.96, 0.76)
        m_scab = d_scab <= 0.0
        ndl_sc, _ = sdf_light_and_crease(d_scab)
        # Warm orange-brown leather scabbard matching 128 N0 (172,74,0) with silver throat & tip!
        scab_c = cel_ramp_4(ndl_sc + 0.25, P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], P["TAN_DEEP"], 0.34, -0.06, -0.42)
        scab_c = np.where((Z < 6.65) | (Z > 13.65), np.where(ndl_sc > -0.1, P["SWORD_HI"], P["SWORD_MID"]), scab_c)
        col = np.where(m_scab, scab_c, col)
        m_torso |= m_scab

        if not pose["sword_drawn"]:
            # Gleaming silver-grey hilt & guard poking clearly past right shoulder (-X) in South & North!
            d_guard = sd_capsule(X, Y, Z, -5.75, scab_y - 0.10, 14.15, -3.55, scab_y - 0.10, 16.05, 0.46, 0.46)
            d_grip = sd_capsule(X, Y, Z, -4.55, scab_y - 0.10, 15.10, -6.35, scab_y - 0.25, 18.25, 0.58, 0.54)
            d_pom = sd_ellipsoid(X, Y, Z, -6.52, scab_y - 0.28, 18.55, 0.76, 0.76, 0.76)
            col = np.where(d_grip <= 0.0, P["SWORD_MID"], col)
            col = np.where(d_guard <= 0.0, P["SWORD_HI"], col)
            col = np.where(d_pom <= 0.0, P["WHITE_HI"], col)
            m_torso |= (d_guard <= 0.0) | (d_grip <= 0.0) | (d_pom <= 0.0)

    return col, m_torso


def _paint_arms_and_hands(col, X, Y, Z, pose, spec, torso_pivot_w, t_rot, torso_local_p):
    """Sculpt royal-blue sleeves (with CC left-sleeve patch on jacket), gauntlets/hands & Z-sword."""
    w_sc, h_sc = spec["w_sc"], spec["h_sc"]
    outfit = spec["outfit"]
    is_armor = outfit == "armor"

    for arm_key, hand_key, side in (("r_arm", "r_hand", -1.0), ("l_arm", "l_hand", 1.0)):
        sh_loc, el, hd = pose[arm_key]
        sh_l = (sh_loc[0] * w_sc, sh_loc[1], sh_loc[2] * h_sc)
        s = _world_of_torso(sh_l, torso_pivot_w, t_rot, torso_local_p)
        e = (el[0] * w_sc, el[1], el[2] * h_sc)
        h = (hd[0] * w_sc, hd[1], hd[2] * h_sc)

        d_up = sd_capsule(X, Y, Z, *s, *e, 1.48 * w_sc, 1.24 * w_sc)
        d_lo = sd_capsule(X, Y, Z, *e, *h, 1.24 * w_sc, 1.12 * w_sc)
        d_arm = smin(d_up, d_lo, 0.32)
        m_arm = d_arm <= 0.0
        ac = _shade(d_arm, _BLUE, t=(0.34, -0.04, -0.38))

        if outfit == "intro":
            ac = np.where((d_lo < 0) & (d_up < 0.25), P["BLUE_SH"], ac)
            if pose["expr"] == "scream":
                ac = np.where((d_up <= 0) & (Z > s[2] - 0.18) & (Y < s[1]), P["AZURE_MID"], ac)
        if not is_armor:
            # Crisp jacket sleeve cuff shadow rim just before bare wrist/hand
            t_fore = _along(X, Y, Z, e, h)
            ac = np.where((t_fore > 0.72) & (t_fore < 0.90), P["BLUE_DEEP"], ac)
            # Signature white Capsule Corp circular patch on outer LEFT upper sleeve (+X)!
            if outfit == "jacket" and arm_key == "l_arm":
                px = s[0] + (e[0] - s[0]) * 0.40
                py = s[1] + (e[1] - s[1]) * 0.40
                pz = s[2] + (e[2] - s[2]) * 0.40
                pdist = np.sqrt((X - (px + 1.05)) ** 2 + (Y - py) ** 2 + (Z - pz) ** 2)
                ac = np.where(pdist < 1.02, P["WHITE_HI"], ac)
                ac = np.where(pdist < 0.46, P["BLUE_MID"], ac)

        col = np.where(m_arm, ac, col)

        if is_armor:
            # Flared white Saiyan gauntlet covering lower forearm (t >= 0.26)
            cuff_p = (e[0] + (h[0] - e[0]) * 0.28, e[1] + (h[1] - e[1]) * 0.28, e[2] + (h[2] - e[2]) * 0.28)
            d_gaunt = sd_capsule(X, Y, Z, *cuff_p, *h, 1.40 * w_sc, 1.22 * w_sc)
            d_cuff_ring = sd_ellipsoid(X, Y, Z, *cuff_p, 1.48 * w_sc, 1.48 * w_sc, 0.72)
            d_glove = smin(d_gaunt, d_cuff_ring, 0.20)
            t_fore = _along(X, Y, Z, e, h)
            m_gaunt = (d_glove <= 0.0) & (t_fore >= 0.16)
            gc = _shade(d_glove, _WHITE, t=(0.34, -0.06, -0.46))
            gc = np.where((t_fore < 0.30) & (d_cuff_ring <= 0.22), P["WHITE_DEEP"], gc)
            col = np.where(m_gaunt, gc, col)
            hand_ramp = _WHITE
        else:
            hand_ramp = _SKIN

        # Sculpted hand (fist | palm | grip)
        h_mode = pose[hand_key]
        if outfit == "intro":
            d_hand = trunks_intro.hand(X, Y, Z, e, h, side, h_mode)
        elif h_mode == "palm":
            d_palm = sd_ellipsoid(X, Y, Z, *h, 1.36 * w_sc, 0.88 * w_sc, 1.48 * w_sc)
            d_thumb = sd_ellipsoid(X, Y, Z, h[0] - side * 1.00, h[1] - 0.15, h[2] + 0.50, 0.56, 0.54, 0.70)
            d_hand = smin(d_palm, d_thumb, 0.22)
        else:
            d_fist = sd_round_box(X, Y, Z, *h, 1.24 * w_sc, 1.24 * w_sc, 1.24 * w_sc, 0.76)
            d_thumb = sd_ellipsoid(X, Y, Z, h[0] - side * 0.72, h[1] - 0.62, h[2] + 0.32, 0.60, 0.56, 0.65)
            d_hand = smin(d_fist, d_thumb, 0.22)
        col = np.where(d_hand <= 0.0, _shade(d_hand, hand_ramp, t=(0.34, -0.06, -0.46)), col)

    # Gleaming drawn Z-Sword anchored solidly to gripping hand!
    sspec = pose.get("sword_spec")
    if sspec is not None:
        g_pos, b_raw, blen, side_hint = sspec
        gc_w = (g_pos[0] * w_sc, g_pos[1], g_pos[2] * h_sc)
        b_dir = _norm3(b_raw)
        # Orthonormal basis (b_dir, g_dir, n_dir) for guard width & flat beveled blade!
        g_raw = _cross3(b_dir, side_hint)
        if g_raw[0] ** 2 + g_raw[1] ** 2 + g_raw[2] ** 2 < 1e-4:
            g_raw = _cross3(b_dir, (0.0, 1.0, 0.0))
        g_dir = _norm3(g_raw)
        n_dir = _norm3(_cross3(b_dir, g_dir))

        def _pt(along_b, along_g=0.0, along_n=0.0):
            return (
                gc_w[0] + b_dir[0] * along_b + g_dir[0] * along_g + n_dir[0] * along_n,
                gc_w[1] + b_dir[1] * along_b + g_dir[1] * along_g + n_dir[1] * along_n,
                gc_w[2] + b_dir[2] * along_b + g_dir[2] * along_g + n_dir[2] * along_n,
            )

        # Pommel behind hand, wrapped grip through hand, gold crossguard, tapered steel blade!
        p_pom = _pt(-1.85)
        p_g0 = _pt(-1.55)
        p_g1 = _pt(1.25)
        p_grd_l = _pt(1.45, -2.05)
        p_grd_r = _pt(1.45, 2.05)
        p_b0 = _pt(1.75)
        p_bmid = _pt(1.75 + blen * 0.72)
        p_tip = _pt(1.75 + blen)

        d_pom = sd_ellipsoid(X, Y, Z, *p_pom, 0.76, 0.76, 0.76)
        d_grip = sd_capsule(X, Y, Z, *p_g0, *p_g1, 0.58, 0.58)
        d_guard = sd_capsule(X, Y, Z, *p_grd_l, *p_grd_r, 0.50, 0.50)
        d_b1 = sd_capsule(X, Y, Z, *p_b0, *p_bmid, 0.88, 0.78)
        d_b2 = sd_capsule(X, Y, Z, *p_bmid, *p_tip, 0.78, 0.24)
        d_blade = smin(d_b1, d_b2, 0.18)

        # Keep floor-planted sword clean above Z=0
        if p_tip[2] < 1.2:
            d_blade = np.maximum(d_blade, -Z)

        col = np.where(d_grip <= 0.0, P["BLUE_HI"], col)
        col = np.where(d_guard <= 0.0, P["GOLD_HI"], col)
        col = np.where(d_pom <= 0.0, P["GOLD_MID"], col)

        m_bl = d_blade <= 0.0
        ndl_bl, _ = sdf_light_and_crease(d_blade)
        # Beveled gleaming steel blade: bright central ridge + crisp metallic edge
        rx, ry, rz = X - gc_w[0], Y - gc_w[1], Z - gc_w[2]
        off_g = np.abs(rx * g_dir[0] + ry * g_dir[1] + rz * g_dir[2])
        bl_c = np.where(
            (off_g < 0.34) | (ndl_bl > 0.22),
            P["SWORD_HI"],
            np.where(ndl_bl > -0.25, P["SWORD_MID"], P["SWORD_SH"]),
        )
        col = np.where(m_bl, bl_c, col)

    return col


def _paint_head_and_face(col, Hx, Hy, Hz, is_ssj, expr):
    """Sculpt Trunks's chibi head, warm golden-tan skin, and temple-wrapped blue/SSJ eyes."""
    s_hi, s_mid, s_sh, s_deep = _SKIN
    s_ear = P["SKIN_W_EAR"]

    d_skull = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.10, 20.35, 5.36, 5.14, 5.20)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.78, 17.35, 5.16, 4.95, 2.75)
    d_chin = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.35, 15.55, 3.48, 3.62, 1.38)
    d_head = smin(smin(d_skull, d_cheeks, 0.85), d_chin, 0.65)
    d_nose = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.52, 17.18, 0.62, 0.65, 0.55)
    d_head = smin(d_head, d_nose, 0.28)

    d_ear_l = sd_ellipsoid(Hx, Hy, Hz, -5.56, 0.25, 17.55, 1.08, 1.28, 1.65)
    d_ear_r = sd_ellipsoid(Hx, Hy, Hz, 5.56, 0.25, 17.55, 1.08, 1.28, 1.65)
    d_ears = np.minimum(d_ear_l, d_ear_r)
    d_all = smin(d_head, d_ears, 0.20)
    m_head = d_all <= 0.0

    ndl_h, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    hc = cel_ramp_4(ndl_h, s_hi, s_mid, s_sh, s_deep, t_hi=0.50, t_mid=0.06, t_sh=-0.30)
    hc = np.where((Hy < -3.9) & (Hz >= 16.2) & (Hz <= 20.5) & (Hx < 2.6) & (Hx > -4.2), s_hi, hc)
    # Subtle overhanging bang shadow across upper brow
    hc = np.where((Hy < -3.7) & (Hz >= 19.9) & (Hz <= 21.2) & (np.abs(Hx) < 4.4), s_sh, hc)
    hc = np.where((Hz < 15.60) & (Hy > -4.5), s_sh, hc)
    hc = np.where((Hz < 15.00) & (Hy > -3.4), s_deep, hc)
    hc = np.where((Hy < -5.1) & (np.abs(Hx) < 0.72) & (Hz >= 16.4) & (Hz <= 16.85), s_sh, hc)

    m_ear_z = (np.abs(Hx) > 5.02) & (d_ears <= 0.15)
    hc = np.where(m_ear_z, s_ear, hc)
    hc = np.where(m_ear_z & (Hy < 0.1) & (np.abs(Hz - 17.45) < 0.80) & (np.abs(Hx) < 6.1), s_deep, hc)
    hc = np.where(m_ear_z & (Hz > 18.1) & (Hy < 0.4), s_mid, hc)

    # Angular temple wrap coordinate u so Trunks's blue/emerald eyes read cleanly at 90 deg profile!
    ax = np.abs(Hx)
    ang = np.arctan2(ax, np.maximum(0.4, -(Hy + 0.45)))
    u = ang * 5.25
    m_face = m_head & (Hy < -2.05) & (u < 4.55)
    m_front = m_head & (Hy < -3.85)

    # Mouth
    if expr in ("shout", "grief"):
        m_mouth = m_front & ((Hx / 1.46) ** 2 + ((Hz - 15.65) / 0.86) ** 2 <= 1.0)
        hc = np.where(m_mouth, P["SHOUT_IN"], hc)
        hc = np.where(m_mouth & (Hz >= 16.02), P["EYE_WHITE"], hc)
    elif expr == "grit":
        m_mouth = m_front & (ax <= 1.42) & (np.abs(Hz - 15.72) < 0.40)
        hc = np.where(m_mouth, P["EYE_WHITE"], hc)
        hc = np.where(m_front & (ax <= 1.54) & (np.abs(np.abs(Hz - 15.72) - 0.38) < 0.18), s_deep, hc)
    elif expr == "hurt":
        m_mouth = m_front & ((Hx / 1.30) ** 2 + ((Hz - 15.60) / 0.70) ** 2 <= 1.0)
        hc = np.where(m_mouth, P["SHOUT_IN"], hc)
        hc = np.where(m_mouth & (Hz >= 15.92), P["EYE_WHITE"], hc)
    elif expr == "ko":
        hc = np.where(m_front & (ax <= 0.95) & (np.abs(Hz - 15.65) < 0.28), P["BLINK_LASH"], hc)
    elif expr == "smile":
        # Bright upbeat victory smile (anim 11 cheer!)
        smile_z = 15.65 + 0.18 * Hx * Hx
        m_sm = m_front & (ax <= 1.35) & (np.abs(Hz - smile_z) < 0.34)
        hc = np.where(m_sm, P["SHOUT_IN"], hc)
        hc = np.where(m_front & (ax <= 1.15) & (np.abs(Hz - (smile_z + 0.25)) < 0.20), P["EYE_WHITE"], hc)
    else:
        # Serious composed Future Trunks expression
        hc = np.where(m_front & (ax <= 1.20) & (np.abs(Hz - 15.72) < 0.28), P["MOUTH"], hc)
        hc = np.where(m_front & (ax <= 0.60) & (np.abs(Hz - 15.18) < 0.16), s_sh, hc)

    # Brows & Eyes (lavender-plum brows + blue iris on Base; golden-amber brows + emerald iris on SSJ!)
    brow_hi = P["SSJ_SH"] if is_ssj else P["LAV_SH"]
    brow_lo = P["SSJ_DEEP"] if is_ssj else P["LAV_DEEP"]
    fierce = is_ssj or expr in ("fierce", "shout", "grit")
    if expr == "grief":
        # Furrowed upturned inner-brows for anguish
        brow_z = 19.65 - 0.28 * (u - 1.25)
    elif fierce:
        brow_z = 19.16 + 0.34 * (u - 1.15)
    else:
        brow_z = 19.45 + 0.16 * (u - 1.25)
    m_brow = m_face & (u >= 0.78) & (u <= 3.98) & (Hz >= brow_z - 0.42) & (Hz <= brow_z + 0.36)

    if expr == "blink":
        lid_z = 17.55 + 0.14 * (u - 2.15)
        m_lid = m_face & (u >= 0.95) & (u <= 3.75) & (np.abs(Hz - lid_z) < 0.34)
        lid_c = P["SKIN_W_DEEP"] if is_ssj else P["BLINK_LASH"]
        hc = np.where(m_lid, lid_c, hc)
        hc = np.where(m_brow, np.where(Hz > brow_z + 0.02, brow_hi, brow_lo), hc)
    elif expr in ("hurt", "ko"):
        w_top = 18.00 + 0.44 * (u - 1.30)
        w_bot = 18.00 - 0.44 * (u - 1.30)
        m_w = m_face & (u >= 1.00) & (u <= 3.70) & ((np.abs(Hz - w_top) < 0.34) | (np.abs(Hz - w_bot) < 0.34))
        hc = np.where(m_w, P["EYE_BROW"], hc)
        hc = np.where(m_brow, brow_lo, hc)
    else:
        eye_h = 1.28 if fierce else 1.44
        m_eye = (
            m_face
            & (((u - 2.34) / 1.44) ** 2 + ((Hz - 17.98) / eye_h) ** 2 <= 1.05)
            & (Hz < brow_z - 0.12)
            & (Hz > 16.78)
        )
        hc = np.where(m_eye, P["EYE_WHITE"], hc)
        hc = np.where(m_eye & (Hz < 17.12), P["EYE_WHITE_S"], hc)

        m_iris = m_eye & (((u - 2.02) / 0.94) ** 2 + ((Hz - 17.92) / 1.20) ** 2 <= 1.0)
        m_core = m_eye & (((u - 1.96) / 0.40) ** 2 + ((Hz - 17.90) / 0.64) ** 2 <= 1.0)
        if is_ssj:
            hc = np.where(m_iris, P["EYE_SSJ"], hc)
            hc = np.where(m_iris & (Hz > 18.40), P["EYE_SSJ_DEEP"], hc)
            hc = np.where(m_core, P["EYE_PUPIL"], hc)
        else:
            # Iconic Future Trunks steel/royal-blue eyes (matching 128/129/131/135 S0!)
            hc = np.where(m_iris, P["BLUE_HI"], hc)
            hc = np.where(m_iris & (Hz > 18.42), P["BLUE_DEEP"], hc)
            hc = np.where(m_core, P["EYE_PUPIL"], hc)
            if not fierce:
                m_spark = m_iris & (u >= 2.05) & (u <= 2.55) & (Hz >= 18.45) & (Hz <= 18.95)
                hc = np.where(m_spark, P["EYE_SPARK"], hc)

        m_lash = m_face & (u >= 0.95) & (u <= 3.85) & (np.abs(Hz - (brow_z - 0.34)) < 0.22) & ~m_eye
        hc = np.where(m_lash, P["EYE_BROW"], hc)
        hc = np.where(m_brow, np.where(Hz > brow_z + 0.04, brow_hi, brow_lo), hc)

    col = np.where(m_head, hc, col)
    return col, m_head, d_ears


def _apply_spikes(d_base, X, Y, Z, spikes, blend=0.40, wind=None, wind_z0=22.5):
    d = d_base.copy()
    for p0, p1, p2, r0, r1, r2 in spikes:
        if wind is not None and p2[2] > wind_z0:
            pitch, trail = wind
            w_k = (p2[2] - wind_z0) / 10.5
            drift = (0.70 * trail, 1.55 * pitch, -0.45 * abs(pitch) + 0.25 * trail)
            p1 = tuple(a + 0.35 * w_k * v for a, v in zip(p1, drift, strict=True))
            p2 = tuple(a + w_k * v for a, v in zip(p2, drift, strict=True))
        d_s = sd_bezier_spike(X, Y, Z, p0, p1, p2, r0, r1, r2, steps=9)
        d = smin(d, d_s, blend)
    return d


def _paint_trunks_hair(col, Hx, Hy, Hz, spec, m_head, d_ears, m_torso, Ty, pose):
    """Sculpt the bob and long hairstyles."""
    style = spec["hair"]
    is_ssj = spec["is_ssj"]
    wind = pose.get("hair_wind")
    xflash = pose.get("xform_flash", False)

    d_face_open = sd_ellipsoid(Hx, Hy, Hz, 0.0, -3.15, 17.45, 6.55, 4.35, 3.45)
    d_ear_open = np.minimum(
        sd_ellipsoid(Hx, Hy, Hz, -5.75, -0.05, 17.35, 2.05, 2.25, 2.05),
        sd_ellipsoid(Hx, Hy, Hz, 5.75, -0.05, 17.35, 2.05, 2.25, 2.05),
    )

    # =========================================================================
    # 1. LAYERED CENTER-PARTED LAVENDER BOWL BOB (jacket_base)
    # =========================================================================
    if style == "bob_base":
        flare = 0.55 if xflash else 0.0
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.45, 22.85, 6.40 + flare, 5.95 + flare * 0.6, 4.90)
        bowl_t = np.clip((23.0 - Hz) / 4.2, 0.0, 1.0)
        bowl_rx = 6.50 + flare - 0.52 * (bowl_t ** 1.5)
        bowl_ry = 6.05 + flare * 0.5 - 0.48 * (bowl_t ** 1.5)
        d_bowl = (np.sqrt((Hx / bowl_rx) ** 2 + ((Hy - 0.55) / bowl_ry) ** 2 + 1e-9) - 1.0) * 5.7
        d_bowl = np.maximum(d_bowl, 19.15 + 0.10 * (Hx * Hx / 25.0) - Hz)
        d_bowl = np.maximum(d_bowl, Hz - 24.5)
        # Tapered dark-plum undercut nape (matching 128 N0 & W0!)
        d_nape = (np.sqrt((Hx / 5.35) ** 2 + ((Hy - 0.90) / 5.20) ** 2 + 1e-9) - 1.0) * 5.1
        d_nape = np.maximum(d_nape, 17.65 - Hz)
        d_nape = np.maximum(d_nape, Hz - 20.5)
        d_nape = np.maximum(d_nape, -(Hy + 0.4))

        d_raw = np.minimum(smin(d_dome, d_bowl, 0.65), d_nape)
        d_part = sd_capsule(Hx, Hy, Hz, 0.0, -5.15, 19.55, 0.0, -2.75, 26.8, 1.85, 0.88)
        d_cap = np.maximum(np.maximum(np.maximum(d_raw, -d_face_open), -d_part), -d_ear_open)

        curtains = [
            ((-1.85, -3.15, 24.95), (-4.35, -4.60, 22.25), (-5.65, -3.45, 18.45), 1.85, 1.32, 0.34),
            ((1.85, -3.15, 24.95), (4.35, -4.60, 22.25), (5.65, -3.45, 18.45), 1.85, 1.32, 0.34),
        ]
        d_hair = _apply_spikes(d_cap, Hx, Hy, Hz, curtains, blend=0.48)
        d_hair = np.maximum(d_hair, -sd_capsule(Hx, Hy, Hz, 0.0, -5.25, 19.35, 0.0, -4.35, 25.4, 1.52, 0.70))

    # =========================================================================
    # 2. SWEPT-UP GOLDEN SSJ BOB (jacket_ssj)
    # =========================================================================
    elif style == "bob_ssj":
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.80, 22.90, 6.20, 5.75, 4.75)
        d_nape = sd_ellipsoid(Hx, Hy, Hz, 0.0, 2.25, 18.65, 4.95, 3.85, 3.25)
        d_part = sd_capsule(Hx, Hy, Hz, 0.0, -5.05, 19.85, 0.0, -3.45, 25.4, 1.40, 0.68)
        d_cap = np.maximum(np.maximum(np.maximum(smin(d_dome, d_nape, 0.65), -d_face_open), -d_part), -d_ear_open)
        spikes = [
            ((0.0, 1.05, 25.4), (0.0, 2.15, 29.0), (0.0, 3.05, 32.0), 2.45, 1.45, 0.28),
            ((-1.85, 0.55, 25.2), (-4.55, 1.25, 28.6), (-5.65, 2.05, 31.8), 2.40, 1.42, 0.28),
            ((1.85, 0.55, 25.2), (4.55, 1.25, 28.6), (5.65, 2.05, 31.8), 2.40, 1.42, 0.28),
            ((-4.05, 0.55, 23.4), (-7.05, 1.20, 25.8), (-8.15, 1.95, 28.4), 2.20, 1.32, 0.28),
            ((4.05, 0.55, 23.4), (7.05, 1.20, 25.8), (8.15, 1.95, 28.4), 2.20, 1.32, 0.28),
            ((-4.65, 0.70, 21.3), (-6.85, 1.20, 23.0), (-7.65, 1.85, 25.0), 1.88, 1.12, 0.26),
            ((4.65, 0.70, 21.3), (6.85, 1.20, 23.0), (7.65, 1.85, 25.0), 1.88, 1.12, 0.26),
            # Twin sharp golden forehead locks framing V-brows (134 S0!)
            ((-1.55, -3.25, 24.8), (-3.35, -4.85, 23.2), (-4.25, -4.85, 20.6), 1.48, 0.94, 0.24),
            ((1.55, -3.25, 24.8), (3.35, -4.85, 23.2), (4.25, -4.85, 20.6), 1.48, 0.94, 0.24),
            # Rear swept flame fan (134 N0/W0!)
            ((0.0, 3.45, 20.8), (0.0, 6.25, 24.6), (0.0, 7.15, 29.6), 2.55, 1.48, 0.28),
            ((-2.45, 3.30, 20.8), (-4.55, 5.75, 24.4), (-5.45, 6.45, 28.4), 2.20, 1.30, 0.26),
            ((2.45, 3.30, 20.8), (4.55, 5.75, 24.4), (5.45, 6.45, 28.4), 2.20, 1.30, 0.26),
            # Tight tapered sideburns
            ((-4.75, -1.25, 21.0), (-5.05, -1.35, 19.0), (-4.75, -1.15, 17.2), 0.98, 0.65, 0.22),
            ((4.75, -1.25, 21.0), (5.05, -1.35, 19.0), (4.75, -1.15, 17.2), 0.98, 0.65, 0.22),
        ]
        d_hair = _apply_spikes(d_cap, Hx, Hy, Hz, spikes, blend=0.38, wind=wind)

    # =========================================================================
    # 3. POST-TIME-CHAMBER LONG STRAIGHT LAVENDER HAIR (armor_base, long_jacket)
    #    Smooth wrap from crown into lush mid-back straight curtain + side drapes!
    # =========================================================================
    elif style == "long_base":
        flare = 0.60 if xflash else 0.0
        w_pitch, w_trail = wind if wind is not None else (0.0, 0.0)
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.65, 22.85, 6.45 + flare, 6.05 + flare * 0.5, 4.95)

        # Unified curved wrap sheet flowing smoothly off the rounded skull with ZERO shelf gap at 40/90 deg!
        t_lb = np.clip((23.0 - Hz) / 12.2, 0.0, 1.0)
        wrap_rx = (6.45 + flare) - 0.95 * (t_lb ** 1.45)
        wrap_ry = (5.95 + flare * 0.4) - 0.55 * (t_lb ** 1.5)
        wind_push = (1.75 * w_pitch + 0.55 * flare) * (t_lb ** 1.5)
        wind_sway = 0.85 * w_trail * (t_lb ** 1.6)
        cy_wrap = 0.65 + 0.85 * (t_lb ** 1.2) + wind_push
        # Outer curved curtain shell around back & sides (Hy >= -0.6)
        r_ell = np.sqrt(((Hx - wind_sway) / wrap_rx) ** 2 + ((Hy - cy_wrap) / wrap_ry) ** 2 + 1e-9)
        d_outer = (r_ell - 1.0) * 5.6
        # Carve inner hollow only behind the torso so hair forms a lush thick drape (~2.2 px thick)
        d_inner = (1.0 - np.sqrt(((Hx - wind_sway) / (wrap_rx - 2.15)) ** 2 + ((Hy - (cy_wrap - 0.85)) / (wrap_ry - 1.95)) ** 2 + 1e-9)) * 4.5
        # Soft tapered U-shaped hem with subtle organic lock tips matching 129 N0 rows y=14..16!
        hem_z = 10.75 + 1.35 * (Hx * Hx / 36.0) + 0.35 * np.cos(Hx * 1.15)
        d_curtain = np.maximum(d_outer, -d_inner)
        d_curtain = np.maximum(d_curtain, hem_z - Hz)
        d_curtain = np.maximum(d_curtain, Hz - 23.6)
        d_curtain = np.maximum(d_curtain, -(Hy + 1.15))

        # Long thick side-frame drapes hanging smoothly past jaw/shoulders (129 S0/W0!)
        d_side_l = sd_capsule(Hx, Hy, Hz, -5.35, -0.35, 22.3, -5.25 + wind_sway * 0.3, 0.85 + wind_push * 0.35, 13.4, 1.75, 1.05)
        d_side_r = sd_capsule(Hx, Hy, Hz, 5.35, -0.35, 22.3, 5.25 + wind_sway * 0.3, 0.85 + wind_push * 0.35, 13.4, 1.75, 1.05)
        d_raw = smin(smin(d_dome, d_curtain, 0.85), np.minimum(d_side_l, d_side_r), 0.75)

        d_part = sd_capsule(Hx, Hy, Hz, 0.0, -5.15, 19.65, 0.0, -2.75, 26.6, 1.72, 0.85)
        d_cap = np.maximum(np.maximum(np.maximum(d_raw, -d_face_open), -d_part), -d_ear_open)

        front_curtains = [
            ((-1.80, -3.15, 25.00), (-4.25, -4.60, 21.65), (-5.20, -3.15, 15.05), 1.88, 1.38, 0.44),
            ((1.80, -3.15, 25.00), (4.25, -4.60, 21.65), (5.20, -3.15, 15.05), 1.88, 1.38, 0.44),
        ]
        d_hair = _apply_spikes(d_cap, Hx, Hy, Hz, front_curtains, blend=0.48)
        d_hair = np.maximum(d_hair, -sd_capsule(Hx, Hy, Hz, 0.0, -5.25, 19.40, 0.0, -4.35, 25.4, 1.48, 0.68))

    # =========================================================================
    # 4. TALL WILD LONG SUPER SAIYAN MANE (armor_ssj)
    # =========================================================================
    elif style == "long_ssj":
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.85, 22.95, 6.32, 5.85, 4.90)
        d_nape = sd_ellipsoid(Hx, Hy, Hz, 0.0, 2.55, 18.25, 5.25, 4.15, 3.65)
        d_part = sd_capsule(Hx, Hy, Hz, 0.0, -5.05, 19.85, 0.0, -3.20, 25.8, 1.52, 0.70)
        d_cap = np.maximum(np.maximum(np.maximum(smin(d_dome, d_nape, 0.68), -d_face_open), -d_part), -d_ear_open)
        spikes = [
            ((0.0, 0.90, 25.5), (0.35, 2.05, 29.8), (0.0, 2.85, 33.8), 2.60, 1.55, 0.28),
            ((-2.05, 0.55, 25.3), (-4.95, 1.40, 29.2), (-6.15, 2.15, 33.0), 2.45, 1.45, 0.28),
            ((2.05, 0.55, 25.3), (4.95, 1.40, 29.2), (6.15, 2.15, 33.0), 2.45, 1.45, 0.28),
            ((-4.05, 0.55, 23.5), (-7.35, 1.30, 26.4), (-8.45, 2.10, 29.6), 2.28, 1.34, 0.28),
            ((4.05, 0.55, 23.5), (7.35, 1.30, 26.4), (8.45, 2.10, 29.6), 2.28, 1.34, 0.28),
            ((-4.85, 0.70, 21.2), (-7.25, 1.40, 23.3), (-7.95, 2.15, 26.0), 1.98, 1.18, 0.26),
            ((4.85, 0.70, 21.2), (7.25, 1.40, 23.3), (7.95, 2.15, 26.0), 1.98, 1.18, 0.26),
            # Lush multi-tier sweeping rear SSJ mane (distinguishing armor_ssj from jacket_ssj!)
            ((0.0, 3.65, 19.2), (0.0, 6.85, 24.6), (0.0, 7.95, 31.0), 2.65, 1.55, 0.28),
            ((-2.55, 3.45, 19.5), (-4.95, 6.35, 24.4), (-6.05, 7.15, 29.8), 2.32, 1.36, 0.26),
            ((2.55, 3.45, 19.5), (4.95, 6.35, 24.4), (6.05, 7.15, 29.8), 2.32, 1.36, 0.26),
            ((-4.25, 2.85, 19.8), (-6.55, 5.05, 23.6), (-7.45, 5.85, 27.4), 1.98, 1.18, 0.26),
            ((4.25, 2.85, 19.8), (6.55, 5.05, 23.6), (7.45, 5.85, 27.4), 1.98, 1.18, 0.26),
            ((0.0, 3.85, 18.0), (0.0, 6.45, 18.2), (0.0, 7.45, 16.4), 2.45, 1.45, 0.35),
            # Twin sharp golden forehead locks
            ((-1.55, -3.25, 24.8), (-3.45, -4.85, 23.3), (-4.35, -4.85, 20.6), 1.50, 0.95, 0.24),
            ((1.55, -3.25, 24.8), (3.45, -4.85, 23.3), (4.35, -4.85, 20.6), 1.50, 0.95, 0.24),
        ]
        d_hair = _apply_spikes(d_cap, Hx, Hy, Hz, spikes, blend=0.38, wind=wind)

    m_ear_prot = (d_ears <= 0.10) & (Hy < 0.95) & (Hz < 19.2)
    m_hair = (d_hair <= 0.0) & ~m_ear_prot & ~(m_head & (Hy < -2.35) & (Hz < 20.1))
    # For long_base hair, allow back curtain to drape cleanly behind the torso (+Y > 2.2)
    m_hair = m_hair & ~(m_torso & (Ty < 2.2))

    # =========================================================================
    # HIGH-CONTRAST ANIME CEL SHADING (Lavender vs Blazing SSJ Gold)
    # =========================================================================
    ndl, curv = sdf_light_and_crease(d_hair)
    shade_v = ndl + 1.08 * np.clip(curv, -0.60, 0.35)

    if is_ssj:
        # Blazing electric SSJ gold body (`SSJ_BASE`) with crisp warm amber valleys & sunlit core highlights!
        core_r = np.sqrt((Hx / 4.2) ** 2 + ((Hy - 2.0) / 5.6) ** 2 + ((Hz - 24.5) / 5.6) ** 2)
        back_glow = np.where((Hy > 1.2) & (Hz >= 19.5), 0.45 * np.clip(1.10 - np.abs(Hx) / 5.2, 0.0, 1.0), 0.0)
        glow = 0.42 * np.clip(1.10 - core_r, 0.0, 1.0) + back_glow + np.clip((Hz - 24.0) / 11.0, -0.24, 0.20)
        hc = cel_ramp_4(
            shade_v + glow,
            P["SSJ_HI"], P["SSJ_BASE"], P["SSJ_SH"], P["SSJ_DEEP"],
            t_hi=1.08, t_mid=0.04, t_sh=-0.42,
        )
        hc = np.where((Hz < 17.6) | ((Hz < 21.2) & (Hy < -3.6)), P["SSJ_DEEP"], hc)
        # Focused sunlit crown glints (matching 134/130 S0/N0 golden brilliance without washing pale!)
        m_back_core = (Hy > 2.6) & (Hz >= 22.5) & (Hz <= 27.8) & (np.abs(Hx) < 2.6) & (curv > -0.10)
        hc = np.where(m_back_core, P["SSJ_HI_B"], hc)
    else:
        # Authentic 2D GBA Trunks lavender contrast:
        # vibrant electric magenta-lavender body (`LAV_BASE`) with crisp pink-white gloss ribbons & deep plum valleys!
        ang = np.arctan2(Hx, np.maximum(0.5, -Hy + 6.0))
        strand_flute = 0.18 * np.cos(ang * 7.5) * np.clip((25.5 - Hz) / 6.0, 0.0, 1.0)
        back_lift = np.where(Hy > 1.8, 0.28, 0.0)
        elev_bias = np.clip((Hz - 23.0) / 8.5, -0.42, 0.14)
        sv = shade_v + elev_bias + strand_flute + back_lift
        hc = cel_ramp_4(
            sv,
            P["LAV_HI"], P["LAV_BASE"], P["LAV_SH"], P["LAV_DEEP"],
            t_hi=1.22, t_mid=-0.02, t_sh=-0.38,
        )
        if style == "bob_base":
            # Crisp dark-plum undercut nape & center-part crease (128 S0/N0!)
            hc = np.where((Hz < 19.65) | ((Hz < 20.6) & (Hy > 0.0)), P["LAV_DEEP"], hc)
            hc = np.where((np.abs(Hx) < 1.35) & (Hy < -2.6) & (Hz < 24.5), P["LAV_DEEP"], hc)
        elif style == "long_base":
            # Soft organic strand shading & crown-to-mid sheen down the long back curtain (NO barcode stripes!)
            m_soft_sheen = (
                (Hy > 2.2) & (Hz >= 18.0) & (Hz <= 23.5)
                & (np.abs(Hx) < 4.5) & (np.cos(Hx * 0.85) > 0.35) & (curv > -0.20)
            )
            hc = np.where(m_soft_sheen, P["LAV_HI_B"], hc)
            # Subtle vertical dark-plum strand parting creases near bottom hem
            m_crease = (Hy > 2.4) & (Hz < 16.5) & (np.abs(np.sin(Hx * 1.15)) > 0.92)
            hc = np.where(m_crease | ((Hz < 11.9) & (Hy > 1.8)), P["LAV_DEEP"], hc)
            hc = np.where((np.abs(Hx) < 1.35) & (Hy < -2.6) & (Hz < 24.5), P["LAV_DEEP"], hc)

        # Focused anime pink-white crown sheen bands (keeping top dome vivid lavender, not washed white!)
        m_crown_hi = (
            (Hz >= 23.2) & (Hz <= 25.6)
            & (
                ((Hy < -1.4) & (np.abs(np.abs(Hx) - 2.35) < 0.62))
                | ((Hy > 1.6) & (np.abs(np.abs(Hx) - 2.05) < 0.68))
                | ((np.abs(Hx) >= 4.0) & (np.abs(Hy + 0.4) < 0.68))
            )
            & (curv > -0.10)
        )
        hc = np.where(m_crown_hi, np.where(Hy > 1.4, P["LAV_HI_B"], P["LAV_HI"]), hc)

        # Mid-transformation golden lightning flash streaks across lavender hair (`transform_1` matching a9 f1!)
        if xflash:
            band = np.sin(Hx * 0.95 + (Hz - 22.0) * 0.65)
            m_gold_streak = (Hz >= 21.5) & (band > 0.25)
            m_core_streak = (Hz >= 23.2) & (band > 0.68)
            hc = np.where(m_gold_streak, P["SSJ_BASE"], hc)
            hc = np.where(m_core_streak, P["SSJ_HI"], hc)

    return np.where(m_hair, hc, col)


def _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, spec):
    """Paint kinetic slash arcs, Ki blast flashes, and startled/hurt exclamation marks."""
    w_sc, h_sc = spec["w_sc"], spec["h_sc"]
    is_ssj = spec["is_ssj"]

    if pose["slash_arc"] is not None:
        for p0, p1, p2, r0, r1, r2, cmode in pose["slash_arc"]:
            sp0 = (p0[0] * w_sc, p0[1], p0[2] * h_sc)
            sp1 = (p1[0] * w_sc, p1[1], p1[2] * h_sc)
            sp2 = (p2[0] * w_sc, p2[1], p2[2] * h_sc)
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
        kx *= w_sc
        kz *= h_sc
        d_orb = np.sqrt((X - kx) ** 2 + (Y - ky) ** 2 + (Z - kz) ** 2) - kr
        if kstyle == "star":
            d_rx = sd_ellipsoid(X, Y, Z, kx, ky, kz, kr * 1.45, kr * 0.55, kr * 0.45)
            d_rz = sd_ellipsoid(X, Y, Z, kx, ky, kz, kr * 0.45, kr * 0.55, kr * 1.50)
            d_orb = np.minimum(d_orb, np.minimum(d_rx, d_rz))
        m_orb = d_orb <= 0.0
        outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        col = np.where(m_orb, np.where(d_orb <= -kr * 0.42, P["KI_CORE"], outer), col)

    marks = pose.get("marks")
    if marks in ("hurt_0", "alert_0"):
        for p0, p1 in (
            ((-6.4, -2.2, 25.6), (-7.8, -2.5, 27.0)),
            ((-4.8, -2.2, 27.8), (-5.7, -2.5, 29.4)),
        ):
            d_t = sd_capsule(Hx, Hy, Hz, *p0, *p1, 0.46, 0.34)
            col = np.where((d_t <= 0.0) & (col == 0), P["WHITE_HI"], col)
    elif marks in ("hurt_1", "alert_1"):
        for p0, p1 in (
            ((6.2, -2.2, 25.4), (7.7, -2.5, 26.8)),
            ((4.6, -2.2, 27.6), (5.5, -2.5, 29.2)),
        ):
            d_t = sd_capsule(Hx, Hy, Hz, *p0, *p1, 0.46, 0.34)
            col = np.where((d_t <= 0.0) & (col == 0), P["WHITE_HI"], col)

    return col


def _prune_specks(col, min_size=6):
    """Remove tiny unintended 1..5 voxel specks while keeping intentional marks (>= 8 vox)."""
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
    col = _prune_specks(clean_isolated(col), min_size=6)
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
    """Build 2x sculpted voxel grid col[z, y, x] (uint8) for any of the 7 Trunks forms."""
    if form_name not in FORMS:
        raise ValueError(f"Unknown Trunks form: {form_name}")
    if pose_name not in POSES:
        raise ValueError(f"Unknown Trunks pose: {pose_name}")

    spec = _FORM_SPECS[form_name]
    pose = POSES[pose_name]
    intro = spec["outfit"] == "intro"
    if intro:
        pose = trunks_intro.stage(pose_name, pose)
    w_sc, h_sc = spec["w_sc"], spec["h_sc"]

    gx, gy, gz = pose["grid_pad"]
    sx = int(gx) + 14
    sy = int(gy) + 18
    sz = int(gz) + (14 if not pose["ko_flat"] else 6)
    sx += sx % 2
    sy += sy % 2

    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * VOX
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * VOX
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * VOX
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    col = np.zeros((sz, sy, sx), dtype=np.uint8)

    # 1. Torso & head rig transforms
    to = pose["torso_offset"]
    t_rot = pose["torso_rot"]
    torso_local_p = (0.0, 0.0, 10.5 * h_sc)
    if pose["fly_mode"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 11.4 + to[2])
    elif pose["ko_flat"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 3.05 + to[2])
    else:
        torso_pivot_w = (to[0], to[1], 10.5 * h_sc + to[2])
    Tx, Ty, Tz = _inv_transform(X, Y, Z, torso_pivot_w, t_rot, torso_local_p)

    neck_rel_w = _fwd_rotate((0.0, 0.0, (14.4 - 10.5) * h_sc), t_rot)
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
    if intro:
        # Rotate about the skull so the chin clears the collar in a backbend.
        x, y, z = head_pivot_w
        head_pivot_w = pose.get("skull", (x, y - 0.35, z + 5.2))
    Hx, Hy, Hz = _inv_transform(X, Y, Z, head_pivot_w, pose["head_rot"], (0, 0, 0 if intro else 14.4))

    # 2. Legs & outfit-specific boots
    col = _paint_legs_and_boots(col, X, Y, Z, pose, spec["outfit"], w_sc, h_sc)

    # 3. Torso, outfit, belt & diagonal back scabbard
    col, m_torso = _paint_torso_and_outfit(col, Tx, Ty, Tz, spec, pose)

    # 4. Neck (deep warm-tan anchor under chin)
    d_neck = sd_capsule(Tx, Ty, Tz, 0.0, 0.0, 13.0 * h_sc, 0.0, -0.10, 15.2 * h_sc, 1.66 * w_sc, 1.56 * w_sc)
    col = np.where((d_neck <= 0.0) & ~m_torso, P["SKIN_W_DEEP"], col)

    if intro:
        col = trunks_intro.head(col, Hx, Hy, Hz, Y - head_pivot_w[1], Z - head_pivot_w[2],
                                pose, spec["is_ssj"])
    else:
        col, m_head, d_ears = _paint_head_and_face(col, Hx, Hy, Hz, spec["is_ssj"], pose["expr"])
        col = _paint_trunks_hair(col, Hx, Hy, Hz, spec, m_head, d_ears, m_torso, Ty, pose)

    # Paint hands last so the palms stay visible against the fringe.
    col = _paint_arms_and_hands(col, X, Y, Z, pose, spec, torso_pivot_w, t_rot, torso_local_p)

    # Kinetic slash arcs, Ki blast flashes & startled/hurt marks
    col = _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, spec)

    return _crop_symmetric(col)
