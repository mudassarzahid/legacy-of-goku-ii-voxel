"""The old townswoman, CharacterDef 101. Joint positions in GBA pixels, facing -Y, her left at +X."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

_LIGHT = (0, -0.5, 0.86)  # centred, so neither side goes dark
_ABOVE = (0, 0, 1)
_SKIN = ramp("SKIN_W_HI", "OCHRE_HI", "HAT_SH", "TAN_MID")
_STOCKING = ramp("HAT_SH", "HAT_SH", "TAN_MID", "SKIN_W_SHADE")
_HAIR = ramp("NG_1", "BOAR_GREY", "NG_3", "NG_4")
_WOOL = ramp("CELL_HI", "CG_MID", "CG_SH", "CG_SH")
_SHOE = ramp("JEAN_MID", "JEAN_SH", "JEAN_DEEP", "MF_NAVY")
_UP, _BACK = np.cos(np.radians(34)), np.sin(np.radians(34))  # the bun leans 45 degrees once the head is raised
_ARM = ((5.2, 0.8, 10.4), (6.5, 1.2, 7.9))


@dataclass(frozen=True)
class Pose:
    turn: tuple = (6, 0, 0)
    look: tuple = (-12, 0, 0)
    rise: float = 0
    shift: float = 0
    right: tuple = _ARM  # elbow and hand, mirrored for her right side
    left: tuple = _ARM
    lead: int = 0
    passing: bool = False
    blink: bool = False
    sway: float = 0  # skirt hem
    bun: tuple = (0, 0)  # drift of the knot, a beat behind the head


def _walk(lead, passing):
    """`lead` is the side whose foot is ahead, or planted while the other passes."""
    if passing:
        fore, aft = ((5.2, 0.4, 10.4), (6.4, -0.6, 8.0)), ((5.2, 0.9, 10.4), (6.5, 0.8, 7.9))
        return Pose(lead=lead, passing=True, turn=(7, 2 * lead, 2 * lead), look=(-12, 0, -2 * lead), rise=0.2,
                    shift=0.45 * lead, right=fore if lead < 0 else aft, left=aft if lead < 0 else fore,
                    sway=0.35 * lead, bun=(-0.35 * lead, 0.25))
    fore, aft = ((5.0, -0.7, 10.2), (5.8, -2.8, 8.3)), ((5.3, 1.7, 10.5), (6.7, 2.7, 8.3))
    return Pose(lead=lead, rise=-0.5, turn=(9, 7 * lead, -lead), look=(-13, -3 * lead, lead), shift=0.15 * lead,
                right=fore if lead > 0 else aft, left=aft if lead > 0 else fore,
                sway=-0.6 * lead, bun=(0.35 * lead, -0.3))


POSES = {
    "idle_0": Pose(),
    # She smiles into the blink with a small tilt of the head, and her hands come up a little.
    "idle_1": Pose(blink=True, look=(-12, 0, 1.6), sway=0.2, bun=(-0.3, 0),
                   right=((5.2, 0.5, 10.5), (6.5, -0.3, 8.3)), left=((5.2, 0.5, 10.5), (6.5, -0.3, 8.3))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
}
_STRIDE = tuple(f"walk_{i}" for i in range(4))
_OPPOSITE = _STRIDE[2:] + _STRIDE[:2]
ANIMATIONS = {0: ("idle_0", "idle_1")}
# The left foot leads first facing south and west, the right foot facing north and east.
DIRECTIONS = {1: (_STRIDE, _OPPOSITE, _STRIDE, _OPPOSITE)}


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0.4, p.rise), torso_rot=p.turn, head_rot=p.look,
                         grid_pad=(48, 48, 72))
    rig = Rig(data)
    for i, (s, arm) in enumerate(((-1, p.right), (1, p.left))):
        phase = p.lead * s
        lift = 1.1 if p.passing and phase < 0 else 0
        stride = (0.3 * phase if p.passing else 2.25 * phase) if p.lead else 0
        roll = 0.6 if phase < 0 and not p.passing else 0
        hip = rig.world_of_torso((s * 1.7, 0.2, 7.2))
        ankle = (s * (1.75 if p.lead else 2.05), 0.5 - stride + 1.3 * lift, 1.8 + lift + roll)
        knee = ((hip[0] + ankle[0]) / 2, 0.45 * ankle[1] - 0.4 - 0.7 * lift, 4.7 + 0.5 * lift + 0.4 * p.rise)
        rig.legs[i] = hip, knee, ankle, (s * 0.35, -1.75, -0.7 - roll), not lift and not roll
        rig.arms[i] = tuple(rig.world_of_torso((s * x, y, z)) for x, y, z in ((3.6, 0.2, 12.7), *arm))
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, _ in rig.legs:
        leg = smin(sd_capsule(*xyz, *hip, *knee, 1.5, 1.35), sd_capsule(*xyz, *knee, *ankle, 1.35, 1.1), 0.35)
        col = put(col, leg <= 0, shade(leg, _STOCKING, light=_LIGHT))
        tip, heel = np.add(ankle, toe), np.add(ankle, (0, 0.6, -0.6))
        shoe = np.maximum(sd_capsule(*xyz, *heel, *tip, 1.3, 1.25), -rig.Z)
        instep = sd_ellipsoid(*xyz, *np.add(ankle, (0, -0.35, 0.65)), 1.0, 1.25, 0.95)
        color = shade(shoe, _SHOE, t=(0.8, 0.2, -0.45), light=_LIGHT)
        color = put(color, instep <= 0, P["TAN_MID"])
        sole = tip[2] + (heel[2] - tip[2]) * np.clip(Rig.along(*xyz, tip, heel), 0, 1) - 0.7
        col = put(col, shoe <= 0, put(color, rig.Z < sole, P["DARK_DEEP"]))
    rig.col = col


def _skirt(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    t = np.clip((9.8 - z) / 4.6, 0, 1)
    u = x - p.sway * t
    wide, deep = 3.5 + 0.6 * t, 2.75 + 0.6 * t
    d = np.maximum((np.hypot(u / wide, y / deep) - 1) * deep, np.abs(z - 7.6) - 2.4)
    # The cloth is brightest over the lap and the seat, with one soft fold beside it.
    across = u * np.sign(-y)
    color = put(np.full_like(rig.col, P["JEAN_SH"]), np.abs(across + 0.4) < 1.9, P["JEAN_MID"])
    color = put(color, np.abs(across - 0.7 - 0.25 * (9 - z)) < 0.28, P["JEAN_SH"])
    color = put(color, np.abs(u) > 3.3, P["JEAN_DEEP"])
    color = put(color, (z < 6.2) | (z > 9.5), P["DARK_DEEP"])
    rig.col = put(rig.col, d <= 0, color)


def _cardigan(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax, front = np.abs(x), y < -0.6
    top = sd_round_box(x, y, z, 0, -0.1, 12, 3.3, 2.5, 2.4, 1.2)
    neck = sd_capsule(x, y, z, 0, 0, 13, 0, -0.1, 15.4, 1.9, 1.7)
    # Violet blouse with a bright blue yoke under an open collar.
    color = put(np.full_like(rig.col, P["BLUE_HI"]), np.abs(z - 12) < 0.55, P["GEM_BLUE"])
    color = put(color, (z < 11.5) & (ax < 0.55), P["JEAN_SH"])
    color = put(color, z < 10.6, P["DARK_DEEP"])
    col = put(rig.col, top <= 0, color)
    throat = (neck <= 0) | ((top <= 0) & front & (z > 12.6 + 0.9 * ax))
    col = put(col, throat, P["HAT_SH"])

    body = smin(sd_round_box(x, y, z, 0, 0.15, 11.9, 4.1, 3.0, 2.7, 1.5),
                sd_ellipsoid(x, y, z, 0, 0.8, 13.9, 3.9, 2.9, 1.3), 0.5)
    gap = 1.55 + 0.22 * np.maximum(z - 12, 0) + 0.12 * np.maximum(11 - z, 0)
    knit = (body <= 0) & ~(front & (ax < gap)) & (z > 9.6 - 0.25 * (y > 0))
    color = shade(body, _WOOL, t=(0.6, -0.12, -0.6), light=_ABOVE)
    color = put(color, (y > 1.8) & (z > 12.2 - 0.15 * ax + 0.4 * np.cos(2.2 * x)), P["CELL_HI"])
    color = put(color, front & (ax < gap + 0.6), P["CG_SH"])  # button band
    color = put(color, z < 10.15, P["CG_SH"])
    rig.col = put(col, knit, color)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        palm = sd_ellipsoid(*xyz, *hand, 1.05, 1.15, 1.15)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.5 * s, hand[1] - 0.9, hand[2] + 0.25, 0.5, 0.55, 0.65)
        d = smin(smin(palm, thumb, 0.2), sd_capsule(*xyz, *elbow, *hand, 1.05, 0.85), 0.3)
        col = put(col, d <= 0, shade(d, _SKIN, light=_LIGHT))
        # Loose sleeves pushed up to the elbow.
        cuff = np.add(elbow, 0.3 * np.subtract(hand, elbow))
        t = Rig.along(*xyz, elbow, hand)
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.6, 1.75)
        fore = np.maximum(sd_capsule(*xyz, *elbow, *cuff, 1.75, 1.7), 2.8 * (t - 0.42))
        d = smin(upper, fore, 0.35)
        color = shade(d, _WOOL, t=(0.6, -0.12, -0.6), light=_ABOVE)
        color = put(color, (t > 0.2) & (fore < upper + 0.3), P["CG_SH"])
        col = put(col, d <= 0, color)
    rig.col = col


def _face(rig, p):
    x, y, h = rig.Hx, rig.Hy, rig.Hz - 14.4
    a, d = np.abs(x), -y
    skull = sd_ellipsoid(x, y, h, 0, 0, 5.5, 5.2, 5.2, 5.2)
    cheeks = sd_ellipsoid(x, y, h, 0, -0.5, 2.9, 5.0, 4.9, 2.8)
    chin = sd_ellipsoid(x, y, h, 0, -1.6, 1.0, 3.2, 3.6, 1.3)
    head = smin(smin(skull, cheeks, 0.8), chin, 0.8)
    # The eye lies on a sloped cheek, so front and profile show the same pupil and white.
    plane = np.interp(a, (0.5, 1.5, 2.6, 4.4), (6.0, 5.0, 3.6, 2.4)) - 0.16 * np.maximum(1.5 - h, 0)**2
    zone = (h > 0.1) & (h < 7.5) & (a < 4.4)
    mask = ((head <= 0) & ((d <= plane) | ~zone)) | (zone & (d > 0) & (d <= plane))
    nose = sd_ellipsoid(a, d, h, 0, 6.0, 2.6, 0.6, 0.95, 0.6)
    mask |= nose <= 0
    front = d > 1.6
    color = shade(head, _SKIN, t=(-0.1, -0.5, -0.8), light=(0, -0.9, 0.44))
    color = put(color, zone & front, P["SKIN_W_HI"])
    color = put(color, zone & front & (a > 2.8), P["OCHRE_HI"])
    color = put(color, front & ((h < 0.7) | (h > 6.6)), P["HAT_SH"])
    # Seen from above, a line that recedes along the cheek climbs. Lower its outer end to level it.
    level = h + 0.32 * (6.0 - plane)
    eyes = front & (a > 0.5)
    if p.blink:
        lid = 2.8 + 0.65 * np.maximum(a - 1.9, 0)
        color = put(color, eyes & (a < 3.3) & (np.abs(level - lid) < 0.4), P["BOAR_DUN"])
    else:
        # A heavy lid and a pouch frame each small pupil.
        color = put(color, eyes & (a < 1.52) & (level > 2.6) & (level < 4.9), P["TAN_MID"])
        color = put(color, eyes & (a > 1.5) & (a < 2.55) & (level > 2.35) & (level < 4.9), P["EYE_WHITE"])
        color = put(color, eyes & (a > 1.5) & (a < 2.55) & (level > 4.1) & (level < 4.9), P["NG_2"])
        color = put(color, eyes & (a < 1.52) & (level > 2.9) & (level < 4.15), P["EYE_PUPIL"])
        color = put(color, eyes & (a < 2.9) & (np.abs(level - 5.4) < 0.3), P["BOAR_DUN"])
    # Laughter lines at the eye and from the nose around a small smile.
    crease = front & (a > 2.9) & (a < 3.9) & (np.abs(np.abs(level - 3.4) - 0.35 * (a - 2.2)) < 0.26)
    crease |= front & (np.abs(a - 1.25 - 0.45 * (2.2 - h)) < 0.27) & (h > 0.9) & (h < 2.2)
    color = put(color, crease, P["HAT_SH"])
    color = put(color, front & (a < 1.6) & (np.abs(h - 0.8 - 0.5 * (a > 0.9)) < 0.26), P["TAN_MID"])
    color = put(color, nose <= 0, P["SKIN_W_HI"])
    color = put(color, (nose <= 0) & (h < 2.2), P["HAT_SH"])
    rig.col = put(rig.col, mask, color)

    ear = sd_ellipsoid(a, y, h, 5.5, 1.3, 3.6, 1.15, 1.25, 1.75)
    color = shade(ear, _SKIN, t=(0.34, -0.3, -0.9), light=_LIGHT)
    color = put(color, (a > 5.9) & (np.hypot(y - 1.1, h - 3.7) < 0.5), P["TAN_MID"])
    rig.col = put(rig.col, ear <= 0, color)


def _hair(rig, p):
    x, y, h = rig.Hx, rig.Hy, rig.Hz - 14.4
    ax = np.abs(x)
    cap = sd_ellipsoid(x, y, h, 0, 0.35, 6.6, 6.5, 5.95, 5.4)
    # Two soft wings fall from the centre parting over the temples.
    fringe = np.interp(ax, (0, 1.6, 2.6, 4.4, 5.6), (9, 7.4, 6.6, 6.2, 5.8))
    fringe = fringe - 0.4 * np.cos(5.2 * (ax - 1.8)) * (ax > 1.2)
    side = np.interp(y, (-2.6, -1.2, 2.2, 2.9), (0, 5.8, 5.5, 2))
    hem = np.where(y < -2.6, fringe, side)
    d = cap
    mask = (cap <= 0) & (h > hem)
    for s in (-1, 1):
        wing = sd_bezier_spike(x, y, h, (1.4 * s, -4, 8.6), (3.6 * s, -4.4, 7.3), (5 * s, -2.7, 5.2), 1.6, 1.5, 0.8,
                               steps=8)
        lock = sd_capsule(x, y, h, 5 * s, -0.9, 7, 5 * s, -0.6, 5, 1.2, 0.6)
        mask |= ((wing <= 0) & (h > fringe)) | (lock <= 0)
        d = np.minimum(d, np.minimum(wing, lock))
    # The back is brushed down over the nape and tapers to the collar.
    back = smin(sd_ellipsoid(x, y, h, 0, 0.9, 5.2, 5.7, 5.2, 4.6), sd_ellipsoid(x, y, h, 0, 1.7, 1.5, 3.7, 3, 2.5), 1.4)
    mask |= (back <= 0) & (h > side) & (y > 0)
    d = np.minimum(d, back)
    band = np.array((0.25 * p.bun[0], 3.5 + 0.25 * p.bun[1], 12.4))
    stem = sd_capsule(x, y, h, 0, 2.2, 9, *band, 3.4, 2.2)
    mask |= stem <= 0
    d = np.minimum(d, stem)
    color = shade(d, _HAIR, t=(2, -0.1, -0.8), light=_ABOVE)
    # Combed strands converge on the bun, and hang straight behind.
    bx, by, bh = x, y - band[1], h - band[2]
    comb = np.where(y > 1.5, np.cos(4.4 * x + 0.9 * np.sin(0.8 * h)), np.sin(13 * np.arctan2(bh * _BACK - by * _UP, bx)))
    color = put(color, (comb < -0.8) & (h > 1.5), P["NG_3"])
    # Light falls on both wings, over the ears and below the bun, broken up by the strands.
    # The renderer dims faces turned north, so the back takes a tone more.
    rear = y > 1.5
    color = put(color, rear & (color == P["BOAR_GREY"]), P["NG_2"])
    gloss = np.minimum(np.hypot((ax - 3.1) / 2.3, (h - 10.2) / 1.5) + 9 * (y > 0),
                       np.hypot(y / 4, (h - 9.7) / 1.2) + 9 * (ax < 3))
    color = put(color, ~rear & (gloss < 1 - 0.35 * comb) & (comb > -0.55), P["NG_1"])
    gloss = np.hypot((ax - 2.2) / 2.9, (h - 6.6) / 2.3)
    color = put(color, rear & (gloss < 0.95 - 0.3 * comb + 0.3 * np.sin(2.3 * x + 1)) & (comb > -0.2), P["WHITE_HI"])
    color = put(color, (ax < 0.3) & (y < -1) & (h > 8), P["NG_3"])
    # Dark roots alternate with lighter tips along the edge of the fringe.
    tip = np.cos(15 * np.arctan2(x, -y))
    edge = (y < 1.5) & (h > 4) & (h < np.where(y < -2.6, fringe, 5.8) + 1.1 + 0.7 * tip)
    color = put(color, edge, np.where(tip > -0.3, P["NG_4"], P["NG_3"]))
    color = put(color, (y > 1.5) & (h < 0.6), P["NG_3"])
    color = put(color, stem <= 0, P["NG_3"])
    color = put(color, (stem <= 0.4) & (by * _BACK + bh * _UP > -1.7), P["NG_4"])
    rig.col = put(rig.col, mask, color)

    # Coordinates along and across the bun's axis.
    bx = x - band[0]
    along, across = by * _BACK + bh * _UP, bh * _BACK - by * _UP
    ring = np.maximum(np.abs(np.hypot(bx, across) - 1.9) - 0.65, np.abs(along) - 0.6)
    bow = sd_ellipsoid(bx, across, along, 0, 2.5, -0.4, 0.7, 0.6, 0.9)
    ring = np.minimum(ring, bow)
    color = put(np.full_like(rig.col, P["CG_SH"]), np.abs(along) < 0.3, P["CG_MID"])
    # From behind the drawing shows only the knot's own shadow.
    color = put(color, (across < -0.9) & (np.abs(bx) < 2.1), P["NG_4"])
    rig.col = put(rig.col, ring <= 0, color)
    knot = sd_ellipsoid(bx - 0.6 * p.bun[0], across - 0.4 * p.bun[1], along, 0, 0, 2.2, 3, 2.8, 2.05)
    twist = np.sin(2 * np.arctan2(across, bx) + 2.2 * along)
    color = put(shade(knot, _HAIR, t=(0.5, 0.0, -0.55), light=(0, 0.6, 0.8)), twist > 0.93, P["NG_3"])
    color = put(color, (by > 2.2) & (np.hypot(bx, bh - 1.7) < 1.8), P["WHITE_HI"])
    rig.col = put(rig.col, knot <= 0, color)


def build(char_name, pose_name):
    assert char_name == "old_woman"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _skirt(rig, p)
    _cardigan(rig)
    _arms(rig)
    _face(rig, p)
    _hair(rig, p)
    return rig.finish()
