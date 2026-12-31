"""Squirrel (CharacterDef 120). Units are GBA pixels, front is -Y, ground is Z=0.

Two actions: it sits up with its paws at the chest and blinks, and it bounds in four
drawings (landing on the forepaws, pushing off the hind feet, aloft, stretched out).
"""
from dataclasses import dataclass, replace
from math import cos, radians, sin

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import put, ramp, shade
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

GRID = (34, 48, 26)  # z, y, x voxels: the longest bound fits and the pivot stays centred
LIGHT = (0.0, -0.45, 0.89)  # no X term, so both profiles shade alike
TONES = (0.30, -0.25, -0.80)

COAT = ramp("TAN_MID", "TAN_MID", "OCHRE_SH", "BROWN_SH")
DARK = ramp("OCHRE_SH", "OCHRE_SH", "OCHRE_SH", "BROWN_SH")
SADDLE = ramp("HAT_SH", "OCHRE_SH", "OCHRE_SH", "BROWN_SH")
CREAM = ramp("HAT_SH", "HAT_SH", "TAN_MID", "OCHRE_SH")


@dataclass(frozen=True)
class Pose:
    """Joints in the (y, z) side plane; legs and tail also carry an x."""
    head: tuple
    pitch: float  # degrees, nose up positive
    trunk: tuple  # (y, z, half width, radius) from chest to rump
    fore: tuple  # per side: shoulder, elbow, paw
    hind: tuple  # per side: hip, hock, heel, toe
    tail: tuple  # (x, y, z, radius) control points, root to tip
    blink: bool = False
    ear: float = 0.0  # how far the ear tips lie back


def pair(x, *joints, spread=0.0, lag=(0.0, 0.0)):
    """Both legs of a pair; `lag` offsets the left one so they never move as a block."""
    legs = []
    for side in (-1, 1):
        dy, dz = lag if side > 0 else (0.0, 0.0)
        legs.append(tuple((side * (x + spread * i), y + dy * (i > 0), z + dz * (i > 0))
                          for i, (y, z) in enumerate(joints)))
    return tuple(legs)


SIT = Pose(
    head=(-1.7, 7.0), pitch=0.0,
    trunk=((-1.3, 4.7, 1.55, 1.5), (-0.4, 3.3, 1.95, 1.9), (0.9, 2.1, 2.0, 2.05)),
    fore=pair(1.25, (-1.5, 4.9), (-2.2, 3.5), (-3.0, 4.2), spread=-0.3),
    hind=pair(1.5, (0.7, 2.2), (-1.3, 1.9), (-0.9, 0.6), (-4.2, 0.55), spread=-0.1),
    tail=((0.3, 2.2, 1.1, 0.8), (1.2, 3.6, 2.0, 1.05), (2.6, 3.9, 4.4, 1.2), (3.2, 3.6, 6.8, 1.5),
          (3.3, 4.8, 8.1, 1.4), (3.2, 6.4, 7.6, 0.75)),
)
POSE_TABLE = {
    "idle_0": SIT,
    # Only the free tip flicks: the bend above it holds the outline the preview fits.
    "idle_1": replace(SIT, blink=True, ear=0.5, tail=SIT.tail[:-1] + ((2.6, 6.4, 6.5, 0.75),)),
    "walk_0": Pose(
        head=(-4.0, 5.1), pitch=-8.0,
        trunk=((-2.3, 4.4, 1.5, 1.5), (0.2, 5.0, 1.7, 1.7), (2.4, 5.8, 1.9, 1.75)),
        fore=pair(1.1, (-2.3, 4.0), (-2.6, 2.2), (-4.3, 0.55), lag=(0.6, 0.0)),
        hind=pair(1.5, (2.4, 5.0), (0.6, 3.6), (1.7, 2.4), (-0.4, 1.9), lag=(0.5, 0.4)),
        tail=((0.0, 3.4, 6.5, 0.9), (0.3, 4.6, 8.2, 1.15), (0.8, 4.7, 10.2, 1.4), (0.9, 5.8, 11.6, 1.45),
              (0.5, 7.4, 11.5, 0.8)),
    ),
    "walk_1": Pose(
        head=(-5.0, 8.0), pitch=10.0,
        trunk=((-3.4, 6.2, 1.45, 1.45), (-1.4, 4.3, 1.65, 1.6), (0.8, 3.0, 2.0, 1.95)),
        fore=pair(1.2, (-3.2, 5.8), (-3.2, 4.0), (-4.5, 4.4), lag=(0.4, -0.5)),
        hind=pair(1.6, (0.8, 2.8), (-1.2, 2.2), (0.9, 0.7), (-1.6, 0.55), lag=(0.7, 0.0)),
        tail=((0.0, 2.2, 2.2, 0.9), (0.6, 4.0, 2.3, 1.1), (1.4, 5.9, 3.6, 1.35), (1.9, 6.3, 6.0, 1.6),
              (1.8, 5.4, 7.8, 1.2), (1.6, 4.9, 8.9, 0.6)),
    ),
    "walk_2": Pose(
        head=(-5.0, 9.2), pitch=4.0,
        trunk=((-3.2, 8.3, 1.45, 1.45), (-0.6, 8.8, 1.65, 1.65), (1.8, 7.6, 1.9, 1.75)),
        fore=pair(1.1, (-3.0, 7.8), (-2.5, 6.0), (-3.4, 4.8), lag=(0.6, 0.6)),
        hind=pair(1.5, (1.7, 7.0), (0.8, 5.2), (2.4, 4.2), (1.7, 3.2), lag=(0.9, -0.3)),
        tail=((0.0, 2.9, 6.9, 0.9), (-0.5, 3.8, 5.0, 1.1), (-1.2, 4.9, 3.4, 1.35), (-1.7, 6.4, 3.1, 1.5),
              (-1.8, 7.5, 5.0, 0.75)),
    ),
    # Seen from the front and rear the same leap rears up: head on top, feet and tail hanging.
    "leap_0": Pose(
        head=(-3.2, 11.0), pitch=2.0,
        trunk=((-2.1, 9.3, 1.5, 1.45), (-0.9, 7.3, 1.75, 1.7), (0.6, 5.7, 1.95, 1.8)),
        fore=pair(1.0, (-2.2, 8.9), (-3.2, 7.4), (-3.9, 6.6), lag=(0.3, 0.5)),
        hind=pair(1.2, (0.4, 5.4), (-0.7, 4.0), (0.4, 2.8), (-0.8, 2.1), lag=(0.3, 0.4)),
        tail=((0.0, 1.8, 4.9, 0.9), (-0.5, 3.1, 3.3, 1.1), (-1.0, 4.6, 2.3, 1.35), (-1.6, 6.0, 2.4, 1.45),
              (-2.3, 6.6, 3.8, 0.75)),
    ),
    "walk_3": Pose(
        head=(-5.0, 8.5), pitch=-4.0,
        trunk=((-3.2, 7.9, 1.45, 1.45), (-0.8, 8.3, 1.6, 1.6), (1.6, 8.6, 1.8, 1.65)),
        fore=pair(1.1, (-3.1, 7.4), (-4.2, 5.8), (-6.2, 3.9), lag=(0.4, 0.4)),
        hind=pair(1.4, (1.6, 8.2), (2.6, 6.9), (3.9, 7.5), (5.4, 7.0), lag=(-0.5, -0.4)),
        tail=((0.0, 2.6, 9.3, 0.9), (-0.2, 4.0, 10.7, 1.15), (-0.5, 5.7, 11.5, 1.4), (-0.7, 7.2, 10.9, 1.4),
              (-0.6, 7.8, 9.0, 0.7)),
    ),
}
POSES = tuple(POSE_TABLE)
ANIMATIONS = {0: ("idle_0", "idle_1"), 1: ("walk_0", "walk_1", "walk_2", "walk_3")}
END_ON = ("walk_0", "walk_1", "leap_0", "walk_3")
DIRECTIONS = {1: (END_ON, END_ON, ANIMATIONS[1], ANIMATIONS[1])}


def spline(points, steps=6):
    """Catmull-Rom through the tail's control points, radius included."""
    p = np.array((points[0], *points, points[-1]), dtype=np.float32)
    t = np.linspace(0.0, 1.0, steps, endpoint=False)[:, None]
    curve = [0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
             for a, b, c, d in zip(p, p[1:], p[2:], p[3:], strict=False)]
    return np.vstack((*curve, p[-1:]))


def chain(x, y, z, points):
    d = np.full_like(x, 1e3)
    for a, b in zip(points, points[1:], strict=False):
        d = np.minimum(d, sd_capsule(x, y, z, *a[:3], *b[:3], a[3], b[3]))
    return d


def fur(d, material):
    return shade(d, material, t=TONES, light=LIGHT)


def paint_legs(col, grid, pose):
    for shoulder, elbow, paw in pose.fore:
        d = chain(*grid, ((*shoulder, 0.85), (*elbow, 0.7), (*paw, 0.62)))
        col = put(col, d <= 0, fur(d, DARK))
        d = sd_ellipsoid(*grid, *paw, 0.62, 0.85, 0.6)
        col = put(col, d <= 0, fur(d, CREAM))
    for hip, hock, heel, toe in pose.hind:
        d = chain(*grid, ((*hock, 0.85), (*heel, 0.65), (*toe, 0.62)))
        col = put(col, d <= 0, fur(d, DARK))
        d = chain(*grid, ((*hip, 1.35), (*hock, 1.0)))
        col = put(col, d <= 0, fur(d, COAT))
        d = sd_ellipsoid(*grid, *toe, 0.68, 0.9, 0.65)
        col = put(col, d <= 0, fur(d, CREAM))
    return col


def paint_trunk(col, grid, pose):
    x, y, z = grid
    d = None
    for cy, cz, half, r in pose.trunk:
        ball = sd_ellipsoid(x, y, z, 0.0, cy, cz, half, r, r)
        d = ball if d is None else smin(d, ball, 1.2)
    hy, hz = pose.head
    d = smin(d, sd_capsule(x, y, z, 0.0, *pose.trunk[0][:2], 0.0, hy + 0.4, hz - 0.5, 1.2, 1.2), 0.6)
    color = fur(d, COAT)
    # The sprite's back is dark while it slopes (sitting, neck) and light where it lies level,
    # so the saddle takes its tone from the way it faces. Bib and belly are cream.
    ys, zs = (np.array(v, dtype=np.float32) for v in zip(*(p[:2] for p in pose.trunk), strict=True))
    ay, az = ys[-1] - ys[0], zs[-1] - zs[0]
    above = ((z - zs.mean()) * ay - (y - ys.mean()) * az) / np.hypot(ay, az)
    color = put(color, (above > 0.75) & (np.abs(x) < 0.8), shade(d, SADDLE, t=(0.74, -0.25, -0.80), light=LIGHT))
    color = put(color, (above < -0.55) & (np.abs(x) < 1.1), fur(d, CREAM))
    return put(col, d <= 0, color)


def paint_head(col, grid, pose):
    x, y, z = grid
    c, s = cos(radians(pose.pitch)), sin(radians(pose.pitch))
    dy, dz = y - pose.head[0], z - pose.head[1]
    v, w = dy * c + dz * s, dz * c - dy * s
    side = np.abs(x)
    skull = sd_ellipsoid(x, v, w, 0, 0, 0, 2.55, 1.95, 1.75)
    muzzle = sd_ellipsoid(x, v, w, 0, -1.75, -0.55, 1.05, 1.15, 0.9)
    d = smin(skull, muzzle, 0.5)
    color = fur(d, COAT)
    color = put(color, (side < 0.8) & (v > -0.6) & (w > 0.2), fur(d, DARK))
    color = put(color, (w < -0.15) & (v < 0.3), fur(d, CREAM))
    color = put(color, (side < 0.5) & (v < -1.0), fur(d, CREAM))
    ears = sd_capsule(side, v, w, 1.25, 0.0, 1.2, 1.3, 0.2 + pose.ear, 2.9, 0.75, 0.42)
    col = put(col, d <= 0, color)
    col = put(col, ears <= 0, fur(ears, CREAM))
    col = put(col, (ears <= 0) & (v < 0.0) & (np.abs(side - 1.2) < 0.3) & (w > 1.5) & (w < 2.3), P["BROWN_MID"])
    col = put(col, (d <= 0) & (side < 0.5) & (v < -2.3) & (np.abs(w + 0.3) < 0.3), P["BROWN_MID"])
    # One bead per side set on the corner of the face, so front and profile share it.
    socket = (d <= 0) & (np.abs(side - 1.5) < 0.4) & (v < -0.8)
    eye = socket & (np.abs(w - 0.45) < 0.5)
    if pose.blink:
        col = put(col, eye, P["HAT_SH"])
        # The outer end drops a voxel: seen from above a level lid would slant into a frown.
        return put(col, socket & (np.abs(w - 0.25 + 0.5 * (side > 1.5)) < 0.2), P["BROWN_SH"])
    col = put(col, eye, P["EYE_PUPIL"])
    # A glint keeps the bead from reading as a hole against dark ground.
    return put(col, eye & (side > 1.5) & (w > 0.45), P["NG_5"])


def build(_char_name, pose_name):
    pose = POSE_TABLE[pose_name]
    nz, ny, nx = GRID
    z, y, x = np.meshgrid((np.arange(nz) + 0.5) / 2, (np.arange(ny) + 0.5 - ny / 2) / 2,
                          (np.arange(nx) + 0.5 - nx / 2) / 2, indexing="ij")
    grid = tuple(a.astype(np.float32) for a in (x, y, z))
    tail = chain(*grid, spline(pose.tail))
    col = put(np.zeros(GRID, dtype=np.uint8), tail <= 0, fur(tail, CREAM))
    col = paint_trunk(col, grid, pose)
    col = paint_legs(col, grid, pose)
    return clean_isolated(paint_head(col, grid, pose)).astype(np.uint8)
