"""One tile of field corn, with staggered ears and tassels across the rows."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import write_vox_list  # noqa: E402

PALETTE = [
    (72, 53, 26), (104, 72, 34),  # soil
    (32, 75, 24), (45, 114, 28), (84, 150, 34), (149, 184, 39), (199, 205, 56),
    (204, 126, 28), (252, 189, 40), (255, 227, 86), (255, 240, 145),
]


def leaf(grid, direction, base, colour):
    # Broad blades curl back down at their tips. The midrib catches the light.
    dx, dy = ((1, 0), (0, 1), (-1, 0), (0, -1))[direction % 4]
    for i, rise in enumerate((0, 1, 2, 1)):
        for j in range(-1, 2 if i < 3 else 1):
            x = 3 + (dx > 0) + dx * i + abs(dy) * j
            y = 3 + (dy > 0) + dy * i + abs(dx) * j
            grid[x, y, base + rise] = colour + (j == 0)
            if i:
                grid[x, y, base + rise + (1 if i == 3 else -1)] = colour


def plant(height, turn):
    grid = {}
    # Some outer rows have only the opaque crown layer, with no soil below it.
    for x in range(8):
        for y in range(8):
            grid[x, y, 0] = 1 + (y in (0, 1, 7))
    for z in range(1, height - 3):
        for x in (3, 4):
            for y in (3, 4):
                grid[x, y, z] = 3 + (z > 7) + (z > 16)
    for i in range(8):
        leaf(grid, turn + (0, 2, 1, 3)[i % 4], 3 + i * 2, 3 + i // 3)
    for i in range(2):
        leaf(grid, turn + i * 2, height - 6, 6)
    # A golden ear cupped in a green husk.
    for z in range(7):
        for x in range(3):
            for y in range(2):
                if z == 6 and x != 1:
                    continue
                grid[2 + x, 1 + y, height - 15 + z] = 5 if z < 2 or (x == 0 and z < 4) else 8 + (y == 0) + (x == 1)
    for z in range(height - 4, height):
        grid[3, 4, z] = 10 + (z == height - 1)
    for x in (2, 4):
        grid[x, 4, height - 3] = 9
        grid[x, 4, height - 2] = 10
    return grid


def edge_leaves():
    # The outer stalks spread into the two walkable rows under the drawn tops.
    # The overhanging leaves hide a strip of bare earth. Keep a low
    # edge of grass between the open rows and the first stalks.
    grid = {(x, y, 0): 3 + (3*x + y*y + x*y) % 3 for x in range(8) for y in range(8)}
    for direction in (0, 1, 2, 3):
        leaf(grid, direction, 1, 4)
    for z in range(5):
        grid[3, 3, z] = 4 + z // 2
        grid[4, 3, z] = 4
    return grid


def main():
    write_vox_list("assets/models/nature/corn_edge.vox", 8, 8, 5,
                   [(*p, c) for p, c in edge_leaves().items()], PALETTE)
    for turn, height in enumerate((25, 27, 29)):
        grid = plant(height, turn)
        # Rotate within the tile so neighbouring leaves meet without overlap.
        for _ in range(turn):
            grid = {(7 - y, x, z): c for (x, y, z), c in grid.items()}
        write_vox_list(f"assets/models/nature/corn_{height}.vox", 8, 8, height,
                       [(*p, c) for p, c in grid.items()], PALETTE)


if __name__ == "__main__":
    main()
