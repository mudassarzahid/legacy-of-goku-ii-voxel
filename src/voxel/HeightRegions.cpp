// HeightModel Steps 0, 1, and 1b: cell classification, Void/outside flood,
// elevated over-walker mesa tops, pass gaps, 4-connected ground regions, and
// over-walker mesas.
#include "voxel/HeightSolve.h"
#include "voxel/TileColour.h"

#include <algorithm>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <utility>
#include <vector>

#include "core/Env.h"

namespace log2v::detail {

namespace {

// A few rooms have black round their corners only and nothing at all beyond: there the blank is
// their dark too. Not where next to nothing of the outline is black, as round a floating arena.
void join_blank_to_void(const HeightSolveState& s, const std::vector<std::uint8_t>& blank, std::vector<std::uint8_t>* dark) {
    constexpr int kShare = 4;  // one cell in so many of the blank ones along the art
    std::vector<int> open;
    int black_edge = 0, blank_edge = 0;
    // The pack marks other tiles as void as well, the coral under a platform.
    const auto is_black = [&](const WorldCell& c) {
        for (int bg = 0; bg < 4; ++bg) {
            if (c.entry[bg] == 0 || !s.world.world_layer(bg) || s.world.light_layer(bg)) continue;
            const std::uint32_t rgb = s.tile_rgb ? s.tile_rgb[c.entry[bg] & 0x3FFu] : 0;
            if (((rgb >> 16) & 0xFFu) > 24 || ((rgb >> 8) & 0xFFu) > 24 || (rgb & 0xFFu) > 24) return false;
        }
        return true;
    };
    for (int i = 0; i < s.n; ++i) {
        const int x = i % s.w, y = i / s.w, wx = s.x0 + x, wy = s.y0 + y;
        const bool black = (*dark)[static_cast<std::size_t>(i)] != 0;
        if (!black && (!blank[static_cast<std::size_t>(i)] || !s.world.cell(wx, wy) || s.world.walk(wx, wy) == Walk::Open)) continue;
        if (!black) open.push_back(i);
        const auto art = [&](int cx, int cy) {
            const auto j = static_cast<std::size_t>(cy * s.w + cx);
            return cx >= 0 && cy >= 0 && cx < s.w && cy < s.h && !blank[j] && !(*dark)[j];
        };
        if (!art(x - 1, y) && !art(x + 1, y) && !art(x, y - 1) && !art(x, y + 1)) continue;
        if (!black) ++blank_edge;
        else if (is_black(*s.world.cell(wx, wy))) ++black_edge;
    }
    if (black_edge * kShare < blank_edge) return;
    for (const int i : open) (*dark)[static_cast<std::size_t>(i)] = 1;
}

}  // namespace

void mark_outside_void(HeightSolveState& s) {
    const int w = s.w, h = s.h, n = s.n;
    std::vector<std::uint8_t> raw_void(static_cast<std::size_t>(n), 0);
    std::vector<std::uint8_t> blank_cell(static_cast<std::size_t>(n), 1);
    bool any_void = false;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const int i = y * w + x;
            const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
            if (!c) continue;
            if (s.cells[i].prop >= 0) {
                blank_cell[i] = 0;
                continue;
            }
            bool any_art = false, top_void = false, on_top = true;
            for (int bg = 0; bg < 4; ++bg) {
                const std::uint16_t e = c->entry[bg];
                if (!s.world.world_layer(bg) || s.world.light_layer(bg) || e == 0) continue;
                any_art = true;
                const auto role = s.tile_roles ? static_cast<TileRole>(s.tile_roles[e & 0x3FFu])
                                               : TileRole::Auto;
                if (on_top && role == TileRole::Void) top_void = true;
                on_top = false;
            }
            if (any_art) blank_cell[i] = 0;
            if (top_void) {
                raw_void[i] = 1;
                any_void = true;
            }
        }
    }
    if (!any_void) return;
    if (s.world.void_framed()) join_blank_to_void(s, blank_cell, &raw_void);

    std::vector<std::uint8_t> seen_void(static_cast<std::size_t>(n), 0);
    std::vector<int> vq;
    for (int i = 0; i < n; ++i) {
        if (!raw_void[i] || seen_void[i]) continue;
        vq.clear();
        seen_void[i] = 1;
        vq.push_back(i);
        bool touches_edge = false;
        for (std::size_t head = 0; head < vq.size(); ++head) {
            const int j = vq[head];
            const int x = j % w, y = j / w;
            if (x == 0 || y == 0 || x == w - 1 || y == h - 1) touches_edge = true;
            const int nb[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : nb) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const int k = p[1] * w + p[0];
                if (blank_cell[k]) {
                    touches_edge = true;
                    continue;
                }
                if (!raw_void[k] || seen_void[k]) continue;
                seen_void[k] = 1;
                vq.push_back(k);
            }
        }
        // A void region is outside when it reaches the edge or is too big for
        // a hole in the art (24+ cells).
        if (touches_edge || vq.size() >= 24) {
            for (const int j : vq) s.outside[j] = 1;
        }
    }
}

namespace {

void detect_over_mesa_cells(HeightSolveState& s) {
    const int w = s.w, h = s.h;
    if (!s.world.has_walk()) return;
    int open_ground_count[1024]{};
    int plain_ground_count[1024]{};
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const int i = y * w + x;
            if (!s.known[i]) continue;
            const bool is_open = s.world.walk(s.x0 + x, s.y0 + y) == Walk::Open;
            const bool is_plain_bg3 = !s.wall[i] && !s.has_over[i] && !s.outside[i];
            if (!is_open && !is_plain_bg3) continue;
            const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
            if (!c || c->entry[s.ground] == 0) continue;
            const int t = c->entry[s.ground] & 0x3FF;
            const auto role = s.tile_roles ? static_cast<TileRole>(s.tile_roles[t]) : TileRole::Auto;
            if (role == TileRole::Wall || role == TileRole::Void) continue;
            if (is_open) ++open_ground_count[t];
            if (is_plain_bg3) ++plain_ground_count[t];
        }
    }
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const int i = y * w + x;
            if (!s.known[i] || !s.wall[i] || !s.has_over[i]) continue;
            if (s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked) continue;
            bool touches_lower = false;
            const int nb[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
            for (const auto& d : nb) {
                const int nx = x + d[0], ny = y + d[1];
                if (s.world.walk(s.x0 + nx, s.y0 + ny) == Walk::Open) {
                    touches_lower = true;
                    break;
                }
                if (nx >= 0 && ny >= 0 && nx < w && ny < h) {
                    const int nk = ny * w + nx;
                    if (s.known[nk] && !s.has_over[nk] && !s.wall[nk]) {
                        if (s.world.walk(s.x0 + nx - 1, s.y0 + ny) == Walk::Open ||
                            s.world.walk(s.x0 + nx + 1, s.y0 + ny) == Walk::Open ||
                            s.world.walk(s.x0 + nx, s.y0 + ny - 1) == Walk::Open ||
                            s.world.walk(s.x0 + nx, s.y0 + ny + 1) == Walk::Open) {
                            touches_lower = true;
                            break;
                        }
                    }
                }
            }
            if (touches_lower) continue;
            const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
            if (!c || c->entry[s.ground] == 0) continue;
            const int ground_tile = c->entry[s.ground] & 0x3FF;
            bool has_ground_decal = false;
            for (int bg = 0; bg < 4; ++bg) {
                const std::uint16_t e = c->entry[bg];
                if (bg == s.ground || !s.world.world_layer(bg) || s.world.light_layer(bg) || e == 0) continue;
                const auto role = s.tile_roles ? static_cast<TileRole>(s.tile_roles[e & 0x3FFu])
                                               : TileRole::Auto;
                if (!s.world.over_layer(bg) && role == TileRole::Ground) has_ground_decal = true;
            }
            bool all_plain_ground = true, any_over = false;
            for (int bg = 0; bg < 4; ++bg) {
                const std::uint16_t e = c->entry[bg];
                if (bg == s.ground || !s.world.world_layer(bg) || s.world.light_layer(bg) || e == 0) continue;
                const auto role = s.tile_roles ? static_cast<TileRole>(s.tile_roles[e & 0x3FFu])
                                               : TileRole::Auto;
                const bool is_over = s.world.over_layer(bg);
                if (!is_over && role == TileRole::Ground) continue;
                const int t = e & 0x3FF;
                const bool plain = open_ground_count[t] >= 4 || plain_ground_count[t] >= 16 ||
                                   (!s.ground_wall_cell[i] && t == ground_tile) ||
                                   (is_over && has_ground_decal);
                if (role == TileRole::Wall || !plain) {
                    all_plain_ground = false;
                    break;
                }
                if (is_over) any_over = true;
            }
            if (any_over && all_plain_ground) {
                s.wall[i] = 0;
                s.over[i] = 0;
                s.over_mesa[i] = 1;
                s.cells[i].kind = ArtCell::Ground;
                s.cells[i].over_mesa = true;
            }
        }
    }
    // A prop standing on an over-walker mesa (not a bridge span) can have its
    // clear box graze the mesa's 1-cell back-rim beside open floor; keep its
    // blocked over-layer cells on the mesa side so the region flood never leaks
    // from walkable floor into the mesa through the prop footprint.
    if (!s.prop_clears.empty()) {
        std::vector<std::uint8_t> prop_on_mesa(s.prop_clears.size(), 0);
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                const int i = y * w + x;
                const int p = s.cells[i].prop;
                if (p < 0 || prop_on_mesa[static_cast<std::size_t>(p)]) continue;
                const int nb[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
                for (const auto& d : nb) {
                    const int nx = x + d[0], ny = y + d[1];
                    if (nx >= 0 && ny >= 0 && nx < w && ny < h && s.over_mesa[ny * w + nx]) {
                        prop_on_mesa[static_cast<std::size_t>(p)] = 1;
                        break;
                    }
                }
            }
        }
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                const int i = y * w + x;
                const int p = s.cells[i].prop;
                if (p < 0 || !prop_on_mesa[static_cast<std::size_t>(p)]) continue;
                if (!s.has_over[i] || s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked) continue;
                s.over_mesa[i] = 1;
                s.cells[i].over_mesa = true;
            }
        }
    }
}

// The window is a room or cave by the same void-per-ground measure
// HeightModel::indoors() applies after the solve (the edge fill counts on
// neither side). The void-border pass and wall-hole healing below hold only
// there: on outdoor maps the void past a cliff or waterfall is a drop, and
// treating it as a stairwell's outer wall flattened cliffs and bridges.
bool void_encloses_window(const HeightSolveState& s) {
    int outside_cells = 0, ground_cells = 0;
    for (int i = 0; i < s.n; ++i) {
        // Outside is marked separately and never enters the region flood.
        if ((!s.known[i] && !s.outside[i]) || s.world.filler(s.x0 + i % s.w, s.y0 + i / s.w)) continue;
        if (s.outside[i]) {
            ++outside_cells;
        } else if (!s.wall[i]) {
            ++ground_cells;
        }
    }
    return outside_cells > 0 &&
           outside_cells * HeightModel::kIndoorGroundPerVoid >= ground_cells;
}

void fill_explicit_wall_holes(HeightSolveState& s) {
    if (!s.world.has_walk()) return;
    const int w = s.w, h = s.h;
    auto can_promote = [&](int i) {
        if (!s.known[i] || s.wall[i] || s.outside[i] || s.over[i] || s.cells[i].prop >= 0) return false;
        const int x = i % w, y = i / w;
        if (s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked) return false;
        const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
        if (!c || c->entry[s.ground] == 0) return false;
        if (s.tile_roles &&
            s.tile_roles[c->entry[s.ground] & 0x3FFu] == static_cast<std::uint8_t>(TileRole::Ground)) {
            return false;
        }
        return true;
    };
    auto promote = [&](int i) {
        s.wall[i] = 1;
        s.plain[i] = 0;
        s.explicit_wall_cell[i] = 1;
        s.ground_wall_cell[i] = 1;
    };
    // Fill isolated blocked holes sandwiched inside an explicit wall face
    // (e.g. shared plain-grey tiles or sign digits inside a stairwell wall).
    for (int iter = 0; iter < 3; ++iter) {
        std::vector<int> add;
        for (int y = 1; y + 1 < h; ++y) {
            for (int x = 1; x + 1 < w; ++x) {
                const int i = y * w + x;
                if (!can_promote(i)) continue;
                const bool ns = s.explicit_wall_cell[i - w] && s.explicit_wall_cell[i + w];
                const bool ew = s.explicit_wall_cell[i - 1] && s.explicit_wall_cell[i + 1];
                if (ns || ew) add.push_back(i);
            }
        }
        if (add.empty()) break;
        for (const int i : add) promote(i);
    }
    // A majority-wall column is evidence for an architectural wall only
    // under a void rim. A cave's blocked pool can run into its north rock.
    for (int x = 0; x < w; ++x) {
        int y = 0;
        while (y < h) {
            const int i = y * w + x;
            if (!s.known[i] || s.outside[i] || s.over[i] || s.cells[i].prop >= 0 ||
                s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked) {
                ++y;
                continue;
            }
            const int ya = y;
            int ew = 0;
            while (y < h && s.known[y * w + x] && !s.outside[y * w + x] && !s.over[y * w + x] &&
                   s.cells[y * w + x].prop < 0 &&
                   s.world.walk(s.x0 + x, s.y0 + y) == Walk::Blocked) {
                ew += s.explicit_wall_cell[y * w + x];
                ++y;
            }
            const int yb = y - 1, len = yb - ya + 1;
            if (ya > 0 && s.outside[(ya - 1) * w + x] && len >= 4 &&
                len <= HeightModel::kMaxLift && ew * 2 >= len) {
                for (int r = ya; r <= yb; ++r) {
                    if (can_promote(r * w + x)) promote(r * w + x);
                }
            }
        }
    }
}

void detect_pass_gaps(HeightSolveState& s) {
    const bool enclosed = void_encloses_window(s);
    if (enclosed) fill_explicit_wall_holes(s);
    const int w = s.w, h = s.h, n = s.n;
    std::vector<int> run_ya(static_cast<std::size_t>(n), -1);
    std::vector<int> run_yb(static_cast<std::size_t>(n), -1);
    for (int x = 0; x < w; ++x) {
        int y = 0;
        while (y < h) {
            if (!s.known[y * w + x] || !s.wall[y * w + x] || s.over[y * w + x]) {
                ++y;
                continue;
            }
            const int ya = y;
            while (y < h && s.known[y * w + x] && s.wall[y * w + x] && !s.over[y * w + x]) ++y;
            const int yb = y - 1;
            if (yb - ya + 1 >= 5) {
                for (int r = ya; r <= yb; ++r) {
                    run_ya[r * w + x] = ya;
                    run_yb[r * w + x] = yb;
                }
            }
        }
    }
    // A low terrace edge (Area 51's 4-row rock band with stairs cut through
    // it) draws its top row as rock tips over grass that does not
    // classify as wall, so its wall run is shorter than the face. The walk map
    // still blocks the whole face: a blocked column run of >= 4 rows, at
    // least half pack cliff tiles, flanks a pass too.
    if (s.world.has_walk()) {
        for (int x = 0; x < w; ++x) {
            int y = 0;
            while (y < h) {
                const int i = y * w + x;
                if (!s.known[i] || run_ya[i] >= 0 ||
                    s.world.walk(s.x0 + x, s.y0 + y) != Walk::Blocked) {
                    ++y;
                    continue;
                }
                const int ya = y;
                int cliff = 0, over = 0;
                while (y < h && s.known[y * w + x] && run_ya[y * w + x] < 0 &&
                       s.world.walk(s.x0 + x, s.y0 + y) == Walk::Blocked) {
                    cliff += s.explicit_wall_cell[y * w + x];
                    over += s.over[y * w + x];
                    ++y;
                }
                const int yb = y - 1, len = yb - ya + 1;
                if (len < 4 || len > HeightModel::kMaxLift || over > 0 || cliff * 2 < len) continue;
                for (int r = ya; r <= yb; ++r) {
                    run_ya[r * w + x] = ya;
                    run_yb[r * w + x] = yb;
                }
            }
        }
    }
    auto is_gap_cell = [&](int gx, int gy) -> bool {
        const int idx = gy * w + gx;
        if (!s.known[idx] || run_ya[idx] >= 0) return false;
        if (!s.wall[idx]) return s.plain[idx] != 0;
        return s.world.has_walk() && s.world.walk(s.x0 + gx, s.y0 + gy) == Walk::Open &&
               !s.over[idx] && !s.explicit_wall_cell[idx];
    };
    std::vector<std::uint8_t> row_flanked(static_cast<std::size_t>(n), 0);
    for (int y = 1; y + 1 < h; ++y) {
        int x = 1;
        while (x < w - 1) {
            if (!is_gap_cell(x, y)) {
                ++x;
                continue;
            }
            const int xa = x;
            while (x < w - 1 && is_gap_cell(x, y)) ++x;
            const int xb = x - 1;
            const int gap_w = xb - xa + 1;
            if (gap_w < 3 || gap_w > HeightModel::kMaxPassColumns) continue;
            const int li = y * w + (xa - 1), ri = y * w + (xb + 1);
            auto outside_flank = [&](int fx, int dir) {
                const int fi = y * w + fx;
                if (!enclosed) return false;
                if (s.outside[fi]) return true;
                if (s.world.has_walk() && s.world.walk(s.x0 + fx, s.y0 + y) == Walk::Blocked) {
                    const int ox = fx + dir;
                    if (ox >= 0 && ox < w && s.outside[y * w + ox]) return true;
                }
                return false;
            };
            const bool l_out = run_ya[li] < 0 && outside_flank(xa - 1, -1);
            const bool r_out = run_ya[ri] < 0 && outside_flank(xb + 1, 1);
            if ((run_ya[li] < 0 && !l_out) || (run_ya[ri] < 0 && !r_out)) continue;
            if (l_out && r_out) continue;
            const bool both_align = !l_out && !r_out &&
                                    std::abs(run_ya[li] - run_ya[ri]) <= 2 &&
                                    std::abs(run_yb[li] - run_yb[ri]) <= 2;
            bool ridge_and_flank = false;
            if (!both_align) {
                // A pass cut beside a continuous canyon or map-edge wall (or an
                // indoor stairwell's outer border abutting void) has a finite
                // cliff/wall ridge on one side contained within the flank wall
                // on the other. Require the ridge face to be at least 2 columns
                // wide so a lone pillar next to a wall cannot split open ground,
                // and pack cliff/wall tiles on the ridge (and inner flank when
                // present): garden hedges and house walls of unequal length are
                // not a mountain pass.
                auto pack_cliff = [&](int cx, int ya, int yb) {
                    int explicit_cells = 0;
                    for (int r = ya; r <= yb; ++r) explicit_cells += s.explicit_wall_cell[r * w + cx];
                    return explicit_cells * 2 > yb - ya + 1;
                };
                auto check_ridge = [&](int r_ya, int r_yb, int t_ya, int t_yb,
                                       int ridge_x, int step_x, bool flank_is_outside) -> bool {
                    if (r_ya < 0) return false;
                    const int r_len = r_yb - r_ya + 1;
                    if (r_len < 5 || r_len > HeightModel::kMaxLift) return false;
                    if (r_ya <= 0 || r_yb + 1 >= h) return false;
                    if (!flank_is_outside && (t_ya > r_ya + 2 || t_yb < r_yb - 2)) return false;
                    const int flank_x = ridge_x == xa - 1 ? xb + 1 : xa - 1;
                    if (!pack_cliff(ridge_x, r_ya, r_yb)) return false;
                    if (!flank_is_outside && !pack_cliff(flank_x, t_ya, t_yb)) return false;
                    const int nx = ridge_x + step_x;
                    if (nx < 0 || nx >= w) return false;
                    const int ni = y * w + nx;
                    return run_ya[ni] >= 0 &&
                           std::abs(run_ya[ni] - r_ya) <= 2 &&
                           std::abs(run_yb[ni] - r_yb) <= 2;
                };
                ridge_and_flank =
                    check_ridge(run_ya[li], run_yb[li], run_ya[ri], run_yb[ri], xa - 1, -1, r_out) ||
                    check_ridge(run_ya[ri], run_yb[ri], run_ya[li], run_yb[li], xb + 1, 1, l_out);
            }
            if (!both_align && !ridge_and_flank) continue;
            if (s.world.has_walk() &&
                (s.world.walk(s.x0 + xa - 1, s.y0 + y) != Walk::Blocked ||
                 s.world.walk(s.x0 + xb + 1, s.y0 + y) != Walk::Blocked)) {
                continue;
            }
            for (int gx = xa; gx <= xb; ++gx) row_flanked[y * w + gx] = 1;
        }
    }
    std::vector<std::uint8_t> gap(static_cast<std::size_t>(n), 0);
    for (int x = 0; x < w; ++x) {
        int y = 0;
        while (y < h) {
            if (!row_flanked[y * w + x]) {
                ++y;
                continue;
            }
            const int ya = y;
            while (y < h && row_flanked[y * w + x]) ++y;
            for (int r = ya; y - ya >= 4 && r < y; ++r) gap[r * w + x] = 1;
        }
    }
    // One that ends at the edge of the map or in the void has no lower ground for its stairs to
    // lead down to: it is the way out, level with the ground it leaves (4/69).
    std::vector<int> cells;
    for (int start = 0; start < n; ++start) {
        if (gap[start] != 1) continue;
        cells.assign(1, start);
        gap[start] = 2;
        bool leads_down = false;
        for (std::size_t head = 0; head < cells.size(); ++head) {
            const int i = cells[head], x = i % w, y = i / w;
            leads_down = leads_down || (y + 1 < h && !gap[i + w] && s.known[i + w] && !s.outside[i + w]);
            for (const int k : {x > 0 ? i - 1 : i, x + 1 < w ? i + 1 : i, y > 0 ? i - w : i, y + 1 < h ? i + w : i}) {
                if (gap[k] != 1) continue;
                gap[k] = 2;
                cells.push_back(k);
            }
        }
        for (const int i : cells) {
            if (!leads_down) continue;
            s.pass_gap[i] = 1;
            if (s.wall[i]) {
                s.wall[i] = 0;
                s.plain[i] = 1;
                s.cells[i].kind = ArtCell::Ground;
            }
        }
    }
}

// Seals over-walker mesa tops the region flood joined to the walker's open floor
// (through thin blocked rock strips on their sides) when the game never draws
// their drop: no wall run directly south of any of their cells ends on known
// ground below (a south face with a visible foot). Their every edge is a pebble
// rim over a hidden north face or a side strip (Area 26's sunken meadow
// paths). Mesas with a drawn face keep their region (the face's object
// stage lifts them), as do mesas joined only to blocked plateau ground,
// and specks too small to be a plateau. The over-walker art may only
// band the rim (a meadow whose blocked outer grass is BG3 alone a
// few cells back): a mesa grows through blocked plain ground behind it, joining
// every band that ground connects, but only over-walker cells count towards the
// plateau's size. Returns whether any was sealed.
bool seal_unmeasured_floor_mesas(HeightSolveState& s) {
    // Area 26's meadow plateaus are 524 and 1634 cells; the unmeasured
    // over-walker specks on a canyon floor are 2-7 cells (rock tops).
    constexpr std::size_t kMinSealedCells = 64;
    const int w = s.w, h = s.h, n = s.n;
    std::vector<std::uint8_t> floor_region(s.sizes.size(), 0);
    for (int i = 0; i < n; ++i) {
        if (s.region[i] >= 0 && s.world.walk(s.x0 + i % w, s.y0 + i / w) == Walk::Open) {
            floor_region[s.region[i]] = 1;
        }
    }
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(n), 0);
    std::vector<int> comp;
    std::vector<int> bg_face_mark(static_cast<std::size_t>(w), -1);
    int mark_id = 0;
    bool sealed = false;
    for (int i = 0; i < n; ++i) {
        if (!s.over_mesa[i] || seen[i]) continue;
        comp.assign(1, i);
        seen[i] = 1;
        bool drawn = false, on_floor = false;
        std::size_t mesa_cells = 0;
        int bg_face_cols = 0;
        const int cur_mark = mark_id++;
        for (std::size_t head = 0; head < comp.size(); ++head) {
            const int j = comp[head];
            const int x = j % w, y = j / w;
            if (s.over_mesa[j]) ++mesa_cells;
            if (s.region[j] >= 0 && floor_region[s.region[j]]) on_floor = true;
            int foot = y + 1;
            while (foot < h && s.known[foot * w + x] && s.wall[foot * w + x]) ++foot;
            if (foot > y + 1 && foot < h && s.known[foot * w + x]) {
                if (s.over_mesa[j]) {
                    drawn = true;
                } else if (foot - (y + 1) >= HeightModel::kMinFaceTiles &&
                           bg_face_mark[static_cast<std::size_t>(x)] != cur_mark) {
                    bool horiz_lip = false;
                    for (const int nx : {x - 1, x + 1}) {
                        if (nx >= 0 && nx < w && s.known[y * w + nx] && !s.wall[y * w + nx] &&
                            s.known[(y + 1) * w + nx] && s.wall[(y + 1) * w + nx]) {
                            horiz_lip = true;
                            break;
                        }
                    }
                    if (horiz_lip) {
                        bg_face_mark[static_cast<std::size_t>(x)] = cur_mark;
                        if (++bg_face_cols >= HeightModel::kMinFaceTiles) drawn = true;
                    }
                }
            }
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const int k = p[1] * w + p[0];
                if (seen[k]) continue;
                const bool blocked_ground = s.known[k] && !s.wall[k] && s.region[k] >= 0 &&
                                            s.world.walk(s.x0 + p[0], s.y0 + p[1]) == Walk::Blocked;
                if (!s.over_mesa[k] && !blocked_ground) continue;
                seen[k] = 1;
                comp.push_back(k);
            }
        }
        const bool seal = !drawn && on_floor && mesa_cells >= kMinSealedCells;
        if (env::debug_heights()) {
            std::fprintf(stderr, "  mesa at (%d,%d), %zu over-walker cells of %zu: %s%s\n",
                         s.x0 + i % w, s.y0 + i / w, mesa_cells, comp.size(),
                         drawn ? "south face drawn" : "drop never drawn",
                         seal ? ", joined to the walker's floor: sealed" : "");
        }
        if (!seal) continue;
        for (const int j : comp) s.over_mesa[j] = kSealedMesa;
        sealed = true;
    }
    return sealed;
}

// The edge fill repeats a map's border band with its period, and a band that
// ends in ground (a ledge's corner under the cliff the map ends in) has that
// ground cut off: a copy is a scrap of a few filler cells walled all round.
// As a region of its own it took the level of the ledge it came from, and
// each cliff column over it lay flat at that level, a slot cut through the
// face up to the next scrap. It is the band's rock.
bool absorb_fill_scraps(HeightSolveState& s) {
    const int w = s.w, h = s.h, n = s.n;
    std::vector<std::vector<int>> members(s.sizes.size());
    for (int i = 0; i < n; ++i) {
        const int r = s.region[i];
        if (r >= 0 && s.sizes[static_cast<std::size_t>(r)] < HeightModel::kMinVotingRegion) {
            members[static_cast<std::size_t>(r)].push_back(i);
        }
    }
    bool absorbed = false;
    for (const std::vector<int>& cells : members) {
        if (cells.empty()) continue;
        bool scrap = true, explicit_rock = false;
        for (const int i : cells) {
            const int x = i % w, y = i / w;
            if (!s.world.filler(s.x0 + x, s.y0 + y) || s.cells[i].prop >= 0 || s.ground_blend[i]) {
                scrap = false;
                break;
            }
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) {
                    scrap = false;
                    break;
                }
                const int k = p[1] * w + p[0];
                if (s.region[k] == s.region[i]) continue;
                if (!s.known[k] || !s.wall[k] || s.over[k]) {
                    scrap = false;
                    break;
                }
                if (s.explicit_wall_cell[k]) explicit_rock = true;
            }
            if (!scrap) break;
        }
        if (!scrap) continue;
        for (const int i : cells) {
            s.wall[i] = 1;
            s.plain[i] = 0;
            s.explicit_wall_cell[i] = explicit_rock ? 1 : 0;
            s.cells[i].kind = ArtCell::Deco;
        }
        absorbed = true;
    }
    return absorbed;
}

// Walk-open cells under ground-priority water: a patch that borders blocked water
// surface is shallow water the walker wades (the river around a bridge
// pier) and stays at the water's level; a patch bordered only by cliff faces and dry
// land is the path behind a curtain of falls (BG2 falls over a BG3 rock
// path, blocked water on the faces above and below) and joins the banks it links.
void wet_open_water_by_pools(HeightSolveState& s, const std::vector<std::uint8_t>& open_water) {
    const int w = s.w, h = s.h;
    std::vector<std::uint8_t> seen(open_water.size(), 0);
    std::vector<int> patch, stack;
    for (int i = 0; i < s.n; ++i) {
        if (!open_water[static_cast<std::size_t>(i)] || seen[static_cast<std::size_t>(i)]) continue;
        patch.clear();
        bool pool = false;
        bool bare_water = false;
        seen[static_cast<std::size_t>(i)] = 1;
        stack.push_back(i);
        while (!stack.empty()) {
            const int j = stack.back();
            stack.pop_back();
            patch.push_back(j);
            if (!s.water_overlay[static_cast<std::size_t>(j)]) bare_water = true;
            const int x = j % w, y = j / w;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const auto k = static_cast<std::size_t>(p[1] * w + p[0]);
                if (open_water[k]) {
                    if (!seen[k]) {
                        seen[k] = 1;
                        stack.push_back(static_cast<int>(k));
                    }
                } else if (s.ground_blend[k]) {
                    pool = true;
                }
            }
        }
        // A walk-open patch where every cell carries non-wall overlay art in
        // front of the water (e.g. a curved BG1 dry bank rim overlapping the
        // water tile grid) is the dry bank's edge, not shallow wading water.
        if (!pool || !bare_water) {
            for (const int j : patch) s.water_overlay[static_cast<std::size_t>(j)] = 0;
            continue;
        }
        for (const int j : patch) {
            s.ground_blend[static_cast<std::size_t>(j)] = 1;
            s.plain[static_cast<std::size_t>(j)] = 0;
        }
    }
}

}  // namespace

void classify_and_build_regions(HeightSolveState& s) {
    const int w = s.w, h = s.h, n = s.n;
    mark_outside_void(s);

    std::vector<std::uint8_t> open_water_cell(static_cast<std::size_t>(n), 0);
    const bool outdoors_raw = std::find(s.outside.begin(), s.outside.end(), 1) == s.outside.end();
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const int i = y * w + x;
            const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
            if (!c) continue;
            if (s.cells[i].prop >= 0) {
                bool any_art = c->entry[s.ground] != 0;
                bool prop_over = false;
                for (int bg = 0; bg < 4; ++bg) {
                    if (s.world.world_layer(bg) && !s.world.light_layer(bg) && c->entry[bg] != 0) {
                        any_art = true;
                        if (s.world.over_layer(bg)) prop_over = true;
                    }
                }
                if (!any_art && s.world.walk(s.x0 + x, s.y0 + y) != Walk::Open) continue;
                s.known[i] = 1;
                s.has_over[i] = prop_over ? 1 : 0;
                s.cells[i].kind = ArtCell::Ground;
                if (outdoors_raw) {
                    // A cleared post standing in a lake still has water beneath it.
                    for (int bg = 0; bg < 4; ++bg) {
                        if (s.world.world_layer(bg) && s.world.light_layer(bg) && c->entry[bg] &&
                            s.world.ground_light_layer(bg)) {
                            s.ground_blend[i] = 1;
                            break;
                        }
                    }
                }
                continue;
            }
            if (s.outside[i]) continue;
            bool is_wall = false, over_walker = true, explicit_wall = false;
            bool floor_overlay = false, overlay_wall = false;
            bool ground_wall = false, cell_over = false, cell_forest_over = false, is_ground_blend = false;
            bool all_forest_canopy = true, open_water = false;
            // On GBA hardware an opaque higher-priority non-light layer drawn in
            // front of a layer at this cell hides it: nothing of it is seen.
            auto covered = [&](int bg, int min_opacity) {
                if (!s.tile_rgb) return false;
                const int lp = s.world.bg_priority(bg);
                for (int top_bg = 0; top_bg < 4; ++top_bg) {
                    if (top_bg == bg || !s.world.world_layer(top_bg) || s.world.light_layer(top_bg)) {
                        continue;
                    }
                    const std::uint16_t te = c->entry[top_bg];
                    if (!te) continue;
                    const int tp = s.world.bg_priority(top_bg);
                    if (tp > lp || (tp == lp && top_bg >= bg)) continue;
                    if (tile_opacity(s.tile_rgb[te & 0x3FFu]) >= min_opacity) return true;
                }
                return false;
            };
            const bool wall_cleared =
                in_prop_clear_wall(s.prop_clears, s.x0 + x, s.y0 + y) || s.cells[i].prop_overlay_clear;
            for (int bg = 0; bg < 4; ++bg) {
                const std::uint16_t e = c->entry[bg];
                if (!s.world.world_layer(bg) || e == 0) continue;
                if (wall_cleared && !s.world.light_layer(bg) && bg != s.ground &&
                    !s.world.behind_ground(bg)) {
                    continue;
                }
                if (s.world.light_layer(bg)) {
                    // Solid BG0 forest canopy or opaque BG1 bank grass over stray
                    // BG2 water tiles hides the water.
                    if (covered(bg, 62)) continue;
                    // Separate outdoor blended water from dry land. Blocked cells under the
                    // water art are water. Open cells under ground-priority water are decided
                    // by their patch below (shallow water or a path behind falls); under water
                    // the game raises over the walker they are dry. Without a walk map, only
                    // ground-priority water counts.
                    const Walk walk = s.world.has_walk() ? s.world.walk(s.x0 + x, s.y0 + y)
                                                         : Walk::Unknown;
                    if (!outdoors_raw) continue;
                    if (walk == Walk::Open) {
                        if (s.world.ground_light_layer(bg)) open_water = true;
                    } else if (s.world.ground_light_layer(bg) || walk == Walk::Blocked) {
                        is_ground_blend = true;
                    }
                    continue;
                }
                if (s.world.behind_ground(bg) && c->entry[s.ground] != 0) continue;
                if (s.world.over_layer(bg)) {
                    cell_over = true;
                    if (s.tile_forest &&
                        (s.tile_forest[e & 0x3FFu] & HeightModel::kForestCanopy) != 0) {
                        cell_forest_over = true;
                    }
                }
                const auto role = s.tile_roles ? static_cast<TileRole>(s.tile_roles[e & 0x3FFu])
                                               : TileRole::Auto;
                // A decal on an overlay under the walker that a wholly opaque
                // crown covers is never seen (BG2 flowers under a
                // BG1 pine canopy). Counted, it made its column a wall under the
                // walker, whose run through the crowns voted a cliff. Hidden
                // wall-role rock still counts: it is the cliff behind the trees.
                if (bg != s.ground && role != TileRole::Wall && !s.world.over_layer(bg) &&
                    covered(bg, 64)) {
                    continue;
                }
                const bool under_ground =
                    bg != s.ground && !s.world.over_layer(bg) &&
                    (role == TileRole::Ground ||
                     (role == TileRole::Auto && s.tile_forest &&
                      (s.tile_forest[e & 0x3FFu] & HeightModel::kForestClear) != 0));
                if (bg != s.ground && !s.world.over_layer(bg)) {
                    floor_overlay |= role == TileRole::Auto;
                    overlay_wall |= role == TileRole::Wall;
                }
                if (role == TileRole::Wall || (bg != s.ground && !under_ground)) {
                    is_wall = true;
                    if (role == TileRole::Wall) {
                        explicit_wall = true;
                        if (bg == s.ground) ground_wall = true;
                    }
                    if (role == TileRole::Wall || !s.world.over_layer(bg)) over_walker = false;
                    if (!s.tile_forest ||
                        (s.tile_forest[e & 0x3FFu] & HeightModel::kForestCanopy) == 0) {
                        all_forest_canopy = false;
                    }
                }
            }
            if (!is_wall && c->entry[s.ground] == 0) continue;
            // Rows the edge fill lays below the map's south edge copy its
            // border band: rock there (no crowns over it) is the ground at
            // the foot of the cliff the map hangs, not the cliff running on.
            if (int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0;
                is_wall && !cell_over && s.world.filler(s.x0 + x, s.y0 + y) &&
                s.world.map_box(&mx0, &my0, &mx1, &my1) && s.y0 + y >= my1) {
                is_wall = false;
                s.foot_rock[static_cast<std::size_t>(i)] = 1;
            }
            const bool open = s.world.walk(s.x0 + x, s.y0 + y) == Walk::Open;
            // Overlay art (no role=wall tile) on a cell the ground-priority water covers
            // is drawn on the water: a shore rim, bank grass, a crown leaning over the
            // river. As wall it took the bank's level and showed the bare
            // riverbed where the 2D view shows water. Marked, so that where the walker
            // may step on it (the bank's edge) it does not carry the bank's level
            // into the water (HeightVotes; under a bridge's arch).
            if (is_wall && !explicit_wall && (is_ground_blend || open_water)) {
                is_wall = false;
                s.water_overlay[static_cast<std::size_t>(i)] = 1;
            }
            // Cave paths turn diagonally across the wall on an under-walker
            // layer. Splitting the open strip at each overlay tile leaves
            // isolated one-cell regions at the level of the pool below.
            if (open && s.world.void_framed() && floor_overlay && !cell_over &&
                c->entry[s.ground] && !overlay_wall) {
                is_wall = explicit_wall = ground_wall = false;
            }
            if (is_wall && over_walker && (open || (is_ground_blend && all_forest_canopy))) {
                is_wall = false;
            } else if (!is_wall && open && !is_ground_blend) {
                s.plain[i] = 1;
            }
            s.known[i] = 1;
            s.wall[i] = is_wall ? 1 : 0;
            s.ground_blend[i] = (!is_wall && is_ground_blend) ? 1 : 0;
            s.explicit_wall_cell[i] = explicit_wall ? 1 : 0;
            s.ground_wall_cell[i] = ground_wall ? 1 : 0;
            s.has_over[i] = cell_over ? 1 : 0;
            s.forest_over[i] = cell_forest_over ? 1 : 0;
            s.over[i] = is_wall && over_walker ? 1 : 0;
            s.cells[i].kind = is_wall ? ArtCell::Deco : ArtCell::Ground;
            open_water_cell[static_cast<std::size_t>(i)] = (!is_wall && open_water) ? 1 : 0;
        }
    }
    wet_open_water_by_pools(s, open_water_cell);

    detect_over_mesa_cells(s);
    detect_pass_gaps(s);

    std::vector<int> stack;
    const auto flood_regions = [&] {
        std::fill(s.region.begin(), s.region.end(), -1);
        s.sizes.clear();
        for (int i = 0; i < n; ++i) {
            if (!s.known[i] || s.wall[i] || s.region[i] >= 0) continue;
            const int id = static_cast<int>(s.sizes.size());
            int count = 0;
            s.region[i] = id;
            stack.push_back(i);
            while (!stack.empty()) {
                const int j = stack.back();
                stack.pop_back();
                ++count;
                const int x = j % w, y = j / w;
                const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
                for (const auto& p : next) {
                    if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                    const int k = p[1] * w + p[0];
                    if (!s.known[k] || s.wall[k] || s.region[k] >= 0 ||
                        s.pass_gap[k] != s.pass_gap[j] || s.ground_blend[k] != s.ground_blend[j] ||
                        (s.over_mesa[k] == kSealedMesa) != (s.over_mesa[j] == kSealedMesa)) {
                        continue;
                    }
                    if (s.world.has_walk() &&
                        ((s.over_mesa[j] && s.world.walk(s.x0 + p[0], s.y0 + p[1]) == Walk::Open) ||
                         (s.over_mesa[k] && s.world.walk(s.x0 + x, s.y0 + y) == Walk::Open))) {
                        continue;
                    }
                    s.region[k] = id;
                    stack.push_back(k);
                }
            }
            s.sizes.push_back(count);
        }
    };
    flood_regions();
    if (seal_unmeasured_floor_mesas(s)) flood_regions();
    if (absorb_fill_scraps(s)) flood_regions();

    s.outdoors_walk = s.world.has_walk() &&
                      std::find(s.outside.begin(), s.outside.end(), 1) == s.outside.end();
}

}  // namespace log2v::detail
