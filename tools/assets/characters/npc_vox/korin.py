"""Master Korin (CharacterDef 75), the white cat sage, in GBA pixels facing -Y.

The ROM draws one still frame per direction. His right (-X) carries the walking
stick in front, the club's shaft across the back and the curled tail.
"""
from dataclasses import dataclass
import math

import numpy as np

from npc_vox import girls_bob
from npc_vox.palette import P
from npc_vox.sculpt_kit import put, ramp, shade
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

# Centred light: a side light would split the white head into a pale and a dark half.
LIGHT = (0.0, -0.30, 0.95)
FUR = ramp("WHITE_HI", "WHITE_HI", "NG_1", "BOAR_GREY")
WOOD = ramp("OCHRE_MID", "TAN_MID", "SKIN_W_SHADE", "OCHRE_SH")
GRID = (44, 44, 60)  # half pixels

# Outlines as (height, half width, front, back): a rice-ball head whose forehead
# slopes back to the ears, on a pear body.
HEAD = ((9.0, 3.6, -2.4, 3.4), (9.8, 6.3, -4.1, 4.6), (11.2, 7.5, -4.9, 5.4), (12.8, 7.5, -4.8, 5.5),
        (14.4, 6.8, -3.8, 5.2), (16.0, 5.7, -2.4, 4.6), (17.2, 4.5, -1.2, 3.8), (18.2, 2.8, 0.0, 2.8),
        (18.8, 0.6, 0.8, 1.6))
BODY = ((0.0, 5.0, -2.9, 4.9), (2.0, 5.9, -3.7, 5.3), (4.0, 5.7, -3.9, 5.2), (6.0, 5.1, -3.6, 4.8),
        (8.0, 4.5, -3.0, 4.2), (10.0, 3.8, -2.4, 3.6))


@dataclass(frozen=True)
class Pose:
    nod: float = 0.0
    ear: float = 0.0
    breath: float = 0.0
    tail: float = 0.0


# The stick, club, left arm and paws set the bounds and never move, so breathing,
# the nod, an ear flick and the tail tip stay inside a constant box.
POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(nod=0.5, ear=1.0, breath=1.0, tail=1.0),
}

BY_CID = {
    75: (
        {0: ("idle_0", "idle_1")},
        None,
        # His animation 4 stores the startled blonde girl of CharacterDef 152, pixel for pixel.
        {4: ("humanoid", "girl_bob_blonde", girls_bob.DIRECTIONS[4])},
    ),
}


def _grid():
    sx, sy, sz = GRID
    xs, ys = ((np.arange(n, dtype=np.float32) + 0.5 - n / 2.0) * 0.5 for n in (sx, sy))
    z, y, x = np.meshgrid((np.arange(sz, dtype=np.float32) + 0.5) * 0.5, ys, xs, indexing="ij")
    return x, y, z


def _loft(x, y, z, outline, swell=0.0):
    """Signed distance (approximate) to elliptic slices through a smoothed outline."""
    keys = np.array(outline)
    fine = np.arange(keys[0, 0] - 1.0, keys[-1, 0] + 1.0, 0.1)
    kernel = np.hanning(13) / np.hanning(13).sum()
    w, front, back = (
        np.interp(z, fine, np.convolve(np.pad(np.interp(fine, keys[:, 0], keys[:, i]), 6, "edge"), kernel, "valid"))
        for i in (1, 2, 3))
    front = front - swell * np.exp(-((z - 4.5) / 2.4) ** 2)
    depth = (back - front) / 2
    r = np.sqrt((x / w) ** 2 + ((y - (front + back) / 2) / depth) ** 2 + 1e-9)
    side = (r - 1.0) * np.minimum(w, depth)
    return np.maximum(side, np.maximum(keys[0, 0] - z, z - keys[-1, 0]))


def _bar(x, y, z, *points, r):
    """Union of tapered capsules through the points."""
    return np.minimum.reduce([sd_capsule(x, y, z, *a, *b, ra, rb) for a, b, ra, rb in
                              zip(points, points[1:], r, r[1:], strict=False)])


def _wood(x, y, z, col):
    stick = _bar(x, y, z, (-5.9, -7.0, 0.0), (-4.9, -6.2, 4.4), (-3.5, -5.0, 9.3), r=(0.72, 0.76, 0.86))
    stick = np.maximum(stick, -z)
    shaft = _bar(x, y, z, (-0.4, 4.8, 18.5), (-3.3, 6.0, 12.0), (-5.0, 6.1, 6.5), (-5.5, 6.0, 2.0),
                 r=(1.15, 1.0, 0.95, 0.95))
    club = _bar(x, y, z, (0.8, 4.2, 18.2), (-0.4, 3.9, 21.6), (-1.3, 3.6, 23.6), r=(1.9, 2.75, 2.3))
    stub = _bar(x, y, z, (0.9, 4.6, 19.2), (2.2, 6.3, 16.6), r=(1.5, 0.95))
    club = smin(smin(club, stub, 0.5), shaft, 0.5)
    for d in (stick, club):
        tone = shade(d, WOOD, t=(0.25, -0.3, -0.7), light=(-0.3, -0.1, 0.95), curv_k=0.5)
        # Long grain that leans with the club, so it reads as carved rather than striped.
        grain = np.sin(2.6 * (x + 0.35 * z) + 0.8 * np.sin(0.5 * z))
        tone = put(tone, (grain > 0.8) & (tone != WOOD[0]), WOOD[3])
        col = put(col, d <= 0, tone)
    return col


def _body(x, y, z, p, col):
    trunk = _loft(x, y, z, BODY, swell=0.7 * p.breath)
    ax = np.abs(x)
    haunch = sd_ellipsoid(ax, y, z, 4.0, 0.9, 2.7, 2.7, 3.7, 2.8)
    foot = sd_capsule(ax, y, z, 2.9, -1.5, 1.2, 3.0, -4.6, 1.2, 1.35, 1.5)
    tip = p.tail
    tail = _bar(x, y, z, (0.0, 5.0, 1.6), (-3.6, 6.6, 1.5), (-6.3, 5.0, 1.5), (-6.9, 2.6, 1.7),
                (-6.8 + 0.3 * tip, 1.0, 2.4 + 1.1 * tip), r=(1.5, 1.5, 1.45, 1.35, 1.15))
    right = _bar(x, y, z, (-4.2, 0.4, 8.1), (-6.1, -1.7, 6.9), (-4.6, -5.1, 6.7), r=(1.6, 1.5, 1.4))
    left = _bar(x, y, z, (4.3, 0.5, 8.1), (6.2, 0.2, 6.7), (6.2, -1.0, 5.2), r=(1.6, 1.5, 1.45))
    limbs = np.minimum.reduce([foot, tail, right, left])
    fur = np.maximum(smin(smin(trunk, haunch, 0.8), limbs, 0.25), -z)
    tone = shade(fur, FUR, t=(0.2, -0.45, -0.8), light=LIGHT, curv_k=0.8)
    # Three toes, and the drawing's dark seams where limbs lie against the trunk.
    tone = put(tone, (foot < 0.3) & (y < -5.0) & (z < 2.0) & (np.abs(np.abs(ax - 3.0) - 0.75) < 0.2), P["BOAR_GREY"])
    seam = (np.minimum.reduce([foot, right, left, tail]) < 0.55) & (np.minimum(trunk, haunch) < 0.35) & (limbs > -0.2)
    tone = put(tone, seam, P["BOAR_GREY"])
    # The head's shadow separates it from the body all the way round.
    tone = put(tone, (z > 8.0) & (trunk > -0.6), P["NG_3"])
    return put(col, fur <= 0, tone)


def _head(x, y, z, p, col):
    # Whole voxels: turning the head would redraw the thin eye lines and change his expression.
    y, z = y + p.nod, z + p.nod
    ax = np.abs(x)
    muzzle = sd_ellipsoid(ax, y, z, 0.9, -4.5, 11.9, 1.7, 1.5, 1.25)
    skull = smin(_loft(x, y, z, HEAD), muzzle, 0.7)
    ear, inner = np.full_like(x, 1e3), np.zeros(x.shape, dtype=bool)
    for side, flick in ((-1, 0.0), (1, p.ear)):
        t = np.clip((z - 15.4) / (4.6 - 0.8 * flick), 0.0, 1.0)
        u = np.abs(side * x - 3.7 - (0.3 + 1.2 * flick) * t) - 2.5 * (1.0 - t)
        v = y + 0.5 - (0.9 + 0.9 * flick) * t
        plate = np.maximum(np.maximum(u * 0.85, np.abs(v) - 1.1 + 0.5 * t), np.maximum(15.4 - z, z - 20.4))
        ear = np.minimum(ear, plate)
        inner |= (u < -0.75) & (v < 0.0) & (plate < 0.3) & (z > 16.0)
    fur = smin(skull, ear, 0.3)
    tone = shade(fur, FUR, t=(0.2, -0.5, -0.85), light=LIGHT, curv_k=0.5)
    tone = put(tone, z < 9.6, P["NG_3"])
    tone = put(tone, inner, P["SNOUT_MID"])

    front = y < -1.5
    nose = front & (y < -4.4) & (ax < 1.5) & (z > 12.0) & (z < 13.0)
    tone = put(tone, nose | (front & (ax < 0.5) & (z > 11.0) & (z < 12.1)), P["SNOUT_MID"])
    tone = put(tone, nose & (ax < 0.5), P["PINK_SH"])
    # As drawn: a dark level lid three pixels wide whose ends soften and droop, so he looks content.
    lid = 14.25 - 0.5 * ((ax < 1.9).astype(int) + (ax < 1.4) + (ax > 4.1))
    line = front & (ax > 1.0) & (ax < 4.6) & (np.abs(z - lid) < 0.2)
    tone = put(tone, line, P["NG_3"])
    tone = put(tone, line & (ax > 1.4) & (ax < 4.1), P["NG_4"])
    return put(col, fur <= 0, tone)


def _crop(col):
    """Trim the margin, keeping the body axis in the centre of the grid."""
    _, ys, xs = np.nonzero(col)
    top = np.nonzero(col.any(axis=(1, 2)))[0][-1] + 2
    half = [math.ceil(np.abs(v + 0.5 - n / 2).max()) + 1 for v, n in ((ys, col.shape[1]), (xs, col.shape[2]))]
    y, x = (slice(max(0, n // 2 - h), n // 2 + h) for h, n in zip(half, col.shape[1:], strict=True))
    return np.ascontiguousarray(col[:top, y, x])


def build(char_name, pose_name):
    assert char_name == "korin"
    pose = POSES[pose_name]
    x, y, z = _grid()
    col = _wood(x, y, z, np.zeros(x.shape, dtype=np.uint8))
    col = _body(x, y, z, pose, col)
    return _crop(clean_isolated(_head(x, y, z, pose, col)))
