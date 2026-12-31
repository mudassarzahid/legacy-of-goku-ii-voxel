#!/usr/bin/env python3
"""Generate the red, purple, and blue round dome houses (open and shut door variants).

Window glass uses palette indices 17..22 so it glows at night.

Run from the repository root:
  python3 tools/assets/buildings/make_dome_house.py
"""
import math
import os

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import h3, hollow_interior, write_vox  # noqa: E402

SX, SY, SZ = 104, 76, 66

# Plan centre of the dome (continuous voxel coords) and its full ellipsoid radii.
CX, CY = 52.0, 42.0
RX, RY = 48.0, 33.0
DOME_H = 62.0        # full smooth dome height (untruncated rounded crown)
CAP_Z = 44           # coloured cap begins at ~71% height (radius ~0.70 of base) and curves to apex
PLINTH_H = 4         # grey lower band

# Portal (vestibule): front face at vy=0, rounded arch, hollow opening for the door sprite.
PORTAL_BACK = 20     # reaches into the dome wall
OPEN_BACK = 14       # dark back wall of the opening (dome front at the base is vy=9)
OUT_HALF, OUT_SPRING = 16.0, 27.0   # jamb art 4 px wide at dx 12..16 (tile a377ee51bb888211)
IN_HALF, IN_SPRING = 11.0, 27.0     # opening 22 px wide, 38 px tall: fits the 36-px door sprite

# Shared dome body palette; cap ramps differ per house.
BODY = [
    (255, 255, 255),  # 1 white
    (246, 238, 230),  # 2 cream
    (222, 222, 222),  # 3 light grey
    (189, 189, 189),  # 4 grey
    (156, 156, 156),  # 5 dark grey outline
    (123, 123, 123),  # 6 deep shade
    (41, 41, 41),     # 7 dark opening interior
    (65, 65, 65),     # 8 charcoal
]
WHITE, CREAM, LGREY, GREY, DGREY, SHADE, DARK, CHARCOAL = range(1, 9)
CAP_HI, CAP_MAIN, CAP_MID, CAP_DEEP = range(9, 13)
GLASS = [
    (213, 238, 255),  # 17 glint
    (148, 205, 255),  # 18 bright pane
    (90, 172, 255),   # 19 mid pane
    (32, 164, 172),   # 20 teal reflection
    (32, 98, 205),    # 21 deep pane
    (0, 82, 172),     # 22 deepest pane
]
GLINT, PANE_HI, PANE_MID, PANE_TEAL, PANE_DEEP, PANE_LOW = range(17, 23)
FRAME = 23           # (0, 57, 123) window frame, does not glow
CAPS = {
    "red": [(255, 205, 205), (255, 148, 148), (255, 90, 90), (222, 0, 0)],
    "purple": [(238, 213, 255), (222, 180, 255), (189, 115, 255), (156, 57, 255)],
    "blue": [(213, 238, 255), (148, 205, 255), (90, 172, 255), (32, 98, 205)],
}

# Light from the front-left, high: the GBA art keeps the south face white and greys the east edge.
# .vox axes +x east, +y north, +z up.
_SL = math.sqrt(0.45 * 0.45 + 0.35 * 0.35 + 1.0)
SUN = (-0.45 / _SL, -0.35 / _SL, 1.0 / _SL)


def palette(cap):
    pal = BODY + CAPS[cap] + [(0, 0, 0)] * 4 + GLASS + [(0, 57, 123)]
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


def cap_ramp(v, x, y, z):
    v += (h3(x, y, z, 11) - 0.5) * 0.08
    if v > 0.86:
        return CAP_HI
    if v > 0.64:
        return CAP_MAIN
    if v > 0.36:
        return CAP_MID
    return CAP_DEEP


def dome_scale(z):
    """Plan radius factor of the ellipsoid at height z (voxel centre)."""
    t = (z + 0.5) / DOME_H
    return math.sqrt(max(0.0, 1.0 - t * t))


def build(data, shut=False):
    sxy = SX * SY

    def put(x, y, z, c):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            data[z * sxy + y * SX + x] = c

    def get(x, y, z):
        if 0 <= x < SX and 0 <= y < SY and 0 <= z < SZ:
            return data[z * sxy + y * SX + x]
        return 0

    # 1. Full smooth dome (white body + curved coloured upper crown; hollowed at the end).
    dome_top = int(DOME_H)
    for z in range(dome_top):
        s = dome_scale(z)
        if s <= 0.0:
            continue
        rx, ry = RX * s, RY * s
        if z < PLINTH_H:
            flare = 0.8 if z < 2 else 0.4
            rx, ry = RX * dome_scale(PLINTH_H) + flare, RY * dome_scale(PLINTH_H) + flare
        if rx < 0.8 or ry < 0.8:
            continue
        for y in range(SY):
            dy = (y + 0.5) - CY
            for x in range(SX):
                dx = (x + 0.5) - CX
                d = (dx / rx) ** 2 + (dy / ry) ** 2
                if d > 1.0:
                    continue
                if z < PLINTH_H:
                    v = lit(dx / RX ** 2, dy / RY ** 2, 0.0)
                    col = GREY if v > -0.1 else DGREY
                    if z == PLINTH_H - 1:
                        col = LGREY if v > -0.1 else GREY
                    if z == 0:
                        col = DGREY
                elif z < CAP_Z:
                    nz = (z + 0.5) / DOME_H ** 2
                    v = 0.55 + 0.50 * lit(dx / RX ** 2, dy / RY ** 2, nz)
                    col = white_ramp(v, x, y, z)
                    if z == CAP_Z - 1 and d > 0.88:
                        col = LGREY if v > 0.35 else GREY
                else:
                    nz = (z + 0.5) / DOME_H ** 2
                    v = lit(dx / RX ** 2, dy / RY ** 2, nz)
                    col = cap_ramp(v, x, y, z)
                    if z == CAP_Z and d > 0.90:
                        col = CAP_MID if v > 0.40 else CAP_DEEP
                put(x, y, z, col)

    # 2. Two angled glass windows on the front flanks (azimuth from south, + = east).
    for side in (-1, 1):
        az0 = side * math.radians(52.0)
        for z in range(17, 39):
            s = dome_scale(z)
            rx, ry = RX * s, RY * s
            reff = math.sqrt((rx * rx + ry * ry) / 2.0)
            zt = (z - 17) / 21.0                       # 0 bottom .. 1 top
            # Panes lean towards the door like the GBA art: centre drifts inward going up.
            az_c = az0 - side * 0.10 * zt
            half_w = (10.5 - 2.5 * zt) / reff          # narrower at the top (trapezoid)
            for y in range(int(CY - ry) - 1, int(CY) + 1):
                dy = (y + 0.5) - CY
                for x in range(SX):
                    dx = (x + 0.5) - CX
                    d = math.hypot(dx / rx, dy / ry)
                    if d > 1.0 or d < 1.0 - 3.5 / reff:
                        continue
                    az = math.atan2(dx / rx, -dy / ry)
                    da = (az - az_c) / half_w
                    if abs(da) > 1.0:
                        continue
                    edge = abs(da) > 1.0 - 1.3 / (half_w * reff) or z in (17, 38)
                    outer = d > 1.0 - 1.3 / reff
                    if edge:
                        put(x, y, z, FRAME if outer else DARK)
                        continue
                    if outer:
                        put(x, y, z, 0)                # recess the pane one voxel
                        continue
                    diag = da * 6.0 - (zt - 0.5) * 8.0
                    if zt > 0.78:
                        col = GLINT if h3(x, y, z, 21) < 0.6 else PANE_HI
                    elif abs(diag - 2.0) < 1.2:
                        col = GLINT
                    elif zt > 0.5:
                        col = PANE_HI
                    elif zt > 0.28:
                        col = PANE_MID if h3(x, y, z, 23) > 0.15 else PANE_TEAL
                    elif zt > 0.12:
                        col = PANE_DEEP
                    else:
                        col = PANE_LOW
                    put(x, y, z, col)

    # 3. Portal: rounded arch vestibule with a hollow dark opening.
    def arch(dx, z, half, spring):
        """<= 1 inside a rounded-top arch of half width `half` springing at `spring`."""
        if z <= spring:
            return abs(dx) / half
        return math.hypot(dx / half, (z - spring) / half)

    for y in range(PORTAL_BACK + 1):
        for z in range(int(OUT_SPRING + OUT_HALF) + 1):
            zc = z + 0.5
            for x in range(int(CX - OUT_HALF) - 1, int(CX + OUT_HALF) + 2):
                dx = (x + 0.5) - CX
                d_out = arch(dx, zc, OUT_HALF, OUT_SPRING)
                if d_out > 1.0:
                    continue
                d_in = arch(dx, zc, IN_HALF, IN_SPRING)
                if d_in < 1.0 and y <= OPEN_BACK:
                    if y >= OPEN_BACK - 1:
                        put(x, y, z, CHARCOAL if z == 0 else DARK)
                    elif z == 0:
                        if y < 6:
                            col = LGREY if y % 3 else GREY    # grey threshold steps (38b2193b58f9ca81)
                        elif y < 10:
                            col = CREAM
                        else:                                  # cap-tinted light on the inner floor
                            col = CAP_MID if h3(x, y, 0, 31) < 0.45 else CREAM
                        put(x, y, z, col)
                    else:
                        put(x, y, z, 0)
                    continue
                if d_in < 1.0:
                    continue                                   # behind the back wall: dome interior
                if y > 1 and get(x, y, z) and d_out < 0.9:
                    continue                                   # keep the dome where it already is
                if z == 0:
                    col = DGREY
                elif y == 0:
                    # Front face: white with grey outlines on both arch edges.
                    if d_out > 0.93 or d_in < 1.10:
                        col = GREY
                    elif d_in < 1.18:
                        col = LGREY
                    else:
                        col = WHITE if dx < 6 else CREAM
                elif d_in < 1.12:
                    col = SHADE if zc < IN_SPRING else GREY    # reveal inside the opening
                else:
                    if zc > OUT_SPRING:
                        ang = math.atan2(zc - OUT_SPRING, dx)
                        v = 0.5 + 0.5 * lit(math.cos(ang), 0.0, math.sin(ang))
                    else:
                        v = 0.62 if dx < 0 else 0.30
                    col = white_ramp(v, x, y, z)
                    if z < PLINTH_H:
                        col = GREY
                put(x, y, z, col)


    put_rgb = entrances.indexed(data, SX, SY, palette("red"))
    if shut:
        entrances.plank(put_rgb, 41, 4, 22, 38, arch=11)
    else:
        entrances.ajar(put_rgb, 41, 6, 22, 38, 14, entrances.TILES, arch=11)


def main():
    for cap in CAPS:
        for shut in (False, True):
            data = bytearray(SX * SY * SZ)
            build(data, shut)
            data = hollow_interior(SX, SY, SZ, data)
            out = os.path.join("assets", "models", "buildings", f"dome_house_{cap}{'_shut' if shut else ''}.vox")
            n = write_vox(out, SX, SY, SZ, data, palette(cap) + entrances.COLORS)
            print(f"wrote {out}: {SX}x{SY}x{SZ}, {n} voxels")


if __name__ == "__main__":
    main()
