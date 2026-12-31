#include "voxel/GroundBeyond.h"

#include <unordered_map>

#include "voxel/TerrainInternal.h"

namespace log2v {

void lay_ground_beyond(const WorldMap& world, const TerrainConfig& cfg, int plain_from, TerrainMesh* mesh) {
    constexpr int kReach = 64;  // tiles
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    if (!world.rom_extent(&x0, &y0, &x1, &y1) || plain_from >= y1) return;
    const int ground = world.ground_layer();
    const auto entry = [&](int x, int y) {
        const WorldCell* cell = world.cell(x, y);
        return cell ? cell->entry[ground] : std::uint16_t{0};
    };
    // The pattern is as wide as all of those rows are.
    int px1 = x1;
    for (int y = plain_from; y < y1; ++y) {
        for (int x = x0; x < px1; ++x) {
            if (entry(x, y) == 0) px1 = x;
        }
    }
    if (px1 - x0 < 8) return;
    std::unordered_map<std::uint16_t, int> counts;
    for (int y = plain_from; y < y1; ++y) {
        for (int x = x0; x < px1; ++x) ++counts[static_cast<std::uint16_t>(entry(x, y) & 0x3FFu)];
    }
    int most = 0;
    for (const auto& [tile, n] : counts) {
        if (n < most || (n == most && tile > mesh->filler_entry)) continue;
        most = n;
        mesh->filler_entry = tile;
    }
    const auto wrap = [](int v, int from, int size) { return from + ((v - from) % size + size) % size; };
    for (int y = y0 - kReach; y < y1 + kReach; ++y) {
        for (int x = x0 - kReach; x < x1 + kReach; ++x) {
            if (entry(x, y) != 0) continue;
            const std::uint16_t e = entry(wrap(x, x0, px1 - x0), wrap(y, plain_from, y1 - plain_from));
            const UvRect uv = detail::uv_of(e);
            const float layer = detail::layer_of(e, true), s = cfg.top_shade, up = mesh->base_y;
            const float fx = static_cast<float>(x * 8 - mesh->origin_x), fz = static_cast<float>(y * 8 - mesh->origin_z);
            detail::push_quad(mesh->vertices, TileVertex{fx, up, fz, uv.u0, uv.v0, layer, s, 1.0f}, TileVertex{fx + 8, up, fz, uv.u1, uv.v0, layer, s, 1.0f},
                              TileVertex{fx + 8, up, fz + 8, uv.u1, uv.v1, layer, s, 1.0f}, TileVertex{fx, up, fz + 8, uv.u0, uv.v1, layer, s, 1.0f});
        }
    }
}

}  // namespace log2v
