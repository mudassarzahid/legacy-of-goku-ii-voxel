#!/usr/bin/env python3
"""The stone fighters round the fountain of area 6/3, bound in world/statues.ini.

They are the five heroes, so they are cut from the heroes' own models: the pose each
sprite shows, every colour turned into the grey of its brightness. +Y points north.
"""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'tools/assets/lib'), str(ROOT / 'tools/assets/characters')]
from playable_vox import piccolo_model  # noqa: E402
from playable_vox.palette import get_master_palette  # noqa: E402
from playable_vox.piccolo_poses import POSES  # noqa: E402
from vox_preview import read_vox  # noqa: E402
from voxlib import write_vox_list  # noqa: E402

HEROES = ROOT / 'assets/models/characters/playable'
GREYS = 9
# They stand on capsule_column.vox, 24 px tall, whose middle lies 13 px south of the row
# the picture draws their feet on.
PEDESTAL = 'offset={:g},24,13'


def spread_piccolo():
    """His shout with both arms out at shoulder height: no frame of the game's has him so."""
    POSES['statue'] = dict(POSES['exert_0'],
                           r_arm=((-4.5, 0.0, 15.4), (-7.8, 0.0, 15.3), (-11.2, 0.0, 15.2)),
                           l_arm=((4.5, 0.0, 15.4), (7.8, 0.0, 15.3), (11.2, 0.0, 15.2)))
    return piccolo_model.build('piccolo_cape', 'statue'), [(0, 0, 0), *get_master_palette()]


def turned_west(col):
    """The models look south (-Y)."""
    return np.ascontiguousarray(np.rot90(col, 1, axes=(1, 2)))


def stone(col, rgb, dark, light):
    """The grid with GREYS greys between `dark` and `light`."""
    lum = np.array([(0.30 * r + 0.59 * g + 0.11 * b) / 255 for r, g, b in rgb[:256]])
    level = np.round(np.sqrt(lum) * (GREYS - 1)).astype(np.uint8)
    greys = [tuple(int(dark + (light - dark) * k / (GREYS - 1)) + warm for warm in (0, 0, 2)) for k in range(GREYS)]
    return np.where(col > 0, level[col] + 1, 0), greys


def hero(name):
    return read_vox(HEROES / f'{name}.vox')


def main():
    kick, rgb = hero('gohan_gi_base/kick_1')
    # Signature, name, model, the darkest and the lightest grey, and how far the sprite's
    # opaque box lies east of the middle of its frame.
    statues = (
        ('cd03ebade947f14a', 'piccolo', spread_piccolo(), 78, 226, 0),
        ('7aacfd617c15debd', 'gohan', (turned_west(kick), rgb), 62, 176, 3),
        ('f08011818265c6b9', 'goku', hero('goku_ssj/transform_3'), 88, 232, 5),
        ('f3bccf8e88502d4b', 'vegeta', hero('vegeta_base/idle_0'), 84, 226, 0),
        ('880894fbda030994', 'trunks', hero('trunks_jacket_base/overhead_6'), 78, 226, 0),
    )
    lines = ['# tools/assets/props/make_training_statues.py\n']
    for sig, name, (col, rgb_of), dark, light, x in statues:
        grid, greys = stone(col, rgb_of, dark, light)
        zs, ys, xs = np.nonzero(grid)
        low = (xs.min(), ys.min(), zs.min())
        voxels = [(int(a - low[0]), int(b - low[1]), int(c - low[2]), int(grid[c, b, a])) for a, b, c in zip(xs, ys, zs)]
        size = [int(axis.max() - axis.min()) + 1 for axis in (xs, ys, zs)]
        path = f'models/props/statues/{name}.vox'
        (ROOT / 'assets' / path).parent.mkdir(parents=True, exist_ok=True)
        write_vox_list(str(ROOT / 'assets' / path), *size, voxels, greys)
        lines.append(f'sprite {sig} model={path} facing=south scale=0.5 {PEDESTAL.format(x)}\n')
        print(name, size)
    (ROOT / 'assets/packs/world/statues.ini').write_text(''.join(lines))


if __name__ == '__main__':
    main()
