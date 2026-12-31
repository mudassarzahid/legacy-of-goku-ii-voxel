#!/usr/bin/env python3
"""Generate doorless blue/silver dome houses and the ruined dome house in assets/models/buildings/.

Run from the repository root:
  python3 tools/assets/buildings/make_dome_house_variants.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h2, h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "buildings")

# ---- Shared dome palette (matches make_dome_house.py) -----------------------
BODY = [
    (255, 255, 255),  # 1 white
    (246, 238, 230),  # 2 cream
    (222, 222, 222),  # 3 light grey
    (189, 189, 189),  # 4 grey
    (156, 156, 156),  # 5 dark grey outline
    (123, 123, 123),  # 6 deep shade
    (41, 41, 41),     # 7 dark interior / char
    (65, 65, 65),     # 8 charcoal
]
WHITE, CREAM, LGREY, GREY, DGREY, SHADE, DARK, CHARCOAL = range(1, 9)
CAP_HI, CAP_MAIN, CAP_MID, CAP_DEEP = range(9, 13)
GLASS = [
    (213, 238, 255),  # 17 glint
    (148, 205, 255),  # 18 bright pane
    (90, 172, 255),   # 19 mid pane
    (32, 164, 172),   # 20 teal reflection
    (32, 98, 205),    # 21 deep pane
    (0, 82, 172),     # 22 deepest pane
]
GLINT, PANE_HI, PANE_MID, PANE_TEAL, PANE_DEEP, PANE_LOW = range(17, 23)
FRAME = 23

# Ruined house extra palette entries (indices 9..19)
RUIN_EXTRA = [
    (90, 90, 90),     # 9  deep inner shadow grey (sampled from 10/21 back wall)
    (205, 131, 82),   # 10 door plank highlight
    (189, 106, 41),   # 11 door plank main
    (172, 98, 65),    # 12 door plank mid
    (139, 82, 41),    # 13 door plank seam / cross-bar
    (98, 57, 32),     # 14 door plank dark / burnt edge
    (213, 148, 82),   # 15 crater dirt highlight (sampled from 10/21 & 1/2)
    (197, 131, 74),   # 16 crater dirt main
    (172, 106, 57),   # 17 crater dirt mid
    (148, 90, 49),    # 18 crater dirt shade
    (123, 74, 41),    # 19 crater dirt pebble / deep shadow
]
(
    INNER_DARK,
    WOOD_HI,
    WOOD_MAIN,
    WOOD_MID,
    WOOD_SEAM,
    WOOD_DARK,
    DIRT_HI,
    DIRT_MAIN,
    DIRT_MID,
    DIRT_SHADE,
    DIRT_PEB,
) = range(9, 20)

PLAIN_CAPS = {
    "blue": [(213, 238, 255), (148, 205, 255), (90, 172, 255), (32, 98, 205)],
    # Sampled from 5/2 west edge (bg1 x=0..1 y=43..44): pale silver-grey cap over crisp white seam.
    "silver": [(230, 230, 234), (205, 205, 212), (172, 172, 180), (139, 139, 148)],
}

_SL = math.sqrt(0.45 * 0.45 + 0.35 * 0.35 + 1.0)
SUN = (-0.45 / _SL, -0.35 / _SL, 1.0 / _SL)


def lit(nx, ny, nz):
    n = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
    return (nx * SUN[0] + ny * SUN[1] + nz * SUN[2]) / n


def white_ramp(v, x, y, z):
    v += (h3(x, y, z, 7) - 0.5) * 0.05
    if v > 0.70:
        return WHITE
    if v > 0.52:
        return CREAM if h3(x, y, z, 3) < 0.6 else WHITE
    if v > 0.36:
        return LGREY if h3(x, y, z, 5) < 0.5 else CREAM
    if v > 0.22:
        return LGREY
    if v > 0.10:
        return GREY
    return DGREY


def cap_ramp(v, x, y, z):
    v += (h3(x, y, z, 11) - 0.5) * 0.08
    if v > 0.86:
        return CAP_HI
    if v > 0.64:
        return CAP_MAIN
    if v > 0.36:
        return CAP_MID
    return CAP_DEEP


def dome_scale(z, dome_h):
    t = (z + 0.5) / dome_h
    return math.sqrt(max(0.0, 1.0 - t * t))


# ---- 1. Doorless dome houses (blue & silver caps) ---------------------------
def build_plain_dome(cap_name):
    # 96x64 footprint (12x8 tiles) so the 3 west-edge houses at 8-tile spacing sit flush.
    sx, sy, sz = 100, 68, 66
    cx, cy = 50.0, 34.0
    rx0, ry0 = 48.0, 32.0
    dome_h, cap_z, plinth_h = 62.0, 44, 4
    sxy = sx * sy
    data = bytearray(sx * sy * sz)

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[z * sxy + y * sx + x] = c

    for z in range(int(dome_h)):
        s = dome_scale(z, dome_h)
        if s <= 0.0:
            continue
        rx, ry = rx0 * s, ry0 * s
        if z < plinth_h:
            flare = 0.8 if z < 2 else 0.4
            rx = rx0 * dome_scale(plinth_h, dome_h) + flare
            ry = ry0 * dome_scale(plinth_h, dome_h) + flare
        if rx < 0.8 or ry < 0.8:
            continue
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                d = (dx / rx) ** 2 + (dy / ry) ** 2
                if d > 1.0:
                    continue
                if z < plinth_h:
                    v = lit(dx / rx0 ** 2, dy / ry0 ** 2, 0.0)
                    col = GREY if v > -0.1 else DGREY
                    if z == plinth_h - 1:
                        col = LGREY if v > -0.1 else GREY
                    if z == 0:
                        col = DGREY
                elif z < cap_z:
                    nz = (z + 0.5) / dome_h ** 2
                    v = 0.55 + 0.50 * lit(dx / rx0 ** 2, dy / ry0 ** 2, nz)
                    col = white_ramp(v, x, y, z)
                    if z == cap_z - 1 and d > 0.88:
                        col = WHITE if cap_name == "silver" else (LGREY if v > 0.35 else GREY)
                else:
                    nz = (z + 0.5) / dome_h ** 2
                    v = lit(dx / rx0 ** 2, dy / ry0 ** 2, nz)
                    col = cap_ramp(v, x, y, z)
                    if z == cap_z and d > 0.90:
                        col = CAP_MID if v > 0.40 else CAP_DEEP
                put(x, y, z, col)

    # Angled blue glass windows on both front flanks (same geometry as make_dome_house.py).
    for side in (-1, 1):
        az0 = side * math.radians(52.0)
        for z in range(17, 39):
            s = dome_scale(z, dome_h)
            rx, ry = rx0 * s, ry0 * s
            reff = math.sqrt((rx * rx + ry * ry) / 2.0)
            zt = (z - 17) / 21.0
            az_c = az0 - side * 0.10 * zt
            half_w = (10.5 - 2.5 * zt) / reff
            for y in range(int(cy - ry) - 1, int(cy) + 1):
                dy = (y + 0.5) - cy
                for x in range(sx):
                    dx = (x + 0.5) - cx
                    d = math.hypot(dx / rx, dy / ry)
                    if d > 1.0 or d < 1.0 - 3.5 / reff:
                        continue
                    az = math.atan2(dx / rx, -dy / ry)
                    da = (az - az_c) / half_w
                    if abs(da) > 1.0:
                        continue
                    edge = abs(da) > 1.0 - 1.3 / (half_w * reff) or z in (17, 38)
                    outer = d > 1.0 - 1.3 / reff
                    if edge:
                        put(x, y, z, FRAME if outer else DARK)
                        continue
                    if outer:
                        put(x, y, z, 0)
                        continue
                    diag = da * 6.0 - (zt - 0.5) * 8.0
                    if zt > 0.78:
                        col = GLINT if h3(x, y, z, 21) < 0.6 else PANE_HI
                    elif abs(diag - 2.0) < 1.2:
                        col = GLINT
                    elif zt > 0.5:
                        col = PANE_HI
                    elif zt > 0.28:
                        col = PANE_MID if h3(x, y, z, 23) > 0.15 else PANE_TEAL
                    elif zt > 0.12:
                        col = PANE_DEEP
                    else:
                        col = PANE_LOW
                    put(x, y, z, col)

    pal = BODY + PLAIN_CAPS[cap_name] + [(0, 0, 0)] * 4 + GLASS + [(0, 57, 123)]
    data = hollow_interior(sx, sy, sz, data)
    out = os.path.join(OUT_DIR, f"dome_house_{cap_name}_plain.vox")
    n = write_vox(out, sx, sy, sz, data, pal)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {n} voxels")


# Ruined dome house (10/21, 10/29, 1/2): rim heights around azimuth from south
# (0=south, +90=east, +-180=north, -90=west), fitted to 1/2's unclipped art.
_RIM_KNOTS = [
    (-180, 21), (-168, 22), (-156, 20), (-145, 22), (-132, 16),
    (-118, 17), (-104, 15), (-90, 12), (-74, 13), (-58, 11),
    (-40, 11), (-22, 12), (0, 10),
    (22, 12), (40, 11), (58, 12), (74, 13), (90, 15),
    (104, 13), (118, 17), (132, 18), (144, 16), (154, 24),
    (166, 26), (174, 23), (180, 21),
]


def _rim_height(deg):
    """Piecewise-linear base rim height + crisp jagged fracture teeth."""
    for i in range(len(_RIM_KNOTS) - 1):
        a0, h0 = _RIM_KNOTS[i]
        a1, h1 = _RIM_KNOTS[i + 1]
        if a0 <= deg <= a1:
            t = (deg - a0) / (a1 - a0)
            base = h0 + (h1 - h0) * t
            # Step-like jagged concrete teeth every ~9 degrees
            tooth_bin = int(math.floor((deg + 180.0) / 8.5))
            tooth = (h2(tooth_bin, 17, 91) - 0.45) * 4.5
            return max(7, int(round(base + tooth)))
    return 14


def build_ruined_dome():
    # Exact 96 px dome diameter matching make_dome_house.py; front doorway
    # protrudes south to vy=0 (8 px grey threshold step at vy=0..7, door at vy=8..13).
    sx, sy, sz = 100, 80, 32
    cx, cy = 50.0, 44.0
    rx0, ry0 = 48.0, 32.0
    dome_h = 62.0
    wall_thick = 5.5
    plinth_h = 3
    sxy = sx * sy
    data = bytearray(sx * sy * sz)

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[z * sxy + y * sx + x] = c

    # 1. Hollow blown-open ellipsoid shell wall with jagged top rim.
    for z in range(sz):
        s = dome_scale(z, dome_h)
        if s <= 0.1:
            continue
        rx_out, ry_out = rx0 * s, ry0 * s
        if z < plinth_h:
            flare = 0.7 if z < 2 else 0.35
            rx_out = rx0 * dome_scale(plinth_h, dome_h) + flare
            ry_out = ry0 * dome_scale(plinth_h, dome_h) + flare
        rx_in = max(1.0, rx_out - wall_thick)
        ry_in = max(1.0, ry_out - wall_thick * (ry0 / rx0))
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                d_out = (dx / rx_out) ** 2 + (dy / ry_out) ** 2
                if d_out > 1.0:
                    continue
                d_in = (dx / rx_in) ** 2 + (dy / ry_in) ** 2
                if d_in < 1.0:
                    continue
                # Azimuth in degrees: 0 = south, +90 = east, +-180 = north
                deg = math.degrees(math.atan2(dx / rx0, -dy / ry0))
                # Leave the doorway opening clear at the south front (|dx| < 11, dy < 0)
                if dy < 0 and abs(dx) < 11.5:
                    continue
                h_max = _rim_height(deg)
                if z > h_max:
                    continue
                # Classify outer face, inner concave face, or fractured top edge
                near_top = z >= h_max - 1
                inner_half = d_in < 1.15
                if z == 0:
                    col = DGREY
                elif near_top:
                    # Jagged broken concrete cross-section: pale grey-white with dark fracture pits
                    n = h3(x, y, z, 43)
                    if n < 0.14:
                        col = SHADE
                    elif n < 0.42:
                        col = DGREY
                    elif n < 0.78:
                        col = GREY
                    else:
                        col = LGREY
                elif inner_half:
                    # Concave interior wall: darker shaded grey like 10/21 & 1/2 back wall
                    # Slightly lighter on the east interior (facing west sun), darker on west/north
                    vi = 0.5 + 0.5 * lit(-dx / rx0 ** 2, -dy / ry0 ** 2, 0.35)
                    n = h3(x, y, z, 29)
                    if z < 3:
                        col = INNER_DARK if n < 0.7 else SHADE
                    elif vi > 0.65:
                        col = GREY if n < 0.55 else DGREY
                    elif vi > 0.38:
                        col = DGREY if n < 0.55 else SHADE
                    else:
                        col = SHADE if n < 0.65 else INNER_DARK
                else:
                    # Outer white curved dome shell (matches make_dome_house.py)
                    if z < plinth_h:
                        v = lit(dx / rx0 ** 2, dy / ry0 ** 2, 0.0)
                        col = GREY if v > -0.1 else DGREY
                    else:
                        nz = (z + 0.5) / dome_h ** 2
                        v = 0.58 + 0.48 * lit(dx / rx0 ** 2, dy / ry0 ** 2, nz)
                        col = white_ramp(v, x, y, z)
                        # Scattered faint speckles matching GBA white dome art
                        if h3(x, y, z, 71) < 0.06 and col == WHITE:
                            col = LGREY
                put(x, y, z, col)

    # 2. Broken-top south doorway vestibule + splintered shut wooden door + grey threshold.
    # Measured on 1/2 doorway: total width 32 px (jambs 5 px each, opening 22 px),
    # grey threshold step 8 px deep (vy=0..7), jambs + wooden door at vy=8..20.
    out_half = 16
    in_half = 11
    step_depth = 8
    vest_y0 = step_depth       # front face of doorway jambs (vy=8)
    vest_y1 = 21               # reaches smoothly into the south dome wall (cy - ry0 = 12)
    door_y = vest_y0 + 2       # recessed 2 px behind jamb front

    # Grey concrete threshold slab (vy=0..7, width 32 px, height 2 px)
    for y in range(0, step_depth + 2):
        for x in range(int(cx) - out_half, int(cx) + out_half):
            dx = x + 0.5 - cx
            edge = (y == 0) or (abs(dx) > out_half - 1.5)
            for z in range(0, 2):
                if z == 0:
                    put(x, y, z, DGREY if edge else GREY)
                else:
                    if abs(dx) > in_half:
                        # White side-curb rails flanking the grey step (matches ASCII art!)
                        put(x, y, z, LGREY if y == 0 else WHITE)
                    else:
                        n = h2(x, y, 53)
                        put(x, y, z, GREY if (y == 0 or n < 0.25) else LGREY)

    # White doorway jamb walls (snapped off jaggedly at z=14..17, no arch roof!)
    for y in range(vest_y0, vest_y1 + 1):
        for side in (-1, 1):
            x_start = int(cx) + (in_half if side > 0 else -out_half)
            x_end = int(cx) + (out_half if side > 0 else -in_half)
            for x in range(x_start, x_end):
                dx = x + 0.5 - cx
                # Slight irregular broken top along y
                jamb_top = 15 + int(round((h2(x, y, 61) - 0.5) * 2.5))
                if y == vest_y0:
                    jamb_top = 15  # crisp flat/broken front jamb top matching 2D art
                for z in range(0, jamb_top + 1):
                    if z == 0:
                        col = DGREY
                    elif z == jamb_top:
                        col = LGREY if h2(x, y, 67) < 0.6 else GREY
                    elif y == vest_y0:
                        col = WHITE if (abs(dx) < out_half - 1.0) else LGREY
                    elif side * dx < in_half + 1.0:
                        col = GREY  # inner reveal
                    else:
                        col = WHITE if side < 0 else LGREY
                    put(x, y, z, col)

    # Broken shut brown vertical-plank wooden door (snapped jaggedly at z=10..15 with charred tips)
    for x in range(int(cx) - in_half, int(cx) + in_half):
        dx = x + 0.5 - cx
        px_i = x - (int(cx) - in_half)  # 0..21
        # Jagged splintered top profile matching 1/2's doorway ASCII art (peaks in middle & edges)
        splinter = int(round(11.5 + 2.2 * math.sin(px_i * 0.65) + (h2(px_i, 3, 83) - 0.5) * 4.5))
        splinter = max(9, min(15, splinter))
        for y in range(door_y, door_y + 3):
            for z in range(1, splinter + 1):
                if z == 1:
                    col = WOOD_DARK
                elif z >= splinter - 1:
                    # Charred dark splintered top edge
                    col = DARK if (h3(x, y, z, 97) < 0.65 or z == splinter) else WOOD_DARK
                elif z in (9, 10):
                    # Upper horizontal cross-bar (darkened near blast)
                    col = WOOD_SEAM if z == 9 else WOOD_DARK
                elif px_i % 4 == 3:
                    col = WOOD_SEAM
                elif y == door_y:
                    col = WOOD_HI if (px_i % 4 == 1 and h2(x, z, 19) < 0.45) else WOOD_MAIN
                else:
                    col = WOOD_MID
                put(x, y, z, col)

    # 3. 1-voxel textured crater-dirt interior floor at z=0: seals map-edge
    # overhangs cleanly (10/21 NW/NE, 10/29 NE) with zero z-fighting (top face
    # at y=1 px) while leaving the interior open and 3D boulders in 1/2 tall.
    for y in range(sy):
        dy = (y + 0.5) - cy
        for x in range(sx):
            dx = (x + 0.5) - cx
            d_in = (dx / (rx0 - 3.5)) ** 2 + (dy / (ry0 - 2.5)) ** 2
            if d_in > 1.0:
                continue
            if data[y * sx + x] != 0:
                continue
            # Multi-scale dithered orange-brown crater soil matching 10/21 & 1/2
            patch = h2(x // 3, y // 3, 131)
            grain = h2(x, y, 137)
            v = 0.55 * patch + 0.45 * grain
            # Subtle ambient shadow right inside the north/west broken wall
            if d_in > 0.78 and (dy > 0 or dx < 0):
                v -= 0.18
            if v > 0.76:
                c = DIRT_HI
            elif v > 0.46:
                c = DIRT_MAIN
            elif v > 0.24:
                c = DIRT_MID
            elif v > 0.10:
                c = DIRT_SHADE
            else:
                c = DIRT_PEB
            put(x, y, 0, c)

    # 4. Organic collapsed plaster/concrete rubble piles tucked at irregular
    # spots against the broken inner shell wall (never an artificial ring).
    rubble_spots = [
        (-152, 0.80, 4.5, 3.0, 3),
        (-112, 0.82, 3.5, 2.5, 2),
        (-52, 0.81, 3.0, 2.5, 2),
        (58, 0.80, 3.5, 2.5, 2),
        (124, 0.81, 5.0, 3.0, 4),
        (162, 0.79, 4.0, 2.5, 3),
    ]
    for idx, (deg, r_frac, rx_p, ry_p, max_h) in enumerate(rubble_spots):
        rad = math.radians(deg)
        bx = cx + math.sin(rad) * rx0 * r_frac
        by = cy - math.cos(rad) * ry0 * r_frac
        for dy_i in range(-int(ry_p) - 2, int(ry_p) + 3):
            for dx_i in range(-int(rx_p) - 2, int(rx_p) + 3):
                px_x = int(round(bx + dx_i))
                py_y = int(round(by + dy_i))
                if not (0 <= px_x < sx and 0 <= py_y < sy):
                    continue
                if ((px_x + 0.5 - cx) / (rx0 - 3.5)) ** 2 + ((py_y + 0.5 - cy) / (ry0 - 2.5)) ** 2 > 1.0:
                    continue
                dist = math.hypot(dx_i / rx_p, dy_i / ry_p)
                jitter = (h2(px_x, py_y, 149 + idx * 7) - 0.5) * 0.45
                if dist + jitter > 1.0:
                    continue
                h_loc = max(1, int(round(max_h * (1.0 - 0.65 * dist) + (h2(px_x, py_y, 163) - 0.5) * 1.4)))
                for z in range(1, h_loc + 1):
                    if data[z * sxy + py_y * sx + px_x] != 0:
                        continue
                    n = h3(px_x, py_y, z, 173)
                    if z == h_loc:
                        col = LGREY if n < 0.55 else (WHITE if n < 0.72 else GREY)
                    else:
                        col = GREY if n < 0.55 else DGREY
                    put(px_x, py_y, z, col)

    pal = BODY + RUIN_EXTRA
    data = hollow_interior(sx, sy, sz, data)
    out = os.path.join(OUT_DIR, "dome_house_ruined.vox")
    n = write_vox(out, sx, sy, sz, data, pal)
    print(f"wrote {out}: {sx}x{sy}x{sz}, {n} voxels")


def main():
    build_plain_dome("blue")
    build_plain_dome("silver")
    build_ruined_dome()


if __name__ == "__main__":
    main()
