#include "gba/GroundTiles.h"

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstring>
#include <span>
#include <vector>

#include "gba/FieldChunks.h"
#include "core/Hash.h"

namespace log2v {
namespace {

std::uint64_t picture_of(const std::uint8_t* char_block, std::size_t tile) {
    std::uint64_t hash = 14695981039346656037ull;
    for (std::size_t row = 0; row < 8; ++row) {
        std::uint64_t pixels = 0;
        std::memcpy(&pixels, char_block + tile * 64 + row * 8, 8);
        hash = (hash ^ pixels) * 1099511628211ull;
        hash ^= hash >> 32;
    }
    return hash;
}

}  // namespace

void GroundTiles::count(FieldAreaIndex& index, const AreaSpec& area) {
    constexpr int kChunk = 32;
    std::array<std::uint8_t, 64 * 1024> tiles{};
    std::bitset<1024> animated;
    std::array<std::uint8_t, kWalkBytes> walk{};
    if (!index.decode_tileset(area, &tiles, &animated) || !index.decode_walk_map(area, &walk)) return;
    std::array<std::uint64_t, 1024> picture{};
    for (std::size_t t = 0; t < picture.size(); ++t) picture[t] = picture_of(tiles.data(), t);
    // Layers front to back; the first tile found on a cell is the one seen.
    std::vector<int> order;
    for (int bg = 0; bg < 4; ++bg) {
        const AreaLayerSpec& l = area.layers[static_cast<std::size_t>(bg)];
        const bool map = !l.parallax && !l.blended && l.cols > 0 && l.rows > 0;
        if (map && l.chunks.size() == static_cast<std::size_t>(l.cols * l.rows)) order.push_back(bg);
    }
    std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
        return area.layers[static_cast<std::size_t>(a)].priority < area.layers[static_cast<std::size_t>(b)].priority;
    });
    FieldChunkCache chunks;
    const int w = std::min(area.map_w / 8, kWalkCells), h = std::min(area.map_h / 8, kWalkCells);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            for (const int bg : order) {
                const AreaLayerSpec& l = area.layers[static_cast<std::size_t>(bg)];
                const int mx = x + l.off_x / 8, my = y + l.off_y / 8;
                if (mx < 0 || my < 0 || mx >= l.cols * kChunk || my >= l.rows * kChunk) continue;
                const std::uint32_t at = l.chunks[static_cast<std::size_t>(my / kChunk * l.cols + mx / kChunk)];
                const FieldChunk* chunk = at ? chunks.get(index.rom(), index.rom_size(), at) : nullptr;
                const std::uint16_t e = chunk ? (*chunk)[static_cast<std::size_t>(my % kChunk * kChunk + mx % kChunk)] : std::uint16_t{0};
                if (!e) continue;
                if (l.priority >= 2) {  // under the walker
                    Placed& p = placed_[picture[e & 0x3FFu]];
                    ++p.all;
                    p.walked += (walk[static_cast<std::size_t>(y * (kWalkCells / 8) + x / 8)] >> (x % 8)) & 1u;
                }
                break;
            }
        }
    }
}

GroundTiles::GroundTiles(FieldAreaIndex& index, const BuildCache& cache) : rom_(index.rom()) {
    struct Record {
        std::uint64_t picture;
        Placed counts;
    };
    static_assert(sizeof(Record) == 16);
    key_ = cache.enabled() ? hash_bytes(rom_, index.rom_size(), 0x47524F554E440001ull) : 0;
    std::vector<std::byte> bytes;
    const auto limit = index.areas().size() * 1024 * sizeof(Record);
    if (cache.read(key_, limit, &bytes) && bytes.size() % sizeof(Record) == 0) {
        placed_.reserve(bytes.size() / sizeof(Record));
        for (std::size_t offset = 0; offset < bytes.size(); offset += sizeof(Record)) {
            Record r{};
            std::memcpy(&r, bytes.data() + offset, sizeof r);
            placed_.emplace(r.picture, r.counts);
        }
        return;
    }
    for (const AreaSpec& area : index.areas()) count(index, area);
    if (!cache.enabled()) return;
    std::vector<Record> records;
    records.reserve(placed_.size());
    for (const auto& [picture, counts] : placed_) records.push_back({picture, counts});
    const auto data = std::as_bytes(std::span(records));
    cache.write(key_, {data.begin(), data.end()});
}

std::bitset<1024> GroundTiles::of(const std::uint8_t* char_block) const {
    std::bitset<1024> ground;
    for (std::size_t t = 0; t < ground.size(); ++t) {
        const auto it = placed_.find(picture_of(char_block, t));
        // A door or a stair is walked on here and there; ground is one cell in
        // twenty at the least.
        if (it != placed_.end()) ground[t] = it->second.walked >= 8 && it->second.walked * 20 > it->second.all;
    }
    return ground;
}

}  // namespace log2v
