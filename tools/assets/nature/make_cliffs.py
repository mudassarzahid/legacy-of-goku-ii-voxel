#!/usr/bin/env python3
"""Generate modular sandstone cliff wall and cap models in assets/models/nature/.

Writes cliff_wall_a.vox, cliff_wall_b.vox (40x12x64, periodic mod 40),
cliff_cap_grass.vox, and cliff_cap_sand.vox (40x12x12).

Run from the repository root:
  python3 tools/assets/nature/make_cliffs.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

# Unified 30-colour cliff kit palette (indices 1..30; 0 is empty)
# Sampled directly from Mount Paozu & Wastelands GBA cliff/grass/sand tiles,
# balanced so sunlit sandstone ridges match the warm brightness of the 2D art.
CLIFF_PALETTE = [
    # 1..11: Sandstone rock ramp (crisp narrow crevice -> warm sunlit DBZ sandstone crest)
    (44, 34, 30),     # 1: deep vertical fissure charcoal-umber
    (82, 48, 28),     # 2: deep fracture shadow
    (110, 62, 32),    # 3: dark umber under-ledge
    (132, 68, 22),    # 4: deep warm rust-brown rock
    (154, 90, 44),    # 5: shaded mid-dark sandstone
    (178, 104, 60),   # 6: warm terracotta mid-shadow
    (194, 114, 48),   # 7: warm ochre-brown sandstone
    (208, 134, 82),   # 8: dominant warm sunlit sandstone body
    (224, 158, 114),  # 9: bright warm sandstone ridge
    (244, 192, 136),  # 10: crisp sunlit DBZ rock crest
    (255, 224, 180),  # 11: peak specular sandstone highlight

    # 12..19: Mount Paozu meadow grass turf ramp
    (56, 92, 10),     # 12: deep mossy overhang shadow
    (72, 114, 4),     # 13: dark grass underside
    (102, 136, 10),   # 14: shaded olive-green turf
    (126, 154, 6),    # 15: dominant Mount Paozu meadow green
    (144, 186, 42),   # 16: vibrant sunlit grass
    (172, 210, 38),   # 17: bright grass blade
    (194, 222, 28),   # 18: warm yellow-green meadow crest
    (214, 246, 74),   # 19: sunlit grass tip sparkle

    # 20..26: Wastelands / rocky mesa cap-stone & pebble rim ramp
    (140, 84, 44),    # 20: shaded mesa lip
    (176, 118, 68),   # 21: warm dusty ochre
    (204, 146, 88),   # 22: dominant Wastelands sandy dirt
    (224, 172, 112),  # 23: sunlit sandy rim
    (240, 198, 138),  # 24: bright pebble-rim sandstone
    (250, 222, 170),  # 25: sun-bleached mesa crest
    (255, 240, 208),  # 26: bright limestone pebble highlight

    # 27..31: Tunnel vault shadow, moss accents & deep cave darkness
    (26, 20, 20),     # 27: deep tunnel vault shadow
    (56, 40, 30),     # 28: shadowed arch stone interior
    (86, 120, 28),    # 29: cliff crevice moss dark
    (122, 158, 42),   # 30: cliff crevice moss sunlit
    (8, 6, 8),        # 31: pitch-black cave mouth interior
]


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0) if edge1 != edge0 else 0.0, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def periodic_noise2(x, z, px, pz, scale_x, scale_z, seed):
    """Smooth periodic 2D value noise with integer period (px, pz) in voxel units."""
    nx = max(1, round(px / scale_x))
    nz = max(1, round(pz / scale_z))
    fx = (x % px) * (nx / float(px))
    fz = (z % pz) * (nz / float(pz))
    ix = math.floor(fx)
    iz = math.floor(fz)
    tx = fx - ix
    tz = fz - iz
    tx = tx * tx * (3.0 - 2.0 * tx)
    tz = tz * tz * (3.0 - 2.0 * tz)

    def v(dx, dz):
        return h3((ix + dx) % nx, 0, (iz + dz) % nz, seed) * 2.0 - 1.0

    a = v(0, 0) * (1.0 - tx) + v(1, 0) * tx
    b = v(0, 1) * (1.0 - tx) + v(1, 1) * tx
    return a * (1.0 - tz) + b * tz


def periodic_voronoi_crags(x, z, px, pz, seed):
    """Return (edge_dist, cell_height, facet_nx, facet_nz) for periodic Voronoi crags."""
    # 5 columns x 2 vertical tiers = 10 elongated vertical rock facets per 40x32 period
    gx_n, gz_n = 5, 2
    cw = px / float(gx_n)   # 8 px wide
    ch = pz / float(gz_n)   # 16 px tall (tall vertical crags, NOT square bricks!)
    fx = (x % px) / cw
    fz = (z % pz) / ch
    ix = math.floor(fx)
    iz = math.floor(fz)

    d1, d2 = 1e9, 1e9
    best_h = 0.0
    best_dx, best_dz = 0.0, 0.0
    for dz in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx_i = (ix + dx) % gx_n
            cz_i = (iz + dz) % gz_n
            jx = 0.18 + 0.64 * h3(cx_i, 1, cz_i, seed)
            jz = 0.15 + 0.70 * h3(cx_i, 2, cz_i, seed + 19)
            px_c = (ix + dx) + jx
            pz_c = (iz + dz) + jz
            ddx = fx - px_c
            ddz = (fz - pz_c) * 1.15  # slightly stretched vertically -> tall craggy slabs
            dist = math.sqrt(ddx * ddx + ddz * ddz)
            if dist < d1:
                d2 = d1
                d1 = dist
                best_h = h3(cx_i, 3, cz_i, seed + 41) * 2.0 - 1.0
                best_dx = ddx
                best_dz = ddz
            elif dist < d2:
                d2 = dist
    edge = clamp((d2 - d1) * 1.35, 0.0, 1.0)
    return edge, best_h, best_dx, best_dz


def rock_color(prominence, slope_up, crack_depth, z_frac, micro, highlight_boost=0.0):
    """Map local craggy rock geometry to bright warm GBA sandstone palette 1..11."""
    if crack_depth > 0.84:
        return 1
    if crack_depth > 0.68:
        return 2
    if crack_depth > 0.52:
        return 3
    # Bright warm GBA sandstone balance: dominant sunlit ochre/tan (7..9),
    # rich terracotta shaded facets (4..6), crisp highlights (10..11) on crests only.
    score = (
        0.10
        + 0.44 * clamp(prominence, 0.0, 1.0)
        + 0.22 * clamp(slope_up, 0.0, 1.0)
        + 0.14 * clamp(z_frac, 0.0, 1.0)
        + 0.15 * highlight_boost
        + 0.09 * micro
        - 0.42 * crack_depth
    )
    if score < 0.16:
        return 3
    if score < 0.26:
        return 4
    if score < 0.36:
        return 5
    if score < 0.46:
        return 6
    if score < 0.56:
        return 7
    if score < 0.68:
        return 8
    if score < 0.80:
        return 9
    if score < 0.91:
        return 10
    return 11


def eval_wall_profile(x, z, variant=0):
    """Evaluate the wall surface (y_surf, crack_depth, prominence, slope_up, highlight_boost).

    Nominal tile edge is vy=5; smaller vy protrudes outward and larger vy carves crevices.
    """
    tau = 2.0 * math.pi
    px = 40.0
    z_per = z % 32.0

    # Tall, uneven, organically meandering vertical fluted DBZ canyon columns:
    # 4 asymmetric rock ribs per 40 px (widths ~5..7.5 px) matching the GBA art's vertical rhythm!
    if variant == 0:
        ribs = [
            (4.5, 4.6, 0.95, 0.0, 1.3),
            (14.0, 5.8, 1.12, 1.8, -1.1),
            (24.8, 5.2, 1.02, 3.6, 1.4),
            (34.5, 5.6, 1.08, 5.1, -0.9),
        ]
        seed = 137
    else:
        ribs = [
            (5.2, 5.4, 1.08, 1.1, -1.2),
            (15.6, 4.8, 0.96, 2.9, 1.3),
            (25.0, 5.8, 1.14, 4.4, -1.0),
            (35.0, 4.9, 1.00, 0.5, 1.1),
        ]
        seed = 389

    # Multi-frequency organic warp so vertical fissures curve naturally instead of being rulers
    warp = (
        1.4 * math.sin(tau * z_per / 32.0 + (0.3 if variant == 0 else 2.2))
        + 0.7 * periodic_noise2(x, z_per, 40, 32, 8.0, 8.0, seed + 7)
    )

    best_rib = 0.0
    second_rib = 0.0
    best_side = 0.0
    for cx, half_w, amp, phase, wobble in ribs:
        rib_cx = cx + warp + wobble * 0.55 * math.sin(tau * z_per / 32.0 + phase)
        dx = ((x - rib_cx + px * 0.5) % px) - px * 0.5
        # Width undulates gently along height (craggy rock swell & pinch)
        w_eff = half_w * (0.86 + 0.20 * math.sin(tau * z_per / 32.0 + phase * 1.7))
        u = dx / w_eff
        # Chiseled angular-rounded pillar profile
        val = max(0.0, 1.0 - (abs(u) ** 1.95)) * amp
        if val > best_rib:
            second_rib = best_rib
            best_rib = val
            best_side = -u  # >0 on sunlit side of rib, <0 on shadow side
        elif val > second_rib:
            second_rib = val

    # Tall elongated Voronoi rock facets -> angular crags & diagonal rock fractures!
    v_edge, v_h, v_dx, v_dz = periodic_voronoi_crags(x, z_per, 40, 32, seed + 53)
    # Sharp diagonal strata crack along Voronoi cell boundaries (thin, organic, never a grid!)
    facet_crack = (1.0 - smoothstep(0.04, 0.24, v_edge)) * 0.68
    # Narrow deep vertical cleft where adjacent fluted columns meet
    vert_fissure = (clamp(1.0 - best_rib / 0.34, 0.0, 1.0) ** 1.75) * 0.92
    # Diagonal secondary fracture lines (authentic DBZ rock cracks!)
    diag_phase = (x * 0.75 + z_per * 0.9375) % 30.0
    diag_crack = math.exp(-(((diag_phase - 15.0) / 1.4) ** 2)) * 0.32 * smoothstep(0.2, 0.7, best_rib)

    crack_depth = clamp(max(vert_fissure, facet_crack * 0.75, diag_crack), 0.0, 1.0)

    n_coarse = periodic_noise2(x, z_per, 40, 32, 5.0, 6.0, seed + 101)
    n_fine = periodic_noise2(x, z_per, 40, 32, 2.5, 2.5, seed + 131)

    # Vertical shape:
    # - Flaring chunky base talus (z = 0..12) anchored smoothly into the ground
    base_flare = (1.0 - smoothstep(0.0, 12.0, z)) * (1.2 + 0.45 * best_rib)
    ground_tuck = (1.0 - smoothstep(0.0, 1.6, z)) * 0.35
    # - Knobby sunlit upper shoulder (z = 52..60) beveling gently into the rim cap
    brow_swell = math.exp(-(((z - 55.0) / 5.5) ** 2)) * 0.65 * best_rib
    crest_bevel = smoothstep(58.5, 63.5, z) * 1.45

    # Controlled 3D relief: protrudes up to +3.0 px outward (vy=2.0), carves -2.5 px inward (vy=7.5)
    protrude = (
        best_rib * 2.45
        + v_h * 0.65 * smoothstep(0.15, 0.6, best_rib)
        + base_flare
        + brow_swell
        - ground_tuck
        - crest_bevel
        - vert_fissure * 2.15
        - facet_crack * 0.85
        + n_coarse * 0.55
        + n_fine * 0.25
    )
    y_surf = clamp(5.3 - protrude, 1.8, 7.8)
    prominence = clamp((5.6 - y_surf) / 3.8, 0.0, 1.0)
    # Upward-tilted chiseled facet faces catch bright warm highlights!
    slope_up = clamp(
        0.52 + 0.48 * clamp(v_dz * 1.6, -1.0, 1.0) + 0.28 * smoothstep(54.0, 63.0, z) - 0.30 * facet_crack,
        0.0,
        1.0,
    )
    # Crisp bright sandstone ridge highlight along the crown of each fluted vertical column
    highlight_boost = clamp(
        0.45 * smoothstep(0.45, 0.95, best_rib)
        + 0.35 * clamp(v_h, 0.0, 1.0)
        + 0.25 * clamp(-v_dx * 1.4 + best_side * 0.4, 0.0, 1.0),
        0.0,
        1.0,
    )
    return y_surf, crack_depth, prominence, slope_up, highlight_boost


def build_cliff_wall(variant=0):
    """Build 40x12x64 craggy vertical DBZ sandstone cliff wall (.vox)."""
    sx, sy, sz = 40, 12, 64
    data = bytearray(sx * sy * sz)

    for z in range(sz):
        z_frac = z / float(sz - 1)
        for x in range(sx):
            y_surf, crack, prom, slope_up, hi_boost = eval_wall_profile(x, z, variant)
            y_start = clamp(int(round(y_surf)), 1, sy - 3)
            for y in range(y_start, sy):
                depth_in = y - y_start
                if depth_in >= 3:
                    col = 6  # warm mid-terracotta interior backing
                else:
                    micro = periodic_noise2(x, z % 32, 40, 32, 2.5, 2.5, 901 + variant * 13) * 0.5 + 0.5
                    local_crack = clamp(crack + (0.14 if depth_in == 1 and crack > 0.35 else 0.0), 0.0, 1.0)
                    col = rock_color(prom, slope_up, local_crack, z_frac, micro, hi_boost)
                    if z <= 4 and crack > 0.55 and depth_in == 0 and h3(x, y, z, 555 + variant) > 0.90:
                        col = 29 if z <= 1 else 30
                data[(z * sy + y) * sx + x] = col
    return sx, sy, sz, data


def build_cliff_cap(kind="grass"):
    """Build a 40x12x12 beveled cliff rim cap ('grass' or 'sand').

    CliffMesh places voxel mz at hi_y + (mz - 8), so mz=7 sits flush with the plateau;
    vy=5 is the nominal cliff boundary.
    """
    sx, sy, sz = 40, 12, 12
    data = bytearray(sx * sy * sz)
    tau = 2.0 * math.pi
    is_grass = (kind == "grass")

    for x in range(sx):
        tuft_wave = (
            0.55 * math.sin(tau * x / 20.0 + 0.5)
            + 0.30 * math.sin(tau * x / 10.0 + 1.9)
            + 0.15 * periodic_noise2(x, 0, 40, 8, 2.0, 4.0, 601 if is_grass else 613)
        )
        if is_grass:
            front_y = 3
            back_y = 8
            drape_drop = clamp(int(round(2.5 + tuft_wave * 1.1)), 1, 4)
            # Soft 1-voxel grass tuft crest only; flush on the inner and outer bevels.
            crest_raise = 1 if tuft_wave > -0.15 else 0
            for y in range(front_y, back_y + 1):
                dist_front = y - front_y
                dist_back = back_y - y
                z_hi = 7 + (crest_raise if 1 <= dist_front <= 3 and dist_back >= 2 else 0)
                if dist_front == 0:
                    z_lo = 7 - drape_drop
                elif dist_front == 1:
                    z_lo = 7 - max(1, drape_drop - 1)
                elif dist_front == 2:
                    z_lo = 6
                else:
                    z_lo = 7
                z_lo = clamp(z_lo, 3, 7)
                z_hi = clamp(z_hi, z_lo, sz - 1)
                for z in range(z_lo, z_hi + 1):
                    n = h3(x, y, z, 641)
                    if z < 5:
                        col = 12 if n < 0.55 else 13
                    elif z == 5:
                        col = 13 if dist_front == 0 else 14
                    elif z == 6:
                        col = 14 if n < 0.45 else 15
                    elif z == 7:
                        col = 15 if n < 0.30 else (16 if n < 0.78 else 17)
                    else:
                        col = 17 if n < 0.65 else 18
                    data[(z * sy + y) * sx + x] = col
        else:
            # Wastelands rocky mesa brow: flush with the plateau ground (z_hi = 7, top at
            # exact hi_y) so there is no jagged raised parapet, with a smooth 45-degree
            # sandstone bevel curving cleanly down into the vertical rock wall.
            front_y = 3
            back_y = 7
            drape_drop = 2 if tuft_wave > 0.15 else 1
            for y in range(front_y, back_y + 1):
                dist_front = y - front_y
                if dist_front == 0:
                    # Outer 45-degree bevel starts 1 voxel below the flat top (z=6)
                    z_hi = 6
                    z_lo = 6 - drape_drop
                elif dist_front == 1:
                    z_hi = 7
                    z_lo = 6 - max(0, drape_drop - 1)
                elif dist_front == 2:
                    z_hi = 7
                    z_lo = 6
                else:
                    z_hi = 7
                    z_lo = 7
                z_lo = clamp(z_lo, 4, z_hi)
                for z in range(z_lo, z_hi + 1):
                    n = h3(x, y, z, 677)
                    if z < 6:
                        col = 20 if n < 0.55 else 21
                    elif z == 6:
                        col = 21 if (dist_front == 0 or n < 0.50) else 22
                    else:
                        if dist_front == 1:
                            col = 22 if n < 0.35 else (23 if n < 0.80 else 24)
                        else:
                            col = 21 if n < 0.25 else (22 if n < 0.72 else 23)
                    data[(z * sy + y) * sx + x] = col
    return sx, sy, sz, data


def main():
    out_dir = "assets/models/nature"
    models = [
        ("cliff_wall_a.vox", build_cliff_wall(0)),
        ("cliff_wall_b.vox", build_cliff_wall(1)),
        ("cliff_cap_grass.vox", build_cliff_cap("grass")),
        ("cliff_cap_sand.vox", build_cliff_cap("sand")),
    ]
    for name, (sx, sy, sz, data) in models:
        path = os.path.join(out_dir, name)
        n = write_vox(path, sx, sy, sz, data, CLIFF_PALETTE)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
