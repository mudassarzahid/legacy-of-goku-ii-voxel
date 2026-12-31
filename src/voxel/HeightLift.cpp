// HeightModel Steps 5, 5b, and 5d: per-cell lifts, mesa overhangs, cliff faces
// & rims, concave cliff bays, 1-column side flanks, pass stairs, and cliff-end
// slope stairs.
#include "voxel/HeightSolve.h"

#include <algorithm>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <set>
#include <utility>
#include <vector>

#include "core/Env.h"

namespace log2v::detail {
namespace {

void carve_concave_cliff_bays(HeightSolveState& s, const std::vector<int>& component,
                              const std::vector<int>& touch_min) {
    if (!s.world.has_walk()) return;
    const int w = s.w, h = s.h;
    struct BayRun {
        int x = 0, ya = 0, yb = 0;
        int top = 0;
        int foot = INT_MIN;
        int inward = 0;
    };
    std::vector<BayRun> runs;
    std::vector<std::vector<int>> col_runs(static_cast<std::size_t>(w));
    for (int x = 1; x < w - 1; ++x) {
        int y = 1;
        while (y < h - 1) {
            const int i = y * w + x;
            if (!s.known[i] || !s.wall[i] || s.over[i] || s.cells[i].prop >= 0 ||
                s.cells[i].kind != ArtCell::Deco ||
                s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked) {
                ++y;
                continue;
            }
            const int ya = y;
            const int top = s.cells[i].lift;
            while (y < h - 1 && s.known[y * w + x] && s.wall[y * w + x] && !s.over[y * w + x] &&
                   s.cells[y * w + x].prop < 0 && s.cells[y * w + x].kind == ArtCell::Deco &&
                   s.cells[y * w + x].lift == top &&
                   s.world.walk(s.x0 + x, s.y0 + y) == Walk::Blocked) {
                ++y;
            }
            const int yb = y - 1;
            const int comp = component[ya * w + x];
            if (comp < 0 || touch_min[comp] == INT_MAX || touch_min[comp] >= top) continue;
            const int a_idx = (ya - 1) * w + x;
            const int b_idx = (yb + 1) * w + x;
            if (!s.known[a_idx] || !s.known[b_idx]) continue;
            const ArtCell& ac = s.cells[a_idx];
            const ArtCell& bc = s.cells[b_idx];
            const bool north_ok =
                !ac.outside && ac.lift == top &&
                s.world.walk(s.x0 + x, s.y0 + ya - 1) == Walk::Open &&
                (ac.kind == ArtCell::Ground || ac.kind == ArtCell::Deco);
            const bool south_ok =
                !bc.outside && bc.lift == top &&
                s.world.walk(s.x0 + x, s.y0 + yb + 1) == Walk::Open &&
                (bc.kind == ArtCell::Ground || bc.kind == ArtCell::Deco);
            if (!north_ok || !south_ok) continue;
            const int idx = static_cast<int>(runs.size());
            runs.push_back({x, ya, yb, top, INT_MIN, 0});
            col_runs[static_cast<std::size_t>(x)].push_back(idx);
        }
    }
    std::vector<int> queue;
    for (int idx = 0; idx < static_cast<int>(runs.size()); ++idx) {
        BayRun& r = runs[static_cast<std::size_t>(idx)];
        const int len = r.yb - r.ya + 1;
        bool all_explicit_wall = true;
        for (int k = r.ya; k <= r.yb; ++k) {
            if (!s.explicit_wall_cell[k * w + r.x]) {
                all_explicit_wall = false;
                break;
            }
        }
        const int min_seed_len =
            all_explicit_wall ? HeightModel::kMinFaceTiles : HeightModel::kMinFaceTiles + 1;
        if (len < min_seed_len) continue;
        int best_foot = INT_MIN, best_cnt = 0, best_inward = 0;
        for (const int side : {-1, 1}) {
            const int nx = r.x + side;
            std::map<int, int> foot_votes;
            for (int k = r.ya; k <= r.yb; ++k) {
                const int nk = k * w + nx;
                if (!s.known[nk]) continue;
                const ArtCell& nc = s.cells[nk];
                if (nc.outside) continue;
                int fl = INT_MIN;
                if ((nc.kind == ArtCell::Ground || nc.kind == ArtCell::Deco) &&
                    nc.lift <= r.top - HeightModel::kMinFaceTiles) {
                    fl = nc.lift;
                } else if (nc.kind == ArtCell::Face && nc.lift >= r.top &&
                           nc.base <= r.top - HeightModel::kMinFaceTiles) {
                    fl = nc.base;
                }
                if (fl != INT_MIN) ++foot_votes[fl];
            }
            for (const auto& [fl, cnt] : foot_votes) {
                if (cnt < HeightModel::kMinFaceTiles) continue;
                const int drop = r.top - fl;
                if (len > drop + 4) continue;
                if (cnt > best_cnt || (cnt == best_cnt && fl < best_foot)) {
                    best_cnt = cnt;
                    best_foot = fl;
                    best_inward = -side;
                }
            }
        }
        if (best_foot != INT_MIN) {
            r.foot = best_foot;
            r.inward = best_inward;
            queue.push_back(idx);
        }
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const BayRun r = runs[static_cast<std::size_t>(queue[head])];
        const int r_len = r.yb - r.ya + 1;
        if (r_len < 2) continue;
        const int nx = r.x + r.inward;
        if (nx <= 0 || nx >= w - 1) continue;
        for (const int nidx : col_runs[static_cast<std::size_t>(nx)]) {
            BayRun& nr = runs[static_cast<std::size_t>(nidx)];
            if (nr.foot != INT_MIN || nr.top != r.top) continue;
            const int overlap = std::min(r.yb, nr.yb) - std::max(r.ya, nr.ya) + 1;
            if (overlap <= 0) continue;
            const int n_len = nr.yb - nr.ya + 1;
            if (nr.ya < r.ya - 1 || nr.yb > r.yb + 1) continue;
            if (n_len > r_len + 1) continue;
            if (n_len == 1 && !(nr.ya > r.ya && nr.yb < r.yb)) continue;
            nr.foot = r.foot;
            nr.inward = r.inward;
            queue.push_back(nidx);
        }
    }
    for (const BayRun& r : runs) {
        if (r.foot == INT_MIN) continue;
        const int drop = r.top - r.foot;
        const int len = r.yb - r.ya + 1;
        const int face_rows = std::min(drop, len);
        const int face_yb = r.ya + face_rows - 1;
        const int art_base = r.top - face_rows;
        for (int k = r.ya; k <= face_yb; ++k) {
            ArtCell& cell = s.cells[k * w + r.x];
            cell.kind = ArtCell::Face;
            cell.lift = static_cast<std::int8_t>(r.top);
            cell.base = static_cast<std::int8_t>(r.foot);
            cell.art_base = static_cast<std::int8_t>(art_base);
            cell.face_bottom = static_cast<std::int16_t>(s.y0 + face_yb);
            cell.stand = static_cast<std::int8_t>(
                (k == face_yb && len >= drop) ? r.foot : r.top);
        }
        for (int k = face_yb + 1; k <= r.yb; ++k) {
            ArtCell& cell = s.cells[k * w + r.x];
            cell.kind = ArtCell::Deco;
            cell.lift = static_cast<std::int8_t>(r.foot);
            cell.stand = cell.lift;
        }
    }
}

// A long side-on rock stamp may contain columns voted down to the
// approach. Rejoin them to its known upper flank before a narrow leftover
// rock strip can be interpreted as a free-standing object.
void complete_rock_flanks(HeightSolveState& s) {
    if (!s.outdoors_walk) return;
    const int w = s.w;
    auto rock = [&](int i) {
        const ArtCell& c = s.cells[i];
        return s.known[i] && !s.outside[i] && s.explicit_wall_cell[i] &&
               c.kind == ArtCell::Deco && !c.stood && c.prop < 0 && !c.ridge_rise &&
               !c.over_mesa && c.overhang < 0 && !c.sunken &&
               s.world.walk(s.x0 + i % w, s.y0 + i / w) == Walk::Blocked;
    };
    for (int y = 0; y < s.h; ++y) {
        int i = y * w;
        const int end = i + w;
        while (i < end) {
            if (!rock(i)) {
                ++i;
                continue;
            }
            const int first = i;
            int level = -1, flanks = 0;
            bool mixed = false;
            while (i < end && rock(i)) {
                const ArtCell& c = s.cells[i++];
                if (c.side_flank) {
                    if (level >= 0 && c.lift != level) mixed = true;
                    level = c.lift;
                    ++flanks;
                }
            }
            if (mixed || flanks < HeightModel::kMinFaceTiles || first == y * w || i == end) continue;
            const auto lower = [&](int j) {
                const ArtCell& c = s.cells[j];
                return c.kind == ArtCell::Ground && c.lift <= level - HeightModel::kMinFaceTiles &&
                       s.world.walk(s.x0 + j % w, s.y0 + y) == Walk::Open;
            };
            const bool by_floor = lower(first - 1) || lower(i);
            for (int j = first; j < i; ++j) {
                ArtCell& c = s.cells[j];
                if (c.lift > level || (c.lift < level && !by_floor)) continue;
                c.lift = c.stand = static_cast<std::int8_t>(level);
                c.side_flank = true;
            }
        }
    }
}

void mark_lower_side_cliff_flanks(HeightSolveState& s) {
    const int w = s.w, h = s.h;
    // Flanks up to kMaxFlankColumns wide chain outward from the cliff; repeated
    // passes reach west flanks encountered outer column first.
    constexpr int kMaxFlankColumns = 3;
    for (int pass = 0; pass < kMaxFlankColumns; ++pass) {
        bool marked = false;
        for (int x = 1; x < w - 1; ++x) {
            int y = 0;
            while (y < h) {
                const int i = y * w + x;
                if (!s.known[i] || s.cells[i].kind != ArtCell::Deco || s.over[i] ||
                    s.cells[i].prop >= 0 || s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked) {
                    ++y;
                    continue;
                }
                const int ya = y;
                const int lvl = s.cells[i].lift;
                while (y < h && s.known[y * w + x] && s.cells[y * w + x].kind == ArtCell::Deco &&
                       !s.over[y * w + x] && s.cells[y * w + x].prop < 0 &&
                       s.cells[y * w + x].lift == lvl &&
                       s.world.walk(s.x0 + x, s.y0 + y) == Walk::Blocked) {
                    ++y;
                }
                const int yb = y - 1;
                const int len = yb - ya + 1;
                if (len < HeightModel::kMinFaceTiles || s.cells[i].side_flank) continue;
                for (const int side : {-1, 1}) {
                    const int ox = x - side;
                    auto cliff_x = [&](int k) {
                        int cx = x + side;
                        for (int step = 1; step < kMaxFlankColumns && cx > 0 && cx < w - 1 &&
                                           s.cells[k * w + cx].side_flank;
                             ++step) {
                            cx += side;
                        }
                        return cx;
                    };
                    int rock_rows = 0;
                    for (int k = ya; k <= yb; ++k) {
                        const int j = k * w + x + side;
                        rock_rows += s.ground_wall_cell[k * w + x] ||
                                     (s.wall[k * w + x] &&
                                      (s.explicit_wall_cell[j] || s.cells[j].side_flank));
                    }
                    if (rock_rows < HeightModel::kMinFaceTiles || rock_rows * 2 < len) continue;
                    int high_rows = 0, face_rows = 0, outer_high = 0, outer_wall = 0, outer_ground = 0;
                    for (int k = ya; k <= yb; ++k) {
                        const ArtCell& nc = s.cells[k * w + cliff_x(k)];
                        if (nc.lift >= lvl + HeightModel::kMinFaceTiles) {
                            ++high_rows;
                            if (nc.kind == ArtCell::Face && nc.base <= lvl) ++face_rows;
                        }
                        const ArtCell& oc = s.cells[k * w + ox];
                        if (oc.lift >= lvl + HeightModel::kMinFaceTiles) ++outer_high;
                        if (s.explicit_wall_cell[k * w + ox]) ++outer_wall;
                        if (oc.kind == ArtCell::Ground && !oc.outside && oc.lift <= lvl) ++outer_ground;
                    }
                    const bool beside_cliff =
                        face_rows >= HeightModel::kMinFaceTiles || outer_ground * 2 >= len;
                    if (high_rows >= len - 1 && beside_cliff &&
                        outer_high == 0 && outer_wall * 2 < len) {
                        for (int k = ya; k <= yb; ++k) s.cells[k * w + x].side_flank = true;
                        marked = true;
                        break;
                    }
                }
            }
        }
        if (!marked) break;
    }
}

// Mark rock side walls folded horizontally onto an upper plateau beside a drop
// so 3D replaces them with plateau ground.
void mark_upper_side_cliff_flanks(HeightSolveState& s) {
    const int w = s.w, h = s.h, n = w * h;
    std::vector<std::uint8_t> seen_hi(static_cast<std::size_t>(n), 0);
    std::vector<int> stack, comp;
    for (int seed = 0; seed < n; ++seed) {
        if (seen_hi[seed] || !s.known[seed] || s.outside[seed] || s.over[seed] ||
            !s.ground_wall_cell[seed]) {
            continue;
        }
        const ArtCell& sc = s.cells[seed];
        if (sc.kind != ArtCell::Deco || sc.stood || sc.prop >= 0 || sc.side_flank ||
            sc.lift < HeightModel::kMinFaceTiles ||
            s.world.walk(s.x0 + seed % w, s.y0 + seed / w) != Walk::Blocked) {
            continue;
        }
        const int lvl = sc.lift;
        comp.clear();
        stack.assign(1, seed);
        seen_hi[seed] = 1;
        while (!stack.empty()) {
            const int j = stack.back();
            stack.pop_back();
            comp.push_back(j);
            const int cx = j % w, cy = j / w;
            const int next[4][2] = {{cx - 1, cy}, {cx + 1, cy}, {cx, cy - 1}, {cx, cy + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const int k = p[1] * w + p[0];
                if (seen_hi[k] || !s.known[k] || s.outside[k] || s.over[k] || !s.ground_wall_cell[k]) {
                    continue;
                }
                const ArtCell& kc = s.cells[k];
                if (kc.kind != ArtCell::Deco || kc.stood || kc.prop >= 0 || kc.side_flank ||
                    kc.lift != lvl || s.world.walk(s.x0 + p[0], s.y0 + p[1]) != Walk::Blocked) {
                    continue;
                }
                seen_hi[k] = 1;
                stack.push_back(k);
            }
        }
        int same_ground_adj = 0;
        std::set<int> drop_rows;
        for (const int j : comp) {
            const int cx = j % w, cy = j / w;
            const int next[4][2] = {{cx - 1, cy}, {cx + 1, cy}, {cx, cy - 1}, {cx, cy + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const int k = p[1] * w + p[0];
                if (!s.known[k]) continue;
                const ArtCell& nc = s.cells[k];
                if (nc.kind == ArtCell::Ground && !nc.outside && nc.lift == lvl) {
                    ++same_ground_adj;
                }
                if (p[1] == cy) {
                    const bool lower_drop =
                        ((nc.kind == ArtCell::Ground || nc.kind == ArtCell::Deco) && !nc.outside &&
                         nc.lift <= lvl - HeightModel::kMinFaceTiles) ||
                        (nc.kind == ArtCell::Face && nc.base <= lvl - HeightModel::kMinFaceTiles);
                    if (lower_drop) drop_rows.insert(cy);
                }
            }
        }
        if (same_ground_adj >= 2 && static_cast<int>(drop_rows.size()) >= HeightModel::kMinFaceTiles) {
            for (const int j : comp) s.cells[j].side_flank = true;
            for (const int j : comp) {
                const int cx = j % w, cy = j / w;
                for (const int dy : {-1, 1}) {
                    const int ny = cy + dy;
                    if (ny < 0 || ny >= h) continue;
                    const int k = ny * w + cx;
                    if (!s.known[k] || s.outside[k]) continue;
                    ArtCell& kc = s.cells[k];
                    if (kc.side_flank || kc.stood || kc.prop >= 0 || kc.lift != lvl) continue;
                    if (s.world.walk(s.x0 + cx, s.y0 + ny) != Walk::Blocked) continue;
                    const bool lone_face =
                        kc.kind == ArtCell::Face && kc.face_bottom == s.y0 + ny &&
                        (ny == 0 || s.cells[(ny - 1) * w + cx].kind != ArtCell::Face);
                    if (lone_face) {
                        kc.kind = ArtCell::Deco;
                        kc.side_flank = true;
                        continue;
                    }
                    if ((kc.kind == ArtCell::Deco || kc.over_mesa) && s.has_over[k] &&
                        (s.ground_wall_cell[k] ||
                         (kc.kind == ArtCell::Deco &&
                          ((cx + 1 < w && s.cells[ny * w + cx + 1].kind == ArtCell::Ground &&
                            s.cells[ny * w + cx + 1].lift == lvl) ||
                           (cx > 0 && s.cells[ny * w + cx - 1].kind == ArtCell::Ground &&
                            s.cells[ny * w + cx - 1].lift == lvl))))) {
                        kc.side_flank = true;
                    }
                }
            }
        }
    }
}

void mark_side_cliff_flanks(HeightSolveState& s) {
    if (!s.outdoors_walk) return;
    mark_lower_side_cliff_flanks(s);
    mark_upper_side_cliff_flanks(s);
}

void build_pass_ramps(HeightSolveState& s) {
    const int w = s.w, h = s.h, n = s.n;
    std::map<int, std::map<int, std::pair<int, int>>> columns;
    for (int i = 0; i < n; ++i) {
        const int r = s.region[i];
        if (r < 0 || s.sizes[r] > HeightModel::kMaxPassCells) continue;
        const int x = i % w, y = i / w;
        auto [it, fresh] = columns[r].try_emplace(x, y, y);
        if (!fresh) {
            it->second.first = std::min(it->second.first, y);
            it->second.second = std::max(it->second.second, y);
        }
    }
    for (const auto& [r, by_x] : columns) {
        if (static_cast<int>(by_x.size()) > HeightModel::kMaxPassColumns) continue;
        if (s.world.has_walk()) {
            int open_pass = 0;
            for (const auto& [x, rows] : by_x) {
                for (int y = rows.first; y <= rows.second; ++y) {
                    if (s.region[y * w + x] == r && s.world.walk(s.x0 + x, s.y0 + y) == Walk::Open) {
                        ++open_pass;
                    }
                }
            }
            if (open_pass == 0) continue;
        }
        struct Span { int x, top, bottom, upper, lower, up_level, low_level; };
        std::vector<Span> spans;
        std::map<std::pair<int, int>, int> pair_votes;
        for (const auto& [x, rows] : by_x) {
            bool clean = true;
            for (int y = rows.first; y <= rows.second && clean; ++y) {
                const int i = y * w + x;
                clean = s.known[i] && (s.wall[i] || s.region[i] == r);
            }
            if (!clean) continue;
            int ya = rows.first - 1;
            while (ya >= 0 && s.known[ya * w + x] && s.wall[ya * w + x] &&
                   rows.first - ya <= HeightModel::kMaxLift) --ya;
            int yb = rows.second + 1;
            while (yb < h && s.known[yb * w + x] && s.wall[yb * w + x] &&
                   yb - rows.second <= HeightModel::kMaxLift) ++yb;
            if (ya < 0 || yb >= h) continue;
            const int upper = s.region[ya * w + x], lower = s.region[yb * w + x];
            if (upper < 0 || lower < 0 || upper == r || lower == r || upper == lower) continue;
            if (s.world.has_walk()) {
                int blocked_run = 0, max_blocked = 0;
                for (int y = ya + 1; y <= yb - 1; ++y) {
                    if (s.world.walk(s.x0 + x, s.y0 + y) == Walk::Blocked) {
                        max_blocked = std::max(max_blocked, ++blocked_run);
                    } else {
                        blocked_run = 0;
                    }
                }
                if (max_blocked >= 3) continue;
            }
            spans.push_back({x, ya + 1, yb - 1, upper, lower, s.level[ya * w + x], s.level[yb * w + x]});
            ++pair_votes[{upper, lower}];
        }
        if (spans.empty()) continue;
        auto best = pair_votes.begin();
        for (auto it = pair_votes.begin(); it != pair_votes.end(); ++it) {
            if (it->second > best->second) best = it;
        }
        const auto [upper, lower] = best->first;
        int climb = 0;
        for (const Span& sp : spans) {
            if (sp.upper == upper && sp.lower == lower) {
                climb = std::max(climb, sp.up_level - sp.low_level);
            }
        }
        const int columns_needed = std::max(2, (static_cast<int>(by_x.size()) * 3 + 4) / 5);
        if (climb < 2 || best->second < columns_needed) continue;
        const int left = by_x.begin()->first, right = by_x.rbegin()->first;
        int flank = 0, flank_total = 0;
        for (const int fx : {left - 1, right + 1}) {
            const auto& rows = by_x.at(fx == left - 1 ? left : right);
            for (int y = rows.first; y <= rows.second; ++y) {
                ++flank_total;
                if (fx >= 0 && fx < w && s.known[y * w + fx] && s.wall[y * w + fx]) ++flank;
            }
        }
        if (flank * 2 < flank_total) continue;
        const int base_spans = static_cast<int>(spans.size());
        for (int i = 0; i < base_spans; ++i) {
            const Span edge = spans[i];
            if (edge.upper != upper || edge.lower != lower) continue;
            for (const int fx : {edge.x - 1, edge.x + 1}) {
                if (fx < 0 || fx >= w || by_x.count(fx)) continue;
                if (!s.known[edge.bottom * w + fx] || !s.wall[edge.bottom * w + fx]) continue;
                int ya = edge.bottom, yb = edge.bottom;
                while (ya >= 0 && s.known[ya * w + fx] && s.wall[ya * w + fx]) --ya;
                while (yb < h && s.known[yb * w + fx] && s.wall[yb * w + fx]) ++yb;
                if (ya < 0 || yb >= h) continue;
                if (s.region[ya * w + fx] != upper || s.region[yb * w + fx] != lower) continue;
                if (s.world.has_walk()) {
                    bool any_open = false;
                    int blocked_run = 0, max_blocked = 0;
                    for (int y = ya + 1; y <= yb - 1; ++y) {
                        const Walk wk = s.world.walk(s.x0 + fx, s.y0 + y);
                        if (wk == Walk::Open) {
                            any_open = true;
                            blocked_run = 0;
                        } else if (wk == Walk::Blocked) {
                            max_blocked = std::max(max_blocked, ++blocked_run);
                        } else {
                            blocked_run = 0;
                        }
                    }
                    if (!any_open || max_blocked >= 3) continue;
                }
                spans.push_back({fx, ya + 1, yb - 1, upper, lower, s.level[ya * w + fx],
                                 s.level[yb * w + fx]});
            }
        }
        if (env::debug_heights()) {
            std::fprintf(stderr, "  pass region %d: x %d..%d, climb %d from %d (absolute)\n", r,
                         s.x0 + left, s.x0 + right, climb, spans.front().low_level + s.base);
        }
        for (const Span& sp : spans) {
            if (sp.upper != upper || sp.lower != lower) continue;
            const int span_climb = sp.up_level - sp.low_level;
            if (span_climb < 2) continue;
            const int strip_rows = sp.bottom - sp.top + 1;
            const int depth =
                std::clamp(strip_rows - span_climb, (span_climb + 1) / 2, span_climb);
            const int stair_rows = depth + span_climb;
            int stair_top = sp.top, stair_bottom = sp.bottom;
            while (stair_bottom - stair_top + 1 < stair_rows && stair_top > 0) {
                const int i = (stair_top - 1) * w + sp.x;
                if (!s.known[i] || (!s.wall[i] && s.region[i] != upper)) break;
                --stair_top;
            }
            while (stair_bottom - stair_top + 1 < stair_rows && stair_bottom + 1 < h) {
                const int i = (stair_bottom + 1) * w + sp.x;
                if (!s.known[i] || (!s.wall[i] && s.region[i] != lower)) break;
                ++stair_bottom;
            }
            stair_top = stair_bottom + 1 - stair_rows;
            for (int y = std::max(0, std::min(sp.top, stair_top)); y <= stair_bottom; ++y) {
                ArtCell& cell = s.cells[y * w + sp.x];
                if (y >= stair_top) {
                    cell.kind = ArtCell::Ramp;
                    cell.lift = static_cast<std::int8_t>(sp.up_level);
                    cell.base = static_cast<std::int8_t>(sp.low_level);
                    cell.face_bottom = static_cast<std::int16_t>(s.y0 + stair_bottom);
                    cell.ramp_rows = static_cast<std::int8_t>(sp.bottom - sp.top + 1);
                    cell.stair_depth = static_cast<std::int8_t>(depth);
                    cell.stand = cell.lift;
                } else {
                    cell.kind = s.wall[y * w + sp.x] ? ArtCell::Deco : ArtCell::Ground;
                    cell.lift = static_cast<std::int8_t>(sp.up_level);
                    cell.stand = cell.lift;
                }
            }
        }
    }
}

// A blocked cell of non-rock art boxed in by a cliff's rock (a speck of
// its texture without role=wall) splits the rock run into pieces that each
// solve on their own: the speck takes a level and the rock under it lies flat
// there, a one-cell groove of floor in the face (grooves at the
// foot level along a ledge's south cliff, flat patches at its rim level). Where
// the rock below runs to the map's south edge over the edge fill's foot rock,
// the speck is part of that hanging cliff. So is a speck in the map's last
// row, framed by rock above and beside it: the fill copies it down a column
// between the foot rock, and that copy is foot rock too.
void absorb_hanging_cliff_specks(HeightSolveState& s) {
    const int w = s.w, h = s.h;
    auto wall_at = [&](int x, int y) {
        return x >= 0 && y >= 0 && x < w && y < h && s.known[y * w + x] && s.wall[y * w + x];
    };
    auto foot_rock_at = [&](int x, int y) {
        return x >= 0 && y >= 0 && x < w && y < h && s.foot_rock[y * w + x];
    };
    auto filler_at = [&](int x, int y) {
        return y < h && s.known[y * w + x] && !s.wall[y * w + x] && s.world.filler(s.x0 + x, s.y0 + y);
    };
    // The fill's copy of a last-row speck: a column of fill ground the foot
    // rock flanks on both sides.
    auto copied_speck = [&](int x, int y) {
        return filler_at(x, y) && foot_rock_at(x - 1, y) && foot_rock_at(x + 1, y);
    };
    auto speck = [&](int x, int y) {
        const int i = y * w + x;
        const int r = s.region[i];
        if (r < 0 || !s.known[i] || s.wall[i] || s.over[i] || s.foot_rock[i] ||
            s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked || s.world.filler(s.x0 + x, s.y0 + y) ||
            !wall_at(x, y - 1) || !wall_at(x - 1, y) || !wall_at(x + 1, y)) {
            return false;
        }
        return (s.sizes[r] == 1 && wall_at(x, y + 1)) || on_south_map_edge(s, x, y);
    };
    std::vector<int> found, copies;
    for (int y = 1; y + 1 < h; ++y) {
        for (int x = 1; x + 1 < w; ++x) {
            if (!speck(x, y)) continue;
            if (on_south_map_edge(s, x, y)) {
                if (!foot_rock_at(x, y + 1) && !copied_speck(x, y + 1)) continue;
                found.push_back(y * w + x);
                for (int k = y + 1; k < h && copied_speck(x, k); ++k) copies.push_back(k * w + x);
                continue;
            }
            int k = y + 1;
            while (k < h && (wall_at(x, k) || (k + 1 < h && speck(x, k)))) ++k;
            if (k < h && foot_rock_at(x, k) && on_south_map_edge(s, x, k - 1)) found.push_back(y * w + x);
        }
    }
    for (const int i : found) {
        s.wall[i] = 1;
        s.region[i] = -1;
        s.level[i] = INT_MIN;
    }
    for (const int i : copies) s.foot_rock[static_cast<std::size_t>(i)] = 1;
}

struct TerraceCand {
    int x = 0, ya = 0, yb = 0, first_blocked = 0;
    int ha = INT_MIN, top = 0, hb = 0, lo = 0;
    bool first_over = false;
    bool first_ground = false;
    bool over = false;
    bool ground = false;
    bool can_prop = false;
};

struct SummitResult {
    int yb = 0, top = 0, foot = INT_MIN, face_rows = 0;
};

struct RunDrop {
    int foot = 0, face_cap = 0;
    bool hang_short = false;
};

struct LiftPassState {
    HeightSolveState& s_;
    int w_ = 0, h_ = 0, n_ = 0;

    std::vector<int> open_level_;
    std::vector<int> overhang_lvl_;
    int min_open_lvl_ = INT_MAX;

    std::vector<int> component_;
    std::vector<int> touch_min_, touch_max_, comp_min_ground_y_;

    std::vector<int> indoor_walk_lvl_;
    const std::vector<int>* walk_lvl_ptr_ = nullptr;
    std::vector<std::uint8_t> seg_open_rim_;
    std::vector<int> flank_lvl_;
    std::vector<int> flank_run_down_;

    int min_known_y_ = 0;
    bool north_map_edge_ = false;
    int map_x0_ = 0, map_y0_ = 0, map_x1_ = 0, map_y1_ = 0;
    bool has_map_box_ = false;
    int rom_north_y_ = 0, north_ref_y_ = 0;

    std::vector<TerraceCand> terrace_cands_;
    std::vector<int> terrace_col_begin_;
    std::vector<std::uint8_t> unbounded_;
    std::vector<std::uint8_t> south_tail_;

    explicit LiftPassState(HeightSolveState& state)
        : s_(state), w_(state.w), h_(state.h), n_(state.n) {}

    void seed_cell_lifts_and_overhangs() {
        for (int i = 0; i < n_; ++i) {
            if (s_.level[i] != INT_MIN) {
                s_.cells[i].lift = static_cast<std::int8_t>(s_.level[i]);
                s_.cells[i].stand = s_.cells[i].lift;
            }
            s_.cells[i].water = s_.ground_blend[i] != 0;
        }
        open_level_.assign(static_cast<std::size_t>(n_), INT_MIN);
        overhang_lvl_.assign(static_cast<std::size_t>(n_), -1);
        if (!s_.outdoors_walk) return;

        std::vector<int> oq;
        for (int i = 0; i < n_; ++i) {
            if (s_.level[i] == INT_MIN || s_.pass_gap[i]) continue;
            if (s_.world.walk(s_.x0 + i % w_, s_.y0 + i / w_) != Walk::Open) continue;
            open_level_[i] = s_.level[i];
            min_open_lvl_ = std::min(min_open_lvl_, s_.level[i]);
            oq.push_back(i);
        }
        for (std::size_t head = 0; head < oq.size(); ++head) {
            const int j = oq[head];
            const int x = j % w_, y = j / w_;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w_ || p[1] >= h_) continue;
                const int k = p[1] * w_ + p[0];
                if (!s_.known[k] || s_.pass_gap[k] || s_.explicit_wall_cell[k] ||
                    open_level_[k] != INT_MIN) {
                    continue;
                }
                if (s_.world.walk(s_.x0 + p[0], s_.y0 + p[1]) != Walk::Open) continue;
                open_level_[k] = open_level_[j];
                oq.push_back(k);
            }
        }
        std::vector<int> dist(static_cast<std::size_t>(n_), INT_MAX);
        std::vector<int> src_lvl(static_cast<std::size_t>(n_), -1);
        std::vector<int> q;
        for (int i = 0; i < n_; ++i) {
            if (!s_.over_mesa[i] || s_.level[i] == INT_MIN) continue;
            dist[i] = 0;
            src_lvl[i] = s_.level[i];
            q.push_back(i);
        }
        for (std::size_t head = 0; head < q.size(); ++head) {
            const int j = q[head];
            const int d = dist[j];
            if (d >= 5) continue;
            const int sl = src_lvl[j];
            const int x = j % w_, y = j / w_;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w_ || p[1] >= h_) continue;
                const int k = p[1] * w_ + p[0];
                if (!s_.known[k] || !s_.has_over[k] || s_.cells[k].prop >= 0) continue;
                const int nd = d + 1;
                const bool is_open = s_.world.walk(s_.x0 + p[0], s_.y0 + p[1]) == Walk::Open;
                if (!is_open) {
                    if (d >= 2 || !s_.has_over[k] ||
                        (s_.explicit_wall_cell[k] && !s_.ground_wall_cell[k])) {
                        continue;
                    }
                } else {
                    const int cur_lvl = s_.level[k] != INT_MIN ? s_.level[k] : open_level_[k];
                    if (cur_lvl == INT_MIN || sl - cur_lvl < 2) continue;
                }
                if (nd < dist[k] || (nd == dist[k] && sl > src_lvl[k])) {
                    const bool fresh = dist[k] == INT_MAX;
                    dist[k] = nd;
                    src_lvl[k] = sl;
                    if (is_open) overhang_lvl_[k] = sl;
                    if (fresh) q.push_back(k);
                }
            }
        }
        for (int i = 0; i < n_; ++i) {
            if (overhang_lvl_[i] >= 0) s_.cells[i].overhang = static_cast<std::int8_t>(overhang_lvl_[i]);
        }
    }

    void label_wall_components() {
        component_.assign(static_cast<std::size_t>(n_), -1);
        std::vector<int> stack;
        for (int i = 0; i < n_; ++i) {
            if (!s_.known[i] || !s_.wall[i] || component_[i] >= 0) continue;
            const int id = static_cast<int>(touch_min_.size());
            int lo = INT_MAX, hi = INT_MIN, min_gy = INT_MAX;
            component_[i] = id;
            stack.push_back(i);
            while (!stack.empty()) {
                const int j = stack.back();
                stack.pop_back();
                const int x = j % w_, y = j / w_;
                const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
                for (const auto& p : next) {
                    if (p[0] < 0 || p[1] < 0 || p[0] >= w_ || p[1] >= h_) continue;
                    const int k = p[1] * w_ + p[0];
                    if (!s_.known[k]) continue;
                    if (!s_.wall[k]) {
                        if (!s_.world.filler(s_.x0 + p[0], s_.y0 + p[1])) {
                            min_gy = std::min(min_gy, p[1]);
                        }
                        if (s_.level[k] != INT_MIN) {
                            lo = std::min(lo, s_.level[k]);
                            hi = std::max(hi, s_.level[k]);
                        }
                        continue;
                    }
                    if (component_[k] >= 0) continue;
                    component_[k] = id;
                    stack.push_back(k);
                }
            }
            touch_min_.push_back(lo);
            touch_max_.push_back(hi);
            comp_min_ground_y_.push_back(min_gy);
        }
    }

    void compute_walk_segmentation_and_flanks() {
        walk_lvl_ptr_ = &open_level_;
        if (!s_.outdoors_walk && s_.world.has_walk()) {
            indoor_walk_lvl_.assign(static_cast<std::size_t>(n_), INT_MIN);
            std::vector<int> wq;
            for (int i = 0; i < n_; ++i) {
                if (s_.outside[i] || s_.level[i] == INT_MIN || s_.pass_gap[i]) continue;
                if (s_.world.walk(s_.x0 + i % w_, s_.y0 + i / w_) != Walk::Open) continue;
                indoor_walk_lvl_[i] = s_.level[i];
                wq.push_back(i);
            }
            for (std::size_t head = 0; head < wq.size(); ++head) {
                const int j = wq[head];
                const int x = j % w_, y = j / w_;
                const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
                for (const auto& p : next) {
                    if (p[0] < 0 || p[1] < 0 || p[0] >= w_ || p[1] >= h_) continue;
                    const int k = p[1] * w_ + p[0];
                    if (!s_.known[k] || s_.outside[k] || s_.pass_gap[k] || s_.explicit_wall_cell[k] ||
                        indoor_walk_lvl_[k] != INT_MIN) {
                        continue;
                    }
                    if (s_.world.walk(s_.x0 + p[0], s_.y0 + p[1]) != Walk::Open) continue;
                    indoor_walk_lvl_[k] = indoor_walk_lvl_[j];
                    wq.push_back(k);
                }
            }
            walk_lvl_ptr_ = &indoor_walk_lvl_;
        }
        const std::vector<int>& seg_walk_lvl = *walk_lvl_ptr_;
        seg_open_rim_.assign(static_cast<std::size_t>(n_), 0);
        for (int i = 0; i < n_; ++i) {
            if (!s_.known[i] || s_.outside[i] || !s_.wall[i] || s_.over[i] || s_.explicit_wall_cell[i]) continue;
            const int wl = seg_walk_lvl[i];
            if (wl == INT_MIN) continue;
            const int comp = component_[i];
            if (comp >= 0 && touch_min_[comp] != INT_MAX && wl > touch_min_[comp]) {
                seg_open_rim_[i] = 1;
            }
        }
        flank_lvl_.assign(static_cast<std::size_t>(n_), INT_MIN);
        for (int cy = 0; cy < h_; ++cy) {
            for (int cx = 0; cx < w_; ++cx) {
                const int i = cy * w_ + cx;
                if (!s_.known[i] || !s_.wall[i] || s_.outside[i]) continue;
                int best = INT_MIN;
                for (const int dir : {-1, 1}) {
                    for (int d = 1; d <= 2; ++d) {
                        const int nx = cx + dir * d;
                        if (nx < 0 || nx >= w_) break;
                        const int k = cy * w_ + nx;
                        if (!s_.known[k] || s_.outside[k]) break;
                        if (s_.wall[k]) continue;
                        if (s_.level[k] != INT_MIN) best = std::max(best, s_.level[k]);
                        break;
                    }
                }
                if (best == INT_MIN) {
                    // Look inward from a map-border canyon wall to the bordering terrace
                    // so the wall steps down with the canyon.
                    for (const int edge_dir : {-1, 1}) {
                        bool pure_wall_to_edge = true;
                        for (int nx = cx + edge_dir; nx >= 0 && nx < w_; nx += edge_dir) {
                            const int k = cy * w_ + nx;
                            if (!s_.known[k]) break;
                            if (!s_.wall[k] || s_.outside[k]) {
                                pure_wall_to_edge = false;
                                break;
                            }
                        }
                        if (!pure_wall_to_edge) continue;
                        const int in_dir = -edge_dir;
                        for (int d = 1; d <= 12; ++d) {
                            const int nx = cx + in_dir * d;
                            if (nx < 0 || nx >= w_) break;
                            const int k = cy * w_ + nx;
                            if (!s_.known[k] || s_.outside[k]) break;
                            if (s_.wall[k]) continue;
                            if (s_.level[k] != INT_MIN) best = std::max(best, s_.level[k]);
                            break;
                        }
                    }
                }
                flank_lvl_[i] = best;
            }
        }
        flank_run_down_.assign(static_cast<std::size_t>(n_), 0);
        for (int cy = h_ - 1; cy >= 0; --cy) {
            for (int cx = 0; cx < w_; ++cx) {
                const int i = cy * w_ + cx;
                if (flank_lvl_[i] == INT_MIN) continue;
                flank_run_down_[i] =
                    (cy + 1 < h_ && flank_lvl_[(cy + 1) * w_ + cx] == flank_lvl_[i])
                        ? flank_run_down_[(cy + 1) * w_ + cx] + 1
                        : 1;
            }
        }
    }

    void measure_north_edge() {
        min_known_y_ = h_;
        for (int cy = 0; cy < h_ && min_known_y_ == h_; ++cy) {
            for (int cx = 0; cx < w_; ++cx) {
                if (s_.known[cy * w_ + cx]) {
                    min_known_y_ = cy;
                    break;
                }
            }
        }
        auto world_row_blank = [&](int wy) {
            for (int cx = 0; cx < w_; ++cx) {
                const WorldCell* wc = s_.world.cell(s_.x0 + cx, wy);
                if (wc && (wc->entry[0] || wc->entry[1] || wc->entry[2] || wc->entry[3])) return false;
            }
            return true;
        };
        north_map_edge_ = min_known_y_ < h_ && world_row_blank(s_.y0 + min_known_y_ - 1) &&
                          world_row_blank(s_.y0 + min_known_y_ - 2);
        has_map_box_ = s_.world.map_box(&map_x0_, &map_y0_, &map_x1_, &map_y1_);
        rom_north_y_ = has_map_box_ ? map_y0_ - s_.y0 : min_known_y_;
        north_ref_y_ = (has_map_box_ && rom_north_y_ >= 0 && rom_north_y_ < h_) ? rom_north_y_ : min_known_y_;
    }

    int seg_blocked_below(int cx, int cy, int end_y, int wl) const {
        const std::vector<int>& seg_walk_lvl = *walk_lvl_ptr_;
        int k = cy;
        while (k <= end_y && seg_open_rim_[k * w_ + cx] && seg_walk_lvl[k * w_ + cx] == wl) ++k;
        int blocked = 0;
        while (k <= end_y && s_.world.walk(s_.x0 + cx, s_.y0 + k) == Walk::Blocked &&
               !s_.over[k * w_ + cx]) {
            ++blocked;
            ++k;
        }
        return blocked;
    }

    // A non-voting ground scrap in the map's top row is a cropped cliff top, not a level.
    bool edge_scrap(int x, int ya) const {
        if (!north_map_edge_ || ya <= min_known_y_) return false;
        const int r = s_.region[(ya - 1) * w_ + x];
        if (ya - 1 != min_known_y_ &&
            (!s_.world.void_framed() || ya - 2 != min_known_y_ ||
             s_.region[min_known_y_ * w_ + x] != r ||
             s_.world.walk(s_.x0 + x, s_.y0 + ya - 1) != Walk::Blocked)) {
            return false;
        }
        return r >= 0 && s_.sizes[r] < HeightModel::kMinVotingRegion;
    }

    int region_above(int x, int ya) const {
        return ya > 0 && !edge_scrap(x, ya) ? s_.region[(ya - 1) * w_ + x] : -1;
    }

    bool has_local_lower(int x, int lo, int hb, int y_lo, int y_hi, int reach) const {
        if (lo == INT_MAX || hb == INT_MIN || lo >= hb) return false;
        const int cx0 = std::max(0, x - reach), cx1 = std::min(w_ - 1, x + reach);
        const int cy0 = std::max(0, y_lo), cy1 = std::min(h_ - 1, y_hi);
        for (int cy = cy0; cy <= cy1; ++cy) {
            for (int cx = cx0; cx <= cx1; ++cx) {
                const int k = cy * w_ + cx;
                if (!s_.known[k] || s_.wall[k] || s_.level[k] == INT_MIN) continue;
                if (north_map_edge_ && cy == min_known_y_ && s_.region[k] >= 0 &&
                    s_.sizes[s_.region[k]] < HeightModel::kMinVotingRegion) {
                    continue;
                }
                if (s_.level[k] <= lo) return true;
            }
        }
        return false;
    }

    int split_wall_run(int x, int ya, int full_end, int run_ha, int final_hb,
                       int* split_hb, int* next_ha, int* lobe_split_ol) const {
        const std::vector<int>& seg_walk_lvl = *walk_lvl_ptr_;
        int y = ya;
        int non_over_seen = 0, blocked_seen = 0;
        while (y < h_ && s_.known[y * w_ + x] && s_.wall[y * w_ + x]) {
            if (s_.world.void_framed() && ya == min_known_y_ && run_ha == INT_MIN &&
                blocked_seen >= 5 && s_.ground_wall_cell[(y - 1) * w_ + x] &&
                !s_.ground_wall_cell[y * w_ + x] && full_end - y >= 3 &&
                s_.has_over[(y - 1) * w_ + x] && !s_.ground_wall_cell[(y + 1) * w_ + x] &&
                !s_.ground_wall_cell[(y + 2) * w_ + x]) {
                const int floor = flank_lvl_[y * w_ + x];
                if (floor != INT_MIN && flank_run_down_[y * w_ + x] >= 3) {
                    *split_hb = *next_ha = floor;
                    break;
                }
            }
            if (seg_open_rim_[y * w_ + x]) {
                const int wl = seg_walk_lvl[y * w_ + x];
                const bool has_lower_face =
                    seg_blocked_below(x, y, full_end, wl) >= HeightModel::kMinFaceTiles;
                const bool same_lvl_lobe =
                    y > ya && blocked_seen >= HeightModel::kMinFaceTiles && run_ha == wl &&
                    has_lower_face;
                const bool mid_walk_terrace =
                    y > ya && run_ha != INT_MIN && final_hb != INT_MIN &&
                    wl < run_ha && wl > final_hb && y - ya >= run_ha - wl &&
                    blocked_seen >= HeightModel::kMinFaceTiles && has_lower_face;
                const bool raised_lobe =
                    run_ha != INT_MIN && final_hb != INT_MIN &&
                    wl >= std::max(run_ha, final_hb) + HeightModel::kMinFaceTiles &&
                    has_lower_face;
                if (same_lvl_lobe || mid_walk_terrace || raised_lobe) {
                    if (y != ya) {
                        *split_hb = wl;
                        *next_ha = wl;
                    }
                    *lobe_split_ol = wl;
                    break;
                }
            }
            if (s_.world.walk(s_.x0 + x, s_.y0 + y) == Walk::Blocked && !s_.over[y * w_ + x]) {
                ++blocked_seen;
            }
            if (non_over_seen >= HeightModel::kMinFaceTiles && s_.over[y * w_ + x]) {
                bool beside_mesa = false;
                int mesa_lvl = INT_MIN;
                for (const int nx : {x - 1, x + 1}) {
                    if (nx >= 0 && nx < w_ && s_.over_mesa[y * w_ + nx]) {
                        beside_mesa = true;
                        if (s_.level[y * w_ + nx] != INT_MIN) {
                            mesa_lvl = s_.level[y * w_ + nx];
                            break;
                        }
                    }
                }
                if (beside_mesa) {
                    if (mesa_lvl != INT_MIN) {
                        *split_hb = mesa_lvl;
                        *next_ha = mesa_lvl;
                    }
                    break;
                }
            }
            const int fl = flank_lvl_[y * w_ + x];
            // A border wall steps down with canyon terraces, stopping above the lowest ground.
            const int wall_lo = touch_min_[component_[ya * w_ + x]];
            const bool border_drop =
                final_hb == INT_MIN && on_south_map_edge(s_, x, full_end) &&
                full_end - y + 1 >= HeightModel::kMinFaceTiles &&
                wall_lo != INT_MAX && fl > wall_lo;
            if (run_ha != INT_MIN && (final_hb != INT_MIN || border_drop) &&
                y - ya >= HeightModel::kMinFaceTiles && fl != INT_MIN && fl < run_ha &&
                y - ya >= run_ha - fl &&
                (border_drop || fl > final_hb ||
                 (fl == final_hb && full_end - y + 1 >= 6 && !s_.explicit_wall_cell[y * w_ + x]))) {
                const bool tall_double =
                    !border_drop && fl > final_hb && (full_end - ya + 1) > (run_ha - final_hb) &&
                    (full_end - y + 1) >= (fl - final_hb) + 2;
                const int need_rows = tall_double ? HeightModel::kMinFaceTiles : 4;
                const int col_rows = std::min(flank_run_down_[y * w_ + x], full_end - y + 1);
                if (col_rows >= need_rows) {
                    *split_hb = fl;
                    *next_ha = fl;
                    break;
                }
            }
            if (!s_.over[y * w_ + x]) ++non_over_seen;
            ++y;
        }
        return y;
    }

    // Trim walkable floor rows past a cliff's 1-row open foot while keeping its drop.
    int trim_walkable_foot(int x, int ya, int yb, int ha, int hb, int lo) const {
        if (!s_.outdoors_walk || hb == INT_MIN || ha == INT_MIN || hb >= ha) return yb;
        const int min_drop = ha - hb;
        auto blocked_above = [&](int from) {
            int cnt = 0;
            for (int k = from; k >= ya; --k) {
                if (s_.world.walk(s_.x0 + x, s_.y0 + k) != Walk::Blocked || s_.over[k * w_ + x]) break;
                ++cnt;
            }
            return cnt;
        };
        int foot_end = yb;
        while (foot_end > ya && s_.world.walk(s_.x0 + x, s_.y0 + foot_end) == Walk::Open &&
               !s_.explicit_wall_cell[foot_end * w_ + x]) {
            --foot_end;
        }
        if (yb - foot_end >= 2 && foot_end + 1 - ya + 1 >= min_drop &&
            blocked_above(foot_end) >= HeightModel::kMinFaceTiles) {
            return foot_end + 1;
        }
        if (has_local_lower(x, lo, hb, ya, yb + 2, 5)) {
            int trim_end = yb;
            while (trim_end > ya && s_.world.walk(s_.x0 + x, s_.y0 + trim_end) == Walk::Open &&
                   !s_.explicit_wall_cell[trim_end * w_ + x] && !s_.over[trim_end * w_ + x]) {
                --trim_end;
            }
            if (trim_end < yb && blocked_above(trim_end) >= min_drop) return trim_end;
        }
        return yb;
    }

    // A rock wall rising from the map's north edge stands its full drawn height
    // as a summit face when it meets the minimum row count and is all blocked.
    SummitResult resolve_north_edge_summit(int x, int ya, int yb, int run_end, int ha, int hb,
                                           int next_ha, int lo, int hi, int comp,
                                           bool at_north_edge, bool over_run, int top) const {
        constexpr int kNorthEdgeFaceMinRows = 8;
        int summit_base = hb != INT_MIN ? hb : next_ha;
        if (summit_base == INT_MIN && run_end + 1 < h_ && s_.over[(run_end + 1) * w_ + x]) {
            for (const int nx : {x - 1, x + 1}) {
                const int k = (run_end + 1) * w_ + nx;
                if (nx >= 0 && nx < w_ && s_.over_mesa[k] && s_.level[k] != INT_MIN) {
                    summit_base = s_.level[k];
                    break;
                }
            }
        }
        const int summit_ya = (has_map_box_ && ya < rom_north_y_ && rom_north_y_ <= yb &&
                               s_.world.filler(s_.x0 + x, s_.y0 + ya))
                                  ? rom_north_y_
                                  : ya;
        int summit_yb = yb;
        if (at_north_edge && ha == INT_MIN && !over_run && s_.world.has_walk()) {
            if (summit_base == INT_MIN) {
                while (summit_yb >= summit_ya &&
                       (s_.over[summit_yb * w_ + x] || s_.forest_over[summit_yb * w_ + x] ||
                        s_.has_over[summit_yb * w_ + x])) {
                    --summit_yb;
                }
                const bool trimmed_canopy = summit_yb < run_end &&
                    (s_.over[(summit_yb + 1) * w_ + x] || s_.forest_over[(summit_yb + 1) * w_ + x] ||
                     s_.has_over[(summit_yb + 1) * w_ + x]);
                const bool to_south_edge = on_south_map_edge(s_, x, run_end);
                if (trimmed_canopy || to_south_edge) {
                    if (!trimmed_canopy && has_map_box_ && s_.y0 + summit_yb >= map_y1_) {
                        summit_yb = map_y1_ - 1 - s_.y0;
                    }
                    const int cy0 = trimmed_canopy ? summit_yb + 1 : summit_ya;
                    const int cy1 = trimmed_canopy ? run_end : summit_yb;
                    for (int d = 1; d < w_ && summit_base == INT_MIN; ++d) {
                        for (const int dir : {-1, 1}) {
                            const int nx = x + dir * d;
                            if (nx < 0 || nx >= w_) continue;
                            for (int cy = cy0; cy <= cy1; ++cy) {
                                const int k = cy * w_ + nx;
                                if (!s_.known[k] || s_.wall[k] || s_.outside[k] || s_.ground_blend[k]) {
                                    continue;
                                }
                                if (s_.level[k] != INT_MIN) {
                                    summit_base = s_.level[k];
                                    break;
                                }
                            }
                            if (summit_base != INT_MIN) break;
                        }
                    }
                    if (summit_base == INT_MIN && lo != INT_MAX) summit_base = lo;
                }
            } else if (hb != INT_MIN) {
                while (summit_yb >= summit_ya && yb - summit_yb < 2 &&
                       s_.world.walk(s_.x0 + x, s_.y0 + summit_yb) == Walk::Open) {
                    --summit_yb;
                }
                if (has_map_box_ && ya < rom_north_y_ && rom_north_y_ <= summit_yb &&
                    s_.world.filler(s_.x0 + x, s_.y0 + ya) &&
                    s_.explicit_wall_cell[rom_north_y_ * w_ + x]) {
                    int exp_end = summit_yb;
                    while (exp_end >= rom_north_y_ && !s_.explicit_wall_cell[exp_end * w_ + x]) {
                        --exp_end;
                    }
                    if (summit_yb - exp_end >= 2 &&
                        exp_end - rom_north_y_ + 1 >= HeightModel::kMinFaceTiles) {
                        summit_yb = exp_end;
                    }
                }
            }
        }
        const int summit_run = summit_yb - summit_ya + 1;
        SummitResult res{yb, top, INT_MIN, summit_run};
        int summit_explicit_rows = 0;
        for (int k = summit_ya; k <= summit_yb; ++k) {
            if (s_.explicit_wall_cell[k * w_ + x]) ++summit_explicit_rows;
        }
        const bool summit_explicit = summit_explicit_rows > 0;
        const bool strong_explicit_north =
            s_.world.void_framed() &&
            summit_run >= HeightModel::kMinFaceTiles &&
            summit_explicit_rows * 2 >= summit_run &&
            !s_.world.filler(s_.x0 + x, s_.y0 + summit_ya);
        const bool short_filled_north_cliff =
            has_map_box_ && ya < rom_north_y_ && rom_north_y_ <= summit_yb &&
            s_.world.filler(s_.x0 + x, s_.y0 + ya) &&
            summit_run >= HeightModel::kMinFaceTiles &&
            summit_run < kNorthEdgeFaceMinRows &&
            (summit_yb - ya + 1) >= kNorthEdgeFaceMinRows &&
            summit_explicit;
        if (short_filled_north_cliff && run_end + 1 < h_ && s_.pass_gap[(run_end + 1) * w_ + x] &&
            hi != INT_MIN && hi > summit_base) {
            summit_base = hi;
        }
        const int need_summit_rows =
            (short_filled_north_cliff || strong_explicit_north)
                ? HeightModel::kMinFaceTiles
                : kNorthEdgeFaceMinRows;
        if (!s_.stitched_north_neighbor && at_north_edge && ha == INT_MIN &&
            summit_base != INT_MIN &&
            !over_run && summit_run >= need_summit_rows &&
            (strong_explicit_north || comp_min_ground_y_[comp] >= north_ref_y_ + need_summit_rows) &&
            s_.world.has_walk()) {
            const int rise = short_filled_north_cliff
                                 ? std::min(summit_yb - ya + 1, kNorthEdgeFaceMinRows)
                                 : summit_run;
            if (rise > top - summit_base) {
                const int check_ya = short_filled_north_cliff ? ya : summit_ya;
                bool all_blocked = true;
                for (int k = check_ya; k <= summit_yb && all_blocked; ++k) {
                    all_blocked = s_.world.walk(s_.x0 + x, s_.y0 + k) == Walk::Blocked;
                }
                if (all_blocked) {
                    res.yb = summit_yb;
                    res.top = std::min(summit_base + rise, HeightModel::kMaxLift);
                    res.foot = summit_base;
                    res.face_rows = rise;
                }
            }
        }
        return res;
    }

    RunDrop resolve_run_drop(int x, int ya, int yb, int run_end, int run, int above, int ha,
                             int hb, int split_hb, int lo, int top, bool over_run) {
        RunDrop d{top, run, false};
        // Ground below is south-edge copied foot rock: hang the whole rock run past it.
        const bool over_foot_rock =
            above >= 0 && split_hb == INT_MIN && run_end + 1 < h_ &&
            s_.foot_rock[static_cast<std::size_t>((run_end + 1) * w_ + x)] &&
            on_south_map_edge(s_, x, run_end);
        if (over_foot_rock && hb != INT_MIN && hb < top && ha != INT_MIN &&
            run >= HeightModel::kMinFaceTiles && !over_run) {
            d.foot = std::min(hb, std::max(0, top - run));
            d.hang_short = top - run < 0;
        } else if (hb != INT_MIN && hb < top) {
            d.foot = hb;
            if (lo != INT_MAX && lo < hb) {
                int first_blocked = ya;
                if (s_.outdoors_walk) {
                    while (first_blocked <= yb &&
                           s_.world.walk(s_.x0 + x, s_.y0 + first_blocked) != Walk::Blocked) {
                        ++first_blocked;
                    }
                }
                int blocked_wall = 0, explicit_cnt = 0;
                for (int k = first_blocked; k <= yb; ++k) {
                    if (!s_.outdoors_walk || s_.world.walk(s_.x0 + x, s_.y0 + k) == Walk::Blocked) {
                        ++blocked_wall;
                    }
                    if (s_.explicit_wall_cell[k * w_ + x]) ++explicit_cnt;
                }
                const int blocked_len = yb - first_blocked + 1;
                const bool over_below =
                    run > (top - hb) + 1 &&
                    run_end + 1 < h_ && s_.has_over[(run_end + 1) * w_ + x];
                const bool over_terrace =
                    over_below &&
                    (s_.explicit_wall_cell[ya * w_ + x] ||
                     (ya + 1 <= yb && s_.explicit_wall_cell[(ya + 1) * w_ + x]));
                bool beside_terrace_face = false;
                if (s_.outdoors_walk && first_blocked <= yb &&
                    blocked_len == (top - hb) + 1 && x > 0) {
                    int prev_face = 0;
                    for (int k = first_blocked; k <= yb; ++k) {
                        const ArtCell& pc = s_.cells[k * w_ + (x - 1)];
                        if (pc.kind == ArtCell::Face && pc.lift == top && pc.base <= lo) ++prev_face;
                    }
                    beside_terrace_face = prev_face >= (top - hb) + 1;
                }
                const bool ground_base =
                    s_.outdoors_walk && first_blocked <= yb &&
                    blocked_wall == blocked_len &&
                    blocked_wall >= HeightModel::kMinFaceTiles &&
                    has_local_lower(x, lo, hb, first_blocked, yb, 4);
                const bool ground_tall = blocked_len > (top - hb) + 1;
                const bool ground_can_prop = ground_base && blocked_len == (top - hb) + 1;
                const bool ground_terrace =
                    ground_base &&
                    (ground_tall || beside_terrace_face) &&
                    explicit_cnt >= HeightModel::kMinFaceTiles;
                if (over_below || (ground_base && ground_tall) || ground_can_prop) {
                    terrace_cands_.push_back({x, ya, yb, first_blocked, ha, top, hb, lo,
                                              over_terrace, ground_terrace, over_below,
                                              ground_base && ground_tall, ground_can_prop});
                }
                if (over_terrace || ground_terrace) {
                    d.foot = lo;
                    if (ground_terrace) d.face_cap = blocked_len;
                }
            }
        } else if (hb == INT_MIN && ha != INT_MIN && yb < run_end &&
                   (!over_run || (ya > 0 && s_.over_mesa[(ya - 1) * w_ + x])) &&
                   [&] {
                       for (int fk = yb + 1; fk <= run_end; ++fk) {
                           if (s_.forest_over[fk * w_ + x]) return true;
                       }
                       return false;
                   }()) {
            if (lo != INT_MAX && lo < top) {
                d.foot = lo;
            } else if (min_open_lvl_ < top) {
                d.foot = min_open_lvl_;
            }
        } else if (const CanopyTail tail = hb == INT_MIN && ha != INT_MIN
                                               ? canopy_tail(s_, x, ya, yb, run_end)
                                               : CanopyTail::None;
                   tail == CanopyTail::Flat) {
            // Keep crowns past this art on the ground they border.
        } else if (hb == INT_MIN && ha != INT_MIN && run >= HeightModel::kMinFaceTiles &&
                   !over_run && run_crosses_south_map_edge(s_, x, yb, run_end)) {
            d.foot = std::max(0, top - run);
            d.hang_short = top - run < 0;
        } else if (hb == INT_MIN && run >= HeightModel::kMinFaceTiles &&
                   lo != INT_MIN && lo < top && !over_run) {
            d.foot = lo;
        }
        return d;
    }

    void write_column_run(int x, int ya, int yb, int run_end, int run, int ha, int hb,
                          int top, int foot, int face_cap, bool hang_short,
                          int summit_foot, bool behind_mesa_canopy) {
        const int drop = top - foot;
        const int face_cells = drop > 0 ? std::min({drop, run, face_cap}) : 0;
        const bool top_cropped =
            north_map_edge_ && ya == min_known_y_ && ha == INT_MIN && hb != INT_MIN &&
            hb == foot && face_cells >= HeightModel::kMinFaceTiles && face_cells < drop &&
            face_cells * 2 >= drop;
        // A short face above walkable ground reaches up into upper ground rather
        // than hanging undrawn rows over the path.
        const bool terrace_cand =
            !terrace_cands_.empty() && terrace_cands_.back().x == x && terrace_cands_.back().ya == ya;
        auto walked_under = [&](int rows) {
            for (int k = yb + 1; k <= yb + rows && k < h_; ++k) {
                const int ki = k * w_ + x;
                if ((s_.level[ki] == foot || (k <= run_end && hb == foot)) &&
                    s_.world.walk(s_.x0 + x, s_.y0 + k) == Walk::Open) {
                    return true;
                }
            }
            return false;
        };
        int raise_rows = 0;
        if (s_.outdoors_walk && hb != INT_MIN && foot == hb && face_cells == run &&
            face_cells < drop && !top_cropped && !hang_short && summit_foot == INT_MIN &&
            !terrace_cand && walked_under(drop - face_cells)) {
            const int need = drop - face_cells;
            while (raise_rows < need && ya - raise_rows - 1 >= 0) {
                const int ka = (ya - raise_rows - 1) * w_ + x;
                const ArtCell& upper = s_.cells[ka];
                if (upper.kind != ArtCell::Ground || upper.lift != top || upper.prop >= 0 ||
                    upper.tree >= 0 || s_.outside[ka] || s_.wall[ka]) {
                    break;
                }
                ++raise_rows;
            }
            if (raise_rows < need) raise_rows = 0;
        }
        const int art_base =
            (drop <= face_cells || top_cropped || raise_rows > 0) ? foot : top - face_cells;
        for (int k = ya - raise_rows; k < ya; ++k) {
            ArtCell& cell = s_.cells[k * w_ + x];
            cell.kind = ArtCell::Face;
            cell.lift = static_cast<std::int8_t>(top);
            cell.base = static_cast<std::int8_t>(foot);
            cell.art_base = static_cast<std::int8_t>(art_base);
            cell.face_bottom = static_cast<std::int16_t>(s_.y0 + yb);
            cell.stand = cell.lift;
        }
        const int below_stand = hb != INT_MIN ? hb : foot;
        int rim_start = behind_mesa_canopy ? (yb + 1) : ya;
        if (drop == 0 && ha != INT_MIN && hb != INT_MIN && ha < hb && s_.world.has_walk()) {
            int k = ya;
            while (k <= yb && !s_.has_over[k * w_ + x] &&
                   s_.world.walk(s_.x0 + x, s_.y0 + k) == Walk::Blocked) {
                const bool left_open = s_.world.walk(s_.x0 + x - 1, s_.y0 + k) == Walk::Open;
                const bool right_open = s_.world.walk(s_.x0 + x + 1, s_.y0 + k) == Walk::Open;
                if ((left_open || right_open) &&
                    !(s_.ground_wall_cell[k * w_ + x] && !(left_open && right_open))) {
                    break;
                }
                ++k;
            }
            if (k - ya >= 2) rim_start = std::max(k, yb);
        }
        int open_foot_above = yb;
        if (s_.world.has_walk()) {
            while (open_foot_above >= ya &&
                   s_.world.walk(s_.x0 + x, s_.y0 + open_foot_above) == Walk::Open) {
                --open_foot_above;
            }
        }
        const bool is_unbounded = ha == INT_MIN && hb == INT_MIN;
        const bool crowns_off_south =
            ha != INT_MIN && hb == INT_MIN && on_south_map_edge(s_, x, run_end);
        for (int k = ya; k <= yb; ++k) {
            ArtCell& cell = s_.cells[k * w_ + x];
            if (drop == 0 && ha != INT_MIN && hb != INT_MIN && ha < hb &&
                run_end + 1 < h_ && s_.over_mesa[(run_end + 1) * w_ + x] &&
                !s_.explicit_wall_cell[k * w_ + x] &&
                (open_level_[k * w_ + x] == ha || s_.forest_over[k * w_ + x])) {
                cell.kind = ArtCell::Deco;
                cell.lift = static_cast<std::int8_t>(ha);
                cell.stand = cell.lift;
            } else if (k > yb - face_cells) {
                cell.kind = ArtCell::Face;
                cell.lift = static_cast<std::int8_t>(top);
                cell.base = static_cast<std::int8_t>(foot);
                cell.art_base = static_cast<std::int8_t>(art_base);
                cell.face_bottom = static_cast<std::int16_t>(s_.y0 + yb);
                cell.summit = summit_foot != INT_MIN;
                cell.stand = static_cast<std::int8_t>(
                    (k == yb || k > open_foot_above) ? below_stand : top);
            } else {
                cell.kind = ArtCell::Deco;
                cell.lift = static_cast<std::int8_t>(
                    (hb != INT_MIN && k >= rim_start) ? std::max(top, hb) : top);
                cell.stand = cell.lift;
                cell.flat_ground =
                    (hang_short || (summit_foot != INT_MIN && k <= yb - face_cells)) &&
                    face_cells >= HeightModel::kMinFaceTiles;
                if (is_unbounded && !s_.outside[k * w_ + x]) unbounded_[k * w_ + x] = 1;
                if (crowns_off_south && (s_.over[k * w_ + x] || s_.forest_over[k * w_ + x])) {
                    south_tail_[k * w_ + x] = 1;
                }
            }
        }
        for (int k = yb + 1; k <= run_end; ++k) {
            ArtCell& cell = s_.cells[k * w_ + x];
            cell.kind = ArtCell::Deco;
            cell.lift = static_cast<std::int8_t>(below_stand);
            cell.stand = cell.lift;
            if (crowns_off_south && (s_.over[k * w_ + x] || s_.forest_over[k * w_ + x])) {
                south_tail_[k * w_ + x] = 1;
            }
        }
    }

    void solve_column_runs() {
        const std::vector<int>& seg_walk_lvl = *walk_lvl_ptr_;
        terrace_col_begin_.assign(static_cast<std::size_t>(w_ + 1), 0);
        unbounded_.assign(static_cast<std::size_t>(n_), 0);
        south_tail_.assign(static_cast<std::size_t>(n_), 0);

        for (int x = 0; x < w_; ++x) {
            terrace_col_begin_[static_cast<std::size_t>(x)] = static_cast<int>(terrace_cands_.size());
            int y = 0;
            int forced_ha = INT_MIN;
            int lobe_split_ol = INT_MIN;
            while (y < h_) {
                const int i = y * w_ + x;
                if (!s_.known[i] || !s_.wall[i]) {
                    forced_ha = INT_MIN;
                    lobe_split_ol = INT_MIN;
                    ++y;
                    continue;
                }
                if (lobe_split_ol != INT_MIN && seg_open_rim_[i] && seg_walk_lvl[i] == lobe_split_ol) {
                    s_.cells[i].kind = ArtCell::Deco;
                    s_.cells[i].lift = static_cast<std::int8_t>(lobe_split_ol);
                    s_.cells[i].stand = s_.cells[i].lift;
                    forced_ha = lobe_split_ol;
                    ++y;
                    continue;
                }
                lobe_split_ol = INT_MIN;
                const int ya = y;
                int full_end = y;
                while (full_end + 1 < h_ && s_.known[(full_end + 1) * w_ + x] &&
                       s_.wall[(full_end + 1) * w_ + x]) {
                    ++full_end;
                }
                const int full_below = full_end < h_ - 1 ? s_.region[(full_end + 1) * w_ + x] : -1;
                const int final_hb = full_below >= 0 ? s_.level[(full_end + 1) * w_ + x] : INT_MIN;
                const int init_above = region_above(x, ya);
                const int run_ha = forced_ha != INT_MIN
                                       ? forced_ha
                                       : (init_above >= 0 ? s_.level[(ya - 1) * w_ + x] : INT_MIN);
                int split_hb = INT_MIN, next_ha = INT_MIN;
                y = split_wall_run(x, ya, full_end, run_ha, final_hb, &split_hb, &next_ha, &lobe_split_ol);
                if (y == ya) continue;

                int yb = y - 1;
                const int run_end = yb;
                const int above = region_above(x, ya);
                const int below = run_end < h_ - 1 ? s_.region[(run_end + 1) * w_ + x] : -1;
                int ha = forced_ha != INT_MIN ? forced_ha
                                              : (above >= 0 ? s_.level[(ya - 1) * w_ + x] : INT_MIN);
                if (forced_ha == INT_MIN && ya > 0 && overhang_lvl_[(ya - 1) * w_ + x] >= 0 &&
                    (s_.has_over[ya * w_ + x] ||
                     (s_.explicit_wall_cell[ya * w_ + x] && run_end - ya + 1 >= HeightModel::kMinFaceTiles))) {
                    ha = overhang_lvl_[(ya - 1) * w_ + x];
                } else if (ha == INT_MIN && s_.over[ya * w_ + x]) {
                    if (x > 0 && s_.over_mesa[ya * w_ + (x - 1)] && s_.level[ya * w_ + (x - 1)] != INT_MIN) {
                        ha = s_.level[ya * w_ + (x - 1)];
                    } else if (x + 1 < w_ && s_.over_mesa[ya * w_ + (x + 1)] &&
                               s_.level[ya * w_ + (x + 1)] != INT_MIN) {
                        ha = s_.level[ya * w_ + (x + 1)];
                    }
                }
                const int hb = split_hb != INT_MIN ? split_hb
                                                   : (below >= 0 ? s_.level[(run_end + 1) * w_ + x] : INT_MIN);
                forced_ha = next_ha;
                if (hb == INT_MIN || ha == INT_MIN || hb <= ha) {
                    int k = yb;
                    while (k >= ya && s_.over[k * w_ + x]) --k;
                    if (k < yb && k - ya + 1 >= HeightModel::kMinFaceTiles) {
                        yb = k;
                    } else if (hb == INT_MIN && ya > 0 && s_.over_mesa[(ya - 1) * w_ + x]) {
                        int fk = yb;
                        while (fk >= ya && s_.forest_over[fk * w_ + x]) --fk;
                        if (fk < yb) yb = fk;
                    }
                }
                const int comp = component_[ya * w_ + x];
                const int lo = touch_min_[comp], hi = touch_max_[comp];
                yb = trim_walkable_foot(x, ya, yb, ha, hb, lo);

                const int run = yb - ya + 1;
                int over_cells = 0, behind_over = 0, forest_over_cells = 0;
                for (int k = ya; k <= yb; ++k) {
                    over_cells += s_.over[k * w_ + x];
                    behind_over += !s_.over[k * w_ + x] && s_.has_over[k * w_ + x];
                    forest_over_cells += s_.forest_over[k * w_ + x];
                }
                const bool at_rom_north =
                    has_map_box_ && ya == rom_north_y_ && (ya == 0 || !s_.known[(ya - 1) * w_ + x]);
                const bool at_north_edge =
                    (north_map_edge_ && (ya == min_known_y_ || edge_scrap(x, ya))) || at_rom_north;
                const bool hidden_rock =
                    at_north_edge && ((over_cells > 0 && over_cells + behind_over == run) ||
                                      (ha == INT_MIN && 2 * forest_over_cells > run));
                const bool over_run = run <= 0 || 2 * over_cells > run || hidden_rock;
                const bool canopy = ha == INT_MIN && hb != INT_MIN && over_run;
                const bool behind_mesa_canopy =
                    canopy && run_end + 1 < h_ && s_.over_mesa[(run_end + 1) * w_ + x];
                const bool shore_canopy = hb == INT_MIN && ha != INT_MIN && over_run &&
                                          ya > 0 && s_.ground_blend[(ya - 1) * w_ + x] &&
                                          hi != INT_MIN && hi > ha;
                int edge_canopy_lvl = INT_MIN;
                if ((ha == INT_MIN && hb == INT_MIN && over_run) || shore_canopy || behind_mesa_canopy) {
                    for (int d = 1; d < w_ && edge_canopy_lvl == INT_MIN; ++d) {
                        for (const int dir : {-1, 1}) {
                            const int nx = x + dir * d;
                            if (nx < 0 || nx >= w_) continue;
                            for (int cy = ya; cy <= yb; ++cy) {
                                const int k = cy * w_ + nx;
                                if (!s_.known[k] || s_.wall[k] || s_.outside[k] || s_.ground_blend[k]) {
                                    continue;
                                }
                                if (behind_mesa_canopy && s_.over_mesa[k]) continue;
                                if (s_.level[k] != INT_MIN) {
                                    edge_canopy_lvl = s_.level[k];
                                    break;
                                }
                            }
                            if (edge_canopy_lvl != INT_MIN) break;
                        }
                    }
                }
                int top = shore_canopy ? (edge_canopy_lvl != INT_MIN && edge_canopy_lvl > ha
                                              ? edge_canopy_lvl
                                              : ha)
                        : ha != INT_MIN ? ha
                        : hb == INT_MIN ? (edge_canopy_lvl != INT_MIN ? edge_canopy_lvl
                                                                      : (lo != INT_MAX ? lo : 0))
                        : behind_mesa_canopy ? (edge_canopy_lvl != INT_MIN ? edge_canopy_lvl : hb)
                        : canopy ? hb
                        : (hi != INT_MIN ? hi : hb);

                const SummitResult sum = resolve_north_edge_summit(
                    x, ya, yb, run_end, ha, hb, next_ha, lo, hi, comp, at_north_edge, over_run, top);
                yb = sum.yb;
                top = sum.top;

                RunDrop drop = resolve_run_drop(x, ya, yb, run_end, run, above, ha, hb, split_hb,
                                                lo, top, over_run);
                if (sum.foot != INT_MIN) {
                    drop.foot = sum.foot;
                    drop.face_cap = sum.face_rows;
                    drop.hang_short = false;
                }
                write_column_run(x, ya, yb, run_end, run, ha, hb, top, drop.foot, drop.face_cap,
                                 drop.hang_short, sum.foot, behind_mesa_canopy);
            }
        }
        terrace_col_begin_[static_cast<std::size_t>(w_)] = static_cast<int>(terrace_cands_.size());
    }

    // Propagate terrace drops across adjacent columns and rewrite changed runs.
    void settle_terrace_candidates() {
        if (terrace_cands_.empty()) return;
        auto face_matches = [&](int nx, int k, int top, int lo) -> bool {
            const int begin = terrace_col_begin_[static_cast<std::size_t>(nx)];
            const int end = terrace_col_begin_[static_cast<std::size_t>(nx + 1)];
            for (int ci = begin; ci < end; ++ci) {
                const TerraceCand& o = terrace_cands_[static_cast<std::size_t>(ci)];
                if (k < o.ya || k > o.yb) continue;
                const int run = o.yb - o.ya + 1;
                const int foot = (o.over || o.ground) ? o.lo : o.hb;
                const int cap = o.ground ? (o.yb - o.first_blocked + 1) : run;
                const int fc = std::min({o.top - foot, run, cap});
                return k > o.yb - fc && o.top == top && foot <= lo;
            }
            const ArtCell& pc = s_.cells[k * w_ + nx];
            return pc.kind == ArtCell::Face && pc.lift == top && pc.base <= lo;
        };
        bool changed = true;
        while (changed) {
            changed = false;
            for (TerraceCand& c : terrace_cands_) {
                if (!c.can_prop || c.ground) continue;
                const int need = (c.top - c.hb) + 1;
                auto side_matches = [&](int nx) -> bool {
                    if (nx < 0 || nx >= w_) return false;
                    int cnt = 0;
                    for (int k = c.first_blocked; k <= c.yb; ++k) {
                        if (face_matches(nx, k, c.top, c.lo)) ++cnt;
                    }
                    return cnt >= need;
                };
                if (side_matches(c.x - 1) || side_matches(c.x + 1)) {
                    c.ground = true;
                    changed = true;
                }
            }
        }
        for (const TerraceCand& c : terrace_cands_) {
            const int run = c.yb - c.ya + 1;
            const int blocked_len = c.yb - c.first_blocked + 1;
            const int first_foot = (c.first_over || c.first_ground) ? c.lo : c.hb;
            const int first_cap = c.first_ground ? blocked_len : run;
            const int first_face = std::min({c.top - first_foot, run, first_cap});
            const int foot = (c.over || c.ground) ? c.lo : c.hb;
            const int face = std::min({c.top - foot, run, c.ground ? blocked_len : run});
            if (foot != first_foot || face != first_face) {
                const int drop = c.top - foot;
                const bool top_cropped =
                    north_map_edge_ && c.ya == min_known_y_ && c.ha == INT_MIN &&
                    c.hb == foot && face >= HeightModel::kMinFaceTiles && face < drop && face * 2 >= drop;
                const int art_base = (drop <= face || top_cropped) ? foot : c.top - face;
                for (int k = c.ya; k <= c.yb; ++k) {
                    ArtCell& cell = s_.cells[k * w_ + c.x];
                    if (k > c.yb - face) {
                        cell.kind = ArtCell::Face;
                        cell.lift = static_cast<std::int8_t>(c.top);
                        cell.base = static_cast<std::int8_t>(foot);
                        cell.art_base = static_cast<std::int8_t>(art_base);
                        cell.face_bottom = static_cast<std::int16_t>(s_.y0 + c.yb);
                        cell.stand = static_cast<std::int8_t>(k == c.yb ? c.hb : c.top);
                    } else {
                        cell.kind = ArtCell::Deco;
                        cell.lift = static_cast<std::int8_t>(c.top);
                        cell.base = 0;
                        cell.art_base = 0;
                        cell.face_bottom = 0;
                        cell.stand = cell.lift;
                    }
                }
            }
        }
    }

    // Side-border columns with no vertical ground bounds inherit the nearer
    // settled lift on the same row.
    void resolve_unbounded_columns() {
        if (std::find(unbounded_.begin(), unbounded_.end(), 1) == unbounded_.end()) return;
        std::vector<int> left_x(static_cast<std::size_t>(w_), -1);
        std::vector<int> left_lvl(static_cast<std::size_t>(w_), 0);
        for (int y = 0; y < h_; ++y) {
            int lx = -1, ll = 0;
            for (int x = 0; x < w_; ++x) {
                const int i = y * w_ + x;
                if (!s_.known[i] || s_.outside[i]) {
                    lx = -1;
                } else if (!unbounded_[i]) {
                    lx = x;
                    ll = s_.cells[i].lift;
                }
                left_x[static_cast<std::size_t>(x)] = lx;
                left_lvl[static_cast<std::size_t>(x)] = ll;
            }
            int rx = -1, rl = 0;
            for (int x = w_ - 1; x >= 0; --x) {
                const int i = y * w_ + x;
                if (!s_.known[i] || s_.outside[i]) {
                    rx = -1;
                } else if (!unbounded_[i]) {
                    rx = x;
                    rl = s_.cells[i].lift;
                } else {
                    const int xl = left_x[static_cast<std::size_t>(x)];
                    const int dl = xl >= 0 ? x - xl : INT_MAX;
                    const int dr = rx >= 0 ? rx - x : INT_MAX;
                    if (dl != INT_MAX || dr != INT_MAX) {
                        const int chosen = dl < dr ? left_lvl[static_cast<std::size_t>(x)]
                                         : dr < dl ? rl
                                                   : std::max(left_lvl[static_cast<std::size_t>(x)], rl);
                        s_.cells[i].lift = static_cast<std::int8_t>(chosen);
                        s_.cells[i].stand = s_.cells[i].lift;
                    }
                }
            }
        }
    }

    // Cap south-edge hanging canopies bordering lower ground on the same row so
    // the oblique shift does not carry a plateau canopy over the next map's forest.
    void lower_south_canopy_tails() {
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_;) {
                if (!south_tail_[y * w_ + x]) {
                    ++x;
                    continue;
                }
                int xe = x;
                while (xe + 1 < w_ && south_tail_[y * w_ + xe + 1]) ++xe;
                int bound = INT_MAX;
                for (const int nx : {x - 1, xe + 1}) {
                    if (nx < 0 || nx >= w_) continue;
                    const int i = y * w_ + nx;
                    const ArtCell& c = s_.cells[i];
                    if (!s_.known[i] || s_.outside[i] || c.stood ||
                        (c.kind != ArtCell::Ground && c.kind != ArtCell::Deco)) {
                        continue;
                    }
                    bound = std::min(bound, static_cast<int>(c.lift));
                }
                for (int k = x; k <= xe && bound != INT_MAX; ++k) {
                    ArtCell& c = s_.cells[y * w_ + k];
                    if (c.kind == ArtCell::Deco && c.lift > bound) {
                        c.lift = static_cast<std::int8_t>(bound);
                        c.stand = c.lift;
                        c.flat_ground = false;
                    }
                }
                x = xe + 1;
            }
        }
    }
};

}  // namespace

void build_cell_lifts_and_passes(HeightSolveState& s) {
    absorb_hanging_cliff_specks(s);
    LiftPassState lp(s);
    lp.seed_cell_lifts_and_overhangs();
    lp.label_wall_components();
    lp.compute_walk_segmentation_and_flanks();
    lp.measure_north_edge();
    lp.solve_column_runs();
    lp.settle_terrace_candidates();
    lp.resolve_unbounded_columns();
    lp.lower_south_canopy_tails();
    carve_concave_cliff_bays(s, lp.component_, lp.touch_min_);
    mark_side_cliff_flanks(s);
    build_pass_ramps(s);
}

void level_summit_runs(HeightSolveState& s) {
    const int w = s.w, h = s.h;
    std::vector<int> first_row(static_cast<std::size_t>(w), -1);
    std::vector<int> lift(static_cast<std::size_t>(w), INT_MIN);
    for (int x = 0; x < w; ++x) {
        for (int y = 0; y < h; ++y) {
            const ArtCell& c = s.cells[y * w + x];
            if (c.kind == ArtCell::Face && c.summit) {
                first_row[static_cast<std::size_t>(x)] = y;
                lift[static_cast<std::size_t>(x)] = c.lift;
                break;
            }
        }
    }
    for (int x = 0; x < w;) {
        if (lift[static_cast<std::size_t>(x)] == INT_MIN) {
            ++x;
            continue;
        }
        int end = x, hi = lift[static_cast<std::size_t>(x)];
        while (end + 1 < w && lift[static_cast<std::size_t>(end + 1)] != INT_MIN) {
            hi = std::max(hi, lift[static_cast<std::size_t>(++end)]);
        }
        for (int cx = x; cx <= end; ++cx) {
            const int old = lift[static_cast<std::size_t>(cx)];
            if (old == hi) continue;
            for (int y = first_row[static_cast<std::size_t>(cx)]; y < h; ++y) {
                ArtCell& c = s.cells[y * w + cx];
                if (c.kind != ArtCell::Face || !c.summit || c.lift != old) break;
                if (c.stand == c.lift) c.stand = static_cast<std::int8_t>(hi);
                c.lift = static_cast<std::int8_t>(hi);
            }
        }
        x = end + 1;
    }
}

void sink_ground_canopy_forests(HeightSolveState& s) {
    if (!s.tile_forest || !s.world.has_walk()) return;
    const int w = s.w, h = s.h, n = s.n;
    // A forest canopy the game paints on the ground layer, blocked and bare of
    // any other layer, is the crowns of a forest on a lower plane seen from
    // the walker's ground (the oak belts behind Capsule Corp's
    // dirt rim). Sunk after every other level is placed, so roads, rims and
    // walls beside it still measure against the walker's plane and the
    // remembered levels stay that plane.
    std::vector<int> sink(static_cast<std::size_t>(n), 0);
    for (int i = 0; i < n; ++i) {
        const ArtCell& c = s.cells[i];
        if (c.kind != ArtCell::Ground || c.outside || c.prop >= 0 || s.region[i] < 0) continue;
        const int wx = s.x0 + i % w, wy = s.y0 + i / w;
        if (s.world.walk(wx, wy) != Walk::Blocked) continue;
        const WorldCell* wc = s.world.cell(wx, wy);
        if (!wc || wc->entry[s.ground] == 0) continue;
        const std::uint8_t f = s.tile_forest[wc->entry[s.ground] & 0x3FF];
        if ((f & HeightModel::kForestCanopy) == 0) continue;
        bool bare = true;
        for (int bg = 0; bg < 4 && bare; ++bg) {
            if (bg != s.ground && s.world.world_layer(bg) && !s.world.light_layer(bg) && wc->entry[bg] != 0) {
                bare = false;
            }
        }
        if (bare) sink[i] = f >> HeightModel::kForestSinkShift;
    }
    std::vector<int> comp;
    std::vector<std::uint8_t> done(static_cast<std::size_t>(n), 0);
    int lowest = 0;
    for (int i = 0; i < n; ++i) {
        if (!sink[i] || done[i]) continue;
        comp.clear();
        comp.push_back(i);
        done[i] = 1;
        for (std::size_t head = 0; head < comp.size(); ++head) {
            const int j = comp[head];
            const int x = j % w, y = j / w;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const int k = p[1] * w + p[0];
                if (!sink[k] || done[k]) continue;
                done[k] = 1;
                comp.push_back(k);
            }
        }
        if (static_cast<int>(comp.size()) < HeightModel::kMinSunkenForestCells) continue;
        // Ground-layer forest tiles tucked behind an elevated cliff/mesa that
        // border same-level over-walker forest canopy belong to that same
        // forest plane (not a lower forest seen past a cliff rim).
        int same_level_forest_over = 0;
        int higher_border = 0;
        for (const int j : comp) {
            const int cl = s.cells[j].lift;
            const int x = j % w, y = j / w;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const int k = p[1] * w + p[0];
                if (sink[k]) continue;
                if (s.forest_over[k] && s.cells[k].lift == cl) ++same_level_forest_over;
                if (s.known[k] && !s.outside[k] && s.cells[k].lift >= cl + HeightModel::kMinFaceTiles) {
                    ++higher_border;
                }
            }
        }
        if (same_level_forest_over >= 4 && higher_border >= 2) continue;
        for (const int j : comp) {
            ArtCell& c = s.cells[j];
            c.lift = static_cast<std::int8_t>(c.lift - sink[j]);
            c.stand = c.lift;
            c.sunken = true;
            lowest = std::min(lowest, static_cast<int>(c.lift));
        }
    }
    if (lowest >= 0) return;
    // A small pocket the sunken floor encloses (map-corner tiles, a stamp
    // seam; only sunken floor or the void off the map around it) is part of
    // that floor: left on the walker's plane it stands up as a pillar
    // (a 3x2 corner at the map's top edge).
    std::fill(done.begin(), done.end(), 0);
    for (int i = 0; i < n; ++i) {
        const ArtCell& ci = s.cells[i];
        if (done[i] || ci.outside || ci.kind == ArtCell::Unknown || ci.sunken) continue;
        comp.clear();
        comp.push_back(i);
        done[i] = 1;
        bool enclosed = true;
        int floor = INT_MAX;
        for (std::size_t head = 0; head < comp.size(); ++head) {
            const int j = comp[head];
            const int x = j % w, y = j / w;
            if (s.cells[j].prop >= 0) enclosed = false;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) {
                    enclosed = false;
                    continue;
                }
                const int k = p[1] * w + p[0];
                const ArtCell& nc = s.cells[k];
                if (nc.outside || nc.kind == ArtCell::Unknown) continue;
                if (nc.sunken) {
                    floor = std::min(floor, static_cast<int>(nc.lift));
                    continue;
                }
                if (done[k]) continue;
                done[k] = 1;
                comp.push_back(k);
            }
        }
        if (!enclosed || floor == INT_MAX ||
            static_cast<int>(comp.size()) >= HeightModel::kMinSunkenForestCells) {
            continue;
        }
        for (const int j : comp) {
            ArtCell& c = s.cells[j];
            c.lift = static_cast<std::int8_t>(floor);
            c.stand = c.lift;
            c.sunken = true;
        }
    }
    // Lifts stay relative to the window's lowest level (HeightModel::base()):
    // lower the base and raise every relative height by the same amount.
    const int up = -lowest;
    s.base -= up;
    auto raise = [up](std::int8_t& v) {
        v = static_cast<std::int8_t>(std::clamp(v + up, 0, HeightModel::kMaxLift));
    };
    for (ArtCell& c : s.cells) {
        raise(c.lift);
        raise(c.base);
        raise(c.art_base);
        raise(c.stand);
        raise(c.eave_lift);
        if (c.overhang >= 0) raise(c.overhang);
    }
}

void stand_side_on_rock_bands(HeightSolveState& s) {
    const int w = s.w, h = s.h, n = s.n;
    // Cliff-kit rock (role=wall art under the walker) left lying flat beside
    // lower ground: no south-facing run measured it as a drop, because its
    // edge runs north-south and is seen side-on (a rock wedge
    // eight columns wide and twenty-five rows long dropping west to the
    // walker's meadow). Its columns are the rock's flank seen from above, so
    // it rises from either side to a crest instead of lying flat.
    std::vector<std::uint8_t> flat(static_cast<std::size_t>(n), 0);
    for (int i = 0; i < n; ++i) {
        const ArtCell& c = s.cells[i];
        flat[i] = s.known[i] && !s.outside[i] && s.explicit_wall_cell[i] && !s.over[i] &&
                  c.kind == ArtCell::Deco && !c.stood && c.tree < 0 && c.prop < 0 &&
                  c.overhang < 0 && !c.flat_ground && !c.side_flank && !c.sunken;
    }
    // Ground or lying art beside a row's run; a face's level there is its
    // own story (a south-facing band ends at a face, not at lower ground).
    auto beside = [&](int x, int y) {
        if (x < 0 || x >= w) return INT_MIN;
        const int k = y * w + x;
        const ArtCell& c = s.cells[k];
        if (!s.known[k] || s.outside[k] || (c.kind != ArtCell::Ground && c.kind != ArtCell::Deco)) {
            return INT_MIN;
        }
        return static_cast<int>(c.lift);
    };
    struct RowRun {
        int y, xa, xb, top;
        bool side_lower;
    };
    std::vector<int> comp(static_cast<std::size_t>(n), -1);
    std::vector<int> stack;
    int comps = 0;
    for (int seed = 0; seed < n; ++seed) {
        if (!flat[seed] || comp[seed] >= 0) continue;
        std::vector<int> members;
        comp[seed] = comps;
        stack.assign(1, seed);
        while (!stack.empty()) {
            const int k = stack.back();
            stack.pop_back();
            members.push_back(k);
            const int x = k % w, y = k / w;
            const int next[4] = {x > 0 ? k - 1 : -1, x + 1 < w ? k + 1 : -1, y > 0 ? k - w : -1,
                                 y + 1 < h ? k + w : -1};
            for (const int m : next) {
                if (m >= 0 && flat[m] && comp[m] < 0) {
                    comp[m] = comps;
                    stack.push_back(m);
                }
            }
        }
        ++comps;
        int ymin = h, ymax = -1;
        for (const int k : members) {
            ymin = std::min(ymin, k / w);
            ymax = std::max(ymax, k / w);
        }
        if (ymax - ymin + 1 < 2 * HeightModel::kMinFaceTiles) continue;
        std::vector<RowRun> runs;
        int rows_lower = 0, rows_wide = 0;
        for (int y = ymin; y <= ymax; ++y) {
            int x = 0;
            while (x < w) {
                if (comp[y * w + x] != comps - 1) {
                    ++x;
                    continue;
                }
                const int xa = x;
                while (x < w && comp[y * w + x] == comps - 1) ++x;
                const int xb = x - 1;
                if (xb - xa + 1 < HeightModel::kMinFaceTiles) continue;
                int top = INT_MIN;
                for (int k = xa; k <= xb; ++k) top = std::max(top, static_cast<int>(s.cells[y * w + k].lift));
                const int left = beside(xa - 1, y), right = beside(xb + 1, y);
                const bool lower = (left != INT_MIN && left < top) || (right != INT_MIN && right < top);
                runs.push_back({y, xa, xb, top, lower});
                ++rows_wide;
                if (lower) ++rows_lower;
            }
        }
        // Side-on along most of its length; a band that lies flat between
        // ground at its own level is the picture's rock floor.
        if (rows_wide < 2 * HeightModel::kMinFaceTiles || rows_lower * 2 <= rows_wide) continue;
        // One flat top for the whole band, level with its highest cell: the
        // band is the edge of the higher ground seen from above, its art lies
        // flat there undistorted and one face drops to the lower side. A
        // per-column crest stepped the art into streaks and a top raised
        // above the band stretched it down tall faces the 2D frame never
        // shows.
        int band_top = INT_MIN;
        for (const RowRun& r : runs) band_top = std::max(band_top, r.top);
        const int level = band_top;
        for (const RowRun& r : runs) {
            for (int x = r.xa; x <= r.xb; ++x) {
                ArtCell& c = s.cells[r.y * w + x];
                c.lift = static_cast<std::int8_t>(level);
                c.stand = c.lift;
            }
        }
    }
}

void close_deco_slits(HeightSolveState& s) {
    const int w = s.w, h = s.h;
    // A strip of flat art one or two columns wide lying below equal art on
    // both sides cannot be a drop the picture shows: an oblique view draws no
    // east or west face, so its walls are side-on runs that split from their
    // neighbours (a forest floor cut by a three-deep slit).
    // Walkable ground keeps its level; only lying art is closed.
    constexpr int kMaxSlitColumns = 2;
    auto deco = [&](int k) {
        const ArtCell& c = s.cells[k];
        return s.known[k] && !s.outside[k] && c.kind == ArtCell::Deco && !c.stood && c.prop < 0 &&
               c.overhang < 0 && !c.sunken;
    };
    std::vector<int> fill(static_cast<std::size_t>(s.n), INT_MIN);
    for (int y = 0; y < h; ++y) {
        for (int xa = 1; xa + 1 < w; ++xa) {
            const int left = y * w + xa - 1;
            if (!deco(left) || !deco(y * w + xa) || s.cells[y * w + xa].lift >= s.cells[left].lift) continue;
            const int level = s.cells[left].lift;
            int xb = xa;
            while (xb + 1 < w && xb - xa + 1 <= kMaxSlitColumns && deco(y * w + xb + 1) &&
                   s.cells[y * w + xb + 1].lift < level) {
                ++xb;
            }
            const int right = y * w + xb + 1;
            if (xb - xa + 1 > kMaxSlitColumns || xb + 1 >= w || !deco(right) ||
                s.cells[right].lift != level) {
                continue;
            }
            for (int x = xa; x <= xb; ++x) fill[y * w + x] = level;
        }
    }
    // Only slits that run at least a face's height of rows: a short notch is
    // the picture's own (a boulder's gap, a step).
    for (int x = 0; x < w; ++x) {
        int y = 0;
        while (y < h) {
            if (fill[y * w + x] == INT_MIN) {
                ++y;
                continue;
            }
            const int ya = y;
            while (y < h && fill[y * w + x] != INT_MIN) ++y;
            if (y - ya < HeightModel::kMinFaceTiles) continue;
            for (int k = ya; k < y; ++k) {
                ArtCell& c = s.cells[k * w + x];
                c.lift = static_cast<std::int8_t>(fill[k * w + x]);
                c.stand = c.lift;
            }
        }
    }
    complete_rock_flanks(s);
}

}  // namespace log2v::detail
