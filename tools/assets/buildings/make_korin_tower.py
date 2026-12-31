#!/usr/bin/env python3
"""Generate Korin's Tower models (map 9/5) in assets/models/buildings/korin_tower/.

Writes tower_floor_rim.vox, tower_column.vox, and tower_roof.vox at 1 px per voxel.

Run from the repository root:
  python3 tools/assets/buildings/make_korin_tower.py
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h2, rgba_palette, write_vox_raw  # noqa: E402

OUT_DIR = Path("assets/models/buildings/korin_tower")

# Sampled from map 9/5's tower tiles.
PALETTE = [
    (255, 255, 255),  # 1: white highlight (rail top, curb lip, sunlit dome)
    (246, 238, 230),  # 2: warm sunlit white
    (222, 222, 222),  # 3: clean light marble
    (189, 189, 189),  # 4: mid marble / rail side / shaded white
    (156, 156, 156),  # 5: shaded stone / rail underside / bowl lower shade
    (123, 123, 123),  # 6: deep recess / bowl shadow / column groove
    (90, 90, 90),     # 7: dark carved slot / deep seam
    (90, 172, 255),   # 8: light-blue floor base
    (24, 139, 255),   # 9: darker blue floor spots
    (148, 205, 255),  # 10: pale blue floor highlight
    (213, 238, 255),  # 11: icy white-blue rim bevel
    (255, 255, 148),  # 12: gold glint
    (255, 255, 115),  # 13: gold bright
    (230, 238, 65),   # 14: gold lemon
    (230, 213, 65),   # 15: gold main
    (230, 189, 65),   # 16: gold mid
    (230, 164, 65),   # 17: gold warm shade
    (255, 139, 24),   # 18: gold amber
    (238, 115, 0),    # 19: gold deep orange
    (205, 98, 0),     # 20: bronze shadow
    (255, 213, 213),  # 21: red jewel specular
    (255, 90, 90),    # 22: red jewel light
    (255, 0, 0),      # 23: red jewel bright
    (189, 0, 0),      # 24: red jewel deep
]
INLAY_PALETTE = PALETTE + [(48, 150, 255)]


def hollow_and_write(path: Path, grid: np.ndarray, palette=PALETTE) -> int:
    """Hollow a (sz, sy, sx) uint8 grid in numpy and write a MagicaVoxel .vox file."""
    sz, sy, sx = grid.shape
    occ = grid != 0
    # Interior voxel: occupied and all 6 face-neighbours occupied (never on boundary).
    interior = np.zeros_like(occ)
    interior[1:-1, 1:-1, 1:-1] = (
        occ[1:-1, 1:-1, 1:-1]
        & occ[:-2, 1:-1, 1:-1]
        & occ[2:, 1:-1, 1:-1]
        & occ[1:-1, :-2, 1:-1]
        & occ[1:-1, 2:, 1:-1]
        & occ[1:-1, 1:-1, :-2]
        & occ[1:-1, 1:-1, 2:]
    )
    surface = np.where(occ & ~interior, grid, 0).astype(np.uint8)
    zs, ys, xs = np.nonzero(surface)
    cs = surface[zs, ys, xs]
    xyzi = np.empty((len(xs), 4), dtype=np.uint8)
    xyzi[:, 0] = xs
    xyzi[:, 1] = ys
    xyzi[:, 2] = zs
    xyzi[:, 3] = cs
    write_vox_raw(str(path), (sx, sy, sz), xyzi.tobytes(), len(xs), rgba_palette(palette))
    print(f"wrote {path}: {sx}x{sy}x{sz}, {len(xs):,} voxels ({path.stat().st_size:,} bytes)")
    return len(xs)


def arc_length_angles(rx: float, ry: float, count: int) -> list[float]:
    """Return `count` angles around an ellipse (rx, ry) at uniform arc-length spacing,
    starting at south (-pi/2 in .vox coords where y=0 is south)."""
    samples = 4096
    thetas = np.linspace(-math.pi / 2, 1.5 * math.pi, samples, endpoint=False)
    dx = -rx * np.sin(thetas)
    dy = ry * np.cos(thetas)
    ds = np.hypot(dx, dy)
    cum = np.cumsum(ds)
    cum = np.insert(cum[:-1], 0, 0.0)
    total = cum[-1] + ds[-1]
    targets = np.linspace(0.0, total, count, endpoint=False)
    return [float(np.interp(t, cum, thetas)) for t in targets]


def blue_inlay(width, depth):
    """Scatter tilted ovals in small groups. Each has a pale lower lip."""
    pixels = np.full((depth, width), 8, dtype=np.uint8)
    for i in range(width*depth//145):
        cx, cy = int(width*h2(i, 7)), int(depth*h2(i, 11))
        for j in range(1+int(3*h2(i, 6))):
            a = cx + round(17*h2(i, j+21)-8)
            b = cy + round(17*h2(j+31, i)-8)
            size = 1.05 + 1.15*h2(i+17, j)
            tilt = .75 if h2(i+24, j) < .4 else -.25
            for y in range(max(0, b-4), min(depth, b+5)):
                for x in range(max(0, a-4), min(width, a+5)):
                    u, v = x-a, y-b
                    r = math.hypot(u-tilt*v, v)
                    if r <= size:
                        pixels[y, x] = 9 if r < size-.2 else 25
                    elif math.hypot(u+.75-tilt*(v+1), v+1) <= size:
                        pixels[y, x] = 10
    return pixels


def inlay(g, x0, x1, y0, y1, z, oval=False, scale=1):
    """Share the tower's palette with the Lookout's flat and oval landings."""
    width, depth = (x1-x0)//scale, (y1-y0)//scale
    for y, row in enumerate(blue_inlay(width, depth)):
        for x, index in enumerate(row):
            if oval and ((2*x+1)/width-1)**2 + ((2*y+1)/depth-1)**2 > 1:
                continue
            c = INLAY_PALETTE[index-1]
            g.glow.add(c)
            xx, yy = x0+scale*x, y0+scale*y
            g.box(xx, xx+scale-1, yy, yy+scale-1, z, z, c)


def build_floor_rim() -> np.ndarray:
    """Build tower_floor_rim (246x168x79): bowl, floor slab (top y=-1), curb, posts, and rail."""
    sx, sy, sz = 246, 168, 79
    grid = np.zeros((sz, sy, sx), dtype=np.uint8)
    cx, cy = (sx - 1) / 2.0, (sy - 1) / 2.0
    rx_out, ry_out = 122.0, 83.0

    yy, xx = np.mgrid[0:sy, 0:sx]
    dx = xx - cx
    dy = yy - cy
    nx = dx / rx_out
    ny = dy / ry_out
    u = np.hypot(nx, ny)
    # Top-front-west light direction (west/south bright, east/north shaded).
    light = -0.50 * nx - 0.30 * ny

    # --- 1. Smooth solid spherical bowl (z = 0..63) ---
    bowl_top = 63
    for z in range(bowl_top + 1):
        t = (bowl_top - z) / float(bowl_top)  # 0 at rim, 1 at bottom pole
        # Smooth full hemisphere-like underside profile (r_frac=1.0 at rim down to 0 at pole)
        r_frac = math.sqrt(max(0.0, 1.0 - (t ** 2.25)))
        # Clean circular socket collar at the bottom where the 24-px column meets the bowl
        r_col = 16.0 if z <= 3 else (14.5 if z <= 6 else 0.0)
        in_bowl = u <= r_frac
        if r_col > 0.0:
            in_bowl = in_bowl | (np.hypot(dx, dy) <= r_col)
        if not np.any(in_bowl):
            continue

        # Smooth ceramic/marble shading by surface elevation + light direction (5 art shades)
        # No high-frequency speckle; smooth tonal bands matching Korin's Tower's pristine white bowl.
        elev = z / float(bowl_top)
        shade_val = elev * 1.18 + light * 0.42
        col = np.where(
            shade_val > 1.16, 1,
            np.where(shade_val > 0.94, 2,
                     np.where(shade_val > 0.62, 3,
                              np.where(shade_val > 0.30, 4,
                                       np.where(shade_val > 0.08, 5, 6))))
        ).astype(np.uint8)

        # Subtle painted rim-lip shading right under the floor edge (no aliased geometry step)
        if z == 62:
            col = np.where(u > r_frac - 0.025, np.where(light > 0.0, 3, 4), col)
        elif z == 63:
            col = np.where(u > r_frac - 0.025, np.where(light > -0.1, 2, 3), col)
        # Clean recessed shadow ring where the shaft joins the bowl underside (z=0..2)
        if z <= 2:
            col = np.where(np.hypot(dx, dy) <= 16.0, 6 if z == 0 else 5, col)

        grid[z][in_bowl] = col[in_bowl]

    # --- 2. Floor slab (z = 64..65) ---
    # Top face at z=66 sits at world y=-1 (1 px below the walkable blue terrain floor at y=0).
    in_slab = u <= 1.0
    slab_top = np.where(u >= 0.952, np.where(light > 0.1, 1, 3), blue_inlay(sx, sy))
    slab_side = np.where(
        u >= 0.952, np.where(light > 0.1, 1, np.where(light > -0.25, 2, 3)),
        8
    ).astype(np.uint8)
    grid[64][in_slab] = slab_side[in_slab]
    grid[65][in_slab] = slab_top[in_slab]

    # --- 3. Perimeter white curb (z = 66..67, world y = -1..+1) ---
    # Covers u in [0.946, 1.004] cleanly covering all outer rim/north-edge pixels at y=0
    # without encroaching on the walkable blue interior or pillar bases.
    curb_0 = (u >= 0.946) & (u <= 1.004)
    curb_1 = (u >= 0.948) & (u <= 1.003)
    grid[66][curb_0] = np.where(light > 0.1, 2, np.where(light > -0.25, 3, 4))[curb_0]
    grid[67][curb_1] = np.where(light > -0.15, 1, np.where(light > -0.45, 2, 3))[curb_1]

    # --- 4. 40 Turned balustrade posts (z = 68..74, world y = +1..+8) ---
    post_rx, post_ry = rx_out * 0.980, ry_out * 0.980
    for ang in arc_length_angles(post_rx, post_ry, 40):
        px = cx + post_rx * math.cos(ang)
        py = cy + post_ry * math.sin(ang)
        pl = -0.50 * math.cos(ang) - 0.30 * math.sin(ang)
        for z in range(68, 75):
            # Flared plinth (68..69), slender turned baluster shaft (70..72), flared capital (73..74)
            if z == 68:
                rad = 1.95
                c_hi, c_lo = 1, 3
            elif z == 69:
                rad = 1.45
                c_hi, c_lo = 2, 4
            elif z in (70, 71, 72):
                rad = 1.15
                c_hi, c_lo = 3, 4
            elif z == 73:
                rad = 1.45
                c_hi, c_lo = 4, 5
            else:  # z == 74, directly under handrail shadow
                rad = 1.95
                c_hi, c_lo = 4, 5
            x0, x1 = max(0, int(math.floor(px - rad))), min(sx - 1, int(math.ceil(px + rad)))
            y0, y1 = max(0, int(math.floor(py - rad))), min(sy - 1, int(math.ceil(py + rad)))
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    if math.hypot(x - px, y - py) <= rad:
                        local_lit = (px - x) * 0.6 + (py - y) * 0.4 + pl * 1.2
                        grid[z, y, x] = c_hi if local_lit >= 0.0 else c_lo

    # Moulded handrail ring (z=75..78): shaded underside, body, and bright beveled cap.
    rail_bot = (u >= 0.968) & (u <= 0.998)
    rail_mid = (u >= 0.964) & (u <= 0.997)
    rail_top = (u >= 0.969) & (u <= 0.993)
    grid[75][rail_bot] = np.where(light > 0.0, 4, 5)[rail_bot]
    grid[76][rail_mid] = np.where(light > 0.15, 3, np.where(light > -0.25, 4, 5))[rail_mid]
    grid[77][rail_mid] = np.where(light > 0.10, 2, np.where(light > -0.30, 3, 4))[rail_mid]
    grid[78][rail_top] = np.where(light > -0.20, 1, 2)[rail_top]

    return grid


def build_column() -> np.ndarray:
    """Build tower_column (24x24x240) with a 72-px repeating fluted stone and gold collar pattern."""
    sx, sy, sz = 24, 24, 240
    grid = np.zeros((sz, sy, sx), dtype=np.uint8)
    cx, cy = (sx - 1) / 2.0, (sy - 1) / 2.0

    yy, xx = np.mgrid[0:sy, 0:sx]
    dx = xx - cx
    dy = yy - cy
    rr = np.hypot(dx, dy)
    ang = np.arctan2(dy, dx)  # -pi..pi, -pi/2 is south (front)
    # Gentle directional bias so the column reads crisp from all 360 deg (including yaw=180 and -65)
    # while the renderer's real-time directional sun light does the primary 3D shading.
    light = -0.22 * np.cos(ang) - 0.14 * np.sin(ang)  # [-0.26 .. +0.26]
    # Angular coordinate wrapped around circumference (~64 px circumference at r=10)
    circ_u = ((ang + math.pi) / (2.0 * math.pi)) * 64.0

    def gold_color(bevel_pos: int) -> np.ndarray:
        """Shade a projecting gold collar using 6 art shades based primarily on vertical bevel
        (0=underside shadow, 1=outer belly, 2=top sunlit bevel) so it gleams evenly from all yaws."""
        v = light + (0.60 if bevel_pos == 2 else (0.05 if bevel_pos == 1 else -0.60))
        return np.where(
            v > 0.72, 12,
            np.where(v > 0.45, 13,
                     np.where(v > 0.20, 14,
                              np.where(v > -0.10, 15,
                                       np.where(v > -0.40, 17,
                                                np.where(v > -0.68, 18, 19)))))
        ).astype(np.uint8)

    def stone_color(delta: np.ndarray | float = 0.0) -> np.ndarray:
        """Shade the carved stone shaft across five palette tones."""
        v = light + delta
        return np.where(
            v > 0.35, 2,
            np.where(v > 0.05, 3,
                     np.where(v > -0.25, 4,
                              np.where(v > -0.55, 5, 6)))
        ).astype(np.uint8)

    # Align phase so z=204 (just below the bowl at 45 deg) begins on the fluted shaft.
    for z in range(sz):
        p = (204 - z) % 72

        # Determine band profile, radius, and surface painting
        if p <= 10:
            # Band A: Vertically fluted white/silver shaft (12 flutes around 360 deg)
            flute = np.cos(12.0 * ang)
            rad = 9.9 - 0.7 * (flute < -0.25).astype(np.float32)
            col = stone_color(np.where(flute < -0.25, -0.45, np.where(flute > 0.45, 0.35, 0.10)))
            if p == 0:
                col = stone_color(-0.35)
            mask = rr <= rad
            grid[z][mask] = col[mask]

        elif p in (11, 12, 13, 19, 20, 21, 34, 35, 36, 41, 42, 43, 50, 51, 52):
            # Projecting 3-px-tall rounded gold collars
            mid = p in (12, 20, 35, 42, 51)
            top = p in (11, 19, 34, 41, 50)
            rad = 11.85 if mid else 11.15
            col = gold_color(2 if top else (1 if mid else 0))
            mask = rr <= rad
            grid[z][mask] = col[mask]

        elif 14 <= p <= 18:
            # Band B interior: crisp white stone drum studded with 8 3D ruby cabochons
            rad = 10.6
            col = stone_color(0.40 if p in (15, 16, 17) else 0.10)
            mask = rr <= rad
            grid[z][mask] = col[mask]

            # 8 evenly spaced red jewels around 360 deg (front jewel centered at south -pi/2)
            dz = p - 16.0
            for k in range(8):
                ja = -math.pi / 2.0 + k * (2.0 * math.pi / 8.0)
                jx = cx + 10.65 * math.cos(ja)
                jy = cy + 10.65 * math.sin(ja)
                dist = np.sqrt((xx - jx) ** 2 + (yy - jy) ** 2 + (dz * 1.0) ** 2)
                in_gem = dist <= 2.15
                if np.any(in_gem):
                    # Glossy ruby cabochon: white-pink pinpoint top glint, bright red core, deep rim
                    gem_c = np.where(
                        (dist < 1.05) & (dz <= -0.2), 21,
                        np.where(dist < 1.55, np.where(dz <= 0.1, 22, 23), 24)
                    ).astype(np.uint8)
                    grid[z][in_gem] = gem_c[in_gem]

        elif 22 <= p <= 33:
            # Band C: Carved diamond criss-cross lattice stone drum
            dp = p - 22
            d1 = np.abs(((circ_u + dp) % 6.0) - 3.0)
            d2 = np.abs(((circ_u - dp) % 6.0) - 3.0)
            groove = (d1 < 0.75) | (d2 < 0.75)
            rad = 10.15 - 0.55 * groove.astype(np.float32)
            col = stone_color(np.where(groove, -0.45, 0.25))
            if p in (22, 33):
                col = stone_color(-0.30)
            mask = rr <= rad
            grid[z][mask] = col[mask]

        elif 37 <= p <= 40:
            # Band D1: Short ribbed silver collar between gold rings 1 and 2
            rib = np.cos(16.0 * ang)
            rad = 10.3 - 0.4 * (rib < -0.3).astype(np.float32)
            col = stone_color(np.where(rib < -0.3, -0.35, 0.30))
            mask = rr <= rad
            grid[z][mask] = col[mask]

        elif 44 <= p <= 49:
            # Band D2: Smooth white-silver drum with 6 recessed dark horizontal niches/slots
            slot_ang = np.abs(np.sin(3.0 * (ang + math.pi / 2.0)))
            in_slot = (46 <= p <= 47) & (slot_ang < 0.30)
            rad = np.where(in_slot, 9.6, 10.75)
            col = np.where(
                in_slot, np.where(p == 46, 7, 6),
                stone_color(0.38 if p in (45, 48) else 0.15)
            ).astype(np.uint8)
            mask = rr <= rad
            grid[z][mask] = col[mask]

        elif 53 <= p <= 66:
            # Band E: Carved chevron / medallion stone drum
            dp = p - 53
            seg = ((ang + math.pi / 2.0) * 6.0 / (2.0 * math.pi)) % 1.0 - 0.5
            u_local = np.abs(seg) * 10.0
            v_local = abs(dp - 6.5)
            chevron = np.abs(u_local + v_local - 5.5) < 0.9
            boss = (u_local < 1.6) & (v_local < 2.2)
            recess = chevron & ~boss
            rad = np.where(boss, 10.45, np.where(recess, 9.55, 10.05))
            col = stone_color(np.where(boss, 0.38, np.where(recess, -0.45, 0.10)))
            if p in (53, 66):
                col = stone_color(-0.30)
            mask = rr <= rad
            grid[z][mask] = col[mask]

        else:
            # Band F (p = 67..71): Prominent double-thick gold divider ring
            if p == 67:
                rad, bpos = 11.2, 2
            elif p in (68, 69, 70):
                rad, bpos = 11.95, 2 if p == 68 else (1 if p == 69 else 0)
            else:  # p == 71
                rad, bpos = 11.2, 0
            col = gold_color(bpos)
            mask = rr <= rad
            grid[z][mask] = col[mask]

    return grid


def build_roof() -> np.ndarray:
    """Build tower_roof (246x168x107): hollow white dome, carved rim band, ruby studs, and finial."""
    sx, sy, sz = 246, 168, 107
    grid = np.zeros((sz, sy, sx), dtype=np.uint8)
    cx, cy = (sx - 1) / 2.0, (sy - 1) / 2.0
    rx_out, ry_out = 122.0, 83.0
    h_dome = 72.0

    yy, xx = np.mgrid[0:sy, 0:sx]
    dx = xx - cx
    dy = yy - cy
    nx = dx / rx_out
    ny = dy / ry_out
    u = np.hypot(nx, ny)
    ang = np.arctan2(ny, nx)  # parametric ellipse angle (-pi..pi, -pi/2 is south)

    # Precompute uniform arc-length parameter s_norm in [0, 1) with s=0 at south (-pi/2)
    n_lut = 2048
    th_lut = np.linspace(-math.pi, math.pi, n_lut, endpoint=False)
    ds_lut = np.hypot(-rx_out * np.sin(th_lut), ry_out * np.cos(th_lut))
    cum_lut = np.cumsum(ds_lut)
    cum_lut = np.insert(cum_lut[:-1], 0, 0.0)
    total_perim = cum_lut[-1] + ds_lut[-1]
    s_south = float(np.interp(-math.pi / 2.0, th_lut, cum_lut)) / total_perim
    s_norm = (np.interp(ang, th_lut, cum_lut) / total_perim - s_south) % 1.0

    # Gentle directional bias so the pearl-white dome shines cleanly from all 360 deg
    light = -0.22 * nx - 0.14 * ny

    # --- 1. Thin hollow dome shell (z = 0..72) ---
    for z in range(int(h_dome) + 1):
        t = z / h_dome
        r_out = math.sqrt(max(0.0, 1.0 - (t ** 2.20)))
        # Wide soffit ring at z=0..6 (u >= r_out - 0.095) cleanly seats the pillar capitals
        # and upper tips without poking through; thin ~5 px curved vaulted shell above z=6.
        if z <= 6:
            r_in = max(0.0, r_out - 0.095)
        elif z <= 67:
            t_in = (z + 4.5) / h_dome
            r_in = math.sqrt(max(0.0, 1.0 - (min(1.0, t_in) ** 2.20))) * 0.96
            r_in = min(r_in, max(0.0, r_out - 0.048))
        else:
            r_in = 0.0

        in_shell = (u <= r_out) & (u >= r_in)
        if not np.any(in_shell):
            continue

        # Smooth luminous pearl-white exterior shading (4 clean art shades: 1, 2, 3, 4)
        elev = z / h_dome
        shade_val = 0.52 + elev * 0.68 + light * 0.42
        ext_col = np.where(
            shade_val > 0.90, 1,
            np.where(shade_val > 0.68, 2,
                     np.where(shade_val > 0.42, 3, 4))
        ).astype(np.uint8)
        is_inner = u < (r_out - 0.024)
        int_col = np.where(z <= 6, 4, np.where(z < 35, 5, 4)).astype(np.uint8)
        col = np.where(is_inner & (z < 68), int_col, ext_col).astype(np.uint8)

        # --- Lower Triangle Band (z = 0..22) ---
        if z in (0, 1):
            col = np.where(~is_inner, np.where(z == 0, 3, 1), col)
        elif 2 <= z <= 20:
            # 36 bold alternating up/down carved triangles (18 pairs) around 360 deg.
            # Tight crisp white divider ribs, sharp 1-px grey outline, bright light-marble recessed face.
            v = (z - 2) / 18.0  # 0 at bottom, 1 at top
            tri_pos = (s_norm * 36.0 + 0.5) % 2.0
            is_down = tri_pos < 1.0
            f = np.where(is_down, tri_pos, tri_pos - 1.0)
            half_w = np.where(is_down, 0.5 * v, 0.5 * (1.0 - v))
            dist_c = np.abs(f - 0.5)
            margin_side = half_w - dist_c
            margin_horiz = np.where(is_down, 1.0 - v, v)

            in_tri = (margin_side > 0.042) & (margin_horiz > 0.055)
            on_outline = in_tri & ((margin_side < 0.098) | (margin_horiz < 0.132))
            in_recess = in_tri & ~on_outline

            # Carve the inner triangle face 1 voxel inward for real 3D architectural relief
            carved_outer = u <= (r_out - 0.009)
            in_shell = in_shell & np.where(~is_inner & in_recess, carved_outer, True)

            # Recessed light-grey triangles framed by dark outlines and bright diagonal bars.
            tri_c = np.where(
                on_outline, np.where(light > 0.05, 5, 6),
                np.where(in_recess, np.where(light > 0.05, 2, 3),
                         np.where(light > -0.15, 1, 2))
            ).astype(np.uint8)
            col = np.where(~is_inner, tri_c, col)
        elif z == 21:
            col = np.where(~is_inner, np.where(light > -0.15, 1, 2), col)
        elif z == 22:
            # Razor-thin 1-px grey horizontal seam right above the triangle band
            on_rim = u >= (r_out - 0.011)
            col = np.where(on_rim, 5, col)

        # --- Outer razor-thin concentric grey seam (z = 35, strictly outermost 1 voxel) ---
        elif z == 35:
            on_rim = u >= (r_out - 0.011)
            col = np.where(on_rim, 5, col)

        grid[z][in_shell] = col[in_shell]

    # Inner hairline grey seam around the crown (u in [0.433, 0.449]) on topmost dome voxels.
    inner_seam_xy = (u >= 0.433) & (u <= 0.449)
    ys_s, xs_s = np.nonzero(inner_seam_xy)
    for y, x in zip(ys_s.tolist(), xs_s.tolist()):
        # Find highest occupied dome voxel at (x, y)
        col_z = np.nonzero(grid[:int(h_dome) + 1, y, x])[0]
        if len(col_z):
            grid[col_z[-1], y, x] = 5

    # --- 2. 20 Gleaming 3D Red Dots along the rim collar (z = 28.5) ---
    z_dot = 28.5
    r_dot_frac = math.sqrt(max(0.0, 1.0 - ((z_dot / h_dome) ** 2.20)))
    dot_rx, dot_ry = rx_out * r_dot_frac, ry_out * r_dot_frac
    for ang_d in arc_length_angles(dot_rx, dot_ry, 20):
        px = cx + dot_rx * math.cos(ang_d)
        py = cy + dot_ry * math.sin(ang_d)
        ox = px + 0.65 * math.cos(ang_d)
        oy = py + 0.65 * math.sin(ang_d)
        for z in range(26, 32):
            dz = z - z_dot
            x0, x1 = max(0, int(math.floor(ox - 2.5))), min(sx - 1, int(math.ceil(ox + 2.5)))
            y0, y1 = max(0, int(math.floor(oy - 2.5))), min(sy - 1, int(math.ceil(oy + 2.5)))
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    d = math.sqrt((x - ox) ** 2 + (y - oy) ** 2 + (dz * 1.0) ** 2)
                    if d <= 2.15:
                        if d < 1.05 and dz >= 0.2:
                            c = 21
                        elif d < 1.55:
                            c = 22 if dz >= 0 else 23
                        else:
                            c = 24
                        grid[z, y, x] = c

    # --- 3. Golden Finial on top (z = 71..106) ---
    # Broad, sleek golden dome cap (diameter 49 px, height 14 px) + compact orange-gold collar
    # + tall gleaming golden spire rod (19 px tall, 6 px wide, rounded tip).
    rr = np.hypot(dx, dy)
    f_light = -0.25 * (dx / 24.5) - 0.18 * (dy / 24.5)

    # 3a. Broad gleaming golden cap (z = 71..84)
    z_cap0, z_cap_h = 71, 13.5
    for z in range(z_cap0, 85):
        t = (z - z_cap0) / z_cap_h
        if t > 1.0:
            break
        if z == 71:
            r_c = 24.5
        elif z == 72:
            r_c = 25.0
        else:
            r_c = 24.4 * math.sqrt(max(0.0, 1.0 - (((z - 72.0) / 12.6) ** 2.0)))
        mask = rr <= r_c
        if not np.any(mask):
            continue
        # Luminous sunlit lemon-gold crown with crisp warm orange-amber base lip
        g_val = 0.28 + t * 0.72 + f_light * 0.45
        g_col = np.where(
            (rr < 13.0) & (z >= 79) & (z <= 83), 12,
            np.where(g_val > 0.85, 13,
                     np.where(g_val > 0.64, 14,
                              np.where(g_val > 0.42, 15,
                                       np.where(g_val > 0.22, 16,
                                                np.where(g_val > 0.08, 17, 18)))))
        ).astype(np.uint8)
        if z == 71:
            g_col = np.where(rr > r_c - 2.2, 20, 19).astype(np.uint8)
        elif z == 72:
            g_col = np.where(rr > r_c - 2.0, 19, 17).astype(np.uint8)
        elif z == 73:
            g_col = np.where(rr > r_c - 1.8, 17, g_col).astype(np.uint8)
        grid[z][mask] = g_col[mask]

    # 3b. Stepped gold collar at the base of the spire (z = 84..87)
    for z, r_ring, c_ring in ((84, 6.2, 19), (85, 5.8, 18), (86, 5.4, 17), (87, 4.6, 15)):
        mask = rr <= r_ring
        c_arr = np.where(f_light > 0.0, max(13, c_ring - 2), c_ring).astype(np.uint8)
        grid[z][mask] = c_arr[mask]

    # 3c. Tall vertical golden spire / rod (z = 88..106, 19 px tall, diameter 6 px)
    for z in range(88, 107):
        if z == 106:
            r_rod = 1.9
        elif z == 105:
            r_rod = 2.6
        else:
            r_rod = 3.05
        mask = rr <= r_rod
        rod_lit = -0.35 * (dx / 3.0) - 0.22 * (dy / 3.0)
        if z >= 105:
            c_arr = np.where(rod_lit > -0.1, 12, 14).astype(np.uint8)
        else:
            c_arr = np.where(
                rod_lit > 0.25, 12,
                np.where(rod_lit > 0.0, 13,
                         np.where(rod_lit > -0.18, 14,
                                  np.where(rod_lit > -0.32, 16, 18)))
            ).astype(np.uint8)
        grid[z][mask] = c_arr[mask]

    return grid


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    hollow_and_write(OUT_DIR / "tower_floor_rim.vox", build_floor_rim(), INLAY_PALETTE)
    hollow_and_write(OUT_DIR / "tower_column.vox", build_column())
    hollow_and_write(OUT_DIR / "tower_roof.vox", build_roof())


if __name__ == "__main__":
    main()
