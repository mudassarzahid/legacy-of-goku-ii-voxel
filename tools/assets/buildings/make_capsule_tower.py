#!/usr/bin/env python3
"""Generate West City's spherical Capsule Tower (assets/models/buildings/capsule_tower.vox).

Equatorial window glass uses palette indices 10..14 so it glows at night.

Run from the repository root:
  python3 tools/assets/buildings/make_capsule_tower.py
"""
import math

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import hollow_interior, write_vox  # noqa: E402

# Palette (indices 1..255). Window glass: 10..14 (`windows=10-14` in pack.ini).
PALETTE = [
    # 1..9: Pearl-white to airy silver-grey sphere & stalk shading
    (254, 255, 255),  # 1: white_peak (sunlit highlight)
    (248, 250, 253),  # 2: white_bright
    (238, 242, 247),  # 3: white_main
    (226, 231, 238),  # 4: white_mid
    (212, 218, 226),  # 5: white_shade
    (196, 204, 214),  # 6: white_deep
    (180, 188, 200),  # 7: white_shadow (neck / underside)
    (120, 130, 146),  # 8: seam_grey (recessed panel seam & cap groove)
    (56, 70, 92),     # 9: slate_trim (window band frame & deep groove)

    # 10..14: Gleaming sky/cobalt-blue equatorial glass band (glows at night)
    (196, 240, 255),  # 10: glass_glint
    (128, 204, 252),  # 11: glass_bright
    (72, 158, 236),   # 12: glass_main
    (36, 108, 198),   # 13: glass_mid
    (22, 70, 148),    # 14: glass_deep
]


def build_capsule_tower():
    """Build West City's pearl-white spherical Capsule Tower (scale=2.0 -> 168x168x256 px)."""
    SX, SY, SZ = 84, 84, 128
    CX, CY = SX * 0.5, SY * 0.5
    data = bytearray(SX * SY * SZ)

    def idx(x, y, z):
        return (z * SY + y) * SX + x

    # Light direction (upper-left-front, matching GBA West City art)
    lx, ly, lz = -0.45, -0.40, 0.80
    ll = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ll, ly / ll, lz / ll

    def white_shade(nx, ny, nz, bias=0.0):
        d = nx * lx + ny * ly + nz * lz + bias
        if d > 0.72:
            return 1
        if d > 0.48:
            return 2
        if d > 0.22:
            return 3
        if d > -0.04:
            return 4
        if d > -0.30:
            return 5
        if d > -0.55:
            return 6
        return 7

    def glass_shade(nx, ny, nz, dz_norm):
        # Sky-blue reflective sheen sweeping across the curved equatorial band
        d = nx * lx + ny * ly + nz * lz
        band = d + 0.35 * math.sin(nx * 3.8 + ny * 2.1) - 0.18 * dz_norm
        if band > 0.62:
            return 10
        if band > 0.25:
            return 11
        if band > -0.10:
            return 12
        if band > -0.42:
            return 13
        return 14

    # 1. Cylindrical pearl-white stalk (vz = 0..56 -> world Y = 0..112 px)
    # Slightly elliptical (rx=17.0, ry=14.5 -> 68x58 px) to fit the 9x5 walk-map footprint
    # cleanly while reading round from every angle.
    STALK_RX, STALK_RY = 17.0, 14.5
    STALK_TOP = 57
    for z in range(0, STALK_TOP):
        # Subtle stepped base collar at z=0..2 and slight taper at neck
        scale_r = 1.04 if z <= 1 else (1.02 if z == 2 else 1.0)
        rx = STALK_RX * scale_r
        ry = STALK_RY * scale_r
        # Ambient occlusion darkening right under the overhanging sphere
        neck_bias = -0.45 * max(0.0, (z - 43.0) / 14.0) ** 1.4
        base_bias = -0.14 if z == 0 else (-0.06 if z == 1 else 0.0)
        for y in range(SY):
            dy = (y + 0.5) - CY
            if abs(dy) > ry + 1.0:
                continue
            for x in range(SX):
                dx = (x + 0.5) - CX
                rr = (dx / rx) ** 2 + (dy / ry) ** 2
                if rr > 1.0:
                    continue
                if z == 2 and rr > 0.90:
                    c = 6
                else:
                    nlen = math.sqrt(dx * dx + dy * dy) or 1.0
                    c = white_shade(dx / nlen, dy / nlen, 0.05, bias=neck_bias + base_bias)
                data[idx(x, y, z)] = c

    # 2. Giant pearl-white spherical globe (R=39 -> 156 px diameter, centered at vz=87)
    SPHERE_CZ = 87.0
    SPHERE_R = 39.0
    z_lo = max(0, int(math.floor(SPHERE_CZ - SPHERE_R - 1)))
    z_hi = min(SZ, int(math.ceil(SPHERE_CZ + SPHERE_R + 1)))
    for z in range(z_lo, z_hi):
        dz = (z + 0.5) - SPHERE_CZ
        dz_norm = dz / SPHERE_R
        for y in range(SY):
            dy = (y + 0.5) - CY
            for x in range(SX):
                dx = (x + 0.5) - CX
                r2 = dx * dx + dy * dy + dz * dz
                if r2 > SPHERE_R * SPHERE_R:
                    continue
                r = math.sqrt(r2) or 1.0
                nx, ny, nz = dx / r, dy / r, dz / r
                horiz_r = math.sqrt(dx * dx + dy * dy)

                # Recessed dark circular crown cap ring on top of the dome
                if nz > 0.65 and 22.8 <= horiz_r <= 24.4 and r >= SPHERE_R - 1.5:
                    c = 8
                # Gleaming cobalt-blue equatorial ribbon window (slightly below equator)
                elif -11.5 <= dz <= -5.5 and r >= SPHERE_R - 1.8:
                    if dz <= -10.5 or dz >= -6.3:
                        c = 9  # crisp slate frame above/below glass band
                    else:
                        c = glass_shade(nx, ny, nz, dz_norm)
                # Subtle lower horizontal structural panel seam below the blue band
                elif -18.5 <= dz <= -17.3 and r >= SPHERE_R - 1.6:
                    c = 8
                # Slight shadow band directly beneath the window ledge
                elif -13.0 <= dz < -11.5:
                    c = white_shade(nx, ny, nz, bias=-0.22)
                else:
                    # Slight highlight inside the circular top crown cap
                    cap_bias = 0.08 if (nz > 0.72 and horiz_r < 22.8) else 0.0
                    c = white_shade(nx, ny, nz, bias=cap_bias)
                data[idx(x, y, z)] = c

    data = hollow_interior(SX, SY, SZ, data)
    return SX, SY, SZ, data


def main():
    sx, sy, sz, data = build_capsule_tower()
    out = "assets/models/buildings/capsule_tower.vox"
    count = write_vox(out, sx, sy, sz, data, PALETTE)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {count} voxels")


if __name__ == "__main__":
    main()
