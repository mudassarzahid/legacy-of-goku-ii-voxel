"""Opening-scene poses and head, in sprite pixels about the skull centre."""
import numpy as np

from playable_vox.palette import P
from playable_vox.vox_io import (
    cel_ramp_4,
    sd_bezier_spike,
    sd_capsule,
    sd_ellipsoid,
    sd_round_box,
    sdf_light_and_crease,
    smin,
)


def _brace(pose, elbow, fist, hip, knee, ankle, toe):
    for side, key in ((-1, "r"), (1, "l")):
        pose[key + "_arm"] = tuple((side * x, y, z) for x, y, z in ((3.75, 0, 12.6), elbow, fist))
        pose[key + "_leg"] = tuple((side * x, y, z) for x, y, z in (hip, knee, ankle, toe))


def stage(name, src):
    """Keep the original joint tables intact for the older forms."""
    pose = src.copy()
    # Floating impact marks in the sprite would leave disconnected pieces.
    pose["marks"] = None
    if name.startswith("idle_"):
        pose.update(head_rot=(-10, 0, 0), skull=(0, -0.2, 19.95), flare=0.8)
        _brace(pose, (5.2, 0.1, 10.1), (6.05, -0.65, 7.4), (2.1, 0, 7.8),
               (2.55, -0.1, 5.1), (2.65, 0, 2.5), (0.48, -2.05, -1.1))
    elif name == "crouch_0":
        pose.update(head_rot=(-17, 0, 0), skull=(0, -0.95, 16.95), expr="wide", flare=1.0,
                    torso_offset=(0, 0, -3.1), torso_rot=(6, 0, 0))
        _brace(pose, (5.35, 0, 6.7), (6.45, -1.35, 4.55), (2.5, 0.5, 5),
               (3.4, -1.9, 3.65), (2.8, 0.4, 2.5), (0.55, -2, -1.1))
    elif name == "transform_0":
        pose.update(torso_offset=(0, 0.4, -2.1), torso_rot=(19, 0, 0),
                    skull=(0, -1.65, 17.3), head_rot=(8, 0, 0), expr="strain", flare=0.85)
        _brace(pose, (6.1, -0.5, 9.5), (8.25, -4.15, 12.55), (2.5, 0.6, 5.6),
               (3.85, -1.7, 4.2), (3.15, 0.25, 2.45), (0.55, -2, -1.05))
    elif name == "transform_1":
        pose.update(torso_offset=(0, -0.3, 0), torso_rot=(-8, 0, 0),
                    skull=(0, 0.35, 19.8), head_rot=(-34, 0, 0), expr="scream", flare=1.25,
                    hair_wind=(-0.37, 0))
        _brace(pose, (6.35, 0, 9.5), (8.95, -2.1, 11.85), (2.5, 0.1, 7.55),
               (3, -0.85, 5.05), (3.15, 0, 2.5), (0.65, -2.05, -1.1))
    elif name == "transform_2":
        pose.update(torso_offset=(0, -0.55, 0.3), torso_rot=(-15, 0, 0),
                    skull=(0, 1, 20.05), head_rot=(-43, 0, 0), expr="scream", erupt=True)
        _brace(pose, (6.25, 0.35, 9.85), (9, -2.5, 12.2), (2.55, 0, 7.9),
               (3.15, -0.55, 5.2), (3.2, 0, 2.5), (0.7, -2, -1.1))
    elif name == "transform_3":
        pose.update(torso_offset=(0, -0.45, 0.15), torso_rot=(-12, 0, 0),
                    skull=(0, 0.85, 19.9), head_rot=(-41, 0, 0), expr="scream")
        _brace(pose, (6.7, -0.15, 9.55), (9.3, -2.85, 12.05), (2.6, 0.1, 7.8),
               (3.35, -0.7, 5.1), (3.25, 0, 2.5), (0.85, -2, -1.1))
    elif name in ("crouch_1", "crouch_2"):
        low = name == "crouch_2"
        pose.update(head_rot=(34 if low else 19, 0, 0), flare=0.8,
                    torso_offset=(0, 0, -4 if low else -3.4),
                    skull=(0, -3.2, 13.25) if low else (0, -2.05, 14.35))
        elbow = (4.4, -6.45, 6.7) if low else (5.4, -5.35, 9.35)
        hand = (3.55, -10.35, 11.9) if low else (4.65, -8.85, 15.3)
        _brace(pose, elbow, hand, (2.35, 0.6, 4.65), (3.1, -2.15, 3.1),
               (2.75, 0.6, 2.45), (0.32, -1.95, -1.05))
    elif name.startswith("hurt_"):
        i = int(name[-1])
        pose.update(expr=("wince", "hurt", "hurt", "recover")[i], flare=(1, 1.35, 0.95, 0.65)[i],
                    head_rot=((-14, -8, 7), (10, -12, -9), (3, -9, 3), (-6, 0, 0))[i])
        _arms(pose, *(
            ((-5.8, 0, 10), (-5.8, -2.1, 8.55), (5.8, 0, 10), (5.8, -2.1, 8.55)),
            ((-5.45, -1, 9), (-2.4, -4.8, 9.3), (5.45, -1, 9), (3.4, -4.1, 8)),
            ((-4.9, -1, 9), (-1.9, -4.4, 9.1), (5, -1.6, 9.1), (1.75, -4.4, 7.5)),
            ((-5.35, -1, 10), (-2.7, -3.7, 9.6), (5.35, -1.1, 10), (4.6, -3.25, 8.2)),
        )[i])
    elif name.startswith("ko_"):
        pose.update(expr="ko", flare=0.85)
        if name == "ko_0":
            pose.update(head_rot=(2, -41, 12), expr="wide", hair_wind=(-0.55, -1.05))
            pose["r_leg"] = ((-2.6, 0, 7), (-4.2, -1.2, 4.9), (-4, -1.6, 2.5), (-1.25, -1.5, -1.05))
            _arms(pose, (-6, -1, 10), (-8, -3, 9.5), (6, 0, 10), (4, -3.3, 9))
        elif name == "ko_1":
            pose.update(head_rot=(-5, 65, 43), skull=(0, -6.55, 10.95), hair_wind=(0.35, -0.6))
            _arms(pose, (-5, -1.5, 6), (-4, -2.7, 2.4), (5, -2, 6.5), (4.6, -2.8, 2.05))
        else:
            rising = name == "ko_2"
            pose.update(head_rot=(-10 if rising else -4, 90, 90),
                        skull=(0, -7.15, 6.7 if rising else 6.05),
                        torso_rot=(84 if rising else 90, 0, 0))
            h = 3.25 if rising else 1.45
            _arms(pose, (-5.1, 0, 3), (-4.2, 3.3, h + 1.65), (5.45, 0, 2),
                  (5.8, 3.45, h))
    elif name.startswith(("walk_", "run_")):
        i = int(name[-1])
        sign = 1 if i < 2 else -1
        if name.startswith("walk"):
            pose.update(head_rot=(-9, -3*sign, 0), flare=0.8)
            if i % 2 == 0:
                _arms(pose, (-5.4, -1.8, 10), (-4.8, -4.2, 8.5), (5.6, 2, 10.7),
                      (6.5, 3.65, 9.45), sign)
            else:
                _arms(pose, (-5.5, 0, 10.3), (-5.85, -0.65, 7.55),
                      (5.5, 0.5, 10.3), (5.85, 0, 7.55), sign)
        else:
            pose.update(head_rot=(-5, -4*sign, -2*sign), flare=1.1)
            if i % 2 == 0:
                pose["torso_rot"] = (24, -15 * sign, 3.2 * sign)
                _arms(pose, (-5.15, 3, 11), (-6.25, 4.7, 13), (4.25, -4.1, 10),
                      (-0.55, -5.65, 9), sign)
                pose["r_leg"], pose["l_leg"] = _swap_legs(pose)
            else:
                _arms(pose, (-5.8, -1.4, 10.2), (-6.3, -4.45, 10.7),
                      (5.4, 0.15, 10.35), (4.75, -2.55, 8.4), sign)
    elif name.startswith("ki_blast_"):
        pose.update(ki_orb=None, expr="fierce", flare=0.8)
        if name == "ki_blast_0":
            pose.update(head_rot=(-7, 19, 0), torso_rot=(6, 30, 0), r_hand="fist")
            _arms(pose, (-3.8, -3.1, 10), (-1.5, -4.2, 8), (5.5, 1.5, 10.6), (6.4, -1.8, 12))
        elif name == "ki_blast_1":
            pose.update(head_rot=(2, -21, -6), torso_rot=(17, -45, -4))
            _arms(pose, (-5, 1, 10), (-4, 3, 9.6), (3, -4.8, 9.25), (2.4, -7.7, 6.4))
            pose["l_hand"] = "palm"
            pose["r_hand"] = "fist"
        else:
            pose.update(head_rot=(-6, 16, 0), torso_rot=(10, 38, 1))
            _arms(pose, (-3.6, -4.45, 9.45), (-2.3, -7.3, 6.8), (5.3, 1.4, 10), (6, 0, 11))
    elif name.startswith("punch_"):
        _punch(pose, int(name[-1]), 1 if name[6] == "r" else -1)
    elif name.startswith("kick_"):
        _kick(pose, int(name[-1]))
    return pose


def _arms(pose, right_elbow, right_hand, left_elbow, left_hand, sign=1):
    for side, e, h in ((-sign, right_elbow, right_hand), (sign, left_elbow, left_hand)):
        key = "r_arm" if side < 0 else "l_arm"
        pose[key] = (pose[key][0], (sign * e[0], *e[1:]), (sign * h[0], *h[1:]))


def _swap_legs(pose):
    return [tuple((-x, y, z) for x, y, z in pose[key]) for key in ("l_leg", "r_leg")]


def _punch(pose, i, sign):
    pose.update(expr="fierce", flare=(0.7, 1.2, 0.8, 0.7)[i])
    pitch, yaw, roll = ((-5, 9, -4), (1, -17, -6), (2, -20, -4), (-6, -10, -2))[i]
    pose["head_rot"] = (pitch, yaw * sign, roll * sign)
    pose["hair_wind"] = ((0, 0), (0.55, 0.65 * sign), (0.65, 0.85 * sign), (0.25, 0.35 * sign))[i]
    if i == 0:
        _arms(pose, (-3.75, -3.35, 10.8), (-1, -5.25, 10.2),
              (6.6, 1.1, 15.45), (9.6, -0.35, 18.35), sign)
    elif i == 1:
        pose["torso_rot"] = (17, -36 * sign, -6 * sign)
        _arms(pose, (-5.85, 1.5, 10), (-6.35, 2.25, 8.05),
              (3.45, -4.25, 9), (2.5, -7.65, 5.9), sign)
        pose["slash_arc"] = [((11*sign, -1, 16), (12*sign, -5, 5), (2.5*sign, -8, 5), 0.42, 1, 0.56, "white")]
    elif i == 2:
        _arms(pose, (-5.35, 1.65, 10.35), (-4.15, 3.85, 9.25),
              (-0.1, -5.35, 8.8), (-5.25, -7.8, 6.65), sign)
        pose["slash_arc"] = [((12*sign, -2, 13), (10*sign, -11, -1), (-5.6*sign, -8, 6), 0.45, 1.6, 0.6, "white")]
    else:
        _arms(pose, (-4.35, 2.95, 10.65), (-2.45, 5.55, 10.75),
              (-0.25, -5.65, 9.7), (-6.1, -6, 10.85), sign)
        pose["slash_arc"] = [
            ((-4*sign, -8, 6), (-8.4*sign, -7, 7.2), (-6.9*sign, -6.25, 10.2), 0.41, 0.8, 0.5, "white")
        ]


def _kick(pose, i):
    pose.update(expr="fierce", flare=(0.7, 1, 1.55, 0.6)[i])
    pose["head_rot"] = ((4, 32, 6), (1, -10, 7), (-5, -9, 4), (-7, 14, 0))[i]
    pose["hair_wind"] = ((0, -0.5), (0.15, 0.38), (0.4, -0.8), (0.2, -0.4))[i]
    if i == 0:
        _arms(pose, (-3.85, -3.3, 10.65), (0.85, -4.6, 10.55), (5.65, 0.75, 10), (5.85, -1, 8.7))
        pose["r_leg"] = ((-2, -0.5, 8), (-5.35, -2, 10), (-8.05, -3, 11.6), (-1.6, -0.8, 0.3))
    elif i == 1:
        _arms(pose, (-4.45, 0.7, 10.3), (-3.6, 2.45, 9.6), (5, -2.25, 10.6), (3.1, -5.2, 9.9))
        pose["r_leg"] = ((-2, -0.75, 8), (-3.65, -4, 9.8), (-5, -7.7, 11), (-1, -1.95, 0.35))
        pose["slash_arc"] = [((-8.6, -4.3, 15), (-12, -9, 10.5), (-6, -9, 10), 0.46, 1, 0.5, "white")]
    elif i == 2:
        _arms(pose, (-7.15, -0.7, 11.6), (-10.15, -1.85, 11), (6.45, 0, 12), (9, -0.5, 12.1))
        pose["r_leg"] = ((-1.8, -0.7, 8), (2.75, -4.5, 8), (6, -6.75, 6.6), (1.5, -1.6, -0.75))
        pose["l_leg"] = ((1.85, 0.4, 8), (-1.5, 0, 5.25), (-2.1, 0.25, 2.5), (-0.65, -2, -1.1))
        pose["slash_arc"] = [((-12, -5.25, 10.5), (-9, -12, 0), (7.5, -8, 5.7), 0.45, 1.65, 0.65, "white")]
    else:
        pose["r_leg"] = ((-1.65, -0.5, 8), (2.55, -3.4, 8.65), (5.25, -3.5, 7), (0.85, -1.4, -1))
        pose["l_leg"] = ((1.95, 0.5, 7.85), (-0.35, 0.65, 5), (-0.95, 0.75, 2.5), (0, -2, -1.1))
        _arms(pose, (-4.75, -2, 10), (-1, -4.85, 10.35), (4.5, 2, 10.9), (3, 3.5, 9.55))
        pose["slash_arc"] = [((3.75, -6.7, 2.65), (9, -6, 3.15), (7.2, -5.1, 6.25), 0.4, 0.86, 0.5, "white")]


def hand(x, y, z, elbow, centre, side, mode):
    x, y, z = x - centre[0], y - centre[1], z - centre[2]
    if mode == "palm":
        palm = sd_round_box(x, y, z, 0, 0, 0, 1.38, 1.19, 1.35, 0.68)
        for finger in (-1, 0, 1):
            tip = 1.78 if finger == 0 else 1.48
            pad = sd_capsule(x, y, z, 0.85 * finger, -0.45, 0.65, 0.92 * finger, -0.42, tip, 0.66, 0.45)
            palm = np.minimum(palm, pad)
        thumb = sd_capsule(x, y, z, -side, -0.35, -0.7, -side * 1.68, -0.5, 0.25, 0.64, 0.49)
    else:
        # Stand the knuckles upright when the forearm rises.
        raised = centre[2] > elbow[2] + 1
        palm = sd_round_box(x, y, z, 0, 0, 0, 1.38, 1.25, 1.42 if raised else 1.3, 0.92)
        if raised:
            # Curl the fingers around a raised fist, keeping the thumb on the inside.
            for knuckle in (-0.75, 0, 0.75):
                pad = sd_capsule(x, y, z, knuckle, -0.45, 1.02, knuckle, -1, 0.5, 0.61, 0.51)
                palm = np.minimum(palm, pad)
        thumb = sd_capsule(x, y, z, -side, -0.65, 0.45, -side * 0.55, -1.35, -0.14, 0.66, 0.58)
    return smin(palm, thumb, 0.15)


def _face(x, y, z, expr, gold):
    a = np.abs(x)
    shout = expr == "scream"
    taper = 1 - 0.1 * np.maximum(-z - 2.2, 0)
    face = sd_round_box(x / np.maximum(0.5, taper), y, z, 0, -0.3, -0.45, 5.12, 4.95, 4.95, 2.55)
    chin = sd_ellipsoid(x, y, z, 0, -2.75, -4.4, 2.95, 2.4, 1.8 if shout else 1.54)
    face = smin(face, chin, 0.65)
    nose = sd_ellipsoid(x, y, z, 0, -5.21, -2.4, 0.52, 0.63, 0.55)
    ear = sd_ellipsoid(a, y, z, 5.19, -0.15, -2.22, 1.17, 1.15, 1.84)
    skin = np.minimum(np.minimum(face, ear), nose)
    light, _ = sdf_light_and_crease(skin)
    c = cel_ramp_4(light + 0.25 * (y < -3), P["SKIN_W_HI"], P["SKIN_W_MID"],
                   P["SKIN_W_SHADE"], P["SKIN_W_DEEP"], 0.25, -0.2, -0.57)
    c[(ear < 0) & (a > 5.65) & (np.abs(z + 2.25) < 0.8) & (y < 0)] = P["SKIN_W_EAR"]
    front = (y < -3.3) & (a > 0.68) & (a < 4.05)
    if expr in ("scream", "strain", "hurt", "wince", "recover", "ko", "blink", "grief"):
        lid = -1.6 + (0.33 if shout else 0.06) * (a - 2.5)
        if expr in ("strain", "wince"):
            lid += 0.35 * (a - 2.4)
        elif expr in ("hurt", "grief"):
            lid += 0.37 * (1 - np.abs(a - 2.2))
        lashes = front & ((a > 1.08) if shout else True)
        c[lashes & (np.abs(z - lid) < (0.4 if shout else 0.34))] = P["BLINK_LASH"]
        c[lashes & (np.abs(z - lid) < (0.32 if shout else 0.26))] = P["EYE_BROW"]
        brow = -0.85 + (0.54 if shout else 0.28) * (a - 0.8)
        if expr in ("strain", "wince"):
            brow = -1.02 + 0.56 * (a - 0.8)
        elif expr in ("hurt", "grief", "ko"):
            brow = 0.05 - 0.26 * (a - 0.8)
    else:
        top = -0.76 + (0.33 if expr == "fierce" else 0.06) * (a - 1)
        eye = front & (z < top) & (z > -3.52 + 0.26 * (a - 2.55) ** 2)
        c[eye] = P["EYE_WHITE"]
        iris = eye & (a > 1.3) & (a < 2.55)
        c[iris] = P["BLUE_HI"]
        c[iris & (z > -2.58)] = P["BLUE_DEEP"]
        c[iris & (a < 1.98) & (z > -1.55)] = P["EYE_SPARK"]
        c[front & (np.abs(z - top) < 0.25)] = P["EYE_BROW"]
        brow = top + 0.66
    c[front & (np.abs(z - brow) < 0.5)] = P["SSJ_DEEP" if gold else "LAV_DEEP"]
    c[front & (np.abs(z - brow - 0.25) < 0.25)] = P["SSJ_BASE" if gold else "LAV_BASE"]
    if shout:
        mouth = (y < -3.4) & ((a / 1.73) ** 2 + ((z + 4.05) / 1.61) ** 2 < 1)
        mouth &= (nose > 0) | (z < -2.85)
        c[mouth] = P["RED_DEEP"]
        c[mouth & (z < -3.65) & (a < 1.35)] = P["SHOUT_IN"]
        c[mouth & (z < -4.75) & (a < 1.2)] = P["SALMON_SH"]
        c[mouth & (z > -3.32) & (a < 1.12)] = P["WHITE_HI"]
    elif expr in ("strain", "wince"):
        # A low corner on each side keeps the clenched teeth from reading as a smile.
        lip = z + 3.64 + 0.48 * a
        grit = (y < -4) & (a < 1.56) & (np.abs(lip) < 0.61)
        c[grit] = P["MOUTH"]
        c[grit & (lip < 0.12) & (a < 1.12)] = P["WHITE_HI"]
    else:
        width = 1.18 if expr in ("hurt", "grief") else 0.65
        mouth = (y < -4) & (a < width) & (np.abs(z + 4.23 + 0.18 * a) < 0.29)
        c[mouth] = P["MOUTH"]
    return skin <= 0, c


def _locks(x, y, z, base, paths):
    # The runner-up distance locates the crease between overlapping locks.
    best = base
    second = np.full_like(x, 100)
    for start, control, end, r0, r1 in paths:
        d = sd_bezier_spike(x, y, z, start, control, end, r0, r1, 0.35, steps=6)
        second = np.minimum(second, np.maximum(best, d))
        best = np.minimum(best, d)
    return best, second - best


def _lavender(x, y, z, pose):
    flare = pose.get("flare", 0.8)
    lift, drift = pose["hair_wind"] or (0, 0)
    y = y - np.maximum(0, z - 2) * lift * 0.38
    # Trailing strands lag behind a turn, including the tips beside the ears.
    x = x - drift * (0.34 * np.maximum(0, z - 2) + np.clip(-y - 2, 0, 4) * 0.26)
    z = z - np.maximum(0, np.abs(x) - 4.5) * (flare - 0.8) * 0.6
    nape = sd_ellipsoid(x, y, z, 0, 2.45, 0.3, 5.55, 3.75, 3.75)
    cap = sd_ellipsoid(x, y, z, 0, 0.55, 2.45, 6.05, 5.4, 4.75)
    paths = [
        ((-0.7, -3.1, 4.3), (-1.85, -6.75, 2.5), (-0.3, -5.65, -0.44), 1.83, 1.35),
        ((-1.6, 0, 5), (-3.85, 0, 6.95), (-4.25, -1.75, 9.05), 2.36, 1.52),
        ((-1.1, -1.5, 5), (-2.15, -1.8, 7.5), (-2.45, -1.4, 9.65), 1.88, 1.57),
        ((0.75, 0, 5.1), (1.1, -0.65, 8.25), (4.25, -0.35, 9.55), 2.45, 1.75),
        ((-1.6, -2.85, 4.9), (-1.25, -4.15, 7.6), (0.65, -2.4, 8.35), 2.05, 1.7),
        ((0, 2.3, 4.45), (0.9, 4, 6.8), (2, 4.45, 7.25), 2.25, 1.6),
        ((0, 3.7, 2.2), (-0.45, 5.4, -0.85), (0.5, 4.45, -3.55), 2.8, 1.8),
    ]
    for s in (-1, 1):
        reach = 6.85 + flare + (0.65 if s < 0 else -0.2)
        fall = -2.72 if s > 0 else -1.91
        paths.extend([
            ((1.85*s, -2.45, 4.8), (4.4*s, -6.8, 3.75), (4.05*s, -5.35, fall), 2.58, 2.46),
            ((2.65*s, -1.2, 4.6), (6.6*s, -4.7, 3.65), ((reach-0.9)*s, -4.35, fall+0.45*s), 2.35, 2.45),
            ((4*s, 0, 3.6), (6.35*s, -2.25, 1.65), (reach*s, -3.4, 0.28+flare-0.71*s), 2.2, 2.42),
            ((5.15*s, -2.5, 1.8), (6.45*s, -3.4, -1.3), ((reach-0.22)*s, -3.5, -1.65+flare-0.5*s), 1.6, 1.25),
            ((4*s, 1.8, 3.5), (6.4*s, 2.55, 1.15), ((reach-0.85)*s, 2.65, -1.6), 2.1, 2.35),
            ((2.65*s, 2.25, 4.8), (5.4*s, 4.85, 2.45), (5.6*s, 4.05, -2.65), 2.2, 2.36),
            ((1.7*s, 3.85, 3.35), (3.05*s, 5.6, 0), (3.7*s, 4, -3.1), 2.25, 2.2),
        ])
    d, gap = _locks(x, y, z, smin(cap, nape, 0.6), paths)
    light, curve = sdf_light_and_crease(d)
    c = cel_ramp_4(light + curve * 1.15 + 0.28 * (y > 1), P["LAV_HI"], P["LAV_BASE"],
                   P["LAV_SH"], P["LAV_DEEP"], 1.05, -0.08, -0.53)
    c[(gap < 0.28) & (curve < 0)] = P["LAV_SH"]
    c[(gap < 0.24) & (z < 1) & (curve < -0.07)] = P["LAV_DEEP"]
    # Split the pink reflection at the part and the valleys between curls.
    band = z - 3.85 + 0.18 * np.abs(x) + 0.52 * np.sin(y * 1.4 + x)
    shine = (np.abs(band) < 1.28) & (gap > 0.27) & (curve > -0.09)
    shine &= (np.abs(x) > 2.15) | (y > 2)
    c[shine] = P["LAV_HI"]
    c[shine & (np.abs(band) < 0.56) & (np.abs(x) > 3.35)] = P["EYE_SPARK"]
    c[(z < -1.75) & (y > 0)] = P["LAV_DEEP"]
    c[(z > 5.5) & (light > 0.7) & (gap > 0.52)] = P["LAV_HI"]
    if pose["xform_flash"]:
        flash = z > 2.95 + 0.65 * np.sin(x + y)
        c[flash & (gap > 0.22)] = P["SSJ_BASE"]
        c[flash & ((light > 0.53) | (shine & (z > 3))) & (gap > 0.43)] = P["KI_CORE"]
    return d <= 0, c


def _gold(x, y, z, opening, erupt):
    # The tips rise vertically even as the face turns skyward.
    nape = sd_ellipsoid(x, y, z, 0, 2.1, -0.8, 5.3, 4.15, 5.1)
    cap = sd_ellipsoid(x, y, z, 0, 0.7, 2.1, 5.85, 5.05, 4.15)
    if erupt:
        x = 0.92 * x + 0.22 * np.maximum(z - 5, 0)
    paths = [
        ((-1.1, -3.35, 4), (0.65, -4.85, 7.85), (4.15, -1.95, 11.75), 2.2, 2.25),
        ((-2.7, -1.5, 3.45), (-1.75, -3.25, 7.85), (-0.75, -1.65, 11.55), 2.3, 1.88),
        ((0, 1.1, 3), (0.2, 1.65, 8.5), (1, 2.55, 9.25), 2.7, 1.95),
        ((0, 4, 0), (0.7, 6.65, 5.25), (-0.45, 6.45, 8.6), 2.75, 2.25),
    ]
    for s in (-1, 1):
        paths.extend([
            ((3.25*s, -2.7, 2.6), (5.15*s, -4.25, 5.6), (5.95*s, -2.55, 9.5), 1.75, 1.45),
            ((4.5*s, -1.2, 0.75), (6.2*s, -2.4, 3.2), (7.85*s, -1.25, 6.45), 1.68, 1.46),
            ((3.15*s, 1, 3.4), (5.15*s, 1, 6.25), (4.85*s, 2.35, 8.35), 2.25, 1.8),
            ((4.2*s, 2.35, 0.05), (7*s, 3.3, 2.5), (7.65*s, 4.1, 5.3), 2, 1.65),
            ((2.2*s, 3.7, -0.8), (4.7*s, 6.2, 3.7), (4.55*s, 5.65, 7.65), 2.36, 2.15),
            ((2.75*s, 3.4, -2), (4.75*s, 5.55, -1.85), (5.7*s, 6.6, 0.5), 1.85, 1.35),
        ])
    d, gap = _locks(x, y, z, smin(cap, nape, 0.6), paths)
    d = -smin(-d, opening, 0.45)
    light, curve = sdf_light_and_crease(d)
    glow = 0.65 * light + curve * 1.35 + np.minimum(gap, 1.65) * 0.42 + 0.048 * z
    c = cel_ramp_4(glow, P["SSJ_HI"], P["SSJ_BASE"], P["SSJ_SH"], P["SSJ_DEEP"], 1.6, 0.57, -0.19)
    c[(gap < 0.55) & (curve < 0.05)] = P["SSJ_SH"]
    c[(gap < 0.26) & (curve < -0.06)] = P["SSJ_DEEP"]
    c[(glow > 1.47) & (z > 3) & (gap > 1.15)] = P["KI_CORE" if erupt else "SSJ_HI_B"]
    return d <= 0, c


def head(col, x, y, z, world_y, world_z, pose, gold):
    region = (np.abs(x) < 10) & (np.abs(world_y) < 12) & (np.abs(world_z) < 13)
    region = tuple(slice(i.min(), i.max() + 1) for i in np.nonzero(region))
    x, y, z = x[region], y[region], z[region]
    face, skin = _face(x, y, z, pose["expr"], gold)
    if gold:
        opening = sd_ellipsoid(x, y, z, 0, -4.25, -2.75, 6.7, 4.15, 5.65)
        opening += 0.36 * np.maximum(1 - np.abs(x) / 2.1, 0)
        hair, ink = _gold(x, world_y[region], world_z[region], opening, pose.get("erupt", False))
    else:
        hair, ink = _lavender(x, y, z, pose)
    col[region] = np.where(hair, ink, np.where(face, skin, col[region]))
    return col
