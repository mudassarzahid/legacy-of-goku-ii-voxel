// Smooth curved 3D dome wall mesh (e.g. Capsule Corp dome interior) fitted
// automatically to the circular/elliptical wall perimeter in the world map.
// Host-agnostic (no mGBA, SDL or OpenGL).
#pragma once

#include <array>
#include <cstdint>
#include <vector>

#include "assets/AssetPack.h"
#include "core/Math.h"
#include "render/Mesh.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"

namespace log2v {

struct DomeBuildOutput {
    std::vector<Vertex> vertices;  // world px, outward CCW quads (push_quad layout)
    std::array<std::uint32_t, 256> palette{};
    Vec3 lo{0.0f, 0.0f, 0.0f};
    Vec3 hi{0.0f, 0.0f, 0.0f};
    bool has_bounds = false;
};

// Detects any asset-pack `dome` wall active in the solved window [rx, rx+span) x
// [ry, ry+span), fits an ellipse to the wall foot and the floor's known edges,
// builds a curved 3D dome wall mesh in `out`, flattens/suppresses the stair-
// stepped 2D wall cells in `heights`, and extends clean ground/layer hides into
// `ground_replace` and `hide_layers`. Returns true if a dome was built.
bool build_dome_wall(const WorldMap& world, HeightModel& heights, const AssetPack& pack,
                     const std::vector<std::uint64_t>& tile_sigs,
                     const std::vector<std::uint8_t>& sig_pixels,
                     const GroundPattern* biome_pattern, int rx, int ry,
                     DomeBuildOutput* out, std::vector<std::uint16_t>* ground_replace,
                     std::vector<std::uint8_t>* hide_layers,
                     std::vector<std::uint16_t>* read_tiles);

}  // namespace log2v
