// How high the decoder lays ground: pieces of it, the edges the map draws, what stands on it,
// and wide fields. Every drawing is cut from a field map and made plain; each fails without
// the rule it is for.
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "PlanDrawing.h"
#include "voxel/GroundPattern.h"

namespace {

using namespace drawn;

// ---- a few cells ----------------------------------------------------------------

// What shows of a forest's floor between the trees lies as that does round them, whatever
// the rock under the crowns beside it says.
void ground_between_trees_is_no_hill() {
    const TerrainPlan p = decode(draw({
        "............",
        "..tttttttt..",
        ".tttggggttt.",
        ".tttgggtttt.",
        ".ttthhhtttt.",
        ".tttthhtttt.",
        "..tttttttt..",
        "............",
        "............",
    }));
    for (int x = 4; x < 8; ++x) CHECK(height(p, x, 2) < 0.1f);
}

// Ground at the end of a floor over a lower part of its cliff is no pit in it. Where trees stand
// on it they may hide an edge between the two.
void a_few_cells_are_no_pit() {
    const TerrainPlan p = decode(draw({".....ggg", "#####ggg", "########", "########", "###.....", "........"}));
    CHECK(level(p, 2, 0) == 3 && level(p, 6, 0) == 3);
    const TerrainPlan wood = decode(draw({
        "............",
        "............",
        "gg##########",
        "gg##########",
        "tt##########",
        "tttt........",
        "tttt........",
        "............",
    }));
    CHECK(level(wood, 5, 0) == 3 && level(wood, 0, 2) == 0);
}

// Few cells between two lines of stones, and such a line itself, say nothing of the ground
// beside them.
void stones_alone_are_no_plateau() {
    const TerrainPlan scrap = decode(draw({"gggggrr", "gggrrrg"}));
    CHECK(level(scrap, 6, 1) == level(scrap, 0, 0));
    const TerrainPlan line = decode(draw({"....rrrr", "....rrbb", "...rrb..", "...rr...", "..rr....", "........", "........"}));
    CHECK(level(line, 4, 3) - level(line, 7, 3) == 1);
}

void a_patch_lies_level_with_his_floor_whatever_rock_is_under_it() {
    const TerrainPlan p = decode(draw({"...gg", "...##", "...##", "...##", ".....", "....."}));
    CHECK(level(p, 3, 0) == level(p, 2, 0));
}

// ---- edges ----------------------------------------------------------------------

// Something bars his way across one floor. Bright pixels are no edge on earth as bright, but
// on any other ground they are rock.
void a_bar_across_his_way_lies_on_one_floor() {
    const std::vector<std::string> map = {"......", "......", "gg####", "gg####", "..####", "......", "......"};
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 3, 0) == level(p, 3, 5));
    PlanMap m = draw(map);
    fill(m, &m.specks, 0, 2, 1, 3, std::uint8_t{30});
    CHECK(level(decode(m), 3, 0) > level(decode(m), 3, 5));
    fill(m, &m.lit, 0, 0, 1, 6, std::uint8_t{30});
    CHECK(level(decode(m), 3, 0) == level(decode(m), 3, 5));
    // Nor are the two levelled one by one.
    const TerrainPlan wide = decode(draw({"........", "ggg#####", ".....###", "...#####", "...#####", "....bbgg"}));
    CHECK(std::abs(height(wide, 1, 0) - height(wide, 1, 2)) < 0.5f);
}

// Stones lie on ground that goes on level from his floor: it is no plateau for them.
void ground_that_goes_on_from_his_floor_stays_level() {
    const TerrainPlan p = decode(draw({"...,,", "ggrrg", "ggrrg", "ggggg", "....."}));
    CHECK(level(p, 0, 2) == level(p, 0, 0));
}

void a_long_line_of_stones_is_the_edge_of_what_lies_past_it() {
    const TerrainPlan p = decode(draw(rows_of(7, "..rggg")));
    for (int y = 0; y < 7; ++y) CHECK(level(p, 4, y) - level(p, 0, y) == 2);
}

void a_plateau_stands_over_the_ground_behind_its_edge() {
    const TerrainPlan p = decode(draw({"gggggg", "##grrr", "##gggr", "##gggg", "##ggg#", ".ggg##", "......"}));
    CHECK(level(p, 3, 2) - level(p, 3, 0) == 2);
}

// The line ends a cell short of the cliff it runs to: the plateau past it is as high as that.
void a_line_of_stones_goes_on_to_the_rock_it_runs_to() {
    const TerrainPlan p = decode(draw({"ggrrrr", "grgggg", "gggggg", "#ggggg", "######"}));
    CHECK(level(p, 3, 2) - level(p, 0, 0) == 3);
}

// Under a cliff of his own floor ground meets that along its side with no edge drawn, and a
// beach does between two pools: neither lies as high.
void ground_at_the_foot_of_his_cliff_is_no_verge() {
    std::vector<std::string> map = rows_of(2, ".........");
    append(&map, rows_of(3, "#######.."));
    append(&map, {"######gg."});
    append(&map, rows_of(3, "ggggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 2, 0) - level(p, 2, 7) == 3);
    const TerrainPlan beach = decode(draw({"..g~", ".gg~", "gggg", "###g", "###g", "gggg"}));
    CHECK(level(beach, 0, 0) - level(beach, 1, 5) == 2);
}

// Rock between ground he never walks on and a floor before it, though it has no edge above.
void a_ledge_stands_over_what_lies_below_it() {
    std::vector<std::string> map = rows_of(3, "g#ggg");
    append(&map, rows_of(2, "r#ggg"));
    append(&map, {"r##gg", "g####", "gg###", "ggg##", "ggggg"});
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 4, 1) - level(p, 0, 1) == 3);
    // More columns of rock go down from it than up from it.
    std::vector<std::string> both = {"....#ggg"};
    append(&both, rows_of(3, ",###gggg"));
    append(&both, rows_of(2, ".ggggggg"));
    append(&both, {"...,gg##", "....####", "....####", "....####", "........"});
    const TerrainPlan q = decode(draw(both));
    CHECK(level(q, 6, 4) - level(q, 0, 4) == 4);
}

// The next map begins with plain ground where the top of an outcrop ends with this one.
void a_top_ends_with_its_map() {
    PlanMap m = draw({"ggggggg", "rrrrrgg", "ggggggg", "ggggggg", "#ggg#gg", "#####gg"});
    fill(m, &m.of_map, 5, 0, 6, 5, std::uint8_t{1});
    const TerrainPlan p = decode(m);
    CHECK(level(p, 2, 3) - level(p, 6, 3) == 3 && level(p, 2, 0) == level(p, 6, 3));
}

// The last cells of a map may be the first of a field that goes on: they are no rim of the
// rock beside them. So may those beside open air.
void ground_at_the_end_of_a_map_is_no_rock() {
    const TerrainPlan p = decode(draw({"gggggggg", "########", "########", "########"}));
    CHECK(p.at(3, 0).kind == Kind::Land && level(p, 3, 0) == 5);
    const TerrainPlan air = decode(draw({"A######", "A######", "Ag#####", "Ag#####", "Ag#####", "Ag#...."}));
    CHECK(air.at(1, 3).kind == Kind::Land && level(air, 1, 3) - level(air, 4, 5) == 8);
}

// ---- objects ----------------------------------------------------------------------

// A house at the foot of a cliff parts the ground it stands on, and lies level with both
// pieces. One that stands on both sides of a cliff does not.
void a_house_stands_on_one_ground() {
    const TerrainPlan p = decode(draw({
        "gggggggggg",
        "gggggggggg",
        "##########",
        "ggggoooogg",
        "ggggoooogg",
        "####oooo..",
        "####......",
        "..........",
    }));
    CHECK(level(p, 1, 3) == level(p, 9, 3));
    std::vector<std::string> tall = rows_of(2, "ggggggoo");
    append(&tall, rows_of(6, "######oo"));
    append(&tall, {"ggggggoo", "gggggggg", "########", "........"});
    const TerrainPlan q = decode(draw(tall));
    CHECK(level(q, 1, 0) - level(q, 1, 8) == 6);
}

// So does a stone. Behind a plateau one of its columns may hide the edge stones there and touch
// the ground on top; it stands on that where most of them do. The one beside it on the plateau
// stays there.
void a_stone_stands_on_one_ground() {
    const auto behind = [](const std::string& edge) {
        std::vector<std::string> map = rows_of(3, "gggggggggggggggg");
        append(&map, rows_of(3, "gggggooooggggggg"));
        append(&map, {edge});
        append(&map, rows_of(4, "gggggggggggggggg"));
        append(&map, rows_of(5, "################"));
        append(&map, rows_of(6, "................"));
        PlanMap m = draw(map);
        fill(m, &m.model, 5, 3, 8, 5, std::uint8_t{1});
        return decode(m);
    };
    const TerrainPlan low = behind("rrrrrrrrgrrrrrrr"), top = behind("rrrrrggggrrrrrrr");
    CHECK(level(low, 1, 8) > level(low, 1, 1));
    for (int x = 5; x <= 8; ++x) CHECK(level(low, x, 5) == level(low, 1, 1));
    CHECK(level(top, 1, 8) > level(top, 1, 1) && level(top, 5, 4) == level(top, 1, 8) && level(top, 8, 5) == level(top, 1, 8));

    const auto beside = [](int on_top, int below, std::uint8_t second) {
        std::vector<std::string> map = rows_of(9, "gggggggggr......");
        append(&map, rows_of(5, "##########......"));
        append(&map, rows_of(3, "................"));
        PlanMap m = draw(map);
        fill(m, &m.cells, 10 - on_top, 4, 9 + below, 6, PlanMap::Cell::Object);
        fill(m, &m.model, 10 - on_top, 4, 9, 6, std::uint8_t{1});
        fill(m, &m.model, 10, 4, 9 + below, 6, second);
        return m;
    };
    const auto step = [](const PlanMap& m) {
        const TerrainPlan p = decode(m);
        CHECK(level(p, 11, 8) == level(p, 10, 5));
        return level(p, 9, 5) - level(p, 10, 5);
    };
    CHECK(step(beside(2, 2, 1)) == 0 && step(beside(1, 3, 1)) == 0);
    CHECK(step(beside(2, 2, 2)) > 2);  // two of them
    CHECK(step(beside(3, 3, 1)) > 2);  // a house
    PlanMap low_step = beside(2, 2, 1);
    fill(low_step, &low_step.known, 0, 0, 9, 8, 1.0f, PlanMap::kUnknown);
    fill(low_step, &low_step.known, 10, 0, 15, 8, 0.0f, PlanMap::kUnknown);
    CHECK(step(low_step) == 1);
}

// Beside the border of two maps it does not stand on the other's ground, near as that may be.
void an_object_stands_on_its_own_map() {
    PlanMap m = draw(rows_of(3, "..ooooo..."));
    fill(m, &m.of_map, 3, 0, 9, 2, std::uint8_t{1});
    fill(m, &m.known, 0, 0, 1, 2, 5.0f, PlanMap::kUnknown);
    fill(m, &m.known, 7, 0, 9, 2, 0.0f, PlanMap::kUnknown);
    const TerrainPlan p = log2v::decode_terrain_plan(m);
    CHECK(height(p, 2, 1) - height(p, 3, 1) == 5.0f && height(p, 3, 1) == height(p, 8, 1));

    PlanMap model = draw({"......", ".oooo.", ".oooo.", ".gggg.", ".gggg.", "......"});
    fill(model, &model.model, 1, 1, 4, 2, std::uint8_t{1});
    fill(model, &model.of_map, 0, 3, 5, 5, std::uint8_t{1});
    fill(model, &model.known, 0, 3, 5, 5, -5.0f, PlanMap::kUnknown);
    fill(model, &model.known, 0, 0, 5, 0, 0.0f, PlanMap::kUnknown);
    const TerrainPlan q = log2v::decode_terrain_plan(model);
    CHECK(height(q, 2, 1) == height(q, 2, 0) && height(q, 2, 1) - height(q, 2, 3) == 5.0f);
}

// Where a few crowns of a forest further down were not told from trees up here, its floor goes
// on under them.
void a_gap_in_a_lower_forest_shows_its_floor() {
    const TerrainPlan p = decode(draw({
        "...........",
        "..SSSSSSS..",
        "..SSttSSS..",
        "..SStttSS..",
        "..SSSSSSS..",
        "...........",
        "...........",
    }));
    CHECK(height(p, 4, 2) == height(p, 3, 2) && height(p, 0, 2) - height(p, 4, 2) == 12.0f);
}

void a_wall_goes_down_to_the_floor_of_a_lower_forest() {
    std::vector<std::string> map = rows_of(2, "gggggggggg..");
    append(&map, {"##########.."});
    append(&map, rows_of(3, "SSSSSSSSS#.."));
    append(&map, {"............"});
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 4, 2) < level(p, 4, 0) - 5.0f && height(p, 9, 4) < level(p, 11, 4) - 3.0f);
}

// ---- wide ground --------------------------------------------------------------------

// A terrace may be one cell wide where it turns, and is the same ground on both sides of that.
// A strip with the stones of an edge in it is the cliff's own.
void a_narrow_place_does_not_part_a_terrace() {
    PlanMap m = draw({"gggggggg", "####gggg", "########", "########", "gg######", "ggggg###", "####gggg", "######gg", "########", "########", "........", "........"});
    const TerrainPlan p = decode(m);
    CHECK(level(p, 0, 5) == level(p, 7, 6));
    for (int x = 0; x < 8; ++x) CHECK(height(p, x, 8) < height(p, 0, 5) + 0.1f);
    fill(m, &m.specks, 2, 5, 5, 6, std::uint8_t{20});
    const TerrainPlan q = decode(m);
    CHECK(level(q, 0, 5) != level(q, 7, 6));
}

void two_fields_with_a_way_between_them_are_one() {
    std::vector<std::string> map = rows_of(5, "gggggggg");
    append(&map, {"ggg##ggg", "######gg", "######gg"});
    append(&map, rows_of(5, "gggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 0, 0) == level(p, 0, 12));
    // Not where the cliff between them is wide, as its few rows say.
    std::vector<std::string> cliff = {"gggg......", "gggg......", "gg........", "gg........"};
    append(&cliff, rows_of(6, ".........."));
    append(&cliff, {"######....", "#####.....", "####......"});
    append(&cliff, rows_of(5, ".........."));
    const TerrainPlan q = decode(draw(cliff));
    CHECK(level(q, 5, 0) - level(q, 5, 17) == 2);
}

// Laid flat it would lose a cliff in the middle of it: the ground round that keeps its way
// up, and goes on evenly from there.
void a_field_keeps_the_cliff_in_it() {
    const TerrainPlan p = decode(draw({"............", "......######", ".......#####", "........####", "............", "............"}));
    CHECK(height(p, 11, 0) - height(p, 11, 5) > 1.5f);
    std::vector<std::string> hill = rows_of(4, "............");
    append(&hill, {"####........", "#####.......", "######......", "####........", "###.........", "##.........."});
    append(&hill, rows_of(4, "............"));
    const TerrainPlan q = decode(draw(hill));
    CHECK(height(q, 0, 3) - height(q, 0, 10) > 2.0f);
    for (int x = 0; x < 11; ++x) CHECK(std::abs(height(q, x, 3) - height(q, x + 1, 3)) < 0.5f);
}

// Two wide halves of a meadow lie four tiles apart: between them it climbs over many cells.
void a_meadow_has_no_bank_across_it() {
    std::vector<std::string> map = rows_of(2, "ooooo....oo..............oo.....");
    append(&map, {"oooo............................"});
    append(&map, rows_of(3, "oo.............................."));
    append(&map, rows_of(6, "................................"));
    append(&map, {"............#######.............", ".............###################"});
    append(&map, rows_of(4, "...............#################"));
    append(&map, {"..................##############", "...................#############"});
    append(&map, rows_of(10, "................................"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 25, 6) - height(p, 0, 6) == 4.0f);
    for (int x = 0; x < 30; ++x) CHECK(height(p, x + 1, 6) - height(p, x, 6) < 0.7f);
}

// Every cell of a path that climbs is part of the slope, one that comes to lie on a whole level
// too: flat it would be a step. The floors at its ends are none of it.
void a_slope_has_no_steps_in_it() {
    std::vector<std::string> map = rows_of(6, "................");
    append(&map, rows_of(6, "..##############"));
    append(&map, rows_of(6, "................"));
    const TerrainPlan p = decode(draw(map));
    for (int y = 4; y < 13; ++y) CHECK(p.at(0, y).ramp && p.at(1, y).ramp);
    CHECK(!p.at(1, 3).ramp && height(p, 1, 3) - height(p, 1, 4) > 0.3f);
}

// Along a path that climbs seven tiles a level plateau would stand far over the lower end.
void a_plateau_along_a_steep_path_leans_with_it() {
    std::vector<std::string> map = rows_of(2, "............");
    append(&map, rows_of(8, ".....#######"));
    append(&map, {".....##.....", "bbbbb##bbbbb"});
    append(&map, rows_of(9, "gggggggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 0, 11) - level(p, 11, 11) == 7);
    CHECK(height(p, 0, 12) > height(p, 11, 12) + 2.0f);
}

// Water that leaves the map along forty cells is the sea, on whichever side.
void the_sea_is_level_on_both_sides_of_the_land() {
    const auto row = [](char c) { return std::string(46, c); };
    std::vector<std::string> map = rows_of(2, row('~'));
    append(&map, {row('r')});
    append(&map, rows_of(3, row('g')));
    append(&map, rows_of(6, row('#')));
    append(&map, rows_of(2, row('~')));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 3, 0) == level(p, 3, 13) && level(p, 3, 4) - level(p, 3, 0) == 6);
}

void a_beach_lies_level_with_its_water() {
    const TerrainPlan p = decode(draw({"~~....", "~~....", "~~....", "~~#...", "~~##..", "~~##.."}));
    CHECK(level(p, 4, 0) == level(p, 0, 0));
    // So it does with a stone or two on it.
    const TerrainPlan stone = decode(draw({"~~~~....", "~~~~....", "~~~~,...", "~~~~....", "~~~~....", "........"}));
    CHECK(level(stone, 7, 0) == level(stone, 0, 0));
}

void a_shore_lined_with_stones_is_a_bank() {
    // Two of its cells show none.
    std::vector<std::string> map = rows_of(2, "......,~~~~~");
    append(&map, rows_of(2, ".......~~~~~"));
    append(&map, rows_of(2, "......,~~~~~"));
    append(&map, rows_of(1, "......,,,,,,"));
    append(&map, rows_of(1, "............"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 0, 0) == level(p, 11, 0) + 2);
}

// The game paints the face of a step that looks at the viewer. Where it paints only stones, the
// ground behind them is the lower one: not that at the foot of a field of corn, a few rows deep,
// which shines as they do, nor behind a few of them.
void ground_behind_the_stones_of_his_floor_lies_lower() {
    const auto rise = [](int objects, const std::string& ground, const std::string& stones) {
        std::vector<std::string> map = rows_of(objects, std::string(ground.size(), 'o'));
        append(&map, rows_of(5 - objects, ground));
        append(&map, {stones});
        append(&map, rows_of(2, std::string(ground.size(), '.')));
        const TerrainPlan p = decode(draw(map));
        return level(p, 3, 7) - level(p, 3, 4);
    };
    CHECK(rise(0, "gggggggg", ",,,,,,,,") == 2);
    CHECK(rise(2, "gggggggg", ",,,,,,,,") == 0);
    CHECK(rise(0, "ggggg", ",,,,,") == 0);
}

// Not either where his floor was solved to lie at half a tile, one column of its cliff being
// shorter than the rest, and the two would be rounded towards each other.
void rounding_makes_no_step_smaller() {
    std::vector<std::string> map = rows_of(5, "gggggggggggg");
    append(&map, {",,,,,,......", "............", "............"});
    append(&map, rows_of(3, "############"));
    append(&map, {"######.#####"});
    append(&map, rows_of(8, "............"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 1, 6) == level(p, 1, 1) + 2);
}

// Grass in a wall comes down to the water over a cell or two and is no shore.
void a_few_cells_at_the_water_are_no_beach() {
    std::vector<std::string> map = rows_of(2, "..........");
    append(&map, rows_of(3, "####gg####"));
    append(&map, rows_of(2, "~~~~~~~~~~"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 4, 4) == level(p, 4, 0));
}

// ---- ground beyond what is drawn ------------------------------------------------------

// It repeats the pattern of the ground round it, but no stone that lies in one place of that.
// Colours a quarter of the ground has are its own, and a few pixels of another no stone.
void a_pattern_repeats_no_stones() {
    std::map<std::uint16_t, std::array<std::uint8_t, 256>> tiles;
    const auto paint = [&](std::uint16_t tile, int pixels, std::uint8_t red) {
        for (int p = 0; p < pixels; ++p) tiles[tile][static_cast<std::size_t>(4 * p)] = red;
    };
    for (std::uint16_t tile = 1; tile <= 17; ++tile) {
        paint(tile, 64, 100);
        if (tile % 4 == 1 && tile < 17) paint(tile, 30, 120);
    }
    paint(2, 3, 200);
    paint(17, 4, 250);
    const auto drawn_at = [](int x, int y) { return static_cast<std::uint16_t>(x % 4 == 1 && y % 4 == 1 ? 17 : 1 + x % 4 + 4 * (y % 4)); };
    std::vector<log2v::GroundPatternSample> ground;
    for (int y = 0; y < 16; ++y) {
        for (int x = 0; x < 16; ++x) ground.push_back({x, y, drawn_at(x, y), 100 * y + x});
    }
    const std::set<std::uint16_t> odd = log2v::odd_tiles(ground, [&](std::uint16_t tile) { return tiles[tile].data(); });
    CHECK(odd.count(17) == 1 && odd.size() == 1);
    log2v::GroundPattern pattern;
    pattern.build(ground, 17);
    log2v::GroundPattern varied = pattern;
    varied.leave_out([](std::uint16_t tile) { return tile > 8; });  // half of it
    pattern.leave_out([&](std::uint16_t tile) { return odd.count(tile) != 0; });
    for (int i = 0; i < 256; ++i) {
        const int x = i % 16, y = i / 16;
        const std::uint16_t tile = pattern.tile_at(x, y);
        CHECK(drawn_at(x, y) == 17 ? tile >= 1 && tile <= 16 : tile == drawn_at(x, y));
        CHECK(varied.tile_at(x, y) == drawn_at(x, y));
    }
}

// ---- where a map ends ------------------------------------------------------------------

// No map draws an edge along its border: ground of one that was solved a few tiles over the
// other's leans down to it.
void ground_leans_to_the_map_beside_it() {
    std::vector<std::string> map = rows_of(3, "gggggg");
    append(&map, rows_of(3, "####.."));
    append(&map, rows_of(2, "......"));
    PlanMap m = draw(map);
    fill(m, &m.of_map, 0, 0, 5, 2, std::uint8_t{1});
    const TerrainPlan p = decode(m);
    CHECK(std::abs(height(p, 5, 2) - height(p, 5, 3)) < 0.5f && height(p, 0, 0) - height(p, 5, 2) > 1.5f);
}

// The ground under the trees of a map decoded before stays; that of the wood beside them goes
// down to it.
void a_wood_goes_on_from_that_of_another_map() {
    PlanMap m = draw({"tttttt", "tttttt", "ttttgg"});
    fill(m, &m.known, 0, 0, 5, 0, -14.0f, PlanMap::kUnknown);
    const TerrainPlan p = log2v::decode_terrain_plan(m);
    CHECK(height(p, 5, 2) - height(p, 0, 0) > 8.0f);
    for (int x = 0; x < 3; ++x) CHECK(height(p, x, 1) - height(p, x, 0) == 1.0f);
}

// He has to fit under an arch.
void what_lies_over_an_arch_leaves_him_room() {
    PlanMap m = draw({"..", "gg"});
    fill(m, &m.mouth, 0, 1, 0, 1, PlanMap::kArch);
    const TerrainPlan p = decode(m);
    CHECK(level(p, 0, 1) - level(p, 0, 0) >= 5);
}

// A wall slice whose overhanging top touches a plateau beside it still stands
// on the lower ground before its foot, even when a tree stands before the foot.
void a_wall_beside_a_plateau_stands_on_its_own_ground() {
    std::vector<std::string> map = rows_of(2, "gggggggggggggg");
    append(&map, rows_of(2, "ggggggoooooogg"));
    append(&map, rows_of(5, "######oooooogg"));
    append(&map, rows_of(2, ".....gttt....."));
    append(&map, rows_of(2, ".............."));
    PlanMap m = draw(map);
    for (int x = 6; x <= 11; ++x) fill(m, &m.model, x, 2, x, 8, static_cast<std::uint8_t>(x));
    const TerrainPlan p = decode(m);
    CHECK(level(p, 1, 1) > level(p, 1, 10));
    CHECK(level(p, 6, 8) == level(p, 7, 8));
    CHECK(level(p, 6, 8) == level(p, 10, 10));
}

}  // namespace

void test_ground() {
    ground_between_trees_is_no_hill();
    a_few_cells_are_no_pit();
    stones_alone_are_no_plateau();
    a_patch_lies_level_with_his_floor_whatever_rock_is_under_it();
    a_bar_across_his_way_lies_on_one_floor();
    ground_that_goes_on_from_his_floor_stays_level();
    a_long_line_of_stones_is_the_edge_of_what_lies_past_it();
    a_plateau_stands_over_the_ground_behind_its_edge();
    a_line_of_stones_goes_on_to_the_rock_it_runs_to();
    ground_at_the_foot_of_his_cliff_is_no_verge();
    a_ledge_stands_over_what_lies_below_it();
    a_top_ends_with_its_map();
    ground_at_the_end_of_a_map_is_no_rock();
    a_house_stands_on_one_ground();
    a_stone_stands_on_one_ground();
    a_wall_beside_a_plateau_stands_on_its_own_ground();
    an_object_stands_on_its_own_map();
    a_gap_in_a_lower_forest_shows_its_floor();
    a_wall_goes_down_to_the_floor_of_a_lower_forest();
    a_narrow_place_does_not_part_a_terrace();
    two_fields_with_a_way_between_them_are_one();
    a_field_keeps_the_cliff_in_it();
    a_meadow_has_no_bank_across_it();
    a_slope_has_no_steps_in_it();
    a_plateau_along_a_steep_path_leans_with_it();
    the_sea_is_level_on_both_sides_of_the_land();
    a_beach_lies_level_with_its_water();
    a_shore_lined_with_stones_is_a_bank();
    a_few_cells_at_the_water_are_no_beach();
    ground_behind_the_stones_of_his_floor_lies_lower();
    rounding_makes_no_step_smaller();
    a_pattern_repeats_no_stones();
    ground_leans_to_the_map_beside_it();
    a_wood_goes_on_from_that_of_another_map();
    what_lies_over_an_arch_leaves_him_room();
}
