"""Semi-perfect Cell (29) and his inflated form (27), in field pixels, facing -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.spots import spots
from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box, smin


SHELL = RAMPS["cell"]
LIME = ramp("CG_SPEC", "CG_HI", "A16_SH", "A16_DEEP")
PLATE = ramp("NG_5", "NAVY_SH", "NAVY_DEEP", "HAIR_DEEP")
ORANGE = ramp("BOOT_HI", "BOOT_MID", "BOOT_SH", "BOOT_SOLE")
STINGER = ramp("WHITE_HI", "EYE_WHITE_S", "BOAR_KHAKI", "BOAR_DUN")
BLUE = RAMPS["cblue"]
INK = P["HAIR_DEEP"]


@dataclass(frozen=True)
class Pose:
    hip: tuple = (0, 0, 17)
    turn: tuple = (0, 0, 0)
    look: tuple = (-9, 0, 0)
    right: tuple = ((-8, -1, 22), (-8, -2, 16))
    left: tuple = ((8, -1, 22), (8, -2, 16))
    legs: tuple = (None, None)
    width: float = 4
    stride: float = 0
    # The last four pixels of the path are the ivory barb.
    tail: tuple = ((-6, 8, 13), (-17, 7, 10), (-19, 4, 19), (-14, 3, 33))
    arc: tuple = ()
    expr: str = "glare"
    palm: int = 0
    mirror: bool = False
    form: int = 0
    swallow: int = 0
    inflate: int = 0


def _unit(v):
    return v / np.linalg.norm(v)


def _path(points):
    """Catmull-Rom interpolation through the bends, with one sample per half pixel."""
    pts = np.asarray(points, dtype=float)
    padded = [pts[0], *pts, pts[-1]]
    out = [pts[0]]
    for a, b, c, d in zip(padded, padded[1:], padded[2:], padded[3:]):
        n = max(2, round(np.linalg.norm(c - b)*2))
        for t in np.linspace(0, 1, n+1)[1:]:
            out.append(b + 0.5*t*((c-a) + t*((2*a-5*b+4*c-d) + t*(3*b-3*c+d-a))))
    return np.array(out)


def _shell(d, u, v, h, seed, material=SHELL):
    base = shade(d, material, t=(0.53, 0.06, -0.5))
    return np.where(spots(u, v, h, 2.45, 0.91, 0.62, seed), INK, base)


class Cell(Volume):
    def __init__(self, pose):
        super().__init__((140, 148, 144))
        self.p = pose

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z - 17), self.p.turn))

    def head(self):
        p = self.p
        center = self.body(0, -0.7, 39)
        if p.inflate:
            center = np.array((0, -3, 51.3 - p.inflate*0.8))
        col, x, y, z = self.region(center, (14, 15, 16))
        u, v, h = _inv_transform(x, y, z, center, p.look, (0, 0, 0))
        a = np.abs(u)
        skull = sd_ellipsoid(u, v, h, 0, 0.1, 1.8, 6.05, 5.85, 5.96)
        jaw = sd_round_box(u, v, h, 0, -2.35, -2.6, 4.65, 4.17, 3.42, 2.45)
        shell = smin(skull, jaw, 0.72)
        # High crown split into two spotted blades over a heart-shaped blue dome.
        crest = sd_capsule(a, v, h, 3.5, 0.45, 3.2, 6.12, 1.6, 11.9, 2.76, 0.62)
        shell = smin(shell, crest, 0.7)
        green = _shell(shell, u, v, h, 12, RAMPS["pcell"] if p.form >= 2 else SHELL)
        cheek = (h < 0.55) & (v < 0) & (a > 2.55 + 0.42*h)
        green = np.where(cheek, shade(shell, ORANGE), green)
        self.paint(col, shell, green)
        dome = sd_ellipsoid(u, v, h, 0, 0.05, 3.15, 4.2, 6.35, 4.5)
        dome = np.maximum(dome, a - 3.03 - 0.48*(h - 3.5))
        dome = np.maximum(dome, 1.88 + a*0.58 - h)
        lens = np.where(h > 5.2, P["CB_HI"], np.where(h > 3.5, P["CB_MID"], P["CB_SH"]))
        self.paint(col, dome, PLATE if p.form == 3 else lens)
        brow = sd_capsule(a, v, h, 0, -6.31, 0.59, 5.36, -3.1, 2.82, 0.96, 1.52)
        self.paint(col, brow, _shell(brow, u, v, h, 2))
        # The dark socket and orange jaw curl around the temples.
        eye = sd_round_box(u, v, h, 0, -5.31, -1.02, 3.62, 1.95, 1.6, 1.02)
        line = h + 1.21 - 0.34*a
        white = (a > 1.13) & (a < 3.36) & (line > -1.09) & (line < 0.85)
        pupil = (a > 1.01) & (a < 2.14)
        eyes = np.where(white & ~pupil, P["EYE_WHITE"], INK)
        if p.expr in ("ko", "hurt", "bow"):
            eyes = np.where((line < -0.42) & (line > -1.1), INK, P["CG_SH"])
        self.paint(col, eye, eyes)
        lip = sd_round_box(u, v, h, 0, -6.18, -3.52, 2.5, 1.56, 1.31, 0.92)
        if p.expr == "shout":
            lip = sd_round_box(u, v, h, 0, -6.23, -3.64, 3.22, 1.67, 2.43, 1.17)
        mouth = np.where((h > -3.73) & (h < -3.15), P["PINK_HI"], P["GINGER_SH"])
        if p.expr == "shout":
            mouth = np.where(h > -2.82, P["EYE_WHITE"], np.where(h < -4.85, P["PINK_MID"], INK))
        self.paint(col, lip, np.where((v < -6.4) & (a < 2.17), mouth, shade(lip, ORANGE)))
        if p.form >= 2:
            face = sd_round_box(u, v, h, 0, -5.31, -2.72, 4.65, 2.45, 3.03, 1.56)
            face = np.maximum(face, a - 3.73 - 0.26*(h + 3.41))
            skin = np.where(a > 3.24, P["CP_SH"], P["WHITE_MID"])
            skin = np.where((h < -3.72) & (a < 1.13) & (v < -7.3), P["CP_DEEP"], skin)
            mask = (h > -2.73) & (a < 3.55)
            self.paint(col, face, np.where(mask, eyes, skin))

    def torso(self):
        at = self.body
        center = at(0, 0, 25.5)
        col, x, y, z = self.region(center, (13, 12, 15))
        u, v, h = _inv_transform(x, y, z, center, self.p.turn, (0, 0, 25.5))
        chest = sd_ellipsoid(u, v, h, 0, 0, 28.45, 7.65, 4.8, 5.25)
        waist = sd_ellipsoid(u, v, h, 0, 0.17, 22, 4.92, 3.6, 6.2)
        belly = smin(waist, chest, 1.25)
        green = _shell(belly, u, v, h, 3)
        ribs = np.where((h % 2.0) < 0.51, P["BOOT_SH"], shade(belly, ORANGE))
        green = np.where((h < 28) & (v < -1.4) & (np.abs(u) < 3.3 + (h-21)*0.3), ribs, green)
        self.paint(col, belly, green)
        self.oval(at(0, 0, 17.35), (4.55, 3.61, 3.48), SHELL)
        self.bar(at(0, 0, 19.8), at(0, 0, 20.25), 3.5, BLUE)
        self.oval(at(0, -3.31, 17.68), (2.43, 1.36, 2.37), ORANGE)
        self.bar(at(0, -0.35, 29), at(0, -0.5, 35.1), 2.81, SHELL, 2.56)
        self.oval(at(0, -4.23, 27.1), (2.41, 1.32, 1.31), BLUE)
        self.oval(at(0, -5.38, 27.6), (0.92, 0.42, 0.52), P["CB_HI"])
        self.oval(at(0, 3.43, 27.6), (5.31, 2.42, 4.97), SHELL)
        for side in (-1, 1):
            self.oval(at(side*4.25, -2.65, 28.3), (2.44, 1.89, 2.21), SHELL)
            self.oval(at(side*6.65, -0.12, 30.15), (3.13, 3.37, 2.78), BLUE)
            cap = at(side*6.64, -0.02, 31.12)
            c, x, y, z = self.region(cap, (4.3, 4.3, 4.3))
            a, b, t = _inv_transform(x, y, z, cap, self.p.turn, (0, 0, 0))
            d = sd_ellipsoid(a, b, t, 0, 0, 0, 3.61, 3.76, 3.08)
            self.paint(c, d, _shell(d, a, b, t, 41))

    def arm(self, side, joints):
        e, hand = map(np.array, joints)
        shoulder = self.body(6.8*side, 0, 29.6)
        if self.p.form >= 2:
            self.bar(shoulder, e, 2.81, RAMPS["pcell"], 2.09)
            self.bar(e, hand, 2.41, RAMPS["pcell"], 1.67)
            self.oval(hand, (2.12, 1.91, 2.04), RAMPS["fwhite"])
            return
        self.bar(shoulder, e, 2.57, LIME, 2.07)
        self.oval(e, (2.22, 2.2, 2.29), BLUE)
        along = _unit(hand - e)
        self.bar(e+0.38*along, hand-1.6*along, 2.41, PLATE, 1.86)
        self.bar(hand-2.19*along, hand-1.55*along, 1.85, PLATE)
        self.oval(hand, (2.0, 1.87, 2.06), LIME)
        if self.p.palm in (side, 2):
            for i in (-1, 0, 1):
                self.bar(hand + (i*1.1, 0, 0.67), hand + (i*1.93, -0.54, 3.67 - abs(i)*0.7),
                         0.72, LIME, 0.54)
            self.bar(hand, hand + (-side*2.39, -0.96, -0.83), 0.87, LIME, 0.68)
        else:
            for i in (-1, 0, 1):
                self.oval(hand + (i*1.04, -1.09, -0.45), (0.81, 0.92, 1.02), LIME)

    def leg(self, side, targets):
        p = self.p
        hip = self.body(2.84*side, 0, 17)
        if targets is None:
            y = side*p.stride
            ankle = np.array((side*p.width, y, 2.1))
            knee = np.array((side*(p.width*0.71 + (17-p.hip[2])*0.82), y*0.51 - 1.32 - (17-p.hip[2]),
                             p.hip[2]*0.55 + 0.34))
            toes = (side*0.62, -1, 0)
        else:
            knee, ankle, toes = map(np.array, targets)
        self.bar(hip, knee, 2.75, LIME, 1.96)
        self.oval(knee, (2.24, 2.17, 2.06), SHELL)
        self.bar(knee, ankle, 1.91, PLATE, 1.67)
        self.bar(knee, knee+0.2*(ankle-knee), 2.06, BLUE, 2.12)
        aim = _unit(np.asarray(toes))
        heel = ankle + ((0, 0, -1.1) if targets is None else 0.55*aim)
        self.oval(heel, (2.09, 2.4, 1.26), ORANGE)
        self.bar(heel, heel + 4.3*aim, 1.43, ORANGE, 0.62)
        self.bar(heel+0.74*aim, heel+3.09*aim, 1.61, PLATE, 0.9)

    def tail(self):
        pts = _path((self.body(0, 2.8, 25), *self.p.tail))
        distance = np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))
        length = distance[-1]
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        c, x, y, z = self.region((lo+hi)/2, (hi-lo)/2 + 3.5)
        d = np.full(c.shape, 4, dtype=np.float32)
        along = np.zeros_like(d)
        for a, b, dist in zip(pts, pts[1:], distance):
            radius = 1.23 + 2.1*(1-dist/length)**3
            if dist > length-5 and not self.p.swallow:
                radius = 0.29 + 1.29*(length-dist)/5
            bounds = [np.flatnonzero(abs(axis.ravel()-pos) < radius+2) for axis, pos in zip((z, y, x), b[::-1])]
            box = tuple(slice(idx[0], idx[-1]+1) for idx in bounds)
            delta = np.sqrt((x[:, :, box[2]]-b[0])**2 + (y[:, box[1], :]-b[1])**2 + (z[box[0]]-b[2])**2)
            new = delta - radius
            along[box][new < d[box]] = dist
            np.minimum(d[box], new, out=d[box])
        color = np.where(along % 2.65 < 0.55, P["BOOT_SH"], shade(d, ORANGE))
        if not self.p.swallow:
            color = np.where(along > length-5, shade(d, STINGER), color)
        self.paint(c, d, color)

    def transform(self):
        # Animation 9 changes over four drawings. The orange plates and
        # blue dome give way to a dark breastplate and a dark crown.
        p = self.p
        if p.form == 1:
            for old, new in (("CB_HI", "PLASMA_HI"), ("CG_HI", "PC_HI"), ("CG_MID", "CG_HI")):
                self.col[self.col == P[old]] = P[new]
        if p.form >= 2:
            for old, new in (("CG_SPEC", "PC_HI"), ("CG_HI", "PC_MID"), ("CG_MID", "PC_MID"),
                             ("CG_SH", "A16_SH"), ("CG_DEEP", "A16_DEEP"), ("BOOT_MID", "GOLD_SH"),
                             ("BOOT_HI", "GOLD_HI"), ("BOOT_SH", "TAN_SH")):
                self.col[self.col == P[old]] = P[new]
            self.oval(self.body(0, -2.5, 29), (6.36, 3.68, 4.2), PLATE)
            self.oval(self.body(0, -5.74, 27.1), (2.53, 0.93, 1.77), RAMPS["fviolet"])
            for side in (-1, 1):
                self.oval(self.body(side*6.79, 0, 30.23), (3.4, 3.64, 3.05), PLATE)
                self.bar(self.body(side*2.7, 3, 29), self.body(side*5.5, 6, 11), 3.33, PLATE, 1.22)
            self.bar(self.body(0, 0, 19.8), self.body(0, 0, 20.25), 3.56, RAMPS["fviolet"])

    def absorb(self):
        # The victim is part of the animation 10 drawing. Her torso stays at the
        # same height while the funnel swallows the head and then the shoulders.
        n = self.p.swallow
        xyz = np.array((11, -11, 0))
        self.oval(xyz+(0, 0, 5), (4.8, 3.3, 5), RAMPS["jeans"])
        self.oval(xyz+(0, 0, 8), (6.2, 4.1, 5), RAMPS["grey"])
        self.oval(xyz+(0, 0, 14), (5.95, 4.81, 6), RAMPS["skin"])
        for side in (-1, 1):
            self.bar(xyz+(side*5, 0, 14), xyz+(side*4, -2, 8), 2.67, RAMPS["gold"], 1.76)
            self.bar(xyz+(side*2.7, -3, 18), xyz+(side*4, -3, 13), 1.78, RAMPS["gold"], 1.05)
            self.bar(xyz+(side*5, 0, 8), xyz+(side*3, -4, 7), 2.47, RAMPS["pale"], 1.97)
            self.oval(xyz+(side*1.94, -4.43, 13.77), (1.14, 0.62, 1.33), P["EYE_WHITE"])
            self.oval(xyz+(side*1.61, -4.85, 13.73), (0.63, 0.43, 1.05), INK)
        self.oval(xyz+(0, 0, 17.73), (6.23, 5.2, 3.8), RAMPS["gold"])
        self.oval(xyz+(0, -4.72, 10.77), (1.17, 0.48, 0.9), P["SHOUT_IN"])
        if n == 1:
            self.bar(xyz+(0, 0, 25), xyz+(0, 0, 20), 1.57, STINGER, 0.49)
            return
        bottom = (0, 0, 15, 8, 0.5)[n]
        funnel = ramp("EYE_WHITE_S", "BOAR_KHAKI", "BOAR_DUN", "TAN_SH")
        self.bar(xyz+(0, 0, 24), xyz+(0, 0, 18), 1.4, funnel, 7.1)
        self.bar(xyz+(0, 0, 18), xyz+(0, 0, bottom+0.74), 7.16, funnel, 7.65)

    def bloat(self):
        # The belly swells one pixel outwards between drawings. Keep the
        # tips of the feet pressed down and the blue chest high above it.
        n = self.p.inflate
        col, x, y, z = self.region((0, 0, 19), (31, 29, 21))
        r = 27.1 + n
        rib = (z - 4.6) % 4.36
        groove = (rib < 0.91) | (np.abs(x) < 0.64)
        d = sd_ellipsoid(x, y, z, 0, 0, 19, r, r*0.91, 17.45)
        d = d + 0.51*groove
        color = np.where(groove, P["BOOT_SH"], shade(d, ORANGE, t=(0.45, -0.19, -0.69)))
        self.paint(col, d, color)
        self.oval((0, 0, 36), (14.2, 11.6, 6.28), PLATE)
        self.oval((0, -7, 37), (7.5, 5.2, 5.6), BLUE)
        self.oval((0, -3, 45), (5.8, 5.5, 4.7), SHELL)
        for side in (-1, 1):
            self.oval((side*14, 0, 1.35), (5.7, 7.7, 1.76), RAMPS["red"])
            self.bar((side*10, 4, 38), (side*21, 7, 29), 5.3, PLATE, 2.7)
            self.oval((side*9.38, -1.6, 42), (10.4, 6.82, 5.69), SHELL)
            self.oval((side*15.3, -1.7, 43), (5.37, 5.46, 5.2), SHELL)
            self.bar((side*16, -1, 42), (side*22, -2, 43), 3, SHELL, 2.3)
            self.bar((side*22, -2, 43), (side*26, -5, 47), 2.53, PLATE, 2.3)
            self.oval((side*(26+n), -5, 48-n), (3.3, 3.12, 3.4), SHELL)
        c, x, y, z = self.region((0, 0, 42), (22, 10, 7))
        mask = np.isin(c, SHELL) & spots(x, y, z, 3.28, 1.27, 0.71, 3)
        c[mask] = INK
        self.head()


    def sweep(self):
        if self.p.arc:
            pts = _path(self.p.arc)
            for i, (a, b) in enumerate(zip(pts, pts[1:])):
                t = i / len(pts)
                self.bar(a, b, 0.44 + 0.56*(4*t*(1-t))**2, P["WHITE_HI"])

    def draw(self):
        if self.p.inflate:
            self.bloat()
            return clean_isolated(self.col)
        if self.p.form < 2:
            self.tail()
        for side, leg, arm in zip((-1, 1), self.p.legs, (self.p.right, self.p.left), strict=True):
            self.leg(side, leg)
            self.arm(side, arm)
        self.torso()
        self.head()
        self.transform()
        if self.p.swallow:
            self.absorb()
        self.sweep()
        col = clean_isolated(self.col)
        return col[:, :, ::-1] if self.p.mirror else col


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(look=(-10, -5, 0), turn=(1, 3, 0),
                   right=((-8, -1.5, 22), (-8, -2.5, 16.4)), left=((8, -1.5, 22), (8, -3, 16.6)),
                   tail=((-6, 8, 13), (-17, 7, 10), (-19, 4, 19), (-17, 2, 33))),
}


def _series(name, rows, mirror=False):
    keys = tuple(f"{name}_{i}" for i in range(len(rows)))
    for key, pose in zip(keys, rows, strict=True):
        POSES[key] = replace(pose, mirror=pose.mirror != mirror)
    return keys


def _walk(passing, side):
    if passing:
        step = ((3.5, -4.4, 11), (4, 3.9, 6), (0.25, 0.6, -0.75))
        pose = Pose(hip=(-1, 0, 16.7), turn=(6, -7, 1), width=3, legs=(None, step),
                    right=((-7, -4, 22), (-6.5, -8, 19)), left=((8, 4, 22), (7.5, 2, 16)))
    else:
        pose = Pose(hip=(0, 0, 14), turn=(6, -24, -4), width=3, stride=9.6,
                    right=((-7, 6, 22), (-7, 3, 16)), left=((6, -9, 22), (6, -12, 26)))
    # Counterbalance the advancing foot, with a delayed flick at the tip.
    tail = ((-3, 8, 16), (-10, 15, 11), (-12, 19, 18), (-6, 24, 23)) if passing else (
        (-4, 9, 14), (-13, 14, 11), (-17, 18, 19), (-21, 21, 26))
    if side == 1 and not passing:
        tail = ((-3, 9, 14), (-10, 14, 11), (-14, 20, 19), (-15, 26, 13))
    return replace(pose, tail=tail, mirror=side < 0)


_RECOIL = Pose(hip=(0, 0, 15), turn=(-7, -9, 1), look=(-13, -9, -1), width=7, stride=6,
               right=((-8, -3, 22), (-3, -6.5, 25)), left=((7, -3, 21), (3, -6, 25)), expr="hurt",
               tail=((-4, 9, 15), (-14, 14, 16), (-18, 14, 26), (-23, 18, 32)))
_BLOCK = replace(_RECOIL, turn=(-12, 0, 0), look=(-18, 0, 0),
                 right=((-8, -5, 26), (-2.5, -9, 32)), left=((7, -5, 26), (3, -9, 32)),
                 tail=((0, 8, 17), (-2, 13, 29), (1, 14, 51), (-12, 13, 58)))
_KNEEL = Pose(hip=(0, 0, 9.5), turn=(8, 0, 0), look=(12, 0, 0), expr="ko",
              legs=(((-3, -6, 2.2), (-4, 7, 2.6), (0, 1, -0.1)), ((3, -5, 2.2), (4, 9, 2.7), (0, 1, -0.2))),
              right=((-8, -4, 14), (-7, -6, 8)), left=((8, -4, 14), (7, -6, 8)),
              tail=((0, 9, 18), (1, 15, 23), (2, 21, 33), (3, 29, 39)))
_FALL = replace(_KNEEL, hip=(0, 3, 6), turn=(47, 0, 0), look=(14, 0, 0),
                right=((-8, -5, 10), (-7, -10, 4)), left=((8, -8, 9), (7, -14, 3)),
                tail=((0, 9, 12), (1, 19, 12), (2, 23, 23), (3, 29, 31)))
_FLAT = Pose(hip=(0, 8, 4.5), turn=(88, 0, 0), look=(82, 0, 0), expr="ko",
             right=((-8, -6, 2.4), (-7, -13, 2.1)), left=((8, -8, 2.4), (7, -15, 2.1)),
             legs=(((-4, 15, 2.2), (-4, 23, 2.4), (0, 1, 0)), ((4, 15, 2.2), (4, 23, 2.4), (0, 1, 0))),
             tail=((0, 7, 8), (1, 20, 7), (1, 30, 11), (2, 28, 22), (2, 17, 23)))


def _fly(wave, beat):
    h = 13 + beat
    arms = tuple(((side*9, -6, h), (side*9, 0, h+2+side*beat)) for side in (-1, 1))
    legs = tuple(((side*3, 8, h+side*beat), (side*4, 16, h+side*beat), (side*0.1, 1, -0.6))
                 for side in (-1, 1))
    return Pose(hip=(0, 1, h), turn=(83, 0, 0), look=(11, 0, 0), right=arms[0], left=arms[1],
                legs=legs, tail=wave)


_WAVES = (
    ((0, 1, 19), (1, 11, 20), (3, 16, 34), (4, 24, 42)),
    ((0, 1, 19), (1, 16, 20), (0, 25, 24), (-2, 24, 32), (-3, 14, 35)),
    ((0, 1, 19), (0, 17, 19), (-2, 26, 22), (-4, 25, 32)),
    ((0, 1, 19), (0, 13, 20), (-3, 23, 28), (-4, 31, 26), (-1, 35, 18)),
)


_IDLE = ("idle_0", "idle_1")
_FLY = _series("fly", tuple(_fly(wave, beat) for wave, beat in zip(_WAVES, (0, 0.8, 0, -0.8), strict=True)))
_HURT = _series("hurt", (_RECOIL, _BLOCK))
_WALK = _series("walk", tuple(_walk(passing, side) for side in (1, -1) for passing in (False, True)))
ANIMATIONS = {
    1: _WALK,
    3: _series("ko", (_KNEEL, _FALL, _FLAT, replace(_FLAT, tail=((0, 6, 8), (1, 20, 6), (1, 28, 6), (1, 36, 2))))),
}
DIRECTIONS = {
    0: (_IDLE, (_IDLE[0],)*2, _IDLE, _IDLE),
    2: tuple(_HURT + (_HURT[0], _IDLE[0]) for _ in range(4)),
    12: (_FLY[:3]+(_FLY[1],), _FLY, _FLY, _FLY),
}

_READY = Pose(turn=(2, -33, -3), width=7, stride=-5, right=((-11, 5, 28), (-14, 1, 30)),
              left=((7, -5, 23), (5, -7, 19)), tail=((4, 8, 15), (13, 9, 14), (20, 7, 23), (25, 4, 18)))
_DOWN = replace(_READY, hip=(2, 0, 12), turn=(10, 4, -4), width=11, stride=-5,
                right=((-5, -4, 16), (-5, -7, 9)), left=((10, 1, 20), (12, -3, 18)),
                tail=((-6, 8, 13), (-17, 9, 13), (-19, 8, 24), (-13, 5, 34)))
_CROSS = replace(_DOWN, turn=(14, 42, -4), right=((2, -7, 16), (7, -10, 10)),
                 left=((9, 2, 20), (13, -2, 21)), tail=((-7, 9, 11), (-20, 8, 9), (-22, 6, 16), (-23, 3, 27)))
_HIGH = replace(_READY, hip=(0, 1, 15), turn=(2, 14, -3), right=((-8, -3, 36), (-7, -6, 45)),
                left=((8, -4, 21), (8, -6, 15)), tail=((3, 8, 18), (8, 14, 8), (3, 18, 4), (-9, 17, 2)))
_HIGH_END = replace(_HIGH, turn=(0, 34, 3), right=((-3, -6, 35), (4, -8, 44)),
                    tail=((-6, 8, 22), (-16, 10, 23), (-23, 10, 15), (-19, 11, 6)))
_JAB = replace(_READY, turn=(5, 30, 0), width=4, stride=9, right=((-6, -9, 26), (-5, -17, 26)),
               left=((9, 4, 22), (9, 3, 17)), tail=((0, 9, 15), (3, 15, 11), (4, 20, 20), (3, 24, 28)))
_LUNGE = replace(_JAB, hip=(0, 0, 16), width=3, stride=0, turn=(7, 26, -1),
                 legs=(None, ((3, -5, 11), (3, 3, 9), (0, 1, -0.5))),
                 right=((-5, -11, 28), (-4, -19, 28)),
                 tail=((0, 7, 15), (-3, 15, 11), (-5, 22, 19), (-6, 28, 22)))
_GUARD = replace(_READY, turn=(0, -28, 0), width=6, stride=-8, right=((-9, 6, 26), (-11, 3, 32)),
                 left=((5, -5, 22), (6, -9, 24)), tail=((2, 9, 14), (8, 15, 12), (9, 18, 25), (7, 24, 32)))
_PUNCH = (
    _READY,
    replace(_DOWN, arc=((-18, -3, 32), (-21, -9, 26), (-18, -13, 15), (-10, -14, 6))),
    replace(_CROSS, arc=((-19, -8, 13), (-11, -14, 5), (1, -16, 4), (13, -10, 9))),
    replace(_CROSS, turn=(7, 49, 0), right=((4, -8, 16), (10, -9, 12)),
            arc=((10, -13, 5), (13, -13, 7), (15, -12, 9))),
)
_OVERHEAD = (
    replace(_GUARD, width=8, stride=2, turn=(0, -6, 0), right=((-11, 0, 25), (-14, -3, 29)),
            left=((11, -1, 24), (14, -4, 27)), tail=((0, 8, 15), (-1, 13, 9), (-11, 14, 11), (-14, 11, 19))),
    replace(_HIGH, arc=((-18, -4, 22), (-18, -6, 35), (-16, -9, 47), (-9, -9, 53))),
    replace(_HIGH_END, arc=((-16, -6, 41), (-9, -9, 53), (2, -10, 56), (13, -8, 46))),
    replace(_HIGH_END, turn=(4, 56, 1), right=((4, -8, 32), (11, -8, 29)),
            arc=((13, -8, 48), (15, -6, 44), (16, -5, 41)),
            tail=((-6, 8, 18), (-11, 13, 19), (-17, 12, 38), (-25, 9, 30))),
)


def _swipe(rising):
    z = 29 if rising else 24
    return (
        replace(_GUARD, right=((-8, 5, z), (-10, 4, z+6)), left=((5, -4, 22), (4, -10, 25))),
        replace(_LUNGE, arc=((-8, 5, z), (-12, -6, z), (-9, -17, z), (-5, -21, z))),
        replace(_JAB, turn=(9, 42, 0), right=((-4, -8, 25), (2, -16, z)),
                arc=((-9, -7, z), (-11, -18, z), (0, -23, z), (13, -13, z))),
        replace(_JAB, turn=(8, 55, 0), right=((2, -8, 23), (6, -10, z)),
                arc=((8, -16, z), (11, -13, z), (13, -10, z)),
                tail=((3, 9, 19), (7, 15, 10), (6, 18, 17), (8, 10, 27))),
    )


_LIFT = replace(_GUARD, hip=(-2, 0, 16), width=4, stride=0, turn=(-6, -20, 2),
                legs=(None, ((7, -7, 15), (7, -1, 9), (0.25, 0.6, -1))))
_STEP = replace(_LIFT, hip=(-1, 0, 16), turn=(-7, -34, -6), right=((-10, 3, 23), (-9, 1, 17)),
                left=((7, -5, 26), (3, -9, 28)))
_KICK = (
    _LIFT,
    replace(_STEP, legs=(None, ((3, -9, 16), (-6, -13, 15), (-0.8, -0.45, 0))),
            arc=((-16, -5, 26), (-18, -11, 17), (-14, -15, 10), (-11, -14, 6)),
            tail=((-5, 9, 19), (-11, 13, 25), (-12, 10, 43), (3, 8, 47))),
    replace(_STEP, legs=(None, ((-2, -9, 14), (-10, -12, 8), (-1, -0.3, -0.6))),
            arc=((-15, -8, 8), (-10, -16, 3), (0, -16, 3), (10, -9, 7))),
    replace(_LIFT, turn=(3, -18, -3), tail=((3, 9, 13), (11, 12, 11), (17, 9, 17), (19, 3, 25))),
)
_HIGH_KICK = replace(_STEP, turn=(-18, -46, -6), legs=(None, ((4, -6, 23), (4, -7, 36), (0, -0.3, 1))),
                     tail=((-4, 8, 22), (-14, 15, 17), (-21, 14, 10), (-10, 15, 8)))
_SIDE_KICK = (
    replace(_LIFT, right=((-9, 4, 25), (-11, 3, 28)), left=((4, -6, 23), (4, -11, 27)),
            tail=((2, 8, 17), (4, 14, 14), (3, 22, 23), (1, 29, 15))),
    replace(_STEP, legs=(None, ((3, -9, 19), (4, -17, 21), (0, -1, 0))),
            arc=((6, -3, 11), (6, -13, 9), (7, -20, 13), (7, -22, 19)),
            tail=((2, 11, 18), (6, 17, 16), (8, 24, 18), (9, 30, 20))),
    replace(_STEP, turn=(-12, -41, -4), legs=(None, ((4, -9, 22), (5, -16, 28), (0, -1, 0.33))),
            arc=((5, -9, 15), (6, -20, 22), (6, -22, 30), (5, -14, 35)),
            tail=((3, 8, 19), (10, 11, 22), (14, 5, 16), (13, -5, 19))),
    replace(_LIFT, tail=((3, 9, 21), (11, 12, 15), (15, 5, 21), (11, -5, 21))),
)

for anim, hand in ((6, "r"), (7, "l")):
    flip = anim == 7
    front = _series("punch_"+hand, _PUNCH, flip)
    rear = _series("rise_"+hand, _OVERHEAD, flip)
    side = _series("swipe_"+hand, _swipe(flip), flip)
    DIRECTIONS[anim] = (front, rear, side, side)

_LOW = _series("kick", _KICK)
_BACK = _series("high_kick", (
    replace(_HIGH_KICK, arc=((3, -11, 45), (-6, -13, 40), (-16, -11, 32), (-18, -7, 22))),
    replace(_HIGH_KICK, turn=(-14, -38, -7), arc=((-12, -10, 43), (-6, -10, 48), (5, -10, 51), (13, -9, 46)),
            tail=((0, 7, 20), (10, 15, 20), (19, 17, 30), (21, 13, 41))),
))
_SIDE = _series("roundhouse", _SIDE_KICK)
DIRECTIONS[8] = (_LOW, _LOW[:1]+_BACK+_LOW[3:], _SIDE, _SIDE)

_CAST = _series("cast", (replace(_READY, palm=-1), replace(_DOWN, palm=-1), replace(_CROSS, palm=-1)))
_RAISE = _series("raise", (replace(_GUARD, turn=(0, 0, 0), right=((-11, 0, 24), (-14, -2, 28)),
                                  left=((11, 0, 24), (14, -2, 28)), palm=2),
                           replace(_HIGH, palm=-1), replace(_HIGH, palm=-1, mirror=True)))
_FIRE = _series("fire", (replace(_GUARD, palm=2), replace(_JAB, palm=-1), replace(_JAB, palm=-1, mirror=True,
                tail=((0, 9, 17), (-3, 14, 13), (-6, 23, 18), (-6, 31, 14)))))
DIRECTIONS[5] = (_CAST, _RAISE, _FIRE, _FIRE)

# The two palms draw back together. The front and rear views deliberately
# show the hands below or above his face, respectively, through the hold.
_CHARGE = replace(_GUARD, hip=(0, 0, 14), turn=(9, -35, 2), palm=2,
                  right=((-8, -4, 17), (-6, -8, 21)), left=((1, -8, 18), (-3, -9, 21)))
_RELEASE = replace(_CHARGE, hip=(3, 0, 11), turn=(20, 6, 0), look=(4, 0, 0), width=10,
                   right=((-5, -8, 13), (0, -13, 9)), left=((6, -8, 13), (3, -13, 9)),
                   tail=((-6, 9, 22), (-12, 12, 34), (-9, 11, 47), (3, 9, 52)))
_SKY = replace(_CHARGE, turn=(0, 0, 0), look=(-22, 0, 0),
               right=((-7, -4, 35), (-4, -8, 42)), left=((7, -4, 35), (4, -8, 42)),
               tail=((1, 8, 16), (-6, 15, 11), (-12, 15, 25), (-14, 14, 20)))
_BEAM = replace(_CHARGE, turn=(6, 1, -2), look=(-8, 0, 0), stride=11, width=5,
                right=((-5, -8, 25), (-2, -15, 26)), left=((5, -8, 25), (2, -15, 26)),
                tail=((1, 10, 17), (4, 15, 15), (3, 19, 27), (4, 17, 43)))
_READY_BLAST = replace(_BEAM, turn=(0, -31, -2), right=((-9, 3, 21), (-5, 5, 25)),
                       left=((2, 1, 21), (-3, 5, 24)), tail=((0, 10, 14), (3, 15, 19), (4, 21, 29)))


def _blast(name, a, b):
    first, second, hold = _series(name, (a, b, replace(b, expr="shout", form=1)))
    return (first, second) + (hold,)*5


_PROFILE = _blast("beam", _READY_BLAST, _BEAM)
_BACK_CHARGE = replace(_CHARGE, turn=(3, 26, 0), right=((2, -8, 18), (6, -8, 20)),
                       left=((8, -4, 17), (9, -8, 21)), tail=((2, 9, 16), (12, 14, 9), (8, 16, 5), (-9, 15, 8)))
DIRECTIONS[18] = (_blast("charge", _CHARGE, _RELEASE), _blast("sky", _BACK_CHARGE, _SKY), _PROFILE, _PROFILE)

# A tail whip replaces the punches in animation 19. Profile slots 0..2
# use a front view and mirror the swing. Only the guard returns to profile.
_BALANCE = replace(_LIFT, hip=(-1, 0, 16), turn=(2, -4, 1), look=(-8, 0, 0),
                   right=((-13, -2, 28), (-19, -4, 29)), left=((8, 0, 23), (7, -3, 17)),
                   tail=((5, 8, 21), (11, 6, 26), (14, 3, 37), (5, 1, 43), (-6, 1, 41)))
_LASH = replace(_BALANCE, hip=(0, 0, 14), turn=(8, 16, -3),
                right=((-11, -1, 29), (-14, -4, 34)), left=((7, -4, 23), (6, -9, 20)),
                tail=((8, 6, 16), (12, -1, 10), (12, -9, 5), (11, -12, 1)),
                arc=((4, 0, 51), (16, -5, 49), (22, -9, 33), (21, -12, 13)))
_RETRACT = replace(_LASH, arc=(), tail=((8, 6, 16), (12, -1, 11), (11, -7, 7), (9, -13, 2)))
_COIL = replace(_BALANCE, tail=((6, 6, 24), (14, 2, 31), (19, -4, 27), (18, -8, 16)))
_UP = replace(_GUARD, turn=(0, -28, 1), tail=((5, 9, 23), (9, 10, 32), (11, 10, 48), (11, 12, 62)),
              right=((-11, 2, 23), (-12, -1, 16)), left=((6, -7, 26), (7, -10, 29)))
_SNAP = replace(_UP, tail=((6, 9, 23), (13, 13, 30), (13, 16, 43), (9, 16, 55)))
_REST = replace(_UP, turn=(3, -33, 2), tail=((5, 9, 18), (14, 12, 15), (21, 11, 24), (23, 8, 36)))
_WINDUP = replace(_BALANCE, right=((-10, 4, 25), (-14, 2, 22)), left=((8, -3, 24), (10, -5, 18)),
                  tail=((-6, 9, 31), (-9, 8, 46), (0, 7, 51), (15, 3, 47)))
_WHIP = replace(_GUARD, hip=(1, 0, 14), turn=(4, 9, 0), width=9, stride=-4,
                right=((-11, 1, 23), (-16, -2, 22)), left=((11, -4, 26), (14, -7, 28)),
                tail=((-5, 7, 21), (-12, 3, 17), (-21, -1, 18), (-32, -4, 18)),
                arc=((13, 1, 49), (0, -2, 49), (-13, -4, 40), (-19, -6, 31)))
_FOLLOW = replace(_WHIP, arc=(), turn=(3, 33, 0), right=((-12, 0, 26), (-17, 1, 26)),
                  left=((13, 3, 24), (19, 1, 22)), tail=((-8, 6, 21), (-14, 1, 20), (-24, -2, 20), (-33, -8, 21)))
_END = replace(_LIFT, turn=(1, 15, 0), right=((-8, -2, 22), (-9, -5, 17)),
               left=((7, -4, 24), (6, -9, 27)), tail=((6, 6, 19), (12, 2, 22), (9, -8, 26), (5, -18, 22)))


def _lash(name, rows, mirror=False):
    keys = _series(name, rows, mirror)
    return keys + (keys[-1],)*3


_SWEEP = (_WINDUP, _WHIP, _FOLLOW, _END)
DIRECTIONS[19] = (
    _lash("lash", (_BALANCE, _LASH, _RETRACT, _COIL)),
    _lash("snap", (replace(_BALANCE, right=((-11, -2, 25), (-14, -3, 27)), left=((12, 0, 26), (15, -3, 29)),
                           tail=((0, 9, 19), (-6, 12, 23), (-10, 10, 28), (-14, 9, 24))), _UP, _SNAP, _REST)),
    _lash("whip_r", _SWEEP),
    _lash("whip_l", _SWEEP, True),
)


_TRANSFORM = Pose(hip=(0, 0, 25), turn=(0, 0, 0), look=(-8, 0, 0),
                  right=((-9, -1, 30), (-11, -2, 24)), left=((9, -1, 30), (11, -2, 24)),
                  legs=(((-4, 0, 17), (-5, -1, 10), (-0.25, -0.36, -1)), ((4, 0, 17), (5, -1, 10), (0.25, -0.36, -1))),
                  tail=((-6, 8, 27), (-17, 7, 23), (-19, 5, 27), (-19, 4, 33)), form=1)
ANIMATIONS[9] = _series("transform", (Pose(look=(33, 0, 0), expr="bow"), _TRANSFORM,
                                      replace(_TRANSFORM, form=2), replace(_TRANSFORM, form=3)))
_ABSORB = Pose(hip=(0, 1, 15), turn=(3, -29, 0), look=(-5, 0, 0), width=7, stride=-3,
               right=((-10, -1, 28), (-17, -2, 29)), left=((8, -4, 21), (5, -8, 18)),
               tail=((6, 7, 23), (12, 6, 24), (15, -3, 26), (11, -11, 25)))
ANIMATIONS[10] = _series("absorb", tuple(replace(_ABSORB, swallow=n) for n in range(1, 5)))

_BLOATED = {
    f"bloated_{i}": Pose(look=(0, 0, 0), expr="shout", inflate=i+1) for i in range(2)
}
BY_CID = {29: (ANIMATIONS, DIRECTIONS), 27: ({0: tuple(_BLOATED)}, {})}
POSES = {"cell_semi": POSES, "cell_bloated": _BLOATED}


def build(char_name, pose_name):
    return Cell(POSES[char_name][pose_name]).draw()
