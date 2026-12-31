// The view past a stitched map's edge (render/EdgeFollow) against the game's camera.
#include <algorithm>
#include <cmath>
#include <cstdio>

#include "render/EdgeFollow.h"

using log2v::EdgeFollow;

namespace {

int failures = 0;

#define CHECK(condition)                                                         \
    do {                                                                         \
        if (!(condition)) {                                                      \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
            ++failures;                                                          \
        }                                                                        \
    } while (false)

constexpr float kHold = 112.0f, kWalk = 1.25f;

// A walk over a map 600 px wide with another stitched to its west; the game's camera eases and stops.
struct Walk {
    EdgeFollow follow;
    float place = 300.0f, free = 188.0f, view = 188.0f;
    float greatest = 0, before = 0;

    void step(float by, bool stitched = true) {
        place += by;
        free += (place - kHold - free) * EdgeFollow::kShare;
        free = std::clamp(free, 0.0f, 360.0f);
        const float now = free + follow.follow({free, 360.0f, place, stitched, false}, kHold, 1);
        greatest = std::max(greatest, std::abs(now - view - before));
        before = now - view;
        view = now;
    }
};

void goes_on_past_the_edge_and_back_without_a_jerk() {
    Walk w;
    for (int i = 0; i < 230; ++i) w.step(-kWalk);
    CHECK(w.free == 0 && w.view < -60);
    const float ahead = kWalk / EdgeFollow::kShare - kWalk;
    CHECK(std::abs(w.place - w.view - kHold + ahead) < 0.1f);  // as far ahead of it as anywhere
    for (int i = 0; i < 230; ++i) w.step(kWalk);
    CHECK(std::abs(w.view - w.free) < 1.0f);
    CHECK(w.greatest < 0.25f);  // px a frame a frame
}

void stops_where_no_map_is_stitched() {
    Walk w;
    for (int i = 0; i < 230; ++i) w.step(-kWalk, false);
    CHECK(w.view == 0);
}

void takes_its_place_at_once_after_a_pause() {
    EdgeFollow f;
    CHECK(f.follow({0, 360, 40, true, false}, kHold, 1000) == -72);
}

void goes_on_over_a_seam() {
    EdgeFollow f;
    f.cross(390.0f, 360.0f);  // the view stood 30 px past where the new map's camera stops
    const float shift = f.follow({360, 360, 502, false, true}, kHold, 1);
    CHECK(std::abs(shift - 30.0f) < 0.1f);
}

}  // namespace

int main() {
    goes_on_past_the_edge_and_back_without_a_jerk();
    stops_where_no_map_is_stitched();
    takes_its_place_at_once_after_a_pause();
    goes_on_over_a_seam();
    std::printf("edge_follow_test: %s\n", failures ? "FAILED" : "ok");
    return failures ? 1 : 0;
}
