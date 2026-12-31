// Tile colour families: picking replacement ground by what it looks like
// rather than by which tile entry repeats most. Host-agnostic.
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <vector>

namespace log2v {

// Two tiles are the same ground family when their mean colours lie within
// this RGB distance. Measured on the city park: grass tiles span
// (80,115,6)..(154,172,32) (chained within ~60), the white pavement sits near
// (231..248, 225..241, 219..235), more than 180 away from any grass.
inline constexpr int kColourFamilyDistance = 64;

// Mean RGB (0xAARRGGBB, AA = opaque pixel count 0..64) of each of the 1024 BG
// tiles of `sig_pixels` (8x8 RGBA per tile, TileArray::sig_pixels); empty without pixels.
inline std::vector<std::uint32_t> tile_mean_colours(const std::vector<std::uint8_t>& sig_pixels) {
    constexpr std::size_t kTiles = 1024, kTileBytes = 256;
    std::vector<std::uint32_t> out;
    if (sig_pixels.size() < kTiles * kTileBytes) return out;
    out.resize(kTiles);
    for (std::size_t t = 0; t < kTiles; ++t) {
        const std::uint8_t* px = sig_pixels.data() + t * kTileBytes;
        unsigned r = 0, g = 0, b = 0, op = 0;
        for (std::size_t p = 0; p < 64; ++p) {
            r += px[p * 4];
            g += px[p * 4 + 1];
            b += px[p * 4 + 2];
            if (px[p * 4 + 3] != 0) ++op;
        }
        out[t] = (op << 24) | ((r / 64) << 16) | ((g / 64) << 8) | (b / 64);
    }
    return out;
}

inline int tile_opacity(std::uint32_t c) { return static_cast<int>((c >> 24) & 0xFFu); }

inline bool same_colour_family(std::uint32_t a, std::uint32_t b) {
    const int dr = static_cast<int>((a >> 16) & 0xFF) - static_cast<int>((b >> 16) & 0xFF);
    const int dg = static_cast<int>((a >> 8) & 0xFF) - static_cast<int>((b >> 8) & 0xFF);
    const int db = static_cast<int>(a & 0xFF) - static_cast<int>(b & 0xFF);
    return dr * dr + dg * dg + db * db <= kColourFamilyDistance * kColourFamilyDistance;
}

// How many sampled cells (`counts`: tile entry -> cells) look like `entry`.
// A textured ground (grass drawn from many tiles, each rare) then outvotes a
// path built from a few repeating tiles. Without colours: the entry's own count.
inline int colour_family_count(std::uint16_t entry, const std::map<std::uint16_t, int>& counts,
                               const std::uint32_t* tile_rgb) {
    if (!tile_rgb) {
        const auto it = counts.find(entry);
        return it != counts.end() ? it->second : 0;
    }
    const std::uint32_t c = tile_rgb[entry & 0x3FFu];
    int sum = 0;
    for (const auto& [e, n] : counts) {
        if (same_colour_family(c, tile_rgb[e & 0x3FFu])) sum += n;
    }
    return sum;
}

// The sampled entry of the most common colour family (ties: its own count);
// 0 when nothing was sampled.
inline std::uint16_t pick_by_colour_family(const std::map<std::uint16_t, int>& counts,
                                           const std::uint32_t* tile_rgb) {
    std::uint16_t best = 0;
    int best_family = -1, best_own = -1;
    for (const auto& [e, n] : counts) {
        const int family = colour_family_count(e, counts, tile_rgb);
        if (family > best_family || (family == best_family && n > best_own)) {
            best = e;
            best_family = family;
            best_own = n;
        }
    }
    return best;
}

}  // namespace log2v
