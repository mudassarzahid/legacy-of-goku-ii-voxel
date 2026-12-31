// Terrain heights read off the 2D art.
//
// The field is drawn in a 3/4 oblique projection: a point (X, Y, Z) of the
// world lands on screen at (X, Z - Y). A cliff that faces the viewer (south,
// south-east, south-west) is therefore drawn as a column of wall tiles exactly
// as tall as the cliff, with the higher ground directly above it on screen
// and the lower ground directly below. North-facing edges are invisible and
// only leave a thin rim. So heights are counted, not guessed:
//
//   1. ground cells (no wall-layer tile) form 4-connected regions split by
//      wall cells;
//   2. every column run of >= kMinFaceTiles wall cells with a region above and
//      a different region below votes "the upper region is run-length tiles
//      higher" (short runs are rims or props and do not vote, nor do runs
//      along an edge steeper than a face's rim, kMaxRimSlope);
//   3. the strongest votes are accepted first (maximum spanning forest), the
//      rest are dropped rather than bending the surface;
//   4. a wall run then splits into a face (as tall as the height difference,
//      at its bottom) and decoration lying on the higher ground (the rest);
//   5. a narrow strip of ground walled in between a higher and a lower level
//      (a path through a gap in a ridge) is a pass: a staircase between them.
//
// Levels are remembered per world cell for the whole area. Each solve only
// sees a 96-tile window, so its votes give relative heights inside groups of
// regions; the remembered levels fix where each group sits. Without that a
// plateau's level depended on what else was in the window and could swap with
// the ground below it after a walk away and back.
//
// Rooms are the exception to all of that. An interior draws its floor, walls
// and furniture on one layer, with no ground layer under them, so the layers
// say nothing. There the game's walk map does (WorldMap::walk): what blocks
// the walker directly north of open floor stands up (step 5c).
//
// Heights are whole tiles (8 px), which is also what makes the result read
// as voxels: plateaus are stacks of 8 px blocks.
#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

#include "gba/TileMaterial.h"
#include "scene/WorldMap.h"
#include "voxel/PlanHoles.h"
#include "voxel/TerrainPlan.h"

namespace log2v {

// How a BG tile reads to the height model. Auto: a non-ground layer entry is
// wall. The asset profile overrides tiles the art does not explain (a dirt
// embankment drawn on the wall layer is Ground, a boulder on the ground layer
// is Wall). Void: nothing is there, the dark around a room. LoG2's houses
// paint it with one solid black tile, on whichever layer (BG1,
// over planks on the ground layer; in a bedroom the ground
// layer); a tile whose 64 pixels are all opaque black is Void unless the
// pack says otherwise.
enum class TileRole : std::uint8_t { Auto = 0, Ground = 1, Wall = 2, Void = 3 };

struct ArtCell {
    enum Kind : std::uint8_t { Unknown, Ground, Deco, Face, Ramp };
    Kind kind = Unknown;
    std::int8_t lift = 0;        // tiles: height of the surface drawn here
                                 // (Face, Ramp: the top of the cliff/pass)
    std::int8_t base = 0;        // Face, Ramp: height at the foot
    // Face: level of the run's lowest drawn tile. Equal to `base` when the
    // whole drop is drawn; higher when the run is shorter than the drop and
    // only the top of the cliff is drawn.
    std::int8_t art_base = 0;
    std::int8_t stand = 0;       // height a character standing here is at
    std::int16_t face_bottom = 0;  // Face, Ramp: art row of the lowest tile
    std::int8_t ramp_rows = 0;     // Ramp: art rows the pass (or roof) is drawn over
    // Ramp: grid rows the stairs take, climb / stair_depth levels a step
    // (pass stairs steeper than 45 degrees); 0: one level a step.
    std::int8_t stair_depth = 0;
    // Stood up from the walk map (step 5c): an object or a room's wall. Its
    // hidden sides repeat its own art, not the area's cliff rock. A stood
    // Ramp is a house's roof (HeightObjects f): 45 degree stairs up from the
    // top of its front wall to the middle of its footprint, `depth` rows deep,
    // and down again behind.
    bool stood = false;
    bool given = false;    // its height is the pack's (HeightModel::lay_relief): a room's, whose bare flanks are its plain wall
    bool lit_exit = false;  // Keep the bright opening in a rock wall's face art.
    std::int8_t depth = 0;
    // Eaves of a roof (HeightObjects g): the roof's art drawn over walkable
    // ground beside the house hangs there with the roof, cut out, on the
    // roof's own stairs: lying at eave_lift (a tread) or standing up to it on
    // the south edge of that step (a riser). The layers in eave_layers are
    // that art; the ground here lies on the floor without them.
    enum Eave : std::uint8_t { NoEave, EaveTread, EaveRiser };
    std::uint8_t eave = NoEave;
    std::int8_t eave_lift = 0;
    std::uint8_t eave_layers = 0;
    // Face of something rising from an object's top (a chimney): only its
    // art, cut out, with no block behind it.
    bool card = false;
    // Part of a tree's picture (HeightModel::trees()), and the BG layers
    // whose art here is the tree: it stands upright with the tree instead of
    // lying on the ground, which shows only what is left.
    std::int16_t tree = -1;
    std::uint8_t tree_layers = 0;
    bool tree_stem = false;      // the tree's trunk or stump, not its crown or branches
    // Ground of a slope round a cliff's end (HeightModel step 1b): the step
    // between two of its levels is the flank of a grass terrace, not rock.
    bool slope = false;
    // Solved as ground-priority blended water (HeightRegions `ground_blend`).
    bool water = false;
    // The dark around a room (a Void tile drawn on top): seen, but no ground,
    // wall or object. It lies flat at the window's lowest level, black as in
    // the picture.
    bool outside = false;
    bool gone = false;  // left out by the pack (ReliefBox::Kind::Gone)
    // Replaced by an asset-pack 3D prop model (HeightModel::prop_clears()):
    // stays flat at the ground's level, with non-ground layers hidden.
    std::int16_t prop = -1;
    // Elevated mesa rim drawn on an over-the-walker layer (BG1) over walkable
    // lower ground: >= 0 is the mesa's level (relative to base()),
    // higher than `lift`. Terrain draws the lower floor at `lift` without the
    // over-walker layer and splats the overhanging mesa rim at `overhang`.
    std::int8_t overhang = -1;
    // 1-column east/west cliff side wall drawn in oblique projection beside a
    // higher cliff: the adjacent 3D cliff wall already renders it,
    // so it neither stands as a separate object nor lies flat as a rock stripe.
    bool side_flank = false;
    // Rock enclosing a recessed entrance has a measurable height above its
    // blocked footprint. The entrance itself stays at the approach level.
    std::int8_t ridge_rise = 0;
    // Interior cell of an elevated mesa whose visible surface ground is
    // duplicated onto an over-the-walker layer (BG0/BG1) over lower BG3 art.
    bool over_mesa = false;
    // Free-standing cliff ridge on flat ground: south face rises at full cliff
    // height while its hidden oblique strip steps down in stairs on the back to
    // meet the flat walkable ground behind it.
    bool back_stairs = false;
    // Floor of a forest whose canopy the ground layer paints (crowns seen
    // from above): sunk below the walker's plane by the forest's depth
    // (HeightModel::kForestSinkShift), and its trees stand on it.
    bool sunken = false;
    // Deco: upper row of a map-edge cliff taller than the lift range leaves
    // room for. It cannot stand up, so it lies flat at the cliff's top drawn
    // with the nearest ground at that level rather than as rock art lying
    // on its back.
    bool flat_ground = false;
    // Face: rock standing from the map's north edge whose top the map never
    // shows. The whole run is face; Terrain gives it a body
    // back to the window's north end, topped with the ground at its foot.
    bool summit = false;
    // Edge-fill rock lying flat at the foot of the map's cliffs: it keeps its
    // level (walls beside it end there) but is not drawn.
    bool bare = false;
    // Part of a wall of a planned map that is drawn on a layer over the ground's, which goes
    // on with the ground behind it. Its hidden sides wear the pattern of its front, but for
    // the cells where something stands before that.
    bool own_pattern = false;
    bool pattern_covered = false;
    // Deco: a summit's side the oblique view draws as a band of rock beside
    // the path (HeightObjects, drop_void_flanks). Seen from above it is not
    // there: no column, and the path's edge hangs a cliff past it.
    bool void_side = false;
    // Overlay prop cleared its non-ground art over a ground-layer role=wall
    // cliff cell: keep the cliff wall intact while hiding the 2D overlay prop.
    bool prop_overlay_clear = false;
    bool border = false;  // the art over the walker stays all the same: a room's border (PropClear::border)
    // On a planned map (HeightModel::planned): the level of the ground this
    // art stands on, counted in every lift of the cell; whether the art over
    // the walker here is the top of something taller south of it; whether the
    // map draws no ground of its own here (nothing, rock, or a lake's bed);
    // whether its water falls down a slope, or before a path, instead of lying
    // level; and whether there is none: the cell stands above the pool it shows.
    std::int8_t ground = 0;
    bool under_top = false;
    bool groundless = false;
    bool falls = false;
    bool dry = false;
};

// World-tile box cleared for an asset-pack 3D prop model: its non-ground art
// is hidden and left flat at the surrounding ground level so the model stands
// on the real ground tiles underneath.
struct PropClear {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;  // inclusive world tiles
    bool has_light_z = false;
    float light_z = 0.0f;  // world px of vertical plane for light-layer tiles (e.g. chimney smoke)
    bool clear_floor_all = false;  // clear baked shadows on walkable floor too
    bool replace_surface = false;  // the model supplies the entire floor, even on open cells
    bool drop_blocked = false;  // blocked cells inside are air: no terrain drawn
    bool enclosed = false;  // models close the whole map in: nothing of it fades into the unknown
    // Inclusive blocked footprint, relative to the foot. Empty unless requested.
    int foot_x = 0, foot_y = 0;
    int base_x0 = 0, base_y0 = 0, base_x1 = -1, base_y1 = -1;
    bool has_span = false;  // bridge span over lower water/valley: deck keeps lift for stand_point, terrain drops underneath
    int span_x0 = 0, span_y0 = 0, span_x1 = 0, span_y1 = 0;  // inclusive world tiles
    // Wall box behind a wall-mounted prop whose front overlay layers are hidden
    // while the underlying ground-layer wall stays standing at full height.
    bool has_clear_wall = false;
    int clear_wall_x0 = 0, clear_wall_y0 = 0, clear_wall_x1 = 0, clear_wall_y1 = 0;
    // Anchor matched on an overlay layer (not ground): do not punch ground holes
    // through explicit role=wall cliff faces behind the prop.
    bool overlay_only = false;
    int verge_x = -1, verge_z = -1;  // world px of a fence's line: on either side lies the ground next to it
    // Cells of the box where a room's border is drawn over the prop: the border stays.
    struct Border { int x = 0, y = 0; bool black = false; };
    std::vector<Border> border;
    // Matched on a light layer (e.g. electric barrier): leaves terrain heights
    // untouched and hides only the 2D light-layer quad inside its clear box.
    bool light_only = false;
    int glow = 0;  // tiles its lamp lights round it: the coloured light painted there is that lamp's
    bool pours = false;  // the model's own jet stands for the falling water painted in the box
    // Cells the model's footprint covers (their centres inside it, on a flat
    // floor): a wall cannot stand there without burying the model.
    bool has_body = false;
    int body_x0 = 0, body_y0 = 0, body_x1 = 0, body_y1 = 0;
    bool in_body(int wx, int wy) const {
        return has_body && wx >= body_x0 && wx <= body_x1 && wy >= body_y0 && wy <= body_y1;
    }
};

inline bool in_prop_clear_wall(const std::vector<PropClear>& clears, int wx, int wy) {
    for (const PropClear& pc : clears) {
        if (pc.has_clear_wall && wx >= pc.clear_wall_x0 && wx <= pc.clear_wall_x1 &&
            wy >= pc.clear_wall_y0 && wy <= pc.clear_wall_y1) {
            return true;
        }
    }
    return false;
}

// Heights given by the asset pack for a room whose picture does not tell them: art cells at a
// level, counted from the lowest the pack gives there (AssetPack.h, `relief`).
struct ReliefBox {
    // Coping: a floor that may lie on the border the picture draws round the room. Gone: not drawn,
    // a model's stairs down lead over it, `top` levels under the floor. Lintel: a wall that hangs
    // `foot` levels over an opening. Deck: he walks there at that level, on a bridge that a model draws.
    // In a cave Gone with a level is a chasm: open from that ledge down.
    enum class Kind : std::uint8_t { Floor, Wall, Lintel, Stairs, Coping, Gone, Deck };
    Kind kind = Kind::Floor;
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;  // inclusive world tiles
    int top = 0, foot = 0;               // tiles: a floor's level, or that above and that below
};

// A tree: a trunk the walker cannot pass with a crown drawn over ground the
// walker crosses under it. One height per column cannot hang the crown over
// that ground, so the whole picture stands upright on the trunk's foot, the
// way the art draws it (a pixel h px above the foot row is h px up).
struct TreeProp {
    int foot = 0;   // world art row just south of the trunk: where it stands
    int floor = 0;  // lift (relative to base()) of the ground at its foot
    int x_min = 0, x_max = 0, y_min = 0;  // its picture, world art tiles
    int cells = 0;  // of its picture, with those the edge of the map cuts off
    float trunk_x = 0.0f;  // world px center of the trunk's blocked stem columns
    // An oak on a forest's edge (HeightObjects b3): its crown is the art
    // inside this circle (world art px) above the row crown_end; the rest of
    // its cells' art is the canopy round it. radius 0: the cells are the tree.
    float crown_x = 0.0f, crown_y = 0.0f, crown_radius = 0.0f;
    int crown_end = 0;
    // The commonest ground-layer tile on the walkable cells round its foot
    // (0: none seen): what its cells show where it took the ground layer's
    // art, and whose colours in its picture are that ground, not the tree.
    std::uint16_t plain_ground = 0;
    // Known by its picture alone (HeightPlan.cpp); and that touches the crowns
    // of a wood, whose edge it may be if it looks like no tree of the pack.
    bool over_cliff = false;
    bool beside_wood = false;
};

// Where a character whose feet are drawn at an art pixel stands in the world
// (world px, y up). Off a pass this is the oblique rule (y = lift, z = art
// row + lift); on a pass the feet climb the stairs.
struct StandPoint {
    float y = 0.0f;
    float z = 0.0f;
};

// What outdoor terrain on the walk map's plan reads of the tiles, beside what
// every solve does.
struct PlanArt {
    const TileMaterials* materials = nullptr;
    // Cliff kit per BG tile, -1 where the pack has none (may be null: no kits).
    const std::vector<std::int16_t>* cliff_tile_kit = nullptr;
    // Decodes the cells of the window, whose cell (0, 0) is (x0, y0) of the world, by
    // itself where this is empty. A plan without cells ends the solve there: the caller
    // wanted no more than them.
    std::function<TerrainPlan(const PlanMap& map, int x0, int y0)> decode;
};

// Blocks the cells of `world` that only the live walk map opens and that are not
// painted as ground: where an enemy passed. False: there were none.
bool close_footprints(WorldMap* world, const PlanArt& art);

// A cell of a planned map where the flat top of raised ground ends, or rock
// whose picture moved with that top. Bit y * 8 + x is pixel (x, y).
struct TopEdge {
    int cell = 0;              // y * width + x in the window
    std::uint64_t top = 0;     // pixels of the top
    std::uint64_t ground = 0;  // pixels of the ground it rises from; the rest is rock
    std::uint64_t back = 0;    // rock where the top was painted before it moved
    std::array<std::uint8_t, 64> up{};    // how many pixels north of each pixel of the top its art is painted
    std::array<std::uint8_t, 8> front{};  // the same for the rock below it, at its brink; at its foot, none
    float level = 0.0f, foot = 0.0f, low = 0.0f;  // of the top, of that rock's foot and of `ground`, in tiles
};

struct PlanEdges {
    // Per cell. Of rock: its pixels painted as such, the others being the
    // ground's beside it. Of ground under a top: the pixels of rock in that art.
    std::vector<std::uint64_t> rock;
    std::vector<std::uint64_t> stone;  // per cell painted as rock: its pixels in the colours of rock
    std::vector<TopEdge> tops;         // by cell

    // A cell's edge, null where it has none.
    const TopEdge* top_of(int cell) const {
        const auto it = std::lower_bound(tops.begin(), tops.end(), cell, [](const TopEdge& e, int c) { return e.cell < c; });
        return it != tops.end() && it->cell == cell ? &*it : nullptr;
    }
};

class HeightModel {
public:
    static constexpr int kMinFaceTiles = 3;
    // Slivers of ground (cut off by the window edge, gaps between rocks) are
    // too small to trust a vote from; they take a neighbour's level instead.
    static constexpr int kMinVotingRegion = 8;
    // A face's rim slants at most this many rows per column. Along a steeper
    // edge the column runs follow the edge itself (a plateau's west or east
    // side, which faces away and is drawn as a thin line of pebbles), so their
    // length is how long the line is on screen, not a drop. Measured on the
    // first area's dirt path: its west rim (2-3 rows per column, with a rock
    // outcrop on it) voted the grass beside it 12, 13 and 20 tiles above the
    // path; the path's real south cliff says 8 below. Its 45 degree east
    // cliff measures under 2.
    static constexpr int kMaxRimSlope = 3;
    // A level is committed to memory only if every vote that placed it was
    // cast by at least this many columns. Fewer columns cannot tell a short
    // face from a slanted rim (the dirt path's 3-row pebble runs vote like a
    // 3-tile cliff, the wrong way); such a level stays tentative and is solved
    // again until a wider face, seen later, decides it.
    static constexpr int kFirmColumns = 4;
    // Multi-tier mountain climbs (e.g. Northern Mountains, 5 tiers ~38 tiles +
    // 18-tile south cliff + top north cliff) span up to ~62 tiles; staying
    // below 64 keeps uint64_t level bitmasks and kMaxRoofLift (64) valid.
    static constexpr int kMaxLift = 62;
    // Maximum blocked run depth before an outdoor mass counts as seen from
    // above rather than a standing wall (HeightObjects d/f).
    static constexpr int kMaxRunRows = 24;
    // A house's roof (HeightObjects f) may rise past the terrain's levels: on
    // ground at the top of them it has nowhere else to go (a
    // pagoda: floor 17, walls 4, roof 5). Every step of it is north of its
    // front wall, so it stays inside the mesher's grid.
    static constexpr int kMaxRoofLift = 64;
    // A cliff the ground goes round (step 1b) is at least this tall. Real
    // ones are 8 rows; the 4-row rock ledge in the
    // village meadow would lift the meadow behind it.
    static constexpr int kMinSlopeFace = 6;
    // A pass is at most this many tiles wide and this many cells big; wider
    // strips between two levels are terraces, not paths through a ridge.
    static constexpr int kMaxPassColumns = 8;
    static constexpr int kMaxPassCells = 64;
    // Rooms (step 5c). The floor is "off the ground layer" when at least 4 in
    // 5 of at least this many open cells have no ground-layer tile: measured
    // in the first house's bedroom, where BG3 only holds the grass seen
    // through the window (8 of 336 open cells) and BG2 the whole room.
    static constexpr int kMinRoomCells = 16;
    // Furniture stands at most this high in front of the wall behind it. The
    // art cannot say (a box d deep and h high is drawn over d + h rows); the
    // bed and the desk are drawn about 1.5 tiles high, under the walker's
    // 3-tile body.
    static constexpr int kPropTiles = 2;
    // The tallest wall stood whose far end is not drawn (HeightObjects f):
    // the ruined city's tower and buildings, 10-18 tiles, reach its map's
    // top; the village's forest mass, 19-24, is no wall.
    static constexpr int kMaxWallTiles = 18;
    // How far along a wall (columns each way) its foot row is looked for
    // behind a piece of furniture: wider than half the widest piece measured
    // (the bed and the desk are 5 columns).
    static constexpr int kWallReach = 8;
    // Furniture stands out of the wall with a sharp side: from one column to
    // the next the foot row jumps by its depth (desk 2, bed 4, the kitchen's
    // stove 2). A wall that curves or slants (the ruined city's round
    // tower) moves its foot by at most one row per column. Only a jump
    // this big reaches the wall behind; smaller steps are the same wall.
    static constexpr int kFurnitureStep = 2;
    // An object's top drawn over walkable ground reaching past its footprint
    // farther than this many columns and than half the footprint's width is
    // a canopy (a tree's crown over its trunk), which one height per column
    // cannot hang; measured: the house's eaves reach 1 column past 22, the
    // pagoda's 3 past 10, the village oak's crown 4 past a 2-column trunk.
    static constexpr int kCanopyReach = 2;
    // A crown that reaches no farther than kCanopyReach is still a canopy
    // when it rises at least this many rows over its footprint on a stem no
    // wider than the footprint and spreads past the footprint on both sides
    // (West City palms, 3-tile planter, 1-tile trunk 5 rows
    // tall, 5-tile crown).
    static constexpr int kTallCrownRows = 6;
    // A crown bigger than this (cells over walkable ground) is a canopy
    // spreading over many trunks or none, not one tree: it stays flat.
    static constexpr int kMaxCrownCells = 256;
    // An oak's stump on a forest's edge (HeightObjects b3): at most this wide
    // and deep (measured: 2 wide, 2-3 rows).
    static constexpr int kMaxStumpTiles = 3;
    static constexpr int kMaxStumpRows = 4;

    // Per-BG-tile bitmask passed to solve() when asset-pack `forest` rules are
    // active: over-walker canopy tiles hidden for 3D trees, and ground trunk/fill
    // tiles cleared underneath them.
    static constexpr std::uint8_t kForestCanopy = 1;
    static constexpr std::uint8_t kForestClear = 2;
    // Bits from kForestSinkShift up: how many tiles below the walker's plane
    // the floor of a forest lies when the game paints its canopy on the ground
    // layer (crowns seen from above, rows of the canopy flush with the grass).
    static constexpr int kForestSinkShift = 2;
    static constexpr int kMaxForestSink = 63;
    // A ground-layer canopy patch smaller than this (cells) is a lone bush or
    // stamp fragment, not a forest on a lower plane: it stays at its level.
    // Forest belts run 100+ cells; one oak stamp is 7x9.
    static constexpr int kMinSunkenForestCells = 24;

    // Solves the art rectangle [x0, x0+w) x [y0, y0+h) (world tiles).
    // `tile_roles` (optional, one TileRole per BG tile number, 1024 entries)
    // forces how a tile reads; the asset profile fills it.
    // `prop_clears` (optional) lists world-tile boxes replaced by 3D prop models.
    // `tile_forest` (optional, 1024 entries) marks `kForestCanopy`/`kForestClear`.
    // `tile_rgb` (optional, 1024 mean colours, voxel/TileColour.h) picks the
    // ground under trees by colour family.
    // `overlook`: the field's parallax layer paints land far below it
    // (render/ParallaxRelief.h). Outdoors, the map's own blank cells are that
    // land, not the edge of what is known: its rim stays whole (no frontier
    // fade) and hangs rock toward it, as along a stitched seam.
    // `plan_art` (optional): solve an outdoor map on its walk map's plan
    // (HeightPlan.cpp) instead of off the oblique projection; rooms, caves and
    // maps not in the ROM keep the projection.
    void solve(const WorldMap& world, int x0, int y0, int w, int h,
               const std::uint8_t* tile_roles = nullptr,
               const std::vector<PropClear>* prop_clears = nullptr,
               const std::uint8_t* tile_forest = nullptr,
               const std::vector<std::array<int, 4>>* stitched_rects = nullptr,
               const std::uint32_t* tile_rgb = nullptr,
               bool stitched_neighbor = false,
               bool overlook = false, const PlanArt* plan_art = nullptr);

    // The solved map stands on its walk map's plan: every cell keeps its
    // place and height only raises it, so art lifted by h is not drawn h rows
    // further south as the oblique projection has it.
    bool planned() const { return !plan_.cells.empty(); }
    // The plan's cell under a world tile; Void outside the window.
    PlanCell plan_at(int wx, int wy) const {
        return planned() && inside(wx, wy) ? plan_.at(wx - x0_, wy - y0_) : PlanCell{};
    }
    // How high the ground goes on past the edge of the map, on that beside it, in tiles as
    // PlanCell::height: PlanBorder::kNone where it does not.
    float ground_past(int wx, int wy) const { return plan_.past.at(wx - x0_, wy - y0_); }
    // The cell of the map beside it there, Void where none goes on.
    PlanCell plan_past(int wx, int wy) const { return plan_.past.cell(wx - x0_, wy - y0_); }
    // Where world tile (0, 0) lies on the land of all maps this one hangs together with, and how
    // high its level 0 does.
    int land_x() const { return plan_.land_x - x0_; }
    int land_y() const { return plan_.land_y - y0_; }
    int plan_zero() const { return plan_.zero; }
    // Rows that something `lift` tiles up (relative to base()) stands south of
    // the art it is drawn at.
    int depth_shift(int lift) const { return planned() ? 0 : lift + base_; }
    // The same in world px, for a point at world height y.
    float depth_shift_px(float y) const { return planned() ? 0.0f : y; }
    // PlanEdges::rock of a world tile, and PlanEdges::tops, null where it has none.
    std::uint64_t rock_pixels(int wx, int wy) const {
        return planned() && inside(wx, wy) && !edges_.rock.empty() ? edges_.rock[static_cast<std::size_t>((wy - y0_) * w_ + wx - x0_)] : ~0ull;
    }
    std::uint64_t stone_pixels(int wx, int wy) const {
        return planned() && inside(wx, wy) && !edges_.stone.empty() ? edges_.stone[static_cast<std::size_t>((wy - y0_) * w_ + wx - x0_)] : 0;
    }
    // The holes in its cliffs, in world tiles.
    std::vector<PlanHole> holes() const {
        std::vector<PlanHole> found = holes_;
        for (PlanHole& h : found) h = {h.x0 + x0_, h.x1 + x0_, h.top + y0_, h.foot + y0_, h.cave};
        return found;
    }
    bool has_top_edges() const { return planned() && !edges_.tops.empty(); }
    const TopEdge* top_edge(int wx, int wy) const {
        return planned() && inside(wx, wy) ? edges_.top_of((wy - y0_) * w_ + wx - x0_) : nullptr;
    }
    // A planned map with its ground laid level: the objects by themselves.
    HeightModel on_level_ground() const;

    // Every lift in the cells is relative to this absolute level (the lowest
    // in the window), so the mesher's grid stays non-negative. World heights
    // are (lift + base) tiles.
    int base() const { return base_; }
    // Whether the walkable floor is drawn off the ground layer (a room on
    // BG2): the strip hidden behind a block then continues with that layer.
    bool room() const { return room_; }
    // Whether the current area is indoors (a room or surrounded by black Void
    // borders): keeps dark unmapped edges and neutral indoor lighting.
    bool indoors() const { return indoors_; }
    // How far, in tiles, stairs lead down under the lowest floor through a hole in it (ReliefBox::Gone).
    int well_depth() const { return well_depth_; }
    // Land lies far below this outdoor map (the `overlook` of solve).
    bool overlook() const { return overlook_; }
    // Trees found by the last solve (step 5c); ArtCell::tree indexes them.
    const std::vector<TreeProp>& trees() const { return trees_; }
    // Prop boxes cleared in the last solve; ArtCell::prop indexes them.
    const std::vector<PropClear>& prop_clears() const { return prop_clears_; }

    // Remembered levels (absolute, per world cell) for the current area.
    bool save_memory(const std::string& path) const;
    void clear_memory() { memory_.clear(); }
    bool load_memory(const std::string& path, std::uint64_t area);
    // The per-cell classification grid LOG2V_DEBUG_HEIGHTS=2 prints.
    std::string debug_grid() const;

    // Lays the cells of a room at the heights the pack gives (ReliefBox), later boxes over earlier ones.
    void lay_relief(const std::vector<ReliefBox>& boxes);
    // Flattens solved cells replaced by a smooth 3D dome wall:
    // mask[i]==1 -> flat floor at floor_lift (not stood, not outside);
    // mask[i]==2 -> outside void at 0 (not stood). Preserves any tree on the cell.
    void flatten_dome_cells(const std::vector<std::uint8_t>& mask, int floor_lift) {
        if (static_cast<int>(mask.size()) != w_ * h_) return;
        for (int i = 0; i < w_ * h_; ++i) {
            if (mask[static_cast<std::size_t>(i)] == 0) continue;
            ArtCell& c = cells_[static_cast<std::size_t>(i)];
            c.kind = ArtCell::Ground;
            c.stood = false;
            c.card = false;
            c.eave = ArtCell::NoEave;
            c.eave_layers = 0;
            if (mask[static_cast<std::size_t>(i)] == 1) {
                c.outside = false;
                c.lift = static_cast<std::int8_t>(floor_lift);
                c.base = c.art_base = c.stand = static_cast<std::int8_t>(floor_lift);
            } else {
                c.outside = true;
                c.lift = c.base = c.art_base = c.stand = 0;
            }
        }
    }

    // A field floating in space (a starfield backdrop) is a rock
    // drawn from straight above, not in oblique projection: its dark rim is
    // the body curving away, never a cliff. Every drawn cell becomes flat
    // ground at the lowest level; the rim's curve is bent into the mesh
    // (voxel/FloatingRock), which keeps top-down art where it is drawn.
    void settle_floating_field();

    // Hides edge-fill cells after a solve so a stitched neighbour keeps the
    // exact heights solved with its fill while emitting geometry only for its
    // own map box (never overlapping the active map's fill).
    void clip_filler(const WorldMap& world) {
        if (known_.size() != static_cast<std::size_t>(w_ * h_)) return;
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                if (world.filler(x0_ + x, y0_ + y)) {
                    const std::size_t i = static_cast<std::size_t>(y * w_ + x);
                    known_[i] = 0;
                    cells_[i] = ArtCell{};
                }
            }
        }
    }

    int x0() const { return x0_; }
    int y0() const { return y0_; }
    int width() const { return w_; }
    int height() const { return h_; }
    bool inside(int wx, int wy) const {
        return wx >= x0_ && wy >= y0_ && wx < x0_ + w_ && wy < y0_ + h_;
    }
    const ArtCell& at(int wx, int wy) const {
        return cells_[static_cast<std::size_t>((wy - y0_) * w_ + (wx - x0_))];
    }
    // Height (tiles) of whatever a character standing on art tile (wx, wy)
    // stands on. Faces resolve to the ground at their foot or top.
    int stand_lift(int wx, int wy) const;
    // Feet drawn at art pixel (px, py) (world px; the feet line is the row
    // boundary at py): where they stand in the world.
    StandPoint stand_point(float px, float py) const;
    // The ground of a planned map within a cell, or the way under an arch, as the terrain
    // slopes it (corner_height in TerrainColumns.cpp), in tiles as PlanCell::height. Nothing
    // where he stands on another thing: a deck, an object, rock.
    std::optional<float> ground_on_plan(int wx, int wy, float across, float down) const;
    // stand_point for a sprite: feet drawn on the lower half of a cliff face
    // stand at its foot, against the wall, not at the top level out in the air.
    StandPoint actor_stand_point(float px, float py) const;
    // How high the way on from the mouth of a cave lies under the mountain, whose top is all the map
    // shows there; nothing where it goes to none.
    std::optional<float> way_into_cave(int tx, int ty) const;
    // Tiles from art tile (wx, wy) to the nearest cell nobody has seen (or
    // outside the map), capped at kFrontierTiles: drives the fade into haze.
    int frontier(int wx, int wy) const {
        if (!inside(wx, wy)) return 0;
        return frontier_[static_cast<std::size_t>((wy - y0_) * w_ + (wx - x0_))];
    }
    static constexpr int kFrontierTiles = 3;
    // The window is indoors when its `outside` void is at least 1 cell per this
    // many open ground cells (see solve()).
    static constexpr int kIndoorGroundPerVoid = 4;
    // The projected south wall can cover this many rows of walkable floor.
    static constexpr int kMaxCutaway = 4;
    // A cell's level is committed to memory once it is this far inside the
    // known world (the cliff that decides it is then in view too).
    static constexpr int kCommitTiles = 6;

private:
    void hide_flat_fill_rock(const WorldMap& world, const std::vector<std::uint8_t>& foot_rock);
    void stand_blocked_art(const WorldMap& world, const std::vector<std::uint8_t>& known,
                           const std::vector<std::uint8_t>& outside,
                           const std::uint8_t* tile_roles,
                           const std::uint8_t* tile_forest,
                           const std::uint32_t* tile_rgb,
                           const std::vector<std::uint8_t>* terrain);
    void raise_onto_plan(TerrainPlan plan);
    // Per cell, for hang_rim: 1 on the deck of a bridge through the air, 2 beside it.
    std::vector<std::uint8_t> spanned_cells(const WorldMap& world) const;
    int x0_ = 0, y0_ = 0, w_ = 0, h_ = 0;
    int base_ = 0;
    bool room_ = false;
    bool indoors_ = false;
    int well_depth_ = 0;
    bool overlook_ = false;
    std::vector<ArtCell> cells_;
    std::vector<TreeProp> trees_;
    std::vector<PropClear> prop_clears_;
    std::vector<std::uint8_t> known_;
    std::unordered_map<std::int64_t, std::int16_t> memory_;
    std::uint64_t memory_area_ = 0;
    std::vector<int> region_;  // per cell, -1 when not ground
    TerrainPlan plan_;         // empty: solved off the projection
    std::vector<PlanHole> holes_;  // of its cliffs; cells of the window
    PlanEdges edges_;
    std::vector<std::uint8_t> frontier_;
};

}  // namespace log2v
