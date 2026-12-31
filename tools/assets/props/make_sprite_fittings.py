#!/usr/bin/env python3
"""Sculpt the signs, fences, pods and switches the game places as sprites, bound in
world/sprite_fittings.ini. +Y points north, z = 0 is the ground.
"""

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import RgbGrid, h3, write_vox  # noqa: E402

OUT = Path(__file__).resolve().parents[3] / "assets/models/props/fittings"


def draw_pattern(g, rows, x0, y, z_top, cmap):
    """Paint a 2D character bitmap onto face y (top row at z=z_top)."""
    for rz, row in enumerate(rows):
        for rx, ch in enumerate(row):
            c = cmap.get(ch)
            if c is not None:
                g.set(x0 + rx, y, z_top - rz, c)


def hazard_barrier():
    """64x8x23 street hazard barrier (3ef36e00): striped navy/gold board + twin globe bollards."""
    navy = (32, 32, 65)
    gold = (230, 164, 65)
    gold_hi = (255, 213, 65)
    gold_mid = (230, 189, 65)
    gold_sh = (180, 98, 57)
    steel_hi = (197, 197, 197)
    steel_mid = (148, 148, 148)
    steel_dk = (115, 115, 115)
    steel_deep = (90, 90, 90)
    amber = (255, 115, 0)
    amber_dk = (213, 98, 0)
    amber_star = (222, 172, 98)
    amber_core = (255, 189, 172)

    g = RgbGrid(64, 8, 23, glow=(amber, amber_star, amber_core))

    # Striped warning board spanning x=8..55, y=2..5 (depth 4), z=0..15 (height 16)
    for z in range(0, 16):
        for y in range(2, 6):
            for x in range(8, 56):
                # Diagonal stripes slanting '/' matching sprite 8-px period (4 gold, 4 navy)
                lx = x - 8
                phase = (lx - z // 3 + 24) % 8
                is_navy = phase >= 4
                if z == 15:
                    # Crisp top bevel: bright gold and navy, with continuous warm top edge
                    c = navy if (is_navy and y >= 4) else (steel_mid if is_navy else gold_hi)
                elif z == 14:
                    c = steel_dk if is_navy else gold_hi
                elif z == 13 and y in (2, 5):
                    c = steel_mid if is_navy else gold_mid
                elif z == 0:
                    c = navy if is_navy else gold_sh
                elif x == 8:
                    c = steel_deep if z == 0 else gold_hi
                elif x == 55 and z <= 11:
                    c = gold_sh
                else:
                    c = navy if is_navy else gold
                g.set(x, y, z, c)

    # Twin perforated steel bollard posts (x=0..7 and x=56..63) with round orange globe lamps
    for x0 in (0, 56):
        cx, cy = x0 + 3.5, 3.5
        # Flared octagonal lower post (z=0..10) with checkerboard perforated grille front & back
        for z in range(0, 11):
            for y in range(0, 8):
                for x in range(x0, x0 + 8):
                    if (x in (x0, x0 + 7)) and (y in (0, 7)):
                        continue
                    if z == 0 and (x in (x0, x0 + 7) or y in (0, 7)):
                        c = steel_mid
                    elif y in (0, 7) and 1 <= z <= 9 and x0 + 2 <= x <= x0 + 5:
                        c = steel_hi if (x + z) % 2 == 0 else steel_dk
                    elif x <= x0 + 2:
                        c = steel_hi if y <= 3 else steel_mid
                    elif x >= x0 + 5:
                        c = steel_dk
                    else:
                        c = steel_mid
                    g.set(x, y, z, c)

        # Cylindrical upper bollard collar/neck (z=11..15)
        for z in range(11, 16):
            r_lim = 2.8 if z == 15 else 3.2
            for y in range(1, 7):
                for x in range(x0 + 1, x0 + 7):
                    if math.hypot(x - cx, y - cy) <= r_lim:
                        c = steel_hi if x < cx - 0.5 else (steel_dk if x > cx + 1.0 else steel_mid)
                        g.set(x, y, z, c)

        # Plump round glowing amber warning globe (z=16..22, dia ~7.5) with slim silver rim band
        for z in range(16, 23):
            dz = z - 19.0
            for y in range(0, 8):
                for x in range(x0, x0 + 8):
                    dx, dy = x - cx, y - cy
                    r = math.sqrt(dx * dx + dy * dy + (dz * 1.02) ** 2)
                    if r > 3.85:
                        continue
                    # Slim outer metallic bezel ring around the globe equator & crown (matching sprite)
                    if z == 22 and abs(dx) <= 1.6 and abs(dy) <= 1.6 and dy >= -0.5:
                        c = steel_hi if x <= cx else steel_mid
                    elif abs(dy) <= 0.6 and abs(dx) >= 3.1 and 17 <= z <= 21:
                        c = steel_hi if dx < 0 else steel_dk
                    elif z == 16:
                        c = amber_dk
                    else:
                        # Vivid faceted glowing orange beacon with bright cross-star front & back
                        if abs(dy) >= 2.0 and abs(dx) < 0.8 and abs(dz) < 0.8:
                            c = amber_core
                        elif abs(dy) >= 1.7 and abs(abs(dx) - 1.5) < 0.75 and abs(abs(dz) - 1.1) < 0.75:
                            c = amber_star
                        elif dz < -1.3 or dx > 1.7:
                            c = amber_dk
                        else:
                            c = amber
                    g.set(x, y, z, c)
    return g


def iron_fence_panel():
    """Build a 32x6x25 wrought-iron fence panel (95e863e8) with mirrored split end posts."""
    iron_blk = (14, 14, 18)
    iron_dk = (48, 48, 52)
    iron_mid = (65, 65, 65)
    iron_hi = (115, 115, 115)
    iron_cap = (148, 148, 148)

    g = RgbGrid(32, 6, 25)

    # Split cast-iron posts at west (x=0..2) and east (x=29..31), exact mirror across panel seam
    for side in (0, 1):
        def sx(d):
            return d if side == 0 else 31 - d

        # Base plinth (z=0..2): 6x6 combined (d=0..2, y=0..5), chamfered corners
        for z in range(0, 3):
            for d in range(0, 3):
                for y in range(0, 6):
                    if d == 2 and y in (0, 5):
                        continue
                    if z == 0 and d == 2 and y in (1, 4):
                        continue
                    c = iron_hi if (z == 2 and y <= 2) else (iron_mid if d <= 1 else iron_blk)
                    g.set(sx(d), y, z, c)

        # Post shaft (z=3..19): 4x4 combined (d=0..1, y=1..4)
        for z in range(3, 20):
            for d in range(0, 2):
                for y in range(1, 5):
                    if d == 0:
                        c = iron_hi if y <= 2 else iron_mid
                    else:
                        c = iron_dk if y == 1 else iron_blk
                    g.set(sx(d), y, z, c)

        # Top capital collar (z=19..21): flares to 6x6 combined (d=0..2, y=0..5)
        for z in range(19, 22):
            for d in range(0, 3):
                for y in range(0, 6):
                    if d == 2 and y in (0, 5):
                        continue
                    if z == 21 and (d == 2 or y in (0, 5)):
                        c = iron_mid if y <= 2 else iron_blk
                    elif z == 20:
                        c = iron_blk
                    else:
                        c = iron_hi if d == 0 and y <= 2 else iron_mid
                    g.set(sx(d), y, z, c)

        # Pyramid finial (z=22..24) tapering symmetrically to seam x=0 / x=31
        for d in range(0, 2):
            for y in range(1, 5):
                g.set(sx(d), y, 22, iron_cap if d == 0 and y <= 2 else iron_hi)
        for d in range(0, 2):
            for y in range(2, 4):
                g.set(sx(d), y, 23, iron_hi if d == 0 else iron_mid)
        for y in range(2, 4):
            g.set(sx(0), y, 24, iron_cap)

    # Three sleek horizontal wrought-iron rails spanning x=2..29, flush in y=2..3
    # (2 voxels thick so they never shadow/occlude the scrollwork beneath them)
    for z0 in (3, 11, 19):
        g.box(2, 29, 2, 3, z0, z0, iron_blk)
        g.box(2, 29, 2, 3, z0 + 1, z0 + 1, iron_hi)

    # Two tiers of interlocking geometric wrought-iron fretwork (z=5..10 and z=13..18), y=2..3
    fret_rows = [
        ".X.X.....X........X.....X.X.",
        "XX.XXXX..XXXX..XXXX..XXXX.XX",
        "......X.....X..X.....X......",
        "......X.....X..X.....X......",
        "XX.XXXX..XXXX..XXXX..XXXX.XX",
        ".X.X.....X........X.....X.X.",
    ]
    for z_top in (10, 18):
        for y in (2, 3):
            draw_pattern(g, fret_rows, 2, y, z_top, {"X": iron_blk})

    return g


def wooden_gate():
    """48x5x32 double-leaf arched wooden picket gate (a2d843bb), matching picket.vox style."""
    wood = (180, 98, 57)
    cut = (230, 156, 131)
    shade = (148, 98, 41)
    dark = (123, 98, 65)
    latch_hi = (148, 148, 148)
    latch_dk = (115, 115, 115)

    g = RgbGrid(48, 5, 32)

    # Two rear horizontal cross-rails per gate leaf (y=3..4, matching picket.vox rail depth)
    for x0, x1 in ((2, 20), (26, 44)):
        g.box(x0, x1, 3, 4, 13, 14, wood)
        g.box(x0, x1, 3, 4, 15, 15, cut)
    for x0, x1 in ((0, 20), (26, 47)):
        g.box(x0, x1, 3, 4, 6, 7, wood)
        g.box(x0, x1, 3, 4, 8, 8, cut)

    # Shadow band on rails right beside each picket
    for px in (5, 13, 29, 37):
        for rz in (6, 13):
            g.box(px, px, 3, 4, rz, rz + 1, shade)
            g.box(px, px, 3, 4, rz + 2, rz + 2, dark)
    g.box(45, 45, 3, 4, 6, 7, shade)
    g.box(45, 45, 3, 4, 8, 8, dark)

    # Six vertical wooden pickets (each 3 px wide, 2 voxels thick at y=1..2, spaced 8 px apart)
    pickets = [
        (2, 24),   # outer left
        (10, 32),  # mid left
        (18, 32),  # inner left
        (26, 32),  # inner right
        (34, 32),  # mid right
        (42, 24),  # outer right
    ]
    for px, h in pickets:
        g.box(px, px + 2, 1, 2, 1, h - 3, wood)
        g.box(px, px + 2, 1, 2, 0, 0, shade)
        # Beveled pointed picket tip (top 2 rows)
        g.box(px, px + 2, 1, 2, h - 2, h - 2, cut)
        g.set(px + 1, 1, h - 2, wood)
        g.set(px + 1, 2, h - 2, wood)
        g.box(px + 1, px + 1, 1, 2, h - 1, h - 1, cut)
        # Subtle west-edge grain bevel echoing picket.vox
        for z in range(2, h - 3, 5):
            g.set(px + 2, 1, z, shade)

    # Metal slide-bolt latch bar across the center gap (x=19..27, z=11..12, proud at y=0..1)
    g.box(19, 27, 0, 1, 11, 11, latch_dk)
    g.box(19, 27, 0, 1, 12, 12, latch_hi)
    g.box(19, 20, 1, 2, 11, 12, latch_dk)
    g.box(26, 27, 1, 2, 11, 12, latch_dk)
    # Hanging U-shaped padlock shackle/ring beneath latch bar
    g.box(22, 22, 0, 1, 10, 10, latch_hi)
    g.box(24, 24, 0, 1, 10, 10, latch_dk)
    g.box(22, 24, 0, 1, 9, 9, latch_hi)
    g.set(24, 0, 9, latch_dk)
    return g


def splintered_planks():
    """32x8x28 splintered wooden barricade planks (4c7637c6), rougher twin of fixtures/planks."""
    wood = (180, 98, 57)
    bark = (131, 82, 24)
    mid = (148, 98, 41)
    light = (205, 131, 98)
    pale = (230, 156, 131)
    tan = (197, 148, 82)
    warm = (164, 106, 49)
    dark = (123, 98, 65)
    iron = (65, 65, 65)

    g = RgbGrid(32, 8, 28)

    def stake_grain(x, y, z):
        # Fibrous vertical wood grain stretched along z
        r = h3(x, y, z // 4, 7)
        if r < 0.22:
            return bark
        if r < 0.38:
            return warm
        if r < 0.50:
            return mid
        return wood

    # Six uneven weathered vertical stakes in back (y=5..7)
    stakes = [
        (0, 4, 0, 26),   # left leaning stake
        (7, 8, 0, 26),   # inner-left
        (13, 12, 1, 26), # center-left
        (17, 18, 0, 26), # center-right
        (23, 22, 1, 27), # tall inner-right
        (28, 25, 1, 26), # right leaning stake
    ]
    for x_top, x_bot, z_bot, z_top in stakes:
        w = 4 if x_top == 28 else 3
        for z in range(z_bot, z_top + 1):
            t = (z - z_bot) / max(1, z_top - z_bot)
            xc = int(round(x_bot + (x_top - x_bot) * t))
            for x in range(xc, min(32, xc + w)):
                for y in range(5, 8):
                    if z == z_top:
                        c = mid if x == xc else bark
                    elif z == z_bot:
                        c = bark if (x + y) % 2 == 0 else dark
                    elif x == xc + w - 1:
                        c = bark
                    else:
                        c = stake_grain(x, y, z)
                    g.set(x, y, z, c)

    # Two chunky, wide, rough-hewn diagonal planks nailed in an X across the stakes
    # Grain runs along the plank length for clean timber texture instead of random noise
    for layer, (x0, z0, x1, z1, y0, y1) in enumerate([
        (3.0, 22.0, 27.0, 6.0, 3, 4),   # '\' plank behind
        (4.0, 6.0, 27.0, 22.0, 1, 2),   # '/' plank in front
    ]):
        dx, dz = x1 - x0, z1 - z0
        length = math.hypot(dx, dz)
        ux, uz = dx / length, dz / length
        nx, nz = -uz, ux
        for z in range(2, 26):
            for x in range(1, 31):
                rx, rz = x - x0, z - z0
                along = rx * ux + rz * uz
                perp = rx * nx + rz * nz
                end_jagged = (h3(int(round(perp)), layer, 0, 19) - 0.5) * 2.2
                if along < -1.8 + end_jagged or along > length + 1.8 + end_jagged:
                    continue
                half_w = 3.9 + (h3(int(along // 3), layer, 1, 23) - 0.5) * 0.55
                if abs(perp) > half_w:
                    continue
                # Longitudinal grain streak index along plank
                gr = h3(int(along // 4), int(round(perp * 1.4)), layer, 31)
                for y in range(y0, y1 + 1):
                    if perp > half_w - 1.35:
                        c = pale if y == y0 else light
                    elif perp < -half_w + 1.15:
                        c = mid if y == y0 else bark
                    elif gr < 0.24:
                        c = light
                    elif gr < 0.38:
                        c = tan
                    elif gr < 0.52:
                        c = warm
                    else:
                        c = wood
                    g.set(x, y, z, c)

    # Iron nail heads driven through the ends of the X-planks
    for nx, nz, ny in ((4, 19, 2), (25, 17, 0), (6, 7, 0), (23, 5, 2)):
        g.set(nx, ny, nz, iron)
        g.set(nx, ny + 1, nz, iron)
    return g


def build_metal_sign(art_rows, art_cmap):
    """24x5x23 West City metallic street signpost shared by bb8ef8d2 and 402852e5."""
    s_white = (255, 255, 255)
    s_hi = (222, 222, 222)
    s_mid = (197, 197, 197)
    s_sh = (172, 172, 172)
    post_hi = (172, 172, 172)
    post_mid = (148, 148, 148)
    post_dk = (115, 115, 115)
    post_deep = (90, 90, 90)

    g = RgbGrid(24, 5, 23)

    # Cylindrical metal support post (x=10..13, y=0..3, z=0..6), 7 px tall so 5 px clear under board
    for z in range(0, 7):
        for y in range(0, 4):
            for x in range(10, 14):
                if x in (10, 13) and y in (0, 3):
                    continue
                if z == 0:
                    c = post_dk if x <= 11 else post_deep
                elif x == 10:
                    c = post_hi if y <= 1 else post_mid
                elif x == 11:
                    c = post_mid
                elif x == 12:
                    c = post_dk
                else:
                    c = post_deep
                g.set(x, y, z, c)

    # Signboard housing: x=0..23, y=0..3 (depth 4 matches 4-row oblique top face), z=7..22 (height 16)
    for z in range(7, 23):
        for y in range(0, 4):
            for x in range(0, 24):
                if z == 22:
                    c = s_white if y == 0 else (s_hi if y <= 2 else s_mid)
                elif z == 7:
                    c = s_sh
                elif x == 0:
                    c = s_hi if y <= 1 else s_mid
                elif x == 23:
                    c = s_sh if y <= 1 else post_mid
                elif y == 3:
                    border = x in (0, 1, 22, 23) or z in (7, 8, 21, 22)
                    c = s_sh if border else s_mid
                else:
                    c = s_mid
                g.set(x, y, z, c)

    # Rear vertical mounting bracket & bolts attaching post cleanly to signboard back (y=4)
    g.box(10, 13, 4, 4, 8, 20, post_mid)
    g.box(11, 12, 4, 4, 8, 20, post_hi)
    for bz in (10, 18):
        g.set(10, 4, bz, post_deep)
        g.set(13, 4, bz, post_deep)

    # Front painted artwork on y=0 (rows cover z=22 down to z=7)
    draw_pattern(g, art_rows, 0, 0, 22, art_cmap)
    return g


def capsule_corp_sign():
    """Capsule Corp 'C ->' direction sign (bb8ef8d2)."""
    red = (255, 24, 57)
    pink = (255, 148, 148)
    pink2 = (255, 115, 115)
    art = [
        "........................",
        ".......ppp..............",
        ".....pqRRRqp............",
        "....pRRRRRRRp...........",
        "...pRRRp.pRRR.....R.....",
        "...qRRpRRRpRR.....RR....",
        "..pRRpRRpRR....RRRRRR...",
        "..pRR.Rp.......RRRRRRR..",
        "..pRRpRRpRR....RRRRRR...",
        "...qRRpRRRpRR.....RR....",
        "...pRRRp.pRRR.....R.....",
        "....pRRRRRRRp...........",
        ".....pqRRRqp............",
        ".......ppp..............",
        "........................",
        "........................",
    ]
    return build_metal_sign(art, {"R": red, "p": pink, "q": pink2})


def warning_sign():
    """Warning '▲ !! !! ▲' & text lines street sign (402852e5)."""
    red = (213, 16, 41)
    txt = (90, 90, 90)
    art = [
        "........................",
        "........R.R..R.R........",
        "....R...R.R..R.R...R....",
        "...RRR..R.R..R.R..RRR...",
        "..RRRRR..........RRRRR..",
        "........R.R..R.R........",
        "........................",
        "..T.TT.T.TT.TT.T.TTT.T..",
        "........................",
        "..TTT.TTT.TT.T.TT.T.TT..",
        "........................",
        "..T.TTT.T.T.TT.T.TTTT...",
        "........................",
        "...............TTTT.T...",
        "........................",
        "........................",
    ]
    return build_metal_sign(art, {"R": red, "T": txt})


def dark_wall_switch_on():
    """16x8x22 dark grey wall-mounted ON/OFF switch flipped ON (217bb0cd)."""
    rim_hi = (222, 222, 222)
    steel_hi = (148, 148, 148)
    body = (115, 115, 115)
    shade = (90, 90, 90)
    dk = (65, 65, 65)
    cavity = (14, 14, 18)
    on_lit = (115, 255, 0)
    off_dk = (0, 0, 0)

    g = RgbGrid(16, 8, 22, glow=(on_lit,))

    # Solid dark-grey industrial switch casing (y=2..7, z=0..21), chamfered corners
    for z in range(0, 22):
        for y in range(2, 8):
            for x in range(0, 16):
                if (x in (0, 15)) and (z in (0, 21)):
                    continue
                # Leave recessed black toggle cavity open at y=2..4 (x=2..13, z=6..15)
                if y in (2, 3, 4) and 2 <= x <= 13 and 6 <= z <= 15:
                    if not (x in (2, 13) and z in (6, 15)):
                        continue
                if z == 21:
                    # Keep top face dark steel with bright highlight only along front rim (y=2)
                    c = rim_hi if (y == 2 and x <= 12) else (body if y <= 4 else shade)
                elif z == 0:
                    c = shade
                elif x == 0:
                    c = rim_hi if y == 2 else body
                elif x == 15:
                    c = shade
                elif y == 7:
                    # Rear junction backplate with twin conduit mounting bosses
                    if z in (3, 4, 17, 18) and x in (4, 5, 10, 11):
                        c = dk
                    elif x in (0, 1, 14, 15) or z in (0, 1, 20, 21):
                        c = shade
                    else:
                        c = body
                else:
                    c = body if y <= 4 else shade
                g.set(x, y, z, c)

    # Recessed pitch-black rounded toggle cavity interior (back at y=5)
    for z in range(6, 16):
        for x in range(2, 14):
            if x in (2, 13) and z in (6, 15):
                g.set(x, 2, z, shade)
                g.set(x, 3, z, cavity)
                g.set(x, 4, z, cavity)
            else:
                g.set(x, 5, z, cavity)
                g.set(x, 6, z, cavity)
                if x in (2, 13) or z in (6, 15):
                    g.set(x, 2, z, cavity)
                    g.set(x, 3, z, cavity)
                    g.set(x, 4, z, cavity)

    # Glowing neon-green "ON" label at top (z=17..19, y=2)
    on_rows = [
        "sGGs.GGsG",
        "GssG.GsGG",
        "sGGs.G.sG",
    ]
    draw_pattern(g, on_rows, 3, 2, 19, {"G": on_lit, "s": shade})

    # Unlit dark "OFF" label at bottom (z=2..4, y=2)
    off_rows = [
        "sKKs.KKK.KKK",
        "KssK.KKs.KKs",
        "sKKs.Ks..Ks.",
    ]
    draw_pattern(g, off_rows, 2, 2, 4, {"K": off_dk, "s": shade})

    # Sleek 3D steel barbell toggle lever angled UP inside the upper half of the cavity
    g.box(5, 10, 4, 5, 10, 11, dk)
    for lx in (4, 5, 10, 11):
        g.box(lx, lx, 3, 4, 11, 12, shade)
        g.box(lx, lx, 2, 3, 12, 13, body)
        g.box(lx, lx, 0, 2, 13, 14, steel_hi if lx in (4, 10) else body)
    # Slim steel crossbar connecting the two barbell ends (z=13, y=1)
    g.box(6, 9, 1, 2, 13, 13, body)
    g.set(7, 1, 13, steel_hi)
    g.set(8, 1, 13, steel_hi)
    g.set(6, 1, 13, shade)
    g.set(9, 1, 13, shade)
    return g


def wall_screen():
    """The short blue sprite beneath the canopy is the shop entrance."""
    g = RgbGrid(48, 17, 68, glow=entrances.GLASS + entrances.BLUE)
    entrances.glass(g.set, 0, 0, 48, 68, unit=2)
    return g


def hercule_sign():
    """Build the 64x22x64 Hercule promotional street billboard (409a29d1)."""
    lime = (172, 255, 115)
    lime_hi = (255, 255, 189)
    emerald = (0, 213, 41)
    green = (0, 172, 24)
    green_dk = (16, 123, 0)
    red = (255, 24, 57)
    red_hi = (255, 148, 148)
    red_dk = (123, 0, 0)
    sp_hi = (222, 222, 222)
    sp_lt = (148, 148, 148)
    sp_mid = (115, 115, 115)
    sp_dk = (90, 90, 90)
    sp_deep = (65, 65, 65)
    afro_blk = (12, 12, 16)
    ink = (0, 0, 0)
    skin_hi = (246, 222, 172)
    skin_lt = (246, 197, 115)
    skin = (222, 172, 98)
    skin_mid = (197, 148, 82)
    skin_sh = (164, 106, 49)
    skin_dk = (131, 65, 24)
    white = (255, 255, 255)
    tooth_ice = (230, 255, 255)
    navy = (32, 32, 65)
    tongue = (230, 32, 123)
    tongue_dk = (205, 32, 65)
    mouth_dk = (123, 32, 65)

    g = RgbGrid(64, 22, 64, glow=(red, red_hi, lime_hi, white, tooth_ice))

    # 1. Thick standing billboard cabinet (x=1..62, y=12..20, z=0..52)
    for z in range(0, 53):
        for y in range(12, 21):
            for x in range(1, 63):
                if z == 52 and x in (1, 62):
                    continue
                if y == 12:
                    if z == 0:
                        c = green_dk
                    elif z == 1:
                        c = emerald
                    elif z <= 15:
                        if x in (1, 2):
                            c = lime if (x + z) % 2 == 0 else emerald
                        elif x >= 61:
                            c = green if x == 61 else green_dk
                        else:
                            c = emerald
                    elif z in (16, 17):
                        c = lime_hi if x < 32 else (lime if z == 16 else green)
                    else:
                        if z == 52:
                            c = lime if x < 32 else green_dk
                        elif x == 1:
                            c = lime_hi if z < 48 else lime
                        elif x == 62:
                            c = green_dk
                        else:
                            c = lime if x < 26 else green
                elif y == 20:
                    if x in (1, 2, 61, 62) or z in (0, 1, 16, 17, 51, 52):
                        c = sp_dk
                    elif x in (14, 15, 31, 32, 48, 49):
                        c = sp_mid
                    else:
                        c = green_dk
                else:
                    if z == 52:
                        c = lime if x < 26 else green
                    elif x == 1:
                        c = lime if z >= 18 else emerald
                    elif x == 62:
                        c = green_dk
                    else:
                        c = green_dk if y >= 17 else green
                g.set(x, y, z, c)

    # Rear stabilizing foot braces
    for bx in (13, 47):
        g.box(bx, bx + 3, 21, 21, 0, 24, sp_dk)
        g.box(bx + 1, bx + 2, 21, 21, 0, 24, sp_mid)
        g.box(bx, bx + 3, 19, 21, 0, 2, sp_deep)
    # Protruding marquee divider shelf
    g.box(2, 61, 11, 11, 16, 17, lambda x, y, z: lime_hi if x < 30 else lime)

    # 2. Raised 3D 'HERCULE' marquee letters on front lower banner (y=11, z=2..14)
    letters = [
        (5, [
            "ppR..ppR", "pRR..pRR", "pRR..pRR", "pRR..pRR", "pRR..pRR", "pRR..pRR",
            "pRRppRRR", "pRRRRRRR", "pRR..pRR", "pRR..pRR", "pRR..pRR", "pRR..pRR", "RRR..RRR",
        ]),
        (15, [
            "ppppR", "pRRRR", "pRR..", "pRR..", "pRR..", "pRR..",
            "pRRpR", "pRRRR", "pRR..", "pRR..", "pRR..", "pRRpR", "RRRRR",
        ]),
        (21, [
            "pppppR.", "pRRRRRR", "pRR..RR", "pRR..RR", "pRR..RR", "pRR.pRR",
            "pRRRRR.", "pRRRR..", "pRR.pR.", "pRR.pRR", "pRR.pRR", "pRR.pRR", "RRR.RRR",
        ]),
        (30, [
            ".ppppR", "pRRRRR", "pRR...", "pRR...", "pRR...", "pRR...",
            "pRR...", "pRR...", "pRR...", "pRR...", "pRR...", "pRRRRR", ".RRRRR",
        ]),
        (39, [
            "ppR..ppR", "pRR..pRR", "pRR..pRR", "pRR..pRR", "pRR..pRR", "pRR..pRR",
            "pRR..pRR", "pRR..pRR", "pRR..pRR", "pRR..pRR", "pRR..pRR", ".RRppRR.", "..RRRR..",
        ]),
        (48, [
            "ppR..", "pRR..", "pRR..", "pRR..", "pRR..", "pRR..",
            "pRR..", "pRR..", "pRR..", "pRR..", "pRR..", "pRRRR", "RRRRR",
        ]),
        (54, [
            "ppppR", "pRRRR", "pRR..", "pRR..", "pRR..", "pRR..",
            "pRRpR", "pRRRR", "pRR..", "pRR..", "pRR..", "pRRpR", "RRRRR",
        ]),
    ]
    for lx0, rows in letters:
        for rz, row in enumerate(rows):
            z = 14 - rz
            for rx, ch in enumerate(row):
                if ch == ".":
                    continue
                x = lx0 + rx
                in_chin_shadow = (28 <= x <= 42 and z <= 14)
                c = red_dk if in_chin_shadow else (red_hi if ch == "p" else red)
                g.set(x, 11, z, c)

    # 3. Twin giant protruding 3D diamond PA loudspeaker cones flanking the head
    for scx in (11.0, 52.0):
        scz = 31.5
        for z in range(18, 46):
            for x in range(0, 64):
                dx, dz = x - scx, z - scz
                man = abs(dx) * 0.98 + abs(dz) * 0.92
                if man > 13.4:
                    continue
                if (scx < 32 and x > 21) or (scx > 32 and x < 42):
                    continue
                r = math.hypot(dx, dz)
                if r > 9.0:
                    y_face = 8 if man < 11.4 else 9
                    for y in range(y_face, 12):
                        if dz > 5.0 and y == y_face:
                            c = sp_hi if man > 11.4 else sp_lt
                        elif dz < -6.5:
                            c = sp_deep if y == y_face else sp_dk
                        else:
                            c = sp_lt if y == y_face else sp_mid
                        g.set(x, y, z, c)
                else:
                    cone_y = 9 + int(round((1.0 - r / 9.0) * 2.1))
                    for y in range(cone_y, 12):
                        if r < 2.2:
                            c = ink
                        elif r < 6.4 and (abs(dx) < 1.4 or abs(dz) < 1.4):
                            c = sp_hi if r > 2.6 else sp_lt
                        elif r < 6.8:
                            c = sp_dk
                        elif r < 8.1:
                            c = sp_lt if dz > -1.0 else sp_mid
                        else:
                            c = sp_dk
                        g.set(x, y, z, c)

    # 4. Hercule's full 3D sculpted head & huge billowing black afro in real relief!
    hcx = 31.5

    # 4a. Massive puffy pitch-black 3D afro (x=6..57, z=36..63, y=2..18) matching sprite silhouette!
    acx, acy, acz = 31.5, 9.5, 50.8
    arx, ary, arz = 24.5, 8.8, 13.0
    for z in range(36, 64):
        for y in range(1, 19):
            for x in range(6, 58):
                dx = (x - acx) / arx
                dy = (y - acy) / ary
                dz = (z - acz) / arz
                r2 = dx * dx + dy * dy + dz * dz
                ang1 = math.atan2(dz, dx)
                ang2 = math.atan2(dy, math.hypot(dx, dz))
                bump = 0.05 * math.sin(ang1 * 10.0) * math.cos(ang2 * 5.0)
                if r2 <= 1.0 + bump:
                    # Leave clean brow opening for forehead & temples in front
                    if y < 9 and z < 47 and abs(x - hcx) < 10.8:
                        continue
                    g.set(x, y, z, afro_blk)

    # 4b. Sculpted 3D head & jaw volume (z=4..48, x=20..43, rounded smoothly in y=3..11)
    for z in range(4, 49):
        if z >= 15:
            fw = 10.8 if z <= 43 else 10.8 - (z - 43) * 0.75
        else:
            t = (15 - z) / 11.2
            fw = 10.8 * math.sqrt(max(0.0, 1.0 - t * t * 0.80))
        for x in range(20, 44):
            u = x - hcx
            if abs(u) > fw:
                continue
            un = abs(u) / max(1.0, fw)
            # Round horizontally AND slightly vertically near brow & chin tip
            v_round = 0.0
            if z < 8:
                v_round = (8 - z) * 0.45
            elif z > 44:
                v_round = (z - 44) * 0.45
            y_front = 4 + int(round((1.0 - math.sqrt(max(0.0, 1.0 - un * un))) * 4.2 + v_round))
            if 7 <= z <= 14 and abs(u) < 6.0:
                y_front = max(3, y_front - 1)
            for y in range(y_front, 12):
                # Carve deep open shouting mouth cavity (z=17..28, |u|<=6.4, y < 8)
                if 17 <= z <= 28 and abs(u) <= 6.4 and y < 8:
                    continue
                is_front = (y == y_front)
                if abs(u) > fw - 1.1 or z == 4:
                    c = ink if (is_front or z == 4) else skin_dk
                elif z >= 46 and abs(u) > 4.0:
                    c = skin_sh
                elif not is_front:
                    c = skin_mid if y <= 7 else skin_sh
                else:
                    if 6 <= z <= 14 and abs(u) <= 5.8:
                        c = skin_lt if (u < 2.0 and z >= 9) else skin
                    elif 10 <= z <= 12 and abs(u) <= 2.4:
                        c = skin_dk  # chin cleft dimple
                    elif z >= 42:
                        c = skin_lt if u < 1.5 else skin
                    elif abs(u) >= 7.5:
                        c = skin_mid if u > 0 else skin
                    else:
                        c = skin_hi if (-5.0 < u < -1.2 and 31 < z < 44) else skin_lt
                g.set(x, y, z, c)

    # 4c. Solid shaded neck/mount behind lower jaw connecting chin to cabinet
    g.box(26, 37, 9, 12, 8, 17, skin_dk)

    # 4d. Sculpted 3D side ears (x=16..20 left, x=43..47 right, z=29..39, y=7..10)
    for side in (-1, 1):
        ex0 = 16 if side == -1 else 43
        for z in range(29, 40):
            for x in range(ex0, ex0 + 5):
                lx = (x - ex0) if side == -1 else (ex0 + 4 - x)
                if (z in (29, 39) and lx <= 1) or (z in (30, 38) and lx == 0):
                    continue
                for y in range(7, 11):
                    is_rim = (lx == 0 or z in (29, 39))
                    if y == 7 and 1 <= lx <= 3 and 32 <= z <= 36:
                        g.set(x, 8, z, skin_sh)
                        continue
                    c = ink if (is_rim and y == 7) else (skin_lt if lx <= 2 else skin_mid)
                    g.set(x, y, z, c)

    # 4e. Bold arched black eyebrows & huge startled white eyes (z=36..45)
    for side in (-1, 1):
        for i in range(6):
            bx = int(round(hcx + side * (2.5 + i)))
            bz = 44 if i in (1, 2, 3) else (43 if i in (0, 4) else 42)
            g.box(bx, bx, 3, 4, bz, bz + 1, ink)
    for ex0 in (25, 33):
        for z in range(36, 43):
            for x in range(ex0, ex0 + 5):
                is_border = (z in (36, 42) or x in (ex0, ex0 + 4))
                if is_border and (x in (ex0, ex0 + 4) and z in (36, 42)):
                    continue
                if is_border:
                    g.set(x, 4, z, navy)
                else:
                    # Crisp bright white sclera with small dark pupil dot like sprite
                    is_pupil = (z == 38 and x == (ex0 + 2))
                    g.set(x, 4, z, navy if is_pupil else white)

    # 4f. Prominent 3D nose bridge & nostrils (x=29..34, z=32..39, sticking out to y=2..4)
    for z in range(32, 40):
        nw = 1.4 if z >= 35 else 2.2
        for x in range(29, 35):
            if abs(x - hcx) > nw:
                continue
            y_tip = 2 if 33 <= z <= 35 else 3
            for y in range(y_tip, 5):
                if z == 32:
                    c = skin_dk if abs(x - hcx) > 0.8 else skin_sh
                elif y == y_tip and abs(x - hcx) <= 0.8:
                    c = skin_hi if z >= 34 else skin_lt
                else:
                    c = skin if x < hcx else skin_mid
                g.set(x, y, z, c)

    # 4g. Iconic black handlebar mustache framing the shouting mouth (kept sleek at y=3..5
    #     so it never casts over or hides the bright upper teeth row!)
    g.box(24, 39, 3, 5, 29, 30, ink)
    g.box(23, 40, 3, 5, 28, 29, ink)
    for sx0 in (22, 39):
        g.box(sx0, sx0 + 2, 3, 6, 16, 28, ink)

    # 4h. Huge shouting open mouth: bright gleaming upper & lower teeth + 3D magenta tongue!
    g.box(25, 38, 8, 9, 17, 28, ink)
    for z in range(18, 28):
        g.box(25, 26, 6, 7, z, z, mouth_dk if z >= 23 else ink)
        g.box(37, 38, 6, 7, z, z, mouth_dk if z >= 23 else ink)
    # Prominent upper teeth row (z=26..28, y=3..5)
    g.box(25, 38, 3, 5, 26, 28, white)
    g.box(25, 38, 3, 3, 28, 28, tooth_ice)
    # Prominent lower teeth row (z=16..18, crisp bright white z=17..18 + dark lower lip z=16)
    g.box(26, 37, 3, 5, 16, 18, white)
    g.box(26, 37, 3, 3, 16, 16, skin_dk)
    # Plump sculpted 3D magenta tongue filling lower mouth (z=19..24, x=26..37, y=4..7)
    for z in range(19, 25):
        tw = 5.6 if z <= 22 else (4.4 if z == 23 else 2.6)
        for x in range(26, 38):
            u = x - hcx
            if abs(u) > tw:
                continue
            if z == 24 and abs(u) < 0.8:
                continue
            y_t = 4 if z <= 22 else 5
            for y in range(y_t, 8):
                c = tongue if (y == y_t and z <= 23) else tongue_dk
                g.set(x, y, z, c)

    return g


def letterbox():
    """16x20x44 (at scale=0.5 -> 8x10x22 px) rounded orange rural mailbox on a wood post (7f1e9259)."""
    orange = (255, 115, 0)
    rust = (172, 74, 0)
    dark = (123, 49, 0)
    cream = (246, 197, 115)
    post_dk = (164, 106, 49)
    neck_lt = (205, 131, 98)
    neck_dk = (106, 49, 16)
    flag = (255, 115, 115)
    handle = (148, 148, 148)
    slot = (0, 0, 0)

    g = RgbGrid(16, 20, 44)

    # Tall square wooden post (x=6..9, y=8..11 -> 2x2 px at scale=0.5, z=0..29 -> 15 px tall)
    for z in range(0, 30):
        for y in range(8, 12):
            for x in range(6, 10):
                if z >= 28:
                    c = neck_lt if x <= 7 else neck_dk
                elif x <= 7:
                    c = cream
                else:
                    c = post_dk
                g.set(x, y, z, c)

    # Wooden mounting saddle/corbel under the mailbox (x=4..11, y=5..14, z=28..29)
    g.box(4, 11, 5, 14, 28, 29, post_dk)
    g.box(4, 7, 5, 14, 28, 29, neck_lt)

    # Classic arch-top US mailbox barrel (x=1..14, y=1..19, z=30..43), brighter vibrant orange top
    cx = 7.5
    rx = 6.6
    for y in range(1, 20):
        for z in range(30, 44):
            for x in range(1, 15):
                if z > 36:
                    dx = (x - cx) / rx
                    dz = (z - 36.5) / 7.0
                    if dx * dx + dz * dz > 1.0:
                        continue
                if y == 1:
                    on_rim = (z == 30 or x in (1, 14) or (z > 36 and ((x - cx) / rx) ** 2 + ((z - 36.5) / 7.0) ** 2 > 0.72))
                    if on_rim:
                        c = cream if (x <= 3 and z <= 37) else (orange if z <= 31 or z >= 39 else rust)
                    else:
                        c = dark
                elif y == 19:
                    c = rust if x > cx else orange
                else:
                    if z == 30:
                        c = dark
                    elif x <= 3 and 34 <= z <= 41:
                        c = cream if x == 2 else orange
                    elif z >= 38:
                        c = orange if (abs(x - cx) < 3.6 or y <= 6) else rust
                    else:
                        c = orange if x >= cx else rust
                g.set(x, y, z, c)

    # Front door lip around perimeter (y=0) + silver handle & dark mail slot
    for z in range(30, 43):
        for x in range(1, 15):
            in_arch = True if z <= 36 else (((x - cx) / rx) ** 2 + ((z - 36.5) / 7.0) ** 2 <= 1.0)
            inner = (z > 31 and 2 < x < 13 and (z <= 36 or ((x - cx) / (rx - 1.5)) ** 2 + ((z - 36.5) / 5.5) ** 2 <= 1.0))
            if in_arch and not inner:
                c = cream if (x <= 2 and z <= 36) else (orange if z in (30, 31) or x >= 13 else rust)
                g.set(x, 0, z, c)
    g.box(6, 9, 0, 1, 36, 37, handle)
    g.box(6, 9, 1, 1, 34, 35, slot)

    # Hinged pink/red mail flag on the west side (x=0, y=5..11, z=34..40), clearly visible from front
    g.box(0, 0, 5, 6, 34, 39, flag)
    g.box(0, 0, 7, 10, 37, 40, flag)
    g.set(1, 5, 35, dark)
    return g


MODELS = (
    ("hazard_barrier", hazard_barrier),
    ("iron_fence_panel", iron_fence_panel),
    ("wooden_gate", wooden_gate),
    ("splintered_planks", splintered_planks),
    ("capsule_corp_sign", capsule_corp_sign),
    ("warning_sign", warning_sign),
    ("dark_wall_switch_on", dark_wall_switch_on),
    ("wall_screen", wall_screen),
    ("hercule_sign", hercule_sign),
    ("letterbox", letterbox),
)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, make in MODELS:
        sx, sy, sz, data, pal = make().done()
        n = write_vox(str(OUT / f"{name}.vox"), sx, sy, sz, data, pal)
        print(f"{name:24s} {sx:2d}x{sy:2d}x{sz:2d}  {n:6d} voxels  {len(pal):3d} colors")


if __name__ == "__main__":
    main()
