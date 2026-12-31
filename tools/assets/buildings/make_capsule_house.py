#!/usr/bin/env python3
"""Generate the Capsule Corp yellow dome house (assets/models/buildings/capsule_yellow_house.vox).

Side and rear porthole glass uses palette indices 17..20 so windows glow at night.

Run from the repository root:
  python3 tools/assets/buildings/make_capsule_house.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import clamp, h3, write_vox  # noqa: E402

OUT = os.path.join("assets", "models", "buildings", "capsule_yellow_house.vox")
SX, SY, SZ = 104, 76, 80

# Sampled from the Capsule Corp yellow dome house tiles.
PALETTE = [
    # 1..10: Sunlit warm yellow-gold Capsule dome ramp (brightest -> deepest seam)
    (255, 255, 168),  # 1: peak specular highlight
    (255, 255, 148),  # 2: sunlit crown yellow
    (255, 255, 115),  # 3: bright yellow
    (255, 238, 65),   # 4: lively upper dome yellow
    (255, 213, 65),   # 5: main GBA dome yellow
    (238, 198, 60),   # 6: mid-warm yellow
    (230, 189, 65),   # 7: shaded yellow
    (230, 164, 65),   # 8: lower warm amber shade
    (204, 142, 48),   # 9: deep dome shade / seam groove
    (172, 98, 65),    # 10: base plinth / dark panel seam

    # 11..16: Doorway interior, warm threshold floor, shadow & stone sill
    (139, 82, 41),    # 11: dark warm trim / chimney shadow
    (98, 57, 32),     # 12: deep bronze-brown trim
    (41, 41, 41),     # 13: dark doorway interior / chimney hollow
    (65, 65, 65),     # 14: inner shadow charcoal
    (186, 102, 52),   # 15: warm patterned doorway interior floor
    (224, 152, 76),   # 16: warm doorway floor accent

    # 17..20: Glossy blue Capsule porthole windows (glow warmly at night)
    (216, 242, 255),  # 17: glass highlight glint
    (144, 206, 252),  # 18: bright glass pane
    (76, 154, 236),   # 19: mid blue glass
    (42, 102, 188),   # 20: deep blue glass

    # 21..23: Pale stone/cream doorstep sill & metal porthole frame
    (244, 236, 206),  # 21: cream doorstep highlight
    (222, 210, 174),  # 22: cream doorstep main
    (156, 162, 172),  # 23: brushed silver porthole ring
]

(YEL_PEAK, YEL_SUN, YEL_BRIGHT, YEL_UP, YEL_MAIN, YEL_MID, YEL_SHADE,
 YEL_AMBER, YEL_DEEP, YEL_SEAM) = range(1, 11)
(TRIM_DARK, TRIM_DEEP, INT_DARK, INT_CHARCOAL, FLOOR_WARM, FLOOR_ACCENT) = range(11, 17)
(GLASS_GLINT, GLASS_LIGHT, GLASS_MID, GLASS_DEEP) = range(17, 21)
(SILL_HI, SILL_MAIN, RING_METAL) = range(21, 24)

# Normalized sun direction in .vox axes (+x east, +y north, +z up)
_slen = math.sqrt(0.45 * 0.45 + 0.25 * 0.25 + 1.0)
SUN_X, SUN_Y, SUN_Z = -0.45 / _slen, 0.25 / _slen, 1.0 / _slen


def dome_yellow(nx, ny, nz, z, seam=False, base_band=False):
    """Map surface normal & height onto the exact GBA warm yellow dome ramp."""
    if base_band:
        return YEL_SEAM if z == 0 else YEL_DEEP
    ndotl = nx * SUN_X + ny * SUN_Y + nz * SUN_Z
    # Smooth studio-style spherical ramp matching the bright NW sunlit GBA dome.
    v = 0.56 + 0.36 * ndotl + 0.10 * (z / 54.0)
    if seam:
        v -= 0.22
    v = clamp(v, 0.0, 1.0)
    if v > 0.88:
        return YEL_PEAK
    if v > 0.78:
        return YEL_SUN
    if v > 0.67:
        return YEL_BRIGHT
    if v > 0.55:
        return YEL_UP
    if v > 0.42:
        return YEL_MAIN
    if v > 0.31:
        return YEL_MID
    if v > 0.21:
        return YEL_SHADE
    if v > 0.12:
        return YEL_AMBER
    return YEL_DEEP


def build_house():
    data = bytearray(SX * SY * SZ)
    sxy = SX * SY

    def put(x, y, z, col):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            data[z * sxy + y * SX + x] = col

    # Pivot (52, 38) with origin=(4,0,78) on anchor (-70,-14) places vx=52 on the door
    # centre (WX=-556), vy=4 on the door sprite plane (WZ=0), and vy=40 on the dome centre.
    cx = 52.0
    cy = 40.0
    rx = 48.5
    ry = 34.0
    dome_h = 56.0
    shell_t = 3.2

    # 1. Main Capsule Corp yellow beehive dome shell
    for z in range(0, int(dome_h) + 2):
        # Slightly fuller beehive dome profile (vertical base curving smoothly to crown).
        zf = z / dome_h
        if zf > 1.02:
            continue
        # Smooth super-ellipsoid profile: full sides near base, round hemispherical top.
        s_lat = math.sqrt(max(0.0, 1.0 - (zf ** 2.15)))
        r_out_x = rx * s_lat
        r_out_y = ry * s_lat
        # Subtle circumferential horizontal panel seam ring around z=36..37 (matches 2D art!)
        is_ring_seam = z in (36, 37)
        # Subtle flared base plinth at z=0..2
        if z == 0:
            r_out_x += 0.9
            r_out_y += 0.9
        elif z == 1:
            r_out_x += 0.4
            r_out_y += 0.4
        if r_out_x < 1.0 or r_out_y < 1.0:
            continue
        r_in_x = max(0.0, r_out_x - shell_t)
        r_in_y = max(0.0, r_out_y - shell_t)

        for y in range(SY):
            dy = (y + 0.5) - cy
            for x in range(SX):
                dx = (x + 0.5) - cx
                d_out = math.hypot(dx / r_out_x, dy / r_out_y)
                if d_out > 1.0:
                    continue
                d_in = math.hypot(dx / r_in_x, dy / r_in_y) if (r_in_x > 1.0 and r_in_y > 1.0) else 2.0
                if z > 0 and z < int(dome_h) - 2 and d_in < 1.0:
                    continue
                # Surface normal
                nx = dx / (rx * rx)
                ny = dy / (ry * ry)
                nz = (zf ** 1.15) / dome_h
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
                nx, ny, nz = nx / nl, ny / nl, nz / nl

                # Subtle vertical seam ribs on rear/sides only (keep front clean like GBA art)
                ang = math.atan2(dy, dx)
                rear_seam = (dy > 4.0 and abs(math.sin(ang * 4.0)) < 0.035 and z < 36)
                col = dome_yellow(nx, ny, nz, z, seam=(is_ring_seam or rear_seam),
                                  base_band=(z == 0))
                if z == 0 and d_in < 1.0:
                    col = INT_DARK
                put(x, y, z, col)

    # 2. Flared cylindrical rooftop chimney / vent stack (z=53..76, centred at cx,cy)
    ch_z0 = 52
    ch_z1 = 76
    for z in range(ch_z0, ch_z1 + 1):
        t = (z - ch_z0) / float(ch_z1 - ch_z0)
        # Neck narrows slightly then flares into a rounded lip at the top.
        if t < 0.25:
            r_ch = 11.2 - 2.6 * (t / 0.25)
        elif t < 0.72:
            r_ch = 8.6 + 0.4 * ((t - 0.25) / 0.47)
        elif t < 0.90:
            r_ch = 9.0 + 3.0 * ((t - 0.72) / 0.18)
        else:
            r_ch = 12.0 - 1.2 * ((t - 0.90) / 0.10)
        r_hole = max(3.8, r_ch - 3.8)
        for y in range(int(cy - 14), int(cy + 15)):
            dy = (y + 0.5) - cy
            for x in range(int(cx - 14), int(cx + 15)):
                dx = (x + 0.5) - cx
                r = math.hypot(dx, dy)
                if r > r_ch:
                    continue
                if z >= ch_z1 - 3 and r < r_hole:
                    # Warm amber-shaded recessed chimney throat (faithful to GBA art)
                    put(x, y, z, TRIM_DEEP if z == ch_z1 - 3 else 0)
                    continue
                if z < ch_z1 - 3 and r < r_hole - 0.3:
                    put(x, y, z, TRIM_DEEP)
                    continue
                nl = max(r, 1e-4)
                nx, ny = dx / nl, dy / nl
                nz = 0.75 if z >= ch_z1 - 1 else (0.25 if z == ch_z0 else 0.10)
                is_collar = z in (ch_z0 + 5, ch_z1 - 5)
                col = dome_yellow(nx, ny, nz, 45 + (z - ch_z0), seam=is_collar)
                if z >= ch_z1 - 2 and r < r_hole + 1.0:
                    col = YEL_AMBER if z == ch_z1 - 1 else TRIM_DARK
                put(x, y, z, col)

    # 3. Protruding south-facing arched doorway vestibule
    # Door sprite 466584f76b3f6693 sits at world Z=0 (vy=4), X=-567..-545 (vx=41..63),
    # Y=0..36 (vz=0..36). Vestibule outer arch sits at vy=3..24, opening recessed behind vy=5.
    vy_front = 4
    vy_back = 26
    open_half_w = 11.0     # vx in [41, 63] -> 22 px clear opening for door sprite
    frame_half_w = 16.5    # vx in [35.5, 68.5] -> thick rounded yellow vestibule arch
    arch_spring_z = 24.0   # straight vertical jambs up to z=24, semicircular arch above
    arch_r_in = 11.0       # peak interior arch height z = 24 + 11 = 35
    arch_r_out = 16.5      # peak outer arch height z = 24 + 16.5 = 40.5

    def arch_dist(dx, z, half_w, rad):
        """<= 1 inside rounded-top doorway arch silhouette."""
        if z <= arch_spring_z:
            return abs(dx) / half_w
        return math.hypot(dx / half_w, (z - arch_spring_z) / rad)

    # First build the solid vestibule hood & curved arch surround
    for y in range(vy_front, vy_back + 1):
        # Slight chamfer on the front-most arch rim (vy=4)
        front_inset = 0.8 if y == vy_front else 0.0
        for z in range(0, 44):
            for x in range(int(cx - frame_half_w - 2), int(cx + frame_half_w + 3)):
                dx = (x + 0.5) - cx
                d_out = arch_dist(dx, z + 0.5, frame_half_w - front_inset, arch_r_out - front_inset)
                d_in = arch_dist(dx, z + 0.5, open_half_w, arch_r_in)
                if d_out > 1.0:
                    continue
                if d_in < 1.0:
                    # Carve the recessed arched doorway opening clear behind the door sprite!
                    if y < vy_back - 3:
                        if z == 0:
                            # Warm patterned interior carpet/wood floor
                            checker = ((x // 3 + y // 3) & 1) == 0
                            put(x, y, z, FLOOR_ACCENT if checker else FLOOR_WARM)
                        elif z == 1 and y <= vy_front + 2:
                            put(x, y, z, SILL_MAIN if y == vy_front else FLOOR_WARM)
                        else:
                            put(x, y, z, 0)
                    else:
                        # Dark interior back wall sealing the vestibule recess
                        put(x, y, z, INT_DARK if z > 0 else FLOOR_WARM)
                    continue
                # Arch surround shell
                if z > arch_spring_z:
                    ang = math.atan2(z - arch_spring_z, dx)
                    nx = math.cos(ang)
                    nz = math.sin(ang)
                    ny = -0.55 if y <= vy_front + 1 else -0.10
                else:
                    nx = -1.0 if dx < 0 else 1.0
                    nz = 0.05
                    ny = -0.85 if y <= vy_front + 1 else -0.05
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
                nx, ny, nz = nx / nl, ny / nl, nz / nl

                # Subtle recessed molding ring around the front arch face
                is_trim = (y == vy_front and 0.78 <= d_out <= 0.88) or (y == vy_front + 2 and d_out > 0.90)
                col = dome_yellow(nx, ny, nz, z + 6, seam=is_trim, base_band=(z == 0))
                if d_in < 1.10 and y >= vy_front + 1:
                    col = YEL_DEEP if z > 1 else TRIM_DARK
                put(x, y, z, col)

    # Pale cream threshold doorstep slab directly in front of doorway (vy=1..4, z=0..1)
    for y in range(1, vy_front + 1):
        for x in range(int(cx - 14), int(cx + 15)):
            border = (y == 1 or x in (int(cx - 14), int(cx + 14)))
            put(x, y, 0, YEL_AMBER if border else SILL_MAIN)
            if y >= 2 and abs(x - cx) <= 12.5:
                put(x, y, 1, SILL_HI if y == 2 else SILL_MAIN)

    # 4. Small round Capsule Corp porthole windows on the rear flanks (NE, NW, North)
    # Kept behind the E-W silhouette so the default front view shows the exact unbroken
    # yellow dome silhouette of the GBA art while rotated views reveal Capsule Corp details.
    portholes = [
        (0.24 * math.pi, 20.0),   # NE rear flank
        (0.76 * math.pi, 20.0),   # NW rear flank
        (0.50 * math.pi, 22.0),   # North rear
    ]
    for p_ang, pz in portholes:
        zf = pz / dome_h
        s_lat = math.sqrt(max(0.0, 1.0 - (zf ** 2.15)))
        px_c = cx + rx * s_lat * math.cos(p_ang)
        py_c = cy + ry * s_lat * math.sin(p_ang)
        onx, ony = math.cos(p_ang), math.sin(p_ang)
        tx, ty = -ony, onx  # horizontal tangent along dome wall
        for dz in range(-7, 8):
            for dt in range(-7, 8):
                r = math.hypot(dt, dz)
                if r > 6.4:
                    continue
                for dn in (-2, -1, 0):
                    vx = int(round(px_c + tx * dt + onx * dn))
                    vy = int(round(py_c + ty * dt + ony * dn))
                    vz = int(round(pz + dz))
                    if r > 4.6:
                        if dn in (-1, 0):
                            col = RING_METAL if (dn == 0 and dz >= -1) else YEL_DEEP
                            put(vx, vy, vz, col)
                    else:
                        if dn == 0:
                            put(vx, vy, vz, 0)
                        elif dn == -1:
                            # Glossy blue glass pane (indices 17..20 glow at night)
                            diag = dt - dz
                            if -1 <= diag <= 1 and dz > 0:
                                gcol = GLASS_GLINT
                            elif dz > 1:
                                gcol = GLASS_LIGHT
                            elif dz > -2:
                                gcol = GLASS_MID
                            else:
                                gcol = GLASS_DEEP
                            put(vx, vy, vz, gcol)
                        else:
                            put(vx, vy, vz, INT_DARK)

    # Subtle micro-grain break-up on shaded yellow bands for rich tactile voxel feel
    for z in range(2, 52):
        z_off = z * sxy
        for y in range(SY):
            y_off = z_off + y * SX
            for x in range(SX):
                c = data[y_off + x]
                if YEL_UP <= c <= YEL_SHADE and h3(x, y, z, 19) < 0.04:
                    data[y_off + x] = c + 1

    entrances.ajar(entrances.indexed(data, SX, SY, PALETTE), 41, 7, 22, 35, 14, entrances.BOARDS, arch=11)
    return data


def main():
    n = write_vox(OUT, SX, SY, SZ, build_house(), PALETTE + entrances.COLORS)
    print(f"wrote {OUT}: {SX}x{SY}x{SZ}, {n} voxels")


if __name__ == "__main__":
    main()
