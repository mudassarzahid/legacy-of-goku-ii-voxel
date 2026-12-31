#!/usr/bin/env python3
"""Generate electric fence emitter posts, glow overlays, and 3-frame arcs (areas 3/1, 7/10).

Run from the repository root:
  python3 tools/assets/props/make_electric_fence.py
"""

import math
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402

OUT_DIR = _Path("assets/models/props")

# Metallic pole palette sampled from GBA BG2 emitter post tiles (300..308)
STEEL_HI = (232, 234, 238)
STEEL_LT = (206, 208, 212)
STEEL_MID = (172, 174, 178)
STEEL_SH = (128, 130, 136)
STEEL_DK = (88, 90, 96)
STEEL_DEEP = (44, 46, 52)
TIP_CAP = (116, 176, 224)

# Electric arc palette sampled from GBA BG1 animation tiles (886..895)
ELEC_CORE = (224, 244, 255)
ELEC_LT = (148, 205, 255)
ELEC_MID = (90, 172, 255)
ELEC_DEEP = (24, 139, 255)
ELEC_GLOW = (ELEC_CORE, ELEC_LT, ELEC_MID, ELEC_DEEP)


def save_grid(path: _Path, grid: RgbGrid) -> None:
    sx, sy, sz, data, pal = grid.done()
    write_vox(str(path), sx, sy, sz, data, pal)


def make_electric_post() -> RgbGrid:
    """Cylindrical steel emitter post (10x8x24), prongs pointing +X (east)."""
    g = RgbGrid(10, 8, 24)
    cx, cy = 3.5, 3.5

    def shade_metal(x: int, y: int, ring: bool = False, cap: bool = False) -> tuple[int, int, int]:
        nx = (x - cx) / 2.8
        ny = (y - cy) / 2.8
        lit = -0.45 * nx - 0.55 * ny + (0.25 if cap else 0.0)
        if ring:
            return STEEL_DK if lit > -0.1 else STEEL_DEEP
        if lit > 0.42:
            return STEEL_HI
        if lit > 0.10:
            return STEEL_LT
        if lit > -0.22:
            return STEEL_MID
        if lit > -0.52:
            return STEEL_SH
        return STEEL_DK

    # Base plinth (z = 0..2), slightly wider octagonal footing
    for z in range(3):
        r = 3.15 if z == 0 else (2.9 if z == 1 else 2.5)
        for y in range(8):
            for x in range(8):
                dx, dy = x - cx, y - cy
                dist = math.hypot(dx, dy)
                if dist <= r and abs(dx) <= 3.1 and abs(dy) <= 3.1:
                    col = STEEL_DEEP if z == 0 and dist > 2.4 else shade_metal(x, y, ring=(z == 1))
                    g.set(x, y, z, col)

    # Main cylindrical steel shaft (z = 3..21) with dark collar rings at z=7, 15, 20
    ring_zs = {7, 15, 20}
    for z in range(3, 22):
        is_ring = z in ring_zs
        r = 2.35 if is_ring else 2.55
        for y in range(8):
            for x in range(8):
                if math.hypot(x - cx, y - cy) <= r:
                    g.set(x, y, z, shade_metal(x, y, ring=is_ring))

    # Rounded dome cap (z = 22..23)
    for z, r in ((22, 2.15), (23, 1.35)):
        for y in range(8):
            for x in range(8):
                if math.hypot(x - cx, y - cy) <= r:
                    g.set(x, y, z, shade_metal(x, y, cap=True))

    # Twin horizontal emitter prongs extending +X (x = 5..9) at z = 9..10 and z = 17..18
    for z_base in (9, 17):
        for x in range(5, 10):
            for y in (3, 4):
                for z in (z_base, z_base + 1):
                    if x == 5:
                        col = STEEL_DEEP  # dark mounting collar
                    elif x == 6:
                        col = STEEL_DK if z == z_base else STEEL_SH
                    elif x == 9:
                        col = TIP_CAP if (z == z_base + 1 and y == 3) else ELEC_MID
                    else:
                        col = STEEL_HI if (z == z_base + 1 and y == 3) else (
                            STEEL_LT if z == z_base + 1 else STEEL_SH
                        )
                    g.set(x, y, z, col)

    return g


# 40-column (5 tiles x 8 px) periodic dual-arc wave paths, crafted directly from
# the 3 GBA electricity animation frames so adjacent 1-tile segments connect cleanly.
PERIOD = 40

# (dz_offset, dy_offset) wave harmonics for the 3 distinct GBA arc bands
BAND_PARAMS = (
    # Band A
    (
        (2.1, 1.0, 0.0),
        (1.1, 2.0, 1.1),
        (0.7, 3.0, 2.4),
        (1.6, 1.0, 0.8),
        (0.9, 2.0, 2.1),
    ),
    # Band B
    (
        (2.0, 1.0, 2.1),
        (1.2, 2.0, 0.4),
        (0.8, 3.0, 1.2),
        (1.5, 1.0, 3.0),
        (1.0, 2.0, 0.7),
    ),
    # Band C
    (
        (2.2, 1.0, 4.2),
        (1.0, 2.0, 2.7),
        (0.7, 3.0, 3.8),
        (1.7, 1.0, 5.1),
        (0.8, 2.0, 4.1),
    ),
)

# GBA frames cycle the 3 bands across (top_row, bot_row): (A,B) -> (B,C) -> (C,A)
FRAME_BANDS = ((0, 1), (1, 2), (2, 0))


def sample_band(band_idx: int, gx: int, secondary: bool = False) -> tuple[float, float]:
    """Return (dz, dy) offset for a lightning strand at global column gx (0..39)."""
    a1, f1, p1 = BAND_PARAMS[band_idx][0]
    a2, f2, p2 = BAND_PARAMS[band_idx][1]
    a3, f3, p3 = BAND_PARAMS[band_idx][2]
    b1, g1, q1 = BAND_PARAMS[band_idx][3]
    b2, g2, q2 = BAND_PARAMS[band_idx][4]
    t = 2.0 * math.pi * (gx % PERIOD) / PERIOD
    if secondary:
        dz = -0.75 * a1 * math.sin(f1 * t + p1 + 1.4) + 0.85 * a2 * math.cos(f2 * t + p2)
        dy = -0.8 * b1 * math.cos(g1 * t + q1 + 0.9) + 0.7 * b2 * math.sin(g2 * t + q2)
    else:
        dz = a1 * math.sin(f1 * t + p1) + a2 * math.sin(f2 * t + p2) + a3 * math.cos(f3 * t + p3)
        dy = b1 * math.sin(g1 * t + q1) + b2 * math.cos(g2 * t + q2)
    return dz, dy


def make_arc_segment(col: int, frame: int) -> RgbGrid:
    """Build 1-tile-wide (8x8x22) dual-beam 3D lightning segment."""
    g = RgbGrid(8, 8, 22, glow=ELEC_GLOW)
    top_band, bot_band = FRAME_BANDS[frame]

    def paint_strand(band_idx: int, z_center: float, secondary: bool) -> None:
        prev_y, prev_z = None, None
        for lx in range(8):
            gx = col * 8 + lx
            dz, dy = sample_band(band_idx, gx, secondary=secondary)
            cz = int(round(z_center + dz))
            cy = int(round(3.5 + dy))
            cz = max(2, min(20, cz))
            cy = max(1, min(6, cy))

            # Connect steeply stepping columns so the 3D bolt never breaks apart
            pts = [(cy, cz)]
            if prev_y is not None and (abs(cy - prev_y) > 1 or abs(cz - prev_z) > 1):
                steps = max(abs(cy - prev_y), abs(cz - prev_z))
                for s in range(1, steps):
                    iy = int(round(prev_y + (cy - prev_y) * s / steps))
                    iz = int(round(prev_z + (cz - prev_z) * s / steps))
                    pts.append((iy, iz))
            prev_y, prev_z = cy, cz

            for py, pz in pts:
                if secondary:
                    # Secondary braided arc (bright electric blue with deep glow)
                    if g.get(lx, py, pz) is None:
                        g.set(lx, py, pz, ELEC_MID)
                    if pz - 1 >= 1 and g.get(lx, py, pz - 1) is None:
                        g.set(lx, py, pz - 1, ELEC_DEEP)
                else:
                    # Primary hot plasma bolt: white-cyan core + light-blue halo
                    g.set(lx, py, pz, ELEC_CORE)
                    for oy, oz, col_c in (
                        (0, 1, ELEC_LT),
                        (0, -1, ELEC_MID),
                        (1, 0, ELEC_LT),
                        (-1, 0, ELEC_MID),
                    ):
                        ny, nz = py + oy, pz + oz
                        if 0 <= ny < 8 and 1 <= nz < 21 and g.get(lx, ny, nz) is None:
                            g.set(lx, ny, nz, col_c)

    # Upper beam centered on upper emitter prongs (z=17.5), lower beam on lower prongs (z=9.5)
    paint_strand(top_band, 17.5, secondary=False)
    paint_strand(top_band, 17.5, secondary=True)
    paint_strand(bot_band, 9.5, secondary=False)
    paint_strand(bot_band, 9.5, secondary=True)

    # Floating crackling spark droplets matching the GBA art's scattered blue pixels
    for lx in range(8):
        gx = col * 8 + lx
        h = (gx * 73 + frame * 37 + 11) % 29
        if h == 0:
            g.set(lx, 2 + (gx % 4), 20, ELEC_LT)
        elif h == 11:
            g.set(lx, 2 + ((gx + 2) % 4), 13 + (frame % 2), ELEC_MID)
        elif h == 21:
            g.set(lx, 2 + ((gx + 1) % 4), 6, ELEC_DEEP)

    return g


def make_post_glow(frame: int) -> RgbGrid:
    """Subtle 3-frame animated spark crackle around the emitter post prongs."""
    g = RgbGrid(10, 8, 24, glow=ELEC_GLOW)
    for z_base in (9, 17):
        # Crackling halo at the prong tip (x=8..9) and inner edge of the pole
        for i in range(4):
            ang = (frame * 2.1 + i * 1.57)
            dy = int(round(math.sin(ang) * 1.6))
            dz = int(round(math.cos(ang) * 1.6))
            y = max(1, min(6, 3 + dy))
            z = max(2, min(22, z_base + dz))
            col = ELEC_CORE if i == 0 else (ELEC_LT if i == 1 else ELEC_MID)
            g.set(9 if i < 2 else 8, y, z, col)
    # Vertical charge shimmer down the inner face of the pylon
    for z in range(4 + (frame % 3), 21, 3):
        g.set(6, 3 + ((z + frame) % 2), z, ELEC_DEEP if z % 2 == 0 else ELEC_MID)
    return g


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    save_grid(OUT_DIR / "electric_post.vox", make_electric_post())
    for col in range(5):
        for frame in range(3):
            save_grid(OUT_DIR / f"electric_arc_{col}_f{frame}.vox", make_arc_segment(col, frame))
    for frame in range(3):
        save_grid(OUT_DIR / f"electric_post_glow_f{frame}.vox", make_post_glow(frame))
    print(f"Wrote electric fence models to {OUT_DIR}")


if __name__ == "__main__":
    main()
