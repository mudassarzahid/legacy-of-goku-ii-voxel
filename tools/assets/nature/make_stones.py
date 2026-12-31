#!/usr/bin/env python3
"""Generate grey granite boulder models (stone_small/medium/large.vox) in assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_stones.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

# Normalized sun direction in .vox axes (+x east, +y north, +z up)
_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen

# Exact GBA granite palette (cool charcoal shadows -> crisp sunlit stone highlights)
STONE_PALETTE = [
    (52, 54, 66),     # 1: deep slate crevice / base shadow
    (74, 76, 80),     # 2: dark charcoal rock shadow
    (96, 98, 102),    # 3: shaded granite
    (120, 122, 126),  # 4: mid-dark granite
    (148, 148, 150),  # 5: mid granite
    (174, 174, 176),  # 6: light-mid granite
    (198, 198, 200),  # 7: sunlit granite
    (222, 222, 224),  # 8: bright sunlit facet
    (246, 246, 242),  # 9: warm sunlit crest
    (255, 255, 255),  # 10: peak specular rock ridge
]


def build_boulder(sx, sy, sz, rx, ry, rz, taper, facets, seed):
    """Build a craggy faceted granite boulder using half-space facet planes."""
    data = bytearray(sx * sy * sz)
    cx = sx * 0.5
    cy = sy * 0.5
    # Center of mass slightly below mid-height for a grounded conical-rounded rock
    cz = rz * 0.42

    # Generate chiseled rock planes distributed around the boulder
    planes = []
    for i, (px, py, pz, dist, sharp) in enumerate(facets):
        pl = math.sqrt(px * px + py * py + pz * pz) or 1.0
        planes.append((px / pl, py / pl, pz / pl, dist, sharp))

    # Diagonal fracture crease plane for authentic Dragon Ball boulder character
    cr_nx, cr_ny, cr_nz = 0.55, -0.35, 0.75
    cl = math.sqrt(cr_nx * cr_nx + cr_ny * cr_ny + cr_nz * cr_nz)
    cr_nx, cr_ny, cr_nz = cr_nx / cl, cr_ny / cl, cr_nz / cl

    for z in range(sz):
        fz = (z + 0.5) / float(sz)  # 0 at bottom, 1 at top
        # Conical taper: wide stable base (z ~ 0.15..0.35), narrowing toward rugged crown
        # Slight inward tuck right at z=0..1 so bottom sits organically on the ground
        base_tuck = 0.86 + 0.14 * clamp(fz / 0.14, 0.0, 1.0)
        crown_taper = (1.0 - taper * (fz ** 1.45))
        scale_h = max(0.20, base_tuck * crown_taper)

        for y in range(sy):
            for x in range(sx):
                # Normalized coordinates relative to boulder core
                nx0 = (x + 0.5 - cx) / (rx * scale_h)
                ny0 = (y + 0.5 - cy) / (ry * scale_h)
                nz0 = (z + 0.5 - cz) / (rz * 0.62)

                # Base rounded rock envelope
                ellip = math.sqrt(nx0 * nx0 + ny0 * ny0 + nz0 * nz0)
                if ellip > 1.25:
                    continue

                # Evaluate faceted half-space planes in normalized boulder space
                ux = (x + 0.5 - cx) / rx
                uy = (y + 0.5 - cy) / ry
                uz = (z + 0.5 - cz) / (rz * 0.65)

                max_p = -99.0
                sec_p = -99.0
                best_n = (ux, uy, uz)
                for pnx, pny, pnz, pdist, psharp in planes:
                    d = (ux * pnx + uy * pny + uz * pnz) / pdist
                    if d > max_p:
                        sec_p = max_p
                        max_p = d
                        best_n = (pnx, pny, pnz)
                    elif d > sec_p:
                        sec_p = d

                # Blend smooth ellipsoid with sharp granite facets
                surf = 0.42 * ellip + 0.58 * max_p
                # Subtle chiseled micro-roughness
                rough = (h3(x // 2, y // 2, z // 2, seed) - 0.5) * 0.055
                if surf + rough > 1.0:
                    continue

                # Surface normal blends dominant facet normal with smooth radial normal
                rl = math.sqrt(ux * ux + uy * uy + uz * uz) or 1.0
                snx = best_n[0] * 0.72 + (ux / rl) * 0.28
                sny = best_n[1] * 0.72 + (uy / rl) * 0.28
                snz = best_n[2] * 0.72 + (uz / rl) * 0.28
                sl = math.sqrt(snx * snx + sny * sny + snz * snz) or 1.0
                snx, sny, snz = snx / sl, sny / sl, snz / sl

                # Directional sun lighting (upper-left bright white-grey -> deep cool east shadow)
                ndotl = snx * SUN_X + sny * SUN_Y + snz * SUN_Z
                # Facet seam darkening where two planes meet (chiseled boulder look!)
                seam = clamp(1.0 - (max_p - sec_p) * 5.0, 0.0, 1.0)
                # Subtle diagonal rock crack line across the boulder face
                crack_d = abs(ux * cr_nx + uy * cr_ny + (uz - 0.15) * cr_nz)
                crack = 0.22 if (crack_d < 0.085 and z > 3 and z < sz - 4) else 0.0
                # Ground contact darkening at bottom rows
                ground_ao = 0.26 * (1.0 - clamp(fz / 0.22, 0.0, 1.0))

                # Subtle stone grain speckle
                grain = (h3(x, y, z, seed + 17) - 0.5) * 0.12
                # Smooth natural granite gradient: crisp white-grey west facets, charcoal east shade
                shade = 0.52 + 0.46 * ndotl - 0.16 * seam - crack - ground_ao * 0.85 + grain
                if shade < 0.08:
                    col = 1
                else:
                    ci = int(round(clamp(shade, 0.0, 1.0) * 8.5)) + 2
                    col = int(clamp(ci, 2, 10))
                data[(z * sy + y) * sx + x] = col

    return sx, sy, sz, data


# Facet directions: (nx, ny, nz, dist, sharp)
# Crafted to give asymmetric, natural Dragon Ball rock silhouettes matching the 2D art
SMALL_FACETS = [
    (-0.75, -0.45,  0.55, 0.96, 1.0),  # sunlit SW upper bevel
    (-0.35, -0.70,  0.65, 0.94, 1.0),  # sunlit front-left ridge
    ( 0.55, -0.60,  0.50, 0.95, 1.0),  # shaded SE slope
    ( 0.85, -0.15,  0.30, 0.94, 1.0),  # steep shaded east flank
    (-0.85,  0.20,  0.35, 0.95, 1.0),  # west shoulder
    (-0.45,  0.75,  0.50, 0.96, 1.0),  # NW back facet
    ( 0.50,  0.70,  0.45, 0.95, 1.0),  # NE back facet
    ( 0.05,  0.05,  1.00, 0.98, 1.0),  # slightly tilted rounded crown
    ( 0.00, -0.95, -0.10, 0.96, 1.0),  # lower front base
    ( 0.00,  0.95, -0.10, 0.96, 1.0),  # lower back base
    ( 0.10, -0.25, -1.00, 0.72, 1.0),  # flat grounded underside
]

MEDIUM_FACETS = [
    (-0.70, -0.50,  0.48, 0.96, 1.0),  # broad sunlit west-front slab
    (-0.20, -0.68,  0.68, 0.95, 1.0),  # upper front ridge
    ( 0.55, -0.55,  0.52, 0.93, 1.0),  # dark chiseled east-front face
    ( 0.88, -0.10,  0.22, 0.95, 1.0),  # steep east cliff face
    (-0.88,  0.10,  0.28, 0.96, 1.0),  # west crag
    (-0.40,  0.78,  0.45, 0.95, 1.0),  # NW back slab
    ( 0.55,  0.68,  0.42, 0.94, 1.0),  # NE back slab
    (-0.12,  0.08,  0.98, 0.97, 1.0),  # peaked craggy crown
    (-0.30, -0.90, -0.12, 0.97, 1.0),  # lower front left foot
    ( 0.40, -0.88, -0.12, 0.95, 1.0),  # lower front right foot
    ( 0.00,  0.95, -0.10, 0.96, 1.0),  # lower back foot
    ( 0.00,  0.00, -1.00, 0.72, 1.0),  # grounded base
]

LARGE_FACETS = [
    (-0.68, -0.48,  0.50, 0.95, 1.0),
    (-0.15, -0.65,  0.72, 0.94, 1.0),
    ( 0.58, -0.52,  0.50, 0.93, 1.0),
    ( 0.90, -0.05,  0.25, 0.95, 1.0),
    (-0.86,  0.18,  0.30, 0.95, 1.0),
    (-0.42,  0.76,  0.46, 0.95, 1.0),
    ( 0.52,  0.70,  0.44, 0.94, 1.0),
    (-0.08,  0.04,  0.99, 0.98, 1.0),
    (-0.35, -0.88, -0.10, 0.96, 1.0),
    ( 0.35, -0.88, -0.10, 0.95, 1.0),
    ( 0.00,  0.94, -0.10, 0.96, 1.0),
    ( 0.00,  0.00, -1.00, 0.72, 1.0),
]


def main():
    out_dir = os.path.join("assets", "models", "nature")
    os.makedirs(out_dir, exist_ok=True)

    # Full boulder depth fitted to the 45-degree oblique silhouette (IoU 0.92 / 0.89 / 0.97)
    # rather than squeezed to the collision box; `solid=1` in the pack keeps walkers out.
    specs = [
        ("stone_small.vox",  19, 16, 12,  9.2,  7.7, 11.8, 0.42, SMALL_FACETS, 101),
        ("stone_medium.vox", 25, 20, 15, 12.1,  9.6, 14.8, 0.40, MEDIUM_FACETS, 211),
        ("stone_large.vox",  29, 22, 20, 14.2, 10.6, 19.7, 0.36, LARGE_FACETS, 317),
    ]
    for name, sx, sy, sz, rx, ry, rz, taper, facets, seed in specs:
        sx, sy, sz, data = build_boulder(sx, sy, sz, rx, ry, rz, taper, facets, seed)
        path = os.path.join(out_dir, name)
        n = write_vox(path, sx, sy, sz, data, STONE_PALETTE)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
