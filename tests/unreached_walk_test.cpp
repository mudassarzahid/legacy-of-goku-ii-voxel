// The walk map of the running game: what it opens beside the way he goes is a way, what lies shut in is none.
#include "scene/UnreachedWalk.h"

#include <cstdio>

namespace {

using log2v::kWalkBytes;
using log2v::kWalkCells;
using Map = std::array<std::uint8_t, kWalkBytes>;

int failures = 0;
#define CHECK(condition)                                                          \
    do {                                                                          \
        if (!(condition)) {                                                       \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition);  \
            ++failures;                                                           \
        }                                                                         \
    } while (false)

void open_cells(Map* map, int x0, int y0, int x1, int y1) {
    for (int y = y0; y <= y1; ++y) {
        for (int x = x0; x <= x1; ++x) (*map)[static_cast<std::size_t>((y * kWalkCells + x) / 8)] |= static_cast<std::uint8_t>(1u << (x % 8));
    }
}
bool is_open(const Map& map, int x, int y) { return (map[static_cast<std::size_t>((y * kWalkCells + x) / 8)] >> (x % 8) & 1u) != 0; }

}  // namespace

int main() {
    Map rom{};
    open_cells(&rom, 10, 20, 40, 30);  // a room's floor
    Map walk = rom;
    open_cells(&walk, 18, 15, 19, 15);  // in the wall over it
    open_cells(&walk, 18, 17, 19, 17);
    open_cells(&walk, 30, 17, 31, 19);  // a door that a story opened, down to the floor
    open_cells(&walk, 255, 0, 255, 0);  // at the map's very edge
    log2v::shut_unreached(rom, &walk);
    CHECK(!is_open(walk, 18, 15) && !is_open(walk, 19, 17) && !is_open(walk, 255, 0));
    CHECK(is_open(walk, 30, 17) && is_open(walk, 31, 19) && is_open(walk, 10, 20) && is_open(walk, 40, 30));
    Map again = rom;
    log2v::shut_unreached(rom, &again);
    CHECK(again == rom);
    if (failures == 0) std::puts("unreached_walk_test: ok");
    return failures != 0;
}
