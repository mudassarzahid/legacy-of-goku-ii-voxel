#include "core/Png.h"

#include <cstdio>
#include <cstring>
#include <vector>

#include <zlib.h>

#include "core/Path.h"

namespace log2v {
namespace {

void put_u32(std::vector<std::uint8_t>& out, std::uint32_t v) {
    out.push_back(static_cast<std::uint8_t>(v >> 24));
    out.push_back(static_cast<std::uint8_t>(v >> 16));
    out.push_back(static_cast<std::uint8_t>(v >> 8));
    out.push_back(static_cast<std::uint8_t>(v));
}

void put_chunk(std::vector<std::uint8_t>& out, const char* type, const std::uint8_t* data,
               std::size_t size) {
    put_u32(out, static_cast<std::uint32_t>(size));
    const std::size_t start = out.size();
    out.insert(out.end(), type, type + 4);
    if (size) out.insert(out.end(), data, data + size);
    const uLong crc = crc32(0L, out.data() + start, static_cast<uInt>(size + 4));
    put_u32(out, static_cast<std::uint32_t>(crc));
}

}  // namespace

bool write_png(const std::string& path, const std::uint8_t* rgba, int w, int h, bool flip_y,
               bool keep_alpha) {
    if (w <= 0 || h <= 0) return false;
    const int channels = keep_alpha ? 4 : 3;
    const std::size_t stride = static_cast<std::size_t>(w) * channels + 1;
    std::vector<std::uint8_t> raw(stride * static_cast<std::size_t>(h));
    for (int y = 0; y < h; ++y) {
        const std::uint8_t* src = rgba + static_cast<std::size_t>(flip_y ? h - 1 - y : y) * w * 4;
        std::uint8_t* dst = raw.data() + stride * static_cast<std::size_t>(y);
        dst[0] = 0;  // filter: none
        for (int x = 0; x < w; ++x) {
            std::memcpy(dst + 1 + static_cast<std::size_t>(x) * channels, src + x * 4,
                        static_cast<std::size_t>(channels));
        }
    }
    uLongf packed_size = compressBound(static_cast<uLong>(raw.size()));
    std::vector<std::uint8_t> packed(packed_size);
    if (compress2(packed.data(), &packed_size, raw.data(), static_cast<uLong>(raw.size()), 6) != Z_OK) {
        return false;
    }
    std::vector<std::uint8_t> out = {0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};
    std::uint8_t header[13];
    for (int i = 0; i < 4; ++i) {
        header[i] = static_cast<std::uint8_t>(static_cast<std::uint32_t>(w) >> (24 - 8 * i));
        header[4 + i] = static_cast<std::uint8_t>(static_cast<std::uint32_t>(h) >> (24 - 8 * i));
    }
    header[8] = 8;                       // bit depth
    header[9] = keep_alpha ? 6 : 2;      // RGBA / RGB
    header[10] = header[11] = header[12] = 0;
    put_chunk(out, "IHDR", header, sizeof(header));
    put_chunk(out, "IDAT", packed.data(), packed_size);
    put_chunk(out, "IEND", nullptr, 0);
    std::FILE* f = open_file(path, "wb");
    if (!f) return false;
    const bool ok = std::fwrite(out.data(), 1, out.size(), f) == out.size();
    std::fclose(f);
    return ok;
}

}  // namespace log2v
