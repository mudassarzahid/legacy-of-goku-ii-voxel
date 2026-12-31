"""Bear mercenaries (CharacterDefs 90, 91 and 92) in field pixels, facing -Y with soles at Z=0."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_ellipsoid, smin

# The three sheets are the same drawings with other colours: (fur, armour trim).
# Each fur tone is a weave of two entries, as the palette has no brown as red as his.
BROWN = tuple(zip(ramp("CHESTNUT_MID", "DINO_RED_MID", "SKIN_DEEP", "BROWN_SH"),
                  ramp("DINO_RED_MID", "BROWN_MID", "SKIN_DEEP", "BROWN_SH"), strict=True))
BLUE = ramp("BANDANA_B_HI", "BANDANA_B_MID", "CB_SH", "CB_DEEP")
AMBER = ramp("BOOT_HI", "GI_ORG_MID", "BOOT_MID", "BOOT_SH")
COATS = {
    "bear_merc": (BROWN, AMBER),
    "bear_merc_blue": (tuple(zip(BLUE, BLUE, strict=True)), ramp("GREEN_HI", "EYE_SSJ", "GREEN_MID", "GREEN_SH")),
    "bear_merc_red": (tuple(zip(AMBER, AMBER, strict=True)),
                      ramp("EYE_GLOW_RED", "BANDANA_SH", "BANDANA_DEEP", "RED_SH")),
}
CLOTH = RAMPS["pale"]
LEATHER = ramp("DARK_DEEP", "HAIR_DEEP", "HAIR_DEEP", "HAIR_DEEP")
INK = P["HAIR_DEEP"]
# Centred, so the drawings that swap the sword hand can be mirrored whole.
LIGHT = (0, -0.5, 0.87)
WAIST = 9
REACH = 5.9
BLADE = 16


@dataclass(frozen=True)
class Pose:
    """Hands, feet and arcs in field pixels. The sword is in the right hand unless mirrored."""
    hip: tuple = (0, 0, 9)
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    sword: tuple = (-11.2, -6, 11.4)
    guard: tuple = (11.2, -2, 10)
    poles: tuple = ((-1, 0.8, -0.4), (1, 0.8, -0.4))  # where each elbow points
    blade: tuple = ((-0.05, -0.1, 0.99), (0, -1, 0))  # heading and cutting edge
    feet: tuple = ((-6, 1.5, 0, 0), (6, -1.5, 0, 0))  # x, y, lift, toe-down pitch
    sway: tuple = (0, 0, 0)  # scabbard tip
    expr: str = "glare"
    jaw: float = 0
    chest: float = 0
    arc: tuple = ()
    thick: float = 1.5
    ticks: tuple = ()
    mirror: bool = False


def _tint(d, material, t=(0.6, 0.02, -0.5), light=LIGHT):
    if isinstance(material[0], tuple):
        tone = shade(d, (0, 1, 2, 3), t=t, light=light)
        z, y, x = np.indices(d.shape)
        # A scrambled weave. A regular one lines up into bands on the slopes.
        pick = ((x*7 + y*13 + z*29) ^ (x*y + 3*z*x + 5*y*z)) >> 1 & 1
        return np.array(material, dtype=np.uint8)[tone, pick]
    return shade(d, material, t=t, light=light)


def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def _bend(root, target, length, pole):
    """Joint and end of a limb of two equal bones, stopping short when the target is too far."""
    root, target = np.asarray(root, dtype=float), np.asarray(target, dtype=float)
    span = np.linalg.norm(target-root)
    aim = (target-root)/span
    span = min(span, 1.98*length)
    out = _unit(np.asarray(pole) - aim*(aim @ pole))
    return root + aim*span/2 + out*np.sqrt(length**2 - span**2/4), root + aim*span


def _path(points):
    """Catmull-Rom interpolation through the points of a swing."""
    pts = np.asarray(points, dtype=float)
    padded = [pts[0], *pts, pts[-1]]
    out = [pts[0]]
    for a, b, c, d in zip(padded, padded[1:], padded[2:], padded[3:], strict=False):
        for t in np.linspace(0, 1, 9)[1:]:
            out.append(b + 0.5*t*((c-a) + t*((2*a-5*b+4*c-d) + t*(3*b-3*c+d-a))))
    return np.array(out)


class Bear(Volume):
    def __init__(self, pose, coat):
        super().__init__((78, 100, 92))
        self.p = pose
        self.fur, self.trim = COATS[coat]

    @staticmethod
    def paint(col, d, material):
        color = _tint(d, material) if isinstance(material, tuple) else material
        np.copyto(col, color, where=d <= 0, casting="unsafe")

    def body(self, x, y, z):
        return np.add(self.p.hip, _fwd_rotate((x, y, z-WAIST), self.p.turn))

    def in_body(self, center, radii):
        reach = (max(radii),)*3 if any(self.p.turn) else radii
        col, x, y, z = self.region(self.body(*center), reach)
        return col, *_inv_transform(x, y, z, self.p.hip, self.p.turn, (0, 0, WAIST))

    def leg(self, side, foot):
        x, y, lift, pitch = foot
        ankle = np.array((x, y, 3.3+lift))
        knee, ankle = _bend(self.body(3.7*side, 0, 8.4), ankle, 4.1, (0.5*side, -1, 0))
        rot = (pitch, 12*side, 0)
        col, x, y, z = self.region(ankle, (6, 6, 6))
        u, v, h = _inv_transform(x, y, z, ankle, rot, (0, 0, 3.3))
        boot = np.maximum(sd_ellipsoid(u, v, h, 0, -1.3, 0.7, 2.95, 4.1, 2.3), -h)
        self.paint(col, boot, np.where(h < 0.6, self.trim[3], _tint(boot, self.trim, (0.72, 0.3, -0.3))))
        self.bar(ankle + _fwd_rotate((0, 0.4, -1.2), rot), ankle + _fwd_rotate((0, 0.2, 0.9), rot), 2.05, INK)
        self.bar(self.body(3.6*side, 0, 8.4), knee, 3.7, CLOTH, 3.35)
        self.bar(knee, ankle + 0.3*(knee-ankle), 3.3, CLOTH, 2.35)

    def torso(self):
        fur, trim = self.fur, self.trim
        col, u, v, h = self.in_body((0, 0, 12.5), (10, 9, 8))
        belly = sd_ellipsoid(u, v, h, 0, 0, 11.4, 6.5, 5.3, 4.8)
        chest = sd_ellipsoid(u, v, h, 0, 0.4, 15.2, 7.5+self.p.chest, 5.9+self.p.chest, 4.1)
        d = smin(belly, chest, 1.2)
        a = np.abs(u)
        plate = np.where((v > 2) & (h > 13.9) & (abs(u-1.6-0.5*(h-15.4)) < 2.6) & (h < 16.4), P["NG_6"], INK)
        color = np.where((v < 0) & (a < 4.6), _tint(d, fur), plate)
        strap = (h > 13.9) & (h < 15.1) & (v < 0) & (a < 6)
        color = np.where(strap, np.where(abs(a-3.4) < 0.8, P["NG_2"], trim[2]), color)
        color = np.where(h < 13.9, INK, color)
        color = np.where(h < 13, trim[3], color)
        belt = (h < 12.2) & (h > 10.7)
        metal = np.where(a < 0.9, P["WHITE_HI"], np.where(a < 2.1, P["NG_3"], P["NG_5"]))
        color = np.where(belt, np.where(v < 0, metal, np.where(a < 3, P["NG_4"], P["NG_5"])), color)
        self.paint(col, d - 0.4*belt, color)
        # The sash hangs longer behind and parts over the trousers in front.
        skirt = sd_ellipsoid(u, v, h, 0, 0, 8.7, 7.5, 6.5, 4.6)
        hem = np.where(v < 0, 6.9 + np.clip(1.7 - 0.8*a, 0, 1.7), 6.4)
        skirt = np.maximum(np.maximum(skirt, h-10.8), hem-h)
        fold = (a < 0.5) & (v < 0)
        self.paint(col, skirt, np.where(fold | (h < hem+0.7), trim[3], _tint(skirt, trim, (0.5, 0.05, -0.6))))

    def collar(self):
        """A flared shoulder plate on each side, dark inside with a bright rim, joined behind the neck."""
        for side in (-1, 1):
            col, u, v, h = self.in_body((8*side, 2, 17.2), (8, 8, 7))
            a, b, c = _inv_transform(u, v, h, (7.4*side, 2, 17), (22, 0, 36*side), (0, 0, 0))
            d = sd_ellipsoid(a, b, c, 0, 0, 0, 4.5+self.p.chest, 5.9, 2.2)
            rim = (c < 0) | ((a/4.5)**2 + (b/5.9)**2 > 0.8)
            self.paint(col, d, np.where(rim, _tint(d, self.trim, (0.45, -0.3, -0.75)), INK))
        self.bar(self.body(-3.4, 5.6, 17.4), self.body(3.4, 5.6, 17.4), 1.1, self.trim)

    def arm(self, side, target, pole):
        shoulder = self.body(7.8*side, 0.8, 15.4)
        elbow, hand = _bend(shoulder, target, REACH, pole)
        along = _unit(hand-elbow)
        self.bar(shoulder, elbow, 3, self.fur, 2.6)
        self.bar(elbow, hand - 2.6*along, 2.5, self.fur, 2.2)
        self.bar(hand - 3.4*along, hand - 1.5*along, 2.5, LEATHER, 2.65)
        # Dark claws part the fingers of the big paw.
        col, x, y, z = self.region(hand, (3.6, 3.6, 3.6))
        d = sd_ellipsoid(x, y, z, *hand, 2.65, 2.65, 2.6)
        across = _unit(np.cross(along, (1, 0, 0) if abs(along[0]) < 0.8 else (0, 1, 0)))
        s = (x-hand[0])*across[0] + (y-hand[1])*across[1] + (z-hand[2])*across[2]
        t = (x-hand[0])*along[0] + (y-hand[1])*along[1] + (z-hand[2])*along[2]
        self.paint(col, d, np.where((t > 0.6) & (abs(abs(s)-0.9) < 0.3), INK, _tint(d, self.fur)))
        return hand

    def scabbard(self):
        a, b = self.body(7.2, 3.4, 11.5), self.body(9.4, 8.4, 5.4) + self.p.sway
        self.bar(a, b, 1.35, INK, 1.1)
        self.bar(b, b + 1.6*_unit(b-a), 1.25, self.trim, 0.9)

    def head(self):
        p, fur = self.p, self.fur
        center = self.body(0, -0.4, 19) + (0, 0, 2)
        col, x, y, z = self.region(center, (12, 12, 12))
        u, v, h = _inv_transform(x, y, z, center, np.add(p.look, (-10, 0, 0)), (0, 0, 0))
        a = np.abs(u)
        # High brow at the front, sloping back into heavy jowls.
        skull = sd_ellipsoid(u, v, h, 0, -0.1, 2.9, 6.5, 6.1, 5.6)
        jowl = sd_ellipsoid(u, v, h, 0, 0.7, -0.6, 8.6, 7.4, 4.3)
        d = smin(skull, jowl, 1.8)
        d = smin(d, sd_ellipsoid(u, v, h, 0, -4.2, 0.2, 3.1, 3.5, 3.4), 0.7)
        if p.jaw:
            d = smin(d, sd_ellipsoid(u, v, h, 0, -3.7, -3.4-1.5*p.jaw, 3.5, 3.5, 2.2), 0.5)
        # Lit from overhead: the rear drawings keep the whole nape bright.
        color = _tint(d, fur, (0.5, -0.42, -0.8), (0, -0.12, 0.99))
        color = np.where((v < -3) & (a < 3.6) & (abs(h+2.6) < 0.3), fur[3][0], color)
        front = v < -3.9
        # Eyes run round the bridge of the muzzle by angle, so each pupil stays on its corner.
        bend = np.degrees(np.arctan2(a/3.1, (-4.2-v)/3.5))
        brow = 1.7 + 0.32*a
        color = np.where(front & (abs(h-brow-0.45) < 0.5) & (a < 4.2) & (a > 0.7), fur[3][0], color)
        if p.expr == "glare":
            eye = front & (h < brow) & (h > 0.1) & (bend > 11) & (bend < 84) & (a < 3.7 - 0.8*(h < 0.9))
            pupil = np.where(h > 0.7, INK, P["NG_5"])
            white = np.where(a > 2.9, P["NG_2"], P["EYE_WHITE"])
            color = np.where(eye, np.where(bend < 41, pupil, white), color)
        else:
            color = np.where(front & (abs(h - 0.5 - 0.2*a) < 0.3) & (a > 0.8) & (a < 3.4), fur[3][0], color)
        if p.jaw:
            low, high = -3.7-1.7*p.jaw, -2.4
            mouth = (v < -4.8) & (h > low) & (h < high) & (a < 0.9 + 1.7*(high-h)/(high-low))
            teeth = (h < low+0.9) & (a > 0.7)
            color = np.where(mouth, np.where(teeth, P["NG_2"], P["BANDANA_DEEP"]), color)
        self.paint(col, d, color)
        self.paint(col, sd_ellipsoid(u, v, h, 0, -7.3, -1.05, 1.6, 1, 0.8), INK)
        ear = sd_ellipsoid(a, v, h, 5.4, 0, 6.3, 2.2, 1.6, 2.1)
        self.paint(col, ear, _tint(ear, fur, (0.75, 0.1, -0.4)))
        self.paint(col, sd_ellipsoid(a, v, h, 5.6, -1.2, 6, 1.3, 0.9, 1.2), INK)
        # The crest stands tall over the brow and thins to a stripe down the nape.
        turn = np.degrees(np.arctan2(h-2, -v))
        tall = np.clip(np.minimum((turn-36)/16, (142-turn)/64), 0, 1)
        crest = np.maximum(d - 0.45 - 2.7*tall, a - 0.5 - 0.85*tall)
        crest = np.maximum(crest, np.maximum(h-10.4, abs(turn-88)-64))
        self.paint(col, crest, INK)

    def scimitar(self, hand):
        aim = _unit(self.p.blade[0])
        edge = np.asarray(self.p.blade[1], dtype=float)
        edge = _unit(edge - aim*(aim @ edge))
        flat = np.cross(aim, edge)
        self.bar(hand - 2.3*aim, hand + 2.6*aim, 0.95, P["NG_5"])
        self.bar(hand + 2.5*aim - 1.1*edge, hand + 2.5*aim + 1.1*edge, 0.9, P["NG_4"])
        tip = hand + aim*(BLADE+2)
        col, x, y, z = self.region((hand+tip)/2, abs(tip-hand)/2 + 4)
        dx, dy, dz = x-hand[0], y-hand[1], z-hand[2]
        t, s, n = (dx*k[0] + dy*k[1] + dz*k[2] for k in (aim, edge, flat))
        f = np.clip((t-2)/BLADE, 0, 1)
        # A belly that swells past the middle, with a hooked spur on the back edge.
        s = s - 9*f*(1-f) + 1.4*f
        width = 0.75 + 1.35*np.sin(np.pi*np.clip(f, 0, 0.98)**1.25)
        back = width + np.where((f > 0.45) & (f < 0.62), (0.62-f)*9, 0)
        d = np.maximum(np.maximum(s-width, -s-back), abs(n)-0.75)
        d = np.maximum(d, np.maximum(2-t, t-2-BLADE))
        self.paint(col, d, np.where(s > -0.2, P["WHITE_HI"], np.where(s > -1.1, P["NG_2"], P["NG_3"])))

    def effects(self):
        if self.p.arc:
            pts = _path(self.p.arc)
            for i, (a, b) in enumerate(zip(pts, pts[1:], strict=False)):
                self.bar(a, b, 0.35 + self.p.thick*np.sin(np.pi*i/len(pts)), P["WHITE_HI"])
        for x, y, z in self.p.ticks:
            i, j, k = round(2*x) + self.col.shape[2]//2, round(2*y) + self.col.shape[1]//2, round(2*z)
            self.col[k:k+2, j:j+2, i:i+2] = P["WHITE_HI"]

    def draw(self):
        p = self.p
        for side, foot in zip((-1, 1), p.feet, strict=True):
            self.leg(side, foot)
        self.scabbard()
        self.torso()
        hand = self.arm(-1, p.sword, p.poles[0])
        self.arm(1, p.guard, p.poles[1])
        self.collar()
        self.head()
        if p.blade:
            self.scimitar(hand)
        self.effects()
        col = clean_isolated(self.col)
        return col[:, :, ::-1] if p.mirror else col


POSES = {}


def _series(name, *rows, mirror=False):
    keys = tuple(f"{name}_{i}" for i in range(len(rows)))
    POSES.update((key, replace(pose, mirror=mirror)) for key, pose in zip(keys, rows, strict=True))
    return keys


def _breathe(pose):
    """He blinks as the chest fills. The blade, the free paw and the scabbard follow."""
    x, y, z = pose.guard
    aim, edge = pose.blade
    return replace(pose, expr="blink", chest=0.3, guard=(x+0.2, y, z+0.6), sway=(0.3, 0, 0.3),
                   blade=((aim[0], aim[1]+0.03, aim[2]), edge))


_FRONT = Pose()
_SIDE = Pose(sword=(-8.6, -8, 9.8), blade=((0, -0.5, 0.85), (0, -1, 0)), guard=(9.5, -2.5, 11),
             feet=((-5, -2.6, 0, 0), (5.2, 2.4, 0, 0)))
_IDLE = _series("idle", _FRONT, _breathe(_FRONT))
_IDLE_SIDE = _series("idle_side", _SIDE, _breathe(_SIDE))

_LEFT_LEAD = ((-5, 4.5, 0.6, 14), (5, -4.5, 0, 0))
_RIGHT_LEAD = ((-5, -4.5, 0, 0), (5, 4.5, 0.6, 14))
_ON_LEFT = ((-4, 5, 2.6, 48), (4.4, -0.5, 0, 0))
_ON_RIGHT = ((-4.4, -0.5, 0, 0), (4, 5, 2.6, 48))
_EDGE = (0, -1, 0)
_A = Pose(hip=(0, 0, 8.2), turn=(5, 9, 0), look=(3, 0, 0), feet=_LEFT_LEAD, sword=(-9.8, -8, 11),
          guard=(13, 2.5, 11.5), sway=(0, 1, 0.6))
_B = Pose(hip=(0.8, 0, 9), turn=(4, 0, 2), feet=_ON_LEFT, guard=(12.6, 0, 10.6), sway=(1, 0.4, 0),
          blade=((-0.12, -0.45, 0.88), _EDGE))
_C = Pose(hip=(0, 0, 8.2), turn=(5, -9, 0), look=(3, 0, 0), feet=_RIGHT_LEAD, sword=(-12.6, -4.4, 9.4),
          blade=((-0.3, -0.62, 0.7), (-0.6, -1, 0)), guard=(11, -6, 11), sway=(0, -0.8, -0.3))
_D = replace(_B, hip=(-0.8, 0, 9), turn=(4, 0, -2), feet=_ON_RIGHT, guard=(12.2, -4, 10.6), sway=(-0.6, 0.4, 0.5))
_WALK = _series("walk", _A, _B, _C, _D)
_MARCH = _series("march", replace(_C, sword=(-12.6, -3, 9), blade=((0, -0.12, 1), _EDGE)))
_FOLDED = (9.6, -2.6, 11)
_STRIDE = _series(
    "stride",
    replace(_A, sword=(-10, -9, 11), blade=((0, -0.72, 0.66), _EDGE), guard=(9.6, -1, 10.6)),
    replace(_B, sword=(-10.6, -7.6, 13), blade=((0, -0.45, 0.88), _EDGE), guard=_FOLDED),
    replace(_C, sword=(-10.6, -6.6, 15.4), blade=((0, -0.3, 0.95), _EDGE), guard=(9.4, -4, 11)),
    replace(_D, sword=(-10.6, -7.6, 13), blade=((0, -0.45, 0.88), _EDGE), guard=_FOLDED))

_SPRAY = ((-11, -6, 26), (-10, -6, 26), (-9.4, -6, 28), (-10.2, -6, 29.2), (-7.6, -6, 29), (-7.6, -6, 30))
_FAINT = ((-10.4, -6, 26), (-9.4, -6, 28.6), (-6.6, -6, 30))
_HURT = _series(
    "hurt",
    Pose(hip=(0, 1, 8.8), turn=(-5, 0, 3), look=(-5, 0, 3), feet=_ON_RIGHT, sword=(-12, -6, 12), jaw=0.45,
         blade=((-0.3, -0.62, 0.72), (-0.6, -1, 0)), guard=(13, -1, 11.6), ticks=_SPRAY, sway=(0.6, 1.4, 1)),
    Pose(hip=(0, 2, 7.2), turn=(17, -5, -3), look=(15, 0, -4), feet=((-5, -5, 0, 0), (6, 3, 0, 0)),
         sword=(-10.4, -6, 12.4), blade=((-0.72, -0.62, 0.3), (0, -0.4, -1)), guard=(12.4, -3, 11.4), expr="blink",
         ticks=_FAINT, sway=(0.6, 2, 2)),
    Pose(hip=(0, 0.6, 8.8), turn=(4, 0, 1), look=(5, 0, 0), feet=_ON_LEFT, sword=(-12.2, -6, 10.6), expr="blink",
         blade=((-0.24, -0.55, 0.8), (-0.4, -1, 0)), guard=(12.6, -2, 10)))


def _flip(points):
    return tuple((-x, *rest) for x, *rest in points)


_REEL = _series(
    "reel",
    Pose(hip=(0, 1, 8.8), turn=(-5, 0, 3), look=(-5, 0, 3), feet=_ON_LEFT, sword=(-13, -4, 13), jaw=0.45,
         blade=((-0.1, 0.4, 0.75), _EDGE), guard=(14, 0, 13.4), ticks=_flip(_SPRAY), sway=(0.4, 1.4, 1)),
    Pose(hip=(-0.6, 2, 7.8), turn=(12, 6, -7), look=(9, 0, -5), feet=((-7, 4, 0, 0), (5, -4, 0, 0)), expr="blink",
         sword=(-14, -1, 8.6), blade=((-0.2, -0.75, -0.3), _EDGE), guard=(16, 3, 19), poles=((-1, 0.8, -0.4), (0.4, 0.5, -1)),
         ticks=_flip(_FAINT), sway=(2.4, 2, 2)),
    Pose(hip=(0, 0.6, 8.8), turn=(4, 0, 1), look=(5, 0, 0), feet=_ON_RIGHT, sword=(-13, -5, 11), expr="blink",
         blade=((-0.1, 0.25, 0.85), _EDGE), guard=(13.4, 0.5, 11)))
_FLINCH = _series(
    "flinch",
    Pose(hip=(0, 1, 9), turn=(-7, 0, 0), look=(-6, 0, 0), feet=((-5, -5, 0, 0), (5, 4.5, 0.6, 14)), jaw=0.45,
         expr="blink", sword=(-9.4, -7.4, 15.6), blade=((0, -0.24, 0.97), _EDGE), guard=(9.4, -3, 13.4),
         ticks=tuple((-3, x+2, z) for x, _, z in _SPRAY), sway=(0, 1, 0.6)),
    Pose(hip=(0, 2, 9), turn=(-11, 0, 0), look=(-11, 0, 0), feet=((-4.6, 5, 2, 40), (4.6, 0.6, 0, 0)), jaw=0.45,
         expr="blink", sword=(-9.6, -7, 11), blade=((0, -0.97, 0.12), (0, -0.2, -1)), guard=(10, 1, 12),
         ticks=tuple((-3, x+2, z) for x, _, z in _FAINT), sway=(0, 2.2, 2.4)),
    Pose(hip=(0, 0, 8.4), turn=(6, 0, 0), look=(6, 0, 0), feet=_LEFT_LEAD, expr="blink", sword=(-10, -8, 11),
         blade=((0, -0.76, 0.62), _EDGE), guard=(9.6, -3, 11)),
    replace(_SIDE, hip=(0, 0, 8.8), turn=(3, 0, -1), feet=_ON_RIGHT))

# Overhead slashes. The front view hides the raised blade behind his back,
# the rear view lays it across the crown and the profiles trail it behind.
_RAISED = Pose(turn=(-4, -10, 3), look=(-3, 0, 0), sword=(-11, 1.6, 24.4), poles=((-1, 0.2, -0.6), (1, 0.8, -0.4)),
               blade=((0.42, 0.42, -0.8), (0, 1, 0.3)), guard=(12.6, -3, 11), jaw=0.6,
               feet=((-6, 3, 0, 0), (6, -3, 0, 0)), sway=(0, 0.6, 0.6))
_SWUNG = Pose(hip=(0, -1, 9), turn=(6, 16, 0), look=(-2, 0, 0), sword=(-6, -9, 12), blade=(), guard=(13, 1.5, 11.6),
              feet=_ON_RIGHT, jaw=1, sway=(1, 1.6, 1.2),
              arc=((-6, -4, 31), (-12, -5, 30.6), (-15.6, -6, 26), (-15, -8, 20), (-11.6, -9.6, 14), (-6, -10.6, 9), (0, -11, 5.4)))
_LOW = Pose(hip=(0, -2, 6.8), turn=(16, 22, -3), look=(6, 0, 0), sword=(-3, -12, 7), blade=((0.86, -0.4, 0), (0, -0.4, -1)),
            guard=(14.4, 3, 16), poles=((-1, 0.4, -0.2), (0.6, 1, 0.6)), feet=((-8, 2, 0, 0), (7, -5, 0, 0)),
            arc=((-16, -4, 15.6), (-12, -8, 12.4), (-7, -11, 8.4)), thick=0.3, sway=(1, 2, 2))
_RISE = replace(_LOW, hip=(0, -1, 8), turn=(8, 14, -2), look=(2, 0, 0), sword=(-5, -10, 8.4), arc=(),
                blade=((0.14, -0.72, 0.66), _EDGE), guard=(14, 2, 14.4), sway=(0.6, 1, 1))
_REACH_BACK = replace(_RAISED, feet=((-5, -3.6, 0, 0), (5.6, 4, 0.5, 12)), guard=(9.6, -2, 11),
                      sword=(-11.4, 1.4, 24.6), blade=((0.25, 0.92, -0.26), (0, 0.3, 1)))
_CUT = replace(_SWUNG, turn=(8, 14, 0), sword=(-8, -11.6, 19), guard=(9.6, -1, 11), jaw=0,
               feet=((-5, -5, 0, 0), (5.6, 5, 0.6, 14)), thick=1.3,
               arc=((-7, 9, 29.4), (-7, 6, 30.8), (-7, -1, 31.6), (-7.4, -9, 29), (-8, -14, 23), (-8, -14.4, 17), (-8, -12.6, 11.6), (-8, -11, 9)))
_BURIED = replace(_LOW, hip=(0, -3, 6.6), turn=(24, 10, 0), look=(9, 0, 0), arc=(), sword=(-5.6, -12.6, 6.6),
                  blade=((0.8, -0.3, -0.12), (0, -0.4, -1)), guard=(9.6, -3, 9.6), poles=Pose.poles,
                  feet=((-5.4, -7, 0, 0), (6, 6, 0.4, 10)), sway=(1, 4, 3.4))
_RECOVER = replace(_RISE, hip=(0, -1, 8), turn=(9, 6, 0), sword=(-7, -9.4, 8), guard=(9.6, -2, 10), poles=Pose.poles,
                   blade=((0, -0.6, 0.78), _EDGE), feet=((-5.2, -5, 0, 0), (5.8, 5, 0.3, 8)))

DIRECTIONS = {
    0: (_IDLE, _IDLE_SIDE, _IDLE_SIDE, _IDLE_SIDE),
    # The rear view starts on the other foot.
    1: (_WALK, _MARCH+_WALK[3:]+_WALK[:2], _STRIDE, _STRIDE),
    2: (_HURT+_IDLE[:1], _REEL+_IDLE_SIDE[:1], _FLINCH, _FLINCH),
}
# Animation 7 is drawn with the sword and scabbard on the opposite sides.
for anim, hand in ((6, "r"), (7, "l")):
    left = hand == "l"
    front = _series("slash_"+hand, _RAISED, _SWUNG, _LOW, _RISE, mirror=left)
    rear = _series("chop_"+hand, replace(_RAISED, sword=(-10.4, 3, 25.8), blade=((0.93, 0.2, 0.28), (0, 0, 1)),
                                         feet=((-6, -2, 0, 0), (6, 3, 0, 0))),
                   replace(_SWUNG, feet=_ON_RIGHT, arc=((5, 0, 31), (-3, -1, 31.4), (-11, -2, 29), (-15, -3, 24), (-14.4, -4, 19), (-11, -5, 16))),
                   replace(_RISE, blade=((0.45, -0.75, 0.05), _EDGE)), mirror=left)
    buried = replace(_BURIED, blade=((0.45, -0.7, 0.5), _EDGE)) if left else _BURIED
    side = _series("cleave_"+hand, _REACH_BACK, _CUT, buried, _RECOVER, mirror=left)
    DIRECTIONS[anim] = (front, (*rear[:2], front[2], rear[2]), side, side)


def build(char_name, pose_name):
    return Bear(POSES[pose_name], char_name).draw()
