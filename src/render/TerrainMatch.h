// What the steps of a terrain build share: PropMatch.cpp, ForestMatch.cpp, GroundPatch.cpp, TerrainBuild.cpp.
#pragma once

#include <array>
#include <bitset>
#include <cstdint>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "render/TerrainBuild.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"

namespace log2v {

struct ForestAnchorHit {
    std::int16_t fi = -1;
    std::int8_t dx = 0, dy = 0;
    bool trunk = false;  // also one of the forest's clear_ground (trunk/root) tiles
};

struct ForestTileLookup {
    bool active = false;
    std::vector<std::int16_t> tile_forest;
    std::vector<ForestAnchorHit> tile_anchor;
    std::vector<std::uint8_t> mask;
};

// Where a prop's model stands: on the floor at its anchor. A bridge anchored at
// the foot of its arch is placed for the oblique picture, which draws the deck as
// many rows further north as it is high. On a planned map it hangs by its deck.
struct PropPlace {
    float y = 0.0f, z = 0.0f;
};

// A tree painted with a trunk of its own length stands on the row below the
// first walk-blocked run (the trunk's collision) in its column, within `rows`
// rows below the crown centre (Namek's trees); `fallback` when
// the column has none there.
int walk_foot_below(const WorldMap& world, int x, int y, int rows, int fallback);

// Overhead light maps (BG0 at priority 0-1) only tint the art, and over-walker
// forest canopy tiles are replaced by 3D trees, whereas ground-priority blended
// water or other opaque non-light layers drawn over a tile hide it (e.g. Kame
// island bushes under BG2 sea, BG3 forest under BG2 road).
bool layer_occluded_above(const WorldMap& world, const std::vector<std::uint8_t>& pixels,
                          const WorldCell* c, int bg, const ForestTileLookup* fl = nullptr);

void match_world_props(const WorldMap& world, const AssetPack& pack,
                       const ForestTileLookup& fl,
                       const std::vector<std::array<int, 4>>& beside,
                       const std::vector<std::uint64_t>& tile_sigs,
                       const std::vector<std::uint8_t>& pixels, int rx, int ry, int span,
                       std::vector<MatchedProp>* matched, std::vector<PropClear>* clears,
                       std::vector<std::uint16_t>* read_tiles);

ForestTileLookup build_forest_lookup(const AssetPack* pack,
                                     const std::vector<std::uint64_t>& tile_sigs);

// A model may stand past the map's edge with only part of it on the map: on the ground
// nearest to its foot there.
int prop_floor_lift(const HeightModel& heights, int ax, int ay);

int prop_floor_lift(const HeightModel& heights, const MatchedProp& mp);

PropPlace prop_place(const HeightModel& heights, const MatchedProp& mp);

// The last row of the picture that lies wholly behind a model, and the first before it.
std::pair<int, int> rows_round_model(const MatchedProp& mp);

// Two stacked copies project into consecutive rows of the back wall.
// Once the wall is restored their upper copy would be entirely inside it.
// The lower copy supplies both the support plane and the depth.
void place_stacked_props(const HeightModel& heights, std::vector<MatchedProp>& props);

// What the picture shows at a chimney's mouth stands there: on the highest column of a model whose top
// projects onto its foot.
void place_on_models(const HeightModel& heights, std::vector<MatchedProp>& props);

// A curving wall's foot is painted across the floor's tiles, which lie flat before the wall that
// stands there: those get the room's plain floor. They lie right under a wall, a tile that is no
// common floor, and are all of the floor's colours and of such as only the wall has.
void lay_floor_under_wall_feet(const WorldMap& world, const HeightModel& heights, const std::vector<std::uint8_t>& pixels,
                               int rx, int ry, int span, std::vector<std::uint16_t>* ground_replace, std::vector<std::uint16_t>* read_tiles);

// Continue mesa surface patterns across cleared prop footprints on elevated
// over-layer mesas, and fill cleared prop footprints with surrounding floor.
void apply_prop_ground_replacements(const WorldMap& world, const HeightModel& heights,
                                    const std::vector<MatchedProp>& matched_props,
                                    const std::vector<PropClear>& prop_clears,
                                    const GroundPattern* biome_pattern, int rx, int ry, int span,
                                    const std::uint32_t* tile_rgb, const std::vector<std::uint8_t>& pixels,
                                    std::vector<std::uint16_t>* ground_replace,
                                    std::vector<std::uint8_t>* hide_layers,
                                    std::vector<std::uint16_t>* read_tiles);

// Where a wall separates paving from grass, the nearest clean tile may be
// on the wrong side of it. Extend a complete 16px repeat from the paved side.
void extend_paving(const WorldMap& world, const MatchedProp& mp, int rx, int ry, int span,
                   std::vector<std::uint16_t>& replacements, std::vector<std::uint16_t>& read_tiles);

void match_tree_overrides(const WorldMap& world, const HeightModel& heights,
                          const AssetPack* pack, const std::vector<std::uint64_t>& tile_sigs,
                          const GroundPattern* biome_pattern, const std::uint32_t* tile_rgb,
                          int rx, int ry, int span, int lod_x, int lod_y, int mesh_r,
                          const std::vector<std::uint8_t>& merged,
                          std::vector<MatchedTree>* matched, std::vector<std::uint8_t>* skip_trees,
                          std::vector<std::uint16_t>* ground_replace,
                          std::vector<std::uint8_t>* hide_layers,
                          std::vector<std::uint16_t>* read_tiles);

// Trees whose crowns touch on a planned map's level ground are flooded as one.
// Where the crowns of two or more pack trees lie in its picture, those stand
// instead of it: 1 per such tree of the height model. One is enough where the
// height model had only the picture to go by (TreeProp::over_cliff).
std::vector<std::uint8_t> find_merged_trees(const WorldMap& world, const HeightModel& heights, const AssetPack* pack,
                                            const ForestTileLookup& fl);

void mean_colour(const std::vector<std::uint8_t>& pixels, std::uint16_t tile, std::array<int, 3>* rgb);

// Two colours that differ only in how bright they are.
bool same_hue(const std::array<int, 3>& x, const std::array<int, 3>& y);

// Leaves out of a ground's pattern the tiles that lie in a painted shadow. Where the game sways
// the grass, a spot of the pattern has no still tile but those: they would dot whatever the
// pattern restores, and pass for sunlit. A shadow's tones are darker than most of the ground and
// on less than half of its tiles, while the grass has all of its own nearly everywhere.
void leave_out_shaded(const std::vector<std::uint8_t>& pixels, GroundPattern* pattern);

void match_forest_overrides(const WorldMap& world, const HeightModel& heights,
                            const AssetPack* pack, const ForestTileLookup& fl,
                            const std::vector<std::uint8_t>& tile_roles,
                            const std::vector<std::uint64_t>& tile_sigs,
                            const std::vector<std::uint8_t>& pixels,
                            const std::bitset<kBgTiles>& animated,
                            int rx, int ry, int span, int lod_x, int lod_y, int mesh_r,
                            const std::vector<std::uint8_t>& merged,
                            std::vector<MatchedForestTree>* matched,
                            std::vector<std::uint8_t>* hide_layers,
                            std::vector<std::uint16_t>* ground_replace,
                            std::vector<std::uint16_t>* read_tiles,
                            const std::uint32_t* tile_rgb,
                            GroundPattern* biome_pattern_out, bool ground_beyond);

// The grass of a town, whose open ground is paved: the pattern it repeats.
GroundPattern find_lawn(const WorldMap& world, const HeightModel& heights, const std::vector<std::uint8_t>& pixels, int rx, int ry, int span);

// Removes the shadows painted on the ground outdoors, so that only the live ones show. A shadow tile
// is a darkened copy of a tile of the sunlit ground pattern (same structure, no pixel brighter), so
// craters and mud stay; it goes where it touches something that casts (a raised cell, a prop, a
// tree), with the half-shaded tiles round it. `lawn`: only the shadows on that.
void clear_baked_2d_shadows(const WorldMap& world, const HeightModel& heights,
                            const GroundPattern* biome_pattern, const GroundPattern* lawn,
                            const std::vector<std::uint8_t>& tile_roles,
                            const std::vector<std::uint8_t>& sig_pixels,
                            const std::bitset<kBgTiles>& animated, int rx, int ry, int span,
                            const std::vector<std::uint8_t>& hide_layers,
                            std::vector<std::uint16_t>* ground_replace,
                            std::vector<std::uint16_t>* read_tiles);

// A pack's `tile <shadow> lit=<sunlit>` pairs, for shadows on ground that is not the biome's (grass in
// a paved area). Each such cell draws its lit twin with its own flips and the palette of a cell that
// shows the twin.
void apply_lit_twins(const WorldMap& world, const AssetPack* assets,
                     const std::vector<std::uint64_t>& tile_sigs, int rx, int ry, int span,
                     std::vector<std::uint16_t>* ground_replace,
                     std::vector<std::uint16_t>* read_tiles);

// The boxes of the pack's reliefs whose tiles the map shows, where they lie on it.
std::vector<ReliefBox> find_relief(const WorldMap& world, const AssetPack& assets, const std::vector<std::uint64_t>& tile_sigs,
                                   int rx, int ry, int span, std::vector<std::pair<std::uint64_t, std::array<int, 2>>>* anchors = nullptr);

// The heights of a terrain build, or only what they are decoded from
// (TerrainInputs::read_plan).
void solve_heights(const WorldMap& world, HeightModel& heights, const TerrainInputs& in, const ForestTileLookup& fl,
                   const std::uint32_t* rgb, std::vector<std::int16_t>* cliff_tile_kit, TerrainOutputs* out);

}  // namespace log2v
