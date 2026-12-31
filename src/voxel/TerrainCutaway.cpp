// Shifts indoor south cutaway rims to the walk boundary and uncovers the floor behind them.
#include "voxel/TerrainInternal.h"

#include <algorithm>
#include <climits>
#include <cmath>
#include <cstdlib>
#include <unordered_map>
#include <utility>
#include <vector>

#include "voxel/GroundPattern.h"

namespace log2v::detail {
namespace {

struct EwRun {
    int x = 0, ya = 0, yb = 0, orig_yb = 0, dir = 0, lvl = 0;
};

struct DoorwayPocket {
    int x0 = 0, x1 = 0, y_top = 0, y_notch = 0, y_bot = 0, lvl = 0;
};

struct LevelFloor {
    int bg = -1;
    GroundPattern pat;
    std::unordered_map<std::uint16_t, int> tiles;
    std::unordered_map<std::uint16_t, int> plain_interior_tiles;
};

struct RunnerDoorway {
    int x0 = 0, x1 = 0, y_top = 0, y_notch = 0, y_bot = 0, lvl = 0;
    std::vector<int> src_even, src_odd;
};

struct ShiftCell {
    int x = 0, y = 0, lvl = 0, rid = -1;
};

struct RgbTriple {
    int r = 0, g = 0, b = 0;
};

struct CutawayState {
    TerrainBuildCtx& ctx_;
    const HeightModel& hm_;
    int x0_ = 0, y0_ = 0, w_ = 0, h_ = 0, gh_ = 0, n_ = 0;
    int cut_d_ = 0;

    std::vector<std::uint8_t> measured_rim_;
    std::vector<std::uint8_t> ew_wall_;
    std::vector<std::uint8_t> ew_trimmed_;
    std::vector<EwRun> ew_runs_;
    std::vector<std::uint8_t> shift_rim_;
    std::vector<int> prop_rim_bridge_;
    std::vector<std::uint8_t> shift_enclosed_;
    std::vector<DoorwayPocket> doorways_;
    std::vector<std::uint8_t> shift_pocket_;
    std::vector<int> room_id_;
    std::vector<std::uint8_t> dist_rim_;
    std::vector<int> cand_bgs_;
    std::unordered_map<std::int64_t, LevelFloor> level_floors_;
    std::vector<RunnerDoorway> runner_doorways_;
    std::vector<std::uint8_t> mat_attached_;
    std::vector<ShiftCell> shifted_, pockets_, enclosed_;
    std::vector<std::uint8_t> keep_attachment_;

    explicit CutawayState(TerrainBuildCtx& c)
        : ctx_(c),
          hm_(c.hm),
          x0_(c.x0),
          y0_(c.y0),
          w_(c.w),
          h_(c.h),
          gh_(c.gh),
          n_(c.w * c.h) {}

    bool has_over_tile(int x, int y) const {
        if (x < 0 || x >= w_ || y < 0 || y >= h_) return false;
        const WorldCell* wc = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
        if (!wc) return false;
        const auto i = static_cast<std::size_t>(y * w_ + x);
        const unsigned hidden = ctx_.hide_layers && i < ctx_.hide_layers->size() ? (*ctx_.hide_layers)[i] : 0;
        for (const int bg : ctx_.wall_layers) {
            if ((ctx_.over_mask & ~hidden & (1u << bg)) != 0 && wc->entry[bg] != 0) return true;
        }
        return false;
    }

    bool tile_is_void_black(std::uint16_t e) const {
        if (!e) return true;
        if (!ctx_.tile_rgba) return false;
        const std::uint8_t* px = ctx_.tile_px(e);
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] > 0 && (px[p * 4] >= 20 || px[p * 4 + 1] >= 20 || px[p * 4 + 2] >= 20)) {
                return false;
            }
        }
        return true;
    }

    bool tile_mean_rgb(std::uint16_t e, int& r, int& g, int& b) const {
        if (!e || !ctx_.tile_rgba) return false;
        const std::uint8_t* px = ctx_.tile_px(e);
        int sr = 0, sg = 0, sb = 0, cnt = 0;
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] == 0) continue;
            sr += px[p * 4];
            sg += px[p * 4 + 1];
            sb += px[p * 4 + 2];
            ++cnt;
        }
        if (cnt == 0) return false;
        r = sr / cnt;
        g = sg / cnt;
        b = sb / cnt;
        return true;
    }

    bool is_outside(int x, int y) const {
        return x < 0 || x >= w_ || y < 0 || y >= h_ || hm_.at(x0_ + x, y0_ + y).outside;
    }

    bool borders_outside_4(int x, int y) const {
        return is_outside(x - 1, y) || is_outside(x + 1, y) || is_outside(x, y - 1) || is_outside(x, y + 1);
    }

    bool is_flat_rim(int x, int y) const {
        if (x < 0 || x >= w_ || y < 0 || y >= h_) return false;
        const ArtCell& a = hm_.at(x0_ + x, y0_ + y);
        return !a.outside && !a.stood && a.prop < 0 && has_over_tile(x, y);
    }

    bool is_bg_perimeter(int x, int y) const {
        if (x < 0 || x >= w_ || y < 0 || y >= h_) return false;
        const ArtCell& a = hm_.at(x0_ + x, y0_ + y);
        return !a.outside && !a.stood && a.prop < 0 && !has_over_tile(x, y) &&
               ctx_.world.walk(x0_ + x, y0_ + y) == Walk::Blocked && borders_outside_4(x, y);
    }

    bool is_any_perimeter(int x, int y) const {
        return is_flat_rim(x, y) || is_bg_perimeter(x, y);
    }

    bool is_measure_south_rim(int x, int y) const {
        if (!is_flat_rim(x, y) || y <= 0 || y + 1 >= h_) return false;
        const int lvl = hm_.at(x0_ + x, y0_ + y).lift;
        const ArtCell& north = hm_.at(x0_ + x, y0_ + y - 1);
        const ArtCell& south = hm_.at(x0_ + x, y0_ + y + 1);
        return south.outside && !north.outside && !north.stood && north.lift == lvl;
    }

    bool is_ew_open_flank(int x, int y, int dir) const {
        return is_flat_rim(x, y) && is_outside(x + dir, y) && !is_outside(x - dir, y) &&
               !is_any_perimeter(x - dir, y) && ctx_.world.walk(x0_ + x, y0_ + y) == Walk::Open;
    }

    std::uint16_t perim_tile_at(int x, int y) const {
        if (x < 0 || x >= w_ || y < 0 || y >= h_) return 0;
        const WorldCell* wc = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
        if (!wc) return 0;
        for (auto it = ctx_.wall_layers.rbegin(); it != ctx_.wall_layers.rend(); ++it) {
            if ((ctx_.over_mask & (1u << *it)) != 0 && wc->entry[*it] != 0) return wc->entry[*it];
        }
        if (wc->entry[ctx_.ground] != 0) return wc->entry[ctx_.ground];
        for (auto it = ctx_.wall_layers.rbegin(); it != ctx_.wall_layers.rend(); ++it) {
            if (wc->entry[*it] != 0) return wc->entry[*it];
        }
        return 0;
    }

    bool near_outside_2(int x, int y) const {
        for (int dy = -2; dy <= 2; ++dy) {
            for (int dx = -2; dx <= 2; ++dx) {
                if (std::abs(dx) + std::abs(dy) <= 2 && is_outside(x + dx, y + dy)) return true;
            }
        }
        return false;
    }

    bool outside_south_within(int x, int y, int max_dy) const {
        for (int dy = 1; dy <= max_dy && y + dy < h_; ++dy) {
            const ArtCell& sa = hm_.at(x0_ + x, y0_ + y + dy);
            if (sa.outside) return true;
            if (sa.stood || sa.prop >= 0) return false;
        }
        return false;
    }

    bool outside_horiz_within(int x, int y, int max_dx) const {
        for (const int dir : {-1, 1}) {
            for (int dx = 1; dx <= max_dx; ++dx) {
                const int xx = x + dir * dx;
                if (is_outside(xx, y)) return true;
                if (hm_.at(x0_ + xx, y0_ + y).stood) break;
            }
        }
        return false;
    }

    bool is_shifted_or_bridge(int cx, int cy) const {
        if (cx < 0 || cx >= w_ || cy < 0 || cy >= h_) return false;
        const std::size_t ci = static_cast<std::size_t>(cy * w_ + cx);
        return shift_rim_[ci] != 0 || prop_rim_bridge_[ci] >= 0;
    }

    int room_at(int x, int y, int lvl) const {
        if (x >= 0 && x < w_ && y >= 0 && y < h_) {
            const int rid = room_id_[static_cast<std::size_t>(y * w_ + x)];
            if (rid >= 0) return rid;
        }
        for (int rad = 1; rad <= 4; ++rad) {
            for (int dy = -rad; dy <= rad; ++dy) {
                for (int dx = -rad; dx <= rad; ++dx) {
                    const int nx = x + dx, ny = y + dy;
                    if (nx < 0 || nx >= w_ || ny < 0 || ny >= h_) continue;
                    const int rid = room_id_[static_cast<std::size_t>(ny * w_ + nx)];
                    if (rid >= 0 && hm_.at(x0_ + nx, y0_ + ny).lift == lvl) return rid;
                }
            }
        }
        return -1;
    }

    bool has_extra_non_over(const WorldCell* wc, int fbg) const {
        if (!wc) return false;
        for (const int bg : cand_bgs_) {
            if (bg != fbg && wc->entry[bg] != 0 && !tile_is_void_black(wc->entry[bg])) return true;
        }
        return false;
    }

    // A shifted corner can cross the end of a carpet; its last stripe continues
    // through the partial rim tile to the floor border.
    bool stripe_end(int x, int y, const LevelFloor& lf) const {
        if (x <= 0 || x + 1 >= w_ || y <= 0 || lf.bg < 0) return false;
        const WorldCell* c = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
        if (!c || !c->entry[lf.bg] || lf.tiles.count(c->entry[lf.bg])) return false;
        int r = 0, g = 0, b = 0;
        if (!tile_mean_rgb(c->entry[lf.bg], r, g, b)) return false;
        for (const int d : {-1, 1}) {
            if (x + 3 * d < 0 || x + 3 * d >= w_) continue;
            bool stripe = true;
            for (int k = 1; k <= 3; ++k) {
                const WorldCell* nb = ctx_.art[static_cast<std::size_t>(y * w_ + x + d * k)];
                int nr = 0, ng = 0, nb_c = 0;
                if (!nb || !tile_mean_rgb(nb->entry[lf.bg], nr, ng, nb_c) ||
                    std::abs(nr - r) + std::abs(ng - g) + std::abs(nb_c - b) > 48 ||
                    lf.tiles.count(nb->entry[lf.bg])) {
                    stripe = false;
                    break;
                }
            }
            if (stripe) return true;
        }
        return false;
    }

    bool has_real_floor_art(int x, int y, const LevelFloor& lf, bool allow_rug) const {
        if (x < 0 || x >= w_ || y < 0 || y >= h_ || lf.bg < 0) return false;
        const WorldCell* wc = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
        if (!wc || has_extra_non_over(wc, lf.bg)) return false;
        const std::uint16_t own = wc->entry[lf.bg];
        if (!own || tile_is_void_black(own)) return false;
        if (lf.tiles.count(own) != 0) return true;
        if (!allow_rug) return false;
        if (is_outside(x, y) && stripe_end(x, y, lf)) return true;
        if (lf.plain_interior_tiles.count(own) == 0) return false;
        // Stray rug tiles hidden under an old curved corner rim fail when the
        // tile directly north is perimeter floor.
        if (y > 0) {
            const WorldCell* nwc = ctx_.art[static_cast<std::size_t>((y - 1) * w_ + x)];
            const std::uint16_t nown = nwc ? nwc->entry[lf.bg] : 0;
            if (nown && lf.tiles.count(nown) != 0 && lf.plain_interior_tiles.count(nown) == 0) {
                return false;
            }
            if (nown && lf.tiles.count(nown) != 0) {
                return false;
            }
        }
        return true;
    }

    bool on_carpet(int x, int y, const LevelFloor& lf) const {
        if (ctx_.world.walk(x0_ + x, y0_ + y) != Walk::Open) return false;
        const WorldCell* cell =
            x >= 0 && x < w_ && y >= 0 && y < h_ ? ctx_.art[static_cast<std::size_t>(y * w_ + x)] : nullptr;
        const std::uint16_t e = cell ? cell->entry[lf.bg] : std::uint16_t{0};
        if (e == 0 || lf.tiles.count(e) != 0 || lf.plain_interior_tiles.count(e) != 0 ||
            ctx_.opacity(e) != 64 || black_pixels(ctx_, e) != 0) {
            return false;
        }
        constexpr int kOther = 40;  // hue separation from floor tiles
        int r = 0, g = 0, b = 0;
        if (!tile_mean_rgb(e, r, g, b)) return false;
        return std::none_of(lf.tiles.begin(), lf.tiles.end(), [&](const auto& f) {
            int fr = 0, fg = 0, fb = 0;
            return tile_mean_rgb(f.first, fr, fg, fb) &&
                   std::abs((fr - fg) - (r - g)) + std::abs((fr - fb) - (r - b)) < kOther;
        });
    }

    bool rug_goes_on(int x, int y, const LevelFloor& lf) const {
        if (y <= 0 || y >= h_ || ctx_.world.walk(x0_ + x, y0_ + y) != Walk::Open) return false;
        const WorldCell* own = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
        const WorldCell* north = ctx_.art[static_cast<std::size_t>((y - 1) * w_ + x)];
        if (!own || !north) return false;
        if (on_carpet(x, y, lf) && on_carpet(x, y - 1, lf)) return true;
        return std::any_of(cand_bgs_.begin(), cand_bgs_.end(), [&](int bg) {
            return bg != lf.bg && own->entry[bg] != 0 && north->entry[bg] != 0 &&
                   !tile_is_void_black(own->entry[bg]) && own->entry[lf.bg] != 0;
        });
    }

    bool thin_outline(int x, int y) const {
        const WorldCell* c = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
        if (!c || !ctx_.tile_rgba) return false;
        for (const int bg : ctx_.wall_layers) {
            if (!(ctx_.over_mask & (1u << bg))) continue;
            const auto e = c->entry[bg];
            if (e && ctx_.opacity(e) <= 16) return true;
        }
        return false;
    }

    int runner_art_for(int x, int y, int lvl) const {
        for (const RunnerDoorway& rd : runner_doorways_) {
            if (rd.lvl == lvl && x >= rd.x0 && x <= rd.x1 && y >= rd.y_top && y <= rd.y_bot + cut_d_) {
                return ((y0_ + y) & 1) == 0 ? rd.src_even[static_cast<std::size_t>(x - rd.x0)]
                                            : rd.src_odd[static_cast<std::size_t>(x - rd.x0)];
            }
        }
        return -1;
    }

    int find_room_floor_layer(int lvl, int rid, bool* allow_black_floor) const {
        auto in_scope = [&](int ax, int ay) -> bool {
            return rid < 0 || room_id_[static_cast<std::size_t>(ay * w_ + ax)] == rid;
        };
        int layer_hits[4]{};
        int perim1_total = 0, perim1_black = 0;
        for (int ay = 0; ay < h_; ++ay) {
            for (int ax = 0; ax < w_; ++ax) {
                if (!in_scope(ax, ay)) continue;
                const int idx = ay * w_ + ax;
                const ArtCell& sa = hm_.at(x0_ + ax, y0_ + ay);
                if (sa.kind != ArtCell::Ground || sa.lift != lvl || sa.outside || sa.overhang >= 0 ||
                    sa.prop >= 0 || sa.tree >= 0) {
                    continue;
                }
                if (ctx_.world.walk(x0_ + ax, y0_ + ay) != Walk::Open) continue;
                const WorldCell* wc = ctx_.art[static_cast<std::size_t>(idx)];
                if (!wc || has_over_tile(ax, ay)) continue;
                bool any_non_black = false;
                for (const int bg : cand_bgs_) {
                    const std::uint16_t e = wc->entry[bg];
                    if (e && !tile_is_void_black(e) && !ctx_.is_animated(e)) {
                        ++layer_hits[bg];
                        any_non_black = true;
                    }
                }
                if (dist_rim_[static_cast<std::size_t>(idx)] == 1) {
                    ++perim1_total;
                    if (!any_non_black) ++perim1_black;
                }
            }
        }
        *allow_black_floor = perim1_total >= 4 && perim1_black * 5 >= perim1_total * 3;
        if (*allow_black_floor) {
            for (int ay = 0; ay < h_; ++ay) {
                for (int ax = 0; ax < w_; ++ax) {
                    if (!in_scope(ax, ay)) continue;
                    const int idx = ay * w_ + ax;
                    if (dist_rim_[static_cast<std::size_t>(idx)] != 1) continue;
                    const ArtCell& sa = hm_.at(x0_ + ax, y0_ + ay);
                    if (sa.kind != ArtCell::Ground || sa.lift != lvl || sa.outside || sa.overhang >= 0 ||
                        sa.prop >= 0 || sa.tree >= 0 || ctx_.world.walk(x0_ + ax, y0_ + ay) != Walk::Open) {
                        continue;
                    }
                    const WorldCell* wc = ctx_.art[static_cast<std::size_t>(idx)];
                    if (!wc || has_over_tile(ax, ay)) continue;
                    for (const int bg : cand_bgs_) {
                        const std::uint16_t e = wc->entry[bg];
                        if (e && !ctx_.is_animated(e)) ++layer_hits[bg];
                    }
                }
            }
        }
        int best_bg = -1, best_hits = 0;
        for (const int bg : cand_bgs_) {
            if (layer_hits[bg] > best_hits) {
                best_hits = layer_hits[bg];
                best_bg = bg;
            }
        }
        return best_bg;
    }

    std::vector<GroundPatternSample> filter_coherent_floor(
        const std::vector<GroundPatternSample>& all_raw,
        const std::vector<GroundPatternSample>& ref_band) const {
        std::vector<GroundPatternSample> coherent;
        std::unordered_map<std::uint16_t, int> perim_counts;
        std::vector<RgbTriple> ref_rgb;
        ref_rgb.reserve(ref_band.size());
        for (const GroundPatternSample& s : ref_band) {
            ++perim_counts[s.tile];
            int r = 0, g = 0, b = 0;
            if (tile_mean_rgb(s.tile, r, g, b)) {
                ref_rgb.push_back({r, g, b});
            }
        }
        if (ref_rgb.empty()) return coherent;

        std::vector<RgbTriple> all_rgb;
        all_rgb.reserve(all_raw.size());
        for (const GroundPatternSample& s : all_raw) {
            int r = 0, g = 0, b = 0;
            if (tile_mean_rgb(s.tile, r, g, b)) all_rgb.push_back({r, g, b});
        }
        int max_ref_cnt = 0;
        std::vector<int> ref_cnts(ref_rgb.size(), 0);
        std::vector<int> ref_dists(ref_rgb.size(), 0);
        for (std::size_t i = 0; i < ref_rgb.size(); ++i) {
            int cnt = 0, dist = 0;
            for (const RgbTriple& q : ref_rgb) {
                const int d = std::abs(q.r - ref_rgb[i].r) + std::abs(q.g - ref_rgb[i].g) +
                              std::abs(q.b - ref_rgb[i].b);
                if (d <= 40) {
                    ++cnt;
                    dist += d;
                }
            }
            ref_cnts[i] = cnt;
            ref_dists[i] = dist;
            max_ref_cnt = std::max(max_ref_cnt, cnt);
        }
        // Tie-break near-equal perimeter RGB clusters (e.g. 4/13 side carpets vs
        // white floor) by total matching tiles across the room.
        std::size_t best_idx = 0;
        int best_all_cnt = -1;
        int best_ref_cnt = -1;
        int best_dist = INT_MAX;
        for (std::size_t i = 0; i < ref_rgb.size(); ++i) {
            if (ref_cnts[i] * 3 < max_ref_cnt * 2) continue;
            int all_cnt = 0;
            for (const RgbTriple& q : all_rgb) {
                const int d = std::abs(q.r - ref_rgb[i].r) + std::abs(q.g - ref_rgb[i].g) +
                              std::abs(q.b - ref_rgb[i].b);
                if (d <= 45) ++all_cnt;
            }
            if (all_cnt > best_all_cnt ||
                (all_cnt == best_all_cnt &&
                 (ref_cnts[i] > best_ref_cnt ||
                  (ref_cnts[i] == best_ref_cnt && ref_dists[i] < best_dist)))) {
                best_all_cnt = all_cnt;
                best_ref_cnt = ref_cnts[i];
                best_dist = ref_dists[i];
                best_idx = i;
            }
        }
        int sr = 0, sg = 0, sb = 0, sc = 0;
        for (const RgbTriple& q : ref_rgb) {
            const int d = std::abs(q.r - ref_rgb[best_idx].r) +
                          std::abs(q.g - ref_rgb[best_idx].g) +
                          std::abs(q.b - ref_rgb[best_idx].b);
            if (d <= 40) {
                sr += q.r;
                sg += q.g;
                sb += q.b;
                ++sc;
            }
        }
        const int mr = sc > 0 ? sr / sc : ref_rgb[best_idx].r;
        const int mg = sc > 0 ? sg / sc : ref_rgb[best_idx].g;
        const int mb = sc > 0 ? sb / sc : ref_rgb[best_idx].b;
        coherent.reserve(all_raw.size());
        for (const GroundPatternSample& s : all_raw) {
            int r = 0, g = 0, b = 0;
            if (!tile_mean_rgb(s.tile, r, g, b)) continue;
            const int l1 = std::abs(r - mr) + std::abs(g - mg) + std::abs(b - mb);
            const int chroma_diff = std::abs((r - b) - (mr - mb)) + std::abs((r - g) - (mr - mg));
            const int pc = perim_counts.count(s.tile) ? perim_counts[s.tile] : 0;
            if ((l1 <= 55 && chroma_diff <= 24) || (l1 <= 85 && chroma_diff <= 18) ||
                (pc >= 3 && l1 <= 85 && chroma_diff <= 30)) {
                coherent.push_back(s);
            }
        }
        return coherent;
    }

    const LevelFloor& floor_for(int lvl, int rid) {
        const std::int64_t key = (static_cast<std::int64_t>(lvl) << 32) ^ static_cast<std::uint32_t>(rid);
        auto [it, inserted] = level_floors_.try_emplace(key);
        if (!inserted) return it->second;
        LevelFloor& lf = it->second;

        bool allow_black_floor = false;
        const int best_bg = find_room_floor_layer(lvl, rid, &allow_black_floor);
        if (best_bg < 0) return lf;
        lf.bg = best_bg;

        auto in_scope = [&](int ax, int ay) -> bool {
            return rid < 0 || room_id_[static_cast<std::size_t>(ay * w_ + ax)] == rid;
        };
        auto in_doorway_cols = [&](int ax) -> bool {
            for (const DoorwayPocket& dp : doorways_) {
                if (dp.lvl == lvl && ax >= dp.x0 - 1 && ax <= dp.x1 + 1) return true;
            }
            return false;
        };

        std::vector<GroundPatternSample> all_raw, south_rim_raw, perim1_raw, perim2_raw;
        for (int ay = 0; ay < h_; ++ay) {
            for (int ax = 0; ax < w_; ++ax) {
                if (!in_scope(ax, ay)) continue;
                const int idx = ay * w_ + ax;
                const ArtCell& sa = hm_.at(x0_ + ax, y0_ + ay);
                if (sa.kind != ArtCell::Ground || sa.lift != lvl || sa.outside || sa.overhang >= 0 ||
                    sa.prop >= 0 || sa.tree >= 0) {
                    continue;
                }
                if (ctx_.world.walk(x0_ + ax, y0_ + ay) != Walk::Open) continue;
                const WorldCell* wc = ctx_.art[static_cast<std::size_t>(idx)];
                if (!wc || has_over_tile(ax, ay)) continue;
                const std::uint16_t ge = wc->entry[best_bg];
                if (!ge || (!allow_black_floor && tile_is_void_black(ge)) || ctx_.is_animated(ge)) continue;
                bool extra_non_over = false;
                for (const int bg : cand_bgs_) {
                    if (bg != best_bg && wc->entry[bg] != 0 && !tile_is_void_black(wc->entry[bg])) {
                        extra_non_over = true;
                        break;
                    }
                }
                if (extra_non_over) continue;
                ++lf.plain_interior_tiles[ge];
                if (shift_pocket_[static_cast<std::size_t>(idx)]) continue;
                const GroundPatternSample s{x0_ + ax, y0_ + ay, ge, idx};
                all_raw.push_back(s);
                if (ay + 1 < h_ && measured_rim_[static_cast<std::size_t>((ay + 1) * w_ + ax)] == cut_d_ &&
                    !in_doorway_cols(ax)) {
                    south_rim_raw.push_back(s);
                }
                if (dist_rim_[static_cast<std::size_t>(idx)] == 1) {
                    perim1_raw.push_back(s);
                }
                if (dist_rim_[static_cast<std::size_t>(idx)] >= 1 &&
                    dist_rim_[static_cast<std::size_t>(idx)] <= 2) {
                    perim2_raw.push_back(s);
                }
            }
        }
        if (all_raw.empty()) return lf;

        // Exclude central rugs using the straight south-rim band (excluding doorway
        // runners, so side carpets grazing curved walls like 4/13 do not outvote floor).
        const std::vector<GroundPatternSample>& ref_band =
            south_rim_raw.size() >= 4
                ? south_rim_raw
                : (perim1_raw.size() >= 6 ? perim1_raw : (perim2_raw.size() >= 8 ? perim2_raw : all_raw));
        const std::vector<GroundPatternSample> coherent = filter_coherent_floor(all_raw, ref_band);
        const std::vector<GroundPatternSample>& base = coherent.size() >= 8 ? coherent : all_raw;

        struct TileSpan {
            int count = 0;
            int min_x = INT_MAX, max_x = INT_MIN;
            int min_y = INT_MAX, max_y = INT_MIN;
            std::int32_t art = -1;
        };
        std::unordered_map<std::uint16_t, TileSpan> spans;
        for (const GroundPatternSample& s : base) {
            TileSpan& sp = spans[s.tile];
            if (sp.count == 0) sp.art = s.art;
            ++sp.count;
            sp.min_x = std::min(sp.min_x, s.wx);
            sp.max_x = std::max(sp.max_x, s.wx);
            sp.min_y = std::min(sp.min_y, s.wy);
            sp.max_y = std::max(sp.max_y, s.wy);
        }
        const int min_count = std::max(2, static_cast<int>(base.size()) / 40);
        std::vector<GroundPatternSample> filtered;
        filtered.reserve(base.size());
        for (const GroundPatternSample& s : base) {
            const TileSpan& sp = spans[s.tile];
            if (sp.count >= min_count && sp.max_x - sp.min_x >= 2 && sp.max_y - sp.min_y >= 2) {
                filtered.push_back(s);
            }
        }
        const std::vector<GroundPatternSample>& chosen = filtered.size() >= 8 ? filtered : base;
        int best_c = 0;
        std::uint16_t dom_tile = 0;
        std::int32_t dom_art = -1;
        for (const GroundPatternSample& s : chosen) {
            const int c = ++lf.tiles[s.tile];
            if (c > best_c) {
                best_c = c;
                dom_tile = s.tile;
                dom_art = s.art;
            }
        }
        lf.pat.build(chosen, dom_tile, dom_art);
        return lf;
    }

    bool is_non_floor_art(int x, int y, int lvl) {
        if (x < 0 || x >= w_ || y < 0 || y >= h_) return false;
        const LevelFloor& lf = floor_for(lvl, room_at(x, y, lvl));
        if (lf.bg < 0) return false;
        const WorldCell* wc = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
        if (!wc) return false;
        const std::uint16_t e = wc->entry[lf.bg];
        if (e && !tile_is_void_black(e) && lf.tiles.count(e) == 0 &&
            lf.plain_interior_tiles.count(e) != 0) {
            return true;
        }
        for (const int bg : cand_bgs_) {
            if (bg != lf.bg && wc->entry[bg] != 0 && !tile_is_void_black(wc->entry[bg])) return true;
        }
        return false;
    }

    bool is_blocked_feature_rim(const ShiftCell& rs) {
        if (rs.y <= 0 || ctx_.world.walk(x0_ + rs.x, y0_ + rs.y) != Walk::Blocked) return false;
        for (int k = 1; k < cut_d_; ++k) {
            if (rs.y + k >= h_ || ctx_.world.walk(x0_ + rs.x, y0_ + rs.y + k) != Walk::Blocked) return false;
        }
        const LevelFloor& lf = floor_for(rs.lvl, rs.rid);
        if (lf.bg < 0) return false;
        const WorldCell* wc = ctx_.art[static_cast<std::size_t>(rs.y * w_ + rs.x)];
        const WorldCell* above = ctx_.art[static_cast<std::size_t>((rs.y - 1) * w_ + rs.x)];
        if (!wc || !above) return false;
        for (const int bg : cand_bgs_) {
            if (bg == lf.bg) continue;
            if (wc->entry[bg] && !tile_is_void_black(wc->entry[bg]) &&
                above->entry[bg] && !tile_is_void_black(above->entry[bg])) {
                return true;
            }
        }
        for (const int bg : ctx_.light_layers) {
            if (!ctx_.world.ground_light_layer(bg)) continue;
            if (wc->entry[bg] && above->entry[bg]) return true;
        }
        return false;
    }

    void set_floor(int x, int y, int lvl, int rid, bool allow_rug) {
        const int gz = y + lvl;
        if (x < 0 || x >= w_ || gz < 0 || gz >= gh_) return;
        GridCell& g = ctx_.at(x, gz);
        if (g.top > lvl) return;
        const LevelFloor& lf = floor_for(lvl, rid);
        if (lf.bg < 0) return;
        const bool is_mat =
            y >= 0 && y < h_ && mat_attached_[static_cast<std::size_t>(y * w_ + x)] != 0;
        const bool was_out = y >= 0 && y < h_ && hm_.at(x0_ + x, y0_ + y).outside;
        const auto whole_floor = [&](std::size_t i) {
            if (ctx_.ground_replace && i < ctx_.ground_replace->size() && (*ctx_.ground_replace)[i] != 0) return true;
            const std::uint16_t e = ctx_.art[i] ? ctx_.art[i]->entry[ctx_.ground] : std::uint16_t{0};
            return e != 0 && ctx_.opacity(e) == 64 && black_pixels(ctx_, e) == 0;
        };
        if (y >= 0 && y < h_ && hm_.at(x0_ + x, y0_ + y).border && whole_floor(static_cast<std::size_t>(y * w_ + x))) {
            g.top = static_cast<std::int16_t>(lvl);
            g.art = y * w_ + x;
            g.over_art = -1;
            g.fill = false;
            g.hide_over = true;
            g.only_over = false;
            g.uncover_outside = false;
            return;
        }
        if (!is_mat && (has_real_floor_art(x, y, lf, allow_rug || was_out) || (allow_rug && rug_goes_on(x, y, lf)))) {
            g.top = static_cast<std::int16_t>(lvl);
            g.art = y * w_ + x;
            g.over_art = -1;
            g.fill = false;
            g.hide_over = true;
            g.only_over = false;
            g.uncover_outside = was_out;
            return;
        }
        const int art = lf.pat.art_at(x0_ + x, y0_ + y);
        if (art < 0) return;
        g.top = static_cast<std::int16_t>(lvl);
        g.art = art;
        g.over_art = -1;
        g.fill = true;
        g.hide_over = true;
        g.only_over = false;
        g.uncover_outside = false;
    }

    // Measure cutaway depth where walk-open cells continue south under outside void.
    bool measure_cutaway_depth() {
        constexpr int kMinCutaway = 2;
        constexpr int kMaxCutaway = HeightModel::kMaxCutaway;
        int depth_votes[kMaxCutaway + 1]{};
        measured_rim_.assign(static_cast<std::size_t>(n_), 0);
        for (int y = 1; y < h_ - 1; ++y) {
            for (int x = 0; x < w_; ++x) {
                if (!is_measure_south_rim(x, y)) continue;
                if (ctx_.world.walk(x0_ + x, y0_ + y) != Walk::Open ||
                    ctx_.world.walk(x0_ + x, y0_ + y + 1) != Walk::Open) {
                    continue;
                }
                int yy = y + 1;
                while (yy < h_ && yy - y <= kMaxCutaway && hm_.at(x0_ + x, y0_ + yy).outside &&
                       ctx_.world.walk(x0_ + x, y0_ + yy) == Walk::Open) {
                    ++yy;
                }
                const int d = yy - y;
                if (d >= kMinCutaway && d <= kMaxCutaway && yy < h_ &&
                    ctx_.world.walk(x0_ + x, y0_ + yy) == Walk::Blocked) {
                    ++depth_votes[d];
                    measured_rim_[static_cast<std::size_t>(y * w_ + x)] = static_cast<std::uint8_t>(d);
                }
            }
        }
        int best_votes = 0;
        for (int d = kMinCutaway; d <= kMaxCutaway; ++d) {
            if (depth_votes[d] > best_votes) {
                best_votes = depth_votes[d];
                cut_d_ = d;
            }
        }
        return best_votes >= 3 && cut_d_ >= kMinCutaway;
    }

    // Mark stationary vertical E/W perimeter walls, widen multi-tile walls inward,
    // and trim unique corner bottom rows so corners shift intact with the south rim.
    void mark_ew_walls() {
        ew_wall_.assign(static_cast<std::size_t>(n_), 0);
        ew_trimmed_.assign(static_cast<std::size_t>(n_), 0);
        for (int x = 0; x < w_; ++x) {
            for (const int dir : {-1, 1}) {
                for (int y = 0; y < h_;) {
                    const bool blocked_start = is_any_perimeter(x, y) && is_outside(x + dir, y) &&
                                               ctx_.world.walk(x0_ + x, y0_ + y) == Walk::Blocked;
                    // Anchored open side flanks keep hallway side rims (6/4) attached.
                    const bool stood_anchor =
                        y > 0 && (hm_.at(x0_ + x, y0_ + y - 1).stood ||
                                  (y >= 2 && is_flat_rim(x, y - 1) && hm_.at(x0_ + x, y0_ + y - 2).stood));
                    const bool open_flank_start = !blocked_start && stood_anchor && is_ew_open_flank(x, y, dir);
                    if (!blocked_start && !open_flank_start) {
                        ++y;
                        continue;
                    }
                    const bool run_over = has_over_tile(x, y);
                    const int lvl = hm_.at(x0_ + x, y0_ + y).lift;
                    int yb = y;
                    while (yb + 1 < h_ && is_any_perimeter(x, yb + 1) &&
                           has_over_tile(x, yb + 1) == run_over &&
                           hm_.at(x0_ + x, y0_ + yb + 1).lift == lvl &&
                           is_outside(x + dir, yb + 1) &&
                           (ctx_.world.walk(x0_ + x, y0_ + yb + 1) == Walk::Blocked ||
                            (open_flank_start && is_ew_open_flank(x, yb + 1, dir)))) {
                        ++yb;
                    }
                    const int len = yb - y + 1;
                    const bool ends_blocked = ctx_.world.walk(x0_ + x, y0_ + yb) == Walk::Blocked;
                    if (len >= 3 && ends_blocked) {
                        int interior = 0;
                        for (int yy = y; yy <= yb; ++yy) {
                            if (!is_outside(x - dir, yy)) ++interior;
                        }
                        const bool open_floor_above =
                            y > 0 && !hm_.at(x0_ + x, y0_ + y - 1).outside &&
                            !hm_.at(x0_ + x, y0_ + y - 1).stood && !is_any_perimeter(x, y - 1) &&
                            ctx_.world.walk(x0_ + x, y0_ + y - 1) == Walk::Open;
                        if (!open_floor_above && interior >= 2) {
                            for (int yy = y; yy <= yb; ++yy) {
                                ew_wall_[static_cast<std::size_t>(yy * w_ + x)] = 1;
                            }
                            ew_runs_.push_back({x, y, yb, yb, dir, lvl});
                        }
                    }
                    y = yb + 1;
                }
            }
        }
        const std::size_t outer_ew_count = ew_runs_.size();
        for (std::size_t ri = 0; ri < outer_ew_count; ++ri) {
            const EwRun base_run = ew_runs_[ri];
            for (int step = 1; step <= 2; ++step) {
                const int ix = base_run.x - base_run.dir * step;
                if (ix < 0 || ix >= w_) break;
                bool any_added = false;
                for (int y = base_run.ya; y <= base_run.yb;) {
                    const int i = y * w_ + ix;
                    if (ew_wall_[static_cast<std::size_t>(i)] || !is_flat_rim(ix, y) ||
                        hm_.at(x0_ + ix, y0_ + y).lift != base_run.lvl ||
                        ctx_.world.walk(x0_ + ix, y0_ + y) != Walk::Blocked ||
                        !ew_wall_[static_cast<std::size_t>(y * w_ + (ix + base_run.dir))]) {
                        ++y;
                        continue;
                    }
                    int yb = y;
                    while (yb + 1 <= base_run.yb &&
                           !ew_wall_[static_cast<std::size_t>((yb + 1) * w_ + ix)] &&
                           is_flat_rim(ix, yb + 1) &&
                           hm_.at(x0_ + ix, y0_ + yb + 1).lift == base_run.lvl &&
                           ctx_.world.walk(x0_ + ix, y0_ + yb + 1) == Walk::Blocked &&
                           ew_wall_[static_cast<std::size_t>((yb + 1) * w_ + (ix + base_run.dir))]) {
                        ++yb;
                    }
                    if (yb - y + 1 >= 3) {
                        for (int yy = y; yy <= yb; ++yy) {
                            ew_wall_[static_cast<std::size_t>(yy * w_ + ix)] = 1;
                        }
                        ew_runs_.push_back({ix, y, yb, yb, base_run.dir, base_run.lvl});
                        any_added = true;
                    }
                    y = yb + 1;
                }
                if (!any_added) break;
            }
        }
        for (EwRun& run : ew_runs_) {
            std::unordered_map<std::uint16_t, int> tile_cnt;
            int max_cnt = 0;
            for (int yy = run.ya; yy <= run.yb; ++yy) {
                const std::uint16_t e = perim_tile_at(run.x, yy);
                if (e) max_cnt = std::max(max_cnt, ++tile_cnt[e]);
            }
            int stem_op = -1;
            for (const auto& [e, cnt] : tile_cnt) {
                if (cnt >= 2) {
                    const int op = ctx_.tile_rgba ? ctx_.opacity(e) : 64;
                    stem_op = std::max(stem_op, op);
                }
            }
            if (stem_op < 0) continue;
            int trimmed = 0;
            while (trimmed < 4 && run.yb > run.ya + 1) {
                const std::uint16_t e = perim_tile_at(run.x, run.yb);
                const int cnt = e != 0 ? tile_cnt[e] : 0;
                const bool unique_tile = e != 0 && cnt == 1;
                const bool thin_curve = e != 0 && ctx_.tile_rgba && ctx_.opacity(e) + 2 < stem_op;
                // Trim periodic corner posts so they shift once with the south rim.
                const bool rare_cap = e != 0 && max_cnt >= 4 && cnt * 2 <= max_cnt;
                if (!unique_tile && !thin_curve && !rare_cap) break;
                ew_wall_[static_cast<std::size_t>(run.yb * w_ + run.x)] = 0;
                ew_trimmed_[static_cast<std::size_t>(run.yb * w_ + run.x)] = 1;
                --run.yb;
                ++trimmed;
            }
        }
    }

    // Flood connected flat over-walker south cutaway rim cells without jumping
    // diagonally past props/walls or climbing into north walls.
    bool flood_south_rim() {
        shift_rim_.assign(static_cast<std::size_t>(n_), 0);
        std::vector<int> q;
        for (int y = 1; y < h_ - cut_d_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const int i = y * w_ + x;
                if (measured_rim_[static_cast<std::size_t>(i)] == cut_d_ &&
                    !ew_wall_[static_cast<std::size_t>(i)]) {
                    shift_rim_[static_cast<std::size_t>(i)] = 1;
                    q.push_back(i);
                }
            }
        }
        if (q.empty()) return false;

        for (std::size_t head = 0; head < q.size(); ++head) {
            const int i = q[head];
            const int x = i % w_, y = i / w_;
            const int lvl = hm_.at(x0_ + x, y0_ + y).lift;
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    if (dx == 0 && dy == 0) continue;
                    const int nx = x + dx, ny = y + dy;
                    if (nx < 0 || nx >= w_ || ny < 0 || ny >= h_) continue;
                    const int ni = ny * w_ + nx;
                    if (shift_rim_[static_cast<std::size_t>(ni)] || ew_wall_[static_cast<std::size_t>(ni)]) continue;
                    const bool is_trimmed = ew_trimmed_[static_cast<std::size_t>(ni)] != 0;
                    if ((!is_flat_rim(nx, ny) && !is_trimmed) || hm_.at(x0_ + nx, y0_ + ny).lift != lvl) continue;
                    if (dx != 0 && dy != 0) {
                        const ArtCell& oa = hm_.at(x0_ + x + dx, y0_ + y);
                        const ArtCell& ob = hm_.at(x0_ + x, y0_ + y + dy);
                        if (oa.stood || ob.stood) continue;
                        // Allow the outer-rim flood past a corner prop (e.g. 4/37) to
                        // reach a trimmed tail hugging outside void.
                        const bool allow_prop = is_trimmed && (oa.outside || ob.outside);
                        if (!allow_prop && (oa.prop >= 0 || ob.prop >= 0)) continue;
                        const bool ok_bridge =
                            oa.outside || ob.outside ||
                            ((is_flat_rim(x + dx, y) || ew_trimmed_[static_cast<std::size_t>(y * w_ + x + dx)]) &&
                             !ew_wall_[static_cast<std::size_t>(y * w_ + x + dx)]) ||
                            ((is_flat_rim(x, y + dy) || ew_trimmed_[static_cast<std::size_t>((y + dy) * w_ + x)]) &&
                             !ew_wall_[static_cast<std::size_t>((y + dy) * w_ + x)]);
                        if (!ok_bridge) continue;
                    }
                    if (!is_trimmed && ny + 1 < h_ && hm_.at(x0_ + nx, y0_ + ny + 1).prop >= 0 &&
                        !borders_outside_4(nx, ny)) {
                        continue;
                    }
                    const bool is_open = ctx_.world.walk(x0_ + nx, y0_ + ny) == Walk::Open;
                    if (!is_open) {
                        if (!is_trimmed && !outside_south_within(nx, ny, cut_d_ + 2)) continue;
                        if (is_trimmed && !outside_south_within(nx, ny, cut_d_ + 4)) continue;
                    } else {
                        if (!near_outside_2(nx, ny) && !outside_south_within(nx, ny, cut_d_ + 3) &&
                            !outside_horiz_within(nx, ny, 4)) {
                            continue;
                        }
                    }
                    shift_rim_[static_cast<std::size_t>(ni)] = 1;
                    q.push_back(ni);
                }
            }
        }
        // Restore trimmed E/W tail rows that did not join the shifted south rim.
        for (EwRun& run : ew_runs_) {
            while (run.yb < run.orig_yb &&
                   !shift_rim_[static_cast<std::size_t>((run.yb + 1) * w_ + run.x)]) {
                ++run.yb;
                ew_wall_[static_cast<std::size_t>(run.yb * w_ + run.x)] = 1;
                ew_trimmed_[static_cast<std::size_t>(run.yb * w_ + run.x)] = 0;
            }
        }
        return true;
    }

    // Bridge short horizontal gaps along a south rim interrupted by a corner prop
    // or narrow standing pillar.
    void bridge_rim_gaps() {
        prop_rim_bridge_.assign(static_cast<std::size_t>(n_), -1);
        for (int y = 1; y < h_ - cut_d_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const int i = y * w_ + x;
                if (!shift_rim_[static_cast<std::size_t>(i)] || !is_outside(x, y + 1)) continue;
                const int lvl = hm_.at(x0_ + x, y0_ + y).lift;
                for (const int dir : {-1, 1}) {
                    int k = 1;
                    bool any_stood = false;
                    while (k <= 6) {
                        const int px = x + dir * k;
                        if (px < 0 || px >= w_) break;
                        const int pi = y * w_ + px;
                        const ArtCell& pa = hm_.at(x0_ + px, y0_ + y);
                        const bool is_corner_under_ew =
                            y > 0 && is_flat_rim(px, y) && is_outside(px, y + 1) &&
                            ew_wall_[static_cast<std::size_t>((y - 1) * w_ + px)] && pa.lift == lvl;
                        if (shift_rim_[static_cast<std::size_t>(pi)] ||
                            ew_wall_[static_cast<std::size_t>(pi)] || is_corner_under_ew) {
                            break;
                        }
                        if (pa.outside || !is_outside(px, y + cut_d_)) {
                            k = 7;
                            break;
                        }
                        if (pa.stood) {
                            if (pa.base != lvl || !is_outside(px, y + 1) ||
                                ctx_.world.walk(x0_ + px, y0_ + y + 1) != Walk::Open) {
                                k = 7;
                                break;
                            }
                            any_stood = true;
                        } else if (pa.lift != lvl ||
                                   (pa.prop < 0 && ctx_.world.walk(x0_ + px, y0_ + y) != Walk::Blocked)) {
                            k = 7;
                            break;
                        }
                        ++k;
                    }
                    const int span = k - 1;
                    if (span >= 1 && span <= (any_stood ? 2 : 5)) {
                        const int ex = x + dir * k;
                        const bool ex_corner_under_ew =
                            ex >= 0 && ex < w_ && y > 0 && is_flat_rim(ex, y) && is_outside(ex, y + 1) &&
                            ew_wall_[static_cast<std::size_t>((y - 1) * w_ + ex)] &&
                            hm_.at(x0_ + ex, y0_ + y).lift == lvl;
                        if (ex_corner_under_ew) {
                            shift_rim_[static_cast<std::size_t>(y * w_ + ex)] = 1;
                        }
                        if (ex >= 0 && ex < w_ &&
                            (ew_wall_[static_cast<std::size_t>(y * w_ + ex)] ||
                             shift_rim_[static_cast<std::size_t>(y * w_ + ex)]) &&
                            hm_.at(x0_ + ex, y0_ + y).lift == lvl) {
                            const bool i_corner = is_outside(x - 1, y) || is_outside(x + 1, y);
                            const bool ex_shifted = shift_rim_[static_cast<std::size_t>(y * w_ + ex)] != 0;
                            const bool ex_corner = is_outside(ex - 1, y) || is_outside(ex + 1, y);
                            const int anchor_x = (i_corner && ex_shifted && !ex_corner) ? ex : x;
                            const int away_dir = (anchor_x == x) ? -dir : dir;
                            auto straight_rim = [&](int sx) -> bool {
                                return sx >= 0 && sx < w_ &&
                                       shift_rim_[static_cast<std::size_t>(y * w_ + sx)] != 0 &&
                                       !is_outside(sx - 1, y) && !is_outside(sx + 1, y) &&
                                       hm_.at(x0_ + sx, y0_ + y).prop < 0 && !hm_.at(x0_ + sx, y0_ + y).stood;
                            };
                            const int src_a =
                                straight_rim(anchor_x + away_dir) ? (y * w_ + anchor_x + away_dir)
                                                                  : (y * w_ + anchor_x);
                            const int src_b =
                                straight_rim(anchor_x + 2 * away_dir) ? (y * w_ + anchor_x + 2 * away_dir)
                                                                      : src_a;
                            for (int j = 1; j < k; ++j) {
                                const int bx = x + dir * j;
                                const int pi = y * w_ + bx;
                                if (prop_rim_bridge_[static_cast<std::size_t>(pi)] < 0) {
                                    prop_rim_bridge_[static_cast<std::size_t>(pi)] =
                                        ((bx & 1) == 0) ? src_a : src_b;
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // Add vertical L-jog / U-notch perimeter columns connecting shifted rows, and
    // blocked cells enclosed inside a shifted curved band.
    void mark_jog_and_enclosed_rims() {
        for (int x = 0; x < w_; ++x) {
            for (int y = 0; y < h_;) {
                if (!is_any_perimeter(x, y) || ew_wall_[static_cast<std::size_t>(y * w_ + x)]) {
                    ++y;
                    continue;
                }
                const int lvl = hm_.at(x0_ + x, y0_ + y).lift;
                int ye = y;
                while (ye + 1 < h_ && is_any_perimeter(x, ye + 1) &&
                       !ew_wall_[static_cast<std::size_t>((ye + 1) * w_ + x)] &&
                       hm_.at(x0_ + x, y0_ + ye + 1).lift == lvl) {
                    ++ye;
                }
                const bool north_stood = y > 0 && hm_.at(x0_ + x, y0_ + y - 1).stood;
                auto touches_shifted = [&](int yy) {
                    return is_shifted_or_bridge(x, yy) || is_shifted_or_bridge(x - 1, yy) ||
                           is_shifted_or_bridge(x + 1, yy);
                };
                if (!north_stood && ye > y && touches_shifted(y) && touches_shifted(ye)) {
                    for (int yy = y; yy <= ye; ++yy) {
                        shift_rim_[static_cast<std::size_t>(yy * w_ + x)] = 1;
                    }
                }
                y = ye + 1;
            }
        }

        shift_enclosed_.assign(static_cast<std::size_t>(n_), 0);
        for (int y = 1; y < h_ - cut_d_; ++y) {
            for (int x = 1; x < w_ - 1; ++x) {
                const int i = y * w_ + x;
                if (shift_rim_[static_cast<std::size_t>(i)] || ew_wall_[static_cast<std::size_t>(i)]) continue;
                const ArtCell& a = hm_.at(x0_ + x, y0_ + y);
                if (a.outside || a.stood || a.prop >= 0) continue;
                if (ctx_.world.walk(x0_ + x, y0_ + y) != Walk::Blocked) continue;
                if (shift_rim_[static_cast<std::size_t>(y * w_ + x - 1)] &&
                    shift_rim_[static_cast<std::size_t>(y * w_ + x + 1)] &&
                    shift_rim_[static_cast<std::size_t>((y + 1) * w_ + x)] &&
                    hm_.at(x0_ + x - 1, y0_ + y).lift == a.lift &&
                    hm_.at(x0_ + x + 1, y0_ + y).lift == a.lift &&
                    hm_.at(x0_ + x, y0_ + y + 1).lift == a.lift) {
                    shift_enclosed_[static_cast<std::size_t>(i)] = 1;
                }
            }
        }
    }

    // Detect walkable south doorway notches protruding into outside void between
    // shifted jambs above a flat horizontal shifted bottom rim.
    void find_doorway_pockets() {
        shift_pocket_.assign(static_cast<std::size_t>(n_), 0);
        for (int y = 1; y < h_ - cut_d_; ++y) {
            for (int x = 1; x < w_ - 1;) {
                const int i = y * w_ + x;
                const ArtCell& a = hm_.at(x0_ + x, y0_ + y);
                if (a.outside || a.stood || a.prop >= 0 || shift_rim_[static_cast<std::size_t>(i)] ||
                    ew_wall_[static_cast<std::size_t>(i)] ||
                    ctx_.world.walk(x0_ + x, y0_ + y) != Walk::Open) {
                    ++x;
                    continue;
                }
                if (!shift_rim_[static_cast<std::size_t>(y * w_ + x - 1)] ||
                    hm_.at(x0_ + x - 1, y0_ + y).lift != a.lift) {
                    ++x;
                    continue;
                }
                const int lvl = a.lift;
                int xb = x;
                while (xb + 1 < w_ && xb - x < 8) {
                    const int ni = y * w_ + xb + 1;
                    const ArtCell& na = hm_.at(x0_ + xb + 1, y0_ + y);
                    if (na.outside || na.stood || na.prop >= 0 || na.lift != lvl ||
                        shift_rim_[static_cast<std::size_t>(ni)] || ew_wall_[static_cast<std::size_t>(ni)] ||
                        ctx_.world.walk(x0_ + xb + 1, y0_ + y) != Walk::Open) {
                        break;
                    }
                    ++xb;
                }
                const int pw = xb - x + 1;
                if (pw >= 1 && pw <= 8 && xb + 1 < w_ &&
                    shift_rim_[static_cast<std::size_t>(y * w_ + xb + 1)] &&
                    hm_.at(x0_ + xb + 1, y0_ + y).lift == lvl) {
                    int y_bot = -1;
                    bool ok = true;
                    for (int xx = x; xx <= xb && ok; ++xx) {
                        int found = -1;
                        for (int dy = 1; dy <= 3 && y + dy < h_; ++dy) {
                            const int si = (y + dy) * w_ + xx;
                            if (shift_rim_[static_cast<std::size_t>(si)] &&
                                hm_.at(x0_ + xx, y0_ + y + dy).lift == lvl &&
                                is_outside(xx, y + dy + 1)) {
                                found = y + dy;
                                break;
                            }
                            if (hm_.at(x0_ + xx, y0_ + y + dy).outside || hm_.at(x0_ + xx, y0_ + y + dy).stood ||
                                ctx_.world.walk(x0_ + xx, y0_ + y + dy) != Walk::Open) {
                                break;
                            }
                        }
                        if (found < 0 || (y_bot >= 0 && found != y_bot)) {
                            ok = false;
                        } else {
                            y_bot = found;
                        }
                    }
                    if (ok && y_bot > y &&
                        (is_outside(x - 2, y_bot - 1) || is_outside(xb + 2, y_bot - 1))) {
                        const bool is_notch = is_outside(x - 2, y) && is_outside(xb + 2, y);
                        if (is_notch) {
                            for (int xx = x; xx <= xb; ++xx) {
                                shift_pocket_[static_cast<std::size_t>(y * w_ + xx)] = 1;
                            }
                        }
                        bool merged = false;
                        for (DoorwayPocket& dp : doorways_) {
                            if (dp.x0 == x && dp.x1 == xb && dp.y_bot == y_bot && dp.lvl == lvl) {
                                dp.y_top = std::min(dp.y_top, y);
                                if (is_notch) dp.y_notch = std::min(dp.y_notch, y);
                                merged = true;
                                break;
                            }
                        }
                        if (!merged) {
                            doorways_.push_back({x, xb, y, is_notch ? y : y_bot - 1, y_bot, lvl});
                        }
                    }
                }
                x = xb + 1;
            }
        }
    }

    // Partition walkable floor into room components and compute distance to the
    // shifted rim (capped at 4) for perimeter-guided floor sampling.
    void partition_rooms_and_rim_distance() {
        room_id_.assign(static_cast<std::size_t>(n_), -1);
        int next_room = 0;
        std::vector<int> rq;
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const int i = y * w_ + x;
                if (room_id_[static_cast<std::size_t>(i)] >= 0) continue;
                const ArtCell& a = hm_.at(x0_ + x, y0_ + y);
                if (a.outside || a.stood) continue;
                if (ctx_.world.walk(x0_ + x, y0_ + y) != Walk::Open) continue;
                const int rid = next_room++;
                const int lvl = a.lift;
                room_id_[static_cast<std::size_t>(i)] = rid;
                rq.clear();
                rq.push_back(i);
                for (std::size_t head = 0; head < rq.size(); ++head) {
                    const int ci = rq[head];
                    const int cx = ci % w_, cy = ci / w_;
                    const int nb[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
                    for (const auto& p : nb) {
                        const int nx = cx + p[0], ny = cy + p[1];
                        if (nx < 0 || nx >= w_ || ny < 0 || ny >= h_) continue;
                        const int ni = ny * w_ + nx;
                        if (room_id_[static_cast<std::size_t>(ni)] >= 0) continue;
                        const ArtCell& na = hm_.at(x0_ + nx, y0_ + ny);
                        if (na.outside || na.stood || na.lift != lvl) continue;
                        if (ctx_.world.walk(x0_ + nx, y0_ + ny) != Walk::Open) continue;
                        room_id_[static_cast<std::size_t>(ni)] = rid;
                        rq.push_back(ni);
                    }
                }
            }
        }

        dist_rim_.assign(static_cast<std::size_t>(n_), 255);
        std::vector<int> dq;
        for (int i = 0; i < n_; ++i) {
            if (shift_rim_[static_cast<std::size_t>(i)]) {
                dist_rim_[static_cast<std::size_t>(i)] = 0;
                dq.push_back(i);
            }
        }
        for (std::size_t head = 0; head < dq.size(); ++head) {
            const int ci = dq[head];
            const std::uint8_t cd = dist_rim_[static_cast<std::size_t>(ci)];
            if (cd >= 4) continue;
            const int cx = ci % w_, cy = ci / w_;
            const int nb[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
            for (const auto& p : nb) {
                const int nx = cx + p[0], ny = cy + p[1];
                if (nx < 0 || nx >= w_ || ny < 0 || ny >= h_) continue;
                const int ni = ny * w_ + nx;
                if (dist_rim_[static_cast<std::size_t>(ni)] <= cd + 1) continue;
                dist_rim_[static_cast<std::size_t>(ni)] = static_cast<std::uint8_t>(cd + 1);
                dq.push_back(ni);
            }
        }

        cand_bgs_.push_back(ctx_.ground);
        for (const int bg : ctx_.under_layers) cand_bgs_.push_back(bg);
        for (const int bg : ctx_.wall_layers) {
            if ((ctx_.over_mask & (1u << bg)) == 0) cand_bgs_.push_back(bg);
        }
    }

    // Distinguish small welcome mats (shifted intact) from continuous hallway
    // runner carpets (extended straight south across the cutaway gap).
    void classify_doorway_mats_and_runners() {
        mat_attached_.assign(static_cast<std::size_t>(n_), 0);
        for (const DoorwayPocket& dp : doorways_) {
            std::vector<int> seeds;
            bool notch_is_void = true;
            for (int y = dp.y_notch; y < dp.y_bot; ++y) {
                for (int x = dp.x0; x <= dp.x1; ++x) {
                    if (is_non_floor_art(x, y, dp.lvl)) seeds.push_back(y * w_ + x);
                    const LevelFloor& lf = floor_for(dp.lvl, room_at(x, y, dp.lvl));
                    const WorldCell* wc = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
                    if (wc && lf.bg >= 0 && !tile_is_void_black(wc->entry[lf.bg])) {
                        notch_is_void = false;
                    }
                }
            }
            if (seeds.empty() && notch_is_void && dp.y_top < dp.y_notch) {
                for (int x = dp.x0; x <= dp.x1; ++x) {
                    if (is_non_floor_art(x, dp.y_top, dp.lvl)) {
                        seeds.push_back(dp.y_top * w_ + x);
                    }
                }
            }
            if (seeds.empty()) continue;

            const int x_lo = std::max(0, dp.x0 - 3);
            const int x_hi = std::min(w_ - 1, dp.x1 + 3);
            const int y_lo = std::max(0, dp.y_bot - 4);
            const int y_hi = std::min(h_ - 1, dp.y_bot - 1);
            std::vector<std::uint8_t> visited(static_cast<std::size_t>(n_), 0);
            std::vector<int> comp;
            bool escaped = false;
            for (const int si : seeds) {
                if (visited[static_cast<std::size_t>(si)]) continue;
                visited[static_cast<std::size_t>(si)] = 1;
                comp.push_back(si);
            }
            for (std::size_t head = 0; head < comp.size() && !escaped; ++head) {
                const int ci = comp[head];
                const int cx = ci % w_, cy = ci / w_;
                const int nb[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
                for (const auto& p : nb) {
                    const int nx = cx + p[0], ny = cy + p[1];
                    if (nx < 0 || nx >= w_ || ny < 0 || ny >= h_) continue;
                    const int ni = ny * w_ + nx;
                    if (visited[static_cast<std::size_t>(ni)] || ew_wall_[static_cast<std::size_t>(ni)]) {
                        continue;
                    }
                    const ArtCell& na = hm_.at(x0_ + nx, y0_ + ny);
                    if (na.outside || na.stood || na.prop >= 0 || na.lift != dp.lvl) continue;
                    if (ctx_.world.walk(x0_ + nx, y0_ + ny) != Walk::Open) continue;
                    if (!is_non_floor_art(nx, ny, dp.lvl)) continue;
                    if (nx < x_lo || nx > x_hi || ny < y_lo || ny > y_hi) {
                        escaped = true;
                        break;
                    }
                    visited[static_cast<std::size_t>(ni)] = 1;
                    comp.push_back(ni);
                }
            }
            if (escaped) {
                int rx0 = dp.x0, rx1 = dp.x1;
                auto has_runner_col = [&](int cx) {
                    return cx >= 0 && cx < w_ && dp.y_top >= 2 &&
                           !has_over_tile(cx, dp.y_top - 1) && !has_over_tile(cx, dp.y_top - 2) &&
                           is_non_floor_art(cx, dp.y_top - 1, dp.lvl) &&
                           is_non_floor_art(cx, dp.y_top - 2, dp.lvl);
                };
                // A runner wider than the doorway keeps up to 2 border columns under
                // the jambs and flanking stripes.
                constexpr int kRunnerBorder = 2;
                while (rx0 > dp.x0 - kRunnerBorder && has_runner_col(rx0 - 1)) --rx0;
                while (rx1 < dp.x1 + kRunnerBorder && has_runner_col(rx1 + 1)) ++rx1;
                RunnerDoorway rd{rx0, rx1, dp.y_top, dp.y_notch, dp.y_bot, dp.lvl, {}, {}};
                rd.src_even.assign(static_cast<std::size_t>(rx1 - rx0 + 1), -1);
                rd.src_odd.assign(static_cast<std::size_t>(rx1 - rx0 + 1), -1);
                int ok_cols = 0;
                for (int cx = rx0; cx <= rx1; ++cx) {
                    int ev = -1, od = -1;
                    for (int sy = dp.y_top - 1; sy >= std::max(0, dp.y_top - 6); --sy) {
                        if (has_over_tile(cx, sy) || !is_non_floor_art(cx, sy, dp.lvl)) continue;
                        if (((y0_ + sy) & 1) == 0 && ev < 0) ev = sy * w_ + cx;
                        if (((y0_ + sy) & 1) != 0 && od < 0) od = sy * w_ + cx;
                        if (ev >= 0 && od >= 0) break;
                    }
                    if (ev < 0) ev = od;
                    if (od < 0) od = ev;
                    rd.src_even[static_cast<std::size_t>(cx - rx0)] = ev;
                    rd.src_odd[static_cast<std::size_t>(cx - rx0)] = od;
                    if (ev >= 0) ++ok_cols;
                }
                if (ok_cols >= dp.x1 - dp.x0 + 1) runner_doorways_.push_back(std::move(rd));
                continue;
            }
            for (const int ci : comp) {
                mat_attached_[static_cast<std::size_t>(ci)] = 1;
                if (!shift_rim_[static_cast<std::size_t>(ci)]) {
                    shift_pocket_[static_cast<std::size_t>(ci)] = 1;
                }
            }
        }
    }

    bool collect_shifted_cells() {
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const std::size_t idx = static_cast<std::size_t>(y * w_ + x);
                const int lvl = hm_.at(x0_ + x, y0_ + y).lift;
                if (shift_rim_[idx]) shifted_.push_back({x, y, lvl, room_at(x, y, lvl)});
                if (shift_pocket_[idx]) pockets_.push_back({x, y, lvl, room_at(x, y, lvl)});
                if (shift_enclosed_[idx]) enclosed_.push_back({x, y, lvl, room_at(x, y, lvl)});
            }
        }
        if (shifted_.empty()) return false;

        keep_attachment_.assign(static_cast<std::size_t>(n_), 0);
        for (const ShiftCell& rs : shifted_) {
            if (rs.y > 0 && hm_.at(x0_ + rs.x, y0_ + rs.y - 1).stood &&
                (is_outside(rs.x - 1, rs.y) || is_outside(rs.x + 1, rs.y))) {
                keep_attachment_[static_cast<std::size_t>(rs.y * w_ + rs.x)] = 1;
                for (const int dx : {-1, 1}) {
                    const int nx = rs.x + dx;
                    if (nx >= 0 && nx < w_ && shift_rim_[static_cast<std::size_t>(rs.y * w_ + nx)] &&
                        hm_.at(x0_ + nx, y0_ + rs.y - 1).stood) {
                        keep_attachment_[static_cast<std::size_t>(rs.y * w_ + nx)] = 1;
                    }
                }
            }
        }
        return true;
    }

    // Uncover shifted rims, doorway pockets, runner carpets, enclosed cells,
    // and cutaway rows between the old and shifted rims.
    void uncover_cutaway_floor() {
        for (const ShiftCell& rs : shifted_) {
            if (keep_attachment_[static_cast<std::size_t>(rs.y * w_ + rs.x)]) continue;
            if (is_blocked_feature_rim(rs)) {
                for (int k = 0; k < cut_d_; ++k) {
                    const int yy = rs.y + k;
                    const int gz = yy + rs.lvl;
                    if (yy >= h_ || gz < 0 || gz >= gh_) break;
                    if (k > 0 && !hm_.at(x0_ + rs.x, y0_ + yy).outside &&
                        !shift_rim_[static_cast<std::size_t>(yy * w_ + rs.x)]) {
                        continue;
                    }
                    GridCell& g = ctx_.at(rs.x, gz);
                    if (g.top > rs.lvl) continue;
                    const int src_y = (k == 0) ? rs.y : ((k & 1) ? rs.y - 1 : std::max(0, rs.y - 2));
                    g.top = static_cast<std::int16_t>(rs.lvl);
                    g.art = src_y * w_ + rs.x;
                    g.over_art = -1;
                    g.light_art = -1;
                    g.fill = false;
                    g.hide_over = true;
                    g.only_over = false;
                    g.uncover_outside = false;
                }
                continue;
            }
            set_floor(rs.x, rs.y, rs.lvl, rs.rid, true);
            for (int k = 1; k < cut_d_; ++k) {
                const int yy = rs.y + k;
                if (yy >= h_) break;
                if (hm_.at(x0_ + rs.x, y0_ + yy).outside ||
                    shift_rim_[static_cast<std::size_t>(yy * w_ + rs.x)]) {
                    set_floor(rs.x, yy, rs.lvl, rs.rid, false);
                }
            }
        }
        for (const ShiftCell& pk : pockets_) {
            set_floor(pk.x, pk.y, pk.lvl, pk.rid, false);
            for (int k = 1; k < cut_d_; ++k) {
                const int yy = pk.y + k;
                if (yy >= h_) break;
                if (hm_.at(x0_ + pk.x, y0_ + yy).outside ||
                    shift_rim_[static_cast<std::size_t>(yy * w_ + pk.x)] ||
                    shift_pocket_[static_cast<std::size_t>(yy * w_ + pk.x)]) {
                    set_floor(pk.x, yy, pk.lvl, pk.rid, false);
                }
            }
        }
        for (const RunnerDoorway& rd : runner_doorways_) {
            for (int y = rd.y_top; y < rd.y_notch + cut_d_; ++y) {
                const int gz = y + rd.lvl;
                if (y < 0 || y >= h_ || gz < 0 || gz >= gh_) continue;
                for (int x = rd.x0; x <= rd.x1; ++x) {
                    const int art = ((y0_ + y) & 1) == 0 ? rd.src_even[static_cast<std::size_t>(x - rd.x0)]
                                                         : rd.src_odd[static_cast<std::size_t>(x - rd.x0)];
                    if (art < 0) continue;
                    GridCell& g = ctx_.at(x, gz);
                    if (g.top > rd.lvl) continue;
                    g.top = static_cast<std::int16_t>(rd.lvl);
                    g.art = art;
                    g.over_art = -1;
                    g.fill = false;
                    g.hide_over = true;
                    g.only_over = false;
                    g.uncover_outside = false;
                }
            }
        }
        for (const ShiftCell& en : enclosed_) {
            set_floor(en.x, en.y, en.lvl, en.rid, false);
        }
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                if (prop_rim_bridge_[static_cast<std::size_t>(y * w_ + x)] < 0) continue;
                const ArtCell& ba = hm_.at(x0_ + x, y0_ + y);
                const int lvl = ba.stood ? ba.base : ba.lift;
                const int rid = room_at(x, y, lvl);
                if (!ba.stood) {
                    set_floor(x, y, lvl, rid, false);
                }
                for (int k = 1; k < cut_d_; ++k) {
                    const int yy = y + k;
                    if (yy >= h_) break;
                    const ArtCell& ka = hm_.at(x0_ + x, y0_ + yy);
                    if (ka.outside || (!ba.stood && ka.prop >= 0)) {
                        set_floor(x, yy, lvl, rid, false);
                    }
                }
            }
        }
    }

    // Place shifted doorway pockets, enclosed curve cells, and thin curve outlines
    // shared with furniture onto the destination floor.
    void place_shifted_pockets_and_outlines() {
        for (const ShiftCell& pk : pockets_) {
            const int gz = pk.y + cut_d_ + pk.lvl;
            if (gz < 0 || gz >= gh_) continue;
            GridCell& g = ctx_.at(pk.x, gz);
            if (g.top > pk.lvl) continue;
            g.top = static_cast<std::int16_t>(pk.lvl);
            g.art = pk.y * w_ + pk.x;
            g.over_art = -1;
            g.fill = false;
            g.hide_over = false;
            g.only_over = false;
            g.uncover_outside = false;
        }
        for (const ShiftCell& en : enclosed_) {
            const int gz = en.y + cut_d_ + en.lvl;
            if (gz < 0 || gz >= gh_) continue;
            GridCell& g = ctx_.at(en.x, gz);
            if (g.top > en.lvl) continue;
            g.top = static_cast<std::int16_t>(en.lvl);
            g.art = en.y * w_ + en.x;
            g.over_art = -1;
            g.fill = false;
            g.hide_over = false;
            g.only_over = false;
            g.uncover_outside = false;
        }
        for (const ShiftCell& rs : shifted_) {
            for (const int d : {-1, 0, 1}) {
                const int x = rs.x + d, y = rs.y - 1;
                const int gz = y + cut_d_ + rs.lvl;
                if (x < 0 || x >= w_ || y < 0 || gz < 0 || gz >= gh_ ||
                    shift_rim_[static_cast<std::size_t>(y * w_ + x)] || !thin_outline(x, y)) {
                    continue;
                }
                const ArtCell& a = hm_.at(x0_ + x, y0_ + y);
                if (a.stood || a.outside || a.lift != rs.lvl) continue;
                GridCell& g = ctx_.at(x, gz);
                if (g.top == rs.lvl && g.art >= 0 && !g.only_over && g.hide_over) {
                    g.over_art = y * w_ + x;
                }
            }
        }
    }

    // Place shifted south rim cells, bridged prop rim spans, and curved-rim
    // attachments under standing north walls.
    void place_shifted_rim_and_bridges() {
        // Layer over-walker rims on phase-aligned floor via g.over_art when the
        // original cell sat over real floor, avoiding black triangles or duplicated rugs.
        for (const ShiftCell& rs : shifted_) {
            if (keep_attachment_[static_cast<std::size_t>(rs.y * w_ + rs.x)] &&
                is_outside(rs.x, rs.y + 1)) {
                continue;
            }
            const int dy_dst = rs.y + cut_d_;
            const int gz = dy_dst + rs.lvl;
            if (gz < 0 || gz >= gh_) continue;
            GridCell& g = ctx_.at(rs.x, gz);
            if (g.top > rs.lvl) continue;
            const int rim_idx = rs.y * w_ + rs.x;
            const WorldCell* wc = ctx_.art[static_cast<std::size_t>(rim_idx)];
            const LevelFloor& lf = floor_for(rs.lvl, rs.rid);
            const bool is_mat = mat_attached_[static_cast<std::size_t>(rim_idx)] != 0;
            const bool feat_rim = is_blocked_feature_rim(rs);
            const int r_art = runner_art_for(rs.x, dy_dst, rs.lvl);
            const bool keep_own_backing =
                !wc || lf.bg < 0 || is_mat || feat_rim ||
                (has_extra_non_over(wc, lf.bg) && !thin_outline(rs.x, rs.y) && !hm_.at(x0_ + rs.x, y0_ + rs.y).border) ||
                tile_is_void_black(wc->entry[lf.bg]) ||
                (lf.plain_interior_tiles.count(wc->entry[lf.bg]) == 0 && !on_carpet(rs.x, rs.y, lf));
            if (keep_own_backing) {
                g.top = static_cast<std::int16_t>(rs.lvl);
                g.art = rim_idx;
                g.over_art = -1;
                g.light_art = feat_rim ? -2 : -1;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                g.uncover_outside = false;
            } else if (r_art >= 0) {
                g.top = static_cast<std::int16_t>(rs.lvl);
                g.art = r_art;
                g.over_art = rim_idx;
                g.light_art = -1;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                g.uncover_outside = false;
            } else if (dy_dst >= 0 && dy_dst < h_ && has_real_floor_art(rs.x, dy_dst, lf, true)) {
                g.top = static_cast<std::int16_t>(rs.lvl);
                g.art = dy_dst * w_ + rs.x;
                g.over_art = rim_idx;
                g.light_art = -1;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                g.uncover_outside = hm_.at(x0_ + rs.x, y0_ + dy_dst).outside;
            } else {
                const int fl_art = lf.pat.art_at(x0_ + rs.x, y0_ + dy_dst);
                g.top = static_cast<std::int16_t>(rs.lvl);
                g.art = fl_art >= 0 ? fl_art : rim_idx;
                g.over_art = fl_art >= 0 ? rim_idx : -1;
                g.light_art = -1;
                g.fill = fl_art >= 0;
                g.hide_over = false;
                g.only_over = false;
                g.uncover_outside = false;
            }
        }
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const int src = prop_rim_bridge_[static_cast<std::size_t>(y * w_ + x)];
                if (src < 0) continue;
                const ArtCell& ba = hm_.at(x0_ + x, y0_ + y);
                const int lvl = ba.stood ? ba.base : ba.lift;
                const int gz = y + cut_d_ + lvl;
                if (gz < 0 || gz >= gh_) continue;
                GridCell& g = ctx_.at(x, gz);
                if (g.top > lvl) continue;
                g.top = static_cast<std::int16_t>(lvl);
                g.art = src;
                g.over_art = -1;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                g.uncover_outside = false;
            }
        }
        for (const ShiftCell& rs : shifted_) {
            if (!keep_attachment_[static_cast<std::size_t>(rs.y * w_ + rs.x)]) continue;
            const int span = is_outside(rs.x, rs.y + 1) ? 1 : cut_d_;
            for (int k = 0; k < span; ++k) {
                const int gz = rs.y + k + rs.lvl;
                if (gz < 0 || gz >= gh_) continue;
                GridCell& g = ctx_.at(rs.x, gz);
                if (g.top > rs.lvl) continue;
                g.top = static_cast<std::int16_t>(rs.lvl);
                g.art = rs.y * w_ + rs.x;
                g.over_art = -1;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                g.uncover_outside = false;
            }
        }
    }

    // Extend stationary vertical E/W walls south by cut_d_ to meet the shifted rim.
    void extend_ew_walls() {
        for (const EwRun& run : ew_runs_) {
            const bool has_tail = run.yb < run.orig_yb;
            const bool tail_shifted =
                has_tail && run.yb + 1 < h_ &&
                shift_rim_[static_cast<std::size_t>((run.yb + 1) * w_ + run.x)] != 0;
            const bool beside_shifted =
                is_outside(run.x, run.orig_yb + 1) &&
                ((run.x > 0 && is_shifted_or_bridge(run.x - 1, run.orig_yb) &&
                  hm_.at(x0_ + run.x - 1, y0_ + run.orig_yb).lift == run.lvl) ||
                 (run.x + 1 < w_ && is_shifted_or_bridge(run.x + 1, run.orig_yb) &&
                  hm_.at(x0_ + run.x + 1, y0_ + run.orig_yb).lift == run.lvl) ||
                 (run.x - run.dir >= 0 && run.x - run.dir < w_ &&
                  (ew_wall_[static_cast<std::size_t>(run.orig_yb * w_ + (run.x - run.dir))] ||
                   ew_trimmed_[static_cast<std::size_t>(run.orig_yb * w_ + (run.x - run.dir))]) &&
                  is_outside(run.x - run.dir, run.orig_yb + 1) &&
                  run.x - 2 * run.dir >= 0 && run.x - 2 * run.dir < w_ &&
                  is_shifted_or_bridge(run.x - 2 * run.dir, run.orig_yb) &&
                  hm_.at(x0_ + run.x - 2 * run.dir, y0_ + run.orig_yb).lift == run.lvl));
            const bool above_shifted =
                run.yb + 1 < h_ && shift_rim_[static_cast<std::size_t>((run.yb + 1) * w_ + run.x)] &&
                hm_.at(x0_ + run.x, y0_ + run.yb + 1).lift == run.lvl;
            if (!tail_shifted && !beside_shifted && !above_shifted) continue;

            // Sample the mode even/odd stem tile so a window or post at run.yb does not repeat.
            auto best_stem_row = [&](int parity) -> int {
                std::unordered_map<std::uint16_t, int> cnt;
                for (int yy = run.ya; yy <= run.yb; ++yy) {
                    if ((yy & 1) != parity) continue;
                    const std::uint16_t e = perim_tile_at(run.x, yy);
                    if (e) ++cnt[e];
                }
                int best_y = ((run.yb & 1) == parity) ? run.yb : std::max(run.ya, run.yb - 1);
                int best_c = -1;
                for (int yy = run.yb; yy >= run.ya; --yy) {
                    if ((yy & 1) != parity) continue;
                    const std::uint16_t e = perim_tile_at(run.x, yy);
                    const int c = e ? cnt[e] : 0;
                    if (c > best_c) {
                        best_c = c;
                        best_y = yy;
                    }
                }
                return best_y;
            };
            const int stem_even = best_stem_row(0);
            const int stem_odd = best_stem_row(1);
            // A ground-painted side can begin turning one pixel into the adjacent
            // floor tile before the first over-layer arc tile.
            if (tail_shifted && !has_over_tile(run.x, run.yb)) {
                const int ix = run.x - run.dir;
                const int y = run.yb + 1;
                const int gz = y + run.lvl;
                if (ix >= 0 && ix < w_ && y > 0 && y + 1 < h_ && gz >= 0 && gz + cut_d_ < gh_ &&
                    !has_over_tile(ix, y) && shift_rim_[static_cast<std::size_t>((y + 1) * w_ + ix)] &&
                    ctx_.at(ix, gz).top == run.lvl && ctx_.at(ix, gz + cut_d_).top == run.lvl) {
                    const int rid = room_at(ix, y, run.lvl);
                    const LevelFloor& lf = floor_for(run.lvl, rid);
                    const WorldCell* c = ctx_.art[static_cast<std::size_t>(y * w_ + ix)];
                    if (c && lf.bg >= 0 && !lf.tiles.count(c->entry[lf.bg]) &&
                        !hm_.at(x0_ + ix, y0_ + y).stood && hm_.at(x0_ + ix, y0_ + y).prop < 0) {
                        set_floor(ix, y, run.lvl, rid, false);
                        auto& dst = ctx_.at(ix, gz + cut_d_);
                        dst.art = y * w_ + ix;
                        dst.hide_over = false;
                        dst.fill = false;
                    }
                }
            }
            if (tail_shifted) {
                for (int k = 1; k <= cut_d_; ++k) {
                    const int yy = run.yb + k;
                    const int gz = yy + run.lvl;
                    if (gz < 0 || gz >= gh_) continue;
                    GridCell& g = ctx_.at(run.x, gz);
                    if (g.top > run.lvl) continue;
                    const int src_y = ((yy & 1) == 0) ? stem_even : stem_odd;
                    g.top = static_cast<std::int16_t>(run.lvl);
                    g.art = src_y * w_ + run.x;
                    g.over_art = -1;
                    g.light_art = -1;
                    g.fill = false;
                    g.hide_over = false;
                    g.only_over = false;
                    g.uncover_outside = false;
                }
            } else {
                for (int k = 0; k < cut_d_; ++k) {
                    const int yy = run.yb + k;
                    const int gz = yy + run.lvl;
                    if (gz < 0 || gz >= gh_) continue;
                    GridCell& g = ctx_.at(run.x, gz);
                    if (g.top > run.lvl) continue;
                    const int src_y = ((yy & 1) == 0) ? stem_even : stem_odd;
                    g.top = static_cast<std::int16_t>(run.lvl);
                    g.art = src_y * w_ + run.x;
                    g.over_art = -1;
                    g.light_art = -1;
                    g.fill = false;
                    g.hide_over = false;
                    g.only_over = false;
                    g.uncover_outside = false;
                }
                const int gz_end = run.yb + cut_d_ + run.lvl;
                if (gz_end >= 0 && gz_end < gh_) {
                    GridCell& g = ctx_.at(run.x, gz_end);
                    if (g.top <= run.lvl) {
                        g.top = static_cast<std::int16_t>(run.lvl);
                        g.art = run.yb * w_ + run.x;
                        g.over_art = -1;
                        g.light_art = -1;
                        g.fill = false;
                        g.hide_over = false;
                        g.only_over = false;
                        g.uncover_outside = false;
                    }
                }
            }
        }
    }

    // Extend a standing wall across one blocked fringe column beside a wall-mounted
    // prop where the top of a shifted arc lands, meeting the rim over clean floor.
    void extend_prop_wall_fringes() {
        for (const ShiftCell& rs : shifted_) {
            if (rs.y < 1 || rs.y + cut_d_ >= h_ ||
                !in_prop_clear_wall(hm_.prop_clears(), x0_ + rs.x, y0_ + rs.y)) {
                continue;
            }
            const int foot = rs.y + rs.lvl;
            if (foot < 0 || foot + cut_d_ >= gh_) continue;
            for (const int d : {-1, 1}) {
                const int nx = rs.x + d;
                if (nx < 0 || nx >= w_) continue;
                const ArtCell& a = hm_.at(x0_ + nx, y0_ + rs.y);
                if (!a.stood || a.card || a.face_bottom != y0_ + rs.y ||
                    ctx_.at(nx, foot).top < rs.lvl + 4 || ctx_.at(rs.x, foot).top > rs.lvl ||
                    ctx_.world.walk(x0_ + rs.x, y0_ + rs.y) != Walk::Blocked) {
                    continue;
                }
                const LevelFloor& lf = floor_for(rs.lvl, rs.rid);
                const int floor = lf.pat.art_at(x0_ + rs.x, y0_ + rs.y + cut_d_);
                if (floor < 0) continue;
                GridCell& dst = ctx_.at(rs.x, foot);
                dst = ctx_.at(nx, foot);
                for (int lv = rs.lvl; lv < dst.top; ++lv) {
                    const auto f = ctx_.faces.find(face_key(nx, foot, lv));
                    if (f != ctx_.faces.end()) {
                        const int source = f->second;
                        ctx_.faces[face_key(rs.x, foot, lv)] = source;
                    }
                }
                GridCell& rim = ctx_.at(rs.x, foot + cut_d_);
                rim.art = floor;
                rim.over_art = rs.y * w_ + rs.x;
                rim.fill = true;
                rim.hide_over = false;
            }
        }
    }

    // Shift or stretch non-ground indoor lighting/shadow layers (e.g. 2/49 floor
    // shadows, concentric room glows) down to the shifted south boundary.
    void shift_indoor_light_layers() {
        std::vector<int> non_ground_lights;
        for (const int bg : ctx_.light_layers) {
            if (!ctx_.world.ground_light_layer(bg)) non_ground_lights.push_back(bg);
        }
        if (non_ground_lights.empty()) return;

        auto light_entry = [&](int x, int y) -> std::uint16_t {
            if (x < 0 || x >= w_ || y < 0 || y >= h_) return 0;
            const WorldCell* wc = ctx_.art[static_cast<std::size_t>(y * w_ + x)];
            if (!wc) return 0;
            for (const int bg : non_ground_lights) {
                if (wc->entry[bg] != 0) return wc->entry[bg];
            }
            return 0;
        };
        auto has_vis_light = [&](int x, int y) -> bool {
            const std::uint16_t e = light_entry(x, y);
            return e != 0 && !tile_is_void_black(e);
        };

        int lit_rim_cols = 0;
        std::vector<int> col_y_bot(static_cast<std::size_t>(w_), -1);
        std::vector<int> col_lvl(static_cast<std::size_t>(w_), 0);
        for (const ShiftCell& rs : shifted_) {
            if (rs.y > col_y_bot[static_cast<std::size_t>(rs.x)]) {
                col_y_bot[static_cast<std::size_t>(rs.x)] = rs.y;
                col_lvl[static_cast<std::size_t>(rs.x)] = rs.lvl;
            }
        }
        for (const ShiftCell& pk : pockets_) {
            if (pk.y > col_y_bot[static_cast<std::size_t>(pk.x)]) {
                col_y_bot[static_cast<std::size_t>(pk.x)] = pk.y;
                col_lvl[static_cast<std::size_t>(pk.x)] = pk.lvl;
            }
        }
        for (int x = 0; x < w_; ++x) {
            const int yb = col_y_bot[static_cast<std::size_t>(x)];
            if (yb < 2) continue;
            if ((has_vis_light(x, yb) || has_vis_light(x, yb - 1)) &&
                !has_vis_light(x, std::min(h_ - 1, yb + cut_d_))) {
                ++lit_rim_cols;
            }
        }
        if (lit_rim_cols < 4) return;

        for (int x = 0; x < w_; ++x) {
            const int yb = col_y_bot[static_cast<std::size_t>(x)];
            if (yb < 2) continue;
            const int lvl = col_lvl[static_cast<std::size_t>(x)];
            int y_vis = -1;
            for (int yy = yb; yy >= std::max(1, yb - 4); --yy) {
                if (yy < yb && hm_.at(x0_ + x, y0_ + yy).stood) break;
                if (has_vis_light(x, yy)) {
                    y_vis = yy;
                    break;
                }
            }
            if (y_vis < 0) continue;
            // On protruding doorway jambs (e.g. 2/49), bg0 turns solid black while
            // room light ends at the south wall: anchor at y_vis + 1 so jamb floor stays lit.
            const int yb_eff =
                (y_vis < yb - 1 && shift_rim_[static_cast<std::size_t>((y_vis + 1) * w_ + x)])
                    ? (y_vis + 1)
                    : yb;
            int y_top = yb_eff - 1;
            bool hit_repeat = false;
            while (y_top > 0 && yb_eff - y_top < 8) {
                const ArtCell& a_cur = hm_.at(x0_ + x, y0_ + y_top);
                const ArtCell& a_prev = hm_.at(x0_ + x, y0_ + y_top - 1);
                if (a_cur.outside || a_cur.stood || a_cur.lift != lvl) {
                    ++y_top;
                    break;
                }
                if (!a_prev.outside && !a_prev.stood && a_prev.lift == lvl &&
                    light_entry(x, y_top) == light_entry(x, y_top - 1) &&
                    has_vis_light(x, y_top)) {
                    hit_repeat = true;
                    break;
                }
                --y_top;
            }
            while (y_top < yb_eff &&
                   (hm_.at(x0_ + x, y0_ + y_top).outside || hm_.at(x0_ + x, y0_ + y_top).stood ||
                    hm_.at(x0_ + x, y0_ + y_top).lift != lvl)) {
                ++y_top;
            }
            if (hit_repeat && y_top < yb_eff) {
                // Shift the south-wall shadow gradient rigidly and repeat y_top across the gap.
                for (int y = yb_eff; y >= y_top; --y) {
                    const int gz = y + cut_d_ + lvl;
                    if (gz < 0 || gz >= gh_) continue;
                    GridCell& g = ctx_.at(x, gz);
                    if (g.top == lvl && g.light_art != -2) g.light_art = y * w_ + x;
                }
                for (int y = y_top; y < y_top + cut_d_; ++y) {
                    const int gz = y + lvl;
                    if (gz < 0 || gz >= gh_) continue;
                    GridCell& g = ctx_.at(x, gz);
                    if (g.top == lvl && g.light_art != -2) g.light_art = y_top * w_ + x;
                }
            } else {
                // Keep the outermost 2 rim rows rigid and stretch radial floor glow across the gap.
                const int rim_keep = std::min(2, yb_eff - y_top + 1);
                for (int k = 0; k < rim_keep; ++k) {
                    const int sy = yb_eff - k;
                    const int gz = sy + cut_d_ + lvl;
                    if (gz < 0 || gz >= gh_) continue;
                    GridCell& g = ctx_.at(x, gz);
                    if (g.top == lvl && g.light_art != -2) g.light_art = sy * w_ + x;
                }
                const int src_hi = yb_eff - rim_keep;
                const int dst_hi = src_hi + cut_d_;
                if (src_hi >= y_top && dst_hi >= y_top) {
                    const int src_span = std::max(0, src_hi - y_top);
                    const int dst_span = std::max(1, dst_hi - y_top);
                    for (int dy = y_top; dy <= dst_hi; ++dy) {
                        const int gz = dy + lvl;
                        if (gz < 0 || gz >= gh_) continue;
                        GridCell& g = ctx_.at(x, gz);
                        if (g.top != lvl || g.light_art == -2) continue;
                        const int sy = y_top + (dy - y_top) * src_span / dst_span;
                        g.light_art = sy * w_ + x;
                    }
                }
            }
        }
    }

    // Seat foreground props anchored on the old south rim onto their blocked cells
    // flush with the shifted rim.
    void shift_rim_props() {
        ctx_.out->prop_shift_z.assign(hm_.prop_clears().size(), 0);
        for (std::size_t pi = 0; pi < hm_.prop_clears().size(); ++pi) {
            const PropClear& pc = hm_.prop_clears()[pi];
            const int px0 = std::max(0, pc.x0 - x0_);
            const int px1 = std::min(w_ - 1, pc.x1 - x0_);
            const int py1 = pc.y1 - y0_;
            if (px0 > px1 || py1 < 0 || py1 + cut_d_ >= h_) continue;
            int rim_y = -1;
            for (int dy = 0; dy <= 1 && rim_y < 0; ++dy) {
                const int cy = py1 + dy;
                if (cy < 0 || cy >= h_) continue;
                for (int cx = px0; cx <= px1; ++cx) {
                    if (is_shifted_or_bridge(cx, cy)) {
                        rim_y = cy;
                        break;
                    }
                }
            }
            if (rim_y < 0 || rim_y + cut_d_ >= h_) continue;
            int blocked_south = 0;
            for (int cx = px0; cx <= px1; ++cx) {
                if (hm_.at(x0_ + cx, y0_ + rim_y + 1).outside &&
                    ctx_.world.walk(x0_ + cx, y0_ + rim_y + 1) == Walk::Blocked) {
                    ++blocked_south;
                }
            }
            if (blocked_south >= 2) {
                ctx_.out->prop_shift_z[pi] = static_cast<std::int8_t>(cut_d_);
            }
        }
    }
};

}  // namespace

// In 2D oblique rooms, a cutaway south wall projects north over the southernmost
// walkable rows; shift that rim to the walk boundary and uncover the floor behind it.
// Caves are skipped because irregular floor stones mimic cutaway rims.
void extend_indoor_south_cutaway(TerrainBuildCtx& ctx) {
    if (!ctx.hm.indoors() || !ctx.world.has_walk() || ctx.over_mask == 0 || is_cave(ctx)) return;
    CutawayState s(ctx);
    if (!s.measure_cutaway_depth()) return;
    s.mark_ew_walls();
    if (!s.flood_south_rim()) return;
    s.bridge_rim_gaps();
    s.mark_jog_and_enclosed_rims();
    s.find_doorway_pockets();
    s.partition_rooms_and_rim_distance();
    s.classify_doorway_mats_and_runners();
    if (!s.collect_shifted_cells()) return;
    s.uncover_cutaway_floor();
    s.place_shifted_pockets_and_outlines();
    s.place_shifted_rim_and_bridges();
    s.extend_ew_walls();
    s.extend_prop_wall_fringes();
    s.shift_indoor_light_layers();
    s.shift_rim_props();
}

}  // namespace log2v::detail
