"""Cast bronze wall mask and its outdoor fountain variant."""
from math import ceil, cos, pi, sin, sqrt

from make_forest_ruins import Grid
from voxlib import clamp, hollow_interior, write_vox

BRONZE = [(15, 8, 6), (45, 21, 10), (77, 35, 14), (108, 48, 15),
          (141, 63, 18), (170, 81, 20), (198, 102, 27), (219, 126, 40),
          (238, 154, 60), (255, 190, 86), (255, 224, 138), (255, 246, 200),
          (27, 105, 22), (54, 199, 40), (114, 253, 71)]


def save(grid, name, palette):
    size = grid.sx, grid.sy, grid.sz
    shell = hollow_interior(*size, grid.data)
    write_vox(f"assets/models/ruins/autumn_{name}.vox", *size, shell, palette)


def casting():
    # Sculpt one side of the relief from the centreline. Depth is measured
    # out from the flat back that keys into the brick wall.
    g = Grid(104, 48, 128)

    def form(x, z, depth, width, height, thickness, color):
        for i in range(max(0, int(x - width)), min(g.sx // 2, ceil(x + width))):
            for j in range(max(0, int(z - height)), min(g.sz, ceil(z + height))):
                dz = (j + 0.5 - z) / height
                r = 1 - ((i + 0.5 - x) / width)**2 - dz**2
                if r <= 0:
                    continue
                half = thickness * sqrt(r)
                shade = clamp(color + round(2 * dz) - int(r < 0.22), 2, 12) if color > 1 else color
                g.fill(i, round(depth - half), j, i + 1, round(depth + half), j + 1, shade)

    def stroke(points, color, flatten=1):
        # Tapered ridges and chased lines follow the contour of the casting.
        for a, b in zip(points, points[1:], strict=False):
            steps = max(1, ceil(max(abs(v - u) for u, v in zip(a, b, strict=True))))
            for k in range(steps + 1):
                x, z, depth, r = (u + (v - u) * k / steps for u, v in zip(a, b, strict=True))
                form(x, z, depth, r, r, r * flatten, color)

    def scroll(x, z, depth, radius, start):
        points = []
        for n in range(35):
            t = start + n * pi / 14
            r = radius * (1 - n / 44)
            points.append((x + r * cos(t), z + r * sin(t), depth + n / 11, 3.6 - n / 21))
        stroke(points, 9)
        form(x, z, depth + 3, 2, 2, 2, 10)

    form(0, 72, 5, 35, 50, 20, 4)
    form(0, 86, 16, 33, 35, 14, 6)
    form(0, 44, 13, 33, 28, 16, 5)
    # Back-swept horns, inner prongs and a fluted crest.
    stroke([(20, 108, 13, 10), (32, 118, 14, 9), (39, 117, 15, 8),
            (44, 108, 17, 5), (49, 103, 19, 1)], 7)
    stroke([(25, 115, 21, 2), (33, 121, 21, 3), (39, 120, 21, 2),
            (45, 108, 21, 1)], 10)
    stroke([(10, 106, 20, 7), (15, 122, 18, 4), (19, 126, 18, 1)], 8)
    for x in (4, 10, 16):
        stroke([(x, 106, 27, 3), (x + 5, 115, 24, 2)], 5)
    stroke([(0, 99, 29, 3), (0, 118, 26, 7), (0, 123, 24, 3)], 9)
    stroke([(0, 106, 34, 1), (0, 118, 33, 2)], 11)
    stroke([(0, 103, 30, 7), (18, 108, 28, 6), (29, 108, 23, 2)], 8)
    stroke([(0, 106, 36, 2), (20, 111, 32, 2), (27, 109, 26, 1)], 10)

    # Heavy arched brows and closed lids. A narrow, dark incision separates
    # the lids, with the raised lower edge catching the light.
    form(20, 89, 26, 14, 14, 8, 5)
    stroke([(6, 90, 30, 3), (14, 97, 32, 5), (23, 99, 30, 6), (31, 96, 25, 3)], 8)
    stroke([(10, 94, 34, 1), (19, 100, 36, 2), (27, 99, 34, 1)], 11)
    form(21, 88, 31, 10, 6, 5, 9)
    stroke([(10, 88, 36, 1), (18, 86, 36, 1.6), (25, 87, 36, 1.6),
            (31, 90, 32, 1)], 1)
    stroke([(12, 84, 34, 1), (19, 82, 34, 3), (27, 83, 33, 2)], 8)
    # Stepped cheek guards, ears and the bridge of the nose.
    form(35, 76, 11, 9, 15, 9, 5)
    stroke([(37, 65, 17, 2), (42, 75, 15, 3), (38, 84, 15, 2)], 8)
    stroke([(30, 89, 22, 4), (28, 76, 26, 7), (29, 61, 23, 5)], 7)
    stroke([(26, 79, 32, 4), (19, 75, 34, 5), (20, 65, 34, 5)], 8)
    stroke([(27, 78, 35, 2), (21, 74, 39, 2), (21, 66, 39, 1)], 10)
    stroke([(0, 100, 31, 4), (0, 85, 32, 6), (0, 76, 37, 8)], 8)
    form(7, 74, 35, 8, 6, 8, 8)
    form(9, 72, 42, 5, 3.5, 3, 2)
    stroke([(0, 70, 38, 4), (0, 64, 36, 2)], 9)

    # A deep, black throat behind the moustache, fangs and curled jaw.
    form(0, 44, 25, 29, 23, 17, 1)
    form(0, 44, 39, 29, 22, 22, 0)
    stroke([(0, 63, 34, 5), (10, 61, 35, 5), (22, 60, 33, 5),
            (31, 63, 27, 4), (35, 68, 23, 1)], 8)
    stroke([(0, 65, 39, 2), (13, 62, 40, 1.5), (25, 62, 37, 1.5),
            (32, 65, 31, 1)], 11)
    stroke([(18, 59, 34, 4.5), (18, 54, 35, 3.5), (17, 46, 34, 1)], 10)
    stroke([(31, 63, 19, 5), (34, 45, 17, 6), (28, 29, 19, 5),
            (21, 21, 20, 5), (0, 24, 23, 8)], 6)
    stroke([(31, 57, 25, 2), (30, 38, 24, 2), (22, 24, 27, 3),
            (14, 24, 31, 3), (0, 28, 32, 3)], 9)
    form(39, 34, 15, 10, 11, 8, 4)
    stroke([(33, 55, 16, 4), (40, 53, 17, 4), (48, 54, 18, 2),
            (38, 49, 19, 3), (34, 42, 20, 3)], 8)
    scroll(39, 34, 22, 9, 2.2)
    form(24, 16, 17, 9, 9, 7, 5)
    scroll(24, 16, 23, 8, 0.5)
    form(6, 17, 25, 8, 8, 9, 8)
    stroke([(0, 13, 21, 5), (0, 8, 24, 6), (0, 1, 23, 1)], 9)

    # Mirror around the seam, turning the relief towards -y for MagicaVoxel.
    relief = Grid(g.sx, g.sy, g.sz)
    for z in range(g.sz):
        for y in range(g.sy):
            row = (z * g.sy + y) * g.sx
            half = g.data[row:row + g.sx // 2]
            front = (z * g.sy + g.sy - 1 - y) * g.sx
            relief.data[front:front + g.sx] = half[::-1] + half
    return relief


def spout():
    g = casting()
    relief = g.data.copy()
    # A narrow foot behind the pendant supports the freestanding castings.
    for z in range(32):
        radius = 19 + max(0, 6 - z)
        g.fill(52 - radius, 31, z, 52 + radius, 47, z + 1, 7 if z in (2, 6) else 4)
    save(g, "spout", BRONZE)
    g.data = relief
    # The indoor version has a central socket. The silver indicator is an
    # independent sprite drawn over the green stone in the game's wall art.
    for x in range(-14, 14):
        for z in range(-14, 14):
            r = (x + 0.5)**2 + (z + 0.5)**2
            if r < 14**2:
                color = 3 if r > 12**2 else 9 if r > 7**2 else 13 + (z >= 0) + (z >= 5)
                g.fill(52 + x, 19 if r > 7**2 else 22, 44 + z, 53 + x, 38, 45 + z, color)
    save(g, "mask", BRONZE)

    orb = Grid(16, 16, 16)
    for z in range(16):
        for x in range(16):
            r = 64 - (x - 7.5)**2 - (z - 7.5)**2
            if r > 0:
                depth = round(sqrt(r))
                color = 5 if (x - 5)**2 + (z - 11)**2 < 7 else 1 + z // 4
                orb.fill(x, 8 - depth, z, x + 1, 8 + depth, z + 1, color)
    save(orb, "orb", [(45, 42, 46), (86, 84, 86), (116, 113, 117), (172, 171, 173), (255, 255, 255)])
