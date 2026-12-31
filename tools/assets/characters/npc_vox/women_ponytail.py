"""Townswomen with a side ponytail, CharacterDefs 150 and 151: one drawing in two sets of colours.

Torso and arm joints are in GBA pixels in the rig's torso frame, facing -Y, her left at +X.
"""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Look:
    skin: tuple
    hair: tuple
    gloss: int
    strand: int
    iris: int
    cloth: tuple
    band: int


LOOKS = {
    "woman_ponytail_green": Look(
        skin=RAMPS["skin"], hair=ramp("BOOT_HI", "GI_ORG_MID", "BOOT_MID", "BOOT_SH"), gloss=P["FIRE_MID"],
        strand=P["BOOT_SH"], iris=P["CYAN_HAIR_MID"], cloth=ramp("PIC_HI", "PIC_MID", "CG_SH", "PIC_SH"),
        band=P["CG_SH"]),
    # Her hair is flat black in the sprite. Only the brown outline separates the locks.
    "woman_ponytail_purple": Look(
        skin=ramp("SKIN_W_HI", "SKIN_W_MID", "SKIN_W_SHADE", "SKIN_W_DEEP"),
        hair=ramp("HAIR_BASE", "HAIR_BASE", "HAIR_DEEP", "HAIR_DEEP"), gloss=P["HAIR_BASE"],
        strand=P["BOOT_SH"], iris=P["BROWN_MID"], cloth=ramp("FP_HI", "LAV_BASE", "FP_SH", "FP_DEEP"),
        band=P["FP_SH"]),
}

_BLOUSE = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")
_BOOT = ramp("OCHRE_MID", "BROWN_MID", "BROWN_SH", "BROWN_DEEP")
_ARM = ((5.05, 0.3, 9.7), (5.5, -0.75, 7.0))


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (-5, 0, 0)
    rise: float = 0
    shift: float = 0
    right: tuple = _ARM  # elbow and hand, mirrored for her right side
    left: tuple = _ARM
    lead: int = 0
    passing: bool = False
    face: str = "open"
    sway: float = 0
    flare: float = 0
    tail: tuple = (0, 0, 0)  # swing of the ponytail's free end
    ticks: str = ""
    burst: float = 0


def _walk(lead, passing):
    """`lead` is the side whose foot is ahead, or planted while the other passes."""
    if passing:
        fore, aft = ((5.1, 0, 9.7), (5.4, -1.5, 7.1)), ((5.1, 0.4, 9.7), (5.5, 0.1, 7.0))
        return Pose(lead=lead, passing=True, turn=(1, 3 * lead, lead), look=(-5, 0, -lead), shift=0.35 * lead,
                    right=fore if lead < 0 else aft, left=aft if lead < 0 else fore, sway=0.4 * lead,
                    tail=(-0.7, 0.2, 0.3) if lead > 0 else (-0.5, -0.1, 0.4))
    fore, aft = ((5.0, -0.9, 9.6), (4.9, -3.0, 7.7)), ((5.0, 1.4, 9.8), (5.7, 2.3, 7.6))
    # The free end arrives a step after the head: wide of her shoulder, then in behind it.
    return Pose(lead=lead, rise=-0.9, turn=(3, 9 * lead, -2 * lead), look=(-6, -2 * lead, lead), shift=0.2 * lead,
                right=fore if lead > 0 else aft, left=aft if lead > 0 else fore, sway=-0.7 * lead, flare=0.8,
                tail=(0.4, 0, -0.6) if lead > 0 else (-1.7, 0.7, -0.3))


_START = Pose(face="shock", look=(-6, 0, 0), right=((5.2, 0.4, 9.8), (5.7, -1.0, 7.3)),
              left=((5.2, 0.4, 9.8), (5.7, -1.0, 7.3)), burst=0.55)
_JOLT = replace(_START, rise=0.25, look=(-7, 0, 0), tail=(0.1, 0, 0.5), burst=1)
_UP = ((5.3, 0.5, 13.2), (5.55, 1.5, 18.2))
_HANDS_UP = Pose(face="shock", rise=0.8, turn=(-2, 0, 0), look=(-8, 0, 0), right=_UP, left=_UP, tail=(1.0, -0.2, 2.6))

POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(face="blink", look=(-4.4, 0, 0), sway=0.12, tail=(0, 0, 0.15),
                   right=((5.1, 0.2, 9.8), (5.5, -1.1, 7.3)), left=((5.1, 0.2, 9.8), (5.5, -1.1, 7.3))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    "startled_0": replace(_START, ticks="front"),
    "startled_1": replace(_JOLT, ticks="front"),
    "startled_2": replace(_HANDS_UP, ticks="front"),
    "startled_side_0": replace(_START, ticks="side"),
    "startled_side_1": replace(_JOLT, ticks="side"),
    "startled_side_2": replace(_HANDS_UP, ticks="side"),
    # The ROM repeats the drawing without its dots. Only the hair settles.
    "startled_3": replace(_HANDS_UP, look=(-7, 0, 0), tail=(0.7, 0.2, 2.0)),
}

_STRIDE = tuple(f"walk_{i}" for i in range(4))
_OPPOSITE = _STRIDE[2:] + _STRIDE[:2]
_AXIAL = tuple(f"startled_{i}" for i in range(4))
_PROFILE = tuple(f"startled_side_{i}" for i in range(3)) + ("startled_3",)
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    # The left foot leads first facing south and east, the right foot facing north and west.
    1: (_STRIDE, _OPPOSITE, _OPPOSITE, _STRIDE),
    # The ticks are over her right shoulder in both axial views and ahead of her in profile.
    4: (_AXIAL, _AXIAL, _PROFILE, _PROFILE),
}


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0, p.rise - 0.9), torso_rot=p.turn, head_rot=p.look,
                         grid_pad=(48, 48, 72))
    rig = Rig(data, neck_up=0.5)
    for i, (s, arm) in enumerate(((-1, p.right), (1, p.left))):
        phase = p.lead * s
        lift = 1.1 if p.passing and phase < 0 else 0
        stride = (0.4 * phase if p.passing else 2.7 * phase) if p.lead else 0
        roll = 0.6 if phase < 0 and not p.passing else 0
        ankle = (s * 1.75, 0.35 - stride + lift, 1.5 + lift + roll)
        hip = rig.world_of_torso((s * 1.6, 0, 5.6))
        rig.legs[i] = hip, ankle, ankle, (s * 0.3, -1.5, -0.35 - roll), not lift and not roll
        rig.arms[i] = tuple(rig.world_of_torso((s * x, y, z)) for x, y, z in ((3.5, 0, 11.7), *arm))
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    for hip, _, ankle, toe, _ in rig.legs:
        shaft = sd_capsule(*xyz, *hip, *ankle, 1.45, 1.3)
        tip = np.add(ankle, toe)
        shoe = np.maximum(smin(shaft, sd_capsule(*xyz, *np.add(ankle, (0, 0.3, -0.2)), *tip, 1.4, 1.3), 0.3), -rig.Z)
        color = shade(shoe, _BOOT, t=(0.72, 0.0, -0.45))
        color = put(color, rig.Z < tip[2] - 0.65, P["BROWN_DEEP"])
        rig.col = put(rig.col, shoe <= 0, color)


def _dress(rig, p, look):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    neck = sd_capsule(x, y, z, 0, 0, 12, 0, 0, 15, 1.9, 1.7)
    col = put(rig.col, neck <= 0, look.skin[2])
    blouse = sd_ellipsoid(x, y, z, 0, 0, 10.2, 3.9, 3.0, 3.9)
    col = put(col, blouse <= 0, shade(blouse, _BLOUSE, t=(-0.1, -0.7, -0.95)))

    # A full skirt gathered at the waist, widest above the hem.
    t = np.clip((7.8 - z) / 4.2, 0, 1)
    u, v = x - p.sway * t, y
    v = np.sign(v) * np.maximum(np.abs(v) - p.flare * t, 0)
    r = np.interp(z, (3.3, 4, 5.2, 6.4, 7.5, 8.3), (3.6, 4.25, 4.65, 4.4, 3.75, 3.5))
    around = np.arctan2(v, u)
    pleat = np.cos(10 * around)
    skirt = np.maximum(np.hypot(u, v * 1.08) - r - 0.12 * pleat * t, np.maximum(3.35 - z, z - 8.3))
    color = shade(skirt, look.cloth, t=(0.4, -0.75, -0.95))
    color = put(color, (pleat < -0.86) & (z < 6.4), look.cloth[2])
    color = put(color, (z > 7.45) | (z < 4.05), look.cloth[2])
    rig.col = put(col, skirt <= 0, color)

    # Two collar points close over a small ribbon.
    ax = np.abs(x)
    collar = sd_round_box(x, y, z, 0, 0, 12.2, 3.1, 2.85, 0.9, 0.75)
    point = sd_capsule(ax, y, z, 1.2, -2.6, 12.2, 2.2, -2.85, 11.0, 0.95, 0.5)
    wings = smin(collar, point, 0.3)
    color = put(shade(wings, _BLOUSE, t=(0.2, -0.35, -0.8)), z < 11.6 - 0.2 * ax, P["NG_3"])
    rig.col = put(rig.col, wings <= 0, color)
    bow = np.minimum(sd_ellipsoid(ax, y, z, 0.95, -3.45, 11.35, 0.95, 0.6, 0.65),
                     sd_ellipsoid(x, y, z, 0, -3.5, 11.3, 0.55, 0.75, 0.6))
    rig.col = put(rig.col, bow <= 0, put(np.full_like(rig.col, look.cloth[1]), ax < 0.5, look.cloth[0]))


def _arms(rig, look):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        fore = sd_capsule(*xyz, *elbow, *hand, 1.05, 0.95)
        palm = sd_round_box(*xyz, *hand, 1.05, 1.1, 1.15, 0.8)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.75 * s, hand[1] - 0.6, hand[2] + 0.2, 0.5, 0.55, 0.65)
        skin = smin(fore, smin(palm, thumb, 0.2), 0.3)
        col = put(col, skin <= 0, shade(skin, look.skin))
        # Puffed to the elbow and gathered into a coloured cuff.
        middle = np.add(shoulder, 0.55 * np.subtract(elbow, shoulder))
        puff = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.55, 1.5), sd_ellipsoid(*xyz, *middle, 1.85, 1.85, 1.75), 0.4)
        t = Rig.along(*xyz, shoulder, elbow)
        sleeve = np.maximum(puff, 2.6 * (t - 1))
        col = put(col, sleeve <= 0, shade(sleeve, _BLOUSE, t=(0.25, -0.3, -0.75)))
        a = Rig.along(*xyz, elbow, hand) * np.linalg.norm(np.subtract(hand, elbow))
        cuff = np.maximum(np.maximum(fore - 0.55, np.abs(a - 0.35) - 0.55), -(t - 0.6) * 3)
        col = put(col, cuff <= 0, shade(cuff, (look.cloth[1], look.cloth[2], look.cloth[2], look.cloth[3])))
    rig.col = col


def _face(rig, p, look):
    mask, _, _ = chibi_head(rig.Hx, rig.Hy, rig.Hz, look.skin, ears=False)
    a, d, h = np.abs(rig.Hx), -rig.Hy, rig.Hz - 14.4
    # One eye lies on a bevelled cheek, so front and profile show the same pupil and white.
    plane = np.interp(a, (0.5, 1.5, 2.6, 4.4), (6.1, 5.2, 4.0, 1.9)) - 0.16 * np.maximum(1.6 - h, 0)**2
    zone = (h > 0.2) & (h < 7) & (a < 4.2)
    mask = (mask & (h < 7) & ((d <= plane) | ~zone)) | (zone & (d > 0) & (d <= plane))
    mask |= sd_ellipsoid(a, d, h, 0, 5.9, 2.2, 0.55, 0.65, 0.55) <= 0
    front = d > 1.6
    color = np.where(front & (a < 4.7), look.skin[0], look.skin[1])
    color = put(color, h < 0.45 + 0.1 * a, look.skin[1])
    color = put(color, (h < 0.2) & (d < 3.5), look.skin[2])
    lash = P["EYE_PUPIL"]
    # Seen from above, a line that recedes along the cheek climbs. Lower its outer end to level it.
    level = h + 0.46 * (6.1 - plane)
    row = np.floor((level - 1.45) / 1.08)
    inner, eye, wing = a < 1.5, (a > 0.5) & (a < 2.5) & front, (a >= 2.5) & (a < 3.4) & front
    if p.face == "blink":
        lid = (a > 0.7) & eye & (np.abs(level - 2.1) < 0.42)
        color = put(color, lid | (wing & (np.abs(level - 2.7) < 0.42)), lash)
    else:
        color = put(color, eye & (row >= 0) & (row < 3), P["EYE_WHITE"])
        color = put(color, eye & (row == 2), P["NG_2"])
        if p.face == "shock":
            color = put(color, eye & inner & (row == 1), lash)
        else:
            color = put(color, eye & inner & (row >= 0) & (row < 3), lash)
            color = put(color, eye & inner & (level > 2.35) & (level < 4.3), look.iris)
        # A gentle arch, falling a little at the outer end, keeps her from looking stern.
        arch = 5.2 - 0.17 * np.maximum(a - 1, 0)**1.5
        color = put(color, (eye | wing) & (np.abs(level - arch) < 0.42), lash)
    if p.face == "shock":
        color = put(color, front & (a < 0.55) & (np.abs(h - 0.95) < 0.4), P["SHOUT_IN"])
    else:
        color = put(color, front & (a < 0.8) & (np.abs(h - 0.85 - 0.3 * a) < 0.27), P["MOUTH"])
    rig.col = put(rig.col, mask, color)

    for s in (-1, 1):
        x, y = rig.Hx * s, rig.Hy
        ear = sd_ellipsoid(x, y, h, 5.2, 1.2, 3.3, 1.0, 1.15, 1.5)
        color = put(shade(ear, look.skin), np.hypot(y - 1.1, h - 3.3) < 0.5, look.skin[2])
        rig.col = put(rig.col, ear <= 0, color)


def _hair(rig, p, look):
    x, y, h = rig.Hx, rig.Hy, rig.Hz - 14.4
    # The fringe hangs level all round and is cut into points. Behind the ears the hair is drawn up.
    around = np.arctan2(x, -y + 0.6)
    saw = np.abs((around * 2.45 + 0.5) % 1 - 0.5) * 2
    hem = 5.5 + 1.1 * saw**2
    cap = sd_ellipsoid(x, y, h, 0, -0.1, 6.9, 6.5, 6.2, 5.0)
    skirt = np.maximum(np.hypot(x, y * 1.03) - 6.45, np.abs(h - 6.6) - 1.4)
    cap = smin(cap, skirt, 0.5)
    crown = (cap <= 0) & (h > hem) & ((y < 2.6) | (h > 6.6))
    back = smin(sd_ellipsoid(x, y, h, 0, 0.9, 5.2, 5.6, 5.1, 5.0),
                sd_ellipsoid(x, y, h, 0, 2.7, 1.3, 3.4, 2.4, 2.2), 0.8)
    nape = (back <= 0) & (y > 1.9 + 0.12 * np.maximum(3 - h, 0))
    d = np.minimum(cap, back)
    color = shade(d, look.hair, t=(0.75, -0.25, -0.8))

    root = np.array((0.8, 3.8, 10.4))
    # Partings between the points close up toward the crown. At the back the locks are combed to the band.
    fringe = y < 2.6
    comb = np.arctan2(x - root[0], root[2] + 1 - h)
    strand = np.where(fringe, saw, np.abs((comb * 2.2 + 0.5) % 1 - 0.5) * 2)
    top = np.where(np.floor(around * 2.45 + 0.5) % 2 == 0, 9.2, 8.0)
    color = put(color, (np.abs(h - 9.3) < 0.9) & fringe & (strand < 0.55), look.gloss)
    color = put(color, ~fringe & (np.abs(x + 1.8) < 1.7) & (np.abs(h - 8.8) < 1.3) & (strand < 0.55), look.gloss)
    parted = np.where(fringe, (strand > 0.6 + 0.07 * (h - hem)) & (h < top), (strand > 0.84) & (h < 6.5))
    color = put(color, parted, look.strand)
    color = put(color, crown & (h < hem + 0.65) & (y < 2.6), look.strand)
    rig.col = put(rig.col, crown | nape, color)
    _ponytail(rig, p, look, root)


def _ponytail(rig, p, look, root):
    x, y, h = rig.Hx, rig.Hy, rig.Hz - 14.4
    swing = np.array(p.tail)
    locks = (
        ((7.3, 4.0, 11.9), (7.7, 4.8, 4.0), 1.6, 3.4, 1.4),
        ((4.8, 7.6, 11.8), (5.3, 7.0, 2.6), 1.6, 3.7, 1.6),
        ((1.6, 8.0, 11.0), (2.1, 7.2, 3.2), 1.5, 3.2, 1.4),
    )
    parts = []
    for bend, end, *radii in locks:
        parts.append(sd_bezier_spike(x, y, h, tuple(root), tuple(np.add(bend, 0.55 * swing)),
                                     tuple(np.add(end, swing)), *radii, steps=10))
    parts = np.array(parts)
    order = np.sort(parts, axis=0)
    d = smin(smin(parts[0], parts[1], 0.4), parts[2], 0.4)
    color = shade(d, look.hair, t=(0.7, -0.25, -0.8))
    # The outline drawn between neighbouring locks.
    color = put(color, (np.abs(h - 9.9) < 1.1) & (np.cos(2.6 * (y - 0.8 * x)) > 0.25), look.gloss)
    color = put(color, (order[1] - order[0] < 0.42) & (h < 11), look.strand)
    crease = (d < 0.7) & (y > 0) & (rig.col > 0) & (h > 1)
    rig.col = put(rig.col, crease, look.strand)
    rig.col = put(rig.col, d <= 0, color)
    axis = np.array((0.5, 0.4, 0.768))
    along = (x - root[0]) * axis[0] + (y - root[1]) * axis[1] + (h - root[2]) * axis[2]
    radial = np.sqrt(np.maximum((x - root[0])**2 + (y - root[1])**2 + (h - root[2])**2 - along**2, 0))
    band = np.maximum(radial - 2.2, np.abs(along - 0.45) - 0.6)
    rig.col = put(rig.col, band <= 0, look.band)


def _ticks(rig, p):
    """Three rays off her right temple, or ahead of her in profile. They grow, then fade to dots."""
    x, y, z = rig.head_pivot
    for reach, height, dr, dz in ((7.4, 8.8, 1.5, 0.3), (6.0, 11.8, 1.2, 1.2), (3.1, 13.7, 0.3, 1.5)):
        reach, height = reach + 0.7 * p.burst, height + 0.7 * p.burst
        a, b = ((x, y - r, z + e) if p.ticks == "side" else (x - r, y, z + e)
                for r, e in ((reach, height), (reach + dr * p.burst, height + dz * p.burst)))
        if p.burst:
            tick = sd_capsule(rig.X, rig.Y, rig.Z, *a, *b, 0.55)
        else:
            tick = sd_round_box(rig.X, rig.Y, rig.Z, *np.round(np.add(a, (0, 0, 1.2))), 0.5, 0.5, 0.5, 0.05)
        rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    look, p = LOOKS[char_name], POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _dress(rig, p, look)
    _arms(rig, look)
    _face(rig, p, look)
    _hair(rig, p, look)
    if p.ticks:
        _ticks(rig, p)
    return rig.finish()
