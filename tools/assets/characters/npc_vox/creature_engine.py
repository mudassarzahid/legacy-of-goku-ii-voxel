"""The dinosaur egg, and which module builds the other creatures without a family of their own."""
import numpy as np

from npc_vox.alligator import build_alligator
from npc_vox.palette import P
from npc_vox.triceratops_juv import build_juvenile
from playable_vox.vox_io import cel_ramp_4, clean_isolated, sd_bezier_spike, sd_ellipsoid, sdf_light_and_crease, smin

# Voxels (x, y, z) of each model's grid.
CREATURE_SPECS = {
    "dino_egg": {"dims": (38, 38, 46)},
    "alligator": {"dims": (40, 80, 46)},
    "triceratops_juv": {"dims": (64, 88, 64)},
}


def _grid(dims):
    sx, sy, sz = dims
    scale = 0.50
    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * scale
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * scale
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * scale
    return np.meshgrid(zs, ys, xs, indexing="ij")


def _ramp(key):
    t = {
        "sky":      (P["SKY_HI"], P["SKY_MID"], P["SKY_SH"], P["BLUE_MID"]),
        "blue":     (P["BLUE_HI"], P["BLUE_MID"], P["BLUE_SH"], P["BLUE_DEEP"]),
        "red":      (P["RED_HI"], P["RED_MID"], P["RED_SH"], P["RED_DEEP"]),
        "green":    (P["GREEN_HI"], P["GREEN_MID"], P["GREEN_SH"], P["GREEN_DEEP"]),
        "gi_org":   (P["GI_ORG_HI"], P["GI_ORG_MID"], P["GI_ORG_SH"], P["GI_ORG_DEEP"]),
        "amber":    (P["AMBER_HI"], P["AMBER_MID"], P["AMBER_SH"], P["AMBER_DEEP"]),
        "brown":    (P["BROWN_HI"], P["BROWN_MID"], P["BROWN_SH"], P["BROWN_DEEP"]),
        "chestnut": (P["CHESTNUT_HI"], P["CHESTNUT_MID"], P["CHESTNUT_SH"], P["CHESTNUT_DEEP"]),
        "ochre":    (P["OCHRE_HI"], P["OCHRE_MID"], P["OCHRE_SH"], P["OCHRE_DEEP"]),
        "cell":     (P["CELL_HI"], P["CELL_MID"], P["CELL_SH"], P["CELL_DEEP"]),
        "lime":     (P["LIME_HI"], P["LIME_MID"], P["LIME_SH"], P["LIME_DEEP"]),
        "mag":      (P["MAG_HI"], P["MAG_MID"], P["MAG_SH"], P["MAG_DEEP"]),
        "pink":     (P["PINK_HI"], P["PINK_MID"], P["PINK_SH"], P["PINK_DEEP"]),
        "teal":     (P["TEAL_HI"], P["TEAL_MID"], P["TEAL_SH"], P["TEAL_DEEP"]),
        "dino_red": (P["DINO_RED_HI"], P["DINO_RED_MID"], P["DINO_RED_SH"], P["DINO_RED_DEEP"]),
        "gold":     (P["GOLD_HI"], P["GOLD_MID"], P["GOLD_SH"], P["GOLD_DEEP"]),
        "steel":    (P["STEEL_HI"], P["STEEL_MID"], P["STEEL_SH"], P["STEEL_DEEP"]),
        "white":    (P["WHITE_HI"], P["WHITE_MID"], P["WHITE_SH"], P["WHITE_DEEP"]),
        "purp":     (P["PURP_HI"], P["PURP_MID"], P["PURP_SH"], P["PURP_DEEP"]),
        "dark":     (P["DARK_HI"], P["DARK_MID"], P["DARK_SH"], P["DARK_DEEP"]),
        "smoke":    (P["SMOKE_HI"], P["SMOKE_MID"], P["SMOKE_SH"], P["SMOKE_DEEP"]),
    }
    return t[key]


def _pose_idx(pose_name):
    return int(pose_name[-1]) if pose_name and pose_name[-1].isdigit() else 0


def _paint_eyes(col, X, Y, Z, ex, ey, ez, rx=0.65, rz=0.75, color=P["EYE_PUPIL"]):
    m = (np.abs(np.abs(X) - ex) <= rx) & (np.abs(Y - ey) <= 0.85) & (np.abs(Z - ez) <= rz) & (col != 0)
    col = np.where(m, P["EYE_WHITE"], col)
    m_p = (np.abs(np.abs(X) - (ex - 0.15)) <= rx * 0.55) & (np.abs(Y - ey) <= 0.85) & (np.abs(Z - ez) <= rz * 0.65) & (col != 0)
    return np.where(m_p, color, col)


def _build_dino_egg(pose_name):
    """Spotted Dino Egg (cid=43) with idle wobble and progressive hatch crack / baby dino."""
    Z, Y, X = _grid(CREATURE_SPECS["dino_egg"]["dims"])
    idx = _pose_idx(pose_name)
    tilt = 0.7 if pose_name == "idle_1" else 0.0
    Xc = X - (Z - 8.5) * (0.06 if tilt else 0.0)
    d_egg = sd_ellipsoid(Xc, Y, Z, 0.0, 0.0, 9.8, 5.6, 5.6, 9.5)
    # Taper narrower toward top (+Z) to form classic tall ovoid egg shape
    d_egg += np.maximum(0.0, (Z - 9.8) * 0.16)
    if pose_name.startswith("hatch") and idx >= 2:
        # Top cap splits open on hatch_2, leaving bottom half cup on hatch_3
        cut_z = 9.8 if idx == 2 else 6.8
        d_shell = np.maximum(d_egg, Z - cut_z)
        d_shell = np.maximum(d_shell, -sd_ellipsoid(Xc, Y, Z, 0.0, 0.0, 7.6, 4.6, 4.6, 6.4))
        # Cute grey-tan baby dino peeking/emerging from the broken shell
        d_dino_b = sd_ellipsoid(X, Y, Z, 0.0, 0.4, 8.2 if idx == 2 else 9.6, 3.6, 4.0, 3.8)
        d_dino_h = sd_ellipsoid(X, Y, Z, 0.0, -1.8, 12.2 if idx == 2 else 13.8, 3.4, 3.6, 3.1)
        d_horns = np.minimum(
            sd_bezier_spike(X, Y, Z, (-1.8, -1.6, 14.5 if idx == 2 else 16.0), (-2.2, -3.2, 15.6 if idx == 2 else 17.1), (-2.4, -4.4, 16.4 if idx == 2 else 17.9), 0.7, 0.45, 0.15, steps=4),
            sd_bezier_spike(X, Y, Z, ( 1.8, -1.6, 14.5 if idx == 2 else 16.0), ( 2.2, -3.2, 15.6 if idx == 2 else 17.1), ( 2.4, -4.4, 16.4 if idx == 2 else 17.9), 0.7, 0.45, 0.15, steps=4),
        )
        d_dino = smin(d_dino_b, np.minimum(d_dino_h, d_horns), 0.5)
        ndl_s, _ = sdf_light_and_crease(d_shell)
        ndl_d, _ = sdf_light_and_crease(d_dino)
        col = np.where(d_shell <= 0.0, cel_ramp_4(ndl_s, *_ramp("white")), np.uint8(0))
        spots = (np.sin(X * 0.85) * np.cos(Y * 0.85) * np.sin((Z - 3.0) * 0.75)) > 0.42
        col = np.where((d_shell <= 0.0) & spots, P["OCHRE_MID"], col)
        col = np.where(d_dino <= 0.0, cel_ramp_4(ndl_d, *_ramp("ochre")), col)
        col = np.where(d_horns <= 0.0, P["WHITE_HI"], col)
        col = _paint_eyes(col, X, Y, Z, 1.45, -4.6, 12.6 if idx == 2 else 14.2, 0.55, 0.6)
        return clean_isolated(col)

    m = d_egg <= 0.0
    ndl, _ = sdf_light_and_crease(d_egg)
    col = np.where(m, cel_ramp_4(ndl, *_ramp("white")), np.uint8(0))
    spots = (np.sin(Xc * 0.85) * np.cos(Y * 0.85) * np.sin((Z - 2.5) * 0.75)) > 0.42
    col = np.where(m & spots, P["OCHRE_MID"], col)
    if pose_name.startswith("hatch"):
        crack = (np.abs(Z - 9.0 - np.sin(Xc * 1.4) * 1.6) < (0.45 + idx * 0.25)) & (Y < 0.5)
        if idx >= 1:
            crack |= (np.abs(Xc - np.sin(Z * 1.3) * 1.2) < 0.5) & (Z > 6.5) & (Z < 14.5) & (Y < -1.0)
        col = np.where(m & crack, P["DARK_MID"], col)
    return clean_isolated(col)


def build_creature_pose(char_name, pose_name):
    dims = CREATURE_SPECS[char_name]["dims"]
    if char_name == "alligator":
        return build_alligator(pose_name, *_grid(dims))
    if char_name == "triceratops_juv":
        return build_juvenile(pose_name, dims)
    return _build_dino_egg(pose_name)
