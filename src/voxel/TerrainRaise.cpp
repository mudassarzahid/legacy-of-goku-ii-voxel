// The column grid of a map on its walk map's plan (HeightModel::planned).
//
// The object passes of TerrainGrid.cpp run on the map laid level, where height
// and depth cannot be mixed up. This lifts what they built onto the plan and
// puts the ground under it: a column per cell, as high as the plan says, with
// its own art. Painted rock is no column: TerrainSlopes.cpp sculpts it.
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdlib>
#include <iterator>
#include <map>
#include <set>
#include <utility>
#include <vector>

#include "voxel/GroundPattern.h"
#include "voxel/PlanRim.h"
#include "voxel/TerrainInternal.h"

namespace log2v::detail {
namespace {

using Kind = PlanCell::Kind;

constexpr std::array<std::pair<int, int>, 4> kNeighbours{{{0, -1}, {0, 1}, {-1, 0}, {1, 0}}};

class PlanGrid {
public:
    PlanGrid(TerrainBuildCtx& objects, TerrainBuildCtx& ctx) : level_(objects), ctx_(ctx), w_(ctx.w), h_(ctx.h) {}

    void build() {
        raise_objects();
        find_grounds();
        for (int z = 0; z < h_; ++z) {
            for (int x = 0; x < w_; ++x) place_ground(x, z);
        }
    }

private:
    static std::size_t u(int i) { return static_cast<std::size_t>(i); }
    int id(int x, int z) const { return z * w_ + x; }
    bool inside(int x, int z) const { return x >= 0 && z >= 0 && x < w_ && z < h_; }
    const ArtCell& art_cell(int i) const { return ctx_.hm.at(ctx_.x0 + i % w_, ctx_.y0 + i / w_); }
    PlanCell plan(int x, int z) const { return ctx_.hm.plan_at(ctx_.x0 + x, ctx_.y0 + z); }
    // Part of an object: it stands on the ground instead of being it.
    bool is_object(const GridCell& g) const { return g.top > 0 && g.art >= 0 && art_cell(g.art).stood; }

    // Every level of an object goes up by the ground it stands on.
    void raise_objects() {
        for (const auto& [key, art] : level_.faces) {
            const auto gx = static_cast<int>(static_cast<std::uint32_t>(key >> 32));
            const auto gz = static_cast<int>(static_cast<std::uint32_t>(key) >> 8);
            ctx_.faces[face_key(gx, gz, static_cast<int>(key & 0xFFu) + art_cell(art).ground)] = art;
        }
        ctx_.cards = level_.cards;
        for (TerrainCard& c : ctx_.cards) c.level += art_cell(id(c.x, c.y)).ground;
        for (const auto& [key, count] : level_.level_counts) ctx_.level_counts[key] = count;
        for (const auto& [key, count] : level_.height_level_counts) ctx_.height_level_counts[key] = count;
        for (std::size_t i = 0; i < ctx_.grid.size(); ++i) {
            const GridCell& g = level_.grid[i];
            if (!is_object(g)) continue;
            GridCell& up = ctx_.grid[i];
            up = g;
            up.top = static_cast<std::int16_t>(g.top + art_cell(g.art).ground);
            up.roof_from = static_cast<std::int16_t>(g.roof_from + art_cell(g.art).ground);
        }
    }

    // ---- ground ---------------------------------------------------------------

    // The cell's own art, where the level map shows ground there.
    int own_art(int x, int z) const {
        const GridCell& g = level_.at(x, z);
        return g.top == 0 && g.art >= 0 && !g.fill ? g.art : -1;
    }

    // Level with each other, or on one slope.
    static bool same_ground(const PlanCell& a, const PlanCell& b) { return std::abs(a.level - b.level) <= (a.ramp && b.ramp ? 1 : 0); }

    // The layer that shows at a cell: a plateau's ground is painted on the one over the
    // walker where it hides him.
    int shown_layer(const WorldCell& cell) const {
        const auto top = std::find_if(ctx_.wall_layers.rbegin(), ctx_.wall_layers.rend(), [&](int bg) { return cell.entry[bg] != 0; });
        return top != ctx_.wall_layers.rend() ? *top : ctx_.ground;
    }
    // Plain ground is one still tile with nothing drawn on it. 0: this is none.
    std::uint16_t plain_tile(int x, int z) const {
        const PlanCell p = plan(x, z);
        if ((p.kind != Kind::Floor && p.kind != Kind::Land) || (p.kind == Kind::Floor && p.ramp) || p.painted || p.borrowed || own_art(x, z) != id(x, z)) return 0;
        const ArtCell& a = art_cell(id(x, z));
        const WorldCell* cell = ctx_.art[u(id(x, z))];
        if (a.prop >= 0 || a.tree >= 0 || a.stood || !cell) return 0;
        if (std::any_of(ctx_.light_layers.begin(), ctx_.light_layers.end(), [&](int bg) { return cell->entry[bg] != 0; })) return 0;
        const int layer = shown_layer(*cell);
        const std::uint16_t tile = cell->entry[layer];
        if (tile == 0 || ctx_.is_animated(tile) || (layer != ctx_.ground && ctx_.opacity(tile) < 64)) return 0;
        return tile;
    }

    // The ground of a map, told apart by the colour of its tiles: grass, sand, a path. Its
    // plain cells give a pattern that goes on with it over any distance.
    struct Ground {
        std::vector<GroundPatternSample> cells;
        std::array<int, 3> rgb{};
        GroundPattern pattern;
        bool lends = false;
    };
    static constexpr std::size_t kField = 40;  // cells of one that has all of its pattern

    // Every ground of the map, and which of them each cell would borrow.
    void find_grounds() {
        std::map<std::uint16_t, std::vector<GroundPatternSample>> tiles;
        for (int i = 0; i < w_ * h_; ++i) {
            const std::uint16_t tile = plain_tile(i % w_, i / w_);
            if (tile != 0) tiles[tile].push_back({ctx_.x0 + i % w_, ctx_.y0 + i / w_, tile, i});
        }
        std::vector<const std::vector<GroundPatternSample>*> by_count;
        for (const auto& [tile, cells] : tiles) by_count.push_back(&cells);
        std::stable_sort(by_count.begin(), by_count.end(), [](const auto* a, const auto* b) { return a->size() > b->size(); });
        for (const auto* cells : by_count) {
            std::array<int, 3> rgb{};
            ctx_.mean_rgb(cells->front().tile, &rgb);
            int ground = ground_of(rgb);
            if (ground < 0) {
                ground = static_cast<int>(grounds_.size());
                grounds_.push_back({{}, rgb, {}, false});
            }
            std::vector<GroundPatternSample>& all = grounds_[u(ground)].cells;
            all.insert(all.end(), cells->begin(), cells->end());
        }
        const bool snow = snow_lies();
        const std::vector<int> inside = count_inside();
        for (std::size_t k = 0; k < grounds_.size(); ++k) {
            Ground& g = grounds_[k];
            const int cells = static_cast<int>(g.cells.size());
            g.pattern.build(g.cells, g.cells.front().tile, g.cells.front().art, cells / kSeen);
            if (ctx_.tile_rgba) {
                const std::set<std::uint16_t> odd = odd_tiles(g.cells, [&](std::uint16_t tile) { return ctx_.tile_px(tile); });
                g.pattern.leave_out([&](std::uint16_t tile) { return odd.count(tile) != 0; });
            }
            g.lends = inside[k] >= kFewest && inside[k] * kEdges >= cells && (snow || !is_grey(g.rgb));
        }
        // Where none is wide enough, the widest lends all the same.
        if (std::none_of(grounds_.begin(), grounds_.end(), [](const Ground& g) { return g.lends; })) {
            const auto least = [&](const Ground& a, const Ground& b) { return (is_grey(a.rgb) ? 0 : a.cells.size()) < (is_grey(b.rgb) ? 0 : b.cells.size()); };
            const auto widest = std::max_element(grounds_.begin(), grounds_.end(), least);
            if (widest != grounds_.end() && !is_grey(widest->rgb)) widest->lends = true;
        }
        ground_ = nearest_ground();
        find_ground_behind_models();
        go_on_from_lenders();
        settle_terraces();
    }
    static constexpr int kFewest = 6;  // cells inside it
    static constexpr int kEdges = 4;   // tiles where one ground goes over into another lie side by side at most
    static constexpr int kSeen = 2;    // times a map shows each tile of a pattern

    // Per ground, how many of its cells lie inside it, others of it all round.
    std::vector<int> count_inside() const {
        std::vector<int> of(u(w_ * h_), -1), inside(grounds_.size(), 0);
        for (std::size_t g = 0; g < grounds_.size(); ++g) {
            for (const GroundPatternSample& p : grounds_[g].cells) of[u(p.art)] = static_cast<int>(g);
        }
        for (int i = 0; i < w_ * h_; ++i) {
            if (of[u(i)] < 0) continue;
            const int x = i % w_, z = i / w_;
            const auto same = std::count_if(kNeighbours.begin(), kNeighbours.end(), [&](const std::pair<int, int>& d) {
                return this->inside(x + d.first, z + d.second) && of[u(id(x + d.first, z + d.second))] == of[u(i)];
            });
            inside[u(of[u(i)])] += same >= 3;
        }
        return inside;
    }

    // The ground of a colour, -1: none yet. Tiles of one lie within 40 of each other
    // (red, green and blue together), of pale and dark sand 80 apart. Two shades of one earth
    // are a little further apart, but by as much in all three.
    int ground_of(const std::array<int, 3>& rgb) const {
        constexpr int kSame = 41, kShade = 60, kHue = 12;
        int best = -1, nearest = kShade;
        for (std::size_t g = 0; g < grounds_.size(); ++g) {
            std::array<int, 3> apart{};
            int far = 0, hue = 0;
            for (std::size_t c = 0; c < 3; ++c) {
                apart[c] = rgb[c] - grounds_[g].rgb[c];
                far += std::abs(apart[c]);
            }
            for (std::size_t c = 0; c < 3; ++c) hue += std::abs(3 * apart[c] - (apart[0] + apart[1] + apart[2])) / 3;
            if (far >= nearest || (far >= kSame && hue >= kHue)) continue;
            nearest = far;
            best = static_cast<int>(g);
        }
        return best;
    }

    // Ground without any colour is a road or a paved square, but where white lies on the
    // rock too: on 3.6 .. 20% of its pixels on the snow maps, at most 0.2% on those with
    // roads.
    static bool is_grey(const std::array<int, 3>& rgb) {
        constexpr int kGrey = 5;
        const auto [least, most] = std::minmax({rgb[0], rgb[1], rgb[2]});
        return (most - least) * kGrey < most || most < kGrey;  // or black: nothing at all
    }
    bool snow_lies() const {
        constexpr int kWhite = 200, kPale = 7, kShare = 50;
        if (!ctx_.tile_rgba) return true;
        int white = 0, all = 0;
        for (int i = 0; i < w_ * h_; ++i) {
            const WorldCell* cell = ctx_.art[u(i)];
            if (!cell || !plan(i % w_, i / w_).painted) continue;
            const auto layer = std::find_if(ctx_.wall_layers.begin(), ctx_.wall_layers.end(), [&](int bg) { return cell->entry[bg] != 0; });
            const std::uint16_t entry = cell->entry[layer != ctx_.wall_layers.end() ? *layer : ctx_.ground];
            if (entry == 0) continue;
            const std::uint8_t* px = ctx_.tile_px(entry);
            for (int p = 0; p < 64; ++p, px += 4) {
                const auto [least, most] = std::minmax({px[0], px[1], px[2]});
                all += px[3] != 0;
                white += px[3] != 0 && most > kWhite && (most - least) * kPale < most;
            }
        }
        return all == 0 || white * kShare > all;
    }

    // What hides the floor behind the edge of a plateau is that one's ground, not the floor's.
    bool shows_top(int i) const { return art_cell(i).under_top && shown_layer(*ctx_.art[u(i)]) != ctx_.ground; }

    // Per cell, the nearest ground: one at its own level, else one he never walks on, for
    // so is most of what borrows, else one of the wide ones.
    std::vector<int> nearest_ground() const {
        constexpr std::size_t kWideShare = 4;
        std::size_t widest = 0;
        for (const Ground& g : grounds_) widest = std::max(widest, g.lends ? g.cells.size() : 0);
        std::vector<int> nearest(u(w_ * h_), -1), from;
        for (std::size_t g = 0; g < grounds_.size(); ++g) {
            if (!grounds_[g].lends) continue;
            for (const GroundPatternSample& p : grounds_[g].cells) {
                if (shows_top(p.art)) continue;
                nearest[u(p.art)] = static_cast<int>(g);
                from.push_back(p.art);
            }
        }
        const auto spread = [&](std::vector<int>* field, std::vector<int> queue, bool same_level) {
            for (std::size_t head = 0; head < queue.size(); ++head) {
                const int x = queue[head] % w_, z = queue[head] / w_;
                for (const auto& [dx, dz] : kNeighbours) {
                    if (!inside(x + dx, z + dz)) continue;
                    const int k = id(x + dx, z + dz);
                    const PlanCell to = plan(x + dx, z + dz);
                    if ((*field)[u(k)] >= 0 || to.kind == Kind::Void || (same_level && !same_ground(to, plan(x, z)))) continue;
                    (*field)[u(k)] = (*field)[u(queue[head])];
                    queue.push_back(k);
                }
            }
        };
        spread(&nearest, from, true);
        for (const bool blocked : {true, false}) {
            std::vector<int> reach(nearest.size(), -1), lenders;
            for (int i = 0; i < w_ * h_; ++i) {
                if (nearest[u(i)] < 0) continue;
                const std::size_t cells = grounds_[u(nearest[u(i)])].cells.size();
                if (blocked ? plan(i % w_, i / w_).kind != Kind::Land || cells < kField : cells * kWideShare < widest) continue;
                reach[u(i)] = nearest[u(i)];
                lenders.push_back(i);
            }
            spread(&reach, std::move(lenders), false);
            for (std::size_t i = 0; i < nearest.size(); ++i) {
                if (nearest[i] < 0) nearest[i] = reach[i];
            }
        }
        return nearest;
    }

    // Ground beyond a wall is that of the plateau or valley it goes on from.
    void go_on_from_lenders() {
        lent_.assign(ground_.size(), 0);
        std::map<int, int> round;  // lender -> ground
        for (int i = 0; i < w_ * h_; ++i) {
            const PlanCell p = plan(i % w_, i / w_);
            const int x = i % w_ + p.lend_x, z = i / w_ + p.lend_y;
            if (!p.borrowed || !inside(x, z) || plan(x, z).kind == Kind::Rock) continue;
            const auto [it, fresh] = round.try_emplace(id(x, z), -1);
            if (fresh) it->second = ground_round(x, z);
            if (it->second < 0) continue;
            ground_[u(i)] = it->second;
            lent_[u(i)] = 1;
        }
    }

    // What most of the ground round a cell is, -1: nothing that lends any.
    int ground_round(int x, int z) const {
        constexpr int kReach = 6, kFew = 4;  // cells
        std::vector<int> cells(grounds_.size(), 0);
        const PlanCell here = plan(x, z);
        for (int dz = -kReach; dz <= kReach; ++dz) {
            for (int dx = -kReach; dx <= kReach; ++dx) {
                if (!inside(x + dx, z + dz)) continue;
                const PlanCell there = plan(x + dx, z + dz);
                const WorldCell* cell = ctx_.art[u(id(x + dx, z + dz))];
                std::array<int, 3> rgb{};
                if (!cell || there.kind != here.kind || there.painted || !same_ground(there, here) || !ctx_.mean_rgb(cell->entry[shown_layer(*cell)], &rgb)) continue;
                if (const int ground = ground_of(rgb); ground >= 0 && grounds_[u(ground)].lends) ++cells[u(ground)];
            }
        }
        const auto most = std::max_element(cells.begin(), cells.end());
        return most != cells.end() && *most >= kFew ? static_cast<int>(most - cells.begin()) : -1;
    }

    // A terrace that borrows its ground takes one for all of it: what it mostly goes on
    // from, else the widest of those near enough to lend it some.
    void settle_terraces() {
        const auto borrows = [&](int i) {
            const PlanCell p = plan(i % w_, i / w_);
            return p.borrowed && p.kind != Kind::Void && ground_[u(i)] >= 0;
        };
        std::vector<std::uint8_t> seen(u(w_ * h_), 0);
        for (int start = 0; start < w_ * h_; ++start) {
            if (seen[u(start)] || !borrows(start)) continue;
            std::vector<int> terrace{start};
            seen[u(start)] = 1;
            std::map<int, std::size_t> lent, near;  // ground -> cells
            for (std::size_t head = 0; head < terrace.size(); ++head) {
                const int i = terrace[head], x = i % w_, z = i / w_;
                ++(lent_[u(i)] != 0 ? lent : near)[ground_[u(i)]];
                for (const auto& [dx, dz] : kNeighbours) {
                    if (!inside(x + dx, z + dz)) continue;
                    const int k = id(x + dx, z + dz);
                    if (seen[u(k)] || !borrows(k) || std::abs(plan(x + dx, z + dz).terrace - plan(x, z).terrace) >= 1.0f) continue;
                    seen[u(k)] = 1;
                    terrace.push_back(k);
                }
            }
            int chosen = -1;
            for (const auto& [ground, cells] : near) {
                if (cells * 10 < terrace.size()) continue;
                if (chosen < 0 || grounds_[u(ground)].cells.size() > grounds_[u(chosen)].cells.size()) chosen = ground;
            }
            if (!lent.empty()) {
                chosen = std::max_element(lent.begin(), lent.end(), [](const auto& a, const auto& b) { return a.second < b.second; })->first;
            }
            for (const int i : terrace) {
                if (chosen >= 0) ground_[u(i)] = chosen;
            }
        }
    }

    void place_ground(int x, int z) {
        GridCell& g = ctx_.at(x, z);
        const int i = id(x, z);
        const PlanCell p = plan(x, z);
        if (is_object(g) || p.kind == Kind::Void || (art_cell(i).kind == ArtCell::Unknown && !hangs(p))) return;
        const GridCell& level = level_.at(x, z);
        g = GridCell{};
        g.top = hangs(p) ? std::int16_t{0} : p.level;
        if (p.painted) count_rock(i);
        // Without cliffs of any kind on the map, what is painted as steep is masonry (2/35).
        if (ctx_.use_cliffs && (p.kind == Kind::Rock || ctx_.hm.top_edge(ctx_.x0 + x, ctx_.y0 + z))) {
            g.art = i;
            g.rock_slope = true;
            if (p.borrowed || (!p.painted && is_leftover(i))) g.ground_art = borrowed_art(x, z);
            return;
        }
        if (p.from_x != 0 || p.from_y != 0) {
            g.art = i;
            g.hide_over = true;
            return;
        }
        if (const int own = own_art(x, z); own >= 0 && !art_cell(i).groundless && !is_leftover(i)) {
            g.art = own;
            g.hide_over = level.hide_over || art_cell(i).under_top;
            return;
        }
        g.art = ground_behind_wall(i);
        if (g.art < 0) g.art = borrowed_art(x, z);
        g.fill = g.hide_over = g.art < 0 || shown_layer(*ctx_.art[u(g.art)]) == ctx_.ground;
        if (g.art < 0) g.art = i;
    }

    // Behind a wall that is painted over the ground's layer (ArtCell::own_pattern) that layer goes
    // on with the ground: a cell that shows the same tile by itself, -1 where none does.
    int ground_behind_wall(int i) {
        const WorldCell* cell = ctx_.art[u(i)];
        if (!art_cell(i).own_pattern || !cell || cell->entry[ctx_.ground] == 0) return -1;
        if (bare_.empty()) {
            bare_.emplace(std::uint16_t{0}, -1);
            for (int k = 0; k < w_ * h_; ++k) {
                const WorldCell* shown = ctx_.art[u(k)];
                if (shown && shown_layer(*shown) == ctx_.ground && own_art(k % w_, k / w_) == k) bare_.try_emplace(shown->entry[ctx_.ground], k);
            }
        }
        const auto found = bare_.find(cell->entry[ctx_.ground]);
        return found == bare_.end() ? -1 : found->second;
    }

    // What the ground's own layer holds under a top, 0: only half a tile, or none.
    std::uint16_t tile_under_top(int i) const {
        const WorldCell* cell = ctx_.art[u(i)];
        if (!cell) return 0;
        std::uint16_t under = cell->entry[ctx_.ground];
        for (const int bg : ctx_.wall_layers) {
            if (cell->entry[bg] != 0 && (ctx_.over_mask & (1u << bg)) == 0 && ctx_.painted(cell->entry[bg]) >= kCovered) under = cell->entry[bg];
        }
        return under != 0 && ctx_.painted(under) == 64 ? under : std::uint16_t{0};
    }

    // How unlike in hue two colours are, however light: a kerb and the same in the shade are alike.
    static float hue_apart(const std::array<int, 3>& a, const std::array<int, 3>& b) {
        const auto all = [](const std::array<int, 3>& c) { return static_cast<float>(std::max(c[0] + c[1] + c[2], 1)); };
        float apart = 0;
        for (std::size_t c = 0; c < 3; ++c) apart += std::abs(static_cast<float>(a[c]) / all(a) - static_cast<float>(b[c]) / all(b));
        return apart;
    }

    // Where a model hides the ground, its own layer has it: the lawn goes on up to a wall, though the
    // pavement before that is nearer. What lies nowhere in the open goes with what it is most like of
    // that beside it.
    void find_ground_behind_models() {
        struct Hidden {
            int cell;
            std::array<int, 3> rgb;
        };
        std::vector<Hidden> open;
        std::vector<std::uint8_t> known(u(w_ * h_), 0);
        for (int i = 0; i < w_ * h_; ++i) {
            const ArtCell& a = art_cell(i);
            if (a.prop < 0 || !a.under_top || ground_[u(i)] < 0) continue;
            std::array<int, 3> rgb{};
            const std::uint16_t under = tile_under_top(i);
            const int own = under != 0 && ctx_.mean_rgb(under, &rgb) ? ground_of(rgb) : -1;
            if (own >= 0 && std::any_of(grounds_[u(own)].cells.begin(), grounds_[u(own)].cells.end(), [&](const GroundPatternSample& p) { return p.tile == under; })) {
                ground_[u(i)] = own;
                known[u(i)] = 1;
            } else {
                open.push_back({i, rgb});
            }
        }
        for (bool more = true; more;) {
            std::vector<std::pair<int, int>> found;
            for (const Hidden& hidden : open) {
                const int x = hidden.cell % w_, z = hidden.cell / w_;
                int best = -1;
                for (const auto& [dx, dz] : kNeighbours) {
                    if (known[u(hidden.cell)] != 0 || !inside(x + dx, z + dz) || known[u(id(x + dx, z + dz))] == 0) continue;
                    const int beside = ground_[u(id(x + dx, z + dz))];
                    if (best < 0 || hue_apart(hidden.rgb, grounds_[u(beside)].rgb) < hue_apart(hidden.rgb, grounds_[u(best)].rgb)) best = beside;
                }
                if (best >= 0) found.emplace_back(hidden.cell, best);
            }
            for (const auto& [cell, ground] : found) {
                ground_[u(cell)] = ground;
                known[u(cell)] = 1;
            }
            more = !found.empty();
        }
    }

    // Under a top the ground's own layer may hold anything, or nothing, for the game never
    // shows it: such a tile is no ground or only half of one, or of another kind than what
    // lies round it at its level.
    bool is_leftover(int i) const {
        const WorldCell* cell = ctx_.art[u(i)];
        if (!art_cell(i).under_top || !cell || ground_[u(i)] < 0) return false;
        int cover = 0;
        for (const int bg : ctx_.wall_layers) {
            if (cell->entry[bg] != 0 && (ctx_.over_mask & (1u << bg)) != 0) cover = std::max(cover, ctx_.painted(cell->entry[bg]));
        }
        std::array<int, 3> rgb{};
        const std::uint16_t under = tile_under_top(i);
        return cover >= kCovered && (under == 0 || !ctx_.mean_rgb(under, &rgb) || ground_of(rgb) != ground_[u(i)]);
    }
    static constexpr int kCovered = 48;  // px of a cell

    // The ground a cell borrows, -1 where the map has none to lend.
    int borrowed_art(int x, int z) const {
        const int ground = ground_[u(id(x, z))];
        return ground >= 0 ? grounds_[u(ground)].pattern.art_at(ctx_.x0 + x, ctx_.y0 + z) : -1;
    }

    // The area's rock, for the sides no art is drawn for (prepare_rock_and_cliffs).
    void count_rock(int i) {
        const WorldCell* cell = ctx_.art[u(i)];
        if (!cell) return;
        bool on_layer = false;
        for (const int bg : ctx_.wall_layers) {
            if (!cell->entry[bg] || (ctx_.over_mask & (1u << bg)) != 0) continue;
            ++ctx_.rock_counts[cell->entry[bg]];
            on_layer = true;
        }
        if (!on_layer && cell->entry[ctx_.ground]) ++ctx_.rock_counts[cell->entry[ctx_.ground]];
    }

    TerrainBuildCtx& level_;  // the objects on level ground
    TerrainBuildCtx& ctx_;
    const int w_, h_;
    std::vector<Ground> grounds_;
    std::vector<int> ground_;         // per cell: the one it borrows
    std::vector<std::uint8_t> lent_;  // per cell: PlanCell::lend_x names it
    std::map<std::uint16_t, int> bare_;  // tile of the ground's layer -> a cell with nothing on it
};

}  // namespace

void raise_onto_plan(TerrainBuildCtx& objects, TerrainBuildCtx& ctx) { PlanGrid(objects, ctx).build(); }

}  // namespace log2v::detail
