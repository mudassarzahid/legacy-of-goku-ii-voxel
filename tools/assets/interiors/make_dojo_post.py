"""Square timber posts for the training hall."""
from pathlib import Path
import sys

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from lib.voxlib import RgbGrid, h3, write_vox  # noqa: E402


def dojo_post():
    wood = [(139, 82, 41), (189, 106, 41), (205, 131, 82)]
    dark, ochre = (98, 57, 32), (230, 164, 65)
    post = RgbGrid(10, 10, 40)

    def grain(x, y, z):
        if x in (1, 8) and y in (1, 8):
            return dark
        return wood[int(h3(x, y, z // 7) * 3)]

    post.box(1, 8, 1, 8, 4, 38, grain)
    # A wider shoe and a recessed band below the end grain.
    post.box(0, 9, 0, 9, 0, 4, dark)
    post.box(0, 9, 0, 9, 1, 3, (181, 115, 49))
    post.box(1, 8, 1, 8, 35, 36, dark)
    post.box(1, 8, 1, 8, 39, 39, wood[0])
    post.box(2, 7, 2, 7, 39, 39, ochre)
    return post.done()


if __name__ == '__main__':
    write_vox(str(TOOLS.parents[1] / 'assets/models/interiors/dojo_post.vox'), *dojo_post())
