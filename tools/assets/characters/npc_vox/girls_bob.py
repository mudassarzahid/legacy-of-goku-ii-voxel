"""Town girls 152 and 153. Both sheets use the same cuts and timing."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Outfit:
    hair: tuple
    blouse: tuple
    skirt: tuple


_OUTFITS = {
    "girl_bob_blonde": Outfit(
        ramp("SSJ_HI_B", "KI_GOLD", "MF_ORANGE", "BLONDE_DEEP"),
        ramp("PLASMA_SH", "GEM_BLUE", "CB_SH", "CB_DEEP"),
        ramp("EYE_GLOW_RED", "BANDANA_SH", "BANDANA_DEEP", "RED_SH")),
    "girl_bob_red": Outfit(
        ramp("BANDANA_HI", "EYE_GLOW_RED", "BANDANA_SH", "RED_SH"),
        ramp("NG_2", "NG_3", "NG_5", "NG_6"),
        ramp("BANDANA_B_MID", "BLUE_HI", "JEAN_MID", "JEAN_DEEP")),
}


@dataclass(frozen=True)
class Pose:
    face: str = "open"
    lead: int = 0
    passing: bool = False
    rise: float = 0
    shift: float = 0
    twist: float = 0
    sway: float = 0
    hair: float = 0
    raised: bool = False
    ticks: str = ""
    beat: int = 0


def _walk(side, passing):
    # The body crosses the planted foot before the hem and the hair catch up.
    if passing:
        return Pose(lead=side, passing=True, rise=0.5, shift=0.5 * side, twist=side * 2,
                    sway=-0.58 * side, hair=-0.43 * side)
    return Pose(lead=side, rise=-0.5, twist=side * 9,
                sway=-0.74 * side, hair=-0.85 * side)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose("blink", sway=0.28, hair=0.28),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    "startled_3": Pose("alert", raised=True, rise=1),
}


def _reaction(stem):
    for beat in range(3):
        POSES[f"{stem}_{beat}"] = Pose("alert", raised=beat == 2, rise=int(beat == 2), ticks=stem, beat=beat)
    return (f"{stem}_0", f"{stem}_1", f"{stem}_2", "startled_3")


_WALK = tuple(f"walk_{i}" for i in range(4))
_SIDE = _reaction("startled_side")
_IDLE = ("idle_0", "idle_1")
ANIMATIONS = {}
DIRECTIONS = {
    # The two rear drawings are identical.
    0: (_IDLE, ("idle_0", "idle_0"), _IDLE, _IDLE),
    # The leading foot is on the right of the south drawing and nearest in both profiles.
    1: (_WALK, _WALK, _WALK, _WALK[2:] + _WALK[:2]),
    4: (_reaction("startled"), _reaction("startled_back"), _SIDE, _SIDE),
}


def _rig(p):
    data = _default_pose(grid_pad=(40, 40, 62), torso_offset=(p.shift, 0, p.rise),
                         torso_rot=(0, p.twist, 0))
    rig = Rig(data)
    for i, side in enumerate((-1, 1)):
        phase = p.lead * side
        hip = (side * 1.5 + p.shift, 0, 8 + p.rise)
        stride = 0 if p.face == "alert" else -side * 0.55
        lift = roll = 0
        if p.lead:
            stride = phase * (0.21 if p.passing else 2.04)
            if phase < 0:
                lift, roll = (1.24, 0.37) if p.passing else (0, 0.4)
        ankle = (side * 1.34, -stride + lift * 0.68, 1.7 + lift + roll)
        knee = (side * 1.5 + 0.6 * p.shift, ankle[1] * 0.5 - 0.36 - 1.3 * lift, 4.7 + 0.6 * lift)
        rig.legs[i] = hip, knee, ankle, (side * 0.18, -1.7, -0.75 - roll), not lift and not roll

        shoulder = rig.world_of_torso((side * 3.84, 0, 13))
        if p.raised:
            elbow = (side * 5.59, -2.64, 17.65)
            hand = (side * 6.44, -2.22, 22.22)
        elif p.face == "alert":
            elbow = (side * 5.17, 0, 10.1)
            hand = (side * 5.72, 0, 7.24)
        else:
            swing = phase * (0.44 if p.passing else 1.87)
            elbow = (side * 4.97 + p.shift, 0.6 * swing, 10.1 + p.rise)
            hand = (side * 5.38 + p.shift, -0.65 + swing,
                    7.4 + p.rise + 0.17 * abs(swing))
            if p.face == "blink":
                hand = (side * 5.38, -1, 7.72)
        rig.arms[i] = shoulder, elbow, hand
    return rig


def _legs(rig, cloth):
    xyz = rig.X, rig.Y, rig.Z
    for hip, knee, ankle, toe, _ in rig.legs:
        leg = smin(sd_capsule(*xyz, *hip, *knee, 1.42, 1.18),
                   sd_capsule(*xyz, *knee, *ankle, 1.2, 0.92), 0.32)
        rig.col = put(rig.col, leg <= 0, shade(leg, RAMPS["skin"]))
        ax, ay, az = ankle
        end = np.add(ankle, toe)
        heel = (ax, ay + 0.38, az - 0.7)
        shoe = sd_capsule(*xyz, *heel, *end, 1.21, 1.24)
        depth = Rig.along(*xyz, heel, end)
        h = rig.Z - (heel[2] + depth * (end[2] - heel[2]))
        color = put(cloth.blouse[3], h > 0.12, cloth.blouse[2])
        color = put(color, h < -0.52, P["DARK_DEEP"])
        color = put(color, (h > 0.5) & (depth > 0) & (depth < 0.79) & (np.abs(rig.X - ax) < 0.68), P["SKIN_MID"])
        rig.col = put(rig.col, shoe <= 0, color)


def _clothes(rig, p, cloth):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    top = sd_round_box(x, y, z, 0, -0.15, 12.21, 3.43, 2.45, 2.79, 1.35)
    color = shade(top, cloth.blouse, light=(0, -0.14, 0.99))
    neckline = z - 0.23 * ax**2
    color = put(color, (y > 1.6) & (z > 11.1), cloth.blouse[1])
    color = put(color, (z > 11.15) & (ax < 2.45) & (y < -1.6), cloth.blouse[0])
    color = put(color, neckline > 12.35, cloth.blouse[3])
    color = put(color, neckline > 13.18, P["SKIN_SHADE"])
    color = put(color, (ax < 0.4) & (z > 11.6) & (z < 12.5) & (y < 0), cloth.blouse[2])
    rig.col = put(rig.col, top <= 0, color)

    flare = np.clip((10 - z) / 5, 0, 1)
    u = x - p.sway * flare
    # The triangular highlight follows a fold as it widens towards the hem.
    angle = np.arctan2(u, -1.35 * y)
    fold = np.cos(8 * angle + 0.6)
    r = 3.23 + flare * (1.62 + 0.14 * fold)
    hem = 4.84 - 0.16 * fold + 0.015 * u * u + p.sway * u * 0.11
    skirt = np.hypot(u, y * (1.35 - 0.07 * abs(p.lead) * flare)) - r
    color = put(cloth.skirt[2], (fold > -0.57) & (z > hem + 0.8), cloth.skirt[1])
    color = put(color, (np.abs(u + 1) < 0.4 + 1.76 * flare) & (z > hem + 1.15), cloth.skirt[0])
    color = put(color, z < hem + 0.61, cloth.skirt[3])
    rig.col = put(rig.col, (skirt <= 0) & (z >= hem) & (z < 10.3), color)
    belt = sd_round_box(x, y, z, 0, 0, 10.16, 3.52, 2.69, 0.55, 0.32)
    rig.col = put(rig.col, belt <= 0, P["DARK_DEEP"])


def _arms(rig, p, cloth):
    xyz = rig.X, rig.Y, rig.Z
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        t = Rig.along(*xyz, shoulder, elbow)
        sleeve = sd_capsule(*xyz, *shoulder, *elbow, 1.77, 1.46)
        sleeve = np.maximum(sleeve, (t - 1.07) * 3)
        color = shade(sleeve, cloth.blouse, light=(0, -0.5, 0.86))
        color = put(color, (t < 0.62) & (t > 0.03), cloth.blouse[1])
        color = put(color, t > 0.65, cloth.blouse[3])
        rig.col = put(rig.col, sleeve <= 0, color)
        arm = sd_capsule(*xyz, *elbow, *hand, 1.06, 0.88)
        palm = sd_ellipsoid(*xyz, *hand, 1.12, 1.16, 1.36)
        if p.raised:
            # The heel of each palm sits at the temple. Fingers extend just past the fringe.
            palm = sd_round_box(*xyz, *hand, 1.26, 1.22, 1.68, 0.86)
            thumb = sd_ellipsoid(*xyz, side * 5.69, -3.44, 21.76, 0.74, 0.61, 0.85)
            palm = smin(palm, thumb, 0.18)
        arm = smin(arm, palm, 0.26)
        color = shade(arm, ramp("SKIN_HI", "SKIN_MID", "SKIN_MID", "SKIN_SHADE"), light=(0, -0.56, 0.83))
        if side > 0:
            along = Rig.along(*xyz, elbow, hand)
            band = np.abs(along - 0.61) < (0.115 if p.raised else 0.16)
            color = put(color, band, P["HAIR_BASE"])
            arm = put(arm, band, arm - 0.18)
        rig.col = put(rig.col, (arm <= 0) & (t > 1.04), color)


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    a = np.abs(x)
    head, _, _ = chibi_head(x, y, z, RAMPS["skin"], ears=False)
    # The cheek recedes one pixel per pixel across the eye, showing the same pupil in profile.
    depth = 6.48 - 0.90 * a - 0.21 * np.maximum(16.9 - z, 0)**2
    cheek = (z > 14.85) & (z < 22) & (a < 4.4) & (y < 0)
    head = put(head, cheek, -y < depth)
    nose = sd_ellipsoid(x, y, z, 0, -6.23, 17.5, 0.55, 0.84, 0.49)
    head |= nose <= 0
    skin = put(P["SKIN_HI"], (a > 3.1) | (z < 15.5) | (z > 20.25), P["SKIN_MID"])
    skin = put(skin, (z < 14.85) | (a > 4.5), P["SKIN_SHADE"])
    skin = put(skin, (a > 2.62) & (a < 3.65) & (y < -2.6) & (np.abs(z - 16.9) < 0.4), P["BLUSH"])
    # The orbit camera sees the outer corner from above.
    level = z + 0.57 * (a - 0.5) - 0.52
    eye = (y < -3.4) & (a > 0.5) & (a < 2.5)
    ink = P["EYE_PUPIL"]
    if p.face == "blink":
        skin = put(skin, eye & (abs(level - 17.85) < 0.41), ink)
        skin = put(skin, eye & (abs(level - 20.25) < 0.26), P["SKIN_SHADE"])
    else:
        white = eye & (level > 16.97) & (level < 20.15)
        skin = put(skin, white, P["EYE_WHITE"])
        skin = put(skin, white & (level > 19.15), P["NG_2"])
        pupil = white & (a < 1.5)
        if p.face == "alert":
            pupil &= abs(z - 18.5) < 0.5
            skin = put(skin, white & (a < 1.5), P["EYE_WHITE"])
        skin = put(skin, pupil, ink)
        if p.face == "open":
            gleam = pupil & (abs(level - 18.83) < 0.26)
            skin = put(skin, gleam, P["NG_3"])
            skin = put(skin, gleam & (a > 1), P["EYE_SPARK"])
        skin = put(skin, eye & (abs(level - 20.53) < 0.5), ink)
    if p.face != "alert":
        smile = (a < 1.12) & (abs(z - 15.5 - 0.75 * a) < 0.28)
        skin = put(skin, (y < -4.7) & smile, P["MOUTH"])
    rig.col = put(rig.col, head, skin)
    ear = sd_ellipsoid(a, y, z, 5.44, -0.59, 18.05, 1.26, 1.38, 1.63)
    color = put(P["SKIN_MID"], (y < -0.7) & (z > 18), P["SKIN_HI"])
    hollow = ((y + 0.79) / 0.7)**2 + ((z - 18) / 0.85)**2 < 1
    rig.col = put(rig.col, ear <= 0, put(color, hollow, P["SKIN_SHADE"]))


def _bob(rig, p, hair):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    drop = np.clip((21 - z) / 7, 0, 1)
    u = x - p.hair * drop**2
    z = z + p.hair * x * drop / 8
    a = np.abs(u)
    # The back falls straight, then rolls under at the tips. Centre locks hang lowest.
    curl = np.clip((18.6 - z) / 3.9, 0, 1)**2
    angle = np.arctan2(u, y)
    strand = np.cos(14 * angle + 0.12 * drop)
    radius = 6.48 - 1.3 * curl + 0.17 * strand * drop
    length = 14.64 + 0.29 * a - 0.55 * strand
    cap = np.hypot(np.hypot(u, y - 0.4), np.maximum(z - 22.2, 0) * 1.11) - radius
    edge = np.maximum(length - z, -0.58 - y)
    back = np.maximum(cap, edge)
    # Fan the fringe out from a small part just off centre, with a notch over the nose.
    fringe = sd_ellipsoid(x, y, z, 0, -0.7, 22.1, 6.62, 6.38, 5.94)
    cut = 22.57 - 0.29 * a + 1.28 * np.maximum(0, 1 - abs(x + 0.55))
    cut += 0.78 * np.cos(2.84 * x / (1 + 0.08 * (23 - z)))
    parting = np.abs(x + 0.42 - 0.08 * y)
    groove = np.abs(np.sin(1.37 * (x + 0.54) / np.maximum(0.7, 1 + 0.1 * (23 - z))))
    fringe += np.maximum(0, 0.62 - groove) * np.clip((26 - z) / 2, 0, 1)
    fringe = np.maximum(fringe, cut - z)
    bob = smin(back, fringe, 0.45)
    lock = sd_capsule(a, y, z, 5.24, -2.62, 22, 4.76, -2.1, 17.95, 1.14, 0.55)
    bob = smin(bob, lock, 0.33)
    bob += np.maximum(0, 0.64 - parting) * np.clip((z - 24) / 2, 0, 1) * (y < 0)
    color = put(hair[1], (z < 18.0) | ((strand < -0.38) & (z < 23.2)), hair[2])
    tips = (back < fringe) & ((z < length + 0.84) | ((strand < -0.7) & (z < 18)))
    color = put(color, tips | (lock < 0.25), hair[3])
    bangs = y < -0.6
    color = put(color, bangs & ((z < cut + 1.57) | ((groove < 0.52) & (z < 24.7))), hair[2])
    color = put(color, bangs & ((z < cut + 0.84) | ((groove < 0.26) & (z < 23.4))), hair[3])
    glint = (np.abs(z - 26.85 + 0.10 * x**2) < 0.54) & (a > 0.51) & (a < 5.1)
    color = put(color, glint & (groove > 0.3), hair[0])
    color = put(color, (z > 25) & (parting < 0.48) & (y < -1), hair[2])
    rig.col = put(rig.col, bob <= 0, color)


def _ticks(rig, p):
    # The marks are on screen right except in the mirrored east drawing.
    def point(r, z):
        if p.ticks == "startled_side":
            return 0, r, z
        return (-r if p.ticks == "startled_back" else r), 0, z

    rays = ((3, 29.5, 0.19, 1.22), (5.67, 28.15, 0.86, 1), (7.58, 25.94, 1.08, 0.52))
    for r, z, dr, dz in rays:
        if p.beat == 2:
            dot = np.round(point(r + 1.75 * dr, z + 1.75 * dz))
            mark = sd_round_box(rig.X, rig.Y, rig.Z, *dot, 0.5, 0.5, 0.5, 0.06)
        else:
            k = 1.87 if p.beat else 1
            mark = sd_capsule(rig.X, rig.Y, rig.Z, *point(r, z), *point(r + k * dr, z + k * dz), 0.53, 0.63)
        rig.col = put(rig.col, mark <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    cloth = _OUTFITS[char_name]
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig, cloth)
    _clothes(rig, p, cloth)
    _face(rig, p)
    _bob(rig, p, cloth.hair)
    _arms(rig, p, cloth)
    if p.ticks:
        _ticks(rig, p)
    return rig.finish().astype(np.uint8, copy=False)
