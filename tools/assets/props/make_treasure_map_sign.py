#!/usr/bin/env python3
"""Generate the treasure-map signpost for sprite e26147fd3cfbb625 in assets/models/props/.

Run from the repository root:
  python3 tools/assets/props/make_treasure_map_sign.py
"""
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

ROOT = _Path(__file__).resolve().parents[3]
OUT = ROOT / "assets" / "models" / "props" / "map_sign.vox"

SX, SY, SZ = 33, 11, 32
POST_X = (15, 17)           # centre 16.5 = SX/2
POST_Y = (4, 6)             # centre 5.5 = SY/2
POST_TOP = 26               # hidden behind the board's upper half
SPRITE_DX = -1              # sprite x -> vx: board x 3..31 -> vx 2..30, centred on the post
LIP_Y, MAP_Y, BACK_Y = 1, 2, 4   # frame lip, recessed map face, last plank layer
LEAN_FROM = 20              # rows at vz >= this lean 1 voxel south

# Front face colours quantized to letters from sprite e26147fd3cfbb625.
COLOURS = {
    "a": (230, 156, 131), "b": (255, 189, 172), "c": (246, 222, 172), "d": (106, 49, 16),
    "e": (131, 65, 24), "f": (246, 197, 115), "g": (172, 164, 123), "h": (148, 98, 41),
    "i": (255, 0, 0), "j": (131, 82, 24), "k": (205, 131, 98), "l": (230, 164, 65),
    "m": (172, 90, 41), "n": (172, 98, 123), "o": (172, 123, 57), "p": (180, 98, 57),
    "q": (123, 98, 65), "r": (65, 65, 65), "s": (230, 189, 65), "t": (32, 32, 65),
    "u": (255, 148, 24), "v": (164, 106, 49), "w": (148, 148, 148), "x": (156, 74, 32),
    "y": (90, 90, 90), "z": (197, 197, 197), "A": (255, 255, 189), "B": (255, 255, 246),
    "C": (115, 115, 115), "D": (230, 164, 172), "E": (205, 189, 123), "F": (255, 213, 65),
    "G": (172, 172, 172), "H": (172, 74, 0), "I": (197, 148, 82), "J": (205, 164, 172),
    "K": (222, 222, 222), "L": (230, 238, 65), "M": (205, 189, 65), "N": (230, 255, 205),
    "O": (172, 164, 65),
}
NAILS = set("rwyzCGK")
# Sprite rows 0..26, board only: the post (x 18..23, rows 25..31) is modelled in 3D.
BOARD = [
    ".......................u.omm....",
    "............llommp....lOoxxj....",
    "...........lomjhdjuuumsexJgoe...",
    "...........ImdddxhhvvhvpkzChd...",
    "........lsmxemmoIpedhkkfbagqhe..",
    "......lsehhjmpkKwaakabbcafanhd..",
    "....sMvjdhapaaaGyabbbcccbcbrhd..",
    "...Fvqqqkaaabbcaacacccbbfbbgjde.",
    "...Ldzwabccccbbccbbbbbaaabbqehe.",
    "...seGCaabcffcbcigggignnabbyjhd.",
    "...sjocffbfkkaciiiniiiggabbadhd.",
    "...uoebbfbkEEfagiiiiigaggbbakhd.",
    "....FhkAcbEgfaaaaiiiatannbbfqhe.",
    "....sjpDbbcnaaggiiiiiabtabbckhe.",
    "....lhhcbbggabfiiigiiiaabcbbjje.",
    ".....ljqcbgaafcbigggigabtfbbkdd.",
    ".....lhcfbaaagfcbaacaacababcadH.",
    ".....lhjbbcaaanbbgkfccbctfcffed.",
    ".....ljhDfffankbbggabbbbbafaDkde",
    ".....uohxAcbcJbcbfcccbbtbfaazCdd",
    "......lhjkBBBBgaccacacbccfayardd",
    "......ldddkcAAnaabfaaacaqartrdd.",
    "......jH.jdqcNgafcbaKwardeedd...",
    ".........pzweefneaeawyrdjje.....",
    ".........lwyddeededddddeee......",
    "........oeeje...................",
    "........eeee....................",
]
PLANK = ((148, 98, 41), (131, 82, 24), (131, 65, 24))
POST = ((148, 98, 41), (131, 65, 24), (106, 49, 16))   # west, middle, east


def board_pixels():
    """{(x, row): letter} for every opaque board pixel."""
    px = {}
    for row, line in enumerate(BOARD):
        for x, ch in enumerate(line):
            if ch != ".":
                px[(x, row)] = ch
    return px


def is_frame(px, x, row):
    """Pixels within 2 px of the torn outline are the wooden frame."""
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            if (x + dx, row + dy) not in px:
                return True
    return False


def build():
    g = RgbGrid(SX, SY, SZ)
    for z in range(0, POST_TOP + 1):
        for y in range(POST_Y[0], POST_Y[1] + 1):
            for i, x in enumerate(range(POST_X[0], POST_X[1] + 1)):
                g.set(x, y, z, POST[i])

    px = board_pixels()
    for (x, row), ch in px.items():
        vx, vz = x + SPRITE_DX, 31 - row
        lean = 1 if vz >= LEAN_FROM else 0
        front = LIP_Y if (ch in NAILS or is_frame(px, x, row)) else MAP_Y
        g.set(vx, front - lean, vz, COLOURS[ch])
        if front == LIP_Y:
            g.set(vx, MAP_Y - lean, vz, COLOURS[ch])
        for y in range(MAP_Y + 1, BACK_Y + 1):
            plank = PLANK[(vz // 3 + (1 if h3(vx, y, vz, 228) > 0.8 else 0)) % len(PLANK)]
            g.set(vx, y - lean, vz, plank)
    return g


def main():
    sx, sy, sz, data, pal = build().done()
    n = write_vox(str(OUT), sx, sy, sz, data, pal)
    print(f"{OUT.relative_to(ROOT)}: {sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours")


if __name__ == "__main__":
    main()
