"""Pose library for Future Gohan (cid 54) in GBA pixel units (+X left, -Y front, +Z up)."""


def _pose(**overrides):
    p = {
        "torso_offset": (0.0, 0.0, 0.0),
        "torso_rot": (0.0, 0.0, 0.0),      # (pitch_fwd, yaw_cw, roll)
        "head_offset": (0.0, 0.0, 0.0),
        "head_rot": (0.0, 0.0, 0.0),
        # r_arm = intact RIGHT arm (-X): (shoulder, elbow, hand)
        "r_arm": ((-3.95, -0.05, 12.65), (-4.75, -0.10, 10.25), (-4.65, -0.45, 7.85)),
        # Empty LEFT sleeve (+X): (shoulder_anchor_offset, sway_y_back, sway_x_out, lift_z)
        "l_sleeve": ((3.95, 0.0, 12.65), 0.15, 0.35, 0.0),
        # r_leg = right (-X), l_leg = left (+X): (hip, knee, ankle, toe_vec)
        "r_leg": ((-2.35, 0.0, 7.80), (-2.48, -0.10, 5.10), (-2.48, 0.05, 2.45), (-0.24, -2.05, -1.05)),
        "l_leg": (( 2.35, 0.0, 7.80), ( 2.48, -0.10, 5.10), ( 2.48, 0.05, 2.45), ( 0.24, -2.05, -1.05)),
        "expr": "fierce",         # fierce | blink | gentle | shout | hurt | ko
        "hand_mode": "fist",      # fist | open | open_thumb | head_rub
        "ki_spark": None,         # None or (x, y, z, radius) in world px (or "hand" offset)
        "marks": 0,               # 0 | 1 | 2 startled/impact marks near top of head
        "hair_wind": (0.0, 0.0),  # (pitch_back, lateral_flutter)
        "sash_trail": 0.0,        # 0..1.5 dynamic trailing of front waist sash ends
        "aura_wisps": False,      # Ground-anchored golden power-up wisps for transform
        "puddle_splash": 0,       # 0 | 1 (knees impact) | 2 (flat rain puddle ripples)
        "ko_flat": False,         # Horizontal face-down collapsed KO pose
        "fly_mode": False,        # Forward-pitched DBZ flight (cid 54 anim 12)
        "grid_pad": (46, 46, 72),
    }
    p.update(overrides)
    return p


def _flight_pose(bob, pitch, flutter, leg_delta):
    """Build cid 54 anim 12 one-arm flight pose pitched ~60 deg forward."""
    z_sh = 12.1 + bob
    return _pose(
        torso_offset=(0.0, 0.35, bob),
        torso_rot=(58.0 + 3.0 * pitch, 0.0, 1.8 * flutter),
        head_offset=(0.0, -0.35, 0.25),
        head_rot=(12.0 - 2.0 * pitch, 0.0, -1.2 * flutter),
        # Intact right arm held compact & determined beside right hip/rib (matches a12_0..3!)
        r_arm=(
            (-4.00, -1.65, z_sh - 0.10),
            (-4.75,  0.35, z_sh - 1.75 + 0.25 * pitch),
            (-4.55,  1.65, z_sh - 3.35 + 0.35 * pitch),
        ),
        # Empty blue left sleeve streaming cleanly backward in slipstream
        l_sleeve=((4.00, -1.65, z_sh - 0.10), 2.85 + 0.45 * pitch, 0.75 + 0.25 * flutter, -1.15),
        # Trailing legs angled back-and-down so blue boot soles/heels read cleanly from North!
        r_leg=(
            (-2.15, 2.75, 10.15 + bob),
            (-2.25, 5.05, 8.20 + bob + 0.45 * leg_delta),
            (-2.30, 7.15, 6.20 + bob + 0.80 * leg_delta),
            (-0.18, 1.45, -1.45 + 0.20 * leg_delta),
        ),
        l_leg=(
            ( 2.15, 2.75, 10.15 + bob),
            ( 2.25, 5.05, 8.20 + bob - 0.45 * leg_delta),
            ( 2.30, 7.15, 6.20 + bob - 0.80 * leg_delta),
            ( 0.18, 1.45, -1.45 - 0.20 * leg_delta),
        ),
        expr="fierce",
        fly_mode=True,
        hair_wind=(0.85 + 0.28 * pitch, flutter),
        sash_trail=1.25 + 0.18 * pitch,
        grid_pad=(48, 62, 66),
    )


POSES = {
    # =========================================================================
    # 1. IDLE (stoic, resilient Future Gohan + solemn blink; rock-solid orbit bounds!)
    # =========================================================================
    "idle_0": _pose(
        torso_rot=(1.0, 0.0, 0.0),
        r_arm=((-3.95, -0.05, 12.65), (-4.75, -0.10, 10.25), (-4.65, -0.45, 7.85)),
        l_sleeve=((3.95, 0.0, 12.65), 0.12, 0.28, 0.0),
        expr="fierce",
        sash_trail=0.05,
    ),
    # Solemn blink & subtle fist/shoulder exhale — keeps occupied bounds & radius
    # nearly identical to idle_0 so the orbit preview never pulses or zooms!
    "idle_1": _pose(
        torso_offset=(0.0, 0.0, 0.0),
        torso_rot=(1.8, 1.4, 0.0),
        head_offset=(0.0, 0.0, -0.14),
        head_rot=(0.6, -0.6, 0.0),
        r_arm=((-3.95, -0.08, 12.65), (-4.75, -0.35, 10.35), (-4.52, -0.92, 8.20)),
        l_sleeve=((3.95, 0.0, 12.65), 0.30, 0.32, 0.02),
        expr="blink",
        sash_trail=0.14,
    ),

    # =========================================================================
    # 2. WALK (4-frame steady warrior stride; intact right arm swings, empty sleeve sways)
    # Audited directly against cid 54 anim 1 (S/N/W/E)
    # =========================================================================
    "walk_0": _pose(
        torso_offset=(0.0, -0.25, 0.40),
        torso_rot=(8.5, 11.0, 2.0),
        head_offset=(0.0, -0.10, 0.08),
        head_rot=(3.0, -5.0, -1.2),
        r_arm=((-3.90, -0.75, 12.90), (-4.65, -2.45, 10.85), (-4.20, -4.15, 9.75)),
        l_sleeve=((3.90, 0.65, 12.95), 1.25, 0.55, 0.15),
        r_leg=((-2.35,  0.40, 8.10), (-2.48,  1.95, 5.60), (-2.48,  3.75, 3.25), (-0.24, -1.65, -1.35)),
        l_leg=(( 2.35, -0.45, 8.15), ( 2.48, -2.50, 5.90), ( 2.48, -3.85, 2.55), ( 0.24, -2.10, -0.95)),
        expr="fierce",
        sash_trail=0.45,
        grid_pad=(48, 52, 72),
    ),
    "walk_1": _pose(
        torso_offset=(0.0, -0.15, 0.85),
        torso_rot=(5.0, 3.5, -1.2),
        head_offset=(0.0, -0.08, 0.08),
        head_rot=(1.0, -1.5, 0.8),
        r_arm=((-3.95, -0.22, 13.35), (-4.82, -0.78, 11.15), (-4.78, -1.45, 9.00)),
        l_sleeve=((3.95, 0.20, 13.35), 0.35, 0.35, 0.05),
        r_leg=((-2.35,  0.10, 8.55), (-2.48, -0.80, 6.20), (-2.48,  0.45, 3.75), (-0.24, -1.85, -1.25)),
        l_leg=(( 2.35, -0.10, 8.55), ( 2.48, -0.20, 5.60), ( 2.48, -0.15, 2.45), ( 0.24, -2.05, -1.05)),
        expr="fierce",
        sash_trail=0.28,
        grid_pad=(48, 48, 74),
    ),
    "walk_2": _pose(
        torso_offset=(0.0, -0.25, 0.40),
        torso_rot=(8.5, -11.0, -2.0),
        head_offset=(0.0, -0.10, 0.08),
        head_rot=(3.0, 5.0, 1.2),
        r_arm=((-3.90,  0.75, 12.95), (-4.80,  2.35, 10.95), (-4.75,  3.80, 9.80)),
        l_sleeve=((3.90, -0.60, 12.90), -0.65, 0.55, 0.12),
        r_leg=((-2.35, -0.45, 8.15), (-2.48, -2.50, 5.90), (-2.48, -3.85, 2.55), (-0.24, -2.10, -0.95)),
        l_leg=(( 2.35,  0.40, 8.10), ( 2.48,  1.95, 5.60), ( 2.48,  3.75, 3.25), ( 0.24, -1.65, -1.35)),
        expr="fierce",
        sash_trail=0.45,
        grid_pad=(48, 52, 72),
    ),
    "walk_3": _pose(
        torso_offset=(0.0, -0.15, 0.85),
        torso_rot=(5.0, -3.5, 1.2),
        head_offset=(0.0, -0.08, 0.08),
        head_rot=(1.0, 1.5, -0.8),
        r_arm=((-3.95,  0.22, 13.35), (-4.82,  0.70, 11.15), (-4.78,  1.30, 9.00)),
        l_sleeve=((3.95, -0.18, 13.35), -0.15, 0.35, 0.05),
        r_leg=((-2.35, -0.10, 8.55), (-2.48, -0.20, 5.60), (-2.48, -0.15, 2.45), (-0.24, -2.05, -1.05)),
        l_leg=(( 2.35,  0.10, 8.55), ( 2.48, -0.80, 6.20), ( 2.48,  0.45, 3.75), ( 0.24, -1.85, -1.25)),
        expr="fierce",
        sash_trail=0.28,
        grid_pad=(48, 48, 74),
    ),

    # =========================================================================
    # 3. HURT / RECOIL (cid 54 anim 2 dir 1 North: startled jolt -> ducking head
    #    with right arm raised + 3 shock bursts -> staggered step -> recover!)
    # =========================================================================
    "hurt_0": _pose(
        torso_offset=(0.0, 0.35, -0.30),
        torso_rot=(-6.0, -4.0, 3.0),
        head_offset=(0.0, 0.15, -0.20),
        head_rot=(-6.0, 3.0, 4.0),
        r_arm=((-3.95, 0.20, 12.25), (-4.85, 0.45, 10.35), (-4.25, -0.45, 8.95)),
        l_sleeve=((3.95, 0.25, 12.25), 0.75, 0.65, 0.25),
        r_leg=((-2.45, 0.15, 7.50), (-2.60, -0.25, 4.95), (-2.55, 0.10, 2.45), (-0.28, -2.05, -1.05)),
        l_leg=(( 2.45, 0.20, 7.50), ( 2.60,  0.15, 4.95), ( 2.55, 0.25, 2.45), ( 0.28, -2.00, -1.05)),
        expr="hurt",
        marks=1,
        sash_trail=0.35,
        grid_pad=(48, 50, 76),
    ),
    # Peak recoil (matches a2:d1:f1): head ducked low, intact right fist raised defensively
    # out to right side beside cheek/ear, bold 3 white shock/sweat lines above crown!
    "hurt_1": _pose(
        torso_offset=(0.0, 0.20, -1.15),
        torso_rot=(18.0, 6.0, -5.0),
        head_offset=(0.0, -0.35, -1.35),
        head_rot=(18.0, -4.0, -6.0),
        r_arm=((-3.90, -0.35, 11.40), (-6.25, -0.45, 12.85), (-5.75, -0.95, 16.45)),
        l_sleeve=((3.90, -0.15, 11.55), 0.95, 1.15, 0.65),
        r_leg=((-2.60, -0.15, 6.85), (-2.80, -0.95, 4.70), (-2.75, -0.35, 2.45), (-0.30, -2.05, -1.05)),
        l_leg=(( 2.60,  0.30, 6.85), ( 2.80,  0.25, 4.70), ( 2.75,  0.55, 2.45), ( 0.30, -2.00, -1.05)),
        expr="hurt",
        marks=2,
        sash_trail=0.55,
        grid_pad=(54, 52, 78),
    ),
    # Staggering back on left foot while right foot lifts off ground, 2 fading sparks
    "hurt_2": _pose(
        torso_offset=(0.0, 0.35, 0.20),
        torso_rot=(8.0, -4.0, 3.0),
        head_offset=(0.0, -0.15, -0.25),
        head_rot=(6.0, 2.0, 3.0),
        r_arm=((-3.95, 0.05, 12.75), (-5.05, -0.45, 10.65), (-4.35, -1.55, 9.85)),
        l_sleeve=((3.95, 0.20, 12.75), 0.65, 0.55, 0.15),
        r_leg=((-2.45, 0.25, 7.95), (-2.60, -0.65, 5.75), (-2.55, 0.85, 3.85), (-0.25, -1.75, -1.25)),
        l_leg=(( 2.45, 0.05, 7.95), ( 2.55, -0.20, 5.20), ( 2.55, 0.05, 2.45), ( 0.25, -2.05, -1.05)),
        expr="hurt",
        marks=1,
        sash_trail=0.35,
        grid_pad=(48, 50, 76),
    ),
    # Regaining bruised footing, left foot stepping back slightly, no sparks
    "hurt_3": _pose(
        torso_offset=(0.0, 0.15, -0.35),
        torso_rot=(6.0, 4.0, -2.0),
        head_offset=(0.0, -0.10, -0.20),
        head_rot=(4.0, -2.0, -2.0),
        r_arm=((-3.95, -0.05, 12.25), (-4.90, -0.35, 9.95), (-4.55, -0.95, 8.15)),
        l_sleeve=((3.95, 0.10, 12.25), 0.35, 0.40, 0.05),
        r_leg=((-2.45, -0.10, 7.50), (-2.60, -0.35, 4.95), (-2.55, -0.15, 2.45), (-0.28, -2.05, -1.05)),
        l_leg=(( 2.45,  0.30, 7.55), ( 2.60,  0.75, 5.30), ( 2.60,  1.55, 3.15), ( 0.28, -1.85, -1.20)),
        expr="hurt",
        marks=0,
        sash_trail=0.25,
        grid_pad=(48, 50, 72),
    ),

    # 4. KO collapse and base reversion (cid 54 anim 3).
    # ko_0 (SSJ, facing north): stagger with knees buckling and right hand on chest.
    "ko_0": _pose(
        torso_offset=(0.0, -0.20, -1.10),
        torso_rot=(20.0, -10.0, 6.0),
        head_offset=(0.0, -0.35, -0.80),
        head_rot=(14.0, 6.0, 7.0),
        r_arm=((-3.85, -0.55, 11.40), (-5.05, -1.45, 9.65), (-2.15, -2.75, 9.55)),
        l_sleeve=((3.85, -0.25, 11.45), 0.65, 0.75, 0.15),
        r_leg=((-2.50, -0.15, 6.80), (-2.75, -1.65, 4.75), (-2.65, -0.55, 2.45), (-0.30, -2.00, -1.05)),
        l_leg=(( 2.50,  0.45, 6.80), ( 2.75, -0.35, 4.75), ( 2.65,  0.85, 2.45), ( 0.30, -1.95, -1.05)),
        expr="hurt",
        sash_trail=0.35,
        grid_pad=(48, 50, 70),
    ),
    # ko_1 (SSJ, facing west): falling forward onto his knees in rain puddle, green eye &
    # swept-back golden hair cleanly visible in West profile (matches a3:d0:f1!)
    "ko_1": _pose(
        torso_offset=(0.0, -1.20, -3.15),
        torso_rot=(38.0, 0.0, 2.0),
        head_offset=(0.0, -0.65, -0.95),
        head_rot=(6.0, 0.0, 2.0),
        r_arm=((-3.80, -1.75, 8.85), (-4.75, -0.35, 6.85), (-4.35, 1.25, 5.65)),
        l_sleeve=((3.80, -1.65, 8.90), 1.85, 0.65, -0.40),
        r_leg=((-2.35, 1.35, 5.25), (-2.45, -1.45, 2.35), (-2.45, 2.65, 2.15), (-0.25, 1.35, -1.35)),
        l_leg=(( 2.35, 1.75, 5.15), ( 2.45, -1.05, 2.35), ( 2.45, 3.05, 2.15), ( 0.25, 1.35, -1.35)),
        expr="fierce",
        hair_wind=(1.20, 0.0),
        puddle_splash=1,
        sash_trail=0.65,
        grid_pad=(48, 58, 66),
    ),
    # ko_2 (gohan_future_base, facing west): black hair reversion, plunging forward face-first!
    "ko_2": _pose(
        torso_offset=(0.0, -1.45, 1.15),
        torso_rot=(74.0, 0.0, 2.0),
        head_offset=(0.0, -0.55, 1.45),
        head_rot=(26.0, 0.0, 2.0),
        r_arm=((-3.65, -3.55, 4.45), (-4.75, -1.75, 3.35), (-4.55, 0.25, 3.05)),
        l_sleeve=((3.65, -3.45, 4.55), 2.15, 0.75, -0.35),
        r_leg=((-2.30, 3.25, 3.75), (-2.45, 6.65, 3.15), (-2.55, 9.85, 2.75), (-0.20, 1.65, -0.95)),
        l_leg=(( 2.30, 3.35, 3.75), ( 2.45, 6.85, 3.25), ( 2.55, 10.05, 2.95), ( 0.20, 1.65, -0.95)),
        expr="hurt",
        hair_wind=(0.90, 0.0),
        ko_flat=True,
        sash_trail=0.80,
        grid_pad=(48, 68, 42),
    ),
    # ko_3 (gohan_future_base, facing west): tragic face-down collapse in the rain puddle!
    "ko_3": _pose(
        torso_offset=(0.0, -0.75, -0.20),
        torso_rot=(88.0, 0.0, 0.0),
        head_offset=(0.0, -0.65, -0.45),
        head_rot=(72.0, 0.0, 10.0),
        r_arm=((-3.65, -3.25, 2.25), (-4.85, -1.25, 1.85), (-4.65, 1.35, 1.65)),
        l_sleeve=((3.65, -3.15, 2.30), 2.20, 0.65, -0.30),
        r_leg=((-2.25, 3.35, 2.35), (-2.35, 6.85, 2.05), (-2.45, 10.15, 1.95), (-0.15, 1.75, -0.95)),
        l_leg=(( 2.25, 3.35, 2.35), ( 2.35, 6.85, 2.05), ( 2.45, 10.15, 1.95), ( 0.15, 1.75, -0.95)),
        expr="ko",
        ko_flat=True,
        puddle_splash=2,
        sash_trail=0.50,
        grid_pad=(50, 72, 34),
    ),

    # 5. One-handed skyward ki blast (cid 54 anim 5, facing north).
    "ki_blast_0": _pose(
        torso_offset=(0.0, 0.20, -0.85),
        torso_rot=(10.0, -14.0, 3.0),
        head_offset=(0.0, -0.10, -0.35),
        head_rot=(2.0, 8.0, 0.0),
        # Intact right arm pulled low-outward at hip, clenching & gathering golden ki
        r_arm=((-4.05, 0.35, 11.75), (-5.55, 1.05, 9.65), (-5.25, -0.65, 7.95)),
        l_sleeve=((4.05, -0.15, 11.85), 0.75, 0.85, 0.25),
        # Wide grounded martial-arts stance (matches a5_0 wide splayed orange legs!)
        r_leg=((-2.95,  0.55, 7.05), (-3.55,  0.85, 4.75), (-3.55,  0.95, 2.45), (-0.50, -1.95, -1.05)),
        l_leg=(( 2.95, -0.65, 7.05), ( 3.55, -1.15, 4.75), ( 3.55, -1.05, 2.45), ( 0.50, -2.05, -1.05)),
        expr="fierce",
        hand_mode="fist",
        ki_spark=(-5.45, -1.05, 7.85, 1.05),
        sash_trail=0.55,
        grid_pad=(52, 52, 74),
    ),
    # Peak one-handed overhead blast (matches a5_1!): right arm thrust straight UP high
    # ABOVE his golden hair so blue wristband & firing hand soar cleanly from North view!
    "ki_blast_1": _pose(
        torso_offset=(0.0, -0.35, -0.55),
        torso_rot=(8.0, 10.0, -4.0),
        head_offset=(0.0, -0.15, -0.25),
        head_rot=(-8.0, -5.0, 2.0),
        r_arm=((-4.15, -0.20, 12.60), (-5.85, -0.25, 19.35), (-5.35, -0.35, 27.65)),
        l_sleeve=((4.10, 0.20, 12.15), 1.05, 0.95, 0.35),
        r_leg=((-2.95, -0.85, 7.25), (-3.55, -1.75, 4.85), (-3.55, -1.85, 2.45), (-0.48, -2.05, -1.05)),
        l_leg=(( 2.95,  0.95, 7.25), ( 3.55,  1.65, 4.85), ( 3.65,  2.15, 2.45), ( 0.48, -1.90, -1.05)),
        expr="shout",
        hand_mode="open",
        ki_spark=(-5.35, -0.45, 29.10, 1.50),
        hair_wind=(0.35, 0.20),
        sash_trail=0.90,
        grid_pad=(54, 54, 88),
    ),
    # Sustained overhead blast pulse / recoil follow-through (matches a5_2!)
    "ki_blast_2": _pose(
        torso_offset=(0.0, -0.25, -0.35),
        torso_rot=(5.0, 8.0, -3.0),
        head_offset=(0.0, -0.10, -0.15),
        head_rot=(-10.0, -4.0, 1.5),
        r_arm=((-4.15, -0.15, 12.80), (-5.65, -0.45, 19.85), (-5.05, -0.65, 28.35)),
        l_sleeve=((4.10, 0.15, 12.35), 0.90, 0.85, 0.28),
        r_leg=((-2.95, -0.75, 7.40), (-3.50, -1.55, 4.95), (-3.50, -1.65, 2.45), (-0.46, -2.05, -1.05)),
        l_leg=(( 2.95,  0.85, 7.40), ( 3.50,  1.50, 4.95), ( 3.55,  1.95, 2.45), ( 0.46, -1.90, -1.05)),
        expr="shout",
        hand_mode="open",
        ki_spark=(-5.05, -0.75, 29.65, 1.25),
        hair_wind=(0.45, -0.20),
        sash_trail=0.80,
        grid_pad=(54, 54, 90),
    ),

    # 6. East-facing mentor dialogue gestures (cid 54 anim 10).
    # talk_0 (a10:f0): right hand raised beside temple.
    "talk_0": _pose(
        torso_offset=(0.0, 0.0, 0.0),
        torso_rot=(-2.0, -3.0, 0.0),
        head_rot=(2.0, 2.0, -1.5),
        r_arm=((-4.00, -0.15, 12.75), (-5.15, -0.75, 14.85), (-4.75, -0.15, 19.05)),
        l_sleeve=((3.95, 0.0, 12.65), 0.15, 0.30, 0.0),
        expr="gentle",
        hand_mode="head_rub",
        sash_trail=0.06,
        grid_pad=(50, 48, 72),
    ),
    # talk_gesture (a10:f1): Warm mentor gesture — intact right arm extended straight
    # forward (-Y / East) at chest height with open palm & thumb up!
    "talk_gesture": _pose(
        torso_offset=(0.0, -0.20, 0.0),
        torso_rot=(4.0, 8.0, 0.0),
        head_rot=(1.0, -4.0, 0.0),
        r_arm=((-3.95, -0.45, 12.65), (-4.55, -4.15, 12.05), (-4.15, -8.35, 12.15)),
        l_sleeve=((3.95, 0.10, 12.65), 0.25, 0.30, 0.0),
        expr="gentle",
        hand_mode="open_thumb",
        sash_trail=0.12,
        grid_pad=(48, 60, 72),
    ),
    # talk_2 (a10:f2): Calm emphasis — intact right arm lowered diagonally forward-down!
    "talk_2": _pose(
        torso_offset=(0.0, -0.15, -0.10),
        torso_rot=(5.0, 6.0, 0.0),
        head_rot=(3.0, -3.0, 0.0),
        r_arm=((-3.95, -0.35, 12.55), (-4.65, -3.45, 10.35), (-4.25, -6.75, 8.65)),
        l_sleeve=((3.95, 0.10, 12.55), 0.22, 0.30, 0.0),
        expr="gentle",
        hand_mode="open",
        sash_trail=0.10,
        grid_pad=(48, 58, 72),
    ),
    # talk_3 (a10:f3): Conversational "listen/wait" — elbow bent, open palm raised near chin!
    "talk_3": _pose(
        torso_offset=(0.0, -0.10, 0.0),
        torso_rot=(2.0, 5.0, 0.0),
        head_rot=(0.0, -2.0, 0.0),
        r_arm=((-3.95, -0.25, 12.65), (-4.75, -2.85, 10.55), (-4.25, -5.85, 13.55)),
        l_sleeve=((3.95, 0.05, 12.65), 0.18, 0.30, 0.0),
        expr="gentle",
        hand_mode="open_thumb",
        sash_trail=0.08,
        grid_pad=(48, 56, 72),
    ),

    # =========================================================================
    # 7. NORTHWARD FLIGHT (cid 54 anim 12, b2:a0:d0 — History of Trunks departure!)
    # =========================================================================
    "fly_0": _flight_pose(bob=0.00, pitch=-0.5, flutter=-0.5, leg_delta=0.55),
    "fly_1": _flight_pose(bob=0.55, pitch=0.3, flutter=0.35, leg_delta=0.0),
    "fly_2": _flight_pose(bob=1.05, pitch=0.8, flutter=0.70, leg_delta=-0.55),
    "fly_3": _flight_pose(bob=0.45, pitch=-0.2, flutter=-0.35, leg_delta=-0.15),

    # =========================================================================
    # 8. LEGACY TRANSFORM / LAST-STAND POWER-UP (kept valid until b2:a0 switches to fly_0..3)
    # =========================================================================
    "transform_0": _pose(
        torso_offset=(0.0, 0.0, -0.95),
        torso_rot=(12.0, 0.0, 0.0),
        head_offset=(0.0, -0.15, -0.55),
        head_rot=(8.0, 0.0, 0.0),
        r_arm=((-3.95, -0.25, 11.75), (-5.25, -0.95, 9.65), (-4.35, -2.35, 8.85)),
        l_sleeve=((3.95, -0.15, 11.75), 0.65, 0.75, 0.20),
        r_leg=((-2.90, -0.20, 6.95), (-3.30, -0.85, 4.75), (-3.20, -0.25, 2.45), (-0.42, -2.00, -1.05)),
        l_leg=(( 2.90,  0.20, 6.95), ( 3.30,  0.65, 4.75), ( 3.20,  0.35, 2.45), ( 0.42, -1.95, -1.05)),
        expr="fierce",
        sash_trail=0.55,
        grid_pad=(50, 50, 72),
    ),
    "transform_1": _pose(
        torso_offset=(0.0, 0.15, -0.65),
        torso_rot=(-6.0, 0.0, 0.0),
        head_offset=(0.0, 0.10, -0.25),
        head_rot=(-8.0, 0.0, 0.0),
        r_arm=((-4.05, 0.15, 12.10), (-5.75, 0.55, 10.35), (-5.25, -1.45, 9.85)),
        l_sleeve=((4.05, 0.15, 12.10), 1.05, 1.15, 0.55),
        r_leg=((-3.00, -0.25, 7.20), (-3.45, -0.85, 4.85), (-3.35, -0.25, 2.45), (-0.45, -2.00, -1.05)),
        l_leg=(( 3.00,  0.25, 7.20), ( 3.45,  0.75, 4.85), ( 3.35,  0.35, 2.45), ( 0.45, -1.95, -1.05)),
        expr="shout",
        aura_wisps=True,
        hair_wind=(0.35, 0.0),
        sash_trail=0.95,
        grid_pad=(56, 54, 76),
    ),
    "transform_2": _pose(
        torso_offset=(0.0, 0.25, -0.40),
        torso_rot=(-10.0, 0.0, 0.0),
        head_offset=(0.0, 0.15, -0.10),
        head_rot=(-12.0, 0.0, 0.0),
        r_arm=((-4.10, 0.25, 12.40), (-6.15, 0.75, 10.75), (-5.85, -1.15, 10.45)),
        l_sleeve=((4.10, 0.20, 12.40), 1.25, 1.35, 0.85),
        r_leg=((-3.05, -0.25, 7.40), (-3.50, -0.85, 4.95), (-3.40, -0.25, 2.45), (-0.46, -2.00, -1.05)),
        l_leg=(( 3.05,  0.25, 7.40), ( 3.50,  0.75, 4.95), ( 3.40,  0.35, 2.45), ( 0.46, -1.95, -1.05)),
        expr="shout",
        aura_wisps=True,
        hair_wind=(0.55, 0.0),
        sash_trail=1.20,
        grid_pad=(58, 56, 78),
    ),
}
