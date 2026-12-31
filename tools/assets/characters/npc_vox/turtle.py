"""Old sea turtle Umigame (CharacterDef 136) in GBA pixels, facing -Y, idle and walk."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import put, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.vox_io import clean_isolated, sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

VOX = 0.50
LIGHT = (0.0, -0.30, 0.95)  # symmetric in X so west and east profiles match

# Calibrated to match ROM #ac4a00 (plates), #6a3110 (seams) and #946229 (scute centres)
# after ModelOrbit's ~0.82-0.95 shading.
SHELL_PLATE = ramp("BOOT_MID", "DINO_RED_MID", "BOOT_SH", "BLINK_LASH")
SHELL_BOSS = ramp("SKIN_W_SHADE", "HAT_DEEP", "BROWN_MID", "BLINK_LASH")
SHELL_RIM = ramp("BOOT_MID", "DINO_RED_MID", "BLINK_LASH", "BROWN_SH")
# Warm toasted-tan skin matching ROM #deac62 / #a46a31 / #946229, reserving #f6c573 for rims/chin.
SKIN = ramp("TAN_HI", "SKIN_W_MID", "SKIN_W_SHADE", "HAT_DEEP")
SKIN_UNDER = ramp("SKIN_W_HI", "OCHRE_HI", "TAN_HI", "SKIN_W_SHADE")
PLASTRON = ramp("HAT_DEEP", "BROWN_MID", "BLINK_LASH", "BROWN_DEEP")


def _unit(nx, ny, nz):
    n = float(np.sqrt(nx * nx + ny * ny + nz * nz))
    return (nx / n, ny / n, nz / n)


# Regular carapace scute centres in unit-dome (nx, ny, nz) space: 4 vertebral plates
# along the dorsal ridge, staggered upper/lower costal flanks, plus front/rear end plates.
_SCUTES = (
    _unit(0.0, -0.60, 0.80),
    _unit(0.0, -0.20, 0.98),
    _unit(0.0, 0.22, 0.97),
    _unit(0.0, 0.62, 0.78),
    _unit(0.38, -0.78, 0.50),
    _unit(-0.38, -0.78, 0.50),
    _unit(0.0, 0.88, 0.47),
    _unit(0.50, -0.42, 0.76),
    _unit(-0.50, -0.42, 0.76),
    _unit(0.54, 0.02, 0.84),
    _unit(-0.54, 0.02, 0.84),
    _unit(0.50, 0.44, 0.75),
    _unit(-0.50, 0.44, 0.75),
    _unit(0.84, -0.52, 0.44),
    _unit(-0.84, -0.52, 0.44),
    _unit(0.88, -0.16, 0.44),
    _unit(-0.88, -0.16, 0.44),
    _unit(0.88, 0.22, 0.43),
    _unit(-0.88, 0.22, 0.43),
    _unit(0.76, 0.60, 0.42),
    _unit(-0.76, 0.60, 0.42),
)


@dataclass(frozen=True)
class Pose:
    blink: bool = False
    head_pitch: float = 0.0   # positive nods downward
    head_tuck: float = 0.0    # gentle crown/neck retreat while snout tip stays steady
    shell_y: float = 0.0
    shell_z: float = 0.0
    shell_pitch: float = 0.0
    # Front flippers: (fore/aft sweep, width delta, tip lift)
    front: tuple = (0.0, 0.0, 0.0)
    # Rear flippers: (fore/aft sweep, tip lift)
    rear: tuple = (0.0, 0.0)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, head_pitch=5.0, head_tuck=0.35),
    "walk_0": Pose(shell_y=0.35, front=(-1.25, 0.15, 0.0), rear=(0.55, 0.0)),
    "walk_1": Pose(blink=True, head_pitch=5.0, head_tuck=0.35,
                   shell_y=-0.15, shell_z=0.30, shell_pitch=-1.5,
                   front=(-0.10, 0.30, 0.0), rear=(0.10, 0.0)),
    "walk_2": Pose(shell_y=-0.35, shell_pitch=1.0,
                   front=(1.25, -0.25, 0.0), rear=(-0.55, 0.0)),
    "walk_3": Pose(blink=True, head_pitch=5.0, head_tuck=0.35,
                   shell_y=0.10, shell_z=0.15,
                   front=(-0.25, 0.10, 0.45), rear=(0.18, 0.0)),
}

ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    1: ("walk_0", "walk_1", "walk_2", "walk_3"),
}


def _grid():
    sx, sy, sz = 48, 56, 30
    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * VOX
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * VOX
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * VOX
    return np.meshgrid(zs, ys, xs, indexing="ij")


def _crop(col):
    col = clean_isolated(col)
    occ = col != 0
    if not occ.any():
        return col
    _, sy, sx = col.shape
    xs = np.flatnonzero(occ.any(axis=(0, 1)))
    ys = np.flatnonzero(occ.any(axis=(0, 2)))
    zs = np.flatnonzero(occ.any(axis=(1, 2)))
    kx = int(np.ceil(max(sx / 2.0 - xs[0], xs[-1] + 1 - sx / 2.0))) + 1
    ky = int(np.ceil(max(sy / 2.0 - ys[0], ys[-1] + 1 - sy / 2.0))) + 1
    x0 = max(0, sx // 2 - kx)
    y0 = max(0, sy // 2 - ky)
    col = col[: zs[-1] + 2, y0: y0 + 2 * min(ky, sy // 2), x0: x0 + 2 * min(kx, sx // 2)]
    assert max(col.shape) <= 255, f"grid too large: {col.shape}"
    return np.ascontiguousarray(col)


def _scute_fields(nx, ny, nz):
    """Nearest and second-nearest angular distance to the carapace scute centres."""
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-9)
    px, py, pz = nx * inv, ny * inv, nz * inv
    d1 = np.full_like(px, 1e6)
    d2 = np.full_like(px, 1e6)
    for cx, cy, cz in _SCUTES:
        dist = np.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2 + 1e-9)
        closer = dist < d1
        d2 = np.where(closer, d1, np.minimum(d2, dist))
        d1 = np.where(closer, dist, d1)
    return d1, d2 - d1


def _paint_shell(col, x, y, z, pose):
    """Broad domed brown carapace with embossed hexagonal scutes, raised ridge and rim."""
    pivot = (0.0, 2.0 + pose.shell_y, 2.6 + pose.shell_z)
    u, v, h = _inv_transform(x, y, z, pivot, (pose.shell_pitch, 0.0, 0.0), (0.0, 2.0, 2.6))
    ax = np.abs(u)

    # Broad sea-turtle dome (19.0 x 18.6 px) rising ~8.2 px above the flared lower rim.
    cy, rx, ry, rz = 1.9, 9.45, 9.25, 7.75
    dome = sd_ellipsoid(u, v, h, 0.0, cy, 2.25, rx, ry, rz)
    # Subtle raised dorsal ridge running down the vertebral spine.
    ridge = sd_ellipsoid(u, v, h, 0.0, cy + 0.1, 4.1, 2.55, 7.9, 6.40)
    dome = smin(dome, ridge, 1.35)
    # Flared marginal skirt circling the lower edge of the carapace.
    rim = sd_ellipsoid(u, v, h, 0.0, cy, 2.75, rx + 0.45, ry + 0.45, 1.15)
    carapace = smin(dome, rim, 0.55)
    carapace = np.maximum(carapace, 2.05 - h)

    # Rounded front arch cutout so the head and wrinkled neck sit snugly under the shell brow.
    neck_hole = sd_ellipsoid(u, v, h, 0.0, -6.5, 4.5, 3.85, 2.9, 2.60)
    carapace = np.maximum(carapace, -neck_hole)

    # Emboss regular scute seams onto the dome above the marginal rim.
    nx = u / rx
    ny = (v - cy) / ry
    nz = np.maximum(h - 1.9, 0.0) / rz
    d1, edge = _scute_fields(nx, ny, nz)
    in_dome = h > 3.45
    groove = np.clip(1.0 - edge / 0.095, 0.0, 1.0)
    carapace_embossed = carapace + np.where(in_dome, 0.30 * groove * groove, 0.0)
    rim_seam = np.abs(h - 3.48) < 0.32
    carapace_embossed = carapace_embossed + np.where(rim_seam & (carapace < 0.5), 0.15, 0.0)

    plate_c = shade(carapace_embossed, SHELL_PLATE, t=(0.55, 0.02, -0.42), light=LIGHT, curv_k=0.25)
    boss_c = shade(carapace_embossed, SHELL_BOSS, t=(0.58, 0.04, -0.42), light=LIGHT, curv_k=0.20)
    rim_c = shade(carapace_embossed, SHELL_RIM, t=(0.45, -0.02, -0.45), light=LIGHT)

    sc = plate_c
    # Warm golden-brown centre bosses (ROM #946229) inside burnt-amber scutes (#ac4a00).
    sc = put(sc, in_dome & (edge > 0.14) & (d1 < 0.19) & (h > 4.2), boss_c)
    # Rich dark-chocolate scute borders (ROM #6a3110).
    sc = put(sc, in_dome & (edge < 0.095), P["BLINK_LASH"])
    sc = put(sc, in_dome & (edge < 0.045), P["BROWN_SH"])
    # Marginal skirt: dark chocolate band punctuated by crisp burnt-amber marginal blocks.
    phi = np.arctan2(nx, ny)
    block = (np.abs(np.sin(phi * 8.0)) > 0.42) & (h > 2.40) & (h < 3.22)
    sc = put(sc, ~in_dome, P["BLINK_LASH"])
    sc = put(sc, (~in_dome) & block, rim_c)
    sc = put(sc, rim_seam, P["BROWN_SH"])
    # Bright golden-tan scalloped highlights on the front lower collar rim (South y=11).
    front_tab = (~in_dome) & (v < -3.8) & (h < 3.25) & (h > 2.38) & (np.abs(np.sin(phi * 8.0)) > 0.72)
    sc = put(sc, front_tab, P["SKIN_W_HI"])
    sc = put(sc, (h < 2.32) & (carapace_embossed <= 0.0), P["BROWN_DEEP"])
    col = put(col, carapace_embossed <= 0.0, sc)

    # Recessed dark plastron (belly shell) and pale golden chest bib rising toward the throat.
    belly = sd_ellipsoid(u, v, h, 0.0, cy - 0.1, 2.15, 7.2, 7.4, 1.05)
    belly = np.maximum(belly, 1.45 - h)
    belly_c = shade(belly, PLASTRON, t=(0.45, 0.0, -0.40), light=LIGHT)
    belly_c = put(belly_c, h < 1.95, P["BROWN_DEEP"])
    col = put(col, (belly <= 0.0) & (col == 0), belly_c)

    chest = sd_capsule(u, v, h, 0.0, -5.6, 2.5, 0.0, -6.2, 4.1, 2.6, 2.1)
    chest_c = shade(chest, SKIN_UNDER, t=(0.50, 0.02, -0.40), light=LIGHT)
    chest_c = put(chest_c, (v < -6.1) & (ax < 2.2), P["SKIN_W_HI"])
    col = put(col, (chest <= 0.0) & (col == 0), chest_c)
    return col


def _paint_head_and_neck(col, x, y, z, pose):
    """Short wrinkled neck and tucked turtle head with gentle level eyes and pink smile."""
    sy, sz = pose.shell_y, pose.shell_z
    n0 = (0.0, -4.5 + sy, 4.4 + sz)
    n1 = (0.0, -6.7 + pose.head_tuck + sy, 5.15 - 0.25 * pose.head_tuck + sz)
    neck = sd_capsule(x, y, z, *n0, *n1, 2.55, 2.30)
    wrinkle = np.sin((y - n1[1]) * (3.8 + 0.8 * pose.head_tuck))
    neck_w = neck + 0.16 * wrinkle
    neck_c = shade(neck_w, SKIN, t=(0.56, 0.04, -0.40), light=LIGHT, curv_k=0.40)
    neck_c = put(neck_c, (wrinkle > 0.50) & (z > n1[2] - 1.3), P["HAT_DEEP"])
    neck_c = put(neck_c, z < n1[2] - 1.30, P["SKIN_W_HI"])
    col = put(col, neck_w <= 0.0, neck_c)

    # Head tucked ~5 px proud in profile, crown ~2 px below shell apex (matches West & North).
    # Pivot near the lower snout tip so nodding/tucking keeps idle bounds identical.
    head_origin = (0.0, -8.05 + sy, 5.80 + sz)
    pivot = (0.0, -10.30 + sy, 4.40 + sz)
    u, v, h = _inv_transform(x, y, z, pivot, (pose.head_pitch, 0.0, 0.0), pivot)
    lu = u
    lv = v - head_origin[1] - 0.35 * pose.head_tuck * np.clip((h - 4.40) / 3.2, 0.0, 1.0)
    lh = h - head_origin[2]
    ax = np.abs(lu)

    # Smooth rounded cranium + blunt turtle snout + tidy lower jaw with a gently recessed
    # front smile shelf so the pink mouth reads cleanly at 30 deg pitch without peeking out in profile.
    cranium = sd_ellipsoid(lu, lv, lh, 0.0, 0.45, 0.30, 3.35, 2.65, 2.38)
    snout = sd_ellipsoid(lu, lv, lh, 0.0, -1.18, -0.05, 2.35, 1.58, 1.55)
    jaw = sd_round_box(lu, lv, lh, 0.0, -0.70, -1.38, 2.28, 1.95, 0.56, 0.38)
    head = smin(smin(cranium, snout, 0.80), jaw, 0.45)

    mouth_recess = sd_round_box(lu, lv, lh, 0.0, -2.58, -0.96, 1.32, 0.42, 0.36, 0.16)
    head = np.maximum(head, -0.55 * np.maximum(0.0, -mouth_recess))

    hc = shade(head, SKIN, t=(0.56, 0.05, -0.40), light=LIGHT, curv_k=0.30)
    # Bright golden-cream underside along chin and lower throat (ROM West y=9 AAAA).
    hc = put(hc, lh < -1.48, P["SKIN_W_HI"])
    hc = put(hc, (lh < -1.25) & (lh >= -1.48) & (lv > -1.55), P["OCHRE_HI"])
    # Soft warm-tan forehead and cheek highlight, subtle tan shade at neck join.
    hc = put(hc, (lh > 1.50) & (ax < 2.2) & (lv < 0.7), P["TAN_HI"])
    hc = put(hc, (lv > 1.65) & (lh > -1.1), P["SKIN_W_SHADE"])
    hc = put(hc, (ax < 0.58) & (lv < -1.5) & (lh > -0.20) & (lh < 0.65), P["SKIN_W_SHADE"])

    # Gentle, level eye wrapping smoothly across the front-outer corner (origin lv=+0.45):
    # alpha 17..46 deg = upright black pupil, 46..75 deg = shaded-top / white-bottom sclera.
    alpha = np.degrees(np.arctan2(ax, -(lv - 0.45)))
    # Gently round the inner-top corner so 30 deg pitch never creates a furrowed V-brow.
    eye_top = 1.24 - 0.16 * np.clip((26.0 - alpha) / 9.0, 0.0, 1.0)
    # The camera looks down, so the receding outer corner drops to look level.
    eh = lh + 0.42 * np.clip(lv + 1.9, 0.0, 2.4)
    eye_band = (head <= 0.0) & (lv < 0.85) & (eh > -0.22) & (eh < eye_top)
    if pose.blink:
        lid = eye_band & (alpha > 17.0) & (alpha < 75.0)
        hc = put(hc, lid & (eh > 0.45), P["TAN_HI"])
        hc = put(hc, lid & (eh <= 0.45) & (eh > 0.00), P["SKIN_W_SHADE"])
        hc = put(hc, lid & (np.abs(eh - 0.24) < 0.22), P["HAT_DEEP"])
    else:
        pupil = eye_band & (alpha > 17.0) & (alpha <= 46.0)
        sclera = eye_band & (alpha > 46.0) & (alpha < 75.0)
        hc = put(hc, pupil, P["EYE_PUPIL"])
        hc = put(hc, sclera & (eh > 0.56), P["NG_2"])
        hc = put(hc, sclera & (eh <= 0.56), P["EYE_WHITE"])

    # Warm pink smiling mouth tucked slightly inside the cheek corners (ROM South y=10).
    mouth_front = (lv < -1.80) & (lv > -2.42) & (ax < 1.32) & (lh > -1.42) & (lh < -0.78)
    hc = put(hc, mouth_front, P["PINK_MID"])
    hc = put(hc, mouth_front & (lh < -1.06), P["PINK_HI"])
    # Subtle closed-beak smile line continuing along the cheek in profile (ROM West y=7).
    lip_side = (ax >= 1.32) & (lv < -0.10) & (lv > -2.35) & (np.abs(lh + 0.84 - 0.08 * lv) < 0.24)
    hc = put(hc, lip_side, P["HAT_DEEP"])

    return put(col, head <= 0.0, hc)


def _paint_flippers(col, x, y, z, pose):
    """Broad sea-turtle front paddles and tucked compact rear paddles inside shell width."""
    ax = np.abs(x)
    fsweep, fwide, flift = pose.front
    rsweep, rlift = pose.rear
    sy, sz = pose.shell_y, pose.shell_z

    # Front flippers: stay within the shell's 9.9 px rim width so they never poke past the
    # sides in North view, curving forward-down-and-back as broad sea-turtle oars.
    p0 = (4.2, -4.3 + sy, 2.35 + sz)
    p1 = (6.5 + 0.35 * fwide, -5.2 + 0.55 * fsweep + sy, 1.25 + 0.35 * flift)
    p2 = (8.35 + fwide, -3.2 + fsweep + sy, 0.82 + flift)
    front = sd_bezier_spike(ax, y, z, p0, p1, p2, 1.70, 1.80, 1.25, steps=8,
                            flat_axis=(0.0, 0.0, 1.0), flat_scale=1.60)
    blade = sd_ellipsoid(ax, y, z, 7.2 + 0.60 * fwide, -4.1 + 0.75 * fsweep + sy,
                         0.82 + 0.60 * flift, 1.80, 2.15, 0.88)
    front = smin(front, blade, 0.50)
    front = np.maximum(front, -z)

    fc = shade(front, SKIN, t=(0.56, 0.04, -0.40), light=LIGHT, curv_k=0.35)
    # Bright golden-cream highlight along the leading front shoulder edge (South y=12..13, West y=12).
    lead = (y < -4.4 + 0.65 * fsweep + sy) & (z > 0.78 + 0.4 * flift)
    fc = put(fc, lead, P["SKIN_W_HI"])
    # Rich amber-brown outer/trailing rim and dark chocolate ground sole (South y=14, West y=14..15).
    fc = put(fc, (ax > 7.9 + fwide) & (z < 1.15 + flift), P["BOOT_MID"])
    fc = put(fc, (y > -2.3 + fsweep + sy) & (z < 1.25 + flift), P["DINO_RED_MID"])
    fc = put(fc, z < 0.62 + 0.4 * flift, P["BLINK_LASH"])
    col = put(col, front <= 0.0, fc)

    # Rear flippers: compact flat paddles tucked snugly along the rear shell corners so
    # they peek out cleanly in North & West without poking past the mid-shell in South.
    r0 = (4.6, 7.1 + sy, 1.50 + sz)
    r1 = (6.2, 8.1 + 0.5 * rsweep + sy, 0.88 + 0.35 * rlift)
    r2 = (7.6, 9.0 + rsweep + sy, 0.68 + rlift)
    rear = sd_bezier_spike(ax, y, z, r0, r1, r2, 1.30, 1.35, 1.05, steps=6,
                           flat_axis=(0.0, 0.0, 1.0), flat_scale=1.65)
    rear_pad = sd_ellipsoid(ax, y, z, 7.0, 8.7 + 0.8 * rsweep + sy, 0.70 + 0.6 * rlift, 1.45, 1.48, 0.74)
    rear = smin(rear, rear_pad, 0.38)
    rear = np.maximum(rear, -z)

    rc = shade(rear, SKIN, t=(0.56, 0.04, -0.40), light=LIGHT, curv_k=0.35)
    rc = put(rc, (z > 0.82 + rlift) & (ax > 5.8), P["SKIN_W_HI"])
    rc = put(rc, (ax > 7.6) & (z < 0.95 + rlift), P["BOOT_MID"])
    rc = put(rc, z < 0.55 + 0.4 * rlift, P["BLINK_LASH"])
    col = put(col, rear <= 0.0, rc)
    return col


def build(char_name, pose_name):
    assert char_name == "turtle"
    pose = POSES[pose_name]
    Z, Y, X = _grid()
    col = np.zeros(X.shape, dtype=np.uint8)
    col = _paint_flippers(col, X, Y, Z, pose)
    col = _paint_shell(col, X, Y, Z, pose)
    col = _paint_head_and_neck(col, X, Y, Z, pose)
    return _crop(col)
