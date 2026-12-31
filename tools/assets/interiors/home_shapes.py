"""Rounded solid parts for the house furniture. Box bounds are inclusive."""
import math


def rounded(g, x0, x1, y0, y1, z0, z1, radius, color):
    """Sweep a circular bevel round a rectangular core."""
    r = min(radius, (x1-x0+1)/2, (y1-y0+1)/2, (z1-z0+1)/2)
    for z in range(z0, z1+1):
        dz = max(0, r-.5-min(z-z0, z1-z))
        for y in range(y0, y1+1):
            dy = max(0, r-.5-min(y-y0, y1-y))
            if dy*dy + dz*dz > r*r:
                continue
            cut = math.ceil(r-.5-math.sqrt(r*r-dy*dy-dz*dz))
            for x in range(x0+cut, x1-cut+1):
                g.set(x, y, z, color(x, y, z) if callable(color) else color)


def cylinder(g, cx, cy, radius, z0, z1, color):
    """Upright and turned: `radius` may be a function of the height."""
    for z in range(int(z0), int(z1)+1):
        r = radius(z) if callable(radius) else radius
        for y in range(math.floor(cy-r), math.ceil(cy+r)+1):
            for x in range(math.floor(cx-r), math.ceil(cx+r)+1):
                if math.hypot(x-cx, y-cy) <= r:
                    g.set(x, y, z, color(x, y, z) if callable(color) else color)


def ball(g, cx, cy, cz, r, color):
    for z in range(math.floor(cz-r), math.ceil(cz+r)+1):
        for y in range(math.floor(cy-r), math.ceil(cy+r)+1):
            for x in range(math.floor(cx-r), math.ceil(cx+r)+1):
                if (x-cx)**2 + (y-cy)**2 + (z-cz)**2 <= r*r:
                    g.set(x, y, z, color(x, y, z) if callable(color) else color)


def sofa(g, colors, seats, arm, back, seat_height):
    """Sideways couch, facing east. Cushion piping follows the rounded edges."""
    wine, shadow, base, mid, light, gleam = colors
    w, d, h = g.sx, g.sy, g.sz
    for x in (4, w-10):
        for y in (5, d-11):
            rounded(g, x, x+5, y, y+5, 0, 5, 2, (91, 48, 34))
    rounded(g, 2, w-3, 1, d-2, 3, seat_height-5, 4,
            lambda x, y, z: wine if z < 6 else shadow if z == 7 else base)
    rounded(g, 0, back, 0, d-1, 4, h-1, back//2,
            lambda x, y, z: mid if z >= h-3 else base if z >= h-6 else shadow if x < 3 else base)
    rounded(g, 0, 3, 5, d-6, 8, h-9, 2, base)
    for y in (0, d-arm):
        rounded(g, 4, w-1, y, y+arm-1, 4, h-9, arm//2,
                lambda x, v, z: gleam if z == h-9 else light if z >= h-11 else mid if z >= h-14
                else base if z > 10 else shadow)
    for i in range(seats):
        start = arm + (d-2*arm)*i//seats
        end = arm + (d-2*arm)*(i+1)//seats - 1

        def fabric(x, y, z):
            edge = min(y-start, end-y, w-1-x)
            if z == seat_height-4:
                return light
            if z < seat_height-4 or edge == 0:
                return base
            if edge <= 2 or x >= w-8:
                return light
            return mid

        rounded(g, back, w-1, start, end, seat_height-8, seat_height, 5, fabric)
        rounded(g, back+4, w-5, start+2, end-2, seat_height-2, seat_height+1, 2,
                lambda x, y, z: light if x >= w-10 else mid)
        rounded(g, back-3, back+11, start, end, seat_height-2, h-5, 6,
                lambda x, y, z: light if z >= h-7 and x >= back+5
                else mid if min(y-start, end-y) > 2 and x >= back+2 else base)
