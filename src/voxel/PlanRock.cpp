// TerrainPlan rock slope shaping, outcrops, pins, relaxation, and side walls.
#include "voxel/TerrainPlanInternal.h"

#include <future>

namespace log2v::detail {

// Painted rock is one slope: down from the brink it starts at, up from the
// foot it ends in, and evenly in between, whichever way its edges turn. It
// joins all ground it touches at that ground's level, but for two edges: its own
// top drawn over the ground behind it, and a nearer brink that hides its foot.
void PlanDecoder::shape_rock() {
    rock_.assign(u(n_), 0.0f);
    pin_.assign(u(n_), kFree);
    pool_.assign(u(n_), -1);
    sheer_.assign(u(n_), 0);
    crest_.assign(u(n_), 0);
    measure_outcrops();
    for (int i = 0; i < n_; ++i) {
        if (!rock(i)) continue;
        if (runs_[u(run_of_[u(i)])].above != End::Behind) continue;
        for (std::size_t side = 0; side < kNeighbours.size(); ++side) {
            const int k = beside(i, side);
            if (k >= 0 && behind(k)) sheer_[u(i)] |= bit(side);
        }
    }
    for (std::size_t k = 0; k < runs_.size(); ++k) pin_run(runs_[k], outcrop_rise_[k], outcrop_level_[k]);
    pin_unseen();
    lay_tops();
    start_rock();
    relax_rock(kSweeps);
    pin_side_walls();
    relax_rock(kSweeps);
    stand_cliffs();
    for (int i = 0; i < n_; ++i) {
        if (!rock(i)) continue;
        out(i).kind = Kind::Rock;
        out(i).height = rock_[u(i)];
        out(i).terrace = terrace_[u(i)];
        out(i).sheer = sheer_[u(i)];
        out(i).crest = crest_[u(i)] != 0;
        out(i).brow = brow_[u(i)] != 0;
        out(i).painted = true;
        top_[u(i)] = static_cast<int>(std::lround(rock_[u(i)]));
    }
    lay_terraces();
}

// Rock whose top is drawn over the ground behind it stands free there. Side
// by side such columns are as tall as most of them are that show their foot,
// unless they are the end of a plateau: then as high as that is. Boulders on
// the brink of a cliff reach over the ground behind it too, by a row, or in a
// column or two of it: they are part of that cliff.
void PlanDecoder::measure_outcrops() {
    constexpr std::size_t kPiece = 6;  // columns
    outcrop_rise_.assign(runs_.size(), 0);
    outcrop_level_.assign(runs_.size(), kFree);
    outcrop_ground_.assign(runs_.size(), GroundOfRock::kUnseen);
    const auto free = [&](std::size_t k) { return runs_[k].above == End::Behind; };
    std::vector<std::uint8_t> seen(runs_.size(), 0);
    for (std::size_t first = 0; first < runs_.size(); ++first) {
        if (seen[first] || !free(first)) continue;
        std::vector<std::size_t> group{first};
        seen[first] = 1;
        std::vector<int> rows, shown, reach;
        float level = kFree, along = kFree;
        int ground = GroundOfRock::kUnseen;
        bool alone = true;
        for (std::size_t head = 0; head < group.size(); ++head) {
            const Run r = runs_[group[head]];
            rows.push_back(std::min(r.rows(), kMaxUnseenRise));
            if (r.below == End::Floor || r.below == End::Land) shown.push_back(rows.back());
            reach.push_back(1);
            while (r.top > reach.back() && behind(id(r.x, r.top - 1 - reach.back()))) ++reach.back();
            for (const int x : {r.x - 1, r.x + 1}) {
                for (int y = r.top; y <= r.bottom && x >= 0 && x < w_; ++y) {
                    if (y <= r.top + 1 && cell(id(x, y)) == Cell::Ground && over_ground(x, y)) {
                        if (ground_at(id(x, y)) > level) ground = id(x, y);
                        level = std::max(level, ground_at(id(x, y)));
                    }
                    const int run = run_of_[u(id(x, y))];
                    if (run < 0) continue;
                    alone = alone && free(u(run));
                    // Beside it the same edge goes on along the plateau (2/5).
                    if (const Run& next = runs_[u(run)]; next.above == End::Land && std::abs(next.top - r.top) <= 1) {
                        along = std::max(along, ground_at(id(next.x, next.top - 1)));
                    }
                    if (seen[u(run)] || !free(u(run))) continue;
                    seen[u(run)] = 1;
                    group.push_back(u(run));
                }
            }
        }
        const bool boulders = level == kFree && (percentile(reach, 0.5f) < 2.0f || (group.size() < 3 && !alone));
        const int rise = std::max(static_cast<int>(percentile(shown.empty() ? rows : shown, 0.6f)), 1);
        if (level == kFree && !boulders) {
            level = top_of_outcrop(group, static_cast<float>(rise));
            if (along != kFree && level != kFree && group.size() <= kPiece) level = std::min(level, along);
        }
        for (const std::size_t k : group) {
            if (boulders) runs_[k].above = End::Floor;
            outcrop_rise_[k] = rise;
            outcrop_level_[k] = level;
            outcrop_ground_[k] = ground;
        }
    }
}

// One rock has one top, though it may stand on a path on one side and on the plateau beside
// that on the other: as high as it is over the lower of them. kFree: along a slope each of
// its columns goes by its own foot.
float PlanDecoder::top_of_outcrop(const std::vector<std::size_t>& group, float rise) const {
    constexpr float kSlope = 5.0f, kOver = 1.5f;  // tiles
    std::vector<float> feet;
    float back = kFree;
    for (const std::size_t k : group) {
        const Run& r = runs_[k];
        back = std::max(back, ground_at(id(r.x, r.top - 1)));
        if (r.below == End::Floor || r.below == End::Land) feet.push_back(ground_at(id(r.x, r.bottom + 1)));
    }
    if (feet.empty() || share_of(feet, 0.9f) - share_of(feet, 0.1f) >= kSlope) return kFree;
    return std::max(share_of(feet, 0.25f) + rise, back + kOver);
}

// Whether the top a blocked cell belongs to reaches over the ground behind it
// here, be it only with the stones of its edge.
bool PlanDecoder::over_ground(int x, int y) const {
    while (y > 0 && cell(id(x, y)) == Cell::Ground) --y;
    return behind(id(x, y)) || (open(id(x, y)) && in_.rim[u(id(x, y))] != 0);
}

// The brink that hides the foot of a fall may turn a corner, further down the map beside this
// cell than on this side of it: it hides the foot to the side as well, and the water comes
// right up to it.
void PlanDecoder::hide_round_corner(int i, int nearer) {
    const auto falls = [&](int k) { return rock(k) && in_.fall[u(k)] != 0; };
    if (!falls(i)) return;
    for (std::size_t side = 2; side < kNeighbours.size(); ++side) {
        int k = beside(i, side);
        if (k < 0 || rock(k) || surface_[u(k)] != nearer) continue;
        while (k >= w_ && surface_[u(k)] == nearer) k -= w_;
        if (falls(k)) sheer_[u(i)] |= bit(side);
    }
}

// Where a column of rock says how high it goes besides at the ground it joins.
void PlanDecoder::pin_run(const Run& r, int outcrop_rise, float outcrop_level) {
    const int top = id(r.x, r.top), bottom = id(r.x, r.bottom);
    const auto rows = static_cast<float>(r.rows());
    const bool foot = r.below == End::Floor || r.below == End::Land;
    const float drop = drop_of(r);
    // The level of its upper end, where there is one.
    float upper = kFree;
    if (r.above == End::Floor || r.above == End::Land) {
        upper = ground_at(id(r.x, r.top - 1));
    } else if (r.above == End::Behind) {
        const float back = ground_at(id(r.x, r.top - 1));
        upper = std::max((foot ? ground_at(id(r.x, r.bottom + 1)) : back) + static_cast<float>(outcrop_rise), back + 1.5f);
        if (outcrop_level > back + 0.5f) upper = outcrop_level;
        pin_[u(top)] = upper;
    }
    if (r.below == End::Rim) {
        // The nearer brink hides how far down it goes: past that brink.
        sheer_[u(bottom)] |= bit(kSouth);
        for (int y = r.top; y <= r.bottom; ++y) hide_round_corner(id(r.x, y), surface_[u(stands_on_[u(id(r.x, r.bottom + 1))])]);
        const float rim = ground_at(id(r.x, r.bottom + 1)) - 1.5f;
        pin_[u(bottom)] = upper == kFree ? rim : std::min(rim, std::max(upper - std::min(rows, drop), shown_beside(r)));
    } else if (r.below == End::Wood) {
        pin_[u(bottom)] = upper - drop_to_trees(r);
    } else if (r.below == End::None && upper != kFree) {
        const int pool = pool_at_foot(r);
        const float most = highest_beside(r.x, r.bottom);
        if (pool >= 0) {
            pin_[u(bottom)] = std::min(ground_at(pool), upper);
            pool_[u(bottom)] = pool;
        } else if (most != kFree && is_front(r, drop)) {
            drops_.push_back({bottom, upper - drop, std::min(most, upper - std::min(drop, 1.0f))});
        }
    } else if (r.above == End::None && foot) {
        const float most = highest_beside(r.x, r.top);
        const float level = ground_at(id(r.x, r.bottom + 1)) + unseen_height(r);
        if (most != kFree && is_front(r, unseen_height(r))) rises_.push_back({top, std::min(level, most), most});
    }
}

// The ground that a nearer plateau hides at the foot of a cliff goes on from what shows of it
// beside that: how high it lies there, on the lower side, kFree: none shows. Past stones it
// would go down.
float PlanDecoder::shown_beside(const Run& r) const {
    constexpr int kFar = 12;  // cells
    const int nearer = surface_[u(id(r.x, r.bottom + 1))];
    float level = kFree;
    for (const int dx : {-1, 1}) {
        int x = r.x + dx;
        while (std::abs(x - r.x) <= kFar && inside(x, r.bottom) && rock(id(x, r.bottom))) x += dx;
        if (std::abs(x - r.x) > kFar || !inside(x, r.bottom)) continue;
        const int k = id(x, r.bottom);
        if (stands_on_[u(k)] != k || surface_[u(k)] == nearer || stones_at(k) || stones_at(k - dx)) continue;
        level = level == kFree ? ground_at(k) : std::min(level, ground_at(k));
    }
    return level;
}

// How tall a wall is taken to be that ends out of sight.
float PlanDecoder::unseen_height(const Run& r) const {
    return std::min(static_cast<float>(unseen_rise_), 1.0f + kSteep * static_cast<float>(r.rows()));
}

// The nearest water beside a column of rock along the edge that cuts off its
// foot, -1: none.
int PlanDecoder::pool_at_foot(const Run& r) const {
    if (r.below != End::None) return -1;
    int pool = -1, nearest = w_;
    for (const int dx : {-1, 1}) {
        int far = 1;
        while (inside(r.x + far * dx, r.bottom) && rock(id(r.x + far * dx, r.bottom))) ++far;
        if (far >= nearest || !inside(r.x + far * dx, r.bottom) || surface_kind(id(r.x + far * dx, r.bottom)) != Cell::Water) continue;
        nearest = far;
        pool = id(r.x + far * dx, r.bottom);
    }
    return pool;
}

// How high rock can stand where the map cuts it off: it climbs from the ground
// on either side of it. kFree: that is close by on both, and says it all.
float PlanDecoder::highest_beside(int x, int y) const {
    constexpr int kStrip = 6;     // columns; wider rock may go up out of sight
    constexpr float kSide = 2.0f;  // tiles a column
    float most = std::numeric_limits<float>::max();
    int width = 1, bounded = 0;
    for (const int dx : {-1, 1}) {
        int far = 1;
        while (inside(x + far * dx, y) && rock(id(x + far * dx, y))) ++far;
        width += far - 1;
        if (!inside(x + far * dx, y) || stands_on_[u(id(x + far * dx, y))] < 0) continue;
        ++bounded;
        most = std::min(most, ground_at(id(x + far * dx, y)) + kSide * static_cast<float>(far));
    }
    return bounded == 2 && width <= kStrip ? kFree : most;
}

// How far rock comes down over rows that show no foot: a steep few, or as many
// tiles as there are rows. Longer than wide it is a cliff seen from its end,
// whose rows say nothing of its height.
float PlanDecoder::drop_of(const Run& r) const {
    int left = r.x, right = r.x;
    while (left > 0 && r.x - left < r.rows() && rock(id(left - 1, r.bottom))) --left;
    while (right + 1 < w_ && right - r.x < r.rows() && rock(id(right + 1, r.bottom))) ++right;
    const auto rows = static_cast<float>(r.rows());
    const float seen = std::min(rows, static_cast<float>(right - left + 1));
    return std::min(1.0f + kSteep * rows, std::max(static_cast<float>(kMaxUnseenRise), seen));
}

// Rock that goes up out of sight rises by what it shows of itself, and none stands out
// as a spike. Where it runs off the map it goes down to one valley, however far that is
// from the brink of each column.
void PlanDecoder::pin_unseen() {
    constexpr int kReach = 2;  // cells
    const auto near = [](int a, int b, int w) { return std::abs(a % w - b % w) <= kReach && std::abs(a / w - b / w) <= kReach; };
    const auto lowest_share = [](std::vector<float>* of, float share) {
        const auto at = of->begin() + static_cast<std::ptrdiff_t>(share * static_cast<float>(of->size() - 1));
        std::nth_element(of->begin(), at, of->end());
        return *at;
    };
    std::vector<float> levels, most;
    for (const UnseenEnd& end : rises_) {
        levels.clear();
        for (const UnseenEnd& other : rises_) {
            if (near(end.cell, other.cell, w_)) levels.push_back(other.level);
        }
        pin_[u(end.cell)] = std::min(lowest_share(&levels, 0.5f), end.most);
    }
    std::vector<std::uint8_t> seen(drops_.size(), 0);
    for (std::size_t first = 0; first < drops_.size(); ++first) {
        if (seen[first]) continue;
        std::vector<std::size_t> valley{first};
        seen[first] = 1;
        for (std::size_t head = 0; head < valley.size(); ++head) {
            for (std::size_t k = 0; k < drops_.size(); ++k) {
                if (seen[k] || !near(drops_[valley[head]].cell, drops_[k].cell, w_)) continue;
                seen[k] = 1;
                valley.push_back(k);
            }
        }
        levels.clear();
        most.clear();
        for (const std::size_t k : valley) {
            levels.push_back(drops_[k].level);
            most.push_back(drops_[k].most);
        }
        const float level = std::min(lowest_share(&levels, 0.5f), lowest_share(&most, 0.1f));
        for (const std::size_t k : valley) pin_[u(drops_[k].cell)] = std::min(level, drops_[k].most);
    }
}

// A top that hides the ground behind it stands on the blocked cells south of
// it, and those are painted as the face below it. It takes as many of them as
// it is painted deep, and leaves the face the rows a steep one needs.
void PlanDecoder::lay_tops() {
    constexpr int kDeep = 6;
    constexpr float kSteepest = 3.5f;  // tiles a row
    std::vector<int> rows(runs_.size(), 0);
    for (std::size_t k = 0; k < runs_.size(); ++k) {
        const Run& r = runs_[k];
        int own = 0, y = r.top - 1;
        while (y >= 0 && own < kDeep && cell(id(r.x, y)) == Cell::Ground) {
            --y;
            ++own;
        }
        int hidden = 0;
        while (y >= 0 && hidden < kDeep && !in_.behind.empty() && in_.behind[u(id(r.x, y))] != 0) {
            --y;
            ++hidden;
        }
        if (hidden == 0 || own >= kDeep) continue;
        const float top = top_level(r);
        const float drop = r.below == End::Floor || r.below == End::Land ? top - ground_at(id(r.x, r.bottom + 1))
                                                                        : static_cast<float>(r.rows());
        if (drop < 1.5f) continue;  // rock of something else that stands on it
        const int face = std::max(1, static_cast<int>(std::lround(drop / kSteepest)));
        rows[k] = std::clamp(std::min(own + hidden, kDeep) - own, 0, std::max(0, r.rows() - face));
    }
    for (int x = 0; x < w_; ++x) {
        for (int y = 0; y < h_; ++y) {
            const int k = run_of_[u(id(x, y))];
            if (k < 0 || y != runs_[u(k)].top) continue;
            // Beside a column with less of it, one step more at the most.
            int most = rows[u(k)];
            for (const int side : {x - 1, x + 1}) {
                if (!inside(side, y)) continue;
                int near = 0;
                for (int dy = -1; dy <= 1; ++dy) {
                    const int j = inside(side, y + dy) ? run_of_[u(id(side, y + dy))] : -1;
                    if (j >= 0) near = std::max(near, runs_[u(j)].top + rows[u(j)] - y);
                }
                most = std::min(most, near + 2);
            }
            for (int row = y; row < y + most; ++row) {
                pin_[u(id(x, row))] = top_level(runs_[u(k)]);
                crest_[u(id(x, row))] = 1;
            }
        }
    }
}

// The level of the ground a column of rock comes down from.
float PlanDecoder::top_level(const Run& r) const {
    return pin_[u(id(r.x, r.top))] != kFree && r.above == End::Behind ? pin_[u(id(r.x, r.top))]
                                                                     : ground_at(id(r.x, r.top - 1));
}

// Every rock cell's first height: evenly down its column between two known
// ends, else that of the nearest ground, pin or such column. The relaxation
// after it reaches a few dozen cells, and some cliffs are longer.
void PlanDecoder::start_rock() {
    std::vector<int> queue;
    std::vector<std::uint8_t> known(u(n_), 0);
    for (const Run& r : runs_) {
        const auto end = [&](int cell_there, int beyond, std::size_t side) {
            if (pin_[u(cell_there)] != kFree) return pin_[u(cell_there)];
            const bool joined = beyond >= 0 && stands_on_[u(beyond)] >= 0 && (sheer_[u(cell_there)] & bit(side)) == 0;
            return joined ? ground_at(beyond) : kFree;
        };
        const int top = id(r.x, r.top), bottom = id(r.x, r.bottom);
        const float from = end(top, beside(top, kNorth), kNorth), to = end(bottom, beside(bottom, kSouth), kSouth);
        if (from == kFree || to == kFree) continue;
        for (int y = r.top; y <= r.bottom; ++y) {
            const int i = id(r.x, y);
            const float t = (static_cast<float>(y - r.top) + 0.5f) / static_cast<float>(r.rows());
            rock_[u(i)] = pin_[u(i)] != kFree ? pin_[u(i)] : from + (to - from) * t;
            known[u(i)] = 1;
            queue.push_back(i);
        }
    }
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || known[u(i)]) continue;
        float sum = 0.0f;
        int count = 0;
        if (pin_[u(i)] != kFree) {
            sum = pin_[u(i)];
            count = 1;
        }
        for (std::size_t side = 0; side < kNeighbours.size() && pin_[u(i)] == kFree; ++side) {
            const int k = beside(i, side);
            if (k < 0 || rock(k) || stands_on_[u(k)] < 0 || (sheer_[u(i)] & bit(side)) != 0) continue;
            sum += ground_at(k);
            ++count;
        }
        if (count == 0) continue;
        rock_[u(i)] = sum / static_cast<float>(count);
        known[u(i)] = 1;
        queue.push_back(i);
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        around(queue[head], [&](int k) {
            if (!rock(k) || known[u(k)]) return;
            known[u(k)] = 1;
            rock_[u(k)] = rock_[u(queue[head])];
            queue.push_back(k);
        });
    }
}

// Laplace's equation over the rock, by over-relaxation: each cell the mean of
// the rock beside it and the ground it joins, which lies half a cell off. A mass of rock
// settles whatever the others do, so the largest does on a thread of its own.
void PlanDecoder::relax_rock(int sweeps) {
    const auto moves = [&](int i) { return rock(i) && pin_[u(i)] == kFree; };
    std::vector<std::uint8_t> seen(u(n_), 0);
    std::vector<int> largest, others;
    for (int i = 0; i < n_; ++i) {
        if (!moves(i) || seen[u(i)] != 0) continue;
        std::vector<int> mass = flood(i, &seen, moves, [](int) {});
        if (mass.size() > largest.size()) std::swap(mass, largest);
        others.insert(others.end(), mass.begin(), mass.end());
    }
    std::sort(largest.begin(), largest.end());
    std::sort(others.begin(), others.end());
    auto beside = std::async(std::launch::async, [&] { relax_cells(largest, sweeps); });
    relax_cells(others, sweeps);
    beside.get();
}

void PlanDecoder::relax_cells(const std::vector<int>& cells, int sweeps) {
    constexpr float kOver = 1.7f;
    const auto step = [&](int i) {
        float sum = 0.0f, weight = 0.0f;
        for (std::size_t side = 0; side < kNeighbours.size(); ++side) {
            const int k = beside(i, side);
            if (k < 0) continue;
            if (rock(k)) {
                sum += rock_[u(k)];
                weight += 1.0f;
            } else if (stands_on_[u(k)] >= 0 && (sheer_[u(i)] & bit(side)) == 0) {
                sum += 2.0f * ground_at(k);
                weight += 2.0f;
            }
        }
        if (weight > 0.0f) rock_[u(i)] += kOver * (sum / weight - rock_[u(i)]);
    };
    for (int sweep = 0; sweep < sweeps; ++sweep) {
        if (sweep % 2 == 0) {
            for (const int i : cells) step(i);
        } else {
            for (auto it = cells.rbegin(); it != cells.rend(); ++it) step(*it);
        }
    }
}

// Beside open ground a rock column says nothing about height. A blast that
// reaches into the rock says the wall rises from there; where none does, or
// the map does not say, the side the light falls on says which way it faces.
// It goes up to the ground its own column comes down from, and no higher; where that is
// no higher than he stands it is a ridge, or the end of the cliff if that goes down to
// ground further on. Stones on a floor there are the back edge of something taller.
void PlanDecoder::pin_side_walls() {
    std::vector<float> rise(u(n_), kFree);
    side_walls_.clear();
    const auto rises_from = [&](int floor, int dx, int row) {
        int deep = 0;
        while (deep < kWallDepth && inside(floor % w_ + dx * (deep + 2), row) && rock(id(floor % w_ + dx * (deep + 2), row))) ++deep;
        const int k = id(floor % w_ + dx * (deep + 1), row);
        if (airy_[u(k)] != 0) return;
        const Run& r = runs_[u(run_of_[u(k)])];
        const bool above = r.above == End::Floor || r.above == End::Land, foot = r.below == End::Floor || r.below == End::Land;
        const bool cliff = above && foot && ground_at(id(r.x, r.top - 1)) >= ground_at(id(r.x, r.bottom + 1)) + 1.0f;
        // Round the corner is the cliff's front: its rows down to the same ground say how it falls.
        if (above && foot && r.rows() <= kWallDepth + (cliff ? 2 : 1) && surface_[u(stands_on_[u(id(r.x, r.bottom + 1))])] == surface_[u(floor)]) return;
        const float at = ground_at(floor);
        float top = at + std::min(static_cast<float>(unseen_rise_), kWallSlope * (static_cast<float>(deep) + 0.5f));
        const bool lined = r.top > 0 && in_.rim[u(id(r.x, r.top - 1))] != 0;
        int from = GroundOfRock::kSide;
        const auto no_higher = [&](float level, int cell) {
            if (level > top) return;
            top = level;
            from = cell;
        };
        // Where a column runs on for far longer than that is tall it is no front of it any
        // more: past that it is the side of something that the map shows no top of.
        const auto its_front = [&](float level) { return level < at + 1.0f || static_cast<float>(row - r.top) <= kLonger * (level - at) + kMore; };
        const float lone = at + static_cast<float>(kLoneRise);
        if (r.above == End::Behind) {
            if (its_front(top_level(r))) no_higher(std::max(top_level(r), at), outcrop_ground_[u(run_of_[u(k)])]);
        } else if (r.above == End::Land || (r.above == End::Floor && !lined)) {
            const int ground = id(r.x, r.top - 1);
            const float least = cliff ? at + kEndRise : lone;
            if (its_front(ground_at(ground))) no_higher(std::max(ground_at(ground), least), ground_at(ground) >= least ? ground : GroundOfRock::kSide);
        }
        // A strip is the side of what lies past it, if that is higher.
        const int past = beside(k, dx < 0 ? 2 : 3);
        if (deep < kWallDepth && past >= 0 && !rock(past) && stands_on_[u(past)] >= 0) {
            no_higher(std::max(ground_at(past), lone), ground_at(past) >= lone ? past : GroundOfRock::kSide);
        }
        if (top <= at) return;
        rise[u(k)] = std::max(rise[u(k)], top);
        side_walls_.push_back({floor, dx, deep + 1, top, from});
    };
    for (const int dx : {-1, 1}) {
        const std::vector<std::uint8_t> long_side = find_sides(dx, kMinFaceRows, false, [&](int k) { return rock(k + dx); });
        for (int x = 0; x < w_; ++x) {
            if (!inside(x + dx, 0)) continue;
            for (int y = 0; y < h_; ++y) {
                int end = y;
                while (end < h_ && open(id(x, end)) && rock(id(x + dx, end))) ++end;
                if (end - y < kMinFaceRows) {
                    for (int r = y; r < end; ++r) {
                        if (long_side[u(id(x, r))] && blast(id(x + dx, r))) rises_from(id(x, r), dx, r);
                    }
                    y = std::max(y, end);
                    continue;
                }
                bool any = false;
                for (int r = y; r < end; ++r) {
                    if (!blast(id(x + dx, r))) continue;
                    rises_from(id(x, r), dx, r);
                    any = true;
                }
                if (!any && faces(x, y, end, dx) == -dx) {
                    for (int r = y; r < end; ++r) rises_from(id(x, r), dx, r);
                }
                y = end;
            }
        }
    }
    for (int i = 0; i < n_; ++i) {
        if (rise[u(i)] != kFree && pin_[u(i)] == kFree && rock_[u(i)] < rise[u(i)]) rock_[u(i)] = pin_[u(i)] = rise[u(i)];
    }
}

// Which way the rock beside rows [from, to) of column x faces: 1 east, -1
// west, 0 where there is too little to tell. Measured on wall segments
// whose direction is known: 81% of the shaded and lit pixels are shaded on
// sides that face east, 36..55% on sides that face west. The stones along the brink
// of a slope catch the light whichever way that faces: a wide one tells it further in.
int PlanDecoder::faces(int x, int from, int to, int dx) const {
    constexpr int kEdge = 3, kDeep = 8;  // cells into the rock
    struct Light {
        int dark = 0, lit = 0;
        int all() const { return dark + lit; }
    } edge, further;
    int wide = 0;  // rows
    for (int y = from; y < to; ++y) {
        int d = 1;
        for (; d <= kDeep && inside(x + dx * d, y) && rock(id(x + dx * d, y)); ++d) {
            Light& light = d <= kEdge ? edge : further;
            light.dark += in_.dark[u(id(x + dx * d, y))];
            light.lit += in_.lit[u(id(x + dx * d, y))];
        }
        wide += d > kDeep;
    }
    const Light& tells = 4 * wide >= 3 * (to - from) ? further : edge;
    return tells.all() < kEnoughLight ? 0 : facing(tells.dark, tells.lit);
}

}  // namespace log2v::detail
