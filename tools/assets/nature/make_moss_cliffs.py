#!/usr/bin/env python3
"""Generate the mossy jungle cliff kit (moss_wall_a/b.vox, moss_cap.vox).

Shares sizes, bands, and nominal boundary vy=5 with make_cliffs.py; CliffMesh
takes the kit palette from the first wall and uses index 6 for cut rock.

Run from the repository root:
  python3 tools/assets/nature/make_moss_cliffs.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, write_vox  # noqa: E402
from make_cliffs import eval_wall_profile, periodic_noise2, smoothstep  # noqa: E402

# Sampled from area 18's BG3 jungle cliff tiles. The face is lit by the engine,
# so the dominant moss stays at the GBA body colour rather than brightened.
MOSS_PALETTE = [
    # 1..14: moss ramp, crevice -> sunlit cushion glint
    (41, 41, 41),     # 1: GBA charcoal outline in the deepest crevices
    (46, 70, 0),      # 2: under-brow olive shadow
    (65, 106, 0),     # 3: GBA deep moss crevice
    (80, 118, 0),     # 4: dark olive dither
    (90, 124, 0),     # 5: shaded moss behind the face
    (98, 131, 0),     # 6: GBA shaded moss (CliffMesh interior colour)
    (110, 140, 0),    # 7: lower side of a cushion
    (123, 148, 0),    # 8: GBA dominant moss body
    (139, 180, 41),   # 9: GBA sunlit cushion
    (156, 156, 0),    # 10: GBA khaki moss spot
    (172, 189, 65),   # 11: GBA pale moss
    (189, 189, 0),    # 12: GBA yellow moss spot
    (172, 213, 65),   # 13: GBA bright cushion crown
    (205, 255, 65),   # 14: GBA moss glint

    # 15..24: rock fang ramp, outline -> sunlit tan tip
    (62, 36, 20),     # 15: deep fang crack
    (98, 57, 32),     # 16: GBA dark umber
    (123, 57, 0),     # 17: GBA rust shade
    (139, 82, 41),    # 18: GBA shaded rock
    (172, 98, 65),    # 19: GBA mid rock
    (189, 106, 41),   # 20: GBA ochre rock
    (205, 131, 82),   # 21: GBA tan rock body
    (222, 164, 131),  # 22: GBA sunlit tan
    (255, 238, 213),  # 23: GBA specular tip
    (131, 106, 82),   # 24: GBA moss-stained grey-brown rock
]

SX, SY, SZ = 40, 12, 64
SEAM_PX = 5.0

# Rock fangs at the foot: (centre x, base half-width, height, lean px per z).
# Heights stay below z=16 so no tip lands in the repeating middle band, and no fang
# enters the shared seam strip, which keeps a/b neighbours continuous.
FANGS = (
    ((9.0, 4.4, 15.5, 0.05), (15.5, 3.0, 10.0, -0.06), (22.5, 5.0, 15.5, 0.02),
     (29.5, 3.6, 12.5, -0.04), (34.0, 2.4, 7.5, 0.06)),
    ((8.0, 3.0, 9.0, 0.06), (14.0, 4.8, 15.5, -0.03), (21.5, 3.8, 13.0, 0.05),
     (27.0, 2.6, 8.0, -0.05), (32.0, 4.2, 15.0, 0.03)),
)

# Exposed rock knobs where the moss is thin: (x, z in the 32-px period, rx, rz).
KNOBS = (
    ((12.0, 25.0, 3.6, 4.2), (28.0, 8.0, 2.8, 3.4), (33.0, 31.0, 2.4, 2.8)),
    ((10.5, 5.0, 3.0, 3.6), (22.0, 21.0, 3.8, 4.4), (31.5, 13.0, 2.4, 3.0)),
)


def seam_weight(x):
    """0 on the tile seam, 1 once SEAM_PX inside: blends a variant into the shared profile."""
    return smoothstep(0.0, SEAM_PX, min(x + 0.5, SX - 0.5 - x))


def cushions(x, z_per, seed):
    """Return periodic noise-warped moss cushions (dome, crevice, up, cell)."""
    gx_n, gz_n = 7, 5
    fx = (x % SX) * gx_n / float(SX) + 0.45 * periodic_noise2(x, z_per, 40, 32, 6.0, 6.0, seed + 3)
    fz = (z_per % 32) * gz_n / 32.0 + 0.45 * periodic_noise2(x, z_per, 40, 32, 6.0, 6.0, seed + 5)
    ix, iz = math.floor(fx), math.floor(fz)
    d1, d2, up, cell = 9.0, 9.0, 0.5, 0
    for dz in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx, cz = (ix + dx) % gx_n, (iz + dz) % gz_n
            ddx = fx - (ix + dx + 0.1 + 0.8 * h3(cx, 1, cz, seed))
            ddz = fz - (iz + dz + 0.1 + 0.8 * h3(cx, 2, cz, seed))
            d = math.hypot(ddx, ddz)
            if d < d1:
                d2, d1 = d1, d
                # Cushions catch the 2D art's top-left light on their upper-west side.
                up = clamp(0.5 + 0.9 * ddz - 0.5 * ddx, 0.0, 1.0)
                cell = cx * 7 + cz
            elif d < d2:
                d2 = d
    dome = clamp(1.0 - (d1 / 0.8) ** 2, 0.0, 1.0)
    crevice = 1.0 - smoothstep(0.0, 0.18 + 0.12 * h3(cell, 4, 0, seed), d2 - d1)
    return dome, crevice, up, cell


def moss_surface(x, z, variant):
    """Evaluate the moss front over the sandstone rock profile."""
    z_per = z % 32
    y_rock, crack, _, _, _ = eval_wall_profile(x, z, variant)
    dome, crevice, up, _ = cushions(x, z_per, 211 + variant * 17)
    lumps = periodic_noise2(x, z_per, 40, 32, 4.0, 4.0, 241 + variant * 17)
    # Starts at z=48, never below: z=16..47 repeats on tall cliffs and would stripe.
    under_brow = smoothstep(47.5, 50.0, z) * (1.0 - smoothstep(52.5, 55.0, z))
    lip = math.exp(-(((z - 57.0) / 2.6) ** 2))
    # The sandstone talus flare would bury the fangs: the moss sits back behind them.
    foot = 1.0 - smoothstep(10.0, 16.0, z)
    y = (
        y_rock
        + 0.6
        - crack * 1.1
        - dome * 0.9
        + crevice * 0.5
        - lumps * 0.35
        + under_brow * 1.0
        - lip * (0.9 + 0.5 * dome)
        + foot * 1.6
    )
    return clamp(y, 1.8, 7.8), crevice, dome, up, under_brow


def blended_surface(x, z, variant):
    """Variant b eases into variant a's profile at the seams, so a|b|a spans meet flush."""
    w = seam_weight(x) if variant else 1.0
    if w >= 1.0:
        return moss_surface(x, z, variant)
    a = moss_surface(x, z, 0)
    if w <= 0.0:
        return a
    b = moss_surface(x, z, variant)
    return tuple(p * (1.0 - w) + q * w for p, q in zip(a, b, strict=True))


def moss_color(x, z, crevice, dome, up, under_brow, seed):
    """Front moss voxel: GBA body olive, green crowns with yellow specks, dithered crevices."""
    n = h3(x, 0, z, seed)
    m = h3(x, 1, z, seed)
    if under_brow > 0.6:
        return 2 if m < 0.45 else (3 if m < 0.8 else 4)
    if crevice > 0.62:
        # The art shades crevices with a scattered dither, brown where rock shows through.
        if crevice > 0.85 and m > 0.82:
            return 1 if n < 0.5 else 16
        return 3 if m < 0.5 else (4 if m < 0.85 else 24)
    score = 0.25 + 0.34 * dome + 0.34 * up - 0.5 * crevice - 0.3 * under_brow + 0.2 * (n - 0.5)
    if score < 0.2:
        return 6
    if score < 0.3:
        return 7
    if score < 0.62:
        return 10 if m > 0.95 else (12 if m > 0.88 else 8)
    if score < 0.78:
        return 12 if m > 0.8 else 9
    return 14 if m > 0.88 else (13 if m > 0.72 else (11 if m > 0.55 else 9))


def fang_at(x, z, variant):
    """Rock fang covering (x, z): (front y, u across -1..1, t up 0..1) or None."""
    best = None
    for cx, w0, height, lean in FANGS[variant]:
        if z >= height:
            continue
        t = z / height
        # Concave taper to a sharp point: stalagmite teeth, not rounded posts.
        hw = w0 * (1.0 - t) ** 0.8 + 0.35
        u = (x + 0.5 - (cx + lean * z)) / hw
        if abs(u) >= 1.0:
            continue
        bulge = (3.3 - 0.9 * t) * math.sqrt(1.0 - u * u)
        y = 5.4 - bulge
        if best is None or y < best[0]:
            best = (y, u, t)
    return best


def fang_color(x, z, u, t, depth_in):
    if abs(u) > 0.82:
        # The GBA fangs carry a dark outline against the moss.
        return 16 if t < 0.6 or (x + z) % 2 else 1
    if depth_in:
        return 18
    if z <= 1:
        return 17 if (x + z) % 2 else 18
    crack = abs(u - 0.32 + 0.12 * math.sin(z * 0.9)) < 0.1
    if crack and t < 0.85:
        return 15
    n = h3(x, 3, z, 733)
    # Left half takes the art's top-left light; right half falls to rust shade.
    lit = -u * 0.7 + 0.25 * t + 0.15 * (n - 0.5)
    if lit > 0.45:
        return 23 if t > 0.75 and n > 0.8 else 22
    if lit > 0.05:
        return 21
    if lit > -0.25:
        return 20 if n > 0.5 else 19
    if lit > -0.5:
        return 18
    return 17


def knob_at(x, z, variant):
    """Exposed rock knob strength 0..1 at (x, z); knobs live only in the repeating middle."""
    if z < 16 or z > 47:
        return 0.0
    best = 0.0
    for kx, kz, rx, rz in KNOBS[variant]:
        dx = x + 0.5 - kx
        dz = ((z % 32) + 0.5 - kz + 16.0) % 32.0 - 16.0
        r = math.hypot(dx / rx, dz / rz) + 0.25 * periodic_noise2(x, z % 32, 40, 32, 2.0, 2.0, 401 + variant)
        best = max(best, clamp(1.0 - r, 0.0, 1.0))
    return best


def build_moss_wall(variant):
    """40x12x64 moss face, solid from the front surface to the back like the sandstone walls."""
    data = bytearray(SX * SY * SZ)
    seed = 311 + variant * 29
    for z in range(SZ):
        for x in range(SX):
            y_surf, crevice, dome, up, under_brow = blended_surface(x, z, variant)
            fang = fang_at(x, z, variant)
            knob = knob_at(x, z, variant)
            # Moss tucks in round each fang's foot, so the teeth stand clear of it.
            if fang is None:
                near = fang_at(x - 1, z, variant) or fang_at(x + 1, z, variant)
                if near is not None:
                    y_surf += 0.6
                    crevice = max(crevice, 0.6)
            elif fang[0] < y_surf:
                y_surf = fang[0]
            else:
                fang = None
            if knob > 0.0:
                y_surf = max(1.8, y_surf - 0.8 * knob)
            y_start = clamp(int(round(y_surf)), 1, SY - 3)
            for y in range(y_start, SY):
                depth_in = y - y_start
                if depth_in >= 3:
                    col = 6
                elif fang is not None:
                    col = fang_color(x, z, fang[1], fang[2], depth_in)
                    # Moss creeps a voxel or two up the fang bases.
                    if depth_in == 0 and z <= 2 and h3(x, 1, z, seed) > 0.55:
                        col = 3 if z == 0 else 7
                elif knob > 0.15:
                    n = h3(x, 2, z, seed)
                    if knob < 0.3:
                        col = 3 if (x + z) % 2 else 16
                    elif depth_in:
                        col = 18
                    else:
                        col = 24 if n < 0.35 else (21 if n < 0.7 else 19)
                elif depth_in == 0:
                    col = moss_color(x, z, crevice, dome, up, under_brow, seed)
                else:
                    col = 5 if crevice < 0.5 else 4
                data[(z * SY + y) * SX + x] = col
    return SX, SY, SZ, data


def build_moss_cap():
    """Build the 40x12x12 overhanging moss turf lip (mz=7 sits flush with the plateau)."""
    sx, sy, sz = 40, 12, 12
    data = bytearray(sx * sy * sz)
    for x in range(sx):
        dome, _, _, _ = cushions(x, 8, 523)
        wave = periodic_noise2(x, 0, 40, 8, 5.0, 4.0, 541)
        front_y = 2 if dome > 0.45 else 3
        drape = clamp(int(round(2.4 + 1.6 * dome + 0.8 * wave)), 1, 4)
        # Moss beards: the odd strand hangs past the lip.
        if h3(x, 0, 0, 557) > 0.86:
            drape += 1
        for y in range(front_y, 9):
            dist_front = y - front_y
            raised = dome > 0.25 and 1 <= dist_front <= 3 and y <= 6
            z_hi = 8 if raised else 7
            z_lo = 7 - max(0, drape - dist_front) if dist_front < 3 else 7
            z_lo = clamp(z_lo, 2, 7)
            for z in range(z_lo, z_hi + 1):
                n = h3(x, y, z, 571)
                if z == z_lo and z < 6:
                    col = 2 if n < 0.6 else 3
                elif z < 6:
                    col = 3 if (x + z) % 2 else 4
                elif z == 6:
                    col = 7 if dist_front <= 1 else 6
                elif z == z_hi:
                    # Same mix as the plateau's moss ground tiles, so the lip reads as its edge.
                    col = 8 if n < 0.45 else (9 if n < 0.75 else (12 if n < 0.88 else (13 if n < 0.96 else 14)))
                else:
                    col = 8 if n < 0.75 else 9
                data[(z * sy + y) * sx + x] = col
    return sx, sy, sz, data


def main():
    out_dir = "assets/models/nature"
    models = [
        ("moss_wall_a.vox", build_moss_wall(0)),
        ("moss_wall_b.vox", build_moss_wall(1)),
        ("moss_cap.vox", build_moss_cap()),
    ]
    for name, (sx, sy, sz, data) in models:
        path = os.path.join(out_dir, name)
        n = write_vox(path, sx, sy, sz, data, MOSS_PALETTE)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
