"""Ladybug spy-drones (CharacterDefs 77-79: red, blue, green) in GBA pixels, facing -Y.

Hovers at ~9.5 px above its shadow, retracts into a pod on hit, and sinks to Z=0 in anim 18.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import put, ramp, shade
from playable_vox.vox_io import clean_isolated, sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

VOX = 0.50
HOVER_Z = 9.5  # matches batch-original base voxel 19 (9.5 px above shadow)
LIGHT = (0.0, -0.32, 0.95)  # symmetric in X so west/east profiles shade identically

SILVER = ramp("NG_1", "BOAR_GREY", "NG_3", "NG_4")
STEEL = ramp("NG_2", "NG_3", "NG_4", "NG_5")
EAR_BACK = ramp("NG_3", "NG_4", "NG_5", "NG_6")
WING_UP = ramp("CYAN_HAIR_HI", "PLASMA_MID", "CYAN_HAIR_MID", "DOME_MID")
WING_DOWN = ramp("PLASMA_MID", "CYAN_HAIR_MID", "GEM_BLUE", "DOME_MID")

# Per-variant ramps sampled directly from CIDs 77, 78, 79.
VARIANTS = {
    "ladybug_red": {
        "dome": ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_DEEP"),
        "visor": ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_DEEP"),
        "joint": P["RED_SH"],
        "lamp": (
            ramp("SNOUT_MID", "BANDANA_SH", "BANDANA_DEEP", "RED_SH"),
            ramp("WHITE_HI", "SNOUT_MID", "BANDANA_MID", "BANDANA_SH"),
            ramp("WHITE_HI", "PINK_HI", "SNOUT_MID", "BANDANA_HI"),
            ramp("WHITE_HI", "PINK_HI", "SNOUT_MID", "BANDANA_HI"),
        ),
        "ant": (P["BANDANA_SH"], P["BANDANA_MID"]),
    },
    "ladybug_blue": {
        "dome": ramp("JEAN_MID", "JEAN_SH", "MF_NAVY", "BLUE_DEEP"),
        "visor": ramp("JEAN_MID", "JEAN_SH", "MF_NAVY", "BLUE_DEEP"),
        "joint": P["MF_NAVY"],
        "lamp": (
            ramp("CB_HI", "JEAN_MID", "JEAN_SH", "MF_NAVY"),
            ramp("WHITE_HI", "CB_HI", "BANDANA_B_MID", "JEAN_MID"),
            ramp("WHITE_HI", "BANDANA_B_HI", "CB_HI", "BANDANA_B_MID"),
            ramp("WHITE_HI", "BANDANA_B_HI", "CB_HI", "BANDANA_B_MID"),
        ),
        "ant": (P["JEAN_MID"], P["BANDANA_B_MID"]),
    },
    "ladybug_green": {
        "dome": ramp("EYE_SSJ", "GREEN_MID", "GREEN_SH", "GREEN_DEEP"),
        "visor": ramp("GREEN_HI", "EYE_SSJ", "GREEN_MID", "GREEN_SH"),
        "joint": P["GREEN_SH"],
        "lamp": (
            ramp("HAT_HI", "GREEN_HI", "GREEN_MID", "GREEN_SH"),
            ramp("WHITE_HI", "HAT_HI", "CELL_HI", "GREEN_HI"),
            ramp("WHITE_HI", "HAT_HI", "PC_HI", "CELL_HI"),
            ramp("WHITE_HI", "HAT_HI", "PC_HI", "CELL_HI"),
        ),
        "ant": (P["EYE_SSJ"], P["CELL_HI"]),
    },
}


@dataclass(frozen=True)
class Pose:
    wing: str = "down"       # down, level, up, stub, closed
    legs: str = "open"       # open, braced, tucked, closed
    shell: str = "open"      # open, half, closed
    lamp: int = 0            # -1 pinhole, 0 idle, 1 flare, 2 charge, 3 peak
    z_base: float = HOVER_Z
    leg_phase: float = 0.0   # small secondary twitch on inner legs
    ticks: str = ""          # impact sparks: s1, s2, n1, n2, w1, w2
    antenna: int = 0         # 0 none, 1 hatch dot, 2 stub, 3 raised, 4 blinking


_HALF = Pose(wing="stub", legs="tucked", shell="half", lamp=-1, z_base=HOVER_Z + 0.5)
_POD = Pose(wing="closed", legs="closed", shell="closed", lamp=-1, z_base=HOVER_Z + 1.0)

POSES = {
    "fly_0": Pose(wing="down", leg_phase=-0.25),
    "fly_1": Pose(wing="level", leg_phase=0.25),
    "fly_2": Pose(wing="up", leg_phase=0.0),
    "charge_0": Pose(wing="up", lamp=1),
    "charge_1": Pose(wing="level", legs="braced", lamp=2),
    "charge_2": Pose(wing="down", legs="braced", lamp=3),
    "hurt_1": replace(_HALF, ticks="s1"),
    "hurt_2": replace(_POD, ticks="s2"),
    "hurt_3": _HALF,
    "hurt_n_1": replace(_HALF, ticks="n1"),
    "hurt_n_2": replace(_POD, ticks="n2"),
    "recoil_1": replace(_HALF, ticks="w1"),
    "recoil_2": replace(_POD, ticks="w2"),
    "land_0": replace(_HALF, z_base=7.5),
    "land_1": replace(_POD, z_base=4.0, antenna=1),
    "land_2": replace(_POD, z_base=0.0, antenna=2),
    "land_3": replace(_POD, z_base=0.0, antenna=3),
    "land_4": replace(_POD, z_base=0.0, antenna=4),
}

ANIMATIONS = {
    0: ("fly_0", "fly_1"),
    1: ("fly_0", "fly_1", "fly_2", "fly_1"),
    6: ("charge_0", "charge_1", "charge_2", "charge_1"),
    # Anim 18 draws the same west-facing profile for all four directions;
    # frame 6 repeats frame 5 in the ROM.
    18: ("charge_0", "land_0", "land_1", "land_2", "land_3", "land_4", "land_4"),
}
DIRECTIONS = {
    2: (
        ("charge_0", "hurt_1", "hurt_2", "hurt_3"),
        ("charge_0", "hurt_n_1", "hurt_n_2", "hurt_3"),
        ("charge_0", "recoil_1", "recoil_2", "hurt_3"),
        ("charge_0", "recoil_1", "recoil_2", "hurt_3"),
    ),
}


def _grid(z_max):
    sx, sy = 44, 48
    sz = int(round(z_max / VOX)) + 4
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


def _paint_pod(col, x, y, z, pose, pal):
    """Smooth retracted metallic shell (half-folded or closed beetle pod)."""
    ax = np.abs(x)
    closed = pose.shell == "closed"
    rear = sd_ellipsoid(x, y, z, 0.0, 1.4, 4.3, 4.65, 5.1, 4.7)
    nose = sd_ellipsoid(x, y, z, 0.0, -2.9, 3.1, 3.75, 3.7, 3.25)
    hull = smin(rear, nose, 1.35)
    if closed and pose.z_base == 0.0:
        hull = np.maximum(hull, -z)
    elif closed:
        hull = np.maximum(hull, 0.25 - z)

    color = shade(hull, SILVER, t=(0.55, 0.08, -0.35), light=LIGHT, curv_k=0.35)
    stripe = (np.abs(z - 3.65) < 0.55) & (y > -5.0) & (y < 5.6)
    seam = (np.abs(z - 4.35) < 0.28) | (np.abs(z - 2.95) < 0.28)
    color = put(color, seam & (y > -4.8), P["NG_5"])
    color = put(color, stripe, P["NG_1"])
    color = put(color, stripe & (ax > 2.0) & (y > -3.2) & (y < 3.6), P["WHITE_HI"])
    nose_hl = (y < -2.4) & (y > -5.0) & (z > 2.8) & (z < 5.4) & (ax > 1.8) & (ax < 3.5)
    color = put(color, nose_hl, P["NG_1"])
    rear_plate = (y > 4.2) & (ax < 2.55) & (z > 1.85) & (z < 4.25)
    color = put(color, rear_plate, P["WHITE_HI"])
    color = put(color, rear_plate & ((z < 2.2) | (ax > 2.15)), P["NG_1"])

    if closed:
        lobe = (((ax - 1.45) / 1.38) ** 2 + ((y - 0.50) / 2.25) ** 2 <= 1.0) & (z > 6.1)
        center = (ax < 0.72) & (np.abs(y - 0.50) < 0.95) & (z > 6.5)
        color = put(color, lobe | center, shade(hull, pal["dome"], t=(0.45, 0.0, -0.45), light=LIGHT))
        if pose.antenna == 0:
            pin = (y < -5.8) & (ax < 0.55) & (np.abs(z - 3.0) < 0.55)
            color = put(color, pin, pal["joint"])
        elif pose.antenna == 1:
            hatch = sd_ellipsoid(x, y, z, 0.0, -4.3, 5.55, 0.65, 0.75, 0.65)
            col = put(col, hull <= 0.0, color)
            return put(col, hatch <= 0.0, pal["ant"][0])
        return put(col, hull <= 0.0, color)

    vz = 6.75 + 0.16 * ax
    vh = np.where(ax < 0.65, 0.55, 1.05)
    visor = (y < -2.35) & (ax < 3.2) & (np.abs(z - vz) < vh)
    visor &= ~((ax < 0.6) & (z > vz + 0.15))
    color = put(color, visor, shade(hull, pal["visor"], t=(0.42, -0.04, -0.46), light=LIGHT))
    # Solid rear dome painted directly on the upper-back shell (avoids grey shell bleed-through).
    back_dome = (y > 0.75) & (z > 3.95) & (
        ((ax / 3.85) ** 2 + ((y - 2.6) / 4.25) ** 2 + ((z - 5.45) / 3.15) ** 2) <= 1.0
    )
    top_dome = (y > -1.0) & (y < 2.2) & (ax < 2.4) & (z > 7.75)
    color = put(color, back_dome | top_dome, shade(hull, pal["dome"], t=(0.40, -0.04, -0.48), light=LIGHT))
    pin = (y < -5.8) & (ax < 0.55) & (np.abs(z - 2.95) < 0.55)
    color = put(color, pin, pal["joint"])
    return put(col, hull <= 0.0, color)


def _paint_open_body(col, x, y, z, pal):
    """Flying silver-grey hull, coloured back dome, white rear plate, bowtie visor and twin ear-fins."""
    ax = np.abs(x)
    torso = sd_ellipsoid(x, y, z, 0.0, 0.1, 4.75, 4.2, 4.65, 3.0)
    face = sd_ellipsoid(x, y, z, 0.0, -2.3, 5.85, 3.95, 2.75, 2.45)
    bridge_cap = sd_ellipsoid(x, y, z, 0.0, -0.5, 7.25, 2.6, 2.55, 1.15)
    chin = sd_ellipsoid(x, y, z, 0.0, -3.25, 3.5, 3.1, 2.35, 2.05)
    hull = smin(smin(smin(torso, face, 0.8), chin, 0.75), bridge_cap, 0.55)
    # Rear white belly plate protrudes flush with the lower back dome so yaw=180 shows it crisply.
    rear_bumper = sd_ellipsoid(x, y, z, 0.0, 4.45, 2.85, 2.65, 1.45, 1.15)
    hull = smin(hull, rear_bumper, 0.35)
    bezel = sd_ellipsoid(x, y, z, 0.0, -4.5, 3.35, 1.95, 1.3, 1.95)

    hull_col = shade(hull, SILVER, t=(0.55, 0.08, -0.35), light=LIGHT, curv_k=0.35)
    bridge = (y < -3.1) & (ax < 0.68) & (z > 4.4) & (z < 7.8)
    cheeks = (y < -2.4) & (ax > 1.7) & (ax < 3.2) & (z > 3.1) & (z < 5.9)
    hull_col = put(hull_col, bridge | cheeks, P["NG_1"])
    hull_col = put(hull_col, (y < -3.4) & (ax < 0.55) & (z > 5.4) & (z < 7.5), P["WHITE_HI"])
    side_trim = (ax > 2.6) & (np.abs(z - 3.6) < 0.50) & (y > -3.4) & (y < 4.2)
    hull_col = put(hull_col, side_trim, P["NG_1"])
    hull_col = put(hull_col, (ax > 2.6) & (np.abs(z - 4.22) < 0.25) & (y > -3.2), P["NG_5"])
    rear_plate = (y > 3.3) & (ax < 2.65) & (z > 1.7) & (z < 3.95)
    hull_col = put(hull_col, rear_plate, P["WHITE_HI"])
    hull_col = put(hull_col, rear_plate & ((z < 2.05) | (ax > 2.25)), P["NG_1"])
    socket = (ax > 2.85) & (y > 0.7) & (y < 3.4) & (z > 5.0) & (z < 6.8)
    hull_col = put(hull_col, socket, P["HAIR_DEEP"])

    col = put(col, hull <= 0.0, hull_col)
    col = put(col, bezel <= 0.0, shade(bezel, STEEL, t=(0.50, 0.05, -0.40), light=LIGHT))

    # Glossy coloured back dome stays below z=7.35 so it never peeks through the front V-notch.
    dome = sd_ellipsoid(x, y, z, 0.0, 2.35, 5.45, 3.65, 3.0, 1.92)
    dome_mask = (dome <= 0.0) & (y > 0.4) & (z > 3.85)
    col = put(col, dome_mask, shade(dome, pal["dome"], t=(0.40, -0.04, -0.48), light=LIGHT, curv_k=0.25))

    # Two broad triangular swept-back ear-like wing cases rising ~4.5 px above the visor.
    t = np.clip((z - 6.8) / 5.45, 0.0, 1.0)
    ex = 3.15 + 0.55 * t
    ey = -1.9 + 1.85 * t
    rx = 2.15 * (1.0 - t) ** 0.85 + 0.22
    ry = 2.65 * (1.0 - t) ** 0.80 + 0.26
    ear_cone = (np.hypot((ax - ex) / rx, (y - ey) / ry) - 1.0) * np.minimum(rx, ry)
    ears = np.maximum(ear_cone, np.maximum(6.8 - z, z - 12.25))
    v_cut = 0.50 + 0.58 * np.maximum(z - 7.3, 0.0) - ax
    ears = np.maximum(ears, v_cut)

    ear_col = shade(ears, SILVER, t=(0.52, 0.06, -0.38), light=LIGHT, curv_k=0.3)
    front_bevel = (y < ey - 0.1 * ry) & (z > 7.9) & (z < 11.4) & (ax > ex - 0.85 * rx) & (ax < ex + 0.45 * rx)
    ear_col = put(ear_col, front_bevel, P["WHITE_HI"])
    rear_face = (y > ey + 0.1 * ry) & (z > 7.2)
    ear_col = put(ear_col, rear_face, shade(ears, EAR_BACK, t=(0.52, 0.06, -0.38), light=LIGHT))
    hollow = (y > ey + 0.35 * ry) & (z > 7.4) & (z < 9.3) & (np.abs(ax - ex) < 0.45 * rx)
    ear_col = put(ear_col, hollow, P["NG_6"])
    col = put(col, ears <= 0.0, ear_col)

    # One unbroken bowtie visor bending cleanly around the front brow corner onto the side flank
    # so every yaw angle shows one eye per side, never a split temple patch.
    vz_f = 6.90 + 0.22 * ax
    front_bowtie = (y < -2.20) & (ax < 3.45) & (np.abs(z - vz_f) < 0.96)
    front_bowtie &= ~((ax < 0.62) & (z > vz_f + 0.10))
    u = np.clip((y + 3.15) / 2.25, 0.0, 1.0)
    side_z = 7.40 + 1.50 * u
    side_h = 0.88 + 0.36 * np.sin(np.pi * u)
    side_wrap = (ax > 2.35) & (y >= -3.15) & (y <= -0.75) & (np.abs(z - side_z) < side_h)
    surf = np.minimum(hull, ears)
    visor_mask = (surf <= 0.22) & (front_bowtie | side_wrap)
    col = put(col, visor_mask, shade(surf, pal["visor"], t=(0.45, -0.02, -0.45), light=LIGHT))
    return col


def _paint_lamp(col, x, y, z, pose, pal):
    if pose.lamp < 0:
        return col
    radii = (1.50, 1.72, 2.02, 2.28)[pose.lamp]
    cy = (-5.15, -5.3, -5.55, -5.75)[pose.lamp]
    d = sd_ellipsoid(x, y, z, 0.0, cy, 3.35, radii, radii * 0.9, radii)
    ramp4 = pal["lamp"][pose.lamp]
    params = (
        ((0.74, 0.12, -0.30), (-0.22, -0.82, 0.52)),
        ((0.56, 0.02, -0.42), (0.0, -0.88, 0.47)),
        ((0.48, -0.04, -0.48), (0.0, -0.90, 0.44)),
        ((0.54, -0.02, -0.48), (0.0, -0.92, 0.39)),
    )[pose.lamp]
    return put(col, d <= 0.0, shade(d, ramp4, t=params[0], light=params[1]))


def _paint_legs(col, x, y, z, pose, pal):
    if pose.legs == "closed":
        return col
    ax = np.abs(x)
    if pose.legs == "tucked":
        for ly in (-1.4, 0.8, 3.0):
            leg = sd_capsule(ax, y, z, 3.5, ly, 2.3, 4.25, ly + 0.15, 1.15, 0.65, 0.48)
            lcol = put(shade(leg, STEEL, light=LIGHT), np.abs(z - 1.65) < 0.55, pal["joint"])
            col = put(col, leg <= 0.0, lcol)
        return col

    ph = pose.leg_phase
    if pose.legs == "braced":
        specs = (
            ((3.0, -1.9, 2.7), (4.2, -2.1, 1.5), (4.2, -2.0, 0.0)),
            ((3.2, 0.3, 2.6), (4.4, 0.3, 1.3), (4.5, 0.4, -0.3)),
            ((3.0, 2.5, 2.5), (4.3, 2.7, 1.2), (4.5, 3.1, -0.3)),
        )
    else:
        # Rear foot anchored at (6.4, 4.3, 0.45) keeps idle bounds, centre and radius identical.
        specs = (
            ((3.3, -1.9, 2.9), (4.9, -2.0, 2.1 + ph), (5.5, -1.7, 1.05 + ph)),
            ((3.6, 0.3, 2.7), (5.5, 0.3, 1.75 - ph), (6.0, 0.5, 0.65 - ph)),
            ((3.3, 2.5, 2.5), (5.3, 3.3, 1.45), (6.4, 4.3, 0.45)),
        )
    for hip, knee, foot in specs:
        leg = smin(sd_capsule(ax, y, z, *hip, *knee, 0.68, 0.60),
                   sd_capsule(ax, y, z, *knee, *foot, 0.58, 0.45), 0.18)
        lcol = shade(leg, SILVER, t=(0.55, 0.08, -0.35), light=LIGHT)
        dk = np.sqrt((ax - knee[0]) ** 2 + (y - knee[1]) ** 2 + (z - knee[2]) ** 2)
        df = np.sqrt((ax - foot[0]) ** 2 + (y - foot[1]) ** 2 + (z - foot[2]) ** 2)
        col = put(col, leg <= 0.0, put(lcol, (dk < 0.72) | (df < 0.56), pal["joint"]))
    return col


def _paint_wings(col, x, y, z, pose):
    if pose.wing == "closed":
        return col
    ax = np.abs(x)
    if pose.wing == "stub":
        w1 = sd_bezier_spike(ax, y, z, (3.2, 1.2, 6.2), (4.6, 2.8, 6.3), (5.3, 4.7, 6.5),
                             1.05, 1.0, 0.48, steps=6, flat_axis=(0.35, 0.15, 0.92), flat_scale=2.0)
        w2 = sd_bezier_spike(ax, y, z, (3.3, 1.8, 4.9), (4.6, 3.4, 5.0), (5.1, 4.9, 5.2),
                             0.95, 0.9, 0.42, steps=6, flat_axis=(0.35, 0.15, 0.92), flat_scale=2.0)
        w = np.minimum(w1, w2)
        wcol = put(shade(w, WING_UP, t=(0.35, -0.05, -0.40), light=LIGHT), y < 2.6, P["DOME_MID"])
        return put(col, (w <= 0.0) & (col == 0), wcol)

    # Outer tips match Y=+6.3 and X=±6.6 across down/level/up so flight bounds stay stable.
    if pose.wing == "down":
        blades = (
            ((3.1, 0.9, 6.8), (5.1, 3.2, 6.1), (6.6, 5.6, 4.8), 1.35, 1.65, 0.58, (0.76, 0.25, 0.60)),
            ((3.0, 1.9, 5.4), (4.7, 4.1, 4.3), (5.8, 6.2, 3.1), 1.25, 1.55, 0.52, (0.76, 0.25, 0.60)),
        )
        w_ramp = WING_DOWN
    elif pose.wing == "level":
        blades = (
            ((3.1, 1.0, 6.8), (5.1, 3.5, 6.9), (6.6, 6.3, 6.9), 0.95, 1.15, 0.48, (0, 0, 1)),
            ((3.0, 2.0, 5.0), (4.8, 4.2, 5.0), (6.1, 6.1, 5.0), 0.90, 1.08, 0.44, (0, 0, 1)),
        )
        w_ramp = WING_UP
    else:
        blades = (
            ((3.1, 0.9, 6.8), (5.2, 3.2, 8.2), (6.6, 6.1, 9.6), 1.08, 1.32, 0.50, (0.28, -0.40, 0.87)),
            ((3.0, 1.9, 5.4), (4.9, 4.1, 6.6), (6.2, 6.3, 7.8), 0.98, 1.20, 0.46, (0.28, -0.40, 0.87)),
        )
        w_ramp = WING_UP

    for p0, p1, p2, r0, r1, r2, flat in blades:
        d = sd_bezier_spike(ax, y, z, p0, p1, p2, r0, r1, r2, steps=8, flat_axis=flat, flat_scale=2.35)
        wcol = shade(d, w_ramp, t=(0.35, -0.05, -0.42), light=LIGHT)
        wcol = put(wcol, y < 2.5, P["DOME_MID"])
        wcol = put(wcol, (y > 4.7) | (ax > 5.7), P["CYAN_HAIR_HI"])
        if pose.wing == "down":
            wcol = put(wcol, (y > 2.5) & (y < 4.9) & (ax < 5.6), P["GEM_BLUE"])
        col = put(col, (d <= 0.0) & (col == 0), wcol)
    return col


def _paint_antenna(col, x, y, z, pose, pal):
    if pose.antenna < 2:
        return col
    ay = -4.25
    if pose.antenna == 2:
        stem = sd_capsule(x, y, z, 0.0, ay, 5.2, 0.0, ay, 7.3, 0.58)
        tip = sd_ellipsoid(x, y, z, 0.0, ay, 7.8, 0.65, 0.65, 0.65)
        return put(put(col, stem <= 0.0, P["WHITE_HI"]), tip <= 0.0, pal["ant"][0])

    stem = sd_capsule(x, y, z, 0.0, ay, 4.9, 0.0, ay, 13.4, 0.62, 0.58)
    tip = sd_ellipsoid(x, y, z, 0.0, ay, 14.0, 0.72, 0.72, 0.72)
    col = put(put(col, stem <= 0.0, P["WHITE_HI"]), tip <= 0.0, pal["ant"][1 if pose.antenna == 4 else 0])
    if pose.antenna == 4:
        for dy in (-2.05, 2.05):
            for dz in (-1.75, 1.75):
                dot = sd_round_box(x, y, z, 0.0, ay + dy, 14.0 + dz, 0.50, 0.50, 0.50, 0.18)
                col = put(col, dot <= 0.0, P["WHITE_HI"])
    return col


def _paint_ticks(col, x, y, z, ticks):
    if not ticks:
        return col
    # Placed per-direction to match ROM screen sides: south bottom-left (-X, low Z),
    # north top-left (+X at yaw 180, high Z), profile top-front (-Y, high Z).
    pts = {
        "s1": ((-5.0, -3.2, 1.4), (-3.8, -3.5, 0.2), (-4.9, -3.5, -0.7), (-2.6, -3.6, -1.1)),
        "s2": ((-6.2, -3.0, 0.8), (-5.2, -3.2, -1.8), (-2.7, -3.4, -2.7)),
        "n1": ((4.8, 3.6, 9.6), (3.8, 3.8, 10.7), (2.2, 3.8, 11.4)),
        "n2": ((6.2, 3.6, 9.0), (5.3, 3.6, 11.6), (2.2, 3.6, 12.6)),
        "w1": ((0.0, -6.3, 8.8), (0.0, -5.3, 10.2), (0.0, -3.6, 11.0)),
        "w2": ((0.0, -6.7, 9.0), (0.0, -5.0, 11.2)),
    }[ticks]
    for px, py, pz in pts:
        col = put(col, sd_round_box(x, y, z, px, py, pz, 0.54, 0.54, 0.54, 0.22) <= 0.0, P["WHITE_HI"])
    return col


def build(char_name, pose_name):
    pal = VARIANTS[char_name]
    pose = POSES[pose_name]
    Z, Y, X = _grid(pose.z_base + (17.5 if pose.antenna == 4 else 14.5))
    zl = Z - pose.z_base
    col = np.zeros(X.shape, dtype=np.uint8)
    col = _paint_open_body(col, X, Y, zl, pal) if pose.shell == "open" else _paint_pod(col, X, Y, zl, pose, pal)
    col = _paint_lamp(col, X, Y, zl, pose, pal)
    col = _paint_legs(col, X, Y, zl, pose, pal)
    col = _paint_wings(col, X, Y, zl, pose)
    col = _paint_antenna(col, X, Y, zl, pose, pal)
    col = _paint_ticks(col, X, Y, zl, pose.ticks)
    return _crop(col)
