// Classifies 8bpp BG tile pixels by their fixed ROM field palette (FieldPalette.h).
// Measured over 249 outdoor maps, blocked cliff cells vs walked ground (docs/game-format.md):
//
//   entry   27 (brown)   94 (brown)   14 (near black)   95 (dark brown)
//   cliff     10.1%        14.0%          4.5%              0.7%
//   ground     0.2%         1.5%          0.4%              0.2%
#pragma once

#include <array>
#include <bitset>
#include <cstdint>
#include <vector>

namespace log2v {

struct TileMaterials {
    static constexpr int kTiles = 1024;
    // Bit y * 8 + x of tile t, unflipped.
    using Masks = std::array<std::uint64_t, kTiles>;
    Masks opaque{};
    Masks rock{};      // 14, 27, 94, 95
    Masks shaded{};    // 14, 27: rock on the side away from the light
    Masks lit{};       // 21, 22, 91, 92: rock in the light
    Masks rim{};       // 175: the pale stones lining a plateau's edges
    Masks leaves{};    // crowns and bushes
    Masks falling{};   // 72, 73: the streaks of falling water
    Masks ice{};       // 66, 67: the frozen lakes of area 13, and nothing else
    Masks dark{};      // 1, 13, 14, 102: black to dark grey, a cave's mouth and the cracks in rock
    // Tiles of ground (gba/GroundTiles.h). One of a single colour is not
    // counted: plain white is a floor here and a tower's wall there.
    std::bitset<kTiles> ground;
    // The tiles themselves: palette entry of pixel y * 8 + x of tile t at
    // t * 64 + y * 8 + x.
    std::vector<std::uint8_t> pixels;
};

// How much a palette entry speaks for rock (above 0) or ground (below): ten
// times the log of how much more often it paints blocked cliff cells than cells
// the walker crosses, over the 249 outdoor maps. 0: seen as much on either.
int rock_evidence(std::uint8_t entry);
// Whether the stones that line a plateau's edge are painted with an entry. Of
// the pixels within two of their outlines (175) nine in ten are; sand shares some.
bool is_rim_stone(std::uint8_t entry);

// `char_block`: 64 KiB of 8bpp BG tiles, as VRAM holds them. `ground`: those the
// walker crosses somewhere in the game.
TileMaterials measure_tile_materials(const std::uint8_t* char_block, const std::bitset<TileMaterials::kTiles>& ground);

// A tile's pixel mask as a tilemap entry draws it (its flip bits applied).
inline std::uint64_t flipped_tile_mask(std::uint64_t mask, bool flip_x, bool flip_y) {
    if (flip_x) {
        mask = ((mask >> 1) & 0x5555555555555555ull) | ((mask & 0x5555555555555555ull) << 1);
        mask = ((mask >> 2) & 0x3333333333333333ull) | ((mask & 0x3333333333333333ull) << 2);
        mask = ((mask >> 4) & 0x0F0F0F0F0F0F0F0Full) | ((mask & 0x0F0F0F0F0F0F0F0Full) << 4);
    }
    if (flip_y) {
        mask = ((mask >> 8) & 0x00FF00FF00FF00FFull) | ((mask & 0x00FF00FF00FF00FFull) << 8);
        mask = ((mask >> 16) & 0x0000FFFF0000FFFFull) | ((mask & 0x0000FFFF0000FFFFull) << 16);
        mask = (mask >> 32) | (mask << 32);
    }
    return mask;
}

}  // namespace log2v
