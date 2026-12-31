#!/usr/bin/env python3
"""ROM descriptor to (model_form, pose_name, facing) mapping for all 20 playable forms.

Both ALFE and ALFP produce the same 339 descriptors and 3,443 frame signatures;
unrecognized slots raise ValueError instead of falling back silently.
"""

PLAYABLE_ROM_BLOCKS = [
    ("gohan_gi_base",      [73, 74, 75, 76, 77]),
    ("gohan_future_ssj",   [78, 79, 80]),
    ("gohan_armor_pad",    [81, 82, 83]),
    ("gohan_armor_base",   [84, 85, 86, 87, 88]),
    ("gohan_overalls",     [89, 90]),
    ("gohan_armor_ssj2",   [91, 92, 93, 94]),
    ("gohan_armor_ssj",    [95, 96, 97, 98, 99]),
    ("goku_base",          [100, 101, 102, 103]),
    ("goku_ssj",           [104, 105, 106, 107, 108]),
    ("goku_yardrat",       [109, 110, 111]),
    ("piccolo_cape",       [149, 150, 151, 152]),
    ("piccolo_nocape",     [153, 154, 155, 156]),
    ("trunks_jacket_base", [180, 181, 182, 183, 184]),
    ("trunks_long_jacket", [185, 186]),
    ("trunks_armor_base",  [187, 188, 189, 190, 191]),
    ("trunks_armor_ssj",   [192, 193, 194, 195, 196]),
    ("trunks_jacket_ssj",  [197, 198, 199, 200, 201]),
    ("trunks_intro_base",  [202, 203, 204]),
    ("vegeta_base",        [206, 207, 208, 209, 210]),
    ("vegeta_ssj",         [211, 212, 213, 214, 215]),
]

# Cardinal facings in ROM descriptor order (dir 0..3).
CARDINAL_FACINGS = ("south", "north", "west", "east")

# Diagonal flight dirs 0..3: SE (45), NE (135), SW (315, H-flipped), NW (225, H-flipped).
DIAGONAL_FACINGS = ("45", "135", "315", "225")

# Base/SSJ reversion pairs (verified per transform/KO sprite set).
_KO_BASE_REVERT = {
    "gohan_future_ssj": ("gohan_future_base", 2),
    "gohan_armor_ssj":  ("gohan_armor_base",  2),
    "gohan_armor_ssj2": ("gohan_armor_base",  2),
    "goku_ssj":         ("goku_base",         2),
    "trunks_armor_ssj": ("trunks_armor_base", 1),
    "trunks_jacket_ssj":("trunks_jacket_base",1),
    "vegeta_ssj":       ("vegeta_base",       1),
}

_WALK_SEQ    = ("walk_0", "walk_1", "walk_2", "walk_3")
_RUN_SEQ     = ("run_0", "run_1", "run_2", "run_3")
_FLY_SEQ     = ("fly_0", "fly_1", "fly_2", "fly_3")
_HURT_SEQ    = ("hurt_0", "hurt_1", "hurt_2", "hurt_3")
_KO_SEQ      = ("ko_0", "ko_1", "ko_2", "ko_3")
_EXERT_SEQ   = ("exert_0", "exert_1", "exert_2", "exert_3")
_BLAST_SEQ   = ("ki_blast_0", "ki_blast_1", "ki_blast_2")
_PUNCH_R_SEQ = ("punch_r_0", "punch_r_1", "punch_r_2", "punch_r_3")
_PUNCH_L_SEQ = ("punch_l_0", "punch_l_1", "punch_l_2", "punch_l_3")
_KICK_SEQ    = ("kick_0", "kick_1", "kick_2", "kick_3")

# 7-frame signature specials per hero family
_GOHAN_FLIP_KICK  = ("crouch_0", "jump_kick_0", "jump_kick_1", "kick_1", "jump_kick_1", "kick_2", "kick_3")
_GOHAN_MASENKO    = ("masenko_charge", "ki_blast_1", "ki_blast_2", "ki_blast_2", "ki_blast_2", "ki_blast_2", "ki_blast_2")
_GOKU_IT_WARP     = ("ki_charge", "it_warp", "punch_r_0", "punch_r_1", "punch_r_2", "punch_r_3", "idle_0")
_GOKU_KAMEHAMEHA  = ("kame_charge", "ki_blast_1", "ki_blast_2", "ki_blast_2", "ki_blast_2", "ki_blast_2", "ki_blast_2")
_GOKU_SOLAR_FLARE = ("masenko_charge", "solar_flare", "solar_flare", "transform_2", "transform_2", "transform_1", "idle_0")
_PIC_SPIN_KICK    = ("spin_0", "spin_1", "spin_2", "spin_3", "spin_4", "spin_5", "spin_0")
_PIC_BEAM_CANNON  = ("solar_flare", "ki_blast_0", "ki_blast_2", "ki_blast_2", "ki_blast_2", "ki_blast_2", "ki_blast_2")
_PIC_REGEN        = ("regen_0", "regen_1", "regen_2", "regen_3", "regen_4", "regen_5", "regen_5")
_TRUNKS_OVERHEAD  = tuple(f"overhead_{i}" for i in range(7))
_TRUNKS_SWEEP     = ("sweep_0", "sweep_1", "sweep_2", "sweep_3", "sweep_3", "sweep_3", "sweep_3")
_VEGETA_SMASH     = ("smash_0", "smash_1", "smash_2", "smash_3", "smash_4", "smash_5", "smash_5")
_VEGETA_BIG_BANG  = ("bigbang_0", "bigbang_1", "bigbang_2", "bigbang_3", "bigbang_3", "bigbang_3", "bigbang_3")


def _ko_slot(form_name, d_idx, f_idx, east_first=False):
    """Map KO animation frame (reverts SSJ hair to base hair on collapse, sets exact W/E facing)."""
    if form_name in _KO_BASE_REVERT:
        base_f, revert_at = _KO_BASE_REVERT[form_name]
        m_form = base_f if f_idx >= revert_at else form_name
    else:
        m_form = form_name
    # Standard KO tables share p0..p3 (facing WEST) across d0/d1/d2 and p4..p7 (facing EAST) on d3.
    # Vegeta SSJ puts EAST on d0/d1/d3 and WEST on d2.
    if east_first:
        facing = "west" if d_idx == 2 else "east"
    else:
        facing = "east" if d_idx == 3 else "west"
    return m_form, _KO_SEQ[f_idx % 4], facing


def _xform_slot(from_form, to_form, f_idx, switch_at=2, revert=False):
    m_form = to_form if f_idx >= switch_at else from_form
    if revert:
        pose = ("transform_2", "transform_1", "transform_0", "idle_0")[f_idx % 4]
    else:
        pose = ("transform_0", "transform_1", "transform_2", "transform_3")[f_idx % 4]
    return m_form, pose, "south"


def _fidget_5(form_name, f_idx):
    """5-frame idle fidget (south-facing, character-specific in 2D!)."""
    if form_name.startswith("gohan_"):
        seq = ("idle_0", "stretch", "crouch_0", "crouch_1", "crouch_1")
    elif form_name.startswith("goku_"):
        seq = ("crouch_0", "crouch_1", "crouch_1", "crouch_2", "crouch_1")
    elif form_name.startswith("piccolo_"):
        seq = ("idle_0", "arms_crossed", "arms_crossed_meditate", "arms_crossed", "arms_crossed_meditate")
    elif form_name.startswith("trunks_"):
        seq = ("fidget_0", "fidget_1", "fidget_2", "fidget_3", "fidget_3")
    elif form_name.startswith("vegeta_"):
        seq = ("fidget_0", "fidget_1", "fidget_2", "fidget_3", "fidget_2")
    else:
        seq = ("idle_0", "stretch", "crouch_0", "crouch_1", "idle_0")
    return form_name, seq[f_idx % 5], "south"


def map_rom_frame(form_name, block_pos, anim_idx, d_idx, f_idx, n_frames):
    """Return exact (model_form, pose_name, facing_str) for one ROM animation frame."""
    c_face = CARDINAL_FACINGS[d_idx]
    diag_face = DIAGONAL_FACINGS[d_idx]

    # =========================================================================
    # 1. STORY / SPECIAL FORMS WITH UNIQUE DESCRIPTOR LAYOUTS
    # =========================================================================
    if form_name == "gohan_future_ssj":
        if block_pos == 0:
            if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
            if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], c_face
            if anim_idx == 2: return form_name, _HURT_SEQ[f_idx % 4], c_face
            if anim_idx == 3:
                # The single collapse starts back-on, then falls left as the hair reverts.
                form, pose, _ = _ko_slot(form_name, d_idx, f_idx)
                return form, pose, "north" if f_idx == 0 else "west"
        elif block_pos == 1 and anim_idx == 0:
            # s203: Future Gohan talking / gesturing calmly facing EAST
            return form_name, ("talk_0", "talk_gesture", "talk_2", "talk_3")[f_idx % 4], "east"
        elif block_pos == 2 and anim_idx == 0:
            # CharacterDef 54, animation 12 shows only the back as he flies away.
            return form_name, _FLY_SEQ[f_idx % 4], "north"

    elif form_name == "goku_yardrat":
        if block_pos == 0:
            if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
            if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], c_face
        elif block_pos == 1 and anim_idx == 0:
            # s310: Yardrat Goku waving / cheering arms up & down
            return form_name, ("stretch", "idle_0", "stretch", "idle_0")[f_idx % 4], c_face
        elif block_pos == 2 and anim_idx == 0:
            # s311: Yardrat Goku 4-dir flight!
            return form_name, _FLY_SEQ[f_idx % 4], c_face

    elif form_name == "trunks_long_jacket":
        if block_pos == 0:
            if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
            if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], "south"
        elif block_pos == 1 and anim_idx == 0:
            # All three unflipped slots show his left-facing profile.
            pose = ("wave_0", "wave_1", "idle_0", "wave_2")[f_idx % 4]
            return form_name, pose, "east" if d_idx == 3 else "west"

    elif form_name == "trunks_intro_base":
        if block_pos == 0:
            if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
            if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], c_face
            if anim_idx == 2: return form_name, _HURT_SEQ[f_idx % 4], c_face
            if anim_idx == 3: return _ko_slot(form_name, d_idx, f_idx)
        elif block_pos == 1:
            if anim_idx == 0: return form_name, _BLAST_SEQ[f_idx % 3], c_face
            if anim_idx == 1: return form_name, _PUNCH_R_SEQ[f_idx % 4], c_face
            if anim_idx == 2: return form_name, _PUNCH_L_SEQ[f_idx % 4], c_face
            if anim_idx == 3: return form_name, _KICK_SEQ[f_idx % 4], c_face
            if anim_idx == 4: return _xform_slot(form_name, "trunks_intro_ssj", f_idx, switch_at=2)
            if anim_idx == 5:
                # s544: Kneeling / crouching down beside Future Gohan (south)
                return form_name, ("idle_0", "crouch_0", "crouch_1", "crouch_2")[f_idx % 4], "south"
        elif block_pos == 2:
            if anim_idx == 0:
                # s545: Standing / breathing / talking cutscene idle (1-dir south)
                return form_name, ("idle_0", "idle_1", "idle_0", "idle_1")[f_idx % 4], "south"
            if anim_idx == 1:
                # s546: 4-direction sprint/running animation.
                return form_name, _RUN_SEQ[f_idx % 4], c_face

    elif form_name == "piccolo_cape":
        if block_pos == 0:
            if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
            if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], c_face
            if anim_idx == 2: return form_name, _HURT_SEQ[f_idx % 4], c_face
            if anim_idx == 3: return _ko_slot(form_name, d_idx, f_idx)
            if anim_idx == 4: return form_name, _EXERT_SEQ[f_idx % 4], c_face
            if anim_idx == 5: return form_name, _BLAST_SEQ[f_idx % 3], c_face
            if anim_idx == 6: return form_name, _PUNCH_R_SEQ[f_idx % 4], c_face
            if anim_idx == 7: return form_name, _PUNCH_L_SEQ[f_idx % 4], c_face
            if anim_idx == 8: return form_name, _KICK_SEQ[f_idx % 4], c_face
            if anim_idx == 9:
                # s398: Throwing off weighted cape -> piccolo_nocape on f3
                return _xform_slot(form_name, "piccolo_nocape", f_idx, switch_at=3)
        elif block_pos == 1:
            if anim_idx == 0: return form_name, _FLY_SEQ[f_idx % 4], c_face
            if anim_idx == 1: return form_name, _RUN_SEQ[f_idx % 4], c_face
            if anim_idx == 2: return _fidget_5(form_name, f_idx)
        elif block_pos == 2 and anim_idx == 0:
            return form_name, _PIC_SPIN_KICK[f_idx % 7], c_face
        elif block_pos == 3:
            if anim_idx == 0: return form_name, _PIC_BEAM_CANNON[f_idx % 7], c_face
            if anim_idx == 1: return form_name, _PIC_REGEN[f_idx % 7], "south"
            if anim_idx == 2: return form_name, _FLY_SEQ[f_idx % 4], diag_face

    elif form_name == "piccolo_nocape":
        if block_pos == 0:
            if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
            if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], c_face
            if anim_idx == 2: return form_name, _HURT_SEQ[f_idx % 4], c_face
            if anim_idx == 3: return _ko_slot(form_name, d_idx, f_idx)
            if anim_idx == 4: return form_name, _EXERT_SEQ[f_idx % 4], c_face
            if anim_idx == 5: return form_name, _BLAST_SEQ[f_idx % 3], c_face
            if anim_idx == 6: return form_name, _PUNCH_R_SEQ[f_idx % 4], c_face
            if anim_idx == 7: return form_name, _PUNCH_L_SEQ[f_idx % 4], c_face
            if anim_idx == 8: return form_name, _KICK_SEQ[f_idx % 4], c_face
        elif block_pos == 1:
            if anim_idx == 0: return form_name, _FLY_SEQ[f_idx % 4], c_face
            if anim_idx == 1: return form_name, _RUN_SEQ[f_idx % 4], c_face
        elif block_pos == 2 and anim_idx == 0:
            return form_name, _PIC_SPIN_KICK[f_idx % 7], c_face
        elif block_pos == 3:
            if anim_idx == 0: return form_name, _PIC_BEAM_CANNON[f_idx % 7], c_face
            if anim_idx == 1: return form_name, _PIC_REGEN[f_idx % 7], "south"
            if anim_idx == 2: return form_name, _FLY_SEQ[f_idx % 4], diag_face
            if anim_idx == 3:
                # s421: Re-equipping weighted cape facing east
                return "piccolo_cape", ("cape_on_0", "cape_on_1", "cape_on_2", "idle_0")[f_idx % 4], "east"
            if anim_idx == 4: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face

    elif form_name == "goku_ssj":
        if block_pos == 0:
            if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
            if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], c_face
            if anim_idx == 2: return form_name, _HURT_SEQ[f_idx % 4], c_face
            if anim_idx == 3: return _ko_slot(form_name, d_idx, f_idx)
            if anim_idx == 4: return form_name, _EXERT_SEQ[f_idx % 4], c_face
            if anim_idx == 5: return form_name, _BLAST_SEQ[f_idx % 3], c_face
            if anim_idx == 6: return form_name, _PUNCH_R_SEQ[f_idx % 4], c_face
            if anim_idx == 7: return form_name, _PUNCH_L_SEQ[f_idx % 4], c_face
            if anim_idx == 8: return form_name, _KICK_SEQ[f_idx % 4], c_face
        elif block_pos == 1 and anim_idx == 0:
            # s300: Alternate KO collapse (SSJ to base on floor).
            return _ko_slot(form_name, d_idx, f_idx)
        elif block_pos == 2:
            if anim_idx == 0: return form_name, _FLY_SEQ[f_idx % 4], c_face
            if anim_idx == 1: return form_name, _RUN_SEQ[f_idx % 4], c_face
        elif block_pos == 3 and anim_idx == 0:
            return form_name, _GOKU_IT_WARP[f_idx % 7], c_face
        elif block_pos == 4:
            if anim_idx == 0: return form_name, _GOKU_KAMEHAMEHA[f_idx % 7], c_face
            if anim_idx == 1: return form_name, _GOKU_SOLAR_FLARE[f_idx % 7], c_face
            if anim_idx == 2: return form_name, _FLY_SEQ[f_idx % 4], diag_face
            if anim_idx == 3: return _xform_slot(form_name, "goku_base", f_idx, switch_at=2, revert=True)

    # =========================================================================
    # 2. STANDARD PLAYABLE HERO FORMS (Gohan, Goku Base, Trunks, Vegeta)
    # =========================================================================
    if block_pos == 0:
        if anim_idx == 0: return form_name, ("idle_0", "idle_1")[f_idx % 2], c_face
        if anim_idx == 1: return form_name, _WALK_SEQ[f_idx % 4], c_face
        if anim_idx == 2: return form_name, _HURT_SEQ[f_idx % 4], c_face
        if anim_idx == 3: return _ko_slot(form_name, d_idx, f_idx, east_first=(form_name == "vegeta_ssj"))
        if anim_idx == 4: return form_name, _EXERT_SEQ[f_idx % 4], c_face
        if anim_idx == 5: return form_name, _BLAST_SEQ[f_idx % 3], c_face
        if anim_idx == 6: return form_name, _PUNCH_R_SEQ[f_idx % 4], c_face
        if anim_idx == 7: return form_name, _PUNCH_L_SEQ[f_idx % 4], c_face
        if anim_idx == 8: return form_name, _KICK_SEQ[f_idx % 4], c_face
        if anim_idx == 9:
            # Exact per-form transformation target verified against 2D sprites:
            xform_target = {
                "gohan_gi_base":      "gohan_gi_base",      # s192 stays black-haired!
                "gohan_armor_base":   "gohan_armor_ssj",    # s227 base -> SSJ1
                "gohan_armor_ssj":    "gohan_armor_ssj2",   # s267 SSJ1 -> SSJ2!
                "goku_base":          "goku_ssj",           # s283 base -> SSJ
                "trunks_jacket_base": "trunks_jacket_ssj",  # s479 base -> SSJ
                "trunks_armor_base":  "trunks_armor_ssj",   # s498 base -> SSJ
                "vegeta_base":        "vegeta_ssj",         # s558 base -> SSJ
            }[form_name]
            return _xform_slot(form_name, xform_target, f_idx, switch_at=2)

    if block_pos == 1:
        # Exception: gohan_armor_ssj2 has NO cardinal fly set; b1 a0 (s255) IS RUN!
        if form_name == "gohan_armor_ssj2" and anim_idx == 0:
            return form_name, _RUN_SEQ[f_idx % 4], c_face
        if anim_idx == 0: return form_name, _FLY_SEQ[f_idx % 4], c_face
        if anim_idx == 1: return form_name, _RUN_SEQ[f_idx % 4], c_face
        if anim_idx == 2 and n_frames == 5: return _fidget_5(form_name, f_idx)

    # Diagonal flight & 7-frame signature specials for remaining blocks (bpos 2..4)
    if form_name == "gohan_armor_pad":
        if block_pos == 2 and anim_idx == 0:
            return form_name, _FLY_SEQ[f_idx % 4], diag_face

    elif form_name in ("gohan_gi_base", "gohan_armor_base", "gohan_armor_ssj", "gohan_armor_ssj2"):
        if block_pos == 2 and anim_idx == 0:
            return form_name, _GOHAN_FLIP_KICK[f_idx % 7], c_face
        if block_pos == 3 and anim_idx == 0:
            return form_name, _GOHAN_MASENKO[f_idx % 7], c_face
        if block_pos == 4:
            if anim_idx == 0: return form_name, _FLY_SEQ[f_idx % 4], diag_face
            if anim_idx == 1 and form_name == "gohan_armor_ssj":
                return _xform_slot(form_name, "gohan_armor_base", f_idx, switch_at=2, revert=True)

    elif form_name == "goku_base":
        if block_pos == 2 and anim_idx == 0:
            return form_name, _GOKU_IT_WARP[f_idx % 7], c_face
        if block_pos == 3:
            if anim_idx == 0: return form_name, _GOKU_KAMEHAMEHA[f_idx % 7], c_face
            if anim_idx == 1: return form_name, _GOKU_SOLAR_FLARE[f_idx % 7], c_face
            if anim_idx == 2: return form_name, _FLY_SEQ[f_idx % 4], diag_face

    elif form_name in ("trunks_jacket_base", "trunks_armor_base", "trunks_armor_ssj", "trunks_jacket_ssj"):
        if block_pos == 2 and anim_idx == 0:
            return form_name, _TRUNKS_OVERHEAD[f_idx % 7], c_face
        if block_pos == 3 and anim_idx == 0:
            # Jacket SSJ repeats animation 6, holding the last punch for four slots.
            if form_name == "trunks_jacket_ssj":
                return form_name, _PUNCH_R_SEQ[min(f_idx, 3)], c_face
            return form_name, _TRUNKS_SWEEP[f_idx % 7], c_face
        if block_pos == 4:
            if anim_idx == 0: return form_name, _FLY_SEQ[f_idx % 4], diag_face
            if anim_idx == 1 and form_name == "trunks_armor_ssj":
                return _xform_slot(form_name, "trunks_armor_base", f_idx, switch_at=2, revert=True)
            if anim_idx == 1 and form_name == "trunks_jacket_ssj":
                return _xform_slot(form_name, "trunks_jacket_base", f_idx, switch_at=2, revert=True)

    elif form_name in ("vegeta_base", "vegeta_ssj"):
        if block_pos == 2 and anim_idx == 0:
            return form_name, _VEGETA_SMASH[f_idx % 7], c_face
        if block_pos == 3 and anim_idx == 0:
            return form_name, _VEGETA_BIG_BANG[f_idx % 7], c_face
        if block_pos == 4:
            if anim_idx == 0: return form_name, _FLY_SEQ[f_idx % 4], diag_face
            if anim_idx == 1 and form_name == "vegeta_ssj":
                return _xform_slot(form_name, "vegeta_base", f_idx, switch_at=2, revert=True)

    raise ValueError(
        f"Unmapped ROM animation slot: form={form_name} bpos={block_pos} "
        f"anim={anim_idx} dir={d_idx} frame={f_idx}/{n_frames}"
    )
