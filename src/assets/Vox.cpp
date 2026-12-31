#include "assets/Vox.h"

#include <algorithm>
#include <cstdio>
#include <cstring>

#include "core/Path.h"

namespace log2v {
namespace {

std::uint32_t read_u32(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

}  // namespace

bool load_vox(const std::string& path, VoxModel* model, std::string* error) {
    auto fail = [error](const std::string& message) {
        if (error) *error = message;
        return false;
    };
    std::FILE* f = open_file(path, "rb");
    if (!f) return fail("cannot open " + path);
    std::vector<std::uint8_t> data;
    std::uint8_t buffer[65536];
    for (;;) {
        const std::size_t n = std::fread(buffer, 1, sizeof(buffer), f);
        if (n > 0) data.insert(data.end(), buffer, buffer + n);
        if (n < sizeof(buffer)) break;
    }
    const bool read_error = std::ferror(f) != 0;
    std::fclose(f);
    if (read_error) return fail("read error: " + path);
    if (data.size() < 8 || std::memcmp(data.data(), "VOX ", 4) != 0) return fail("not a .vox file");

    *model = VoxModel{};
    // Without an RGBA chunk MagicaVoxel uses its built-in palette; a neutral
    // ramp keeps such models visible.
    for (int i = 0; i < 256; ++i) {
        const std::uint32_t v = static_cast<std::uint32_t>(255 - i);
        model->palette[i] = v | (v << 8) | (v << 16) | 0xFF000000u;
    }
    bool have_size = false, have_voxels = false;
    // Chunks: id, content size, children size. MAIN's children follow its
    // (empty) content, so a flat walk visits every chunk; unknown ones (the
    // scene graph, materials, layers) are skipped.
    std::size_t at = 8;
    while (at + 12 <= data.size()) {
        const char* id = reinterpret_cast<const char*>(&data[at]);
        const std::uint32_t content = read_u32(&data[at + 4]);
        const std::uint8_t* body = &data[at + 12];
        if (at + 12 + content > data.size()) return fail("truncated chunk");
        if (std::memcmp(id, "MAIN", 4) == 0) {
            at += 12 + content;  // descend into the children
            continue;
        }
        if (std::memcmp(id, "SIZE", 4) == 0 && !have_size && content >= 12) {
            model->size_x = static_cast<int>(read_u32(body));
            model->size_y = static_cast<int>(read_u32(body + 4));
            model->size_z = static_cast<int>(read_u32(body + 8));
            have_size = true;
        } else if (std::memcmp(id, "XYZI", 4) == 0 && !have_voxels && content >= 4) {
            const std::uint32_t count = read_u32(body);
            if (4 + static_cast<std::size_t>(count) * 4 > content) return fail("bad XYZI chunk");
            model->voxels.resize(count);
            for (std::uint32_t i = 0; i < count; ++i) {
                const std::uint8_t* v = body + 4 + static_cast<std::size_t>(i) * 4;
                model->voxels[i] = {v[0], v[1], v[2], v[3]};
                if (v[3] != 255) model->max_color = std::max(model->max_color, v[3]);
            }
            have_voxels = true;
        } else if (std::memcmp(id, "RGBA", 4) == 0 && content >= 1024) {
            // Entry i of the chunk is colour index i + 1.
            for (int i = 0; i < 255; ++i) model->palette[i + 1] = read_u32(body + i * 4);
            model->palette[0] = 0;
        }
        at += 12 + content + read_u32(&data[at + 8]);
    }
    if (!have_size || !have_voxels) return fail("no model in " + path);
    return true;
}

}  // namespace log2v
