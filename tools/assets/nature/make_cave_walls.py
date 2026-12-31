#!/usr/bin/env python3
"""Generate modular cave wall and rim-cap models in assets/models/nature/.

Writes cave_wall_a.vox, cave_wall_b.vox (40x12x64, periodic mod 40) and
cave_cap.vox (40x12x12).

Run from the repository root:
  python3 tools/assets/nature/make_cave_walls.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402

# 30-colour subterranean cave rock palette (indices 1..30; 0 is empty).
# Sampled directly from LoG2's GBA cave wall tiles:
#   (41,41,41), (65,65,65), (98,57,32), (139,82,41), (189,106,41), (123,32,123).
CAVE_PALETTE = [
    # 1..11: Warm subterranean rock ramp (deep fissure -> ochre ridge crest)
    (24, 22, 26),     # 1: deep cavern crack shadow
    (41, 41, 41),     # 2: GBA charcoal fissure
    (58, 42, 34),     # 3: dark umber under-ledge
    (76, 46, 28),     # 4: deep cave umber
    (98, 57, 32),     # 5: dominant GBA dark brown cave rock
    (112, 66, 36),    # 6: mid shaded brown cave rock (deep_col)
    (128, 76, 39),    # 7: warm russet cavern rib
    (139, 82, 41),    # 8: GBA warm burnt-sienna ridge
    (160, 92, 42),    # 9: warm ochre ridge facet
    (184, 104, 42),   # 10: GBA bright amber-ochre highlight
    (204, 122, 56),   # 11: peak warm ridge edge

    # 12..16: Cool slate-grey basalt rock strata accents
    (46, 46, 50),     # 12: dark slate seam
    (65, 65, 65),     # 13: GBA cool dark-grey stone facet
    (80, 74, 72),     # 14: weathered taupe-slate
    (98, 74, 65),     # 15: GBA dusty brown-grey accent
    (114, 86, 72),    # 16: light dusty stone edge

    # 17..22: Deep violet / amethyst mineral veins (GBA signature cave detail)
    (62, 22, 68),     # 17: shadowed violet fissure
    (88, 26, 94),     # 18: deep amethyst vein
    (116, 32, 118),   # 19: dark GBA purple crystal
    (123, 32, 123),   # 20: exact GBA purple mineral vein
    (148, 46, 146),   # 21: lit amethyst crystal edge
    (174, 72, 170),   # 22: bright purple mineral glint

    # 23..30: Dark cavern ceiling / top-rim rock crust (blends into cave gloom)
    (18, 16, 20),     # 23: deep ceiling rock shadow
    (28, 24, 26),     # 24: dark basalt top crust
    (38, 32, 32),     # 25: shadowed cavern rim
    (52, 40, 34),     # 26: dark umber rim rock
    (68, 46, 34),     # 27: warm dark rim rock
    (84, 54, 34),     # 28: mid-dark brow stone
    (102, 62, 36),    # 29: warm brow ridge
    (122, 74, 40),    # 30: brow edge highlight
]


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0) if edge1 != edge0 else 0.0, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def periodic_noise2(x, z, px, pz, scale_x, scale_z, seed):
    """Smooth periodic 2D value noise with integer period (px, pz)."""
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


def periodic_cave_crags(x, z, px, pz, seed):
    """Tall sinuous vertical cave rock ribs (periodic in px=40, pz=32)."""
    gx_n, gz_n = 6, 2
    cw = px / float(gx_n)
    ch = pz / float(gz_n)
    # Slight vertical sinuosity so rock strata flow organically like GBA caves
    warp = 1.6 * math.sin(2.0 * math.pi * (z % pz) / float(pz) + seed * 0.7)
    fx = ((x + warp) % px) / cw
    fz = (z % pz) / ch
    ix = math.floor(fx)
    iz = math.floor(fz)

    d1, d2 = 1e9, 1e9
    best_h = 0.0
    best_dx, best_dz = 0.0, 0.0
    best_id = 0
    for dz in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx_i = (ix + dx) % gx_n
            cz_i = (iz + dz) % gz_n
            jx = 0.16 + 0.68 * h3(cx_i, 1, cz_i, seed)
            jz = 0.15 + 0.70 * h3(cx_i, 2, cz_i, seed + 17)
            px_c = (ix + dx) + jx
            pz_c = (iz + dz) + jz
            ddx = fx - px_c
            ddz = (fz - pz_c) * 1.35  # tall vertical karst striations
            dist = math.sqrt(ddx * ddx + ddz * ddz)
            if dist < d1:
                d2 = d1
                d1 = dist
                best_h = h3(cx_i, 3, cz_i, seed + 43) * 2.0 - 1.0
                best_dx = ddx
                best_dz = ddz
                best_id = cx_i * 7 + cz_i * 13
            elif dist < d2:
                d2 = dist
    edge = clamp((d2 - d1) * 1.45, 0.0, 1.0)
    return edge, best_h, best_dx, best_dz, best_id


def cave_rock_color(prominence, slope_up, crack_depth, z_frac, micro, purple_vein, slate_band, top_dark):
    """Map local cave wall geometry to authentic GBA cave rock palette 1..30."""
    # Deep fissures stay dark charcoal/slate
    if crack_depth > 0.80:
        return 1
    if crack_depth > 0.62:
        return 2
    # Deep purple/amethyst mineral veins nestled in fractures & recessed pockets
    if purple_vein > 0.56:
        if purple_vein > 0.84 and prominence > 0.45:
            return 22
        if purple_vein > 0.74:
            return 21 if slope_up > 0.4 else 20
        if purple_vein > 0.64:
            return 19
        return 18 if crack_depth < 0.45 else 17

    # Darken upper rim smoothly toward cavern ceiling gloom
    if top_dark > 0.55:
        t = clamp(prominence * 0.6 + slope_up * 0.3 + micro * 0.15 - crack_depth * 0.5, 0.0, 1.0)
        if t < 0.18:
            return 24
        if t < 0.35:
            return 25
        if t < 0.52:
            return 26
        if t < 0.70:
            return 27
        if t < 0.86:
            return 28
        return 29

    # Cool dark slate strata patches (GBA (65,65,65) and (98,74,65) accents)
    if slate_band > 0.66 and crack_depth < 0.50:
        if prominence < 0.35:
            return 12
        if prominence < 0.58:
            return 13
        if prominence < 0.76:
            return 14
        return 15 if micro < 0.3 else 16

    score = (
        0.08
        + 0.46 * clamp(prominence, 0.0, 1.0)
        + 0.22 * clamp(slope_up, 0.0, 1.0)
        + 0.12 * clamp(z_frac, 0.0, 1.0)
        + 0.09 * micro
        - 0.46 * crack_depth
        - 0.24 * top_dark
    )
    if score < 0.14:
        return 2
    if score < 0.24:
        return 3
    if score < 0.34:
        return 4
    if score < 0.45:
        return 5
    if score < 0.55:
        return 6
    if score < 0.65:
        return 7
    if score < 0.75:
        return 8
    if score < 0.85:
        return 9
    if score < 0.94:
        return 10
    return 11


def build_cave_wall(seed):
    """Build a 40x12x64 sculpted subterranean cave wall module."""
    sx, sy, sz = 40, 12, 64
    voxels = {}
    front_y_map = [[5] * sx for _ in range(sz)]
    meta = [[None] * sx for _ in range(sz)]

    for z in range(sz):
        # z in [16..47] repeats vertically with period 32; z=0..15 is base talus; z=48..63 is brow
        z_per = z % 32
        z_frac = z / float(sz - 1)
        talus = 1.0 - smoothstep(0.0, 14.0, z)
        brow_t = smoothstep(50.0, 63.0, z)

        for x in range(sx):
            # Primary vertical karst rib undulations (periodic mod 40)
            rib_a = math.sin(2.0 * math.pi * x / 40.0 * 3.0 + seed * 1.1)
            rib_b = math.sin(2.0 * math.pi * x / 40.0 * 5.0 + 0.7 * math.sin(2.0 * math.pi * z_per / 32.0) + seed * 2.3)
            edge, cell_h, fdx, fdz, cell_id = periodic_cave_crags(x, z_per, sx, 32, seed + 11)
            macro = periodic_noise2(x, z_per, sx, 32, 10.0, 10.0, seed + 29)
            detail = periodic_noise2(x, z_per, sx, 32, 4.0, 4.0, seed + 53)
            micro = h3(x, 0, z, seed + 97) * 2.0 - 1.0

            # Crack depth along Voronoi rock fracture lines
            crack = 1.0 - smoothstep(0.04, 0.34, edge)
            # Horizontal strata ledges every ~16 px
            strata = 0.35 * math.sin(2.0 * math.pi * z_per / 16.0 + 1.4 * macro)

            # Outward displacement from nominal vy=5 (smaller vy = more protruding)
            disp = (
                1.35 * rib_a
                + 0.75 * rib_b
                + 1.05 * cell_h
                + 0.80 * macro
                + 0.35 * detail
                + strata
                - 2.25 * crack
                + 1.65 * talus * (0.55 + 0.45 * macro)
                - 1.30 * brow_t
            )
            # Subtle overhang right below the brow (z=48..55)
            disp += 0.65 * math.exp(-((z - 52.0) / 4.5) ** 2)

            fy = int(round(clamp(5.0 - disp, 1.0, 9.0)))
            front_y_map[z][x] = fy

            # Amethyst / violet mineral veins tucked near vertical fractures & selected cells
            vein_noise = periodic_noise2(x + 3, z_per, sx, 32, 5.0, 8.0, seed + 131)
            vein_spot = 1.0 - smoothstep(0.10, 0.48, edge)
            purple_vein = (
                0.55 * vein_spot
                + 0.45 * clamp(vein_noise * 0.8 + 0.3, 0.0, 1.0)
                - 0.25 * brow_t
                - 0.20 * talus
            )
            if (cell_id + seed) % 3 != 0:
                purple_vein -= 0.14

            slate_band = (
                0.5 * (periodic_noise2(x, z_per, sx, 32, 8.0, 6.0, seed + 173) * 0.5 + 0.5)
                + 0.5 * (1.0 if (cell_id % 5 == 0) else 0.0)
            )

            meta[z][x] = (crack, z_frac, micro, purple_vein, slate_band, brow_t, fdz)

    # Second pass: compute local vertical slope & prominence for authentic chiseled shading
    for z in range(sz):
        for x in range(sx):
            fy = front_y_map[z][x]
            crack, z_frac, micro, purple_vein, slate_band, brow_t, fdz = meta[z][x]
            fy_up = front_y_map[min(sz - 1, z + 1)][x]
            fy_dn = front_y_map[max(0, z - 1)][x]
            fy_l = front_y_map[z][(x - 1) % sx]
            fy_r = front_y_map[z][(x + 1) % sx]
            # Protruding relative to neighbours = bright ridge; recessed = shaded pocket
            prominence = clamp((5.5 - fy) / 4.5 + 0.12 * ((fy_l + fy_r) * 0.5 - fy), 0.0, 1.0)
            slope_up = clamp(0.5 + 0.28 * (fy_up - fy_dn) - 0.18 * fdz, 0.0, 1.0)

            c0 = cave_rock_color(prominence, slope_up, crack, z_frac, micro, purple_vein, slate_band, brow_t)
            # Slightly darker interior rock right behind the front surface
            c1 = cave_rock_color(prominence * 0.72, slope_up * 0.7, min(1.0, crack + 0.22),
                                 z_frac, micro, purple_vein * 0.5, slate_band * 0.7, max(brow_t, 0.2))
            for y in range(fy, sy):
                if y == fy:
                    col = c0
                elif y == fy + 1:
                    col = c1
                else:
                    col = 4 if (y + x + z) % 3 == 0 else 5
                voxels[(x, y, z)] = col

    return sx, sy, sz, voxels


def build_cave_cap(seed):
    """Build a 40x12x12 dark rugged cave-rock rim & ceiling cap."""
    sx, sy, sz = 40, 12, 12
    voxels = {}
    for x in range(sx):
        rim_n = periodic_noise2(x, 0, sx, 16, 6.0, 6.0, seed + 211)
        for y in range(sy):
            top_n = periodic_noise2(x, y, sx, 12, 5.0, 5.0, seed + 241)
            detail = periodic_noise2(x, y, sx, 12, 2.5, 2.5, seed + 277)
            micro = h3(x, y, 0, seed + 311) * 2.0 - 1.0

            # Front overhang bevel (y=2..5) -> solid top crust (y=6..11)
            front_cut = 3.2 + 0.85 * rim_n + 0.35 * detail
            if y < front_cut:
                continue

            # Gentle organic rocky crest height (mz in 4..10; mz=8 sits at cliff top)
            bevel = smoothstep(front_cut, front_cut + 2.5, float(y))
            z_lo = int(round(5.0 + 1.0 * (1.0 - bevel) + 0.5 * rim_n))
            z_hi = int(round(7.8 + 1.6 * bevel + 0.9 * top_n + 0.35 * detail))
            z_lo = max(3, min(z_lo, 7))
            z_hi = max(z_lo + 1, min(z_hi, sz - 1))

            for z in range(z_lo, z_hi + 1):
                is_top = (z == z_hi)
                is_front = (y <= front_cut + 1.2)
                if is_front and not is_top:
                    # Warm dark umber/brown bevel lip bridging wall to dark top crust
                    col = 28 if z >= z_hi - 1 else (27 if micro > 0 else 26)
                elif is_top:
                    # Dark subterranean basalt/umber top crust (blends softly into cave gloom)
                    t = 0.5 + 0.35 * top_n + 0.15 * detail + 0.12 * micro
                    if t < 0.25:
                        col = 23
                    elif t < 0.48:
                        col = 24
                    elif t < 0.72:
                        col = 25
                    else:
                        col = 26
                else:
                    col = 25 if z >= z_hi - 1 else 24
                voxels[(x, y, z)] = col

    return sx, sy, sz, voxels


def main():
    out_dir = _Path("assets/models/nature")
    out_dir.mkdir(parents=True, exist_ok=True)

    for name, fn, seed in [
        ("cave_wall_a.vox", build_cave_wall, 101),
        ("cave_wall_b.vox", build_cave_wall, 307),
        ("cave_cap.vox", build_cave_cap, 509),
    ]:
        sx, sy, sz, vox = fn(seed)
        grid = bytearray(sx * sy * sz)
        sxy = sx * sy
        for (x, y, z), c in vox.items():
            grid[z * sxy + y * sx + x] = c
        path = out_dir / name
        count = write_vox(str(path), sx, sy, sz, grid, CAVE_PALETTE)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {count} voxels)")


if __name__ == "__main__":
    main()
