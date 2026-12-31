// Holes in the cliffs of a planned map: the mouth of a cave, and the way under an arch of
// rock.
//
// On the walk map such a hole is a gap in the rock, if he may enter it at all, and
// nothing says there that rock goes on over it. The picture does.
#pragma once

#include <vector>

#include "voxel/TerrainPlan.h"

namespace log2v {

struct PlanHole {
    int x0 = 0, x1 = 0;     // its columns, inclusive
    int top = 0, foot = 0;  // its rows: of its highest pixels, and the last one before the rock beside it ends
    bool cave = false;      // it leads into the dark
};

// The decoder is to see the cliff as if it had none: how high it is does not depend on
// them, nor on whether the game has opened them yet.
void close_holes(const std::vector<PlanHole>& holes, PlanMap* map);
// Opens them again under the rock it has laid there (PlanCell::vault). The way under an
// arch goes over from the ground before it to that behind.
void vault_holes(std::vector<PlanHole>* holes, TerrainPlan* plan);

}  // namespace log2v
