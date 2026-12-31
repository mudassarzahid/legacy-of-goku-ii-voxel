#!/usr/bin/env python3
"""Generate the reception lobby desk (area 6/2) in assets/models/interiors/lobby_desk.vox.

Top tones are pre-compensated for RgbGrid's 1.07x top-face lighting so the desk
matches the GBA tan palette.

Run from the repository root:
  python3 tools/assets/interiors/make_lobby_desk.py
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from voxlib import RgbGrid, write_vox  # noqa: E402

OUT = Path(__file__).resolve().parents[3] / "assets/models/interiors"

# Palette calibrated to the 2D tiles (top colours pre-scaled by 1/1.07 for RgbGrid).
TOP_HI = (207, 184, 168)      # -> (222, 197, 180) desktop rim and inlaid border line
TOP_MID = (192, 161, 138)     # -> (205, 172, 148) main warm tan desktop veneer
TOP_PLANK = (186, 155, 133)   # subtle longitudinal veneer plank variation
TAN_EDGE = (174, 140, 116)    # countertop rim moulding (z = 14)
WOOD_LT = (154, 126, 102)     # raised bevel / frieze top / shelf edge
WOOD_MID = (131, 106, 82)     # primary cabinet body wood (matches 2D front face)
WOOD_PANEL = (142, 116, 92)   # recessed wood panel interior
WOOD_STRIPE = (136, 111, 87)  # subtle vertical panel veneer grain
WOOD_DK = (98, 74, 65)        # horizontal dado reveal, shadow cove, plinth (matches 2D)
WOOD_DEEP = (76, 56, 48)      # toe-kick shadow and deep shelf/kneehole interior
BRASS = (218, 172, 74)        # drawer pulls on the clerk's side
PAPER_HI = (230, 222, 215)    # -> (246, 238, 230) lit west slope & ridge of folded card
PAPER_SHADE = (146, 146, 146) # -> (156, 156, 156) shaded east slope of folded card
FOLDER_WHITE = (224, 222, 218)
FOLDER_BLUE = (72, 122, 212)
FOLDER_PLUM = (146, 84, 196)
FOLDER_TAN = (188, 152, 114)


def build_lobby_desk():
    W, D, H = 32, 96, 16
    g = RgbGrid(W, D, 19)

    # 1. Core cabinet body (z = 0..13) with plinth, smooth upper frieze, and dado groove.
    def body_paint(x, y, z):
        if z <= 1:
            return WOOD_DEEP if z == 0 else WOOD_DK
        if z == 10:
            return WOOD_DK  # crisp horizontal dado reveal matching 2D front face
        if z == 13:
            return WOOD_DK  # shadow cove under the overhanging countertop
        return WOOD_MID

    g.box(0, W - 1, 0, D - 1, 0, H - 3, body_paint)

    # Physical 1-px shadow reveal directly under the countertop slab on all 4 sides.
    g.erase(0, 0, 1, D - 2, 13, 13)
    g.erase(W - 1, W - 1, 1, D - 2, 13, 13)
    g.erase(1, W - 2, 0, 0, 13, 13)
    g.erase(1, W - 2, D - 1, D - 1, 13, 13)
    g.box(1, W - 2, 1, D - 2, 13, 13, WOOD_DK)

    # Recessed toe-kick along the long west customer facade between corner stiles.
    g.erase(0, 0, 3, D - 4, 0, 1)
    g.box(1, 1, 3, D - 4, 0, 1, WOOD_DEEP)

    # 2. Recessed architectural wainscoting panels on south (y=0) and north (y=D-1) ends.
    for face_y, inner_y in ((0, 1), (D - 1, D - 2)):
        # Crisp lit top bevel on the upper frieze band (z = 11..12).
        g.box(1, W - 2, face_y, face_y, 12, 12, WOOD_LT)
        # Lower main wood panel (x = 4..27, z = 3..8) recessed 1 voxel inward.
        g.erase(4, W - 5, face_y, face_y, 3, 8)
        for z in range(3, 9):
            for x in range(4, W - 4):
                if z == 8 or x == 4:
                    c = WOOD_DK
                elif z == 3 or x == W - 5:
                    c = WOOD_LT
                else:
                    c = WOOD_STRIPE if (x % 4 == 0) else WOOD_PANEL
                g.set(x, inner_y, z, c)

    # 3. West lobby facade (x = 0): smooth upper frieze + 5 symmetrical wainscoting bays.
    g.box(0, 0, 1, D - 2, 12, 12, WOOD_LT)
    bays = ((5, 18), (23, 36), (41, 54), (59, 72), (77, 90))
    for y0, y1 in bays:
        # Lower recessed panel (z = 3..8) carved 1 voxel deep with beveled framing.
        g.erase(0, 0, y0, y1, 3, 8)
        for z in range(3, 9):
            for y in range(y0, y1 + 1):
                if z == 8 or y == y1:
                    c = WOOD_DK
                elif z == 3 or y == y0:
                    c = WOOD_LT
                else:
                    c = WOOD_STRIPE if ((y - y0) % 4 == 2) else WOOD_PANEL
                g.set(1, y, z, c)
        # Subtle vertical chamfer highlight on pilaster stiles between bays.
        g.box(0, 0, y0 - 1, y0 - 1, 2, 9, WOOD_LT)
    g.box(0, 0, 91, 91, 2, 9, WOOD_LT)

    # 4. East clerk side (x = W-1): end drawer banks, open binder shelves, center kneehole.
    g.box(W - 1, W - 1, 1, D - 2, 12, 12, WOOD_LT)
    # End bays (0 and 4): two stacked wood drawers with brass pulls.
    for y0, y1 in (bays[0], bays[4]):
        ym = (y0 + y1) // 2
        for z0, z1 in ((3, 7), (9, 12)):
            g.box(W - 1, W - 1, y0, y1, z0, z1, WOOD_PANEL)
            g.box(W - 1, W - 1, y0, y1, z0, z0, WOOD_DK)
            g.box(W - 1, W - 1, y0, y0, z0, z1, WOOD_DK)
            g.box(W - 1, W - 1, y1, y1, z0, z1, WOOD_DK)
            g.box(W - 1, W - 1, y0 + 1, y1 - 1, z1, z1, WOOD_LT)
            g.box(W - 1, W - 1, ym - 1, ym + 1, (z0 + z1) // 2, (z0 + z1) // 2, BRASS)

    # Shelf bays (1 and 3): recessed open clerk shelves with neatly stacked binders/folders.
    for idx, (y0, y1) in enumerate((bays[1], bays[3])):
        g.erase(W - 5, W - 1, y0, y1, 2, 12)
        g.box(W - 6, W - 6, y0, y1, 2, 12, WOOD_DEEP)
        g.box(W - 5, W - 1, y0, y1, 7, 7, WOOD_LT)  # middle shelf board
        g.box(W - 5, W - 1, y0, y1, 2, 2, WOOD_DK)  # lower shelf base
        spine_colors = (FOLDER_BLUE, FOLDER_WHITE, FOLDER_PLUM, FOLDER_TAN, FOLDER_BLUE, FOLDER_WHITE)
        for k, y in enumerate(range(y0 + 1, y1 - 1, 2)):
            c = spine_colors[(k + idx * 2) % len(spine_colors)]
            h_top = 5 if (k + idx) % 3 == 0 else 6
            g.box(W - 5, W - 2, y, y + 1, 3, h_top, c)
        g.box(W - 5, W - 2, y0 + 1, y0 + 6, 8, 9, FOLDER_WHITE)
        g.box(W - 5, W - 2, y0 + 2, y0 + 5, 10, 10, FOLDER_BLUE if idx == 0 else FOLDER_PLUM)
        g.box(W - 5, W - 2, y0 + 8, y1 - 1, 8, 10, FOLDER_TAN)
        g.box(W - 5, W - 2, y0 + 9, y1 - 2, 11, 11, FOLDER_WHITE)

    # Center bay (2): receptionist kneehole with shallow pencil drawer above.
    cy0, cy1 = bays[2]
    g.erase(W - 6, W - 1, cy0, cy1, 0, 9)
    g.box(W - 7, W - 7, cy0, cy1, 0, 9, WOOD_DEEP)
    g.box(W - 1, W - 1, cy0, cy1, 10, 12, WOOD_PANEL)
    g.box(W - 1, W - 1, cy0, cy1, 10, 10, WOOD_DK)
    g.box(W - 1, W - 1, cy0 + 1, cy1 - 1, 12, 12, WOOD_LT)
    cym = (cy0 + cy1) // 2
    g.box(W - 1, W - 1, cym - 1, cym + 1, 11, 11, BRASS)

    # 5. Countertop slab (z = 14..15) with exact 2D pale rim, inlaid border, and clean
    #    continuous longitudinal wood veneer planks (no interior T-junction cracks).
    def top_paint(x, y, z):
        if z == H - 2:
            if x in (0, W - 1) or y in (0, D - 1):
                return TAN_EDGE
            return WOOD_MID
        if x == 0 or y == 0 or x == W - 1 or y == D - 1:
            return TOP_HI
        if (x in (3, W - 4) and 3 <= y <= D - 4) or (y in (3, D - 4) and 3 <= x <= W - 4):
            return TOP_HI
        if 4 <= x <= W - 5 and 4 <= y <= D - 5 and ((x - 4) // 6) % 2 == 1:
            return TOP_PLANK
        return TOP_MID

    g.box(0, W - 1, 0, D - 1, H - 2, H - 1, top_paint)

    # 6. Standing A-frame folded white document / reception desk placard on top.
    # Exact 2D oblique footprint: x = 9..13 (ridge at x = 11), y = 56..61, z = 16..18.
    # Solid dark shadow core inside y = 57..60 prevents diagonal pinhole leaks while
    # leaving both south (y=56) and north (y=61) triangular tent arches hollow.
    g.box(10, 12, 57, 60, H, H, WOOD_DEEP)
    g.box(11, 11, 57, 60, H + 1, H + 1, WOOD_DEEP)
    for y in range(56, 62):
        g.set(9, y, H, PAPER_HI)
        g.set(10, y, H + 1, PAPER_HI)
        g.set(11, y, H + 2, PAPER_HI)
        g.set(12, y, H + 1, PAPER_SHADE)
        g.set(13, y, H, PAPER_SHADE)

    return g.done()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    path = str(OUT / "lobby_desk.vox")
    sx, sy, sz, data, pal = build_lobby_desk()
    n = write_vox(path, sx, sy, sz, data, pal)
    print(f"wrote {path} ({sx}x{sy}x{sz}, {n} voxels, {len(pal)} colours)")


if __name__ == "__main__":
    main()
