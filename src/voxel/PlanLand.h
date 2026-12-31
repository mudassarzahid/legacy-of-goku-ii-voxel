// The terrain of maps that are stitched together, decoded as one piece of land.
//
// A map alone says little of the cliffs that run over its border: where they come down
// from or how tall they are may only show on the next one, or on the one after that. So
// all that fit side by side are decoded in one piece, and each is cut out of it. Some do
// not fit: a place has two versions, or the way round a mountain does not close. Those
// come after the others, whose ground stays where it is, and meet it.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "core/BuildCache.h"
#include "voxel/TerrainPlan.h"

namespace log2v {

// Only the area as read from the cartridge, before live edits and stitching.
bool read_plan_map(const BuildCache& cache, std::uint64_t key, int w, int h, PlanMap* map);
void write_plan_map(const BuildCache& cache, std::uint64_t key, const PlanMap& map);
TerrainPlan solve_sheet(const PlanMap& map, const BuildCache& cache);

// w x h of a map's cells from (x, y) on, blank where it has none.
PlanMap crop_plan(const PlanMap& map, int x, int y, int w, int h);

// A map and those that are stitched to it.
struct LandMap {
    struct Beside {
        std::size_t map = 0;  // its place among all maps
        int x = 0, y = 0;     // where its cell (0, 0) lies on this one
    };
    const PlanMap* cells = nullptr;  // nullptr: it stands on no plan (a room)
    std::vector<Beside> beside;
};

// The maps that are decoded in one piece, and where each lies. In the order they come in:
// another version of a place comes after the maps beside it, which lead to the first.
struct LandSheet {
    struct Place {
        std::size_t map = 0;
        int x = 0, y = 0;
    };
    std::vector<Place> maps;
};
std::vector<LandSheet> lay_out(const std::vector<LandMap>& maps);

// The plan of a map, and those that lie round it on the land, stitched to it or not. Of two
// that lie over each other the one it is stitched to comes first.
struct LandPlan {
    TerrainPlan plan;
    std::vector<LandMap::Beside> around;
};

// Decodes maps that all hang together, sheet by sheet. One that is stitched to another before it
// waits for that; any others may be decoded at the same time, each on its own thread.
class LandDecoder {
public:
    explicit LandDecoder(std::vector<LandMap> maps);
    std::size_t sheets() const { return sheets_.size(); }
    // The sheets that have to be done before this one begins.
    const std::vector<std::size_t>& needs(std::size_t sheet) const { return sheets_[sheet].needs; }
    void decode(std::size_t sheet, const BuildCache& cache);
    // One for each map, once all sheets are done. TerrainPlan::land_x and the like say where
    // each lies among the others.
    std::vector<LandPlan> take();
    // The one of a map alone, as soon as these sheets are done: others may still be decoded.
    const std::vector<std::size_t>& needs_of(std::size_t map) const { return needs_of_[map]; }
    LandPlan plan_of(std::size_t map) const;

private:
    static constexpr std::size_t kNone = ~std::size_t{0};
    // Two parts of a land that nothing before this sheet ties together, each with a zero of its
    // own: it lies between them, and says how much higher the maps of the second lie.
    struct Join {
        std::size_t beside = 0;
        std::vector<std::size_t> maps;
    };
    struct Sheet {
        LandSheet land;
        std::vector<LandSheet::Place> beside;  // the maps stitched to it
        std::vector<std::uint8_t> known;       // of each whether it lies where it is; or will, once joined
        std::size_t first = kNone;             // the first of those that says where this sheet lies
        std::vector<Join> joins;
        std::vector<std::size_t> needs;
    };
    static constexpr std::uint8_t kStays = 1, kMoves = 2;

    std::vector<LandSheet::Place> find_beside(const LandSheet& sheet) const;
    std::vector<LandMap::Beside> lies_round(const LandSheet::Place& p, const Sheet& sheet) const;
    void add_past(LandPlan* plan) const;

    std::vector<LandMap> maps_;
    std::vector<Sheet> sheets_;
    std::vector<LandPlan> plans_;
    std::vector<std::vector<std::size_t>> needs_of_;  // per map
};

// Of a map as it is shown, all that a story has left alone is made what the cartridge has
// there. The rest of what is read of such a cell depends on more than the cell, and on tiles
// that may still be on their way into video memory. False: nothing is changed.
bool keep_changes(const PlanMap& cartridge, PlanMap* shown);

struct KnownMap {
    const PlanMap* cells = nullptr;
    const TerrainPlan* plan = nullptr;
    int x = 0, y = 0;  // where its cell (0, 0) lies on this one
};
// The plan of a map that a story has changed, from the cartridge's. Only the cells it changed are
// decoded, to meet what lies about them. All else stays as it is, and so do the maps round it: decoded
// again as a whole, even without any change, over half of a map came to lie up to three tiles off
// the ground it is stitched to (8/48 beside 9/0).
TerrainPlan decode_changed(const PlanMap& cartridge, const TerrainPlan& plan, const PlanMap& shown, const std::vector<KnownMap>& around);

}  // namespace log2v
