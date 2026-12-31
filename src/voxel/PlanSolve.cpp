// TerrainPlan least-squares height solve, floor flattening, and ledge/rim/spur passes.
#include <functional>
#include <iterator>

#include "voxel/TerrainPlanInternal.h"

namespace log2v::detail {

// A surface is one unknown while no cliff joins it to itself and no ford
// brings it down to a pool; one that does bend gets an unknown per cell, stiff
// in proportion to its width squared, so the bend goes into the narrow places.
void PlanDecoder::solve_heights() {
    believe_faces();
    leans_.assign(u(surfaces_), 0);
    const std::vector<Edge> no_ties = ties_;
    solve_surfaces();
    if (!choose_leaning()) return;
    ties_ = no_ties;
    solve_surfaces();
}

void PlanDecoder::solve_surfaces() {
    constexpr float kEven = 6.0f;  // a plateau leans everywhere alike
    std::vector<std::uint8_t> bends = leans_;
    for (const Link& l : links_) {
        if (l.rise != 0.0f && surface_[u(l.a)] == surface_[u(l.b)]) bends[u(surface_[u(l.a)])] = 1;
        if (ford_[u(l.b)]) bends[u(surface_[u(l.a)])] = 1;
    }
    std::vector<int> rigid(u(surfaces_), -1), unknown(u(n_), -1);
    int count = 0;
    for (int i = 0; i < n_; ++i) {
        const int s = surface_[u(i)];
        if (s < 0) continue;
        if (bends[u(s)]) {
            unknown[u(i)] = count++;
        } else {
            if (rigid[u(s)] < 0) rigid[u(s)] = count++;
            unknown[u(i)] = rigid[u(s)];
        }
    }
    // What is known is tied to a zero of its own.
    constexpr float kFirm = 1000.0f;
    const int zero = holds_known() ? count++ : -1;
    std::vector<Edge> edges;
    for (int i = 0; i < n_ && zero >= 0; ++i) {
        if (known(i)) edges.push_back({unknown[u(i)], zero, kFirm, in_.known[u(i)]});
    }
    for (int i = 0; i < n_; ++i) {
        const int s = surface_[u(i)];
        if (s < 0 || !bends[u(s)]) continue;
        for (const int k : {i % w_ + 1 < w_ ? i + 1 : -1, i + w_ < n_ ? i + w_ : -1}) {
            if (k < 0 || surface_[u(k)] != s) continue;
            const float width = std::min(width_[u(i)], width_[u(k)]);
            edges.push_back({unknown[u(i)], unknown[u(k)], leans_[u(s)] ? kEven : width * width, 0.0f});
        }
    }
    // Nothing else known, neighbouring surfaces lie level; least of all across
    // the edge stones of a plateau, behind which something stands.
    constexpr float kSameLevel = 0.01f, kOverBrink = 1e-4f;
    for (int i = 0; i < n_; ++i) {
        const int a = stands_on_[u(i)];
        if (a < 0) continue;
        for (const int k : {i % w_ + 1 < w_ ? i + 1 : -1, i + w_ < n_ ? i + w_ : -1}) {
            const int b = k < 0 ? -1 : stands_on_[u(k)];
            if (b < 0 || surface_[u(a)] == surface_[u(b)]) continue;
            const bool brink = (rim_[u(i)] && wood(k)) || (rim_[u(k)] && wood(i));
            edges.push_back({unknown[u(a)], unknown[u(b)], brink ? kOverBrink : kSameLevel, 0.0f});
            ties_.push_back({a, b, edges.back().weight, 0.0f});
        }
    }
    const std::size_t fixed = edges.size();
    for (const Link& l : links_) {
        edges.push_back({unknown[u(l.a)], unknown[u(l.b)], l.bound == Link::Bound::NotBelow ? 0.0f : l.weight, l.rise});
    }
    // Reweighted towards absolute errors, so one odd column cannot tilt a
    // field; a rock column longer than its cliff costs little, one shorter
    // much.
    const auto reweigh = [&](std::vector<Edge>* all, const std::vector<float>& x) {
        for (std::size_t k = 0; k < links_.size(); ++k) {
            const Link& l = links_[k];
            Edge& e = (*all)[fixed + k];
            const float up = x[u(e.a)] - x[u(e.b)];
            float over = up - l.rise;
            e.rise = l.rise;
            if (over > 0.0f && l.spare > 0.0f) {
                if (over <= l.spare) {
                    e.weight = 0.0f;
                    continue;
                }
                over -= l.spare;
                e.rise += l.spare;
            }
            if (l.overlap && up > static_cast<float>(kMaxUnseenRise)) {
                e.rise = static_cast<float>(kMaxUnseenRise);
                e.weight = l.weight * 4.0f / std::max(0.5f, up - e.rise);
                continue;
            }
            const float side = l.bound == Link::Bound::About      ? 1.5f
                               : l.bound == Link::Bound::AtMost   ? (over > 0.0f ? 4.0f : 0.35f)
                               : l.bound == Link::Bound::NotBelow ? (over > 0.0f ? 0.0f : 4.0f)
                                                                  : (over > 0.0f ? 0.02f : 1.5f);
            e.weight = l.weight * side / std::max(0.5f, std::abs(over));
        }
    };
    // The rounds run on blocks of cells; the cells themselves only settle
    // from where those end.
    int blocks = 0;
    std::vector<int> block_of = gather_blocks(unknown, count, &blocks);
    if (zero >= 0) block_of[u(zero)] = blocks++;
    std::vector<Edge> coarse = edges;
    for (Edge& e : coarse) {
        e.a = block_of[u(e.a)];
        e.b = block_of[u(e.b)];
    }
    std::vector<float> rough(u(blocks), 0.0f);
    for (int round = 0; round < 8; ++round) {
        solve_differences(merge_edges(coarse), &rough, round == 0 ? 400 : 120);
        reweigh(&coarse, rough);
    }
    std::vector<float> x(u(count), 0.0f);
    for (int k = 0; k < count; ++k) x[u(k)] = rough[u(block_of[u(k)])];
    if (blocks < count) {
        for (int round = 0; round < 2; ++round) {
            reweigh(&edges, x);
            solve_differences(edges, &x, 150);
        }
    }
    height_.assign(u(n_), 0.0f);
    for (int i = 0; i < n_; ++i) {
        if (unknown[u(i)] >= 0) height_[u(i)] = x[u(unknown[u(i)])] - (zero >= 0 ? x[u(zero)] : 0.0f);
    }
    hold_known();
    reweigh(&edges, x);
    for (std::size_t k = 0; k < links_.size(); ++k) ties_.push_back({links_[k].a, links_[k].b, edges[fixed + k].weight, 0.0f});
    bends_ = std::move(bends);
    even_out();
    rest_on_whole_levels();
}

void PlanDecoder::hold_known() {
    for (int i = 0; i < n_; ++i) {
        if (known(i)) height_[u(i)] = in_.known[u(i)];
    }
}

std::vector<std::uint8_t> PlanDecoder::known_surfaces() const {
    std::vector<std::uint8_t> found(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (known(i)) found[u(surface_[u(i)])] = 1;
    }
    return found;
}

// Where a plateau leans it does so smoothly, whatever each column of its cliffs says.
void PlanDecoder::even_out() {
    smooth_out([&](int i) { return leans(i) && !known(i); }, 40);
}

template <typename Which>
void PlanDecoder::smooth_out(Which which, int rounds) {
    std::vector<int> cells;
    for (int i = 0; i < n_; ++i) {
        if (which(i)) cells.push_back(i);
    }
    std::vector<float> was;
    for (int round = 0; round < rounds && !cells.empty(); ++round) {
        was = height_;
        for (const int i : cells) {
            float sum = was[u(i)], count = 1.0f;
            around(i, [&](int k) {
                if (surface_[u(k)] != surface_[u(i)]) return;
                sum += was[u(k)];
                count += 1.0f;
            });
            height_[u(i)] = sum / count;
        }
    }
}

// A ledge in a cliff is tied only to what lies above and below it, by columns that say no
// more than how tall each part may be. It does not lie under its own foot for that: it
// stands over it by its share of the way up, as the two parts are painted. Ground that
// stands above it by more columns than below it is no foot of it.
void PlanDecoder::raise_ledges() {
    constexpr std::size_t kFewest = 3;             // columns
    constexpr float kFlat = 1.0f, kFace = 2.0f;    // tiles
    struct Ledge {
        std::vector<float> foot, top, below, above;  // by columns: the ground there, and the rows between
    };
    std::map<int, Ledge> ledges;
    const std::vector<std::uint8_t> stays = known_surfaces();
    const auto is_cliff = [&](const Link& l) { return l.bound == Link::Bound::AtMost && l.rise >= static_cast<float>(kMinFaceRows); };
    std::map<std::pair<int, int>, int> columns;  // of rock between two surfaces, the upper one first
    for (const Link& l : links_) columns[{surface_[u(l.a)], surface_[u(l.b)]}] += is_cliff(l);
    for (const Link& l : links_) {
        const int a = surface_[u(l.a)], b = surface_[u(l.b)];
        if (!is_cliff(l) || a == b || columns[{b, a}] > columns[{a, b}]) continue;
        Ledge& upper = ledges[a];
        upper.foot.push_back(height_[u(l.b)]);
        upper.below.push_back(l.rise);
        Ledge& lower = ledges[b];
        lower.top.push_back(height_[u(l.a)]);
        lower.above.push_back(l.rise);
    }
    std::vector<std::uint8_t> walked(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (open(i)) walked[u(surface_[u(i)])] = 1;
    }
    std::vector<float> level(u(surfaces_), kFree);
    for (auto& [s, l] : ledges) {
        if (l.foot.size() < kFewest || walked[u(s)] != 0 || bends_[u(s)] != 0 || stays[u(s)] != 0) continue;
        const float foot = median(l.foot), rows = median(l.below);
        const auto own = std::find(surface_.begin(), surface_.end(), s);
        if (height_[u(static_cast<int>(own - surface_.begin()))] >= foot + kFlat) continue;
        const float tall = l.top.size() < kFewest ? rows : (median(l.top) - foot) * rows / (rows + median(l.above));
        level[u(s)] = std::round(foot + std::clamp(tall, kFace, rows));
    }
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && level[u(surface_[u(i)])] != kFree) height_[u(i)] = level[u(surface_[u(i)])];
    }
}

// Per surface he cannot enter: how high the floor lies that it goes on from without an edge,
// all along where the two meet. kFree: none.
std::vector<float> PlanDecoder::levels_before() const {
    constexpr int kFewest = 3;  // cells
    struct Border {
        int free = 0, drawn = 0;
        float level = 0.0f;
    };
    std::map<std::pair<int, int>, Border> borders;  // surface, floor
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Ground || surface_[u(i)] < 0) continue;
        around(i, [&](int k) {
            if (!is_bank(k)) return;
            Border& b = borders[{surface_[u(i)], surface_[u(k)]}];
            ++((in_.rim[u(i)] | in_.rim[u(k)]) != 0 || behind(k) ? b.drawn : b.free);
            b.level = height_[u(k)];
        });
    }
    std::vector<float> levels(u(surfaces_), kFree);
    for (const auto& [pair, b] : borders) {
        if (b.free >= kFewest && b.drawn == 0) levels[u(pair.first)] = std::max(levels[u(pair.first)], b.level);
    }
    return levels;
}

// Where the edge of a plateau hides what is behind it, it stands above that, whatever its
// height elsewhere: all of it, or where it leans only there. Ground that goes on level from
// a floor no higher than what is behind it is no plateau.
void PlanDecoder::raise_rims() {
    constexpr float kLeastRim = 2.0f, kSlope = 0.4f;  // tiles; tiles a cell
    const std::vector<std::vector<float>> behind = levels_behind();
    const std::vector<float> before = levels_before();
    const std::vector<std::uint8_t> stays = known_surfaces();
    std::vector<float> least(behind.size(), kFree);
    for (std::size_t s = 0; s < behind.size(); ++s) {
        if (behind[s].empty() || bends_[s] != 0 || stays[s] != 0) continue;
        const float hidden = std::round(share_of(behind[s], 0.9f));
        if (before[s] == kFree || before[s] > hidden + 0.5f) least[s] = hidden + kLeastRim;
    }
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0) height_[u(i)] = std::max(height_[u(i)], least[u(surface_[u(i)])]);
    }
    std::vector<int> raised;
    const Edgings edging = find_edgings();
    for (const Link& l : links_) {
        const auto above = u(surface_[u(l.a)]), beyond = u(surface_[u(l.b)]);
        if (!l.overlap || behind[above].empty() || bends_[above] == 0 || edging.line[beyond]) continue;
        if (known(l.a) || height_[u(l.a)] >= height_[u(l.b)] + kLeastRim) continue;
        height_[u(l.a)] = height_[u(l.b)] + kLeastRim;
        raised.push_back(l.a);
    }
    for (std::size_t head = 0; head < raised.size(); ++head) {
        const int i = raised[head];
        ramp_[u(i)] = 1;
        around(i, [&](int k) {
            if (surface_[u(k)] != surface_[u(i)] || known(k) || height_[u(k)] >= height_[u(i)] - kSlope) return;
            height_[u(k)] = height_[u(i)] - kSlope;
            raised.push_back(k);
        });
    }
}

// A long line of stones between his floor and wide blocked ground is the edge of that, which
// stands over his floor, though nothing else may say so: all of it, or where the picture
// has it go on level from his floor elsewhere only along the line.
void PlanDecoder::raise_lined_ground() {
    constexpr int kLong = 6, kDeep = 3;              // cells of the line; of ground behind it
    constexpr float kEdge = 2.0f, kSlope = 0.4f;     // tiles; tiles a cell
    std::vector<int> floor(u(n_), -1), free(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (cell(i) != Cell::Ground || surface_[u(i)] < 0 || known(i)) continue;
        around(i, [&](int k) {
            if (!is_bank(k) || behind(k)) return;
            // The line runs along the border, on either side of it. On a path of earth and
            // stones they lie all over.
            if ((in_.rim[u(i)] | in_.rim[u(k)]) == 0) ++free[u(surface_[u(i)])];
            else if (std::abs(height_[u(i)] - height_[u(k)]) < 1.0f && goes_on_level(i, i - k, kDeep) && in_.rim[u(2 * i - k)] == 0 && !stones_at(2 * k - i)) floor[u(i)] = k;
        });
    }
    std::vector<std::uint8_t> seen(u(n_), 0);
    std::vector<int> raised;
    for (int i = 0; i < n_; ++i) {
        if (floor[u(i)] < 0 || seen[u(i)]) continue;
        const std::vector<int> line = flood(i, &seen, [&](int k) { return floor[u(k)] >= 0 && surface_[u(k)] == surface_[u(i)]; }, [](int) {}, true);
        const auto stones = [&](auto of) { return std::count_if(line.begin(), line.end(), [&](int k) { return in_.rim[u(of(k))] != 0; }); };
        if (static_cast<int>(line.size()) < kLong || stones([](int k) { return k; }) < stones([&](int k) { return floor[u(k)]; })) continue;  // or it is his floor's
        const auto s = u(surface_[u(i)]);
        if (free[s] == 0 && bends_[s] == 0) {
            std::vector<float> beside;
            for (const int k : line) beside.push_back(height_[u(floor[u(k)])]);
            const float least = std::round(share_of(beside, 0.9f)) + kEdge;
            for (int k = 0; k < n_; ++k) {
                if (surface_[u(k)] == surface_[u(i)]) height_[u(k)] = std::max(height_[u(k)], least);
            }
            continue;
        }
        for (const int k : line) {
            height_[u(k)] = height_[u(floor[u(k)])] + kEdge;
            raised.push_back(k);
        }
    }
    for (std::size_t head = 0; head < raised.size(); ++head) {
        const int i = raised[head];
        ramp_[u(i)] = 1;
        around(i, [&](int k) {
            if (cell(k) != Cell::Ground || surface_[u(k)] != surface_[u(i)] || known(k) || height_[u(k)] >= height_[u(i)] - kSlope) return;
            height_[u(k)] = height_[u(i)] - kSlope;
            raised.push_back(k);
        });
    }
}

// An object stands on one ground. A small piece of that he cannot enter, which only the
// object parts from the ground it touches most beside and before it, lies level with this,
// if it was not found far above or below: then the object stands at a cliff.
void PlanDecoder::level_round_objects() {
    constexpr int kSmall = 30;      // cells
    constexpr float kNear = 4.0f;   // tiles
    const auto thing = [&](int i) { return cell(i) == Cell::Object && !wood(i) && in_.sunk[u(i)] == 0; };
    ground_of_.resize(u(surfaces_));
    std::iota(ground_of_.begin(), ground_of_.end(), 0);
    std::vector<int> size(u(surfaces_), 0);  // small are none he walks on or that go on level from his floor
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] < 0) continue;
        size[u(surface_[u(i)])] += open(i) || known(i) ? kSmall : 1;
        around(i, [&](int k) { size[u(surface_[u(i)])] += open(k) && surface_[u(k)] != surface_[u(i)] ? kSmall : 0; });
    }
    struct Touch {
        int cells = 0;
        float level = 0.0f;  // the sum of theirs
    };
    std::vector<std::uint8_t> seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!thing(i) || seen[u(i)]) continue;
        std::map<int, Touch> touches;
        for (const int k : flood(i, &seen, [&](int to, int from) { return thing(to) && !parts_maps(to, from); }, [](int) {})) {
            for (const auto& [dx, dy] : {std::pair{-1, 0}, std::pair{1, 0}, std::pair{0, 1}}) {
                if (!inside(k % w_ + dx, k / w_ + dy)) continue;
                const int beside = k + dy * w_ + dx;
                if ((cell(beside) != Cell::Ground && !open(beside)) || rim_[u(beside)] != 0 || surface_[u(beside)] < 0 || parts_maps(beside, k)) continue;
                Touch& t = touches[surface_[u(beside)]];
                ++t.cells;
                t.level += height_[u(beside)];
            }
        }
        if (touches.size() < 2) continue;
        const auto most = std::max_element(touches.begin(), touches.end(), [](const auto& a, const auto& b) { return a.second.cells < b.second.cells; });
        const float level = most->second.level / static_cast<float>(most->second.cells);
        for (const auto& [piece, t] : touches) {
            if (piece == most->first || size[u(piece)] >= kSmall || std::abs(t.level / static_cast<float>(t.cells) - level) > kNear) continue;
            ground_of_[u(piece)] = most->first;
            for (int k = 0; k < n_; ++k) {
                if (surface_[u(k)] == piece) height_[u(k)] = level;
            }
        }
    }
}

// What shows between trees of the ground they stand on, a few cells of it without an edge, is
// no hill in a forest: it lies no higher than the rest round it. Lower it may, at the foot of
// a cliff.
void PlanDecoder::calm_scraps() {
    constexpr int kFew = 10;  // cells
    std::vector<int> bare(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0) bare[u(surface_[u(i)])] += cell(i) == Cell::Ground && !known(i) && !rim_[u(i)] ? 1 : kFew;
    }
    std::vector<float> most(u(surfaces_), kFree);  // of what lies round it beyond trees, scraps left out
    for (int i = 0; i < n_; ++i) {
        const int a = stands_on_[u(i)];
        if (a < 0 || rim_[u(i)] != 0) continue;
        around(i, [&](int k) {
            const int b = stands_on_[u(k)];
            if (b < 0 || !(wood(i) || wood(k)) || rim_[u(k)] != 0 || bare[u(surface_[u(a)])] >= kFew || bare[u(surface_[u(b)])] < kFew) return;
            most[u(surface_[u(a)])] = std::max(most[u(surface_[u(a)])], height_[u(b)]);
        });
    }
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && most[u(surface_[u(i)])] != kFree) height_[u(i)] = std::min(height_[u(i)], most[u(surface_[u(i)])]);
    }
}

// Nor are a few cells of ground a pit: stones or an object part them from what is round them,
// and they lie no lower than the lowest of that. Trees may hide an edge between the two, and
// what shows of the ground they stand on says little of how wide that is.
void PlanDecoder::fill_pits() {
    constexpr int kFew = 10;  // cells
    std::vector<int> plain(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && rim_[u(i)] == 0) plain[u(surface_[u(i)])] += cell(i) == Cell::Ground && !known(i) ? 1 : kFew;
        if (wood(i) && stands_on_[u(i)] >= 0) plain[u(surface_[u(stands_on_[u(i)])])] += kFew;
    }
    std::vector<float> least(u(surfaces_), kFree);  // unless it is their edge that hides them
    for (int i = 0; i < n_; ++i) {
        const int a = stands_on_[u(i)];
        if (a < 0 || wood(i) || plain[u(surface_[u(a)])] >= kFew) continue;
        around(i, [&](int k) {
            const int b = stands_on_[u(k)];
            if (b < 0 || wood(k) || rim_[u(k)] != 0 || plain[u(surface_[u(b)])] < kFew) return;
            float& level = least[u(surface_[u(a)])];
            level = level == kFree ? height_[u(b)] : std::min(level, height_[u(b)]);
        });
    }
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && least[u(surface_[u(i)])] != kFree) height_[u(i)] = std::max(height_[u(i)], least[u(surface_[u(i)])]);
    }
}

// A spur of a hillside: ground that climbs from the field to an edge of its own, a short cliff on
// one flank of it and a line of stones where that goes on, out of sight, on the other. The field
// goes round both ends of the edge, so that all of it was solved level. The stones run between
// the rock and the ground it comes down from: across them that is as high as the rock there has
// rows, and falls off evenly to the field.
void PlanDecoder::raise_spurs() {
    constexpr std::size_t kMostRock = 120, kLeastStones = 6;  // cells
    constexpr int kLeastRows = 3, kColumns = 3;                // of the cliff, in all
    constexpr float kLevel = 0.3f;                             // tiles the field may be off its own level
    std::vector<std::uint8_t> seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!rock(i) || seen[u(i)]) continue;
        Spur spur;
        spur.rock = flood(i, &seen, [&](int k) { return rock(k); }, [](int) {}, true);
        if (spur.rock.size() > kMostRock) continue;
        float least = 1e6f, most = -1e6f;
        int surface = -1, tall = 0;
        bool alone = true;
        for (const int k : spur.rock) {
            const Run& r = runs_[u(run_of_[u(k)])];
            tall += k == id(r.x, r.top) && r.rows() >= kLeastRows ? 1 : 0;
            if (k / w_ == 0 || k / w_ == h_ - 1 || k % w_ == 0 || k % w_ == w_ - 1) alone = false;
            around(k, [&](int o) {
                if (rock(o)) return;
                alone = alone && cell(o) == Cell::Ground && !known(o) && (surface < 0 || surface_[u(o)] == surface);
                surface = surface_[u(o)];
                least = std::min(least, height_[u(o)]);
                most = std::max(most, height_[u(o)]);
            });
        }
        if (!alone || tall < kColumns || most - least > kLevel) continue;
        spur.field = 0.5f * (least + most);
        spur.stones = longest_line_at(spur.rock);
        if (spur.stones.size() >= kLeastStones) raise_spur(spur);
    }
}

// Of the lines of stones that touch some rock the one that goes on furthest. One goes on over a
// gap of a cell or two, but not to another that touches the rock.
std::vector<int> PlanDecoder::longest_line_at(const std::vector<int>& cells) const {
    constexpr int kGap = 3;
    std::vector<int> longest;
    std::vector<std::uint8_t> begun(u(n_), 0), of_rock(u(n_), 0), touches(u(n_), 0);
    const auto line_from = [&](int k, std::vector<std::uint8_t>* seen) { return flood(k, seen, [&](int o) { return rim_[u(o)] != 0; }, [](int) {}, true); };
    for (const int i : cells) of_rock[u(i)] = 1;
    for (const int i : cells) {
        all_round(i, [&](int k) { touches[u(k)] = rim_[u(k)]; });
    }
    for (int i = 0; i < n_; ++i) {
        if (!touches[u(i)] || begun[u(i)]) continue;
        std::vector<int> line = line_from(i, &begun);
        std::vector<std::uint8_t> seen = begun;
        for (std::size_t at = 0; at < line.size(); ++at) {
            const int from = line[at];
            int next = -1, least = (kGap + 1) * (kGap + 1) * 2;
            for (int dy = -kGap; dy <= kGap; ++dy) {
                for (int dx = -kGap; dx <= kGap; ++dx) {
                    const int to_x = from % w_ + dx, to_y = from / w_ + dy, off = dx * dx + dy * dy;
                    if (!inside(to_x, to_y) || !rim_[u(id(to_x, to_y))] || seen[u(id(to_x, to_y))] || off >= least) continue;
                    next = id(to_x, to_y);
                    least = off;
                }
            }
            if (next < 0) continue;
            const std::vector<int> rest = line_from(next, &seen);
            if (std::any_of(rest.begin(), rest.end(), [&](int o) { return touches[u(o)] != 0; })) continue;
            const int over_x = next % w_ - from % w_, over_y = next / w_ - from / w_, steps = std::max(std::abs(over_x), std::abs(over_y));
            for (int t = 1; t < steps; ++t) {
                const int k = id(from % w_ + over_x * t / steps, from / w_ + over_y * t / steps);
                if (!of_rock[u(k)]) line.push_back(k);
            }
            line.insert(line.end(), rest.begin(), rest.end());
        }
        if (line.size() > longest.size()) longest = std::move(line);
    }
    return longest;
}

void PlanDecoder::raise_spur(const Spur& spur) {
    constexpr float kFall = 0.36f, kSlant = 1.41f;  // tiles a cell; a step across a corner
    constexpr float kTall = 0.7f;                  // of its rows: it is seen half from its side
    constexpr int kSmooth = 6;                      // rounds
    std::vector<float> up(u(n_), 0.0f);
    std::vector<std::uint8_t> brink(u(n_), 0), stones(u(n_), 0), mine(u(n_), 0), seen(u(n_), 0);
    for (const int i : spur.stones) stones[u(i)] = 1;
    const auto plain = [&](int k) { return !stones[u(k)] && cell(k) == Cell::Ground && surface_[u(k)] == surface_[u(spur.stones.front())] && !known(k); };
    // How high its edge is: as many rows as the rock beside it goes down from there.
    for (const int i : spur.stones) {
        all_round(i, [&](int k) {
            if (!rock(k)) return;
            const Run& r = runs_[u(run_of_[u(k)])];
            up[u(i)] = std::max(up[u(i)], kTall * static_cast<float>(std::min(r.bottom + 1 - i / w_, r.rows())));
            brink[u(i)] = 1;
        });
    }
    // The ground across the stones from the rock: on the side where most of the brink is.
    std::vector<int> across;
    for (const int i : spur.stones) {
        if (!brink[u(i)]) continue;
        int away_x = 0, away_y = 0;
        all_round(i, [&](int k) {
            if (!rock(k)) return;
            away_x += i % w_ - k % w_;
            away_y += i / w_ - k / w_;
        });
        around(i, [&](int k) {
            if (plain(k) && (k % w_ - i % w_) * away_x + (k / w_ - i / w_) * away_y > 0) across.push_back(k);
        });
    }
    std::vector<int> side;
    for (const int start : across) {
        if (seen[u(start)]) continue;
        constexpr int kApart = 3;  // cells between two of them on one side
        std::vector<int> found{start}, far{0}, seeds;
        seen[u(start)] = 1;
        for (std::size_t head = 0; head < found.size(); ++head) {
            const bool seed = std::find(across.begin(), across.end(), found[head]) != across.end();
            if (seed) {
                seeds.push_back(found[head]);
                far[head] = 0;
            }
            if (far[head] >= kApart) continue;
            around(found[head], [&](int k) {
                if (seen[u(k)] || !plain(k)) return;
                seen[u(k)] = 1;
                found.push_back(k);
                far.push_back(far[head] + 1);
            });
        }
        if (seeds.size() > side.size()) side = std::move(seeds);
    }
    // From there it falls off evenly, whichever way one goes round.
    std::vector<int> ground = side;
    for (const int i : side) {
        mine[u(i)] = 1;
        all_round(i, [&](int k) { up[u(i)] = std::max(up[u(i)], brink[u(k)] ? up[u(k)] - 0.5f * kFall : 0.0f); });
    }
    for (std::size_t head = 0; head < ground.size(); ++head) {
        const int i = ground[head];
        mine[u(i)] = 1;
        if (stones[u(i)]) continue;  // that is its edge
        all_round(i, [&](int k) {
            const bool corner = k % w_ != i % w_ && k / w_ != i / w_;
            const float there = up[u(i)] - (corner ? kSlant : 1.0f) * kFall;
            if (there <= up[u(k)] + 0.01f || brink[u(k)] || (!plain(k) && !stones[u(k)])) return;
            // Not across a corner that the stones or the rock close.
            if (corner && (stones[u(id(k % w_, i / w_))] || rock(id(k % w_, i / w_))) && (stones[u(id(i % w_, k / w_))] || rock(id(i % w_, k / w_)))) return;
            up[u(k)] = there;
            ground.push_back(k);
        });
    }
    std::sort(ground.begin(), ground.end());
    ground.erase(std::unique(ground.begin(), ground.end()), ground.end());
    for (int round = 0; round < kSmooth; ++round) {
        const std::vector<float> was = up;
        for (const int i : ground) {
            float sum = was[u(i)];
            int beside = 1;
            around(i, [&](int k) {
                if (!mine[u(k)] && !brink[u(k)] && (stones[u(i)] || !plain(k))) return;  // it drops there
                sum += was[u(k)];
                ++beside;
            });
            up[u(i)] = sum / static_cast<float>(beside);
        }
    }
    // The line is as high as the ground it lies along, all of its width.
    for (const int i : spur.stones) {
        if (brink[u(i)] && !mine[u(i)]) ground.push_back(i);
        if (brink[u(i)] || mine[u(i)] || cell(i) != Cell::Ground || known(i)) continue;
        all_round(i, [&](int k) { up[u(i)] = std::max(up[u(i)], stones[u(k)] && (mine[u(k)] || brink[u(k)]) ? up[u(k)] : 0.0f); });
        ground.push_back(i);
    }
    for (const int i : ground) {
        if (up[u(i)] < 0.05f) continue;
        height_[u(i)] = spur.field + up[u(i)];
        ramp_[u(i)] = 1;
    }
    for (const int k : spur.rock) runs_[u(run_of_[u(k)])].round = false;
}

// Two maps draw no edge along their border. Where a ground of one lies a few tiles off that of
// the other no wall stands between them: the one he may not enter leans over to it.
void PlanDecoder::lean_to_neighbours() {
    constexpr float kLeast = 0.75f, kMost = 4.5f, kSlope = 0.4f;  // tiles; tiles a cell
    const auto lined = [&](int i) { return behind(i) || rim_[u(i)] != 0 || in_.rim[u(i)] != 0 || cut_[u(i)] != 0; };
    const auto plain = [&](int i) { return (cell(i) == Cell::Open || cell(i) == Cell::Ground) && surface_[u(i)] >= 0 && !lined(i) && in_.specks[u(i)] < 2; };
    const auto leans_here = [&](int i) { return cell(i) == Cell::Ground && surface_[u(i)] >= 0 && !lined(i) && !known(i); };
    if (in_.of_map.empty()) return;
    std::vector<int> down, up;
    std::vector<float> height = height_;
    for (int i = 0; i < n_; ++i) {
        if (!leans_here(i) || !plain(i)) continue;
        around(i, [&](int k) {
            const float off = height_[u(k)] - height_[u(i)];
            if (!plain(k) || !parts_maps(i, k) || std::abs(off) < kLeast || std::abs(off) > kMost) return;
            const float to = height_[u(i)] + (leans_here(k) ? 0.5f * off : off);
            height[u(i)] = off < 0.0f ? std::min(height[u(i)], to) : std::max(height[u(i)], to);
            (off < 0.0f ? down : up).push_back(i);
        });
    }
    const auto spread = [&](std::vector<int> queue, float sign) {
        for (std::size_t head = 0; head < queue.size(); ++head) {
            const int i = queue[head];
            ramp_[u(i)] = 1;
            around(i, [&](int k) {
                if (!leans_here(k) || surface_[u(k)] != surface_[u(i)] || sign * (height[u(k)] - height[u(i)]) <= kSlope + 0.01f) return;
                height[u(k)] = height[u(i)] + sign * kSlope;
                queue.push_back(k);
            });
        }
    };
    spread(std::move(down), 1.0f);
    spread(std::move(up), -1.0f);
    height_ = std::move(height);
}

// Whether so many cells of blocked ground lie one behind the other from here, level.
bool PlanDecoder::goes_on_level(int i, int step, int cells) const {
    for (int k = 1; k < cells; ++k) {
        const int there = i + k * step;
        const bool in_line = there >= 0 && there < n_ && (there % w_ == i % w_ || there / w_ == i / w_);
        if (!in_line || cell(there) != Cell::Ground || std::abs(height_[u(there)] - height_[u(i)]) >= 1.0f) return false;
    }
    return true;
}

// Only differences are measured, so where zero lies is free but for what is known: each group of
// surfaces that anything ties together puts its largest one on a whole
// level. Rounded about any other zero, a rise of 3 can come out as 2.
void PlanDecoder::rest_on_whole_levels() {
    std::vector<int> group(u(surfaces_), 0), size(u(surfaces_), 0);
    for (int s = 0; s < surfaces_; ++s) group[u(s)] = s;
    const std::function<int(int)> root = [&](int s) {
        while (group[u(s)] != s) s = group[u(s)] = group[u(group[u(s)])];
        return s;
    };
    for (const Link& l : links_) group[u(root(surface_[u(l.a)]))] = root(surface_[u(l.b)]);
    for (int i = 0; i < n_; ++i) {
        const int a = stands_on_[u(i)];
        if (surface_[u(i)] >= 0) ++size[u(surface_[u(i)])];
        if (a < 0) continue;
        around(i, [&](int k) {
            const int b = stands_on_[u(k)];
            if (b >= 0) group[u(root(surface_[u(a)]))] = root(surface_[u(b)]);
        });
    }
    std::vector<int> largest(u(surfaces_), -1);
    for (int s = 0; s < surfaces_; ++s) {
        int& best = largest[u(root(s))];
        if (best < 0 || size[u(s)] > size[u(best)]) best = s;
    }
    std::vector<std::vector<float>> heights(u(surfaces_));
    for (int i = 0; i < n_; ++i) {
        const int s = surface_[u(i)];
        if (s >= 0 && largest[u(root(s))] == s) heights[u(s)].push_back(height_[u(i)]);
    }
    std::vector<float> shift(u(surfaces_), 0.0f);
    for (int s = 0; s < surfaces_; ++s) {
        std::vector<float>& h = heights[u(s)];
        if (h.empty()) continue;
        std::nth_element(h.begin(), h.begin() + static_cast<std::ptrdiff_t>(h.size() / 2), h.end());
        shift[u(root(s))] = std::round(h[h.size() / 2]) - h[h.size() / 2];
    }
    for (int i = 0; i < n_; ++i) {
        if (known(i)) shift[u(root(surface_[u(i)]))] = 0.0f;
    }
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0) height_[u(i)] += shift[u(root(surface_[u(i)]))];
    }
}

// Unknowns of cells that join up inside one small square, as one.
std::vector<int> PlanDecoder::gather_blocks(const std::vector<int>& unknown, int count, int* blocks) const {
    constexpr int kBlock = 4;
    std::vector<int> block_of(u(count), -1);
    std::vector<int> queue;
    for (int start = 0; start < n_; ++start) {
        if (unknown[u(start)] < 0 || block_of[u(unknown[u(start)])] >= 0) continue;
        const int id_here = (*blocks)++;
        block_of[u(unknown[u(start)])] = id_here;
        queue.assign(1, start);
        const int bx = start % w_ / kBlock, by = start / w_ / kBlock;
        while (!queue.empty()) {
            const int i = queue.back();
            queue.pop_back();
            around(i, [&](int k) {
                if (surface_[u(k)] != surface_[u(start)] || k % w_ / kBlock != bx || k / w_ / kBlock != by) return;
                if (block_of[u(unknown[u(k)])] >= 0) return;
                block_of[u(unknown[u(k)])] = id_here;
                queue.push_back(k);
            });
        }
    }
    return block_of;
}

// Edges between the same two unknowns, as one.
std::vector<Edge> PlanDecoder::merge_edges(std::vector<Edge> edges) {
    std::erase_if(edges, [](const Edge& e) { return e.a == e.b || e.weight <= 0.0f; });
    for (Edge& e : edges) {
        if (e.a < e.b) continue;
        std::swap(e.a, e.b);
        e.rise = -e.rise;
    }
    std::sort(edges.begin(), edges.end(),
              [](const Edge& p, const Edge& q) { return p.a != q.a ? p.a < q.a : p.b < q.b; });
    std::vector<Edge> merged;
    for (const Edge& e : edges) {
        if (merged.empty() || merged.back().a != e.a || merged.back().b != e.b) {
            merged.push_back(e);
            continue;
        }
        Edge& m = merged.back();
        const float weight = m.weight + e.weight;
        m.rise = (m.rise * m.weight + e.rise * e.weight) / weight;
        m.weight = weight;
    }
    return merged;
}

// Whole levels where a surface is level already, and even ramps, never
// steeper than a tile a step, between them.
void PlanDecoder::flatten_floors() {
    constexpr float kLevel = 0.14f;  // tiles per cell: lies flat
    constexpr int kPlateau = 30;     // cells
    constexpr float kFlat = 0.12f;   // tiles off a whole level: too little to be a slope
    constexpr float kClimbs = 0.3f;  // tiles to the next cell
    const std::vector<float> solved = height_;
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && !bends_[u(surface_[u(i)])]) height_[u(i)] = std::round(height_[u(i)]);
    }
    const auto bending = [&](int i) { return surface_[u(i)] >= 0 && bends_[u(surface_[u(i)])] != 0 && !leans(i); };
    std::vector<std::uint8_t> level(u(n_), 0), settled(u(n_), 0), seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!bending(i)) continue;
        level[u(i)] = 1;
        around(i, [&](int k) {
            if (surface_[u(k)] == surface_[u(i)] && std::abs(height_[u(k)] - height_[u(i)]) >= kLevel) level[u(i)] = 0;
        });
    }
    // A bank is as high as the water where he walks into that.
    for (int i = 0; i < n_; ++i) {
        if (!ford_[u(i)]) continue;
        around(i, [&](int k) {
            if (!is_bank(k)) return;
            height_[u(k)] = height_[u(i)];
            level[u(k)] = 0;
            settled[u(k)] = 1;
        });
    }
    for (int i = 0; i < n_; ++i) {
        if (!known(i) || !bending(i)) continue;
        settled[u(i)] = 1;
        if (std::abs(height_[u(i)] - std::round(height_[u(i)])) > 0.01f) level[u(i)] = 0;
    }
    std::vector<std::vector<int>> fields;
    for (int i = 0; i < n_; ++i) {
        if (!level[u(i)] || seen[u(i)]) continue;
        fields.push_back(flood(i, &seen, [&](int k) { return level[u(k)] != 0 && surface_[u(k)] == surface_[u(i)]; }, [](int) {}));
        if (static_cast<int>(fields.back().size()) < kPlateau) fields.pop_back();
    }
    const std::vector<std::uint8_t> round_cliff = leave_inner_cliffs(&fields, solved);
    const std::vector<float> lies = level_fields(fields, solved, bending);
    for (std::size_t f = 0; f < fields.size(); ++f) {
        for (const int k : fields[f]) {
            height_[u(k)] = std::round(lies[f]);
            settled[u(k)] = 1;
        }
    }
    std::vector<std::uint8_t> dead_end = find_dead_ends(solved, [&](int i) { return bending(i) && settled[u(i)] == 0; });
    for (int i = 0; i < n_; ++i) dead_end[u(i)] |= round_cliff[u(i)];
    std::vector<int> unknown(u(n_), -1);
    std::vector<float> x;
    std::vector<Edge> edges;
    const auto node = [&](int i) {
        if (unknown[u(i)] < 0) {
            unknown[u(i)] = static_cast<int>(x.size());
            x.push_back(height_[u(i)]);
        }
        return unknown[u(i)];
    };
    for (int i = 0; i < n_; ++i) {
        if (!bending(i)) continue;
        for (const int k : {i % w_ + 1 < w_ ? i + 1 : -1, i + w_ < n_ ? i + w_ : -1}) {
            if (k < 0 || surface_[u(k)] != surface_[u(i)] || (settled[u(i)] && settled[u(k)])) continue;
            const bool as_solved = dead_end[u(i)] != 0 || dead_end[u(k)] != 0;
            edges.push_back({node(i), node(k), 1.0f, as_solved ? solved[u(i)] - solved[u(k)] : 0.0f});
        }
    }
    // Settled fields are held where they are by a stiff tie to a ground node.
    const int ground = static_cast<int>(x.size());
    x.push_back(0.0f);
    for (int i = 0; i < n_; ++i) {
        if (unknown[u(i)] >= 0 && settled[u(i)]) edges.push_back({unknown[u(i)], ground, 100.0f, height_[u(i)]});
    }
    if (!edges.empty()) solve_differences(edges, &x, 400);
    for (int i = 0; i < n_; ++i) {
        if (unknown[u(i)] >= 0 && !settled[u(i)]) height_[u(i)] = x[u(unknown[u(i)])] - x[u(ground)];
    }
    // The cells right at such a cliff gave way more than the ground behind them.
    constexpr int kEven = 12;  // rounds
    smooth_out([&](int i) { return round_cliff[u(i)] != 0 && settled[u(i)] == 0 && !known(i); }, kEven);
    follow_floors(solved);
    limit_slopes();
    for (const auto& [patch, beside] : level_with_) {
        for (int i = 0; i < n_; ++i) {
            if (surface_[u(i)] == patch) height_[u(i)] = height_[u(beside)];
        }
    }
    for (const auto& [strip, road] : verge_) height_[u(strip)] = height_[u(road)];
    hold_known();
    ramp_.assign(u(n_), 0);
    const std::vector<float> laid = height_;
    const auto climbs = [&](int i) {  // up on one side and down on another
        float up = 0.0f, down = 0.0f;
        around(i, [&](int k) {
            if (surface_[u(k)] != surface_[u(i)]) return;
            up = std::max(up, laid[u(k)] - laid[u(i)]);
            down = std::max(down, laid[u(i)] - laid[u(k)]);
        });
        return std::min(up, down) >= kClimbs;
    };
    for (int i = 0; i < n_; ++i) {
        if (bending(i)) {
            const float level_here = std::round(height_[u(i)]);
            const bool flat = std::abs(height_[u(i)] - level_here) < kFlat && !climbs(i);
            if (flat) height_[u(i)] = level_here;
            ramp_[u(i)] = !flat;
        }
        if (!kerb_[u(i)]) continue;
        around(i, [&](int k) {
            if (open(k)) height_[u(i)] = std::floor(height_[u(k)] + 0.5f) + 1.0f;
        });
    }
}

float PlanDecoder::middle_of(const std::vector<int>& cells) const {
    std::vector<float> heights;
    for (const int k : cells) heights.push_back(height_[u(k)]);
    return median(std::move(heights));
}

// A cliff may stand in the middle of a field, that goes round both its ends. Level all
// over that would leave nothing of it: as far as the ground was solved to rise to its top
// and to fall to its foot it is no part of the field, and does so.
std::vector<std::uint8_t> PlanDecoder::leave_inner_cliffs(std::vector<std::vector<int>>* fields, const std::vector<float>& solved) const {
    constexpr int kNear = 8, kFar = 30, kFew = 4;  // cells from a cliff to its field; steps from it; columns
    constexpr float kTall = 1.5f, kOff = 0.3f;     // tiles
    std::vector<int> field_of(u(n_), -1), far(u(n_), 0), queue;
    std::vector<float> lies;
    for (const std::vector<int>& field : *fields) {
        for (const int k : field) {
            field_of[u(k)] = static_cast<int>(lies.size());
            queue.push_back(k);
        }
        lies.push_back(middle_of(field));
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const int i = queue[head];
        around(i, [&](int k) {
            if (far[u(i)] >= kNear || field_of[u(k)] >= 0 || surface_[u(k)] != surface_[u(i)]) return;
            field_of[u(k)] = field_of[u(i)];
            far[u(k)] = far[u(i)] + 1;
            queue.push_back(k);
        });
    }
    std::vector<const Link*> inner;
    for (const Link& l : links_) {
        const bool cliff = l.bound == Link::Bound::AtMost && l.rise >= static_cast<float>(kMinFaceRows) && solved[u(l.a)] - solved[u(l.b)] >= kTall;
        if (cliff && field_of[u(l.a)] >= 0 && field_of[u(l.a)] == field_of[u(l.b)]) inner.push_back(&l);
    }
    std::vector<std::uint8_t> round(u(n_), 0);
    queue.clear();
    for (const Link* l : inner) {
        const auto beside = std::count_if(inner.begin(), inner.end(), [&](const Link* o) {
            return std::abs(o->a % w_ - l->a % w_) < kFew && std::abs(o->a / w_ - l->a / w_) < kFew;
        });
        if (beside < kFew) continue;
        for (const int k : {l->a, l->b}) {
            if (round[u(k)] == 0) queue.push_back(k);
            round[u(k)] = 1;
        }
    }
    std::fill(far.begin(), far.end(), 0);
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const int i = queue[head];
        around(i, [&](int k) {
            if (far[u(i)] >= kFar || round[u(k)] != 0 || field_of[u(k)] != field_of[u(i)] || std::abs(solved[u(k)] - lies[u(field_of[u(k)])]) < kOff) return;
            round[u(k)] = 1;
            far[u(k)] = far[u(i)] + 1;
            queue.push_back(k);
        });
    }
    for (std::vector<int>& field : *fields) std::erase_if(field, [&](int k) { return round[u(k)] != 0; });
    std::erase_if(*fields, [](const std::vector<int>& field) { return field.empty(); });
    return round;
}

// Between two level fields a floor climbs evenly from one to the other. A wide part of it
// that leads off from a single one would by that lie as low as that field. If it is
// reached over a steep place only and was solved tiles higher or lower, that is a way up
// to another level, and stays as steep as solved; one that just leans does lie flat.
template <typename Loose>
std::vector<std::uint8_t> PlanDecoder::find_dead_ends(const std::vector<float>& solved, Loose loose) const {
    constexpr float kTall = 3.0f, kEasy = 0.4f;  // tiles; tiles a cell
    constexpr std::size_t kWide = 40;             // cells
    std::vector<std::uint8_t> found(u(n_), 0), seen(u(n_), 0), reached(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!loose(i) || seen[u(i)]) continue;
        std::vector<float> field, was;
        std::vector<int> easy;  // cells he gets to from the field without a steep step
        const std::vector<int> part = flood(i, &seen, [&](int k) { return loose(k) && surface_[u(k)] == surface_[u(i)]; }, [&](int k) {
            if (surface_[u(k)] != surface_[u(i)]) return;
            field.push_back(height_[u(k)]);
            was.push_back(solved[u(k)]);
            easy.push_back(k);
        });
        if (field.empty() || *std::max_element(field.begin(), field.end()) - *std::min_element(field.begin(), field.end()) >= 0.5f) continue;
        for (std::size_t head = 0; head < easy.size(); ++head) {
            around(easy[head], [&](int k) {
                if (!loose(k) || surface_[u(k)] != surface_[u(i)] || reached[u(k)] || std::abs(solved[u(k)] - solved[u(easy[head])]) >= kEasy) return;
                reached[u(k)] = 1;
                easy.push_back(k);
            });
        }
        const float beside = median(was);
        std::size_t beyond = 0;
        for (const int k : part) beyond += reached[u(k)] == 0 && std::abs(solved[u(k)] - beside) >= kTall;
        if (beyond < kWide) continue;
        for (const int k : part) found[u(k)] = 1;
    }
    return found;
}

// How high each wide field lies, level. It may have been solved to fall a few tiles from
// one of its ends to the other, too little to see anywhere. With each at its own middle all
// of that would add to the step where two of them meet: that one stays as solved, on his
// way from one to the other and at the cliffs between them. A way that falls gently, and
// little in all, is drawn as no slope and is none, but where there is a cliff between the
// two as well. Pools he walks into stay where they are.
template <typename Bending>
std::vector<float> PlanDecoder::level_fields(const std::vector<std::vector<int>>& fields, const std::vector<float>& solved, const Bending& bending) const {
    constexpr int kNear = 8;         // cells from the ground at a cliff to the field it is part of
    constexpr float kGentle = 0.3f, kLittle = 3.0f;  // tiles a cell; tiles
    constexpr int kFewColumns = 4;                    // of a cliff
    constexpr float kBridge = 20.0f;  // how firm that is, for a cell on his way or a column of rock
    std::vector<float> lies;
    std::vector<std::uint8_t> stays;  // it is known where the field lies
    std::vector<int> field_of(u(n_), -1), from(u(n_), -1), far(u(n_), 0), queue;
    for (std::size_t f = 0; f < fields.size(); ++f) {
        std::vector<int> there;
        std::copy_if(fields[f].begin(), fields[f].end(), std::back_inserter(there), [&](int k) { return known(k); });
        stays.push_back(!there.empty());
        lies.push_back(middle_of(there.empty() ? fields[f] : there));
        for (const int k : fields[f]) {
            field_of[u(k)] = static_cast<int>(f);
            from[u(k)] = k;
            queue.push_back(k);
        }
    }
    const int still = static_cast<int>(lies.size());
    std::vector<Edge> steps;
    std::map<std::pair<int, int>, std::vector<float>> met;  // two fields: every step between them
    const auto meet = [&](int a, int b, float weight, float rise) {
        const int f = field_of[u(a)], g = field_of[u(b)];
        if (f == g) return;
        steps.push_back({f, g, weight, rise - (lies[u(f)] - lies[u(g)])});
        met[std::minmax(f, g)].push_back(std::abs(rise));
    };
    const auto from_pool = [&](int a, int pool) {
        const int f = field_of[u(a)];
        steps.push_back({f, still, 1.0f, height_[u(pool)] + solved[u(a)] - solved[u(pool)] - lies[u(f)]});
    };
    std::vector<std::uint8_t> waded(u(surfaces_), 0);
    for (int i = 0; i < n_; ++i) {
        if (ford_[u(i)]) waded[u(surface_[u(i)])] = 1;
    }
    struct Way {
        int a = 0, b = 0;
        float rise = 0.0f;
        bool gentle = false;
    };
    std::vector<Way> ways;
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const int i = queue[head];
        around(i, [&](int k) {
            if (ford_[u(k)] && is_bank(i)) from_pool(from[u(i)], k);
            if (!bending(k) || surface_[u(k)] != surface_[u(i)]) return;
            if (from[u(k)] < 0) {
                from[u(k)] = from[u(i)];
                field_of[u(k)] = field_of[u(i)];
                far[u(k)] = far[u(i)] + 1;
                queue.push_back(k);
            } else if (k > i) {
                const float rise = solved[u(from[u(i)])] - solved[u(from[u(k)])];
                ways.push_back({i, k, rise, std::abs(rise) < std::min(kLittle, kGentle * static_cast<float>(far[u(i)] + far[u(k)] + 1))});
            }
        });
    }
    const auto of_field = [&](int k) { return from[u(k)] >= 0 && far[u(k)] <= kNear; };
    std::map<std::pair<int, int>, int> cliffs;  // two fields: the columns of rock between them
    const auto parted = [&](int a, int b) { return std::minmax(field_of[u(a)], field_of[u(b)]); };
    for (const Link& l : links_) {
        const bool cliff = l.bound == Link::Bound::AtMost && l.rise >= static_cast<float>(kMinFaceRows);
        if ((!cliff && !l.overlap) || !of_field(l.a)) continue;
        if (of_field(l.b)) {
            meet(l.a, l.b, 1.0f, solved[u(l.a)] - solved[u(l.b)]);
            cliffs[parted(l.a, l.b)] += cliff;
        } else if (cliff && waded[u(surface_[u(l.b)])]) {
            from_pool(l.a, l.b);
        }
    }
    for (const Way& w : ways) meet(w.a, w.b, 1.0f, w.gentle && cliffs[parted(w.a, w.b)] < kFewColumns ? 0.0f : w.rise);
    for (const Deck& d : decks_) {
        for (const int k : d.banks) {
            if (of_field(d.banks[0]) && of_field(k)) meet(d.banks[0], k, kBridge, solved[u(from[u(d.banks[0])])] - solved[u(from[u(k)])]);
        }
    }
    constexpr float kStays = 1000.0f;
    for (std::size_t f = 0; f < lies.size(); ++f) {
        if (stays[f] != 0) steps.push_back({static_cast<int>(f), still, kStays, 0.0f});
    }
    std::vector<float> moved(lies.size() + 1, 0.0f);
    if (!steps.empty()) solve_differences(merge_edges(std::move(steps)), &moved, 200);
    // Two that meet level lie at one height, or halves would come out a tile apart.
    std::vector<int> one(lies.size());
    for (std::size_t f = 0; f < lies.size(); ++f) {
        lies[f] += moved[f] - moved[u(still)];
        one[f] = static_cast<int>(f);
    }
    const auto root = [&](int f) {
        while (one[u(f)] != f) f = one[u(f)] = one[u(one[u(f)])];
        return f;
    };
    for (const auto& [pair, rises] : met) {
        if (median(rises) < 0.5f && std::abs(lies[u(pair.first)] - lies[u(pair.second)]) < 1.0f) one[u(root(pair.first))] = root(pair.second);
    }
    std::vector<float> sum(lies.size(), 0.0f), cells(lies.size(), 0.0f);
    for (std::size_t f = 0; f < lies.size(); ++f) {
        const float size = static_cast<float>(fields[f].size()) * (stays[f] != 0 ? kStays : 1.0f);
        sum[u(root(static_cast<int>(f)))] += lies[f] * size;
        cells[u(root(static_cast<int>(f)))] += size;
    }
    for (std::size_t f = 0; f < lies.size(); ++f) lies[f] = sum[u(root(static_cast<int>(f)))] / cells[u(root(static_cast<int>(f)))];
    return lies;
}

// Laid level, a floor comes to lie higher or lower than it was solved. Ledges, pools
// and tops keep their places on it: each moves as far as what it is tied to does. Not
// a pool he walks into, which the floor has gone by; and the ends of a bridge as one.
void PlanDecoder::follow_floors(const std::vector<float>& solved) {
    constexpr int kSettles = 60;
    std::vector<int> group(u(surfaces_));
    for (int s = 0; s < surfaces_; ++s) group[u(s)] = s;
    const auto root = [&](int s) {
        while (group[u(s)] != s) s = group[u(s)] = group[u(group[u(s)])];
        return s;
    };
    std::vector<std::uint8_t> held = known_surfaces();
    for (int i = 0; i < n_; ++i) {
        if (surface_[u(i)] >= 0 && (ford_[u(i)] || bends_[u(surface_[u(i)])])) held[u(surface_[u(i)])] = 1;
    }
    constexpr float kUnmoved = 1e6f;
    std::vector<float> moved(u(surfaces_), kUnmoved);  // per group
    const auto by = [&](int cell) { return held[u(surface_[u(cell)])] ? height_[u(cell)] - solved[u(cell)] : moved[u(root(surface_[u(cell)]))]; };
    for (const Deck& d : decks_) {
        int first = -1;
        for (const int k : d.banks) {
            const int s = surface_[u(k)];
            if (held[u(s)]) continue;
            if (first >= 0) group[u(root(s))] = root(first);
            first = s;
        }
    }
    // So do a beach and its sea, and whatever else was solved to lie level.
    constexpr float kLevel = 0.6f;  // tiles
    for (const Link& l : links_) {
        const int a = surface_[u(l.a)], b = surface_[u(l.b)];
        if (l.bound != Link::Bound::About || l.rise != 0.0f || held[u(a)] || held[u(b)] || std::abs(solved[u(l.a)] - solved[u(l.b)]) >= kLevel) continue;
        group[u(root(a))] = root(b);
    }
    std::vector<std::uint8_t> settled(u(surfaces_), 0);  // groups at a bridge from a floor
    for (const Deck& d : decks_) {
        const auto floor = std::find_if(d.banks.begin(), d.banks.end(), [&](int k) { return held[u(surface_[u(k)])] != 0; });
        const auto other = std::find_if(d.banks.begin(), d.banks.end(), [&](int k) { return held[u(surface_[u(k)])] == 0; });
        if (floor == d.banks.end() || other == d.banks.end()) continue;
        const auto g = u(root(surface_[u(*other)]));
        settled[g] = 1;
        moved[g] = height_[u(*floor)] - solved[u(*other)];
    }
    for (const Link& l : links_) {  // nor does a bar of blocked ground part two floors
        const bool of_a = held[u(surface_[u(l.a)])] != 0, of_b = held[u(surface_[u(l.b)])] != 0;
        if (!is_one_floor(l) || of_a == of_b) continue;
        const int floor = of_a ? l.a : l.b, other = of_a ? l.b : l.a;
        const auto g = u(root(surface_[u(other)]));
        if (settled[g] != 0) continue;
        settled[g] = 1;
        moved[g] = height_[u(floor)] - solved[u(other)];
    }
    std::vector<std::vector<std::pair<int, float>>> tied(u(surfaces_));  // per group: a cell, how firmly
    for (const Edge& t : ties_) {
        const int a = surface_[u(t.a)], b = surface_[u(t.b)];
        if (root(a) == root(b) || t.weight <= 0.0f) continue;
        if (!held[u(a)] && !settled[u(root(a))]) tied[u(root(a))].emplace_back(t.b, t.weight);
        if (!held[u(b)] && !settled[u(root(b))]) tied[u(root(b))].emplace_back(t.a, t.weight);
    }
    const auto settle = [&] {
        for (int round = 0; round < kSettles; ++round) {
            for (std::size_t g = 0; g < tied.size(); ++g) {
                float sum = 0.0f, weight = 0.0f;
                for (const auto& [cell, firmly] : tied[g]) {
                    if (settled[g] || by(cell) >= kUnmoved) continue;
                    sum += firmly * by(cell);
                    weight += firmly;
                }
                if (weight > 0.0f) moved[g] = sum / weight;
            }
        }
    };
    settle();
    const std::vector<float> shares = keep_shares(solved, [&](int cell) { return solved[u(cell)] + (by(cell) < kUnmoved ? by(cell) : 0.0f); });
    bool any = false;
    for (std::size_t s = 0; s < shares.size(); ++s) {
        const auto g = u(root(static_cast<int>(s)));
        if (shares[s] == kFree || held[s] || settled[g]) continue;
        moved[g] = shares[s];
        settled[g] = 1;
        any = true;
    }
    if (any) settle();
    for (int i = 0; i < n_; ++i) {
        const int s = surface_[u(i)];
        if (s >= 0 && !held[u(s)] && by(i) < kUnmoved) height_[u(i)] = std::round(solved[u(i)] + by(i));
    }
    keep_below(held, root);
}

// What has to lie so far below something else may have been solved short of that by a part of
// a tile, and rounding makes a step of it that the picture has none of: it lies one lower.
template <typename Root>
void PlanDecoder::keep_below(const std::vector<std::uint8_t>& held, Root root) {
    std::map<std::pair<int, int>, std::vector<float>> lacks;  // tiles, by the surfaces of the two
    for (const Link& l : links_) {
        if (l.bound == Link::Bound::NotBelow) lacks[{surface_[u(l.a)], surface_[u(l.b)]}].push_back(l.rise - (height_[u(l.a)] - height_[u(l.b)]));
    }
    std::vector<std::uint8_t> lower(u(surfaces_), 0);  // groups
    for (const auto& [pair, tiles] : lacks) lower[u(root(pair.second))] |= median(tiles) >= 0.5f;
    for (int i = 0; i < n_; ++i) {
        const int s = surface_[u(i)];
        if (s >= 0 && !held[u(s)] && lower[u(root(s))]) height_[u(i)] -= 1.0f;
    }
}

// Two floors that something lies between may have moved by different amounts, and it with
// the one it is tied to more firmly, onto the level of the other. Where a cliff all but
// goes by that, as wide as the one on its other side, it keeps its share of the way
// between the two: per surface by how much that moves it, else kFree.
template <typename Now>
std::vector<float> PlanDecoder::keep_shares(const std::vector<float>& solved, Now now) const {
    constexpr std::size_t kFew = 4;              // columns
    constexpr float kSeen = 2.0f, kGone = 0.4f;  // tiles; the share of them left
    struct Cliff {
        std::vector<float> rise, across;  // per column: how tall it was solved, and how high the ground beyond it lies now
        bool gone(float rises, const Cliff& other) const {
            return rise.size() >= kFew && 4 * rise.size() >= 3 * other.rise.size() && median(rise) >= kSeen && rises < kGone * median(rise);
        }
    };
    std::vector<Cliff> below(u(surfaces_)), above(u(surfaces_));
    std::vector<int> any(u(surfaces_), -1);  // a cell of each
    for (const Link& l : links_) {
        const auto a = u(surface_[u(l.a)]), b = u(surface_[u(l.b)]);
        if (a == b || l.bound != Link::Bound::AtMost || l.rise < static_cast<float>(kMinFaceRows)) continue;
        const float rise = solved[u(l.a)] - solved[u(l.b)];
        below[a].rise.push_back(rise);
        below[a].across.push_back(now(l.b));
        above[b].rise.push_back(rise);
        above[b].across.push_back(now(l.a));
        any[a] = l.a;
        any[b] = l.b;
    }
    std::vector<float> share(u(surfaces_), kFree);
    for (std::size_t s = 0; s < share.size(); ++s) {
        if (below[s].rise.empty() || above[s].rise.empty()) continue;
        const float foot = median(below[s].across), top = median(above[s].across), at = now(any[s]);
        const float down = median(below[s].rise), up = median(above[s].rise);
        if (down <= 0.0f || up <= 0.0f || top <= foot || !(below[s].gone(at - foot, above[s]) || above[s].gone(top - at, below[s]))) continue;
        share[s] = foot + (top - foot) * down / (down + up) - solved[u(any[s])];
    }
    return share;
}

// How much ground climbs from one cell to the next at the most: a tile in a gorge, and
// less where it is wide, or a meadow would have a bank across it that no map draws.
float PlanDecoder::steepest(int i, int k) const {
    constexpr float kNarrow = 2.0f, kWide = 6.0f, kMeadow = 0.35f;  // cells to its side; tiles
    const float width = std::max(width_[u(i)], width_[u(k)]);
    return 1.0f - (1.0f - kMeadow) * std::clamp((width - kNarrow) / (kWide - kNarrow), 0.0f, 1.0f);
}

// The mean of the lowest and the highest surface through these heights that
// climb no steeper than that, once they are no further from a ford than it
// allows and no lower than the water beside them. The ends of a bridge are level.
void PlanDecoder::limit_slopes() {
    const auto bending = [&](int i) { return surface_[u(i)] >= 0 && bends_[u(surface_[u(i)])] != 0; };
    std::vector<int> bank_of(u(n_), -1);  // per cell: the bridge it is an end of
    for (std::size_t d = 0; d < decks_.size(); ++d) {
        for (const int k : decks_[d].banks) bank_of[u(k)] = static_cast<int>(d);
    }
    const auto spread = [&](std::vector<float>* field, float sign) {
        using Item = std::pair<float, int>;
        std::priority_queue<Item, std::vector<Item>, std::greater<>> queue;
        for (int i = 0; i < n_; ++i) {
            if (bending(i) || ford_[u(i)] || bank_of[u(i)] >= 0) queue.push({sign * (*field)[u(i)], i});
        }
        while (!queue.empty()) {
            const float value = queue.top().first;
            const int i = queue.top().second;
            queue.pop();
            if (value > sign * (*field)[u(i)]) continue;
            const auto reach = [&](int k, float there) {
                if (there >= sign * (*field)[u(k)]) return;
                (*field)[u(k)] = sign * there;
                queue.push({there, k});
            };
            around(i, [&](int k) {
                if (surface_[u(k)] == surface_[u(i)] || (ford_[u(i)] && is_bank(k))) reach(k, value + steepest(i, k));
            });
            if (bank_of[u(i)] < 0) continue;
            for (const int k : decks_[u(bank_of[u(i)])].banks) reach(k, value);
        }
    };
    const auto apply = [&](std::vector<float> low, std::vector<float> high, auto pick) {
        spread(&low, 1.0f);
        spread(&high, -1.0f);
        for (int i = 0; i < n_; ++i) {
            if (bending(i) && !known(i)) height_[u(i)] = pick(i, low[u(i)], high[u(i)]);
        }
    };
    constexpr float kAnywhere = 1e6f;
    std::vector<float> below(u(n_), kAnywhere), above(u(n_), -kAnywhere);
    for (int i = 0; i < n_; ++i) {
        if (ford_[u(i)] || known(i) || (bank_of[u(i)] >= 0 && !bending(i))) below[u(i)] = above[u(i)] = height_[u(i)];
        if (surface_kind(i) != Cell::Water) continue;
        around(i, [&](int k) {
            if (bending(k)) above[u(k)] = std::max(above[u(k)], height_[u(i)]);
        });
    }
    std::vector<std::uint8_t> between(u(surfaces_), 0);  // of fords too far apart
    apply(std::move(below), std::move(above), [&](int i, float most, float least) {
        if (least > most) between[u(surface_[u(i)])] = 1;
        return std::max(least, std::min(most, height_[u(i)]));
    });
    apply(height_, height_, [](int, float low, float high) { return 0.5f * (low + high); });
    std::vector<std::uint8_t> seen(u(n_), 0);
    for (int i = 0; i < n_; ++i) {
        if (!ford_[u(i)] || seen[u(i)]) continue;
        bool torn = false;
        const std::vector<int> ford = flood(i, &seen, [&](int k) { return ford_[u(k)] != 0; }, [&](int k) {
            torn = torn || (is_bank(k) && between[u(surface_[u(k)])] != 0);
        });
        if (torn) torn_.insert(torn_.end(), ford.begin(), ford.end());
    }
}

}  // namespace log2v::detail
