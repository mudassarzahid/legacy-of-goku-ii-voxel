#!/usr/bin/env python3
"""Generate the Namekian village dome house for area 6/60 (assets/models/buildings/namek_house.vox).

Glass uses palette indices 9..16 so windows glow at night.

Run from the repository root:
  python3 tools/assets/buildings/make_namek_house.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

SX, SY, SZ = 100, 66, 60

# Dome plan centre (continuous voxel coords), plan radii and height.
CX, CY = 50.0, 33.0
RX, RY = 48.0, 31.0
DOME_H = 42.0
PLINTH_H = 3
PROFILE = 2.3        # 2 = ellipsoid
PLAN = 2.5           # plan superellipse exponent: squarer front corners, like the art
# Ring painted round the front where the dome faces the oblique view at this
# angle: the art's grey line ~7 px inside the silhouette.
RING_LO, RING_HI = 0.50, 0.56

# Cupola on the crown (centre height, radii).
CUP_Z, CUP_RX, CUP_RY, CUP_RZ = 39.0, 16.0, 17.0, 13.0
CUP_CY = CY + 1.0
CUP_RIB = 5          # ribs across the cupola every 5 px north-south

# Vestibule: rounded-top block from the front face (vy=0) back into the dome.
VEST_BACK = 16
VEST_HALF, VEST_SPRING = 12.0, 22.0     # 24 px wide, 34 px tall (art: 30..32 above the foot)
PANEL_HALF, PANEL_SPRING = 9.5, 21.0    # recessed door panel

BODY = [
    (255, 255, 255),  # 1 white
    (246, 238, 230),  # 2 cream
    (222, 222, 222),  # 3 light grey
    (189, 189, 189),  # 4 grey
    (156, 156, 156),  # 5 dark grey outline
    (123, 123, 123),  # 6 deep shade
    (65, 65, 65),     # 7 charcoal seam
    (205, 205, 213),  # 8 cool grey (shadowed fin)
]
WHITE, CREAM, LGREY, GREY, DGREY, SHADE, CHARCOAL, COOL = range(1, 9)
# Window glass, sampled from the GBA art (contiguous: windows=9-16 glow at night).
GLASS = [
    (213, 238, 255),  # 9 glint
    (148, 205, 255),  # 10 bright
    (90, 172, 255),   # 11 light
    (24, 139, 255),   # 12 mid
    (32, 98, 230),    # 13 main
    (32, 98, 205),    # 14 deep
    (0, 82, 172),     # 15 deeper
    (0, 0, 205),      # 16 core shadow
]
GLINT, G_BRIGHT, G_LIGHT, G_MID, G_MAIN, G_DEEP, G_DEEPER, G_CORE = range(9, 17)
FRAME = 17            # (0, 57, 123) dark rim round each pane, does not glow

# Light from the front-left, high (.vox axes +x east, +y north, +z up).
_SL = math.sqrt(0.45 * 0.45 + 0.35 * 0.35 + 1.0)
SUN = (-0.45 / _SL, -0.35 / _SL, 1.0 / _SL)


def palette():
    pal = BODY + GLASS + [(0, 57, 123)]
    assert len(pal) == FRAME
    return pal


def lit(nx, ny, nz):
    n = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
    return (nx * SUN[0] + ny * SUN[1] + nz * SUN[2]) / n


def white_ramp(v, x, y, z):
    """Light value -> white body colour, dithered at band edges like the GBA art."""
    v += (h3(x, y, z, 7) - 0.5) * 0.05
    if v > 0.70:
        return WHITE
    if v > 0.52:
        return CREAM if h3(x, y, z, 3) < 0.6 else WHITE
    if v > 0.36:
        return LGREY if h3(x, y, z, 5) < 0.5 else CREAM
    if v > 0.22:
        return LGREY
    if v > 0.10:
        return GREY
    return DGREY


def dome_scale(z):
    """Plan radius factor at height z: a superellipse, fuller than a sphere low down
    (the art keeps its full width to two thirds of the way to the foot)."""
    t = min(1.0, max(0.0, z / DOME_H))
    return (1.0 - t ** PROFILE) ** (1.0 / PROFILE)


def dome_front(dx, h):
    """Surface point (vy) and outward normal of the dome front at plan offset dx, height h."""
    s = dome_scale(h)
    rx, ry = RX * s, RY * s
    dy = -ry * max(0.0, 1.0 - abs(dx / rx) ** PLAN) ** (1.0 / PLAN)
    n = (dx / RX ** 2, dy / RY ** 2, h / DOME_H ** 2)
    ln = math.sqrt(sum(c * c for c in n))
    return CY + dy, (n[0] / ln, n[1] / ln, n[2] / ln)


def build(data):
    sxy = SX * SY

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            data[z * sxy + y * SX + x] = c

    def get(x, y, z):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            return data[z * sxy + y * SX + x]
        return 0

    # 1. Dome body on its plinth.
    for z in range(int(DOME_H)):
        zc = z + 0.5
        if z < PLINTH_H:
            flare = 0.8 if z == 0 else 0.4
            rx, ry = RX + flare, RY + flare
        else:
            s = dome_scale(zc)
            rx, ry = RX * s, RY * s
        if rx < 0.8 or ry < 0.8:
            continue
        for y in range(SY):
            dy = (y + 0.5) - CY
            for x in range(SX):
                dx = (x + 0.5) - CX
                d = abs(dx / rx) ** PLAN + abs(dy / ry) ** PLAN
                if d > 1.0:
                    continue
                if z < PLINTH_H:
                    v = lit(dx / RX ** 2, dy / RY ** 2, 0.0)
                    col = GREY if v > -0.1 else DGREY
                    if z == PLINTH_H - 1:
                        col = LGREY if v > -0.1 else GREY
                    if z == 0:
                        col = DGREY
                else:
                    v = 0.55 + 0.50 * lit(dx / RX ** 2, dy / RY ** 2, zc / DOME_H ** 2)
                    col = white_ramp(v, x, y, z)
                    mx, my, mz = dx / RX, dy / RY, zc / DOME_H
                    face = (mz - my) / (math.sqrt(2.0 * (mx * mx + my * my + mz * mz)) + 1e-9)
                    if RING_LO < face < RING_HI:
                        col = GREY if v > 0.3 else DGREY
                    elif RING_HI <= face < RING_HI + 0.03:
                        col = LGREY
                    if z == PLINTH_H:
                        col = GREY if v > 0.3 else DGREY      # seam above the plinth
                put(x, y, z, col)

    # 2. Cupola: a low cap on the crown, outlined where it meets the dome.
    for z in range(int(CUP_Z - CUP_RZ), int(CUP_Z + CUP_RZ) + 1):
        zc = z + 0.5
        for y in range(SY):
            dy = (y + 0.5) - CUP_CY
            for x in range(SX):
                dx = (x + 0.5) - CX
                d = (dx / CUP_RX) ** 2 + (dy / CUP_RY) ** 2 + ((zc - CUP_Z) / CUP_RZ) ** 2
                if d > 1.0:
                    continue
                v = 0.60 + 0.45 * lit(dx / CUP_RX ** 2, dy / CUP_RY ** 2, (zc - CUP_Z) / CUP_RZ ** 2)
                col = white_ramp(v, x, y, z)
                plan = (dx / CUP_RX) ** 2 + (dy / CUP_RY) ** 2
                if not get(x, y, z) and plan > 0.62 and zc < CUP_Z + 1.5:
                    col = GREY if v > 0.45 else DGREY             # rim line round the cap
                elif int(dy + 100.0) % CUP_RIB == 0 and abs(dy) < CUP_RY - 2:
                    col = LGREY if v > 0.45 else GREY             # ribs across the hood
                put(x, y, z, col)

    # 3. Horns: tapered, flattened fins rising out of the upper shoulders.
    for side in (-1, 1):
        b = (CX + side * 20.0, CY + 4.0, 35.0)       # base, buried in the dome
        c = (CX + side * 36.0, CY + 4.0, 41.0)       # control: a slight outward sweep
        t_ = (CX + side * 47.0, CY + 4.0, 54.0)      # tip
        steps = 120
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            px = u * u * b[0] + 2 * u * t * c[0] + t * t * t_[0]
            py = u * u * b[1] + 2 * u * t * c[1] + t * t * t_[1]
            pz = u * u * b[2] + 2 * u * t * c[2] + t * t * t_[2]
            r = 7.0 * u + 0.5
            ry = r * 0.65
            for z in range(int(pz - r) - 1, int(pz + r) + 2):
                for y in range(int(py - ry) - 1, int(py + ry) + 2):
                    for x in range(int(px - r) - 1, int(px + r) + 2):
                        ex, ey, ez = (x + 0.5) - px, (y + 0.5) - py, (z + 0.5) - pz
                        if (ex * ex + ez * ez) / (r * r) + (ey * ey) / (ry * ry) > 1.0:
                            continue
                        if get(x, y, z) and get(x, y, z) != COOL and t < 0.25:
                            continue                          # keep the dome where they join
                        v = 0.55 + 0.5 * lit(ex / (r * r), ey / (ry * ry), ez / (r * r))
                        col = white_ramp(v, x, y, z)
                        if col in (GREY, DGREY):
                            col = COOL
                        put(x, y, z, col)

    # 4. Vestibule with a recessed door panel.
    def arch(dx, z, half, spring):
        if z <= spring:
            return abs(dx) / half
        return math.hypot(dx / half, (z - spring) / half)

    for y in range(VEST_BACK + 1):
        bevel = max(0, 2 - y) * 0.8
        for z in range(int(VEST_SPRING + VEST_HALF) + 1):
            zc = z + 0.5
            for x in range(int(CX - VEST_HALF) - 1, int(CX + VEST_HALF) + 2):
                dx = (x + 0.5) - CX
                d = arch(dx, zc, VEST_HALF - bevel, VEST_SPRING - bevel)
                if d > 1.0:
                    continue
                if y > 3 and get(x, y, z) and d < 0.85:
                    continue
                dp = arch(dx, zc, PANEL_HALF, PANEL_SPRING)
                if z == 0:
                    col = DGREY
                elif y == 0 and 0.88 < dp < 1.06:
                    put(x, y, z, 0)                           # door seam, one voxel deep
                    put(x, y + 1, z, CHARCOAL if zc < PANEL_SPRING else SHADE)
                    continue
                elif y == 0 and dp <= 0.88:
                    if 1 <= z < 20:
                        # Two recessed sliding shells beneath the original porthole.
                        put(x, y, z, 0)
                        rim = abs(dx) < 1 or z == 1
                        put(x, y + 1, z, SHADE if rim else LGREY if dx > 0 else CREAM)
                        if 2 < abs(dx) < 3 and 9 <= z <= 16:
                            put(x, 0, z, G_MID if z < 16 else GLINT)
                        continue
                    col = CREAM
                elif y == 1 and dp <= .88 and 1 <= z < 20:
                    continue
                elif y <= 1 and d > 0.9:
                    col = GREY                                # outline round the front face
                elif y == 0:
                    col = WHITE if dx < 4 else CREAM
                else:
                    if zc > VEST_SPRING:
                        ang = math.atan2(zc - VEST_SPRING, dx)
                        v = 0.5 + 0.5 * lit(math.cos(ang), 0.0, math.sin(ang))
                    else:
                        v = 0.66 if dx < 0 else 0.30
                    col = white_ramp(v, x, y, z)
                    if z < PLINTH_H:
                        col = GREY
                put(x, y, z, col)

    # 5. Glass bubbles: round in the oblique view (screen y = south - up), like the
    # GBA art, bulging out of the wall along its normal; glint at the upper left.
    def window(px, py, pz, n, radius, bulge):
        reach = int(radius + bulge) + 3
        for z in range(int(pz) - reach, int(pz) + reach + 1):
            for y in range(int(py) - reach, int(py) + reach + 1):
                for x in range(int(px) - reach, int(px) + reach + 1):
                    qx, qy, qz = (x + 0.5) - px, (y + 0.5) - py, (z + 0.5) - pz
                    u, w = qx / radius, (-qy - qz) / radius
                    d = math.hypot(u, w)
                    if d > 1.0:
                        continue
                    along = qx * n[0] + qy * n[1] + qz * n[2]
                    if along > bulge * math.sqrt(1.0 - d * d) + 0.5 or along < -2.5:
                        continue
                    g = math.hypot(u + 0.35, w + 0.42)
                    diag = 0.55 * u + 0.8 * w
                    if d > 0.88:
                        col = FRAME
                    elif g < 0.20:
                        col = GLINT
                    elif g < 0.34:
                        col = G_BRIGHT
                    elif diag < -0.35:
                        col = G_LIGHT
                    elif diag < -0.05:
                        col = G_MID if h3(x, y, z, 17) < 0.7 else G_LIGHT
                    elif diag < 0.30:
                        col = G_MAIN
                    elif diag < 0.55:
                        col = G_DEEP if h3(x, y, z, 19) < 0.7 else G_MAIN
                    elif d > 0.6:
                        col = G_CORE
                    else:
                        col = G_DEEPER
                    put(x, y, z, col)

    for dx, h, radius in ((-21.0, 32.3, 8.3), (0.0, 37.0, 8.8), (21.0, 32.3, 8.3)):
        vy, n = dome_front(dx, h)
        window(CX + dx, vy, h, n, radius, 3.0)
    window(CX, 0.0, 24.5, (0.0, -1.0, 0.0), 4.6, 0.0)


def main():
    data = bytearray(SX * SY * SZ)
    build(data)
    data = hollow_interior(SX, SY, SZ, data)
    out = os.path.join("assets", "models", "buildings", "namek_house.vox")
    n = write_vox(out, SX, SY, SZ, data, palette())
    print(f"wrote {out}: {SX}x{SY}x{SZ}, {n} voxels")


if __name__ == "__main__":
    main()
