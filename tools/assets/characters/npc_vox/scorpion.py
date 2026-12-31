"""Giant scorpions (CharacterDefs 112-114): chained spine and tail painted once and recoloured."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sdf_light_and_crease

DIMS = (56, 80, 60)
SHELL = (1, 2, 3, 4, 5)  # glint, light, mid, shade, crease
PLATE = (6, 7, 8, 9, 10)
PINK, RED, WHITE = 11, 12, 13
SHADES = {
    "scorpion": (
        "HAT_HI", "A16_HI", "A16_MID", "A16_SH", "A16_DEEP",
        "HAT_HI", "TAN_HI", "TAN_MID", "BROWN_MID", "BROWN_SH",
        "SNOUT_MID", "BANDANA_DEEP", "WHITE_HI"),
    "scorpion_red": (
        "EYE_GLOW_RED", "BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_DEEP",
        "EYE_GLOW_RED", "BOOT_HI", "GI_ORG_MID", "BOOT_MID", "GI_ORG_SH",
        "SNOUT_MID", "RED_SH", "WHITE_HI"),
    "scorpion_silver": (
        "WHITE_HI", "NG_1", "BOAR_GREY", "NG_4", "NG_6",
        "WHITE_HI", "WHITE_HI", "CREAM", "NG_3", "NG_4",
        "SNOUT_MID", "BANDANA_DEEP", "WHITE_HI"),
}

# Claw: wrist position, then how far it turns inward, pitches up and gapes.
CLAWS = ((-6.6, -9.6, 4.6, 24, -14, 10), (6.6, -9.6, 4.6, 24, -14, 10))
FEET = ((0, 0),) * 8


def _claws(right=(), left=()):
    """Offsets from the resting claws; one tuple moves both, as outward, y, z, turn, pitch, gape."""
    out = []
    for side, base, move in zip((-1, 1), CLAWS, (right, left or right), strict=True):
        move = (*move, *(0,)*(6-len(move)))
        out.append((base[0]+side*move[0], *(a+b for a, b in zip(base[1:], move[1:], strict=True))))
    return tuple(out)


def _curl(side, top=18.8, hook=1.9, back=0.0):
    """The scorpion's question mark: `side` swings the bulb, `hook` drops it below the arch."""
    return ((-0.05*side, 10.2, 9), (-0.2*side, 11+0.4*back, 0.72*top), (-0.1*side, 9+0.8*back, top-0.8),
            (0.3*side, 5.1+back, top), (0.9*side, 0.6+back-0.1*side*(hook < 1), top-hook),
            (side, -2.4+back, top-hook-3+0.3*(hook < 1)))


@dataclass(frozen=True)
class Pose:
    # Tail joints behind the rump, then the bulb, then the point of the sting.
    tail: tuple = _curl(-3, hook=2.6)
    claws: tuple = CLAWS
    arms: int = 6                  # the plate that carries the arms
    root: tuple = (6.4, 6.3)       # rearmost plate, (y, z)
    rise: tuple = (0,) * 6         # climb from each plate to the next, degrees
    head: float = 0
    turn: float = 0                # the whole trunk, degrees
    feet: tuple = FEET             # (forward, lift), right then left from the front
    eyes: bool = True
    marks: str = ""


def _gait(first, reach, lift=0.0):
    """Alternating tetrapods: legs 1 and 3 of a side step with 2 and 4 of the other."""
    lead = [(i % 4 + i // 4) % 2 == first for i in range(8)]
    return tuple((reach if q else -reach, lift if q else 0) for q in lead)


def _walk(claw, sways, lean):
    """Four beats: a claw reaches, the legs change over, the other claw reaches."""
    ahead, behind = (0, -1.5, 0.2, 0, 0, 12), (0.2, 1, 0.3, 4, 0, -10)
    pair = (behind, ahead) if claw > 0 else (ahead, behind)
    a, b, c, d = sways
    return (
        Pose(tail=_curl(a, 18, 1.9), claws=_claws(*pair), turn=lean*claw, feet=_gait(claw > 0, 1.5)),
        Pose(tail=_curl(b, 19, 1.6), claws=_claws((0, -0.2, 0.5)), root=(6.4, 6.7), feet=_gait(claw < 0, 0.2, 1.7)),
        Pose(tail=_curl(c, 20.2, 1.2), claws=_claws(*pair[::-1]), turn=-lean*claw, feet=_gait(claw < 0, 1.5)),
        Pose(tail=_curl(d, 19, 1.6), claws=_claws((0, -0.2, 0.5)), root=(6.4, 6.7), feet=_gait(claw > 0, 0.2, 1.7)),
    )


FLINCH = Pose(tail=_curl(-3, 19.4, 1.7, 1.6), claws=_claws((-0.4, 1.4, 0.4, 10, 0, -14)), root=(7.2, 6),
              rise=(12, 24, 34, 38, 18, -18), head=-58, eyes=False)
REAR = Pose(tail=_curl(-2.6, 21.6, 1.5, 1.8), claws=_claws((-1.6, -2, -0.4, -10, 0, -16)), arms=3, root=(5.4, 6.6),
            rise=(8, 28, 46, 58, 62, 62), head=36, eyes=False,
            feet=((1, 6.2), (0.6, 2.6), (0, 0), (-1.2, 0))*2)
OVER = ((0, 7, 14.4), (0, 3, 17.4), (0, -3, 18.2), (0, -8.2, 16.4), (0, -12, 13.6), (0, -15.2, 12.2))
LASH = Pose(tail=OVER, claws=_claws((-0.2, 0.8, 0, 6, 0, -12)), root=(5.4, 10.9), rise=(-24, -30, -24, -12, 0, 0),
            feet=((0, 0), (0, 0), (0.6, 0), (-0.8, 0))*2, marks="lash_side")

POSES = {
    # The arch holds still while the bulb swings in and out from under it.
    "idle_0": Pose(),
    "idle_1": Pose(tail=_curl(-0.9, hook=0.7), claws=_claws((0, 0, 0, 0, 0, -12))),
    **{f"walk_{i}": p for i, p in enumerate(_walk(1, (-3, -0.8, 3.5, 0), 4))},
    # From behind and in the west profile the other claw leads and the tail barely sways.
    **{f"walk_alt_{i}": p for i, p in enumerate(_walk(-1, (-1.8, -1.4, -0.4, -0.9), 3))},
    "hurt_0": FLINCH,
    "hurt_1": replace(REAR, marks="side"),
    "hurt_2": replace(FLINCH, root=(6.6, 6), claws=_claws((-0.2, 0.8, 0.2, 6, 0, -6)), rise=(8, 18, 28, 32, 16, -14),
                      head=-48, marks="side_dots"),
    "hurt_3": Pose(tail=_curl(-3, 20.4, 1.7, 0.6), claws=_claws((0.5, -0.4, 0.2, -4, 0, 10))),
    "hurt_front_0": replace(FLINCH, marks="front"),
    "hurt_front_1": replace(REAR, claws=_claws((0, 1.2, 0.8, 4)), marks="front_dots"),
    "hurt_back_1": replace(REAR, tail=_curl(-2, 13.4, 1.8, 4.6), claws=_claws((0.8, 4.4, 1.6, 16, 0, -20)), marks="back"),
    "hurt_back_2": replace(FLINCH, marks="back_dots"),
    "sting_0": Pose(tail=_curl(-3, 21.4, 1.4, 2), claws=_claws((0, 1.4, 0.2)), root=(7.6, 6.1),
                    feet=((-0.8, 0),)*8),
    "sting_1": LASH,
    "sting_front_1": replace(LASH, tail=(*OVER[:3], (0, -9, 14.6), (0, -12.8, 8.8), (0, -14.6, 5.4)), marks="lash_front"),
    "sting_back_1": replace(LASH, tail=(*OVER[:3], (0, -8.4, 17.2), (0, -12.6, 15.6), (0, -15.8, 14.6)), marks="lash_back"),
    "sting_2": Pose(tail=((0, 10, 9.4), (0, 9, 13.6), (0, 5.2, 16), (0, 0.2, 15.4), (0, -5, 12.4), (0, -7.9, 9.8)),
                    root=(6, 7.4), rise=(-10, -14, -8, 0, 0, 0), claws=_claws((0, 0.4, 0, 4, 0, -8))),
    "sting_side_2": Pose(tail=_curl(-0.5, 20.4, 1.2, 0.4), root=(6.2, 7.6), rise=(-14, -16, -6, 0, 0, 0),
                         claws=_claws((0, 0.4, 0.2, 4, 0, -8))),
    "sting_side_3": Pose(tail=_curl(-1.4, 17.8, 1.8), root=(6.4, 6), claws=_claws((0.2, -0.3, 0, -3, 0, 6))),
}

WALK = tuple(f"walk_{i}" for i in range(4))
WALK_ALT = tuple(f"walk_alt_{i}" for i in range(4))
HURT = ("hurt_0", "hurt_1", "hurt_2", "hurt_3")
STING = ("sting_0", "sting_1", "sting_side_2", "sting_side_3")
IDLE = ("idle_0", "idle_1")
ANIMATIONS = {}  # every action differs by direction
DIRECTIONS = {
    # Seen from behind the game repeats one idle drawing.
    0: (IDLE, ("idle_0", "idle_0"), IDLE, IDLE),
    1: (WALK, WALK_ALT, WALK_ALT, WALK),
    2: (("hurt_front_0", "hurt_front_1", "hurt_0", "hurt_3"),
        ("hurt_0", "hurt_back_1", "hurt_back_2", "hurt_3"), HURT, HURT),
    # Front and rear settle on the very drawings of the walk.
    6: (("sting_0", "sting_front_1", "sting_2", "walk_3"),
        ("sting_0", "sting_back_1", "sting_2", "walk_alt_0"), STING, STING),
}

# White strokes of the actor frames: start, end, start radius, end radius.
BLOW = {
    "front": (((-8.8, -9, 13.4), (-7.6, -9, 12.2)), ((-9.6, -9, 10.4), (-7.6, -9, 10.4)), ((-8.8, -9, 7.2), (-7.6, -9, 8.4))),
    "back": (((0.4, -5, 20.8), (0.4, -5, 22)), ((3.4, -5, 20.6), (2.4, -5, 19.6)), ((4.8, -5, 17.6), (3.6, -5, 17.6))),
    "side": (((0, -9.8, 17.8), (0, -8.7, 16.6)), ((0, -11.8, 14.4), (0, -10.2, 14.4)), ((0, -10.6, 11), (0, -9.6, 12.2))),
}
MARKS = {
    **{k: [(*q, 0.55, 0.55) for q in v] for k, v in BLOW.items()},
    **{k+"_dots": [(q[0], q[0], 0.6, 0.6) for q in v] for k, v in BLOW.items()},
    "lash_side": [((0, -16.6, 14.6), (0, -14, 17.4), 0.95, 0.75), ((0, -14, 17.4), (0, -10.6, 20.8), 0.6, 0.5),
                  ((0, -15, 18.2), (0, -13.4, 20.4), 0.55, 0.45), ((0, -16.6, 10.2), (0, -14, 7.8), 0.85, 0.5),
                  ((0, -14.4, 9.8), (0, -13, 8.8), 0.5, 0.45)],
    "lash_front": [q for s in (-1, 1) for q in (
        ((2.2*s, -15.6, 1.4), (4.6*s, -14.4, 4.2), 0.8, 1.2), ((4.6*s, -14.4, 4.2), (7*s, -12.4, 8.6), 1.2, 0.5))],
    "lash_back": [q for s in (-1, 1) for q in (
        ((2.8*s, -15.4, 16.4), (4.6*s, -15, 15.8), 0.65, 0.55), ((5.9*s, -14.8, 15.2), (7.2*s, -14.6, 14.6), 0.55, 0.5),
        ((3.4*s, -14.6, 14.4), (7*s, -13, 11.2), 0.7, 0.45))],
}


class Frame:
    """Axes of a part: u to its left, v backward, h up, about a point."""

    def __init__(self, origin, forward, side=(1, 0, 0)):
        f = np.array(forward, float)
        f /= np.linalg.norm(f)
        s = np.array(side, float)
        s -= f*(s @ f)
        s /= np.linalg.norm(s)
        self.o = np.array(origin, float)
        self.m = np.stack([s, -f, np.cross(s, -f)])

    def local(self, x, y, z):
        x, y, z = x-self.o[0], y-self.o[1], z-self.o[2]
        return tuple(a[0]*x + a[1]*y + a[2]*z for a in self.m)

    def at(self, u, v, h):
        return tuple(self.o + np.array((u, v, h)) @ self.m)


def _tone(d, slots, cuts=(0.92, -0.08, -0.66), lift=0.0):
    # Lit from straight above: the kit's key leans left and would split the shell.
    ndl, _ = sdf_light_and_crease(d, light=(0, -0.3, 0.954))
    return np.select([ndl+lift > c for c in cuts], slots[1:4], slots[4])


def _put(col, d, colour):
    np.copyto(col, _tone(d, colour) if isinstance(colour, tuple) else colour, where=d <= 0, casting="unsafe")


def _bead(model, center, along, r, half, glint=0.0):
    f = Frame(center, along, (1, 0, 0) if abs(along[0]) < 0.9*np.linalg.norm(along) else (0, 1, 0))
    size = max(r, half)
    col, x, y, z = model.region(center, (size,)*3)
    u, v, h = f.local(x, y, z)
    d = sd_ellipsoid(u, v, h, 0, 0, 0, r, half, r)
    # Each joint is brightest around its middle, so the chain reads from any side.
    colour = _tone(d, SHELL, lift=0.5*(1-2.8*(v/half)**2))
    spot = (np.hypot(x-center[0], y-center[1]) < glint) & (z > center[2])
    _put(col, d, np.where(spot, SHELL[0], colour))


def _limb(model, a, b, r, end, colour=SHELL):
    center = tuple((u+v)/2 for u, v in zip(a, b, strict=True))
    col, x, y, z = model.region(center, tuple(abs(u-v)/2+max(r, end) for u, v in zip(a, b, strict=True)))
    _put(col, sd_capsule(x, y, z, *a, *b, r, end), colour)


STEP = 2.0
WIDE = (3.6, 4.3, 4.8, 5, 5, 4.8, 4.2)
TALL = (2.5, 2.8, 3, 3.1, 3, 2.9, 2.7)


def _spine(p):
    """Frames of the seven plates from the rump forward, then the head."""
    t = np.radians(p.turn)
    side = (np.cos(t), np.sin(t), 0)

    def place(y, z):
        return (-y*np.sin(t), y*np.cos(t), z)

    def heading(a):
        a = np.radians(a)
        return (np.sin(t)*np.cos(a), -np.cos(t)*np.cos(a), np.sin(a))

    y, z = p.root
    frames = []
    climb = (*p.rise, p.rise[-1])
    for i, a in enumerate(climb):
        lean = (climb[max(i-1, 0)]+a)/2
        frames.append(Frame(place(y, z), heading(lean), side))
        if i < 6:
            y -= STEP*np.cos(np.radians(a))
            z += STEP*np.sin(np.radians(a))
    neck = frames[-1].at(0, -1, -0.2)
    d = heading(p.head)
    return frames, Frame(tuple(n+1.2*q for n, q in zip(neck, d, strict=True)), d, side)


def _plate(model, frame, wide, tall):
    """A barrel whose raised rear edge laps over the plate behind it."""
    col, x, y, z = model.region(frame.o, (6, 6, 6))
    u, v, h = frame.local(x, y, z)
    lap = 1+0.055*np.clip(v, -2, 2)
    r = np.hypot(u/(wide*lap), h/(tall*lap))
    d = (((np.abs(v)/1.75)**4+r**4)**0.25-1)*tall
    a = np.abs(u)/wide
    colour = np.select([a < 0.62, h > -0.4], [PLATE[1], PLATE[2]], PLATE[3])
    colour = np.where(h < -0.4, PLATE[3], colour)
    colour = np.where((h < -1.2) & (a < 0.55), PLATE[2], colour)
    colour = np.where(v > 0.75, np.where(h > 0, PLATE[3], PLATE[4]), colour)
    colour = np.where((np.abs(u) < 0.95) & (h > 0) & (v < 0.1) & (v > -1), PLATE[0], colour)
    _put(col, d, colour)


def _head(model, f, eyes):
    col, x, y, z = model.region(f.o, (6, 6, 6))
    u, v, h = f.local(x, y, z)
    a = np.abs(u)
    skull = sd_ellipsoid(u, v, h, 0, 0, 0, 3.7, 2.9, 2.6)
    colour = _tone(skull, SHELL)
    # One eye bends around the front corner: red toward the nose, pink behind.
    bearing = np.degrees(np.arctan2(a/3.7, -v/2.9))
    band = (np.abs(h-0.5) < 0.88) & (bearing > 9) & (bearing < 68)
    if eyes:
        colour = np.where(band, np.where(bearing < 38, RED, PINK), colour)
    else:
        colour = np.where(band & (np.abs(h-0.5) < 0.3), SHELL[3], colour)
    _put(col, skull, colour)
    for s in (-1, 1):
        _limb(model, f.at(1.1*s, -1.9, -1.3), f.at(0.9*s, -3, -2), 0.85, 0.55)


def _claw(model, shoulder, side, claw):
    *wrist, turn, pitch, gape = claw
    t, q = np.radians(turn), np.radians(pitch)
    f = Frame(wrist, (-side*np.sin(t)*np.cos(q), -np.cos(t)*np.cos(q), np.sin(q)))
    palm = f.at(0, 0.6, 0)
    elbow = tuple((a+b)/2+k for a, b, k in zip(shoulder, palm, (1.5*side, 0.9, 0.9), strict=True))
    _limb(model, shoulder, elbow, 1.4, 1.45)
    _limb(model, elbow, palm, 1.45, 1.3)
    # A long outer finger hooks round to meet the short hinged one.
    fingers = (((1.3, -1.2, -0.2), (2.1, -3.8, -0.3), (0.5, -5.9, -0.4), 1.6),
               ((-1.6, -1, 0.3), (-2.7, -2.7, 0.5), (-2.1, -4.7, 0.5), 1.2))
    g = np.radians(gape-24)
    for (*joints, r), swing in zip(fingers, (0, g), strict=True):
        turned = [(q[0]*np.cos(swing)+q[1]*np.sin(swing), q[1]*np.cos(swing)-q[0]*np.sin(swing), q[2]) for q in joints]
        pts = [f.at(side*u, v, h) for u, v, h in turned]
        _limb(model, pts[0], pts[1], r, r*0.9)
        _limb(model, pts[1], pts[2], r*0.9, 0.5)
    _bead(model, f.at(0, 0, 0), f.m[1], 2.7, 2.8, 1)
    _limb(model, f.at(-0.3*side, -2.2, 0), f.at(-0.3*side, -2.6, 0), 1.1, 0.9, SHELL[4])


def _legs(model, spine, feet):
    # Knees of the middle pairs stand above the back, as the profile shows.
    for i, (step, lift) in enumerate(feet):
        side, n = (1 if i > 3 else -1), i % 4
        body = spine[(5, 4, 2, 1)[n]]
        reach = (-4.6, 2, 5.4, 11)[n]
        hip = body.at(3.2*side, 0, -1.1)
        base = hip[1]
        foot = (side*(8.3, 8.8, 8.8, 8.2)[n], reach-step, 0.5+lift)
        high = max((7.8, 11.4, 11.6, 9.6)[n]+0.5*lift, hip[2]+2.6-0.5*lift)
        knee = (side*6.4, 0.5*(base+foot[1])-0.2*step-(0.6, 1.4, 0, 0)[n], high)
        shin = (side*8.5, 0.25*knee[1]+0.75*foot[1], 4.8+lift)
        _limb(model, hip, knee, 1.05, 0.95)
        _limb(model, knee, shin, 0.95, 0.7)
        _limb(model, shin, foot, 0.7, 0.5)


def _tail(model, rump, points):
    """Seven beads on a smooth curve, then the bulb and its hooked point."""
    *joints, tip = [np.array(q, float) for q in points]
    p = [np.array(rump.at(0, 0.8, 0.3)), *joints]
    p = [2*p[0]-p[1], *p, 2*p[-1]-p[-2]]
    curve = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:], strict=False):
        for t in np.linspace(0, 1, 16, endpoint=False):
            curve.append(0.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    curve = np.array(curve)
    run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    stops = np.linspace(0, run[-1]-3, 8)
    beads = np.stack([np.interp(stops, run, curve[:, k]) for k in range(3)], 1)
    ahead = np.stack([np.interp(stops+0.8, run, curve[:, k]) for k in range(3)], 1)
    half = 0.62*(stops[1]-stops[0])
    for i, (c, n) in enumerate(zip(beads, ahead, strict=True)):
        _bead(model, tuple(c), n-c, 2.25-0.05*i, max(half, 1.8), 0.6)
    bulb = joints[-1]
    _limb(model, tuple(bulb+0.45*(tip-bulb)), tuple(tip), 1.25, 0.45, (0, 3, 4, 5, 5))
    _bead(model, tuple(bulb), curve[-1]-beads[-1], 2.85, 3.2, 1.3)


def build(char_name, pose_name):
    p = POSES[pose_name]
    model = Volume(DIMS[::-1])
    spine, head = _spine(p)
    _tail(model, spine[0], p.tail)
    _legs(model, spine, p.feet)
    for frame, wide, tall in zip(spine, WIDE, TALL, strict=True):
        _plate(model, frame, wide, tall)
    _head(model, head, p.eyes)
    for side, claw in zip((-1, 1), p.claws, strict=True):
        root = head if p.arms == 6 else spine[p.arms]
        _claw(model, root.at(2.6*side, 0.6, -0.9), side, claw)
    for mark in MARKS.get(p.marks, ()):
        _limb(model, *mark, WHITE)
    lut = np.array([0]+[P[name] for name in SHADES[char_name]], dtype=np.uint8)
    return lut[clean_isolated(model.col)]
