"""Butterfly (CharacterDef 25) hovering at ~4.5 px altitude in GBA pixels, facing -Y."""
from dataclasses import dataclass, replace
from math import cos, radians, sin

import numpy as np

from npc_vox.palette import P
from playable_vox.vox_io import clean_isolated, sd_capsule, sd_ellipsoid, smin

VOX = 0.50
GRID = (36, 34, 34)  # z, y, x voxels; cropped symmetrically in XY around the body axis

# Warm buttercup yellow-gold wing core (zero green tint under ModelOrbit's directional light),
# distinct dorsal/ventral tones, crisp orange outer rim (#ff9418), darker orange inner edge.
TOP_CORE = P["FIRE_HI"]
TOP_MID = P["AMBER_HI"]
BOT_CORE = P["AMBER_HI"]
BOT_MID = P["MF_ORANGE"]
EDGE_GOLD = P["MF_ORANGE"]
RIM_ORG = P["FIRE_MID"]
INNER_ORG = P["FIRE_MID"]
INNER_DEEP = P["AMBER_MID"]

# Warm tan-brown body matching ROM #c59452 highlight and #a46a31 flanks/legs.
BODY_HI = P["TAN_HI"]
BODY_MID = P["HAT_SH"]
BODY_SH = P["SKIN_W_SHADE"]
LEG_COL = P["SKIN_W_SHADE"]


@dataclass(frozen=True)
class Pose:
    dihedral: float            # forewing angle above horizontal (degrees)
    hind_dihedral: float       # hindwing angle above horizontal (degrees)
    z_body: float = 5.8        # thorax centre altitude in GBA px
    pitch: float = 0.0         # nose-up pitch (degrees; negative pitches nose down toward South)
    roll: float = 0.0          # bank roll around nose-tail axis (degrees)
    fore_sweep: float = 4.0    # forewing forward sweep (degrees)
    hind_sweep: float = -10.0  # hindwing rear sweep (degrees)
    wing_scale: float = 1.0    # span scale
    chord_scale: float = 1.0   # chord fullness
    hind_trail: float = 2.05   # hindwing trailing extent (trimmed slightly on perched poses)
    hinge_x: float = 0.52      # wing root X offset from body centreline
    hinge_z: float = 0.28      # wing root Z offset on dorsal thorax
    bow: float = 0.0           # outward bow in X along span (keeps closed U-wings open)
    perched: bool = False      # tiny tucked legs under thorax in resting profile
    feet_z: float = 4.5        # bottom altitude of perched legs (matches batch-original base 9)
    mirror: bool = False


_SOUTH_FLY = {
    "fly_0": Pose(dihedral=14.0, hind_dihedral=6.0, z_body=6.0, pitch=-26.0,
                  fore_sweep=6.0, hind_sweep=-12.0, wing_scale=0.96, chord_scale=1.32,
                  hinge_x=0.46),
    "fly_1": Pose(dihedral=46.0, hind_dihedral=38.0, z_body=5.6, pitch=-18.0,
                  fore_sweep=4.0, hind_sweep=-10.0, wing_scale=1.06, chord_scale=1.18,
                  hinge_x=0.54, bow=0.22),
    "fly_2": Pose(dihedral=75.0, hind_dihedral=69.0, z_body=5.4, pitch=-14.0,
                  fore_sweep=2.0, hind_sweep=-8.0, wing_scale=1.10, chord_scale=1.12,
                  hinge_x=0.68, bow=0.68),
}

# North flight pitches nose-up toward the north camera so both cardinal flights show full wings
# and the tapered abdomen peeks at the top in South (#6/#0/#1) and bottom in North (#7/#8/#9).
_NORTH_FLY = {
    "fly_n_0": replace(_SOUTH_FLY["fly_0"], pitch=24.0, z_body=6.0),
    "fly_n_1": replace(_SOUTH_FLY["fly_1"], pitch=18.0, z_body=5.6),
    "fly_n_2": replace(_SOUTH_FLY["fly_2"], pitch=14.0, z_body=5.5),
}

# Profile flight banks toward the side camera so both wings stay symmetric about the diagonal
# body across spread -> half -> closed (#10-#12 West, #13-#15 East).
_WEST_FLY = {
    "fly_w_0": Pose(dihedral=8.0, hind_dihedral=2.0, z_body=8.0, pitch=46.0, roll=-54.0,
                    fore_sweep=6.0, hind_sweep=-12.0, wing_scale=0.98, chord_scale=1.22,
                    hinge_x=0.48),
    "fly_w_1": Pose(dihedral=50.0, hind_dihedral=42.0, z_body=7.8, pitch=46.0, roll=-62.0,
                    fore_sweep=4.0, hind_sweep=-10.0, wing_scale=1.02, chord_scale=1.14,
                    hinge_x=0.56, bow=0.18),
    "fly_w_2": Pose(dihedral=74.0, hind_dihedral=68.0, z_body=7.4, pitch=46.0, roll=-68.0,
                    fore_sweep=2.0, hind_sweep=-8.0, wing_scale=1.00, chord_scale=1.08,
                    hinge_x=0.62, bow=0.28),
}

POSES = {
    # Resting perched poses: visible opening/closing wings above exposed brown body & tucked
    # legs, tuned so idle bounding box, centre and radius stay within 1%.
    "idle_0": Pose(dihedral=36.0, hind_dihedral=30.0, z_body=6.45, pitch=10.0,
                   fore_sweep=2.0, hind_sweep=-8.0, wing_scale=0.86, chord_scale=1.16,
                   hind_trail=1.80, hinge_x=0.50, hinge_z=0.58, perched=True),
    "idle_1": Pose(dihedral=54.0, hind_dihedral=48.0, z_body=5.50, pitch=10.0,
                   fore_sweep=2.0, hind_sweep=-7.0, wing_scale=1.06, chord_scale=1.12,
                   hind_trail=1.80, hinge_x=0.58, hinge_z=0.60, bow=0.48, perched=True),
    **_SOUTH_FLY,
    **_NORTH_FLY,
    **_WEST_FLY,
    **{k.replace("_w_", "_e_"): replace(v, mirror=True) for k, v in _WEST_FLY.items()},
}

ANIMATIONS = {
    0: ("idle_0", "idle_1"),
    1: ("fly_0", "fly_1", "fly_2", "fly_1"),
}

# Anim 0: South reuses fly_1 (#0) and fly_2 (#1); North holds closed still (#1); W/E perch.
# Anim 1: spread -> half -> closed -> half in each direction, profile tilted along diagonals.
DIRECTIONS = {
    0: (
        ("fly_1", "fly_2"),
        ("fly_n_2", "fly_n_2"),
        ("idle_0", "idle_1"),
        ("idle_0", "idle_1"),
    ),
    1: (
        ("fly_0", "fly_1", "fly_2", "fly_1"),
        ("fly_n_0", "fly_n_1", "fly_n_2", "fly_n_1"),
        ("fly_w_0", "fly_w_1", "fly_w_2", "fly_w_1"),
        ("fly_e_0", "fly_e_1", "fly_e_2", "fly_e_1"),
    ),
}


def _to_body(x, y, z, pose):
    """Inverse-transform world grid points into butterfly-local coordinates."""
    lx, ly, lz = x, y, z - pose.z_body
    # Undo nose-up pitch (forward: y' = y*c + z*s, z' = -y*s + z*c lifts -Y toward +Z).
    if pose.pitch:
        cp, sp = cos(radians(pose.pitch)), sin(radians(pose.pitch))
        ly, lz = ly * cp - lz * sp, ly * sp + lz * cp
    # Undo bank roll around body axis Y.
    roll = -pose.roll if pose.mirror else pose.roll
    if roll:
        cr, sr = cos(radians(roll)), sin(radians(roll))
        lx, lz = lx * cr + lz * sr, -lx * sr + lz * cr
    return lx, ly, lz


def _wing_axes(dihedral_deg, sweep_deg, twist_deg):
    """Orthonormal right-wing frame (span u, chord v, dorsal normal w)."""
    d, s, tw = radians(dihedral_deg), radians(sweep_deg), radians(twist_deg)
    eu = np.array((cos(d) * cos(s), -cos(d) * sin(s), sin(d)), dtype=np.float32)
    v0 = np.array((sin(s), cos(s), 0.0), dtype=np.float32)
    w0 = np.cross(eu, v0)
    w0 /= np.linalg.norm(w0)
    v0 = np.cross(w0, eu)
    ct, st = cos(tw), sin(tw)
    ev = ct * v0 + st * w0
    ew = -st * v0 + ct * w0
    return eu, ev, ew


def _paint_wing_pair(col, lx, ly, lz, *, hinge, span, v_lead, v_trail, tip_v,
                     dihedral, sweep, twist, thick=0.46, bow=0.0):
    """Paint one bilaterally symmetric pair of wings with visible top, underside, rim & inner edge."""
    ax = np.abs(lx)
    ox = ax - hinge[0]
    oy = ly - hinge[1]
    oz = lz - hinge[2]
    eu, ev, ew = _wing_axes(dihedral, sweep, twist)
    u = ox * eu[0] + oy * eu[1] + oz * eu[2]
    v = ox * ev[0] + oy * ev[1] + oz * ev[2]
    w = ox * ew[0] + oy * ew[1] + oz * ew[2]

    t = np.clip(u / span, 0.0, 1.0)
    # Outward U-bow keeps steeply closed wings separated with an open central valley.
    w_adj = w + bow * np.sin(np.pi * np.clip(t * 0.9, 0.0, 1.0)) if bow else w

    # Broad rounded butterfly wing lobe tapering gently into the thorax hinge.
    swell = np.sqrt(np.clip(t * (1.18 - 0.68 * t * t), 0.0, 1.0))
    lead = -0.35 + (v_lead + 0.35) * swell + (tip_v - v_lead) * (t ** 3) * 0.30
    trail = 0.45 + (v_trail - 0.45) * np.sqrt(np.clip(t * (1.18 - 0.80 * t * t), 0.0, 1.0))
    half_c = np.maximum(0.35, 0.5 * (trail - lead))
    mid_c = 0.5 * (lead + trail)

    vc = (v - mid_c) / half_c
    in_span = (u >= -0.22) & (u <= span + 0.22)
    tip_t = np.clip((u - span * 0.64) / (span * 0.36), 0.0, 1.5)
    radial = np.where(u > span * 0.64, np.hypot(vc, tip_t), np.abs(vc))
    inside_2d = in_span & (radial <= 1.0)

    margin_c = (1.0 - np.abs(vc)) * half_c
    margin_tip = (1.0 - radial) * np.minimum(half_c, span * 0.36)
    edge_px = np.where(u > span * 0.64, np.minimum(margin_c, margin_tip), margin_c)

    hw = thick * (0.96 - 0.08 * t)
    mask = inside_2d & (np.abs(w_adj) <= hw)

    top = w_adj >= 0.0
    color = np.where(top, TOP_CORE, BOT_CORE)
    # Warm golden mid-band keeping the broad sunny yellow centre dominant like the ROM.
    mid_band = (edge_px < 0.72) | (t < 0.32)
    color = np.where(mid_band, np.where(top, TOP_MID, BOT_MID), color)
    # Crisp 1-voxel orange outer rim and wingtip.
    color = np.where((edge_px < 0.50) | (u > span * 0.84), EDGE_GOLD, color)
    color = np.where((edge_px < 0.30) | (u > span * 0.90), RIM_ORG, color)
    # Darker orange inner edge where the wing joins the thorax.
    color = np.where(t < 0.22, INNER_ORG, color)
    color = np.where(t < 0.11, INNER_DEEP, color)

    return np.where(mask, color, col)


def _paint_body(col, x, y, z, lx, ly, lz, pose):
    """Thin warm-brown head, thorax, tapered abdomen, and perched legs."""
    head = sd_ellipsoid(lx, ly, lz, 0.0, -1.75, 0.15, 0.54, 0.54, 0.52)
    thorax = sd_ellipsoid(lx, ly, lz, 0.0, -0.35, 0.05, 0.62, 1.05, 0.62)
    abdomen = sd_capsule(lx, ly, lz, 0.0, 0.35, 0.00, 0.0, 2.25, -0.22, 0.52, 0.32)
    body = smin(smin(head, thorax, 0.28), abdomen, 0.26)

    bcol = np.where(lz > 0.16, BODY_HI, np.where(lz < -0.18, BODY_SH, BODY_MID))
    bcol = np.where((np.abs(lx) > 0.30) & (lz <= 0.32), BODY_SH, bcol)
    col = np.where(body <= 0.0, bcol, col)

    if pose.perched:
        # Tucked brown legs under the thorax/abdomen anchored at feet_z (profile #2/#3).
        ax = np.abs(x)
        top_z = pose.z_body - 0.12
        fz = pose.feet_z + 0.28
        leg = smin(
            sd_capsule(ax, y, z, 0.30, -0.15, top_z, 0.36, 0.45, fz, 0.32, 0.28),
            sd_capsule(ax, y, z, 0.36, 0.35, fz, 0.36, 1.35, fz, 0.28, 0.28),
            0.16,
        )
        col = np.where((leg <= 0.0) & (body > 0.0), LEG_COL, col)

    return col


def _crop(col):
    """Remove isolated specks and crop XY symmetrically around the pivot; keep Z from 0."""
    col = clean_isolated(col)
    occ = col != 0
    if not occ.any():
        return col
    _, sy, sx = col.shape
    xs = np.flatnonzero(occ.any(axis=(0, 1)))
    ys = np.flatnonzero(occ.any(axis=(0, 2)))
    zs = np.flatnonzero(occ.any(axis=(1, 2)))
    kx = int(np.ceil(max(sx / 2.0 - xs[0], xs[-1] + 1 - sx / 2.0))) + 1
    ky = int(np.ceil(max(sy / 2.0 - ys[0], ys[-1] + 1 - sy / 2.0))) + 1
    x0 = max(0, sx // 2 - kx)
    y0 = max(0, sy // 2 - ky)
    col = col[: zs[-1] + 2, y0: y0 + 2 * min(ky, sy // 2), x0: x0 + 2 * min(kx, sx // 2)]
    assert max(col.shape) <= 255, f"grid too large: {col.shape}"
    return np.ascontiguousarray(col)


def build(char_name, pose_name):
    assert char_name == "butterfly"
    pose = POSES[pose_name]
    nz, ny, nx = GRID
    zs = (np.arange(nz, dtype=np.float32) + 0.5) * VOX
    ys = (np.arange(ny, dtype=np.float32) + 0.5 - ny / 2.0) * VOX
    xs = (np.arange(nx, dtype=np.float32) + 0.5 - nx / 2.0) * VOX
    z, y, x = np.meshgrid(zs, ys, xs, indexing="ij")
    lx, ly, lz = _to_body(x, y, z, pose)

    col = np.zeros(GRID, dtype=np.uint8)
    sc = pose.wing_scale
    cs = pose.chord_scale
    hx, hz = pose.hinge_x, pose.hinge_z
    # Hindwings first so forewings cleanly overlap them near the thorax.
    col = _paint_wing_pair(
        col, lx, ly, lz,
        hinge=(hx - 0.04, 0.55, hz - 0.12), span=3.10 * sc,
        v_lead=-0.85 * cs, v_trail=pose.hind_trail * cs, tip_v=0.70 * cs,
        dihedral=pose.hind_dihedral, sweep=pose.hind_sweep, twist=-3.0,
        thick=0.45, bow=pose.bow * 0.85,
    )
    col = _paint_wing_pair(
        col, lx, ly, lz,
        hinge=(hx, -0.35, hz), span=3.80 * sc,
        v_lead=-2.25 * cs, v_trail=1.35 * cs, tip_v=-0.85 * cs,
        dihedral=pose.dihedral, sweep=pose.fore_sweep, twist=5.0,
        thick=0.46, bow=pose.bow,
    )
    col = _paint_body(col, x, y, z, lx, ly, lz, pose)
    return _crop(col)
