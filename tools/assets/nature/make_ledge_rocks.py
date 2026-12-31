#!/usr/bin/env python3
"""Generate cliff-edge rocks for maps 13/5 and 7/21 in assets/models/nature/.

Run from the repository root:
  python3 tools/assets/nature/make_ledge_rocks.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import clamp, h3, hollow_interior, write_vox  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
ASSETS = ROOT / "assets"


def fbm3(x, y, z, seed=0):
    """Smooth trilinear value noise in [0, 1] built from voxlib.h3."""
    ix, iy, iz = math.floor(x), math.floor(y), math.floor(z)
    fx, fy, fz = x - ix, y - iy, z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)
    c000 = h3(ix, iy, iz, seed)
    c100 = h3(ix + 1, iy, iz, seed)
    c010 = h3(ix, iy + 1, iz, seed)
    c110 = h3(ix + 1, iy + 1, iz, seed)
    c001 = h3(ix, iy, iz + 1, seed)
    c101 = h3(ix + 1, iy, iz + 1, seed)
    c011 = h3(ix, iy + 1, iz + 1, seed)
    c111 = h3(ix + 1, iy + 1, iz + 1, seed)
    x00 = c000 + (c100 - c000) * ux
    x10 = c010 + (c110 - c010) * ux
    x01 = c001 + (c101 - c001) * ux
    x11 = c011 + (c111 - c011) * ux
    y0 = x00 + (x10 - x00) * uy
    y1 = x01 + (x11 - x01) * uy
    return y0 + (y1 - y0) * uz


def save_rgb_dict(path, sx, sy, sz, grid):
    """Quantize exact RGB dict {(x,y,z): (r,g,b)} to a hollowed .vox file."""
    pal = []
    idx = {}
    data = bytearray(sx * sy * sz)
    sxy = sx * sy
    for (x, y, z), c in grid.items():
        if not (0 <= x < sx and 0 <= y < sy and 0 <= z < sz):
            continue
        ci = idx.get(c)
        if ci is None:
            pal.append(c)
            ci = len(pal)
            idx[c] = ci
            if ci > 255:
                raise ValueError(f"Palette overflow (>255 colors) for {path}")
        data[z * sxy + y * sx + x] = ci
    hollow = hollow_interior(sx, sy, sz, data)
    n = write_vox(str(path), sx, sy, sz, hollow, pal)
    print(f"{path.relative_to(ROOT)}: {sx}x{sy}x{sz}  {n} voxels  {len(pal)} colors")


def _seal_dict(g):
    """Keep the main connected rock mass (discard tiny detached tips) and shift z>=0."""
    if not g:
        return g
    start = min(g, key=lambda p: p[2])
    seen = {start}
    stack = [start]
    while stack:
        x, y, z = stack.pop()
        for nb in ((x + 1, y, z), (x - 1, y, z), (x, y + 1, z),
                   (x, y - 1, z), (x, y, z + 1), (x, y, z - 1)):
            if nb in g and nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return {p: g[p] for p in seen}


def _save_centered_rock(path, g):
    """Crop tightly with z=0 at bottom and write via save_rgb_dict."""
    g = _seal_dict(g)
    xs = [p[0] for p in g]
    ys = [p[1] for p in g]
    zs = [p[2] for p in g]
    x0, y0, z0 = min(xs), min(ys), min(zs)
    sx, sy, sz = max(xs) - x0 + 1, max(ys) - y0 + 1, max(zs) - z0 + 1
    shifted = {(x - x0, y - y0, z - z0): c for (x, y, z), c in g.items()}
    save_rgb_dict(path, sx, sy, sz, shifted)


def build_snow_ledged_rock():
    """Build the snow-ledged brown crag rock for maps 13/5 and 14/0."""
    # Sampled from the 13/5 rock art.
    ROCK = (
        (41, 41, 41),     # 0: charcoal crevice / steep east base shadow
        (98, 57, 32),     # 1: deepest umber
        (123, 57, 0),     # 2: dark shadow brown
        (139, 82, 41),    # 3: shaded mid-dark brown
        (189, 106, 41),   # 4: warm mid brown
        (205, 131, 82),   # 5: lit tan-brown
        (222, 164, 131),  # 6: bright tan facet
        (255, 205, 148),  # 7: sunlit west-ridge highlight
        (255, 238, 213),  # 8: sharpest sunlit crest
    )
    SNOW = (
        (148, 205, 255),  # 0: icy blue snow shadow / pocket shade
        (213, 238, 255),  # 1: cool shaded snow
        (255, 255, 255),  # 2: crisp sunlit snow
    )

    # Stepped angular crag shards: (cx, cy, z_base, z_top, rx, ry, seed, sides, lean_x, lean_y)
    # Steep cliff-like vertical facets + stepped flat-ish ledges so snow settles cleanly on steps.
    shards = (
        # 0: Main tall eastern brown spire (steep angular faces, rises to z=25)
        (4.0,  1.2, 0, 25, 6.2, 6.2, 17, 6, -0.09, 0.04),
        # 1: Front-center lower crag spur (projects south, stepped ledge at z~14)
        (-1.0, -3.5, 0, 15, 5.2, 5.0, 31, 6,  0.05, -0.05),
        # 2: Curving sunlit pale-tan west rib (stepped shoulder at z~16, creates gully pocket!)
        (-6.8, -0.5, 0, 16, 4.0, 4.8, 43, 6,  0.14,  0.03),
        # 3: Rear-north crag buttress (solid faceted back mass, stepped top at z~19)
        (-1.2,  4.4, 0, 19, 6.2, 4.4, 59, 6,  0.04, -0.04),
        # 4: Steep east ankle buttress (deep charcoal-umber lower-right shadow)
        (8.0, -1.2, 0, 11, 3.6, 4.2, 71, 5, -0.06,  0.02),
        # 5: Mid-west saddle ledge bridging west rib to rear buttress (holds the snow pocket!)
        (-3.2,  0.4, 0, 11, 4.2, 4.4, 83, 6,  0.02,  0.00),
    )

    owner = {}  # (x, y, z) -> (shard_idx, nx, ny, nz, fi, dist, z_top)
    for si, (cx, cy, z0, z1, rx, ry, seed, sides, lean_x, lean_y) in enumerate(shards):
        # Build steep faceted angular prisms that bevel sharply near their stepped tops
        angles = [(i + 0.32 * h3(i, si, 1, seed)) * math.tau / sides for i in range(sides)]
        radii_j = [0.90 + 0.22 * h3(i, si, 2, seed) for i in range(sides)]
        for z in range(z0, z1 + 1):
            t = (z - z0) / max(1.0, z1 - z0)
            # Steep angular rock wall tapering gradually, then stepping sharply inward near z1
            taper = (1.0 - 0.34 * (t ** 1.35)) * (1.0 - 0.35 * max(0.0, (t - 0.78) / 0.22) ** 1.6)
            crx = max(1.4, rx * taper)
            cry = max(1.4, ry * taper)
            lcx = cx + lean_x * z
            lcy = cy + lean_y * z
            # Slight rocky step-notch wobble along height
            notch = 1.0 + 0.08 * math.sin(z * 0.75 + seed)
            for y in range(int(math.floor(lcy - cry * 1.3)), int(math.ceil(lcy + cry * 1.3)) + 1):
                for x in range(int(math.floor(lcx - crx * 1.3)), int(math.ceil(lcx + crx * 1.3)) + 1):
                    u = (x - lcx) / (crx * notch)
                    v = (y - lcy) / (cry * notch)
                    # Faceted polygonal cross-section via max dot against side normals
                    dists = [(math.cos(a) * u + math.sin(a) * v) / rj for a, rj in zip(angles, radii_j)]
                    d = max(dists)
                    # Also top bevel cut
                    top_d = (z - z1 + 1.2 + 1.2 * math.sin(x * 0.55 + y * 0.45 + seed)) / 2.2
                    if d > 1.0 or top_d > 1.0:
                        continue
                    fi = dists.index(d)
                    if top_d > d:
                        nx, ny, nz = 0.0, 0.0, 1.0
                    else:
                        a = angles[fi]
                        nx, ny = math.cos(a) * 0.92, math.sin(a) * 0.92
                        nz = 0.38 if t > 0.75 else 0.14
                    prev = owner.get((x, y, z))
                    if prev is None or d < prev[5]:
                        owner[x, y, z] = (si, nx, ny, nz, fi, d, z1)

    g = {}
    for (x, y, z), (si, nx, ny, nz, fi, d, z1) in owner.items():
        # Strong west-lit warm brown rock shading matching 13/5 cliff & rock art!
        light = -0.68 * nx - 0.18 * ny + 0.36 * nz
        facet_var = (h3(si, fi, 0, 89) - 0.5) * 1.3
        # Vertical crag fluting (like snowy_cliff in make_field_rocks.py)
        flute = (fbm3(x * 0.52, y * 0.52, z * 0.16, 97) - 0.5) * 1.4
        ew = -0.18 * x
        shade = 4.0 + 2.4 * light + 0.55 * ew + facet_var + flute

        # Crisp dark crevices where two shards meet
        for ox, oy in ((1, 0), (-1, 0), (0, -1)):
            nb = owner.get((x + ox, y + oy, z))
            if nb is not None and nb[0] != si:
                shade -= 1.8
                break

        # Steep lower-east flank & east buttress drop into deep umber / charcoal (41,41,41)!
        if (si == 4 or (x >= 5 and nx > 0.30)) and z <= 14:
            shade -= 2.3
        # Sunlit pale-tan highlight on western rib's outer ridge
        if si == 2 and nx < -0.25 and z >= 3:
            shade += 1.6
        # Darken base contact slightly
        if z == 0:
            shade -= 0.8

        col = ROCK[clamp(round(shade), 0, len(ROCK) - 1)]

        # Snow ONLY on flat stepped ledges and tucked into the west-to-main saddle shelf!
        # Keep steep vertical walls AND main brown crag front/sides bare rich brown rock!
        air_above = (x, y, z + 1) not in owner
        air_2 = (x, y, z + 2) not in owner
        sn = fbm3(x * 0.35, y * 0.35, z * 0.28, 103)

        # 1) Snow pocket banked on the saddle shelf (si == 5) between west rib & main crag!
        in_saddle = (si == 5 and air_2 and z >= 7)
        # 2) Narrow snow caps on the flat horizontal top ledges (within 1-2 px of shard top)
        on_step_ledge = (
            air_above
            and (
                (si == 3 and z >= 16 and sn > 0.30)            # rear upper snow shoulder
                or (si == 0 and z >= 23 and x <= 4 and sn > 0.48)  # tiny peak dusting on west side
                or (si == 2 and z >= 14 and x >= -7 and sn > 0.42) # small cap on west rib top
                or (si == 1 and z >= 13 and y >= -3 and sn > 0.50) # tiny shelf on front spur
            )
        )
        # 3) Tiny snow lip tucked on any horizontal inward step below a taller shard
        at_cliff_step = (
            air_above
            and z >= 6
            and sn > 0.45
            and any((x + ox, y + oy, z + 2) in owner for ox, oy in ((1, 0), (0, 1), (-1, 0)))
        )

        if in_saddle or on_step_ledge or at_cliff_step:
            if air_above and nx < 0.25:
                col = SNOW[2]
            elif air_above or sn > 0.50:
                col = SNOW[1]
            else:
                col = SNOW[0]
        g[x, y, z] = col

    # Thin crisp 1-voxel snow drift ONLY on the white saddle & flat horizontal snow ledges
    drift = {}
    for (x, y, z), c in g.items():
        if c == SNOW[2] and (x, y, z + 1) not in g and 8 <= z <= 21:
            if fbm3(x * 0.40, y * 0.40, z * 0.3, 113) > 0.52:
                drift[x, y, z + 1] = SNOW[2]
    g.update(drift)

    _save_centered_rock(
        ASSETS / "models" / "nature" / "snow_ledged_rock.vox",
        g,
    )


def build_hollow_brown_rock():
    """Build the fluted brown sandstone boulder for map 7/21."""
    # Sampled from the 7/21 rock art.
    SAND = (
        (41, 41, 41),     # 0: charcoal deep shadow / steep lower-east flank
        (98, 57, 32),     # 1: deepest umber
        (123, 57, 0),     # 2: dark shadow brown
        (139, 82, 41),    # 3: shaded brown
        (172, 98, 65),    # 4: warm reddish sandstone
        (189, 106, 41),   # 5: warm ochre-brown
        (205, 131, 82),   # 6: lit tan sandstone
        (222, 164, 131),  # 7: pale sunlit tan
        (255, 205, 148),  # 8: bright sunlit crest
        (255, 238, 213),  # 9: sharpest cream highlight
    )

    # Interlocking angular rock masses: (cx, cy, z0, z1, rx, ry, seed, sides, lean_x, lean_y)
    # Chunky broad-crowned ~23x19x19 px sandstone boulder with a crisp central front cleft.
    shards = (
        # 0: Main east-center sandstone body (broad flat-rounded crown, z=0..19)
        (2.4,  0.6, 0, 19, 7.2, 6.6, 19, 7, -0.04,  0.02),
        # 1: Lit west-center vertical pillar (left of central cleft, z=0..18)
        (-3.6, -1.4, 0, 18, 5.6, 5.4, 37, 7,  0.06,  0.03),
        # 2: Sunlit lower-west shoulder buttress (curves down at left edge, z=0..14)
        (-7.2, -1.0, 0, 14, 4.0, 4.6, 53, 6,  0.08,  0.02),
        # 3: Steep dark east shadow buttress (deep charcoal-umber lower-right base, z=0..12)
        (7.4, -0.6, 0, 12, 4.0, 5.0, 67, 6, -0.09,  0.00),
        # 4: Rear north sandstone mass (solid faceted 3D bulk from behind & sides, z=0..17)
        (-0.8,  4.2, 0, 17, 7.6, 4.6, 83, 7,  0.02, -0.05),
        # 5: Low front-center toe stone tucked below the cleft (z=0..9)
        (0.2, -4.6, 0,  9, 4.8, 3.4, 97, 6,  0.00,  0.03),
    )

    owner = {}  # (x, y, z) -> (si, nx, ny, nz, fi, d, z1)
    for si, (cx, cy, z0, z1, rx, ry, seed, sides, lean_x, lean_y) in enumerate(shards):
        angles = [(i + 0.30 * h3(i, si, 1, seed)) * math.tau / sides for i in range(sides)]
        radii_j = [0.91 + 0.19 * h3(i, si, 2, seed) for i in range(sides)]
        for z in range(z0, z1 + 1):
            t = (z - z0) / max(1.0, z1 - z0)
            # Broad chunky sandstone shoulders, gentle taper, rounded-flat rocky crown
            taper = (1.0 - 0.16 * (t ** 1.4)) * (1.0 - 0.30 * max(0.0, (t - 0.72) / 0.28) ** 1.6)
            crx = max(1.6, rx * taper)
            cry = max(1.6, ry * taper)
            lcx = cx + lean_x * z
            lcy = cy + lean_y * z
            notch = 1.0 + 0.06 * math.sin(z * 0.65 + seed)
            for y in range(int(math.floor(lcy - cry * 1.3)), int(math.ceil(lcy + cry * 1.3)) + 1):
                for x in range(int(math.floor(lcx - crx * 1.3)), int(math.ceil(lcx + crx * 1.3)) + 1):
                    u = (x - lcx) / (crx * notch)
                    v = (y - lcy) / (cry * notch)
                    dists = [(math.cos(a) * u + math.sin(a) * v) / rj for a, rj in zip(angles, radii_j)]
                    d = max(dists)
                    top_d = (z - z1 + 1.4 + 1.0 * math.sin(x * 0.5 + y * 0.45 + seed)) / 2.4
                    if d > 1.0 or top_d > 1.0:
                        continue
                    fi = dists.index(d)
                    if top_d > d:
                        nx, ny, nz = 0.0, 0.0, 1.0
                    else:
                        a = angles[fi]
                        nx, ny = math.cos(a) * 0.90, math.sin(a) * 0.90
                        nz = 0.44 if t > 0.68 else 0.16
                    prev = owner.get((x, y, z))
                    if prev is None or d < prev[5]:
                        owner[x, y, z] = (si, nx, ny, nz, fi, d, z1)

    g = {}
    for (x, y, z), (si, nx, ny, nz, fi, d, z1) in owner.items():
        # Warm upper-west sandstone shading (avoid over-bleaching west side under engine sun)
        light = -0.60 * nx - 0.14 * ny + 0.44 * nz
        facet_var = (h3(si, fi, 0, 109) - 0.5) * 1.2
        flute = (fbm3(x * 0.50, y * 0.50, z * 0.16, 117) - 0.5) * 1.4
        ew = -0.15 * x
        shade = 4.6 + 2.3 * light + 0.55 * ew + facet_var + flute

        # Crisp vertical central cleft where west pillar (1) meets main east body (0)
        for ox, oy in ((1, 0), (-1, 0), (0, -1)):
            nb = owner.get((x + ox, y + oy, z))
            if nb is not None and nb[0] != si:
                shade -= 2.1 if {si, nb[0]} == {0, 1} else 1.5
                break

        # Steep dark charcoal-umber east shadow flank (matches lower-right dark face in art!)
        if (si == 3 or (x >= 5 and nx > 0.28)) and z <= 13:
            shade -= 2.6
        # Warm sunlit highlight along west shoulder crest & upper-left top
        if (si == 2 and nx < -0.30 and z >= 5) or (z >= 16 and x <= 0 and (x, y, z + 1) not in owner):
            shade += 0.7
        if z == 0:
            shade -= 0.7

        g[x, y, z] = SAND[clamp(round(shade), 0, len(SAND) - 1)]

    _save_centered_rock(
        ASSETS / "models" / "nature" / "hollow_brown_rock.vox",
        g,
    )


def main():
    build_snow_ledged_rock()
    build_hollow_brown_rock()


if __name__ == "__main__":
    main()
