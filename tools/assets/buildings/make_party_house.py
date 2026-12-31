#!/usr/bin/env python3
"""Generate the Party House (areas 8/33 and 8/35) and its yard props.

Writes party_house.vox, party_house_west.vox, lawn_flamingo.vox,
garden_gnome.vox, and stone_birdbath.vox.

Run from the repository root:
  python3 tools/assets/buildings/make_party_house.py
"""
import math
import os
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import clamp, h3, hollow_interior, set_vox, write_vox  # noqa: E402

# ---------------------------------------------------------------------------
# Party House (assets/models/buildings/party_house.vox)
# ---------------------------------------------------------------------------
WX0, WZ_S = 144, -70
SX, SY, SZ = 216, 80, 112

HOUSE_PALETTE = [
    (72, 0, 156),     # 1:  purple groove
    (98, 0, 210),     # 2:  purple shade
    (132, 52, 224),   # 3:  purple main
    (171, 88, 255),   # 4:  purple highlight
    (0, 67, 142),     # 5:  blue groove
    (19, 114, 210),   # 6:  blue shade
    (72, 152, 232),   # 7:  blue main
    (126, 200, 255),  # 8:  blue highlight
    (62, 36, 18),     # 9:  post/sill dark
    (88, 52, 28),     # 10: post shade
    (118, 72, 38),    # 11: post main
    (148, 94, 52),    # 12: post highlight
    (120, 82, 34),    # 13: window frame dark
    (164, 116, 48),   # 14: window frame mid
    (196, 148, 58),   # 15: window frame main
    (232, 192, 82),   # 16: window frame glint
    (38, 38, 40),     # 17: glass dark        (windows=17-20 glow at night)
    (64, 62, 60),     # 18: glass mid
    (104, 82, 66),    # 19: glass streak
    (140, 114, 84),   # 20: glass glint
    (244, 251, 24),   # 21: roof bright chartreuse
    (212, 222, 8),    # 22: roof light lime
    (176, 184, 0),    # 23: roof main lime
    (142, 148, 0),    # 24: roof mid olive
    (108, 114, 0),    # 25: roof shade olive
    (72, 84, 0),      # 26: roof seam dark
    (164, 172, 12),   # 27: roof ridge cap
    (238, 242, 244),  # 28: stoop highlight
    (204, 208, 212),  # 29: stoop main
    (164, 168, 174),  # 30: stoop shade
    (132, 136, 142),  # 31: stoop speck
    (28, 16, 16),     # 32: interior dark
    (52, 28, 28),     # 33: interior wall
    (204, 16, 28),    # 34: red carpet main
    (148, 10, 20),    # 35: red carpet shade
    (236, 48, 56),    # 36: red carpet highlight
    (248, 252, 255),  # 37: PARTY text bright white
    (216, 228, 244),  # 38: PARTY text main
    (118, 138, 172),  # 39: PARTY text shadow/bevel
    (232, 236, 240),  # 40: speaker silver highlight
    (196, 200, 206),  # 41: speaker light grey
    (156, 160, 166),  # 42: speaker mid grey
    (112, 116, 124),  # 43: speaker dark grey
    (56, 58, 64),     # 44: speaker horn interior
]
(P_GROOVE, P_SHADE, P_MAIN, P_HI,
 B_GROOVE, B_SHADE, B_MAIN, B_HI,
 POST_DARK, POST_SHADE, POST_MAIN, POST_HI,
 WIN_DARK, WIN_MID, WIN_MAIN, WIN_GLINT,
 G_DARK, G_MID, G_STREAK, G_GLINT,
 R_HI, R_LIGHT, R_MAIN, R_MID, R_SHADE, R_SEAM, R_RIDGE,
 ST_HI, ST_MAIN, ST_SHADE, ST_SPECK,
 INT_DARK, INT_WALL, CARPET_MAIN, CARPET_SHADE, CARPET_HI,
 TXT_HI, TXT_MAIN, TXT_SHADE,
 SPK_HI, SPK_LIGHT, SPK_MAIN, SPK_SHADE, SPK_DARK) = range(1, 45)

# Inclusive world-px bounds of the three structural blocks.
LW_X0, LW_X1 = 152, 207
CB_X0, CB_X1 = 208, 295
RW_X0, RW_X1 = 296, 351
WING_Z0, WING_Z1 = -144, -89
CTR_Z0, CTR_Z1 = -144, -81

WING_RIDGE_Z, WING_RIDGE_H, WING_SLOPE = -116.5, 77.0, 1.20
CTR_RIDGE_X, CTR_RIDGE_H, CTR_SLOPE = 252.0, 92.0, 1.12

DOOR_X0, DOOR_X1, DOOR_H, DOOR_BACK = 224, 247, 32, -114


class HouseGrid:
    def __init__(self):
        self.data = bytearray(SX * SY * SZ)

    @staticmethod
    def index(wx, h, wz):
        vx, vy = wx - WX0, WZ_S - wz
        if 0 <= vx < SX and 0 <= vy < SY and 0 <= h < SZ:
            return (h * SY + vy) * SX + vx
        return -1

    def set(self, wx, h, wz, c):
        i = self.index(wx, h, wz)
        if i >= 0:
            self.data[i] = c

    def get(self, wx, h, wz):
        i = self.index(wx, h, wz)
        return self.data[i] if i >= 0 else 0


def wing_roof_top(wz):
    return int(WING_RIDGE_H - abs(wz + 0.5 - WING_RIDGE_Z) * WING_SLOPE)


def center_roof_top(wx):
    return int(CTR_RIDGE_H - abs(wx + 0.5 - CTR_RIDGE_X) * CTR_SLOPE)


def stripe_colour(u, h, seed, start_purple=False):
    """8 px vertical alternating blue/purple siding stripes matching the GBA palette."""
    band, col = u // 8, u % 8
    is_purple = ((band % 2) == 1) ^ start_purple
    if is_purple:
        groove, shade, main, hi = P_GROOVE, P_SHADE, P_MAIN, P_HI
    else:
        groove, shade, main, hi = B_GROOVE, B_SHADE, B_MAIN, B_HI
    if col == 0:
        return groove
    if col == 1:
        return shade
    if col == 7:
        return shade
    if col == 2:
        return hi if h3(u, h // 4, seed) > 0.30 else main
    r = h3(u, h // 6 + band, seed + 5)
    if r < 0.12:
        return shade
    if r > 0.86:
        return hi
    return main


def build_wing_block(g, x0, x1, is_left):
    """Build either the left or right side wing with 8 px blue/purple vertical stripes."""
    seed = 11 if is_left else 23
    for wz in range(WING_Z0, WING_Z1 + 1):
        top = wing_roof_top(wz) - 2
        for wx in range(x0, x1 + 1):
            outer_z = wz in (WING_Z0, WING_Z1)
            outer_x = (wx == x0) if is_left else (wx == x1)
            for h in range(0, top + 1):
                if h == 0:
                    c = POST_DARK
                elif h == 1:
                    c = POST_SHADE
                elif outer_z:
                    u = wx - (x0 + 4)
                    c = stripe_colour(max(0, u), h, seed + (0 if wz == WING_Z1 else 3),
                                      start_purple=False)
                elif outer_x:
                    c = stripe_colour(wz - WING_Z0, h, seed + 7, start_purple=False)
                else:
                    c = P_SHADE
                # Subtle recessed vertical groove on outermost wall face.
                if (outer_z or outer_x) and h > 1 and c in (P_GROOVE, B_GROOVE):
                    # Back the groove 1 voxel inward so there are no see-through holes.
                    if wz == WING_Z1:
                        g.set(wx, h, wz - 1, c)
                    elif wz == WING_Z0:
                        g.set(wx, h, wz + 1, c)
                    elif outer_x:
                        g.set(wx + (1 if is_left else -1), h, wz, c)
                    continue
                g.set(wx, h, wz, c)


def build_center_block(g):
    """Build the protruding central bay and its tall triangular front/back gables."""
    for wx in range(CB_X0, CB_X1 + 1):
        top = center_roof_top(wx) - 2
        for wz in range(CTR_Z0, CTR_Z1 + 1):
            outer_z = wz in (CTR_Z0, CTR_Z1)
            outer_x = wx in (CB_X0, CB_X1)
            for h in range(0, top + 1):
                if h == 0:
                    c = POST_DARK
                elif h == 1:
                    c = POST_SHADE
                elif outer_z:
                    # 212..219 is purple (band 0), matching 2D facade right of west post.
                    u = max(0, wx - (CB_X0 + 4))
                    c = stripe_colour(u, h, 31 if wz == CTR_Z1 else 37, start_purple=True)
                elif outer_x and wz > WING_Z1:
                    c = stripe_colour(wz - WING_Z1, h, 43, start_purple=True)
                else:
                    c = P_SHADE
                if (outer_z or (outer_x and wz > WING_Z1)) and h > 1 and c in (P_GROOVE, B_GROOVE):
                    if wz == CTR_Z1:
                        g.set(wx, h, wz - 1, c)
                    elif wz == CTR_Z0:
                        g.set(wx, h, wz + 1, c)
                    elif outer_x:
                        g.set(wx + (1 if wx == CB_X0 else -1), h, wz, c)
                    continue
                g.set(wx, h, wz, c)


def build_corner_post(g, x0, z0, top, seed):
    """4x4 dark brown timber corner post with vertical wood grain."""
    for wx in range(x0, x0 + 4):
        for wz in range(z0, z0 + 4):
            for h in range(0, top + 1):
                if h <= 1:
                    c = POST_DARK
                else:
                    edge = wx in (x0, x0 + 3) and wz in (z0, z0 + 3)
                    r = h3(wx, h // 4, wz, seed)
                    if edge:
                        c = POST_SHADE
                    elif r < 0.25:
                        c = POST_SHADE
                    elif r > 0.78:
                        c = POST_HI
                    else:
                        c = POST_MAIN
                g.set(wx, h, wz, c)


def shingle_colour(course, joint_pos, wx, wz, seed):
    """Vibrant lime-yellow / chartreuse roof shingle shading."""
    stagger = (joint_pos + (course % 2) * 4) // 8
    r = h3(course, stagger, 0, seed)
    if r > 0.74:
        c = R_HI
    elif r > 0.42:
        c = R_LIGHT
    elif r > 0.16:
        c = R_MAIN
    else:
        c = R_MID
    if (joint_pos + (course % 2) * 4) % 8 == 0:
        c = R_SHADE
    elif h3(wx, wz, course, seed + 9) > 0.93:
        c = R_SHADE
    return c


def build_wing_roofs(g):
    """E-W pitched shingled roofs over both side wings."""
    for x0, x1, is_left in ((LW_X0 - 6, CB_X0 + 8, True), (CB_X1 - 8, RW_X1 + 6, False)):
        seed = 51 if is_left else 59
        for wz in range(WING_Z0 - 4, WING_Z1 + 5):
            d = abs(wz + 0.5 - WING_RIDGE_Z)
            top = wing_roof_top(wz)
            course = int(d / 5.0)
            frac = d - course * 5.0
            for wx in range(x0, x1 + 1):
                # Inside center roof envelope: defer to the steeper center gable.
                if CB_X0 - 4 <= wx <= CB_X1 + 4 and top <= center_roof_top(wx) + 1:
                    continue
                body = shingle_colour(course, wx, wx, wz, seed)
                lip = frac > 4.0
                if lip:
                    body = R_SEAM if frac > 4.6 else R_SHADE
                if d < 1.8:
                    body = R_RIDGE
                thick_top = top + (1 if (lip or d < 1.8) else 0)
                for h in range(top - 2, thick_top + 1):
                    g.set(wx, h, wz, body if h >= top else R_SHADE)
                # Gable-end bargeboards on far west / east eaves.
                if (is_left and wx <= LW_X0 - 5) or (not is_left and wx >= RW_X1 + 5):
                    for i, c in enumerate((R_HI, R_MAIN, R_SHADE, R_SEAM)):
                        g.set(wx, top - i + 1, wz, c)
                # Fascia trim under front/back eaves.
                if wz in (WING_Z0 - 4, WING_Z1 + 4):
                    g.set(wx, top - 3, wz, R_SEAM)


def build_center_roof(g):
    """Tall steep N-S central gable roof overhanging the center bay."""
    for wx in range(CB_X0 - 8, CB_X1 + 9):
        d = abs(wx + 0.5 - CTR_RIDGE_X)
        top = center_roof_top(wx)
        course = int(d / 5.0)
        frac = d - course * 5.0
        for wz in range(CTR_Z0 - 5, CTR_Z1 + 5):
            body = shingle_colour(course, wz, wx, wz, 71)
            lip = frac > 4.0
            if lip:
                body = R_SEAM if frac > 4.6 else R_SHADE
            if d < 2.0:
                body = R_RIDGE
            thick_top = top + (1 if (lip or d < 2.0) else 0)
            for h in range(top - 2, thick_top + 1):
                g.set(wx, h, wz, body if h >= top else R_SHADE)
            # Thick stepped bargeboard along front and back gable slopes.
            if wz >= CTR_Z1 + 3 or wz <= CTR_Z0 - 4:
                for i, c in enumerate((R_HI, R_LIGHT, R_MAIN, R_SHADE)):
                    g.set(wx, top - i + 1, wz, c)
            # Dark fascia under the side eaves of the central gable.
            if wx in (CB_X0 - 8, CB_X0 - 7, CB_X1 + 7, CB_X1 + 8):
                g.set(wx, top - 3, wz, R_SEAM)


def build_window_south(g, x0, x1, h0, h1, face):
    """32x32 golden-tan wooden 4-pane window on a south wall face."""
    xm, hm = (x0 + x1) // 2, (h0 + h1) // 2
    for wx in range(x0, x1 + 1):
        for h in range(h0, h1 + 1):
            border = wx < x0 + 3 or wx > x1 - 3 or h < h0 + 3 or h > h1 - 3
            if border:
                if h > h1 - 3 or wx < x0 + 3:
                    c = WIN_GLINT if (h == h1 or wx == x0) else WIN_MAIN
                else:
                    c = WIN_DARK if (h == h0 or wx == x1) else WIN_MID
                g.set(wx, h, face + 1, c)
                g.set(wx, h, face, c)
                continue
            mullion = wx in (xm, xm + 1) or h in (hm, hm + 1)
            g.set(wx, h, face + 1, 0)
            if mullion:
                g.set(wx, h, face, WIN_MAIN if (wx == xm or h == hm + 1) else WIN_DARK)
                g.set(wx, h, face - 1, WIN_DARK)
            else:
                g.set(wx, h, face, 0)
                s = (wx + h) % 11
                if s in (0, 1):
                    c = G_STREAK
                elif s == 2:
                    c = G_GLINT
                else:
                    c = G_MID if h3(wx, h, 0, 81) > 0.52 else G_DARK
                g.set(wx, h, face - 1, c)
                g.set(wx, h, face - 2, G_DARK)
    # Proud sill under the window.
    for wx in range(x0 - 1, x1 + 2):
        g.set(wx, h0 - 1, face + 1, WIN_DARK)
        g.set(wx, h0 - 1, face + 2, WIN_DARK)
        g.set(wx, h0, face + 2, WIN_MAIN)


def build_window_north(g, x0, x1, h0, h1, face):
    """Smaller 4-pane window on the north (back) wall face."""
    xm, hm = (x0 + x1) // 2, (h0 + h1) // 2
    for wx in range(x0, x1 + 1):
        for h in range(h0, h1 + 1):
            border = wx < x0 + 2 or wx > x1 - 2 or h < h0 + 2 or h > h1 - 2
            if border:
                c = WIN_MAIN if h > h0 + 1 else WIN_DARK
                g.set(wx, h, face - 1, c)
                g.set(wx, h, face, c)
                continue
            if wx in (xm, xm + 1) or h in (hm, hm + 1):
                g.set(wx, h, face, WIN_MAIN)
                g.set(wx, h, face + 1, WIN_DARK)
                continue
            g.set(wx, h, face, 0)
            s = (wx + h) % 11
            c = G_STREAK if s in (0, 1) else (G_MID if h3(wx, h, 1, 83) > 0.55 else G_DARK)
            g.set(wx, h, face + 1, c)
            g.set(wx, h, face + 2, G_DARK)
    for wx in range(x0 - 1, x1 + 2):
        g.set(wx, h0 - 1, face - 1, WIN_DARK)
        g.set(wx, h0 - 1, face - 2, WIN_DARK)


def build_window_side(g, wx_face, outward, z0, z1, h0, h1):
    """4-pane window on the west or east side wall."""
    zm, hm = (z0 + z1) // 2, (h0 + h1) // 2
    for wz in range(z0, z1 + 1):
        for h in range(h0, h1 + 1):
            border = wz < z0 + 2 or wz > z1 - 2 or h < h0 + 2 or h > h1 - 2
            if border:
                c = WIN_MAIN if h > h0 + 1 else WIN_DARK
                g.set(wx_face, h, wz, c)
                g.set(wx_face + outward, h, wz, c)
                continue
            if wz in (zm, zm + 1) or h in (hm, hm + 1):
                g.set(wx_face, h, wz, WIN_MAIN)
                g.set(wx_face - outward, h, wz, WIN_DARK)
                continue
            g.set(wx_face, h, wz, 0)
            s = (h - wz) % 11
            c = G_STREAK if s in (0, 1) else (G_MID if h3(wz, h, 0, 85) > 0.55 else G_DARK)
            g.set(wx_face - outward, h, wz, c)
            g.set(wx_face - 2 * outward, h, wz, G_DARK)
    for wz in range(z0 - 1, z1 + 2):
        g.set(wx_face + outward, h0 - 1, wz, WIN_DARK)
        g.set(wx_face + 2 * outward, h0 - 1, wz, WIN_DARK)


def build_doorway_and_stoop(g):
    """Recessed open doorway with crimson carpet, dark wood frame, and 2-step concrete stoop."""
    # Carve deep open passage (rows -14..-11) so live green door sprite & player fit cleanly.
    for wz in range(DOOR_BACK, CTR_Z1 + 1):
        for wx in range(DOOR_X0, DOOR_X1 + 1):
            for h in range(1, DOOR_H + 1):
                g.set(wx, h, wz, 0)
            # Plush red carpet floor inside behind the doorway threshold (wz <= -88).
            if wz <= -88:
                dist = abs(wx + 0.5 - (DOOR_X0 + DOOR_X1 + 1) * 0.5)
                if dist > 9.5 or wz < DOOR_BACK + 4:
                    c = CARPET_SHADE
                elif dist < 5.0 and h3(wx, wz, 0, 91) > 0.55:
                    c = CARPET_HI
                else:
                    c = CARPET_MAIN if h3(wx, wz, 1, 91) > 0.18 else CARPET_SHADE
                g.set(wx, 0, wz, c)
        if wz <= CTR_Z1 - 2:
            for h in range(0, DOOR_H + 2):
                g.set(DOOR_X0 - 1, h, wz, INT_WALL)
                g.set(DOOR_X1 + 1, h, wz, INT_WALL)
            for wx in range(DOOR_X0, DOOR_X1 + 1):
                g.set(wx, DOOR_H + 1, wz, INT_DARK)
    # Dark interior back wall at the end of the passage.
    for wx in range(DOOR_X0 - 1, DOOR_X1 + 2):
        for h in range(0, DOOR_H + 2):
            g.set(wx, h, DOOR_BACK - 1, INT_DARK)

    # Heavy dark-brown wooden door frame (jambs and lintel 1 px proud of wall face).
    face = CTR_Z1 + 1
    for h in range(0, DOOR_H + 5):
        for wx, c in ((DOOR_X0 - 4, POST_DARK), (DOOR_X0 - 3, POST_MAIN),
                      (DOOR_X0 - 2, POST_HI), (DOOR_X0 - 1, POST_SHADE),
                      (DOOR_X1 + 1, POST_SHADE), (DOOR_X1 + 2, POST_HI),
                      (DOOR_X1 + 3, POST_MAIN), (DOOR_X1 + 4, POST_DARK)):
            g.set(wx, h, face, c)
            g.set(wx, h, face - 1, c)
    for wx in range(DOOR_X0 - 4, DOOR_X1 + 5):
        for h, c in ((DOOR_H + 1, POST_DARK), (DOOR_H + 2, POST_SHADE),
                     (DOOR_H + 3, POST_MAIN), (DOOR_H + 4, POST_HI),
                     (DOOR_H + 5, POST_MAIN)):
            g.set(wx, h, face, c)
            g.set(wx, h, face - 1, c)
        g.set(wx, DOOR_H + 5, face + 1, POST_HI)

    # 2-step concrete entrance stoop:
    # Upper step / threshold in row -11 (wz -87..-80, h 0..2),
    # Lower front step in row -10 (wz -79..-73, h 0..1).
    for wz in range(-87, -72):
        upper = wz <= -80
        top_h = 2 if upper else 1
        for wx in range(DOOR_X0, DOOR_X1 + 1):
            for h in range(0, top_h + 1):
                edge = wx in (DOOR_X0, DOOR_X1) or wz in (-80, -73)
                if h == top_h:
                    if wz == -80 or wz == -73:
                        c = ST_MAIN
                    elif edge:
                        c = ST_MAIN
                    elif h3(wx, wz, 0, 97) > 0.86:
                        c = ST_SPECK
                    else:
                        c = ST_HI
                else:
                    c = ST_SHADE if h3(wx, wz, h, 98) > 0.22 else ST_SPECK
                g.set(wx, h, wz, c)


# Bold bubbly 8x12 pixel glyphs for "PARTY" across the central gable front.
PARTY_GLYPHS = {
    "P": [
        ".######.",
        "########",
        "###..###",
        "###..###",
        "###..###",
        "########",
        "#######.",
        "###.....",
        "###.....",
        "###.....",
        "###.....",
        "###.....",
    ],
    "A": [
        "..####..",
        ".######.",
        "###..###",
        "###..###",
        "###..###",
        "########",
        "########",
        "###..###",
        "###..###",
        "###..###",
        "###..###",
        "###..###",
    ],
    "R": [
        "#######.",
        "########",
        "###..###",
        "###..###",
        "###..###",
        "########",
        "#######.",
        "###.###.",
        "###..###",
        "###..###",
        "###..###",
        "###..###",
    ],
    "T": [
        "########",
        "########",
        "########",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
    ],
    "Y": [
        "###..###",
        "###..###",
        "###..###",
        "###..###",
        ".######.",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
        "..####..",
    ],
}


def build_party_sign(g):
    """Crisp bubbly white 3D relief 'PARTY' lettering across the front gable."""
    letters = "PARTY"
    # Arch lift per letter to hug the triangular gable without clipping P or Y.
    y_lifts = (0, 3, 5, 3, 0)
    start_x = 230  # 5 * 8 + 4 * 1 = 44 px -> 230..273, centered at 252
    base_h = 45
    face = CTR_Z1  # outer wall face is -81; relief sits at -80 and -79

    for idx, ch in enumerate(letters):
        glyph = PARTY_GLYPHS[ch]
        gx0 = start_x + idx * 9
        gh_top = base_h + y_lifts[idx] + len(glyph) - 1
        for row_i, row in enumerate(glyph):
            h = gh_top - row_i
            for col_i, px in enumerate(row):
                if px != "#":
                    continue
                wx = gx0 + col_i
                # Keep cleanly inside the front gable triangle under the roof eaves.
                if h >= center_roof_top(wx) - 4:
                    continue
                # Cool blue-grey drop shadow/bevel 1 px proud + lower-right offset.
                g.set(wx + 1, h - 1, face + 1, TXT_SHADE)
                g.set(wx, h - 1, face + 1, TXT_SHADE)
                g.set(wx, h, face + 1, TXT_MAIN)
                # Bright white front face 2 px proud.
                top_edge = row_i <= 1 or col_i == 0
                g.set(wx, h, face + 2, TXT_HI if top_edge else TXT_MAIN)


def build_loudspeakers(g):
    """Sculpted 3D double-megaphone loudspeaker unit mounted at the front gable apex."""
    hub_x, hub_z, hub_h = 252.0, -82.0, 94.0

    # 1. Mounting bracket post anchoring the hub cleanly into the gable ridge.
    for wx in range(248, 257):
        for wz in range(-86, -79):
            for h in range(86, 94):
                if math.hypot(wx + 0.5 - hub_x, wz + 0.5 - hub_z) <= 4.2:
                    g.set(wx, h, wz, SPK_SHADE if h < 90 else SPK_MAIN)

    # 2. Central rounded acoustic hub dome at the apex.
    for wx in range(244, 261):
        for wz in range(-90, -74):
            for h in range(87, 104):
                dx = wx + 0.5 - hub_x
                dz = wz + 0.5 - hub_z
                dh = h + 0.5 - hub_h
                r = math.sqrt(dx * dx + dz * dz + dh * dh)
                if r <= 7.2:
                    if abs(dx) < 0.8 and r > 5.8:
                        c = SPK_SHADE  # central housing seam
                    elif dh > 2.5 and dx < 2.0:
                        c = SPK_HI
                    elif dh > -1.0:
                        c = SPK_LIGHT if dz > 0 else SPK_MAIN
                    else:
                        c = SPK_SHADE
                    g.set(wx, h, wz, c)

    # 3. Left and right flared conical megaphone horns angling out, down, and slightly south.
    for side in (-1, 1):
        # Axis from throat near hub to open circular bell mouth.
        p0 = (hub_x + side * 4.5, hub_z + 2.0, hub_h - 2.5)
        p1 = (hub_x + side * 21.5, hub_z + 10.0, hub_h - 16.5)
        ax = p1[0] - p0[0]
        az = p1[1] - p0[1]
        ah = p1[2] - p0[2]
        axis_len = math.sqrt(ax * ax + az * az + ah * ah)
        ux, uz, uh = ax / axis_len, az / axis_len, ah / axis_len

        x_lo = int(min(p0[0], p1[0]) - 10)
        x_hi = int(max(p0[0], p1[0]) + 10)
        z_lo = int(min(p0[1], p1[1]) - 10)
        z_hi = int(max(p0[1], p1[1]) + 10)
        h_lo = int(min(p0[2], p1[2]) - 10)
        h_hi = int(max(p0[2], p1[2]) + 10)

        for wx in range(x_lo, x_hi + 1):
            for wz in range(z_lo, z_hi + 1):
                for h in range(h_lo, h_hi + 1):
                    vx = wx + 0.5 - p0[0]
                    vz = wz + 0.5 - p0[1]
                    vh = h + 0.5 - p0[2]
                    t = vx * ux + vz * uz + vh * uh
                    if t < -1.0 or t > axis_len + 1.2:
                        continue
                    s = clamp(t / axis_len, 0.0, 1.0)
                    # Perpendicular radial distance from horn axis.
                    px = vx - t * ux
                    pz = vz - t * uz
                    ph = vh - t * uh
                    rad = math.sqrt(px * px + pz * pz + ph * ph)

                    # Trumpet flare profile: narrow throat -> wide circular bell.
                    outer_r = 2.6 + 6.4 * (s ** 1.35)
                    inner_r = max(0.0, outer_r - (1.8 if s < 0.88 else 1.5))

                    # Outer flared horn shell and bright rolled silver rim.
                    if rad <= outer_r:
                        if s >= 0.90 and rad >= inner_r - 0.3:
                            # Rolled rim lip around the bell opening.
                            c = SPK_HI if ph > -1.0 else SPK_LIGHT
                            g.set(wx, h, wz, c)
                        elif s > 0.22 and rad < inner_r:
                            # Hollow horn interior with central acoustic driver cone.
                            driver_r = 2.4 * (1.0 - max(0.0, (s - 0.30) / 0.58))
                            if s <= 0.85 and rad <= driver_r:
                                g.set(wx, h, wz, SPK_LIGHT if ph > 0 else SPK_MAIN)
                            elif s <= 0.32:
                                g.set(wx, h, wz, SPK_DARK)
                            else:
                                g.set(wx, h, wz, 0)  # open bell cavity
                        else:
                            # Exterior horn shell shading.
                            if ph > outer_r * 0.35:
                                c = SPK_HI if s > 0.55 else SPK_LIGHT
                            elif ph > -outer_r * 0.25:
                                c = SPK_MAIN
                            else:
                                c = SPK_SHADE
                            g.set(wx, h, wz, c)


def assemble_house():
    g = HouseGrid()
    build_wing_block(g, LW_X0, LW_X1, is_left=True)
    build_wing_block(g, RW_X0, RW_X1, is_left=False)
    build_center_block(g)

    # Dark brown corner posts framing the wings and protruding center bay.
    for x0, z0, top in (
        (LW_X0, WING_Z1 - 3, 41), (LW_X0, WING_Z0, 41),
        (LW_X1 - 3, WING_Z1 - 3, 41), (LW_X1 - 3, WING_Z0, 41),
        (CB_X0, CTR_Z1 - 3, 40), (CB_X0, CTR_Z0, 40),
        (CB_X1 - 3, CTR_Z1 - 3, 40), (CB_X1 - 3, CTR_Z0, 40),
        (RW_X0, WING_Z1 - 3, 41), (RW_X0, WING_Z0, 41),
        (RW_X1 - 3, WING_Z1 - 3, 41), (RW_X1 - 3, WING_Z0, 41),
    ):
        build_corner_post(g, x0, z0, top, x0 + z0)

    build_wing_roofs(g)
    build_center_roof(g)

    # Front facade windows (exact 2D pixel placements).
    build_window_south(g, 164, 195, 8, 39, WING_Z1)
    build_window_south(g, 256, 287, 8, 39, CTR_Z1)
    build_window_south(g, 304, 335, 8, 39, WING_Z1)
    # Side and rear windows for full 360-degree architectural finish.
    build_window_side(g, LW_X0, -1, -128, -105, 10, 34)
    build_window_side(g, RW_X1, 1, -128, -105, 10, 34)
    build_window_north(g, 168, 191, 10, 34, WING_Z0)
    build_window_north(g, 308, 331, 10, 34, WING_Z0)

    build_doorway_and_stoop(g)
    build_party_sign(g)
    build_loudspeakers(g)
    return g


def build_party_house():
    g = assemble_house()
    seat = entrances.indexed(g.data, SX, SY, HOUSE_PALETTE)
    entrances.ajar(seat, DOOR_X0 - WX0, WZ_S - CTR_Z1 + 2, 24, 33, 22, entrances.CARPET, leaf=entrances.LIME)
    return hollow_interior(SX, SY, SZ, g.data)


# The door is shut there, and part of the map's own picture: no sprite stands in the frame.
WEST_SX = 240 - WX0
DOOR_PALETTE = [(139, 180, 41), (123, 148, 0), (98, 131, 0)]
DOOR_MAIN, DOOR_SHADE, DOOR_EDGE = (len(HOUSE_PALETTE) + k for k in (1, 2, 3))


def build_shut_door(g):
    front = -86
    for wx in range(DOOR_X0, DOOR_X1 + 1):
        across = wx - DOOR_X0
        c = DOOR_EDGE if across == 0 else DOOR_SHADE if across % 4 == 0 else DOOR_MAIN
        for h in range(1, DOOR_H + 1):
            for wz in range(DOOR_BACK, front):
                g.set(wx, h, wz, INT_WALL)
            g.set(wx, h, front, c)
    for wx in (DOOR_X0 + 3, DOOR_X0 + 4):
        for h in (15, 16):
            g.set(wx, h, front + 1, SPK_LIGHT)


def build_party_house_west():
    g = assemble_house()
    build_shut_door(g)
    # Where the map cuts it off it has a wall like its others.
    for wz in range(CTR_Z0 + 1, CTR_Z1):
        for h in range(SZ):
            if g.get(WX0 + WEST_SX - 1, h, wz) in (P_SHADE, INT_DARK, INT_WALL):
                g.set(WX0 + WEST_SX - 1, h, wz, stripe_colour(wz - CTR_Z0, h, 77))
    cut = bytearray(WEST_SX * SY * SZ)
    for row in range(SY * SZ):
        cut[row * WEST_SX:(row + 1) * WEST_SX] = g.data[row * SX:row * SX + WEST_SX]
    return hollow_interior(WEST_SX, SY, SZ, cut)


# ---------------------------------------------------------------------------
# Yard Prop 1: Plastic Lawn Flamingo (assets/models/props/lawn_flamingo.vox)
# ---------------------------------------------------------------------------
FLAM_SX, FLAM_SY, FLAM_SZ = 28, 16, 46
FLAM_PALETTE = [
    (204, 0, 132),    # 1: deep hot pink shade
    (255, 0, 164),    # 2: vibrant hot pink outline/base
    (255, 90, 197),   # 3: glossy bubblegum pink
    (255, 148, 218),  # 4: light pink highlight
    (255, 200, 236),  # 5: pale pink specular halo
    (255, 255, 255),  # 6: glossy white specular glint
    (20, 20, 24),     # 7: black wire legs & bead eyes
    (64, 68, 76),     # 8: metallic wire highlight
]


def _paint_ellipsoid(data, sx, sy, sz, cx, cy, cz, rx, ry, rz, color_fn):
    for z in range(max(0, int(cz - rz - 1)), min(sz, int(cz + rz + 2))):
        for y in range(max(0, int(cy - ry - 1)), min(sy, int(cy + ry + 2))):
            for x in range(max(0, int(cx - rx - 1)), min(sx, int(cx + rx + 2))):
                nx = (x + 0.5 - cx) / rx
                ny = (y + 0.5 - cy) / ry
                nz = (z + 0.5 - cz) / rz
                d = nx * nx + ny * ny + nz * nz
                if d <= 1.0:
                    c = color_fn(x, y, z, nx, ny, nz, d)
                    if c:
                        set_vox(data, sx, sy, sz, x, y, z, c)


def _paint_tube(data, sx, sy, sz, points, radii, color_fn):
    """Sweep spheres along a polyline of (x, y, z) points with per-point radii."""
    for i in range(len(points) - 1):
        p0, p1 = points[i], points[i + 1]
        r0, r1 = radii[i], radii[i + 1]
        steps = max(4, int(math.dist(p0, p1) * 3))
        for s in range(steps + 1):
            t = s / steps
            cx = p0[0] + (p1[0] - p0[0]) * t
            cy = p0[1] + (p1[1] - p0[1]) * t
            cz = p0[2] + (p1[2] - p0[2]) * t
            r = r0 + (r1 - r0) * t
            _paint_ellipsoid(data, sx, sy, sz, cx, cy, cz, r, r, r, color_fn)


def build_lawn_flamingo():
    sx, sy, sz = FLAM_SX, FLAM_SY, FLAM_SZ
    data = bytearray(sx * sy * sz)

    def pink_shade(x, y, z, nx, ny, nz, _d):
        # Glossy plastic shading with bright front-upper highlight.
        if nz > 0.35 and ny < 0.1:
            return 4
        if nz < -0.45 or ny > 0.55:
            return 1
        return 3 if ny < 0.2 else 2

    # 1. Two thin black wire legs (no flat grass tuft at bottom!).
    # Straight standing back/right leg (sleek 2x2 wire rod).
    for z in range(0, 19):
        for wx in (15, 16):
            for wy in (7, 8):
                set_vox(data, sx, sy, sz, wx, wy, z, 8 if (wx == 15 and wy == 7 and z % 4 == 0) else 7)

    # Bent front/left leg: rises to knee then angles up-back to hip.
    _paint_tube(data, sx, sy, sz,
                [(11.0, 7.5, 0.5), (11.2, 7.5, 9.5), (14.5, 7.5, 16.5)],
                [0.95, 0.95, 1.05],
                lambda *_a: 7)

    # 2. Plump glossy teardrop plastic body with tapered tail to the right (+x).
    def body_shade(x, y, z, nx, ny, nz, _d):
        # Iconic bright glossy specular highlight on the lower-front belly/flank.
        spec = math.hypot((x - 14.5) * 0.9, (z - 22.5) * 0.9)
        if ny < -0.15 and spec < 2.2:
            return 6
        if ny < 0.0 and spec < 3.8:
            return 5
        if nz > 0.45 and ny < 0.2:
            return 4
        if nz < -0.45:
            return 1
        return 3 if (ny < 0.25 and nz > -0.2) else 2

    _paint_ellipsoid(data, sx, sy, sz, 15.5, 7.8, 22.5, 6.8, 4.4, 5.2, body_shade)
    # Tapered tail cone pointing east (+x) and slightly down.
    _paint_tube(data, sx, sy, sz,
                [(18.0, 7.8, 22.5), (22.5, 7.8, 20.8), (26.2, 7.8, 19.8)],
                [4.2, 2.5, 1.0],
                pink_shade)
    # Subtle sculpted folded wing ridge on both flanks.
    for wy_side in (4.5, 11.1):
        _paint_ellipsoid(data, sx, sy, sz, 17.0, wy_side, 23.0, 4.6, 1.3, 2.6,
                         lambda x, y, z, nx, ny, nz, _d: 4 if nz > 0.35 else (2 if nz < -0.35 else 3))

    # 3. Graceful S-curved neck rising from chest up and arching forward-left (-x).
    _paint_tube(data, sx, sy, sz,
                [(12.5, 7.5, 25.5), (12.8, 7.5, 31.5), (12.2, 7.5, 37.5),
                 (10.0, 7.5, 41.2), (7.6, 7.5, 41.5)],
                [2.3, 1.9, 1.85, 2.1, 2.4],
                pink_shade)

    # 4. Rounded head and downward-curved flamingo beak facing left/front-left.
    _paint_ellipsoid(
        data, sx, sy, sz, 7.5, 7.5, 41.2, 3.2, 3.0, 3.0,
        lambda x, y, z, nx, ny, nz, _d: (
            5 if (nz > 0.45 and ny < 0.1) else pink_shade(x, y, z, nx, ny, nz, _d)
        ),
    )
    # Downward-hooked pink beak.
    _paint_tube(data, sx, sy, sz,
                [(5.2, 7.5, 40.0), (4.0, 7.5, 37.5), (5.0, 7.5, 34.5), (5.8, 7.5, 33.2)],
                [2.1, 1.8, 1.4, 0.95],
                lambda x, y, z, nx, ny, nz, _d: 5 if (z > 36 and ny < -0.1) else (1 if z < 35 else 3))

    # 5. Two flush glossy black bead eyes on the front-left / sides of the head.
    for ex, ey in ((5, 5), (6, 5), (8, 5), (9, 5)):
        set_vox(data, sx, sy, sz, ex, ey, 41, 7)
        set_vox(data, sx, sy, sz, ex, ey, 40, 7)
    # Matching eye beads on the north flank for 360-degree viewing.
    for ex, ey in ((5, 10), (6, 10), (8, 10), (9, 10)):
        set_vox(data, sx, sy, sz, ex, ey, 41, 7)
        set_vox(data, sx, sy, sz, ex, ey, 40, 7)

    return hollow_interior(sx, sy, sz, data)


# ---------------------------------------------------------------------------
# Yard Prop 2: Garden Gnome (assets/models/props/garden_gnome.vox)
# ---------------------------------------------------------------------------
GNOME_SX, GNOME_SY, GNOME_SZ = 26, 20, 48
GNOME_PALETTE = [
    (168, 8, 18),     # 1:  hat deep crimson shade
    (216, 16, 36),    # 2:  hat rich red
    (255, 16, 16),    # 3:  hat bright red
    (255, 92, 92),    # 4:  hat glossy highlight
    (148, 98, 41),    # 5:  skin/hair shade
    (197, 148, 82),   # 6:  skin/hair main
    (246, 197, 115),  # 7:  skin/hair highlight
    (0, 32, 139),     # 8:  tunic dark navy shade
    (0, 36, 236),     # 9:  tunic royal blue
    (44, 112, 255),   # 10: tunic/eye bright blue
    (176, 178, 184),  # 11: beard shadow
    (226, 228, 232),  # 12: beard main white
    (255, 255, 255),  # 13: beard/eye bright white
    (20, 20, 24),     # 14: boot black / nose-mouth
    (88, 90, 96),     # 15: boot dark grey
    (198, 200, 206),  # 16: boot specular shine
]


def build_garden_gnome():
    sx, sy, sz = GNOME_SX, GNOME_SY, GNOME_SZ
    data = bytearray(sx * sy * sz)

    # 1. Two glossy black boots standing firmly on flat ground (z = 0..6).
    for bx in (7.5, 18.5):
        def boot_col(x, y, z, nx, ny, nz, _d, _bx=bx):
            if ny < -0.25 and nz > 0.15 and abs(x - _bx) < 1.8:
                return 16
            if nz > 0.35 and ny < 0.1:
                return 15
            return 14

        _paint_ellipsoid(data, sx, sy, sz, bx, 8.8, 3.2, 3.6, 5.2, 3.3, boot_col)
        # Flat soles at z = 0.
        for x in range(int(bx - 3), int(bx + 4)):
            for y in range(4, 14):
                if ((x - bx) / 3.4) ** 2 + ((y - 9.0) / 4.8) ** 2 <= 1.0:
                    set_vox(data, sx, sy, sz, x, y, 0, 14)

    # 2. Bright red hem/belt trim peeking above the boots (z = 5..8).
    _paint_ellipsoid(data, sx, sy, sz, 13.0, 10.2, 7.2, 6.8, 5.4, 2.8,
                     lambda x, y, z, nx, ny, nz, _d: 3 if ny < 0.0 else (2 if ny < 0.45 else 1))

    # 3. Plump royal-blue tunic coat (z = 8..22).
    _paint_ellipsoid(
        data, sx, sy, sz, 13.0, 10.2, 14.8, 8.2, 6.4, 7.4,
        lambda x, y, z, nx, ny, nz, _d: (
            10 if (ny < -0.35 and nz > 0.1) else (8 if (ny > 0.45 or nz < -0.55) else 9)
        ),
    )
    # Tunic sleeves angled down to both sides.
    for side in (-1, 1):
        _paint_tube(data, sx, sy, sz,
                    [(13.0 + side * 6.0, 10.0, 18.0), (13.0 + side * 9.5, 9.2, 13.5)],
                    [2.8, 2.4],
                    lambda x, y, z, nx, ny, nz, _d: 9 if ny < 0.2 else 8)
        # Golden-tan rounded hands resting at the hips.
        _paint_ellipsoid(data, sx, sy, sz, 13.0 + side * 9.8, 8.5, 11.2, 2.5, 2.4, 2.6,
                         lambda x, y, z, nx, ny, nz, _d: 7 if (ny < -0.1 and nz > 0.1) else (5 if nz < -0.35 else 6))

    # 4. Rounded head (z = 19..29) with golden-tan hair/sideburns and warm face.
    _paint_ellipsoid(
        data, sx, sy, sz, 13.0, 10.0, 23.8, 6.8, 5.8, 5.4,
        lambda x, y, z, nx, ny, nz, _d: (
            7 if (ny < -0.3 and abs(nx) < 0.5) else (5 if (ny > 0.4 or abs(nx) > 0.72) else 6)
        ),
    )
    # Golden-tan hair/brow tufts on the left and right temples.
    for side in (-1, 1):
        _paint_ellipsoid(data, sx, sy, sz, 13.0 + side * 6.4, 9.2, 24.5, 2.1, 2.6, 2.4,
                         lambda x, y, z, nx, ny, nz, _d: 7 if nz > 0.2 else 5)

    # 5. Puffy sculpted 3D white beard cascading down the front of the tunic.
    def beard_col(x, y, z, nx, ny, nz, _d):
        if ny < -0.35 and nz > 0.0:
            return 13
        if nz < -0.55 or abs(nx) > 0.78:
            return 11
        return 12

    _paint_ellipsoid(data, sx, sy, sz, 13.0, 5.5, 18.2, 6.2, 3.8, 5.4, beard_col)
    _paint_ellipsoid(data, sx, sy, sz, 13.0, 4.8, 15.2, 4.4, 3.0, 3.6, beard_col)

    # Bright blue eyes with white sclera cleanly on the front face (y = 3..4, z = 23..25).
    for ex_center in (10, 15):
        for dz in (0, 1, 2):
            set_vox(data, sx, sy, sz, ex_center, 4, 23 + dz, 10)
            set_vox(data, sx, sy, sz, ex_center + 1, 4, 23 + dz, 10)
        # White outer corner highlight beside each blue eye.
        outer_x = ex_center - 1 if ex_center == 10 else ex_center + 2
        set_vox(data, sx, sy, sz, outer_x, 4, 24, 13)
        set_vox(data, sx, sy, sz, outer_x, 4, 25, 13)

    # Little nose / mustache accents in the beard center (matching the 2D sprite).
    for nx_pos, nz_pos in ((10, 20), (11, 20), (14, 20), (15, 20),
                           (12, 19), (13, 19), (12, 18), (13, 18)):
        set_vox(data, sx, sy, sz, nx_pos, 2, nz_pos, 14)
        set_vox(data, sx, sy, sz, nx_pos, 3, nz_pos, 14)

    # 6. Tall pointed conical bright-red gnome hat (z = 26..47), slightly tilted back-right.
    for z in range(26, 48):
        t = (z - 26) / 21.0
        # Slight playful bend toward the tip (+x, +y).
        cx = 13.0 + 2.2 * (t ** 1.6)
        cy = 10.2 + 1.8 * (t ** 1.5)
        rx = max(0.7, 7.6 * (1.0 - t * 0.92))
        ry = max(0.7, 6.8 * (1.0 - t * 0.92))
        for y in range(max(0, int(cy - ry - 1)), min(sy, int(cy + ry + 2))):
            for x in range(max(0, int(cx - rx - 1)), min(sx, int(cx + rx + 2))):
                nx = (x + 0.5 - cx) / rx
                ny = (y + 0.5 - cy) / ry
                if nx * nx + ny * ny <= 1.0:
                    # Bright specular highlight stripe on the front-left of the cone.
                    if ny < -0.35 and -0.45 < nx < 0.25 and 0.15 < t < 0.65:
                        c = 4
                    elif ny < 0.1 and nx < 0.35:
                        c = 3
                    elif ny > 0.45 or nx > 0.55:
                        c = 1
                    else:
                        c = 2
                    set_vox(data, sx, sy, sz, x, y, z, c)

    return hollow_interior(sx, sy, sz, data)


# ---------------------------------------------------------------------------
# Yard Prop 3: Stone Birdbath (assets/models/props/stone_birdbath.vox)
# ---------------------------------------------------------------------------
BATH_SX, BATH_SY, BATH_SZ = 38, 38, 48
BATH_PALETTE = [
    (90, 92, 96),     # 1:  stone deep shadow
    (122, 124, 128),  # 2:  stone dark
    (154, 156, 160),  # 3:  stone mid
    (196, 198, 202),  # 4:  stone light
    (234, 236, 240),  # 5:  stone bright
    (252, 252, 255),  # 6:  stone specular glint
    (0, 74, 212),     # 7:  water deep royal blue
    (0, 108, 255),    # 8:  water bright royal blue
    (74, 160, 255),   # 9:  water light ripple
    (160, 212, 255),  # 10: water sparkle highlight
]


def _birdbath_profile(z):
    """Return outer radius of the turned stone birdbath at voxel height z (0..46)."""
    if z <= 2:
        return 11.4 - z * 0.35
    if z <= 7:
        t = (z - 2) / 5.0
        return 10.7 - 4.6 * math.sin(t * math.pi * 0.5)
    if z <= 9:
        return 6.4 if z == 8 else 5.6  # turned collar molding
    if z <= 27:
        # Classical tapered column with subtle waist.
        t = (z - 9) / 18.0
        return 4.6 - 0.3 * math.sin(t * math.pi)
    if z <= 29:
        return 5.8 if z == 28 else 6.6  # necking ring under bowl
    if z <= 39:
        # Flared chalice underside supporting the basin.
        t = (z - 29) / 10.0
        return 6.6 + 11.4 * (t ** 1.15)
    if z <= 44:
        return 18.4  # wide circular stone basin rim
    if z == 45:
        return 18.0  # beveled upper lip
    return 17.2      # rounded top crest


def build_stone_birdbath():
    sx, sy, sz = BATH_SX, BATH_SY, BATH_SZ
    data = bytearray(sx * sy * sz)
    cx, cy = sx * 0.5, sy * 0.5

    for z in range(0, 47):
        r_out = _birdbath_profile(z)
        # Inner basin cavity starts above z = 37, widening toward the lip.
        if z >= 38:
            t_in = (z - 38) / 8.0
            r_in = 10.0 + 4.4 * (t_in ** 0.7)
        else:
            r_in = -1.0

        for y in range(sy):
            for x in range(sx):
                dx = x + 0.5 - cx
                dy = y + 0.5 - cy
                r = math.hypot(dx, dy)
                if r > r_out:
                    continue

                # Water surface and basin interior.
                if r_in > 0 and r <= r_in:
                    if z <= 42:
                        # Royal blue water filling the basin with gentle circular ripples.
                        if z == 42:
                            ripple = math.sin(r * 0.85 - dx * 0.18 + dy * 0.15)
                            if ripple > 0.72 and dx < 3.0 and dy < 2.0:
                                c = 10
                            elif ripple > 0.30:
                                c = 9
                            elif r > r_in - 2.0:
                                c = 7
                            else:
                                c = 8
                        else:
                            c = 7
                        set_vox(data, sx, sy, sz, x, y, z, c)
                    continue

                # Stone shading: light from top-front-left (-x, -y, +z).
                ang_l = (-dx * 0.55 - dy * 0.70) / max(r, 1.0)
                if z >= 45:
                    # Bright beveled top lip of the stone basin.
                    c = 6 if ang_l > 0.25 else (5 if ang_l > -0.35 else 4)
                elif 30 <= z <= 37:
                    # Deeply shaded chalice underside under the overhanging rim.
                    c = 3 if ang_l > 0.35 else (2 if ang_l > -0.25 else 1)
                else:
                    # Smooth turned pedestal & base with crisp vertical specular band.
                    if ang_l > 0.62 and z not in (8, 28):
                        c = 6 if (z in range(3, 8) or z in range(13, 21)) else 5
                    elif ang_l > 0.15:
                        c = 4
                    elif ang_l > -0.35:
                        c = 3
                    else:
                        c = 2
                    if z in (0, 8, 28, 29, 39):
                        c = max(1, c - 1)
                    if h3(x, y, z, 107) > 0.92 and c > 1:
                        c -= 1
                set_vox(data, sx, sy, sz, x, y, z, c)

    return hollow_interior(sx, sy, sz, data)


def main():
    outputs = [
        (os.path.join("assets", "models", "buildings", "party_house.vox"),
         SX, SY, SZ, build_party_house(), HOUSE_PALETTE + entrances.COLORS),
        (os.path.join("assets", "models", "buildings", "party_house_west.vox"),
         WEST_SX, SY, SZ, build_party_house_west(), HOUSE_PALETTE + DOOR_PALETTE),
        (os.path.join("assets", "models", "props", "lawn_flamingo.vox"),
         FLAM_SX, FLAM_SY, FLAM_SZ, build_lawn_flamingo(), FLAM_PALETTE),
        (os.path.join("assets", "models", "props", "garden_gnome.vox"),
         GNOME_SX, GNOME_SY, GNOME_SZ, build_garden_gnome(), GNOME_PALETTE),
        (os.path.join("assets", "models", "props", "stone_birdbath.vox"),
         BATH_SX, BATH_SY, BATH_SZ, build_stone_birdbath(), BATH_PALETTE),
    ]
    for path, sx, sy, sz, data, pal in outputs:
        n = write_vox(path, sx, sy, sz, data, pal)
        print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels)")


if __name__ == "__main__":
    main()
