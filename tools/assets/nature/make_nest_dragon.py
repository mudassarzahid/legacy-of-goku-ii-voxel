#!/usr/bin/env python3
"""Generate the sleeping mother dinosaur on the egg nest mesa (map 8/59).

Writes assets/models/nature/nest_dragon.vox at 1 voxel per GBA pixel.

Run from the repository root:
  python3 tools/assets/nature/make_nest_dragon.py
"""
import os
import sys

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_TOOLS = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(os.path.dirname(ASSETS_TOOLS))
sys.path.insert(0, os.path.join(ASSETS_TOOLS, "lib"))
sys.path.insert(0, os.path.join(ASSETS_TOOLS, "characters"))

from playable_vox.vox_io import (  # noqa: E402
    clean_isolated,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sdf_light_and_crease,
    smin,
    write_vox,
)

X_PX0, X_PX1 = 1188, 1436  # footprint art px (west, east)
R_PX0, R_PX1 = 88, 224     # footprint art px rows (north, south)
SX, SY, SZ = X_PX1 - X_PX0, R_PX1 - R_PX0, 64

# Sampled from the 2D art (noon, unfaded palette); colour index i is entry i - 1.
PALETTE = [
    (202, 120, 52),   # 1 lit hide
    (153, 93, 46),    # 2 hide
    (110, 64, 33),    # 3 shaded hide
    (72, 40, 20),     # 4 deep crease
    (225, 148, 93),   # 5 back spot
    (240, 182, 128),  # 6 lit back spot
    (218, 167, 116),  # 7 throat / belly
    (46, 38, 46),     # 8 claw
    (244, 242, 232),  # 9 eye white
    (26, 20, 28),     # 10 pupil, nostril
    (92, 52, 26),     # 11 mouth line
]


def grid():
    """Tile-unit coordinates (x east, r footprint row growing south, z up) per voxel."""
    vz, vy, vx = np.meshgrid(np.arange(SZ, dtype=np.float32), np.arange(SY, dtype=np.float32),
                             np.arange(SX, dtype=np.float32), indexing="ij")
    x = (X_PX0 + vx + 0.5) / 8.0
    r = (R_PX1 - vy - 0.5) / 8.0
    z = (vz + 0.5) / 8.0
    return x, r, z


def build():
    x, r, z = grid()

    # Body mound: lying on its belly, back ~6.6 tiles up, haunches either side.
    body = sd_ellipsoid(x, r, z, 165.5, 16.0, 1.2, 8.6, 4.3, 5.4)
    haunch_w = sd_ellipsoid(x, r, z, 157.6, 16.8, 1.4, 3.2, 3.2, 3.4)
    haunch_e = sd_ellipsoid(x, r, z, 173.2, 16.2, 1.4, 3.0, 3.0, 3.2)
    d = smin(body, np.minimum(haunch_w, haunch_e), 0.8)

    # Forelegs folded forward behind the eggs, paws flat on the rock.
    paws = np.full_like(x, 1e6)
    claws = np.full_like(x, 1e6)
    for px in (161.0, 167.4):
        arm = sd_capsule(x, r, z, px, 18.4, 2.4, px, 21.0, 0.7, 1.25, 0.95)
        paw = sd_ellipsoid(x, r, z, px, 21.4, 0.45, 1.35, 1.05, 0.55)
        paws = np.minimum(paws, smin(arm, paw, 0.4))
        for cx in (-0.7, 0.0, 0.7):
            claws = np.minimum(claws, sd_capsule(x, r, z, px + cx, 22.0, 0.45, px + cx * 1.1, 22.6, 0.2, 0.32, 0.18))
    d = smin(d, paws, 0.5)

    # Neck from the body's east front, round the east side, to the head at the front.
    neck = sd_bezier_spike(x, r, z, (172.6, 18.0, 3.0), (177.4, 21.4, 2.0), (172.4, 24.4, 1.25),
                           2.2, 1.7, 1.35, steps=14)
    # Head resting on the rock, snout to the west (towards the eggs).
    skull = sd_ellipsoid(x, r, z, 170.0, 24.6, 1.35, 2.5, 1.65, 1.35)
    snout = sd_capsule(x, r, z, 168.6, 24.8, 1.15, 164.6, 25.0, 0.9, 1.35, 0.95)
    brow = sd_ellipsoid(x, r, z, 168.9, 24.6, 2.0, 1.3, 1.2, 0.75)
    head = smin(smin(skull, snout, 0.6), brow, 0.4)
    d = smin(d, smin(neck, head, 0.6), 0.7)

    # Tail from the west haunch, round the west and along the front of the nest.
    tail_a = sd_bezier_spike(x, r, z, (156.0, 15.0, 1.9), (150.6, 17.2, 1.3), (151.2, 23.0, 0.95),
                             2.1, 1.75, 1.45, steps=14)
    tail_b = sd_bezier_spike(x, r, z, (151.2, 23.0, 0.95), (152.0, 27.0, 0.75), (161.6, 27.0, 0.45),
                             1.45, 1.05, 0.35, steps=16)
    d = smin(d, smin(tail_a, tail_b, 0.3), 0.7)

    d = np.where(z < 0.0, 1e6, d)
    solid = d <= 0.0
    ndl, curv = sdf_light_and_crease(d)
    shade = ndl + 0.5 * np.clip(curv, -0.4, 0.3)
    col = np.full(d.shape, 2, dtype=np.uint8)
    col = np.where(shade >= 0.40, 1, col)
    col = np.where(shade < -0.05, 3, col)
    col = np.where(shade < -0.45, 4, col)

    # Pale spots over the back, haunches, neck and tail (the art's dappled hide).
    rng = np.random.default_rng(183)
    spots = np.zeros(d.shape, dtype=bool)
    for _ in range(46):
        sx = rng.uniform(150.5, 178.0)
        sr = rng.uniform(12.0, 24.5)
        rad = rng.uniform(0.45, 0.85)
        spots |= (x - sx) ** 2 + (r - sr) ** 2 < rad * rad
    up = z > 1.9
    col = np.where(solid & spots & up & (col <= 2), np.where(col == 1, 6, 5), col)

    # Pale throat and jaw underside on the camera (south) side.
    throat = (neck < 0.3) | (head < 0.3)
    col = np.where(solid & throat & (z < 1.0) & (shade > -0.45), 7, col)

    col = np.where(solid, col, 0).astype(np.uint8)
    col = np.where((claws <= 0.0) & (z >= 0.0), 8, col).astype(np.uint8)

    # Eye on the head's south flank (the side the 2D view shows), nostril and mouth.
    eye = (x - 168.5) ** 2 / 0.30 + (r - 25.9) ** 2 / 0.9 + (z - 1.75) ** 2 / 0.12 < 1.0
    pupil = (x - 168.3) ** 2 / 0.08 + (r - 26.1) ** 2 / 0.9 + (z - 1.72) ** 2 / 0.06 < 1.0
    nostril = (x - 165.0) ** 2 / 0.05 + (r - 25.6) ** 2 / 0.6 + (z - 1.45) ** 2 / 0.04 < 1.0
    mouth = (np.abs(z - 0.62) < 0.07) & (x < 168.8) & (r > 25.0) & solid & (head <= 0.0)
    col = np.where(solid & eye, 9, col)
    col = np.where(solid & pupil, 10, col)
    col = np.where(solid & nostril, 10, col)
    col = np.where(mouth, 11, col)
    return clean_isolated(col.astype(np.uint8))


def main():
    col = build()
    out = os.path.join(REPO_ROOT, "assets", "models", "nature", "nest_dragon.vox")
    write_vox(out, col, PALETTE)
    print(f"wrote {os.path.relpath(out, REPO_ROOT)} {SX}x{SY}x{SZ}, {int(np.count_nonzero(col))} voxels")


if __name__ == "__main__":
    main()
