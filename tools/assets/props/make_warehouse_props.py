#!/usr/bin/env python3
"""Generate General Tao warehouse props (area 2/50) in assets/models/props/ and interiors/.

Writes warehouse_urn, jade_roshi_statue (scale 0.5), warehouse_monitor_bench,
and warehouse_brick_pillar (scale 1.0).

Run from the repository root:
  python3 tools/assets/props/make_warehouse_props.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, fill_box, h2, h3, hollow_interior, set_vox, write_vox  # noqa: E402


# Warehouse ceramic urn (46 x 46 x 44 @ scale 0.5, sprite d3e8c061b4026c12).
def build_warehouse_urn():
    sx, sy, sz = 46, 46, 44
    data = bytearray(sx * sy * sz)
    pal = [
        (10, 10, 18),     # 1: deep hollow interior shadow
        (32, 32, 65),     # 2: dark indigo mouth / far-edge shadow
        (65, 65, 65),     # 3: deep slate underside
        (90, 90, 90),     # 4: dark ceramic shadow
        (115, 115, 115),  # 5: shaded stone grey
        (148, 148, 148),  # 6: mid ceramic grey
        (172, 172, 172),  # 7: soft light grey
        (197, 197, 197),  # 8: bright ceramic body
        (222, 222, 222),  # 9: sunlit ceramic
        (255, 255, 246),  # 10: ivory highlight
        (255, 255, 255),  # 11: crisp specular glint
        (46, 46, 86),     # 12: muted indigo inner wall
    ]
    cx, cy = sx * 0.5, sy * 0.5

    def outer_radius(z):
        if z < 5:
            # Flat/tapered foot base
            t = z / 5.0
            return 10.5 + 5.5 * (t ** 0.75)
        if z < 33:
            # Bulbous rounded amphora belly (widest around z=18)
            u = (z - 18.5) / 14.5
            belly = math.sqrt(max(0.0, 1.0 - 0.62 * u * u))
            return 15.2 + 6.5 * belly
        if z < 38:
            # Pinched collar / neck
            t = (z - 33.0) / 5.0
            return 16.5 - 1.2 * math.sin(t * math.pi)
        # Rolled circular rim lip (z 38..43)
        u = (z - 40.5) / 3.0
        return 17.2 + 1.8 * math.sqrt(max(0.0, 1.0 - u * u))

    def inner_radius(z):
        if z < 26:
            return -1.0
        if z < 37:
            t = (z - 26.0) / 11.0
            return 8.0 + 4.8 * t
        if z < 42:
            return 13.0
        return 14.2

    for z in range(sz):
        r_out = outer_radius(z)
        r_in = inner_radius(z)
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                r = math.hypot(dx, dy)
                if r > r_out:
                    continue
                if r_in > 0.0 and r < r_in:
                    # Hollow mouth interior: floor of cavity at z=26
                    if z == 26:
                        c = 1 if (x + y) % 3 == 0 else 2
                        set_vox(data, sx, sy, sz, x, y, z, c)
                    continue

                # Determine whether this voxel is on the inner rim wall or outer surface
                on_inner = r_in > 0.0 and r < r_in + 1.8 and z < 42
                if on_inner:
                    # Inside throat of urn: dark indigo with subtle light on north wall
                    c = 12 if (dy > 2.0 and z > 35) else (2 if z > 31 else 1)
                    set_vox(data, sx, sy, sz, x, y, z, c)
                    continue

                # Outer ceramic shading: smooth elevation + gentle directional tint so the
                # urn looks naturally shaded from every 360-degree camera angle (engine adds
                # real directional sun shading on top).
                nx = dx / max(1.0, r_out)
                ny = dy / max(1.0, r_out)
                r_up = outer_radius(min(sz - 1, z + 1))
                r_dn = outer_radius(max(0, z - 1))
                nz = clamp(-(r_up - r_dn) * 0.45, -0.75, 0.85)
                if z >= 42:
                    nz = 0.92
                elif z <= 1:
                    nz = -0.85
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

                # Subtle ceramic glaze gradient (bright upper shoulder & rim, darker lower belly/neck groove)
                lit = 0.55 * nz - 0.18 * nx - 0.20 * ny
                if z in (36, 37) and r > r_out - 1.5:
                    lit -= 0.30  # under-rim shadow groove
                if z < 8:
                    lit -= (8 - z) * 0.05  # ambient occlusion near floor foot

                # Soft ceramic specular highlight on upper front-left belly & rim
                hx, hy, hz = -0.35, -0.68, 0.64
                spec = max(0.0, nx * hx + ny * hy + nz * hz) ** 8

                if spec > 0.55:
                    c = 11
                elif spec > 0.34 or (z >= 42 and lit > 0.38):
                    c = 10
                elif lit > 0.42:
                    c = 9
                elif lit > 0.22:
                    c = 8
                elif lit > 0.02:
                    c = 7
                elif lit > -0.18:
                    c = 6
                elif lit > -0.38:
                    c = 5
                elif lit > -0.58:
                    c = 4
                else:
                    c = 3

                if z == 0:
                    c = 3
                set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# Jade Master Roshi statue (44 x 30 x 52 @ scale 0.5, sprite 69aba4c53c9e7847).
def build_jade_roshi_statue():
    sx, sy, sz = 44, 30, 52
    data = bytearray(sx * sy * sz)
    pal = [
        (14, 104, 42),    # 1: deep carved jade crevice
        (32, 164, 65),    # 2: rich emerald jade shade
        (76, 192, 94),    # 3: bright emerald midtone
        (123, 213, 123),  # 4: luminous mint-jade
        (205, 238, 172),  # 5: glowing pale-mint specular
        (240, 255, 224),  # 6: crisp jade glint
        (18, 20, 24),     # 7: black sculpted beard / shoe outline
        (65, 65, 65),     # 8: charcoal beard highlight / sole shadow
        (172, 172, 172),  # 9: shaded white shoe
        (222, 222, 222),  # 10: bright white shoe
        (32, 98, 205),    # 11: royal-blue sunglasses side frame
        (32, 164, 205),   # 12: deep sky-blue lens
        (32, 189, 205),   # 13: bright cyan-blue lens
        (123, 238, 230),  # 14: glowing cyan sunglasses glint
        (131, 82, 24),    # 15: dark golden-brown staff wood
        (172, 123, 57),   # 16: mid golden-brown staff wood
        (197, 148, 82),   # 17: lit golden-brown staff wood
        (246, 197, 115),  # 18: bright wood highlight
    ]
    # Center the statue slightly left of grid center so the right-hand staff fits cleanly
    cx, cy = 20.0, 15.0

    def jade_tone(dx, dy, dz, rad, boost=0.0):
        # Smooth spherical/cylindrical jade shading with bright front-center-top glow
        r = max(1.0, rad)
        lit = (-0.28 * dx - 0.68 * dy + 0.52 * dz) / r + boost
        if lit > 0.72:
            return 5
        if lit > 0.34:
            return 4
        if lit > -0.04:
            return 3
        if lit > -0.42:
            return 2
        return 1

    def paint_ellipsoid(ex, ey, ez, rx, ry, rz, shade_fn, overwrite=True):
        x0 = max(0, int(math.floor(ex - rx - 1)))
        x1 = min(sx - 1, int(math.ceil(ex + rx + 1)))
        y0 = max(0, int(math.floor(ey - ry - 1)))
        y1 = min(sy - 1, int(math.ceil(ey + ry + 1)))
        z0 = max(0, int(math.floor(ez - rz - 1)))
        z1 = min(sz - 1, int(math.ceil(ez + rz + 1)))
        for z in range(z0, z1 + 1):
            dz = (z + 0.5 - ez) / rz
            for y in range(y0, y1 + 1):
                dy = (y + 0.5 - ey) / ry
                for x in range(x0, x1 + 1):
                    dx = (x + 0.5 - ex) / rx
                    if dx * dx + dy * dy + dz * dz <= 1.0:
                        if not overwrite and data[(z * sy + y) * sx + x]:
                            continue
                        c = shade_fn(x + 0.5 - ex, y + 0.5 - ey, z + 0.5 - ez)
                        if c:
                            set_vox(data, sx, sy, sz, x, y, z, c)

    # 1. White shoes / base feet (z 0..5) with dark rim/outline matching 2D sprite
    for side in (-1.0, 1.0):
        fx = cx + side * 5.0
        for z in range(0, 6):
            for y in range(7, 23):
                for x in range(int(fx - 5), int(fx + 6)):
                    dx = (x + 0.5 - fx) / 4.4
                    dy = (y + 0.5 - (cy - 1.2)) / 6.2
                    dz = (z + 0.5 - 2.4) / 3.2
                    if dx * dx + dy * dy + dz * dz <= 1.0:
                        if z == 0 or abs(dx) > 0.80 or dy > 0.72:
                            c = 7
                        elif z == 1 or dy < -0.68:
                            c = 8 if z == 1 else 9
                        else:
                            c = 10 if (y < cy - 1.0 and z >= 2) else 9
                        set_vox(data, sx, sy, sz, x, y, z, c)

    # 2. Stocky jade robed legs (z 5..14)
    for side in (-1.0, 1.0):
        lx = cx + side * 4.5
        paint_ellipsoid(
            lx, cy, 9.2, 4.6, 5.2, 5.2,
            lambda dx, dy, dz: jade_tone(dx, dy, dz, 5.0, boost=0.12),
        )

    # 3. Pudgy jade robed torso / belly (z 11..30)
    paint_ellipsoid(
        cx, cy, 20.0, 10.6, 8.2, 9.8,
        lambda dx, dy, dz: jade_tone(dx, dy, dz, 10.0, boost=0.10),
    )
    # Subtle carved jade waist sash / button dots across belly (z 16..18)
    for z in range(16, 19):
        for x in range(int(cx - 8), int(cx + 9)):
            for y in range(4, 14):
                idx = (z * sy + y) * sx + x
                if data[idx] and (y == 4 or not data[(z * sy + (y - 1)) * sx + x]):
                    if z == 17 and (x - int(cx)) in (-5, -4, -3, -1, 1, 3, 4, 5):
                        data[idx] = 2

    # 4. Rounded jade turtle-hermit back shell silhouette (north side, y > cy)
    paint_ellipsoid(
        cx, cy + 5.2, 20.5, 8.6, 5.5, 8.8,
        lambda dx, dy, dz: jade_tone(dx, dy - 2.0, dz, 8.5, boost=-0.05),
        overwrite=False,
    )

    # 5. Arms out to sides: viewer's left hand on hip, viewer's right arm reaching to staff
    paint_ellipsoid(
        cx - 10.2, cy - 0.5, 20.8, 4.4, 4.6, 5.4,
        lambda dx, dy, dz: jade_tone(dx, dy, dz, 4.8, boost=0.16),
    )
    paint_ellipsoid(
        cx + 10.6, cy - 1.2, 21.8, 4.8, 4.6, 5.2,
        lambda dx, dy, dz: jade_tone(dx, dy, dz, 4.8, boost=0.16),
    )

    # 6. Bold sculpted black/charcoal beard & collar under chin (z 27..35)
    paint_ellipsoid(
        cx, cy - 2.2, 31.0, 7.6, 6.2, 4.0,
        lambda dx, dy, dz: 8 if (dy < -3.5 and dz > -0.5 and abs(dx) < 4.5) else 7,
    )

    # 7. Head (z 33..48)
    paint_ellipsoid(
        cx, cy, 40.5, 7.4, 6.8, 7.4,
        lambda dx, dy, dz: jade_tone(dx, dy, dz, 7.2, boost=0.14),
    )

    # Wide flared green sun hat brim (z 36..41) and peaked crown (z 41..51).
    for z in range(36, 42):
        # Slight upward curve at brim center, wide flared wings left & right
        t = (z - 36.0) / 5.0
        rx_brim = 14.5 - 3.0 * abs(t - 0.45)
        ry_brim = 8.4 - 1.2 * abs(t - 0.45)
        for y in range(sy):
            dy = (y + 0.5 - cy) / ry_brim
            for x in range(sx):
                dx = (x + 0.5 - cx) / rx_brim
                # Leave front center face open for the sunglasses (dy < -0.25 and abs(dx) < 0.42)
                if dy < -0.22 and abs(dx) < 0.42 and z >= 38:
                    continue
                if dx * dx + dy * dy <= 1.0:
                    c = jade_tone(x + 0.5 - cx, y + 0.5 - cy, (z - 38.0) * 2.5, 11.0, boost=0.12)
                    if z == 36:
                        c = min(c, 2)
                    set_vox(data, sx, sy, sz, x, y, z, c)

    # Peaked/pointed green hat crown rising above sunglasses (z 42..51)
    for z in range(42, sz):
        t = (z - 42.0) / float(sz - 42)
        rcx = 6.6 * (1.0 - 0.85 * (t ** 1.1))
        rcy = 6.0 * (1.0 - 0.85 * (t ** 1.1))
        if rcx < 0.8:
            continue
        for y in range(sy):
            dy = (y + 0.5 - cy) / max(0.5, rcy)
            for x in range(sx):
                dx = (x + 0.5 - cx) / max(0.5, rcx)
                if dx * dx + dy * dy <= 1.0:
                    c = jade_tone(x + 0.5 - cx, y + 0.5 - cy, (z - 40.0) * 1.2, 6.5, boost=0.18)
                    if dx > 0.25 and t > 0.45:
                        c = max(1, c - 1)
                    set_vox(data, sx, sy, sz, x, y, z, c)

    # 9. Bright sky-blue / royal-blue sunglasses across upper face (z 40..45, front face)
    for z in range(40, 46):
        for x in range(int(cx - 7), int(cx + 8)):
            dx = x + 0.5 - cx
            if abs(dx) > 6.6:
                continue
            # Wrap cleanly around front curve of head
            fy = int(round(cy - math.sqrt(max(0.0, 7.6 * 7.6 - dx * dx)) - 0.8))
            for y in range(max(0, fy), min(sy, fy + 3)):
                if abs(dx) >= 4.4:
                    c = 11  # royal-blue temple/frame sides
                elif abs(dx) <= 1.3 and z in (42, 43, 44):
                    c = 14  # glowing cyan bridge/lens glint
                elif z >= 43:
                    c = 13
                else:
                    c = 12
                set_vox(data, sx, sy, sz, x, y, z, c)

    # 10. Warm golden-brown wooden walking staff held upright in left hand (viewer's right, +x)
    st_x, st_y = int(cx + 15), int(cy - 2)
    for z in range(5, 38):
        # Slight organic hand-carved taper
        rad = 1.75 if z < 28 else 1.95
        for dy_i in range(-2, 3):
            for dx_i in range(-2, 3):
                if math.hypot(dx_i, dy_i) <= rad:
                    c = 18 if (dx_i < 0 and dy_i <= 0 and z % 5 == 0) else (
                        17 if (dx_i <= 0 and dy_i <= 0) else (16 if dx_i <= 0 else 15)
                    )
                    set_vox(data, sx, sy, sz, st_x + dx_i, st_y + dy_i, z, c)
    # Cross-knob / crooked grip near upper staff (z 29..32)
    for z in range(29, 33):
        for dx_i in range(-3, 5):
            for dy_i in range(-1, 2):
                c = 18 if (z == 32 and dx_i <= 1) else (17 if dy_i <= 0 else 16)
                set_vox(data, sx, sy, sz, st_x + dx_i, st_y + dy_i, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# Security monitor workstation bench (56 x 16 x 34 @ scale 1.0, area 2/50).
def build_warehouse_monitor_bench():
    sx, sy, sz = 56, 16, 34
    data = bytearray(sx * sy * sz)
    pal = [
        (24, 24, 26),     # 1: deepest cabinet shadow / vent / dark glass
        (41, 41, 43),     # 2: dark metal underside / bezel inner shadow
        (62, 62, 64),     # 3: dark grey metal kick-panel / CRT screen dark
        (86, 86, 88),     # 4: medium-dark steel front panel
        (118, 118, 120),  # 5: main steel counter top
        (148, 148, 152),  # 6: brushed silver side rail / CRT grey
        (181, 181, 184),  # 7: crisp silver front lip / desk screen glow
        (238, 242, 246),  # 8: bright white CRT glass reflection
        (64, 36, 18),     # 9: darkest walnut wood shadow
        (94, 55, 31),     # 10: dark chestnut wood side/recess
        (133, 79, 39),    # 11: main brown wood cabinet front
        (164, 92, 36),    # 12: warm chestnut wood cabinet top
        (193, 143, 114),  # 13: beveled cream-tan inner monitor bezel
        (255, 24, 16),    # 14: glowing crimson LED indicator
        (156, 18, 14),    # 15: deep red LED border
    ]

    # 1. Steel counter / desk body (x 2..53, y 0..15, z 0..13)
    #    Recessed lower front kick-panel (y 2..15, z 0..10)
    fill_box(data, sx, sy, sz, 2, 53, 2, 15, 0, 10, 4)
    # Dark underside plinth shadow (z 0..1)
    fill_box(data, sx, sy, sz, 2, 53, 2, 15, 0, 1, 2)
    # Subtle recessed kick panel face shading (y=2, z 2..9)
    fill_box(data, sx, sy, sz, 3, 52, 2, 2, 2, 9, 4)
    fill_box(data, sx, sy, sz, 3, 52, 2, 2, 10, 10, 3)

    # Counter top slab (z 11..13) with stepped front edge.
    # Side wings (x 2..8, x 47..53) extend to y=0; center bay (x 9..46) to y=1
    fill_box(data, sx, sy, sz, 2, 53, 1, 15, 11, 13, 5)
    fill_box(data, sx, sy, sz, 2, 8, 0, 0, 11, 13, 5)
    fill_box(data, sx, sy, sz, 47, 53, 0, 0, 11, 13, 5)

    # Bright silver front bevel lip along the stepped desk edge (z=12..13)
    fill_box(data, sx, sy, sz, 2, 8, 0, 0, 12, 12, 7)
    fill_box(data, sx, sy, sz, 9, 46, 1, 1, 12, 12, 7)
    fill_box(data, sx, sy, sz, 47, 53, 0, 0, 12, 12, 7)
    # Under-lip shadow (z=11)
    fill_box(data, sx, sy, sz, 2, 8, 0, 0, 11, 11, 3)
    fill_box(data, sx, sy, sz, 9, 46, 1, 1, 11, 11, 3)
    fill_box(data, sx, sy, sz, 47, 53, 0, 0, 11, 11, 3)

    # Subtle bright monitor screen reflections cast onto the steel desktop (z=13, y=3..5)
    fill_box(data, sx, sy, sz, 13, 18, 4, 5, 13, 13, 7)
    fill_box(data, sx, sy, sz, 14, 17, 3, 3, 13, 13, 6)
    fill_box(data, sx, sy, sz, 29, 42, 4, 5, 13, 13, 7)
    fill_box(data, sx, sy, sz, 31, 40, 3, 3, 13, 13, 6)

    # 2. Vertical silver/steel end-frame rails on left (x 0..2) and right (x 53..55)
    for rx0, rx1, light_x in ((0, 1, 1), (54, 55, 54)):
        # Front upright post rising to z=26
        fill_box(data, sx, sy, sz, rx0, rx1, 0, 1, 0, 26, 4)
        fill_box(data, sx, sy, sz, light_x, light_x, 0, 0, 1, 26, 6)
        # Rear upright post rising to z=26
        fill_box(data, sx, sy, sz, rx0, rx1, 14, 15, 0, 26, 3)
        # Lower & upper side rails connecting front and back posts
        fill_box(data, sx, sy, sz, rx0, rx1, 1, 14, 12, 14, 4)
        fill_box(data, sx, sy, sz, rx0, rx1, 1, 14, 0, 1, 2)
        fill_box(data, sx, sy, sz, rx0, rx1, 1, 14, 25, 26, 5)
        set_vox(data, sx, sy, sz, light_x, 0, 26, 7)

    # 3. Left double-stacked wooden CRT security rack (x 9..22, y 6..15, z 14..32)
    #    Two 9-px-tall stacked wooden monitor units: lower z=14..22, upper z=23..31, top cap z=32
    fill_box(data, sx, sy, sz, 9, 22, 6, 15, 14, 32, 11)
    # Warm chestnut top surface + beveled tan front-top brow
    fill_box(data, sx, sy, sz, 9, 22, 7, 15, 32, 32, 12)
    fill_box(data, sx, sy, sz, 9, 22, 6, 6, 31, 32, 13)
    # Shaded left/right wood sides and seam line between stacked units (z=22)
    fill_box(data, sx, sy, sz, 9, 9, 7, 15, 14, 31, 10)
    fill_box(data, sx, sy, sz, 22, 22, 7, 15, 14, 31, 10)
    fill_box(data, sx, sy, sz, 9, 22, 6, 15, 22, 22, 9)
    # Bright vertical front-left bevel edge
    fill_box(data, sx, sy, sz, 9, 9, 6, 6, 15, 31, 13)

    # Paint both stacked mini CRT screens (lower z=15..20, upper z=24..29) + twin red LEDs
    for z_lo in (15, 24):
        # Recessed screen cavity (y=6 open to y=7 glass)
        fill_box(data, sx, sy, sz, 11, 18, 6, 6, z_lo, z_lo + 5, 0)
        # CRT glass interior on y=7: grey security room view + dark doorway
        fill_box(data, sx, sy, sz, 11, 18, 7, 7, z_lo, z_lo + 5, 6)
        fill_box(data, sx, sy, sz, 11, 18, 7, 7, z_lo, z_lo + 1, 4)
        fill_box(data, sx, sy, sz, 13, 15, 7, 7, z_lo + 2, z_lo + 4, 2)
        # Bright white corner glass reflection (top & left edge of mini screen)
        fill_box(data, sx, sy, sz, 11, 11, 7, 7, z_lo + 2, z_lo + 5, 8)
        fill_box(data, sx, sy, sz, 11, 14, 7, 7, z_lo + 5, z_lo + 5, 8)
        set_vox(data, sx, sy, sz, 17, 7, z_lo + 1, 7)
        # Two bright glowing red LED indicators stacked vertically on the right side (x=20)
        set_vox(data, sx, sy, sz, 20, 6, z_lo + 1, 14)
        set_vox(data, sx, sy, sz, 20, 6, z_lo + 4, 14)
        set_vox(data, sx, sy, sz, 20, 5, z_lo + 1, 14)
        set_vox(data, sx, sy, sz, 20, 5, z_lo + 4, 14)

    # 4. Right main wooden CRT security monitor (x 24..47, y 6..15, z 14..33)
    fill_box(data, sx, sy, sz, 24, 47, 6, 15, 14, 33, 11)
    # Warm chestnut wood top + cream-tan top brow bevel
    fill_box(data, sx, sy, sz, 24, 47, 7, 15, 32, 33, 12)
    fill_box(data, sx, sy, sz, 24, 47, 6, 6, 31, 32, 13)
    # Shaded wooden sides & dark bottom seam
    fill_box(data, sx, sy, sz, 24, 24, 7, 15, 14, 32, 10)
    fill_box(data, sx, sy, sz, 47, 47, 7, 15, 14, 32, 10)
    fill_box(data, sx, sy, sz, 24, 47, 6, 15, 14, 14, 9)
    # Bright front-left bevel highlight
    fill_box(data, sx, sy, sz, 24, 24, 6, 6, 15, 32, 13)

    # Cream-tan inner recessed monitor bezel frame (x 26..45, z 16..29)
    fill_box(data, sx, sy, sz, 26, 45, 6, 6, 16, 29, 13)
    fill_box(data, sx, sy, sz, 26, 45, 6, 6, 29, 29, 10)  # top bezel shadow
    fill_box(data, sx, sy, sz, 45, 45, 6, 6, 16, 29, 10)  # right bezel shadow

    # Recessed large CRT glass screen (x 27..44, z 17..28, carved 1 px deep to y=7)
    fill_box(data, sx, sy, sz, 27, 44, 6, 6, 17, 28, 0)
    fill_box(data, sx, sy, sz, 27, 44, 7, 7, 17, 28, 3)
    # Security feed image inside CRT: lighter grey walls/floor + dark doorway silhouette
    fill_box(data, sx, sy, sz, 28, 43, 7, 7, 17, 20, 4)
    fill_box(data, sx, sy, sz, 28, 39, 7, 7, 21, 27, 5)
    fill_box(data, sx, sy, sz, 34, 37, 7, 7, 23, 27, 2)  # dark center corridor doorway
    fill_box(data, sx, sy, sz, 40, 43, 7, 7, 21, 27, 2)  # dark right wall shadow
    # Bright white CRT glass reflection along top-left edge.
    fill_box(data, sx, sy, sz, 28, 28, 7, 7, 19, 27, 8)
    fill_box(data, sx, sy, sz, 28, 32, 7, 7, 27, 27, 8)
    for gx in (34, 36, 38, 40):
        set_vox(data, sx, sy, sz, gx, 7, 27, 7 if gx < 40 else 6)
    fill_box(data, sx, sy, sz, 29, 30, 7, 7, 19, 22, 6)

    # Rear ventilation louvers on both wooden cabinets (y=15)
    for vx0, vx1 in ((11, 20), (27, 44)):
        for vz in (18, 21, 24, 27):
            fill_box(data, sx, sy, sz, vx0, vx1, 15, 15, vz, vz, 9)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# Cylindrical terracotta brick pillar (16 x 16 x 48 @ scale 1.0, area 2/50).
def build_warehouse_brick_pillar():
    sx, sy, sz = 16, 16, 48
    data = bytearray(sx * sy * sz)
    pal = [
        (64, 38, 20),     # 1: deepest mortar crease / base rim
        (94, 55, 31),     # 2: dark mortar / shaded brick
        (118, 55, 0),     # 3: rich dark sienna brick
        (133, 79, 39),    # 4: main terracotta brick
        (148, 94, 59),    # 5: warm mid terracotta brick
        (165, 94, 62),    # 6: lit sienna-terracotta brick
        (197, 126, 79),   # 7: bright sunlit brick highlight
        (205, 131, 82),   # 8: cap bevel rim
        (222, 164, 131),  # 9: smooth sandy peach-tan top cap
        (230, 164, 172),  # 10: subtle pinkish-tan stone speckle on cap
        (160, 118, 94),   # 11: darker stone speckle on cap
    ]
    cx, cy = sx * 0.5, sy * 0.5
    rad = 7.85

    for z in range(sz):
        course = z // 4
        in_course_z = z % 4
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                r = math.hypot(dx, dy)
                if r > rad:
                    continue

                if z == sz - 1:
                    # Smooth sandy peach-tan circular cap with subtle stone speckles
                    if r > rad - 1.1:
                        c = 8 if (dx + dy < 2.0) else 6
                    else:
                        n = h2(x, y, 71)
                        if n > 0.86:
                            c = 10
                        elif n < 0.14:
                            c = 11
                        else:
                            c = 9
                    set_vox(data, sx, sy, sz, x, y, z, c)
                    continue

                if z == sz - 2 and r > rad - 1.5:
                    # Warm beveled cap collar right below the top disk
                    lit = (-0.55 * dx - 0.65 * dy) / rad
                    c = 8 if lit > 0.15 else (6 if lit > -0.35 else 4)
                    set_vox(data, sx, sy, sz, x, y, z, c)
                    continue

                # Cylindrical masonry brick courses around circumference
                ang = math.atan2(dy, dx) + math.pi  # [0, 2*pi]
                # 6 bricks around the circumference (~8 px arc per brick), staggered by 0.5 each course
                brick_f = (ang / (2.0 * math.pi)) * 6.0 + (0.5 if (course % 2 == 1) else 0.0)
                brick_id = int(math.floor(brick_f)) % 6
                in_brick_u = brick_f - math.floor(brick_f)

                is_h_mortar = (in_course_z == 0)
                is_v_mortar = (in_brick_u < 0.13)

                # Directional cylindrical lighting (bright on front-left, shaded on back-right)
                lit = (-0.52 * dx - 0.68 * dy) / rad
                # Per-brick and per-voxel surface variation
                b_var = h3(brick_id, course, 0, 19)
                v_var = h3(x, y, z, 43)

                if z == 0:
                    c = 1 if lit < -0.1 else 2
                elif is_h_mortar or is_v_mortar:
                    c = 2 if lit > 0.25 else 1
                else:
                    score = lit + (b_var - 0.5) * 0.45 + (v_var - 0.5) * 0.28
                    if in_course_z == 3:
                        score += 0.18  # subtle upper brick edge highlight
                    if score > 0.60:
                        c = 7
                    elif score > 0.25:
                        c = 6
                    elif score > -0.05:
                        c = 5
                    elif score > -0.32:
                        c = 4
                    elif score > -0.58:
                        c = 3
                    else:
                        c = 2
                set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


def main():
    repo = _Path(__file__).resolve().parents[3]
    outputs = [
        ("assets/models/props/warehouse_urn.vox", build_warehouse_urn),
        ("assets/models/props/jade_roshi_statue.vox", build_jade_roshi_statue),
        ("assets/models/interiors/warehouse_monitor_bench.vox", build_warehouse_monitor_bench),
        ("assets/models/interiors/warehouse_brick_pillar.vox", build_warehouse_brick_pillar),
    ]
    for rel, builder in outputs:
        sx, sy, sz, data, pal = builder()
        out = os.path.join(repo, rel)
        n = write_vox(out, sx, sy, sz, data, pal)
        print(f"wrote {rel} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
