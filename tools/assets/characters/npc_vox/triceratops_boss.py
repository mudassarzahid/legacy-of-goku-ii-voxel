"""Adult triceratops, the juvenile's mother. CharacterDef 127, 64x64 drawings."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

DIMS = (128, 164, 126)
STAND = (0, 0, 0)


@dataclass(frozen=True)
class Pose:
    # Head pitch (nose down is positive), turn and tilt about the neck.
    head: tuple = (0, 0, 0)
    reach: float = 0
    lift: float = 0
    body: float = 0
    swell: float = 0
    sway: float = 0
    tail: tuple = (-9, 0)  # sideways and upward travel of the tip
    tuck: float = 0  # pulls the tail in under the rump
    # Right front, left front, right rear, left rear: (step, lift, heel up).
    feet: tuple = (STAND,) * 4
    eyes: str = "open"
    jaw: float = 0
    ticks: tuple = ()  # (side, frame)
    tear: int = -1


def _mirror(p):
    pitch, turn, tilt = p.head
    rf, lf, rr, lr = p.feet
    return replace(p, head=(pitch, -turn, -tilt), sway=-p.sway, tail=(-p.tail[0], p.tail[1]), feet=(lf, rf, lr, rr))


CONTACT = Pose(head=(3, -3, 1), lift=-1.2, body=-0.8, sway=-0.7, tail=(-8, 1),
               feet=((-4, 0, 0), (5, 0, -40), (4.5, 0, 0), (-5.5, 0, 14)))
PASSING = Pose(head=(-1, -1, -1), lift=0.6, body=0.6, sway=0.8, tail=(-2, 0),
               feet=((1, 3.6, 14), (1, 0, 0), (1, 0, 0), (-4.5, 1.4, 56)))
FLINCH = Pose(head=(-12, 0, 0), reach=-2, lift=1, jaw=33, eyes="shut", tail=(-4, 0), tuck=0.3, ticks=("front", 0))
RECOIL = replace(FLINCH, head=(-25, 0, 0), reach=-3.5, lift=-1.5, body=-1.6, jaw=44, tail=(0, 0), tuck=1,
                 feet=((-0.5, 0, 0), (0.5, 0, 0), (1, 0, 0), (1, 0, 0)), ticks=("front", 1))
SETTLE = replace(FLINCH, head=(-9, 0, 0), reach=-1.4, lift=0.6, jaw=30, tail=(-6, 0), tuck=0.1, ticks=("front", 2))

POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(head=(1.6, 0, 0), lift=-0.4, swell=0.6, tail=(-9, 0.4), eyes="shut"),
    "walk_0": CONTACT,
    "walk_1": PASSING,
    "walk_2": _mirror(CONTACT),
    "walk_3": _mirror(PASSING),
    "hurt_0": FLINCH,
    "hurt_1": RECOIL,
    "hurt_2": SETTLE,
    "hurt_front_0": replace(FLINCH, head=(-15, 4, 3), sway=-0.8, jaw=9, ticks=("right", 0)),
    "hurt_front_1": replace(RECOIL, head=(-13, -5, -4), jaw=11, sway=0.5, ticks=("right", 1),
                            feet=(STAND, (-3, 2.6, 8), (1, 0, 0), (1, 0, 0))),
    "hurt_front_2": replace(SETTLE, head=(-7, 1, 1), jaw=6, ticks=("right", 2)),
    "hurt_back_0": replace(FLINCH, ticks=("left", 0)),
    "hurt_back_1": replace(RECOIL, ticks=("left", 1)),
    "hurt_back_2": replace(SETTLE, ticks=("left", 2)),
    "cry_0": replace(FLINCH, tear=0),
    "cry_1": replace(RECOIL, tear=1),
    "cry_2": replace(SETTLE, tear=2),
    "cry_3": Pose(head=(4, 0, 0), lift=-0.8, eyes="shut", tail=(-7, 0), tear=3),
    # Seen from the side and behind: gather low, throw the head up, leap, land.
    "charge_0": Pose(head=(27, 0, 0), reach=-1, lift=-2, body=-1.4, tail=(0, 1.5),
                     feet=((-1, 0, 0), (2, 0, 0), (-3, 1, 30), (-5, 1.4, 34))),
    "charge_1": Pose(head=(1, 0, 0), reach=1, lift=0.8, tail=(-9, 2),
                     feet=((5, 4.5, 6), (-3, 0, 0), (-2, 0, 0), (4, 0, 0))),
    "charge_2": Pose(head=(-13, 0, 0), reach=0.6, lift=3, body=1.6, eyes="shut", tail=(6, 1),
                     feet=((4, 5.4, 10), (1, 4, 16), (-2, 1.4, 56), (-2, 1.4, 56))),
    "charge_3": Pose(head=(5, 0, 0), reach=1, lift=-0.6, body=-0.8, tail=(-9, 3),
                     feet=((2, 0, 0), (5, 0, -8), (1, 0, 0), (-4, 0, 0))),
    # Seen from the front she lowers her horns a beat later and lands on her heels.
    "charge_front_0": Pose(head=(14, 0, 0), lift=-3, body=0.8, eyes="narrow", tail=(8, 3)),
    "charge_front_1": Pose(head=(23, 0, 0), reach=0.5, lift=-6.4, body=2.4, eyes="shut", tail=(4, 1),
                           feet=((-2.5, 0, 0), (-2.5, 0, 0), (2, 0, 0), (2, 0, 0))),
    "charge_front_2": Pose(head=(16, 0, 0), reach=1.5, lift=-1.6, body=2.8, eyes="narrow", tail=(4, 2),
                           feet=((1, 6.5, 14), (1, 6.5, 14), (-3, 2.4, 50), (-3, 2.4, 50))),
    "charge_front_3": Pose(head=(12, 0, 0), reach=1, lift=-2.4, body=0.6, eyes="narrow", tail=(8, 3),
                           feet=((4, 0, -40), (4, 0, -40), STAND, STAND)),
}

ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    4: ("cry_0", "cry_1", "cry_2", "cry_3"),
}
WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
HURT = ("hurt_0", "hurt_1", "hurt_2", "idle_0")
CHARGE = ("charge_0", "charge_1", "charge_2", "charge_3")
DIRECTIONS = {
    # The rear view is drawn half a stride away from the other three.
    1: (WALK, WALK[2:] + WALK[:2], WALK, WALK),
    2: (("hurt_front_0", "hurt_front_1", "hurt_front_2", "idle_0"),
        ("hurt_back_0", "hurt_back_1", "hurt_back_2", "idle_0"), HURT, HURT),
    6: (("charge_front_0", "charge_front_1", "charge_front_2", "charge_front_3"), CHARGE, CHARGE, CHARGE),
}

HIDE = ramp("HAT_SH", "OCHRE_MID", "TAN_MID", "HAT_DEEP")
RUMP = ramp("OCHRE_MID", "TAN_MID", "HAT_DEEP", "OCHRE_SH")
RIDGE = ramp("HAT_SH", "HAT_SH", "OCHRE_MID", "HAT_DEEP")
CLAW = ramp("WHITE_HI", "NG_1", "BOAR_GREY", "NG_4")
BAND = ramp("FIRE_MID", "GI_ORG_MID", "GINGER_MID", "AMBER_SH")
BEAK = ramp("SKIN_W_HI", "SKIN_W_HI", "SKIN_W_MID", "HAT_SH")
LINE = P["CHESTNUT_SH"]
SOCKET = P["OCHRE_SH"]


def _tone(d, material, t=(0.62, 0.04, -0.52)):
    # A centred key light: the kit's leans left and would split the broad skull.
    return shade(d, material, t=t, light=(0, -0.3, 0.95), curv_k=0.5)


def _put(col, d, material):
    color = _tone(d, material) if isinstance(material, tuple) else material
    np.copyto(col, color, where=d <= 0, casting="unsafe")


class Hide(Volume):
    paint = staticmethod(_put)


def _body(model, p):
    # A head thrown back pushes the trunk along instead of sinking into it.
    c = (p.sway*0.6, 5+0.8*max(0, -p.reach), 23.5+p.body)
    col, x, y, z = model.region((0, 12, 24), (24, 26, 24))
    y = y-c[1]+5
    k = p.swell
    trunk = sd_ellipsoid(x, y, z, c[0], 5, c[2], 17.2+k, 19.5, 17.4+k)
    chest = sd_ellipsoid(x, y, z, c[0], -5, 21.5+p.body, 14.5, 10, 12)
    rump = sd_capsule(x, y, z, c[0], 12, 26+p.body, c[0], 21, 17+p.body, 13.8, 7.5)
    d = smin(smin(trunk, chest, 3), rump, 4)
    color = _tone(d, RUMP)
    a = np.abs(x-c[0])
    # Pale flanks either side of the darker spine, as drawn from behind.
    flank = np.hypot((a-9)/4.6, (z-31-p.body+0.35*(y-12))/11.5)
    back = y > 1
    color = np.where(back & (color != LINE), P["HAT_DEEP"], color)
    color = np.where(back & (flank < 1), P["OCHRE_MID"], color)
    color = np.where(back & (np.hypot((a-9.4)/2.7, (z-33-p.body+0.35*(y-12))/7) < 1), P["HAT_SH"], color)
    color = np.where(z < 11+p.body, P["OCHRE_SH"], color)
    _put(col, d, color)


def _tail(model, p):
    side, up = p.tail
    k = 1-p.tuck
    pts = [(p.sway*0.6, 15, 24+p.body, 10.5), (side*0.12, 21.5, 16.5+up*0.2, 6.9),
           (side*0.42, 25+k, 10.5+up*0.5, 4.5), (side*0.78, 22.5+6.7*k, 5.8+up*0.8, 2.6),
           (side, 22.5+9.7*k, 3+up, 1.25)]
    for a, b in zip(pts, pts[1:], strict=False):
        model.bar(a[:3], b[:3], a[3], RUMP, b[3])
    return pts


def _plates(model, tail):
    """A row of round plates down the spine, laid on whatever surface is there."""
    solid = model.col[:, :, model.col.shape[2]//2] > 0
    reach = np.arange(10, 34, 0.25)
    for i, bearing in enumerate((104, 86, 68, 51, 36, 22)):
        dy, dz = np.cos(np.radians(bearing)), np.sin(np.radians(bearing))
        y, z = 9+dy*reach, 17+dz*reach
        n = np.argmin(solid[(2*z).astype(int), (2*y).astype(int)+model.col.shape[1]//2])
        size = 3.1-0.14*i
        for r, sink, material in ((size+0.6, 1.6, SOCKET), (size, 1.1, RIDGE)):
            model.oval((0, y[n]-sink*dy, z[n]-sink*dz), (r, r, r), material)
    for (x, y, z, r) in tail[2:4]:
        model.oval((x, y+0.45*r, z+0.75*r), (1.8, 1.8, 1.4), RIDGE)


def _foot(model, foot, heel_up, front):
    """A flat-soled pad with three broad claws, tipped about its heel or its toes."""
    pivot = (0, -5 if heel_up > 0 else 4.5, 0)
    base = tuple(f+q for f, q in zip(foot, pivot, strict=True))
    col, x, y, z = model.region(foot, (11, 12, 12))
    u, v, h = _inv_transform(x, y, z, base, (heel_up, 0, 0), pivot)
    wide = 5.9 if front else 5.6
    pad = smin(sd_ellipsoid(u, v, h, 0, -0.3, 2.2, wide, 6, 4.2), sd_ellipsoid(u, v, h, 0, 0.6, 6, 4.9, 4.7, 4), 1.5)
    pad = np.maximum(pad, 0.05-h)
    color = _tone(pad, HIDE[:3]+(P["HAT_DEEP"],))
    _put(col, pad, np.where(h < 0.9, SOCKET, color))
    for toe in (-1, 0, 1):
        claw = sd_ellipsoid(u, v, h, 4.05*toe, -5.2+1.5*abs(toe), 2.5, 2.05, 2.7, 3)
        claw = np.maximum(claw, 0.05-h)
        _put(col, claw, CLAW)


def _legs(model, p):
    for i, (step, lift, heel_up) in enumerate(p.feet):
        front = i < 2
        side = 1 if i % 2 else -1
        x, y = (16.6*side, -10.5) if front else (18.4*side, 11.5)
        foot = (x, y-step, lift)
        # Tipping raises the ankle, so the shin has to follow it.
        lean = np.sin(np.radians(heel_up))
        ankle = (x, y-step-1.2*lean, 6.4+lift+(6*lean if heel_up > 0 else -3.5*lean))
        sway = p.sway*0.6
        if front:
            top = (13.2*side+sway, y+4, 16.8+p.body)
            knee = (x*0.97, y-0.55*step-(0.8+0.25*lift if heel_up >= 0 else -1), 12.4+0.5*lift+0.4*p.body)
            model.bar(top, knee, 6.3, HIDE, 5.3)
        else:
            top = (13*side+sway, y+0.5, 18.5+p.body)
            knee = (x*0.95, y-0.45*step-1.6, 12.2+0.4*lift+0.4*p.body)
            model.oval(top, (7.6, 10, 9.6), HIDE)
            model.bar(top, knee, 7.2, HIDE, 5.5)
        model.bar(knee, ankle, 5.2, HIDE, 4.7)
        _foot(model, foot, heel_up, front)


def _frill(col, u, v, h):
    """A funnel opening backward: a fan from the front, a sail from the side."""
    a = np.abs(u)
    up = h+2.5
    r = np.where(up > 0, ((a/22)**1.85+(np.abs(up)/22.4)**1.85)**(1/1.85), np.hypot(a/22, up/17))
    edge = 1+0.06*(np.abs(np.sin(np.arctan2(a, up)*6+np.pi/2))-0.6)
    # The flanks bend back more sharply than the crown, so they face the side.
    side = a*a/(a*a+up*up+1)
    k = 1.5+0.9*side
    sweep = 20+4*side
    depth = v-(-7+sweep*np.minimum(r, 1.1)**k)
    # Whatever of the back would come through the bowl stays behind it.
    np.copyto(col, 0, where=(depth < 0) & (up > 5) & (r < 1.05))
    slab = np.abs(depth)/np.hypot(1, sweep*k*np.minimum(r, 1)**(k-1)/21)-1.6
    plate = np.maximum(20*(r-edge), slab)
    lip = np.hypot(20*(r-edge+0.06), slab+1.6)-2.1
    plate = np.maximum(smin(plate, lip, 0.5), -9.6-0.12*a-h)
    front = depth < 0
    patch = (np.hypot((a-15.5)/4.4, (h-5)/7) < 1) | (np.hypot(a/6.5, (h-10)/6) < 1)
    color = np.where(front & ~patch, P["OCHRE_MID"], P["HAT_DEEP"])
    color = np.where(r > edge-0.13, P["HAT_SH"], color)
    # Outlined on the far side only, where the shield meets the back.
    color = np.where((r > edge-0.02) & (depth > 1), SOCKET, color)
    _put(col, plate, color)


def _horn(col, grid, v, h, base, tip, r):
    """Silver bulb, orange ring with a gold stud, then the spike."""
    b, t = np.array(base, float), np.array(tip, float)
    root, bulb, low, high = (tuple(b+(t-b)*k) for k in (0.02, 0.27, 0.49, 0.6))
    _put(col, sd_ellipsoid(grid, v, h, *root, r+0.5, r+0.5, 1.6), SOCKET)
    _put(col, sd_ellipsoid(grid, v, h, *bulb, r+0.15, r+0.15, r+0.9), CLAW)
    _put(col, sd_capsule(grid, v, h, *high, *tip, 0.6*r, 0.4), CLAW)
    _put(col, np.maximum(sd_capsule(grid, v, h, *low, *high, 0.76*r), np.abs(h-(low[2]+high[2])/2)-1.4), BAND)
    stud = ((low[0]+high[0])/2, low[1]-0.76*r, (low[2]+high[2])/2)
    _put(col, sd_ellipsoid(grid, v, h, *stud, 0.9, 0.8, 0.9), P["FIRE_HI"])


def _jaw(col, u, v, h, angle):
    # Hinge the jaw below the cheek.
    u, v, h = _inv_transform(u, v, h, (0, -10, -11), (angle, 0, 0), (0, -10, -11))
    jaw = sd_capsule(u, v, h, 0, -7, -12.6, 0, -18.8, -13, 7.4, 3.8)
    _put(col, jaw, RUMP)
    if angle:
        top = -8.4
        mouth = sd_ellipsoid(u, v, h, 0, -15.4, top-0.6, 3.7, 8, 2.8)
        _put(col, mouth, np.where(h > top, P["BANDANA_SH"], P["BANDANA_DEEP"]))


def _eye(col, face, a, v, h, eyes):
    """One drawing on the skull that bends around its front corner."""
    near = (face <= 0) & (face > -2.6) & (v < -8)
    along = 0.62*(a-7.4)+0.78*(v+13.6)
    # Seen from above, a level eye has to fall away as it wraps to the temple.
    line = h+2.9+0.08*along
    np.copyto(col, SOCKET, where=near & (np.hypot(along/4.6, line/3.1) < 1))
    brow = near & (np.abs(along+0.2) < 4.4) & (np.abs(line-1.95-0.24*along) < 0.6)
    if eyes == "shut":
        np.copyto(col, LINE, where=brow | near & (np.abs(along) < 2.6) & (np.abs(line+0.4) < 0.5))
        return
    top = 1.6 if eyes == "open" else 0.4
    ball = near & (np.abs(along) < 2.1) & (line < top) & (line > -1.1)
    np.copyto(col, P["FIRE_HI"], where=ball)
    np.copyto(col, P["WHITE_HI"], where=ball & (along < 0.9) & (line > top-1.1))
    np.copyto(col, P["HAIR_DEEP"], where=ball & (along < -0.7))
    np.copyto(col, LINE, where=brow)


def _head(model, p):
    center = (p.sway, -6-p.reach, 28+p.lift+p.body)
    col, x, y, z = model.region((0, -10, 32), (30, 34, 31))
    # Thrown up, the shield stops against the shoulders while the muzzle goes on.
    pitch, *turn = p.head
    u, v, h = _inv_transform(x, y, z, center, (max(pitch, 0.4*pitch), *turn), (0, 0, 0))
    _put(col, sd_capsule(u, v, h, 0, -4, -4, 0, 9, -5, 11, 13), RUMP)
    _frill(col, u, v, h)
    u, v, h = _inv_transform(x, y, z, center, p.head, (0, 0, 0))
    a = np.abs(u)
    _jaw(col, u, v, h, p.jaw)

    # Skull, cheek flanges and muzzle taper to the beak in one wedge.
    skull = sd_ellipsoid(u, v, h, 0, -5, -1.2, 13.6, 9.6, 9.6)
    brow = sd_ellipsoid(a, v, h, 9.4, -6.8, 3.4, 5.2, 5.4, 5.4)
    muzzle = sd_capsule(u, v, h, 0, -10, -4.8, 0, -18.6, -7, 8.8, 6.2)
    face = smin(smin(skull, muzzle, 2.4), brow, 1.2)
    cheek = sd_capsule(a, v, h, 18, 7.6, -7, 4.2, -17, -9.4, 1.3, 2.6)
    face = smin(face, cheek, 3)
    color = _tone(face, HIDE)
    crease = (cheek < 1.5) & (cheek > 0.75) & (h > -9.6)
    color = np.where(cheek < 0.75, _tone(cheek, RIDGE), color)
    color = np.where(crease, P["HAT_DEEP"], color)
    nostril = np.hypot((v+18.8)/1.5, (h+6.2+0.3*(v+18.8))/0.75) < 1
    color = np.where(nostril & (a > 2), LINE, color)
    _put(col, face, color)
    _eye(col, face, a, v, h, p.eyes)

    beak = smin(sd_ellipsoid(u, v, h, 0, -21.8, -7.8, 4.5, 3.7, 5),
                sd_capsule(u, v, h, 0, -22, -9.4, 0, -23, -13.6, 3.6, 1.7), 1)
    _put(col, beak, BEAK)
    for grid, base, tip, r in ((a, (10.2, -9.4, 2.2), (10.7, -10, 16), 3.4), (u, (0, -20.4, -4.4), (0, -22, 10), 3.4)):
        _horn(col, grid, v, h, base, tip, r)


TICKS = (
    # Across and up from the corner nearest the blow, in the picture's plane.
    (((-1.8, 5.6), (-1.8, 7.6)), ((-5.6, 3), (-6.8, 4.6)), ((-7.4, 0), (-5.2, 0))),
    (((-1.8, 5.6), (-1.8, 6.8)), ((-5.6, 3), (-6.4, 4.2)), ((-7.4, 0), (-6, 0))),
    (((-1.2, 6.8),)*2, ((-6.2, 4.8),)*2, ((-7.2, 0),)*2),
)


def _ticks(model, side, frame):
    for ends in TICKS[frame]:
        spots = []
        for across, up in ends:
            spots.append({"right": (across-16.5, -6, up+48), "left": (16.5-across, -4, up+48),
                          "front": (0, across-22.5, up+47)}[side])
        model.bar(*spots, 0.7, P["WHITE_HI"])


def _tear(model, frame):
    """The drop runs out over the cheek so both profiles see it whole."""
    for side in (-1, 1):
        if frame == 3:
            x = 24.4*side
            model.bar((x, -7, 9), (x, -7, 15), 0.95, P["GEM_BLUE"], 0.6)
            model.oval((x, -7, 9.2), (1.2, 2, 0.9), P["BANDANA_B_MID"])
            for y, z in ((-3, 10), (-1, 12.5), (-3.2, 14.6), (-11, 10), (-13, 12.5), (-11, 14.6)):
                model.oval((x, y, z), (0.7, 0.7, 0.7), P["PLASMA_MID"])
            continue
        x, z, tall = ((18.4, 23, 9), (21.6, 15, 12), (24.4, 9.6, 11))[frame]
        x *= side
        for r, dx, material in ((2.5, 0, P["GEM_BLUE"]), (1.75, 0.95, P["BANDANA_B_MID"]), (1.05, 1.75, P["PLASMA_MID"])):
            model.bar((x+dx*side, -7, z+2.5), (x+dx*side*0.3, -7, z+2.5+tall*(r/2.5)), r, material, 0.5)


def build(_char_name, pose_name):
    model = Hide(DIMS[::-1])
    p = POSES[pose_name]
    _body(model, p)
    tail = _tail(model, p)
    _plates(model, tail)
    _legs(model, p)
    _head(model, p)
    if p.ticks:
        _ticks(model, *p.ticks)
    if p.tear >= 0:
        _tear(model, p.tear)
    return clean_isolated(model.col)
