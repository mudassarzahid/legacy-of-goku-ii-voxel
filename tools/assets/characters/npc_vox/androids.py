"""Limbs and the Red Ribbon badge the androids share."""
import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Rig, put, shade
from playable_vox.vox_io import smin


def legs_and_boots(rig, pants, boots, *, thigh=(2.02, 1.80), calf=(1.80, 1.50), pelvis=1.90,
                   pants_fn=None, boot_fn=None, boot_r=(1.54, 1.48)):
    col, X, Y, Z = rig.col, rig.X, rig.Y, rig.Z
    legs, d_pel = rig.leg_sdfs(thigh=thigh, calf=calf, pelvis=pelvis)
    d_legs = d_pel
    for d_th, d_cf in legs:
        d_legs = smin(d_legs, smin(d_th, d_cf, 0.38), 0.48)
    m = d_legs <= 0.0
    c = shade(d_legs, pants, curv_k=0.7)
    if pants_fn is not None:
        c = pants_fn(c, d_legs, legs, d_pel)
    col = put(col, m, c)
    for d_b, ap, grounded in rig.boot_sdfs(r=boot_r):
        bc = shade(d_b, boots, t=(0.38, -0.04, -0.48))
        if boot_fn is not None:
            bc = boot_fn(bc, d_b, ap, grounded)
        if grounded:
            bc = np.where(Z < 0.85, boots[3], bc)
        col = put(col, d_b <= 0.0, bc)
    rig.col = col
    return d_legs


def arms_and_hands(rig, sleeve, hand, *, upper=(1.44, 1.22), fore=(1.22, 1.10), hand_r=(1.26, 1.24, 1.26),
                   fore_fn=None, cuff=None, cuff_at=0.72, hand_fn=None):
    col, X, Y, Z = rig.col, rig.X, rig.Y, rig.Z
    for d_up, d_fo, d_hd, (s, e, h) in rig.arm_sdfs(upper=upper, fore=fore, hand=hand_r):
        d_arm = smin(d_up, d_fo, 0.35)
        ac = shade(d_arm, sleeve)
        if fore_fn is not None:
            ac = fore_fn(ac, d_arm, d_up, d_fo, s, e, h)
        if cuff is not None:
            t = Rig.along(X, Y, Z, e, h)
            ac = np.where((d_fo <= 0.0) & (t > cuff_at), shade(d_arm, cuff), ac)
        col = put(col, d_arm <= 0.0, ac)
        hc = shade(d_hd, hand, t=(0.34, -0.04, -0.42))
        if hand_fn is not None:
            hc = hand_fn(hc, d_hd, h)
        col = put(col, d_hd <= 0.0, hc)
    rig.col = col


def rr_badge(col, mask, u, v, size=1.0):
    """The Red Ribbon badge: red field, a black bar and white ribbon tails (u right, v up)."""
    m = mask & (np.abs(u) < 1.15 * size) & (np.abs(v) < 0.95 * size)
    col = put(col, m, P["RED_HI"])
    col = put(col, m & (np.abs(u) < 0.32 * size), P["DARK_DEEP"])
    col = put(col, m & (np.abs(u) > 0.70 * size) & (np.abs(v) < 0.35 * size), P["RED_SH"])
    return col
