#!/usr/bin/env python3
"""Generate sandstone spires and the canopy-mask model for the destroyed lab (area 8/47).

Run from the repository root:
  python3 tools/assets/props/make_lab_debris.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
from voxlib import RgbGrid, h3, write_vox, write_vox_list

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT = os.path.join(ROOT, "assets", "models", "props", "lab_debris")

# Wasteland sandstone rock cluster palette (warmed to match sandstone_boulder & cliffs)
ROCK_HI = (238, 178, 118)
ROCK_LT = (206, 134, 78)
ROCK_MID = (182, 102, 46)
ROCK_OCHRE = (152, 82, 34)
ROCK_DK = (116, 58, 22)
ROCK_DEEP = (86, 40, 12)
ROCK_CREV = (54, 26, 10)



def grid(sx, sy, sz):
    return RgbGrid(sx, sy, sz, )


def build_rock_cluster():
    """Build sandstone spires matching the 3-row blocked base without overhanging behind walkers."""
    W, D, H = 62, 34, 48
    g = grid(W, D, H)

    def paint_rock(x, y, z, cx, cy, rx, top_z):
        """Sandstone shading: bright warm NW-top highlight, striated vertical flutes, deep crevices."""
        nx = (x - cx) / max(rx, 1.0)
        ny = (y - cy) / max(rx, 1.0)
        nz = (z / max(top_z, 1.0))
        # Vertical sandstone fluting
        ang = math.atan2(ny, nx)
        flute = 0.08 * math.sin(ang * 7.0 + h3(int(cx), int(cy), 0, 2) * 6.0)
        grain = (h3(x, y, z, 11) - 0.5) * 0.14
        # Top-front-west light score (tuned so warm sandstone tones dominate, highlights on crests)
        lit = -0.48 * nx - 0.22 * ny + 0.52 * nz + flute + grain
        if lit > 0.78:
            return ROCK_HI
        if lit > 0.45:
            return ROCK_LT
        if lit > 0.12:
            return ROCK_MID
        if lit > -0.18:
            return ROCK_OCHRE
        if lit > -0.45:
            return ROCK_DK
        if lit > -0.70:
            return ROCK_DEEP
        return ROCK_CREV

    def add_spire(cx, cy, rx, ry, height, seed):
        for z in range(height):
            t = z / max(height - 1.0, 1.0)
            # Taper gently up the shaft, then round smoothly into a dome cap above t=0.68
            if t < 0.68:
                k = 1.0 - 0.20 * t
            else:
                u = (t - 0.68) / 0.32
                k = 0.864 * math.sqrt(max(0.0, 1.0 - u * u))
            cur_rx = max(1.0, rx * k)
            cur_ry = max(1.0, ry * k)
            for y in range(int(cy - cur_ry) - 2, int(cy + cur_ry) + 3):
                for x in range(int(cx - cur_rx) - 2, int(cx + cur_rx) + 3):
                    ang = math.atan2(y - cy, x - cx)
                    wobble = 1.0 + 0.09 * math.sin(ang * 5.0 + seed) + 0.06 * math.cos(ang * 3.0 - t * 4.0)
                    d = ((x - cx) / (cur_rx * wobble)) ** 2 + ((y - cy) / (cur_ry * wobble)) ** 2
                    if d <= 1.0:
                        g.set(x, y, z, paint_rock(x, y, z, cx, cy, cur_rx, height))

    def add_boulder(cx, cy, rx, ry, rz, z_base, seed):
        for z in range(z_base, z_base + int(rz) + 2):
            dz = (z - z_base) / max(rz, 1.0)
            if dz > 1.05:
                continue
            for y in range(int(cy - ry) - 2, int(cy + ry) + 3):
                for x in range(int(cx - rx) - 2, int(cx + rx) + 3):
                    dx = (x - cx) / max(rx, 1.0)
                    dy = (y - cy) / max(ry, 1.0)
                    ang = math.atan2(dy, dx)
                    wob = 1.0 + 0.08 * math.sin(ang * 4.0 + seed) + 0.05 * math.cos(dz * 5.0 + seed)
                    d = (dx / wob) ** 2 + (dy / wob) ** 2 + (dz / wob) ** 2
                    if d <= 1.0:
                        g.set(x, y, z, paint_rock(x, y, z, cx, cy, rx, z_base + rz))

    # Three iconic vertical sandstone spires (back-center tallest, west-mid, east-lower)
    add_spire(27.0, 21.0, 11.5, 9.5, 47, 1.0)    # Central main spire
    add_spire(14.5, 17.5, 8.8, 7.8, 35, 2.7)     # West-front spire
    add_spire(42.5, 19.0, 8.2, 7.2, 29, 4.3)     # East spire
    add_spire(35.0, 22.0, 7.0, 6.2, 23, 5.9)     # Back-east buttress spire

    # Ring of chunky rounded boulders & rubble piled around the base (matches 2D!)
    boulders = [
        (31.0, 11.0, 10.5, 7.8, 12.5, 0, 1.2),   # Big front-center boulder
        (19.0, 10.0, 8.2, 6.8, 10.5, 0, 2.4),    # Front-west boulder
        (44.0, 11.5, 8.8, 7.2, 11.0, 0, 3.6),    # Front-east boulder
        (8.0, 13.5, 7.2, 6.4, 9.5, 0, 4.8),      # Far-west basal boulder
        (53.5, 14.0, 7.4, 6.6, 9.0, 0, 5.5),     # Far-east basal boulder
        (13.0, 7.5, 5.6, 5.2, 6.5, 0, 6.1),      # SW small stone
        (25.0, 6.5, 5.2, 4.8, 5.8, 0, 7.3),      # South small stone
        (38.5, 7.0, 5.8, 5.0, 6.4, 0, 8.2),      # SE small stone
        (50.0, 8.5, 5.2, 4.8, 5.5, 0, 9.4),      # Far SE pebble
        (6.5, 21.0, 6.4, 5.8, 8.5, 0, 10.1),     # NW side boulder
        (51.5, 22.0, 6.8, 6.0, 8.8, 0, 11.3),    # NE side boulder
        (22.0, 26.5, 8.5, 6.2, 10.0, 0, 12.0),   # North rear mound west
        (36.0, 26.5, 8.5, 6.2, 10.0, 0, 13.5),   # North rear mound east
        # Mid-height shoulder stones wedged between spires
        (21.5, 15.5, 6.2, 5.5, 8.5, 9, 14.2),
        (36.5, 15.0, 6.5, 5.5, 9.0, 8, 15.4),
    ]
    for b in boulders:
        add_boulder(*b)
    return g


MODELS = (
    ("lab_rock_cluster.vox", build_rock_cluster),
)


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, build in MODELS:
        sx, sy, sz, data, pal = build().done()
        n = write_vox(os.path.join(OUT, name), sx, sy, sz, data, pal)
        print(f"{name:32s} {sx:2d}x{sy:2d}x{sz:2d}  {n:6d} voxels  {len(pal):3d} colors")
    # Empty 0-voxel suppression mask for the time machine's 2D BG0 canopy
    mask_path = os.path.join(OUT, "time_machine_glass_hidden.vox")
    write_vox_list(mask_path, 1, 1, 1, [], [])
    print(f"{'time_machine_glass_hidden.vox':32s}  1x 1x 1       0 voxels (suppression mask)")


if __name__ == "__main__":
    main()
