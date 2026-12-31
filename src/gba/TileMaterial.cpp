#include "gba/TileMaterial.h"

#include <algorithm>
#include <cstddef>
#include <initializer_list>

namespace log2v {

int rock_evidence(std::uint8_t entry) {
    switch (entry) {
        case 27: return 40;
        case 14: return 29;
        case 94: return 28;
        case 95: return 26;
        case 102: return 15;
        case 26: return 13;
        case 101: return 10;
        case 1: return 5;
        // Lit rock, rim stones, sand and dirt share these.
        case 0: case 5: case 21: case 22: case 92: case 93: case 100: case 175: return 0;
        case 91: return -6;
        case 24: return -12;
        default: return -25;
    }
}

bool is_rim_stone(std::uint8_t entry) {
    switch (entry) {
        case 14: case 21: case 22: case 27: case 28: case 91: case 92: case 93: case 94: case 95: case 98: case 100:
        case 175: case 180: case 205: case 210: case 234: case 238: case 240: return true;
        default: return false;
    }
}

TileMaterials measure_tile_materials(const std::uint8_t* char_block, const std::bitset<TileMaterials::kTiles>& ground) {
    TileMaterials m;
    if (!char_block) return m;
    m.pixels.assign(char_block, char_block + static_cast<std::size_t>(TileMaterials::kTiles) * 64);
    std::array<TileMaterials::Masks*, 8> kinds{&m.rock, &m.shaded, &m.lit, &m.rim, &m.leaves, &m.falling, &m.ice, &m.dark};
    std::array<std::uint8_t, 256> paint{};  // bit k: entry belongs to kinds[k]
    const auto belongs = [&](std::size_t k, std::initializer_list<int> entries) {
        for (const int e : entries) paint[static_cast<std::size_t>(e)] |= static_cast<std::uint8_t>(1u << k);
    };
    belongs(0, {14, 27, 94, 95});
    belongs(1, {14, 27});
    belongs(2, {21, 22, 91, 92});
    belongs(3, {175});
    belongs(4, {4, 37, 38, 39, 40, 41, 42, 43, 44, 83, 84, 109, 120, 132});
    belongs(5, {72, 73});
    belongs(6, {66, 67});
    belongs(7, {1, 13, 14, 102});
    for (std::size_t t = 0; t < TileMaterials::kTiles; ++t) {
        const std::uint8_t* px = char_block + t * 64;
        m.ground[t] = ground[t] && std::any_of(px, px + 64, [px](std::uint8_t entry) { return entry != px[0]; });
        for (std::size_t i = 0; i < 64; ++i) {
            const std::uint8_t entry = px[i];
            const std::uint64_t bit = 1ull << i;
            if (entry != 0) m.opaque[t] |= bit;
            for (std::size_t k = 0; k < kinds.size(); ++k) {
                if ((paint[entry] >> k) & 1u) (*kinds[k])[t] |= bit;
            }
        }
    }
    return m;
}

}  // namespace log2v
