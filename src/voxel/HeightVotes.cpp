// HeightModel column-run cliff votes, maximum spanning forest, valley/chasm
// resolution, neighbour propagation, and per-cell level memory commitment.
#include "voxel/HeightSolve.h"

#include <algorithm>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <numeric>
#include <tuple>
#include <utility>
#include <vector>

#include "core/Env.h"

namespace log2v::detail {
namespace {

// Widest object belt (in cells) a vote-less region looks across for its level.
constexpr int kFarNeighbourReach = 12;
// Standard rock cliff rise (tiles) for a sealed over-walker mesa whose rims
// cannot be measured directly (canyon walls in areas 45 and 48 vote 7-8).
constexpr int kOverMesaRise = 8;

using VoteMap = std::map<std::pair<int, int>, std::map<int, int>>;

struct UnionFind {
    std::vector<int> parent;
    explicit UnionFind(int n) : parent(static_cast<std::size_t>(n)) {
        std::iota(parent.begin(), parent.end(), 0);
    }
    int find(int a) {
        while (parent[a] != a) {
            parent[a] = parent[parent[a]];
            a = parent[a];
        }
        return a;
    }
    bool unite(int a, int b) {
        a = find(a);
        b = find(b);
        if (a == b) return false;
        parent[std::max(a, b)] = std::min(a, b);
        return true;
    }
};

int histogram_mode(const std::map<int, int>& histogram) {
    int best = 0, best_count = -1;
    for (const auto& [value, count] : histogram) {
        if (count > best_count) {
            best_count = count;
            best = value;
        }
    }
    return best;
}

struct FaceRunVote {
    int x, ya, yb;
    int above, below;
    int run;
};

void scan_column_face_votes(HeightSolveState& s, VoteMap* votes, VoteMap* vote_columns,
                            std::map<std::pair<int, int>, int>* thin_rim_columns,
                            std::vector<FaceRunVote>* runs_out) {
    const int w = s.w, h = s.h;
    auto along_steep_edge = [&](int x, int ya, int yb, int above, int below) {
        for (int y = ya + HeightModel::kMaxRimSlope; y <= yb; ++y) {
            const int reach = (y - ya) / HeightModel::kMaxRimSlope;
            for (const int dir : {-1, 1}) {
                for (int d = 1, nx = x + dir; d <= reach && nx >= 0 && nx < w; ++d, nx += dir) {
                    const int k = y * w + nx;
                    if (!s.known[k]) break;
                    if (s.wall[k]) continue;
                    const int r = s.region[k];
                    if (r == above || (r != below && s.sizes[r] > HeightModel::kMaxPassCells)) {
                        return true;
                    }
                    break;
                }
            }
        }
        return false;
    };
    auto interior_open_floor = [&](int gx, int gy) {
        if (!s.world.has_walk() || s.explicit_wall_cell[gy * w + gx]) return false;
        const WorldCell* c = s.world.cell(s.x0 + gx, s.y0 + gy);
        if (!c || c->entry[s.ground] == 0) return false;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (s.world.walk(s.x0 + gx + dx, s.y0 + gy + dy) != Walk::Open) return false;
            }
        }
        return true;
    };

    const bool debug_votes = env::debug_heights() == 3;
    for (int x = 0; x < w; ++x) {
        int y = 0;
        while (y < h) {
            const int i = y * w + x;
            if (!s.known[i] || !s.wall[i]) {
                ++y;
                continue;
            }
            const int ya = y;
            while (y < h && s.known[y * w + x] && s.wall[y * w + x]) ++y;
            const int yb = y - 1;
            if (ya == 0 || yb == h - 1) continue;
            const int above = s.region[(ya - 1) * w + x];
            const int below = s.region[(yb + 1) * w + x];
            if (above < 0 || below < 0 || above == below) continue;
            // Skip cave-mouth pass thresholds that run straight back into the upper region.
            if (s.outdoors_walk && s.pass_gap[(yb + 1) * w + x]) {
                int end = yb + 1;
                while (end < h && s.region[end * w + x] == below &&
                       s.world.walk(s.x0 + x, s.y0 + end) == Walk::Open) ++end;
                if (end < h && s.region[end * w + x] == above &&
                    s.world.walk(s.x0 + x, s.y0 + end) == Walk::Open) {
                    continue;
                }
            }
            // Ignore edge-fill border copies except copied south-border rock
            // directly below the map's south edge (the hanging cliff's foot).
            int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0;
            const bool south_foot_filler =
                s.world.filler(s.x0 + x, s.y0 + yb + 1) &&
                s.world.map_box(&mx0, &my0, &mx1, &my1) &&
                s.x0 + x >= mx0 && s.x0 + x < mx1 && s.y0 + ya >= my0 &&
                s.y0 + yb + 1 == my1;
            if (s.world.filler(s.x0 + x, s.y0 + ya - 1) ||
                (s.world.filler(s.x0 + x, s.y0 + yb + 1) && !south_foot_filler)) {
                continue;
            }
            if (s.sizes[above] < HeightModel::kMinVotingRegion ||
                s.sizes[below] < HeightModel::kMinVotingRegion) {
                continue;
            }
            int vote_ya = ya, vote_yb = yb;
            if (s.world.has_walk()) {
                int blocked_rows = 0;
                for (int k = ya; k <= yb; ++k) {
                    if (s.world.walk(s.x0 + x, s.y0 + k) == Walk::Blocked) ++blocked_rows;
                }
                if (blocked_rows < HeightModel::kMinFaceTiles) {
                    while (vote_yb >= ya && interior_open_floor(x, vote_yb)) --vote_yb;
                }
            }
            if (vote_yb - vote_ya + 1 < HeightModel::kMinFaceTiles) {
                ++(*thin_rim_columns)[{above, below}];
                continue;
            }
            if (s.over[vote_ya * w + x] && s.world.has_walk() &&
                s.world.walk(s.x0 + x, s.y0 + vote_ya - 1) == Walk::Open) {
                continue;
            }
            while (vote_ya <= vote_yb && s.over[vote_ya * w + x]) ++vote_ya;
            while (vote_yb >= vote_ya && s.over[vote_yb * w + x]) --vote_yb;
            const int run = vote_yb - vote_ya + 1;
            if (run < HeightModel::kMinFaceTiles || run > HeightModel::kMaxLift) continue;
            if (s.world.has_walk()) {
                int face_blocked = 0;
                for (int k = vote_ya; k <= vote_yb; ++k) {
                    if (s.world.walk(s.x0 + x, s.y0 + k) == Walk::Blocked) ++face_blocked;
                }
                if (face_blocked < HeightModel::kMinFaceTiles) {
                    ++(*thin_rim_columns)[{above, below}];
                    continue;
                }
            }
            if (along_steep_edge(x, vote_ya, vote_yb, above, below)) {
                if (debug_votes) {
                    std::fprintf(stderr, "  no vote x=%d rows %d..%d above=%d below=%d run=%d: steep edge\n",
                                 s.x0 + x, s.y0 + vote_ya, s.y0 + vote_yb, above, below, run);
                }
                continue;
            }
            const int lo = std::min(above, below), hi = std::max(above, below);
            const int signed_lift = (above == lo) ? run : -run;
            (*votes)[{lo, hi}][signed_lift] += run;
            ++(*vote_columns)[{lo, hi}][signed_lift];
            runs_out->push_back({x, vote_ya, vote_yb, above, below, run});
            if (debug_votes) {
                std::fprintf(stderr, "  vote x=%d rows %d..%d above=%d below=%d run=%d\n",
                             s.x0 + x, s.y0 + vote_ya, s.y0 + vote_yb, above, below, run);
            }
        }
    }
}

void filter_thin_rim_votes(VoteMap* votes, VoteMap* vote_columns,
                           const std::map<std::pair<int, int>, int>& thin_rim_columns,
                           std::vector<FaceRunVote>* runs_out) {
    const bool debug_votes = env::debug_heights() == 3;
    std::map<std::pair<int, int>, std::uint8_t> dropped_dirs;
    for (auto it = votes->begin(); it != votes->end();) {
        const auto [lo, hi] = it->first;
        auto& by_lift = it->second;
        auto& cols = (*vote_columns)[it->first];
        int pos_cols = 0, neg_cols = 0, pos_tall = 0, neg_tall = 0;
        for (const auto& [lift, count] : cols) {
            if (lift > 0) pos_cols += count;
            else if (lift < 0) neg_cols += count;
            if (lift >= 5) pos_tall += count;
            else if (lift <= -5) neg_tall += count;
        }
        // Thin-rim borders suppress stray cliff columns, not broad solid faces
        // (>= 8 columns of >= 5-row drops).
        const auto thin_pos = thin_rim_columns.find({lo, hi});
        const auto thin_neg = thin_rim_columns.find({hi, lo});
        const bool drop_pos = thin_pos != thin_rim_columns.end() && thin_pos->second > pos_cols && pos_tall < 8;
        const bool drop_neg = thin_neg != thin_rim_columns.end() && thin_neg->second > neg_cols && neg_tall < 8;
        if (drop_pos) dropped_dirs[{lo, hi}] = 1;
        if (drop_neg) dropped_dirs[{hi, lo}] = 1;
        if (drop_pos || drop_neg) {
            for (auto vit = by_lift.begin(); vit != by_lift.end();) {
                if ((drop_pos && vit->first > 0) || (drop_neg && vit->first < 0)) {
                    if (debug_votes) {
                        const int above = vit->first > 0 ? lo : hi;
                        const int below = vit->first > 0 ? hi : lo;
                        const int thin = vit->first > 0 ? thin_pos->second : thin_neg->second;
                        std::fprintf(stderr, "  drop vote %d->%d lift %d: %d thin-rim cols\n",
                                     above, below, std::abs(vit->first), thin);
                    }
                    cols.erase(vit->first);
                    vit = by_lift.erase(vit);
                } else {
                    ++vit;
                }
            }
        }
        if (by_lift.empty()) {
            vote_columns->erase(it->first);
            it = votes->erase(it);
        } else {
            ++it;
        }
    }
    if (!dropped_dirs.empty()) {
        runs_out->erase(
            std::remove_if(runs_out->begin(), runs_out->end(),
                           [&](const FaceRunVote& v) { return dropped_dirs.count({v.above, v.below}) != 0; }),
            runs_out->end());
    }
}

void select_vote_edges(const HeightSolveState& s, const VoteMap& votes, const VoteMap& vote_columns,
                       std::vector<HeightEdge>* edges_out) {
    const int w = s.w, h = s.h;
    const int region_count = static_cast<int>(s.sizes.size());
    std::vector<std::uint8_t> region_water(static_cast<std::size_t>(region_count), 0);
    std::vector<std::uint8_t> region_open(static_cast<std::size_t>(region_count), 0);
    int outside_cells = 0, open_ground_cells = 0;
    for (int i = 0; i < s.n; ++i) {
        if (s.outside[i]) {
            ++outside_cells;
        } else if (s.known[i] && s.region[i] >= 0) {
            if (s.ground_blend[i]) region_water[s.region[i]] = 1;
            const int x = i % w, y = i / w;
            if (!s.world.has_walk() || s.world.walk(s.x0 + x, s.y0 + y) == Walk::Open) {
                region_open[s.region[i]] = 1;
                ++open_ground_cells;
            }
        }
    }
    const bool indoors_void =
        outside_cells > 0 && outside_cells * HeightModel::kIndoorGroundPerVoid >= open_ground_cells;

    for (const auto& [pair, by_lift] : votes) {
        const auto& cols = vote_columns.at(pair);
        auto columns_near = [&](int lift) {
            int n = 0;
            for (const auto& [l, count] : cols) {
                if (std::abs(l - lift) <= 1) n += count;
            }
            return n;
        };
        // A firm face (kFirmColumns columns) beats a few long runs (e.g. a side
        // wall seen edge-on along an unseen border).
        int best_lift = 0, best_weight = -1;
        bool best_firm = false;
        for (const auto& [lift, weight] : by_lift) {
            int support = weight;
            const auto lower = by_lift.find(lift - 1);
            const auto upper = by_lift.find(lift + 1);
            if (lower != by_lift.end()) support += lower->second / 2;
            if (upper != by_lift.end()) support += upper->second / 2;
            const bool firm = columns_near(lift) >= HeightModel::kFirmColumns;
            if ((firm && !best_firm) ||
                (firm == best_firm &&
                 (support > best_weight ||
                  (support == best_weight && std::abs(lift) > std::abs(best_lift))))) {
                best_weight = support;
                best_lift = lift;
                best_firm = firm;
            }
        }
        const int columns = columns_near(best_lift);
        if (columns < 3 && std::abs(best_lift) <= HeightModel::kMinFaceTiles) continue;
        const int upper = best_lift > 0 ? pair.first : pair.second;
        const int lower = best_lift > 0 ? pair.second : pair.first;
        if (columns < 3 && region_water[upper] && !region_water[lower]) continue;
        if (indoors_void && s.world.has_walk() && !region_open[upper] &&
            (columns < HeightModel::kFirmColumns || s.sizes[upper] < 64)) {
            continue;
        }
        edges_out->push_back({pair.first, pair.second, best_lift, best_weight, columns});
    }
    std::sort(edges_out->begin(), edges_out->end(), [](const HeightEdge& a, const HeightEdge& b) {
        const bool fa = a.columns >= HeightModel::kFirmColumns;
        const bool fb = b.columns >= HeightModel::kFirmColumns;
        return std::tie(fb, b.weight, a.lo, a.hi) < std::tie(fa, a.weight, b.lo, b.hi);
    });

    if (env::debug_heights()) {
        std::fprintf(stderr, "[heights] rect (%d,%d) %dx%d regions=%d\n", s.x0, s.y0, w, h, region_count);
        for (int r = 0; r < region_count; ++r) {
            if (s.sizes[r] >= 4) std::fprintf(stderr, "  region %d size %d\n", r, s.sizes[r]);
        }
        for (const HeightEdge& e : *edges_out) {
            std::fprintf(stderr, "  edge %d-%d lift %d weight %d columns %d\n", e.lo, e.hi,
                         e.lift, e.weight, e.columns);
        }
    }
}

void collect_face_votes(HeightSolveState& s, std::vector<HeightEdge>* edges_out,
                        std::map<std::pair<int, int>, int>* thin_rim_columns,
                        std::vector<FaceRunVote>* runs_out) {
    VoteMap votes;
    VoteMap vote_columns;
    scan_column_face_votes(s, &votes, &vote_columns, thin_rim_columns, runs_out);
    filter_thin_rim_votes(&votes, &vote_columns, *thin_rim_columns, runs_out);
    select_vote_edges(s, votes, vote_columns, edges_out);
}

struct CliffOverride {
    int upper = -1, lower = -1, level = 0;
};

struct VoteSolveState {
    static constexpr int kMinUnplacedOverMesaCells = 64;

    HeightSolveState& s_;
    int w_ = 0, h_ = 0, n_ = 0, region_count_ = 0;
    int floor_level_ = 0;

    std::vector<std::map<int, int>> remembered_;
    std::vector<int> remembered_level_;
    std::vector<HeightEdge> edges_;
    std::map<std::pair<int, int>, int> thin_rim_columns_;
    std::vector<FaceRunVote> face_runs_;

    std::vector<int> height_;
    std::vector<std::uint8_t> firm_;
    std::vector<int> open_count_;
    std::vector<std::vector<int>> unanchored_trees_;
    std::vector<CliffOverride> cliff_overrides_;
    std::vector<std::uint8_t> valley_replaced_;
    std::vector<std::uint8_t> region_water_;
    std::vector<std::uint8_t> mesa_region_;
    std::vector<std::uint8_t> over_mesa_region_;
    std::vector<int> over_mesa_count_;
    std::vector<std::uint8_t> floor_region_;
    std::vector<int> cliff_override_level_;

    explicit VoteSolveState(HeightSolveState& state)
        : s_(state),
          w_(state.w),
          h_(state.h),
          n_(state.n),
          region_count_(static_cast<int>(state.sizes.size())) {}

    void load_remembered_levels() {
        remembered_.resize(static_cast<std::size_t>(region_count_));
        remembered_level_.assign(static_cast<std::size_t>(n_), INT_MIN);
        floor_level_ = INT_MAX;
        for (int i = 0; i < n_; ++i) {
            if (s_.region[i] < 0) continue;
            const auto it = s_.memory.find(HeightSolveState::mem_key(s_.x0 + i % w_, s_.y0 + i / w_));
            if (it == s_.memory.end()) continue;
            remembered_level_[i] = it->second;
            ++remembered_[s_.region[i]][it->second];
            floor_level_ = std::min(floor_level_, static_cast<int>(it->second));
        }
        if (floor_level_ == INT_MAX) floor_level_ = 0;
    }

    // Place connected region trees via Kruskal's maximum spanning forest.
    void build_spanning_forest() {
        UnionFind uf(region_count_);
        std::vector<std::vector<HeightLink>> adjacency(static_cast<std::size_t>(region_count_));
        for (const HeightEdge& e : edges_) {
            if (!uf.unite(e.lo, e.hi)) continue;
            const bool firm_edge = e.columns >= HeightModel::kFirmColumns;
            adjacency[e.lo].push_back({e.hi, e.lift, firm_edge});
            adjacency[e.hi].push_back({e.lo, -e.lift, firm_edge});
        }

        height_.assign(static_cast<std::size_t>(region_count_), INT_MIN);
        std::vector<int> placed(static_cast<std::size_t>(region_count_), INT_MIN);
        firm_.assign(static_cast<std::size_t>(region_count_), 0);
        open_count_.assign(static_cast<std::size_t>(region_count_), 0);
        if (s_.world.has_walk()) {
            for (int i = 0; i < n_; ++i) {
                const int r = s_.region[i];
                if (r >= 0 && s_.world.walk(s_.x0 + i % w_, s_.y0 + i / w_) == Walk::Open) ++open_count_[r];
            }
        }
        for (int root = 0; root < region_count_; ++root) {
            if (height_[root] != INT_MIN || adjacency[root].empty()) continue;
            std::vector<int> members;
            std::vector<int> queue{root};
            height_[root] = 0;
            while (!queue.empty()) {
                const int r = queue.back();
                queue.pop_back();
                members.push_back(r);
                for (const HeightLink& link : adjacency[r]) {
                    if (height_[link.other] != INT_MIN) continue;
                    height_[link.other] = height_[r] - link.diff;
                    queue.push_back(link.other);
                }
            }
            std::map<int, int> offsets;
            for (const int r : members) {
                for (const auto& [lvl, count] : remembered_[r]) offsets[lvl - height_[r]] += count;
            }
            if (!offsets.empty()) {
                std::vector<int> anchored;
                for (const int r : members) {
                    placed[r] = remembered_[r].empty() ? INT_MIN : histogram_mode(remembered_[r]);
                    if (placed[r] != INT_MIN) {
                        anchored.push_back(r);
                        firm_[r] = 1;
                    }
                }
                for (std::size_t head = 0; head < anchored.size(); ++head) {
                    const int r = anchored[head];
                    for (const HeightLink& link : adjacency[r]) {
                        if (placed[link.other] != INT_MIN) continue;
                        placed[link.other] = placed[r] - link.diff;
                        firm_[link.other] = firm_[r] && link.firm;
                        anchored.push_back(link.other);
                    }
                }
                for (const int r : members) height_[r] = placed[r];
            } else {
                int lowest = INT_MAX;
                for (const int r : members) lowest = std::min(lowest, height_[r]);
                for (const int r : members) height_[r] += floor_level_ - lowest;
                std::vector<int> group(static_cast<std::size_t>(region_count_), -1);
                std::vector<int> group_cells;
                for (const int start : members) {
                    if (group[start] >= 0) continue;
                    const int id = static_cast<int>(group_cells.size());
                    int cells = 0;
                    std::vector<int> walk{start};
                    group[start] = id;
                    while (!walk.empty()) {
                        const int r = walk.back();
                        walk.pop_back();
                        cells += s_.sizes[r];
                        for (const HeightLink& link : adjacency[r]) {
                            if (!link.firm || group[link.other] >= 0) continue;
                            group[link.other] = id;
                            walk.push_back(link.other);
                        }
                    }
                    group_cells.push_back(cells);
                }
                const int datum = static_cast<int>(
                    std::max_element(group_cells.begin(), group_cells.end()) - group_cells.begin());
                for (const int r : members) firm_[r] = group[r] == datum ? 1 : 0;
                bool has_open = false;
                for (const int r : members) {
                    if (open_count_[r] > 0) has_open = true;
                }
                if (!has_open && s_.world.has_walk()) unanchored_trees_.push_back(members);
            }
            if (env::debug_heights()) {
                std::fprintf(stderr, "  tree of %zu regions (root %d): remembered offsets", members.size(), root);
                for (const auto& [o, count] : offsets) std::fprintf(stderr, " %d:%d", o, count);
                std::fprintf(stderr, " | levels");
                for (const int r : members) {
                    std::fprintf(stderr, " r%d=%d(%d)%s", r, height_[r], s_.sizes[r],
                                 firm_[r] ? "" : " tentative");
                }
                std::fprintf(stderr, "\n");
            }
        }
    }

    // Anchor unwalkable over-mesa spanning trees kOverMesaRise above the walkable
    // regions their E/W/N rims border (south drops have measured faces).
    void shift_unanchored_over_mesa_trees() {
        for (const std::vector<int>& members : unanchored_trees_) {
            std::vector<std::uint8_t> in_tree(static_cast<std::size_t>(region_count_), 0);
            for (const int r : members) in_tree[r] = 1;
            std::map<int, int> shift_votes;
            for (int y = 0; y < h_; ++y) {
                for (int x = 0; x < w_; ++x) {
                    const int i = y * w_ + x;
                    const int r = s_.region[i];
                    if (r < 0 || !in_tree[r] || !s_.over_mesa[i]) continue;
                    const int dirs[3][2] = {{1, 0}, {-1, 0}, {0, -1}};
                    for (const auto& d : dirs) {
                        for (int step = 1; step <= 4; ++step) {
                            const int nx = x + d[0] * step, ny = y + d[1] * step;
                            if (nx < 0 || ny < 0 || nx >= w_ || ny >= h_) break;
                            const int k = ny * w_ + nx;
                            if (!s_.known[k]) break;
                            if (s_.wall[k]) continue;
                            const int q = s_.region[k];
                            if (q >= 0 && !in_tree[q] && height_[q] != INT_MIN && open_count_[q] > 0) {
                                ++shift_votes[height_[q] + kOverMesaRise - height_[r]];
                            }
                            break;
                        }
                    }
                }
            }
            if (shift_votes.empty()) continue;
            const int delta = histogram_mode(shift_votes);
            if (delta <= 0) continue;
            for (const int r : members) height_[r] += delta;
            if (env::debug_heights()) {
                std::fprintf(stderr, "  over-mesa tree shifted by %+d:", delta);
                for (const int r : members) std::fprintf(stderr, " r%d=%d", r, height_[r]);
                std::fprintf(stderr, "\n");
            }
        }
    }

    // Resolve valleys/chasms sandwiched between two walkable ledges.
    void resolve_valley_chasms() {
        valley_replaced_.assign(static_cast<std::size_t>(region_count_), 0);
        if (!s_.world.has_walk()) return;
        for (int v = 0; v < region_count_; ++v) {
            if (open_count_[v] > 0 || s_.sizes[v] < HeightModel::kMinVotingRegion || height_[v] == INT_MIN) {
                continue;
            }
            int south_g = -1, best_rim = HeightModel::kFirmColumns - 1;
            for (const auto& [pair, count] : thin_rim_columns_) {
                if (pair.first != v || count <= best_rim) continue;
                const int g = pair.second;
                if (open_count_[g] == 0 || height_[g] == INT_MIN || height_[v] < height_[g]) continue;
                south_g = g;
                best_rim = count;
            }
            if (south_g < 0) continue;
            int north_c = -1, chasm_drop = 0, best_weight = -1;
            for (const HeightEdge& e : edges_) {
                if (e.columns < HeightModel::kFirmColumns) continue;
                int c = -1, drop = 0;
                if (e.hi == v && e.lift >= HeightModel::kMinFaceTiles) {
                    c = e.lo;
                    drop = e.lift;
                } else if (e.lo == v && -e.lift >= HeightModel::kMinFaceTiles) {
                    c = e.hi;
                    drop = -e.lift;
                }
                if (c < 0 || c == south_g || open_count_[c] == 0) continue;
                if (e.weight > best_weight) {
                    best_weight = e.weight;
                    north_c = c;
                    chasm_drop = drop;
                }
            }
            if (north_c < 0) continue;
            height_[north_c] = height_[south_g];
            firm_[north_c] = firm_[south_g];
            height_[v] = height_[south_g] - chasm_drop;
            firm_[v] = firm_[south_g];
            valley_replaced_[north_c] = 1;
            valley_replaced_[v] = 1;
            if (env::debug_heights()) {
                std::fprintf(stderr,
                             "  valley r%d -> %d, ledge r%d -> %d (depth %d below r%d, %d back-rim cols)\n",
                             v, height_[v], north_c, height_[north_c], chasm_drop, south_g, best_rim);
            }
            for (const HeightEdge& e : edges_) {
                if (e.columns < HeightModel::kFirmColumns) continue;
                int u = -1, drop = 0;
                if (e.hi == north_c && e.lift >= HeightModel::kMinFaceTiles) {
                    u = e.lo;
                    drop = e.lift;
                } else if (e.lo == north_c && -e.lift >= HeightModel::kMinFaceTiles) {
                    u = e.hi;
                    drop = -e.lift;
                }
                if (u < 0 || open_count_[u] > 0 || height_[u] == INT_MIN) continue;
                if (height_[u] - height_[north_c] >= drop + 2) {
                    cliff_overrides_.push_back({u, north_c, height_[north_c] + drop});
                    valley_replaced_[u] = 1;
                }
            }
        }
    }

    // Snap 1-level vote noise to neighbouring levels backed by 4x as many cells.
    void snap_one_level_noise() {
        std::vector<std::uint8_t> is_water(static_cast<std::size_t>(region_count_), 0);
        for (int i = 0; i < n_; ++i) {
            if (s_.region[i] >= 0 && s_.ground_blend[i]) is_water[s_.region[i]] = 1;
        }
        std::map<int, int> cells_at_level;
        for (int r = 0; r < region_count_; ++r) {
            if (height_[r] != INT_MIN) cells_at_level[height_[r]] += s_.sizes[r];
        }
        for (int r = 0; r < region_count_; ++r) {
            if (height_[r] == INT_MIN || is_water[r]) continue;
            for (const int near : {height_[r] - 1, height_[r] + 1}) {
                const auto it = cells_at_level.find(near);
                if (it != cells_at_level.end() && it->second >= 4 * s_.sizes[r]) {
                    height_[r] = near;
                    break;
                }
            }
        }
    }

    void place_water_pockets(bool tiny_only) {
        if (!s_.world.has_walk()) return;
        if (region_water_.empty()) {
            region_water_.assign(static_cast<std::size_t>(region_count_), 0);
            for (int i = 0; i < n_; ++i) {
                if (s_.region[i] >= 0 && s_.ground_blend[i]) region_water_[s_.region[i]] = 1;
            }
        }
        for (int r = 0; r < region_count_; ++r) {
            if (!region_water_[r] || height_[r] != INT_MIN) continue;
            if (tiny_only && s_.sizes[r] >= HeightModel::kMinVotingRegion) continue;
            int best_d2 = INT_MAX, best_h = INT_MIN;
            bool best_firm = false;
            for (int i = 0; i < n_; ++i) {
                if (s_.region[i] != r) continue;
                const int x = i % w_, y = i / w_;
                for (int dy = -10; dy <= 10; ++dy) {
                    const int ny = y + dy;
                    if (ny < 0 || ny >= h_) continue;
                    for (int dx = -10; dx <= 10; ++dx) {
                        const int nx = x + dx;
                        if (nx < 0 || nx >= w_) continue;
                        const int d2 = dx * dx + dy * dy;
                        if (d2 >= best_d2) continue;
                        const int q = s_.region[ny * w_ + nx];
                        if (q < 0 || q == r || !region_water_[q] || height_[q] == INT_MIN) continue;
                        best_d2 = d2;
                        best_h = height_[q];
                        best_firm = firm_[q] != 0;
                    }
                }
            }
            if (best_h != INT_MIN) {
                height_[r] = best_h;
                firm_[r] = best_firm ? 1 : 0;
                if (tiny_only && !remembered_[r].empty()) {
                    for (int i = 0; i < n_; ++i) {
                        if (s_.region[i] == r && remembered_level_[i] != best_h) {
                            remembered_level_[i] = INT_MIN;
                            s_.memory.erase(HeightSolveState::mem_key(s_.x0 + i % w_, s_.y0 + i / w_));
                        }
                    }
                }
            }
        }
    }

    // Place remembered regions, lower back-rim regions, and regions connected
    // through walkable paths.
    void place_back_rim_and_open_walk_regions() {
        place_water_pockets(true);
        for (int r = 0; r < region_count_; ++r) {
            if (height_[r] == INT_MIN && !remembered_[r].empty()) {
                height_[r] = histogram_mode(remembered_[r]);
                firm_[r] = 1;
            }
        }
        if (!s_.outdoors_walk) return;

        for (int r = 0; r < region_count_; ++r) {
            if (height_[r] != INT_MIN || open_count_[r] > 0 ||
                s_.sizes[r] < HeightModel::kMinVotingRegion) {
                continue;
            }
            int back_rim_cols = 0;
            int max_south = INT_MIN;
            for (const auto& [pair, count] : thin_rim_columns_) {
                if (pair.first != r) continue;
                const int south = pair.second;
                if (height_[south] != INT_MIN && height_[south] > floor_level_ && open_count_[south] > 0) {
                    back_rim_cols += count;
                    max_south = std::max(max_south, height_[south]);
                }
            }
            if (back_rim_cols >= 3) {
                // Blocked passes climbing to a higher plateau north of them stay at max_south.
                bool higher_north = false;
                for (int i = 0; i < n_ && !higher_north; ++i) {
                    if (s_.region[i] != r) continue;
                    const int x = i % w_, y = i / w_;
                    for (int dy = 1; dy <= HeightModel::kMaxLift && y - dy >= 0; ++dy) {
                        const int k = (y - dy) * w_ + x;
                        if (!s_.known[k]) break;
                        const int q = s_.region[k];
                        if (q >= 0 && q != r) {
                            if (height_[q] != INT_MIN && height_[q] > max_south) higher_north = true;
                            break;
                        }
                        if (!s_.wall[k]) break;
                    }
                }
                if (higher_north) {
                    height_[r] = max_south;
                    firm_[r] = 1;
                    continue;
                }
                height_[r] = floor_level_;
                firm_[r] = 1;
                if (env::debug_heights()) {
                    std::fprintf(stderr, "  back-rim lower region %d (%d cells, %d rim cols) -> level %d\n",
                                 r, s_.sizes[r], back_rim_cols, floor_level_);
                }
            }
        }
        std::vector<int> walk_level(static_cast<std::size_t>(n_), INT_MIN);
        std::vector<std::uint8_t> walk_firm(static_cast<std::size_t>(n_), 0);
        std::vector<int> wq;
        for (int i = 0; i < n_; ++i) {
            const int r = s_.region[i];
            if (r < 0 || height_[r] == INT_MIN || s_.pass_gap[i] || s_.water_overlay[i]) continue;
            if (s_.world.walk(s_.x0 + i % w_, s_.y0 + i / w_) != Walk::Open) continue;
            walk_level[i] = height_[r];
            walk_firm[i] = firm_[r];
            wq.push_back(i);
        }
        for (std::size_t head = 0; head < wq.size(); ++head) {
            const int j = wq[head];
            const int x = j % w_, y = j / w_;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w_ || p[1] >= h_) continue;
                const int k = p[1] * w_ + p[0];
                if (!s_.known[k] || s_.pass_gap[k] || s_.water_overlay[k] || walk_level[k] != INT_MIN) continue;
                if (s_.world.walk(s_.x0 + p[0], s_.y0 + p[1]) != Walk::Open) continue;
                walk_level[k] = walk_level[j];
                walk_firm[k] = walk_firm[j];
                wq.push_back(k);
            }
        }
        for (int r = 0; r < region_count_; ++r) {
            if (height_[r] != INT_MIN || open_count_[r] == 0) continue;
            std::map<int, int> counts;
            std::map<int, bool> any_firm;
            for (int i = 0; i < n_; ++i) {
                if (s_.region[i] != r || walk_level[i] == INT_MIN) continue;
                ++counts[walk_level[i]];
                if (walk_firm[i]) any_firm[walk_level[i]] = true;
            }
            if (counts.empty()) continue;
            const int best = histogram_mode(counts);
            height_[r] = best;
            firm_[r] = any_firm[best] ? 1 : 0;
        }
        place_water_pockets(false);
    }

    void vote_from_neighbours(int reach, bool mesa_to_mesa_only, bool skip_large_mesa) {
        for (int pass = 0; pass < 4; ++pass) {
            std::map<int, std::map<int, int>> neighbour_votes;
            std::map<int, std::map<int, bool>> neighbour_firm;
            std::map<int, std::map<int, bool>> water_direct_firm;
            for (int y = 0; y < h_; ++y) {
                for (int x = 0; x < w_; ++x) {
                    const int r = s_.region[y * w_ + x];
                    if (r < 0 || height_[r] != INT_MIN) continue;
                    if (mesa_to_mesa_only && (!over_mesa_region_[r] || floor_region_[r])) continue;
                    if (skip_large_mesa && !mesa_region_[r] && !floor_region_[r] &&
                        over_mesa_count_[r] >= kMinUnplacedOverMesaCells) {
                        continue;
                    }
                    const int dirs[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
                    for (const auto& d : dirs) {
                        for (int step = 1; step <= reach; ++step) {
                            const int nx = x + d[0] * step, ny = y + d[1] * step;
                            if (nx < 0 || ny < 0 || nx >= w_ || ny >= h_) break;
                            const int k = ny * w_ + nx;
                            if (!s_.known[k]) break;
                            if (s_.wall[k]) continue;
                            const int q = s_.region[k];
                            if (q >= 0 && q != r && height_[q] != INT_MIN) {
                                if (mesa_to_mesa_only && (!over_mesa_region_[q] || floor_region_[q])) break;
                                const bool q_elevated_mesa = over_mesa_region_[q] && !floor_region_[q];
                                const int mesa_drop =
                                    height_[q] > floor_level_ ? (height_[q] - floor_level_) : kOverMesaRise;
                                const int across =
                                    mesa_region_[r] && floor_region_[q] ? kOverMesaRise
                                    : mesa_region_[q] && floor_region_[r] ? -kOverMesaRise
                                    : (q_elevated_mesa && !over_mesa_region_[r]) ? -mesa_drop
                                                                                 : 0;
                                const int lvl = height_[q] + across;
                                ++neighbour_votes[r][lvl];
                                if (firm_[q]) neighbour_firm[r][lvl] = true;
                                if (step == 1 && !region_water_.empty() && region_water_[r]) {
                                    water_direct_firm[r][lvl] |= firm_[q] != 0;
                                }
                            }
                            break;
                        }
                    }
                }
            }
            if (neighbour_votes.empty()) break;
            for (const auto& [r, by_height] : neighbour_votes) {
                // Water bordering multiple levels without a cliff lies at the lowest it touches.
                if (const auto it = water_direct_firm.find(r); it != water_direct_firm.end()) {
                    const auto [lowest, is_firm] = *it->second.begin();
                    height_[r] = lowest;
                    firm_[r] = is_firm;
                } else {
                    height_[r] = histogram_mode(by_height);
                    firm_[r] = neighbour_firm[r][height_[r]];
                }
            }
        }
    }

    void place_unplaced_over_mesas() {
        std::map<int, std::map<int, int>> mesa_votes;
        std::map<int, std::map<int, bool>> mesa_firm;
        const int dirs[3][2] = {{1, 0}, {-1, 0}, {0, -1}};
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const int i = y * w_ + x;
                const int r = s_.region[i];
                if (r < 0 || height_[r] != INT_MIN || floor_region_[r] ||
                    over_mesa_count_[r] < kMinUnplacedOverMesaCells || !s_.over_mesa[i]) {
                    continue;
                }
                for (const auto& d : dirs) {
                    for (int step = 1; step <= 4; ++step) {
                        const int nx = x + d[0] * step, ny = y + d[1] * step;
                        if (nx < 0 || ny < 0 || nx >= w_ || ny >= h_) break;
                        const int k = ny * w_ + nx;
                        if (!s_.known[k]) break;
                        if (s_.wall[k]) continue;
                        const int q = s_.region[k];
                        if (q != r && height_[q] != INT_MIN && floor_region_[q]) {
                            const int lvl = height_[q] + kOverMesaRise;
                            ++mesa_votes[r][lvl];
                            if (firm_[q]) mesa_firm[r][lvl] = true;
                        }
                        break;
                    }
                }
            }
        }
        for (const auto& [r, by_height] : mesa_votes) {
            const int best = histogram_mode(by_height);
            height_[r] = best;
            firm_[r] = mesa_firm[r][best] ? 1 : 0;
        }
        if (!mesa_votes.empty()) vote_from_neighbours(6, true, false);
    }

    void place_remaining_regions() {
        mesa_region_.assign(static_cast<std::size_t>(region_count_), 0);
        over_mesa_region_.assign(static_cast<std::size_t>(region_count_), 0);
        over_mesa_count_.assign(static_cast<std::size_t>(region_count_), 0);
        floor_region_.assign(static_cast<std::size_t>(region_count_), 0);
        for (int i = 0; i < n_; ++i) {
            if (s_.region[i] < 0) continue;
            if (s_.over_mesa[i] == kSealedMesa) mesa_region_[s_.region[i]] = 1;
            if (s_.over_mesa[i] != 0) {
                over_mesa_region_[s_.region[i]] = 1;
                ++over_mesa_count_[s_.region[i]];
            }
            if (s_.world.walk(s_.x0 + i % w_, s_.y0 + i / w_) == Walk::Open) floor_region_[s_.region[i]] = 1;
        }
        vote_from_neighbours(6, true, false);
        place_unplaced_over_mesas();
        vote_from_neighbours(4, false, true);
        vote_from_neighbours(kFarNeighbourReach, false, true);
        // Anchor still-unplaced walkable floors before remaining over-mesas so
        // vote-less meadows surrounded by an unplaced mesa still lift the mesa.
        bool seeded_floor = false;
        for (int r = 0; r < region_count_; ++r) {
            if (height_[r] != INT_MIN || !floor_region_[r]) continue;
            height_[r] = floor_level_;
            firm_[r] = 1;
            seeded_floor = true;
        }
        if (seeded_floor) place_unplaced_over_mesas();
        vote_from_neighbours(4, false, false);
        vote_from_neighbours(kFarNeighbourReach, false, false);
        for (int r = 0; r < region_count_; ++r) {
            if (height_[r] != INT_MIN) continue;
            height_[r] = floor_level_;
            firm_[r] = 1;
        }
    }

    void propagate_cliff_overrides() {
        cliff_override_level_.assign(static_cast<std::size_t>(n_), INT_MIN);
        if (cliff_overrides_.empty()) return;

        std::vector<std::uint8_t> has_override(static_cast<std::size_t>(region_count_), 0);
        std::map<std::pair<int, int>, int> override_map;
        for (const CliffOverride& co : cliff_overrides_) {
            has_override[co.upper] = 1;
            override_map[{co.upper, co.lower}] = co.level;
        }
        std::map<std::pair<int, int>, int> voted_drop;
        for (const HeightEdge& e : edges_) {
            if (e.columns < HeightModel::kFirmColumns) continue;
            if (e.lift > 0) voted_drop[{e.lo, e.hi}] = e.lift;
            else if (e.lift < 0) voted_drop[{e.hi, e.lo}] = -e.lift;
        }
        std::vector<int> cdist(static_cast<std::size_t>(n_), INT_MAX);
        std::vector<int> cq;
        for (int x = 0; x < w_; ++x) {
            int y = 0;
            while (y < h_) {
                if (!s_.known[y * w_ + x] || !s_.wall[y * w_ + x]) {
                    ++y;
                    continue;
                }
                const int ya = y;
                while (y < h_ && s_.known[y * w_ + x] && s_.wall[y * w_ + x]) ++y;
                const int yb = y - 1;
                if (ya == 0 || yb == h_ - 1 || yb - ya + 1 < HeightModel::kMinFaceTiles) continue;
                const int u = s_.region[(ya - 1) * w_ + x];
                const int below = s_.region[(yb + 1) * w_ + x];
                if (u < 0 || below < 0 || u == below || !has_override[u]) continue;
                if (!voted_drop.count({u, below})) continue;
                const int seed = (ya - 1) * w_ + x;
                const auto oit = override_map.find({u, below});
                const int seed_lvl = (oit != override_map.end()) ? oit->second : height_[u];
                if (cdist[seed] == INT_MAX) cq.push_back(seed);
                cdist[seed] = 0;
                cliff_override_level_[seed] = seed_lvl;
            }
        }
        for (std::size_t head = 0; head < cq.size(); ++head) {
            const int j = cq[head];
            const int u = s_.region[j];
            const int nd = cdist[j] + 1;
            const int sl = cliff_override_level_[j];
            const int x = j % w_, y = j / w_;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w_ || p[1] >= h_) continue;
                const int k = p[1] * w_ + p[0];
                if (s_.region[k] != u) continue;
                if (nd < cdist[k] || (nd == cdist[k] && sl > cliff_override_level_[k])) {
                    const bool fresh = cdist[k] == INT_MAX;
                    cdist[k] = nd;
                    cliff_override_level_[k] = sl;
                    if (fresh) cq.push_back(k);
                }
            }
        }
    }

    void commit_cell_levels_and_memory() {
        s_.seen = s_.known;
        for (int i = 0; i < n_; ++i) s_.seen[i] |= s_.outside[i];
        const std::vector<std::uint8_t> settled =
            distance_to_unknown(s_.seen, w_, h_, HeightModel::kCommitTiles);
        for (int i = 0; i < n_; ++i) {
            const int r = s_.region[i];
            if (r >= 0 && valley_replaced_[r]) {
                remembered_level_[i] = INT_MIN;
                s_.memory.erase(HeightSolveState::mem_key(s_.x0 + i % w_, s_.y0 + i / w_));
            }
        }
        s_.level = remembered_level_;
        std::vector<int> queue;
        for (int i = 0; i < n_; ++i) {
            if (s_.level[i] != INT_MIN) queue.push_back(i);
        }
        for (std::size_t head = 0; head < queue.size(); ++head) {
            const int j = queue[head];
            const int x = j % w_, y = j / w_;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w_ || p[1] >= h_) continue;
                const int k = p[1] * w_ + p[0];
                if (s_.region[k] != s_.region[j] || s_.level[k] != INT_MIN) continue;
                s_.level[k] = s_.level[j];
                queue.push_back(k);
            }
        }
        propagate_cliff_overrides();
        for (int i = 0; i < n_; ++i) {
            if (s_.region[i] < 0 || remembered_level_[i] != INT_MIN) continue;
            bool commit = s_.level[i] != INT_MIN;
            if (!commit) {
                s_.level[i] = cliff_override_level_[i] != INT_MIN ? cliff_override_level_[i]
                                                                  : height_[s_.region[i]];
                commit = firm_[s_.region[i]] != 0;
            }
            if (commit && settled[i] >= HeightModel::kCommitTiles) {
                s_.memory[HeightSolveState::mem_key(s_.x0 + i % w_, s_.y0 + i / w_)] =
                    static_cast<std::int16_t>(s_.level[i]);
            }
        }
    }

    // Leave room under s_.base for south-edge cliffs dropping to off-map ground,
    // keeping headroom above the top terrace for north cliffs and standing walls.
    void reserve_south_edge_drop_room() {
        s_.base = INT_MAX;
        for (const int l : s_.level) {
            if (l != INT_MIN) s_.base = std::min(s_.base, l);
        }
        if (s_.base == INT_MAX) s_.base = 0;

        int top_level = s_.base;
        for (const int l : s_.level) {
            if (l != INT_MIN) top_level = std::max(top_level, l);
        }
        std::map<int, std::map<int, int>> border_runs;
        std::map<int, int> region_level;
        for (int x = 0; x < w_; ++x) {
            for (int y = 1; y < h_; ++y) {
                const int i = y * w_ + x;
                if (!s_.known[i] || !s_.wall[i] || s_.wall[i - w_]) continue;
                const int above = s_.region[i - w_];
                if (above < 0) continue;
                int yb = y, over_cells = s_.over[i];
                while (yb + 1 < h_ && s_.known[(yb + 1) * w_ + x] && s_.wall[(yb + 1) * w_ + x]) {
                    ++yb;
                    over_cells += s_.over[yb * w_ + x];
                }
                if (!on_south_map_edge(s_, x, yb)) continue;
                int art_end = yb;
                while (art_end >= y && s_.over[art_end * w_ + x]) --art_end;
                if (art_end < yb) {
                    if (canopy_tail(s_, x, y, art_end, yb) != CanopyTail::Cliff) continue;
                    over_cells = 0;
                    yb = art_end;
                }
                const int run = yb - y + 1;
                if (run < HeightModel::kMinFaceTiles || 2 * over_cells > run) continue;
                ++border_runs[above][std::min(run, HeightModel::kMaxLift)];
                region_level[above] = s_.level[i - w_];
            }
        }
        int room = 0;
        for (const auto& [r, by_len] : border_runs) {
            int columns = 0;
            for (const auto& [len, count] : by_len) columns += count;
            if (columns < HeightModel::kFirmColumns) continue;
            // Longest run reached by kFirmColumns columns, not the median: diagonal
            // cliffs lengthen toward their end.
            int seen = 0;
            for (auto it = by_len.rbegin(); it != by_len.rend(); ++it) {
                seen += it->second;
                if (seen >= HeightModel::kFirmColumns) {
                    if (it->first > HeightModel::kMinFaceTiles) {
                        room = std::max(room, it->first - (region_level[r] - s_.base));
                    }
                    break;
                }
            }
        }
        constexpr int kTopHeadroom = 12;
        const int max_room = std::max(0, HeightModel::kMaxLift - kTopHeadroom - (top_level - s_.base));
        s_.base -= std::clamp(room, 0, max_room);
        for (int& l : s_.level) {
            if (l != INT_MIN) l = std::clamp(l - s_.base, 0, HeightModel::kMaxLift);
        }
    }
};

}  // namespace

void solve_region_votes(HeightSolveState& s) {
    VoteSolveState vs(s);
    vs.load_remembered_levels();
    collect_face_votes(s, &vs.edges_, &vs.thin_rim_columns_, &vs.face_runs_);
    vs.build_spanning_forest();
    vs.shift_unanchored_over_mesa_trees();
    vs.resolve_valley_chasms();
    vs.snap_one_level_noise();
    vs.place_back_rim_and_open_walk_regions();
    vs.place_remaining_regions();
    vs.commit_cell_levels_and_memory();
    vs.reserve_south_edge_drop_room();
}

}  // namespace log2v::detail
