// The terrain decoder on maps small enough to draw. Each test is one thing the
// field maps do (docs/game-format.md).
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <random>
#include <string>
#include <vector>

#include "PlanDrawing.h"
#include "voxel/PlanHoles.h"
#include "gba/SeamFit.h"
#include "voxel/PlanLand.h"
#include "voxel/PlanRim.h"
#include "voxel/PlanWalls.h"
#include "voxel/TerrainPlan.h"

namespace {

using namespace drawn;

void cached_sheets_follow_the_input_map() {
    namespace fs = std::filesystem;
    const auto dir = fs::temp_directory_path() / ("log2v-sheet-" + std::to_string(std::random_device{}()));
    const bool created = fs::create_directory(dir);
    CHECK(created);
    if (!created) return;
    const auto count = [&] { return std::distance(fs::directory_iterator(dir), fs::directory_iterator{}); };
    auto rows = rows_of(5, "gggggggggg");
    append(&rows, rows_of(6, "##########"));
    append(&rows, rows_of(5, ".........."));
    PlanMap map = draw(rows);
    const auto check_result = [&] {
        const auto expected = decode_terrain_plan(map);
        const auto actual = solve_sheet(map, log2v::BuildCache(dir));
        CHECK(expected.w == actual.w && expected.h == actual.h && expected.zero == actual.zero);
        CHECK(expected.cells == actual.cells);
    };
    check_result();
    check_result();
    CHECK(count() == 1);
    if (count() == 1) {
        const auto path = fs::directory_iterator(dir)->path();
        const auto size = fs::file_size(path);
        fs::resize_file(path, size / 2);
        check_result();
        CHECK(fs::file_size(path) == size);
        std::fstream file(path, std::ios::in | std::ios::out | std::ios::binary);
        const char byte = static_cast<char>(file.get() ^ 1);
        file.seekp(0);
        file.put(byte);
        file.close();
        check_result();
        CHECK(std::ifstream(path, std::ios::binary).get() != static_cast<unsigned char>(byte));
    }
    map.cells[0] = PlanMap::Cell::Water;
    check_result();
    CHECK(count() == 2);
    map.known.assign(map.cells.size(), 0.0f);
    check_result();
    CHECK(count() == 3);
    PlanMap loaded;
    const log2v::BuildCache cache(dir);
    write_plan_map(log2v::BuildCache(dir), 42, map);
    CHECK(read_plan_map(cache, 42, map.w, map.h, &loaded));
    CHECK(loaded == map);
    CHECK(!read_plan_map(cache, 42, map.w + 1, map.h, &loaded));
    CHECK(!read_plan_map(cache, 43, map.w, map.h, &loaded));
    map.below.resize(map.cells.size());
    map.below[1].deck = PlanMap::Deck::Rail;
    {
        const log2v::BuildCache shared(dir);
        write_plan_map(shared, 43, map);
        CHECK(read_plan_map(shared, 43, map.w, map.h, &loaded));
        CHECK(loaded == map);
    }
    CHECK(read_plan_map(cache, 43, map.w, map.h, &loaded));
    CHECK(loaded == map);
    for (const auto& file : fs::directory_iterator(dir)) fs::remove(file.path());
    fs::remove(dir);
}

void a_full_cache_lets_go_of_what_was_not_read_for_longest() {
    namespace fs = std::filesystem;
    const auto dir = fs::temp_directory_path() / ("log2v-room-" + std::to_string(std::random_device{}()));
    std::vector<std::byte> bytes;
    {
        const log2v::BuildCache cache(dir);
        for (std::uint64_t key = 1; key <= 4; ++key) cache.write(key, std::vector<std::byte>(1000));
    }
    const auto now = fs::file_time_type::clock::now();
    for (int key = 1; key <= 4; ++key) fs::last_write_time(dir / std::to_string(key), now - std::chrono::hours(10 - key));
    {
        std::ofstream other(dir / "keep.txt", std::ios::binary);
        other << std::string(2000, 'x');
    }
    fs::last_write_time(dir / "keep.txt", now - std::chrono::hours(24));
    CHECK(log2v::BuildCache(dir).read(1, 1000, &bytes));  // the oldest, but asked for again
    { const log2v::BuildCache full(dir, 3500); }
    CHECK(fs::exists(dir / "1") && !fs::exists(dir / "2") && !fs::exists(dir / "3") && fs::exists(dir / "4"));
    CHECK(fs::exists(dir / "keep.txt"));
    { const log2v::BuildCache enough(dir, 3500); }
    CHECK(fs::exists(dir / "1") && fs::exists(dir / "4"));
    for (const auto& file : fs::directory_iterator(dir)) fs::remove(file.path());
    fs::remove(dir);
}

// ---- cliffs ------------------------------------------------------------------

void a_cliff_stands_upright_where_it_stops_him() {
    std::vector<std::string> map = rows_of(4, "gggggggggg");
    append(&map, rows_of(6, "##########"));
    append(&map, rows_of(4, ".........."));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 5, 12) == 0 && level(p, 5, 1) == 6);
    // At its foot, in one or two cells; the ground it carries goes on to there.
    CHECK(comes_down(p, 5, 3, 10));
    CHECK(height(p, 5, 9) > 1.0f && height(p, 5, 7) == 6.0f);
    CHECK(p.at(5, 5).kind == Kind::Land && p.at(5, 5).borrowed && p.at(5, 5).painted);
}

void he_walks_to_the_brink_of_a_cliff_he_never_sees_from_below() {
    std::vector<std::string> map = rows_of(6, "............");
    append(&map, rows_of(8, "############"));
    append(&map, rows_of(8, "gggggggggggg"));
    const TerrainPlan p = decode(draw(map));
    const int top = level(p, 5, 1), foot = level(p, 5, 18);
    CHECK(top - foot == 8);
    CHECK(height(p, 5, 6) < static_cast<float>(top) && height(p, 5, 9) == static_cast<float>(foot));  // the wall, the valley
    CHECK(p.at(5, 11).borrowed && p.at(5, 11).lend_y > 0);  // whose ground goes on to it
}

TerrainPlan brow(int rows, int columns) {
    std::vector<std::string> map = rows_of(4, std::string(static_cast<std::size_t>(columns), '.'));
    append(&map, rows_of(rows, std::string(static_cast<std::size_t>(columns), '#')));
    return decode(draw(map));
}

void rock_that_runs_off_the_map_goes_down_with_its_rows() {
    CHECK(comes_down(brow(5, 10), 5, 3, 8));
    CHECK(level(brow(5, 10), 5, 1) >= 5 && level(brow(5, 10), 5, 1) <= 8);
    CHECK(level(brow(24, 40), 20, 1) >= 22 && level(brow(24, 40), 20, 1) <= 25);
    // Longer than wide it is a cliff seen from its end, and out of reach at most.
    CHECK(level(brow(30, 10), 5, 1) <= 12);
}

void columns_off_the_map_agree_how_low_they_end() {
    // The rock in the west comes down from the high plateau, all the rest from
    // the terrace below it.
    std::vector<std::string> map = rows_of(3, std::string(40, 'g'));
    append(&map, rows_of(10, std::string(40, '#')));
    append(&map, rows_of(4, "###" + std::string(37, '.')));
    append(&map, rows_of(14, std::string(40, '#')));
    const TerrainPlan p = decode(draw(map));
    const int last = static_cast<int>(map.size()) - 1;
    CHECK(std::abs(height(p, 0, last) - height(p, 20, last)) < 1.5f);
}

void a_wall_cut_off_by_the_map_rises_out_of_reach() {
    std::vector<std::string> map = rows_of(9, "##########");
    append(&map, rows_of(4, ".........."));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 5, 10) == 0);
    CHECK(level(p, 5, 0) >= 8 && level(p, 5, 0) <= 12);
    CHECK(comes_down(p, 5, 0, 8) && height(p, 5, 5) == height(p, 5, 0));
}

void tops_no_map_shows_are_level_with_each_other() {
    // A slanting foot: the mountain over it is no stairs.
    std::vector<std::string> map;
    for (int y = 0; y < 16; ++y) {
        const int rock = y < 8 ? 24 : 24 - 3 * (y - 7);
        map.push_back(std::string(static_cast<std::size_t>(std::max(0, rock)), '#') + std::string(static_cast<std::size_t>(24 - std::max(0, rock)), '.'));
    }
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 2, 0) == height(p, 20, 0) && height(p, 2, 8) == height(p, 2, 0));
}

void a_boulder_at_the_maps_edge_is_no_cliff() {
    std::vector<std::string> map = rows_of(3, "....###...");
    append(&map, rows_of(5, ".........."));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 5, 0) - height(p, 5, 6) > 1.5f && height(p, 5, 0) - height(p, 5, 6) < 5.5f);
}

void flat_rock_stands_out_of_the_ground() {
    const std::vector<std::string> map = {
        "....................", "....................", "....................", "........####........",
        "........####........", "........####........", "........####........", "....................",
        "....................", "....................",
    };
    PlanMap m = draw(map);
    add_blast_map(&m);
    const TerrainPlan p = decode(m);
    CHECK(level(p, 9, 1) == level(p, 9, 8) && level(p, 0, 0) == level(p, 19, 9));
    CHECK(height(p, 9, 4) > height(p, 9, 8) + 1.0f && height(p, 9, 4) <= height(p, 9, 8) + 3.5f);
}

// Rock is painted below a path he is seen on; the cliffs on either side of it are higher.
void rock_below_a_floor_does_not_hide_him() {
    std::vector<std::string> map = rows_of(4, "gggggggggggggggggggg");
    append(&map, rows_of(8, "####################"));
    append(&map, rows_of(3, "######........######"));
    append(&map, rows_of(7, "####################"));
    append(&map, rows_of(4, "~~~~~~~~~~~~~~~~~~~~"));
    const TerrainPlan p = decode(draw(map));
    for (int x = 7; x < 13; ++x) {
        for (int y = 15; y < 22; ++y) CHECK(height(p, x, y) <= static_cast<float>(level(p, x, 13)) + 0.6f);
    }
}

void a_path_behind_a_fall_lies_before_an_upright_wall() {
    std::vector<std::string> map = rows_of(3, "~~~~~~~~~~");
    append(&map, rows_of(9, "FFFFFFFFFF"));
    append(&map, rows_of(3, "ffffffffff"));
    append(&map, rows_of(4, "FFFFFFFFFF"));
    append(&map, rows_of(4, "~~~~~~~~~~"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 5, 9) - height(p, 5, 12) >= 3.0f && comes_down(p, 5, 3, 11));
}

// ---- tops --------------------------------------------------------------------

void a_plateau_stands_where_it_stops_the_walker() {
    std::vector<std::string> map = rows_of(4, "..........");
    append(&map, rows_of(3, "bbbbbbbbbb"));
    append(&map, rows_of(4, "gggggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 5, 1) == 0 && level(p, 5, 6) == 0);  // his ground, under its top too
    CHECK(level(p, 5, 7) == 3);
}

std::vector<std::string> mesa() {
    std::vector<std::string> map = rows_of(3, "....................");
    append(&map, rows_of(5, "....bbbbbbbbbbbb...."));
    append(&map, rows_of(7, "....############...."));
    append(&map, rows_of(3, "...................."));
    return map;
}

void a_mesas_top_stands_on_its_own_cells() {
    // Its top is drawn over the ground behind, its blocked cells as its face.
    const TerrainPlan p = decode(draw(mesa()));
    CHECK(p.at(9, 8).crest && p.at(9, 10).crest && !p.at(9, 13).crest);
    CHECK(level(p, 9, 8) == level(p, 9, 10) && height(p, 9, 8) - height(p, 9, 16) == 7.0f);
    // What is left of the rows is the face, down to the ground.
    CHECK(height(p, 9, 14) < height(p, 9, 10) - 3.0f);
    CHECK(level(p, 9, 4) == level(p, 9, 16));
}

void a_plateaus_last_columns_are_as_high_as_it_is() {
    // In the east only rock is left of it, and that alone would stand 6 high.
    std::vector<std::string> map = rows_of(3, "................");
    append(&map, rows_of(2, "...bbbbbbbbbb..."));
    append(&map, rows_of(2, "...rgggggggg#..."));
    append(&map, rows_of(4, "...##########..."));
    append(&map, rows_of(3, "................"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 12, 5) == level(p, 6, 5));
}

void a_top_does_not_spread_over_rock_that_rises_from_it() {
    // A plateau with a boulder on it, not a plateau with a face.
    std::vector<std::string> map = rows_of(3, "................");
    append(&map, rows_of(2, "bbbbbbbbbbbbbbbb"));
    append(&map, rows_of(2, "gggggggggggggggg"));
    append(&map, rows_of(4, "gggggg####gggggg"));
    append(&map, rows_of(4, "gggggggggggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(!p.at(7, 7).crest);
}

void a_closed_ring_is_a_mesa_and_a_pass_is_not() {
    const std::vector<std::string> ring = {
        "............", "...rrrrrr...", "..rbbbbbbr..", "..rbbbbbbr..", "..rbbbbbbr..", "..########..",
        "..########..", "..########..", "............",
    };
    PlanMap m = draw(ring);
    log2v::close_ringed_tops(&m);
    CHECK(m.cells[m.at(5, 3)] == PlanMap::Cell::Ground && m.behind[m.at(5, 3)] == 0);
    CHECK(m.cells[m.at(0, 0)] == PlanMap::Cell::Open);
    const TerrainPlan p = decode(m);
    CHECK(level(p, 5, 3) - level(p, 5, 8) == 3 && level(p, 5, 3) == level(p, 5, 1));
    // Open to the ground behind it, the walker does pass under that top.
    PlanMap pass = draw(mesa());
    log2v::close_ringed_tops(&pass);
    CHECK(pass.cells[pass.at(9, 5)] == PlanMap::Cell::Open && pass.behind[pass.at(9, 5)] == 1);
    // A quarter of it covered is enough, but not if there is a way out past the end of the map.
    PlanMap wide = draw({"rrrrrrrr", "rbbbbbbr", "r......r", "r......r", "r......r", "########", "########"});
    log2v::close_ringed_tops(&wide);
    CHECK(wide.cells[wide.at(3, 4)] == PlanMap::Cell::Ground);
    PlanMap out = draw({"rrrrrrrr", "rbbbbbbb", "rbbbbbb.", "rbbbbbb.", "########", "########"});
    log2v::close_ringed_tops(&out);
    CHECK(out.cells[out.at(3, 2)] == PlanMap::Cell::Open);
}

// Cracked rock shines like edge stones all over a patch: that is no line of them. One that runs
// along another ground stays, however wide a bend in it is.
void stones_all_over_a_patch_are_no_edge() {
    PlanMap m = draw({
        "ggggggggggggggg", "ggggggggggggggg", "ggrrrrrggggggrg", "ggrrrrrggggggrg", "ggrrrrrggggggrg", "ggrrrrrggggggrg", "ggrrrrrggggggrg", "ggggggggggggggg", "ggggggggggggggg",
    });
    log2v::drop_cracked_ground(&m);
    CHECK(m.rim[m.at(4, 4)] == 0 && m.rim[m.at(2, 2)] == 0 && m.rim[m.at(13, 4)] == 1);
    PlanMap shore = draw({"~~~~~~~~~", "~~~~~~~~~", "rrrrrrrrr", "rrrrrrrrr", "rrrrrrrrr", "ggggggggg", "ggggggggg"});
    log2v::drop_cracked_ground(&shore);
    CHECK(shore.rim[shore.at(4, 2)] == 1 && shore.rim[shore.at(4, 3)] == 0);
}

void a_rim_parts_a_mesa_from_the_plateau_it_stands_on() {
    const std::vector<std::string> map = {
        "gggggggggggggggggg", "gggggggggggggggggg", "gggggrrrrrrrrggggg", "ggggrggggggggrgggg",
        "ggggrggggggggrgggg", "gggg##########gggg", "gggg##########gggg", "gggg##########gggg",
        "gggg##########gggg", "gggggggggggggggggg", "gggggggggggggggggg", "..................",
        "..................",
    };
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 9, 4) - level(p, 9, 10) == 4);
    CHECK(level(p, 9, 0) == level(p, 9, 10));
}

void an_outcrop_against_a_wall_keeps_its_own_height() {
    // The wall in the east is cut off by the map; the boulders piled against it
    // show their whole height, three rows of it.
    const std::vector<std::string> map = {
        "..............######", "..............######", "........bbbbbb######", "........bbbbbb######",
        "........############", "........############", "........############", "..............######",
        "..............######", "..............######", "....................", "....................",
    };
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 9, 4) - level(p, 9, 8) == 3);
    CHECK(height(p, 17, 0) - height(p, 9, 8) >= 7.0f);
}

// Where a cliff falls away from a field, boulders on its brink are drawn over the
// field: a row of it, or more in a column or two. They are no towers.
void boulders_on_a_brink_are_no_outcrop() {
    std::vector<std::string> map = rows_of(6, "....................");
    append(&map, {"......bb............", "...bbbbb............"});
    append(&map, rows_of(10, "####################"));
    const TerrainPlan p = decode(draw(map));
    const int field = level(p, 9, 2);
    for (int x = 0; x < 20; ++x) {
        for (int y = 8; y < 18; ++y) CHECK(height(p, x, y) <= static_cast<float>(field) + 2.0f);
    }
    CHECK(height(p, 6, 16) < static_cast<float>(field) - 5.0f);
}

// A pine on a ledge has rock all round its foot, and stands on that.
void an_object_on_a_cliff_stands_on_its_rock() {
    std::vector<std::string> map = rows_of(5, "............");
    append(&map, rows_of(3, "############"));
    append(&map, rows_of(2, "#####oo#####"));
    append(&map, rows_of(3, "############"));
    append(&map, rows_of(4, "............"));
    const TerrainPlan p = decode(draw(map));
    CHECK(p.at(5, 8).kind == Kind::Rock && std::abs(height(p, 5, 8) - height(p, 4, 8)) < 1.0f);
    CHECK(level(p, 5, 8) > level(p, 5, 14) && level(p, 5, 8) < level(p, 5, 2));
}

// Rock that runs off the map between two fields is no cliff with its top out of
// sight: it lies between theirs.
void a_strip_cut_off_by_the_map_is_no_spire() {
    std::vector<std::string> map = rows_of(8, "........###.........");
    append(&map, rows_of(4, "........##########.."));
    append(&map, rows_of(4, "...................."));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 9, 0) <= static_cast<float>(std::max(level(p, 7, 0), level(p, 11, 0))) + 3.0f);
}

void a_cliff_cut_off_by_the_map_stands_in_the_sea_beside_it() {
    std::vector<std::string> map = rows_of(4, std::string(36, '~'));
    append(&map, rows_of(8, "~~~~~~" + std::string(24, '.') + "~~~~~~"));
    append(&map, rows_of(6, "~~~~~~" + std::string(24, '#') + "~~~~~~"));
    const TerrainPlan p = decode(with_banks(draw(map)));
    const int sea = level(p, 2, 8);
    CHECK(level(p, 9, 8) - sea >= 6 && level(p, 9, 8) - sea <= 12);
    // Which goes on before it.
    for (int x = 14; x < 22; ++x) CHECK(height(p, x, 17) == static_cast<float>(sea) && p.at(x, 17).kind == Kind::Water && p.at(x, 17).from_x != 0);
}

// A court with a sunken floor: a wall of four rows over it, a stair in that, rails on the other sides.
void a_basin_lies_as_deep_as_its_wall_is_tall() {
    std::vector<std::string> map = rows_of(4, "......................");
    append(&map, rows_of(4, "...o#######...####o..."));
    append(&map, rows_of(8, "...oddddddddddddddo..."));
    append(&map, rows_of(1, "...oooooooooooooooo..."));
    append(&map, rows_of(3, "......................"));
    const TerrainPlan p = decode(draw(map));
    for (const auto& [x, y] : {std::pair{1, 10}, {20, 10}, {10, 18}, {10, 1}, {12, 3}}) CHECK(level(p, x, y) == level(p, 1, 1));
    CHECK(level(p, 1, 1) - level(p, 6, 12) == 4 && level(p, 15, 14) == level(p, 6, 12));
    CHECK(level(p, 12, 5) < level(p, 1, 1) && level(p, 12, 5) > level(p, 6, 12));  // on the stair
}

// A short cliff in the middle of a field with a line of stones that goes on from its brink.
void a_spur_climbs_to_its_stones_and_falls_off_to_the_field() {
    std::vector<std::string> map = rows_of(6, "gggggggggggggggggggggggggggggggg");
    append(&map, {
        "ggggggggggggrrrrrggggggggggggggg", "gggggggggrrrggggrr##gggggggggggg", "gggggggrrgggggggr####ggggggggggg", "ggggggrrgggggggr######gggggggggg",
        "gggggrrgggggggr#######gggggggggg", "ggggggggggggrr########gggggggggg", "ggggggggggggr########ggggggggggg", "ggggggggggggr######ggggggggggggg",
    });
    append(&map, rows_of(12, "gggggggggggggggggggggggggggggggg"));
    append(&map, rows_of(4, "................................"));
    const TerrainPlan p = decode(draw(map));
    const float field = height(p, 2, 24);
    for (const auto& [x, y] : {std::pair{27, 9}, {14, 2}, {24, 4}, {20, 18}, {2, 6}}) CHECK(std::abs(height(p, x, y) - field) < 0.5f);
    CHECK(height(p, 14, 8) > field + 2.5f);  // behind the brink
    CHECK(height(p, 14, 8) > height(p, 11, 11) + 0.5f && height(p, 11, 11) > height(p, 7, 14) && height(p, 7, 14) < field + 2.0f);
    CHECK(height(p, 14, 6) > field + 2.0f && std::abs(height(p, 14, 4) - field) < 0.5f);  // it drops beyond the stones
}

void a_cliff_in_a_pool_stands_at_the_waters_edge() {
    std::vector<std::string> map = rows_of(6, "................");
    append(&map, rows_of(6, "################"));
    append(&map, rows_of(6, "~~~~~~~~~~~~~~~~"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 5, 2) - level(p, 5, 15) == 6);
    CHECK(height(p, 5, 11) > static_cast<float>(level(p, 5, 15)) + 1.0f && height(p, 5, 8) > static_cast<float>(level(p, 5, 2)) - 2.0f);
}

// ---- trees -------------------------------------------------------------------

void crowns_drawn_as_ground_are_a_forest_further_down() {
    const TerrainPlan p = decode(draw({
        "SSSSSSSSSSSS", "SSSSSSSSSSSS", "SSSSSSSSSSSS", "SSSSSrrrSSSS", "SSSrr...rSSS",
        "SSr......rrS", "rr.........r", "............", "............", "............",
    }));
    CHECK(level(p, 5, 7) - level(p, 1, 1) == 12 && level(p, 10, 2) == level(p, 1, 1));
    CHECK(p.at(1, 1).sunken && !p.at(5, 7).sunken && !p.at(5, 3).sunken);
    CHECK(level(p, 5, 3) == level(p, 5, 7) && level(p, 2, 5) == level(p, 5, 7));  // its edge
}

void a_wood_stands_behind_the_plateau_that_hides_its_trunks() {
    const TerrainPlan p = decode(draw({
        "..............", "..............", "..............", "tttttttttttttt", "tttttttttttttt", "tttttttttttttt",
        "rrrrrrrrrrrrrr", "gggggggggggggg", "gggggggggggggg", "gggggggggggggg",
    }));
    for (int y = 3; y < 6; ++y) CHECK(level(p, 6, y) == level(p, 6, 1));
    CHECK(level(p, 6, 8) - level(p, 6, 1) >= 3 && level(p, 6, 6) == level(p, 6, 8));
}

void stones_beside_a_wood_are_the_edge_of_the_ground_past_them() {
    std::vector<std::string> map = rows_of(3, "............");
    append(&map, rows_of(9, "tttttr......"));
    const TerrainPlan p = decode(draw(map));
    for (int y = 3; y < 12; ++y) CHECK(level(p, 5, y) == level(p, 8, y));
}

void ground_under_a_wood_goes_evenly_from_one_level_to_the_next() {
    std::vector<std::string> map = rows_of(4, "................");
    append(&map, rows_of(8, "tttttttt########"));
    append(&map, rows_of(5, "................"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 12, 1) - level(p, 12, 14) >= 5);
    for (int y = 4; y < 13; ++y) CHECK(std::abs(level(p, 1, y) - level(p, 1, y - 1)) <= 2);
    CHECK(p.at(1, 8).ramp);
}

// ---- which ground is higher --------------------------------------------------

void two_floors_meet_on_the_ramp_beside_their_cliff() {
    std::vector<std::string> map = rows_of(8, "........................");
    append(&map, rows_of(8, "####################...."));
    append(&map, rows_of(8, "........................"));
    PlanMap m = draw(map);
    add_blast_map(&m);
    const TerrainPlan p = decode(m);
    const int climb = level(p, 4, 2) - level(p, 4, 21);
    CHECK(climb >= 6 && climb <= 8);
    CHECK(level(p, 4, 2) == level(p, 12, 4) && level(p, 4, 21) == level(p, 12, 19));
    CHECK(p.at(21, 12).ramp && !p.at(4, 2).ramp);
    // He walks above it and below: a brow of rock lies between its wall and its brink.
    CHECK(comes_down(p, 4, 7, 16));
    CHECK(p.at(4, 9).brow && level(p, 4, 2) - height(p, 4, 12) <= 0.3f * static_cast<float>(climb));
    CHECK(height(p, 4, 15) - static_cast<float>(level(p, 4, 21)) < 0.6f * static_cast<float>(climb));
}

// Stones along the back edge of a floor hide the foot of a drop behind it; without any
// at the bottom of the rock it stands on that floor, whatever the blast map says.
void only_stones_hide_the_foot_of_a_cliff() {
    std::vector<std::string> map = rows_of(4, "gggggggggggg");
    append(&map, rows_of(6, "############"));
    append(&map, rows_of(5, "............"));
    PlanMap m = draw(map);
    m.blast.assign(m.cells.size(), 0);
    CHECK(level(decode(m), 5, 1) - level(decode(m), 5, 12) == 6);
    for (int x = 0; x < m.w; ++x) m.rim[m.at(x, 9)] = 1;
    CHECK(level(decode(m), 5, 1) - level(decode(m), 5, 12) != 6);
}

// Stones line the edge a side wall comes down from, and say so against the light.
void stones_say_which_side_of_a_wall_is_the_higher() {
    PlanMap m = draw(rows_of(10, "........LLLggggg"));
    CHECK(level(decode(m), 13, 5) > level(decode(m), 2, 5));
    for (int y = 0; y < m.h; ++y) m.rim[m.at(8, y)] = 1;
    CHECK(level(decode(m), 2, 5) > level(decode(m), 13, 5));
}

// Where it ends, a wall seen from its side takes up as many rows as it is tall: a few of them
// show no high cliff.
void a_short_side_is_no_taller_than_its_rows() {
    std::vector<std::string> map = rows_of(2, "~~~~rggggg");
    append(&map, rows_of(4, "~~~~#rgggg"));
    append(&map, rows_of(2, "~~~~rggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 9, 0) == level(p, 0, 0) + 4);
}

// A model is drawn facing the viewer: it stands on the ground before it, not on the
// cliff behind it as near.
void a_model_stands_on_the_ground_before_it() {
    std::vector<std::string> map = rows_of(4, "gggggggggggg");
    append(&map, rows_of(4, "####oooo####"));
    append(&map, rows_of(2, "....oooo...."));
    append(&map, rows_of(5, "............"));
    PlanMap m = draw(map);
    for (std::size_t i = 0; i < m.cells.size(); ++i) m.model[i] = m.cells[i] == PlanMap::Cell::Object;
    const TerrainPlan p = decode(m);
    CHECK(level(p, 5, 4) == level(p, 5, 12) && level(p, 5, 1) > level(p, 5, 12));
}

void a_gate_stands_on_the_path_that_goes_on_behind_it() {
    // The rock in its valley is higher in the north, and its rows alone would lift the path.
    std::vector<std::string> map = rows_of(6, "gggggr....rggggg");
    append(&map, rows_of(4, "######....######"));
    append(&map, {"######oggo######"});
    append(&map, rows_of(6, "................"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 7, 2) == level(p, 7, 14));
}

// The top of a plateau hides three rows of the ground behind it, however tall it is. Where
// its face shows that, it is as tall as the rows of that say, and level all over.
void a_plateau_is_level() {
    std::vector<std::string> map = rows_of(12, std::string(30, 'g'));
    append(&map, rows_of(9, std::string(30, '#')));
    append(&map, rows_of(6, std::string(30, '.')));
    append(&map, rows_of(3, std::string(24, 'b') + "gggggg"));
    append(&map, rows_of(8, std::string(30, 'g')));
    for (std::size_t y = 12; y < 27; ++y) map[y].replace(24, 6, "rggggg");  // round to the south
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 5, 5) - level(p, 5, 23) == 9);
    for (int y = 0; y < p.h; ++y) CHECK(level(p, 27, y) == level(p, 5, 5));
    CHECK(level(p, 5, 34) == level(p, 5, 5));
}

void a_bay_in_a_mesas_edge_is_no_step() {
    const std::vector<std::string> map = {
        "grrrrrrrrrrrrrrg", "gr............rg", "gr............rg", "gr............rg", "gr####........rg",
        "gr######......rg", "gr######......rg", "gr####........rg", "gr............rg", "gr............rg",
        "gg############gg", "gg############gg", "gg############gg", "gg############gg", "gg############gg",
        "gggggggggggggggg", "gggggggggggggggg", "gggggggggggggggg",
    };
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 5, 2) == level(p, 5, 9));
    CHECK(level(p, 5, 9) - level(p, 5, 16) >= 4);
}

void a_plateaus_narrow_rim_belongs_to_the_floor_behind_it() {
    std::vector<std::string> map = rows_of(6, "............");
    append(&map, rows_of(2, "gggggggggggg"));
    append(&map, rows_of(7, "############"));
    append(&map, rows_of(5, "............"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 5, 2) - level(p, 5, 17) == 7 && level(p, 5, 7) == level(p, 5, 2));
    CHECK(comes_down(p, 5, 7, 15));
}

// Rock beside a field, ground beyond it, and nothing above or below to measure.
std::vector<std::string> field_beside_rock(char rock) {
    return rows_of(10, std::string(8, '.') + std::string(3, rock) + "ggggg");
}

void light_says_which_way_a_side_wall_faces() {
    // East of the field: lit rock faces west, at the walker: it rises.
    const TerrainPlan lit = decode(draw(field_beside_rock('L')));
    CHECK(level(lit, 13, 5) - level(lit, 2, 5) >= 8);
    CHECK(height(lit, 8, 5) > height(lit, 2, 5) + 1.0f);
    // Dark rock faces east, away from him: the ground drops there.
    const TerrainPlan dark = decode(draw(field_beside_rock('D')));
    CHECK(level(dark, 2, 5) - level(dark, 13, 5) >= 8);
}

void a_blast_map_says_nothing_along_a_straight_wall() {
    // It opens three rows up the foot of a wall. Beside one that runs due north
    // no ground lies below the rock, whichever way it goes: the light decides.
    PlanMap m = draw(field_beside_rock('L'));
    add_blast_map(&m);
    const TerrainPlan p = decode(m);
    CHECK(level(p, 13, 5) - level(p, 2, 5) >= 8);
}

void a_blast_up_a_slanting_wall_outranks_the_light() {
    std::vector<std::string> map;
    for (int y = 0; y < 14; ++y) {
        const int open = 6 + y / 2;
        map.push_back(std::string(static_cast<std::size_t>(open), '.') + "DDDDD" + std::string(static_cast<std::size_t>(20 - 5 - open), 'g'));
    }
    PlanMap m = draw(map);
    add_blast_map(&m);
    const TerrainPlan p = decode(m);
    CHECK(level(p, 18, 3) > level(p, 1, 3));
}

void a_side_wall_goes_up_to_the_floor_above_it_and_no_higher() {
    // A path runs down the shaded side of the cliff between two floors: beside
    // it the cliff rises, but not past the ground it is the edge of.
    std::vector<std::string> map = rows_of(8, "........................");
    append(&map, rows_of(8, "DDDDDDDDDDDDDDDDDDDD...."));
    append(&map, rows_of(8, "........................"));
    const TerrainPlan p = decode(draw(map));
    for (int y = 10; y < 16; ++y) CHECK(level(p, 19, y) <= level(p, 4, 2) + 1);
}

void an_object_stands_on_the_ground_round_it() {
    std::vector<std::string> map = rows_of(5, "gggooogggg");
    append(&map, rows_of(4, "##########"));
    append(&map, rows_of(4, "....oo...."));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 4, 2) == level(p, 0, 2));
    CHECK(level(p, 4, 10) == level(p, 0, 10));
}

// The bank's cliff goes down to the pool, and so must the way into its ford.
void a_ford_lies_level_with_its_pool() {
    std::vector<std::string> rows = rows_of(8, "..........................");
    append(&rows, rows_of(4, "......####################"));
    append(&rows, rows_of(4, "......~~~~~~~~~~~~~~~~~~~~"));
    append(&rows, rows_of(3, "wwwwwwwwwwwwwwwwwwwwwwwwww"));
    append(&rows, rows_of(2, "~~~~~~~~~~~~~~~~~~~~~~~~~~"));
    const PlanMap m = draw(rows);
    const TerrainPlan p = decode(m);
    const int pool = level(p, 12, 14);
    for (int x = 0; x < m.w; ++x) {
        for (int y = 16; y < m.h; ++y) CHECK(level(p, x, y) == pool);
    }
    for (int x = 8; x < m.w; ++x) CHECK(level(p, x, 4) == pool + 4);
    CHECK(level(p, 2, 4) > level(p, 2, 12));
}

// A shore's edge runs through its last cells, half of them water: no ford.
void a_wet_edge_of_a_plateau_stays_up() {
    const PlanMap m = draw({
        "~~~~~~~~~~~~",
        "~~~~~~~~~~~~",
        "rrrrwwrrrrrr",
        "gggg........",
        "............",
        "............",
        "............",
    });
    const TerrainPlan p = decode(m);
    CHECK(level(p, 6, 5) == level(p, 6, 0) + 3);
    CHECK(level(p, 4, 2) == level(p, 6, 5) && level(p, 5, 2) == level(p, 6, 5));
}

// Both terraces of an island end in the same sea, and the lower one says how high
// that is, though the upper has more of an edge.
void water_lies_below_its_lowest_shore() {
    const PlanMap m = with_banks(draw({
        "~~~~~~~~~~~~~~~~~~~~",
        "~~rrrrrrrrr~~~~~~~~~",
        "~~.........~~~~~~~~~",
        "~~.........~~~~~~~~~",
        "~~#########~~~~~~~~~",
        "~~#########~~~~~~~~~",
        "~~#########~~~~~~~~~",
        "~~#########~~~~~~~~~",
        "~~#########rrrrr~~~~",
        "~~..............~~~~",
        "~~..............~~~~",
        "~~..............~~~~",
    }));
    const TerrainPlan p = decode(m);
    const int sea = level(p, 0, 0), low = level(p, 14, 10), high = level(p, 6, 2);
    CHECK(low == sea + 3 && high > low + 2);
    CHECK(level(p, 18, 5) == sea && level(p, 0, 11) == sea);
}

// He is stopped by a line of stones in the middle of a floor, and sees it.
void stones_across_a_floor_are_a_low_kerb() {
    const TerrainPlan p = decode(draw({
        "....................",
        "....................",
        "....................",
        ".....rrrrrrrr.......",
        "....................",
        "....................",
        "....................",
    }));
    CHECK(level(p, 8, 1) == level(p, 8, 5) && level(p, 8, 3) == level(p, 8, 1) + 1);
}

// Two ends of a lake that meet at a corner between the banks.
void a_pool_goes_on_across_a_corner() {
    const TerrainPlan p = decode(draw({
        "~~~~~~......",
        "~~~~~~......",
        "rrrrrr~~~~~~",
        "......~~~~~~",
        "......~~~~~~",
    }));
    CHECK(level(p, 2, 0) == level(p, 8, 3) && level(p, 2, 4) == level(p, 2, 0) + 3);
}

log2v::PlanBridge box(const PlanMap& m, int x0, int y0, int x1, int y1) {
    log2v::PlanBridge b;
    b.east_west = true;
    for (int y = y0; y <= y1; ++y) {
        for (int x = x0; x <= x1; ++x) b.cells.push_back(y * m.w + x);
    }
    return b;
}

// The river goes on under a bridge, whose deck is as high as its banks.
void a_bridge_spans_the_river_it_crosses() {
    PlanMap m = with_banks(draw({
        "....~~~~~~~~....",
        "....~~~~~~~~....",
        "....oooooooo....",
        "................",
        "................",
        "....oooooooo....",
        "....~~~~~~~~....",
        "....~~~~~~~~....",
        "....rrrrrrrr....",
        "................",
        "................",
    }));
    log2v::open_bridges(&m, {box(m, 4, 2, 11, 5)});
    const TerrainPlan p = decode(m);
    const int river = level(p, 7, 0), bank = level(p, 1, 4);
    CHECK(level(p, 7, 7) == river && bank == river + 3);
    for (int y = 2; y < 6; ++y) {
        const PlanCell& c = p.at(7, y);
        CHECK(c.kind == Kind::Water && c.level == river && c.deck == bank && c.from_x == 0);
        CHECK(m.cells[m.at(7, y + c.from_y)] == PlanMap::Cell::Water && (y + c.from_y < 2 || y + c.from_y > 5));
    }
    CHECK(p.at(1, 4).deck < 0);
}

// Its planks hide the edge of the ground on both sides of the water: that none is drawn there
// does not make a beach of it.
void the_banks_under_a_bridge_are_no_beach() {
    std::vector<std::string> map = rows_of(1, "....,~~~~,......");
    append(&map, rows_of(6, ".....====......."));
    append(&map, rows_of(3, "....#~~~~~~~,..."));
    append(&map, rows_of(1, "...,~~~~~~~~,..."));
    PlanMap m = draw(map);
    log2v::open_bridges(&m, log2v::find_painted_decks(m));
    const TerrainPlan p = decode(m);
    CHECK(level(p, 9, 6) == level(p, 9, 7) + 3);
}

// Beside the east bank the ground comes down round a hill, and more of it at one end of the
// bridge than at the other.
void the_ends_of_a_bridge_are_level_on_sloping_ground() {
    std::vector<std::string> map = rows_of(8, ".........~~~~~~.........");
    append(&map, rows_of(3, ".........~~~~~~...######"));
    append(&map, rows_of(3, "..................######"));
    append(&map, rows_of(1, ".........~~~~~~...######"));
    append(&map, rows_of(1, ".........~~~~~~.....####"));
    append(&map, rows_of(6, ".........~~~~~~........."));
    PlanMap m = draw(map);
    log2v::open_bridges(&m, {box(m, 9, 11, 14, 13)});
    const TerrainPlan p = decode(m);
    const int deck = p.at(11, 12).deck;
    CHECK(deck >= 0 && p.at(11, 12).kind == Kind::Water);
    for (int y = 11; y < 14; ++y) CHECK(level(p, 8, y) == deck && level(p, 15, y) == deck);
}

// One that ends nowhere is no bridge, and says nothing of the others.
void a_bridge_that_does_not_fit_is_dropped_alone() {
    std::vector<std::string> map = rows_of(4, "....~~~~~~~~....");
    append(&map, rows_of(3, "................"));
    append(&map, rows_of(4, "....~~~~~~~~...."));
    append(&map, rows_of(3, "####~~....~~####"));
    append(&map, rows_of(4, "####~~~~~~~~####"));
    PlanMap m = draw(map);
    log2v::open_bridges(&m, {box(m, 4, 4, 11, 6), box(m, 6, 11, 9, 13)});
    const TerrainPlan p = decode(m);
    CHECK(p.at(7, 5).deck == level(p, 1, 5) && p.at(7, 5).kind == Kind::Water);
    CHECK(p.at(7, 12).deck < 0 && p.at(7, 12).kind == Kind::Floor);
}

void a_bridge_is_as_high_as_its_front_is_tall() {
    std::vector<std::string> map = rows_of(3, "....~~~~~~~~....");
    append(&map, rows_of(3, "................"));
    append(&map, rows_of(3, "....oooooooo...."));
    append(&map, rows_of(3, "....~~~~~~~~...."));
    for (const int rise : {0, 5}) {
        PlanMap m = draw(map);
        log2v::PlanBridge b = box(m, 4, 3, 11, 8);
        b.rise = rise;
        log2v::open_bridges(&m, {b});
        const TerrainPlan p = decode(m);
        const int height = level(p, 1, 4) - level(p, 7, 10);
        CHECK(rise == 0 ? height < 5 : height == 5);
        CHECK(p.at(7, 4).deck == level(p, 1, 4));
    }
}

// A pier of planks runs out from the shore: the pool is all round it. The shore's
// own edge covers a little of the pool too.
void painted_planks_lie_over_the_pool() {
    PlanMap m = draw({
        "............",
        "............",
        "====........",
        "~~~~====~~~~",
        "~~~p====p~~~",
        "~~~~====~~~~",
        "~~~~====~~~~",
        "~~~~pppp~~~~",
        "~~~~~~~~~~~~",
        "rrrrrrrrrrrr",
        "gggggggggggg",
    });
    const std::vector<log2v::PlanBridge> decks = log2v::find_painted_decks(m);
    CHECK(decks.size() == 1 && !decks[0].east_west && decks[0].cells.size() == 22);
    log2v::open_bridges(&m, decks);
    const TerrainPlan p = decode(m);
    const int pool = level(p, 0, 5), shore = level(p, 6, 1);
    CHECK(level(p, 6, 10) == pool + 3 && shore >= pool);
    for (int y = 3; y < 7; ++y) CHECK(p.at(5, y).kind == Kind::Water && level(p, 5, y) == pool && walked(p, 5, y) == shore);
    CHECK(p.at(3, 4).kind == Kind::Water && p.at(5, 7).kind == Kind::Water);
    CHECK(p.at(1, 2).kind == Kind::Floor && p.at(1, 2).deck < 0);
}

void a_pool_goes_on_under_the_leaves_over_it() {
    PlanMap m = draw({
        "~~~~~~~~~~~~~~",
        "~~~~~vvvv~~~~~",
        "rrrrrvvvvrrrrr",
        "ggggggooggggvv",
        "..............",
        "..............",
    });
    log2v::join_pools(&m);
    const TerrainPlan p = decode(m);
    CHECK(p.at(6, 1).kind == Kind::Water && p.at(6, 2).kind == Kind::Water && level(p, 6, 2) == level(p, 0, 0));
    CHECK(p.at(6, 3).kind == Kind::Land && level(p, 6, 3) == level(p, 6, 4) && level(p, 6, 4) > level(p, 6, 2));
    CHECK(p.at(12, 3).kind == Kind::Land && level(p, 12, 3) == level(p, 12, 4));
}

// The end of a cliff he walks round. Pale stones along the brink are its top edge, not the
// back of something taller, and shots fly out over it.
void the_end_of_a_cliff_is_no_higher_than_its_brink() {
    std::vector<std::string> map = rows_of(8, "........................");
    append(&map, {"........RRRRRR..........", "......########RRRRRRRRRR"});
    append(&map, rows_of(5, "......##################"));
    append(&map, rows_of(8, "........................"));
    PlanMap m = draw(map);
    add_blast_map(&m);
    for (int y = 8; y < 15; ++y) {
        for (int x = 6; x < 11; ++x) m.blast[m.at(x, y)] = 1;
    }
    const TerrainPlan p = decode(m);
    CHECK(level(p, 18, 5) >= level(p, 18, 18) + 4);
    for (int x = 6; x < 24; ++x) {
        for (int y = 8; y < 15; ++y) CHECK(height(p, x, y) <= static_cast<float>(level(p, 18, 5)) + 0.51f);
    }
}

// How much of a cliff a house hides nothing says, only that it may be as much as that.
void a_house_before_a_cliff_does_not_make_it_taller() {
    std::vector<std::string> map = rows_of(5, "....................");
    append(&map, rows_of(5, "####################"));
    append(&map, rows_of(8, "oooooooooooooooooooo"));
    append(&map, rows_of(4, "...................."));
    PlanMap m = draw(map);
    for (std::size_t i = 0; i < m.cells.size(); ++i) m.model[i] = m.cells[i] == PlanMap::Cell::Object;
    const TerrainPlan p = decode(m);
    CHECK(level(p, 10, 2) == level(p, 10, 20) + 5);
}

// Whatever the floor round it comes to lie at, a ledge stays as tall as its front.
void a_ledge_keeps_its_place_on_a_floor_laid_level() {
    const TerrainPlan p = decode(draw({".......", "....###", ".rrr###", ".rgg###", ".#####.", ".#####.", ".#####.", "......."}));
    for (int x = 1; x < 4; ++x) CHECK(level(p, x, 2) == level(p, x, 7) + 3);
}

// A road on an embankment: he may not enter the strip its rail stands on, and past that
// the land falls away to a ledge that touches it.
void a_road_goes_on_under_its_rail() {
    std::vector<std::string> map = rows_of(6, "......gg......");
    append(&map, rows_of(3, "......gg######"));
    append(&map, rows_of(6, "......gggggggg"));
    append(&map, rows_of(4, "##############"));
    append(&map, rows_of(4, ".............."));
    PlanMap m = draw(map);
    for (int y = 0; y < 15; ++y) {
        for (int x = 0; x < 8; ++x) m.paved[m.at(x, y)] = 1;
    }
    const TerrainPlan p = decode(m);
    for (int y = 0; y < 15; ++y) CHECK(level(p, 6, y) == level(p, 3, y) && level(p, 7, y) == level(p, 3, y));
    for (int y = 7; y < 15; ++y) m.cells[m.at(6, y)] = PlanMap::Cell::Object, m.model[m.at(6, y)] = 1;
    const TerrainPlan railed = decode(m);
    for (int y = 0; y < 15; ++y) CHECK(level(railed, 6, y) == level(railed, 3, y));
}

// The north map ends in the middle of a cliff that comes down on the south one.
// Ground one cell wide against rock is the ragged edge of a cliff, but a strip of it that
// leads along the face, with rock on both sides, is ground he only sees.
void a_ledge_climbs_along_a_cliff_from_corner_to_corner() {
    const std::vector<std::string> rows{
        "############", "############", "##g#########", "###gg#######", "#####gg#####", "#######ggggg", "#######ggggg", "############", "############",
        "............", "............",
    };
    const TerrainPlan p = log2v::decode_terrain_plan(draw(rows));
    const int ledge = level(p, 10, 5);
    CHECK(p.at(2, 2).kind == Kind::Land && p.at(4, 3).kind == Kind::Land && p.at(6, 4).kind == Kind::Land);
    CHECK(level(p, 2, 2) == ledge && level(p, 4, 3) == ledge && level(p, 6, 4) == ledge);
    // Straight down the face it is a crack.
    std::vector<std::string> crack = rows;
    crack[2] = crack[3] = crack[4] = "########g###";
    CHECK(log2v::decode_terrain_plan(draw(crack)).at(8, 2).borrowed);
}

// A cave's mouth and the way under an arch are gaps in the rock; it goes on over both.
void rock_goes_on_over_a_hole_in_it() {
    const std::vector<std::string> rows{
        "............", "............", "gggggggggggg", "############", "############", "#####gg#####", "#####..#####", "#####..#####", "............", "............",
    };
    PlanMap m = draw(rows);
    std::vector<log2v::PlanHole> cave{{5, 6, 5, 7, true}};
    log2v::close_holes(cave, &m);
    std::vector<std::string> whole = rows;
    whole[5] = whole[6] = whole[7] = "############";
    CHECK(m.cells == draw(whole).cells);
    TerrainPlan p = log2v::decode_terrain_plan(m);
    log2v::vault_holes(&cave, &p);
    for (int y = 5; y <= 7; ++y) {
        const PlanCell& c = p.at(5, y);
        CHECK(c.vault && c.kind == Kind::Rock && c.deck == level(p, 5, 8) && std::abs(c.under - height(p, 5, 8)) < 0.01f);
        CHECK(!p.at(4, y).vault && std::abs(c.terrace - p.at(4, y).terrace) < 0.5f);  // lower by the taper over a hole
    }
}

// He goes on behind the mouth, all under the art of the mountain: that is as solid there.
void a_mountain_goes_on_over_the_way_behind_a_mouth() {
    PlanMap m = draw({"gggggggggggg", "gggggggggggg", "#####bb#####", "#####bb#####", "#####..#####", "#####..#####", "............"});
    PlanMap barred = m;
    barred.behind[barred.at(6, 3)] = 0;  // not where he is seen on part of it
    const std::vector<log2v::PlanHole> cave{{5, 6, 4, 5, true}};
    log2v::close_holes(cave, &m);
    log2v::close_holes(cave, &barred);
    for (int y = 2; y <= 3; ++y) {
        CHECK(m.cells[m.at(5, y)] == PlanMap::Cell::Rock && m.mouth[m.at(5, y)] == 0 && m.mouth[m.at(5, 5)] == 2);
        CHECK(barred.cells[barred.at(5, y)] == PlanMap::Cell::Open);
    }
}

void the_way_under_an_arch_goes_over_to_the_ground_behind_it() {
    PlanMap m = draw({"............", "bbbbbbbbbbbb", "gggg....gggg", "####....####", "####....####", "####....####", "####....####", "............"});
    std::vector<log2v::PlanHole> arch{{4, 7, 2, 6, false}};
    log2v::close_holes(arch, &m);
    CHECK(m.cells[m.at(5, 2)] == PlanMap::Cell::Ground && m.cells[m.at(5, 5)] == PlanMap::Cell::Rock && m.mouth[m.at(5, 5)] == PlanMap::kArch);
    TerrainPlan p;
    p.w = m.w;
    p.h = m.h;
    p.cells.resize(m.cells.size());
    for (int y = 0; y < m.h; ++y) {
        for (int x = 0; x < m.w; ++x) {
            PlanCell& c = p.cells[p.index(x, y)];
            c.kind = y < 2 || y == 7 ? Kind::Floor : y == 2 ? Kind::Land : Kind::Rock;
            c.height = c.terrace = y < 2 ? 4.0f : y == 7 ? 0.0f : 8.0f;
        }
    }
    log2v::vault_holes(&arch, &p);
    for (int y = 2; y <= 6; ++y) {
        const PlanCell& c = p.at(5, y);
        CHECK(c.vault && std::abs(c.under - 4.0f * (6.5f - static_cast<float>(y)) / 5.0f) < 0.01f && c.deck == static_cast<int>(std::lround(c.under)));
        CHECK(!p.at(3, y).vault && c.height == 8.0f);
    }
}

// On level ground rock is a mound, and low where it is the end of a cliff; but one with a
// cave in it is taller than the cave.
void a_mound_is_taller_than_the_cave_in_it() {
    PlanMap m = draw({
        "................", "................", "....########....", "....########....", "....########....", "....########....", "....########....", "................", "................",
    });
    CHECK(height(log2v::decode_terrain_plan(m), 7, 4) - height(log2v::decode_terrain_plan(m), 7, 7) < 4.0f);
    for (int y = 4; y <= 6; ++y) {
        for (int x = 6; x <= 9; ++x) m.mouth[m.at(x, y)] = 3;
    }
    const TerrainPlan p = log2v::decode_terrain_plan(m);
    CHECK(p.at(7, 5).terrace - height(p, 7, 7) >= 4.9f && p.at(4, 5).terrace < p.at(7, 5).terrace);
}

// A gate bars the way to a cave: the ground behind it is blocked, but no cliff's top.
void the_ground_before_a_cave_is_level_with_the_way_there() {
    std::vector<std::string> map = rows_of(2, "gggggggggggggggg");
    append(&map, rows_of(5, "################"));
    append(&map, rows_of(2, "ggggggggggg#####"));
    append(&map, rows_of(2, "...........#####"));
    append(&map, rows_of(2, "................"));
    PlanMap m = draw(map);
    for (int y = 4; y <= 6; ++y) {
        for (int x = 4; x <= 5; ++x) m.mouth[m.at(x, y)] = 3;
    }
    const TerrainPlan p = log2v::decode_terrain_plan(m);
    CHECK(level(p, 5, 7) == level(p, 5, 10) && level(p, 5, 0) - level(p, 5, 7) >= 3);
}

// Where the map shows open air its land lies high over what is seen there: the rock at
// its edge has no foot, whatever the decoder found.
void the_open_side_of_a_field_is_one_cliff() {
    const PlanMap m = draw({
        "AAAAAAAAAAAAAAAA", "AAAAAAAAAAAAAAAA", "AAAAAAAAAAAAAAAA", "AAAAAAAAAAAAAAAA", "AAAAAggggAAAAAAA", "AAAAg....gAAAAAA", "AAAA......AAAAAA", "AAAA......AAAAAA",
        "AAAA######AAAAAA", "AAAA######AAAAAA", "AAAA######AAAAAA", "AAAA######AAAAAA", "AAAA######AAAAAA", "AAAA######AAAAAA",
    });
    TerrainPlan p = log2v::decode_terrain_plan(m);
    const TerrainPlan before = p;
    log2v::hang_rim(m, {}, &p);
    CHECK(level(p, 6, 6) == level(before, 6, 6) && p.at(6, 6).kind == Kind::Floor && p.at(5, 4).kind == Kind::Land);
    // Its painted face, and as much round the ground as it leans out; past that nothing.
    for (const auto& [x, y] : {std::pair{6, 8}, std::pair{6, 10}, std::pair{2, 6}, std::pair{11, 6}, std::pair{6, 2}}) {
        CHECK(log2v::hangs(p.at(x, y)) && p.at(x, y).terrace == static_cast<float>(level(p, 6, 6)));
    }
    CHECK(p.at(6, 12).kind == Kind::Void && p.at(0, 6).kind == Kind::Void && p.at(14, 6).kind == Kind::Void);
    CHECK(p.at(6, 8).painted && !p.at(2, 6).painted);
    // Beside a bridge it comes down from the banks alone.
    TerrainPlan bridged = before;
    std::vector<std::uint8_t> spanned(m.cells.size(), 0);
    for (int x = 7; x <= 9; ++x) spanned[m.at(x, 6)] = 1;
    for (int x = 7; x <= 15; ++x) spanned[m.at(x, 7)] = 2;
    log2v::hang_rim(m, spanned, &bridged);
    CHECK(!log2v::hangs(bridged.at(13, 7)) && log2v::hangs(bridged.at(8, 7)) && bridged.at(8, 6).kind == Kind::Floor);
}

void rock_that_stands_over_the_ground_stays_at_the_edge_of_a_field() {
    const PlanMap m = draw({
        "gggggggggg", "gggggggggg", "##########", "##########", "##########", "##########", "AA......AA", "AA......AA", "AA......AA",
    });
    TerrainPlan p = log2v::decode_terrain_plan(m);
    const TerrainPlan before = p;
    log2v::hang_rim(m, {}, &p);
    for (int x = 0; x < m.w; ++x) CHECK(p.at(x, 4).kind == before.at(x, 4).kind && p.at(x, 4).terrace == before.at(x, 4).terrace);
    CHECK(log2v::hangs(p.at(0, 7)));
}

// ---- rock and what it stands on ------------------------------------------------

// Between two levels the ground under a wood slopes, and a cliff that ends in the wood
// stands on that slope.
void a_cliff_stands_on_the_slope_under_a_wood() {
    std::vector<std::string> map = rows_of(3, "gggggggggggggggggggg");
    append(&map, rows_of(3, "####################"));
    append(&map, {"#############tt.....", "###########tttt.....", "#########tttttt....."});
    append(&map, rows_of(3, ".......tttttttt....."));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 18, 9) > level(p, 1, 9));
    CHECK(height(p, 10, 8) > static_cast<float>(level(p, 1, 9)) + 0.5f);
    CHECK(height(p, 10, 7) - height(p, 10, 8) < 2.6f);
}

void rock_that_only_leaves_show_stays_in_the_ground() {
    const std::vector<std::string> rows{
        "..............", "..............", ".....tttt.....", ".....hhhh.....", ".....hhhh.....", "..............", "..............",
    };
    CHECK(height(decode(draw(rows)), 6, 3) < 0.1f);
    std::vector<std::string> seen = rows;
    seen[3] = seen[4] = ".....####.....";
    CHECK(height(decode(draw(seen)), 6, 3) > 1.0f);
}

// Past the end of a plateau its cliff has level ground on both sides: it comes down to a
// ridge within a few cells.
void a_cliff_runs_out_where_its_plateau_ends() {
    std::vector<std::string> map = rows_of(4, "gggggggr..........");
    append(&map, rows_of(4, "################.."));
    append(&map, rows_of(2, ".................."));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 3, 1) - level(p, 3, 9) == 4);
    for (int y = 4; y < 8; ++y) {
        for (int x = 11; x < 16; ++x) CHECK(height(p, x, y) < height(p, x, 9) + 1.5f);
        for (int x = 8; x < 15; ++x) CHECK(height(p, x + 1, y) <= height(p, x, y) + 0.3f);
    }
}

// Lit, the end of a cliff rises from the floor beside it, but not over its own plateau.
void the_end_of_a_cliff_is_no_horn() {
    std::vector<std::string> map = {"ggggg", "rgggg"};
    append(&map, rows_of(3, ".LLLL"));
    append(&map, rows_of(2, ".gggg"));
    const TerrainPlan p = log2v::decode_terrain_plan(draw(map));
    for (int y = 2; y < 5; ++y) {
        for (int x = 1; x < 5; ++x) CHECK(height(p, x, y) < height(p, x, 1) + 0.1f);
    }
}

// The top of an outcrop is drawn over what lies behind, be that ground or more rock.
void a_top_is_laid_over_the_rock_it_hides() {
    std::vector<std::string> map = rows_of(2, "gggggggggggg");
    append(&map, {"############", "############", "###cccccc###", "###cccccc###"});
    append(&map, rows_of(2, "...rggggr..."));
    append(&map, rows_of(4, "...######..."));
    append(&map, rows_of(2, "............"));
    const TerrainPlan p = log2v::decode_terrain_plan(draw(map));
    CHECK(p.at(5, 8).crest && p.at(5, 9).crest && level(p, 5, 7) > level(p, 5, 13));
}

// Rock in one column has its stones on neither side.
void the_stones_on_one_side_of_rock_are_the_edge_of_that_side() {
    const TerrainPlan p = log2v::decode_terrain_plan(draw({"#####", "..R#.", "..R#.", "..R..", "..R.."}));
    CHECK(level(p, 0, 3) - level(p, 4, 3) >= 3);
}

// ---- tall faces ----------------------------------------------------------------

std::vector<std::string> valley(const std::string& top, const std::vector<std::string>& face) {
    std::vector<std::string> map = rows_of(6, top);
    append(&map, face);
    append(&map, rows_of(6, top));
    return map;
}

// Beside a tall face the way down is a ramp as long as that is tall, a tile a step.
void a_tall_face_is_as_tall_as_it_is_painted() {
    const TerrainPlan p = decode(draw(valley("..................", rows_of(30, "############...###"))));
    CHECK(level(p, 2, 1) - level(p, 2, 40) >= 28);
}

// Rock along a path that winds through a valley begins and ends at a slant: how long its
// columns are says nothing.
void rock_along_a_valley_is_no_tall_face() {
    std::vector<std::string> face;
    for (std::size_t y = 0; y < 34; ++y) face.push_back(std::string(3 + y / 3, '#') + "..." + std::string(12 - y / 3, '#'));
    const TerrainPlan p = decode(draw(valley("..................", face)));
    CHECK(level(p, 2, 1) == level(p, 2, 44));
}

// Round the corner of a mesa its front falls to the same ground as its side: the wall of
// that puts no top in the middle of it.
void a_mesas_front_is_rock_from_corner_to_corner() {
    for (const std::size_t rows : {4u, 7u}) {
        std::vector<std::string> map = rows_of(6, ".....##....................##.....");
        for (std::size_t k = 0; k < rows; ++k) map.push_back(std::string(5 + k, '.') + std::string(24 - 2 * k, '#') + std::string(5 + k, '.'));
        append(&map, rows_of(4, std::string(34, '.')));
        PlanMap m = draw(map);
        add_blast_map(&m);
        const TerrainPlan p = decode(m);
        for (int y = 6; y < 6 + static_cast<int>(rows); ++y) {
            for (int x = 11; x < 23; ++x) CHECK(p.at(x, y).kind == Kind::Rock && height(p, x, y) < height(p, 11, y) + 0.4f);
        }
    }
}

// The brink of a hillside catches the light, but further in that lies in the shade: it
// faces east, and falls from the floor west of it to the ground far below.
void a_hillside_tells_its_side_past_the_lit_brink() {
    std::vector<std::string> map = rows_of(8, "........LLLDDDDDDDDggggg");
    append(&map, rows_of(8, "###################ggggg"));
    append(&map, rows_of(3, "gggggggggggggggggggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 2, 3) - level(p, 22, 3) >= 7);
    for (int y = 0; y < 16; ++y) {
        for (int x = 8; x < 19; ++x) CHECK(height(p, x, y) < height(p, 2, 3) + 0.1f);
    }
}

// But a narrow wall is dark at its far end because that turns away from the light.
void a_narrow_wall_tells_its_side_beside_him() {
    std::vector<std::string> map = rows_of(5, "..............gggggggggg");
    append(&map, rows_of(7, "####....LLLDDDgggggggggg"));
    append(&map, rows_of(4, "..............gggggggggg"));
    append(&map, rows_of(8, "########......gggggggggg"));
    append(&map, rows_of(3, "gggggggggggggggggggggggg"));
    const TerrainPlan p = decode(draw(map));
    CHECK(height(p, 10, 8) > height(p, 6, 8) + 1.0f);
}

// ---- wide ground ---------------------------------------------------------------

// A long meadow that falls a little all along lies flat. Its two halves, laid flat each by
// itself, would part at the pass between them by all it falls.
void two_halves_of_a_meadow_are_one_field() {
    std::vector<std::string> map = rows_of(4, std::string(60, 'g'));
    append(&map, rows_of(3, std::string(24, '#') + "tt" + std::string(34, '#')));
    append(&map, rows_of(3, std::string(24, '.') + "tt" + std::string(34, '#')));
    append(&map, rows_of(5, "....." + std::string(19, '#') + "tt" + std::string(34, '#')));
    append(&map, rows_of(1, std::string(24, '.') + "tt" + std::string(34, '#')));
    append(&map, rows_of(6, std::string(60, '.')));
    append(&map, rows_of(1, std::string(24, '.') + "tt" + std::string(34, '.')));
    const TerrainPlan p = decode(draw(map));
    for (int x = 0; x < 60; ++x) CHECK(level(p, x, 19) == level(p, 0, 19));
}

// But a cliff between two such says that one lies higher.
void a_cliff_keeps_two_fields_apart() {
    std::vector<std::string> map = rows_of(7, std::string(30, '.'));
    append(&map, rows_of(5, "........" + std::string(22, '#')));
    append(&map, rows_of(9, std::string(30, '.')));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 28, 2) - level(p, 28, 18) >= 3);
}

// A floor from which a steep path leads down to a meadow at the foot of a cliff.
std::vector<std::string> meadow_below_a_path() {
    std::vector<std::string> map = rows_of(6, std::string(36, '.'));
    append(&map, rows_of(15, std::string(36, '#')));
    append(&map, rows_of(4, std::string(36, 'g')));
    for (std::size_t y = 6; y < 12; ++y) map[y][10] = map[y][11] = '.';
    for (std::size_t x = 10; x < 26; ++x) {
        for (std::size_t y = 0; y < 5; ++y) map[12 + (x - 10) * 3 / 10 + y][x] = '.';
    }
    return map;
}
void a_meadow_down_a_steep_path_lies_deeper() {
    const TerrainPlan p = decode(draw(meadow_below_a_path()));
    CHECK(level(p, 5, 2) - level(p, 20, 17) >= 8);
}

// The cliff under a strip of floor gets taller from column to column, that over it does
// not: the strip leans a little everywhere for it, and is no way up.
void a_strip_that_only_leans_lies_flat() {
    std::vector<std::string> map = rows_of(3, std::string(30, 'g') + "##gggggg##gggggg##gggggg##");
    append(&map, rows_of(3, std::string(56, '#')));
    append(&map, rows_of(24, std::string(56, '.')));
    for (std::size_t x = 0; x < 56; ++x) {
        const std::size_t from = x < 24 ? 16 : 10, to = x < 24 ? 20 : 14 + (x - 24) * 3 / 10;
        for (std::size_t y = from; y < to; ++y) map[y][x] = '#';
    }
    const TerrainPlan p = decode(draw(map));
    for (int x = 0; x < 56; ++x) CHECK(level(p, x, 8) == level(p, 0, 8));
}

// A lawn half way down a cliff. Laid flat, the wide ground above it comes to lie lower than
// it was solved there; the lawn stays in between instead of going all the way with it.
void a_lawn_in_a_cliff_keeps_its_share() {
    std::vector<std::string> map = rows_of(5, std::string(31, 'g'));
    append(&map, rows_of(3, std::string(6, 'g') + std::string(25, '#')));
    append(&map, rows_of(3, std::string(9, 'g') + std::string(22, '#')));
    append(&map, rows_of(2, std::string(31, '#')));
    append(&map, {std::string(21, '#') + "gggggggg##", std::string(9, '.') + std::string(12, '#') + "gggggggg##"});
    append(&map, rows_of(3, std::string(9, '.') + std::string(22, '#')));
    append(&map, rows_of(4, std::string(31, '.')));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 25, 13) - level(p, 3, 20) >= 2 && level(p, 25, 13) < level(p, 25, 2));
}

// Where the cliff below it is far wider than the one above, that one says how high it lies.
void the_wider_cliff_says_how_high_a_lawn_lies() {
    std::vector<std::string> map = rows_of(3, std::string(27, 'g') + "        ");
    append(&map, rows_of(3, std::string(8, 'g') + std::string(19, '#') + "        "));
    append(&map, rows_of(2, std::string(11, 'g') + std::string(16, '#') + "        "));
    append(&map, {std::string(27, '#') + "        "});
    append(&map, rows_of(2, std::string(23, '#') + "gggggggggg##"));
    append(&map, {std::string(11, '.') + std::string(12, '#') + "gggggggggg##"});
    append(&map, rows_of(4, std::string(11, '.') + std::string(24, '#')));
    append(&map, rows_of(4, std::string(35, '.')));
    const TerrainPlan p = decode(draw(map));
    CHECK(level(p, 28, 10) - level(p, 3, 18) == 3);
}

// ---- small patches ---------------------------------------------------------------

// A cell or two of blocked ground by his floor lie level with it, whatever rises near them.
void a_small_patch_lies_level_with_the_floor() {
    const TerrainPlan p = log2v::decode_terrain_plan(draw({".....", "###..", "###gg", "ooooo", "ooooo"}));
    CHECK(level(p, 4, 2) == level(p, 4, 0));
    // As high as that is laid in the end.
    const TerrainPlan q = log2v::decode_terrain_plan(draw({"ogggg", "ogggg", "og#gg", "og#gg", "ogggg", "....."}));
    CHECK(level(q, 0, 4) == level(q, 0, 5) && level(q, 1, 4) == level(q, 1, 5));
}

// Two cells of edge stones are no plateau that hides what lies behind it.
void two_stones_are_no_plateau() {
    const TerrainPlan p = log2v::decode_terrain_plan(draw({"rrrr.", "rrrr.", "rrrr.", "....r", "....r"}));
    CHECK(level(p, 4, 4) == level(p, 3, 4) && level(p, 4, 3) == level(p, 4, 2));
}

// ---- borders -------------------------------------------------------------------

// Drawn maps side by side, each stitched to the others as `beside` says.
std::vector<log2v::LandPlan> decode_lands(const std::vector<log2v::LandMap>& maps) {
    log2v::LandDecoder decoder(maps);
    for (std::size_t s = 0; s < decoder.sheets(); ++s) decoder.decode(s, log2v::BuildCache{});
    return decoder.take();
}
struct Lands {
    std::vector<PlanMap> maps;
    std::vector<std::vector<log2v::LandMap::Beside>> beside;

    std::size_t add(const std::vector<std::string>& rows, std::vector<log2v::LandMap::Beside> links = {}) {
        maps.push_back(draw(rows));
        beside.push_back(std::move(links));
        return maps.size() - 1;
    }
    // `south` begins where `north` ends, and each leads to the other.
    void stitch(std::size_t north, std::size_t south) {
        beside[north].push_back({south, 0, maps[north].h});
        beside[south].push_back({north, 0, -maps[north].h});
    }
    std::vector<log2v::LandMap> all() const {
        std::vector<log2v::LandMap> found;
        for (std::size_t k = 0; k < maps.size(); ++k) found.push_back({&maps[k], beside[k]});
        return found;
    }
    std::vector<TerrainPlan> decode() const {
        std::vector<TerrainPlan> plans;
        for (log2v::LandPlan& p : decode_lands(all())) plans.push_back(std::move(p.plan));
        return plans;
    }
};
// Among all maps of a land.
float lies_at(const TerrainPlan& p, int x, int y) { return height(p, x, y) + static_cast<float>(p.zero); }

// Its brink is on one map, its foot on another, and neither is stitched to the other.
void a_cliff_over_three_maps_is_one() {
    Lands l;
    std::vector<std::string> top = rows_of(8, "............"), foot = rows_of(2, "############");
    append(&top, rows_of(2, "############"));
    append(&foot, rows_of(10, "............"));
    const std::size_t north = l.add(top), middle = l.add(rows_of(4, "############")), south = l.add(foot);
    l.stitch(north, middle);
    l.stitch(middle, south);
    const std::vector<TerrainPlan> p = l.decode();
    CHECK(log2v::lay_out(l.all()).size() == 1);
    CHECK(std::abs(lies_at(p[north], 5, 2) - lies_at(p[south], 5, 9) - 8.0f) < 0.01f);
    CHECK(p[north].w == 12 && p[north].h == 10 && p[south].at(5, 9).level == 0);
    // Each knows what goes on past its edge, from its own zero.
    CHECK(std::abs(p[middle].past.cell(5, 4).height + static_cast<float>(p[middle].zero) - lies_at(p[south], 5, 0)) < 0.01f);
    CHECK(p[middle].past.cell(5, 4).kind == Kind::Rock && p[middle].past.at(5, 4) == log2v::PlanBorder::kNone);
    CHECK(p[north].past.cell(5, -1).kind == Kind::Void && p[north].past.cell(5, 9).kind == Kind::Void);
}

// Of a place that has two versions, the maps beside it lead back to one. The other is
// decoded after them and meets their ground where it lies, whatever it would say itself.
void another_version_of_a_place_meets_the_maps_beside_it() {
    Lands l;
    std::vector<std::string> north = rows_of(6, "............"), as_it_was = rows_of(9, "############"), now = rows_of(3, "############");
    append(&north, rows_of(1, "############"));
    append(&as_it_was, rows_of(8, "............"));
    append(&now, rows_of(14, "............"));
    const std::size_t beside = l.add(north), first = l.add(as_it_was);
    l.stitch(beside, first);
    const std::size_t second = l.add(now, {{beside, 0, -7}});
    const std::vector<log2v::LandSheet> sheets = log2v::lay_out(l.all());
    CHECK(sheets.size() == 2 && sheets[0].maps.size() == 2 && sheets[1].maps.size() == 1 && sheets[1].maps[0].map == second);
    const std::vector<TerrainPlan> p = l.decode();
    CHECK(std::abs(lies_at(p[beside], 5, 2) - lies_at(p[first], 5, 12) - 10.0f) < 0.01f);
    CHECK(std::abs(lies_at(p[beside], 5, 2) - lies_at(p[second], 5, 12) - 4.0f) < 0.01f);
    CHECK(p[second].past.cell(5, -7).kind == Kind::Void && p[second].past.cell(5, -1).kind == Kind::Rock);
}

// Two maps that only such a version joins: it says how high they lie from each other.
void a_map_between_two_lands_says_how_high_they_lie() {
    Lands l;
    std::vector<std::string> north = rows_of(12, "............"), south = rows_of(4, "############"), between = rows_of(2, "############");
    append(&north, rows_of(3, "############"));
    append(&south, rows_of(12, "............"));
    const std::size_t upper = l.add(north), lower = l.add(south);
    const std::size_t middle = l.add(between, {{upper, 0, -15}, {lower, 0, 2}});
    const std::vector<TerrainPlan> p = l.decode();
    CHECK(std::abs(lies_at(p[upper], 5, 2) - lies_at(p[lower], 5, 10) - 9.0f) < 0.01f);
    CHECK(std::abs(lies_at(p[middle], 5, 0) - lies_at(p[lower], 5, 10)) < 9.0f && lies_at(p[middle], 5, 0) > lies_at(p[lower], 5, 10));
}

// Threads decode the sheets of a land as they come free: whichever goes first, once those it
// needs are done, all maps lie where they do one after the other. Each map is ready before the
// last sheet is, if that does not lie beside it or move it.
void sheets_may_be_decoded_in_any_order() {
    Lands l;
    std::vector<std::string> north = rows_of(12, "............"), south = rows_of(4, "############"), version = rows_of(8, "############");
    append(&north, rows_of(3, "############"));
    append(&south, rows_of(12, "............"));
    append(&version, rows_of(8, "............"));
    const std::size_t a = l.add(north), b = l.add(south), c = l.add(north), d = l.add(south);
    l.stitch(a, b);
    l.stitch(c, d);
    l.add(version, {{a, 0, -15}});
    l.add(rows_of(3, "############"), {{a, 0, -15}, {d, 0, 3}});  // the only way from one pair to the other
    l.add(version, {{c, 0, -15}});
    const std::vector<TerrainPlan> in_turn = l.decode();

    log2v::LandDecoder decoder(l.all());
    // The one that ties the two together moves what lies on the others, so it waits for all before it.
    CHECK(decoder.sheets() == 5 && decoder.needs(2).size() == 1 && decoder.needs(4).size() == 4);
    std::vector<std::uint8_t> done(decoder.sheets(), 0);
    std::vector<std::size_t> order;
    std::vector<log2v::LandPlan> early(in_turn.size());
    bool sooner = false;
    const auto ready = [&](std::size_t k) { return done[k] == 0 && std::all_of(decoder.needs(k).begin(), decoder.needs(k).end(), [&](std::size_t n) { return done[n] != 0; }); };
    while (order.size() < done.size()) {
        std::size_t k = done.size();
        while (k > 0 && !ready(k - 1)) --k;
        CHECK(k > 0);
        if (k == 0) return;
        decoder.decode(k - 1, log2v::BuildCache{});
        done[k - 1] = 1;
        order.push_back(k - 1);
        for (std::size_t m = 0; m < in_turn.size(); ++m) {
            const std::vector<std::size_t>& needs = decoder.needs_of(m);
            if (early[m].plan.w == 0 && std::all_of(needs.begin(), needs.end(), [&](std::size_t n) { return done[n] != 0; })) early[m] = decoder.plan_of(m);
        }
        sooner = sooner || (order.size() < done.size() && std::any_of(early.begin(), early.end(), [](const log2v::LandPlan& p) { return p.plan.w != 0; }));
    }
    CHECK(sooner);
    CHECK(!std::is_sorted(order.begin(), order.end()));
    const std::vector<log2v::LandPlan> late = decoder.take();
    for (std::size_t m = 0; m < in_turn.size(); ++m) {
        CHECK(late[m].plan.zero == in_turn[m].zero && late[m].plan.land_y == in_turn[m].land_y);
        for (std::size_t i = 0; i < in_turn[m].cells.size(); ++i) CHECK(late[m].plan.cells[i].height == in_turn[m].cells[i].height);
        const TerrainPlan &one = early[m].plan, &other = late[m].plan;
        CHECK(one.zero == other.zero && one.land_x == other.land_x && one.land_y == other.land_y && one.w == other.w);
        const auto same = [](const PlanCell& p, const PlanCell& q) { return p.kind == q.kind && p.height == q.height; };
        CHECK(std::equal(one.cells.begin(), one.cells.end(), other.cells.begin(), other.cells.end(), same));
        CHECK(std::equal(one.past.cells.begin(), one.past.cells.end(), other.past.cells.begin(), other.past.cells.end(), same));
    }
}

// No room is left on the sheet for a map that would lie over another, or whose way back to
// one of them leads elsewhere.
void maps_that_do_not_fit_lie_on_a_sheet_of_their_own() {
    Lands l;
    const std::size_t a = l.add(rows_of(10, "............")), b = l.add(rows_of(8, "........")), c = l.add(rows_of(6, "........"));
    l.beside[a] = {{b, 12, 0}, {c, 12, 4}};
    l.beside[b] = {{a, -12, 0}};
    l.beside[c] = {{a, -12, -4}};
    CHECK(log2v::lay_out(l.all()).size() == 2);
    CHECK(log2v::LandDecoder(l.all()).needs_of(a).size() == 2);  // the one on the other goes on past its edge
    l.beside[a][1].y = 8;                                        // fits on one sheet
    l.beside[c][0].y = -8;
    CHECK(log2v::lay_out(l.all()).size() == 1);
    l.beside[c].push_back({b, 0, -11});
    CHECK(log2v::lay_out(l.all()).size() == 2);
}

// A story has changed one map: a bank lies over the west of the path. All that it did not touch stays
// to the last cell, whatever this map alone would say.
void a_changed_map_stays_but_for_the_change() {
    const PlanMap before = draw(rows_of(24, "............"));
    std::vector<std::string> bank = rows_of(2, "............");
    append(&bank, rows_of(4, "#####......."));
    append(&bank, rows_of(18, "............"));
    const PlanMap after = draw(bank);
    TerrainPlan plan = log2v::decode_terrain_plan(before);
    for (int y = 0; y < 24; ++y) {
        for (int x = 0; x < 12; ++x) plan.cells[plan.index(x, y)].height = 0.25f * static_cast<float>(x);
    }
    plan.zero = 7;
    const TerrainPlan now = log2v::decode_changed(before, plan, after, {{&before, &plan, 0, 24}});
    for (int y = 0; y < 24; ++y) {
        for (int x = 0; x < 12; ++x) {
            if (after.drawn[after.at(x, y)] == before.drawn[before.at(x, y)]) CHECK(std::abs(lies_at(now, x, y) - lies_at(plan, x, y)) < 0.01f);
        }
    }
    CHECK(now.at(1, 3).kind == Kind::Rock && plan.at(1, 3).kind == Kind::Floor);
    CHECK(log2v::decode_changed(before, plan, before, {}).cells == plan.cells);
}

// Ground a story has dug out lies lower than anything did: the map is counted from there then.
void a_change_may_go_below_all_that_was() {
    const PlanMap before = draw(rows_of(30, "............"));
    std::vector<std::string> pit = rows_of(13, "............");
    append(&pit, rows_of(4, "############"));
    append(&pit, rows_of(13, "~~~~~~~~~~~~"));
    TerrainPlan plan = log2v::decode_terrain_plan(before);
    plan.zero = 4;
    const TerrainPlan now = log2v::decode_changed(before, plan, draw(pit), {});
    float lowest = 1e6f;
    for (const PlanCell& c : now.cells) lowest = std::min(lowest, c.height);
    CHECK(lowest > -0.01f);
    CHECK(std::abs(lies_at(now, 5, 1) - 4.0f) < 0.01f && lies_at(now, 5, 20) < 1.5f);
}

// A plateau whose level is known keeps it where this map alone would say another.
void known_ground_stays_where_it_is() {
    std::vector<std::string> rows = rows_of(6, "gggggggggggg");
    append(&rows, rows_of(4, "############"));
    append(&rows, rows_of(6, "............"));
    PlanMap map = draw(rows);
    CHECK(level(log2v::decode_terrain_plan(map), 5, 2) == 4);
    map.known.assign(map.cells.size(), PlanMap::kUnknown);
    for (int x = 0; x < 12; ++x) map.known[map.at(x, 0)] = 30.0f;
    for (int x = 0; x < 12; ++x) map.known[map.at(x, 15)] = 24.0f;
    const TerrainPlan p = log2v::decode_terrain_plan(map);
    CHECK(std::abs(lies_at(p, 5, 2) - 30.0f) < 0.01f && std::abs(lies_at(p, 5, 12) - 24.0f) < 0.01f);
}

// What a map says goes with it where it is laid beside others: which rock only leaves show,
// where a cave is, and where there is open air.
void a_map_is_laid_down_with_all_it_says() {
    const auto on_land = [](const PlanMap& map) { return std::move(decode_lands({{&map, {}}})[0].plan); };
    const PlanMap leaves = draw({"..............", "..............", ".....tttt.....", ".....hhhh.....", ".....hhhh.....", "..............", ".............."});
    const TerrainPlan wood = on_land(leaves);
    CHECK(wood.at(6, 3).height - wood.at(6, 0).height < 0.1f);

    PlanMap mound = draw({
        "................", "................", "....########....", "....########....", "....########....", "....########....", "....########....", "................", "................",
    });
    for (int y = 4; y <= 6; ++y) {
        for (int x = 6; x <= 9; ++x) mound.mouth[mound.at(x, y)] = 3;
    }
    const TerrainPlan cave = on_land(mound);
    CHECK(cave.at(7, 5).terrace - cave.at(7, 7).height >= 4.9f);

    std::vector<std::string> field = rows_of(2, "gggggggggg");
    append(&field, rows_of(4, "##########"));
    append(&field, rows_of(3, "AAAAAAAAAA"));
    const PlanMap open = draw(field);
    const auto over_top = [](const TerrainPlan& p) { return p.at(1, 4).terrace - p.at(1, 0).height; };
    field[6] = field[7] = field[8] = "          ";
    const TerrainPlan by_itself = log2v::decode_terrain_plan(open), unknown = log2v::decode_terrain_plan(draw(field));
    CHECK(std::abs(over_top(by_itself) - over_top(unknown)) > 0.5f);
    CHECK(std::abs(over_top(on_land(open)) - over_top(by_itself)) < 0.05f);
}

// The cells of a map's edge, a letter for the colour of each.
std::vector<log2v::EdgeCell> edge(const std::string& colours) {
    std::vector<log2v::EdgeCell> cells;
    for (const char c : colours) {
        cells.emplace_back();
        cells.back()[c == ' ' ? 0 : static_cast<std::uint8_t>(c)] = 64;
    }
    return cells;
}

// The exits set him down three cells beside where the path goes on over the border.
void a_map_lies_where_its_paint_goes_on() {
    const std::string west = "rrrrrgggggpppppggggggggggrrrr";
    CHECK(log2v::seam_shift(edge(west), edge(west.substr(6)), 6) == 0);
    CHECK(log2v::seam_shift(edge(west), edge(west.substr(6)), 9) == -3);
    CHECK(log2v::seam_shift(edge(west.substr(6)), edge(west), -9) == 3);  // and so from the other side
    CHECK(log2v::seam_shift(edge(west), edge(west.substr(2)), 7) == 0);   // too far off to be that
}

// It stays where the exits have it if that is as good as any, or if two places are.
void a_map_that_fits_nowhere_better_stays() {
    CHECK(log2v::seam_shift(edge("gggggggggggggggggggg"), edge("gggggggggggggggggggg"), 2) == 0);
    CHECK(log2v::seam_shift(edge("gpggpggpggpggpggpggp"), edge("gpggpggpggpggpggpggp"), 1) == 0);
    CHECK(log2v::seam_shift(edge("rrrrrrgggggggggg"), edge("ppppppppsssssssss"), 0) == 0);
    CHECK(log2v::seam_shift(edge("ggp             "), edge("  ggp           "), 0) == 0);  // hardly anything there
}

// The heights of the walls found on a drawn map, '.' where there is none.
// . his floor   g ground he may not enter   (space) no art   k coping over the floor behind it
// b masonry over that   K, B the same, blocked   h a hedge over the floor   H the rest of it
// T the model of a tower
std::vector<std::string> walls(const std::vector<std::string>& rows) {
    const int w = static_cast<int>(rows[0].size()), h = static_cast<int>(rows.size());
    std::vector<log2v::WallCell> cells;
    for (const std::string& row : rows) {
        for (const char c : row) {
            const auto is = [&](const char* of) { return std::string(of).find(c) != std::string::npos; };
            cells.push_back({c != ' ', is(".kbh"), is("kbKBhHT"), is("bB"), c == 'T'});
        }
    }
    std::vector<std::string> found(rows.size(), std::string(static_cast<std::size_t>(w), '.'));
    for (const log2v::WallPart& part : log2v::find_walls(w, h, cells)) {
        char& at = found[static_cast<std::size_t>(part.cell / w)][static_cast<std::size_t>(part.cell % w)];
        CHECK(at == '.');  // each of them once
        at = static_cast<char>('0' + part.height);
    }
    return found;
}
using Walls = std::vector<std::string>;

// The castle's courts (2/39): he walks behind the wall, and only its foot is blocked.
void a_wall_before_ground_he_may_not_enter_stands() {
    CHECK((walls({".....", "kkkkk", "bbbbb", "bbbbb", "BBBBB", "BBBBB", "ggggg"}) == Walls{".....", "44444", "44444", "44444", "44444", "44444", "....."}));
    // The map may end at its foot.
    CHECK((walls({".....", "kkkkk", "bbbbb", "bbbbb", "BBBBB", "BBBBB"}) == Walls{".....", "44444", "44444", "44444", "44444", "44444"}));
}

void a_hedge_a_pillar_or_a_roof_is_no_wall() {
    CHECK((walls({".....", "bbbbb", "bbbbb", "bbbbb", "....."}) == Walls(5, ".....")));  // he walks under all of it
    CHECK((walls({".....", "hhhhh", "hhhhh", "hhhhh", "HHHHH", "HHHHH", "ggggg"}) == Walls(7, ".....")));
    CHECK((walls({".....", ".kkk.", ".bbb.", ".bbb.", ".BBB.", ".BBB.", "ggggg"}) == Walls(7, ".....")));
}

void a_wall_that_runs_away_is_as_high_as_the_one_it_joins() {
    CHECK((walls({"KK......", "KK......", "KK......", "KK......", "KKkkkkkk", "BBbbbbbb", "BBbbbbbb", "BBBBBBBB", "BBBBBBBB", "gggggggg"}) ==
           Walls{"44......", "44......", "44......", "44......", "44444444", "44444444", "44444444", "44444444", "44444444", "........"}));
}

// The last rows of a wall that stands on the map to the north.
void a_wall_cut_off_by_the_map_stands_on_the_one_beside() {
    CHECK((walls({"BBBBB", "BBBBB", "ggggg"}) == Walls(3, ".....")));
    CHECK((walls({"     ", "     ", "     ", "BBBBB", "BBBBB", "ggggg"}) == Walls(6, ".....")));  // with rows past the map
}

// Of a tower in a wall that runs away only the finial is drawn, on the coping: the wall goes
// on below that. The towers at its ends stand before it.
void a_tower_hides_a_bit_of_the_wall_it_stands_in() {
    CHECK((walls({"TT......", "KK......", "KK......", "KK......", "TT......", "KK......", "KK......", "KK......", "TT......", "TTkkkkkk", "TTbbbbbb", "TTbbbbbb",
                  "TTBBBBBB", "TTBBBBBB", "TTgggggg", "gggggggg"}) ==
           Walls{"........", "44......", "44......", "44......", "44......", "44......", "44......", "44......", "44......", "..444444", "..444444", "..444444",
                 "..444444", "..444444", "........", "........"}));
}

void any_map_keeps_the_invariants() {
    std::mt19937 dice(20261221);
    const std::string kinds = "......bggg####DLro~ Ffwwv==pttS";
    for (int round = 0; round < 300; ++round) {
        // Blobs, not noise: each cell mostly repeats a neighbour.
        const int w = 6 + static_cast<int>(dice() % 30), h = 6 + static_cast<int>(dice() % 30);
        std::vector<std::string> rows(static_cast<std::size_t>(h), std::string(static_cast<std::size_t>(w), '.'));
        for (std::size_t y = 0; y < rows.size(); ++y) {
            for (std::size_t x = 0; x < rows[y].size(); ++x) {
                const unsigned roll = dice() % 100;
                rows[y][x] = roll < 44 && x > 0 ? rows[y][x - 1]
                             : roll < 88 && y > 0 ? rows[y - 1][x]
                                                  : kinds[dice() % kinds.size()];
            }
        }
        PlanMap m = draw(rows);
        if (round % 2 == 0) add_blast_map(&m);
        if (round % 3 == 0) log2v::close_ringed_tops(&m);
        if (round % 3 == 1) log2v::join_pools(&m);
        if (round % 5 == 0) {
            log2v::PlanBridge b = box(m, w / 4, h / 4, w / 2, h / 2);
            b.east_west = round % 2 == 0;
            log2v::open_bridges(&m, {b});
            log2v::open_bridges(&m, log2v::find_painted_decks(m));
        }
        const TerrainPlan p = log2v::decode_terrain_plan(m);
        check_invariants(m, p);
        const TerrainPlan again = log2v::decode_terrain_plan(m);
        CHECK(std::equal(p.cells.begin(), p.cells.end(), again.cells.begin(), [](const PlanCell& a, const PlanCell& b) {
            return a.kind == b.kind && a.level == b.level && a.ramp == b.ramp && a.crest == b.crest && a.sheer == b.sheer;
        }));
    }
}

}  // namespace

int main() {
    cached_sheets_follow_the_input_map();
    a_full_cache_lets_go_of_what_was_not_read_for_longest();
    a_cliff_stands_upright_where_it_stops_him();
    he_walks_to_the_brink_of_a_cliff_he_never_sees_from_below();
    tops_no_map_shows_are_level_with_each_other();
    a_basin_lies_as_deep_as_its_wall_is_tall();
    a_spur_climbs_to_its_stones_and_falls_off_to_the_field();
    a_cliff_in_a_pool_stands_at_the_waters_edge();
    only_stones_hide_the_foot_of_a_cliff();
    stones_say_which_side_of_a_wall_is_the_higher();
    a_short_side_is_no_taller_than_its_rows();
    a_model_stands_on_the_ground_before_it();
    a_gate_stands_on_the_path_that_goes_on_behind_it();
    a_plateau_is_level();
    rock_that_runs_off_the_map_goes_down_with_its_rows();
    columns_off_the_map_agree_how_low_they_end();
    a_wall_cut_off_by_the_map_rises_out_of_reach();
    a_boulder_at_the_maps_edge_is_no_cliff();
    flat_rock_stands_out_of_the_ground();
    rock_below_a_floor_does_not_hide_him();
    a_path_behind_a_fall_lies_before_an_upright_wall();
    a_plateau_stands_where_it_stops_the_walker();
    a_mesas_top_stands_on_its_own_cells();
    a_plateaus_last_columns_are_as_high_as_it_is();
    a_top_does_not_spread_over_rock_that_rises_from_it();
    a_closed_ring_is_a_mesa_and_a_pass_is_not();
    stones_all_over_a_patch_are_no_edge();
    a_rim_parts_a_mesa_from_the_plateau_it_stands_on();
    an_outcrop_against_a_wall_keeps_its_own_height();
    boulders_on_a_brink_are_no_outcrop();
    an_object_on_a_cliff_stands_on_its_rock();
    a_strip_cut_off_by_the_map_is_no_spire();
    a_cliff_cut_off_by_the_map_stands_in_the_sea_beside_it();
    crowns_drawn_as_ground_are_a_forest_further_down();
    a_wood_stands_behind_the_plateau_that_hides_its_trunks();
    stones_beside_a_wood_are_the_edge_of_the_ground_past_them();
    ground_under_a_wood_goes_evenly_from_one_level_to_the_next();
    two_floors_meet_on_the_ramp_beside_their_cliff();
    a_bay_in_a_mesas_edge_is_no_step();
    a_plateaus_narrow_rim_belongs_to_the_floor_behind_it();
    light_says_which_way_a_side_wall_faces();
    a_blast_map_says_nothing_along_a_straight_wall();
    a_blast_up_a_slanting_wall_outranks_the_light();
    a_side_wall_goes_up_to_the_floor_above_it_and_no_higher();
    an_object_stands_on_the_ground_round_it();
    a_ford_lies_level_with_its_pool();
    a_wet_edge_of_a_plateau_stays_up();
    a_pool_goes_on_under_the_leaves_over_it();
    water_lies_below_its_lowest_shore();
    stones_across_a_floor_are_a_low_kerb();
    a_pool_goes_on_across_a_corner();
    a_bridge_spans_the_river_it_crosses();
    a_bridge_is_as_high_as_its_front_is_tall();
    the_banks_under_a_bridge_are_no_beach();
    the_ends_of_a_bridge_are_level_on_sloping_ground();
    a_bridge_that_does_not_fit_is_dropped_alone();
    painted_planks_lie_over_the_pool();
    the_end_of_a_cliff_is_no_higher_than_its_brink();
    a_house_before_a_cliff_does_not_make_it_taller();
    a_ledge_keeps_its_place_on_a_floor_laid_level();
    a_road_goes_on_under_its_rail();
    a_ledge_climbs_along_a_cliff_from_corner_to_corner();
    rock_goes_on_over_a_hole_in_it();
    a_mountain_goes_on_over_the_way_behind_a_mouth();
    the_way_under_an_arch_goes_over_to_the_ground_behind_it();
    a_mound_is_taller_than_the_cave_in_it();
    the_ground_before_a_cave_is_level_with_the_way_there();
    the_open_side_of_a_field_is_one_cliff();
    rock_that_stands_over_the_ground_stays_at_the_edge_of_a_field();
    a_map_lies_where_its_paint_goes_on();
    a_map_that_fits_nowhere_better_stays();
    a_cliff_over_three_maps_is_one();
    another_version_of_a_place_meets_the_maps_beside_it();
    a_map_between_two_lands_says_how_high_they_lie();
    sheets_may_be_decoded_in_any_order();
    maps_that_do_not_fit_lie_on_a_sheet_of_their_own();
    a_changed_map_stays_but_for_the_change();
    a_change_may_go_below_all_that_was();
    known_ground_stays_where_it_is();
    a_cliff_stands_on_the_slope_under_a_wood();
    rock_that_only_leaves_show_stays_in_the_ground();
    a_cliff_runs_out_where_its_plateau_ends();
    the_end_of_a_cliff_is_no_horn();
    a_top_is_laid_over_the_rock_it_hides();
    the_stones_on_one_side_of_rock_are_the_edge_of_that_side();
    a_tall_face_is_as_tall_as_it_is_painted();
    rock_along_a_valley_is_no_tall_face();
    a_mesas_front_is_rock_from_corner_to_corner();
    a_hillside_tells_its_side_past_the_lit_brink();
    a_narrow_wall_tells_its_side_beside_him();
    two_halves_of_a_meadow_are_one_field();
    a_meadow_down_a_steep_path_lies_deeper();
    a_strip_that_only_leans_lies_flat();
    a_lawn_in_a_cliff_keeps_its_share();
    the_wider_cliff_says_how_high_a_lawn_lies();
    a_cliff_keeps_two_fields_apart();
    a_small_patch_lies_level_with_the_floor();
    two_stones_are_no_plateau();
    a_map_is_laid_down_with_all_it_says();
    a_wall_before_ground_he_may_not_enter_stands();
    a_hedge_a_pillar_or_a_roof_is_no_wall();
    a_wall_that_runs_away_is_as_high_as_the_one_it_joins();
    a_wall_cut_off_by_the_map_stands_on_the_one_beside();
    a_tower_hides_a_bit_of_the_wall_it_stands_in();
    any_map_keeps_the_invariants();
    test_ground();
    test_rock();
    if (failures == 0) std::puts("terrain_plan_test: ok");
    return failures == 0 ? 0 : 1;
}
