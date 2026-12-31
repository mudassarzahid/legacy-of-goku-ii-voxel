// Rock for the walls no picture shows, grown from the rock a map does paint.
//
// The game draws a cliff only where it faces the viewer; a side of it is an edge a
// tile wide. One column of that art along a whole wall is a streak, and a few tiles of
// it over and over are bricks. So pieces of the painted rock are laid side by side,
// each chosen to fit those beside it and joined to them along the line where the two
// differ least (image quilting). The result goes on without a seam in both directions.
#pragma once

#include <cstdint>
#include <vector>

namespace log2v {

struct RockTexture {
    int w = 0, h = 0;
    std::vector<std::uint8_t> paint;  // as in RockSource, row by row

    bool empty() const { return paint.empty(); }
};

// The same as a picture of its own, for other maps than the one it was grown from.
struct RockPicture {
    int w = 0, h = 0;
    std::vector<std::uint32_t> rgba;  // red in the lowest byte
};

// A map's picture, w x h cells of 8 x 8 pixels.
struct RockSource {
    int w = 0, h = 0;
    const std::vector<std::uint8_t>* paint = nullptr;  // per pixel, an entry of `light` counted from 1; 0: none
    // Per cell, a bit y * 8 + x to a pixel: rock of a cliff, which a piece can be cut from,
    // and what of it is in the colours of rock.
    std::vector<std::uint64_t> rock, stone;
    std::vector<std::uint8_t> light;  // how light each paint is, 0..255
    int others = 16;  // of a piece, one pixel in so many at the most is not: a tuft, or snow
};

// Rock enough for a texture that does not repeat itself, or with `any` whatever there is.
// The same picture gives the same texture; empty if it shows too little.
RockTexture grow_rock_texture(const RockSource& source, bool any = false);

}  // namespace log2v
