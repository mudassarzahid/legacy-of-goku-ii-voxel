#!/usr/bin/env python3
"""Sculpted 2x SDF engine for weapons, projectiles, beams, and combat FX (scale 0.5).

Directional projectiles point -Y (south) so cardinal rotations and 8-way diagonals align cleanly.
"""
import math
import numpy as np

from npc_vox.palette import P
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

PROJECTILE_SPECS = {
    "ki_blast":        ("f0", "f1", "f2", "f3", "spark"),
    "explosion_fire":  ("f0", "f1", "f2", "f3"),
    "explosion_gold":  ("f0", "f1", "f2"),
    "flame_dart":      ("f0",),
    "flame_jet":       ("f0", "f1"),
    "flame_dart_diag": ("ssw", "sse", "nnw", "nne", "wsw", "wnw", "ese", "ene"),
    "flame_comet_diag":(
        "ssw_0", "ssw_1", "sse_0", "sse_1", "nnw_0", "nnw_1", "nne_0", "nne_1",
        "wsw_0", "wsw_1", "wnw_0", "wnw_1", "ese_0", "ese_1", "ene_0", "ene_1",
    ),
    "aura_ring":       ("f0", "f1", "f2", "f3"),
    "orb_gold":        ("f0", "f1", "f2"),
    "orb_cyan":        ("f0", "f1", "f2"),
    "orb_ice":         ("f0", "f1", "f2"),
    "wave_head":       ("f0", "f1", "f2", "flare"),
    "shockwave_white": ("f0", "f1", "f2", "f3"),
    "hit_star":        ("f0", "f1", "f2", "f3", "f4", "f5"),
    "beam_cyan":       ("head_0", "head_1", "seg_8", "seg_16", "seg_32", "flare_0", "flare_1", "spark"),
    "beam_spiral":     ("tip_0", "tip_1", "seg_8", "seg_16", "seg_32", "flare_0", "flare_1"),
    "beam_gold_pink":  ("head_0", "head_1", "seg_8", "seg_16", "seg_32", "flare_0", "flare_1", "spark"),
    "spark_electric":  ("f0", "f1"),
    "slash_cross":     ("f0", "f1", "f2", "f3"),
    "slash_arc":       ("f0", "f1", "f2"),
    "missile":         ("f0",),
    "spirit_bomb":     ("f0", "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9"),
    "laser_pellet":    ("f0", "f1"),
    "shuriken":        ("f0", "f1"),
    "smoke_puff":      ("f0", "f1", "f2", "f3"),
    "bomb":            ("f0", "f1", "f2"),
    "debris_fx":       ("fire_s", "fire_n", "fire_w", "fire_e", "meteor", "smoke_boom", "lava_s", "lava_n", "lava_w", "lava_e"),
}

_DIR_VECS = {
    "s":   (0.0, -1.0),
    "n":   (0.0,  1.0),
    "w":   (-1.0, 0.0),
    "e":   (1.0,  0.0),
    "ssw": (-0.42, -0.91),
    "wsw": (-0.91, -0.42),
    "sse": ( 0.42, -0.91),
    "ese": ( 0.91, -0.42),
    "nnw": (-0.42,  0.91),
    "wnw": (-0.91,  0.42),
    "nne": ( 0.42,  0.91),
    "ene": ( 0.91,  0.42),
}


def _grid(sx, sy, sz, z_off=0.0):
    scale = 0.50
    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * scale
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * scale
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * scale - z_off
    return np.meshgrid(zs, ys, xs, indexing="ij")


def _rot_to_vec(X, Y, dx, dy):
    """Rotate (X, Y) so canonical -Y maps to unit direction (dx, dy)."""
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    # Canonical -Y has forward (0, -1), right (1, 0). New forward = (ux, uy), right = (-uy, ux)
    rx, ry = -uy, ux
    Xc = X * rx + Y * ry
    Yc = -(X * ux + Y * uy)
    return Xc, Yc


# Core to rim, as the drawings glow.
_FLAME = tuple(P[n] for n in ("FIRE_CORE", "FIRE_HI", "MF_ORANGE", "FIRE_MID"))
_KI = tuple(P[n] for n in ("KI_CORE", "A16_HI", "MF_ORANGE", "MF_ORANGE"))
_GOLD = tuple(P[n] for n in ("KI_CORE", "A16_HI", "BLONDE_MID", "BLONDE_MID"))
_CYAN = tuple(P[n] for n in ("AQUA_CORE", "PLASMA_HI", "CYAN_HAIR_HI", "PLASMA_MID"))
_CYAN_BEAM = tuple(P[n] for n in ("KI_CORE", "CYAN_HAIR_HI", "BANDANA_B_HI", "BANDANA_B_MID"))
_PINK_GOLD = tuple(P[n] for n in ("KI_CORE", "BLONDE_MID", "HOT_HI", "HOT_HI"))
_TOWARD_CAMERA = (0.0, -0.64, 0.77)


def _cyan_color(d):
    ndl, _ = sdf_light_and_crease(d)
    cc = cel_ramp_4(ndl, *_CYAN, 0.45, 0.05, -0.35)
    cc = np.where(d < -1.25, _CYAN[0], cc)
    return np.where(d <= 0.0, cc, np.uint8(0))


def _glow_color(d, ramp4, t, light=_TOWARD_CAMERA):
    """Concentric rings around the point that faces `light`, like the drawn halos."""
    ndl, _ = sdf_light_and_crease(d, light=light)
    return np.where(d <= 0.0, cel_ramp_4(ndl, *ramp4, *t), np.uint8(0))


# Bolts and beams turn with their facing, so their rings centre on the top.
def _pink_gold_color(d):
    return _glow_color(d, _PINK_GOLD, (0.90, 0.52, -1.0), light=(0.0, 0.0, 1.0))


def _cyan_beam_color(d):
    return _glow_color(d, _CYAN_BEAM, (0.90, 0.84, 0.42), light=(0.0, 0.0, 1.0))


def _fire_color(d):
    return _glow_color(d, _FLAME, (0.97, 0.86, 0.55), light=(0.0, 0.0, 1.0))


def _ki_color(d):
    return _glow_color(d, _KI, (0.90, 0.60, -1.0), light=(0.0, 0.0, 1.0))


def _build_ki_blast(frame_name):
    Z, Y, X = _grid(28, 32, 24)
    zc = 6.0
    if frame_name == "spark":
        d = np.minimum(
            sd_capsule(X, Y, Z, -3.5, 0.0, zc, 3.5, 0.0, zc, 0.65),
            sd_capsule(X, Y, Z, 0.0, -3.5, zc, 0.0, 3.5, zc, 0.65),
        )
        d = np.minimum(d, sd_ellipsoid(X, Y, Z, 0.0, 0.0, zc, 1.8, 1.8, 1.8))
        return clean_isolated(_ki_color(d))
    idx = int(frame_name[-1])
    wob = (0.0, 0.55, -0.45, 0.35)[idx % 4]
    d_head = sd_ellipsoid(X, Y, Z, 0.0, -2.2, zc, 2.55, 2.75, 2.35)
    d_t0 = sd_bezier_spike(X, Y, Z, (0.0, -1.8, zc), (wob, 2.0, zc), (0.0, 6.2, zc + 0.3), 2.15, 1.25, 0.25, steps=7)
    d_t1 = sd_bezier_spike(X, Y, Z, (-1.4, -1.2, zc), (-2.3 + wob * 0.5, 1.8, zc + 0.4), (-1.8, 5.2, zc), 1.0, 0.6, 0.18, steps=5)
    d_t2 = sd_bezier_spike(X, Y, Z, ( 1.4, -1.2, zc), ( 2.3 - wob * 0.5, 1.8, zc - 0.3), ( 1.8, 5.0, zc), 1.0, 0.6, 0.18, steps=5)
    d_all = smin(d_head, np.minimum(d_t0, np.minimum(d_t1, d_t2)), 0.40)
    return clean_isolated(_ki_color(d_all))


def _build_explosion(kind, frame_name):
    idx = int(frame_name[-1])
    sx = 28 if idx == 0 else 56
    Z, Y, X = _grid(sx, sx, sx)
    zc = sx * 0.25
    gold_mode = kind == "explosion_gold"
    smoke_mode = kind == "smoke_puff"
    puffs = np.full_like(X, 1e6)
    if idx == 0:
        offs = [(0, 0, 0, 3.2), (-2.2, 1.0, 1.0, 1.9), (2.2, -1.0, 1.2, 1.9), (0, -2.0, -0.8, 1.8), (0.5, 2.0, -0.5, 1.8)]
    elif idx == 1:
        offs = [
            (0, 0, 0, 5.2), (-4.5, -2.8, 1.4, 3.6), (4.6, -2.4, 1.6, 3.6), (-3.8, 4.0, -1.2, 3.5),
            (4.2, 3.8, -1.4, 3.5), (0.2, 0.4, 4.8, 3.6), (-5.8, 0.8, -0.6, 2.9), (5.8, 0.6, 0.8, 2.9),
        ]
    elif idx == 2:
        # Hollow expanding ring of 8 outer puffs!
        offs = []
        r_ring = 8.4 if not gold_mode else 7.8
        rad = 3.2 if not gold_mode else 2.9
        for k in range(8):
            ang = 2.0 * math.pi * k / 8.0 + 0.2
            offs.append((r_ring * math.cos(ang), r_ring * math.sin(ang), math.sin(k * 1.7) * 1.4, rad))
    else:
        offs = []
        for k in range(10):
            ang = 2.0 * math.pi * k / 10.0
            r_ring = 10.2 if k % 2 == 0 else 7.2
            offs.append((r_ring * math.cos(ang), r_ring * math.sin(ang), (k % 3 - 1) * 1.8, 1.65))
    for ox, oy, oz, rad in offs:
        puffs = smin(puffs, sd_ellipsoid(X, Y, Z, ox, oy, zc + oz, rad, rad, rad * 0.92), 0.35)
    m = puffs <= 0.0
    ndl, _ = sdf_light_and_crease(puffs)
    if smoke_mode:
        col = np.where(m, cel_ramp_4(ndl, P["SMOKE_HI"], P["SMOKE_MID"], P["SMOKE_SH"], P["SMOKE_DEEP"], 0.40, 0.02, -0.35), np.uint8(0))
    elif gold_mode:
        col = np.where(m, cel_ramp_4(ndl, P["FIRE_CORE"], P["KI_GOLD"], P["FIRE_HI"], P["FIRE_MID"], 0.42, 0.04, -0.34), np.uint8(0))
    else:
        # Drawn as sandy dust, whatever the table calls it.
        col = np.where(m, cel_ramp_4(ndl, P["CREAM"], P["SKIN_W_HI"], P["TAN_HI"], P["HAT_SH"], 0.80, 0.30, -0.25), np.uint8(0))
    return clean_isolated(col)


def _flame_dart_sdf(X, Y, Z, zc):
    d_body = sd_bezier_spike(X, Y, Z, (0.0, -5.8, zc), (0.0, -1.0, zc), (0.0, 4.6, zc), 1.45, 1.35, 0.55, steps=6)
    d_ring = sd_ellipsoid(X, Y, Z, 0.0, 2.2, zc, 3.0, 0.75, 2.4)
    return d_body, d_ring


def _flame_comet_sdf(X, Y, Z, zc, phase):
    d_ball = sd_ellipsoid(X, Y, Z, 0.0, -5.2, zc, 4.4, 4.6, 3.8)
    s0 = 1.4 if phase == 0 else -1.4
    d_t0 = sd_bezier_spike(X, Y, Z, (0.0, -4.2, zc), (s0 * 0.5, 2.2, zc + 0.5), (0.0, 11.4, zc + 0.8), 3.6, 2.0, 0.35, steps=8)
    d_t1 = sd_bezier_spike(X, Y, Z, (-2.6, -3.5, zc), (-4.0, 2.6, zc), (-3.2, 8.8, zc - 0.5), 1.8, 1.0, 0.25, steps=6)
    d_t2 = sd_bezier_spike(X, Y, Z, ( 2.6, -3.5, zc), ( 4.0, 2.6, zc), ( 3.2, 8.8, zc + 0.4), 1.8, 1.0, 0.25, steps=6)
    return smin(d_ball, np.minimum(d_t0, np.minimum(d_t1, d_t2)), 0.55)


def _build_flame_projectile(proj_name, frame_name):
    if proj_name == "flame_dart":
        Z, Y, X = _grid(28, 30, 24)
        zc = 6.0
        d_b, d_r = _flame_dart_sdf(X, Y, Z, zc)
        col = _fire_color(np.minimum(d_b, d_r))
        col = np.where(d_r <= 0.0, P["FIRE_HI"], col)
        return clean_isolated(col)
    if proj_name == "flame_jet":
        Z, Y, X = _grid(28, 56, 24)
        zc = 6.0
        phase = int(frame_name[-1]) % 2
        return clean_isolated(_fire_color(_flame_comet_sdf(X, Y, Z, zc, phase)))
    if proj_name == "flame_dart_diag":
        Z, Y, X = _grid(30, 30, 24)
        zc = 6.0
        dx, dy = _DIR_VECS[frame_name]
        Xr, Yr = _rot_to_vec(X, Y, dx, dy)
        d_b, d_r = _flame_dart_sdf(Xr, Yr, Z, zc)
        col = _fire_color(np.minimum(d_b, d_r))
        col = np.where(d_r <= 0.0, P["FIRE_HI"], col)
        return clean_isolated(col)
    # flame_comet_diag: <dir>_<phase>
    d_tag, p_s = frame_name.split("_")
    phase = int(p_s) % 2
    Z, Y, X = _grid(56, 56, 28)
    zc = 7.0
    dx, dy = _DIR_VECS[d_tag]
    Xr, Yr = _rot_to_vec(X, Y, dx, dy)
    return clean_isolated(_fire_color(_flame_comet_sdf(Xr, Yr, Z, zc, phase)))


def _build_orb(kind, frame_name):
    idx = int(frame_name[-1])
    if kind == "spirit_bomb":
        phase = idx // 5
        sub = idx % 5
        size = (16, 28, 32, 54, 58)[sub]
        rad = (2.6, 4.6, 5.4, 9.2, 10.6)[sub]
        Z, Y, X = _grid(size, size, size)
        zc = size * 0.25
        d = np.sqrt(X * X + Y * Y + (Z - zc) ** 2) - rad
        col = _cyan_color(d)
        if phase == 1:
            col = np.where(d <= -rad * 0.25, P["KI_CORE"], col)
        return clean_isolated(col)
    size = (16, 28, 32)[min(idx, 2)]
    rad = (2.6, 4.6, 5.2)[min(idx, 2)]
    Z, Y, X = _grid(size, size, size)
    zc = size * 0.25
    d = np.sqrt(X * X + Y * Y + (Z - zc) ** 2) - rad
    if kind == "orb_gold":
        # The smallest frame is a gold spark in a pink halo.
        col = _glow_color(d, _PINK_GOLD if idx == 0 else _GOLD, (0.94, 0.62, -1.0))
    elif kind == "orb_cyan":
        col = _cyan_color(d)
    else:
        m = d <= 0.0
        ndl, _ = sdf_light_and_crease(d)
        col = np.where(m, cel_ramp_4(ndl, P["WHITE_HI"], P["SKY_HI"], P["SKY_MID"], P["SKY_SH"], 0.45, 0.05, -0.35), np.uint8(0))
        col = np.where(d <= -rad * 0.35, P["WHITE_HI"], col)
    return clean_isolated(col)


def _build_wave_head(frame_name):
    Z, Y, X = _grid(56, 56, 44)
    zc = 10.5
    if frame_name == "flare":
        # Crescent impact aura opening toward -Y
        theta = np.arctan2(Y, X)
        r_xy = np.sqrt(X * X + Y * Y)
        d_tor = np.sqrt((r_xy - 8.5) ** 2 + (Z - zc) ** 2) - 2.1
        d_open = np.maximum(d_tor, np.where(theta > 0.7, 3.0, -3.0))
        col = _cyan_color(d_open)
        return clean_isolated(col)
    idx = int(frame_name[-1]) % 3
    wob = (0.0, 0.8, -0.8)[idx]
    d_head = sd_ellipsoid(X, Y, Z, 0.0, -3.5, zc, 7.2, 7.6, 6.2)
    d_w0 = sd_bezier_spike(X, Y, Z, (0.0, -1.5, zc), (wob, 5.5, zc + 0.5), (0.0, 12.2, zc), 5.6, 3.2, 0.55, steps=7)
    d_w1 = sd_bezier_spike(X, Y, Z, (-4.2, -1.0, zc), (-5.8, 4.8, zc), (-4.6, 10.6, zc - 0.8), 2.4, 1.3, 0.35, steps=6)
    d_w2 = sd_bezier_spike(X, Y, Z, ( 4.2, -1.0, zc), ( 5.8, 4.8, zc), ( 4.6, 10.6, zc + 0.8), 2.4, 1.3, 0.35, steps=6)
    d_all = smin(d_head, np.minimum(d_w0, np.minimum(d_w1, d_w2)), 0.70)
    col = _cyan_color(d_all)
    col = np.where(d_head <= -1.6, P["KI_CORE"], col)
    return clean_isolated(col)


def _build_beam(proj_name, frame_name):
    paint = _cyan_beam_color if proj_name == "beam_cyan" else _pink_gold_color
    zc = 7.0
    if frame_name.startswith("seg_"):
        length_px = int(frame_name.split("_")[1])
        sy = max(16, length_px * 2)
        Z, Y, X = _grid(20, sy, 28)
        hl = length_px * 0.5
        if proj_name == "beam_spiral":
            d_core = sd_capsule(X, Y, Z, 0.0, -hl, zc, 0.0, hl, zc, 2.0, 2.0)
            cx = 2.7 * np.cos(Y * 0.85)
            cz = zc + 2.7 * np.sin(Y * 0.85)
            d_coil = np.sqrt((X - cx) ** 2 + (Z - cz) ** 2) - 0.95
            # Bands along the shaft: hot pink either side of a bright seam, in an orange coil.
            bands = np.select([X < -0.9, X < -0.3, X < 0.3, X < 0.9],
                              [P["HOT_SH"], P["SSJ_HI_B"], P["A16_HI"], P["MF_ORANGE"]], P["HOT_DEEP"]).astype(np.uint8)
            col = np.where(d_core <= 0.0, bands, np.uint8(0))
            return np.where(d_coil <= 0.0, np.where(Z > zc, P["BOOT_HI"], P["FIRE_MID"]), col)
        d_c = sd_capsule(X, Y, Z, 0.0, -hl, zc, 0.0, hl, zc, 2.8, 2.8)
        return paint(d_c)
    if frame_name == "spark":
        Z, Y, X = _grid(16, 16, 20)
        d = np.sqrt(X * X + Y * Y + (Z - zc) ** 2) - 2.2
        return clean_isolated(paint(d))
    if frame_name.startswith(("head_", "tip_")):
        big = frame_name.endswith("1")
        Z, Y, X = _grid(30, 32, 28)
        r = 4.6 if big else 3.2
        d_b = sd_ellipsoid(X, Y, Z, 0.0, -2.5, zc, r, r * 1.15, r * 0.9)
        d_t = sd_capsule(X, Y, Z, 0.0, -2.0, zc, 0.0, 6.5, zc, r * 0.75, 1.5)
        d_all = smin(d_b, d_t, 0.45)
        if proj_name == "beam_spiral":
            d_s1 = sd_bezier_spike(X, Y, Z, (0, -4, zc), (-4.8, 1.5, zc + 3.2), (-2.2, 6.0, zc - 2.4), 1.1, 0.8, 0.25, steps=6)
            d_s2 = sd_bezier_spike(X, Y, Z, (0, -4, zc), ( 4.8, 1.5, zc - 3.2), ( 2.2, 6.0, zc + 2.4), 1.1, 0.8, 0.25, steps=6)
            col = paint(d_all)
            col = np.where((d_s1 <= 0.0) | (d_s2 <= 0.0), P["BOOT_HI"], col)
            return clean_isolated(col)
        col = paint(d_all)
        return clean_isolated(col)
    # flare_0, flare_1: muzzle/impact splash fanning out at -Y
    big = frame_name.endswith("1")
    Z, Y, X = _grid(32, 32, 30)
    sc = 1.25 if big else 1.0
    d_c = sd_ellipsoid(X, Y, Z, 0.0, 2.0, zc, 4.0 * sc, 2.8, 3.6 * sc)
    sp = [
        ((0, 2, zc), (0, -4.5 * sc, zc), (0, -6.5 * sc, zc), 2.4, 1.5, 0.4),
        ((-2, 2, zc), (-5.2 * sc, -3.0, zc + 1.5), (-6.8 * sc, -4.2, zc + 2.2), 1.8, 1.1, 0.3),
        (( 2, 2, zc), ( 5.2 * sc, -3.0, zc - 1.5), ( 6.8 * sc, -4.2, zc - 2.2), 1.8, 1.1, 0.3),
        ((0, 2, zc), (0, -3.0, zc + 4.8 * sc), (0, -4.2, zc + 6.4 * sc), 1.8, 1.1, 0.3),
    ]
    for p0, p1, p2, r0, r1, r2 in sp:
        d_c = smin(d_c, sd_bezier_spike(X, Y, Z, p0, p1, p2, r0, r1, r2, steps=5), 0.35)
    return clean_isolated(paint(d_c))


def _build_ring_or_star(proj_name, frame_name):
    idx = int(frame_name[-1])
    if proj_name == "aura_ring":
        sx = 56 if idx >= 2 else 52
        sy = 56 if idx >= 2 else 28
        Z, Y, X = _grid(sx, sy, 20)
        zc = 2.0
        rx, ry = ((6.2, 3.2), (8.6, 4.4), (10.8, 10.8), (12.6, 12.6))[idx % 4]
        rn = np.sqrt((X / rx) ** 2 + (Y / ry) ** 2)
        d = np.sqrt(((rn - 1.0) * 8.0) ** 2 + (Z - zc) ** 2) - (0.85 if idx < 3 else 0.55)
        return clean_isolated(_glow_color(d, _GOLD, (0.97, -0.20, -1.0)))
    if proj_name == "shockwave_white":
        size = (16, 30, 56, 56)[idx % 4]
        Z, Y, X = _grid(size, size, 28)
        zc = 6.5
        if idx <= 1:
            rad = 2.4 if idx == 0 else 5.2
            d = np.sqrt(X * X + Y * Y + (Z - zc) ** 2) - rad
        else:
            r_maj = 9.0 if idx == 2 else 11.4
            r_min = 2.5 if idx == 2 else 1.2
            d = np.sqrt((np.sqrt(X * X + Y * Y) - r_maj) ** 2 + (Z - zc) ** 2) - r_min
        m = d <= 0.0
        ndl, _ = sdf_light_and_crease(d)
        return clean_isolated(np.where(m, cel_ramp_4(ndl, P["EYE_SPARK"], P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], 0.4, 0.0, -0.4), np.uint8(0)))
    if proj_name == "hit_star":
        size = (16, 30, 56, 56, 56, 56)[idx % 6]
        Z, Y, X = _grid(size, size, size)
        zc = size * 0.25
        rad = (2.2, 3.4, 4.8, 3.6, 2.2, 1.4)[idx % 6]
        ray = (2.8, 6.2, 11.5, 12.6, 13.0, 13.4)[idx % 6]
        r_beam = 1.2 if idx < 4 else 0.72
        d = np.sqrt(X * X + Y * Y + (Z - zc) ** 2) - rad
        dirs = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (0.7, 0.7, 0), (-0.7, -0.7, 0), (0.7, -0.7, 0), (-0.7, 0.7, 0)]
        for dx, dy, dz in dirs:
            p_end = (dx * ray, dy * ray, zc + dz * ray)
            p_start = (dx * 1.5, dy * 1.5, zc + dz * 1.5) if idx < 5 else (dx * (ray * 0.65), dy * (ray * 0.65), zc + dz * (ray * 0.65))
            d = np.minimum(d, sd_capsule(X, Y, Z, *p_start, *p_end, r_beam, 0.35))
        return clean_isolated(_glow_color(d, _GOLD, (0.96, 0.60, -1.0)))
    if proj_name == "spark_electric":
        Z, Y, X = _grid(28, 28, 24)
        zc = 6.0
        rot = 0.0 if idx == 0 else 0.78
        ca, sa = math.cos(rot), math.sin(rot)
        d = np.sqrt(X * X + Y * Y + (Z - zc) ** 2) - 1.8
        for k in range(4):
            a = k * math.pi / 2.0 + rot
            vx, vy = math.cos(a), math.sin(a)
            d = np.minimum(d, sd_bezier_spike(X, Y, Z, (vx, vy, zc), (vx * 3.4 - vy * 1.2, vy * 3.4 + vx * 1.2, zc + 1.0), (vx * 5.8, vy * 5.8, zc), 0.75, 0.55, 0.2, steps=5))
        _ = ca, sa
        return clean_isolated(np.where(d <= 0.0, np.where(d < -0.35, P["KI_CORE"], P["KI_GOLD"]), np.uint8(0)))
    # slash_cross
    size = 30 if idx == 0 else 56
    Z, Y, X = _grid(size, size, size)
    zc = size * 0.25
    reach = (5.8, 8.8, 11.4, 12.2)[idx % 4]
    thick = (1.35, 1.45, 1.05, 0.65)[idx % 4]
    rot = 0.78 if idx % 2 == 1 else 0.0
    Xr = X * math.cos(rot) - (Z - zc) * math.sin(rot)
    Zr = X * math.sin(rot) + (Z - zc) * math.cos(rot)
    d1 = sd_capsule(Xr, Y, Zr, -reach, 0.0, 0.0, reach, 0.0, 0.0, thick, 0.35)
    d2 = sd_capsule(Xr, Y, Zr, 0.0, 0.0, -reach, 0.0, 0.0, reach, thick, 0.35)
    d = np.minimum(d1, d2)
    return np.where(d <= 0.0, np.where(d < -0.35, P["ARC_HI"], P["KI_GOLD"]), np.uint8(0))


def _build_misc_weapon(proj_name, frame_name):
    if proj_name == "slash_arc":
        idx = int(frame_name[-1])
        sx = 32 if idx == 0 else 58
        sy = 24 if idx < 2 else 36
        Z, Y, X = _grid(sx, sy, 20)
        zc = 5.5
        span = 6.2 if idx == 0 else 11.8
        curve = -3.8 if idx == 0 else (-4.8 if idx == 1 else -7.5)
        d_arc = sd_bezier_spike(X, Y, Z, (-span, 2.2, zc), (0.0, curve, zc), (span, 2.2, zc), 0.55, 1.45, 0.55, steps=12, flat_axis=(0, 0, 1), flat_scale=0.38)
        if idx >= 1:
            d_arc2 = sd_bezier_spike(X, Y, Z, (-span * 0.8, 3.6, zc), (0.0, curve + 2.2, zc), (span * 0.8, 3.6, zc), 0.35, 0.85, 0.35, steps=10, flat_axis=(0, 0, 1), flat_scale=0.35)
            d_arc = np.minimum(d_arc, d_arc2)
        return clean_isolated(np.where(d_arc <= 0.0, np.where(d_arc < -0.30, P["ARC_HI"], P["KI_GOLD"]), np.uint8(0)))

    if proj_name == "missile":
        Z, Y, X = _grid(24, 32, 24)
        zc = 6.0
        # Steel cylindrical body pointing -Y: rounded silver/red warhead at -Y, tail fins at +Y
        d_tube = sd_capsule(X, Y, Z, 0.0, -5.2, zc, 0.0, 5.2, zc, 2.05, 2.05)
        d_fin_h = sd_round_box(X, Y, Z, 0.0, 4.6, zc, 3.8, 1.4, 0.45, 0.15)
        d_fin_v = sd_round_box(X, Y, Z, 0.0, 4.6, zc, 0.45, 1.4, 3.6, 0.15)
        d_all = smin(d_tube, np.minimum(d_fin_h, d_fin_v), 0.25)
        m = d_all <= 0.0
        ndl, _ = sdf_light_and_crease(d_all)
        mc = cel_ramp_4(ndl, P["WHITE_HI"], P["STEEL_HI"], P["STEEL_MID"], P["STEEL_SH"], 0.42, 0.02, -0.38)
        # Red warhead stripe + thruster glow on tail
        mc = np.where(m & (Y >= -4.2) & (Y <= -2.0), cel_ramp_4(ndl, P["RED_HI"], P["RED_MID"], P["RED_SH"], P["RED_DEEP"]), mc)
        mc = np.where(m & (Y > 5.8), P["FIRE_HI"], mc)
        mc = np.where(m, mc, np.uint8(0))
        return clean_isolated(mc)

    if proj_name == "laser_pellet":
        Z, Y, X = _grid(16, 18, 16)
        zc = 4.0
        w = 2.4 if frame_name == "f1" else 1.8
        d = sd_capsule(X, Y, Z, 0.0, -w, zc, 0.0, w, zc, 1.35, 1.35)
        return clean_isolated(_cyan_color(d))

    if proj_name == "shuriken":
        Z, Y, X = _grid(20, 20, 14)
        zc = 3.5
        rot = 0.785 if frame_name == "f1" else 0.0
        Xr = X * math.cos(rot) - Y * math.sin(rot)
        Yr = X * math.sin(rot) + Y * math.cos(rot)
        d = np.full_like(X, 1e6)
        for bx, by in ((-1.0, 0.0), (1.0, 0.0), (0.0, -1.0), (0.0, 1.0)):
            d = np.minimum(d, sd_bezier_spike(Xr, Yr, Z, (0.0, 0.0, zc), (bx * 2.2, by * 2.2, zc), (bx * 4.5, by * 4.5, zc), 1.15, 0.72, 0.14, steps=6))
        d = np.minimum(d, sd_ellipsoid(Xr, Yr, Z, 0.0, 0.0, zc, 1.35, 1.35, 0.75))
        d = np.maximum(d, np.abs(Z - zc) - 0.75)
        m = d <= 0.0
        r_xy = np.sqrt(Xr * Xr + Yr * Yr)
        sc = np.where(m, np.where((Xr * Yr >= 0.0), P["KI_GOLD"], P["FIRE_HI"]), np.uint8(0))
        sc = np.where(m & (r_xy < 0.85), P["DARK_DEEP"], sc)
        return clean_isolated(sc)

    if proj_name == "bomb":
        idx = int(frame_name[-1]) % 3
        Z, Y, X = _grid(30, 30, 34)
        # Black cast-iron spherical bomb resting cleanly on ground (Z>=0) with top collar + rope fuse + sparks
        d_sph = sd_ellipsoid(X, Y, Z, 0.0, 0.0, 5.6, 5.4, 5.4, 5.4)
        d_sph = np.maximum(d_sph, -Z)
        d_col = sd_capsule(X, Y, Z, 0.0, 0.0, 9.8, 0.0, 0.0, 11.4, 1.9, 1.9)
        d_fuse = sd_bezier_spike(X, Y, Z, (0.0, 0.0, 11.2), (1.4, -0.5, 13.0), (3.0, -1.2, 13.6), 0.55, 0.45, 0.35, steps=5)
        m_s = d_sph <= 0.0
        ndl, _ = sdf_light_and_crease(d_sph)
        bc = np.where(m_s, cel_ramp_4(ndl, P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"], P["HAIR_DEEP"], 0.35, -0.1, -0.45), np.uint8(0))
        bc = np.where(m_s & (X < -1.2) & (Y < -1.5) & (Z > 6.5) & (Z < 9.2), P["WHITE_HI"], bc)
        bc = np.where(d_col <= 0.0, P["STEEL_MID"], bc)
        bc = np.where(d_fuse <= 0.0, P["TAN_MID"], bc)
        tip = (3.0, -1.2, 13.6)
        r_sp = (1.6, 2.2, 1.2)[idx]
        d_sp = np.sqrt((X - tip[0]) ** 2 + (Y - tip[1]) ** 2 + (Z - tip[2]) ** 2) - r_sp
        bc = np.where(d_sp <= 0.0, np.where(d_sp < -0.4, P["KI_CORE"], P["FIRE_MID"]), bc)
        return clean_isolated(bc)

    # debris_fx: fire_s/n/w/e, meteor, smoke_boom, lava_s/n/w/e
    if frame_name == "meteor":
        Z, Y, X = _grid(52, 52, 52)
        zc = 12.5
        d = np.sqrt(X * X + Y * Y + (Z - zc) ** 2) - 7.6
        spikes = [(-6, -3, 3), (6, -3, 3), (-5, 5, 4), (5, 5, 4), (0, -7, -2), (0, 6, -4), (-4, 0, -6), (4, 0, -6)]
        for sx_p, sy_p, sz_p in spikes:
            d = smin(d, sd_bezier_spike(X, Y, Z, (0, 0, zc), (sx_p * 0.9, sy_p * 0.9, zc + sz_p * 0.9), (sx_p * 1.4, sy_p * 1.4, zc + sz_p * 1.4), 2.2, 1.1, 0.25, steps=5), 0.3)
        m = d <= 0.0
        ndl, _ = sdf_light_and_crease(d)
        col = np.where(m, cel_ramp_4(ndl, P["SMOKE_HI"], P["SMOKE_MID"], P["SMOKE_SH"], P["SMOKE_DEEP"], 0.4, 0.0, -0.35), np.uint8(0))
        r_c = np.sqrt(X * X + Y * Y + (Z - zc) ** 2)
        col = np.where(m & (r_c > 8.6), P["FIRE_MID"], col)
        return clean_isolated(col)
    if frame_name == "smoke_boom":
        Z, Y, X = _grid(52, 52, 52)
        zc = 12.5
        d_s = sd_ellipsoid(X, Y, Z, 0, 0, zc, 8.2, 8.2, 7.6)
        for ox, oy, oz, rad in ((-6, 2, 2, 4.2), (6, -2, 3, 4.2), (-3, -6, 1, 4.0), (4, 5, -2, 3.8)):
            d_s = smin(d_s, sd_ellipsoid(X, Y, Z, ox, oy, zc + oz, rad, rad, rad), 0.5)
        m = d_s <= 0.0
        ndl, _ = sdf_light_and_crease(d_s)
        col = np.where(m, cel_ramp_4(ndl, P["SMOKE_MID"], P["SMOKE_SH"], P["SMOKE_DEEP"], P["DARK_SH"], 0.4, 0.0, -0.35), np.uint8(0))
        d_f = sd_ellipsoid(X, Y, Z, -1.5, -5.0, zc - 1.5, 4.2, 3.6, 3.8)
        col = np.where(d_f <= 0.0, np.where(d_f < -1.2, P["KI_GOLD"], P["FIRE_MID"]), col)
        return clean_isolated(col)
    # fire_<d> or lava_<d>
    kind_f, d_tag = frame_name.split("_")
    size = 28 if kind_f == "fire" else 52
    Z, Y, X = _grid(size, size, 28)
    zc = 7.0
    Xr, Yr = _rot_to_vec(X, Y, *_DIR_VECS[d_tag])
    if kind_f == "fire":
        d_all = sd_ellipsoid(Xr, Yr, Z, 0, -1.5, zc, 3.4, 3.6, 3.0)
        for xo, xp in ((-2.0, -2.5), (0.0, 0.0), (2.0, 2.5)):
            d_all = smin(d_all, sd_bezier_spike(Xr, Yr, Z, (xo, -1.0, zc), (xp, 3.0, zc + 1.2), (xp * 1.1, 6.2, zc + 0.5), 1.5, 0.9, 0.25, steps=5), 0.35)
        return clean_isolated(_fire_color(d_all))
    d_l = sd_ellipsoid(Xr, Yr, Z, 0, -3.5, zc, 5.2, 6.5, 4.5)
    for xo in (-4.5, 0.0, 4.5):
        d_l = smin(d_l, sd_bezier_spike(Xr, Yr, Z, (xo * 0.7, -1.0, zc), (xo, 4.5, zc), (xo * 1.2, 10.5, zc - 1.5), 2.2, 1.3, 0.35, steps=6), 0.45)
    return clean_isolated(_fire_color(d_l))


def build_projectile(proj_name, frame_name):
    """Build 2x sculpted voxel grid col[z, y, x] for any weapon, projectile, beam, or FX frame."""
    if proj_name == "ki_blast":
        col = _build_ki_blast(frame_name)
    elif proj_name in ("explosion_fire", "explosion_gold", "smoke_puff"):
        col = _build_explosion(proj_name, frame_name)
    elif proj_name in ("flame_dart", "flame_jet", "flame_dart_diag", "flame_comet_diag"):
        col = _build_flame_projectile(proj_name, frame_name)
    elif proj_name in ("orb_gold", "orb_cyan", "orb_ice", "spirit_bomb"):
        col = _build_orb(proj_name, frame_name)
    elif proj_name == "wave_head":
        col = _build_wave_head(frame_name)
    elif proj_name in ("beam_cyan", "beam_spiral", "beam_gold_pink"):
        col = _build_beam(proj_name, frame_name)
    elif proj_name in ("aura_ring", "shockwave_white", "hit_star", "spark_electric", "slash_cross"):
        col = _build_ring_or_star(proj_name, frame_name)
    elif proj_name in ("slash_arc", "missile", "laser_pellet", "shuriken", "bomb", "debris_fx"):
        col = _build_misc_weapon(proj_name, frame_name)
    else:
        raise ValueError(f"Unknown projectile spec: {proj_name}")
    assert max(col.shape) <= 255, f"Projectile grid too large: {col.shape}"
    return col
