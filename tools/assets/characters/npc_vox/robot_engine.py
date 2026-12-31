"""The punching bag; the destroyers have a module of their own."""
import math

import numpy as np

from npc_vox.destroyer import build_destroyer
from npc_vox.palette import P
from playable_vox.vox_io import cel_ramp_4, clean_isolated, sd_capsule, sdf_light_and_crease

ROBOT_SPECS = {
    # One chassis with other shell and metal colours (CharacterDefs 37..39).
    "destroyer_red": {"body": "metal", "dome": "red"},
    "destroyer_gold": {"body": "gold", "dome": "red"},
    "destroyer_green": {"body": "metal", "dome": "shell_green"},
    "punching_bag": {"dims": (36, 36, 62)},
}


def _make_grid(dims):
    sx, sy, sz = dims
    scale = 0.50
    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * scale
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * scale
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * scale
    return np.meshgrid(zs, ys, xs, indexing="ij")


def _build_punching_bag(pose_name):
    Z, Y, X = _make_grid(ROBOT_SPECS["punching_bag"]["dims"])
    col = np.zeros(X.shape, dtype=np.uint8)
    ang = 0.0
    if pose_name == "swing_l":
        ang = -0.28
    elif pose_name == "swing_r":
        ang = 0.28
    # Pivot near top Z=26 -> hang down to Z=4
    px, pz = 0.0, 26.0
    bx = px + math.sin(ang) * 20.0
    bz = pz - math.cos(ang) * 20.0
    tx = px + math.sin(ang) * 6.5
    tz = pz - math.cos(ang) * 6.5
    d_chain = sd_capsule(X, Y, Z, px, 0.0, pz + 3.0, tx, 0.0, tz, 0.6, 0.6)
    d_bag = sd_capsule(X, Y, Z, tx, 0.0, tz, bx, 0.0, bz, 3.6, 3.8)
    m_ch = d_chain <= 0.0
    m_bg = d_bag <= 0.0
    ndl, _ = sdf_light_and_crease(d_bag)
    # Azure vinyl with a gloss streak down his left and a dark cap under the chain.
    bc = cel_ramp_4(ndl, P["GEM_BLUE"], P["AZURE_MID"], P["AZURE_SH"], P["CB_DEEP"])
    lean = X - tx - (bx - tx) * (tz - Z) / (tz - bz)
    bc = np.where((Y < 0.0) & (np.abs(lean + 1.6) < 0.6), P["BANDANA_B_HI"], bc)
    bc = np.where(Z < bz - 2.6, P["CB_DEEP"], bc)
    bc = np.where(Z > tz + 2.6, P["NAVY_SH"], bc)
    col = np.where(m_bg, bc, col)
    col = np.where(m_ch, P["STEEL_SH"], col)
    return clean_isolated(col)


def build_robot_pose(char_name, pose_name):
    if char_name == "punching_bag":
        return _build_punching_bag(pose_name)
    return build_destroyer(ROBOT_SPECS[char_name], pose_name)
