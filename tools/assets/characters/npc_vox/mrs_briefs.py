"""Mrs. Briefs, CharacterDef 94. Joint positions in GBA pixels, facing -Y, her left at +X."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin

_LIGHT = (0, -0.5, 0.86)  # centred, so neither side of the head goes dark
_FRILL = ramp("WHITE_HI", "NG_1", "BOAR_GREY", "NG_3")
_TOP = ramp("CP_HI", "HOT_DEEP", "HOT_DEEP", "PINK_DEEP")
_SKIRT = ramp("JEAN_MID", "JEAN_SH", "JEAN_DEEP", "NAVY_SH")


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (-4, 0, 0)
    rise: float = 0
    shift: float = 0
    right: tuple = ((-5.2, 1.5, 11.2), (-6.5, 0.9, 8.6))
    left: tuple = ((5.2, 1.5, 11.2), (6.5, 0.9, 8.6))
    lead: int = 0
    passing: bool = False
    swing: float = 0  # skirt and earrings
    curls: tuple = (0, 0, 0)  # drift of the crown, a beat behind the head
    ripple: float = 0


def _walk(lead, passing):
    """`lead` is the side whose foot is ahead, or planted while the other passes."""
    if passing:
        return Pose(lead=lead, passing=True, turn=(-1, 3 * lead, 2 * lead), look=(-4, 0, -3 * lead),
                    rise=0.3, shift=0.4 * lead,
                    right=((-5.3, 1.3, 11.3), (-6.7, 0.5 + 0.8 * lead, 8.9)),
                    left=((5.3, 1.3, 11.3), (6.7, 0.5 - 0.8 * lead, 8.9)),
                    swing=0.5 * lead, curls=(-0.35 * lead, 0.2, -0.35), ripple=0.25)
    ahead, back = ((5.2, -0.6, 10.9), (5.7, -3, 9.1)), ((5.3, 2.6, 11), (6.3, 3.9, 8.9))
    arms = [tuple((s * x, y, z) for x, y, z in (back if s == lead else ahead)) for s in (-1, 1)]
    return Pose(lead=lead, rise=-0.8, turn=(3, 9 * lead, -2 * lead), look=(-5, -3 * lead, 2 * lead),
                shift=0.15 * lead, right=arms[0], left=arms[1],
                swing=-0.9 * lead, curls=(0.3 * lead, 0.25, 0.35), ripple=-0.25)


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(look=(-4, 2, 3), swing=0.35, curls=(0.8, 0, 0), ripple=0.3,
                   right=((-5.2, 1.4, 11.4), (-6.5, 0.3, 9)), left=((5.2, 1.4, 11.4), (6.5, 0.3, 9))),
    "walk_0": _walk(-1, False),
    "walk_1": _walk(-1, True),
    "walk_2": _walk(1, False),
    "walk_3": _walk(1, True),
}
_STRIDE = tuple(f"walk_{i}" for i in range(4))
_OPPOSITE = _STRIDE[2:] + _STRIDE[:2]
ANIMATIONS = {0: ("idle_0", "idle_1")}
# The right foot leads first facing south and east, the left foot facing north and west.
DIRECTIONS = {1: (_STRIDE, _OPPOSITE, _OPPOSITE, _STRIDE)}

# Hair outline by height above the neck: half width, reach of the front and reach of the back.
_HEIGHT = (2.4, 4.5, 6.2, 8.5, 11, 13, 14.4, 15.4, 16)
_WIDE = (3.6, 5.2, 6.0, 6.7, 7.0, 6.7, 5.6, 3.8, 0.4)
_FRONT = (4.0, 5.2, 5.7, 6.1, 6.2, 5.8, 4.7, 3.0, 0.3)
_BACK = (4.4, 5.8, 6.6, 7.0, 7.1, 6.6, 5.4, 3.6, 0.3)
# Short points at opposite corners of the crown, so each shows from the front and in profile.
_TUFTS = (((4.6, 2.6, 12.6), (6.5, 3.6, 15.8)), ((-4.6, -2.4, 12.4), (-6.3, -3.6, 15.4)),
          ((-3.8, 3.6, 13), (-5, 4.9, 15.8)))
# White, two yellows that render as the sprite's bright tone, gold and olive, with their shares
# at the nape and at the crown.
_FLECKS = np.array(ramp("KI_CORE", "ARC_GOLD", "A16_HI", "BLONDE_MID", "A16_MID"), dtype=np.uint8)
_SHARE = np.array(((0.02, 0.14, 0.14, 0.28, 0.42), (0.13, 0.4, 0.2, 0.15, 0.12)))


def _bulk(x, y, h):
    """Smooth hair volume with the shallow dip in the middle of the crown."""
    wide, front, back = (np.interp(h, _HEIGHT, v) for v in (_WIDE, _FRONT, _BACK))
    deep = np.where(y < 0, front, back)
    d = (np.hypot(x / wide, y / deep) - 1) * np.minimum(wide, deep)
    dip = np.exp(-(x / 1.1)**2) + 0.6 * np.exp(-((y - 0.8) / 1.0)**2)
    return np.maximum(d, h - 15.8 + 1.7 * dip)


def _scatter(rng, gap, spread):
    """Points over the hair surface, no closer than an uneven gap."""
    h, y, x = np.meshgrid(np.arange(2.5, 16, 0.4), np.arange(-7, 8, 0.4), np.arange(-7.4, 7.5, 0.4), indexing="ij")
    skin = np.abs(_bulk(x, y, h)) < 0.35
    points = rng.permutation(np.stack((x[skin], y[skin], h[skin]), 1))
    kept = points[:1]
    for point in points[1:]:
        if np.linalg.norm(kept - point, axis=1).min() > gap + spread * rng.random():
            kept = np.vstack((kept, point))
    return kept


_RNG = np.random.default_rng(94)
_CURLS = _scatter(_RNG, 1.5, 0.9)
_SPOTS = _scatter(_RNG, 0.8, 0.35)


def _tones():
    """A tone per fleck, spread so that equal tones do not clump."""
    tones = []
    for i, spot in enumerate(_SPOTS):
        close = np.linalg.norm(_SPOTS[:i] - spot, axis=1)
        crowd = np.bincount(tones, np.exp(-(close / 1.5)**2), len(_FLECKS))
        share = _SHARE[0] + (_SHARE[1] - _SHARE[0]) * np.clip((spot[2] - 4) / 6, 0, 1)
        tones.append(int(np.argmin((crowd + 0.25 * _RNG.random(len(_FLECKS))) / share)))
    return np.array(tones)


_TONES = _tones()


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0, 0.9 + p.rise), torso_rot=p.turn, head_rot=p.look,
                         grid_pad=(48, 48, 72))
    rig = Rig(data)
    for i, (s, arm) in enumerate(((-1, p.right), (1, p.left))):
        phase = p.lead * s
        lift = 1.7 if p.passing and phase < 0 else 0
        y = -(0.3 if p.passing else 3.1) * phase if p.lead else 0
        roll = 0.7 if phase < 0 and not p.passing else 0
        hip = rig.world_of_torso((s * 1.35, 0, 6.6))
        ankle = (s * (1.5 if p.lead else 1.75), 0.4 + y + 1.3 * lift, 1.75 + lift + roll)
        knee = ((hip[0] + ankle[0]) / 2, 0.45 * ankle[1] - 0.5 - 0.7 * lift, 4.4 + 0.5 * lift + 0.4 * p.rise)
        rig.legs[i] = hip, knee, ankle, (s * 0.3, -1.5, -0.85 - roll - 0.4 * lift), not lift and not roll
        rig.arms[i] = rig.world_of_torso((s * 3.9, 0.9, 12.6)), *(np.add(j, (0, 0, p.rise)) for j in arm)
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, _ in rig.legs:
        leg = smin(sd_capsule(*xyz, *hip, *knee, 1.45, 1.2), sd_capsule(*xyz, *knee, *ankle, 1.2, 0.92), 0.35)
        col = put(col, leg <= 0, shade(leg, RAMPS["skin"], light=_LIGHT))
        # Pumps with a low heel leave the instep bare.
        tip, heel = np.add(ankle, toe), np.add(ankle, (0, 0.75, -0.75))
        shoe = smin(sd_capsule(*xyz, *heel, *tip, 0.95, 0.95),
                    sd_ellipsoid(*xyz, *np.add(heel, (0, 0.2, 0.25)), 1.0, 0.85, 0.85), 0.3)
        shoe = np.maximum(shoe, -rig.Z)
        instep = sd_ellipsoid(*xyz, *np.add(ankle, (0, -0.45, 0.15)), 0.95, 1.2, 1.2)
        color = put(shade(shoe, _TOP), instep <= 0, P["SKIN_MID"])
        col = put(col, shoe <= 0, color)
    rig.col = col


def _dress(rig, p):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax, front = np.abs(x), y < -0.8
    chest = sd_round_box(x, y, z, 0, 0, 12.3, 3.5, 2.1, 1.9, 1.5)
    neck = sd_capsule(x, y, z, 0, 0.2, 13, 0, 0.2, 15.6, 1.7, 1.5)
    skin = smin(chest, neck, 0.6)
    col = put(rig.col, skin <= 0, shade(skin, RAMPS["skin"], light=_LIGHT))

    top = smin(sd_ellipsoid(x, y, z, 0, 0, 9.4, 2.65, 2.15, 2.9),
               sd_ellipsoid(ax, y, z, 1.25, -0.9, 10.9, 1.5, 1.6, 1.4), 0.4)
    color = put(shade(top, _TOP), front & (ax < 0.5) & (z < 10.5), P["ENERGY_PINK_MID"])
    col = put(col, top <= 0, color)

    t = np.clip((8.6 - z) / 3.6, 0, 1)
    u = x - p.swing * t
    flare = 2.75 + 0.75 * t
    angle = np.arctan2(u, -y)
    q = np.hypot(u / flare, y / (0.82 * flare))
    pleat = np.cos(9 * angle)
    skirt = np.maximum((q - 1) * 2.4 - 0.12 * pleat * t, np.abs(z - 7.0) - 1.75)
    color = shade(skirt, _SKIRT, t=(0.5, -0.25, -0.8), light=_LIGHT)
    color = put(color, (pleat < -0.72) & (t > 0.35), P["JEAN_DEEP"])
    color = put(color, z < 5.85, P["JEAN_DEEP"])
    col = put(col, skirt <= 0, color)

    belt = sd_round_box(x, y, z, 0, 0, 8.85, 2.7, 2.3, 0.45, 0.4)
    color = put(shade(belt, ramp("A16_SH", "A16_SH", "A16_DEEP", "A16_DEEP")), front & (ax < 1.5), P["JEAN_DEEP"])
    col = put(col, belt <= 0, color)
    buckle = sd_round_box(x, y, z, 0, -2.2, 8.8, 0.55, 0.45, 0.6, 0.2)
    rig.col = put(col, buckle <= 0, P["NG_1"])


def _arms(rig):
    xyz = rig.X, rig.Y, rig.Z
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        wrist = np.add(elbow, 0.75 * np.subtract(hand, elbow))
        d = smin(sd_capsule(*xyz, *shoulder, *elbow, 1.2, 1.02), sd_capsule(*xyz, *elbow, *wrist, 1.02, 0.85), 0.3)
        palm = sd_ellipsoid(*xyz, *hand, 0.95, 1.05, 1.2)
        thumb = sd_ellipsoid(*xyz, hand[0] - 0.6 * s, hand[1] - 0.8, hand[2] + 0.3, 0.45, 0.5, 0.65)
        d = smin(d, smin(palm, thumb, 0.2), 0.25)
        rig.col = put(rig.col, d <= 0, shade(d, RAMPS["skin"], light=_LIGHT))


def _frill(rig, p):
    """The off-shoulder collar: a grey fold over a white ruffle, puffed around both arms."""
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    wave = np.cos(11 * np.arctan2(x, 1.8 * y))
    ring = sd_round_box(x, y, z, 0, 0.1, 11.9, 4.6 + 0.1 * wave, 2.75 + 0.1 * wave, 1.35, 1.0)
    puff = sd_ellipsoid(ax, y, z, 5.0, 0.8, 12.0, 1.75, 2.0, 1.6)
    d = smin(ring, puff, 0.35)
    hollow = sd_ellipsoid(x, y, z, 0, -0.1, 13.6, 3.6, 2.1, 1.1)
    color = shade(d, _FRILL, t=(0.25, -0.2, -0.65), light=_LIGHT)
    color = put(color, (z > np.where(y < 0, 12.5, 13)) & (ax < 4), P["BOAR_GREY"])
    color = put(color, (np.abs(z - 12.4) < 0.27) & (ax < 4.2), P["NG_3"])
    color = put(color, (z < 11.8) & (wave < -0.75), P["BOAR_GREY"])
    color = put(color, (y < -1) & (ax < 0.4) & (z > 12.2), P["NG_4"])
    rig.col = put(rig.col, (d <= 0) & (hollow > 0) & (z > 11.05 - 0.2 * wave), color)


def _face(rig, p):
    x, y, h = rig.Hx, rig.Hy, rig.Hz - 14.4
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, h, 0, -0.2, 5, 4.6, 5.0, 4.2)
    cheeks = sd_ellipsoid(x, y, h, 0, -0.9, 2.9, 4.3, 4.45, 2.4)
    chin = sd_ellipsoid(x, y, h, 0, -1.9, 1.2, 2.5, 3.0, 1.3)
    d = smin(smin(skull, cheeks, 0.7), chin, 0.8)
    d = smin(d, sd_ellipsoid(x, y, h, 0, -5.25, 2.55, 0.55, 0.7, 0.5), 0.25)
    color = shade(d, RAMPS["skin"], t=(-0.1, -0.5, -0.8), light=(0, -0.9, 0.44))
    front = y < -1.8
    color = put(color, h > 5.5, P["SKIN_SHADE"])  # shadow of the fringe
    # Smiling closed eyes: each lid hangs in an arc, 2 px from the centre line.
    # The camera looks down, which lifts the outer end as the cheek recedes.
    level = h + 0.5 * (y + 5.1)
    lid = 3.75 + 0.4 * (ax - 2.1)**2
    color = put(color, front & (ax > 1) & (ax < 3.35) & (np.abs(level - lid) < 0.31), P["BLINK_LASH"])
    blush = front & (np.hypot(ax - 2.9, 1.3 * (level - 2.4)) < 0.75)
    color = put(color, blush, P["SNOUT_MID"])
    color = put(color, (y < -3) & (ax < 1.05) & (np.abs(h - 1.45 - 0.55 * ax**2) < 0.3), P["MOUTH"])
    rig.col = put(rig.col, d <= 0, color)
    ear = sd_ellipsoid(ax, y, h, 5.0, 1.2, 4.1, 1.2, 1.05, 1.45)
    color = put(shade(ear, RAMPS["skin"], light=_LIGHT), np.hypot(y - 0.9, h - 4.2) < 0.45, P["SKIN_SHADE"])
    rig.col = put(rig.col, ear <= 0, color)
    pearl = sd_ellipsoid(x - np.sign(x) * 5.0 - 0.4 * p.swing, y, h, 0, 1.0, 2.35, 0.8, 0.8, 0.8)
    rig.col = put(rig.col, pearl <= 0, P["WHITE_HI"])


def _hair(rig, p):
    k = np.clip((rig.Hz - 18.4) / 10, 0, 1)
    x, y, h = (c - m * k for c, m in zip((rig.Hx, rig.Hy, rig.Hz - 14.4), p.curls, strict=True))
    x = x + p.ripple * np.sin(1.2 * h)
    d = _bulk(x, y, h)
    for root, tip in _TUFTS:
        d = smin(d, sd_capsule(x, y, h, *root, *tip, 1.5, 0.6), 0.4)
    # Cropped to the brow, the ears and the nape.
    hem = np.interp(y, (-2.4, -1.4, 1.4, 2.4), (5.9, 5.3, 5.3, 2.6)) + 0.4 * np.cos(1.9 * x + 0.6)
    near = (d < 1) & (h > hem - 0.6)
    points = np.stack((x[near], y[near], h[near]), 1)

    def nearest(seeds):
        dist = np.linalg.norm(points[:, None] - seeds[None], axis=2)
        return dist.min(1), dist.argmin(1)

    curl, which = nearest(_CURLS)
    # Shallow curls of uneven height ripple the surface. The flecks carry the rest of the texture.
    bump = (0.45 + 0.4 * np.mod(which * 0.618, 1)) * (1 - np.minimum(curl / 1.1, 1.5)**2)
    solid = (d[near] - bump <= 0) & (points[:, 2] - 0.4 * bump > hem[near] - 0.2)
    _, spot = nearest(_SPOTS)
    tone = _TONES[spot]
    # Each curl is lighter on its crest and olive in the trough around it.
    low = points[:, 2] - 0.5 * bump
    tone = np.where((bump > 0.3) & (tone == 4) & (low > 7.5), 1, tone)
    tone = np.where(bump < -0.12, np.maximum(tone, 3), tone)
    tone = np.where(bump < -0.4, 4, tone)
    # The nape is a solid olive band in the rear drawing, fading up through gold.
    tone = np.where(low < 5.6, np.maximum(tone, 3), tone)
    tone = np.where(low < 4.5, 4, tone)
    rig.col[near] = np.where(solid, _FLECKS[tone], rig.col[near])


def build(char_name, pose_name):
    assert char_name == "mrs_briefs"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _dress(rig, p)
    _arms(rig)
    _frill(rig, p)
    _face(rig, p)
    _hair(rig, p)
    return rig.finish()
