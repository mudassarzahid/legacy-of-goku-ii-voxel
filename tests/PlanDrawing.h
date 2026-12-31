// Maps small enough to draw, for the tests of the terrain decoder.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>
#include <utility>
#include <vector>

#include "voxel/TerrainPlan.h"

namespace drawn {

using log2v::PlanCell;
using log2v::PlanMap;
using log2v::TerrainPlan;
using Kind = PlanCell::Kind;

inline int failures = 0;

#define CHECK(condition)                                                          \
    do {                                                                          \
        if (!(condition)) {                                                       \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition);  \
            ++failures;                                                           \
        }                                                                         \
    } while (false)

// . open   , open with rim stones   b open under a taller top   f open, water falling before it   w a ford
// g ground   r ground with rim stones   o object   ~ water   v leaves over water   (space) no art
// t trees   S the crowns of a forest further down, 12 tall
// = open, art that covers a pool   p a post in it   A no art inside the map: open air
// h rock only leaves show   c rock that a taller top before it is painted over
// # rock   R rock with rim stones   D rock in shade   L rock in light   F rock water falls down
inline PlanMap draw(const std::vector<std::string>& rows) {
    PlanMap m;
    m.resize(static_cast<int>(rows[0].size()), static_cast<int>(rows.size()));
    for (int y = 0; y < m.h; ++y) {
        for (int x = 0; x < m.w; ++x) {
            const std::size_t i = m.at(x, y);
            m.drawn[i] = static_cast<std::uint8_t>(rows[static_cast<std::size_t>(y)][static_cast<std::size_t>(x)]);
            switch (rows[static_cast<std::size_t>(y)][static_cast<std::size_t>(x)]) {
                case '.': m.cells[i] = PlanMap::Cell::Open; break;
                case ',': m.cells[i] = PlanMap::Cell::Open; m.rim[i] = 1; break;
                case 'b': m.cells[i] = PlanMap::Cell::Open; m.behind[i] = 1; break;
                case 'f': m.cells[i] = PlanMap::Cell::Open; m.fall[i] = 1; break;
                case 'w': m.cells[i] = PlanMap::Cell::Open; m.wet[i] = 1; break;
                case '=': m.cells[i] = PlanMap::Cell::Open; m.over_pool[i] = 1; break;
                case 'p': m.cells[i] = PlanMap::Cell::Object; m.over_pool[i] = 1; break;
                case 'g': m.cells[i] = PlanMap::Cell::Ground; break;
                case 'r': m.cells[i] = PlanMap::Cell::Ground; m.rim[i] = 1; break;
                case '#': m.cells[i] = PlanMap::Cell::Rock; break;
                case 'R': m.cells[i] = PlanMap::Cell::Rock; m.rim[i] = 1; break;
                case 'D': m.cells[i] = PlanMap::Cell::Rock; m.dark[i] = 60; break;
                case 'L': m.cells[i] = PlanMap::Cell::Rock; m.dark[i] = 15; m.lit[i] = 45; break;
                case 'F': m.cells[i] = PlanMap::Cell::Rock; m.fall[i] = 1; break;
                case 'o': m.cells[i] = PlanMap::Cell::Object; break;
                case 't': m.cells[i] = PlanMap::Cell::Object; m.wood[i] = 1; break;
                case 'S': m.cells[i] = PlanMap::Cell::Object; m.wood[i] = 1; m.sunk[i] = 12; break;
                case '~': m.cells[i] = PlanMap::Cell::Water; break;
                case 'd': m.cells[i] = PlanMap::Cell::Open; m.basin[i] = 4; break;
                case 'v': m.cells[i] = PlanMap::Cell::Object; m.wet[i] = 1; break;
                case 'A': m.air[i] = 1; break;
                case 'h': m.cells[i] = PlanMap::Cell::Rock; m.hidden[i] = 1; break;
                case 'c': m.cells[i] = PlanMap::Cell::Rock; m.behind[i] = 1; break;
                default: break;
            }
        }
    }
    return m;
}

// A blast map as the game draws one: blasts fly over what is open and three
// rows up the rock above it.
inline void add_blast_map(PlanMap* m) {
    m->blast.assign(m->cells.size(), 0);
    for (int y = 0; y < m->h; ++y) {
        for (int x = 0; x < m->w; ++x) {
            for (int d = 0; d <= 3 && y + d < m->h; ++d) {
                if (m->cells[m->at(x, y + d)] == PlanMap::Cell::Open) m->blast[m->at(x, y)] = 1;
            }
        }
    }
}

// A shore that is no beach is lined with stones.
inline PlanMap with_banks(PlanMap m) {
    for (int y = 0; y < m.h; ++y) {
        for (int x = 0; x < m.w; ++x) {
            const PlanMap::Cell cell = m.cells[m.at(x, y)];
            if (cell != PlanMap::Cell::Open && cell != PlanMap::Cell::Ground) continue;
            for (const auto& [dx, dy] : {std::pair{1, 0}, {-1, 0}, {0, 1}, {0, -1}}) {
                if (m.inside(x + dx, y + dy) && m.cells[m.at(x + dx, y + dy)] == PlanMap::Cell::Water) m.rim[m.at(x, y)] = 1;
            }
        }
    }
    return m;
}

inline int level(const TerrainPlan& p, int x, int y) { return p.at(x, y).level; }
// Where he walks: on the ground, or on the deck over it.
inline int walked(const TerrainPlan& p, int x, int y) { return p.at(x, y).deck >= 0 ? p.at(x, y).deck : p.at(x, y).level; }
inline float height(const TerrainPlan& p, int x, int y) { return p.at(x, y).height; }

// What must hold on any map: the walker keeps his ground and no cliff lies
// across it, and rock is rock at a height that can be drawn.
inline void check_invariants(const PlanMap& m, const TerrainPlan& p) {
    for (int y = 0; y < m.h; ++y) {
        for (int x = 0; x < m.w; ++x) {
            const PlanMap::Cell cell = m.cells[m.at(x, y)];
            const PlanCell& c = p.at(x, y);
            if (c.kind != Kind::Void) CHECK(std::isfinite(c.height) && c.height > -0.51f && std::abs(c.height - static_cast<float>(c.level)) < 0.51f);
            // A stone in the middle of blocked ground is painted on it.
            const bool bridged = !m.below.empty() && m.below[m.at(x, y)].deck != PlanMap::Deck::None;
            // A cliff the map cuts off in a pool has that go on before it.
            if (cell == PlanMap::Cell::Rock && !bridged) CHECK(c.kind == Kind::Rock || c.kind == Kind::Land || c.kind == Kind::Water);
            if (c.crest) CHECK(c.kind == Kind::Rock);
            const auto walks = [&](int at_x, int at_y) {
                if (!m.inside(at_x, at_y)) return false;
                const std::size_t i = m.at(at_x, at_y);
                return m.cells[i] == PlanMap::Cell::Open || (!m.below.empty() && m.below[i].deck == PlanMap::Deck::Walked);
            };
            if (!walks(x, y)) continue;
            CHECK(c.kind == Kind::Floor || c.deck >= 0);
            for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{0, 1}}) {
                if (walks(x + dx, y + dy)) CHECK(std::abs(walked(p, x + dx, y + dy) - walked(p, x, y)) <= 1);
            }
        }
    }
}

inline TerrainPlan decode(const PlanMap& m) {
    const TerrainPlan p = log2v::decode_terrain_plan(m);
    check_invariants(m, p);
    return p;
}

inline std::vector<std::string> rows_of(int n, const std::string& row) {
    return std::vector<std::string>(static_cast<std::size_t>(n), row);
}
inline void append(std::vector<std::string>* to, const std::vector<std::string>& rows) {
    to->insert(to->end(), rows.begin(), rows.end());
}

// Whether a column of rock nowhere goes up from row to row.
inline bool comes_down(const TerrainPlan& p, int x, int from, int to) {
    for (int y = from; y < to; ++y) {
        if (height(p, x, y) < height(p, x, y + 1) - 0.05f) return false;
    }
    return true;
}

// Sets a field of a map over the cells from (x0, y0) to (x1, y1).
template <typename T>
void fill(const PlanMap& m, std::vector<T>* field, int x0, int y0, int x1, int y1, T value, T elsewhere = T{}) {
    if (field->empty()) field->assign(m.cells.size(), elsewhere);
    for (int y = y0; y <= y1; ++y) {
        for (int x = x0; x <= x1; ++x) (*field)[m.at(x, y)] = value;
    }
}

}  // namespace drawn

// Each in a file of its own: how high ground lies, and what stands between.
void test_ground();
void test_rock();
