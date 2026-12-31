"""Generate the furniture variants in the city dome houses."""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from home_shapes import rounded, cylinder, ball
from make_westcity_house_furniture import streak
from lib.voxlib import RgbGrid, write_vox

OUT = Path(__file__).resolve().parents[3] / 'assets/models/interiors'


def save(name, grid):
    write_vox(str(OUT / f'dome_{name}.vox'), *grid.done())


def oval(g, cx, cy, rx, ry, bottom, top, color):
    for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
        for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
            if ((x-cx)/rx)**2 + ((y-cy)/ry)**2 <= 1:
                g.box(x, x, y, y, bottom, top, color)


def washer():
    from home_shapes import rounded

    g = RgbGrid(48, 24, 44)
    ice, white = (211, 239, 255), (249, 253, 255)
    blue, edge = (35, 136, 233), (142, 200, 255)
    steel, rubber = (155, 164, 174), (61, 65, 75)
    for x in (4, 39):
        for y in (5, 18):
            g.box(x, x+4, y, y+2, 0, 2, rubber)
    rounded(g, 0, 47, 4, 22, 2, 41, 2, edge)
    rounded(g, 1, 46, 3, 22, 3, 29, 2, ice)
    rounded(g, 0, 47, 4, 23, 40, 43, 2, white)
    g.box(2, 45, 5, 5, 43, 43, ice)
    g.box(1, 46, 3, 4, 38, 39, blue)
    g.box(1, 46, 3, 4, 31, 37, ice)
    rounded(g, 2, 23, 2, 4, 31, 37, 1, white)
    g.erase(5, 20, 2, 2, 32, 34)
    g.box(5, 20, 3, 3, 32, 34, edge)
    for x in (29, 37):
        rounded(g, x-3, x+3, 1, 4, 31, 37, 2, steel)
        g.box(x-2, x+2, 1, 1, 35, 37, white)
        g.box(x, x+1, 1, 1, 32, 34, rubber)
    g.box(1, 46, 2, 4, 26, 29, white)
    # The drum recedes behind a rubber seal. The latch side tips out on the left hinge.
    for x in range(10, 36):
        for z in range(3, 27):
            r = math.hypot(x-22.5, z-14.5)
            if r > 11:
                continue
            g.erase(x, x, 3, 14, z, z)
            g.set(x, 15, z, (43, 46, 53) if r < 8 else steel)
            if r > 9.5:
                g.box(x, x, 3, 14, z, z, rubber if r < 10 else steel)
            y = 4-(x-10)//5
            if r > 9.5:
                g.box(x, x, y, y+1, z, z, (201, 208, 212) if z > 17 else steel)
            else:
                g.set(x, y, z, (144, 198, 238, 54))
                if (x-19)**2+(z-19)**2 <= 6 or (x-z == 15 and 24 <= x <= 29):
                    g.set(x, y, z, white if x < 22 else steel)
    rounded(g, 10, 15, 2, 6, 12, 17, 2, steel)
    g.box(33, 39, 0, 5, 9, 20, blue)
    rounded(g, 33, 38, 0, 2, 11, 19, 1, white)
    for side in (0, 47):
        for z in (9, 15, 21, 27):
            g.box(side, side, 8, 18, z, z+1, ice)
    g.box(5, 42, 23, 23, 7, 37, steel)
    for z in range(10, 24, 3):
        g.box(10, 37, 23, 23, z, z, rubber)
    for x in (9, 18):
        rounded(g, x-3, x+3, 22, 23, 28, 34, 1, blue)
        g.box(x-1, x+1, 23, 23, 30, 32, rubber)
    save('washer', g)


def pedestal(g, width, depth, height, base, stem, edge, top):
    cx, cy = (width-1)/2, (depth-1)/2
    for z, radius in enumerate((.47, .51, .49, .4, .31)):
        oval(g, cx, cy, width*radius/2, depth*radius/2, z, z, base if z < 2 else stem)
    oval(g, cx, cy, 4, 4, 4, height-4, stem)
    oval(g, cx, cy, 6, 6, height-5, height-4, base)
    oval(g, cx, cy, width/2-1, depth/2-1, height-3, height-3, base)
    oval(g, cx, cy, width/2, depth/2, height-2, height-1, edge)
    oval(g, cx, cy, width/2-.6, depth/2-.6, height-1, height-1, top)


def bouquet(g, x, y, z):
    gold, porcelain = (156, 122, 60), (238, 222, 169)
    for k, r in enumerate((2, 3, 3, 3, 2, 1.5, 2)):
        oval(g, x, y, r, r, z+k, z+k, gold if k in (0, 6) else porcelain)
    for dx, dy, h, color in [(3, 1, 21, (224, 18, 30)), (-4, 0, 16, (245, 196, 8)),
                             (1, -3, 13, (215, 15, 44)), (-1, 3, 18, (255, 215, 17)),
                             (5, -1, 15, (254, 200, 8))]:
        for k in range(7, h+1):
            t = (k-7)/(h-7)
            u, v = x+round(t*dx), y+round(t*dy)
            g.set(u, v, z+k, (39, 114, 22))
            if k in (9, 12):
                for i in range(1, 4):
                    g.box(u+i*(1 if dx > 0 else -1), u+i*(1 if dx > 0 else -1),
                          v, v+1, z+k+i-1, z+k+i, (86, 151, 24))
        oval(g, u, v, 1.6, 1.6, z+h-1, z+h, color)
        g.set(u, v, z+h+1, color)



def blue_table(places):
    from make_westcity_house_furniture import place, spray

    g = RgbGrid(96, 52, 44 if places else 84)
    navy, blue, trim, lilac = (7, 7, 112), (26, 31, 191), (64, 64, 240), (112, 112, 249)
    for z, r in enumerate((19, 22, 23, 23, 22, 21, 19, 16, 13, 11)):
        oval(g, 47.5, 25.5, r, r*.8, z, z, navy if z < 7 else blue)
    cylinder(g, 47.5, 25.5, lambda z: 7+((z-18)/6)**2, 10, 30,
             lambda x, y, z: navy if x > 51 else trim if x < 45 else blue)
    cylinder(g, 47.5, 25.5, 15, 29, 32, navy)
    for k in range(7):
        inset = (4, 2, 1, 0, 0, .35, 1)[k]
        oval(g, 47.5, 25.5, 48-inset, 26-inset, 31+k, 31+k,
             blue if k < 2 else trim if k < 5 else (155, 155, 255) if k == 5 else lilac)
    if places:
        for x in (19, 76):
            place(g, x, 24, 38)
    else:
        spray(g, 47, 21, 38, 84)
    save('table_places' if places else 'table_flowers', g)


def maroon_table():
    g = RgbGrid(24, 34, 17)
    wine, ruby = (90, 6, 43), (151, 15, 52)
    pedestal(g, 24, 34, 17, wine, ruby, (115, 8, 41), wine)
    for x in range(24):
        for y in range(34):
            if not g.get(x, y, 16):
                continue
            shade = abs(x-11.5)
            color = wine if shade < 3 else ruby if shade < 7 else (180, 23, 58)
            distance = min(abs(x+y-k) for k in (14, 42))
            if distance <= 1:
                color = (251, 201, 231) if distance == 0 else (228, 149, 202)
            g.set(x, y, 16, color)
    save('table_maroon', g)


def gold_vase():
    from props.make_collectibles import VASE_RAMPS, build_vase

    # Keep the carved gallery profile, changing only the glaze.
    VASE_RAMPS['gold'] = ((113, 53, 12), (176, 88, 24), (222, 143, 38),
                          (255, 193, 57), (255, 220, 111), (255, 244, 179))
    write_vox(str(OUT / 'dome_vase_gold.vox'), *build_vase('gold'))


def dining():
    g = RgbGrid(32, 44, 44)
    wood, hem = (104, 49, 24), (114, 7, 42)
    for x in (3, 27):
        for y in (3, 39):
            g.box(x, x+1, y, y+1, 0, 15, wood)
            g.box(x-1, x+2, y-1, y+2, 11, 14, hem)
    g.box(2, 29, 2, 41, 14, 16, wood)
    for x in range(32):
        for y in range(44):
            corner = max(0, 4-x, x-27) + max(0, 4-y, y-39)
            if corner > 5:
                continue
            d = min(abs(x+y-k) for k in (14, 60))
            color = [(112, 6, 48), (141, 9, 54), (174, 13, 61), (192, 22, 58)][int(abs(x-15.5)//4)]
            if d <= 1 or d == 4:
                color = (251, 194, 226)
            edge = corner == 5 or x in (0, 31) or y in (0, 43)
            if edge:
                g.box(x, x, y, y, 10+(x+y)%2, 13, hem)
            g.box(x, x, y, y, 14 if edge else 16, 17, color)
    for x in (8, 23):
        oval(g, x, 22, 5, 5, 18, 18, (206, 126, 48))
        oval(g, x, 22, 5, 5, 19, 19, (255, 231, 141))
        oval(g, x, 22, 3.8, 3.8, 19, 19, (245, 193, 66))
        for y in (15, 29):
            g.box(x-4, x+4, y, y, 18, 18, (194, 195, 207))
            g.box(x+2, x+4, y-1, y+1, 18, 18, (230, 228, 213))
    bouquet(g, 15, 36, 18)
    g.box(15, 16, 6, 7, 18, 21, (242, 170, 61))
    oval(g, 15.5, 6.5, 2.2, 2.2, 22, 23, (193, 185, 204))
    save('dining_table', g)



IVORY, SILVER, SLATE = (229, 229, 224), (171, 173, 173), (75, 79, 87)


def monitor(g):
    rounded(g, 14, 39, 61, 93, 30, 34, 2, SILVER)
    cylinder(g, 26, 77, 9, 34, 39, SLATE)
    for x in range(10, 36):
        taper = max(0, 31-x)//2
        y = 55+taper
        top = 70-taper
        g.box(x, x, y, 154-y, 37+taper//2, top, SILVER if x < 30 else IVORY)
        if x < 29:
            for v in range(67, 89, 3):
                g.set(x, v, top, SLATE)
            if x > 17:
                for z in range(46, 60, 3):
                    g.set(x, y, z, SLATE)
                    g.set(x, 154-y, z, SLATE)
    rounded(g, 30, 41, 55, 99, 36, 71, 4,
            lambda x, y, z: IVORY if z > 65 or x > 38 else SILVER)
    for y in range(59, 96):
        for z in range(41, 69):
            r = ((y-77)/17)**4+((z-55)/13)**4
            if r < 1.4:
                g.set(41, y, z, SLATE)
            if r < 1:
                x = 43-round(r)
                g.box(41, x-1, y, y, z, z, (40, 61, 79))
                g.set(x, y, z, (161, 210, 230, 120 if z-y > -14 else 56))
    for y in (61, 65, 69):
        g.box(41, 42, y, y+1, 39, 40, SLATE)
    g.set(42, 91, 40, (60, 220, 60))
    g.set(41, 91, 40, SLATE)
    for i in range(35):
        x = 11-round(6*math.sin(math.pi*i/34))
        y = 76+i
        z = max(31, 47-i)
        g.box(x, x+1, y, y+1, z, z+1, SLATE)


def peripherals(g):
    rounded(g, 8, 41, 104, 124, 30, 41, 2, IVORY)
    rounded(g, 40, 42, 105, 123, 31, 40, 1, SILVER)
    g.box(42, 42, 108, 121, 37, 38, SLATE)
    g.box(42, 42, 107, 108, 33, 34, (46, 200, 65))
    rounded(g, 46, 58, 60, 94, 30, 32, 1, SILVER)
    for row in range(4):
        x = 47+3*row
        for i in range(8):
            y = 62+i*4+row%2
            if row == 3 and 2 <= i <= 5:
                continue
            g.box(x, x+1, y, y+2, 33, 34, (119, 122, 128) if (row+i)%3 else IVORY)
    g.box(56, 57, 71, 85, 33, 34, IVORY)
    rounded(g, 48, 56, 102, 109, 30, 34, 3, IVORY)
    g.box(49, 52, 105, 105, 34, 34, SLATE)


def wastebasket(g):
    tan, shadow = (197, 161, 135), (129, 98, 76)
    for z in range(24):
        r = 9+z*.14
        cylinder(g, 31.5, 13, r, z, z, lambda x, y, h: shadow if h >= 21 or x%5 == 0 else tan)
        if z > 2:
            cylinder(g, 31.5, 13, r-2, z, z, None)
    for x, y, h in ((26, 13, 23), (34, 18, 27), (37, 10, 24), (30, 9, 25)):
        for z in range(6, h, 5):
            ball(g, x+math.sin(z), y+math.cos(z), z, 4.5, IVORY if z%3 else SILVER)
        ball(g, x, y, h, 3.5, (253, 250, 243))


def workstation():
    g = RgbGrid(64, 132, 72)
    oak, bevel, dark = (196, 151, 118), (225, 190, 160), (115, 77, 55)
    for x in (4, 54):
        for y in (32, 122):
            rounded(g, x, x+5, y, y+5, 0, 25, 1, lambda u, v, z: streak(dark, z, u))
    rounded(g, 4, 9, 34, 123, 8, 25, 1, lambda x, y, z: streak(oak, y, z))
    rounded(g, 4, 59, 33, 125, 19, 25, 2, dark)
    rounded(g, 0, 63, 28, 131, 25, 29, 2,
            lambda x, y, z: dark if z < 29 else bevel if min(x, 63-x, y-28, 131-y) in (5, 6)
            else streak(oak, y, x))
    # Leave the back strip of the desk clear behind the drive.
    equipment = RgbGrid(64, 132, 72)
    peripherals(equipment)
    monitor(equipment)
    for z in range(30, 72):
        for y in range(48, 125):
            for x in range(64):
                g.set(x, y-18, z, equipment.get(x, y, z))
    wastebasket(g)
    save('workstation', g)


OAK, LIP, RAIL, DARK = (201, 125, 78), (230, 160, 113), (143, 82, 43), (95, 53, 26)


def panel(start, end, bottom, top, put):
    """Nested oak rails around a recessed handhold."""
    cx, cz = (start+end)/2, (bottom+top)/2
    for u in range(start, end+1):
        for z in range(bottom, top+1):
            edge = min(u-start, end-u, z-bottom, top-z)
            c = DARK if edge < 2 else OAK if edge in (4, 5) else RAIL
            depth = 1 if edge < 2 or edge > 5 else 2
            if abs(u-cx) < 6 and abs(z-cz) <= 3:
                c = (38, 17, 7) if z > cz-2 else OAK
                depth = 0 if z > cz-2 else 1
            for k in range(depth+1):
                put(u, z, k, streak(c, u, z))



def open_drawer(g, y, shades):
    g.erase(13, 30, y, y+42, 6, 26)
    g.box(15, 45, y, y+42, 7, 9, DARK)
    for v in (y, y+40):
        g.box(15, 45, v, v+2, 10, 23, lambda x, u, z: streak(RAIL, x, z))
    panel(y, y+42, 5, 27, lambda u, z, k, c: g.set(45+k, u, z, c))
    for z, color in ((10, (21, 128, 119)), (14, shades[0])):
        rounded(g, 17, 44, y+3, y+39, z, z+4, 2, color)
    for x in range(18, 45):
        for v in range(y+4, y+39):
            wave = math.sin(.34*v+.19*x)+math.cos(.3*x-.18*v)
            top = 24+round(1.3*wave)-max(0, x-42)
            c = shades[3] if x >= 40 else shades[2 if wave > .9 else 0 if wave < -.7 else 1]
            g.box(x, x, v, v, 18, top, streak(c, v, x))
    if y == 49:
        rounded(g, 26, 44, y+2, y+5, 17, 24, 1, (16, 135, 98))


def cabinet(tall):


    high = 64 if tall else 32
    g = RgbGrid(32 if tall else 48, 96, high)
    for x in (2, 24):
        for y in (3, 87):
            rounded(g, x, x+5, y, y+5, 0, 4, 1, DARK)
    g.box(1, 28, 2, 93, 3, high-4, DARK)
    for base in range(0, high, 32):
        rounded(g, 1, 30, 1, 94, base+3, base+5, 1, RAIL)
        for y, sign in ((2, -1), (93, 1)):
            panel(1, 29, base+5, base+27, lambda u, z, k, c: g.set(u, y+sign*k, z, c))

        if tall:
            for y in (3, 33, 63):
                panel(y, y+29, base+5, base+27, lambda u, z, k, c: g.set(28+k, u, z, c))
        else:
            open_drawer(g, 4, ((25, 68, 173), (27, 128, 245), (64, 173, 255), (112, 39, 248)))
            open_drawer(g, 49, ((107, 6, 43), (167, 0, 69), (227, 12, 97), (146, 2, 55)))


        g.box(0, 1, 4, 91, base+6, base+26, lambda x, y, z: streak(DARK if y in (8, 87) or z-base in (9, 23) else RAIL, y, z))
        rounded(g, 0, 31, 0, 95, base+28, base+31, 2,
                lambda x, y, z: DARK if z < base+30 else OAK)
    for x in range(1, 31):
        for y in range(1, 95):
            d = min(x, 31-x, y, 95-y)
            g.set(x, y, high-1, LIP if d == 1 else RAIL if d <= 3 else streak(OAK, y, x))
    save('cabinet_tall' if tall else 'cabinet_open', g)



def stairwell():
    """Rail on the first row, then the original 32 px opening to the west."""
    from make_dome_study import tread

    g = RgbGrid(48, 80, 54)
    for step, height in enumerate((8, 24, 40)):
        x0 = 16*step
        g.box(x0, x0+15, 16, 79, 0, height-5, DARK)
        tread(g, x0, 16, height)
        if step:
            for z in range(height-16, height-4):
                g.box(x0, x0, 18, 77, z, z, (82, 60, 49) if z%6 else (56, 38, 29))
    for y in (16, 78):
        g.box(0, 47, y, y+1, 0, 39,
              lambda x, v, z: (136, 133, 132) if z > 36 else (96, 93, 92) if z%12 == 0 else (123, 123, 123))
    g.box(0, 1, 18, 77, 8, 39, (22, 19, 20))
    rounded(g, 22, 27, 4, 9, 40, 47, 1, lambda x, y, z: streak(RAIL, z, x))
    g.box(22, 27, 4, 9, 40, 41, DARK)
    g.box(23, 24, 4, 4, 42, 47, LIP)
    rounded(g, 0, 29, 4, 9, 48, 51, 1,
            lambda x, y, z: streak((246, 230, 222) if z == 51 else OAK if z == 49 else RAIL, x, y))
    save('stairwell', g)


if __name__ == '__main__':
    washer()
    blue_table(True)
    blue_table(False)
    maroon_table()
    gold_vase()
    dining()
    workstation()
    cabinet(False)
    cabinet(True)
    stairwell()
