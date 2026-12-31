"""Bulma in her cropped orange jacket, free-handed or cradling Trunks."""
from dataclasses import dataclass, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_capsule, sd_ellipsoid, sd_round_box, smin


@dataclass(frozen=True)
class Pose:
    carry: bool = False
    blink: bool = False
    turn: tuple = (0, 0, 0)
    look: tuple = (-6, 0, 0)
    sway: float = 0
    shift: float = 0
    drop: float = 0
    width: float = 2.62
    rock: float = 0
    lead: int = 0
    passing: bool = False
    scold: bool = False
    ticks: str = ""
    burst: bool = False
    dots: bool = False


POSES = {}
BY_CID = {}


def _walk(carry, lead, passing):
    if passing:
        return Pose(carry=carry, lead=lead, passing=True, width=1.6, shift=lead * 0.68,
                    turn=(2, -2 * lead, lead), look=(-5, 0, -2 * lead),
                    sway=-0.46 * lead, rock=-0.16)
    return Pose(carry=carry, lead=lead, width=1.75, drop=1, shift=lead * 0.28,
                turn=(3, (3 if carry else 10) * lead, 2 * lead), look=(-6, 3 * lead, lead),
                sway=0.7 * lead, rock=0.18)


def _reaction(prefix, carry):
    # The rays are screen-left in both axial views and ahead in profile.
    # After the dots vanish the ROM holds the final drawing for two slots.
    settle = Pose(carry=carry, scold=True, drop=1.04, turn=(3, 0, 0), look=(-5, 0, 0),
                  sway=0.16, rock=0.23)
    burst = settle if carry else replace(settle, drop=0.19, turn=(-4, 0, 0), look=(-9, 0, 0), burst=True)
    sequences = []
    for view, suffix in (("front", ""), ("rear", "_back"), ("profile", "_side")):
        stem = prefix + "startled" + suffix
        last = prefix + "startled_2"
        if carry and view == "rear":
            last = stem + "_2"
        width = 1.83 if carry and view == "rear" else settle.width
        POSES[stem + "_0"] = replace(burst, ticks=view, width=width)
        POSES[stem + "_1"] = replace(settle, ticks=view, dots=True, width=width)
        POSES[last] = replace(settle, width=width)
        sequences.append((stem + "_0", stem + "_1", last, last))
    return (*sequences, sequences[2])


def _register(cid, prefix):
    idle = (prefix + "idle_0", prefix + "idle_1")
    POSES[idle[0]] = Pose(carry=cid == 24)
    POSES[idle[1]] = Pose(carry=cid == 24, blink=True, look=(-4, -2, 0), sway=-0.15, rock=0.35)
    walk = tuple(f"{prefix}walk_{i}" for i in range(4))
    for i, name in enumerate(walk):
        POSES[name] = _walk(cid == 24, -1 if i < 2 else 1, i % 2 == 1)
    # The near hand leads on both profiles. Reverse the gait, keeping the
    # band, cap and part on their anatomical sides.
    east = walk[2:] + walk[:2]
    BY_CID[cid] = ({0: idle}, {1: (walk, walk, walk, east), 4: _reaction(prefix, cid == 24)})


_register(23, "")
_register(24, "hold_")


COAT = ramp("MF_ORANGE", "GINGER_HI", "BOOT_MID", "BOOT_SH")
BOB = ramp("TURQ_HI", "TURQ_HI", "DOME_MID", "MINT_SH")
SHOE = ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_DEEP")


def _rig(p):
    data = _default_pose(torso_offset=(p.shift, 0, 2.85 - p.drop), torso_rot=p.turn,
                         head_offset=(0, (p.look[0] + 6) * 0.111, 0), head_rot=p.look, grid_pad=(40, 40, 64))
    rig = Rig(data, head_k=0.96)
    for i, s in enumerate((-1, 1)):
        hip = rig.world_of_torso((1.5 * s, 0, 8.15))
        phase = p.lead * s
        lift = 1.75 if p.passing and phase < 0 else 0
        stride = (0.85 if phase < 0 else 0) if p.passing else -3.72 * phase
        knee = (s * (p.width * 0.82) + p.shift, 0.5 * stride - 0.52 - p.drop * 0.69 - lift,
                6.65 + lift * 0.68 - p.drop * 0.42)
        roll = 0.8 if phase < 0 and not p.passing else 0
        ankle = (s * p.width, stride, 2.15 + lift + roll)
        toe = (s * (0.24 if phase else 0.9), -1.65, -1.1 - roll)
        rig.legs[i] = hip, knee, ankle, toe, not lift
        shoulder = rig.world_of_torso((4.15 * s, 0, 12.35))
        if p.carry:
            elbow = rig.world_of_torso((s * 5.6, -2.18, 9.52 - s * 0.38))
            hand = rig.world_of_torso((-1.6 + s * 1.33, -5.74, 9.38 + p.rock - s * 0.59))
        elif p.scold:
            elbow = rig.world_of_torso((s * 6.59, 0.69 if p.burst else 2.25, 10.35))
            hand = rig.world_of_torso((s * 4.05, -1.64 if p.burst else -0.68, 8.33))
        elif phase and not p.passing:
            elbow = rig.world_of_torso((s * 5.51, phase * 1.83, 9.72))
            hand = rig.world_of_torso((s * (5.21 + phase * 0.79), 4.08 * phase - 0.44, 8.53 + 0.31 * phase))
        else:
            elbow = rig.world_of_torso((s * 5.65, -0.15, 9.45))
            hand = rig.world_of_torso((s * 5.2, -0.75 - s * p.blink - 0.51 * phase, 6.35 + p.blink * 0.5))
        rig.arms[i] = shoulder, elbow, hand
    return rig


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for hip, knee, ankle, toe, _ in rig.legs:
        leg = sd_capsule(*xyz, *knee, *ankle, 1.1, 0.92)
        col = put(col, leg <= 0, shade(leg, RAMPS["skin"]))
        thigh = sd_capsule(*xyz, *hip, *knee, 1.65, 1.49)
        shin = sd_capsule(*xyz, *knee, *ankle, 1.49, 1.31)
        t = Rig.along(*xyz, knee, ankle)
        pants = np.maximum(smin(thigh, shin, 0.27), (t - 0.83) * 4)
        cloth = shade(pants, ramp("WHITE_HI", "WHITE_MID", "PALE_MID", "WHITE_SH"))
        back = (rig.Y > knee[1] + 0.78) & (np.abs(rig.X - knee[0]) < 0.92)
        cloth = put(cloth, back, P["WHITE_MID"])
        cloth = put(cloth, t > 0.73, P["NG_3"])
        col = put(col, pants <= 0, cloth)
        tip = np.add(ankle, toe)
        heel = np.add(ankle, (0, 0.44, -0.8))
        sneaker = sd_capsule(*xyz, *heel, *tip, 1.32, 1.27)
        color = shade(sneaker, SHOE)
        stripe = np.abs(Rig.along(*xyz, heel, tip) - 0.6)
        color = put(color, stripe < 0.17, P["WHITE_MID"])
        color = put(color, rig.Z < tip[2] - 0.55, P["RED_DEEP"])
        col = put(col, sneaker <= 0, color)
    rig.col = col


def _jacket(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    waist = sd_round_box(x, y, z, 0, 0, 8.65, 3.05, 1.86, 1.12, 0.87)
    col = put(rig.col, waist <= 0, shade(waist, RAMPS["white"]))
    belt = sd_round_box(x, y, z, 0, 0, 9.38, 3.17, 2.32, 0.48, 0.25)
    col = put(col, belt <= 0, P["BROWN_SH"])
    top = sd_round_box(x, y, z, 0, -0.3, 11.93, 3.2, 2.6, 2.14, 1.39)
    col = put(col, top <= 0, shade(top, RAMPS["red"]))
    jacket = sd_round_box(x, y, z, 0, 0, 11.89, 4.05, 2.88, 2.16, 0.89)
    opening = ax - 1.55 - 0.25 * (z - 10)
    lapel = (y < -1.7) & (opening < 0.79)
    color = shade(jacket, COAT)
    color = put(color, (y > 2.2) & (z > 10.6), P["GINGER_HI"])
    color = put(color, (y > 2.4) & (ax < 2.79) & (z > 10.77), P["MF_ORANGE"])
    color = put(color, lapel, P["SKIN_W_HI"])
    color = put(color, (z < 10.36) | (lapel & (opening < 0.32)), P["BOOT_MID"])
    rig.col = put(col, (jacket <= 0) & ((opening >= 0) | (y > -1.6)), color)


def _arms(rig, p):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for s, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.26, 1.04)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.05, 0.9)
        arm = smin(upper, fore, 0.3)
        color = shade(arm, ramp("SKIN_HI", "SKIN_MID", "SKIN_SHADE", "TAN_MID"))
        if s == 1 and not p.carry:
            t = Rig.along(*xyz, elbow, hand)
            band = np.maximum(fore - 0.23, np.abs(t - 0.57) - 0.15)
            arm = np.minimum(arm, band)
            color = put(color, band <= 0, P["PIC_MID"])
        col = put(col, arm <= 0, color)
        sleeve = np.maximum(upper - 0.28, (Rig.along(*xyz, shoulder, elbow) - 0.39) * 3)
        col = put(col, sleeve <= 0, shade(sleeve, COAT))
        palm = sd_round_box(*xyz, *hand, 1.08, 1.07, 1.21, 0.77)
        thumb = sd_ellipsoid(*xyz, hand[0] - s * 0.96, hand[1] - 0.5, hand[2] + 0.38, 0.53, 0.64, 0.66)
        fist = smin(palm, thumb, 0.24)
        col = put(col, fist <= 0, shade(fist, RAMPS["skin"]))
    rig.col = col


def _baby(rig, p):
    # The navy shape slopes down over a peach cheek. Its brim still peeks
    # past her right elbow from behind, even as the legs alternate.
    x, y, z = rig.Tx, rig.Ty, rig.Tz - p.rock
    wrap = sd_capsule(x, y, z, -3.4, -4.25, 11.85, 1.16, -3.76, 9.97, 1.67, 1.46)
    cloth = shade(wrap, RAMPS["grey"])
    cloth = put(cloth, np.abs(x + 0.62 * (z - 10)) < 0.36, P["NG_3"])
    col = put(rig.col, wrap <= 0, cloth)
    cheek = sd_ellipsoid(x, y, z, -3.77, -5.17, 12.62, 2.19, 2.36, 2.14)
    face = shade(cheek, RAMPS["skin"])
    lid = (y < -6.41) & (x > -3.72) & (x < -2.48) & (np.abs(z - 12.55 + 0.28 * (x + 3)) < 0.35)
    col = put(col, cheek <= 0, put(face, lid, P["BLINK_LASH"]))
    cap = sd_ellipsoid(x, y, z, -4.9, -4.55, 13.9, 2.36, 2.34, 2.37)
    brim = sd_ellipsoid(x, y, z - 0.45 * (x + 5), -5.17, -5.3, 13.61, 2.52, 2.73, 0.57)
    hat = smin(np.maximum(cap, 13.36 + 0.68 * (x + 5) - z), brim, 0.27)
    rig.col = put(col, hat <= 0, shade(hat, ramp("JEAN_DEEP", "NAVY_MID", "NAVY_SH", "NAVY_DEEP")))


def _face(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    mask, color, _ = chibi_head(x, y, z, RAMPS["skin"], ears=False)
    # A single eye wraps across a bevel, so the profile sees the same
    # pupil. Keep the cheeks under the outer end of each lash.
    plane = -5.61 + 0.68 * ax - 0.39 * np.maximum(ax - 2.45, 0)
    # Round off the facet under the eye, retaining the tip of the nose.
    cheek = sd_ellipsoid(x, y, z, 0, -0.86, 17.64, 5.24, 4.92, 3.31)
    color = put(color, ~mask & (cheek <= 0), shade(cheek, RAMPS["skin"]))
    mask |= cheek <= 0
    nose = sd_ellipsoid(x, y, z, 0, -5.36, 17.02, 0.59, 0.96, 0.57)
    mask &= (y >= plane - 0.35 * np.clip(17.2 - z, 0, 1.8)) | (nose <= 0)
    color = put(color, (y < plane + 0.68) & (ax > 0.5) & (z > 16.25), P["SKIN_HI"])
    # Front rows 10–13: KK / gB / WK / WB and a one-pixel outer lash.
    # The single skin column between the eyes straddles the centre line.
    u = ax * rig.head_k
    # The bevel lifts the outer lash when seen from above, so drop it to look level.
    v = (z - 16.32) * rig.head_k + 0.31 * (u - 1.5)
    front = (y < -2.52) & (u >= 0.5) & (u < 2.5)
    wing = (y < -1.99) & (u >= 2.5) & (u < 3.5)
    if p.blink:
        lid = (front & (v >= 0.5) & (v < 1.35)) | (wing & (v >= 1.35) & (v < 2.2))
        color = put(color, lid, P["EYE_PUPIL"])
    else:
        eye = front & (v >= 0) & (v < 3)
        color = put(color, eye, P["EYE_WHITE"])
        if p.scold:
            color = put(color, eye & (u < 1.5) & (v >= 1) & (v < 2), P["GEM_BLUE"])
        else:
            iris = eye & (u < 1.5)
            color = put(color, eye & (u >= 1.5) & (v >= 2), P["EYE_WHITE_S"])
            color = put(color, iris, P["GEM_BLUE"])
            color = put(color, iris & (v >= 1) & (v < 2), P["EYE_PUPIL"])
        lash = (front & (v >= 3) & (v < 4)) | (wing & (v >= 3) & (v < 4))
        color = put(color, lash, P["EYE_PUPIL"])
    mouth = (y < -4) & (ax < 0.96) & (np.abs(z - 15.42 - ax * 0.17) < 0.32)
    color = put(color, mouth, P["MOUTH"])
    if p.scold:
        color = put(color, (y < -4) & (ax < 0.71) & (np.abs(z - 15.69) < 0.59), P["SHOUT_IN"])
    rig.col = put(rig.col, mask, color)


def _hair(rig, p):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    x = x - p.sway * np.clip((22 - z) / 8, 0, 1)
    ax = np.abs(x)
    # Only the very top dips at the part. The longer fringe sweeps to
    # her right, leaving the other temple open above the outer lash.
    crown = sd_ellipsoid(x, y, z, 0, 0.33, 21.63, 6.43, 5.85, 6.06)
    notch = sd_ellipsoid(x, y, z, 0.28, -0.5, 28.18, 0.86, 1.69, 1.13)
    crown = np.maximum(crown, -notch)
    fall = np.clip((22 - z) / 8, 0, 1)
    back = y - 0.61 * fall
    # The half-shell leaves the cheek clear and flares behind the neck.
    depth = np.hypot(x, (back - 0.44) * 1.08)
    locks = np.cos(2.81 * x + 0.21 * y)
    edge = 14.16 + 0.5 * locks + 0.33 * np.cos(2.06 * y) + 0.034 * x**2
    radius = 6.22 + 0.15 * locks + 0.32 * fall - 0.14 * np.maximum(z - 21, 0)
    rear = np.maximum(depth - radius, edge - z)
    rear = np.maximum(rear, np.maximum(-0.88 - back, z - 22.33))
    side = sd_round_box(ax, back, z, 5.24, 0.2, 18.37, 1.12, 1.68, 4.54, 0.95)
    bob = smin(smin(crown, rear, 0.62), side, 0.48)
    # Raising the fringe toward the temples reveals the brow in profile.
    window = np.clip(2.1 - np.abs(x - 2.66), 0, 1.61)
    hem = 21.21 + 1.1 * window + np.clip(ax - 3.72, 0, 1.24)
    bob = np.maximum(bob, np.minimum(hem - z, -1.27 - y))
    for root, end, r in (
        (-2.32, (-4.63, -3.36, 21.27), 0.87),
        (-0.65, (-3.15, -4.43, 21.05), 0.79),
        (0.54, (-1.53, -5.18, 20.91), 0.68),
        (1.39, (0.12, -5.44, 21.55), 0.6),
        (2.65, (4.97, -2.45, 21.73), 0.98),
    ):
        lock = sd_capsule(x, y, z, root, -3.37 + 0.12 * root**2, 24.79, *end, 1.82, r)
        bob = smin(bob, lock, 0.23)
    color = shade(bob, BOB, t=(-0.16, -0.72, -0.92), curv_k=0.45)
    # Strands fan out from the part and thin toward the crown.
    fan = np.abs(np.sin(3.5 * np.arctan2(x, y - 0.6) + 0.5))
    color = put(color, (z > 22.6) & (z < 26.7) & (fan < 0.16 + 0.05 * (26.7 - z)), P["DOME_MID"])
    curtain = (y > -1.96) & (z < 23.2)
    color = put(color, curtain, P["TURQ_HI"])
    stripe = np.where(y > 3.37, x, back - 0.12)
    streak = np.abs(np.sin(1.33 * stripe + 0.16)) < 0.46
    bottom = edge + 1.71 + 0.56 * np.cos(1.4 * x)
    color = put(color, curtain & ((streak & (z < 21.24 + 1.68 * np.sin(stripe))) | (z < bottom)), P["DOME_MID"])
    color = put(color, curtain & ((streak & (z < 17.9)) | (z < edge + 0.53)), P["MINT_SH"])
    line = np.abs(np.sin((x - 0.37 * (z - 21.6)) * 1.64 + 0.89))
    bangs = (y < -2) & (z < 23.1 + 0.14 * x)
    color = put(color, bangs & ((line < 0.55) | (x > 1.4) | (z < 21.57)), P["DOME_MID"])
    color = put(color, bangs & (z < 21.31) & (line < 0.59), P["MINT_SH"])
    rig.col = put(rig.col, bob <= 0, color)


def _marks(rig, p):
    def point(r, height):
        x, y = {"front": (-r, -1.6), "rear": (r, 1.6), "profile": (0, -r)}[p.ticks]
        return x, y, height

    for r, h, dr, dh in ((8.67, 26.69, 1.28, 0), (7.51, 30.19, 0.95, 1.04), (4.34, 31.72, 0, 1.26)):
        if p.dots:
            tick = sd_round_box(rig.X, rig.Y, rig.Z, *point(r, h), 0.5, 0.5, 0.5, 0.04)
        else:
            tick = sd_capsule(rig.X, rig.Y, rig.Z, *point(r, h), *point(r - dr, h - dh), 0.51)
        rig.col = put(rig.col, tick <= 0, P["EYE_WHITE"])


def build(char_name, pose_name):
    assert char_name == "bulma_coat"
    p = POSES[pose_name]
    rig = _rig(p)
    _legs(rig)
    _jacket(rig)
    if p.carry:
        _baby(rig, p)
    _arms(rig, p)
    _face(rig, p)
    _hair(rig, p)
    if p.ticks:
        _marks(rig, p)
    return rig.finish()
