"""Perfect Cell (CharacterDef 30), in field pixels, facing -Y. +x is his left hand."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.spots import spots
from npc_vox.cell_semi import INK, _path, _unit
from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box, smin

HIDE = RAMPS["pcell"]
PLATE = ramp("NG_6", "NAVY_SH", "NAVY_DEEP", "HAIR_DEEP")
# In the held Kamehameha the beam lights him from the front.
LIT_PLATE = ramp("NG_2", "NAVY_SH", "NAVY_DEEP", "HAIR_DEEP")
GLOVE = RAMPS["white"]
AMBER = ramp("HAT_MID", "AMBER_MID", "GINGER_MID", "GINGER_SH")
BAND = ramp("CP_MID", "CP_SH", "FP_DEEP", "LAV_DEEP")
STUMP = ramp("BOAR_KHAKI", "BOAR_DUN", "TAN_SH", "TAN_DEEP")
HIP = 18.5


@dataclass(frozen=True)
class Pose:
    hip: tuple = (0, 0, HIP)
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    neck: tuple = (0, 0, 0)
    # (elbow pole, hand) per arm, right hand first. Bone lengths are fixed.
    right: tuple = ((-12, 2, 25), (-8.8, -1.4, 15.6))
    left: tuple = ((12, 2, 25), (8.8, -1.4, 15.6))
    # A planted foot is (x, y) with an optional heading in degrees.
    # A free leg is (knee pole, ankle, toe direction).
    legs: tuple = ((-4.4, -0.6), (4.4, -0.6))
    # Per wing: the tip, then where the inner edge ends, then the outward bulge.
    wings: tuple = (((-13, 9, 8.5), (0.8, 6.5, 21)), ((13, 9, 8.5), (-0.8, 6.5, 21)))
    # Finger direction for an open hand, or None for a fist.
    palms: tuple = (None, None)
    arc: tuple = ()
    expr: str = "smug"
    lit: bool = False
    mirror: bool = False


def _bend(root, target, pole, upper, lower, give=1):
    """Two-bone joint leaning toward the pole. The drawn splits and high kicks stretch by `give`."""
    root, target, pole = (np.asarray(p, dtype=float) for p in (root, target, pole))
    reach = target - root
    dist = np.linalg.norm(reach)
    axis = reach / dist
    stretch = np.clip(dist / (upper + lower - 0.1), 1, give)
    upper, lower = upper*stretch, lower*stretch
    dist = np.clip(dist, abs(upper - lower) + 0.5, upper + lower - 0.05)
    along = (upper**2 - lower**2 + dist**2) / (2*dist)
    side = pole - root
    side = _unit(side - side.dot(axis)*axis)
    return root + along*axis + np.sqrt(max(0, upper**2 - along**2))*side, root + dist*axis


class Cell(Volume):
    def __init__(self, pose):
        super().__init__((144, 160, 144))
        self.p = pose
        self.plate = LIT_PLATE if pose.lit else PLATE

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z - HIP), self.p.turn))

    def hide(self, d, u, v, h, seed):
        """Pale carapace with green patches and olive flecks, creased in olive."""
        base = shade(d, HIDE, t=(-0.06, -0.36, -0.7), light=(0, -0.24, 0.6), curv_k=1.3)
        base = np.where((base == HIDE[0]) & spots(u, v, h, 2.9, 1.1, 0.75, seed), HIDE[1], base)
        base = np.where(spots(u, v, h, 2.3, 0.7, 0.85, seed+7), P["A16_SH"], base)
        if self.p.lit:
            facing = shade(d, (1, 0, 0, 0), t=(0.93, 0, -1), light=(0, -0.97, 0.25))
            base = np.where(facing == 1, P["FIRE_CORE"], base)
        return base

    def armor(self, d):
        return shade(d, PLATE, t=(0.95, 0, -0.45))

    def limb(self, a, b, r, end, color, front=(0, -1, 0)):
        """Capsule colored in its own frame, so the markings follow the joint."""
        a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
        axis = _unit(b - a)
        t = np.asarray(front, dtype=float)
        t = _unit(t - t.dot(axis)*axis + 1e-6)
        s = np.cross(t, axis)
        col, x, y, z = self.region((a+b)/2, abs(b-a)/2 + max(r, end))
        d = sd_capsule(x, y, z, *a, *b, r, end)
        frame = [(x-a[0])*e[0] + (y-a[1])*e[1] + (z-a[2])*e[2] for e in (s, t, axis)]
        self.paint(col, d, color(d, *frame) if callable(color) else color)

    def wing(self, side, tip, gap, bulge=(3.2, 1, 0)):
        """Half of the wing shell: a cupped panel between its outer and inner edges."""
        roots = self.body(side*8, 3, 34.5), self.body(-side*0.9, 4.2, 33.5)
        bulge = np.multiply(bulge, (side, 1, 1))
        lead = _path((roots[0], (np.add(roots[0], tip))/2 + bulge, tip))
        trail = _path((roots[1], (np.add(roots[1], gap))/2 + (0, 0.8, 0), gap))
        span = np.linalg.norm(np.subtract(tip, roots[0])) + np.linalg.norm(np.subtract(tip, gap))
        t = np.linspace(0, 1, int(span*6))
        s = np.linspace(0, 1, 90)
        edges = [np.stack([np.interp(t, np.linspace(0, 1, len(e)), e[:, k]) for k in range(3)], axis=1)
                 for e in (lead, trail)]
        pts = edges[0][:, None]*(1-s)[None, :, None] + edges[1][:, None]*s[None, :, None]
        normal = np.cross(np.gradient(pts, axis=0), np.gradient(pts, axis=1))
        normal /= np.linalg.norm(normal, axis=2, keepdims=True) + 1e-9
        out = pts - self.body(0, -3, 27)
        if (normal*out).sum() < 0:
            normal = -normal
        t, s = np.meshgrid(t, s, indexing="ij")
        pts = pts + normal*(2.2*np.sin(np.pi*s)*np.sin(np.pi*t*0.85 + 0.2))[..., None]
        # The trailing edge is notched like an insect's folded wing case.
        keep = t < 1 - 0.1*np.abs(np.sin(s*np.pi*2.5))*(s > 0.05)
        back = np.full(t.shape, P["NAVY_SH"])
        back[(s > 0.12) & (s < 0.42) & (t > 0.1) & (t < 0.85)] = P["NAVY_MID"]
        back[np.abs(s - 0.47 - 0.12*t) < 0.035] = INK
        back[np.abs(s - 0.26 - 0.1*t) < 0.02] = P["NAVY_DEEP"]
        back[(s > 0.72 - 0.25*np.sin(np.pi*t)) & (t > 0.12)] = P["NAVY_DEEP"]
        back[(s < 0.1) & (t < 0.8)] = self.plate[0]
        rim = (s < 0.035) | (s > 0.97) | (t > 0.96 - 0.1*np.abs(np.sin(s*np.pi*2.5)))
        back[rim] = INK
        inside = np.where(rim | (np.abs(s - 0.4) < 0.03), INK, P["NAVY_DEEP"])
        for depth, color in ((-0.45, inside), (0, inside), (0.45, back)):
            x, y, z = np.moveaxis(np.floor(2*(pts + depth*normal)).astype(int), 2, 0)
            x, y = x + self.col.shape[2]//2, y + self.col.shape[1]//2
            ok = keep & (z >= 0) & (z < self.col.shape[0])
            self.col[z[ok], y[ok], x[ok]] = color[ok]

    def head(self):
        p = self.p
        center = np.add(self.body(0, -0.6, 42), p.neck)
        col, x, y, z = self.region(center, (17, 17, 18))
        u, v, h = _inv_transform(x, y, z, center, p.look, (0, 0, 0))
        a = np.abs(u)
        skull = sd_ellipsoid(u, v, h, 0, 0.7, 2.2, 6.5, 6.1, 5.9)
        nape = sd_ellipsoid(u, v, h, 0, 2.2, -1.5, 4.7, 3.7, 4.9)
        shell = smin(skull, nape, 0.9)
        # Two flat blades, broad in profile. They lean out toward narrow tips.
        half = np.interp(h, (-2, 3, 8, 13, 15.5), (5.4, 4.9, 3.7, 1.9, 0.3))
        blade = 0.85*np.maximum(np.abs(v - 1.9) - half, h - 15.3)
        outer, inner = 6.6 + 0.08*(h - 4), 3.1 + 0.25*(h - 4)
        blade = np.maximum(np.maximum(blade, a - outer), np.maximum(inner - a, 1.5 - h))
        shell = smin(shell, blade, 0.35)
        # The flat outer faces need the flecks of one plane, or most would miss them.
        flat = np.where((h > 2) & (a > outer - 1.2), 1.15*np.sign(u), u)
        green = self.hide(shell, flat, v, h, 12)
        green = np.where((a < 0.45) & (v > 2), P["A16_SH"], green)
        green = np.where((h > 6) & (a < inner + 0.55), INK, green)
        green = np.where((h < 1.9) & (v < 1), P["A16_SH"], green)
        self.paint(col, shell, green)
        dome = sd_ellipsoid(u, v, h, 0, -0.1, 3.9, 5.5, 6.9, 5.9)
        dome = np.maximum(dome, 3.6 + a*1.05 - h)
        gloss = ((h > 7.6) & (a < 2.6) & (np.abs(v) > 1.5)) | ((a < 0.55) & (h > 6))
        shine = np.where(gloss, self.plate[0], np.where(dome > -0.8, P["NAVY_SH"], INK))
        self.paint(col, dome, np.where(h < 4.2 + a*1.05, INK, shine))
        self.visage(col, u, v, h, a)

    def visage(self, col, u, v, h, a):
        expr = self.p.expr
        face = sd_round_box(u, v, h, 0, -2.1, -1.6, 4.1, 4.2, 4.3, 2)
        face = np.maximum(face, a - 4.1 - 0.3*np.minimum(h + 1.5, 0))
        skin = np.where((h < -2.9) & (a > 1.6), P["WHITE_SH"], P["WHITE_HI"])
        skin = np.where((v > -4.6) & (h > -2.7), P["WHITE_MID"], skin)
        stripe = 3.05 + 0.62*np.minimum(h + 0.9, 0)
        skin = np.where((np.abs(a - stripe) < 0.62) & (h > -3) & (h < 1.7), P["CP_SH"], skin)
        skin = np.where((v > -5.1) & (a > 3) & (h > -2.4), P["CP_SH"], skin)
        eye = (a > 0.45) & (a < 2.5)
        lid = 0.62 + 0.3*(a - 1.2)
        if expr in ("blink", "ko"):
            line = -0.35 + (0.12 if expr == "ko" else 0.05)*(a - 1.5)**2
            skin = np.where(eye & (np.abs(h - line) < 0.3), P["NG_5"], skin)
        elif expr == "wince":
            skin = np.where(eye & (np.abs(np.abs(h + 0.1) - 0.42*(a - 0.5)) < 0.33), INK, skin)
        else:
            skin = np.where(eye & (h < lid) & (h > -1.05), P["EYE_WHITE"], skin)
            skin = np.where((a > 0.5) & (a < 1.5) & (h < lid) & (h > -1.05), P["ENERGY_PINK_MID"], skin)
            skin = np.where((a > 0.5) & (a < 1.5) & (h < lid) & (h > -0.1), INK, skin)
        skin = np.where((a < 2.7) & (h > lid) & (expr != "blink"), INK, skin)
        jaw = (h < -2.75) & (h > -4.1) & ((a > 2.7) & (v < 0) & (v > -5) | (v <= -5) & (a > 2.7) & (h > -3.3))
        self.paint(col, face, np.where(jaw, P["AMBER_MID"], skin))
        lip = sd_round_box(u, v, h, 0, -5.75, -4.0, 2.6, 0.95, 1.05, 0.6)
        lip = np.minimum(lip, sd_ellipsoid(u, v, h, 0, -6.4, -2.5, 0.55, 0.5, 0.7))
        self.paint(col, lip, np.where((a < 0.6) & (h < -3), P["HAT_HI"], shade(lip, AMBER, t=(0.8, -0.1, -0.7))))
        # The corners of the mouth curl up into the smirk.
        gape = 1.15 if expr in ("wince", "shout") else 0.34
        curl = 0.16*a**2*(expr in ("smug", "blink"))
        mouth = (a < 2.15) & (np.abs(h + 4.5 - curl) < gape) & (v < -4.3)
        teeth = mouth & (gape > 1) & (h > -4.4)
        front = (np.minimum(face, lip) <= 0) & mouth
        np.copyto(col, np.where(teeth, P["EYE_WHITE"], P["GINGER_SH"]), where=front, casting="unsafe")
        for side in (-1, 1):
            guard = sd_ellipsoid(u, v, h, side*4.8, -0.7, 0.3, 1.85, 3.2, 2.6)
            ridge = np.where(np.abs((v + 0.7) % 1.9 - 0.95) < 0.24, P["GINGER_MID"], P["AMBER_MID"])
            ridge = np.where(guard > -0.25 + 0.4*np.abs(v), shade(guard, AMBER), ridge)
            glint = (v < -1.5) & (np.abs(h - 0.9) < 0.6)
            self.paint(col, guard, np.where(glint, P["HAT_HI"], ridge))
        brow = sd_capsule(a, v, h, 0, -6.4, 1.55, 5, -3.7, 3, 0.75, 1.0)
        self.paint(col, brow, np.where(h > 2.2, self.hide(brow, u, v, h, 2), P["A16_SH"]))

    def torso(self):
        at = self.body
        turn = self.p.turn
        center = at(0, 0, 27)
        col, x, y, z = self.region(center, (15, 15, 16))
        u, v, h = _inv_transform(x, y, z, center, turn, (0, 0, 27))
        a = np.abs(u)
        chest = sd_ellipsoid(u, v, h, 0, 0.2, 30.5, 7.4, 4.5, 5.6)
        pecs = sd_ellipsoid(a, v, h, 3.1, -2.4, 29.2, 3.5, 2.5, 3)
        waist = sd_ellipsoid(u, v, h, 0, 0.2, 22.6, 4.7, 3.5, 5.8)
        hips = sd_ellipsoid(u, v, h, 0, 0.1, 18.3, 5, 3.5, 3.1)
        d = smin(smin(smin(chest, pecs, 0.6), waist, 1.1), hips, 0.8)
        green = self.hide(d, u, v, h, 3)
        ab = (v < -1.5) & (h < 25) & ((a < 0.3) | (np.abs(h - 22.6 - 0.12*a) < 0.3) & (a < 3))
        green = np.where(ab, P["A16_DEEP"], green)
        belt = np.abs(h - 25.6 + 0.12*a*(v < 0)) < 0.7
        green = np.where(belt, np.where((a < 2.4) & (v < 0), P["CP_MID"], P["FP_DEEP"]), green)
        front = v < 0
        wedge = front & (h < 22.3) & (h > 15) & (a < 0.6 + 0.32*(h - 17))
        green = np.where(front & (np.abs(h - 20.2 - 0.25*a) < 0.55) & (a < 3.2), P["CP_SH"], green)
        green = np.where(wedge, np.where((a < 0.4) & (h > 20), P["NG_5"], INK), green)
        cap = np.where(front, 29.4 + 0.95*a, 30.5)
        green = np.where(h > cap - 0.6, INK, green)
        self.paint(col, d, np.where(h > cap, self.armor(d), green))
        self.oval(at(0, -4.4, 31.2), (0.8, 0.8, 1.5), P["NG_5"])
        throat = np.add(at(0, -0.4, 39.5), np.multiply(self.p.neck, 0.7))
        self.limb(at(0, 0.3, 34.5), throat, 3, 2.7, GLOVE)
        rim = at(0, 0.2, 36)
        c, x, y, z = self.region(rim, (6, 6, 6))
        u, v, h = _inv_transform(x, y, z, rim, turn, (0, 0, 0))
        ring = np.hypot(np.hypot(u/1.12, v) - 4.1, (h + 0.12*v)*0.9) - 1.25
        self.paint(c, ring, np.where((ring > -0.7) & (h > 0.8), P["NG_5"], np.where(h < -0.6, INK, P["NAVY_SH"])))
        for side in (-1, 1):
            pad = at(side*8.6, 0.1, 33.6)
            c, x, y, z = self.region(pad, (4.4, 4.4, 4.4))
            u, v, h = _inv_transform(x, y, z, pad, turn, (0, 0, 0))
            d = sd_ellipsoid(u, v, h, 0, 0, 0, 3.3, 3.8, 3.4)
            glint = (h > 0.8) & (h < 2.9) & (v < 0.5) & (np.abs(u*side - 0.6) < 1.3)
            self.paint(c, d, np.where(h < -2, INK, np.where(glint, self.plate[0], self.armor(d))))

    def arm(self, side, pose, palm):
        shoulder = self.body(8.3*side, 0.1, 32.4)
        elbow, hand = _bend(shoulder, pose[1], pose[0], 7.3, 9.8, 1.2)

        def upper(d, s, t, w):
            return np.where(w > 5.7, shade(d, BAND), self.hide(d, s, t, w, 21))

        def fore(d, s, t, w):
            cuff = (w > 7.4) & (w < 8.6)
            return np.where(cuff, shade(d, BAND), self.hide(d, s, t, w, 27))

        self.limb(shoulder, elbow, 2.6, 1.95, upper)
        self.limb(elbow, hand, 2.25, 1.6, fore)
        along = _unit(hand - elbow)
        if palm is None:
            self.oval(hand + 0.5*along, (1.95, 1.95, 1.95), GLOVE)
            for i in (-1.05, 0, 1.05):
                self.oval(hand + 1.35*along + (i, -0.35, 0), (0.72, 0.85, 0.85), GLOVE)
            return
        aim = _unit(np.asarray(palm, dtype=float))
        across = _unit(np.cross(aim, along) + 1e-3)
        root = hand + 0.4*along
        self.oval(root + 0.4*aim, (1.75, 1.75, 1.75), GLOVE)
        for i in (-1.1, 0, 1.1):
            self.bar(root + i*across + aim, root + 1.5*i*across + (4.3 - 0.5*abs(i))*aim, 0.68, GLOVE, 0.5)
        self.bar(root, root - side*2.7*across + 0.9*aim, 0.72, GLOVE, 0.52)

    def leg(self, side, spec):
        hip = self.body(2.7*side, 0, 17.8)
        if not isinstance(spec[0], tuple):
            ankle = (spec[0], spec[1], 3.1)
            knee, ankle = _bend(hip, ankle, (side*4 + spec[0], spec[1]*0.5 - 12, 12), 7.7, 7.7, 1.15)
            aim = _unit(np.array(_fwd_rotate((side*0.62, -1, 0), (0, sum(spec[2:]), 0))))
            heel = np.array((ankle[0], ankle[1], 1.5)) - 0.8*aim
            tip = heel + 5.2*aim + (0, 0, -0.3)
        else:
            knee, ankle = _bend(hip, spec[1], spec[0], 7.7, 7.7, 1.35)
            aim = _unit(np.asarray(spec[2], dtype=float))
            heel = ankle + 1.2*_unit(ankle - knee)
            tip = heel + 5.2*aim

        def thigh(d, s, t, w):
            return np.where(w > 6.3, shade(d, BAND), self.hide(d, s, t, w, 33))

        def boot(d, s, t, w):
            shine = (np.abs(s + side*0.5) < 0.6) & (t > 0) & ((w > 0.8) & (w < 5.4))
            cuff = (w > 6.7) & (w < 7.3)
            return np.where(shine | cuff & (t > 0), self.plate[0], np.where(w > 7.6, INK, self.armor(d)))

        def foot(d, s, t, w):
            sole = np.where(w < 0.6, P["GINGER_SH"], np.where(w > 4, P["HAT_MID"], P["AMBER_MID"]))
            top = np.where((np.abs(s) < 0.45) & (w > 1), P["HAT_MID"], np.where(w > 3.8, P["AMBER_MID"], INK))
            return np.where(t < -0.3, sole, top)

        self.limb(hip, knee, 2.9, 1.95, thigh)
        self.limb(knee, ankle, 2.2, 1.8, boot)
        self.oval(knee + 0.3*_unit(hip - knee), (1.95, 1.95, 1.7), BAND)
        self.bar(knee - (0, 0.4, 0), knee + 0.2*(ankle - knee), 2.0, self.plate, 2.1)
        self.bar(ankle, heel, 1.65, PLATE, 1.5)
        self.limb(heel, tip, 1.6, 1.05, foot, front=knee - ankle)

    def draw(self):
        p = self.p
        # A stump is all that is left of the tail. The wings go over it.
        self.bar(self.body(0, 3, 26.5), self.body(0, 5.2, 25), 1.6, STUMP, 0.9)
        for side, wing in zip((-1, 1), p.wings, strict=True):
            self.wing(side, *wing)
        for side, spec in zip((-1, 1), p.legs, strict=True):
            self.leg(side, spec)
        self.torso()
        self.head()
        for side, arm, palm in zip((-1, 1), (p.right, p.left), p.palms, strict=True):
            self.arm(side, arm, palm)
        if p.arc:
            pts = _path(p.arc)
            for i, (a, b) in enumerate(zip(pts[:-1], pts[1:], strict=True)):
                t = i / len(pts)
                self.bar(a, b, 0.42 + 0.6*(4*t*(1-t))**2, P["WHITE_HI"])
        col = clean_isolated(self.col)
        if p.mirror:
            col = col[:, :, ::-1]
        return col


def _series(name, *rows, mirror=False):
    """Register name_0, name_1... and return the keys in frame order."""
    keys = tuple(f"{name}_{i}" for i in range(len(rows)))
    POSES.update((key, replace(pose, mirror=pose.mirror != mirror)) for key, pose in zip(keys, rows, strict=True))
    return keys


def _coat(tip, gap=(0.8, 6.5, 21), bulge=(3.2, 1, 0)):
    """Both wings alike, from the left one's targets. A positive gap overlaps at the spine."""
    return tuple(((s*tip[0], *tip[1:]), (-s*gap[0], *gap[1:]), bulge) for s in (-1, 1))


POSES = {}
# The drawing only closes his eyes. He also lifts his chin and flexes his fingers.
IDLE = _series("idle", Pose(), Pose(
    expr="blink", look=(-3, 0, 0), hip=(0, 0, 18.4), right=((-12, 2, 25), (-8.9, -1.9, 16)),
    left=((12, 2, 25), (8.9, -1.9, 16)), wings=_coat((13, 9.3, 8.5))))


def _walk(lift):
    """Left leg passing (lift) or planted ahead. The other side is the mirror."""
    if lift:
        return Pose(hip=(-0.7, 0, 18.3), turn=(2, -3, 1), look=(1, 0, 0),
                    legs=((-3.2, -0.4), ((3.4, -7, 11), (3.4, 5.8, 8.6), (0.1, 0.45, -1))),
                    right=((-12, 3, 25), (-9.4, -2.5, 16)), left=((12, 4, 25), (9, 1.5, 15.6)),
                    wings=_coat((13.4, 12, 9.5), (0.8, 8, 21)))
    return Pose(hip=(0, 0, 17.4), turn=(6, -9, 0), look=(2, 0, 0),
                legs=(((-3.2, -6, 11), (-3, 11.5, 9.4), (0, 0.35, -1)),
                      ((3, -8, 12), (3, -10.8, 2.8), (0, -1, 0.42))),
                right=((-12, 2, 24), (-3.4, -9.5, 24.5)), left=((13, 7, 27), (11.2, 6.5, 19.5)),
                wings=(((-13.5, 13, 13.5), (0.8, 9, 21)), ((16.5, 14, 14), (-0.8, 10, 22))))


WALK = _series("walk", _walk(True), _walk(False), replace(_walk(True), mirror=True), replace(_walk(False), mirror=True))

GUARD = Pose(hip=(0, 0, 17), turn=(3, 0, 0), look=(2, 0, 0), legs=((-7.4, -3.5), (7.4, 2.5)), expr="stern",
             right=((-15, -1, 27), (-3.6, -8.2, 29.5)), left=((15, -1, 26), (5, -8.6, 28)),
             wings=_coat((14, 13, 12), (0.8, 8, 21)))
BLOCK = replace(GUARD, hip=(0, 2, 14.6), turn=(-5, 12, 0), look=(12, 0, 0), legs=((-10, -4), (11, 3)), expr="wince",
                right=((-12, -8, 26), (-5.5, -10, 36)), left=((13, -6, 24), (3.5, -10.5, 28)),
                wings=(((-14, 22, 17), (-1, 14, 21), (4, 0, 2)), ((15, 22, 15.5), (1, 14, 19), (4, 0, 2))))
HURT = _series(
    "hurt", GUARD, BLOCK,
    replace(GUARD, hip=(-1, 0, 17.6), legs=((-3.8, -0.5), ((4, -7, 11), (5.2, 6.5, 9), (0.1, 0.5, -1)))),
    replace(BLOCK, wings=_coat((14.5, 9, 9), (0.8, 7, 20))))

KNEEL = Pose(hip=(0, 2, 9.3), look=(9, 0, 0), expr="ko",
             legs=(((-4, -6, 2), (-4, 9.5, 3.4), (0, 0.45, -1)), ((4, -6, 2), (4, 9.5, 3.4), (0, 0.45, -1))),
             right=((-13, 0, 16), (-3.5, -6, 15)), left=((13, 0, 14), (4, -6.5, 10.5)),
             wings=_coat((10, 20, 7), (0.6, 11, 12)))
CRUMPLE = replace(KNEEL, hip=(0, 3, 7.4), turn=(38, 0, 0), look=(24, 0, 0), expr="wince",
                  legs=(((-4, -6, 2), (-4.2, 13, 4.5), (0, 1, 0.25)), ((4, -6, 2), (4.2, 12, 3), (0, 1, 0.1))),
                  right=((-12, -9, 12), (-3.5, -10.5, 10.5)), left=((13, -3, 12), (8, -2, 2.4)),
                  wings=(((-8, 21, 34), (-1, 8, 25), (2, 0, 3)), ((9, 23, 30), (1, 9, 21), (2, 0, 3))))
PRONE = replace(KNEEL, hip=(0, 4, 5.6), turn=(84, 0, 0), look=(86, 0, 0),
                legs=(((-4, 0, 1), (-4.3, 13.5, 8), (0, 1, 0.5)), ((4, 0, 1), (4.3, 13, 5), (0, 1, 0.1))),
                right=((-13, -8, 3), (-9, 1.5, 2.2)), left=((13, -8, 3), (9, -3, 2.2)),
                wings=(((-7, -3, 34), (-1.5, 2, 22), (2, 0, 0)), ((9, 14, 29), (1.5, 9, 14), (2, 0, 3))))
FALL = (KNEEL, CRUMPLE, PRONE,
        replace(PRONE, legs=(((-4, 0, 1), (-4.6, 12.5, 4.5), (0, 1, 0)), ((4, 0, 1), (4.6, 12.5, 3), (0, 1, -0.1))),
                wings=(((-9, 19, 19), (0.4, 14, 12), (2, 0, 3)), ((10, 21, 15), (-0.4, 15, 10), (2, 0, 3)))))
KO = _series("ko", *FALL)
# North and south show the same sideways fall, so the model turns to the left of the screen.


def _fly(beat, flare):
    """Level body with the head raised and the wing cases trailing half a beat late."""
    h = 15 + beat
    arms = [((s*14, 9, h-2), (s*14.2, -2, h-0.4-0.7*beat)) for s in (-1, 1)]
    legs = tuple(((s*4, 14, h-3), (s*(3.8+0.2*flare), 21.5, h-0.6-0.9*beat*s), (s*0.1, 1, -0.32)) for s in (-1, 1))
    return Pose(hip=(0, 6, h), turn=(80, 0, 0), look=(6, 0, 0), neck=(0, 2.6, 5.2), legs=legs, right=arms[0],
                left=arms[1], wings=_coat((11+1.7*flare, 27-flare, h+5+1.9*flare),
                                         (-0.6-0.9*flare, 18-flare, h+3.4+0.8*flare), (3.4, 0, 2.5)))


FLY = _series("fly", _fly(0, 0), _fly(0.7, 1), _fly(0, 2.1), _fly(-0.7, 1.1))
ANIMATIONS = {}
DIRECTIONS = {
    0: (IDLE, IDLE[:1]*2, IDLE, IDLE),
    1: (WALK, WALK, WALK, WALK[2:]+WALK[:2]),
    2: (HURT[:2]+HURT[:1]+IDLE[:1], (HURT[2], HURT[3], HURT[0], IDLE[0]))+(HURT[:2]+HURT[:1]+IDLE[:1],)*2,
    3: (KO,)*4,
    12: (FLY,)*4,
}


# One palm at a time: the left hand fires on the second drawing, the right hand on the third.
AIM = Pose(hip=(0, 0, 16.6), turn=(2, 22, 0), look=(2, 0, 0), legs=((-8, -8), (8, 9)), expr="stern",
           right=((-11, -8, 24), (-4, -12.5, 32)), left=((13, 16, 27), (14.5, 5, 34)), palms=(None, (0.2, 0, 1)),
           wings=(((-15, 11, 12), (0.8, 8, 21)), ((15, 15, 11), (-0.8, 9, 21))))
PALM_L = replace(AIM, hip=(0, -1, 16), turn=(5, -20, 0), palms=(None, (0, -0.25, 1)),
                 right=((-13, 0, 22), (-9.5, -6.5, 26)), left=((12, -8, 30), (6.5, -21, 34)),
                 wings=(((-16, 12, 16), (0.8, 8, 21)), ((17.5, 16, 10), (-0.8, 10, 21))))
PALM_R = replace(AIM, hip=(0, -1, 16), turn=(5, 24, 0), palms=((0, -0.25, 1), None),
                 right=((-12, -8, 30), (-6.5, -21, 34)), left=((11, 20, 25), (12, 4.5, 32)),
                 wings=(((-17.5, 14, 11), (0.8, 10, 21)), ((15, 17, 14), (-0.8, 8, 21))))
SKYWARD = replace(PALM_L, hip=(0, 0, 16.4), turn=(-2, -26, 0), look=(-6, 0, 0), legs=((-10, 6), (10, -6)),
                  right=((-14, 2, 26), (-12, -1.5, 23)), left=((12, -6, 40), (6.5, -11, 47)),
                  wings=(((-3, 15, 9), (1, 9, 19)), ((24, 13, 28), (5, 11, 24))))
SHOTS = (AIM, PALM_L, PALM_R)
CAST = _series("ki_blast", *SHOTS)
CAST_E = _series("ki_blast_east", *SHOTS, mirror=True)
STOOP = replace(PALM_L, hip=(0, 0, 13.6), left=((14, -4, 22), (9, -14, 17)), right=((-15, 1, 22), (-12.5, -4, 21)))
CAST_S = CAST[:1] + _series("ki_blast_south", STOOP, replace(STOOP, mirror=True, legs=((-8, 9), (8, -8))))
CAST_N = CAST[:1] + _series("ki_blast_north", SKYWARD, replace(SKYWARD, mirror=True))
DIRECTIONS[5] = (CAST_S, CAST_N, CAST, CAST_E)

# Facing the viewer: a low sweep of the right fist, from his shoulder to the ground and across.
LOW = Pose(hip=(0, 0, 11), turn=(10, 10, 0), look=(5, 0, 0), legs=((-11, -4), (12, 3)), expr="stern",
           right=((-17, 0, 20), (-10.5, -9, 12)), left=((16, 3, 24), (11.5, -3, 18.5)),
           wings=_coat((16, 16, 12), (0.8, 10, 17), (4, 0, 3)), arc=((-18, -2, 40), (-18, -6, 30), (-16, -9, 20), (-11, -12, 11)))
SWEEP = (
    Pose(hip=(0.5, 0, 18.4), turn=(1, 8, 0), expr="stern",
         legs=(((-4, -7, 11), (-3.6, 5.5, 8.8), (0, 0.45, -1)), (6.4, -1)),
         right=((-16, 2, 33), (-24, -2, 35)), left=((15, -1, 25), (2.8, -8.8, 27)),
         wings=(((-19, 6, 14), (0.8, 7, 20)), ((14.5, 10, 12), (-0.8, 7, 21)))),
    LOW,
    replace(LOW, turn=(14, 34, 0), right=((-8, -12, 16), (4, -14, 12.5)), left=((16, 6, 22), (14, 1, 25)),
            wings=(((-15.5, 1, 9), (0, 9, 15)), ((9, 17, 11), (-0.8, 10, 16))),
            arc=((-16, -6, 12), (-10, -14, 5), (0, -18, 1.8), (10, -15, 5), (15, -8, 12))),
    replace(LOW, hip=(1, 0, 13.4), turn=(8, 46, 0), right=((-2, -14, 20), (10, -11, 26)),
            left=((14, 9, 24), (11, 3, 33)), wings=(((-13, -1, 7), (-1, 9, 16)), ((5, 17, 11), (0, 11, 17))),
            arc=((12, -13, 8), (14, -11, 10.5), (15, -9, 13))),
)
# From behind the same fist climbs over his head.
RISE = Pose(hip=(-1, 1, 16), turn=(3, 46, -6), look=(-3, 0, 0), legs=((-11, 6), (10, -6)), expr="stern",
            right=((-9, -10, 42), (5.5, -9.5, 51)), left=((14, 6, 25), (12, 1, 22)),
            wings=(((-23, 14, 27), (-5, 11, 24)), ((2, 16, 8), (-2, 10, 18))),
            arc=((12, -12, 55), (2, -13, 61), (-9, -11, 58), (-16, -8, 51), (-18.5, -5, 43)))
CLIMB = (
    Pose(hip=(0, 0, 17.4), legs=((-7.5, 1), (7.5, 1)), expr="stern", right=((-15, 3, 26), (-14, -4, 34)),
         left=((15, 2, 28), (12, -5, 25)), wings=_coat((14.8, 11, 8.5))),
    Pose(hip=(1.5, 0, 18.4), turn=(-2, -5, 3), look=(-4, 0, 0), expr="stern", right=((-14, 0, 40), (-10, -6, 50)),
         left=((14, 3, 27), (12.5, 0, 21)), wings=_coat((14.5, 11, 9)),
         legs=(((-4.5, -7, 11), (-4.4, 6.5, 9), (-0.1, 0.5, -1)), (6, -1)),
         arc=((-11, -8, 57), (-15, -7, 52), (-17, -5, 44), (-17, -3, 34))),
    RISE,
    replace(RISE, hip=(-1, 0, 14.8), turn=(6, 54, -4), right=((-2, -14, 32), (13, -9, 42)),
            wings=(((-21, 15, 19), (-5, 12, 20)), ((0, 17, 6), (-2, 11, 16))),
            arc=((14, -10, 53), (16.5, -8, 50.5), (18, -6, 46))),
)
# In profile he steps in. Animation 6 hooks with the near fist and turns his back to the viewer.
STEP = Pose(hip=(0, 0, 18.7), turn=(3, -12, 0), expr="stern", right=((-13, 6, 26), (-9.5, 3, 21)),
            left=((10, -8, 32), (5, -22, 34)), legs=((-3, 0), ((3.5, -8, 14), (3.5, 7.5, 12), (0, 0.45, -1))),
            wings=(((-9, 24, 17), (0, 12, 19)), ((10, 27, 19), (0, 13, 18))))
HOOK = replace(STEP, hip=(0, 1, 15.4), turn=(6, -38, 0), legs=((-5, 12), (5, -10)),
               right=((-13, 9, 20), (-10, 5, 19)), left=((12, -9, 30), (3, -16, 32)),
               wings=(((-6, 23, 32), (-2, 14, 25), (2, 0, 3)), ((11, 26, 28), (2, 14, 20), (2, 0, 3))),
               arc=((14, 11, 24), (14, 0, 22.5), (10, -12, 22), (4, -18, 24), (0, -17, 30)))
HOOKS = (
    replace(AIM, right=((-10, -11, 37), (-5, -16, 31)), left=((11, 20, 27), (11.5, 5, 31)), palms=(None, None),
            legs=((-4.5, -9.5), (5, 11)), wings=(((-11, 14, 13), (0.8, 8, 20)), ((12, 17, 14), (-0.8, 9, 20)))),
    STEP, HOOK,
    replace(HOOK, turn=(5, -56, 0), right=((-10, 14, 26), (-10, 8, 27)), left=((9, -10, 27), (-0.5, -10.5, 33.5)),
            wings=(((3, 17, 9), (2, 11, 15)), ((11, 0, 3.5), (3, 10, 13), (2, 1, 0))),
            arc=((1, -12.5, 34.5), (0, -16, 33.5), (-1, -18.5, 30))),
)
# Animation 7 winds up behind his neck and chops down with the far hand.
CHOP = replace(AIM, right=((-9, -8, 24), (-4.5, -16, 27.5)), left=((11, 20, 30), (12, 4.5, 28.5)), palms=(None, None),
               legs=((-4.5, -9.5), (5, 11)), wings=(((-10, 14, 13), (0.8, 8, 20)), ((12, 17, 13), (-0.8, 9, 20))),
               arc=((-9, -8, 40.5), (-7, -14, 38.5), (-5, -18.5, 33), (-4, -18, 26), (-2, -12, 22)))
CHOPS = (
    replace(HOOK, hip=(0, 1, 14.6), turn=(5, -50, 0), arc=(), right=((-9, 16, 32), (-6, 9.5, 38)),
            left=((12, -8, 26), (5, -10.5, 32.5)),
            wings=(((3, 17, 9), (2, 11, 15)), ((11.5, 1, 3.5), (3, 10, 13), (2, 1, 0)))),
    replace(STEP, turn=(3, 13, 0), right=((-10, -8, 30), (-5, -22, 35.5)), left=((13, 5, 26), (9.5, 0, 21)),
            legs=(((-3.5, -8, 14), (-3.5, 7.5, 12), (0, 0.45, -1)), (3.4, 1.5)),
            arc=((-10, 7, 39), (-12, -3, 40), (-10, -13, 39.5), (-6, -18.5, 37.5))),
    CHOP,
    replace(CHOP, turn=(4, 30, 0), right=((-12, -3, 25), (-4.5, -10, 28)), left=((11, 20, 30), (11.5, 6, 28.5)),
            wings=(((-7, 6, 7), (0.8, 7, 18)), ((12, 16, 9), (-0.8, 9, 19))),
            arc=((-3, -18, 23.5), (-2, -13, 23.5), (-1, -9, 25))),
)
for anim, hand, side in ((6, "r", HOOKS), (7, "l", CHOPS)):
    DIRECTIONS[anim] = (
        _series("punch_"+hand, *SWEEP, mirror=anim == 7), _series("rise_"+hand, *CLIMB, mirror=anim == 7),
        _series("punch_side_"+hand, *side), _series("punch_east_"+hand, *side, mirror=True))

# Kicks: a leg sweep toward the viewer, a vertical kick from behind and a roundhouse in profile.
CHAMBER = Pose(hip=(0.5, 0, 18.3), turn=(2, -6, 0), expr="stern", right=((-14, 3, 36), (-16.5, -3, 30.5)),
               left=((15, -1, 25), (3.8, -9, 27)), legs=(((-13, -4, 20), (-6, 5, 13), (0.1, 0.45, -1)), (4, -1)),
               wings=(((-19, 9, 18), (-1, 8, 21)), ((14, 10, 8.5), (-0.8, 7, 20))))
SCYTHE = replace(CHAMBER, hip=(0, 1, 13.4), turn=(9, 5, 0), look=(4, 0, 0), legs=((-8.5, -8), (6, 3)),
                 right=((-16, 2, 26), (-19, -3, 22)), left=((15, 2, 26), (13, -3, 27.5)),
                 wings=(((-21, 14, 31), (-2, 11, 23), (2, 0, 4)), ((14, 17, 37), (2, 11, 25), (2, 0, 3))),
                 arc=((-15, -2, 44), (-18, -6, 33), (-17, -10, 19), (-11, -13, 8)))
SWEEPS = (
    CHAMBER, SCYTHE,
    replace(SCYTHE, hip=(0, 2, 12.6), turn=(6, 14, 0), legs=((0, -12.5, -25), (8, 4)),
            right=((-16, 2, 24), (-20, -2, 20)), wings=(((-21, 15, 23), (-2, 12, 20), (2, 0, 4)),
                                                      ((5, 19, 38), (-1, 12, 25), (2, 0, 3))),
            arc=((-16, -8, 10), (-8, -17, 3.5), (1, -19, 1.8), (9, -16, 3.5), (16, -9, 8))),
    replace(CHAMBER, turn=(3, -10, 0), right=((-14, 4, 35), (-16, -1, 29)), left=((15, -1, 25), (5, -8.5, 28.5)),
            wings=(((-17, 11, 19), (-1, 8, 21)), ((15, 12, 10), (-0.8, 8, 20))),
            arc=((14.5, -8, 7), (16, -8, 7.5), (17.5, -8, 8.2))),
)
POISE = Pose(hip=(-2, 0, 18), turn=(3, -20, 0), expr="stern", right=((-15, 3, 27), (-13, -2, 22)),
             left=((14, 5, 32), (13.5, -2, 39)), legs=((-6, -1), ((9, -6, 14), (10, 7.5, 15), (0.35, 0.5, -1))),
             wings=(((-2, 15, 11), (0.8, 9, 19)), ((24, 14, 24), (3, 11, 21))))
SPIRE = replace(POISE, hip=(-1.5, 1, 20.3), turn=(-19, -16, 0), look=(4, 0, 0), left=((15, -2, 28), (9.5, -9, 27)),
                legs=((-3.5, 1), ((3, -14, 27), (0.3, -7.6, 41), (0, -0.05, 1))),
                wings=(((1, 16, 12), (0.8, 10, 19)), ((22, 15, 23), (3, 12, 20))),
                arc=((16, -3, 37), (15, -7, 47), (9, -10, 56), (1, -12, 60)))
SPIRES = (
    POISE, SPIRE,
    replace(SPIRE, turn=(-21, -10, 0), wings=(((2, 17, 11), (0.8, 10, 19)), ((21, 16, 20), (3, 12, 19))),
            arc=((15, -7, 51), (8, -11, 58), (0, -12, 61), (-8, -11, 58), (-15, -7, 53))),
    replace(POISE, turn=(4, -24, 0), left=((14, 6, 32), (15, -1, 37.5)),
            wings=(((-3, 16, 10), (0.8, 9, 19)), ((22, 15, 21), (3, 11, 20))),
            arc=((-18, -6, 57), (-19.5, -6, 55.5), (-20.5, -6, 53.5))),
)
COILED = Pose(hip=(0, 0, 18.6), turn=(2, 22, 0), expr="stern", right=((-10, -9, 28), (-6, -11.5, 36)),
              left=((11, 20, 28), (12.5, 5, 30)), legs=((-2.8, -1), ((4, -4, 6), (4, 8.2, 7.6), (0, 1, -0.75))),
              wings=(((-9, 12, 11), (0.8, 8, 20)), ((11, 14, 9), (-0.8, 8, 20))))
WHEEL = replace(COILED, hip=(0, 4, 18.6), turn=(-8, -62, 0), right=((-9, 16, 26), (-10, 10, 25)),
                left=((9, -8, 28), (0, -9, 38)), legs=((-1.5, 5, 150), ((9, -7, 28), (5, -14, 27), (-0.25, -1, 0.1))),
                wings=(((2, 17, 11), (2, 12, 17)), ((12, -5, 10), (3, 11, 16), (2, 1, 0))),
                arc=((12, 2, 20.5), (12, -8, 21), (10, -15, 22.5), (7, -19.5, 25)))
WHEELS = (
    COILED, WHEEL,
    replace(WHEEL, turn=(-10, -70, 0), legs=((-1.5, 5, 165), ((9, -9, 32), (4, -13, 38), (-0.4, -0.6, 0.8))),
            wings=(((1, 18, 9), (2, 12, 16)), ((12, -4, 8), (3, 11, 15), (2, 1, 0))),
            arc=((11, -10, 20), (9, -17.5, 28), (6, -19.5, 36), (2, -13, 44))),
    replace(COILED, turn=(3, 17, 0), right=((-11, -8, 26), (-6, -12, 32.5)), left=((11, 20, 26), (12.5, 6.5, 31.5)),
            wings=(((-10, 14, 12), (0.8, 8, 20)), ((12, 16, 10), (-0.8, 9, 20))),
            arc=((-4, -15, 44), (-4, -13, 45), (-4, -11, 45.3))),
)
DIRECTIONS[8] = (_series("kick", *SWEEPS), _series("high_kick", *SPIRES), _series("roundhouse", *WHEELS),
                 _series("roundhouse_east", *WHEELS, mirror=True))

# Kamehameha: cupped at his left hip, thrust from both palms, then held in the glare of the beam.
CHARGE = Pose(hip=(0, 0, 15.6), turn=(6, 34, 0), look=(3, 0, 0), legs=((-9, -9), (9, 9)), expr="stern",
              right=((-1, -12, 20), (10, 2, 24)), left=((16, 9, 31), (12.5, 4, 28.5)),
              palms=((0.5, -0.4, 0.8), (0.5, -0.4, -0.8)),
              wings=(((-15, -4, 10), (-1, 8, 17)), ((9, 17, 12), (0, 10, 18))))
THRUST = replace(CHARGE, hip=(0, -1, 15.4), turn=(8, -8, 0), legs=((-9, 10), (9, -8)),
                 right=((-10, -8, 26), (-1.7, -21, 34.5)), left=((10, -8, 28), (1.7, -21, 33.3)),
                 palms=((-0.45, -0.2, 1), (0.45, -0.2, -1)), wings=_coat((16.5, 17, 10.5), (0.8, 10, 20)))
HOLD = replace(THRUST, hip=(0, 0, 15.2), turn=(5, -10, 0), lit=True, wings=_coat((19.5, 20, 18), (0.4, 13, 20), (3, 0, 4)))
BEAM = _series("kame", CHARGE, THRUST, HOLD)
BEAM_E = _series("kame_east", CHARGE, THRUST, HOLD, mirror=True)
# Toward the viewer he aims at the ground ahead, and away from the viewer over his head.
DOWN = {"right": ((-13, -6, 22), (-1.7, -15, 19)), "left": ((13, -6, 22), (1.7, -15, 18))}
OVER = {"right": ((-15, -5, 38), (-2, -9.5, 48.5)), "left": ((15, -5, 38), (2, -9.5, 48.5)), "look": (-4, 0, 0)}
BEAM_S, BEAM_N = (BEAM[:1] + _series("kame_"+name, replace(THRUST, **aim), replace(HOLD, **aim))
                  for name, aim in (("south", DOWN), ("north", OVER)))
DIRECTIONS[18] = tuple(keys + keys[-1:]*4 for keys in (BEAM_S, BEAM_N, BEAM, BEAM_E))


def build(char_name, pose_name):
    assert char_name == "cell_perfect"
    return Cell(POSES[pose_name]).draw()
