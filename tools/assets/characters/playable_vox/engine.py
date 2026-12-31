#!/usr/bin/env python3
"""Master Articulated 2x Sculpted Chibi SDF Engine for all DBZ Playable Characters & Poses.

Combines high-contrast 3D SDF anime cel shading on face/hair/outfits/limbs with
lively 2D-style kinetic motion arcs, layered glowing Ki blasts, and transformation auras.
"""
import math
import numpy as np

from playable_vox.characters import CHAR_SPECS
from playable_vox.hair import build_hair
from playable_vox.outfits import paint_arms_and_hands, paint_legs_and_boots, paint_torso_and_outfit
from playable_vox.palette import P
from playable_vox.poses import POSES
from playable_vox.vox_io import (
    cel_ramp_4,
    clean_isolated,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sdf_light_and_crease,
    smin,
)


def _inv_transform(X, Y, Z, pivot_w, rot_deg, local_pivot):
    """Map world grid coords (X, Y, Z) -> part-local coords around `pivot_w` with (pitch, yaw, roll)."""
    pitch_d, yaw_d, roll_d = rot_deg
    dx = X - pivot_w[0]
    dy = Y - pivot_w[1]
    dz = Z - pivot_w[2]

    if yaw_d != 0.0:
        r = math.radians(yaw_d)
        c, s = math.cos(r), math.sin(r)
        dx, dy = dx * c + dy * s, -dx * s + dy * c

    if pitch_d != 0.0:
        r = math.radians(pitch_d)
        c, s = math.cos(r), math.sin(r)
        dy, dz = dy * c + dz * s, -dy * s + dz * c

    if roll_d != 0.0:
        r = math.radians(roll_d)
        c, s = math.cos(r), math.sin(r)
        dx, dz = dx * c + dz * s, -dx * s + dz * c

    return dx + local_pivot[0], dy + local_pivot[1], dz + local_pivot[2]


def _fwd_rotate(v, rot_deg):
    """Forward rotate a 3-tuple vector by (roll -> pitch -> yaw)."""
    pitch_d, yaw_d, roll_d = rot_deg
    x, y, z = v
    if roll_d != 0.0:
        r = math.radians(roll_d)
        c, s = math.cos(r), math.sin(r)
        x, z = x * c - z * s, x * s + z * c
    if pitch_d != 0.0:
        r = math.radians(pitch_d)
        c, s = math.cos(r), math.sin(r)
        y, z = y * c - z * s, y * s + z * c
    if yaw_d != 0.0:
        r = math.radians(yaw_d)
        c, s = math.cos(r), math.sin(r)
        x, y = x * c - y * s, x * s + y * c
    return (x, y, z)


def _paint_head_and_face(col, Hx, Hy, Hz, spec, expr):
    """Sculpt chibi head, nose, ears, high-contrast anime face shading, and expressions."""
    skin_k = spec["skin"]
    is_pic = (skin_k == "piccolo")
    if is_pic:
        s_hi, s_mid, s_sh, s_deep, s_ear = P["PIC_HI"], P["PIC_MID"], P["PIC_SH"], P["PIC_DEEP"], P["PIC_SH"]
    elif skin_k == "human_warm":
        s_hi, s_mid, s_sh, s_deep, s_ear = P["SKIN_W_HI"], P["SKIN_W_MID"], P["SKIN_W_SHADE"], P["SKIN_W_DEEP"], P["SKIN_W_EAR"]
    else:
        s_hi, s_mid, s_sh, s_deep, s_ear = P["SKIN_HI"], P["SKIN_MID"], P["SKIN_SHADE"], P["SKIN_DEEP"], P["SKIN_EAR"]

    d_skull  = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.15, 20.4, 5.50, 5.18, 5.25)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.75, 17.4, 5.40, 5.05, 2.85)
    d_chin   = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.25, 15.6, 3.85, 3.85, 1.45)
    d_head   = smin(smin(d_skull, d_cheeks, 0.90), d_chin, 0.70)

    d_nose = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.75, 17.15, 0.72, 0.70, 0.58)
    d_head = smin(d_head, d_nose, 0.35)

    if is_pic:
        d_ear_l = sd_capsule(Hx, Hy, Hz, -5.3, 0.25, 17.3, -7.2, 0.85, 18.8, 1.20, 0.35)
        d_ear_r = sd_capsule(Hx, Hy, Hz,  5.3, 0.25, 17.3,  7.2, 0.85, 18.8, 1.20, 0.35)
    else:
        d_ear_l = sd_ellipsoid(Hx, Hy, Hz, -5.78, 0.25, 17.6, 1.15, 1.32, 1.72)
        d_ear_r = sd_ellipsoid(Hx, Hy, Hz,  5.78, 0.25, 17.6, 1.15, 1.32, 1.72)
    d_ears = np.minimum(d_ear_l, d_ear_r)
    d_head_all = smin(d_head, d_ears, 0.22)
    m_head = d_head_all <= 0.0

    # High-contrast directional anime face shading:
    # sunlit upper-left cheek/forehead -> warm mid -> sculpted shadow temple/jaw -> deep under-chin!
    ndl_h, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    head_col = cel_ramp_4(ndl_h, s_hi, s_mid, s_sh, s_deep, t_hi=0.52, t_mid=0.08, t_sh=-0.28)
    # Keep front eye-cheek plane crisp and bright while grounding jaw & under-hairline
    head_col = np.where((Hy < -4.2) & (Hz >= 16.3) & (Hz <= 20.2) & (Hx < 2.2) & (Hx > -4.2), s_hi, head_col)
    # Subtle anime brow cast-shadow from overhanging bangs (not on bald Piccolo!)
    if spec["hair_style"] != "piccolo_bald":
        head_col = np.where((Hy < -3.6) & (Hz >= 20.0) & (Hz <= 21.4) & (np.abs(Hx) < 4.5), s_sh, head_col)
    # Crisp dark jawline & under-chin shadow
    head_col = np.where((Hz < 15.65) & (Hy > -4.6), s_sh, head_col)
    head_col = np.where((Hz < 15.05) & (Hy > -3.4), s_deep, head_col)
    # Subtle nose underside shadow for profile readability
    head_col = np.where((Hy < -5.2) & (np.abs(Hx) < 0.75) & (Hz >= 16.4) & (Hz <= 16.85), s_sh, head_col)

    m_ear_zone = (np.abs(Hx) > 5.25) & (d_ears <= 0.15)
    head_col = np.where(m_ear_zone, s_ear, head_col)
    head_col = np.where(m_ear_zone & (Hy < 0.1) & (np.abs(Hz - 17.5) < 0.85) & (np.abs(Hx) < 6.4), s_deep, head_col)
    head_col = np.where(m_ear_zone & (Hz > 18.2) & (Hy < 0.4), s_mid, head_col)

    eye_style = spec["eye_style"]
    if eye_style == "cute":
        m_blush = (Hy < -4.2) & (np.abs(np.abs(Hx) - 3.35) < 0.85) & (np.abs(Hz - 16.25) < 0.50)
        head_col = np.where(m_blush, P["BLUSH"], head_col)

    if "scar" in spec["accessories"]:
        m_scar = (Hy < -4.2) & (Hx >= 1.2) & (Hx <= 3.6) & (np.abs((Hz - 16.8) + 0.55 * (Hx - 2.4)) < 0.34)
        head_col = np.where(m_scar, P["SCAR"], head_col)

    # =========================================================================
    # EXPRESSIONS (open, blink, fierce, shout, hurt, ko)
    # =========================================================================
    m_front = m_head & (Hy < -3.7)
    ax = np.abs(Hx)

    # Mouth
    if expr in ("shout", "hurt"):
        mx = Hx / 1.45
        mz = (Hz - 15.65) / 0.88
        m_mouth = m_front & ((mx * mx + mz * mz) <= 1.0)
        head_col = np.where(m_mouth, P["SHOUT_IN"], head_col)
        head_col = np.where(m_mouth & (Hz >= 16.05), P["EYE_WHITE"], head_col)
    elif expr == "ko":
        m_mouth = m_front & (ax <= 0.95) & (np.abs(Hz - 15.65) < 0.30)
        head_col = np.where(m_mouth, P["BLINK_LASH"], head_col)
    elif eye_style in ("fierce", "ssj") or expr == "fierce":
        m_mouth = m_front & (ax <= 1.20) & (np.abs(Hz - 15.70) < 0.28)
        head_col = np.where(m_mouth, s_deep if is_pic else P["MOUTH"], head_col)
    else:
        m_mouth = m_front & (ax <= 1.10) & (np.abs(Hz - (15.70 + 0.13 * Hx * Hx)) < 0.32)
        head_col = np.where(m_mouth, s_deep if is_pic else P["MOUTH"], head_col)

    # Eyes
    if expr == "blink":
        ex = (ax - 2.20) / 1.25
        ez = (Hz - 18.25) / 1.30
        m_eyelid = m_front & ((ex * ex + ez * ez) <= 1.0)
        m_lid_c = m_eyelid & (Hz >= 18.45) & (Hz <= 19.00)
        lash_z = 17.30 + 0.14 * (ax - 2.20) ** 2
        m_lash = m_front & (ax >= 1.05) & (ax <= 3.35) & (np.abs(Hz - lash_z) < 0.30)
        brow_z = 19.75 - 0.10 * (ax - 2.15) ** 2
        m_brow = m_front & (ax >= 1.00) & (ax <= 3.45) & (np.abs(Hz - brow_z) < 0.28)
        head_col = np.where(m_eyelid, s_hi, head_col)
        head_col = np.where(m_lid_c, s_mid, head_col)
        head_col = np.where(m_lash, s_deep if is_pic else P["BLINK_LASH"], head_col)
        head_col = np.where(m_brow, P["EYE_BROW"], head_col)

    elif expr in ("hurt", "ko"):
        w_top = 18.10 + 0.45 * (ax - 1.35)
        w_bot = 18.10 - 0.45 * (ax - 1.35)
        m_wince = m_front & (ax >= 1.15) & (ax <= 3.40) & ((np.abs(Hz - w_top) < 0.34) | (np.abs(Hz - w_bot) < 0.34))
        head_col = np.where(m_wince, P["EYE_BROW"], head_col)

    else:
        fierce = (eye_style in ("fierce", "ssj")) or (expr in ("fierce", "shout"))
        if fierce:
            brow_z = 19.35 + 0.36 * (ax - 1.50)
            m_brow = m_front & (ax >= 0.88) & (ax <= 3.70) & (Hz >= brow_z - 0.46) & (Hz <= brow_z + 0.38)
            ex = (ax - 2.25) / 1.28
            ez = (Hz - 17.95) / 1.38
            m_eye = m_front & ((ex * ex + ez * ez) <= 1.05) & (Hz < brow_z - 0.10)
        else:
            brow_z = 19.75 - 0.10 * (ax - 2.15) ** 2
            m_brow = m_front & (ax >= 0.95) & (ax <= 3.60) & (Hz >= brow_z - 0.48) & (Hz <= brow_z + 0.36)
            ex = (ax - 2.20) / 1.26
            ez = (Hz - 18.10) / 1.60
            m_eye = m_front & ((ex * ex + ez * ez) <= 1.05) & (Hz < brow_z - 0.12)

        px = (ax - 1.80) / 0.74
        pz = (Hz - 18.05) / 1.22
        m_pupil = m_eye & ((px * px + pz * pz) <= 1.0)
        m_spark = m_pupil & (ax >= 1.92) & (ax <= 2.40) & (Hz >= 18.60) & (Hz <= 19.10)

        head_col = np.where(m_eye, P["EYE_WHITE"], head_col)
        head_col = np.where(m_eye & (Hz < 17.05), P["EYE_WHITE_S"], head_col)
        if eye_style == "ssj":
            head_col = np.where(m_pupil, P["EYE_SSJ"], head_col)
            m_core = m_eye & (((ax - 1.82) / 0.40) ** 2 + ((Hz - 18.00) / 0.68) ** 2 <= 1.0)
            head_col = np.where(m_core, P["EYE_PUPIL"], head_col)
        else:
            head_col = np.where(m_pupil, P["EYE_PUPIL"], head_col)
        if not fierce:
            head_col = np.where(m_spark, P["EYE_SPARK"], head_col)
        brow_c = P["SSJ_DEEP"] if spec["hair_color"] == "ssj" else P["EYE_BROW"]
        head_col = np.where(m_brow, brow_c, head_col)

    col = np.where(m_head, head_col, col)
    return col, m_head, d_ears


def _hero_modules():
    from playable_vox import (
        gohan_future_model, gohan_kid_model, goku_model, piccolo_model, trunks_model, vegeta_model,
    )

    return (gohan_kid_model, gohan_future_model, goku_model, piccolo_model, trunks_model, vegeta_model)


def is_valid_pose(char_name, pose_name):
    for mod in _hero_modules():
        if char_name in mod.FORMS:
            return pose_name in mod.POSES
    return pose_name in POSES


def build_character_pose(char_name, pose_name):
    """Build complete 2x Sculpted Anime Chibi voxel grid col[z, y, x] for (char_name, pose_name)."""
    for mod in _hero_modules():
        if char_name in mod.FORMS and pose_name in mod.POSES:
            return mod.build(char_name, pose_name)
    spec = CHAR_SPECS[char_name]
    pose = POSES[pose_name]

    w_sc = spec["width_scale"]
    h_sc = spec["height_scale"]

    gx, gy, gz = pose["grid_pad"]
    extra_z = 8 if spec["hair_style"] in ("gohan_ssj2", "vegeta_ssj", "vegeta_base", "goku_ssj", "trunks_long_ssj") else 4
    extra_x = 4 if spec["hair_style"] in ("goku_base", "goku_ssj", "piccolo_cape") or spec["outfit"] == "piccolo_cape" else 0
    extra_y = 6 if (spec["outfit"] == "piccolo_cape" and pose.get("cape_billow", 0.0) >= 0.8) else (4 if spec["outfit"] == "piccolo_cape" else 0)
    sx = int(gx + extra_x)
    sy = int(gy + extra_y)
    sz = int(gz + (extra_z if not pose["ko_flat"] else 2))
    sx += sx % 2
    sy += sy % 2

    scale = 0.50
    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * scale
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * scale
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * scale
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")

    col = np.zeros((sz, sy, sx), dtype=np.uint8)

    # =========================================================================
    # 1. TORSO & HEAD RIG TRANSFORMS
    # =========================================================================
    to = pose["torso_offset"]
    t_rot = pose["torso_rot"]
    if pose["fly_mode"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 11.4 + to[2])
        torso_local_p = (0.0, 0.0, 10.5 * h_sc)
    elif pose["ko_flat"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 3.05 + to[2])
        torso_local_p = (0.0, 0.0, 10.5 * h_sc)
    else:
        torso_pivot_w = (to[0], to[1], 10.5 * h_sc + to[2])
        torso_local_p = (0.0, 0.0, 10.5 * h_sc)

    Tx, Ty, Tz = _inv_transform(X, Y, Z, torso_pivot_w, t_rot, torso_local_p)

    neck_local_rel = (0.0, 0.0, (14.4 - 10.5) * h_sc)
    neck_rel_w = _fwd_rotate(neck_local_rel, t_rot)
    ho = pose["head_offset"]
    if pose["fly_mode"]:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] - 1.2 + ho[1],
            torso_pivot_w[2] + neck_rel_w[2] + 1.4 + ho[2],
        )
    elif pose["ko_flat"]:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] - 1.4 + ho[1],
            3.95 + ho[2],
        )
    else:
        head_pivot_w = (
            torso_pivot_w[0] + neck_rel_w[0] + ho[0],
            torso_pivot_w[1] + neck_rel_w[1] + ho[1],
            torso_pivot_w[2] + neck_rel_w[2] + ho[2],
        )
    head_local_p = (0.0, 0.0, 14.4)
    Hx, Hy, Hz = _inv_transform(X, Y, Z, head_pivot_w, pose["head_rot"], head_local_p)

    # =========================================================================
    # 2. LEGS & BOOTS
    # =========================================================================
    col = paint_legs_and_boots(col, X, Y, Z, pose, spec["outfit"], spec["skin"], w_sc=w_sc, h_sc=h_sc)

    # =========================================================================
    # 3. TORSO & OUTFIT (+ BILLOWING CAPE / BACK SCABBARD)
    # =========================================================================
    col, m_torso = paint_torso_and_outfit(col, Tx, Ty, Tz, spec["outfit"], spec["accessories"], pose, w_sc=w_sc, h_sc=h_sc)

    # =========================================================================
    # 4. ARMS, SLEEVES, WRISTBANDS, GLOVES, HANDS (+ DRAWN Z-SWORD)
    # =========================================================================
    col = paint_arms_and_hands(col, X, Y, Z, pose, spec["outfit"], spec["skin"], spec["accessories"], w_sc=w_sc, h_sc=h_sc)

    # =========================================================================
    # 5. NECK (deep shaded under-chin anchor!)
    # =========================================================================
    d_neck = sd_capsule(Tx, Ty, Tz, 0.0, 0.0, 13.0 * h_sc, 0.0, -0.1, 15.2 * h_sc, 1.72 * w_sc, 1.62 * w_sc)
    if spec["skin"] == "piccolo":
        neck_c = P["PIC_DEEP"]
    elif spec["skin"] == "human_warm":
        neck_c = P["SKIN_W_DEEP"]
    else:
        neck_c = P["SKIN_DEEP"]
    col = np.where((d_neck <= 0.0) & ~m_torso, neck_c, col)

    # =========================================================================
    # 6. HEAD, FACE, EARS & EXPRESSIONS
    # =========================================================================
    col, m_head, d_ears = _paint_head_and_face(col, Hx, Hy, Hz, spec, pose["expr"])

    # =========================================================================
    # 7. SIGNATURE SCULPTED HAIR / TURBAN / ANTENNAE
    # =========================================================================
    m_hair, hair_col = build_hair(Hx, Hy, Hz, spec["hair_style"], spec["hair_color"], m_head, d_ears)
    m_hair = m_hair & ~(m_torso & (Ty < 3.0))
    col = np.where(m_hair, hair_col, col)

    # =========================================================================
    # 8. KINETIC 3D STRIKE / MOTION-BLUR ARCS (punch, kick, dive-kick, sword!)
    # =========================================================================
    if pose.get("slash_arc") is not None:
        p0, p1, p2, r0, r1, r2, cmode = pose["slash_arc"]
        sp0 = (p0[0] * w_sc, p0[1], p0[2] * h_sc)
        sp1 = (p1[0] * w_sc, p1[1], p1[2] * h_sc)
        sp2 = (p2[0] * w_sc, p2[1], p2[2] * h_sc)
        d_arc = sd_bezier_spike(X, Y, Z, sp0, sp1, sp2, r0, r1, r2, steps=12)
        m_arc = (d_arc <= 0.0) & (col == 0)
        if cmode == "cyan":
            outer_c = P["KI_CYAN"]
        elif cmode == "gold":
            outer_c = P["ARC_GOLD"]
        else:
            outer_c = P["ARC_MID"]
        arc_c = np.where(d_arc <= -0.22, P["ARC_HI"], outer_c)
        col = np.where(m_arc, arc_c, col)

    # =========================================================================
    # 9. LAYERED GLOWING KI ENERGY SPARK (ki_blast, ki_charge, Masenko, Kamehameha)
    # =========================================================================
    if pose["ki_spark"] is not None and pose["ki_spark"][3] > 0.0:
        kx, ky, kz, kr = pose["ki_spark"]
        if "one_arm_left" in spec["accessories"]:
            r_hd = pose["r_arm"][2]
            kx = r_hd[0] * w_sc
            ky = r_hd[1] - 1.15
            kz = r_hd[2] * h_sc
        else:
            kx = kx * w_sc
            kz = kz * h_sc
        d_ki = np.sqrt((X - kx) ** 2 + (Y - ky) ** 2 + (Z - kz) ** 2)
        m_ki = d_ki <= kr
        ki_outer = P["KI_GOLD"] if spec["hair_color"] == "ssj" else P["KI_CYAN"]
        col = np.where(m_ki, np.where(d_ki <= kr * 0.56, P["KI_CORE"], ki_outer), col)

    # =========================================================================
    # 10. TRANSFORMATION POWER-UP AURA FLAMES (organic flared energy plumes!)
    # =========================================================================
    if pose.get("aura_flames"):
        aura_outer = P["KI_GOLD"] if spec["hair_color"] == "ssj" else P["KI_CYAN"]
        flames = [
            ((-5.6 * w_sc,  0.8, 1.4), (-8.2 * w_sc,  1.8, 10.5 * h_sc), (-6.8 * w_sc,  2.4, 21.5 * h_sc), 1.45, 0.72, 0.14),
            (( 5.6 * w_sc,  0.8, 1.4), ( 8.4 * w_sc,  1.6, 12.0 * h_sc), ( 7.0 * w_sc,  2.2, 23.5 * h_sc), 1.45, 0.72, 0.14),
            ((-3.4 * w_sc,  4.4, 1.8), (-4.8 * w_sc,  6.2, 13.0 * h_sc), (-3.2 * w_sc,  6.8, 25.0 * h_sc), 1.35, 0.65, 0.12),
            (( 3.4 * w_sc,  4.4, 1.8), ( 4.6 * w_sc,  6.0, 11.5 * h_sc), ( 3.0 * w_sc,  6.4, 22.5 * h_sc), 1.35, 0.65, 0.12),
            (( 0.0,         5.2, 2.0), ( 0.4 * w_sc,  7.2, 15.0 * h_sc), (-0.2 * w_sc,  7.0, 27.5 * h_sc), 1.30, 0.60, 0.12),
        ]
        d_aura = np.full_like(X, 1e6)
        for fp0, fp1, fp2, r0, r1, r2 in flames:
            d_f = sd_bezier_spike(X, Y, Z, fp0, fp1, fp2, r0, r1, r2, steps=10)
            d_aura = np.minimum(d_aura, d_f)
        m_aura = (d_aura <= 0.0) & (col == 0)
        col = np.where(m_aura, np.where(d_aura <= -0.35, P["KI_CORE"], aura_outer), col)

    col = clean_isolated(col)
    return col
