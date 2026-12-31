"""Small orange cat (CharacterDef 26) in GBA pixels, facing -Y, sitting (anim 0) and walking (anim 1)."""
from dataclasses import dataclass, replace
from math import cos, radians, sin

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import put, ramp, shade
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

GRID = (36, 42, 36)  # z, y, x voxels; pivot stays centred on the feet
# Light straight from above with a gentle +Y tilt so left/right shade symmetrically and the
# back stays vibrant tangerine under the renderer's rear-face darkening.
LIGHT = (0.0, 0.08, 0.997)
TONES = (0.64, -0.40, -0.80)

# BOOT_HI (248,122,14) matches the sprite's luminous #ff7300 orange; GI_ORG_HI glints the crown.
FUR = ramp("GI_ORG_HI", "BOOT_HI", "GI_ORG_MID", "BOOT_SH")
STRIPE = ramp("GI_ORG_SH", "BOOT_SH", "BOOT_SH", "AMBER_DEEP")
TIP = ramp("SNOUT_MID", "SNOUT_MID", "SNOUT_HI", "SNOUT_SH")


@dataclass(frozen=True)
class Pose:
    sitting: bool
    head: tuple  # (y, z) centre
    pitch: float  # degrees, nose up positive
    trunk: tuple  # (y, z, rx, ry, rz) blobs from chest to rump
    fore: tuple  # per side (right -X, left +X): (shoulder, elbow, paw)
    hind: tuple  # per side (right -X, left +X): (hip, hock, paw)
    tail: tuple  # (x, y, z, r) piecewise control points, root to tip
    blink: bool = False
    ear_tilt: float = 0.0
    tip_pink: bool = False


def _walk_legs(shoulder_z, hip_z, fr, fl, hr, hl, scale_y=1.0):
    """Build (right -X, left +X) fore and hind leg chains from (y, lift) paw targets."""
    fore = []
    for side, (py, lift) in ((-1, fr), (1, fl)):
        x = side * 1.42
        sy = -3.0 * scale_y
        py_s = py * scale_y
        ey = 0.55 * sy + 0.45 * py_s + 0.45
        ez = 0.50 * (shoulder_z + lift + 0.55)
        fore.append(((side * 1.3, sy, shoulder_z), (x, ey, ez), (x, py_s, lift + 0.55)))
    hind = []
    for side, (py, lift) in ((-1, hr), (1, hl)):
        x = side * 1.48
        hy = 3.6 * scale_y
        py_s = py * scale_y
        ky = 0.45 * hy + 0.55 * py_s + 0.8
        kz = 0.48 * (hip_z + lift + 0.55)
        hind.append(((side * 1.35, hy, hip_z), (x, ky, kz), (x, py_s, lift + 0.55)))
    return tuple(fore), tuple(hind)


# Sitting tail curves out to the cat's left (+X) and behind (+Y) at eye height so it reads
# on the same side of the body from south, north, west and east without over-rising in east.
SIT_TAIL = (
    (0.4, 2.4, 1.30, 0.72),
    (2.1, 3.4, 1.15, 0.68),
    (4.0, 4.7, 1.50, 0.65),
    (5.2, 5.6, 2.65, 0.63),
    (5.5, 5.9, 4.15, 0.60),
    (5.2, 5.7, 5.35, 0.55),
    (4.6, 5.2, 6.10, 0.49),
)
# Only the free tip curls smoothly inward on blink; pts[0..4] hold the exact max X/Y
# so the idle bounding box, centre and radius stay identical (0% framing shift).
SIT_TAIL_BLINK = SIT_TAIL[:5] + (
    (4.9, 5.4, 5.20, 0.55),
    (4.2, 4.7, 5.70, 0.49),
)

SIT = Pose(
    sitting=True,
    head=(-0.9, 6.55),
    pitch=-2.0,
    trunk=(
        (-1.1, 4.25, 2.55, 2.1, 2.1),
        (0.1, 3.10, 2.85, 2.5, 2.4),
        (1.3, 2.10, 2.95, 2.4, 2.1),
    ),
    fore=(
        ((-1.15, -1.65, 4.05), (-1.15, -2.25, 2.1), (-1.15, -2.5, 0.58)),
        ((1.15, -1.65, 4.05), (1.15, -2.25, 2.1), (1.15, -2.5, 0.58)),
    ),
    hind=(
        ((-2.3, 1.25, 2.35), (-2.6, 0.55, 1.25), (-2.5, -0.75, 0.58)),
        ((2.3, 1.25, 2.35), (2.6, 0.55, 1.25), (2.5, -0.75, 0.58)),
    ),
    tail=SIT_TAIL,
    tip_pink=True,
)


def _walk_pose(bob, fr, fl, hr, hl, tail, pitch=-2.0, compact=False):
    sc = 0.85 if compact else 1.0
    fore, hind = _walk_legs(3.85 + bob, 3.95 + bob, fr=fr, fl=fl, hr=hr, hl=hl, scale_y=sc)
    return Pose(
        sitting=False,
        head=(-4.7 * sc, 5.75 + bob),
        pitch=pitch,
        trunk=(
            (-2.8 * sc, 4.2 + bob, 2.32, 2.2 * sc, 2.0),
            (0.4 * sc, 4.25 + bob, 2.42, 2.6 * sc, 2.04),
            (3.3 * sc, 4.3 + bob, 2.42, 2.2 * sc, 2.02),
        ),
        fore=fore,
        hind=hind,
        tail=tail,
        tip_pink=False,
    )


def _mirror_legs(p):
    """Mirror leg X targets for east view so the foreground stride matches west."""
    def swap(pair):
        return tuple(tuple((-x, y, z) for x, y, z in leg) for leg in pair[::-1])
    return replace(p, fore=swap(p.fore), hind=swap(p.hind))


def _walk_tail(bob, sway, style):
    """Raised walking tail; front/back compensate for the 30-deg camera foreshortening."""
    if style == "front":
        return (
            (0.0, 4.6, 4.5 + bob, 0.70),
            (0.25 * sway, 5.5, 5.8 + bob, 0.62),
            (0.55 * sway, 5.7, 7.2 + bob, 0.58),
            (0.85 * sway, 5.4, 8.5 + bob, 0.54),
            (sway, 4.9, 9.5 + bob, 0.48),
        )
    if style == "back":
        # Compact stance + tail arching gently forward clears the ears clearly from behind.
        return (
            (0.0, 3.8, 4.6 + bob, 0.70),
            (0.20 * sway, 4.1, 7.0 + bob, 0.64),
            (0.55 * sway, 3.5, 9.9 + bob, 0.60),
            (0.95 * sway, 2.5, 12.8 + bob, 0.54),
            (1.35 * sway, 1.5, 15.2 + bob, 0.48),
        )
    # Profile (west/east): graceful upward sweep behind the rump, curving slightly forward at tip.
    tip_y = 6.2 if sway <= 0 else 7.0
    return (
        (0.0, 4.6, 4.5 + bob, 0.70),
        (0.2 * sway, 6.2, 5.4 + bob, 0.64),
        (0.5 * sway, 7.1, 7.3 + bob, 0.60),
        (0.8 * sway, 7.2, 9.4 + bob, 0.56),
        (sway, tip_y, 11.4 + bob, 0.48),
    )


# Four stride phases: (bob, fr, fl, hr, hl, sway, pitch).
_GAIT = (
    (0.00, (-5.2, 0.25), (-1.8, 0.00), (5.8, 0.00), (2.4, 0.85), -1.75, -3.0),
    (0.85, (-4.1, 0.00), (-1.6, 0.35), (5.3, 0.40), (2.7, 0.00),  0.00,  0.5),
    (0.00, (-1.8, 0.50), (-5.2, 0.00), (2.4, 0.00), (5.8, 0.40),  1.75, -3.0),
    (0.85, (-2.8, 0.60), (-3.1, 0.00), (3.8, 0.00), (4.2, 0.60),  0.00,  0.5),
)

POSES = {
    "idle_0": SIT,
    "idle_1": replace(SIT, blink=True, ear_tilt=0.45, tail=SIT_TAIL_BLINK),
}


def _add_walk(stem, style, mirror=False, compact=False):
    names = []
    for i, (bob, fr, fl, hr, hl, sway, pitch) in enumerate(_GAIT):
        p = _walk_pose(bob, fr, fl, hr, hl, _walk_tail(bob, sway, style), pitch, compact=compact)
        if mirror:
            p = _mirror_legs(p)
        name = f"{stem}_{i}"
        POSES[name] = p
        names.append(name)
    return tuple(names)


WALK_S = _add_walk("walk_front", "front")
WALK_N = _add_walk("walk_back", "back", compact=True)
WALK_W = _add_walk("walk", "side")
WALK_E = _add_walk("walk_east", "side", mirror=True)

ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {1: (WALK_S, WALK_N, WALK_W, WALK_E)}


def _fur(d, mat=FUR):
    return shade(d, mat, t=TONES, light=LIGHT)


def _paint_tail(col, grid, pose):
    x, y, z = grid
    pts = pose.tail
    d = np.full_like(x, 1e3)
    s_best = np.zeros_like(x)
    # Piecewise capsules avoid Catmull-Rom overshoot so idle_0/idle_1 bounds stay exact.
    lens = [np.linalg.norm(np.subtract(b[:3], a[:3])) for a, b in zip(pts, pts[1:], strict=False)]
    total = sum(lens) + 1e-6
    acc = 0.0
    for (a, b), seg_len in zip(zip(pts, pts[1:], strict=False), lens, strict=False):
        seg = sd_capsule(x, y, z, *a[:3], *b[:3], a[3], b[3])
        closer = seg < d
        d = smin(d, seg, 0.22)
        pa = np.array(a[:3], dtype=np.float32)
        ba = np.array(b[:3], dtype=np.float32) - pa
        ba2 = float(np.dot(ba, ba)) + 1e-6
        h = np.clip(((x - pa[0]) * ba[0] + (y - pa[1]) * ba[1] + (z - pa[2]) * ba[2]) / ba2, 0.0, 1.0)
        s_seg = (acc + h * seg_len) / total
        s_best = np.where(closer, s_seg, s_best)
        acc += seg_len
    color = _fur(d, FUR)
    if pose.tip_pink:
        color = put(color, s_best >= 0.79, _fur(d, TIP))
    return put(col, d <= 0, color)


def _paint_body(col, grid, pose):
    x, y, z = grid
    d = None
    for cy, cz, rx, ry, rz in pose.trunk:
        blob = sd_ellipsoid(x, y, z, 0.0, cy, cz, rx, ry, rz)
        d = blob if d is None else smin(d, blob, 1.1)
    hy, hz = pose.head
    c0y, c0z = pose.trunk[0][:2]
    neck = sd_capsule(x, y, z, 0.0, c0y, c0z + 0.5, 0.0, hy + 0.5, hz - 0.5, 2.05, 2.0)
    d = smin(d, neck, 0.85)
    if pose.sitting:
        d = np.maximum(d, -z)
    color = _fur(d, FUR)
    ax = np.abs(x)
    # Subtle tabby stripes matching the sprite's rear neck band and small dorsal accents.
    if pose.sitting:
        collar = (y > 1.2) & (np.abs(z - 4.4) < 0.38) & (ax < 1.95)
        flank = (y > -0.4) & (y < 1.7) & (np.abs((z - 2.3) + 0.45 * (y - 0.5)) < 0.32) & (ax > 1.7)
        crease = (y < -0.5) & (ax < 0.40) & (z < 3.4)
        stripes = collar | flank | crease
    else:
        bob = pose.trunk[0][1] - 4.2
        sc = -pose.head[0] / 4.7
        collar = (z > 5.35 + bob) & (np.abs(y + 1.35 * sc) < 0.48) & (ax < 1.55)
        back_band = (z > 5.55 + bob) & (np.abs(y - 1.15 * sc) < 0.42) & (ax < 1.45)
        stripes = collar | back_band
    color = put(color, stripes, _fur(d, STRIPE))
    return put(col, d <= 0, color)


def _paint_legs(col, grid, pose):
    x, y, z = grid
    for chain_pts, is_fore in ((pose.fore, True), (pose.hind, False)):
        for top, mid, paw in chain_pts:
            r0 = 1.05 if is_fore else (1.55 if pose.sitting else 1.2)
            r1 = 0.85 if is_fore else (1.15 if pose.sitting else 0.88)
            r2 = 0.78 if is_fore else 0.82
            d_up = sd_capsule(x, y, z, *top, *mid, r0, r1)
            d_lo = sd_capsule(x, y, z, *mid, *paw, r1, r2)
            d_paw = sd_ellipsoid(x, y, z, paw[0], paw[1] - 0.3, paw[2], 0.9, 1.1, 0.66)
            d = smin(smin(d_up, d_lo, 0.35), d_paw, 0.25)
            if paw[2] <= 0.75:
                d = np.maximum(d, -z)
            color = _fur(d, FUR)
            inner = (np.abs(x) < 0.48) & (z < 3.1)
            if pose.sitting and not is_fore:
                inner = inner | ((np.abs(z - 2.15) < 0.32) & (y > 0.1) & (y < 1.7))
            color = put(color, inner, _fur(d, STRIPE))
            col = put(col, d <= 0, color)
    return col


def _paint_head(col, grid, pose):
    x, y, z = grid
    c, s = cos(radians(pose.pitch)), sin(radians(pose.pitch))
    dy, dz = y - pose.head[0], z - pose.head[1]
    v, w = dy * c + dz * s, dz * c - dy * s
    ax = np.abs(x)

    skull = sd_ellipsoid(x, v, w, 0.0, 0.1, 0.30, 3.55, 3.0, 2.45)
    # Fuller cheeks sit slightly below and behind the eyes, framing them with orange fur.
    cheeks = sd_ellipsoid(x, v, w, 0.0, 0.15, -0.70, 3.85, 2.85, 1.65)
    # Short projecting muzzle sits lower than the eyes so the nose steps out cleanly in profile.
    muzzle = sd_ellipsoid(x, v, w, 0.0, -2.90, -0.65, 1.42, 1.25, 0.96)
    d = smin(smin(skull, cheeks, 0.65), muzzle, 0.40)

    color = _fur(d, FUR)
    color = put(color, (w < -1.9) & (v < 0.5), _fur(d, STRIPE))

    # Eyes wrap smoothly around the front corner of the skull above the muzzle:
    # upright 2x2 feel, green iris medially/forward, white sclera laterally/back.
    theta = np.degrees(np.arctan2(ax, -v))
    front = (v < -0.7) & (ax > 0.45)
    if pose.blink:
        # Slanted slightly down toward the cheeks so the 30-deg camera sees level sleepy lids.
        lid_w = 0.62 - 0.16 * np.maximum(0.0, ax - 0.9)
        m_lid = front & (theta >= 14.0) & (theta <= 53.0) & (np.abs(w - lid_w) < 0.38)
        color = put(color, m_lid, P["BOOT_SH"])
    else:
        eye_v = front & (w >= 0.05) & (w <= 1.80)
        m_iris = eye_v & (theta >= 13.0) & (theta < 35.5)
        m_white = eye_v & (theta >= 35.5) & (theta <= 53.5)
        color = put(color, m_iris, np.where(w >= 0.92, P["CG_SH"], P["PIC_MID"]))
        color = put(color, m_white, np.where(w >= 0.92, P["FW_1"], P["EYE_WHITE"]))

    # Dark grey button nose (#414141 = NG_6), crisp 1x1 GBA pixel ahead of and below the eyes.
    m_nose = (ax < 0.56) & (v < -3.55) & (w >= -0.76) & (w <= -0.14)
    color = put(color, m_nose, P["NG_6"])
    col = put(col, d <= 0, color)

    # Sturdy pointed triangular ears (no skinny 1-voxel spikes), pink inner hollows, subtle dark tips.
    for side in (-1, 1):
        tilt = pose.ear_tilt if side < 0 else 0.0
        sx = x * side
        base = (1.85, -0.05, 1.95)
        tip = (2.30 + 0.15 * tilt, 0.05 + 0.65 * tilt, 3.65 - 0.30 * tilt)
        # Flatten ears front-to-back by scaling Y offset so they read as crisp triangles in profile.
        ear = sd_capsule(sx, (v - base[1]) * 1.35 + base[1], w, *base, *tip, 1.25, 0.52)
        ec = _fur(ear, FUR)
        ec = put(ec, (w > tip[2] - 0.28) & (sx > base[0] + 0.25), P["BOOT_SH"])
        hollow = sd_capsule(sx, v, w, 1.85, -0.78, 2.25, tip[0] - 0.15, tip[1] - 0.45, tip[2] - 0.55, 0.54, 0.24)
        ec = put(ec, (hollow <= 0.08) & (v < -0.25), np.where(w > 2.85, P["SNOUT_HI"], P["SNOUT_MID"]))
        col = put(col, ear <= 0, ec)

    return col


def build(char_name, pose_name):
    assert char_name == "cat_orange"
    pose = POSES[pose_name]
    nz, ny, nx = GRID
    z, y, x = np.meshgrid(
        (np.arange(nz) + 0.5) / 2,
        (np.arange(ny) + 0.5 - ny / 2) / 2,
        (np.arange(nx) + 0.5 - nx / 2) / 2,
        indexing="ij",
    )
    grid = tuple(a.astype(np.float32) for a in (x, y, z))
    col = np.zeros(GRID, dtype=np.uint8)
    col = _paint_tail(col, grid, pose)
    col = _paint_body(col, grid, pose)
    col = _paint_legs(col, grid, pose)
    col = _paint_head(col, grid, pose)
    return clean_isolated(col).astype(np.uint8)
