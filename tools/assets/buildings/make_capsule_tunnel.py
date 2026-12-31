#!/usr/bin/env python3
"""Generate the Capsule Corp courtyard arched tunnel, open and closed variants (area 6/20).

Run from the repository root:
  python3 tools/assets/buildings/make_capsule_tunnel.py
"""
import math
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import hollow_interior, write_vox  # noqa: E402

# Palette matched directly to the 2D tunnel tiles & Capsule Corp HQ.
PALETTE = [
    # 1..7: Sunny 2D golden-yellow vaulted hull
    (255, 242, 86),   # 1: yellow_peak
    (255, 228, 56),   # 2: yellow_bright
    (250, 206, 46),   # 3: yellow_main
    (232, 182, 38),   # 4: yellow_mid
    (210, 156, 32),   # 5: yellow_shade
    (178, 126, 24),   # 6: yellow_deep
    (216, 166, 36),   # 7: yellow_seam (subtle architectural hull rib)

    # 8..11: Bold 2D Capsule red inner archway walls
    (246, 52, 74),    # 8: red_hi
    (216, 22, 42),    # 9: red_main
    (176, 14, 28),    # 10: red_shade
    (126, 10, 20),    # 11: red_deep

    # 12..15: Cool silver-white trim & circular inner wall emblem
    (244, 250, 255),  # 12: silver_hi
    (204, 214, 224),  # 13: silver_main
    (158, 168, 178),  # 14: silver_shade
    (112, 120, 130),  # 15: silver_deep

    # 16..18: Dark charcoal plinth, arch frame & deep tunnel interior
    (54, 58, 66),     # 16: dark_plinth
    (32, 34, 40),     # 17: interior_charcoal
    (14, 14, 18),     # 18: interior_void
]

SX, SY, SZ = 80, 196, 46
CX = SX * 0.5  # 40.0


def shade_yellow(sun, seam=False):
    if seam:
        return 7
    if sun > 0.72:
        return 1
    if sun > 0.42:
        return 2
    if sun > 0.12:
        return 3
    if sun > -0.18:
        return 4
    if sun > -0.46:
        return 5
    return 6


DOOR_Y0, DOOR_Y1 = 2, 4  # door slab depth, just behind the yellow front rim
LOGO_Z, LOGO_R = 17.0, 9.5  # logo centre/radius, measured on the 2D door (46% up, 0.26 of its height)


def door_color(dx, z, in_hw, front):
    """Closed-door voxel colour at (dx, z); `front` is the face the camera sees."""
    if not front:
        return 10
    ux, uz = dx, z - LOGO_Z
    r = math.hypot(ux, uz)
    if r <= LOGO_R:
        ang = abs(math.degrees(math.atan2(uz, ux)))
        if r <= 4.6:
            return 12 if (ux < -1.5 and uz > 1.5 and r < 3.2) else 18  # black core, white glint
        if 7.0 <= r <= 8.2 and ang > 38.0:
            return 9  # red C ring, open to the east
        if abs(uz) <= 0.8 and ux > 4.6:
            return 9  # red bar out of the C's mouth
        return 12 if uz > 0 else 13
    if abs(uz) <= 0.8 and LOGO_R < ux <= LOGO_R + 3.0:
        return 9
    if -0.5 <= dx < 0.5:
        return 8  # light seam between the two door leaves
    if in_hw - abs(dx) < 2.5:
        return 11  # shadowed rim where the door meets the arch
    if in_hw - abs(dx) < 6.0 and dx < 0:
        return 10  # the 2D door's darker western band
    return 9


def build(closed=False):
    data = bytearray(SX * SY * SZ)
    sxy = SX * SY

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            data[z * sxy + y * SX + x] = c

    # Outer vault cross-section: vertical base z=0..8, semicircular arch z=8..44 (rx=39.5, rz=36)
    OUT_RX = 39.5
    OUT_Z0 = 8.0
    OUT_RZ = 36.0

    # Inner hollow archway cross-section: open width 48 px (|dx| <= 24), arch apex at z=35
    IN_RX = 24.0
    IN_Z0 = 11.0
    IN_RZ = 24.0

    # Front red splayed throat (vy = 0..22): flares slightly wider at the mouth like the 2D art
    for y in range(0, SY):
        # Architectural hull panel seam every 24 px along the tunnel length
        is_seam = (y > 6 and y % 24 == 0)
        is_rib = (y > 6 and y % 24 in (1, 2))
        is_front_rim = (y <= 2)

        for z in range(0, SZ):
            # Outer vault half-width at height z
            if z <= OUT_Z0:
                out_hw = OUT_RX
                out_nz = 0.0
            else:
                dz_o = (z - OUT_Z0) / OUT_RZ
                if dz_o > 1.0:
                    continue
                out_hw = OUT_RX * math.sqrt(max(0.0, 1.0 - dz_o * dz_o))
                out_nz = dz_o

            # Inner opening half-width at height z (slightly flared at vy=0..10 for beveled red throat)
            flare = max(0.0, (12.0 - y) / 12.0) * 5.0 if y < 12 else 0.0
            in_rx_y = IN_RX + flare
            in_rz_y = IN_RZ + flare * 0.45
            if z <= IN_Z0:
                in_hw = in_rx_y
            else:
                dz_i = (z - IN_Z0) / in_rz_y
                in_hw = in_rx_y * math.sqrt(max(0.0, 1.0 - dz_i * dz_i)) if dz_i < 1.0 else -1.0

            # Keep tunnel interior hollow for walk-in depth (y = 0..48), then dark bulkhead (y = 49..52),
            # and hollow behind that for lightweight meshing!
            for x in range(0, SX):
                dx = (x + 0.5) - CX
                adx = abs(dx)
                if adx > out_hw:
                    continue

                # Outer surface normal for shading
                nx = dx / max(OUT_RX, 1.0)
                nz = out_nz
                nlen = math.hypot(nx, nz) + 1e-6
                sun = (-nx * 0.52 + nz * 0.85) / nlen

                # Inside the hollow archway opening?
                if adx < in_hw:
                    if closed and DOOR_Y0 <= y <= DOOR_Y1:
                        put(x, y, z, door_color(dx, z, in_hw, y == DOOR_Y0))
                        continue
                    if 49 <= y <= 52:
                        # Deep shadowed corridor back wall so looking into the arch is pitch dark
                        put(x, y, z, 18 if z > 2 else 17)
                    continue

                # Distance from outer shell & inner opening
                out_dist = out_hw - adx
                if z > OUT_Z0:
                    r_out = math.hypot(dx / OUT_RX, (z - OUT_Z0) / OUT_RZ)
                    near_outer = r_out >= 0.89
                else:
                    near_outer = out_dist <= 3.5

                # Beyond y=52, only build the outer barrel shell (hollow inside!)
                if y > 52 and not near_outer and z > 1:
                    continue

                # Inside front red throat wall (facing inward into the opening, y=1..28)
                near_inner = (in_hw >= 0.0) and (adx - in_hw <= 3.5)
                if y <= 28 and near_inner and not near_outer and z > 0:
                    # Red curved inner wall with iconic 2D silver circular Capsule emblem arcs!
                    if y <= 18:
                        # Circular silver ring centered at (y=8, z=14)
                        ring_d = math.hypot((y - 8.5) * 1.0, (z - 14.0) * 0.85)
                        if 5.2 <= ring_d <= 7.0 or (2.0 <= ring_d <= 3.2 and y < 10):
                            put(x, y, z, 12 if z > 14 else 13)
                        elif 4.4 <= ring_d < 5.2 or 7.0 < ring_d <= 7.8:
                            put(x, y, z, 14)
                        else:
                            # Bold 2D Capsule red shaded deeper as it goes north
                            if y < 6 and z > 6:
                                put(x, y, z, 8)
                            elif y < 14:
                                put(x, y, z, 9)
                            else:
                                put(x, y, z, 10)
                    else:
                        # Transition from red lining into dark charcoal interior corridor
                        put(x, y, z, 11 if y < 22 else 17)
                    continue

                # Front arched portal face (vy = 0..2)
                if is_front_rim:
                    if z <= 1:
                        put(x, y, z, 16)
                    elif near_inner and y == 0 and adx - in_hw <= 1.8:
                        # Crisp red/dark accent bezel right on the inner arch lip
                        put(x, y, z, 8 if z > 8 else 10)
                    elif y == 0 and (z > OUT_Z0 and math.hypot(dx / OUT_RX, (z - OUT_Z0) / OUT_RZ) >= 0.94):
                        # Sunlit outer yellow lip
                        put(x, y, z, shade_yellow(sun + 0.20))
                    else:
                        put(x, y, z, shade_yellow(sun + 0.08))
                    continue

                # Base foundation plinth along the outer sides
                if z <= 1 and near_outer:
                    put(x, y, z, 16 if z == 0 else 15)
                    continue

                # Outer golden-yellow barrel vault shell with subtle panel ribs
                if near_outer:
                    if is_seam:
                        put(x, y, z, shade_yellow(sun, seam=True))
                    elif is_rib:
                        put(x, y, z, shade_yellow(sun + 0.12))
                    else:
                        put(x, y, z, shade_yellow(sun))
                elif y <= 48:
                    # Solid structural wall between outer yellow shell and inner corridor
                    put(x, y, z, 17 if y > 22 else 10)

    return SX, SY, SZ, hollow_interior(SX, SY, SZ, data)


def main():
    for closed, name in ((False, "capsule_corp_tunnel"), (True, "capsule_corp_tunnel_closed")):
        sx, sy, sz, data = build(closed)
        out_path = f"assets/models/buildings/{name}.vox"
        count = write_vox(out_path, sx, sy, sz, data, PALETTE)
        print(f"wrote {out_path}: {sx}x{sy}x{sz}, {count} voxels")


if __name__ == "__main__":
    main()
