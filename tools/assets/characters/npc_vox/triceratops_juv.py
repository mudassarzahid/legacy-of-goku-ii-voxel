"""Juvenile triceratops. CharacterDefs 125 and 126 share all 56 drawings."""
from dataclasses import dataclass

import numpy as np

from npc_vox.palette import P
from npc_vox.sculpt_kit import Volume, ramp, shade
from playable_vox.engine import _inv_transform
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin


@dataclass(frozen=True)
class Pose:
    # Head nod, turn and tilt about the neck. Each foot is (travel, lift).
    head: tuple = (0, 0, 0)
    reach: float = 0
    lift: float = 0
    body: float = 0
    tail: float = -5
    feet: tuple = ((0, 0),) * 4
    closed: bool = False
    flecks: int = 0


POSES = {
    "idle_0": Pose(head=(-5, 0, 0)),
    "idle_1": Pose(head=(4, 0, 0), reach=-0.32, lift=-0.83, tail=5, closed=True),
    "walk_0": Pose(head=(7, -5, 2), body=-0.5, tail=6, feet=((2.8, 0), (-2.4, 0), (-2, 0), (2.4, 0))),
    "walk_1": Pose(head=(-3, -3, 0), body=0.6, tail=1, feet=((0, 0), (0, 2.8), (0, 2.2), (0, 0))),
    "walk_2": Pose(head=(7, 5, -2), body=-0.5, tail=-6, feet=((-2.4, 0), (2.8, 0), (2.4, 0), (-2, 0))),
    "walk_3": Pose(head=(-3, 3, 0), body=0.6, tail=-1, feet=((0, 2.8), (0, 0), (0, 0), (0, 2.2))),
    "hurt_0": Pose(head=(-11, 6, 8), reach=-1, lift=1, closed=True, flecks=1,
                   feet=((1, 2.1), (0, 1.4), (-1, 0), (0, 0))),
    "hurt_1": Pose(head=(13, -12, -9), reach=-1.1, body=-1, tail=6, closed=True, flecks=2,
                   feet=((1, 0), (2, 0), (-1, 0), (-1, 0))),
    "hurt_2": Pose(head=(8, 3, 4), body=-0.7, tail=1, closed=True),
    "hurt_3": Pose(head=(-5, 0, 0)),
    "charge_0": Pose(head=(19, -4, 2), reach=-0.7, body=-0.8, tail=1,
                     feet=((-1, 0), (-1, 0), (2, 0), (2, 0))),
    "charge_1": Pose(head=(25, 2, -2), reach=1.5, lift=0.7, tail=-2,
                     feet=((1, 2.6), (0, 2.2), (-3, 0), (-3, 0))),
    "charge_2": Pose(head=(12, 5, -3), reach=1.8, lift=1.5, body=0.8, tail=2,
                     feet=((3.6, 0), (3, 0), (1, 2.8), (0, 2.5))),
    "charge_3": Pose(head=(17, 0, 1), reach=0.7, body=-0.6, tail=0,
                     feet=((1, 0), (1, 0), (3, 0), (3, 0))),
}

HIDE = ramp("OCHRE_HI", "OCHRE_MID", "OCHRE_SH", "BROWN_SH")
EDGE = ramp("OCHRE_MID", "BROWN_MID", "BROWN_SH", "BROWN_DEEP")
HORN = ramp("NG_1", "NG_3", "NG_4", "NG_6")


def _body(model, p):
    h = p.body
    model.bar((0, -2.35, 10.1+h), (0, 5.2, 9.2+h), 8.55, HIDE, 7.24)
    model.oval((0, 1.3, 12+h), (8.35, 9.1, 7.82), HIDE)
    model.bar((0, 8, 8+h), (p.tail*0.26, 13, 4.2), 4.3, HIDE, 2.34)
    model.bar((p.tail*0.26, 13, 4.2), (p.tail, 16, 2.1), 2.35, HIDE, 0.53)
    for y, z in ((-1, 19.5), (1.6, 19.75), (4.2, 19.2), (6.6, 18)):
        model.oval((0, y, z+h), (0.85, 1.52, 0.61), HIDE)
    for i, (step, lift) in enumerate(p.feet):
        front = i < 2
        side = 1 if i % 2 else -1
        x, y = (5.4*side, -5.1) if front else (6.15*side, 7.2)
        foot = (x, y-step, 1.51+lift)
        joint = (x*1.09, y-0.44*step+(0.76 if front else -2.55), 6.1+0.5*(h+lift))
        model.bar((x, y, 10.3+h), joint, 3.14 if front else 3.82, HIDE, 2.65)
        model.bar(joint, foot, 2.39, HIDE, 2.13)
        model.oval(foot, (2.49, 2.82, 1.66), HIDE)
        for toe in (-1, 0, 1):
            model.oval((x+1.51*toe, y-step-2.37+0.4*abs(toe), 0.83+lift), (0.73, 1, 0.85), HORN)


def _head(model, p):
    center = (0, -5.7-p.reach, 12.65+p.lift+p.body)
    col, x, y, z = model.region(center, (15, 16, 15))
    u, v, h = _inv_transform(x, y, z, center, p.head, (0, 0, 0))
    a = np.abs(u)
    # A cupped shield with a peaked crown and a stepped, honey-coloured lip.
    # Slope the top back so the frill and head read as one mass in profile.
    depth = v - 0.34*h + 0.023*u*u
    r = ((a/11.65)**1.62 + (np.abs(h-1.6)/10.28)**1.62)**(1/1.62)
    plate = np.maximum(10*(r-1), np.abs(depth)-2.46+1.04*r)
    plate = np.maximum(plate, -4.65-h)
    ridge = np.hypot((r-0.91)*10, depth+1.33) - 1.07
    plate = np.maximum(smin(plate, ridge, 0.45), -4.78-h)
    colour = shade(plate, HIDE, t=(0.62, 0.02, -0.5))
    line = (r > 0.72) & (r < 0.79) & (depth < 0)
    model.paint(col, plate, np.where(line, P["BROWN_MID"], colour))
    for dx, dz in ((0, 11.3), (3.4, 10.45), (6.55, 9.05), (9.1, 6.82)):
        knob = sd_ellipsoid(a, v, h, dx, 0.34*dz-0.023*dx**2-0.62, dz, 1.25, 1.36, 1.15)
        model.paint(col, knob, HIDE)

    v = v * 1.09
    skull = sd_ellipsoid(u, v, h, 0, -3.2, -0.18, 7.26, 5.21, 6.3)
    snout = sd_capsule(u, v, h, 0, -5.3, -1.38, 0, -9.45, -3.36, 4.49, 2.62)
    face = smin(skull, snout, 0.7)
    jaw = sd_capsule(u, v, h, 0, -4.98, -4.28, 0, -9.14, -5.1, 2.94, 1.58)
    model.paint(col, jaw, EDGE)
    colour = shade(face, HIDE)
    mouth = (v < -6.35) & (np.abs(h+4.41+0.18*(v+9)) < 0.39)
    nostril = (np.abs(v+10) < 0.65) & (np.abs(h+2.31) < 0.5)
    model.paint(col, face, np.where(mouth | nostril, P["BROWN_SH"], colour))

    # Wrap the sockets around the temples so the amber stare reads at 90°.
    socket = sd_ellipsoid(a, v, h, 3.86, -6.89, 0.57, 2.44, 2.15, 1.95)
    along = 0.74*(a-3.86) + 0.68*(v+6.89)
    line = h-0.44-0.29*along
    lid = (line > -0.22) & (line < 0.43)
    eye = np.where(lid, P["BROWN_DEEP"], P["OCHRE_SH"])
    if not p.closed:
        iris = (line > -1.3) & (line < 0.92) & (np.abs(along) < 1.83)
        eye = np.where(iris, P["HAIR_DEEP"], eye)
        eye = np.where(iris & (np.abs(along+0.12) < 1.22),
                       np.where(line > -0.07, P["AMBER_MID"], P["GOLD_HI"]), eye)
    model.paint(col, socket, eye)
    brow = sd_capsule(a, v, h, 1.92, -8.54, 1.21, 5.96, -6.19, 2.55, 0.62, 0.91)
    model.paint(col, brow, EDGE)
    # Short grey horns stand nearly upright until the whole head pitches.
    for grid, base, tip, radius in (
        (a, (3.48, -5, 3.54), (4.22, -7.79, 10.43), 1.62),
        (u, (0, -9.88, -1.84), (0, -11.88, 4.67), 1.68),
    ):
        model.paint(col, sd_ellipsoid(grid, v, h, *base, 2.01, 2.19, 1.62), EDGE)
        horn = sd_capsule(grid, v, h, *base, *tip, radius, 0.48)
        model.paint(col, horn, HORN)
    if p.flecks:
        for i, (dx, dz) in enumerate(((-2, 2), (0, 4), (-3, -1))):
            start = (-8+dx, -10, 4+dz)
            stop = (start[0]-1.44, -10, start[2]+1.66-i)
            d = sd_capsule(u, v, h, *start, *stop, 0.55 if p.flecks == 1 else 0.46)
            model.paint(col, d, P["WHITE_HI"])


def build_juvenile(name, dims):
    model = Volume(dims[::-1])
    pose = POSES[name]
    _body(model, pose)
    _head(model, pose)
    return clean_isolated(model.col)
