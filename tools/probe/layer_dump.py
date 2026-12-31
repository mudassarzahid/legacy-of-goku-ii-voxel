#!/usr/bin/env python3
"""Render each GBA background layer from a probe dump (vram.bin, pal.bin, scene.txt) to PNG.

Usage:
    layer_dump.py <probe-run-dir> [--frame N] [--out DIR]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image


def parse_scene(path: Path) -> list[dict]:
    """Parse the probe's scene.txt into one record per sampled frame."""
    frames: list[dict] = []
    current: dict | None = None
    for line in path.read_text().splitlines():
        m = re.match(r"frame=(\d+) dispcnt=0x([0-9A-Fa-f]+)", line)
        if m:
            current = {"frame": int(m.group(1)), "dispcnt": int(m.group(2), 16), "bg": []}
            frames.append(current)
            continue
        m = re.match(
            r"\s+bg(\d) cnt=0x([0-9A-Fa-f]+) prio=(\d) char=(\d) .* screen=(\d+) "
            r"\(0x([0-9A-Fa-f]+)\) 256=(\d) size=(\d) hofs=(\d+) vofs=(\d+)",
            line,
        )
        if m and current is not None:
            current["bg"].append(
                {
                    "bg": int(m.group(1)),
                    "cnt": int(m.group(2), 16),
                    "screen_base": int(m.group(6), 16) - 0x06000000,
                    "color256": int(m.group(7)),
                    "hofs": int(m.group(9)),
                    "vofs": int(m.group(10)),
                }
            )
    return frames


def u16(data: bytes, off: int) -> int:
    return data[off] | (data[off + 1] << 8)


def rgb555(c: int) -> tuple[int, int, int]:
    r = (c & 0x1F) * 255 // 31
    g = ((c >> 5) & 0x1F) * 255 // 31
    b = ((c >> 10) & 0x1F) * 255 // 31
    return r, g, b


def render_layer(vram: bytes, pal: bytes, layer: dict, width=256, height=256) -> Image.Image:
    img = Image.new("RGB", (width, height))
    px = img.load()
    base = layer["screen_base"]
    color256 = layer["color256"]
    for ty in range(height // 8):
        for tx in range(width // 8):
            entry = u16(vram, base + (ty * 32 + tx) * 2)
            tile = entry & 0x3FF
            hflip = (entry >> 10) & 1
            vflip = (entry >> 11) & 1
            bank = (entry >> 12) & 0xF
            for py in range(8):
                sy = py ^ (7 if vflip else 0)
                for pxi in range(8):
                    sx = pxi ^ (7 if hflip else 0)
                    if color256:
                        idx = vram[tile * 64 + sy * 8 + sx]
                    else:
                        byte = vram[tile * 32 + sy * 4 + (sx >> 1)]
                        idx = (byte >> 4) if (sx & 1) else (byte & 0xF)
                        idx |= bank << 4
                    if idx == 0:
                        px[tx * 8 + pxi, ty * 8 + py] = (0, 0, 0)
                    else:
                        c = u16(pal, idx * 2)
                        px[tx * 8 + pxi, ty * 8 + py] = rgb555(c)
    return img


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--frame", type=int, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--view", action="store_true", help="crop to the 240x160 viewport")
    args = ap.parse_args()

    frames = parse_scene(args.run / "scene.txt")
    if not frames:
        raise SystemExit("scene.txt had no frames")
    if args.frame is None:
        frame = frames[-1]
    else:
        frame = min(frames, key=lambda f: abs(f["frame"] - args.frame))

    # Prefer per-frame dumps; fall back to final vram.bin/pal.bin if missing.
    stamp = f"{frame['frame']:06d}"
    vram_path = args.run / f"vram_{stamp}.bin"
    pal_path = args.run / f"pal_{stamp}.bin"
    if not vram_path.exists():
        vram_path = args.run / "vram.bin"
        print(f"note: {stamp} dump missing, using final vram.bin", file=sys.stderr)
    if not pal_path.exists():
        pal_path = args.run / "pal.bin"
    vram = vram_path.read_bytes()
    pal = pal_path.read_bytes()
    out = args.out or args.run

    print(f"frame={frame['frame']} dispcnt=0x{frame['dispcnt']:04X} layers={len(frame['bg'])}")
    for layer in frame["bg"]:
        img = render_layer(vram, pal, layer)
        hofs, vofs = layer["hofs"] & 0xFF, layer["vofs"] & 0xFF
        if args.view:
            full = img
            img = Image.new("RGB", (240, 160), (0, 0, 0))
            for ox in range(-1, 2):
                for oy in range(-1, 2):
                    dx, dy = hofs + ox * 256, vofs + oy * 256
                    if dx + 256 <= 0 or dy + 256 <= 0 or dx >= 240 or dy >= 160:
                        continue
                    img.paste(full, (dx, dy))
        name = out / f"bg{layer['bg']}_{frame['frame']:06d}.png"
        img.save(name)
        print(
            f"  bg{layer['bg']}: prio={layer['cnt'] & 3} 256={layer['color256']} "
            f"scroll=({layer['hofs']},{layer['vofs']}) view=({hofs},{vofs}) -> {name.name}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
