// Rock grown for the walls no picture shows, from pictures drawn here.
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "voxel/RockTexture.h"

namespace {

using log2v::RockSource;
using log2v::RockTexture;

int failures = 0;

#define CHECK(condition)                                                          \
    do {                                                                          \
        if (!(condition)) {                                                       \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition);  \
            ++failures;                                                           \
        }                                                                         \
    } while (false)

constexpr int kPaints = 8;  // greys, dark to light; one more is no rock

struct Picture {
    RockSource source;
    std::vector<std::uint8_t> paint;
};

// Rolling stones: smooth from pixel to pixel, no two places alike.
Picture draw_rock(int w, int h) {
    Picture p;
    p.source.w = w;
    p.source.h = h;
    p.source.rock.assign(static_cast<std::size_t>(w * h), ~0ull);
    p.source.stone = p.source.rock;
    for (int k = 0; k < kPaints; ++k) p.source.light.push_back(static_cast<std::uint8_t>(90 + 20 * k));
    p.source.light.push_back(255);
    p.paint.assign(static_cast<std::size_t>(w * h * 64), 0);
    for (int y = 0; y < h * 8; ++y) {
        for (int x = 0; x < w * 8; ++x) {
            const int wave = std::abs((x * 3 + y * y / 40) % 32 - 16) + std::abs((y * 2 + x * x / 90) % 28 - 14);
            p.paint[static_cast<std::size_t>(y * w * 8 + x)] = static_cast<std::uint8_t>(1 + std::min(kPaints - 1, wave * kPaints / 31));
        }
    }
    return p;
}
RockTexture grow(Picture& p, bool any = false) {
    p.source.paint = &p.paint;
    return grow_rock_texture(p.source, any);
}

// The mean step in light from each pixel to the next, across the texture's own edges and inside it.
struct Steps {
    double edge = 0.0, inside = 0.0;
};
Steps steps(const RockTexture& t, const std::vector<std::uint8_t>& light, bool along_x) {
    std::array<double, 2> sum{}, count{};
    for (int y = 0; y < t.h; ++y) {
        for (int x = 0; x < t.w; ++x) {
            const int nx = along_x ? (x + 1) % t.w : x, ny = along_x ? y : (y + 1) % t.h;
            const auto at = [&](int px, int py) { return static_cast<int>(light[t.paint[static_cast<std::size_t>(py * t.w + px)] - 1u]); };
            const std::size_t edge = along_x ? nx == 0 : ny == 0;
            sum[edge] += std::abs(at(x, y) - at(nx, ny));
            count[edge] += 1.0;
        }
    }
    return {sum[1] / count[1], sum[0] / count[0]};
}

void it_goes_on_over_its_own_edges() {
    Picture p = draw_rock(30, 20);
    const RockTexture t = grow(p);
    CHECK(t.w >= 200 && t.h >= 120);
    CHECK(t.paint.size() == static_cast<std::size_t>(t.w * t.h));
    CHECK(std::all_of(t.paint.begin(), t.paint.end(), [](std::uint8_t v) { return v >= 1 && v <= kPaints; }));
    if (t.empty()) return;
    for (const bool along_x : {true, false}) {
        const Steps s = steps(t, p.source.light, along_x);
        CHECK(s.edge < 2.0 * s.inside + 1.0);
    }
}

void the_same_picture_gives_the_same_rock() {
    Picture a = draw_rock(30, 20), b = draw_rock(30, 20);
    CHECK(grow(a).paint == grow(b).paint);
}

void what_is_no_rock_is_left_out() {
    Picture p = draw_rock(30, 20);
    // A door in the middle, masked; and moss that is part of the cliff, too much of it for a piece.
    for (int y = 0; y < p.source.h * 8; ++y) {
        for (int x = 0; x < p.source.w * 8; ++x) {
            const bool door = x >= 96 && x < 144 && y >= 40 && y < 120, moss = x < 48;
            if (door || moss) p.paint[static_cast<std::size_t>(y * p.source.w * 8 + x)] = kPaints + 1;
        }
    }
    p.source.light.back() = 160;  // as light as rock, so it would fit in
    for (int c = 0; c < p.source.w * p.source.h; ++c) {
        const int x = c % p.source.w, y = c / p.source.w;
        if (x >= 12 && x < 18 && y >= 5 && y < 15) p.source.rock[static_cast<std::size_t>(c)] = 0;
        if (x < 6) p.source.stone[static_cast<std::size_t>(c)] = 0;
    }
    const RockTexture t = grow(p);
    CHECK(!t.empty());
    // One pixel in sixteen of a piece may be moss.
    CHECK(std::count(t.paint.begin(), t.paint.end(), static_cast<std::uint8_t>(kPaints + 1)) * 16 <= static_cast<std::ptrdiff_t>(t.paint.size()));
}

// Of the pieces at hand those are laid that go on from what lies there.
void its_pieces_fit_together() {
    Picture p = draw_rock(30, 20);
    const RockTexture t = grow(p), picture{p.source.w * 8, p.source.h * 8, p.paint};
    double rough = 0.0;
    for (const bool along_x : {true, false}) rough += steps(t, p.source.light, along_x).inside / steps(picture, p.source.light, along_x).inside;
    CHECK(rough < 1.9);  // no rougher than the picture; pieces laid at random make it 2.08
}

void a_few_tiles_again_and_again_are_too_little() {
    // The game draws a small cliff with the same two tiles.
    Picture p = draw_rock(30, 20);
    for (int y = 0; y < p.source.h * 8; ++y) {
        for (int x = 0; x < p.source.w * 8; ++x) p.paint[static_cast<std::size_t>(y * p.source.w * 8 + x)] = p.paint[static_cast<std::size_t>(y % 8 * p.source.w * 8 + x % 16)];
    }
    CHECK(grow(p).empty());
    CHECK(!grow(p, true).empty());
    Picture small = draw_rock(1, 1);
    CHECK(grow(small, true).empty());
}

void rock_in_the_shade_is_passed_over() {
    // The left half is the dark side of a cliff, painted as richly as the other.
    Picture p = draw_rock(40, 20);
    for (int k = 0; k < kPaints; ++k) p.source.light.push_back(static_cast<std::uint8_t>(20 + 8 * k));
    for (int y = 0; y < p.source.h * 8; ++y) {
        for (int x = 0; x < p.source.w * 4; ++x) p.paint[static_cast<std::size_t>(y * p.source.w * 8 + x)] += kPaints + 1;
    }
    const RockTexture t = grow(p);
    CHECK(!t.empty());
    CHECK(std::count_if(t.paint.begin(), t.paint.end(), [](std::uint8_t v) { return v > kPaints + 1; }) * 10 < static_cast<std::ptrdiff_t>(t.paint.size()));
}

}  // namespace

int main() {
    it_goes_on_over_its_own_edges();
    the_same_picture_gives_the_same_rock();
    what_is_no_rock_is_left_out();
    its_pieces_fit_together();
    a_few_tiles_again_and_again_are_too_little();
    rock_in_the_shade_is_passed_over();
    if (failures == 0) std::puts("rock_texture_test: ok");
    return failures == 0 ? 0 : 1;
}
