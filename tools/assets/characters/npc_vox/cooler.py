"""Final-form Cooler. The 50 px field silhouette includes the two tall horns."""
import numpy as np

from npc_vox.cooler_poses import POSES
from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box, smin


SILVER = RAMPS["metal"]
SKIN = RAMPS["cpurp"]
RIM = ramp("NG_2", "NG_3", "NG_4", "NG_6")
GLASS = ramp("CB_HI", "GEM_BLUE", "CB_DEEP", "NAVY_SH")


def _unit(v):
    return v / np.linalg.norm(v)


def _curve(points, count):
    a, b, c, d = np.asarray(points)
    for t in np.linspace(0, 1, count+1):
        u = 1 - t
        yield t, u**3*a + 3*u*u*t*b + 3*u*t*t*c + t**3*d


class Cooler(Volume):
    def __init__(self, pose):
        super().__init__((116, 144, 128))
        self.p = pose

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z - 16), self.p.turn))

    def helmet(self):
        p = self.p
        center = self.body(0, -0.8, 37.6)
        col, x, y, z = self.region(center, (15, 15, 15))
        u, v, h = _inv_transform(x, y, z, center, p.look, (0, 0, 0))
        ax = np.abs(u)
        skull = sd_ellipsoid(u, v, h, 0, 0.6, 0.8, 6.1, 5.85, 6.1)
        jaw = sd_round_box(u, v, h, 0, -1.05, -2.35, 5.1, 4.65, 4.0, 3.2)
        shell = smin(skull, jaw, 1.1)
        # Each pair grows out of a raised rail. Both sweep back in profile.
        crown = sd_capsule(ax, v, h, 3.5, -0.9, 3.4, 6.3, 5.3, 12.9, 2.55, 0.37)
        fin = sd_capsule(ax, v, h, 4.3, -0.9, 1.5, 11.7, 5.6, 5.45, 2.2, 0.36)
        ridge = sd_capsule(ax, v, h, 2.6, -4.85, -1.25, 4.9, 0, 4.15, 1.05, 2.0)
        shell = smin(shell, np.minimum(crown, np.minimum(fin, ridge)), 0.66)
        colour = shade(shell, SILVER, curv_k=0.45)
        cheek = (v < -2.8) & (h < -3.1) & (ax > 2.9)
        colour = np.where(cheek, P["CP_SH"], colour)
        # A continuous black recess wraps around the cheeks below the brow.
        line = h + 3.38 - 0.59 * np.maximum(ax - 1.15, 0)
        visor = (v < -3.1) & (ax < 4.85) & (np.abs(line) < 1.12 - 0.06*ax)
        colour = np.where(visor, P["HAIR_DEEP"], colour)
        if not p.recoil:
            eyes = visor & (ax > 0.49) & (ax < 1.92) & (np.abs(line+0.18) < 0.58)
            colour = np.where(eyes, P["EYE_GLOW_RED"], colour)
        self.paint(col, shell, colour)
        chin = sd_round_box(u, v, h, 0, -4.45, -5.9, 3.12, 1.77, 1.47, 0.85)
        chin = np.maximum(chin, ax - 3.2 - 0.48*(h+5.9))
        seam = (np.abs(h+6.32) < 0.26) & (ax < 1.95) & (v < -5.7)
        self.paint(col, chin, np.where(seam, P["NG_4"], shade(chin, SILVER)))
        # Tall sapphire with a dark bezel and two stepped reflections.
        bezel = sd_ellipsoid(u, v, h, 0, -5.0, 2.28, 2.94, 1.54, 3.15)
        self.paint(col, bezel, RIM)
        lens = sd_ellipsoid(u, v, h, 0, -5.51, 2.28, 2.46, 1.54, 2.81)
        blue = np.where((u+0.28)**2 + (h-2.3)**2 < 2.9, P["GEM_BLUE"], P["CB_DEEP"])
        blue = np.where((u+0.96)**2 + (h-3.5)**2 < 0.87, P["WHITE_HI"], blue)
        self.paint(col, lens, np.where(v < -6, blue, P["NAVY_SH"]))

    def torso(self):
        at = self.body
        self.oval(at(0, 0, 16), (4.4, 3.4, 3), SKIN)
        self.bar(at(0, 0, 17), at(0, 0, 24), 3.35, SKIN, 4.23)
        self.bar(at(0, 0, 26), at(0, 0, 33.6), 3.82, SKIN, 2.75)
        # Twin breastplates continue up the slanted pauldrons and meet
        # their counterparts at the spine, leaving a magenta collar.
        self.bar(at(0, 0, 22.35), at(0, 0, 25.3), 3.24, RIM, 3.91)
        for side in (-1, 1):
            self.bar(at(1.7*side, 2.6, 22.9), at(3.8*side, 2.3, 25.5), 2.31, SILVER, 2.7)
            for z in (18.2, 20.25):
                self.oval(at(1.13*side, -2.61, z), (1.38, 1.04, 1.38), SKIN)
            self.bar(at(1.5*side, 0, 22.4), at(3.2*side, 0, 25.35), 2.4, SILVER, 3.38)
            self.bar(at(1.65*side, -2.67, 24.32), at(4.5*side, -2.22, 25.18), 2.56, SILVER, 2.03)
            self.bar(at(5.2*side, 0, 25), at(9.4*side, 0, 29.1), 2.42, RIM, 3.06)
            self.bar(at(5.11*side, -0.35, 26.2), at(9.3*side, -0.45, 29.94), 2.53, SILVER, 2.83)

    def arm(self, side, joints):
        e, hand = map(np.array, joints)
        shoulder = self.body(side * 7.3, 0, 27.1)
        along = _unit(hand - e)
        self.bar(shoulder, e, 2.12, SKIN, 1.69)
        self.bar(e, hand, 1.71, SKIN, 1.32)
        wrist = hand - 1.76*along
        self.bar(e, wrist, 2.4, RIM, 1.92)
        self.bar(e + 0.34*along, wrist - 0.53*along, 2.33, SILVER, 2.01)
        # Sweep the spur back from the bracer, clear of the shoulder plates.
        outer = np.array((1.12*side, 0.39, 0.06))
        self.bar(e + outer + 0.55*along, e + 5.33*outer - 1.77*along, 1.81, SILVER, 0.36)
        face = _unit(np.array((side * 0.55, -1, 0.35)) - 0.52*along)
        jewel = (e + wrist)*0.5 + 2.04*face
        self.oval(jewel, (1.51, 1.34, 1.57), RAMPS["navy"])
        self.oval(jewel + 0.64*face, (1.09, 1.11, 1.26), GLASS)
        self.oval(hand, (1.67, 1.44, 1.62), SKIN)
        if self.p.palm == side:
            for digit in (-1, 0, 1):
                self.bar(hand + (digit, 0, 0.5), hand + (digit*2, -0.74, 3.43 - abs(digit)*0.76),
                         0.65, SKIN, 0.5)
            self.bar(hand, hand + (-side*2.7, -0.46, 0.86), 0.84, SKIN, 0.51)
        else:
            for digit in (-1, 0, 1):
                self.oval(hand + (digit, -0.97, -0.24), (0.66, 0.73, 0.93), SKIN)

    def leg(self, side, targets):
        p = self.p
        hip = self.body(2.36*side, 0, 16)
        if targets is None:
            y = side*p.stride
            ankle = np.array((side*p.width, y, 2.57))
            knee = np.array((side * (p.width*0.68 + (16 - p.hip[2])*0.78),
                             0.53*y - 1.35 - (16 - p.hip[2]), p.hip[2]*0.55 + 0.2))
            toes = (0.63*side, -1, -0.33)
        else:
            knee, ankle, toes = map(np.array, targets)
        self.bar(hip, knee, 2.61, SKIN, 1.77)
        self.bar(knee, ankle, 1.79, SKIN, 1.41)
        along = ankle - knee
        self.bar(knee + along*0.18, knee + along*0.85, 1.96, RIM, 1.76)
        self.bar(knee + along*0.25, knee + along*0.75, 2, SILVER, 1.82)
        self.oval(knee + 0.49*along + (1.62*side, -0.61, 0), (0.83, 1.04, 1.24), GLASS)
        # Three splayed toes. Rotate the fan up with a raised foot.
        aim = _unit(np.asarray(toes))
        across = _unit(np.cross(aim, (0, 0, 1)))
        heel = ankle + ((0, 0, -1.05) if targets is None else 0.7*aim)
        self.oval(heel, (2.12, 2.12, 1.5), SKIN)
        for digit in (-1, 0, 1):
            toe = heel + aim * (4.17 - abs(digit)*0.81) + across*digit*2.25
            self.bar(heel + digit*across, toe, 1.16, SKIN, 0.81)
            self.bar(toe, toe + aim*1.07, 0.75, P["HAIR_DEEP"], 0.38)

    def tail(self):
        start = self.body(0, 2.38, 16)
        if self.p.flight is None:
            x, y, h, curl = self.p.tail
            # Keep the tangent continuous at the bend, including the low
            # counter-swing when a kicking foot passes above the tail.
            mid = min(20, h*0.62)
            bend = min(8, mid - 1.5)
            edge = (x, y, mid)
            curves = ((start, (x*0.22, 10, start[2]-5), (x, y, mid-bend), edge),
                      (edge, (x, y, mid+bend), (x*0.98, y-2, h-4), (x - np.sign(x)*curl, y-6, h)))
        else:
            wave = self.p.flight
            h = self.p.hip[2]
            curves = ((start, (3*wave, 9, h+6), (-5*wave, 19, h+2), (2*wave, 31, h+6+wave*3)),)
        prev = start
        r = 2.35
        for i, curve in enumerate(curves):
            for t, pos in _curve(curve, 22):
                progress = (i+t) / len(curves)
                next_r = 2.35 - 1.43 * progress
                if progress > 0.76:
                    next_r = 1.62 - (progress - 0.76)*5.35
                self.bar(prev, pos, r, SILVER if progress > 0.76 else SKIN, next_r)
                prev, r = pos, next_r

    def sweep(self):
        points = self.p.arc
        if not points:
            return
        prev = points[0]
        width = 0.32 if np.linalg.norm(np.subtract(prev, points[-1])) < 12 else 0.87
        for t, pos in _curve(points, 42):
            self.bar(prev, pos, 0.4 + width * (4*t*(1-t))**2, P["WHITE_HI"])
            prev = pos


def build_cooler(name):
    pose = POSES[name]
    model = Cooler(pose)
    model.tail()
    for side, leg, arm in zip((-1, 1), pose.legs, (pose.right, pose.left), strict=True):
        model.leg(side, leg)
        model.arm(side, arm)
    model.torso()
    model.helmet()
    model.sweep()
    col = clean_isolated(model.col)
    return col[:, :, ::-1] if pose.mirror else col
