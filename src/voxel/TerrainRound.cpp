// Rounded room corners for build_terrain(). Host-agnostic.
//
// A room wall that curves round a corner in the 2D art reaches the height
// model as tile columns whose feet step south one or two rows per column,
// from the end of a straight wall to where the wall ends at the room's side.
// Stood as drawn, the corner is a staircase of boxes. Here the steps become
// one smooth wall: a quarter ellipse from the straight wall's face to the
// last column's outer edge, as tall and as thick as the straight wall, with
// the floor laid up to it, the straight wall's roof trim along its top and
// the art each piece of it stands in front of on its face.
#include "voxel/TerrainInternal.h"

#include <algorithm>
#include <cmath>
#include <initializer_list>
#include <unordered_map>
#include <vector>

namespace log2v::detail {
namespace {

// Corner pieces: 2 px along the curve, so it reads round at the closest zoom.
constexpr float kStep = 2.0f;
// The floor reaches this far under the curved face so no seam opens at its foot.
constexpr float kFloorTuck = 1.5f;
constexpr int kMaxCornerColumns = 12;
// A level's own tile counts as plain while its row spread stays within this
// factor of the curve's plainest, plus a floor (luma^2). Horizontal dithered
// shading bands (eave shadow, skirting) sit under ~170; vertical posts,
// windows and 2D curve-wedge shadows sit well above 230.
constexpr float kShadeSlack = 3.0f;
constexpr float kShadeFloor = 170.0f;
constexpr int kRunSample = 4;  // straight-wall columns next to a corner that offer its face art

struct WallCol {
    int gz = 0, top = 0, base = 0;
    bool front_clear = true;  // false when low furniture/block sits right in front of this straight wall column
};

struct Corner {
    int d = 0;                 // -1: corner west of the straight wall, +1: east
    bool convex = false;       // false: concave room corner stepping south; true: convex tower stepping north
    bool circular = false;
    int run_gz = 0;            // straight wall's roof row
    int top = 0, base = 0;     // levels
    int x_first = 0, x_last = 0;  // corner columns (x_first next to the straight wall)
    int last_gz = 0;
    int end_gz = 0;            // convex only: back wall row the curve joins into
    int tan_lo = 0, tan_hi = -1;  // convex only: straight south tangent columns to keep level
    std::vector<int> col_gz;   // each corner column's wall row, from x_first on
    std::uint16_t cap = 0;
};

struct Vec2f {
    float x = 0, z = 0;
};

using Poly = std::vector<Vec2f>;

// Keeps the part of `in` on the left of edge a->b (counter-clockwise polygon in x/z).
Poly clip_edge(const Poly& in, Vec2f a, Vec2f b) {
    Poly out;
    if (in.empty()) return out;
    auto side = [&](Vec2f p) { return (b.x - a.x) * (p.z - a.z) - (b.z - a.z) * (p.x - a.x); };
    for (std::size_t i = 0; i < in.size(); ++i) {
        const Vec2f p = in[i], q = in[(i + 1) % in.size()];
        const float sp = side(p), sq = side(q);
        if (sp >= 0.0f) out.push_back(p);
        if ((sp >= 0.0f) != (sq >= 0.0f)) {
            const float t = sp / (sp - sq);
            out.push_back({p.x + (q.x - p.x) * t, p.z + (q.z - p.z) * t});
        }
    }
    return out;
}

class CornerBuilder {
public:
    explicit CornerBuilder(TerrainBuildCtx& ctx) : ctx_(ctx) {}

    void run() {
        if (!ctx_.hm.indoors()) return;
        collect_columns();
        auto corners = find_corners();
        for (Corner& c : corners) {
            // A pair of symmetric flanks around a solid tangent describes one
            // circular wall. Keep a straight landing across actual doorways.
            if (!c.convex || (c.tan_hi - c.tan_lo + 1) % 2 != 0) continue;
            bool solid = true;
            for (int x = c.tan_lo; x <= c.tan_hi; ++x) {
                if (!col_at(x, c.top, c.base, c.run_gz, c.run_gz, 1)) solid = false;
            }
            if (!solid) continue;
            for (const Corner& other : corners) {
                if (!other.convex || other.d == c.d || other.tan_lo != c.tan_lo ||
                    other.tan_hi != c.tan_hi || other.end_gz != c.end_gz ||
                    other.run_gz != c.run_gz || other.top != c.top) continue;
                const int half = (c.tan_hi - c.tan_lo + 1) / 2;
                const int width = std::abs(c.x_last - other.x_last) + 1;
                const int depth = c.run_gz - c.end_gz;
                if (width < 2 * depth || width > 3 * depth) continue;
                c.col_gz.insert(c.col_gz.begin(), half, c.run_gz);
                c.x_first -= half * c.d;
                c.circular = true;
                break;
            }
        }
        for (const Corner& c : corners) build(c);
    }

private:
    TerrainBuildCtx& ctx_;
    std::vector<std::vector<WallCol>> cols_;
    std::unordered_map<std::uint16_t, int> laid_;  // how often each ground tile lies in the rooms
    int main_floor_ = 1;                           // from how often on it is what they are laid with

    // The floor before a curved wall's foot at column x, the art of one of the rows `order` past it:
    // what the room is laid with, before the edge of a carpet or the wall's foot painted on the floor.
    int floor_before(int x, int foot, int base, std::initializer_list<int> order) {
        if (laid_.empty()) {
            for (const GridCell& g : ctx_.grid) {
                if (g.top < 0 || g.art < 0 || g.fill || !ground_entry(g.art) || tile_all_black(ctx_, ground_entry(g.art))) continue;
                if (!ctx_.hm.at(ctx_.x0 + g.art % ctx_.w, ctx_.y0 + g.art / ctx_.w).outside) ++laid_[ground_entry(g.art)];
            }
            for (const auto& [tile, times] : laid_) main_floor_ = std::max(main_floor_, times / 4);
        }
        int best = -1, most = 0;
        for (const int dz : order) {
            if (foot + dz >= ctx_.gh) continue;
            const GridCell& c = ctx_.at(x, foot + dz);
            if (c.top != base || c.art < 0 || c.round) continue;
            const int times = laid_[ground_entry(c.art)];
            if (times <= most) continue;
            best = c.art;
            most = times;
            if (times >= main_floor_) return best;
        }
        // Before the end of a curve lies but a strip of floor: look along it.
        constexpr int kAlong = 8;
        for (int d = 2; d <= kAlong; d += 2) {
            for (const int side : {-d, d}) {
                for (int dz = 2; dz >= -kAlong; dz -= 2) {
                    if (x + side < 0 || x + side >= ctx_.w || foot + dz < 0 || foot + dz >= ctx_.gh) continue;
                    const GridCell& c = ctx_.at(x + side, foot + dz);
                    if (c.top == base && c.art >= 0 && !c.round && !c.fill && laid_[ground_entry(c.art)] >= main_floor_) return c.art;
                }
            }
        }
        return best;
    }

    std::uint16_t ground_entry(int ai) const {
        if (ai < 0 || !ctx_.art[static_cast<std::size_t>(ai)]) return 0;
        if (ctx_.ground_replace && static_cast<std::size_t>(ai) < ctx_.ground_replace->size() &&
            (*ctx_.ground_replace)[static_cast<std::size_t>(ai)] != 0) {
            return (*ctx_.ground_replace)[static_cast<std::size_t>(ai)];
        }
        const WorldCell* wc = ctx_.art[static_cast<std::size_t>(ai)];
        if (wc->entry[ctx_.ground]) return wc->entry[ctx_.ground];
        for (auto it = ctx_.under_layers.rbegin(); it != ctx_.under_layers.rend(); ++it) {
            if (wc->entry[*it]) return wc->entry[*it];
        }
        return 0;
    }

    // How badly a tile repeats sideways round a curve: the brightness spread
    // along each of its rows. Bands that run along a wall (plaster, moulding,
    // skirting) cost little; the shading the 2D draws on a curve seen flat
    // (dark wedges toward the rim and the floor) costs a lot, and repeated
    // tile by tile it reads as a saw edge. Negative: unusable (see-through,
    // animated, the black past the room).
    float plainness_cost(std::uint16_t e) const {
        if (!e || ctx_.is_animated(e)) return -1.0f;
        if (!ctx_.tile_rgba) return 0.0f;
        const std::uint8_t* px = ctx_.tile_px(e);
        int opaque = 0;
        float total = 0.0f, spread = 0.0f;
        for (int row = 0; row < 8; ++row) {
            int n = 0;
            float sum = 0.0f, sum2 = 0.0f;
            for (int col = 0; col < 8; ++col) {
                const std::uint8_t* p = px + (row * 8 + col) * 4;
                if (p[3] == 0) continue;
                const float y = 0.299f * p[0] + 0.587f * p[1] + 0.114f * p[2];
                ++n;
                sum += y;
                sum2 += y * y;
            }
            if (n == 0) continue;
            opaque += n;
            total += sum;
            spread += sum2 - sum * sum / static_cast<float>(n);
        }
        if (opaque < 56 || total / static_cast<float>(opaque) < 48.0f) return -1.0f;
        return spread / static_cast<float>(opaque);
    }

    void collect_columns() {
        const int w = ctx_.w, gh = ctx_.gh;
        cols_.assign(static_cast<std::size_t>(w), {});
        for (int gx = 0; gx < w; ++gx) {
            for (int gz = 0; gz + 1 < gh; ++gz) {
                const GridCell& g = ctx_.at(gx, gz);
                if (g.art < 0 || g.art % w != gx || g.round) continue;
                const ArtCell& a = ctx_.hm.at(ctx_.x0 + gx, ctx_.y0 + g.art / w);
                if (!a.stood || a.kind != ArtCell::Face || a.card || a.outside) continue;
                if (gz != a.face_bottom - ctx_.y0 + a.art_base) continue;
                if (g.top - a.art_base < 4) continue;
                const GridCell& front = ctx_.at(gx, gz + 1);
                if (front.round) continue;
                const bool clear = front.top == a.base;
                const bool low_block = front.top > a.base && front.top <= a.base + 4 && front.top < g.top;
                if (!clear && !low_block) continue;
                cols_[static_cast<std::size_t>(gx)].push_back({gz, g.top, a.art_base, clear});
            }
        }
    }

    // `slack`: corner columns may stand a level off the straight wall (the
    // rim band caps some a level lower, TerrainGrid.cpp); the curve takes
    // the straight wall's height.
    const WallCol* col_at(int x, int top, int base, int gz_lo, int gz_hi, int slack = 0,
                          bool require_clear = true) const {
        if (x < 0 || x >= ctx_.w) return nullptr;
        const WallCol* best = nullptr;
        for (const WallCol& c : cols_[static_cast<std::size_t>(x)]) {
            if (require_clear && !c.front_clear) continue;
            if (std::abs(c.top - top) > slack || c.base != base || c.gz < gz_lo || c.gz > gz_hi) continue;
            if (!best || c.gz < best->gz) best = &c;
        }
        return best;
    }

    // True when column `x` holds a hanging doorway lintel card aligned with
    // `(gz, base, top)` (e.g. a doorway centred in a convex tower in 9/2).
    // Optionally returns the card's top level and flat rim_cap tile.
    bool door_card_at(int x, int top, int base, int gz, int* card_top_out = nullptr,
                      std::uint16_t* card_cap_out = nullptr) const {
        if (x < 0 || x >= ctx_.w) return false;
        int best_top = -1;
        std::uint16_t best_cap = 0;
        for (const TerrainCard& fc : ctx_.cards) {
            if (fc.x != x || !fc.lintel || fc.gz != gz) continue;
            const ArtCell& a = ctx_.hm.at(ctx_.x0 + x, ctx_.y0 + fc.y);
            if (a.art_base != base || std::abs(static_cast<int>(a.lift) - top) > 1) continue;
            const int eff_top = fc.cap_only ? fc.level : (fc.level + 1);
            if (fc.cap_only) {
                best_top = eff_top;
                const WorldCell* wc = ctx_.art[static_cast<std::size_t>(fc.y * ctx_.w + x)];
                if (wc) {
                    for (auto it = ctx_.wall_layers.rbegin(); it != ctx_.wall_layers.rend(); ++it) {
                        if (wc->entry[*it]) {
                            best_cap = wc->entry[*it];
                            break;
                        }
                    }
                }
            } else if (best_top < 0) {
                best_top = std::max(best_top, eff_top);
            }
        }
        if (best_top < 0) return false;
        if (card_top_out) *card_top_out = best_top;
        if (card_cap_out) *card_cap_out = best_cap;
        return true;
    }

    std::uint16_t rim_entry(int x, int gz) const {
        const GridCell& g = ctx_.at(x, gz);
        if (g.art < 0 || !ctx_.art[static_cast<std::size_t>(g.art)]) return 0;
        const WorldCell* c = ctx_.art[static_cast<std::size_t>(g.art)];
        for (auto it = ctx_.wall_layers.rbegin(); it != ctx_.wall_layers.rend(); ++it) {
            if (c->entry[*it]) return c->entry[*it];
        }
        return ground_entry(g.art);
    }

    int tile_black_pixels(std::uint16_t e) const {
        if (!e || !ctx_.tile_rgba) return 0;
        const std::uint8_t* px = ctx_.tile_px(e);
        int blk = 0;
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] == 0) {
                ++blk;
                continue;
            }
            if (px[p * 4] < 24 && px[p * 4 + 1] < 24 && px[p * 4 + 2] < 24) ++blk;
        }
        return blk;
    }

    // True when the row directly below the column's top rim carries over-walker
    // art, or when its own ground rim tile already curves away into outer void
    // (more black void pixels than `run_cap`, e.g. a bg3 curved rim): the
    // 2D top rim has begun curving south even while the foot has not stepped yet.
    bool rim_curves_down(int x, int gz, std::uint16_t run_cap) const {
        const GridCell& g = ctx_.at(x, gz);
        if (g.art < 0) return false;
        const int ay = g.art / ctx_.w + 1;
        if (ay >= 0 && ay < ctx_.h) {
            if (const WorldCell* c = ctx_.art[static_cast<std::size_t>(ay * ctx_.w + x)]) {
                for (const int bg : ctx_.wall_layers) {
                    if ((ctx_.over_mask & (1u << bg)) != 0 && c->entry[bg]) return true;
                }
            }
        }
        const std::uint16_t re = rim_entry(x, gz);
        return re && run_cap && re != run_cap &&
               tile_black_pixels(re) >= tile_black_pixels(run_cap) + 4;
    }

    std::uint16_t cap_entry(int x_lo, int x_hi, int gz) const {
        std::unordered_map<std::uint16_t, int> votes;
        for (int x = x_lo; x <= x_hi; ++x) {
            const std::uint16_t e = rim_entry(x, gz);
            if (e) ++votes[e];
        }
        // Prefer clean straight rim tiles over curved outer-corner tiles that
        // carry black exterior void pixels (especially on short 2-3 col shoulders
        // where each column has a distinct tile and vote count ties at 1).
        std::uint16_t best = 0;
        int best_clean = -1, best_n = 0, best_blk = 65;
        for (const auto& [e, k] : votes) {
            const int blk = tile_black_pixels(e);
            const int clean = blk < 8 ? 1 : 0;
            if (clean > best_clean ||
                (clean == best_clean &&
                 (k > best_n ||
                  (k == best_n && (blk < best_blk || (blk == best_blk && e < best)))))) {
                best = e;
                best_clean = clean;
                best_n = k;
                best_blk = blk;
            }
        }
        // A short shoulder may have nothing but cut-off curve tiles.
        // Borrow a straight cap from the same wall tier in that case.
        if (best_n == 1 && x_hi - x_lo < 3) {
            std::unordered_map<std::uint16_t, int> straight;
            for (int cx = 0; cx < ctx_.w; ++cx) {
                for (const WallCol& c : cols_[static_cast<std::size_t>(cx)]) {
                    if (c.top != ctx_.at(x_lo, gz).top) continue;
                    const auto e = rim_entry(cx, c.gz);
                    if (e && tile_black_pixels(e) == 0 && ++straight[e] > best_n) {
                        best_n = straight[e];
                        best = e;
                    }
                }
            }
        }
        return best;
    }

    bool has_recessed_alcove(int x, int dir_into, int base, int max_gz) const {
        const int w = ctx_.w;
        int span = 0;
        for (int step = 0; step < 3; ++step) {
            const int cx = x + dir_into * step;
            if (cx < 0 || cx >= w) return false;
            bool ok = false;
            for (const WallCol& wc : cols_[static_cast<std::size_t>(cx)]) {
                if (wc.base == base && wc.gz <= max_gz) {
                    ok = true;
                    break;
                }
            }
            if (!ok) {
                for (const TerrainCard& fc : ctx_.cards) {
                    if (fc.x == cx && fc.lintel && fc.gz <= max_gz &&
                        ctx_.hm.at(ctx_.x0 + cx, ctx_.y0 + fc.y).art_base == base) {
                        ok = true;
                        break;
                    }
                }
            }
            if (!ok) return false;
            ++span;
        }
        return span >= 3;
    }

    int bend_gz(int cx, int gz, int base) const {
        if (!ctx_.world.has_walk()) return gz;
        int g = gz;
        while (g - gz < 3) {
            const int ay = g + 1 - base;
            if (ay < 0 || ay >= ctx_.h) break;
            const ArtCell& a = ctx_.hm.at(ctx_.x0 + cx, ctx_.y0 + ay);
            const bool flat_band = a.kind == ArtCell::Deco;
            if ((a.kind != ArtCell::Ground && !flat_band) || (a.stood && !flat_band) ||
                a.outside || a.prop >= 0 ||
                a.lift != base || ctx_.world.walk(ctx_.x0 + cx, ctx_.y0 + ay) != Walk::Blocked) {
                break;
            }
            ++g;
        }
        return g;
    }

    void collect_concave_corners(int x, const WallCol& c, std::vector<Corner>* cands) const {
        if (col_at(x - 1, c.top, c.base, c.gz, c.gz, 1, false)) return;
        int xr = x;
        while (col_at(xr + 1, c.top, c.base, c.gz, c.gz, 1, false)) ++xr;
        const int run_len = xr - x + 1;
        const std::uint16_t run_cap = cap_entry(x, xr, c.gz);
        if (!run_cap) return;
        const int w = ctx_.w;
        for (const int d : {-1, 1}) {
            const int end = d < 0 ? x : xr;
            const int opp = d < 0 ? xr + 1 : x - 1;
            const bool short_shoulder =
                run_len < 3 && has_recessed_alcove(opp, -d, c.base, c.gz - 4);
            if (run_len < 3 && !short_shoulder) continue;
            Corner k;
            k.d = d;
            k.convex = false;
            k.run_gz = c.gz;
            k.top = ctx_.at((x + xr) / 2, c.gz).top;
            k.base = c.base;
            const int min_steps = short_shoulder ? 3 : 2;
            const int min_drop = short_shoulder ? 3 : 2;
            int prev = c.gz, rises = 0, n = 0, last = end;
            auto profile = [&](bool bend) {
                k.col_gz.clear();
                prev = c.gz;
                rises = 0;
                n = 0;
                int flat = 0;
                for (int cx = end + d; n < kMaxCornerColumns; cx += d) {
                    const int max_step = (prev == c.gz && short_shoulder) ? 4 : 2;
                    const WallCol* s =
                        bend ? col_at(cx, k.top, c.base, c.gz, prev + max_step, 1, false)
                             : col_at(cx, k.top, c.base, prev, prev + max_step, 1, false);
                    if (!s) break;
                    const int gz = bend ? bend_gz(cx, s->gz, c.base) : s->gz;
                    if (gz < prev || gz > prev + max_step) break;
                    if (gz == prev) {
                        if (++flat > 2) break;
                    } else {
                        flat = 0;
                        ++rises;
                    }
                    prev = gz;
                    k.col_gz.push_back(gz);
                    ++n;
                }
                last = end + d * n;
                const bool convex_shape =
                    n >= 4 && (k.col_gz[0] - c.gz) >= 3 &&
                    (k.col_gz[static_cast<std::size_t>(n - 1)] -
                     k.col_gz[static_cast<std::size_t>(n - 2)]) <= 1;
                return !convex_shape && n >= min_steps && rises >= 2 &&
                       prev - c.gz >= min_drop &&
                       !col_at(last + d, c.top, c.base, prev - 1, prev + 2, 1, false);
            };
            if (!profile(false) && !profile(true)) continue;
            int x_first = end + d;
            int s_lo = x, s_hi = xr;
            while (n < kMaxCornerColumns && s_hi > s_lo) {
                const int cx = x_first - d;
                const WallCol* sc = col_at(cx, k.top, c.base, c.gz, c.gz, 1, false);
                if (!sc || rim_entry(cx, c.gz) == run_cap ||
                    (sc->top == k.top && !rim_curves_down(cx, c.gz, run_cap))) {
                    break;
                }
                k.col_gz.insert(k.col_gz.begin(), c.gz);
                x_first = cx;
                if (d < 0) ++s_lo;
                else --s_hi;
                ++n;
            }
            k.x_first = x_first;
            k.x_last = last;
            const int side = last + d;
            if (side >= 0 && side < w && ctx_.world.has_walk() &&
                ground_entry(ctx_.at((x + xr) / 2, c.gz).art) == run_cap) {
                while (prev < c.gz + n && prev + 1 < ctx_.h &&
                       ctx_.world.walk(ctx_.x0 + side, ctx_.y0 + prev + 1) == Walk::Blocked) {
                    ++prev;
                }
            }
            k.last_gz = prev;
            k.cap = cap_entry(s_lo, s_hi, c.gz);
            if (k.cap) cands->push_back(k);
        }
    }

    void collect_convex_corners(int x, const WallCol& c, std::vector<Corner>* cands) const {
        if (!c.front_clear || col_at(x - 1, c.top, c.base, c.gz, c.gz, 1, true) ||
            door_card_at(x - 1, c.top, c.base, c.gz)) {
            return;
        }
        int xr = x;
        int min_top = c.top, max_top = c.top;
        std::uint16_t door_cap = 0;
        while (true) {
            if (const WallCol* nxt = col_at(xr + 1, c.top, c.base, c.gz, c.gz, 1, true)) {
                if (std::max(max_top, nxt->top) - std::min(min_top, nxt->top) > 1) break;
                min_top = std::min(min_top, nxt->top);
                max_top = std::max(max_top, nxt->top);
                ++xr;
                continue;
            }
            int ct = -1;
            std::uint16_t cc = 0;
            if (door_card_at(xr + 1, c.top, c.base, c.gz, &ct, &cc)) {
                if (ct > 0 && std::max(max_top, ct) - std::min(min_top, ct) <= 1) {
                    min_top = std::min(min_top, ct);
                    max_top = std::max(max_top, ct);
                }
                if (cc && !door_cap) door_cap = cc;
                ++xr;
                continue;
            }
            break;
        }
        if (xr - x + 1 < 3) return;
        std::unordered_map<std::uint16_t, int> cap_votes;
        for (int cx = x; cx <= xr; ++cx) {
            const WallCol* cc = col_at(cx, min_top, c.base, c.gz, c.gz, 0, true);
            if (!cc) continue;
            if (const std::uint16_t e = rim_entry(cx, c.gz)) ++cap_votes[e];
        }
        std::uint16_t convex_cap = 0;
        int best_cv = 0;
        for (const auto& [e, cnt] : cap_votes) {
            if (cnt > best_cv || (cnt == best_cv && e < convex_cap)) {
                best_cv = cnt;
                convex_cap = e;
            }
        }
        if (!convex_cap) convex_cap = door_cap;
        if (!convex_cap) convex_cap = cap_entry(x, xr, c.gz);
        if (!convex_cap) return;
        for (const int d : {-1, 1}) {
            const int end = d < 0 ? x : xr;
            Corner k;
            k.d = d;
            k.convex = true;
            k.run_gz = c.gz;
            k.top = min_top;
            k.base = c.base;
            k.tan_lo = x;
            k.tan_hi = xr;
            int prev = c.gz, drops = 0, flat = 0, n = 0;
            for (int cx = end + d; n < kMaxCornerColumns; cx += d) {
                const WallCol* s = col_at(cx, min_top, c.base, prev - 3, prev, 1, true);
                if (!s) break;
                if (s->gz == prev) {
                    if (++flat > 3) break;
                } else {
                    flat = 0;
                    ++drops;
                }
                prev = s->gz;
                k.col_gz.push_back(s->gz);
                ++n;
            }
            if (n < 3 || drops < 3 || c.gz - prev < 4) continue;
            const int last = end + d * n;
            const WallCol* back = col_at(last + d, min_top, c.base, prev - 4, prev, 1, true);
            const bool trailing_flat =
                (back && back->gz == prev) ||
                (k.col_gz.size() >= 4 && k.col_gz[k.col_gz.size() - 2] == prev);
            if (trailing_flat) {
                while (k.col_gz.size() > 3 && k.col_gz.back() == prev) {
                    k.col_gz.pop_back();
                    --n;
                }
            }
            const int eff_last = end + d * n;
            const WallCol* join = col_at(eff_last + d, min_top, c.base, prev - 4, prev, 1, true);
            k.x_first = end + d;
            k.x_last = eff_last;
            k.last_gz = k.col_gz.back();
            k.end_gz = join ? join->gz : k.last_gz;
            k.cap = convex_cap;
            if (k.run_gz - k.end_gz >= 4 && k.cap) cands->push_back(k);
        }
    }

    std::vector<Corner> find_corners() const {
        std::vector<Corner> cands;
        const int w = ctx_.w;
        for (int x = 0; x < w; ++x) {
            for (const WallCol& c : cols_[static_cast<std::size_t>(x)]) {
                collect_concave_corners(x, c, &cands);
                collect_convex_corners(x, c, &cands);
            }
        }
        std::sort(cands.begin(), cands.end(), [](const Corner& a, const Corner& b) {
            if (a.convex != b.convex) return a.convex > b.convex;
            if (a.convex && a.run_gz != b.run_gz) return a.run_gz > b.run_gz;
            const int sa = std::abs(a.x_last - a.x_first);
            const int sb = std::abs(b.x_last - b.x_first);
            if (sa != sb) return sa > sb;
            return std::min(a.x_first, a.x_last) < std::min(b.x_first, b.x_last);
        });
        std::vector<Corner> out;
        std::unordered_map<int, std::vector<std::uint8_t>> claimed;
        for (const Corner& k : cands) {
            auto& used = claimed[k.base];
            if (used.empty()) used.assign(static_cast<std::size_t>(w), 0);
            const int lo = std::min(k.x_first, k.x_last), hi = std::max(k.x_first, k.x_last);
            bool overlap = false;
            for (int cx = lo; cx <= hi; ++cx) {
                if (used[static_cast<std::size_t>(cx)]) {
                    overlap = true;
                    break;
                }
            }
            if (overlap) continue;
            for (int cx = lo; cx <= hi; ++cx) used[static_cast<std::size_t>(cx)] = 1;
            out.push_back(k);
        }
        return out;
    }

    void push_tri(const TileVertex& a, const TileVertex& b, const TileVertex& c) {
        ctx_.out->vertices.push_back(a);
        ctx_.out->vertices.push_back(b);
        ctx_.out->vertices.push_back(c);
    }

    void push_quad(const TileVertex& a, const TileVertex& b, const TileVertex& c,
                   const TileVertex& d) {
        push_tri(a, b, c);
        push_tri(a, c, d);
    }

    struct CurveGeom {
        static constexpr int kDense = 512;
        int x_lo = 0, x_hi = 0, levels = 0;
        float d = 1.0f, xa = 0.0f, xb = 0.0f, za = 0.0f, zb = 0.0f;
        float rx = 0.0f, rz = 0.0f, sweep = 0.0f, yb = 0.0f, yt = 0.0f;
        bool convex = false;

        Vec2f at(float th, float grow) const {
            if (convex) return Vec2f{xa + d * (rx - grow) * std::sin(th), zb + (rz - grow) * std::cos(th)};
            return Vec2f{xa + d * (rx + grow) * std::sin(th), zb - (rz + grow) * std::cos(th)};
        }

        float theta_at(const std::vector<float>& s_of, float s) const {
            const auto it = std::lower_bound(s_of.begin(), s_of.end(), s);
            const int i = std::clamp(static_cast<int>(it - s_of.begin()), 1, kDense);
            const float s0 = s_of[static_cast<std::size_t>(i - 1)], s1 = s_of[static_cast<std::size_t>(i)];
            const float t = s1 > s0 ? (s - s0) / (s1 - s0) : 0.0f;
            return sweep * (static_cast<float>(i - 1) + std::clamp(t, 0.0f, 1.0f)) / kDense;
        }
    };

    void emit_floor_poly(const Poly& p, float cx0, float cz0, float yb, std::uint16_t fe, int light_ai) {
        if (p.size() < 3 || !fe) return;
        const UvRect uv = uv_of(fe);
        const float layer = layer_of(fe, true);
        auto vert = [&](Vec2f q) {
            const float tx = (q.x - cx0) / kCell, tz = (q.z - cz0) / kCell;
            return TileVertex{q.x, yb, q.z, uv.u0 + (uv.u1 - uv.u0) * tx,
                              uv.v0 + (uv.v1 - uv.v0) * tz, layer, ctx_.cfg.top_shade, 1.0f};
        };
        for (std::size_t i = 1; i + 1 < p.size(); ++i) push_tri(vert(p[0]), vert(p[i + 1]), vert(p[i]));
        if (light_ai >= 0 && !ctx_.light_layers.empty()) {
            const WorldCell* lc = ctx_.art[static_cast<std::size_t>(light_ai)];
            if (!lc) return;
            for (const int bg : ctx_.light_layers) {
                const std::uint16_t le = lc->entry[bg];
                if (!le) continue;
                const UvRect luv = uv_of(le);
                const float llayer = layer_of(le, false);
                const float ly = yb + ctx_.cfg.light_lift;
                auto lvert = [&](Vec2f q) {
                    const float tx = (q.x - cx0) / kCell, tz = (q.z - cz0) / kCell;
                    return TileVertex{q.x, ly, q.z, luv.u0 + (luv.u1 - luv.u0) * tx,
                                      luv.v0 + (luv.v1 - luv.v0) * tz, llayer, 1.0f, 1.0f};
                };
                for (std::size_t i = 1; i + 1 < p.size(); ++i) {
                    ctx_.out->light.push_back(lvert(p[0]));
                    ctx_.out->light.push_back(lvert(p[i + 1]));
                    ctx_.out->light.push_back(lvert(p[i]));
                }
            }
        }
    }

    void build_concave_floor(const Corner& k, const CurveGeom& cg) {
        Poly room;
        constexpr int kRing = 96;
        for (int i = 0; i < kRing; ++i) {
            const float th = static_cast<float>(i) * 6.2831853f / kRing;
            room.push_back({cg.xa + (cg.rx + kFloorTuck) * std::cos(th),
                            cg.zb + (cg.rz + kFloorTuck) * std::sin(th)});
        }
        for (int x = cg.x_lo; x <= cg.x_hi; ++x) {
            const int col_gz = k.col_gz[static_cast<std::size_t>(std::abs(x - k.x_first))];
            const int pref = col_gz > k.run_gz ? 2 : 1;
            int floor_art = floor_before(x, col_gz, k.base, {pref, 1, 2, 3, 4});
            if (floor_art < 0) floor_art = ctx_.at(x, col_gz + 1).art;
            const std::uint16_t fe = ground_entry(floor_art);
            for (int gz = k.run_gz - 1; gz <= k.last_gz; ++gz) {
                if (gz < 0) continue;
                GridCell& g = ctx_.at(x, gz);
                if (gz > col_gz) {
                    if (g.top != k.base || g.round || g.art < 0 || !ground_entry(g.art)) continue;
                    const float edge_x = std::max(std::abs(x * kCell - cg.xa), std::abs((x + 1) * kCell - cg.xa));
                    const float edge_z = cg.zb - gz * kCell;
                    if (edge_x * edge_x / (cg.rx * cg.rx) + edge_z * edge_z / (cg.rz * cg.rz) <= 1.0f) continue;
                }
                g.round = true;
                if (!fe) continue;
                const float cx0 = static_cast<float>(x) * kCell, cz0 = static_cast<float>(gz) * kCell;
                Poly p{{cx0, cz0}, {cx0, cz0 + kCell}, {cx0 + kCell, cz0 + kCell}, {cx0 + kCell, cz0}};
                for (int i = 0; i < kRing && !p.empty(); ++i) {
                    p = clip_edge(p, room[static_cast<std::size_t>(i)],
                                  room[static_cast<std::size_t>((i + 1) % kRing)]);
                }
                const int cell_ai = (gz - k.base) * ctx_.w + x;
                const int light_ai = (cell_ai >= 0 && cell_ai < ctx_.w * ctx_.h &&
                                      ctx_.art[static_cast<std::size_t>(cell_ai)])
                                         ? cell_ai
                                         : floor_art;
                emit_floor_poly(p, cx0, cz0, cg.yb, gz > col_gz ? ground_entry(g.art) : fe, light_ai);
            }
        }
        const int sx = k.x_last + k.d;
        if (sx >= 0 && sx < ctx_.w) {
            constexpr int kBehind = 4;
            for (int gz = std::max(0, k.run_gz - 1 - kBehind); gz <= k.last_gz && gz < ctx_.gh; ++gz) {
                if (gz >= k.run_gz - 1 && !ctx_.at(k.x_last, gz).round) continue;
                GridCell& sg = ctx_.at(sx, gz);
                if (sg.top != k.base || sg.art < 0 || sg.round) continue;
                const int ay = sg.art / ctx_.w;
                const ArtCell& sa = ctx_.hm.at(ctx_.x0 + sx, ctx_.y0 + ay);
                if (sa.stood || sa.prop >= 0 || sa.outside) continue;
                const auto open = [&](int x, int y) {
                    return ctx_.world.walk(ctx_.x0 + x, ctx_.y0 + y) == Walk::Open &&
                           !(ctx_.hm.inside(ctx_.x0 + x, ctx_.y0 + y) &&
                             ctx_.hm.at(ctx_.x0 + x, ctx_.y0 + y).outside);
                };
                if (open(sx, ay) && (open(sx - 1, ay) || open(sx + 1, ay) || open(sx, ay - 1) || open(sx, ay + 1))) {
                    continue;
                }
                const int ox = sx + k.d;
                const bool outer_void =
                    ox < 0 || ox >= ctx_.w || ctx_.hm.at(ctx_.x0 + ox, ctx_.y0 + ay).outside;
                if (outer_void) sg.round = true;
            }
        }
    }

    void build_convex_floor(const Corner& k, const CurveGeom& cg) {
        int cap_art = -1;
        for (int tx = k.tan_lo; tx <= k.tan_hi; ++tx) {
            const GridCell& tg = ctx_.at(tx, k.run_gz);
            if (tg.top == k.top && tg.art >= 0 && rim_entry(tx, k.run_gz) == k.cap) {
                cap_art = tg.art;
                break;
            }
        }
        if (cap_art < 0) {
            for (const TerrainCard& fc : ctx_.cards) {
                if (!fc.lintel || !fc.cap_only || fc.gz != k.run_gz) continue;
                if (fc.x < k.tan_lo || fc.x > k.tan_hi) continue;
                cap_art = fc.y * ctx_.w + fc.x;
                break;
            }
        }
        if (cap_art >= 0) {
            for (int tx = k.tan_lo; tx <= k.tan_hi; ++tx) {
                GridCell& tg = ctx_.at(tx, k.run_gz);
                if (tg.top == k.top + 1) {
                    tg.top = static_cast<std::int16_t>(k.top);
                    tg.art = cap_art;
                    tg.only_over = true;
                    tg.hide_over = false;
                }
            }
        }
        for (TerrainCard& fc : ctx_.cards) {
            if (!fc.lintel || fc.gz != k.run_gz || fc.x < k.tan_lo || fc.x > k.tan_hi) continue;
            if (fc.level == k.top && !fc.cap_only) {
                fc.cap_only = true;
                fc.cap = true;
            }
        }
        for (int x = cg.x_lo; x <= cg.x_hi; ++x) {
            for (int gz = 0; gz < k.end_gz && gz < ctx_.gh; ++gz) {
                GridCell& ig = ctx_.at(x, gz);
                if (ig.top != k.base || ig.art < 0 || ig.round) continue;
                const int ay = ig.art / ctx_.w;
                const ArtCell& ia = ctx_.hm.at(ctx_.x0 + x, ctx_.y0 + ay);
                if (ia.stood || ia.prop >= 0 || ia.outside) continue;
                if (ctx_.world.walk(ctx_.x0 + x, ctx_.y0 + ay) == Walk::Open) continue;
                const int ix = x - k.d;
                if (ix >= 0 && ix < ctx_.w && ctx_.hm.at(ctx_.x0 + ix, ctx_.y0 + ay).outside) ig.round = true;
            }
        }
        for (int tx = k.tan_lo; tx <= k.tan_hi; ++tx) {
            for (int gz = std::max(0, k.end_gz); gz < k.run_gz && gz < ctx_.gh; ++gz) {
                GridCell& bg = ctx_.at(tx, gz);
                if (bg.top < k.top || bg.round) continue;
                bool own_face = false;
                if (!bg.fill && bg.art >= 0) {
                    const ArtCell& ba = ctx_.hm.at(ctx_.x0 + tx, ctx_.y0 + bg.art / ctx_.w);
                    own_face = ba.stood && ba.kind == ArtCell::Face &&
                               (ba.face_bottom - ctx_.y0 + ba.art_base == gz);
                }
                if (!own_face) bg.round = true;
            }
        }
        const float rx_in = std::max(1.0f, cg.rx - kFloorTuck);
        const float rz_in = std::max(1.0f, cg.rz - kFloorTuck);
        for (int x = cg.x_lo; x <= cg.x_hi; ++x) {
            const int col_gz = k.col_gz[static_cast<std::size_t>(std::abs(x - k.x_first))];
            const int floor_art = floor_before(x, col_gz, k.base, {1, 2, 3, 4});
            const std::uint16_t fe = ground_entry(floor_art);
            for (int gz = k.end_gz; gz <= col_gz; ++gz) {
                if (gz < 0 || gz >= ctx_.gh) continue;
                GridCell& g = ctx_.at(x, gz);
                g.round = true;
                if (!fe) continue;
                const float cx0 = static_cast<float>(x) * kCell, cz0 = static_cast<float>(gz) * kCell;
                const float qx = k.d < 0 ? cx0 : (cx0 + kCell);
                const float qz = cz0 + kCell;
                const float ex = cg.d * (qx - cg.xa) / rx_in;
                const float ez = (qz - cg.zb) / rz_in;
                if (ex * ex + ez * ez <= 1.0f) continue;
                const float th = std::clamp(std::atan2(std::max(0.0f, ex), std::max(0.0f, ez)), 0.0f, 1.5707963f);
                const Vec2f p0 = cg.at(th, kFloorTuck);
                const Vec2f n_out{cg.d * rz_in * std::sin(th), rx_in * std::cos(th)};
                const Vec2f tang{n_out.z, -n_out.x};
                const Vec2f p1{p0.x + tang.x, p0.z + tang.z};
                Poly p{{cx0, cz0}, {cx0, cz0 + kCell}, {cx0 + kCell, cz0 + kCell}, {cx0 + kCell, cz0}};
                p = clip_edge(p, p0, p1);
                if (p.size() < 3) continue;
                const int cell_ai = (gz - k.base) * ctx_.w + x;
                const int light_ai = (cell_ai >= 0 && cell_ai < ctx_.w * ctx_.h &&
                                      ctx_.art[static_cast<std::size_t>(cell_ai)])
                                         ? cell_ai
                                         : floor_art;
                emit_floor_poly(p, cx0, cz0, cg.yb, fe, light_ai);
            }
        }
    }

    std::vector<std::uint16_t> select_curve_wall_tiles(const Corner& k, const CurveGeom& cg,
                                                       const std::vector<float>& s_of,
                                                       float total, int pieces) const {
        auto entry_of_art = [&](int ai) -> std::uint16_t {
            const WorldCell* c = ctx_.art[static_cast<std::size_t>(ai)];
            if (!c) return 0;
            const std::uint8_t hidden =
                (ctx_.hide_layers && static_cast<std::size_t>(ai) < ctx_.hide_layers->size())
                    ? (*ctx_.hide_layers)[static_cast<std::size_t>(ai)]
                    : 0;
            for (auto it = ctx_.wall_layers.rbegin(); it != ctx_.wall_layers.rend(); ++it) {
                if ((ctx_.over_mask & (1u << *it)) != 0 || (hidden & (1u << *it)) != 0) continue;
                if (plainness_cost(c->entry[*it]) >= 0.0f) return c->entry[*it];
            }
            const std::uint16_t g = ground_entry(ai);
            return plainness_cost(g) >= 0.0f ? g : 0;
        };
        auto wall_entry = [&](int gx, int l) -> std::uint16_t {
            if (gx < 0 || gx >= ctx_.w) return 0;
            const auto it = ctx_.faces.find(face_key(gx, k.run_gz, k.base + l));
            return it == ctx_.faces.end() ? 0 : entry_of_art(it->second);
        };
        auto face_entry = [&](int ax, int gz, int l) -> std::uint16_t {
            const int ay = gz - (k.base + l);
            if (ax < 0 || ax >= ctx_.w || ay < 0 || ay >= ctx_.h) return 0;
            return entry_of_art(ay * ctx_.w + ax);
        };
        std::vector<int> run_cols;
        for (int j = 1; j <= kRunSample; ++j) {
            const int gx = k.x_first - k.d * j;
            if (!col_at(gx, k.top, k.base, k.run_gz, k.run_gz, 1, false)) {
                if (k.convex && door_card_at(gx, k.top, k.base, k.run_gz)) continue;
                break;
            }
            run_cols.push_back(gx);
        }
        for (std::size_t ci = 0; ci < k.col_gz.size(); ++ci) {
            if (k.col_gz[ci] == k.run_gz) run_cols.push_back(k.x_first + k.d * static_cast<int>(ci));
        }
        auto is_plain_col = [&](int gx) -> bool {
            int ok = 0;
            for (int l = 0; l < cg.levels; ++l) {
                const std::uint16_t e = wall_entry(gx, l);
                if (e && plainness_cost(e) <= kShadeFloor) ++ok;
            }
            return ok * 2 >= cg.levels;
        };
        std::vector<std::uint8_t> plain_col(run_cols.size(), 0);
        int plain_found = 0;
        for (std::size_t ci = 0; ci < run_cols.size(); ++ci) {
            if (is_plain_col(run_cols[ci])) {
                plain_col[ci] = 1;
                ++plain_found;
            }
        }
        if (plain_found < 2) {
            for (int j = kRunSample + 1; j <= 16 && plain_found < 3; ++j) {
                const int gx = k.x_first - k.d * j;
                if (!col_at(gx, k.top, k.base, k.run_gz, k.run_gz, 1, false)) {
                    if (k.convex && door_card_at(gx, k.top, k.base, k.run_gz)) continue;
                    break;
                }
                run_cols.push_back(gx);
                const bool pl = is_plain_col(gx);
                plain_col.push_back(pl ? 1 : 0);
                if (pl) ++plain_found;
            }
        }
        std::vector<std::uint16_t> level_tile(static_cast<std::size_t>(cg.levels), 0);
        auto offer = [&](int l, std::uint16_t e, bool full_only) {
            std::uint16_t& lt = level_tile[static_cast<std::size_t>(l)];
            if (!e) return;
            if (full_only && ctx_.tile_rgba && ctx_.opacity(e) < 64) return;
            const float c = plainness_cost(e);
            if (!lt || c < plainness_cost(lt) || (c == plainness_cost(lt) && e < lt)) lt = e;
        };
        for (int l = 0; l < cg.levels; ++l) {
            for (std::size_t ci = 0; ci < run_cols.size(); ++ci) {
                if (plain_col[ci]) offer(l, wall_entry(run_cols[ci], l), true);
            }
        }
        float least = -1.0f;
        for (const std::uint16_t e : level_tile) {
            if (e && (least < 0.0f || plainness_cost(e) < least)) least = plainness_cost(e);
        }
        for (int l = 0; l < cg.levels; ++l) {
            std::uint16_t& lt = level_tile[static_cast<std::size_t>(l)];
            if (lt && least >= 0.0f && plainness_cost(lt) > kShadeSlack * least + kShadeFloor) lt = 0;
        }
        for (int l = 0; l < cg.levels; ++l) {
            if (level_tile[static_cast<std::size_t>(l)]) continue;
            for (const int gx : run_cols) offer(l, wall_entry(gx, l), true);
            if (!level_tile[static_cast<std::size_t>(l)]) {
                for (const int gx : run_cols) offer(l, wall_entry(gx, l), false);
            }
            std::uint16_t& lt = level_tile[static_cast<std::size_t>(l)];
            if (lt && least >= 0.0f && plainness_cost(lt) > kShadeSlack * least + kShadeFloor) lt = 0;
        }
        for (int l = 0; l < cg.levels; ++l) {
            if (level_tile[static_cast<std::size_t>(l)]) continue;
            for (int pc = 0; pc < pieces; ++pc) {
                const Vec2f m = cg.at(cg.theta_at(s_of, std::min(total, (static_cast<float>(pc) + 0.5f) * kCell)), 0.0f);
                const int ax = static_cast<int>(std::floor(m.x / kCell));
                const int gz = static_cast<int>(std::floor((m.z - 0.01f) / kCell));
                offer(l, face_entry(ax, gz, l), false);
            }
            std::uint16_t& lt = level_tile[static_cast<std::size_t>(l)];
            if (lt && least >= 0.0f && plainness_cost(lt) > kShadeSlack * least + kShadeFloor) lt = 0;
        }
        for (int l = 0; l < cg.levels; ++l) {
            std::uint16_t& lt = level_tile[static_cast<std::size_t>(l)];
            for (int m = l - 1; !lt && m >= 0; --m) lt = level_tile[static_cast<std::size_t>(m)];
            for (int m = l + 1; !lt && m < cg.levels; ++m) lt = level_tile[static_cast<std::size_t>(m)];
            if (!lt) lt = ctx_.plain_wall_tile(cg.levels, k.base + l);
        }
        return level_tile;
    }

    void emit_curve_face_light(Vec2f l, Vec2f r, float y0, float y1, float nx, float nz) {
        if (ctx_.light_layers.empty()) return;
        const float loff = 2.0f * ctx_.cfg.face_offset;
        auto emit_light_hseg = [&](Vec2f p0, Vec2f p1) {
            const int ax = static_cast<int>(std::floor(0.5f * (p0.x + p1.x) / kCell));
            if (ax < 0 || ax >= ctx_.w) return;
            const float uf0 = std::clamp((p0.x - static_cast<float>(ax) * kCell) / kCell, 0.0f, 1.0f);
            const float uf1 = std::clamp((p1.x - static_cast<float>(ax) * kCell) / kCell, 0.0f, 1.0f);
            const float mid_z = 0.5f * (p0.z + p1.z);
            const float sy_top = mid_z - y1;
            const float sy_bot = mid_z - y0;
            const int ay_top = static_cast<int>(std::floor(sy_top / kCell));
            const int ay_bot = static_cast<int>(std::floor((sy_bot - 1e-3f) / kCell));
            auto emit_light_vsub = [&](float ya_s, float yb_s, int ay, float vt_f, float vb_f) {
                if (ay < 0 || ay >= ctx_.h || yb_s <= ya_s + 1e-4f) return;
                const WorldCell* lc = ctx_.art[static_cast<std::size_t>(ay * ctx_.w + ax)];
                if (!lc) return;
                const float ox = nx * loff, oz = nz * loff;
                for (const int bg : ctx_.light_layers) {
                    if (ctx_.world.ground_light_layer(bg)) continue;
                    const std::uint16_t le = lc->entry[bg];
                    if (!le) continue;
                    const UvRect luv = uv_of(le);
                    const float llayer = layer_of(le, false);
                    const float lu0 = luv.u0 + (luv.u1 - luv.u0) * uf0;
                    const float lu1 = luv.u0 + (luv.u1 - luv.u0) * uf1;
                    const float lv_top = luv.v0 + (luv.v1 - luv.v0) * std::clamp(vt_f, 0.0f, 1.0f);
                    const float lv_bot = luv.v0 + (luv.v1 - luv.v0) * std::clamp(vb_f, 0.0f, 1.0f);
                    const TileVertex qa{p0.x + ox, ya_s, p0.z + oz, lu0, lv_bot, llayer, 1.0f, 1.0f};
                    const TileVertex qb{p1.x + ox, ya_s, p1.z + oz, lu1, lv_bot, llayer, 1.0f, 1.0f};
                    const TileVertex qc{p1.x + ox, yb_s, p1.z + oz, lu1, lv_top, llayer, 1.0f, 1.0f};
                    const TileVertex qd{p0.x + ox, yb_s, p0.z + oz, lu0, lv_top, llayer, 1.0f, 1.0f};
                    ctx_.out->light.push_back(qa);
                    ctx_.out->light.push_back(qb);
                    ctx_.out->light.push_back(qc);
                    ctx_.out->light.push_back(qa);
                    ctx_.out->light.push_back(qc);
                    ctx_.out->light.push_back(qd);
                }
            };
            if (ay_top == ay_bot) {
                const float base_sy = static_cast<float>(ay_top) * kCell;
                emit_light_vsub(y0, y1, ay_top, (sy_top - base_sy) / kCell, (sy_bot - base_sy) / kCell);
            } else {
                const float split_sy = static_cast<float>(ay_bot) * kCell;
                const float y_mid = std::clamp(mid_z - split_sy, y0, y1);
                emit_light_vsub(y0, y_mid, ay_bot, 0.0f, (sy_bot - split_sy) / kCell);
                emit_light_vsub(y_mid, y1, ay_top, (sy_top - static_cast<float>(ay_top) * kCell) / kCell, 1.0f);
            }
        };
        const int col_l = static_cast<int>(std::floor(l.x / kCell));
        const int col_r = static_cast<int>(std::floor(r.x / kCell));
        if (col_l == col_r || std::abs(r.x - l.x) < 1e-4f) {
            emit_light_hseg(l, r);
        } else {
            const float bx = static_cast<float>(std::max(col_l, col_r)) * kCell;
            const float t = std::clamp((bx - l.x) / (r.x - l.x), 0.0f, 1.0f);
            const Vec2f mid{bx, l.z + (r.z - l.z) * t};
            emit_light_hseg(l, mid);
            emit_light_hseg(mid, r);
        }
    }

    void emit_curve_wall(const Corner& k, const CurveGeom& cg, const std::vector<float>& s_of,
                         const std::vector<float>& stops, int pieces,
                         const std::vector<std::uint16_t>& level_tile) {
        const TerrainConfig& cfg = ctx_.cfg;
        const float thick = kCell;
        const float n_sign = k.convex ? 1.0f : -1.0f;
        auto shade_at = [&](float th) {
            const float nx = n_sign * cg.d * std::sin(th);
            const float side_shade = nx > 0.0f ? cfg.east_shade : cfg.west_shade;
            return cfg.face_art_shade * (1.0f + (side_shade / cfg.south_shade - 1.0f) * std::abs(nx));
        };
        const UvRect cap_uv = uv_of(k.cap);
        const float cap_layer = layer_of(k.cap, true);
        ctx_.out->tiles_read.set(k.cap & 0x3FFu);
        for (std::size_t i = 0; i + 1 < stops.size(); ++i) {
            const float s0 = stops[i], s1 = stops[i + 1];
            const int pc = std::min(pieces - 1, static_cast<int>(std::floor((s0 + s1) * 0.5f / kCell)));
            auto u_of = [&](float s, const UvRect& uv) {
                float t = (s - static_cast<float>(pc) * kCell) / kCell;
                if (k.d < 0) t = 1.0f - t;
                return uv.u0 + (uv.u1 - uv.u0) * std::clamp(t, 0.0f, 1.0f);
            };
            const float th0 = cg.theta_at(s_of, s0), th1 = cg.theta_at(s_of, s1);
            const Vec2f a = cg.at(th0, 0.0f), b = cg.at(th1, 0.0f);
            const Vec2f ao = cg.at(th0, thick), bo = cg.at(th1, thick);
            const float thm = 0.5f * (th0 + th1);
            const float nx = n_sign * cg.d * std::sin(thm), nz = std::cos(thm);
            const bool a_left = (b.x - a.x) * nz - (b.z - a.z) * nx > 0.0f;
            const Vec2f l = a_left ? a : b, r = a_left ? b : a;
            const float sl = a_left ? s0 : s1, sr = a_left ? s1 : s0;
            const float lit_l = shade_at(a_left ? th0 : th1);
            const float lit_r = shade_at(a_left ? th1 : th0);
            for (int lv = 0; lv < cg.levels; ++lv) {
                const std::uint16_t e = level_tile[static_cast<std::size_t>(lv)];
                if (!e) continue;
                ctx_.out->tiles_read.set(e & 0x3FFu);
                const UvRect uv = uv_of(e);
                const float layer = layer_of(e, true);
                const float y0 = cg.yb + static_cast<float>(lv) * kCell, y1 = y0 + kCell;
                const float sh_bl = lv == 0 ? lit_l * cfg.base_shade : lit_l;
                const float sh_br = lv == 0 ? lit_r * cfg.base_shade : lit_r;
                push_quad(TileVertex{l.x, y0, l.z, u_of(sl, uv), uv.v1, layer, sh_bl, 1.0f},
                          TileVertex{r.x, y0, r.z, u_of(sr, uv), uv.v1, layer, sh_br, 1.0f},
                          TileVertex{r.x, y1, r.z, u_of(sr, uv), uv.v0, layer, lit_r, 1.0f},
                          TileVertex{l.x, y1, l.z, u_of(sl, uv), uv.v0, layer, lit_l, 1.0f});
                emit_curve_face_light(l, r, y0, y1, nx, nz);
                const float back = cfg.north_shade;
                const Vec2f ba = a_left ? bo : ao, bb = a_left ? ao : bo;
                push_quad(TileVertex{ba.x, y0, ba.z, uv.u0, uv.v1, layer, back, 1.0f},
                          TileVertex{bb.x, y0, bb.z, uv.u1, uv.v1, layer, back, 1.0f},
                          TileVertex{bb.x, y1, bb.z, uv.u1, uv.v0, layer, back, 1.0f},
                          TileVertex{ba.x, y1, ba.z, uv.u0, uv.v0, layer, back, 1.0f});
            }
            const Vec2f lo = a_left ? ao : bo, ro = a_left ? bo : ao;
            push_quad(TileVertex{lo.x, cg.yt, lo.z, u_of(sl, cap_uv), cap_uv.v0, cap_layer, cfg.top_shade, 1.0f},
                      TileVertex{ro.x, cg.yt, ro.z, u_of(sr, cap_uv), cap_uv.v0, cap_layer, cfg.top_shade, 1.0f},
                      TileVertex{r.x, cg.yt, r.z, u_of(sr, cap_uv), cap_uv.v1, cap_layer, cfg.top_shade, 1.0f},
                      TileVertex{l.x, cg.yt, l.z, u_of(sl, cap_uv), cap_uv.v1, cap_layer, cfg.top_shade, 1.0f});
            const Vertex sb{l.x, cg.yb, l.z, 0, 0, 1}, sr2{r.x, cg.yb, r.z, 0, 0, 1};
            const Vertex st{r.x, cg.yt, r.z, 0, 0, 1}, sl2{l.x, cg.yt, l.z, 0, 0, 1};
            auto& sc = ctx_.out->shadow_casters;
            sc.push_back(sb); sc.push_back(sr2); sc.push_back(st);
            sc.push_back(sb); sc.push_back(st); sc.push_back(sl2);
        }
        if (k.convex) return;
        const Vec2f e_in = cg.at(1.5707963f, 0.0f), e_out = cg.at(1.5707963f, thick);
        const Vec2f el = k.d < 0 ? e_out : e_in, er = k.d < 0 ? e_in : e_out;
        for (int lv = 0; lv < cg.levels; ++lv) {
            const std::uint16_t e = level_tile[static_cast<std::size_t>(lv)];
            if (!e) continue;
            const UvRect uv = uv_of(e);
            const float layer = layer_of(e, true);
            const float y0 = cg.yb + static_cast<float>(lv) * kCell, y1 = y0 + kCell;
            const float sh = cfg.south_shade;
            const float sh_b = lv == 0 ? sh * cfg.base_shade : sh;
            push_quad(TileVertex{el.x, y0, el.z, uv.u0, uv.v1, layer, sh_b, 1.0f},
                      TileVertex{er.x, y0, er.z, uv.u1, uv.v1, layer, sh_b, 1.0f},
                      TileVertex{er.x, y1, er.z, uv.u1, uv.v0, layer, sh, 1.0f},
                      TileVertex{el.x, y1, el.z, uv.u0, uv.v0, layer, sh, 1.0f});
        }
    }

    void build(const Corner& k) {
        CurveGeom cg;
        cg.x_lo = std::min(k.x_first, k.x_last);
        cg.x_hi = std::max(k.x_first, k.x_last);
        cg.levels = k.top - k.base;
        cg.d = static_cast<float>(k.d);
        cg.convex = k.convex;
        cg.xa = static_cast<float>(k.d < 0 ? k.x_first + 1 : k.x_first) * kCell;
        cg.xb = static_cast<float>(k.d < 0 ? k.x_last : k.x_last + 1) * kCell;
        cg.za = static_cast<float>(k.run_gz + 1) * kCell;
        const float width = std::abs(cg.xa - cg.xb);
        const int end = k.convex ? k.end_gz : k.last_gz;
        const float depth = static_cast<float>(std::abs(end - k.run_gz)) * kCell;
        const float radius = k.circular ? (width * width + depth * depth) / (2.0f * depth) : 0.0f;
        cg.rx = k.circular ? radius : width;
        cg.rz = k.circular ? radius : depth;
        cg.zb = k.convex ? cg.za - cg.rz : cg.za + cg.rz;
        cg.sweep = k.circular ? 2.0f * std::atan2(depth, width) : 1.5707963f;
        cg.yb = static_cast<float>(k.base) * kCell;
        cg.yt = static_cast<float>(k.top) * kCell;

        if (!k.convex) build_concave_floor(k, cg);
        else build_convex_floor(k, cg);

        const int join_x = k.x_first - k.d;
        if (join_x >= 0 && join_x < ctx_.w) {
            GridCell& jg = ctx_.at(join_x, k.run_gz);
            if (jg.top == k.top && !jg.round) {
                const Side join_side = k.d < 0 ? Side::West : Side::East;
                jg.hide_sides |= static_cast<std::uint8_t>(1u << static_cast<int>(join_side));
            }
        }

        std::vector<float> s_of(CurveGeom::kDense + 1, 0.0f);
        for (int i = 1; i <= CurveGeom::kDense; ++i) {
            const Vec2f p = cg.at(cg.sweep * static_cast<float>(i - 1) / CurveGeom::kDense, 0.0f);
            const Vec2f q = cg.at(cg.sweep * static_cast<float>(i) / CurveGeom::kDense, 0.0f);
            s_of[static_cast<std::size_t>(i)] =
                s_of[static_cast<std::size_t>(i - 1)] + std::hypot(q.x - p.x, q.z - p.z);
        }
        const float total = s_of[CurveGeom::kDense];
        std::vector<float> stops;
        for (int i = 0; static_cast<float>(i) * kStep < total; ++i) stops.push_back(static_cast<float>(i) * kStep);
        stops.push_back(total);
        const int pieces = static_cast<int>(std::ceil(total / kCell));

        const std::vector<std::uint16_t> level_tile = select_curve_wall_tiles(k, cg, s_of, total, pieces);
        emit_curve_wall(k, cg, s_of, stops, pieces, level_tile);
    }
};

}  // namespace

void emit_round_corners(TerrainBuildCtx& ctx) {
    CornerBuilder(ctx).run();
}

}  // namespace log2v::detail
