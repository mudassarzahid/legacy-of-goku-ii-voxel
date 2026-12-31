// The rock round the floor of a cave.
//
// The game paints a cave as its floor and the wall behind it in the middle of black, with a rim of
// stones along the front. Built as painted that is a curtain behind a sheet. Here the hollow is
// closed: from the ends of the wall the rock comes down along both sides to a low rim of boulders
// in front, over which one looks in.
#pragma once

#include <cstdint>
#include <vector>

namespace log2v {

enum class CaveCell : std::uint8_t {
    Void,   // nothing is painted
    Floor,  // he walks there, or something stands there
    Wall,   // the picture shows rock standing there
    Clear,  // the way out: nothing may stand in it
};

struct CaveGrid {
    int w = 0, h = 0;                // tiles
    int x0 = 0, y0 = 0;              // of its first one on the map: the shapes hang on that
    std::vector<CaveCell> cells;
    std::vector<std::int16_t> top;   // of the walls and the floor, tiles; -1 elsewhere
    // The painted holes in its walls: where the wall stands, a pixel column of the grid, and how
    // high it is open there.
    struct Opening {
        int row = 0, px = 0, tall = 0;  // tile, px, px
        bool lit = false;               // it leads into the open, not into the dark
    };
    std::vector<Opening> openings;

    std::size_t at(int x, int y) const { return static_cast<std::size_t>(y * w + x); }
    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < w && y < h; }
};

class CaveRock {
public:
    explicit CaveRock(const CaveGrid& cave);

    // Whether rock stands in a cell that is no wall.
    bool stands(int x, int y) const { return tall_[cave_.at(x, y)] >= 0.0f && cave_.cells[cave_.at(x, y)] != CaveCell::Wall; }
    // How high, in px, at a pixel of the grid.
    float height(int px, int pz) const;

    // The walls run smoothly where the picture steps from tile to tile. How far north of the south
    // edge of cell (x, y) its wall begins in pixel column px.
    float set_back(int x, int y, int px) const;

private:
    void come_down();
    float tall_at(int x, int y) const;

    const CaveGrid& cave_;
    std::vector<float> tall_;  // tiles; -1: none
};

// How much light is left `up` px over the floor of a cave: the roof is lost in the dark, and so is the
// bottom of a chasm in it that is `chasm` px deep.
float cave_light(float up, float chasm = 0.0f);

}  // namespace log2v
