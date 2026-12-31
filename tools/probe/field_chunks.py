#!/usr/bin/env python3
"""Compare cached field map chunks in EWRAM save states against the ROM decoder.

Finds field layer objects by structure (as src/gba/FieldMemory.cpp does) and
decodes each cached 32x32-tile chunk from ROM (format in docs/game-format.md).

  python3 tools/probe/field_chunks.py ROM STATE.ss [STATE.ss ...]
"""
import struct
import sys

ROM_BASE, OBJ_STRIDE = 0x08000000, 0x2030


class Bits:
    """MSB-first bits of little-endian 32-bit words."""

    def __init__(self, data, pos):
        self.data, self.pos, self.word, self.left = data, pos, 0, 0

    def take(self, n):
        v = 0
        for _ in range(n):
            if not self.left:
                self.word = struct.unpack_from('<I', self.data, self.pos)[0]
                self.pos += 4
                self.left = 32
            v = (v << 1) | (self.word >> 31)
            self.word = (self.word << 1) & 0xFFFFFFFF
            self.left -= 1
        return v

    def gamma(self):
        v = 1
        while True:
            v = (v << 1) | self.take(1)
            if not self.take(1):
                return v


def decode(rom, addr):
    off = addr - ROM_BASE
    kind, size = struct.unpack_from('<II', rom, off)
    if kind == 0:
        return bytes(rom[off + 8:off + 8 + size])
    if kind not in (1, 2):
        raise ValueError('chunk kind %d' % kind)
    out = bytearray()
    b = Bits(rom, off + 8)
    lit_bits, lit_base, dist_bits, last = kind, 0, 8, 1

    def copy(dist, n):
        if dist <= 0 or dist > len(out):
            raise ValueError('copy from before the start')
        for _ in range(n):
            out.append(out[-dist])

    while True:
        if b.take(1):                       # 1: literal
            out.append((b.take(lit_bits) + lit_base) & 0xFF)
        elif b.take(1):                     # 01: match, gamma coded
            code = b.gamma()
            if code == 2:
                copy(last, b.gamma())
            else:
                last = ((code - 3) << dist_bits) + b.take(dist_bits)
                n = b.gamma()
                n += 3 if last >= 0x10000 else 2 if last >= 0x37FF else 1 if last >= 0x27F else 4 if last <= 0x7F else 0
                copy(last, n)
        elif not b.take(1):                 # 000: short match or control
            d = b.take(7)
            if d:
                last = d
                copy(d, b.take(2) + 2)
            else:
                c = b.take(2)
                if c == 0:
                    break
                dist_bits = b.take(c + 3)
        else:                               # 001: near byte, zero, raw run, literal mode
            c = b.take(4) - 1
            if c == 0:
                out.append(0)
            elif c > 0:
                copy(c, 1)
            elif b.take(1):
                while True:
                    out.extend(b.take(8) for _ in range(256))
                    if not b.take(1):
                        break
            else:
                lit_bits = 7 + b.take(1)
                lit_base = b.take(8) if lit_bits == 7 else 0
        if len(out) > size:
            raise ValueError('overrun')
    if len(out) != size:
        raise ValueError('decoded %d of %d bytes' % (len(out), size))
    return bytes(out)


def layer_objects(ewram):
    w = lambda o: struct.unpack_from('<I', ewram, o)[0]
    for o in range(0, len(ewram) - 3 * OBJ_STRIDE, 4):
        a = w(o)
        if a >> 24 != 8 or ewram[o + 4] > 3:
            continue
        if all(w(o + k * OBJ_STRIDE) == a for k in range(3)) and len({ewram[o + k * OBJ_STRIDE + 4] for k in range(3)}) == 3:
            n = 4 if o + 4 * OBJ_STRIDE <= len(ewram) and w(o + 3 * OBJ_STRIDE) == a else 3
            return [o + k * OBJ_STRIDE for k in range(n)]
    return []


def main():
    rom = open(sys.argv[1], 'rb').read()
    total = bad = 0
    for path in sys.argv[2:]:
        ewram = open(path, 'rb').read()[0x21000:0x61000]
        for o in layer_objects(ewram):
            res = struct.unpack_from('<I', ewram, o + 8)[0] - ROM_BASE
            cols, rows = rom[res + 0x14], rom[res + 0x15]
            ptrs = struct.unpack_from('<%dI' % (cols * rows), rom, res + 0x18)
            kinds = sorted({struct.unpack_from('<I', rom, p - ROM_BASE)[0] for p in ptrs if p})
            line = []
            for slot in range(4):
                idx = ewram[o + 0x1C + slot]
                if idx >= cols * rows or not ptrs[idx]:
                    continue
                cache = ewram[o + 0x28 + slot * 0x800:o + 0x28 + (slot + 1) * 0x800]
                try:
                    ok = decode(rom, ptrs[idx]) == cache
                except ValueError as e:
                    ok = False
                    line.append(str(e))
                total += 1
                bad += not ok
                line.append('%d:%s' % (idx, 'ok' if ok else 'DIFF'))
            print('%s BG%d %dx%d chunks (kinds %s): %s' % (path.split('/')[-2], ewram[o + 4], cols, rows, kinds, ' '.join(line)))
    print('%d cached chunks, %d differ from ROM' % (total, bad))


if __name__ == '__main__':
    main()
