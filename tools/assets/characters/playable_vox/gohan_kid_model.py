"""Sculpted 2x voxel generator for all Kid and Teen Gohan forms (cids 53, 55-59).

Covers the six playable forms and nine NPC/halo variants using playable_vox.palette.P.
"""
import math

import numpy as np

from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.gohan_kid_poses import POSES, SSJ2_IDLE_0, SSJ2_IDLE_1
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

FORMS = {
    "gohan_overalls",
    "gohan_gi_base",
    "gohan_armor_pad",
    "gohan_armor_base",
    "gohan_armor_ssj",
    "gohan_armor_ssj2",
}

_SCALE = 0.50

_FORM_CFG = {
    "gohan_overalls": {
        "w_sc": 0.98, "h_sc": 0.98, "outfit": "overalls",
        "hair": "mullet", "eye": "cute", "is_ssj": False,
    },
    "gohan_gi_base": {
        "w_sc": 0.99, "h_sc": 0.99, "outfit": "gi_base",
        "hair": "mullet", "eye": "determined", "is_ssj": False,
    },
    "gohan_armor_pad": {
        "w_sc": 1.00, "h_sc": 1.00, "outfit": "armor_pad",
        "hair": "mullet", "eye": "determined", "is_ssj": False,
    },
    "gohan_armor_base": {
        "w_sc": 1.00, "h_sc": 1.01, "outfit": "armor_base",
        "hair": "short", "eye": "determined", "is_ssj": False,
    },
    "gohan_armor_ssj": {
        "w_sc": 1.01, "h_sc": 1.02, "outfit": "armor_base",
        "hair": "ssj1", "eye": "ssj", "is_ssj": True,
    },
    "gohan_armor_ssj2": {
        "w_sc": 1.02, "h_sc": 1.03, "outfit": "armor_base",
        "hair": "ssj2", "eye": "ssj2", "is_ssj": True,
    },
}

_SKIN_RAMP = (P["SKIN_HI"], P["SKIN_MID"], P["SKIN_SHADE"], P["SKIN_DEEP"])
_WHITE_RAMP = (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"])
_GREEN_RAMP = (P["GREEN_HI"], P["GREEN_MID"], P["GREEN_SH"], P["GREEN_DEEP"])
_GOLD_RAMP = (P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"])
_BOOT_RAMP = (P["BOOT_HI"], P["BOOT_MID"], P["BOOT_SH"], P["BOOT_SOLE"])
_BLUE_RAMP = (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"])
# Deep royal indigo-purple gi matching GBA cid 53 (#3110ac / #200083 / #202041)
_GI_INDIGO_RAMP = (P["BLUE_MID"], P["BLUE_SH"], P["PURP_DEEP"], P["BLUE_DEEP"])
_RED_RAMP = (P["RED_HI"], P["RED_MID"], P["RED_SH"], P["RED_DEEP"])
_DARK_RAMP = (P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"])


def _shade(d, ramp, t=(0.36, -0.02, -0.38), light=None, curv_k=0.0):
    if light is None:
        ndl, curv = sdf_light_and_crease(d)
    else:
        ndl, curv = sdf_light_and_crease(d, light=light)
    sv = ndl + curv_k * np.clip(curv, -0.5, 0.3) if curv_k else ndl
    return cel_ramp_4(sv, *ramp, *t)


def _smin_spike(d_acc, X, Y, Z, p0, p1, p2, r0, r1, r2, blend, steps=8, flat_axis=None, flat_scale=1.0):
    """Evaluate sd_bezier_spike only on voxels inside the spike's tight AABB (bit-exact, ~10x faster)."""
    pad = max(r0, r1, r2) + blend + 1.2
    x0 = min(p0[0], p1[0], p2[0]) - pad
    x1 = max(p0[0], p1[0], p2[0]) + pad
    y0 = min(p0[1], p1[1], p2[1]) - pad
    y1 = max(p0[1], p1[1], p2[1]) + pad
    z0 = min(p0[2], p1[2], p2[2]) - pad
    z1 = max(p0[2], p1[2], p2[2]) + pad
    m = (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1) & (Z >= z0) & (Z <= z1)
    if not m.any():
        return d_acc
    d_s = sd_bezier_spike(
        X[m], Y[m], Z[m], p0, p1, p2, r0, r1, r2,
        steps=steps, flat_axis=flat_axis, flat_scale=flat_scale,
    )
    d_acc[m] = smin(d_acc[m], d_s, blend) if blend > 0.0 else np.minimum(d_acc[m], d_s)
    return d_acc


def _along(X, Y, Z, a, b):
    bx, by, bz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    l2 = bx * bx + by * by + bz * bz + 1e-9
    return ((X - a[0]) * bx + (Y - a[1]) * by + (Z - a[2]) * bz) / l2


def _leg_joints(pose, leg_key, w_sc, h_sc):
    hip, knee, ankle, toe_v = pose[leg_key]
    if pose["fly_mode"]:
        hx_s, kx_s, ax_s, hz_drop = 0.54, 0.68, 0.78, 0.0
    elif pose["ko_flat"]:
        hx_s, kx_s, ax_s, hz_drop = 0.62, 0.84, 0.98, 0.0
    else:
        hx_s, kx_s, ax_s, hz_drop = 0.50, 0.80, 1.12, 0.18

    kx_raw = knee[0]
    if abs(kx_raw) > 3.0:
        kx_eff = float(np.sign(kx_raw)) * (3.0 * kx_s + (abs(kx_raw) - 3.0))
    else:
        kx_eff = kx_raw * kx_s

    hx, hy, hz = hip[0] * hx_s * w_sc, hip[1], hip[2] * h_sc - hz_drop
    kx, ky, kz = kx_eff * w_sc, knee[1], knee[2] * h_sc
    ax, ay, az = ankle[0] * ax_s * w_sc, ankle[1], ankle[2] * h_sc
    grounded = (not pose["fly_mode"]) and (not pose["ko_flat"]) and (ankle[2] < 2.75)
    if grounded:
        az = ankle[2]
    tvx = toe_v[0] * (1.35 if not pose["fly_mode"] else 0.9)
    return (hx, hy, hz), (kx, ky, kz), (ax, ay, az), (tvx, toe_v[1], toe_v[2]), grounded


def _paint_legs_and_boots(col, X, Y, Z, pose, outfit, w_sc, h_sc):
    r_leg = _leg_joints(pose, "r_leg", w_sc, h_sc)
    l_leg = _leg_joints(pose, "l_leg", w_sc, h_sc)
    legs = (r_leg, l_leg)

    pelv_drop = 0.60 if not (pose["fly_mode"] or pose["ko_flat"]) else 0.15
    hz_avg = 0.5 * (r_leg[0][2] + l_leg[0][2])
    kz_avg = 0.5 * (r_leg[1][2] + l_leg[1][2])

    if outfit == "overalls":
        # Bare youthful calves below green overall shorts
        d_calves = np.full_like(X, 1e6)
        for _, knee, ank, _, _ in legs:
            d_c = sd_capsule(X, Y, Z, *knee, *ank, 1.30 * w_sc, 1.24 * w_sc)
            d_calves = np.minimum(d_calves, d_c)
        ank_c = _shade(d_calves, _SKIN_RAMP, t=(0.34, -0.05, -0.44))
        ank_c = np.where(Z > kz_avg - 0.65, P["SKIN_DEEP"], ank_c)
        col = np.where(d_calves <= 0.0, ank_c, col)

        # Joined emerald-green overall shorts
        d_pelv = sd_capsule(
            X, Y, Z,
            r_leg[0][0], r_leg[0][1], r_leg[0][2] - pelv_drop,
            l_leg[0][0], l_leg[0][1], l_leg[0][2] - pelv_drop,
            1.96 * w_sc, 1.96 * w_sc,
        )
        d_sr = sd_capsule(X, Y, Z, *r_leg[0], *r_leg[1], 2.12 * w_sc, 1.96 * w_sc)
        d_sl = sd_capsule(X, Y, Z, *l_leg[0], *l_leg[1], 2.12 * w_sc, 1.96 * w_sc)
        d_shorts = smin(smin(d_sr, d_sl, 0.46), d_pelv, 0.44)
        sc = _shade(d_shorts, _GREEN_RAMP, t=(0.34, -0.04, -0.40), curv_k=0.65)
        sc = np.where(
            (Z < kz_avg + 0.40) | ((np.abs(X) < 0.32) & (Z < hz_avg - 0.15)),
            P["GREEN_DEEP"], sc,
        )
        col = np.where(d_shorts <= 0.0, sc, col)

        # Orange-brown chunky Kid Gohan boots
        for _, _, ank, toe_v, grounded in legs:
            ax, ay, az = ank
            tx, ty, tz = ax + toe_v[0] * w_sc, ay + toe_v[1], az + toe_v[2]
            hx, hy, hz = ax - toe_v[0] * 0.35, ay - toe_v[1] * 0.45, az + toe_v[2] * 0.90
            d_foot = sd_capsule(X, Y, Z, hx, hy, hz, tx, ty, tz, 1.54 * w_sc, 1.48 * w_sc)
            d_cuff = sd_ellipsoid(X, Y, Z, ax, ay, az + 0.15, 1.58 * w_sc, 1.64 * w_sc, 1.15)
            d_boot = smin(d_foot, d_cuff, 0.38)
            if grounded:
                d_boot = np.maximum(d_boot, -Z)
            ndl_b, _ = sdf_light_and_crease(d_boot)
            bc = cel_ramp_4(ndl_b, *_BOOT_RAMP, 0.36, -0.04, -0.46)
            bc = np.where(Z > az + 0.60, P["BOOT_SH"], bc)
            if grounded:
                bc = np.where(Z < 0.80, P["BOOT_SOLE"], bc)
            else:
                bc = np.where((Z - min(tz, hz)) < -0.70, P["BOOT_SOLE"], bc)
            col = np.where(d_boot <= 0.0, bc, col)
        return col

    if outfit == "gi_base":
        # Baggy deep indigo-purple martial arts trousers (matching cid 53)
        d_pelv = sd_capsule(
            X, Y, Z,
            r_leg[0][0], r_leg[0][1], r_leg[0][2] - pelv_drop,
            l_leg[0][0], l_leg[0][1], l_leg[0][2] - pelv_drop,
            2.02 * w_sc, 2.02 * w_sc,
        )
        leg_sdfs = []
        for hip, knee, ank, _, _ in legs:
            d_th = sd_capsule(X, Y, Z, *hip, *knee, 2.14 * w_sc, 1.94 * w_sc)
            d_cf = sd_capsule(X, Y, Z, *knee, *ank, 1.90 * w_sc, 1.50 * w_sc)
            leg_sdfs.append(smin(d_th, d_cf, 0.40))
        d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.46), d_pelv, 0.46)
        lc = _shade(d_legs, _GI_INDIGO_RAMP, t=(0.32, -0.06, -0.40), curv_k=0.68)
        lc = np.where((np.abs(X) < 0.32) & (Z < hz_avg - 0.15) & (Z > kz_avg - 0.4), P["BLUE_DEEP"], lc)
        col = np.where(d_legs <= 0.0, lc, col)

        # Crisp white shin/ankle wraps (cid 53 y=26..27) + dark charcoal-gray shoes (y=28..31)
        for _, knee, ank, toe_v, grounded in legs:
            ax, ay, az = ank
            kx, ky, kz = knee
            wrap_top = (kx + (ax - kx) * 0.36, ky + (ay - ky) * 0.36, kz + (az - kz) * 0.36)
            d_wrap = sd_capsule(X, Y, Z, *wrap_top, ax, ay, az, 1.58 * w_sc, 1.48 * w_sc)
            wc = _shade(d_wrap, _WHITE_RAMP, t=(0.34, -0.06, -0.46))
            t_sh = _along(X, Y, Z, knee, ank)
            wc = np.where((t_sh > 0.32) & (t_sh < 0.42), P["WHITE_DEEP"], wc)
            col = np.where(d_wrap <= 0.0, wc, col)

            tx, ty, tz = ax + toe_v[0] * w_sc, ay + toe_v[1], az + toe_v[2]
            hx, hy, hz = ax - toe_v[0] * 0.35, ay - toe_v[1] * 0.45, az + toe_v[2] * 0.90
            d_shoe = sd_capsule(X, Y, Z, hx, hy, hz, tx, ty, tz, 1.52 * w_sc, 1.44 * w_sc)
            if grounded:
                d_shoe = np.maximum(d_shoe, -Z)
            ndl_s, _ = sdf_light_and_crease(d_shoe)
            shc = cel_ramp_4(ndl_s, *_DARK_RAMP, 0.32, -0.06, -0.44)
            if grounded:
                shc = np.where(Z < 0.78, P["DARK_DEEP"], shc)
            else:
                shc = np.where((Z - min(tz, hz)) < -0.68, P["DARK_DEEP"], shc)
            col = np.where(d_shoe <= 0.0, shc, col)
        return col

    # Saiyan armor forms (`armor_pad`, `armor_base`): royal-blue undersuit + pure white Saiyan boots
    d_pelv = sd_capsule(
        X, Y, Z,
        r_leg[0][0], r_leg[0][1], r_leg[0][2] - pelv_drop,
        l_leg[0][0], l_leg[0][1], l_leg[0][2] - pelv_drop,
        1.82 * w_sc, 1.82 * w_sc,
    )
    leg_sdfs = []
    for hip, knee, ank, _, _ in legs:
        d_th = sd_capsule(X, Y, Z, *hip, *knee, 1.88 * w_sc, 1.62 * w_sc)
        d_cf = sd_capsule(X, Y, Z, *knee, *ank, 1.58 * w_sc, 1.38 * w_sc)
        leg_sdfs.append(smin(d_th, d_cf, 0.35))
    d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.44), d_pelv, 0.44)
    lc = _shade(d_legs, _BLUE_RAMP, t=(0.34, -0.04, -0.38), curv_k=0.65)
    lc = np.where((np.abs(X) < 0.32) & (Z < hz_avg - 0.18) & (Z > kz_avg - 0.3), P["BLUE_DEEP"], lc)
    col = np.where(d_legs <= 0.0, lc, col)

    # Tall pure-white Saiyan boots with flared upper cuff & crisp dark soles (NO yellow toe tips!)
    for _, knee, ank, toe_v, grounded in legs:
        ax, ay, az = ank
        kx, ky, kz = knee
        shaft_top = (kx + (ax - kx) * 0.16, ky + (ay - ky) * 0.16, kz + (az - kz) * 0.16)
        d_shaft = sd_capsule(X, Y, Z, *shaft_top, ax, ay, az, 1.64 * w_sc, 1.54 * w_sc)
        d_cuff = sd_ellipsoid(X, Y, Z, *shaft_top, 1.75 * w_sc, 1.75 * w_sc, 0.62)

        tx, ty, tz = ax + toe_v[0] * w_sc, ay + toe_v[1], az + toe_v[2]
        hx, hy, hz = ax - toe_v[0] * 0.32, ay - toe_v[1] * 0.42, az + toe_v[2] * 0.90
        d_foot = sd_capsule(X, Y, Z, hx, hy, hz, tx, ty, tz, 1.52 * w_sc, 1.44 * w_sc)
        d_boot = smin(smin(d_shaft, d_cuff, 0.25), d_foot, 0.38)
        if grounded:
            d_boot = np.maximum(d_boot, -Z)

        ndl_b, _ = sdf_light_and_crease(d_boot)
        bc = cel_ramp_4(ndl_b, *_WHITE_RAMP, 0.34, -0.06, -0.48)
        t_sh = _along(X, Y, Z, knee, ank)
        bc = np.where((t_sh < 0.24) & (d_cuff <= 0.24), P["WHITE_DEEP"], bc)
        if grounded:
            bc = np.where(Z < 0.78, P["DARK_DEEP"], bc)
        else:
            bc = np.where((Z - min(tz, hz)) < -0.70, P["DARK_DEEP"], bc)
        col = np.where(d_boot <= 0.0, bc, col)

    return col


def _paint_torso_and_outfit(col, Tx, Ty, Tz, pose, outfit, w_sc, h_sc):
    X0 = Tx / w_sc
    Y0 = Ty / (0.5 + 0.5 * w_sc)
    Z = Tz / h_sc

    taper = 1.0 - 0.13 * np.exp(-((Z - 8.95) / 2.20) ** 2)
    X = X0 / taper
    Y = Y0 / (taper * 0.88)
    ax = np.abs(X)

    # =========================================================================
    # 1. KID GOHAN OVERALLLS (white collared shirt + green bib/straps + gold buttons)
    # =========================================================================
    if outfit == "overalls":
        d_shirt = sd_round_box(X, Y, Z, 0.0, 0.0, 10.65, 4.10, 3.00, 3.35, 1.15)
        # Cute folded white shirt collar framing the neck
        d_col_l = sd_ellipsoid(X, Y, Z, -1.65, -1.35, 13.75, 1.35, 1.45, 0.65)
        d_col_r = sd_ellipsoid(X, Y, Z,  1.65, -1.35, 13.75, 1.35, 1.45, 0.65)
        d_shirt_all = smin(d_shirt, np.minimum(d_col_l, d_col_r), 0.25)
        m_shirt = d_shirt_all <= 0.0
        shc = _shade(d_shirt_all, _WHITE_RAMP, t=(0.34, -0.06, -0.44))
        shc = np.where((Y < -2.2) & (ax < 1.10) & (Z > 12.6) & (Z < 13.8), P["WHITE_DEEP"], shc)
        col = np.where(m_shirt, shc, col)

        # Emerald-green overalls lower body + chest bib + twin shoulder straps
        d_ov_lo = sd_round_box(X, Y, Z, 0.0, 0.0, 8.75, 4.28, 3.20, 2.25, 0.82)
        d_bib = sd_round_box(X, Y, Z, 0.0, -2.55, 11.45, 2.72, 0.95, 1.55, 0.35)
        d_bib_b = sd_round_box(X, Y, Z, 0.0, 2.50, 11.10, 2.85, 0.90, 1.35, 0.35)
        d_st_l = sd_round_box(X, Y, Z, -2.10, 0.0, 13.20, 0.72, 3.15, 0.95, 0.26)
        d_st_r = sd_round_box(X, Y, Z,  2.10, 0.0, 13.20, 0.72, 3.15, 0.95, 0.26)
        d_ov = smin(smin(d_ov_lo, np.minimum(d_bib, d_bib_b), 0.28), np.minimum(d_st_l, d_st_r), 0.22)
        m_ov = d_ov <= 0.0
        oc = _shade(d_ov, _GREEN_RAMP, t=(0.34, -0.04, -0.40), curv_k=0.50)
        # Subtle bib pocket seam & waist hem crease
        m_seam = (Y < -2.65) & (ax < 2.25) & ((np.abs(Z - 10.15) < 0.20) | (np.abs(Z - 8.45) < 0.18))
        oc = np.where(m_seam | (Z < 6.75), P["GREEN_DEEP"], oc)
        col = np.where(m_ov, oc, col)

        # Twin bright gold overall buttons cleanly perched on the chest bib straps!
        d_btn = np.minimum(
            sd_ellipsoid(X, Y, Z, -2.05, -3.30, 11.85, 0.68, 0.45, 0.68),
            sd_ellipsoid(X, Y, Z,  2.05, -3.30, 11.85, 0.68, 0.45, 0.68),
        )
        m_btn = d_btn <= 0.0
        col = np.where(m_btn, _shade(d_btn, _GOLD_RAMP, t=(0.24, -0.10, -0.48)), col)
        return col, m_shirt | m_ov | m_btn

    # =========================================================================
    # 2. KID GOHAN PICCOLO-STYLE GI (cid 53: white upper collar band + deep
    #    indigo-purple gi + crimson waist sash & dynamic sash tails!)
    # =========================================================================
    if outfit == "gi_base":
        # Deep indigo-purple gi torso
        d_gi = sd_round_box(X, Y, Z, 0.0, 0.0, 9.90, 4.34, 3.22, 3.80, 1.12)
        # Clean V-neck chest opening
        d_vneck = sd_ellipsoid(X, Y, Z, 0.0, -3.15, 13.45, 1.75, 1.45, 1.95)
        d_gi = np.maximum(d_gi, -d_vneck)
        m_gi = d_gi <= 0.0
        gc = _shade(d_gi, _GI_INDIGO_RAMP, t=(0.32, -0.06, -0.40), curv_k=0.55)
        # White Namekian upper-shoulder/collar band matching cid 53 y=18..20 S/N/W!
        ndl_g, _ = sdf_light_and_crease(d_gi)
        wc = cel_ramp_4(ndl_g + np.where(Y > 1.8, 0.25, 0.0), *_WHITE_RAMP, 0.30, -0.08, -0.46)
        v_dip = np.where(Y < -1.5, 0.55 * np.clip(1.0 - ax / 2.6, 0.0, 1.0), 0.0)
        m_wband = (Z >= 12.05 - v_dip) & (Z <= 13.85)
        gc = np.where(m_wband, wc, gc)
        # Crisp dark border separating white shoulder/collar band from deep indigo gi
        gc = np.where(np.abs(Z - (12.02 - v_dip)) < 0.22, P["WHITE_DEEP"], gc)
        # Subtle gi lapel fold & lower tunic hem crease
        m_lapel = (Y < -2.25) & (Z >= 9.05) & (Z <= 11.65) & (np.abs(X - (Z - 10.2) * 0.55) < 0.28)
        gc = np.where(m_lapel | (Z < 6.50), P["BLUE_DEEP"], gc)
        col = np.where(m_gi, gc, col)

        # Bright crimson-red waist sash + knot & short dynamic trailing ends
        trail = pose["sash_trail"]
        d_sash = sd_round_box(X, Y, Z, 0.0, 0.0, 8.85, 4.50, 3.44, 0.84, 0.35)
        d_knot = sd_ellipsoid(X, Y, Z, 2.25, -3.28, 8.80, 0.90, 0.70, 0.82)
        t_back = 1.10 * trail
        t_lift = 0.70 * trail
        d_tail_a = sd_bezier_spike(
            X, Y, Z,
            (2.35, -3.10, 8.50),
            (2.70 + 0.30 * trail, -3.05 + 0.85 * t_back, 7.05 + 0.45 * t_lift),
            (3.00 + 0.50 * trail, -2.85 + 1.85 * t_back, 5.85 + 1.10 * t_lift),
            0.54, 0.42, 0.24, steps=6,
        )
        d_tail_b = sd_bezier_spike(
            X, Y, Z,
            (1.75, -3.15, 8.45),
            (1.90 + 0.22 * trail, -3.15 + 0.72 * t_back, 7.25 + 0.38 * t_lift),
            (2.10 + 0.40 * trail, -3.00 + 1.55 * t_back, 6.20 + 0.90 * t_lift),
            0.48, 0.38, 0.22, steps=6,
        )
        d_obi = smin(smin(d_sash, d_knot, 0.26), np.minimum(d_tail_a, d_tail_b), 0.20)
        m_sash = d_obi <= 0.0
        rc = _shade(d_obi, _RED_RAMP, t=(0.34, -0.02, -0.38))
        rc = np.where((d_sash <= 0.0) & ((Z < 8.20) | (Z > 9.48)), P["RED_DEEP"], rc)
        col = np.where(m_sash, rc, col)
        return col, m_gi | m_sash

    # =========================================================================
    # 3. SAIYAN BATTLE ARMOR (`armor_pad` WITH flared white/gold pauldrons, or
    #    `armor_base` Bulma Cell-Saga armor WITHOUT shoulder pads)
    # =========================================================================
    d_suit = sd_round_box(X, Y, Z, 0.0, 0.0, 9.70, 4.02, 2.94, 4.00, 1.30)
    d_collar = sd_capsule(X, Y, Z, 0.0, 0.0, 12.75, 0.0, -0.05, 14.30, 2.18, 1.92)
    d_suit_all = smin(d_suit, d_collar, 0.42)
    m_suit = d_suit_all <= 0.0
    sc = _shade(d_suit_all, _BLUE_RAMP, t=(0.34, -0.04, -0.38))
    sc = np.where((Z > 13.70) & (d_collar <= 0.10), P["BLUE_DEEP"], sc)
    col = np.where(m_suit, sc, col)

    # White chest/back armor plate
    d_plate = sd_round_box(X, Y, Z, 0.0, 0.0, 11.10, 4.22, 3.16, 2.50, 0.80)
    d_pec = np.minimum(
        sd_ellipsoid(X, Y, Z, -1.65, -2.48, 12.10, 1.78, 0.90, 1.00),
        sd_ellipsoid(X, Y, Z,  1.65, -2.48, 12.10, 1.78, 0.90, 1.00),
    )
    d_plate = smin(d_plate, d_pec, 0.32)
    d_arm_cut = np.minimum(
        sd_ellipsoid(X, Y, Z, -4.50, 0.0, 12.50, 1.32, 2.20, 1.50),
        sd_ellipsoid(X, Y, Z,  4.50, 0.0, 12.50, 1.32, 2.20, 1.50),
    )
    d_plate = np.maximum(d_plate, -d_arm_cut)

    m_plate = d_plate <= 0.0
    ndl_p, curv_p = sdf_light_and_crease(d_plate)
    back_lift = np.where(Y > 1.8, 0.34, 0.0)
    pc = cel_ramp_4(
        ndl_p + back_lift + 0.45 * np.clip(curv_p, -0.45, 0.25),
        *_WHITE_RAMP, 0.28, -0.10, -0.48,
    )
    m_trim = (Z < 8.85) | (Z > 13.42) | ((ax < 0.24) & (Y < -2.35) & (Z > 11.1) & (Z < 13.1))
    pc = np.where(m_trim, P["WHITE_DEEP"], pc)

    # Gold ribbed abdominal panel (front tapered + twin rear angled gold plates)
    rib_hw = 2.55 - 0.55 * np.clip((11.10 - Z) / 2.05, 0.0, 1.0)
    m_front_ribs = (Y < -2.20) & (Z >= 9.05) & (Z <= 11.15) & (ax <= rib_hw)
    m_back_ribs = (Y > 2.10) & (Z >= 9.35) & (Z <= 11.60) & (ax >= 0.40) & (ax <= 3.25)
    m_side_rib = (ax > 3.15) & (Z >= 9.35) & (Z <= 10.70) & (np.abs(Y) <= 2.30)
    m_gold_ribs = m_front_ribs | m_back_ribs | m_side_rib
    gc_r = cel_ramp_4(ndl_p + back_lift, *_GOLD_RAMP, 0.22, -0.14, -0.50)
    pc = np.where(m_gold_ribs, gc_r, pc)
    m_groove = m_gold_ribs & (
        (np.abs(Z - 10.10) < 0.24) | (np.abs(Z - 9.08) < 0.18) | (np.abs(Z - 11.14) < 0.18)
    )
    pc = np.where(m_groove, P["GOLD_DEEP"], pc)
    pc = np.where((Y > 2.15) & (ax < 0.42) & (Z >= 9.25) & (Z <= 11.80), P["WHITE_DEEP"], pc)
    col = np.where(m_plate, pc, col)

    # Gold shoulder straps hugging smoothly over both shoulders
    d_straps = np.minimum(
        sd_round_box(X, Y, Z, -2.35, 0.0, 13.68, 0.88, 2.95, 0.50, 0.24),
        sd_round_box(X, Y, Z,  2.35, 0.0, 13.68, 0.88, 2.95, 0.50, 0.24),
    )
    d_clasps = np.minimum(
        sd_round_box(ax, Y, Z, 2.35, -2.80, 13.05, 0.84, 0.52, 0.70, 0.22),
        sd_round_box(ax, Y, Z, 2.35,  2.80, 13.05, 0.84, 0.52, 0.70, 0.22),
    )
    d_strap_all = smin(d_straps, d_clasps, 0.20)
    m_str = d_strap_all <= 0.0
    st_c = _shade(d_strap_all, _GOLD_RAMP, t=(0.28, -0.08, -0.44))
    st_c = np.where(m_str & (np.abs(Z - 12.42) < 0.20) & (np.abs(Y) > 2.35), P["GOLD_DEEP"], st_c)
    col = np.where(m_str, st_c, col)

    m_pad = np.zeros(X.shape, dtype=bool)
    if outfit == "armor_pad":
        # Prominent flared Saiyan shoulder pauldrons matching cid 55 y=17..18!
        # Sculpted thick white armor plates with curved gold upper bevel hugging shoulders!
        d_pad = np.full_like(X, 1e6)
        d_pad = _smin_spike(
            d_pad, X, Y, Z,
            (-3.15, 0.0, 13.30), (-4.90, 0.0, 13.35), (-6.35, 0.0, 13.95),
            1.78, 1.52, 0.72, blend=0.0, steps=8, flat_axis=(0.0, 0.0, 1.0), flat_scale=1.22,
        )
        d_pad = _smin_spike(
            d_pad, X, Y, Z,
            ( 3.15, 0.0, 13.30), ( 4.90, 0.0, 13.35), ( 6.35, 0.0, 13.95),
            1.78, 1.52, 0.72, blend=0.0, steps=8, flat_axis=(0.0, 0.0, 1.0), flat_scale=1.22,
        )
        d_pad = np.maximum(d_pad, np.abs(Y) - 2.75)
        m_pad = d_pad <= 0.0
        ndl_pd, _ = sdf_light_and_crease(d_pad)
        pdc = cel_ramp_4(ndl_pd + np.where(Y > 1.2, 0.25, 0.0), *_WHITE_RAMP, 0.28, -0.08, -0.46)
        # Iconic gold upper surface & front/back bevel trim on the Saiyan shoulder pads!
        g_pd = cel_ramp_4(ndl_pd + np.where(Y > 1.2, 0.25, 0.0), *_GOLD_RAMP, 0.24, -0.10, -0.46)
        gold_z = 13.52 + 0.12 * np.clip(ax - 3.2, 0.0, 3.2)
        m_gold_top = Z >= gold_z
        pdc = np.where(m_gold_top, g_pd, pdc)
        pdc = np.where(np.abs(Z - gold_z) < 0.22, P["GOLD_DEEP"], pdc)
        col = np.where(m_pad, pdc, col)

    return col, m_suit | m_plate | m_str | m_pad


def _paint_arms_and_hands(col, X, Y, Z, pose, outfit, w_sc, h_sc):
    for arm_key, hand_key, side in (("r_arm", "r_hand", -1.0), ("l_arm", "l_hand", 1.0)):
        sh, el, hd = pose[arm_key]
        s = (sh[0] * w_sc, sh[1], sh[2] * h_sc)
        e = (el[0] * w_sc, el[1], el[2] * h_sc)
        h = (hd[0] * w_sc, hd[1], hd[2] * h_sc)

        d_up = sd_capsule(X, Y, Z, *s, *e, 1.38 * w_sc, 1.18 * w_sc)
        d_lo = sd_capsule(X, Y, Z, *e, *h, 1.18 * w_sc, 1.08 * w_sc)
        d_arm = smin(d_up, d_lo, 0.32)
        t_up = _along(X, Y, Z, s, e)
        t_lo = _along(X, Y, Z, e, h)

        if outfit in ("armor_pad", "armor_base"):
            # Royal-blue undersuit arm + flared white Saiyan gauntlet
            col = np.where(d_arm <= 0.0, _shade(d_arm, _BLUE_RAMP, t=(0.34, -0.04, -0.38)), col)
            cuff_p = (e[0] + (h[0] - e[0]) * 0.26, e[1] + (h[1] - e[1]) * 0.26, e[2] + (h[2] - e[2]) * 0.26)
            d_g = sd_capsule(X, Y, Z, *cuff_p, *h, 1.36 * w_sc, 1.18 * w_sc)
            d_ring = sd_ellipsoid(X, Y, Z, *cuff_p, 1.44 * w_sc, 1.44 * w_sc, 0.68)
            d_gaunt = smin(d_g, d_ring, 0.20)
            m_gaunt = (d_gaunt <= 0.0) & (t_lo >= 0.14)
            gc = _shade(d_gaunt, _WHITE_RAMP, t=(0.34, -0.06, -0.46))
            gc = np.where((t_lo < 0.28) & (d_ring <= 0.22), P["WHITE_DEEP"], gc)
            col = np.where(m_gaunt, gc, col)
            hand_ramp = _WHITE_RAMP
        elif outfit == "overalls":
            # Bare kid arm + crisp white short shirt sleeve on upper arm
            col = np.where(d_arm <= 0.0, _shade(d_arm, _SKIN_RAMP, t=(0.34, -0.04, -0.40)), col)
            sl_end = (s[0] + (e[0] - s[0]) * 0.56, s[1] + (e[1] - s[1]) * 0.56, s[2] + (e[2] - s[2]) * 0.56)
            d_slv = sd_capsule(X, Y, Z, *s, *sl_end, 1.54 * w_sc, 1.42 * w_sc)
            m_slv = (d_slv <= 0.0) & (t_up <= 0.64)
            slc = _shade(d_slv, _WHITE_RAMP, t=(0.34, -0.06, -0.44))
            slc = np.where((t_up > 0.50) & (t_up <= 0.64), P["WHITE_DEEP"], slc)
            col = np.where(m_slv, slc, col)
            hand_ramp = _SKIN_RAMP
        else:
            # `gi_base`: bare kid arm + short white/indigo gi shoulder sleeve + bright crimson wristband!
            col = np.where(d_arm <= 0.0, _shade(d_arm, _SKIN_RAMP, t=(0.34, -0.04, -0.40)), col)
            sl_end = (s[0] + (e[0] - s[0]) * 0.36, s[1] + (e[1] - s[1]) * 0.36, s[2] + (e[2] - s[2]) * 0.36)
            d_slv = sd_capsule(X, Y, Z, *s, *sl_end, 1.54 * w_sc, 1.38 * w_sc)
            m_slv = (d_slv <= 0.0) & (t_up <= 0.42)
            col = np.where(m_slv, _shade(d_slv, _GI_INDIGO_RAMP, t=(0.32, -0.06, -0.40)), col)

            w0 = (e[0] + (h[0] - e[0]) * 0.48, e[1] + (h[1] - e[1]) * 0.48, e[2] + (h[2] - e[2]) * 0.48)
            w1 = (e[0] + (h[0] - e[0]) * 0.90, e[1] + (h[1] - e[1]) * 0.90, e[2] + (h[2] - e[2]) * 0.90)
            d_wb = sd_capsule(X, Y, Z, *w0, *w1, 1.28 * w_sc, 1.24 * w_sc)
            wc = _shade(d_wb, _RED_RAMP, t=(0.32, -0.04, -0.38))
            wc = np.where((t_lo < 0.54) | (t_lo > 0.86), P["RED_DEEP"], wc)
            col = np.where(d_wb <= 0.0, wc, col)
            hand_ramp = _SKIN_RAMP

        # Sculpted hand (clenched fist or open splayed firing palm)
        if pose[hand_key] == "palm":
            d_palm = sd_ellipsoid(X, Y, Z, *h, 1.32 * w_sc, 0.85 * w_sc, 1.44 * w_sc)
            d_thumb = sd_ellipsoid(X, Y, Z, h[0] - side * 1.00, h[1] - 0.15, h[2] + 0.50, 0.55, 0.52, 0.68)
            d_hand = smin(d_palm, d_thumb, 0.20)
        else:
            d_fist = sd_round_box(X, Y, Z, *h, 1.22 * w_sc, 1.24 * w_sc, 1.22 * w_sc, 0.74)
            d_thumb = sd_ellipsoid(X, Y, Z, h[0] - side * 0.72, h[1] - 0.62, h[2] + 0.32, 0.58, 0.55, 0.65)
            d_hand = smin(d_fist, d_thumb, 0.20)
        col = np.where(d_hand <= 0.0, _shade(d_hand, hand_ramp, t=(0.34, -0.06, -0.44)), col)

    return col


def _paint_head_and_face(col, Hx, Hy, Hz, eye_style, is_ssj, expr):
    """Sculpt youthful Kid / Teen Gohan chibi head, peachy skin, and temple-wrapped expressions."""
    s_hi, s_mid, s_sh, s_deep = _SKIN_RAMP
    s_ear = P["SKIN_EAR"]

    # Slightly rounder cheeks for Kid Gohan, subtly sharper chin for Teen Gohan SSJ/SSJ2
    chin_w = 3.90 if eye_style == "cute" else (3.60 if is_ssj else 3.78)
    d_skull = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.12, 20.35, 5.45, 5.15, 5.20)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.75, 17.35, 5.32, 5.02, 2.82)
    d_chin = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.28, 15.58, chin_w, 3.78, 1.42)
    d_head = smin(smin(d_skull, d_cheeks, 0.88), d_chin, 0.68)

    d_nose = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.62, 17.15, 0.65, 0.66, 0.54)
    d_head = smin(d_head, d_nose, 0.30)

    d_ear_l = sd_ellipsoid(Hx, Hy, Hz, -5.68, 0.25, 17.55, 1.12, 1.30, 1.68)
    d_ear_r = sd_ellipsoid(Hx, Hy, Hz,  5.68, 0.25, 17.55, 1.12, 1.30, 1.68)
    d_ears = np.minimum(d_ear_l, d_ear_r)
    d_all = smin(d_head, d_ears, 0.22)
    m_head = d_all <= 0.0

    ndl_h, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    hc = cel_ramp_4(ndl_h, s_hi, s_mid, s_sh, s_deep, t_hi=0.50, t_mid=0.06, t_sh=-0.30)
    # Bright clean front cheek/eye plane + subtle brow cast shadow & jaw shading
    hc = np.where((Hy < -3.95) & (Hz >= 16.2) & (Hz <= 20.4) & (Hx < 2.6) & (Hx > -4.2), s_hi, hc)
    hc = np.where((Hy < -3.6) & (Hz >= 20.2) & (Hz <= 21.5) & (np.abs(Hx) < 4.5), s_sh, hc)
    hc = np.where((Hz < 15.62) & (Hy > -4.6), s_sh, hc)
    hc = np.where((Hz < 15.02) & (Hy > -3.4), s_deep, hc)
    hc = np.where((Hy < -5.1) & (np.abs(Hx) < 0.70) & (Hz >= 16.4) & (Hz <= 16.82), s_sh, hc)

    m_ear_z = (np.abs(Hx) > 5.12) & (d_ears <= 0.15)
    hc = np.where(m_ear_z, s_ear, hc)
    hc = np.where(m_ear_z & (Hy < 0.1) & (np.abs(Hz - 17.5) < 0.82) & (np.abs(Hx) < 6.2), s_deep, hc)
    hc = np.where(m_ear_z & (Hz > 18.15) & (Hy < 0.4), s_mid, hc)

    # Subtle rosy cheek blush for cute Kid Gohan in overalls
    if eye_style == "cute":
        m_blush = (Hy < -4.1) & (np.abs(np.abs(Hx) - 3.30) < 0.80) & (np.abs(Hz - 16.28) < 0.46)
        hc = np.where(m_blush, P["BLUSH"], hc)

    # Angular temple-wrapping coordinate u so eyes, emerald irises & blinks survive 90 deg profiles!
    ax = np.abs(Hx)
    ang = np.arctan2(ax, np.maximum(0.4, -(Hy + 0.45)))
    u = ang * 5.25
    m_face = m_head & (Hy < -2.00) & (u < 4.55)
    m_front = m_head & (Hy < -3.80)

    # Mouth
    if expr in ("shout", "hurt"):
        m_mouth = m_front & ((Hx / 1.42) ** 2 + ((Hz - 15.65) / 0.85) ** 2 <= 1.0)
        hc = np.where(m_mouth, P["SHOUT_IN"], hc)
        hc = np.where(m_mouth & (Hz >= 16.02), P["EYE_WHITE"], hc)
    elif expr == "cheer":
        m_mouth = m_front & ((Hx / 1.48) ** 2 + ((Hz - 15.72) / 0.72) ** 2 <= 1.0) & (Hz <= 16.10)
        hc = np.where(m_mouth, P["SHOUT_IN"], hc)
        hc = np.where(m_mouth & (Hz >= 15.88), P["EYE_WHITE"], hc)
    elif expr == "ko":
        hc = np.where(m_front & (ax <= 0.92) & (np.abs(Hz - 15.65) < 0.28), P["BLINK_LASH"], hc)
    elif eye_style in ("ssj", "ssj2") or expr == "fierce":
        hc = np.where(m_front & (ax <= 1.20) & (np.abs(Hz - 15.70) < 0.28), P["MOUTH"], hc)
    else:
        smile_z = 15.68 + 0.14 * Hx * Hx
        hc = np.where(m_front & (ax <= 1.15) & (np.abs(Hz - smile_z) < 0.30), P["MOUTH"], hc)

    # Eyes & brows (wrapped cleanly around temples!)
    brow_hi = P["SSJ_SH"] if is_ssj else P["EYE_BROW"]
    brow_lo = P["SSJ_DEEP"] if is_ssj else P["EYE_BROW"]

    fierce = (eye_style in ("ssj", "ssj2")) or (expr in ("fierce", "shout"))
    if eye_style == "ssj2":
        brow_z = 19.05 + 0.42 * (u - 1.15)
    elif fierce:
        brow_z = 19.25 + 0.34 * (u - 1.35)
    elif eye_style == "cute":
        brow_z = 19.80 - 0.08 * (u - 2.15) ** 2
    else:
        brow_z = 19.55 + 0.12 * (u - 1.85)

    m_brow = m_face & (u >= 0.78) & (u <= 3.95) & (Hz >= brow_z - 0.42) & (Hz <= brow_z + 0.36)

    if expr == "blink":
        lid_z = 17.45 + (0.14 * (u - 2.15) if fierce else 0.10 * (u - 2.15) ** 2)
        m_lid = m_face & (u >= 1.00) & (u <= 3.65) & (np.abs(Hz - lid_z) < 0.28)
        hc = np.where(m_lid, P["BLINK_LASH"], hc)
        hc = np.where(m_brow, np.where(Hz > brow_z + 0.02, brow_hi, brow_lo), hc)
    elif expr in ("hurt", "ko"):
        w_top = 18.02 + 0.44 * (u - 1.30)
        w_bot = 18.02 - 0.44 * (u - 1.30)
        m_w = m_face & (u >= 1.00) & (u <= 3.65) & ((np.abs(Hz - w_top) < 0.34) | (np.abs(Hz - w_bot) < 0.34))
        hc = np.where(m_w, brow_lo, hc)
        hc = np.where(m_brow, brow_lo, hc)
    else:
        eye_rz = 1.62 if eye_style == "cute" else (1.30 if fierce else 1.50)
        eye_cz = 18.12 if not fierce else 17.92
        m_eye = (
            m_face
            & (((u - 2.30) / 1.42) ** 2 + ((Hz - eye_cz) / eye_rz) ** 2 <= 1.05)
            & (Hz < brow_z - 0.12)
            & (Hz > 16.70)
        )
        hc = np.where(m_eye, P["EYE_WHITE"], hc)
        hc = np.where(m_eye & (Hz < 17.12), P["EYE_WHITE_S"], hc)

        if is_ssj:
            m_iris = m_eye & (((u - 2.02) / 0.95) ** 2 + ((Hz - 17.90) / 1.18) ** 2 <= 1.0)
            m_core = m_eye & (((u - 1.96) / 0.42) ** 2 + ((Hz - 17.90) / 0.65) ** 2 <= 1.0)
            hc = np.where(m_iris, P["EYE_SSJ"], hc)
            hc = np.where(m_iris & (Hz > 18.40), P["EYE_SSJ_DEEP"], hc)
            hc = np.where(m_core, P["EYE_PUPIL"], hc)
        else:
            pup_rx = 0.86 if eye_style == "cute" else 0.80
            pup_rz = 1.28 if eye_style == "cute" else 1.20
            m_pupil = m_eye & (((u - 1.95) / pup_rx) ** 2 + ((Hz - 18.02) / pup_rz) ** 2 <= 1.0)
            hc = np.where(m_pupil, P["EYE_PUPIL"], hc)
            if not fierce:
                m_spark = m_pupil & (u >= 2.02) & (u <= 2.55) & (Hz >= 18.55) & (Hz <= 19.08)
                hc = np.where(m_spark, P["EYE_SPARK"], hc)

        hc = np.where(m_brow, np.where(Hz > brow_z + 0.04, brow_hi, brow_lo), hc)

    col = np.where(m_head, hc, col)
    return col, m_head, d_ears


def _bend_spike(p0, p1, p2, hair_wind):
    pitch, flutter = hair_wind
    if pitch == 0.0 and flutter == 0.0:
        return p0, p1, p2
    # Sweep crown & rear spikes smoothly backward along +Y during flight/sprint
    w_k = max(0.0, (p2[2] - 20.5) / 11.5)
    drift = (0.75 * flutter, 1.85 * pitch, -0.55 * pitch + 0.22 * flutter)
    bp1 = tuple(a + 0.38 * w_k * v for a, v in zip(p1, drift, strict=True))
    bp2 = tuple(a + w_k * v for a, v in zip(p2, drift, strict=True))
    return p0, bp1, bp2


def _paint_hair(col, Hx, Hy, Hz, hair_style, is_ssj, m_head, d_ears, m_torso, Ty, hair_wind):
    """Sculpt all 4 distinct Kid/Teen Gohan hairstyles: mullet, short, SSJ1, SSJ2."""
    d_face_open = sd_ellipsoid(Hx, Hy, Hz, 0.0, -3.15, 17.50, 6.75, 4.45, 3.55)
    d_ear_open = np.minimum(
        sd_ellipsoid(Hx, Hy, Hz, -5.80, -0.10, 17.45, 2.10, 2.30, 2.10),
        sd_ellipsoid(Hx, Hy, Hz,  5.80, -0.10, 17.45, 2.10, 2.30, 2.10),
    )

    if hair_style in ("mullet", "short"):
        # Full tousled Kid / Post-Time-Chamber Teen Gohan spiky dome
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.80, 22.55, 6.28, 5.90, 5.25)
        d_crown = sd_ellipsoid(Hx, Hy, Hz, 0.0, 1.05, 25.10, 5.15, 4.95, 2.95)
        d_dome = smin(d_dome, d_crown, 0.85)
        d_v_notch = sd_ellipsoid(Hx, Hy, Hz, 0.20, -5.20, 21.45, 2.25, 2.55, 2.65)
        d_cap = np.maximum(np.maximum(np.maximum(d_dome, -d_face_open), -d_v_notch), -d_ear_open)

        spikes = [
            # Full rounded-tousled crown peaks (no bunny-ear V-dip!) matching cid 57/53/55/56 S & N
            (( 0.0,  0.5, 25.8), ( 0.4,  0.9, 28.4), ( 0.8,  1.2, 30.3), 2.55, 1.55, 0.34),
            (( 1.5,  0.6, 25.8), ( 3.0,  1.1, 28.4), ( 4.4,  1.5, 30.4), 2.18, 1.24, 0.28),
            ((-1.5,  0.8, 25.8), (-3.1,  1.5, 28.1), (-4.7,  2.0, 29.6), 2.12, 1.22, 0.28),
            ((-3.2,  2.1, 24.8), (-5.2,  2.9, 26.2), (-7.0,  3.2, 27.0), 2.02, 1.18, 0.28),
            (( 0.3,  2.5, 25.8), ( 0.5,  4.7, 27.8), ( 0.7,  6.4, 29.2), 2.35, 1.32, 0.30),
            (( 2.3,  2.5, 24.9), ( 3.6,  4.2, 26.3), ( 4.6,  5.2, 27.2), 1.95, 1.12, 0.28),
            # 3 crisp parted forehead bangs (eye-clear at 0 deg and 45 deg!)
            ((-1.5, -3.2, 24.3), (-3.0, -4.8, 22.8), (-4.0, -4.9, 20.6), 1.48, 0.98, 0.26),
            (( 1.8, -3.2, 24.3), ( 3.2, -4.7, 22.8), ( 4.1, -4.8, 20.6), 1.48, 0.98, 0.26),
            (( 0.1, -3.0, 25.2), ( 0.2, -4.9, 23.6), ( 0.1, -5.2, 21.3), 1.25, 0.78, 0.22),
            ((-2.3, -2.0, 25.2), (-3.5, -4.6, 25.0), (-4.0, -6.4, 24.0), 1.65, 1.02, 0.26),
            (( 2.3, -2.0, 25.2), ( 3.5, -4.6, 25.0), ( 4.0, -6.4, 24.0), 1.65, 1.02, 0.26),
            # Side spiky locks & temple sideburns
            ((-4.4,  0.2, 23.3), (-6.3,  0.3, 22.9), (-7.7,  0.4, 21.9), 1.98, 1.22, 0.28),
            (( 4.4,  0.2, 23.3), ( 6.3,  0.3, 22.9), ( 7.7,  0.4, 21.9), 1.98, 1.22, 0.28),
            ((-4.8,  0.8, 21.0), (-6.4,  0.8, 20.2), (-7.4,  0.7, 19.1), 1.72, 1.06, 0.26),
            (( 4.8,  0.8, 21.0), ( 6.4,  0.8, 20.2), ( 7.4,  0.7, 19.1), 1.72, 1.06, 0.26),
            ((-4.8, -1.4, 20.3), (-5.1, -1.5, 18.8), (-4.8, -1.3, 17.5), 1.02, 0.70, 0.24),
            (( 4.8, -1.4, 20.3), ( 5.1, -1.5, 18.8), ( 4.8, -1.3, 17.5), 1.02, 0.70, 0.24),
            (( 0.0,  3.5, 22.3), ( 0.0,  5.3, 21.5), ( 0.0,  6.3, 20.1), 2.35, 1.55, 0.55),
        ]
        d_hair = d_cap.copy()
        for p0, p1, p2, r0, r1, r2 in spikes:
            bp0, bp1, bp2 = _bend_spike(p0, p1, p2, hair_wind)
            d_hair = _smin_spike(d_hair, Hx, Hy, Hz, bp0, bp1, bp2, r0, r1, r2, blend=0.46, steps=9)

        if hair_style == "mullet":
            # Iconic Kid Gohan long spiky mullet tail streaming down his back (N & W/E!)
            pitch, flutter = hair_wind
            wy = 3.2 * pitch
            wz = 3.6 * pitch
            wx = 1.2 * flutter
            d_mm = np.full_like(Hx, 1e6)
            d_mm = _smin_spike(
                d_mm, Hx, Hy, Hz,
                (0.0, 3.85, 18.8),
                (0.4 * wx, 4.95 + 0.5 * wy, 14.0 + 0.5 * wz),
                (wx, 4.45 + wy, 8.8 + wz),
                1.78, 1.22, 0.30, blend=0.0, steps=10,
            )
            d_mm = _smin_spike(
                d_mm, Hx, Hy, Hz,
                (0.0, 4.15, 17.2),
                (0.3 * wx, 6.45 + 0.5 * wy, 15.8 + 0.4 * wz),
                (0.8 * wx, 7.65 + 0.9 * wy, 14.1 + 0.7 * wz),
                1.48, 0.96, 0.28, blend=0.35, steps=8,
            )
            d_mm = _smin_spike(
                d_mm, Hx, Hy, Hz,
                ( 1.75, 3.65, 18.8),
                ( 2.35 + 0.3 * wx, 4.45 + 0.4 * wy, 15.0 + 0.4 * wz),
                ( 2.55 + 0.7 * wx, 4.25 + 0.8 * wy, 11.1 + 0.8 * wz),
                1.32, 0.88, 0.26, blend=0.0, steps=9,
            )
            d_mm = _smin_spike(
                d_mm, Hx, Hy, Hz,
                (-1.75, 3.65, 18.8),
                (-2.35 + 0.3 * wx, 4.45 + 0.4 * wy, 15.2 + 0.4 * wz),
                (-2.60 + 0.7 * wx, 4.25 + 0.8 * wy, 11.4 + 0.8 * wz),
                1.32, 0.88, 0.26, blend=0.0, steps=9,
            )
            d_hair = smin(d_hair, d_mm, 0.28)
        else:
            # Post-Time-Chamber clean short tapered nape (NO mullet!)
            for p0, p1, p2, r0, r1, r2 in (
                (( 0.0, 3.7, 19.0), ( 0.0, 5.2, 17.3), ( 0.0, 5.8, 15.5), 1.75, 1.12, 0.30),
                (( 2.0, 3.5, 19.0), ( 2.8, 4.7, 17.5), ( 3.2, 5.1, 15.9), 1.42, 0.92, 0.26),
                ((-2.0, 3.5, 19.0), (-2.8, 4.7, 17.5), (-3.2, 5.1, 15.9), 1.42, 0.92, 0.26),
            ):
                d_hair = _smin_spike(d_hair, Hx, Hy, Hz, p0, p1, p2, r0, r1, r2, blend=0.30, steps=8)

    elif hair_style == "ssj1":
        # =====================================================================
        # SUPER SAIYAN 1 TEEN GOHAN (cid 59: golden asymmetric sweep leaning +X!)
        # =====================================================================
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.25, 0.80, 22.85, 6.45, 5.95, 5.15)
        d_v_notch = sd_ellipsoid(Hx, Hy, Hz, 0.10, -5.20, 21.45, 2.30, 2.55, 2.55)
        d_cap = np.maximum(np.maximum(np.maximum(d_dome, -d_face_open), -d_v_notch), -d_ear_open)
        spikes = [
            # Tall blazing crown spikes sweeping slightly toward Gohan's left (+X, viewer's right in S!)
            (( 0.4,  0.7, 26.0), ( 1.8,  1.3, 30.1), ( 3.2,  1.9, 33.4), 2.50, 1.48, 0.28),
            ((-1.8,  0.6, 25.6), (-3.2,  1.1, 29.2), (-4.4,  1.6, 32.0), 2.25, 1.36, 0.28),
            (( 2.6,  0.6, 25.4), ( 5.0,  1.1, 28.6), ( 7.2,  1.6, 31.0), 2.28, 1.38, 0.28),
            # Mid-side flared golden spikes
            ((-4.0,  0.7, 23.6), (-6.6,  1.1, 25.2), (-8.3,  1.5, 26.2), 2.15, 1.28, 0.28),
            (( 4.2,  0.7, 23.6), ( 7.0,  1.1, 25.6), ( 9.0,  1.5, 26.8), 2.20, 1.32, 0.28),
            ((-4.7,  0.4, 21.2), (-6.7,  0.6, 21.0), (-7.9,  0.7, 20.0), 1.90, 1.12, 0.26),
            (( 4.7,  0.4, 21.2), ( 6.9,  0.6, 21.2), ( 8.3,  0.7, 20.4), 1.95, 1.15, 0.26),
            # Rear blazing golden flame spikes (rich profile & back silhouette!)
            (( 0.3,  2.8, 25.4), ( 0.8,  5.6, 28.2), ( 1.4,  7.6, 30.2), 2.50, 1.46, 0.28),
            ((-2.5,  3.0, 24.4), (-4.2,  5.3, 26.4), (-5.5,  6.7, 27.6), 2.15, 1.25, 0.26),
            (( 2.7,  3.0, 24.4), ( 4.7,  5.3, 26.6), ( 6.2,  6.8, 28.0), 2.20, 1.28, 0.26),
            (( 0.0,  3.8, 21.8), ( 0.2,  6.2, 21.4), ( 0.4,  7.7, 20.0), 2.38, 1.42, 0.30),
            ((-2.5,  3.5, 20.2), (-4.0,  5.4, 19.6), (-5.1,  6.3, 18.2), 1.92, 1.14, 0.26),
            (( 2.5,  3.5, 20.2), ( 4.0,  5.4, 19.6), ( 5.1,  6.3, 18.2), 1.92, 1.14, 0.26),
            (( 0.0,  3.8, 18.8), ( 0.0,  5.4, 17.6), ( 0.0,  6.0, 16.0), 1.95, 1.20, 0.32),
            # 3 crisp golden forehead bangs + sideburns
            ((-1.6, -3.2, 24.6), (-3.0, -4.8, 23.0), (-3.9, -5.0, 20.6), 1.50, 0.96, 0.24),
            (( 1.6, -3.2, 24.6), ( 3.1, -4.8, 23.0), ( 4.0, -5.0, 20.6), 1.50, 0.96, 0.24),
            (( 0.1, -3.0, 25.4), ( 0.2, -5.0, 23.8), ( 0.1, -5.4, 21.2), 1.30, 0.82, 0.22),
            ((-4.8, -1.4, 20.4), (-5.1, -1.5, 18.8), (-4.8, -1.3, 17.4), 1.02, 0.70, 0.24),
            (( 4.8, -1.4, 20.4), ( 5.1, -1.5, 18.8), ( 4.8, -1.3, 17.4), 1.02, 0.70, 0.24),
        ]
        d_hair = d_cap.copy()
        for p0, p1, p2, r0, r1, r2 in spikes:
            bp0, bp1, bp2 = _bend_spike(p0, p1, p2, hair_wind)
            d_hair = _smin_spike(d_hair, Hx, Hy, Hz, bp0, bp1, bp2, r0, r1, r2, blend=0.36, steps=9)

    else:
        # =====================================================================
        # SUPER SAIYAN 2 TEEN GOHAN (cid 58: tall radial blazing starburst
        # crown + ICONIC SINGLE SHARP CENTRAL FOREHEAD BANG LOCK!)
        # =====================================================================
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.85, 23.10, 6.45, 5.90, 5.20)
        # Wide open forehead notch so the single central sharp bang lock stands out unmistakably!
        d_v_notch = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.20, 21.65, 3.05, 2.65, 2.55)
        d_cap = np.maximum(np.maximum(np.maximum(d_dome, -d_face_open), -d_v_notch), -d_ear_open)
        spikes = [
            # Tall blazing radial starburst crown fanning straight up & slightly outward!
            (( 0.0,  0.5, 26.4), ( 0.0,  0.9, 31.2), ( 0.0,  1.3, 35.0), 2.55, 1.48, 0.26),
            ((-2.1,  0.4, 26.0), (-3.8,  0.8, 30.4), (-5.3,  1.3, 34.0), 2.30, 1.36, 0.26),
            (( 2.1,  0.4, 26.0), ( 3.8,  0.8, 30.4), ( 5.3,  1.3, 34.0), 2.30, 1.36, 0.26),
            ((-4.0,  0.5, 24.6), (-6.6,  0.9, 28.2), (-8.7,  1.3, 31.0), 2.18, 1.28, 0.26),
            (( 4.0,  0.5, 24.6), ( 6.6,  0.9, 28.2), ( 8.7,  1.3, 31.0), 2.18, 1.28, 0.26),
            ((-4.8,  0.6, 22.2), (-7.4,  0.8, 24.6), (-9.1,  1.0, 26.4), 1.98, 1.16, 0.26),
            (( 4.8,  0.6, 22.2), ( 7.4,  0.8, 24.6), ( 9.1,  1.0, 26.4), 1.98, 1.16, 0.26),
            # Front-outer swept-up temple flares framing the open forehead
            ((-3.2, -2.0, 25.2), (-4.8, -3.6, 27.0), (-5.8, -4.4, 29.0), 1.75, 1.05, 0.24),
            (( 3.2, -2.0, 25.2), ( 4.8, -3.6, 27.0), ( 5.8, -4.4, 29.0), 1.75, 1.05, 0.24),
            # Rear blazing radial crown spikes (dense electric golden fan at 180 deg & 90 deg!)
            (( 0.0,  2.6, 26.0), ( 0.0,  5.3, 29.9), ( 0.0,  7.3, 33.0), 2.65, 1.54, 0.28),
            ((-2.5,  2.8, 25.0), (-4.5,  5.1, 28.4), (-6.1,  6.7, 31.2), 2.35, 1.36, 0.26),
            (( 2.5,  2.8, 25.0), ( 4.5,  5.1, 28.4), ( 6.1,  6.7, 31.2), 2.35, 1.36, 0.26),
            (( 0.0,  3.5, 23.6), ( 0.0,  6.2, 26.2), ( 0.0,  8.0, 27.6), 2.45, 1.44, 0.28),
            (( 0.0,  3.7, 22.0), ( 0.0,  6.2, 22.8), ( 0.0,  7.9, 22.8), 2.38, 1.38, 0.28),
            ((-2.7,  3.5, 21.2), (-4.4,  5.6, 21.8), (-5.7,  6.8, 21.8), 1.98, 1.16, 0.26),
            (( 2.7,  3.5, 21.2), ( 4.4,  5.6, 21.8), ( 5.7,  6.8, 21.8), 1.98, 1.16, 0.26),
            (( 0.0,  3.7, 19.0), ( 0.0,  5.4, 18.2), ( 0.0,  6.1, 16.6), 2.00, 1.22, 0.30),
            # ICONIC SINGLE SHARP CENTRAL FOREHEAD BANG LOCK dropping right between his eyes!
            (( 0.15, -3.1, 25.2), ( 0.20, -5.2, 22.8), ( 0.05, -5.5, 19.3), 1.35, 0.84, 0.24),
            # Crisp sideburns framing ears
            ((-4.8, -1.4, 20.4), (-5.1, -1.5, 18.8), (-4.8, -1.3, 17.5), 1.00, 0.68, 0.24),
            (( 4.8, -1.4, 20.4), ( 5.1, -1.5, 18.8), ( 4.8, -1.3, 17.5), 1.00, 0.68, 0.24),
        ]
        d_hair = d_cap.copy()
        for p0, p1, p2, r0, r1, r2 in spikes:
            bp0, bp1, bp2 = _bend_spike(p0, p1, p2, hair_wind)
            d_hair = _smin_spike(d_hair, Hx, Hy, Hz, bp0, bp1, bp2, r0, r1, r2, blend=0.30, steps=9)

    m_ear_prot = (d_ears <= 0.10) & (Hy < 0.95) & (Hz < 19.2)
    # Allow SSJ2's central single bang lock to reach cleanly down to Z=19.3 on the forehead!
    face_z_cut = 19.2 if hair_style == "ssj2" else 20.3
    m_hair = (d_hair <= 0.0) & ~m_ear_prot & ~(m_head & (Hy < -2.30) & (Hz < face_z_cut))
    m_hair = m_hair & ~(m_torso & (Ty < 2.8))

    # High-contrast anime cel shading
    ndl, curv = sdf_light_and_crease(d_hair)
    shade_v = ndl + 1.08 * np.clip(curv, -0.62, 0.35)

    if is_ssj:
        # Blazing vibrant electric SSJ1 / SSJ2 gold matching cid 59 & cid 58:
        # electric gold (`SSJ_BASE`) body, incandescent white-gold crown highlights (`SSJ_HI`),
        # rich amber spike valleys (`SSJ_SH`), and warm bronze roots (`SSJ_DEEP`)!
        core_r = np.sqrt((Hx / 4.2) ** 2 + ((Hy - 1.6) / 5.4) ** 2 + ((Hz - 25.5) / 5.5) ** 2)
        back_lift = np.where((Hy > 1.2) & (Hz >= 20.0), 0.45 * np.clip(1.10 - np.abs(Hx) / 5.2, 0.0, 1.0), 0.0)
        glow_boost = 0.35 * np.clip(1.15 - core_r, 0.0, 1.0) + back_lift + np.clip((Hz - 24.5) / 10.5, -0.30, 0.26)
        sv = shade_v + glow_boost
        hc = cel_ramp_4(sv, P["SSJ_HI"], P["SSJ_BASE"], P["SSJ_SH"], P["SSJ_DEEP"], t_hi=1.08, t_mid=0.05, t_sh=-0.42)
        hc = np.where((Hz < 17.5) | ((Hz < 21.0) & (Hy < -3.6) & (np.abs(Hx) > 1.2)), P["SSJ_DEEP"], hc)
        # Keep SSJ2's single central forehead bang lock vivid electric gold / warm amber tip for crisp readability
        if hair_style == "ssj2":
            m_lock = (Hy < -3.8) & (np.abs(Hx) < 1.25) & (Hz < 23.2)
            hc = np.where(m_lock, np.where(Hz < 20.6, P["SSJ_SH"], P["SSJ_BASE"]), hc)
        # Punchy white-gold inner sheen on rear crown matching GBA North
        m_back_core = (Hy > 2.2) & (Hz >= 22.8) & (Hz <= 28.0) & (np.abs(Hx) < 2.6) & (curv > -0.08)
        hc = np.where(m_back_core, P["SSJ_HI_B"], hc)
    else:
        # Rich jet-black Kid/Teen Gohan hair with cohesive crown sheen (zero pinpoint dots!)
        hc = np.full(Hx.shape, P["HAIR_BASE"], dtype=np.uint8)
        m_dark = (shade_v < -0.24) | ((Hz < 15.8) & (Hy < 3.6)) | ((Hz < 20.4) & (Hy < -3.7))
        hc = np.where(m_dark, P["HAIR_DEEP"], hc)
        m_ridge = (Hz >= 22.8) & (curv > 0.06) & (ndl > 0.36)
        hc = np.where(m_ridge, P["HAIR_MID"], hc)
        m_gloss = (Hz >= 24.0) & (Hz <= 28.4) & (curv > 0.14) & (ndl > 0.62) & (Hy < 1.6)
        hc = np.where(m_gloss, P["HAIR_HI"], hc)
        m_back_ridge = (Hy > 2.6) & (Hz >= 22.5) & (Hz <= 28.5) & (curv > 0.12) & (np.abs(Hx) < 3.6)
        hc = np.where(m_back_ridge, P["HAIR_MID"], hc)

    return np.where(m_hair, hc, col)


def _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, is_ssj, w_sc, h_sc):
    # 1. Kinetic 3D strike crescent arc (punch, kick, aerial dive-kick)
    if pose["slash_arc"] is not None:
        p0, p1, p2, r0, r1, r2, cmode = pose["slash_arc"]
        sp0 = (p0[0] * w_sc, p0[1], p0[2] * h_sc)
        sp1 = (p1[0] * w_sc, p1[1], p1[2] * h_sc)
        sp2 = (p2[0] * w_sc, p2[1], p2[2] * h_sc)
        d_arc = _smin_spike(np.full_like(X, 1e6), X, Y, Z, sp0, sp1, sp2, r0, r1, r2, blend=0.0, steps=12)
        m_arc = (d_arc <= 0.0) & (col == 0)
        outer_c = P["KI_CYAN"] if cmode == "cyan" else (P["ARC_GOLD"] if cmode == "gold" else P["ARC_MID"])
        col = np.where(m_arc, np.where(d_arc <= -0.22, P["ARC_HI"], outer_c), col)

    # 2. Compact glowing Ki spark (ki_blast, masenko_charge)
    if pose["ki_spark"] is not None and pose["ki_spark"][3] > 0.0:
        kx, ky, kz, kr = pose["ki_spark"]
        kx *= w_sc
        kz *= h_sc
        d_ki = np.sqrt((X - kx) ** 2 + (Y - ky) ** 2 + (Z - kz) ** 2)
        m_ki = d_ki <= kr
        ki_outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        col = np.where(m_ki, np.where(d_ki <= kr * 0.56, P["KI_CORE"], ki_outer), col)

    # 3. Intentional small white impact / effort marks around crown (hurt, exert)
    if pose["marks"]:
        d_m1 = sd_capsule(Hx, Hy, Hz, 6.2, -0.5, 29.2, 8.0, -0.5, 31.2, 0.56, 0.40)
        d_m2 = sd_capsule(Hx, Hy, Hz, 7.1, -0.5, 26.6, 8.9, -0.5, 27.4, 0.52, 0.38)
        d_marks = np.minimum(d_m1, d_m2)
        if pose["marks"] >= 2:
            d_m3 = sd_capsule(Hx, Hy, Hz, -6.3, -0.5, 29.0, -8.1, -0.5, 30.8, 0.54, 0.40)
            d_marks = np.minimum(d_marks, d_m3)
        col = np.where((d_marks <= 0.0) & (col == 0), P["ARC_HI"], col)

    # 4. Ground-anchored flared Ki transformation aura wisps (transform_1..3)
    if pose["aura_wisps"]:
        aura_outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        wisps = [
            ((-3.5 * w_sc, 0.2, 1.0), (-7.4 * w_sc, 0.8,  8.4 * h_sc), (-6.6 * w_sc, 1.2, 18.0 * h_sc), 1.60, 1.00, 0.36),
            (( 3.5 * w_sc, 0.2, 1.0), ( 7.4 * w_sc, 0.8,  8.8 * h_sc), ( 6.6 * w_sc, 1.2, 18.6 * h_sc), 1.60, 1.00, 0.36),
            ((-2.7 * w_sc, 1.5, 2.2), (-5.0 * w_sc, 3.8, 12.0 * h_sc), (-3.6 * w_sc, 4.4, 21.4 * h_sc), 1.42, 0.86, 0.34),
            (( 2.7 * w_sc, 1.5, 2.2), ( 5.0 * w_sc, 3.8, 12.0 * h_sc), ( 3.6 * w_sc, 4.4, 21.4 * h_sc), 1.42, 0.86, 0.34),
            (( 0.0,        2.6, 5.2), ( 0.2 * w_sc, 5.4, 14.2 * h_sc), ( 0.0,        5.4, 23.2 * h_sc), 1.40, 0.80, 0.34),
        ]
        d_aura = np.full_like(X, 1e6)
        for fp0, fp1, fp2, r0, r1, r2 in wisps:
            d_aura = _smin_spike(d_aura, X, Y, Z, fp0, fp1, fp2, r0, r1, r2, blend=0.0, steps=9)
        m_aura = (d_aura <= 0.0) & (col == 0)
        col = np.where(m_aura, np.where(d_aura <= -0.34, P["KI_CORE"], aura_outer), col)

    return col


def _prune_specks(col, min_size=4):
    """Remove tiny unintended 1..3 voxel disconnected specks while keeping intentional marks/sparks."""
    left = set(zip(*(p.tolist() for p in np.nonzero(col)), strict=True))
    out = col.copy()
    while left:
        seed = left.pop()
        comp = [seed]
        q = [seed]
        while q:
            z, y, x = q.pop()
            for nb in (
                (z, y, x - 1), (z, y, x + 1),
                (z, y - 1, x), (z, y + 1, x),
                (z - 1, y, x), (z + 1, y, x),
            ):
                if nb in left:
                    left.remove(nb)
                    comp.append(nb)
                    q.append(nb)
        if len(comp) < min_size:
            for z, y, x in comp:
                out[z, y, x] = 0
    return out


def _crop_symmetric(col):
    """Crop empty margins symmetrically around X/Y center with >=1 empty voxel on top & all sides."""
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
    """Build 2x sculpted voxel grid col[z, y, x] (uint8) for a Kid/Teen Gohan form & pose."""
    if form_name not in FORMS:
        raise ValueError(f"Unknown Kid/Teen Gohan form: {form_name!r} (expected one of {sorted(FORMS)})")
    if pose_name not in POSES:
        raise ValueError(f"Unknown Kid/Teen Gohan pose: {pose_name!r}")

    cfg = _FORM_CFG[form_name]
    w_sc = cfg["w_sc"]
    h_sc = cfg["h_sc"]
    outfit = cfg["outfit"]
    hair_style = cfg["hair"]
    eye_style = cfg["eye"]
    is_ssj = cfg["is_ssj"]

    # SSJ2 Teen Gohan has a distinct powered-up combat-ready idle stance (cid 58 anim 0)!
    if form_name == "gohan_armor_ssj2" and pose_name == "idle_0":
        pose = SSJ2_IDLE_0
    elif form_name == "gohan_armor_ssj2" and pose_name == "idle_1":
        pose = SSJ2_IDLE_1
    else:
        pose = POSES[pose_name]

    gx, gy, gz = pose["grid_pad"]
    extra_x = 12 if (hair_style == "ssj2" or outfit == "armor_pad") else 10
    extra_y = 14 if hair_style == "mullet" else 12
    extra_z = 12 if hair_style == "ssj2" else (10 if is_ssj else 6)
    sx = int(gx + extra_x)
    sy = int(gy + extra_y)
    sz = int(gz + (extra_z if not pose["ko_flat"] else 4))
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
    Hx, Hy, Hz = _inv_transform(X, Y, Z, head_pivot_w, pose["head_rot"], (0.0, 0.0, 14.4))

    # 2. Legs & Boots
    col = _paint_legs_and_boots(col, X, Y, Z, pose, outfit, w_sc, h_sc)

    # 3. Torso & Outfit
    col, m_torso = _paint_torso_and_outfit(col, Tx, Ty, Tz, pose, outfit, w_sc, h_sc)

    # 4. Arms, Sleeves, Wristbands / Gauntlets & Hands
    col = _paint_arms_and_hands(col, X, Y, Z, pose, outfit, w_sc, h_sc)

    # 5. Neck (deep under-chin anchor)
    d_neck = sd_capsule(Tx, Ty, Tz, 0.0, 0.0, 13.0 * h_sc, 0.0, -0.1, 15.2 * h_sc, 1.66 * w_sc, 1.56 * w_sc)
    col = np.where((d_neck <= 0.0) & ~m_torso, P["SKIN_DEEP"], col)

    # 6. Head, Face, Ears & Temple-Wrapped Expressions
    col, m_head, d_ears = _paint_head_and_face(col, Hx, Hy, Hz, eye_style, is_ssj, pose["expr"])

    # 7. Signature Sculpted Hair (Mullet / Short / SSJ1 / SSJ2 + Dynamic Wind)
    col = _paint_hair(col, Hx, Hy, Hz, hair_style, is_ssj, m_head, d_ears, m_torso, Ty, pose["hair_wind"])

    # 8. Kinetic Strike Arcs, Tight Palm Ki, Effort Marks & Power-Up Aura Wisps
    col = _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, is_ssj, w_sc, h_sc)

    return _crop_symmetric(col)
