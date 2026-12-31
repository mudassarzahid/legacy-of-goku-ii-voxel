#!/usr/bin/env python3
"""Unified 255-color master .vox palette for NPCs, enemies, bosses, wildlife, and projectiles.

Preserves playable_vox.palette.PALETTE_ENTRIES in slots 1..91 and keeps SHARED_ENTRIES
at the same trailing indices as the hero palette.
"""
from playable_vox.palette import PALETTE_ENTRIES as _BASE_ENTRIES, SHARED_ENTRIES, SHARED_SLOT

NPC_EXTRA_ENTRIES = [
    # --- 92..94: Android 19 Pale Grey-White Skin ---
    ("PALE_HI",         (244, 246, 250)),
    ("PALE_MID",        (202, 208, 222)),
    ("PALE_SH",         (146, 154, 174)),

    # --- 95..98: Ginger / Orange-Red Hair (Android 16, Red-Haired Woman) ---
    ("GINGER_HI",       (252, 138, 38)),
    ("GINGER_MID",      (208, 82, 18)),
    ("GINGER_SH",       (144, 48, 10)),
    ("GINGER_DEEP",     (88, 24, 6)),

    # --- 99..101: Elder Grey-White Hair & Beard (Dr. Brief, A20, Roshi, Elders) ---
    ("GREY_HAIR_HI",    (236, 240, 246)),
    ("GREY_HAIR_MID",   (178, 184, 198)),
    ("GREY_HAIR_SH",    (118, 126, 142)),

    # --- 102..105: Warm Dark Brown (Hair, Hercule, Bear, Wolf, Staff, Cane) ---
    ("BROWN_HI",        (182, 110, 54)),
    ("BROWN_MID",       (134, 76, 32)),
    ("BROWN_SH",        (92, 48, 18)),
    ("BROWN_DEEP",      (54, 26, 10)),

    # --- 106..109: Chestnut / Amber-Brown (Hawk, Turtle Shell, Boar, Squirrel) ---
    ("CHESTNUT_HI",     (214, 140, 74)),
    ("CHESTNUT_MID",    (168, 98, 44)),
    ("CHESTNUT_SH",     (118, 62, 24)),
    ("CHESTNUT_DEEP",   (72, 36, 12)),

    # --- 110..113: Cyan / Turquoise (Bulma, Marron, A20 Dome, Cyborg Guard A) ---
    ("CYAN_HAIR_HI",    (138, 250, 255)),
    ("CYAN_HAIR_MID",   (46, 206, 232)),
    ("CYAN_HAIR_SH",    (20, 138, 176)),
    ("CYAN_HAIR_DEEP",  (10, 82, 118)),

    # --- 114..116: Sky Blue (Puar, Grey Cat, Cell Jr, Punching Bag, Jeans) ---
    ("SKY_HI",          (162, 220, 255)),
    ("SKY_MID",         (94, 166, 238)),
    ("SKY_SH",          (48, 110, 192)),

    # --- 117..120: Blonde Hair (A18, Blonde Teen/Girl/Man, Announcer) ---
    ("BLONDE_HI",       (255, 248, 168)),
    ("BLONDE_MID",      (244, 212, 64)),
    ("BLONDE_SH",       (196, 144, 28)),
    ("BLONDE_DEEP",     (132, 88, 16)),

    # --- 121..124: Pink (Oolong, Chi-Chi, Cobra Belly, Masenko Flare) ---
    ("PINK_HI",         (255, 198, 222)),
    ("PINK_MID",        (244, 136, 178)),
    ("PINK_SH",         (196, 78, 130)),
    ("PINK_DEEP",       (132, 42, 86)),

    # --- 125..128: Vivid Alien Magenta-Violet (Cooler, Frieza, King Cold, Cobra) ---
    ("MAG_HI",          (234, 108, 244)),
    ("MAG_MID",         (178, 42, 204)),
    ("MAG_SH",          (118, 20, 148)),
    ("MAG_DEEP",        (68, 10, 94)),

    # --- 129..132: Cell Carapace & Alligator Green ---
    ("CELL_HI",         (108, 218, 74)),
    ("CELL_MID",        (54, 162, 42)),
    ("CELL_SH",         (24, 106, 22)),
    ("CELL_DEEP",       (12, 60, 12)),

    # --- 133..136: Chartreuse Lime (Perfect Cell, Scorpion, Cyborg Guard B) ---
    ("LIME_HI",         (198, 242, 72)),
    ("LIME_MID",        (140, 194, 34)),
    ("LIME_SH",         (84, 134, 16)),
    ("LIME_DEEP",       (46, 78, 8)),

    # --- 137..140: Teal (Pterodactyl, Semi-Cell Accent, Teal Dress) ---
    ("TEAL_HI",         (78, 184, 174)),
    ("TEAL_MID",        (34, 130, 130)),
    ("TEAL_SH",         (18, 84, 92)),
    ("TEAL_DEEP",       (10, 48, 58)),

    # --- 141..144: Amber / Tiger Fur / Bloated Cell Belly / Sabretooth ---
    ("AMBER_HI",        (255, 202, 72)),
    ("AMBER_MID",       (244, 140, 26)),
    ("AMBER_SH",        (188, 84, 12)),
    ("AMBER_DEEP",      (124, 44, 8)),

    # --- 145..148: Terracotta Dino Hide (T-Rex) ---
    ("DINO_RED_HI",     (208, 106, 66)),
    ("DINO_RED_MID",    (164, 68, 36)),
    ("DINO_RED_SH",     (114, 42, 20)),
    ("DINO_RED_DEEP",   (72, 22, 10)),

    # --- 149..152: Ochre Dino Hide (Triceratops, Sabretooth Belly) ---
    ("OCHRE_HI",        (232, 186, 106)),
    ("OCHRE_MID",       (184, 134, 60)),
    ("OCHRE_SH",        (132, 88, 32)),
    ("OCHRE_DEEP",      (82, 52, 16)),

    # --- 153..159: Brushed Steel, Gunmetal & Tactical Olive ---
    ("STEEL_HI",        (226, 236, 248)),
    ("STEEL_MID",       (156, 170, 188)),
    ("STEEL_SH",        (94, 106, 126)),
    ("STEEL_DEEP",      (48, 56, 72)),
    ("OLIVE_HI",        (132, 158, 86)),
    ("OLIVE_MID",       (88, 114, 52)),
    ("OLIVE_SH",        (54, 72, 28)),

    # --- 160..174: Weapons, Projectiles & Glowing Combat FX ---
    ("FIRE_CORE",       (255, 252, 204)),
    ("FIRE_HI",         (255, 224, 76)),
    ("FIRE_MID",        (255, 146, 24)),
    ("FIRE_SH",         (214, 68, 16)),
    ("SMOKE_HI",        (234, 234, 240)),
    ("SMOKE_MID",       (174, 178, 188)),
    ("SMOKE_SH",        (114, 118, 128)),
    ("SMOKE_DEEP",      (68, 72, 82)),
    ("EYE_GLOW_RED",    (255, 44, 52)),
    ("PLASMA_HI",       (188, 252, 255)),
    ("PLASMA_MID",      (78, 224, 255)),
    ("PLASMA_SH",       (26, 154, 234)),
    ("ENERGY_PINK_HI",  (255, 190, 248)),
    ("ENERGY_PINK_MID", (242, 84, 218)),
    ("ENERGY_PINK_SH",  (178, 34, 158)),

    # --- 175..: Android & villain ramps sampled from their field sprites
    # (rom_sprites.piece_rgba with each CharacterDef's LUT; cids 8..14, 27..31,
    # 34, 48, 49, 74), so the models carry the 2D art's own colours. ---
    # Android 16's olive armour: #ffff39 / #9c9c00 / #6a6a00 + #7bff20 glints
    ("A16_HI",          (255, 255, 57)),
    ("A16_MID",         (156, 156, 0)),
    ("A16_SH",          (106, 106, 0)),
    ("A16_DEEP",        (58, 58, 0)),
    ("A16_LIME",        (123, 255, 32)),
    # Android 17's violet jeans: #7b62e6 / #4120d5 / #3110ac / #20207b
    ("JEAN_HI",         (123, 98, 230)),
    ("JEAN_MID",        (65, 32, 213)),
    ("JEAN_SH",         (49, 16, 172)),
    ("JEAN_DEEP",       (32, 32, 123)),
    # Neutral greys (Android 19's body, Cooler's armour, hats, horns)
    ("NG_1",            (222, 222, 222)),
    ("NG_2",            (197, 197, 197)),
    ("NG_3",            (148, 148, 148)),
    ("NG_4",            (115, 115, 115)),
    ("NG_5",            (90, 90, 90)),
    ("NG_6",            (65, 65, 65)),
    # Android 19's gold cap / Mecha Frieza's brass: #e6ee7b / #e6bd41 / #c59452 / #946229
    ("HAT_HI",          (230, 238, 123)),
    ("HAT_MID",         (230, 189, 65)),
    ("HAT_SH",          (197, 148, 82)),
    ("HAT_DEEP",        (148, 98, 41)),
    # Imperfect / Semi-Perfect Cell green: #acd541 / #7bbd41 / #20a441 / #007b08 / #206241
    ("CG_SPEC",         (172, 213, 65)),
    ("CG_HI",           (123, 189, 65)),
    ("CG_MID",          (32, 164, 65)),
    ("CG_SH",           (0, 123, 8)),
    ("CG_DEEP",         (24, 76, 46)),
    # Cell wings / bodysuits: #202041 navy
    ("NAVY_HI",         (72, 72, 140)),
    ("NAVY_MID",        (40, 40, 86)),
    ("NAVY_SH",         (32, 32, 65)),
    ("NAVY_DEEP",       (16, 16, 34)),
    # Cell face blue / Cell Jr: #73acff / #2062cd / #0039b4 / #00208b
    ("CB_HI",           (115, 172, 255)),
    ("CB_MID",          (32, 98, 205)),
    ("CB_SH",           (0, 57, 180)),
    ("CB_DEEP",         (0, 32, 139)),
    # Perfect Cell yellow-green: #cdd57b / #7ba441 (+ A16_SH / A16_DEEP)
    ("PC_HI",           (205, 213, 123)),
    ("PC_MID",          (123, 164, 65)),
    # Frieza-race violet: #de83ff / #ac20ff / #7b20ac / #5a007b (+ King Cold #cd29ff)
    ("FP_HI",           (222, 131, 255)),
    ("FP_MID",          (172, 32, 255)),
    ("FP_SH",           (123, 32, 172)),
    ("FP_DEEP",         (90, 0, 123)),
    ("KC_MID",          (205, 41, 255)),
    # Frieza's lavender-white body: #acbde6 / #7ba4cd / #7b62ac
    ("FW_1",            (172, 189, 230)),
    ("FW_2",            (123, 164, 205)),
    ("FW_3",            (123, 98, 172)),
    # King Cold's mint trim: #7bffcd
    ("MINT_HI",         (123, 255, 205)),
    ("MINT_MID",        (60, 196, 156)),
    ("MINT_SH",         (32, 98, 123)),
    # Cooler's magenta: #e620e6 / #ac20ac / #7b207b
    ("CP_HI",           (230, 32, 230)),
    ("CP_MID",          (172, 32, 172)),
    ("CP_SH",           (123, 32, 123)),
    ("CP_DEEP",         (70, 16, 70)),
    # Mecha Frieza's navy-violet plating #200083 and orange glints #ffb429
    ("MF_NAVY",         (32, 0, 131)),
    ("MF_ORANGE",       (255, 180, 41)),
    # Dr. Gero's glass brain dome: #00a4a4 / #007373
    ("DOME_MID",        (0, 164, 164)),
    ("DOME_SH",         (0, 115, 115)),
    # Cooler's eye gem #2083ff
    ("GEM_BLUE",        (32, 131, 255)),
    # Wild boar (cid 144, LUT-swapped to greys on 145): dun #7b6241 / tan (TAN_MID) /
    # khaki #aca47b bristles, pink snout #ff9494 / #e6a4ac / #ac627b, grey coat #acacac
    ("BOAR_DUN",        (123, 98, 65)),
    ("BOAR_KHAKI",      (172, 164, 123)),
    ("BOAR_GREY",       (172, 172, 172)),
    ("SNOUT_HI",        (230, 164, 172)),
    ("SNOUT_MID",       (255, 148, 148)),
    ("SNOUT_SH",        (172, 98, 123)),
    # Bandit bandana (cid 141 red #ff7373/#ff4a4a/#d51029/#ac0810, cid 142 blue
    # #94c5ff/#4a9cff over GEM_BLUE and CB_SH); cid 143's is camo (A16_*, CG_SH, PIC_MID).
    ("BANDANA_HI",      (255, 115, 115)),
    ("BANDANA_MID",     (255, 74, 74)),
    ("BANDANA_SH",      (213, 16, 41)),
    ("BANDANA_DEEP",    (172, 8, 16)),
    ("BANDANA_B_HI",    (148, 197, 255)),
    ("BANDANA_B_MID",   (74, 156, 255)),
]

PALETTE_ENTRIES = list(_BASE_ENTRIES) + NPC_EXTRA_ENTRIES
assert len(PALETTE_ENTRIES) == SHARED_SLOT - 1, f"Shared ramps would move: {len(PALETTE_ENTRIES)}"
PALETTE_ENTRIES += SHARED_ENTRIES

P = {name: idx + 1 for idx, (name, _) in enumerate(PALETTE_ENTRIES)}


def get_master_palette():
    """Return 256-entry RGB tuple list for MagicaVoxel RGBA chunk."""
    pal = [(0, 0, 0)] * 256
    for idx, (_, rgb) in enumerate(PALETTE_ENTRIES):
        pal[idx] = rgb
    return pal
