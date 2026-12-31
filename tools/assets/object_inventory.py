#!/usr/bin/env python3
"""Locate character-sized unmodeled structures and field sprites on every ROM map.

Uses the renderer's pack matches, walk bits, and height solve to emit candidate
groups (<ROM>.tsv) and static field sprites (<ROM>.sprites.tsv, unmodeled first).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
from model_catalog import pack_rows  # noqa: E402
import rom_sprites as rs  # noqa: E402


def components(cells):
    while cells:
        start = next(iter(cells))
        todo = [start]
        group = {}
        while todo:
            x, y = todo.pop()
            if (x, y) not in cells:
                continue
            group[x, y] = cells.pop((x, y))
            todo.extend(((x-1, y), (x+1, y), (x, y-1), (x, y+1)))
        yield group


def candidates(lines):
    maps = {}
    for line in lines:
        if line.startswith("[object] "):
            _, area, x, y, sig, stood, height, tree = line.split()
            maps.setdefault(area, {})[int(x), int(y)] = sig, int(stood), int(height), int(tree)
    for area, cells in maps.items():
        for group in components(cells):
            xs, ys = zip(*group)
            w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
            rise = max(val[2] for val in group.values())
            # 16x32 actor frame, including transparent padding and contact shadow.
            # Also keep narrow tall posts and long transverse objects.
            if max(w, h, rise) < 3 or (len(group) < 4 and rise < 3):
                continue
            x, y = min(group, key=lambda p: (p[1], p[0]))
            yield (area, x, y, group[x, y][0], min(xs), min(ys), w, h, rise,
                   len(group), sum(val[1] for val in group.values()), sum(val[3] for val in group.values()))


def scan(binary, rom, dest, assets):
    with tempfile.TemporaryDirectory() as tmp:
        catalog = Path(tmp) / 'maps.tsv'
        cmd = [binary, '--assets', assets, '--area-catalog', catalog, '--save', Path(tmp) / 'temp.sav', rom]
        proc = subprocess.run(cmd, check=True, env=dict(os.environ, LOG2V_OBJECT_INVENTORY='1'),
                              capture_output=True, text=True)
        rows = list(candidates(proc.stderr.splitlines()))
        with dest.with_suffix('.bindings.tsv').open('w', newline='') as f:
            writer = csv.writer(f, delimiter='\t', lineterminator='\n')
            writer.writerow(('area', 'foot_x', 'foot_y', 'anchor_signature'))
            for line in proc.stderr.splitlines():
                if line.startswith('[binding] '):
                    writer.writerow(line.split()[1:])
        with catalog.open() as f:
            maps = list(csv.DictReader(f, delimiter='\t'))
        print(rom.name, len(maps), 'catalog entries,', len(rows), 'candidate groups')
        with dest.open('w', newline='') as f:
            writer = csv.writer(f, delimiter='\t', lineterminator='\n')
            writer.writerow('area anchor_x anchor_y signature left top width depth rise cells standing tree_cells'.split())
            writer.writerows(rows)


def field_sprites(rom, dest, assets):
    """The still pictures of the cartridge's map tables against the pack's `sprite` lines."""
    data = rom.read_bytes()
    _, palette = rs.find_field_palette(data)
    models = {row[1]: row[2].get('model', '') for row in pack_rows(assets / 'pack.ini') if row[0] == 'sprite'}
    found = {}
    for piece in rs.find_static_prop_sprites(data):
        w, h = piece['w'], piece['h']
        rgba = rs.piece_rgba(piece, piece['data'], palette, bank=piece['bank'])
        ys, xs = np.nonzero(np.frombuffer(rgba, dtype=np.uint8).reshape(h, w, 4)[:, :, 3])
        if not len(xs):
            continue
        sig = f'{rs.signature(rgba, w, h):016x}'
        count = found.get(sig, (0, 0, 0))[2]
        found[sig] = int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1, count + 1
    # As tall as the player's figure, or as long as his frame.
    bare = [sig for sig, (w, h, _) in found.items() if sig not in models and (h >= 20 and w >= 14 or max(w, h) >= 32)]
    with dest.open('w', newline='') as f:
        writer = csv.writer(f, delimiter='\t', lineterminator='\n')
        writer.writerow(('signature', 'width', 'height', 'places', 'model'))
        for sig, size in sorted(found.items(), key=lambda t: (t[0] in models, -t[1][0] * t[1][1])):
            writer.writerow((sig, *size, models.get(sig, '')))
    print(rom.name, len(found), 'field sprites,', sum(sig in models for sig in found), 'with a model,',
          len(bare), 'character-sized without')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bin', type=Path, default=Path('build/log2v'))
    parser.add_argument('--out', type=Path, default=Path('probe-out/objects'))
    parser.add_argument('--assets', type=Path, default=Path('assets'))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor() as pool:
        scans = []
        for rom in sorted(Path('roms').glob('*.gba')):
            with rom.open('rb') as f:
                f.seek(0xAC)  # standard cartridge header game code
                code = f.read(4)
            if code in (b'ALFE', b'ALFP'):
                scans.append(pool.submit(scan, args.bin, rom, args.out / (code.decode() + '.tsv'), args.assets))
                scans.append(pool.submit(field_sprites, rom, args.out / (code.decode() + '.sprites.tsv'), args.assets))
        for job in scans:
            job.result()


if __name__ == '__main__':
    main()
