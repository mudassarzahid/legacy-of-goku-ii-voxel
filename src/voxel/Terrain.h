// Voxel terrain from the world cache and the height model.
//
// Every art tile (x, y) lifted by h tiles stands at world (x, h, y + h), which
// a 45 degree view sees as the original drawing. The builder splats the art
// into a world-space grid of 8 px columns, fills the strips hidden behind
// raised blocks with the ground in front of them, and emits each column as a
// voxel stack: the tile on top, the cliff art on the south faces it came from,
// rock on the other exposed sides, ambient occlusion at the corners.
#pragma once

#include <bitset>
#include <cstdint>
#include <vector>

#include "core/Env.h"
#include "core/Math.h"
#include "render/Mesh.h"
#include "scene/WorldMap.h"
#include "voxel/CliffMesh.h"
#include "voxel/HeightModel.h"
#include "voxel/TreeModel.h"

namespace log2v {

struct TerrainConfig {
    float decal_lift = 0.08f;    // wall-layer tiles over the ground they sit on
    float face_offset = 0.08f;   // cliff art in front of the ground behind it
    float top_shade = 1.0f;
    float face_art_shade = 0.96f;  // the art is already shaded by the artist
    float south_shade = 0.86f;
    float west_shade = 0.80f;      // the art is lit from the upper left
    float east_shade = 0.66f;
    float north_shade = 0.60f;
    float ao_strength = 0.13f;
    float base_shade = 0.82f;      // bottom edge of a wall (contact shadow)
    // Per-pixel voxel relief for wall-layer art: each opaque pixel of a cliff
    // or of a rim/pebble tile stands out 0-2 px by its brightness (the art is
    // lit from the upper left, so highlights are the bumps and dark pixels
    // the crevices). Beyond relief_radius the art is drawn flat.
    float relief_side_shade = 0.72f;
    // Level of detail around the view centre (tiles, Chebyshev): relief only
    // where it can be seen up close, geometry only where the camera can look.
    // Blended (light) layers lie this far over the surface they light: above
    // the tallest relief (2 px) and the stacked decals.
    float light_lift = 2.4f;
    int relief_radius = 48;
    int mesh_radius = 192;
    bool seam_skirts = true;  // cover height differences between adjacent maps
    bool in_the_open = false;  // a landscape lies round this room, not the dark: its edge is sharp
    bool over_clouds = false;  // open sky lies round this field, and so is its edge
};

struct TerrainMesh {
    std::vector<TileVertex> vertices;
    // Tiles of the layers the PPU blends over the others (WorldMap::
    // light_layer), on the surfaces they light; drawn blended, after
    // `vertices`.
    std::vector<TileVertex> light;
    // Vertical walls of unmodeled terrain cliffs and stood buildings (outward
    // CCW quads, render space) for the sun/moon shadow map.
    std::vector<Vertex> shadow_casters;
    int origin_x = 0;   // world px of the vertices' local origin
    int origin_z = 0;
    float base_y = 0.0f;  // world px of the window's lowest level
    // Compact surface heightfield (grid_w x grid_h columns at origin_x/origin_z,
    // 8 px per cell, height in tiles relative to base_y; -1 = empty/outside)
    // for camera occlusion checks.
    int grid_w = 0;
    int grid_h = 0;
    std::vector<std::int16_t> surface_top;
    std::uint16_t filler_entry = 0;   // tile for the ground outside the world
    bool nothing_beyond = false;      // a room without black round it: no ground outside either
    bool has_building_walls = false;  // any vertical face carries kBuildingLayer
    // BG tiles the build looked at (not only drew): the mesh is stale when
    // one of them changes (TileArray::tile_version), unless it is animated,
    // or when one starts or stops being animated.
    std::bitset<1024> tiles_read;
    std::bitset<1024> animated;  // the animated tiles it was built with
    // Per HeightModel::prop_clears() entry: tiles to shift a south-cutaway-attached
    // foreground prop south onto its real blocked footprint against the shifted rim.
    std::vector<std::int8_t> prop_shift_z;
};

// `tile_rgba`: kBgTiles x 64 RGBA texels of the decoded BG tiles (may be
// null: no relief).
// `focus_x/y`: the view centre in art tiles (drives the level of detail).
// `trees` (may be null: no trees) receives the height model's trees as voxel
// models in world px, built from their pictures (TreeModel.h); they are not
// in `out`.
// `animated` (may be null: none): tiles the game animates (TileArray::
// animated). Nothing is built from their pixels: they lie flat (no relief),
// are never a fill or a side's dressing, and are not part of a tree.
// `skip_trees` (optional, size == heights.trees().size()): trees replaced by
// asset-pack .vox models; procedural TreeModel build is skipped for them.
// `ground_replace` (optional, size == w * h): non-zero ground tile entry
// replacing flat 2D root-sticker or dark forest-fill art on BG3 under 3D trees.
// `hide_layers` (optional, size == w * h): per-cell bitmask of non-ground BG
// layers hidden because they are replaced by 3D forest canopy trees.
// `cliff_tile_kit` (optional, size == 1024): CliffOverride index per BG tile
// number (-1: not a 3D cliff tile). Matched cliff faces are exported into
// `cliff_field` for build_cliff_mesh() and their flat 2D quads are skipped.
// `plain_cliffs` (optional, size == w * h): non-zero cells keep flat 2D cliff
// faces and uncarved brows even where `cliff_tile_kit` matches.
void build_terrain(const WorldMap& world, const HeightModel& heights,
                   const TerrainConfig& config, const std::uint8_t* tile_rgba,
                   int focus_x, int focus_y, TerrainMesh* out, TreeSink* trees = nullptr,
                   const std::bitset<1024>* animated = nullptr,
                   const std::vector<std::uint8_t>* skip_trees = nullptr,
                   const std::vector<std::uint16_t>* ground_replace = nullptr,
                   const std::vector<std::uint8_t>* hide_layers = nullptr,
                   const std::vector<std::int16_t>* cliff_tile_kit = nullptr,
                   CliffField* cliff_field = nullptr,
                   const std::vector<std::uint8_t>* plain_cliffs = nullptr,
                   const std::vector<CliffKit>* cliff_kits = nullptr);

// Project the live water strip and splash from (tx, ty) onto a parabolic
// stream. The outlet is in world pixels, directly above the prop's pivot.
void append_water_jet(const WorldMap& world, int tx, int ty, const Vec3& outlet,
                      float height, float reach, TerrainMesh& mesh);

}  // namespace log2v
