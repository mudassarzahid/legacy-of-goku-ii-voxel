"""Android 16, CharacterDef 8. World-space hands and feet, torso-local armour."""
import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin


# Same first two drawings in recoil and defeat. The strike's arc is low in
# front (dirs 0/1) but crosses the chest in profile (dirs 2/3).
ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    1: ("walk_0", "walk_1", "walk_2", "walk_3"),
    2: ("hurt_0", "hurt_1", "hurt_2", "idle_0"),
    3: ("hurt_0", "hurt_1", "ko_0", "ko_1"),
    4: ("idle_0", "startled_0", "startled_1", "startled_2"),
    6: ("sweep_0", "sweep_1", "sweep_2", "sweep_3"),
    12: ("fly_0", "fly_1", "fly_2", "fly_3"),
}
HOOK = ("hook_0", "hook_1", "hook_2", "hook_3")


def _mirror(pose):
    # Reverse the stagger, keeping the badge and the part in the hair on
    # their usual sides. Mirroring the finished volume would swap both.
    result = dict(pose, mirrored=True)
    for key in ("torso_rot", "head_rot"):
        pitch, yaw, roll = pose[key]
        result[key] = (pitch, -yaw, -roll)
    for part in ("arm", "leg"):
        for new, old in (("l", "r"), ("r", "l")):
            result[f"{new}_{part}"] = tuple((-x, y, z) for x, y, z in pose[f"{old}_{part}"])
    return result


def _stance(*, spread=3.0, stride=0, step=0, drop=0, lean=0, turn=0, tilt=0,
            look=(-5, 0, 0), right=None, left=None, expr="stern", marks=0, arc=None):
    """stride is signed right-foot lead. step lifts the passing boot."""
    pose = _default_pose(torso_offset=(0, 0, 1.6 - drop), torso_rot=(lean, turn, tilt),
                         head_rot=look, expr=expr, grid_pad=(48, 52, 66), slash_arc=arc)
    pose["marks"] = marks
    for side, limb, arm in ((-1, "r", right), (1, "l", left)):
        y = side * stride
        lift = max(0, -side * step)
        # Rig narrows hips and flares the stance. Specify planted boot centres.
        pose[limb + "_leg"] = (
            (side * 3.6, y * 0.19, 9.6 - drop),
            (side * (spread + 0.2 * drop), y * 0.55 - 0.45 - drop * 0.6 - lift, 5.85 - drop * 0.52 + lift),
            (side * spread / 1.12, y + lift, 2.45 + lift),
            (side * 0.24, -2.0, -1.05 + lift * 0.38),
        )
        if arm is None:
            swing = -y - side * step * 0.7
            arm = ((side * 5.95, swing * 0.56, 11.55 - drop),
                   (side * 5.75, swing - 1.05, 8.35 - drop + abs(swing) * 0.52))
        pose[limb + "_arm"] = ((side * 5, 0, 14), *arm)
    return pose


def _flight(bob, pitch, trail):
    # Keep the sprite's two alternating heights. Let the boots and loose
    # locks follow the shoulders a beat later over the four actor slots.
    pose = _default_pose(fly_mode=True, torso_offset=(0, 0, -2.7 + bob), torso_rot=(80 + 5 * pitch, 0, 0),
                         head_offset=(0, -2, -2), head_rot=(7 - 3 * pitch, 0, 0), grid_pad=(38, 72, 52))
    pose["wind"] = (pitch, trail)
    for side, limb in ((-1, "r"), (1, "l")):
        z = 8.7 + bob + side * 0.6
        pose[limb + "_leg"] = ((side * 3.6, 3.5, z - 0.3 * pitch), (side * 3.35, 7, z - 0.8 + 0.45 * trail),
                               (side * 3.8, 10.2, z + 1 + 1.2 * trail), (0, 1.3 + 0.5 * pitch, 2.25))
        pose[limb + "_arm"] = ((side * 5, -2, z), (side * 6, 1.1, z - 1.1 + 0.3 * pitch),
                               (side * (5.6 + 0.35 * trail), 4.65, z - 0.7 + 0.75 * pitch))
    return pose


POSES = {
    "idle_0": _stance(stride=1.05),
    "idle_1": _stance(stride=1.05, expr="blink"),
    "walk_0": _stance(spread=2.65, stride=3.3, lean=6, turn=-9, drop=0.55),
    "walk_1": _stance(spread=2.4, step=-1.25, lean=4, turn=-2, drop=-0.35),
    "walk_2": _stance(spread=2.65, stride=-3.3, lean=6, turn=9, drop=0.55),
    "walk_3": _stance(spread=2.4, step=1.25, lean=4, turn=2, drop=-0.35),
    "hurt_0": _stance(spread=4.2, lean=-9, turn=7, look=(-10, 0, 0), expr="wince", marks=1,
                      right=((-6.4, 0, 11.4), (-7.2, -1.6, 8.6)), left=((6, 0, 11), (4.6, -3.1, 11.9))),
    "hurt_1": _stance(spread=4.2, lean=14, turn=-22, tilt=5, look=(8, -24, 4), drop=0.9,
                      expr="wince", marks=2, right=((-6, -0.5, 10), (-5.8, -3.8, 9.6)),
                      left=((6.4, -1.5, 10), (4.6, -4.1, 11.6))),
    "hurt_2": _stance(spread=4.2, lean=-4, turn=5, look=(-6, 0, 0), expr="wince",
                      left=((6, 0, 10.8), (4.6, -3.2, 11.5))),
    "ko_0": _stance(spread=4.1, lean=19, turn=-23, look=(14, -38, 4), drop=1.55, expr="wince",
                    left=((6.2, -1, 9.6), (4.5, -4.4, 9.3))),
    "ko_1": _stance(spread=3.7, lean=34, turn=-25, tilt=5, look=(39, -38, 9), drop=3.4, expr="closed",
                    right=((-6, -2.6, 7.5), (-5.5, -5.3, 5.6)), left=((6, -2, 7), (5.6, -3.2, 3.9))),
    "startled_0": _stance(spread=2, look=(-9, 0, 0), lean=-5, expr="alert", marks=1),
    "startled_1": _stance(stride=3, drop=0.55, lean=5, expr="alert", marks=2,
                          left=((6.1, 1.6, 11.5), (6.2, 3.4, 8.4))),
    "startled_2": _stance(stride=3, drop=0.55, lean=5, expr="alert",
                          left=((6.1, 1.6, 11.5), (6.2, 3.4, 8.4))),
    "fly_0": _flight(0, -1, 0),
    "fly_1": _flight(1, 0, -1),
    "fly_2": _flight(0, 1, 0),
    "fly_3": _flight(1, 0, 1),
}


def _strikes():
    guard = ((6.2, -1.4, 11.3), (4.8, -4.5, 12.5))
    # Right fist winds outside the shoulder, then travels under the chin.
    yield "sweep_0", _stance(spread=4.3, turn=-22, right=((-8, 1, 14), (-10.7, -1, 14.4)), left=guard)
    yield "sweep_1", _stance(spread=5, lean=18, drop=1.4, turn=12,
                             right=((-6.6, -3, 9.8), (-7.2, -5, 6.4)), left=((7, 1, 11.5), (8.5, -1, 9.5)),
                             arc=((-11, 0, 17), (-12, -4, 10), (-7, -5, 6), 0.42, 0.6, 0.42, "white"))
    yield "sweep_2", _stance(spread=5.1, stride=-1, lean=27, drop=2.7, turn=38, look=(4, 6, 0),
                             right=((-3.1, -6.1, 7.1), (0.9, -7, 5.1)), left=((6, 3.1, 10), (8, 1, 11)),
                             arc=((-10, -3, 10), (-7.2, -7, 4), (2, -8, 5), 0.27, 0.7, 0.44, "white"))
    yield "sweep_3", _stance(spread=4.9, stride=-1, lean=14, drop=1.6, turn=53, look=(0, 9, 0),
                             right=((-1.4, -6.4, 10), (2.5, -6, 10.4)), left=((5, 2, 10), (6, -1, 9)))
    yield "hook_0", _stance(spread=3.8, stride=1.6, turn=31,
                            left=((7, 3.3, 13), (7.2, 6.3, 12.6)), right=((-5, -3, 11), (-4, -5.8, 12.1)))
    yield "hook_1", _stance(spread=3.4, turn=-22, lean=6,
                            left=((6.7, -4, 13.8), (5.4, -8, 14)), right=((-6, 2, 11), (-5, -1, 10.5)),
                            arc=((8, 7, 13), (11, -7, 12.5), (5, -9, 13.6), 0.28, 0.7, 0.45, "white"))
    yield "hook_2", _stance(spread=3, stride=3.7, turn=-46, lean=11, drop=0.7,
                            left=((3, -7.3, 13), (-1, -9.2, 13)), right=((-5, 2, 11), (-4, 0, 9)),
                            arc=((8, 1, 13), (7, -12, 12), (-2, -10, 13), 0.28, 0.7, 0.45, "white"))
    yield "hook_3", _stance(spread=3, stride=3.7, turn=-52, lean=10, drop=0.7,
                            left=((1, -6, 12.5), (-2.5, -6.6, 13.2)), right=((-5, 2, 11), (-4, 0, 9)))


POSES.update(_strikes())
POSES.update({name + "_mirror": _mirror(POSES[name]) for name in ANIMATIONS[3]})


def _plate(d):
    return shade(d, RAMPS["a16"], t=(0.62, 0, -0.5))


def _limbs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for (hip, knee, ankle, _, _), (boot, _, grounded) in zip(rig.legs, rig.boot_sdfs(r=(1.68, 1.62)), strict=True):
        thigh = sd_capsule(*xyz, *hip, *knee, 2.15, 1.82)
        shin = sd_capsule(*xyz, *knee, *ankle, 2.06, 1.7)
        t = Rig.along(*xyz, knee, ankle)
        col = put(col, thigh <= 0, shade(thigh, RAMPS["black"]))
        # Flat black toe and sole below a tall flared greave.
        toe = shade(boot, RAMPS["black"])
        if grounded:
            toe = np.where(rig.Z < 0.6, P["HAIR_DEEP"], toe)
        col = put(col, boot <= 0, toe)
        paint = np.where((t > 0) & (t < 0.22), P["A16_LIME"], _plate(shin))
        col = put(col, (shin <= 0) & (t > -0.12) & (t < 1.04), paint)

    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.85, 1.55)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.97, 1.57)
        t = Rig.along(*xyz, elbow, hand)
        sleeve = smin(upper, fore + 0.48)
        col = put(col, sleeve <= 0, shade(sleeve, RAMPS["black"]))
        bracer = np.where((t > 0.1) & (t < 0.27), P["A16_LIME"], _plate(fore))
        col = put(col, (fore <= 0) & (t > 0.06) & (t < 0.71), bracer)
        fist = sd_round_box(*xyz, *hand, 1.32, 1.42, 1.37, 0.85)
        thumb = sd_ellipsoid(*xyz, hand[0] - side, hand[1] - 0.84, hand[2] + 0.45, 0.7, 0.67, 0.84)
        fist = np.minimum(fist, thumb)
        col = put(col, (fist <= 0) & (t > 0.7), shade(fist, RAMPS["skin"]))
    rig.col = col


def _armour(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    body = sd_round_box(x, y, z, 0, 0, 9.9, 4.23, 3.2, 4.65, 1.65)
    collar = sd_capsule(x, y, z, 0, 0, 12, 0, 0, 15, 2.9, 2.35)
    suit = smin(body, collar)
    col = put(rig.col, suit <= 0, shade(suit, RAMPS["black"]))

    # The two diagonal plates stop short of the sternum. Leave the dark
    # undersuit visible between them, above the separate waist section.
    u = z - ax * 0.73
    chest = sd_round_box(ax, y, u, 3.12, 0, 9.36, 2.08, 3.82, 2.12, 0.86)
    shoulder = sd_round_box(ax, y, z - ax * 0.18, 5.75, 0, 12.35, 2.25, 3.4, 1.68, 1.52)
    back = sd_round_box(x, y, z, 0, 1.4, 11.35, 4.9, 2.3, 2.5, 1.1)
    d = smin(smin(chest, shoulder), back)
    color = _plate(d)
    color = np.where((y > 3.2) & (z > 10.1) & (z < 11.9), P["A16_MID"], color)
    color = np.where((u > 9.7) & (u < 10.55) & (y < -2.7), P["A16_HI"], color)
    color = np.where((u > 8.6) & (u < 9.7) & (y < -2.7), P["A16_LIME"], color)
    color = np.where((y > 3.2) & (z > 11.9) & (z < 12.8), P["A16_LIME"], color)
    badge = (y < -3.1) & (np.abs(x - 3.25) < 1.27) & (np.abs(z - 12) < 0.48 + 0.28 * np.abs(x - 3.25))
    color = np.where(badge, P["RED_HI"], color)
    col = put(col, d <= 0, color)
    belt = sd_round_box(x, y, z, 0, 0, 7.72, 4.45, 3.47, 1.37, 0.74)
    seam = (ax < 0.35) | ((ax > 2.5) & (ax < 3.0))
    col = put(col, (belt <= 0) & (d > 0), np.where(seam, P["A16_SH"], _plate(belt)))
    rig.col = col


def _head(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    mask, color, _ = chibi_head(x, y, z, RAMPS["skin"], wide=0.98)
    jaw = sd_round_box(x, y, z, 0, -1.65, 16.65, 4.5, 3.73, 2.25, 1.38)
    color = put(color, ~mask & (jaw <= 0), shade(jaw, RAMPS["skin"]))
    mask |= jaw <= 0
    expr = rig.pose["expr"]
    front = (y < -3.1) & (ax < 3.95) & (ax > 0.8)
    brow = 18.95 + 0.27 * (ax - 1) + (0.65 if expr == "alert" else 0)
    if expr in ("closed", "blink", "wince"):
        lid = 17.8 + (0.32 * (ax - 2) if expr == "wince" else 0.12 * (ax - 2.2)**2)
        color = put(color, front & (np.abs(z - lid) < 0.36), P["BLINK_LASH"])
    else:
        eyes = front & (z > 16.92 + 0.12 * (ax - 2.3)**2) & (z < brow - 0.25)
        color = put(color, eyes, P["EYE_WHITE"])
        color = put(color, eyes & (ax < 2.4) & (z > 17.2), P["NG_4"])
        color = put(color, eyes & (ax < 2.1) & (z > 17.55), P["EYE_PUPIL"])
    color = put(color, front & (np.abs(z - brow) < 0.5), P["GINGER_DEEP"])
    color = put(color, (y < -4.6) & (ax < 1.23) & (np.abs(z - 15.75) < 0.29), P["MOUTH"])
    color = put(color, mask & (y > 1.5) & (z > 17.8) & (ax < 4.7), P["SKIN_MID"])
    rig.col = put(rig.col, mask, color)

    # Exposed temples and nape. The rear view has a single long V, the side
    # drawings a swept comb with a pointed forelock and a high central peak.
    dome = sd_ellipsoid(x, y, z, 0, -0.18, 23.55, 5.74, 5.45, 3.55)
    hair = np.maximum(dome, 21.7 + ax * 0.51 - z)
    for start, bend, tip, radius in (
        ((0, -1, 24), (-0.6, -0.5, 28), (0.9, 0.4, 30.8), 2.6),
        ((-1, -2, 24), (-3.2, -2, 27.1), (-5.6, -1.8, 28.1), 2.0),
        ((1, -1, 24.7), (3.3, -0.5, 27.7), (6.2, -0.2, 28.3), 2.1),
        ((0, 2.1, 24), (1.3, 3.2, 27.7), (1.9, 6, 28), 2.3),
        ((0, 3, 23.6), (-0.6, 5.3, 25.8), (-1.9, 7, 25.1), 2.2),
        ((0, 3.6, 23.7), (0, 5.5, 21), (0, 5.35, 18.1), 2.95),
        ((0, 4.4, 22.5), (0.3, 6, 22), (0.1, 6.7, 21.2), 1.5),
        ((-1.6, -3.6, 24.7), (-2.9, -5.8, 22.3), (-2.55, -5.6, 19.8), 1.75),
        ((1, -3.6, 24.6), (2, -5.7, 22.4), (0.4, -5.65, 20.8), 1.85),
        ((0, -3.5, 24.3), (-0.45, -5.4, 25.4), (-1, -6.3, 27.5), 1.72),
    ):
        if rig.fly and tip[2] > 24:
            # Bend only the free ends. The central spike sweeps back furthest
            # and the trailing tufts lift as it recovers.
            pitch, trail = rig.pose["wind"]
            strength = (tip[2] - 23) / 7.8
            drift = (1.3 * trail, 3.3 + 1.85 * pitch, -0.95 - 0.75 * pitch + 0.5 * trail)
            bend = tuple(p + 0.28 * strength * v for p, v in zip(bend, drift, strict=True))
            tip = tuple(p + strength * v for p, v in zip(tip, drift, strict=True))
        tuft = sd_bezier_spike(x, y, z, start, bend, tip, radius, radius * 0.78, 0.26, steps=5)
        hair = smin(hair, tuft, 0.23)
    rig.col = put(rig.col, hair <= 0, shade(hair, RAMPS["orange"], t=(0.63, 0.06, -0.39), curv_k=0.85))


def build(pose_name):
    pose = POSES[pose_name]
    rig = Rig(pose)
    rig.arms = [(rig.world_of_torso((side * 5.2, 0, 12.6)), elbow, hand)
                for side, (_, elbow, hand) in zip((-1, 1), rig.arms, strict=True)]
    _armour(rig)
    _limbs(rig)
    _head(rig)
    rig.effects()
    marks = pose.get("marks")
    if marks:
        for i in range(2):
            x = -6.5 + i * 2.5 - marks * 0.8
            if pose.get("mirrored"):
                x = -x
            z = 25.5 + i * 2 + marks
            tick = sd_capsule(rig.Hx, rig.Hy, rig.Hz, x, -4, z, x + 1.2 / marks, -4.4, z - 1.3 / marks, 0.55, 0.35)
            rig.col = put(rig.col, tick <= 0, P["WHITE_HI"])
    return rig.finish()
