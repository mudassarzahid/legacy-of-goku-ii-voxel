#!/usr/bin/env python3
"""Shared 256-color .vox palette for all playable character models.

Ramps match the GBA OBJ sprites' contrast and pair with RendererModels.cpp shading and AO.
"""

PALETTE_ENTRIES = [
    # --- 1..5: Black Hair (Gohan, Goku, Vegeta base) ---
    ("HAIR_DEEP",    (4, 5, 8)),        # deep ink-black spike valleys & undersides
    ("HAIR_BASE",    (11, 13, 19)),     # crisp jet black body matching 2D GBA
    ("HAIR_MID",     (28, 33, 46)),     # subtle cool anime blue-slate secondary bevel
    ("HAIR_HI",      (74, 84, 106)),    # punchy glossy anime crown sheen
    ("HAIR_HI_B",    (96, 106, 132)),   # compensated back-face highlight

    # --- 6..13: Peachy Human Skin (Gohan, Goku — GBA #ffbdac / #e69c83 / #cd8362 / #835218) ---
    ("SKIN_HI",      (255, 206, 178)),
    ("SKIN_MID",     (234, 156, 122)),
    ("SKIN_SHADE",   (186, 108, 68)),
    ("SKIN_DEEP",    (128, 70, 32)),
    ("SKIN_EAR",     (164, 96, 52)),
    ("BLUSH",        (246, 134, 116)),
    ("MOUTH",        (166, 76, 54)),
    ("BLINK_LASH",   (104, 52, 26)),

    # --- 14..21: Eyes (normal, SSJ emerald-teal, shout mouth) ---
    ("EYE_WHITE",    (255, 255, 255)),
    ("EYE_WHITE_S",  (204, 212, 226)),
    ("EYE_PUPIL",    (6, 6, 10)),
    ("EYE_BROW",     (10, 10, 14)),
    ("EYE_SPARK",    (246, 252, 255)),
    ("EYE_SSJ",      (24, 198, 138)),   # vivid Super Saiyan emerald-teal iris
    ("EYE_SSJ_DEEP", (12, 118, 82)),
    ("SHOUT_IN",     (132, 30, 38)),    # high-contrast open battle-shout mouth

    # --- 22..25: White Shirt / Saiyan Armor / Piccolo Cape & Turban (GBA 255..115!) ---
    ("WHITE_HI",     (255, 255, 255)),
    ("WHITE_MID",    (216, 222, 234)),
    ("WHITE_SH",     (148, 158, 176)),
    ("WHITE_DEEP",   (94, 104, 124)),

    # --- 26..29: Emerald Green Overalls (Kid Gohan — GBA #20bd7b / #208b5a / #206241) ---
    ("GREEN_HI",     (46, 218, 138)),
    ("GREEN_MID",    (28, 152, 96)),
    ("GREEN_SH",     (18, 96, 62)),
    ("GREEN_DEEP",   (10, 56, 36)),

    # --- 30..33: Gold / Yellow (overall buttons, Saiyan armor ribs/straps, buckle, boot tips) ---
    ("GOLD_HI",      (255, 240, 44)),
    ("GOLD_MID",     (222, 180, 14)),
    ("GOLD_SH",      (162, 118, 8)),
    ("GOLD_DEEP",    (104, 72, 6)),

    # --- 34..37: Orange-Brown Boots (Kid Gohan — GBA #d56200 / #ac4a00 / #7b3100) ---
    ("BOOT_HI",      (248, 122, 14)),
    ("BOOT_MID",     (188, 78, 6)),
    ("BOOT_SH",      (128, 46, 4)),
    ("BOOT_SOLE",    (62, 22, 4)),

    # --- 38..42: Super Saiyan Golden Hair (GBA #ffff39 / #e6a441 / #ac7b39 / #835218!) ---
    ("SSJ_DEEP",     (136, 76, 14)),    # deep burnt-bronze spike valleys & roots!
    ("SSJ_SH",       (206, 138, 22)),   # rich amber-gold mid-shadow
    ("SSJ_BASE",     (255, 222, 34)),   # blazing electric Super Saiyan gold
    ("SSJ_HI",       (255, 255, 162)),  # incandescent sunlit crown & tips!
    ("SSJ_HI_B",     (255, 255, 198)),  # glowing back sheen

    # --- 43..47: Lavender / Purple Trunks Hair (GBA #eeacff / #d552ff / #7b207b!) ---
    ("LAV_DEEP",     (78, 16, 98)),     # deep dark royal-plum underside & strand crevices!
    ("LAV_SH",       (142, 36, 174)),   # saturated violet shadow
    ("LAV_BASE",     (216, 82, 255)),   # electric magenta-lavender body
    ("LAV_HI",       (252, 204, 255)),  # bright crisp pink-white highlight!
    ("LAV_HI_B",     (255, 224, 255)),

    # --- 48..51: Orange Turtle School Gi (Goku, Future Gohan — GBA 255,115,0 .. 123,49,0) ---
    ("GI_ORG_HI",    (255, 136, 16)),
    ("GI_ORG_MID",   (212, 80, 6)),
    ("GI_ORG_SH",    (148, 46, 2)),
    ("GI_ORG_DEEP",  (90, 24, 2)),

    # --- 52..55: Royal Blue (Saiyan undersuit, Goku belt/boots, CC jacket — GBA 65,32,213 .. 32,0,131) ---
    ("BLUE_HI",      (78, 72, 238)),
    ("BLUE_MID",     (44, 26, 176)),
    ("BLUE_SH",      (24, 10, 122)),
    ("BLUE_DEEP",    (12, 4, 68)),

    # --- 56..59: Deep Purple Gi (Piccolo, Youth Gohan Gi, Turban Crown — GBA 98,8,172 .. 32,32,65) ---
    ("PURP_HI",      (140, 42, 208)),
    ("PURP_MID",     (90, 16, 150)),
    ("PURP_SH",      (52, 8, 94)),
    ("PURP_DEEP",    (26, 4, 54)),

    # --- 60..63: Crimson Red (waist sash, wristbands, Piccolo arm patches) ---
    ("RED_HI",       (236, 44, 52)),
    ("RED_MID",      (178, 18, 28)),
    ("RED_SH",       (118, 10, 18)),
    ("RED_DEEP",     (72, 6, 12)),

    # --- 64..67: Namekian Green Skin (Piccolo — GBA #52d500 / #31ac00 / #107b00) ---
    ("PIC_HI",       (106, 234, 30)),
    ("PIC_MID",      (54, 176, 12)),
    ("PIC_SH",       (22, 114, 4)),
    ("PIC_DEEP",     (10, 66, 2)),

    # --- 68..71: Dark Charcoal / Black Tank & Pants (Trunks, Yardrat — GBA 172..65..0) ---
    ("DARK_HI",      (142, 148, 162)),  # crisp bright fabric fold highlights matching 2D!
    ("DARK_MID",     (76, 82, 96)),
    ("DARK_SH",      (38, 42, 52)),
    ("DARK_DEEP",    (16, 18, 24)),

    # --- 72..75: Tan / Leather (Trunks sword strap, boots, Yardrat wraps) ---
    ("TAN_HI",       (232, 178, 96)),
    ("TAN_MID",      (176, 116, 48)),
    ("TAN_SH",       (120, 70, 24)),
    ("TAN_DEEP",     (72, 38, 12)),

    # --- 76..79: Z-Sword Silver Steel Blade & Blue Scabbard ---
    ("SWORD_HI",     (252, 254, 255)),
    ("SWORD_MID",    (190, 206, 226)),
    ("SWORD_SH",     (112, 130, 156)),
    ("SCAB_BLUE",    (42, 86, 182)),

    # --- 80..83: Ki Energy Spark / Aura Accent (ki_blast, transform) ---
    ("KI_CORE",      (255, 255, 238)),
    ("KI_GOLD",      (255, 232, 62)),
    ("KI_CYAN",      (126, 240, 255)),
    ("SCAR",         (172, 76, 62)),

    # --- 84..88: Warm Golden-Tan Human Skin (Trunks & Vegeta — GBA #f6c573 / #c59452 / #a46a31 / #835218!) ---
    ("SKIN_W_HI",    (252, 206, 132)),
    ("SKIN_W_MID",   (216, 160, 92)),
    ("SKIN_W_SHADE", (168, 108, 52)),
    ("SKIN_W_DEEP",  (122, 70, 26)),
    ("SKIN_W_EAR",   (152, 96, 44)),

    # --- 89..91: Kinetic Strike / Motion-Blur Arcs (punch, kick, sword swoosh) ---
    ("ARC_HI",       (255, 255, 255)),
    ("ARC_MID",      (198, 224, 255)),
    ("ARC_GOLD",     (255, 238, 118)),
]

# Ramps the heroes share with npc_vox.palette, whose own colours fill the slots between.
# Fixed at the end of the table, so an index means the same colour in both palettes.
# Each is a field sprite colour that was over 4.5 CIEDE2000 from every other entry.
SHARED_SLOT = 241
SHARED_ENTRIES = [
    # --- 241..245: Hot Pink (gold-pink and spiral beams, the pink dress, Mrs. Briefs) & Namekian arm rose ---
    ("HOT_HI",       (255, 139, 213)),
    ("HOT_MID",      (255, 41, 180)),
    ("HOT_SH",       (222, 0, 139)),
    ("HOT_DEEP",     (180, 0, 115)),
    ("ROSE",         (255, 32, 123)),

    # --- 246..249: Salmon (Oolong's hide around SNOUT_MID; bare skin around SKIN_MID) ---
    ("SALMON_HI",    (255, 189, 189)),
    ("SALMON_SH",    (205, 98, 123)),
    ("FLESH_HI",     (255, 189, 172)),
    ("FLESH_SH",     (205, 131, 98)),

    # --- 250..251: Turquoise (Bulma's hair, teal cloth, Dr. Gero's dome) ---
    ("TURQ_HI",      (123, 189, 205)),
    ("TURQ_MID",     (0, 213, 213)),

    # --- 252..253: Azure between GEM_BLUE and CB_SH (blue T. rex and cobra, punching bag, police) ---
    ("AZURE_MID",    (0, 106, 255)),
    ("AZURE_SH",     (0, 82, 222)),

    # --- 254..255: Cyan energy core, and cream (dust, Puar's muzzle, lit bald heads) ---
    ("AQUA_CORE",    (230, 255, 255)),
    ("CREAM",        (246, 222, 172)),
]
assert SHARED_SLOT + len(SHARED_ENTRIES) == 256

P = {name: idx + 1 for idx, (name, _) in enumerate(PALETTE_ENTRIES)}
P.update((name, SHARED_SLOT + idx) for idx, (name, _) in enumerate(SHARED_ENTRIES))


def get_master_palette():
    """Return 256-entry RGB tuple list for MagicaVoxel RGBA chunk."""
    pal = [(0, 0, 0)] * 256
    for name, rgb in PALETTE_ENTRIES + SHARED_ENTRIES:
        pal[P[name] - 1] = rgb
    return pal
