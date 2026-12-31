"""Dr. Gero. CharacterDefs 13 (hat), 14 (dome), 15 (dome with controller)."""
import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import RAMPS, Rig, chibi_head, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin


def _cycle(name, count=4):
    return tuple(f"{name}_{i}" for i in range(count))


def _mirror(name):
    return tuple(p + "_mirror" for p in name)


# The front drawings sweep low, the rear drawings go overhead and the
# profiles have a separate set of arcs. In 5 the two hands fire in turn.
_walk = _cycle("walk")
_hurt = (*_cycle("hurt", 3), "idle_0")
_flight = _cycle("fly")
_punch = _cycle("punch_r")
_kick = _cycle("kick")
_combat = {
    0: _cycle("idle", 2),
    1: _walk,
    2: _hurt,
    5: _cycle("ki_blast", 3),
    6: _punch,
    7: _cycle("punch_l"),
    8: _kick,
    12: _flight,
}
_views = {
    5: (_combat[5], ("ki_blast_0", "reach_0", "reach_1"), _cycle("palm", 3), _mirror(_cycle("palm", 3))),
    6: (_punch, _cycle("overhead"), _cycle("chop"), _mirror(_cycle("chop"))),
    7: (_combat[7], _mirror(_cycle("overhead")), _cycle("hook"), _mirror(_cycle("hook"))),
    8: (_kick, _cycle("high_kick"), _cycle("side_kick"), _mirror(_cycle("side_kick"))),
}
_fall = ("hurt_0", "stumble_0", "ko_0", "ko_1")
_controller_walk = _cycle("remote_walk")
BY_CID = {
    13: (_combat, _views),
    14: ({**_combat, 3: _fall}, {**_views, 3: (_fall, _fall, _fall, _mirror(_fall))}),
    15: ({0: _cycle("remote_idle", 2), 1: _controller_walk, 12: _flight},
         {0: (_cycle("remote_idle", 2), _cycle("remote_idle", 2),
              _mirror(_cycle("remote_idle", 2)), _cycle("remote_idle", 2)),
          1: (_controller_walk, _controller_walk, _controller_walk, _mirror(_controller_walk))}),
}


def _poses(cid):
    animations, directions = BY_CID[cid]
    return {p for seq in animations.values() for p in seq} | {
        p for views in directions.values() for seq in views for p in seq
    }


POSES = {
    "android_20_hat": _poses(13),
    "android_20_brain": _poses(14) | _poses(15),
}


def _stance(*, spread=2.25, stride=0, step=0, drop=0, lean=0, turn=0, tilt=0, look=(0, 0, 0),
            right=None, left=None, leg=None, expr="stern", marks=0, arc=None, wind=0, palm=0):
    pose = _default_pose(torso_offset=(0, 0, 1.65 - drop), torso_rot=(lean, turn, tilt),
                         head_rot=look, expr=expr, slash_arc=arc, grid_pad=(64, 64, 72))
    pose.update(marks=marks, wind=wind, palm=palm)
    for side, limb, arm in ((-1, "r", right), (1, "l", left)):
        y = side * stride
        lift = max(0, -side * step)
        # Keep the leading foot flat while the passing boot clears the ground.
        pose[limb + "_leg"] = (
            (side * 3.4, y * 0.15, 9.2 - drop),
            (side * (spread + 0.2 * drop), y * 0.55 - 0.4 - drop * 0.65 - lift, 5.85 - drop * 0.5 + lift),
            (side * spread / 1.12, y + lift, 2.45 + lift),
            (side * 0.18, -1.65, -1.1 + lift * 0.32),
        )
        if arm is None:
            swing = -y - side * step * 0.75
            arm = ((side * 5.65, swing * 0.52, 11.35 - drop),
                   (side * 5.35, swing - 0.85, 7.7 - drop + abs(swing) * 0.42))
        pose[limb + "_arm"] = ((side * 4, 0, 14), *arm)
    if leg:
        pose["r_leg"] = (pose["r_leg"][0], *leg)
    return pose


def _flight(bob, wave, beat):
    # The four profiles have different hair tips even when the front repeats.
    pose = _default_pose(fly_mode=True, torso_offset=(0, 0, -2.35 + bob), torso_rot=(84 + 4 * wave, 0, 0),
                         head_offset=(0, -1.7, -1.95), head_rot=(-6 - 2 * wave, 0, 0), grid_pad=(46, 74, 60))
    pose.update(wind=wave, palm=0, marks=0)
    for side, limb in ((-1, "r"), (1, "l")):
        h = 9 + bob + side * (0.65 + beat * 0.45)
        pose[limb + "_leg"] = ((side * 3.5, 3.6, h), (side * 2.85, 6.8, h - 0.7),
                               (side * 2.8, 10.3, h + 1.25 * beat), (0, 1.8, 1.1 + wave * 0.55))
        pose[limb + "_arm"] = ((side * 4, -2, h), (side * 5.6, 1.3, h - 1.5),
                               (side * 5.2, 4.7, h - 0.5 + 0.65 * wave))
    return pose


_STANCES = {
    "idle_0": _stance(),
    "idle_1": _stance(expr="blink", right=((-5.65, 0, 11.35), (-5.35, -1.2, 8.15))),
    "walk_0": _stance(stride=3.1, turn=-9, lean=5, drop=0.6, wind=0.6),
    "walk_1": _stance(step=-1.25, turn=-2, lean=4, drop=-0.2, wind=0.3),
    "walk_2": _stance(stride=-3.1, turn=9, lean=5, drop=0.6, wind=-0.6),
    "walk_3": _stance(step=1.25, turn=2, lean=4, drop=-0.2, wind=-0.3),
    "fly_0": _flight(0, -1, 0),
    "fly_1": _flight(0.7, 0, -1),
    "fly_2": _flight(0, 1, 0),
    "fly_3": _flight(0.7, 0, 1),
    "hurt_0": _stance(spread=2.8, stride=2, lean=-9, look=(-6, 0, 0), expr="wince", marks=1,
                      right=((-5.7, 0, 11), (-5.8, -2.8, 8)), left=((5.6, 0, 11), (4.4, -4.5, 11.6))),
    "hurt_1": _stance(spread=3.1, stride=1.2, lean=9, drop=1.5, look=(12, 0, 0), expr="wince", marks=2,
                      right=((-5.9, -1, 9), (-5.5, -4.4, 8.5)), left=((5.6, -1.5, 10), (4.3, -4.8, 10))),
    "hurt_2": _stance(spread=2.9, stride=1.75, lean=-5, look=(-3, 0, 0), expr="wince",
                      left=((5.7, 0, 11), (4.7, -3.8, 10.6))),
    "stumble_0": _stance(spread=3.5, stride=2.6, lean=16, drop=1.5, tilt=-5, look=(19, 0, 1), expr="wince",
                         marks=2, right=((-5.7, -1, 9.8), (-4.2, -4, 8.2)), left=((6, 0, 10), (4.5, -4, 10))),
    "ko_0": _stance(spread=3.4, stride=2, lean=25, drop=2.4, look=(53, 0, 3), expr="wince",
                    right=((-5.6, -2, 8), (-4.5, -4.5, 6)), left=((6, -1, 9), (4.6, -4.2, 8.1))),
    "ko_1": _stance(spread=3.4, stride=1.5, lean=35, drop=4.2, look=(71, 0, 3), expr="wince",
                    right=((-5.3, -3, 6), (-4.5, -4.8, 2.5)), left=((5.7, -2.3, 7), (4.1, -4.4, 5.6))),
}


def _strikes():
    guard = ((5.8, -1, 11), (4.5, -4.1, 12))
    ready = _stance(spread=3.75, stride=2, right=((-5.8, -1, 11), (-4.7, -4.2, 11)), left=guard)
    yield "ki_blast_0", ready
    yield "ki_blast_1", _stance(spread=3.9, stride=2, turn=12, palm=-1,
                                right=((-5, -3.7, 11.2), (-4.6, -8.3, 9.5)), left=guard)
    for side, name in ((-1, "reach_0"), (1, "reach_1")):
        hand = ((side * 6.7, -0.5, 17.3), (side * 7.65, -1.1, 21.7))
        yield name, _stance(spread=3.7, stride=-1, palm=side, **{"right" if side < 0 else "left": hand})
    yield "palm_0", _stance(spread=3.65, stride=1.6, turn=-12, left=guard)
    yield "palm_1", _stance(spread=3.5, stride=3, turn=-17, palm=1, lean=8,
                            left=((4, -4, 12), (4.1, -8.3, 12)), right=((-6, 1, 11), (-5.1, -2, 10)))
    yield "palm_2", _stance(spread=3.8, stride=-3, turn=17, palm=-1, lean=8,
                            right=((-4, -4, 12), (-4.1, -8.3, 12)), left=((6, 1, 11), (5.1, -2, 10)))

    yield "punch_r_0", _stance(spread=3.8, turn=-21, right=((-7, 0, 12), (-9.3, -2.3, 14.4)))
    yield "punch_r_1", _stance(spread=4.2, lean=15, drop=1.55, turn=8, right=((-6, -3, 9), (-6.2, -5, 5.4)),
                               left=guard, arc=((-11, -1, 17), (-12, -4, 7), (-6, -5, 4), 0.3, 0.65, 0.42, "white"))
    yield "punch_r_2", _stance(spread=4.1, lean=22, drop=2.2, turn=35, right=((-3.2, -5.5, 7.6), (0.7, -6.5, 4.4)),
                               left=guard, arc=((-10, -3, 10), (-7, -7, 1.5), (2, -7, 3.6), 0.32, 0.7, 0.4, "white"))
    yield "punch_r_3", _stance(spread=4.1, lean=10, drop=0.7, turn=42, right=((-2, -5.5, 10), (2.1, -6, 8.7)),
                               left=guard, arc=((2, -7, 3.6), (7, -7, 3.5), (10, -5, 6), 0.42, 0.55, 0.24, "white"))

    yield "overhead_0", _stance(spread=3.8, turn=-18, right=((-7, 0, 12), (-9.6, -1.5, 13)))
    yield "overhead_1", _stance(spread=3.7, turn=-12, right=((-6.7, -1.5, 18), (-7.5, -3, 22)),
                                arc=((-10, -1, 9), (-11, -2, 19), (-8, -3, 23), 0.3, 0.6, 0.4, "white"))
    yield "overhead_2", _stance(spread=3.6, turn=26, lean=12, right=((-2, -5.5, 19.5), (3.4, -8.2, 25.8)),
                                arc=((-10, -2, 15), (-7, -4, 31), (4, -8, 27), 0.3, 0.65, 0.4, "white"))
    yield "overhead_3", _stance(spread=3.8, turn=47, lean=16, right=((-1.4, -5.2, 16), (6.2, -7.5, 21.3)),
                                arc=((2, -8, 28), (7, -6, 26), (10, -4, 23), 0.5, 0.5, 0.22, "white"))

    yield "chop_0", _stance(stride=3, turn=-18, right=((-6, 0, 10.5), (-5.2, -3.8, 9.5)), left=guard)
    yield "chop_1", _stance(spread=2.4, lean=17, turn=15, wind=1.2,
                            right=((-4, -4.2, 13.7), (-3.4, -9.5, 14.1)), left=((6, 1, 10), (5.8, -1, 7.7)),
                            arc=((-2, 1, 18), (-3, -5, 19), (-3, -11, 14), 0.3, 0.55, 0.42, "white"))
    yield "chop_2", _stance(stride=3, drop=1.4, lean=14, turn=14,
                            right=((-4.8, -3, 10), (-4.7, -6.6, 6.9)),
                            arc=((-3, -6, 17), (-3, -14, 12), (-4, -7, 6), 0.34, 0.65, 0.43, "white"))
    yield "chop_3", _stance(stride=3, turn=6, right=((-5.2, -1.5, 10), (-5.4, -4.4, 8.5)),
                            arc=((-4, -10, 6), (-5, -7, 3.4), (-5, -4, 5), 0.3, 0.5, 0.22, "white"))

    yield "hook_0", _stance(stride=3, turn=24, left=((5.9, 0, 10.5), (5.3, -3.8, 10)))
    yield "hook_1", _stance(lean=17, turn=-20, wind=1.1, left=((5, -4.6, 13), (4.8, -9.3, 13.7)),
                            arc=((6, 8, 13), (8, -3, 11), (5, -10, 12), 0.28, 0.58, 0.4, "white"))
    yield "hook_2", _stance(stride=3, lean=10, turn=-47, left=((2, -5.5, 12.7), (-2.5, -7.9, 12.5)),
                            arc=((6, -4, 12), (2, -12, 12), (-4, -8, 12), 0.32, 0.62, 0.44, "white"))
    yield "hook_3", _stance(stride=3, turn=-45, left=((1.3, -4.7, 11), (-2.2, -5.4, 10)),
                            arc=((-3, -9, 13), (-6, -5, 12), (-8, 0, 12), 0.42, 0.53, 0.2, "white"))


def _kicks():
    for name, leg, arc in (
        ("kick_0", ((-5.7, -2, 10), (-5.3, -4.4, 10.6), (-1, -1.5, 0)), None),
        ("kick_1", ((-4, -4, 7), (-2.2, -6.4, 3.5), (0, -1.6, -0.75)),
         ((-8, -3, 17), (-10, -5, 5), (-3, -8, 2), 0.3, 0.64, 0.4, "white")),
        ("kick_2", ((-2, -4, 7), (2, -5.8, 4), (0.8, -1.4, -0.45)),
         ((-8, -6, 8), (-4, -8, 1), (4, -7, 2), 0.32, 0.68, 0.42, "white")),
        ("kick_3", ((-1, -3.1, 8.5), (1.3, -4.5, 6), (0.6, -1, -1)),
         ((3, -6, 2), (7, -5, 2), (9, -4, 4.5), 0.45, 0.5, 0.2, "white")),
    ):
        yield name, _stance(spread=2.2, tilt=-8, turn=8, leg=leg, arc=arc,
                            right=((-7, 0, 12.5), (-8.4, -2, 12.3)), left=((6, 0, 10.8), (5, -3, 10)))

    for name, leg, arc in (
        ("high_kick_0", ((-4.9, -2, 10.1), (-5.4, -3.9, 8.7), (0, -1.7, 1)), None),
        ("high_kick_1", ((-5.5, -3, 12.3), (-7.6, -5.4, 16.8), (0, -1, 1.6)),
         ((-9, -3, 7), (-11, -4, 17), (-7, -5, 20), 0.32, 0.65, 0.44, "white")),
        ("high_kick_2", ((-0.8, -5, 13), (4.2, -7.7, 18.5), (0.5, -1, 1.6)),
         ((-8, -5, 15), (-5, -6, 30), (5, -8, 22), 0.3, 0.65, 0.45, "white")),
        ("high_kick_3", ((-1, -4.2, 10.6), (6, -6, 12.7), (1, -1, 0.5)),
         ((3, -7, 23), (7, -6, 23), (10, -5, 19), 0.44, 0.52, 0.24, "white")),
    ):
        yield name, _stance(spread=2.4, tilt=-16, lean=-12, leg=leg, arc=arc,
                            right=((-6.3, 0, 11), (-8, 2, 9.5)), left=((6.2, 0, 10.5), (6.1, -2, 9)))

    for name, leg, arc in (
        ("side_kick_0", ((-3.5, -4.4, 10.6), (-2.3, -4, 6.4), (0, -1, -1.4)), None),
        ("side_kick_1", ((-3, -4.4, 9.2), (-2.3, -9.6, 9.1), (0, -1.2, 1.1)),
         ((-2, -3, 16), (-2, -9, 14), (-2, -10.6, 9), 0.28, 0.64, 0.45, "white")),
        ("side_kick_2", ((-3, -4.6, 9.5), (-2.2, -10.2, 9.2), (0, -1.4, 0.9)),
         ((-2, -10, 13), (-2, -13, 9), (-2, -9, 5), 0.3, 0.65, 0.44, "white")),
        ("side_kick_3", ((-3.2, -4.5, 8.8), (-2.4, -3, 5.3), (0, -1, -1.4)), None),
    ):
        yield name, _stance(spread=2.15, stride=1.5, lean=-14, turn=-15, leg=leg, arc=arc,
                            right=((-5.8, -2.3, 12.5), (-4.2, -5.4, 13.3)), left=((6.3, 0, 10), (6, -1, 8)))


_STANCES.update(_strikes())
_STANCES.update(_kicks())
_STANCES.update({"remote_" + name: pose for name, pose in _STANCES.items() if name.startswith(("idle", "walk"))})


def _mirror_pose(pose):
    mirrored = dict(pose, mirrored=True, palm=-pose["palm"], wind=-pose["wind"])
    for key in ("torso_rot", "head_rot"):
        pitch, yaw, roll = pose[key]
        mirrored[key] = (pitch, -yaw, -roll)
    for part in ("arm", "leg"):
        for new, old in (("l", "r"), ("r", "l")):
            mirrored[f"{new}_{part}"] = tuple((-x, y, z) for x, y, z in pose[f"{old}_{part}"])
    if pose["slash_arc"]:
        a, b, c, *shape = pose["slash_arc"]
        mirrored["slash_arc"] = (*((-x, y, z) for x, y, z in (a, b, c)), *shape)
    return mirrored


_STANCES["ki_blast_2"] = _mirror_pose(_STANCES["ki_blast_1"])
for name in _punch:
    _STANCES[name.replace("_r_", "_l_")] = _mirror_pose(_STANCES[name])


def _body(rig):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    vest = sd_round_box(x, y, z, 0, 0, 10.65, 4.3, 3.1, 3.5, 1.25)
    col = put(rig.col, vest <= 0, shade(vest, RAMPS["black"]))
    shirt = sd_round_box(x, y, z, 0, -2.45, 11.3, 2.45, 0.85, 2.2, 0.55)
    col = put(col, shirt <= 0, shade(shirt, RAMPS["orange"]))
    # The white piping follows the open vest to the red sash.
    trim = (y < -2.85) & (np.abs(ax - (1.25 + 0.55 * (z - 9))) < 0.36) & (z > 9) & (z < 13.2)
    col = put(col, trim & (vest <= 0.25), P["WHITE_HI"])
    sash = sd_round_box(x, y, z, 0, 0, 7.95, 4.3, 3.25, 1, 0.6)
    col = put(col, sash <= 0, shade(sash, RAMPS["red"]))
    knot = sd_round_box(x, y, z, 0, -3.2, 8.2, 0.88, 0.6, 0.68, 0.3)
    col = put(col, knot <= 0, P["RED_HI"])
    neck = sd_capsule(x, y, z, 0, 0, 12.8, 0, 0, 15.4, 2.3, 2.1)
    rig.col = put(col, neck <= 0, shade(neck, RAMPS["skin_w"]))


def _legs(rig):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    legs, pelvis = rig.leg_sdfs(thigh=(2.25, 2.09), calf=(2.1, 1.5), pelvis=2.1)
    pants = pelvis
    for thigh, calf in legs:
        pants = smin(pants, smin(thigh, calf, 0.4), 0.45)
    col = put(col, pants <= 0, shade(pants, RAMPS["brown"], curv_k=0.8))
    for (_, knee, ankle, _, _), (boot, _, grounded) in zip(rig.legs, rig.boot_sdfs(r=(1.68, 1.45)), strict=True):
        t = Rig.along(*xyz, knee, ankle)
        cuff = sd_capsule(*xyz, *knee, *ankle, 1.65, 1.84)
        col = put(col, (cuff <= 0) & (t > 0.55) & (t < 1.14), shade(cuff, RAMPS["gold"]))
        shoe = shade(boot, RAMPS["metal"])
        if grounded:
            shoe = np.where(rig.Z < 0.6, P["NG_6"], shoe)
        col = put(col, (boot <= 0) & (t > 0.95), shoe)
    rig.col = col


def _arms(rig, remote):
    xyz = rig.X, rig.Y, rig.Z
    col = rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        sleeve = sd_capsule(*xyz, *shoulder, *elbow, 1.75, 1.52)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.18, 1.07)
        col = put(col, fore <= 0, shade(fore, RAMPS["skin_w"]))
        t = Rig.along(*xyz, elbow, hand)
        band = sd_capsule(*xyz, *elbow, *hand, 1.43, 1.25)
        col = put(col, (band <= 0) & (t > 0.24) & (t < 0.68), shade(band, RAMPS["gold"]))
        col = put(col, sleeve <= 0, shade(sleeve, RAMPS["orange"]))
        hx, hy, hz = hand
        fist = sd_round_box(*xyz, *hand, 1.21, 1.22, 1.35, 0.8)
        if side == rig.pose["palm"]:
            # The profile shows an upturned open palm at full extension.
            fingers = sd_round_box(*xyz, hx, hy - 0.5, hz + 1.6, 1.15, 0.65, 1.55, 0.4)
            fist = smin(fist, fingers)
        thumb = sd_ellipsoid(*xyz, hx - side * 0.88, hy - 0.79, hz + 0.4, 0.75, 0.74, 0.85)
        fist = smin(fist, thumb)
        col = put(col, fist <= 0, shade(fist, RAMPS["skin_w"]))
        if remote and side == remote:
            cx = hx - side * 0.65
            case = sd_round_box(*xyz, cx, hy - 1.15, hz - 1.4, 1.17, 0.74, 1.65, 0.35)
            col = put(col, case <= 0, shade(case, RAMPS["metal"]))
            button = sd_ellipsoid(*xyz, cx, hy - 1.85, hz - 1.4, 0.7, 0.42, 0.65)
            col = put(col, button <= 0, P["RED_HI"])
    rig.col = col


def _face(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skin = RAMPS["skin_w"]
    mask, color, _ = chibi_head(x, y, z, skin, wide=0.97)
    front = (y < -3.25) & (ax > 0.82) & (ax < 3.8)
    brow = 19.14 + 0.27 * (ax - 1)
    if rig.pose["expr"] == "stern":
        eyes = front & (z < brow - 0.22) & (z > 17.05 + 0.22 * (ax - 2.15)**2)
        color = put(color, eyes, P["EYE_WHITE"])
        color = put(color, eyes & (ax < 2) & (z > 17.5), P["EYE_PUPIL"])
    else:
        lid = 17.8 + (0.32 * (ax - 2) if rig.pose["expr"] == "wince" else 0.14 * (ax - 2)**2)
        color = put(color, front & (np.abs(z - lid) < 0.36), skin[3])
    color = put(color, front & (np.abs(z - brow) < 0.52), P["WHITE_HI"])
    wrinkles = (y < -3.3) & (ax > 1.24) & (ax < 3.2) & (np.abs(z - 16.82) < 0.25)
    color = put(color, wrinkles, skin[2])
    color = put(color, (ax < 2.6) & (y < -3.6) & (np.abs(z - 20.86) < 0.24), skin[2])
    color = put(color, (ax < 1.25) & (y < -4) & (np.abs(z - 15.08) < 0.26), skin[3])
    col = put(rig.col, mask, color)
    # His chin is bare below the split moustache.
    moustache = sd_bezier_spike(ax, y, z, (0.35, -5.2, 16.3), (2.35, -6.05, 16.2),
                                (3.85, -4.85, 14.7), 0.95, 1.03, 0.42, steps=6)
    rig.col = put(col, moustache <= 0, shade(moustache, RAMPS["beard"]))


def _hair(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    wind = rig.pose["wind"]
    lift = 5 + wind * 1.6 if rig.fly else abs(wind) * 1.7
    drift = wind * 1.1
    mane = sd_ellipsoid(x, y, z, 0, 4, 18.4, 5.3, 3.25, 4.55)
    for start, bend, tip, radius in (
        ((0, 4.4, 19.5), (0, 6.5, 15), (0, 6, 9.3), 3.65),
        ((3.35, 3.8, 19.8), (5.6, 5.4, 15.7), (3.5, 5.7, 11.6), 2.5),
        ((4.8, 1.6, 20.6), (6.6, 2.6, 17.5), (5.5, 3.9, 14), 1.85),
        ((4.65, 0.3, 20.6), (5.65, -1, 19.8), (5.4, -1.25, 17.3), 1.3),
    ):
        tx, ty, tz = tip
        if tz < 15:
            ty += lift * 0.5
            tz += lift
        tuft = sd_bezier_spike(ax, y, z, start, bend, (tx, ty, tz), radius, radius * 0.85, 0.42, steps=6)
        mane = smin(mane, tuft, 0.38)
    color = shade(mane, RAMPS["beard"], t=(0.45, 0, -0.55), curv_k=0.9)
    color = put(color, (y > 5.7) & (np.abs(x - drift) < 2.6) & (z < 18.6), P["WHITE_HI"])
    rig.col = put(rig.col, mane <= 0, color)


def _hat(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    hat = sd_round_box(x, y, z, 0, 0.15, 25.55, 5.65, 5.35, 4.28, 1.3)
    paint = shade(hat, RAMPS["black"], t=(0.95, 0.5, -0.05))
    paint = put(paint, (z > 29.5) & (np.abs(x) < 4.65) & (y < -3.1), P["DARK_SH"])
    # Red ribbon with a dark waist and white double-R lettering.
    ax = np.abs(x)
    ribbon = (y < -4.25) & (ax < 3.1) & (np.abs(z - 23.75) < 1.15 + 0.24 * ax)
    paint = put(paint, ribbon, P["RED_MID"])
    paint = put(paint, ribbon & (ax < 0.55), P["HAIR_DEEP"])
    # Each R reads left to right, even on the mirrored attack poses.
    u = np.rint(2 * (x - np.where(x < 0, -1.75, 1.75)))
    v = np.rint(2 * (z - 23.75))
    letter = (np.abs(u) <= 1) & (np.abs(v) <= 2)
    letter &= (u == -1) | (v == 2) | ((v == 0) & (u == 0)) | ((u == 1) & (v != 0))
    rig.col = put(rig.col, hat <= 0, put(paint, ribbon & letter, P["WHITE_HI"]))


def _dome(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    rim = sd_ellipsoid(x, y, z, 0, 0.15, 21.65, 5.9, 5.55, 1)
    col = put(rig.col, rim <= 0, shade(rim, RAMPS["metal"]))
    glass = sd_ellipsoid(x, y, z, 0, 0.15, 22.1, 5.52, 5.28, 5.7)
    color = shade(glass, ramp("TURQ_MID", "DOME_MID", "DOME_SH", "TEAL_DEEP"))
    fold = np.sin(1.7 * x + 1.35 * np.cos(1.25 * y + 0.65 * z)) + np.cos(1.9 * y - 0.43 * z)
    color = put(color, (fold > 0.42) | (np.abs(x) < 0.32), P["DOME_SH"])
    color = put(color, (z > 26.4) & (x < -0.1) & (y < 0.5), P["WHITE_HI"])
    color = put(color, (y < -2.5) & (x < -1.8) & (z > 24.45), P["CYAN_HAIR_HI"])
    color = put(color, (z > 25) & (x < -2.6) & (y < -2.3), P["WHITE_HI"])
    rig.col = put(col, (glass <= 0) & (z > 22.05), color)


def build(char_name, pose_name):
    name = pose_name.removesuffix("_mirror")
    pose = _STANCES[name]
    if pose_name.endswith("_mirror"):
        pose = _mirror_pose(pose)
    rig = Rig(pose)
    rig.arms = [(rig.world_of_torso((side * 4.15, 0, 12.8)), elbow, hand)
                for side, (_, elbow, hand) in zip((-1, 1), rig.arms, strict=True)]
    _legs(rig)
    _body(rig)
    remote = 0
    if name.startswith("remote_idle"):
        remote = 1 if pose.get("mirrored") else -1
    if name.startswith("remote_walk"):
        remote = -1 if pose.get("mirrored") else 1
    _arms(rig, remote)
    _face(rig)
    _hair(rig)
    if char_name == "android_20_hat":
        _hat(rig)
    else:
        _dome(rig)
    rig.effects()
    for i in range(pose["marks"]):
        side = 1 if pose.get("mirrored") else -1
        z = 23 + i * 1.8
        mark = sd_capsule(rig.Hx, rig.Hy, rig.Hz, side * 7.5, -3, z, side * (8.5 + i), -3, z + i, 0.45)
        rig.col = put(rig.col, mark <= 0, P["WHITE_HI"])
    return rig.finish()
