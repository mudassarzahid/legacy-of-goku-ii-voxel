#!/usr/bin/env python3
"""Generate sandstone landmark rocks (rock_spire.vox, rock_mushroom.vox) in assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_rocks.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

# Wastelands sandstone palette, harmonised with cliff_wall_a.vox and cliff_cap_sand.vox.
PALETTE = [
    # 1..12: Sandstone body & crag fissure ramp (charcoal crevice -> sunlit ochre crest)
    (41, 35, 33),     # 1: deep rock fissure / dark crease
    (74, 45, 29),     # 2: deep under-cap / east base shadow
    (99, 57, 33),     # 3: dark umber rock shadow
    (123, 62, 22),    # 4: deep rust sandstone shade
    (140, 82, 41),    # 5: shaded mid-dark sandstone
    (168, 96, 56),    # 6: warm terracotta mid-shadow
    (189, 107, 45),   # 7: rich ochre-brown sandstone
    (206, 132, 82),   # 8: dominant warm sunlit sandstone body
    (218, 152, 104),  # 9: bright warm sandstone ridge
    (226, 168, 128),  # 10: pale dusty sandstone slope
    (242, 190, 136),  # 11: crisp sunlit rock crest
    (255, 212, 158),  # 12: bright sandstone peak highlight

    # 13..20: Sun-bleached flat table-cap sandstone ramp (mushroom rock top)
    (152, 100, 62),   # 13: dark cap rim notch
    (184, 126, 80),   # 14: shaded beveled cap edge
    (210, 150, 98),   # 15: warm sandy cap lip
    (228, 174, 120),  # 16: mid sun-bleached cap stone
    (242, 192, 136),  # 17: warm cream sandstone top
    (252, 206, 148),  # 18: dominant GBA mushroom cap top (255,206,148)
    (255, 218, 166),  # 19: sunlit cap centre / west edge
    (255, 232, 188),  # 20: crisp sunlit cap rim highlight
]

# Sun direction in .vox axes (+x east, +y north, +z up) matching RendererModels.cpp
_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 0.0
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def noise3(x, y, z, scale=6.0, seed=0):
    fx, fy, fz = x / scale, y / scale, z / scale
    ix, iy, iz = math.floor(fx), math.floor(fy), math.floor(fz)
    tx, ty, tz = fx - ix, fy - iy, fz - iz
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    tz = tz * tz * (3.0 - 2.0 * tz)

    def v(dx, dy, dz):
        return h3(ix + dx, iy + dy, iz + dz, seed) * 2.0 - 1.0

    c00 = v(0, 0, 0) * (1 - tx) + v(1, 0, 0) * tx
    c10 = v(0, 1, 0) * (1 - tx) + v(1, 1, 0) * tx
    c01 = v(0, 0, 1) * (1 - tx) + v(1, 0, 1) * tx
    c11 = v(0, 1, 1) * (1 - tx) + v(1, 1, 1) * tx
    c0 = c00 * (1 - ty) + c10 * ty
    c1 = c01 * (1 - ty) + c11 * ty
    return c0 * (1 - tz) + c1 * tz


def smin(a, b, k):
    """Polynomial smooth minimum for organic sandstone pillar blending."""
    h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1.0 - h) + a * h - k * h * (1.0 - h)


def sd_tapered_pillar(x, y, z, cx, cy, z0, z1, r0x, r0y, r1x, r1y, lean_x=0.0, lean_y=0.0, fluting=0.0, phase=0.0):
    """Signed distance to a vertically fluted, tapered elliptical sandstone pillar."""
    if z1 <= z0:
        return 1e6
    t = clamp((z - z0) / (z1 - z0), 0.0, 1.0)
    # Slight concave flare at the bottom talus, steeper taper near the crest
    flare = 1.0 + 0.24 * (1.0 - smoothstep(0.0, 0.26, t))
    taper = 1.0 - 0.12 * smoothstep(0.75, 1.0, t)
    px = cx + lean_x * t
    py = cy + lean_y * t
    rx = max(1.2, (r0x * (1.0 - t) + r1x * t) * flare * taper)
    ry = max(1.2, (r0y * (1.0 - t) + r1y * t) * flare * taper)
    dx = x - px
    dy = y - py
    ang = math.atan2(dy, dx)
    # Vertical sandstone buttress ribs & flutes (periodic in angle)
    flute = 1.0 + fluting * (0.62 * math.cos(5.0 * ang + phase) + 0.38 * math.sin(8.0 * ang - phase * 1.3))
    ex = dx / (rx * flute)
    ey = dy / (ry * flute)
    d_rad = (math.hypot(ex, ey) - 1.0) * min(rx, ry)
    # Rounded rocky cap dome at z1
    d_top = (z - z1)
    d_bot = (z0 - z)
    return max(d_rad, d_top, d_bot)


def rock_color_from_shade(shade, crevice=0.0):
    """Map lighting + crevice depth to sandstone palette indices 1..12."""
    if crevice > 0.72:
        return 1
    if crevice > 0.48:
        return 2 if shade < 0.55 else 3
    s = clamp(shade - crevice * 0.35, 0.0, 1.0)
    idx = int(round(2.0 + s * 10.0))
    return int(clamp(idx, 2, 12))


def build_rock_spire():
    """Build rock_spire.vox (46x30x54): tapered multi-peak sandstone rock pinnacle."""
    SX, SY, SZ = 46, 30, 54
    sxy = SX * SY
    sdf = [1e6] * (SX * SY * SZ)

    def eval_sdf(x, y, z):
        # Main central-west pinnacle (peaks around x=17.5, y=15, z=52).
        d_main = sd_tapered_pillar(
            x, y, z, cx=17.8, cy=15.0, z0=-2.0, z1=52.0,
            r0x=11.4, r0y=10.6, r1x=2.8, r1y=2.8,
            lean_x=-1.0, lean_y=0.5, fluting=0.11, phase=0.4,
        )
        # 2. Secondary eastern rocky peak / buttress (peaks around x=28.5, y=14, z=36.5)
        d_east = sd_tapered_pillar(
            x, y, z, cx=28.5, cy=14.0, z0=-2.0, z1=36.5,
            r0x=9.6, r0y=9.5, r1x=2.8, r1y=2.8,
            lean_x=-1.4, lean_y=0.6, fluting=0.10, phase=1.9,
        )
        # 3. Stepped western rock shoulder (peaks around x=10.0, y=12.5, z=24)
        d_west = sd_tapered_pillar(
            x, y, z, cx=10.0, cy=12.8, z0=-2.0, z1=24.0,
            r0x=8.0, r0y=8.2, r1x=3.4, r1y=3.2,
            lean_x=1.2, lean_y=0.8, fluting=0.09, phase=3.1,
        )
        # 4. Lower south-central front buttress lobe (matches rounded south toe at row 105)
        d_front = sd_tapered_pillar(
            x, y, z, cx=21.2, cy=9.2, z0=-2.0, z1=27.5,
            r0x=9.4, r0y=7.2, r1x=3.5, r1y=3.0,
            lean_x=-0.5, lean_y=2.2, fluting=0.09, phase=2.4,
        )
        # 5. Lower far-east flared talus spur (row 103..104 right toe)
        d_espur = sd_tapered_pillar(
            x, y, z, cx=35.2, cy=12.2, z0=-2.0, z1=18.5,
            r0x=6.8, r0y=7.4, r1x=2.6, r1y=2.8,
            lean_x=-2.2, lean_y=0.8, fluting=0.08, phase=0.9,
        )
        # 6. North-back solid core buttress so orbits from behind look equally sculpted
        d_back = sd_tapered_pillar(
            x, y, z, cx=21.0, cy=19.8, z0=-2.0, z1=32.0,
            r0x=11.4, r0y=7.6, r1x=4.2, r1y=3.4,
            lean_x=-0.8, lean_y=-1.6, fluting=0.10, phase=4.5,
        )

        d = smin(d_main, d_east, 2.8)
        d = smin(d, d_west, 2.6)
        d = smin(d, d_front, 2.4)
        d = smin(d, d_espur, 2.2)
        d = smin(d, d_back, 2.6)

        # Horizontal sandstone strata ledges + organic chiseled rock crags
        strata = 0.50 * math.sin(z * 0.42 + 0.7 * noise3(x, y, z, 9.0, 11))
        crag = 1.35 * noise3(x, y, z * 0.65, 6.2, 23) + 0.55 * noise3(x, y, z, 3.1, 41)
        d += strata + crag

        # Carve the crisp vertical/diagonal fracture cleft between main peak and east tooth
        # (signature dark diagonal seam visible on the 2D GBA spire)
        seam_x = 23.8 - 0.08 * z + 1.0 * math.sin(z * 0.25)
        if y < 17.5 and 6.0 < z < 38.0:
            dist_seam = abs(x - seam_x)
            if dist_seam < 2.2:
                notch = (1.0 - dist_seam / 2.2) * (1.0 - smoothstep(12.0, 17.5, y))
                d += 1.65 * notch

        # Keep strictly inside the bounding box horizontally (margin 1 px)
        d_box = max(1.0 - x, x - (SX - 2.0), 1.0 - y, y - (SY - 2.0), -z, z - (SZ - 1.5))
        return max(d, d_box)

    for z in range(SZ):
        z_off = z * sxy
        for y in range(SY):
            y_off = z_off + y * SX
            for x in range(SX):
                sdf[y_off + x] = eval_sdf(x + 0.5, y + 0.5, z + 0.5)

    data = bytearray(SX * SY * SZ)
    for z in range(SZ):
        z_off = z * sxy
        for y in range(SY):
            y_off = z_off + y * SX
            for x in range(SX):
                d = sdf[y_off + x]
                if d > 0.0:
                    continue
                # Estimate surface normal from SDF central differences
                gx = sdf[y_off + min(SX - 1, x + 1)] - sdf[y_off + max(0, x - 1)]
                gy = sdf[z_off + min(SY - 1, y + 1) * SX + x] - sdf[z_off + max(0, y - 1) * SX + x]
                gz = sdf[min(SZ - 1, z + 1) * sxy + y * SX + x] - sdf[max(0, z - 1) * sxy + y * SX + x]
                glen = math.sqrt(gx * gx + gy * gy + gz * gz) or 1.0
                nx, ny, nz = gx / glen, gy / glen, gz / glen

                # Directional sun shading + height warmth + fine sandstone texture
                ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
                shade = 0.48 + 0.40 * ndotl
                # Sunlit upper ridges & west-facing flanks match the warm GBA highlights
                shade += 0.16 * smoothstep(12.0, 48.0, z)
                shade += 0.12 * clamp(-nx, 0.0, 1.0)
                # Slightly darker east base shadow matching the GBA silhouette
                shade -= 0.14 * clamp(nx, 0.0, 1.0) * (1.0 - smoothstep(0.0, 26.0, z))
                # Subtle horizontal strata banding + gentle vertical rib contrast
                shade += 0.06 * math.sin(z * 0.55 + 1.2 * noise3(x, y, z, 7.0, 77))
                shade += 0.04 * (h3(x, y, z, 91) - 0.5)

                # Crisp diagonal fracture cleft between main peak and east tooth (only real dark seam)
                crev = 0.0
                seam_x = 23.8 - 0.08 * z + 1.0 * math.sin(z * 0.25)
                if y < 16.5 and 5.0 < z < 38.0 and abs(x - seam_x) < 1.6:
                    crev = max(crev, 0.78 * (1.0 - abs(x - seam_x) / 1.6))
                # Soft vertical flute groove darkening (stays warm brown, no isolated black dots)
                flute_n = abs(noise3(x * 1.1, y * 1.1, z * 0.22, 5.2, 53))
                if flute_n < 0.14 and z < 44.0:
                    shade -= (0.14 - flute_n) / 0.14 * 0.16
                # Base contact shadow along ground edge
                if z <= 2:
                    shade -= 0.12 * (3 - z) / 3.0

                data[y_off + x] = rock_color_from_shade(shade, crev)

    return SX, SY, SZ, data


def build_rock_mushroom():
    """Build rock_mushroom.vox (46x32x42): flat-topped sandstone hoodoo / table rock."""
    SX, SY, SZ = 46, 32, 42
    CX, CY = SX * 0.5, SY * 0.5
    sxy = SX * SY
    sdf = [1e6] * (SX * SY * SZ)
    is_cap = bytearray(SX * SY * SZ)

    def eval_cap_sdf(x, y, z):
        # Overhanging mesa table cap (z=30..40, wider along X than Y).
        dx = x - CX
        dy = y - CY
        ang = math.atan2(dy, dx)
        # Organic scalloped sandstone rim outline (matches the notched rim in 2D)
        scallop = (
            1.0
            + 0.055 * math.cos(3.0 * ang + 0.5)
            + 0.040 * math.sin(7.0 * ang - 0.8)
            + 0.025 * math.cos(11.0 * ang + 1.3)
        )
        # Overhang curves inward underneath (z=30..35), vertical/beveled rim (z=35..38),
        # gentle 1.5-px bevel at the top lip (z=38..40)
        if z < 35.0:
            t_under = smoothstep(29.5, 35.0, z)
            scale = 0.52 + 0.48 * (t_under ** 0.75)
        else:
            t_bevel = smoothstep(37.8, 40.2, z)
            scale = 1.0 - 0.07 * t_bevel
        rx = 21.2 * scale * scallop
        ry = 14.0 * scale * scallop
        ex = dx / max(1.0, rx)
        ey = dy / max(1.0, ry)
        d_rad = (math.hypot(ex, ey) - 1.0) * min(rx, ry)
        # Slight organic micro-roughness on the rim sides, flat smooth mesa table on top
        if z < 38.5:
            d_rad += 0.65 * noise3(x, y, z, 4.5, 105)
        d_top = z - 40.0
        d_bot = 29.8 - z
        return max(d_rad, d_top, d_bot)

    def eval_stem_sdf(x, y, z):
        # Central sculpted sandstone pedestal stem (z=0..33)
        # Waisted narrow neck directly under the cap (z=24..31), flaring smoothly into base
        t = clamp(z / 32.0, 0.0, 1.0)
        waist = 1.0 - 0.24 * math.sin(smoothstep(0.25, 0.92, t) * math.pi)
        flare = 1.0 + 0.22 * (1.0 - smoothstep(0.0, 0.28, t))
        dx = x - (CX - 0.6)
        dy = y - (CY - 0.3)
        ang = math.atan2(dy, dx)
        flute = 1.0 + 0.13 * (0.65 * math.cos(5.0 * ang + 0.7) + 0.35 * math.sin(8.0 * ang - 1.1))
        rx = 12.2 * waist * flare * flute
        ry = 10.2 * waist * flare * flute
        d_core = (math.hypot(dx / rx, dy / ry) - 1.0) * min(rx, ry)
        d_core = max(d_core, z - 33.5, -2.0 - z)

        # Protruding mid-right rock shelf (z=13..22).
        sx = (x - (CX + 8.5)) / 9.2
        sy = (y - (CY - 2.2)) / 7.2
        sz = (z - 17.2) / 5.0
        d_shelf = (math.sqrt(sx * sx + sy * sy + sz * sz) - 1.0) * 5.2

        # Secondary lower-left rounded rock buttress toe (z=0..16)
        lx = (x - (CX - 7.8)) / 7.5
        ly = (y - (CY - 1.8)) / 7.2
        lz = (z - 6.5) / 10.0
        d_left = (math.sqrt(lx * lx + ly * ly + lz * lz) - 1.0) * 6.5

        # Front-center fluted root buttress anchoring the south toe
        fx = (x - (CX + 1.5)) / 7.5
        fy = (y - (CY - 6.2)) / 6.2
        fz = (z - 7.0) / 11.0
        d_front = (math.sqrt(fx * fx + fy * fy + fz * fz) - 1.0) * 6.0

        # Back buttress so north/orbit views are richly sculpted too
        bx = (x - (CX + 1.0)) / 9.5
        by = (y - (CY + 5.8)) / 6.8
        bz = (z - 9.0) / 13.0
        d_back = (math.sqrt(bx * bx + by * by + bz * bz) - 1.0) * 6.5

        d = smin(d_core, d_shelf, 2.5)
        d = smin(d, d_left, 2.4)
        d = smin(d, d_front, 2.2)
        d = smin(d, d_back, 2.4)
        # Stratified horizontal rock layers + sandstone crag noise
        d += 0.50 * math.sin(z * 0.48 + 0.6 * noise3(x, y, z, 8.0, 203))
        d += 1.05 * noise3(x, y, z * 0.7, 5.4, 211)
        return d

    for z in range(SZ):
        z_off = z * sxy
        for y in range(SY):
            y_off = z_off + y * SX
            for x in range(SX):
                px, py, pz = x + 0.5, y + 0.5, z + 0.5
                dc = eval_cap_sdf(px, py, pz)
                ds = eval_stem_sdf(px, py, pz)
                d = smin(dc, ds, 1.6)
                d_box = max(1.0 - px, px - (SX - 1.0), 1.0 - py, py - (SY - 1.0), -pz, pz - (SZ - 1.0))
                d = max(d, d_box)
                sdf[y_off + x] = d
                if dc <= ds + 0.6 and z >= 31:
                    is_cap[y_off + x] = 1

    data = bytearray(SX * SY * SZ)
    for z in range(SZ):
        z_off = z * sxy
        for y in range(SY):
            y_off = z_off + y * SX
            for x in range(SX):
                idx = y_off + x
                if sdf[idx] > 0.0:
                    continue
                gx = sdf[y_off + min(SX - 1, x + 1)] - sdf[y_off + max(0, x - 1)]
                gy = sdf[z_off + min(SY - 1, y + 1) * SX + x] - sdf[z_off + max(0, y - 1) * SX + x]
                gz = sdf[min(SZ - 1, z + 1) * sxy + y * SX + x] - sdf[max(0, z - 1) * sxy + y * SX + x]
                glen = math.sqrt(gx * gx + gy * gy + gz * gz) or 1.0
                nx, ny, nz = gx / glen, gy / glen, gz / glen
                ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z

                if is_cap[idx]:
                    if nz > 0.62 and z >= 38:
                        # Flat sun-bleached cream-tan mesa table top (dominant GBA (255,206,148))
                        dx = (x + 0.5) - CX
                        dy = (y + 0.5) - CY
                        er = math.hypot(dx / 20.0, dy / 13.0)
                        grain = noise3(x, y, z, 5.0, 307) * 0.35 + (h3(x, y, z, 313) - 0.5) * 0.25
                        if er > 0.84:
                            # Crisp sunlit lip on west/north, warmer rim on east/south
                            rim_lit = -0.5 * (dx / 20.0) + 0.25 * (dy / 13.0)
                            if rim_lit > 0.18:
                                data[idx] = 20 if grain > -0.05 else 19
                            elif rim_lit < -0.22:
                                data[idx] = 16 if grain < 0.05 else 17
                            else:
                                data[idx] = 18 if grain < 0.12 else 19
                        else:
                            if grain > 0.26:
                                data[idx] = 19
                            elif grain < -0.24:
                                data[idx] = 17
                            else:
                                data[idx] = 18
                    elif nz < -0.20 or z <= 33:
                        # Deep shaded overhang underside of the table cap
                        s_under = 0.20 + 0.28 * ndotl + 0.06 * (h3(x, y, z, 331) - 0.5)
                        data[idx] = rock_color_from_shade(s_under, 0.25)
                    else:
                        # Beveled craggy sandstone rim wall around the cap perimeter
                        ang = math.atan2((y + 0.5) - CY, (x + 0.5) - CX)
                        notch = math.sin(13.0 * ang + 0.5) * 0.5 + 0.5
                        s_rim = 0.45 + 0.38 * ndotl + 0.10 * smoothstep(33.0, 39.0, z)
                        s_rim -= 0.14 * (1.0 - notch) + 0.05 * (h3(x, y, z, 349) - 0.5)
                        c_idx = int(round(13.0 + clamp(s_rim, 0.0, 1.0) * 6.5))
                        data[idx] = int(clamp(c_idx, 13, 20))
                else:
                    # Sculpted sandstone stem with deep overhang shadow cast by the cap above
                    under_cap_shadow = smoothstep(21.0, 31.5, z) * 0.34
                    shade = 0.50 + 0.40 * ndotl - under_cap_shadow
                    shade += 0.10 * clamp(-nx, 0.0, 1.0)
                    shade -= 0.12 * clamp(nx, 0.0, 1.0)
                    shade += 0.06 * math.sin(z * 0.52 + noise3(x, y, z, 7.0, 401))
                    shade += 0.04 * (h3(x, y, z, 409) - 0.5)

                    # Crisp shadow crease underneath the protruding mid-right shelf & vertical rib grooves
                    crev = 0.0
                    if 10.0 < z < 15.5 and x > CX + 2.0 and nz < -0.15:
                        crev = max(crev, 0.46)
                    # Smooth vertical sandstone rib shading (warm umber grooves, no dark speckles)
                    ang = math.atan2((y + 0.5) - CY, (x + 0.5) - CX)
                    rib = 0.65 * math.cos(5.0 * ang + 0.7) + 0.35 * math.sin(8.0 * ang - 1.1)
                    if rib < -0.25:
                        shade -= (-0.25 - rib) * 0.24
                    if z <= 2:
                        shade -= 0.12 * (3 - z) / 3.0

                    data[idx] = rock_color_from_shade(shade, crev)

    return SX, SY, SZ, data


def main():
    out_dir = os.path.join("assets", "models", "nature")
    sx, sy, sz, data = build_rock_spire()
    n1 = write_vox(os.path.join(out_dir, "rock_spire.vox"), sx, sy, sz, data, PALETTE)
    print(f"wrote assets/models/nature/rock_spire.vox ({sx}x{sy}x{sz}, {n1} voxels)")

    sx, sy, sz, data = build_rock_mushroom()
    n2 = write_vox(os.path.join(out_dir, "rock_mushroom.vox"), sx, sy, sz, data, PALETTE)
    print(f"wrote assets/models/nature/rock_mushroom.vox ({sx}x{sy}x{sz}, {n2} voxels)")


if __name__ == "__main__":
    main()
