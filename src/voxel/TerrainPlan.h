// An outdoor map as solid ground, decoded from what the game knows about it.
//
// The walk map is the ground plan: every cell keeps its place (z = row) and
// height only raises it. So the terrain cannot stand where the walker walks or
// leave him stopped by nothing, whatever the heights are; a wrong one makes a
// cliff too tall or too short, never misplaced. What the maps say about
// elevation, and how sure it is: docs/game-format.md.
//
//   1. Surfaces: connected walkable cells (floors) and connected blocked
//      ground or water (land the walker never reaches), parted along the rims
//      the art draws round a plateau. Bridges are taken off first: the ground
//      goes on under them. Water he wades through is part of its pool.
//   2. Links between them. A column of rock with a surface above and below is
//      a cliff at most as tall as its rows. Blocked ground beside an open cell
//      that lies under its top is higher by the game's usual overlap. No shore
//      lies below its water, and both ends of a bridge are as high as its deck.
//   3. One least-squares solve gives every surface a height. A surface with a
//      cliff between two of its own cells bends: gently where it is wide, and
//      steeply in its narrow passages, where the map draws its ramps.
//   4. Painted rock is one slope between the ground it touches: down from a
//      brink, up to a foot, and on past the map where that shows only one.
#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace log2v {

// The map as the decoder reads it: one entry per 8 px cell, row by row.
struct PlanMap {
    enum class Cell : std::uint8_t {
        Open,    // the walk map lets the walker stand here
        Ground,  // blocked, painted like ground
        Rock,    // blocked, painted as cliff rock
        Object,  // a model, tree or building, on the ground round it
        Water,   // or ice
        Blank,   // no art: nothing there
    };
    int w = 0, h = 0;
    std::vector<Cell> cells;
    // Open cells under the top of something taller, drawn over the walker, and rock
    // behind them that it covers too.
    std::vector<std::uint8_t> behind;
    // Cells an energy blast can enter; kUnsaid where the map does not say, empty when none does.
    static constexpr std::uint8_t kUnsaid = 2;
    std::vector<std::uint8_t> blast;
    // Cells painted with falling water, over rock or over a path behind it.
    std::vector<std::uint8_t> fall;
    // Open cells, and objects that are only leaves, with a pool's water on them
    // or under them; and cells where other art covers that water.
    std::vector<std::uint8_t> wet, over_pool;
    // Cells holding the pale stones that line a plateau's back and side edges.
    std::vector<std::uint8_t> rim;
    // Objects that are the crowns of trees, and those that are models, a number for each
    // beside the next: the level under one of these is what it stands on.
    std::vector<std::uint8_t> wood, model;
    // Of those, the crowns of a forest further down, seen over the edge of
    // the ground round it: how many tiles lower its floor lies. 0: none.
    std::vector<std::uint8_t> sunk;
    // The floor of a basin, and the water in it: how many tiles lower it lies than the floor
    // round it, which a rail may part from it. 0: none.
    std::vector<std::uint8_t> basin;
    // Shaded and lit rock pixels per cell: the light comes from the left, so a
    // cliff side that faces east is painted dark and one that faces west lit.
    std::vector<std::uint8_t> dark, lit;
    // Of ground: how many of its pixels are cliff rock.
    std::vector<std::uint8_t> specks;
    // Paving: laid in one piece, whatever stands along its edge.
    std::vector<std::uint8_t> paved;
    // Rock that only the layers under a crown show: no picture does.
    std::vector<std::uint8_t> hidden;
    // Rock with the mouth of a cave in it (PlanHoles.h): how many rows that is tall; or what
    // lies over the way under an arch.
    static constexpr std::uint8_t kArch = 255;
    std::vector<std::uint8_t> mouth;
    // Blank cells inside the map: open air, where those outside are the end of what it shows.
    std::vector<std::uint8_t> air;
    // What open_bridges found under a bridge, per cell; empty without one.
    enum class Deck : std::uint8_t { None, Walked, Rail };
    struct Below {
        std::int8_t dx = 0, dy = 0;  // how far off the cell lies that shows the ground of this one
        Deck deck = Deck::None;      // and what is over it
        std::int8_t rise = 0;        // PlanBridge::rise
        bool operator==(const Below&) const = default;
    };
    std::vector<Below> below;
    // What the game itself has there, its tiles and who may enter, as one number: 0 nothing.
    // By this the versions of a map are told apart.
    std::vector<std::uint32_t> drawn;
    // How high the ground of a cell lies, where that stands already: it is of a map decoded
    // before (PlanLand.h), and the rest comes to meet it. Empty: nowhere does it.
    static constexpr float kUnknown = -1e6f;
    std::vector<float> known;
    // Which of the maps that lie side by side here a cell is of; empty: there is only one.
    std::vector<std::uint8_t> of_map;

    void resize(int width, int height);
    std::size_t at(int x, int y) const { return static_cast<std::size_t>(y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(x); }
    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < w && y < h; }
    bool operator==(const PlanMap&) const = default;
};

struct PlanCell {
    bool operator==(const PlanCell&) const = default;
    enum class Kind : std::uint8_t {
        Void,   // nothing drawn there
        Floor,  // walkable
        Land,   // blocked ground, or the ground under an object
        Water,
        Rock,   // a slope, `height` at its middle
    };
    Kind kind = Kind::Void;
    std::int8_t level = 0;  // tiles above the lowest anything on the map goes
    bool ramp = false;      // ground on its way between two levels, even as `height` has it
    bool sunken = false;    // the floor under PlanMap::sunk
    bool object = false;    // under a PlanMap::Cell::Object, which hides it
    // Sides on which rock does not meet the ground beside it at its level: bit 0
    // north, 1 south, 2 west, 3 east.
    std::uint8_t sheer = 0;
    // Rock that carries the flat top of its outcrop, which the picture draws
    // further north.
    bool crest = false;
    float height = 0.0f;    // unrounded `level`
    // Of rock: the level it keeps beyond the upright wall it is part of.
    float terrace = 0.0f;
    // Ground lies there that the map does not show: beyond such a wall, or over the
    // brink that was painted there.
    bool borrowed = false;
    std::int16_t lend_x = 0, lend_y = 0;  // how far off the cell lies whose ground goes on there, 0, 0: not known
    bool brow = false;     // rock between such a wall and a brink he walks on
    bool painted = false;  // the picture shows cliff rock there, whatever `kind` is
    // Under a bridge: the level of its deck, and how far off the cell lies whose
    // picture shows this ground.
    std::int8_t deck = -1, from_x = 0, from_y = 0;
    // Rock over a hole he can go into, or see into (PlanHoles.h): `deck` is the level of
    // the hole's floor, `under` its height.
    bool vault = false;
    float under = 0.0f;
};

// What lies past a map's edge, where it goes on on the one beside it: that map's cells, kWide
// deep all round, their heights from this one's zero.
struct PlanBorder {
    static constexpr float kNone = -1e6f;
    static constexpr int kWide = 4;
    int x = 0, y = 0, w = 0, h = 0;  // the map's own cells, in those of the plan
    std::vector<PlanCell> cells;     // Void where nothing goes on; empty: nothing is known

    void resize(int map_w, int map_h) {
        w = map_w;
        h = map_h;
        cells.assign(static_cast<std::size_t>(2 * kWide * (w + 2 * kWide) + 2 * kWide * h), PlanCell{});
    }
    // The place of a cell in `cells`, -1 if it is not one of them.
    int index(int cx, int cy) const {
        const int mx = cx - x + kWide, my = cy - y + kWide, wide = w + 2 * kWide;
        if (cells.empty() || mx < 0 || my < 0 || mx >= wide || my >= h + 2 * kWide) return -1;
        if (my < kWide) return my * wide + mx;
        if (my >= h + kWide) return (my - h) * wide + mx;
        if (mx >= kWide && mx < w + kWide) return -1;
        return 2 * kWide * wide + (my - kWide) * 2 * kWide + (mx < kWide ? mx : mx - w);
    }
    PlanCell* find(int cx, int cy) {
        const int k = index(cx, cy);
        return k < 0 ? nullptr : &cells[static_cast<std::size_t>(k)];
    }
    PlanCell cell(int cx, int cy) const {
        const int k = index(cx, cy);
        return k < 0 ? PlanCell{} : cells[static_cast<std::size_t>(k)];
    }
    // The height of the ground there, kNone where none goes on.
    float at(int cx, int cy) const {
        const PlanCell c = cell(cx, cy);
        return (c.kind == PlanCell::Kind::Floor || c.kind == PlanCell::Kind::Land) && c.deck < 0 ? c.height : kNone;
    }
    // Whether ground at `height` beside such a cell slopes to it, or a wall is between them.
    static bool slopes(float height, float past) { return past != kNone && std::abs(past - height) < 1.5f; }
};

struct TerrainPlan {
    int w = 0, h = 0;
    std::vector<PlanCell> cells;
    // Where its cell (0, 0) lies on the land of all maps it hangs together with (PlanLand.h),
    // and the height of its 0 there.
    int land_x = 0, land_y = 0, zero = 0;
    PlanBorder past;

    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < w && y < h; }
    std::size_t index(int x, int y) const { return static_cast<std::size_t>(y * w + x); }
    const PlanCell& at(int x, int y) const { return cells[index(x, y)]; }
};

// The joints of cracked rock shine as the stones of an edge do, all over a patch of ground. An
// edge is a line, two cells wide at the most, and where it runs past such a patch there is
// something else on its other side: takes the others for no stones.
void drop_cracked_ground(PlanMap* map);

// Of some mesas the walk map blocks only the edge. The open cells inside are
// closed off, and what covers them is no top they lie behind but their own:
// makes them ground.
void close_ringed_tops(PlanMap* map);

// Leaves hang over the shore of a pool, which goes on under them: makes that
// water. What a forest hides is leftovers; water in it that no pool reaches is
// none.
void join_pools(PlanMap* map);

// All that a bridge hides of the map.
struct PlanBridge {
    std::vector<int> cells;  // y * w + x
    bool east_west = false;  // the way he crosses it
    bool painted = false;    // and its cells show that the pool lies under all of it
    int rise = 0;            // tiles from what it spans up to its deck, 0: not shown
};
// Bridges and piers that are only painted: he walks on art that covers a pool,
// three cells wide at the least (the edge of a shore is one), and has the pool on
// both sides of most of it.
std::vector<PlanBridge> find_painted_decks(const PlanMap& map);
// The ground goes on under a bridge as if it were not there: the water on one
// side of it, or rock on both. Elsewhere a model lies on its banks. What he walks
// on is the deck, with a rail beside it.
void open_bridges(PlanMap* map, const std::vector<PlanBridge>& bridges);

TerrainPlan decode_terrain_plan(const PlanMap& map);

}  // namespace log2v
