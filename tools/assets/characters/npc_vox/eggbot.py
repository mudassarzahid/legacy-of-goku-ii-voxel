"""Eggbot family (CharacterDefs 44-47: red, blue, gold, green) in GBA pixels, facing -Y."""
from dataclasses import dataclass, replace
import math

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _fwd_rotate, _inv_transform
from playable_vox.vox_io import clean_isolated, sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

_WHITE = (ramp("WHITE_HI", "NG_1", "BOAR_GREY", "NG_4"),
          ramp("NG_1", "BOAR_GREY", "NG_4", "NG_6"),
          ramp("BOAR_GREY", "NG_3", "NG_4", "NG_6"), P["NG_4"], P["NG_6"])
# Gold variant (cid 46) recolours both chassis and limbs in warm gold-orange with a red lens.
_GOLD = (ramp("FIRE_HI", "AMBER_HI", "MF_ORANGE", "GI_ORG_MID"),
         ramp("AMBER_HI", "FIRE_MID", "GI_ORG_MID", "BOOT_SH"),
         ramp("MF_ORANGE", "GI_ORG_MID", "BOOT_MID", "BOOT_SH"), P["GI_ORG_MID"], P["BOOT_SH"])
_RED = (ramp("EYE_GLOW_RED", "BANDANA_SH", "RED_SH", "RED_DEEP"), P["SNOUT_MID"], P["EYE_GLOW_RED"], P["RED_SH"])
_BLUE = (ramp("BANDANA_B_MID", "GEM_BLUE", "CB_SH", "CB_DEEP"), P["BANDANA_B_HI"], P["BANDANA_B_HI"], P["CB_SH"])
_GREEN = (ramp("PIC_HI", "PIC_MID", "PIC_SH", "PIC_DEEP"), P["A16_LIME"], P["A16_LIME"], P["PIC_SH"])


def _variant(body, accent):
    shell, pipe, claw, seam, deep = body
    acc, glint, flare, dim = accent
    return dict(shell=shell, pipe=pipe, claw=claw, seam=seam, deep=deep, acc=acc, glint=glint, flare=flare, dim=dim)


_VARIANTS = {
    "eggbot_red": _variant(_WHITE, _RED),
    "eggbot_blue": _variant(_WHITE, _BLUE),
    "eggbot_gold": _variant(_GOLD, _RED),
    "eggbot_green": _variant(_WHITE, _GREEN),
}

_INK = P["HAIR_DEEP"]
_BRIGHT = P["WHITE_HI"]
_CENTER = (0.0, 0.0, 16.5)
_LIGHT = (-0.16, -0.10, 0.98)


def _planted(ry, ly, yaw=14.0, kx=8.2, ax=7.6):
    return (((-kx, ry * 0.85, 6.6), (-ax, ry, 2.2), yaw, True),
            ((kx, ly * 0.85, 6.6), (ax, ly, 2.2), -yaw, True))


@dataclass(frozen=True)
class Pose:
    shift: tuple = (0.0, 0.0, 0.0)
    rot: tuple = (0.0, 0.0, 0.0)
    r_arm: tuple = ((-12.2, -0.8, 16.0), (-13.2, -1.6, 12.6))
    l_arm: tuple = ((12.2, -0.8, 16.0), (13.2, -1.6, 12.6))
    hood: tuple = (0.0, 0.0)
    # Wide knees bent outward and front/back separation so both legs stay separate in profile.
    r_leg: tuple = ((-8.2, 2.5, 6.6), (-7.5, 2.7, 2.2), 14.0, True)
    l_leg: tuple = ((8.2, -2.5, 6.6), (7.5, -2.7, 2.2), -14.0, True)
    eye: str = "open"
    sealed: bool = False
    arcs: tuple = ()
    ticks: tuple = ()
    mirror: bool = False


def _mx(p):
    return (-p[0], p[1], p[2])


def _mirror(pose):
    """Mirror limb and FX targets left-to-right rather than flipping the finished volume."""
    rk, ra, ry, rp = pose.l_leg
    lk, la, ly, lp = pose.r_leg
    return replace(
        pose,
        shift=(-pose.shift[0], pose.shift[1], pose.shift[2]),
        rot=(pose.rot[0], -pose.rot[1], -pose.rot[2]),
        r_arm=(_mx(pose.l_arm[0]), _mx(pose.l_arm[1])),
        l_arm=(_mx(pose.r_arm[0]), _mx(pose.r_arm[1])),
        hood=(pose.hood[1], pose.hood[0]),
        r_leg=(_mx(rk), _mx(ra), -ry, rp), l_leg=(_mx(lk), _mx(la), -ly, lp),
        arcs=tuple((_mx(a), _mx(b), _mx(c), r0, r1, r2) for a, b, c, r0, r1, r2 in pose.arcs),
        ticks=tuple((_mx(a), _mx(b), r) for a, b, r in pose.ticks),
        mirror=False,
    )


def _unit(v):
    n = np.linalg.norm(v)
    return v / (n if n > 1e-9 else 1.0)


class Eggbot(Volume):
    def __init__(self, variant, pose):
        super().__init__((96, 96, 96))
        self.v = _VARIANTS[variant]
        self.p = _mirror(pose) if pose.mirror else pose
        self.center = tuple(a + b for a, b in zip(_CENTER, self.p.shift, strict=True))

    def body_pt(self, x, y, z):
        rel = _fwd_rotate((x, y, z - _CENTER[2]), self.p.rot)
        return tuple(a + b for a, b in zip(self.center, rel, strict=True))

    def egg_shell(self):
        v, p = self.v, self.p
        col, x, y, z = self.region(self.center, (11.5, 11.5, 13.0))
        u, w, h = _inv_transform(x, y, z, self.center, p.rot, _CENTER)
        au = np.abs(u)
        # Anisotropic two-part egg: narrow tall dome steps cleanly out into a wider lower belly
        # in front/back (rx 4.9 -> 8.1), while staying a smooth taller-than-deep egg in profile.
        dome = sd_ellipsoid(u, w, h, 0.0, -0.05, 20.1, 4.9, 6.05, 6.15)
        belly = sd_ellipsoid(u, w, h, 0.0, 0.10, 14.3, 8.1, 6.65, 5.8)
        d_egg = smin(dome, belly, 0.80)

        # Flat front belly plate and matching rear hatch clipped closely to the egg curvature
        # so they sit proudly in front/back without jutting out as boxy slabs in profile.
        f_box = sd_round_box(u, w, h, 0.0, -5.75, 11.4, 3.6, 1.35, 1.90, 0.40)
        r_box = sd_round_box(u, w, h, 0.0, 5.95, 11.8, 3.6, 1.35, 2.00, 0.40)
        fplate = np.maximum(f_box, d_egg - 0.42)
        rplate = np.maximum(r_box, d_egg - 0.42)
        d_body = np.minimum(d_egg, np.minimum(fplate, rplate))

        step_seam = (np.abs(dome - belly) < 0.52) & (h > 15.8) & (h < 21.2)
        band_x = 4.2 + 0.30 * np.clip((19.1 - h) / 6.0, 0.0, 1.0)
        vert_seam = (np.abs(au - band_x) < 0.28) & (h > 9.0) & (h < 20.2) & (np.abs(w) > 2.0)
        f_border = (fplate <= 0.12) & (w < -5.7) & ((au > 3.15) | (np.abs(h - 11.4) > 1.50))
        r_border = (rplate <= 0.12) & (w > 5.9) & ((au > 3.15) | (np.abs(h - 11.8) > 1.60))
        # High diagonal dark groove running behind the eye on the flanks, masked off the rear face.
        diag_z = 20.4 + 0.56 * w
        diag_groove = (au > 3.1) & (au > np.abs(w) * 0.85) & (w > -1.4) & (w < 1.7) & (np.abs(h - diag_z) < 0.72)
        # Inset side panel framed on the lower flank.
        side_frame = ((au > 5.6) & (w > -3.4) & (w < 3.5) & (h > 11.0) & (h < 17.2)
                      & ((np.abs(w - 0.05) > 2.95) | (h < 11.5) | (h > 16.7)))
        seams = step_seam | vert_seam | f_border | r_border | side_frame

        d_carved = d_body + 0.28 * diag_groove
        sc = shade(d_carved, v["shell"], t=(0.72, 0.18, -0.34), light=_LIGHT)
        center_panel = (au < band_x - 0.25) & (np.abs(w) > 3.6) & (h > 9.2) & (h < 25.1)
        sc = np.where(center_panel & (sc == v["shell"][2]), v["shell"][1], sc)
        sc = np.where((fplate <= 0.0) & (w < -6.1) & ~f_border, v["shell"][0], sc)
        sc = np.where((rplate <= 0.0) & (w > 6.2) & ~r_border, v["shell"][1], sc)
        sc = np.where(seams, v["seam"], sc)
        sc = np.where(diag_groove, _INK, sc)

        ez = 21.0
        r_eye = np.sqrt(u * u + (h - ez) ** 2)
        if p.eye == "closed":
            sc = np.where((w < -3.6) & (r_eye >= 2.35) & (r_eye <= 2.9), v["seam"], sc)
            sc = np.where((w < -3.6) & (r_eye < 2.35), v["shell"][1], sc)
        else:
            sc = np.where((w < -3.6) & (r_eye >= 2.50) & (r_eye <= 3.10), v["pipe"][2], sc)

        slit = (((w < -4.2) & (np.abs(h - 17.5) < 0.48)) | ((w > 4.2) & (np.abs(h - 19.8) < 0.48))) & (au < 1.55)
        sc = np.where(slit, np.where(au < 0.72, v["acc"][1], v["acc"][2]), sc)

        if p.sealed:
            sc = np.where((au > 5.8) & ((w / 2.1) ** 2 + ((h - 17.2) / 2.6) ** 2 < 1.0), v["pipe"][2], sc)
            core = (au > 6.1) & ((w / 1.1) ** 2 + ((h - 17.2) / 1.65) ** 2 < 1.0)
            sc = np.where(core, np.where(w < 0.0, v["acc"][1], v["acc"][2]), sc)
        else:
            sock = ((au > 5.8) & ((w - 0.1) ** 2 + (h - 18.2) ** 2 < 1.85 ** 2)
                    | (au > 4.6) & (np.abs(w) < 3.4) & ((au - 6.0) ** 2 + (h - 9.6) ** 2 < 1.85 ** 2))
            sc = np.where(sock, _INK, sc)
        self.paint(col, d_carved, sc)

        if p.sealed:
            for side in (-1, 1):
                self.oval(self.body_pt(side * 6.4, 0.0, 10.6), (1.25, 1.75, 1.45), v["pipe"])
                self.oval(self.body_pt(side * 6.9, 0.1, 17.2), (0.85, 1.75, 2.25), v["pipe"])
                self.oval(self.body_pt(side * 7.4, 0.1, 17.3), (0.45, 0.9, 1.4), v["acc"])
        if p.eye != "closed":
            self._eye(col, u, w, h, ez)

    def _eye(self, col, u, w, h, ez):
        v, p = self.v, self.p
        # High in the upper dome and bulging ~1.2 px proud of the dome front while staying below
        # the crown line when viewed from behind.
        d_lens = sd_ellipsoid(u, w, h, 0.0, -5.05, ez, 2.65, 2.3, 2.65)
        front = (d_lens <= 0.0) & (w < -4.8)
        r2 = u * u + (h - ez) ** 2
        if p.eye == "flare":
            lc = np.where(np.sqrt(r2) < 1.55, _BRIGHT, v["flare"])
            lc = np.where((np.abs(u) < 0.50) & (np.abs(h - ez) < 0.80), v["acc"][1], lc)
        elif p.eye == "dark":
            lid = np.abs(h - ez) > 1.05
            pupil = (np.abs(u) < 0.72) & (np.abs(h - ez) < 0.85)
            lc = np.where(lid, shade(d_lens, v["pipe"], light=_LIGHT), np.where(pupil, _INK, v["dim"]))
        else:
            grad = u * 0.45 - (h - ez) * 0.55
            lc = np.where(grad > 0.70, v["acc"][2], v["acc"][1])
            lc = np.where(r2 > 2.25 ** 2, np.where(grad > 0.15, v["acc"][2], v["acc"][1]), lc)
            pupil = (np.abs(u) < 0.72) & (h >= ez - 1.05) & (h <= ez + 0.95)
            lc = np.where(pupil, _INK, lc)
            gx, gz = (-0.88, 0.98) if p.eye == "open" else (-0.70, 1.08)
            hi = ((u - gx) ** 2 + (h - (ez + gz)) ** 2) < 0.90 ** 2
            lc = np.where(hi & ~pupil, _BRIGHT if p.eye == "glint" else v["glint"], lc)
            if p.eye == "glint":
                ring = (((u + 0.90) ** 2 + (h - (ez + 1.05)) ** 2) < 1.22 ** 2) & ~pupil & ~hi
                lc = np.where(ring, v["glint"], lc)
            dot = ((u - 1.12) ** 2 + (h - (ez - 0.88)) ** 2) < 0.48 ** 2
            lc = np.where(dot & ~pupil, v["glint"], lc)
        np.copyto(col, lc, where=front, casting="unsafe")

    def shoulder_horns(self):
        v, p = self.v, self.p
        for idx, side in enumerate((-1, 1)):
            # Short sturdy armoured shoulder pipes jutting outward and UP above eye height with red caps.
            root = self.body_pt(side * 5.2, 0.1, 20.0)
            col, x, y, z = self.region((root[0] + side * 3.8, root[1], root[2] + 1.4), (6.2, 4.2, 4.8))
            rot = (p.rot[0], p.rot[1], p.rot[2] + side * p.hood[idx])
            u, w, h = _inv_transform(x, y, z, root, rot, (0.0, 0.0, 0.0))
            su = side * u
            pipe = sd_capsule(su, w, h, 0.0, 0.0, 0.1, 6.2, 0.35, 2.15, 1.65, 1.02)
            pipe = np.maximum(pipe, -h - 0.45 + 0.28 * su)
            fc = shade(pipe, v["pipe"], t=(0.66, 0.14, -0.35), light=_LIGHT)
            cap = (h > 0.35 + 0.28 * su) & (su > 1.4) & (su < 5.0) & (np.abs(w - 0.2) < 1.35)
            fc = np.where(cap, np.where(w < 0.15, v["acc"][1], v["acc"][2]), fc)
            under = (h < 0.02 + 0.28 * su) & (su > 1.8) & (su < 5.8)
            fc = np.where(under, _INK, fc)
            self.paint(col, pipe, fc)
            # Short shoulder strut under the pipe holds the arm outward with a clear dark gap beside the belly.
            self.bar(self.body_pt(side * 6.2, 0.0, 19.2), self.body_pt(side * 9.5, 0.0, 19.6), 1.05, _INK, 1.05)

    def arms(self):
        v, p = self.v, self.p
        for side, (el, wr) in zip((-1, 1), (p.r_arm, p.l_arm), strict=True):
            sh, e, w = map(np.array, (self.body_pt(side * 9.6, 0.0, 19.6), el, wr))
            self.bar(sh, e, 1.42, v["pipe"], 1.36)
            self.bar(sh + 0.30 * (e - sh), sh + 0.48 * (e - sh), 1.64, v["acc"], 1.62)
            self.oval(e, (1.50, 1.50, 1.50), v["pipe"])
            self.bar(e, w, 1.38, v["pipe"], 1.42)
            self.bar(e + 0.40 * (w - e), e + 0.58 * (w - e), 1.64, v["acc"], 1.62)
            axis = _unit(w - e)
            ref = np.array((0.0, 1.0, 0.0) if abs(axis[1]) < 0.85 else (0.0, 0.0, 1.0))
            perp = _unit(np.cross(axis, ref))
            cuff = w + 0.95 * axis
            self.bar(w, cuff, 1.58, v["claw"], 1.64)
            for prong in (-1.0, 1.0):
                base, mid, tip = (cuff + prong * 0.88 * perp,
                                  cuff + 1.7 * axis + prong * 1.55 * perp,
                                  cuff + 3.05 * axis + prong * 0.92 * perp)
                self.bar(base, mid, 0.78, v["claw"], 0.68)
                self.bar(mid, tip, 0.68, v["claw"], 0.50)

    def legs(self):
        v, p = self.v, self.p
        for side, (knee, ankle, fyaw, planted) in zip((-1, 1), (p.r_leg, p.l_leg), strict=True):
            hip = self.body_pt(side * 5.4, knee[1] * 0.65, 9.8)
            self.bar(hip, knee, 1.40, v["pipe"], 1.36)
            self.bar(knee, ankle, 1.36, v["pipe"], 1.52)
            self.oval(knee, (1.78, 1.78, 1.15), v["acc"])
            col, x, y, z = self.region(ankle, (5.8, 5.8, 4.0))
            cs, sn = math.cos(math.radians(fyaw)), math.sin(math.radians(fyaw))
            dx, dy = x - ankle[0], y - ankle[1]
            u, w, fz = dx * cs + dy * sn, -dx * sn + dy * cs, z - (ankle[2] - 2.2)
            hub = sd_ellipsoid(u, w, fz, 0.0, 0.0, 2.0, 1.92, 1.92, 1.45)
            toes = np.minimum(sd_capsule(u, w, fz, -0.55, -0.3, 1.25, -2.85, -2.35, 0.68, 1.06, 0.76),
                              sd_capsule(u, w, fz, 0.55, -0.3, 1.25, 2.85, -2.35, 0.68, 1.06, 0.76))
            heel = sd_capsule(u, w, fz, 0.0, 0.45, 1.25, 0.0, 2.50, 0.68, 1.08, 0.78)
            foot = smin(hub, np.minimum(toes, heel), 0.35)
            if planted:
                foot = np.maximum(foot, -z)
            fc = shade(foot, v["pipe"], t=(0.68, 0.16, -0.35), light=_LIGHT)
            fc = np.where(z < (0.76 if planted else ankle[2] - 1.55), v["deep"], fc)
            self.paint(col, foot, fc)

    def fx(self):
        for p0, p1, p2, r0, r1, r2 in self.p.arcs:
            pts = np.array((p0, p1, p2), dtype=float)
            lo, hi = pts.min(axis=0), pts.max(axis=0)
            col, x, y, z = self.region((lo + hi) / 2.0, (hi - lo) / 2.0 + max(r0, r1, r2) + 1.5)
            d = sd_bezier_spike(x, y, z, p0, p1, p2, r0, r1, r2, steps=16)
            np.copyto(col, _BRIGHT, where=(d <= 0.0) & (col == 0), casting="unsafe")
        for a, b, r in self.p.ticks:
            mid = tuple((u + w) / 2.0 for u, w in zip(a, b, strict=True))
            span = tuple(abs(u - w) / 2.0 + r + 1.2 for u, w in zip(a, b, strict=True))
            col, x, y, z = self.region(mid, span)
            d = sd_capsule(x, y, z, *a, *b, r, r * 0.72)
            np.copyto(col, _BRIGHT, where=(d <= 0.0) & (col == 0), casting="unsafe")

    def finish(self):
        col = clean_isolated(self.col)
        occ = col != 0
        if not occ.any():
            return col
        _, sy, sx = col.shape
        xs, ys, zs = (np.flatnonzero(occ.any(axis=a)) for a in ((0, 1), (0, 2), (1, 2)))
        kx = int(math.ceil(max(sx / 2.0 - xs[0], xs[-1] + 1 - sx / 2.0))) + 1
        ky = int(math.ceil(max(sy / 2.0 - ys[0], ys[-1] + 1 - sy / 2.0))) + 1
        x0, y0 = max(0, sx // 2 - kx), max(0, sy // 2 - ky)
        col = col[: zs[-1] + 2, y0: y0 + 2 * min(ky, sy // 2), x0: x0 + 2 * min(kx, sx // 2)]
        assert max(col.shape) <= 255, f"grid too large: {col.shape}"
        return np.ascontiguousarray(col)

    def draw(self):
        if not self.p.sealed:
            self.legs()
        self.egg_shell()
        if not self.p.sealed:
            self.shoulder_horns()
            self.arms()
        self.fx()
        return self.finish()


_IDLE_SIDE = Pose()
# Seen from the front or behind both feet stand level, the stagger only serves the profile.
_IDLE = replace(_IDLE_SIDE, r_leg=((-8.2, 0.0, 6.6), (-7.5, 0.0, 2.2), 14.0, True),
                l_leg=((8.2, 0.0, 6.6), (7.5, 0.0, 2.2), -14.0, True))
_WALK_STRIDE = Pose(shift=(0.0, 0.0, -0.2), rot=(3.0, -6.0, -2.5),
                    r_arm=((-11.6, -2.0, 15.8), (-12.4, -3.8, 12.6)),
                    l_arm=((11.6, 1.6, 15.4), (12.4, 3.0, 12.2)),
                    r_leg=((-8.4, 2.6, 6.2), (-8.0, 3.2, 2.2), 12.0, True),
                    l_leg=((8.4, -2.8, 6.2), (8.0, -3.2, 2.2), -12.0, True))
_WALK_PASS = Pose(shift=(0.8, 0.0, 1.0), rot=(2.0, 3.0, 6.0),
                  r_arm=((-11.8, 0.4, 16.2), (-12.6, -0.6, 13.0)),
                  l_arm=((11.8, -0.6, 16.0), (12.6, -1.6, 12.6)),
                  r_leg=((-8.2, -0.8, 8.0), (-7.8, -0.2, 4.8), 8.0, False),
                  l_leg=((8.4, -0.2, 6.4), (8.0, -0.2, 2.2), -10.0, True))

_HURT_JUMP = Pose(shift=(0.0, 0.2, 1.8), rot=(-10.0, 0.0, 0.0), eye="flare", hood=(10.0, 10.0),
                  r_arm=((-12.2, -0.4, 19.6), (-14.6, -1.6, 19.0)),
                  l_arm=((12.2, -0.4, 19.6), (14.6, -1.6, 19.0)),
                  r_leg=((-9.4, -2.4, 8.2), (-10.8, -4.8, 5.6), 34.0, False),
                  l_leg=((9.4, -2.4, 8.2), (10.8, -4.8, 5.6), -34.0, False))
_SEALED = Pose(shift=(0.0, 0.0, -0.8), eye="closed", sealed=True)
_TICKS_FRONT = (
    ((-9.2, 0.0, 20.4), (-11.2, 0.0, 21.8), 0.44), ((-9.6, 0.0, 17.6), (-11.8, 0.0, 17.8), 0.44),
    ((9.2, 0.0, 20.4), (11.2, 0.0, 21.8), 0.44), ((9.6, 0.0, 17.6), (11.8, 0.0, 17.8), 0.44),
    ((-9.2, 0.0, 9.4), (-11.2, 0.0, 8.0), 0.44), ((-8.0, 0.0, 7.4), (-9.5, 0.0, 5.6), 0.44),
    ((9.2, 0.0, 9.4), (11.2, 0.0, 8.0), 0.44), ((8.0, 0.0, 7.4), (9.5, 0.0, 5.6), 0.44),
)
# In profile (W @90 and E @270), +Y is rear and -Y is front: ticks sit upper-rear & lower-front.
_TICKS_SIDE = (
    ((0.0, 6.2, 23.6), (0.0, 8.0, 25.0), 0.46), ((0.0, 4.4, 24.8), (0.0, 5.6, 26.8), 0.46),
    ((0.0, 7.6, 21.2), (0.0, 9.6, 21.8), 0.46), ((0.0, -6.2, 7.8), (0.0, -8.0, 6.4), 0.46),
    ((0.0, -4.4, 6.6), (0.0, -5.6, 4.6), 0.46), ((0.0, -7.6, 9.6), (0.0, -9.6, 9.0), 0.46),
)
_UNFOLD = Pose(shift=(0.0, 0.0, 0.6), rot=(4.0, 0.0, 0.0), eye="dark", hood=(-6.0, -6.0),
               r_arm=((-11.6, -0.4, 17.2), (-11.4, -2.4, 16.0)),
               l_arm=((11.6, -0.4, 17.2), (11.4, -2.4, 16.0)),
               r_leg=((-8.8, -0.4, 7.2), (-9.2, -0.6, 4.0), 20.0, False),
               l_leg=((8.8, -0.4, 7.2), (9.2, -0.6, 4.0), -20.0, False))

_ST_FRONT = _planted(-2.2, 1.8, 12.0, kx=8.4, ax=8.0)
_ST_SIDE = _planted(-3.2, 3.2, 12.0, kx=8.4, ax=8.0)

# Front low flank sweep, rear overhead smash, profile far chop (anim 6) and near flat swipe (anim 7).
_FRONT_SWEEP = (
    Pose(shift=(0.4, 0.0, 0.0), rot=(3.0, -14.0, -2.0),
         r_arm=((-10.6, -1.2, 16.0), (-9.6, -4.2, 13.6)), l_arm=((12.2, 0.6, 15.6), (13.2, 0.2, 12.0)),
         r_leg=((-8.4, 1.8, 6.2), (-8.0, 2.2, 2.2), 14.0, True),
         l_leg=((8.4, -1.8, 6.2), (8.0, -2.2, 2.2), -12.0, True)),
    Pose(shift=(-0.6, -0.4, -0.2), rot=(6.0, 12.0, 3.0), hood=(4.0, 8.0),
         r_arm=((-10.4, -4.2, 12.4), (-9.2, -6.8, 6.0)), l_arm=((12.4, 1.2, 18.0), (14.2, 0.6, 16.6)),
         r_leg=_ST_FRONT[0], l_leg=_ST_FRONT[1],
         arcs=(((-13.4, -1.4, 21.0), (-15.8, -5.0, 11.4), (-11.0, -7.8, 1.8), 0.45, 1.35, 0.7),)),
    Pose(shift=(-0.2, -0.5, -0.3), rot=(8.0, 26.0, 2.0), hood=(4.0, 8.0),
         r_arm=((-6.0, -6.6, 10.6), (-1.2, -9.4, 6.0)), l_arm=((12.2, 1.4, 17.8), (13.6, 1.2, 16.2)),
         r_leg=_ST_FRONT[0], l_leg=_ST_FRONT[1],
         arcs=(((-14.4, -5.0, 10.4), (-11.8, -10.2, 1.8), (-0.4, -10.8, 4.0), 0.5, 1.45, 0.75),)),
    Pose(rot=(2.0, 8.0, 0.0),
         r_arm=((-11.6, -3.2, 16.0), (-11.0, -6.2, 14.2)), l_arm=((12.2, 0.2, 15.6), (13.4, -0.4, 12.0)),
         r_leg=((-8.4, -1.0, 6.2), (-8.0, -1.2, 2.2), 14.0, True),
         l_leg=((8.4, 1.0, 6.2), (8.0, 1.2, 2.2), -14.0, True),
         arcs=(((-11.8, -8.2, 18.0), (-8.0, -9.4, 11.2), (-3.2, -9.2, 4.6), 0.48, 1.1, 0.38),),
         ticks=(((-13.6, -7.6, 18.2), (-15.8, -7.6, 20.0), 0.52),
                ((-14.0, -7.6, 15.4), (-16.2, -7.6, 15.4), 0.52),
                ((-13.0, -7.6, 12.6), (-14.8, -7.6, 11.0), 0.50))),
)
_OVERHEAD = (
    Pose(shift=(-0.4, 0.0, 0.0), rot=(2.0, -14.0, 2.0),
         r_arm=((-12.4, 1.4, 15.6), (-14.0, 1.8, 12.0)), l_arm=((10.8, -1.4, 16.0), (10.0, -3.8, 14.2)),
         r_leg=((-8.4, 2.0, 6.2), (-8.0, 2.6, 2.2), 14.0, True),
         l_leg=((8.4, -2.0, 6.2), (8.0, -2.4, 2.2), -14.0, True)),
    Pose(shift=(-0.4, 0.0, 0.4), rot=(-4.0, -10.0, -4.0), hood=(20.0, 4.0),
         r_arm=((-11.2, 0.2, 24.4), (-8.8, -0.6, 29.6)), l_arm=((11.4, -1.2, 15.4), (13.0, -2.8, 14.8)),
         r_leg=((-8.4, 1.4, 6.2), (-8.0, 1.8, 2.2), 14.0, True),
         l_leg=((8.4, -1.4, 6.2), (8.0, -1.8, 2.2), -14.0, True),
         arcs=(((-14.6, 2.4, 11.0), (-16.0, 1.4, 22.4), (-9.8, 0.4, 31.4), 0.5, 1.4, 0.8),)),
    Pose(shift=(0.0, -0.2, 0.2), rot=(2.0, 12.0, 2.0), hood=(20.0, 0.0),
         r_arm=((-7.2, -1.8, 25.4), (-0.8, -2.4, 29.0)), l_arm=((11.4, -0.6, 15.2), (10.8, -3.0, 14.0)),
         r_leg=((-8.4, 0.8, 6.2), (-8.0, 1.2, 2.2), 14.0, True),
         l_leg=((8.4, -0.8, 6.2), (8.0, -1.2, 2.2), -14.0, True),
         arcs=(((-15.6, 1.8, 17.8), (-12.8, 0.6, 30.4), (-0.8, -1.0, 30.4), 0.5, 1.45, 0.85),)),
    Pose(rot=(3.0, 10.0, 0.0), hood=(8.0, 0.0),
         r_arm=((-12.0, -2.2, 18.0), (-14.2, -4.4, 17.0)), l_arm=((12.0, 0.4, 15.6), (13.2, 0.0, 12.0)),
         r_leg=((-8.4, 1.0, 6.2), (-8.0, 1.2, 2.2), 14.0, True),
         l_leg=((8.4, -1.0, 6.2), (8.0, -1.2, 2.2), -14.0, True),
         arcs=(((-4.0, 1.2, 28.4), (-10.2, 0.4, 24.6), (-15.4, -1.4, 19.2), 0.4, 0.95, 0.45),),
         ticks=(((-14.6, 0.6, 20.2), (-16.6, 0.6, 21.8), 0.50),
                ((-15.0, 0.6, 17.6), (-17.2, 0.6, 17.6), 0.50),
                ((-14.2, 0.6, 15.0), (-16.2, 0.6, 13.6), 0.50))),
)
_CHOP = (
    Pose(shift=(0.0, 1.0, 0.0), rot=(-4.0, -8.0, 0.0),
         r_arm=((-10.6, 1.6, 15.4), (-10.8, -1.2, 12.6)), l_arm=((11.2, 1.6, 15.6), (11.6, 0.2, 12.2)),
         r_leg=((-8.4, -2.2, 6.2), (-8.0, -2.8, 2.2), 12.0, True),
         l_leg=((8.4, 2.2, 6.2), (8.0, 2.8, 2.2), -12.0, True)),
    Pose(shift=(0.0, -0.8, 0.0), rot=(6.0, 12.0, 0.0), hood=(10.0, 0.0),
         r_arm=((-9.4, -6.2, 18.4), (-8.4, -12.8, 17.4)), l_arm=((11.4, 1.6, 15.4), (11.2, -0.4, 12.2)),
         r_leg=_ST_SIDE[0], l_leg=_ST_SIDE[1],
         arcs=(((-8.0, -4.6, 22.0), (-8.2, -10.4, 23.0), (-8.0, -15.8, 19.0), 0.5, 1.35, 0.7),)),
    Pose(shift=(0.0, -0.8, -0.2), rot=(10.0, 18.0, 0.0),
         r_arm=((-8.4, -8.2, 15.6), (-7.4, -12.4, 9.8)), l_arm=((11.6, 1.8, 15.6), (11.4, 0.2, 12.2)),
         r_leg=_ST_SIDE[0], l_leg=_ST_SIDE[1],
         arcs=(((-7.4, -7.4, 22.4), (-7.4, -15.4, 19.8), (-7.2, -14.2, 8.2), 0.55, 1.45, 0.65),)),
    Pose(rot=(2.0, 4.0, 0.0),
         r_arm=((-11.4, -2.2, 15.8), (-12.0, -4.4, 13.0)), l_arm=((11.8, 0.4, 15.8), (12.8, -0.6, 12.4)),
         r_leg=((-8.4, -2.4, 6.2), (-8.0, -2.6, 2.2), 14.0, True),
         l_leg=((8.4, 2.4, 6.2), (8.0, 2.6, 2.2), -14.0, True),
         arcs=(((-3.0, -9.6, 15.6), (-3.0, -13.2, 16.2), (-3.0, -11.0, 19.2), 0.45, 0.65, 0.40),),
         ticks=(((-3.0, -11.6, 20.0), (-3.0, -13.0, 20.6), 0.48),)),
)
_SWIPE = (
    Pose(shift=(0.0, 0.8, 0.0), rot=(-3.0, 14.0, 0.0),
         r_arm=((-11.2, -1.4, 15.8), (-12.0, -3.2, 12.8)), l_arm=((11.2, 3.4, 16.0), (11.0, 5.4, 14.4)),
         r_leg=((-8.4, -2.2, 6.2), (-8.0, -2.8, 2.2), 12.0, True),
         l_leg=((8.4, 2.2, 6.2), (8.0, 2.8, 2.2), -12.0, True)),
    Pose(shift=(0.0, -0.8, 0.0), rot=(6.0, -24.0, 0.0), hood=(0.0, 8.0),
         r_arm=((-11.6, 1.8, 15.8), (-12.8, 2.8, 12.8)), l_arm=((11.0, -5.0, 16.2), (9.0, -13.0, 16.4)),
         r_leg=_ST_SIDE[0], l_leg=_ST_SIDE[1],
         arcs=(((12.2, 3.8, 15.0), (12.8, -5.8, 14.2), (9.0, -16.8, 15.8), 0.75, 1.85, 1.0),)),
    Pose(shift=(0.0, -0.6, -0.2), rot=(9.0, -28.0, 0.0),
         r_arm=((-11.6, 1.8, 15.6), (-12.6, 2.6, 12.6)), l_arm=((10.2, -6.0, 14.0), (7.4, -11.4, 8.8)),
         r_leg=_ST_SIDE[0], l_leg=_ST_SIDE[1],
         arcs=(((11.2, -6.2, 18.0), (11.4, -16.4, 11.8), (8.2, -12.6, 4.8), 0.55, 1.5, 0.75),)),
    Pose(rot=(3.0, -10.0, 0.0),
         r_arm=((-11.6, 0.4, 15.8), (-12.8, -0.4, 12.4)), l_arm=((11.0, -3.4, 15.8), (9.6, -6.8, 14.0)),
         r_leg=((-8.4, -2.4, 6.2), (-8.0, -2.6, 2.2), 14.0, True),
         l_leg=((8.4, 2.4, 6.2), (8.0, 2.6, 2.2), -14.0, True),
         ticks=(((7.8, -8.0, 16.6), (7.8, -12.4, 18.6), 0.52),
                ((7.8, -8.4, 15.0), (7.8, -13.4, 15.0), 0.55),
                ((7.8, -8.0, 13.2), (7.8, -14.4, 7.4), 0.58),
                ((7.8, -7.4, 12.0), (7.8, -11.4, 6.0), 0.52))),
)

POSES = {
    "idle_0": _IDLE,
    "idle_1": replace(_IDLE, eye="glint"),
    "idle_side_0": _IDLE_SIDE,
    "idle_side_1": replace(_IDLE_SIDE, eye="glint"),
    "walk_0": _WALK_STRIDE,
    "walk_1": _WALK_PASS,
    "walk_2": replace(_WALK_STRIDE, mirror=True),
    "walk_3": replace(_WALK_PASS, mirror=True),
    "hurt_0": _HURT_JUMP,
    "hurt_1": replace(_SEALED, ticks=_TICKS_FRONT),
    "hurt_1_side": replace(_SEALED, ticks=_TICKS_SIDE),
    "hurt_2": _SEALED,
    "hurt_3": _UNFOLD,
}


def _series(stem, rows, mirror=False):
    names = tuple(f"{stem}_{i}" for i in range(len(rows)))
    for name, pose in zip(names, rows, strict=True):
        POSES[name] = replace(pose, mirror=mirror)
    return names


_FRONT_R, _FRONT_L = _series("punch_r", _FRONT_SWEEP), _series("punch_l", _FRONT_SWEEP, True)
_OVER_R, _OVER_L = _series("overhead_r", _OVERHEAD), _series("overhead_l", _OVERHEAD, True)
_CHOP_R, _CHOP_L = _series("chop_r", _CHOP), _series("chop_l", _CHOP, True)
_SWIPE_L, _SWIPE_R = _series("swipe_l", _SWIPE), _series("swipe_r", _SWIPE, True)

ANIMATIONS = {1: ("walk_0", "walk_1", "walk_2", "walk_3")}
DIRECTIONS = {
    0: (("idle_0", "idle_1"),) * 2 + (("idle_side_0", "idle_side_1"),) * 2,
    2: (("hurt_0", "hurt_1", "hurt_2", "hurt_3"), ("hurt_0", "hurt_1", "hurt_2", "hurt_3"),
        ("hurt_0", "hurt_1_side", "hurt_2", "hurt_3"), ("hurt_0", "hurt_1_side", "hurt_2", "hurt_3")),
    6: (_FRONT_R, _OVER_R, _CHOP_R, _CHOP_L),
    7: (_FRONT_L, _OVER_L, _SWIPE_L, _SWIPE_R),
}


def build(char_name, pose_name):
    assert char_name in _VARIANTS, f"Unknown eggbot variant: {char_name}"
    return Eggbot(char_name, POSES[pose_name]).draw()
