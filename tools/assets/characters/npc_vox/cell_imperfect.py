"""Imperfect Cell, CharacterDef 28. Targets in field pixels, looking down -Y."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.spots import spots
from npc_vox.cell_semi import Cell as SemiCell, Pose as SemiPose, _path, _unit
from npc_vox.cooler import _curve
from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box, smin


GREEN = RAMPS["cell"]
LIME = ramp("CG_SPEC", "PC_MID", "A16_SH", "A16_DEEP")
BLUE = RAMPS["cblue"]
ORANGE = RAMPS["orange"]
INK = P["EYE_PUPIL"]
IVORY = ramp("WHITE_HI", "EYE_WHITE_S", "BOAR_KHAKI", "BOAR_DUN")


@dataclass(frozen=True)
class Pose:
    hip: tuple = (0, 0, 15)
    turn: tuple = (0, 0, 0)
    look: tuple = (-4, 0, 0)
    right: tuple = ((-7.5, -0.5, 21), (-7.2, -2, 15))
    left: tuple = ((7.5, -0.5, 21), (7.2, -2, 15))
    legs: tuple = (None, None)
    width: float = 6.4
    stride: float = 0
    # Bends from the base of the spine to the ivory barb.
    tail: tuple = ((-6, 9, 9), (-14, 14, 10), (-20, 19, 23), (-24, 23, 30), (-25, 27, 29))
    sting: tuple = (-0.13, 0.38, -1)
    flap: float = 0
    palm: int = 0
    blink: bool = False
    arc: tuple = ()
    funnel: float = 0
    mirror: bool = False


class Cell(Volume):
    def __init__(self, pose):
        super().__init__((144, 164, 144))
        self.p = pose

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z-15), self.p.turn))

    def head(self):
        center = self.body(0, -0.7, 37)
        col, x, y, z = self.region(center, (12, 10, 12))
        u, v, h = _inv_transform(x, y, z, center, self.p.look, (0, 0, 0))
        a = np.abs(u)
        # Exposed, ridged orange dome between the two blades.
        dome = sd_ellipsoid(u, v, h, 0, 1.4, -0.6, 4.65, 5.38, 5.64)
        ribs = np.where((h+0.6) % 1.72 < 0.6, P["GINGER_SH"], shade(dome, ORANGE))
        self.paint(col, dome, ribs)
        mask = sd_round_box(u, v, h, 0, -1.7, -2.35, 5.74, 3.65, 4, 2.26)
        cheek = (h < -1.85) & (v < 1.4)
        line = h + 3.46 - 0.34*np.maximum(a-1.6, 0)
        colour = np.where(cheek, shade(mask, LIME), shade(mask, GREEN))
        eye = (v < -2.4) & (a < 3.6) & (a > 0.4) & (np.abs(line) < 1.28)
        if self.p.blink:
            colour = np.where(eye & (np.abs(line) < 0.55), INK, colour)
        else:
            colour = np.where(eye, np.where(a < 1.74, INK, P["EYE_WHITE"]), colour)
        self.paint(col, mask, colour)
        beak = sd_round_box(u, v, h, 0, -5.15, -5.36, 1.48, 1.65, 1.56, 0.63)
        self.paint(col, beak, np.where((v < -6) & (h < -5.4), P["GINGER_DEEP"], shade(beak, ORANGE)))
        # A low brow frames the sapphire. The back edge of each blade
        # follows the orange dome so it stays visible in profile.
        brow = sd_round_box(u, v, h, 0, -2.5, 0.82, 6.16, 3.69, 3.03, 1.55)
        bore = sd_capsule(a, v, h, 3.45, -1.37, 1.4, 9.1, 0.63, 9.74, 2.9, 0.46)
        shell = smin(brow, bore, 0.8)
        pattern = spots(u, v, h, 2.4, 0.81, 0.7, 21)
        colour = np.where(pattern, INK, shade(shell, GREEN))
        colour = np.where((h < -1.7) | ((v > 0.6) & (h > 4)), P["CG_DEEP"], colour)
        self.paint(col, shell, colour)
        gem = sd_ellipsoid(u, v, h, 0, -6.21, 0.96, 1.75, 1.41, 2.6)
        glass = np.where(u < 0, P["CB_MID"], P["NAVY_SH"])
        glass = np.where((u+0.42)**2+(h-1.27)**2 < 1.8, P["CB_HI"], glass)
        glass = np.where((u+0.6)**2+(h-1.66)**2 < 0.5, P["WHITE_HI"], glass)
        self.paint(col, gem, glass)

    def trunk(self):
        center = self.body(0, 0, 22)
        col, x, y, z = self.region(center, (10, 9, 11))
        u, v, h = _inv_transform(x, y, z, center, self.p.turn, (0, 0, 22))
        a = np.abs(u)
        pec = sd_ellipsoid(a, v, h, 2.3, -0.58, 25.64, 3.4, 3.2, 2.6)
        chest = sd_ellipsoid(u, v, h, 0, 0, 24.7, 5.4, 3.35, 3.65)
        core = sd_capsule(u, v, h, 0, 0, 16, 0, 0, 22, 3.57, 3.37)
        torso = smin(smin(pec, chest, 0.45), core, 0.85)
        colour = np.where(spots(u, v, h, 2.5, 0.79, 0.6, 13), INK, shade(torso, GREEN))
        bands = shade(torso, ORANGE)
        bands = np.where((h-17.5) % 1.72 < 0.5, P["GINGER_SH"], bands)
        colour = np.where((h > 18) & (h < 24.3) & (v < 0), bands, colour)
        colour = np.where((h > 17.5) & (h < 18.5), shade(torso, BLUE), colour)
        colour = np.where((a < 1.46) & (v < 0) & (h < 17.5), bands, colour)
        self.paint(col, torso, colour)
        self.bar(self.body(0, 0, 26), self.body(0, -0.5, 33), 2.85, LIME, 2.17)
        self.oval(self.body(0, -3.4, 24.1), (2.43, 1.47, 1.88), RAMPS["navy"])
        self.oval(self.body(-0.88, -4.46, 24.63), (0.9, 0.51, 0.91), BLUE)

    def wings(self):
        # The two shell plates open around their hinges at the shoulders.
        # The dark lining faces the viewer as the plates flare.
        p = self.p
        center = self.body(0, 4, 25)
        col, x, y, z = self.region(center, (18, 19, 19))
        u, v, h = _inv_transform(x, y, z, center, p.turn, (0, 0, 0))
        angle = np.radians(p.flap)
        a = np.abs(u) - 2
        w = a * np.cos(angle) - h * np.sin(angle)
        d = -h * np.cos(angle) - a * np.sin(angle)
        # Each panel has a narrow inner edge and a sharp trailing point.
        width = 5.15 - 0.37*np.abs(d-6.1)
        rim = np.minimum(width - np.abs(w-0.69*d), np.minimum(d+1.9, 15.7-d))
        depth = v - 0.35*d - 0.3*w + 0.02*w*w
        plate = np.maximum(-rim, np.abs(depth) - 0.94)
        colour = np.where(spots(w, depth, d, 2.5, 0.9, 0.76, 11), INK, shade(plate, GREEN))
        colour = np.where((depth < -0.3) & (rim > 0.7), shade(plate, RAMPS["navy"]), colour)
        self.paint(col, plate, colour)

    def spotted(self, center, radii):
        col, x, y, z = self.region(center, radii)
        shape = sd_ellipsoid(x, y, z, *center, *radii)
        marks = spots(x-center[0], y-center[1], z-center[2], 2.2, 0.76, 0.73, 4)
        self.paint(col, shape, np.where(marks, INK, shade(shape, GREEN)))

    def arm(self, side, joints):
        elbow, hand = map(np.array, joints)
        root = self.body(side*5.7, 0, 25.6)
        direction = _unit(hand - elbow)
        self.bar(root, elbow, 1.79, LIME, 1.34)
        self.spotted(root, (2.73, 2.95, 2.71))
        self.bar(elbow, hand, 1.72, GREEN, 1.27)
        self.spotted(elbow + direction*2.15, (1.76, 1.76, 1.76))
        self.oval(elbow, (1.59, 1.59, 1.59), BLUE)
        self.bar(hand-2.85*direction, hand-1.8*direction, 1.32, BLUE)
        self.oval(hand, (1.79, 1.8, 1.89), LIME)
        if self.p.palm in (side, 2):
            for i in (-1, 0, 1):
                self.bar(hand, hand + (i*2, -0.98, 3.24-0.56*abs(i)), 0.94, LIME, 0.52)
            self.bar(hand, hand + (-side*2.39, -1.52, -1.01), 0.9, LIME, 0.53)
        else:
            for i in (-1, 0, 1):
                self.oval(hand+(i, -1.04, -0.31), (0.62, 0.72, 0.87), LIME)

    def leg(self, side, joints):
        p = self.p
        hip = self.body(side*2.38, 0, 15)
        if joints is None:
            y = side*p.stride
            ankle = np.array((side*p.width, y, 2.61))
            knee = (side*(p.width*0.68 + (15-p.hip[2])*0.69),
                    0.58*y - 1.2 - (15-p.hip[2]), p.hip[2]*0.55 + 0.3)
            toes = (0.69*side, -1, -0.2)
        else:
            knee, ankle, toes = map(np.array, joints)
        self.bar(hip, knee, 2.27, LIME, 1.54)
        self.bar(knee, ankle, 1.82, GREEN, 1.38)
        self.spotted(np.add(knee, ankle)*0.5, (1.74, 1.74, 1.74))
        self.oval(knee, (1.74, 1.67, 1.73), BLUE)
        self.spotted(ankle, (2.01, 1.77, 1.82))
        aim = _unit(np.asarray(toes))
        across = _unit(np.cross(aim, (0, 0, 1)))
        heel = ankle + ((0, 0, -1.24) if ankle[2] <= 2.7 else aim*0.88)
        self.oval(heel, (2.41, 2.1, 1.4), LIME)
        for i in (-1, 0, 1):
            toe = heel + aim*(4.38-0.59*abs(i)) + i*2.51*across
            self.bar(heel + i*across, toe, 1.09, LIME, 0.68)

    def tail(self):
        p = self.p
        start = self.body(0, 2.35, 15)
        prev = start
        r = 1.56
        path = _path((start, *p.tail))
        for i, pos in enumerate(path[1:], 1):
            radius = 1.56 - 0.63*i/len(path)
            self.bar(prev, pos, r, P["CG_DEEP"] if i % 9 < 2 else GREEN, radius)
            prev, r = pos, radius
        direction = _unit(np.asarray(p.sting))
        if p.funnel:
            self.siphon(prev, direction)
        else:
            self.bar(prev, prev+direction*2.56, 1.74, IVORY, 1.32)
            self.bar(prev+direction*2.33, prev+direction*6.37, 1.34, IVORY, 0.35)

    def siphon(self, base, direction):
        # Animation 10 opens the stinger into a flared, hollow mouth.
        width = self.p.funnel
        col, x, y, z = self.region(base, (12, 12, 12))
        u, v, h = x-base[0], y-base[1], z-base[2]
        length = direction[0]*u + direction[1]*v + direction[2]*h
        radial = np.sqrt(np.maximum(0, u*u + v*v + h*h - length*length))
        lip = 1.51 + width * np.clip(length/5, 0, 1)
        shell = np.maximum(np.abs(length-2.35)-2.85, radial-lip)
        cavity = np.maximum(1-length, lip-radial-1.26)
        shape = np.maximum(shell, -cavity)
        colour = np.where(length < 1, P["CG_MID"], shade(shape, IVORY))
        colour = np.where((length > 0.7) & (radial < lip - 1.8), P["NAVY_SH"], colour)
        colour = np.where((length > 4.1) & (radial > lip - 1.55), P["WHITE_HI"], colour)
        self.paint(col, shape, colour)

    def draw(self):
        self.tail()
        for side, leg, arm in zip((-1, 1), self.p.legs, (self.p.right, self.p.left), strict=True):
            self.leg(side, leg)
            self.arm(side, arm)
        self.trunk()
        self.wings()
        self.head()
        if self.p.arc:
            prev = self.p.arc[0]
            for t, pos in _curve(self.p.arc, 42):
                self.bar(prev, pos, 0.58 + 0.37*(4*t*(1-t))**2, P["WHITE_HI"])
                prev = pos
        col = clean_isolated(self.col)
        return col[:, :, ::-1] if self.p.mirror else col



POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, right=((-7.6, -0.5, 21), (-7.2, -2.3, 15.6)),
                   left=((7.6, -0.5, 21), (7.2, -2.3, 15.6)), sting=(0.25, 0.38, -1)),
}



def _walk(passing, mirror):
    if passing:
        pose = Pose(hip=(0, 0, 16.4), turn=(3, -9, 1), width=3.1,
                    right=((-7, 3, 21), (-7, 2, 15)), left=((6, -4, 21), (5, -8, 19)),
                    legs=(None, ((3, -4.7, 12.5), (3, 1.5, 6), (0.25, -0.5, -1))),
                    tail=((-6, 7, 10), (-11, 12, 9), (-14, 19, 19), (-17, 26, 29)),
                    sting=(-0.4, 1, 0.1))
    else:
        pose = Pose(hip=(0, 0, 14.5), turn=(5, -21, 0), width=3.1, stride=9.6,
                    right=((-7, 5, 20), (-6, 5.5, 14)), left=((6, -7, 21), (4.5, -12, 22)),
                    legs=(((-3, -6.4, 8), (-3, -9.5, 2.6), (-0.3, -1, -0.2)),
                          ((3, 1, 8), (3, 9, 5.6), (0.25, -0.65, -1))),
                    tail=((-6, 9, 12), (-16, 13, 12), (-20, 18, 19), (-23, 23, 22)),
                    sting=(-0.4, 1, -0.8))
    return replace(pose, mirror=mirror)


def _flight(index):
    tilt = (0, 1, 0, -1)[index]
    wave = (1, 0, -1, 0)[index]
    h = 12.5 + tilt
    legs = []
    arms = []
    for side in (-1, 1):
        z = h + side*(1 + wave)
        legs.append(((side*3.4, 7, z-1.6), (side*4, 14, z+1), (side*0.13, 1, 0.64)))
        arms.append(((side*7.9, -5, h-2), (side*(8.7+tilt), -0.5, h-6.5 + wave)))
    paths = (
        ((-1, 6, 19), (-4, 9, 27), (-3, 13, 35), (1, 17, 38)),
        ((1, 6, 19), (4, 10, 28), (3, 17, 31), (-2, 24, 32)),
        ((3, 6, 19), (6, 10, 26), (6, 21, 23), (2, 27, 24)),
        ((-1, 6, 18), (-6, 13, 24), (-6, 22, 23), (-1, 28, 19)),
    )
    stings = ((0.3, 1, 0.25), (-0.6, 1, 0.15), (-0.3, 0.45, 1), (0.25, 0.65, -1))
    return Pose(hip=(0, -2, h), turn=(83+3*tilt, 0, 0), look=(12+3*tilt, 0, 0),
                right=arms[0], left=arms[1], legs=tuple(legs), tail=paths[index],
                sting=stings[index], flap=14+8*wave)


_GUARD = Pose(hip=(0, 0, 14), width=7, stride=-1, turn=(-6, 0, 1),
              left=((8, -4, 20), (3, -7, 23)), right=((-7, -4, 21), (-3, -7, 24)),
              tail=((-6, 8, 14), (-16, 12, 24), (-21, 13, 33), (-24, 9, 32)),
              sting=(-0.4, -0.4, -1), flap=13)


POSES.update({
    "walk_0": _walk(False, True),
    "walk_1": _walk(True, True),
    "walk_2": _walk(False, False),
    "walk_3": _walk(True, False),
    "hurt_0": _GUARD,
    "hurt_1": replace(_GUARD, hip=(0, 0, 12), turn=(11, -7, -4), width=8, blink=True, look=(5, 0, 0),
                      left=((7, -6, 20), (1.7, -10, 26)), right=((-8, -4, 20), (-2.4, -10, 25)),
                      tail=((-1, 10, 19), (0, 12, 34), (0, 12, 49), (-4, 11, 55)),
                      sting=(-1, 0, 0.2), flap=54),
    "hurt_2": replace(_GUARD, turn=(-2, 5, 1), left=((7, -4, 19), (5, -7, 21)), flap=18,
                      tail=((-7, 10, 15), (-15, 14, 22), (-16, 11, 35)), sting=(0.35, 0, 1)),
    "hurt_3": replace(_GUARD, hip=(0, 0, 15), turn=(2, -8, 1), stride=7.6, width=4,
                      left=((7, -3, 20), (6, -7, 17)), right=((-7, 2, 20), (-6, -1, 17)),
                      tail=((-3, 11, 10), (-3, 19, 10), (-1, 21, 25)), sting=(0.25, 1, 1)),
    "stagger_0": replace(_GUARD, turn=(-6, -11, 6), width=4, stride=8.5,
                         tail=((-4, 10, 11), (-6, 17, 13), (-6, 22, 23)), sting=(0.2, 1, 1)),
    "stagger_1": replace(_GUARD, hip=(0, 0, 12), turn=(12, 4, -2), width=5, stride=10,
                         look=(7, -4, 1), blink=True, left=((7, -6, 19), (4, -10, 26)),
                         right=((-7, -5, 19), (-4, -10, 26)), flap=22,
                         tail=((-5, 11, 14), (-7, 15, 19), (-5, 12, 29)), sting=(0, 0.2, 1)),
    "stagger_2": replace(_GUARD, turn=(0, -9, 1), width=5, stride=10,
                         tail=((-3, 10, 11), (-4, 16, 10), (-3, 21, 21)), sting=(0.2, 1, 1)),
    "fall_0": Pose(hip=(0, 0, 6), turn=(12, 0, 0), look=(7, 0, 0), blink=True,
                   legs=(((-4, -6, 2.5), (-4, 2, 2.61), (0.4, 1, -0.2)),
                         ((4, -5, 2.5), (4, 3, 2.61), (-0.4, 1, -0.2))),
                   right=((-6, -5, 12), (-6, -8, 6)), left=((7, -2, 11), (7, -5, 5)),
                   tail=((0, 9, 8), (0, 14, 15), (0, 18, 29)), sting=(0, 1, 1)),
    "ko_0": Pose(hip=(0, 2, 5.3), turn=(32, 0, 0), look=(10, 0, 0), blink=True,
                 legs=(((-4, -5, 2.2), (-4, 4, 2.61), (0.4, 1, -0.2)),
                       ((4, -3, 2.3), (4, 5, 2.61), (-0.4, 1, -0.2))),
                 right=((-6, -8, 9), (-7, -12, 3)), left=((6, -6, 7), (7, -9, 2)),
                 tail=((0, 9, 6), (1, 15, 9), (0, 17, 25)), sting=(0, 1, 1)),
    "ko_1": Pose(hip=(0, 1, 6), turn=(75, 0, 0), look=(65, 0, 0), blink=True,
                 legs=(((-4, 9, 4), (-4, 17, 4.5), (0.4, 1, -0.6)),
                       ((4, 8, 3), (4, 14, 4.8), (-0.4, 1, -0.5))),
                 right=((-7, -7, 3.2), (-8, -13, 1.87)), left=((7, -6, 4), (7, -11, 1.87)),
                 tail=((0, 12, 9), (1, 21, 15), (1, 21, 25), (0, 16, 30)), sting=(0, -1, 0)),
    "ko_2": Pose(hip=(0, 1, 4), turn=(86, 0, 0), look=(87, 0, 0), blink=True,
                 legs=(((-3, 8, 2.5), (-4, 16, 2.5), (0.4, 1, -0.3)),
                       ((4, 8, 2.1), (4, 16, 2.61), (-0.4, 1, -0.2))),
                 right=((-6, -8, 2), (-7, -13, 1.87)), left=((6, -9, 2), (7, -14, 1.87)),
                 tail=((0, 12, 6), (1, 20, 7), (0, 26, 6)), sting=(0, 1, -0.9)),
    **{f"fly_{i}": _flight(i) for i in range(4)},
})



_READY = Pose(hip=(0, 0, 14), width=7.6, stride=5, turn=(0, -26, 0), look=(-4, -4, 0),
              right=((-11, 2, 22), (-12, -3, 26)), left=((6, -6, 20), (3, -9, 19)),
              tail=((6, 9, 10), (15, 12, 15), (16, 15, 28), (10, 15, 36)),
              sting=(-1, 0.2, 0.6))
_HIGH = ((-3, -5, 33), (0, -8, 41))
_LOW = Pose(hip=(3, 0, 11), turn=(9, 5, -4), width=11, stride=7, look=(-6, 9, -1),
            right=((-6, -3, 16), (-6, -8, 10)), left=((10, -2, 17), (9, -6, 22)),
            tail=((-6, 8, 16), (-13, 11, 28), (-11, 12, 40), (-4, 12, 45)),
            sting=(1, 0, -0.3), flap=30)
_FINISH = replace(_LOW, hip=(2, -1, 11), turn=(12, 39, 3), look=(-6, 8, 0),
                  right=((0, -9, 16), (5, -13, 12)), left=((11, 5, 18), (13, 0, 21)),
                  tail=((-5, 7, 10), (-16, 12, 14), (-22, 12, 21)), sting=(-1, 0.6, -0.4), flap=12)
_SWING = ((_READY,
           replace(_LOW, arc=((-16, -3, 38), (-20, -8, 26), (-16, -12, 9), (-5, -11, 6))),
           replace(_FINISH, arc=((-14, -5, 16), (-11, -16, 0), (9, -20, 0), (16, -5, 8))),
           replace(_FINISH, hip=(1, 0, 12.5), right=((2, -8, 17), (9, -9, 16)),
                   arc=((12, -12, 8), (14, -10, 8), (16, -9, 10), (17, -8, 13)))),
          (_READY,
           replace(_LOW, right=_HIGH, left=((9, 0, 17), (9, -5, 16)),
                   tail=((5, 9, 6), (11, 10, 7), (15, 12, 15)), sting=(0.3, 0, 1),
                   arc=((-19, -6, 14), (-20, -10, 30), (-14, -8, 45), (-4, -8, 48))),
           replace(_FINISH, turn=(5, 21, 2), right=((0, -8, 27), (4, -13, 30)),
                   arc=((-16, -7, 37), (-11, -10, 52), (11, -10, 52), (17, -8, 37))),
           replace(_FINISH, right=((3, -10, 22), (9, -13, 23)),
                   arc=((13, -7, 40), (15, -8, 38), (17, -8, 36), (18, -7, 34)))))
_SIDE = (
    replace(_READY, width=4, stride=9, right=((-7, 5, 22), (-7, 0, 20)),
            left=((7, -4, 18), (5, -8, 19)), tail=((2, 9, 10), (6, 19, 16), (5, 24, 23)),
            sting=(0.2, 1, -0.6)),
    Pose(hip=(0, 0, 15), turn=(5, 24, 0), width=3, stride=7,
         right=((-5, -10, 25), (-4, -17, 26)), left=((8, 4, 21), (7, 1, 16)),
         tail=((4, 12, 18), (5, 22, 24), (4, 29, 24)), sting=(0, 0.2, -1),
         arc=((-14, 1, 26), (-18, -7, 26), (-13, -17, 26), (-5, -19, 26))),
    Pose(hip=(0, 0, 13), turn=(7, 34, 3), width=4, stride=11,
         right=((-4, -10, 23), (1, -15, 22)), left=((7, 8, 21), (7, 4, 16)),
         tail=((5, 9, 14), (3, 18, 19), (1, 23, 35)), sting=(0, 1, -0.5),
         arc=((-15, -1, 25), (-15, -25, 25), (11, -23, 23), (15, -1, 22))),
    Pose(hip=(0, 0, 13), turn=(6, 59, 2), width=4, stride=11,
         right=((-1, -10, 23), (6, -11, 22)), left=((6, 8, 20), (8, 7, 15)),
         tail=((0, 10, 9), (0, 19, 11), (0, 22, 24)), sting=(0, -0.6, 1),
         arc=((10, -17, 23), (14, -15, 23), (15, -12, 23), (16, -9, 22))),
)
_KICK = replace(_READY, hip=(0, 0, 15), turn=(-7, -29, -7), width=3.5, stride=0,
                right=((-7, 3, 20), (-6, -1, 16)), left=((6, -6, 24), (1, -10, 27)),
                legs=(None, ((7, -5, 12), (6, 1, 7), (0.25, -0.35, -1))))
_KICKS = (
    _KICK,
    replace(_KICK, legs=(None, ((-5, -6, 13), (-13, -9, 13), (-1, -0.44, 0))),
            tail=_LOW.tail, sting=_LOW.sting,
            arc=((-17, -7, 35), (-20, -8, 25), (-18, -13, 11), (-9, -16, 5))),
    replace(_KICK, turn=(-11, -36, -7), legs=(None, ((-3, -8, 16), (-9, -14, 19), (-1, -0.44, 0.4))),
            tail=((-5, 12, 13), (-14, 14, 17), (-18, 15, 27)), sting=(0.2, 0, 1),
            arc=((-15, -10, 14), (-11, -15, 0), (9, -17, 1), (12, -15, 10))),
    replace(_KICK, turn=(1, 6, 0), legs=(None, ((7, -4, 12), (13, -4, 6), (0.65, -0.2, -1))),
            tail=((-5, 10, 16), (-15, 12, 22), (-21, 11, 20)), sting=(-1, 0.3, -0.3)),
)


def _series(name, poses):
    keys = tuple(f"{name}_{i}" for i in range(len(poses)))
    POSES.update(zip(keys, poses, strict=True))
    return keys


def _mirror(poses):
    return tuple(replace(p, mirror=not p.mirror) for p in poses)


DIRECTIONS = {}
for anim, hand in ((6, "r"), (7, "l")):
    fronts, backs = _SWING if anim == 6 else map(_mirror, _SWING)
    profile = _SIDE if anim == 6 else _mirror(_SIDE)
    front = _series("punch_"+hand, fronts)
    rear = front[:1] + _series("overhead_"+hand, backs[1:])
    side = _series("slash_"+hand, profile)
    DIRECTIONS[anim] = (front, rear, side, side)

high = (
    replace(_KICKS[1], turn=(-18, -31, -8), legs=(None, ((3, -6, 22), (4, -8, 30), (0, -0.3, 1))),
            arc=((3, -8, 46), (-10, -8, 43), (-16, -10, 30), (-16, -8, 18))),
    replace(_KICKS[2], turn=(-12, -30, -7), legs=(None, ((2, -3, 24), (1, -6, 33), (0, -0.23, 1))),
            arc=((14, -8, 42), (10, -8, 49), (-5, -8, 51), (-14, -9, 46))),
)
roundhouse = (
    replace(_KICKS[1], legs=(None, ((3, -8, 15), (4, -16, 15), (0, -1, 0))),
            tail=((2, 9, 14), (4, 19, 17), (2, 25, 16)), sting=(0, 1, 0),
            arc=((4, -3, 5), (5, -14, 4), (5, -22, 9), (4, -22, 16))),
    replace(_KICKS[2], legs=(None, ((3, -8, 20), (4, -14, 23), (0, -1, 0.6))),
            tail=((3, 8, 9), (4, 17, 12), (5, 12, 18)), sting=(0.2, -1, 0.25),
            arc=((4, -16, 12), (5, -25, 16), (6, -22, 27), (5, -13, 32))),
    replace(_KICKS[3], legs=(None, ((4, -6, 11), (4, 0, 7), (0.1, -0.3, -1))),
            tail=((3, 9, 12), (6, 14, 18), (6, 9, 23)), sting=(0, -1, -0.46)),
)
front = _series("kick", _KICKS)
rear = front[:1] + _series("high_kick", high) + front[3:]
side = front[:1] + _series("roundhouse", roundhouse)
DIRECTIONS[8] = (front, rear, side, side)



ANIMATIONS = {
    1: tuple(f"walk_{i}" for i in range(4)),
    3: ("fall_0", "ko_0", "ko_1", "ko_2"),
    9: ("change_0", "change_1", "change_2", "change_3"),
    12: tuple(f"fly_{i}" for i in range(4)),
}
DIRECTIONS[0] = (("idle_0", "idle_1"), ("idle_0",)*2, ("idle_0", "idle_1"), ("idle_0", "idle_1"))
stagger = ("stagger_0", "stagger_1", "stagger_2", "hurt_3")
DIRECTIONS[2] = (("hurt_0", "hurt_1", "hurt_2", "idle_0"), ("hurt_0", "hurt_1", "hurt_2", "idle_0"),
                 stagger, stagger)

# The rear view raises a hand beyond the crest, while the profile shows
# the palm snapping open. The projectile is supplied separately.
palm = replace(_READY, right=((-11, 0, 22), (-12, -3, 26)), palm=-1)
front = _series("ki_blast", (palm,
                replace(_LOW, right=((-5, -7, 18), (-3, -14, 21)), palm=-1),
                replace(_FINISH, right=((-2, -8, 21), (1, -15, 23)), palm=-1)))
rear = front[:1] + _series("skyward", (
    replace(_LOW, right=((-5, -6, 32), (-1, -8, 41)), palm=-1,
            tail=((1, 9, 7), (9, 9, 4), (14, 10, 7)), sting=(0, 0, 1)),
    replace(_LOW, right=((-3, -6, 33), (-1, -8, 44)), palm=-1,
            tail=((2, 9, 6), (11, 10, 2), (17, 12, 9)), sting=(0, 0, 1)),
))
side = _series("palm", (
    replace(_SIDE[0], left=((7, -3, 21), (4, -8, 24)), palm=1),
    replace(_SIDE[1], palm=-1, arc=(), tail=((1, 8, 14), (3, 18, 19), (1, 23, 35)), sting=(0, 1, -0.5)),
    replace(_SIDE[1], palm=-1, arc=(), hip=(0, 0, 14), turn=(5, 33, 1), stride=10,
            tail=((1, 8, 10), (6, 16, 12), (5, 22, 21)), sting=(0, 1, -0.5)),
))
DIRECTIONS[5] = (front, rear, side, side)

# The transformation is front-facing in every slot. The last two
# drawings already have the orange tail and black boots of the next form.
POSES["change_0"] = Pose(look=(3, 0, 0), right=((-8, 0, 20), (-12, -1, 15)),
                         left=((8, 0, 20), (12, -1, 15)), flap=17)
POSES["change_1"] = Pose(hip=(0, 0, 19), right=((-9, -1, 25), (-13, -2, 19)),
                         left=((9, -1, 25), (13, -2, 19)), flap=15,
                         legs=(((-4, 0, 12), (-6, -1, 6), (-0.6, -1, -0.2)),
                               ((4, 0, 12), (6, -1, 6), (0.6, -1, -0.2))),
                         tail=((-6, 9, 12), (-13, 14, 15), (-20, 18, 28), (-25, 16, 23)),
                         sting=(0.2, -0.2, -1))
_SEMI = SemiPose(width=6, right=((-9, -1, 22), (-9, -2, 16)), left=((9, -1, 22), (9, -2, 16)),
                 tail=((-4, 8, 19), (-15, 9, 9), (-22, 7, 9), (-24, 5, 14), (-24, 5, 26)))
POSES["change_2"] = _SEMI
POSES["change_3"] = replace(_SEMI, look=(-6, 0, 0), right=((-9, -1, 22), (-9, -3, 16)),
                            tail=((-4, 8, 19), (-15, 9, 9), (-22, 7, 9), (-24, 5, 14), (-24, 5, 26)))

# The twisted stance stays planted while the tip opens behind the head.
_CATCH = Pose(hip=(0, 0, 13), turn=(12, -18, 9), look=(6, -10, 1), stride=8, width=6.7,
              right=((-8, 4, 20), (-8, 3, 14)), left=((6, -6, 17), (4, -10, 21)),
              tail=((0, 9, 18), (-6, 9, 26), (-9, 7, 36), (-10, 5, 46)), sting=(0, 0, 1))
ANIMATIONS[10] = _series("absorb", (
    replace(_CATCH, funnel=1.6),
    replace(_CATCH, funnel=3.12, sting=(0.14, 0.67, 1)),
    replace(_CATCH, funnel=4.75, sting=(0.18, 0.75, 0.69)),
    replace(_CATCH, funnel=6.3, sting=(0.22, 0.87, 0.47)),
))


def _hold(name, poses):
    keys = _series(name, poses)
    return keys + (keys[-1],)*(7-len(keys))


# Animation 18 ends in a held two-handed thrust. Each facing has a
# separate anticipation, including the low crouch and the overhead reach.
front = _hold("charge", (
    replace(_READY, right=((-9, -6, 20), (-12, -9, 22)), left=((3, -7, 21), (-8, -9, 21)),
            palm=2, tail=((5, 8, 12), (13, 12, 16), (18, 10, 29)), sting=(-0.6, 0, 1)),
    replace(_LOW, right=((-5, -6, 15), (0, -9, 9)), left=((8, -5, 16), (4, -9, 9)), palm=2, flap=53),
    replace(_LOW, right=((-4, -6, 16), (0, -10, 11)), left=((8, -6, 16), (4, -10, 10)), palm=2,
            flap=83, tail=((-5, 8, 21), (-9, 11, 32), (-6, 10, 47), (-2, 8, 49)), sting=(1, 0, 1)),
))
rear = _hold("lift", (
    replace(_LOW, turn=(8, 21, 0), right=((-4, -6, 16), (-6, -9, 11)), left=((10, -5, 17), (9, -9, 12)),
            palm=2, tail=((3, 8, 6), (6, 7, 4), (11, 4, 13)), sting=(1, 0, 0.1)),
    replace(_READY, turn=(5, 2, 0), right=((-5, -6, 30), (-2, -9, 38)), left=((5, -6, 31), (1, -9, 38)),
            palm=2, tail=((-7, 8, 18), (-11, 10, 27), (-17, 8, 33)), sting=(-0.3, 0, -1)),
    replace(_READY, turn=(1, -3, 0), right=((-5, -6, 32), (-2, -9, 39)), left=((5, -6, 32), (1, -9, 39)),
            palm=2, tail=((-7, 8, 18), (-11, 11, 25), (-17, 9, 32)), sting=(-0.3, 0, -1)),
))
side = _hold("thrust", (
    replace(_READY, width=4, stride=9, right=((-8, 5, 21), (-6, 9, 21)), left=((6, 0, 20), (7, 6, 20)),
            tail=((0, 10, 11), (0, 17, 15), (0, 18, 29)), sting=(0, 1, 1)),
    replace(_SIDE[1], right=((-5, -9, 24), (-4, -15, 24)), left=((4, -6, 22), (3, -11, 24)), palm=2,
            arc=(), tail=((0, 11, 12), (0, 17, 15), (0, 16, 30)), sting=(0, 0, 1)),
    replace(_SIDE[1], right=((-4, -10, 25), (-3, -17, 24)), left=((4, -10, 24), (3, -17, 24)), palm=2,
            arc=(), tail=((0, 11, 12), (0, 17, 15), (0, 16, 30)), sting=(0, 0, 1)),
))
DIRECTIONS[18] = (front, rear, side, side)

# In 19 the tail strikes down, up, or straight across. In the last case
# the first three drawings face the camera before Cell returns to profile.
_BALANCE = replace(_KICK, turn=(0, 13, 0), width=4, stride=0,
                   right=((-8, -1, 22), (-5, -6, 21)), left=((9, -2, 25), (15, -3, 25)),
                   legs=(None, ((7, -3, 13), (7, 3, 9), (0.5, 0, -1))))
front = _hold("tail_sting", (
    replace(_BALANCE, tail=((-6, 7, 16), (-13, 11, 27), (-11, 9, 34), (-2, 6, 36)), sting=(1, 0, 0)),
    replace(_BALANCE, turn=(7, -7, -4), left=((8, 0, 29), (12, 0, 34)),
            tail=((-7, 7, 17), (-14, 6, 19), (-15, -5, 13), (-13, -10, 7)),
            sting=(0, -0.1, -1), arc=((-1, -7, 47), (-18, -7, 49), (-23, -8, 32), (-18, -10, 15))),
    replace(_BALANCE, right=((-8, -3, 21), (-11, -7, 16)),
            tail=((-5, 8, 17), (-13, 6, 14), (-14, -4, 12), (-12, -10, 9)), sting=(0, -0.2, -1)),
    replace(_BALANCE, left=((9, 0, 24), (14, -2, 20)), right=((-8, -2, 21), (-11, -4, 18)),
            tail=((-6, 9, 17), (-14, 10, 26), (-20, 6, 24)), sting=(0, -0.3, -1)),
))
rear = _hold("tail_rise", (
    replace(_BALANCE, tail=((-5, 9, 15), (4, 13, 25), (11, 11, 27)), sting=(0.2, 0, -1)),
    replace(_CATCH, tail=((0, 9, 18), (-6, 9, 26), (-9, 7, 36), (-10, 5, 46))),
    replace(_CATCH, tail=((-1, 9, 16), (-11, 12, 26), (-13, 10, 36), (-14, 9, 40)), sting=(0, 0, 1)),
    replace(_CATCH, tail=((-5, 9, 11), (-15, 10, 9), (-22, 10, 15), (-22, 9, 24)), sting=(0, 0, 1)),
))
whip = (
    replace(_BALANCE, turn=(2, -11, 2), right=((-8, -1, 22), (-11, -1, 18)), left=((8, -1, 20), (10, -2, 15)),
            tail=((-7, 7, 21), (-11, 10, 34), (-6, 8, 46), (9, 6, 46)), sting=(1, 0, -0.5)),
    replace(_LOW, right=((-6, -3, 19), (-11, -6, 17)), left=((10, -3, 22), (15, -4, 27)),
            tail=((-6, 7, 12), (-16, 3, 13), (-23, -4, 16), (-29, -7, 16)), sting=(-1, 0, 0),
            arc=((10, -7, 47), (0, -7, 51), (-19, -8, 39), (-24, -10, 26))),
    replace(_LOW, turn=(2, -8, 1), right=((-7, -3, 20), (-13, -4, 21)), left=((12, -1, 22), (17, -3, 19)),
            tail=((-6, 7, 12), (-14, 3, 14), (-22, -2, 16), (-27, -6, 16)), sting=(-1, 0, 0)),
)
profile = replace(_BALANCE, right=((-7, -3, 20), (-6, -7, 25)), left=((7, 1, 20), (7, 0, 15)),
                  tail=((-6, 9, 15), (-11, 5, 21), (-12, -4, 27), (-9, -12, 27)), sting=(0, -1, -0.6))
finish = _series("tail_finish", (profile,))*4
DIRECTIONS[19] = (front, rear, _series("whip_r", whip) + finish, _series("whip_l", _mirror(whip)) + finish)


def build(char_name, pose_name):
    pose = POSES[pose_name]
    return (SemiCell(pose) if isinstance(pose, SemiPose) else Cell(pose)).draw()
