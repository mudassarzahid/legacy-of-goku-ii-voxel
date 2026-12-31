// Internal shared state and pipeline stages for HeightModel::solve().
// Host-agnostic. Only included by src/voxel/Height*.cpp.
#pragma once

#include <bitset>
#include <climits>
#include <cstdint>
#include <map>
#include <unordered_map>
#include <utility>
#include <vector>

#include "voxel/HeightModel.h"

namespace log2v::detail {

// `over_mesa` value of a mesa top sealed into regions of its own (1 = mesa top).
constexpr std::uint8_t kSealedMesa = 2;

struct HeightEdge {
    int lo, hi;
    int lift;     // h(lo) - h(hi), tiles
    int weight;   // summed run lengths that voted for `lift`
    int columns;  // columns whose run voted within +-1 of `lift`
};

struct HeightLink {
    int other;
    int diff;   // h(self) - h(other)
    bool firm;  // cast by at least kFirmColumns columns
};

struct HeightSolveState {
    const WorldMap& world;
    const std::uint8_t* tile_roles = nullptr;
    const std::uint8_t* tile_forest = nullptr;
    const std::uint32_t* tile_rgb = nullptr;
    int x0 = 0, y0 = 0, w = 0, h = 0, n = 0;
    int ground = 0;
    bool outdoors_walk = false;
    bool stitched_north_neighbor = false;

    std::vector<ArtCell>& cells;
    std::vector<int>& region;
    std::vector<PropClear>& prop_clears;
    std::unordered_map<std::int64_t, std::int16_t>& memory;
    int& base;

    std::vector<std::uint8_t> wall;
    std::vector<std::uint8_t> known;
    std::vector<std::uint8_t> outside;
    std::vector<std::uint8_t> over;
    std::vector<std::uint8_t> plain;
    std::vector<std::uint8_t> explicit_wall_cell;
    std::vector<std::uint8_t> ground_wall_cell;
    std::vector<std::uint8_t> has_over;
    std::vector<std::uint8_t> forest_over;
    std::vector<std::uint8_t> over_mesa;
    std::vector<std::uint8_t> ground_blend;
    std::vector<std::uint8_t> pass_gap;
    std::vector<std::uint8_t> seen;

    std::vector<int> sizes;
    std::vector<int> level;
    // Overlay art (no role=wall tile) drawn on ground-priority water: the
    // water's, though the walker may step on it at the bank's edge.
    std::vector<std::uint8_t> water_overlay;
    // Rock the edge fill copied below the map's south edge, solved as the
    // foot ground of the cliff hanging there but never drawn.
    std::vector<std::uint8_t> foot_rock{};
    // The palette entries his ground is painted with, on a planned map.
    std::bitset<256> ground_paints{};

    static std::int64_t mem_key(int wx, int wy) {
        return (static_cast<std::int64_t>(wx) << 32) ^ static_cast<std::uint32_t>(wy);
    }
};

// True when grid row `y` of column `x` is the last drawn row of the area's
// whole ROM map: a cliff running past it drops to ground no map shows. An area
// that only streams through VRAM has no such edge (unseen rows may come later).
bool on_south_map_edge(const HeightSolveState& s, int x, int y);
bool run_crosses_south_map_edge(const HeightSolveState& s, int x, int yb, int run_end);

// A wall run whose rows yb+1..run_end are over-walker crowns (tree tops,
// including forest canopy painted over rock) with no ground below them:
// what the visible art rows ya..yb above the crowns are. Crowns deeper than
// visible rock down to the map's south edge are a forest below a cliff the
// rock hangs from (`Cliff`); crowns hiding a band of rock are trees in front
// of a cliff (`None`: the cliff rules apply); otherwise the run stays on its
// ground (`Flat`).
enum class CanopyTail : std::uint8_t { None, Flat, Cliff };
CanopyTail canopy_tail(const HeightSolveState& s, int x, int ya, int yb, int run_end);

std::vector<std::uint8_t> distance_to_unknown(const std::vector<std::uint8_t>& known,
                                              int w, int h, int cap);

// Marks the dark around a room (HeightSolveState::outside).
void mark_outside_void(HeightSolveState& s);

// PlanSource::terrain: a cliff, water or a plateau's top; or level ground that
// stops the walker, before which an object can stand.
constexpr std::uint8_t kTerrain = 1, kLand = 2;

// What each cell of a planned map is painted with (HeightPlan.cpp).
struct CellPaint {
    std::uint8_t rock = 0, shaded = 0, lit = 0, rim = 0;  // pixels of the picture under the light layers
    std::uint8_t rock_under = 0;                          // of rock in the art under the walker
    std::uint8_t edge = 0;                                // of rim stones drawn before any leaves
    std::uint8_t over = 0;                                // pixels of the art over the walker
    std::uint8_t water = 0, falling = 0;                  // pixels of the water nothing covers
    std::uint8_t pool = 0;                                // of level water, whatever covers it
    std::uint8_t ice = 0;                                 // of a frozen pool
    std::uint8_t dark = 0;                                // black to dark grey
    std::uint8_t sunk = 0;                                // crowns drawn as the ground, nothing before them: their trees' height, tiles
    std::uint8_t leaves = 0;                              // pixels of leaves in the art under the walker
    bool known = false, under = false;  // any art at all, and any under the walker
    bool kit = false, kit_only = false;  // a tile of a cliff kit; one that is ground nowhere
    bool kit_over = false, kit_under = false;  // one over the walker; one under him
    bool canopy = false;  // forest canopy
    bool crown = false;   // the art over the walker is leaves: the rest is read without it
    bool ground = false, ground_under = false;  // the tile seen, and the one seen under the walker, are ground
    bool before_ground = false;                 // so is that on the ground's own layer, under what is seen
    std::int8_t top_bg = -1;                    // the layer of the tile seen
};

struct PlanSource {
    std::vector<CellPaint> paint;
    std::vector<std::uint8_t> cliff;    // blocked rock that belongs to a cliff
    std::vector<std::uint8_t> terrain;  // what the object stages stand nothing on (kTerrain, kLand)
    std::vector<std::uint8_t> sunk;     // PlanMap::sunk
    std::vector<std::uint8_t> behind;   // ground a model's box holds of the land it stands before
    bool cliffs = false;                // the map has any cliff to speak of
    std::vector<std::uint8_t> basin{};  // of `cliff`: the wall of a basin, and how many rows that has; empty without one
};

// Lays an outdoor map level, its ground classified and its cliffs found, ready
// for its objects to stand on. False: not a map to plan (a room, a cave, a map
// the ROM does not hold whole); `s` is then as it came.
bool lay_level(HeightSolveState& s, const PlanArt& art, PlanSource* out);
// Outcrops the tree stages took for trees: a small rock foot under a wide top, or no leaf at all.
void drop_false_trees(HeightSolveState& s, const PlanSource& src, std::vector<TreeProp>* trees);
// Trees painted over the cliff they stand before.
void stand_cliff_trees(HeightSolveState& s, const PlanSource& src, std::vector<TreeProp>* trees);
// Rock and its top under a crown, taken for an object and its roof.
void drop_false_objects(HeightSolveState& s, const PlanSource& src);
// Guard rails and fences that run away from the viewer, stood as towers.
void lower_rails(HeightSolveState& s);
// Fences and barriers across his floor.
void stand_fences(HeightSolveState& s, const PlanSource& src);
// Walls that stand between his floor and ground he may not enter.
void stand_walls(HeightSolveState& s, const PlanSource& src);
// Once all stands: ArtCell::own_pattern.
void find_wall_patterns(HeightSolveState& s, const PlanSource& src);
// The decoder's input, once the objects stand, and what it says of the art
// over the walker (ArtCell::under_top).
PlanMap read_plan_map(const HeightSolveState& s, const PlanSource& src, std::vector<PlanHole>* holes);
void mark_under_tops(HeightSolveState& s, const PlanSource& src, const PlanMap& map);
// Posts and front edges of piers, taken for objects; and the bank under the ends
// of a bridge, whose own art the game never shows (ArtCell::groundless).
void drop_bridge_objects(HeightSolveState& s, const PlanSource& src, const PlanMap& map);
// Which cells' water is not drawn (ArtCell::dry), once the edges are cut.
void mark_dry_cells(HeightSolveState& s, const PlanSource& src, const PlanMap& map, const TerrainPlan& plan, const PlanEdges& edges);
// The edges of the decoded map's rock and tops, pixel by pixel (HeightEdges.cpp).
// `cliffs`: PlanSource::cliffs. Without any there is no rock to end a top with, unless
// stones line where it ends.
PlanEdges find_plan_edges(const HeightSolveState& s, const PlanArt& art, const PlanMap& map, const TerrainPlan& plan, bool cliffs);

// Step 0 + 1 + 1b: classify cells, build ground regions.
void classify_and_build_regions(HeightSolveState& s);

// Step 2 + 3 + 3a + 3b + 4 + 4b: vote cliff drops, spanning forest, memory, per-cell levels.
void solve_region_votes(HeightSolveState& s);

// Step 5 + 5b + 5d: per-cell lifts, cliff faces/rims, bays, flanks, pass & slope stairs.
void build_cell_lifts_and_passes(HeightSolveState& s);

// Step 5c': summit faces side by side along the map's north edge share one
// top, the run's highest. Each column's own top only follows its foot line
// (the art never shows the summit), which stepped the ridge into blocks one
// level apart, chopped up seen from above. The rock past a
// column's drawn rows repeats its top row (Terrain).
void level_summit_runs(HeightSolveState& s);

// Step 5e: sink forests whose canopy the ground layer paints below the
// walker's plane (ArtCell::sunken), re-basing the window's lifts.
void sink_ground_canopy_forests(HeightSolveState& s);

// Step 5f: cliff-kit rock lying flat beside lower ground across a side-on
// edge stands up as a crest (ArtCell::crest).
void stand_side_on_rock_bands(HeightSolveState& s);

// Step 5g: lying art one or two columns wide sunk between equal art closes up.
void close_deco_slits(HeightSolveState& s);

}  // namespace log2v::detail
