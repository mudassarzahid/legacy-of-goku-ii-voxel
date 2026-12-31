// Standalone outdoor elevation decoder driver, solver math, and PlanMap/bridge helpers.
#include "voxel/TerrainPlanInternal.h"

namespace log2v::detail {


// Least squares over differences: minimises sum weight * (x[a] - x[b] - rise)^2
// by conjugate gradients from the given start.
void solve_differences(const std::vector<Edge>& edges, std::vector<float>* x_io, int max_steps) {
    std::vector<float>& x = *x_io;
    const std::size_t n = x.size();
    constexpr float kAnchor = 1e-5f;  // holds groups nothing ties to the rest
    std::vector<float> diag(n, kAnchor), r(n), z(n), p(n), q(n);
    for (std::size_t i = 0; i < n; ++i) r[i] = -kAnchor * x[i];
    // Kept by unknowns, with room for four each, as many as a cell has beside it, and the few
    // more that some have in a list. This and the sums below are laid out so that no step waits
    // for the one before: that is a quarter of the time a land takes.
    struct Row {
        std::array<std::uint32_t, 4> to{};
        std::array<float, 4> weight{};
    };
    std::vector<Row> rows(n);
    for (std::size_t i = 0; i < n; ++i) rows[i].to.fill(static_cast<std::uint32_t>(i));
    std::vector<std::uint8_t> filled(n, 0);
    std::vector<Edge> more;
    const auto tie = [&](int from, int to, float weight) {
        const auto i = static_cast<std::size_t>(from);
        if (filled[i] == 4) {
            more.push_back({from, to, weight, 0.0f});
            return;
        }
        rows[i].to[filled[i]] = static_cast<std::uint32_t>(to);
        rows[i].weight[filled[i]++] = weight;
    };
    for (const Edge& e : edges) {
        if (e.a == e.b || e.weight == 0.0f) continue;
        const auto a = static_cast<std::size_t>(e.a), b = static_cast<std::size_t>(e.b);
        diag[a] += e.weight;
        diag[b] += e.weight;
        const float pull = e.weight * (e.rise - (x[a] - x[b]));
        r[a] += pull;
        r[b] -= pull;
        tie(e.a, e.b, e.weight);
        tie(e.b, e.a, e.weight);
    }
    const auto dot = [n](const std::vector<float>& a, const std::vector<float>& b) {
        std::array<double, 4> sums{};
        std::size_t i = 0;
        for (; i + 4 <= n; i += 4) {
            for (std::size_t k = 0; k < 4; ++k) sums[k] += static_cast<double>(a[i + k]) * b[i + k];
        }
        for (; i < n; ++i) sums[0] += static_cast<double>(a[i]) * b[i];
        return sums[0] + sums[1] + sums[2] + sums[3];
    };
    for (std::size_t i = 0; i < n; ++i) {
        diag[i] = 1.0f / diag[i];
        z[i] = r[i] * diag[i];
        p[i] = z[i];
    }
    double rz = dot(r, z);
    const double goal = std::max(rz * 1e-8, 1e-9);
    for (int step = 0; step < max_steps && rz > goal; ++step) {
        for (std::size_t i = 0; i < n; ++i) {
            const Row& row = rows[i];
            const float own = p[i];
            const auto flow = [&](std::size_t k) { return row.weight[k] * (own - p[row.to[k]]); };
            q[i] = kAnchor * own + ((flow(0) + flow(1)) + (flow(2) + flow(3)));
        }
        for (const Edge& e : more) q[static_cast<std::size_t>(e.a)] += e.weight * (p[static_cast<std::size_t>(e.a)] - p[static_cast<std::size_t>(e.b)]);
        const double pq = dot(p, q);
        if (pq <= 0.0) break;
        const auto alpha = static_cast<float>(rz / pq);
        for (std::size_t i = 0; i < n; ++i) {
            x[i] += alpha * p[i];
            r[i] -= alpha * q[i];
            z[i] = r[i] * diag[i];
        }
        const double now = dot(r, z);
        const auto beta = static_cast<float>(now / rz);
        for (std::size_t i = 0; i < n; ++i) p[i] = z[i] + beta * p[i];
        rz = now;
    }
}

float median(std::vector<float> values) {
    if (values.empty()) return 0.0f;
    const auto middle = values.begin() + static_cast<std::ptrdiff_t>(values.size() / 2);
    std::nth_element(values.begin(), middle, values.end());
    return *middle;
}

float percentile(std::vector<int> values, float share) {
    if (values.empty()) return 0.0f;
    const auto k = static_cast<std::ptrdiff_t>(share * static_cast<float>(values.size() - 1) + 0.5f);
    std::nth_element(values.begin(), values.begin() + k, values.end());
    return static_cast<float>(values[static_cast<std::size_t>(k)]);
}

TerrainPlan PlanDecoder::run() {
    TerrainPlan plan;
    plan.w = w_;
    plan.h = h_;
    plan.cells.assign(static_cast<std::size_t>(std::max(n_, 0)), PlanCell{});
    if (n_ <= 0) return plan;
    out_ = &plan.cells;
    settle_rock();
    find_fords();
    find_rims();
    label_surfaces();
    measure_width();
    find_runs();
    find_decks();
    measure_unseen_rise();
    link_surfaces();
    solve_heights();
    flatten_floors();
    raise_ledges();
    raise_rims();
    raise_lined_ground();
    lean_to_neighbours();
    level_round_objects();
    calm_scraps();
    fill_pits();
    raise_spurs();
    place_surfaces();
    sink_forests();
    shape_rock();
    plan.zero = rebase();
    return plan;
}

void PlanDecoder::place_surfaces() {
    top_.assign(u(n_), 0);
    even_.assign(u(n_), 0.0f);
    for (int i = 0; i < n_; ++i) {
        const int s = stands_on_[u(i)];
        if (s < 0) continue;
        // Halves go up, below zero too: two cells a tile apart stay that.
        top_[u(i)] = static_cast<int>(std::floor(height_[u(s)] + 0.5f));
        even_[u(i)] = height_[u(s)];
        out(i).kind = open(i) ? Kind::Floor : cell(i) == Cell::Water ? Kind::Water : Kind::Land;
        out(i).ramp = cell(i) != Cell::Water && (ramp_[u(s)] != 0 || leans(s));  // under what stands on it too
        out(i).object = cell(i) == Cell::Object;
    }
    stand_small_models();
    slope_woods();
    slope_under_models();
    for (int i = 0; i < n_ && !in_.below.empty(); ++i) {
        out(i).from_x = in_.below[u(i)].dx;
        out(i).from_y = in_.below[u(i)].dy;
    }
    for (const Deck& d : decks_) {
        std::vector<int> levels;
        for (const int k : d.banks) levels.push_back(top_[u(k)]);
        const int level = static_cast<int>(percentile(levels, 0.5f));
        const bool torn = std::any_of(levels.begin(), levels.end(), [&](int l) { return std::abs(l - level) > 1; }) ||
                          (levels.empty() && std::any_of(d.cells.begin(), d.cells.end(), [&](int c) { return in_.below[u(c)].deck == PlanMap::Deck::Walked; }));
        if (torn) torn_.insert(torn_.end(), d.cells.begin(), d.cells.end());
        deck_level_.push_back(levels.empty() ? kNoDeck : level);
    }
}

// Level 0 is as low as anything on the map goes.
// No picture shows the ground a wood stands on. Between two levels it goes
// from one to the other, a tile a step where there is room for it.
void PlanDecoder::slope_woods() {
    constexpr float kAnywhere = 1e6f;
    const auto trees = [&](int i) { return wood(i) && stands_on_[u(i)] >= 0 && in_.sunk[u(i)] == 0; };
    // At the foot of a cliff they hide it is as far below that as that is tall.
    std::vector<std::pair<int, float>> feet;
    for (const Run& r : runs_) {
        if (r.below == End::Wood) feet.emplace_back(id(r.x, r.bottom + 1), std::round(height_[u(stands_on_[u(id(r.x, r.top - 1))])] - drop_to_trees(r)));
    }
    for (int i = 0; i < n_ && holds_known(); ++i) {
        if (trees(i) && in_.known[u(i)] != PlanMap::kUnknown) feet.emplace_back(i, in_.known[u(i)]);
    }
    // The least of the levels round a wood, each a tile more per cell it is off.
    const auto reach = [&](float sign) {
        using Item = std::pair<float, int>;
        std::vector<float> field(u(n_), kAnywhere);
        std::priority_queue<Item, std::vector<Item>, std::greater<>> queue;
        for (int i = 0; i < n_; ++i) {
            if (surface_[u(i)] < 0 || rim_[u(i)] || surface_kind(i) == Cell::Water) continue;
            field[u(i)] = sign * static_cast<float>(top_[u(i)]);
            bool beside = false;
            around(i, [&](int k) { beside = beside || trees(k); });
            if (beside) queue.push({field[u(i)], i});
        }
        for (const auto& [foot, level] : feet) {
            field[u(foot)] = sign * level;
            queue.push({field[u(foot)], foot});
        }
        while (!queue.empty()) {
            const auto [value, i] = queue.top();
            queue.pop();
            if (value > field[u(i)]) continue;
            around(i, [&](int k) {
                if (!trees(k) || value + 1.0f >= field[u(k)]) return;
                field[u(k)] = value + 1.0f;
                queue.push({field[u(k)], k});
            });
        }
        return field;
    };
    const std::vector<float> low = reach(1.0f), high = reach(-1.0f);
    for (int i = 0; i < n_; ++i) {
        if (!trees(i) || low[u(i)] >= kAnywhere) continue;
        even_[u(i)] = 0.5f * (low[u(i)] - high[u(i)]);
        top_[u(i)] = static_cast<int>(std::floor(even_[u(i)] + 0.5f));
    }
    for (int i = 0; i < n_; ++i) {
        if (!trees(i)) continue;
        around(i, [&](int k) { out(i).ramp = out(i).ramp || (trees(k) && std::abs(top_[u(k)] - top_[u(i)]) == 1); });
    }
    // A trunk stands on the ground its crown does.
    std::vector<std::uint8_t> seen(u(n_), 0);
    const auto trunk = [&](int i) { return cell(i) == Cell::Object && !wood(i) && in_.sunk[u(i)] == 0 && stands_on_[u(i)] >= 0; };
    for (int i = 0; i < n_ && !feet.empty(); ++i) {
        if (!trunk(i) || seen[u(i)]) continue;
        float sum = 0.0f, count = 0.0f;
        bool in_wood = true;
        const std::vector<int> cells = flood(i, &seen, trunk, [&](int k) {
            in_wood = in_wood && trees(k);
            sum += even_[u(k)];
            count += 1.0f;
        });
        if (!in_wood || count == 0.0f) continue;
        for (const int k : cells) top_[u(k)] = static_cast<int>(std::lround(even_[u(k)] = sum / count));
    }
}

// A stone, a bush or a pillar stands on one ground, that under most of it: what one of its
// columns touches of another, a step away, is the edge of a plateau beside it, or one that
// hides its foot.
void PlanDecoder::stand_small_models() {
    constexpr int kWide = 4, kStep = 2;  // cells; tiles
    std::vector<std::uint8_t> seen(u(n_), 0), taken(u(n_), 0);
    for (int start = 0; start < n_; ++start) {
        const auto of_it = [&](int k) { return in_.model[u(k)] == in_.model[u(start)] && stands_on_[u(k)] >= 0; };
        if (seen[u(start)] || in_.model[u(start)] == 0 || !of_it(start)) continue;
        const std::vector<int> model = flood(start, &seen, of_it, [](int) {});
        const auto [west, east] = std::minmax_element(model.begin(), model.end(), [&](int a, int b) { return a % w_ < b % w_; });
        if (*east % w_ - *west % w_ >= kWide) continue;
        std::vector<int> most;  // the largest piece of it with no step, or the lowest of those
        for (const int i : model) {
            if (taken[u(i)]) continue;
            std::vector<int> piece = flood(i, &taken, [&](int k, int from) { return of_it(k) && std::abs(top_[u(k)] - top_[u(from)]) < kStep; }, [](int) {});
            if (piece.size() > most.size() || (piece.size() == most.size() && top_[u(piece[0])] < top_[u(most[0])])) most = std::move(piece);
        }
        if (most.size() == model.size()) continue;
        const int level = top_[u(most[0])];
        const float even = even_[u(most[0])];
        for (const int k : model) {
            if (std::find(most.begin(), most.end(), k) != most.end()) continue;
            top_[u(k)] = level;
            even_[u(k)] = even;
        }
    }
}

// What stands on a slope has that slope go on under it.
void PlanDecoder::slope_under_models() {
    constexpr int kRounds = 60;
    std::vector<std::uint8_t> seen(u(n_), 0);
    const auto stands = [&](int i) { return cell(i) == Cell::Object && !wood(i) && in_.sunk[u(i)] == 0 && stands_on_[u(i)] >= 0; };
    for (int start = 0; start < n_; ++start) {
        if (!stands(start) || seen[u(start)]) continue;
        int on = -1;
        bool alone = true, slopes = false;
        const std::vector<int> object = flood(start, &seen, stands, [&](int k) {
            if (surface_[u(k)] < 0 || surface_kind(k) == Cell::Water) return;
            alone = alone && (on < 0 || on == surface_[u(k)]);
            on = surface_[u(k)];
            slopes = slopes || out(k).ramp;
        });
        if (on < 0 || !alone || !slopes) continue;
        for (int round = 0; round < kRounds; ++round) {
            for (const int i : object) {
                float sum = 0.0f, count = 0.0f;
                around(i, [&](int k) {
                    if (!stands(k) && surface_[u(k)] != on) return;
                    sum += even_[u(k)];
                    count += 1.0f;
                });
                if (count > 0.0f) even_[u(i)] = sum / count;
            }
        }
        for (const int i : object) {
            top_[u(i)] = static_cast<int>(std::floor(even_[u(i)] + 0.5f));
            out(i).ramp = true;
        }
    }
}

// The crowns of a forest that stands further down are level with the ground
// they are seen from, and its floor as far below as they are tall.
void PlanDecoder::sink_forests() {
    constexpr std::size_t kFew = 12;  // cells
    std::vector<std::uint8_t> seen(u(n_), 0), sunk = in_.sunk;
    const auto crowns = [&](int i) { return sunk[u(i)] != 0; };
    // What shows between them, or of one before the end of a road, are other tiles: a few
    // cells of trees with such crowns beside them.
    for (int i = 0; i < n_; ++i) {
        if (!wood(i) || in_.sunk[u(i)] != 0 || seen[u(i)]) continue;
        int border = 0, beside = 0;
        std::uint8_t depth = 0;
        const std::vector<int> gap = flood(i, &seen, [&](int k) { return wood(k) && in_.sunk[u(k)] == 0; }, [&](int k) {
            ++border;
            beside += in_.sunk[u(k)] != 0;
            depth = std::max(depth, in_.sunk[u(k)]);
        });
        if (gap.size() > kFew || beside * 3 < border) continue;
        for (const int k : gap) sunk[u(k)] = depth;
    }
    std::fill(seen.begin(), seen.end(), std::uint8_t{0});
    for (int i = 0; i < n_; ++i) {
        if (!crowns(i) || seen[u(i)]) continue;
        const std::vector<int> forest = flood(i, &seen, crowns, [](int) {});
        std::vector<int> levels;
        for (const int k : forest) levels.push_back(top_[u(k)]);
        const int level = static_cast<int>(percentile(levels, 0.5f));
        for (const int k : forest) {
            top_[u(k)] = level - sunk[u(k)];
            even_[u(k)] = static_cast<float>(top_[u(k)]);
            out(k).ramp = false;
            out(k).sunken = true;
        }
    }
}

// Level 0 is as low as anything goes. Returns where that lies among what is known.
int PlanDecoder::rebase() {
    int lowest = std::numeric_limits<int>::max();
    for (int i = 0; i < n_; ++i) {
        if (out(i).kind == Kind::Void) continue;
        const float low = out(i).kind == Kind::Rock ? std::min(rock_[u(i)], out(i).terrace) : static_cast<float>(top_[u(i)]);
        lowest = std::min(lowest, static_cast<int>(std::floor(low)));
    }
    for (int i = 0; i < n_; ++i) {
        if (out(i).kind == Kind::Void) continue;
        out(i).level = static_cast<std::int8_t>(std::clamp(top_[u(i)] - lowest, 0, 127));
        out(i).height = (out(i).kind == Kind::Rock ? rock_[u(i)] : out(i).ramp ? even_[u(i)] : static_cast<float>(top_[u(i)])) - static_cast<float>(lowest);
        out(i).terrace = out(i).kind == Kind::Rock ? out(i).terrace - static_cast<float>(lowest) : out(i).height;
    }
    for (std::size_t d = 0; d < decks_.size(); ++d) {
        if (deck_level_[d] == kNoDeck) continue;
        for (const int c : decks_[d].cells) out(c).deck = static_cast<std::int8_t>(std::clamp(deck_level_[d] - lowest, 0, 127));
    }
    return lowest == std::numeric_limits<int>::max() ? 0 : lowest;
}

}  // namespace log2v::detail

namespace log2v {
using detail::Cell;
using detail::kNeighbours;

void PlanMap::resize(int width, int height) {
    w = width;
    h = height;
    const std::size_t n = static_cast<std::size_t>(std::max(w, 0)) * static_cast<std::size_t>(std::max(h, 0));
    cells.assign(n, Cell::Blank);
    behind.assign(n, 0);
    rim.assign(n, 0);
    fall.assign(n, 0);
    wet.assign(n, 0);
    over_pool.assign(n, 0);
    wood.assign(n, 0);
    model.assign(n, 0);
    sunk.assign(n, 0);
    basin.assign(n, 0);
    dark.assign(n, 0);
    lit.assign(n, 0);
    specks.assign(n, 0);
    paved.assign(n, 0);
    hidden.assign(n, 0);
    mouth.assign(n, 0);
    air.assign(n, 0);
    drawn.assign(n, 0);
    blast.clear();
    below.clear();
    known.clear();
    of_map.clear();
}

void drop_cracked_ground(PlanMap* map) {
    constexpr int kReach = 2, kCracked = 14, kFringe = 8;  // cells; stones among the 25 round one
    const auto around = [&](int x, int y, int reach, const auto& is) {
        int found = 0;
        for (int dy = -reach; dy <= reach; ++dy) {
            for (int dx = -reach; dx <= reach; ++dx) found += map->inside(x + dx, y + dy) && is(map->at(x + dx, y + dy));
        }
        return found;
    };
    const std::vector<std::uint8_t> was = map->rim;
    std::vector<int> stones(was.size(), 0);
    for (int y = 0; y < map->h; ++y) {
        for (int x = 0; x < map->w; ++x) {
            if (was[map->at(x, y)]) stones[map->at(x, y)] = around(x, y, kReach, [&](std::size_t k) { return was[k] != 0 && map->cells[k] != PlanMap::Cell::Object; });
        }
    }
    for (int y = 0; y < map->h; ++y) {
        for (int x = 0; x < map->w; ++x) {
            const std::size_t i = map->at(x, y);
            if (stones[i] < kFringe || around(x, y, kReach, [&](std::size_t k) { return stones[k] >= kCracked; }) == 0) continue;
            if (around(x, y, 1, [&](std::size_t k) { return map->cells[k] != map->cells[i]; }) == 0) map->rim[i] = 0;
        }
    }
}

void close_ringed_tops(PlanMap* map) {
    constexpr std::size_t kCovered = 4;  // one cell in so many
    const int n = map->w * map->h;
    std::vector<std::uint8_t> seen(map->cells.size(), 0);
    std::vector<int> pocket;
    for (int start = 0; start < n; ++start) {
        const auto open = [&](int i) { return map->cells[static_cast<std::size_t>(i)] == Cell::Open; };
        if (!open(start) || seen[static_cast<std::size_t>(start)]) continue;
        pocket.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        std::size_t covered = 0;
        bool leaves = false;  // it goes on past the edge of the map
        for (std::size_t head = 0; head < pocket.size(); ++head) {
            covered += map->behind[static_cast<std::size_t>(pocket[head])] != 0;
            for (const auto& [dx, dy] : kNeighbours) {
                const int x = pocket[head] % map->w + dx, y = pocket[head] / map->w + dy;
                leaves = leaves || !map->inside(x, y) || map->cells[map->at(x, y)] == Cell::Blank;
                if (!map->inside(x, y) || !open(y * map->w + x) || seen[map->at(x, y)]) continue;
                seen[map->at(x, y)] = 1;
                pocket.push_back(y * map->w + x);
            }
        }
        if (leaves && covered < pocket.size()) continue;  // a way out, that only passes behind a top
        if (covered * kCovered < pocket.size()) continue;
        for (const int i : pocket) {
            map->cells[static_cast<std::size_t>(i)] = Cell::Ground;
            map->behind[static_cast<std::size_t>(i)] = 0;
        }
    }
}

void join_pools(PlanMap* map) {
    std::vector<int> pool;
    for (int i = 0; i < map->w * map->h; ++i) {
        if (map->cells[static_cast<std::size_t>(i)] == Cell::Water) pool.push_back(i);
    }
    for (std::size_t head = 0; head < pool.size(); ++head) {
        for (const auto& [dx, dy] : kNeighbours) {
            const int x = pool[head] % map->w + dx, y = pool[head] / map->w + dy;
            if (!map->inside(x, y) || map->cells[map->at(x, y)] != Cell::Object || !map->wet[map->at(x, y)]) continue;
            map->cells[map->at(x, y)] = Cell::Water;
            pool.push_back(y * map->w + x);
        }
    }
}

namespace {

// What lies past a bridge on either side of one of its cells.
class BridgeSides {
public:
    BridgeSides(const PlanMap& map, const std::vector<int>& cells) : map_(map), hides_(map.cells.size(), 0) {
        for (const int i : cells) hides_[static_cast<std::size_t>(i)] = 1;
    }
    bool hides(int x, int y) const { return map_.inside(x, y) && hides_[map_.at(x, y)] != 0; }
    bool walked(int x, int y) const { return hides(x, y) && map_.cells[map_.at(x, y)] == Cell::Open; }

    struct Ends {
        int back = 1, on = 1;  // how far off they lie
        bool wet_back = false, wet_on = false, rock = false;
    };
    Ends look(int x, int y, bool east_west) const {
        const int dx = east_west ? 0 : 1, dy = east_west ? 1 : 0;
        Ends e;
        while (hides(x - e.back * dx, y - e.back * dy)) ++e.back;
        while (hides(x + e.on * dx, y + e.on * dy)) ++e.on;
        e.wet_back = wet(x - e.back * dx, y - e.back * dy);
        e.wet_on = wet(x + e.on * dx, y + e.on * dy);
        e.rock = is(x - e.back * dx, y - e.back * dy, Cell::Rock) && is(x + e.on * dx, y + e.on * dy, Cell::Rock);
        return e;
    }

private:
    bool is(int x, int y, Cell kind) const { return map_.inside(x, y) && map_.cells[map_.at(x, y)] == kind; }
    bool wet(int x, int y) const { return is(x, y, Cell::Water) || (is(x, y, Cell::Open) && map_.wet[map_.at(x, y)]); }

    const PlanMap& map_;
    std::vector<std::uint8_t> hides_;
};

}  // namespace

std::vector<PlanBridge> find_painted_decks(const PlanMap& map) {
    const auto u = [](int i) { return static_cast<std::size_t>(i); };
    std::vector<std::uint8_t> planks(map.cells.size(), 0), seen(map.cells.size(), 0);
    for (int y = 0; y + 2 < map.h; ++y) {
        for (int x = 0; x + 2 < map.w; ++x) {
            bool all = true;
            for (int k = 0; k < 9 && all; ++k) {
                const std::size_t i = map.at(x + k % 3, y + k / 3);
                all = map.cells[i] == Cell::Open && map.over_pool[i] != 0;
            }
            for (int k = 0; k < 9 && all; ++k) planks[map.at(x + k % 3, y + k / 3)] = 1;
        }
    }
    // Something in the water, with nothing but that and planks round it.
    const auto stands_alone = [&](int x, int y) {
        return map.cells[map.at(x, y)] != Cell::Water && std::all_of(kNeighbours.begin(), kNeighbours.end(), [&](const std::pair<int, int>& d) {
            const int k = (y + d.second) * map.w + x + d.first;
            return map.inside(x + d.first, y + d.second) && (map.cells[u(k)] == Cell::Water || planks[u(k)] != 0);
        });
    };
    std::vector<PlanBridge> decks;
    for (int start = 0; start < map.w * map.h; ++start) {
        if (!planks[u(start)] || seen[u(start)]) continue;
        PlanBridge deck;
        deck.painted = true;
        deck.cells.assign(1, start);
        seen[u(start)] = 1;
        for (std::size_t head = 0; head < deck.cells.size(); ++head) {
            for (const auto& [dx, dy] : kNeighbours) {
                const int x = deck.cells[head] % map.w + dx, y = deck.cells[head] / map.w + dy;
                if (!map.inside(x, y) || seen[map.at(x, y)]) continue;
                // On from the planks to their posts and front edge, not past those.
                const bool post = planks[u(deck.cells[head])] && map.cells[map.at(x, y)] != Cell::Open &&
                                  (map.over_pool[map.at(x, y)] != 0 || stands_alone(x, y));
                if (!planks[map.at(x, y)] && !post) continue;
                seen[map.at(x, y)] = 1;
                deck.cells.push_back(y * map.w + x);
            }
        }
        const BridgeSides sides(map, deck.cells);
        int walked = 0, across = 0, along = 0;
        for (const int i : deck.cells) {
            if (!planks[u(i)]) continue;
            const auto river = sides.look(i % map.w, i / map.w, true), stream = sides.look(i % map.w, i / map.w, false);
            ++walked;
            across += river.wet_back && river.wet_on;
            along += stream.wet_back && stream.wet_on;
        }
        if (std::max(across, along) * 2 < walked) continue;
        deck.east_west = across >= along;
        decks.push_back(std::move(deck));
    }
    return decks;
}

void open_bridges(PlanMap* map, const std::vector<PlanBridge>& bridges) {
    const PlanMap was = *map;
    for (const PlanBridge& b : bridges) {
        const BridgeSides sides(was, b.cells);
        const auto open = [&](int cell, Cell kind, int dx, int dy) {
            const int x = cell % map->w, y = cell / map->w;
            const auto i = static_cast<std::size_t>(cell);
            if (map->below.empty()) map->below.assign(map->cells.size(), PlanMap::Below{});
            const bool rail = sides.walked(x - 1, y) || sides.walked(x + 1, y) || sides.walked(x, y - 1) || sides.walked(x, y + 1);
            map->below[i] = {static_cast<std::int8_t>(dx), static_cast<std::int8_t>(dy),
                             sides.walked(x, y) ? PlanMap::Deck::Walked : rail ? PlanMap::Deck::Rail : PlanMap::Deck::None,
                             static_cast<std::int8_t>(b.rise)};
            map->cells[i] = kind;
            map->behind[i] = map->rim[i] = map->fall[i] = map->wet[i] = map->wood[i] = map->sunk[i] = map->dark[i] = map->lit[i] = 0;
        };
        std::vector<int> opened;
        std::vector<std::uint8_t> done(b.painted ? map->cells.size() : 0, 0);
        for (const int cell : b.cells) {
            const BridgeSides::Ends e = sides.look(cell % map->w, cell / map->w, b.east_west);
            const bool wet = e.wet_back || e.wet_on;
            if (b.painted ? !wet : !wet && !e.rock) continue;
            const bool ahead = e.wet_back != e.wet_on ? e.wet_on : e.on < e.back;  // the nearer of those that show it
            const int far = ahead ? e.on : -e.back;
            open(cell, wet ? Cell::Water : Cell::Rock, b.east_west ? 0 : far, b.east_west ? far : 0);
            opened.push_back(cell);
            if (b.painted) done[static_cast<std::size_t>(cell)] = 1;
        }
        // Posts or a cliff may stand beside a row of planks: its pool is the next row's.
        for (std::size_t head = 0; head < opened.size() && b.painted; ++head) {
            const int x = opened[head] % map->w, y = opened[head] / map->w;
            const PlanMap::Below from = map->below[static_cast<std::size_t>(opened[head])];
            for (const auto& [dx, dy] : kNeighbours) {
                if (!sides.hides(x + dx, y + dy) || done[map->at(x + dx, y + dy)]) continue;
                done[map->at(x + dx, y + dy)] = 1;
                open((y + dy) * map->w + x + dx, Cell::Water, from.dx - dx, from.dy - dy);
                opened.push_back((y + dy) * map->w + x + dx);
            }
        }
    }
}

TerrainPlan decode_terrain_plan(const PlanMap& map) {
    // Without a ford or a bridge that does not fit his ground stays whole on any map.
    constexpr int kRounds = 4;
    PlanMap plain = map;
    const auto drop = [&](std::size_t i) {
        plain.wet[i] = 0;
        if (plain.below.empty()) return;
        if (plain.below[i].deck != PlanMap::Deck::None) plain.cells[i] = plain.below[i].deck == PlanMap::Deck::Walked ? Cell::Open : Cell::Object;
        plain.below[i] = PlanMap::Below{};
    };
    for (int round = 0;; ++round) {
        detail::PlanDecoder decoder(plain);
        TerrainPlan plan = decoder.run();
        if (decoder.torn().empty() || round > kRounds) return plan;
        if (round < kRounds) {
            for (const int i : decoder.torn()) drop(static_cast<std::size_t>(i));
        } else {
            for (std::size_t i = 0; i < plain.cells.size(); ++i) drop(i);
        }
    }
}

}  // namespace log2v
