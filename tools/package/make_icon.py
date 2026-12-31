#!/usr/bin/env python3
"""Generate the procedural voxel-diorama app icon (macOS .iconset and Windows .ico).

Draws an original sunlit isometric voxel island with no game artwork or trademarks.
"""

import argparse
import pathlib
import struct
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw


def _iso_poly(cx: float, cy: float, s: float, x: float, y: float, z: float) -> tuple[float, float]:
    sx = cx + (x - y) * s * 0.8660254
    sy = cy + (x + y) * s * 0.5 - z * s * 0.92
    return (sx, sy)


def _draw_voxel(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    s: float,
    x: float,
    y: float,
    z: float,
    top: tuple[int, int, int],
    left: tuple[int, int, int],
    right: tuple[int, int, int],
) -> None:
    p000 = _iso_poly(cx, cy, s, x, y, z)
    p100 = _iso_poly(cx, cy, s, x + 1, y, z)
    p010 = _iso_poly(cx, cy, s, x, y + 1, z)
    p110 = _iso_poly(cx, cy, s, x + 1, y + 1, z)
    p001 = _iso_poly(cx, cy, s, x, y, z + 1)
    p101 = _iso_poly(cx, cy, s, x + 1, y, z + 1)
    p011 = _iso_poly(cx, cy, s, x, y + 1, z + 1)
    p111 = _iso_poly(cx, cy, s, x + 1, y + 1, z + 1)
    _ = p000
    draw.polygon([p001, p101, p111, p011], fill=top)
    draw.polygon([p011, p111, p110, p010], fill=left)
    draw.polygon([p101, p111, p110, p100], fill=right)


def render_icon(size: int = 1024) -> Image.Image:
    """Render the master RGBA icon at `size` x `size` pixels."""
    w = size
    h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx + 0.5) / w
    ny = (yy + 0.5) / h

    # Rounded squircle mask (macOS standard ~9% inset margin).
    pad = 0.085
    half = 0.5 - pad
    rad = 0.19
    dx = np.maximum(np.abs(nx - 0.5) - (half - rad), 0.0)
    dy = np.maximum(np.abs(ny - 0.5) - (half - rad), 0.0)
    dist = np.sqrt(dx * dx + dy * dy) - rad
    alpha = np.clip(0.5 - dist * w, 0.0, 1.0)

    top_col = np.array([22.0, 44.0, 88.0], dtype=np.float32)
    mid_col = np.array([46.0, 96.0, 166.0], dtype=np.float32)
    bot_col = np.array([18.0, 28.0, 52.0], dtype=np.float32)
    t = np.clip((ny - pad) / (1.0 - 2.0 * pad), 0.0, 1.0)
    rgb = np.where(
        t[..., None] < 0.62,
        top_col + (mid_col - top_col) * (t[..., None] / 0.62),
        mid_col + (bot_col - mid_col) * ((t[..., None] - 0.62) / 0.38),
    )

    gx = (nx - 0.52) * 1.15
    gy = (ny - 0.36) * 1.15
    glow = np.exp(-(gx * gx + gy * gy) * 11.5)
    sun_col = np.array([255.0, 198.0, 96.0], dtype=np.float32)
    rgb = np.clip(rgb + sun_col * (glow[..., None] * 0.42), 0.0, 255.0)

    rim = np.clip(1.0 - np.abs(dist * w + 3.0) / 4.0, 0.0, 1.0) * (1.0 - ny * 0.55)
    rgb = np.clip(rgb + np.array([140.0, 175.0, 230.0]) * (rim[..., None] * 0.35), 0.0, 255.0)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = rgb.astype(np.uint8)
    rgba[..., 3] = (alpha * 255.0).astype(np.uint8)
    img = Image.fromarray(rgba, mode="RGBA")

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    cx = w * 0.50
    cy = h * 0.61
    unit = w * 0.058

    shadow_pts = [
        _iso_poly(cx, cy + unit * 1.65, unit * 1.05, -2.5, -2.5, -1.8),
        _iso_poly(cx, cy + unit * 1.65, unit * 1.05, 3.5, -2.5, -1.8),
        _iso_poly(cx, cy + unit * 1.65, unit * 1.05, 3.5, 3.5, -1.8),
        _iso_poly(cx, cy + unit * 1.65, unit * 1.05, -2.5, 3.5, -1.8),
    ]
    draw.polygon(shadow_pts, fill=(8, 14, 28, 110))

    palette = {
        "rock": ((136, 114, 96), (104, 84, 68), (82, 64, 52)),
        "cliff": ((196, 152, 92), (160, 118, 66), (126, 90, 48)),
        "grass": ((118, 206, 94), (154, 116, 68), (118, 86, 48)),
        "grass_hi": ((138, 224, 108), (164, 124, 72), (128, 92, 52)),
        "water": ((74, 186, 242), (48, 142, 208), (34, 110, 174)),
        "trunk": ((136, 88, 52), (106, 66, 38), (82, 50, 28)),
        "leaf": ((68, 174, 86), (48, 138, 66), (36, 108, 52)),
        "leaf_hi": ((96, 204, 104), (66, 158, 76), (48, 124, 60)),
        "beacon": ((252, 198, 74), (224, 152, 36), (186, 114, 24)),
    }

    voxels: list[tuple[int, int, int, str]] = []
    for x in range(-1, 2):
        for y in range(-1, 2):
            if abs(x) + abs(y) <= 2:
                voxels.append((x, y, -2, "rock"))
    for x in range(-2, 3):
        for y in range(-2, 3):
            if abs(x) == 2 and abs(y) == 2:
                continue
            voxels.append((x, y, -1, "rock"))

    for x in range(-2, 3):
        for y in range(-2, 3):
            if x == 0 and y >= 0:
                voxels.append((x, y, 0, "water"))
            else:
                voxels.append((x, y, 0, "grass"))

    voxels.append((0, 2, -1, "water"))

    for x in (-2, -1, 0):
        for y in (-2, -1):
            if x == 0 and y == -1:
                continue
            voxels.append((x, y, 1, "cliff"))
    for x in (-2, -1):
        for y in (-2, -1):
            voxels.append((x, y, 2, "grass_hi"))

    voxels.append((-2, -2, 3, "trunk"))
    for dx_t in (-1, 0, 1):
        for dy_t in (-1, 0, 1):
            if abs(dx_t) == 1 and abs(dy_t) == 1:
                continue
            voxels.append((-2 + dx_t, -2 + dy_t, 4, "leaf"))
    voxels.append((-2, -2, 5, "leaf_hi"))

    voxels.append((1, 1, 1, "beacon"))

    # Painter's order: back-to-front by (x + y), then bottom-to-top by z.
    voxels.sort(key=lambda v: (v[0] + v[1], v[2], v[0]))
    for x, y, z, mat in voxels:
        top_c, left_c, right_c = palette[mat]
        _draw_voxel(draw, cx, cy, unit, float(x), float(y), float(z), top_c, left_c, right_c)

    gx_p, gy_p = _iso_poly(cx, cy, unit, 1.5, 1.5, 2.55)
    r = unit * 0.28
    glint = [
        (gx_p, gy_p - r),
        (gx_p + r * 0.45, gy_p),
        (gx_p, gy_p + r),
        (gx_p - r * 0.45, gy_p),
    ]
    draw.polygon(glint, fill=(255, 244, 196, 235))

    out = Image.alpha_composite(img, overlay)
    r_ch, g_ch, b_ch, _ = out.split()
    out = Image.merge("RGBA", (r_ch, g_ch, b_ch, img.getchannel("A")))
    return out


def write_iconset(master: Image.Image, iconset_dir: pathlib.Path) -> None:
    iconset_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("icon_16x16.png", 16),
        ("icon_16x16@2x.png", 32),
        ("icon_32x32.png", 32),
        ("icon_32x32@2x.png", 64),
        ("icon_128x128.png", 128),
        ("icon_128x128@2x.png", 256),
        ("icon_256x256.png", 256),
        ("icon_256x256@2x.png", 512),
        ("icon_512x512.png", 512),
        ("icon_512x512@2x.png", 1024),
    ]
    for name, px in specs:
        resized = master.resize((px, px), Image.Resampling.LANCZOS)
        resized.save(iconset_dir / name, format="PNG")


def write_ico(master: Image.Image, ico_path: pathlib.Path) -> None:
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    blobs: list[tuple[int, bytes]] = []
    for px in sizes:
        buf = BytesIO()
        master.resize((px, px), Image.Resampling.LANCZOS).save(buf, format="PNG")
        blobs.append((px, buf.getvalue()))
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = bytearray()
    payload = bytearray()
    for px, data in blobs:
        dim = 0 if px >= 256 else px
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        payload += data
    ico_path.write_bytes(header + bytes(entries) + bytes(payload))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iconset", type=pathlib.Path, help="output macOS .iconset directory")
    parser.add_argument("--ico", type=pathlib.Path, help="output Windows .ico file")
    parser.add_argument("--png", type=pathlib.Path, help="optional 512px PNG preview")
    args = parser.parse_args()
    if not (args.iconset or args.ico or args.png):
        parser.error("pass at least one of --iconset, --ico, or --png")
    master = render_icon(1024)
    if args.iconset:
        write_iconset(master, args.iconset)
    if args.ico:
        write_ico(master, args.ico)
    if args.png:
        args.png.parent.mkdir(parents=True, exist_ok=True)
        master.resize((512, 512), Image.Resampling.LANCZOS).save(args.png, format="PNG")


if __name__ == "__main__":
    main()
