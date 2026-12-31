// Does the built terrain agree with the game's collision?
//
// The 45 degree view cannot answer that: art lifted by h tiles stands at
// (x, h, y + h) and reprojects onto the same picture whatever h is, so a world
// with every height at zero matches the 2D frame better than a solved one
// (docs/game-format.md). This counts, over one map,
// the places where the player would notice instead.
#pragma once

#include <array>
#include <cstdint>
#include <vector>

#include "gba/TileMaterial.h"
#include "scene/WorldMap.h"
#include "voxel/HeightModel.h"
#include "voxel/Terrain.h"

namespace log2v {

struct TerrainAudit {
    int walkable = 0;    // cells the walker can stand on
    int buried = 0;      // of them, under terrain 2+ tiles above his feet
    int open_pairs = 0;  // neighbouring walkable cells
    int cut_ground = 0;  // of them, 2+ tiles apart in height: a cliff across open ground
    // Edges where the walk map stops him going north, south, west and east and
    // no object, tree or water stands there; of them, with nothing to see
    // within kReach cells: an invisible barrier.
    std::array<int, 4> edges{}, barriers{};
    // Edges where cliff rock stops him; of them, with no step up or down within
    // kReach cells. Rock sculpted on a slope may be seen without one.
    int rock_edges = 0, rock_barriers = 0;
    int rising = 0;      // walls the blast map says rise from his ground
    int not_rising = 0;  // of them, drawn flat or going down
    int tops = 0;        // cells of drawn ground
    int rock_tops = 0;   // of them, showing cliff-face art

    int all_edges() const { return edges[0] + edges[1] + edges[2] + edges[3]; }
    int all_barriers() const { return barriers[0] + barriers[1] + barriers[2] + barriers[3]; }
};

struct TerrainAuditInput {
    const WorldMap& world;
    const HeightModel& heights;
    const TerrainMesh& mesh;  // built without relief: whole-cell quads
    const TileMaterials& materials;
    // HeightModel::kForestCanopy bits per BG tile (may be empty).
    const std::vector<std::uint8_t>& forest_tiles;
    // World column and row (tiles) each forest tree model stands on.
    const std::vector<std::array<int, 2>>& tree_feet;
    // The map's own box, world tiles, [x0, x1) x [y0, y1).
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
};

TerrainAudit audit_terrain(const TerrainAuditInput& in);

}  // namespace log2v
