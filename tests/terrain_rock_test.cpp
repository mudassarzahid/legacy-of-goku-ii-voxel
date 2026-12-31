// How the decoder stands rock up between the grounds it lies between: where a column of it
// ends, which ground it comes down from, and where the wall stands. Every drawing is cut from
// a field map and made plain; each fails without the rule it is for.
#include <cmath>
#include <string>
#include <vector>

#include "PlanDrawing.h"

namespace {

using namespace drawn;

// ---- where a column of rock ends ----------------------------------------------------------

// Stones along the foot of a cliff are the back edge of a nearer plateau, which hides it.
void a_line_of_stones_under_a_cliff_hides_its_foot() {
    std::vector<std::string> map = rows_of(3, "########");
    append(&map, {"rrrrrrrr"});
    append(&map, rows_of(3, "gggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 3, 2) < height(p, 3, 3));
    // Not where they only come up to it from below: that is the side of one.
    std::vector<std::string> side = rows_of(3, "##########");
    append(&side, rows_of(4, "gggrr#####"));
    CHECK(height(decode(draw(side)), 3, 0) > 6.0f);
    // Nor where ground without a stone lies between.
    std::vector<std::string> gap = rows_of(3, "########");
    append(&gap, {"gggggggg", "rrrrrrrr", "gggggggg", "gggggggg"});
    const TerrainPlan q = decode(draw(gap));
    CHECK(height(q, 3, 1) - height(q, 3, 3) > 4.0f);
}

// A stone or two at the foot of a cliff are none.
void a_stone_at_a_foot_is_no_edge() {
    std::vector<std::string> map = rows_of(2, "......####");
    append(&map, rows_of(2, "...#######"));
    append(&map, {"...RR#####", "..........", ".........."});
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 3, 3) > height(p, 3, 5) + 1.0f);
    // Beside open air they are.
    std::vector<std::string> field = rows_of(3, "A######");
    append(&field, {"ARR....", "A......", "A......"});
    CHECK(height(decode(draw(field)), 1, 1) < 3.0f);
}

void stones_beside_open_air_are_the_edge_of_the_field_before_them() {
    const TerrainPlan p = decode(draw({"A######", "A######", "ARRRR##", "A......", "A......"}));
    CHECK(height(p, 2, 1) < height(p, 2, 3));
}

// The nearest ground to the trees at the foot of a cliff is that at the top of it, but they do
// not stand up there.
void trees_before_a_cliff_stand_at_its_foot() {
    std::vector<std::string> map = {"........"};
    append(&map, rows_of(3, "...#####"));
    append(&map, rows_of(2, "...ttttt"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 1, 1) - level(p, 6, 5) == 3 && height(p, 6, 2) < level(p, 1, 1) - 2.0f);
}

// The same painted face continues into a wood. The ground beneath
// the crowns is hidden, but there is no vertical break at the first tree.
void a_brow_continues_behind_trees() {
    std::vector<std::string> map = rows_of(5, "........................");
    append(&map, rows_of(3, "####################...."));
    append(&map, rows_of(8, "...........ttttttttttttt"));
    const TerrainPlan p = decode(draw(map));
    CHECK(p.at(16, 5).brow && std::abs(height(p, 16, 5) - height(p, 14, 5)) < 1.0f);
    CHECK(!p.at(19, 5).brow);
}

// A single row at the end of the face touches trees on the
// plateau. It cannot rise above the path running along the brink.
void a_brow_ends_level_with_the_path() {
    std::vector<std::string> map = rows_of(4, ".......");
    append(&map, {"######t", "#####tt", "#####tt"});
    append(&map, rows_of(5, "...tttt"));
    const TerrainPlan p = decode(draw(map));
    CHECK(std::abs(p.at(5, 4).terrace - height(p, 5, 3)) < 0.1f);
}

// No water lands on the path before a fall: it comes down behind that, and its wall stands
// upright to the last row.
void a_fall_comes_down_behind_the_path() {
    std::vector<std::string> map = {"ggFFFFgg"};
    append(&map, rows_of(3, "##FFFF##"));
    append(&map, rows_of(3, "........"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 3, 3) == static_cast<float>(level(p, 3, 0)) && height(p, 0, 3) < height(p, 3, 3));
}

// ---- which ground it comes down from ------------------------------------------------------

// The end of a ledge says nothing of the mountain that goes up past it.
void a_mountain_does_not_end_on_a_ledge() {
    std::vector<std::string> map = {"########", "#ggg####", "#ggg####"};
    append(&map, rows_of(3, "########"));
    append(&map, rows_of(2, "........"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 0, 3) < height(p, 1, 2) - 0.5f && height(p, 7, 0) - height(p, 1, 2) == 5.0f);
    // Each mountain for itself.
    std::vector<std::string> two = {"#ggg####", "#gggg###", "##ggg###"};
    append(&two, rows_of(3, "########"));
    append(&two, {"gg######"});
    const TerrainPlan q = decode(draw(two));
    CHECK(height(q, 0, 3) <= height(q, 2, 2));
}

// Rock at the end of a ledge is the ledge's as far as it is one step, though what is painted
// round it is lower.
void rock_beside_a_ledge_goes_up_from_it() {
    std::vector<std::string> map = rows_of(2, "####");
    append(&map, rows_of(2, "gg##"));
    append(&map, rows_of(7, "####"));
    append(&map, {"..##"});
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 0, 2) - level(p, 0, 11) == 7 && height(p, 0, 0) > height(p, 0, 2) + 1.5f);
}

// Of two tops no map shows, the lower goes on from the higher where both are one mountain's,
// up to its cap.
void tops_that_meet_are_one() {
    std::vector<std::string> map = rows_of(3, "######");
    append(&map, rows_of(2, "ggggg#"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 0, 0) == height(p, 5, 0));
    // A tile over that rather than a step across the top.
    std::vector<std::string> tall = {"###ggg"};
    append(&tall, rows_of(12, "######"));
    append(&tall, {"...###", "......"});
    const TerrainPlan q = decode(draw(tall));
    CHECK(level(q, 5, 0) - level(q, 0, 13) == 13 && height(q, 0, 3) == height(q, 5, 3));
}

// Up a slanting foot the mountain over it is no stairs.
void a_mountain_over_a_slanting_foot_goes_up_as_one() {
    const TerrainPlan p = log2v::decode_terrain_plan(draw({
        "......######",
        "......######",
        "........####",
        ".........###",
        "..........##",
        ".........###",
        "####.#######",
        "####.#######",
        "####.#######",
        "####..######",
        "####........",
        "###.........",
        "............",
        "............",
    }));
    CHECK(height(p, 9, 6) - height(p, 10, 9) > 3.0f && height(p, 9, 5) - height(p, 8, 5) > 3.5f);
}

// A column with one field at both its ends runs along a wall seen from the side, where that
// goes down from the field in its rows.
void a_wall_seen_from_its_side_is_no_ridge() {
    const TerrainPlan p = decode(draw({"gggg##", "gg####", "gg####", "gg###b", "gggggb"}));
    CHECK(height(p, 3, 3) < height(p, 3, 4) + 0.1f);
}

// Rock goes on over its row where a higher ground's columns come down in the middle of it.
void a_higher_top_ends_the_row_of_a_lower_one() {
    const TerrainPlan p = decode(draw({"g#######.", "g#######.", "#########", "#########", "#########", "ggggg####", "ggggg####"}));
    CHECK(height(p, 4, 1) > 13.0f && height(p, 4, 1) > height(p, 7, 1) + 5.0f);
}

// Ground behind a cliff shows down to its brink: rock whose column begins there is no higher,
// whatever the plateau beside it says.
void no_rock_stands_over_the_ground_behind_it() {
    const TerrainPlan p = decode(draw({"..ggg", ".###g", ".###g", ".###g", ".rggg", ".bggg"}));
    for (int y = 1; y < 4; ++y) CHECK(height(p, 1, y) < height(p, 1, 0) + 1.0f);
}

// A cell of rock belongs to the ground that most is said for round it.
void rock_belongs_to_the_ground_most_speaks_for() {
    std::vector<std::string> map = rows_of(2, "#####");
    append(&map, {"##..."});
    append(&map, rows_of(3, "#####"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 0, 5) < 1.0f && height(p, 1, 4) < 4.5f);
}

// The front of a cliff falls to his floor and speaks for itself, but not where it goes on past
// him: there it is a side.
void a_front_ends_at_his_floor() {
    std::vector<std::string> map = {"..bb"};
    append(&map, rows_of(2, "..##"));
    append(&map, rows_of(3, "####"));
    append(&map, rows_of(2, ".###"));
    append(&map, {".L##", ".###", ".###", "##gg"});
    const TerrainPlan p = log2v::decode_terrain_plan(draw(map));
    CHECK(height(p, 3, 10) > height(p, 3, 11) + 1.5f);
}

void a_blast_map_that_says_nothing_makes_no_wall() {
    PlanMap m = draw(rows_of(4, ".....###"));
    fill(m, &m.blast, 0, 0, 7, 3, PlanMap::kUnsaid);
    CHECK(height(decode(m), 7, 1) < 0.1f);
}

// More rows than any cliff that tall is painted over: rock on flat ground.
void rock_far_longer_than_a_cliff_is_no_front() {
    std::vector<std::string> map = {"gggg"};
    append(&map, rows_of(22, "####"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 1, 10) > height(p, 1, 0) && height(p, 1, 10) - height(p, 1, 0) < 4.0f);
}

// An outcrop's top is as high as what stands beside it.
void the_tops_of_an_outcrop_are_one_height() {
    std::vector<std::string> map = {"..bbb", "##bbb"};
    append(&map, rows_of(3, "#####"));
    append(&map, {"...##"});
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 2, 2) == height(p, 4, 2) && height(p, 2, 2) > height(p, 3, 0) + 1.0f);
}

// ---- where the wall stands -----------------------------------------------------------------

// He looks up at a ledge from the floor before it: the wall behind that stands at its foot, as
// if he walked there. Not for a column or two of it.
void a_wall_he_looks_up_at_stands_at_its_foot() {
    const TerrainPlan p = decode(draw({"......##", "########", "########", "gggggggg", "gggggggg", "########", "........"}));
    CHECK(height(p, 2, 2) > 1.0f);
    const TerrainPlan few = decode(draw({"gggggg", "gggggg", "##gggg", "..##gg", "####gg", "####gg", "gggggg"}));
    CHECK(height(few, 0, 4) < 0.1f);
}

// A nearer plateau hides the foot of a cliff far taller than it: its middle stands as the ends
// do that show theirs.
void a_long_cliff_stands_as_the_parts_beside_it() {
    std::vector<std::string> map = {"gggggg"};
    append(&map, rows_of(22, "######"));
    append(&map, {"####rr", "rrrrgg", "gggggg"});
    append(&map, rows_of(4, "######"));
    append(&map, {"......"});
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 5, 8) == static_cast<float>(level(p, 5, 0)));
}

// So does a short one, if the ground under both lies as low: else it would leave a ditch behind
// that plateau.
void a_wall_behind_a_plateau_stands_as_the_wall_beside_it() {
    const TerrainPlan p = decode(draw({"gggg", "####", "####", "####", "#rrr", "brgg", "bggg"}));
    for (int y = 1; y < 4; ++y) CHECK(height(p, 2, y) > height(p, 2, 0) - 0.5f);
    const TerrainPlan q = decode(draw({"###gg", "#####", "#####", "rr###", "ggrrg", "ggggg", "ggggg"}));
    CHECK(height(q, 1, 1) < height(q, 3, 0) - 2.0f);
}

// The game draws no hole of a few cells in rock. What he looks down into from the brink is wider.
void a_notch_in_rock_is_filled() {
    const TerrainPlan p = decode(draw({"#gg", "##g", "##g", "##g", "rrg", "rgg", "rgg"}));
    for (int y = 1; y < 4; ++y) CHECK(height(p, 1, y) > height(p, 2, y) - 0.5f);
    const TerrainPlan q = decode(draw({".....", "####.", "####.", "####.", "####.", "####.", ",,,,."}));
    CHECK(height(q, 2, 3) < height(q, 4, 3) - 3.0f);
}

// A column that begins on the shore of a pool cuts no slot through the bank it runs along. The
// bed of a fall is one.
void a_slot_in_a_bank_is_filled() {
    std::vector<std::string> bank = {"grr~~~rrgg", "ggg#rrgggg"};
    append(&bank, rows_of(4, "ggg#gggggg"));
    append(&bank, rows_of(4, "##########"));
    append(&bank, rows_of(2, ".........."));
    std::vector<std::string> bed = bank;
    for (int y = 1; y < 10; ++y) bed[static_cast<std::size_t>(y)][3] = 'F';
    const TerrainPlan p = decode(draw(bank)), q = decode(draw(bed));
    for (int y = 1; y < 8; ++y) {
        CHECK(std::abs(p.at(3, y).terrace - height(p, 2, 4)) < 0.1f);
        CHECK(q.at(3, y).terrace < height(q, 2, 4) - 1.0f);
    }
}

// Two paths separated by one tall, continuous wall. The upper half
// descends towards the lower path before the upright face begins.
void a_tall_face_descends_from_the_brink() {
    std::vector<std::string> map = rows_of(5, "................");
    append(&map, rows_of(14, "################"));
    append(&map, rows_of(5, "................"));
    const TerrainPlan p = decode(draw(map));
    const float top = height(p, 8, 4), foot = height(p, 8, 19);
    const float drop = top - p.at(8, 18).terrace;
    CHECK(top - foot > 12.0f && drop > 0.35f * (top - foot) && drop < 0.65f * (top - foot));
}

// Beside a path that climbs its whole length a mountainside goes up evenly. A column or two of
// one that ledges break elsewhere does not.
void a_mountainside_goes_up_evenly() {
    std::vector<std::string> map = rows_of(6, "............");
    append(&map, rows_of(44, "#########..."));
    append(&map, rows_of(6, "............"));
    const TerrainPlan p = decode(draw(map));
    const float half = 0.5f * (height(p, 2, 0) + height(p, 2, 55));
    CHECK(level(p, 2, 0) - level(p, 2, 55) == 43 && std::abs(height(p, 2, 28) - half) < 3.0f);

    std::vector<std::string> broken = rows_of(3, "............");
    append(&broken, rows_of(12, "############"));
    append(&broken, rows_of(2, "gggggggggg##"));
    append(&broken, rows_of(12, "############"));
    append(&broken, rows_of(2, "gggggggggg##"));
    append(&broken, rows_of(16, "############"));
    append(&broken, rows_of(3, "............"));
    const TerrainPlan q = decode(draw(broken));
    CHECK(height(q, 11, 20) > height(q, 5, 20) + 6.0f);
}

// Its columns are shorter where the ground below comes further up the map, and go down with
// the long ones beside them all the same: but as a wall where he walks at their foot.
void a_mountainside_is_one_slope_to_its_end() {
    const auto slope = [](char foot) {
        std::vector<std::string> map = rows_of(3, std::string(30, '.'));
        for (int y = 0; y < 50; ++y) {
            const auto rock = static_cast<std::size_t>(y < 15 ? 30 : 12 + (50 - y) / 2);
            append(&map, {std::string(rock, '#') + std::string(30 - rock, foot)});
        }
        append(&map, rows_of(3, std::string(30, foot)));
        return decode(draw(map));
    };
    const TerrainPlan p = slope('g');
    CHECK(std::abs(height(p, 24, 13) - height(p, 4, 13)) < 3.0f && height(p, 28, 18) < 1.5f);
    const TerrainPlan q = slope('.');
    CHECK(height(q, 21, 28) > height(q, 29, 28) + 4.0f);
}

// Water comes down in one sheet, though the path before it turns a corner and shows more of the
// rock on one side: all that is as deep, and the path ends upright to that side as well. A hill
// beside the fall leans as any does.
void a_fall_is_one_sheet_round_a_corner() {
    const auto fall = [](const std::string& hill, const std::string& rock, const std::string& foot) {
        std::vector<std::string> map = rows_of(2, "~~~~~~~~~~~~" + hill);
        append(&map, rows_of(5, "FFFFFFFFFFFF" + rock));
        append(&map, {",,,,,,,,FFFF" + rock, "........FFFF" + foot, "........,,,," + foot});
        append(&map, rows_of(2, "............" + foot));
        return decode(draw(map));
    };
    const TerrainPlan p = fall("", "", "");
    CHECK(height(p, 2, 4) == height(p, 10, 4));
    constexpr int kWest = 4, kEast = 8;
    CHECK((p.at(8, 7).sheer & kWest) != 0 && (p.at(8, 5).sheer & kWest) == 0);
    CHECK((fall("gg", "##", "..").at(11, 8).sheer & kEast) == 0);
}

// The side of a plateau is a strip of rock between it and his floor. Its columns begin on that
// further north, and a nearer edge hides where they end: it is no ditch for that.
void a_strip_stands_between_its_two_grounds() {
    std::vector<std::string> map = {"gggb.......", "ggggb......", "gggg#......", "gggg##....."};
    append(&map, rows_of(10, "gggg###...."));
    append(&map, {"ggggrrrr..."});
    append(&map, rows_of(3, "gggggggg..."));
    const TerrainPlan p = decode(draw(map));
    for (int y = 5; y < 14; ++y) {
        for (int x = 5; x < 7; ++x) CHECK(height(p, x, y) > height(p, 8, y) + 1.0f);
    }
    std::vector<std::string> both = {"....#"};
    append(&both, rows_of(2, "g###g"));
    append(&both, rows_of(4, "###gg"));
    append(&both, {"#####"});
    const TerrainPlan q = decode(draw(both));
    CHECK(height(q, 3, 2) > height(q, 4, 2) - 1.0f);
}

// Both sides of a wide one that goes up into a mountain are faces of that: its shade says
// nothing about the grounds beside it.
void a_spur_of_a_mountain_is_no_side() {
    std::vector<std::string> map = rows_of(3, "##############");
    append(&map, rows_of(8, "......DDDDDggg"));
    append(&map, rows_of(2, "......oooooooo"));
    append(&map, rows_of(2, ".............."));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 12, 5) == level(p, 1, 5));
}

// The top of a mountain that the map does not show stands a little over each ledge below it,
// and as high in between: one top, not a step at each of them.
void a_top_out_of_sight_is_level_over_two_ledges() {
    std::vector<std::string> map = rows_of(3, "##################");
    append(&map, {"gggggg############", "gggggg......gggggg", "######......gggggg"});
    append(&map, rows_of(5, "######......######"));
    append(&map, rows_of(2, "............######"));
    append(&map, rows_of(2, ".................."));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 1, 0) == 10 && level(p, 9, 0) == 10 && level(p, 16, 0) == 10 && level(p, 9, 14) == 0);
}

// A blast enters the rock along many rows of his floor: a wall rises there, whatever lies past
// it. A few rows say nothing, nor do those where stones line the floor as they do a brink.
void a_long_wall_rises_from_his_floor() {
    const auto told = [](const std::vector<std::string>& rows) {
        PlanMap m = draw(rows);
        fill(m, &m.blast, 0, 0, m.w - 1, m.h - 1, std::uint8_t{1});
        return log2v::decode_terrain_plan(m);
    };
    std::vector<std::string> wall = rows_of(8, "#..");
    append(&wall, rows_of(8, "##."));
    const TerrainPlan p = told(wall);
    CHECK(height(p, 0, 4) > height(p, 1, 4) + 1.0f && height(p, 1, 12) > height(p, 2, 12) + 1.0f);
    CHECK(height(told({"...", "g#.", "g#.", "##.", "#.."}), 1, 3) < 0.5f);
    std::vector<std::string> lined = rows_of(2, "....");
    append(&lined, rows_of(3, ",###"));
    append(&lined, rows_of(16, ".,##"));
    const TerrainPlan q = told(lined);
    CHECK(height(q, 2, 10) < height(q, 0, 10) - 4.0f);
    // It stands over the floor its own column begins on as well.
    std::vector<std::string> slant = rows_of(2, "ggg.....");
    append(&slant, rows_of(6, "###....."));
    append(&slant, rows_of(12, "####...."));
    append(&slant, {"####rrrr"});
    append(&slant, rows_of(8, "########"));
    append(&slant, rows_of(2, "........"));
    CHECK(height(told(slant), 3, 12) > height(told(slant), 4, 12) + 1.0f);
}

// Rock beside his floor that runs off the map has no foot in it: that floor is the ground it
// stands on, along the front above it too. Where it has one it goes down to that.
void a_wall_that_runs_off_the_map_rises_from_his_floor() {
    const auto told = [](const std::vector<std::string>& rows) {
        PlanMap m = draw(rows);
        fill(m, &m.blast, 0, 0, m.w - 1, m.h - 1, std::uint8_t{1});
        return log2v::decode_terrain_plan(m);
    };
    CHECK(height(told({"###.", "###.", "###.", "###.", "##..", "##..", "###.", "###."}), 1, 7) > 1.5f);
    CHECK(height(told({"######.", "###....", "##.....", "##.....", "##R....", "##R...."}), 0, 5) > 1.5f);
    const TerrainPlan shown = told({"...", "##.", "##.", "##.", "..#"});
    CHECK(height(shown, 0, 1) < height(shown, 2, 1) + 0.5f);
}

// A plateau stands before the foot of a cliff: the ground there is that which shows beside the
// cliff, or lies lower if stones line that.
void what_a_plateau_hides_goes_on_from_beside_it() {
    std::vector<std::string> map = rows_of(2, "............");
    append(&map, rows_of(3, "....######.."));
    append(&map, {"rrrrrrr##..."});
    append(&map, rows_of(2, "ggggggg....."));
    append(&map, rows_of(4, "#######....."));
    append(&map, rows_of(2, "............"));
    const TerrainPlan p = decode(draw(map));
    for (int x = 4; x < 7; ++x) CHECK(height(p, x, 3) > height(p, 0, 3) - 0.5f);
    const TerrainPlan q = decode(draw({"##gg.", "###r.", "###r.", "###R.", "rrrr.", "ggggg", "ggggg"}));
    CHECK(height(q, 4, 1) - height(q, 1, 1) > 2.0f);
}

// Rock two rows deep between two grounds is no cliff.
void a_sliver_of_rock_is_no_wall() {
    CHECK(height(decode(draw({"#####", "#####", "#....", "#####", "#####"})), 0, 4) < 1.0f);
}

// A cell that the wall leans away from on every side goes down with it.
void a_brink_is_no_spike() {
    const TerrainPlan p = decode(draw({"...bb", "...b#", "...##", "...##"}));
    CHECK(height(p, 4, 1) < 1.0f && height(p, 3, 2) < 1.0f);
}

// Rock level with the ground, beside the wall that comes down to it, is that wall's foot.
void the_foot_of_a_wall_is_no_ridge() {
    std::vector<std::string> map = {"...ggg", "###ggg"};
    append(&map, rows_of(4, "####gg"));
    append(&map, {"gggggg"});
    const TerrainPlan p = decode(draw(map));
    for (int y = 2; y < 6; ++y) CHECK(height(p, 3, y) < 0.1f);
}

// Rock over the mouth of a cave is taller than that, though he sees no top of it.
void rock_goes_up_over_a_cave() {
    PlanMap m = draw({"......", "######"});
    fill(m, &m.mouth, 1, 1, 3, 1, std::uint8_t{3});
    const TerrainPlan p = decode(m);
    CHECK(height(p, 2, 1) - height(p, 2, 0) > 2.0f);
}

// ---- what is painted there -----------------------------------------------------------------

// Past an upright wall the ground of the plateau goes on to it, and the brink that was painted
// in the middle of that goes. Where the ground ends beside the stones they line it still.
void the_painted_brink_goes_where_ground_goes_on() {
    std::vector<std::string> map = rows_of(2, "~~~~~~~~");
    append(&map, rows_of(3, "gggggg~~"));
    append(&map, {"rrrrrr~~"});
    append(&map, rows_of(5, "######~~"));
    append(&map, rows_of(2, "~~~~~~~~"));
    const TerrainPlan p = decode(draw(map));
    CHECK(p.at(3, 7).kind == Kind::Land && p.at(3, 7).borrowed);
    CHECK(p.at(3, 5).borrowed && p.at(3, 5).lend_x == 0 && p.at(3, 5).lend_y == 0 && !p.at(5, 5).borrowed);
}

// The top of a small cliff is ground as well, if it goes on from a plateau.
void a_narrow_top_goes_on_from_its_plateau() {
    std::vector<std::string> map = rows_of(2, "gggg");
    append(&map, rows_of(3, "####"));
    append(&map, rows_of(2, "...."));
    const TerrainPlan p = decode(draw(map));
    CHECK(p.at(1, 2).kind == Kind::Land && height(p, 1, 2) == height(p, 1, 0));
}

}  // namespace

void test_rock() {
    a_line_of_stones_under_a_cliff_hides_its_foot();
    a_stone_at_a_foot_is_no_edge();
    stones_beside_open_air_are_the_edge_of_the_field_before_them();
    trees_before_a_cliff_stand_at_its_foot();
    a_brow_continues_behind_trees();
    a_brow_ends_level_with_the_path();
    a_fall_comes_down_behind_the_path();
    a_mountain_does_not_end_on_a_ledge();
    rock_beside_a_ledge_goes_up_from_it();
    tops_that_meet_are_one();
    a_mountain_over_a_slanting_foot_goes_up_as_one();
    a_wall_seen_from_its_side_is_no_ridge();
    a_higher_top_ends_the_row_of_a_lower_one();
    no_rock_stands_over_the_ground_behind_it();
    rock_belongs_to_the_ground_most_speaks_for();
    a_front_ends_at_his_floor();
    a_blast_map_that_says_nothing_makes_no_wall();
    rock_far_longer_than_a_cliff_is_no_front();
    the_tops_of_an_outcrop_are_one_height();
    a_wall_he_looks_up_at_stands_at_its_foot();
    a_long_cliff_stands_as_the_parts_beside_it();
    a_wall_behind_a_plateau_stands_as_the_wall_beside_it();
    a_notch_in_rock_is_filled();
    a_slot_in_a_bank_is_filled();
    a_tall_face_descends_from_the_brink();
    a_mountainside_goes_up_evenly();
    a_mountainside_is_one_slope_to_its_end();
    a_fall_is_one_sheet_round_a_corner();
    a_strip_stands_between_its_two_grounds();
    a_spur_of_a_mountain_is_no_side();
    a_top_out_of_sight_is_level_over_two_ledges();
    a_long_wall_rises_from_his_floor();
    a_wall_that_runs_off_the_map_rises_from_his_floor();
    what_a_plateau_hides_goes_on_from_beside_it();
    a_sliver_of_rock_is_no_wall();
    a_brink_is_no_spike();
    the_foot_of_a_wall_is_no_ridge();
    rock_goes_up_over_a_cave();
    the_painted_brink_goes_where_ground_goes_on();
    a_narrow_top_goes_on_from_its_plateau();
}
