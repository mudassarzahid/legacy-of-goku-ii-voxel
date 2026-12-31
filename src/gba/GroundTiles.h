// Identifies BG ground tiles: tiles the walker crosses somewhere in the ROM.
// Maps share tile banks, so blocked outdoor ground shares tiles walked elsewhere
// (85% of blocked outdoor ground across all maps, docs/game-format.md).
#pragma once

#include <bitset>
#include <cstdint>
#include <unordered_map>

#include "gba/FieldAreas.h"
#include "core/BuildCache.h"

namespace log2v {

class GroundTiles {
public:
    GroundTiles(FieldAreaIndex& index, const BuildCache& cache);

    // Those of a 64 KiB block of 8bpp tiles that are ground.
    std::bitset<1024> of(const std::uint8_t* char_block) const;
    std::uint64_t cache_key() const { return key_; }
    const std::uint8_t* rom() const { return rom_; }

private:
    struct Placed {
        std::uint32_t walked = 0, all = 0;  // cells it is the topmost tile of, under the walker
    };
    void count(FieldAreaIndex& index, const AreaSpec& area);

    const std::uint8_t* rom_ = nullptr;
    std::uint64_t key_ = 0;
    // By the tile's pixels, which is all a tile block says of it; no two of the
    // ROM's 42,919 tiles are the same picture.
    std::unordered_map<std::uint64_t, Placed> placed_;
};

}  // namespace log2v
