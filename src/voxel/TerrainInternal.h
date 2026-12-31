// Internal shared context and geometry helpers for build_terrain()
// (TerrainGrid.cpp + Terrain.cpp). Host-agnostic.
#pragma once

#include <algorithm>
#include <array>
#include <bitset>
#include <cstdint>
#include <functional>
#include <unordered_map>
#include <utility>
#include <vector>

#include "core/Math.h"
#include "render/Atlas.h"
#include "voxel/CaveRock.h"
#include "voxel/Terrain.h"

namespace log2v::detail {

constexpr float kCell = 8.0f;
// Relief side walls sit slightly inside their pixel so adjacent tiles never z-fight.
constexpr float kReliefInset = 0.02f;

enum class Side { South, North, East, West };

struct GridCell {
    std::int16_t top = -1;   // tiles; -1 = empty
    std::int32_t art = -1;   // index into art[]
    std::int32_t over_art = -1;  // optional separate art[] cell for over-walker layers (shifted south cutaway rim)
    std::int32_t light_art = -1; // optional separate art[] cell for light layers (-1 = default, -2 = suppress)
    bool fill = false;       // ground continued under a raised block
    bool stair = false;      // step of a pass
    bool slope_ramp = false; // step of a cliff-end grass slope ramp
    bool hide_over = false;  // lower floor under a BG1 mesa overhang
    bool only_over = false;  // elevated mesa rim from a BG1 overhang
    bool uncover_outside = false; // outside cutaway cell whose underlying room floor art is uncovered
    bool round = false;      // part of a rounded room corner (TerrainRound.cpp draws it)
    std::uint8_t hide_sides = 0; // bitmask of Side values suppressed where a rounded wall joins flush
    std::uint16_t roof_side = 0;
    std::int16_t roof_from = 0;
    std::int16_t summit_kit = -1;  // cliff kit of the north-edge summit face this body belongs to
    // Painted rock on a planned map, or a cell its raised ground ends in: sculpted
    // by TerrainSlopes.cpp. `top` is the height of its middle.
    bool rock_slope = false;
    std::int32_t ground_art = -1;  // of such rock: the art[] cell whose ground lies beyond its wall
};

struct TerrainCard {
    int x = 0, y = 0, gz = 0, level = 0;
    bool lintel = false;
    bool cap = false;
    bool bottom = false;
    bool cap_only = false;  // indoor lintel top rim: horizontal cap at `level`, no upright face
};

struct ReliefFrame {
    Vec3 origin, ux, vy, n;
};

inline float layer_of(std::uint16_t entry, bool opaque) {
    return static_cast<float>(entry & 0x3FFu) + (opaque ? kOpaqueLayer : 0.0f);
}

inline float solid_layer_of(std::uint16_t entry) {
    return static_cast<float>(entry & 0x3FFu) + kSolidLayer;
}

inline UvRect uv_of(std::uint16_t entry) {
    return tile_uv((entry & 0x0400u) != 0, (entry & 0x0800u) != 0);
}

inline std::uint64_t face_key(int gx, int gz, int level) {
    return (static_cast<std::uint64_t>(static_cast<std::uint32_t>(gx)) << 32) ^
           (static_cast<std::uint64_t>(static_cast<std::uint32_t>(gz)) << 8) ^
           static_cast<std::uint64_t>(level & 0xFF);
}

inline std::uint64_t cell_key(int gx, int gz) {
    return (static_cast<std::uint64_t>(static_cast<std::uint32_t>(gx)) << 32) ^
           static_cast<std::uint32_t>(gz);
}

struct TerrainBuildCtx {
    const WorldMap& world;
    const HeightModel& hm;
    const TerrainConfig& cfg;
    const std::uint8_t* tile_rgba = nullptr;
    int focus_x = 0, focus_y = 0;
    TerrainMesh* out = nullptr;
    TreeSink* tree_models = nullptr;
    const std::vector<std::uint8_t>* skip_trees = nullptr;
    const std::vector<std::uint16_t>* ground_replace = nullptr;
    const std::vector<std::uint8_t>* hide_layers = nullptr;
    const std::vector<std::int16_t>* cliff_tile_kit = nullptr;
    CliffField* cliff_field = nullptr;

    int x0 = 0, y0 = 0, w = 0, h = 0, gh = 0;
    int ground = 0;
    unsigned over_mask = 0;
    std::vector<int> under_layers;
    std::vector<int> wall_layers;
    std::vector<int> light_layers;
    std::vector<const WorldCell*> art;
    std::vector<GridCell> grid;

    std::unordered_map<std::uint64_t, int> faces;
    std::unordered_map<std::uint64_t, std::pair<int, int>> hanging;
    std::unordered_map<std::uint16_t, int> rock_counts;
    std::unordered_map<std::uint32_t, int> level_counts;
    std::unordered_map<std::uint64_t, int> height_level_counts;
    std::vector<TerrainCard> cards;

    std::vector<std::uint16_t> rock;
    std::unordered_map<int, std::pair<int, std::uint16_t>> level_tile;
    std::unordered_map<std::uint32_t, std::pair<int, std::uint16_t>> height_level_tile;

    std::uint16_t plain_wall_tile(int wall_h, int level) const {
        const auto hk = (static_cast<std::uint32_t>(wall_h & 0xFFFF) << 16) |
                        static_cast<std::uint32_t>(level & 0xFFFF);
        if (const auto it = height_level_tile.find(hk); it != height_level_tile.end()) {
            return it->second.second;
        }
        if (const auto it = level_tile.find(level); it != level_tile.end()) {
            return it->second.second;
        }
        return 0;
    }
    bool use_cliffs = false;
    std::int16_t area_cliff_kit = -1;
    CaveGrid hollow;  // of a cave, else empty (prepare_cave)
    bool cave() const { return !hollow.cells.empty(); }
    bool level_objects = false;  // the objects of a planned map, laid level (build_plan_grid)
    // Per art cell (size w * h, may be null): non-zero keeps its cliff face
    // flat 2D art (a prop's plain_cliffs box).
    const std::vector<std::uint8_t>* plain_cliffs = nullptr;
    const std::vector<CliffKit>* cliff_kits = nullptr;

    bool is_cave_kit(std::int16_t k) const {
        return cliff_kits && k >= 0 && static_cast<std::size_t>(k) < cliff_kits->size() &&
               (*cliff_kits)[static_cast<std::size_t>(k)].cave;
    }

    bool kit_has_sand_cap(std::int16_t k) const {
        return cliff_kits && k >= 0 && static_cast<std::size_t>(k) < cliff_kits->size() &&
               (*cliff_kits)[static_cast<std::size_t>(k)].cap_sand != nullptr;
    }

    bool plain_cliff(int ai) const {
        return plain_cliffs && ai >= 0 && static_cast<std::size_t>(ai) < plain_cliffs->size() &&
               (*plain_cliffs)[static_cast<std::size_t>(ai)] != 0;
    }

    // Art cell `ai` is air beside a bridge deck: blocked ground inside a
    // `drop_blocked` prop's clear, where the model is all there is.
    bool bridge_air(int ai) const {
        if (ai < 0) return false;
        const int ax = x0 + ai % w, ay = y0 + ai / w;
        const int prop = hm.at(ax, ay).prop;
        return prop >= 0 && static_cast<std::size_t>(prop) < hm.prop_clears().size() &&
               hm.prop_clears()[static_cast<std::size_t>(prop)].drop_blocked &&
               (hm.prop_clears()[static_cast<std::size_t>(prop)].replace_surface ||
                world.walk(ax, ay) == Walk::Blocked);
    }

    GridCell& at(int gx, int gz) { return grid[static_cast<std::size_t>(gz * w + gx)]; }
    const GridCell& at(int gx, int gz) const { return grid[static_cast<std::size_t>(gz * w + gx)]; }

    const std::uint8_t* tile_px(std::uint16_t entry) const {
        out->tiles_read.set(entry & 0x3FFu);
        return tile_rgba + static_cast<std::size_t>(entry & 0x3FFu) * 256;
    }

    bool is_animated(std::uint16_t entry) const {
        out->tiles_read.set(entry & 0x3FFu);
        return out->animated.test(entry & 0x3FFu);
    }

    // Mean colour of a tile's opaque pixels; false when it has none.
    bool mean_rgb(std::uint16_t entry, std::array<int, 3>* rgb) const {
        if (!entry || !tile_rgba) return false;
        const std::uint8_t* px = tile_px(entry);
        std::array<int, 3> sum{};
        int n = 0;
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] == 0) continue;
            for (int c = 0; c < 3; ++c) sum[static_cast<std::size_t>(c)] += px[p * 4 + c];
            ++n;
        }
        if (n == 0) return false;
        for (std::size_t c = 0; c < 3; ++c) (*rgb)[c] = sum[c] / n;
        return true;
    }

    int opacity(std::uint16_t entry) const {
        if (!tile_rgba) return 64;
        return is_animated(entry) ? 0 : painted(entry);
    }
    // Its opaque pixels, animated or not: grass that sways hides what is under it all the same.
    int painted(std::uint16_t entry) const {
        if (!tile_rgba) return 64;
        const std::uint8_t* px = tile_px(entry);
        int n = 0;
        for (int i = 0; i < 64; ++i) n += px[i * 4 + 3] ? 1 : 0;
        return n;
    }

    std::int16_t cell_cliff_kit(const WorldCell* fc) const {
        if (!use_cliffs || !fc) return -1;
        for (const int bg : wall_layers) {
            const std::uint16_t e = fc->entry[bg];
            if (!e) continue;
            const int t = e & 0x3FF;
            const std::int16_t k = (*cliff_tile_kit)[t];
            if (k >= 0) {
                out->tiles_read.set(static_cast<std::size_t>(t));
                return k;
            }
        }
        if (const std::uint16_t ge = fc->entry[ground]) {
            const int t = ge & 0x3FF;
            const std::int16_t k = (*cliff_tile_kit)[t];
            if (k >= 0) {
                out->tiles_read.set(static_cast<std::size_t>(t));
                return k;
            }
        }
        return -1;
    }
};

// Terrain.cpp: mesh primitives shared by the column, card and round-corner passes.
void push_quad(std::vector<TileVertex>& out, const TileVertex& a, const TileVertex& b, const TileVertex& c,
               const TileVertex& d, bool flip = false);
// An upright face on `side` of the cell at (x0, z0), from yb up to yt_l / yt_r
// at its left / right edge, pushed `outward` off the cell's plane.
void push_side(std::vector<TileVertex>& out, Side side, float x0, float z0, float yb, float yt_l, float yt_r,
               float outward, std::uint16_t entry, bool opaque, float shade_bottom, float shade_top, float fade,
               bool solid = false, bool building = false);
void push_side(std::vector<TileVertex>& out, Side side, float x0, float z0, float yb, float yt, float outward,
               std::uint16_t entry, bool opaque, float shade_bottom, float shade_top, float fade,
               bool solid = false, bool building = false);
// Frontier fade [0, 1] of art cell (ax, ay) in the build window.
float art_fade(const TerrainBuildCtx& ctx, int ax, int ay);

// TerrainColumns.cpp: every grid cell's top and upright faces.
void emit_columns(TerrainBuildCtx& ctx);

// Whether a painted light is that of a lamp which lights the place itself (PropClear::glow).
bool of_a_lamp(const TerrainBuildCtx& ctx, int art, std::uint16_t light);

// TerrainCave.cpp: a cave as a hollow in the rock. The one before the cells are drawn, the other after.
bool is_cave(const TerrainBuildCtx& ctx);  // a room walled with the rock of one, and nothing else
void prepare_cave(TerrainBuildCtx& ctx);
void raise_cave(TerrainBuildCtx& ctx);

// TerrainGrid.cpp: populate the column grid, cliff art map, hidden strips, spans, passes, and cliff field.
void build_terrain_grid(TerrainBuildCtx& ctx);
// The same for a planned map (HeightModel::planned): `objects` is its context
// on the map laid level (HeightModel::on_level_ground).
void build_plan_grid(TerrainBuildCtx& objects, TerrainBuildCtx& ctx);

// TerrainCutaway.cpp: shift indoor south cutaway rims to the walk boundary and uncover the floor behind them.
void extend_indoor_south_cutaway(TerrainBuildCtx& ctx);

// SidePassage.cpp: the floor of the ways out at the sides of a room.
void open_side_passages(TerrainBuildCtx& ctx);

// TerrainRaise.cpp: the objects' columns lifted onto the plan, and its ground.
void raise_onto_plan(TerrainBuildCtx& objects, TerrainBuildCtx& ctx);

// TerrainSlopes.cpp: the rock slopes of a planned map (GridCell::rock_slope) as
// height fields on the cliff field, and all its water.
struct SlopeSurroundings {
    // Height (px over level 0) of the ground of a cell without rock in pixel
    // (px, pz) of it and at its corners (0 or 8), and how far a cell's art has
    // faded towards the unseen.
    std::function<float(int gx, int gz, int px, int pz)> ground, corner;
    std::function<float(int gx, int gz)> fade;
};
void build_slopes_and_water(TerrainBuildCtx& ctx, const SlopeSurroundings& around);

// TerrainRound.cpp: replace the stair-stepped columns of a room wall's
// rounded corner by a smooth curved wall; marks its cells `round`.
void emit_round_corners(TerrainBuildCtx& ctx);

// Pixels of a tile as black as the dark round a room.
inline int black_pixels(const TerrainBuildCtx& ctx, std::uint16_t e) {
    if (!e || !ctx.tile_rgba) return 0;
    const std::uint8_t* px = ctx.tile_px(e);
    int black = 0;
    for (int p = 0; p < 64; ++p) black += px[p * 4 + 3] != 0 && px[p * 4] < 24 && px[p * 4 + 1] < 24 && px[p * 4 + 2] < 24;
    return black;
}

// The dark round a room, or nothing at all.
inline bool tile_all_black(const TerrainBuildCtx& ctx, std::uint16_t e) {
    return !e || (ctx.tile_rgba && black_pixels(ctx, e) == ctx.opacity(e));
}

// The boxes over which a model that brings its own light clears that layer: a few of all
// the models of a map, whatever their number.
inline std::vector<PropClear> light_clears(const HeightModel& heights) {
    std::vector<PropClear> found;
    for (const PropClear& pc : heights.prop_clears()) {
        if (pc.light_only || pc.pours) found.push_back(pc);
    }
    return found;
}

}  // namespace log2v::detail
