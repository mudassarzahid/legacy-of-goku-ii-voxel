"""Two packed snowballs in the recess on the snowy ridge."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402


def snowball(grid, centre, radii, body=False):
    frost = [(123, 176, 230), (148, 204, 255), (183, 226, 255), (212, 240, 255),
             (236, 250, 255), (254, 255, 255)]

    def packed(x, y, z):
        a, b, c = [(v - mid) / r for v, mid, r in zip((x, y, z), centre, radii)]
        if a*a + b*b + c*c > 1:
            return None
        light = .74*c - .34*a - .5*b
        if body and z > 18:
            light -= max(0, 1.15 - (a*a + b*b))
        return frost[max(0, min(5, int(2.1 + 3.3*light)))]

    grid.box(0, 41, 0, 31, 0, 52, packed)


def face(grid):
    for cx, cy in ((10, 8), (21, 4)):
        def bead(x, y, z):
            if (x-cx)**2 + (y-cy)**2 + .76*(z-45)**2 <= 6:
                if x == cx-1 and z == 46:
                    return 185, 241, 255
                return (33, 143, 239) if z >= 45 else (16, 86, 189)
            return None

        grid.box(cx-2, cx+2, cy-2, cy+2, 42, 48, bead)

    for i in range(13):
        r = 3.6 - .21*i
        for y in range(12):
            for z in range(33, 45):
                if (y-6+.39*i)**2 + (z-39-.06*i)**2 <= r*r:
                    grid.set(16-i, y, z, [(188, 74, 16), (247, 118, 0), (255, 162, 34),
                                         (255, 202, 97)][min(3, max(0, z-37))])


def main():
    grid = RgbGrid(42, 32, 53)
    snowball(grid, (20.5, 15.5, 12), (21, 16, 16), True)
    snowball(grid, (20, 15, 37), (16, 14, 16))
    face(grid)
    write_vox("assets/models/nature/snowman.vox", *grid.done())


if __name__ == "__main__":
    main()
