#include "voxel/CaveRock.h"

#include <algorithm>
#include <cmath>
#include <queue>

namespace log2v {
namespace {

constexpr int kDepth = 3;  // tiles of rock beyond the floor, or behind a wall

std::uint32_t scramble(int x, int y, std::uint32_t salt) {
    std::uint32_t n = static_cast<std::uint32_t>(x) * 0x9E3779B1u ^ static_cast<std::uint32_t>(y) * 0x85EBCA77u ^ salt * 0xC2B2AE3Du;
    n = (n ^ (n >> 15u)) * 0x2C1B3C6Du;
    n = (n ^ (n >> 12u)) * 0x297A2D39u;
    return n ^ (n >> 15u);
}
float chance(int x, int y, std::uint32_t salt) { return static_cast<float>(scramble(x, y, salt) & 0xFFFFu) / 65535.0f; }

// Smooth noise in 0..1, about `size` px from one swell to the next.
float swell(int px, int pz, float size, std::uint32_t salt) {
    const float fx = static_cast<float>(px) / size, fz = static_cast<float>(pz) / size;
    const int ix = static_cast<int>(std::floor(fx)), iz = static_cast<int>(std::floor(fz));
    const auto ease = [](float t) { return t * t * (3.0f - 2.0f * t); };
    const float tx = ease(fx - static_cast<float>(ix)), tz = ease(fz - static_cast<float>(iz));
    const float a = chance(ix, iz, salt) * (1.0f - tx) + chance(ix + 1, iz, salt) * tx;
    const float b = chance(ix, iz + 1, salt) * (1.0f - tx) + chance(ix + 1, iz + 1, salt) * tx;
    return a * (1.0f - tz) + b * tz;
}

// Boulders of about `size` px beside each other: 1 on the back of one, 0 in the gaps.
float boulder(int px, int pz, float size, std::uint32_t salt) {
    const float fx = static_cast<float>(px) / size, fz = static_cast<float>(pz) / size;
    const int ix = static_cast<int>(std::floor(fx)), iz = static_cast<int>(std::floor(fz));
    float round = 0.0f;
    for (int z = iz - 1; z <= iz + 1; ++z) {
        for (int x = ix - 1; x <= ix + 1; ++x) {
            const float cx = static_cast<float>(x) + 0.2f + 0.6f * chance(x, z, salt), cz = static_cast<float>(z) + 0.2f + 0.6f * chance(x, z, salt + 1u);
            const float wide = 0.55f + 0.35f * chance(x, z, salt + 2u);
            const float d2 = ((fx - cx) * (fx - cx) + (fz - cz) * (fz - cz)) / (wide * wide);
            if (d2 < 1.0f) round = std::max(round, std::sqrt(1.0f - d2) * (0.6f + 0.4f * chance(x, z, salt + 3u)));
        }
    }
    return round;
}

}  // namespace

CaveRock::CaveRock(const CaveGrid& cave) : cave_(cave), tall_(cave.cells.size(), -1.0f) { come_down(); }

// The rock comes down from the walls along the sides, faster in front, where at least a rim of
// boulders is left.
void CaveRock::come_down() {
    constexpr float kSide = 0.9f, kFront = 3.0f, kTallestSide = 11.0f, kLow = 1.3f;  // tiles, a tile
    std::vector<std::uint8_t> rock(tall_.size(), 0);  // 1: beside the floor or behind a wall, 2: in front of the floor
    std::vector<std::int16_t> level(tall_.size(), 0);  // of the floor nearest to it
    for (int y = 0; y < cave_.h; ++y) {
        for (int x = 0; x < cave_.w; ++x) {
            const CaveCell c = cave_.cells[cave_.at(x, y)];
            if (c != CaveCell::Void) continue;
            bool near = false, north = false, south = false;
            int nearest = 2 * kDepth * kDepth + 1;
            for (int dy = -kDepth; dy <= kDepth; ++dy) {
                for (int dx = -kDepth; dx <= kDepth; ++dx) {
                    if (!cave_.inside(x + dx, y + dy)) continue;
                    const CaveCell beside = cave_.cells[cave_.at(x + dx, y + dy)];
                    if (beside != CaveCell::Floor && beside != CaveCell::Wall) continue;
                    near = true;
                    north = north || (dy < 0 && beside == CaveCell::Floor);
                    south = south || dy > 0;
                    // A ledge further off is no reason to hide the water at its foot.
                    const int away = dx * dx + dy * dy;
                    if (beside != CaveCell::Floor || away > nearest) continue;
                    const std::int16_t top = cave_.top[cave_.at(x + dx, y + dy)];
                    std::int16_t& own = level[cave_.at(x, y)];
                    own = away < nearest ? top : std::max(own, top);
                    nearest = away;
                }
            }
            rock[cave_.at(x, y)] = !near ? 0 : north && !south ? 2 : 1;
        }
    }
    using Item = std::pair<float, std::size_t>;
    std::priority_queue<Item> open;
    for (std::size_t i = 0; i < tall_.size(); ++i) {
        if (rock[i] != 0) tall_[i] = kLow + static_cast<float>(level[i]);
        if (cave_.cells[i] != CaveCell::Wall) continue;
        tall_[i] = cave_.top[i];
        open.push({std::min(tall_[i], kTallestSide), i});
    }
    // Behind a wall it is as tall as that, or the wall would be a blade.
    for (int y = 0; y < cave_.h; ++y) {
        for (int x = 0; x < cave_.w; ++x) {
            if (cave_.cells[cave_.at(x, y)] != CaveCell::Wall) continue;
            for (int back = 1; back < kDepth && y - back >= 0; ++back) {
                const std::size_t to = cave_.at(x, y - back);
                if (rock[to] == 0) break;
                tall_[to] = std::max(tall_[to], static_cast<float>(cave_.top[cave_.at(x, y)]) - 0.4f * static_cast<float>(back));
            }
        }
    }
    while (!open.empty()) {
        const auto [h, i] = open.top();
        open.pop();
        if (cave_.cells[i] != CaveCell::Wall && h < tall_[i]) continue;
        const int x = static_cast<int>(i) % cave_.w, y = static_cast<int>(i) / cave_.w;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (!cave_.inside(x + dx, y + dy)) continue;
                const std::size_t to = cave_.at(x + dx, y + dy);
                const float next = h - (rock[to] == 2 ? kFront : kSide);
                if (rock[to] == 0 || next <= tall_[to]) continue;
                tall_[to] = next;
                open.push({next, to});
            }
        }
    }
}

float CaveRock::tall_at(int x, int y) const {
    if (!cave_.inside(x, y)) return 0.0f;
    // It leans on a wall over the full height of that, and rises from the floor.
    const std::size_t i = cave_.at(x, y);
    return std::max(cave_.cells[i] == CaveCell::Void ? tall_[i] : static_cast<float>(cave_.top[i]), 0.0f);
}

float CaveRock::height(int px, int pz) const {
    // Between the middles of four cells.
    const int x = (px + 4) / 8 - 1, z = (pz + 4) / 8 - 1;
    const float tx = (static_cast<float>(px - x * 8) - 3.5f) / 8.0f, tz = (static_cast<float>(pz - z * 8) - 3.5f) / 8.0f;
    const float even = (tall_at(x, z) * (1.0f - tx) + tall_at(x + 1, z) * tx) * (1.0f - tz) + (tall_at(x, z + 1) * (1.0f - tx) + tall_at(x + 1, z + 1) * tx) * tz;
    const int mx = px + cave_.x0 * 8, mz = pz + cave_.y0 * 8;
    const float big = boulder(mx, mz, 17.0f, 5u), small = boulder(mx, mz, 8.0f, 11u);
    // Low down each boulder is one of its own; a mountainside only has them on it.
    const float rough = 0.42f + 0.62f * big + 0.18f * small + 0.3f * (swell(mx, mz, 23.0f, 17u) - 0.5f);
    const float share = std::clamp((8.0f * even - 16.0f) / 40.0f, 0.0f, 1.0f);
    const float low = 8.0f * even * rough, tall = 8.0f * even * (0.86f + 0.2f * swell(mx, mz, 31.0f, 23u)) + 11.0f * big - 6.0f;
    return std::max(low + (tall - low) * share + 3.0f * small, 2.0f);
}

float CaveRock::set_back(int x, int y, int px) const {
    constexpr int kStep = 2;  // tiles from one column to the next that are one wall
    const auto edge = [&](int cx) -> float {
        for (int d = 0; d <= kStep; ++d) {
            for (const int cy : {y + d, y - d}) {
                if (cave_.inside(cx, cy) && cave_.cells[cave_.at(cx, cy)] == CaveCell::Wall) return static_cast<float>(cy);
            }
        }
        return static_cast<float>(y);
    };
    const float along = (static_cast<float>(px) + 0.5f) / 8.0f - 0.5f;
    const float line = along < 0.0f ? edge(x) + (edge(x - 1) - edge(x)) * -along : edge(x) + (edge(x + 1) - edge(x)) * along;
    const int mx = px + (x + cave_.x0) * 8;
    const float buttress = 5.0f * swell(mx, 0, 21.0f, 29u) + 2.5f * swell(mx, 0, 7.0f, 31u);
    return std::clamp((static_cast<float>(y) - line) * 8.0f + buttress, 0.0f, 6.0f);
}

float cave_light(float up, float chasm) {
    if (up < 0.0f && chasm > 0.0f) return std::max(0.0f, 1.0f + up / chasm) * std::max(0.0f, 1.0f + up / chasm);
    constexpr float kLit = 28.0f, kLost = 150.0f, kLeast = 0.16f;  // px, and the share left up there
    const float t = std::clamp((up - kLit) / (kLost - kLit), 0.0f, 1.0f);
    return 1.0f - (1.0f - kLeast) * t * t * (3.0f - 2.0f * t);
}

}  // namespace log2v
