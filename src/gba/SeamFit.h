// Refines stitched map edge alignment by matching painted border colours.
// Some exit coordinates sit 1..3 cells off where cliffs and paths continue;
// across 209 stitched borders, 152 keep exit alignment and 18 shift by 1..3 cells.
#pragma once

#include <array>
#include <cstdint>
#include <vector>

namespace log2v {

// One of the outermost cells of a map along an edge: how many of its 64 pixels show each
// palette entry, 0 nothing at all.
using EdgeCell = std::array<std::uint8_t, 256>;

// How many cells further along the edge than `at` the other map begins; 0 where that is as
// good, or where more than one place is.
int seam_shift(const std::vector<EdgeCell>& own, const std::vector<EdgeCell>& other, int at);

}  // namespace log2v
