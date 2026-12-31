#!/usr/bin/env python3
"""MagicaVoxel .vox writer (via voxlib, with lossless 2-shell interior hollowing) and vectorized 3D SDF & cel-shading helpers."""
import numpy as np

from voxlib import write_vox_raw


def hollow_interior(col):
    """Keep a 2-voxel airtight shell (lossless for culling, corner AO, and ray shadows)."""
    occ = col != 0
    if occ.shape[0] < 5 or occ.shape[1] < 5 or occ.shape[2] < 5:
        return col
    # Fast separable 1D min-filter of width 5 (box erosion by radius 2 = exact 5x5x5 check)
    def erode5_axis0(a):
        p = np.pad(a, ((2, 2), (0, 0), (0, 0)), mode="constant", constant_values=False)
        return p[:-4] & p[1:-3] & p[2:-2] & p[3:-1] & p[4:]

    def erode5_axis1(a):
        p = np.pad(a, ((0, 0), (2, 2), (0, 0)), mode="constant", constant_values=False)
        return p[:, :-4] & p[:, 1:-3] & p[:, 2:-2] & p[:, 3:-1] & p[:, 4:]

    def erode5_axis2(a):
        p = np.pad(a, ((0, 0), (0, 0), (2, 2)), mode="constant", constant_values=False)
        return p[:, :, :-4] & p[:, :, 1:-3] & p[:, :, 2:-2] & p[:, :, 3:-1] & p[:, :, 4:]

    deep_inside = erode5_axis2(erode5_axis1(erode5_axis0(occ)))
    if not deep_inside.any():
        return col
    out = col.copy()
    out[deep_inside] = 0
    return out


def write_vox(path, col, pal, hollow=True):
    """Write a MagicaVoxel .vox file from col[z, y, x] uint8 palette indices (1..255)."""
    if hollow:
        col = hollow_interior(col)
    sz, sy, sx = col.shape
    zs, ys, xs = np.nonzero(col)
    xyzi = np.stack([xs, ys, zs, col[zs, ys, xs]], axis=1).astype(np.uint8)
    # Unlike the authored props, every unused entry is opaque black.
    rgba = b"".join(bytes((*(pal[k] if k < len(pal) else (0, 0, 0)), 255)) for k in range(256))
    write_vox_raw(path, (sx, sy, sz), xyzi.tobytes(), len(xs), rgba)


# ---------------------------------------------------------------------------
# Vectorized 3D SDF primitives
# ---------------------------------------------------------------------------
def sd_ellipsoid(X, Y, Z, cx, cy, cz, rx, ry, rz):
    px = (X - cx) / rx
    py = (Y - cy) / ry
    pz = (Z - cz) / rz
    k0 = np.sqrt(px * px + py * py + pz * pz + 1e-12)
    k1 = np.sqrt((px / rx) ** 2 + (py / ry) ** 2 + (pz / rz) ** 2 + 1e-12)
    return k0 * (k0 - 1.0) / k1


def sd_capsule(X, Y, Z, ax, ay, az, bx, by, bz, r0, r1=None):
    if r1 is None:
        r1 = r0
    pax, pay, paz = X - ax, Y - ay, Z - az
    bax, bay, baz = bx - ax, by - ay, bz - az
    ba2 = bax * bax + bay * bay + baz * baz + 1e-12
    h = np.clip((pax * bax + pay * bay + paz * baz) / ba2, 0.0, 1.0)
    dx = pax - bax * h
    dy = pay - bay * h
    dz = paz - baz * h
    r = r0 + (r1 - r0) * h
    return np.sqrt(dx * dx + dy * dy + dz * dz + 1e-12) - r


def sd_bezier_spike(X, Y, Z, p0, p1, p2, r0, r1, r2=0.15, steps=12, flat_axis=None, flat_scale=1.0):
    """Curved tapered anime hair clump or slash arc along quadratic Bezier p0->p1->p2."""
    d = np.full_like(X, 1e6, dtype=np.float32)
    ts = np.linspace(0.0, 1.0, steps + 1)
    pts, rads = [], []
    for t in ts:
        u = 1.0 - t
        px = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
        py = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
        pz = u * u * p0[2] + 2 * u * t * p1[2] + t * t * p2[2]
        r = u * u * r0 + 2 * u * t * r1 + t * t * r2
        pts.append((px, py, pz))
        rads.append(r)

    for i in range(steps):
        ax, ay, az = pts[i]
        bx, by, bz = pts[i + 1]
        pax, pay, paz = X - ax, Y - ay, Z - az
        bax, bay, baz = bx - ax, by - ay, bz - az
        ba2 = bax * bax + bay * bay + baz * baz + 1e-12
        h = np.clip((pax * bax + pay * bay + paz * baz) / ba2, 0.0, 1.0)
        dx = pax - bax * h
        dy = pay - bay * h
        dz = paz - baz * h
        if flat_axis is not None and flat_scale != 1.0:
            fx, fy, fz = flat_axis
            proj = dx * fx + dy * fy + dz * fz
            dx = dx + (flat_scale - 1.0) * proj * fx
            dy = dy + (flat_scale - 1.0) * proj * fy
            dz = dz + (flat_scale - 1.0) * proj * fz
        r = rads[i] + (rads[i + 1] - rads[i]) * h
        seg = np.sqrt(dx * dx + dy * dy + dz * dz + 1e-12) - r
        d = np.minimum(d, seg)
    return d


def sd_round_box(X, Y, Z, cx, cy, cz, bx, by, bz, r=0.25):
    qx = np.abs(X - cx) - (bx - r)
    qy = np.abs(Y - cy) - (by - r)
    qz = np.abs(Z - cz) - (bz - r)
    out = np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2 + np.maximum(qz, 0.0) ** 2)
    inside = np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0.0)
    return out + inside - r


def smin(a, b, k=0.5):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1.0 - h) + a * h - k * h * (1.0 - h)


def clean_isolated(col):
    """Remove any isolated 0-neighbor voxels."""
    occ = col != 0
    pad = np.pad(occ, 1)
    nbrs = (
        pad[2:, 1:-1, 1:-1].astype(np.int8)
        + pad[:-2, 1:-1, 1:-1].astype(np.int8)
        + pad[1:-1, 2:, 1:-1].astype(np.int8)
        + pad[1:-1, :-2, 1:-1].astype(np.int8)
        + pad[1:-1, 1:-1, 2:].astype(np.int8)
        + pad[1:-1, 1:-1, :-2].astype(np.int8)
    )
    return np.where(occ & (nbrs == 0), 0, col)


# ---------------------------------------------------------------------------
# Volumetric 3D Anime Cel Shading from SDF Gradients & Concave Valley Creases
# ---------------------------------------------------------------------------
def sdf_light_and_crease(d, light=(-0.38, -0.48, 0.79)):
    """Return (ndl, curv): unit normal dot `light` and Laplacian curvature of SDF `d`."""
    p = np.pad(d, 1, mode="edge")
    dz = p[2:, 1:-1, 1:-1] - p[:-2, 1:-1, 1:-1]
    dy = p[1:-1, 2:, 1:-1] - p[1:-1, :-2, 1:-1]
    dx = p[1:-1, 1:-1, 2:] - p[1:-1, 1:-1, :-2]
    inv_l = 1.0 / np.sqrt(dx * dx + dy * dy + dz * dz + 1e-8)
    lx, ly, lz = light
    ndl = (dx * lx + dy * ly + dz * lz) * inv_l

    mean_nb = (
        p[2:, 1:-1, 1:-1] + p[:-2, 1:-1, 1:-1]
        + p[1:-1, 2:, 1:-1] + p[1:-1, :-2, 1:-1]
        + p[1:-1, 1:-1, 2:] + p[1:-1, 1:-1, :-2]
    ) * (1.0 / 6.0)
    curv = mean_nb - d
    return ndl, curv


def cel_ramp_4(shade_val, c_hi, c_mid, c_sh, c_deep, t_hi=0.40, t_mid=-0.02, t_sh=-0.42):
    """Map continuous shade scalar into crisp 4-tone DBZ anime cel shading."""
    out = np.full(shade_val.shape, c_mid, dtype=np.uint8)
    out = np.where(shade_val >= t_hi, c_hi, out)
    out = np.where(shade_val < t_mid, c_sh, out)
    out = np.where(shade_val < t_sh, c_deep, out)
    return out
