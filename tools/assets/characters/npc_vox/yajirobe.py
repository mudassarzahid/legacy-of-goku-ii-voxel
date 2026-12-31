"""Yajirobe (CharacterDef 155). Joint targets are in field pixels, facing -Y."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

# Level across X, so neither half of the face or hair falls into shadow.
LIGHT = (0.0, -0.45, 0.89)
SKIN = ramp("SKIN_W_HI", "SKIN_W_MID", "HAT_SH", "SKIN_W_SHADE")
FLESH = (0.66, 0.16, -0.36)
FUR = ramp("GI_ORG_MID", "BOOT_MID", "GI_ORG_SH", "AMBER_DEEP")
HAIR = ramp("HAIR_MID", "HAIR_BASE", "HAIR_BASE", "HAIR_DEEP")


@dataclass(frozen=True)
class Pose:
    turn: tuple = (5, 0, 0)
    look: tuple = (-3, 0, 0)
    rise: float = 0
    shift: float = 0
    stride: float = 0
    lift: float = 0
    # Arms relative to the shoulder: elbow, then hand.
    right: tuple = ((-1.5, 1.1, -2.7), (-1.0, -1.1, -5.0))
    left: tuple = ((1.5, 1.1, -2.7), (1.0, -1.1, -5.0))
    breath: float = 0
    blink: bool = False
    # Hair tips: sideways sway, backward trail and upward bounce.
    hair: tuple = (0, 0, 0)
    mirror: bool = False


def _walk(side, passing):
    # Unmirrored: the right foot leads at contact, then the left one swings through.
    if passing:
        return Pose(turn=(6, -3, 3), look=(-3, 2, -2), rise=0.75, shift=-0.6, stride=0.3, lift=1.5,
                    right=((-1.6, 0.9, -2.7), (-1.5, -0.9, -5.1)), left=((1.6, 0.8, -2.7), (1.4, -1.2, -5.0)),
                    hair=(0.5, 0.3, 0.8), mirror=side < 0)
    return Pose(turn=(10, 9, -3), look=(-5, -6, 2), rise=-0.75, shift=-0.35, stride=4.0,
                right=((-1.5, 2.0, -2.2), (-1.7, 1.6, -4.9)), left=((1.7, -0.7, -2.8), (0.9, -3.4, -4.4)),
                hair=(-0.5, 0.9, -0.5), mirror=side < 0)


# The drawing only blinks. A slow belly breath and the settling hair ends keep
# him lazy without moving the crown, which sets the preview's framing.
POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(breath=1, blink=True, hair=(0.7, 0, 0),
                   right=((-1.5, 1.0, -2.5), (-0.9, -1.4, -4.7)), left=((1.5, 1.0, -2.5), (0.9, -1.4, -4.7))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}

_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
_OPPOSITE = ("walk_2", "walk_3", "walk_0", "walk_1")
ANIMATIONS = {0: ("idle_0", "idle_1")}
# The rear and east drawings start on the other foot: east is west flipped.
DIRECTIONS = {1: (_WALK, _OPPOSITE, _WALK, _OPPOSITE)}


def _rig(p):
    sign = -1 if p.mirror else 1
    turn, look = ((r[0], sign * r[1], sign * r[2]) for r in (p.turn, p.look))
    rig = Rig(_default_pose(torso_offset=(sign * p.shift, 0.2, p.rise), torso_rot=turn, head_rot=look,
                            head_offset=(0, -0.3, 0), grid_pad=(46, 50, 76)))
    for i, side in enumerate((-1, 1)):
        lead = -sign * side  # +1 for the foot that leads at contact
        swing = p.lift if lead < 0 else 0
        roll = 0.75 if p.stride > 1 and lead < 0 else 0
        y = -lead * p.stride + 0.5 * swing
        hip = rig.world_of_torso((side * 2.3, 0.2, 7.2))
        ankle = (side * 2.75, y, 1.9 + swing + roll)
        knee = (side * 2.95, 0.5 * (hip[1] + y) - 0.8 - 0.4 * swing, 4.4 + 0.5 * swing + 0.3 * p.rise)
        rig.legs[i] = hip, knee, ankle, (side * 0.35, -2.0, -0.75 - roll), not (swing or roll)
        shoulder = rig.world_of_torso((side * 4.55, 0.3, 12.5 + 0.3 * p.breath))
        reach = p.right if lead > 0 else p.left
        rig.arms[i] = shoulder, *(np.add(shoulder, (sign * x, y, z)) for x, y, z in reach)
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, planted in rig.legs:
        leg = smin(sd_capsule(*xyz, *hip, *knee, 2.0, 1.85), sd_capsule(*xyz, *knee, *ankle, 1.85, 1.5), 0.4)
        tip = np.add(ankle, toe)
        heel = np.add(ankle, (0, 0.7, -0.75))
        foot = sd_capsule(*xyz, *heel, *tip, 1.35, 1.5)
        for dx in (-0.85, 0, 0.85):
            foot = smin(foot, sd_ellipsoid(*xyz, tip[0] + dx, tip[1] - 1.05, tip[2] - 0.2, 0.55, 0.8, 0.65), 0.15)
        skin = smin(leg, foot, 0.4)
        color = shade(skin, SKIN, t=FLESH, light=LIGHT)
        # A straw sole and one thong strap; the drawing leaves the foot almost bare.
        t = Rig.along(*xyz, heel, tip)
        ground = 0 if planted else min(heel[2], tip[2]) - 1.5
        color = put(color, (foot < 0.1) & (np.abs(t - 0.62) < 0.13) & (rig.Z > ground + 0.9), P["BROWN_SH"])
        sole = np.maximum(sd_capsule(*xyz, *heel, *np.add(tip, (0, -0.5, 0)), 1.6, 1.75),
                          rig.Z - (heel[2] + (tip[2] - heel[2]) * np.clip(t, 0, 1)) + 0.45)
        if planted:
            skin, sole = np.maximum(skin, -rig.Z), np.maximum(sole, -rig.Z)
        col = put(col, skin <= 0, color)
        col = put(col, sole <= 0, P["BROWN_SH"])
    rig.col = col


def _tunic(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    belly = 0.25 * p.breath
    neck = sd_capsule(x, y, z, 0, -0.2, 13, 0, -0.5, 16, 2.2, 2.1)
    col = put(rig.col, neck <= 0, P["SKIN_W_SHADE"])
    chest = sd_round_box(x, y, z, 0, 0, 11.3, 4.55, 3.3 + belly, 3.2, 1.7)
    paunch = sd_ellipsoid(x, y, z, 0, -0.9, 9.9, 4.3, 3.35 + belly, 2.7)
    body = smin(chest, paunch, 0.6)
    color = shade(body, FUR, light=LIGHT)
    front = y < -1.2
    # Two lapels cross below the bare notch, his left one over the right.
    notch = 0.65 * (z - 11.9)
    color = put(color, front & (np.abs(ax - notch - 0.35) < 0.32) & (z > 11.4), P["AMBER_DEEP"])
    seam = front & (np.abs(x - 0.5 * (z - 11.6)) < 0.33) & (z < 11.8)
    color = put(color, seam, P["AMBER_DEEP"])
    color = put(color, front & (ax < notch), P["SKIN_W_MID"])
    # Worn patches break the flat hide.
    for px, pz in ((-2.6, 11.6), (-1.7, 9.9), (2.9, 12.3), (2.2, 10.2)):
        color = put(color, front & (np.abs(x - px) + np.abs(z - pz) < 0.8), P["GI_ORG_SH"])
    armhole = (ax > 4.0) & (z > 9.6)
    color = put(color, armhole, P["AMBER_DEEP"])
    col = put(col, body <= 0, color)

    t = np.clip((8.6 - z) / 3.6, 0, 1)
    round_ = np.arctan2(x, -y)
    pleat = np.cos(round_ * 14)
    skirt = (np.power(np.power(ax / (4.75 + 0.85 * t), 2.6) + np.power(np.abs(y + 0.2) / (3.9 + 0.7 * t), 2.6),
                      1 / 2.6) - 1) * 4.2 - 0.12 * pleat
    hem = 5.5 + 0.28 * np.cos(round_ * 14)
    skirt = np.maximum(skirt, np.maximum(hem - z, z - 9))
    color = put(np.full_like(rig.col, P["BOOT_MID"]), pleat > 0.35, P["GI_ORG_MID"])
    color = put(color, pleat < -0.72, P["GI_ORG_SH"])
    color = put(color, z < hem + 0.85, P["AMBER_DEEP"])
    col = put(col, skirt <= 0, color)

    belt = sd_round_box(x, y, z, 0, -0.35, 8.75, 4.95, 4.05 + belly, 0.68, 0.4)
    leather = put(np.full_like(rig.col, P["DARK_DEEP"]), (np.abs(y) > 2.5) & (ax < 2.2), P["NG_6"])
    rig.col = put(col, belt <= 0, leather)


def _katana(rig):
    """Sheathed through the belt on his left: pommel ahead, scabbard low behind."""
    xyz = rig.Tx, rig.Ty, rig.Tz
    pommel, guard = np.array((3.9, -5.6, 11.4)), np.array((5.35, -3.5, 9.1))
    tip = np.array((7.8, 4.7, 1.4))
    grip = sd_capsule(*xyz, *pommel, *guard, 0.62)
    t = Rig.along(*xyz, pommel, guard)
    color = put(np.full_like(rig.col, P["DARK_DEEP"]), np.mod(t * 3, 1) < 0.3, P["NG_6"])
    color = put(color, t < 0.12, P["A16_MID"])
    col = put(rig.col, grip <= 0, color)
    sheath = sd_bezier_spike(*xyz, guard, (6.7, 0.9, 4.6), tip, 0.78, 0.8, 0.68, steps=9)
    along = Rig.along(*xyz, guard, tip)
    color = shade(sheath, ramp("DARK_SH", "DARK_DEEP", "HAIR_BASE", "HAIR_DEEP"), light=LIGHT)
    color = put(color, np.abs(along - 0.12) < 0.03, P["A16_SH"])
    col = put(col, sheath <= 0, color)
    axis = (guard - pommel) / np.linalg.norm(guard - pommel)
    offset = [c - g for c, g in zip(xyz, guard, strict=True)]
    depth = sum(o * a for o, a in zip(offset, axis, strict=True))
    radius = np.sqrt(np.maximum(sum(o * o for o in offset) - depth * depth, 0))
    disc = np.maximum(np.abs(depth) - 0.42, radius - 1.12)
    rig.col = put(col, disc <= 0, put(np.full_like(rig.col, P["A16_MID"]), radius > 0.8, P["A16_SH"]))


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.72, 1.55)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.55, 1.25)
        arm = smin(upper, fore, 0.35)
        color = shade(arm, SKIN, t=FLESH, light=LIGHT)
        col = put(col, arm <= 0, color)
        v = Rig.along(*xyz, elbow, hand)
        band = np.maximum(sd_capsule(*xyz, *elbow, *hand, 1.68, 1.5), np.abs(v - 0.5) * 2.6 - 0.48)
        col = put(col, band <= 0, P["DARK_DEEP"])
        fist = smin(sd_round_box(*xyz, *hand, 1.4, 1.45, 1.3, 0.8),
                    sd_ellipsoid(*xyz, hand[0] - side * 0.9, hand[1] - 0.75, hand[2] + 0.5, 0.7, 0.75, 0.7), 0.2)
        color = shade(fist, SKIN, t=FLESH, light=LIGHT)
        knuckle = (np.mod(rig.Z - hand[2], 0.9) < 0.3) & (rig.Y < hand[1] - 1.0) & (rig.Z < hand[2] + 0.3)
        col = put(col, fist <= 0, put(color, knuckle, P["SKIN_W_SHADE"]))
    rig.col = col


def _head_sdf(x, y, z):
    """One round, chubby head; the fringe is laid on the same surface."""
    ax = np.abs(x)
    # A gently tapered front lets the one eye per side bend round the corner.
    taper = np.clip(-y / 3, 0, 1) ** 2 * np.exp(-((z - 17.9) / 2.1) ** 2)
    power = 2 - 0.85 * taper
    round_ = np.power(np.power(ax / 5.0, power) + np.power(np.abs(y + 0.1) / 4.95, power), 1 / power)
    skull = (np.hypot(round_, (z - 19) / 5.5) - 1) * 4.95
    cheeks = sd_ellipsoid(x, y, z, 0, -0.4, 15.9, 5.25, 4.35, 2.2)
    chin = sd_ellipsoid(x, y, z, 0, -1.3, 14.9, 4.0, 3.2, 1.5)
    # The low bridge keeps skin ahead of the pupil in profile, as it is drawn.
    bridge = sd_ellipsoid(x, y, z, 0, -4.4, 17.3, 0.8, 1.2, 2.3)
    return smin(smin(smin(skull, cheeks, 0.8), chin, 1.0), bridge, 0.25)


def _face_level(y, z):
    # The cheeks recede, so lines drop a little outward to look level from above.
    return z + np.clip(0.5 * (y + 4.7), 0, 0.9)


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    nose = sd_ellipsoid(x, y, z, 0, -4.9, 16.0, 0.7, 1.05, 0.65)
    skull = _head_sdf(x, y, z)
    head = smin(skull, nose, 0.35)
    color = shade(head, SKIN, t=(-0.05, -0.5, -0.8), light=LIGHT)
    color = put(color, (z < 14.4) & (y > -3.2), P["SKIN_W_SHADE"])
    front = (y < -1.4) & (nose > 0.1)
    level = _face_level(y, z)
    if p.blink:
        color = put(color, front & (ax > 0.6) & (ax < 2.9) & (np.abs(level - 17.5) < 0.45), P["SKIN_W_SHADE"])
    else:
        eye = front & (ax > 0.55) & (ax < 2.7) & (level > 16.05) & (level < 18.8)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, eye & (ax < 1.65) & (level > 16.75), P["EYE_PUPIL"])
        # The heavy lid, level: he looks bored, not angry.
        color = put(color, front & (ax > 0.55) & (ax < 2.9) & (np.abs(level - 19.05) < 0.27), P["NG_5"])
    color = put(color, front & (ax > 0.6) & (ax < 2.6) & (level > 19.35) & (level < 20.9), P["HAIR_BASE"])
    color = put(color, (y < -3) & (ax < 0.8) & (np.abs(z - 14.75) < 0.26), P["SKIN_W_SHADE"])
    rig.col = put(rig.col, head <= 0, color)


# Root, bend and tip of each lock in the head frame, then its radii. The last
# value says how much of the hair's sway the tip takes.
LOCKS = (
    # Crown tufts leaning to his right, and the ones that break the other way.
    ((-1.5, 0, 25), (-2.0, -1.0, 28.2), (-4.4, -2.4, 28.8), 2.3, 1.4, 0.45, 0),
    ((1.8, 1.4, 25), (2.6, 2.2, 27.8), (4.8, 3.4, 28.2), 2.2, 1.2, 0.45, 0),
    ((-0.6, 3.4, 25), (-0.8, 5.2, 27.2), (-1.0, 7.4, 27.0), 2.3, 1.3, 0.45, 0),
    ((-3, 0, 25), (-4.8, 0.4, 27.2), (-7.0, 0.6, 26.8), 2.1, 1.2, 0.45, 0),
    ((3.5, 0, 24.5), (5.2, -0.4, 26.0), (7.2, -0.6, 25.4), 2.0, 1.2, 0.45, 0),
    # Forward overhang seen in profile.
    ((-0.8, -2, 25), (-1.0, -4.4, 27.9), (-1.0, -6.6, 28.0), 2.2, 1.3, 0.45, 0),
    ((1.6, -2.4, 24.6), (2.4, -5.4, 26.6), (3.0, -7.7, 25.0), 2.0, 1.3, 0.45, 0),
    ((-3.2, -2.4, 24.2), (-4.8, -5.4, 24.8), (-5.2, -7.2, 22.2), 1.9, 1.2, 0.45, 0),
    # Flanks: shaggy points stepping down behind the cheeks to the shoulders.
    ((-4, 1, 23), (-6.4, 0.2, 24.2), (-8.0, -0.6, 22.0), 2.0, 1.3, 0.45, 0),
    ((4.2, 1, 22.4), (6.6, 0.4, 23.6), (8.1, 0.2, 22.2), 2.0, 1.3, 0.45, 0),
    ((-4.4, 2.6, 20.5), (-6.4, 2.6, 20.4), (-7.7, 2.2, 18.0), 1.9, 1.4, 0.45, 0),
    ((4.5, 2.6, 20.5), (6.6, 2.6, 20.0), (7.8, 2.2, 17.4), 1.9, 1.4, 0.45, 0),
    ((-4.6, 2.9, 18.5), (-6.2, 3.1, 17), (-7.0, 2.7, 14.4), 1.8, 1.4, 0.45, 0.3),
    ((4.6, 2.9, 18.5), (6.2, 3.1, 16.6), (7.2, 2.7, 14.0), 1.8, 1.4, 0.45, 0.3),
    # Locks over the front of the shoulders, framing the collar.
    ((-4.8, 2.4, 17.6), (-5.5, 0.6, 14.8), (-3.9, -3.2, 11.8), 1.3, 1.0, 0.45, 0.8),
    ((4.8, 2.4, 17.6), (5.6, 0.6, 14.6), (4.3, -3.2, 11.2), 1.3, 1.0, 0.45, 0.8),
    # The mane: ends at uneven heights so the hide shows between them.
    ((0, 4, 23.5), (-1, 7.6, 24.2), (-1.6, 8.8, 21.6), 2.3, 1.5, 0.45, 0),
    ((2.8, 4, 22), (3.6, 7.2, 21.8), (4.4, 8.6, 19.0), 2.2, 1.5, 0.45, 0.2),
    ((-3, 4, 20.5), (-3.8, 7.0, 20), (-4.8, 8.4, 17.2), 2.2, 1.5, 0.45, 0.4),
    ((0.8, 4.4, 19), (1.2, 7.4, 18.2), (1.6, 8.6, 15.6), 2.2, 1.5, 0.45, 0.6),
    ((-3.8, 3.4, 17), (-4.8, 4.8, 15), (-5.2, 5.2, 12.8), 1.8, 1.2, 0.45, 0.9),
    ((3.9, 3.4, 17), (4.9, 4.8, 14.8), (5.2, 5.2, 12.2), 1.8, 1.2, 0.45, 0.9),
    ((-1.9, 4.2, 17), (-2.4, 5.8, 13.5), (-2.3, 5.4, 9.8), 1.8, 1.1, 0.45, 1),
    ((2.2, 4.2, 17), (2.4, 5.8, 13.8), (2.7, 5.4, 11.0), 1.7, 1.0, 0.45, 1),
    ((0.2, 4.4, 17), (0.2, 6.0, 14.6), (0.4, 5.8, 12.4), 1.7, 0.9, 0.45, 1),
)
# Bangs in arc pixels from the centre line: middle and the height of the tip.
BANGS = ((-7.3, 19.8), (-5.6, 20.1), (-3.9, 19.9), (-1.5, 19.7),
         (1.3, 19.7), (3.4, 19.9), (5.4, 20.1), (7.2, 19.8))
# Slits of forehead between them: middle, half width, and the height range.
SLITS = ((-0.1, 0.5, 19, 21.7), (-2.8, 0.5, 21.2, 22.4), (2.4, 0.5, 21.2, 22.4), (4.4, 0.4, 21.1, 22.0))
# Grey strands: (from, to) across the view plane and height, per side of the head.
STRANDS = {
    "front": (((0.0, 24.6), (0.2, 23.6)), ((-4.0, 23.6), (-4.6, 22.0)), ((-1.0, 23.4), (-1.3, 22.2)),
              ((5.2, 22.6), (5.3, 20.6))),
    "back": (((-5.6, 24.4), (-4.0, 24.2)), ((-1.6, 23.8), (-2.6, 21.6)), ((3.4, 23.4), (4.4, 22.0)),
             ((-2.4, 15.6), (-2.2, 11.6)), ((1.0, 14.8), (1.2, 13.2)), ((4.0, 15.6), (4.8, 13.6))),
    "side": (((-2.0, 25.0), (-2.6, 22.6)), ((-5.2, 24.6), (-5.6, 23.8)), ((0.2, 23), (-0.6, 21.6)),
             ((2.4, 21.8), (2.9, 21.0)), ((2.4, 15.0), (2.2, 13.0))),
}


def _hair(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    sign = -1 if p.mirror else 1
    sway, trail, bounce = p.hair[0] * sign, p.hair[1], p.hair[2]
    # The fringe is a skin-tight sheet, cut back so the face lies just behind it.
    fringe = np.maximum(_head_sdf(x, y, z) - 0.75, 18 - z)
    cap = smin(sd_ellipsoid(x, y, z, 0, 0.9, 22.4, 5.9, 5.9, 4.9), fringe, 0.3)
    arc, level = np.arctan2(x, -y) * 5, 0.5 * (z + _face_level(y, z))
    edge = np.min([tip + 0.7 * np.abs(arc - middle) for middle, tip in BANGS], axis=0)
    bare = level < edge
    for middle, half, low, high in SLITS:
        bare |= (np.abs(arc - middle) < half * np.clip((high - level) / 0.8, 0, 1)) & (level > low - 0.5)
    cap = put(cap, bare & (y < 0.6), 1.0)
    mane = sd_ellipsoid(x, y, z, 0, 3.4, 19, 5.8, 4.3, 5.4)
    d = np.minimum(cap, np.maximum(mane, 1.0 - y))
    for *line, r0, r1, r2, loose in LOCKS:
        root, bend, tip = line
        # The free ends lag; upper tufts only bounce with the step.
        tip = np.add(tip, (sway * (loose + 0.25 * bool(trail)), trail * loose, bounce * (1 - 0.5 * loose)))
        d = smin(d, sd_bezier_spike(x, y, z, root, bend, tip, r0, r1, r2, steps=7), 0.22)
    color = shade(d, HAIR, t=(0.93, 0.1, -0.5), light=LIGHT, curv_k=0.6)
    views = {"front": (x, y < -4), "back": (x, y > 4.5), "side": (y, np.abs(np.abs(x) - 6) < 0.9)}
    for view, strokes in STRANDS.items():
        u, where = views[view]
        for a, b in strokes:
            line = sd_capsule(u, 0, z, a[0], 0, a[1], b[0], 0, b[1], 0.28)
            color = put(color, where & (line <= 0), P["NG_6"])
    rig.col = put(rig.col, d <= 0, color)


def build(char_name, pose_name):
    assert char_name == "yajirobe"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _tunic(rig, p)
    _katana(rig)
    _arms(rig)
    _face(rig, p)
    _hair(rig, p)
    return rig.finish()
