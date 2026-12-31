#!/usr/bin/env python3
"""Generate collectible gallery vases (4/49), dino egg (8/59), and bio-pods (10/8) at scale 0.5.

Writes into assets/models/props/collectibles/.

Run from the repository root:
  python3 tools/assets/props/make_collectibles.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, clamp, h3, hollow_interior, set_vox, write_vox  # noqa: E402

OUT_DIR = os.path.join("assets", "models", "props", "collectibles")


def _shade(rgb, factor):
    return tuple(min(255, max(0, int(round(c * factor)))) for c in rgb)


# ---------------------------------------------------------------------------
# Glazed gallery vases
VASE_RAMPS = {
    # Sampled from 4/49 BG2 tiles (west_white / west_green)
    "white": (
        (41, 41, 41),
        (90, 90, 90),
        (123, 123, 123),
        (189, 189, 189),
        (222, 222, 222),
        (255, 255, 255),
    ),
    "green": (
        (24, 65, 0),
        (0, 123, 0),
        (0, 156, 0),
        (0, 222, 0),
        (90, 255, 90),
        (213, 255, 213),
    ),
}

def build_vase(color_name):
    ramp = VASE_RAMPS[color_name]
    g = RgbGrid(24, 24, 42)
    # Flared foot, round belly, a pinched neck and the rolled lip.
    profile = (8, 8, 7, 7, 8, 9, 10, 10, 11, 11, 11.5, 11.5,
               12, 12, 12, 12, 12, 12, 12, 11.5, 11.5, 11, 10, 10,
               9, 8, 7, 6, 5, 5, 5, 5, 5, 6, 6, 7, 8, 9, 10, 10, 10, 9)
    for z, radius in enumerate(profile):
        for y in range(24):
            for x in range(24):
                u, v = x-11.5, y-11.5
                d = math.hypot(u, v)
                a = math.atan2(v, u)
                # Repeated S-scrolls around the shoulder and belly.
                w = math.cos(5*a + 1.6*math.sin((z-15)*.39))
                raised = 6 <= z <= 24 and w > .48
                if d > radius + .65*raised or (z > 3 and d < radius-3):
                    continue
                tone = 3 - (u+v*.45)/radius
                if d < radius-1.6 and z > 3:
                    tone = 1
                elif z in (2, 5, 26, 31, 37):
                    tone -= 1
                elif raised or z in (1, 27, 32, 40, 41):
                    tone += 1
                elif 6 <= z <= 24 and w < -.35:
                    tone -= 1
                g.set(x, y, z, ramp[clamp(round(tone), 0, 5)])
    return g.done()


# Spotted dinosaur nest egg (46 x 42 x 54 @ scale 0.5, sprite 409a370194e9a5f2, area 8/59).
def build_dino_egg():
    sx, sy, sz = 46, 42, 54
    data = bytearray(sx * sy * sz)
    pal = [
        # Shell ramp (1..8): deep contour -> pearl white specular
        (90, 90, 94),     # 1: dark rim / bottom contact shade
        (124, 124, 128),  # 2: deep shaded shell
        (152, 152, 154),  # 3: shaded shell
        (178, 178, 178),  # 4: mid-cool eggshell
        (202, 202, 200),  # 5: mid-light eggshell
        (224, 224, 220),  # 6: sunlit pearl shell
        (246, 246, 238),  # 7: bright ivory highlight
        (255, 255, 255),  # 8: peak specular white
        # Amber/ochre organic spots (9..16): burnt core -> cream halo
        (114, 58, 22),    # 9: shaded burnt-umber spot core
        (152, 78, 24),    # 10: rich rust-orange spot core
        (184, 114, 44),   # 11: warm amber spot
        (197, 148, 82),   # 12: golden-ochre mid spot
        (172, 160, 116),  # 13: shaded khaki spot rim
        (205, 189, 123),  # 14: warm tan spot rim
        (232, 214, 158),  # 15: pale cream-tan outer halo
        (246, 230, 184),  # 16: sunlit cream spot highlight
    ]

    cx, cy = sx * 0.5, sy * 0.5
    # Organic spot centres on the unit sphere (azimuth deg, elev u in [-1, 1], radius)
    # Placed so the front (-y) matches the 2D art's signature spots (upper-left crown,
    # right-mid large blotch, lower-center base, lower-left/right flecks) and continues
    # naturally around the sides and back.
    spots = [
        # Front (-y, azimuth ~ -90 deg)
        (-102.0,  0.66, 0.44),   # upper-left crown spot
        ( -42.0,  0.14, 0.50),   # prominent right-flank amber blotch
        (-146.0,  0.18, 0.34),   # left-shoulder spot
        (-136.0, -0.34, 0.30),   # lower-left spot
        ( -96.0, -0.78, 0.48),   # bottom-center rich rust-amber spot
        ( -54.0, -0.58, 0.34),   # lower-right spot
        ( -88.0,  0.02, 0.24),   # faint central warm freckle
        ( -72.0, -0.26, 0.22),   # mid-lower small fleck
        # Sides & Back (360-degree coverage)
        (  12.0,  0.46, 0.42),
        (  38.0, -0.28, 0.38),
        (  84.0,  0.54, 0.46),
        ( 106.0, -0.08, 0.44),
        (  72.0, -0.64, 0.40),
        ( 152.0,  0.34, 0.42),
        ( 168.0, -0.38, 0.36),
        ( 132.0, -0.72, 0.34),
    ]
    spot_vecs = []
    for az_deg, u_elev, rad in spots:
        az = math.radians(az_deg)
        r_h = math.sqrt(max(0.0, 1.0 - u_elev * u_elev))
        spot_vecs.append((r_h * math.cos(az), r_h * math.sin(az), u_elev, rad))

    # Light direction slightly upper-front-right (matching the bright upper-center-right shine)
    lx, ly, lz = 0.14, -0.74, 0.66
    llen = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / llen, ly / llen, lz / llen

    for z in range(sz):
        # Normalized height u in [-1, 1]; slightly settled base at z=0
        u = (z + 0.5) / (sz * 0.5) - 1.0
        # Classic ovoid taper: fuller lower half (around u=-0.22), narrower rounded apex
        taper = 1.0 - 0.16 * u - 0.04 * u * u
        rx = (sx * 0.485) * taper
        ry = (sy * 0.485) * taper
        # Vertical dome term
        vert = u * u
        if vert >= 1.0:
            continue
        r_scale = math.sqrt(1.0 - vert)
        # Flatten the bottom 2 voxels slightly so the egg rests stably on the nest floor
        if z < 3:
            r_scale = max(r_scale, 0.46 + 0.10 * z)

        ax = rx * r_scale
        ay = ry * r_scale
        if ax < 0.5 or ay < 0.5:
            continue

        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                dist2 = (dx / ax) ** 2 + (dy / ay) ** 2
                if dist2 > 1.0:
                    continue

                # Approximate outward normal on ovoid surface
                nx = dx / max(1.0, rx)
                ny = dy / max(1.0, ry)
                nz = u * 1.12
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

                # Evaluate organic speckled spot field
                best_spot = 0.0
                for svx, svy, svz, srad in spot_vecs:
                    dot = clamp(nx * svx + ny * svy + nz * svz, -1.0, 1.0)
                    ang_d = math.acos(dot)
                    wobble = (h3(x // 3, y // 3, z // 3, 45) - 0.5) * 0.14
                    t_spot = 1.0 - (ang_d + wobble) / srad
                    if t_spot > best_spot:
                        best_spot = t_spot

                # Diffuse + gentle specular + floor AO
                ndotl = nx * lx + ny * ly + nz * lz
                # Specular peak right on upper-front-center
                hx, hy, hz = 0.16, -0.78, 0.60
                hlen = math.sqrt(hx * hx + hy * hy + hz * hz)
                spec = max(0.0, (nx * hx + ny * hy + nz * hz) / hlen) ** 10
                ao = 0.34 * (1.0 - clamp(z / 10.0, 0.0, 1.0))
                grain = (h3(x, y, z, 859) - 0.5) * 0.06
                lit = 0.46 + 0.52 * ndotl - ao + grain

                if best_spot > 0.18:
                    # Inside an amber/ochre spot: deeper rust at center, pale tan at rim
                    core = clamp((best_spot - 0.18) / 0.62, 0.0, 1.0)
                    if core > 0.62:
                        if lit < 0.25:
                            c = 9
                        elif lit < 0.58:
                            c = 10
                        else:
                            c = 11
                    elif core > 0.28:
                        if lit < 0.30:
                            c = 11
                        elif lit < 0.66:
                            c = 12
                        else:
                            c = 14
                    else:
                        if lit < 0.35:
                            c = 13
                        elif lit < 0.68:
                            c = 14
                        elif spec > 0.25:
                            c = 16
                        else:
                            c = 15
                else:
                    # Pearl-white eggshell
                    if spec > 0.44:
                        c = 8
                    elif spec > 0.22 or lit > 0.80:
                        c = 7
                    elif lit > 0.62:
                        c = 6
                    elif lit > 0.44:
                        c = 5
                    elif lit > 0.26:
                        c = 4
                    elif lit > 0.10:
                        c = 3
                    elif lit > -0.08:
                        c = 2
                    else:
                        c = 1

                if z == 0:
                    c = 1
                set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), pal


# Purple bio-pod sprites (area 10/8, sprites d894c741480694d2 and 0f5a0b37cd5d8238).
POD_PALETTE = [
    (22, 6, 62),      # 1: deepest hollow shadow / under-lip dark
    (32, 0, 131),     # 2: deep indigo spot / crevice
    (74, 8, 152),     # 3: dark violet shell shade
    (98, 8, 172),     # 4: rich shaded purple
    (115, 24, 213),   # 5: mid-dark vibrant purple
    (148, 65, 255),   # 6: primary bright violet shell
    (189, 123, 255),  # 7: light lavender highlight
    (238, 172, 255),  # 8: pale pink-lavender specular bump
    (76, 76, 0),      # 9: dark olive-gold rim shadow
    (128, 124, 0),    # 10: shaded olive-yellow rim
    (205, 205, 0),    # 11: mid bright yellow rim
    (255, 255, 0),    # 12: crisp bright yellow rim
    (255, 238, 118),  # 13: pale sunlit yellow highlight
    (230, 164, 96),   # 14: warm golden-ochre inner lip blend
]


def _purple_shell_color(nx, ny, nz, x, y, z, seed):
    """Shade the bumpy spotted purple bio-shell from a surface normal."""
    # Upper-front-left lighting
    lit = 0.46 + 0.44 * (0.58 * nz - 0.34 * nx - 0.46 * ny)
    # Organic bio-spots (small deep indigo & lavender mottling as in the 2D art)
    spot_v = math.sin(nx * 9.5 + ny * 4.2 + seed) * math.cos(nz * 8.5 - ny * 7.2)
    bump = (h3(x // 2, y // 2, z // 2, seed) - 0.5) * 0.22
    if spot_v < -0.52 and lit < 0.78:
        return 2
    if spot_v > 0.62 and lit > 0.42:
        return 8 if lit > 0.65 else 7
    v = lit + bump
    if v > 0.78:
        return 8
    if v > 0.63:
        return 7
    if v > 0.47:
        return 6
    if v > 0.32:
        return 5
    if v > 0.18:
        return 4
    if v > 0.05:
        return 3
    return 2


def build_purple_pod_dome():
    """Closed domed purple pod top resting on a yellow flange rim (32x32x24 @ 0.50)."""
    sx, sy, sz = 32, 32, 24
    data = bytearray(sx * sy * sz)
    cx, cy = sx * 0.5, sy * 0.5

    for z in range(sz):
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                r = math.hypot(dx, dy)

                # Bottom yellow rim flange (z=0..7)
                if z <= 7:
                    if z == 0:
                        r_rim = 13.0
                    elif z <= 2:
                        r_rim = 14.5 + 0.5 * z
                    elif z <= 5:
                        r_rim = 15.6 - 0.25 * (z - 3)
                    else:
                        r_rim = 14.4 - 0.6 * (z - 5)

                    if r <= r_rim:
                        # Subtle inner dome takes over above z=5
                        if z >= 5 and r <= 13.4:
                            pass  # fall through to dome below
                        else:
                            nx = dx / max(1.0, r_rim)
                            ny = dy / max(1.0, r_rim)
                            lit = 0.50 - 0.26 * nx - 0.34 * ny + (z - 2.5) * 0.10
                            if z == 0:
                                c = 9
                            elif z == 1:
                                c = 10 if lit > 0.32 else 9
                            elif lit > 0.78:
                                c = 13
                            elif lit > 0.52:
                                c = 12
                            elif lit > 0.28:
                                c = 11
                            else:
                                c = 10
                            set_vox(data, sx, sy, sz, x, y, z, c)
                            continue

                # Upper bumpy purple dome (z=5..23)
                if z >= 5:
                    u = (z - 5.0) / 18.0
                    if u > 1.0:
                        continue
                    r_dome = 13.8 * math.sqrt(max(0.0, 1.0 - u * u))
                    # Subtle organic surface ribbing
                    ang = math.atan2(dy, dx)
                    r_dome += 0.35 * math.sin(ang * 6.0 + u * 4.0) * (1.0 - u)
                    if r <= r_dome:
                        nx = dx / 13.8
                        ny = dy / 13.8
                        nz = u
                        nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                        nx, ny, nz = nx / nlen, ny / nlen, nz / nlen
                        # Dark indigo collar seam right where dome meets yellow rim
                        if z <= 6 and r > r_dome - 2.0:
                            c = 2
                        else:
                            c = _purple_shell_color(nx, ny, nz, x, y, z, seed=341)
                        set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), POD_PALETTE


def build_purple_pod_open():
    """Tilted open hollow purple pod lower half with bright yellow lip (32x32x26 @ 0.50)."""
    sx, sy, sz = 32, 32, 26
    data = bytearray(sx * sy * sz)
    cx, cy, cz = 16.0, 16.0, 13.5

    # Open mouth axis tilted toward upper-left-front to match the sprite rim.
    ax, ay, az = -0.58, -0.26, 0.77
    alen = math.sqrt(ax * ax + ay * ay + az * az)
    ax, ay, az = ax / alen, ay / alen, az / alen

    r_out = 14.4
    r_in = 10.6

    for z in range(sz):
        dz = (z + 0.5) - cz
        for y in range(sy):
            dy = (y + 0.5) - cy
            for x in range(sx):
                dx = (x + 0.5) - cx
                # Slight vertical squash so cup sits low and stable on the grass
                sx_d = dx
                sy_d = dy
                sz_d = dz * 1.12
                dist = math.sqrt(sx_d * sx_d + sy_d * sy_d + sz_d * sz_d)
                if dist > r_out:
                    continue

                # Projection along the cup's open axis:
                # proj < 0 is the rounded closed bowl bottom; proj ~ 0..+2.8 is the yellow lip
                proj = dx * ax + dy * ay + dz * az
                if proj > 2.6:
                    continue  # open mouth cut plane

                # Hollow out the interior cavity (keep wall thickness r_out - r_in)
                if dist < r_in and proj > -9.2:
                    continue

                # Trim stray floating bottom below z=0 (already clipped by range(sz))
                # Determine material: yellow rim band vs hollow interior vs purple outer shell
                on_rim = proj > -0.8 and dist >= r_in - 0.5
                on_inner = dist < r_in + 1.6 and proj > -9.5 and not on_rim

                nx = dx / max(1.0, dist)
                ny = dy / max(1.0, dist)
                nz = dz / max(1.0, dist)

                if on_rim:
                    # Bright yellow lip edge circling the open pod mouth
                    lit = 0.52 + 0.35 * nz - 0.25 * nx - 0.22 * ny
                    if proj > 1.2 and dist < r_in + 1.6:
                        c = 14  # warm inner lip bevel
                    elif lit > 0.76:
                        c = 13
                    elif lit > 0.52:
                        c = 12
                    elif lit > 0.30:
                        c = 11
                    elif lit > 0.12:
                        c = 10
                    else:
                        c = 9
                elif on_inner:
                    # Shaded concave purple interior of the hatched pod
                    depth_t = clamp((proj + 9.2) / 9.2, 0.0, 1.0)
                    if depth_t < 0.32:
                        c = 1
                    elif depth_t < 0.58:
                        c = 2
                    elif depth_t < 0.80:
                        c = 4 if (nx + ny) > 0.0 else 3
                    else:
                        c = 5 if (x + y + z) % 3 else 14
                else:
                    # Bumpy spotted purple exterior shell
                    c = _purple_shell_color(nx, ny, nz, x, y, z, seed=342)
                    if z <= 1:
                        c = 1 if z == 0 else min(c, 3)

                set_vox(data, sx, sy, sz, x, y, z, c)

    return sx, sy, sz, hollow_interior(sx, sy, sz, data), POD_PALETTE


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    specs = [
        ("vase_white.vox",      lambda: build_vase("white")),
        ("vase_green.vox",      lambda: build_vase("green")),
        ("dino_egg.vox",        build_dino_egg),
        ("purple_pod_dome.vox", build_purple_pod_dome),
        ("purple_pod_open.vox", build_purple_pod_open),
    ]
    for name, builder in specs:
        sx, sy, sz, data, pal = builder()
        path = os.path.join(OUT_DIR, name)
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path}: {sx}x{sy}x{sz}, {n:,} voxels ({os.path.getsize(path):,} bytes)")


if __name__ == "__main__":
    main()
