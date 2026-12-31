"""Mountain lab pressure vessels, instrument lamps and damaged counterparts."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "interiors"))
from make_lab_pods import SILVER, STEEL, WHITE, Model, erode

BLACK = (12, 1, 25)
PLUM = (63, 2, 119)
GRAPE = (103, 1, 195)
IRIS = (143, 17, 253)
PURPLE = (178, 76, 255)
PINK = (217, 143, 255)
ROSE = (243, 192, 255)
PEARL = (255, 227, 255)
BLUE = (18, 30, 244)
NAVY = (2, 1, 84)
SKY = (146, 166, 255)


def peak(u, width):
    return np.maximum(0, 1 - abs(u)/width)


def dent(u, v, w):
    return np.maximum(0, 1 - u*u - v*v - w*w)


def jag(angle):
    """Thin triangles of unequal height along a fracture."""
    return np.interp(angle/np.pi, np.linspace(-1, 1, 25),
                     [1, 0, 3, 1, 2, 0, 1, 4, .5, 1, 0, 3, .5,
                      2, 0, 1, 4, 1, 2, 0, 3, 2, .5, 0, 1])


def tank():
    m = Model(32, 28, 48)
    x, y, z = m.xyz
    r = np.hypot(x, 1.18*y)
    ring = np.minimum(abs(z-13), abs(z-29))
    barrel = (r < 15.6 + .4*peak(ring, 1) - .8*peak(z, 1.5)) & (z < 40)
    m.paint(barrel, PURPLE)
    m.paint(barrel & (x > 12), IRIS)
    m.paint(barrel & (x < -13.5), PINK)
    m.paint(barrel & (z < 1), GRAPE)
    m.paint(barrel & (ring < 1), PLUM)
    m.paint(barrel & (ring < .68), PEARL)
    m.paint(barrel & (z > 39), PINK)
    m.paint(barrel & (r > 15.3) & (z >= 39), PEARL)
    gauge = (abs(x) < 3) & (y < -12.5) & (y > -14) & (abs(z-21) < 3.5)
    m.paint(gauge, PLUM)
    m.paint(gauge & (abs(x) < 2) & (abs(z-22.5) < 1), (12, 255, 39))
    m.paint(gauge & (abs(x) < 2) & (abs(z-19.5) < 1), (255, 12, 18))
    m.paint(barrel & (abs(abs(x)-1.5) < .5) & (abs(z-34) < 1.6) & (y < 0), GRAPE)
    dome = ((x*x + (1.38*(y-1))**2) + (1.65*(z-40))**2 < 12.5**2) & (z > 39)
    glass = dome & ~erode(dome) & (z > 40)
    liquid = dome & ~glass & (z < 45)
    m.paint(liquid, NAVY)
    m.paint(liquid & (z > 43), (17, 24, 193))
    m.paint(liquid & (z > 44), BLUE)
    m.paint(glass, (11, 19, 255, 76))
    m.paint(glass & (r > 8), (14, 28, 214, 91))
    m.paint(glass & (r > 10), (6, 8, 155, 124))
    m.paint(glass & (x < -1) & (r < 10), (95, 140, 255, 69))
    glint = ((x+5-.68*y)/2.1)**2 + (y/4)**2
    m.paint(glass & (glint < 1.5), SKY)
    m.paint(glass & ((glint < .75) | (((x-1-.4*y)/1.4)**2 + ((y+1)/2)**2 < 1)), WHITE)
    return m


def plate(m, t, u, v, r):
    # The impact drove the upper edge back across the end flange.
    face = (t >= 0) & (t < 1.6) & (r < 15.7)
    m.paint(face, (220, 147, 255))
    m.paint(face & (r > 14.1), PURPLE)
    m.paint(face & (r > 15.1) & (v > -2), ROSE)
    m.paint(face & (r > 15.3) & (v > 6), PEARL)
    scratch = (abs(u - .48*v) < .62) & (abs(v) < 3.4)
    scratch |= (abs(u+1.6+.5*(v+2)) < .55) & (abs(v+1.5) < 1.8)
    scratch |= (abs(v + 6 + .32*u) < .7) & (abs(u+6) < 1.7)
    m.paint(face & scratch, PURPLE)


def shards(m, t, u, v, r):
    # A few broken teeth survive in the seal around the empty pressure vessel.
    angle = np.arctan2(v, u)
    edge = 39 + 1.55*jag(angle) + 1.8*peak(u+4, 3)
    radius = 13.5 - .06*(t-39)**2
    glass = (t > 38.5) & (t < edge) & (abs(r-radius) < .55)
    m.paint(glass, (16, 20, 243, 119))
    m.paint(glass & (v > 0), (63, 66, 255, 96))
    m.paint(glass & (r < radius), NAVY)
    m.paint(glass & (edge-t < 1.2), BLUE)
    m.paint(glass & (edge-t < .65) & (v > 3), SKY)
    m.paint(glass & (edge-t < .45) & (abs(u-3) < 1), WHITE)


def fallen():
    m = Model(50, 50, 24)
    x, y, z = m.xyz
    y = y/.92
    t = .625*x + .781*y + 19.5
    # Two opposed kinks, a flattened contact patch and an imploded waist.
    u = .625*y - .781*x + 3.1*peak(t-15, 11) - 2.5*peak(t-27, 9)
    v = z/.80-13.8 + 1.7*peak(t-20, 9)
    r = np.hypot(u, v)
    seam = t - 1.3*np.sin(.33*u) - .13*v
    pinch = peak(t-21-.27*u, 7)
    fold = peak(seam-21, 1.45)
    blast = dent((t-21)/8, (u+7)/6, (v-10)/8)
    bruise = dent((t-31)/5, (u-4)/5, (v-13)/6)
    scar = dent((t-8)/4, (u+2)/4, (v-14)/6)
    radius = 15.1 - 2.2*pinch - 2.3*fold - 4*blast - 2.8*bruise - 1.6*scar
    hoop = np.minimum(abs(t-12-.17*v), abs(seam-26))
    radius += .7*peak(hoop, 1.2)
    start = t + .045*v
    body = (start >= 1) & (t <= 39) & (r < radius)
    m.paint(body, PURPLE)
    m.paint(body & (u < -10), IRIS)
    m.paint(body & (u > 11), PINK)
    m.paint(body & (v < -6), GRAPE)
    m.paint(body & (fold > .2), IRIS)
    m.paint(body & (fold > .65), GRAPE)
    burn = blast + bruise + scar + .16*np.sin(u*2+t) + .09*np.cos(2*t)
    m.paint(body & (burn > .38), (141, 45, 217))
    m.paint(body & (burn > .84), (107, 50, 153))
    cut = (abs(u - 6 - .5*(t-8)) < .7) & (abs(t-8) < 2.2) & (v > 6)
    m.paint(body & cut, IRIS)
    m.paint(body & (abs(t-34-.35*u) < .55) & (abs(u+4) < 2.4) & (v > 5), GRAPE)
    m.paint(body & (abs(fold-.3) < .15) & (u > 1) & (v > 5), PINK)
    m.paint(body & (hoop <= .85), GRAPE)
    m.paint(body & (hoop < .41), PINK)
    m.paint(body & (hoop < .41) & (u+v > 10), PEARL)
    m.paint(body & (t > 31) & (r < radius-1.6), PLUM)
    m.paint(body & (t > 32) & (r < radius-2.2), BLACK)
    m.paint(body & (t > 32.5) & (r < radius-2.2), None)
    m.paint(body & (t > 38) & (r > radius-2.2), GRAPE)
    plate(m, start, u, v, r)
    shards(m, t, u, v, r)
    return m


def panel(m, x, y, z, broken):
    a = abs(x)
    bend = peak(x+6, 6)*peak(y+8, 5) * broken
    level = z + 2*bend*peak(z-16, 10)
    front = y+8 - .9*bend
    box = (a < 12) & (front > 0) & (y < 8) & (level < 16)
    m.paint(box, PURPLE)
    m.paint(box & (level > 15), PINK)
    m.paint(box & (z < 1), PLUM)
    m.paint(box & (a > 11.5) & (front > 2) & (y < 6) & (abs(z-8) < 4) & (z%2 < 1), GRAPE)
    m.paint(box & (y > 7) & (a < 9) & (abs(z-8) < 5), GRAPE)
    m.paint(box & (y > 7) & (a < 8) & (abs(z-8) < 4), IRIS)
    screen = box & (a < 11) & (front < 2) & (abs(level-10.5) < 4.5)
    m.paint(screen, PLUM)
    inner = screen & (a < 10) & (abs(level-10.5) < 3.5)
    m.paint(inner, (4, 0, 9))
    m.paint(inner & (front < 1), None)
    m.paint(inner & (level < 9) & (x%2 < 1), PLUM)
    for cx in (-7.5, -2.5, 2.5, 7.5):
        d = np.hypot(x-cx, z-3.5)
        button = (d < 1.35) & (front < 1) & (front > -.5)
        m.paint(button, GRAPE)
        m.paint(button & (d < .75), IRIS)
        m.paint(button & (d < .7) & (z > 3.5), PINK)
    if broken:
        split = x+5.8-.48*front-.45*np.sin(2*front)
        m.paint(box & (level > 14) & (front < 8) & (abs(split) < .77), BLACK)
        m.paint(box & (level > 15) & (front < 8) & (abs(split) < .3), None)
        m.paint(inner & (abs(x+3-.6*level-.4*np.sin(level*2)) < .31), (66, 42, 85))


def lamp(m, x, y, z, broken):
    h = z-16
    r = np.hypot(x, 1.25*y)
    socket = (r < 10.6) & (h >= -.5) & (h < 1.5)
    m.paint(socket, IRIS)
    m.paint(socket & (r < 9.5), BLACK)
    dome = (r*r + (1.16*h)**2 < 100) & (h >= 0)
    angle = np.arctan2(h+y-.5, x-2.2)
    lip = np.hypot(x-2.2, (h+y-.5)*.84) - .85*jag(angle)
    intact = dome & ~erode(dome) & (h > 1)
    if broken:
        intact &= (lip > 4) | (h < y)
    m.paint(intact, (113, 13, 239, 115))
    m.paint(intact & (x < 0), (219, 136, 255, 104))
    m.paint(intact & (h > 7), (185, 71, 255, 95))
    m.paint(intact & (h < 2.5), (102, 3, 174, 128))
    if broken:
        m.paint(intact & (lip < 5.1) & (h >= y), GRAPE)
        m.paint(intact & (lip < 4.45) & (h >= y), ROSE)
    glint = (x+4-.5*y)**2 + .75*(h+y-3)**2
    m.paint(intact & (glint < 7), ROSE)
    m.paint(intact & (glint < 2.3), WHITE)
    for i, height in enumerate((4.5, 6.5, 5)):
        wire = (h > 0) & (h < height) & (abs(y+1.6) < .65)
        wire = wire & (abs(x-(2*i-.5)-.27*np.sin(h+i)) < .55)
        m.paint(wire, STEEL)
        m.paint(wire & (h > height-2), SILVER)
        m.paint(wire & (h > height-.55), WHITE if i != 1 else (255, 188, 81))


def console(broken):
    m = Model(24, 18, 25)
    panel(m, *m.xyz, broken)
    lamp(m, *m.xyz, broken)
    return m


def drum():
    m = Model(14, 12, 14)
    x, y, z = m.xyz
    r = np.hypot(x, y*1.34)
    hoop = np.minimum(abs(z-2), abs(z-7.5))
    side = (r < 6.7+.65*peak(hoop, 1.4)) & (z < 13)
    m.paint(side, PINK)
    m.paint(side & (x > 4), PURPLE)
    m.paint(side & (hoop < 1.2), IRIS)
    m.paint(side & (hoop < .85), ROSE)
    m.paint(side & (hoop < .4) & (x < 0), PEARL)
    m.paint(side & (z < 1), PURPLE)
    lid = (r < 7.1) & (z >= 11.5)
    m.paint(lid, ROSE)
    m.paint(lid & (r < 6), (206, 126, 255))
    m.paint(lid & (r < 6) & (z > 13), None)
    m.paint(lid & (r >= 6) & (z > 13) & (x < 1), PEARL)
    bung = np.hypot(x+3.8, y+1.3)
    m.paint(lid & (bung < 1.6), PURPLE)
    m.paint(lid & (bung < .9), ROSE)
    return m


def torn_drum(flat):
    m = Model(20, 14, 8) if flat else Model(16, 12, 15)
    x, y, z = m.xyz
    u = x + (.2*z-.25 if flat else .22*z-.85)
    v = y + (.03*z if flat else .12*z-.6)
    r = np.hypot(u, (1.29 if flat else 1.19)*v)
    angle = np.arctan2(v, u)
    if flat:
        edge = 5.65 + .52*jag(angle) - .15*u
        fold = 2.65 + .65*np.sin(3*angle)
        radius = 6.5 + 1.65*peak(z-fold, 1.45) - peak(z-fold-1.6, 1)
        radius += 1.2*peak(v+2, 2)*peak(z-2, 2)
    else:
        edge = 10.7 + .94*jag(angle) - .38*u
        fold = 4.5 + .7*np.sin(2*angle) - .22*u
        radius = 6.1 - 1.6*peak(z-fold-2, 2) + .7*peak(z-fold, 1.5)
    radius += .55*np.cos(3*angle) + .65*peak(z-1, 1)
    rib = np.minimum(abs(z-fold), abs(z-1))
    wall = (z < edge) & ((r > radius-1.48) | (z < 1)) & (r < radius)
    m.paint(wall, GRAPE)
    m.paint(wall & (r < radius-1.5), PLUM)
    outside = wall & (r > radius-.97)
    m.paint(outside, PINK)
    m.paint(outside & (u > 3), PURPLE)
    m.paint(outside & (rib < 1.2), IRIS)
    m.paint(outside & (rib < .70), ROSE)
    m.paint(outside & (rib < .33), PEARL)
    m.paint(wall & (edge-z < 1), ROSE)
    m.paint(wall & (edge-z < .55), PEARL)
    if flat:
        # The lower hoop has peeled away and doubled back on itself.
        strip = (abs(x+6.6) < 3.6) & (abs(y+4.5+.24*x) < 1.35)
        m.paint(strip & (abs(z-1.8-.22*(x+6)) < .58), ROSE)
        m.paint(strip & (abs(z-2.4-.22*(x+6)) < .4), PEARL)
        curl = (abs(x-5.8-.32*(5-z)) < .7) & (abs(y+3.6-.25*z) < 1.55)
        m.paint(curl & (z < 4.8), ROSE)
    else:
        split = (abs(u-1+.35*(z-8)) < .56) & (z > 8) & (v < -2)
        m.paint(split, None)
    return m


def main():
    for name, model in (("lab_tank_fallen", fallen()), ("lab_console_broken", console(True)),
                        ("lab_drum_crushed", torn_drum(True)), ("lab_drum_tilted", torn_drum(False)),
                        ("cavelab_tank", tank()), ("cavelab_console", console(False)),
                        ("cavelab_canisters", drum())):
        model.save(name)


if __name__ == "__main__":
    main()
