#!/usr/bin/env python3
"""Discover field sprite sets, character tables, and palettes structurally in a ROM.

Decodes sprite frames (docs/game-format.md), writes PNG sheets, sets.tsv, and
palette.bin with pixel_signature() hashes (src/assets/Signature.h) into gitignored
assets/dump/.

    python3 tools/assets/lib/rom_sprites.py ROM [--palette-from STATE.ss] [--out DIR]
"""
import argparse
import os
import struct
import sys


# ---- the game's frame decoder ---------------------------------------------
# Bit-level LZ read MSB-first from little-endian 32-bit words (docs/game-format.md):
#   1        literal of `width` bits plus `base`
#   01       match: gamma offset high part (2: reuse last), `offset_bits` low bits, gamma length
#   000 x7   x != 0: short match (offset x, length 2 + 2 bits); x == 0: 00 ends, else set offset_bits
#   001 x4   x == 1: zero byte; x > 1: copy 1 byte at x-1; x == 0: 1 raw 256B blocks, 0 set literal width/base
class _Bits:
    def __init__(self, rom, pos):
        self.rom, self.pos, self.word, self.left = rom, pos, 0, 0

    def _next(self):
        value = struct.unpack_from('<I', self.rom, self.pos)[0]
        self.pos += 4
        return value

    def bit(self):
        self.left -= 1
        if self.left < 0:
            self.word, self.left = self._next(), 31
        b = self.word >> 31
        self.word = (self.word << 1) & 0xFFFFFFFF
        return b

    def bits(self, k):
        if self.left == 0:
            self.word, self.left = self._next(), 32
        first = min(k, self.left)
        value = self.word >> (32 - first) if first else 0
        self.word = (self.word << first) & 0xFFFFFFFF
        self.left -= first
        k -= first
        if k == 0:
            return value
        self.word = self._next()
        self.left = 32 - k
        value = (value << k) | (self.word >> (32 - k))
        self.word = (self.word << k) & 0xFFFFFFFF
        return value


def decode_lz(rom, pos, size, kind=1):
    """Returns the decoded bytes, or None when the stream is not a frame."""
    b = _Bits(rom, pos)
    out = bytearray()
    width, base, offset_bits, offset = kind, 0, 8, 1

    def gamma():
        v = 1
        while True:
            v = v + v + b.bit()
            if not b.bit():
                return v

    def copy(off, n):
        if off <= 0 or off > len(out):
            raise ValueError
        for _ in range(n):
            out.append(out[-off])

    try:
        while True:
            if len(out) > size:
                return None
            if b.bit():
                out.append((b.bits(width) + base) & 0xFF)
            elif b.bit():
                v = gamma()
                if v == 2:
                    n = gamma()
                else:
                    offset = b.bits(offset_bits) + ((v - 3) << offset_bits)
                    n = gamma()
                    if offset >= 0x10000:
                        n += 3
                    elif offset >= 0x37FF:
                        n += 2
                    elif offset >= 0x27F:
                        n += 1
                    elif offset <= 0x7F:
                        n += 4
                copy(offset, n)
            elif not b.bit():
                v = b.bits(7)
                if v:
                    offset = v
                    copy(offset, b.bits(2) + 2)
                else:
                    k = b.bits(2)
                    if k == 0:
                        break
                    offset_bits = b.bits(k + 3)
            else:
                v = b.bits(4) - 1
                if v == 0:
                    out.append(0)
                elif v > 0:
                    copy(v, 1)
                elif b.bit():
                    while True:
                        for _ in range(256):
                            out.append(b.bits(8))
                        if not b.bit():
                            break
                else:
                    base, width = 0, 7 + b.bit()
                    if width != 8:
                        base = b.bits(8)
    except (ValueError, struct.error, IndexError):
        return None
    return bytes(out) if len(out) == size else None


def read_record(rom, ptr, cache):
    if ptr in cache:
        return cache[ptr]
    data = None
    off = ptr - 0x08000000
    if 0 <= off and off + 8 <= len(rom) and off % 4 == 0:
        kind, size = struct.unpack_from('<II', rom, off)
        if 0 < size <= 0x2000:
            if kind == 0 and off + 8 + size <= len(rom):
                data = rom[off + 8:off + 8 + size]
            elif kind in (1, 2):
                data = decode_lz(rom, off + 8, size, kind)
    cache[ptr] = data
    return data


# ---- OAM geometry -----------------------------------------------------------
_SIZES = {  # (shape, size) -> (w, h)
    (0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64),
    (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16), (1, 3): (64, 32),
    (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32), (2, 3): (32, 64),
}


def parse_piece(rom, off):
    dx, dy, w, h = struct.unpack_from('<bbBB', rom, off)
    attr0, attr1, ptr = struct.unpack_from('<HHI', rom, off + 4)
    shape = attr0 >> 14
    if shape == 3 or (attr0 & 0x0300) or (attr1 & 0x01FF):
        return None
    if _SIZES.get((shape, attr1 >> 14)) != (w, h):
        return None
    if not 0x08000000 <= ptr < 0x08000000 + len(rom):
        return None
    return {
        'dx': dx, 'dy': dy, 'w': w, 'h': h, 'ptr': ptr,
        'color256': bool(attr0 & 0x2000),
        'hflip': bool(attr1 & 0x1000), 'vflip': bool(attr1 & 0x2000),
        'semi': (attr0 >> 10) & 3 == 1,
    }


# ---- palette + pixels -----------------------------------------------------
def rgb555(c):
    return ((c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31)


def piece_indices(piece, bank=0, lut=None):
    """The piece's palette indices as an (h, w) numpy array, flips applied
    (0 is transparent)."""
    import numpy as np
    w, h, data = piece['w'], piece['h'], piece['data']
    tx, ty = w // 8, h // 8
    if piece['color256']:
        tiles = np.frombuffer(data, dtype=np.uint8).reshape(ty, tx, 8, 8)
    else:
        packed = np.frombuffer(data, dtype=np.uint8).reshape(ty, tx, 8, 4)
        tiles = np.empty((ty, tx, 8, 8), dtype=np.uint8)
        tiles[..., 0::2] = packed & 15
        tiles[..., 1::2] = packed >> 4
        tiles = np.where(tiles != 0, tiles + bank * 16, 0).astype(np.uint8)
    image = tiles.transpose(0, 2, 1, 3).reshape(h, w)
    if lut is not None and piece['color256']:
        lut_arr = np.frombuffer(lut, dtype=np.uint8)
        image = np.where(image != 0, lut_arr[image], 0).astype(np.uint8)
    if piece['hflip']:
        image = image[:, ::-1]
    if piece['vflip']:
        image = image[::-1, :]
    return np.ascontiguousarray(image)


def piece_rgba(piece, data, palette, bank=0, lut=None):
    """RGBA rows as compose_sprite() builds them (1D mapping, flips)."""
    w, h = piece['w'], piece['h']
    tiles_x = w // 8
    out = bytearray(w * h * 4)
    for py in range(h):
        sy = h - 1 - py if piece['vflip'] else py
        for px in range(w):
            sx = w - 1 - px if piece['hflip'] else px
            t = (sy // 8) * tiles_x + sx // 8
            if piece['color256']:
                i = data[t * 64 + (sy & 7) * 8 + (sx & 7)]
                if i != 0 and lut is not None:
                    i = lut[i]
            else:
                byte = data[t * 32 + (sy & 7) * 4 + (sx & 7) // 2]
                i = (byte >> 4) if sx & 1 else (byte & 15)
                if i:
                    i += bank * 16
            if i == 0:
                continue
            r, g, b = rgb555(palette[i])
            o = (py * w + px) * 4
            out[o:o + 4] = bytes((r, g, b, 255))
    return bytes(out)


def signature(rgba, w, h):
    """pixel_signature() in src/assets/Signature.h (FNV-1a 64)."""
    value = 1469598103934665603
    mask = (1 << 64) - 1

    def mix(byte):
        nonlocal value
        value = ((value ^ byte) * 1099511628211) & mask

    mix(w & 0xFF)
    mix(h & 0xFF)
    for i in range(0, len(rgba), 4):
        if rgba[i + 3] == 0:
            for _ in range(4):
                mix(0)
        else:
            mix(rgba[i])
            mix(rgba[i + 1])
            mix(rgba[i + 2])
            mix(255)
    return value


# Webfoot's master 256-colour field OBJ palette starts with 8 fixed primary
# colours (magenta key, black, white, blue, green, red, cyan, purple) in RGB555:
# verified unique in both ALFE (0x1DA6C8) and ALFP (0x6A87F8).
_FIELD_PALETTE_HEADER = bytes.fromhex('1f7c0000ff7f007ce0031f00e07f1f64')


def find_field_palette(rom):
    """Finds the 256-colour field OBJ palette directly in the ROM by its
    primary-colour header. Returns (offset, list[256 u16]) or (None, None)."""
    off = rom.find(_FIELD_PALETTE_HEADER)
    if off < 0 or (off & 1) or off + 512 > len(rom):
        return None, None
    return off, list(struct.unpack_from('<256H', rom, off))


def palette_from_state(path):
    """The OBJ half of palette RAM in an mGBA state (GBASerializedState puts
    palette RAM at 0x800-0xBFF: third_party/mgba/include/mgba/internal/gba/serialize.h)."""
    state = open(path, 'rb').read()
    if len(state) < 0xC00 or state[0x10:0x1C].rstrip(b'\0') != b'DBZLGCYGOKU2':
        return None
    obj = state[0xA00:0xC00]
    return [obj[2 * i] | (obj[2 * i + 1] << 8) for i in range(256)]


def find_palette_in_rom(rom, colours):
    """The ROM's copy of a 256-colour palette (colour 0 and bit 15 ignored)."""
    import numpy as np
    want = np.array(colours[1:], dtype=np.uint16) & 0x7FFF
    words = np.frombuffer(rom[:len(rom) & ~1], dtype='<u2') & 0x7FFF
    # Candidates by the first colours, then the whole block.
    hits = np.flatnonzero((words[1:-255] == want[0]) & (words[2:-254] == want[1]))
    for i in hits:
        if np.array_equal(words[i + 1:i + 256], want):
            return int(i) * 2
    return None


# ---- scanning ---------------------------------------------------------------
def find_sets(rom, min_pieces=4):
    cache = {}
    sets = []
    off = 0
    end = len(rom) - 12
    while off < end:
        piece = parse_piece(rom, off)
        if piece is None:
            off += 4
            continue
        run = []
        p = off
        while p < end:
            pc = parse_piece(rom, p)
            if pc is None:
                break
            data = read_record(rom, pc['ptr'], cache)
            need = pc['w'] * pc['h'] // (1 if pc['color256'] else 2)
            if data is None or len(data) != need:
                break
            pc['data'] = data
            pc['offset'] = p
            run.append(pc)
            p += 12
        if len(run) >= min_pieces:
            sets.append(run)
            off = p
        else:
            off += 4
    return sets


def find_raw_piece_tables(rom, normal_sets=None):
    """Discover raw-pixel 12-byte piece tables (weapons, projectiles, combat FX).

    Unlike headered sprite sets, pointers target raw 8bpp buffers immediately before the table.
    """
    if normal_sets is None:
        normal_sets = find_sets(rom, min_pieces=1)
    norm_offs = {p['offset'] for run in normal_sets for p in run}
    tables = []
    singles = []
    off = 0
    end = len(rom) - 12
    while off < end:
        if off in norm_offs:
            off += 12
            continue
        p0 = parse_piece(rom, off)
        if p0 is None or not p0['color256']:
            off += 4
            continue
        d0 = p0['ptr'] - 0x08000000
        need0 = p0['w'] * p0['h']
        if not (0 < off - d0 <= 0x10000 and d0 + need0 <= off):
            off += 4
            continue
        run = []
        q = off
        while q < end and q not in norm_offs:
            pc = parse_piece(rom, q)
            if pc is None or not pc['color256']:
                break
            dq = pc['ptr'] - 0x08000000
            need = pc['w'] * pc['h']
            if not (0 < q - dq <= 0x10000 and dq + need <= off):
                break
            pc['data'] = rom[dq:dq + need]
            pc['offset'] = q
            run.append(pc)
            q += 12
        if len(run) >= 2:
            steps_ok = any(
                abs(run[i + 1]['ptr'] - run[i]['ptr']) in (0, run[i]['w'] * run[i]['h'], run[i + 1]['w'] * run[i + 1]['h'])
                for i in range(len(run) - 1)
            )
            if steps_ok:
                tables.append(run)
                off = q
                continue
        elif len(run) == 1 and any(run[0]['data']):
            singles.append(run[0])
        off += 4

    # Attach isolated 1-piece raw entries adjacent (<= 128 B) to a verified raw table.
    if tables and singles:
        ranges = [(t[0]['offset'], t[-1]['offset'] + 12) for t in tables]
        for s in singles:
            so = s['offset']
            for idx, (lo, hi) in enumerate(ranges):
                if (lo - 128 <= so < lo) or (hi <= so <= hi + 128):
                    tables[idx].append(s)
                    tables[idx].sort(key=lambda pc: pc['offset'])
                    break
    return tables


def find_static_prop_sprites(rom):
    """Discover per-area static field prop sprites from FieldMap +0x24/+0x28/+0x2C triples.

    Each 24-byte entry stores bbox, OAM attr0/attr1, and tile index plus 4bpp bank.
    """
    n = len(rom)
    cache = {}
    pieces = []
    seen = set()
    for off in range(0, n - 12, 4):
        cnt, tptr, dptr = struct.unpack_from('<III', rom, off)
        if not (1 <= cnt <= 64):
            continue
        if not (0x08000000 <= tptr < 0x08000000 + n - cnt * 24) or (tptr & 3):
            continue
        if not (0x08000000 <= dptr < 0x08000000 + n - 8) or (dptr & 3):
            continue
        to = tptr - 0x08000000
        rx0, ry0, rx1, ry1, a0, a1, _ = struct.unpack_from('<iiiiHHI', rom, to)
        if not (0 <= rx0 < rx1 <= 2048 and 0 <= ry0 < ry1 <= 2048):
            continue
        w, h = rx1 - rx0, ry1 - ry0
        shape = a0 >> 14
        if shape == 3 or (a0 & 0x0300) or (a1 & 0x01FF) or _SIZES.get((shape, a1 >> 14)) != (w, h):
            continue
        do = dptr - 0x08000000
        kind, size = struct.unpack_from('<II', rom, do)
        if kind not in (0, 1, 2) or size == 0 or size > 0x10000 or (size & 31):
            continue
        if dptr not in cache:
            if kind == 0 and do + 8 + size <= n:
                cache[dptr] = rom[do + 8:do + 8 + size]
            elif kind in (1, 2):
                cache[dptr] = decode_lz(rom, do + 8, size, kind)
            else:
                cache[dptr] = None
        tile_data = cache[dptr]
        if tile_data is None:
            continue
        for k in range(cnt):
            rec_off = to + k * 24
            if rec_off in seen:
                continue
            rx0, ry0, rx1, ry1, a0, a1, tile_word = struct.unpack_from('<iiiiHHI', rom, rec_off)
            w, h = rx1 - rx0, ry1 - ry0
            shape = a0 >> 14
            if shape == 3 or (a0 & 0x0300) or (a1 & 0x01FF) or _SIZES.get((shape, a1 >> 14)) != (w, h):
                break
            c256 = bool(a0 & 0x2000)
            boff = (tile_word & 0x3FF) * 32
            need = w * h // (1 if c256 else 2)
            if boff + need > len(tile_data):
                continue
            seen.add(rec_off)
            pieces.append({
                'w': w, 'h': h, 'color256': c256,
                'hflip': bool(a1 & 0x1000), 'vflip': bool(a1 & 0x2000),
                'bank': (tile_word >> 12) & 15,
                'data': tile_data[boff:boff + need],
                'offset': rec_off,
            })
    return pieces


FACINGS = ('south', 'north', 'west', 'east')


def find_characters(rom, sets, min_pointers=4):
    """Find character descriptors: runs of >= min_pointers pointers into sprite sets.

    Four pointers per animation in order south, north, west, east (verified via
    LOG2V_TRACE_OAM, docs/game-format.md); returns ROM offsets and (set, piece, count) lists.
    """
    import numpy as np
    entry = {}
    for si, run in enumerate(sets):
        for k, p in enumerate(run):
            entry[0x08000000 + p['offset']] = (si, k)
    keys = np.array(sorted(entry), dtype=np.uint32)
    words = np.frombuffer(rom[:len(rom) & ~3], dtype='<u4')
    hit = np.isin(words, keys)
    # Runs of consecutive hits.
    edges = np.flatnonzero(np.diff(np.concatenate(([0], hit.astype(np.int8), [0]))))
    raw = []
    used_starts = {}  # set_idx -> sorted set of piece indices referenced anywhere
    for start, end in zip(edges[0::2], edges[1::2]):
        n = int(end - start)
        if n < min_pointers:
            continue
        ptrs = [int(v) for v in words[start:end]]
        groups = []
        for g in range(n // 4):
            group = ptrs[g * 4:g * 4 + 4]
            groups.append(group)
            for ptr in group:
                si, k = entry[ptr]
                used_starts.setdefault(si, set()).add(k)
        raw.append((int(start) * 4, groups))

    out = []
    for offset, groups in raw:
        anims = []
        for group in groups:
            dirs = []
            for ptr in group:
                si, k = entry[ptr]
                later = [q for q in group if q > ptr and entry[q][0] == si]
                dirs.append([si, k, (min(later) - ptr) // 12 if later else None])
            known = [c for _, _, c in dirs if c]
            default = min(known) if known else None
            for d in dirs:
                si, k = d[0], d[1]
                if d[2] is None:
                    if default is not None:
                        d[2] = default
                    else:
                        later_any = [k2 for k2 in used_starts.get(si, ()) if k2 > k]
                        d[2] = (min(later_any) - k) if later_any else (len(sets[si]) - k)
                d[2] = max(1, min(d[2], len(sets[si]) - k))
            anims.append([tuple(d) for d in dirs])
        out.append({'offset': offset, 'anims': anims})
    return out


def _is_char_def(rom, ptr, cache):
    n = len(rom)
    if not (0x08000000 <= ptr < 0x08000000 + n) or (ptr & 3):
        return False
    off = ptr - 0x08000000
    if off + 0x5C > n:
        return False
    n_anims = rom[off + 2]
    w1, lut_ptr = struct.unpack_from('<II', rom, off + 4)
    if n_anims == 0 or n_anims > 24 or w1 not in (0x08, 0x10, 0x18):
        return False
    if lut_ptr != 0 and not (0x08000000 <= lut_ptr < 0x08000000 + n - 256):
        return False
    for a in range(min(2, n_anims)):
        for d in range(4):
            dp = struct.unpack_from('<I', rom, off + 0x4C + a * 16 + d * 4)[0]
            if dp == 0:
                continue
            if not (0x08000000 <= dp < 0x08000000 + n - 12) or (dp & 3):
                return False
            pc = parse_piece(rom, dp - 0x08000000)
            if pc is None:
                return False
            data = read_record(rom, pc['ptr'], cache)
            need = pc['w'] * pc['h'] // (1 if pc['color256'] else 2)
            if data is not None and len(data) == need:
                return True
    return False


def find_character_table(rom):
    """Discover the 150-entry Master CharacterDef pointer table (cid 7..156) structurally."""
    import numpy as np
    cache = {}
    n = len(rom)
    words = np.frombuffer(rom[:n & ~3], dtype='<u4')
    in_rom = (words >= 0x08000000) & (words < 0x08000000 + n) & ((words & 3) == 0)
    # Candidate runs of >= 140 valid aligned ROM pointers
    edges = np.flatnonzero(np.diff(np.concatenate(([0], in_rom.astype(np.int8), [0]))))
    best_ptrs = None
    for s_idx, e_idx in zip(edges[0::2], edges[1::2]):
        if e_idx - s_idx < 140:
            continue
        run_words = [int(v) for v in words[s_idx:e_idx]]
        # Trim leading non-CharacterDef entries (e.g. idx 0..3 sprite/table ptrs)
        valid_run = []
        for pos, ptr in enumerate(run_words):
            if _is_char_def(rom, ptr, cache):
                valid_run.append((int(s_idx) * 4 + pos * 4, ptr))
            elif len(valid_run) >= 140:
                break
            else:
                valid_run = []
        if len(valid_run) >= 140 and (best_ptrs is None or len(valid_run) > len(best_ptrs)):
            best_ptrs = valid_run
    if not best_ptrs:
        return []

    out = []
    for i, (tbl_off, ptr) in enumerate(best_ptrs):
        off = ptr - 0x08000000
        n_anims = rom[off + 2]
        lut_ptr = struct.unpack_from('<I', rom, off + 8)[0]
        lut = None
        if 0x08000000 <= lut_ptr <= 0x08000000 + n - 256:
            lo = lut_ptr - 0x08000000
            lut = rom[lo:lo + 256]

        anims = {}
        # Collect all referenced dir pointers in this CharacterDef to bound last-dir runs cleanly
        all_dir_ptrs = set()
        raw_anim_dirs = {}
        for a in range(n_anims):
            if off + 0x4C + (a + 1) * 16 > n:
                break
            dirs = list(struct.unpack_from('<4I', rom, off + 0x4C + a * 16))
            if any(dirs):
                raw_anim_dirs[a] = dirs
                for dp in dirs:
                    if dp:
                        all_dir_ptrs.add(dp)

        for a, dirs in raw_anim_dirs.items():
            # Same-anim distinct sorted dir pointers + global dir pointers as bounds
            dir_lists = [[], [], [], []]
            known_counts = []
            for d, dp in enumerate(dirs):
                if dp == 0:
                    continue
                later_same = [q for q in dirs if q > dp]
                nf = None
                if later_same:
                    span = min(later_same) - dp
                    if span % 12 == 0 and 1 <= span // 12 <= 12:
                        nf = span // 12
                if nf is not None:
                    known_counts.append(nf)
            default_nf = min(known_counts) if known_counts else None

            for d, dp in enumerate(dirs):
                if dp == 0:
                    continue
                later_same = [q for q in dirs if q > dp]
                later_any = [q for q in all_dir_ptrs if q > dp]
                if later_same:
                    max_f = min(12, max(1, (min(later_same) - dp) // 12))
                elif default_nf is not None and not later_any:
                    max_f = default_nf
                elif later_any:
                    span_any = (min(later_any) - dp) // 12
                    max_f = min(default_nf, span_any) if default_nf is not None else min(8, max(1, span_any))
                else:
                    max_f = 8
                pcs = []
                poff = dp - 0x08000000
                for k in range(max_f):
                    if poff + k * 12 + 12 > n:
                        break
                    pc = parse_piece(rom, poff + k * 12)
                    if pc is None:
                        break
                    data = read_record(rom, pc['ptr'], cache)
                    need = pc['w'] * pc['h'] // (1 if pc['color256'] else 2)
                    if data is None or len(data) != need:
                        break
                    pc['data'] = data
                    pc['offset'] = poff + k * 12
                    pcs.append(pc)
                if pcs:
                    dir_lists[d] = pcs
            if any(dir_lists):
                anims[a] = dir_lists

        out.append({
            'cid': 7 + i,
            'table_idx': 4 + i,
            'table_offset': tbl_off,
            'offset': off,
            'ptr': ptr,
            'n_anims': n_anims,
            'lut_ptr': lut_ptr,
            'lut': lut,
            'anims': anims,
        })
    return out


def find_scouter_table(rom):
    """Discover the Scouter encyclopedia table: [(cid, pid, sid, name, desc)]."""
    pos = rom.find(b'Alligator\x00')
    if pos < 0:
        return []
    ref = rom.find(struct.pack('<I', 0x08000000 + pos))
    if ref < 0:
        return []

    def _cstr(ptr):
        if not (0x08000000 <= ptr < 0x08000000 + len(rom)):
            return None
        o = ptr - 0x08000000
        e = rom.find(b'\x00', o, o + 1024)
        return rom[o:e].decode('latin1') if e >= 0 else None

    out = []
    p = ref
    while p + 20 <= len(rom):
        np_, dp, cid, pid, sid = struct.unpack_from('<5I', rom, p)
        nm = _cstr(np_)
        ds = _cstr(dp)
        if not nm or ds is None or cid > 250 or pid > 250:
            break
        out.append({'cid': cid, 'pid': pid, 'sid': sid, 'name': nm, 'desc': ds})
        p += 20
    return out


def find_portrait_table(rom):
    """Discover the 107-entry 64x64 dialog/scouter portrait pointer table (pid = idx + 8)."""
    n = len(rom)
    cache = {}
    off = 0
    while off + 107 * 4 <= n:
        p0 = struct.unpack_from('<I', rom, off)[0]
        if 0x08000000 <= p0 < 0x08000000 + n - 8 and (p0 & 3) == 0:
            o0 = p0 - 0x08000000
            k0, s0 = struct.unpack_from('<II', rom, o0)
            if k0 in (1, 2) and s0 == 0x1000:
                ptrs = []
                q = off
                while q + 4 <= n:
                    pq = struct.unpack_from('<I', rom, q)[0]
                    if not (0x08000000 <= pq < 0x08000000 + n - 8) or (pq & 3):
                        break
                    oq = pq - 0x08000000
                    kq, sq = struct.unpack_from('<II', rom, oq)
                    if kq not in (0, 1, 2) or sq != 0x1000:
                        break
                    ptrs.append(pq)
                    q += 4
                if len(ptrs) >= 100:
                    return {8 + idx: read_record(rom, ptr, cache) for idx, ptr in enumerate(ptrs)}
                off = q
                continue
        off += 4
    return {}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rom')
    ap.add_argument('--palette-from',
                    help="an mGBA state (a report's state.ss) taken on the field "
                         "(default: locate the field OBJ palette in the ROM)")
    ap.add_argument('--out', default='assets/dump/rom_sprites')
    ap.add_argument('--scale', type=int, default=3)
    ap.add_argument('--portraits', action='store_true',
                    help='also dump decoded 64x64 dialog/scouter portraits and scouter.tsv')
    args = ap.parse_args()
    from PIL import Image

    rom = open(args.rom, 'rb').read()
    if args.palette_from:
        state_pal = palette_from_state(args.palette_from)
        if state_pal is None:
            sys.exit('no palette RAM in ' + args.palette_from)
        pal_off = find_palette_in_rom(rom, state_pal)
        palette = state_pal
    else:
        pal_off, palette = find_field_palette(rom)
        if palette is None:
            sys.exit('could not locate field OBJ palette in ROM; pass --palette-from STATE')
    print(f'[pal] field OBJ palette' + (f' (ROM copy at +0x{pal_off:X})' if pal_off is not None else ' (not in ROM)'))
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'palette.bin'), 'wb') as f:
        f.write(struct.pack('<256H', *palette))

    sets = find_sets(rom)
    rows = ['set\tpiece\tsignature\tw\th\thflip\tvflip\tcolor256\tdx\tdy\trecord\ttable']
    for si, run in enumerate(sets):
        cell_w = max(p['w'] for p in run) + 2
        cell_h = max(p['h'] for p in run) + 2
        cols = min(16, len(run))
        sheet = Image.new('RGBA', (cols * cell_w, ((len(run) + cols - 1) // cols) * cell_h), (48, 52, 64, 255))
        for k, p in enumerate(run):
            rgba = piece_rgba(p, p['data'], palette)
            sig = signature(rgba, p['w'], p['h'])
            im = Image.frombytes('RGBA', (p['w'], p['h']), rgba)
            sheet.paste(im, ((k % cols) * cell_w + 1, (k // cols) * cell_h + 1), im)
            rows.append(f"{si}\t{k}\t{sig:016x}\t{p['w']}\t{p['h']}\t{int(p['hflip'])}\t{int(p['vflip'])}"
                        f"\t{int(p['color256'])}\t{p['dx']}\t{p['dy']}\t{p['ptr']:08x}\t{0x08000000 + run[0]['offset']:08x}")
        sheet = sheet.resize((sheet.width * args.scale, sheet.height * args.scale), Image.NEAREST)
        sheet.save(os.path.join(args.out, f'set{si:03d}.png'))
    with open(os.path.join(args.out, 'sets.tsv'), 'w') as f:
        f.write('\n'.join(rows) + '\n')
    print(f'[sets] {len(sets)} sprite sets, {len(rows) - 1} pieces -> {args.out}')

    if args.portraits:
        import numpy as np
        pal_rgb = np.array([((c & 31) * 8, ((c >> 5) & 31) * 8, ((c >> 10) & 31) * 8, 255) for c in palette], dtype=np.uint8)
        scouter = find_scouter_table(rom)
        portraits = find_portrait_table(rom)
        pdir = os.path.join(args.out, 'portraits')
        os.makedirs(pdir, exist_ok=True)
        for pid, raw in portraits.items():
            rgba = pal_rgb[np.frombuffer(raw, dtype=np.uint8).reshape(64, 64)]
            Image.fromarray(rgba, 'RGBA').save(os.path.join(pdir, f'p{pid:03d}.png'))
        with open(os.path.join(args.out, 'scouter.tsv'), 'w') as f:
            f.write('cid\tpid\tsid\tname\n')
            for r in scouter:
                f.write(f"{r['cid']}\t{r['pid']}\t{r['sid']}\t{r['name']}\n")
        print(f'[portraits] {len(portraits)} portraits, {len(scouter)} scouter rows -> {pdir}')


if __name__ == '__main__':
    main()
