#!/usr/bin/env python3
"""Generate 20 round, food, capsule, and Dragon Ball item models into assets/models/items/*.vox.

Run from the repository root:
  python3 tools/assets/items/make_round_items.py
"""
import math
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "items")


# ---------------------------------------------------------------------------
# Shared colour, SDF, palette and export helpers
# ---------------------------------------------------------------------------

def _lerp_rgb(c0, c1, t):
    t = clamp(t, 0.0, 1.0)
    return (
        int(round(c0[0] + (c1[0] - c0[0]) * t)),
        int(round(c0[1] + (c1[1] - c0[1]) * t)),
        int(round(c0[2] + (c1[2] - c0[2]) * t)),
    )


def _sample_gradient(stops, t):
    """Smooth piecewise-linear RGB interpolation across stops for t in [0, 1]."""
    t = clamp(t, 0.0, 1.0)
    pos = t * (len(stops) - 1)
    i0 = int(math.floor(pos))
    i1 = min(len(stops) - 1, i0 + 1)
    return _lerp_rgb(stops[i0], stops[i1], pos - i0)


def _seg_dist(px, py, ax, ay, bx, by):
    """Distance from point (px, py) to segment AB."""
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c1 = vx * wx + vy * wy
    if c1 <= 0.0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    b = c1 / c2
    return math.hypot(px - (ax + b * vx), py - (ay + b * vy))


def _arc_dist(px, py, cx, cy, r, a0, a1):
    """Distance from point (px, py) to circular arc centered at (cx, cy)."""
    ang = math.atan2(py - cy, px - cx)
    span = (a1 - a0) % math.tau
    rel = (ang - a0) % math.tau
    if rel <= span:
        return abs(math.hypot(px - cx, py - cy) - r)
    p0x, p0y = cx + r * math.cos(a0), cy + r * math.sin(a0)
    p1x, p1y = cx + r * math.cos(a1), cy + r * math.sin(a1)
    return min(math.hypot(px - p0x, py - p0y), math.hypot(px - p1x, py - p1y))


def _digit_sdf(digit, u, v, half_w=0.175):
    """Signed distance to clean bold geometric digits '1', '3', '5' in normalized
    box u in [-0.55, 0.55], v in [-1.0, 1.0] (+v is up). Negative inside stroke."""
    if digit == "1":
        # Tall bold stem, crisp angled flag, balanced base foot
        d = _seg_dist(u, v, 0.05, -0.78, 0.05, 0.78)
        d = min(d, _seg_dist(u, v, -0.34, 0.44, 0.05, 0.78))
        d = min(d, _seg_dist(u, v, -0.36, -0.78, 0.44, -0.78))
        return d - half_w
    if digit == "3":
        # Open-left crisp '3' with wide clean counters above & below center bar
        d = _arc_dist(u, v, 0.00, 0.43, 0.36, -math.pi * 0.50, math.pi * 0.80)
        d = min(d, _seg_dist(u, v, -0.14, 0.07, 0.04, 0.07))
        d = min(d, _arc_dist(u, v, 0.00, -0.37, 0.42, -math.pi * 0.82, math.pi * 0.50))
        return d - half_w
    if digit == "5":
        # Crisp flat top bar + sharp vertical left stem + smooth lower belly
        # Distinct angular top-left corner so it never resembles 'S'
        d = _seg_dist(u, v, -0.36, 0.78, 0.38, 0.78)
        d = min(d, _seg_dist(u, v, -0.36, 0.14, -0.36, 0.78))
        d = min(d, _seg_dist(u, v, -0.36, 0.14, 0.04, 0.14))
        d = min(d, _arc_dist(u, v, -0.02, -0.32, 0.46, -math.pi * 0.80, math.pi * 0.48))
        return d - half_w
    raise ValueError(f"Unsupported digit: {digit}")


def _star5_sdf(u, v, r_out, r_in_ratio=0.41):
    """Exact 2D signed distance to an upright 5-pointed star centered at (0,0)."""
    r_in = r_out * r_in_ratio
    pts = []
    for k in range(10):
        ang = math.pi * 0.5 + k * (math.pi / 5.0)
        r = r_out if (k % 2 == 0) else r_in
        pts.append((r * math.cos(ang), r * math.sin(ang)))
    min_d = 1e9
    inside = False
    n = len(pts)
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        d = _seg_dist(u, v, ax, ay, bx, by)
        if d < min_d:
            min_d = d
        if (ay > v) != (by > v):
            x_int = ax + (v - ay) * (bx - ax) / (by - ay)
            if u < x_int:
                inside = not inside
    return -min_d if inside else min_d


def _finalize(col_zyx, palette, hollow=True):
    """Crop tightly with base at z=0, compact the palette (<= 255), hollow
    the interior, and return (sx, sy, sz, flat_bytes, pal)."""
    zs, ys, xs = np.nonzero(col_zyx)
    z0, z1 = int(zs.min()), int(zs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    cropped = col_zyx[z0:z1 + 1, y0:y1 + 1, x0:x1 + 1]
    sz, sy, sx = cropped.shape
    used = sorted(int(v) for v in np.unique(cropped) if v != 0)
    assert len(used) <= 255, f"Palette overflow: {len(used)} > 255"
    remap = np.zeros(256, dtype=np.uint8)
    new_pal = []
    for new_i, old_i in enumerate(used, start=1):
        remap[old_i] = new_i
        new_pal.append(palette[old_i - 1])
    packed = remap[cropped]
    flat = packed.tobytes()
    if hollow:
        flat = hollow_interior(sx, sy, sz, flat)
    return sx, sy, sz, flat, new_pal


class PaletteBuilder:
    """Deterministic RGB -> 1-based palette index table (<= 255 entries)."""

    def __init__(self):
        self.colors = []
        self.index = {}

    def idx(self, rgb):
        c = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
        i = self.index.get(c)
        if i is None:
            self.colors.append(c)
            i = len(self.colors)
            if i > 255:
                raise ValueError("Palette exceeded 255 entries")
            self.index[c] = i
        return i


def build_senzu_bean():
    ramp = [
        (14, 128, 48),    # 0: deepest emerald underside
        (22, 156, 58),    # 1: dark emerald lower curve
        (28, 180, 64),    # 2: rich emerald belly
        (34, 204, 65),    # 3: vibrant cool green shade
        (72, 214, 65),    # 4: bright spring transition
        (118, 222, 65),   # 5: primary lush senzu green
        (132, 236, 70),   # 6: sunlit vibrant green
        (144, 246, 84),   # 7: bright lime ridge sheen
        (170, 255, 118),  # 8: glossy specular halo
        (196, 255, 148),  # 9: crisp glossy lime-mint highlight
        (216, 255, 176),  # 10: peak waxy specular glint
    ]
    pb = PaletteBuilder()
    idxs = [pb.idx(c) for c in ramp]

    sx, sy, sz = 64, 42, 60
    col = np.zeros((sz, sy, sx), dtype=np.uint8)

    # Kidney-bean spine tilted ~38 deg in X-Z.
    p0 = (-10.2, 33.5)
    p1 = (-5.5, 14.2)
    p2 = (12.0, 14.0)

    n_samples = 96
    ts = np.linspace(0.0, 1.0, n_samples)
    spine = []
    for t in ts:
        mt = 1.0 - t
        bx = mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0]
        bz = mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1]
        tx = 2.0 * mt * (p1[0] - p0[0]) + 2.0 * t * (p2[0] - p1[0])
        tz = 2.0 * mt * (p1[1] - p0[1]) + 2.0 * t * (p2[1] - p1[1])
        tlen = math.hypot(tx, tz)
        tx, tz = tx / tlen, tz / tlen
        # Inner concave normal (pointing upper-right)
        inx, inz = tz, -tx
        # Plump, chunky bean radius (fat & juicy, not skinny!)
        r_xz = 15.2 - 1.2 * t + 0.6 * math.cos((t - 0.1) * math.pi * 1.2)
        # Generously plump in Y (~84% of X-Z radius -> ~26 voxels deep)
        r_y = r_xz * 0.84
        spine.append((t, bx, bz, tx, tz, inx, inz, r_xz, r_y))

    cx, cy = sx * 0.5, sy * 0.5

    for z in range(sz):
        wz = z + 0.5
        for y in range(sy):
            wy = (y + 0.5) - cy
            for x in range(sx):
                wx = (x + 0.5) - cx
                best_d2 = 1e9
                best_info = None
                for (t, bx, bz, tx, tz, inx, inz, r_xz, r_y) in spine:
                    dx = wx - bx
                    dz = wz - bz
                    in_dot = dx * inx + dz * inz
                    r_eff = r_xz
                    # Gentle organic hilum indentation on upper-right inner belly
                    if in_dot > 0.0:
                        hilum = math.exp(-((t - 0.46) / 0.22) ** 2)
                        r_eff -= 1.85 * hilum * clamp(in_dot / max(1.0, r_xz), 0.0, 1.0)
                    d2 = (dx * dx + dz * dz) / (r_eff * r_eff) + (wy * wy) / (r_y * r_y)
                    if d2 < best_d2:
                        best_d2 = d2
                        best_info = (t, dx, wy, dz, r_eff, r_y)

                if best_d2 > 1.0:
                    continue

                t, dx, dy, dz, r_eff, r_y = best_info
                nx = dx / (r_eff * r_eff)
                ny = dy / (r_y * r_y)
                nz = dz / (r_eff * r_eff)
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

                # Lush vibrant apple-green upper body, rich cool emerald lower-outer belly
                belly = -0.74 * nz + 0.34 * (-nx) - 0.06 * abs(ny)
                tone = 0.70 - 0.56 * max(0.0, belly + 0.16)
                if nz < -0.52:
                    tone -= 0.20 * ((-nz - 0.52) / 0.48)

                # Compact glossy teardrop highlight on upper-left rounded crown (front & back)
                crown_t = math.exp(-((t - 0.09) / 0.17) ** 2)
                spec_front = max(0.0, -0.42 * nx - 0.68 * ny + 0.60 * nz)
                spec_back = max(0.0, -0.42 * nx + 0.68 * ny + 0.60 * nz)
                crown_spec = crown_t * (max(spec_front, spec_back) ** 5.5)

                # Sleek curved specular highlight along the upper inner concave curve
                ridge_t = math.exp(-((t - 0.52) / 0.25) ** 2)
                ridge_dot = max(0.0, 0.50 * nx + 0.86 * nz) * (1.0 - 0.50 * abs(ny))
                ridge_spec = ridge_t * (ridge_dot ** 3.4)

                if crown_spec > 0.64:
                    c = idxs[10]
                elif crown_spec > 0.40:
                    c = idxs[9]
                elif crown_spec > 0.22 or ridge_spec > 0.58:
                    c = idxs[8]
                elif crown_spec > 0.11 or ridge_spec > 0.32:
                    c = idxs[7]
                else:
                    idx = int(clamp(round(tone * 6.0 / 0.70), 0, 6))
                    c = idxs[idx]

                col[z, y, x] = c

    return _finalize(col, pb.colors)


# ---------------------------------------------------------------------------
# 2. Capsule Bottles — golden_cap + str/pwr/end x (+1, +3, +5)
# ---------------------------------------------------------------------------

CAP_RAMPS = {
    "silver": [
        (46, 48, 54),     # 0: deep metallic groove / engraved digit floor
        (92, 96, 102),    # 1: dark shaded metal
        (128, 132, 136),  # 2: mid-dark grey
        (160, 164, 168),  # 3: primary metallic grey body
        (196, 200, 202),  # 4: bright brushed silver lid top / +3 label band
        (220, 224, 222),  # 5: sunlit glossy silver sheen
        (238, 255, 216),  # 6: crisp glossy chamfer highlight
    ],
    "red": [
        (134, 14, 34),    # 0: deep ruby rim / groove
        (184, 28, 58),    # 1: shaded crimson flank
        (222, 32, 58),    # 2: rich crimson
        (255, 28, 16),    # 3: primary vivid scarlet body
        (255, 76, 10),    # 4: bright glossy scarlet-orange
        (255, 138, 22),   # 5: warm fiery specular glow
        (255, 202, 156),  # 6: peak glossy specular streak
    ],
    "blue": [
        (34, 14, 96),     # 0: deep midnight-indigo rim / groove
        (60, 22, 138),    # 1: shaded violet-blue flank
        (48, 34, 182),    # 2: rich royal indigo
        (36, 54, 238),    # 3: primary vivid sapphire blue
        (36, 126, 255),   # 4: bright glossy azure
        (84, 188, 255),   # 5: crisp cyan-blue highlight
        (182, 234, 255),  # 6: peak glossy specular streak
    ],
    "magenta": [
        (114, 28, 120),   # 0: deep plum rim / groove
        (168, 56, 170),   # 1: shaded rich magenta
        (212, 78, 214),   # 2: mid orchid-magenta
        (248, 112, 248),  # 3: primary vibrant magenta
        (255, 168, 252),  # 4: bright glossy lilac-pink
        (255, 206, 248),  # 5: pale pink specular glow
        (255, 236, 250),  # 6: peak glossy pearl-pink specular
    ],
    "gold": [
        (134, 56, 6),     # 0: deep bronze crevice / bottom rim
        (192, 92, 4),     # 1: dark burnished amber-gold
        (234, 126, 0),    # 2: rich shaded orange-gold
        (255, 162, 0),    # 3: warm orange-gold mid-band
        (255, 208, 22),   # 4: primary gleaming gold body
        (255, 232, 34),   # 5: bright polished gold
        (255, 244, 24),   # 6: gleaming sunny yellow-gold lid top
        (252, 255, 146),  # 7: lemon-gold specular chamfer
    ],
}


def _cap_profile(z):
    """Outer radius of the 54-voxel-tall capsule bottle at height z in [0, 53]."""
    if z <= 4:
        return (12.4, 13.9, 14.8, 15.3, 15.5)[z]
    if z <= 31:
        if z in (8, 27):
            return 15.1
        return 15.5
    if z <= 35:
        return (15.0, 14.2, 13.1, 12.1)[z - 32]
    if z <= 39:
        return (11.4, 11.1, 11.1, 11.5)[z - 36]
    if z <= 41:
        return (13.4, 15.0)[z - 40]
    if z <= 49:
        return 15.7
    return (15.5, 14.9, 14.1, 13.2)[z - 50]


def build_capsule(color_key, tier):
    """Build a capsule bottle for `color_key` ('gold', 'red', 'blue', 'magenta') and `tier` (None, 1, 3, 5)."""
    pb = PaletteBuilder()
    is_gold = (color_key == "gold")
    lid_ramp = [pb.idx(c) for c in CAP_RAMPS["gold" if is_gold else "silver"]]
    body_ramp = [pb.idx(c) for c in CAP_RAMPS[color_key]]
    silver_ramp = [pb.idx(c) for c in CAP_RAMPS["silver"]]

    # High-contrast label inks so digits stay razor-sharp at 40 px
    ink_white = pb.idx((252, 255, 248))
    ink_charcoal = pb.idx((34, 36, 44))
    # Bright pearl-silver specifically for +3's wrap-around label band so dark '3' pops
    band_silver_ramp = [pb.idx(c) for c in (
        (134, 138, 144),
        (168, 172, 178),
        (196, 200, 204),
        (216, 220, 224),
        (232, 236, 238),
        (246, 252, 242),
    )]

    sx, sy, sz = 32, 32, 54
    col = np.zeros((sz, sy, sx), dtype=np.uint8)
    cx, cy = sx * 0.5, sy * 0.5
    digit = str(tier) if tier is not None else None

    for z in range(sz):
        r_out = _cap_profile(z)
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                r = math.hypot(dx, dy)
                if r > r_out:
                    continue

                theta = math.atan2(dx, -dy)
                nx = dx / max(1.0, r)
                ny = dy / max(1.0, r)

                # --- 1. LID (z >= 40) ---
                if z >= 40:
                    # Physically engraved digit on top disc (carved 1 voxel deep at z=53,
                    # dark metallic floor at z=52) so counters stay wide open at all angles!
                    if digit is not None and z == 53 and r <= 12.2:
                        du = dx / 8.0
                        dv = dy / 8.0
                        if _digit_sdf(digit, du, dv, half_w=0.165) <= 0.0:
                            continue

                    if digit is not None and z == 52 and r <= 12.2:
                        du = dx / 8.0
                        dv = dy / 8.0
                        if _digit_sdf(digit, du, dv, half_w=0.165) <= 0.0:
                            col[z, y, x] = lid_ramp[0]
                            continue

                    # Chamfered metallic rim (z = 50..53 near outer bevel)
                    on_chamfer = (z >= 50 and r >= r_out - 1.55)
                    if on_chamfer:
                        front_shine = max(0.0, -0.35 * nx - 0.65 * ny)
                        back_shine = max(0.0, 0.35 * nx + 0.65 * ny)
                        rim_lit = max(front_shine, back_shine)
                        if is_gold:
                            c = lid_ramp[7] if (z >= 51 or rim_lit > 0.30) else lid_ramp[6]
                        else:
                            c = lid_ramp[6] if (z >= 51 and rim_lit > 0.12) else lid_ramp[5]
                    elif z >= 52:
                        c = lid_ramp[6] if is_gold else lid_ramp[4]
                    elif z <= 41:
                        c = lid_ramp[2] if is_gold else lid_ramp[1]
                    else:
                        # Cylindrical glossy lid skirt
                        spec = max(
                            math.exp(-((theta + 0.56) / 0.28) ** 2),
                            0.78 * math.exp(-(((theta - (math.pi - 0.56) + math.pi) % math.tau - math.pi) / 0.28) ** 2),
                        )
                        if is_gold:
                            if spec > 0.62:
                                c = lid_ramp[7]
                            elif spec > 0.24:
                                c = lid_ramp[6]
                            elif 1.1 < abs(theta) < 2.2:
                                c = lid_ramp[4]
                            else:
                                c = lid_ramp[5]
                        else:
                            if spec > 0.62:
                                c = lid_ramp[6]
                            elif spec > 0.24:
                                c = lid_ramp[5]
                            elif z <= 43:
                                c = lid_ramp[2]
                            else:
                                c = lid_ramp[3]
                    col[z, y, x] = c
                    continue

                # --- 2. NECK (z = 36..39) ---
                if z >= 36:
                    if is_gold:
                        c = lid_ramp[1] if z in (37, 38) else lid_ramp[2]
                    else:
                        c = silver_ramp[1] if z in (37, 38) else silver_ramp[2]
                    col[z, y, x] = c
                    continue

                # --- 3. BODY (z = 0..35) ---
                in_band = (9 <= z <= 26)
                if is_gold:
                    use_ramp = body_ramp
                    base_lvl = 3 if in_band else 4
                elif tier == 1:
                    use_ramp = body_ramp if in_band else silver_ramp
                    base_lvl = 3
                elif tier == 3:
                    use_ramp = band_silver_ramp if in_band else body_ramp
                    base_lvl = 3
                else:  # tier == 5
                    use_ramp = body_ramp
                    base_lvl = 3

                # Large smooth digit printed flush on front (-y) of the body's label band
                # Centered with balanced vertical margin inside z=9..26, crisp at 40 px
                if digit is not None and 10 <= z <= 25 and dy < 0.0 and r >= r_out - 1.5:
                    arc_u = r_out * theta
                    du = arc_u / 8.8
                    dv = (z - 17.5) / 8.0
                    if abs(du) <= 0.85 and abs(dv) <= 1.05:
                        d_dig = _digit_sdf(digit, du, dv, half_w=0.178)
                        if d_dig <= 0.0:
                            col[z, y, x] = ink_charcoal if tier == 3 else ink_white
                            continue

                # Glossy vertical specular reflection on front-left & back-left
                spec_fl = math.exp(-((theta + 0.72) / 0.28) ** 2)
                spec_bl = math.exp(-(((theta - (math.pi - 0.72) + math.pi) % math.tau - math.pi) / 0.28) ** 2)
                spec = max(spec_fl, 0.82 * spec_bl)
                v_env = clamp(1.0 - abs((z - 18.5) / 17.5) ** 2.6, 0.0, 1.0)
                spec *= v_env

                # Subtle machined label border grooves at z=8 and z=27
                if z in (8, 27):
                    lvl = max(0, base_lvl - 2)
                elif z <= 1:
                    lvl = 0
                elif z <= 3:
                    lvl = max(0, base_lvl - 2)
                elif z >= 33:
                    lvl = max(0, base_lvl - 1)
                else:
                    lvl = base_lvl
                    if spec > 0.66:
                        lvl = len(use_ramp) - 1
                    elif spec > 0.34:
                        lvl = min(len(use_ramp) - 1, base_lvl + 2)
                    elif spec > 0.14:
                        lvl = min(len(use_ramp) - 1, base_lvl + 1)
                    elif 0.95 < theta < 2.15 or -2.25 < theta < -1.35:
                        lvl = max(0, base_lvl - 1)

                col[z, y, x] = use_ramp[clamp(lvl, 0, len(use_ramp) - 1)]

    return _finalize(col, pb.colors)


# ---------------------------------------------------------------------------
# 3. Club Sandwich on a White Plate — open-faced meat + lettuce & onion rings
# ---------------------------------------------------------------------------

def build_club_sand():
    pb = PaletteBuilder()

    # Crisp bright white porcelain plate (6 smooth glossy ceramic shades)
    plate_ramp = [pb.idx(c) for c in (
        (134, 138, 146),  # 0: under-plate & foot shadow
        (168, 174, 180),  # 1: outer bowl & food contact AO
        (216, 220, 222),  # 2: inner well porcelain white
        (238, 242, 240),  # 3: clean bright ceramic white
        (248, 252, 242),  # 4: sunlit white ceramic rim
        (244, 255, 226),  # 5: glossy ceramic specular lip
    )]
    crust_ramp = [pb.idx(c) for c in (
        (114, 50, 12),    # 0: dark toasted bottom/seam
        (146, 80, 28),    # 1: rich golden-brown crust
        (178, 116, 54),   # 2: warm medium crust
        (208, 148, 78),   # 3: sunlit upper crust bevel
    )]
    crumb_ramp = [pb.idx(c) for c in (
        (232, 178, 98),   # 0: toasted crumb border
        (250, 214, 126),  # 1: warm buttered crumb
        (255, 232, 158),  # 2: pale golden crumb
    )]
    meat_ramp = [pb.idx(c) for c in (
        (174, 74, 50),    # 0: under-overlap meat shadow
        (220, 112, 78),   # 1: seared terracotta-rose edge
        (242, 156, 132),  # 2: mid rosy meat
        (255, 196, 178),  # 3: soft pale salmon center
        (255, 222, 208),  # 4: glossy meat sheen
    )]
    lettuce_ramp = [pb.idx(c) for c in (
        (18, 122, 44),    # 0: deep leaf crease shadow
        (28, 160, 58),    # 1: rich dark lettuce
        (34, 196, 66),    # 2: crisp mid lettuce
        (48, 240, 72),    # 3: vibrant bright lettuce
        (134, 255, 126),  # 4: sunlit curly leaf tip
    )]
    onion_ramp = [pb.idx(c) for c in (
        (146, 36, 148),   # 0: deep red-onion outer shade
        (206, 66, 206),   # 1: vibrant purple-magenta ring
        (228, 112, 228),  # 2: bright lilac-magenta mid
        (246, 172, 246),  # 3: soft pale lilac flesh
        (255, 228, 244),  # 4: glossy pale-pink top catchlight
    )]

    sx, sy, sz = 58, 58, 30
    col = np.zeros((sz, sy, sx), dtype=np.uint8)
    cx, cy = sx * 0.5, sy * 0.5
    r_plate = 27.6

    # --- 1. Round white porcelain plate (z = 0..8) ---
    for z in range(10):
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                r = math.hypot(dx, dy)
                if r > r_plate:
                    continue
                if z == 0:
                    if 13.5 <= r <= 17.0:
                        col[z, y, x] = plate_ramp[0]
                    continue
                if z == 1:
                    if r <= 19.0:
                        col[z, y, x] = plate_ramp[0] if r > 16.0 else plate_ramp[1]
                    continue

                if r <= 18.8:
                    z_bot = 1.2
                    z_top = 3.4
                elif r <= 22.4:
                    t = (r - 18.8) / 3.6
                    s = t * t * (3.0 - 2.0 * t)
                    z_bot = 1.2 + 3.2 * s
                    z_top = 3.4 + 3.2 * s
                else:
                    t = (r - 22.4) / (r_plate - 22.4)
                    z_bot = 4.4 + 2.0 * t
                    z_top = 6.6 + 1.6 * t
                    if r > r_plate - 1.2:
                        rim_t = (r - (r_plate - 1.2)) / 1.2
                        pinch = 0.8 * (1.0 - math.sqrt(max(0.0, 1.0 - rim_t * rim_t)))
                        z_bot += pinch
                        z_top -= pinch

                if z_bot <= z + 0.5 <= z_top:
                    if z + 0.5 < z_bot + 1.1:
                        c = plate_ramp[0] if r < 22.5 else plate_ramp[1]
                    elif r <= 19.2:
                        c = plate_ramp[2]
                    elif r <= 21.8:
                        c = plate_ramp[2] if z < 5 else plate_ramp[3]
                    elif r >= r_plate - 2.6 and z + 0.5 >= z_top - 1.1:
                        ang = math.atan2(dy, dx)
                        gleam = max(0.0, -math.sin(ang)) * 0.6 + 0.4
                        c = plate_ramp[5] if gleam > 0.58 else plate_ramp[4]
                    else:
                        c = plate_ramp[4] if z + 0.5 >= z_top - 1.1 else plate_ramp[3]
                    col[z, y, x] = c

    # Diagonal frame for the twin sandwich halves filling the plate well.
    ang_s = math.radians(-37.0)
    ca, sa = math.cos(ang_s), math.sin(ang_s)

    def to_uv(dx, dy):
        return dx * ca - dy * sa, dx * sa + dy * ca

    # --- 2. Two generous artisan toasted bread slices (z = 3.4..12.4) ---
    slices = [
        # (u_center, v_center, half_u, half_v, z_base, z_top)
        (-8.4, -2.0, 8.2, 16.0, 3.4, 12.2),  # left meat-side bread
        (8.0, 2.2, 8.0, 15.6, 3.4, 12.0),    # right lettuce-side bread
    ]

    for y in range(sy):
        dy = (y + 0.5) - cy
        for x in range(sx):
            dx = (x + 0.5) - cx
            u, v = to_uv(dx, dy)
            for (uc, vc, hu, hv, zb, zt) in slices:
                du = u - uc
                dv = v - vc
                d_norm = (abs(du) / hu) ** 3.2 + (abs(dv) / hv) ** 3.2
                if d_norm > 1.0:
                    continue
                d_edge = 1.0 - d_norm ** (1.0 / 3.2)
                wob = 0.28 * math.sin(v * 0.42 + uc)
                z_lo = zb + (1.2 if d_edge < 0.14 else 0.0)
                z_hi = zt + wob - (1.0 if d_edge < 0.12 else 0.0)
                for z in range(int(math.floor(z_lo)), int(math.ceil(z_hi)) + 1):
                    if not (0 <= z < sz):
                        continue
                    wz = z + 0.5
                    if wz < z_lo or wz > z_hi:
                        continue
                    if wz >= z_hi - 1.9 and d_edge > 0.14:
                        if d_edge < 0.28:
                            c = crumb_ramp[0]
                        elif d_edge < 0.55:
                            c = crumb_ramp[1]
                        else:
                            c = crumb_ramp[2]
                    else:
                        if wz < z_lo + 1.6:
                            c = crust_ramp[0]
                        elif wz < z_lo + 4.4:
                            c = crust_ramp[1]
                        elif wz < z_hi - 1.6:
                            c = crust_ramp[2]
                        else:
                            c = crust_ramp[3]
                    col[z, y, x] = c

    # Contact AO on plate under bread
    for y in range(sy):
        dy = (y + 0.5) - cy
        for x in range(sx):
            dx = (x + 0.5) - cx
            u, v = to_uv(dx, dy)
            for (uc, vc, hu, hv, _, _) in slices:
                d_norm = (abs(u - uc) / (hu + 1.4)) ** 3.2 + (abs(v - vc) / (hv + 1.4)) ** 3.2
                if d_norm <= 1.0 and col[3, y, x] == plate_ramp[2]:
                    col[3, y, x] = plate_ramp[1]

    # --- 3. Left half: three plump shingled ham/roast slices (z = 11..19) ---
    # Sized so the warm golden toasted bread crumb peeks neatly around the meat edges
    meats = [
        (-9.0, 5.6, 6.8, 6.3, 12.6, -0.15),
        (-8.2, -1.2, 6.8, 6.3, 14.0, -0.16),
        (-7.2, -7.8, 6.6, 6.1, 15.4, -0.15),
    ]
    for (mu, mv, ru, rv, mz0, tilt_v) in meats:
        for z in range(11, 22):
            wz = z + 0.5
            for y in range(sy):
                dy = (y + 0.5) - cy
                for x in range(sx):
                    dx = (x + 0.5) - cx
                    u, v = to_uv(dx, dy)
                    du = (u - mu) / ru
                    dv = (v - mv) / rv
                    r2 = du * du + dv * dv
                    if r2 > 1.0:
                        continue
                    r_m = math.sqrt(r2)
                    z_mid = mz0 + (v - mv) * tilt_v
                    half_t = 1.95 * math.sqrt(max(0.05, 1.0 - 0.62 * r2))
                    if abs(wz - z_mid) > half_t:
                        continue
                    if wz < z_mid - half_t + 0.9:
                        c = meat_ramp[0]
                    elif r_m > 0.72:
                        c = meat_ramp[1]
                    elif r_m > 0.54:
                        c = meat_ramp[2]
                    elif wz > z_mid + half_t - 0.95 and du < 0.25 and r_m < 0.48:
                        c = meat_ramp[4]
                    else:
                        c = meat_ramp[3]
                    col[z, y, x] = c

    # --- 4. Right half: voluminous ruffled green lettuce leaves (z = 11..20) ---
    lu0, lv0 = 8.0, 2.2
    for z in range(11, 22):
        wz = z + 0.5
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                u, v = to_uv(dx, dy)
                du = u - lu0
                dv = v - lv0
                ang = math.atan2(dv, du)
                ru_eff = 9.0 + 1.35 * math.sin(ang * 5.0 + 0.6) + 0.65 * math.cos(ang * 9.0)
                rv_eff = 16.0 + 1.35 * math.cos(ang * 4.0 - 0.3) + 0.75 * math.sin(ang * 7.0)
                r_norm = math.hypot(du / ru_eff, dv / rv_eff)
                if r_norm > 1.0:
                    continue
                curl = 1.85 * math.sin(ang * 6.0 + r_norm * 3.5) * (r_norm ** 1.25)
                mound = 5.4 * math.sqrt(max(0.0, 1.0 - 0.70 * r_norm * r_norm))
                z_lo = 11.4 + 0.55 * curl
                z_hi = 12.8 + mound + 1.05 * curl
                if z_lo <= wz <= z_hi:
                    top_frac = clamp((wz - z_lo) / max(1.0, z_hi - z_lo), 0.0, 1.0)
                    if wz < z_lo + 1.1:
                        c = lettuce_ramp[0]
                    elif top_frac > 0.76 and (curl > 0.40 or r_norm > 0.76):
                        c = lettuce_ramp[4]
                    elif top_frac > 0.55 or curl > 0.25:
                        c = lettuce_ramp[3]
                    elif top_frac > 0.26:
                        c = lettuce_ramp[2]
                    else:
                        c = lettuce_ramp[1]
                    col[z, y, x] = c

    # --- 5. Right half: three bold overlapping red-onion rings (z = 18..26) ---
    rings = [
        (6.2, 6.6, 6.1, 2.9, 19.2, -0.10, 0.08),
        (10.2, 1.8, 6.2, 3.0, 20.5, 0.13, -0.07),
        (6.6, -3.4, 6.1, 2.9, 21.8, -0.07, -0.13),
    ]
    for (ou, ov, ro, ri, oz, tu, tv) in rings:
        rmid = 0.5 * (ro + ri)
        tube_r = 0.5 * (ro - ri)
        for z in range(16, sz):
            wz = z + 0.5
            for y in range(sy):
                dy = (y + 0.5) - cy
                for x in range(sx):
                    dx = (x + 0.5) - cx
                    u, v = to_uv(dx, dy)
                    du = u - ou
                    dv = v - ov
                    r = math.hypot(du, dv)
                    if r < ri - 0.6 or r > ro + 0.6:
                        continue
                    z_plane = oz + du * tu + dv * tv
                    dr = abs(r - rmid) / tube_r
                    dz = abs(wz - z_plane) / 2.0
                    if dr ** 2.6 + dz ** 2.6 > 1.0:
                        continue
                    if wz > z_plane + 0.75:
                        c = onion_ramp[4] if r < rmid + 0.5 else onion_ramp[3]
                    elif wz < z_plane - 0.9:
                        c = onion_ramp[0]
                    elif r >= ro - 1.0:
                        c = onion_ramp[1] if wz > z_plane - 0.25 else onion_ramp[0]
                    elif r <= ri + 0.9:
                        c = onion_ramp[2]
                    else:
                        c = onion_ramp[3]
                    col[z, y, x] = c

    return _finalize(col, pb.colors)


def build_cookie():
    pb = PaletteBuilder()

    dough_ramp = [pb.idx(c) for c in (
        (114, 52, 14),    # 0: deep toasted bottom rim / chip crater
        (138, 76, 28),    # 1: rich dark-brown baked edge
        (164, 102, 44),   # 2: shaded warm biscuit dough
        (184, 124, 58),   # 3: primary golden-brown cookie dough
        (206, 148, 74),   # 4: warm sunlit baked dome
        (224, 174, 88),   # 5: crispy golden toasted edge highlight
        (238, 198, 114),  # 6: pale buttery baked highlight
    )]
    # Rich dark semi-sweet chocolate chips (5 shades)
    chip_ramp = [pb.idx(c) for c in (
        (38, 22, 16),     # 0: deepest dark cocoa base
        (54, 34, 24),     # 1: dark chocolate chip body
        (74, 50, 36),     # 2: mid satin cocoa
        (100, 70, 52),    # 3: warm chocolate highlight
        (132, 96, 74),    # 4: subtle glossy tip glint
    )]

    # Tilted 28 deg toward viewer (-y): shows cozy oval at pitch 15 AND full face at pitch 40
    tilt = math.radians(28.0)
    ct, st = math.cos(tilt), math.sin(tilt)
    r_base = 26.2

    # 11 organically varied chocolate chunks (different sizes, natural hand-dropped layout)
    # (lx, ly, radius, protrusion)
    chips = [
        (-13.8, 8.2, 4.1, 3.0),    # upper-left chunky chip
        (-1.2, 12.2, 3.4, 2.5),    # upper-center chip
        (10.5, 10.6, 3.8, 2.7),    # upper-right chunky chip
        (-17.8, -3.5, 3.6, 2.6),   # mid-left bold chip
        (-6.2, 0.2, 3.2, 2.4),     # center-left morsel
        (5.4, 2.6, 4.0, 2.9),      # center-right chunky chip
        (16.2, 0.8, 3.4, 2.5),     # far-right chip
        (-10.2, -12.4, 3.5, 2.5),  # lower-left chip
        (0.6, -9.8, 4.1, 3.0),     # lower-center prominent chip
        (12.2, -9.2, 3.3, 2.4),    # lower-right chip
        (18.0, -7.8, 2.5, 1.9),    # small crisp edge nib
    ]
    back_chips = [
        (-9.5, 4.5, 3.0),
        (8.8, -5.2, 3.2),
        (-1.5, -11.5, 2.7),
    ]

    sx, sy, sz = 58, 56, 46
    col = np.zeros((sz, sy, sx), dtype=np.uint8)
    cx, cy, cz = sx * 0.5, sy * 0.5, sz * 0.5

    for z in range(sz):
        wz = (z + 0.5) - cz
        for y in range(sy):
            wy = (y + 0.5) - cy
            ly = wy * ct + wz * st
            lz = -wy * st + wz * ct
            if lz < -7.5 or lz > 14.5:
                continue
            for x in range(sx):
                lx = (x + 0.5) - cx
                ang = math.atan2(ly, lx)
                r_edge = (
                    r_base
                    + 0.85 * math.sin(3.0 * ang + 0.5)
                    + 0.60 * math.cos(5.0 * ang - 0.9)
                    + 0.35 * math.sin(7.0 * ang + 1.4)
                )
                r = math.hypot(lx, ly)
                if r > r_edge + 0.5:
                    continue
                rn = r / r_edge

                # Plump bakery-style cookie profile (thick rounded golden edge, soft dome)
                lump = (
                    0.65 * math.sin(lx * 0.21 + 0.4) * math.cos(ly * 0.20 - 0.3)
                    + 0.40 * math.cos((lx + ly) * 0.18)
                )
                edge_round = math.sqrt(max(0.0, 1.0 - max(0.0, (rn - 0.78) / 0.22) ** 2))
                z_bot = -3.8 * (0.48 + 0.52 * edge_round)
                z_top = (8.0 * math.sqrt(max(0.0, 1.0 - 0.58 * rn * rn)) + lump) * (
                    0.36 + 0.64 * edge_round
                )

                # Embedded protruding chocolate chunks
                hit_chip = False
                near_crater = 0.0
                for (chx, chy, chr_, chp) in chips:
                    cd = math.hypot(lx - chx, ly - chy)
                    if cd <= chr_ + 2.0:
                        if cd > chr_ * 0.85:
                            near_crater = max(near_crater, 1.0 - (cd - chr_ * 0.85) / 2.2)
                        if cd <= chr_:
                            c_t = cd / chr_
                            c_dome = chp * (1.0 - c_t * c_t) ** 0.70
                            c_z0 = z_top - 1.8
                            c_z1 = z_top + c_dome
                            if c_z0 <= lz <= c_z1:
                                hit_chip = True
                                h_frac = clamp((lz - c_z0) / max(0.8, c_z1 - c_z0), 0.0, 1.0)
                                gx = (lx - chx) / chr_
                                gy = (ly - chy) / chr_
                                shine = h_frac * 0.75 - 0.18 * gx + 0.16 * gy
                                if shine > 0.76 and c_t < 0.48:
                                    c = chip_ramp[4]
                                elif shine > 0.54:
                                    c = chip_ramp[3]
                                elif shine > 0.32:
                                    c = chip_ramp[2]
                                elif shine > 0.14:
                                    c = chip_ramp[1]
                                else:
                                    c = chip_ramp[0]
                                col[z, y, x] = c
                                break
                if hit_chip:
                    continue

                if lz < z_bot or lz > z_top:
                    continue

                # Flat toasted bottom with peeking dark chips
                if lz < z_bot + 1.4:
                    hit_back = False
                    for (bx, by, br) in back_chips:
                        if math.hypot(lx - bx, ly - by) <= br:
                            col[z, y, x] = chip_ramp[1]
                            hit_back = True
                            break
                    if hit_back:
                        continue

                # Smooth continuous baked dough shading (zero hard seams!)
                pore = (h3(int(lx + 40) // 2, int(ly + 40) // 2, int(lz + 10) // 2, 21) - 0.5) * 0.15
                if lz < z_bot + 1.35:
                    if rn > 0.84:
                        c = dough_ramp[0]
                    elif rn > 0.62:
                        c = dough_ramp[1]
                    else:
                        c = dough_ramp[2] if pore < 0.0 else dough_ramp[3]
                elif near_crater > 0.35 and lz > z_top - 2.0:
                    c = dough_ramp[1] if near_crater > 0.68 else dough_ramp[2]
                else:
                    # Smooth golden dome with warm crispy edge highlight all around the beveled rim
                    rim_band = math.exp(-((rn - 0.87) / 0.085) ** 2)
                    # Slightly brighter crispy golden edge on the upper/bevel shoulder, darker very bottom
                    val = 3.25 + 0.55 * (1.0 - rn) + 0.45 * lump + pore * 2.0
                    if lz > -0.6:
                        val += 1.25 * rim_band * (0.65 + 0.35 * clamp(-ly / r_base, -1.0, 1.0))
                    else:
                        val -= 1.8 * clamp((rn - 0.78) / 0.22, 0.0, 1.0)
                    if rn > 0.955 and lz < 0.8:
                        val = min(val, 1.2)
                    c = dough_ramp[int(clamp(round(val), 0, 6))]
                col[z, y, x] = c

    return _finalize(col, pb.colors)


# ---------------------------------------------------------------------------
# 5. Dragon Balls 1..7 — luminous orange crystal spheres with floating stars
# ---------------------------------------------------------------------------

DRAGON_BALL_STARS = {
    1: [(0.00, 0.00)],
    2: [(-0.34, 0.25), (0.34, -0.25)],
    3: [(-0.35, 0.24), (0.35, 0.24), (0.00, -0.40)],
    4: [(-0.22, 0.32), (0.36, 0.32), (-0.36, -0.34), (0.22, -0.34)],
    5: [(-0.40, 0.36), (0.40, 0.36), (-0.40, -0.15), (0.40, -0.15), (0.00, -0.48)],
    6: [(0.00, 0.00), (-0.40, 0.44), (0.40, 0.44), (-0.54, -0.22), (0.54, -0.22), (0.00, -0.56)],
    7: [
        (0.00, 0.00),
        (-0.30, 0.46), (0.30, 0.46),
        (-0.56, -0.04), (0.56, -0.04),
        (-0.30, -0.48), (0.30, -0.48),
    ],
}

STAR_RADII = {
    1: 0.238,
    2: 0.205,
    3: 0.200,
    4: 0.190,
    5: 0.180,
    6: 0.168,
    7: 0.164,
}


def _star_tangent_frame(elev_deg, side):
    el = math.radians(elev_deg)
    ce, se = math.cos(el), math.sin(el)
    if side < 0:
        fwd = (0.0, -ce, se)
        right = (1.0, 0.0, 0.0)
        up = (0.0, se, ce)
    else:
        fwd = (0.0, ce, se)
        right = (-1.0, 0.0, 0.0)
        up = (0.0, -se, ce)
    return right, up, fwd


def _unit_vec(x, y, z):
    n = math.sqrt(x * x + y * y + z * z) or 1.0
    return (x / n, y / n, z / n)


def build_dragon_ball(num_stars):
    # Silky 14-step rich amber-orange glass gradient (warm tangerine top, deep amber belly)
    glass_stops = [
        (232, 76, 0),     # deepest glowing amber bottom
        (255, 106, 0),    # rich dragon-ball deep orange
        (255, 132, 0),    # warm luminous orange
        (255, 158, 4),    # glowing tangerine-gold
        (255, 184, 18),   # sunlit warm orange-gold top
    ]
    n_glass = 14
    glass_base = [_sample_gradient(glass_stops, i / (n_glass - 1)) for i in range(n_glass)]

    # Glossy upper-left crystal highlight stops
    spec_stops = [
        (255, 224, 98),   # 0: soft golden halo
        (255, 238, 152),  # 1: pale yellow glass sheen
        (255, 248, 202),  # 2: creamy bright glare
        (255, 255, 238),  # 3: crisp glassy white-cream peak
    ]

    # Rich ruby-vermilion embedded stars (clearly red even under glossy highlight!)
    star_levels = [
        (216, 16, 0),     # 0: deep crimson star core
        (244, 34, 0),     # 1: rich vivid star red
        (255, 58, 0),     # 2: bright vermilion star tip
        (255, 92, 0),     # 3: narrow translucent subsurface halo
    ]

    pb = PaletteBuilder()
    glass_grid = []
    for gc in glass_base:
        row = []
        for si in range(5):
            if si == 0:
                c = gc
            else:
                sc = spec_stops[si - 1]
                blend = (0.0, 0.34, 0.60, 0.84, 0.96)[si]
                c = _lerp_rgb(gc, sc, blend)
            row.append(pb.idx(c))
        glass_grid.append(row)

    star_grid = []
    for stc in star_levels:
        row = []
        for si in range(5):
            if si == 0:
                c = stc
            else:
                # Subtle glassy glare passes OVER the star while keeping it unmistakably red
                sc = spec_stops[si - 1]
                blend = (0.0, 0.10, 0.19, 0.28, 0.36)[si]
                c = _lerp_rgb(stc, sc, blend)
            row.append(pb.idx(c))
        star_grid.append(row)

    # Center constellations at +24 deg elevation (balanced for both pitch 15 and 40)
    # and 0.76 spread so stars fill the crystal sphere harmoniously like the icons
    elev_deg = 24.0
    front_basis = _star_tangent_frame(elev_deg, -1)
    back_basis = _star_tangent_frame(elev_deg, +1)
    star_coords = DRAGON_BALL_STARS[num_stars]
    star_r = STAR_RADII[num_stars]

    star_defs = []
    for basis in (front_basis, back_basis):
        rx, ry, rz = basis[0]
        ux, uy, uz = basis[1]
        fx, fy, fz = basis[2]
        for (su, sv) in star_coords:
            pu = su * 0.76
            pv = sv * 0.76
            pw = math.sqrt(max(0.20, 1.0 - pu * pu - pv * pv))
            dir_v = _unit_vec(
                pu * rx + pv * ux + pw * fx,
                pu * ry + pv * uy + pw * fy,
                pu * rz + pv * uz + pw * fz,
            )
            dot_r = rx * dir_v[0] + ry * dir_v[1] + rz * dir_v[2]
            tr = _unit_vec(rx - dot_r * dir_v[0], ry - dot_r * dir_v[1], rz - dot_r * dir_v[2])
            dot_u = ux * dir_v[0] + uy * dir_v[1] + uz * dir_v[2]
            tu = _unit_vec(ux - dot_u * dir_v[0], uy - dot_u * dir_v[1], uz - dot_u * dir_v[2])
            star_defs.append((dir_v, tr, tu))

    # Glossy upper-left specular highlight on front & 180-deg symmetric back
    hl_front = _unit_vec(-0.44, -0.64, 0.63)
    hl_back = _unit_vec(0.44, 0.64, 0.63)
    # Soft right-flank translucent bounce reflection
    bounce_front = _unit_vec(0.76, -0.58, 0.24)
    bounce_back = _unit_vec(-0.76, 0.58, 0.24)

    sx = sy = sz = 54
    col = np.zeros((sz, sy, sx), dtype=np.uint8)
    cx = cy = cz = 27.0
    rad = 26.6

    for z in range(sz):
        dz = (z + 0.5) - cz
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                d2 = dx * dx + dy * dy + dz * dz
                if d2 > rad * rad:
                    continue
                d = math.sqrt(d2)
                if d < rad - 2.2:
                    col[z, y, x] = glass_grid[4][0]
                    continue

                nx, ny, nz = dx / d, dy / d, dz / d

                # Smooth continuous translucent amber-orange vertical glass gradient
                t_g = clamp(0.46 + 0.48 * nz, 0.0, 1.0)
                # Subtle warm lower-front/back caustic shimmer (gentle, no hard ring!)
                caustic = math.exp(-((nz + 0.68) / 0.16) ** 2) * (abs(ny) ** 1.6)
                t_g = clamp(t_g + 0.14 * caustic, 0.0, 1.0)
                gi = int(clamp(round(t_g * (n_glass - 1)), 0, n_glass - 1))

                # Glossy crystal highlights
                hf = max(0.0, nx * hl_front[0] + ny * hl_front[1] + nz * hl_front[2])
                hb = max(0.0, nx * hl_back[0] + ny * hl_back[1] + nz * hl_back[2])
                h_dot = max(hf, hb)

                bf = max(0.0, nx * bounce_front[0] + ny * bounce_front[1] + nz * bounce_front[2])
                bb = max(0.0, nx * bounce_back[0] + ny * bounce_back[1] + nz * bounce_back[2])
                b_dot = max(bf, bb)

                if h_dot > 0.962:
                    si = 4
                elif h_dot > 0.916:
                    si = 3
                elif h_dot > 0.850 or b_dot > 0.954:
                    si = 2
                elif h_dot > 0.775 or b_dot > 0.905:
                    si = 1
                else:
                    si = 0

                # Floating interior red 5-pointed stars
                best_sdf = 1e9
                best_sv = 0.0
                for (dv, tr, tu) in star_defs:
                    dot_s = nx * dv[0] + ny * dv[1] + nz * dv[2]
                    if dot_s < 0.72:
                        continue
                    su = (nx * tr[0] + ny * tr[1] + nz * tr[2]) / dot_s
                    sv = (nx * tu[0] + ny * tu[1] + nz * tu[2]) / dot_s
                    if abs(su) > star_r * 1.4 or abs(sv) > star_r * 1.4:
                        continue
                    sd = _star5_sdf(su, sv, star_r)
                    if sd < best_sdf:
                        best_sdf = sd
                        best_sv = sv

                if best_sdf <= 0.0:
                    depth_t = clamp(-best_sdf / (star_r * 0.45), 0.0, 1.0)
                    if depth_t > 0.52 and best_sv < 0.02:
                        st_idx = 0
                    elif depth_t > 0.22:
                        st_idx = 1
                    else:
                        st_idx = 2
                    col[z, y, x] = star_grid[st_idx][si]
                elif best_sdf <= 0.024:
                    col[z, y, x] = star_grid[3][si]
                else:
                    col[z, y, x] = glass_grid[gi][si]

    return _finalize(col, pb.colors)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    specs = [
        ("senzu_bean.vox", build_senzu_bean),
        ("golden_cap.vox", lambda: build_capsule("gold", None)),
        ("str_cap_1.vox", lambda: build_capsule("red", 1)),
        ("str_cap_3.vox", lambda: build_capsule("red", 3)),
        ("str_cap_5.vox", lambda: build_capsule("red", 5)),
        ("pwr_cap_1.vox", lambda: build_capsule("blue", 1)),
        ("pwr_cap_3.vox", lambda: build_capsule("blue", 3)),
        ("pwr_cap_5.vox", lambda: build_capsule("blue", 5)),
        ("end_cap_1.vox", lambda: build_capsule("magenta", 1)),
        ("end_cap_3.vox", lambda: build_capsule("magenta", 3)),
        ("end_cap_5.vox", lambda: build_capsule("magenta", 5)),
        ("club_sand.vox", build_club_sand),
        ("cookie.vox", build_cookie),
        ("dragon_ball_1.vox", lambda: build_dragon_ball(1)),
        ("dragon_ball_2.vox", lambda: build_dragon_ball(2)),
        ("dragon_ball_3.vox", lambda: build_dragon_ball(3)),
        ("dragon_ball_4.vox", lambda: build_dragon_ball(4)),
        ("dragon_ball_5.vox", lambda: build_dragon_ball(5)),
        ("dragon_ball_6.vox", lambda: build_dragon_ball(6)),
        ("dragon_ball_7.vox", lambda: build_dragon_ball(7)),
    ]
    for name, builder in specs:
        sx, sy, sz, data, pal = builder()
        path = os.path.join(OUT_DIR, name)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(
            f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels, "
            f"{len(pal)} colors ({os.path.getsize(path):,} bytes)"
        )


if __name__ == "__main__":
    main()
