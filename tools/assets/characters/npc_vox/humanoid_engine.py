"""The heroes' other looks (halo, cheering, ...) and Android 16."""
import numpy as np

from npc_vox import android_16
from npc_vox.palette import P
from playable_vox.engine import _hero_modules, build_character_pose as _build_hero_pose


def _add_halo(col):
    """Add a sculpted golden DBZ angel halo hovering above the top non-zero voxel."""
    zs_occ = np.flatnonzero(col.any(axis=(1, 2)))
    if not len(zs_occ):
        return col
    top_z = int(zs_occ[-1])
    sz, sy, sx = col.shape
    need_sz = max(sz, top_z + 12)
    if need_sz > sz:
        pad = np.zeros((need_sz - sz, sy, sx), dtype=col.dtype)
        col = np.concatenate([col, pad], axis=0)
        sz = need_sz
    scale = 0.50
    xs = (np.arange(sx, dtype=np.float32) + 0.5 - sx / 2.0) * scale
    ys = (np.arange(sy, dtype=np.float32) + 0.5 - sy / 2.0) * scale
    zs = (np.arange(sz, dtype=np.float32) + 0.5) * scale
    Z, Y, X = np.meshgrid(zs, ys, xs, indexing="ij")
    hz = (top_z + 5) * scale
    r_major = 3.8
    r_minor = 0.75
    torus = np.sqrt((np.sqrt(X * X + Y * Y) - r_major) ** 2 + (Z - hz) ** 2) - r_minor
    m_halo = (torus <= 0.0) & (col == 0)
    hc = np.where(Z >= hz + 0.15, P["SSJ_HI"], np.where(Z >= hz - 0.25, P["GOLD_HI"], P["GOLD_MID"]))
    return np.where(m_halo, hc, col)


def build_humanoid_pose(char_name, pose_name):
    """col[z, y, x] of a hero, with a halo for NAME_halo."""
    if char_name == "android_16":
        return android_16.build(pose_name)
    halo = char_name.endswith("_halo")
    base_name = char_name[:-5] if halo else char_name
    module = next((m for m in _hero_modules() if base_name in m.FORMS and pose_name in m.POSES), None)
    col = module.build(base_name, pose_name) if module else _build_hero_pose(base_name, pose_name)
    if halo:
        col = _add_halo(col)
        if module and col[-1].any():
            col = np.concatenate([col, np.zeros((1, col.shape[1], col.shape[2]), dtype=col.dtype)], axis=0)
    assert max(col.shape) <= 255
    return col
