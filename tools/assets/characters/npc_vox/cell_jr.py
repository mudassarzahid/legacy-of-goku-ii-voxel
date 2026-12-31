"""Cell Jr. (CharacterDef 31), in field pixels (2 voxels/px), facing -Y."""
from dataclasses import dataclass, replace
import math

import numpy as np

from npc_vox.spots import spots
from npc_vox.cell_semi import _path, _unit
from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box, smin

SHELL = ramp("CB_HI", "AZURE_MID", "CB_MID", "CB_SH")
SUIT = RAMPS["navy"]
GOLD = ramp("ARC_GOLD", "HAT_MID", "A16_MID", "A16_SH")
GLOVE = ramp("WHITE_HI", "NG_1", "NG_2", "NG_3")
FACE = ramp("WHITE_HI", "WHITE_MID", "NG_2", "NG_3")
SPOT_DARK = P["NAVY_SH"]
LIGHT = (0.0, -0.22, 0.97)  # symmetric in X so yaw 90/270 shade identically


@dataclass(frozen=True)
class Pose:
    hip: tuple = (0.0, 0.0, 5.8)
    turn: tuple = (2.0, 0.0, 0.0)
    look: tuple = (-2.0, 0.0, 0.0)
    right: tuple = ((-5.2, -1.6, 8.2), (-5.4, -2.5, 7.0))
    left: tuple = ((5.2, 1.0, 8.2), (5.4, 2.0, 7.0))
    legs: tuple = (None, None)
    width: float = 2.45
    stride: float = 1.05
    wing: tuple = (0.0, 0.0)
    arc: tuple = ()
    arc_r: float = 1.0
    expr: str = "grin"


def _shell(d, u, v, h, seed, *, project=False):
    base = shade(d, SHELL, t=(0.74, 0.12, -0.60), light=LIGHT, curv_k=0.28)
    su, sv, sh = u, v, h
    if project:
        # Project onto a fixed radius so every surface face cuts through crisp 2-3 voxel spots.
        inv = 5.0 / np.maximum(np.sqrt(u * u + v * v + (h - 1.2) ** 2), 1e-3)
        su, sv, sh = u * inv, v * inv, (h - 1.2) * inv
    dark = spots(su, sv, sh, 1.54, 0.50, 0.52, seed)
    deep = spots(su, sv, sh, 1.52, 0.46, 0.36, seed + 17.0)
    light = spots(su, sv, sh, 1.48, 0.56, 0.60, seed + 37.0)
    c = np.where(light, P["CB_HI"], base)
    c = np.where(light & spots(su, sv, sh, 1.62, 0.56, 0.85, seed + 53.0), P["SKY_HI"], c)
    c = np.where(deep, P["JEAN_DEEP"], c)
    return np.where(dark, SPOT_DARK, c)


def _crop_symmetric(col):
    col = clean_isolated(col)
    occ = col != 0
    if not occ.any():
        return col
    _, sy, sx = col.shape
    xs = np.flatnonzero(occ.any(axis=(0, 1)))
    ys = np.flatnonzero(occ.any(axis=(0, 2)))
    zs = np.flatnonzero(occ.any(axis=(1, 2)))
    kx = int(math.ceil(max(sx / 2.0 - xs[0], xs[-1] + 1 - sx / 2.0))) + 1
    ky = int(math.ceil(max(sy / 2.0 - ys[0], ys[-1] + 1 - sy / 2.0))) + 1
    x0, y0 = max(0, sx // 2 - kx), max(0, sy // 2 - ky)
    return np.ascontiguousarray(col[: zs[-1] + 2, y0: y0 + 2 * min(ky, sy // 2), x0: x0 + 2 * min(kx, sx // 2)])


class CellJr(Volume):
    def __init__(self, pose):
        super().__init__((76, 84, 84))
        self.p = pose

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z - 5.8), self.p.turn))

    def head(self):
        p = self.p
        center = self.body(0.0, -0.15, 15.65)
        col, x, y, z = self.region(center, (7.6, 7.6, 8.4))
        u, v, h = _inv_transform(x, y, z, center, p.look, (0.0, 0.0, 0.0))
        a = np.abs(u)

        # Oval skull under two fins: wide at the root, closing to one tip behind the crown.
        skull = sd_ellipsoid(u, v, h, 0.0, 0.20, 1.35, 5.25, 4.55, 4.45)
        fin_front = sd_capsule(a, v, h, 3.00, -1.45, 2.30, 3.25, 0.75, 5.95, 1.95, 0.80)
        fin_back = sd_capsule(a, v, h, 3.00, 1.75, 2.00, 3.25, 1.30, 5.95, 1.95, 0.80)
        crest = smin(fin_front, fin_back, 0.55)
        helmet = smin(skull, crest, 0.70)
        valley = sd_ellipsoid(u, v, h, 0.0, 0.65, 6.35, 2.30, 5.80, 2.45)
        helmet = np.maximum(helmet, -valley)
        # Lift helmet above the front/side face so the lower third reads cleanly in profile.
        face_cut = sd_ellipsoid(u, v, h, 0.0, -2.00, -2.55, 5.60, 3.30, 1.80)
        helmet = np.maximum(helmet, -face_cut)
        brow = sd_capsule(a, v, h, 0.0, -3.85, -1.20, 3.85, -2.15, -0.55, 0.56, 0.70)
        helmet = smin(helmet, brow, 0.52)

        # Curved lower face wrapping cleanly around the front corner to eye-height flanges.
        jaw = sd_ellipsoid(u, v, h, 0.0, -0.60, -2.55, 4.25, 3.70, 2.25)
        chin = sd_ellipsoid(u, v, h, 0.0, -2.25, -4.35, 2.25, 2.05, 1.25)
        flange = sd_round_box(a, v, h, 3.75, 0.10, -2.10, 0.78, 1.05, 1.65, 0.42)
        lower = smin(smin(jaw, chin, 0.50), flange, 0.35)
        full_d = smin(helmet, lower, 0.32)

        paint = _shell(full_d, u, v, h, 19.0, project=True)
        gold_c = shade(full_d, GOLD, t=(0.52, 0.02, -0.50), light=LIGHT, curv_k=0.32)
        face_c = shade(full_d, FACE, t=(0.45, -0.04, -0.50), light=LIGHT)

        # Azimuth angle around the curved face center ensures one continuous eye turns the corner.
        theta = np.arctan2(a, -(v + 0.35))
        in_face_z = (h < -0.80 + 0.14 * theta) & (h > -3.85 + 0.10 * theta)
        paint = np.where(in_face_z & (theta < 1.25), face_c, paint)

        # Magenta cheek stripe behind the sclera, then yellow flange at eye-to-cheek height.
        stripe = (theta >= 0.98) & (theta <= 1.28) & (h < -0.65) & (h > -3.90)
        paint = np.where(stripe, P["CP_SH"], paint)
        flange_mask = (theta > 1.26) & (theta < 1.92) & (h < -0.55) & (h > -3.95) & (a > 2.85)
        chin_mask = (h < -3.56 + 0.10 * a) & (theta < 1.48)
        paint = np.where(flange_mask | chin_mask, gold_c, paint)
        paint = np.where((h < -3.98) & (h > -5.15) & (theta < 0.28) & (v < -2.6), P["SSJ_HI_B"], paint)

        # Blue nose bridge dipping between the eyes.
        paint = np.where((theta < 0.22) & (h >= -1.95) & (h <= -0.65), P["CB_MID"], paint)

        # Single continuous eye per side turning around the front corner (never a second temple eye).
        eye_band = (theta >= 0.22) & (theta <= 0.99)
        brow_h = -1.25 + 0.34 * (theta - 0.24)
        if p.expr == "blink":
            lid = -2.18 + 0.35 * (theta - 0.58) ** 2
            paint = np.where(eye_band & (h > lid - 0.55) & (h < lid + 0.55), P["NG_2"], paint)
            paint = np.where(eye_band & (np.abs(h - lid) < 0.28), P["NG_3"], paint)
        else:
            eye = eye_band & (h >= -2.96) & (h <= brow_h)
            paint = np.where(eye, P["EYE_WHITE"], paint)
            paint = np.where(eye & (theta < 0.70) & (h < -2.02), P["PINK_MID"], paint)
            paint = np.where(eye & (theta < 0.65) & (h >= -2.10), P["EYE_PUPIL"], paint)
            paint = np.where(eye & (theta >= 0.65) & (h > brow_h - 0.25), P["EYE_PUPIL"], paint)
        paint = np.where(eye_band & (np.abs(h - (brow_h + 0.16)) < 0.20), P["NAVY_DEEP"], paint)

        mouth_band = (theta < 0.54) & (v < -2.4)
        if p.expr == "snarl":
            mouth = mouth_band & (((theta / 0.45) ** 2 + ((h + 3.24) / 0.44) ** 2) <= 1.0)
            paint = np.where(mouth, P["SHOUT_IN"], paint)
            paint = np.where(mouth & (h > -3.12), P["EYE_WHITE"], paint)
        else:
            curve = -3.22 + 0.42 * theta * theta
            paint = np.where(mouth_band & (theta < 0.46) & (np.abs(h - curve) < 0.19), P["CP_DEEP"], paint)
            if p.expr == "blink":
                teeth = mouth_band & (theta < 0.34) & (h > curve - 0.08) & (h < curve + 0.28)
                paint = np.where(teeth, P["EYE_WHITE"], paint)
        self.paint(col, full_d, paint)

        # Dark navy crown dome nestled inside the crest valley without dipping down the nape.
        dome = sd_ellipsoid(u, v, h, 0.0, 0.35, 2.25, 2.55, 4.35, 3.00)
        dome = np.maximum(dome, a - 2.25 - 0.12 * (h - 2.2))
        dome = np.maximum(dome, 1.45 + 0.55 * a + 0.30 * np.maximum(v, 0.0) - h)
        dome = np.maximum(dome, h - 4.85)
        dome_c = shade(dome, SUIT, t=(0.55, 0.06, -0.50), light=LIGHT)
        sheen = (h > 3.15) & (h < 4.30) & (a < 1.55) & (v < 2.8) & (v > -3.4)
        self.paint(col, dome, np.where(sheen, P["FW_2"], dome_c))

    def torso(self):
        at = self.body
        center = at(0.0, 0.0, 8.2)
        col, x, y, z = self.region(center, (6.0, 5.2, 5.5))
        u, v, h = _inv_transform(x, y, z, center, self.p.turn, (0.0, 0.0, 8.2))
        a = np.abs(u)
        body_d = smin(
            smin(sd_ellipsoid(u, v, h, 0.0, 0.0, 9.15, 3.40, 2.45, 2.20),
                 sd_ellipsoid(u, v, h, 0.0, 0.05, 6.75, 2.70, 2.12, 1.95), 0.85),
            sd_ellipsoid(u, v, h, 0.0, 0.0, 5.65, 2.70, 2.08, 1.38), 0.65,
        )
        tc = _shell(body_d, u, v, h, 5.0)
        suit_c = shade(body_d, SUIT, t=(0.52, 0.04, -0.50), light=LIGHT)
        dark = ((h > 9.50 - 0.18 * a) | ((v < -1.0) & (a < 1.95) & (h > 7.80) & (h < 8.55))
                | ((a > 1.78) & (h < 7.65) & (h > 5.45)) | ((v > 0.85) & (h > 6.8)))
        self.paint(col, body_d, np.where(dark, suit_c, tc))
        self.bar(at(0.0, -0.1, 9.8), at(0.0, -0.15, 11.7), 1.35, SUIT, 1.25)
        for side in (-1, 1):
            self.oval(at(side * 3.35, 0.0, 9.7), (1.35, 1.48, 1.15), SUIT)

    def wings(self):
        # Twin flared wing panels hanging to shin height, widest at the hem with a clean V-split.
        spread, lift = self.p.wing
        at = self.body
        center = at(0.0, 2.8, 6.4 + lift * 0.4)
        col, x, y, z = self.region(center, (7.0 + abs(spread), 4.0, 5.8 + abs(lift)))
        u, v, h = _inv_transform(x, y, z, center, self.p.turn, (0.0, 2.8, 6.4 + lift * 0.4))
        top, bot = 10.2, 2.25 + lift * 0.6
        t = np.clip((top - h) / max(top - bot, 1e-3), 0.0, 1.0)
        for side in (-1, 1):
            su = side * u
            outer = 2.40 + (3.00 + spread) * t ** 0.72
            inner = 0.28 + 1.95 * t ** 1.15
            hem = bot + 0.65 * np.clip((outer - su) / np.maximum(outer - inner, 1e-3), 0.0, 1.0) ** 2
            plane = 1.75 + (1.75 + 0.35 * lift) * t - 0.04 * np.maximum(su - 1.5, 0.0) ** 2
            d_slab = np.abs(v - plane) - 0.52
            edge = np.minimum(np.minimum(su - inner, outer - su), np.minimum(top - h, h - hem))
            w_d = np.maximum(d_slab, -edge * 0.85)
            w_d = np.maximum(w_d, -(z - 0.85))
            wc = shade(w_d, SUIT, t=(0.55, 0.06, -0.50), light=LIGHT)
            blue_spots = spots(u, v, h, 1.60, 0.54, 0.48, 29.0) & (h > bot + 0.6) & (h < top - 0.4)
            wc = np.where(blue_spots, P["CB_MID"], wc)
            wc = np.where(blue_spots & spots(u, v, h, 1.70, 0.48, 0.45, 41.0), P["AZURE_MID"], wc)
            self.paint(col, w_d, wc)

    def arm(self, side, joints):
        elbow, hand = map(np.array, joints)
        shoulder = self.body(side * 3.35, 0.0, 9.45)
        for a_pt, b_pt, r0, r1, seed in ((shoulder, elbow, 1.14, 0.98, 43.0), (elbow, hand, 0.98, 0.86, 47.0)):
            c, x, y, z = self.region((a_pt + b_pt) * 0.5, np.abs(a_pt - b_pt) * 0.5 + 1.6)
            d = sd_capsule(x, y, z, *a_pt, *b_pt, r0, r1)
            self.paint(c, d, _shell(d, x, y, z, seed))
        self.bar(shoulder, shoulder + 0.40 * (elbow - shoulder), 1.18, SUIT, 1.06)
        along = _unit(hand - elbow)
        self.bar(hand - 0.72 * along, hand - 0.22 * along, 0.94, SUIT)
        self.oval(hand, (1.12, 1.12, 1.08), GLOVE)
        self.oval(hand + (-side * 0.62, -0.52, 0.24), (0.55, 0.52, 0.55), GLOVE)

    def leg(self, side, targets):
        p = self.p
        hip = self.body(side * 1.75, 0.0, 5.7)
        if targets is None:
            y = side * p.stride
            ankle = np.array((side * p.width, y, 1.65))
            knee = np.array((side * (p.width * 0.92 + (5.8 - p.hip[2]) * 0.35),
                             y * 0.55 - 0.45 - (5.8 - p.hip[2]) * 0.5, max(2.6, p.hip[2] * 0.63)))
            toes, grounded = (side * 0.28, -1.0, 0.0), True
        else:
            knee, ankle, toes = map(np.array, targets)
            grounded = ankle[2] <= 1.85

        c_th, x, y, z = self.region((hip + knee) * 0.5, np.abs(hip - knee) * 0.5 + 1.8)
        d_th = sd_capsule(x, y, z, *hip, *knee, 1.32, 1.12)
        self.paint(c_th, d_th, _shell(d_th, x, y, z, 31.0))
        self.bar(knee, ankle, 1.12, SUIT, 0.96)

        aim = _unit(np.asarray(toes, dtype=float))
        heel = ankle + ((0.0, 0.35, -0.75) if grounded else -0.45 * aim)
        tip = heel + 2.45 * aim
        c_f, x, y, z = self.region((heel + tip) * 0.5, (3.2, 3.2, 2.4))
        d_f = smin(sd_ellipsoid(x, y, z, *heel, 1.18, 1.25, 0.92),
                   sd_capsule(x, y, z, *heel, *tip, 1.08, 0.68), 0.35)
        if grounded:
            d_f = np.maximum(d_f, -z)
        proj = (x - heel[0]) * aim[0] + (y - heel[1]) * aim[1] + (z - heel[2]) * aim[2]
        fc = shade(d_f, SUIT, t=(0.50, 0.04, -0.48), light=LIGHT)
        toe_c = shade(d_f, GOLD, t=(0.48, 0.0, -0.48), light=LIGHT)
        fc = np.where((proj > 0.72) & (z < (1.45 if grounded else ankle[2] + 1.2)), toe_c, fc)
        if grounded:
            fc = np.where(z < 0.35, P["NAVY_DEEP"], fc)
        self.paint(c_f, d_f, fc)

    def sweep(self):
        if not self.p.arc:
            return
        pts = _path(self.p.arc)
        for i, (a, b) in enumerate(zip(pts[:-1], pts[1:], strict=True)):
            t = i / max(1, len(pts) - 1)
            self.bar(a, b, (0.24 + 0.34 * (4.0 * t * (1.0 - t)) ** 1.35) * self.p.arc_r, P["WHITE_HI"])

    def draw(self):
        for side, leg, arm in zip((-1, 1), self.p.legs, (self.p.right, self.p.left), strict=True):
            self.leg(side, leg)
            self.arm(side, arm)
        self.wings()
        self.torso()
        self.head()
        self.sweep()
        return _crop_symmetric(self.col)


def _flip(pt):
    return (-pt[0], pt[1], pt[2])


def _mirror(pose):
    # Mirror limb targets rather than the finished volume so carapace spots stay fixed.
    legs = tuple(None if leg is None else tuple(_flip(v) for v in leg) for leg in (pose.legs[1], pose.legs[0]))
    return replace(
        pose, hip=_flip(pose.hip), turn=(pose.turn[0], -pose.turn[1], -pose.turn[2]),
        look=(pose.look[0], -pose.look[1], -pose.look[2]),
        right=tuple(_flip(v) for v in pose.left), left=tuple(_flip(v) for v in pose.right),
        legs=legs, stride=-pose.stride, arc=tuple(_flip(v) for v in pose.arc),
    )


# Idle keeps identical silhouette bounds and radius across both frames to avoid preview zoom.
_IDLE_0 = Pose()
_IDLE_1 = Pose(turn=(2.0, 0.0, 0.0), look=(-2.0, -3.0, 2.0), wing=(-0.15, 0.25), expr="blink",
               right=((-5.1, -1.7, 8.5), (-5.3, -2.5, 7.5)), left=((5.1, 1.1, 8.5), (5.3, 2.0, 7.5)))

_WALK_PASS = Pose(hip=(0.2, 0.0, 6.45), turn=(4.0, -6.0, -2.0), look=(-2.0, -2.0, 1.0), width=2.0, stride=0.0,
                  legs=(((-1.8, 0.7, 4.3), (-1.9, 2.5, 2.9), (0.0, 0.75, -0.65)), None),
                  right=((-4.9, 0.6, 8.7), (-5.0, 0.9, 7.2)), left=((4.9, -0.7, 8.8), (4.9, -1.2, 7.5)),
                  wing=(0.22, 0.30))
_WALK_STRIDE = Pose(hip=(0.0, 0.0, 5.45), turn=(9.0, 15.0, 3.0), look=(-3.0, 5.0, -2.0), width=2.1, stride=3.2,
                    legs=(((-2.1, -2.1, 3.7), (-2.1, -3.3, 1.65), (-0.1, -1.0, 0.0)),
                          ((1.8, 2.1, 3.8), (1.9, 4.1, 2.35), (0.0, 0.85, -0.52))),
                    right=((-4.7, 2.5, 7.8), (-4.6, 4.5, 6.9)), left=((4.6, -2.8, 8.3), (4.1, -5.4, 8.1)),
                    wing=(0.45, 0.65))

_LOW = (
    Pose(hip=(0.0, 0.0, 6.1), turn=(-4.0, -24.0, 4.0), look=(-4.0, -4.0, 0.0), width=1.75, stride=-0.8,
         right=((-5.2, -0.5, 11.8), (-5.9, -1.6, 15.0)), left=((4.2, -1.4, 8.2), (3.2, -3.0, 7.7)),
         wing=(0.3, 0.3), expr="snarl"),
    Pose(hip=(0.4, 0.0, 5.4), turn=(10.0, 14.0, -4.0), look=(-1.0, 2.0, -2.0), width=3.2, stride=-1.6,
         right=((-5.0, -2.8, 5.6), (-4.8, -4.9, 2.4)), left=((5.2, 1.2, 9.4), (5.8, -0.4, 10.6)),
         wing=(0.55, 0.55), expr="snarl",
         arc=((-7.8, -1.6, 15.0), (-8.6, -4.4, 8.0), (-7.2, -6.2, 2.8), (-4.6, -6.4, 1.5))),
    Pose(hip=(0.6, 0.0, 4.25), turn=(17.0, 38.0, 2.0), look=(2.0, 8.0, 0.0), width=3.5, stride=-1.4,
         right=((-1.4, -4.8, 4.2), (1.4, -5.8, 1.8)), left=((4.9, 2.2, 8.6), (5.5, 0.2, 9.8)),
         wing=(0.65, 0.8), expr="snarl",
         arc=((-7.8, -4.2, 9.2), (-6.4, -6.6, 1.5), (0.0, -7.2, 0.8), (7.0, -5.0, 3.4))),
    Pose(hip=(0.2, 0.0, 5.75), turn=(6.0, 42.0, 2.0), look=(-3.0, 6.0, 1.0), width=3.2, stride=-1.4,
         right=((-0.6, -4.6, 7.8), (3.2, -5.4, 8.6)), left=((4.8, 2.0, 8.0), (5.0, 0.2, 6.8)),
         wing=(0.25, 0.25), expr="grin",
         arc=((6.2, -5.2, 2.0), (7.1, -4.6, 3.3), (7.6, -4.0, 4.6)), arc_r=0.72),
)

_OVERHEAD = (
    Pose(hip=(0.0, 0.0, 5.9), turn=(-2.0, -26.0, 2.0), look=(-3.0, -5.0, 0.0), width=2.1, stride=0.4,
         right=((-5.6, 0.4, 8.6), (-7.8, -0.4, 8.2)), left=((4.4, -0.8, 8.0), (4.2, -2.0, 6.8)),
         wing=(0.25, 0.2), expr="snarl"),
    Pose(hip=(0.0, 0.0, 5.7), turn=(-6.0, -14.0, 3.0), look=(-5.0, -6.0, 0.0), width=2.9, stride=-1.8,
         right=((-5.8, -0.6, 14.4), (-6.6, -1.2, 19.0)), left=((4.4, 0.6, 8.2), (4.6, -0.8, 6.8)),
         wing=(0.5, 0.45), expr="snarl",
         arc=((-9.2, 0.5, 7.8), (-10.2, -0.5, 15.6), (-8.4, -1.2, 22.0), (-4.4, -1.6, 24.8))),
    Pose(hip=(0.0, 0.0, 6.2), turn=(-4.0, 16.0, -4.0), look=(-4.0, 4.0, 0.0), width=2.9, stride=-1.8,
         right=((-2.4, -2.2, 19.6), (0.2, -2.4, 26.2)), left=((4.8, 1.2, 8.4), (5.2, -0.4, 7.6)),
         wing=(0.65, 0.7), expr="snarl",
         arc=((-8.6, -0.8, 20.5), (-4.8, -1.8, 27.6), (2.2, -1.8, 27.8), (8.4, -1.2, 22.0))),
    Pose(hip=(0.0, 0.0, 5.9), turn=(6.0, 36.0, 3.0), look=(-2.0, 6.0, 0.0), width=2.9, stride=-1.6,
         right=((1.2, -3.6, 13.8), (4.6, -4.4, 14.8)), left=((4.6, 1.2, 8.0), (4.8, -0.6, 6.6)),
         wing=(0.3, 0.25), expr="grin",
         arc=((6.8, -1.8, 22.8), (8.0, -1.4, 21.2), (8.6, -1.0, 19.5)), arc_r=0.72),
)

_SLASH = (
    Pose(hip=(0.0, 0.5, 6.1), turn=(-4.0, -26.0, 3.0), look=(-3.0, -5.0, 0.0), width=1.9, stride=-0.6,
         right=((-3.8, 6.4, 13.0), (-2.8, 4.4, 10.4)), left=((3.8, -2.4, 8.2), (3.0, -4.2, 7.5)),
         wing=(0.3, 0.3), expr="snarl"),
    Pose(hip=(0.0, -0.4, 5.55), turn=(6.0, 22.0, -2.0), look=(-3.0, 4.0, 0.0), width=2.4, stride=2.4,
         right=((-3.4, -4.5, 10.6), (-2.4, -9.0, 11.0)), left=((4.4, 2.2, 7.6), (4.4, 3.8, 6.6)),
         wing=(0.55, 0.6), expr="snarl",
         # Sweeps behind the far shoulder so the head splits the rear and front trails.
         arc=((-2.4, 7.8, 10.8), (-4.8, 4.4, 12.8), (-5.4, -1.2, 13.4), (-3.2, -7.2, 12.6), (-2.0, -9.4, 10.8))),
    Pose(hip=(0.0, -0.6, 4.9), turn=(13.0, 30.0, -3.0), look=(0.0, 5.0, 0.0), width=2.5, stride=2.5,
         right=((-2.8, -5.0, 7.8), (-1.8, -9.0, 6.0)), left=((4.6, 3.0, 8.4), (4.6, 5.0, 8.2)),
         wing=(0.7, 0.8), expr="snarl",
         arc=((-2.2, -6.6, 12.6), (-2.2, -12.0, 8.2), (-2.2, -11.2, 3.8), (-2.2, -6.2, 2.8))),
    Pose(hip=(0.0, -0.2, 5.6), turn=(7.0, 14.0, -1.0), look=(-2.0, 2.0, 0.0), width=2.4, stride=2.4,
         right=((-3.0, -3.4, 6.6), (-2.2, -6.4, 4.5)), left=((4.4, 2.2, 7.6), (4.4, 3.8, 6.6)),
         wing=(0.3, 0.25), expr="grin",
         arc=((-2.2, -10.0, 3.0), (-2.2, -7.4, 2.9), (-2.2, -5.2, 3.1)), arc_r=0.72),
)

POSES = {
    "idle_0": _IDLE_0,
    "idle_1": _IDLE_1,
    "walk_0": _WALK_PASS,
    "walk_1": _WALK_STRIDE,
    "walk_2": _mirror(_WALK_PASS),
    "walk_3": _mirror(_WALK_STRIDE),
}


def _series(stem, rows, mirror=False):
    keys = tuple(f"{stem}_{i}" for i in range(len(rows)))
    for key, pose in zip(keys, rows, strict=True):
        POSES[key] = _mirror(pose) if mirror else pose
    return keys


_IDLE = ("idle_0", "idle_1")
_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
_WALK_SIDE = ("walk_1", "walk_2", "walk_3", "walk_0")
_PUNCH_S = _series("punch_r", _LOW)
_PUNCH_N = _series("overhead", _OVERHEAD)
_PUNCH_W = _series("slash", _SLASH)
_PUNCH_E = _series("slash_e", _SLASH, mirror=True)

ANIMATIONS = {}
# CID 31 reuses walk frames for anims 2, 5 (first 3 frames), and 8, and repeats
# anim 6 verbatim for anim 7; north idle holds frame 0 identically.
DIRECTIONS = {
    0: (_IDLE, ("idle_0", "idle_0"), _IDLE, _IDLE),
    1: (_WALK, _WALK, _WALK_SIDE, _WALK_SIDE),
    2: (_WALK, _WALK, _WALK_SIDE, _WALK_SIDE),
    5: (_WALK[:3], _WALK[:3], _WALK_SIDE[:3], _WALK_SIDE[:3]),
    6: (_PUNCH_S, _PUNCH_N, _PUNCH_W, _PUNCH_E),
    7: (_PUNCH_S, _PUNCH_N, _PUNCH_W, _PUNCH_E),
    8: (_WALK, _WALK, _WALK_SIDE, _WALK_SIDE),
}


def build(char_name, pose_name):
    assert char_name == "cell_jr"
    return CellJr(POSES[pose_name]).draw()
