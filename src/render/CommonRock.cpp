#include "render/CommonRock.h"

#include <algorithm>
#include <array>
#include <bitset>
#include <cstddef>
#include <unordered_map>
#include <vector>

#include "assets/Signature.h"
#include "gba/TileMaterial.h"
#include "render/Atlas.h"
#include "scene/WorldMap.h"

namespace log2v {
namespace {

constexpr int kTiles = 1024;

// The tiles of a map that are rock of a cliff all over.
std::bitset<kTiles> plain_rock(const AssetPack& assets, const std::uint8_t* vram, const std::vector<std::uint8_t>& pixels) {
    constexpr int kLit = -20;  // rock_evidence: the colours of lit rock too
    std::bitset<kTiles> plain;
    for (std::size_t t = 0; t < static_cast<std::size_t>(kTiles); ++t) {
        const std::uint8_t* entries = vram + t * 64;
        if (!std::all_of(entries, entries + 64, [](std::uint8_t e) { return e != 0 && rock_evidence(e) > kLit; })) continue;
        const std::uint64_t signature = pixel_signature(pixels.data() + t * 256, 8, 8);
        plain[t] = std::any_of(assets.cliffs().begin(), assets.cliffs().end(), [&](const CliffOverride& kit) {
            return !kit.cave && std::binary_search(kit.tiles.begin(), kit.tiles.end(), signature);
        });
    }
    return plain;
}

// The entry seen at a cell, under its light layers.
std::uint16_t seen_entry(const WorldMap& world, const WorldCell& cell) {
    int best = -1;
    for (int bg = 0; bg < 4; ++bg) {
        if (cell.entry[static_cast<std::size_t>(bg)] == 0 || !world.world_layer(bg) || world.light_layer(bg)) continue;
        if (best < 0 || world.bg_priority(bg) < world.bg_priority(best)) best = bg;
    }
    return best < 0 ? std::uint16_t{0} : cell.entry[static_cast<std::size_t>(best)];
}

}  // namespace

std::shared_ptr<const RockPicture> find_common_rock(const FieldAreaIndex& index, const AssetPack& assets, const std::uint8_t* palette_512) {
    constexpr int kFewest = 80;  // cells of it
    if (!assets.has_cliffs()) return nullptr;
    FieldAreaIndex reader = index;
    for (const AreaSpec& area : index.areas()) {
        std::array<std::uint8_t, 64 * 1024> vram{};
        std::bitset<kTiles> animated;
        if (!reader.decode_tileset(area, &vram, &animated)) continue;
        const std::vector<std::uint8_t> pixels = TileArray::decode_raw(vram.data(), palette_512);
        const std::bitset<kTiles> plain = plain_rock(assets, vram.data(), pixels);
        WorldMap world;
        if (plain.count() < 8 || !world.load_from_rom(area, reader, {.edge_fill = false})) continue;

        const int w = area.map_w / 8, h = area.map_h / 8;
        const auto size = static_cast<std::size_t>(w * 8) * static_cast<std::size_t>(h * 8);
        std::vector<std::uint8_t> paint(size, 0);
        RockSource source{w, h, &paint, std::vector<std::uint64_t>(static_cast<std::size_t>(w * h), 0), {}, {}};
        std::vector<std::uint32_t> colours;
        std::unordered_map<std::uint32_t, std::uint8_t> entry_of;
        int cells = 0;
        for (int c = 0; c < w * h; ++c) {
            const WorldCell* cell = world.cell(c % w, c / w);
            const std::uint16_t e = cell ? seen_entry(world, *cell) : std::uint16_t{0};
            if (e == 0 || !plain[e & 0x3FFu]) continue;
            ++cells;
            source.rock[static_cast<std::size_t>(c)] = ~0ull;
            for (int p = 0; p < 64; ++p) {
                const int x = (e & 0x0400u) != 0 ? 7 - p % 8 : p % 8, y = (e & 0x0800u) != 0 ? 7 - p / 8 : p / 8;
                const std::uint8_t* t = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256 + static_cast<std::size_t>(y * 8 + x) * 4;
                const std::uint32_t rgba = static_cast<std::uint32_t>(t[0]) | static_cast<std::uint32_t>(t[1]) << 8 | static_cast<std::uint32_t>(t[2]) << 16 | 0xFF000000u;
                const auto [it, fresh] = entry_of.try_emplace(rgba, static_cast<std::uint8_t>(colours.size() + 1));
                if (fresh) {
                    colours.push_back(rgba);
                    source.light.push_back(static_cast<std::uint8_t>((t[0] * 77 + t[1] * 150 + t[2] * 29) >> 8));
                }
                const std::size_t i = static_cast<std::size_t>(c / w * 8 + p / 8) * static_cast<std::size_t>(w * 8) + static_cast<std::size_t>(c % w * 8 + p % 8);
                paint[i] = it->second;
            }
        }
        if (cells < kFewest) continue;
        source.stone = source.rock;
        const RockTexture grown = grow_rock_texture(source);
        if (grown.empty()) continue;
        auto rock = std::make_shared<RockPicture>();
        rock->w = grown.w;
        rock->h = grown.h;
        rock->rgba.reserve(grown.paint.size());
        for (const std::uint8_t at : grown.paint) rock->rgba.push_back(colours[at - 1u]);
        return rock;
    }
    return nullptr;
}

}  // namespace log2v
