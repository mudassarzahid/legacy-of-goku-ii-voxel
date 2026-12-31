#!/usr/bin/env python3
"""Fast orthographic software preview of .vox models at any yaw and pitch.

Axes follow the renderer convention (+x east, +y north, +z up); yaw 0 looks north
from south and pitch 45 matches the game's oblique angle.

    python3 tools/assets/lib/vox_preview.py MODEL.vox ... --out sheet.png
        [--yaws 0,45,90,135,180,225,270,315] [--pitch 30] [--px 8]
"""
import argparse
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

# face normals in (x, y, z) and the four corners of each face of a unit cube
_FACES = [
    ((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
    ((-1, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]),
    ((0, 1, 0), [(0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)]),
    ((0, -1, 0), [(0, 0, 0), (0, 0, 1), (1, 0, 1), (1, 0, 0)]),
    ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
    ((0, 0, -1), [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)]),
]
_LIGHT = np.array([-0.35, -0.55, 0.76])
_LIGHT = _LIGHT / np.linalg.norm(_LIGHT)


def read_vox(path):
    """(col [z, y, x] uint8, rgb list of 256) from a MagicaVoxel file."""
    with open(path, "rb") as stream:
        data = stream.read()
    pos = 8
    size = None
    vox = None
    pal = None

    def walk(pos, end):
        nonlocal size, vox, pal
        while pos < end:
            cid = data[pos:pos + 4]
            n, m = struct.unpack("<II", data[pos + 4:pos + 12])
            body = data[pos + 12:pos + 12 + n]
            if cid == b"SIZE" and size is None:
                size = struct.unpack("<III", body[:12])
            elif cid == b"XYZI" and vox is None:
                cnt = struct.unpack("<I", body[:4])[0]
                vox = np.frombuffer(body[4:4 + 4 * cnt], dtype=np.uint8).reshape(-1, 4)
            elif cid == b"RGBA":
                # opaque colours stay (r, g, b); glass keeps its alpha as a fourth value
                pal = [tuple(body[4 * k:4 * k + (3 if body[4 * k + 3] in (0, 255) else 4)]) for k in range(256)]
            if m:
                walk(pos + 12 + n, pos + 12 + n + m)
            pos += 12 + n + m

    walk(pos, len(data))
    sx, sy, sz = size
    col = np.zeros((sz, sy, sx), dtype=np.uint8)
    col[vox[:, 2], vox[:, 1], vox[:, 0]] = vox[:, 3]
    # .vox palette entry k holds colour index k + 1
    rgb = [(0, 0, 0)] + (pal[:255] if pal else [(200, 200, 200)] * 255)
    return col, rgb


def _basis(yaw, pitch):
    y, p = math.radians(yaw), math.radians(pitch)
    fwd = np.array([-math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), -math.sin(p)])
    right = np.array([math.cos(y), math.sin(y), 0.0])
    up = np.cross(right, fwd)
    return fwd, right, up


def render(col, rgb, yaw=0.0, pitch=30.0, px=8, bg=(40, 46, 58), pivot=None, extent=None):
    """Render an orthographic face-shaded view centred on `pivot` (x, y) with half-size `extent`."""
    sz, sy, sx = col.shape
    fwd, right, up = _basis(yaw, pitch)
    if pivot is None:
        pivot = (sx / 2.0, sy / 2.0)
    if extent is None:
        extent = 0.5 * math.sqrt(sx * sx + sy * sy) + 0.5 * sz + 2
    w = h = int(2 * extent * px)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    clear = np.array([len(c) > 3 for c in rgb] + [False] * (256 - len(rgb)))[col] & (col != 0)
    occ = col != 0
    pad = np.pad(occ, 1)
    solid_pad = np.pad(occ & ~clear, 1)
    polys = []
    zc = sz / 2.0
    origin = np.array([pivot[0], pivot[1], zc])
    for (n, corners) in _FACES:
        nv = np.array(n, dtype=float)
        if nv @ fwd >= 0:
            continue
        nx, ny, nz = n
        beside = (slice(1 + nz, 1 + nz + sz), slice(1 + ny, 1 + ny + sy), slice(1 + nx, 1 + nx + sx))
        # an opaque face shows through glass; glass has no face against anything
        zs, ys, xs = np.nonzero(np.where(clear, ~pad[beside], occ & ~solid_pad[beside]))
        if not len(zs):
            continue
        shade = 0.58 + 0.42 * max(0.0, float(nv @ _LIGHT))
        base = np.stack([xs, ys, zs], axis=1).astype(float) - origin
        cs = np.array(corners, dtype=float)
        pts = base[:, None, :] + cs[None, :, :]
        u = pts @ right
        v = pts @ up
        depth = (base + 0.5) @ fwd
        for k in range(len(zs)):
            c = rgb[int(col[zs[k], ys[k], xs[k]])]
            cc = tuple(int(min(255, ch * shade)) for ch in c[:3]) + tuple(c[3:])
            poly = [(w / 2 + u[k, j] * px, h / 2 - v[k, j] * px) for j in range(4)]
            polys.append((depth[k], poly, cc))
    polys.sort(key=lambda t: -t[0])
    for _, poly, cc in polys:
        if len(cc) < 4:
            draw.polygon(poly, fill=cc)
            continue
        x0, y0 = (int(min(p[a] for p in poly)) for a in (0, 1))
        x1, y1 = (int(max(p[a] for p in poly)) + 2 for a in (0, 1))
        pane = Image.new("L", (x1 - x0, y1 - y0))
        ImageDraw.Draw(pane).polygon([(x - x0, y - y0) for x, y in poly], fill=cc[3])
        img.paste(cc[:3], (x0, y0, x1, y1), pane)
    return img


def sheet(images, labels=None, cols=None, bg=(24, 28, 36), label_h=14):
    """Grid of PIL images (rows of `cols`), each with an optional label."""
    cols = cols or len(images)
    rows = (len(images) + cols - 1) // cols
    tw = max(i.width for i in images)
    th = max(i.height for i in images)
    out = Image.new("RGB", (tw * cols, (th + label_h) * rows), bg)
    d = ImageDraw.Draw(out)
    for k, im in enumerate(images):
        r, c = divmod(k, cols)
        out.paste(im, (c * tw + (tw - im.width) // 2, r * (th + label_h) + label_h))
        if labels:
            d.text((c * tw + 4, r * (th + label_h) + 1), labels[k], fill=(240, 236, 200))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("models", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--yaws", default="0,45,90,135,180,225,270,315")
    ap.add_argument("--pitch", type=float, default=30.0)
    ap.add_argument("--px", type=int, default=8)
    args = ap.parse_args()
    yaws = [float(v) for v in args.yaws.split(",")]
    ims, labels = [], []
    for path in args.models:
        col, rgb = read_vox(path)
        for yw in yaws:
            ims.append(render(col, rgb, yw, args.pitch, args.px))
            labels.append(f"{os.path.basename(path)} y{yw:g} p{args.pitch:g}")
    sheet(ims, labels, cols=len(yaws)).save(args.out)
    print(args.out)


if __name__ == "__main__":
    sys.exit(main())
