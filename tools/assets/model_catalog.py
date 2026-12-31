"""One Models entry per assembly, pose set or independent file."""
import argparse
import os
import re
import subprocess
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from lib.voxlib import model_info


FACING = {"south": 0, "north": 180, "east": 90, "west": -90}
_SECTION_RE = re.compile(r'^#\s*-+\s*(?:c\d+:[^:]+:|sprite fallback:\s*(?:[^:]+:)?|)?([a-z0-9_]+)\s*-+\s*$')


def model_field(name):
    return name in ('model', 'wall', 'frames') or name.startswith('cap_')


def pack_rows(path, visited=None, root=None, depth=0):
    if visited is None:
        visited = set()
    path = path.resolve()
    if depth > 4 or path in visited or not path.is_file():
        return
    visited.add(path)
    root = root or path.parent
    section = ''

    @lru_cache(maxsize=None)
    def relative(name):
        # Match AssetPack::resolve_asset for paths in included packs.
        local = path.parent / name
        resolved = os.path.abspath(local if local.is_file() else root / name)
        return Path(os.path.relpath(resolved, root)).as_posix()

    for line in path.read_text().splitlines():
        match = _SECTION_RE.match(line.strip())
        if match:
            section = match.group(1)
        fields = line.partition('#')[0].split()
        if len(fields) < 2:
            continue
        if fields[0] == 'include':
            yield from pack_rows(path.parent / fields[1], visited, root, depth+1)
        else:
            opts = dict(f.split('=', 1) for f in fields[1:] if '=' in f)
            for name, value in opts.items():
                if model_field(name):
                    opts[name] = ','.join(relative(m) for m in value.split(',') if m)
            if section:
                opts['_section'] = section
            yield fields[0], fields[1], opts


def _placement(kind, key, opts):
    # Exclusive claims depend on earlier props. Walk tests depend on the foot.
    if kind != 'prop' or 'model' not in opts or 'clear' not in opts or 'fragment' in opts or 'frames' in opts:
        return None
    if opts.get('exclusive', '0') != '0':
        return None
    anchors = frozenset([key.lower(), *filter(None, opts.get('alt', '').lower().split(','))])
    walk = opts.get('blocked', '0'), opts.get('open_back', '0')
    foot = opts.get('foot', '0,0') if walk != ('0', '0') else None
    return anchors, opts.get('confirm', '').lower(), opts.get('light', '0'), walk, foot


def _footprint(part):
    opts = part[2]
    boxes = (map(int, box.split(',')) for box in opts['clear'].split(';') if box)
    return sum((r-l+1)*(b-t+1) for l, t, r, b in boxes), -len(opts['model'])


def compositions(assets, rows=None):
    """Collapse only parts with the same placement rules everywhere they occur."""
    groups = defaultdict(list)
    uses = defaultdict(set)
    if rows is None:
        rows = pack_rows(assets / 'pack.ini')
    for kind, key, opts in rows:
        placement = _placement(kind, key, opts)
        if placement is not None:
            groups[placement].append((kind, key, opts))
        for name, value in opts.items():
            if model_field(name):
                for model in value.split(','):
                    uses[model].add(placement)

    # A building can have several equivalent anchors in different maps.
    # A repeated part at two distinct origins still contributes twice.
    layouts = defaultdict(list)
    for anchor, parts in groups.items():
        transforms = ('model', 'foot', 'origin', 'scale', 'facing')
        layout = tuple(sorted(tuple(o.get(k, '') for k in transforms) for _, _, o in parts))
        layouts[layout].append(anchor)
    for anchors in layouts.values():
        parts = groups[anchors[0]]
        members = list(dict.fromkeys(opts['model'] for _, _, opts in parts))
        placements = set(anchors)
        owned = [m for m in members if uses[m] == placements]
        if len(parts) < 2 or not owned or not all(m.startswith('models/') and (assets / m).is_file() for m in members):
            continue
        try:
            primary = max((p for p in parts if p[2]['model'] in owned), key=_footprint)[2]['model']
        except ValueError:
            continue  # An incomplete edit must not hide the rest of the catalog.
        owned.remove(primary)
        yield [primary, *owned], parts


@dataclass
class Entry:
    kind: str
    files: list[str]
    parts: tuple = ()
    shared: tuple = ()


def inventory(assets):
    return {Path(os.path.relpath(p, assets)).as_posix(): model_info(p)
            for p in (assets / 'models').rglob('*.vox') if p.is_file()}


def catalog(assets, rows=None, info=None):
    """Keys are stable review IDs. Only owned files redirect to that ID."""
    if rows is None:
        rows = list(pack_rows(assets / 'pack.ini'))
    if info is None:
        info = inventory(assets)
    masks = {m for m, data in info.items() if data and data[3] == 0}
    files = info.keys() - masks
    rows = [row for row in rows if row[2].get('model') not in masks]
    entries = {}
    remaining = files.copy()
    for owned, parts in compositions(assets, rows):
        shared = tuple(dict.fromkeys(o['model'] for _, _, o in parts if o['model'] not in owned))
        entries[owned[0]] = Entry('assembly', owned, tuple(parts), shared)
        remaining.difference_update(owned)

    # frames= lists successive poses, never simultaneous placements. A frame
    # used by another animation or as a separate model keeps its own row.
    sequences = set()
    uses = defaultdict(set)
    kinds = defaultdict(set)
    for kind, _, opts in rows:
        seq = None
        if kind == 'prop' and opts.get('frames') and 'model' in opts:
            seq = tuple(dict.fromkeys(opts['frames'].split(',')))
            sequences.add(seq)
        for key, value in opts.items():
            if model_field(key):
                for model in value.split(','):
                    uses[model].add(seq if seq and model in seq else None)
                    kinds[model].add(kind)
    for seq in sorted(sequences):
        if len(seq) > 1 and all(f in remaining and uses[f] == {seq} for f in seq):
            entries[seq[0]] = Entry('poses', list(seq))
            remaining.difference_update(seq)

    folders = defaultdict(list)
    for model in sorted(remaining):
        folders[model.rpartition('/')[0]].append(model)
    mixed = {f.rpartition('/')[0] for f in files - remaining}
    parents = {p.as_posix() for folder in folders.keys() | mixed for p in Path(folder).parents}
    for folder, members in folders.items():
        # Character generators dedicate one leaf folder to each character.
        # Other nested folders are categories and can contain unrelated props.
        if (folder.startswith('models/characters/') and folder not in parents
                and folder not in mixed
                and all(kinds[m] <= {'actor', 'sprite'} for m in members)):
            entries[folder] = Entry('poses', members)
        else:
            for model in members:
                entries[model] = Entry('model', [model])
    # The browser and Next unchecked both use this folders-first order.
    def order(name):
        return tuple((part.endswith('.vox'), part) for part in name.split('/'))

    return {name: entries[name] for name in sorted(entries, key=order)}


def write_placement(path, assets, relative, parts, default_facing='south'):
    with path.open('w') as stream:
        for _, _, opts in parts or [(None, None, {'model': relative, 'facing': default_facing})]:
            dx, dy = map(int, opts.get('foot', '0,0').split(','))
            x, y, z = map(float, opts.get('origin', '0,0,0').split(','))
            facing = opts.get('facing', 'south')
            print(assets / opts['model'], opts.get('scale', 1), FACING.get(facing, facing),
                  x + dx*8, y, z + dy*8, sep='\t', file=stream)


def check_orbits(assets, entries, executable):
    # Exercise the native model loader and camera, without needing a ROM.
    with tempfile.TemporaryDirectory() as temp:
        paths = []
        for entry in entries.values():
            for model in entry.files[:1] if entry.parts else entry.files:
                path = Path(temp) / (model + '.tsv')
                path.parent.mkdir(parents=True, exist_ok=True)
                write_placement(path, assets, model, entry.parts)
                paths.append(str(path))
        result = subprocess.run([executable, '--check-orbits'], text=True, capture_output=True,
                                input=''.join(path + '\n' for path in paths))
        if result.returncode:
            return result.stderr.replace(temp + '/', '').splitlines() or ['orbit check failed']
    return []


def drawn_by_code(assets, models):
    # The journal's marks stand for no sprite of the game, so no pack line can name them.
    code = ''.join(p.read_text() for p in (assets.parent / 'src' / 'render').glob('*.cpp'))
    return {m for m in models if m.startswith('models/items/') and f'"{Path(m).stem}"' in code}


def catalog_issues(assets, renderer=None):
    visited = set()
    rows = list(pack_rows(assets / 'pack.ini', visited))
    info = inventory(assets)
    entries = catalog(assets, rows, info)
    files = set(info)
    owners = Counter(f for entry in entries.values() for f in entry.files)
    issues = []
    for model, data in info.items():
        if not data or min(data[:3]) < 1 or max(data[:3]) > 256:
            issues.append(f'invalid or unsupported .vox model {model}')
        elif owners[model] != int(data[3] > 0):
            issues.append(f'{model} belongs to {owners[model]} Models entries ({data[3]} voxels)')
    referenced = {m for _, _, opts in rows for k, v in opts.items() if model_field(k) for m in v.split(',')}
    for name in sorted(files - referenced - drawn_by_code(assets, files)):
        issues.append(f'no binding in active asset pack for {name}')
    # Also validate references in inactive pack files, without counting
    # them as evidence that the game uses an otherwise orphaned model.
    for path in (assets / 'packs').rglob('*.ini'):
        for _, _, opts in pack_rows(path, visited, assets.resolve()):
            for key, value in opts.items():
                if model_field(key):
                    referenced.update(value.split(','))
    for name in sorted(referenced - files):
        if name and not (assets / name).is_file():
            issues.append(f'missing referenced asset {name}')
    for entity, entry in entries.items():
        if entry.kind == 'assembly':
            placed = {o['model'] for _, _, o in entry.parts}
            if placed != set(entry.files).union(entry.shared) or not placed <= files:
                issues.append(f'incomplete placements for {entity}')
    if renderer and not issues:
        issues.extend(check_orbits(assets, entries, renderer))
    return issues


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--renderer', type=Path, help='also check every orbit using this log2v executable')
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[2] / 'assets'
    if args.check or args.renderer:
        errors = catalog_issues(base, args.renderer)
        if errors:
            raise SystemExit('\n'.join(errors))
    else:
        for name, entry in catalog(base).items():
            print(entry.kind, name, *entry.files, *('+' + path for path in entry.shared), sep='\t')
