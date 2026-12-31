#!/usr/bin/env python3
"""Render a local 2D reference and an orbit view of a voxel model."""
import argparse
import math
import re
import subprocess
import tempfile
from pathlib import Path
import sys

from lib.voxlib import model_info
from model_catalog import FACING, catalog, model_field, pack_rows, write_placement
from PIL import Image, ImageChops, ImageDraw, ImageFont, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import rom_sprites as rs  # noqa: E402
from vox_preview import read_vox, render  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BG = (40, 46, 58)

# Primary CharacterDef animation indices for a pose stem, so shared .vox frames
# (e.g. transform_1 reused inside Instant Transmission) pick their canonical anim.
_PRIMARY_ANIMS = {
    'idle': {0},
    'walk': {1},
    'remote_idle': {0},
    'bloated': {0},
    'idle_east': {0},
    'idle_west': {0},
    'hold_idle': {0},
    'idle_side': {0},
    'idle_side_e': {0},
    'idle_back': {0},
    'idle_m': {0},
    'idle_e': {0},
    'idle_n': {0},
    'idle_w': {0},
    'remote_walk': {1},
    'glide': {1},
    'hold_walk': {1},
    'hover': {1},
    'fly_side': {1},
    'fly_side_e': {1},
    'bazooka_walk': {1},
    'march': {1},
    'stride': {1},
    'walk_east': {1},
    'leap': {1},
    'fall': {3},
    'stagger': {2, 3},
    'fall_m': {2, 3},
    'flinch_e': {2, 3},
    'alert': {4},
    'over_l': {6},
    'over_r': {7},
    'swing': {6},
    'cross': {6},
    'jab': {7},
    'hurt': {2},
    'flinch': {2},
    'hurt_n': {2},
    'recover': {2},
    'stagger_m': {2},
    'flinch_l': {2},
    'flinch_r': {2},
    'recoil': {2},
    'recoil_east': {2},
    'reel': {2},
    'hurt_back': {2},
    'hurt_east': {2},
    'hurt_m': {2},
    'hurt_side': {2},
    'hurt_side_e': {2},
    'hurt_side_m': {2},
    'hurt_west': {2},
    'hurt_e': {2},
    'hurt_front': {2},
    'hurt_w': {2},
    'hurt_1_side': {2},
    'hurt_north': {2},
    'ko': {3},
    'stumble': {3},
    'ko_m': {3},
    'faint_l': {3},
    'faint_r': {3},
    'ko_e': {3},
    'ko_east': {3},
    'ko_l': {3},
    'ko_r': {3},
    'exert': {4},
    'talk': {4, 10},
    'talk_gesture': {10},
    'absorb': {10},
    'wave': {4},
    'cheer': {4, 11},
    'startled': {4},
    'arms_crossed': {4},
    'cheer_n': {4},
    'cheer_back': {4},
    'cheer_side': {4},
    'cheer_side_e': {4},
    'hold_startled': {4},
    'hold_startled_back': {4},
    'hold_startled_side': {4},
    'startled_back': {4},
    'startled_side': {4},
    'cry': {4},
    'startled_e': {4},
    'startled_n': {4},
    'startled_w': {4},
    'ki_blast': {5},
    'cast': {5},
    'fire': {5},
    'palm': {5},
    'raise': {5},
    'reach': {5},
    'skyward': {5},
    'blaster': {5},
    'blaster_e': {5},
    'blaster_n': {5},
    'blaster_w': {5},
    'ki_blast_east': {5},
    'ki_blast_north': {5},
    'ki_blast_south': {5},
    'ki_east': {5},
    'ki_high': {5},
    'ki_up': {5},
    'cast_east': {5},
    'cast_up': {5},
    'punch_r': {6},
    'sweep': {6, 18},
    'overhead': {6, 7, 16},
    'hook': {6, 7},
    'slash': {6, 7},
    'slash_e': {6, 7},
    'cross_east': {6, 7},
    'slash_r': {6},
    'slash_l': {7},
    'overhead_r': {6},
    'overhead_l': {7},
    'roundhouse': {8},
    'high_kick': {8},
    'bite': {6},
    'lunge': {6},
    'roar': {6},
    'charge': {6, 18},
    'sting': {6},
    'strike': {6},
    'dive': {6},
    'swoop': {6},
    'chop': {6},
    'rise_r': {6},
    'swipe_r': {6},
    'chop_m': {6},
    'punch_east_r': {6},
    'punch_side_r': {6},
    'slash_east': {6},
    'swipe': {6},
    'swipe_e': {6},
    'chop_l': {6},
    'chop_r': {6},
    'bazooka_aim': {6},
    'bazooka_fire': {6},
    'cleave_r': {6},
    'exhaust': {6},
    'rake_l': {6},
    'rake_r': {6},
    'stab': {6},
    'stab_e': {6},
    'charge_back': {6},
    'charge_front': {6},
    'flask': {6},
    'lunge_back': {6},
    'lunge_east': {6},
    'lunge_front': {6},
    'sting_back': {6},
    'sting_front': {6},
    'sting_side': {6},
    'strike_back': {6},
    'strike_front': {6},
    'swoop_e': {6},
    'swoop_n': {6},
    'swoop_w': {6},
    'dive_e': {6},
    'dive_w': {6},
    'roar_side': {6},
    'roar_west': {6},
    'punch_l': {7},
    'rise_l': {7},
    'swipe_l': {7},
    'jab_east': {7},
    'punch_east_l': {7},
    'punch_side_l': {7},
    'cleave_l': {7},
    'low_kick': {7},
    'side_kick_e': {7},
    'kick': {8},
    'side_kick': {8},
    'axe_kick': {8},
    'roundhouse_east': {8},
    'side_kick_east': {8},
    'crescent': {8},
    'high_kick_e': {8},
    'high_kick_east': {8},
    'thrust_l': {8},
    'thrust_r': {8},
    'throw': {8},
    'throw_back': {8},
    'throw_side': {8},
    'throw_side_e': {8},
    'throw_side_m': {8},
    'transform': {9, 21},
    'fly': {12},
    'fly_back': {12},
    'fly_front': {12},
    'rise': {12},
    'run': {13, 20},
    'crouch': {3, 10, 14, 16},
    'stretch': {14},
    'fidget': {14},
    'arms_crossed_meditate': {14},
    'it_warp': {16},
    'smash': {16},
    'spin': {16},
    'bigbang': {18},
    'regen': {19},
    'cape_on': {21},
    'kame_charge': {18},
    'beam': {18},
    'lift': {18},
    'sky': {18},
    'thrust': {18},
    'kame': {18},
    'kame_east': {18},
    'kame_north': {18},
    'kame_south': {18},
    'land': {18},
    'masenko_charge': {18, 19},
    'solar_flare': {19},
    'lash': {19},
    'snap': {19},
    'tail_finish': {19},
    'tail_rise': {19},
    'tail_sting': {19},
    'whip_l': {19},
    'whip_r': {19},
    'sword': {16, 18, 6},
    'ki_charge': {14, 18, 16},
    'jump_kick': {16},
    'change': {9},
    'ki_side': {5, 6},
    'ki_side_m': {5, 6},
    'palm_e': {5, 6},
    'victory': {11},
    'run_m': {13},
    'climb_ne': {20},
    'climb_nw': {20},
    'climb_se': {20},
    'climb_sw': {20},
    'idle_side_east': {0, 2},
    'fly_e': {1, 6},
    'fly_n': {1, 6},
    'fly_w': {1, 6},
    'walk_alt': {1, 6},
    'walk_front': {1, 6},
    'walk_back': {1, 2, 6},
    'hold': {22, 7},
    'sweat_east': {15},
    'sweat_north': {15},
    'sweat_south': {15},
    'sweat_west': {15},
}

def model_bindings(models, rows=None):
    result = {model: [] for model in models}
    matching_cliff = set()
    alternates = {}
    if rows is None:
        rows = pack_rows(ROOT / 'assets/pack.ini')
    for kind, key, opts in rows:
        if kind == 'cliff_tiles':
            for model in matching_cliff:
                result[model].append((kind, key, opts))
            continue
        paths = {model for name, value in opts.items()
                 if model_field(name) and name != 'frames'
                 for model in value.split(',')}
        for frame in opts.get('frames', '').split(','):
            if frame in result:
                alternates[frame] = (kind, key, dict(opts, model=frame))
        matches = paths.intersection(result)
        if kind == 'cliff':
            matching_cliff = matches
        for model in matches:
            result[model].append((kind, key, opts))
    for frame, entry in alternates.items():
        if not result[frame]:
            result[frame].append(entry)
    return result


def bindings(model):
    return model_bindings([model])[model]


class SpriteSource:
    """Share cartridge discovery across every frame of the selected entity."""

    def __init__(self, path):
        self.rom = path.read_bytes() if path is not None and path.is_file() else None
        self.palette = rs.find_field_palette(self.rom)[1] if self.rom else None
        self.characters = None
        self.static_props = None
        self.sprites = None

    def _ensure_characters(self):
        if self.characters is None:
            self.characters = {c['cid']: c for c in rs.find_character_table(self.rom)}

    def actor(self, key):
        if self.palette is None:
            return None
        self._ensure_characters()
        cid, anim, direction, frame = map(int, key.split(':'))
        try:
            char = self.characters[cid]
            piece = char['anims'][anim][direction][frame]
        except (KeyError, IndexError):
            return None
        rgba = rs.piece_rgba(piece, piece['data'], self.palette, lut=char['lut'])
        image = Image.frombytes('RGBA', (piece['w'], piece['h']), rgba)
        return image if image.getbbox() else None

    def _index_piece(self, table, piece, lut=None):
        rgba = rs.piece_rgba(piece, piece['data'], self.palette, bank=piece.get('bank', 0), lut=lut)
        sig = f"{rs.signature(rgba, piece['w'], piece['h']):016x}"
        table.setdefault(sig, (rgba, piece['w'], piece['h']))

    def sprite_one(self, sig):
        if self.palette is None:
            return None
        # Check per-area static field props first: fast and covers world/interior prop sprites.
        if self.static_props is None:
            self.static_props = {}
            for piece in rs.find_static_prop_sprites(self.rom):
                self._index_piece(self.static_props, piece)
        hit = self.static_props.get(sig)
        if hit is not None:
            rgba, w, h = hit
            return Image.frombytes('RGBA', (w, h), rgba), 'ROM prop sprite'
        if self.sprites is None:
            self.sprites = {}
            sets = rs.find_sets(self.rom, min_pieces=1)
            for run in sets + rs.find_raw_piece_tables(self.rom, normal_sets=sets):
                for piece in run:
                    self._index_piece(self.sprites, piece)
            self._ensure_characters()
            for char in self.characters.values():
                if char['lut'] is None:
                    continue
                for dirs in char['anims'].values():
                    for pieces in dirs:
                        for piece in pieces:
                            self._index_piece(self.sprites, piece, lut=char['lut'])
        hit = self.sprites.get(sig)
        if hit is not None:
            rgba, w, h = hit
            return Image.frombytes('RGBA', (w, h), rgba), 'ROM sprite frame'
        return None


def _pose_primary_anims(model):
    stem = Path(model).stem
    base = re.sub(r'_\d+$', '', stem)
    if base in _PRIMARY_ANIMS:
        return _PRIMARY_ANIMS[base]
    prefix = base.split('_', 1)[0]
    return _PRIMARY_ANIMS.get(prefix)


def sprite_reference(model, entries, dump_dirs, source):
    candidates = [(kind, key, opts) for kind, key, opts in entries if kind in ('sprite', 'actor')]
    if not candidates:
        return None
    entity = Path(model).parent.name
    primary = _pose_primary_anims(model)

    def rank(entry):
        kind, key, opts = entry
        facing = opts.get('facing', 'south')
        facing_rank = 0 if facing == 'south' else (1 if facing in FACING else 2)
        owner_rank = 0 if opts.get('_section') == entity else 1
        anim_rank = 0
        if primary is not None:
            anim_rank = 0 if (kind == 'actor' and int(key.split(':')[1]) in primary) else 1
        kind_rank = 0 if kind == 'actor' else 1
        return (owner_rank, anim_rank, facing_rank, kind_rank)

    candidates.sort(key=rank)
    for kind, key, opts in candidates:
        facing = opts.get('facing', 'south')
        if kind == 'actor':
            image = source.actor(key)
            if image is not None:
                return image, 'ROM actor frame', facing
        else:
            hit = source.sprite_one(key)
            if hit is not None:
                return hit[0], hit[1], facing
            for folder in dump_dirs:
                path = folder / 'sprites' / (key + '.png')
                if path.is_file():
                    return Image.open(path).convert('RGBA'), 'Captured sprite', facing
    return None


def _prop_bounds(opts):
    boxes = [tuple(map(int, box.split(','))) for box in opts['clear'].split(';')]
    if 'clear_wall' in opts:
        boxes.extend(tuple(map(int, box.split(','))) for box in opts['clear_wall'].split(';'))
    dx, dy = map(int, opts.get('foot', '0,0').split(','))
    left, top = min(b[0] for b in boxes) + dx, min(b[1] for b in boxes) + dy
    right, bottom = max(b[2] for b in boxes) + dx, max(b[3] for b in boxes) + dy
    # Light stamps tile next to one another. Only their cleared pixels
    # belong to this segment, even when the mesh extends into a neighbour.
    if opts.get('light', '0') != '0':
        return left, top, right, bottom
    # Clear masks can stop at an edge or only erase the base. Allow the
    # silhouette above it (the cabin roof runs to the edge of the ROM map).
    path = ROOT / 'assets' / opts.get('model', '')
    info = model_info(path) if path.is_file() else None
    if info:
        width, depth, height, _ = info
        scale = float(opts.get('scale', 1))
        x, y, z = map(float, opts.get('origin', '0,0,0').split(','))
        facing = opts.get('facing', 'south')
        angle = math.radians(float(FACING.get(facing, facing)))
        half_w = (abs(math.cos(angle))*width + abs(math.sin(angle))*depth)*scale/2
        half_d = (abs(math.cos(angle))*depth + abs(math.sin(angle))*width)*scale/2
        left = min(left, dx + math.floor((x-half_w)/8))
        right = max(right, dx + math.ceil((x+half_w)/8)-1)
        top = min(top, dy + math.floor((z-y-height*scale-half_d)/8))
        bottom = max(bottom, dy + math.ceil((z-y+half_d)/8)-1)
    margin = int(path.is_file())
    return left-margin, top-margin, right+margin, bottom+margin


def reference_entries(parts):
    # A shared anchor must produce a single query, or the first small piece
    # with complete coverage can win over the rest of the building.
    boxes = [_prop_bounds(opts) for _, _, opts in parts]
    bounds = [fn(b[i] for b in boxes) for i, fn in enumerate((min, min, max, max))]
    kind, key, opts = parts[0]
    query = {k: opts[k] for k in ('confirm', 'alt', 'light') if k in opts}
    query['clear'] = ','.join(map(str, bounds))
    return [(kind, key, query)]


def rom_bg_reference(entries, executable, rom_path):
    """Search full cartridge maps using pack anchors, including unseen areas."""
    queries = []
    context_queries = []

    def add(anchors, box, minimum, label, facing='south', context=False, prefix=()):
        fields = [*prefix, minimum, *box]
        for sig, x, y in anchors:
            fields.extend((sig, x, y))
        target = context_queries if context else queries
        target.append((' '.join(map(str, fields)), label, facing))

    for kind, key, opts in entries:
        if kind == 'prop' and 'clear' in opts:
            bounds = _prop_bounds(opts)
            anchors = [(key, 0, 0)]
            if 'confirm' in opts:
                sig, offset = opts['confirm'].split('@')
                cx, cy = map(int, offset.split(','))
                anchors.append((sig, cx, cy))
            label = 'ROM BG anchor' if bounds[:2] == bounds[2:] else 'ROM BG footprint'
            frames = opts.get('frames', '').split(',')
            frame = frames.index(opts['model']) if opts.get('model') in frames else 0
            light = opts.get('light', '0') != '0'
            prefix = ('light' if light else 'frame', frame) if light or frame else ()
            for sig in [key, *filter(None, opts.get('alt', '').split(','))]:
                anchors[0] = (sig, 0, 0)
                add(anchors, bounds, len(anchors), label, opts.get('facing', 'south'), prefix=prefix)
        elif kind == 'forest':
            anchors = []
            for token in key.split(';'):
                sig, offset = token.split('@')
                x, y = map(int, offset.split(','))
                anchors.append((sig, x, y))
            bounds = (min(a[1] for a in anchors), min(a[2] for a in anchors),
                      max(a[1] for a in anchors), max(a[2] for a in anchors))
            add(anchors, bounds, int(opts.get('min_votes', 2)), 'ROM forest footprint')
        elif kind in ('tree', 'cliff_tiles'):
            for sig in key.split(','):
                # These bindings identify individual tiles, so show their surrounding art.
                add([(sig, 0, 0)], (-2, -3, 2, 3), 1,
                    'ROM tree context' if kind == 'tree' else 'ROM cliff context', context=True)
    if not executable.is_file() or rom_path is None:
        return None
    # Prefer a complete prop or forest footprint to a single anchor's context.
    with tempfile.TemporaryDirectory() as temp_dir:
        output = Path(temp_dir) / 'art.png'
        for group in (queries, context_queries):
            if not group:
                continue
            command = [str(executable), '--rom', str(rom_path), '--capture', str(output)]
            for query, _, _ in group:
                command.extend(('--asset-art', query))
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            if result.returncode or not output.is_file():
                continue
            index, area = result.stdout.strip().splitlines()[-1].split()
            _, label, facing = group[int(index)]
            return Image.open(output).convert('RGBA'), f'{label} ({area})', facing
    return None


def tile_image(folder, token):
    path = folder / 'tiles' / (token[:16] + '.png')
    if not path.is_file():
        return None
    im = Image.open(path).convert('RGBA')
    if 'h' in token[16:]:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if 'v' in token[16:]:
        im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return im


def prop_reference(entries, dump_dirs):
    """Reassemble captured BG cells around a verified anchor and confirm tile."""
    props = [(key, opts) for kind, key, opts in entries if kind == 'prop' and 'clear' in opts]
    best = None
    for folder in dump_dirs:
        path = folder / 'cells.tsv'
        if not path.is_file():
            continue
        content = path.read_text()
        relevant = [(key, opts) for key, opts in props if key in content]
        if not relevant:
            continue
        cells = {}
        for line in content.splitlines():
            if not line.startswith('#'):
                x, y, _, *layers = line.split('\t')
                cells[int(x), int(y)] = layers
        for key, opts in relevant:
            x0, y0, x1, y1 = _prop_bounds(opts)
            for (x, y), layers in cells.items():
                if not any(t.startswith(key) for t in layers):
                    continue
                if 'confirm' in opts:
                    sig, delta = opts['confirm'].split('@')
                    dx, dy = map(int, delta.split(','))
                    if not any(t.startswith(sig) for t in cells.get((x + dx, y + dy), [])):
                        continue
                coords = [(a, b) for b in range(y0, y1 + 1) for a in range(x0, x1 + 1)]
                coverage = sum((x+a, y+b) in cells for a, b in coords) / len(coords)
                if best is not None and coverage <= best[0]:
                    continue
                im = Image.new('RGBA', ((x1-x0+1)*8, (y1-y0+1)*8))
                for a, b in coords:
                    for token in reversed(cells.get((x+a, y+b), [])):
                        tile = tile_image(folder, token)
                        if tile is not None:
                            im.alpha_composite(tile, ((a-x0)*8, (b-y0)*8))
                best = coverage, im, opts.get('facing', 'south')
                if coverage == 1:
                    return im, 'Captured BG footprint', best[2]
    if best:
        return best[1], f'Partial BG footprint ({best[0]:.0%})', best[2]
    return None


def tile_reference(entries, dump_dirs):
    """Show actual signature tiles, including forest anchor patterns when available."""
    for kind, key, opts in entries:
        if kind not in ('forest', 'tree', 'prop'):
            continue
        anchors = []
        for index, token in enumerate(key.replace(';', ',').split(',') if kind != 'forest' else key.split(';')):
            sig, _, offset = token.partition('@')
            x, y = map(int, offset.split(',')) if offset else (index, 0)
            anchors.append((sig, x, y))
        if not anchors:
            continue
        x0, y0 = min(a[1] for a in anchors), min(a[2] for a in anchors)
        im = Image.new('RGBA', ((max(a[1] for a in anchors)-x0+1)*8, (max(a[2] for a in anchors)-y0+1)*8))
        count = 0
        for sig, x, y in anchors:
            for folder in dump_dirs:
                tile = tile_image(folder, sig)
                if tile is not None:
                    im.alpha_composite(tile, ((x-x0)*8, (y-y0)*8))
                    count += 1
                    break
        if count:
            return im, f'Anchor tiles ({count}/{len(anchors)})', opts.get('facing', 'south')
    return None


def fit(canvas, im, x, y, size, pixel_art=True):
    im = im.convert('RGBA')
    if im.getbbox():
        im = im.crop(im.getbbox())
    ratio = min(size / im.width, size / im.height)
    if pixel_art and ratio >= 2:
        ratio = max(1, int(ratio))
    sampling = Image.Resampling.NEAREST if pixel_art else Image.Resampling.LANCZOS
    im = im.resize((max(1, round(im.width*ratio)), max(1, round(im.height*ratio))), sampling)
    canvas.paste(im, (x + (size-im.width)//2, y + (size-im.height)//2), im)


def reference_dirs(snapshots):
    dump_dirs = sorted([*snapshots.glob('*/assets'), *snapshots.glob('*/*/assets')], reverse=True)
    local_dumps = ROOT / 'assets/dump'
    if local_dumps.is_dir():
        dump_dirs.extend(local_dumps.iterdir())
    return dump_dirs


def find_reference(model, entries, dump_dirs, executable, rom_path, source):
    return (sprite_reference(model, entries, dump_dirs, source) or rom_bg_reference(entries, executable, rom_path)
            or prop_reference(entries, dump_dirs) or tile_reference(entries, dump_dirs))


def cached_reference(model, entries, snapshots, executable, rom_path, cache, output):
    if cache is not None and cache.is_file():
        with Image.open(cache) as image:
            if image.info.get('reference') == 'missing':
                return None
            return image.convert('RGBA'), image.info['reference'], image.info['facing']
    ref = find_reference(model, entries, reference_dirs(snapshots), executable, rom_path, SpriteSource(rom_path))
    if cache is not None:
        info = PngImagePlugin.PngInfo()
        art, label, facing = ref or (Image.new('RGBA', (1, 1)), 'missing', 'south')
        info.add_text('reference', label)
        info.add_text('facing', str(facing))
        cache.parent.mkdir(parents=True, exist_ok=True)
        # Orbit jobs may overlap; each owns its temporary file and publishes a complete PNG.
        tmp = cache.with_name(cache.name + '.' + output.stem + '.tmp')
        art.save(tmp, format='PNG', pnginfo=info)
        tmp.replace(cache)
    return ref


def orbit_preview(col, rgb, ref, yaw):
    facing = ref[2] if ref else 'south'
    # Pack facing rotates the model CCW (+90=east, +45=SE, -90=west), whereas
    # vox_preview's yaw orbits the camera east, so negate facing for 0° parity.
    model_yaw = yaw - (FACING[facing] if facing in FACING else float(facing))
    extent = 0.5 * math.hypot(col.shape[2], col.shape[1]) + 0.5 * col.shape[0] + 2
    preview = render(col, rgb, model_yaw, 45, max(1, 640 / (2 * extent)), bg=BG)
    bounds = ImageChops.difference(preview, Image.new('RGB', preview.size, BG)).getbbox()
    return preview.crop(bounds) if bounds else preview


def orbit_frame(path, relative, parts, ref):
    # Store the reference once alongside the placement for any viewing angle.
    canvas = Image.new('RGB', (448, 448), BG)
    if ref:
        fit(canvas, ref[0], 12, 12, 424)
    else:
        ImageDraw.Draw(canvas).text((224, 224), 'No 2D reference', anchor='mm',
                                    font=ImageFont.load_default(size=24), fill='white')
    canvas.save(path)
    write_placement(path.with_suffix('.tsv'), ROOT / 'assets', relative, parts, ref[2] if ref else 'south')


def entity_sheet(model, output, snapshots, executable, rom_path):
    pack = list(pack_rows(ROOT / 'assets/pack.ini'))
    entries = catalog(ROOT / 'assets', pack)
    entry = entries.get(model)
    if entry is None:
        entry = next((e for e in entries.values() if model in e.files), None)
    if entry is None:
        # Keep direct --entity folder comparisons available to command-line users.
        frames = sorted((ROOT / 'assets' / model).glob('*.vox'))
        relative_frames = [frame.relative_to(ROOT / 'assets').as_posix() for frame in frames]
    elif entry.kind == 'assembly':
        relative_frames = entry.files[:1]
    else:
        relative_frames = entry.files.copy()
    if not model.endswith('.vox'):
        relative_frames.sort(key=lambda name: [int(p) if p.isdigit() else p for p in re.split(r'(\d+)', name)])
    if not relative_frames:
        raise ValueError(f'No .vox frames in {model}')
    cancel = output.with_name(output.name + '.cancel')
    if cancel.exists():
        return
    output.mkdir(parents=True, exist_ok=True)
    # Publish complete manifests so readers can follow the render in progress.
    manifest = output / 'frames.tsv'
    rows = [f'{len(relative_frames)}\n']

    def publish():
        tmp = manifest.with_suffix('.tmp')
        tmp.write_text(''.join(rows))
        tmp.replace(manifest)

    publish()
    source = SpriteSource(rom_path)
    dump_dirs = reference_dirs(snapshots)
    frame_bindings = model_bindings(relative_frames, pack)
    parts = entry.parts if entry else ()
    for index, relative in enumerate(relative_frames):
        if cancel.exists():
            return
        bindings_for_frame = reference_entries(parts) if parts else frame_bindings[relative]
        ref = find_reference(relative, bindings_for_frame, dump_dirs, executable, rom_path, source)
        filename = f'frame-{index:04d}.png'
        orbit_frame(output / filename, relative, parts, ref)
        rows.append(f'{filename}\t{relative}\n')
        publish()


def compare(model, output, yaw, snapshots, executable, rom_path, cache):
    pack = list(pack_rows(ROOT / 'assets/pack.ini'))
    entries = catalog(ROOT / 'assets', pack)
    parts = next((e.parts for e in entries.values() if model in e.files), ())
    entries = reference_entries(parts) if parts else model_bindings([model], pack)[model]
    ref = cached_reference(model, entries, snapshots, executable, rom_path, cache, output)
    col, rgb = read_vox(ROOT / 'assets' / model)
    preview = None
    if executable.is_file():
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir) / 'art.png'
            orbit_frame(base, model, parts, ref)
            view = base.with_name('view.png')
            result = subprocess.run([executable, '--asset-orbit', base.with_suffix('.tsv'), '--yaw', str(yaw),
                                     '--capture', view], capture_output=True, check=False)
            if result.returncode == 0:
                preview = Image.open(view).convert('RGB')
    if preview is None:
        if parts:
            raise RuntimeError('Build log2v to preview model assemblies')
        preview = orbit_preview(col, rgb, ref, yaw)
    canvas = Image.new('RGB', (660, 370), BG)
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=18)
    art_size = f' · {ref[0].width} x {ref[0].height}' if ref else ''
    draw.text((12, 12), '2D pixel art' + art_size, font=font, fill='white')
    draw.text((342, 12), f'Voxel model · {yaw:+g}°', font=font, fill='white')
    draw.line((330, 0, 330, 370), fill=(85, 94, 110))
    if ref:
        fit(canvas, ref[0], 10, 40, 310)
        draw.text((12, 347), ref[1], font=font, fill='white')
    else:
        draw.text((12, 170), 'No matching 2D reference', font=font, fill='white')
    fit(canvas, preview, 340, 40, 310, pixel_art=False)
    details = f'{len(parts)} parts' if parts else ' x '.join(map(str, reversed(col.shape))) + ' voxels'
    draw.text((342, 347), details, font=font, fill='white')
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix('.tmp')
    canvas.save(tmp, format='PNG')
    tmp.replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model')
    parser.add_argument('output', type=Path)
    parser.add_argument('--yaw', type=float, default=0)
    parser.add_argument('--entity', action='store_true', help='prepare all references and orbit placements')
    parser.add_argument('--snapshots', type=Path, default=ROOT / 'probe-out/snapshots')
    parser.add_argument('--executable', type=Path, default=ROOT / 'build/log2v')
    parser.add_argument('--rom')
    parser.add_argument('--reference-cache', type=Path)

    args = parser.parse_args()
    roms = [ROOT / 'roms/Dragon Ball Z - The Legacy of Goku II (USA).gba', ROOT / 'roms/legacy-of-goku-ii.gba']
    rom = Path(args.rom).resolve() if args.rom else next((p for p in roms if p.is_file()), None)
    if args.entity:
        entity_sheet(args.model, args.output, args.snapshots, args.executable, rom)
    else:
        compare(args.model, args.output, args.yaw, args.snapshots, args.executable, rom, args.reference_cache)


if __name__ == '__main__':
    main()
