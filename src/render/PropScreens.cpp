#include "render/PropScreens.h"

#include <algorithm>
#include <cmath>

#include "render/RendererCommon.h"

namespace log2v {
namespace {

constexpr float kTile = 8.0f;

// The part of a tile inside the picture, as an upright piece facing south.
void hang_tile(const PlacedScreen& s, int tx, int ty, std::uint16_t entry, float forward, TerrainMesh* mesh) {
    const float left = std::max(s.x0, static_cast<float>(tx) * kTile), right = std::min(s.x1, static_cast<float>(tx + 1) * kTile);
    const float top = std::max(s.y0, static_cast<float>(ty) * kTile), bottom = std::min(s.y1, static_cast<float>(ty + 1) * kTile);
    const UvRect uv = tile_uv((entry & 0x0400u) != 0, (entry & 0x0800u) != 0);
    const auto corner = [&](float x, float y) {
        const float across = (x - static_cast<float>(tx) * kTile) / kTile, down = (y - static_cast<float>(ty) * kTile) / kTile;
        TileVertex v;
        v.x = s.foot.x + x - s.x0 - static_cast<float>(mesh->origin_x);
        v.y = s.foot.y + s.y1 - y;
        v.z = s.foot.z + forward - static_cast<float>(mesh->origin_z);
        v.u = std::lerp(uv.u0, uv.u1, across);
        v.v = std::lerp(uv.v0, uv.v1, down);
        v.layer = static_cast<float>(entry & 0x3FFu);
        return v;
    };
    push_quad(mesh->vertices, corner(left, bottom), corner(right, bottom), corner(right, top), corner(left, top));
}

}  // namespace

PlacedScreen place_screen(const MatchedProp& prop, const PropOverride::Screen& s, const Vec3& foot) {
    const float ax = static_cast<float>(prop.ax) * kTile, ay = static_cast<float>(prop.ay) * kTile;
    return {ax + static_cast<float>(s.x0), ay + static_cast<float>(s.y0), ax + static_cast<float>(s.x1), ay + static_cast<float>(s.y1),
            foot + Vec3{s.x, s.y, s.z}, s.layers};
}

void hang_picture(const WorldMap& world, const PlacedScreen& screen, TerrainMesh* mesh) {
    constexpr float kApart = 0.05f;  // px between two layers of it
    for (int ty = static_cast<int>(std::floor(screen.y0 / kTile)); static_cast<float>(ty) * kTile < screen.y1; ++ty) {
        for (int tx = static_cast<int>(std::floor(screen.x0 / kTile)); static_cast<float>(tx) * kTile < screen.x1; ++tx) {
            const WorldCell* cell = world.cell(tx, ty);
            if (!cell) continue;
            float forward = 0.0f;
            for (int bg = 3; bg >= 0; --bg) {
                if (screen.layers != 0 && (screen.layers & 1 << bg) == 0) continue;
                if (!cell->entry[bg] || !world.world_layer(bg) || world.light_layer(bg)) continue;
                hang_tile(screen, tx, ty, cell->entry[bg], forward, mesh);
                forward += kApart;
            }
        }
    }
}

}  // namespace log2v
