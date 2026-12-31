#!/usr/bin/env python3
"""ROM CharacterDef-to-3D mapping for NPCs, enemies, bosses, robots, wildlife, and FX.

Discovers tables structurally via rom_sprites for ALFE/ALFP parity and emits
both canonical actor entries and LUT-remapped sprite fallback signatures.
"""
import os
import sys

_CHARS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(_CHARS_DIR), "lib"))
sys.path.insert(0, _CHARS_DIR)
import numpy as np  # noqa: E402
import rom_sprites as rs  # noqa: E402
from npc_vox import (  # noqa: E402
    android_16, android_17, android_18, android_19, android_20, announcer, bear_merc, bird, boar,
    boys, bulma_coat, butterfly, cat_orange, cell_imperfect, cell_jr, cell_perfect, cell_semi,
    chiaotzu, chichi, cobra, cooler_poses, cop, cyborg_guard, dende, dog_fluffy, dr_brief,
    eggbot, frieza, general_tao, girls_bob, girls_long, gunner, hawk, hercule, kami, king_cold,
    korin, krillin, ladybug, marron, mayor_dog, men_casual, men_chubby, men_mustache, mr_popo,
    mrs_briefs, namekian_villager, ninja, old_men, old_woman, oolong, pterodactyl, puar, roshi,
    sabretooth, scientist, scorpion, squirrel, tien, tiger_bandit, trex, triceratops_boss,
    turtle, wolf, woman_teal, women_ponytail, yajirobe, yamcha,
)
from npc_vox.creature_engine import CREATURE_SPECS  # noqa: E402
from npc_vox.projectile_engine import PROJECTILE_SPECS  # noqa: E402
from npc_vox.robot_engine import ROBOT_SPECS  # noqa: E402
from playable_vox.characters import CHAR_SPECS as HERO_SPECS  # noqa: E402
from playable_vox.engine import is_valid_pose as _is_valid_hero_pose  # noqa: E402

CARDINAL_FACINGS = ("south", "north", "west", "east")

PLAYABLE_CIDS = set(range(53, 63)) | {103, 104} | set(range(128, 136)) | set(range(137, 141))

PLAYABLE_CID_FORMS = {
    53:  "gohan_gi_base",
    54:  "gohan_future_ssj",
    55:  "gohan_armor_pad",
    56:  "gohan_armor_base",
    57:  "gohan_overalls",
    58:  "gohan_armor_ssj2",
    59:  "gohan_armor_ssj",
    60:  "goku_base",
    61:  "goku_ssj",
    62:  "goku_yardrat",
    103: "piccolo_cape",
    104: "piccolo_nocape",
    128: "trunks_jacket_base",
    129: "trunks_armor_base",
    130: "trunks_armor_ssj",
    131: "trunks_long_jacket",
    132: "trunks_armor_base",
    133: "trunks_armor_ssj",
    134: "trunks_jacket_ssj",
    135: "trunks_intro_base",
    137: "vegeta_base",
    138: "vegeta_base",
    139: "vegeta_ssj",
    140: "vegeta_ssj",
}


def _cyc(base):
    return ("cycle4", base)


def _lst(*poses):
    return ("list", list(poses))


def _directional(*sequences):
    """Frame lists in CharacterDef order for actions that change with direction."""
    assert len(sequences) == len(CARDINAL_FACINGS)
    return ("directional", sequences)


def _ovr_char(kind, char_name, rule):
    """Per-animation override switching to a different char/kind (e.g. Hercule halo/dizzy, Korin a4)."""
    return ("char_rule", kind, char_name, rule)


# Match a dedicated sculpt by the resolved model folder, including cutscene
# variants. Several CharacterDefs can share the same sculpt with different moves.
MODEL_FAMILIES = {
    "android_17": android_17,
    "android_18": android_18,
    "android_19": android_19,
    "android_20_brain": android_20,
    "android_20_hat": android_20,
    "announcer": announcer,
    "bear_merc": bear_merc,
    "bear_merc_blue": bear_merc,
    "bear_merc_red": bear_merc,
    "bird": bird,
    "boar": boar,
    "boar_grey": boar,
    "boy_brown": boys,
    "boy_red": boys,
    "bulma_coat": bulma_coat,
    "butterfly": butterfly,
    "cat_orange": cat_orange,
    "cell_bloated": cell_semi,
    "cell_imperfect": cell_imperfect,
    "cell_jr": cell_jr,
    "cell_perfect": cell_perfect,
    "cell_semi": cell_semi,
    "chiaotzu": chiaotzu,
    "chichi": chichi,
    "cobra_blue": cobra,
    "cobra_gold": cobra,
    "cobra_green": cobra,
    "cobra_purple": cobra,
    "cobra_red": cobra,
    "cop": cop,
    "cyborg_cyan": cyborg_guard,
    "cyborg_lime": cyborg_guard,
    "dende": dende,
    "dog_fluffy": dog_fluffy,
    "dr_brief": dr_brief,
    "eggbot_blue": eggbot,
    "eggbot_gold": eggbot,
    "eggbot_green": eggbot,
    "eggbot_red": eggbot,
    "frieza_final": frieza,
    "general_tao": general_tao,
    "girl_bob_blonde": girls_bob,
    "girl_bob_red": girls_bob,
    "girl_brown": girls_long,
    "girl_pink": girls_long,
    "gunner": gunner,
    "gunner_blue": gunner,
    "gunner_green": gunner,
    "hawk": hawk,
    "hawk_gold": hawk,
    "hawk_red": hawk,
    "hercule": hercule,
    "hercule_halo": hercule,
    "kami": kami,
    "king_cold": king_cold,
    "korin": korin,
    "krillin": krillin,
    "ladybug_blue": ladybug,
    "ladybug_green": ladybug,
    "ladybug_red": ladybug,
    "man_blonde_green": men_casual,
    "man_blue_green": men_casual,
    "man_chubby_blonde": men_chubby,
    "man_chubby_orange": men_chubby,
    "man_mustache_green": men_mustache,
    "man_mustache_yellow": men_mustache,
    "man_white_grey": men_casual,
    "marron": marron,
    "mayor_dog": mayor_dog,
    "mecha_frieza": frieza,
    "mr_popo": mr_popo,
    "mrs_briefs": mrs_briefs,
    "namekian_villager": namekian_villager,
    "ninja": ninja,
    "ninja_gold": ninja,
    "ninja_red": ninja,
    "old_man_blue": old_men,
    "old_man_red": old_men,
    "old_woman": old_woman,
    "oolong": oolong,
    "pterodactyl": pterodactyl,
    "pterodactyl_red": pterodactyl,
    "puar": puar,
    "roshi": roshi,
    "sabretooth": sabretooth,
    "sabretooth_red": sabretooth,
    "sabretooth_silver": sabretooth,
    "scientist": scientist,
    "scorpion": scorpion,
    "scorpion_red": scorpion,
    "scorpion_silver": scorpion,
    "squirrel": squirrel,
    "tien": tien,
    "tiger_bandit": tiger_bandit,
    "tiger_bandit_purple": tiger_bandit,
    "tiger_bandit_red": tiger_bandit,
    "trex": trex,
    "trex_blue": trex,
    "trex_grey": trex,
    "triceratops_boss": triceratops_boss,
    "turtle": turtle,
    "wolf": wolf,
    "wolf_gold": wolf,
    "wolf_grey": wolf,
    "wolf_white": wolf,
    "woman_ponytail_green": women_ponytail,
    "woman_ponytail_purple": women_ponytail,
    "woman_teal": woman_teal,
    "yajirobe": yajirobe,
    "yamcha": yamcha,
}


def _moves(animations, directions=None, borrowed=None):
    """Rules from a family module; `borrowed` binds an animation to another folder's poses,
    given as one sequence or as four, one per direction."""
    rules = {a: _lst(*names) for a, names in animations.items()}
    for anim, sequences in (directions or {}).items():
        rules[anim] = _directional(*sequences)
    for anim, (kind, char_name, names) in (borrowed or {}).items():
        rule = _lst(*names) if isinstance(names[0], str) else _directional(*names)
        rules[anim] = _ovr_char(kind, char_name, rule)
    return rules


DEFAULT_ANIM_RULES = {
    0:  _lst("idle_0", "idle_1"),
    1:  _cyc("walk"),
    2:  _cyc("hurt"),
    3:  _lst("hurt_0", "ko_0", "ko_1", "ko_2"),
    4:  _cyc("talk"),
    5:  _lst("ki_blast_0", "ki_blast_1", "ki_blast_2"),
    6:  _cyc("punch_r"),
    7:  _cyc("punch_l"),
    8:  _cyc("kick"),
    12: _cyc("fly"),
}

# Canonical ROM CharacterDef cid (7..156, excluding PLAYABLE_CIDS) -> (kind, char_name, anim_overrides)
ROM_CHAR_SPECS = {
    7:   ("creature", "alligator", {6: _cyc("bite")}),
    8:   ("humanoid", "android_16", {
        **{a: _lst(*names) for a, names in android_16.ANIMATIONS.items()},
        3: _directional(*([android_16.ANIMATIONS[3]] * 3), tuple(n + "_mirror" for n in android_16.ANIMATIONS[3])),
        6: _directional(android_16.ANIMATIONS[6], android_16.ANIMATIONS[6], android_16.HOOK, android_16.HOOK),
    }),
    9:   ("humanoid", "android_17", _moves(android_17.ANIMATIONS, android_17.DIRECTIONS)),
    10:  ("humanoid", "android_17", _moves(android_17.REMOTE)),
    11:  ("humanoid", "android_18", _moves(android_18.ANIMATIONS, android_18.DIRECTIONS)),
    12:  ("humanoid", "android_19", _moves(android_19.ANIMATIONS, android_19.DIRECTIONS)),
    13:  ("humanoid", "android_20_hat", _moves(*android_20.BY_CID[13])),
    14:  ("humanoid", "android_20_brain", _moves(*android_20.BY_CID[14])),
    15:  ("humanoid", "android_20_brain", _moves(*android_20.BY_CID[15])),
    16:  ("humanoid", "announcer", _moves(announcer.ANIMATIONS, announcer.DIRECTIONS)),
    17:  ("humanoid", "tiger_bandit", _moves(tiger_bandit.ANIMATIONS, tiger_bandit.DIRECTIONS)),
    18:  ("humanoid", "tiger_bandit_purple", _moves(tiger_bandit.ANIMATIONS, tiger_bandit.DIRECTIONS)),
    19:  ("humanoid", "tiger_bandit_red", _moves(tiger_bandit.ANIMATIONS, tiger_bandit.DIRECTIONS)),
    20:  ("creature", "bird", _moves(bird.ANIMATIONS, bird.DIRECTIONS)),
    21:  ("humanoid", "boy_brown", _moves(boys.ANIMATIONS, boys.DIRECTIONS)),
    22:  ("humanoid", "boy_red", _moves(boys.ANIMATIONS, boys.DIRECTIONS)),
    23:  ("humanoid", "bulma_coat", _moves(*bulma_coat.BY_CID[23])),
    24:  ("humanoid", "bulma_coat", _moves(*bulma_coat.BY_CID[24])),
    25:  ("creature", "butterfly", _moves(butterfly.ANIMATIONS, butterfly.DIRECTIONS)),
    26:  ("creature", "cat_orange", _moves(cat_orange.ANIMATIONS, cat_orange.DIRECTIONS)),
    27:  ("boss",     "cell_bloated", _moves(*cell_semi.BY_CID[27])),
    28:  ("boss",     "cell_imperfect", _moves(cell_imperfect.ANIMATIONS, cell_imperfect.DIRECTIONS)),
    29:  ("boss",     "cell_semi", _moves(*cell_semi.BY_CID[29])),
    30:  ("boss",     "cell_perfect", _moves(cell_perfect.ANIMATIONS, cell_perfect.DIRECTIONS)),
    31:  ("boss",     "cell_jr", _moves(cell_jr.ANIMATIONS, cell_jr.DIRECTIONS)),
    # Chiaotzu's move anim glides upright with trailing legs and a 1 px bob, never flat flight.
    32:  ("humanoid", "chiaotzu", _moves(chiaotzu.ANIMATIONS, chiaotzu.DIRECTIONS)),
    33:  ("humanoid", "chichi", _moves(chichi.ANIMATIONS, chichi.DIRECTIONS)),
    34:  ("boss", "cooler", {
        a: _directional(*sequences) for a, sequences in cooler_poses.DIRECTIONS.items()
    }),
    35:  ("humanoid", "cop", _moves(cop.ANIMATIONS, cop.DIRECTIONS)),
    36:  ("humanoid", "dende", _moves(dende.ANIMATIONS, dende.DIRECTIONS)),
    37:  ("robot",    "destroyer_red", {}),
    38:  ("robot",    "destroyer_gold", {}),
    39:  ("robot",    "destroyer_green", {}),
    40:  ("creature", "dog_fluffy", _moves(dog_fluffy.ANIMATIONS, dog_fluffy.DIRECTIONS)),
    41:  ("humanoid", "dr_brief", _moves(dr_brief.ANIMATIONS, dr_brief.DIRECTIONS)),
    42:  ("robot",    "punching_bag", {0: _lst("idle_0", "idle_0"), 2: _lst("swing_l", "idle_0", "swing_r", "idle_0")}),
    43:  ("creature", "dino_egg", {3: _lst("hatch_0", "hatch_1", "hatch_2", "hatch_3")}),
    44:  ("robot",    "eggbot_red", _moves(eggbot.ANIMATIONS, eggbot.DIRECTIONS)),
    45:  ("robot",    "eggbot_blue", _moves(eggbot.ANIMATIONS, eggbot.DIRECTIONS)),
    46:  ("robot",    "eggbot_gold", _moves(eggbot.ANIMATIONS, eggbot.DIRECTIONS)),
    47:  ("robot",    "eggbot_green", _moves(eggbot.ANIMATIONS, eggbot.DIRECTIONS)),
    48:  ("boss",     "frieza_final", _moves(*frieza.BY_CID[48])),
    49:  ("boss",     "mecha_frieza", _moves(*frieza.BY_CID[49])),
    50:  ("humanoid", "general_tao", _moves(general_tao.ANIMATIONS, general_tao.DIRECTIONS)),
    51:  ("humanoid", "girl_brown", _moves(girls_long.ANIMATIONS, girls_long.DIRECTIONS)),
    52:  ("humanoid", "girl_pink", _moves(girls_long.ANIMATIONS, girls_long.DIRECTIONS)),
    63:  ("creature", "hawk", _moves(hawk.ANIMATIONS, hawk.DIRECTIONS)),
    64:  ("creature", "hawk_gold", _moves(hawk.ANIMATIONS, hawk.DIRECTIONS)),
    65:  ("creature", "hawk_red", _moves(hawk.ANIMATIONS, hawk.DIRECTIONS)),
    66:  ("humanoid", "cyborg_cyan", _moves(*cyborg_guard.BY_CID[66])),
    67:  ("humanoid", "cyborg_lime", _moves(*cyborg_guard.BY_CID[67])),
    68:  ("humanoid", "cyborg_cyan", _moves(*cyborg_guard.BY_CID[68])),
    69:  ("humanoid", "cyborg_lime", _moves(*cyborg_guard.BY_CID[69])),
    70:  ("humanoid", "cyborg_cyan", _moves(*cyborg_guard.BY_CID[70])),
    71:  ("humanoid", "cyborg_lime", _moves(*cyborg_guard.BY_CID[71])),
    72:  ("humanoid", "hercule", _moves(*hercule.BY_CID[72])),
    73:  ("humanoid", "kami", _moves(kami.ANIMATIONS, kami.DIRECTIONS)),
    74:  ("boss",     "king_cold", _moves(king_cold.ANIMATIONS, king_cold.DIRECTIONS)),
    75:  ("creature", "korin", _moves(*korin.BY_CID[75])),
    76:  ("humanoid", "krillin", _moves(krillin.ANIMATIONS, krillin.DIRECTIONS)),
    77:  ("robot",    "ladybug_red", _moves(ladybug.ANIMATIONS, ladybug.DIRECTIONS)),
    78:  ("robot",    "ladybug_blue", _moves(ladybug.ANIMATIONS, ladybug.DIRECTIONS)),
    79:  ("robot",    "ladybug_green", _moves(ladybug.ANIMATIONS, ladybug.DIRECTIONS)),
    80:  ("humanoid", "man_blue_green", _moves(men_casual.ANIMATIONS, men_casual.DIRECTIONS)),
    81:  ("humanoid", "man_white_grey", _moves(men_casual.ANIMATIONS, men_casual.DIRECTIONS)),
    82:  ("humanoid", "man_blonde_green", _moves(men_casual.ANIMATIONS, men_casual.DIRECTIONS)),
    83:  ("humanoid", "man_chubby_blonde", _moves(men_chubby.ANIMATIONS, men_chubby.DIRECTIONS)),
    84:  ("humanoid", "man_chubby_orange", _moves(men_chubby.ANIMATIONS, men_chubby.DIRECTIONS)),
    85:  ("humanoid", "man_mustache_green", _moves(men_mustache.ANIMATIONS, men_mustache.DIRECTIONS)),
    86:  ("humanoid", "man_mustache_yellow", _moves(men_mustache.ANIMATIONS, men_mustache.DIRECTIONS)),
    87:  ("humanoid", "marron", _moves(marron.ANIMATIONS, marron.DIRECTIONS)),
    88:  ("humanoid", "roshi", _moves(roshi.ANIMATIONS, roshi.DIRECTIONS)),
    89:  ("humanoid", "mayor_dog", _moves(mayor_dog.ANIMATIONS, mayor_dog.DIRECTIONS)),
    90:  ("humanoid", "bear_merc", _moves({}, bear_merc.DIRECTIONS)),
    91:  ("humanoid", "bear_merc_blue", _moves({}, bear_merc.DIRECTIONS)),
    92:  ("humanoid", "bear_merc_red", _moves({}, bear_merc.DIRECTIONS)),
    93:  ("humanoid", "mr_popo", _moves(mr_popo.ANIMATIONS, mr_popo.DIRECTIONS)),
    94:  ("humanoid", "mrs_briefs", _moves(mrs_briefs.ANIMATIONS, mrs_briefs.DIRECTIONS)),
    95:  ("humanoid", "namekian_villager", _moves(namekian_villager.ANIMATIONS, namekian_villager.DIRECTIONS)),
    96:  ("humanoid", "ninja", _moves(ninja.ANIMATIONS, ninja.DIRECTIONS)),
    97:  ("humanoid", "ninja_gold", _moves(ninja.ANIMATIONS, ninja.DIRECTIONS)),
    98:  ("humanoid", "ninja_red", _moves(ninja.ANIMATIONS, ninja.DIRECTIONS)),
    99:  ("humanoid", "old_man_blue", _moves(old_men.ANIMATIONS, old_men.DIRECTIONS)),
    100: ("humanoid", "old_man_red", _moves(old_men.ANIMATIONS, old_men.DIRECTIONS)),
    101: ("humanoid", "old_woman", _moves(old_woman.ANIMATIONS, old_woman.DIRECTIONS)),
    102: ("humanoid", "oolong", _moves(oolong.ANIMATIONS, oolong.DIRECTIONS)),
    105: ("creature", "pterodactyl", _moves(pterodactyl.ANIMATIONS, pterodactyl.DIRECTIONS)),
    106: ("creature", "pterodactyl_red", _moves(pterodactyl.ANIMATIONS, pterodactyl.DIRECTIONS)),
    107: ("creature", "puar", _moves(puar.ANIMATIONS, puar.DIRECTIONS)),
    108: ("creature", "sabretooth", _moves(sabretooth.ANIMATIONS, sabretooth.DIRECTIONS)),
    109: ("creature", "sabretooth_silver", _moves(sabretooth.ANIMATIONS, sabretooth.DIRECTIONS)),
    110: ("creature", "sabretooth_red", _moves(sabretooth.ANIMATIONS, sabretooth.DIRECTIONS)),
    111: ("humanoid", "scientist", _moves(scientist.ANIMATIONS, scientist.DIRECTIONS)),
    112: ("creature", "scorpion", _moves(scorpion.ANIMATIONS, scorpion.DIRECTIONS)),
    113: ("creature", "scorpion_red", _moves(scorpion.ANIMATIONS, scorpion.DIRECTIONS)),
    114: ("creature", "scorpion_silver", _moves(scorpion.ANIMATIONS, scorpion.DIRECTIONS)),
    115: ("creature", "cobra_purple", _moves(cobra.ANIMATIONS, cobra.DIRECTIONS)),
    116: ("creature", "cobra_blue", _moves(cobra.ANIMATIONS, cobra.DIRECTIONS)),
    117: ("creature", "cobra_gold", _moves(cobra.ANIMATIONS, cobra.DIRECTIONS)),
    118: ("creature", "cobra_green", _moves(cobra.ANIMATIONS, cobra.DIRECTIONS)),
    119: ("creature", "cobra_red", _moves(cobra.ANIMATIONS, cobra.DIRECTIONS)),
    120: ("creature", "squirrel", _moves(squirrel.ANIMATIONS, squirrel.DIRECTIONS)),
    121: ("humanoid", "tien", _moves(tien.ANIMATIONS, tien.DIRECTIONS)),
    122: ("creature", "trex", _moves(trex.ANIMATIONS, trex.DIRECTIONS)),
    123: ("creature", "trex_grey", _moves(trex.ANIMATIONS, trex.DIRECTIONS)),
    124: ("creature", "trex_blue", _moves(trex.ANIMATIONS, trex.DIRECTIONS)),
    125: ("creature", "triceratops_juv", {6: _cyc("charge")}),
    126: ("creature", "triceratops_juv", {6: _cyc("charge")}),
    127: ("creature", "triceratops_boss", _moves(triceratops_boss.ANIMATIONS, triceratops_boss.DIRECTIONS)),
    136: ("creature", "turtle", _moves(turtle.ANIMATIONS)),
    141: ("humanoid", "gunner", _moves(gunner.ANIMATIONS, gunner.DIRECTIONS)),
    142: ("humanoid", "gunner_blue", _moves(gunner.ANIMATIONS, gunner.DIRECTIONS)),
    143: ("humanoid", "gunner_green", _moves(gunner.ANIMATIONS, gunner.DIRECTIONS)),
    144: ("creature", "boar", _moves(boar.ANIMATIONS, boar.DIRECTIONS)),
    145: ("creature", "boar_grey", _moves(boar.ANIMATIONS, boar.DIRECTIONS)),
    146: ("creature", "wolf", _moves(wolf.ANIMATIONS, wolf.DIRECTIONS)),
    147: ("creature", "wolf_gold", _moves(wolf.ANIMATIONS, wolf.DIRECTIONS)),
    148: ("creature", "wolf_grey", _moves(wolf.ANIMATIONS, wolf.DIRECTIONS)),
    149: ("creature", "wolf_white", _moves(wolf.ANIMATIONS, wolf.DIRECTIONS)),
    150: ("humanoid", "woman_ponytail_green", _moves(women_ponytail.ANIMATIONS, women_ponytail.DIRECTIONS)),
    151: ("humanoid", "woman_ponytail_purple", _moves(women_ponytail.ANIMATIONS, women_ponytail.DIRECTIONS)),
    152: ("humanoid", "girl_bob_blonde", _moves(girls_bob.ANIMATIONS, girls_bob.DIRECTIONS)),
    153: ("humanoid", "girl_bob_red", _moves(girls_bob.ANIMATIONS, girls_bob.DIRECTIONS)),
    154: ("humanoid", "woman_teal", _moves(woman_teal.ANIMATIONS, woman_teal.DIRECTIONS)),
    155: ("humanoid", "yajirobe", _moves(yajirobe.ANIMATIONS, yajirobe.DIRECTIONS)),
    156: ("humanoid", "yamcha", _moves(yamcha.ANIMATIONS, yamcha.DIRECTIONS)),
}


def _pose_for_frame(pose_rule, frame_idx, direction=0):
    kind = pose_rule[0]
    if kind == "directional":
        return pose_rule[1][direction][frame_idx]
    if kind == "cycle4":
        base = pose_rule[1]
        if base in ("idle", "cheer", "cower", "talk", "startled"):
            return f"{base}_{frame_idx % 2}"
        return f"{base}_{frame_idx % 4}"
    poses = pose_rule[1]
    return poses[frame_idx] if frame_idx < len(poses) else poses[-1]


def _dir_key(pcs):
    return (pcs[0]["offset"], pcs[0]["hflip"]) if pcs else None


# Visually verified per-(cid, anim) facing overrides where the ROM art's actual
# orientation differs from _dir_facings()'s structural sharing heuristic.
_ANIM_FACING_OVERRIDES = {
    (8, 3):   ("south", "south", "south", "south"),
    (8, 4):   ("west", "west", "west", "east"),
    (10, 1):  ("west", "west", "west", "east"),
    (11, 4):  ("west", "west", "west", "east"),
    (14, 3):  ("south",) * 4,
    (15, 1):  ("west", "west", "west", "east"),
    (28, 10): ("north",) * 4,
    (54, 5):  ("north",) * 4,  # Future Gohan fires upward with his back to the camera.
    (77, 18): ("west",) * 4,  # The ladybug robots land in one west-facing profile.
    (78, 18): ("west",) * 4,
    (79, 18): ("west",) * 4,
    (127, 4): ("east", "east", "east", "west"),
}


def _dir_facings(anim_idx, ds, cid=None):
    """Derive 4 direction facings structurally from ROM piece offsets and hflip flags."""
    if (cid, anim_idx) in _ANIM_FACING_OVERRIDES:
        return _ANIM_FACING_OVERRIDES[(cid, anim_idx)]
    if anim_idx == 3 and len(ds) >= 4 and ds[3] and all(p["hflip"] for p in ds[3]) and _dir_key(ds[0]) == _dir_key(ds[1]):
        return ("west", "west", "west", "east")
    k0 = _dir_key(ds[0])
    return tuple("south" if (i == 0 or _dir_key(ds[i]) == k0) else CARDINAL_FACINGS[i] for i in range(4))


def _load_playable_sig_map(rom, pal):
    """Load audited playable sprite signature -> (char_name, pose_name, facing) from playable.ini."""
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
    ini_path = os.path.join(repo_root, "assets", "packs", "characters", "playable.ini")
    if os.path.exists(ini_path):
        sig_map = {}
        with open(ini_path) as f:
            for line in f:
                if not line.startswith("sprite "):
                    continue
                parts = line.split()
                sig = int(parts[1], 16)
                kv = dict(p.split("=", 1) for p in parts[2:] if "=" in p)
                rel = kv.get("model", "")
                if rel.startswith("models/characters/playable/") and rel.endswith(".vox"):
                    sub = rel[len("models/characters/playable/"):-4]
                    ch, pose = sub.split("/", 1)
                    sig_map[sig] = (ch, pose, kv.get("facing", "south"))
        if sig_map:
            return sig_map
    # Standalone fallback if playable.ini hasn't been written yet
    from playable_vox.mapping import PLAYABLE_ROM_BLOCKS, map_rom_frame
    sets4 = rs.find_sets(rom, min_pieces=4)
    chars = rs.find_characters(rom, sets4)
    out = {}
    for form_name, ds in PLAYABLE_ROM_BLOCKS:
        for bpos, di in enumerate(ds):
            for g_idx, grp in enumerate(chars[di]["anims"]):
                for d_idx, (si, k, n) in enumerate(grp):
                    for f_idx, p in enumerate(sets4[si][k:k + n]):
                        if p["semi"]:
                            continue
                        sig = rs.signature(rs.piece_rgba(p, p["data"], pal), p["w"], p["h"])
                        if sig not in out:
                            out[sig] = map_rom_frame(form_name, bpos, g_idx, d_idx, f_idx, n)
    return out


def _mean_rgb_cov(p, pal):
    rg = np.frombuffer(rs.piece_rgba(p, p["data"], pal), dtype=np.uint8).reshape(p["h"], p["w"], 4)
    mask = rg[:, :, 3] > 0
    cov = float(mask.mean())
    if not mask.any():
        return (0.0, 0.0, 0.0), 0.0
    nz = rg[mask]
    return (float(nz[:, 0].mean()), float(nz[:, 1].mean()), float(nz[:, 2].mean())), cov


def _classify_raw_table(run, pal):
    """Identify raw projectile/weapon/FX table structurally (independent of ROM table order)."""
    n = len(run)
    if n == 17:
        return 0
    if n == 6:
        return 10
    if n == 8:
        return 3
    if n == 10:
        return 18
    if n == 12:
        return 16
    if n == 16:
        return 8
    if n == 24:
        return 4
    if n == 28:
        return 14
    (r0, g0, b0), _ = _mean_rgb_cov(run[0], pal)
    if n == 32:
        return 12 if b0 > r0 else 28
    if n == 2:
        if run[0]["w"] == 16:
            return 13
        return 19 if b0 > r0 else 20
    if n == 3:
        if run[1]["w"] == 32:
            return 2
        if run[0]["w"] == 16:
            return 22
        if r0 > b0:
            return 6
        return 7 if g0 > 220.0 else 11
    if n == 4:
        w0, h0 = run[0]["w"], run[0]["h"]
        w1 = run[1]["w"]
        if (w0, h0) == (32, 16):
            return 5
        if (w0, h0) == (8, 8):
            return 9
        if w1 == 16:
            return 17
        _, cov1 = _mean_rgb_cov(run[1], pal)
        if cov1 < 0.16:
            return 15
        if abs(r0 - b0) < 20.0 and r0 > 190.0:
            return 21
        if r0 < 245.0:
            return 1
        fl = (run[0]["hflip"], run[0]["vflip"], run[3]["hflip"], run[3]["vflip"])
        return {
            (False, False, False, True): 23,
            (False, True, False, False): 24,
            (False, False, True, False): 25,
            (True, False, False, False): 26,
        }[fl]
    raise ValueError(f"Unrecognized raw table shape len={n}")


def _map_raw_table(ti, run_len):
    """Return list of (proj_name, frame_name, facing) for classified projectile table ti."""
    out = []
    if ti == 0:
        for k in range(run_len):
            out.append(("ki_blast", "spark" if k == 16 else f"f{k % 4}", "south" if k == 16 else CARDINAL_FACINGS[k // 4]))
        return out
    if ti == 1:
        return [("explosion_fire", f"f{k}", "south") for k in range(run_len)]
    if ti == 2:
        return [("explosion_gold", f"f{k}", "south") for k in range(run_len)]
    if ti == 3:
        spec = [
            ("flame_dart", "f0", "south"), ("flame_jet", "f0", "south"), ("flame_jet", "f1", "south"),
            ("flame_dart", "f0", "north"), ("flame_jet", "f0", "north"), ("flame_jet", "f1", "north"),
            ("flame_dart", "f0", "west"), ("flame_dart", "f0", "east"),
        ]
        return spec[:run_len]
    if ti == 4:
        dirs = ("wsw", "ese", "wnw", "ene", "ssw", "nnw", "sse", "nne")
        for k in range(run_len):
            d = dirs[k // 3]
            sub = k % 3
            if sub == 0:
                out.append(("flame_dart_diag", d, "south"))
            else:
                out.append(("flame_comet_diag", f"{d}_{sub - 1}", "south"))
        return out
    if ti == 5:
        return [("aura_ring", f"f{k}", "south") for k in range(run_len)]
    if ti in (6, 27):
        return [("orb_gold", f"f{k}", "south") for k in range(run_len)]
    if ti == 7:
        return [("orb_cyan", f"f{k}", "south") for k in range(run_len)]
    if ti == 8:
        for k in range(run_len):
            sub = k % 4
            out.append(("wave_head", "flare" if sub == 3 else f"f{sub}", CARDINAL_FACINGS[k // 4]))
        return out
    if ti == 9:
        return [("shockwave_white", f"f{k}", "south") for k in range(run_len)]
    if ti == 10:
        return [("hit_star", f"f{k}", "south") for k in range(run_len)]
    if ti == 11:
        return [("orb_ice", f"f{k}", "south") for k in range(run_len)]
    if ti in (12, 28):
        name = "beam_cyan" if ti == 12 else "beam_gold_pink"
        dirs = ("north", "south", "west", "east")
        subs = ("head_0", "head_1", "seg_8", "seg_16", "seg_32", "flare_0", "flare_1", "spark")
        return [(name, subs[k % 8], dirs[k // 8]) for k in range(run_len)]
    if ti == 13:
        return [("spark_electric", f"f{k}", "south") for k in range(run_len)]
    if ti == 14:
        dirs = ("north", "south", "east", "west")
        subs = ("tip_0", "tip_1", "seg_8", "seg_16", "seg_32", "flare_0", "flare_1")
        return [("beam_spiral", subs[k % 7], dirs[k // 7]) for k in range(run_len)]
    if ti == 15:
        return [("slash_cross", f"f{k}", "south") for k in range(run_len)]
    if ti == 16:
        return [("slash_arc", f"f{k % 3}", CARDINAL_FACINGS[k // 3]) for k in range(run_len)]
    if ti == 17:
        return [("missile", "f0", CARDINAL_FACINGS[k]) for k in range(run_len)]
    if ti == 18:
        return [("spirit_bomb", f"f{k}", "south") for k in range(run_len)]
    if ti == 19:
        return [("laser_pellet", f"f{k}", "south") for k in range(run_len)]
    if ti == 20:
        return [("shuriken", f"f{k}", "south") for k in range(run_len)]
    if ti == 21:
        return [("smoke_puff", f"f{k}", "south") for k in range(run_len)]
    if ti == 22:
        return [("bomb", f"f{k}", "south") for k in range(run_len)]
    if ti in (23, 24, 25, 26):
        dirs_f = {23: ("fire_n", "lava_s"), 24: ("fire_s", "lava_n"), 25: ("fire_e", "lava_w"), 26: ("fire_w", "lava_e")}[ti]
        frames = (dirs_f[0], "meteor", "smoke_boom", dirs_f[1])
        return [("debris_fx", frames[k], "south") for k in range(run_len)]
    raise ValueError(f"Unexpected raw table index {ti}")


def _validate_target(kind, char_name, pose_name):
    if char_name in MODEL_FAMILIES:
        poses = MODEL_FAMILIES[char_name].POSES
        if isinstance(poses, dict) and char_name in poses:
            poses = poses[char_name]
        assert pose_name in poses, f"Unknown pose {pose_name} for {char_name}"
        return
    if kind == "humanoid":
        if char_name == "android_16":
            assert pose_name in android_16.POSES
            return
        base = char_name.removesuffix("_halo")
        assert base in HERO_SPECS, f"Unknown humanoid: {char_name}"
        assert _is_valid_hero_pose(base, pose_name), f"Unknown humanoid pose {pose_name} for {char_name}"
    elif kind == "boss":
        assert char_name == "cooler", f"Unknown boss: {char_name}"
        assert pose_name in cooler_poses.POSES
    elif kind == "robot":
        assert char_name in ROBOT_SPECS, f"Unknown robot: {char_name}"
    elif kind == "creature":
        assert char_name in CREATURE_SPECS, f"Unknown creature: {char_name}"
    elif kind == "projectile":
        assert char_name in PROJECTILE_SPECS, f"Unknown projectile: {char_name}"
        assert pose_name in PROJECTILE_SPECS[char_name], f"Unknown proj frame {pose_name} for {char_name}"
    else:
        raise ValueError(f"Invalid engine kind: {kind}")


def collect_npc_entries(rom):
    """Return (actor_entries, sprite_entries, summary) for all non-playable cids and raw FX tables."""
    _, pal = rs.find_field_palette(rom)
    if pal is None:
        raise RuntimeError("Could not locate field OBJ palette in ROM")
    chars = rs.find_character_table(rom)
    sets4 = rs.find_sets(rom, min_pieces=4)
    sets1 = rs.find_sets(rom, min_pieces=1)
    raw_tables = rs.find_raw_piece_tables(rom, normal_sets=sets4)
    play_sig_map = _load_playable_sig_map(rom, pal)
    play_sigs = set(play_sig_map.keys())

    # Strict completeness gate over ROM CharacterDef IDs
    rom_cids = {c["cid"] for c in chars}
    missing_cids = sorted(rom_cids - PLAYABLE_CIDS - set(ROM_CHAR_SPECS.keys()))
    if missing_cids:
        raise ValueError(f"Unmapped ROM CharacterDef cids: {missing_cids}")

    actor_entries = []
    seen_sprites = {}

    def record_sprite(p, lut, kind, char_name, pose_name, facing, label):
        rgba = rs.piece_rgba(p, p["data"], pal, lut=lut)
        if not any(rgba[3::4]):
            return
        sig = rs.signature(rgba, p["w"], p["h"])
        if sig in play_sigs or sig in seen_sprites:
            return
        _validate_target(kind, char_name, pose_name)
        seen_sprites[sig] = (kind, char_name, pose_name, facing, label)

    # 1. Canonical CharacterDefs cid 7..156
    for c in chars:
        cid = c["cid"]
        lut = c["lut"]
        if cid in PLAYABLE_CIDS:
            hero_form = PLAYABLE_CID_FORMS[cid]
            # Trunks clasps his hands before lifting them. Halo figures blink in place.
            cheer = _lst("cheer_1", "cheer_0") if hero_form.startswith("trunks_") else _lst("idle_0", "cheer_0")
            hero_rules = {
                3:  _ovr_char("humanoid", hero_form, _lst("crouch_0", "ko_0", "ko_1", "ko_2")),
                5:  _lst("ki_blast_0", "ki_blast_1", "ki_blast_2"),
                11: cheer,
                17: _ovr_char("humanoid", f"{hero_form}_halo", _lst("idle_0", "idle_1")),
                22: _lst("talk_0", "talk_1"),
            }
            for anim_idx, ds in sorted(c["anims"].items()):
                if anim_idx not in hero_rules:
                    continue
                spec = hero_rules[anim_idx]
                if spec[0] == "char_rule":
                    _, kind, cname, rule = spec
                else:
                    kind, cname, rule = "humanoid", hero_form, spec
                facings = _dir_facings(anim_idx, ds, cid=cid)
                lbl = f"hero_extra:{cname}"
                for d_idx, pcs in enumerate(ds):
                    for f_idx, p in enumerate(pcs):
                        pose_name = _pose_for_frame(rule, f_idx)
                        record_sprite(p, None, kind, cname, pose_name, facings[d_idx], lbl)
            # Emit canonical actor cid:anim:dir:frame bindings for every playable frame so
            # damage red-flash / palette effects never drop a hero back to 2D.
            play_label = f"c{cid:03d}:playable:{hero_form}"
            for anim_idx, ds in sorted(c["anims"].items()):
                for d_idx, pcs in enumerate(ds):
                    for f_idx, p in enumerate(pcs):
                        rgba = rs.piece_rgba(p, p["data"], pal, lut=lut)
                        if not any(rgba[3::4]):
                            continue
                        sig = rs.signature(rgba, p["w"], p["h"])
                        if sig in play_sig_map:
                            m_form, pose_name, facing = play_sig_map[sig]
                            actor_entries.append((cid, anim_idx, d_idx, f_idx, "playable", m_form, pose_name, facing, play_label))
                        elif sig in seen_sprites:
                            kind, cname, pose_name, facing, _ = seen_sprites[sig]
                            actor_entries.append((cid, anim_idx, d_idx, f_idx, kind, cname, pose_name, facing, play_label))
            continue

        base_kind, base_char, overrides = ROM_CHAR_SPECS[cid]
        base_label = f"c{cid:03d}:{base_kind}:{base_char}"
        for anim_idx, ds in sorted(c["anims"].items()):
            spec = overrides.get(anim_idx, DEFAULT_ANIM_RULES.get(anim_idx))
            if spec is None:
                raise ValueError(f"No animation rule for cid={cid} anim={anim_idx} (lens={[len(d) for d in ds]})")
            if spec[0] == "char_rule":
                _, kind, char_name, rule = spec
            else:
                kind, char_name, rule = base_kind, base_char, spec
            facings = _dir_facings(anim_idx, ds, cid=cid)
            for d_idx, pcs in enumerate(ds):
                for f_idx, p in enumerate(pcs):
                    # Cell opens the profile combo facing the viewer and turns
                    # sideways on the fourth drawing, in both early forms.
                    front = cid in (28, 29) and anim_idx == 19 and d_idx >= 2 and f_idx < 3
                    facing = "south" if front else facings[d_idx]
                    pose_name = _pose_for_frame(rule, f_idx, d_idx)
                    _validate_target(kind, char_name, pose_name)
                    actor_entries.append((cid, anim_idx, d_idx, f_idx, kind, char_name, pose_name, facing, base_label))
                    record_sprite(p, lut, kind, char_name, pose_name, facing, f"{kind}:{char_name}")

    # 2. Raw weapon, projectile & combat FX tables (T00..T28)
    classified_raw = sorted(((_classify_raw_table(run, pal), run) for run in raw_tables), key=lambda x: x[0])
    for ti, run in classified_raw:
        mapped = _map_raw_table(ti, len(run))
        for p, (proj_name, frame_name, facing) in zip(run, mapped):
            record_sprite(p, None, "projectile", proj_name, frame_name, facing, f"projectile:{proj_name}")

    # 3. Strict completeness gate over every visible piece in sets1 and raw_tables
    unmapped = []
    for run in sets1:
        for p in run:
            rgba = rs.piece_rgba(p, p["data"], pal)
            if not any(rgba[3::4]):
                continue
            sig = rs.signature(rgba, p["w"], p["h"])
            if sig not in play_sigs and sig not in seen_sprites:
                unmapped.append(("sets1", p["offset"], sig))
    for ti, run in enumerate(raw_tables):
        for p in run:
            rgba = rs.piece_rgba(p, p["data"], pal)
            if not any(rgba[3::4]):
                continue
            sig = rs.signature(rgba, p["w"], p["h"])
            if sig not in seen_sprites:
                unmapped.append((f"T{ti:02d}", p["offset"], sig))
    if unmapped:
        sample = ", ".join(f"{src}@0x{off:x}:{sig:016x}" for src, off, sig in unmapped[:8])
        raise ValueError(f"{len(unmapped)} unmapped visible sprite signatures: {sample}")

    sprite_entries = [(sig, kind, ch, pose, fac, lbl) for sig, (kind, ch, pose, fac, lbl) in sorted(seen_sprites.items())]
    unique_models = {(k, ch, p) for _, _, _, _, k, ch, p, _, _ in actor_entries} | {(k, ch, p) for _, k, ch, p, _, _ in sprite_entries}
    summary = {
        "total_cids": len(ROM_CHAR_SPECS),
        "total_actors": len(actor_entries),
        "total_sigs": len(sprite_entries),
        "unique_models": len(unique_models),
        "playable_excluded": len(play_sigs),
        "raw_tables": len(raw_tables),
    }
    return actor_entries, sprite_entries, summary
