#!/usr/bin/env python3
"""Pose library for Piccolo (cids 103-104) in GBA pixel units (+X left, -Y front, +Z up)."""


def _pose(**overrides):
    """Build a Piccolo pose dict with stoic Namekian warrior defaults."""
    p = {
        "torso_offset": (0.0, 0.0, 0.0),
        "torso_rot": (0.0, 0.0, 0.0),     # (pitch_fwd, yaw_cw, roll)
        "head_offset": (0.0, 0.0, 0.0),
        "head_rot": (0.0, 0.0, 0.0),
        # Arms: r_arm (-X = right), l_arm (+X = left) -> (shoulder, elbow, hand)
        "r_arm": ((-4.60, 0.0, 15.20), (-5.20, 0.10, 12.10), (-5.10, -0.35, 9.10)),
        "l_arm": ((4.60, 0.0, 15.20), (5.20, 0.10, 12.10), (5.10, -0.35, 9.10)),
        # Legs: (hip, knee, ankle, toe_vec)
        "r_leg": ((-2.10, 0.0, 9.20), (-2.45, -0.10, 5.75), (-2.75, 0.05, 2.35), (-0.30, -2.15, -0.90)),
        "l_leg": ((2.10, 0.0, 9.20), (2.45, -0.10, 5.75), (2.75, 0.05, 2.35), (0.30, -2.15, -0.90)),
        "expr": "fierce",          # fierce | blink | shout | hurt | ko | talk | closed | beam
        "hand_r": "fist",          # fist | open | stump
        "hand_l": "fist",          # fist | open
        "cape_billow": 0.0,        # 0..1.6 backward trail
        "cape_wave": 0.0,          # -1..1 vertical wave phase on hem/flight tail
        "cape_swirl": 0.0,         # -1..1 lateral whip/swirl in spin/punches/cape-off
        "cape_mode": "normal",     # normal | grasp | whip | envelope | wisp | flat_up | flat_mid | flat_rest
        "slash_arcs": (),          # list of (p0, p1, p2, r0, r1, r2, color_mode)
        "regen_fx": None,          # None | "burst" | "grow" | "drop" | "settle" | "dust"
        "beam_glow": False,        # warm rim highlight cast onto face/chest/right arm during beam fire
        "fly_mode": False,         # horizontal flight rig
        "ko_flat": False,          # face-down KO collapse rig
        "hover_z": 0.0,            # levitation offset (lotus meditation)
        "lotus_legs": False,       # cross-legged levitating meditation stance
        "force_bald": False,       # temporarily hide turban on cape-off/cape-on mid-frames
        "force_cape": False,       # temporarily show swirling cape on cape-on mid-frames
        "grid_pad": (44, 44, 70),
    }
    p.update(overrides)
    return p


def _mirror_lr(src):
    """Mirror an asymmetric combat pose cleanly across X while preserving semantics."""
    out = dict(src)
    tp, ty, tr = src["torso_rot"]
    hp, hy, hr = src["head_rot"]
    out["torso_rot"] = (tp, -ty, -tr)
    out["head_rot"] = (hp, -hy, -hr)
    to = src["torso_offset"]
    ho = src["head_offset"]
    out["torso_offset"] = (-to[0], to[1], to[2])
    out["head_offset"] = (-ho[0], ho[1], ho[2])
    out["r_arm"] = tuple((-x, y, z) for x, y, z in src["l_arm"])
    out["l_arm"] = tuple((-x, y, z) for x, y, z in src["r_arm"])
    out["r_leg"] = tuple((-x, y, z) for x, y, z in src["l_leg"])
    out["l_leg"] = tuple((-x, y, z) for x, y, z in src["r_leg"])
    out["hand_r"], out["hand_l"] = src["hand_l"], src["hand_r"]
    out["cape_swirl"] = -src["cape_swirl"]
    out["slash_arcs"] = tuple(
        ((-p0[0], p0[1], p0[2]), (-p1[0], p1[1], p1[2]), (-p2[0], p2[1], p2[2]), r0, r1, r2, cm)
        for p0, p1, p2, r0, r1, r2, cm in src["slash_arcs"]
    )
    return out


# =============================================================================
# Core Locomotion: Idle (rock-steady bounds), Walk, Run, Flight
# =============================================================================
_IDLE_0 = _pose()
_IDLE_1 = _pose(
    # Stoic Namekian composure: calm blink with tiny internal brow/chest settle
    # so orbit bounding box and center stay virtually identical (< 0.3% delta).
    head_rot=(1.0, 0.0, 0.0),
    expr="blink",
)

_WALK_0 = _pose(
    torso_offset=(0.0, -0.20, 0.35),
    torso_rot=(7.0, 11.0, 2.0),
    head_offset=(0.0, -0.10, 0.05),
    head_rot=(2.0, -5.0, -1.0),
    r_arm=((-4.55, -0.65, 15.30), (-5.10, -2.30, 12.60), (-4.55, -3.95, 11.00)),
    l_arm=((4.55, 0.60, 15.35), (5.20, 2.05, 12.65), (5.05, 3.30, 11.15)),
    r_leg=((-2.15, 0.35, 9.40), (-2.45, 1.85, 6.15), (-2.70, 3.65, 3.00), (-0.25, -1.75, -1.15)),
    l_leg=((2.15, -0.40, 9.45), (2.45, -2.30, 6.25), (2.70, -3.55, 2.35), (0.25, -2.15, -0.85)),
    cape_billow=0.55,
    cape_wave=0.35,
    grid_pad=(46, 52, 72),
)
_WALK_1 = _pose(
    torso_offset=(0.0, -0.10, 0.70),
    torso_rot=(4.0, 3.0, -1.0),
    head_offset=(0.0, -0.05, 0.10),
    head_rot=(1.0, -2.0, 1.0),
    r_arm=((-4.60, -0.20, 15.75), (-5.25, -0.70, 12.85), (-5.10, -1.45, 10.15)),
    l_arm=((4.60, 0.20, 15.75), (5.25, 0.65, 12.85), (5.10, 1.15, 10.15)),
    r_leg=((-2.15, 0.10, 9.75), (-2.45, -0.80, 6.70), (-2.70, 0.55, 3.55), (-0.25, -1.95, -1.05)),
    l_leg=((2.15, -0.10, 9.75), (2.45, -0.20, 6.10), (2.70, -0.15, 2.35), (0.25, -2.15, -0.90)),
    cape_billow=0.40,
    cape_wave=-0.20,
    grid_pad=(46, 50, 72),
)
_WALK_2 = _mirror_lr(_WALK_0)
_WALK_3 = _mirror_lr(_WALK_1)

_RUN_0 = _pose(
    torso_offset=(0.0, -0.85, 0.55),
    torso_rot=(22.0, 15.0, 3.0),
    head_offset=(0.0, -0.50, -0.35),
    head_rot=(9.0, -7.0, -1.5),
    r_arm=((-4.50, -1.55, 14.90), (-5.10, -3.55, 12.50), (-3.95, -5.65, 13.45)),
    l_arm=((4.50, 0.75, 15.10), (5.35, 3.25, 13.00), (5.05, 5.10, 12.85)),
    r_leg=((-2.15, 0.90, 9.35), (-2.45, 3.30, 6.75), (-2.65, 5.95, 5.20), (-0.20, -1.10, -1.75)),
    l_leg=((2.15, -0.80, 9.45), (2.45, -4.05, 7.15), (2.65, -4.65, 2.40), (0.20, -2.15, -0.75)),
    cape_billow=1.25,
    cape_wave=0.65,
    grid_pad=(48, 60, 72),
)
_RUN_1 = _pose(
    torso_offset=(0.0, -0.75, 0.95),
    torso_rot=(19.0, 4.0, -1.5),
    head_offset=(0.0, -0.45, -0.15),
    head_rot=(7.0, -2.0, 1.0),
    r_arm=((-4.55, -0.75, 15.30), (-5.25, -1.80, 12.90), (-4.60, -3.35, 13.25)),
    l_arm=((4.55, -0.10, 15.40), (5.35, 1.55, 13.05), (5.05, 2.95, 12.50)),
    r_leg=((-2.15, 0.25, 9.85), (-2.45, -1.45, 7.25), (-2.65, 0.85, 4.45), (-0.20, -1.65, -1.35)),
    l_leg=((2.15, 0.20, 9.75), (2.45, 0.65, 6.25), (2.65, 1.45, 2.35), (0.20, -2.05, -0.95)),
    cape_billow=1.05,
    cape_wave=-0.45,
    grid_pad=(48, 56, 74),
)
_RUN_2 = _mirror_lr(_RUN_0)
_RUN_3 = _mirror_lr(_RUN_1)


def _fly(bob, pitch, wave, leg_sep):
    """DBZ flight pose matching 2D cid 103/104 a12 & a20: elbows tucked at ribs, fists forward/down."""
    z0 = 11.4 + bob
    return _pose(
        torso_offset=(0.0, 0.45, bob),
        torso_rot=(78.0 + pitch, 0.0, 0.0),
        head_offset=(0.0, -0.10, 0.20),
        head_rot=(8.0 - pitch * 0.4, 0.0, 0.0),
        # Arms bent at elbows tucked along ribs, fists forward near cheeks/shoulders!
        r_arm=((-4.55, -1.60, z0 + 0.65), (-5.45, 0.65, z0 - 1.15), (-4.70, -2.05, z0 - 2.30)),
        l_arm=((4.55, -1.60, z0 + 0.65), (5.45, 0.65, z0 - 1.15), (4.70, -2.05, z0 - 2.30)),
        r_leg=((-2.00, 3.90, z0 - 0.15), (-2.25, 7.10, z0 - 0.30 + leg_sep),
               (-2.45, 10.45, z0 - 0.25 + leg_sep * 1.4), (-0.15, 1.75, -1.05)),
        l_leg=((2.00, 3.90, z0 - 0.15), (2.25, 7.10, z0 - 0.30 - leg_sep),
               (2.45, 10.45, z0 - 0.25 - leg_sep * 1.4), (0.15, 1.75, -1.05)),
        fly_mode=True,
        cape_billow=1.40,
        cape_wave=wave,
        grid_pad=(48, 66, 62),
    )


# =============================================================================
# Combat: Punch Right/Left, Kick, One-Handed Ki Blast & Special Beam Cannon
# =============================================================================
_PUNCH_R_0 = _pose(
    torso_offset=(0.0, 0.35, -0.50),
    torso_rot=(5.0, -24.0, 0.0),
    head_rot=(2.0, 14.0, 0.0),
    r_arm=((-4.20, 1.55, 14.60), (-5.90, 3.45, 13.50), (-5.10, 2.20, 14.20)),
    l_arm=((4.20, -1.45, 14.60), (4.85, -3.40, 13.60), (3.10, -4.85, 14.30)),
    r_leg=((-2.40, 1.35, 8.70), (-2.70, 2.05, 5.55), (-2.85, 2.40, 2.35), (-0.30, -2.00, -0.90)),
    l_leg=((2.40, -1.35, 8.70), (2.70, -2.35, 5.55), (2.85, -2.45, 2.35), (0.30, -2.10, -0.90)),
    cape_billow=0.50,
    cape_swirl=-0.35,
    grid_pad=(50, 54, 70),
)
_PUNCH_R_1 = _pose(
    torso_offset=(0.0, -0.80, -0.30),
    torso_rot=(16.0, 34.0, 3.0),
    head_offset=(0.0, -0.35, -0.15),
    head_rot=(3.0, -14.0, 0.0),
    r_arm=((-3.95, -2.10, 14.45), (-3.55, -6.20, 13.65), (-2.45, -10.30, 13.10)),
    l_arm=((4.25, 1.80, 14.65), (5.55, 3.55, 12.60), (4.45, 1.40, 12.10)),
    r_leg=((-2.40, -1.95, 8.95), (-2.75, -3.15, 5.65), (-2.85, -3.25, 2.35), (-0.30, -2.10, -0.90)),
    l_leg=((2.40, 1.80, 8.95), (2.80, 2.65, 5.65), (2.90, 3.25, 2.35), (0.30, -1.95, -0.90)),
    expr="shout",
    cape_billow=0.95,
    cape_swirl=0.55,
    slash_arcs=(((-6.8, -5.2, 11.2), (-4.4, -11.5, 13.0), (1.9, -10.9, 14.4), 0.42, 0.88, 0.40, "white"),),
    grid_pad=(52, 64, 70),
)
_PUNCH_R_2 = _pose(
    torso_offset=(0.0, -0.90, -0.40),
    torso_rot=(18.0, 42.0, 4.0),
    head_offset=(0.0, -0.40, -0.20),
    head_rot=(4.0, -18.0, 0.0),
    r_arm=((-3.75, -2.30, 14.35), (-1.65, -6.30, 13.55), (1.85, -9.20, 13.45)),
    l_arm=((4.35, 2.00, 14.55), (5.80, 3.75, 12.60), (4.95, 1.85, 12.15)),
    r_leg=((-2.40, -2.05, 8.90), (-2.75, -3.25, 5.60), (-2.85, -3.35, 2.35), (-0.30, -2.10, -0.90)),
    l_leg=((2.40, 1.90, 8.90), (2.80, 2.75, 5.60), (2.90, 3.35, 2.35), (0.30, -1.95, -0.90)),
    expr="shout",
    cape_billow=1.05,
    cape_swirl=0.75,
    slash_arcs=(((-5.5, -9.6, 12.0), (0.9, -11.8, 13.4), (6.0, -7.8, 14.4), 0.40, 0.78, 0.38, "white"),),
    grid_pad=(54, 64, 70),
)
_PUNCH_R_3 = _pose(
    torso_offset=(0.0, -0.25, -0.35),
    torso_rot=(7.0, 12.0, 0.0),
    head_rot=(2.0, -6.0, 0.0),
    r_arm=((-4.45, -0.60, 14.70), (-5.05, -2.35, 12.80), (-3.35, -4.35, 13.65)),
    l_arm=((4.45, 0.40, 14.70), (5.15, -0.90, 12.85), (3.70, -3.25, 13.75)),
    r_leg=((-2.40, -0.90, 8.90), (-2.70, -1.55, 5.60), (-2.85, -1.60, 2.35), (-0.30, -2.10, -0.90)),
    l_leg=((2.40, 0.90, 8.90), (2.70, 1.40, 5.60), (2.85, 1.60, 2.35), (0.30, -2.00, -0.90)),
    cape_billow=0.40,
    cape_swirl=0.20,
    grid_pad=(48, 52, 70),
)

_KICK_0 = _pose(
    torso_offset=(0.0, 0.40, 0.15),
    torso_rot=(-8.0, -14.0, 3.0),
    head_rot=(-3.0, 8.0, 0.0),
    r_arm=((-4.50, 0.30, 15.20), (-5.65, -0.75, 13.60), (-4.25, -2.65, 14.55)),
    l_arm=((4.50, 0.20, 15.20), (5.75, -0.65, 13.70), (4.55, -2.55, 14.65)),
    r_leg=((-2.00, -0.45, 9.80), (-2.25, -3.70, 9.75), (-2.30, -1.90, 6.50), (-0.15, -1.85, -0.75)),
    l_leg=((2.00, 0.35, 9.25), (2.15, 0.30, 5.75), (2.35, 0.40, 2.35), (0.25, -2.15, -0.90)),
    cape_billow=0.55,
    grid_pad=(48, 52, 70),
)
_KICK_1 = _pose(
    torso_offset=(0.0, 0.85, 0.30),
    torso_rot=(-20.0, 24.0, -7.0),
    head_offset=(0.0, 0.35, -0.15),
    head_rot=(-7.0, -10.0, 3.0),
    r_arm=((-4.45, 0.80, 15.15), (-6.15, 2.35, 14.00), (-6.75, 1.25, 12.95)),
    l_arm=((4.45, -0.35, 15.15), (5.75, -1.80, 14.30), (4.65, -3.65, 15.15)),
    r_leg=((-1.95, -0.75, 9.85), (-1.75, -4.45, 10.65), (-1.35, -8.35, 11.45), (-0.10, -1.85, 0.85)),
    l_leg=((2.00, 0.70, 9.20), (2.15, 0.60, 5.75), (2.35, 0.70, 2.35), (0.25, -2.15, -0.90)),
    expr="shout",
    cape_billow=1.55,
    cape_wave=0.55,
    cape_swirl=0.55,
    slash_arcs=(((-6.0, -5.0, 8.2), (-3.1, -10.4, 11.4), (2.6, -9.8, 12.8), 0.42, 0.90, 0.40, "white"),),
    grid_pad=(52, 64, 72),
)
_KICK_2 = _pose(
    torso_offset=(0.0, 0.80, 0.20),
    torso_rot=(-16.0, 40.0, -9.0),
    head_offset=(0.0, 0.30, -0.10),
    head_rot=(-5.0, -16.0, 4.0),
    r_arm=((-4.45, 1.20, 15.05), (-6.35, 2.95, 13.85), (-6.95, 1.95, 12.85)),
    l_arm=((4.45, -0.60, 15.05), (5.85, -2.10, 14.05), (5.05, -3.55, 14.75)),
    r_leg=((-1.80, -0.85, 9.75), (0.35, -4.55, 10.25), (2.95, -7.55, 10.75), (0.85, -1.45, 0.65)),
    l_leg=((2.00, 0.70, 9.20), (2.15, 0.60, 5.75), (2.35, 0.70, 2.35), (0.25, -2.15, -0.90)),
    expr="shout",
    cape_billow=1.60,
    cape_wave=0.45,
    cape_swirl=0.80,
    slash_arcs=(((-4.8, -8.9, 10.0), (1.9, -10.8, 11.0), (7.0, -6.5, 11.2), 0.40, 0.84, 0.38, "white"),),
    grid_pad=(54, 62, 72),
)
_KICK_3 = _pose(
    torso_offset=(0.0, -0.15, -0.70),
    torso_rot=(10.0, 8.0, 0.0),
    head_rot=(3.0, -4.0, 0.0),
    r_arm=((-4.55, -0.35, 14.40), (-5.65, -1.65, 12.60), (-4.45, -3.35, 13.25)),
    l_arm=((4.55, 0.35, 14.40), (5.65, 1.40, 12.70), (4.80, 0.15, 12.95)),
    r_leg=((-2.50, -1.15, 8.50), (-2.85, -2.05, 5.45), (-2.95, -1.95, 2.35), (-0.30, -2.10, -0.90)),
    l_leg=((2.50, 1.05, 8.50), (2.85, 1.55, 5.45), (2.95, 1.75, 2.35), (0.30, -2.00, -0.90)),
    cape_billow=0.45,
    grid_pad=(48, 52, 70),
)

# One-handed Piccolo Ki Blast / Demon Wave & Special Beam Cannon (a5 & a18!)
_KI_BLAST_0 = _pose(
    torso_offset=(0.0, 0.35, -0.50),
    torso_rot=(4.0, -22.0, 0.0),
    head_rot=(2.0, 14.0, 0.0),
    r_arm=((-4.35, 1.35, 14.65), (-6.15, 3.35, 14.10), (-5.45, 2.15, 15.65)),
    l_arm=((4.35, -1.15, 14.65), (4.85, -3.15, 13.00), (2.45, -4.15, 13.15)),
    r_leg=((-2.50, 1.25, 8.70), (-2.85, 1.85, 5.55), (-2.95, 2.10, 2.35), (-0.35, -2.05, -0.90)),
    l_leg=((2.50, -1.25, 8.70), (2.85, -2.15, 5.55), (2.95, -2.25, 2.35), (0.35, -2.10, -0.90)),
    hand_r="open",
    cape_billow=0.50,
    cape_swirl=-0.30,
    grid_pad=(50, 54, 70),
)
_KI_BLAST_1 = _pose(
    torso_offset=(0.0, -0.65, -0.45),
    torso_rot=(14.0, 18.0, 0.0),
    head_offset=(0.0, -0.25, -0.15),
    head_rot=(4.0, -10.0, 0.0),
    # Right arm thrust straight forward with open palm firing!
    r_arm=((-4.25, -1.45, 14.55), (-3.75, -5.25, 14.15), (-2.85, -9.05, 14.25)),
    l_arm=((4.45, 1.25, 14.65), (5.55, 2.35, 12.60), (4.45, 0.25, 12.00)),
    r_leg=((-2.55, -1.65, 8.75), (-2.85, -2.55, 5.55), (-2.95, -2.65, 2.35), (-0.35, -2.10, -0.90)),
    l_leg=((2.55, 1.65, 8.75), (2.85, 2.40, 5.55), (2.95, 2.65, 2.35), (0.35, -2.00, -0.90)),
    expr="shout",
    hand_r="open",
    cape_billow=1.00,
    cape_swirl=0.25,
    grid_pad=(50, 62, 70),
)
_KI_BLAST_2 = _pose(
    torso_offset=(0.0, -0.55, -0.40),
    torso_rot=(12.0, 14.0, 0.0),
    head_offset=(0.0, -0.20, -0.10),
    head_rot=(3.0, -8.0, 0.0),
    # Locked sustained beam-fire hold with warm beam rim glow on face, chest & hand!
    r_arm=((-4.25, -1.35, 14.60), (-3.85, -5.05, 14.35), (-2.95, -8.75, 14.55)),
    l_arm=((4.45, 1.05, 14.65), (5.45, 2.05, 12.70), (4.35, -0.10, 12.15)),
    r_leg=((-2.55, -1.55, 8.80), (-2.85, -2.40, 5.55), (-2.95, -2.45, 2.35), (-0.35, -2.10, -0.90)),
    l_leg=((2.55, 1.55, 8.80), (2.85, 2.25, 5.55), (2.95, 2.45, 2.35), (0.35, -2.00, -0.90)),
    expr="beam",
    hand_r="open",
    beam_glow=True,
    cape_billow=0.90,
    cape_swirl=0.15,
    grid_pad=(50, 62, 70),
)
_SOLAR_FLARE = _pose(
    # Special Beam Cannon charge / wind-up (a18 f0): right arm cocked high/back
    # drawing intense energy, left guard braced across chest!
    torso_offset=(0.0, 0.40, -0.45),
    torso_rot=(-6.0, -26.0, 0.0),
    head_rot=(-2.0, 16.0, 0.0),
    r_arm=((-4.30, 1.45, 14.80), (-6.30, 3.25, 15.65), (-5.20, 1.85, 18.25)),
    l_arm=((4.35, -1.15, 14.70), (4.85, -3.15, 13.40), (2.55, -4.45, 13.85)),
    r_leg=((-2.55, 1.15, 8.75), (-2.90, 1.75, 5.55), (-3.00, 1.95, 2.35), (-0.35, -2.05, -0.90)),
    l_leg=((2.55, -1.15, 8.75), (2.90, -2.05, 5.55), (3.00, -2.15, 2.35), (0.35, -2.10, -0.90)),
    expr="shout",
    hand_r="open",
    cape_billow=0.65,
    cape_swirl=-0.40,
    grid_pad=(50, 56, 72),
)


# =============================================================================
# 360-Degree Spinning Tornado Lariat (a16: jump_kick_0/1 & dedicated spin_0..5)
# =============================================================================
def _spin_pose(yaw_deg, cape_swirl, arc_phase, expr="shout"):
    """Spinning tornado lariat with arms flung wide out horizontally & circular speed arcs."""
    import math

    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def rot_xy(x, y, z):
        # Match _inv_transform's yaw sign so world-space arms align cleanly with rotated shoulders!
        return (x * ca + y * sa, -x * sa + y * ca, z)

    # Twin bold circular whirlwind trails wrapping around the spinning body
    a0 = math.radians(arc_phase)
    arcs = []
    for k in (0, 1):
        base_a = a0 + k * math.pi
        z_mid = 15.2 if k == 0 else 8.8
        r_arc = 10.4
        p0 = (r_arc * math.cos(base_a - 0.95), r_arc * math.sin(base_a - 0.95), z_mid - 1.4)
        p1 = (r_arc * math.cos(base_a), r_arc * math.sin(base_a), z_mid + 0.6)
        p2 = (r_arc * math.cos(base_a + 0.95), r_arc * math.sin(base_a + 0.95), z_mid + 2.0)
        arcs.append((p0, p1, p2, 0.45, 0.88, 0.42, "white"))

    return _pose(
        torso_offset=(0.0, 0.0, 0.45),
        torso_rot=(8.0, yaw_deg, 0.0),
        head_rot=(4.0, yaw_deg * 0.85, 0.0),
        r_arm=(rot_xy(-4.5, 0.0, 15.4), rot_xy(-7.8, -0.4, 15.2), rot_xy(-10.6, -0.8, 15.0)),
        l_arm=(rot_xy(4.5, 0.0, 15.4), rot_xy(7.8, 0.4, 15.2), rot_xy(10.6, 0.8, 15.0)),
        r_leg=(rot_xy(-2.1, 0.0, 9.6), rot_xy(-2.7, -1.2, 6.2), rot_xy(-3.0, -1.4, 2.35),
               (-0.30 * ca, -2.0 * ca - 0.3 * sa, -0.90)),
        l_leg=(rot_xy(2.1, 0.0, 9.6), rot_xy(2.7, 1.2, 6.6), rot_xy(3.0, 1.8, 3.45),
               (0.30 * ca, -1.6 * ca + 0.3 * sa, -1.00)),
        expr=expr,
        cape_billow=1.15,
        cape_swirl=cape_swirl,
        slash_arcs=tuple(arcs),
        grid_pad=(58, 58, 72),
    )


_SPIN_0 = _PUNCH_R_0
_SPIN_1 = _spin_pose(35.0, 1.05, 15.0)
_SPIN_2 = _spin_pose(140.0, 1.15, 105.0)
_SPIN_3 = _spin_pose(220.0, 1.05, 195.0)
_SPIN_4 = _spin_pose(325.0, 0.90, 285.0)
_SPIN_5 = _pose(
    torso_offset=(0.0, -0.25, -0.35),
    torso_rot=(10.0, 32.0, 0.0),
    head_rot=(3.0, -12.0, 0.0),
    r_arm=((-4.20, -1.45, 14.70), (-6.25, -3.55, 13.70), (-7.85, -5.25, 13.45)),
    l_arm=((4.25, 1.35, 14.70), (6.15, 2.95, 13.60), (7.25, 4.15, 13.25)),
    r_leg=((-2.45, -1.45, 8.85), (-2.80, -2.25, 5.55), (-2.95, -2.35, 2.35), (-0.30, -2.10, -0.90)),
    l_leg=((2.45, 1.45, 8.85), (2.80, 2.15, 5.55), (2.95, 2.35, 2.35), (0.30, -2.00, -0.90)),
    expr="fierce",
    cape_billow=0.75,
    cape_swirl=0.55,
    slash_arcs=(((-8.8, -3.2, 12.2), (-6.8, -8.5, 13.2), (-1.8, -9.2, 13.6), 0.38, 0.68, 0.36, "white"),),
    grid_pad=(54, 58, 70),
)


# =============================================================================
# Exert / Strain (a4), Hurt / Guard Recoil (a2), KO Collapse (a3)
# =============================================================================
_EXERT_0 = _pose(
    torso_offset=(0.0, 0.0, -0.35),
    torso_rot=(4.0, 0.0, 0.0),
    head_rot=(2.0, 0.0, 0.0),
    r_arm=((-4.60, -0.20, 14.85), (-5.20, -0.60, 11.95), (-4.40, -1.85, 10.65)),
    l_arm=((4.60, -0.20, 14.85), (5.20, -0.60, 11.95), (4.40, -1.85, 10.65)),
    r_leg=((-2.30, 0.0, 8.85), (-2.65, -0.40, 5.60), (-2.85, -0.10, 2.35), (-0.35, -2.10, -0.90)),
    l_leg=((2.30, 0.0, 8.85), (2.65, -0.40, 5.60), (2.85, -0.10, 2.35), (0.35, -2.10, -0.90)),
    cape_billow=0.12,
)
_EXERT_1 = _pose(
    # Fists clenched tight in front of chest straining! (matches a4 f1)
    torso_offset=(0.0, -0.10, -0.65),
    torso_rot=(8.0, 0.0, 0.0),
    head_rot=(4.0, 0.0, 0.0),
    r_arm=((-4.55, -0.40, 14.55), (-5.45, -1.65, 12.10), (-2.45, -3.95, 13.25)),
    l_arm=((4.55, -0.40, 14.55), (5.45, -1.65, 12.10), (2.45, -3.95, 13.25)),
    r_leg=((-2.45, 0.0, 8.55), (-2.85, -0.65, 5.45), (-2.95, -0.15, 2.35), (-0.35, -2.10, -0.90)),
    l_leg=((2.45, 0.0, 8.55), (2.85, -0.65, 5.45), (2.95, -0.15, 2.35), (0.35, -2.10, -0.90)),
    expr="shout",
    cape_billow=0.30,
    grid_pad=(46, 46, 70),
)
_EXERT_2 = _pose(
    torso_offset=(0.0, -0.15, -0.45),
    torso_rot=(6.0, 0.0, 0.0),
    head_rot=(2.0, 0.0, 0.0),
    r_arm=((-4.55, -0.35, 14.75), (-5.35, -1.45, 12.25), (-2.95, -3.55, 12.65)),
    l_arm=((4.55, -0.35, 14.75), (5.35, -1.45, 12.25), (2.95, -3.55, 12.65)),
    r_leg=((-2.40, 0.0, 8.75), (-2.75, -0.50, 5.55), (-2.90, -0.10, 2.35), (-0.35, -2.10, -0.90)),
    l_leg=((2.40, 0.0, 8.75), (2.75, -0.50, 5.55), (2.90, -0.10, 2.35), (0.35, -2.10, -0.90)),
    expr="fierce",
    cape_billow=0.22,
    grid_pad=(46, 46, 70),
)
_EXERT_3 = _pose(
    torso_offset=(0.0, 0.05, 0.15),
    torso_rot=(-3.0, 0.0, 0.0),
    head_rot=(-3.0, 0.0, 0.0),
    r_arm=((-4.60, -0.10, 15.35), (-5.30, -0.50, 12.35), (-4.70, -1.25, 9.75)),
    l_arm=((4.60, -0.10, 15.35), (5.30, -0.50, 12.35), (4.70, -1.25, 9.75)),
    cape_billow=0.15,
)

# Hurt / Recoil (a2: crossed-arm defensive guard recoil!)
_HURT_0 = _pose(
    torso_offset=(0.0, 0.90, -0.25),
    torso_rot=(-14.0, -8.0, 5.0),
    head_offset=(0.0, 0.45, -0.20),
    head_rot=(-10.0, 4.0, 6.0),
    r_arm=((-4.50, 0.45, 14.95), (-5.05, -1.75, 13.05), (-1.45, -4.35, 14.55)),
    l_arm=((4.50, 0.55, 14.95), (5.05, -1.65, 12.85), (1.65, -4.15, 14.15)),
    r_leg=((-2.35, 0.45, 8.95), (-2.70, -1.05, 5.75), (-2.85, -1.15, 2.35), (-0.30, -2.05, -0.90)),
    l_leg=((2.35, 0.85, 8.95), (2.65, 1.35, 5.65), (2.85, 1.65, 2.35), (0.30, -2.05, -0.90)),
    expr="hurt",
    cape_billow=0.75,
    grid_pad=(48, 52, 70),
)
_HURT_1 = _pose(
    torso_offset=(0.0, 1.15, -0.55),
    torso_rot=(-18.0, 8.0, -5.0),
    head_offset=(0.0, 0.55, -0.35),
    head_rot=(-12.0, -6.0, -6.0),
    r_arm=((-4.50, 0.65, 14.65), (-5.15, -1.55, 12.85), (-1.35, -4.45, 14.85)),
    l_arm=((4.50, 0.65, 14.65), (5.15, -1.55, 12.65), (1.55, -4.25, 14.45)),
    r_leg=((-2.45, 0.55, 8.65), (-2.80, -1.25, 5.55), (-2.90, -1.45, 2.35), (-0.30, -2.05, -0.90)),
    l_leg=((2.45, 1.05, 8.65), (2.75, 1.65, 5.55), (2.90, 2.05, 2.35), (0.30, -2.05, -0.90)),
    expr="hurt",
    cape_billow=1.15,
    cape_wave=0.50,
    grid_pad=(48, 56, 70),
)
_HURT_2 = _pose(
    torso_offset=(0.0, 0.70, -0.60),
    torso_rot=(-8.0, -5.0, 3.0),
    head_offset=(0.0, 0.25, -0.30),
    head_rot=(-4.0, 4.0, 3.0),
    r_arm=((-4.50, 0.25, 14.60), (-5.10, -1.85, 12.65), (-1.65, -4.35, 14.05)),
    l_arm=((4.50, 0.35, 14.60), (5.10, -1.75, 12.45), (1.85, -4.15, 13.75)),
    r_leg=((-2.45, 0.35, 8.60), (-2.80, -1.15, 5.55), (-2.90, -1.05, 2.35), (-0.30, -2.05, -0.90)),
    l_leg=((2.45, 0.75, 8.60), (2.75, 1.15, 5.55), (2.90, 1.45, 2.35), (0.30, -2.05, -0.90)),
    expr="hurt",
    cape_billow=0.90,
    cape_wave=-0.30,
    grid_pad=(48, 54, 70),
)
_HURT_3 = _pose(
    torso_offset=(0.0, 0.30, -0.40),
    torso_rot=(4.0, 3.0, -2.0),
    head_rot=(4.0, -2.0, -2.0),
    r_arm=((-4.55, -0.15, 14.80), (-5.15, -1.75, 12.55), (-2.25, -4.05, 13.35)),
    l_arm=((4.55, -0.05, 14.80), (5.15, -1.65, 12.45), (2.35, -3.95, 13.15)),
    r_leg=((-2.40, 0.15, 8.80), (-2.75, -0.85, 5.60), (-2.85, -0.65, 2.35), (-0.30, -2.10, -0.90)),
    l_leg=((2.40, 0.45, 8.80), (2.75, 0.65, 5.60), (2.85, 0.85, 2.35), (0.30, -2.05, -0.90)),
    expr="hurt",
    cape_billow=0.35,
    grid_pad=(46, 50, 70),
)

# KO Collapse (a3: hunched stagger -> face-down impact w/ boots kicked up -> settle -> flat rest!)
_KO_STAGGER = _pose(
    torso_offset=(0.0, -0.55, -1.25),
    torso_rot=(26.0, 0.0, 0.0),
    head_offset=(0.0, -0.65, -0.95),
    head_rot=(22.0, 0.0, 0.0),
    r_arm=((-4.45, -1.05, 13.95), (-4.85, -2.45, 10.75), (-4.55, -3.45, 7.65)),
    l_arm=((4.45, -1.05, 13.95), (4.85, -2.45, 10.75), (4.55, -3.45, 7.65)),
    r_leg=((-2.35, 0.35, 7.95), (-2.70, -1.55, 5.25), (-2.80, -0.85, 2.35), (-0.30, -2.10, -0.90)),
    l_leg=((2.35, 0.75, 7.95), (2.70, 0.85, 5.25), (2.80, 1.35, 2.35), (0.30, -2.00, -0.90)),
    expr="hurt",
    cape_billow=0.55,
    grid_pad=(48, 52, 68),
)
_KO_IMPACT = _pose(
    # Face-down impact on ground, boots kicked up in the air behind, cape flared up!
    torso_offset=(0.0, 0.40, 0.20),
    torso_rot=(82.0, 0.0, 0.0),
    head_offset=(0.0, -0.40, 0.0),
    head_rot=(68.0, 18.0, 26.0),
    r_arm=((-4.35, -2.20, 2.75), (-5.55, -0.45, 2.05), (-5.15, 2.45, 1.75)),
    l_arm=((4.35, -2.20, 2.75), (5.55, -0.45, 2.05), (5.15, 2.45, 1.75)),
    r_leg=((-2.05, 3.85, 3.25), (-2.35, 7.05, 4.95), (-2.55, 9.75, 8.25), (-0.20, 1.45, 1.45)),
    l_leg=((2.05, 3.85, 3.25), (2.35, 7.05, 4.65), (2.55, 9.85, 7.75), (0.20, 1.45, 1.35)),
    expr="ko",
    ko_flat=True,
    cape_mode="flat_up",
    grid_pad=(50, 68, 44),
)
_KO_SETTLE = _pose(
    torso_offset=(0.0, 0.45, 0.10),
    torso_rot=(86.0, 0.0, 0.0),
    head_offset=(0.0, -0.35, 0.0),
    head_rot=(74.0, 22.0, 32.0),
    r_arm=((-4.35, -2.20, 2.45), (-5.65, -0.35, 1.85), (-5.25, 2.65, 1.55)),
    l_arm=((4.35, -2.20, 2.45), (5.65, -0.35, 1.85), (5.25, 2.65, 1.55)),
    r_leg=((-2.05, 3.95, 2.65), (-2.35, 7.25, 2.95), (-2.55, 10.55, 3.45), (-0.20, 1.65, 0.45)),
    l_leg=((2.05, 3.95, 2.65), (2.35, 7.25, 2.75), (2.55, 10.55, 3.15), (0.20, 1.65, 0.35)),
    expr="ko",
    ko_flat=True,
    cape_mode="flat_mid",
    grid_pad=(50, 68, 40),
)
_KO_FLAT = _pose(
    torso_offset=(0.0, 0.45, 0.0),
    torso_rot=(88.0, 0.0, 0.0),
    head_offset=(0.0, -0.30, 0.0),
    head_rot=(78.0, 26.0, 38.0),
    r_arm=((-4.35, -2.20, 2.25), (-5.75, -0.30, 1.65), (-5.35, 2.75, 1.45)),
    l_arm=((4.35, -2.20, 2.25), (5.75, -0.30, 1.65), (5.35, 2.75, 1.45)),
    r_leg=((-2.05, 4.00, 2.45), (-2.35, 7.35, 2.15), (-2.55, 10.75, 1.95), (-0.20, 1.75, -0.85)),
    l_leg=((2.05, 4.00, 2.45), (2.35, 7.35, 2.15), (2.55, 10.75, 1.95), (0.20, 1.75, -0.85)),
    expr="ko",
    ko_flat=True,
    cape_mode="flat_rest",
    grid_pad=(50, 68, 36),
)


# =============================================================================
# Cape Throw-Off (a9) & Re-Equip (a21)
# =============================================================================
_TRANSFORM_0 = _pose(
    # Reaching right arm across chest to grasp weighted cape clasp (a9 f0)
    torso_offset=(0.0, 0.0, -0.15),
    torso_rot=(4.0, 10.0, 0.0),
    head_rot=(2.0, -6.0, 0.0),
    r_arm=((-4.50, -0.45, 15.10), (-3.55, -2.65, 14.35), (1.15, -3.95, 15.65)),
    l_arm=((4.55, 0.15, 15.10), (5.30, 0.35, 12.25), (5.10, -0.25, 9.35)),
    cape_mode="grasp",
    cape_billow=0.20,
    grid_pad=(48, 48, 70),
)
_TRANSFORM_1 = _pose(
    # Whipping weighted cape off sideways to his right (a9 f1)
    torso_offset=(0.0, 0.10, -0.20),
    torso_rot=(4.0, -18.0, 4.0),
    head_rot=(4.0, -10.0, 6.0),
    r_arm=((-4.45, -0.35, 15.00), (-5.85, -1.65, 13.45), (-7.25, -2.65, 12.65)),
    l_arm=((4.45, 0.25, 15.00), (5.15, -1.25, 13.15), (3.65, -2.85, 13.05)),
    expr="fierce",
    cape_mode="whip",
    cape_billow=1.15,
    cape_swirl=-1.55,
    grid_pad=(58, 56, 72),
)
_TRANSFORM_2 = _pose(
    # Giant billowing white cape sweeping dramatically across torso (a9 f2 & a21 f1)
    torso_offset=(0.0, 0.0, -0.15),
    torso_rot=(6.0, -10.0, 0.0),
    head_rot=(2.0, 8.0, 0.0),
    r_arm=((-4.45, -0.35, 15.05), (-5.95, -1.45, 13.65), (-6.85, -2.45, 13.25)),
    l_arm=((4.45, -0.25, 15.05), (5.65, -1.45, 13.45), (4.65, -2.85, 13.25)),
    expr="fierce",
    cape_mode="envelope",
    force_bald=True,
    cape_billow=1.10,
    cape_swirl=-0.65,
    grid_pad=(56, 56, 72),
)
_TRANSFORM_3 = _pose(
    # Battle-ready post-throw stance (nocape w/ trailing cape wisp on left; cape snapped open)
    torso_offset=(0.0, 0.0, -0.20),
    torso_rot=(-4.0, 0.0, 0.0),
    head_rot=(-2.0, 0.0, 0.0),
    r_arm=((-4.60, -0.15, 15.10), (-5.95, -0.55, 12.85), (-5.75, -1.45, 10.65)),
    l_arm=((4.60, -0.15, 15.10), (5.95, -0.55, 12.85), (5.75, -1.45, 10.65)),
    r_leg=((-2.45, 0.0, 8.95), (-2.85, -0.30, 5.65), (-3.05, 0.0, 2.35), (-0.35, -2.10, -0.90)),
    l_leg=((2.45, 0.0, 8.95), (2.85, -0.30, 5.65), (3.05, 0.0, 2.35), (0.35, -2.10, -0.90)),
    expr="fierce",
    cape_mode="wisp",
    cape_billow=0.70,
    grid_pad=(52, 50, 70),
)

_CAPE_ON_0 = _pose(
    torso_offset=(0.0, 0.0, -0.15),
    torso_rot=(4.0, 14.0, 0.0),
    head_rot=(2.0, -8.0, 0.0),
    r_arm=((-4.45, -0.25, 15.05), (-5.55, -1.25, 13.45), (-4.55, -2.65, 13.25)),
    l_arm=((4.45, -0.35, 15.05), (5.95, -1.45, 13.65), (6.85, -2.45, 13.25)),
    cape_mode="envelope",
    force_bald=True,
    force_cape=True,
    cape_swirl=0.70,
    grid_pad=(56, 56, 72),
)
_CAPE_ON_1 = _pose(
    torso_offset=(0.0, 0.0, -0.10),
    torso_rot=(2.0, 6.0, 0.0),
    head_rot=(0.0, -4.0, 0.0),
    r_arm=((-4.55, -0.15, 15.10), (-5.45, -0.65, 12.65), (-5.15, -1.35, 10.45)),
    l_arm=((4.55, -0.15, 15.10), (5.45, -0.65, 12.65), (5.15, -1.35, 10.45)),
    cape_mode="whip",
    force_bald=True,
    force_cape=True,
    cape_swirl=0.55,
    grid_pad=(54, 54, 72),
)
_CAPE_ON_2 = _pose(
    torso_offset=(0.0, 0.0, 0.0),
    torso_rot=(-2.0, 0.0, 0.0),
    r_arm=((-4.60, -0.10, 15.20), (-5.65, -0.35, 12.55), (-5.55, -0.95, 10.05)),
    l_arm=((4.60, -0.10, 15.20), (5.85, -0.45, 13.05), (6.55, -0.85, 11.45)),
    cape_billow=0.65,
    cape_swirl=0.35,
    grid_pad=(52, 52, 70),
)


# =============================================================================
# Namekian Arm Regeneration (a19: ki_charge & dedicated regen_0..5)
# =============================================================================
_REGEN_0 = _pose(
    # Right forearm missing (stump at upper arm), tense focused stance (a19 f0)
    r_arm=((-4.60, 0.0, 15.20), (-5.20, 0.0, 13.45), (-5.30, 0.0, 13.05)),
    hand_r="stump",
    expr="fierce",
)
_REGEN_1 = _pose(
    # Shouting intensely! Vivid green Namekian bio-sparks erupting from right stump (a19 f1)
    torso_offset=(0.0, 0.0, -0.30),
    torso_rot=(-4.0, 0.0, 0.0),
    head_rot=(-6.0, 0.0, 0.0),
    r_arm=((-4.60, 0.0, 14.90), (-5.65, -0.15, 13.65), (-6.15, -0.25, 13.45)),
    l_arm=((4.60, 0.0, 14.90), (5.35, -0.15, 12.05), (5.20, -0.55, 9.25)),
    hand_r="stump",
    expr="shout",
    regen_fx="burst",
    cape_billow=0.25,
    grid_pad=(52, 46, 70),
)
_REGEN_2 = _pose(
    # Right arm regrowing straight out to the side with bio-energy tendrils (a19 f2)
    torso_offset=(0.0, 0.0, -0.20),
    torso_rot=(-3.0, 0.0, 0.0),
    head_rot=(-4.0, 0.0, 0.0),
    r_arm=((-4.60, 0.0, 15.00), (-7.20, -0.25, 14.45), (-9.45, -0.45, 14.15)),
    l_arm=((4.60, 0.0, 15.00), (5.30, -0.10, 12.05), (5.15, -0.45, 9.20)),
    hand_r="open",
    expr="shout",
    regen_fx="grow",
    cape_billow=0.35,
    grid_pad=(56, 46, 70),
)
_REGEN_3 = _pose(
    # Full right arm regrown outstretched, green droplets cascading downward (a19 f3)
    torso_offset=(0.0, 0.0, -0.10),
    r_arm=((-4.60, 0.0, 15.10), (-7.35, -0.20, 14.25), (-9.65, -0.35, 13.65)),
    l_arm=((4.60, 0.0, 15.10), (5.25, -0.05, 12.10), (5.10, -0.40, 9.15)),
    hand_r="open",
    expr="fierce",
    regen_fx="drop",
    cape_billow=0.20,
    grid_pad=(56, 46, 70),
)
_REGEN_4 = _pose(
    # Arm back at side, final droplets fading (a19 f4)
    r_arm=((-4.60, 0.0, 15.20), (-5.55, -0.10, 12.35), (-5.65, -0.45, 9.45)),
    expr="fierce",
    regen_fx="settle",
    grid_pad=(50, 44, 70),
)
_REGEN_5 = _pose(
    # Recovered heroic stance with subtle ground dust puffs (a19 f5/f6)
    torso_offset=(0.0, 0.0, 0.15),
    head_rot=(-2.0, 0.0, 0.0),
    expr="shout",
    regen_fx="dust",
    cape_billow=0.15,
    grid_pad=(50, 44, 70),
)


# =============================================================================
# Signature Idle Fidget & NPC Cutscenes (arms_crossed, cheer, talk)
# =============================================================================
_ARMS_CROSSED = _pose(
    # Iconic Piccolo levitating lotus meditation with arms folded tightly across chest! (a14)
    torso_offset=(0.0, 0.0, 0.0),
    torso_rot=(-2.0, 0.0, 0.0),
    head_rot=(2.0, 0.0, 0.0),
    r_arm=((-4.55, -0.25, 15.25), (-5.25, -2.35, 13.05), (1.75, -4.15, 13.55)),
    l_arm=((4.55, -0.25, 15.25), (5.25, -2.35, 12.65), (-1.75, -3.85, 12.85)),
    expr="fierce",
    hover_z=2.0,
    lotus_legs=True,
    cape_billow=0.15,
    grid_pad=(46, 46, 72),
)
_ARMS_CROSSED_MEDITATE = _pose(
    **{k: v for k, v in _ARMS_CROSSED.items() if k != "expr"},
    expr="closed",
)

_CHEER_0 = _pose(
    # Victory! Left fist punched straight high above head (a11 f1)
    torso_offset=(0.0, 0.0, 0.35),
    torso_rot=(-4.0, -6.0, 0.0),
    head_rot=(-6.0, 4.0, 0.0),
    r_arm=((-4.60, 0.0, 15.45), (-5.30, 0.10, 12.40), (-5.15, -0.35, 9.45)),
    l_arm=((4.55, -0.20, 15.65), (5.65, -0.75, 19.65), (5.25, -1.25, 24.45)),
    expr="shout",
    cape_billow=0.25,
    grid_pad=(48, 46, 74),
)

_TALK_0 = _pose(
    # Stoic calm listening / speaking beat 0 (a22 f0)
    head_rot=(1.0, -3.0, 0.0),
    r_arm=((-4.60, 0.0, 15.20), (-5.25, -0.25, 12.20), (-4.95, -0.85, 9.45)),
    l_arm=((4.60, 0.0, 15.20), (5.25, -0.15, 12.20), (5.05, -0.55, 9.30)),
    expr="fierce",
)
_TALK_1 = _pose(
    # Speaking beat 1: mouth open, assertive left-forearm emphasis gesture (a22 f1)
    torso_offset=(0.0, -0.10, 0.10),
    torso_rot=(2.0, 5.0, 0.0),
    head_rot=(-2.0, -3.0, 1.5),
    r_arm=((-4.60, 0.10, 15.20), (-5.25, 0.15, 12.20), (-5.10, -0.25, 9.25)),
    l_arm=((4.60, -0.25, 15.25), (5.25, -1.75, 12.95), (4.15, -3.85, 13.35)),
    expr="talk",
    cape_billow=0.12,
    grid_pad=(46, 48, 70),
)


POSES = {
    # Locomotion
    "idle_0": _IDLE_0,
    "idle_1": _IDLE_1,
    "walk_0": _WALK_0,
    "walk_1": _WALK_1,
    "walk_2": _WALK_2,
    "walk_3": _WALK_3,
    "run_0": _RUN_0,
    "run_1": _RUN_1,
    "run_2": _RUN_2,
    "run_3": _RUN_3,
    "fly_0": _fly(0.0, 0.0, -0.60, 0.35),
    "fly_1": _fly(0.60, -3.0, 0.25, 0.0),
    "fly_2": _fly(1.05, -5.0, 0.95, -0.35),
    "fly_3": _fly(0.45, 2.0, 0.10, 0.15),
    # Combat
    "punch_r_0": _PUNCH_R_0,
    "punch_r_1": _PUNCH_R_1,
    "punch_r_2": _PUNCH_R_2,
    "punch_r_3": _PUNCH_R_3,
    "punch_l_0": _mirror_lr(_PUNCH_R_0),
    "punch_l_1": _mirror_lr(_PUNCH_R_1),
    "punch_l_2": _mirror_lr(_PUNCH_R_2),
    "punch_l_3": _mirror_lr(_PUNCH_R_3),
    "kick_0": _KICK_0,
    "kick_1": _KICK_1,
    "kick_2": _KICK_2,
    "kick_3": _KICK_3,
    "ki_blast_0": _KI_BLAST_0,
    "ki_blast_1": _KI_BLAST_1,
    "ki_blast_2": _KI_BLAST_2,
    # Specials (existing names faithfully sculpted for Piccolo!)
    "solar_flare": _SOLAR_FLARE,
    "jump_kick_0": _SPIN_1,
    "jump_kick_1": _SPIN_3,
    "ki_charge": _REGEN_2,
    # Dedicated clean special sequences for coordinator mapping upgrades
    "spin_0": _SPIN_0,
    "spin_1": _SPIN_1,
    "spin_2": _SPIN_2,
    "spin_3": _SPIN_3,
    "spin_4": _SPIN_4,
    "spin_5": _SPIN_5,
    "regen_0": _REGEN_0,
    "regen_1": _REGEN_1,
    "regen_2": _REGEN_2,
    "regen_3": _REGEN_3,
    "regen_4": _REGEN_4,
    "regen_5": _REGEN_5,
    # Exert, Hurt, KO
    "exert_0": _EXERT_0,
    "exert_1": _EXERT_1,
    "exert_2": _EXERT_2,
    "exert_3": _EXERT_3,
    "hurt_0": _HURT_0,
    "hurt_1": _HURT_1,
    "hurt_2": _HURT_2,
    "hurt_3": _HURT_3,
    "crouch_0": _KO_STAGGER,
    "ko_0": _KO_IMPACT,    # Note: piccolo_model dispatches nocape ko_0..2 to stagger/impact/flat
    "ko_1": _KO_SETTLE,
    "ko_2": _KO_FLAT,
    "ko_3": _KO_FLAT,
    # Cape throw-off / re-equip
    "transform_0": _TRANSFORM_0,
    "transform_1": _TRANSFORM_1,
    "transform_2": _TRANSFORM_2,
    "transform_3": _TRANSFORM_3,
    "cape_on_0": _CAPE_ON_0,
    "cape_on_1": _CAPE_ON_1,
    "cape_on_2": _CAPE_ON_2,
    # Idle fidget & NPC cutscenes
    "arms_crossed": _ARMS_CROSSED,
    "arms_crossed_meditate": _ARMS_CROSSED_MEDITATE,
    "cheer_0": _CHEER_0,
    "talk_0": _TALK_0,
    "talk_1": _TALK_1,
}

# Form-specific KO mapping so cid 103 (crouch_0, ko_0, ko_1, ko_2) and
# cid 104 (ko_0, ko_1, ko_2, ko_2) both align 1-to-1 with their 2D frames.
NOCAPE_POSE_OVERRIDES = {
    "ko_0": _KO_STAGGER,
    "ko_1": _KO_IMPACT,
    "ko_2": _KO_FLAT,
    "transform_1": _REGEN_4,   # 104:a19 f4 (settling right arm with green droplets)
    "transform_2": _REGEN_5,   # 104:a19 f5/f6 (heroic recovered stance)
}
