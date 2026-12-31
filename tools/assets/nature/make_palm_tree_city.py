#!/usr/bin/env python3
"""Generate West City and Kame Island ornamental palm trees in assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_palm_tree_city.py
"""
import math

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3_xor, write_vox_list  # noqa: E402

# Sampled from Capsule Corp and West City palm tiles.
PALM_CITY_PALETTE = [
    # 1..10: Lush emerald-to-sunlit-lime palm fronds
    (16, 48, 16),     # 1: deepest under-crown shadow
    (20, 76, 20),     # 2: dark forest green underside
    (24, 108, 24),    # 3: rich shaded emerald
    (28, 138, 28),    # 4: deep mid emerald
    (32, 168, 28),    # 5: vibrant GBA emerald frond
    (40, 196, 32),    # 6: bright emerald blade
    (64, 218, 36),    # 7: sunlit bright green
    (104, 234, 44),   # 8: lime-green rib highlight
    (152, 246, 56),   # 9: bright yellow-lime sunlit rib
    (192, 252, 76),   # 10: peak sunlit tip glint

    # 11..19: Warm golden-brown / cinnamon ringed trunk
    (56, 28, 12),     # 11: deep chocolate bark crevice
    (84, 42, 16),     # 12: dark umber trunk shade
    (114, 58, 22),    # 13: warm chestnut shadow
    (144, 76, 28),    # 14: cinnamon-brown midtone
    (176, 98, 36),    # 15: warm amber-ochre bark
    (204, 124, 48),   # 16: golden-tan ring band
    (226, 152, 66),   # 17: sunlit honey-ochre highlight
    (242, 182, 92),   # 18: peak sunlit golden bark
    (72, 48, 24),     # 19: fibrous husk & coconut dark

    # 20..21: Husk / coconut mid & highlight
    (102, 68, 32),    # 20: coconut / husk mid
    (136, 94, 46),    # 21: coconut highlight
]


def build_palm_tree_city(lean=0):
    """Build an ornamental palm tree; `lean` bends the trunk west by that many voxels."""
    SX, SY, SZ = 46 + lean, 46, 70
    CX, CY = SX * 0.5, SY * 0.5
    foot_x = CX + lean * 0.5
    grid = {}

    def put(x, y, z, c):
        ix, iy, iz = int(round(x)), int(round(y)), int(round(z))
        if 0 <= ix < SX and 0 <= iy < SY and 0 <= iz < SZ:
            grid[(ix, iy, iz)] = c

    # ---- 1. Slender golden-brown ringed trunk (z = 0 .. 46) ----
    trunk_h = 46
    for z in range(0, trunk_h + 1):
        t = z / float(trunk_h)
        # Gentle organic sway matching the graceful city palm silhouette
        tx = foot_x - lean * t ** 1.6 - 0.8 * math.sin(t * math.pi) + 0.9 * (t * t)
        ty = CY + 0.6 * math.sin(t * math.pi * 0.9)
        base_r = 3.4 - 0.55 * t
        if z < 6:
            base_r += 1.6 * ((1.0 - z / 6.0) ** 1.5)
        if z > 40:
            base_r += 1.3 * ((z - 40) / 6.0)
        # Prominent alternating horizontal palm bark rings
        ring_phase = math.sin(z * 1.95)
        ring = 0.28 * ring_phase
        r_max = int(math.ceil(base_r + 2.0))
        for dy in range(-r_max, r_max + 1):
            for dx in range(-r_max, r_max + 1):
                dist = math.hypot(dx, dy)
                if dist <= base_r + ring:
                    nx = dx / max(dist, 0.5)
                    ny = dy / max(dist, 0.5)
                    sun = -nx * 0.78 - ny * 0.32
                    crown_ao = 0.55 * ((z - 36) / 10.0) if z >= 36 else 0.0
                    root_ao = 0.25 * (1.0 - z / 5.0) if z < 5 else 0.0
                    band = 0.30 * ring_phase
                    jit = (h3_xor(int(tx + dx), int(ty + dy), z) - 0.5) * 0.16
                    shade = sun + band + jit - crown_ao - root_ao
                    if z >= 43 and shade < 0.0:
                        c = 19 if shade < -0.25 else 20
                    elif shade > 0.68:
                        c = 18
                    elif shade > 0.42:
                        c = 17
                    elif shade > 0.18:
                        c = 16
                    elif shade > -0.04:
                        c = 15
                    elif shade > -0.26:
                        c = 14
                    elif shade > -0.48:
                        c = 13
                    elif shade > -0.70:
                        c = 12
                    else:
                        c = 11
                    put(tx + dx, ty + dy, z, c)

    top_x = foot_x - lean + 0.9
    top_y = CY

    # ---- 2. Under-crown fibrous husk & tucked coconuts (z = 42 .. 49) ----
    for i in range(4):
        ang = i * (math.pi * 0.5) + 0.45
        cx = top_x + math.cos(ang) * 3.4
        cy = top_y + math.sin(ang) * 3.4
        cz = 44.5
        for dz in range(-2, 3):
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    if dx * dx + dy * dy + dz * dz <= 4.2:
                        c = 21 if (-dx - dy + dz > 1) else (20 if dz >= 0 else 19)
                        put(cx + dx, cy + dy, cz + dz, c)

    # Dark shadowed inner crown core (z = 45 .. 53)
    for iz in range(45, 54):
        for iy in range(int(top_y - 6), int(top_y + 7)):
            for ix in range(int(top_x - 6), int(top_x + 7)):
                dx = (ix - top_x) / 5.6
                dy = (iy - top_y) / 5.6
                dz = (iz - 49.0) / 4.2
                if dx * dx + dy * dy + dz * dz <= 1.0:
                    c = 1 if iz <= 48 else (2 if dx > 0 else 3)
                    put(ix, iy, iz, c)

    # ---- 3. Three tiers of distinct arching palm fronds ----
    # Each frond sweeps out from the crown core, rises gently, then arches
    # downward with individual serrated drooping leaflets.
    tiers = [
        # (count, angle_offset, length, start_z, rise_z, droop_z, blade_w, droop_leaf)
        (7, 0.15, 20.5, 48.0, 4.5, 16.5, 3.6, 3.8),   # lower sweeping fronds
        (6, 0.62, 18.5, 51.0, 8.5, 14.0, 3.4, 3.2),   # mid radiating fronds
        (5, 0.32, 13.5, 53.5, 11.0, 8.5, 2.8, 2.2),   # upper bursting crown fronds
    ]

    for tier_idx, (count, a_off, length, z0, rise, droop, max_w, leaf_drop) in enumerate(tiers):
        for k in range(count):
            ang = a_off + k * (2.0 * math.pi / count) + (h3_xor(tier_idx, k, 7) - 0.5) * 0.18
            ca, sa = math.cos(ang), math.sin(ang)
            px, py = -sa, ca  # perpendicular in XY
            flen = length * (0.92 + 0.16 * h3_xor(k, tier_idx, 13))

            steps = int(flen * 2.2)
            for s in range(steps + 1):
                u = s / float(steps)  # 0 at core -> 1 at tip
                r = 2.0 + u * flen
                # Arch trajectory: rises quickly, peaks around u=0.35, droops at tip
                fz = z0 + rise * math.sin(min(u * 1.45, 1.0) * math.pi * 0.5) - droop * (u ** 2.15)
                fx = top_x + ca * r
                fy = top_y + sa * r

                # Width tapers at base and tip, serrated rhythm for individual leaflets
                serr = 0.78 + 0.22 * math.sin(u * flen * 2.1)
                half_w = max_w * math.sin(u * math.pi) ** 0.75 * serr
                if u > 0.85:
                    half_w = max(0.5, half_w * (1.0 - (u - 0.85) / 0.18))

                # Central frond spine (brighter sunlit rib on top)
                sun_dir = (-ca * 0.6 - sa * 0.3 + 0.35)
                rib_c = 9 if (tier_idx >= 1 and u < 0.75 and sun_dir > 0.25) else (
                    8 if (u < 0.8 and sun_dir > 0.0) else 6
                )
                put(fx, fy, fz + 0.5, rib_c)
                put(fx, fy, fz - 0.5, 2 if tier_idx == 0 else 3)

                # Leaflets fanning out perpendicular to spine and drooping downward
                w_steps = max(1, int(math.ceil(half_w * 1.6)))
                for side in (-1, 1):
                    for ws in range(1, w_steps + 1):
                        v = ws / float(w_steps)  # 0 at rib -> 1 at edge
                        off = side * v * half_w
                        # Leaflets fold downward away from the central spine
                        dz_drop = -leaf_drop * (v ** 1.45) * (0.45 + 0.55 * u)
                        lx = fx + px * off
                        ly = fy + py * off
                        lz = fz + dz_drop

                        # Shade by tier, sun orientation, and ridge vs underside
                        sun = (-ca * 0.45 - sa * 0.25) + (-px * side * 0.30) + (0.35 * (1.0 - v))
                        tier_boost = 0.22 * tier_idx - 0.22 * (u ** 1.4)
                        jit = (h3_xor(int(lx), int(ly), int(lz)) - 0.5) * 0.18
                        sh = sun + tier_boost + jit

                        if sh > 0.72:
                            c = 10
                        elif sh > 0.48:
                            c = 9
                        elif sh > 0.28:
                            c = 8
                        elif sh > 0.10:
                            c = 7
                        elif sh > -0.08:
                            c = 6
                        elif sh > -0.26:
                            c = 5
                        elif sh > -0.44:
                            c = 4
                        elif sh > -0.62:
                            c = 3
                        else:
                            c = 2
                        put(lx, ly, lz, c)
                        # Dark underside thickness along inner half of blade
                        if v < 0.65 and tier_idx < 2:
                            put(lx, ly, lz - 1.0, 1 if tier_idx == 0 else 2)

    voxels = [(x, y, z, c) for (x, y, z), c in grid.items()]
    return SX, SY, SZ, voxels


def main():
    # The lean matches the Kame Island palm: crown 38 px west of its foot. The
    # island's other palm leans the other way (crown east of its foot), so the
    # `_east` model is the lean one mirrored.
    for name, lean, mirror in (("palm_tree_city", 0, False), ("palm_tree_city_lean", 38, False),
                               ("palm_tree_city_lean_east", 38, True)):
        sx, sy, sz, voxels = build_palm_tree_city(lean)
        if mirror:
            voxels = [(sx - 1 - x, y, z, c) for (x, y, z, c) in voxels]
        out = f"assets/models/nature/{name}.vox"
        count = write_vox_list(out, sx, sy, sz, voxels, PALM_CITY_PALETTE)
        print(f"wrote {out}: {sx}x{sy}x{sz}, {count} voxels")


if __name__ == "__main__":
    main()
