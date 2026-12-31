// The ground of a map going on past its edges, for a scene whose model needs more of it than the
// map has. Host-agnostic.
#pragma once

#include <vector>

#include "scene/WorldMap.h"
#include "voxel/Terrain.h"

namespace log2v {

// Lays it round the map and in its empty cells, in the pattern of the map's rows from `plain_from`
// (world tile) on, where nothing but ground is drawn. The far plane takes its most common tile.
void lay_ground_beyond(const WorldMap& world, const TerrainConfig& cfg, int plain_from, TerrainMesh* mesh);

}  // namespace log2v
