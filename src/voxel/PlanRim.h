// The open side of a field that lies high above the land seen past it.
//
// The map draws nothing there, and of the cliff that goes down to that land only as much
// as its picture has room for. The decoder, which looks for a foot, takes that for low
// rock with more ground before it. Here it becomes one cliff again, from the edge of the
// ground down to the land.
#pragma once

#include <cstdint>
#include <vector>

#include "voxel/TerrainPlan.h"

namespace log2v {

// Tiles from the lowest ground of a field down to where such a cliff ends: a tile under
// the land (kReliefDepth in render/ParallaxRelief.h).
constexpr int kLandBelow = 21;
// How far the cliff leans out on its way there, px.
constexpr int kRimLean = 24;

// Rock that goes down there. Its `terrace` is the level of the ground it comes down from.
inline bool hangs(const PlanCell& p) { return p.kind == PlanCell::Kind::Rock && p.level == -kLandBelow; }

// What lies past the ground of a map with land far below it. `spanned`: cells of a bridge
// over the open side, which stand on nothing: its deck and, 2, what is beside that.
void hang_rim(const PlanMap& map, const std::vector<std::uint8_t>& spanned, TerrainPlan* plan);

}  // namespace log2v
