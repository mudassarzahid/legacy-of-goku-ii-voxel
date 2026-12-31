"""Wild boars, CharacterDefs 144 and 145. The two coats share all 51 drawings."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_bezier_spike, sd_capsule, sd_ellipsoid, sdf_light_and_crease, smin

DIMS = (48, 80, 72)
STAND = ((-2.4, 0, 0), (-5.4, 0, 0), (12.2, 0, 0), (6.6, 0, 0))


@dataclass(frozen=True)
class Pose:
    # Trunk pitch about the hips (nose down is positive) and its travel (y, z).
    body: float = 0
    shift: tuple = (0, 0)
    swell: float = 0
    # Head pitch, turn and tilt in the world, so it can stay level on a rearing trunk.
    head: tuple = (0, 0, 0)
    reach: tuple = (0, 0)
    ears: float = 0  # folds them back
    # Left front, right front, left rear, right rear: (y, lift, heel up).
    feet: tuple = STAND
    tail: str = "hook"
    eyes: str = "open"
    ticks: int = 0


# Tail points past the rump, in the trunk's frame. Every free end curls sideways.
TAILS = {
    "hook": ((0.5, 13.9, 13.5), (0.9, 14.7, 16.4), (2.2, 14.6, 18.4), (4.4, 14.2, 18.7), (6.3, 13.7, 17.2), (7, 13.4, 15)),
    "flick": ((0.4, 13.9, 13.6), (0.5, 14.7, 16.6), (1.5, 14.6, 18.7), (3.6, 14.2, 19.1), (5.6, 13.7, 18), (6.6, 13.4, 16)),
    "hang": ((0.6, 14, 12), (1.4, 15.4, 13.8), (3, 15.6, 15.8), (5, 15, 16.2), (6.6, 14.4, 14.8), (7, 14, 12.8)),
    "tight": ((0.3, 13.9, 13.5), (0.6, 14.7, 16.6), (1, 14.6, 18.9), (2.6, 14.2, 19.2), (4, 13.7, 17.6), (3.6, 13.4, 15.6)),
    "whip": ((-0.4, 13.9, 13.5), (-0.7, 14.9, 16.4), (-1.8, 14.8, 18.8), (-3.7, 14.4, 19), (-5.1, 13.9, 17.4), (-5.4, 13.6, 15.2)),
    "curl": ((0.2, 13.9, 13.4), (-1, 14.8, 16.2), (-1.4, 14.6, 18.6), (1, 14.2, 19.6), (3.4, 13.8, 18.4), (1.6, 13.5, 17)),
}

STEP = Pose(shift=(0.8, 0), head=(2, 0, 0), feet=((1.4, 0, 0), (-5.4, 0, 0), (13.8, 4.6, 62), (8.6, 0, 0)))
GATHER = Pose(body=3, shift=(-0.6, 0.5), head=(5, 0, 0), tail="hang",
              feet=((-1.6, 0, 0), (1.8, 3.2, 60), (6.4, 0, 0), (4.4, 0, 0)))
LEAP = Pose(body=-17, shift=(-0.6, 0.8), head=(-3, 0, 0), reach=(0.8, 0.6), ears=10, tail="whip",
            feet=((-6.6, 3.6, 30), (-4.6, 4.4, 45), (7.4, 0, 18), (2, 1.2, 20)))
LAND = Pose(body=1, head=(1, 0, 0), reach=(0.5, 0), tail="tight",
            feet=((-3.4, 0, 0), (-10, 2.4, -22), (12.6, 0, 8), (7, 0, 0)))
FLINCH = Pose(head=(-5, 0, 0), reach=(-0.4, 0.2), ears=6, eyes="shut", ticks=1)
REAR = replace(LEAP, body=-27, shift=(0.6, 0.2), head=(-7, 0, 0), reach=(2.8, 1.8), ears=10, eyes="shut", tail="curl",
               feet=((-5, 3.8, 40), (-3, 4.8, 55), (7, 0, 0), (2.4, 0, 0)), ticks=2)
CHARGE = Pose(body=4, shift=(0.4, 0), head=(27, 0, 0), reach=(-0.2, -2.6), ears=30,
              feet=((0.4, 0, 0), (-4, 0, 0), (12.6, 0, 6), (5.6, 0, 0)))

POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(swell=0.25, head=(3, 0, 0), ears=3, tail="flick", eyes="shut"),
    "walk_0": STEP,
    "walk_1": GATHER,
    "walk_2": LEAP,
    "walk_3": LAND,
    # From the front every hoof is clear of the shadow.
    "walk_front_2": replace(LEAP, body=-9, shift=(-0.6, 3), head=(2, 0, 0),
                            feet=((-6.6, 3.4, 30), (-4.6, 4, 45), (11, 2.6, 60), (9, 2.2, 55))),
    # The rear view runs a beat ahead, with the hind feet off the ground last.
    "walk_back_0": Pose(head=(1, 0, 0), feet=((-1, 0, 0), (-6, 0, 0), (9.4, 0, 0), (12, 0, 12))),
    "walk_back_1": Pose(body=-11, head=(-3, 0, 0), reach=(0, 0.4), tail="tight",
                        feet=((-7, 2.6, 24), (-5, 3.2, 36), (9, 0, 0), (12.4, 0, 14))),
    "walk_back_2": Pose(body=-1, tail="hang", feet=((-8, 0, -14), (-6, 1.4, 0), (10, 0, 0), (11, 4, 50))),
    "walk_back_3": Pose(body=5, shift=(-0.4, 1.8), head=(5, 0, 0), reach=(0, -0.6), tail="whip",
                        feet=((-7.4, 1.6, -10), (-5.6, 2.2, -10), (8.4, 4.4, 48), (7, 4.8, 56))),
    "hurt_0": FLINCH,
    "hurt_1": REAR,
    "hurt_2": Pose(body=1, head=(2, 0, 0), reach=(0.2, 0.3), ears=8, eyes="shut", tail="tight",
                   feet=((-0.8, 0, 0), (-9.6, 2.2, -18), (13.4, 3, 55), (6.4, 0, 0))),
    "hurt_3": Pose(body=1.5, head=(6, 0, 0), reach=(-0.3, -0.5), ears=8, eyes="shut",
                   feet=((-1.8, 0, 0), (-6.6, 0, 0), (12.2, 0, 0), (6, 0, 0))),
    # From the front and behind the blow lands on his right and he rears a beat later.
    "hurt_front_0": replace(FLINCH, head=(-4, 3, 2), ticks=3),
    "hurt_front_1": replace(REAR, body=-11, shift=(0, 0.2), head=(-9, 3, 2), reach=(0, 0.6), tail="tight", ticks=4,
                            feet=((-5, 2.4, 28), (-4, 2, 24), (9.6, 0, 0), (7.6, 0, 0))),
    "hurt_front_2": replace(REAR, body=-20, head=(-30, -3, -3), ticks=0,
                            feet=((-3, 0, 0), (-6, 5, 40), (8.4, 0, 0), (7, 0, 0))),
    "charge_0": CHARGE,
    "charge_1": replace(GATHER, body=4, head=(8, 0, 0), reach=(0.4, -0.6), ears=30, eyes="shut"),
    "charge_2": replace(LEAP, body=-21, head=(-6, 0, 0), reach=(1.4, 1), ears=30, eyes="shut"),
    "charge_3": replace(LAND, body=2, head=(4, 0, 0), reach=(1.2, 0), ears=16, tail="hook"),
    "charge_front_0": replace(CHARGE, body=2, head=(13, 0, 0), reach=(-0.4, -4.4), eyes="narrow",
                              feet=((-3, 0, 0), (-5, 0, 0), (11.6, 0, 0), (7.6, 0, 0))),
    "charge_front_1": replace(GATHER, body=5, head=(12, 0, 0), reach=(0.2, -3.2), ears=36, eyes="narrow", tail="tight"),
    "charge_back_0": replace(CHARGE, tail="hang", feet=((-1.6, 0, 0), (-4, 0, 0), (10, 0, 0), (9, 3.4, 45))),
    "charge_back_2": Pose(body=-19, head=(-5, 0, 0), reach=(0.8, 1), ears=30, tail="tight",
                          feet=((-6.6, 4, 30), (-4.6, 4.8, 45), (8, 0, 0), (11, 0, 16))),
}

IDLE = ("idle_0", "idle_1")
WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
HURT = ("hurt_0", "hurt_1", "hurt_2", "hurt_3")
CHARGES = ("charge_0", "charge_1", "charge_2", "charge_3")
ANIMATIONS = {}
DIRECTIONS = {
    0: (IDLE, ("idle_0", "idle_0"), IDLE, IDLE),  # drawn still from behind
    1: (("walk_0", "walk_1", "walk_front_2", "walk_3"),
        ("walk_back_0", "walk_back_1", "walk_back_2", "walk_back_3"), WALK, WALK),
    2: (("hurt_front_0", "hurt_front_1", "hurt_front_2", "hurt_2"),
        ("hurt_front_0", "hurt_front_1", "hurt_front_2", "hurt_3"), HURT, HURT),
    # The ROM closes the front and rear charges with frames of the gallop.
    6: (("charge_front_0", "charge_front_1", "walk_front_2", "walk_3"),
        ("charge_back_0", "walk_back_0", "charge_back_2", "walk_back_2"), CHARGES, CHARGES),
}

# Khaki, tan and dun as drawn for lit fur. The orbit light dims upright faces by a
# third, so the flanks take the next brighter tone to look like the drawing.
COATS = {
    "boar": (ramp("BOAR_KHAKI", "TAN_MID", "BOAR_DUN"), ramp("OCHRE_HI", "OCHRE_MID", "OCHRE_SH")),
    "boar_grey": (ramp("NG_2", "BOAR_GREY", "NG_4"), ramp("NG_1", "BOAR_GREY", "NG_4")),
}
PALE, TAN, DUN = "pale", "tan", "dun"
TUSK = ramp("WHITE_HI", "NG_1", "NG_3", "NG_5")
HOOF = ramp("NG_4", "NG_4", "NG_5", "NG_6")
PINK = ramp("SNOUT_HI", "SNOUT_MID", "SNOUT_MID", "SNOUT_SH")
INK = P["EYE_PUPIL"]
# White ticks fly off the blow: ahead of the snout in profile, over his right brow otherwise.
TICKS = {
    1: (((0, -12, 17.6), (0, -12, 19.4)), ((0, -14, 16.2), (0, -15.2, 17.6)), ((0, -15, 14.6), (0, -16.6, 14.6))),
    2: (((0, -13.6, 20.2), (0, -13.6, 20.6)), ((0, -15.4, 16.6), (0, -15.6, 16.6))),
    3: (((-3, -7, 23), (-3, -7, 25)), ((-5.2, -7, 22), (-6.4, -7, 23.4)), ((-6, -7, 19.6), (-7.8, -7, 19.6))),
    4: (((-3, -7, 24), (-3, -7, 24.6)), ((-6.4, -7, 23), (-6.6, -7, 23.2)), ((-7.4, -7, 19.4), (-7.6, -7, 19.4))),
}
HIPS = (0, 8, 8)
NECK = (0, -3, 13)

# Khaki patches on the flank: centre (y, z), radii, slant.
BLOTCHES = (
    (-3.6, 11, 1.8, 6, 0.12), (2.2, 16.6, 3.1, 5, 0.3), (4.6, 10, 2.1, 1.3, 0),
    (9.2, 11.4, 2, 4.4, -0.3), (6.2, 14, 1.5, 1.2, 0),
)
# Crest bristles from the nape to the rump: x, root (y, z), tip (y, z), radius.
CREST = (
    (0, -5, 15.4, -2.7, 20.9, 1.6), (0, -2, 16.5, 0.6, 20.6, 2.1), (0, 0.6, 17.6, 4.8, 23.8, 2.4),
    (0, 4, 16.6, 7.6, 19.6, 2.3), (0, 7, 13.6, 10.6, 16.4, 1.9),
    (2.3, -3.6, 15, -1.3, 18.8, 1.5), (2.7, -0.4, 16, 2.4, 19.9, 1.7), (1.9, 3, 16, 6.4, 19.9, 1.7),
    (2.7, 6.4, 13, 9.4, 15.2, 1.6),
)


def _tone(d, colors, t=(0.62, -0.1, -0.6)):
    # A centred key light: the kit's leans left and would split the broad back.
    return shade(d, colors, t=t, light=(0, -0.3, 0.95), curv_k=0.5)


class Boar(Volume):
    def __init__(self, coat):
        super().__init__(DIMS[::-1])
        self.coat = np.array(coat, np.uint8)
        self.dun = coat[0][2]

    def fur(self, d, kind):
        """Coat colour for kind 0 to 2, a step darker on each turn away from the light."""
        light, crease = sdf_light_and_crease(d, light=(0, -0.3, 0.95))
        light = light + 0.4*np.clip(crease, -0.5, 0.3)
        kind = np.minimum(kind + (light < -0.35) + (light < -0.75), 2)
        return self.coat[np.where(light > 0.6, 0, 1), kind]

    def paint(self, col, d, material):
        if isinstance(material, str):
            material = self.fur(d, (PALE, TAN, DUN).index(material))
        elif isinstance(material, tuple):
            material = _tone(d, material)
        np.copyto(col, material, where=d <= 0, casting="unsafe")


def _thatch(along, across, length=5.4, width=3.1):
    """Overlapping pointed locks: 0 at a root, rising to 1 at the tip."""
    row = np.floor(across/width)
    edge = np.abs(2*(across/width-row)-1)
    return (along/length + 0.45*edge + row*0.382) % 1


def _placed(p, point):
    x, y, z = _fwd_rotate(tuple(a-b for a, b in zip(point, HIPS, strict=True)), (p.body, 0, 0))
    return x, y+HIPS[1]+p.shift[0], z+HIPS[2]+p.shift[1]


def _head_center(p):
    x, y, z = _placed(p, NECK)
    return x, y-3.2-p.reach[0], z-1.2+p.reach[1]


def _trunk(boar, p):
    col, x, y, z = boar.region((0, 1, 15), (11, 19, 17))
    u, v, h = _inv_transform(x, y, z, _placed(p, HIPS), (p.body, 0, 0), HIPS)
    # The back narrows to its crest, as drawn from the front.
    a = np.abs(u)*(1+0.045*np.maximum(h-12.5, 0))
    k = p.swell
    d = smin(sd_ellipsoid(u, v, h, 0, 1.6, 13.2+k, 5.9+k, 7.6, 7.2), sd_ellipsoid(u, v, h, 0, -3.6, 11.6, 5.3, 5.4, 5.5), 1.5)
    d = smin(d, sd_ellipsoid(a, v, h, 0.9, 8.3, 10.6, 5, 4.9, 4.8), 1.5)
    # Shoulders and haunches wear the same shaggy coat as the flanks.
    d = smin(d, sd_ellipsoid(a, v, h, 3.4, -3.7, 10.4, 2.6, 2.8, 4), 0.8)
    d = smin(d, sd_ellipsoid(a, v, h, 3.7, 8.6, 10, 2.8, 3.4, 4.4), 0.8)
    nx, ny, nz = _head_center(p)
    neck = sd_capsule(x, y, z, *_placed(p, (0, -0.5, 12.6)), nx, ny+3.4, nz+0.8, 5.2, 4)
    d = smin(d, neck, 1.5)
    round_ = 6*np.arctan2(a, h-9)
    lock = _thatch(v+0.5*round_, round_-0.3*v)
    d = d + 0.5 - 1.15*lock
    crest = np.full(d.shape, 1e6, np.float32)
    for cx, y0, z0, y1, z1, r in CREST:
        mid = (cx*1.1, 0.62*y0+0.38*y1, 0.36*z0+0.64*z1)
        crest = np.minimum(crest, sd_bezier_spike(np.abs(u), v, h, (cx, y0, z0), mid, (cx*1.15, y1, z1), r, 0.8*r, 0.35, steps=5))
    d = smin(d, crest, 0.5)
    blotch = np.full(d.shape, 9, np.float32)
    for cy, cz, ry, rz, slant in BLOTCHES:
        blotch = np.minimum(blotch, np.hypot((v-cy-slant*(h-cz))/ry, (h-cz)/rz))
    kind = np.where(blotch + 0.6*(0.5-lock) < 1, 0, 1)
    kind = np.where((crest < 0.3) & (a < 1.7), 0, kind)
    boar.paint(col, d, boar.fur(d, np.where(lock < 0.12, 2, kind)))


def _tail(boar, p):
    points = [_placed(p, q) for q in ((0, 11.6, 11.5), *TAILS[p.tail])]
    for i, (a, b) in enumerate(zip(points, points[1:], strict=False)):
        tuft = i >= len(points)-3
        r = (1.4, 0.85, 0.65, 0.65, 1.05, 1)[i]
        boar.bar(a, b, r, PALE if tuft else DUN, (0.85, 0.65, 0.65, 1.05, 1, 0.4)[i])


def _legs(boar, p):
    for i, (y, lift, heel) in enumerate(p.feet):
        front, side = i < 2, -1 if i % 2 else 1
        x = side*(3.7 if front else 4.2)
        lean = np.sin(np.radians(heel))
        ankle = (x, y+0.3-1.2*lean, 2.4+lift+1.1*lean)
        if front:
            root = _placed(p, (side*3.3, -3.6, 9))
            knee = (x, 0.5*(root[1]+y)-0.5-0.3*lift, 0.45*root[2]+0.55*ankle[2])
            boar.bar(root, knee, 2, TAN, 1.5)
            boar.bar(knee, ankle, 1.45, PALE, 1.1)
        else:
            root = _placed(p, (side*3.3, 8.6, 9.6))
            knee = (x, 0.6*root[1]+0.4*y-0.9, 0.5*root[2]+0.5*ankle[2]+0.6)
            hock = (x, y+1.1, 0.25*root[2]+0.75*ankle[2]+0.6)
            boar.bar(root, knee, 2.4, PALE, 1.9)
            boar.bar(knee, hock, 1.8, PALE, 1.25)
            boar.bar(hock, ankle, 1.25, TAN, 1.1)
        center = (x, y, 1.1+lift)
        col, gx, gy, gz = boar.region(center, (3, 3.5, 3.5))
        u, v, h = _inv_transform(gx, gy, gz, center, (heel, 0, 0), (0, 0, 0))
        for toe in (-0.75, 0.75):
            hoof = np.maximum(sd_capsule(u, v, h, toe, 0.2, 0.5, toe, -0.4, -0.5, 0.95, 1.05), -1.1-h)
            boar.paint(col, hoof, HOOF)


def _snout(boar, col, a, v, h):
    """Two lobes with a cleft above and below. Each nostril faces out from its own."""
    lobe = sd_ellipsoid(a, v, h, 1.65, -5.9, -2.6, 2, 2.4, 2.2)
    pad = smin(lobe, sd_ellipsoid(a, v, h, 0, -5.9, -2.6, 1.6, 1.9, 1.5), 0.3)
    color = _tone(pad, PINK)
    color = np.where(h < -3.7, P["SNOUT_SH"], color)
    color = np.where(v > -4.9, P["SNOUT_SH"], color)
    nostril = np.hypot((a-1.7)/0.75, (h+2.5)/0.75) < 1
    boar.paint(col, pad, np.where(nostril & (v < -6.6), INK, color))


def _eye(boar, col, face, a, v, h, eyes):
    # Measured along the skin from the bridge, so one eye bends around the brow corner.
    arc = 3*np.arctan2(a, -v)
    near = (face <= 0) & (face > -1.6) & (v < 1)
    lid = 2.75+0.3*np.clip(arc-0.6, 0, 3)
    span = near & (arc > 0.55) & (arc < 3.5)
    np.copyto(col, boar.dun, where=near & (arc > 0.3) & (arc < 4.1) & (h > lid) & (h < lid+1))
    if eyes == "shut":
        np.copyto(col, boar.dun, where=span & (np.abs(h-1.7-0.15*arc) < 0.36))
        return
    ball = span & (h > (0.6 if eyes == "open" else 1.6)) & (h < lid)
    np.copyto(col, P["BANDANA_SH"], where=ball)
    np.copyto(col, P["EYE_GLOW_RED"], where=ball & (h > 1.75))
    np.copyto(col, INK, where=ball & ((arc < 1.85) | (h > lid-0.5)))


def _head(boar, p):
    center = _head_center(p)
    col, x, y, z = boar.region(center, (11, 12, 12))
    u, v, h = _inv_transform(x, y, z, center, p.head, (0, 0, 0))
    a = np.abs(u)
    skull = sd_capsule(u, v, h, 0, 3, 1.6, 0, 0, 1.6, 4.7, 3)
    muzzle = sd_capsule(u, v, h, 0, 0, -2.4, 0, -4.8, -2.6, 2.5, 2)
    jowl = sd_ellipsoid(a, v, h, 2.5, 0.8, -2.4, 2.6, 3.2, 2.9)
    jaw = sd_capsule(u, v, h, 0, 0, -4.2, 0, -4.6, -4.4, 1.9, 1.25)
    face = smin(smin(skull, muzzle, 0.6), smin(jowl, jaw, 0.8), 0.6)
    blaze = (a < 1.1+0.7*np.sin(1.9*h)) & (h > 3.4)
    cheek = np.hypot((v-2.4)/1.3, (h+1)/3) < 1
    boar.paint(col, face, boar.fur(face, np.where(blaze | cheek, 0, 1)))
    for x0, y0, z0, x1, y1, z1 in ((0, 0.4, 3.4, 0, 1.8, 7), (1.9, 1.2, 3.6, 2.4, 3, 6.3)):
        boar.paint(col, sd_capsule(a, v, h, x0, y0, z0, x1, y1, z1, 1.4, 0.35), PALE)
    for z0, x1, z1 in ((0.4, 5.6, -0.6), (-2.2, 4.9, -3.2)):
        boar.paint(col, sd_capsule(a, v, h, 3.6, 2.4, z0, x1, 4.6, z1, 1.5, 0.35), TAN)
    _eye(boar, col, face, a, v, h, p.eyes)
    _snout(boar, col, a, v, h)
    _ears(boar, col, a, v, h, p.ears)
    tusk = sd_bezier_spike(a, v, h, (3, -1.4, -3.2), (7, -3.4, -3.8), (5.2, -3, 3.7), 1.7, 1.35, 0.4, steps=10)
    # A dark gum line keeps ivory apart from the grey coat.
    np.copyto(col, boar.dun, where=(col > 0) & (tusk < 0.8))
    color = shade(tusk, TUSK, t=(0.75, 0.1, -0.4), light=(0, -0.7, 0.71))
    color = np.where((h < -2.4) & (v > -2.6), np.where(v > -1.6, P["NG_5"], P["NG_3"]), color)
    boar.paint(col, tusk, color)


def _ears(boar, col, a, v, h, fold):
    # A leaf out and back from the temple, cupped and pink on the forward side.
    u, w, t = _inv_transform(a, v, h, (3.9, 1.5, 3.2), (0, 25+fold, -20), (0, 0, 0))
    leaf = np.maximum(sd_ellipsoid(u, w, t, 2.1, 0, 0, 3.1, 1.1, 2.1), -sd_ellipsoid(u, w, t, 2.2, -1.2, -0.2, 2.2, 1, 1.4))
    inner = (w < 0) & (np.hypot((u-2.1)/2.3, (t+0.4)/1.5) < 1)
    boar.paint(col, leaf, np.where(inner, np.where(t > 0, P["SNOUT_MID"], P["SNOUT_HI"]), boar.fur(leaf, 1)))


def build(char_name, pose_name):
    boar = Boar(COATS[char_name])
    p = POSES[pose_name]
    _tail(boar, p)
    _legs(boar, p)
    _trunk(boar, p)
    _head(boar, p)
    for start, end in TICKS.get(p.ticks, ()):
        boar.bar(start, end, 0.6, P["WHITE_HI"])
    return clean_isolated(boar.col)
