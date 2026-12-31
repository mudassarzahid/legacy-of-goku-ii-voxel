// Which props of the pack stand on a map, and where.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"
#include "render/TerrainBuild.h"
#include "render/TerrainMatch.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"

namespace log2v {
namespace {

bool tile_fully_opaque(const std::vector<std::uint8_t>& pixels, std::uint16_t entry) {
    if (!entry || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return false;
    const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(entry & 0x3FF) * 256;
    for (int p = 0; p < 64; ++p) {
        if (px[p * 4 + 3] == 0) return false;
    }
    return true;
}

// Where a prop in front of a room's border shares cells with it the game draws the prop under the
// border's layer: what of `box` is border, black outside, both on the layer over the walker.
std::vector<PropClear::Border> border_over(const WorldMap& world, const std::vector<std::uint8_t>& pixels, const PropClear& box) {
    constexpr int kBlack = 60, kDark = 130;  // of the three channels together: outside, a border's outline
    constexpr int kOutline = 4;   // dark pixels a border's tile has at least
    constexpr int kReach = 2;     // tiles from it to the black round the room
    const auto darker = [&](int wx, int wy, int than, bool* over_prop) {
        const WorldCell* cell = world.cell(wx, wy);
        int most = 0;
        for (int bg = 0; cell && bg < 4; ++bg) {
            const std::uint16_t e = cell->entry[bg];
            if (!e || !world.world_layer(bg) || world.light_layer(bg)) continue;
            if (!world.over_layer(bg)) {
                if (over_prop && bg != world.ground_layer()) *over_prop = true;
                continue;
            }
            const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256;
            int count = 0;
            for (int p = 0; p < 64; ++p) count += px[p * 4 + 3] != 0 && px[p * 4] + px[p * 4 + 1] + px[p * 4 + 2] < than;
            most = std::max(most, count);
        }
        return most;
    };
    // Nothing but black there, though not on the layer over the walker.
    const auto all_black = [&](int wx, int wy) {
        const WorldCell* cell = world.cell(wx, wy);
        int layers = 0;
        for (int bg = 0; cell && bg < 4; ++bg) {
            const std::uint16_t e = cell->entry[bg];
            if (!e || !world.world_layer(bg) || world.light_layer(bg)) continue;
            const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256;
            for (int p = 0; p < 64; ++p) {
                if (px[p * 4 + 3] != 0 && px[p * 4] + px[p * 4 + 1] + px[p * 4 + 2] >= kBlack) return false;
            }
            ++layers;
        }
        return layers > 0;
    };
    std::vector<PropClear::Border> border;
    for (int y = box.y0; y <= box.y1; ++y) {
        for (int x = box.x0; x <= box.x1; ++x) {
            bool over_prop = false;
            if (darker(x, y, kDark, &over_prop) < kOutline || !over_prop) continue;
            const bool black = darker(x, y, kBlack, nullptr) == 64;
            bool outside = black;
            for (int k = 0; k < (2 * kReach + 1) * (2 * kReach + 1) && !outside; ++k) {
                const int nx = x + k % (2 * kReach + 1) - kReach, ny = y + k / (2 * kReach + 1) - kReach;
                outside = darker(nx, ny, kBlack, nullptr) == 64 || all_black(nx, ny);
            }
            if (outside) border.push_back({x, y, black});
        }
    }
    return border;
}

// The row of the ground a model stands on: of its anchor, or before the cliff whose foot its
// picture covers there.
int prop_floor_row(const HeightModel& heights, const MatchedProp& mp) {
    if (!heights.planned() || heights.plan_at(mp.ax, mp.ay).kind != PlanCell::Kind::Rock) return mp.ay;
    for (int wy = mp.ay + 1; wy <= mp.ay + mp.prop->clear_y1 + 1; ++wy) {
        const PlanCell cell = heights.plan_at(mp.ax, wy);
        if (cell.kind == PlanCell::Kind::Rock) continue;
        const bool ground = cell.kind == PlanCell::Kind::Floor || cell.kind == PlanCell::Kind::Land;
        return ground && cell.height < heights.plan_at(mp.ax, mp.ay).height ? wy : mp.ay;
    }
    return mp.ay;
}

}  // namespace

int walk_foot_below(const WorldMap& world, int x, int y, int rows, int fallback) {
    if (rows <= 0 || !world.has_walk()) return fallback;
    for (int r = y + 1; r <= y + rows; ++r) {
        if (world.walk(x, r) != Walk::Blocked) continue;
        while (r <= y + rows && world.walk(x, r + 1) == Walk::Blocked) ++r;
        return r <= y + rows ? r + 1 : fallback;  // else it is no trunk, but a wood's ground or the map's end
    }
    return fallback;
}

bool layer_occluded_above(const WorldMap& world, const std::vector<std::uint8_t>& pixels,
                          const WorldCell* c, int bg, const ForestTileLookup* fl) {
    const int prio = world.bg_priority(bg);
    for (int upper = 0; upper < 4; ++upper) {
        if (upper == bg || !world.world_layer(upper)) continue;
        if (world.light_layer(upper) && !world.ground_light_layer(upper)) continue;
        const int up = world.bg_priority(upper);
        if (up > prio || (up == prio && upper > bg)) continue;
        const std::uint16_t ue = c->entry[upper];
        if (!ue) continue;
        if (fl && fl->active && world.over_layer(upper) && fl->tile_forest[ue & 0x3FF] >= 0 &&
            fl->mask[c->entry[bg] & 0x3FF] == 0) {
            continue;
        }
        if (tile_fully_opaque(pixels, ue)) return true;
    }
    return false;
}

void match_world_props(const WorldMap& world, const AssetPack& pack,
                       const ForestTileLookup& fl,
                       const std::vector<std::array<int, 4>>& beside,
                       const std::vector<std::uint64_t>& tile_sigs,
                       const std::vector<std::uint8_t>& pixels, int rx, int ry, int span,
                       std::vector<MatchedProp>* matched, std::vector<PropClear>* clears,
                       std::vector<std::uint16_t>* read_tiles) {
    if (!pack.has_props() || tile_sigs.size() != static_cast<std::size_t>(kBgTiles)) return;
    auto cell_has_sig = [&](int wx, int wy, std::uint64_t sig, bool want_light, int* hit_tile,
                            int* hit_bg = nullptr) -> bool {
        const WorldCell* c = world.cell(wx, wy);
        if (!c) return false;
        for (int bg = 0; bg < 4; ++bg) {
            if (!world.world_layer(bg) || world.light_layer(bg) != want_light) continue;
            const std::uint16_t e = c->entry[bg];
            if (!e) continue;
            const int t = e & 0x3FF;
            if (tile_sigs[t] == sig) {
                if (!want_light && layer_occluded_above(world, pixels, c, bg, &fl)) continue;
                if (hit_tile) *hit_tile = t;
                if (hit_bg) *hit_bg = bg;
                return true;
            }
        }
        return false;
    };
    // Resolve every tileset entry once, then walk the window once in row
    // order. Pack order still decides which models reserve their footprint.
    struct Hit { int x, y, tile, bg; };
    std::vector<std::vector<Hit>> hits(pack.props().size());
    std::array<const std::vector<std::size_t>*, kBgTiles> rules{};
    for (int t = 0; t < kBgTiles; ++t) rules[t] = pack.prop_rules(tile_sigs[t]);
    for (int y = ry; y < ry + span; ++y) {
        for (int x = rx; x < rx + span; ++x) {
            const WorldCell* cell = world.cell(x, y);
            if (!cell) continue;
            for (int bg = 0; bg < 4; ++bg) {
                const int t = cell->entry[bg] & 0x3FF;
                if (!rules[t] || !cell->entry[bg] || !world.world_layer(bg)) continue;
                const bool light = world.light_layer(bg);
                const bool covered = !light && layer_occluded_above(world, pixels, cell, bg, &fl);
                for (const std::size_t rule : *rules[t]) {
                    if (pack.props()[rule].match_light != light || (covered && !pack.props()[rule].under)) continue;
                    auto& found = hits[rule];
                    if (found.empty() || found.back().x != x || found.back().y != y) {
                        found.push_back({x, y, t, bg});
                    }
                }
            }
        }
    }
    auto in_beside = [&](int x, int y) {
        for (const auto& b : beside) {
            if (x >= b[0] && x < b[2] && y >= b[1] && y < b[3]) return true;
        }
        return false;
    };
    for (std::size_t rule = 0; rule < hits.size(); ++rule) {
        if (hits[rule].empty()) continue;
        const PropOverride& p = pack.props()[rule];
        using Fragment = PropOverride::Fragment;
        int first_row = ry, end_row = ry + span, first_col = rx, end_col = rx + span;
        int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0;
        if (p.fragment != Fragment::None) {
            // The adjoining map supplies the model. Only its cut-off art
            // reaches this edge. The same stamp inland must remain intact.
            if (!world.map_box(&mx0, &my0, &mx1, &my1) && !world.rom_extent(&mx0, &my0, &mx1, &my1)) continue;
            if (p.fragment == Fragment::North || p.fragment == Fragment::South) {
                const int row = (p.fragment == Fragment::North ? my0 - p.clear_y0 : my1 - 1 - p.clear_y1) - p.foot_dy;
                first_row = std::max(first_row, row);
                end_row = std::min(end_row, row + 1);
            } else {
                const int col = (p.fragment == Fragment::West ? mx0 - p.clear_x0 : mx1 - 1 - p.clear_x1) - p.foot_dx;
                first_col = std::max(first_col, col);
                end_col = std::min(end_col, col + 1);
            }
        }
        for (const auto& [wx, wy, t_anchor, bg_anchor] : hits[rule]) {
            if (wx < first_col || wx >= end_col || wy < first_row || wy >= end_row) continue;
            // Dropping cut-off overhang or standing a cut-off wall applies only
            // on an outer rim, never across a seam with a stitched neighbour.
            if (p.fragment != Fragment::None && (p.drop_blocked || p.model) && !beside.empty()) {
                const int bx = p.fragment == Fragment::West ? mx0 - 1 : p.fragment == Fragment::East ? mx1 : wx;
                const int by = p.fragment == Fragment::North ? my0 - 1 : p.fragment == Fragment::South ? my1 : wy;
                if (in_beside(bx, by)) continue;
            }
            int t_confirm = -1;
            const int fx = wx + p.foot_dx, fy = wy + p.foot_dy;
            if (p.require_blocked && world.has_walk() && world.walk(fx, fy) != Walk::Blocked) {
                continue;
            }
            if (p.open_back > 0 && world.has_walk() &&
                world.walk(fx, fy - p.open_back) != Walk::Open) {
                continue;
            }
            if (p.exclusive) {
                bool claimed = false;
                const int ex = p.exclusive_anchor ? wx : fx, ey = p.exclusive_anchor ? wy : fy;
                for (const PropClear& pc : *clears) {
                    if ((ex >= pc.x0 && ex <= pc.x1 && ey >= pc.y0 && ey <= pc.y1) ||
                        (pc.has_clear_wall && ex >= pc.clear_wall_x0 && ex <= pc.clear_wall_x1 &&
                         ey >= pc.clear_wall_y0 && ey <= pc.clear_wall_y1)) {
                        claimed = true;
                        break;
                    }
                }
                if (claimed) continue;
            }
            if (p.confirm != 0 &&
                !cell_has_sig(wx + p.confirm_dx, wy + p.confirm_dy, p.confirm, p.match_light,
                              &t_confirm)) {
                continue;
            }
            // One solid per painted lid. A stack can also match the
            // single crate rule at exactly the same source tile.
            if (p.solid && std::any_of(matched->begin(), matched->end(), [&](const MatchedProp& m) {
                    return m.prop->solid && m.prop->model == p.model && m.prop->anchor == p.anchor &&
                           m.ax - m.prop->foot_dx == wx && m.ay - m.prop->foot_dy == wy;
                })) continue;
            const std::size_t c_begin = clears->size();
            for (const PropOverride::ClearBox& cb : p.clears) {
                PropClear pc;
                pc.x0 = fx + cb.x0;
                pc.y0 = fy + cb.y0;
                pc.x1 = fx + cb.x1;
                pc.y1 = fy + cb.y1;
                // A floor replacement or separate wall box explicitly reserves
                // the footprint, even if the prop was drawn over wall tiles.
                pc.overlay_only = bg_anchor >= 0 && bg_anchor != world.ground_layer() &&
                                  !p.clear_floor && !p.has_clear_wall;
                pc.light_only = p.match_light;
                pc.glow = static_cast<int>(std::ceil(p.glow.reach / 8.0f));
                if (p.verge_x >= 0) pc.verge_x = wx * 8 + p.verge_x;
                if (p.verge_z >= 0) pc.verge_z = wy * 8 + p.verge_z;
                pc.pours = p.jet_height > 0;
                pc.has_light_z = p.has_light_z;
                pc.light_z = static_cast<float>(fy * 8) + p.light_z;
                pc.clear_floor_all = p.clear_floor_all;
                pc.drop_blocked = p.drop_blocked || p.replace_surface;
                pc.replace_surface = p.replace_surface;
                pc.enclosed = p.backdrop == PropOverride::Backdrop::Room;
                if (p.has_foundation && clears->size() == c_begin) {
                    pc.foot_x = fx;
                    pc.foot_y = fy;
                    pc.base_x0 = p.foundation.x0;
                    pc.base_y0 = p.foundation.y0;
                    pc.base_x1 = p.foundation.x1;
                    pc.base_y1 = p.foundation.y1;
                }
                pc.has_span = p.has_span;
                if (p.has_span) {
                    pc.span_x0 = fx + p.span_x0;
                    pc.span_y0 = fy + p.span_y0;
                    pc.span_x1 = fx + p.span_x1;
                    pc.span_y1 = fy + p.span_y1;
                }
                pc.has_clear_wall = p.has_clear_wall;
                if (p.has_clear_wall) {
                    pc.clear_wall_x0 = fx + p.clear_wall_x0;
                    pc.clear_wall_y0 = fy + p.clear_wall_y0;
                    pc.clear_wall_x1 = fx + p.clear_wall_x1;
                    pc.clear_wall_y1 = fy + p.clear_wall_y1;
                }
                if (p.model && p.model->size_x > 0 && p.model->size_y > 0) {
                    const float facing = std::fmod(std::fabs(p.facing_deg), 180.0f);
                    const bool turned = facing > 45.0f && facing < 135.0f;
                    const float hx = 0.5f * p.scale * static_cast<float>(turned ? p.model->size_y : p.model->size_x);
                    const float hz = 0.5f * p.scale * static_cast<float>(turned ? p.model->size_x : p.model->size_y);
                    const float mx = static_cast<float>(fx * 8) + p.origin[0];
                    const float mz = static_cast<float>(fy * 8) + p.origin[2];
                    pc.body_x0 = static_cast<int>(std::ceil((mx - hx - 4.0f) / 8.0f));
                    pc.body_x1 = static_cast<int>(std::floor((mx + hx - 4.0f) / 8.0f));
                    pc.body_y0 = static_cast<int>(std::ceil((mz - hz - 4.0f) / 8.0f));
                    pc.body_y1 = static_cast<int>(std::floor((mz + hz - 4.0f) / 8.0f));
                    pc.has_body = pc.body_x0 <= pc.body_x1 && pc.body_y0 <= pc.body_y1;
                }
                if (pixels.size() >= static_cast<std::size_t>(kBgTiles) * 256) pc.border = border_over(world, pixels, pc);
                clears->push_back(pc);
            }
            matched->push_back({&p, fx, fy, c_begin, clears->size()});
            const auto& light = p.light_clear;
            if (light.x1 >= light.x0) {
                PropClear pc;
                pc.light_only = true;
                pc.x0 = fx + light.x0;
                pc.y0 = fy + light.y0;
                pc.x1 = fx + light.x1;
                pc.y1 = fy + light.y1;
                clears->push_back(pc);
            }
            if (t_anchor >= 0) read_tiles->push_back(static_cast<std::uint16_t>(t_anchor));
            if (t_confirm >= 0) read_tiles->push_back(static_cast<std::uint16_t>(t_confirm));
        }
    }
    // An exclusive floor prop whose anchor falls inside a wall-backed prop's
    // clear_wall box matched baked wall-furniture art (e.g. a coffee table
    // matching the top of a tall bookshelf loaded later in pack order): drop it.
    bool any_dropped = false;
    std::vector<bool> keep(matched->size(), true);
    for (std::size_t i = 0; i < matched->size(); ++i) {
        const MatchedProp& mp = (*matched)[i];
        if (!mp.prop->exclusive) continue;
        for (std::size_t j = 0; j < matched->size(); ++j) {
            if (i == j) continue;
            const MatchedProp& other = (*matched)[j];
            if (!other.prop->has_clear_wall) continue;
            if (mp.ax >= other.ax + other.prop->clear_wall_x0 &&
                mp.ax <= other.ax + other.prop->clear_wall_x1 &&
                mp.ay >= other.ay + other.prop->clear_wall_y0 &&
                mp.ay <= other.ay + other.prop->clear_wall_y1) {
                // Unless that "wall" is open floor the exclusive prop stands
                // on: then the other matched shared art away from any wall
                // (a north-wall palm on the fronds of a fern seen over the
                // south wall) and is the one dropped.
                if (world.has_walk() && world.walk(mp.ax, mp.ay) == Walk::Open) {
                    bool all_open = true;
                    for (int y = other.ay + other.prop->clear_wall_y0;
                         all_open && y <= other.ay + other.prop->clear_wall_y1; ++y) {
                        for (int x = other.ax + other.prop->clear_wall_x0;
                             x <= other.ax + other.prop->clear_wall_x1; ++x) {
                            if (world.walk(x, y) != Walk::Open) {
                                all_open = false;
                                break;
                            }
                        }
                    }
                    if (all_open) {
                        keep[j] = false;
                        any_dropped = true;
                        continue;
                    }
                }
                keep[i] = false;
                any_dropped = true;
                break;
            }
        }
    }
    if (any_dropped) {
        std::vector<MatchedProp> kept_matched;
        std::vector<PropClear> kept_clears;
        kept_matched.reserve(matched->size());
        kept_clears.reserve(clears->size());
        for (std::size_t i = 0; i < matched->size(); ++i) {
            if (!keep[i]) continue;
            MatchedProp mp = (*matched)[i];
            const std::size_t nb = kept_clears.size();
            for (std::size_t c = mp.clear_begin; c < mp.clear_end; ++c) {
                kept_clears.push_back((*clears)[c]);
            }
            mp.clear_begin = nb;
            mp.clear_end = kept_clears.size();
            kept_matched.push_back(mp);
        }
        *matched = std::move(kept_matched);
        *clears = std::move(kept_clears);
    }
    // Keep fragment boxes through the clear-list compaction above. They
    // participate in the height solve but never enqueue a second model.
    std::erase_if(*matched, [](const MatchedProp& m) { return !m.prop->model; });
}

int prop_floor_lift(const HeightModel& heights, int ax, int ay) {
    constexpr int kPast = 12;  // tiles
    for (int far = 1; far <= kPast && heights.planned() && heights.plan_at(ax, ay).kind == PlanCell::Kind::Void; ++far) {
        for (const auto& [dx, dy] : {std::pair{0, -1}, {1, 0}, {-1, 0}, {0, 1}}) {
            const PlanCell::Kind kind = heights.plan_at(ax + far * dx, ay + far * dy).kind;
            if (kind != PlanCell::Kind::Floor && kind != PlanCell::Kind::Land) continue;
            ax += far * dx;
            ay += far * dy;
            break;
        }
    }
    if (!heights.inside(ax, ay)) return 0;
    const ArtCell& a = heights.at(ax, ay);
    if (a.kind == ArtCell::Face) return a.stood ? a.art_base : a.base;
    return a.lift;
}

int prop_floor_lift(const HeightModel& heights, const MatchedProp& mp) { return prop_floor_lift(heights, mp.ax, prop_floor_row(heights, mp)); }

PropPlace prop_place(const HeightModel& heights, const MatchedProp& mp) {
    const PropOverride& p = *mp.prop;
    const int row = prop_floor_row(heights, mp), lift = prop_floor_lift(heights, mp.ax, row);
    PropPlace at{static_cast<float>((lift + heights.base()) * 8) + p.origin[1] + mp.stack_y,
                 static_cast<float>((mp.ay + heights.depth_shift(lift)) * 8) + p.origin[2] + mp.stack_z};
    if (row != mp.ay) at.z = std::max(at.z, static_cast<float>(row * 8 + 4));  // out of the wall
    if (!heights.planned() || !p.has_span || p.span_x1 - p.span_x0 <= p.span_y1 - p.span_y0) return at;
    int deck = -1, north = 0, south = 0;
    for (int wy = mp.ay + p.span_y0; wy <= mp.ay + p.span_y1; ++wy) {
        const PlanCell cell = heights.plan_at(mp.ax + (p.span_x0 + p.span_x1) / 2, wy);
        if (cell.deck < 0) continue;
        if (deck < 0) north = wy;
        deck = cell.deck;
        south = wy;
    }
    if (deck < 0 || deck == lift) return at;
    int surface = 0;  // of the deck over the model's foot: the top of its middle
    for (const VoxModel::Voxel& v : p.model->voxels) {
        if (v.x == p.model->size_x / 2 && v.y == p.model->size_y / 2) surface = std::max(surface, v.z + 1);
    }
    at.y = static_cast<float>((deck + heights.base()) * 8) - static_cast<float>(surface) * p.scale;
    at.z = static_cast<float>((north + south + 1) * 4);
    return at;
}

std::pair<int, int> rows_round_model(const MatchedProp& mp) {
    constexpr int kFar = 1 << 20;
    const PropOverride& p = *mp.prop;
    if (!p.model || p.origin[1] < 0) return {-kFar, kFar};  // a sheet of ground is no more than that
    const bool aside = std::abs(std::abs(std::sin(p.facing_deg * 0.0174532925f)) - 1.0f) < 0.1f;
    const float half = 0.5f * p.scale * static_cast<float>(aside ? p.model->size_x : p.model->size_y);
    const float middle = static_cast<float>(mp.ay * 8) + p.origin[2] + mp.stack_z;
    return {static_cast<int>(std::floor((middle - half) / 8.0f)) - 1, static_cast<int>(std::ceil((middle + half) / 8.0f))};
}

void place_stacked_props(const HeightModel& heights, std::vector<MatchedProp>& props) {
    if (!heights.indoors()) return;
    for (MatchedProp& upper : props) {
        const auto& p = *upper.prop;
        if (!p.clear_floor_all || !heights.inside(upper.ax, upper.ay)) continue;
        const ArtCell& a = heights.at(upper.ax, upper.ay);
        if (!a.stood || a.kind != ArtCell::Face || upper.ay + p.clear_y1 > a.face_bottom) continue;
        for (const MatchedProp& lower : props) {
            const auto& q = *lower.prop;
            if (q.model != p.model || lower.ay <= upper.ay ||
                lower.ay + q.clear_y1 <= a.face_bottom ||
                lower.ay + q.clear_y0 > a.face_bottom + 1) continue;
            const float dx = (lower.ax - upper.ax) * 8 + q.origin[0] - p.origin[0];
            if (std::abs(dx) > p.model->size_x * p.scale * 0.5f) continue;
            upper.stack_y = q.model->size_z * q.scale;
            upper.stack_z = (lower.ay - upper.ay) * 8 + q.origin[2] - p.origin[2];
            break;
        }
    }
}

void place_on_models(const HeightModel& heights, std::vector<MatchedProp>& props) {
    constexpr float kAside = 6.0f, kAlong = 12.0f;  // px a drawn chimney and the model's may differ by
    for (MatchedProp& upper : props) {
        if (!upper.prop->on_top) continue;
        const PropPlace own = prop_place(heights, upper);
        const float foot_x = static_cast<float>(upper.ax * 8) + upper.prop->origin[0];
        const float foot_row = static_cast<float>(upper.ay * 8) + upper.prop->origin[2];
        float best = 0.0f;
        for (const MatchedProp& lower : props) {
            const PropOverride& q = *lower.prop;
            if (!q.model || q.on_top || q.match_light || q.facing_deg != 0.0f) continue;
            const PropPlace at = prop_place(heights, lower);
            const float left = static_cast<float>(lower.ax * 8) + q.origin[0] - static_cast<float>(q.model->size_x) * q.scale * 0.5f;
            const float front = at.z + static_cast<float>(q.model->size_y) * q.scale * 0.5f;
            const float drawn_down = heights.depth_shift_px(at.y) - at.y;  // from a height to the picture's row
            if (foot_x < left - kAside || foot_x > left + static_cast<float>(q.model->size_x) * q.scale + kAside) continue;
            for (const VoxModel::Voxel& v : q.model->voxels) {
                const float top = at.y + static_cast<float>(v.z + 1) * q.scale;
                const float z = front - (static_cast<float>(v.y) + 0.5f) * q.scale;
                if (top <= best || std::abs(left + (static_cast<float>(v.x) + 0.5f) * q.scale - foot_x) > kAside ||
                    std::abs(z - top - drawn_down - foot_row) > kAlong) continue;
                best = top;
                upper.stack_y = top - own.y + upper.prop->origin[1];
                upper.stack_z = z - own.z;
            }
        }
    }
}

}  // namespace log2v
