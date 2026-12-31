// Sculpted 3D voxel cliff mesh assembled from modular .vox cliff kits.
//
// Host-agnostic (no mGBA, SDL or OpenGL). Consumes a CliffField exported by
// build_terrain() describing every exposed cliff column and side segment,
// stamps the asset pack's authored .vox cliff modules (fluted walls, outer
// corner spurs, concave 45-degree diagonal buttresses, and overhanging
// grass/sand rim caps) into a sparse 8x8x8 voxel brick volume, and greedy-
// meshes the result with continuous cross-tile corner AO, world-space face
// shading, sun self-shadowing, and frontier fade buckets.
#pragma once

#include <array>
#include <cstdint>
#include <vector>

#include "assets/Vox.h"
#include "core/Math.h"
#include "render/Mesh.h"
#include "voxel/RockTexture.h"

namespace log2v {

// Modular .vox kit for one cliff style (e.g. sandstone cliffs, cave walls).
struct CliffKit {
    std::vector<const VoxModel*> walls;
    const VoxModel* cap_grass = nullptr;
    const VoxModel* cap_sand = nullptr;
    const VoxModel* cap_cave = nullptr;
    const RockPicture* rock = nullptr;  // the game's own, for maps that show too little of it
    bool cave = false;
};

// Per-column cliff metadata exported by build_terrain() for every grid cell
// `(gx, gz)` in [0, w) x [0, gh).
struct CliffColumn {
    std::int16_t top = -1;       // height in tiles (-1: empty)
    std::int16_t kit = -1;       // active CliffKit index on this column (-1: not a 3D cliff)
    // Exposed side bitmask: bit 0=South(+z), 1=North(-z), 2=East(+x), 3=West(-x)
    std::uint8_t side_mask = 0;
    // Lowest exposed height (tiles) on each of the 4 sides [S, N, E, W]
    std::int16_t side_lo[4] = {0, 0, 0, 0};
    // Frontier step in [0..kFrontierTiles] for each exposed side (max of column's sides)
    std::uint8_t fade_step = 0;
    bool grass_cap = false;      // true: lush grass turf lip; false: sandstone mesa lip
    bool art_brow = false;       // brow drawn by the 2D art's own rock tops: no cap lip
    bool keep_clear = false;     // Terrain owns this column (pass stairs or lit cave opening)
    bool ramp = false;           // true: grass slope-ramp step (keep cliff bulge tight, no cap lip over it)
    bool full_cap = false;       // true: cover entire 8x8 top with solid cave-rock cap (Terrain top skipped)
    // Per-pixel plateau silhouette mask on curved 2D cliff rims (bit lz*8+lx = 1: inside
    // plateau top; 0: carved to `rim_lo` outside the 2D rim art). Default ~0ull = full tile.
    std::uint64_t rim_mask = ~0ull;
    std::int16_t rim_lo = -1;
    // Brow fringe: per pixel column lx (4 bits each, 0..8), how many rows the
    // art's grass hangs down the top of this column's south face before its
    // rock starts (fringe_depth). The brow follows them instead of a straight
    // cap lip.
    std::uint32_t fringe = 0;
    // Index into CliffField::slopes where this column is a rock slope instead
    // of an upright cliff; `top` is then only its height in tiles.
    std::int32_t slope = -1;
};

// One tile of a planned map's rock (TerrainSlopes.cpp), by pixel z * 8 + x: a height
// field, and the upright walls it goes up and down by.
struct RockSlopeTile {
    static constexpr std::int16_t kNoGround = -1;  // in `beside`
    std::array<std::int16_t, 64> top{};    // 1/8 px over level 0
    std::array<std::uint8_t, 64> paint{};  // CliffField::paints[paint - 1]; 0: no art, the kit's rock
    // The wall a pixel is part of, or stands behind: it goes from `foot` up to `crest`
    // (px) and leans back over `deep` (1/4 px, 0: no wall); the pixel lies `in` (1/4 px)
    // from the line it starts at.
    std::array<std::int16_t, 64> foot{}, crest{};
    std::array<std::uint8_t, 64> deep{}, in{};
    // The art on it: column `along` of CliffField::art, from row `row` at its foot up to
    // `brink` at its upper edge. `shown`: how much of the wall that is, 0 none, 255 all;
    // the rest is CliffField::wall. `turn`: which way it faces, 0 north or south, 255 east
    // or west.
    std::array<std::int16_t, 64> along{}, row{}, brink{};
    std::array<std::uint8_t, 64> shown{}, turn{};
    std::uint16_t hangs = 0;  // 1: the picture shows no foot, all of it hangs from the brink
    std::uint16_t vault = 0;  // 0 or one more than its place in CliffField::vaults
    // Tops of the ground pixels along its south, north, east and west sides, and what
    // colour they are painted, as `paint` has them.
    std::array<std::array<std::int16_t, 8>, 4> beside{};
    std::array<std::array<std::uint8_t, 8>, 4> beside_paint{};
};

// The hole under the rock of such a tile (PlanHoles.h).
struct VaultTile {
    static constexpr std::int16_t kNone = INT16_MIN;
    std::array<std::int16_t, 64> floor{}, roof{};  // px it goes from and to; floor kNone: solid rock
    std::array<std::uint8_t, 64> paint{};          // of its floor, as in RockSlopeTile
    std::uint16_t dark = 0;                        // what the inside of a cave is painted; 0: no cave
};

inline int fringe_depth(std::uint32_t fringe, int lx) {
    return static_cast<int>((fringe >> (4 * (lx & 7))) & 0xFu);
}

struct CliffField {
    int w = 0, gh = 0;           // grid dimensions in tiles
    int x0 = 0, z0 = 0;          // world tile origin of grid (0, 0)
    // The same on the land of all maps this one is stitched to, and the height of level 0
    // there (TerrainPlan::land_x): what is grown on rock goes by these, and so on over a
    // border and on whichever map he stands.
    int land_x = 0, land_z = 0, land_up = 0;
    float base_y = 0.0f;         // world px offset added to every vertex Y
    int frontier_max = 3;        // HeightModel::kFrontierTiles
    std::vector<CliffColumn> cols;
    std::vector<RockSlopeTile> slopes;
    std::vector<VaultTile> vaults;
    // Colours (RGBA) of the art on the slopes.
    static constexpr std::size_t kMaxPaints = 120;
    std::vector<std::uint32_t> paints;
    // The painted rock of this map, a pixel of its picture each (w * 8 to a row), as an
    // entry of `paints` + 1; and how far each stands out of a wall, 0..255.
    std::vector<std::uint8_t> art, art_out;
    // Rock grown from it for the walls no picture shows (RockTexture.h), `wall_w` pixels
    // along by as many rows down as there are; it goes on over its own edges.
    int wall_w = 0;
    std::vector<std::uint8_t> wall, wall_out;
    std::uint64_t art_hash = 0;  // of all four
    bool hollow = false;         // a cave: the rock goes up into the dark (CaveRock.h)
    int chasm = 0;               // px that one in it is deep: its rock goes down into the dark

    int wall_rows() const { return wall_w > 0 ? static_cast<int>(wall.size()) / wall_w : 0; }
    // Its pixel at a place along a wall and `up` over level 0, where there is any.
    std::size_t wall_pixel(int along, int up) const {
        const int rows = wall_rows();
        return rows == 0 ? 0 : static_cast<std::size_t>((rows - 1 - (up % rows + rows) % rows) * wall_w + (along % wall_w + wall_w) % wall_w);
    }

    bool empty() const { return w <= 0 || gh <= 0 || cols.empty(); }
};

struct CliffBucket {
    float fade = 1.0f;
    std::vector<Vertex> vertices;
};

struct CliffBuildOutput {
    std::vector<CliffBucket> buckets;
    std::array<std::uint32_t, 256> palette{};
    bool has_palette = false;
    Vec3 lo{0.0f, 0.0f, 0.0f};
    Vec3 hi{0.0f, 0.0f, 0.0f};
    bool has_bounds = false;
};

// A rectangle of field tiles, [gx0, gx1) x [gz0, gz1).
struct CliffRegion {
    int gx0 = 0, gz0 = 0, gx1 = 0, gz1 = 0;
};

// Content hash of everything the mesh of `region` reads: its columns and the
// two tile rings round it (a brick's faces look one tile further, and that
// tile's sculpting one more; outside the field hashes as such), the field's
// world position, base and frontier, and the kit revision. Equal hashes give
// equal meshes, wherever the terrain window lies.
std::uint64_t cliff_region_hash(const CliffField& field, const CliffRegion& region,
                                std::uint64_t kit_revision);

// Builds the merged 256-colour palette covering all kits in `kits` (each kit
// mapped to a disjoint slice of 1..254 so mixed-biome areas draw in one pass).
// Returns false when no exposed cliff column in `field` uses a valid kit.
// `first_paint`: the entry of CliffField::paints[0], the rest following.
bool build_cliff_palette(const CliffField& field, const std::vector<CliffKit>& kits,
                         std::array<std::uint32_t, 256>* palette_out,
                         std::vector<std::uint8_t>* kit_offsets = nullptr, int* first_paint = nullptr);

// Assembles the sculpted 3D voxel cliff geometry for `field` using `kits`,
// in world px (the field's x0/z0 applied). With `region`, only the bricks of
// those tiles, exactly as the whole build makes them: a brick's quads depend
// on its own voxels and its 26 neighbours only, so chunks tile seamlessly.
void build_cliff_mesh(const CliffField& field, const std::vector<CliffKit>& kits,
                      CliffBuildOutput* out, std::uint64_t kit_revision = 0,
                      const CliffRegion* region = nullptr);

}  // namespace log2v
