"""Shared MagicaVoxel 150 writer, hollowing, and deterministic noise helpers for tools/assets/."""
import os
import struct


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def set_vox(data, sx, sy, sz, x, y, z, c):
    """Write colour index `c` into a flat (z, y, x) grid if in bounds."""
    if 0 <= x < sx and 0 <= y < sy and 0 <= z < sz:
        data[(z * sy + y) * sx + x] = c


def fill_box(data, sx, sy, sz, x0, x1, y0, y1, z0, z1, c):
    """Fill inclusive axis-aligned box [x0..x1, y0..y1, z0..z1] in a flat grid."""
    for z in range(max(0, z0), min(sz, z1 + 1)):
        for y in range(max(0, y0), min(sy, y1 + 1)):
            for x in range(max(0, x0), min(sx, x1 + 1)):
                data[(z * sy + y) * sx + x] = c


def h3(x, y, z, seed=0):
    """Deterministic hash of a voxel position in [0, 1)."""
    n = (x * 374761393 + y * 668265263 + z * 2147483647 + seed * 1597334677) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65536.0


def h2(x, y, seed=0):
    return h3(x, y, 0, seed)


def h3_xor(x, y, z):
    """The spatial-hash variant the bridge and the jungle/palm trees were sculpted with, in [0, 1]."""
    n = (x * 73856093 ^ y * 19349663 ^ z * 83492791) & 0xFFFFFFFF
    n = ((n >> 16) ^ n) * 0x45D9F3B & 0xFFFFFFFF
    n = ((n >> 16) ^ n) & 0xFFFFFFFF
    return (n & 0xFFFF) / 65535.0


def rgba_palette(palette):
    """RGBA chunk body: entry i is colour index i + 1; unlisted entries stay transparent black.
    A colour of four, (r, g, b, a) with a < 255, is glass: the game draws it see-through."""
    rgba = bytearray(256 * 4)
    for i, colour in enumerate(palette[:256]):
        rgba[i * 4 : i * 4 + 4] = bytes((*colour[:3], colour[3] if len(colour) > 3 else 255))
    return bytes(rgba)


def model_info(path):
    """Return first model's (width, depth, height, count) from chunk headers, or None if unreadable."""
    try:
        with open(path, 'rb') as stream:
            if stream.read(8)[:4] != b'VOX ':
                return None
            size = None
            while header := stream.read(12):
                tag, length, children = struct.unpack('<4sII', header)
                end = stream.tell() + length
                if tag == b'SIZE' and size is None and length >= 12:
                    size = struct.unpack('<III', stream.read(12))
                if tag == b'XYZI' and size is not None and length >= 4:
                    count, = struct.unpack('<I', stream.read(4))
                    if count*4+4 > length or end > os.fstat(stream.fileno()).st_size:
                        return None
                    return (*size, count)
                stream.seek(end if tag == b'MAIN' else end + children)
    except (OSError, struct.error):
        return None
    return None


def write_vox_raw(path, size, xyzi, count, rgba):
    """Write a .vox from a packed XYZI body (count x 4 bytes) and a 1024-byte RGBA body."""

    def chunk(cid, content, children=b""):
        return cid + struct.pack("<II", len(content), len(children)) + content + children

    body = (chunk(b"SIZE", struct.pack("<III", *size))
            + chunk(b"XYZI", struct.pack("<I", count) + bytes(xyzi))
            + chunk(b"RGBA", rgba))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(b"VOX " + struct.pack("<I", 150) + chunk(b"MAIN", b"", body))
    os.replace(tmp, path)


def write_vox_list(path, sx, sy, sz, voxels, palette):
    """Write (x, y, z, colour) voxels; returns their count."""
    xyzi = bytearray()
    for v in voxels:
        xyzi.extend(v)
    write_vox_raw(path, (sx, sy, sz), xyzi, len(voxels), rgba_palette(palette))
    return len(voxels)


def hollow_interior(sx, sy, sz, data, glass=()):
    """Keep only surface voxels (adjacent to empty air, the grid boundary or one of the colour
    indices in `glass`) for compact .vox files."""
    out = bytearray(len(data))
    sxy = sx * sy
    seen = data
    if glass:
        data = bytes(data)
        clear = bytearray(range(256))
        for c in glass:
            clear[c] = 0
        seen = data.translate(bytes(clear))
    for z in range(sz):
        z_off = z * sxy
        z_edge = (z == 0 or z == sz - 1)
        for y in range(sy):
            y_off = z_off + y * sx
            y_edge = (y == 0 or y == sy - 1)
            for x in range(sx):
                idx = y_off + x
                c = data[idx]
                if not c:
                    continue
                if (
                    z_edge or y_edge or x == 0 or x == sx - 1 or not seen[idx]
                    or not seen[idx - 1] or not seen[idx + 1]
                    or not seen[idx - sx] or not seen[idx + sx]
                    or not seen[idx - sxy] or not seen[idx + sxy]
                ):
                    out[idx] = c
    return out


def write_vox(path, sx, sy, sz, data, palette):
    """Write a flat grid data[(z * sy + y) * sx + x] of colour indices (0 = empty); returns the voxel count."""
    xyzi = bytearray()
    sxy = sx * sy
    for z in range(sz):
        z_off = z * sxy
        for y in range(sy):
            y_off = z_off + y * sx
            for x in range(sx):
                c = data[y_off + x]
                if c:
                    xyzi.extend((x, y, z, c))
    count = len(xyzi) // 4
    write_vox_raw(path, (sx, sy, sz), xyzi, count, rgba_palette(palette))
    return count


class RgbGrid:
    """Dense RGB/RGBA voxel grid; done() shades faces for top-front-left light, indexes the palette, and hollows the interior."""

    def __init__(self, sx, sy, sz, glow=()):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.rgb = [None] * (sx * sy * sz)
        self.glow = set(glow)

    def inside(self, x, y, z):
        return 0 <= x < self.sx and 0 <= y < self.sy and 0 <= z < self.sz

    def set(self, x, y, z, rgb):
        if self.inside(x, y, z):
            self.rgb[(z * self.sy + y) * self.sx + x] = rgb

    def get(self, x, y, z):
        return self.rgb[(z * self.sy + y) * self.sx + x] if self.inside(x, y, z) else None

    def box(self, x0, x1, y0, y1, z0, z1, paint):
        """Fill an inclusive box; paint is an RGB tuple or f(x, y, z) -> RGB (None skips)."""
        for z in range(max(0, z0), min(self.sz - 1, z1) + 1):
            for y in range(max(0, y0), min(self.sy - 1, y1) + 1):
                for x in range(max(0, x0), min(self.sx - 1, x1) + 1):
                    c = paint(x, y, z) if callable(paint) else paint
                    if c is not None:
                        self.rgb[(z * self.sy + y) * self.sx + x] = c

    def erase(self, x0, x1, y0, y1, z0, z1):
        for z in range(max(0, z0), min(self.sz - 1, z1) + 1):
            for y in range(max(0, y0), min(self.sy - 1, y1) + 1):
                for x in range(max(0, x0), min(self.sx - 1, x1) + 1):
                    self.rgb[(z * self.sy + y) * self.sx + x] = None

    def done(self):
        sx, sy, sz = self.sx, self.sy, self.sz
        lit = list(self.rgb)
        for z in range(sz):
            for y in range(sy):
                for x in range(sx):
                    c = self.rgb[(z * sy + y) * sx + x]
                    if c is None or c in self.glow:
                        continue
                    if self.get(x, y, z + 1) is None:
                        f = 1.07
                    elif self.get(x, y - 1, z) is None:
                        f = 1.0
                    elif self.get(x - 1, y, z) is None:
                        f = 0.96
                    elif self.get(x + 1, y, z) is None:
                        f = 0.86
                    elif self.get(x, y + 1, z) is None:
                        f = 0.9
                    else:
                        f = 0.8
                    lit[(z * sy + y) * sx + x] = (*(min(255, int(round(v * f))) for v in c[:3]), *c[3:])
        pal, index = [], {}
        data = bytearray(sx * sy * sz)
        for i, c in enumerate(lit):
            if c is None:
                continue
            if c not in index:
                pal.append(c)
                index[c] = len(pal)
                if len(pal) > 255:
                    raise ValueError("palette overflow")
            data[i] = index[c]
        glass = [i + 1 for i, c in enumerate(pal) if len(c) > 3 and c[3] < 255]
        return sx, sy, sz, hollow_interior(sx, sy, sz, data, glass), pal
