"""Mr. Popo (CharacterDef 93). Joint targets are in pixels, facing -Y."""
from dataclasses import dataclass, field, replace

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, ramp, shade
from playable_vox.poses import _default_pose
from playable_vox.vox_io import sd_bezier_spike, sd_capsule, sd_ellipsoid, sd_round_box, smin

# Lit from straight ahead: a side light would split the wide turban in two halves.
LIGHT = (0.0, -0.28, 0.96)
SKIN = ramp("DARK_DEEP", "HAIR_DEEP", "HAIR_DEEP", "HAIR_DEEP")
LINEN = ramp("WHITE_HI", "NG_1", "BOAR_GREY", "NG_3")
VEST = ramp("BANDANA_SH", "BANDANA_DEEP", "RED_SH", "RED_SH")
SASH = ramp("RED_MID", "RED_SH", "RED_SH", "RED_DEEP")
GOLD = ramp("AMBER_HI", "AMBER_HI", "FIRE_MID", "GI_ORG_MID")
HIPS = 0.9  # rise of the body over the drawing's own pixels, lost again to the tilted camera

REST = ((6.1, 1.0, 7.6), (6.1, 0.5, 5.0))
FORWARD = ((6.3, -0.7, 7.6), (5.9, -3.4, 6.3))
BACK = ((6.3, 2.3, 7.9), (6.1, 3.6, 5.5))


@dataclass(frozen=True)
class Foot:
    y: float = 0.0
    lift: float = 0.0  # ankle height above its planted place
    toe: float = 0.0   # rise of the toe, negative when the foot rolls off it


@dataclass(frozen=True)
class Pose:
    turn: tuple = (0, 0, 0)
    look: tuple = (0, 0, 0)
    right: tuple = REST
    left: tuple = REST
    feet: tuple = field(default=(Foot(), Foot()))
    drop: float = 0
    shift: float = 0
    sway: tuple = (0, 0)  # the loose trouser cloth, trailing the legs in x and y
    swing: float = 0      # the earrings
    breath: float = 0
    blink: bool = False


def _mirrored(pose):
    return replace(pose, turn=(pose.turn[0], -pose.turn[1], -pose.turn[2]),
                   look=(pose.look[0], -pose.look[1], -pose.look[2]), right=pose.left, left=pose.right,
                   feet=pose.feet[::-1], shift=-pose.shift, sway=(-pose.sway[0], pose.sway[1]))


# Left heel lands ahead while the right foot rolls off its toe, right arm forward.
_STRIDE = Pose(turn=(4, 9, 0), look=(-2, -6, 0), right=FORWARD, left=BACK, drop=1,
               feet=(Foot(3.3, 0.75, -0.8), Foot(-3.3, 0, 0.3)), sway=(0.3, 0.7), swing=0.5)
# Weight over the left foot, the right one lifted and swinging through.
_PASS = Pose(turn=(2, -2, -2), look=(0, 1, 0), right=((6.3, 0.6, 7.6), (6.2, -0.6, 5.1)),
             left=((6.2, 1.3, 7.6), (6.2, 1.5, 5.1)), feet=(Foot(1.5, 1.5, -0.5), Foot(-0.2)),
             shift=0.4, sway=(-0.35, 0.5), swing=-0.4)

POSES = {
    "idle_0": Pose(),
    "idle_1": Pose(blink=True, look=(2, 0, 0), breath=0.3, swing=0.3,
                   right=((6.1, 0.8, 7.8), (6.1, 0.1, 5.2)), left=((6.1, 0.8, 7.8), (6.1, 0.1, 5.2))),
    "walk_0": _STRIDE,
    "walk_1": _PASS,
    "walk_2": _mirrored(_STRIDE),
    "walk_3": _mirrored(_PASS),
}
ANIMATIONS = {0: ("idle_0", "idle_1")}
_WALK = ("walk_0", "walk_1", "walk_2", "walk_3")
# Seen from the west the ROM starts on the other foot: the near (left) arm
# leads in its first frame, while the front, rear and east views lead with the right.
DIRECTIONS = {1: (_WALK, _WALK, _WALK[2:] + _WALK[:2], _WALK)}


def _tone(d, material, **kw):
    return shade(d, material, t=(0.50, -0.05, -0.55), light=LIGHT, **kw)


def _rig(pose):
    data = _default_pose(torso_offset=(pose.shift, 0, HIPS - pose.drop), torso_rot=pose.turn,
                         head_rot=pose.look, grid_pad=(56, 56, 60))
    rig = Rig(data)
    for i, side in enumerate((-1, 1)):
        elbow, hand = ((side * x + pose.shift, y, z + HIPS - pose.drop) for x, y, z in (pose.right, pose.left)[i])
        rig.arms[i] = rig.world_of_torso((side * 5.05, 0.5, 10.3)), elbow, hand
    return rig


def _legs(rig, pose):
    xyz, col = (rig.X, rig.Y, rig.Z), rig.col
    sx, sy = pose.sway
    seat = sd_ellipsoid(*xyz, pose.shift, 0.1, 4.9 + HIPS - pose.drop, 4.9, 3.9, 2.1)
    cloth, shoes, cuffs, creases = seat, [], [], []
    for side, foot in zip((-1, 1), pose.feet, strict=True):
        ankle = np.array((side * 2.75, foot.y + 0.35, 1.75 + foot.lift))
        hip = np.array((side * 2.35 + pose.shift, 0, 4.6 + HIPS - pose.drop))
        # The cloth balloons at the calf and is gathered above the shoe.
        calf = hip * 0.32 + ankle * 0.68 + (sx, sy - 0.1, 0.7)
        leg = smin(sd_capsule(*xyz, *hip, *calf, 2.35, 2.45), sd_ellipsoid(*xyz, *calf, 2.62, 2.75, 1.95), 0.5)
        # Creases gather toward the ankle.
        around = np.cos(7 * np.arctan2(rig.Y - calf[1], rig.X - calf[0]))
        leg += 0.24 * np.clip(-around - 0.35, 0, 1) * np.clip((hip[2] + 0.4 - rig.Z) / 2, 0, 1)
        cloth = smin(cloth, leg, 0.35)
        creases.append((around < -0.62) & (rig.X * side > 0.4) & (rig.Z < hip[2]))
        cuffs.append(sd_capsule(*xyz, *(ankle + (0, 0, 0.35)), *(ankle - (0, 0, 0.35)), 1.62))
        heel = ankle + (0, 0.65, -0.65)
        ball = ankle + (side * 0.15, -2.1, -0.85 + foot.toe * 0.6)
        tip = ball + (side * 0.1, -2.15, 0.5 + foot.toe * 0.5)
        shoe = smin(sd_capsule(*xyz, *heel, *ball, 1.28, 1.36),
                    sd_bezier_spike(*xyz, ball, tip, tip + (0, 0.35, 1.5), 1.15, 0.7, 0.4, steps=6), 0.3)
        shoes.append(np.maximum(shoe, 0.05 - rig.Z))
    cloth = np.maximum(cloth, 0.9 - rig.Z)
    color = _tone(cloth, LINEN, curv_k=0.5)
    color = put(color, creases[0] | creases[1], LINEN[2])
    for shoe, cuff in zip(shoes, cuffs, strict=True):
        col = put(col, cuff <= 0, _tone(cuff, ramp("BOAR_GREY", "NG_3", "NG_3", "NG_5")))
        leather = _tone(shoe, ramp("BANDANA_DEEP", "RED_SH", "RED_SH", "RED_DEEP"))
        col = put(col, shoe <= 0, leather)
    col = put(col, cloth <= 0, color)
    rig.col = col


def _hem(x, y):
    """The vest is cut away over the hips and dips in the middle of the back."""
    side = np.clip(np.abs(x) / 5.0, 0, 1)
    return np.where(y < 0, 5.9 + 0.7 * side, 5.7 + 1.4 * side**2)


def _torso(rig, pose):
    x, y, z = rig.Tx, rig.Ty, rig.Tz
    ax = np.abs(x)
    b = pose.breath
    chest = sd_round_box(x, y, z, 0, 0.25, 8.6, 4.75, 3.5, 3.6, 2.4)
    belly = sd_ellipsoid(x, y, z, 0, -0.35, 6.9, 4.95, 4.15 + b * 0.5, 2.9 + b)
    body = smin(chest, belly, 0.8)
    col = put(rig.col, body <= 0, _tone(body, SKIN))
    sash = np.maximum(body - 0.25, np.abs(z - 5.9) - 1.55)
    color = _tone(body, SASH)
    color = put(color, np.abs(z - 5.95 + 0.12 * x) < 0.27, P["RED_DEEP"])
    # Between the vest fronts the skin dips into the sash as a small V.
    col = put(col, (sash <= 0) & ~((y < 0) & (z > 6.4 + 0.75 * ax)), color)
    vest = body - 0.62
    hem = _hem(x, y)
    gap = 1.55 + 1.05 * np.clip(z - 9.3, 0, 2.2)
    front = y < -0.5
    inside = (z > hem) & (z < 11.7) & ~(front & (ax < gap))
    color = _tone(vest, VEST)
    # Broad pleats hang from the shoulder seam, lit where they stand out.
    back = (y > 1.5) & (z < 10.6 - 0.28 * ax)
    pleat = np.mod(ax + 0.8, 1.6)
    color = put(color, back, P["BANDANA_DEEP"])
    color = put(color, back & (pleat > 0.7) & (z < 9.6 - 0.28 * ax), P["BANDANA_SH"])
    color = put(color, back & (pleat < 0.4), P["RED_SH"])
    edge = front & (ax < gap + 0.62)
    color = put(color, edge | (z < hem + 0.72), _tone(vest, GOLD))
    col = put(col, (vest <= 0) & inside, color)
    for side in (-1, 1):
        # Gold piping round the armhole, open towards the arm.
        ring = np.hypot(np.hypot(y - 0.55, (z - 9.2) * 0.95) - 1.85, np.abs(x - side * 4.75) * 0.6) - 0.42
        col = put(col, ring <= 0, _tone(ring, GOLD))
    rig.col = col


def _arms(rig):
    xyz, col = (rig.X, rig.Y, rig.Z), rig.col
    for side, (shoulder, elbow, hand) in zip((-1, 1), rig.arms, strict=True):
        upper = sd_capsule(*xyz, *shoulder, *elbow, 1.5, 1.25)
        fore = sd_capsule(*xyz, *elbow, *hand, 1.25, 1.02)
        fist = sd_round_box(*xyz, *hand, 1.12, 1.2, 1.15, 0.7)
        thumb = sd_ellipsoid(*xyz, hand[0] - side * 0.65, hand[1] - 0.95, hand[2] + 0.2, 0.55, 0.6, 0.75)
        arm = smin(smin(upper, fore, 0.35), smin(fist, thumb, 0.2), 0.3)
        col = put(col, arm <= 0, _tone(arm, SKIN))
        t = Rig.along(*xyz, shoulder, elbow)
        band = np.maximum(upper - 0.32, np.abs(t - 0.62) - 0.21)
        color = put(_tone(upper, GOLD), np.abs(t - 0.62) < 0.07, P["GI_ORG_MID"])
        col = put(col, band <= 0, color)
    rig.col = col


def _face(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    skull = sd_ellipsoid(x, y, z, 0, 0.1, 16.0, 4.95, 4.7, 4.6)
    jaw = sd_ellipsoid(x, y, z, 0, -0.55, 14.2, 4.75, 4.2, 2.45)
    nose = sd_ellipsoid(x, y, z, 0, -4.75, 14.5, 0.75, 0.6, 0.5)
    head = smin(smin(skull, jaw, 0.9), nose, 0.3)
    color = _tone(head, SKIN)
    front = y < -2.2
    ex = (ax - 1.75) / 1.3
    if pose.blink:
        lid = front & (ax > 0.6) & (ax < 2.6) & (np.abs(z - 14.85 + 0.25 * ex**2) < 0.28)
        color = put(color, lid, P["NG_5"])
    else:
        eye = front & (np.abs(ex)**2.6 + np.abs((z - 15.25) / 1.3)**2.6 <= 1)
        pupil = eye & (ax < 1.5) & (z < 15.5)
        color = put(color, eye, P["EYE_WHITE"])
        color = put(color, pupil, P["NG_6"])
    mouth = (y < -3) & (ax < 1.25) & (np.abs(z - 13.25 - 0.1 * ax**2) < 0.42)
    color = put(color, mouth, P["RED_MID"])
    rig.col = put(rig.col, head <= 0, color)


def _ears(rig, pose):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    for side in (-1, 1):
        ear = sd_bezier_spike(x, y, z, (side * 4.7, 1.6, 14.9), (side * 6.1, 1.8, 15.6), (side * 7.2, 2.2, 17.6),
                              1.0, 0.85, 0.3, steps=6)
        color = _tone(ear, SKIN)
        color = put(color, (y < 1.5) & (np.abs(x) > 5.6) & (z > 15.2) & (z < 16.6), P["DARK_DEEP"])
        rig.col = put(rig.col, ear <= 0, color)
        hoop = np.hypot(np.hypot(y - 1.8 - pose.swing * 0.5, z - 14.6) - 0.95, x - side * 5.75)
        rig.col = put(rig.col, hoop < 0.32, np.where(z > 14.4, P["AMBER_HI"], P["FIRE_MID"]))


def _turban(rig):
    x, y, z = rig.Hx, rig.Hy, rig.Hz
    ax = np.abs(x)
    crown = sd_ellipsoid(x, y, z, 0, 1.4, 18.9, 6.35, 5.6, 4.75)
    nape = sd_ellipsoid(x, y, z, 0, 2.5, 16.4, 5.75, 4.5, 3.6)
    dome = smin(crown, nape, 0.8)
    # Each turn of cloth rises to the jewel in front and hangs as a swag behind.
    # The two slopes meet flat at the sides, so the folds run on without a seam.
    turn = z + 0.28 * y - 0.62 * ax * np.tanh((y - 1.4) / 3)
    fold = np.mod(turn, 2.4) / 2.4
    # Behind, the last length of cloth is pleated down from the crown.
    pleats = (y > 1.5) & (ax < 3.8) & (z > 18.6 + 0.1 * ax**2)
    fold = np.where(pleats, np.mod(ax + 0.9, 1.8) / 1.8, fold)
    # One plain round of cloth closes the crown.
    top = np.hypot(x, y - 1.4) < 2.6
    fold = np.where(top & (z > 21), 0.5, fold)
    # Every turn is tucked under the one above, a rounded lip over a shadow.
    wrap = dome + 0.75 * np.clip(0.42 - fold, 0, 1)
    rim = 17.4 - 0.44 * np.clip(y + 3, 0, 10)
    wrap = np.maximum(wrap, (rim - z) * 0.9)
    color = np.select([fold < 0.2, fold < 0.42, fold < 0.82], [LINEN[3], LINEN[1], LINEN[0]], LINEN[2])
    low = _tone(dome, (0, 0, 1, 1)) == 1
    color = put(color, low & (color == LINEN[0]), LINEN[1])
    rig.col = put(rig.col, wrap <= 0, color)
    # A tall blue stone in a gold setting, pointed at both ends.
    setting = np.maximum(ax / 1.55 + np.abs(z - 18.6) / 2.9 - 1, 0)
    r = dome - 0.55
    plate = (setting == 0) & (r <= 0) & (y < 0)
    color = np.where((x < 0.5) & (z > 17.6) | (z > 20), P["AMBER_HI"], P["FIRE_MID"])
    stone = (ax < 0.55) & (np.abs(z - 18.5) < 1.55)
    color = put(color, stone, np.where(z > 19.2, P["BANDANA_B_HI"], P["CB_MID"]))
    rig.col = put(rig.col, plate, color)


def build(char_name, pose_name):
    assert char_name == "mr_popo"
    pose = POSES[pose_name]
    rig = _rig(pose)
    _legs(rig, pose)
    _torso(rig, pose)
    _arms(rig)
    _face(rig, pose)
    _turban(rig)
    _ears(rig, pose)
    return rig.finish()
