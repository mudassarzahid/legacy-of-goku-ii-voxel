"""King Cold (CharacterDef 74) in field pixels, facing -Y with his soles at Z=0."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, sd_round_box, smin

SKIN = ramp("FP_HI", "KC_MID", "FP_SH", "FP_DEEP")
TRIM = ramp("WHITE_HI", "MINT_HI", "MINT_HI", "NG_4")
CHEST = ramp("BANDANA_B_MID", "CB_DEEP", "CB_DEEP", "NAVY_SH")
SUIT = ramp("PINK_SH", "PINK_DEEP", "PINK_DEEP", "CP_DEEP")
TAIL = ramp("PINK_MID", "ENERGY_PINK_MID", "PINK_SH", "PINK_DEEP")
FLUSH = ramp("PINK_MID", "BANDANA_MID", "ENERGY_PINK_MID", "PINK_SH")
INK = P["HAIR_DEEP"]
PIVOT = 22
# Both profiles are drawn lit, so the key light stays close to the middle.
LIGHT = (-0.16, -0.5, 0.85)


@dataclass(frozen=True)
class Pose:
    cape: tuple
    tail: tuple
    hip: tuple = (0, 0, 22)
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    nod: tuple = (0, 0, 0)
    # (elbow, wrist, hand) and (knee, ankle, toe heading) in field pixels.
    right: tuple = ((-13.6, 1.5, 28.6), (-13, 0, 22.4), (-12.4, -0.6, 19))
    left: tuple = ((13.6, 1.5, 28.6), (13, 0, 22.4), (12.4, -0.6, 19))
    r_leg: tuple = ((-7.6, -2.6, 13), (-10.8, 0, 4), (-0.72, -0.7, 0))
    l_leg: tuple = ((7.6, -2.6, 13), (10.8, 0, 4), (0.72, -0.7, 0))
    fingers: tuple = ((), ())
    expr: str = "glare"
    ticks: tuple = ()
    wound: float = 0
    tear: tuple = ()
    pleat: float = 1
    flat: bool = False
    cuff: float = 1.2  # where the bare side of a forearm guard faces, from the front


def tint(d, material, t=(0.5, -0.05, -0.55)):
    return shade(d, material, t=t, light=LIGHT)


def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def _spline(points, n):
    """Uniform Catmull-Rom through the first axis, for the tail and both ways of the cape."""
    p = np.asarray(points, dtype=float)
    q = np.concatenate((2*p[:1]-p[1:2], p, 2*p[-1:]-p[-2:-1]))
    t = np.linspace(0, len(p)-1, n)
    i = np.minimum(t.astype(int), len(p)-2)
    f = (t-i).reshape((-1,)+(1,)*(p.ndim-1))
    a, b, c, d = q[i], q[i+1], q[i+2], q[i+3]
    return b + 0.5*f*((c-a) + f*((2*a-5*b+4*c-d) + f*(3*b-3*c+d-a)))


class Cold(Volume):
    def __init__(self, pose):
        super().__init__((136, 172, 152))
        self.p = pose

    @staticmethod
    def paint(col, d, material):
        color = tint(d, material) if isinstance(material, tuple) else material
        np.copyto(col, color, where=d <= 0, casting="unsafe")

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z-PIVOT), self.p.turn))

    def in_body(self, center, radii):
        """A region in the torso's own upright coordinates."""
        reach = (max(radii),)*3 if any(self.p.turn) else radii
        col, x, y, z = self.region(self.body(*center), reach)
        return col, *_inv_transform(x, y, z, self.p.hip, self.p.turn, (0, 0, PIVOT))

    def limb(self, a, b, r0, r1, color, bulge=0, flat=False):
        """A muscle or cuff. `color` sees the distance along it and the angle from the front."""
        a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
        axis = b-a
        length = np.linalg.norm(axis)
        axis /= length
        front = np.array((0, -1, 0)) if abs(axis[1]) < 0.9 else np.array((0, 0, 1))
        front = _unit(front - axis*(front @ axis))
        side = np.cross(axis, front)
        col, x, y, z = self.region((a+b)/2, abs(b-a)/2 + max(r0, r1) + bulge)
        dx, dy, dz = x-a[0], y-a[1], z-a[2]
        raw = (dx*axis[0] + dy*axis[1] + dz*axis[2])/length
        t = np.clip(raw, 0, 1)
        px, py, pz = (v - axis[i]*t*length for i, v in enumerate((dx, dy, dz)))
        d = np.sqrt(px*px + py*py + pz*pz) - (r0 + (r1-r0)*t + bulge*np.sin(np.pi*t))
        d = np.maximum(d, np.maximum(-raw, raw-1)*length) if flat else d
        turn = np.arctan2(px*side[0] + py*side[1] + pz*side[2], px*front[0] + py*front[1] + pz*front[2])
        self.paint(col, d, color(d, t, turn))

    @staticmethod
    def muscle(*lines):
        """Lit violet bands between dark strokes, each (angle, start, end) along the limb."""
        def color(d, t, turn):
            out = tint(d, SKIN, t=(0.42, -0.25, -0.65))
            for angle, start, end in lines:
                stroke = abs(turn - angle - 0.5*(t-0.5)) < 0.13
                out = np.where(stroke & (t > start) & (t < end), P["FP_SH"], out)
            return out
        return color

    @staticmethod
    def guard(side, face=1.2):
        """White plate wrapped round the inside, leaving the dark pink sleeve bare outside."""
        def color(d, t, turn):
            out = np.where((t < 0.13) | (t > 0.9), P["NG_4"], tint(d, TRIM, t=(0.2, -0.2, -0.8)))
            off = abs(turn + side*face)
            sleeve = np.where((abs(t-0.55) < 0.12) & (off < 0.3), P["PINK_SH"], P["PINK_DEEP"])
            out = np.where((abs(off - 0.98) < 0.12) & (t > 0.13), P["NG_3"], out)
            return np.where((off < 0.88) & (t > 0.28), sleeve, out)
        return color

    def leg(self, side, spec):
        knee, ankle, heading = map(np.array, spec)
        hip = self.body(4.4*side, 0, 21.5)
        self.limb(hip, knee, 4.15, 3.3, self.muscle((-0.15*side, 0.25, 0.85), (1.25*side, 0.2, 0.8),
                                                   (-1.45*side, 0.3, 0.9), (2.7, 0.2, 0.9)), 0.55)
        shin = ankle-knee
        self.limb(knee, knee+0.72*shin, 3.25, 2.5, self.muscle((0.5, 0.12, 0.6), (-0.55, 0.12, 0.6)), 0.35)
        self.oval(knee + (0, -1.5, -0.2), (2.0, 2.0, 1.7), SKIN)
        self.limb(knee+0.5*shin, ankle+0.06*shin, 3.35, 2.95, self.guard(side), 0, True)
        aim = _unit(heading)
        across = _unit(np.cross(aim, (0, 0, 1) if abs(aim[2]) < 0.8 else (0, 1, 0)))
        up = np.cross(across, aim)
        sole = ankle - 2.1*up
        self.bar(ankle, sole+0.7*aim, 2.5, SKIN, 2.1)
        self.bar(sole-1.5*aim, sole+3.1*aim, 1.9, SKIN, 2.05)
        for spread in (-1, 0, 1):
            root = sole + 2.6*aim + 1.35*spread*across
            tip = sole + (8.1-abs(spread)*0.9)*aim + 3.9*spread*across - 0.75*up
            self.bar(root, tip, 1.65, SKIN, 0.95)
            self.bar(tip, tip + 1.3*_unit(tip-root), 0.85, P["FP_DEEP"], 0.4)

    def arm(self, side, spec, fingers):
        elbow, wrist, hand = map(np.array, spec)
        shoulder = self.body(12.4*side, 1.5, 35.5)
        self.limb(shoulder, elbow, 3.5, 2.9, self.muscle((0.2*side, 0.3, 0.9), (-1.3*side, 0.2, 0.9)), 0.35)
        self.oval(elbow, (2.95, 2.95, 2.95), SKIN)
        self.limb(elbow + 0.1*(wrist-elbow), wrist, 3.3, 2.75, self.guard(side, self.p.cuff), 0.15, True)
        aim = _unit(hand-wrist)
        self.bar(wrist-aim, hand, 1.85, SKIN, 2.0)
        # None is a hand tucked under the other arm and () a fist.
        self.oval(hand, (2.1, 1.7, 2.1) if fingers is None else (2.5, 2.2, 2.4) if fingers else (2.75,)*3, SKIN)
        if fingers == ():
            for i in (-1.6, 0, 1.6):
                self.oval(hand + (i, -1.6, -0.9), (0.95, 1.3, 1.5), SKIN)
            for i in (-0.8, 0.8):
                self.bar(hand + (i, -2.9, -0.2), hand + (i, -2.5, -2.2), 0.26, P["FP_DEEP"])
        for finger in fingers or ():
            bend = hand + 0.55*np.array(finger)
            tip = hand + finger
            self.bar(hand, bend, 1.35, SKIN, 1.1)
            self.bar(bend, tip, 1.1, SKIN, 0.6)
            self.bar(tip, tip + 0.6*_unit(finger), 0.6, P["FP_DEEP"], 0.4)

    def torso(self):
        p = self.p
        col, u, v, h = self.in_body((0, 0, 32), (12, 10, 15))
        a = abs(u)
        # Bare neck and collarbones inside the armor's deep neckline.
        neck = smin(sd_capsule(u, v, h, 0, 0.4, 38, 0, -0.6, 45, 4.9, 3.7),
                    sd_ellipsoid(a, v, h, 4.6, 0, 39.2, 4.9, 4.6, 3.3), 1.4)
        skin = tint(neck, SKIN, t=(0.42, 0, -0.55))
        cords = (abs(a - 0.36*(h-38.2) - 0.4) < 0.36) & (h > 38.6) & (h < 43)
        skin = np.where((v < 0) & (cords | (h > 43.2) | ((a < 0.36) & (h < 41))), P["FP_DEEP"], skin)
        self.paint(col, neck, skin)
        ribs = smin(sd_ellipsoid(u, v, h, 0, 0.4, 32.4, 8.7, 5.2, 7.2),
                    sd_ellipsoid(u, v, h, 0, 0.3, 27.5, 6.9, 4.7, 4.2), 1)
        armor = smin(ribs, sd_ellipsoid(a, v, h, 4.4, -1.7, 33.3, 4.9, 4.4, 4.6), 0.6)
        armor = np.maximum(armor, h - 36.6 - 0.13*np.maximum(a, 1)**1.5)
        blue = tint(armor, CHEST, t=(2, 0, -0.75))
        # The glint is painted, like the drawing's: a hook on each breast from the same light.
        gx = np.where(u < 0, u+5.6, u-4.1) - 0.45*(h-34.2)
        glint = (v < -2) & (h > np.where(u < 0, 31.6, 33.6)) & (h < 36.3) & (abs(gx) < 0.95)
        halo = (v < -2) & (h > np.where(u < 0, 31, 32.8)) & (h < 36.8) & (abs(gx-0.4) < 1.5)
        blue = np.where(glint, P["BANDANA_B_MID"], np.where(halo, P["BLUE_HI"], blue))
        self.paint(col, armor, blue)
        # White sternum bar and the arched frame of the amber stomach plate.
        bar = sd_round_box(u, v, h, 0, -5.0, 35, 0.95, 1.6, 3.4, 0.4)
        self.paint(col, bar, np.where(u < -0.3, P["WHITE_HI"], np.where(u < 0.45, P["MINT_HI"], P["NG_3"])))
        arch = np.maximum(np.sqrt((u/5.2)**2 + ((h-27.4)/5)**2)*5 - 5, np.maximum(abs(v+3.7)-2.6, 27.4-h))
        core = np.maximum(a-3.4, abs(h-29.5)-1.7 + 0.35*np.maximum(a-1.8, 0))
        amber = np.where((a < 1) & (abs(h-29.5) > 0.5), P["A16_MID"], P["BROWN_MID"])
        frame = np.where(core < 0.45, P["NG_5"], np.where(u + 0.4*(29-h) < 0.6, P["WHITE_HI"], P["MINT_HI"]))
        self.paint(col, arch, np.where(core < 0, amber, frame))
        belt = np.maximum(sd_ellipsoid(u, v, h, 0, 0.2, 26.6, 7.5, 5.7, 7), abs(h-26.7)-1.3)
        self.paint(col, belt, np.where(abs(h-26.7) > 0.85, P["NG_4"], np.where(u < 1.8, P["WHITE_HI"], P["MINT_HI"])))
        trunks = sd_ellipsoid(u, v, h, 0, 0.2, 23.6, 7.35, 5.3, 4.35)
        trunks = smin(trunks, sd_ellipsoid(u, v, h, 0, -2.2, 21.8, 2.9, 3.1, 2.9), 0.6)
        trunks = np.maximum(trunks, h-25.5)
        sheen = (v < -2) & (abs(u+1) < 3.4 - 0.55*abs(h-22.8)) & (h > 20.2) & (h < 24.6)
        self.paint(col, trunks, np.where(sheen, P["NAVY_SH"], INK))
        # Collar trim climbs from the sternum round the neck to the nape.
        for side in () if p.flat else (-1, 1):
            line = ((0, -6.1, 37), (4, -5.7, 38.1), (7.3, -3.6, 40.6), (8.3, 0, 43.2), (6.8, 3.6, 44.6), (0, 6, 45))
            pts = [self.body(side*x, y, z) for x, y, z in line]
            for i, (b, c) in enumerate(zip(pts, pts[1:], strict=False)):
                tone = "WHITE_HI" if (side < 0) == (i % 2 == 0) else "MINT_HI"
                self.bar(b, c, 1.0, P["NG_4"])
                shift = np.array(_fwd_rotate((0, -0.45, 0.3), p.turn))
                self.bar(b+shift, c+shift, 0.8, P[tone])
            self.pauldron(side)

    def pauldron(self, side):
        """Black shoulder wing swept out and back, its white rim rising to a spike."""
        col, u, v, h = self.in_body((13.5*side, 3, 40), (10.5, 11.5, 7))
        u = u*side
        rim = 37.1 + 0.2*np.maximum(u-9, 0) + 0.05*np.maximum(v, 0)
        # Squared off at the neck and tapering to the spike, thinner toward its edge.
        y = (v-3.6)*(1 + 0.045*np.maximum(u-11, 0))
        d = sd_round_box(u, y, h + 0.18*(u-8) + 0.012*y*y, 13.2, 0, 38.6, 7.6, 8.8, 4.3, 3)
        d = smin(d, sd_capsule(u, v, h, 9, 2.6, 40.4, 19.6, 4.2, 39.6, 2.3, 1.5), 0.8)
        d = np.maximum(d, rim-h)
        fold = np.sin(u*1.05 + v*0.55)
        black = np.where((fold > 0.05) & (h > rim+1.7) & (h < 42.4), P["NAVY_SH"], INK)
        lip = np.where(np.sin(u*0.9*side + v*0.5) > -0.35, P["WHITE_HI"], P["MINT_HI"])
        color = np.where(h < rim+0.5, P["NG_4"], np.where(h < rim+1.35, lip, black))
        for x, y in ((9, -5.2), (18.6, -1.6), (18.8, 8.8), (10, 12.4)):
            stud = (u-x)**2 + (v-y)**2 + (h-rim-2)**2 < 1.5
            color = np.where(stud, P["MF_ORANGE" if side > 0 and x > 15 else "FIRE_HI"], color)
        self.paint(col, d, color)
        tip = [self.body(side*x, y, z) for x, y, z in ((19.4, 4.2, 40), (22.2, 4.6, 40.8), (23.6, 4.8, 41.2))]
        self.bar(tip[0], tip[1], 1.35, P["WHITE_HI"], 0.9)
        self.bar(tip[1], tip[2], 0.85, P["NG_3"], 0.5)

    def head(self):
        p = self.p
        base = self.body(0, -1, 44) + np.array(p.nod)
        col, x, y, z = self.region(base + _fwd_rotate((0, 0, 8), p.look), (15, 15, 15))
        u, v, h = _inv_transform(x, y, z, base, p.look, (0, 0, 0))
        a = abs(u)
        face = smin(sd_ellipsoid(u, v, h, 0, -0.6, 4, 4.9, 5.1, 4.6),
                    sd_round_box(u, v, h, 0, -2.4, 1.5, 3.1, 3.2, 2, 1.5), 0.8)
        self.paint(col, face, self.face(face, u, v, h))
        # Skull cap with cheek guards. The opening stays square, as in the drawing.
        cap = smin(sd_ellipsoid(u, v, h, 0, 0.7, 7.1, 7.05, 6.9, 6.35),
                   sd_round_box(u, v, h, 0, 1.6, 4.4, 6.5, 4.9, 3.3, 2.2), 0.7)
        # From the side the guards start behind the eyes, so the whole profile is bare.
        brim = h-5.75-0.1*a
        cap = np.maximum(cap, -np.maximum(brim, np.minimum(np.maximum(a-4.15, v+0.6), v+1.9)))
        shell = shade(cap, TRIM, t=(0.24, -0.35, -0.72), light=(-0.36, -0.62, 0.7))
        seam = ((h > 5.4) & (h < 6.3) & (v < -2.5) & (a < 4.8)) | ((a > 4.6) & (h < 7.4) & (abs(v-0.4) < 0.36))
        seam |= (h < 1.75) | ((abs(h-5.4) < 0.3) & (v > 1.5))
        self.paint(col, cap, np.where(seam, P["NG_4"], shell))
        self.gem(col, u, v, h)
        horn = np.full(cap.shape, 9.0)
        pts = _spline(((5.6, 1.6, 8.6), (8.5, 1.8, 9.8), (10.2, 1.5, 13), (10.7, 0.9, 16.6), (10.6, 0.2, 21)), 13)
        for i, (b, c) in enumerate(zip(pts, pts[1:], strict=False)):
            horn = np.minimum(horn, sd_capsule(a, v, h, *b, *c, 2.15-0.15*i, 2-0.15*i))
        ridge = (np.sin((h+0.9*a)*2.1) > 0.75) & (h < 15)
        self.paint(col, horn, np.where(ridge | (h > 17), P["NG_5"], tint(horn, RAMPS["grey"])))

    def gem(self, col, u, v, h):
        # Coordinates across the lens, whose axis tips a little above the brow.
        q = 0.8*(h-9.9) + 0.6*(v+3.3)
        lens = sd_ellipsoid(u, v, h, 0, -2.7, 9.7, 4.35, 4.75, 3.95)
        r = np.sqrt(u*u + q*q*1.15)
        lit = np.sqrt((u+1.1)**2 + (q-0.2)**2)
        color = np.where(r > 3.35, INK, P["MINT_SH"])
        color = np.where((lit < 2.35) & (r < 3.35), P["DOME_MID"], color)
        color = np.where((abs(u+1.4) < 1) & (abs(q-0.35) < 1.15), P["MINT_HI"], color)
        color = np.where((u > 0.9) & (q < 1.1 - 0.3*u), INK, color)
        self.paint(col, lens, color)

    def face(self, d, u, v, h):
        a = abs(u)
        front = v < -2
        out = tint(d, SKIN, t=(0.25, -0.25, -0.7))
        cheek = np.where(h < 3, P["PINK_SH"], P["PINK_DEEP"])
        out = np.where((a > np.where(h < 3, 2.9, 3.15)) & (v < 0.5), cheek, out)
        out = np.where(front & (a < 1) & (h > 1.9) & (h < 3.1), P["FP_HI"], out)
        if self.p.expr == "alarm":
            eye = front & (a > 0.85) & (a < 3.15) & (h > 2.85) & (h < 5.2)
            out = np.where(eye, P["EYE_WHITE"], out)
            out = np.where(eye & (a < 2.1) & (h < 4.1), P["BANDANA_DEEP"], out)
            mouth = front & ((u/1.75)**2 + ((h-0.55)/1.35)**2 < 1)
            out = np.where(front & (a < 1.6) & (h > 1.6) & (h < 2.35), P["MAG_MID"], out)
            return np.where(mouth, np.where(h > 0.9, P["RED_SH"], P["BANDANA_SH"]), out)
        lid = 4.5 + 0.24*(a-1)
        if self.p.expr == "blink":
            out = np.where(front & (a > 0.9) & (a < 3.8) & (h > 3) & (h < 3.55), P["FP_DEEP"], out)
        else:
            eye = front & (a > 0.85) & (a < 3.15) & (h > 2.9) & (h < lid)
            out = np.where(eye, np.where(a < 2, P["BANDANA_DEEP"], P["EYE_WHITE"]), out)
            out = np.where(front & (a > 0.5) & (a < 4) & (h >= lid) & (h < lid+0.6), P["FP_DEEP"], out)
        return np.where(front & (a < 1.5) & (abs(h-1.05-0.1*a) < 0.3), P["MAG_DEEP"], out)

    def tail(self):
        pts = _spline((self.body(0, 3.6, 22.5), *self.p.tail), 90)
        run = np.concatenate(((0,), np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))))
        total = run[-1]
        for (a, b), at in zip(zip(pts, pts[1:], strict=False), run, strict=False):
            left = total-at
            r = 2.45 - 0.7*at/total if left > 13 else 0.42 + 1.4*(left/13)**0.75
            rings = (SUIT, FLUSH, TAIL)[int(at % 3.3 / 1.1)]
            self.bar(a, b, r, P["NG_3"] if left < 3.5 else TRIM if left < 13 else rings)

    def cape(self):
        """A sheet through a grid of points, red toward the body and black outside."""
        p = self.p
        g = np.swapaxes(_spline(np.swapaxes(_spline(p.cape, 250), 0, 1), 380), 0, 1)
        s, u = np.meshgrid(np.linspace(0, 1, 250), np.linspace(-1, 1, 380), indexing="ij")

        def normals():
            n = np.cross(np.gradient(g, axis=1), np.gradient(g, axis=0))
            return n / (np.linalg.norm(n, axis=2, keepdims=True)+1e-9)
        out = normals()
        g = g + out*(p.pleat*s**0.8*np.sin(u*19 + 1.4*s))[..., None]
        out = normals()
        cu, cs, ru, rs, through = p.tear or (0, 9, 1, 1, False)
        tear = np.sqrt(((u-cu)/ru)**2 + ((s-cs)/rs)**2) + 0.09*np.sin(9*np.arctan2(s-cs, u-cu))
        lit = 0.72*out[..., 1] + 0.62*abs(out[..., 0]) + 0.3*abs(out[..., 2])
        red = np.where(lit > 0.6, P["BANDANA_SH"], np.where(lit > 0.38, P["BANDANA_DEEP"], P["RED_SH"]))
        # Black facing shows along both free edges and widens toward the hem.
        band = 1 - abs(u) - 0.03 - 0.15*s**2
        red = np.where(band < 0, np.where((band > -0.03) | (abs(u) > 0.97), INK, P["NAVY_SH"]), red)
        red = np.where((s > 0.975) & (band >= 0), P["RED_SH"], red)
        # Lit from either side because the outside faces the camera when it lifts up.
        sheen = abs(out[..., 1])*0.76 + abs(out[..., 0])*0.5 + out[..., 2]*0.64
        black = np.where(sheen > 0.8, P["NAVY_MID"], np.where(sheen > 0.45, P["NAVY_SH"], INK))
        black = np.where((s > 0.965) | (abs(u) > 0.975), INK, black)
        red, black = (np.where(tear < 1.3, P["BANDANA_DEEP"], c) for c in (red, black))
        origin = np.array((self.col.shape[2]//2, self.col.shape[1]//2, 0))
        for off, color in ((0.75, black), (0.4, black), (0, red), (-0.4, red), (-0.75, red)):
            i = np.floor(2*(g + out*off)).astype(int) + origin
            ok = ((tear > 1) | (not through)) & np.all((i >= 0) & (i < self.col.shape[::-1]), axis=2)
            x, y, z = i[ok].T
            self.col[z, y, x] = color[ok]

    def puncture(self):
        """The blast hole runs clean through the breastplate, his back and the cape."""
        col, u, v, h = self.in_body((0, 5, 33), (6, 18, 6))
        r = np.sqrt((u/1.05)**2 + (h-32.6-(self.p.wound < 2.4))**2)
        ragged = 0.35*np.sin(5*np.arctan2(h-32.6, u))
        burn = (r < 4.5+ragged) & (col != 0) & (v < 15)
        soot = np.where(r > 4+ragged, INK, np.where(r > self.p.wound+ragged+0.5, P["BANDANA_DEEP"], P["RED_DEEP"]))
        soot = np.where((v > -4) & (v < 5), P["RED_DEEP"], soot)
        np.copyto(col, soot, where=burn, casting="unsafe")
        col[np.broadcast_to(r < self.p.wound+ragged, col.shape)] = 0

    def draw(self):
        p = self.p
        self.cape()
        self.tail()
        for side, spec in ((-1, p.r_leg), (1, p.l_leg)):
            self.leg(side, spec)
        self.torso()
        if p.wound:
            self.puncture()
        for side, spec, fingers in zip((-1, 1), (p.right, p.left), p.fingers, strict=False):
            self.arm(side, spec, fingers)
        self.head()
        if p.flat:  # the crushed left shoulder's rim shows beside the arm
            self.bar((13, -7, 6), (17, -10, 3), 1, P["NG_4"])
            self.bar((13, -7.6, 6.4), (17, -10.6, 3.4), 0.8, P["MINT_HI"])
        for px, row, wide in p.ticks:
            x, z = 2*(px-28) + self.col.shape[2]//2, 2*(61-row)
            y = self.col.shape[1]//2 - 6
            self.col[z:z+2, y:y+2, x:x+2*wide] = P["WHITE_HI"]
        return clean_isolated(self.col)


def _drape(right=0, left=0, lift=0, forward=0):
    """The hanging cape. `right`/`left` push each hem corner out, `forward` brings one wing round
    in front of his body and sweeps the other one back, as the profile shows."""
    rows = (((0, 6.5, 41), (7, 7, 40), (13.5, 9, 38), (18.4, 9.5, 37.6)),
            ((0, 7.5, 32), (8, 7, 29), (15.5, 8.5, 27), (20.8, 9, 26)),
            ((0, 10, 23), (9, 8.5, 18), (18, 9, 14), (23.8, 7, 13)),
            ((0, 12.5, 17), (9.5, 10, 10.5), (18.8, 7, 2.6), (27, 3.5, 1)))
    front = (((13.5, 8, 38), (18.4, 6, 37.6)), ((15.4, 2.5, 27), (17.6, -4.5, 26)),
             ((14.8, -1.5, 15), (15.6, -9.5, 14)), ((13.6, -4, 4.4), (14.4, -14, 1.4)))
    back = (((13, 9, 38), (17, 13.6, 37.6)), ((14, 11, 28), (17, 16, 27)),
            ((14, 13, 17), (16.8, 18.6, 15)), ((13, 14, 6), (16.6, 21.6, 3.6)))
    out = []
    for i, row in enumerate(rows):
        t = (i/3)**2
        wings = []
        for side, push in ((-1, right), (1, left)):
            wing = row[:2] + (front if forward == side else back)[i] if forward else row
            wings.append([(side*(x + push*t*(x/27)), y, z + lift*t) for x, y, z in wing])
        out.append((*wings[0][:0:-1], *wings[1]))
    return tuple(out)


_CROSSED = dict(cuff=0.35, right=((-8.6, -5.4, 28.6), (3, -9.2, 33.2), (7.8, -4.4, 33.2)), fingers=(None, None),
                left=((9.2, -4, 28.6), (-0.8, -7.8, 30.4), (-5, -6.4, 31)))
_IDLE = Pose(_drape(), ((0.4, 6.5, 10.5), (3.5, 14, 5.6), (13, 21, 8.6), (22, 21, 18), (27, 19, 27), (35, 17, 32)),
             **_CROSSED)
# In profile the tail streams straight behind and the far wing of the cape hangs in front.
_WEST = replace(_IDLE, cape=_drape(forward=-1),
                tail=((0, 8, 14), (0, 15, 10.5), (0, 23, 14), (0, 29, 22), (0, 36, 36)),
                r_leg=((-5, -4.4, 13), (-5.4, -4, 4), (-0.3, -1, 0)), l_leg=((5, -1.5, 13), (5.4, 2, 4), (0.3, -1, 0)))
_EAST = replace(_WEST, cape=_drape(forward=1), r_leg=((-5, -1.5, 13), (-5.4, 2, 4), (-0.3, -1, 0)),
                l_leg=((5, -4.4, 13), (5.4, -4, 4), (0.3, -1, 0)))
_PLANT = ((5, -1.4, 13), (4.8, 0, 4), (0.42, -1, 0))
_LIFTED = ((-4.8, -4.2, 13.4), (-4.6, 6.8, 12.4), (-0.1, -0.1, -1))
_AHEAD = ((-5.2, -4.6, 12.4), (-5.8, -5.5, 4), (-0.35, -1, 0))
_BEHIND = ((4.6, 0.6, 12.4), (4.8, 6, 4), (0.42, -1, 0))


def _flip(limb):
    return tuple((-x, y, z) for x, y, z in limb)


_LOW_TAIL = ((0, 6.5, 10.5), (0, 14, 5.6), (1, 22, 13), (-1, 26, 21), (0, 24, 29))
_PASS = Pose(_drape(), _LOW_TAIL, r_leg=_LIFTED, l_leg=_PLANT)
_STRIDE = Pose(_drape(right=-4, left=5, lift=1),
               ((0.4, 6.5, 10.5), (3.5, 14, 6.6), (13, 21, 12), (21, 21, 24), (27, 20, 34), (36, 18, 40)),
               hip=(0, 0, 21), r_leg=_AHEAD, l_leg=_BEHIND,
               right=((-14.4, 2, 27.4), (-15, 0.6, 21.4), (-15, 0, 17.6)),
               left=((13.8, 0, 27.6), (10, -7, 25.4), (8.6, -9.8, 25)))
_SPLAY = (((-0.6, -1, 6), (-5, -1.4, 3.2), (-6, -1.4, -0.8), (-3.6, -1.4, -4.4), (5, -2, -3.4)),
          ((-5, -2, -2.6), (1.4, -3.4, -3.6), (4.4, -2.4, -3), (7, -1, -2.4)))
_ALARM = Pose(_drape(right=0.5, left=1.5), ((0.4, 6.5, 10.5), (0.2, 13, 5.6), (3, 20, 8), (5, 24, 20), (3, 25, 29)),
              right=((-17.4, -0.4, 35.4), (-19.6, -4.8, 29.6), (-22.6, -7, 27.8)),
              left=((17, 0.6, 36), (21, -2.6, 33.6), (25, -4.6, 31.4)), fingers=_SPLAY, expr="alarm")


POSES = {}


def _series(name, *rows):
    keys = tuple(f"{name}_{i}" for i in range(len(rows)))
    POSES.update(zip(keys, rows, strict=False))
    return keys


def _blink(pose, tip):
    # Only the eyelids move in the drawing. The tail tip curls too, inside the same bounds.
    return replace(pose, expr="blink", tail=pose.tail[:-2] + tip)


_FRONT = _series("idle", _IDLE, _blink(_IDLE, ((28, 20, 25.4), (35, 18, 32))))
_W = _series("idle_west", _WEST, _blink(_WEST, ((0, 30, 20.6), (0, 36, 36))))
_E = _series("idle_east", _EAST, _blink(_EAST, ((0, 30, 20.6), (0, 36, 36))))
_WALK = _series(
    "walk", _PASS, _STRIDE,
    replace(_PASS, r_leg=_flip(_PLANT), l_leg=_flip(_LIFTED), tail=_flip(_LOW_TAIL)),
    replace(_STRIDE, cape=_drape(right=5, left=-4, lift=1), tail=_flip(_STRIDE.tail),
            r_leg=_flip(_BEHIND), l_leg=_flip(_AHEAD), right=_flip(_STRIDE.left), left=_flip(_STRIDE.right)))

_BURST = Pose(
    (((-20, 11, 39), (-14, 9, 40), (-7, 7, 41), (0, 6.5, 42), (7, 7, 41), (14, 9, 41), (20, 9, 42)),
     ((-25, 10, 38), (-17, 10, 34), (-9, 9, 34), (0, 8, 34), (9, 9, 34), (19, 9, 38), (28, 6, 42)),
     ((-28, 9, 32), (-19, 11, 27), (-10, 11, 27), (0, 10, 27), (11, 10, 28), (22, 9, 30), (33, 4, 34)),
     ((-28, 8, 24), (-17, 11, 21), (-10, 12, 23), (0, 11, 23), (12, 11, 25), (21, 9, 24), (34, 3, 21))),
    ((0.4, 6.5, 10.5), (1.6, 13, 6), (7, 17, 11), (10, 17, 22), (9, 18, 29)),
    turn=(-6, 0, 0), look=(-6, 0, 0), right=_ALARM.right, left=_ALARM.left, fingers=_SPLAY, expr="alarm", wound=3,
    ticks=((14, 6, 1), (15, 7, 1), (13, 10, 2), (15, 13, 1), (14, 14, 1)))
_REEL = replace(_ALARM, wound=2.3, turn=(-2, 0, 0), look=(4, 0, 0))
_DOUBLED = Pose(
    (((-19, -9, 32), (-13, -11, 34), (-6, -12, 35), (0, -12, 35), (7, -12, 34), (14, -10, 32), (20, -8, 29)),
     ((-25, -6, 36), (-15, -8, 44), (-6, -9, 47), (1, -9, 45), (8, -7, 38), (17, -6, 40), (25, -5, 38)),
     ((-28, 1, 33), (-16, 2, 46), (-6, 2, 52), (2, 2, 48), (9, 2, 39), (19, 1, 45), (29, 0, 41)),
     ((-27, 9, 25), (-15, 12, 33), (-6, 13, 40), (2, 13, 36), (10, 12, 30), (20, 10, 34), (30, 8, 31))),
    ((0, 11, 21), (3, 19, 15), (8, 24, 13), (12, 27, 18), (14, 26, 26)),
    hip=(-1, 3, 21), turn=(56, 0, -13), look=(17, 0, -5), expr="blink",
    right=((-19, -9, 30), (-22, -11, 26), (-24, -12, 23.6)), left=((17, -9, 19), (22, -10, 14), (25, -11, 11)),
    fingers=(((-2.4, -1, -4.6), (0.6, -1, -6), (3, -0.6, -4)), ((-3.6, -1, -4), (1.6, -1, -4.4), (5, -0.6, -2.4))),
    r_leg=((-8.6, -2, 13), (-13, 1, 4), (-0.9, -0.5, 0)), l_leg=((4.6, -3, 13), (7.4, 1, 4), (0.8, -0.62, 0)),
    tear=(0.02, 0.4, 0.15, 0.085, True))
_HEAP = Pose(
    (((-20, -6, 4), (-13, -9, 11), (-6, -13, 12), (1, -14, 12), (8, -13, 10), (15, -9, 11), (22, -7, 4)),
     ((-21, 1, 5), (-13, 0, 15.5), (-6, 0, 19), (1, 0, 18), (8, 0, 14), (16, 0, 14), (26, -1, 3)),
     ((-20, 12, 1), (-13, 12, 11), (-6, 12, 16), (1, 12, 16), (9, 11, 13), (18, 9, 10), (28, 6, 2)),
     ((-15, 24, 1), (-10, 27, 3), (-4, 29, 4), (2, 29, 4), (10, 28, 3), (18, 24, 2), (26, 16, 1))),
    ((6, 22, 3), (11, 30.5, 3.6), (18, 31, 8), (26, 27, 11), (34, 20, 21)),
    hip=(2, 14, 6.5), turn=(86, 0, 0), look=(31, 0, -6), nod=(-1, -5, -9), expr="blink",
    right=((-15, -8, 5), (-19.4, -11, 4), (-23, -12, 3.4)), left=((20, -9, 4), (25.6, -8, 4), (29.6, -7, 4.6)),
    r_leg=((-3, 7, 4), (-5, 15, 3.4), (0, 1, 0)), l_leg=((7, 7, 4), (8, 13, 3.4), (0, 1, 0)),
    tear=(0.08, 0.36, 0.09, 0.1, False), pleat=0.6, flat=True)

# He starts, then his head sinks a pixel. The drawn body is still. One hand twitches here.
_WARY = replace(_ALARM, nod=(0, 0, -1))
_TALK = _series(
    "talk",
    replace(_ALARM, ticks=((13, 5, 1), (14, 6, 1), (15, 7, 1), (11, 8, 2), (13, 9, 1), (12, 11, 3))),
    replace(_WARY, ticks=((13, 5, 1), (14, 6, 1), (11, 8, 2), (12, 11, 2))),
    replace(_WARY, ticks=((11, 6, 1), (9, 9, 1), (10, 12, 1)),
            right=(*_ALARM.right[:2], (-22.9, -7.2, 28.6)), left=(*_ALARM.left[:2], (25.2, -4.8, 30.6))),
    _WARY)
ANIMATIONS = {
    1: _WALK,
    3: _series("hurt", _BURST, _REEL) + _series("ko", _DOUBLED, _HEAP),
    4: _TALK,
}
DIRECTIONS = {0: (_FRONT, _FRONT, _W, _E)}


def build(char_name, pose_name):
    return Cold(POSES[pose_name]).draw()
