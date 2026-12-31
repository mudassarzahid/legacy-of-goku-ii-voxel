// Which trees of the pack replace detected trees and painted forests.
#include <algorithm>
#include <array>
#include <bitset>
#include <climits>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iterator>
#include <map>
#include <unordered_map>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "core/Hash.h"
#include "core/StageClock.h"
#include "render/PropScreens.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"
#include "render/TerrainBuild.h"
#include "render/TerrainMatch.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"
#include "voxel/TileColour.h"

namespace log2v {
namespace {

void pick_tree_variant(int x_px, int foot, int floor_abs, std::size_t count, bool rotate,
                       std::size_t* variant_out, float* facing_out) {
    std::uint32_t h = static_cast<std::uint32_t>(x_px) * 73856093u ^
                      static_cast<std::uint32_t>(foot) * 19349663u ^
                      static_cast<std::uint32_t>(floor_abs) * 83492791u;
    h ^= h >> 16;
    h *= 0x7feb352du;
    h ^= h >> 15;
    *variant_out = h % count;
    *facing_out = rotate ? static_cast<float>(((h >> 8) & 3u) * 90u) : 0.0f;
}

// The variant whose height best fits `height_px` (crown top to foot).
std::size_t fit_tree_variant(const ForestOverride& ov, float height_px, std::size_t fallback) {
    std::size_t best = fallback;
    float best_err = 1e9f;
    for (std::size_t i = 0; i < ov.models.size(); ++i) {
        if (!ov.models[i]) continue;
        const float err = std::abs(static_cast<float>(ov.models[i]->size_z) * ov.scale - height_px);
        if (err < best_err) {
            best_err = err;
            best = i;
        }
    }
    return best;
}

// A crown drawn over a standing wall's face is a tree in front of that wall
// (area 79's south wall, the trunks past the map's edge): with
// no foot cell to stand on, it stands on the wall's floor, not its top.
int wall_foot_lift(const ArtCell& a) {
    return (a.kind == ArtCell::Face && a.stood) ? a.base : a.lift;
}

// Tiles a forest's floor lies below the walker's plane when the game paints
// its canopy on the ground layer: the model's height, so the crowns' tops are
// flush with the walker's plane as in the picture and the rim he stands on
// reads as the edge of a higher plane. The trees keep the foot's projected
// row, so the crowns' projection does not depend on this depth.
int ground_canopy_sink(const ForestOverride& ov) {
    int top = 0;
    for (const auto& m : ov.models) top = std::max(top, m->size_z);
    const float top_tiles = static_cast<float>(top) * ov.scale / 8.0f;
    return std::clamp(static_cast<int>(std::lround(top_tiles)), 0, HeightModel::kMaxForestSink);
}

// The game blocks a tree's walk cells at its collision box, which can sit a few rows above the
// drawn foot: a gorge pine's lowest boughs hang over open ground south of it, its crown over the
// cliff beside it. A model that replaces the tree hides that too: the over-walker art 4-connected
// to the tree's cells, up to kHangRows below its foot, owned by no other tree or prop.
void hide_hanging_tree_art(const WorldMap& world, const HeightModel& heights, int ti,
                           int rx, int ry, int span, std::vector<std::uint8_t>* hide_layers,
                           std::vector<std::uint16_t>* read_tiles) {
    constexpr int kHangRows = 5;
    constexpr int kSideReach = 2;
    const TreeProp& tree = heights.trees()[static_cast<std::size_t>(ti)];
    const int x0 = std::max(rx, tree.x_min - kSideReach);
    const int x1 = std::min(rx + span - 1, tree.x_max + kSideReach);
    const int y0 = std::max(ry, tree.y_min);
    const int y1 = std::min(ry + span - 1, tree.foot + kHangRows - 1);
    if (x0 > x1 || y0 > y1) return;
    const int bw = x1 - x0 + 1, bh = y1 - y0 + 1;
    const int ground = world.ground_layer();
    auto over_art = [&](int wx, int wy) -> std::uint8_t {
        const WorldCell* cell = world.cell(wx, wy);
        if (!cell) return 0;
        std::uint8_t mask = 0;
        for (int bg = 0; bg < 4; ++bg) {
            if (bg == ground || !cell->entry[bg] || !world.world_layer(bg) || world.light_layer(bg) ||
                !world.over_layer(bg)) {
                continue;
            }
            mask |= static_cast<std::uint8_t>(1u << bg);
        }
        return mask;
    };
    std::vector<std::uint8_t> state(static_cast<std::size_t>(bw * bh), 0);  // 1 tree, 2 hang
    std::vector<int> stack;
    for (int wy = y0; wy <= y1; ++wy) {
        for (int wx = x0; wx <= x1; ++wx) {
            if (!heights.inside(wx, wy) || heights.at(wx, wy).tree != ti) continue;
            state[static_cast<std::size_t>((wy - y0) * bw + (wx - x0))] = 1;
            stack.push_back((wy - y0) * bw + (wx - x0));
        }
    }
    while (!stack.empty()) {
        const int j = stack.back();
        stack.pop_back();
        const int lx = j % bw, ly = j / bw;
        const int next[4][2] = {{lx - 1, ly}, {lx + 1, ly}, {lx, ly - 1}, {lx, ly + 1}};
        for (const auto& p : next) {
            if (p[0] < 0 || p[1] < 0 || p[0] >= bw || p[1] >= bh) continue;
            const int k = p[1] * bw + p[0];
            if (state[static_cast<std::size_t>(k)]) continue;
            const int wx = x0 + p[0], wy = y0 + p[1];
            if (!heights.inside(wx, wy)) continue;
            const ArtCell& a = heights.at(wx, wy);
            if (a.tree >= 0 || a.prop >= 0) continue;
            const std::uint8_t mask = over_art(wx, wy);
            if (!mask) continue;
            state[static_cast<std::size_t>(k)] = 2;
            stack.push_back(k);
            if (hide_layers->empty()) hide_layers->assign(static_cast<std::size_t>(span * span), 0);
            (*hide_layers)[static_cast<std::size_t>((wy - ry) * span + (wx - rx))] |= mask;
            const WorldCell* cell = world.cell(wx, wy);
            for (int bg = 0; bg < 4; ++bg) {
                if (mask & (1u << bg)) read_tiles->push_back(static_cast<std::uint16_t>(cell->entry[bg] & 0x3FFu));
            }
        }
    }
}

// The tree crowns that the canopy tiles of the pack's forests vote for.
class CrownStamps {
public:
    explicit CrownStamps(const std::vector<ForestOverride>& forests) : forests_(forests) {}

    // Two entries voting for one crown centre read one stamp two ways (the
    // Kame Island palm draws West City's crown over a trunk of its own):
    // only the entry with the most votes stands there.
    void vote(int forest, int cx, int cy, int votes) {
        if (votes < forests_[static_cast<std::size_t>(forest)].min_votes) return;
        Crown& crown = crowns_[{cx, cy}];
        if (votes > crown.votes) crown = {votes, forest, false};
    }
    // A big standalone crown is built from another entry's canopy stamps
    // (the jungle's one-tree clearing crown holds two jungle
    // canopy cycles over the blue trunk): a crown centred inside a better
    // voted crown of another entry is part of that stamp and yields to it.
    void settle() {
        for (const auto& [at_a, a] : crowns_) {
            const int(&box)[4] = forests_[static_cast<std::size_t>(a.forest)].crown;
            for (auto& [at_b, b] : crowns_) {
                if (b.forest == a.forest || b.votes >= a.votes) continue;
                const int dx = at_b.first - at_a.first, dy = at_b.second - at_a.second;
                if (dx >= box[0] && dx <= box[2] && dy >= box[1] && dy <= box[3]) b.yields = true;
            }
        }
    }
    bool stands(int forest, int cx, int cy) const {
        const auto it = crowns_.find({cx, cy});
        return it != crowns_.end() && it->second.forest == forest && !it->second.yields;
    }
    int standing() const {
        return static_cast<int>(std::count_if(crowns_.begin(), crowns_.end(), [](const auto& c) { return !c.second.yields; }));
    }

private:
    struct Crown {
        int votes = 0, forest = -1;
        bool yields = false;
    };
    const std::vector<ForestOverride>& forests_;
    std::map<std::pair<int, int>, Crown> crowns_;  // by crown centre
};

// The ground of a forest's tree on a planned map: that of the highest leaves of
// its crown, those between the edge stones of a plateau aside. Higher ground drawn
// before the tree hides what is below; `brink` is the row it begins at, -1 if there
// is none, or if the tree, its roots or its shade are on it. `below`: its crown is
// painted as ground, which may go on under that; it is hidden altogether if it
// shows nothing of itself in the column of its trunk.
struct TreeGround {
    int row = 0;
    int brink = -1;
};

TreeGround find_tree_ground(const WorldMap& world, const HeightModel& heights, const std::vector<std::uint8_t>& pixels,
                            const ForestTileLookup& fl, const ForestOverride& ov, int cx, int cy, int foot, bool below) {
    // Whether a row of the trunk's column shows leaves, or else more of the tree.
    const auto shows = [&](int wy, bool leaves) {
        const WorldCell* cell = heights.inside(cx, wy) ? world.cell(cx, wy) : nullptr;
        for (int bg = 0; cell && bg < 4; ++bg) {
            const std::uint16_t e = cell->entry[bg];
            if (!e || !world.world_layer(bg) || world.light_layer(bg)) continue;
            const bool canopy = (fl.mask[e & 0x3FFu] & HeightModel::kForestCanopy) != 0;
            const bool other = (fl.mask[e & 0x3FFu] & HeightModel::kForestClear) != 0 || fl.tile_anchor[e & 0x3FFu].fi >= 0;
            if ((leaves ? canopy : other && !canopy) && !layer_occluded_above(world, pixels, cell, bg)) return true;
        }
        return false;
    };
    const auto edge = [&](int wy) {
        const PlanCell cell = heights.plan_at(cx, wy);
        return cell.kind == PlanCell::Kind::Land && !cell.object;
    };
    const auto own = [&](int wy) { return shows(wy, false) || (shows(wy, true) && !edge(wy)); };
    TreeGround g{cy + std::min(ov.crown[1], 0), -1};
    bool hidden = below && heights.inside(cx, cy) && heights.plan_at(cx, cy).kind != PlanCell::Kind::Void;
    for (int wy = g.row; wy <= foot && hidden; ++wy) hidden = !own(wy);
    while (g.row < cy && (!shows(g.row, true) || edge(g.row))) ++g.row;
    if (!heights.inside(cx, cy)) return g;
    if (hidden) g.brink = cy;
    for (int wy = g.row + 1; wy <= foot && heights.inside(cx, wy) && g.brink < 0; ++wy) {
        if (heights.at(cx, wy).lift <= heights.at(cx, g.row).lift + 1) continue;
        if (heights.plan_at(cx, wy).object || own(wy)) break;
        g.brink = wy;
    }
    return g;
}

// Finds the trees a painted forest stands for, hides the painting and lays the woodland's floor under them.
struct ForestMatcher {
    // What is read.
    const WorldMap& world;
    const HeightModel& heights;
    const std::vector<ForestOverride>& forests;
    const ForestTileLookup& fl;
    const std::vector<std::uint8_t>& tile_roles;
    const std::vector<std::uint64_t>& tile_sigs;
    const std::vector<std::uint8_t>& pixels;
    const std::bitset<kBgTiles>& animated;
    const int rx, ry, span, lod_x, lod_y, mesh_r;
    const std::vector<std::uint8_t>& merged;
    const std::uint32_t* tile_rgb;
    // What is written.
    std::vector<MatchedForestTree>* matched;
    std::vector<std::uint8_t>* hide_layers;
    std::vector<std::uint16_t>* ground_replace;
    std::vector<std::uint16_t>* read_tiles;

    static constexpr int kPastEdge = 8;  // tiles: an oak's crown over its trunk
    int ground = 0;
    bool has_extent = false;  // the view goes on past the map's edges
    int map_x0 = 0, map_y0 = 0, map_x1 = 0, map_y1 = 0;
    std::vector<PropClear> clear_walls{};

    struct VoteKey {
        int fi, cx, cy;
        bool operator<(const VoteKey& o) const {
            if (fi != o.fi) return fi < o.fi;
            if (cy != o.cy) return cy < o.cy;
            return cx < o.cx;
        }
    };
    struct VoteAccum {
        int votes = 0;
        int lift_sum = 0;
        float max_fade = 0.0f;
        bool has_over = false;
        bool has_trunk = false;
    };
    std::map<VoteKey, VoteAccum> votes{};
    std::vector<std::uint8_t> opaque_hidden{};
    std::vector<std::uint8_t> ground_forest{};
    std::uint16_t forest_floor = 0;
    GroundPattern forest_pattern{};
    CrownStamps crowns{forests};

    // One tree on its way into the world.
    struct Tree {
        float fade = 0.0f;
        int foot = 0;            // row
        float trunk_x = 0.0f;
        TreeGround ground_at{};
        bool on_sunken = false;  // on the floor of a lower forest
        int sink = 0;            // levels below what is painted
        float floor_y = 0.0f, floor_z = 0.0f;
        int floor_abs = 0;
    };
    // The painted roots of the trees that stand, cleared once it is known what lies round each.
    struct Roots {
        const ForestOverride* ov;
        VoteKey tree;
        int foot, floor_abs;
        std::uint16_t floor = 0;  // 0: the forest's own
        bool seen = false;        // bare ground touches them
    };
    std::vector<Roots> roots{};

    void run(bool ground_beyond, GroundPattern* biome_pattern_out) {
        ground = world.ground_layer();
        has_extent = ground_beyond && world.rom_extent(&map_x0, &map_y0, &map_x1, &map_y1);
        std::ranges::copy_if(heights.prop_clears(), std::back_inserter(clear_walls), &PropClear::has_clear_wall);
        count_votes();
        hide_crown_scraps();
        find_forest_floor();
        if (biome_pattern_out) *biome_pattern_out = forest_pattern;
        lay_forest_floor();
        stand_trees();
        clear_roots();
    }

private:
    bool tile_is_one_colour(std::uint16_t entry) const {
            if (!entry || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return false;
            const int t = entry & 0x3FF;
            if (animated.test(static_cast<std::size_t>(t))) return false;
            const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(t) * 256;
            for (int p = 0; p < 64; ++p) {
                if (px[p * 4 + 3] == 0 || px[p * 4] != px[0] || px[p * 4 + 1] != px[1] ||
                    px[p * 4 + 2] != px[2]) {
                    return false;
                }
            }
            return true;
    }

    bool tile_mostly_opaque(std::uint16_t entry) const {
            if (!entry || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return false;
            const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(entry & 0x3FF) * 256;
            int trans = 0;
            for (int p = 0; p < 64; ++p) {
                if (px[p * 4 + 3] == 0 && ++trans > 8) return false;
            }
            return true;
    }

    bool mean_rgb(std::uint16_t entry, int& mr, int& mg, int& mb) const {
            if (!entry || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return false;
            const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(entry & 0x3FFu) * 256;
            int sr = 0, sg = 0, sb = 0, cnt = 0;
            for (int p = 0; p < 64; ++p) {
                if (px[p * 4 + 3] == 0) continue;
                sr += px[p * 4];
                sg += px[p * 4 + 1];
                sb += px[p * 4 + 2];
                ++cnt;
            }
            if (!cnt) return false;
            mr = sr / cnt;
            mg = sg / cnt;
            mb = sb / cnt;
            return true;
    }

    bool in_clear_wall(int wx, int wy) const {
            for (const PropClear& pc : clear_walls) {
                if (wx >= pc.clear_wall_x0 && wx <= pc.clear_wall_x1 &&
                    wy >= pc.clear_wall_y0 && wy <= pc.clear_wall_y1) {
                    return true;
                }
            }
            return false;
    }

    // Every canopy tile names the crowns it may be part of; it is hidden, whatever stands there.
    void count_votes() {
        for (int wy = ry; wy < ry + span; ++wy) {
            for (int wx = rx; wx < rx + span; ++wx) {
                const ArtCell& a = heights.at(wx, wy);
                if (a.kind == ArtCell::Unknown || a.outside || a.prop >= 0 ||
                    (a.tree >= 0 && !merged[static_cast<std::size_t>(a.tree)]) || in_clear_wall(wx, wy)) {
                    continue;
                }
                const WorldCell* cell = world.cell(wx, wy);
                if (!cell) continue;
                std::uint8_t hidden = 0;
                bool cell_opaque = false;
                bool over_canopy_cover = false;
                bool cell_ground_forest = false;
                for (int bg = 0; bg < 4; ++bg) {
                    if (!world.world_layer(bg) || world.light_layer(bg)) continue;
                    const std::uint16_t e = cell->entry[bg];
                    if (!e) continue;
                    const int t = e & 0x3FF;
                    const bool is_canopy = fl.tile_forest[t] >= 0;
                    const ForestAnchorHit& ah = fl.tile_anchor[t];
                    if (!is_canopy && ah.fi < 0) continue;
                    if (layer_occluded_above(world, pixels, cell, bg)) continue;
                    if (is_canopy) {
                        if (bg == ground) {
                            cell_ground_forest = true;
                        } else {
                            hidden |= static_cast<std::uint8_t>(1u << bg);
                            if (tile_mostly_opaque(e)) cell_opaque = true;
                            if (world.over_layer(bg) &&
                                pixels.size() >= static_cast<std::size_t>(kBgTiles) * 256) {
                                const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(t) * 256;
                                int op = 0;
                                for (int p = 0; p < 64; ++p) op += px[p * 4 + 3] != 0;
                                if (op >= 32) over_canopy_cover = true;
                            }
                        }
                        read_tiles->push_back(static_cast<std::uint16_t>(t));
                    }
                    if (ah.fi >= 0) {
                        VoteAccum& acc = votes[VoteKey{ah.fi, wx - ah.dx, wy - ah.dy}];
                        ++acc.votes;
                        acc.lift_sum += wall_foot_lift(a);
                        acc.max_fade = std::max(
                            acc.max_fade, static_cast<float>(heights.frontier(wx, wy)) /
                                              static_cast<float>(HeightModel::kFrontierTiles));
                        if (world.over_layer(bg)) acc.has_over = true;
                        if (ah.trunk) acc.has_trunk = true;
                    }
                }
                // Under-walker wall art occluded behind a replaced over-walker
                // forest canopy on a flat blocked cell never showed in 2D; hiding
                // it keeps flat rock smears off the woodland floor under 3D trees.
                if (over_canopy_cover && a.kind == ArtCell::Deco && !a.stood &&
                    world.walk(wx, wy) == Walk::Blocked) {
                    for (int bg = 0; bg < 4; ++bg) {
                        if (bg == ground || !world.world_layer(bg) || world.light_layer(bg) ||
                            world.over_layer(bg) || world.behind_ground(bg) || !cell->entry[bg]) {
                            continue;
                        }
                        hidden |= static_cast<std::uint8_t>(1u << bg);
                    }
                }
                if (hidden || cell_ground_forest) {
                    const std::size_t idx = static_cast<std::size_t>((wy - ry) * span + (wx - rx));
                    if (hidden) {
                        if (hide_layers->empty()) {
                            hide_layers->assign(static_cast<std::size_t>(span * span), 0);
                            opaque_hidden.assign(static_cast<std::size_t>(span * span), 0);
                        }
                        (*hide_layers)[idx] |= hidden;
                        if (cell_opaque) opaque_hidden[idx] = 1;
                    }
                    if (cell_ground_forest) {
                        if (ground_forest.empty()) {
                            ground_forest.assign(static_cast<std::size_t>(span * span), 0);
                        }
                        ground_forest[idx] = 1;
                    }
                }
            }
        }
    }

    // Overlapping tree crowns at a clearing edge often composite 1-4 rare edge
    // tiles on an over-walker layer whose signatures differ from the standard
    // canopy kit. Hide any tiny (<= 4 cell) isolated
    // over-walker component on non-stood cells that directly touches hidden
    // forest canopy tiles on the same layer and shares their colour family.
    void hide_crown_scraps() {
        if (!hide_layers->empty() && tile_rgb) {
            const int dirs[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
            for (int bg = 0; bg < 4; ++bg) {
                if (bg == ground || !world.world_layer(bg) || world.light_layer(bg) ||
                    !world.over_layer(bg)) {
                    continue;
                }
                const std::uint8_t bit = static_cast<std::uint8_t>(1u << bg);
                std::vector<std::uint8_t> seen(static_cast<std::size_t>(span * span), 0);
                std::vector<std::pair<int, int>> comp;
                for (int ly = 0; ly < span; ++ly) {
                    for (int lx = 0; lx < span; ++lx) {
                        const std::size_t idx = static_cast<std::size_t>(ly * span + lx);
                        if (seen[idx] || ((*hide_layers)[idx] & bit) != 0) continue;
                        const int wx = rx + lx, wy = ry + ly;
                        const ArtCell& a = heights.at(wx, wy);
                        if (a.kind == ArtCell::Unknown || a.outside || a.stood || a.prop >= 0 ||
                            a.tree >= 0) {
                            continue;
                        }
                        const WorldCell* cell = world.cell(wx, wy);
                        if (!cell || !cell->entry[bg]) continue;
                        comp.clear();
                        comp.emplace_back(lx, ly);
                        seen[idx] = 1;
                        bool too_big = false;
                        bool touches_hidden = false;
                        bool colour_ok = true;
                        std::uint32_t ref_rgb = 0;
                        for (std::size_t q = 0; q < comp.size(); ++q) {
                            const auto [cx, cy] = comp[q];
                            for (const auto& d : dirs) {
                                const int nx = cx + d[0], ny = cy + d[1];
                                if (nx < 0 || nx >= span || ny < 0 || ny >= span) continue;
                                const std::size_t nidx = static_cast<std::size_t>(ny * span + nx);
                                const WorldCell* ncell = world.cell(rx + nx, ry + ny);
                                if (!ncell || !ncell->entry[bg]) continue;
                                if (((*hide_layers)[nidx] & bit) != 0) {
                                    touches_hidden = true;
                                    if (ref_rgb == 0) ref_rgb = tile_rgb[ncell->entry[bg] & 0x3FFu];
                                    continue;
                                }
                                if (seen[nidx]) continue;
                                const ArtCell& na = heights.at(rx + nx, ry + ny);
                                if (na.kind == ArtCell::Unknown || na.outside || na.stood ||
                                    na.prop >= 0 || na.tree >= 0) {
                                    too_big = true;
                                    continue;
                                }
                                seen[nidx] = 1;
                                comp.emplace_back(nx, ny);
                                if (comp.size() > 4) too_big = true;
                            }
                        }
                        if (too_big || !touches_hidden || ref_rgb == 0) continue;
                        for (const auto& [cx, cy] : comp) {
                            const WorldCell* ccell = world.cell(rx + cx, ry + cy);
                            const std::uint32_t crgb = tile_rgb[ccell->entry[bg] & 0x3FFu];
                            if (!same_colour_family(crgb, ref_rgb)) {
                                colour_ok = false;
                                break;
                            }
                        }
                        if (!colour_ok) continue;
                        for (const auto& [cx, cy] : comp) {
                            const std::size_t cidx = static_cast<std::size_t>(cy * span + cx);
                            const WorldCell* ccell = world.cell(rx + cx, ry + cy);
                            (*hide_layers)[cidx] |= bit;
                            if (tile_mostly_opaque(ccell->entry[bg])) opaque_hidden[cidx] = 1;
                            read_tiles->push_back(static_cast<std::uint16_t>(ccell->entry[bg] & 0x3FFu));
                        }
                    }
                }
            }
        }
    }

    // The floor to restore beneath the crowns: the biome's, or that beside the forest where it is another.
    void find_forest_floor() {
        std::unordered_map<std::uint16_t, int> near_counts, all_counts;
        std::vector<GroundPatternSample> all_samples, near_samples;
        int best_near = 0, best_all = 0;
        std::uint16_t near_floor = 0, all_floor = 0;
        for (int wy = ry; wy < ry + span; ++wy) {
            for (int wx = rx; wx < rx + span; ++wx) {
                if (world.walk(wx, wy) != Walk::Open) continue;
                const WorldCell* cell = world.cell(wx, wy);
                if (!cell || !cell->entry[ground]) continue;
                const std::uint16_t ge = cell->entry[ground];
                if (tile_is_one_colour(ge)) continue;
                const std::uint16_t gt = static_cast<std::uint16_t>(ge & 0x3FFu);
                if (!tile_roles.empty() &&
                    static_cast<TileRole>(tile_roles[gt]) == TileRole::Wall) {
                    continue;
                }
                if (!fl.mask.empty() && fl.mask[gt] != 0) continue;
                bool skip_near = false;
                bool clean_ground = true;
                for (int bg = 0; bg < 4; ++bg) {
                    if (bg == ground || !world.world_layer(bg) || !cell->entry[bg]) continue;
                    clean_ground = false;
                    if (world.ground_light_layer(bg) ||
                        (!world.light_layer(bg) && world.over_layer(bg) &&
                         fl.tile_forest[cell->entry[bg] & 0x3FFu] < 0)) {
                        skip_near = true;
                        break;
                    }
                }
                const int c_all = ++all_counts[ge];
                if (c_all > best_all) {
                    best_all = c_all;
                    all_floor = ge;
                }
                if (clean_ground) all_samples.push_back({wx, wy, ge, -1});
                if (skip_near || (hide_layers->empty() && ground_forest.empty())) continue;
                bool near_forest = false;
                const int lx = wx - rx, ly = wy - ry;
                for (int dy = -2; dy <= 2 && !near_forest; ++dy) {
                    const int ny = ly + dy;
                    if (ny < 0 || ny >= span) continue;
                    for (int dx = -2; dx <= 2; ++dx) {
                        const int nx = lx + dx;
                        if (nx < 0 || nx >= span) continue;
                        const std::size_t nidx = static_cast<std::size_t>(ny * span + nx);
                        if ((!hide_layers->empty() && (*hide_layers)[nidx] != 0) ||
                            (!ground_forest.empty() && ground_forest[nidx] != 0)) {
                            near_forest = true;
                            break;
                        }
                    }
                }
                if (near_forest) {
                    const int c_near = ++near_counts[ge];
                    if (c_near > best_near) {
                        best_near = c_near;
                        near_floor = ge;
                    }
                    if (clean_ground) near_samples.push_back({wx, wy, ge, -1});
                }
            }
        }
        bool same_biome = false;
        if (all_floor && near_floor) {
            int ar = 0, ag = 0, ab = 0, nr = 0, ng = 0, nb = 0;
            if (mean_rgb(all_floor, ar, ag, ab) && mean_rgb(near_floor, nr, ng, nb)) {
                same_biome = std::abs(ar - nr) + std::abs(ag - ng) + std::abs(ab - nb) <= 60;
            }
        }
        forest_floor = same_biome ? all_floor
                                  : (near_floor ? near_floor
                                                : (all_floor ? all_floor : world.dominant_ground()));
        const auto& src_samples =
            (!same_biome && !near_samples.empty()) ? near_samples : all_samples;
        int fr = 0, fg = 0, fb = 0;
        const bool has_frgb = forest_floor && mean_rgb(forest_floor, fr, fg, fb);
        std::vector<GroundPatternSample> biome_samples;
        biome_samples.reserve(src_samples.size());
        for (const GroundPatternSample& s : src_samples) {
            if (has_frgb) {
                int r = 0, g = 0, b = 0;
                if (mean_rgb(s.tile, r, g, b) &&
                    std::abs(r - fr) + std::abs(g - fg) + std::abs(b - fb) > 60) {
                    continue;
                }
            }
            biome_samples.push_back(s);
        }
        forest_pattern.build(biome_samples.empty() ? src_samples : biome_samples, forest_floor);
        if (pixels.size() >= static_cast<std::size_t>(kBgTiles) * 256) {
            std::array<int, 3> rgb{};
            mean_colour(pixels, forest_pattern.tile_at(0, 0), &rgb);
            const auto [least, most] = std::minmax({rgb[0], rgb[1], rgb[2]});
            if ((most - least) * 5 >= most) leave_out_shaded(pixels, &forest_pattern);
        }
    }

    void lay_forest_floor() {
        if (forest_floor && (!hide_layers->empty() || !ground_forest.empty())) {
            for (int wy = ry; wy < ry + span; ++wy) {
                for (int wx = rx; wx < rx + span; ++wx) {
                    const std::size_t idx = static_cast<std::size_t>((wy - ry) * span + (wx - rx));
                    const bool has_hidden = !hide_layers->empty() && (*hide_layers)[idx] != 0;
                    // The picture has crowns where the floor of a lower forest is, in whatever tiles.
                    const bool has_gforest = (!ground_forest.empty() && ground_forest[idx] != 0) ||
                                             (heights.planned() && heights.inside(wx, wy) && heights.at(wx, wy).sunken);
                    if (!has_hidden && !has_gforest) continue;
                    const WorldCell* cell = world.cell(wx, wy);
                    if (!cell) continue;
                    const std::uint16_t ge = cell->entry[ground];
                    bool replace = has_gforest || (ge == 0 || tile_is_one_colour(ge));
                    if (!replace && has_hidden && opaque_hidden[idx] && world.walk(wx, wy) == Walk::Blocked) {
                        bool touches_empty = false;
                        const int nb[4][2] = {{0, -1}, {0, 1}, {-1, 0}, {1, 0}};
                        for (const auto& d : nb) {
                            const int nx = wx + d[0], ny = wy + d[1];
                            if (nx < rx || ny < ry || nx >= rx + span || ny >= ry + span) continue;
                            const std::size_t nidx = static_cast<std::size_t>((ny - ry) * span + (nx - rx));
                            if (!(*hide_layers)[nidx]) continue;
                            const WorldCell* nc = world.cell(nx, ny);
                            if (nc && nc->entry[ground] == 0) {
                                touches_empty = true;
                                break;
                            }
                        }
                        if (touches_empty) {
                            const ArtCell& a = heights.at(wx, wy);
                            bool is_water = false;
                            for (int bg = 0; bg < 4; ++bg) {
                                if (world.world_layer(bg) && world.ground_light_layer(bg) && cell->entry[bg] != 0) {
                                    is_water = true;
                                    break;
                                }
                            }
                            const bool is_wall_tile =
                                !tile_roles.empty() &&
                                static_cast<TileRole>(tile_roles[ge & 0x3FFu]) == TileRole::Wall;
                            if ((a.kind == ArtCell::Ground || a.kind == ArtCell::Deco) && !a.stood &&
                                !is_water && !is_wall_tile) {
                                replace = true;
                            }
                        }
                    }
                    if (replace) {
                        if (ground_replace->empty()) {
                            ground_replace->assign(static_cast<std::size_t>(span * span), 0);
                        }
                        if ((*ground_replace)[idx] == 0) {
                            (*ground_replace)[idx] = forest_pattern.tile_at(wx, wy);
                        }
                    }
                }
            }
        }
    }

    void stand_trees() {
        for (const auto& [vk, acc] : votes) crowns.vote(vk.fi, vk.cx, vk.cy, acc.votes);
        crowns.settle();
        // Trunk-only votes stand last so they yield to every crown
        // found by its canopy, whatever the entries' order: the blue jungle trunk
        // is also the trunk under the dry palm's BG0 crown.
        std::vector<const decltype(votes)::value_type*> vote_order;
        vote_order.reserve(votes.size());
        for (const auto& entry : votes) vote_order.push_back(&entry);
        std::stable_partition(vote_order.begin(), vote_order.end(),
                              [](const auto* e) { return !(e->second.has_trunk && !e->second.has_over); });
        for (const auto* entry : vote_order) {
            const auto& [vk, acc] = *entry;
            const ForestOverride& ov = forests[static_cast<std::size_t>(vk.fi)];
            Tree t;
            if (!has_room(ov, vk, acc, t) || !find_floor(vk, acc, t)) continue;
            stand(ov, vk, t);
            if (!ov.clear_ground.empty() && forest_floor != 0) roots.push_back(find_roots(ov, vk, t));
        }
    }

    // Whether the crown is seen, and nothing else stands there.
    bool has_room(const ForestOverride& ov, const VoteKey& vk, const VoteAccum& acc, Tree& t) const {
        const auto& trees = heights.trees();
        if (acc.votes < ov.min_votes) return false;
        if (!crowns.stands(vk.fi, vk.cx, vk.cy)) return false;
        t.fade = std::round(acc.max_fade * 16.0f) / 16.0f;
        if (t.fade <= 0.0f) return false;
        t.foot = walk_foot_below(world, vk.cx, vk.cy, ov.foot_walk, vk.cy + ov.foot_dy);
        // A canopy painted on the ground layer, under the walker, is the crowns of a forest on a lower
        // plane, seen from above. The height model sinks that floor (ArtCell::sunken), and the tree
        // stands on its crown's sunken cell at the foot's projected row; over a patch too small to sink
        // it sinks as deep on its own. A tree found by its trunk and roots stands on the plane it is
        // drawn on (Area 29's oak bases, their crowns cut off by the map).
        const bool below = !acc.has_over && !acc.has_trunk;
        t.ground_at = heights.planned() ? find_tree_ground(world, heights, pixels, fl, ov, vk.cx, vk.cy, t.foot, below) : TreeGround{vk.cy, -1};
        if (below) {
            t.on_sunken = heights.inside(vk.cx, t.ground_at.row) && heights.at(vk.cx, t.ground_at.row).sunken;
            t.sink = ground_canopy_sink(ov);
        }
        // Trunk-only votes yield to a tree already standing there: the same
        // roots lie under the oaks a canopy forest stands.
        const bool trunk_only = acc.has_trunk && !acc.has_over;
        if (t.sink > 0 || trunk_only) {
            bool too_close = false;
            for (const MatchedForestTree& prev : *matched) {
                if ((prev.ov == &ov || trunk_only) && std::abs(prev.cx - vk.cx) <= 3 &&
                    std::abs(prev.foot - t.foot) <= 4) {
                    too_close = true;
                    break;
                }
            }
            if (too_close) return false;
        }
        // A planned map says where such a forest is; the crowns of any other are
        // painted like that only where the walker never comes. One whose crown is
        // hidden is left out.
        if (heights.planned() && !t.on_sunken) {
            t.sink = 0;
            if (t.ground_at.brink >= 0 && t.ground_at.brink <= vk.cy) return false;
        }
        t.trunk_x = static_cast<float>(vk.cx * 8);
        if (std::abs(vk.cx - lod_x) > mesh_r + 4 || std::abs(vk.cy - lod_y) > mesh_r + 4) return false;
        bool dup = false;
        for (std::size_t ti = 0; ti < trees.size(); ++ti) {
            const TreeProp& tp = trees[ti];
            if (merged[ti]) continue;
            if (std::abs(tp.trunk_x - t.trunk_x) < 28.0f && std::abs(tp.foot - t.foot) <= 4) {
                dup = true;
                break;
            }
        }
        if (dup) return false;
        // Skip if a world prop already owns the tree's foot or crown (e.g. an
        // indoor potted palm whose clear_wall box covers its wall-backed crown).
        // A walkable foot row in a prop's box is the row a bench's seat is drawn
        // over, in front of the tree, not its pot (a park bench's
        // clear box took the oak behind it).
        if ((heights.inside(vk.cx, t.foot) && heights.at(vk.cx, t.foot).prop >= 0 &&
             world.walk(vk.cx, t.foot) != Walk::Open) ||
            (heights.inside(vk.cx, t.foot - 1) && heights.at(vk.cx, t.foot - 1).prop >= 0) ||
            in_clear_wall(vk.cx, vk.cy)) {
            return false;
        }
        return true;
    }

    // The level it stands on, and where that lies in the world.
    bool find_floor(const VoteKey& vk, const VoteAccum& acc, Tree& t) const {
        const int canopy_lift = static_cast<int>(
            std::lround(static_cast<double>(acc.lift_sum) / static_cast<double>(acc.votes)));
        auto on_over_mesa = [&](int x, int y, int lift) -> bool {
            const ArtCell& c = heights.at(x, y);
            if (c.over_mesa) return true;
            if (c.kind != ArtCell::Deco || world.walk(x, y) == Walk::Open) return false;
            for (const int dy : {-1, 1}) {
                if (!heights.inside(x, y + dy)) continue;
                const ArtCell& nb = heights.at(x, y + dy);
                if (nb.over_mesa && nb.lift == lift) return true;
            }
            return false;
        };
        bool grounded = false;
        bool rejected_mesa = false;
        for (const int try_y : {t.foot, t.foot + 1, t.foot - 1}) {
            if (!heights.inside(vk.cx, try_y)) continue;
            const ArtCell& fc = heights.at(vk.cx, try_y);
            if (fc.kind == ArtCell::Unknown || fc.kind == ArtCell::Face || fc.stood) continue;
            // A tree standing behind an elevated unwalkable cliff/mesa
            // (`over_mesa`) projects its foot row onto that higher cliff in
            // front of it: never lift the tree onto the mesa when its own
            // canopy sits lower. Normal cliff-edge trees overhanging lower
            // ground/water (e.g. riverside palms) stand on walkable ledges
            // where `on_over_mesa` is false, so they keep their foot's height.
            if (fc.lift > canopy_lift + 1 && on_over_mesa(vk.cx, try_y, fc.lift)) {
                rejected_mesa = true;
                continue;
            }
            if (fc.kind == ArtCell::Ramp || fc.slope) {
                const StandPoint sp = heights.stand_point(t.trunk_x, static_cast<float>(t.foot * 8));
                t.floor_y = sp.y;
                t.floor_z = sp.z;
                t.floor_abs = static_cast<int>(std::lround(sp.y / 8.0f));
            } else {
                t.floor_abs = fc.lift + heights.base();
                t.floor_y = static_cast<float>(t.floor_abs * 8);
                t.floor_z = static_cast<float>((t.foot + heights.depth_shift(fc.lift)) * 8);
            }
            grounded = true;
            break;
        }
        if (!grounded) {
            // A forest canopy stamp clipped by a stood wall in front of it
            // projects its foot into the solid wall face: skip it rather than
            // floating it on the wall's roof or clipping it through the wall.
            if (heights.inside(vk.cx, t.foot)) {
                const ArtCell& fc = heights.at(vk.cx, t.foot);
                if (fc.kind == ArtCell::Face && fc.stood) return false;
            }
            int lift = canopy_lift;
            if (heights.inside(vk.cx, vk.cy) && heights.at(vk.cx, vk.cy).kind != ArtCell::Unknown) {
                const int cy_lift = wall_foot_lift(heights.at(vk.cx, vk.cy));
                if ((!rejected_mesa && !heights.at(vk.cx, vk.cy).over_mesa) ||
                    cy_lift <= canopy_lift + 1) {
                    lift = cy_lift;
                }
            }
            t.floor_abs = lift + heights.base();
            t.floor_y = static_cast<float>(t.floor_abs * 8);
            t.floor_z = static_cast<float>((t.foot + heights.depth_shift(lift)) * 8);
        }
        if (t.on_sunken) {
            t.floor_abs = heights.at(vk.cx, t.ground_at.row).lift + heights.base();
            t.floor_y = static_cast<float>(t.floor_abs * 8);
            t.floor_z = static_cast<float>((t.foot + (heights.planned() ? -t.sink : t.floor_abs)) * 8);
        } else if (t.sink > 0) {
            t.floor_abs -= t.sink;
            t.floor_y -= static_cast<float>(t.sink * 8);
            t.floor_z -= static_cast<float>(t.sink * 8);
        } else if (t.ground_at.brink >= 0) {
            // As much further north as its ground lies below what hides its foot,
            // but close behind that, or it would stand among the next ones.
            const int lift = heights.at(vk.cx, t.ground_at.row).lift;
            t.floor_abs = lift + heights.base();
            t.floor_y = static_cast<float>(t.floor_abs * 8);
            t.floor_z = static_cast<float>(std::clamp(t.foot - heights.at(vk.cx, t.ground_at.brink).lift + lift, t.ground_at.brink - 3, t.ground_at.brink - 1) * 8);
        }
        return true;
    }

    void stand(const ForestOverride& ov, const VoteKey& vk, Tree& t) {
        std::size_t vi = 0;
        float facing = 0.0f;
        const int seed_x = (vk.cx + (world.has_walk() ? world.walk_dx() : 0)) * 8;
        const int seed_foot = t.foot + (world.has_walk() ? world.walk_dy() : 0);
        pick_tree_variant(seed_x, seed_foot, heights.depth_shift(t.floor_abs - heights.base()), ov.models.size(),
                          ov.rotate_variants, &vi, &facing);
        if (ov.foot_walk > 0) vi = fit_tree_variant(ov, static_cast<float>((t.foot - vk.cy - ov.crown[1]) * 8), vi);
        // Trunk and roots span two cells either side of the centre.
        // A crown clipped at the map edge can still have a supported foot. Where the
        // view goes on with plain ground past the edge, the tree stands there, as painted.
        const auto covered = [&](int row) {
            for (int wx = vk.cx - 2; wx <= vk.cx + 1; ++wx) {
                if (world.covered(wx, row)) return true;
                if (has_extent && (wx < map_x0 || row < map_y0 || wx >= map_x1 || row >= map_y1) && wx >= map_x0 - kPastEdge &&
                    row >= map_y0 - kPastEdge && wx < map_x1 + kPastEdge && row < map_y1 + kPastEdge) return true;
            }
            return false;
        };
        int row = static_cast<int>(std::floor(t.floor_z / 8.0f));
        bool supported = true;
        if (heights.planned() && !covered(row) && !covered(row - 1)) {
            while (row > vk.cy - ov.foot_dy && !covered(row)) --row;
            const int x = world.covered(vk.cx, row) ? vk.cx : vk.cx - 1;
            supported = covered(row) && world.walk(x, row) == Walk::Blocked;
            if (supported) {
                t.floor_z = static_cast<float>(row * 8 + 4);
                t.floor_y = heights.stand_point(t.trunk_x, t.floor_z).y;
                t.floor_abs = static_cast<int>(std::lround(t.floor_y / 8.0f));
            }
        }
        if (supported) matched->push_back({&ov, vk.cx, t.foot, t.floor_abs, t.floor_y, t.floor_z, t.fade, vi, facing});
    }

    // The window's forest floor is the biome round its canopies; a tree standing apart on other ground
    // (a beach palm where the woods stand on grass) clears its foot to the commonest plain tile round it
    // instead, by colour family: a lawn of many rare grass tiles outvotes a pavement's few repeating ones.
    Roots find_roots(const ForestOverride& ov, const VoteKey& vk, const Tree& t) const {
        const int rcy = t.foot - 2;
        const int rad = std::max(0, ov.clear_radius);
        std::uint16_t local_floor = 0;
        bool seen = false;
        std::map<std::uint16_t, int> counts, beside;
        int best = 0;
        const int lr = rad + 2;
        const auto of_tree = [&](int x, int y) {
            const WorldCell* c = world.cell(x, y);
            return c && c->entry[ground] &&
                   std::find(ov.clear_ground.begin(), ov.clear_ground.end(), tile_sigs[c->entry[ground] & 0x3FFu]) != ov.clear_ground.end();
        };
        // Best of all what touches the roots, he walks there or not: the lawn a palm
        // has to itself on a dirt path (4/53), the dry grass of a plateau (4/51).
        for (int wy = std::max(ry, rcy - rad - 1); wy <= std::min(ry + span - 1, rcy + rad + 1); ++wy) {
            for (int wx = std::max(rx, vk.cx - rad - 1); wx <= std::min(rx + span - 1, vk.cx + rad + 1); ++wx) {
                const WorldCell* cell = world.cell(wx, wy);
                if (!cell || !cell->entry[ground] || tile_is_one_colour(cell->entry[ground]) || of_tree(wx, wy)) continue;
                if (fl.tile_forest[cell->entry[ground] & 0x3FFu] >= 0 || heights.plan_at(wx, wy).painted) continue;
                bool touches = false;
                for (int dy = -1; dy <= 1 && !touches; ++dy) {
                    for (int dx = -1; dx <= 1 && !touches; ++dx) touches = std::max(std::abs(wx + dx - vk.cx), std::abs(wy + dy - rcy)) <= rad && of_tree(wx + dx, wy + dy);
                }
                beside[cell->entry[ground]] += touches ? 1 : 0;
            }
        }
        std::erase_if(beside, [](const auto& b) { return b.second == 0; });
        // Not what lies in the tree's painted shadow, which touches the roots as well.
        const auto rgb_of = [&](std::uint16_t tile) {
            std::array<int, 3> rgb{};
            mean_colour(pixels, tile, &rgb);
            return rgb;
        };
        const auto light = [&](std::uint16_t tile) {
            const std::array<int, 3> rgb = rgb_of(tile);
            return 3 * rgb[0] + 6 * rgb[1] + rgb[2];
        };
        const std::map<std::uint16_t, int> touching = beside;
        std::erase_if(beside, [&](const auto& b) {
            return std::any_of(touching.begin(), touching.end(), [&](const auto& t) {
                return light(b.first) * 100 < light(t.first) * 86 && same_hue(rgb_of(b.first), rgb_of(t.first));
            });
        });
        for (int wy = std::max(ry, rcy - lr); wy <= std::min(ry + span - 1, rcy + lr); ++wy) {
            for (int wx = std::max(rx, vk.cx - lr); wx <= std::min(rx + span - 1, vk.cx + lr); ++wx) {
                if (world.walk(wx, wy) != Walk::Open) continue;
                const WorldCell* cell = world.cell(wx, wy);
                if (!cell || !cell->entry[ground] || tile_is_one_colour(cell->entry[ground])) continue;
                const std::uint16_t ge = cell->entry[ground];
                const std::uint16_t gt = static_cast<std::uint16_t>(ge & 0x3FFu);
                if (fl.tile_forest[gt] >= 0 ||
                    std::find(ov.clear_ground.begin(), ov.clear_ground.end(), tile_sigs[gt]) !=
                        ov.clear_ground.end()) {
                    continue;
                }
                const int c = ++counts[ge];
                if (c > best) {
                    best = c;
                    local_floor = ge;
                }
            }
        }
        if (tile_rgb && heights.planned() && beside.size() >= 3) {
            // All that touches says which ground it is, shade too; the clean tile is of that.
            const std::array<int, 3> kind = rgb_of(pick_by_colour_family(touching, tile_rgb));
            std::map<std::uint16_t, int> of_kind = beside;
            std::erase_if(of_kind, [&](const auto& b) { return !same_hue(rgb_of(b.first), kind); });
            local_floor = pick_by_colour_family(of_kind.empty() ? beside : of_kind, tile_rgb);
            seen = true;
            if (same_hue(rgb_of(local_floor), rgb_of(forest_floor))) local_floor = 0;
        }
        else if (tile_rgb && !counts.empty()) local_floor = pick_by_colour_family(counts, tile_rgb);
        seen = seen || !counts.empty();
        int lred = 0, lg = 0, lb = 0, fr = 0, fg = 0, fb = 0;
        if (local_floor && mean_rgb(local_floor, lred, lg, lb) &&
            mean_rgb(forest_floor, fr, fg, fb) &&
            std::abs(lred - fr) + std::abs(lg - fg) + std::abs(lb - fb) <= 60) {
            local_floor = 0;
        }
        return {&ov, vk, t.foot, t.floor_abs, local_floor, seen};
    }

    // Deep in a wood nothing but roots and crowns is drawn: there it is what the nearest tree at
    // its edge stands on, not what most of the map is (a beach round a grass wood).
    void clear_roots() {
        for (const Roots& r : roots) {
            const ForestOverride& ov = *r.ov;
            const VoteKey& vk = r.tree;
            const int floor_abs = r.floor_abs, rcy = r.foot - 2, rad = std::max(0, ov.clear_radius);
            std::uint16_t floor = r.floor;
            int nearest = INT_MAX;
            for (const Roots& other : roots) {
                if (r.seen || !other.seen || other.ov != r.ov) continue;
                const int dx = other.tree.cx - vk.cx, dy = other.foot - r.foot;
                if (dx * dx + dy * dy >= nearest) continue;
                nearest = dx * dx + dy * dy;
                floor = other.floor;
            }
            if (ground_replace->empty()) ground_replace->assign(static_cast<std::size_t>(span * span), 0);
            for (int wy = std::max(ry, rcy - rad); wy <= std::min(ry + span - 1, rcy + rad); ++wy) {
                for (int wx = std::max(rx, vk.cx - rad); wx <= std::min(rx + span - 1, vk.cx + rad); ++wx) {
                    const WorldCell* cell = world.cell(wx, wy);
                    if (!cell) continue;
                    const std::uint16_t ge = cell->entry[ground];
                    const bool same_floor = !heights.inside(wx, wy) ||
                                            heights.at(wx, wy).lift + heights.base() == floor_abs;
                    if (!same_floor) {
                        // A trunk painted up a slope crosses several levels. Its own
                        // ground anchors still belong to this tree, unlike nearby
                        // canopy, overlay and root art from other levels.
                        const ForestAnchorHit& hit = fl.tile_anchor[ge & 0x3FFu];
                        if (!hit.trunk || hit.fi != vk.fi || wx - hit.dx != vk.cx ||
                            wy - hit.dy != vk.cy) continue;
                    }
                    if (ge) {
                        const std::uint16_t gt = static_cast<std::uint16_t>(ge & 0x3FFu);
                        const std::uint64_t gsig = tile_sigs[gt];
                        if (std::find(ov.clear_ground.begin(), ov.clear_ground.end(), gsig) !=
                            ov.clear_ground.end()) {
                            (*ground_replace)[static_cast<std::size_t>((wy - ry) * span + (wx - rx))] =
                                floor ? floor : forest_pattern.tile_at(wx, wy);
                            read_tiles->push_back(gt);
                        }
                    }
                    if (!same_floor) continue;
                    // Hide flat 2D trunk/root/undergrowth tiles drawn on overlay layers
                    // (e.g. BG2 oak trunks & dark woodland shadow over BG3 grass). On
                    // the over-walker layer only the listed tiles go: a pine stamp the
                    // game paints whole into a band drawn over the walker
                    // lies flat round the tree that replaced it otherwise.
                    for (int bg = 0; bg < 4; ++bg) {
                        if (bg == ground || !world.world_layer(bg) || world.light_layer(bg)) continue;
                        const std::uint16_t oe = cell->entry[bg];
                        if (!oe) continue;
                        const std::uint16_t ot = static_cast<std::uint16_t>(oe & 0x3FFu);
                        const std::uint64_t osig = tile_sigs[ot];
                        bool hide_bg =
                            std::find(ov.clear_ground.begin(), ov.clear_ground.end(), osig) !=
                            ov.clear_ground.end();
                        if (!hide_bg && world.over_layer(bg)) continue;
                        if (!hide_bg && ge && tile_is_one_colour(oe) &&
                            pixels.size() >= static_cast<std::size_t>(kBgTiles) * 256) {
                            const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(ot) * 256;
                            if (static_cast<int>(px[0]) + px[1] + px[2] < 160) hide_bg = true;
                        }
                        if (hide_bg) {
                            if (hide_layers->empty()) {
                                hide_layers->assign(static_cast<std::size_t>(span * span), 0);
                            }
                            (*hide_layers)[static_cast<std::size_t>((wy - ry) * span + (wx - rx))] |=
                                static_cast<std::uint8_t>(1u << bg);
                            read_tiles->push_back(ot);
                        }
                    }
                }
            }
        }
    }
};

}  // namespace

ForestTileLookup build_forest_lookup(const AssetPack* pack,
                                     const std::vector<std::uint64_t>& tile_sigs) {
    ForestTileLookup fl;
    if (!pack || !pack->has_forests() || tile_sigs.size() != static_cast<std::size_t>(kBgTiles)) {
        return fl;
    }
    const auto& forests = pack->forests();
    fl.tile_forest.assign(kBgTiles, -1);
    fl.tile_anchor.resize(kBgTiles);
    std::vector<std::uint8_t> active_forest(forests.size(), 0);
    for (int fi = 0; fi < static_cast<int>(forests.size()); ++fi) {
        const ForestOverride& ov = forests[static_cast<std::size_t>(fi)];
        if (ov.models.empty() || ov.anchors.empty()) continue;
        for (int t = 0; t < kBgTiles; ++t) {
            const std::uint64_t sig = tile_sigs[t];
            if (!sig) continue;
            if (fl.tile_forest[t] < 0 && std::binary_search(ov.tiles.begin(), ov.tiles.end(), sig)) {
                fl.tile_forest[t] = static_cast<std::int16_t>(fi);
                active_forest[static_cast<std::size_t>(fi)] = 1;
                fl.active = true;
            }
            if (fl.tile_anchor[t].fi < 0) {
                for (const auto& a : ov.anchors) {
                    if (a.sig == sig) {
                        const bool trunk = std::find(ov.clear_ground.begin(), ov.clear_ground.end(),
                                                     sig) != ov.clear_ground.end();
                        fl.tile_anchor[t] = {static_cast<std::int16_t>(fi),
                                             static_cast<std::int8_t>(a.dx),
                                             static_cast<std::int8_t>(a.dy), trunk};
                        active_forest[static_cast<std::size_t>(fi)] = 1;
                        fl.active = true;
                        break;
                    }
                }
            }
        }
    }
    if (fl.active) {
        fl.mask.assign(kBgTiles, 0);
        for (int t = 0; t < kBgTiles; ++t) {
            if (fl.tile_forest[t] >= 0) {
                const ForestOverride& ov = forests[static_cast<std::size_t>(fl.tile_forest[t])];
                fl.mask[t] |= static_cast<std::uint8_t>(
                    HeightModel::kForestCanopy | (ground_canopy_sink(ov) << HeightModel::kForestSinkShift));
            }
            const std::uint64_t sig = tile_sigs[t];
            if (!sig) continue;
            for (std::size_t fi = 0; fi < forests.size(); ++fi) {
                if (!active_forest[fi]) continue;
                const auto& cg = forests[fi].clear_ground;
                if (std::find(cg.begin(), cg.end(), sig) != cg.end()) {
                    fl.mask[t] |= HeightModel::kForestClear;
                    break;
                }
            }
        }
    }
    return fl;
}

void match_tree_overrides(const WorldMap& world, const HeightModel& heights,
                          const AssetPack* pack, const std::vector<std::uint64_t>& tile_sigs,
                          const GroundPattern* biome_pattern, const std::uint32_t* tile_rgb,
                          int rx, int ry, int span, int lod_x, int lod_y, int mesh_r,
                          const std::vector<std::uint8_t>& merged,
                          std::vector<MatchedTree>* matched, std::vector<std::uint8_t>* skip_trees,
                          std::vector<std::uint16_t>* ground_replace,
                          std::vector<std::uint8_t>* hide_layers,
                          std::vector<std::uint16_t>* read_tiles) {
    if (!pack || !pack->has_trees() || heights.trees().empty() ||
        tile_sigs.size() != static_cast<std::size_t>(kBgTiles)) {
        return;
    }
    const auto& trees = heights.trees();
    *skip_trees = merged;
    const int ground = world.ground_layer();
    for (int ti = 0; ti < static_cast<int>(trees.size()); ++ti) {
        if (merged[static_cast<std::size_t>(ti)]) continue;
        const TreeProp& tree = trees[static_cast<std::size_t>(ti)];
        if (tree.x_max < tree.x_min || tree.foot <= tree.y_min) continue;
        const int lod = std::max(std::abs((tree.x_min + tree.x_max) / 2 - lod_x),
                                 std::abs(tree.foot - 1 - lod_y));
        if (lod > mesh_r) continue;
        if (tree.x_min <= rx || tree.x_max >= rx + span - 1 ||
            tree.y_min <= ry || tree.foot >= ry + span) {
            continue;
        }
        std::vector<std::uint16_t> t_tiles;
        float fade = 0.0f;
        for (int wy = tree.y_min; wy < tree.foot; ++wy) {
            for (int wx = tree.x_min; wx <= tree.x_max; ++wx) {
                const ArtCell& a = heights.at(wx, wy);
                if (a.tree != ti) continue;
                const WorldCell* cell = world.cell(wx, wy);
                if (!cell) continue;
                fade = std::max(fade, static_cast<float>(heights.frontier(wx, wy)) /
                                          static_cast<float>(HeightModel::kFrontierTiles));
                for (int bg = 0; bg < 4; ++bg) {
                    if ((a.tree_layers & (1u << bg)) == 0) continue;
                    const std::uint16_t e = cell->entry[bg];
                    if (e) t_tiles.push_back(static_cast<std::uint16_t>(e & 0x3FFu));
                }
            }
        }
        fade = std::round(fade * 16.0f) / 16.0f;
        if (fade <= 0.0f || t_tiles.empty()) continue;
        const TreeOverride* hit = nullptr;
        int tw = tree.x_max - tree.x_min + 1;
        int th = tree.foot - tree.y_min;
        int cells = tree.cells;
        // Of one the map's side cuts off half is as wide on the other side of its trunk.
        if (int x0 = 0, y0 = 0, x1 = 0, y1 = 0; world.rom_extent(&x0, &y0, &x1, &y1) && (tree.x_min <= x0 || tree.x_max >= x1 - 1)) {
            const float half = std::max(tree.trunk_x / 8.0f - static_cast<float>(tree.x_min), static_cast<float>(tree.x_max + 1) - tree.trunk_x / 8.0f);
            const int whole = static_cast<int>(std::ceil(2.0f * half));
            cells = cells * std::max(whole, tw) / tw;
            tw = std::max(whole, tw);
        }
        if (tree.crown_radius > 0.0f) {
            // A forest-edge oak is known by its stump, which implies its crown
            // circle; the edge of the known map can clip the crown's picture
            // (back-row autumn oaks, 6 rows of a 10-row crown),
            // so the size gate reads the implied crown, not the clipped art.
            const float r = tree.crown_radius / 8.0f;
            th = std::max(th, tree.foot - static_cast<int>(std::floor(tree.crown_y / 8.0f - r)));
            cells = std::max(cells, static_cast<int>(3.14159f * r * r));
        }
        for (const TreeOverride& ov : pack->trees()) {
            if (ov.models.empty()) continue;
            if (tw < ov.min_w || th < ov.min_h || cells < ov.min_cells) continue;
            for (const std::uint16_t tnum : t_tiles) {
                const std::uint64_t sig = tile_sigs[tnum];
                if (std::find(ov.match.begin(), ov.match.end(), sig) != ov.match.end()) {
                    hit = &ov;
                    read_tiles->push_back(tnum);
                    break;
                }
            }
            if (hit) break;
        }
        if (!hit) continue;
        (*skip_trees)[static_cast<std::size_t>(ti)] = 1;
        std::size_t vi = 0;
        float facing = 0.0f;
        const int seed_x = static_cast<int>(std::lround(tree.trunk_x)) +
                           (world.has_walk() ? world.walk_dx() * 8 : 0);
        const int seed_foot = tree.foot + (world.has_walk() ? world.walk_dy() : 0);
        // On a plan its place alone picks it: a tree keeps its looks when the
        // ground under it is solved higher or lower.
        pick_tree_variant(seed_x, seed_foot, heights.depth_shift(tree.floor), hit->models.size(),
                          hit->rotate_variants, &vi, &facing);
        matched->push_back({hit, ti, fade, vi, facing});
        if (tree.crown_radius <= 0.0f) {
            hide_hanging_tree_art(world, heights, ti, rx, ry, span, hide_layers, read_tiles);
        }
        if (!hit->clear_ground.empty() && tree.plain_ground != 0) {
            if (ground_replace->empty()) {
                ground_replace->assign(static_cast<std::size_t>(span * span), 0);
            }
            const int cx = static_cast<int>(std::floor(tree.trunk_x / 8.0f));
            const int cy = tree.foot - 2;
            const int rad = std::max(0, hit->clear_radius);
            for (int wy = std::max(ry, cy - rad); wy <= std::min(ry + span - 1, cy + rad); ++wy) {
                for (int wx = std::max(rx, cx - rad); wx <= std::min(rx + span - 1, cx + rad); ++wx) {
                    const WorldCell* cell = world.cell(wx, wy);
                    if (!cell) continue;
                    const std::uint16_t ge = cell->entry[ground];
                    if (!ge) continue;
                    const std::uint16_t gt = static_cast<std::uint16_t>(ge & 0x3FFu);
                    const std::uint64_t gsig = tile_sigs[gt];
                    if (std::find(hit->clear_ground.begin(), hit->clear_ground.end(), gsig) !=
                        hit->clear_ground.end()) {
                        std::uint16_t repl =
                            (biome_pattern && biome_pattern->valid())
                                ? biome_pattern->tile_at(wx, wy)
                                : tree.plain_ground;
                        // A biome of another colour (a park's pavement) is not
                        // the grass this tree stands on.
                        if (tile_rgb && repl &&
                            !same_colour_family(tile_rgb[repl & 0x3FFu], tile_rgb[tree.plain_ground & 0x3FFu])) {
                            repl = tree.plain_ground;
                        }
                        (*ground_replace)[static_cast<std::size_t>((wy - ry) * span + (wx - rx))] =
                            repl ? repl : tree.plain_ground;
                        read_tiles->push_back(gt);
                    }
                }
            }
        }
    }
}

std::vector<std::uint8_t> find_merged_trees(const WorldMap& world, const HeightModel& heights, const AssetPack* pack,
                                            const ForestTileLookup& fl) {
    std::vector<std::uint8_t> merged(heights.trees().size(), 0);
    if (!heights.planned() || !fl.active || !pack) return merged;
    for (std::size_t ti = 0; ti < merged.size(); ++ti) {
        const TreeProp& tree = heights.trees()[ti];
        std::map<std::array<int, 3>, int> stamps;  // forest, crown centre -> votes
        for (int wy = tree.y_min; wy < tree.foot; ++wy) {
            for (int wx = tree.x_min; wx <= tree.x_max; ++wx) {
                const WorldCell* cell = heights.inside(wx, wy) ? world.cell(wx, wy) : nullptr;
                if (!cell || (heights.at(wx, wy).tree != static_cast<int>(ti) && !tree.over_cliff)) continue;
                for (int bg = 0; bg < 4; ++bg) {
                    const std::uint16_t e = cell->entry[bg];
                    if (!e || !world.world_layer(bg) || world.light_layer(bg)) continue;
                    const ForestAnchorHit& ah = fl.tile_anchor[e & 0x3FFu];
                    if (ah.fi >= 0) ++stamps[{ah.fi, wx - ah.dx, wy - ah.dy}];
                }
            }
        }
        CrownStamps crowns(pack->forests());
        for (const auto& [at, votes] : stamps) crowns.vote(at[0], at[1], at[2], votes);
        crowns.settle();
        merged[ti] = crowns.standing() >= (tree.over_cliff ? 1 : 2);
    }
    return merged;
}

void match_forest_overrides(const WorldMap& world, const HeightModel& heights,
                            const AssetPack* pack, const ForestTileLookup& fl,
                            const std::vector<std::uint8_t>& tile_roles,
                            const std::vector<std::uint64_t>& tile_sigs,
                            const std::vector<std::uint8_t>& pixels,
                            const std::bitset<kBgTiles>& animated,
                            int rx, int ry, int span, int lod_x, int lod_y, int mesh_r,
                            const std::vector<std::uint8_t>& merged,
                            std::vector<MatchedForestTree>* matched,
                            std::vector<std::uint8_t>* hide_layers,
                            std::vector<std::uint16_t>* ground_replace,
                            std::vector<std::uint16_t>* read_tiles,
                            const std::uint32_t* tile_rgb,
                            GroundPattern* biome_pattern_out, bool ground_beyond) {
    if (!fl.active || !pack) return;
    ForestMatcher{world, heights, pack->forests(), fl, tile_roles, tile_sigs, pixels, animated, rx, ry, span, lod_x, lod_y, mesh_r, merged,
                  tile_rgb, matched, hide_layers, ground_replace, read_tiles}
        .run(ground_beyond, biome_pattern_out);
}

}  // namespace log2v
