#!/usr/bin/env python3
"""Generate tropical palm trees and the large jungle clearing tree in assets/models/nature/.

Writes palm_tree.vox, palm_tree_west.vox, palm_tree_dry.vox, and jungle_tree_big.vox.

Run from the repository root:
  python3 tools/assets/nature/make_palm_tree.py
"""
import math

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3_xor, write_vox_list  # noqa: E402

_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen

# Sampled from the Area 3 palm tree (BG0 crown + BG3 trunk).
PALM_PALETTE = [
    # 1..11: Tropical palm foliage (deep shadowed core -> sunlit yellow-lime tip)
    (28, 44, 32),     # 1: deepest under-canopy core
    (41, 65, 32),     # 2: GBA dark forest shadow (dominant shade, sampled)
    (32, 98, 65),     # 3: GBA cool deep teal-green shade (sampled)
    (28, 128, 56),    # 4: rich deep jungle green
    (32, 164, 65),    # 5: GBA rich emerald frond (sampled)
    (32, 189, 65),    # 6: GBA vibrant emerald frond (sampled)
    (32, 213, 65),    # 7: GBA bright emerald leaf (sampled)
    (52, 234, 65),    # 8: sunlit bright green
    (123, 248, 65),   # 9: GBA bright lime frond rib (sampled)
    (172, 255, 65),   # 10: GBA sunlit lime-yellow ridge (sampled)
    (205, 255, 65),   # 11: GBA peak sunlit yellow-lime burst (sampled)

    # 12..19: Blue-violet / lilac-grey ringed palm trunk (sampled from BG3)
    (0, 57, 123),     # 12: GBA deep navy-indigo east crevice (sampled)
    (32, 98, 172),    # 13: GBA cobalt-blue shade (sampled)
    (82, 88, 156),    # 14: cool slate-indigo mid-shade
    (123, 98, 172),   # 15: GBA violet-indigo midtone (sampled)
    (123, 164, 205),  # 16: GBA periwinkle-blue mid-light (sampled)
    (172, 164, 205),  # 17: GBA sunlit lavender-grey ring (sampled)
    (172, 189, 230),  # 18: GBA bright periwinkle highlight (sampled)
    (205, 189, 230),  # 19: GBA pale lilac-white sunlit bark (sampled)

    # 20..22: Dark under-crown collar & stem shadow
    (41, 41, 41),     # 20: GBA deep charcoal under-crown shade (sampled)
    (65, 65, 65),     # 21: GBA shaded palm husk collar (sampled)
    (74, 98, 49),     # 22: GBA warm olive-moss leaf base (sampled)
]

# West City street palms: taller orange ringed trunk and narrower green crown.
WEST_CITY_PALETTE = [
    (24, 65, 0), (24, 65, 0), (0, 123, 0), (0, 123, 0), (0, 156, 0), (0, 189, 0),
    (0, 222, 0), (24, 255, 24), (123, 255, 65), (172, 255, 65), (172, 255, 65),
    (98, 57, 32), (123, 57, 0), (139, 82, 41), (189, 106, 41), (205, 98, 0),
    (238, 115, 0), (255, 139, 24), (255, 172, 90),
    (41, 41, 41), (65, 65, 65), (98, 131, 0),
]
WEST_CITY_LIFT = 30      # trunk 8 tiles tall in the 2D art vs the Area 3 palm's ~5
WEST_CITY_SPREAD = 0.75  # crown 5 tiles across vs ~7

# Large jungle clearing tree: ~88 px crown on a thick, nearly straight trunk.
BIG_JUNGLE_TREE = dict(lift=10, crown=1.55, sag=0.7, density=1.45, girth=1.75,
                       foot_dx=0.0, top_dx=-4.0, bow=0.6, size=(100, 76))

# Area 29 riverside dry palm: blue-violet trunk under withered brown fronds.
DRY_PALETTE = [
    (52, 32, 18), (98, 57, 32), (98, 74, 65), (139, 82, 41), (172, 98, 65),
    (189, 106, 41), (205, 131, 82), (230, 164, 65), (255, 172, 90),
    (255, 205, 148), (255, 205, 148),
] + PALM_PALETTE[11:21] + [(98, 74, 65)]

# Planter box colors appended to WEST_CITY_PALETTE (indices 23..30) for sidewalk palms
WEST_CITY_PLANTER_PALETTE = WEST_CITY_PALETTE + [
    (248, 250, 252),  # 23: planter white rim highlight
    (226, 232, 238),  # 24: planter bright stone
    (196, 204, 214),  # 25: planter mid cool grey
    (162, 172, 184),  # 26: planter shaded side
    (128, 138, 152),  # 27: planter base / recessed shadow
    (76, 52, 30),     # 28: rich dark potting soil
    (52, 34, 18),     # 29: deep soil crevice
    (48, 96, 28),     # 30: small moss / grass tuft at trunk base
]


def build_palm_tree_planter():
    """West City street palm rooted inside a 22x22x8 px white stone sidewalk planter."""
    sx, sy, sz, tree_voxels = build_palm_tree(WEST_CITY_LIFT, WEST_CITY_SPREAD)
    PLANTER_H = 8
    SOIL_Z = 5
    new_sz = sz + SOIL_Z
    grid = {}
    for x, y, z, c in tree_voxels:
        nz = z + SOIL_Z
        if nz < new_sz:
            grid[(x, y, nz)] = c

    cx, cy = sx // 2, sy // 2
    half = 11  # 22x22 px inside the 3x3-tile (24x24 px) planter footprint
    x0, x1 = cx - half, cx + half - 1
    y0, y1 = cy - half, cy + half - 1
    for z in range(PLANTER_H):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                on_outer = (x <= x0 + 1 or x >= x1 - 1 or y <= y0 + 1 or y >= y1 - 1)
                if on_outer:
                    if z == PLANTER_H - 1:
                        # Crisp sunlit top bevel rim (north-west brighter, south-east shaded)
                        c = 23 if (x == x0 or y == y1) else (24 if (x <= x0 + 1 or y >= y1 - 1) else 25)
                    elif z == 0:
                        c = 27  # grounded base shadow line
                    else:
                        # South (y==y0) and East (x==x1) slightly cooler/shaded
                        if x >= x1 - 1:
                            c = 26 if z < PLANTER_H - 2 else 25
                        elif y <= y0 + 1:
                            c = 25 if z < PLANTER_H - 2 else 24
                        else:
                            c = 24
                    grid[(x, y, z)] = c
                elif z <= SOIL_Z:
                    # Potting soil bed with subtle organic texture & mossy tufts
                    h = h3_xor(x, y, z) % 17
                    if z == SOIL_Z and h == 0:
                        c = 30
                    elif h < 7:
                        c = 29
                    else:
                        c = 28
                    grid[(x, y, z)] = c

    voxels = [(x, y, z, c) for (x, y, z), c in sorted(grid.items())]
    return sx, sy, new_sz, voxels


def build_palm_tree(lift=0, spread=1.0, crown=1.0, sag=1.0, density=1.0, girth=1.0,
                    foot_dx=-1.4, top_dx=0.0, bow=1.2, size=None):
    """Build a standalone palm tree; defaults produce palm_tree.vox.

    The 46 px Z depth clears cliff faces that sit ~24 px north of the trunk foot.
    """
    SX, SY = size if size else (58, 46)
    SZ = int(round(39.0 + 23.0 * crown)) + lift
    CX, CY = SX * 0.5, SY * 0.5
    KX = CX + top_dx  # crown centre
    grid = {}  # (x, y, z) -> color_index

    def put(x, y, z, c):
        ix, iy, iz = int(round(x)), int(round(y)), int(round(z))
        if 0 <= ix < SX and 0 <= iy < SY and 0 <= iz < SZ:
            grid[(ix, iy, iz)] = c

    # Exposed trunk z=0..30 stays visible at the 45-degree camera.
    trunk_h = 37 + lift
    root_angles = [0.25 + i * (2.0 * math.pi / 5.0) for i in range(5)]

    for z in range(0, trunk_h + 1):
        t = z / float(trunk_h)
        tx = CX + foot_dx * (1.0 - t) + top_dx * t + bow * math.sin(t * math.pi * 0.85)
        ty = CY + 0.6 * math.sin(t * math.pi)
        base_r = (3.8 - 0.65 * math.sin(t * math.pi)) * girth
        if z < 8:
            base_r += 2.2 * girth * ((1.0 - z / 8.0) ** 1.6)
        if z > 30 + lift:
            base_r += 1.6 * girth * ((z - 30 - lift) / 7.0)
        ring_phase = math.sin(z * 1.75)
        ring = 0.35 * ring_phase
        r_max = int(math.ceil(base_r + 5.0))
        for dy in range(-r_max, r_max + 1):
            for dx in range(-r_max, r_max + 1):
                dist = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                root_ext = 0.0
                if z < 8:
                    root_t = (1.0 - z / 8.0) ** 1.4
                    for ra in root_angles:
                        da = abs((ang - ra + math.pi) % (2.0 * math.pi) - math.pi)
                        if da < 0.42:
                            root_ext = max(root_ext, 2.8 * girth * root_t * (1.0 - da / 0.42))
                r_eff = base_r + ring + root_ext
                if dist <= r_eff:
                    nx = dx / max(dist, 0.5)
                    ny = dy / max(dist, 0.5)
                    sun = -nx * 0.82 + ny * 0.18
                    crown_ao = 0.0
                    if z >= 29 + lift:
                        crown_ao = 0.44 * ((z - 28 - lift) / 9.0)
                    band = 0.24 * ring_phase
                    jit = (h3_xor(int(tx + dx), int(ty + dy), z) - 0.5) * 0.14
                    shade = sun + band + jit - crown_ao
                    if z >= 34 + lift and shade < -0.10:
                        c = 20 if shade < -0.30 else 21
                    elif shade > 0.62:
                        c = 19  # pale lilac-white highlight
                    elif shade > 0.36:
                        c = 18  # bright periwinkle
                    elif shade > 0.14:
                        c = 17  # sunlit lavender-grey
                    elif shade > -0.06:
                        c = 16  # periwinkle mid
                    elif shade > -0.26:
                        c = 15  # violet-indigo mid
                    elif shade > -0.48:
                        c = 14  # slate-indigo
                    elif shade > -0.70:
                        c = 13  # cobalt blue
                    else:
                        c = 12  # deep navy crevice
                    put(tx + dx, ty + dy, z, c)

    # Dark under-crown core creates contrast between radiating fronds.
    heart_z = 39.0 + lift

    def crown_z(z):
        """Height of a crown feature at `z` in the default palm, scaled round its heart."""
        return 39.0 + (z - 39.0) * crown

    for iz in range(int(crown_z(32.0)) + lift, int(crown_z(47.0)) + lift):
        for iy in range(int(CY - 12 * crown), int(CY + 13 * crown)):
            for ix in range(int(KX - 15 * crown), int(KX + 16 * crown)):
                dx = (ix - KX) / (14.0 * spread * crown)
                dy = (iy - CY) / (10.5 * spread * crown)
                dz = (iz - heart_z) / (7.5 * crown)
                d2 = dx * dx + dy * dy + dz * dz
                if d2 <= 1.0:
                    if iz <= crown_z(35.0) + lift:
                        c = 20 if d2 < 0.72 else 21
                    elif iz <= crown_z(40.0) + lift:
                        c = 1 if dx > -0.1 else 2
                    else:
                        c = 2 if dx > 0.0 else 3
                    put(ix, iy, iz, c)

    # Separated blades with dark edge borders avoid a solid washed-out dome.
    z_scale = 0.76

    def paint_frond(az, z0, length, arch_h, droop, width_max, tier):
        """Stamp one sculpted, ribbed, pointed arching palm frond."""
        z0 = crown_z(z0)
        z0 += lift
        length *= spread * crown
        width_max *= spread ** 0.5 * crown
        arch_h *= crown
        droop *= crown * sag
        ca, sa = math.cos(az), math.sin(az)
        px, py = -sa, ca
        steps = int(length * 2.4)
        for s in range(steps + 1):
            u = s / float(steps)
            dist = u * length
            z_spine = z0 + arch_h * math.sin(u * math.pi * 0.75) - droop * (u ** 1.85)
            cx = KX + ca * dist
            cy = CY + sa * dist * z_scale
            # Crisp tapered palm spear profile
            half_w = width_max * (math.sin(u * math.pi) ** 0.78) * (1.0 - 0.22 * u)
            if half_w < 0.55 and u > 0.84:
                half_w = 0.55 * (1.0 - (u - 0.84) / 0.16)
            thick = (2.4 - 1.1 * u) * crown ** 0.5
            w_steps = max(1, int(math.ceil(half_w * 1.7)))
            for wi in range(-w_steps, w_steps + 1):
                v = wi / float(max(w_steps, 1))
                lat = v * half_w
                # Pronounced V-fold: central rib catches sun, outer edges drop into shade
                camber = -1.6 * (v * v) * (0.35 + 0.65 * u)
                notch = 0.0
                if abs(v) > 0.62 and 0.14 < u < 0.9:
                    notch = 0.28 * math.sin(u * 28.0)
                if abs(v) > 1.0 + notch:
                    continue
                fx = cx + px * lat
                fy = cy + py * lat * z_scale
                fz_top = z_spine + camber
                # Directional cel shading calibrated to GBA Area 3 palette:
                # mostly dark forest (2) / cool teal (3) / rich emerald (5-6),
                # with crisp lime (9-11) ONLY along sunlit top-west central ribs.
                sun_x_bias = -((fx - KX) / (26.0 * crown)) * 0.44   # west sunlit, east shaded
                sun_y_bias = ((fy - CY) / (22.0 * crown)) * 0.10
                # Strong dark leaf-edge outline so overlapping fronds pop individually
                edge_shadow = -0.68 * (abs(v) ** 1.6)
                # Central midrib highlight strip
                rib_hi = 0.34 * max(0.0, 1.0 - abs(v) * 2.2) * (1.0 - 0.35 * u)
                tier_bias = (tier - 1) * 0.30 - 0.12
                # Bright core near top-left crown apex.
                apex_sun = max(0.0, 1.0 - math.hypot((fx - KX + 5.0 * crown) / (16.0 * crown),
                                                     (fz_top - crown_z(53.0) - lift) / (12.0 * crown))) * 0.32
                # Tip darkening on lower drooping skirt fronds
                tip_ao = -0.22 * (u ** 1.6) if tier == 0 else -0.08 * (u ** 2.0)
                jit = (h3_xor(int(fx), int(fy), int(fz_top)) - 0.5) * 0.10

                z_bot = int(math.floor(fz_top - thick))
                z_hi = int(math.ceil(fz_top))
                for iz in range(z_bot, z_hi + 1):
                    is_under = (iz < z_hi)
                    val = 0.34 + sun_x_bias + sun_y_bias + edge_shadow + rib_hi + tier_bias + apex_sun + tip_ao + jit
                    if is_under:
                        val -= 0.55
                    if val > 1.02:
                        c = 11  # peak sunlit yellow-lime (sparing crest ribs)
                    elif val > 0.88:
                        c = 10  # sunlit lime-yellow
                    elif val > 0.74:
                        c = 9   # bright lime frond rib
                    elif val > 0.60:
                        c = 8   # sunlit bright green
                    elif val > 0.46:
                        c = 7   # bright emerald
                    elif val > 0.32:
                        c = 6   # vibrant emerald
                    elif val > 0.18:
                        c = 5   # rich emerald
                    elif val > 0.04:
                        c = 4   # deep jungle green
                    elif val > -0.10:
                        c = 3   # cool deep teal-green shade
                    elif val > -0.28:
                        c = 2   # GBA dark forest shadow
                    else:
                        c = 1   # deepest under-canopy core
                    put(fx, fy, iz, c)

    # Tier 0: Lower dark-emerald drooping skirt (11 separated fronds, tips down to z~29..33)
    n_low = int(round(11 * density))
    for i in range(n_low):
        az = (i + 0.30) * (2.0 * math.pi / n_low) + 0.07 * math.sin(i * 2.7)
        length = 24.5 + 2.5 * math.sin(i * 1.9)
        arch_h = 5.5 + 1.2 * math.cos(i * 2.3)
        droop = 11.0 + 2.2 * math.sin(i * 3.1)
        paint_frond(az, z0=38.5, length=length, arch_h=arch_h, droop=droop, width_max=4.1, tier=0)

    # Tier 1: Main wide radiating emerald palm spears (10 bold arching fronds reaching 25-27 px)
    n_mid = int(round(10 * density))
    for i in range(n_mid):
        az = i * (2.0 * math.pi / n_mid) + 0.11 * math.cos(i * 2.1)
        length = 26.0 + 1.8 * math.cos(i * 2.4)
        arch_h = 10.5 + 1.5 * math.sin(i * 1.7)
        droop = 12.5 + 2.0 * math.cos(i * 2.9)
        paint_frond(az, z0=43.0, length=length, arch_h=arch_h, droop=droop, width_max=4.4, tier=1)

    # Tier 2: Upper sunlit emerald/lime arching crest (8 distinct fronds up to z~59)
    n_top = int(round(8 * density))
    for i in range(n_top):
        az = (i + 0.45) * (2.0 * math.pi / n_top) + 0.09 * math.sin(i * 3.3)
        length = 18.0 + 2.0 * math.sin(i * 2.2)
        arch_h = 11.5 + 1.6 * math.cos(i * 1.9)
        droop = 7.0 + 1.4 * math.sin(i * 2.5)
        paint_frond(az, z0=47.0, length=length, arch_h=arch_h, droop=droop, width_max=3.9, tier=2)

    # Central sunlit apical shoot cluster at very crown apex
    n_apex = int(round(5 * density))
    for i in range(n_apex):
        az = i * (2.0 * math.pi / n_apex) + 0.35
        paint_frond(az, z0=49.5, length=10.0, arch_h=9.5, droop=2.8, width_max=3.1, tier=2)

    voxels = [(x, y, z, c) for (x, y, z), c in sorted(grid.items())]
    return SX, SY, SZ, voxels


def main():
    sx, sy, sz, voxels = build_palm_tree()
    out = "assets/models/nature/palm_tree.vox"
    write_vox_list(out, sx, sy, sz, voxels, PALM_PALETTE)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {len(voxels)} voxels")
    out = "assets/models/nature/palm_tree_dry.vox"
    write_vox_list(out, sx, sy, sz, voxels, DRY_PALETTE)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {len(voxels)} voxels")
    sx, sy, sz, voxels = build_palm_tree(WEST_CITY_LIFT, WEST_CITY_SPREAD)
    out = "assets/models/nature/palm_tree_west_city.vox"
    write_vox_list(out, sx, sy, sz, voxels, WEST_CITY_PALETTE)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {len(voxels)} voxels")
    sx, sy, sz, voxels = build_palm_tree_planter()
    out = "assets/models/nature/palm_tree_planter.vox"
    write_vox_list(out, sx, sy, sz, voxels, WEST_CITY_PLANTER_PALETTE)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {len(voxels)} voxels")
    sx, sy, sz, voxels = build_palm_tree(**BIG_JUNGLE_TREE)
    out = "assets/models/nature/jungle_tree_big.vox"
    write_vox_list(out, sx, sy, sz, voxels, PALM_PALETTE)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {len(voxels)} voxels")


if __name__ == "__main__":
    main()
