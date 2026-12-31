// One terrain build: what it reads, what comes out, and the work between. That needs no GL and
// no renderer state, so it runs on any thread.
#pragma once

#include <array>
#include <bitset>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <unordered_set>
#include <vector>

#include "assets/AssetPack.h"
#include "gba/GroundTiles.h"
#include "gba/TileMaterial.h"
#include "render/Atlas.h"
#include "render/PlanAtlas.h"
#include "scene/WorldMap.h"
#include "voxel/CliffMesh.h"
#include "voxel/DomeMesh.h"
#include "voxel/FloatingRock.h"
#include "voxel/HeightModel.h"
#include "voxel/Terrain.h"
#include "voxel/TreeModel.h"

namespace log2v {

// Minimum mesher window (176 tiles across, up to medium); widens when
// /render-distance asks for more than its half (the ROM area is all loaded).
constexpr int kTerrainSpan = 176;
constexpr int kTerrainSnap = 8;
// The biggest window a whole area is solved in: a 256-tile map (the walk
// map's size) and its margins. Only the 512x416 world overview is bigger.
constexpr int kMaxWholeSpan = 256 + 2 * kTerrainSnap;

// The tiles of a map as the cartridge has them, coloured by `palette`.
struct CartridgeTiles {
    std::array<std::uint8_t, 512> palette{};  // by which `pixels` are coloured
    std::uint64_t pack = 0;                   // whose rules `roles` are
    std::vector<std::uint8_t> pixels;         // as TileArray::sig_pixels
    std::vector<std::uint64_t> sigs;
    std::vector<std::uint8_t> roles;
    std::bitset<kBgTiles> animated;
};

struct MatchedProp {
    const PropOverride* prop = nullptr;
    int ax = 0, ay = 0;
    std::size_t clear_begin = 0;
    std::size_t clear_end = 0;
    float stack_y = 0, stack_z = 0;
};

struct MatchedTree {
    const TreeOverride* ov = nullptr;
    int tree_index = 0;
    float fade = 1.0f;
    std::size_t variant = 0;
    float facing_deg = 0.0f;
    int beyond = 0;  // tiles its trunk goes on for past the map's edge, on the next one
};

struct MatchedForestTree {
    const ForestOverride* ov = nullptr;
    int cx = 0;
    int foot = 0;
    int floor_abs = 0;
    float floor_y = 0.0f;
    float floor_z = 0.0f;
    float fade = 1.0f;
    std::size_t variant = 0;
    float facing_deg = 0.0f;
};

// What one terrain build reads besides the world and the height model: the
// render thread's state at the moment it started.
struct TerrainInputs {
    const AssetPack* assets = nullptr;
    std::vector<std::uint64_t> tile_sigs;
    std::vector<std::uint8_t> tile_roles;
    std::vector<std::uint8_t> tile_pixels;  // TileArray::pixels (prop matching)
    std::vector<std::uint8_t> sig_pixels;   // TileArray::sig_pixels (meshing)
    std::bitset<kBgTiles> animated;
    bool from_cartridge = false;                     // those tiles are Renderer::map_tiles_
    std::shared_ptr<const TileMaterials> materials;  // of a ROM map's tileset
    TerrainConfig cfg;
    int rx = 0, ry = 0, lod_x = 0, lod_y = 0;
    int span = kTerrainSpan;
    std::uint64_t world_revision = 0, area = 0, sig_ver = 0, pack_revision = 0;
    std::uint64_t clears_area = ~0ull;
    std::size_t clears_count = 0;
    std::vector<std::array<int, 4>> stitched_rects;
    // The plans of all maps, for that of this one; or where only the cells it is
    // decoded from are wanted, and nothing is built.
    std::shared_ptr<PlanAtlas> plans;
    PlanMap* read_plan = nullptr;
    std::shared_ptr<const RockPicture> common_rock;
    // Nothing the height solve reads changed since the live terrain's (only
    // the detail centre moved): its heights are kept, not solved again.
    bool keep_heights = false;
    std::shared_ptr<const HeightModel> solved_heights;  // the live terrain's, when kept
    std::uint64_t live_content = 0;  // terrain_content() of the live terrain (0: none)
    // Stitched neighbour: solve with edge fill (so interior heights match the
    // active area), then clip edge-fill cells before meshing so the neighbour's
    // fill never overlaps the active area's.
    bool clip_filler = false;
    // The field floats in space (SpaceBackdrop): solved as a floating rock,
    // with an underside hung below it.
    bool floating = false;
    // The field's parallax layer paints land below it (ParallaxRelief.h).
    bool overlook = false;
    // The view lays plain ground past the edges of the map (draw_filler_terrain): play, not
    // the picture of a map by itself.
    bool ground_beyond = true;
    int walk_dx = 0, walk_dy = 0;

    void use_tiles(const CartridgeTiles& tiles) {
        tile_sigs = tiles.sigs;
        tile_roles = tiles.roles;
        tile_pixels = sig_pixels = tiles.pixels;
        animated = tiles.animated;
        from_cartridge = true;
    }
};

struct TerrainOutputs {
    std::vector<MatchedProp> matched_props;
    std::vector<PropClear> prop_clears;
    std::vector<std::uint16_t> prop_read_tiles;
    std::vector<MatchedTree> matched_trees;
    std::vector<std::uint8_t> inventory_hidden, inventory_trees;
    std::vector<MatchedForestTree> matched_forest;
    std::vector<CliffKit> cliff_kits;
    std::shared_ptr<CliffField> cliff_field = std::make_shared<CliffField>();
    DomeBuildOutput dome_mesh;
    FloatingRock rock;  // a field floating in space: its bent rim and underside
    TerrainMesh mesh;
    std::uint64_t clears_area = ~0ull;
    std::size_t clears_count = 0;
    bool memory_cleared = false;  // a new prop clear reset the height memory
    std::shared_ptr<const HeightModel> solved_heights;  // the heights as solved (or kept)
    double ms = 0.0;
    std::uint64_t content = 0;  // terrain_content()
    bool unchanged = false;     // the live terrain is this one: nothing was built
};

// What of a map's build the cartridge alone gives, read on any thread with an index of its own.
struct RomMapRequest {
    AreaSpec area;
    WorldMap::RomView view;
    std::array<std::uint8_t, 512> palette{};
    const AssetPack* assets = nullptr;
    std::uint64_t pack_revision = 0;
    std::shared_ptr<PlanAtlas> plans;
    std::shared_ptr<const RockPicture> common_rock;
    std::shared_ptr<const GroundTiles> ground;
    TerrainConfig cfg;
    bool overlook = false;  // TerrainInputs::overlook
};
// Fills everything of `in` but the window and what lies round the map. `anims` may be null.
bool read_rom_map(const RomMapRequest& request, FieldAreaIndex& index, WorldMap* world, TerrainInputs* in,
                  std::vector<AreaTileAnim>* anims);

std::shared_ptr<const CartridgeTiles> read_cartridge_tiles(const RomMapRequest& request, const FieldAreaIndex& index,
                                                           std::shared_ptr<const TileMaterials>* materials,
                                                           std::vector<AreaTileAnim>* anims = nullptr);

// The boxes of the maps drawn round `area`, in world tiles, but for those known to be rooms.
std::vector<std::array<int, 4>> seam_boxes(const std::vector<NeighborLink>& links, const WorldMap& world,
                                           const FieldAreaIndex& index, const std::unordered_set<std::uint32_t>& rooms, bool outdoors);

// The signature and role of each tile of a decoded tileset.
void read_tile_rules(const AssetPack* assets, const std::vector<std::uint8_t>& pixels, std::vector<std::uint64_t>* sigs,
                     std::vector<std::uint8_t>* roles);

void compute_terrain(const WorldMap& world, HeightModel& heights, const TerrainInputs& in, TreeSink* trees,
                     TerrainOutputs* out);

// Names all that compute_terrain() reads but where the detail lies (lod_x, lod_y): what is
// built of equal content differs in nothing else.
std::uint64_t terrain_content(const WorldMap& world, const TerrainInputs& in);

// The window all of a map from the cartridge is solved in, which stays put, with the detail
// round a world tile. False: the map is only known where he has been, or too large.
bool whole_map_window(const WorldMap& world, int centre_tx, int centre_ty, TerrainInputs* in);

}  // namespace log2v
