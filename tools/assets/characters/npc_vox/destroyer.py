"""Destroyers (CharacterDefs 37-39) in GBA pixels, facing -Y: fist at -X, cannon at +X."""
from dataclasses import dataclass
from math import cos, dist, pi, sin

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box


@dataclass(frozen=True)
class Pose:
    # Feet are (forward travel, lift). Arms are (elbow, wrist) relative
    # to the shell, so the two weapons can follow independent paths.
    feet: tuple = ((0, 0), (0, 0))
    fist: tuple = ((-24, 1, 34), (-21, -6, 26))
    cannon: tuple = ((24, 1, 34), (23, -6, 26))
    drop: float = 0
    shift: float = 0
    lean: float = 0
    curl: float = 22
    flick: float = 0
    jaw: float = 0
    dark: bool = False
    streaks: bool = False
    echo: bool = False


POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(flick=4, jaw=1.15, fist=((-24, 1, 34), (-18, -9, 29)),
                   cannon=((24, 1, 34), (24, -3, 24))),
    "walk_0": Pose(feet=((-5.8, 6), (2, 0)), shift=1, curl=12,
                   fist=((-24, 1, 34), (-21, -8, 25)), cannon=((23, 3, 35), (24, 4, 24))),
    "walk_1": Pose(feet=((11.5, 0), (-10, 1)), drop=2, curl=6, lean=1.5,
                   fist=((-24, 5, 33), (-22, 8, 23)), cannon=((23, -4, 34), (20, -14, 30))),
    "walk_2": Pose(feet=((2, 0), (-5.8, 6)), shift=-1, curl=-10,
                   fist=((-23, 3, 35), (-23, 4, 24)), cannon=((24, 1, 34), (22, -9, 26))),
    "walk_3": Pose(feet=((-10, 1), (11.5, 0)), drop=2, curl=-6, lean=1.5,
                   fist=((-23, -4, 34), (-18, -14, 30)), cannon=((24, 5, 33), (22, 8, 23))),
    "hurt_0": Pose(drop=2, lean=-1, curl=17, dark=True, jaw=-0.6),
    "hurt_1": Pose(feet=((0, 0), (-3, 3)), shift=-2, drop=4.2, lean=-3.6, curl=3, dark=True, jaw=-1.9,
                   fist=((-23, 5, 33), (-24, 6, 23)), cannon=((25, 4, 34), (24, 5, 24))),
    "hurt_2": Pose(drop=2.2, lean=-1.4, shift=0.8, curl=14, dark=True, jaw=-0.7),
    "hurt_3": Pose(),
    "punch_r_0": Pose(feet=((3, 0), (-5, 0)), curl=21, jaw=1,
                      fist=((-27, 3, 38), (-23, 7, 48)), cannon=((23, 0, 34), (22, -6, 26))),
    "punch_r_1": Pose(feet=((7, 0), (-7, 0)), drop=2.3, lean=2, shift=1.5, curl=4, streaks=True,
                      fist=((-16, -11, 28), (-9, -21, 21)), cannon=((24, 5, 35), (27, 8, 29))),
    "punch_r_2": Pose(feet=((8, 0), (-7, 0)), drop=3.1, lean=3, shift=3, curl=-17, echo=True,
                      fist=((-13, -11, 24), (-5, -20, 17)), cannon=((23, 5, 35), (25, 8, 29))),
    "punch_r_3": Pose(feet=((6, 0), (-6, 0)), drop=2, lean=2.3, shift=2, curl=-12,
                      fist=((-15, -10, 25), (-7, -19, 20)), cannon=((23, 5, 35), (25, 8, 29))),
    "punch_l_0": Pose(feet=((0, 0), (-4, 5)), shift=-1.5, curl=-20,
                      fist=((-24, -1, 31), (-17, -8, 26)), cannon=((22, 4, 37), (25, -5, 33))),
    "punch_l_1": Pose(feet=((-7, 0), (8, 0)), drop=2, lean=1.8, shift=-1, curl=12,
                      fist=((-26, 4, 33), (-25, 5, 23)), cannon=((20, -6, 28), (20, -17, 28))),
    "punch_l_2": Pose(feet=((-7, 0), (8, 0)), drop=1, lean=-0.5, shift=-2, curl=24,
                      fist=((-25, 4, 34), (-27, 4, 24)), cannon=((20, -3, 28), (20, -14, 29))),
    "punch_l_3": Pose(feet=((-7, 0), (8, 0)), drop=2, lean=1.8, shift=-1, curl=26,
                      fist=((-26, 4, 33), (-25, 5, 23)), cannon=((20, -6, 28), (20, -17, 28))),
}


class Chassis(Volume):
    """Shade each part only in its bounding box. The whip alone spans 60 px."""

    def __init__(self, spec, pose):
        self.pose = pose
        super().__init__((136, 152, 144))
        if spec["body"] == "gold":
            self.metal = ramp("FIRE_HI", "FIRE_MID", "AMBER_SH", "AMBER_DEEP")
            self.light = ramp("FIRE_HI", "AMBER_HI", "FIRE_MID", "AMBER_SH")
            self.dark = ramp("AMBER_HI", "AMBER_SH", "AMBER_DEEP", "RED_SH")
        else:
            self.metal = ramp("NG_1", "NG_3", "NG_4", "NG_6")
            self.light = ramp("WHITE_HI", "NG_1", "NG_2", "NG_4")
            self.dark = ramp("NG_3", "NG_4", "NG_5", "NG_6")
        self.shell = (ramp("GREEN_HI", "GREEN_MID", "GREEN_SH", "GREEN_DEEP")
                      if spec["dome"] == "shell_green" else ramp("RED_HI", "RED_MID", "RED_SH", "RED_DEEP"))

    def local(self, x, y, z):
        p = self.pose
        return x + p.shift, y - p.lean * (z - 16) / 22, z - p.drop

    def legs(self):
        for side, (forward, lift) in zip((-1, 1), self.pose.feet, strict=True):
            hip = self.local(5.5 * side, 2, 16.8)
            knee = (side * (10.4 - 0.55 * lift), -3 - forward * 0.6, 11.6 + lift - self.pose.drop * 0.75)
            ax, ay = side * (14.3 - 0.88 * lift), 1.8 - forward
            ankle = (ax, ay, 4.3 + lift)
            self.bar(hip, knee, 1.48, self.metal)
            self.oval(hip, (2.6, 2.5, 2.45), self.dark)
            self.oval(knee, (2.65, 2.6, 2.7), self.dark)
            self.bar(knee, ankle, 3.35, self.metal, 4.2)
            self.bar((knee[0], knee[1] - 1.1, knee[2]), (ax, ay - 2.4, lift + 5), 2.55, self.light, 3)
            # Wide, flared sole with a toe fin, circular ankle bolt and raised heel.
            col, x, y, z = self.region((ax, ay, 3 + lift), (10, 12, 6))
            u, v = side * (x - ax), y - ay
            along, cross = 0.73 * u - 0.68 * v, 0.68 * u + 0.73 * v
            h = z - lift
            sole = sd_round_box(cross, along, h, 0, 0.5, 0.83, 4.45, 9.15, 0.83, 0.72)
            sole = np.maximum(sole, np.abs(cross) + np.abs(along) * 0.4 - 6.15)
            self.paint(col, sole, self.dark)
            shoe = sd_round_box(cross, along, h, 0, 0, 1.85, 4.12, 7.6, 1.28, 1.1)
            shoe = np.maximum(shoe, np.abs(cross) + np.abs(along) * 0.5 - 5.3)
            self.paint(col, shoe, self.metal)
            fin = sd_capsule(cross, along, h, 0, 2, 3, 0, 8.4, 6.4, 2.95, 0.58)
            self.paint(col, fin, self.metal)
            self.oval((ax - side*5, ay - 1, lift + 3.15), (1.72, 1.75, 1.69), self.light)
            self.oval((ax - side*5, ay - 2.44, lift + 3.15), (0.73, 0.47, 0.72), P["HAIR_BASE"])

    def trunk(self):
        # Nested ribs narrow to the coloured pelvis. The shoulder bearings
        # stay visible as rings even with the arm fully extended.
        self.oval(self.local(0, 2, 18), (8.5, 8.7, 4.7), self.shell)
        self.oval(self.local(0, 1, 24), (10.1, 9.8, 7.2), self.dark)
        for i in range(5):
            z = 19.4 + 2.52 * i
            w = 8.6 + 1.5 * i
            self.oval(self.local(0, 1, z), (w, 1.04 * w, 1.84), self.metal)
        self.oval(self.local(0, -3.2, 16.65), (5.82, 5.05, 2.95), self.shell)
        cx, cy, cz = self.local(0, 3, 40.1)
        col, x, y, z = self.region((cx, cy, cz), (17, 17, 20))
        u, v, h = x - cx, y - cy, z - cz
        d = sd_ellipsoid(u * (1 + 0.011 * h), v, h, 0, 0, 0, 16.32, 14.5, 18.45)
        d = np.maximum(d, 30 - 0.47 * (v + 12) - (h + 40.1))
        seam = np.abs(h - 8.6 + 0.52 * v)
        color = shade(d, self.shell, t=(0.59, 0.01, -0.53))
        color = np.where((v > 0) & (h > -11) & (seam > 0.6) & (color == self.shell[2]), self.shell[1], color)
        self.paint(col, d, np.where(seam < 0.55, self.shell[3], color))
        self.oval(self.local(0, 2, 58.8), (2, 2.1, 1.7), self.metal)
        for side in (-1, 1):
            self.oval(self.local(side * 14, 0, 37), (3.45, 10.1, 10.1), self.dark)
            self.oval(self.local(side * 15, 0, 37), (3.55, 6.7, 6.7), self.shell)
            for i in range(12):
                a = pi * i / 6
                self.oval(self.local(side * 16, 8.55 * cos(a), 37 + 8.55 * sin(a)), (3.1, 2.88, 2.88), self.metal)
            self.oval(self.local(side * 18, 0, 37), (2.5, 3.35, 3.35), self.dark)

    def head(self):
        p = self.pose
        cx, cy, cz = self.local(0, -17.5, 43.5)
        self.bar(self.local(0, -6, 40), (cx, cy, cz), 2.2, self.dark)
        self.bar(self.local(0, -10, 41), (cx, cy, cz), 1.7, self.metal)
        col, x, y, z = self.region((cx, cy + 6, cz + 5), (10, 15, 20))
        u, v, h = x - cx, y - cy, z - cz
        ax = np.abs(u)
        # A swept metal plate stands clear of the shell in profile. The
        # crest is wider at the temples and carries the smaller skull emblem.
        h = h * 1.17
        depth = v - 0.54 * h
        blade = sd_round_box(u * (1 + 0.022*h), depth, h, 0, 0, 10.5, 7.25, 2.85, 11.6, 2.3)
        blade = np.maximum(blade, ax + 0.59 * h - 14.15)
        plate = shade(blade, self.light, t=(0.78, 0.12, -0.55))
        plate = np.where((depth < -1) & (ax > 6.65 - h * 0.12), self.dark[1], plate)
        plate = np.where((depth > 0) & (h > 4) & (h < 13), self.shell[1], plate)
        emblem = (depth < -1.65) & (ax < 4)
        bones = (np.abs(ax - np.abs(h - 7.9) * 1.25) < 0.72) & (ax < 3.4)
        face = (u / 3.2)**2 + ((h - 13.8) / 2.5)**2 < 1
        badge = face | ((ax < 1.75) & (h > 10.6) & (h < 12.6)) | bones
        rim = ((u / 3.7)**2 + ((h - 13.8) / 3.05)**2 < 1) | (
            (np.abs(ax - np.abs(h - 7.9) * 1.25) < 1.42) & (ax < 3.85))
        plate = np.where(emblem & rim, self.dark[2], plate)
        plate = np.where(emblem & badge, P["WHITE_HI"], plate)
        plate = np.where(emblem & face & (np.abs(ax - 1.28) < 0.72) & (np.abs(h - 13.72) < 1.1), P["HAIR_DEEP"], plate)
        self.paint(col, blade, plate)

        h = z - cz
        skull = sd_round_box(u, v, h, 0, -0.3, -0.25, 7.25, 5.0, 4.55, 4.4)
        skull = np.maximum(skull, ax - 7.55 - 0.76 * np.minimum(h + 1, 0))
        color = shade(skull, self.light)
        # Follow the rounded temple, using a single socket per side.
        sockets = ((ax - 3.34) / 3.0)**2 + ((h - 0.42) / 2.66)**2 <= 1
        color = np.where(sockets & (v < -2.6), P["HAIR_DEEP"], color)
        if not p.dark:
            eye = (np.abs(ax - 2.3) < 1.04) & (np.abs(h + 0.07) < 0.97)
            color = np.where(eye & (v < -3), P["EYE_GLOW_RED"], color)
        self.paint(col, skull, color)
        # Recessed pivot on the side of each cheek.
        for side in (-1, 1):
            self.oval((cx + side*7.01, cy - 0.28, cz + 0.1), (0.46, 1.08, 1.08), self.dark[2])
        muzzle = sd_round_box(u, v, h, 0, -3.2, -3.7, 4.6, 3.2, 2.45, 1.65)
        nose = (ax < (0.9 - 0.46 * (h + 3.5))) & (np.abs(h + 3.6) < 1.02) & (v < -5.3)
        self.paint(col, muzzle, np.where(nose, P["HAIR_DEEP"], shade(muzzle, self.light)))
        # Profile has a gap below the cheek and two vertical jaw hinges.
        for side in (-1, 1):
            self.bar((cx + side*4, cy + 0.7, cz - 2), (cx + side*3, cy + 0.4, cz - 10 - p.jaw), 1.18, self.metal)
        self.bar((cx - 3, cy, cz - 10 - p.jaw), (cx + 3, cy, cz - 10 - p.jaw), 1.16, self.metal)
        self.paint(col, sd_round_box(u, v, h, 0, -2.6, -8, 4.25, 1.45, 2.7 + p.jaw, 0.6), P["HAIR_DEEP"])
        for dx in (-3, 0, 3):
            self.paint(col, sd_round_box(u, v, h, dx, -4.7, -6.45, 0.89, 0.8, 1.13, 0.4), self.light)
            self.paint(col, sd_round_box(u, v, h, dx, -3.9, -10 - p.jaw, 0.89, 1.12, 1.04, 0.4), self.light)
        self.paint(col, sd_round_box(u, v, h, 0, -2.15, -11.2 - p.jaw, 4.42, 2.99, 0.99, 0.7), self.metal)

    def tail(self):
        # The heavy links start at the pelvis, taper to a cable and curl
        # out past the shoulder. The walk swings the cable across the back.
        curl = self.pose.curl
        side = 1 if curl >= 0 else -1
        root = self.local(0, 7, 17)
        apex = self.local(curl, 22, 54)
        tip = self.local(curl + side * 0.9, 22, 39)
        sections = (
            (root, self.local(2, 33, 11), self.local(curl * 0.36, 14, 30), self.local(curl * 0.66, 17, 44), 2.45, 1),
            (self.local(curl * 0.66, 17, 44), self.local(curl * 0.7, 17, 51), self.local(curl - side*5, 18, 54), apex, 1, 0.8),
            (apex, self.local(curl + side*10, 28, 54), self.local(curl + side*9, 32, 41), tip, 0.8, 0.49),
        )
        for start, a, b, stop, r0, r1 in sections:
            prev = start
            count = 18 if r0 > 2 else 12
            for i in range(1, count + 1):
                t = i / count
                u = 1 - t
                pos = tuple(u**3 * w + 3*u*u*t*x + 3*u*t*t*y + t**3*z
                            for w, x, y, z in zip(start, a, b, stop, strict=True))
                # Flex the free end only. Moving the arch at idle changes
                # the orbit preview's fit and makes the shell appear to pulse.
                if stop == tip and t > 0.5:
                    flick = self.pose.flick * (2*t - 1)**2
                    pos = (pos[0] - side*flick, pos[1], pos[2] + flick * (4*t - 3))
                r = u * r0 + t * r1
                self.bar(prev, pos, r * 0.91, self.dark)
                self.oval(pos, (r, r, r), self.metal)
                prev = pos
        self.oval(prev, (1.3, 1.32, 1.35), self.dark)

    def nozzle(self, elbow, wrist):
        # The bore runs along the forearm, so its opening faces the ground
        # at rest and the flame sprite when the arm levels out.
        axis = np.subtract(wrist, elbow) / dist(wrist, elbow)
        col, x, y, z = self.region(wrist, (10, 10, 10))
        dx, dy, dz = x - wrist[0], y - wrist[1], z - wrist[2]
        t = axis[0]*dx + axis[1]*dy + axis[2]*dz
        radius = np.sqrt(np.maximum(dx**2 + dy**2 + dz**2 - t**2, 0))
        collar = np.maximum(radius - 3.42, np.abs(t - 3.55) - 1.14)
        self.paint(col, collar, self.dark)
        barrel = np.maximum(radius - 2.64, np.abs(t - 5.1) - 1.45)
        lip = np.maximum(radius - 3.06, np.abs(t - 6.46) - 0.68)
        self.paint(col, barrel, self.metal)
        self.paint(col, lip, self.light)
        bore = (t > 4) & (t <= 7.14) & (radius < 2.46)
        col[bore & (col != 0)] = P["HAIR_DEEP"]
        col[bore & (t > 4.65) & (radius < 2.03)] = 0

    def gauntlet(self, elbow, wrist, cannon, echo=False):
        def along(t):
            return tuple(a + (b - a) * t for a, b in zip(elbow, wrist, strict=True))

        metal = self.dark if echo else self.metal
        self.bar(elbow, wrist, 3.86, metal, 4.65)
        self.bar(along(0.82), along(0.87), 4.72, self.dark)
        self.bar(along(0.9), wrist, 4.45, metal)
        self.bar(along(0.06), along(0.64), 4.09, self.light if not echo else metal, 4.55)
        if cannon:
            self.nozzle(elbow, wrist)
        else:
            hand = along(1 + 2.3 / dist(elbow, wrist))
            self.oval(hand, (4.25, 3.7, 3.6), metal)
            for dx in (-2.85, -0.95, 0.95, 2.85):
                self.bar((hand[0]+dx, hand[1]-2.45, hand[2]+0.65),
                         (hand[0]+dx, hand[1]-2.85, hand[2]-1.28), 1.04, metal)
            self.oval((hand[0]+3.3, hand[1]-1, hand[2]+1.6), (1.6, 2, 1.55), metal)

    def arms(self):
        p = self.pose
        for side, (elbow, wrist) in zip((-1, 1), (p.fist, p.cannon), strict=True):
            hub = self.local(18 * side, 0, 37)
            e, w = self.local(*elbow), self.local(*wrist)
            self.bar(hub, e, 1.76, self.metal)
            self.oval(e, (2.9, 2.9, 2.9), self.dark)
            if p.echo and side < 0:
                self.gauntlet(self.local(-15, -12, 29), self.local(-11, -21, 21), False, echo=True)
            self.gauntlet(e, w, side > 0)
        if p.streaks:
            for offset in (-2.45, 0, 2.45):
                self.bar(self.local(-24 + offset, -6, 40 + offset), self.local(-8 + offset, -24, 18 + offset),
                         0.51, P["WHITE_HI"], 0.7)


def build_destroyer(spec, pose_name):
    mech = Chassis(spec, POSES[pose_name])
    mech.legs()
    mech.trunk()
    mech.tail()
    mech.head()
    mech.arms()
    return clean_isolated(mech.col)
