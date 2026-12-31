#!/usr/bin/env python3
"""Sculpted 2x voxel generator for Piccolo (piccolo_cape, piccolo_nocape, and NPC poses)."""
import math
import numpy as np

from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.palette import P
from playable_vox.piccolo_poses import NOCAPE_POSE_OVERRIDES, POSES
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

FORMS = {"piccolo_cape", "piccolo_nocape"}

_VOX = 0.50
_TORSO_PIVOT_Z = 12.2
_NECK_LOCAL_Z = 16.8
_HEAD_LOCAL_Z = 16.8

_RAMP_PIC = (P["PIC_HI"], P["PIC_MID"], P["PIC_SH"], P["PIC_DEEP"])
_RAMP_PURP = (P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"])
_RAMP_BLUE = (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"])
_RAMP_WHITE = (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"])
_RAMP_RED = (P["RED_HI"], P["RED_MID"], P["RED_SH"], P["RED_DEEP"])
_RAMP_BOOT = (P["BOOT_HI"], P["BOOT_MID"], P["BOOT_SH"], P["BOOT_SOLE"])
_RAMP_CROWN = (P["LAV_BASE"], P["LAV_SH"], P["PURP_MID"], P["LAV_DEEP"])


def _shade(d, ramp4, t=(0.36, -0.02, -0.38), light=None, curv_k=0.0):
    if light is None:
        ndl, curv = sdf_light_and_crease(d)
    else:
        ndl, curv = sdf_light_and_crease(d, light=light)
    sv = ndl + curv_k * np.clip(curv, -0.5, 0.35) if curv_k else ndl
    return cel_ramp_4(sv, *ramp4, *t)


def _along(X, Y, Z, a, b):
    bx, by, bz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    l2 = bx * bx + by * by + bz * bz + 1e-9
    return ((X - a[0]) * bx + (Y - a[1]) * by + (Z - a[2]) * bz) / l2


def _world_of_torso(p_local, torso_pivot_w, t_rot):
    rel = (p_local[0], p_local[1], p_local[2] - _TORSO_PIVOT_Z)
    rot = _fwd_rotate(rel, t_rot)
    return (torso_pivot_w[0] + rot[0], torso_pivot_w[1] + rot[1], torso_pivot_w[2] + rot[2])


def _paint_legs_and_shoes(col, X, Y, Z, pose):
    """Sculpt baggy purple Namekian gi trousers and curled-toe brown shoes."""
    if pose["lotus_legs"]:
        # Cross-legged levitating lotus meditation pose (a14 f1..f4)!
        d_pelvis = sd_ellipsoid(X, Y, Z, 0.0, 0.25, 8.20, 4.15, 2.95, 2.05)
        d_th_r = sd_capsule(X, Y, Z, -1.8, 0.1, 8.2, -5.0, -1.5, 6.7, 2.15, 1.85)
        d_th_l = sd_capsule(X, Y, Z, 1.8, 0.1, 8.2, 5.0, -1.5, 6.7, 2.15, 1.85)
        d_sh_r = sd_capsule(X, Y, Z, -5.0, -1.5, 6.7, 1.6, -2.6, 5.9, 1.75, 1.45)
        d_sh_l = sd_capsule(X, Y, Z, 5.0, -1.5, 6.7, -1.6, -2.4, 5.3, 1.75, 1.45)
        d_legs = smin(smin(d_pelvis, np.minimum(d_th_r, d_th_l), 0.50), np.minimum(d_sh_r, d_sh_l), 0.40)
        m_legs = d_legs <= 0.0
        leg_c = _shade(d_legs, _RAMP_PURP, t=(0.38, -0.02, -0.36), curv_k=0.65)
        leg_c = np.where((np.abs(Z - 6.2) < 0.35) & (Y < -1.8), P["PURP_DEEP"], leg_c)
        col = np.where(m_legs, leg_c, col)

        d_shoe_r = sd_ellipsoid(X, Y, Z, 2.25, -2.75, 5.75, 1.70, 1.45, 1.20)
        d_shoe_l = sd_ellipsoid(X, Y, Z, -2.25, -2.55, 5.15, 1.70, 1.45, 1.20)
        d_shoes = np.minimum(d_shoe_r, d_shoe_l)
        col = np.where(d_shoes <= 0.0, _shade(d_shoes, _RAMP_BOOT, t=(0.40, -0.05, -0.45)), col)
        return col

    fly, ko = pose["fly_mode"], pose["ko_flat"]
    legs_data = []
    for key in ("r_leg", "l_leg"):
        hip, knee, ank, toe_v = pose[key]
        grounded = (not fly) and (not ko) and (ank[2] < 2.65)
        legs_data.append((hip, knee, ank, toe_v, grounded))

    r_hip, r_knee, r_ank, _, _ = legs_data[0]
    l_hip, l_knee, l_ank, _, _ = legs_data[1]
    pelv_drop = 0.15 if (fly or ko) else 0.55
    d_pelvis = sd_capsule(
        X, Y, Z,
        r_hip[0], r_hip[1], r_hip[2] - pelv_drop,
        l_hip[0], l_hip[1], l_hip[2] - pelv_drop,
        2.25, 2.25,
    )

    leg_sdfs = []
    for hip, knee, ank, _, _ in legs_data:
        # Baggy martial arts trousers flaring slightly at knee and tapering cleanly into boot cuff
        d_th = sd_capsule(X, Y, Z, *hip, *knee, 2.35, 2.25)
        d_cf = sd_capsule(X, Y, Z, *knee, *ank, 2.25, 1.78)
        leg_sdfs.append(smin(d_th, d_cf, 0.45))

    d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.45), d_pelvis, 0.45)
    m_legs = d_legs <= 0.0
    leg_c = _shade(d_legs, _RAMP_PURP, t=(0.36, -0.02, -0.36), curv_k=0.70)
    # Crisp inner trouser crease & knee cloth fold
    hz_avg = 0.5 * (r_hip[2] + l_hip[2])
    kz_avg = 0.5 * (r_knee[2] + l_knee[2])
    if not (fly or ko):
        leg_c = np.where((np.abs(X) < 0.36) & (Z < hz_avg - 0.10) & (Z > kz_avg - 0.50), P["PURP_DEEP"], leg_c)
        leg_c = np.where((np.abs(Z - kz_avg) < 0.30) & (Y < -1.4), P["PURP_SH"], leg_c)
    col = np.where(m_legs, leg_c, col)

    # Pointed brown Namekian shoes (slightly upturned toe tip!)
    for _, _, ank, toe_v, grounded in legs_data:
        ax, ay, az = ank
        tx, ty, tz = ax + toe_v[0], ay + toe_v[1], az + toe_v[2]
        hx, hy, hz = ax - toe_v[0] * 0.38, ay - toe_v[1] * 0.45, az + toe_v[2] * 0.85
        # Pointed slightly curled toe tip
        tip_x = tx + toe_v[0] * 0.36
        tip_y = ty + toe_v[1] * 0.36
        tip_z = tz + (0.38 if grounded else toe_v[2] * 0.20)
        d_foot = sd_capsule(X, Y, Z, hx, hy, hz, tx, ty, tz, 1.62, 1.48)
        d_tip = sd_capsule(X, Y, Z, tx, ty, tz, tip_x, tip_y, tip_z, 1.38, 0.78)
        d_cuff = sd_ellipsoid(X, Y, Z, ax, ay, az + 0.15, 1.72, 1.75, 1.10)
        d_boot = smin(smin(d_foot, d_tip, 0.35), d_cuff, 0.38)
        if grounded:
            d_boot = np.maximum(d_boot, -Z)
        m_boot = d_boot <= 0.0
        bc = _shade(d_boot, _RAMP_BOOT, t=(0.40, -0.04, -0.46))
        bc = np.where(Z > az + 0.65, P["BOOT_SH"], bc)
        if grounded:
            bc = np.where(Z < 0.72, P["BOOT_SOLE"], bc)
        else:
            bc = np.where((Z - min(tz, hz)) < -0.65, P["BOOT_SOLE"], bc)
        col = np.where(m_boot, bc, col)
    return col


def _paint_torso_and_cape(col, Tx, Ty, Tz, has_cape, pose):
    """Sculpt deep purple gi, bright royal blue sash, green V-neck, and weighted white cape."""
    # Athletic waist taper (broad Namekian shoulders, trim waist)
    taper = 1.0 - 0.14 * np.exp(-((Tz - 10.9) / 2.4) ** 2)
    X = Tx / taper
    Y = Ty / (taper * 0.90)
    Z = Tz

    # 1. Green Namekian inner chest behind deep V-neck!
    d_chest_skin = sd_round_box(X, Y, Z, 0.0, -0.55, 14.8, 3.35, 2.75, 2.35, 1.05)
    m_chest_skin = d_chest_skin <= 0.0
    skin_c = _shade(d_chest_skin, _RAMP_PIC, t=(0.40, 0.0, -0.36))
    if pose["beam_glow"]:
        skin_c = np.where(Y < -1.8, P["PIC_HI"], skin_c)
    col = np.where(m_chest_skin, skin_c, col)

    # 2. Deep purple Namekian gi tunic with sharp deep V-neck!
    d_gi = sd_round_box(X, Y, Z, 0.0, 0.0, 12.6, 4.55, 3.35, 4.25, 1.25)
    # Sharp V-neck notch exposing green chest down to Z ≈ 12.7
    v_width = np.clip((Z - 12.35) * 0.56, 0.0, 2.75)
    m_vcut = (Y < -1.1) & (Z >= 12.45) & (np.abs(Tx) <= v_width)
    m_gi = (d_gi <= 0.0) & ~m_vcut
    gi_c = _shade(d_gi, _RAMP_PURP, t=(0.36, -0.02, -0.36), curv_k=0.55)
    # Crisp dark gi lapel edge & lower hem shadow
    m_lapel = (Y < -2.1) & (Z >= 12.4) & (np.abs(np.abs(Tx) - v_width) < 0.42)
    gi_c = np.where(m_lapel | (Z < 8.85), P["PURP_DEEP"], gi_c)
    if pose["beam_glow"]:
        gi_c = np.where((Y < -2.4) & (Tx < 1.5), P["PURP_HI"], gi_c)
    col = np.where(m_gi, gi_c, col)

    # 3. ROYAL BLUE WAIST SASH (exact match to GBA cid 103 & 104!)
    d_sash = sd_round_box(X, Y, Z, 0.0, 0.0, 10.85, 4.70, 3.55, 1.05, 0.42)
    # Subtle side knot fold on left hip (+X) matching 2D sprite
    d_knot = sd_capsule(X, Y, Z, 3.45, -1.95, 10.65, 3.75, -2.05, 8.95, 0.72, 0.55)
    d_sash_all = smin(d_sash, d_knot, 0.25)
    m_sash = d_sash_all <= 0.0
    sash_c = _shade(d_sash_all, _RAMP_BLUE, t=(0.34, -0.04, -0.38))
    sash_c = np.where((Z < 9.95) | (Z > 11.75), P["BLUE_DEEP"], sash_c)
    col = np.where(m_sash, sash_c, col)

    m_torso = m_chest_skin | m_gi | m_sash

    # 4. WEIGHTED WHITE SHOULDER MANTLE & FLOWING PLEATED CAPE
    show_cape = has_cape or pose["force_cape"]
    mode = pose["cape_mode"]
    if show_cape:
        billow = pose["cape_billow"]
        wave = pose["cape_wave"]
        swirl = pose["cape_swirl"]
        fly = pose["fly_mode"]
        ko = pose["ko_flat"]

        if mode == "envelope":
            # Dramatic swirling cape engulfing front/side of body during cape-off/cape-on!
            sx_dir = -1.0 if swirl < 0 else 1.0
            d_env1 = sd_ellipsoid(Tx, Ty, Tz, sx_dir * 0.8, -1.1, 12.2, 6.9, 5.2, 5.8)
            d_env2 = sd_capsule(Tx, Ty, Tz, -sx_dir * 4.2, 2.2, 16.2, sx_dir * 6.2, -3.4, 9.6, 3.4, 2.4)
            d_env = smin(d_env1, d_env2, 0.85)
            d_env = np.maximum(d_env, 6.2 - Tz)
            m_env = d_env <= 0.0
            env_c = _shade(d_env, _RAMP_WHITE, t=(0.38, -0.04, -0.40), curv_k=0.70)
            fold = np.sin((Tx * 0.55 + Tz * 0.45) * 1.1)
            env_c = np.where(fold < -0.58, P["WHITE_SH"], env_c)
            col = np.where(m_env, env_c, col)
            m_torso |= m_env
            return col, m_torso

        # Shoulder mantle yoke + flared pointed weighted shoulder wings + high neck collar
        d_yoke = sd_round_box(Tx, Ty, Tz, 0.0, 0.25, 15.65, 5.85, 3.70, 1.55, 0.85)
        d_collar = sd_capsule(Tx, Ty, Tz, -3.2, 1.65, 16.95, 3.2, 1.65, 16.95, 1.55, 1.55)
        wing_back = 0.40 + 0.55 * billow
        wing_lift = 0.25 * billow
        d_wing_r = sd_capsule(
            Tx, Ty, Tz, -3.6, 0.20, 16.15, -6.55, wing_back, 14.45 + wing_lift, 1.80, 1.05,
        )
        d_wing_l = sd_capsule(
            Tx, Ty, Tz, 3.6, 0.20, 16.15, 6.55, wing_back, 14.45 + wing_lift, 1.80, 1.05,
        )
        d_mantle = smin(smin(d_yoke, d_collar, 0.55), np.minimum(d_wing_r, d_wing_l), 0.50)
        # Clean front chest V-opening exposing green chin, purple chest & blue sash
        d_front_v = sd_ellipsoid(Tx, Ty, Tz, 0.0, -3.55, 14.55, 2.55, 1.85, 2.25)
        d_mantle = np.maximum(d_mantle, -d_front_v)

        # Flowing back cape surface (smooth 3D curved sheet with central vertical fold valley!)
        if mode in ("flat_up", "flat_mid", "flat_rest"):
            # Face-down KO: cape draped over his back (+Y in torso-local -> +Z in world!)
            lift_k = 5.4 if mode == "flat_up" else (2.6 if mode == "flat_mid" else 0.35)
            cape_t = np.clip((15.8 - Tz) / 11.8, 0.0, 1.0)
            cape_hw = 5.05 + 0.95 * cape_t
            cape_y = 3.10 + lift_k * np.sin(cape_t * math.pi * 0.85) + 0.35 * np.cos(Tx * 0.95) * cape_t
            d_drape_y = np.abs(Ty - cape_y) - 0.82
            d_drape_x = np.abs(Tx) - cape_hw
            d_drape_z = np.maximum(3.8 - Tz, Tz - 16.0)
            d_drape = np.maximum(np.maximum(d_drape_x, d_drape_y), d_drape_z)
        elif fly:
            # Horizontal DBZ flight: torso-local +Y points UP in world space!
            # Billow and curl the cape tail dramatically upward on fly_1/fly_2 matching GBA a12!
            cape_t = np.clip((16.0 - Tz) / 13.5, 0.0, 1.0)
            cape_hw = 5.00 + 1.15 * cape_t
            curl_up = (1.65 + 2.55 * max(0.0, wave)) * (cape_t ** 2.0)
            ripple = (0.95 + 0.55 * wave) * np.sin(cape_t * 3.6 + wave * 1.2) * cape_t
            cape_y = 3.25 + (1.85 + 0.85 * wave) * cape_t + curl_up + ripple + 0.35 * np.cos(Tx * 1.05) * cape_t
            d_drape_y = np.abs(Ty - cape_y) - (0.92 - 0.14 * cape_t)
            d_drape_x = np.abs(Tx) - cape_hw
            d_drape_z = np.maximum(2.5 - Tz, Tz - 16.0)
            d_drape = np.maximum(np.maximum(d_drape_x, d_drape_y), d_drape_z)
        else:
            # Standing / walking / running / fighting / whipping cape
            z_bot = 1.95 if not pose["lotus_legs"] else 4.20
            z_span = max(4.0, 16.0 - z_bot)
            cape_t = np.clip((16.0 - Tz) / z_span, 0.0, 1.0)
            cape_hw = 4.95 + (1.05 + 0.45 * billow) * cape_t
            swirl_x = swirl * 3.6 * (cape_t ** 1.2)
            x_rel = Tx - swirl_x
            # Bold iconic central vertical fold valley + gentle outer wrap around legs/arms!
            center_valley = -0.68 * np.exp(-((x_rel / 1.55) ** 2)) * (0.20 + 0.80 * cape_t)
            side_pleats = 0.32 * np.cos(x_rel * 1.10) * (0.25 + 0.75 * cape_t)
            wrap_curve = -0.58 * ((x_rel / np.maximum(cape_hw, 1.0)) ** 2) * (1.0 - 0.55 * billow)
            wave_y = 0.65 * wave * np.sin(cape_t * math.pi)
            cape_y = (
                3.20
                + (1.10 + 3.15 * billow) * (cape_t ** 1.15)
                + 0.70 * billow * (cape_t ** 2)
                + center_valley
                + side_pleats
                + wrap_curve
                + wave_y
            )
            thick = 1.05 - 0.14 * cape_t
            d_drape_y = np.abs(Ty - cape_y) - thick
            d_drape_x = np.abs(x_rel) - cape_hw
            d_drape_z = np.maximum(z_bot - Tz, Tz - 16.0)
            d_drape = np.maximum(np.maximum(d_drape_x, d_drape_y), d_drape_z)

        # Keep cape cleanly behind the front torso so it never pokes through the chest/belly
        d_drape = np.maximum(d_drape, 1.20 - Ty) if not (mode == "whip") else d_drape
        d_cape = smin(d_mantle, d_drape, 0.45)
        m_cape = d_cape <= 0.0
        # Use balanced top-key lighting on the white cape so rear & side panels stay luminous white!
        cape_c = _shade(d_cape, _RAMP_WHITE, t=(0.24, -0.22, -0.58), light=(-0.22, -0.18, 0.96), curv_k=0.70)

        # Crisp anime fold shading on back cape: bright twin white panels split by bold vertical center valley!
        if not fly and not ko:
            swirl_x = swirl * 3.6 * (np.clip((16.0 - Tz) / 14.0, 0.0, 1.0) ** 1.2)
            x_rel = Tx - swirl_x
            m_back_drape = (Ty > 2.2) & (Tz < 14.6) & (d_drape <= 0.15)
            # Luminous white twin lobes on the back matching 2D North view!
            m_lobe = m_back_drape & (np.abs(x_rel) >= 1.25) & (np.abs(x_rel) <= 4.35)
            cape_c = np.where(m_lobe & (Tz >= 3.2), P["WHITE_HI"], cape_c)
            m_valley = m_back_drape & (np.abs(x_rel) < 0.92)
            cape_c = np.where(m_valley, P["WHITE_SH"], cape_c)
            cape_c = np.where(m_valley & (np.abs(x_rel) < 0.42) & (Tz < 13.8), P["WHITE_DEEP"], cape_c)
            cape_c = np.where((Tz < (2.85 if not pose["lotus_legs"] else 5.05)) & (d_drape <= 0.15), P["WHITE_MID"], cape_c)
        if pose["beam_glow"]:
            cape_c = np.where((Ty < -1.5) & (Tx < 2.0), P["WHITE_HI"], cape_c)

        col = np.where(m_cape, cape_c, col)
        m_torso |= m_cape
    elif mode == "wisp":
        # Discarded cape wisp fluttering away off Piccolo's left side on a9 f3 (nocape transform_3)!
        d_wisp = sd_bezier_spike(
            Tx, Ty, Tz,
            (5.4, 1.8, 13.8), (7.6, 2.2, 10.2), (6.4, 2.8, 6.4),
            1.65, 1.35, 0.45, steps=10,
        )
        m_wisp = (d_wisp <= 0.0) & (col == 0)
        col = np.where(m_wisp, _shade(d_wisp, _RAMP_WHITE, t=(0.35, -0.05, -0.40)), col)

    return col, m_torso


def _paint_arms_and_hands(col, X, Y, Z, pose):
    """Sculpt sleeveless Namekian arms with twin crimson/salmon muscle patches and articulated hands."""
    for arm_key, hand_key, side in (("r_arm", "hand_r", -1.0), ("l_arm", "hand_l", 1.0)):
        sh, el, hd = pose[arm_key]
        h_mode = pose[hand_key]

        if h_mode == "stump":
            # Missing forearm stump for Namekian arm regeneration (a19 f0/f1)!
            d_stump = sd_capsule(X, Y, Z, *sh, *el, 1.52, 1.25)
            m_st = d_stump <= 0.0
            t_st = _along(X, Y, Z, sh, el)
            sc = _shade(d_stump, _RAMP_PIC, t=(0.36, -0.04, -0.40))
            m_patch = (t_st >= 0.22) & (t_st <= 0.78)
            pc = _shade(d_stump, _RAMP_RED, t=(0.34, -0.06, -0.42))
            sc = np.where(m_patch, pc, sc)
            sc = np.where(t_st > 0.88, P["PIC_HI"], sc)
            col = np.where(m_st, sc, col)
            continue

        d_up = sd_capsule(X, Y, Z, *sh, *el, 1.52, 1.32)
        d_fo = sd_capsule(X, Y, Z, *el, *hd, 1.32, 1.14)
        d_arm = smin(d_up, d_fo, 0.32)
        m_arm = d_arm <= 0.0

        t_up = _along(X, Y, Z, sh, el)
        t_fo = _along(X, Y, Z, el, hd)

        # Base Namekian green skin along arm
        ndl_a, _ = sdf_light_and_crease(d_arm)
        ac = cel_ramp_4(ndl_a, *_RAMP_PIC, 0.36, -0.04, -0.40)

        # Twin Namekian crimson-red muscle patches (upper arm + forearm) with salmon-pink center sheen!
        in_up_patch = (d_up <= d_fo + 0.12) & (t_up >= 0.16) & (t_up <= 0.76)
        in_fo_patch = (d_fo < d_up + 0.12) & (t_fo >= 0.16) & (t_fo <= 0.76)
        m_patch = in_up_patch | in_fo_patch

        patch_c = cel_ramp_4(ndl_a, *_RAMP_RED, 0.24, -0.15, -0.52)
        # Rose sheen (#ff207b) in the sunlit center of each patch, around a salmon rib (#ff7373)
        patch_center = (
            (in_up_patch & (t_up >= 0.32) & (t_up <= 0.60))
            | (in_fo_patch & (t_fo >= 0.32) & (t_fo <= 0.60))
        )
        rib = (in_up_patch & (np.abs(t_up - 0.46) < 0.06)) | (in_fo_patch & (np.abs(t_fo - 0.46) < 0.06))
        patch_c = np.where(patch_center & (ndl_a > 0.22), np.where(rib, P["BLUSH"], P["ROSE"]), patch_c)
        ac = np.where(m_patch, patch_c, ac)

        # Crisp purple shoulder trim ring at gi armhole
        m_trim = (d_up <= 0.08) & (t_up < 0.10)
        ac = np.where(m_trim, P["PURP_DEEP"], ac)

        if pose["beam_glow"] and arm_key == "r_arm":
            ac = np.where((ndl_a > 0.22) & (t_fo > 0.30), P["ARC_GOLD"], ac)

        col = np.where(m_arm, ac, col)

        # Sculpted green Namekian hand (fist vs open palm firing hand!)
        if h_mode == "open":
            # Forward open-palm blast hand (slightly wider flat palm + upward finger tips)
            d_palm = sd_ellipsoid(X, Y, Z, hd[0], hd[1], hd[2], 1.25, 1.05, 1.48)
            d_fin = sd_capsule(X, Y, Z, hd[0], hd[1] - 0.15, hd[2] + 0.45, hd[0], hd[1] - 0.35, hd[2] + 1.55, 0.78, 0.55)
            d_hand = smin(d_palm, d_fin, 0.25)
        else:
            d_hand = sd_round_box(X, Y, Z, hd[0], hd[1], hd[2], 1.24, 1.26, 1.24, 0.75)
            d_thumb = sd_ellipsoid(X, Y, Z, hd[0] - side * 0.70, hd[1] - 0.65, hd[2] + 0.35, 0.62, 0.58, 0.68)
            d_hand = smin(d_hand, d_thumb, 0.20)
        m_hand = d_hand <= 0.0
        hc = _shade(d_hand, _RAMP_PIC, t=(0.36, -0.04, -0.42))
        if pose["beam_glow"] and arm_key == "r_arm":
            hc = np.where(Y < hd[1] - 0.1, P["KI_GOLD"], hc)
        col = np.where(m_hand, hc, col)

    return col


def _paint_head_and_headgear(col, Hx, Hy, Hz, has_turban, pose):
    """Sculpt Namekian head, pointed ears, temple-wrapped fierce eyes, turban or bald antennae."""
    # Bald Namekian cranium is slightly taller oval (29px GBA total height vs 30px turban!)
    skull_cz = 22.95 if not has_turban else 22.45
    skull_rx = 5.55 if not has_turban else 5.45
    skull_ry = 5.25 if not has_turban else 5.15
    skull_rz = 5.50 if not has_turban else 5.25
    d_skull = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.10, skull_cz, skull_rx, skull_ry, skull_rz)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.75, 19.75, 5.25, 4.95, 2.75)
    d_chin = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.25, 17.85, 3.65, 3.70, 1.50)
    d_head = smin(smin(d_skull, d_cheeks, 0.85), d_chin, 0.65)

    # Crisp profile Namekian nose bridge (matches West/East 2D silhouette!)
    d_nose = sd_capsule(Hx, Hy, Hz, 0.0, -4.85, 20.15, 0.0, -6.05, 19.55, 0.65, 0.48)
    d_head = smin(d_head, d_nose, 0.28)

    # Sleek upward-angled pointed Namekian ears (tucked neatly below turban rim!)
    d_ear_r = sd_capsule(Hx, Hy, Hz, -5.05, 0.35, 19.45, -7.10, 1.05, 21.75, 1.20, 0.34)
    d_ear_l = sd_capsule(Hx, Hy, Hz, 5.05, 0.35, 19.45, 7.10, 1.05, 21.75, 1.20, 0.34)
    d_ears = np.minimum(d_ear_r, d_ear_l)
    d_head_all = smin(d_head, d_ears, 0.20)
    m_head = d_head_all <= 0.0

    # Directional anime Namekian skin shading
    ndl_h, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    head_col = cel_ramp_4(ndl_h, *_RAMP_PIC, t_hi=0.48, t_mid=0.06, t_sh=-0.30)
    head_col = np.where((Hy < -4.0) & (Hz >= 18.6) & (Hz <= 22.6) & (Hx < 2.4) & (Hx > -4.0), P["PIC_HI"], head_col)
    if has_turban:
        # Subtle turban brim cast shadow across upper brow
        head_col = np.where((Hy < -3.3) & (Hz >= 22.2) & (Hz <= 23.6) & (np.abs(Hx) < 4.8), P["PIC_SH"], head_col)
    else:
        # Smooth sunlit oval Namekian crown + subtle brow/cranium contour lines (2D nocape detail!)
        head_col = np.where((Hz >= 25.4) & (ndl_h > 0.25), P["PIC_HI"], head_col)
        m_forehead_crease = (Hy < -3.6) & (np.abs(Hz - 23.8) < 0.28) & (np.abs(Hx) < 2.2)
        head_col = np.where(m_forehead_crease, P["PIC_SH"], head_col)

    # Jawline & under-chin shadow + nose underside
    head_col = np.where((Hz < 18.10) & (Hy > -4.5), P["PIC_SH"], head_col)
    head_col = np.where((Hz < 17.45) & (Hy > -3.4), P["PIC_DEEP"], head_col)
    head_col = np.where((Hy < -5.0) & (np.abs(Hx) < 0.75) & (Hz >= 18.8) & (Hz <= 19.3), P["PIC_SH"], head_col)

    # Pointed ear inner shadow cavity
    m_ear_zone = (np.abs(Hx) > 5.05) & (d_ears <= 0.15)
    head_col = np.where(m_ear_zone, P["PIC_MID"], head_col)
    head_col = np.where(m_ear_zone & (Hy < 0.45) & (Hz < 21.1) & (np.abs(Hx) < 6.4), P["PIC_DEEP"], head_col)
    head_col = np.where(m_ear_zone & (Hz >= 21.1), P["PIC_HI"], head_col)

    if pose["beam_glow"]:
        head_col = np.where((Hy < -3.8) & (Hx < 2.2) & (Hz >= 18.5) & (Hz <= 22.8), P["PIC_HI"], head_col)

    # =========================================================================
    # EXPRESSIONS (temple-wrapped so eyes & brows stay sharp at 90-deg profile!)
    # =========================================================================
    expr = pose["expr"]
    ax = np.abs(Hx)
    # Front-and-temple face wrap mask (Hy < -2.4 captures 3/4 and profile cheek curvature!)
    m_face = m_head & (Hy < -2.5)
    m_front = m_head & (Hy < -3.8)

    # Mouth
    if expr in ("shout", "hurt", "beam"):
        mx = Hx / 1.50
        mz = (Hz - 18.10) / 0.90
        m_mouth = m_front & ((mx * mx + mz * mz) <= 1.0)
        head_col = np.where(m_mouth, P["SHOUT_IN"], head_col)
        head_col = np.where(m_mouth & (Hz >= 18.48), P["EYE_WHITE"], head_col)
    elif expr == "talk":
        mx = Hx / 1.15
        mz = (Hz - 18.12) / 0.58
        m_mouth = m_front & ((mx * mx + mz * mz) <= 1.0)
        head_col = np.where(m_mouth, P["SHOUT_IN"], head_col)
        head_col = np.where(m_mouth & (Hz >= 18.38), P["EYE_WHITE"], head_col)
    elif expr == "ko":
        m_mouth = m_front & (ax <= 1.00) & (np.abs(Hz - 18.10) < 0.30)
        head_col = np.where(m_mouth, P["PIC_DEEP"], head_col)
    else:
        # Stoic stern Namekian frown line
        m_mouth = m_front & (ax <= 1.25) & (np.abs(Hz - (18.18 - 0.08 * ax)) < 0.28)
        head_col = np.where(m_mouth, P["PIC_DEEP"], head_col)

    # Eyes & furrowed dark-green Namekian brow ridge
    brow_z = 21.55 + 0.36 * (ax - 1.45)
    m_brow = m_face & (ax >= 0.72) & (ax <= 4.15) & (Hz >= brow_z - 0.50) & (Hz <= brow_z + 0.36)

    if expr in ("blink", "closed"):
        # Calm closed eyelids (deep green squint line + brow furrow)
        lid_z = 20.20 + 0.12 * (ax - 2.25) ** 2
        m_lid = m_face & (ax >= 0.95) & (ax <= 3.75) & (np.abs(Hz - lid_z) < 0.32)
        head_col = np.where(m_lid, P["PIC_DEEP"], head_col)
        head_col = np.where(m_brow, P["PIC_DEEP"], head_col)
    elif expr in ("hurt", "ko"):
        w_top = 20.50 + 0.42 * (ax - 1.35)
        w_bot = 20.50 - 0.42 * (ax - 1.35)
        m_wince = m_face & (ax >= 1.05) & (ax <= 3.70) & (
            (np.abs(Hz - w_top) < 0.34) | (np.abs(Hz - w_bot) < 0.34)
        )
        head_col = np.where(m_wince, P["PIC_DEEP"], head_col)
    else:
        # Sharp narrow white Namekian eyes wrapping around temple so 90-deg profile stays crisp!
        ex = (ax - 2.38) / 1.48
        ez = (Hz - 20.38) / 1.12
        m_eye = m_face & ((ex * ex + ez * ez) <= 1.05) & (Hz < brow_z - 0.16)
        # Compact intense black pupils (stern DBZ warrior stare, readable front & profile!)
        px = (ax - 2.08) / 0.66
        pz = (Hz - 20.42) / 0.94
        m_pupil = m_eye & ((px * px + pz * pz) <= 1.0)
        head_col = np.where(m_eye, P["EYE_WHITE"], head_col)
        head_col = np.where(m_eye & (Hz < 19.65), P["EYE_WHITE_S"], head_col)
        head_col = np.where(m_pupil, P["EYE_PUPIL"], head_col)
        head_col = np.where(m_brow, P["PIC_DEEP"], head_col)

    col = np.where(m_head, head_col, col)

    # =========================================================================
    # HEADGEAR: WEIGHTED WHITE TURBAN + MAGENTA-PURPLE CROWN vs BALD ANTENNAE
    # =========================================================================
    d_face_open = sd_ellipsoid(Hx, Hy, Hz, 0.0, -3.2, 19.8, 6.8, 4.6, 3.45)
    d_ear_open = np.minimum(
        sd_ellipsoid(Hx, Hy, Hz, -5.9, 0.25, 20.3, 2.3, 2.3, 2.2),
        sd_ellipsoid(Hx, Hy, Hz, 5.9, 0.25, 20.3, 2.3, 2.3, 2.2),
    )

    if has_turban:
        # Plump wrapped white turban with sculpted diagonal crossing cloth folds!
        d_wrap_lo = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.20, 24.45, 6.60, 6.15, 2.65)
        d_wrap_hi = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.30, 26.85, 6.00, 5.65, 2.35)
        d_knot = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.25, 24.85, 2.25, 1.30, 1.65)
        d_turban = smin(smin(d_wrap_lo, d_wrap_hi, 0.70), d_knot, 0.35)

        # Vibrant magenta-purple dome cap sitting snugly on top crown (matches GBA #e662e6 / #ac20ac!)
        d_crown = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.25, 28.45, 3.85, 3.65, 1.90)
        d_all_t = np.minimum(d_turban, d_crown)
        d_all_t = np.maximum(d_all_t, -d_face_open)
        d_all_t = np.maximum(d_all_t, -d_ear_open)

        m_turb = (d_all_t <= 0.0) & ~(m_head & (Hy < -2.3) & (Hz < 22.8))
        t_col = _shade(d_all_t, _RAMP_WHITE, t=(0.24, -0.20, -0.55), light=(-0.22, -0.22, 0.95), curv_k=0.55)

        # Diagonal crossing cloth wrap folds (matches 2D South/North/West diagonal turban lines!)
        diag_a = np.abs((Hz - 25.35) - 0.38 * Hx) < 0.38
        diag_b = np.abs((Hz - 25.35) + 0.38 * Hx) < 0.38
        m_wrap_fold = (
            ((Hy < 0.0) & ((diag_a & (Hx >= -0.8)) | (diag_b & (Hx <= 0.8))))
            | ((Hy >= 0.0) & (np.abs((Hz - 25.60) - 0.30 * np.abs(Hx)) < 0.36))
        )
        t_col = np.where(m_wrap_fold & (Hz < 27.4), P["WHITE_SH"], t_col)
        t_col = np.where((Hz < 23.05) & (d_turban <= 0.1), P["WHITE_DEEP"], t_col)

        # Vibrant magenta-purple crown dome (exact GBA #e662e6 / #ac20ac / #7b207b + tiny apex glint!)
        m_crown = (d_crown <= 0.05) & (Hz >= 27.65)
        c_col = _shade(d_crown, _RAMP_CROWN, t=(0.45, -0.05, -0.45), light=(-0.24, -0.35, 0.90))
        m_glint = m_crown & ((Hx + 0.35) ** 2 + (Hy + 0.55) ** 2 < 1.10) & (Hz >= 29.75)
        c_col = np.where(m_glint, P["LAV_HI"], c_col)
        c_col = np.where(m_crown & (Hz < 28.05), P["LAV_DEEP"], c_col)
        t_col = np.where(m_crown, c_col, t_col)

        col = np.where(m_turb, t_col, col)
    else:
        # Twin sleek forward-and-downward curving Namekian antennae (solid & clean at 90-deg profile!)
        d_ant_r = sd_bezier_spike(
            Hx, Hy, Hz,
            (-1.55, -3.85, 24.45), (-1.85, -5.25, 24.25), (-2.00, -6.15, 23.25),
            0.80, 0.62, 0.42, steps=8,
        )
        d_ant_l = sd_bezier_spike(
            Hx, Hy, Hz,
            (1.55, -3.85, 24.45), (1.85, -5.25, 24.25), (2.00, -6.15, 23.25),
            0.80, 0.62, 0.42, steps=8,
        )
        d_ant = np.minimum(d_ant_r, d_ant_l)
        m_ant = d_ant <= 0.0
        col = np.where(m_ant, _shade(d_ant, _RAMP_PIC, t=(0.32, -0.05, -0.42)), col)

    return col


def _paint_fx(col, X, Y, Z, pose):
    """Paint 2D-faithful motion-blur strike arcs and Namekian bio-regeneration effects."""
    # 1. White kinetic strike & whirlwind spin arcs (a6, a7, a8, a16)
    for p0, p1, p2, r0, r1, r2, cmode in pose["slash_arcs"]:
        d_arc = sd_bezier_spike(X, Y, Z, p0, p1, p2, r0, r1, r2, steps=12)
        m_arc = (d_arc <= 0.0) & (col == 0)
        outer_c = P["ARC_GOLD"] if cmode == "gold" else P["ARC_MID"]
        col = np.where(m_arc, np.where(d_arc <= -0.22, P["ARC_HI"], outer_c), col)

    # 2. Vivid Namekian green bio-regeneration energy tendrils/droplets (a19)
    rfx = pose["regen_fx"]
    if rfx == "burst":
        tendrils = [
            ((-5.8, -0.2, 13.5), (-7.8, -0.4, 15.6), (-9.4, -0.6, 16.4), 0.75, 0.48, 0.20),
            ((-5.9, -0.2, 13.4), (-8.4, -0.5, 13.6), (-10.4, -0.6, 13.2), 0.78, 0.50, 0.22),
            ((-5.8, -0.2, 13.2), (-7.6, -0.4, 11.4), (-9.2, -0.5, 9.8), 0.72, 0.46, 0.20),
        ]
        for t in tendrils:
            d_t = sd_bezier_spike(X, Y, Z, *t, steps=8)
            m_t = (d_t <= 0.0) & (col == 0)
            col = np.where(m_t, np.where(d_t <= -0.18, P["KI_CORE"], P["PIC_HI"]), col)
    elif rfx == "grow":
        tendrils = [
            ((-8.8, -0.4, 14.3), (-10.6, -0.6, 15.8), (-11.8, -0.7, 15.2), 0.65, 0.42, 0.18),
            ((-9.2, -0.4, 14.1), (-11.2, -0.6, 13.8), (-12.4, -0.6, 12.6), 0.68, 0.42, 0.18),
            ((-8.6, -0.4, 13.8), (-10.2, -0.5, 11.8), (-11.0, -0.5, 10.0), 0.62, 0.40, 0.18),
        ]
        for t in tendrils:
            d_t = sd_bezier_spike(X, Y, Z, *t, steps=8)
            m_t = (d_t <= 0.0) & (col == 0)
            col = np.where(m_t, np.where(d_t <= -0.16, P["KI_CORE"], P["PIC_HI"]), col)
    elif rfx == "drop":
        drops = [
            (-10.2, -0.4, 12.4, 0.68), (-11.0, -0.3, 10.2, 0.62),
            (-9.6, -0.5, 8.8, 0.58), (-10.6, -0.3, 6.4, 0.52),
        ]
        for dx, dy, dz, dr in drops:
            d_d = sd_ellipsoid(X, Y, Z, dx, dy, dz, dr, dr, dr * 1.35)
            col = np.where((d_d <= 0.0) & (col == 0), P["PIC_HI"], col)
    elif rfx == "settle":
        for dx, dy, dz, dr in ((-8.2, -0.3, 5.2, 0.55), (-9.2, -0.2, 2.8, 0.52)):
            d_d = sd_ellipsoid(X, Y, Z, dx, dy, dz, dr, dr, dr * 1.2)
            col = np.where((d_d <= 0.0) & (col == 0), P["PIC_MID"], col)
    elif rfx == "dust":
        for dx, dy, dz in ((-6.8, 0.0, 0.8), (-8.4, 0.2, 0.7)):
            d_d = sd_ellipsoid(X, Y, Z, dx, dy, dz, 0.95, 0.75, 0.55)
            col = np.where((d_d <= 0.0) & (col == 0), P["TAN_MID"], col)

    return col


def _crop_grid(col, hover_vox=0):
    """Trim empty padding symmetrically in X/Y with >=1 voxel border, preserving ground/hover."""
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

    trimmed = col[:z1, y0:y1, x0:x1]
    # Guarantee empty border on top and all 4 sides
    if trimmed[-1].any():
        trimmed = np.concatenate([trimmed, np.zeros((1, trimmed.shape[1], trimmed.shape[2]), dtype=np.uint8)], axis=0)
    if trimmed[:, 0].any() or trimmed[:, -1].any():
        pad_y = np.zeros((trimmed.shape[0], 1, trimmed.shape[2]), dtype=np.uint8)
        trimmed = np.concatenate([pad_y, trimmed, pad_y], axis=1)
    if trimmed[:, :, 0].any() or trimmed[:, :, -1].any():
        pad_x = np.zeros((trimmed.shape[0], trimmed.shape[1], 1), dtype=np.uint8)
        trimmed = np.concatenate([pad_x, trimmed, pad_x], axis=2)

    if hover_vox > 0:
        z_min = int(np.flatnonzero(trimmed.any(axis=(1, 2)))[0])
        if z_min < hover_vox:
            pad_b = np.zeros((hover_vox - z_min, trimmed.shape[1], trimmed.shape[2]), dtype=np.uint8)
            trimmed = np.concatenate([pad_b, trimmed], axis=0)
        elif z_min > hover_vox:
            trimmed = trimmed[z_min - hover_vox:]

    assert max(trimmed.shape) <= 255, f"Piccolo grid too large: {trimmed.shape}"
    return np.ascontiguousarray(trimmed, dtype=np.uint8)


def build(form_name, pose_name):
    """Build 2x sculpted voxel grid col[z, y, x] (uint8) for (form_name, pose_name)."""
    if form_name not in FORMS:
        raise ValueError(f"Unknown Piccolo form: {form_name} (expected one of {sorted(FORMS)})")
    if pose_name not in POSES:
        raise ValueError(f"Unknown Piccolo pose: {pose_name}")

    is_cape = form_name == "piccolo_cape"
    if not is_cape and pose_name in NOCAPE_POSE_OVERRIDES:
        pose = NOCAPE_POSE_OVERRIDES[pose_name]
    else:
        pose = POSES[pose_name]

    has_turban = is_cape and not pose["force_bald"]

    gx, gy, gz = pose["grid_pad"]
    extra_x = 8 if is_cape else 4
    extra_y = 10 if is_cape else 4
    extra_z = 8 if not pose["ko_flat"] else 4
    sx = int(gx + extra_x)
    sy = int(gy + extra_y)
    sz = int(gz + extra_z)
    sx += sx % 2
    sy += sy % 2

    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * _VOX
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * _VOX
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * _VOX
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    col = np.zeros((sz, sy, sx), dtype=np.uint8)

    # 1. Torso & head frame transforms
    to = pose["torso_offset"]
    t_rot = pose["torso_rot"]
    if pose["fly_mode"]:
        torso_pivot_w = (to[0], to[1] + 0.4, 11.4 + to[2])
    elif pose["ko_flat"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 2.85 + to[2])
    else:
        torso_pivot_w = (to[0], to[1], _TORSO_PIVOT_Z + to[2])
    torso_local_p = (0.0, 0.0, _TORSO_PIVOT_Z)
    Tx, Ty, Tz = _inv_transform(X, Y, Z, torso_pivot_w, t_rot, torso_local_p)

    neck_w = _world_of_torso((0.0, 0.0, _NECK_LOCAL_Z), torso_pivot_w, t_rot)
    ho = pose["head_offset"]
    if pose["fly_mode"]:
        head_pivot_w = (neck_w[0] + ho[0], neck_w[1] - 1.3 + ho[1], neck_w[2] + 1.5 + ho[2])
    elif pose["ko_flat"]:
        head_pivot_w = (neck_w[0] + ho[0], neck_w[1] - 1.2 + ho[1], 3.35 + ho[2])
    else:
        head_pivot_w = (neck_w[0] + ho[0], neck_w[1] + ho[1], neck_w[2] + ho[2])
    Hx, Hy, Hz = _inv_transform(X, Y, Z, head_pivot_w, pose["head_rot"], (0.0, 0.0, _HEAD_LOCAL_Z))

    # 2. Legs & pointed brown Namekian shoes
    col = _paint_legs_and_shoes(col, X, Y, Z, pose)

    # 3. Torso (purple gi, royal blue sash, green V-neck) + weighted white cape
    col, m_torso = _paint_torso_and_cape(col, Tx, Ty, Tz, is_cape, pose)

    # 4. Sleeveless arms with twin crimson/salmon Namekian muscle patches & hands
    col = _paint_arms_and_hands(col, X, Y, Z, pose)

    # 5. Deep shaded green Namekian neck anchor (bridges torso and head cleanly in all poses incl. flight)
    d_neck = sd_capsule(Tx, Ty, Tz, 0.0, 0.0, 14.8, 0.0, -0.35, 18.6, 2.00, 1.85)
    if pose["fly_mode"]:
        d_neck = np.minimum(
            d_neck,
            sd_capsule(X, Y, Z, *neck_w, head_pivot_w[0], head_pivot_w[1], head_pivot_w[2] + 1.8, 1.95, 1.85),
        )
    col = np.where((d_neck <= 0.0) & ~m_torso, P["PIC_DEEP"], col)

    # 6. Head, pointed ears, fierce temple-wrapped face, turban or bald antennae
    col = _paint_head_and_headgear(col, Hx, Hy, Hz, has_turban, pose)

    # 7. Motion-blur arcs & Namekian bio-regeneration FX
    col = _paint_fx(col, X, Y, Z, pose)

    col = clean_isolated(col)
    hover_vox = int(round(pose["hover_z"] / _VOX))
    return _crop_grid(col, hover_vox=hover_vox)
