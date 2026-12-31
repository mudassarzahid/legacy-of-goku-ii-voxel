// Free-standing walls of a planned map (HeightModel::planned) that the object stages of
// HeightObjects.cpp leave lying.
#pragma once

#include <vector>

namespace log2v {

struct WallCell {
    bool known = false;    // the map shows something
    bool open = false;     // he walks there
    bool built = false;    // neither ground, water, rock nor leaves; over him where he walks
    bool masonry = false;  // of that, on a layer over the walker: the browns of rock, but no tile of a cliff
    bool model = false;    // a pack model stands there
};

struct WallPart {
    int cell = 0;
    int height = 0;  // tiles
    int foot = 0;    // the lowest row of the wall in its column
};

// The cells of a w * h map that are part of such a wall. One has ground before it that he
// may not enter: it is drawn over the floor behind it, down to a blocked foot. The object
// stages stand only what has his floor before it, and the plan would take its coping for the
// edge of the ground beyond. The other is built on to that and runs away from the viewer,
// who sees nothing but its coping. It is as high, and a tower in it (a model) hides a bit of
// its top.
std::vector<WallPart> find_walls(int w, int h, const std::vector<WallCell>& cells);

}  // namespace log2v
