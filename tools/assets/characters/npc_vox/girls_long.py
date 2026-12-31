"""Long-haired village girls, CharacterDefs 51 and 52. Pixels, facing -Y, her left at +X."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

_LIGHT = (0.0, -0.5, 0.87)  # no side component, so both halves shade alike
_SKIN = ramp("SKIN_HI", "SKIN_MID", "SKIN_SHADE", "SKIN_SHADE")
_BLOUSE = ramp("BANDANA_B_MID", "BANDANA_B_MID", "SKY_SH", "MINT_SH")

# Both sheets are recolours of one set of drawings. Hair runs from glint and its
# edge over two strand tones to shadow and outline, the dress from pleat glint to hem shadow.
# The blonde's eyes are plain dark dots.
LOOKS = {
    "girl_brown": dict(hair=ramp("CHESTNUT_HI", "BROWN_HI", "DINO_RED_MID", "CHESTNUT_MID", "SKIN_DEEP", "BLINK_LASH"),
                       dress=ramp("BANDANA_MID", "BANDANA_SH", "BANDANA_DEEP", "RED_SH"),
                       eye=ramp("EYE_WHITE", "EYE_WHITE_S", "CG_SH", "CG_MID")),
    "girl_pink": dict(hair=ramp("CREAM", "SKIN_W_HI", "TAN_HI", "SKIN_W_MID", "HAT_DEEP", "BLINK_LASH"),
                      dress=ramp("PINK_HI", "HOT_HI", "HOT_MID", "PINK_DEEP"),
                      eye=ramp("SKIN_HI", "SKIN_MID", "SKIN_MID", "EYE_PUPIL")),
}


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    rise: float = 0
    shift: float = 0
    right: tuple = ((-4.2, 0.0, 6.6), (-4.7, -1.5, 4.7))
    left: tuple = ((4.2, 0.0, 6.6), (4.7, -1.5, 4.7))
    lead: int = 0  # the side whose foot is ahead, or planted while the other passes
    passing: bool = False
    tiptoe: float = 0
    face: str = "open"
    sway: tuple = (0, 0)  # drift of the hair ends, sideways and back
    swing: tuple = (0, 0)  # and of the hem
    flare: float = 0
    ticks: str = ""
    reach: int = 0
    drop: tuple = ()


def _walk(lead, passing):
    # Hair and hem are still travelling away from the last step as the next one lands.
    if passing:
        arms = [((s * 4.4, 0.2 * s * lead, 7.5), (s * 5, -1.1 + 0.8 * s * lead, 5.6)) for s in (-1, 1)]
        return Pose(lead=lead, passing=True, rise=1, shift=0.5 * lead, turn=(1, 2 * lead, 1.5 * lead),
                    right=arms[0], left=arms[1],
                    sway=(-0.35 * lead, 0.1), swing=(-0.3 * lead, 0.1), flare=0.25)
    arms = [((s * 4.3, 1.2 * s * lead, 6.7), (s * (4.9 if s == lead else 4), 2.5 * s * lead - 0.9, 5))
            for s in (-1, 1)]
    return Pose(lead=lead, turn=(3, 8 * lead, -1.5 * lead), right=arms[0], left=arms[1],
                sway=(0.55 * lead, 0.35), swing=(0.6 * lead, 0.25))


_SHOCK = Pose(face="wide", rise=0.5, turn=(-3, 0, 0), flare=0.3,
              right=((-4.7, 0.2, 7.4), (-5.6, -0.9, 5.7)), left=((4.7, 0.2, 7.4), (5.6, -0.9, 5.7)))
_JOLT = replace(_SHOCK, rise=1, turn=(-5, 0, 0), flare=0.6, reach=1, sway=(0, -0.2),
                right=((-5, 0.4, 7.9), (-6.2, -0.6, 6.4)), left=((5, 0.4, 7.9), (6.2, -0.6, 6.4)))
_CLUTCH = Pose(face="wide", rise=2, tiptoe=1, turn=(2, 0, 0), flare=0.15, sway=(0, 0.4), reach=2,
               right=((-5.5, -1.3, 10), (-6.5, -2, 14.8)), left=((5.5, -1.3, 10), (6.5, -2, 14.8)))
_STARE = Pose(face="flat")
# Where the sweat drop hangs so that it lands on the drawing's spot in each view:
# anchor, then the direction of the viewer.
_DROPS = {
    "south": ((6.2, -4.6, 23.4), (0, -1)),
    "north": ((-6.2, 5.6, 23.8), (0, 1)),
    "west": ((8.6, 2.0, 24.8), (1, 0)),
    "east": ((-8.6, 2.0, 24.8), (-1, 0)),
}

POSES = {
    "idle_0": Pose(),
    # Smiling eyes and a swish of the skirt under her hands. The head stays level, as drawn.
    "idle_1": Pose(face="blink", swing=(0.5, 0),
                   right=((-4.2, -0.2, 6.7), (-4.4, -2.0, 5.1)), left=((4.2, 0.2, 6.7), (4.9, -0.9, 5))),
    "walk_0": _walk(1, False),
    "walk_1": _walk(1, True),
    "walk_2": _walk(-1, False),
    "walk_3": _walk(-1, True),
    **{f"startled{view}_{i}": replace(p, ticks=view or "_front")
       for view in ("", "_side") for i, p in enumerate((_SHOCK, _JOLT, _CLUTCH))},
    "startled_3": replace(_CLUTCH, turn=(4, 0, 0), sway=(0, 0.1), flare=0),
    # Only the drop moves in the drawings. She stands still under it.
    **{f"sweat_{view}_{i}": replace(_STARE, drop=(view, fall))
       for view in _DROPS for i, fall in enumerate((0, 2, 3))},
}

_STRIDE = tuple(f"walk_{i}" for i in range(4))
_OPPOSITE = _STRIDE[2:] + _STRIDE[:2]
_FRONT = tuple(f"startled_{i}" for i in range(4))
_SIDE = tuple(f"startled_side_{i}" for i in range(3)) + ("startled_3",)
ANIMATIONS = {0: ("idle_0", "idle_1")}
DIRECTIONS = {
    # The left foot leads first facing south and east, the right foot facing north and west.
    1: (_STRIDE, _OPPOSITE, _OPPOSITE, _STRIDE),
    4: (_FRONT, _FRONT, _SIDE, _SIDE),
    15: tuple(tuple(f"sweat_{view}_{i}" for i in range(3)) for view in ("south", "north", "west", "east")),
}


def _rig(p):
    # A child: hip at 5.3 and neck at 8.2, against 10.5 and 14.4 on the shared rig.
    data = _default_pose(torso_offset=(p.shift, 0, p.rise - 5.2), torso_rot=p.turn, head_offset=(0, 0, -1),
                         grid_pad=(56, 56, 64))
    rig = Rig(data)
    # The head keeps to the voxel grid, or a small lean would tear the eyes.
    pivot = np.round(np.multiply(rig.head_pivot, 2)) / 2
    rig.Hx, rig.Hy, rig.Hz = rig.X - pivot[0], rig.Y - pivot[1], rig.Z - pivot[2]
    rig.head_pivot = pivot
    for i, (s, arm) in enumerate(((-1, p.right), (1, p.left))):
        phase = p.lead * s
        lift = 1.1 if p.passing and phase < 0 else 0
        stride = 0 if p.passing else -2.3 * phase
        roll = 0.5 if phase < 0 and not p.passing else p.tiptoe
        hip = rig.world_of_torso((1.35 * s, 0, 10.4))
        ankle = (1.25 * s + p.shift * 0.5, stride + 1.3 * lift - 0.3, 1.35 + lift + roll)
        rig.legs[i] = hip, None, ankle, roll, not lift
        rig.arms[i] = rig.world_of_torso((3.1 * s, 0.2, 12.7)), *arm
    return rig


def _legs(rig, look):
    xyz = rig.X, rig.Y, rig.Z
    for hip, _, ankle, roll, _ in rig.legs:
        leg = sd_capsule(*xyz, *hip, *ankle, 1.3, 1.1)
        color = put(shade(leg, _BLOUSE, light=_LIGHT, t=(0, -0.9, -2)), np.abs(rig.X - ankle[0]) > 0.95, P["MINT_SH"])
        rig.col = put(rig.col, leg <= 0, color)
        heel = np.add(ankle, (0, 0.3, -0.5))
        toe = np.add(ankle, (0, -1.6, -0.5 - roll))
        shoe = np.maximum(sd_capsule(*xyz, *heel, *toe, 0.95, 1.1), -rig.Z)
        color = shade(shoe, look["dress"], light=_LIGHT, t=(0.9, 0.2, -0.5))
        cap = np.hypot(rig.X - toe[0], rig.Y - toe[1] - 0.2) < 0.55
        rig.col = put(rig.col, shoe <= 0, put(color, cap & (rig.Z > toe[2] + 0.6), look["dress"][0]))


def _dress(rig, p, look):
    x, y, z = rig.Tx, rig.Ty, rig.Tz - 6
    glint, pleat, cloth, hem = look["dress"]
    neck = sd_capsule(x, y, z, 0, 0, 6, 0, 0, 9, 1.8)
    col = put(rig.col, neck <= 0, P["SKIN_SHADE"])
    blouse = sd_round_box(x, y, z, 0, 0, 6.4, 3.5, 2.3, 1.7, 1.2)
    color = shade(blouse, _BLOUSE, light=_LIGHT)
    bib = (np.abs(x) < 1.5 + 0.9 * np.clip(6.8 - z, 0, 2)) & (z < 7.4)
    strap = np.abs(np.abs(x) - 1.6) < 0.5
    color = put(color, bib, cloth)
    color = put(color, (strap & (z > 6.6)) | (bib & (z < 5.9)), hem)
    col = put(col, blouse <= 0, color)

    # A bell with a turned-in hem. Its lower half swings late.
    t = np.clip((6.2 - z) / 3.1, 0, 1)
    u, v = x - p.swing[0] * t, y - p.swing[1] * t + 0.3 * t
    turn = np.arctan2(u, -v)
    fold = np.cos(14 * turn)
    radius = 2.7 + (1.75 + p.flare) * t**0.75 + 0.14 * fold * t
    bell = np.hypot(u * 0.97, v * 1.14) - radius
    bell = -smin(-bell, z - 3.1 - 0.1 * fold, 0.7)
    d = np.maximum(bell, z - 6.3)
    color = np.where(fold > 0.2, pleat, cloth)
    color = put(color, (fold > 0.55) & (z < 5) & (z > 4), glint)
    color = put(color, (z < 3.85) | (z > 5.75), hem)
    rig.col = put(col, d <= 0, color)


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        palm = sd_round_box(*xyz, *hand, 0.95, 1.0, 1.05, 0.7)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.7 * s, hand[1] - 0.45, hand[2] + 0.25, 0.5, 0.6, 0.6)
        palm = smin(palm, thumb, 0.2)
        rig.col = put(rig.col, palm <= 0, shade(palm, _SKIN, light=_LIGHT, t=(0.1, -0.5, -0.8)))
        # The sleeve puffs out over the elbow and gathers at a dark cuff.
        cuff = np.add(elbow, 0.7 * np.subtract(hand, elbow))
        puff = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.4, 1.6), sd_capsule(*xyz, *elbow, *cuff, 1.5, 1.05), 0.4)
        color = shade(puff, _BLOUSE, light=_LIGHT, t=(0.4, -0.1, -0.6))
        t = Rig.along(*xyz, elbow, cuff)
        color = put(color, t > 0.85, P["MINT_SH"])
        rig.col = put(rig.col, puff <= 0, color)


def _face(rig, p, look):
    a, d, h = np.abs(rig.Hx), -rig.Hy, rig.Hz
    white, grey, iris, light = look["eye"]
    # The cheek is bevelled, so one eye bends round it: pupil in front, white and lash beside.
    plane = np.interp(a, (0, 0.5, 1.5, 2.5, 3.5, 4.4), (5.3, 5.2, 4.6, 3.6, 2.3, 0.9))
    jaw = 0.16 * np.maximum(2 - h, 0)**2
    mask = (d <= plane - jaw) & (d > -4) & (a < 4.3 - 0.6 * jaw) & (h > 0) & (h < 9)
    nose = sd_ellipsoid(a, d, h, 0, 5.2, 2.9, 0.6, 0.8, 0.55)
    mask |= nose <= 0
    color = np.where((h < 0.6) | (h > 6.8), P["SKIN_MID"], P["SKIN_HI"])
    # Seen from above, a line that recedes along the cheek climbs. Lower it by whole voxels
    # toward the temple, or the lids slope into a scowl.
    level = h + np.select([a < 1.5, a < 2, a < 3], [0, 0.5, 1], 1.5) - 0.6
    front = d > plane - 1.2
    eye = front & (a >= 0.5) & (a < 2.5) & (level >= 1.7) & (level < 4.7)
    inner = a < 1.5
    black = P["EYE_PUPIL"]
    lash = np.zeros_like(eye)
    if p.face == "blink":
        lash = front & (((a > 0.5) & (a < 2.6) & (np.abs(level - 2.3) < 0.45))
                        | ((a >= 2.4) & (a < 3.4) & (np.abs(level - 3.1) < 0.45)))
    elif p.face == "flat":
        color = put(color, eye & (level < 3.7), white)
        color = put(color, eye & inner & (level < 3.7), black)
        color = put(color, front & (a >= 0.5) & (a < 3.5) & (level >= 3.7) & (level < 4.7), black)
    elif p.face == "wide":
        color = put(color, eye, white)
        color = put(color, eye & ((level > 3.7) | ((level < 2.7) & ~inner)), grey)
        color = put(color, eye & inner & (level > 2.6) & (level < 3.7), black)
        lash = front & (((a >= 0.5) & (a < 2.5) & (np.abs(level - 5.2) < 0.5))
                        | ((a >= 2.5) & (a < 3.5) & (np.abs(level - 4.7) < 0.5)))
    else:
        color = put(color, eye, np.where(level > 3.7, grey, white))
        color = put(color, eye & inner, np.where(level > 3.7, iris, np.where(level > 2.7, black, light)))
        lash = front & (a >= 1.5) & (a < 3.5) & (level < 5.2) & (level > np.where(a < 2.5, 4.7, 4.2))
    color = put(color, lash, P["BLINK_LASH"])
    # The sheet leaves the mouth out. A soft line keeps her friendly without adding an expression.
    if p.face == "wide":
        mouth = (a < 0.6) & (np.abs(h - 1) < 0.5)
    else:
        mouth = (a < 1.5) & (np.abs(h - 0.75) < 0.2)
    color = put(color, mouth & front, P["SKIN_SHADE"])
    rig.col = put(rig.col, mask, color)


def _hair(rig, p, look):
    glint, edge_glint, mid, strand_mid, low, dark = look["hair"]
    # The crown sits on the head, the ends trail behind.
    h = rig.Hz
    fall = np.clip((8 - h) / 7, 0, 1)
    fall = fall * fall * (3 - 2 * fall)
    x, y = rig.Hx - fall * p.sway[0], rig.Hy - fall * p.sway[1]
    turn = np.arctan2(x, -y)
    front = y < 0.9 - 0.35 * np.clip(h - 3.5, 0, 3) - 0.9 * np.clip(1 - ((np.abs(x) - 6.3) / 1.7)**2, 0, 1)
    strand = 0.6 * np.sin(9 * turn + 0.5) + 0.4 * np.sin(17 * turn + 1.3)

    spread = np.clip((7.5 - h) / 6, 0, 1)**0.85
    rx = 6.05 + 1.85 * spread
    ry = np.where(y < 0, 6.0, 5.5 + 3.3 * spread)
    bell = (np.sqrt((x / rx)**2 + (y / ry)**2) - 1) * 6 + 0.13 * strand * spread
    # The hem climbs toward the back, as the profile drawing shows.
    hem = -1.5 + 0.3 * np.clip(y - 1, 0, 8) + 0.2 * strand
    bell = -smin(-np.maximum(bell, h - 7.3), h - hem, 1.6)
    dome = sd_ellipsoid(x, y, h, 0, 0, 7.0, 6.1, 5.95, 6.7)
    d = smin(dome, bell, 0.8)
    # The fringe ends level above the lashes, with one parted notch on her right.
    edge = 7.1 + 0.25 * np.cos(3.1 * x) + 0.9 * (np.abs(x + 1.5) < 0.5)
    d = np.maximum(d, np.where(front, edge - h, -9))

    # The drawing's own bands: partings from the crown, a ring of glints with ragged teeth, then locks into shadow.
    color = np.where(np.cos(36 * turn) > 0.2, strand_mid, mid)
    whorl = np.hypot(x, y - 0.6)
    color = put(color, (h > 11.5) & ((whorl < 1) | (np.cos(7 * turn + 0.5 * whorl) > 0.72)), low)
    tooth = np.cos(11 * turn)
    top, base = 11 + 0.4 * strand, 9.2 - 0.9 * tooth - 0.6 * strand
    ring = (h < top) & (h > base) & (np.cos(4 * turn + 0.3) > -0.75)
    color = put(color, ring, edge_glint)
    color = put(color, ring & (h > base + 0.6) & (h < top - 0.3), glint)
    back = np.clip(y / 5, 0, 1)
    color = put(color, h < 5.6 - 2.6 * back + 2.0 * strand, low)
    # Dark partings run up the fringe and thin out under the glints.
    part = np.cos(14 * turn) > 0.6 + 0.12 * np.clip(h - 7, 0, 3)
    color = put(color, (h < 9.4 + 0.8 * strand) & (y < 1.5) & part, low)
    color = put(color, (h < hem + 0.9) | ((y < 1) & (h > edge - 0.1) & (h < edge + 0.75)), dark)
    # Beside the cheeks the hair is outlined where it meets the skin.
    curtain = (h < edge) & (h > hem + 0.9) & (y < 1.7)
    color = put(color, curtain, low)
    color = put(color, curtain & (np.abs(np.abs(x) - 6.6) < 0.5) & (h > 2.2), mid)
    color = put(color, curtain & (np.abs(x) < 4.9), dark)
    rig.col = put(rig.col, d <= 0, color)


def _ticks(rig, p):
    """Three ticks off her left temple, or behind her in profile, that break up into dots."""
    if p.reach < 2:
        k = p.reach
        lines = (((2.5, 23.2), (2.5, 24.4 + k)), ((4.7, 21.8 + k), (5.9 + k, 22.8 + k)), ((6.3, 19.2), (7.3 + k, 20.2)))
    else:
        lines = (((3.5, 25), (3.5, 25)), ((6.6, 24), (7.4, 24.8)), ((7.5, 21), (7.5, 21)))
    for ends in lines:
        a, b = ((0, r + 1, z + 0.8) if p.ticks == "_side" else (r, 0, z + 0.8) for r, z in ends)
        rig.col = put(rig.col, sd_capsule(rig.X, rig.Y, rig.Z, *a, *b, 0.55) <= 0, P["EYE_WHITE"])


def _sweat(rig, view, fall):
    (x, y, z), (vx, vy) = _DROPS[view]
    z -= fall
    d = smin(sd_ellipsoid(rig.X, rig.Y, rig.Z, x, y, z, 1.95, 1.95, 2.0),
             sd_capsule(rig.X, rig.Y, rig.Z, x, y, z + 1, x, y, z + 5.6, 1.4, 0.45), 0.6)
    color = shade(d, ramp("CYAN_HAIR_MID", "CYAN_HAIR_MID", "DOME_MID", "DOME_MID"), light=_LIGHT, t=(2, -0.6, -1))
    # The glint faces the viewer, left of the drop's middle.
    across = (rig.X - x) * -vy + (rig.Y - y) * vx
    ahead = (rig.X - x) * vx + (rig.Y - y) * vy
    shine = (ahead > 0.4) & (np.hypot(across + 0.35, (rig.Z - z - 0.7) * 0.6) < 0.75)
    rig.col = put(rig.col, d <= 0, put(color, shine, P["EYE_WHITE"]))


def build(char_name, pose_name):
    look = LOOKS[char_name]
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig, look)
    _dress(rig, p, look)
    _face(rig, p, look)
    _hair(rig, p, look)
    _arms(rig)
    if p.ticks:
        _ticks(rig, p)
    if p.drop:
        _sweat(rig, *p.drop)
    return rig.finish()
