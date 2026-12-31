// The rock round a cave: it closes the hollow, tall behind, down along the sides, low in front.
#include "voxel/CaveRock.h"

#include <cstdio>
#include <string>
#include <utility>
#include <vector>

using namespace log2v;

namespace {

int failures = 0;

#define CHECK(condition)                                                         \
    do {                                                                         \
        if (!(condition)) {                                                      \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
            ++failures;                                                          \
        }                                                                        \
    } while (false)

// `W` a wall of 12 tiles, `w` one of 6, `.` floor, `2` floor two tiles up, `l` a ledge six up, `x` the way out.
CaveGrid draw(const std::vector<std::string>& rows) {
    CaveGrid cave;
    cave.h = static_cast<int>(rows.size());
    cave.w = static_cast<int>(rows[0].size());
    for (const std::string& row : rows) {
        for (const char c : row) {
            cave.cells.push_back(c == 'W' || c == 'w' ? CaveCell::Wall : c == '.' || c == '2' || c == 'l' ? CaveCell::Floor : c == 'x' ? CaveCell::Clear : CaveCell::Void);
            cave.top.push_back(static_cast<std::int16_t>(c == 'W' ? 12 : c == 'w' ? 6 : c == '.' ? 0 : c == '2' ? 2 : c == 'l' ? 6 : -1));
        }
    }
    return cave;
}

const std::vector<std::string> kCave = {
    "                    ",
    "                    ",
    "                    ",
    "     WWWWWWWWWW     ",
    "     ..........     ",
    "     ..........     ",
    "     ..........     ",
    "     ..........     ",
    "     ..........     ",
    "     ..........     ",
    "     ..........     ",
    "     ..........     ",
    "     ..........     ",
    "     ....xx        ",
    "         xx         ",
    "         xx         ",
    "                    ",
};

float middle(const CaveRock& rock, int x, int y) { return rock.height(x * 8 + 4, y * 8 + 4); }

void closes_the_hollow() {
    std::vector<std::string> rows = kCave;
    for (std::string& row : rows) row.resize(20, ' ');
    const CaveGrid cave = draw(rows);
    const CaveRock rock(cave);
    bool closed = true, open = true;
    for (int y = 1; y + 1 < cave.h; ++y) {
        for (int x = 1; x + 1 < cave.w; ++x) {
            const CaveCell c = cave.cells[cave.at(x, y)];
            if (c == CaveCell::Clear || c == CaveCell::Floor || c == CaveCell::Wall) open = open && !rock.stands(x, y);
            if (c != CaveCell::Floor) continue;
            for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
                if (cave.cells[cave.at(x + dx, y + dy)] == CaveCell::Void) closed = closed && rock.stands(x + dx, y + dy);
            }
        }
    }
    CHECK(closed);
    CHECK(open);
    CHECK(!rock.stands(0, 8));  // far from the floor there is nothing
}

void comes_down_to_the_front() {
    std::vector<std::string> rows = kCave;
    for (std::string& row : rows) row.resize(20, ' ');
    const CaveGrid cave = draw(rows);
    const CaveRock rock(cave);
    const float behind = middle(rock, 9, 2), beside_wall = middle(rock, 3, 4), beside_middle = middle(rock, 3, 9), front = middle(rock, 6, 15);
    CHECK(behind > 70.0f);
    CHECK(beside_wall > beside_middle + 10.0f);
    CHECK(beside_middle > front);
    CHECK(front >= 2.0f && front < 24.0f);
}

void rises_from_raised_ground() {
    std::vector<std::string> flat(9, std::string(12, ' ')), raised = flat;
    for (int y = 3; y < 6; ++y) {
        for (std::size_t x = 3; x < 9; ++x) {
            flat[static_cast<std::size_t>(y)][x] = '.';
            raised[static_cast<std::size_t>(y)][x] = '2';
        }
    }
    const CaveGrid low = draw(flat), high = draw(raised);
    const CaveRock a(low), b(high);
    CHECK(middle(b, 5, 6) > middle(a, 5, 6) + 8.0f);
}

// Water at the foot of a ledge: the rock before it is a rim to the water, not as high as the ledge.
void leaves_the_water_open() {
    const CaveGrid cave = draw({"            ", "            ", "   llllll   ", "   llllll   ", "   ......   ", "   ......   ", "            ", "            ", "            "});
    const CaveRock rock(cave);
    CHECK(middle(rock, 5, 6) < 24.0f);
    CHECK(middle(rock, 1, 2) > 32.0f);  // beside the ledge it closes the hollow all the same
}

void walls_run_smoothly() {
    const CaveGrid cave = draw({"        ", "    www ", " www... ", " ...... ", "        "});
    const CaveRock rock(cave);
    // Where the wall steps back a tile its front goes there in a slant, never past the step.
    bool inside = true;
    for (int x = 1; x < 7; ++x) {
        for (int px = 0; px < 8; ++px) {
            const float back = rock.set_back(x, x < 4 ? 2 : 1, px);
            inside = inside && back >= 0.0f && back <= 6.0f;
        }
    }
    CHECK(inside);
    CHECK(rock.set_back(3, 2, 7) > rock.set_back(1, 2, 0));
}

void light_is_lost_above() {
    CHECK(cave_light(0.0f) == 1.0f);
    CHECK(cave_light(80.0f) < 0.8f && cave_light(80.0f) > cave_light(120.0f));
    CHECK(cave_light(400.0f) > 0.0f);
    CHECK(cave_light(-30.0f) == 1.0f);  // the rim of a front wall, over no chasm
    CHECK(cave_light(-30.0f, 72.0f) < 0.5f && cave_light(-72.0f, 72.0f) == 0.0f && cave_light(0.0f, 72.0f) == 1.0f);
}

}  // namespace

int main() {
    closes_the_hollow();
    comes_down_to_the_front();
    rises_from_raised_ground();
    leaves_the_water_open();
    walls_run_smoothly();
    light_is_lost_above();
    if (failures == 0) std::printf("cave_rock_test: ok\n");
    return failures == 0 ? 0 : 1;
}
