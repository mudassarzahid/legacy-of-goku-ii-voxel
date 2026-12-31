#!/usr/bin/env python3
"""Lay Android 16 on his back, head to the east: the game draws him on the laboratory's bench
as two flat sprites, one over the other (world/sprite_fittings.ini). Cut from his own model, so
run it again after make_npc_vox.py.
"""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/assets/lib"))
from vox_preview import read_vox  # noqa: E402
from voxlib import write_vox, write_vox_list  # noqa: E402

FITTINGS = ROOT / "assets/models/props/fittings"


def main():
    standing, colours = read_vox(ROOT / "assets/models/characters/npcs/android_16/hurt_2.vox")
    # Up becomes east, and what faced the viewer (-y) faces up; so his left lies to the south.
    lying = standing.transpose(1, 2, 0)[::-1, ::-1, :]
    deep, wide, long = lying.shape
    write_vox(str(FITTINGS / "android_16_laid_out.vox"), long, wide, deep, np.ascontiguousarray(lying).tobytes(), colours[1:])
    # The other sprite of him shows nothing the model has not got.
    write_vox_list(str(FITTINGS / "hidden_part.vox"), 1, 1, 1, [], [])


if __name__ == "__main__":
    main()
