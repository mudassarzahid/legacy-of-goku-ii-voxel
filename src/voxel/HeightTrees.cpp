// Tree detection stages of HeightModel::stand_blocked_art() (steps b2, b3, h):
// cliff-edge trees, forest-edge oaks, standalone canopy trees, and twin merges.
#include "voxel/HeightObjectsInternal.h"

#include <algorithm>
#include <climits>
#include <cstdlib>
#include <cmath>
#include <cstdio>
#include <iterator>
#include <map>
#include <utility>
#include <vector>

namespace log2v::detail {

void detect_cliff_trees(ObjectsState& s) {
    const int w = s.w, h = s.h, n = s.n;
    auto crown_cell = [&](int k) {
        if (!s.free_cell(k) || !s.open[k] || !s.over_walker[k]) return false;
        const int x = k % w, y = k / w;
        const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
        for (const auto& p : next) {
            if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
            const int q = p[1] * w + p[0];
            if (s.blocked[q] && s.over_walker[q]) return false;
        }
        return true;
    };
    auto blocked_at = [&](int x, int y) {
        return x >= 0 && y >= 0 && x < w && y < h && s.known[y * w + x] && s.blocked[y * w + x];
    };
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(n), 0);
    std::vector<int> stack, crown, trunk;
    for (int start = 0; start < n; ++start) {
        if (seen[start] || !crown_cell(start)) continue;
        crown.clear();
        seen[start] = 1;
        stack.push_back(start);
        bool unseen = false;
        int c_min = w, c_max = -1;
        while (!stack.empty()) {
            const int j = stack.back();
            stack.pop_back();
            crown.push_back(j);
            const int x = j % w, y = j / w;
            c_min = std::min(c_min, x);
            c_max = std::max(c_max, x);
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) { unseen = true; continue; }
                const int k = p[1] * w + p[0];
                if (!s.known[k] && !s.outside[k] && !s.world.cell(s.x0 + p[0], s.y0 + p[1])) unseen = true;
                if (seen[k] || !crown_cell(k)) continue;
                seen[k] = 1;
                stack.push_back(k);
            }
        }
        if (unseen || static_cast<int>(crown.size()) > HeightModel::kMaxCrownCells) continue;
        {
            std::map<int, std::pair<int, int>> rows;
            for (const int j : crown) {
                auto [it, fresh] = rows.try_emplace(j / w, j % w, j % w);
                if (!fresh) {
                    it->second.first = std::min(it->second.first, j % w);
                    it->second.second = std::max(it->second.second, j % w);
                }
            }
            int widest = -1, widest_span = -1;
            for (const auto& [y, span] : rows) {
                if (span.second - span.first >= widest_span) {
                    widest_span = span.second - span.first;
                    widest = y;
                }
            }
            std::map<int, std::pair<int, int>> kept;
            kept[widest] = rows[widest];
            int lo = rows[widest].first, hi = rows[widest].second;
            for (auto it = std::make_reverse_iterator(rows.find(widest)); it != rows.rend(); ++it) {
                int klo = INT_MAX, khi = INT_MIN;
                for (const int j : crown) {
                    if (j / w != it->first || j % w < lo || j % w > hi) continue;
                    klo = std::min(klo, j % w);
                    khi = std::max(khi, j % w);
                }
                lo = klo;
                hi = khi;
                if (lo > hi) break;
                kept[it->first] = {lo, hi};
            }
            std::erase_if(crown, [&](int j) {
                const int y = j / w;
                if (y > widest) return false;
                const auto k = kept.find(y);
                return k == kept.end() || j % w < k->second.first || j % w > k->second.second;
            });
            c_min = w;
            c_max = -1;
            for (const int j : crown) {
                c_min = std::min(c_min, j % w);
                c_max = std::max(c_max, j % w);
            }
        }
        int t_min = w, t_max = -1, t_top = -1;
        for (const int j : crown) {
            const int x = j % w, y = j / w;
            if (!blocked_at(x, y + 1) || !s.free_cell(j + w) || s.over_walker[j + w]) continue;
            t_min = std::min(t_min, x);
            t_max = std::max(t_max, x);
            t_top = std::max(t_top, y + 1);
        }
        if (t_max < 0) continue;
        bool narrow = true;
        for (int x = t_min; x <= t_max; ++x) narrow = narrow && blocked_at(x, t_top);
        const int reach = std::max(HeightModel::kCanopyReach, (t_max - t_min + 1) / 2);
        if (!narrow || (c_min >= t_min - reach && c_max <= t_max + reach)) continue;
        int foot_row = -1;
        for (int y = t_top; y < h && y - t_top <= HeightModel::kMaxLift; ++y) {
            bool all = true;
            for (int x = t_min; x <= t_max; ++x) {
                all = all && blocked_at(x, y) && !s.over_walker[y * w + x];
            }
            if (!all) break;
            if (blocked_at(t_min - 1, y) || blocked_at(t_max + 1, y)) {
                foot_row = y > t_top ? y : -1;
                break;
            }
            for (int x = t_min; x <= t_max; ++x) all = all && s.free_cell(y * w + x);
            if (!all) break;
        }
        if (foot_row < 0) continue;
        trunk.clear();
        for (int y = t_top; y < foot_row; ++y) {
            for (int x = t_min; x <= t_max; ++x) trunk.push_back(y * w + x);
        }
        const std::size_t trunk_cells = trunk.size();
        for (std::size_t q = 0; q < trunk.size(); ++q) {
            const int x = trunk[q] % w, y = trunk[q] / w;
            for (const int nx : {x - 1, x + 1}) {
                if (nx < c_min || nx > c_max) continue;
                const int k = y * w + nx;
                if (!s.open[k] || !s.overlay[k] || !s.free_cell(k) ||
                    std::find(trunk.begin(), trunk.end(), k) != trunk.end()) {
                    continue;
                }
                trunk.push_back(k);
            }
        }
        std::vector<int> stems(trunk.begin(), trunk.begin() + static_cast<std::ptrdiff_t>(trunk_cells));
        std::vector<int> branches(trunk.begin() + static_cast<std::ptrdiff_t>(trunk_cells), trunk.end());
        const int claimed = s.add_tree(stems, branches, crown, foot_row, (t_min + t_max) / 2);
        if (!claimed) continue;
        const TreeProp& tree = s.trees.back();
        if (s.debug) {
            std::fprintf(stderr,
                         "  tree x=%d..%d rows %d..%d: crown over walker, trunk on blocked art at row %d, "
                         "level %d: %d cells\n",
                         tree.x_min, tree.x_max, tree.y_min, tree.foot - 1, tree.foot, tree.floor, claimed);
        }
    }
}

void detect_forest_edge_oaks(ObjectsState& s) {
    const int w = s.w, h = s.h;
    auto at = [&](int x, int y) { return x >= 0 && y >= 0 && x < w && y < h && s.known[y * w + x]; };
    auto stump_top = [&](int x, int y) {
        if (!at(x, y) || !at(x, y - 1)) return false;
        const int i = y * w + x, k = i - w;
        return s.blocked[i] && !s.over_walker[i] && s.free_cell(i) &&
               s.blocked[k] && s.over_walker[k] && s.free_cell(k);
    };
    struct Oak { int t_min, t_max, t_top, foot, c_min, c_max; };
    std::vector<Oak> oaks;
    for (int y = 1; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (!stump_top(x, y) || stump_top(x - 1, y)) continue;
            Oak oak{x, x, y, -1, 0, 0};
            while (stump_top(oak.t_max + 1, y)) ++oak.t_max;
            if (oak.t_max - oak.t_min + 1 > HeightModel::kMaxStumpTiles) continue;
            bool ok = true;
            for (int r = y; r < h && r - y <= HeightModel::kMaxStumpRows && ok; ++r) {
                bool any = false;
                for (int c = oak.t_min; c <= oak.t_max && ok; ++c) {
                    if (!at(c, r) || s.over_walker[r * w + c]) ok = false;
                    else if (s.blocked[r * w + c]) any = any || s.free_cell(r * w + c);
                    else if (!s.open[r * w + c]) ok = false;
                }
                if (!ok) break;
                if (!any) {
                    oak.foot = r;
                    break;
                }
                for (const int c : {oak.t_min - 1, oak.t_max + 1}) {
                    if (!at(c, r) || !s.open[r * w + c]) ok = false;
                }
            }
            if (!ok || oak.foot <= y) continue;
            auto overhang = [&](int c) {
                return at(c, y - 1) && s.open[(y - 1) * w + c] && s.over_walker[(y - 1) * w + c] &&
                       s.free_cell((y - 1) * w + c);
            };
            int left = 0, right = 0;
            while (overhang(oak.t_min - 1 - left)) ++left;
            while (overhang(oak.t_max + 1 + right)) ++right;
            if (std::min(left, right) < HeightModel::kCanopyReach) continue;
            oak.c_min = oak.t_min - left;
            oak.c_max = oak.t_max + right;
            oaks.push_back(oak);
        }
    }
    constexpr float kCrownPad = 2.0f;
    std::stable_sort(oaks.begin(), oaks.end(), [](const Oak& a, const Oak& b) { return a.foot > b.foot; });
    for (const Oak& oak : oaks) {
        const float d = static_cast<float>(oak.c_max - oak.c_min + 1);
        const float cx = static_cast<float>(oak.c_min + oak.c_max + 1) * 0.5f;
        const float cy = static_cast<float>(oak.t_top) - d * 0.5f;
        const float radius = d * 0.5f + 0.25f;
        std::vector<int> stems, crown;
        for (int y = oak.t_top; y < oak.foot; ++y) {
            for (int x = oak.t_min; x <= oak.t_max; ++x) {
                if (s.blocked[y * w + x] && s.free_cell(y * w + x)) stems.push_back(y * w + x);
            }
        }
        const std::size_t stump_cells = stems.size();
        for (int x = oak.t_min; x <= oak.t_max; ++x) {
            for (int y = oak.t_top - 1; y >= 0 && oak.t_top - y <= HeightModel::kMaxStumpRows; --y) {
                const int i = y * w + x;
                const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
                if (!at(x, y) || !s.blocked[i] || !s.free_cell(i) || !c || !c->entry[s.ground]) break;
                if (s.floor_art[1 + ((s.ground << 10) | (c->entry[s.ground] & 0x3FF))]) break;
                stems.push_back(i);
            }
        }
        auto stump_cell = [&](int i) {
            return std::find(stems.begin() + static_cast<std::ptrdiff_t>(stump_cells), stems.end(), i) !=
                   stems.end();
        };
        const int r = static_cast<int>(std::ceil(radius));
        for (int y = oak.t_top - 2 * r; y < oak.t_top; ++y) {
            for (int x = oak.c_min - 1; x <= oak.c_max + 1; ++x) {
                if (!at(x, y) || !s.over_walker[y * w + x] || !s.free_cell(y * w + x)) continue;
                if (stump_cell(y * w + x)) continue;
                const float dx = static_cast<float>(x) + 0.5f - cx;
                const float dy = static_cast<float>(y) + 0.5f - cy;
                if (dx * dx + dy * dy <= radius * radius) crown.push_back(y * w + x);
            }
        }
        int crown_blocked = 0;
        for (const int j : crown) crown_blocked += s.blocked[j];
        if (static_cast<int>(crown.size()) > HeightModel::kMaxCrownCells ||
            2 * crown_blocked <= static_cast<int>(crown.size())) {
            continue;
        }
        const int claimed = s.add_tree(stems, {}, crown, oak.foot, (oak.t_min + oak.t_max) / 2);
        if (claimed) {
            TreeProp& tree = s.trees.back();
            tree.crown_x = (static_cast<float>(s.x0) + cx) * 8.0f;
            tree.crown_y = (static_cast<float>(s.y0) + cy) * 8.0f;
            tree.crown_radius = d * 4.0f + kCrownPad;
            tree.crown_end = s.y0 + oak.t_top;
        }
        if (s.debug && claimed) {
            const TreeProp& tree = s.trees.back();
            std::fprintf(stderr,
                         "  tree x=%d..%d rows %d..%d: forest-edge oak, stump x=%d..%d, level %d: %d cells\n",
                         tree.x_min, tree.x_max, tree.y_min, tree.foot - 1, s.x0 + oak.t_min,
                         s.x0 + oak.t_max, tree.floor, claimed);
        }
    }
}

void emit_canopy_trees(ObjectsState& s, const std::map<int, ObjInfo>& objects,
                       const std::vector<std::vector<ObjRun>>& runs) {
    const int w = s.w;
    // Crowns that touch flood into each other: a cell both reach belongs to
    // the trunk nearest it across, not to whichever object floods first
    // (two garden bushes, one left a squat stub).
    std::map<int, int> crown_owner;
    for (const auto& [id, o] : objects) {
        if (!o.canopy || static_cast<int>(o.spread.size()) > HeightModel::kMaxCrownCells) continue;
        for (const int j : o.spread) {
            const auto [it, fresh] = crown_owner.try_emplace(j, id);
            if (fresh) continue;
            const ObjInfo& prev = objects.at(it->second);
            const int x2 = 2 * (j % w);
            if (std::abs(x2 - o.x_min - o.x_max) < std::abs(x2 - prev.x_min - prev.x_max)) it->second = id;
        }
    }
    for (const auto& [id, o] : objects) {
        if (!o.canopy) continue;
        if (static_cast<int>(o.spread.size()) > HeightModel::kMaxCrownCells) {
            if (s.debug) {
                std::fprintf(stderr, "  canopy x=%d..%d: crown over %d cells left flat\n",
                             s.x0 + o.x_min, s.x0 + o.x_max, static_cast<int>(o.spread.size()));
            }
            continue;
        }
        TreeProp tree;
        int foot_row = -1;
        for (int x = o.x_min; x <= o.x_max; ++x) {
            for (const ObjRun& run : runs[x]) {
                if (run.comp != id || run.b + 1 <= foot_row) continue;
                foot_row = run.b + 1;
                tree.floor = run.floor;
            }
        }
        if (foot_row < 0) continue;
        const int index = static_cast<int>(s.trees.size());
        int x_min = INT_MAX, x_max = INT_MIN, y_min = INT_MAX, claimed = 0;
        auto claim = [&](int j, TreePart part) {
            ArtCell& cell = s.cells[j];
            if (cell.tree >= 0 || cell.stood) return;
            const std::uint8_t layers = s.tree_art(j, part);
            if (!layers) return;
            cell.tree = static_cast<std::int16_t>(index);
            cell.tree_layers = layers;
            cell.tree_stem = part == TreePart::Stem;
            x_min = std::min(x_min, j % w);
            x_max = std::max(x_max, j % w);
            y_min = std::min(y_min, j / w);
            ++claimed;
        };
        int sx_min = INT_MAX, sx_max = INT_MIN, max_sy = -1;
        for (int x = o.x_min; x <= o.x_max; ++x) {
            for (const ObjRun& run : runs[x]) {
                if (run.comp != id) continue;
                for (int y = run.a; y <= run.b; ++y) {
                    claim(y * w + x, TreePart::Stem);
                    if (y > max_sy) {
                        max_sy = y;
                        sx_min = sx_max = x;
                    } else if (y == max_sy) {
                        sx_min = std::min(sx_min, x);
                        sx_max = std::max(sx_max, x);
                    }
                }
            }
        }
        for (const int j : o.bare_stem) claim(j, TreePart::Stem);
        for (const int j : o.spread) {
            if (j / w < foot_row && crown_owner[j] == id) claim(j, TreePart::Crown);
        }
        if (!claimed) continue;
        tree.foot = s.y0 + foot_row;
        tree.x_min = s.x0 + x_min;
        tree.x_max = s.x0 + x_max;
        tree.y_min = s.y0 + y_min;
        tree.cells = claimed;
        tree.trunk_x = sx_min <= sx_max
            ? (static_cast<float>(s.x0) + static_cast<float>(sx_min + sx_max + 1) * 0.5f) * 8.0f
            : static_cast<float>(tree.x_min + tree.x_max + 1) * 4.0f;
        tree.plain_ground = s.plain_ground(foot_row, x_min, x_max);
        s.trees.push_back(tree);
        if (s.debug) {
            std::fprintf(stderr, "  tree x=%d..%d rows %d..%d stands on row %d, level %d: %d cells\n",
                         tree.x_min, tree.x_max, tree.y_min, tree.foot - 1, tree.foot, tree.floor, claimed);
        }
    }

    // Merge overlapping crowns sharing the same foot and floor (e.g. twin oaks).
    for (bool merged = true; merged;) {
        merged = false;
        for (std::size_t a = 0; a < s.trees.size() && !merged; ++a) {
            for (std::size_t b = a + 1; b < s.trees.size() && !merged; ++b) {
                TreeProp& ta = s.trees[a];
                const TreeProp& tb = s.trees[b];
                if (ta.foot != tb.foot || ta.floor != tb.floor || ta.x_max < tb.x_min || tb.x_max < ta.x_min) {
                    continue;
                }
                ta.x_min = std::min(ta.x_min, tb.x_min);
                ta.x_max = std::max(ta.x_max, tb.x_max);
                ta.y_min = std::min(ta.y_min, tb.y_min);
                ta.cells += tb.cells;
                for (ArtCell& cell : s.cells) {
                    if (cell.tree == static_cast<int>(b)) cell.tree = static_cast<std::int16_t>(a);
                    else if (cell.tree > static_cast<int>(b)) --cell.tree;
                }
                s.trees.erase(s.trees.begin() + static_cast<std::ptrdiff_t>(b));
                merged = true;
                if (s.debug) {
                    std::fprintf(stderr, "  tree x=%d..%d takes in the canopy beside it\n", ta.x_min, ta.x_max);
                }
            }
        }
    }
}

}  // namespace log2v::detail
