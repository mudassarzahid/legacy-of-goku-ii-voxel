#!/usr/bin/env python3
"""Carve 3D voxel fallback models for every ROM character frame into gitignored assets/dump/.

Combines front, back, and side animation frames discovered by rom_sprites.find_characters(),
strips the contact ellipse (matching split_actor() in src/render/RendererActors.cpp), and
writes DIR/cNNN/gGG_<facing><frame>.vox plus DIR/characters.ini (included by assets/pack.ini).

    python3 tools/assets/characters/make_characters.py [ROM] [--palette-from STATE] [--out DIR]
"""
import argparse
import glob
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import rom_sprites as rs  # noqa: E402

from voxlib import write_vox_raw  # noqa: E402

DEFAULT_ROM = 'roms/Dragon Ball Z - The Legacy of Goku II (USA).gba'
S, N, W, E = range(4)
LETTER = 'SNWE'
# What the other sides of a model facing D show: (back, from the east, from
# the west). From the north the picture is mirrored in x; from the east its
# columns run north (+y), from the west south (-y).
VIEWS = {S: (N, W, E), N: (S, E, W), W: (E, N, S), E: (W, S, N)}
LEG_ROWS = 0.42      # lower share of the body where two runs are legs
DARK = 100           # r+g+b under this is the walker's ellipse (split_actor)
# Unused indices in the 256-colour field OBJ palette across both ROMs, reused for subtle black-hair shading.
HAIR_DEEP, HAIR_MID, HAIR_HI = 246, 254, 235

_LUM = None


def _init(lum):
    global _LUM
    _LUM = lum


class Pic:
    """One frame: its body (ellipse removed), feet row and centre."""

    def __init__(self, idx):
        self.idx = idx
        self.h, self.w = idx.shape
        opaque = idx != 0
        rows = np.flatnonzero(opaque.any(axis=1))
        self.empty = len(rows) == 0
        self.body = opaque.copy()
        self.cx = self.w / 2
        if self.empty:
            self.bottom, self.top, self.feet = -1, 0, 0
            return
        bottom = int(rows[-1])
        dark = opaque & (_LUM[idx] < DARK)
        band_top, total = bottom + 1, 0
        for y in range(bottom, max(0, bottom - 6) - 1, -1):
            count = int(dark[y].sum())
            if count < 2:
                break
            band_top, total = y, total + count
        self.bottom = bottom
        if bottom - band_top + 1 >= 2 and total >= 8:
            self.feet = (band_top + bottom + 1) // 2
            shadow = dark.copy()
            shadow[:band_top] = False
            self.body &= ~shadow
            xs = np.flatnonzero(shadow.any(axis=0))
            self.cx = (xs[0] + xs[-1] + 1) / 2
        else:
            self.feet = bottom + 1
            xs = np.flatnonzero(self.body.any(axis=0))
            if len(xs):
                self.cx = (xs[0] + xs[-1] + 1) / 2
        rows = np.flatnonzero(self.body.any(axis=1))
        self.empty = len(rows) == 0
        if not self.empty:
            self.top = int(rows[0])
            self.bottom = int(rows[-1])

    def row(self, z, sink):
        """The picture row at height z of a model whose bottom is `sink`
        rows under the feet."""
        return self.feet - 1 - z + sink


def runs(mask):
    """Inclusive (start, end) of each run of True."""
    d = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1) - 1
    return list(zip(starts.tolist(), ends.tolist()))


def exposed(occ, axis, step):
    nb = np.zeros_like(occ)
    src = [slice(None)] * 3
    dst = [slice(None)] * 3
    if step > 0:
        src[axis], dst[axis] = slice(1, None), slice(None, -1)
    else:
        src[axis], dst[axis] = slice(None, -1), slice(1, None)
    nb[tuple(dst)] = occ[tuple(src)]
    return occ & ~nb


def is_ui_card(idx):
    """Full-bleed rectangular UI portraits (e.g. item/egg cards) have >90%
    opaque border pixels and should not be extruded as 3D characters."""
    op = idx != 0
    if op.size == 0:
        return True
    border = np.concatenate([op[0, :], op[-1, :], op[:, 0], op[:, -1]])
    return float(border.mean()) > 0.90


def dist_2d_float(mask):
    """Exact 2D Euclidean distance transform inside a boolean mask (1.0 at boundary pixels)."""
    h, w = mask.shape
    big = 1e6
    d = np.where(mask, big, 0.0).astype(np.float64)
    for y in range(h):
        for x in range(w):
            if d[y, x] > 0:
                v = d[y, x]
                v = min(v, (d[y, x - 1] + 1.0) if x > 0 else 1.0)
                v = min(v, (d[y - 1, x] + 1.0) if y > 0 else 1.0)
                if x > 0 and y > 0: v = min(v, d[y - 1, x - 1] + 1.414)
                if x + 1 < w and y > 0: v = min(v, d[y - 1, x + 1] + 1.414)
                d[y, x] = v
    for y in range(h - 1, -1, -1):
        for x in range(w - 1, -1, -1):
            if d[y, x] > 0:
                v = d[y, x]
                v = min(v, (d[y, x + 1] + 1.0) if x + 1 < w else 1.0)
                v = min(v, (d[y + 1, x] + 1.0) if y + 1 < h else 1.0)
                if x + 1 < w and y + 1 < h: v = min(v, d[y + 1, x + 1] + 1.414)
                if x > 0 and y + 1 < h: v = min(v, d[y + 1, x - 1] + 1.414)
                d[y, x] = v
    return d


def strip_2d_outline_row(idx_row, body_row, outline_set, strip_narrow_black=False):
    """Return a copy of idx_row where 2D border outline pixels (and optionally 1..2 px
    dark facial/detail lines like pupils flanked by skin/cloth) are replaced by the nearest
    clean interior color on that row, while preserving wide black hair/mullet masses (len >= 3)."""
    w = len(idx_row)
    out = idx_row.copy()
    # Identify which black (1, 15) pixels belong to a wide hair/mullet mass (run of 1/15 of length >= 3)
    hair_keep = np.zeros(w, dtype=bool)
    if not strip_narrow_black:
        hair_keep[:] = True
    else:
        x = 0
        while x < w:
            if body_row[x] and int(idx_row[x]) in (1, 15):
                x2 = x
                while x2 + 1 < w and body_row[x2 + 1] and int(idx_row[x2 + 1]) in (1, 15):
                    x2 += 1
                if (x2 - x + 1) >= 3:
                    hair_keep[x:x2 + 1] = True
                x = x2 + 1
            else:
                x += 1

    def is_outline(x_i):
        c = int(idx_row[x_i])
        if c in outline_set:
            return True
        if strip_narrow_black and c in (1, 12, 15) and not hair_keep[x_i]:
            return True
        return False

    interior = [x for x in range(w) if body_row[x] and not is_outline(x) and int(idx_row[x]) != 0]
    if not interior:
        return out
    for x in range(w):
        if body_row[x] and is_outline(x):
            best_x = min(interior, key=lambda ix: abs(ix - x))
            out[x] = idx_row[best_x]
    return out


def carve(task):
    """task: (key, front, back, east, west) index images (None: no such
    view). Returns (key, size, voxels bytes, sink) or (key, None, ...)."""
    key, front_idx, back_idx, east_idx, west_idx = task
    _, _, _, _, d_idx, _, si, _ = key
    """Carve a 1:1 GBA pixel-faithful 360-deg Sprite Voxel model with:
    1. True rounded 3D front & back horizontal cross-sections (no 7-column flat walls,
       and 1..2 voxel tapered edges at x0/x1 so West/East fronts and backs are round too).
    2. Anatomical 3D vertical contour (boot toes, legs, curved chest/belly overall bib,
       distinct neck tuck, rounded chin/face/brow, and 3D domed spiky hair + back mullet).
    3. Unified eye-band depth across the eye pair (so black pupils never jut in front of
       white sclera and brow hair never overhangs the eyes at 45°).
    4. Clean side-view & back-curve coloring (2D border outlines stripped from side walls
       and curved back edges so side/3/4 views show clean skin, white sleeves, green overalls,
       and orange boots with rich Dragon Ball black hair).
    """


    if is_ui_card(front_idx):
        return key, None, b"", 0
    P = Pic(front_idx)
    if P.empty:
        return key, None, b"", 0

    def distinct_side(idx):
        if idx is None or idx.shape != front_idx.shape:
            return idx
        if np.array_equal(idx, front_idx) or np.array_equal(idx, front_idx[:, ::-1]):
            return None
        return idx

    # For asymmetric 32x32 combat/knockdown sets with wide swipe arcs, use self-relief
    if si in (237, 240, 241, 242):
        B = None
        sides = []
    else:
        # Note: for S/N frames, back_idx is N/S. For W/E frames, back_idx is E/W (whose horizontal mirror
        # matches front_idx in world X, giving the far side of the side-view character!).
        B = Pic(back_idx) if (back_idx is not None and not np.array_equal(back_idx, front_idx)) else None
        if B is not None and B.empty:
            B = None
        sides = []
        for idx, sign in ((east_idx, 1), (west_idx, -1)):
            if distinct_side(idx) is not None:
                pic = Pic(idx)
                if not pic.empty:
                    sides.append((pic, sign))

    sink = P.bottom + 1 - P.feet
    body_h = P.bottom - P.top + 1
    sz, sx = P.bottom + 1, P.w

    depth_scale = 0.88
    if sides:
        reach = 0.0
        for pic, _ in sides:
            xs = np.flatnonzero(pic.body.any(axis=0))
            reach = max(reach, abs(xs[0] - pic.cx), abs(xs[-1] + 1 - pic.cx))
        half = max(3, int(np.ceil(reach * depth_scale)) + 1)
    else:
        half = 5
    sy = max(8, 2 * half)
    y_mid = sy / 2.0

    hair_set = {1, 15, 246, 254, 235, 236}
    body_outline_set = {13, 21, 22, 23, 113}

    # 1. Measure side-view front (y0_all, y0_body) and back (y1_all, y1_body) profile per height z
    y0_all = np.full(sz, y_mid - 2.5, dtype=np.float64)
    y1_all = np.full(sz, y_mid + 2.5, dtype=np.float64)
    y0_body = np.full(sz, y_mid - 2.5, dtype=np.float64)
    y1_body = np.full(sz, y_mid + 2.5, dtype=np.float64)
    has_side = np.zeros(sz, dtype=bool)
    has_body_side = np.zeros(sz, dtype=bool)

    if sides:
        for z in range(sz):
            y_vals_all = []
            y_vals_body = []
            for pic, sign in sides:
                r = pic.row(z, sink)
                if 0 <= r < pic.h:
                    cols = np.flatnonzero(pic.body[r])
                    if len(cols):
                        ys_f = sign * (cols + 0.5 - pic.cx) * depth_scale + y_mid
                        y_vals_all.extend(ys_f.tolist())
                        b_cols = [c for c in cols if int(pic.idx[r, c]) not in hair_set]
                        if b_cols:
                            ys_b = sign * (np.array(b_cols) + 0.5 - pic.cx) * depth_scale + y_mid
                            y_vals_body.extend(ys_b.tolist())
            if y_vals_all:
                has_side[z] = True
                y0_all[z] = min(y_vals_all)
                y1_all[z] = max(y_vals_all)
            if y_vals_body:
                has_body_side[z] = True
                y0_body[z] = min(y_vals_body)
                y1_body[z] = max(y_vals_body)

    p_dist = dist_2d_float(P.body)
    b_dist = dist_2d_float(B.body) if B is not None else None

    b_mask = np.zeros((sz, sx), dtype=bool)
    b_col_raw = np.zeros((sz, sx), dtype=np.uint8)
    b_col_clean = np.zeros((sz, sx), dtype=np.uint8)
    b_d = np.zeros((sz, sx), dtype=np.float64)
    if B is not None:
        xb_f = np.floor(P.cx + B.cx - (np.arange(sx) + 0.5)).astype(np.int64)
        ok_b = (xb_f >= 0) & (xb_f < B.w)
        xb = np.clip(xb_f, 0, B.w - 1)
        for z in range(body_h):
            rb = B.row(z, sink)
            if 0 <= rb < B.h:
                b_mask[z, ok_b] = B.body[rb, xb[ok_b]]
                b_col_raw[z, ok_b] = np.where(B.body[rb, xb[ok_b]], B.idx[rb, xb[ok_b]], 0)
                # Clean row of B with 2D border outlines stripped below hair
                t_h = z / max(1.0, body_h - 1)
                clean_rb = strip_2d_outline_row(B.idx[rb], B.body[rb], body_outline_set if t_h < 0.58 else {21, 22, 23}, strip_narrow_black=(t_h < 0.25))
                b_col_clean[z, ok_b] = np.where(B.body[rb, xb[ok_b]], clean_rb[xb[ok_b]], 0)
                b_d[z, ok_b] = b_dist[rb, xb[ok_b]]

    # Locate the eye band on P (white sclera idx == 2 in 38%..62% height)
    eye_xs = set()
    eye_z_lo = body_h
    eye_z_hi = 0
    z_face_lo = int(round(0.38 * body_h))
    z_face_hi = int(round(0.62 * body_h))
    for z in range(z_face_lo, min(body_h, z_face_hi + 1)):
        r = P.bottom - z
        if 0 <= r < P.h:
            for x in range(sx):
                if P.body[r, x] and int(P.idx[r, x]) == 2:
                    eye_xs.add(x)
                    eye_z_lo = min(eye_z_lo, z)
                    eye_z_hi = max(eye_z_hi, z)
    if eye_xs:
        # Span the entire eye pair [min(eye_xs)..max(eye_xs)] so pupils, sclera, and bridge
        # between the eyes sit on a coherent front face without pupils overshadowing sclera!
        e_min, e_max = min(eye_xs), max(eye_xs)
        eye_band_xs = set(range(e_min, e_max + 1))
    else:
        eye_band_xs = set()

    # 2. Smooth vertical centerline profile [yf_smooth(z), yb_smooth(z)].
    # Keep the face/forehead front plane vertically flat in Z so no horizontal step
    # cuts across eyes or bangs at 45 deg, while doming the crown and tucking the neck.
    z_chin = max(int(round(0.43 * body_h)), (eye_z_lo - 1) if eye_xs else int(round(0.44 * body_h)))
    z_brow = max(z_chin + 3, (eye_z_hi + 1) if eye_xs else int(round(0.57 * body_h)))
    z_forehead = max(z_brow + 2, int(round(0.68 * body_h)))

    yf_smooth = np.zeros(body_h, dtype=np.float64)
    yb_smooth = np.zeros(body_h, dtype=np.float64)

    face_y0_samples = [y0_body[z] for z in range(max(0, z_chin), min(body_h, z_brow + 1)) if has_body_side[z]]
    if not face_y0_samples:
        face_y0_samples = [y0_all[z] for z in range(max(0, z_chin - 2), min(body_h, z_brow + 1)) if has_side[z]]
    y_face_front = (float(np.median(face_y0_samples)) - 0.3) if face_y0_samples else (y_mid - 3.0)

    for z in range(body_h):
        t_h = z / max(1.0, body_h - 1)
        y0_s = y0_all[z] if has_side[z] else (y_mid - 2.5)
        y1_s = y1_all[z] if has_side[z] else (y_mid + 2.5)

        if d_idx in (S, N):
            if z < z_chin - 1:
                y0 = y0_s
                if 0.22 <= t_h <= 0.38:
                    # Chest & belly overall bib curve forward in 3D
                    y0 = min(y0, y_face_front) - 0.45
                elif t_h <= 0.11:
                    # Boot toes round forward
                    y0 -= 0.40
            elif z == z_chin - 1:
                # Neck tuck under the chin
                y0 = y_face_front + 1.15
            elif z <= z_forehead:
                # Face & forehead bangs: vertical-step-free front cylinder (curves horizontally in X!)
                y0 = y_face_front
            else:
                # Solid upper hair crown above forehead: smooth 3D dome backward
                t_crown = (z - z_forehead) / max(1.0, (body_h - 1) - z_forehead)
                y0 = y_face_front + 3.2 * (t_crown ** 1.25)
                if t_crown > 0.35:
                    t_top = (t_crown - 0.35) / 0.65
                    y1_s = y1_s - 2.0 * (t_top ** 1.35)
            y1 = y1_s
        else:
            # West & East facings: Y is left-to-right width centered at y_mid.
            half_w = 0.5 * (y1_s - y0_s)
            if z >= z_chin:
                ref_ws = [0.5 * (y1_all[zf] - y0_all[zf]) for zf in range(z_chin, min(body_h, z_brow + 1)) if has_side[zf]]
                hw_face = float(np.median(ref_ws)) if ref_ws else half_w
                if z <= z_forehead:
                    half_w = hw_face
                else:
                    t_crown = (z - z_forehead) / max(1.0, (body_h - 1) - z_forehead)
                    half_w = hw_face * max(0.24, float(np.sqrt(max(0.04, 1.0 - (t_crown ** 1.40)))))
            y0 = y_mid - half_w
            y1 = y_mid + half_w

        yf_smooth[z] = y0
        yb_smooth[z] = max(y0 + 1.2, y1)

    yb_orig = yb_smooth.copy()
    for z in range(1, body_h - 1):
        yb_smooth[z] = 0.22 * yb_orig[z - 1] + 0.56 * yb_orig[z] + 0.22 * yb_orig[z + 1]

    occ = np.zeros((sz, sy, sx), dtype=bool)
    leg_top = LEG_ROWS * body_h
    near = None
    lower = P.body[max(0, int(P.bottom - leg_top) + 1):P.bottom + 1] if leg_top >= 1 else P.body[:0]
    if lower.size:
        mid = int(round(P.cx))
        left = np.flatnonzero(lower[:, :mid].any(axis=1))
        right = np.flatnonzero(lower[:, mid:].any(axis=1))
        if len(left) and len(right) and left[-1] != right[-1]:
            near = "left" if left[-1] > right[-1] else "right"

    head_x0s, head_x1s = [], []
    for zf in range(max(0, z_chin), min(body_h, z_brow + 1)):
        rf = P.bottom - zf
        if 0 <= rf < P.h:
            xs_f = np.flatnonzero(P.body[rf])
            if len(xs_f):
                head_x0s.append(int(xs_f[0]))
                head_x1s.append(int(xs_f[-1]))
    head_cx = 0.5 * (np.median(head_x0s) + np.median(head_x1s)) if head_x0s else P.cx
    head_hw = max(2.5, 0.5 * (np.median(head_x1s) - np.median(head_x0s))) if head_x0s else (sx * 0.35)

    # 3. Carve slice by slice with rounded 3D front & back surfaces
    for z in range(body_h):
        r = P.bottom - z
        pruns = runs(P.body[r])
        if not pruns:
            continue
        t_h = z / max(1.0, body_h - 1)
        y0_row, y1_row = yf_smooth[z], yb_smooth[z]

        qruns = []
        if sides and z < leg_top:
            prof_row = np.zeros(sy, dtype=bool)
            for pic, sign in sides:
                rs_i = pic.row(z, sink)
                if 0 <= rs_i < pic.h:
                    cols = np.flatnonzero(pic.body[rs_i])
                    for c in cols:
                        yi = int(np.floor(sign * (c + 0.5 - pic.cx) * depth_scale + y_mid))
                        if 0 <= yi < sy:
                            prof_row[yi] = True
            qruns = runs(prof_row)

        def fill_run_3d(x0, x1, by0, by1, is_leg=False):
            wx = x1 - x0 + 1
            if z >= z_chin and not is_leg and wx >= 5:
                x_center_f = head_cx
                half_wx_f = max(head_hw, 0.5 * (wx - 1))
            else:
                x_center_f = 0.5 * (x0 + x1)
                half_wx_f = max(1.0, 0.5 * (wx - 1))

            x_center_b = 0.5 * (x0 + x1)
            half_wx_b = max(1.0, 0.5 * (wx - 1))

            yc = 0.5 * (by0 + by1)
            rf_base = max(0.8, yc - by0)
            rb_base = max(0.8, by1 - yc)
            d_run_max = max(1.0, float(p_dist[r, x0:x1 + 1].max()) - 0.85)

            for x in range(x0, x1 + 1):
                if not P.body[r, x]:
                    continue
                # On the South face & forehead-bangs zone (z_chin..z_forehead), keep the
                # 5 central eye/bang columns (eye_band_xs) on a unified front depth so
                # zero +Z top-face shelves or pupil steps cut across the eyes!
                if d_idx == S and (z_chin <= z <= z_forehead) and (x in eye_band_xs):
                    au_f = 0.0
                    d_eff_f = d_run_max
                else:
                    u_f = (x - x_center_f) / half_wx_f if half_wx_f > 0 else 0.0
                    au_f = min(1.0, abs(u_f))
                    d_eff_f = max(0.15, float(p_dist[r, x]) - 0.85)

                u_b = (x - x_center_b) / half_wx_b if half_wx_b > 0 else 0.0
                au_b = min(1.0, abs(u_b))
                d_eff_b = max(0.15, float(p_dist[r, x]) - 0.85)

                # On S/N frames curve front/back across X; on W/E frames taper Y width
                # toward the front and rear edges while keeping the facial profile intact.
                if d_idx in (W, E):
                    if z_chin <= z <= z_forehead and not is_leg:
                        # On W/E head: keep nose-bridge..eye..cheek (|x - head_cx| <= 2.6) on a unified front y
                        # so the pupil/brow never steps out in -Y past the nose skin in front of it,
                        # while tapering the nose tip (x=3..4) and back of head (x=11..14) smoothly in 3D!
                        dist_hcx = abs(x - head_cx)
                        if dist_hcx <= 3.6:
                            au_we = 0.0
                        else:
                            au_we = min(1.0, (dist_hcx - 3.6) / max(1.0, (0.5 * wx) - 2.2))
                        dome_uf = max(0.34, 1.0 - 0.66 * (0.45 * au_we + 0.55 * (au_we ** 1.6)))
                        dome_ub = dome_uf
                    else:
                        au_we = min(1.0, abs(x - 0.5 * (x0 + x1)) / max(1.0, 0.5 * (wx - 1)))
                        dome_uf = max(0.25, 1.0 - 0.75 * (0.45 * au_we + 0.55 * (au_we ** 1.8)))
                        dome_ub = dome_uf
                else:
                    dome_uf = max(0.26, 1.0 - 0.74 * (0.48 * au_f + 0.52 * (au_f ** 1.7)))
                    dome_ub = max(0.22, 1.0 - 0.78 * (0.50 * au_b + 0.50 * (au_b ** 1.7)))

                pillow_f = np.sqrt(min(1.0, d_eff_f / max(1.5, d_run_max)))
                pillow_b = np.sqrt(min(1.0, d_eff_b / max(1.5, d_run_max)))

                if z >= z_chin and not is_leg:
                    # On the head, use pure smooth horizontal cylinder curvature on the front
                    # so adjacent rows z in [z_chin..z_forehead] have identical front_y(x) with zero vertical steps!
                    scale_f = dome_uf
                else:
                    scale_f = 0.72 * dome_uf + 0.28 * pillow_f
                scale_b = 0.65 * dome_ub + 0.35 * pillow_b

                c_val = int(P.idx[r, x])
                extra_f = 0.0
                extra_b = 0.0
                dist_cx = abs((x + 0.5) - P.cx)

                if d_idx in (S, N) and not is_leg:
                    if 0.20 <= t_h <= 0.41:
                        if c_val in (40, 41, 42):
                            extra_f += 0.65
                        elif c_val in (167, 168, 169) and dist_cx <= 2.6:
                            extra_f += 0.50 * (1.0 - dist_cx / 3.0)
                        elif dist_cx >= 3.2:
                            extra_f -= 0.70 * min(1.0, (dist_cx - 3.2) / 2.2)

                    if z > z_forehead and c_val in hair_set:
                        spike_rel = 0.45 * max(0.0, d_eff_b / max(1.5, d_run_max))
                        extra_b += spike_rel

                    if B is not None and b_mask[z].any():
                        if b_mask[z, x]:
                            bd_eff = max(0.15, float(b_d[z, x]) - 0.85)
                            bd_max = max(1.0, float(b_d[z].max()) - 0.85)
                            b_pil = np.sqrt(min(1.0, bd_eff / max(1.5, bd_max)))
                            scale_b = 0.50 * dome_ub + 0.50 * b_pil
                            if 0.28 <= t_h <= 0.56 and int(b_col_raw[z, x]) in hair_set:
                                extra_b += 0.90 * b_pil
                        else:
                            scale_b *= 0.32

                yf_col = yc - (rf_base * scale_f + extra_f)
                yb_col = yc + (rb_base * scale_b + extra_b)

                yi0 = max(0, int(np.floor(yf_col + 0.5)))
                yi1 = min(sy - 1, int(np.floor(yb_col + 0.5)))
                if yi1 < yi0:
                    yi1 = yi0
                occ[z, yi0:yi1 + 1, x] = True

        if z < leg_top and len(pruns) == 2 and len(qruns) == 2:
            pl, pr = pruns
            qs, qn = sorted(qruns)
            pairs = [(pr, qs), (pl, qn)] if near == "right" else [(pl, qs), (pr, qn)]
            for (x0_l, x1_l), (y0_l, y1_l) in pairs:
                fill_run_3d(x0_l, x1_l, float(y0_l), float(y1_l), is_leg=True)
            continue

        pw = max(b - a + 1 for a, b in pruns)
        w_y_tot = y1_row - y0_row
        for x0_r, x1_r in pruns:
            w_x = x1_r - x0_r + 1
            by0_f, by1_f = y0_row, y1_row
            if w_x <= 3 and w_y_tot > max(4.0, w_x * 2.0):
                d_n = max(1.6, min(w_y_tot, w_x * 1.4))
                c_n = 0.5 * (y0_row + y1_row)
                by0_f, by1_f = c_n - 0.5 * d_n, c_n + 0.5 * d_n
            elif len(pruns) > 1 and w_x * 2 < pw:
                d_n = min(w_y_tot, max(2.0, 1.45 * w_x))
                c_n = 0.5 * (y0_row + y1_row)
                by0_f, by1_f = c_n - 0.5 * d_n, c_n + 0.5 * d_n
            fill_run_3d(x0_r, x1_r, by0_f, by1_f, is_leg=False)

    # 4. Universal 45-degree Face & Profile Non-Overhang Clamp (from z_chin upward across ALL x):
    for x in range(sx):
        cap = None
        for z in range(z_chin, body_h):
            ys = np.flatnonzero(occ[z, :, x])
            if not len(ys):
                cap = None
                continue
            if cap is not None and ys[0] < cap:
                occ[z, :cap, x] = False
                if ys[-1] < cap:
                    occ[z, min(sy - 1, cap), x] = True
                ys = np.flatnonzero(occ[z, :, x])
            cap = int(ys[0])

    # 4b. Recess dark facial details (pupils, brows, sideburns) to adjacent skin depth so they
    # do not expose black vertical side walls across the face in 3/4 views.
    dark_detail_set = {1, 12, 15, 21, 22, 23}
    for z in range(max(0, z_chin - 1), min(body_h, z_forehead + 1)):
        r = P.bottom - z
        if not (0 <= r < P.h):
            continue
        # Repeat twice so a 2-pixel dark run (like brow x=6, hair x=7 behind skin x=5) propagates cleanly
        for _pass in range(2):
            fy = {}
            by = {}
            for x in range(sx):
                ys = np.flatnonzero(occ[z, :, x])
                if len(ys):
                    fy[x] = int(ys[0])
                    by[x] = int(ys[-1])
            for x in range(sx):
                if x not in fy or int(P.idx[r, x]) not in dark_detail_set:
                    continue
                # Check neighbor toward the anatomical front of the face (or both neighbors)
                check_nbs = [x - 1, x + 1]
                nb_fys = []
                nb_bys = []
                for nx in check_nbs:
                    if nx in fy and int(P.idx[r, nx]) != 0:
                        # If nx is skin/sclera, or if nx is toward the nose tip (-X for W, +X for E)
                        is_front_nb = (d_idx == W and nx == x - 1) or (d_idx == E and nx == x + 1)
                        if int(P.idx[r, nx]) not in dark_detail_set or is_front_nb:
                            nb_fys.append(fy[nx])
                            nb_bys.append(by[nx])
                if nb_fys:
                    req_fy = max(nb_fys)
                    req_by = min(nb_bys)
                    if fy[x] < req_fy:
                        occ[z, :req_fy, x] = False
                        if by[x] < req_fy:
                            occ[z, min(sy - 1, req_fy), x] = True
                    if by[x] > req_by and req_by >= max(fy[x], req_fy):
                        occ[z, req_by + 1:, x] = False

    # 4c. Re-enforce monotonic 45-deg non-overhang cap after 4b dark-detail recess:
    for x in range(sx):
        cap = None
        for z in range(z_chin, body_h):
            ys = np.flatnonzero(occ[z, :, x])
            if not len(ys):
                cap = None
                continue
            if cap is not None and ys[0] < cap:
                occ[z, :cap, x] = False
                if ys[-1] < cap:
                    occ[z, min(sy - 1, cap), x] = True
                ys = np.flatnonzero(occ[z, :, x])
            cap = int(ys[0])

    # 5. Guarantee every opaque front sprite pixel has at least one voxel
    for z in range(body_h):
        r = P.bottom - z
        missing = P.body[r] & ~occ[z].any(axis=0)
        for x in np.flatnonzero(missing):
            if z > 0 and occ[z - 1, :, x].any():
                ys = np.flatnonzero(occ[z - 1, :, x])
                occ[z, int(ys[len(ys) // 2]), x] = True
            else:
                occ[z, int(y_mid), x] = True

    # ---- 6. Colours: exact 2D pixels on front, clean outline-free side & back curves ----
    zz = np.arange(sz)
    p_rows = np.clip(P.bottom - zz, 0, P.h - 1)
    front_col = P.idx[p_rows][:, None, :].repeat(sy, axis=1)

    # Build a clean version of P.idx with 2D border outlines replaced by interior colors
    # for non-front side/interior voxels so side views never show dark brown 2D border seams!
    p_clean_2d = np.zeros((sz, sx), dtype=np.uint8)
    for z in range(body_h):
        r = p_rows[z]
        t_h = z / max(1.0, body_h - 1)
        p_clean_2d[z] = strip_2d_outline_row(
            P.idx[r], P.body[r],
            body_outline_set if t_h < 0.58 else {21, 22, 23, 113},
            strip_narrow_black=(t_h < 0.58)
        )
    front_clean_col = p_clean_2d[:, None, :].repeat(sy, axis=1)

    def clean_top(pic, rows_arr, x_map=None):
        h = pic.h
        out = np.zeros((sz, sx), dtype=np.uint8)
        for z in range(body_h):
            r = rows_arr[z]
            if not (0 <= r < h):
                continue
            r1 = min(r + 1, h - 1)
            t_h = z / max(1.0, body_h - 1)
            oset = body_outline_set if t_h < 0.56 else {21, 22, 23, 113}
            if x_map is None:
                c0 = strip_2d_outline_row(pic.idx[r], pic.body[r], oset)
                ok = pic.body[r]
                c1 = strip_2d_outline_row(pic.idx[r1], pic.body[r1], oset)
                ok1 = pic.body[r1] if r + 1 < h else ok
                use1 = ok1 & (c0 == 1) & (c1 != 1) & (c1 != 0)
                out[z] = np.where(ok, np.where(use1, c1, c0), 0)
            else:
                xm, okx = x_map
                vals = np.zeros(sx, dtype=np.uint8)
                r0_clean = strip_2d_outline_row(pic.idx[r], pic.body[r], oset)
                r1_clean = strip_2d_outline_row(pic.idx[r1], pic.body[r1], oset)
                c0 = r0_clean[xm[okx]]
                ok = pic.body[r, xm[okx]]
                c1 = r1_clean[xm[okx]]
                ok1 = pic.body[r1, xm[okx]] if r + 1 < h else ok
                use1 = ok1 & (c0 == 1) & (c1 != 1) & (c1 != 0)
                vals[okx] = np.where(ok, np.where(use1, c1, c0), 0)
                out[z] = vals
        return out

    p_top = clean_top(P, p_rows)
    top_col = p_top[:, None, :].repeat(sy, axis=1)

    # Start all interior/side voxels from outline-cleaned front colors
    col = front_clean_col.copy()

    if B is not None:
        xb_f = np.floor(P.cx + B.cx - (np.arange(sx) + 0.5)).astype(np.int64)
        ok_b = (xb_f >= 0) & (xb_f < B.w)
        xb = np.clip(xb_f, 0, B.w - 1)
        b_rows = np.array([B.row(z, sink) for z in range(sz)])
        b_top = clean_top(B, np.clip(b_rows, 0, B.h - 1), (xb, ok_b))
        bt = b_top[:, None, :].repeat(sy, axis=1)
        back_half = np.arange(sy)[None, :, None] >= int(y_mid)
        m_bt = back_half & (bt != 0)
        top_col[m_bt] = bt[m_bt]

        # Fill missing columns of b_col_clean with nearest valid column on that row
        b_clean_filled = b_col_clean.copy()
        for z in range(sz):
            row = b_clean_filled[z]
            nz = np.flatnonzero(row)
            if len(nz) and len(nz) < sx:
                nearest = nz[np.abs(np.arange(sx)[:, None] - nz[None, :]).argmin(axis=1)]
                b_clean_filled[z] = np.where(row != 0, row, row[nearest])
        bc_clean = b_clean_filled[:, None, :].repeat(sy, axis=1)
        col[back_half & (bc_clean != 0)] = bc_clean[back_half & (bc_clean != 0)]

    # Project side views (with 2D border outlines stripped!) onto side-exposed voxels
    # ONLY for South/North models (where sides are W/E side profiles); for W/E models,
    # P and B are already the W/E side profiles and projecting S/N 2-eyed faces onto -X/+X
    # would put a second face on his nose!
    if d_idx in (S, N):
        for pic, sign in sides:
            yc_arr = np.arange(sy) + 0.5 - y_mid
            u = np.floor(sign * yc_arr / depth_scale + pic.cx).astype(np.int64)
            side_col = np.zeros((sz, sy), dtype=np.uint8)
            ok = (u >= 0) & (u < pic.w)
            for z in range(body_h):
                r = pic.row(z, sink)
                if 0 <= r < pic.h:
                    t_h = z / max(1.0, body_h - 1)
                    oset = body_outline_set if t_h < 0.56 else {21, 22, 23, 113}
                    clean_r = strip_2d_outline_row(pic.idx[r], pic.body[r], oset, strip_narrow_black=(t_h < 0.56))
                    vals = np.zeros(sy, dtype=np.uint8)
                    u_clamped = np.clip(u, 0, pic.w - 1)
                    # If u lands outside pic.body[r], clamp to nearest opaque column in pic.body[r]
                    op_cols = np.flatnonzero(pic.body[r])
                    if len(op_cols):
                        nearest_c = op_cols[np.abs(u_clamped[:, None] - op_cols[None, :]).argmin(axis=1)]
                        vals = clean_r[nearest_c]
                    side_col[z] = vals
            face = exposed(occ, 2, +1) if sign > 0 else exposed(occ, 2, -1)
            sc = side_col[:, :, None].repeat(sx, axis=2)
            m = face & (sc != 0)
            col[m] = sc[m]

    top = exposed(occ, 0, +1)
    col[top & (top_col != 0)] = top_col[top & (top_col != 0)]

    # Frontmost face (-Y) gets the exact 2D sprite colours (except on the 1-px outer left/right
    # cheek/arm/boot outline columns where stripping dark brown 23 on side-exposed corners
    # eliminates the dark vertical seam in 3/4 views while keeping internal outlines intact!)
    front = exposed(occ, 1, -1)
    col[front] = front_col[front]

    # Soften outer cheek/limb dark border pixels exposed on both front and side to avoid 3/4 seams.
    side_exp = exposed(occ, 2, -1) | exposed(occ, 2, +1)
    z_body_max = int(round(0.56 * body_h))
    zz_g = np.arange(sz)[:, None, None]
    edge_seam = front & side_exp & (zz_g < z_body_max) & ((col == 21) | (col == 22) | (col == 23))
    col[edge_seam] = front_clean_col[edge_seam]

    col[occ & (col == 0)] = front_col[occ & (col == 0)]

    # 7. Rich, authentic Dragon Ball black hair shading (from make_characters.py):
    # Keep front hair pure black (1), non-front hair mass deep ink-black (HAIR_DEEP = 14,16,24),
    # and only a subtle crown band & glint on the very top dome!
    is_blk = occ & ((col == 1) | (col == 15))
    nb_blk = np.zeros((sz, sy, sx), dtype=np.int8)
    nb_blk[1:] += is_blk[:-1]
    nb_blk[:-1] += is_blk[1:]
    nb_blk[:, 1:] += is_blk[:, :-1]
    nb_blk[:, :-1] += is_blk[:, 1:]
    nb_blk[:, :, 1:] += is_blk[:, :, :-1]
    nb_blk[:, :, :-1] += is_blk[:, :, 1:]
    hair_mass = occ & (col == 1) & (nb_blk >= 3)
    col[hair_mass & ~front] = HAIR_DEEP
    f_blk = (front_col[:, 0, :] == 1) | (front_col[:, 0, :] == 15)
    f_nb = np.zeros((sz, sx), dtype=np.int8)
    f_nb[1:] += f_blk[:-1]
    f_nb[:-1] += f_blk[1:]
    f_nb[:, 1:] += f_blk[:, :-1]
    f_nb[:, :-1] += f_blk[:, 1:]
    col[hair_mass & front & (f_nb >= 4)[:, None, :]] = HAIR_DEEP

    dome_h = max(4, int(round(0.38 * body_h)))
    z_dome0 = max(int(round(0.54 * body_h)), body_h - dome_h)
    yy_g = np.arange(sy)[None, :, None]
    xx_g = np.arange(sx)[None, None, :]
    top_hair = hair_mass & top & (zz_g >= z_dome0)
    if top_hair.any():
        crown_band = top_hair & (zz_g >= body_h - max(4, int(dome_h * 0.65))) & (zz_g <= body_h - 2)
        col[crown_band] = HAIR_MID
        arc_z = body_h - max(3, int(dome_h * 0.42))
        glint = (
            top_hair & (zz_g == arc_z)
            & (xx_g >= int(P.cx) - 4) & (xx_g <= int(P.cx) + 2)
            & (yy_g <= int(y_mid))
        )
        col[glint] = HAIR_HI

    z_a, y_a, x_a = np.nonzero(occ)
    c_a = col[z_a, y_a, x_a]
    keep = c_a != 0
    voxels = np.stack([x_a[keep], y_a[keep], z_a[keep], c_a[keep]], axis=1).astype(np.uint8)
    return key, (sx, sy, sz), voxels.tobytes(), sink








def default_rom():
    if os.path.isfile(DEFAULT_ROM):
        return DEFAULT_ROM
    roms = sorted(glob.glob('roms/*.gba'))
    return roms[0] if roms else DEFAULT_ROM


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rom', nargs='?', default=default_rom())
    ap.add_argument('--palette-from',
                    help="an mGBA state taken on the field (default: locate in ROM)")
    ap.add_argument('--out', default='assets/dump/characters')
    ap.add_argument('--only', type=int, action='append', help='descriptor number(s) only')
    ap.add_argument('--jobs', type=int, default=os.cpu_count())
    args = ap.parse_args()

    start = time.time()
    rom = open(args.rom, 'rb').read()
    if args.palette_from:
        palette = rs.palette_from_state(args.palette_from)
        pal_src = args.palette_from
    else:
        pal_off, palette = rs.find_field_palette(rom)
        pal_src = f'ROM +0x{pal_off:X}' if pal_off is not None else 'none'
    if palette is None:
        sys.exit('could not locate field OBJ palette in ROM (pass --palette-from STATE)')

    rgb = [rs.rgb555(c) for c in palette]
    rgb[HAIR_DEEP] = (16, 18, 24)
    rgb[HAIR_MID] = (28, 32, 42)
    rgb[HAIR_HI] = (48, 52, 66)
    lum = np.array([r + g + b for r, g, b in rgb], dtype=np.int64)
    # .vox palette entry k is colour k + 1: voxel colours are palette indices.
    palette_rgba = b''.join(bytes((*rgb[k + 1], 255)) for k in range(255)) + bytes(4)

    sets = rs.find_sets(rom)
    chars = rs.find_characters(rom, sets, min_pointers=4)
    print(f'[rom] {len(sets)} sprite sets, {len(chars)} character descriptors '
          f'(palette from {pal_src})')
    _init(lum)

    indices = {}

    def pic(si, k):
        if (si, k) not in indices:
            indices[(si, k)] = rs.piece_indices(sets[si][k])
        return indices[(si, k)]

    seen = {}
    tasks = []
    # Process descriptors with more animations first so primary characters name
    # shared frames before 1-animation cutscene/NPC duplicates.
    order = sorted(range(len(chars)), key=lambda i: (-len(chars[i]['anims']), i))
    for di in order:
        if args.only and di not in args.only:
            continue
        ch = chars[di]
        for g, dirs in enumerate(ch['anims']):
            for d, (si, k, count) in enumerate(dirs):
                for f in range(count):
                    piece = sets[si][k + f]
                    if piece['semi']:
                        continue
                    rgba = rs.piece_rgba(piece, piece['data'], palette)
                    sig = rs.signature(rgba, piece['w'], piece['h'])
                    if sig in seen:
                        continue
                    name = f'c{di:03d}/g{g:02d}_{LETTER[d]}{f}.vox'
                    seen[sig] = name
                    other = []
                    for v in VIEWS[d]:
                        vsi, vk, vcount = dirs[v]
                        other.append(pic(vsi, vk + f % vcount))
                    tasks.append(((sig, name, di, g, d, f, si, k + f), pic(si, k + f), *other))

    # Also cover the small handful of sprite sets not referenced by a 4-pointer
    # group (single-direction boss/monster animations such as King Cold).
    if not args.only:
        for si, run in enumerate(sets):
            for k, piece in enumerate(run):
                if piece['semi']:
                    continue
                rgba = rs.piece_rgba(piece, piece['data'], palette)
                sig = rs.signature(rgba, piece['w'], piece['h'])
                if sig in seen:
                    continue
                name = f's{si:03d}/p{k:02d}.vox'
                seen[sig] = name
                tasks.append(((sig, name, -1, 0, 0, k, si, k), pic(si, k), None, None, None))

    os.makedirs(args.out, exist_ok=True)
    lines = ['# Generated by tools/assets/make_characters.py from the ROM you own: one',
             '# voxel model per character frame. Do not edit: re-run it.',
             '# Models are derived game graphics; assets/dump/ stays out of git.']
    index = ['signature\tmodel\tcharacter\tanimation\tfacing\tframe\tset\tpiece\tsize\tsink']
    written = 0
    with ProcessPoolExecutor(max_workers=args.jobs, initializer=_init, initargs=(lum,)) as pool:
        for key, size, voxels, sink in pool.map(carve, tasks, chunksize=16):
            sig, name, di, g, d, f, si, k = key
            if size is None:
                continue
            path = os.path.join(args.out, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write_vox_raw(path, size, voxels, len(voxels) // 4, palette_rgba)
            written += 1
            lines.append(f'sprite {sig:016x} model={name}' + (f' offset=0,{-sink},0' if sink else ''))
            index.append(f'{sig:016x}\t{name}\t{di}\t{g}\t{rs.FACINGS[d]}\t{f}\t{si}\t{k}'
                         f'\t{size[0]}x{size[1]}x{size[2]}\t{sink}')
    tmp = os.path.join(args.out, 'characters.ini.tmp')
    with open(tmp, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    os.replace(tmp, os.path.join(args.out, 'characters.ini'))
    with open(os.path.join(args.out, 'index.tsv'), 'w') as f:
        f.write('\n'.join(index) + '\n')
    print(f'[models] {written} frames -> {args.out} ({time.time() - start:.1f} s)')


if __name__ == '__main__':
    main()
