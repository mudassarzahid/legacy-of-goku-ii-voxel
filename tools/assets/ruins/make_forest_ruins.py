#!/usr/bin/env python3
"""Generate the six modular ruined stone fortress models for area 4/79 into assets/models/ruins/.

Splits keep, front walls, and perimeter walls around the walkable courtyard and alleys;
the open left gate shares its timber palette with models/props/fallen_castle_door.vox.

Run from the repository root:
  python3 tools/assets/ruins/make_forest_ruins.py
"""

import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h2, h3, hollow_interior, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "ruins")

# Palette (1..39; index 0 is empty), sampled from area 4/79 GBA tiles and
# matched to fallen_castle_door.vox for the wooden gate leaves.
PALETTE = [
    # 1..9: Weathered terracotta / red-brown brick masonry & peach coping
    (236, 184, 152),  # 1:  cap_hi    (sunlit peach coping highlight)
    (222, 164, 131),  # 2:  cap_lt    (main light peach coping / sill / broken top)
    (205, 131, 82),   # 3:  cap_md    (warm terracotta coping / rubble highlight)
    (172, 98, 65),    # 4:  brk_lt    (sunlit warm terracotta brick)
    (160, 88, 48),    # 5:  brk_warm  (warm mid-lit brick variation)
    (139, 82, 41),    # 6:  brk_main  (primary GBA terracotta brick)
    (123, 57, 0),     # 7:  brk_rust  (deep rust-brown weathered brick)
    (98, 57, 32),     # 8:  brk_dark  (shaded / dark weathered brick)
    (68, 42, 26),     # 9:  mortar    (recessed mortar joint / crack shadow)

    # 10..16: Beveled grey-tan stone roofs & parapets
    (205, 178, 156),  # 10: roof_rim  (sunlit parapet rim chamfer)
    (184, 152, 128),  # 11: roof_w    (sunlit west mansard bevel)
    (164, 131, 106),  # 12: roof_top  (main flat grey-tan GBA roof deck)
    (131, 106, 82),   # 13: roof_s    (south mansard bevel)
    (116, 92, 72),    # 14: roof_n    (north mansard bevel)
    (98, 74, 65),     # 15: roof_e    (east shaded bevel / roof shadow crease)
    (74, 56, 48),     # 16: roof_dk   (deep eaves / under-lip shadow)

    # 17..23: Charcoal-slate conical turret spires & iron portcullis
    (189, 189, 189),  # 17: iron_hi   (specular iron glint / spire finial)
    (156, 156, 156),  # 18: iron_lt   (sunlit iron bar / spire highlight)
    (123, 123, 123),  # 19: iron_md   (mid grey iron bar / spire light)
    (90, 90, 90),     # 20: slate_md  (mid charcoal-slate spire / shaded iron)
    (65, 65, 65),     # 21: slate_dk  (dark charcoal-slate spire shadow)
    (41, 41, 41),     # 22: void      (recessed embrasure / dark breach)
    (22, 22, 26),     # 23: black     (deep interior shadow behind portcullis)

    # 24..33: Wooden gate door planks & brass handle (matches fallen_castle_door.vox)
    (96, 54, 24),     # 24: wood_deep
    (139, 82, 41),    # 25: wood_dark
    (164, 94, 41),    # 26: wood_shade
    (189, 106, 41),   # 27: wood_mid
    (205, 131, 82),   # 28: wood_lit
    (222, 152, 102),  # 29: wood_hi
    (196, 136, 46),   # 30: brass_deep
    (230, 164, 65),   # 31: brass_sh
    (230, 189, 65),   # 32: brass_mid
    (230, 238, 65),   # 33: brass_hi

    # 34..39: Forest moss, trailing vines & carved keystone accent
    (142, 184, 42),   # 34: vine_hi
    (104, 152, 34),   # 35: vine_lt
    (72, 120, 28),    # 36: vine_md
    (48, 86, 22),     # 37: vine_dk
    (32, 58, 16),     # 38: vine_deep
    (196, 128, 84),   # 39: crest_hi
]

(
    C_CAP_HI,
    C_CAP_LT,
    C_CAP_MD,
    C_BRK_LT,
    C_BRK_WARM,
    C_BRK_MAIN,
    C_BRK_RUST,
    C_BRK_DARK,
    C_MORTAR,
    C_ROOF_RIM,
    C_ROOF_W,
    C_ROOF_TOP,
    C_ROOF_S,
    C_ROOF_N,
    C_ROOF_E,
    C_ROOF_DK,
    C_IRON_HI,
    C_IRON_LT,
    C_IRON_MD,
    C_SLATE_MD,
    C_SLATE_DK,
    C_VOID,
    C_BLACK,
    C_WOOD_DEEP,
    C_WOOD_DARK,
    C_WOOD_SHADE,
    C_WOOD_MID,
    C_WOOD_LIT,
    C_WOOD_HI,
    C_BRASS_DEEP,
    C_BRASS_SH,
    C_BRASS_MID,
    C_BRASS_HI,
    C_VINE_HI,
    C_VINE_LT,
    C_VINE_MD,
    C_VINE_DK,
    C_VINE_DEEP,
    C_CREST_HI,
) = range(1, 40)


class Grid:
    """Dense 3D voxel buffer with surface hollowing on export."""

    def __init__(self, sx, sy, sz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.sxy = sx * sy
        self.data = bytearray(sx * sy * sz)

    def set(self, x, y, z, col):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            self.data[z * self.sxy + y * self.sx + x] = col

    def get(self, x, y, z):
        if 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz:
            return self.data[z * self.sxy + y * self.sx + x]
        return 0

    def fill(self, x0, y0, z0, x1, y1, z1, col):
        x0 = max(0, int(x0))
        x1 = min(self.sx, int(x1))
        y0 = max(0, int(y0))
        y1 = min(self.sy, int(y1))
        z0 = max(0, int(z0))
        z1 = min(self.sz, int(z1))
        sx, sxy, data = self.sx, self.sxy, self.data
        for z in range(z0, z1):
            zo = z * sxy
            for y in range(y0, y1):
                yo = zo + y * sx
                for x in range(x0, x1):
                    data[yo + x] = col

    def save(self, filename):
        path = os.path.join(OUT_DIR, filename)
        shell = hollow_interior(self.sx, self.sy, self.sz, self.data)
        n = write_vox(path, self.sx, self.sy, self.sz, shell, PALETTE)
        print(f"wrote {path} ({self.sx}x{self.sy}x{self.sz}, {n} voxels)")
        return path


def brick_color(u, z, face="S", seed=0, quoin=False, under_lip=False):
    """Weathered terracotta running-bond masonry matching the GBA fortress art."""
    course = z // 5
    cz = z % 5
    shift = (course & 1) * 4
    bu = (u + shift) // 9
    cu = (u + shift) % 9

    # Subtle broken mortar seams (not every single pixel, so bricks read crisply)
    mortar_h = cz == 0 and h2(u // 2, course, seed + 3) > 0.14
    mortar_v = cu == 0 and cz > 0 and h2(bu, course, seed + 7) > 0.18
    if mortar_h or mortar_v:
        return C_MORTAR if (face in ("E", "N") or z < 4 or under_lip) else C_BRK_DARK

    if z <= 1:
        return C_BRK_DARK if h2(u // 2, z, seed + 11) > 0.35 else C_MORTAR
    if under_lip:
        return C_BRK_DARK if h2(bu, course, seed + 13) > 0.30 else C_MORTAR

    # Per-brick hue choice + micro surface weathering
    r_blk = h2(bu, course, seed + 19)
    r_px = h2(u, z, seed + 23)
    if quoin:
        if face in ("W", "S"):
            return C_CAP_MD if r_blk > 0.35 else C_BRK_LT
        return C_BRK_MAIN if r_blk > 0.35 else C_BRK_DARK

    if face == "W":
        # Sunlit west wall
        if r_blk > 0.72:
            c = C_CAP_MD
        elif r_blk > 0.30:
            c = C_BRK_LT
        elif r_blk > 0.12:
            c = C_BRK_WARM
        else:
            c = C_BRK_MAIN
        if cz == 4 and r_px > 0.55:
            c = C_CAP_MD if c == C_BRK_LT else C_BRK_LT
    elif face == "S":
        # Front south wall (primary GBA brick palette)
        if r_blk > 0.80:
            c = C_BRK_LT
        elif r_blk > 0.52:
            c = C_BRK_WARM
        elif r_blk > 0.22:
            c = C_BRK_MAIN
        elif r_blk > 0.08:
            c = C_BRK_RUST
        else:
            c = C_BRK_DARK
        if cz == 4 and r_px > 0.62 and c in (C_BRK_MAIN, C_BRK_WARM):
            c = C_BRK_LT
        elif cz == 1 and r_px < 0.25:
            c = C_BRK_DARK
    elif face == "N":
        if r_blk > 0.76:
            c = C_BRK_WARM
        elif r_blk > 0.32:
            c = C_BRK_MAIN
        elif r_blk > 0.14:
            c = C_BRK_RUST
        else:
            c = C_BRK_DARK
    else:  # "E" shaded east face
        if r_blk > 0.78:
            c = C_BRK_MAIN
        elif r_blk > 0.35:
            c = C_BRK_RUST
        else:
            c = C_BRK_DARK
    return c


def coping_color(x, y, is_hi_edge=False, is_lo_edge=False, seed=0):
    """Sunlit peach-tan stone coping on wall tops, sills, and broken ledges."""
    seam = ((x % 8 == 0) and h2(x, y // 2, seed + 5) > 0.35) or (
        (y % 8 == 0) and h2(x // 2, y, seed + 9) > 0.45
    )
    if seam:
        return C_BRK_LT if is_lo_edge else C_CAP_MD
    r = h2(x // 2, y // 2, seed + 17)
    if is_hi_edge:
        return C_CAP_HI if r > 0.25 else C_CAP_LT
    if is_lo_edge:
        return C_CAP_MD if r > 0.30 else C_BRK_LT
    if r > 0.80:
        return C_CAP_HI
    if r > 0.25:
        return C_CAP_LT
    return C_CAP_MD


def add_turret(g, cx, cy, z_base, shaft_h, spire_h=18, r_shaft=7.6,
               broken=False, seed=0):
    """Cylindrical brick turret with charcoal-slate conical spire (or broken stump)."""
    x0 = max(0, int(math.floor(cx - r_shaft - 2)))
    x1 = min(g.sx, int(math.ceil(cx + r_shaft + 2)) + 1)
    y0 = max(0, int(math.floor(cy - r_shaft - 2)))
    y1 = min(g.sy, int(math.ceil(cy + r_shaft + 2)) + 1)

    # 1. Brick shaft
    for y in range(y0, y1):
        dy = y + 0.5 - cy
        for x in range(x0, x1):
            dx = x + 0.5 - cx
            dist = math.hypot(dx, dy)
            if dist > r_shaft + 0.35:
                continue
            ang = math.atan2(dy, dx)
            # Cylindrical sun shading: west-south lit, east-north shaded
            nx = dx / max(1.0, dist)
            ny = dy / max(1.0, dist)
            cyl = -0.68 * nx - 0.38 * ny
            if cyl > 0.35:
                face = "W"
            elif cyl > -0.15:
                face = "S"
            elif cyl > -0.55:
                face = "N"
            else:
                face = "E"

            if broken:
                # Jagged stepped ruined stump: taller toward west-north, blown lower SE
                step_ang = int(round((ang + math.pi) / 0.55))
                jag = (h2(step_ang, 3, seed + 41) - 0.5) * 8.0
                slope = -5.5 * (nx * 0.65 - ny * 0.55)
                top_z = z_base + int(round(shaft_h + slope + jag))
                top_z = clamp(top_z, z_base + 18, min(g.sz - 1, z_base + shaft_h + 7))
                # Hollowed jagged inner core near top
                if dist < r_shaft - 2.6:
                    core_top = max(z_base + 14, top_z - 5)
                    for z in range(z_base, core_top):
                        g.set(x, y, z, C_BRK_DARK if z < core_top - 2 else C_MORTAR)
                    continue
            else:
                top_z = min(g.sz, z_base + shaft_h)

            arc_u = int(round((ang + math.pi) * r_shaft))
            for z in range(z_base, top_z):
                if broken and z >= top_z - 2:
                    # Chipped peach-tan broken masonry top
                    c = coping_color(x, y, is_hi_edge=(cyl > 0.2), is_lo_edge=(cyl < -0.3), seed=seed)
                elif not broken and z == z_base + shaft_h - 1:
                    # Stone collar ring beneath spire eaves
                    c = C_BRK_DARK if cyl < -0.2 else C_BRK_MAIN
                else:
                    c = brick_color(arc_u, z - z_base, face=face, seed=seed + 5)
                    # Bright peach vertical highlight band on sunlit left flank of turret
                    if cyl > 0.62 and (z - z_base) % 5 != 0 and h2(arc_u, z, seed + 9) > 0.45:
                        c = C_CAP_LT if c == C_CAP_MD else C_CAP_MD
                g.set(x, y, z, c)

    if broken:
        return

    # 2. Pointed charcoal-slate conical spire overhanging shaft by ~1 px
    z_sp0 = z_base + shaft_h
    r_eaves = r_shaft + 0.9
    for dz in range(spire_h):
        z = z_sp0 + dz
        if z >= g.sz:
            break
        t = dz / float(max(1, spire_h - 1))
        # Slight concave pagoda-like elegance toward the sharp tip
        r_cur = r_eaves * ((1.0 - t) ** 1.08)
        if dz == spire_h - 1:
            r_cur = 0.75
        for y in range(y0, y1):
            dy = y + 0.5 - cy
            for x in range(x0, x1):
                dx = x + 0.5 - cx
                dist = math.hypot(dx, dy)
                if dist > r_cur:
                    continue
                if dz >= spire_h - 2:
                    g.set(x, y, z, C_IRON_HI if dz == spire_h - 1 else C_IRON_LT)
                    continue
                nx = dx / max(0.5, dist)
                ny = dy / max(0.5, dist)
                # Conical specular ridge on sunlit west-south slope
                lit = -0.72 * nx - 0.35 * ny + 0.14 * t
                seam = ((dz % 4 == 0) and h2(x, y, seed + 61) < 0.28)
                if dz == 0 and dist > r_cur - 1.1:
                    c = C_VOID if lit < 0.0 else C_SLATE_DK
                elif seam:
                    c = C_SLATE_DK if lit > -0.1 else C_VOID
                elif lit > 0.52:
                    c = C_IRON_LT
                elif lit > 0.22:
                    c = C_IRON_MD
                elif lit > -0.15:
                    c = C_SLATE_MD
                elif lit > -0.50:
                    c = C_SLATE_DK
                else:
                    c = C_VOID
                g.set(x, y, z, c)


def add_pebble(g, cx, cy, cz, rx=2.3, ry=1.9, rz=2.1, seed=0):
    """Small rounded brown rubble stone resting on a roof or broken sill."""
    for dz in range(int(math.ceil(rz)) + 1):
        for dy in range(-int(math.ceil(ry)), int(math.ceil(ry)) + 1):
            for dx in range(-int(math.ceil(rx)), int(math.ceil(rx)) + 1):
                ux = dx / max(0.5, rx)
                uy = dy / max(0.5, ry)
                uz = (dz - 0.3) / max(0.5, rz)
                if ux * ux + uy * uy + uz * uz > 1.0:
                    continue
                if dz == 0:
                    c = C_MORTAR if (dx > 0 or dy < 0) else C_BRK_DARK
                elif dz >= rz - 0.7 and dx <= 0:
                    c = C_CAP_HI if h2(dx + 10, dy + 10, seed) > 0.45 else C_CAP_LT
                elif dx <= 0 and dy >= 0:
                    c = C_CAP_MD
                else:
                    c = C_BRK_MAIN if dz > 0 else C_BRK_DARK
                g.set(int(round(cx + dx)), int(round(cy + dy)), int(round(cz + dz)), c)


def add_vine_cluster(g, x0, y0, z_top, z_bot, normal_axis="y", normal_sign=-1,
                     span=12, seed=0, lush=False):
    """Organic hanging green vine tendrils & creeping moss on a masonry surface."""
    density = 0.72 if lush else 0.52
    for u in range(span):
        # Each strand hangs down a different jagged length
        strand_r = h2(u, 1, seed + 101)
        if strand_r > density:
            continue
        drop = int((z_top - z_bot) * (0.30 + 0.70 * h2(u // 2, 7, seed + 107)))
        z_end = max(z_bot, z_top - drop)
        wiggle = 0.0
        for z in range(z_top, z_end - 1, -1):
            wiggle += (h2(u, z, seed + 113) - 0.5) * 0.7
            uu = clamp(int(round(u + wiggle)), 0, span - 1)
            if normal_axis == "y":
                vx, vy = x0 + uu, y0
                nx, ny = vx, vy + normal_sign
            else:
                vx, vy = x0, y0 + uu
                nx, ny = vx + normal_sign, vy
            # Only cling where there is masonry behind (or right at top overhang)
            has_back = g.get(vx, vy, z) != 0 or z >= z_top - 2
            if not has_back:
                continue
            r = h3(nx, ny, z, seed + 127)
            if z >= z_top - 2:
                c = C_VINE_HI if r > 0.55 else (C_VINE_LT if r > 0.2 else C_VINE_MD)
            elif r > 0.78:
                c = C_VINE_LT
            elif r > 0.40:
                c = C_VINE_MD
            elif r > 0.16:
                c = C_VINE_DK
            else:
                c = C_VINE_DEEP
            g.set(nx, ny, z, c)
            # Occasional leafy bud sticking out 1 extra voxel or clinging to top
            if lush and r > 0.65 and z > z_end + 1:
                g.set(vx, vy, z, C_VINE_DK)
                if normal_axis == "y":
                    g.set(nx, ny + normal_sign, z, C_VINE_HI if r > 0.85 else C_VINE_LT)
                else:
                    g.set(nx + normal_sign, ny, z, C_VINE_HI if r > 0.85 else C_VINE_LT)


def add_moss_patch(g, cx, cy, cz, rx=4, ry=2, rz=4, seed=0):
    """Dappled creeping moss replacing exposed outer masonry pixels."""
    for z in range(max(0, cz - rz), min(g.sz, cz + rz + 1)):
        for y in range(max(0, cy - ry), min(g.sy, cy + ry + 1)):
            for x in range(max(0, cx - rx), min(g.sx, cx + rx + 1)):
                if g.get(x, y, z) == 0:
                    continue
                d = math.sqrt(
                    ((x - cx) / max(1.0, rx)) ** 2
                    + ((y - cy) / max(1.0, ry)) ** 2
                    + ((z - cz) / max(1.0, rz)) ** 2
                )
                n = h3(x, y, z, seed + 151)
                if d + n * 0.45 < 1.0:
                    # Only paint voxels that touch air (surface moss)
                    if (
                        g.get(x - 1, y, z) == 0
                        or g.get(x + 1, y, z) == 0
                        or g.get(x, y - 1, z) == 0
                        or g.get(x, y + 1, z) == 0
                        or g.get(x, y, z + 1) == 0
                    ):
                        if g.get(x, y, z + 1) == 0:
                            c = C_VINE_LT if n > 0.4 else C_VINE_MD
                        else:
                            c = C_VINE_MD if n > 0.5 else C_VINE_DK
                        g.set(x, y, z, c)


def add_mansard_roof(g, x0, x1, y0, y1, z0, z1, bevel=7,
                     s_ports=(), side_slits=(), seed=0):
    """Beveled grey-tan stone roof with parapet rim, scupper ports & side slits."""
    h = z1 - z0
    for dz in range(h):
        z = z0 + dz
        t = dz / float(max(1, h - 1))
        inset = int(round(t * bevel))
        ix0, ix1 = x0 + inset, x1 - inset
        iy0, iy1 = y0 + inset, y1 - inset
        is_top_rim = dz >= h - 2

        for y in range(iy0, iy1 + 1):
            for x in range(ix0, ix1 + 1):
                on_w = x == ix0
                on_e = x == ix1
                on_s = y == iy0
                on_n = y == iy1
                rim = on_w or on_e or on_s or on_n

                # Recessed flat roof deck 2 voxels below top parapet rim
                if is_top_rim and not rim:
                    if dz == h - 2 and (
                        x == ix0 + 1 or x == ix1 - 1 or y == iy0 + 1 or y == iy1 - 1
                    ):
                        # Crisp inner parapet step bevel
                        if x == ix0 + 1 or y == iy1 - 1:
                            g.set(x, y, z, C_ROOF_RIM)
                        else:
                            g.set(x, y, z, C_ROOF_S)
                    continue

                if dz == h - 3 and not rim:
                    # Main flat stone roof deck (slightly shaded near east/north inner lip)
                    if x >= ix1 - 2 or y <= iy0 + 1:
                        c = C_ROOF_S if h2(x, y, seed + 5) > 0.4 else C_ROOF_TOP
                    elif x <= ix0 + 2 or y >= iy1 - 2:
                        c = C_ROOF_RIM if (x == ix0 + 1 or y == iy1 - 1) else C_ROOF_TOP
                    else:
                        # Subtle stone slab tone
                        r = h2(x // 4, y // 4, seed + 13)
                        c = C_ROOF_W if r > 0.90 else (C_ROOF_S if r < 0.06 else C_ROOF_TOP)
                    g.set(x, y, z, c)
                    continue

                if dz < h - 3 and not rim:
                    # Solid interior roof cap at dz == 0..1 to seal keep ceiling
                    if dz <= 1:
                        g.set(x, y, z, C_ROOF_DK)
                    continue

                # Sloped mansard outer faces
                if is_top_rim:
                    if on_w or on_n:
                        c = C_ROOF_RIM
                    elif on_s:
                        c = C_ROOF_TOP
                    else:
                        c = C_ROOF_S
                elif dz == 0:
                    c = C_ROOF_DK
                elif on_w:
                    c = C_ROOF_W
                elif on_e:
                    c = C_ROOF_E
                elif on_s:
                    c = C_ROOF_S
                else:
                    c = C_ROOF_N
                g.set(x, y, z, c)

    # Carve square dark scupper ports in south & north mansard bevels
    port_z0 = z0 + max(2, h // 2 - 2)
    port_z1 = min(z1 - 3, port_z0 + 4)
    for px in s_ports:
        for z in range(port_z0, port_z1):
            t = (z - z0) / float(max(1, h - 1))
            inset = int(round(t * bevel))
            # South bevel port
            sy = y0 + inset
            for x in range(px - 2, px + 3):
                if x == px - 2 or x == px + 2 or z == port_z0 or z == port_z1 - 1:
                    g.set(x, sy, z, C_ROOF_E)
                else:
                    g.set(x, sy, z, C_VOID)
                    g.set(x, sy + 1, z, C_BLACK)
            # Matching north bevel port (for 360-degree view)
            ny = y1 - inset
            for x in range(px - 2, px + 3):
                if x == px - 2 or x == px + 2 or z == port_z0 or z == port_z1 - 1:
                    g.set(x, ny, z, C_ROOF_DK)
                else:
                    g.set(x, ny, z, C_VOID)
                    g.set(x, ny - 1, z, C_BLACK)

    # Carve vertical dark slit windows in west & east mansard bevels
    slit_z0 = z0 + 2
    slit_z1 = z1 - 3
    for py in side_slits:
        for z in range(slit_z0, slit_z1):
            t = (z - z0) / float(max(1, h - 1))
            inset = int(round(t * bevel))
            wx = x0 + inset
            ex = x1 - inset
            for y in range(py - 4, py + 5):
                is_frame = y in (py - 4, py + 4) or z in (slit_z0, slit_z1 - 1)
                if is_frame:
                    g.set(wx, y, z, C_ROOF_S)
                    g.set(ex, y, z, C_ROOF_DK)
                else:
                    g.set(wx, y, z, C_VOID)
                    g.set(wx + 1, y, z, C_BLACK)
                    g.set(ex, y, z, C_VOID)
                    g.set(ex - 1, y, z, C_BLACK)


# =============================================================================
# MODEL 1: Central Two-Story Ruined Keep (x=19..44, y=20..38)
# =============================================================================
def build_keep():
    """208x152x122 central stone fortress keep with upper tower, 4 corner
    turrets (SE broken), arched iron portcullis with keystone crest, & breach."""
    SX, SY, SZ = 208, 152, 122
    g = Grid(SX, SY, SZ)

    # Main brick fortress block: vx=10..197 (tx=20.25..43.75), vy=10..146 (ty=20.75..37.75)
    bx0, bx1 = 10, 197
    by0, by1 = 10, 146
    wall_h = 56
    cx = 104  # exact center (tx=32.0)

    # Archway & breach geometry on south facade (vy=10..18)
    arch_r_in = 24.0
    arch_r_out = 30.5
    arch_cz = 22.0

    def in_breach(x, z):
        # Jagged smashed breach hole on right side of keep south facade (tx=38..41)
        if not (148 <= x <= 178 and 11 <= z <= 37):
            return False
        dx = (x - 163.0) / 14.0
        dz = (z - 24.5) / 12.0
        # Stepped masonry fracture outline (wider at bottom-right, stepped notch at top-right)
        jag = (h2(x // 4, z // 4, 307) - 0.5) * 0.42
        if x > 168 and z > 27:
            return False  # jagged overhanging masonry tooth at upper-right
        if x < 155 and z < 18:
            return False  # stepped lower-left rubble sill
        return dx * dx + dz * dz + jag < 0.92

    # 1. Build main keep brick shell + dark recessed openings + rear windows
    for z in range(wall_h):
        for y in range(by0, by1 + 1):
            on_s = y <= by0 + 6
            on_n = y >= by1 - 5
            on_w = x0_chk = False
            _ = x0_chk
            for x in range(bx0, bx1 + 1):
                on_w = x <= bx0 + 5
                on_e = x >= bx1 - 5
                if not (on_s or on_n or on_w or on_e):
                    # Dark interior backing wall behind portcullis, embrasures, and breach
                    if y in (by0 + 13, by0 + 14) and (
                        (72 <= x <= 136 and z < 50)
                        or (142 <= x <= 186 and z < 54)
                        or (18 <= x <= 66 and z >= 42)
                    ):
                        g.set(x, y, z, C_BLACK)
                    elif z == 0 and y < by0 + 15:
                        g.set(x, y, z, C_VOID)
                    continue

                # --- South facade openings ---
                if on_s:
                    ddx = x + 0.5 - cx
                    in_arch_open = (
                        (z < arch_cz and abs(ddx) <= arch_r_in)
                        or (z >= arch_cz and math.hypot(ddx, z - arch_cz) <= arch_r_in)
                    )
                    if in_arch_open:
                        # Deep shadowed archway corridor (clear outer brick)
                        if z == 0:
                            g.set(x, y, z, C_SLATE_DK)
                        continue

                    # Upper horizontal recessed embrasure slits (left & right)
                    in_slit_l = 21 <= x <= 65 and 46 <= z <= 53
                    in_slit_r = 142 <= x <= 186 and 46 <= z <= 53
                    if in_slit_l or in_slit_r:
                        if y == by0 + 6:
                            g.set(x, y, z, C_BLACK)
                        continue

                    # Smashed jagged breach hole on right
                    if in_breach(x, z):
                        if y == by0 + 6:
                            g.set(x, y, z, C_BLACK)
                        continue

                # --- North (rear) facade recessed arched windows for 360-degree view ---
                if on_n and y >= by1 - 2:
                    for nwx in (44, 104, 164):
                        ndx = x - nwx
                        if abs(ndx) <= 7 and 18 <= z <= 36:
                            if z <= 30 or math.hypot(ndx, z - 30) <= 7.2:
                                if y == by1 - 2:
                                    g.set(x, y, z, C_BLACK)
                                continue

                # Solid brick masonry wall
                if on_s and y == by0:
                    face, u = "S", x
                elif on_n and y == by1:
                    face, u = "N", x
                elif on_w and x == bx0:
                    face, u = "W", y
                elif on_e and x == bx1:
                    face, u = "E", y
                elif on_s:
                    face, u = "S", x
                elif on_n:
                    face, u = "N", x
                elif on_w:
                    face, u = "W", y
                else:
                    face, u = "E", y

                # Corner quoins on vertical outer edges
                quoin = ((x <= bx0 + 3 or x >= bx1 - 3) and (y <= by0 + 3 or y >= by1 - 3)) and (
                    ((z // 5) & 1) == 0
                )
                under_lip = z >= wall_h - 2

                # Sunlit peach sill ledge directly below upper south embrasures
                if on_s and 43 <= z <= 45 and (20 <= x <= 66 or 141 <= x <= 187):
                    c = coping_color(x, y, is_hi_edge=(z == 45 and y == by0), is_lo_edge=(z == 43), seed=29)
                # Broken brick edges around the breach hole (peach fractured brick tops!)
                elif on_s and 146 <= x <= 180 and 9 <= z <= 40 and in_breach(x, z + 2) and not in_breach(x, z):
                    c = coping_color(x, y, is_hi_edge=(y <= by0 + 1), seed=41)
                else:
                    c = brick_color(u, z, face=face, seed=11, quoin=quoin, under_lip=under_lip)
                    # Diagonal fracture crack radiating up-right from the breach hole
                    if on_s and y == by0 and 154 <= x <= 176 and 35 <= z <= 46:
                        if abs((x - 160) - (z - 36) * 0.9) < 1.2:
                            c = C_MORTAR

                g.set(x, y, z, c)

    # 2. Raised stone voussoir archway surround + carved central keystone crest
    for z in range(0, 52):
        for x in range(cx - 32, cx + 33):
            ddx = x + 0.5 - cx
            if z < arch_cz:
                d_arch = abs(ddx)
            else:
                d_arch = math.hypot(ddx, z - arch_cz)
            if arch_r_in < d_arch <= arch_r_out:
                # Protrudes 1 voxel forward of south facade (vy = by0 - 1 .. by0 + 4)
                ang = math.atan2(max(0.0, z - arch_cz), ddx)
                stone_idx = int(round(ang * 9.0)) if z >= arch_cz else (z // 5)
                is_joint = (
                    (z >= arch_cz and abs((ang * 9.0) - round(ang * 9.0)) < 0.08)
                    or (z < arch_cz and z % 5 == 0)
                )
                for y in range(by0 - 1, by0 + 5):
                    if y == by0 - 1 and d_arch > arch_r_out - 1.2:
                        continue  # chamfered outer arch rim
                    if is_joint:
                        c = C_MORTAR
                    elif d_arch < arch_r_in + 1.6:
                        c = C_BRK_DARK if y > by0 else C_BRK_MAIN
                    elif ddx < -4:
                        c = C_BRK_LT if (stone_idx & 1) == 0 else C_BRK_WARM
                    elif ddx > 8:
                        c = C_BRK_RUST if (stone_idx & 1) == 0 else C_BRK_DARK
                    else:
                        c = C_BRK_MAIN if (stone_idx & 1) == 0 else C_BRK_LT
                    g.set(x, y, z, c)

    # Carved central keystone shield/crest at arch apex (vx=98..109, vz=44..54)
    for z in range(44, 55):
        for x in range(cx - 6, cx + 6):
            dx = abs(x + 0.5 - cx)
            # Rounded shield taper at bottom (z=44..47)
            max_dx = 5.5 if z >= 48 else 2.2 + (z - 44) * 0.9
            if dx > max_dx:
                continue
            for y in range(by0 - 2, by0 + 1):
                if y == by0 - 2 and (dx > max_dx - 1.0 or z == 44 or z == 54):
                    continue
                # Carved V-chevron motif on front face.
                v_line = abs((z - 46.5) - dx * 1.15) < 0.95 or abs((z - 49.5) - dx * 1.15) < 0.9
                if y == by0 - 2 and v_line and dx < 4.5:
                    c = C_MORTAR
                elif z == 54 or (y == by0 - 2 and x < cx):
                    c = C_CREST_HI
                elif x > cx + 2:
                    c = C_BRK_DARK
                else:
                    c = C_BRK_LT if y == by0 - 2 else C_BRK_MAIN
                g.set(x, y, z, c)

    # 3. 3D Iron Portcullis Grate recessed at vy = by0 + 3..4
    bar_xs = [cx - 20, cx - 13, cx - 6, cx, cx + 6, cx + 13, cx + 20]
    bar_zs = [6, 14, 22, 30, 38]
    for z in range(1, 46):
        for x in range(cx - 24, cx + 25):
            ddx = x + 0.5 - cx
            if z >= arch_cz and math.hypot(ddx, z - arch_cz) > arch_r_in:
                continue
            on_vbar = any(abs(x - bx) <= 1 for bx in bar_xs)
            on_hbar = any(abs(z - bz) <= 0 for bz in bar_zs)
            if not (on_vbar or on_hbar):
                continue
            # Pointed spikes at bottom of vertical bars (z=1..2)
            if z <= 2 and not any(x == bx for bx in bar_xs):
                continue
            for y in (by0 + 3, by0 + 4):
                if on_vbar and on_hbar:
                    # Riveted iron bar intersection
                    c = C_IRON_HI if y == by0 + 3 else C_SLATE_MD
                elif on_vbar:
                    off = min((x - bx for bx in bar_xs), key=abs)
                    if y == by0 + 3:
                        c = C_IRON_LT if off < 0 else (C_IRON_MD if off == 0 else C_SLATE_MD)
                    else:
                        c = C_SLATE_DK
                else:
                    c = C_IRON_MD if y == by0 + 3 else C_SLATE_DK
                g.set(x, y, z, c)

    # Fallen broken brick rubble on the jagged breach sill & right embrasure sill
    add_pebble(g, 152, by0 + 1, 14, rx=3.0, ry=2.2, rz=2.6, seed=71)
    add_pebble(g, 161, by0 + 2, 12, rx=2.6, ry=2.0, rz=2.2, seed=73)
    add_pebble(g, 152, by0 + 1, 45, rx=2.2, ry=1.8, rz=1.8, seed=79)

    # 4. Main Keep Beveled Grey-Tan Mansard Roof (vz=56..68)
    add_mansard_roof(
        g,
        x0=bx0 - 2,
        x1=bx1 + 2,
        y0=by0 - 2,
        y1=by1 + 2,
        z0=wall_h,
        z1=wall_h + 12,
        bevel=8,
        s_ports=(36, 76, 132, 172),
        side_slits=(34, 64, 94, 124),
        seed=83,
    )

    # Scattered small brown rubble stones on the main roof deck (matching GBA art!)
    roof_z = wall_h + 10
    for rx, ry, rr, rs in (
        (46, 86, 2.2, 1),
        (56, 36, 2.0, 2),
        (76, 52, 2.3, 3),
        (82, 42, 2.2, 4),
        (92, 66, 2.3, 5),
        (114, 30, 2.4, 6),
        (124, 64, 2.0, 7),
        (146, 50, 2.1, 8),
        (150, 46, 1.5, 9),
        (152, 92, 2.2, 10),
        (144, 78, 2.3, 11),
    ):
        add_pebble(g, rx, ry, roof_z, rx=rr, ry=rr * 0.85, rz=rr * 0.85, seed=200 + rs)

    # 5. Four Corner Cylindrical Keep Turrets (SW, NW, NE intact; SE BROKEN!)
    add_turret(g, cx=7.5,   cy=11.0,  z_base=0, shaft_h=56, spire_h=18, r_shaft=7.4, broken=False, seed=11)
    add_turret(g, cx=200.5, cy=11.0,  z_base=0, shaft_h=34, spire_h=0,  r_shaft=7.4, broken=True,  seed=22)
    add_turret(g, cx=7.5,   cy=136.0, z_base=0, shaft_h=56, spire_h=18, r_shaft=7.4, broken=False, seed=33)
    add_turret(g, cx=200.5, cy=136.0, z_base=0, shaft_h=56, spire_h=18, r_shaft=7.4, broken=False, seed=44)

    # Subtle weathered moss patches near the keep base & broken SE turret
    add_moss_patch(g, 196, 14, 8, rx=5, ry=4, rz=6, seed=301)
    add_moss_patch(g, 14, 14, 6, rx=4, ry=4, rz=5, seed=307)
    add_moss_patch(g, 165, 11, 13, rx=4, ry=2, rz=3, seed=311)

    # 6. Second-Story Central Upper Tower (tx=27..36 -> vx=64..143, vy=54..106)
    ux0, ux1 = 64, 143
    uy0, uy1 = 54, 106
    uz0 = wall_h + 10
    ut_wall_h = 38
    uz1 = uz0 + ut_wall_h

    for z in range(uz0, uz1):
        dz = z - uz0
        for y in range(uy0, uy1 + 1):
            on_s = y <= uy0 + 4
            on_n = y >= uy1 - 4
            for x in range(ux0, ux1 + 1):
                on_w = x <= ux0 + 4
                on_e = x >= ux1 - 4
                if not (on_s or on_n or on_w or on_e):
                    if y in (uy0 + 8, uy1 - 8) and dz >= 14:
                        g.set(x, y, z, C_BLACK)
                    continue

                # Two deep recessed dark rectangular windows on south AND north faces
                in_win_l = 77 <= x <= 97 and 22 <= dz <= 34
                in_win_r = 110 <= x <= 130 and 22 <= dz <= 34
                if (on_s or on_n) and (in_win_l or in_win_r):
                    if (on_s and y == uy0 + 4) or (on_n and y == uy1 - 4):
                        g.set(x, y, z, C_BLACK)
                    continue

                if on_s:
                    face, u = "S", x
                elif on_n:
                    face, u = "N", x
                elif on_w:
                    face, u = "W", y
                else:
                    face, u = "E", y

                quoin = ((x <= ux0 + 2 or x >= ux1 - 2) and (y <= uy0 + 2 or y >= uy1 - 2)) and (
                    ((dz // 5) & 1) == 0
                )
                # Light peach stone window sills under the upper windows
                if (on_s or on_n) and 19 <= dz <= 21 and (76 <= x <= 98 or 109 <= x <= 131):
                    c = coping_color(x, y, is_hi_edge=(dz == 21), is_lo_edge=(dz == 19), seed=91)
                else:
                    c = brick_color(u, dz, face=face, seed=97, quoin=quoin, under_lip=(dz >= ut_wall_h - 2))
                g.set(x, y, z, c)

    # Small rubble pebbles resting on the upper tower's left window sill (as in GBA art!)
    add_pebble(g, 83, uy0 + 1, uz0 + 22, rx=2.0, ry=1.5, rz=1.6, seed=99)
    add_pebble(g, 60, uy0 + 18, roof_z, rx=2.4, ry=2.0, rz=2.0, seed=103)

    # Upper tower beveled grey-tan mansard roof (vz=104..118)
    add_mansard_roof(
        g,
        x0=ux0 - 2,
        x1=ux1 + 2,
        y0=uy0 - 2,
        y1=uy1 + 2,
        z0=uz1,
        z1=uz1 + 14,
        bevel=7,
        s_ports=(86, 121),
        side_slits=(68, 92),
        seed=109,
    )

    return g


# =============================================================================
# MODEL 2: South-West Wall, SW & West Gate Turrets, Open Left Wooden Door
# =============================================================================
def build_wall_sw():
    """136x56x60 SW turret + west front battlement wall + west gate turret +
    angled open left wooden door with brass handle + SW rubble & vines."""
    SX, SY, SZ = 136, 56, 60
    g = Grid(SX, SY, SZ)

    # Coordinates: tx=15..31 (vx=0..135), ty=42..48 (vy=0..55, ty=44 -> vy=32..39)
    wy0, wy1 = 29, 43  # 15 px thick battlement wall along ty=43.5..45.25
    wall_h = 36

    # 1. West front battlement wall (vx=12..92) with 2 open rectangular embrasures
    for z in range(wall_h):
        for y in range(wy0, wy1 + 1):
            for x in range(12, 93):
                # Two open through-wall embrasure windows (tx=18..19 and tx=22..23)
                in_win = (26 <= x <= 41 or 58 <= x <= 73) and (14 <= z <= 25)
                if in_win:
                    continue
                if z >= wall_h - 2:
                    c = coping_color(x, y, is_hi_edge=(y == wy1), is_lo_edge=(y == wy0), seed=211)
                elif 12 <= z <= 13 and (25 <= x <= 42 or 57 <= x <= 74):
                    c = coping_color(x, y, is_hi_edge=(z == 13 and y <= wy0 + 1), seed=213)
                else:
                    face = "S" if y <= wy0 + 1 else ("N" if y >= wy1 - 1 else "W")
                    c = brick_color(x, z, face=face, seed=217)
                g.set(x, y, z, c)

    # 2. SW outer corner turret (tx=16.0, ty=44.0 -> vx=8, vy=36) &
    #    West gatepost turret (tx=27.0, ty=44.0 -> vx=96, vy=36)
    add_turret(g, cx=8.0,  cy=36.0, z_base=0, shaft_h=38, spire_h=18, r_shaft=7.5, seed=221)
    add_turret(g, cx=96.0, cy=36.0, z_base=0, shaft_h=40, spire_h=18, r_shaft=7.6, seed=223)

    # 3. Standalone fallen brick block outside SW wall (tx=19..20, ty=46 -> vx=32..47, vy=16..23)
    for z in range(0, 9):
        for y in range(16, 24):
            for x in range(32, 48):
                if z == 8 and (x in (32, 47) or y in (16, 23)):
                    continue
                if z >= 7:
                    c = coping_color(x, y, is_hi_edge=(y == 22), seed=227)
                else:
                    c = brick_color(x, z, face=("S" if y == 16 else "N"), seed=229)
                g.set(x, y, z, c)

    # Low crumbled SW corner rubble masonry tucked south of SW turret (vx=8..27, vy=6..28)
    for bx0, bx1, by0, by1, bh, bs in (
        (8, 22, 16, 28, 12, 231),
        (10, 26, 6, 17, 7, 233),
    ):
        for z in range(bh):
            for y in range(by0, by1):
                for x in range(bx0, bx1):
                    if z >= bh - 2:
                        c = coping_color(x, y, is_hi_edge=(y == by1 - 1), seed=bs)
                    else:
                        c = brick_color(x, z, face="S", seed=bs)
                    g.set(x, y, z, c)

    # 4. Hanging green forest vines & creeping moss on the west end of the front wall
    add_vine_cluster(g, 14, wy0, wall_h - 1, 14, normal_axis="y", normal_sign=-1, span=14, seed=241, lush=True)
    add_vine_cluster(g, 16, wy1, wall_h - 1, 18, normal_axis="y", normal_sign=1, span=10, seed=243, lush=False)
    add_moss_patch(g, 14, 24, 10, rx=6, ry=5, rz=5, seed=247)
    add_moss_patch(g, 92, wy0, 8, rx=4, ry=2, rz=6, seed=251)

    # 5. Open Left Wooden Gate Door swung inward at ~34 deg (matches fallen_castle_door.vox!)
    # Hinged on east side of west gatepost turret (vx=104, vy=26), swinging (+x east, +y north)
    hinge_x, hinge_y = 103.5, 25.5
    door_w, door_h, door_t = 30.0, 44, 5.0
    ang = math.radians(34.0)
    ca, sa = math.cos(ang), math.sin(ang)  # along door width: (+ca, +sa), normal: (+sa, -ca)
    plank_seams = {5, 11, 17, 23, 28}
    handle_z = 22.0
    handle_r_out = 8.2
    handle_r_in = 5.4

    # Rasterize rotated wooden door smoothly by oversampling local (u, v) coordinates
    for z in range(door_h):
        for y in range(20, 52):
            for x in range(101, SX):
                dx = x + 0.5 - hinge_x
                dy = y + 0.5 - hinge_y
                u = dx * ca + dy * sa   # 0 (hinge) .. door_w (free east edge)
                v = dx * sa - dy * ca   # -door_t/2 .. +door_t/2 (door thickness)
                if u < 0.0 or u > door_w or abs(v) > door_t * 0.5 + 0.45:
                    continue

                ui = int(round(u))
                front = v > 0.4
                back = v < -0.4
                edge_u = u < 1.3 or u > door_w - 1.3
                edge_z = z <= 1 or z >= door_h - 2
                seam = ui in plank_seams and 2 <= z <= door_h - 3

                # Recessed plank grooves on front/back faces
                if seam and abs(v) > door_t * 0.5 - 0.6:
                    g.set(x, y, z, C_WOOD_DEEP)
                    continue

                # Raised golden semicircular brass handle/plate on free east edge (both faces!)
                dist_h = math.hypot(door_w - u, z + 0.5 - handle_z)
                if dist_h <= handle_r_out and (abs(v) >= door_t * 0.5 - 1.1):
                    rim = dist_h >= handle_r_in
                    if rim:
                        c = C_BRASS_HI if (z > handle_z and front) else (C_BRASS_MID if front else C_BRASS_SH)
                    else:
                        c = C_BRASS_DEEP if dist_h > handle_r_in - 1.3 else C_BRASS_MID
                    g.set(x, y, z, c)
                    # Raised 1-voxel proud brass dome lip
                    if dist_h <= handle_r_out - 1.2 and (front or back):
                        ox = int(round(x + (sa if front else -sa)))
                        oy = int(round(y + (-ca if front else ca)))
                        g.set(ox, oy, z, C_BRASS_HI if z > handle_z else C_BRASS_MID)
                    continue

                # Dark wrought-iron hinge straps near the hinge side (z=9..12, z=31..34)
                if u <= 9.5 and (9 <= z <= 12 or 31 <= z <= 34) and abs(v) >= door_t * 0.5 - 1.0:
                    c = C_SLATE_MD if (z in (10, 32) and ui % 3 != 0) else C_SLATE_DK
                    g.set(x, y, z, c)
                    continue

                # Timber board coloring matching fallen_castle_door.vox
                grain = int(h2(ui, z // 4, 263) * 5)
                if z >= door_h - 2:
                    c = C_WOOD_HI if z == door_h - 1 else C_WOOD_LIT
                elif z <= 1:
                    c = C_WOOD_DEEP if z == 0 else C_WOOD_DARK
                elif edge_u or edge_z:
                    c = C_WOOD_LIT if u < 1.3 else C_WOOD_SHADE
                elif seam:
                    c = C_WOOD_DEEP
                elif front:
                    if ui in (6, 12, 18, 24, 29):
                        c = C_WOOD_LIT if grain <= 2 else C_WOOD_MID
                    elif ui in (4, 10, 16, 22, 27):
                        c = C_WOOD_SHADE if grain <= 2 else C_WOOD_MID
                    else:
                        c = C_WOOD_LIT if grain == 0 else (C_WOOD_SHADE if grain == 4 else C_WOOD_MID)
                else:
                    c = C_WOOD_SHADE if grain <= 2 else C_WOOD_DARK
                g.set(x, y, z, c)

    return g


# =============================================================================
# MODEL 3: South-East Wall, East Gate Turret, Crumbled SE Breach & Lush Vines
# =============================================================================
def build_wall_se():
    """112x56x60 east gatepost turret + crumbling east front battlement wall +
    stepped SE outer rubble + lush creeping green vines."""
    SX, SY, SZ = 112, 56, 60
    g = Grid(SX, SY, SZ)

    # Coordinates: tx=36..49 (vx=0..111), ty=42..48 (vy=0..55)
    # East gatepost turret sits at tx=37.0, ty=43.75 -> vx=8, vy=38 (cleanly behind fallen door!)
    wy0, wy1 = 30, 44
    wall_h = 36

    # 1. East front battlement wall (vx=12..70 -> tx=37.5..44.75), crumbling east!
    for x in range(12, 71):
        # Full height to vx=44, then steps down jaggedly toward the open east alley gap (tx=45..46)
        if x <= 44:
            col_h = wall_h
        elif x <= 51:
            col_h = 30
        elif x <= 58:
            col_h = 22
        elif x <= 64:
            col_h = 15
        else:
            col_h = 9
        # Subtle irregular jagged brick teeth along the crumbling slope
        if x > 44:
            col_h += int((h2(x // 3, 5, 313) - 0.5) * 4.0)
        for z in range(col_h):
            for y in range(wy0, wy1 + 1):
                # Open rectangular window embrasure (tx=39..40 -> vx=24..39)
                if 24 <= x <= 39 and 14 <= z <= 25:
                    continue
                # Crumble away north/south edges slightly near broken tip
                if x > 56 and z > col_h - 4 and (y == wy0 or y == wy1):
                    if h2(x, y, 317) < 0.45:
                        continue
                if z >= col_h - 2:
                    c = coping_color(x, y, is_hi_edge=(y == wy1), is_lo_edge=(y == wy0), seed=319)
                elif 12 <= z <= 13 and 23 <= x <= 40:
                    c = coping_color(x, y, is_hi_edge=(z == 13 and y <= wy0 + 1), seed=321)
                else:
                    face = "S" if y <= wy0 + 1 else ("N" if y >= wy1 - 1 else "E")
                    c = brick_color(x, z, face=face, seed=323)
                g.set(x, y, z, c)

    # 2. East gatepost turret (tx=37.0, ty=43.75 -> vx=8, vy=38)
    add_turret(g, cx=8.0, cy=38.0, z_base=0, shaft_h=40, spire_h=18, r_shaft=7.5, seed=331)

    # 3. Crumbled SE outer corner ruin tail (tx=44.5..49.0, ty=45..48)
    # Leaves tx=45..46, ty=43..44 (vx=72..87, vy=32..47) 100% OPEN for east alley!
    # Connects cleanly to east outer curtain wall at vx=89..102, vy=28..44!
    se_blocks = [
        # East wall stub stepping down at SE corner (tx=47..48, ty=43.5..46)
        (89, 104, 24, 44, 22, 341),
        (92, 108, 22, 34, 15, 343),
        # Stepped crumbled wall spilling south-west & south-east (ty=45..48)
        (72, 96,  14, 28, 13, 347),
        (78, 106, 8,  20, 9,  349),
        (66, 82,  4,  15, 7,  353),
        (88, 104, 2,  11, 6,  359),
    ]
    for bx0, bx1, by0, by1, bh, bs in se_blocks:
        for x in range(bx0, bx1):
            for y in range(by0, by1):
                local_h = bh + int((h2(x // 4, y // 4, bs) - 0.5) * 3.0)
                local_h = max(3, local_h)
                for z in range(local_h):
                    if z >= local_h - 2:
                        c = coping_color(x, y, is_hi_edge=(y >= by1 - 2), is_lo_edge=(y <= by0 + 1), seed=bs)
                    else:
                        face = "S" if y <= by0 + 2 else ("E" if x >= bx1 - 2 else "N")
                        c = brick_color(x + y, z, face=face, seed=bs)
                    g.set(x, y, z, c)

    # Scattered tumbled brick rubble around the SE breach
    add_pebble(g, 69, 28, 0, rx=2.6, ry=2.2, rz=2.4, seed=361)
    add_pebble(g, 83, 27, 12, rx=2.2, ry=1.8, rz=2.0, seed=367)
    add_pebble(g, 99, 18, 9, rx=2.5, ry=2.0, rz=2.2, seed=373)

    # 4. Lush hanging green vines & creeping moss draped across the crumbling breach & SE steps
    add_vine_cluster(g, 43, wy0, 31, 8,  normal_axis="y", normal_sign=-1, span=22, seed=381, lush=True)
    add_vine_cluster(g, 46, wy1, 29, 10, normal_axis="y", normal_sign=1,  span=18, seed=383, lush=True)
    add_vine_cluster(g, 89, 24,  21, 5,  normal_axis="y", normal_sign=-1, span=15, seed=389, lush=True)
    add_vine_cluster(g, 103, 24, 21, 6,  normal_axis="x", normal_sign=1,  span=18, seed=397, lush=True)
    add_moss_patch(g, 56, 37, 20, rx=9, ry=6, rz=6, seed=401)
    add_moss_patch(g, 92, 22, 14, rx=8, ry=7, rz=6, seed=409)
    add_moss_patch(g, 82, 12, 9,  rx=7, ry=5, rz=4, seed=419)
    add_moss_patch(g, 14, wy0, 7, rx=4, ry=2, rz=5, seed=421)

    return g


# =============================================================================
# MODEL 4: West Outer Curtain Wall + NW Corner Turret (x=15..16, y=17..43)
# =============================================================================
def build_wall_w():
    """16x216x62 NW corner turret + west outer perimeter curtain wall."""
    SX, SY, SZ = 16, 216, 62
    g = Grid(SX, SY, SZ)

    # West perimeter wall: vx=2..14 (13 px thick), vy=0..204 (ty=18.5..43.9)
    wall_h = 38
    for y in range(0, 205):
        # Gentle ruin wear / subtle parapet dips along the long wall
        wear = 0
        if (48 <= y <= 55) or (118 <= y <= 125) or (162 <= y <= 167):
            wear = 3
        col_h = wall_h - wear
        for z in range(col_h):
            for x in range(2, 15):
                if z >= col_h - 2:
                    c = coping_color(x, y, is_hi_edge=(x == 2), is_lo_edge=(x == 14), seed=501)
                else:
                    face = "W" if x <= 4 else "E"
                    c = brick_color(y, z, face=face, seed=503)
                g.set(x, y, z, c)

    # NW outer corner turret at ty=18.5 -> vy=204
    add_turret(g, cx=8.0, cy=204.0, z_base=0, shaft_h=42, spire_h=18, r_shaft=7.5, seed=509)

    # Creeping moss & vines along west curtain wall crevices
    add_vine_cluster(g, 2, 42,  wall_h - 2, 16, normal_axis="x", normal_sign=-1, span=16, seed=521, lush=False)
    add_vine_cluster(g, 2, 114, wall_h - 2, 18, normal_axis="x", normal_sign=-1, span=14, seed=523, lush=False)
    add_vine_cluster(g, 14, 78, wall_h - 2, 20, normal_axis="x", normal_sign=1,  span=12, seed=541, lush=False)
    add_moss_patch(g, 4, 155, 10, rx=3, ry=8, rz=7, seed=547)
    add_moss_patch(g, 12, 24, 12, rx=3, ry=7, rz=6, seed=557)

    return g


# =============================================================================
# MODEL 5: East Outer Curtain Wall + NE Corner Turret (x=47..48, y=17..44)
# =============================================================================
def build_wall_e():
    """16x224x62 NE corner turret + east outer perimeter curtain wall."""
    SX, SY, SZ = 16, 224, 62
    g = Grid(SX, SY, SZ)

    # East perimeter wall: vx=1..13 (13 px thick), vy=0..212 (ty=18.5..44.9)
    wall_h = 38
    for y in range(0, 213):
        # Smoothly step down at the very south end (vy=0..22) to join crumbled SE corner!
        if y < 22:
            col_h = 22 + int((y / 22.0) * 16)
        else:
            wear = 3 if ((64 <= y <= 71) or (136 <= y <= 143)) else 0
            col_h = wall_h - wear
        for z in range(col_h):
            for x in range(1, 14):
                if z >= col_h - 2:
                    c = coping_color(x, y, is_hi_edge=(x == 1), is_lo_edge=(x == 13), seed=601)
                else:
                    face = "W" if x <= 3 else "E"
                    c = brick_color(y, z, face=face, seed=607)
                g.set(x, y, z, c)

    # NE outer corner turret at ty=18.5 -> vy=212
    add_turret(g, cx=8.0, cy=212.0, z_base=0, shaft_h=42, spire_h=18, r_shaft=7.5, seed=613)

    # Creeping moss & hanging vines (lush near the crumbling SE south end!)
    add_vine_cluster(g, 13, 6,   30, 10, normal_axis="x", normal_sign=1,  span=20, seed=617, lush=True)
    add_vine_cluster(g, 1,  8,   30, 12, normal_axis="x", normal_sign=-1, span=16, seed=619, lush=True)
    add_vine_cluster(g, 13, 128, wall_h - 2, 18, normal_axis="x", normal_sign=1, span=14, seed=631, lush=False)
    add_moss_patch(g, 11, 68, 12, rx=3, ry=8, rz=7, seed=641)
    add_moss_patch(g, 3, 168, 9,  rx=3, ry=7, rz=6, seed=643)

    return g


# =============================================================================
# MODEL 6: North Outer Curtain Wall + Twin Rear Turrets (x=16.5..47.5, y=17..19)
# =============================================================================
def build_wall_n():
    """248x24x64 north outer perimeter curtain wall + 2 rear flanking turrets."""
    SX, SY, SZ = 248, 24, 64
    g = Grid(SX, SY, SZ)

    # North curtain wall spans vx=0..247 (world_x 132..380, tucking into NW & NE turrets)
    # vy=5..19 (15 px thick centered at ty=18.5)
    wall_h = 42
    for x in range(0, SX):
        wear = 3 if ((34 <= x <= 42) or (204 <= x <= 212)) else 0
        col_h = wall_h - wear
        for z in range(col_h):
            for y in range(5, 20):
                if z >= col_h - 2:
                    c = coping_color(x, y, is_hi_edge=(y == 19), is_lo_edge=(y == 5), seed=701)
                else:
                    face = "S" if y <= 7 else "N"
                    c = brick_color(x, z, face=face, seed=709)
                g.set(x, y, z, c)

    # Two rear flanking turrets on the north wall beside the keep's upper tower
    # world_x=212 (tx=26.5 -> vx=80) and world_x=300 (tx=37.5 -> vx=168)
    add_turret(g, cx=80.0,  cy=12.0, z_base=0, shaft_h=44, spire_h=18, r_shaft=7.5, seed=719)
    add_turret(g, cx=168.0, cy=12.0, z_base=0, shaft_h=44, spire_h=18, r_shaft=7.5, seed=727)

    # Creeping moss & hanging vines on the exterior north face (visible when orbiting behind!)
    add_vine_cluster(g, 26,  19, wall_h - 2, 16, normal_axis="y", normal_sign=1, span=18, seed=733, lush=False)
    add_vine_cluster(g, 114, 19, wall_h - 2, 18, normal_axis="y", normal_sign=1, span=20, seed=739, lush=False)
    add_vine_cluster(g, 198, 19, wall_h - 2, 16, normal_axis="y", normal_sign=1, span=18, seed=743, lush=False)
    add_moss_patch(g, 52,  18, 10, rx=7, ry=3, rz=6, seed=751)
    add_moss_patch(g, 190, 18, 12, rx=7, ry=3, rz=6, seed=757)

    return g


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    build_keep().save("forest_ruin_keep.vox")
    build_wall_sw().save("forest_ruin_wall_sw.vox")
    build_wall_se().save("forest_ruin_wall_se.vox")
    build_wall_w().save("forest_ruin_wall_w.vox")
    build_wall_e().save("forest_ruin_wall_e.vox")
    build_wall_n().save("forest_ruin_wall_n.vox")


if __name__ == "__main__":
    main()
