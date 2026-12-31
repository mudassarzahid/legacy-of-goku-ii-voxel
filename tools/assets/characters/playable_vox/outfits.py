#!/usr/bin/env python3
"""All DBZ Legacy of Goku II outfit sculpts, limbs, billowing capes, and multi-pose Z-Sword
with high-contrast 3D SDF anime cel shading and crisp GBA-style seam/crease accents.
"""
import numpy as np

from playable_vox.palette import P
from playable_vox.vox_io import (
    cel_ramp_4,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    sdf_light_and_crease,
    smin,
)


def _skin_ramp(skin_key):
    if skin_key == "piccolo":
        return (P["PIC_HI"], P["PIC_MID"], P["PIC_SH"], P["PIC_DEEP"])
    if skin_key == "human_warm":
        return (P["SKIN_W_HI"], P["SKIN_W_MID"], P["SKIN_W_SHADE"], P["SKIN_W_DEEP"])
    return (P["SKIN_HI"], P["SKIN_MID"], P["SKIN_SHADE"], P["SKIN_DEEP"])


def _boot_colors(outfit):
    """Return (hi, mid, sh, sole, tip_hi_or_None) for each outfit's boots."""
    if outfit == "overalls":
        return (P["BOOT_HI"], P["BOOT_MID"], P["BOOT_SH"], P["BOOT_SOLE"], None)
    if outfit == "gohan_gi":
        return (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["DARK_DEEP"], None)
    if outfit in ("saiyan_armor", "saiyan_armor_pad"):
        return (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["DARK_DEEP"], P["GOLD_HI"])
    if outfit in ("goku_gi", "future_gohan_gi"):
        return (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["DARK_DEEP"], P["GOLD_MID"])
    if outfit == "yardrat":
        return (P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], P["BOOT_SOLE"], P["WHITE_MID"])
    if outfit in ("piccolo_cape", "piccolo_gi"):
        return (P["BOOT_MID"], P["BOOT_SH"], P["BOOT_SOLE"], P["DARK_DEEP"], None)
    if outfit == "trunks_jacket":
        return (P["GOLD_HI"], P["TAN_HI"], P["TAN_SH"], P["BOOT_SOLE"], P["GOLD_HI"])
    if outfit == "trunks_intro":
        return (P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"], P["WHITE_MID"])
    return (P["BOOT_HI"], P["BOOT_MID"], P["BOOT_SH"], P["BOOT_SOLE"], None)


def _limb_style(outfit, skin_key):
    """Describe 4-stop ramps (hi, mid, sh, deep) for pants, ankle, sleeve, wrist, hand."""
    skin4 = _skin_ramp(skin_key)
    if outfit == "overalls":
        return {
            "pants": (P["GREEN_HI"], P["GREEN_MID"], P["GREEN_SH"], P["GREEN_DEEP"]),
            "ankle": skin4,
            "sleeve": (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"]),
            "sleeve_end_t": 0.42,
            "forearm": skin4,
            "wrist": None,
            "hand": skin4,
            "pant_r": (2.15, 1.95),
        }
    if outfit == "gohan_gi":
        return {
            "pants": (P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"]),
            "ankle": (P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"], P["PURP_DEEP"]),
            "sleeve": (P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"]),
            "sleeve_end_t": 0.30,
            "forearm": skin4,
            "wrist": (P["RED_HI"], P["RED_MID"], P["RED_SH"]),
            "hand": skin4,
            "pant_r": (2.15, 1.85),
        }
    if outfit in ("saiyan_armor", "saiyan_armor_pad"):
        return {
            "pants": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "ankle": (P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], P["BLUE_DEEP"]),
            "sleeve": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "sleeve_end_t": 0.72,
            "forearm": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "wrist": (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"]),
            "hand": (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"]),
            "pant_r": (1.85, 1.55),
        }
    if outfit == "goku_gi":
        return {
            "pants": (P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"]),
            "ankle": (P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"], P["GI_ORG_DEEP"]),
            "sleeve": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "sleeve_end_t": 0.38,
            "forearm": skin4,
            "wrist": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"]),
            "hand": skin4,
            "pant_r": (2.15, 1.85),
        }
    if outfit == "future_gohan_gi":
        return {
            "pants": (P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"]),
            "ankle": (P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"], P["GI_ORG_DEEP"]),
            "sleeve": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "sleeve_end_t": 0.85,
            "forearm": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "wrist": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"]),
            "hand": skin4,
            "pant_r": (2.10, 1.80),
        }
    if outfit == "yardrat":
        return {
            "pants": (P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"]),
            "ankle": (P["WHITE_MID"], P["WHITE_SH"], P["BLUE_MID"], P["BLUE_DEEP"]),
            "sleeve": (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"]),
            "sleeve_end_t": 0.55,
            "forearm": skin4,
            "wrist": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"]),
            "hand": skin4,
            "pant_r": (2.10, 1.80),
        }
    if outfit in ("piccolo_cape", "piccolo_gi"):
        return {
            "pants": (P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"]),
            "ankle": (P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"], P["PURP_DEEP"]),
            "sleeve": (P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"]),
            "sleeve_end_t": 0.25,
            "forearm": skin4,
            "wrist": (P["RED_HI"], P["RED_MID"], P["RED_SH"]),
            "hand": skin4,
            "pant_r": (2.15, 1.85),
            "piccolo_arms": True,
        }
    if outfit in ("trunks_jacket", "trunks_intro"):
        return {
            "pants": (P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"]),
            "ankle": (P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"], P["DARK_DEEP"]),
            "sleeve": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "sleeve_end_t": 0.80,
            "forearm": (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            "wrist": None,
            "hand": skin4,
            "pant_r": (1.95, 1.65),
        }
    raise ValueError(f"Unknown outfit: {outfit}")


def _leg_joints_aframe(pose, leg_key, w_sc, h_sc):
    """Map leg joints into a joined-hip A-frame stance flaring outward to the boots."""
    hip, knee, ankle, toe_v = pose[leg_key]
    if pose["fly_mode"]:
        hx_s, kx_s, ax_s = 0.54, 0.68, 0.78
        hz_drop = 0.0
    elif pose["ko_flat"]:
        hx_s, kx_s, ax_s = 0.62, 0.84, 0.98
        hz_drop = 0.0
    else:
        # True / \ A-frame: hip ±1.22 -> knee ±2.04 -> ankle ±2.86
        hx_s, kx_s, ax_s = 0.50, 0.80, 1.12
        hz_drop = 0.20

    # Preserve extra lateral kick/split reach when a pose pushes a knee wide (> 3.0)
    kx_raw = knee[0]
    if abs(kx_raw) > 3.0:
        kx_eff = np.sign(kx_raw) * (3.0 * kx_s + (abs(kx_raw) - 3.0))
    else:
        kx_eff = kx_raw * kx_s

    hx, hy, hz = hip[0] * hx_s * w_sc, hip[1], hip[2] * h_sc - hz_drop
    kx, ky, kz = kx_eff * w_sc, knee[1], knee[2] * h_sc
    ax, ay, az = ankle[0] * ax_s * w_sc, ankle[1], ankle[2] * h_sc
    grounded = (not pose["fly_mode"]) and (not pose["ko_flat"]) and (ankle[2] < 2.75)
    if grounded:
        az = ankle[2]
    # Outward toe splay matching 2D / \ chibi boots
    tvx = toe_v[0] * (1.40 if not pose["fly_mode"] else 0.9)
    return (hx, hy, hz), (kx, ky, kz), (ax, ay, az), (tvx, toe_v[1], toe_v[2]), grounded


def paint_legs_and_boots(col, X, Y, Z, pose, outfit, skin_key, w_sc=1.0, h_sc=1.0):
    """Sculpt A-frame legs with joined upper thighs and rounded boots."""
    st = _limb_style(outfit, skin_key)
    b_hi, b_mid, b_sh, b_sole, b_tip = _boot_colors(outfit)
    p_hi, p_mid, p_sh, p_deep = st["pants"]
    a_hi, a_mid, a_sh, a_deep = st["ankle"]
    pr0, pr1 = st["pant_r"]

    r_hip, r_knee, r_ank, r_toe, r_gnd = _leg_joints_aframe(pose, "r_leg", w_sc, h_sc)
    l_hip, l_knee, l_ank, l_toe, l_gnd = _leg_joints_aframe(pose, "l_leg", w_sc, h_sc)
    legs_data = [
        (r_hip, r_knee, r_ank, r_toe, r_gnd),
        (l_hip, l_knee, l_ank, l_toe, l_gnd),
    ]

    # Slimmer rounded pelvis / crotch saddle bridging both hips with zero gap while walking
    pelv_drop = 0.65 if not (pose["fly_mode"] or pose["ko_flat"]) else 0.15
    pelv_r = (pr0 - 0.10) * w_sc
    d_pelvis = sd_capsule(
        X, Y, Z,
        r_hip[0], r_hip[1], r_hip[2] - pelv_drop,
        l_hip[0], l_hip[1], l_hip[2] - pelv_drop,
        pelv_r, pelv_r,
    )
    # Trim hip radius slightly so outer silhouette flares / \ cleanly from slim hips to boots
    r_hip_full = (pr0 + 0.04) * w_sc
    kz_avg = 0.5 * (r_knee[2] + l_knee[2])
    hz_avg = 0.5 * (r_hip[2] + l_hip[2])

    if outfit == "overalls":
        # Bare skin calves below the shorts hem (following the / \ knee->ankle line)
        d_calves = np.full_like(X, 1e6)
        for (_, knee, ank, _, _) in legs_data:
            d_c = sd_capsule(X, Y, Z, knee[0], knee[1], knee[2], ank[0], ank[1], ank[2], 1.32 * w_sc, 1.26 * w_sc)
            d_calves = np.minimum(d_calves, d_c)
        m_ankle = d_calves <= 0.0
        ndl_a, _ = sdf_light_and_crease(d_calves)
        ank_c = cel_ramp_4(ndl_a, a_hi, a_mid, a_sh, a_deep, 0.34, -0.05, -0.45)
        ank_c = np.where(Z > kz_avg - 0.75, a_deep, ank_c)
        col = np.where(m_ankle, ank_c, col)

        # Joined green overall shorts (pelvis + both thighs blended smoothly, / \ flare, zero thigh gap!)
        d_s_r = sd_capsule(X, Y, Z, r_hip[0], r_hip[1], r_hip[2], r_knee[0], r_knee[1], r_knee[2], r_hip_full, (pr0 - 0.10) * w_sc)
        d_s_l = sd_capsule(X, Y, Z, l_hip[0], l_hip[1], l_hip[2], l_knee[0], l_knee[1], l_knee[2], r_hip_full, (pr0 - 0.10) * w_sc)
        d_shorts = smin(smin(d_s_r, d_s_l, 0.48), d_pelvis, 0.45)
        m_sh = d_shorts <= 0.0
        ndl_s, curv_s = sdf_light_and_crease(d_shorts)
        sh_c = cel_ramp_4(ndl_s + 0.65 * np.clip(curv_s, -0.5, 0.3), p_hi, p_mid, p_sh, p_deep, 0.34, -0.04, -0.40)
        sh_c = np.where(
            (Z < kz_avg + 0.45)
            | ((np.abs(X) < 0.34) & (Z < hz_avg - 0.15)),
            p_deep, sh_c,
        )
        col = np.where(m_sh, sh_c, col)
    else:
        # Full trousers / undersuit legs joined smoothly at pelvis & upper thighs in / \ A-frame
        leg_sdfs = []
        for (hip, knee, ank, _, _) in legs_data:
            d_th = sd_capsule(X, Y, Z, hip[0], hip[1], hip[2], knee[0], knee[1], knee[2], r_hip_full, pr1 * w_sc)
            d_cf = sd_capsule(X, Y, Z, knee[0], knee[1], knee[2], ank[0], ank[1], ank[2], pr1 * w_sc, (pr1 - 0.24) * w_sc)
            leg_sdfs.append(smin(d_th, d_cf, 0.38))
        d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.48), d_pelvis, 0.48)
        m_leg = d_legs <= 0.0
        ndl_l, curv_l = sdf_light_and_crease(d_legs)
        leg_c = cel_ramp_4(ndl_l + 0.70 * np.clip(curv_l, -0.5, 0.3), p_hi, p_mid, p_sh, p_deep, 0.34, -0.04, -0.38)
        # Crisp narrow inner-thigh / crotch seam separating the two / \ legs cleanly
        leg_c = np.where((np.abs(X) < 0.34) & (Z < hz_avg - 0.20) & (Z > kz_avg - 0.4), p_deep, leg_c)
        col = np.where(m_leg, leg_c, col)

    # Chunky rounded boots along (heel -> toe) + upper cuff
    for (_, _, ank, toe_v, grounded) in legs_data:
        ax, ay, az = ank
        tx, ty, tz = ax + toe_v[0] * w_sc, ay + toe_v[1], az + toe_v[2]
        heel_x, heel_y, heel_z = ax - toe_v[0] * 0.35, ay - toe_v[1] * 0.45, az + toe_v[2] * 0.90
        d_foot = sd_capsule(X, Y, Z, heel_x, heel_y, heel_z, tx, ty, tz, 1.56 * w_sc, 1.50 * w_sc)
        d_cuff = sd_ellipsoid(X, Y, Z, ax, ay, az + 0.15, 1.62 * w_sc, 1.68 * w_sc, 1.15)
        d_boot = smin(d_foot, d_cuff, 0.40)
        if grounded:
            d_boot = np.maximum(d_boot, -Z)

        m_boot = d_boot <= 0.0
        ndl_b, _ = sdf_light_and_crease(d_boot)
        bc = cel_ramp_4(ndl_b, b_hi, b_mid, b_sh, b_sole, 0.38, -0.04, -0.48)
        toe_dist = np.sqrt((X - tx) ** 2 + (Y - ty) ** 2 + (Z - tz) ** 2)
        if b_tip is not None:
            bc = np.where(toe_dist < 2.05, b_tip, bc)
        else:
            bc = np.where((toe_dist < 1.95) & (ndl_b > 0.15), b_hi, bc)
        bc = np.where(Z > az + 0.65, b_sh, bc)
        if grounded:
            bc = np.where(Z < 0.85, b_sole, bc)
        else:
            bc = np.where((Z - min(tz, heel_z)) < -0.70, b_sole, bc)
        col = np.where(m_boot, bc, col)

    return col


def paint_torso_and_outfit(col, Tx, Ty, Tz, outfit, accessories, pose, w_sc=1.0, h_sc=1.0):
    """Sculpt outfit torso in torso-local coordinates (Tx, Ty, Tz) with crisp 3D cel shading."""
    X0 = Tx / w_sc
    Y0 = Ty / (0.5 + 0.5 * w_sc)
    Z = Tz / h_sc

    waist_str = 0.09 if outfit == "overalls" else 0.15
    taper = 1.0 - waist_str * np.exp(-((Z - 8.95) / 2.25) ** 2)
    depth_slim = 0.94 if outfit == "overalls" else 0.88
    X = X0 / taper
    Y = Y0 / (taper * depth_slim)

    m_torso_mask = np.zeros_like(col, dtype=bool)
    billow = pose.get("cape_billow", 0.0)

    # =========================================================================
    # 1. KID GOHAN OVERALLS + FITTED WHITE T-SHIRT
    # =========================================================================
    if outfit == "overalls":
        d_shirt_body = sd_round_box(X, Y, Z, 0.0, 0.0, 12.05, 4.15, 2.95, 1.85, 1.15)
        d_yoke = sd_capsule(X, Y, Z, -3.75, 0.0, 12.65, 3.75, 0.0, 12.65, 1.62, 1.62)
        d_shirt = smin(d_shirt_body, d_yoke, 0.65)
        m_shirt = d_shirt <= 0.0
        ndl_s, _ = sdf_light_and_crease(d_shirt)
        sc = cel_ramp_4(ndl_s, P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"], 0.36, -0.04, -0.40)
        # Crisp dark collar/head-cast shadow right under neck & lower shirt crease
        sc = np.where((Z >= 13.35) & (np.abs(X) < 2.2), P["WHITE_DEEP"], sc)
        sc = np.where(Z < 10.95, P["WHITE_DEEP"], sc)
        col = np.where(m_shirt, sc, col)

        d_belly = sd_ellipsoid(X, Y, Z, 0.0, -0.05, 8.35, 4.25, 3.20, 3.10)
        d_bib_f = sd_round_box(X, Y, Z, 0.0, -2.65, 10.25, 2.60, 0.78, 1.55, 0.35)
        d_bib_b = sd_round_box(X, Y, Z, 0.0,  2.58, 10.25, 2.60, 0.75, 1.55, 0.35)
        d_ov = smin(d_belly, np.minimum(d_bib_f, d_bib_b), 0.28)
        d_straps = np.full_like(X, 1e6)
        for side in (-1.0, 1.0):
            sx_s = side * 2.05
            sf = sd_round_box(X, Y, Z, sx_s, -2.85, 12.35, 0.56, 0.42, 1.35, 0.22)
            st = sd_round_box(X, Y, Z, sx_s,  0.00, 13.75, 0.56, 2.85, 0.38, 0.22)
            sb = sd_round_box(X, Y, Z, sx_s,  2.80, 12.35, 0.56, 0.42, 1.35, 0.22)
            d_straps = np.minimum(d_straps, smin(st, np.minimum(sf, sb), 0.22))
        d_ov = np.minimum(d_ov, d_straps)
        m_ov = d_ov <= 0.0
        ndl_o, curv_o = sdf_light_and_crease(d_ov)
        oc = cel_ramp_4(ndl_o + 0.60 * np.clip(curv_o, -0.5, 0.3), P["GREEN_HI"], P["GREEN_MID"], P["GREEN_SH"], P["GREEN_DEEP"], 0.34, -0.02, -0.38)
        # Crisp dark bib outline/waist seam & crotch crease matching 2D overalls!
        m_seam = (
            ((np.abs(Z - 8.75) < 0.28) & (np.abs(Y) > 2.2))
            | ((np.abs(Z - 11.65) < 0.26) & (np.abs(X) < 2.65) & (Y < -2.2))
            | ((np.abs(X) < 0.65) & (Z < 7.6))
        )
        oc = np.where(m_seam, P["GREEN_DEEP"], oc)
        oc = np.where((Z > 13.60) & (d_straps <= 0.08), P["GREEN_HI"], oc)
        col = np.where(m_ov, oc, col)

        d_btns = np.minimum(
            sd_ellipsoid(X, Y, Z, -2.05, -3.28, 11.30, 0.76, 0.50, 0.76),
            sd_ellipsoid(X, Y, Z,  2.05, -3.28, 11.30, 0.76, 0.50, 0.76),
        )
        m_btns = d_btns <= 0.0
        col = np.where(m_btns, np.where(Z >= 11.25, P["GOLD_HI"], P["GOLD_SH"]), col)
        m_torso_mask = m_shirt | m_ov | m_btns

    # =========================================================================
    # 2. SAIYAN BATTLE ARMOR (with or without flaring shoulder pads)
    # =========================================================================
    elif outfit in ("saiyan_armor", "saiyan_armor_pad"):
        d_suit = sd_round_box(X, Y, Z, 0.0, 0.0, 9.6, 4.15, 3.05, 4.10, 1.35)
        m_suit = d_suit <= 0.0
        ndl_su, _ = sdf_light_and_crease(d_suit)
        col = np.where(m_suit, cel_ramp_4(ndl_su, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.34, -0.02, -0.38), col)

        d_plate = sd_round_box(X, Y, Z, 0.0, 0.0, 11.1, 4.35, 3.25, 2.65, 0.85)
        d_straps = np.full_like(X, 1e6)
        for side in (-1.0, 1.0):
            sx_s = side * 2.55
            st = sd_round_box(X, Y, Z, sx_s, 0.0, 13.75, 1.05, 3.05, 0.55, 0.25)
            d_straps = np.minimum(d_straps, st)
            if outfit == "saiyan_armor_pad":
                pad = sd_round_box(X, Y, Z, side * 4.55, 0.0, 13.45, 1.75, 2.35, 0.75, 0.35)
                d_straps = np.minimum(d_straps, pad)

        m_plate = d_plate <= 0.0
        ndl_p, _ = sdf_light_and_crease(d_plate)
        pc = cel_ramp_4(ndl_p, P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"], 0.36, -0.02, -0.38)
        # Crisp dark plate borders & center sternum seam!
        pc = np.where((Z < 8.85) | (Z > 13.40) | ((np.abs(X) < 0.28) & (Y < -2.5) & (Z > 10.6)), P["WHITE_DEEP"], pc)
        # Golden Saiyan ribs with crisp dark groove lines!
        m_gold_ribs = (
            ((Z >= 9.0) & (Z <= 10.6) & (np.abs(Y) > 2.4) & (np.abs(X) < 3.4))
            | ((Z >= 11.8) & (Z <= 12.8) & (Y < -2.5) & (np.abs(X) > 1.2) & (np.abs(X) < 3.6))
        )
        gc_r = cel_ramp_4(ndl_p, P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"], 0.32, -0.04, -0.40)
        pc = np.where(m_gold_ribs, gc_r, pc)
        pc = np.where(m_gold_ribs & ((np.abs(Z - 9.8) < 0.26) | (np.abs(Z - 9.05) < 0.22) | (np.abs(Z - 10.55) < 0.22)), P["GOLD_DEEP"], pc)
        col = np.where(m_plate, pc, col)

        m_str = d_straps <= 0.0
        ndl_st, _ = sdf_light_and_crease(d_straps)
        col = np.where(m_str, cel_ramp_4(ndl_st, P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"], 0.34, -0.05, -0.40), col)
        m_torso_mask = m_suit | m_plate | m_str

    # =========================================================================
    # 3. ORANGE TURTLE SCHOOL GI (Goku & Future Gohan)
    # =========================================================================
    elif outfit in ("goku_gi", "future_gohan_gi"):
        d_under = sd_round_box(X, Y, Z, 0.0, 0.0, 11.8, 4.15, 3.00, 2.15, 1.10)
        m_under = d_under <= 0.0
        ndl_u, _ = sdf_light_and_crease(d_under)
        col = np.where(m_under, cel_ramp_4(ndl_u, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.32, -0.04, -0.38), col)

        d_gi = sd_round_box(X, Y, Z, 0.0, 0.0, 9.8, 4.40, 3.30, 3.85, 1.15)
        d_vneck = sd_ellipsoid(X, Y, Z, 0.0, -3.1, 12.8, 1.95, 1.50, 2.35)
        d_gi = np.maximum(d_gi, -d_vneck)
        m_gi = d_gi <= 0.0
        ndl_g, curv_g = sdf_light_and_crease(d_gi)
        gc = cel_ramp_4(ndl_g + 0.50 * np.clip(curv_g, -0.4, 0.3), P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"], 0.36, -0.02, -0.38)
        # Crisp diagonal gi lapel fold crease & lower hem shadow!
        m_lapel = (Y < -2.3) & (Z >= 9.0) & (Z <= 12.8) & (np.abs(X - (Z - 10.6) * 0.55) < 0.30)
        gc = np.where(m_lapel | (Z < 6.45), P["GI_ORG_DEEP"], gc)
        # Back Kanji circle emblem
        m_kanji = (Y > 2.75) & (np.sqrt(X * X + (Z - 11.2) ** 2) < 1.40)
        gc = np.where(m_kanji, P["WHITE_HI"], gc)
        gc = np.where(m_kanji & (np.sqrt(X * X + (Z - 11.2) ** 2) < 0.68), P["DARK_DEEP"], gc)
        col = np.where(m_gi, gc, col)

        d_sash = sd_round_box(X, Y, Z, 0.0, 0.0, 8.45, 4.55, 3.48, 0.78, 0.35)
        m_sash = d_sash <= 0.0
        ndl_sa, _ = sdf_light_and_crease(d_sash)
        sa_c = cel_ramp_4(ndl_sa, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.34, -0.02, -0.36)
        sa_c = np.where((Z < 7.88) | (Z > 9.02), P["BLUE_DEEP"], sa_c)
        col = np.where(m_sash, sa_c, col)
        m_torso_mask = m_under | m_gi | m_sash

    # =========================================================================
    # 4. GOHAN PICCOLO GI
    # =========================================================================
    elif outfit == "gohan_gi":
        d_under = sd_round_box(X, Y, Z, 0.0, 0.0, 12.0, 4.05, 2.95, 1.95, 1.05)
        m_under = d_under <= 0.0
        ndl_u, _ = sdf_light_and_crease(d_under)
        col = np.where(m_under, cel_ramp_4(ndl_u, P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"], 0.34, -0.04, -0.40), col)

        d_gi = sd_round_box(X, Y, Z, 0.0, 0.0, 9.7, 4.35, 3.25, 3.75, 1.10)
        d_vneck = sd_ellipsoid(X, Y, Z, 0.0, -3.0, 12.8, 2.05, 1.50, 2.15)
        d_gi = np.maximum(d_gi, -d_vneck)
        m_gi = d_gi <= 0.0
        ndl_g, _ = sdf_light_and_crease(d_gi)
        gc = cel_ramp_4(ndl_g, P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"], 0.34, -0.02, -0.38)
        gc = np.where(Z < 6.45, P["PURP_DEEP"], gc)
        col = np.where(m_gi, gc, col)

        d_sash = sd_round_box(X, Y, Z, 0.0, 0.0, 8.45, 4.50, 3.45, 0.78, 0.35)
        m_sash = d_sash <= 0.0
        ndl_sa, _ = sdf_light_and_crease(d_sash)
        sa_c = cel_ramp_4(ndl_sa, P["RED_HI"], P["RED_MID"], P["RED_SH"], P["RED_DEEP"], 0.34, -0.02, -0.36)
        sa_c = np.where((Z < 7.88) | (Z > 9.02), P["RED_DEEP"], sa_c)
        col = np.where(m_sash, sa_c, col)
        m_torso_mask = m_under | m_gi | m_sash

    # =========================================================================
    # 5. GOKU YARDRAT OUTFIT
    # =========================================================================
    elif outfit == "yardrat":
        d_tunic = sd_round_box(X, Y, Z, 0.0, 0.0, 10.0, 4.40, 3.30, 3.90, 1.15)
        m_tunic = d_tunic <= 0.0
        ndl_t, _ = sdf_light_and_crease(d_tunic)
        tc = cel_ramp_4(ndl_t, P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"], 0.34, -0.04, -0.40)
        bc = cel_ramp_4(ndl_t, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.34, -0.04, -0.40)
        m_blue_band = (np.abs(Z - 11.4) < 0.75) | ((X < -1.2) & (Z > 11.8)) | (Z < 8.4)
        tc = np.where(m_blue_band, bc, tc)
        m_diag = np.abs((Z - 10.5) - 0.55 * X) < 0.72
        tanc = cel_ramp_4(ndl_t, P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], P["TAN_DEEP"], 0.34, -0.04, -0.40)
        tc = np.where(m_diag & (np.abs(Y) > 2.3), tanc, tc)
        col = np.where(m_tunic, tc, col)
        m_torso_mask = m_tunic

    # =========================================================================
    # 6. PICCOLO GI & DYNAMIC BILLOWING WEIGHTED CAPE
    # =========================================================================
    elif outfit in ("piccolo_gi", "piccolo_cape"):
        d_gi = sd_round_box(X, Y, Z, 0.0, 0.0, 9.8, 4.40, 3.30, 3.85, 1.15)
        d_vneck = sd_ellipsoid(X, Y, Z, 0.0, -3.1, 13.0, 1.65, 1.45, 2.00)
        d_gi = np.maximum(d_gi, -d_vneck)
        m_gi = d_gi <= 0.0
        ndl_g, _ = sdf_light_and_crease(d_gi)
        gc = cel_ramp_4(ndl_g, P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"], 0.34, -0.02, -0.38)
        gc = np.where(Z < 6.45, P["PURP_DEEP"], gc)
        col = np.where(m_gi, gc, col)

        d_sash = sd_round_box(X, Y, Z, 0.0, 0.0, 8.45, 4.55, 3.48, 0.80, 0.35)
        m_sash = d_sash <= 0.0
        ndl_sa, _ = sdf_light_and_crease(d_sash)
        sa_c = cel_ramp_4(ndl_sa, P["RED_HI"], P["RED_MID"], P["RED_SH"], P["RED_DEEP"], 0.34, -0.02, -0.36)
        sa_c = np.where((Z < 7.88) | (Z > 9.02), P["RED_DEEP"], sa_c)
        col = np.where(m_sash, sa_c, col)
        m_torso_mask = m_gi | m_sash

        if outfit == "piccolo_cape":
            d_mantle_c = sd_round_box(X, Y, Z, 0.0, 0.20, 12.95, 6.25, 3.65, 1.45, 0.72)
            d_wing_l = sd_capsule(X, Y, Z, -3.5, 0.25, 13.4, -6.4, 0.35 + billow * 0.45, 11.8 + billow * 0.35, 1.75, 1.15)
            d_wing_r = sd_capsule(X, Y, Z,  3.5, 0.25, 13.4,  6.4, 0.35 + billow * 0.45, 11.8 + billow * 0.35, 1.75, 1.15)
            d_mantle = smin(d_mantle_c, np.minimum(d_wing_l, d_wing_r), 0.45)
            d_m_v = sd_ellipsoid(X, Y, Z, 0.0, -3.3, 12.2, 2.25, 1.65, 1.95)
            d_mantle = np.maximum(d_mantle, -d_m_v)

            # Dynamic billowing pleated cape responding to movement (`billow`!)
            cape_t = np.clip((13.3 - Z) / 11.4, 0.0, 1.0)
            cape_half_w = 4.95 + (1.20 + 0.55 * billow) * cape_t
            pleat_wave = 0.42 * np.cos(X0 * 1.15) * (0.25 + 0.75 * cape_t)
            cape_y_center = (
                3.15
                + (1.35 + 2.40 * billow) * cape_t
                + 0.75 * billow * (cape_t ** 2)
                + 0.14 * (X0 * X0 / 25.0)
                + pleat_wave
            )
            m_cape_drape = (
                (Z >= 1.8) & (Z <= 13.5)
                & (np.abs(X0) <= cape_half_w)
                & (np.abs(Y0 - cape_y_center) <= 0.85)
            )
            m_cape = (d_mantle <= 0.0) | m_cape_drape
            ndl_m, _ = sdf_light_and_crease(d_mantle)
            cc = cel_ramp_4(ndl_m, P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"], 0.34, -0.04, -0.40)
            # High-contrast vertical anime cloth pleats on flowing cape!
            pleat_lit = np.cos(X0 * 1.15)
            cc_drape = np.where(pleat_lit > 0.35, P["WHITE_HI"],
                       np.where(pleat_lit > -0.25, P["WHITE_MID"],
                       np.where(pleat_lit > -0.70, P["WHITE_SH"], P["WHITE_DEEP"])))
            cc_drape = np.where(Z < 2.8, P["WHITE_DEEP"], cc_drape)
            cc = np.where(m_cape_drape & (d_mantle > 0.0), cc_drape, cc)
            col = np.where(m_cape, cc, col)
            m_torso_mask |= m_cape

    # =========================================================================
    # 7. TRUNKS CAPSULE CORP CROPPED JACKET
    # =========================================================================
    elif outfit in ("trunks_jacket", "trunks_intro"):
        is_intro = outfit == "trunks_intro"
        d_inner = sd_round_box(X, Y, Z, 0.0, 0.0, 10.0, 4.15, 3.05, 3.75, 1.15)
        m_inner = d_inner <= 0.0
        ndl_i, _ = sdf_light_and_crease(d_inner)
        if is_intro:
            ic_top = cel_ramp_4(ndl_i, P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"], 0.32, -0.05, -0.40)
            ic_bot = cel_ramp_4(ndl_i, P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"], 0.34, -0.02, -0.38)
            ic = np.where(Z >= 8.5, ic_top, ic_bot)
        else:
            ic = cel_ramp_4(ndl_i, P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"], 0.38, 0.02, -0.35)
        col = np.where(m_inner, ic, col)

        d_jkt = sd_round_box(X, Y, Z, 0.0, 0.15, 11.65, 4.50, 3.35, 2.25, 0.85)
        d_open = sd_round_box(X, Y, Z, 0.0, -3.15, 11.4, 1.45, 1.35, 2.55, 0.25)
        d_jkt = np.maximum(d_jkt, -d_open)
        m_jkt = d_jkt <= 0.0
        ndl_j, curv_j = sdf_light_and_crease(d_jkt)
        jc = cel_ramp_4(ndl_j + 0.50 * np.clip(curv_j, -0.4, 0.3), P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.36, -0.02, -0.36)
        # Crisp dark jacket bottom hem, lapel edge & pocket shadow lines!
        m_jseam = (Z < 9.75) | ((Y < -2.3) & (np.abs(np.abs(X) - 1.55) < 0.28))
        jc = np.where(m_jseam, P["BLUE_DEEP"], jc)
        jc = np.where((Z >= 13.45) & (np.abs(X) < 2.6) & (Y < -1.2), P["BLUE_HI"], jc)
        col = np.where(m_jkt, jc, col)

        d_belt = sd_round_box(X, Y, Z, 0.0, 0.0, 8.65, 4.35, 3.25, 0.55, 0.25)
        m_belt = d_belt <= 0.0
        ndl_bl, _ = sdf_light_and_crease(d_belt)
        bc = cel_ramp_4(ndl_bl, P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], P["TAN_DEEP"], 0.36, -0.02, -0.36)
        bc = np.where((Y < -2.6) & (np.abs(X) < 1.10), np.where(Z >= 8.65, P["GOLD_HI"], P["GOLD_SH"]), bc)
        col = np.where(m_belt, bc, col)
        m_torso_mask = m_inner | m_jkt | m_belt

        if "sword" in accessories:
            m_strap = (
                m_torso_mask
                & (np.abs((Z - 11.0) - 0.80 * X) < 0.62)
                & (np.abs(Y) > 2.45)
            )
            m_strap_edge = (
                m_torso_mask
                & (np.abs(np.abs((Z - 11.0) - 0.80 * X) - 0.54) < 0.14)
                & (np.abs(Y) > 2.45)
            )
            col = np.where(m_strap, P["TAN_HI"], col)
            col = np.where(m_strap_edge, P["TAN_DEEP"], col)

            d_scab = sd_capsule(X, Y, Z, 3.6, 4.1, 14.2, -3.8, 3.9, 5.4, 0.92, 0.72)
            m_scab = d_scab <= 0.0
            ndl_sc, _ = sdf_light_and_crease(d_scab)
            scab_c = cel_ramp_4(ndl_sc, P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], P["TAN_DEEP"], 0.34, -0.04, -0.38)
            scab_c = np.where((Z < 6.5) | (Z > 13.3), P["GOLD_HI"], scab_c)
            col = np.where(m_scab, scab_c, col)
            m_torso_mask |= m_scab

            if not pose["sword_drawn"]:
                d_guard = sd_round_box(X, Y, Z, 4.1, 4.2, 14.8, 1.55, 0.55, 0.45, 0.18)
                d_grip  = sd_capsule(X, Y, Z, 4.0, 4.2, 14.9, 5.4, 4.3, 17.6, 0.52, 0.50)
                d_pom   = sd_ellipsoid(X, Y, Z, 5.5, 4.3, 17.9, 0.68, 0.68, 0.68)
                col = np.where(d_grip <= 0.0, P["BLUE_HI"], col)
                col = np.where((d_guard <= 0.0) | (d_pom <= 0.0), P["GOLD_HI"], col)
                m_torso_mask |= (d_guard <= 0.0) | (d_grip <= 0.0) | (d_pom <= 0.0)

    return col, m_torso_mask


def paint_arms_and_hands(col, X, Y, Z, pose, outfit, skin_key, accessories=(), w_sc=1.0, h_sc=1.0):
    """Sculpt articulated arms, sleeves, wristbands, rounded fists, and multi-pose Z-Sword."""
    st = _limb_style(outfit, skin_key)
    sl_hi, sl_mid, sl_sh, sl_deep = st["sleeve"]
    fa_hi, fa_mid, fa_sh, fa_deep = st["forearm"]
    hd_hi, hd_mid, hd_sh, hd_deep = st["hand"]
    wrist = st["wrist"]
    pic_arms = st.get("piccolo_arms", False)
    sl_end = st["sleeve_end_t"]

    for arm_key, side in (("r_arm", -1.0), ("l_arm", 1.0)):
        sh, el, hd = pose[arm_key]
        sx, sy, sz = sh[0] * w_sc, sh[1], sh[2] * h_sc
        ex, ey, ez = el[0] * w_sc, el[1], el[2] * h_sc
        hx, hy, hz = hd[0] * w_sc, hd[1], hd[2] * h_sc

        if "one_arm_left" in accessories and arm_key == "l_arm":
            d_stub = sd_capsule(X, Y, Z, sx, sy, sz, sx + 0.65 * w_sc, sy + 0.15, sz - 1.85, 1.38 * w_sc, 0.62 * w_sc)
            m_stub = d_stub <= 0.0
            ndl_st, _ = sdf_light_and_crease(d_stub)
            stub_c = np.where(
                Z >= sz - 0.65,
                cel_ramp_4(ndl_st, P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"]),
                cel_ramp_4(ndl_st, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
            )
            col = np.where(m_stub, stub_c, col)
            continue

        mx = sx + (ex - sx) * min(1.0, sl_end / 0.5)
        my = sy + (ey - sy) * min(1.0, sl_end / 0.5)
        mz = sz + (ez - sz) * min(1.0, sl_end / 0.5)

        if sl_end > 0.55:
            d_upper = sd_capsule(X, Y, Z, sx, sy, sz, ex, ey, ez, 1.48 * w_sc, 1.25 * w_sc)
            d_fore  = sd_capsule(X, Y, Z, ex, ey, ez, hx, hy, hz, 1.25 * w_sc, 1.12 * w_sc)
            d_arm = smin(d_upper, d_fore, 0.35)
            m_arm = d_arm <= 0.0
            ndl_a, _ = sdf_light_and_crease(d_arm)
            if outfit == "yardrat" and side > 0:
                ac = cel_ramp_4(ndl_a, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.34, -0.04, -0.40)
            else:
                ac = cel_ramp_4(ndl_a, sl_hi, sl_mid, sl_sh, sl_deep, 0.34, -0.04, -0.40)
            if wrist is not None:
                d_w = np.sqrt((X - hx) ** 2 + (Y - hy) ** 2 + (Z - hz) ** 2)
                wc = np.where(ndl_a > 0.15, wrist[0], np.where(ndl_a > -0.25, wrist[1], wrist[2]))
                ac = np.where(d_w < 2.25, wc, ac)
            col = np.where(m_arm, ac, col)
        else:
            d_fore = sd_capsule(X, Y, Z, sx, sy, sz, ex, ey, ez, 1.18 * w_sc, 1.12 * w_sc)
            d_low  = sd_capsule(X, Y, Z, ex, ey, ez, hx, hy, hz, 1.12 * w_sc, 1.05 * w_sc)
            d_bare = smin(d_fore, d_low, 0.35)
            m_bare = d_bare <= 0.0
            ndl_b, _ = sdf_light_and_crease(d_bare)
            fc = cel_ramp_4(ndl_b, fa_hi, fa_mid, fa_sh, fa_deep, 0.34, -0.04, -0.40)
            if pic_arms:
                d_mid_arm = np.sqrt((X - ex) ** 2 + (Y - ey) ** 2 + (Z - ez) ** 2)
                fc = np.where(d_mid_arm < 1.55, np.where(ndl_b > 0.0, P["RED_HI"], P["RED_SH"]), fc)
            elif wrist is not None:
                wx = ex + (hx - ex) * 0.65
                wy = ey + (hy - ey) * 0.65
                wz = ez + (hz - ez) * 0.65
                d_wr = sd_capsule(X, Y, Z, wx, wy, wz, hx, hy, hz, 1.24 * w_sc, 1.20 * w_sc)
                wc = np.where(ndl_b > 0.15, wrist[0], np.where(ndl_b > -0.25, wrist[1], wrist[2]))
                fc = np.where(d_wr <= 0.0, wc, fc)
            col = np.where(m_bare, fc, col)

            if sl_end > 0.26:
                d_sl = sd_capsule(X, Y, Z, sx, sy, sz, mx, my, mz, 1.52 * w_sc, 1.38 * w_sc)
                m_sl = d_sl <= 0.0
                ndl_sl, _ = sdf_light_and_crease(d_sl)
                if outfit == "yardrat" and side > 0:
                    sc = cel_ramp_4(ndl_sl, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.34, -0.04, -0.40)
                else:
                    sc = cel_ramp_4(ndl_sl, sl_hi, sl_mid, sl_sh, sl_deep, 0.34, -0.04, -0.40)
                # Crisp sleeve cuff shadow rim
                cuff_d = np.sqrt((X - mx) ** 2 + (Y - my) ** 2 + (Z - mz) ** 2)
                sc = np.where(cuff_d < 1.55, sl_deep, sc)
                col = np.where(m_sl, sc, col)

        # Rounded chibi fist/hand with high-contrast shading
        d_hand = sd_ellipsoid(X, Y, Z, hx, hy, hz, 1.28 * w_sc, 1.26 * w_sc, 1.28 * w_sc)
        m_hand = d_hand <= 0.0
        ndl_h, _ = sdf_light_and_crease(d_hand)
        hc = cel_ramp_4(ndl_h, hd_hi, hd_mid, hd_sh, hd_deep, 0.34, -0.04, -0.42)
        col = np.where(m_hand, hc, col)

    # Multi-pose gleaming Z-Sword in Trunks's hands!
    smode = pose.get("sword_mode")
    if smode is not None:
        if smode == "ready":
            # Vertical upright guard blade in front of chest/face
            d_grip  = sd_capsule(X, Y, Z,  0.0, -4.7, 10.6,  0.0, -4.7, 12.6, 0.56, 0.56)
            d_guard = sd_round_box(X, Y, Z, 0.0, -4.7, 12.9, 2.05, 0.58, 0.48, 0.18)
            d_blade = sd_capsule(X, Y, Z,  0.0, -4.7, 13.3,  0.0, -4.9, 25.0, 0.92, 0.24)
        elif smode == "high":
            # Raised high overhead ready to cleave!
            d_grip  = sd_capsule(X, Y, Z, -0.3, -2.9, 18.2, -0.1, -3.1, 20.4, 0.58, 0.58)
            d_guard = sd_round_box(X, Y, Z,-0.1, -3.1, 20.8, 2.10, 0.58, 0.48, 0.18)
            d_blade = sd_capsule(X, Y, Z, -0.1, -3.0, 21.2,  0.6,  2.2, 32.2, 0.98, 0.24)
        elif smode == "slash_0":
            # High diagonal cleave
            d_grip  = sd_capsule(X, Y, Z, -0.4, -5.8, 10.8,  0.5, -6.2, 12.8, 0.58, 0.58)
            d_guard = sd_round_box(X, Y, Z, 0.6, -6.3, 13.1, 2.15, 0.60, 0.50, 0.18)
            d_blade = sd_capsule(X, Y, Z,  0.8, -6.5, 13.4,  8.2, -12.6, 18.8, 0.98, 0.24)
        elif smode == "slash_1":
            # Wide sweeping horizontal power slash
            d_grip  = sd_capsule(X, Y, Z,  1.2, -5.8, 10.6,  2.8, -6.4, 10.6, 0.58, 0.58)
            d_guard = sd_round_box(X, Y, Z, 3.1, -6.5, 10.6, 0.60, 0.60, 2.15, 0.18)
            d_blade = sd_capsule(X, Y, Z,  3.5, -6.7, 10.6, 12.2, -11.4, 11.4, 0.98, 0.24)
        else:  # slash_2 follow-through
            d_grip  = sd_capsule(X, Y, Z,  0.4, -5.2, 9.8,  1.8, -6.0, 9.8, 0.58, 0.58)
            d_guard = sd_round_box(X, Y, Z, 2.1, -6.1, 9.8, 0.60, 0.60, 2.05, 0.18)
            d_blade = sd_capsule(X, Y, Z,  2.4, -6.3, 9.8, 10.6, -10.8, 8.2, 0.94, 0.24)

        col = np.where(d_grip <= 0.0, P["BLUE_HI"], col)
        col = np.where(d_guard <= 0.0, P["GOLD_HI"], col)
        m_bl = d_blade <= 0.0
        ndl_bl, _ = sdf_light_and_crease(d_blade)
        bl_c = np.where(ndl_bl > 0.20, P["SWORD_HI"], np.where(ndl_bl > -0.25, P["SWORD_MID"], P["SWORD_SH"]))
        col = np.where(m_bl, bl_c, col)

    return col
