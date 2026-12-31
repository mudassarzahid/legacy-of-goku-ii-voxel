#include "render/DistantVista.h"

#include <algorithm>

#include "render/ParallaxRelief.h"
#include "render/SpaceBackdrop.h"

namespace log2v {

ParallaxVista detect_parallax_vista(const Scene& scene, const FrameSnapshot& snapshot,
                                    const WorldMap& world, const std::uint8_t* palette) {
    if (!palette) palette = snapshot.palette.data();
    ParallaxVista out{};
    if (!scene.field || !world.valid()) return out;

    // Look for enabled, non-blended parallax layers (world_layer == false).
    int parallax_mask = 0;
    for (int bg = 0; bg < 4; ++bg) {
        const BgLayer& l = scene.layers[bg];
        if (!l.enabled || l.blended || world.world_layer(bg)) continue;
        if (l.filled < 120) continue;
        parallax_mask |= (1 << bg);
    }
    if (parallax_mask == 0) return out;

    // Sample rendered GBA palette colors from the parallax layers to distinguish
    // bright outdoor panoramas (West City, valleys) from dark cave backdrops.
    int total_px = 0, urban_px = 0;
    double luma_sum = 0.0;
    for (int bg = 0; bg < 4; ++bg) {
        if ((parallax_mask & (1 << bg)) == 0) continue;
        const BgLayer& l = scene.layers[bg];
        // Four samples from alternate tiles suffice for the palette ratios.
        for (int i = 0; i < 32 * 32; i += 2) {
            const std::uint16_t e = l.entries[static_cast<std::size_t>(i)];
            const int tile_idx = e & 0x3FF;
            if (tile_idx == 0) continue;
            const std::uint32_t addr =
                static_cast<std::uint32_t>(l.char_base) +
                static_cast<std::uint32_t>(tile_idx) * (l.color256 ? 64u : 32u);
            if (addr + (l.color256 ? 64u : 32u) > snapshot.vram.size()) continue;
            const int pal_bank = (e >> 12) & 0xF;
            // Sample 4 pixels inside each tile.
            for (const int p : {9, 21, 42, 54}) {
                int cidx = 0;
                if (l.color256) {
                    cidx = snapshot.vram[addr + static_cast<std::uint32_t>(p)];
                } else {
                    const std::uint8_t byte = snapshot.vram[addr + static_cast<std::uint32_t>(p / 2)];
                    cidx = (p & 1) ? (byte >> 4) : (byte & 0xF);
                    if (cidx != 0) cidx += pal_bank * 16;
                }
                if (cidx == 0 || cidx >= 256) continue;
                const std::uint16_t bgr = static_cast<std::uint16_t>(
                    palette[static_cast<std::size_t>(cidx) * 2u] |
                    (palette[static_cast<std::size_t>(cidx) * 2u + 1u] << 8));
                const int r = ((bgr) & 31) * 255 / 31;
                const int g = ((bgr >> 5) & 31) * 255 / 31;
                const int b = ((bgr >> 10) & 31) * 255 / 31;
                luma_sum += 0.299 * r + 0.587 * g + 0.114 * b;
                ++total_px;
                const bool bright_white = r >= 185 && g >= 185 && b >= 185;
                const bool lavender = b >= 150 && r >= 115 && b > g + 18;
                const bool sky_glass = b >= 175 && g >= 145;
                if (bright_white || lavender || sky_glass) ++urban_px;
            }
        }
    }
    if (total_px < 64) return out;
    const double mean_luma = luma_sum / static_cast<double>(total_px);
    if (mean_luma < 55.0) return out;  // dark cave / night backdrop

    const double urban_ratio = static_cast<double>(urban_px) / static_cast<double>(total_px);
    return make_vista(urban_ratio >= 0.30 ? VistaKind::WestCity : VistaKind::Valley, world);
}

ParallaxVista make_vista(VistaKind kind, const WorldMap& world) {
    ParallaxVista out{};
    out.kind = kind;
    int rx0 = 0, ry0 = 0, rx1 = 0, ry1 = 0;
    if (world.rom_extent(&rx0, &ry0, &rx1, &ry1) || world.map_box(&rx0, &ry0, &rx1, &ry1)) {
        // The ROM rectangle is padded to whole chunks. Fit the facade
        // to the broad occupied rows, excluding doorways and window trim.
        if (kind == VistaKind::WestCity && world.has_walk()) {
            int left = rx1, right = rx0, north = ry1, south = ry0;
            for (int z = ry0; z < ry1; ++z) {
                int a = rx1, b = rx0;
                for (int x = rx0; x < rx1; ++x) {
                    if (world.walk(x, z) != Walk::Open) continue;
                    a = std::min(a, x);
                    b = x + 1;
                }
                if ((b - a) * 3 < rx1 - rx0) continue;
                left = std::min(left, a);
                right = std::max(right, b);
                north = std::min(north, z);
                south = z + 1;
            }
            if (right > left) {
                rx0 = left;
                rx1 = right;
                ry0 = north;
                ry1 = south;
            }
        }
        out.map_x0 = static_cast<float>(rx0) * 8.0f;
        out.map_x1 = static_cast<float>(rx1) * 8.0f;
        out.map_z0 = static_cast<float>(ry0) * 8.0f;
        out.map_z1 = static_cast<float>(ry1) * 8.0f;
    }
    return out;
}

ParallaxVista rom_vista(const AreaSpec& area, FieldAreaIndex& index, const WorldMap& world,
                        const std::uint8_t* palette, bool* overlook, bool* clouds) {
    const RomBackdrop back = rom_backdrop(area, index, world, palette);
    *overlook = back.landscape.active();
    if (clouds) *clouds = back.clouds;
    return *overlook ? back.landscape : back.window;
}

const char* vista_name(VistaKind kind) {
    switch (kind) {
    case VistaKind::WestCity: return "west_city";
    case VistaKind::Valley: return "valley";
    case VistaKind::CoastalCity: return "coastal_city";
    case VistaKind::Canyon: return "canyon";
    case VistaKind::AutumnValley: return "autumn_valley";
    case VistaKind::None: break;
    }
    return nullptr;
}

RomBackdrop rom_backdrop(const AreaSpec& area, FieldAreaIndex& index, const WorldMap& world,
                         const std::uint8_t* palette, ParallaxLand* below) {
    RomBackdrop out;
    Scene scene{};
    scene.field = true;
    bool found = false;
    for (int i = 0; i < 4; ++i) {
        const auto& src = area.layers[i];
        auto& bg = scene.layers[i];
        bg.priority = src.priority;
        if (!src.parallax || src.blended) continue;
        auto& layer = scene.memory.layers[i];
        layer.valid = layer.parallax = true;
        layer.map_cols = src.cols;
        layer.map_chunks = src.chunks;
        bg.enabled = bg.color256 = true;
        for (auto address : src.chunks) {
            if (!address) continue;
            const auto* chunk = index.decode_chunk(address);
            if (!chunk) continue;
            const int count = static_cast<int>(std::count_if(chunk->begin(), chunk->end(),
                                                              [](auto e) { return e != 0; }));
            if (count > bg.filled) {
                bg.entries = *chunk;
                bg.filled = count;
                found = true;
            }
        }
    }
    if (!found) return out;
    FrameSnapshot snapshot{};
    snapshot.rom = index.rom();
    snapshot.rom_size = index.rom_size();
    std::array<std::uint8_t, 65536> tiles{};
    std::bitset<1024> animated;
    if (!index.decode_tileset(area, &tiles, &animated)) return out;
    std::copy(tiles.begin(), tiles.end(), snapshot.vram.begin());
    std::copy_n(palette, 512, snapshot.palette.begin());
    // In the order the live frame decides (RendererFrame): space first, then
    // the land a parallax layer shows, then a room's window.
    if (detect_space_backdrop(scene, snapshot, world).active) {
        out.space = true;
        return out;
    }
    ParallaxLand own;
    ParallaxLand& land = below ? *below : own;
    update_parallax_land(scene, snapshot, world, nullptr, &land);
    out.clouds = land.clouds;
    if (land.vista != VistaKind::None) {
        out.landscape = make_vista(land.vista, world);
        return out;
    }
    out.relief = land.active();
    out.window = detect_parallax_vista(scene, snapshot, world);
    return out;
}

const char* rom_backdrop_name(const RomBackdrop& back, bool indoors) {
    if (back.space) return "space";
    if (back.landscape.active()) return vista_name(back.landscape.kind);
    if (indoors) return vista_name(back.window.kind);
    return back.relief ? "relief" : nullptr;
}

}  // namespace log2v
