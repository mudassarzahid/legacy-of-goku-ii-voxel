#!/usr/bin/env python3
"""Generate the shed insect skin (10/16), ice sheet (13/3), and snow stump (13/8).

Writes models to assets/models/nature/, bound in assets/packs/world/field_finds.ini.

Run from the repository root:
  python3 tools/assets/nature/make_field_finds.py
"""

import math
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import hollow_interior, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3] / "assets"
OUT = ROOT / "models" / "nature"


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1.0 - h) + a * h - k * h * (1.0 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def sd_ellipsoid(x, y, z, cx, cy, cz, rx, ry, rz):
    dx = (x - cx) / rx
    dy = (y - cy) / ry
    dz = (z - cz) / rz
    k0 = np.sqrt(dx * dx + dy * dy + dz * dz + 1e-12)
    k1 = np.sqrt((dx / rx) ** 2 + (dy / ry) ** 2 + (dz / rz) ** 2 + 1e-12)
    return k0 * (k0 - 1.0) / k1


def sd_capsule(x, y, z, ax, ay, az, bx, by, bz, ra, rb=None):
    if rb is None:
        rb = ra
    abx, aby, abz = bx - ax, by - ay, bz - az
    len2 = abx * abx + aby * aby + abz * abz + 1e-12
    t = np.clip(((x - ax) * abx + (y - ay) * aby + (z - az) * abz) / len2, 0.0, 1.0)
    px = ax + t * abx
    py = ay + t * aby
    pz = az + t * abz
    r = ra + t * (rb - ra)
    return np.sqrt((x - px) ** 2 + (y - py) ** 2 + (z - pz) ** 2 + 1e-12) - r


def sd_bezier_tube(x, y, z, p0, p1, p2, r0, r1, r2, steps=12):
    d = np.full_like(x, 1e6)
    pts = []
    rs = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        px = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        py = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        pz = mt * mt * p0[2] + 2 * mt * t * p1[2] + t * t * p2[2]
        r = mt * mt * r0 + 2 * mt * t * r1 + t * t * r2
        pts.append((px, py, pz))
        rs.append(r)
    for i in range(steps):
        d = np.minimum(d, sd_capsule(x, y, z, *pts[i], *pts[i + 1], rs[i], rs[i + 1]))
    return d


def sdf_light(d):
    """Compute top-front-left lighting and curvature from an SDF array (z, y, x)."""
    # +z up, +y north (so -y is south/front), +x east (so -x is west/left)
    gz, gy, gx = np.gradient(d)
    norm = np.sqrt(gx * gx + gy * gy + gz * gz + 1e-12)
    nx, ny, nz = gx / norm, gy / norm, gz / norm
    # Light from top-west-south (-x, -y, +z)
    lx, ly, lz = -0.45, -0.35, 0.82
    l_len = math.sqrt(lx * lx + ly * ly + lz * lz)
    ndl = (nx * lx + ny * ly + nz * lz) / l_len
    return ndl, nx, ny, nz


def clean_isolated(arr):
    """Remove single isolated voxels with fewer than 2 face neighbors."""
    solid = arr > 0
    nb = np.zeros(arr.shape, dtype=np.uint8)
    nb[1:, :, :] += solid[:-1, :, :]
    nb[:-1, :, :] += solid[1:, :, :]
    nb[:, 1:, :] += solid[:, :-1, :]
    nb[:, :-1, :] += solid[:, 1:, :]
    nb[:, :, 1:] += solid[:, :, :-1]
    nb[:, :, :-1] += solid[:, :, 1:]
    out = arr.copy()
    out[solid & (nb < 2)] = 0
    return out


def keep_largest_component(arr):
    """Keep only voxels connected to the largest 6-connected component."""
    arr = np.ascontiguousarray(arr, dtype=np.uint8)
    # Run BFS on surface voxels first? Better: fast numpy/collections BFS only on non-zero voxels!
    # Actually hollow interior is connected identically to solid volume for 6-connectedness,
    # except enclosed air cavities; checking the full grid with scipy if available is instant.
    try:
        from scipy.ndimage import label
        labeled, ncomp = label(arr > 0)
        if ncomp <= 1:
            return arr
        counts = np.bincount(labeled.ravel())
        counts[0] = 0
        best = int(np.argmax(counts))
        return np.where(labeled == best, arr, 0).astype(np.uint8)
    except ImportError:
        pass
    sz, sy, sx = arr.shape
    # Fast surface-only BFS when scipy is absent: erode interior, connect surface, or check full
    solid = arr > 0
    # Mark interior voxels (all 6 neighbors solid): they are guaranteed connected to their surface!
    interior = np.zeros_like(solid)
    interior[1:-1, 1:-1, 1:-1] = (
        solid[1:-1, 1:-1, 1:-1]
        & solid[:-2, 1:-1, 1:-1] & solid[2:, 1:-1, 1:-1]
        & solid[1:-1, :-2, 1:-1] & solid[1:-1, 2:, 1:-1]
        & solid[1:-1, 1:-1, :-2] & solid[1:-1, 1:-1, 2:]
    )
    surf = solid & ~interior
    # Every connected solid component has a surface shell, so BFS over surf finds them all.
    coords = np.argwhere(surf)
    if len(coords) == 0:
        return arr
    # Fast BFS using python list on solid mask, starting only from surface seeds;
    # wait: for <= 400k voxels let's check only surf with 26-connectivity or solid with fast index!
    s_bytes = solid.ravel()
    vis = bytearray(len(s_bytes))
    sxy = sx * sy
    best_comp = []
    for z0, y0, x0 in coords:
        idx0 = (int(z0) * sy + int(y0)) * sx + int(x0)
        if vis[idx0]:
            continue
        vis[idx0] = 1
        stack = [idx0]
        comp = [idx0]
        while stack:
            idx = stack.pop()
            z = idx // sxy
            rem = idx - z * sxy
            y = rem // sx
            x = rem - y * sx
            if x > 0 and s_bytes[idx - 1] and not vis[idx - 1]:
                vis[idx - 1] = 1; stack.append(idx - 1); comp.append(idx - 1)
            if x + 1 < sx and s_bytes[idx + 1] and not vis[idx + 1]:
                vis[idx + 1] = 1; stack.append(idx + 1); comp.append(idx + 1)
            if y > 0 and s_bytes[idx - sx] and not vis[idx - sx]:
                vis[idx - sx] = 1; stack.append(idx - sx); comp.append(idx - sx)
            if y + 1 < sy and s_bytes[idx + sx] and not vis[idx + sx]:
                vis[idx + sx] = 1; stack.append(idx + sx); comp.append(idx + sx)
            if z > 0 and s_bytes[idx - sxy] and not vis[idx - sxy]:
                vis[idx - sxy] = 1; stack.append(idx - sxy); comp.append(idx - sxy)
            if z + 1 < sz and s_bytes[idx + sxy] and not vis[idx + sxy]:
                vis[idx + sxy] = 1; stack.append(idx + sxy); comp.append(idx + sxy)
        if len(comp) > len(best_comp):
            best_comp = comp
    out = np.zeros(len(s_bytes), dtype=np.uint8)
    src = arr.ravel()
    if best_comp:
        idx_arr = np.array(best_comp, dtype=np.intp)
        out[idx_arr] = src[idx_arr]
    return out.reshape((sz, sy, sx))


def save_np_vox(name, col_zyx, palette, hollow=True):
    """Save a (sz, sy, sx) uint8 numpy array to OUT/name.vox."""
    col_u8 = np.ascontiguousarray(col_zyx, dtype=np.uint8)
    sz, sy, sx = col_u8.shape
    flat = bytearray(col_u8.tobytes())
    if hollow:
        flat = hollow_interior(sx, sy, sz, flat)
    path = OUT / f"{name}.vox"
    n = write_vox(str(path), sx, sy, sz, flat, palette)
    print(f"wrote {path.relative_to(ROOT.parent)} {sx}x{sy}x{sz}, {n} voxels")


def shell_wings(x, y, z):
    """Folded, veined plates. One fans out to the west, one stands on edge."""
    def blade(root, tip, breadth, bow):
        ax, ay, az = root
        dx, dy, dz = (end-start for end, start in zip(tip, root))
        length = math.hypot(dx, dy)
        t = ((x-ax)*dx + (y-ay)*dy) / length**2
        span = np.clip(t, 0, 1)
        across = ((y-ay)*dx - (x-ax)*dy) / length - bow*span*(1-span)
        width = 1.15 + breadth*np.maximum(0, np.sin(np.pi*span))**.72 + 1.6*(1-span)
        crown = np.maximum(0, 1-(across/width)**2)
        height = az + dz*span + crown*1.35
        vein = np.minimum(abs(across), abs(abs(across)-width*.72))
        ribs = np.maximum(0, 1-vein/.8)
        depth = abs(z-height) - (.65 + .58*crown + .57*ribs)
        border = np.maximum(abs(across)-width, length*np.maximum(-t, t-1))
        return np.maximum(depth, border), np.where(vein < .45, .22, -.09)

    west, grain = blade((-8, -3, 7), (-22, 6, 14), 3.4, 3)
    rear, ribs = blade((-7, 2.5, 8), (8, 11.5, 13.5), 1.45, 1.8)
    return np.minimum(west, rear), np.where(west < rear, grain, ribs)


def insect_legs(x, y, z):
    """Jointed, tapered cast skins with a small hooked spur on each ankle."""
    legs = np.full_like(x, 100)
    for hip, knee, ankle, claw in (
        ((-9, -4, 4), (-17, 0, 3.4), (-21, -2, 1), (-23, -2, .5)),
        ((-6, -7, 4), (-1, -11, 3.5), (-5.6, -15.1, 1.1), (-8, -14, .5)),
        ((-3, 4, 4), (-10, 8, 3), (-13, 10, 1), (-15, 9, .5)),
        ((1, -6, 4), (7, -4, 3.4), (11, -2, 1), (12, -3, .5)),
        ((5, 6, 4), (8, 11, 3), (14, 14, 1), (13, 15, .5)),
        ((9, -1, 4), (15, -3, 4), (20, 2, 1), (19, 4, .5)),
    ):
        for a, b, ra, rb in ((hip, knee, 1.85, 1.6), (knee, ankle, 1.3, .9), (ankle, claw, .95, .48)):
            legs = np.minimum(legs, sd_capsule(x, y, z, *a, *b, ra, rb))
        legs = np.minimum(legs, sd_ellipsoid(x, y, z, *knee, 1.9, 1.8, 1.65))
    return legs


def make_winged_reptile():
    """The discarded insect shell on the meadow. The file keeps its pack name."""
    z, y, x = np.indices((38, 64, 100), dtype=np.float32)*.5 + .25
    x, y = x-25, y-16
    u, v = .83*x+.557*y, .83*y-.557*x

    # Overlapping tergites narrow at the tail. Each has a rolled leading
    # edge and a darker return that is visible from the side and beneath.
    thorax = sd_ellipsoid(u, v, z, -5, .2, 5, 9.4, 10, 6.7)
    body = thorax
    for mid, width, high in ((3, 10, 6.6), (8, 9.6, 6.2), (12, 8.8, 5.6),
                             (15.5, 7.6, 5), (18.6, 6.1, 4.2), (21, 4.1, 3.1)):
        plate = sd_ellipsoid(u, v, z, mid, 0, high-.2, 5.5, width, high)
        body = np.minimum(body, plate)
    seam = np.maximum.reduce([abs(v-.35*np.sin(.4*u)) - 1.25, -u-9, u-18])
    inner = sd_ellipsoid(u, v, z, 4, 0, 6, 15.5, 6, 4.5)
    body = np.maximum(body, -np.minimum(inner, np.maximum(seam, 6-z)))
    skull = sd_ellipsoid(u, v, z, -15.6, .2, 4.9, 6.4, 5.7, 5.2)
    face = sd_ellipsoid(u, v, z, -18, 0, 4, 4.8, 3.7, 3.6)
    head = np.minimum(skull, face)
    for side in (-1, 1):
        jaw = sd_capsule(u, v, z, -18, side*2, 2.5, -23.2, side, .8, 1.5, .6)
        head = np.minimum(head, jaw)
    wing, veins = shell_wings(x, y, z)
    legs = insect_legs(x, y, z)
    d = np.minimum.reduce([body, head, legs, wing])
    light, _, _, _ = sdf_light(d)
    shade = light + np.where(wing == d, veins, 0)
    colors = np.clip(np.round(4.7 + 4*shade), 2, 9)
    # Raised glints run along the sloping edges of each plate.
    gleam = abs(v+4+.085*u)
    colors[(body == d) & (gleam < 1) & (z > 7) & (light > .65)] = 9
    colors[(body == d) & (inner < 1)] = 1
    colors[(body == d) & (seam < .5) & (z > 7)] = 1
    colors[(head == d) & (abs(u+12) < .55)] = 4
    col = np.where(d <= 0, colors, 0).astype(np.uint8)

    # Proud ruby lenses on the forward rim of the head, above the jaws.
    for side in (-1, 1):
        eye = sd_ellipsoid(u, v, z, -20.6, side*3, 5.4, 1.65, 1.55, 1.65)
        col[(eye < .55) & (d <= 0)] = 3
        col[eye < .12] = 10
        col[(eye < 0) & (z > 4.6)] = 11
        col[(eye < 0) & (z > 6)] = 12
        col[(eye < 0) & (z > 6.3) & (u < -21.2) & (abs(v-side*3) < .65)] = 13
    palette = [(20, 11, 9), (57, 29, 15), (78, 40, 21), (97, 50, 25), (116, 61, 29),
               (135, 72, 33), (157, 84, 37), (182, 101, 44), (214, 136, 82),
               (147, 5, 8), (234, 8, 9), (255, 43, 26), (255, 247, 221)]
    save_np_vox("winged_reptile", keep_largest_component(col), palette)


def make_ice_sheet():
    """Build the flat rounded blue ice sheet for map 13/3 (64x46x6 at scale 0.5)."""
    sx, sy, sz = 64, 46, 6
    vz, vy, vx = np.meshgrid(
        np.arange(sz, dtype=np.float32),
        np.arange(sy, dtype=np.float32),
        np.arange(sx, dtype=np.float32),
        indexing="ij",
    )
    wx = (vx + 0.5) * 0.5 - sx * 0.25   # -16..+16 px (east+)
    wy = (vy + 0.5) * 0.5 - sy * 0.25   # -11.5..+11.5 px (north+)
    wz = (vz + 0.5) * 0.5               # 0..3.0 px (up+)

    # Sampled from the 13/3 ice block art.
    palette = [
        (228, 255, 255),  # 1 soft frost glint
        (173, 255, 255),  # 2 pale icy cyan rim
        (148, 244, 248),  # 3 light aqua rim
        (148, 206, 255),  # 4 frosty pale sky-blue
        (96, 184, 255),   # 5 bright clear ice blue
        (56, 152, 255),   # 6 clear azure ice
        (33, 126, 250),   # 7 rich clear blue
        (33, 99, 231),    # 8 darker blue crystalline streak
        (18, 76, 202),    # 9 deep sapphire streak / rim shade
        (0, 52, 168),     # 10 cobalt lower bevel shadow
    ]

    # Organic slightly asymmetric frozen-puddle oval (~31 x 22 px)
    ang = np.arctan2(wy, wx)
    wobble = (
        1.0
        + 0.040 * np.sin(ang * 2.0 + 0.5)
        + 0.025 * np.cos(ang * 3.0 - 0.7)
        + 0.015 * np.sin(ang * 5.0 + 1.2)
    )
    nx_e = wx / (15.2 * wobble)
    ny_e = wy / (10.6 * wobble)
    r = np.sqrt(nx_e * nx_e + ny_e * ny_e + 1e-12)

    # Low smoothly rounded ice slab (~3.0 px crown, smooth convex bevel down to snow)
    surf_h = np.where(
        r <= 1.0,
        3.0 * np.power(np.maximum(0.0, 1.0 - np.power(np.clip(r, 0.0, 1.0), 3.0)), 0.36),
        0.0
    )
    solid = (r <= 1.0) & (wz <= surf_h) & (wz >= 0.0)

    # Outward horizontal normal for smooth bevel lighting (bright NW/W, deep shaded SE)
    rad_xy = np.sqrt(wx * wx + wy * wy + 1e-6)
    enx, eny = wx / rad_xy, wy / rad_xy
    rim_ndl = -0.58 * enx - 0.50 * eny

    # Organic subsurface crystalline flow & darker streaks across the clear blue core
    flow1 = np.sin(wx * 0.42 + wy * 0.25 + 1.1 * np.sin(wy * 0.28 - wx * 0.12))
    flow2 = np.cos(wx * 0.65 - wy * 0.52 + 0.8 * np.sin(wx * 0.30))
    # Subtle darker longitudinal/curved streaks inside the ice (echoing the 2D art's streaks)
    streak_l = np.exp(-((wx + 3.2 + 1.2 * np.sin(wy * 0.3)) / 1.9) ** 2) * (wy < 5.5) * (wy > -7.5)
    streak_r = np.exp(-((wx - 3.6 - 1.0 * np.sin(wy * 0.32 + 0.4)) / 1.8) ** 2) * (wy < 5.0) * (wy > -7.0)
    streak_c = np.exp(-((wy - 1.5 - 0.15 * wx * wx * 0.12) / 1.5) ** 2) * (np.abs(wx) < 6.5)

    # Continuous shade value for the blue ice interior
    core_s = 0.20 * flow1 + 0.12 * flow2 - 0.55 * np.maximum(streak_l, streak_r) - 0.22 * streak_c + 0.14 * rim_ndl * r

    col = np.full(wx.shape, 6, dtype=np.uint8)
    col = np.where(core_s > 0.24, 4, col)
    col = np.where((core_s > 0.06) & (core_s <= 0.24), 5, col)
    col = np.where((core_s > -0.14) & (core_s <= 0.06), 6, col)
    col = np.where((core_s > -0.34) & (core_s <= -0.14), 7, col)
    col = np.where((core_s > -0.54) & (core_s <= -0.34), 8, col)
    col = np.where(core_s <= -0.54, 9, col)

    # Light frosted ice rim around the perimeter (soft organic transition, wider on lit flanks)
    rim_start = 0.64 + 0.06 * np.sin(ang * 4.0 + 0.5) - 0.04 * rim_ndl
    in_rim = (r >= rim_start) & (r <= 1.0)
    rim_t = np.clip((r - rim_start) / np.maximum(0.05, 1.0 - rim_start), 0.0, 1.0)
    # Soft layered frosted aqua/pale-blue rim on top surface
    rim_c = np.where(
        rim_t > 0.52,
        np.where(rim_ndl > 0.15, 2, np.where(rim_ndl > -0.30, 3, 4)),
        np.where(rim_ndl > -0.15, 3, 4)
    )
    # Delicate frost highlights along the sunlit inner-rim crest (no harsh geometric stripes!)
    frost_glint = (
        in_rim & (rim_t > 0.35) & (rim_t < 0.78) & (rim_ndl > 0.25)
        & (flow1 + 0.5 * flow2 > 0.45) & (wz >= 1.5)
    )
    # Tiny soft specular crystal sparkle on upper-left dome face
    crystal_glint = (r < 0.62) & (wx < -1.0) & (wy > -1.0) & (flow1 > 0.72) & (flow2 > 0.35) & (wz >= 2.2)

    col = np.where(in_rim, rim_c, col)
    col = np.where(frost_glint | crystal_glint, 1, col)

    # Smooth refracted sapphire/cobalt gradient on the outermost beveled side edge (gradual, NO hard cut!)
    bevel_edge = r > 0.85
    edge_shade = rim_ndl + 0.45 * (wz / 3.0) - 0.65 * (r - 0.85) / 0.15
    col = np.where(bevel_edge & (edge_shade < -0.10), 6, col)
    col = np.where(bevel_edge & (edge_shade < -0.32), 7, col)
    col = np.where(bevel_edge & (edge_shade < -0.52), 8, col)
    col = np.where(bevel_edge & (edge_shade < -0.72), 9, col)
    col = np.where(bevel_edge & (edge_shade < -0.92), 10, col)
    # Subtle soft blue outer rim halo on bottom-most lit edge so it blends into snow cleanly
    col = np.where((wz < 0.7) & (r > 0.92) & (edge_shade >= -0.10), 4, col)

    col = np.where(solid, col, 0).astype(np.uint8)
    col = keep_largest_component(col)
    save_np_vox("ice_sheet", col, palette, hollow=False)


def make_snow_stump():
    """Build the snowed-in tree stump for map 13/8 (92x68x30 at scale 0.5)."""
    sx, sy, sz = 92, 68, 30
    vz, vy, vx = np.meshgrid(
        np.arange(sz, dtype=np.float32),
        np.arange(sy, dtype=np.float32),
        np.arange(sx, dtype=np.float32),
        indexing="ij",
    )
    wx = (vx + 0.5) * 0.5 - sx * 0.25   # -23..+23 px (east+)
    wy = (vy + 0.5) * 0.5 - sy * 0.25   # -17..+17 px (north+)
    wz = (vz + 0.5) * 0.5               # 0..15 px (up+)

    # Sampled from the 13/8 stump art.
    palette = [
        # 1..7: Warm gnarled oak bark & roots (lit orange-brown -> dark bark shadow)
        (218, 148, 84),   # 1 sunlit bark highlight
        (196, 114, 48),   # 2 warm lit orange-brown bark
        (166, 90, 34),    # 3 mid-warm bark
        (132, 68, 24),    # 4 mid brown bark
        (98, 49, 18),     # 5 shaded bark
        (68, 36, 16),     # 6 dark bark crevice
        (38, 26, 20),     # 7 deep bark shadow / dark right flank
        # 8..12: Cut top wood & concentric dark growth rings
        (184, 120, 62),   # 8 pale cut sapwood rim
        (146, 90, 44),    # 9 warm heartwood
        (106, 66, 34),    # 10 mid dark wood ring
        (66, 44, 28),     # 11 dark growth ring
        (26, 22, 22),     # 12 deep hollow interior / core shadow
        # 13..15: Drifted snow patches nestled in root crevices
        (255, 255, 255),  # 13 sunlit snow
        (222, 238, 255),  # 14 mid snow
        (178, 208, 244),  # 15 shaded blue-snow
    ]

    # Trunk center slightly north of root spread center (so roots flare forward onto snow)
    cx, cy = -0.5, 2.5
    rx = wx - cx
    ry = wy - cy
    ang = np.arctan2(ry, rx)
    rr = np.sqrt(rx * rx + ry * ry + 1e-12)

    # 1. Sturdy fluted oak trunk (z = 0..13.5 px), wider at base, slightly oval E-W
    # Fluted buttress lobes along the trunk sides
    flute = 1.0 + 0.14 * np.cos(ang * 5.0 + 0.4) + 0.08 * np.sin(ang * 8.0 - 0.5)
    t_h = np.clip(wz / 13.5, 0.0, 1.0)
    # Flared skirt at bottom, sturdy cylinder up to cut top at z=13.5
    flare = 1.0 + 0.65 * np.power(1.0 - t_h, 2.2)
    rx_t = 9.2 * flare * flute
    ry_t = 6.8 * flare * flute
    d_trunk = (np.sqrt((rx / rx_t) ** 2 + (ry / ry_t) ** 2 + 1e-12) - 1.0) * 8.0
    # Slightly angled/organic saw cut top around z = 13.2..13.8 px
    cut_z = 13.4 + 0.35 * np.sin(wx * 0.18) - 0.15 * (wx / 12.0)
    d_trunk = np.maximum(d_trunk, wz - cut_z)

    # 2. Spreading gnarled surface roots radiating over the snow (all around, prominent front & sides!)
    roots = np.full_like(wx, 1e6)
    root_specs = (
        # (ang_deg, length, r_base, r_mid, r_tip, z_base, bend_deg)
        (-168, 19.5, 3.4, 2.2, 0.9, 4.8,  10),   # far west root
        (-142, 20.5, 3.5, 2.3, 1.0, 4.6, -12),   # SW long gnarled root
        (-112, 18.5, 3.6, 2.3, 1.0, 5.0,  14),   # SSW root
        ( -82, 17.5, 3.4, 2.1, 0.9, 4.8, -10),   # south-center root
        ( -48, 19.0, 3.5, 2.2, 0.9, 4.4,  15),   # SE root (right dark side)
        ( -15, 19.5, 3.3, 2.1, 0.9, 4.2, -12),   # east root (beside hollow)
        (  25, 16.5, 3.2, 2.0, 0.9, 4.5,  10),   # NE rear root
        (  85, 14.5, 3.3, 2.0, 0.9, 4.6, -10),   # north rear root
        ( 145, 17.0, 3.4, 2.1, 0.9, 4.8,  12),   # NW rear root
    )
    for r_ang, length, rb, rm, rt, zb, bend in root_specs:
        a0 = math.radians(r_ang)
        a1 = math.radians(r_ang + bend)
        p0 = (cx + 5.5 * math.cos(a0), cy + 4.2 * math.sin(a0), zb)
        p1 = (cx + length * 0.56 * math.cos(a0), cy + length * 0.48 * math.sin(a0), zb * 0.48)
        p2 = (cx + length * math.cos(a1), cy + length * 0.80 * math.sin(a1), 0.7)
        roots = smin(roots, sd_bezier_tube(wx, wy, wz, p0, p1, p2, rb, rm, rt, steps=10), 0.7)
        # Small secondary fork twig near root tip on the front/side roots
        if r_ang < 0:
            af = math.radians(r_ang + bend * 2.2 + (18 if bend > 0 else -18))
            pf = (cx + length * 0.92 * math.cos(af), cy + length * 0.76 * math.sin(af), 0.6)
            roots = smin(roots, sd_capsule(wx, wy, wz, *p1, *pf, rm * 0.75, 0.65), 0.5)

    d = smin(d_trunk, roots, 1.3)

    # 3. Carve the DARK HOLLOW / CAVITY into the right (east / south-east) base of the stump!
    # Matches the iconic dark shadow/hollow on the right side in 13/8 art!
    hollow_cut = sd_ellipsoid(wx, wy, wz, cx + 8.6, cy - 2.6, 5.2, 5.4, 4.8, 5.0)
    hollow_inner = sd_ellipsoid(wx, wy, wz, cx + 6.2, cy - 1.5, 4.8, 4.6, 4.0, 4.2)
    hollow_d = smin(hollow_cut, hollow_inner, 1.0)
    d = smax(d, -hollow_d, 0.6)

    # Ground flat at wz = 0
    d = np.maximum(d, -wz)
    solid = d <= 0.0

    # Bark shading with vertical grain ridges
    ndl, nx, ny, nz = sdf_light(d)
    bark_grain = 0.16 * np.sin(ang * 22.0 + 0.5 * np.sin(wz * 0.8)) + 0.08 * np.cos(wx * 1.1 - wy * 0.9)
    # Right side of stump naturally deeper in shadow (like the 2D art!)
    east_shadow = -0.35 * np.clip((rx - 2.0) / 8.0, 0.0, 1.0)
    shade = ndl + 0.12 * nz + bark_grain + east_shadow

    col = np.full(wx.shape, 4, dtype=np.uint8)
    col = np.where(shade >= 0.55, 1, col)
    col = np.where((shade >= 0.28) & (shade < 0.55), 2, col)
    col = np.where((shade >= 0.05) & (shade < 0.28), 3, col)
    col = np.where((shade >= -0.18) & (shade < 0.05), 4, col)
    col = np.where((shade >= -0.42) & (shade < -0.18), 5, col)
    col = np.where((shade >= -0.68) & (shade < -0.42), 6, col)
    col = np.where(shade < -0.68, 7, col)

    # Deep dark hollow interior & charred/shadowed cavity rim on the right
    in_hollow_rim = (hollow_d < 1.8) & (wz < 11.2)
    in_hollow_deep = (hollow_d < 0.7) & (wz < 10.5)
    col = np.where(in_hollow_rim, 7, col)
    col = np.where(in_hollow_deep, 12, col)

    # Saw-cut flat top face with crisp concentric growth rings!
    on_top = (wz >= cut_z - 1.1) & (d_trunk <= 0.4)
    # Elliptical distance from center of cut face
    r_top = np.sqrt((rx / 9.2) ** 2 + (ry / 6.8) ** 2 + 1e-12)
    # Slight organic ring wobble
    r_ring = r_top + 0.035 * np.sin(ang * 3.0 + 0.5) + 0.02 * np.cos(ang * 5.0)
    ring_wave = np.cos(r_ring * 22.0)
    top_c = np.where(
        r_ring > 0.86, 5,                                        # outer bark rim
        np.where(
            r_ring > 0.76, 8,                                    # pale sapwood band
            np.where(
                r_ring < 0.22, 11,                               # dark pith center
                np.where(ring_wave > 0.35, 9, np.where(ring_wave > -0.25, 10, 11))
            )
        )
    )
    # Subtle radial drying crack in the cut top
    crack = (np.abs(ang - 0.35) < 0.07) & (r_ring > 0.15) & (r_ring < 0.75)
    top_c = np.where(crack, 12, top_c)
    col = np.where(on_top, top_c, col)

    # Small natural snow patches banked between the outer root forks (z < 2.2, outside trunk)
    snow_bank = (
        solid & ~on_top & (wz < 2.4) & (rr > 9.5) & (nz > 0.55)
        & (np.sin(ang * 9.0 + rr * 0.45) > 0.38)
    )
    snow_c = np.where(ndl > 0.35, 13, np.where(ndl > -0.1, 14, 15))
    col = np.where(snow_bank, snow_c, col)

    col = np.where(solid, col, 0).astype(np.uint8)
    col = clean_isolated(col)
    col = keep_largest_component(col)
    save_np_vox("snow_stump", col, palette, hollow=True)


def main():
    make_winged_reptile()
    make_ice_sheet()
    make_snow_stump()


if __name__ == "__main__":
    main()
