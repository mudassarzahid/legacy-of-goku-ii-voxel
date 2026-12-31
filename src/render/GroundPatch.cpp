// The ground and the walls where a model took the place of what was painted there: what goes on under it,
// what is behind it, and the shadows painted beside it.
#include <algorithm>
#include <array>
#include <bitset>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <map>
#include <set>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "core/Math.h"
#include "core/StageClock.h"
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

std::uint16_t pick_modal_tile(const std::map<std::uint16_t, int>& counts) {
    int best_c = 0;
    std::uint16_t best_e = 0;
    for (const auto& [e, cnt] : counts) {
        if (cnt > best_c || (cnt == best_c && e < best_e)) {
            best_c = cnt;
            best_e = e;
        }
    }
    return best_e;
}

// How often the art of a paved floor repeats, in tiles (0: it does not, as on grass). A slab of the
// laboratories is 4 tiles wide, its joints painted on some of them: one of those laid cell by cell
// drew a joint on every row where furniture had been cleared away.
struct FloorTiling {
    int across = 0, down = 0;
    bool found() const { return across > 0 && down > 0; }
};

template <class FloorAt>
FloorTiling measure_floor_tiling(int x0, int y0, int x1, int y1, const FloorAt& floor_at) {
    constexpr int kLongest = 8, kFewest = 48;
    const auto repeats = [&](int dx, int dy) {
        int same = 0, pairs = 0;
        for (int y = y0; y <= y1 - dy; ++y) {
            for (int x = x0; x <= x1 - dx; ++x) {
                const std::uint16_t a = floor_at(x, y), b = a ? floor_at(x + dx, y + dy) : std::uint16_t{0};
                if (!b) continue;
                ++pairs;
                same += a == b ? 1 : 0;
            }
        }
        return pairs < kFewest ? 0.0f : static_cast<float>(same) / static_cast<float>(pairs);
    };
    const auto period = [&](int dx, int dy) {
        const float next = repeats(dx, dy);
        float best = std::max(0.5f, next + 0.2f);
        int found = 0;
        for (int n = 2; n <= kLongest; ++n) {
            const float r = repeats(dx * n, dy * n);
            if (r <= best) continue;
            best = r + 0.05f;  // a multiple of the period repeats as well
            found = n;
        }
        return found ? found : (next > 0.9f ? 1 : 0);
    };
    return {period(1, 0), period(0, 1)};
}

// The nearest floor that lies in the slabs as (x, y) does.
template <class FloorAt>
std::uint16_t same_place_in_slab(const FloorTiling& tiling, int x, int y, const FloorAt& floor_at) {
    constexpr int kReach = 24;
    std::uint16_t best = 0;
    int best_far = kReach * kReach;
    for (int dy = -kReach / tiling.down * tiling.down; dy <= kReach; dy += tiling.down) {
        for (int dx = -kReach / tiling.across * tiling.across; dx <= kReach; dx += tiling.across) {
            const int far = dx * dx + dy * dy;
            if (far >= best_far) continue;
            if (const std::uint16_t e = floor_at(x + dx, y + dy)) {
                best = e;
                best_far = far;
            }
        }
    }
    return best;
}

// A wall's plaster: the tile that is most of it, and in how many of its columns the wall has each.
struct WallPlaster {
    std::uint16_t tile = 0;
    std::map<std::uint16_t, int> counts;
    std::set<std::uint16_t> marked;  // those with a colour on them that the rest of it hardly has
};

void find_marked(const std::vector<std::uint8_t>& pixels, const std::uint32_t* tile_rgb, WallPlaster* wall) {
    constexpr int kRare = 3, kMark = 3;  // % of the wall, px of a tile
    if (!wall->tile || !tile_rgb || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return;
    const auto colour = [&](std::uint16_t e, int p) {
        const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256 + static_cast<std::size_t>(p) * 4;
        return px[0] | px[1] << 8 | px[2] << 16;
    };
    std::unordered_map<int, int> share;
    int all = 0;
    for (const auto& [tile, columns] : wall->counts) {
        if (!same_colour_family(tile_rgb[tile & 0x3FFu], tile_rgb[wall->tile & 0x3FFu])) continue;
        for (int p = 0; p < 64; ++p) share[colour(tile, p)] += columns;
        all += 64 * columns;
    }
    for (const auto& [tile, _] : wall->counts) {
        int rare = 0;
        for (int p = 0; p < 64; ++p) rare += share[colour(tile, p)] * 100 < kRare * all ? 1 : 0;
        if (rare > kMark) wall->marked.insert(tile);
    }
}

// Leaves of a wall row's tiles those of its plaster that the wall repeats beside each other: another
// has the edge of a door or a shadow on it, though that may go on for rows. Where the row has only
// such, it takes the plaster of another row. One that
// has none, a skirting board, stays as it is.
void keep_bare_wall(const WallPlaster& wall, const std::uint32_t* tile_rgb, std::map<std::uint16_t, int>* row,
                    std::map<std::uint16_t, int>* same_parity) {
    if (!wall.tile || !tile_rgb) return;
    constexpr int kRepeats = 2;
    const auto plaster = [&](const auto& t) { return same_colour_family(tile_rgb[t.first & 0x3FFu], tile_rgb[wall.tile & 0x3FFu]); };
    const auto stained = [&](const auto& t) {
        const auto of = wall.counts.find(t.first);
        return !plaster(t) || of == wall.counts.end() || of->second < kRepeats || wall.marked.contains(t.first);
    };
    if (std::none_of(row->begin(), row->end(), plaster)) return;
    std::erase_if(*row, stained);
    std::erase_if(*same_parity, stained);
    if (row->empty()) (*row)[wall.tile] = 1;
}

// The ground and the walls round the props of one map, once their models have taken their place.
struct PropGround {
    const WorldMap& world;
    const HeightModel& heights;
    const std::vector<MatchedProp>& matched_props;
    const std::vector<PropClear>& prop_clears;
    const GroundPattern* biome_pattern;
    const int rx, ry, span;
    const std::uint32_t* tile_rgb;
    const std::vector<std::uint8_t>& pixels;
    std::vector<std::uint16_t>* ground_replace;
    std::vector<std::uint8_t>* hide_layers;
    std::vector<std::uint16_t>* read_tiles;
    const int ground = world.ground_layer();

    // On a mesa painted over the walker its top goes on under the model.
    void lay_mesa_tops() {
        for (const MatchedProp& mp : matched_props) {
            if (!heights.inside(mp.ax, mp.ay)) continue;
            const int floor_lift = prop_floor_lift(heights, mp);
            const int bx0 = mp.ax + mp.prop->clear_x0, by0 = mp.ay + mp.prop->clear_y0;
            const int bx1 = mp.ax + mp.prop->clear_x1, by1 = mp.ay + mp.prop->clear_y1;
            int total_border = 0, mesa_border = 0;
            std::map<std::uint16_t, int> phase_counts[3][3];
            std::map<std::uint16_t, int> overall_counts;
            auto sample_border = [&](int wx, int wy) {
                if (!heights.inside(wx, wy)) return;
                const ArtCell& a = heights.at(wx, wy);
                if (a.kind != ArtCell::Ground || a.outside || a.prop >= 0 || a.lift != floor_lift) return;
                ++total_border;
                const WorldCell* c = world.cell(wx, wy);
                if (!c || !a.over_mesa) return;
                std::uint16_t oe = 0;
                for (int bg = 0; bg < 4; ++bg) {
                    if (world.world_layer(bg) && !world.light_layer(bg) && world.over_layer(bg) &&
                        c->entry[bg] != 0) {
                        oe = c->entry[bg];
                        break;
                    }
                }
                if (!oe) return;
                ++mesa_border;
                const int px = ((wx % 3) + 3) % 3, py = ((wy % 3) + 3) % 3;
                ++phase_counts[px][py][oe];
                ++overall_counts[oe];
            };
            for (int wx = bx0 - 1; wx <= bx1 + 1; ++wx) {
                sample_border(wx, by0 - 1);
                sample_border(wx, by1 + 1);
            }
            for (int wy = by0; wy <= by1; ++wy) {
                sample_border(bx0 - 1, wy);
                sample_border(bx1 + 1, wy);
            }
            for (int wy = by0; wy <= by1; ++wy) {
                for (int wx = bx0; wx <= bx1; ++wx) {
                    if (heights.inside(wx, wy) && heights.at(wx, wy).prop < 0) sample_border(wx, wy);
                }
            }
            // A mesa footprint: at least half its border is over-layer mesa top.
            if (mesa_border == 0 || mesa_border * 2 < total_border || overall_counts.empty()) continue;
            const std::uint16_t common_tile = pick_modal_tile(overall_counts);
            std::uint16_t phase_tile[3][3]{};
            for (int px = 0; px < 3; ++px) {
                for (int py = 0; py < 3; ++py) phase_tile[px][py] = pick_modal_tile(phase_counts[px][py]);
            }
            if (ground_replace->empty()) {
                ground_replace->assign(static_cast<std::size_t>(span * span), 0);
            }
            for (std::size_t ci = mp.clear_begin; ci < mp.clear_end; ++ci) {
                const PropClear& pc = prop_clears[ci];
                for (int wy = std::max(ry, pc.y0); wy <= std::min(ry + span - 1, pc.y1); ++wy) {
                    for (int wx = std::max(rx, pc.x0); wx <= std::min(rx + span - 1, pc.x1); ++wx) {
                        const ArtCell& a = heights.at(wx, wy);
                        if ((a.prop != static_cast<int>(ci) && !a.border) || a.lift != floor_lift) continue;
                        const WorldCell* c = world.cell(wx, wy);
                        if (!c) continue;
                        bool has_over_tile = false;
                        for (int bg = 0; bg < 4; ++bg) {
                            if (world.world_layer(bg) && !world.light_layer(bg) && world.over_layer(bg) &&
                                c->entry[bg] != 0) {
                                has_over_tile = true;
                                break;
                            }
                        }
                        if (!has_over_tile) continue;
                        const int px = ((wx % 3) + 3) % 3, py = ((wy % 3) + 3) % 3;
                        const std::uint16_t rep = phase_tile[px][py] ? phase_tile[px][py] : common_tile;
                        if (!rep) continue;
                        (*ground_replace)[static_cast<std::size_t>((wy - ry) * span + (wx - rx))] = rep;
                        read_tiles->push_back(static_cast<std::uint16_t>(rep & 0x3FFu));
                    }
                }
            }
        }
    }

    // How often each tile is open floor.
    std::array<int, 1024> count_open_floor() const {
        std::array<int, 1024> open_tile_freq{};
        for (int ly = 0; ly < span; ++ly) {
            const int wy = ry + ly;
            for (int lx = 0; lx < span; ++lx) {
                const int wx = rx + lx;
                if (!heights.inside(wx, wy)) continue;
                const ArtCell& a = heights.at(wx, wy);
                if (a.kind != ArtCell::Ground || a.outside || a.prop >= 0) continue;
                if (world.walk(wx, wy) != Walk::Open) continue;
                const WorldCell* c = world.cell(wx, wy);
                if (c && c->entry[ground]) ++open_tile_freq[c->entry[ground] & 0x3FFu];
            }
        }
        return open_tile_freq;
    }

    // Props with clear_floor=1: each cleared cell takes clean open floor from
    // the biome pattern (when the local floor matches its colour family), else
    // the nearest clean open floor of its column (then its row's sides), else
    // the border's modal tile. Counting open-floor tile frequency keeps rare
    // one-off building-rim tiles (with baked facade pixels) from being cloned
    // across a cleared column.
    void lay_clean_floor() {
        const std::array<int, 1024> open_tile_freq = count_open_floor();
        constexpr int kCleanFloorMinCount = 4;
        for (const MatchedProp& mp : matched_props) {
            if (!mp.prop->clear_floor || !heights.inside(mp.ax, mp.ay)) continue;
            const int floor_lift = prop_floor_lift(heights, mp);
            const int bx0 = mp.ax + mp.prop->clear_x0, by0 = mp.ay + mp.prop->clear_y0;
            const int bx1 = mp.ax + mp.prop->clear_x1, by1 = mp.ay + mp.prop->clear_y1;
            auto open_floor = [&](int wx, int wy) -> std::uint16_t {
                if (!heights.inside(wx, wy)) return 0;
                const ArtCell& a = heights.at(wx, wy);
                if (a.kind != ArtCell::Ground || a.outside || a.lift != floor_lift) return 0;
                if (mp.prop->clear_floor_all && a.prop >= 0) return 0;
                if (world.walk(wx, wy) != Walk::Open) return 0;
                const WorldCell* c = world.cell(wx, wy);
                return c ? c->entry[ground] : 0;
            };
            auto is_clean = [&](std::uint16_t e) {
                return e != 0 && open_tile_freq[e & 0x3FFu] >= kCleanFloorMinCount;
            };
            std::map<std::uint16_t, int> border_counts;
            std::map<std::uint16_t, int> clean_border_counts;
            for (int wy = by0 - 2; wy <= by1 + 2; ++wy) {
                for (int wx = bx0 - 2; wx <= bx1 + 2; ++wx) {
                    if (wx >= bx0 && wx <= bx1 && wy >= by0 && wy <= by1) continue;
                    if (const std::uint16_t e = open_floor(wx, wy)) {
                        ++border_counts[e];
                        if (is_clean(e)) ++clean_border_counts[e];
                    }
                }
            }
            const auto& active_border = clean_border_counts.empty() ? border_counts : clean_border_counts;
            auto same_family = [&](std::uint16_t a, std::uint16_t b) {
                return !tile_rgb || !a || !b || same_colour_family(tile_rgb[a & 0x3FFu], tile_rgb[b & 0x3FFu]);
            };
            // Scored by colour family: the grass round a stump is many rare tiles,
            // a path beside it a few repeating ones.
            std::uint16_t fallback = pick_by_colour_family(active_border, tile_rgb);
            if (!fallback) fallback = world.dominant_ground();
            // Floor nothing stands on: its shadows and feet are painted on the rest.
            auto bare_floor = [&](int wx, int wy) -> std::uint16_t {
                const std::uint16_t e = open_floor(wx, wy);
                return is_clean(e) && heights.at(wx, wy).prop < 0 ? e : std::uint16_t{0};
            };
            constexpr int kTilingReach = 12;
            const FloorTiling tiling = measure_floor_tiling(bx0 - kTilingReach, by0 - kTilingReach, bx1 + kTilingReach,
                                                            by1 + kTilingReach, bare_floor);
            if (ground_replace->empty()) {
                ground_replace->assign(static_cast<std::size_t>(span * span), 0);
            }
            const auto [behind, before] = rows_round_model(mp);
            const auto all_black = [&](std::uint16_t e) {
                const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256;
                for (int p = 0; p < 64; ++p) {
                    if (px[p * 4 + 3] != 0 && px[p * 4] + px[p * 4 + 1] + px[p * 4 + 2] >= 60) return false;
                }
                return true;
            };
            for (std::size_t ci = mp.clear_begin; ci < mp.clear_end; ++ci) {
                const PropClear& pc = prop_clears[ci];
                for (int wy = std::max(ry, pc.y0); wy <= std::min(ry + span - 1, pc.y1); ++wy) {
                    for (int wx = std::max(rx, pc.x0); wx <= std::min(rx + span - 1, pc.x1); ++wx) {
                        const ArtCell& a = heights.at(wx, wy);
                        if ((a.prop != static_cast<int>(ci) && !a.border) || a.lift != floor_lift) continue;
                        const WorldCell* c = world.cell(wx, wy);
                        const std::uint16_t cur = c ? c->entry[ground] : 0;
                        if (!mp.prop->clear_floor_all && world.walk(wx, wy) == Walk::Open && cur != 0) continue;
                        std::uint16_t col_clean = 0, col_any = 0;
                        int clean_score = -1, clean_dist = 999;
                        int any_score = -1, any_dist = 999;
                        // Behind the model goes on what lies behind it: grass behind a wall by a pavement.
                        const auto clean_on = [&](int from, int to) {
                            for (int sy = from; sy <= to; ++sy) {
                                if (is_clean(open_floor(wx, sy))) return true;
                            }
                            return false;
                        };
                        int north = by0 - 2, south = by1 + 3;
                        if (wy <= behind && clean_on(north, wy)) south = wy;
                        else if (wy >= before && clean_on(wy, south)) north = wy;
                        for (int sy = north; sy <= south; ++sy) {
                            const std::uint16_t e = open_floor(wx, sy);
                            if (!e) continue;
                            const int sc = colour_family_count(e, active_border, tile_rgb);
                            const int dist = std::abs(sy - wy);
                            if (is_clean(e)) {
                                if (dist < clean_dist || (dist == clean_dist && sc > clean_score)) {
                                    col_clean = e;
                                    clean_score = sc;
                                    clean_dist = dist;
                                }
                            } else if (sy >= by0 && sy <= by1) {
                                if (dist < any_dist || (dist == any_dist && sc > any_score)) {
                                    col_any = e;
                                    any_score = sc;
                                    any_dist = dist;
                                }
                            }
                        }
                        std::uint16_t rep = 0;
                        if (tiling.found()) {
                            const auto like_here = [&](std::uint16_t e) { return same_family(e, col_clean ? col_clean : fallback) ? e : std::uint16_t{0}; };
                            rep = like_here(same_place_in_slab(tiling, wx, wy, bare_floor));
                            // Where another floor meets this one (a lit strip), what lies nearest may be of that.
                            if (!rep) rep = same_place_in_slab(tiling, wx, wy, [&](int x, int y) { return like_here(bare_floor(x, y)); });
                        }
                        if (!rep && biome_pattern && biome_pattern->valid()) {
                            const std::uint16_t bp = biome_pattern->tile_at(wx, wy);
                            const std::uint16_t ref = col_clean ? col_clean : fallback;
                            // Match the local column/border colour family so a grass
                            // biome never overwrites a paved porch (or vice versa).
                            if (bp && same_family(bp, ref)) rep = bp;
                        }
                        if (!rep) rep = col_clean;
                        if (!rep) {
                            const int xs[] = {bx0 - 1, bx1 + 1, bx0 - 2, bx1 + 2};
                            int side_score = -1, side_dist = 999;
                            for (const int sx : xs) {
                                const std::uint16_t e = open_floor(sx, wy);
                                if (!e) continue;
                                if (!clean_border_counts.empty() && !is_clean(e)) continue;
                                const int sc = colour_family_count(e, active_border, tile_rgb);
                                const int dist = std::abs(sx - wx);
                                if (sc > side_score || (sc == side_score && dist < side_dist)) {
                                    rep = e;
                                    side_score = sc;
                                    side_dist = dist;
                                }
                            }
                        }
                        if (!rep) rep = col_any ? col_any : fallback;
                        if (rep && !(all_black(rep) && cur != 0 && !all_black(cur))) {  // never the dark for a floor
                            (*ground_replace)[static_cast<std::size_t>((wy - ry) * span + (wx - rx))] = rep;
                            read_tiles->push_back(static_cast<std::uint16_t>(rep & 0x3FFu));
                        }
                    }
                }
            }
        }
    }

    bool in_any_wall_box(int wx, int wy) const {
            for (const MatchedProp& omp : matched_props) {
                if (omp.prop->has_clear_wall &&
                    wx >= omp.ax + omp.prop->clear_wall_x0 && wx <= omp.ax + omp.prop->clear_wall_x1 &&
                    wy >= omp.ay + omp.prop->clear_wall_y0 && wy <= omp.ay + omp.prop->clear_wall_y1) {
                    return true;
                }
                for (std::size_t ci = omp.clear_begin; ci < omp.clear_end; ++ci) {
                    const PropClear& pc = prop_clears[ci];
                    if (wx >= pc.x0 && wx <= pc.x1 && wy >= pc.y0 && wy <= pc.y1) return true;
                }
            }
            return false;
    }

    // Props with clear_wall=x0,y0,x1,y1 (or whose clear box overlapped the
    // bottom of a room wall that HeightObjects stood back up behind the prop):
    // hide front overlay layers on those wall rows and replace baked
    // ground-layer furniture art with clean same-row wallpaper beside it.
    void clean_walls() {
        std::uint8_t front_mask = 0;
        std::uint8_t non_over_front_mask = 0;
        for (int bg = 0; bg < 4; ++bg) {
            if (bg != ground && world.world_layer(bg) && !world.light_layer(bg) &&
                !world.behind_ground(bg)) {
                front_mask |= static_cast<std::uint8_t>(1u << bg);
                if (!world.over_layer(bg)) {
                    non_over_front_mask |= static_cast<std::uint8_t>(1u << bg);
                }
            }
        }
        const auto usable_wall = [&](std::uint16_t entry) {
            if (!entry || !tile_rgb) return entry != 0;
            const auto rgb = tile_rgb[entry & 0x3FFu];
            return tile_opacity(rgb) == 64 && !same_colour_family(rgb, 0);
        };
        // The bare wall beside a box, of the wall that ends in `face_bottom`: how often each tile is there.
        const auto count_wall_beside = [&](int wx0, int wx1, int wy, int face_bottom, int step, std::map<std::uint16_t, int>* counts,
                                           std::set<std::pair<std::uint16_t, int>>* columns = nullptr) {
            constexpr int kBeside = 16;
            for (int sx = std::max(rx, wx0 - kBeside); sx <= std::min(rx + span - 1, wx1 + kBeside); sx += step) {
                if (in_any_wall_box(sx, wy) || !heights.inside(sx, wy)) continue;
                const ArtCell& sa = heights.at(sx, wy);
                if (sa.kind != ArtCell::Face || sa.outside || sa.card || sa.face_bottom != face_bottom) continue;
                const WorldCell* sc = world.cell(sx, wy);
                if (!sc || !usable_wall(sc->entry[ground])) continue;
                ++(*counts)[sc->entry[ground]];
                if (columns) columns->insert({sc->entry[ground], sx});
            }
        };
        const auto clean_wall_box = [&](int wx0, int wy0, int wx1, int wy1, bool replace_ground, bool only_stood_face) {
            // What the wall is of: of its rows windows, doors and pictures each take some, the plaster is in all.
            std::map<int, WallPlaster> plaster;  // by face_bottom
            const auto plaster_of = [&](int face_bottom) -> const WallPlaster& {
                const auto [it, fresh] = plaster.try_emplace(face_bottom);
                if (!fresh) return it->second;
                constexpr int kHighest = 16;
                std::vector<std::map<std::uint16_t, int>> rows;
                std::map<std::uint16_t, int>& all = it->second.counts;
                std::set<std::pair<std::uint16_t, int>> columns;
                for (int wy = std::max(ry, face_bottom - kHighest); wy <= std::min(ry + span - 1, face_bottom); ++wy) {
                    count_wall_beside(wx0, wx1, wy, face_bottom, 1, &rows.emplace_back(), &columns);
                }
                for (const auto& [tile, _] : columns) ++all[tile];
                std::pair<int, int> best{0, 0};
                for (const auto& [tile, _] : all) {
                    const auto in = std::count_if(rows.begin(), rows.end(), [&, t = tile](const auto& row) { return colour_family_count(t, row, tile_rgb) > 0; });
                    const std::pair<int, int> score{static_cast<int>(in), colour_family_count(tile, all, tile_rgb)};
                    if (score <= best) continue;
                    best = score;
                    it->second.tile = tile;
                }
                find_marked(pixels, tile_rgb, &it->second);
                return it->second;
            };
            for (int wy = std::max(ry, wy0); wy <= std::min(ry + span - 1, wy1); ++wy) {
                for (int wx = std::max(rx, wx0); wx <= std::min(rx + span - 1, wx1); ++wx) {
                    if (!heights.inside(wx, wy)) continue;
                    const ArtCell& a = heights.at(wx, wy);
                    if (only_stood_face) {
                        if (!a.stood || a.kind != ArtCell::Face || a.prop >= 0) continue;
                    }
                    const std::size_t idx = static_cast<std::size_t>((wy - ry) * span + (wx - rx));
                    // Preserve perimeter art across a wall clear. A crown over
                    // open interior floor belongs to the replaced prop.
                    const bool rim = !a.stood && (world.walk(wx, wy) != Walk::Open ||
                        (wx > rx && heights.inside(wx - 1, wy) && heights.at(wx - 1, wy).outside) ||
                        (wx < rx + span - 1 && heights.inside(wx + 1, wy) && heights.at(wx + 1, wy).outside));
                    const std::uint8_t mask = rim ? non_over_front_mask : front_mask;
                    if (mask != 0 && hide_layers) {
                        if (hide_layers->empty()) {
                            hide_layers->assign(static_cast<std::size_t>(span * span), 0);
                        }
                        (*hide_layers)[idx] |= mask;
                    }
                    if (replace_ground && (a.stood || a.given) && a.kind == ArtCell::Face) {
                        // When a cabinet or plant is on a separate layer the wall
                        // underneath is already complete, including patterned trim.
                        const WorldCell* own = world.cell(wx, wy);
                        bool layered = false;
                        for (int bg = 0; own && bg < 4; ++bg) {
                            if ((non_over_front_mask & (1u << bg)) && own->entry[bg]) layered = true;
                        }
                        if (own && !a.given && usable_wall(own->entry[ground])) {
                            if (layered) continue;
                            // Repeated plaster already runs through the clear box.
                            bool repeated = false;
                            for (int sx = wx0; sx <= wx1; ++sx) {
                                if (wx == sx) continue;
                                const WorldCell* sc = world.cell(sx, wy);
                                if (sc && sc->entry[ground] == own->entry[ground]) repeated = true;
                            }
                            if (repeated) continue;
                        }
                        std::map<std::uint16_t, int> parity_counts, any_counts;
                        count_wall_beside(wx0, wx1, wy, a.face_bottom, 1, &any_counts);
                        count_wall_beside(wx0 - (wx0 ^ wx) % 2, wx1, wy, a.face_bottom, 2, &parity_counts);
                        keep_bare_wall(plaster_of(a.face_bottom), tile_rgb, &any_counts, &parity_counts);
                        std::uint16_t rep = pick_by_colour_family(parity_counts, tile_rgb);
                        if (!rep) rep = pick_by_colour_family(any_counts, tile_rgb);
                        if (rep) {
                            if (ground_replace->empty()) {
                                ground_replace->assign(static_cast<std::size_t>(span * span), 0);
                            }
                            (*ground_replace)[idx] = rep;
                            read_tiles->push_back(static_cast<std::uint16_t>(rep & 0x3FFu));
                        }
                    }
                }
            }
        };
        for (const MatchedProp& mp : matched_props) {
            if (mp.prop->has_clear_wall) {
                clean_wall_box(mp.ax + mp.prop->clear_wall_x0, mp.ay + mp.prop->clear_wall_y0,
                               mp.ax + mp.prop->clear_wall_x1, mp.ay + mp.prop->clear_wall_y1,
                               mp.prop->clear_floor, false);
            }
            for (std::size_t ci = mp.clear_begin; ci < mp.clear_end; ++ci) {
                const PropClear& pc = prop_clears[ci];
                clean_wall_box(pc.x0, pc.y0, pc.x1, pc.y1, mp.prop->clear_floor, true);
            }
        }
    }
};

}  // namespace

void lay_floor_under_wall_feet(const WorldMap& world, const HeightModel& heights, const std::vector<std::uint8_t>& pixels,
                               int rx, int ry, int span, std::vector<std::uint16_t>* ground_replace, std::vector<std::uint16_t>* read_tiles) {
    constexpr int kReach = 3;        // rows a foot reaches down the floor
    constexpr int kRoomWall = 6;     // tiles a room's wall is high at least
    constexpr int kWallPixels = 6, kFloorPixels = 4, kOtherPixels = 4;
    if (!heights.indoors() || !world.has_walk() || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return;
    const int ground = world.ground_layer();
    const auto tile = [&](int wx, int wy) -> std::uint16_t {
        const WorldCell* c = heights.inside(wx, wy) ? world.cell(wx, wy) : nullptr;
        return c ? c->entry[ground] : std::uint16_t{0};
    };
    const auto wall = [&](int wx, int wy) {
        if (!heights.inside(wx, wy)) return false;
        const ArtCell& a = heights.at(wx, wy);
        return a.kind == ArtCell::Face && a.stood && a.lift - a.base >= kRoomWall;
    };
    const auto for_colours = [&](std::uint16_t e, const auto& take) {
        const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 256;
        for (int p = 0; p < 64; ++p) take(px[p * 4] | px[p * 4 + 1] << 8 | px[p * 4 + 2] << 16);
    };
    std::vector<int> walked(kBgTiles, 0);
    std::unordered_set<int> floor_colours, wall_colours;
    int x0 = rx + span, y0 = ry + span, x1 = rx, y1 = ry;
    const auto bare = [&](int wx, int wy) -> std::uint16_t {
        const std::uint16_t e = tile(wx, wy);
        if (!e || world.walk(wx, wy) != Walk::Open) return 0;
        const ArtCell& a = heights.at(wx, wy);
        return a.kind == ArtCell::Ground && !a.outside && a.prop < 0 ? e : std::uint16_t{0};
    };
    for (int wy = ry; wy < ry + span; ++wy) {
        for (int wx = rx; wx < rx + span; ++wx) {
            if (const std::uint16_t e = bare(wx, wy)) {
                ++walked[e & 0x3FFu];
                x0 = std::min(x0, wx), y0 = std::min(y0, wy), x1 = std::max(x1, wx), y1 = std::max(y1, wy);
            } else if (wall(wx, wy) && tile(wx, wy)) {
                for_colours(tile(wx, wy), [&](int c) { wall_colours.insert(c); });
            }
        }
    }
    // The floor is what most of his way is laid with, not a mark on it nor a carpet.
    const int common = std::max(4, *std::max_element(walked.begin(), walked.end()) / 4);
    std::unordered_set<int> plain_colours;
    const auto of_wall = [&](std::uint16_t e) {
        int count = 0;
        for_colours(e, [&](int c) { count += wall_colours.contains(c) && !floor_colours.contains(c); });
        return count;
    };
    const auto add_floor = [&](const auto& is_floor) {
        for (int t = 0; t < kBgTiles; ++t) {
            const auto e = static_cast<std::uint16_t>(t);
            if (is_floor(walked[static_cast<std::size_t>(t)], e)) for_colours(e, [&](int c) { floor_colours.insert(c); });
        }
    };
    add_floor([&](int times, std::uint16_t) { return times >= common; });
    if (floor_colours.empty() || wall_colours.empty()) return;
    plain_colours = floor_colours;
    add_floor([&](int times, std::uint16_t e) { return times > 0 && of_wall(e) == 0; });  // its shaded tiles
    const auto floor_at = [&](int wx, int wy) -> std::uint16_t {
        const std::uint16_t e = heights.inside(wx, wy) ? bare(wx, wy) : std::uint16_t{0};
        return e && walked[e & 0x3FFu] >= common ? e : std::uint16_t{0};
    };
    const auto foot = [&](int wx, int wy) {
        const std::uint16_t e = tile(wx, wy);
        if (!e || walked[e & 0x3FFu] >= common) return false;
        const ArtCell& a = heights.at(wx, wy);
        if (a.outside || a.kind == ArtCell::Face) return false;
        int other = 0, plain = 0;
        for_colours(e, [&](int c) {
            other += !floor_colours.contains(c) && !wall_colours.contains(c);
            plain += plain_colours.contains(c);
        });
        return of_wall(e) >= kWallPixels && other <= kOtherPixels && plain >= kFloorPixels;
    };
    // A straight wall's foot is a skirting board or a ledge before it.
    const auto curves = [&](int wx, int wy) {
        constexpr int kBeside = 3;
        for (int dx = -kBeside; dx <= kBeside; ++dx) {
            const bool before = wall(wx + dx, wy + 1), behind = !wall(wx + dx, wy) && wall(wx + dx, wy - 1);
            if (before || behind) return true;
        }
        return false;
    };
    FloorTiling tiling;
    bool measured = false;
    for (int wy = y0; wy <= y1; ++wy) {
        for (int wx = x0 - 1; wx <= x1 + 1; ++wx) {
            if (!heights.inside(wx, wy) || !foot(wx, wy)) continue;
            int up = 1;
            while (up < kReach && !wall(wx, wy - up) && heights.inside(wx, wy - up) && foot(wx, wy - up)) ++up;
            if (!wall(wx, wy - up) || !curves(wx, wy - up) || heights.at(wx, wy - up).base != heights.at(wx, wy).lift) continue;
            if (!measured) tiling = measure_floor_tiling(x0, y0, x1, y1, floor_at);
            measured = true;
            if (!tiling.found()) return;
            const std::uint16_t plain = same_place_in_slab(tiling, wx, wy, floor_at);
            if (!plain) continue;
            if (ground_replace->empty()) ground_replace->assign(static_cast<std::size_t>(span * span), 0);
            (*ground_replace)[static_cast<std::size_t>((wy - ry) * span + wx - rx)] = plain;
            read_tiles->push_back(static_cast<std::uint16_t>(tile(wx, wy) & 0x3FFu));
            read_tiles->push_back(static_cast<std::uint16_t>(plain & 0x3FFu));
        }
    }
}

void apply_prop_ground_replacements(const WorldMap& world, const HeightModel& heights,
                                    const std::vector<MatchedProp>& matched_props,
                                    const std::vector<PropClear>& prop_clears,
                                    const GroundPattern* biome_pattern, int rx, int ry, int span,
                                    const std::uint32_t* tile_rgb, const std::vector<std::uint8_t>& pixels,
                                    std::vector<std::uint16_t>* ground_replace,
                                    std::vector<std::uint8_t>* hide_layers,
                                    std::vector<std::uint16_t>* read_tiles) {
    if (matched_props.empty()) return;
    PropGround patch{world, heights, matched_props, prop_clears, biome_pattern, rx, ry, span, tile_rgb, pixels, ground_replace, hide_layers, read_tiles};
    patch.lay_mesa_tops();
    patch.lay_clean_floor();
    patch.clean_walls();
}

void extend_paving(const WorldMap& world, const MatchedProp& mp, int rx, int ry, int span,
                   std::vector<std::uint16_t>& replacements, std::vector<std::uint16_t>& read_tiles) {
    const auto& box = mp.prop->paving;
    if (box.x1 < box.x0) return;
    const int sx = mp.ax + mp.prop->sample_x, sy = mp.ay + mp.prop->sample_y;
    std::array<std::uint16_t, 4> pattern{};
    for (int i = 0; i < 4; ++i) {
        const WorldCell* cell = world.cell(sx + i % 2, sy + i / 2);
        if (!cell || !cell->entry[world.ground_layer()]) return;
        pattern[i] = cell->entry[world.ground_layer()];
    }
    for (const auto tile : pattern) read_tiles.push_back(tile & 0x3FFu);
    if (replacements.empty()) replacements.resize(static_cast<std::size_t>(span * span));
    const int x1 = std::min(rx + span - 1, mp.ax + box.x1);
    const int y1 = std::min(ry + span - 1, mp.ay + box.y1);
    for (int y = std::max(ry, mp.ay + box.y0); y <= y1; ++y) {
        for (int x = std::max(rx, mp.ax + box.x0); x <= x1; ++x) {
            replacements[static_cast<std::size_t>((y - ry) * span + x - rx)] =
                pattern[2 * ((y - sy) & 1) + ((x - sx) & 1)];
        }
    }
}

void mean_colour(const std::vector<std::uint8_t>& pixels, std::uint16_t tile, std::array<int, 3>* rgb) {
    const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(tile & 0x3FFu) * 256;
    int n = 0;
    *rgb = {};
    for (int i = 0; i < 64; ++i, px += 4) {
        if (px[3] == 0) continue;
        ++n;
        for (std::size_t c = 0; c < 3; ++c) (*rgb)[c] += px[c];
    }
    for (int& c : *rgb) c /= std::max(n, 1);
}

bool same_hue(const std::array<int, 3>& x, const std::array<int, 3>& y) {
    float both = 0.0f, a = 0.0f, b = 0.0f;
    for (std::size_t c = 0; c < 3; ++c) {
        both += static_cast<float>(x[c] * y[c]);
        a += static_cast<float>(x[c] * x[c]);
        b += static_cast<float>(y[c] * y[c]);
    }
    return a * b <= 0.0f || both * both >= 0.97f * a * b;
}

void leave_out_shaded(const std::vector<std::uint8_t>& pixels, GroundPattern* pattern) {
    struct Tone {
        int tiles = 0;
        float luma = 0.0f;
    };
    const auto colours = [&](std::uint16_t tile) {
        std::set<std::uint32_t> of;
        const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(tile & 0x3FFu) * 256;
        for (int i = 0; i < 64; ++i, px += 4) {
            if (px[3] != 0) of.insert(static_cast<std::uint32_t>(px[0]) << 16 | static_cast<std::uint32_t>(px[1]) << 8 | px[2]);
        }
        return of;
    };
    std::map<std::uint32_t, Tone> tones;
    const int slots = pattern->period_x() * pattern->period_y();
    for (int s = 0; s < slots; ++s) {
        for (const std::uint32_t rgb : colours(pattern->tile_at(s % pattern->period_x(), s / pattern->period_x()))) ++tones[rgb].tiles;
    }
    float mean = 0.0f;
    int all = 0;
    for (auto& [rgb, tone] : tones) {
        tone.luma = 0.299f * static_cast<float>(rgb >> 16) + 0.587f * static_cast<float>((rgb >> 8) & 0xFFu) + 0.114f * static_cast<float>(rgb & 0xFFu);
        mean += tone.luma * static_cast<float>(tone.tiles);
        all += tone.tiles;
    }
    if (all == 0) return;
    mean /= static_cast<float>(all);
    pattern->leave_out([&](std::uint16_t tile) {
        const std::set<std::uint32_t> of = colours(tile);
        return std::any_of(of.begin(), of.end(), [&](std::uint32_t rgb) {
            const Tone& tone = tones[rgb];
            return 2 * tone.tiles < slots && tone.luma < mean - 10.0f;
        });
    }, 2);
}

}  // namespace log2v
