"""Chi-Chi, CharacterDef 33. Joint positions in GBA pixels, facing -Y, her left at +X."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

_HAIR = ramp("HAIR_MID", "HAIR_BASE", "HAIR_DEEP", "HAIR_DEEP")
_BAND = ramp("HOT_SH", "PINK_DEEP", "PINK_DEEP", "PINK_DEEP")
_GOLD = ramp("FIRE_HI", "FIRE_MID", "FIRE_MID", "GI_ORG_MID")
_EDGE = ramp("RED_HI", "BANDANA_SH", "BANDANA_DEEP", "RED_SH")
_SHAWL = ramp("NG_4", "NG_5", "NG_6", "DARK_SH")
_SASH = ramp("DARK_SH", "DARK_DEEP", "HAIR_DEEP", "HAIR_DEEP")
_SLEEVE = ramp("WHITE_HI", "NG_1", "NG_3", "NG_5")
_CLOTH = ramp("FW_2", "GEM_BLUE", "CB_MID", "CB_DEEP")
_SHOE = ramp("HOT_SH", "PINK_DEEP", "PINK_DEEP", "PINK_DEEP")
_TILT = np.sqrt(0.5)  # the bun leans back 45 degrees in the profile drawing


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (-5, 0, 0)
    rise: float = 0
    shift: float = 0
    right: tuple = ((-5.2, 0.2, 11.3), (-5.95, -0.5, 8))
    left: tuple = ((5.2, 0.2, 11.3), (5.95, -0.5, 8))
    lead: int = 0
    passing: bool = False
    face: str = "open"
    sway: float = 0
    flare: float = 0
    bun: tuple = (0, 0)
    ticks: str = ""


def _walk(lead, passing):
    """`lead` is the side whose foot is ahead, or planted while the other passes."""
    if passing:
        return Pose(lead=lead, passing=True, turn=(2, 3 * lead, lead), look=(-5, 0, -lead), shift=0.45 * lead,
                    right=((-5.2, 0.3, 11.2), (-5.8, -0.9 - 0.7 * lead, 8)),
                    left=((5.2, 0.3, 11.2), (5.8, -0.9 + 0.7 * lead, 8)),
                    sway=0.5 * lead, bun=(-0.3 * lead, 0.3))
    ahead, back = (5.1, -1.6, 10.2), (5.3, 1.9, 10.3)
    near, far = (4.9, -4.3, 8), (6.2, 3, 7.9)
    arms = [((s * e[0], *e[1:]), (s * h[0], *h[1:]))
            for s in (-1, 1) for e, h in ((back, far) if s == lead else (ahead, near),)]
    return Pose(lead=lead, rise=-1, turn=(5, 11 * lead, -2 * lead), look=(-6, -2 * lead, lead), shift=0.2 * lead,
                right=arms[0], left=arms[1], sway=-1.15 * lead, flare=1.5, bun=(0.35 * lead, -0.35))


_IDLE = Pose()
# In every animation 4 frame the pupils shrink to one pixel.
_AGHAST = Pose(face="aghast", rise=-0.35, turn=(4, 0, 0), look=(-5, 0, 0),
               right=((-5.5, 0.5, 11), (-5.9, -1.3, 8.2)), left=((5.5, 0.5, 11), (5.9, -1.3, 8.2)))
_ALARM = Pose(face="cry", rise=1, turn=(-4, 0, 0), look=(-13, 0, 0), flare=0.35, bun=(0, 0.35),
              right=((-6, 1.2, 18.5), (-6.7, 2, 23.8)), left=((6, 1.2, 18.5), (6.7, 2, 23.8)))
_DROOP = replace(_AGHAST, rise=-0.7, turn=(6, 0, 0), look=(-3, 0, 0), flare=0.6, bun=(0, -0.5),
                 right=((-5.7, 0.8, 11), (-6.2, -0.6, 7.7)), left=((5.7, 0.8, 11), (6.2, -0.6, 7.7)))

POSES = {
    "idle_0": _IDLE,
    "idle_1": Pose(face="blink", look=(-5.5, 3, 2), sway=0.25, bun=(-0.25, 0),
                   right=((-5.35, 0, 11.6), (-5.9, -1.3, 8.5)), left=((5.35, 0, 11.6), (5.9, -1.3, 8.5))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    "startled_0": _AGHAST,
    "startled_1": replace(_ALARM, ticks="front"),
    "startled_side_1": replace(_ALARM, ticks="side"),
    "startled_2": replace(_DROOP, ticks="front"),
    "startled_side_2": replace(_DROOP, ticks="side"),
    # The same drawing as the first throw without its ticks. The wrists follow through.
    "startled_3": replace(_ALARM, look=(-10, 0, 0), bun=(0, -0.3), flare=0.7,
                          right=((-6.3, 0.9, 18.3), (-7.1, 0.9, 23.5)), left=((6.3, 0.9, 18.3), (7.1, 0.9, 23.5))),
}

_STRIDE = tuple(f"walk_{i}" for i in range(4))
_OPPOSITE = _STRIDE[2:] + _STRIDE[:2]
_AXIAL = tuple(f"startled_{i}" for i in range(4))
_PROFILE = ("startled_0", "startled_side_1", "startled_side_2", "startled_3")
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    # The left foot leads first facing south and east, the right foot facing north and west.
    1: (_STRIDE, _OPPOSITE, _OPPOSITE, _STRIDE),
    4: (_AXIAL, _AXIAL, _PROFILE, _PROFILE),
}


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0, 1.1 + p.rise), torso_rot=p.turn, head_rot=p.look,
                         grid_pad=(48, 48, 72))
    rig = Rig(data, head_k=1.04)
    for i, (s, arm) in enumerate(((-1, p.right), (1, p.left))):
        phase = p.lead * s
        lift = 1.3 if p.passing and phase < 0 else 0
        stride = (0.5 * phase if p.passing else 3.4 * phase) if p.lead else 0
        roll = 0.7 if phase < 0 and not p.passing else 0
        hip = rig.world_of_torso((s * 1.75, 0, 7.6))
        ankle = (s * (2.7 if p.lead else 3.1), 0.4 - stride + lift, 1.9 + lift + roll)
        knee = ((hip[0] + ankle[0]) / 2 + 0.3 * s, ankle[1] * 0.45 - 0.7 - 1.2 * lift, 5.3 + 0.5 * lift + 0.4 * p.rise)
        rig.legs[i] = hip, knee, ankle, (s * 0.35, -1.9, -0.75 - roll), not lift and not roll
        rig.arms[i] = rig.world_of_torso((s * 3.75, 0, 12.9)), *arm
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, _ in rig.legs:
        heel = np.add(ankle, (0, 0.5, -0.65))
        tip = np.add(ankle, toe)
        shoe = np.maximum(sd_capsule(*xyz, *heel, *tip, 1.3, 1.15), -rig.Z)
        color = shade(shoe, _SHOE, t=(0.8, 0, -0.5))
        sole = tip[2] + (heel[2] - tip[2]) * np.clip(Rig.along(*xyz, tip, heel), 0, 1) - 0.65
        col = put(col, shoe <= 0, put(color, rig.Z < sole, P["DARK_SH"]))
        # Full trousers gathered above the slipper.
        cuff = np.add(ankle, (0, 0, 1.15))
        thigh = sd_capsule(*xyz, *hip, *knee, 1.75, 1.95)
        shin = sd_capsule(*xyz, *knee, *cuff, 1.95, 1.8)
        d = smin(thigh, shin, 0.5)
        color = shade(d, _CLOTH, t=(0.62, 0.0, -0.45))
        fold = np.abs(rig.X - knee[0] + 0.25 * (rig.Z - 5)) < 0.3
        color = put(color, fold & (rig.Z < 7) & (rig.Y < knee[1]), P["FW_2"])
        color = put(color, Rig.along(*xyz, knee, cuff) > 1.2, P["CB_DEEP"])
        col = put(col, d <= 0, color)
    rig.col = col


def _tunic(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    chest = sd_round_box(x, y, z, 0, 0, 11.3, 3.45, 2.35, 2.7, 1.2)
    neck = sd_capsule(x, y, z, 0, 0, 13, 0, 0, 15.4, 2, 1.7)
    col = put(rig.col, neck <= 0, P["SKIN_SHADE"])
    col = put(col, chest <= 0, shade(chest, _GOLD))

    # One skirt shell. The arched side slits leave the red-edged front and back panels,
    # which swing to opposite sides so each uncovers the striding leg.
    t = np.clip((9 - z) / 6.2, 0, 1)
    u = x + np.sign(y) * p.sway * t
    v = np.maximum(np.abs(y) - (0.65 + p.flare) * t, 0)
    shell = np.abs(sd_round_box(u, v, z, 0, 0, 5.9, 3.85, 2.85, 4.6, 1.1) + 0.45) - 0.45
    half = 2.75 + 3.6 * np.clip((z - 7) / 2, 0, 1)**2
    hem = 2.75 + 0.05 * u**2
    panel = (shell <= 0) & (z < 9.6) & (z > hem) & (np.abs(u) < half)
    face = np.where(y < 0, u, -u)
    color = put(np.full_like(col, P["FIRE_MID"]), face < 0.7, P["FIRE_HI"])
    color = put(color, np.abs(face + 0.75 + 0.1 * (z - 3)) < 0.27, P["AMBER_HI"])
    border = (half - np.abs(u) < 0.75) | (z < hem + 0.8)
    color = put(color, border, P["BANDANA_SH"])
    color = put(color, border & ((face > 1) | (z < hem + 0.4)), P["BANDANA_DEEP"])
    col = put(col, panel, color)

    sash = sd_round_box(x, y, z, 0, 0, 9.95, 3.7, 2.75, 0.85, 0.4)
    knot = sd_ellipsoid(x, y, z, 0, 2.9, 9.7, 0.95, 0.65, 0.8)
    tail = sd_capsule(x, y, z, 0, 3.1, 9.4, 0.3 * p.sway, 3.4 + 0.5 * p.flare, 8.3, 0.5, 0.42)
    sash = np.minimum(sash, np.minimum(knot, tail))
    col = put(col, sash <= 0, shade(sash, _SASH))

    # The shawl closes to a point over the sash, front and back alike.
    edge = z - 8.75 - ax
    wrap = sd_round_box(x, y, z, 0, 0, 11.7, 4.15, 2.85, 2.55, 1.35)
    collar = sd_ellipsoid(x, y, z, 0, 0.1, 14, 3.3, 2.9, 1.1)
    cape = smin(wrap, collar, 0.5)
    color = shade(cape, _SHAWL)
    front = y < -1
    color = put(color, front & (z < 13.2), P["HAIR_DEEP"])
    color = put(color, front & (z < 13) & (np.abs(ax - 1.6 - 0.45 * (z - 11)) < 0.28), P["NG_6"])
    throat = front & (ax < 0.5 * (z - 13))
    notch = front & (ax < 0.45 * (12.3 - z))
    color = put(color, throat | notch, P["FIRE_MID"])
    color = put(color, edge < 1, P["FIRE_MID"])
    color = put(color, (edge < 1) & (x * np.sign(y) > 0), P["FIRE_HI"])
    color = put(color, edge < 0.3, P["BANDANA_SH"])
    rig.col = put(col, (cape <= 0) & (edge > -0.25) & (z > 10.7), color)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        fist = sd_round_box(*xyz, *hand, 1, 1.05, 1.15, 0.75)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.8 * s, hand[1] - 0.5, hand[2] + 0.3, 0.5, 0.6, 0.65)
        fist = smin(fist, thumb, 0.2)
        col = put(col, fist <= 0, shade(fist, RAMPS["skin"]))
        # A straight sleeve that widens at the cuff.
        cuff = np.add(elbow, 0.7 * np.subtract(hand, elbow))
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.45, 1.4)
        fore = sd_capsule(*xyz, *elbow, *cuff, 1.4, 1.62)
        t = Rig.along(*xyz, elbow, hand)
        d = smin(upper, np.maximum(fore, 2.5 * (t - 0.78)), 0.35)
        color = shade(d, _SLEEVE, t=(0.22, -0.3, -0.75))
        color = put(color, (t > 0.62) & (fore < upper), P["NG_3"])
        col = put(col, (d <= 0) & (rig.col == 0), color)
    rig.col = col


def _face(rig, p):
    k = rig.head_k
    mask, color, _ = chibi_head(rig.Hx, rig.Hy, rig.Hz, RAMPS["skin"], ears=False)
    a, d, h = np.abs(rig.Hx) * k, -rig.Hy * k, (rig.Hz - 14.4) * k
    # The eye lies on a sloped cheek, so front and profile show the same pupil and white.
    plane = np.interp(a, (0.5, 1.5, 2.6, 4.2), (6.6, 5.8, 4.8, 2.9)) - 0.16 * np.maximum(1.5 - h, 0)**2
    zone = (h > 0.2) & (h < 7) & (a < 4)
    mask = (mask & (h < 7) & (a < 4.7) & ((d <= plane) | ~zone)) | (zone & (d > 0) & (d <= plane))
    color = put(color, zone & (d > 1), P["SKIN_HI"])
    color = put(color, zone & (d > 1) & (a > 2.6), P["SKIN_MID"])
    nose = sd_ellipsoid(a, d, h, 0, 6.55, 2.55, 0.62, 0.75, 0.6)
    mask |= nose <= 0
    front = d > 2
    color = put(color, front & (h < 0.75), P["SKIN_SHADE"])
    color = put(color, front & (h > 6.35), P["SKIN_SHADE"])
    lash = P["EYE_PUPIL"]
    # Seen from above, a line that recedes along the cheek climbs. Lower its outer end to level it.
    level = h + np.tan(np.radians(30 + 0.65 * p.look[0])) * (6.6 - plane)
    if p.face == "blink":
        color = put(color, front & (a > 0.6) & (a < 3) & (np.abs(level - 2.9) < 0.48), lash)
        color = put(color, front & (a > 0.5) & (a < 3) & (np.abs(level - 5.6) < 0.42), P["SKIN_DEEP"])
    else:
        eye = front & (a > 0.5) & (a < 2.6) & (level > 2.35) & (level < 5.2)
        color = put(color, eye, P["EYE_WHITE"])
        pupil = eye & (a < 1.52) & (level < 4.4)
        if p.face != "open":
            color = put(color, pupil, P["NG_1"])
            pupil &= level > 3.2
        color = put(color, eye & (level > 4.35), P["BOAR_GREY"])
        color = put(color, pupil, lash)
        color = put(color, front & (a > 0.5) & (a < 3.1) & (np.abs(level - 5.6) < 0.53), lash)
    if p.face == "cry":
        color = put(color, front & (a < 1.05) & (np.abs(h - 0.8) < 0.55), P["SHOUT_IN"])
    else:
        color = put(color, front & (a < 0.75) & (np.abs(h - 1.05) < 0.26), P["MOUTH"])
    rig.col = put(rig.col, mask, color)

    for s in (-1, 1):
        x, y = rig.Hx * k * s, rig.Hy * k
        ear = sd_ellipsoid(x, y, h, 5.35, 1.05, 4.1, 0.95, 1.1, 1.45)
        color = put(shade(ear, RAMPS["skin"]), np.hypot(y - 1, h - 4.1) < 0.5, P["SKIN_SHADE"])
        rig.col = put(rig.col, ear <= 0, color)
        # The drop swings with the bun, a beat behind the head.
        ring = sd_ellipsoid(x, y, h, 5.75 + 0.5 * s * p.bun[0], 1 - p.bun[1] * 0.6, 2.1, 0.62, 0.65, 0.8)
        rig.col = put(rig.col, ring <= 0, put(shade(ring, RAMPS["green"]), ring <= 0, P["PIC_MID"]))


def _hair(rig, p):
    k = rig.head_k
    x, y, h = rig.Hx * k, rig.Hy * k, (rig.Hz - 14.4) * k
    ax = np.abs(x)
    cap = sd_ellipsoid(x, y, h, 0, 0.35, 5.9, 6.5, 6.05, 5.75)
    # Hair is drawn up from the nape and shows the ears.
    window = (y < 2.1) & (h < 5.9)
    nape = h < 2.8
    fringe = 6.95 + 1.1 * np.exp(-((ax - 1.05) / 0.4)**2)
    open_face = (y < -1) & (ax < 4) & (h < fringe)
    mask = (cap <= 0) & ~window & ~nape & ~open_face
    bangs = sd_ellipsoid(x, y, h, 0, -0.3, 8.2, 5.8, 5.9, 3.3)
    mask |= (bangs <= 0) & (h > fringe) & (y < 0)
    d = np.minimum(cap, bangs)
    root = (0, 3.2, 9)
    lean = np.array([p.bun[0], p.bun[1], 0]) * 0.6
    band = np.add((0, 4.75, 11.15), lean * 0.4)
    stem = sd_capsule(x, y, h, *root, *band, 3.5, 2.7)
    mask |= stem <= 0
    d = np.minimum(d, stem)
    for s in (-1, 1):
        # Jaw-length locks fall between the cheek and the ear.
        lock = sd_bezier_spike(x, y, h, (4.2 * s, -2.6, 8.4), (5 * s, -3.4, 5), (4.3 * s, -2.2, 0.4),
                               1.35, 1.05, 0.55, steps=8)
        lock = smin(lock, sd_capsule(x, y, h, 4.55 * s, -0.9, 6.5, 4.4 * s, -1.2, 1.7, 1.15, 0.75), 0.3)
        behind = sd_capsule(x, y, h, 4.7 * s, 2.7, 5, 4.6 * s, 2.3, 0.9, 1.2, 0.65)
        mask |= (lock <= 0) | (behind <= 0)
        d = np.minimum(d, np.minimum(lock, behind))
    tail = sd_capsule(x, y, h, 0, 4, 3.8, 0, 3.4, 1.4, 1.75, 1)
    mask |= tail <= 0
    d = np.minimum(d, tail)
    # Combed strands converge on the bun.
    bx, by, bh = x, y - 4.75, h - 11.15
    comb = np.sin(11 * np.arctan2((bh - by) * _TILT, bx))
    color = shade(d, _HAIR, t=(1.1, 0.1, -0.5))
    color = put(color, (comb > 0.86) & (h > 7), P["HAIR_MID"])
    # Indigo glints sit on the fringe, not on the crown.
    glint = (y < -2) & (((np.abs(x + 0.5) < 1) & (np.abs(h - 9.6) < 0.5))
                        | ((np.abs(x + 1) < 0.5) & (h > 8.1) & (h < 9.6))
                        | ((np.abs(ax - 3.1) < 0.5) & (np.abs(h - 8.6) < 0.5)))
    glint |= (ax > 4) & (np.abs(y + 1.2) < 0.55) & (np.abs(h - 8.5) < 0.55)
    rig.col = put(rig.col, mask, put(color, glint, P["JEAN_DEEP"]))

    # Coordinates along and across the bun's axis.
    bx, by, bh = x - band[0], y - band[1], h - band[2]
    along = (by + bh) * _TILT
    across = (bh - by) * _TILT
    knot = sd_ellipsoid(bx - lean[0], across, along, 0, 0, 1.75, 2.65, 2.65, 2.35)
    twist = np.sin(2 * np.arctan2(across, bx) + 2.4 * along)
    color = put(shade(knot, _HAIR, t=(0.86, 0.1, -0.5)), twist > 0.93, P["HAIR_MID"])
    rig.col = put(rig.col, knot <= 0, color)
    ring = np.maximum(np.abs(np.hypot(bx, across) - 2.95) - 0.7, np.abs(along) - 0.68)
    rig.col = put(rig.col, ring <= 0, shade(ring, _BAND, t=(0.8, 0, -0.5)))


def _ticks(rig, p):
    """Three rays over her right shoulder, or ahead of her in profile. They fade to dots."""
    x, y, z = rig.head_pivot
    for reach, height, dr, dz in ((7.6, 9.2, 1.3, 0), (6, 11.8, 1.1, 1.1), (3.4, 13, 0, 1.4)):
        dots = p.face == "aghast"
        if dots:
            reach, height, dr, dz = reach + 0.9, height + 1, 0, 0
        ends = [(x, y - r, z + e) if p.ticks == "side" else (x - r, y, z + e)
                for r, e in ((reach, height), (reach + dr, height + dz))]
        if dots:
            tick = sd_round_box(rig.X, rig.Y, rig.Z, *np.round(ends[0]), 0.5, 0.5, 0.5, 0.05)
        else:
            tick = sd_capsule(rig.X, rig.Y, rig.Z, *ends[0], *ends[1], 0.52)
        rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    assert char_name == "chichi"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _tunic(rig, p)
    _arms(rig)
    _face(rig, p)
    _hair(rig, p)
    if p.ticks:
        _ticks(rig, p)
    return rig.finish()
