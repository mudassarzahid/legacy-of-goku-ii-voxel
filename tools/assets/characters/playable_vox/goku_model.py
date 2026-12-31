"""Sculpted 2x voxel generator for Goku (cids 60-62: Base, SSJ, Yardrat) using playable_vox.palette.P."""
import math

import numpy as np

from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.goku_poses import POSES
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

FORMS = {"goku_base", "goku_ssj", "goku_yardrat"}

_SCALE = 0.50
_W_SC = 1.06
_H_SC = 1.08

_SKIN_RAMP = (P["SKIN_HI"], P["SKIN_MID"], P["SKIN_SHADE"], P["SKIN_DEEP"])
_GI_RAMP = (P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"])
_BLUE_RAMP = (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"])
_WHITE_RAMP = (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"])
_TAN_RAMP = (P["TAN_HI"], P["TAN_MID"], P["TAN_SH"], P["TAN_DEEP"])
_DARK_RAMP = (P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"])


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
        hx_s, kx_s, ax_s = 0.54, 0.68, 0.78
        hz_drop = 0.0
    elif pose["ko_flat"]:
        hx_s, kx_s, ax_s = 0.62, 0.84, 0.98
        hz_drop = 0.0
    else:
        hx_s, kx_s, ax_s = 0.50, 0.80, 1.12
        hz_drop = 0.20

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
    tvx = toe_v[0] * (1.38 if not pose["fly_mode"] else 0.9)
    return (hx, hy, hz), (kx, ky, kz), (ax, ay, az), (tvx, toe_v[1], toe_v[2]), grounded


def _paint_legs_and_boots(col, X, Y, Z, pose, is_yardrat):
    r_hip, r_knee, r_ank, r_toe, r_gnd = _leg_joints(pose, "r_leg")
    l_hip, l_knee, l_ank, l_toe, l_gnd = _leg_joints(pose, "l_leg")
    legs = [
        (r_hip, r_knee, r_ank, r_toe, r_gnd),
        (l_hip, l_knee, l_ank, l_toe, l_gnd),
    ]

    # Baggy martial-arts gi trousers flaring gently around thigh & knee, tucking into boots.
    pelv_drop = 0.62 if not (pose["fly_mode"] or pose["ko_flat"]) else 0.15
    d_pelvis = sd_capsule(
        X, Y, Z,
        r_hip[0], r_hip[1], r_hip[2] - pelv_drop,
        l_hip[0], l_hip[1], l_hip[2] - pelv_drop,
        2.08 * _W_SC, 2.08 * _W_SC,
    )
    leg_sdfs = []
    for hip, knee, ank, _, _ in legs:
        d_th = sd_capsule(X, Y, Z, *hip, *knee, 2.22 * _W_SC, 2.04 * _W_SC)
        d_cf = sd_capsule(X, Y, Z, *knee, *ank, 2.04 * _W_SC, 1.62 * _W_SC)
        leg_sdfs.append(smin(d_th, d_cf, 0.42))
    d_legs = smin(smin(leg_sdfs[0], leg_sdfs[1], 0.48), d_pelvis, 0.48)
    m_legs = d_legs <= 0.0

    # Yardrat trousers are warm orange-ochre; Turtle School gi trousers are vibrant orange.
    pant_ramp = _GI_RAMP
    pant_col = _shade(d_legs, pant_ramp, t=(0.34, -0.04, -0.38), curv_k=0.70)
    hz_avg = 0.5 * (r_hip[2] + l_hip[2])
    kz_avg = 0.5 * (r_knee[2] + l_knee[2])
    # Crisp inner-thigh fold crease
    pant_col = np.where((np.abs(X) < 0.34) & (Z < hz_avg - 0.15) & (Z > kz_avg - 0.5), P["GI_ORG_DEEP"], pant_col)
    col = np.where(m_legs, pant_col, col)

    # Iconic Goku boots: royal-blue shaft + vamp, warm orange-gold front lace stripe & ankle cuff rim, dark sole.
    stripe_hi = P["GOLD_HI"] if is_yardrat else P["GI_ORG_HI"]
    stripe_mid = P["TAN_HI"] if is_yardrat else P["GOLD_MID"]
    for _, knee, ank, toe_v, grounded in legs:
        ax, ay, az = ank
        tx, ty, tz = ax + toe_v[0] * _W_SC, ay + toe_v[1], az + toe_v[2]
        heel_x, heel_y, heel_z = ax - toe_v[0] * 0.35, ay - toe_v[1] * 0.45, az + toe_v[2] * 0.88
        d_foot = sd_capsule(X, Y, Z, heel_x, heel_y, heel_z, tx, ty, tz, 1.56 * _W_SC, 1.48 * _W_SC)
        d_cuff = sd_ellipsoid(X, Y, Z, ax, ay, az + 0.35, 1.66 * _W_SC, 1.72 * _W_SC, 1.45)
        d_boot = smin(d_foot, d_cuff, 0.38)
        if grounded:
            d_boot = np.maximum(d_boot, -Z)

        m_boot = d_boot <= 0.0
        ndl_b, _ = sdf_light_and_crease(d_boot)
        bc = cel_ramp_4(ndl_b, P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"], 0.38, -0.04, -0.46)

        # Front vertical lace stripe along shin -> instep (matches 2D S & W pixel maps!)
        fwd_len = math.hypot(toe_v[0], toe_v[1]) + 1e-6
        fx, fy = toe_v[0] / fwd_len, toe_v[1] / fwd_len
        rx, ry = X - ax, Y - ay
        proj_fwd = rx * fx + ry * fy
        proj_side = -rx * fy + ry * fx
        z_min_lace = 0.75 if grounded else az - 1.2
        m_lace = (np.abs(proj_side) < 0.52) & (proj_fwd > 0.35) & (proj_fwd < 2.25) & (Z > z_min_lace)
        bc = np.where(m_lace, np.where(ndl_b > 0.05, stripe_hi, stripe_mid), bc)

        # Warm orange-gold upper cuff rim right where baggy pants tuck into boot
        t_leg = _along(X, Y, Z, knee, ank)
        m_rim = (t_leg > 0.72) & (t_leg < 0.90) & (Z > az + 0.55)
        bc = np.where(m_rim, stripe_mid, bc)

        # Crisp dark sole grounding the boot cleanly at Z=0
        if grounded:
            bc = np.where(Z < 0.78, P["DARK_DEEP"], bc)
        else:
            bc = np.where((Z - min(tz, heel_z)) < -0.68, P["DARK_DEEP"], bc)
        col = np.where(m_boot, bc, col)

    return col


def _paint_torso_and_outfit(col, Tx, Ty, Tz, pose, is_yardrat):
    X0 = Tx / _W_SC
    Y0 = Ty / (0.5 + 0.5 * _W_SC)
    Z = Tz / _H_SC

    # Athletic martial-artist V-taper waist
    taper = 1.0 - 0.16 * np.exp(-((Z - 8.95) / 2.20) ** 2)
    X = X0 / taper
    Y = Y0 / (taper * 0.88)

    trail = pose["sash_trail"]

    if is_yardrat:
        # 100% faithful to cid 62 Yardrat Goku pixel map:
        # Dark collar -> Royal-blue upper chest band -> Bright white/silver mid-chest band
        # with gold/tan center buckle -> Royal-blue hip sash with tan diagonal accents ->
        # Warm orange-ochre draped lower tunic skirt!
        d_tunic = sd_round_box(X, Y, Z, 0.0, 0.0, 10.05, 4.42, 3.30, 3.95, 1.15)
        # Prominent asymmetric white/silver right shoulder pauldron (-X) & blue left cap (+X)
        d_pad_r = sd_ellipsoid(X, Y, Z, -4.35, 0.05, 13.05, 1.85, 2.55, 1.55)
        d_pad_l = sd_ellipsoid(X, Y, Z,  4.15, 0.05, 12.95, 1.55, 2.35, 1.35)
        d_all = smin(d_tunic, np.minimum(d_pad_r, d_pad_l), 0.35)
        m_torso = d_all <= 0.0

        ndl, curv = sdf_light_and_crease(d_all)
        sv = ndl + 0.45 * np.clip(curv, -0.4, 0.3)
        c_white = cel_ramp_4(sv, *_WHITE_RAMP, 0.34, -0.04, -0.40)
        c_blue = cel_ramp_4(sv, *_BLUE_RAMP, 0.34, -0.04, -0.40)
        c_tan = cel_ramp_4(sv, *_TAN_RAMP, 0.34, -0.04, -0.40)
        c_org = cel_ramp_4(sv, *_GI_RAMP, 0.34, -0.04, -0.40)
        c_dark = cel_ramp_4(sv, *_DARK_RAMP, 0.34, -0.04, -0.40)

        tc = c_blue.copy()
        # Upper collar rim (dark navy/black)
        tc = np.where(Z >= 13.45, c_dark, tc)
        # Bright white/silver mid-chest armor band (Z 10.7..12.25, matching cid 62 S0/N0!)
        tc = np.where((Z >= 10.70) & (Z < 12.25), c_white, tc)
        # Center gold/tan chest buckle panel on front & back of white band
        m_buckle = (np.abs(X) < 1.30) & (Z >= 10.90) & (Z <= 12.00) & (np.abs(Y) > 2.35)
        tc = np.where(m_buckle, np.where(ndl > 0.1, P["GOLD_HI"], P["TAN_HI"]), tc)
        # Royal-blue lower waist sash (Z 9.05..10.70) with crisp borders
        tc = np.where((Z >= 9.05) & (Z < 10.70), c_blue, tc)
        tc = np.where((np.abs(Z - 10.70) < 0.22) | (np.abs(Z - 9.05) < 0.22), P["BLUE_DEEP"], tc)
        # Diagonal tan/gold Yardrat sash trim across lower waist
        m_diag = (Z >= 7.80) & (Z <= 10.50) & (np.abs((Z - 9.35) + 0.45 * X) < 0.56) & (np.abs(Y) > 2.25)
        tc = np.where(m_diag, c_tan, tc)
        # Warm orange-ochre draped Yardrat lower hip skirt (Z < 9.05)
        tc = np.where(Z < 9.05, c_org, tc)
        tc = np.where(Z < 6.45, P["GI_ORG_DEEP"], tc)
        # Right white/silver shoulder pauldron (-X) vs left royal-blue shoulder armor (+X)
        m_rpad = (d_pad_r <= 0.15) & (X < -2.65) & (Z > 11.45)
        m_lpad = (d_pad_l <= 0.15) & (X > 2.65) & (Z > 11.55)
        tc = np.where(m_rpad, c_white, tc)
        tc = np.where(m_lpad, c_blue, tc)

        col = np.where(m_torso, tc, col)
        return col, m_torso

    # =========================================================================
    # CELL-SAGA TURTLE SCHOOL ORANGE GI (goku_base & goku_ssj)
    # =========================================================================
    # Royal-blue undershirt visible cleanly at V-neck & upper collar rim
    d_under = sd_round_box(X, Y, Z, 0.0, 0.0, 12.15, 4.10, 2.95, 2.15, 1.10)
    m_under = d_under <= 0.0
    col = np.where(m_under, _shade(d_under, _BLUE_RAMP, t=(0.34, -0.04, -0.38)), col)

    # Orange gi top with crisp V-neck opening & clean Cell-Saga back (NO white kanji circle!)
    d_gi = sd_round_box(X, Y, Z, 0.0, 0.0, 9.85, 4.42, 3.30, 3.85, 1.15)
    d_vneck = sd_ellipsoid(X, Y, Z, 0.0, -3.15, 13.05, 1.98, 1.55, 2.40)
    d_gi = np.maximum(d_gi, -d_vneck)
    # Subtle back-collar dip so blue undershirt rim peeks cleanly at the nape (matches 2D N f0!)
    d_bneck = sd_ellipsoid(X, Y, Z, 0.0, 2.95, 13.95, 2.10, 1.35, 1.05)
    d_gi = np.maximum(d_gi, -d_bneck)
    m_gi = d_gi <= 0.0

    gc = _shade(d_gi, _GI_RAMP, t=(0.36, -0.02, -0.38), curv_k=0.55)
    # Crisp diagonal gi lapel overlap crease crossing chest + V-neck rim accent
    m_lapel = (Y < -2.25) & (Z >= 9.05) & (Z <= 13.10) & (np.abs(X - (Z - 10.65) * 0.56) < 0.30)
    m_vrim = (Y < -2.25) & (Z >= 10.65) & (Z <= 13.45) & (np.abs(np.abs(X) - (Z - 10.30) * 0.62) < 0.28)
    # Subtle back shoulder-blade fold creases for 3D depth on clean orange back
    m_back_fold = (Y > 2.65) & (Z >= 9.30) & (Z <= 12.60) & (np.abs(np.abs(X) - 1.85) < 0.24)
    gc = np.where(m_lapel | m_vrim | (Z < 6.45), P["GI_ORG_DEEP"], gc)
    gc = np.where(m_back_fold, P["GI_ORG_SH"], gc)
    col = np.where(m_gi, gc, col)

    # Royal-blue waist sash (obi) + sculpted knot & two trailing dynamic sash ends!
    d_sash = sd_round_box(X, Y, Z, 0.0, 0.0, 8.55, 4.58, 3.50, 0.80, 0.35)
    # Compact sash knot on Goku's front-left hip (+X side)
    d_knot = sd_ellipsoid(X, Y, Z, 2.35, -3.35, 8.45, 0.95, 0.72, 0.85)
    # Two short ribbon-like sash tails streaming backward with `sash_trail`
    t_back = 1.15 * trail
    t_lift = 0.75 * trail
    d_tail_a = sd_bezier_spike(
        X, Y, Z,
        (2.45, -3.15, 8.20),
        (2.85 + 0.35 * trail, -3.15 + 0.85 * t_back, 6.75 + 0.50 * t_lift),
        (3.15 + 0.55 * trail, -2.95 + 1.95 * t_back, 5.45 + 1.20 * t_lift),
        0.58, 0.46, 0.26, steps=6,
    )
    d_tail_b = sd_bezier_spike(
        X, Y, Z,
        (1.85, -3.20, 8.15),
        (1.95 + 0.25 * trail, -3.25 + 0.75 * t_back, 6.95 + 0.40 * t_lift),
        (2.15 + 0.45 * trail, -3.10 + 1.65 * t_back, 5.90 + 0.95 * t_lift),
        0.52, 0.42, 0.24, steps=6,
    )
    d_obi = smin(smin(d_sash, d_knot, 0.28), np.minimum(d_tail_a, d_tail_b), 0.22)
    m_sash = d_obi <= 0.0
    sa_c = _shade(d_obi, _BLUE_RAMP, t=(0.34, -0.02, -0.36))
    sa_c = np.where((d_sash <= 0.0) & ((Z < 7.95) | (Z > 9.15)), P["BLUE_DEEP"], sa_c)
    col = np.where(m_sash, sa_c, col)

    return col, (m_under | m_gi | m_sash)


def _paint_arms_and_hands(col, X, Y, Z, pose, is_yardrat):
    hand_mode = pose["hand_mode"]

    for arm_key, side in (("r_arm", -1.0), ("l_arm", 1.0)):
        sh, el, hd = pose[arm_key]
        s = (sh[0] * _W_SC, sh[1], sh[2] * _H_SC)
        e = (el[0] * _W_SC, el[1], el[2] * _H_SC)
        h = (hd[0] * _W_SC, hd[1], hd[2] * _H_SC)

        # Bare muscular arm base (or full armored sleeve for Yardrat right arm)
        d_up = sd_capsule(X, Y, Z, *s, *e, 1.38 * _W_SC, 1.18 * _W_SC)
        d_lo = sd_capsule(X, Y, Z, *e, *h, 1.18 * _W_SC, 1.06 * _W_SC)
        d_arm = smin(d_up, d_lo, 0.36)
        t_up = _along(X, Y, Z, s, e)
        t_lo = _along(X, Y, Z, e, h)

        if is_yardrat:
            # Right arm (-X): white/silver armored sleeve all the way to brown/tan wristband.
            # Left arm (+X): royal-blue upper sleeve + white forearm band + tan wristband.
            m_arm = d_arm <= 0.0
            ndl_a, _ = sdf_light_and_crease(d_arm)
            if side < 0:
                ac = cel_ramp_4(ndl_a, *_WHITE_RAMP, 0.34, -0.04, -0.40)
                # Subtle dark armor seam at elbow
                ac = np.where((t_up > 0.85) & (t_lo < 0.15), P["WHITE_DEEP"], ac)
            else:
                c_b = cel_ramp_4(ndl_a, *_BLUE_RAMP, 0.34, -0.04, -0.40)
                c_w = cel_ramp_4(ndl_a, *_WHITE_RAMP, 0.34, -0.04, -0.40)
                ac = np.where(t_lo > 0.20, c_w, c_b)
            # Chunky warm brown/tan Yardrat wristband (matches cid 62 pixel map!)
            wx = e[0] + (h[0] - e[0]) * 0.58
            wy = e[1] + (h[1] - e[1]) * 0.58
            wz = e[2] + (h[2] - e[2]) * 0.58
            d_wr = sd_capsule(X, Y, Z, wx, wy, wz, *h, 1.26 * _W_SC, 1.22 * _W_SC)
            m_wr = d_wr <= 0.0
            wc = _shade(d_wr, _TAN_RAMP, t=(0.34, -0.04, -0.40))
            col = np.where(m_arm, ac, col)
            col = np.where(m_wr, wc, col)
        else:
            # Bare muscular forearms + royal-blue wristband + short blue undershirt sleeve
            # peeking under subtle orange gi shoulder cap!
            m_bare = d_arm <= 0.0
            fc = _shade(d_arm, _SKIN_RAMP, t=(0.34, -0.04, -0.40))
            col = np.where(m_bare, fc, col)

            # Chunky royal-blue wristband above the fist
            wx = e[0] + (h[0] - e[0]) * 0.55
            wy = e[1] + (h[1] - e[1]) * 0.55
            wz = e[2] + (h[2] - e[2]) * 0.55
            d_wr = sd_capsule(X, Y, Z, wx, wy, wz, *h, 1.28 * _W_SC, 1.22 * _W_SC)
            m_wr = d_wr <= 0.0
            wc = _shade(d_wr, _BLUE_RAMP, t=(0.34, -0.04, -0.38))
            col = np.where(m_wr, wc, col)

            # Short royal-blue undershirt sleeve on upper arm
            mx = s[0] + (e[0] - s[0]) * 0.72
            my = s[1] + (e[1] - s[1]) * 0.72
            mz = s[2] + (e[2] - s[2]) * 0.72
            d_sl = sd_capsule(X, Y, Z, *s, mx, my, mz, 1.54 * _W_SC, 1.38 * _W_SC)
            m_sl = d_sl <= 0.0
            sc = _shade(d_sl, _BLUE_RAMP, t=(0.34, -0.04, -0.38))
            # Orange gi shoulder cap overlapping top of blue sleeve
            sc = np.where(t_up < 0.26, _shade(d_sl, _GI_RAMP, t=(0.36, -0.02, -0.38)), sc)
            cuff_d = np.sqrt((X - mx) ** 2 + (Y - my) ** 2 + (Z - mz) ** 2)
            sc = np.where(cuff_d < 1.50, P["BLUE_DEEP"], sc)
            col = np.where(m_sl, sc, col)

        # Sculpted hand (fist, open palm for ki blast/cheer, or cupped for Kamehameha)
        if hand_mode == "open":
            d_hand = sd_round_box(X, Y, Z, *h, 1.32 * _W_SC, 0.92 * _W_SC, 1.40 * _W_SC, 0.52)
        elif hand_mode == "cup":
            d_hand = sd_ellipsoid(X, Y, Z, *h, 1.34 * _W_SC, 1.15 * _W_SC, 1.34 * _W_SC)
        else:
            d_fist = sd_round_box(X, Y, Z, *h, 1.24 * _W_SC, 1.24 * _W_SC, 1.24 * _W_SC, 0.68)
            d_thumb = sd_ellipsoid(
                X, Y, Z,
                h[0] - side * 0.72 * _W_SC, h[1] - 0.58, h[2] + 0.35,
                0.62 * _W_SC, 0.62 * _W_SC, 0.66 * _W_SC,
            )
            d_hand = smin(d_fist, d_thumb, 0.24)
        m_hand = d_hand <= 0.0
        col = np.where(m_hand, _shade(d_hand, _SKIN_RAMP, t=(0.34, -0.04, -0.42)), col)

    return col


def _paint_head_and_face(col, Hx, Hy, Hz, is_ssj, expr):
    d_skull = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.15, 20.4, 5.48, 5.16, 5.22)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.78, 17.45, 5.38, 5.05, 2.85)
    d_chin = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.28, 15.65, 3.82, 3.82, 1.45)
    d_head = smin(smin(d_skull, d_cheeks, 0.88), d_chin, 0.68)

    # Crisp anime nose readable in profile
    d_nose = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.78, 17.20, 0.72, 0.74, 0.58)
    d_head = smin(d_head, d_nose, 0.34)

    d_ear_l = sd_ellipsoid(Hx, Hy, Hz, -5.75, 0.25, 17.65, 1.15, 1.32, 1.70)
    d_ear_r = sd_ellipsoid(Hx, Hy, Hz,  5.75, 0.25, 17.65, 1.15, 1.32, 1.70)
    d_ears = np.minimum(d_ear_l, d_ear_r)
    d_head_all = smin(d_head, d_ears, 0.22)
    m_head = d_head_all <= 0.0

    s_hi, s_mid, s_sh, s_deep = _SKIN_RAMP
    ndl_h, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    head_col = cel_ramp_4(ndl_h, s_hi, s_mid, s_sh, s_deep, t_hi=0.52, t_mid=0.08, t_sh=-0.28)
    # Bright front face plane + gentle hairline shading (no harsh headband!) + crisp jawline shadow
    head_col = np.where((Hy < -4.1) & (Hz >= 16.3) & (Hz <= 20.6) & (Hx < 2.6) & (Hx > -4.3), s_hi, head_col)
    head_col = np.where((Hy < -3.6) & (Hz >= 20.75) & (Hz <= 21.5) & (np.abs(Hx) < 4.4), s_mid, head_col)
    head_col = np.where((Hz < 15.65) & (Hy > -4.6), s_sh, head_col)
    head_col = np.where((Hz < 15.05) & (Hy > -3.4), s_deep, head_col)
    head_col = np.where((Hy < -5.2) & (np.abs(Hx) < 0.75) & (Hz >= 16.4) & (Hz <= 16.85), s_sh, head_col)

    m_ear_zone = (np.abs(Hx) > 5.20) & (d_ears <= 0.15)
    head_col = np.where(m_ear_zone, P["SKIN_EAR"], head_col)
    head_col = np.where(m_ear_zone & (Hy < 0.1) & (np.abs(Hz - 17.55) < 0.85) & (np.abs(Hx) < 6.35), s_deep, head_col)
    head_col = np.where(m_ear_zone & (Hz > 18.25) & (Hy < 0.4), s_mid, head_col)

    # =========================================================================
    # WRAPPED ANIME EXPRESSIONS (survives 0°, 40°, AND 90° profile views!)
    # =========================================================================
    # Extend m_front slightly around temples (Hy < -2.65) so eyes & brows wrap cleanly into profile!
    m_front = m_head & (Hy < -2.65)
    m_mouth_zone = m_head & (Hy < -3.9)
    ax = np.abs(Hx)

    # Mouth
    if expr in ("shout", "hurt"):
        mx = Hx / 1.48
        mz = (Hz - 15.68) / 0.90
        m_mouth = m_mouth_zone & ((mx * mx + mz * mz) <= 1.0)
        head_col = np.where(m_mouth, P["SHOUT_IN"], head_col)
        head_col = np.where(m_mouth & (Hz >= 16.08), P["EYE_WHITE"], head_col)
    elif expr == "cheer":
        # Big joyful Goku grin!
        mx = Hx / 1.55
        mz = (Hz - 15.72) / 0.78
        m_mouth = m_mouth_zone & ((mx * mx + mz * mz) <= 1.0) & (Hz <= 16.10)
        head_col = np.where(m_mouth, P["EYE_WHITE"], head_col)
        head_col = np.where(m_mouth & (Hz < 15.42), P["SHOUT_IN"], head_col)
    elif expr == "ko":
        m_mouth = m_mouth_zone & (ax <= 0.98) & (np.abs(Hz - 15.65) < 0.30)
        head_col = np.where(m_mouth, P["BLINK_LASH"], head_col)
    elif is_ssj or expr == "fierce":
        m_mouth = m_mouth_zone & (ax <= 1.25) & (np.abs(Hz - 15.72) < 0.28)
        head_col = np.where(m_mouth, P["MOUTH"], head_col)
    else:
        # Warm confident martial-artist Goku half-smile
        m_mouth = m_mouth_zone & (ax <= 1.20) & (np.abs(Hz - (15.68 + 0.14 * Hx * Hx)) < 0.30)
        head_col = np.where(m_mouth, P["MOUTH"], head_col)

    brow_c = P["SSJ_DEEP"] if is_ssj else P["EYE_BROW"]

    # Eyes
    if expr == "blink":
        lash_z = 17.35 + 0.14 * (ax - 2.35) ** 2
        m_lash = m_front & (ax >= 1.05) & (ax <= 3.95) & (np.abs(Hz - lash_z) < 0.32)
        brow_z = 19.65 - 0.08 * (ax - 2.30) ** 2
        m_brow = m_front & (ax >= 0.95) & (ax <= 4.00) & (np.abs(Hz - brow_z) < 0.30)
        head_col = np.where(m_lash, P["BLINK_LASH"], head_col)
        head_col = np.where(m_brow, brow_c, head_col)
    elif expr in ("hurt", "ko"):
        w_top = 18.10 + 0.44 * (ax - 1.35)
        w_bot = 18.10 - 0.44 * (ax - 1.35)
        m_wince = m_front & (ax >= 1.15) & (ax <= 3.85) & ((np.abs(Hz - w_top) < 0.34) | (np.abs(Hz - w_bot) < 0.34))
        head_col = np.where(m_wince, brow_c, head_col)
    else:
        fierce = is_ssj or (expr in ("fierce", "shout"))
        if fierce:
            brow_z = 19.25 + 0.36 * (ax - 1.50)
            m_brow = m_front & (ax >= 0.85) & (ax <= 4.15) & (Hz >= brow_z - 0.46) & (Hz <= brow_z + 0.38)
            ex = (ax - 2.42) / 1.48
            ez = (Hz - 17.95) / 1.38
            m_eye = m_front & ((ex * ex + ez * ez) <= 1.04) & (Hz < brow_z - 0.10)
        elif expr == "cheer":
            brow_z = 19.95 - 0.10 * (ax - 2.35) ** 2
            m_brow = m_front & (ax >= 0.95) & (ax <= 4.05) & (Hz >= brow_z - 0.42) & (Hz <= brow_z + 0.34)
            ex = (ax - 2.40) / 1.46
            ez = (Hz - 18.15) / 1.62
            m_eye = m_front & ((ex * ex + ez * ez) <= 1.04) & (Hz < brow_z - 0.12)
        else:
            # Classic Base Goku determined-friendly eyes wrapping smoothly to the temples!
            brow_z = 19.65 + 0.08 * (ax - 2.20) - 0.06 * (ax - 2.20) ** 2
            m_brow = m_front & (ax >= 0.90) & (ax <= 4.10) & (Hz >= brow_z - 0.46) & (Hz <= brow_z + 0.36)
            ex = (ax - 2.40) / 1.48
            ez = (Hz - 18.08) / 1.56
            m_eye = m_front & ((ex * ex + ez * ez) <= 1.04) & (Hz < brow_z - 0.12)

        # Pupil / Iris positioned slightly inward + wrapped visibly into profile!
        px = (ax - 2.02) / 0.88
        pz = (Hz - 18.02) / 1.24
        m_pupil = m_eye & ((px * px + pz * pz) <= 1.0)
        m_spark = m_pupil & (ax >= 2.15) & (ax <= 2.68) & (Hz >= 18.55) & (Hz <= 19.05)

        head_col = np.where(m_eye, P["EYE_WHITE"], head_col)
        head_col = np.where(m_eye & (Hz < 17.05), P["EYE_WHITE_S"], head_col)
        if is_ssj:
            # Vivid emerald-teal SSJ iris (clearly visible front, 40°, AND profile!)
            m_iris = m_eye & (((ax - 2.12) / 1.04) ** 2 + ((Hz - 17.98) / 1.26) ** 2 <= 1.0)
            head_col = np.where(m_iris, P["EYE_SSJ"], head_col)
            m_core = m_eye & (((ax - 1.96) / 0.44) ** 2 + ((Hz - 18.00) / 0.70) ** 2 <= 1.0)
            head_col = np.where(m_core, P["EYE_PUPIL"], head_col)
        else:
            head_col = np.where(m_pupil, P["EYE_PUPIL"], head_col)
        if not fierce:
            head_col = np.where(m_spark, P["EYE_SPARK"], head_col)
        head_col = np.where(m_brow, brow_c, head_col)

    col = np.where(m_head, head_col, col)
    return col, m_head, d_ears


def _bend_spike(p0, p1, p2, hair_wind):
    """Bend only the free tips of tall hair spikes during flight or sprint."""
    pitch, flutter = hair_wind
    if pitch == 0.0 and flutter == 0.0:
        return p0, p1, p2
    if p2[2] < 21.0 and p2[1] < 2.0:
        return p0, p1, p2
    strength = max(0.0, min(1.0, (p2[2] - 20.0) / 11.0))
    drift = (
        1.15 * flutter * strength,
        2.35 * pitch * strength,
        (-0.85 * pitch + 0.40 * abs(flutter)) * strength,
    )
    p1_b = tuple(a + 0.35 * d for a, d in zip(p1, drift, strict=True))
    p2_b = tuple(a + d for a, d in zip(p2, drift, strict=True))
    return p0, p1_b, p2_b


def _paint_hair(col, Hx, Hy, Hz, is_ssj, m_head, d_ears, m_torso, Ty, hair_wind):
    d_face_open = sd_ellipsoid(Hx, Hy, Hz, 0.0, -3.15, 17.55, 6.85, 4.45, 3.55)
    d_ear_open = np.minimum(
        sd_ellipsoid(Hx, Hy, Hz, -5.85, -0.1, 17.45, 2.15, 2.35, 2.15),
        sd_ellipsoid(Hx, Hy, Hz,  5.85, -0.1, 17.45, 2.15, 2.35, 2.15),
    )

    if is_ssj:
        # =====================================================================
        # SUPER SAIYAN GOKU HAIR (tall blazing upward flame spikes + brow locks)
        # =====================================================================
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.78, 22.85, 6.42, 5.95, 5.15)
        d_v_notch = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.20, 21.45, 2.35, 2.55, 2.55)
        d_cap = np.maximum(np.maximum(np.maximum(d_dome, -d_face_open), -d_v_notch), -d_ear_open)
        spikes = [
            # Tall blazing central & upper crown flames
            (( 0.0,  0.5, 26.2), ( 0.2,  1.3, 30.6), ( 0.4,  2.1, 34.0), 2.60, 1.52, 0.26),
            ((-2.4,  0.5, 25.6), (-4.6,  1.2, 29.4), (-6.4,  1.9, 32.4), 2.40, 1.42, 0.26),
            (( 2.4,  0.5, 25.6), ( 4.6,  1.2, 29.4), ( 6.4,  1.9, 32.4), 2.40, 1.42, 0.26),
            # Mid-upper side flames sweeping up-outward
            ((-4.3,  0.6, 23.6), (-7.0,  1.1, 26.0), (-8.8,  1.6, 27.6), 2.25, 1.32, 0.26),
            (( 4.3,  0.6, 23.6), ( 7.0,  1.1, 26.0), ( 8.8,  1.6, 27.6), 2.25, 1.32, 0.26),
            # Lower side flare spikes
            ((-4.8,  0.6, 21.2), (-6.9,  0.9, 21.6), (-8.1,  1.1, 20.8), 1.95, 1.15, 0.26),
            (( 4.8,  0.6, 21.2), ( 6.9,  0.9, 21.6), ( 8.1,  1.1, 20.8), 1.95, 1.15, 0.26),
            # Rear blazing layered flame spikes (dramatic profile & back view!)
            (( 0.0,  2.7, 25.6), ( 0.0,  5.5, 28.8), ( 0.0,  7.6, 31.2), 2.55, 1.48, 0.28),
            ((-2.7,  2.9, 24.6), (-4.8,  5.4, 27.0), (-6.4,  6.9, 28.6), 2.25, 1.28, 0.26),
            (( 2.7,  2.9, 24.6), ( 4.8,  5.4, 27.0), ( 6.4,  6.9, 28.6), 2.25, 1.28, 0.26),
            (( 0.0,  3.8, 22.0), ( 0.0,  6.4, 22.0), ( 0.0,  8.1, 20.8), 2.40, 1.42, 0.28),
            ((-2.8,  3.6, 20.8), (-4.5,  5.5, 20.2), (-5.6,  6.6, 19.0), 1.95, 1.15, 0.26),
            (( 2.8,  3.6, 20.8), ( 4.5,  5.5, 20.2), ( 5.6,  6.6, 19.0), 1.95, 1.15, 0.26),
            # Iconic parted golden forehead bangs + sharp central V-forelock!
            ((-1.6, -3.2, 24.8), (-3.1, -4.9, 23.2), (-3.9, -5.0, 20.7), 1.48, 0.96, 0.24),
            (( 1.6, -3.2, 24.8), ( 3.1, -4.9, 23.2), ( 3.9, -5.0, 20.7), 1.48, 0.96, 0.24),
            (( 0.0, -3.0, 25.5), ( 0.0, -5.1, 24.2), ( 0.0, -5.6, 21.6), 1.38, 0.88, 0.24),
            # Sideburns framing temples
            ((-4.8, -1.4, 20.4), (-5.1, -1.5, 18.8), (-4.8, -1.3, 17.4), 1.02, 0.70, 0.24),
            (( 4.8, -1.4, 20.4), ( 5.1, -1.5, 18.8), ( 4.8, -1.3, 17.4), 1.02, 0.70, 0.24),
        ]
        blend = 0.34
    else:
        # =====================================================================
        # BASE GOKU ICONIC ASYMMETRIC HAIR (4 right/-X spikes, 3 left/+X spikes)
        # Verified directly against cid 60 S/N/W/E pixel maps!
        # =====================================================================
        d_dome = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.75, 22.65, 6.32, 5.95, 5.18)
        d_v_notch = sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.20, 21.40, 2.35, 2.55, 2.55)
        d_cap = np.maximum(np.maximum(np.maximum(d_dome, -d_face_open), -d_v_notch), -d_ear_open)
        spikes = [
            # --- Goku's RIGHT side (-X, viewer's left from South): 4 iconic spikes ---
            # 1. High upper-right crown spike sweeping up-left (matches S/N y=0..2 asymmetry!)
            ((-1.0,  0.5, 26.2), (-2.6,  0.9, 29.3), (-4.2,  1.3, 31.3), 2.48, 1.45, 0.30),
            # 2. Big sweeping mid-upper right spike
            ((-3.6,  0.5, 24.8), (-6.8,  0.8, 25.8), (-9.6,  1.0, 24.7), 2.45, 1.52, 0.30),
            # 3. Big sweeping mid-lower right spike
            ((-4.2,  0.7, 21.8), (-7.2,  0.9, 21.4), (-9.4,  1.0, 19.6), 2.25, 1.38, 0.30),
            # 4. Lower jaw/neck right spike tucking under ear
            ((-4.4,  1.2, 19.4), (-6.5,  1.4, 18.8), (-7.9,  1.4, 17.4), 1.88, 1.12, 0.28),

            # --- Goku's LEFT side (+X, viewer's right from South): 3 iconic spikes ---
            # 1. Upper-left sweeping spike
            (( 3.3,  0.5, 25.2), ( 6.3,  0.8, 26.4), ( 9.1,  1.0, 25.5), 2.38, 1.48, 0.30),
            # 2. Mid-left sweeping spike
            (( 4.2,  0.6, 22.4), ( 7.0,  0.8, 22.1), ( 9.0,  1.0, 20.6), 2.20, 1.36, 0.30),
            # 3. Lower-left nape spike
            (( 4.3,  1.0, 19.8), ( 6.5,  1.1, 19.2), ( 7.9,  1.1, 17.8), 1.88, 1.12, 0.28),

            # --- Full central-upper dome & asymmetric crown sweep (no bunny-ear V-gap!) ---
            ((-0.2,  0.5, 26.0), (-0.8,  0.9, 28.8), (-1.4,  1.2, 30.8), 2.65, 1.55, 0.32),
            (( 1.2,  0.7, 25.8), ( 2.8,  1.1, 28.4), ( 4.4,  1.5, 30.0), 2.28, 1.35, 0.30),

            # --- Dramatic profile & back spikes ---
            (( 0.0,  2.7, 25.4), (-0.4,  5.4, 27.8), (-0.6,  7.7, 29.0), 2.48, 1.45, 0.28),
            (( 0.0,  3.9, 22.2), ( 0.0,  6.5, 21.8), ( 0.0,  8.3, 20.3), 2.42, 1.45, 0.30),
            ((-2.8,  3.6, 22.2), (-4.9,  5.7, 21.8), (-6.3,  6.9, 20.5), 2.12, 1.25, 0.28),
            (( 2.8,  3.6, 22.2), ( 4.9,  5.7, 21.8), ( 6.3,  6.9, 20.5), 2.12, 1.25, 0.28),
            (( 0.0,  4.0, 19.2), ( 0.0,  5.6, 18.3), ( 0.0,  6.5, 17.0), 2.10, 1.25, 0.30),

            # --- Iconic parted forehead bangs (profile-readable forward tuft + eye-clear arches!) ---
            ((-1.5, -3.2, 24.4), (-2.9, -4.8, 22.8), (-3.8, -5.0, 20.6), 1.48, 0.96, 0.26),
            (( 1.6, -3.2, 24.4), ( 3.0, -4.8, 22.8), ( 3.9, -5.0, 20.6), 1.48, 0.96, 0.26),
            ((-1.8, -2.0, 25.5), (-3.1, -4.7, 25.3), (-3.7, -6.6, 24.3), 1.65, 1.05, 0.26),
            (( 1.9, -2.0, 25.5), ( 3.2, -4.7, 25.3), ( 3.8, -6.6, 24.3), 1.65, 1.05, 0.26),
            # Sideburns framing temples
            ((-4.8, -1.4, 20.4), (-5.1, -1.5, 18.8), (-4.8, -1.3, 17.4), 1.02, 0.70, 0.24),
            (( 4.8, -1.4, 20.4), ( 5.1, -1.5, 18.8), ( 4.8, -1.3, 17.4), 1.02, 0.70, 0.24),
        ]
        blend = 0.40

    d_hair = d_cap.copy()
    for p0, p1, p2, r0, r1, r2 in spikes:
        bp0, bp1, bp2 = _bend_spike(p0, p1, p2, hair_wind)
        d_s = sd_bezier_spike(Hx, Hy, Hz, bp0, bp1, bp2, r0, r1, r2, steps=9)
        d_hair = smin(d_hair, d_s, blend)

    # Seen from behind the drawing has no skin between hair and collar: the
    # hair closes over the back of the skull and the neck, behind the ears. The
    # golden hair lies close and tapers to one point, the black one ends broad.
    if is_ssj:
        d_nape = sd_ellipsoid(Hx, Hy, Hz, 0.0, 0.9, 17.9, 5.55, 4.35, 3.75)
        tips = ((-2.3, 1.5, 15.5), (0.0, 1.75, 14.0), (2.3, 1.5, 15.5))
        out_y = 3.9
    else:
        d_nape = sd_ellipsoid(Hx, Hy, Hz, 0.0, 1.0, 17.3, 5.65, 4.7, 4.1)
        tips = ((-3.3, 1.9, 14.3), (0.0, 1.9, 13.9), (3.3, 1.9, 14.3))
        out_y = 4.5
    for tip_x, thick, end_z in tips:
        d_tip = sd_bezier_spike(Hx, Hy, Hz, (tip_x, out_y - 0.6, 18.6), (tip_x * 1.05, out_y, 16.2),
                                (tip_x * 1.1, out_y - 0.4, end_z), thick, thick * 0.75, 0.45, steps=6)
        d_nape = smin(d_nape, d_tip, 0.35)
    d_hair = smin(d_hair, np.maximum(d_nape, 1.35 - Hy), 0.25)

    m_ear_prot = (d_ears <= 0.1) & (Hy < 1.0) & (Hz < 19.3)
    m_hair = (d_hair <= 0.0) & ~m_ear_prot & ~(m_head & (Hy < -2.25) & (Hz < 20.4))
    m_hair = m_hair & ~(m_torso & (Ty < 3.0))

    # Surface masks & high-contrast anime cel shading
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
        elev_bias = np.clip((Hz - 24.5) / 9.5, -0.46, 0.24)
        sv = shade_val + elev_bias
        hair_col = cel_ramp_4(sv, P["SSJ_HI"], P["SSJ_BASE"], P["SSJ_SH"], P["SSJ_DEEP"], 0.94, 0.18, -0.22)
        hair_col = np.where(((Hz < 21.2) & (Hy < 1.35)) | ((Hz < 22.8) & (Hy < -3.2)), P["SSJ_DEEP"], hair_col)
        # Dark flames with a few bright edges run down to the collar at the back.
        flame = np.mod(Hx + 0.55 * np.sin(Hz * 0.9), 2.6)
        rear = (Hy >= 1.35) & (Hz < 22.5)
        hair_col = np.where(rear, np.where(flame < 1.6, P["SSJ_SH"], P["SSJ_DEEP"]), hair_col)
        hair_col = np.where(rear & (flame < 0.55) & (Hz > 16.5), P["SSJ_BASE"], hair_col)
        hair_col = np.where((Hz >= 30.2) & m_surf & (ndl > 0.28), P["SSJ_HI"], hair_col)
        hi, hi_b = P["SSJ_HI"], P["SSJ_HI_B"]
    else:
        hair_col = np.full(Hx.shape, P["HAIR_BASE"], dtype=np.uint8)
        m_dark = (shade_val < -0.22) | ((Hz < 16.0) & (Hy < 4.5)) | ((Hz < 20.4) & (Hy < -3.6))
        hair_col = np.where(m_dark, P["HAIR_DEEP"], hair_col)
        hair_col = np.where(m_surf & (shade_val > 0.78) & (Hz >= 22.8), P["HAIR_MID"], hair_col)
        hi, hi_b = P["HAIR_HI"], P["HAIR_HI_B"]

    # Crisp broken glossy anime hair-strand highlights
    front_sheen = (
        m_surf & (Hy < -1.8) & (np.abs(Hx) < 4.4)
        & (
            ((np.abs((Hx + 2.45) + 0.28 * (Hz - 24.4)) < 0.52) & (Hz >= 23.5) & (Hz <= 25.5))
            | ((np.abs(Hx - 0.15) < 0.45) & (Hz >= 24.1) & (Hz <= 26.1))
            | ((np.abs((Hx - 2.60) - 0.28 * (Hz - 24.4)) < 0.52) & (Hz >= 23.5) & (Hz <= 25.5))
        )
    )
    side_sheen = (
        m_surf & (np.abs(Hx) >= 3.6) & (np.abs(Hx) <= 6.5)
        & (
            ((np.abs(Hy + 1.65) < 0.48) & (Hz >= 22.8) & (Hz <= 24.8))
            | ((np.abs(Hy - 0.65) < 0.48) & (Hz >= 23.1) & (Hz <= 25.0))
        )
    )
    back_crown = (
        m_surf & (Hy > 1.5) & (np.abs(Hx) < 3.8)
        & (
            ((np.abs((Hx + 1.75) + 0.25 * (Hz - 26.0)) < 0.55) & (Hz >= 24.8) & (Hz <= 27.0))
            | ((np.abs((Hx - 1.45) - 0.25 * (Hz - 26.0)) < 0.55) & (Hz >= 24.8) & (Hz <= 27.0))
        )
    )
    hair_col = np.where(front_sheen | side_sheen, hi, hair_col)
    hair_col = np.where(back_crown & top_exp, hi, hair_col)
    hair_col = np.where(back_crown & rear_exp & ~top_exp, hi_b, hair_col)

    return np.where(m_hair, hair_col, col)


def _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, is_ssj):
    # 1. Kinetic 3D strike crescent arc (punch, kick)
    if pose["slash_arc"] is not None:
        p0, p1, p2, r0, r1, r2, cmode = pose["slash_arc"]
        sp0 = (p0[0] * _W_SC, p0[1], p0[2] * _H_SC)
        sp1 = (p1[0] * _W_SC, p1[1], p1[2] * _H_SC)
        sp2 = (p2[0] * _W_SC, p2[1], p2[2] * _H_SC)
        d_arc = sd_bezier_spike(X, Y, Z, sp0, sp1, sp2, r0, r1, r2, steps=12)
        m_arc = (d_arc <= 0.0) & (col == 0)
        outer_c = P["KI_CYAN"] if cmode == "cyan" else (P["ARC_GOLD"] if cmode == "gold" else P["ARC_MID"])
        col = np.where(m_arc, np.where(d_arc <= -0.22, P["ARC_HI"], outer_c), col)

    # 2. Compact Ki glow right between/in front of palms (kame_charge, ki_blast, solar_flare)
    if pose["ki_spark"] is not None and pose["ki_spark"][3] > 0.0:
        kx, ky, kz, kr = pose["ki_spark"]
        kx *= _W_SC
        kz *= _H_SC
        d_ki = np.sqrt((X - kx) ** 2 + (Y - ky) ** 2 + (Z - kz) ** 2)
        m_ki = d_ki <= kr
        ki_outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        col = np.where(m_ki, np.where(d_ki <= kr * 0.56, P["KI_CORE"], ki_outer), col)

    # 3. Crisp anime startled / impact marks near top-right of head (hurt_0, hurt_1, exert_1)
    if pose["marks"]:
        # Clean bold angled white energy ticks off the crown (intentional floating FX matching 2D!)
        d_m1 = sd_capsule(Hx, Hy, Hz, 6.0, -0.5, 29.4, 7.8, -0.5, 31.4, 0.58, 0.42)
        d_m2 = sd_capsule(Hx, Hy, Hz, 7.0, -0.5, 26.8, 8.9, -0.5, 27.6, 0.54, 0.40)
        d_marks = np.minimum(d_m1, d_m2)
        if pose["marks"] >= 2:
            d_m3 = sd_capsule(Hx, Hy, Hz, -6.3, -0.5, 29.2, -8.1, -0.5, 31.0, 0.56, 0.42)
            d_marks = np.minimum(d_marks, d_m3)
        col = np.where((d_marks <= 0.0) & (col == 0), P["ARC_HI"], col)

    # 4. Ground-anchored flared power-up ki flame tongues for transform_1 / transform_2
    # Anchored right at Goku's planted boots so every voxel is cleanly 6-connected!
    if pose["aura_wisps"]:
        aura_outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        w, h = _W_SC, _H_SC
        wisps = [
            ((-3.6 * w, 0.2, 1.0), (-7.6 * w, 0.8, 8.5 * h), (-6.8 * w, 1.2, 18.0 * h), 1.65, 1.05, 0.36),
            (( 3.6 * w, 0.2, 1.0), ( 7.6 * w, 0.8, 9.0 * h), ( 6.8 * w, 1.2, 18.8 * h), 1.65, 1.05, 0.36),
            ((-2.8 * w, 1.5, 2.2), (-5.2 * w, 3.8, 12.0 * h), (-3.8 * w, 4.4, 21.5 * h), 1.45, 0.88, 0.34),
            (( 2.8 * w, 1.5, 2.2), ( 5.2 * w, 3.8, 12.0 * h), ( 3.8 * w, 4.4, 21.5 * h), 1.45, 0.88, 0.34),
            (( 0.0,     2.6, 5.2), ( 0.2 * w, 5.5, 14.2 * h), ( 0.0,     5.4, 23.5 * h), 1.45, 0.82, 0.34),
        ]
        d_aura = np.full_like(X, 1e6)
        for fp0, fp1, fp2, r0, r1, r2 in wisps:
            d_aura = np.minimum(d_aura, sd_bezier_spike(X, Y, Z, fp0, fp1, fp2, r0, r1, r2, steps=9))
        m_aura = (d_aura <= 0.0) & (col == 0)
        col = np.where(m_aura, np.where(d_aura <= -0.35, P["KI_CORE"], aura_outer), col)

    # 5. Instant Transmission warp speed lines (intentional FX streaks on `it_warp`)
    if pose["warp_streaks"]:
        aura_outer = P["KI_GOLD"] if is_ssj else P["KI_CYAN"]
        streaks = [
            ((-5.4, 1.5, 6.0), (-6.0, 4.5, 13.5), (-5.4, 7.5, 22.5), 0.52, 0.68, 0.40),
            (( 5.4, 1.5, 6.5), ( 6.0, 4.5, 14.0), ( 5.4, 7.5, 23.0), 0.52, 0.68, 0.40),
            (( 0.0, 2.5, 4.5), ( 0.0, 5.8, 13.5), ( 0.0, 8.8, 24.5), 0.54, 0.70, 0.40),
        ]
        d_st = np.full_like(X, 1e6)
        for sp0, sp1, sp2, r0, r1, r2 in streaks:
            d_st = np.minimum(d_st, sd_bezier_spike(X, Y, Z, sp0, sp1, sp2, r0, r1, r2, steps=8))
        m_st = (d_st <= 0.0) & (col == 0)
        col = np.where(m_st, np.where(d_st <= -0.18, P["KI_CORE"], aura_outer), col)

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

    # Ensure strictly >= 1 voxel empty border on -X, +X, -Y, +Y, and +Z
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
    """Build 2x sculpted voxel grid col[z, y, x] (uint8) for a Goku form & pose."""
    if form_name not in FORMS:
        raise ValueError(f"Unknown Goku form: {form_name!r} (expected one of {sorted(FORMS)})")
    if pose_name not in POSES:
        raise ValueError(f"Unknown Goku pose: {pose_name!r}")

    is_ssj = form_name == "goku_ssj"
    is_yardrat = form_name == "goku_yardrat"
    pose = POSES[pose_name]

    gx, gy, gz = pose["grid_pad"]
    sx = int(gx + 10)
    sy = int(gy + 10)
    sz = int(gz + (10 if is_ssj else 6))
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
        torso_pivot_w = (to[0], to[1] + 0.5, 11.4 + to[2])
    elif pose["ko_flat"]:
        torso_pivot_w = (to[0], to[1] + 0.5, 3.05 + to[2])
    else:
        torso_pivot_w = (to[0], to[1], 10.5 * _H_SC + to[2])
    torso_local_p = (0.0, 0.0, 10.5 * _H_SC)
    Tx, Ty, Tz = _inv_transform(X, Y, Z, torso_pivot_w, t_rot, torso_local_p)

    neck_rel_w = _fwd_rotate((0.0, 0.0, (14.4 - 10.5) * _H_SC), t_rot)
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
    Hx, Hy, Hz = _inv_transform(X, Y, Z, head_pivot_w, pose["head_rot"], (0.0, 0.0, 14.4))

    # 2. Legs & Boots
    col = _paint_legs_and_boots(col, X, Y, Z, pose, is_yardrat)

    # 3. Torso & Outfit (Gi + Obi + Tails, or Yardrat Banded Tunic + Pauldrons)
    col, m_torso = _paint_torso_and_outfit(col, Tx, Ty, Tz, pose, is_yardrat)

    # 4. Arms, Sleeves, Wristbands & Hands
    col = _paint_arms_and_hands(col, X, Y, Z, pose, is_yardrat)

    # 5. Neck (deep under-chin anchor)
    d_neck = sd_capsule(Tx, Ty, Tz, 0.0, 0.0, 13.0 * _H_SC, 0.0, -0.1, 15.2 * _H_SC, 1.72 * _W_SC, 1.62 * _W_SC)
    col = np.where((d_neck <= 0.0) & ~m_torso, P["SKIN_DEEP"], col)

    # 6. Head, Face, Ears & Wrapped Expressions
    col, m_head, d_ears = _paint_head_and_face(col, Hx, Hy, Hz, is_ssj, pose["expr"])

    # 7. Iconic Sculpted Hair (Base Asymmetric / SSJ Upward Flames + Dynamic Wind)
    col = _paint_hair(col, Hx, Hy, Hz, is_ssj, m_head, d_ears, m_torso, Ty, pose["hair_wind"])

    # 8. Kinetic Strike Arcs, Tight Palm Ki, Startled Marks & Transform Wisps
    col = _paint_effects(col, X, Y, Z, Hx, Hy, Hz, pose, is_ssj)

    return _crop_symmetric(col)
