#pragma once

// The body of a field floating in space (an asteroid). The game
// draws it from straight above: a bright walkable top and a darkening rim
// where the rock curves away out of sight. The voxel view keeps the art flat
// where the walker goes, bends the rim down like the shoulder of a sphere,
// and closes the body with a faceted underside hanging from the outline, so
// orbiting the camera shows a rock in the void instead of a painted slab.

#include <array>
#include <cstdint>
#include <vector>

#include "render/Mesh.h"
#include "scene/WorldMap.h"
#include "voxel/HeightModel.h"

namespace log2v {

struct TerrainMesh;

struct FloatingRock {
    int x0 = 0, y0 = 0, w = 0, h = 0;  // the solved window (world tiles)
    // Per cell corner ((w + 1) x (h + 1)): how far (px) the top surface sinks.
    std::vector<float> drop;
    // The underside in world px (x east, y up, z south): outward quads in the
    // dome's layout, coloured from `palette` (0xAABBGGRR, .vox style).
    std::vector<Vertex> underside;
    std::array<std::uint32_t, 256> palette{};
    bool valid() const { return !drop.empty(); }
};

// Builds the body from the solved (flat) heights: cells the walk map opens,
// and prop boxes, are the top; drawn cells the walker cannot reach are rim.
// `tile_rgb` (voxel/TileColour.h, per BG tile) colours the underside after
// the rim's art; null keeps a neutral grey.
void build_floating_rock(const WorldMap& world, const HeightModel& heights,
                         const std::uint32_t* tile_rgb, FloatingRock* out);

// Sinks the terrain's vertices (local to its origin) by the rim's drop.
void bend_floating_terrain(const FloatingRock& rock, TerrainMesh* mesh);

}  // namespace log2v
