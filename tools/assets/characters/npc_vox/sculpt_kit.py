#!/usr/bin/env python3
"""Shared rig and SDF sculpting kit for android and villain models.

`Rig` retargets chibi hero poses in npc_vox.poses to larger/adult proportions via
scale `G`, leg/arm multipliers (`leg_k`, `arm_k`), and head scale `head_k`.
"""
import math

import numpy as np

from npc_vox.palette import P
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import (
    cel_ramp_4,
    clean_isolated,
    sd_capsule,
    sd_ellipsoid,
    sdf_light_and_crease,
    smin,
)

VOX = 0.50  # world units per voxel (the packs' scale=0.50: 2 voxels per GBA pixel)
STAND_LEG = 7.80 - 2.55  # hip-to-ankle drop of the rig's idle stance


def ramp(*names):
    return tuple(P[n] for n in names)


RAMPS = {
    "skin":     ramp("SKIN_HI", "SKIN_MID", "SKIN_SHADE", "SKIN_DEEP"),
    "flesh":    ramp("FLESH_HI", "SKIN_MID", "FLESH_SH", "SKIN_DEEP"),  # large bare areas: bald heads
    "skin_w":   ramp("SKIN_W_HI", "SKIN_W_MID", "SKIN_W_SHADE", "SKIN_W_DEEP"),
    "pale":     ramp("WHITE_HI", "NG_2", "NG_3", "NG_5"),
    "black":    ramp("NG_6", "DARK_SH", "DARK_DEEP", "HAIR_DEEP"),
    "hair_blk": ramp("HAIR_HI", "HAIR_MID", "HAIR_BASE", "HAIR_DEEP"),
    "grey":     ramp("NG_2", "NG_3", "NG_4", "NG_6"),
    "metal":    ramp("WHITE_HI", "NG_1", "NG_3", "NG_5"),
    "white":    ramp("WHITE_HI", "WHITE_MID", "WHITE_SH", "WHITE_DEEP"),
    "a16":      ramp("A16_HI", "A16_MID", "A16_SH", "A16_DEEP"),
    "jeans":    ramp("JEAN_HI", "JEAN_MID", "JEAN_SH", "JEAN_DEEP"),
    "orange":   ramp("GINGER_HI", "GINGER_MID", "GINGER_SH", "GINGER_DEEP"),
    "brown":    ramp("BROWN_HI", "BROWN_MID", "BROWN_SH", "BROWN_DEEP"),
    "hat":      ramp("HAT_HI", "HAT_MID", "HAT_SH", "HAT_DEEP"),
    "red":      ramp("RED_HI", "RED_MID", "RED_SH", "RED_DEEP"),
    "green":    ramp("GREEN_HI", "GREEN_MID", "GREEN_SH", "GREEN_DEEP"),
    "cell":     ramp("CG_HI", "CG_MID", "CG_SH", "CG_DEEP"),
    "navy":     ramp("NAVY_HI", "NAVY_MID", "NAVY_SH", "NAVY_DEEP"),
    "cblue":    ramp("CB_HI", "CB_MID", "CB_SH", "CB_DEEP"),
    "sky":      ramp("SKY_HI", "CB_HI", "CB_MID", "CB_SH"),
    "pcell":    ramp("PC_HI", "PC_MID", "A16_SH", "A16_DEEP"),
    "fviolet":  ramp("FP_HI", "FP_MID", "FP_SH", "FP_DEEP"),
    "kcold":    ramp("FP_HI", "KC_MID", "FP_SH", "FP_DEEP"),
    "fwhite":   ramp("WHITE_HI", "FW_1", "FW_2", "FW_3"),
    "mint":     ramp("MINT_HI", "MINT_MID", "MINT_SH", "NAVY_SH"),
    "cpurp":    ramp("CP_HI", "CP_MID", "CP_SH", "CP_DEEP"),
    "gold":     ramp("GOLD_HI", "GOLD_MID", "GOLD_SH", "GOLD_DEEP"),
    "beard":    ramp("WHITE_HI", "NG_1", "NG_3", "NG_4"),
    "dome":     ramp("CYAN_HAIR_HI", "DOME_MID", "DOME_SH", "TEAL_DEEP"),
}


def shade(d, ramp4, t=(0.34, -0.04, -0.38), light=None, curv_k=0.0):
    """4-tone cel shading of an SDF's surface (the heroes' ramp thresholds)."""
    if light is None:
        ndl, curv = sdf_light_and_crease(d)
    else:
        ndl, curv = sdf_light_and_crease(d, light=light)
    sv = ndl + curv_k * np.clip(curv, -0.5, 0.3) if curv_k else ndl
    return cel_ramp_4(sv, *ramp4, *t)


def put(col, mask, colour):
    return np.where(mask, colour, col)


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


class Volume:
    """Paint a joint or armour piece in its own bounds at two voxels per pixel."""

    def __init__(self, shape):
        self.col = np.zeros(shape, dtype=np.uint8)

    def region(self, center, radii):
        # Margin for the surface normals, symmetric XY placement about the feet.
        slices = []
        axes = []
        for i, (c, r, size) in enumerate(zip(center, radii, self.col.shape[::-1], strict=True)):
            origin = 0 if i == 2 else size // 2
            start = max(0, origin + math.floor(2 * (c - r)) - 2)
            stop = min(size, origin + math.ceil(2 * (c + r)) + 2)
            slices.append(slice(start, stop))
            axes.append((np.arange(start, stop, dtype=np.float32) - origin + 0.5) * 0.5)
        z, y, x = np.meshgrid(*axes[::-1], indexing="ij", sparse=True)
        return self.col[tuple(slices[::-1])], x, y, z

    @staticmethod
    def paint(col, d, material):
        color = shade(d, material, t=(0.55, 0.06, -0.5), curv_k=0.65) if isinstance(material, tuple) else material
        np.copyto(col, color, where=d <= 0, casting="unsafe")

    def oval(self, center, radii, material):
        col, x, y, z = self.region(center, radii)
        self.paint(col, sd_ellipsoid(x, y, z, *center, *radii), material)

    def bar(self, a, b, r, material, end=None):
        center = tuple((u + v) / 2 for u, v in zip(a, b, strict=True))
        bounds = tuple(abs(u - v) / 2 + max(r, end or r) for u, v in zip(a, b, strict=True))
        col, x, y, z = self.region(center, bounds)
        self.paint(col, sd_capsule(x, y, z, *a, *b, r, end), material)


class Rig:
    """A pose re-targeted to one build, with its voxel grid and part frames."""

    def __init__(self, pose, *, w_sc=1.0, h_sc=1.0, G=1.0, leg_k=1.0, arm_k=1.0,
                 head_k=1.0, neck_up=0.0, extra=(0, 0, 0)):
        self.pose = pose
        self.w_sc, self.h_sc, self.G = w_sc, h_sc, G
        self.leg_k, self.arm_k, self.head_k = leg_k, arm_k, head_k
        fly, ko = pose["fly_mode"], pose["ko_flat"]
        self.fly, self.ko = fly, ko
        self.lift = 0.0 if (fly or ko) else STAND_LEG * (leg_k - 1.0)

        # ---- legs: (hip, knee, ankle, toe_vec, grounded) in body units ----
        hx_s, kx_s, ax_s = (0.54, 0.68, 0.78) if fly else ((0.62, 0.84, 0.98) if ko else (0.50, 0.80, 1.12))

        def retarget_legs(lift):
            legs = []
            for key in ("r_leg", "l_leg"):
                hip, knee, ank, toe = pose[key]
                hp = (hip[0] * hx_s * w_sc, hip[1], hip[2] * h_sc - (0.0 if (fly or ko) else 0.20))
                kp = (knee[0] * kx_s * w_sc, knee[1], knee[2] * h_sc)
                grounded = (not fly) and (not ko) and (ank[2] < 2.75)
                ap = (ank[0] * ax_s * w_sc, ank[1], ank[2] if grounded else ank[2] * h_sc)
                hp2 = _add(hp, (0.0, 0.0, lift))
                kp2 = _add(hp2, _scale(_sub(kp, hp), leg_k))
                ap2 = _add(kp2, _scale(_sub(ap, kp), leg_k))
                if grounded:
                    ap2 = (ap2[0], ap2[1], ap[2])  # planted feet stay on the ground
                tv = (toe[0] * (1.40 if not fly else 0.9), toe[1], toe[2])
                legs.append((hp2, kp2, ap2, tv, grounded))
            return legs

        self.legs = retarget_legs(self.lift)
        if fly and leg_k != 1.0:
            # Longer legs trailing below a flier must still clear the ground.
            low = min(min(l[1][2], l[2][2]) for l in self.legs)
            if low < 2.4:
                self.lift = 2.4 - low
                self.legs = retarget_legs(self.lift)
        lift_v = (0.0, 0.0, self.lift)

        # ---- torso & head pivots (the engines' formulas, lifted) ----
        to = pose["torso_offset"]
        if fly:
            tp = (to[0], to[1] + 0.5, 11.4 + to[2])
        elif ko:
            tp = (to[0], to[1] + 0.5, 3.05 + to[2])
        else:
            tp = (to[0], to[1], 10.5 * h_sc + to[2])
        self.torso_pivot = _add(tp, lift_v)
        self.t_rot = pose["torso_rot"]
        neck_rel = _fwd_rotate((0.0, 0.0, (14.4 - 10.5) * h_sc + neck_up), self.t_rot)
        ho = pose["head_offset"]
        if fly:
            hp = (self.torso_pivot[0] + neck_rel[0] + ho[0], self.torso_pivot[1] + neck_rel[1] - 1.2 + ho[1],
                  self.torso_pivot[2] + neck_rel[2] + 1.4 + ho[2])
        elif ko:
            hp = (self.torso_pivot[0] + neck_rel[0] + ho[0], self.torso_pivot[1] + neck_rel[1] - 1.4 + ho[1],
                  3.95 + ho[2])
        else:
            hp = (self.torso_pivot[0] + neck_rel[0] + ho[0], self.torso_pivot[1] + neck_rel[1] + ho[1],
                  self.torso_pivot[2] + neck_rel[2] + ho[2])
        self.head_pivot = hp

        # ---- arms: shoulder from the pose (lifted), segments scaled by arm_k ----
        self.arms = []
        for key in ("r_arm", "l_arm"):
            sh, el, hd = pose[key]
            s = _add((sh[0] * w_sc, sh[1], sh[2] * h_sc), lift_v)
            e = (el[0] * w_sc, el[1], el[2] * h_sc)
            h = (hd[0] * w_sc, hd[1], hd[2] * h_sc)
            e2 = _add(s, _scale(_sub(_add(e, lift_v), s), arm_k))
            h2 = _add(e2, _scale(_sub(h, e), arm_k))
            self.arms.append((s, e2, h2))

        # ---- grid: generous, then cropped symmetric about the body axis ----
        gx, gy, gz = pose["grid_pad"]
        ex, ey, ez = extra
        sx = int((gx + ex) * G * max(1.0, w_sc)) + 8
        sy = int((gy + ey) * G) + 8
        sz = int((gz + ez + 2.0 * self.lift / VOX) * G) + 8
        if ko:
            sy += int(2.0 * STAND_LEG * (leg_k - 1.0) / VOX * G)
        sx += sx % 2
        sy += sy % 2
        xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * VOX
        ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * VOX
        zs = (np.arange(sz, dtype=np.float32) + 0.5) * VOX
        Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
        self.X, self.Y, self.Z = X / G, Y / G, Z / G
        self.col = np.zeros((sz, sy, sx), dtype=np.uint8)

        self.Tx, self.Ty, self.Tz = _inv_transform(self.X, self.Y, self.Z, self.torso_pivot, self.t_rot,
                                                   (0.0, 0.0, 10.5 * h_sc))
        hx, hy, hz = _inv_transform(self.X, self.Y, self.Z, self.head_pivot, pose["head_rot"], (0.0, 0.0, 14.4))
        self.Hx = hx / head_k
        self.Hy = hy / head_k
        self.Hz = 14.4 + (hz - 14.4) / head_k

    # ------------------------------------------------------------------
    def world_of_torso(self, p):
        r = _fwd_rotate((p[0], p[1], p[2] - 10.5 * self.h_sc), self.t_rot)
        return _add(self.torso_pivot, r)

    def lifted(self, p, scale_xz=True):
        """A pose-table point (ki spark, slash arc) in this build's body space."""
        if scale_xz:
            p = (p[0] * self.w_sc, p[1], p[2] * self.h_sc)
        return _add(p, (0.0, 0.0, self.lift))

    # ------------------------------------------------------------------
    def leg_sdfs(self, thigh=(2.02, 1.80), calf=(1.80, 1.50), pelvis=1.90, pelvis_drop=0.65):
        """Per-leg SDFs (thigh+calf), the pelvis, and t (0 hip .. 1 ankle) per leg."""
        X, Y, Z, w = self.X, self.Y, self.Z, self.w_sc
        out = []
        for hp, kp, ap, _, _ in self.legs:
            d_th = sd_capsule(X, Y, Z, *hp, *kp, thigh[0] * w, thigh[1] * w)
            d_cf = sd_capsule(X, Y, Z, *kp, *ap, calf[0] * w, calf[1] * w)
            out.append((d_th, d_cf))
        (hr, kr, _, _, _), (hl, kl, _, _, _) = self.legs[0], self.legs[1]
        drop = 0.15 if (self.fly or self.ko) else pelvis_drop
        d_pel = sd_capsule(X, Y, Z, hr[0], hr[1], hr[2] - drop, hl[0], hl[1], hl[2] - drop, pelvis * w, pelvis * w)
        return out, d_pel

    def boot_sdfs(self, r=(1.54, 1.48), cuff=(1.60, 1.66, 1.15), toe_k=1.0):
        X, Y, Z, w = self.X, self.Y, self.Z, self.w_sc
        out = []
        for _, _, ap, tv, grounded in self.legs:
            ax, ay, az = ap
            tx, ty, tz = ax + tv[0] * w * toe_k, ay + tv[1] * toe_k, az + tv[2]
            hx, hy, hz = ax - tv[0] * 0.35, ay - tv[1] * 0.45, az + tv[2] * 0.90
            d = smin(sd_capsule(X, Y, Z, hx, hy, hz, tx, ty, tz, r[0] * w, r[1] * w),
                     sd_ellipsoid(X, Y, Z, ax, ay, az + 0.15, cuff[0] * w, cuff[1] * w, cuff[2]), 0.40)
            if grounded:
                d = np.maximum(d, -Z)
            out.append((d, ap, grounded))
        return out

    def arm_sdfs(self, upper=(1.44, 1.22), fore=(1.22, 1.10), hand=(1.26, 1.24, 1.26)):
        """Per-arm (d_upper, d_fore, d_hand, (s, e, h))."""
        X, Y, Z, w = self.X, self.Y, self.Z, self.w_sc
        out = []
        for s, e, h in self.arms:
            d_up = sd_capsule(X, Y, Z, *s, *e, upper[0] * w, upper[1] * w)
            d_fo = sd_capsule(X, Y, Z, *e, *h, fore[0] * w, fore[1] * w)
            d_hd = sd_ellipsoid(X, Y, Z, *h, hand[0] * w, hand[1] * w, hand[2] * w)
            out.append((d_up, d_fo, d_hd, (s, e, h)))
        return out

    @staticmethod
    def along(X, Y, Z, a, b):
        """Normalised position along segment a->b (0 at a, 1 at b, unclipped)."""
        bx, by, bz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        l2 = bx * bx + by * by + bz * bz + 1e-9
        return ((X - a[0]) * bx + (Y - a[1]) * by + (Z - a[2]) * bz) / l2

    # ------------------------------------------------------------------
    def effects(self, ki_outer=None, aura_outer=None, ki_scale=1.0):
        """Ki spark, strike arcs and power-up aura (as the engines draw them)."""
        pose, X, Y, Z, col = self.pose, self.X, self.Y, self.Z, self.col
        from playable_vox.vox_io import sd_bezier_spike
        if pose.get("slash_arc") is not None:
            p0, p1, p2, r0, r1, r2, cmode = pose["slash_arc"]
            d_arc = sd_bezier_spike(X, Y, Z, self.lifted(p0), self.lifted(p1), self.lifted(p2), r0, r1, r2, steps=12)
            outer = P["KI_CYAN"] if cmode == "cyan" else (P["ARC_GOLD"] if cmode == "gold" else P["ARC_MID"])
            col = np.where((d_arc <= 0.0) & (col == 0), np.where(d_arc <= -0.22, P["ARC_HI"], outer), col)
        if pose["ki_spark"] is not None and pose["ki_spark"][3] > 0.0:
            kx, ky, kz, kr = pose["ki_spark"]
            c = self.lifted((kx, ky, kz))
            # Re-anchor on the casting hand when the arm was lengthened.
            hands = [a[2] for a in self.arms]
            near = min(hands, key=lambda h: (h[0] - c[0]) ** 2 + (h[1] - c[1]) ** 2 + (h[2] - c[2]) ** 2)
            if self.arm_k != 1.0 or self.lift:
                c = (near[0], near[1] - 1.4, near[2])
            kr *= ki_scale
            d_ki = np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2 + (Z - c[2]) ** 2)
            col = np.where(d_ki <= kr, np.where(d_ki <= kr * 0.56, P["KI_CORE"], ki_outer or P["KI_GOLD"]), col)
        if pose.get("aura_flames"):
            h = 1.0 + self.lift / 12.0
            flames = [
                ((-6.0, 0.8, 1.4), (-8.6, 1.8, 12.0 * h), (-7.0, 2.4, 24.0 * h), 1.55, 0.80, 0.16),
                ((6.0, 0.8, 1.4), (8.6, 1.8, 12.0 * h), (7.0, 2.4, 24.0 * h), 1.55, 0.80, 0.16),
                ((0.0, 5.2, 2.0), (0.4, 7.2, 16.0 * h), (-0.2, 7.0, 29.0 * h), 1.45, 0.70, 0.14),
            ]
            d_a = np.full_like(X, 1e6)
            for f in flames:
                d_a = np.minimum(d_a, sd_bezier_spike(X, Y, Z, *f, steps=10))
            col = np.where((d_a <= 0.0) & (col == 0), np.where(d_a <= -0.35, P["KI_CORE"], aura_outer or P["KI_GOLD"]), col)
        self.col = col

    def finish(self):
        """Clean specks and crop the empty margin, keeping the body axis at the grid centre."""
        col = clean_isolated(self.col)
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
        col = col[: zs[-1] + 2, y0: y0 + 2 * min(ky, sy // 2), x0: x0 + 2 * min(kx, sx // 2)]
        assert max(col.shape) <= 255, f"grid too large: {col.shape}"
        return np.ascontiguousarray(col)


# ----------------------------------------------------------------------------
# Trunks-style chibi face (playable_vox.engine._paint_head_and_face), with the
# knobs the androids need: iris colour, lashes, brow weight, ears, nose.
# ----------------------------------------------------------------------------
def chibi_head(Hx, Hy, Hz, skin4, *, ears=True, ear_col=None, wide=1.0):
    d_skull = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.15, 20.4, 5.50 * wide, 5.18, 5.25)
    d_cheeks = sd_ellipsoid(Hx, Hy, Hz, 0.0, -0.75, 17.4, 5.40 * wide, 5.05, 2.85)
    d_chin = sd_ellipsoid(Hx, Hy, Hz, 0.0, -1.25, 15.6, 3.85 * wide, 3.85, 1.45)
    d_head = smin(smin(d_skull, d_cheeks, 0.90), d_chin, 0.70)
    d_head = smin(d_head, sd_ellipsoid(Hx, Hy, Hz, 0.0, -5.75, 17.15, 0.72, 0.70, 0.58), 0.35)
    if ears:
        d_ears = np.minimum(sd_ellipsoid(Hx, Hy, Hz, -5.78 * wide, 0.25, 17.6, 1.15, 1.32, 1.72),
                            sd_ellipsoid(Hx, Hy, Hz, 5.78 * wide, 0.25, 17.6, 1.15, 1.32, 1.72))
        d_all = smin(d_head, d_ears, 0.22)
    else:
        d_ears = np.full_like(Hx, 1e3)
        d_all = d_head
    s_hi, s_mid, s_sh, s_deep = skin4
    ndl, _ = sdf_light_and_crease(d_head, light=(-0.34, -0.72, 0.60))
    hc = cel_ramp_4(ndl, s_hi, s_mid, s_sh, s_deep, t_hi=0.52, t_mid=0.08, t_sh=-0.28)
    hc = np.where((Hy < -4.2) & (Hz >= 16.3) & (Hz <= 20.2) & (Hx < 2.2) & (Hx > -4.2), s_hi, hc)
    hc = np.where((Hz < 15.65) & (Hy > -4.6), s_sh, hc)
    hc = np.where((Hz < 15.05) & (Hy > -3.4), s_deep, hc)
    hc = np.where((Hy < -5.2) & (np.abs(Hx) < 0.75) & (Hz >= 16.4) & (Hz <= 16.85), s_sh, hc)
    if ears:
        m_ear = (np.abs(Hx) > 5.25 * wide) & (d_ears <= 0.15)
        hc = np.where(m_ear, ear_col if ear_col is not None else s_sh, hc)
        hc = np.where(m_ear & (Hy < 0.1) & (np.abs(Hz - 17.5) < 0.85), s_deep, hc)
    return d_all <= 0.0, hc, d_ears
