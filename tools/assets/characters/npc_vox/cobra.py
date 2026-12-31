"""Cobras, CharacterDefs 115–119. Spline knots run from the jaw hinge to the rattle."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, Volume, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin


# Five colours per LUT, from throat to deepest scale. Gold shadows stay orange.
SCALES = {
    "cobra_purple": ramp("LAV_HI", "LAV_BASE", "CP_HI", "HOT_DEEP", "CP_SH"),
    "cobra_blue": ramp("CB_HI", "GEM_BLUE", "AZURE_MID", "AZURE_SH", "CB_SH"),
    "cobra_gold": ramp("SSJ_HI_B", "FIRE_HI", "AMBER_HI", "MF_ORANGE", "AMBER_MID"),
    "cobra_green": ramp("CELL_HI", "CG_MID", "GREEN_HI", "GREEN_MID", "GREEN_SH"),
    "cobra_red": ramp("BANDANA_HI", "BANDANA_MID", "EYE_GLOW_RED", "BANDANA_SH", "RED_SH"),
}
RATTLE = ramp("NG_2", "NG_3", "NG_4", "NG_5")


@dataclass(frozen=True)
class Pose:
    spine: tuple
    tip: tuple
    pitch: float = 0
    gape: float = 0
    tongue: tuple = ()
    closed: bool = False
    ticks: tuple = ()


_FLICK = ((0, -5.7, 0), (0, -7.52, -0.7), (0, -7.28, -4.18), (1.12, -6.95, -5.8))
_UP = ((0, -5, -0.7), (0, -7.5, -1.16), (-0.8, -8.94, -0.48))
_FORK = ((0, -4.9, -0.63), (0, -7, -1.2), (0, -8.25, -0.74), (1.1, -9.83, -0.3))
# Inverted recoil whips the tip back over the nose in world space.
_WHIP = ((0, 12.8, 26.3), (0, 13.2, 28.7), (0, 10.6, 30.3), (0, 7.8, 29.8), (0, 6.9, 28.4))
_STUB = ((0, 10.6, 18.6), (0, 12, 19.9), (0, 13.9, 20.5))

_COIL = ((2.1, -4.6, 5.3), (3.4, -0.1, 5.4), (0.8, 3.1, 4.9), (-3.6, 1.8, 4.8),
         (-3.9, -1.7, 2.6), (-2.5, -5.1, 2), (2, -5.3, 2), (5, -2, 1.94),
         (4.4, 3.4, 1.8), (0, 5.4, 1.65), (-5.1, 4.8, 2.6))
_PERCH = _COIL + ((-6.7, 4.4, 6.4), (-6.8, 4.9, 9.4))

POSES = {
    "idle_0": Pose(((0, -0.78, 16.4), (0, -3.2, 12.2), (0, -4.65, 8.8)) + _PERCH,
                   (-5.6, 3.3, 12.4), 8, tongue=_FLICK),
    "idle_1": Pose(((0, -1.45, 16.4), (0, -3.45, 12.4), (0, -4.9, 8.7)) + _PERCH,
                   (-6.9, 5.1, 13), 1),
}

# The hump moves from just behind the skull to the tail as the head lifts.
# From the front the dip comes two frames later, with a lateral tail flick.
_WAVE = (
    ((0, -6.5, 2.07), (0, -2, 6), (0, 1, 5.6), (0, 6, 1.65), (0, 9, 3.3), (0, 12, 9.3), (0, 14.5, 9.8)),
    ((0, -6.6, 2.1), (0, -3.6, 3.8), (0, 0.6, 8.6), (0, 4, 7), (0, 9.5, 1.72), (0, 14, 6.1)),
    ((0, -7, 7), (0, -6, 2.8), (0, -2, 2.2), (0, 4.2, 8.8), (0, 7.6, 7), (0, 11, 1.68), (0, 14, 3.3)),
    ((0, -8.1, 6), (0, -6, 2.35), (0, 0, 2.02), (0, 4, 3.6), (0, 9, 8), (0, 13.7, 8)),
)
_WALK = (
    Pose(((0, -9, 6.5),) + _WAVE[0], (0, 14.9, 6.4), 12),
    Pose(((0, -9, 9.3),) + _WAVE[1], (0, 14.7, 9.3), 14),
    Pose(((0, -8.2, 13.1),) + _WAVE[2], (0, 12.9, 6.5), 10),
    Pose(((0, -9, 11.6),) + _WAVE[3], (0, 14.2, 4.7), 12),
)
_FRONT = (
    Pose(((0, -9, 12.3),) + _WAVE[2][:-1] + ((0, 14, 5.4),), (0, 15.6, 8.7), 4),
    Pose(((0, -9, 8.1),) + _WAVE[3][:-1] + ((1, 13.7, 7.4),), (3.4, 15.2, 9.6), 13),
    Pose(((0, -9, 4.7), (0, -5, 2.2), (0, -1, 7.7), (0, 3, 7.4), (0, 8, 1.75),
          (0, 14, 7.2)), (0, 16, 10.1), 18),
    Pose(((0, -9, 8.8),) + _WAVE[1][:-1] + ((-1, 14, 6.8),), (-3.4, 15.4, 9.2), 8),
)

_BACK = _COIL[:-1] + ((-4.3, 5.6, 1.4), (-5.9, 6.3, 1.34))
_BOW = ((0, -3.5, 20.1), (0, 2.3, 15.1), (0, 1, 11.5), (0, -3.1, 7.7)) + _BACK
_HURT = (
    Pose(_BOW, (-6, 9.4, 2), 1, closed=True, ticks=("side", 0)),
    Pose(((0, 7.9, 22.6), (0, 1.7, 17.4), (0, -4.9, 11.4), (0, -5.7, 7.2),
          (-1, -3.9, 3.5), (-3, -1, 2), (-1, 1.4, 1.84), (2, -0.4, 1.6),
          (3.4, -3.4, 1.31), (4.6, 1.1, 1.21)), (3.6, 4.7, 1), -149, 16, _WHIP, True, ("side", 1)),
    Pose(((0, 6, 17.7), (0, 0, 17.1), (0, -6.1, 13), (0, -6, 6.3),
          (-1, -3.2, 3.5), (-4, -0.5, 2), (-1, 1.56, 1.74), (2, -0.5, 1.52),
          (3, -3.5, 1.3), (4.6, -0.5, 1.21)), (3.8, 3.2, 1), -166, 19, _STUB, True),
    Pose(_BOW, (-6, 9.4, 2), 1, closed=True),
)
_TUCK = Pose(((0, -2, 17), (0, -3.4, 12), (0, -4.6, 8.7)) + _PERCH, (-6.5, 4, 12.8), 7, closed=True)


def _rear(hinge, pitch, tongue, frame, north=False):
    tail = _COIL + ((-6, 4, 5.7), (-6.3, 4, 10.6-frame*2))
    knots = (hinge, (0, -2, 15.5), (0, -3.8, 8.8)) + tail
    return Pose(knots, (-5.7, 2, 13.2-frame*2), pitch, 22, tongue, True, ("north" if north else "south", frame))


_HIT = (_TUCK, _rear((0, -1, 23), -82, _UP, 0), _rear((0, -2, 21), -91, _FORK, 1))
_FLINCH = (
    Pose(((0, -1, 19.8), (0, -2, 13), (0, -4, 9)) + _PERCH, (-6.4, 4, 12.5), -76, 19, _UP, True),
    _rear((0, -2, 23.8), -69, _UP, 0, True),
    _rear((0, -1, 21.9), -63, (), 1, True),
    Pose(((0, -0.8, 15.8), (0, -3, 11), (0, -4.6, 8)) + _PERCH, (-7, 4.2, 12.7), 12, closed=True),
)

# Profile attack unwinds almost the entire coil into the arch, then the
# horizontal loop behind the bite. Only the last bend stays on the ground.
_STRIKE = (
    Pose(((0, 6.8, 24.9), (0, 6, 20.7), (0, -0.5, 15.6), (0, -5.6, 10.4), (0, -4.8, 5.3),
          (2, -1.6, 3), (3, 2, 1.9), (-1, 3.9, 1.78), (-4, 0, 1.64),
          (0, -3.8, 1.5), (4, -0.8, 1.29), (3, 4.7, 1.18)), (2, 7.9, 2.6), -16, 55),
    Pose(((0, -6, 16.9), (0, 0, 23.8), (0, 6.5, 25.3), (0, 9.3, 19.3),
          (0, 6.4, 12.2), (0, 1.8, 7.8), (0, 1.6, 3), (-2, 3, 1.4),
          (-3, 6, 1.2)), (-3, 9.4, 1.15), 9, 62),
    Pose(((0, -11.6, 11.6), (0, -5.7, 10.2), (0, 0, 10.5), (0, 5.2, 14.3),
          (0, 9.2, 11.3), (0, 8.5, 6.8), (0, 2, 5.2), (1, -3.6, 3.9),
          (2, -3.6, 1.08)), (2, -0.5, 1.04), 1),
    Pose(((0, -1.6, 18.6), (0, -3.8, 11), (0, -4.8, 8)) + _BACK[:-1] + ((-6.2, 5, 1.2),),
         (-5, 9.3, 1.5), 14),
)
_DIVE = (
    Pose(((0, 1, 22.6), (0, 0, 16), (0, -4.1, 9)) + _PERCH, (-6.8, 4.7, 13.1), -62, 68),
    Pose(((0, -9, 10.7), (0, -4, 15.5), (0, 2, 16), (0, 5, 10), (0, 3, 4),
          (-4, 0, 2), (-5, -4, 1.75), (-2, -7, 1.52), (2, -7, 1.2)), (5, -5.7, 1.2), 5, 62),
    Pose(((0, -13.1, 4.3), (0, -6.6, 9.4), (0, 1, 11), (0, 5, 6.7),
          (3, 3, 2), (4, -1, 1.8), (2, -4, 1.78), (-4, -3, 1.6), (-6, -5, 1.2)),
         (-4, -7, 1), 13),
    Pose(((0, -4.1, 14.3), (0, -1.6, 10.3), (0, -2.5, 6), (-3, 0, 4.3),
          (-4.2, 3.6, 2), (1, 4.6, 1.89), (5, 1, 1.9), (3, -3.2, 1.66),
          (-2, -3.2, 1.56), (-5, -4.7, 1.36), (-1, -6.3, 1.22), (2, -6, 1.18)), (5.6, -5.3, 1.28), 10),
)
_RISE = (
    Pose(((0, -0.5, 11.6), (0, -3.8, 7.1)) + _PERCH, (-5.5, 3, 12.3), -98, 9),
    Pose(((0, -7, 21.6), (-0.5, -4.3, 15.8), (-1, 0, 9), (-1, 3.7, 4.5),
          (0, 5, 2), (4.4, 3, 1.65), (5, -2, 1.35)), (3, -4, 2.5), -77, 23),
    Pose(((0, -13.6, 16.8), (0, -9, 13.8), (0, -5.5, 8.2), (-2.6, 1, 4.65),
          (-2.5, 5.6, 1.75), (2, 5.6, 1.48), (5, 2, 1.27)), (2.1, 0, 1.1), 5),
    Pose(((0, -3, 17.2), (0, -2, 11), (0, -4.6, 8.7)) + _BACK, (-6.2, 8.8, 1.7), 8),
)


def _bind(stem, frames):
    names = tuple(f"{stem}_{i}" for i in range(len(frames)))
    POSES.update(zip(names, frames, strict=True))
    return names


ANIMATIONS = {}
_IDLE = ("idle_0", "idle_1")
_SIDE = _bind("walk", _WALK)
_RECOIL = _bind("hurt", _HURT)
_BITE = _bind("strike", _STRIKE)
DIRECTIONS = {
    0: (_IDLE, ("idle_0", "idle_0"), _IDLE, _IDLE),
    1: (_bind("walk_front", _FRONT), _SIDE, _SIDE, _SIDE),
    2: (_bind("hurt_front", _HIT) + ("hurt_front_0",), _bind("hurt_back", _FLINCH), _RECOIL, _RECOIL),
    6: (_bind("strike_front", _DIVE), _bind("strike_back", _RISE), _BITE, _BITE),
}


def _spline(points):
    # Catmull-Rom interpolation keeps each ground contact on its key.
    knots = np.array((points[0], *points, points[-1]), dtype=np.float32)
    path = []
    for i in range(len(points)-1):
        a, b, c, d = knots[i:i+4]
        n = max(4, int(np.linalg.norm(c-b)*1.6))
        for t in range(n):
            u = t/n
            path.append(b + 0.5*u*(c-a + u*(2*a-5*b+4*c-d + u*(3*(b-c)+d-a))))
    return np.array([*path, knots[-1]])


def _body(model, pose, skin):
    path = _spline(pose.spine)
    lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
    arc = np.r_[0, lengths.cumsum()]
    radii = np.interp(arc, (0, 5, 13, arc[-1]-10, arc[-1]), (2.6, 2.24, 2.17, 1.77, 0.89))
    distance = np.full(model.col.shape, 100, dtype=np.float32)
    under = np.zeros_like(distance)
    along = np.zeros_like(distance)
    sz, sy, sx = model.col.shape
    _, gx, gy, gz = model.region((0, 0, 0), (sx, sy, sz))
    grid = (sx//2, sy//2, 0)
    for i, length in enumerate(lengths):
        a, b = path[i:i+2]
        # Each short segment fits in a four-pixel margin around its centre.
        ix, iy, iz = np.floor(a+b).astype(int) + grid
        region = tuple(slice(max(0, k-8), k+9) for k in (iz, iy, ix))
        x, y, z = gx[:, :, region[2]], gy[:, region[1], :], gz[region[0]]
        t = np.clip(Rig.along(x, y, z, a, b), 0, 1)
        _, dy, dz = (b-a)/length
        r = radii[i] + t*(radii[i+1]-radii[i])
        ox, oy, oz = (value - start - t*delta for value, start, delta in zip((x, y, z), a, b-a, strict=True))
        dist = np.sqrt(ox*ox + oy*oy + oz*oz) - r
        near = dist < distance[region]
        # The belly follows the pitch of the neck and lies flat in the coil.
        slope = np.clip((a[2]-2.9)/2.5, 0, 1)
        normal = (oy*dz - oz*dy)*slope - oz*(1-slope)
        if arc[i] < 16 and -0.88 < dy < 0.5 and dz <= 0:
            normal = -oy/np.sqrt(1-dy*dy)
        np.copyto(under[region], normal/r, where=near)
        np.copyto(along[region], arc[i]+t*length, where=near)
        np.minimum(distance[region], dist, out=distance[region])
    colors = shade(distance, skin[1:], t=(0.89, 0.45, -0.21), light=(0, -0.06, 1))
    # Carry the dorsal highlight up the neck even where it stands vertical.
    colors = np.where((under < -0.72) & (gz > 5.1) & (along < 24), skin[2], colors)
    seam = (along + 0.28*under) % 2.25
    belly = np.where((seam < 0.46) | (under < 0.58), skin[1], skin[0])
    # The long low waves show a fine ventral stripe along both flanks.
    edge = np.where(gz > 5, 0.27, 0.42)
    if pose in _WALK or pose in _FRONT:
        edge = np.where(gz > 1, 0.075, edge)
    model.paint(model.col, distance, np.where(under > edge, belly, colors))


def _rattle(model, pose):
    root = np.array(pose.spine[-1])
    delta = np.subtract(pose.tip, root)
    model.bar(root, pose.tip, 0.82, P["NG_5"], 0.48)
    for t, r in ((0.09, 1.14), (0.49, 1), (0.89, 0.8)):
        model.oval(root+t*delta, (r, r, r), RATTLE)


def _head(model, pose, skin):
    hinge = pose.spine[0]
    col, x, y, z = model.region(hinge, (10, 14, 14))
    u, v, h = _inv_transform(x, y, z, hinge, (pose.pitch, 0, 0), (0, 0, 0))
    a = np.abs(u)
    skull = sd_ellipsoid(u, v, h, 0, 0.5, 1.72, 4.31, 3.95, 3.05)
    cheek = sd_ellipsoid(a, v, h, 2.14, 0, 0.5, 2, 3, 2.04)
    head = smin(skull, cheek, 0.46)
    muzzle = sd_ellipsoid(u, v, h, 0, -3.24, 1.24, 2.8, 3.78, 1.64)
    head = smin(head, np.maximum(muzzle, -h), 0.55)
    brow = sd_capsule(a, v, h, 0.94, -4.35, 3.54, 2.23, -0.1, 4.33, 0.85, 1.21)
    head = smin(head, brow, 0.72)
    color = shade(head, skin[1:], t=(0.92, 0.41, -0.17), light=(0, -0.06, 1))
    color = np.where((v > 2.7) & (a < 2.36) & (h > 0.65), skin[2], color)
    stripe = (a > 2.22) & (v < 0.9) & (np.abs(h-0.8-0.14*v) < 0.43)
    color = np.where(stripe, skin[0], color)
    pits = (np.abs(a-1.07) < 0.37) & (v < -5.75) & (h > 1.75)
    model.paint(col, head, np.where(pits, skin[4], color))

    socket = sd_ellipsoid(a, v, h, 1.95, -3.58, 2.89, 1.32, 1.39, 1.24)
    side = (a-1.95)*0.75 + (v+3.58)*0.67
    line = h-2.99-0.18*side
    eye = (np.abs(side) < 1.09) & (np.abs(line) < 0.99)
    iris = np.where(line > 0.06, P["EYE_GLOW_RED"], P["BANDANA_SH"])
    pupil = ((side < 0.17) & (line < 0.16)) | ((v < -4.13) & (line < -0.07))
    iris = np.where(pupil, P["EYE_PUPIL"], iris)
    if pose.closed:
        iris = np.where(np.abs(line) < 0.32, skin[4], skin[2])
    model.paint(col, socket, np.where(eye, iris, skin[4] if not pose.closed else skin[3]))

    _, j, k = _inv_transform(x, y, z, hinge, (pose.pitch+pose.gape, 0, 0), (0, 0, 0))
    _jaw(model, pose, skin, col, u, v, h, j, k)


def _jaw(model, pose, skin, col, u, v, h, j, k):
    a = np.abs(u)
    jaw = sd_ellipsoid(u, j, k, 0, -3.22, -0.43, 2.81, 3.47, 1.04)
    if pose.gape:
        throat = sd_ellipsoid(u, v, h, 0, -2.35, -0.56, 1.96, 1.23, 1.34)
        model.paint(col, throat, P["RED_SH"])
        if pose.gape >= 45:
            # Stretch red lining between the two jaws, leaving the fangs clear.
            lining = np.maximum.reduce(np.broadcast_arrays(h-0.18, -k-0.18, a-1.94,
                                                           np.hypot(v, h)-4.5))
            model.paint(col, lining, np.where(a > 1.44, P["RED_MID"], P["RED_SH"]))
        model.paint(col, jaw, np.where(k > -0.18, P["RED_MID"], skin[2]))
        tongue = sd_ellipsoid(u, j, k, 0, -4.17, 0.43, 1.57, 2.1, 0.39)
        model.paint(col, tongue, P["BANDANA_SH"])
        lower = sd_capsule(a, j, k, 1.35, -5.99, -0.34, 1.42, -6.17, 0.98, 0.53, 0.35)
        model.paint(col, lower, P["NG_1"])
    else:
        model.paint(col, jaw, np.where(k > -0.43, skin[4], skin[2]))
    tooth = sd_capsule(a, v, h, 1.36, -6.17, 0.64, 1.45, -6.49, -1.49, 0.57, 0.35)
    model.paint(col, tooth, P["WHITE_HI"])
    for start, stop in zip(pose.tongue[:-1], pose.tongue[1:], strict=True):
        if pose.tongue in (_WHIP, _STUB):
            model.bar(start, stop, 0.48, P["BANDANA_DEEP"])
        else:
            cross = u if pose.tongue == _UP else a
            model.paint(col, sd_capsule(cross, v, h, *start, *stop, 0.47), P["BANDANA_SH"])


def _ticks(model, side, frame):
    # The profile's second hit leaves three pinpricks at the original blow.
    center = {"side": (0, -11.1, 23.6), "south": (-6.6, -1, 26), "north": (6.6, -1, 26)}[side]
    direction = {"side": (0, 1, 0), "south": (1, 0, 0), "north": (-1, 0, 0)}[side]
    for across, up in ((-1.6, 0), (0, 2.6), (2.1, 4.1)):
        offset = np.multiply(direction, across) + (0, 0, up)
        origin = np.add(center, offset)
        outward = np.multiply(direction, across-2.5) + (0, 0, up)
        model.bar(origin, origin + outward*(0 if frame else 0.35), 0.56, P["WHITE_HI"])


def build(char_name, pose_name):
    pose = POSES[pose_name]
    model = Volume((72, 100, 44))
    skin = SCALES[char_name]
    _body(model, pose, skin)
    _rattle(model, pose)
    _head(model, pose, skin)
    if pose.ticks:
        _ticks(model, *pose.ticks)
    return clean_isolated(model.col)
