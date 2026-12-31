"""Crash-landed capsule with an open cockpit and a detached glazed hatch."""

from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import hollow_interior, write_vox  # noqa: E402

PALETTE = [
    (72, 70, 76), (105, 104, 110), (132, 132, 137), (153, 153, 157),
    (175, 175, 179), (193, 193, 195), (210, 210, 212), (226, 226, 228),
    (240, 240, 242), (255, 255, 255), (29, 33, 41), (44, 49, 56),
    (83, 87, 94), (22, 72, 78), (0, 111, 121), (0, 158, 163),
    (10, 205, 202), (148, 255, 246), (136, 64, 30), (203, 108, 48),
    (252, 152, 55), (255, 206, 117), (81, 5, 58), (153, 8, 88),
    (232, 15, 103), (255, 38, 135, 125), (255, 155, 210, 112), (255, 243, 250, 130)
]


def hull(body, x, y, z, across, forward):
    # The opening tilts up towards the camera. A broken sill leaves the
    # lower part of the cut open to the footwell.
    h = z - 16
    radius = np.sqrt((x / 23)**2 + (y / 17)**2 + (h / 17.5)**2)
    light = -.54*x/23 - .53*y/17 + .65*h/17.5
    metal = np.clip(5 + (light*5.6).astype(int), 2, 10)
    port = np.hypot(across, .91*h - .41*forward)
    lip = (.91*forward + .41*h > 4) & (port < 15)
    sill = (forward > 7) & (abs(across) < 8 + (z > 7)) & (z > 3) & (z < 20)
    body[(radius <= .96) & (radius > .76)] = 2
    body[(radius <= .82) & (radius > .76)] = 12
    shell = (radius > .86) & (radius <= 1)
    body[shell] = metal[shell]
    # Recessed equatorial joint on the far half and a rib around the seal.
    body[shell & (abs(forward+6) < .38)] -= 1
    body[(port < 16) & (port >= 13) & (forward > 7) & (radius <= 1.04) & (radius > .82)] = 7
    body[(port < 14.8) & (port >= 12.5) & (forward > 7) & (radius <= 1) & (radius > .76)] = 3
    body[(lip & (port < 12.6)) | sill] = 0


def cockpit(body, u, f, z):
    # Upholstered headrest, channelled seat back, wraparound bolsters.
    a = abs(u)
    back = f + .31*z - 3
    body[(a < 9) & (abs(back) < 2) & (z < 26) & (z > 3)] = 4
    body[(a < 7) & (abs(back-1) < 2) & (z < 21) & (z > 5)] = 7
    body[(a < 6) & (abs(back-2) < 1.5) & (z < 20) & (z > 6) & (z % 3 > .5)] = 8
    head = (u/7)**4 + ((back-1)/3)**4 + ((z-23)/3.3)**4
    body[head <= 1] = 8
    body[(head <= 1) & (z > 24)] = 9
    body[(a < 9) & (f > -5) & (f < 13) & (z <= 6)] = 14
    body[(a < 7) & (f > 1) & (f < 11) & (z <= 7) & (z >= 5)] = 16
    body[(a < 6) & (f > 2) & (f < 10) & (z >= 7) & (z < 8)] = 17
    side = (a > 7) & (a < 10) & (f > -3) & (f < 12)
    body[side & (z < 11) & (z > 3)] = 13
    body[side & (z < 12) & (z > 9)] = 15
    body[side & (z < 12.5) & (z > 11) & (f > 4)] = 17
    # Shell returns below the broken door. The two sides of the break
    # differ in height, exposing the green lining along the fracture.
    apron = (a < 11) & (f > 9) & (f < 19 - .04*a*a)
    body[apron & (z < 4)] = 4
    body[apron & (z >= 4) & (z < 5.5)] = 9
    for sign, height in ((-1, 10), (1, 15)):
        edge = (u*sign > 8) & (u*sign < 11) & (f > 7) & (f < 16)
        tip = height + (f % 3)*.65
        body[edge & (z < tip)] = 7
        body[edge & (z < tip) & (z > tip-1.6)] = 10
        body[edge & (f > 15) & (z > 5) & (z < 9)] = 16
    for i in range(3):
        body[side & (abs(f-2*i) < .6) & (z > 11) & (z < 12.5)] = 20+i
    for sign in (-1, 1):
        strap = abs(u-sign*(4+.15*(19-z))) < 1.25
        body[strap & (z > 11) & (z < 21) & (abs(back-4) < 1)] = 19
        body[strap & (z > 14) & (z < 20) & (abs(back-4.5) < .75)] = 21
        body[strap & (z > 11) & (z < 14) & (abs(back-4) < 1.4)] = 3


def hatch(body, x, y, z):
    u = .6*x - .8*y
    v = .8*x + .6*y
    r = np.hypot(u/16, v/12.5)
    top = 5 + 2.4*r*r + .14*v
    depth = top-z
    plate = (r < 1) & (depth > 0) & (depth < 5)
    body[plate] = 4
    body[plate & (depth < 3.6)] = 6
    body[plate & (depth < 1.5)] = 8
    body[plate & (r > .78) & (r < .88) & (depth < 1)] = 3
    body[(r > .89) & (r < .99) & (abs(depth) < 1)] = 10
    for angle in np.arange(8)*np.pi/4:
        bolt = (u-13*np.cos(angle))**2 + (v-9.5*np.sin(angle))**2
        body[(bolt < .85) & (abs(depth) < 1.2)] = 5
    window = np.hypot(u/5.6, v/2.9)
    body[plate & (window < 1.4)] = 23
    body[plate & (window < 1.18)] = 25
    body[(window < 1) & (z < 8)] = 0
    pane = (window < 1) & (z > 3.5) & (z < 4)
    body[pane] = 26
    body[pane & (v > 0)] = 27
    body[pane & (abs(u - 1.5*v) < .6)] = 28
    # Bent hinge barrels and a torn strip of shell still at the hinge.
    for d in (-6, 6):
        pin = np.hypot(v-11, z-6)
        body[(abs(u-d) < 3.5) & (pin < 1.45)] = 3
        body[(abs(u-d) < 2.5) & (pin < 1.9)] = 8
    tab = (abs(u) < 9) & (v > 10) & (v < 17 + (u % 4)*.5)
    body[tab & (abs(z-6-.12*(v-10)) < 1)] = 7
    body[tab & (abs(z-7-.12*(v-10)) < .55)] = 16


def main():
    sx, sy, sz = 150, 84, 70
    z, y, x = [v.astype(np.float32)*.5 + .25 for v in np.ogrid[:sz, :sy, :sx]]
    x, y = x-51, y-22
    u, f = .6*x - .8*y, -.8*x - .6*y
    body = np.zeros((sz, sy, sx), dtype=np.uint8)
    hull(body, x, y, z, u, f)
    cockpit(body, u, f, z)
    hatch(body, x+32, y+7, z)
    # A sheared section and two ceramic splinters beside the hinge.
    for cx, cy, tilt, length in ((-19, -6, .6, 4), (-25, -13, -.4, 2.5), (-16, -12, .3, 2)):
        t = abs(x-cx)
        shard = (t < length) & (abs(y-cy-tilt*(x-cx)) < 2-.3*t)
        body[shard & (z < 2)] = 5
        body[shard & (abs(z-2+.22*t) < .7)] = 9
    data = hollow_interior(sx, sy, sz, bytearray(body), (26, 27, 28))
    write_vox("assets/models/props/crater_pod.vox", sx, sy, sz, data, PALETTE)


if __name__ == "__main__":
    main()
