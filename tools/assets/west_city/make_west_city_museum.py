#!/usr/bin/env python3
"""Generate the split West City Museum wings, alley dumpster, and street kiosk into assets/models/west_city/.

Run from the repository root:
  python3 tools/assets/west_city/make_west_city_museum.py
"""
import math

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1] / "lib"))
import entrances  # noqa: E402
from voxlib import h3, hollow_interior, write_vox  # noqa: E402


# ---------------------------------------------------------------------------
# 1 & 2. West City Museum (split at inner corner world_x = +120)
# ---------------------------------------------------------------------------

MUSEUM_PALETTE = [
    # 1..6: Cream plaster walls & shading (sampled from area 44 BG2)
    (246, 238, 230),  # 1: cream wall main
    (238, 229, 220),  # 2: cream wall subtle tone
    (222, 222, 222),  # 3: wall corner / light grey shade
    (189, 189, 189),  # 4: wall deep corner / plinth mid
    (156, 156, 156),  # 5: shadow groove / crack dark
    (255, 255, 255),  # 6: crisp white trim / arch inner rim

    # 7..14: Signature lavender-purple mansard roof & accents
    (189, 115, 255),  # 7: purple roof main
    (175, 102, 242),  # 8: purple roof subtle shade
    (222, 180, 255),  # 9: lavender curved fascia main
    (238, 213, 255),  # 10: pale lilac lip highlight
    (156, 76, 240),   # 11: smooth orchid-violet curved corner shade
    (116, 46, 204),   # 12: purple underside / recess shadow
    (18, 12, 116),    # 13: dark navy fascia slot vent
    (150, 82, 220),   # 14: roof panel seam / parapet cap

    # 15..20: Doorway foyer, open wooden door & metal hardware
    (41, 41, 41),     # 15: dark foyer interior wall
    (65, 65, 65),     # 16: foyer inner arch shadow
    (139, 82, 41),    # 17: wooden door main
    (172, 98, 65),    # 18: wooden door highlight / rail
    (98, 57, 32),     # 19: wooden door recessed panel
    (196, 200, 208),  # 20: silver doorknob & hinges

    # 21..26: Hanging woolly mammoth museum sign
    (213, 238, 255),  # 21: sign sky-blue canvas
    (230, 164, 172),  # 22: sign rose-pink frame border
    (156, 164, 98),   # 23: sign sage-green border dots
    (112, 114, 120),  # 24: mammoth silhouette grey
    (84, 86, 92),     # 25: mammoth silhouette dark
    (132, 118, 104),  # 26: hanging peg & wire

    # 27..31: Twin carved sandstone museum urns
    (222, 197, 180),  # 27: urn light sandstone
    (205, 172, 148),  # 28: urn mid sandstone
    (164, 131, 106),  # 29: urn carved relief / shade
    (131, 106, 82),   # 30: urn deep groove / base
    (242, 228, 214),  # 31: urn sunlit rim

    # 32..34: Roof skylight / mechanical gallery accents
    (166, 210, 244),  # 32: skylight glass bright
    (124, 168, 212),  # 33: skylight glass mid
    (123, 123, 123),  # 34: stone threshold / mortar
]

# Global museum canvas in world pixels:
#   wx in [-104, +248) -> gx = wx + 104 in [0, 352)
#   wz in [-272, -136) -> gy = -136 - wz in [0, 136)  (gy=0 is wz=-136 southmost; gy=8 is wz=-144 wing wall)
#   wy in [0, 92)      -> gz = wy in [0, 92)
M_GX = 352
M_GY = 136
M_GZ = 92
SPLIT_X = 224  # world_x = +120 (exact inner corner where east wing steps forward)

# Global canvas layout (gx, gy): west wing [0..128)x[8..136), centre [128..224)x[24..136),
# east wing [224..352)x[8..136); open doorway gx 272..296, gy 8..40; urns at gx 256 and 312, gy 4.


def _in_museum_footprint(gx, gy, inset=0):
    """Return True if (gx, gy) lies inside the U-shaped museum wall footprint."""
    if gy < 8 + inset or gy >= M_GY - inset:
        return False
    if gx < inset or gx >= M_GX - inset:
        return False
    # Recessed center bay cutout (gx in [128, 224), gy < 24)
    if 128 - inset <= gx < 224 + inset and gy < 24 + inset:
        return False

    # Rounded SW & SE outer corners of West Wing (gx in [0, 128), gy >= 8)
    r = 6
    if gx < 128 and gy < 8 + inset + r:
        if gx < inset + r:
            dx = (inset + r) - gx
            dy = (8 + inset + r) - gy
            if dx * dx + dy * dy > r * r:
                return False
        if gx >= 128 - inset - r:
            dx = gx - (128 - inset - r - 1)
            dy = (8 + inset + r) - gy
            if dx * dx + dy * dy > r * r:
                return False

    # Rounded SW & SE outer corners of East Wing (gx in [224, 352), gy >= 8)
    if gx >= 224 and gy < 8 + inset + r:
        if gx < 224 + inset + r:
            dx = (224 + inset + r) - gx
            dy = (8 + inset + r) - gy
            if dx * dx + dy * dy > r * r:
                return False
        if gx >= M_GX - inset - r:
            dx = gx - (M_GX - inset - r - 1)
            dy = (8 + inset + r) - gy
            if dx * dx + dy * dy > r * r:
                return False
    return True


def _dist_to_south_edge(gx, gy):
    """Approximate inward distance from the museum's south-facing facade."""
    if 128 <= gx < 224:
        return gy - 24
    return gy - 8


def _add_wall_crack(grid, cx, gy_face, cz, pattern):
    """Carve a subtle plaster hairline crack on a south-facing cream wall."""
    for dx, dz, col in pattern:
        x = cx + dx
        z = cz + dz
        if 0 <= x < M_GX and 4 <= z < 52:
            if (x, gy_face, z) in grid:
                grid[(x, gy_face, z)] = col


def _add_stone_urn(grid, cx, cy):
    """Sculpt one ornate carved sandstone museum urn standing at (cx, cy, z=0..24)."""
    # Square carved pedestal base (z=0..4)
    for z in range(0, 5):
        half = 6 if z < 2 else 5
        for dx in range(-half, half + 1):
            for dy in range(-half, half + 1):
                if abs(dx) == half and abs(dy) == half and z >= 2:
                    continue
                col = 30 if z == 0 else (29 if z == 4 or abs(dx) == half or abs(dy) == half else 28)
                grid[(cx + dx, cy + dy, z)] = col

    # Bulbous amphora body with carved spiral/band relief (z=5..24)
    profile = {
        5: 4.0, 6: 4.8, 7: 5.4, 8: 5.8, 9: 6.0, 10: 6.1, 11: 6.1,
        12: 6.0, 13: 5.8, 14: 5.5, 15: 5.0, 16: 4.3, 17: 3.6,
        18: 3.3, 19: 3.5, 20: 4.2, 21: 4.8, 22: 5.0, 23: 4.4,
    }
    for z, rad in profile.items():
        ir = int(math.ceil(rad))
        for dx in range(-ir, ir + 1):
            for dy in range(-ir, ir + 1):
                d = math.hypot(dx, dy)
                if d > rad:
                    continue
                # Hollow mouth at the very top
                if z >= 21 and d < rad - 1.5:
                    continue
                angle = math.atan2(dy, dx)
                # Carved horizontal bands + subtle relief ribs
                if z in (7, 15, 19):
                    col = 30
                elif z in (11, 12) and ((int((angle + math.pi) * 3.0) + z) % 2 == 0):
                    col = 29
                elif dx < -1 and dy <= 1 and z not in (18,):
                    col = 31 if z in (10, 13, 21, 22) else 27
                elif dx > 2 or dy > 2:
                    col = 29 if d > rad - 1.3 else 28
                else:
                    col = 28 if h3(cx + dx, cy + dy, z, 11) < 0.35 else 27
                grid[(cx + dx, cy + dy, z)] = col

    # Small twin side lug handles (z=13..18)
    for sx in (-1, 1):
        for z in range(13, 19):
            hx = cx + sx * (6 if z in (14, 15, 16, 17) else 5)
            for dy in (-1, 0, 1):
                grid[(hx, cy + dy, z)] = 29 if dy == 1 else 27


def _add_mammoth_sign(grid):
    """Build the framed hanging woolly-mammoth plaque on the east wing south wall."""
    # Wall south face of east wing is gy = 10 (WALL_INSET = 2 inside gy=8..136).
    # Plaque mounts slightly proud of the wall at gy = 8..9, gx = 240..266, gz = 21..39.
    x0, x1 = 240, 266   # 26 px wide (world_x 136..162)
    z0, z1 = 21, 38     # 17 px tall
    gy_back = 9
    gy_front = 8

    # Mounting nail/peg at top center (gx=253, gz=43) + V-shaped hanging wire
    cx = (x0 + x1) // 2
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            if abs(dx) + abs(dz) <= 1:
                grid[(cx + dx, gy_back, 43 + dz)] = 26
    grid[(cx, gy_front, 43)] = 26
    for step in range(1, 6):
        wx_l = cx - int(round(step * 2.2))
        wx_r = cx + int(round(step * 2.2))
        wz = 43 - step
        grid[(wx_l, gy_back, wz)] = 26
        grid[(wx_r, gy_back, wz)] = 26

    # Rectangular frame + rose mat + ice-blue canvas
    for gx in range(x0, x1):
        for gz in range(z0, z1):
            outer = gx in (x0, x1 - 1) or gz in (z0, z1 - 1)
            mat = not outer and (gx in (x0 + 1, x0 + 2, x1 - 3, x1 - 2) or
                                 gz in (z0 + 1, z0 + 2, z1 - 3, z1 - 2))
            grid[(gx, gy_back, gz)] = 4 if outer else 3
            if outer:
                col = 5 if (gz == z0 or gx == x1 - 1) else 3
            elif mat:
                # Sage-green corner/edge accent dots in the rose-pink mat
                if (gx - x0) % 4 == 1 and (gz - z0) % 4 == 1:
                    col = 23
                else:
                    col = 22
            else:
                col = 21
            grid[(gx, gy_front, gz)] = col

    # Woolly mammoth silhouette facing west (trunk on left, tail on right).
    mammoth_rows = [
        # top (gz=33) to bottom (gz=25), 16 px wide starting at gx=245
        ".....XXXX.......",  # 33: domed crown
        "....XXXXXXX.....",  # 32: head + shoulders
        "...XXXXXXXXXX...",  # 31: head + arched back
        "...XXXXXXXXXXX..",  # 30: head + torso
        "..XXX.XXXXXXXXX.",  # 29: trunk base + body + tail
        ".XX..XXXXXXXXXX.",  # 28: curving trunk + body
        ".X...XXXXXXXXX..",  # 27: lower trunk + belly
        "XX...XX....XX...",  # 26: trunk tip + front/rear legs
        ".....XX....XX...",  # 25: feet
    ]
    for ri, row in enumerate(mammoth_rows):
        gz = 33 - ri
        for ci, ch in enumerate(row):
            if ch == "X":
                gx = 245 + ci
                grid[(gx, gy_front, gz)] = 25 if ri >= 6 or ci < 3 else 24


def _add_museum_entrance(grid):
    """Carve the walkable arched doorway cavity and build the stone arch & open wooden door."""
    # Doorway opening: gx in [272, 296) (world_x 168..192, 24 px wide, center 284)
    # Walkable depth: gy in [10, 40) (world_z -176..-146, 30 px deep into building)
    # Arch height: straight jambs gz=0..23, semicircle radius 12 centered at (284, 23) -> top gz=35
    # Frames the game's live arched wooden door sprite snugly while preserving full walker headroom.
    cx = 284
    arch_z = 23
    rad_in = 12.0
    rad_out = 16.0

    def inside_arch(gx, gz, rad):
        if gz <= arch_z:
            return abs(gx + 0.5 - cx) <= rad
        return math.hypot(gx + 0.5 - cx, gz - arch_z) <= rad

    # 1. Clear the walkable doorway opening through the south wall & foyer interior
    for gy in range(6, 40):
        for gx in range(cx - 12, cx + 12):
            for gz in range(0, 44):
                if inside_arch(gx, gz, rad_in):
                    grid.pop((gx, gy, gz), None)

    # 2. Dark foyer interior walls, back wall (gy=40), and arched ceiling
    for gy in range(11, 41):
        for gx in range(cx - 14, cx + 14):
            for gz in range(0, 45):
                if inside_arch(gx, gz, rad_in):
                    if gy == 40:
                        grid[(gx, gy, gz)] = 15
                    continue
                if inside_arch(gx, gz, rad_in + 2.0):
                    # Interior side walls and vaulted ceiling
                    grid[(gx, gy, gz)] = 16 if gy < 16 else 15

    # 3. Pale tiled threshold step at gz=0..1 inside the foyer entrance (gy=7..22)
    # Kept 1 voxel thick (gz=0) so the walker's feet sit cleanly on the floor
    for gy in range(7, 24):
        for gx in range(cx - 12, cx + 12):
            tile_seam = (gx % 8 == 0) or (gy % 8 == 0)
            if gy >= 19:
                col = 16 if tile_seam else 5
            elif gy >= 14:
                col = 5 if tile_seam else 4
            else:
                col = 4 if tile_seam else 3
            grid[(gx, gy, 0)] = col

    # 4. Proud molded stone arch surround (gy=7..10, protruding 3 px ahead of wall gy=10)
    for gy in range(7, 11):
        for gx in range(cx - 17, cx + 17):
            for gz in range(0, 48):
                if inside_arch(gx, gz, rad_in):
                    continue
                if not inside_arch(gx, gz, rad_out):
                    continue
                # Bevel outer rim slightly at frontmost layer gy=7
                if gy == 7 and not inside_arch(gx, gz, rad_out - 1.2):
                    continue
                dist_in = (abs(gx + 0.5 - cx) if gz <= arch_z
                           else math.hypot(gx + 0.5 - cx, gz - arch_z))
                if dist_in < rad_in + 1.8:
                    col = 6  # crisp white inner arch trim
                elif gy == 7:
                    col = 3 if gz > arch_z else 6
                elif dist_in > rad_out - 1.6:
                    col = 5  # outer stone bevel shadow
                else:
                    col = 4 if h3(gx, gy, gz, 19) < 0.35 else 3
                grid[(gx, gy, gz)] = col

    # 5. Open wooden door swung inward against the east jamb (gx=293..295, gy=11..30, gz=1..24)
    for gy in range(11, 31):
        for gz in range(1, 25):
            border = gy in (11, 12, 29, 30) or gz in (1, 2, 12, 13, 23, 24)
            for gx in (293, 294, 295):
                if gx == 293 and not border:
                    # Recessed panel on west-facing inner door surface
                    continue
                col = 18 if (border and gz in (13, 24)) else (17 if border else 19)
                grid[(gx, gy, gz)] = col
    # Silver doorknob on the open door edge
    for dy in (0, 1):
        for dz in (0, 1):
            grid[(292, 26 + dy, 12 + dz)] = 20


def build_museum():
    """Build the full West City Museum in global coordinates, then split cleanly at SPLIT_X."""
    grid = {}
    wall_inset = 2  # walls sit 2 px inside the overhanging purple mansard rim
    wall_top = 56   # cream wall z = 0..55 (7 tiles)
    roof_top = 80   # main purple roof deck top z = 79 (10 tiles)
    crown_top = 89  # subtle stepped upper gallery skylight roof z = 88

    # ---- 1. Main cream plaster walls (shell only) ----
    for gz in range(0, wall_top):
        for gy in range(8, M_GY):
            for gx in range(0, M_GX):
                if not _in_museum_footprint(gx, gy, inset=wall_inset):
                    continue
                # Keep shell (exterior surface + 2 px thick) so hollowing is fast & clean
                interior = (
                    _in_museum_footprint(gx - 2, gy, inset=wall_inset)
                    and _in_museum_footprint(gx + 2, gy, inset=wall_inset)
                    and _in_museum_footprint(gx, gy - 2, inset=wall_inset)
                    and _in_museum_footprint(gx, gy + 2, inset=wall_inset)
                )
                if interior:
                    continue

                # Determine corner shading near rounded wing corners & inner recess corners
                near_corner = (
                    gx < wall_inset + 6
                    or gx >= M_GX - wall_inset - 6
                    or (120 <= gx < 134 and gy < 30)
                    or (218 <= gx < 232 and gy < 30)
                )
                if gz < 3:
                    col = 4 if gz == 0 else 3  # pale concrete base plinth
                elif gz >= wall_top - 2:
                    col = 5 if gz == wall_top - 1 else 4  # cast shadow under purple roof lip
                elif gy >= M_GY - wall_inset - 2:
                    # Back/north facade (visible at yaw=180): subtle cream + vertical joints
                    col = 3 if (gx % 32 == 0 or gz % 28 == 0) else (2 if h3(gx, gy, gz, 3) < 0.2 else 1)
                elif near_corner and (
                    gx < wall_inset + 3
                    or gx >= M_GX - wall_inset - 3
                    or (125 <= gx < 130 and gy < 28)
                    or (222 <= gx < 227 and gy < 28)
                ):
                    col = 3 if h3(gx, gy, gz, 7) > 0.25 else 4
                else:
                    col = 2 if h3(gx, gy, gz, 5) < 0.14 else 1
                grid[(gx, gy, gz)] = col

    # Subtle plaster cracks matching the 2D art
    crack_a = [(0, 0, 5), (1, 1, 5), (2, 0, 5), (3, -1, 4), (4, 0, 5), (5, 1, 4), (6, 0, 5), (7, -1, 5)]
    crack_b = [(0, 0, 4), (1, -1, 5), (2, 0, 5), (3, 1, 4), (4, 0, 5), (5, -1, 4)]
    _add_wall_crack(grid, 44, 10, 36, crack_a)   # west wing upper crack
    _add_wall_crack(grid, 114, 10, 12, crack_b)  # west wing SE lower crack
    _add_wall_crack(grid, 204, 26, 28, crack_a)  # center bay right crack

    # ---- 2. Curved lavender-purple mansard fascia & roof deck (gz = 55..80) ----
    # Cross-section inset by height so the lip curves smoothly outward at gz=58..64
    # then curves smoothly inward up to the flat purple roof deck at gz=78..80!
    mansard_inset = {
        55: 2, 56: 1, 57: 0, 58: 0, 59: 0, 60: 0, 61: 0, 62: 0,
        63: 1, 64: 1, 65: 2, 66: 2, 67: 3, 68: 3, 69: 4, 70: 5,
        71: 6, 72: 7, 73: 8, 74: 9, 75: 10, 76: 11, 77: 12, 78: 13, 79: 14,
    }
    for gz in range(55, roof_top):
        ins = mansard_inset[gz]
        is_top_deck = gz >= 77
        for gy in range(8, M_GY):
            for gx in range(0, M_GX):
                if not _in_museum_footprint(gx, gy, inset=ins):
                    continue
                if not is_top_deck:
                    # Shell only below the top roof slab
                    inner_ins = ins + 3
                    if _in_museum_footprint(gx, gy, inset=inner_ins):
                        continue

                # Determine surface coloring for authentic 2D curved lavender rim
                if gz == 55:
                    col = 12  # dark violet overhang underside
                elif gz == 56:
                    col = 11 if (gx < 10 or gx >= M_GX - 10) else 12
                elif gz <= 62:
                    # Lower bulbous lavender fascia band
                    edge_turn = (
                        gx < ins + 3 or gx >= M_GX - ins - 3
                        or (126 <= gx < 130 and gy < 27)
                        or (222 <= gx < 226 and gy < 27)
                    )
                    if gz == 62:
                        col = 10  # sunlit pale lilac upper crease line
                    elif gz == 57:
                        col = 11 if edge_turn else 9
                    elif edge_turn:
                        col = 11 if (gx < ins + 2 or gx >= M_GX - ins - 2) else 9
                    else:
                        col = 10 if gz == 60 else 9
                elif gz <= 74:
                    # Upper curved violet-to-orchid mansard slope
                    d_s = _dist_to_south_edge(gx, gy)
                    if gz <= 65 and d_s <= ins + 3:
                        col = 10 if gz == 63 else 9
                    elif (125 <= gx < 130 and gy < 30) or (222 <= gx < 227 and gy < 30):
                        col = 11 if gz <= 68 else 7
                    elif gx < ins + 4 or gx >= M_GX - ins - 4:
                        col = 11 if (gx + gz) % 3 == 0 else 7
                    else:
                        col = 8 if h3(gx, gy, gz, 13) < 0.16 else 7
                else:
                    # Main purple roof terrace (gz=75..79)
                    seam = (gx in (127, 128, 223, 224)) or (gy in (68, 69))
                    if seam:
                        col = 14
                    else:
                        col = 8 if h3(gx, gy, gz, 17) < 0.12 else 7
                grid[(gx, gy, gz)] = col

    # ---- 3. Recessed dark navy slit vents along the lavender fascia (gz=58..60) ----
    # Exact positions sampled from the 2D art across West Wing, Center Bay, East Wing
    south_vents = [
        # (gx_start, gx_end, gy_face)
        # West wing (gy=8): 1 left, 2 center pair, 1 right
        (17, 22, 8), (54, 59, 8), (64, 69, 8), (105, 110, 8),
        # Center bay (gy=24): 2 left pair, 2 right pair
        (140, 145, 24), (150, 155, 24), (196, 201, 24), (206, 211, 24),
        # East wing (gy=8): 2 left, 2 right pair
        (241, 246, 8), (255, 260, 8), (313, 318, 8), (323, 328, 8),
    ]
    for vx0, vx1, gy_f in south_vents:
        for gx in range(vx0, vx1):
            for gz in range(58, 61):
                grid.pop((gx, gy_f, gz), None)
                grid[(gx, gy_f + 1, gz)] = 13
                if gz == 60:
                    grid[(gx, gy_f, gz)] = 11  # tiny violet shadow brow above vent

    # Subtle matching vents on east/west flank fascias for side views
    for gy_v in (38, 66, 94):
        for gz in range(58, 61):
            for gy in range(gy_v, gy_v + 5):
                grid.pop((0, gy, gz), None)
                grid[(1, gy, gz)] = 13
                grid.pop((M_GX - 1, gy, gz), None)
                grid[(M_GX - 2, gy, gz)] = 13

    # ---- 4. Sleek raised gallery roof pavilion / skylight strip (gz = 80..89) ----
    # Sits well back from the curved mansard lip, preserving the clean purple silhouette
    # while adding refined architectural depth from high angles and fully covering the
    # 64-px north plaza wall behind the museum.
    px0, px1 = 36, M_GX - 36   # 280 px wide, symmetric
    py0, py1 = 56, 114         # 58 px deep
    for gz in range(roof_top, crown_top):
        taper = max(0, gz - 84)
        for gy in range(py0 + taper, py1 - taper):
            for gx in range(px0 + taper, px1 - taper):
                edge = (gx in (px0 + taper, px1 - taper - 1) or
                        gy in (py0 + taper, py1 - taper - 1))
                top = gz == crown_top - 1
                if not (edge or top):
                    continue
                if top:
                    # Three clean longitudinal gallery skylight panels
                    in_bay = (
                        (52 <= gx < 112) or (144 <= gx < 208) or (240 <= gx < 300)
                    ) and (68 <= gy < 102)
                    if in_bay:
                        mullion = ((gx - 52) % 16 == 0) or (gy in (68, 85, 101))
                        if mullion:
                            col = 14
                        else:
                            col = 32 if (gx + gy) % 7 < 3 else 33
                    else:
                        col = 14 if (gx in (127, 128, 223, 224)) else 7
                elif gz == roof_top:
                    col = 12
                elif gz >= 85:
                    col = 10 if gy == py0 + taper else 9
                else:
                    col = 14 if (gx % 16 == 0) else 7
                grid[(gx, gy, gz)] = col

    # ---- 5. Entrance foyer, stone arch, open wooden door, mammoth sign, twin urns ----
    _add_museum_entrance(grid)
    _add_mammoth_sign(grid)
    _add_stone_urn(grid, 256, 4)
    _add_stone_urn(grid, 312, 4)

    # ---- 6. Split cleanly into West (224x128x92) and East (128x136x92) .vox arrays ----
    # West model: gx in [0, 224), gy in [8, 136) -> local vy = gy - 8 in [0, 128)
    w_sx, w_sy, w_sz = SPLIT_X, 128, M_GZ
    w_data = bytearray(w_sx * w_sy * w_sz)
    e_sx, e_sy, e_sz = M_GX - SPLIT_X, M_GY, M_GZ
    e_data = bytearray(e_sx * e_sy * e_sz)

    for (gx, gy, gz), col in grid.items():
        if not (0 <= gz < M_GZ):
            continue
        if gx < SPLIT_X:
            vy = gy - 8
            if 0 <= vy < w_sy:
                w_data[(gz * w_sy + vy) * w_sx + gx] = col
        else:
            vx = gx - SPLIT_X
            if 0 <= vx < e_sx and 0 <= gy < e_sy:
                e_data[(gz * e_sy + gy) * e_sx + vx] = col

    w_data = hollow_interior(w_sx, w_sy, w_sz, w_data)
    seat = entrances.indexed(e_data, e_sx, e_sy, MUSEUM_PALETTE)
    entrances.ajar(seat, 272 - SPLIT_X, 14, 24, 35, 14, entrances.TILES, arch=12)
    e_data = hollow_interior(e_sx, e_sy, e_sz, e_data)
    return (w_sx, w_sy, w_sz, w_data), (e_sx, e_sy, e_sz, e_data)


# ---------------------------------------------------------------------------
# 3. Green Industrial Dumpster (32x40x30, scale=1.0, symmetric N-S)
# ---------------------------------------------------------------------------

DUMPSTER_PALETTE = [
    (24, 65, 0),      # 1: deep olive shadow
    (46, 86, 0),      # 2: dark olive body
    (65, 106, 0),     # 3: mid olive steel
    (98, 131, 0),     # 4: sunlit olive steel
    (123, 148, 0),    # 5: olive rim highlight
    (41, 41, 41),     # 6: lid dark charcoal groove
    (68, 68, 68),     # 7: lid mid-dark rubber
    (90, 90, 90),     # 8: lid mid grey
    (123, 123, 123),  # 9: lid rib highlight
    (30, 32, 28),     # 10: steel hinge rod / wheel / interior pocket
]


def build_dumpster():
    """Build a 32x40x30 olive-green dumpster (high back east vx=31, slanted front west vx=0)."""
    sx, sy, sz = 32, 40, 30
    data = bytearray(sx * sy * sz)

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[(z * sy + y) * sx + x] = c

    # 1. Corner caster skids / feet (z=0..1)
    for x in (3, 4, 5, 6, 25, 26, 27, 28):
        for y in (3, 4, 5, 6, sy - 7, sy - 6, sy - 5, sy - 4):
            for z in (0, 1):
                put(x, y, z, 10)

    # 2. Slanted olive-green steel bin body (x=2..30, y=2..38, z=2..slope_z(x))
    # Back wall (east, x=30) rises to z=26; front wall (west, x=2) rises to z=18.
    def body_top_z(x):
        return int(round(18.0 + (x - 2) * (8.0 / 28.0)))

    for x in range(2, 31):
        z_top = body_top_z(x)
        for y in range(2, 38):
            for z in range(2, z_top + 1):
                on_wall = (x in (2, 3, 29, 30) or y in (2, 3, 36, 37) or z in (2, z_top))
                if not on_wall:
                    continue
                if z == z_top:
                    c = 5 if x >= 28 else 4  # bright rolled rim
                elif z == 2:
                    c = 1
                elif x <= 3:
                    # West-facing front wall (sunlit/mid green with horizontal rib seam)
                    c = 2 if z in (9, 10) else (4 if z >= z_top - 2 else 3)
                elif x >= 29:
                    # East back wall
                    c = 4 if z >= z_top - 3 else 2
                else:
                    # South (y=2..3) & North (y=36..37) end walls (symmetric N-S!)
                    rib = (x in (8, 24)) or (z == 14)
                    if z <= 4:
                        c = 1
                    elif rib:
                        c = 2
                    elif z >= z_top - 2:
                        c = 4
                    else:
                        c = 2 if h3(x, y, z, 23) < 0.2 else 3
                put(x, y, z, c)

    # Rolled overhanging lip rim around top edge of bin
    for x in range(1, 32):
        z_rim = body_top_z(min(max(x, 2), 30))
        for y in range(1, 39):
            if x in (1, 31) or y in (1, 38):
                put(x, y, z_rim, 4 if x >= 20 else 3)
                put(x, y, z_rim - 1, 2)

    # 3. Symmetrical forklift pocket sleeves on BOTH south (y=0..2) and north (y=37..39) ends
    for end_y, outer_y in ((1, 0), (38, 39)):
        for x in range(9, 23):
            for z in range(5, 13):
                border = (x in (9, 22) or z in (5, 12))
                put(x, end_y, z, 4 if z == 12 else (2 if z == 5 else 3))
                if border:
                    put(x, outer_y, z, 5 if z == 12 else (1 if z == 5 else 3))
                else:
                    # Hollow dark steel pocket opening
                    put(x, outer_y, z, 10 if x in (10, 21) or z == 11 else 1)

    # Front vertical corner bumper strip on south/north ends
    for y_bump in (1, 38):
        for z in range(4, 17):
            put(2, y_bump, z, 4 if z % 4 == 0 else 3)

    # 4. Steel hinge rod along top east back edge (x=30..31, y=2..38, z=27..28)
    for y in range(2, 38):
        put(30, y, 27, 10)
        put(31, y, 27, 10)
        if y in (5, 6, 17, 18, 21, 22, 33, 34):
            put(31, y, 28, 9)

    # 5. Twin hinged corrugated dark-grey plastic lids (south half y=2..19, north half y=21..38)
    # Slopes smoothly from z=28 at east hinge (x=30) down to z=20 at west lip (x=1)
    for lid_y0, lid_y1 in ((2, 19), (21, 38)):
        for x in range(1, 31):
            zf = 20.0 + (x - 1) * (8.0 / 29.0)
            z0 = int(round(zf))
            for y in range(lid_y0, lid_y1 + 1):
                edge = (x in (1, 2, 29, 30) or y in (lid_y0, lid_y1))
                # 5 crisp longitudinal ribs running E-W across each lid panel
                rel_y = y - lid_y0
                rib = (not edge) and (rel_y % 3 == 1) and (3 <= x <= 27)
                put(x, y, z0, 6 if edge else 7)
                if edge:
                    put(x, y, z0 + 1, 8 if x > 14 else 7)
                elif rib:
                    put(x, y, z0 + 1, 9)
                else:
                    put(x, y, z0 + 1, 6)
            # Front pull handle lip overhang at x=0
            for y in range(lid_y0 + 3, lid_y1 - 2):
                put(0, y, 19, 8)
                put(0, y, 20, 9)

    data = hollow_interior(sx, sy, sz, data)
    return sx, sy, sz, data


# ---------------------------------------------------------------------------
# 4. Red Street Directory Kiosk / Vending Stand (32x22x64 at scale=0.5 -> 16x11x32 px)
# ---------------------------------------------------------------------------

KIOSK_PALETTE = [
    # 1..6: Red cabinet and highlights.
    (255, 24, 57),    # 1: vivid red main
    (255, 74, 74),    # 2: bright coral-red highlight
    (172, 8, 16),     # 3: deep crimson shade
    (128, 6, 14),     # 4: dark recessed bezel / neck shadow
    (255, 148, 148),  # 5: salmon-pink accent trim
    (255, 189, 189),  # 6: pale pink top highlight stripe

    # 7..16: Illuminated West City directory map display panel
    (234, 236, 238),  # 7: display white-grey background
    (216, 218, 222),  # 8: display soft grey
    (184, 188, 194),  # 9: map road / text lines
    (123, 189, 65),   # 10: map park green bright
    (172, 213, 123),  # 11: map park green light
    (205, 238, 255),  # 12: map sky-blue plaza / water
    (188, 168, 224),  # 13: map purple building zone
    (138, 124, 196),  # 14: map deep purple icon
    (218, 160, 74),   # 15: map warm ochre icon
    (255, 92, 92),    # 16: glowing red indicator LED / "You Are Here" dot
]


def build_kiosk():
    """Build a 2x-detail (32x22x64, scale=0.5) red West City street directory kiosk."""
    sx, sy, sz = 32, 22, 64
    data = bytearray(sx * sy * sz)

    def put(x, y, z, c):
        if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
            data[(z * sy + y) * sx + x] = c

    # Helper for rounded rectangle mask in XY
    def in_rrect(x, y, x0, x1, y0, y1, r):
        if x < x0 or x >= x1 or y < y0 or y >= y1:
            return False
        dx = max(0, (x0 + r) - x, x - (x1 - 1 - r))
        dy = max(0, (y0 + r) - y, y - (y1 - 1 - r))
        return dx * dx + dy * dy <= r * r

    # 1. Flared rounded red pedestal base (z=0..10)
    for z in range(0, 10):
        # Taper smoothly from 32x20 at bottom up to 24x14 at z=9
        ins_x = 0 if z < 3 else (z - 2) // 2
        ins_y = 1 if z < 3 else 1 + (z - 2) // 2
        for y in range(0, sy):
            for x in range(0, sx):
                if not in_rrect(x, y, ins_x, sx - ins_x, ins_y, sy - ins_y, 3):
                    continue
                if z == 0:
                    c = 3
                elif z in (8, 9) and y < sy // 2:
                    c = 5 if x < sx - 6 else 2
                elif x <= ins_x + 2 and y < sy // 2 + 2:
                    c = 5 if z >= 5 else 2
                elif x >= sx - ins_x - 3 or y >= sy - ins_y - 3:
                    c = 3
                else:
                    c = 2 if (z in (2, 3) and y < 5) else 1
                put(x, y, z, c)

    # 2. Recessed dark crimson pedestal neck with 4 glowing red indicator buttons (z=10..18)
    for z in range(10, 18):
        for y in range(5, sy - 5):
            for x in range(7, sx - 7):
                c = 4 if (z in (10, 17) or x >= sx - 9 or y >= sy - 7) else 3
                put(x, y, z, c)
    # 4 bright red indicator dots / louvers across the front neck (y=4..5, z=12..14)
    for bx in (9, 13, 17, 21):
        for dx in (0, 1):
            for dz in (0, 1):
                put(bx + dx, 5, 12 + dz, 16)
                put(bx + dx, 4, 12 + dz, 2)

    # 3. Main sleek rounded red cabinet (z=18..64)
    for z in range(18, sz):
        # Subtle rounded dome top (z=59..63)
        top_ins = 0 if z < 60 else (1 if z < 62 else (2 if z == 62 else 4))
        for y in range(2 + top_ins, sy - 2 - top_ins):
            for x in range(1 + top_ins, sx - 1 - top_ins):
                if not in_rrect(x, y, 1 + top_ins, sx - 1 - top_ins,
                                2 + top_ins, sy - 2 - top_ins, 3):
                    continue
                # Front glass bezel cutout (x=6..26, z=24..52, y=2..4)
                if 6 <= x < 26 and 24 <= z < 52 and y < 5:
                    continue
                # Accent pale-pink horizontal highlight stripe at z=54..55
                if z in (54, 55):
                    c = 6 if y < 6 else (5 if x < sx - 4 else 2)
                elif z >= 56:
                    # Upper sleek hood
                    if z >= 62:
                        c = 2 if y < sy // 2 else 1
                    elif x <= 3:
                        c = 2
                    elif x >= sx - 4 or y >= sy - 4:
                        c = 3
                    else:
                        c = 2 if y < 5 else 1
                elif y >= sy - 4:
                    # Rear service panel with clean recessed door seam & cooling vents
                    seam = (x in (7, 24) and 24 <= z <= 50) or (z in (24, 50) and 7 <= x <= 24)
                    vent = (10 <= x <= 21) and (z in (28, 31, 34))
                    c = 4 if (seam or vent) else 3
                elif x <= 3 and y < sy // 2 + 2:
                    c = 2
                elif x >= sx - 4:
                    c = 3
                else:
                    c = 1
                put(x, y, z, c)

    # 4. Crisp crimson recessed frame lining around the display window (y=3..4)
    for z in range(23, 53):
        for x in range(5, 27):
            if 6 <= x < 26 and 24 <= z < 52:
                continue
            put(x, 3, z, 4 if (z == 52 or x == 5) else 3)
            put(x, 4, z, 4)

    # 5. Backlit West City directory map inside the recessed screen (y=5..6).
    for z in range(24, 52):
        for x in range(6, 26):
            # Subtle pale border around the screen glass
            if x in (6, 25) or z in (24, 51):
                c = 8
            # Top-right orange/gold & green landmark icon (z=45..50, x=19..24)
            elif 45 <= z <= 50 and 19 <= x <= 24:
                c = 15 if (z <= 48 and x <= 22) else 10
            # Top-center pale blue + green park strip (z=47..50, x=12..18)
            elif 47 <= z <= 50 and 12 <= x <= 18:
                c = 11 if z >= 49 else 12
            # Upper-left bright green park block (z=40..45, x=7..11)
            elif 40 <= z <= 45 and 7 <= x <= 11:
                c = 10 if (x + z) % 3 != 0 else 11
            # Upper-center purple building marker (z=42..45, x=13..18)
            elif 42 <= z <= 45 and 13 <= x <= 18:
                c = 14 if z == 43 else 13
            # Mid horizontal legend/directory band (z=35..39): red dot + grey text bars
            elif 35 <= z <= 39:
                if 8 <= x <= 10 and 36 <= z <= 38:
                    c = 16  # "You Are Here" red marker
                elif z == 37 and ((13 <= x <= 17) or (19 <= x <= 23)):
                    c = 9
                else:
                    c = 7
            # Lower sky-blue plaza / road band (z=32..34)
            elif 32 <= z <= 34:
                c = 12 if 9 <= x <= 21 else 7
            # Lower-left purple icon (z=29..32, x=9..12)
            elif 29 <= z <= 32 and 9 <= x <= 12:
                c = 14 if x >= 10 and z <= 31 else 13
            # Lower-right green park block (z=28..33, x=19..24)
            elif 28 <= z <= 33 and 19 <= x <= 24:
                c = 10 if 20 <= x <= 23 and 29 <= z <= 32 else 11
            # Bottom-left olive/gold icon (z=25..28, x=7..11)
            elif 25 <= z <= 28 and 7 <= x <= 11:
                c = 15 if (x in (8, 9) and z in (26, 27)) else 11
            # Bottom-center lavender building (z=25..28, x=13..17)
            elif 25 <= z <= 28 and 13 <= x <= 17:
                c = 13 if z >= 26 else 14
            # Bottom-right pale green (z=25..27, x=19..24)
            elif 25 <= z <= 27 and 19 <= x <= 24:
                c = 11
            else:
                c = 7 if (z + x) % 5 != 0 else 8
            put(x, 5, z, c)
            put(x, 6, z, 8)

    data = hollow_interior(sx, sy, sz, data)
    return sx, sy, sz, data


def main():
    (wsx, wsy, wsz, wdata), (esx, esy, esz, edata) = build_museum()
    c_w = write_vox("assets/models/west_city/west_city_museum_west.vox", wsx, wsy, wsz, wdata, MUSEUM_PALETTE)
    print(f"wrote assets/models/west_city/west_city_museum_west.vox: {wsx}x{wsy}x{wsz}, {c_w} voxels")

    c_e = write_vox("assets/models/west_city/west_city_museum_east.vox", esx, esy, esz, edata, MUSEUM_PALETTE + entrances.COLORS)
    print(f"wrote assets/models/west_city/west_city_museum_east.vox: {esx}x{esy}x{esz}, {c_e} voxels")

    dsx, dsy, dsz, ddata = build_dumpster()
    c_d = write_vox("assets/models/west_city/west_city_dumpster.vox", dsx, dsy, dsz, ddata, DUMPSTER_PALETTE)
    print(f"wrote assets/models/west_city/west_city_dumpster.vox: {dsx}x{dsy}x{dsz}, {c_d} voxels")

    ksx, ksy, ksz, kdata = build_kiosk()
    c_k = write_vox("assets/models/west_city/west_city_kiosk.vox", ksx, ksy, ksz, kdata, KIOSK_PALETTE)
    print(f"wrote assets/models/west_city/west_city_kiosk.vox: {ksx}x{ksy}x{ksz}, {c_k} voxels")


if __name__ == "__main__":
    main()
