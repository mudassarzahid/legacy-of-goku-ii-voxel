#!/usr/bin/env python3
"""Generate tropical jungle tree models (jungle_tree_a/b/c.vox) in assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_jungle_trees.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

from make_palm_tree import PALM_PALETTE

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3_xor, write_vox_list  # noqa: E402

_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen

# Sampled from the Area 3 jungle BG0 tiles.
JUNGLE_PALETTE = [
    # 1..11: Tropical jungle foliage (deep cool forest shadow -> sunlit yellow-lime tip)
    (28, 48, 36),     # 1: deepest under-canopy shade
    (41, 65, 32),     # 2: GBA dark forest shadow (dominant shade, sampled)
    (32, 98, 65),     # 3: GBA cool deep teal-green shade (sampled)
    (28, 128, 56),    # 4: rich deep jungle green
    (32, 164, 65),    # 5: GBA lush mid-dark emerald (sampled)
    (32, 189, 65),    # 6: GBA vibrant emerald frond (sampled)
    (32, 213, 65),    # 7: GBA bright emerald leaf (sampled)
    (52, 238, 65),    # 8: bright sunlit green leaf
    (123, 248, 65),   # 9: GBA bright lime frond (sampled)
    (172, 255, 65),   # 10: GBA sunlit lime-yellow crest (sampled)
    (205, 255, 65),   # 11: GBA peak sunlit yellow-lime tip (sampled)

    # 12..18: Blue-violet bark shared with the standalone palm trunk on BG3.
    *PALM_PALETTE[11:18],

    # 19..21: Forest floor ferns / root moss
    (32, 118, 44),    # 19: dark root moss
    (48, 162, 48),    # 20: lush grass/fern base
    (96, 210, 56),    # 21: bright fern tip
]


def build_jungle_tree(variant=0):
    """Build a lush tropical broadleaf/palm-frond tree (64x64x72 voxels)."""
    SX, SY, SZ = 64, 64, 72
    CX, CY = SX * 0.5, SY * 0.5
    grid = {}  # (x, y, z) -> color_index

    def put(x, y, z, c):
        ix, iy, iz = int(round(x)), int(round(y)), int(round(z))
        if 0 <= ix < SX and 0 <= iy < SY and 0 <= iz < SZ:
            grid[(ix, iy, iz)] = c

    # Slight organic trunk lean & crown height variation per variant
    lean_x = (-1.8, 1.4, -0.6)[variant]
    lean_y = (1.0, -1.2, 1.4)[variant]
    crown_base_z = (25, 23, 27)[variant]
    crown_top_z = (63, 60, 66)[variant]

    # ---- 1. Flaring tropical trunk & buttress roots (z = 0 .. crown_base_z + 10) ----
    trunk_h = crown_base_z + 12
    root_angles = [0.4 + variant * 0.9 + i * (2.0 * math.pi / 5.0) for i in range(5)]

    for z in range(0, trunk_h + 1):
        t = z / float(trunk_h)
        tx = CX + lean_x * (t ** 1.4)
        ty = CY + lean_y * (t ** 1.4)
        # Trunk tapers gently from base to crown, with subtle palm-ring ridges
        base_r = 4.6 * (1.0 - 0.38 * t)
        if z < 10:
            base_r += 2.6 * ((1.0 - z / 10.0) ** 1.7)
        ring = 0.28 * math.sin(z * 1.15)
        r_max = int(math.ceil(base_r + 6.0))
        for dy in range(-r_max, r_max + 1):
            for dx in range(-r_max, r_max + 1):
                dist = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                # Flaring roots near ground
                root_boost = 0.0
                if z < 11:
                    for ra in root_angles:
                        da = abs(((ang - ra + math.pi) % (2.0 * math.pi)) - math.pi)
                        if da < 0.45:
                            root_boost = max(root_boost, (1.0 - da / 0.45) * (1.0 - z / 11.0) * 5.2)
                eff_r = base_r + ring + root_boost
                if dist <= eff_r:
                    # Bark lighting by radial normal
                    nx = dx / max(1.0, dist)
                    ny = dy / max(1.0, dist)
                    dot = nx * SUN_X + ny * SUN_Y + 0.15 * SUN_Z
                    furrow = math.sin(ang * 7.0 + z * 0.25) * 0.65
                    # Shade upper trunk tucked inside the dense canopy
                    canopy_shade = -1.6 * max(0.0, (z - (crown_base_z - 3)) / 10.0)
                    tone = 14.8 + dot * 2.4 + furrow + canopy_shade + (h3_xor(int(tx+dx), int(ty+dy), z) - 0.5) * 0.7
                    c = max(12, min(18, int(round(tone))))
                    # Mossy base ferns right at z=0..2
                    if z <= 2 and dist > eff_r - 1.4 and h3_xor(int(tx+dx), int(ty+dy), z + 17) < 0.48:
                        c = 19 if z == 0 else (20 if dot < 0.1 else 21)
                    put(tx + dx, ty + dy, z, c)

    # ---- 2. Deep-shaded interior foliage core (recessed beneath arching fronds) ----
    # Kept slightly more compact and darker than the outer palm fronds so the
    # dramatic radiating star-burst tropical fronds read crisply in 3D instead of
    # merging into a smooth rounded dome.
    core_cx = CX + lean_x * 0.9
    core_cy = CY + lean_y * 0.9
    core_cz = crown_base_z + 13.0
    core_rx, core_ry, core_rz = 17.5, 17.0, 11.5

    lobes = [
        (core_cx, core_cy, core_cz + 2.5, 14.5, 14.0, 10.0),
    ]
    n_lobes = 7
    for i in range(n_lobes):
        a = variant * 0.7 + i * (2.0 * math.pi / n_lobes)
        rad = 9.5 + (i % 2) * 2.5
        lx = core_cx + math.cos(a) * rad
        ly = core_cy + math.sin(a) * rad
        lz = core_cz - 1.5 + (i % 3) * 1.8
        lobes.append((lx, ly, lz, 9.2, 8.8, 7.2))

    for z in range(crown_base_z - 2, crown_top_z - 8):
        for y in range(6, SY - 6):
            for x in range(6, SX - 6):
                best = 9.0
                for lx, ly, lz, rx, ry, rz in lobes:
                    d = ((x - lx) / rx) ** 2 + ((y - ly) / ry) ** 2 + ((z - lz) / rz) ** 2
                    if d < best:
                        best = d
                if best > 1.05:
                    continue
                bump = (h3_xor(x // 2, y // 2, z // 2) - 0.5) * 0.30
                if best + bump > 1.0:
                    continue
                if best < 0.55:
                    continue
                nx = (x - core_cx) / core_rx
                ny = (y - core_cy) / core_ry
                nz = (z - core_cz) / core_rz
                nl = math.hypot(nx, ny, nz) + 1e-6
                nx, ny, nz = nx / nl, ny / nl, nz / nl
                dot = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
                hfrac = (z - (crown_base_z - 2)) / float(crown_top_z - crown_base_z + 2)
                tex = (h3_xor(x, y, z) - 0.5) * 1.3 + (h3_xor(x // 3, y // 3, z // 2) - 0.5) * 1.4
                tone = 1.2 + hfrac * 3.8 + dot * 2.0 + tex
                c = max(1, min(7, int(round(tone))))
                put(x, y, z, c)

    # Radiating arching fronds over deep teal-green crevices.
    tiers = [
        # (z_origin, count, length, rise, droop, width, phase_offset, bright_bias)
        (crown_base_z + 9,  10, 29.0,  7.5, 16.5, 4.6, 0.25 + variant * 0.5, -1.6),
        (crown_base_z + 18,  9, 27.5, 10.5, 15.5, 4.4, 0.62 + variant * 0.7, -0.3),
        (crown_base_z + 26,  7, 22.0, 10.5, 11.5, 4.0, 0.15 + variant * 1.1,  0.9),
        (crown_base_z + 32,  5, 14.5,  7.5,  6.5, 3.3, 0.90 + variant * 0.4,  1.8),
    ]

    for tier_idx, (z0, count, length, rise, droop, max_w, phase, bright_bias) in enumerate(tiers):
        for i in range(count):
            ang = phase + i * (2.0 * math.pi / count) + (h3_xor(variant, tier_idx, i) - 0.5) * 0.22
            flen = length * (0.86 + 0.28 * h3_xor(i, variant, tier_idx + 11))
            ca, sa = math.cos(ang), math.sin(ang)
            px_dir, py_dir = -sa, ca  # perpendicular across frond blade width

            steps = int(flen * 2.2)
            for s in range(steps + 1):
                u = s / float(steps)  # 0 at stem, 1 at pointed leaf tip
                r = u * flen
                # Arching parabola: rises smoothly near stem, then droops gracefully to tip
                fz = z0 + rise * math.sin(u * math.pi * 0.72) - droop * (u ** 2.15)
                fx = core_cx + ca * r
                fy = core_cy + sa * r

                # Pointed broad tropical leaf blade profile: widest around u=0.38, tapers to sharp tip
                half_w = max_w * math.sin(u * math.pi) ** 0.75 * (1.15 - 0.35 * u)
                # Midrib arch cross-section (V-trough / curved blade)
                nw = int(math.ceil(half_w))
                for w_step in range(-nw, nw + 1):
                    wf = abs(w_step) / max(0.5, half_w)
                    if wf > 1.05:
                        continue
                    bx = fx + px_dir * w_step
                    by = fy + py_dir * w_step
                    # Slight downward curl at blade edges
                    bz = fz - 0.9 * (wf ** 1.6)
                    # Blade normal tilts upward near arch crest, outward toward tip
                    slope_z = (rise * 0.72 * math.pi * math.cos(u * math.pi * 0.72) -
                               droop * 2.15 * (u ** 1.15)) / max(1.0, flen)
                    nx = ca * (-slope_z) * 0.4 + px_dir * (w_step / max(1.0, half_w)) * 0.25
                    ny = sa * (-slope_z) * 0.4 + py_dir * (w_step / max(1.0, half_w)) * 0.25
                    nz = 0.88
                    nl = math.hypot(nx, ny, nz) + 1e-6
                    dot = (nx * SUN_X + ny * SUN_Y + nz * SUN_Z) / nl

                    # Rich GBA tropical contrast: deep teal-emerald outer blades and
                    # undersides, with crisp sunlit yellow-lime highlights concentrated
                    # along the central arched midrib of upper fronds!
                    ridge_hi = (1.0 - wf * 0.85) ** 1.35 * (1.0 - abs(u - 0.45) * 1.2)
                    edge_shade = -1.6 * (wf ** 1.4)
                    tip_shade = -2.0 * max(0.0, u - 0.68) / 0.32
                    stem_shade = -2.0 * max(0.0, 0.25 - u) / 0.25
                    jt = (h3_xor(int(bx), int(by), int(bz)) - 0.5) * 0.8
                    tone = 4.6 + bright_bias + dot * 2.2 + ridge_hi * 3.2 + edge_shade + tip_shade + stem_shade + jt
                    c_top = max(2, min(11, int(round(tone))))
                    put(bx, by, bz, c_top)
                    # Give the frond blade 1 voxel of darker underside thickness so it reads solid from below
                    if wf < 0.72 and u < 0.88:
                        c_under = max(1, min(6, c_top - 3))
                        put(bx, by, bz - 1.0, c_under)

    voxels = [(x, y, z, c) for (x, y, z), c in grid.items()]
    return SX, SY, SZ, voxels


def main():
    for idx, suffix in enumerate(("a", "b", "c")):
        sx, sy, sz, vox = build_jungle_tree(idx)
        out_path = f"assets/models/nature/jungle_tree_{suffix}.vox"
        write_vox_list(out_path, sx, sy, sz, vox, JUNGLE_PALETTE)
        print(f"wrote {out_path}: {sx}x{sy}x{sz}, {len(vox)} voxels")


if __name__ == "__main__":
    main()
