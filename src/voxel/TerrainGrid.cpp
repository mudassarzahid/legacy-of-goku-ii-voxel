// Terrain grid preparation for build_terrain(): art splatting, cliff face map,
// hidden oblique strip fill, bridge span channels, pass/roof staircases, rock
// palette ranking, and 3D cliff kit field setup.
#include "voxel/TerrainInternal.h"
#include "voxel/GroundPattern.h"

#include <algorithm>
#include <bitset>
#include <climits>
#include <cmath>
#include <unordered_map>
#include <utility>
#include <vector>

namespace log2v::detail {
namespace {

// The art cell shows only an over-walker rim band (either an over-walker layer
// completely covers the tile, or every layer under it is empty / solid-black
// room void).
// The tiles of the border along a room's cut-away front and sides.
std::bitset<1024> border_tiles(const TerrainBuildCtx& ctx) {
    std::bitset<1024> found;
    if (!ctx.hm.indoors()) return found;
    for (int i = 0; i < ctx.w * ctx.h; ++i) {
        const ArtCell& a = ctx.hm.at(ctx.x0 + i % ctx.w, ctx.y0 + i / ctx.w);
        const WorldCell* c = ctx.art[static_cast<std::size_t>(i)];
        if (!c || a.stood || a.outside || a.prop >= 0) continue;
        for (const int bg : ctx.wall_layers) {
            const std::uint16_t e = c->entry[bg];
            if (e && (ctx.over_mask & (1u << bg)) != 0 && ctx.opacity(e) == 64 && !tile_all_black(ctx, e)) found.set(e & 0x3FFu);
        }
    }
    return found;
}

bool top_row_over_rim(const TerrainBuildCtx& ctx, int art_idx, const std::bitset<1024>& border) {
    const WorldCell* c = ctx.art[static_cast<std::size_t>(art_idx)];
    if (!c) return false;
    if (border.test(c->entry[ctx.ground] & 0x3FFu)) return true;  // painted on the floor's own layer
    bool over = false;
    for (const int bg : ctx.wall_layers) {
        const std::uint16_t e = c->entry[bg];
        if (!e) continue;
        if ((ctx.over_mask & (1u << bg)) != 0) {
            over = true;
            if (ctx.tile_rgba && ctx.opacity(e) == 64) return true;
        }
    }
    if (!over) return false;
    if (!tile_all_black(ctx, c->entry[ctx.ground])) return false;
    if (ctx.ground_replace && static_cast<std::size_t>(art_idx) < ctx.ground_replace->size() &&
        !tile_all_black(ctx, (*ctx.ground_replace)[static_cast<std::size_t>(art_idx)])) {
        return false;
    }
    for (const int bg : ctx.under_layers) {
        if (!tile_all_black(ctx, c->entry[bg])) return false;
    }
    for (const int bg : ctx.wall_layers) {
        if ((ctx.over_mask & (1u << bg)) == 0 && !tile_all_black(ctx, c->entry[bg])) return false;
    }
    return true;
}

int top_layer_black_pixels(const TerrainBuildCtx& ctx, int art_idx) {
    if (art_idx < 0 || !ctx.art[static_cast<std::size_t>(art_idx)] || !ctx.tile_rgba) return 0;
    const WorldCell* wc = ctx.art[static_cast<std::size_t>(art_idx)];
    std::uint16_t top_e = 0;
    for (int bg = 0; bg < 4; ++bg) {
        if (!ctx.world.world_layer(bg) || ctx.world.light_layer(bg) || !wc->entry[bg]) continue;
        top_e = wc->entry[bg];
        break;
    }
    return top_e ? black_pixels(ctx, top_e) : 0;
}

// A flat blocked perimeter rim strip (up to 6 tiles wide) bounded by outside
// void and strictly north of a standing indoor wall's foot would otherwise
// protrude into the void behind the wall's lift.
bool is_indoor_overhang_strip(const TerrainBuildCtx& ctx, int x, int y) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    const HeightModel& hm = ctx.hm;
    auto is_flat_blocked = [&](int cx, int cy) {
        if (cx < 0 || cx >= w || cy < 0 || cy >= h) return false;
        const ArtCell& c = hm.at(x0 + cx, y0 + cy);
        if (c.stood || c.outside || c.prop >= 0 || c.lift != hm.base()) return false;
        return c.kind == ArtCell::Deco ||
               (c.kind == ArtCell::Ground && ctx.world.has_walk() &&
                ctx.world.walk(x0 + cx, y0 + cy) == Walk::Blocked);
    };
    if (!is_flat_blocked(x, y)) return false;
    auto wall_behind = [&](int nx, int ny) {
        if (nx < 0 || nx >= w || ny < 0 || ny >= h) return false;
        const ArtCell& nb = hm.at(x0 + nx, y0 + ny);
        return nb.stood && nb.kind == ArtCell::Face && !nb.card &&
               nb.face_bottom > y0 + ny;
    };
    constexpr int kMaxOverhangStrip = 6;
    int xl = x;
    while (xl > 0 && x - xl < kMaxOverhangStrip && is_flat_blocked(xl - 1, y)) --xl;
    int xr = x;
    while (xr + 1 < w && xr - x < kMaxOverhangStrip && is_flat_blocked(xr + 1, y)) ++xr;
    const bool strip_out_l = xl > 0 && hm.at(x0 + xl - 1, y0 + y).outside;
    const bool strip_out_r = xr + 1 < w && hm.at(x0 + xr + 1, y0 + y).outside;
    if (xr - xl < kMaxOverhangStrip &&
        ((strip_out_l && wall_behind(xr + 1, y)) ||
         (strip_out_r && wall_behind(xl - 1, y)))) {
        return true;
    }
    if (strip_out_l && strip_out_r && xr - xl < kMaxOverhangStrip) {
        for (int dy = 1; dy <= 4 && y + dy < h; ++dy) {
            if (wall_behind(xl - 1, y + dy) || wall_behind(xr + 1, y + dy)) return true;
        }
    }
    return false;
}

int find_side_flank_source(const TerrainBuildCtx& ctx, int x, int y, int lift) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    const HeightModel& hm = ctx.hm;
    auto is_solid_src = [&](int sx, int sy) -> bool {
        const ArtCell& sa = hm.at(x0 + sx, y0 + sy);
        if (sa.kind != ArtCell::Ground || sa.lift != lift || sa.outside ||
            sa.side_flank || sa.overhang >= 0) {
            return false;
        }
        if (sa.over_mesa) {
            const WorldCell* sc = ctx.art[static_cast<std::size_t>(sy * w + sx)];
            if (!sc) return false;
            for (const int bg : ctx.wall_layers) {
                if ((ctx.over_mask & (1u << bg)) != 0 && sc->entry[bg] &&
                    ctx.opacity(sc->entry[bg]) >= 64) {
                    return true;
                }
            }
            return false;
        }
        return true;
    };
    int src = -1;
    int src_fallback = -1;
    for (int d = 1; d <= 10 && src < 0; ++d) {
        for (const int dir : {-1, 1}) {
            const int sx = x + dir * d;
            if (sx < 0 || sx >= w) continue;
            if (is_solid_src(sx, y)) {
                if (src_fallback < 0) src_fallback = y * w + sx;
                if ((sx - x) % 3 == 0) {
                    src = y * w + sx;
                    break;
                }
            }
        }
    }
    if (src < 0) src = src_fallback;
    if (src < 0) {
        for (int d = 1; d <= 10 && src < 0; ++d) {
            for (const int dy : {-d, d}) {
                const int sy = y + dy;
                if (sy < 0 || sy >= h) continue;
                if (is_solid_src(x, sy)) {
                    src = sy * w + x;
                    break;
                }
            }
        }
    }
    return src;
}

void splat_ground_and_deco(TerrainBuildCtx& ctx) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const ArtCell& a = hm.at(x0 + x, y0 + y);
            // Mostly-black (>= 75%) void-margin tiles on a curved indoor rim stay
            // out of the lifted top so they do not sprout black triangles.
            if (hm.indoors() && a.stood && a.kind == ArtCell::Deco && a.lift >= 4 &&
                top_layer_black_pixels(ctx, y * w + x) >= 48) {
                continue;
            }
            if (hm.indoors() && is_indoor_overhang_strip(ctx, x, y)) continue;
            if (a.kind != ArtCell::Ground && (a.kind != ArtCell::Deco || a.stood)) {
                // Enterable cells under a stood building's roof or facade still
                // carry real ground on the ground layer: splat at `a.base` with
                // over layers hidden instead of leaving a strip to smear.
                if (a.stood && !a.outside && !a.card && !a.given &&
                    (a.kind == ArtCell::Face || a.kind == ArtCell::Ramp ||
                     (a.kind == ArtCell::Deco && hm.indoors())) &&
                    ctx.world.has_walk() && ctx.world.walk(x0 + x, y0 + y) == Walk::Open &&
                    ctx.art[static_cast<std::size_t>(y * w + x)] &&
                    ctx.art[static_cast<std::size_t>(y * w + x)]->entry[ctx.ground] != 0) {
                    const int floor = a.kind == ArtCell::Deco ? a.base : a.stand;
                    const int z_floor = y + floor;
                    if (z_floor >= 0 && z_floor < gh) {
                        GridCell& g = ctx.at(x, z_floor);
                        if (floor > g.top) {
                            g.top = static_cast<std::int16_t>(floor);
                            g.art = y * w + x;
                            g.hide_over = true;
                            g.only_over = false;
                        }
                    }
                }
                if (a.kind != ArtCell::Deco) continue;
            }
            if (a.void_side) continue;
            const int z = y + a.lift;
            if (a.side_flank) {
                // A lone strip between two faces descending from the same rim
                // belongs to the drop, not a blade of ground.
                const auto falling = [&](int cx) {
                    const auto& c = hm.at(x0 + cx, y0 + y);
                    return c.kind == ArtCell::Face && !c.stood && c.lift == a.lift &&
                           c.lift - c.base >= HeightModel::kMinFaceTiles;
                };
                if (x > 0 && x + 1 < w && !a.ridge_rise && falling(x - 1) && falling(x + 1)) continue;
                const int src = find_side_flank_source(ctx, x, y, a.lift);
                if (z >= 0 && z < gh && src >= 0) {
                    const ArtCell& sa = hm.at(x0 + src % w, y0 + src / w);
                    GridCell& g = ctx.at(x, z);
                    if (a.lift > g.top) {
                        g.top = a.lift;
                        g.art = src;
                        g.fill = true;
                        g.hide_over = !sa.over_mesa;
                        g.only_over = sa.over_mesa;
                    }
                }
                continue;
            }
            if (z >= 0 && z < gh) {
                GridCell& g = ctx.at(x, z);
                if (a.lift > g.top) {
                    g.top = a.lift;
                    g.art = y * w + x;
                    g.hide_over = a.overhang > a.lift;
                    g.only_over = false;
                }
            }
            if (a.overhang > a.lift) {
                const int z_hi = y + a.overhang;
                if (z_hi >= 0 && z_hi < gh) {
                    int max_op = 0;
                    if (const WorldCell* c = ctx.art[static_cast<std::size_t>(y * w + x)]) {
                        for (const int bg : ctx.wall_layers) {
                            if ((ctx.over_mask & (1u << bg)) != 0 && c->entry[bg]) {
                                max_op = std::max(max_op, ctx.opacity(c->entry[bg]));
                            }
                        }
                    }
                    const bool south_face =
                        y + 1 < h && hm.at(x0 + x, y0 + y + 1).kind == ArtCell::Face &&
                        hm.at(x0 + x, y0 + y + 1).lift >= a.overhang;
                    if (max_op >= 52 || south_face) {
                        GridCell& g_hi = ctx.at(x, z_hi);
                        if (a.overhang > g_hi.top) {
                            g_hi.top = a.overhang;
                            g_hi.art = y * w + x;
                            g_hi.hide_over = false;
                            g_hi.only_over = true;
                        }
                    }
                }
            }
        }
    }
}

bool is_north_map_edge(const TerrainBuildCtx& ctx, int* min_known_y_out) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    const HeightModel& hm = ctx.hm;
    int min_known_y = h;
    for (int cy = 0; cy < h && min_known_y == h; ++cy) {
        for (int cx = 0; cx < w; ++cx) {
            if (hm.at(x0 + cx, y0 + cy).kind != ArtCell::Unknown) {
                min_known_y = cy;
                break;
            }
        }
    }
    *min_known_y_out = min_known_y;
    auto world_row_blank = [&](int wy) {
        for (int cx = 0; cx < w; ++cx) {
            const WorldCell* wc = ctx.world.cell(x0 + cx, wy);
            if (wc && (wc->entry[0] || wc->entry[1] || wc->entry[2] || wc->entry[3])) return false;
        }
        return true;
    };
    return min_known_y < h && world_row_blank(y0 + min_known_y - 1) &&
           world_row_blank(y0 + min_known_y - 2);
}

struct StoodWall {
    int gz = 0, top = 0, base = 0, art = -1;
    bool only_over = false;
};

void cap_back_stairs_face(TerrainBuildCtx& ctx, int x, int y, int gz, const ArtCell& a,
                          bool north_map_edge, int min_known_y) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    const int height = a.lift - a.base;
    // A ridge cut off by the north edge has no ground behind it to ramp down to;
    // cap its depth with rock instead of stretching road art up the back.
    int cap_art = -1;
    if (north_map_edge && y - height + 1 == min_known_y) {
        for (int row = y; row >= min_known_y; --row) {
            if (ctx.kit_has_sand_cap(ctx.cell_cliff_kit(ctx.art[static_cast<std::size_t>(row * w + x)]))) {
                cap_art = row * w + x;
                break;
            }
        }
    }
    const bool rock_top = cap_art >= 0;
    auto try_ground = [&](int sx, int sy) {
        if (cap_art >= 0 || sx < 0 || sx >= w || sy < 0 || sy >= h) return;
        const ArtCell& sa = hm.at(x0 + sx, y0 + sy);
        if (sa.kind == ArtCell::Ground && sa.lift == a.base && !sa.outside &&
            sa.overhang < 0 && ctx.art[static_cast<std::size_t>(sy * w + sx)] &&
            ctx.art[static_cast<std::size_t>(sy * w + sx)]->entry[ctx.ground]) {
            cap_art = sy * w + sx;
        }
    };
    try_ground(x, y - height);
    try_ground(x, y + 1);
    for (int d = 1; d <= 6 && cap_art < 0; ++d) {
        try_ground(x, y - height - d);
        try_ground(x, y + 1 + d);
        try_ground(x - d, y - height);
        try_ground(x + d, y - height);
    }
    if (cap_art < 0) return;

    int empty_back = 0;
    while (empty_back < height && gz - 1 - empty_back >= 0 &&
           ctx.at(x, gz - 1 - empty_back).top < 0) {
        ++empty_back;
    }
    if (gz >= 0 && gz < gh) {
        GridCell& cap = ctx.at(x, gz);
        if (a.lift > cap.top) {
            cap.top = static_cast<std::int16_t>(a.lift);
            cap.art = cap_art;
            cap.fill = true;
            cap.hide_over = true;
            cap.only_over = false;
            cap.stair = false;
        }
    }
    const bool brow_seal = empty_back >= height;
    for (int k = 1; k <= empty_back; ++k) {
        const int sgz = gz - k;
        if (sgz < 0 || sgz >= gh) break;
        if (rock_top && k >= height) break;
        const int lvl = rock_top ? a.lift : a.lift - (brow_seal ? (k - 1) : k);
        if (lvl <= a.base) break;
        GridCell& step = ctx.at(x, sgz);
        if (lvl > step.top) {
            step.top = static_cast<std::int16_t>(lvl);
            step.art = cap_art;
            step.fill = true;
            step.hide_over = true;
            step.only_over = false;
            step.stair = false;
            step.slope_ramp = !rock_top;
        }
    }
}

void record_face_tile_counts(TerrainBuildCtx& ctx, int x, int y, int level, const ArtCell& a) {
    const std::size_t aidx = static_cast<std::size_t>(y * ctx.w + x);
    const WorldCell* c = ctx.art[aidx];
    if (!c) return;
    const std::uint8_t hide =
        (ctx.hide_layers && aidx < ctx.hide_layers->size()) ? (*ctx.hide_layers)[aidx] : 0;
    std::uint16_t front = 0;
    for (const int bg : ctx.wall_layers) {
        if (c->entry[bg] && (hide & (1u << bg)) == 0) {
            if (!a.stood && (ctx.over_mask & (1u << bg)) == 0) ++ctx.rock_counts[c->entry[bg]];
            front = c->entry[bg];
        }
    }
    bool any_under_wall = false;
    for (const int bg : ctx.wall_layers) {
        if ((ctx.over_mask & (1u << bg)) == 0 && c->entry[bg] && (hide & (1u << bg)) == 0) {
            any_under_wall = true;
            break;
        }
    }
    std::uint16_t ge = c->entry[ctx.ground];
    if (ctx.ground_replace && aidx < ctx.ground_replace->size() &&
        (*ctx.ground_replace)[aidx] != 0) {
        ge = (*ctx.ground_replace)[aidx];
    }
    if (!a.stood && !any_under_wall && ge) {
        ++ctx.rock_counts[ge];
        if (!front) front = ge;
    }
    if (a.stood && !front) front = ge;
    if (a.stood && front && !a.pattern_covered) {
        ++ctx.level_counts[(static_cast<std::uint32_t>(level & 0xFF) << 16) | front];
    }
    // Keep top border trim from `front`, and on body levels prefer untouched
    // ground-layer wall art (skipping clear_wall copies and decorative overlays).
    const bool was_replaced =
        ctx.ground_replace && aidx < ctx.ground_replace->size() &&
        (*ctx.ground_replace)[aidx] != 0;
    const int wall_h = a.lift - a.base;
    const bool is_top_row = wall_h > 0 && level == a.lift - 1;
    const std::uint16_t plain_src =
        is_top_row || a.own_pattern ? (front ? front : ge)
                                    : ((!was_replaced && c->entry[ctx.ground]) ? c->entry[ctx.ground] : 0);
    if (a.stood && plain_src && wall_h > 0 && !a.pattern_covered) {
        const std::uint64_t hk =
            (static_cast<std::uint64_t>(wall_h & 0xFFFF) << 32) |
            (static_cast<std::uint64_t>(level & 0xFFFF) << 16) | plain_src;
        ++ctx.height_level_counts[hk];
    }
}

void splat_faces_and_collect_walls(TerrainBuildCtx& ctx, bool north_map_edge, int min_known_y,
                                   std::vector<std::vector<StoodWall>>* stood_walls) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    const std::bitset<1024> border = border_tiles(ctx);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const ArtCell& a = hm.at(x0 + x, y0 + y);
            if (a.kind != ArtCell::Face) continue;
            const int level = a.art_base + (a.face_bottom - (y0 + y));
            const int gz = (a.face_bottom - y0) + a.art_base;
            if (a.card) {
                const bool is_lintel = a.stood && a.art_base < a.base;
                const bool rim_cap = is_lintel && hm.indoors() && level == a.lift - 1 &&
                                     a.lift - a.art_base >= 5 && top_row_over_rim(ctx, y * w + x, border);
                ctx.cards.push_back({x, y, gz, level, is_lintel,
                                     is_lintel && level + 1 == a.lift,
                                     is_lintel && level == a.base, rim_cap});
                if (is_lintel && level == a.lift - 1 && gz >= 0 && gz < gh &&
                    a.lift - a.art_base >= 4) {
                    const int lintel_top = rim_cap ? level : a.lift;
                    (*stood_walls)[static_cast<std::size_t>(x)].push_back(
                        {gz, lintel_top, a.art_base, y * w + x, rim_cap});
                }
                continue;
            }
            // A room wall's top over-walker rim band is the roof seen from above,
            // not one more face row; take it at the level it projects from.
            if (a.stood && hm.indoors() && level == a.lift - 1 && a.lift - a.base >= 5 &&
                gz >= 0 && gz < gh && ctx.at(x, gz).top < level &&
                top_row_over_rim(ctx, y * w + x, border)) {
                GridCell& block = ctx.at(x, gz);
                block.top = static_cast<std::int16_t>(level);
                block.art = y * w + x;
                block.fill = false;
                block.hide_over = false;
                block.only_over = true;
                continue;
            }
            ctx.faces[face_key(x, gz, level)] = y * w + x;
            // Levelled summit runs (level_summit_runs) repeat their top row above drawn rows.
            if (a.summit && level + 1 < a.lift &&
                (y == 0 || hm.at(x0 + x, y0 + y - 1).kind != ArtCell::Face ||
                 hm.at(x0 + x, y0 + y - 1).face_bottom != a.face_bottom)) {
                for (int lv = level + 1; lv < a.lift; ++lv) ctx.faces.emplace(face_key(x, gz, lv), y * w + x);
            }
            if (a.overhang >= 0) {
                const int z_hi = y + a.overhang;
                if (z_hi >= 0 && z_hi < gh) {
                    GridCell& g_hi = ctx.at(x, z_hi);
                    if (a.overhang > g_hi.top) {
                        g_hi.top = a.overhang;
                        g_hi.art = y * w + x;
                        g_hi.fill = false;
                        g_hi.hide_over = false;
                        g_hi.only_over = true;
                    }
                }
            }
            if (a.stood && gz >= 0 && gz < gh && ctx.at(x, gz).top < level + 1) {
                GridCell& block = ctx.at(x, gz);
                block.top = static_cast<std::int16_t>(level + 1);
                block.art = y * w + x;
                block.fill = false;
                block.hide_over = false;
                block.only_over = false;
            }
            if (a.stood && gz >= 0 && gz < gh && level == a.base && a.lift - a.art_base >= 4) {
                const GridCell& wall_cell = ctx.at(x, gz);
                const int wall_top = wall_cell.top > a.art_base ? wall_cell.top : a.lift;
                int wall_art = wall_cell.art;
                const int top_y = (a.face_bottom - y0) - (a.lift - a.art_base) + 1;
                if (top_y >= 0 && top_y < h && ctx.art[static_cast<std::size_t>(top_y * w + x)] &&
                    (wall_art < 0 || !ctx.art[static_cast<std::size_t>(wall_art)] ||
                     !ctx.art[static_cast<std::size_t>(wall_art)]->entry[ctx.ground])) {
                    wall_art = top_y * w + x;
                }
                (*stood_walls)[static_cast<std::size_t>(x)].push_back(
                    {gz, wall_top, a.art_base, wall_art, wall_cell.only_over});
            }
            if (a.back_stairs && y0 + y == a.face_bottom) {
                cap_back_stairs_face(ctx, x, y, gz, a, north_map_edge, min_known_y);
            }
            if (y0 + y == a.face_bottom) ctx.hanging[cell_key(x, gz)] = {a.base, y * w + x};
            record_face_tile_counts(ctx, x, y, level, a);
        }
    }
}

// Seal diagonal steps along curving stood walls so 1-tile-thick faces meeting
// only at a corner do not leak void through vertical slits.
void seal_diagonal_stood_wall_steps(TerrainBuildCtx& ctx,
                                    const std::vector<std::vector<StoodWall>>& stood_walls) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    // Outdoors two thin walls may face each other across walkable floor.
    const auto across_floor = [&](int x, const StoodWall& a, const StoodWall& b) {
        const auto stands = [&](int cx, int gz) {
            const std::vector<StoodWall>& walls = stood_walls[static_cast<std::size_t>(cx)];
            return std::any_of(walls.begin(), walls.end(), [&](const StoodWall& s) { return s.gz == gz; });
        };
        if (!ctx.level_objects || !stands(x + 1, a.gz) || !stands(x, b.gz)) return false;
        constexpr int kThin = 2;
        const int front = std::max(a.gz, b.gz);
        for (int z = front - 1; z > std::min(a.gz, b.gz) && z >= front - kThin; --z) {
            if (ctx.world.walk(x0 + x, y0 + z) == Walk::Open) return true;
        }
        return false;
    };

    for (int x = 0; x + 1 < w; ++x) {
        for (const StoodWall& wa : stood_walls[static_cast<std::size_t>(x)]) {
            for (const StoodWall& wb : stood_walls[static_cast<std::size_t>(x + 1)]) {
                if (std::abs(wa.base - wb.base) > 2 || wa.gz == wb.gz ||
                    std::abs(wa.gz - wb.gz) > 12) {
                    continue;
                }
                if (across_floor(x, wa, wb)) continue;
                const bool a_front = wa.gz > wb.gz;
                const int seal_x = a_front ? x : (x + 1);
                const StoodWall& wf = a_front ? wa : wb;
                const StoodWall& wb_other = a_front ? wb : wa;
                const int z_lo = std::min(wa.gz, wb.gz);
                const int z_hi = std::max(wa.gz, wb.gz);
                const int seal_h = std::min(wa.top, wb.top);
                int seal_art = wf.art;
                bool seal_only_over = wf.only_over;
                if (hm.indoors() && wb_other.art >= 0 &&
                    (seal_art < 0 ||
                     top_layer_black_pixels(ctx, wb_other.art) < top_layer_black_pixels(ctx, seal_art))) {
                    seal_art = wb_other.art;
                    seal_only_over = wb_other.only_over;
                }
                if (seal_art < 0 || seal_h <= wf.base) continue;
                for (int z = z_lo; z < z_hi; ++z) {
                    if (z < 0 || z >= gh) continue;
                    const int ay = z - wf.base;
                    if (ctx.world.has_walk() && ctx.world.walk(x0 + seal_x, y0 + ay) == Walk::Open) {
                        continue;
                    }
                    GridCell& g = ctx.at(seal_x, z);
                    if (g.top < seal_h) {
                        g.top = static_cast<std::int16_t>(seal_h);
                        g.art = seal_art;
                        g.fill = true;
                        g.only_over = seal_only_over;
                        // Preserve longitudinal over-walker rims along recessed hall sides.
                        const int ty = z - seal_h;
                        if (hm.indoors() && std::abs(wa.gz - wb.gz) >= 4 &&
                            ty >= 0 && ty < h && ctx.tile_rgba) {
                            for (const int sx : {seal_x, seal_art % w}) {
                                const WorldCell* c = ctx.art[static_cast<std::size_t>(ty * w + sx)];
                                if (!c) continue;
                                for (const int bg : ctx.wall_layers) {
                                    const auto e = c->entry[bg];
                                    if ((ctx.over_mask & (1u << bg)) && e &&
                                        ctx.opacity(e) == 64 && !tile_all_black(ctx, e)) {
                                        g.over_art = ty * w + sx;
                                        g.only_over = true;
                                    }
                                }
                                if (g.over_art >= 0) break;
                            }
                        }
                    }
                }
            }
        }
    }
}

// Extend lifted indoor hall side walls north across void-bordering rows shifted
// south by `+lift`, closing the north-end gap to an upper alcove.
void extend_indoor_side_walls_north(TerrainBuildCtx& ctx) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    auto borders_outside = [&](int cx, int cy) {
        for (const int dx : {-1, 1}) {
            const int nx = cx + dx;
            if (nx >= 0 && nx < w && hm.at(x0 + nx, y0 + cy).outside) return true;
        }
        return false;
    };
    for (int x = 0; x < w; ++x) {
        for (int gz = 1; gz < gh; ++gz) {
            const GridCell& g = ctx.at(x, gz);
            if (g.top < 4 || g.art < 0) continue;
            const ArtCell& ga = hm.at(x0 + g.art % w, y0 + g.art / w);
            if (!ga.stood || ga.kind != ArtCell::Deco || ga.lift != g.top) continue;
            if (ctx.at(x, gz - 1).top >= g.top) continue;
            const int H = g.top;
            for (int z = gz - 1; z >= 0 && z < h; --z) {
                const ArtCell& za = hm.at(x0 + x, y0 + z);
                if (!za.stood || za.kind != ArtCell::Deco || za.lift != H) break;
                if (!borders_outside(x, z)) break;
                GridCell& dst = ctx.at(x, z);
                if (dst.top < H) {
                    dst.top = static_cast<std::int16_t>(H);
                    dst.art = z * w + x;
                    dst.fill = false;
                }
            }
        }
    }
}

// Cap contiguous north map-edge cliff runs whose plateau lies past the first
// known row, when the run directly abuts an in-map upper plateau at that lift.
void cap_north_edge_cliff_runs(TerrainBuildCtx& ctx, int min_known_y) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    auto edge_face = [&](int cx) -> const ArtCell* {
        const ArtCell& a = hm.at(x0 + cx, y0 + min_known_y);
        if (a.kind != ArtCell::Face || a.stood || a.art_base != a.base) return nullptr;
        if (a.face_bottom - (a.lift - a.base) >= y0 + min_known_y) return nullptr;
        return &a;
    };
    for (int x = 0; x < w;) {
        const ArtCell* first = edge_face(x);
        if (!first) {
            ++x;
            continue;
        }
        const int lift = first->lift;
        int rx1 = x;
        while (rx1 + 1 < w) {
            const ArtCell* next = edge_face(rx1 + 1);
            if (!next || next->lift != lift) break;
            ++rx1;
        }
        int cap_art = -1;
        for (const int ex : {x - 1, rx1 + 1}) {
            if (ex < 0 || ex >= w || cap_art >= 0) continue;
            for (int sy = min_known_y; sy <= std::min(h - 1, min_known_y + 2); ++sy) {
                const ArtCell& sa = hm.at(x0 + ex, y0 + sy);
                if (sa.kind == ArtCell::Ground && sa.lift == lift && !sa.outside) {
                    cap_art = sy * w + ex;
                    break;
                }
            }
        }
        if (cap_art >= 0) {
            for (int cx = x; cx <= rx1; ++cx) {
                const ArtCell* fa = edge_face(cx);
                const int gz = (fa->face_bottom - y0) + fa->art_base;
                if (gz < 0 || gz >= gh) continue;
                GridCell& block = ctx.at(cx, gz);
                if (block.top < lift) {
                    block.top = static_cast<std::int16_t>(lift);
                    block.art = cap_art;
                    block.fill = true;
                }
            }
        }
        x = rx1 + 1;
    }
}

void splat_art_and_faces(TerrainBuildCtx& ctx) {
    splat_ground_and_deco(ctx);
    int min_known_y = ctx.h;
    const bool north_map_edge = is_north_map_edge(ctx, &min_known_y);
    std::vector<std::vector<StoodWall>> stood_walls(static_cast<std::size_t>(ctx.w));
    splat_faces_and_collect_walls(ctx, north_map_edge, min_known_y, &stood_walls);
    seal_diagonal_stood_wall_steps(ctx, stood_walls);
    if (ctx.hm.indoors()) extend_indoor_side_walls_north(ctx);
    if (north_map_edge) cap_north_edge_cliff_runs(ctx, min_known_y);
}

struct LevelPatternCache {
    const TerrainBuildCtx& ctx;
    std::unordered_map<int, GroundPattern> ground_patterns;
    std::unordered_map<int, GroundPattern> water_patterns;

    explicit LevelPatternCache(const TerrainBuildCtx& c) : ctx(c) {}

    bool tile_is_one_colour(std::uint16_t entry) const {
        if (!entry || !ctx.tile_rgba || ctx.is_animated(entry)) return false;
        const std::uint8_t* px = ctx.tile_px(entry);
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] == 0 || px[p * 4] != px[0] || px[p * 4 + 1] != px[1] ||
                px[p * 4 + 2] != px[2]) {
                return false;
            }
        }
        return true;
    }

    const GroundPattern& ground(int lvl) {
        auto [it, inserted] = ground_patterns.try_emplace(lvl);
        if (!inserted) return it->second;
        if (ctx.hm.room()) return it->second;
        const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
        const HeightModel& hm = ctx.hm;
        std::vector<GroundPatternSample> raw, edge_raw;
        std::unordered_map<std::uint16_t, int> counts, edge_counts;
        int best_c = 0, edge_best_c = 0;
        std::uint16_t dom_tile = 0, edge_dom_tile = 0;
        std::int32_t dom_art = -1, edge_dom_art = -1;
        for (int ay = 0; ay < h; ++ay) {
            for (int ax = 0; ax < w; ++ax) {
                const int idx = ay * w + ax;
                const ArtCell& sa = hm.at(x0 + ax, y0 + ay);
                if (sa.kind != ArtCell::Ground || sa.lift != lvl || sa.outside || sa.overhang >= 0 ||
                    sa.prop >= 0 || sa.tree >= 0) {
                    continue;
                }
                const WorldCell* wc = ctx.art[static_cast<std::size_t>(idx)];
                if (!wc || !wc->entry[ctx.ground]) continue;
                const std::uint16_t ge = wc->entry[ctx.ground];
                if (ctx.is_animated(ge) || tile_is_one_colour(ge)) continue;
                const std::uint8_t hidden =
                    (ctx.hide_layers && static_cast<std::size_t>(idx) < ctx.hide_layers->size())
                        ? (*ctx.hide_layers)[static_cast<std::size_t>(idx)]
                        : 0;
                bool clean = true;
                for (const int bg : ctx.wall_layers) {
                    if (wc->entry[bg] && (hidden & (1u << bg)) == 0) {
                        clean = false;
                        break;
                    }
                }
                for (const int bg : ctx.light_layers) {
                    if (clean && wc->entry[bg]) clean = false;
                }
                if (!clean) continue;
                if (hm.frontier(x0 + ax, y0 + ay) >= HeightModel::kFrontierTiles) {
                    raw.push_back({x0 + ax, y0 + ay, ge, idx});
                    const int c = ++counts[ge];
                    if (c > best_c) {
                        best_c = c;
                        dom_tile = ge;
                        dom_art = idx;
                    }
                } else {
                    edge_raw.push_back({x0 + ax, y0 + ay, ge, idx});
                    const int c = ++edge_counts[ge];
                    if (c > edge_best_c) {
                        edge_best_c = c;
                        edge_dom_tile = ge;
                        edge_dom_art = idx;
                    }
                }
            }
        }
        if (raw.empty()) {
            raw = std::move(edge_raw);
            dom_tile = edge_dom_tile;
            dom_art = edge_dom_art;
        }
        std::array<int, 3> drgb{};
        const bool has_dom_rgb = dom_tile && ctx.mean_rgb(dom_tile, &drgb);
        std::vector<GroundPatternSample> filtered;
        filtered.reserve(raw.size());
        for (const GroundPatternSample& s : raw) {
            if (has_dom_rgb) {
                std::array<int, 3> rgb{};
                if (ctx.mean_rgb(s.tile, &rgb) &&
                    std::abs(rgb[0] - drgb[0]) + std::abs(rgb[1] - drgb[1]) +
                        std::abs(rgb[2] - drgb[2]) > 60) {
                    continue;
                }
            }
            filtered.push_back(s);
        }
        it->second.build(filtered.empty() ? raw : filtered, dom_tile, dom_art);
        return it->second;
    }

    // Repeating water pattern on a level, filtering out rare sparkle/foam tiles
    // so a highlight at a rim is not smeared into a streak.
    const GroundPattern& water(int lvl) {
        auto [it, inserted] = water_patterns.try_emplace(lvl);
        if (!inserted) return it->second;
        if (ctx.hm.room()) return it->second;
        int water_bg = -1;
        for (const int bg : ctx.light_layers) {
            if (ctx.world.ground_light_layer(bg)) {
                water_bg = bg;
                break;
            }
        }
        if (water_bg < 0) return it->second;
        const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
        const HeightModel& hm = ctx.hm;
        struct WaterSample {
            GroundPatternSample g;
            std::uint16_t water_tile = 0;
        };
        std::vector<WaterSample> raw;
        std::unordered_map<std::uint16_t, int> water_counts;
        int max_wc = 0;
        for (int ay = 0; ay < h; ++ay) {
            for (int ax = 0; ax < w; ++ax) {
                const int idx = ay * w + ax;
                const ArtCell& sa = hm.at(x0 + ax, y0 + ay);
                if (sa.kind != ArtCell::Ground || sa.lift != lvl || sa.outside || sa.overhang >= 0 ||
                    sa.prop >= 0 || sa.tree >= 0) {
                    continue;
                }
                const WorldCell* wc = ctx.art[static_cast<std::size_t>(idx)];
                if (!wc || !wc->entry[ctx.ground] || !wc->entry[water_bg]) continue;
                const std::uint8_t hidden =
                    (ctx.hide_layers && static_cast<std::size_t>(idx) < ctx.hide_layers->size())
                        ? (*ctx.hide_layers)[static_cast<std::size_t>(idx)]
                        : 0;
                bool clean = true;
                for (const int bg : ctx.wall_layers) {
                    if (wc->entry[bg] && (hidden & (1u << bg)) == 0) {
                        clean = false;
                        break;
                    }
                }
                if (!clean) continue;
                const std::uint16_t we = wc->entry[water_bg];
                const int c = ++water_counts[we];
                if (c > max_wc) max_wc = c;
                raw.push_back({{x0 + ax, y0 + ay, wc->entry[ctx.ground], idx}, we});
            }
        }
        std::vector<GroundPatternSample> filtered;
        std::unordered_map<std::uint16_t, int> gcounts;
        int best_g = 0;
        std::uint16_t dom_tile = 0;
        std::int32_t dom_art = -1;
        for (const WaterSample& s : raw) {
            if (water_counts[s.water_tile] * 4 < max_wc) continue;
            filtered.push_back(s.g);
            const int c = ++gcounts[s.g.tile];
            if (c > best_g) {
                best_g = c;
                dom_tile = s.g.tile;
                dom_art = s.g.art;
            }
        }
        it->second.build(filtered, dom_tile, dom_art);
        return it->second;
    }
};

// Where a path turns along a cliff, follow the walk boundary through painted
// side rock to meet the projected upper surface.
void join_overlook_sides(TerrainBuildCtx& ctx, LevelPatternCache& patterns) {
    const auto& hm = ctx.hm;
    const int w = ctx.w;
    for (int y = 0; y < ctx.h; ++y) {
        for (int x = 0; x < w; ++x) {
            const int wx = ctx.x0 + x, wy = ctx.y0 + y;
            const auto& path = hm.at(wx, wy);
            if ((path.kind != ArtCell::Ground && !path.stood) || path.outside || path.slope ||
                ctx.world.walk(wx, wy) != Walk::Open) continue;
            const int z = y + path.stand;
            if (z < 0 || z >= ctx.gh) continue;
            for (const int dir : {-1, 1}) {
                for (int d = 1; d <= 5; ++d) {
                    const int sx = x + d * dir;
                    if (sx < 0 || sx >= w) break;
                    const auto& a = hm.at(ctx.x0 + sx, wy);
                    if (a.prop >= 0 || a.tree >= 0 || a.void_side ||
                        ctx.world.walk(ctx.x0 + sx, wy) != Walk::Blocked ||
                        (!a.stood && ctx.cell_cliff_kit(ctx.art[static_cast<std::size_t>(y * w + sx)]) < 0)) break;
                    const GridCell& high = ctx.at(sx, z);
                    if (high.top < path.stand + HeightModel::kMinFaceTiles ||
                        (high.art >= 0 && hm.at(ctx.x0 + high.art % w, ctx.y0 + high.art / w).stood)) continue;
                    if (high.stair || high.slope_ramp || high.art < 0) break;
                    for (int n = 1; n < d; ++n) {
                        auto& g = ctx.at(x + n * dir, z);
                        if (g.stair || g.slope_ramp) continue;
                        // Continue the foot instead of copying a summit's full height across its low flank.
                        if (high.summit_kit >= 0) {
                            const int art = patterns.ground(path.stand).art_at(wx + n * dir, wy);
                            g = GridCell{};
                            g.top = path.stand;
                            g.art = art >= 0 ? art : y * w + x;
                            g.fill = true;
                            g.hide_over = true;
                        } else if (n == 1 || (y > 0 && ctx.world.walk(wx + n * dir, wy - 1) == Walk::Open)) {
                            if (g.top < 0) g = ctx.at(x, z);
                        } else {
                            g = high;
                        }
                    }
                    break;
                }
            }
        }
    }
    for (int x = 0; x < w; ++x) {
        int edge = ctx.h - 1;
        while (edge >= 0 && hm.at(ctx.x0 + x, ctx.y0 + edge).kind == ArtCell::Unknown) --edge;
        if (edge < 0) continue;
        const auto& a = hm.at(ctx.x0 + x, ctx.y0 + edge);
        if (!a.flat_ground || a.lift != 0 || a.stood || a.kind != ArtCell::Deco) continue;
        for (int z = edge + 1; z < ctx.gh; ++z) {
            auto& g = ctx.at(x, z);
            if (g.top < 0 || g.art < 0) break;
            const auto& src = hm.at(ctx.x0 + g.art % w, ctx.y0 + g.art / w);
            if (!g.fill && !src.flat_ground) break;
            g = GridCell{};
        }
    }
}

// A band enclosing an entrance rises directly above its blocked footprint.
void raise_entrance_ridges(TerrainBuildCtx& ctx, LevelPatternCache& patterns) {
    const auto& hm = ctx.hm;
    if (hm.indoors() || !ctx.world.has_walk()) return;
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const ArtCell& a = hm.at(x0 + x, y0 + y);
            if (a.ridge_rise <= 0) continue;
            GridCell& g = ctx.at(x, y + a.lift);
            const auto& pattern = patterns.ground(a.lift);
            if (!pattern.valid()) continue;
            const int art = pattern.art_at(x0 + x, y0 + y);
            if (art >= 0 && g.top <= a.lift) {
                g = {};
                g.top = static_cast<std::int16_t>(a.lift + a.ridge_rise);
                g.art = art;
                g.fill = true;
                g.hide_over = true;
            }
        }
    }
}

int ground_beside_on_row(const TerrainBuildCtx& ctx, int x, int ay, int lvl,
                         int reach, int sides, int px_period) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    const HeightModel& hm = ctx.hm;
    if (ay < 0 || ay >= h) return -1;
    int fallback = -1, edge_fallback = -1;
    for (int d = 0; d <= reach; ++d) {
        for (const int dir : {-1, 1}) {
            if ((sides & (dir < 0 ? 1 : 2)) == 0 || (d == 0 && dir == 1)) continue;
            const int sx = x + dir * d;
            if (sx < 0 || sx >= w) continue;
            const ArtCell& sa = hm.at(x0 + sx, y0 + ay);
            const WorldCell* swc = ctx.art[static_cast<std::size_t>(ay * w + sx)];
            if (sa.kind == ArtCell::Ground && sa.lift == lvl && !sa.outside &&
                sa.overhang < 0 && swc && swc->entry[ctx.ground]) {
                bool has_light = false;
                for (const int bg : ctx.light_layers) {
                    if (swc->entry[bg] != 0) {
                        has_light = true;
                        break;
                    }
                }
                if (has_light) continue;
                const bool full = hm.frontier(x0 + sx, y0 + ay) >= HeightModel::kFrontierTiles;
                if (!full) {
                    if (edge_fallback < 0) edge_fallback = ay * w + sx;
                    continue;
                }
                if (fallback < 0) fallback = ay * w + sx;
                if (px_period > 1 && (sx - x) % px_period == 0) return ay * w + sx;
            }
        }
    }
    return fallback >= 0 ? fallback : edge_fallback;
}

bool grid_cell_outside(const TerrainBuildCtx& ctx, const GridCell& g) {
    return g.art >= 0 && ctx.hm.at(ctx.x0 + g.art % ctx.w, ctx.y0 + g.art / ctx.w).outside;
}

int open_sides_at(const TerrainBuildCtx& ctx, int x, int gz, int lvl) {
    int sides = 0;
    for (const int dir : {-1, 1}) {
        int sx = x + dir;
        while (sx >= 0 && sx < ctx.w && (ctx.at(sx, gz).top < 0 || ctx.at(sx, gz).fill)) sx += dir;
        if (sx >= 0 && sx < ctx.w && ctx.at(sx, gz).top <= lvl &&
            !grid_cell_outside(ctx, ctx.at(sx, gz))) {
            sides |= dir < 0 ? 1 : 2;
        }
    }
    return sides;
}

bool has_void_side_between(const TerrainBuildCtx& ctx, int x, int last, int z) {
    const int lvl = ctx.at(x, last).top;
    for (int gz = last + 1; gz < z; ++gz) {
        const int ay = gz - lvl;
        if (ay < 0 || ay >= ctx.h) continue;
        const auto& a = ctx.hm.at(ctx.x0 + x, ctx.y0 + ay);
        if (a.void_side || (ctx.hm.overlook() && a.kind == ArtCell::Unknown)) return true;
    }
    return false;
}

int given_floor_beside(const TerrainBuildCtx& ctx, int x, int ay, int lvl) {
    for (int d = 1; d < ctx.w && ay >= 0 && ay < ctx.h; ++d) {
        for (const int sx : {x - d, x + d}) {
            if (sx < 0 || sx >= ctx.w) continue;
            const ArtCell& a = ctx.hm.at(ctx.x0 + sx, ctx.y0 + ay);
            if (a.given && a.kind == ArtCell::Ground && a.lift == lvl &&
                ctx.world.walk(ctx.x0 + sx, ctx.y0 + ay) == Walk::Open) {
                return ay * ctx.w + sx;
            }
        }
    }
    return -1;
}

void fill_column_hidden_gaps(TerrainBuildCtx& ctx, LevelPatternCache& patterns) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    std::vector<int> side_art;
    for (int x = 0; x < w; ++x) {
        int last = -1;
        for (int z = 0; z < gh; ++z) {
            if (ctx.at(x, z).top < 0) continue;
            if (last >= 0 && z - last > 1 && z - last <= HeightModel::kMaxRoofLift + 1) {
                const auto hang = ctx.hanging.find(cell_key(x, last));
                const bool brow = hang != ctx.hanging.end() && hang->second.first < ctx.at(x, last).top;
                // A 1-level north-south trough (H -> H-1 -> H) on a smooth slope skips one gz row.
                const bool slope_trough =
                    !brow && z - last == 2 && ctx.at(x, last).top == ctx.at(x, z).top &&
                    ctx.at(x, last).art >= 0 &&
                    hm.at(x0 + ctx.at(x, last).art % w, y0 + ctx.at(x, last).art / w).slope;
                const bool level_gap = !brow && !slope_trough && !hm.indoors() &&
                                       ctx.at(x, last).top == ctx.at(x, z).top &&
                                       !has_void_side_between(ctx, x, last, z) &&
                                       !ctx.bridge_air(ctx.at(x, last).art) && !ctx.bridge_air(ctx.at(x, z).art) &&
                                       !grid_cell_outside(ctx, ctx.at(x, last)) &&
                                       !grid_cell_outside(ctx, ctx.at(x, z));
                if (!brow && (ctx.at(x, last).top < ctx.at(x, z).top || slope_trough || level_gap)) {
                    int period = 1;
                    if (!hm.indoors() && ctx.at(x, last).hide_over) {
                        while (period < 3 && last - period >= 0 &&
                               ctx.at(x, last - period).top == ctx.at(x, last).top &&
                               !ctx.at(x, last - period).fill && ctx.at(x, last - period).art >= 0 &&
                               !hm.at(x0 + ctx.at(x, last - period).art % w,
                                      y0 + ctx.at(x, last - period).art / w)
                                    .outside) {
                            ++period;
                        }
                    }
                    const int lvl = ctx.at(x, last).top;
                    bool water_floor = false;
                    const int floor_art = ctx.at(x, last).art;
                    if (const WorldCell* fc = floor_art >= 0 ? ctx.art[static_cast<std::size_t>(floor_art)] : nullptr) {
                        for (const int bg : ctx.light_layers) {
                            water_floor = water_floor || (ctx.world.ground_light_layer(bg) && fc->entry[bg] != 0);
                        }
                    }
                    const bool outdoor_fill = !hm.indoors() && !grid_cell_outside(ctx, ctx.at(x, last)) && !water_floor;
                    const GroundPattern* pat = outdoor_fill
                        ? &patterns.ground(lvl)
                        : ((!hm.indoors() && !grid_cell_outside(ctx, ctx.at(x, last)) && water_floor)
                               ? &patterns.water(lvl)
                               : nullptr);
                    if (pat && !pat->valid()) pat = nullptr;
                    const int px_phase = (pat && pat->period_x() > 1) ? pat->period_x() : 3;
                    const int hidden_from =
                        level_gap ? last + 1 : std::max(last + 1, z - (ctx.at(x, z).top - lvl));
                    std::array<int, 3> frgb{};
                    const WorldCell* floor_wc =
                        floor_art >= 0 ? ctx.art[static_cast<std::size_t>(floor_art)] : nullptr;
                    const bool has_floor_rgb = floor_wc && ctx.mean_rgb(floor_wc->entry[ctx.ground], &frgb);
                    auto floor_like = [&](int side) {
                        std::array<int, 3> rgb{};
                        const WorldCell* swc = ctx.art[static_cast<std::size_t>(side)];
                        return !has_floor_rgb || !swc || !ctx.mean_rgb(swc->entry[ctx.ground], &rgb) ||
                               std::abs(rgb[0] - frgb[0]) + std::abs(rgb[1] - frgb[1]) +
                                   std::abs(rgb[2] - frgb[2]) <= 60;
                    };
                    side_art.clear();
                    for (int k = hidden_from; k < z && outdoor_fill; ++k) {
                        const int sides = open_sides_at(ctx, x, k, lvl);
                        const int side = sides ? ground_beside_on_row(ctx, x, k - lvl, lvl, 24, sides, px_phase) : -1;
                        if (side < 0) break;
                        side_art.push_back(floor_like(side) ? side : -1);
                    }
                    const bool from_side = static_cast<int>(side_art.size()) == z - hidden_from;
                    for (int k = last + 1; k < z; ++k) {
                        const int src = last - period + 1 + ((k - last - 1) % period);
                        ctx.at(x, k) = ctx.at(x, src);
                        ctx.at(x, k).fill = true;
                        if (from_side && k >= hidden_from && side_art[static_cast<std::size_t>(k - hidden_from)] >= 0) {
                            ctx.at(x, k).art = side_art[static_cast<std::size_t>(k - hidden_from)];
                            ctx.at(x, k).hide_over = false;
                            ctx.at(x, k).only_over = false;
                        } else if (pat && k >= hidden_from) {
                            const std::int32_t pa = pat->art_at(x0 + x, y0 + k - lvl);
                            if (pa >= 0) {
                                ctx.at(x, k).art = pa;
                                ctx.at(x, k).hide_over = false;
                                ctx.at(x, k).only_over = false;
                            }
                        }
                    }
                } else if (hang != ctx.hanging.end()) {
                    const int foot_lvl = hang->second.first;
                    const GroundPattern* pat = !hm.room() ? &patterns.ground(foot_lvl) : nullptr;
                    const int px_phase = (pat && pat->period_x() > 1) ? pat->period_x() : 3;
                    for (int k = last + 1; k < z; ++k) {
                        int fill_art = hang->second.second;
                        if (const int floor = given_floor_beside(ctx, x, k - foot_lvl, foot_lvl); floor >= 0) {
                            fill_art = floor;
                        } else if (!hm.room()) {
                            const int side = ground_beside_on_row(ctx, x, k - foot_lvl, foot_lvl, 16, 3, px_phase);
                            if (side >= 0) {
                                fill_art = side;
                            } else if (pat) {
                                const std::int32_t pa = pat->art_at(x0 + x, y0 + k - foot_lvl);
                                if (pa >= 0) fill_art = pa;
                            }
                        }
                        ctx.at(x, k).top = static_cast<std::int16_t>(foot_lvl);
                        ctx.at(x, k).art = fill_art;
                        ctx.at(x, k).fill = true;
                    }
                }
            }
            last = z;
        }
    }
}

// Fill the top body behind north-edge summit faces back to the map's north edge.
void fill_summit_bodies(TerrainBuildCtx& ctx, LevelPatternCache& patterns,
                        bool has_map_box, int map_y0, int map_y1) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const ArtCell& a = hm.at(x0 + x, y0 + y);
            if (a.kind != ArtCell::Face || !a.summit || y0 + y != a.face_bottom) continue;
            const int gz = (a.face_bottom - y0) + a.art_base;
            if (gz < 0 || gz >= gh) continue;
            const GroundPattern* pat = !hm.room() ? &patterns.ground(a.base) : nullptr;
            const int foot_art = y + 1 < h && hm.at(x0 + x, y0 + y + 1).kind == ArtCell::Ground
                                     ? (y + 1) * w + x
                                     : -1;
            std::int16_t s_kit = -1, rock_kit = -1;
            const bool have_cliff_kits =
                ctx.cliff_field != nullptr && ctx.cliff_tile_kit != nullptr &&
                ctx.cliff_tile_kit->size() == 1024;
            if (have_cliff_kits) {
                int matched = 0, total = 0;
                for (int lv = a.base; lv < a.lift; ++lv) {
                    const auto fit = ctx.faces.find(face_key(x, gz, lv));
                    if (fit == ctx.faces.end() || !ctx.art[static_cast<std::size_t>(fit->second)]) continue;
                    const WorldCell* fc = ctx.art[static_cast<std::size_t>(fit->second)];
                    ++total;
                    std::int16_t k = -1;
                    for (const int bg : ctx.wall_layers) {
                        if (fc->entry[bg]) {
                            k = (*ctx.cliff_tile_kit)[fc->entry[bg] & 0x3FFu];
                            if (k >= 0) break;
                        }
                    }
                    if (k < 0 && fc->entry[ctx.ground]) {
                        k = (*ctx.cliff_tile_kit)[fc->entry[ctx.ground] & 0x3FFu];
                    }
                    if (k >= 0 && ctx.is_cave_kit(k)) {
                        s_kit = k;
                        ++matched;
                    } else if (k >= 0 && rock_kit < 0) {
                        rock_kit = k;
                    }
                }
                if (total == 0 || matched == 0) {
                    s_kit = -1;
                }
            }
            const bool cave_summit = s_kit >= 0;
            const std::int16_t body_kit = cave_summit ? s_kit : rock_kit;
            const bool sand_body = !cave_summit && ctx.kit_has_sand_cap(body_kit);
            const int map_k = has_map_box ? std::max(0, map_y0 - y0) : 0;
            // End a summit running into a south drop at the adjoining brow rather
            // than extruding a narrow fin.
            int end = gz;
            if (hm.overlook() && sand_body && has_map_box && a.face_bottom + 1 == map_y1) {
                int brow = -1;
                for (const int dir : {-1, 1}) {
                    for (int d = 1; d <= HeightModel::kWallReach; ++d) {
                        const int sx = x + d * dir;
                        if (sx < 0 || sx >= w) break;
                        const auto& side = hm.at(x0 + sx, y0 + y);
                        if (side.kind != ArtCell::Face || side.summit || side.stood || side.lift != a.base) continue;
                        int k = y;
                        while (k > 0 && hm.at(x0 + sx, y0 + k - 1).kind == ArtCell::Face &&
                               hm.at(x0 + sx, y0 + k - 1).face_bottom == a.face_bottom) --k;
                        brow = std::max(brow, k - 1 + side.lift);
                    }
                }
                if (brow >= map_k && brow < gz) {
                    end = brow;
                    ctx.at(x, gz) = GridCell{};
                }
            }
            const int min_k = cave_summit ? std::max(map_k, gz - 4) : map_k;
            for (int k = end; k >= min_k; --k) {
                GridCell& g = ctx.at(x, k);
                if (g.top >= a.lift) continue;
                // Under a sand cap use the face's own art: sampling k - lift rows
                // north would read past the map edge and fade to sky.
                std::int32_t art = sand_body ? y * w + x : -1;
                if (art < 0 && pat) art = pat->art_at(x0 + x, y0 + k - a.lift);
                if (art < 0) art = foot_art;
                if (art < 0) break;
                g = GridCell{};
                g.top = static_cast<std::int16_t>(a.lift);
                g.art = art;
                g.fill = true;
                g.summit_kit = body_kit;
            }
        }
    }
}

// Continue plateau tops on the north row across a stitched seam until they meet
// the neighbour's first row so sky does not show behind the rim.
void fill_north_seam_lids(TerrainBuildCtx& ctx, LevelPatternCache& patterns, int map_y0) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    const int top_row = map_y0 - y0;
    if (hm.room() || top_row < 1 || top_row >= h) return;

    auto stitched_above = [&](int x) {
        if (hm.at(x0 + x, map_y0 - 1).kind != ArtCell::Unknown || hm.frontier(x0 + x, map_y0 - 1) <= 0) {
            return false;
        }
        const WorldCell* c = ctx.world.cell(x0 + x, map_y0 - 1);
        return !c || !c->known || (c->entry[0] | c->entry[1] | c->entry[2] | c->entry[3]) == 0;
    };
    int path_level = INT_MAX;
    for (int x = 0; x < w; ++x) {
        const ArtCell& a = hm.at(x0 + x, map_y0);
        if (a.kind == ArtCell::Ground && !a.outside && ctx.world.has_walk() &&
            ctx.world.walk(x0 + x, map_y0) == Walk::Open && stitched_above(x)) {
            path_level = std::min(path_level, static_cast<int>(a.lift));
        }
    }
    auto rim = [&](int x) {
        const ArtCell& a = hm.at(x0 + x, map_y0);
        if (a.kind == ArtCell::Unknown || a.outside || a.lift <= path_level || !stitched_above(x)) return false;
        return a.kind != ArtCell::Face || a.face_bottom - (a.lift - a.art_base) + 1 <= map_y0;
    };
    // Only cap rims whose top row shows plateau ground at the same level; a row
    // of bare face belongs to a cliff whose top is drawn by the neighbour.
    std::vector<std::uint8_t> lid(static_cast<std::size_t>(w), 0);
    for (int x = 0; path_level != INT_MAX && x < w;) {
        if (!rim(x)) {
            ++x;
            continue;
        }
        const int xa = x;
        const int lvl = hm.at(x0 + x, map_y0).lift;
        bool plateau = false;
        for (; x < w && rim(x) && hm.at(x0 + x, map_y0).lift == lvl; ++x) {
            plateau = plateau || hm.at(x0 + x, map_y0).kind == ArtCell::Ground;
        }
        for (int k = xa; plateau && k < x; ++k) lid[static_cast<std::size_t>(k)] = 1;
    }
    for (int x = 0; x < w; ++x) {
        if (!lid[static_cast<std::size_t>(x)]) continue;
        const ArtCell& a = hm.at(x0 + x, map_y0);
        const int lift = a.lift;
        const GroundPattern& pat = patterns.ground(lift);
        const int own_art = a.kind == ArtCell::Ground && ctx.art[static_cast<std::size_t>(top_row * w + x)]
                                ? top_row * w + x
                                : -1;
        for (int k = 1; k <= lift - path_level; ++k) {
            const int gz = top_row - k + lift;
            if (gz < 0 || gz >= gh) continue;
            GridCell& g = ctx.at(x, gz);
            if (g.top >= lift) continue;
            std::int32_t art = pat.art_at(x0 + x, map_y0 - k);
            if (art < 0) art = own_art;
            if (art < 0) break;
            g = GridCell{};
            g.top = static_cast<std::int16_t>(lift);
            g.art = art;
            g.fill = true;
        }
    }
}

void fill_hidden_strips(TerrainBuildCtx& ctx) {
    LevelPatternCache patterns(ctx);
    fill_column_hidden_gaps(ctx, patterns);
    raise_entrance_ridges(ctx, patterns);
    int map_x0 = 0, map_y0 = 0, map_x1 = 0, map_y1 = 0;
    const bool has_map_box = ctx.world.map_box(&map_x0, &map_y0, &map_x1, &map_y1) ||
                             ctx.world.rom_extent(&map_x0, &map_y0, &map_x1, &map_y1);
    fill_summit_bodies(ctx, patterns, has_map_box, map_y0, map_y1);
    if (has_map_box) fill_north_seam_lids(ctx, patterns, map_y0);
    if (ctx.hm.overlook() && ctx.use_cliffs) join_overlook_sides(ctx, patterns);
}

void build_pass_and_roof_stairs(TerrainBuildCtx& ctx) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    for (int x = 0; x < w; ++x) {
        for (int y = 0; y < h; ++y) {
            const ArtCell& a = hm.at(x0 + x, y0 + y);
            if (a.kind != ArtCell::Ramp || a.face_bottom != y0 + y) continue;
            const int lower = a.base, climb = a.lift - a.base;
            const int foot = y + 1 + lower;
            // The pack's may climb less than a tile a step: those lie as a slope, their treads painted.
            const int depth = a.stair_depth == 0 ? climb : a.given ? a.stair_depth : std::min<int>(a.stair_depth, climb);
            int ridge = -1, ridge_z = foot;
            std::vector<int> treads;
            for (int k = 1, prev = lower; k <= depth; ++k) {
                const int gz = foot - k;
                const int top = lower + (k * climb + depth - 1) / depth;
                const int tread = gz - top;
                if (gz < 0 || gz >= gh || tread < 0) break;
                GridCell& g = ctx.at(x, gz);
                g.top = static_cast<std::int16_t>(top);
                g.art = tread * w + x;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                g.stair = !a.stood;
                g.slope_ramp = !a.stood && a.slope;
                for (int level = prev; level < top; ++level) {
                    ctx.faces[face_key(x, gz, level)] = (gz - level) * w + x;
                }
                prev = top;
                ridge = g.art;
                ridge_z = gz;
                treads.push_back(g.art);
            }
            if (!a.stood || ridge < 0) continue;
            const int top = lower + (foot - ridge_z);
            if (a.ramp_rows > 2 * (foot - ridge_z) && y - 2 * (foot - ridge_z) >= 0 && ridge_z > 0) {
                GridCell& g = ctx.at(x, --ridge_z);
                g.top = static_cast<std::int16_t>(top);
                g.art = (y - 2 * (foot - ridge_z - 1)) * w + x;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                treads.push_back(g.art);
            }
            auto top_entry = [&](int i) {
                std::uint16_t e = ctx.art[i] ? ctx.art[i]->entry[ctx.ground] : 0;
                if (ctx.art[i]) {
                    for (const int bg : ctx.wall_layers) {
                        if (ctx.art[i]->entry[bg]) e = ctx.art[i]->entry[bg];
                    }
                }
                return e;
            };
            int best = -1;
            for (auto it = treads.rbegin(); it != treads.rend(); ++it) {
                if (best < 0 || ctx.opacity(top_entry(*it)) > ctx.opacity(top_entry(best))) best = *it;
            }
            ridge = best;
            const std::uint16_t side = top_entry(ridge);
            const int back = std::max(0, foot - a.depth);
            for (int gz = ridge_z - 1, level = top - 1; gz >= back; --gz, level = std::max(lower, level - 1)) {
                GridCell& g = ctx.at(x, gz);
                if (g.top > level) continue;
                g.top = static_cast<std::int16_t>(level);
                g.art = ridge;
                g.fill = false;
                g.hide_over = false;
                g.only_over = false;
                g.roof_side = side;
                g.roof_from = static_cast<std::int16_t>(lower);
            }
        }
    }
}

void prepare_rock_and_cliffs(TerrainBuildCtx& ctx) {
    std::vector<std::pair<int, std::uint16_t>> ranked;
    for (const auto& [entry, count] : ctx.rock_counts) {
        if (ctx.opacity(entry) >= 56) ranked.push_back({count, entry});
    }
    if (ranked.empty()) {
        for (const auto& [entry, count] : ctx.rock_counts) ranked.push_back({count, entry});
    }
    std::sort(ranked.begin(), ranked.end(), [](const auto& a, const auto& b) {
        return a.first != b.first ? a.first > b.first : a.second < b.second;
    });
    for (std::size_t i = 0; i < ranked.size() && ctx.rock.size() < 6; ++i) {
        ctx.rock.push_back(ranked[i].second);
    }
    if (ctx.rock.empty()) ctx.rock.push_back(ctx.out->filler_entry);

    for (const auto& [key, count] : ctx.level_counts) {
        auto& best = ctx.level_tile[static_cast<int>(key >> 16)];
        const auto entry = static_cast<std::uint16_t>(key & 0xFFFFu);
        if (count > best.first || (count == best.first && entry < best.second)) best = {count, entry};
    }
    auto tile_near_black = [&](std::uint16_t entry) {
        if (!ctx.tile_rgba || !entry) return 0;
        const std::uint8_t* px = ctx.tile_px(entry);
        int blk = 0;
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] > 0 && px[p * 4] < 24 && px[p * 4 + 1] < 24 && px[p * 4 + 2] < 24) ++blk;
        }
        return blk;
    };
    for (const auto& [key, count] : ctx.height_level_counts) {
        const auto hk = static_cast<std::uint32_t>(key >> 16);
        const auto entry = static_cast<std::uint16_t>(key & 0xFFFFu);
        // Prefer clean non-void tiles over curved outer-rim tiles carrying black
        // exterior pixels when picking a wall tier's plain tile per level.
        const bool dark = tile_near_black(entry) >= 24;
        if (ctx.hm.indoors() && dark) continue;
        const int eff_count = dark ? std::max(1, count / 4) : count;
        auto& best = ctx.height_level_tile[hk];
        if (eff_count > best.first || (eff_count == best.first && entry < best.second)) {
            best = {eff_count, entry};
        }
    }
    // One column of a height is a piece of a curve, not a wall: its shade makes a saw of any
    // side it is repeated on. The room's own tile of that level serves better.
    constexpr int kUsual = 3;
    if (ctx.hm.indoors()) {
        std::erase_if(ctx.height_level_tile, [&](const auto& tier) {
            const auto any = ctx.level_tile.find(static_cast<int>(tier.first & 0xFFFFu));
            return tier.second.first == 1 && any != ctx.level_tile.end() && any->second.first >= kUsual;
        });
    }

    if (!ctx.use_cliffs) return;
    ctx.cliff_field->w = ctx.w;
    ctx.cliff_field->gh = ctx.gh;
    ctx.cliff_field->x0 = ctx.x0;
    ctx.cliff_field->z0 = ctx.y0 + ctx.hm.base();
    ctx.cliff_field->land_x = ctx.cliff_field->x0 + (ctx.hm.planned() ? ctx.hm.land_x() : 0);
    ctx.cliff_field->land_z = ctx.cliff_field->z0 + (ctx.hm.planned() ? ctx.hm.land_y() : 0);
    ctx.cliff_field->land_up = ctx.hm.planned() ? ctx.hm.plan_zero() : 0;
    ctx.cliff_field->base_y = ctx.out->base_y;
    ctx.cliff_field->frontier_max = HeightModel::kFrontierTiles;
    ctx.cliff_field->cols.assign(static_cast<std::size_t>(ctx.w * ctx.gh), CliffColumn{});
    ctx.cliff_field->slopes.clear();
    ctx.cliff_field->vaults.clear();
    ctx.cliff_field->paints.clear();
    ctx.cliff_field->art.clear();
    ctx.cliff_field->art_out.clear();
    ctx.cliff_field->wall_w = 0;
    ctx.cliff_field->wall.clear();
    ctx.cliff_field->wall_out.clear();
    ctx.cliff_field->art_hash = 0;
    for (int gz = 0; gz < ctx.gh; ++gz) {
        for (int gx = 0; gx < ctx.w; ++gx) {
            CliffColumn& cc = ctx.cliff_field->cols[static_cast<std::size_t>(gz * ctx.w + gx)];
            cc.top = ctx.at(gx, gz).top;
            cc.keep_clear = ctx.at(gx, gz).stair;
            cc.ramp = ctx.at(gx, gz).slope_ramp;
        }
    }
    if (!ctx.rock_counts.empty()) {
        std::unordered_map<std::int16_t, int> kit_counts;
        int total_rock = 0;
        for (const auto& [entry, count] : ctx.rock_counts) {
            total_rock += count;
            const int rt = entry & 0x3FF;
            const std::int16_t k = (*ctx.cliff_tile_kit)[rt];
            if (k >= 0) {
                kit_counts[k] += count;
                ctx.out->tiles_read.set(static_cast<std::size_t>(rt));
            }
        }
        int best_kc = 0, best_non_cave_kc = 0;
        std::int16_t best_non_cave = -1;
        for (const auto& [k, kc] : kit_counts) {
            if (kc > best_kc) {
                best_kc = kc;
                ctx.area_cliff_kit = k;
            }
            if (!ctx.is_cave_kit(k) && kc > best_non_cave_kc) {
                best_non_cave_kc = kc;
                best_non_cave = k;
            }
        }
        // In mixed cave + outdoor-cliff areas (e.g. a sandstone canyon inside a cave),
        // keep non-cave cliffs as the area fallback so cave rock never bleeds onto
        // sandstone side flanks.
        if (best_non_cave >= 0 && best_non_cave_kc >= 8) {
            ctx.area_cliff_kit = best_non_cave;
        } else if (best_kc < 8 && best_kc * 2 < total_rock) {
            ctx.area_cliff_kit = -1;
        }
    }
    // Stones line the brinks of a map that shows no rock below any: it is the common one.
    if (ctx.area_cliff_kit < 0 && ctx.hm.has_top_edges() && ctx.cliff_kits) {
        const auto common = std::find_if(ctx.cliff_kits->begin(), ctx.cliff_kits->end(), [](const CliffKit& k) { return k.rock != nullptr; });
        if (common != ctx.cliff_kits->end()) ctx.area_cliff_kit = static_cast<std::int16_t>(common - ctx.cliff_kits->begin());
    }
}

// A tree crown the game draws over a standing wall (a tree in front of it:
// area 79's walls by the oaks) is hidden with the rest of the
// canopy once the 3D tree stands. The wall's top there takes the art of the
// nearest uncovered cell of the same wall: along its art row first (the
// wall's stripes run along it), then up its column. Without it the top shows
// the grass under the crown as a notch in the wall.
void uncover_stood_tops(TerrainBuildCtx& ctx) {
    if (!ctx.hide_layers || ctx.hide_layers->empty()) return;
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    constexpr int kRowReach = 12;
    // 1: every wall-layer tile of the art cell is hidden; 0: some shows.
    auto covered = [&](int ai) {
        const WorldCell* c = ctx.art[static_cast<std::size_t>(ai)];
        if (!c) return false;
        const unsigned hide = static_cast<std::size_t>(ai) < ctx.hide_layers->size()
                                  ? (*ctx.hide_layers)[static_cast<std::size_t>(ai)]
                                  : 0u;
        bool any = false;
        for (const int bg : ctx.wall_layers) {
            if (!c->entry[bg]) continue;
            if ((hide & (1u << bg)) == 0) return false;
            any = true;
        }
        return any;
    };
    auto same_wall = [&](int x, int y, const ArtCell& a) {
        if (x < 0 || y < 0 || x >= w || y >= h) return false;
        const ArtCell& b = hm.at(x0 + x, y0 + y);
        return b.stood && b.kind == a.kind && b.lift == a.lift && b.prop < 0 && b.tree < 0 &&
               ctx.art[static_cast<std::size_t>(y * w + x)] != nullptr;
    };
    for (int z = 0; z < gh; ++z) {
        for (int x = 0; x < w; ++x) {
            GridCell& g = ctx.at(x, z);
            if (g.top < 0 || g.art < 0 || g.fill) continue;
            const int ax = g.art % w, ay = g.art / w;
            const ArtCell& a = hm.at(x0 + ax, y0 + ay);
            if (!a.stood || a.kind != ArtCell::Deco || a.prop >= 0 || a.tree >= 0) continue;
            if (!covered(g.art)) continue;
            int src = -1;
            bool open_w = true, open_e = true;
            for (int d = 1; d <= kRowReach && src < 0 && (open_w || open_e); ++d) {
                for (const int dx : {-d, d}) {
                    bool& open = dx < 0 ? open_w : open_e;
                    if (!open) continue;
                    if (!same_wall(ax + dx, ay, a)) {
                        open = false;
                        continue;
                    }
                    if (!covered(ay * w + ax + dx)) {
                        src = ay * w + ax + dx;
                        break;
                    }
                }
            }
            for (int d = 1; src < 0 && d <= HeightModel::kWallReach && same_wall(ax, ay - d, a); ++d) {
                if (!covered((ay - d) * w + ax)) src = (ay - d) * w + ax;
            }
            if (src >= 0) g.art = src;
        }
    }
}

// A tower in a wall that runs away from the viewer (detail::stand_walls) hides a bit of the
// wall's top, and the coping tapers off before it: all of that goes on with the last whole
// tile of the coping.
void close_copings(TerrainBuildCtx& ctx) {
    const auto cell = [&](int i) -> const ArtCell& { return ctx.hm.at(ctx.x0 + i % ctx.w, ctx.y0 + i / ctx.w); };
    const auto is_top = [&](int i) { return i >= 0 && i < ctx.w * ctx.h && cell(i).stood && cell(i).kind == ArtCell::Deco; };
    const auto whole = [&](int i) {
        const WorldCell* c = ctx.art[static_cast<std::size_t>(i)];
        return c && std::any_of(ctx.wall_layers.begin(), ctx.wall_layers.end(), [&](int bg) { return ctx.opacity(c->entry[bg]) == 64; });
    };
    for (GridCell& g : ctx.grid) {
        if (g.top < 0 || g.art < 0 || g.fill || !is_top(g.art)) continue;
        const bool tapers = is_top(g.art + ctx.w) && cell(g.art + ctx.w).prop >= 0 && !whole(g.art);
        if (cell(g.art).prop < 0 && !tapers) continue;
        const auto same = [&](int i) { return is_top(i) && cell(i).lift == cell(g.art).lift; };
        int from = g.art - ctx.w;
        while (same(from) && (cell(from).prop >= 0 || !whole(from))) from -= ctx.w;
        if (same(from)) g.art = from;
    }
}

// Erase detached 2D roof-overhang cast shadows on bright street/ground tiles.
// In 2D, a building whose BG1 roof overhangs walkable street rows draws a 1-2
// row darker cast shadow on BG3 just north of the 2D roof edge; once the
// building stands upright on its blocked footprint in 3D, those rows float
// detached in the middle of the street while the 3D shadow map casts the real
// shadow.
void clean_detached_overhang_shadows(TerrainBuildCtx& ctx) {
    const HeightModel& hm = ctx.hm;
    if (hm.room() || !ctx.world.has_walk() || !ctx.tile_rgba) return;
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    auto tile_stats = [&](std::uint16_t entry, int& mr, int& mg, int& mb, int& min_c) -> bool {
        if (!entry) return false;
        const std::uint8_t* px = ctx.tile_px(entry);
        int sr = 0, sg = 0, sb = 0, cnt = 0, mc = 255;
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] == 0) continue;
            const int r = px[p * 4], g = px[p * 4 + 1], b = px[p * 4 + 2];
            sr += r;
            sg += g;
            sb += b;
            mc = std::min({mc, r, g, b});
            ++cnt;
        }
        if (cnt < 48) return false;
        mr = sr / cnt;
        mg = sg / cnt;
        mb = sb / cnt;
        min_c = mc;
        return true;
    };
    auto is_open_overhang = [&](int cx, int cy) -> bool {
        if (cy < 0 || cy >= h) return false;
        const ArtCell& ac = hm.at(x0 + cx, y0 + cy);
        return ac.stood && !ac.outside && !ac.given &&
               (ac.kind == ArtCell::Face || ac.kind == ArtCell::Ramp) &&
               ctx.world.walk(x0 + cx, y0 + cy) == Walk::Open;
    };
    auto try_clean = [&](int x, int y) -> bool {
        if (x < 0 || x >= w || y < 3 || y >= h) return false;
        if (ctx.world.walk(x0 + x, y0 + y) != Walk::Open) return false;
        const ArtCell& a = hm.at(x0 + x, y0 + y);
        if (a.outside) return false;
        const int lvl = a.stood ? a.stand : a.lift;
        const int gz = y + lvl;
        if (gz < 0 || gz >= gh) return false;
        GridCell& g = ctx.at(x, gz);
        if (g.top != lvl || g.art != y * w + x) return false;
        const WorldCell* wc = ctx.art[static_cast<std::size_t>(y * w + x)];
        if (!wc || !wc->entry[ctx.ground]) return false;
        int r = 0, gr = 0, b = 0, min_c = 0;
        if (!tile_stats(wc->entry[ctx.ground], r, gr, b, min_c) || std::min({r, gr, b}) < 150) return false;
        int ref_art = -1;
        // Even steps first keep a 2-row street pattern in phase.
        for (const int dy : {2, 4, 6, 3, 5}) {
            const int sy = y - dy;
            if (sy < 0) continue;
            const ArtCell& sa = hm.at(x0 + x, y0 + sy);
            if (sa.outside || sa.kind != ArtCell::Ground || sa.lift != lvl) continue;
            if (ctx.world.walk(x0 + x, y0 + sy) != Walk::Open) continue;
            const int sgz = sy + lvl;
            if (sgz < 0 || sgz >= gh) continue;
            const int sart = ctx.at(x, sgz).art;
            if (sart < 0 || !ctx.art[static_cast<std::size_t>(sart)]) continue;
            const std::uint16_t se = ctx.art[static_cast<std::size_t>(sart)]->entry[ctx.ground];
            int nr = 0, ng = 0, nb = 0, nmin = 0;
            if (!tile_stats(se, nr, ng, nb, nmin) || std::min({nr, ng, nb}) < 170 || nmin < 96) continue;
            // A cast shadow darkens every channel of the street it falls on,
            // grey (West City) or warm-tinted (peach band under a
            // wall's coping, area 79).
            const int dr = nr - r, dg = ng - gr, db = nb - b;
            if (std::min({dr, dg, db}) >= -10 && std::max({dr, dg, db}) <= 90 && dr + dg + db >= 45) {
                ref_art = sart;
                break;
            }
        }
        if (ref_art < 0) return false;
        g.art = ref_art;
        g.hide_over = true;
        return true;
    };
    for (int y = 3; y < h; ++y) {
        std::vector<int> cleaned_x;
        for (int x = 0; x < w; ++x) {
            const bool near_overhang =
                is_open_overhang(x, y) || is_open_overhang(x, y + 1) || is_open_overhang(x, y + 2) ||
                is_open_overhang(x, y + 3) || is_open_overhang(x, y + 4);
            if (near_overhang && try_clean(x, y)) cleaned_x.push_back(x);
        }
        // Extend along the same row to erase diagonal shadow tails past a
        // building's east/west overhang corner.
        for (const int sx : cleaned_x) {
            for (const int dir : {-1, 1}) {
                for (int d = 1; d <= 6; ++d) {
                    if (!try_clean(sx + dir * d, y)) break;
                }
            }
        }
    }
}

bool has_over_art_cell(const TerrainBuildCtx& ctx, int x, int y) {
    if (x < 0 || x >= ctx.w || y < 0 || y >= ctx.h) return false;
    const WorldCell* c = ctx.art[static_cast<std::size_t>(y * ctx.w + x)];
    if (!c) return false;
    for (const int bg : ctx.wall_layers) {
        if ((ctx.over_mask & (1u << bg)) != 0 && c->entry[bg] != 0) return true;
    }
    return false;
}

bool is_mesa_cell(const TerrainBuildCtx& ctx, int x, int y, int* out_h) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    const HeightModel& hm = ctx.hm;
    if (x < 0 || x >= w || y < 0 || y >= h) return false;
    const ArtCell& a = hm.at(x0 + x, y0 + y);
    if (a.outside || a.stood || a.prop >= 0 || a.lift < HeightModel::kMinFaceTiles) return false;
    if (ctx.world.walk(x0 + x, y0 + y) != Walk::Blocked) return false;
    if (a.over_mesa) {
        if (out_h) *out_h = a.lift;
        return true;
    }
    // A narrow spur may have only a rounded corner or descending face below the open rim.
    const auto& above = hm.at(x0 + x, y0 + y - 1);
    if (above.overhang == a.lift &&
        (a.kind == ArtCell::Deco || (a.kind == ArtCell::Face && a.base == above.lift))) {
        *out_h = a.lift;
        return true;
    }
    if (a.kind == ArtCell::Deco && has_over_art_cell(ctx, x, y)) {
        const int rim = hm.at(x0 + x, y0 + y - 1).overhang;
        if (std::abs(rim - a.lift) <= 1 && y + 1 < h &&
            hm.at(x0 + x, y0 + y + 1).kind == ArtCell::Unknown) {
            *out_h = rim;
            return true;
        }
        for (int dy = 1; dy <= 2 && y + dy < h; ++dy) {
            const ArtCell& s = hm.at(x0 + x, y0 + y + dy);
            if (s.over_mesa && s.lift == a.lift) {
                if (out_h) *out_h = a.lift;
                return true;
            }
        }
        for (const int dx : {-1, 1}) {
            if (x + dx >= 0 && x + dx < w) {
                const ArtCell& nb = hm.at(x0 + x + dx, y0 + y);
                if (nb.over_mesa && nb.lift == a.lift) {
                    if (out_h) *out_h = a.lift;
                    return true;
                }
            }
        }
    }
    return false;
}

struct MesaPull {
    int H = 0, gz_block = 0, gz_old_start = 0, gz_old_mesa = 0;
};

bool plan_mesa_pull(const TerrainBuildCtx& ctx, int x, int y_b, bool has_box, int my1, MesaPull* p) {
    const int x0 = ctx.x0, y0 = ctx.y0, h = ctx.h, gh = ctx.gh;
    const HeightModel& hm = ctx.hm;
    int H = 0;
    if (!is_mesa_cell(ctx, x, y_b, &H)) return false;
    const ArtCell& north = hm.at(x0 + x, y0 + y_b - 1);
    if (north.outside || north.stood || north.kind != ArtCell::Ground) return false;
    if (ctx.world.walk(x0 + x, y0 + y_b - 1) != Walk::Open) return false;
    const int L = north.lift;
    if (H - L < HeightModel::kMinFaceTiles) return false;
    if (north.overhang != H && !has_over_art_cell(ctx, x, y_b)) return false;

    const int gz_block = y_b + L;
    if (gz_block < 0 || gz_block >= gh) return false;

    int y_rim = y_b;
    while (y_rim > 0 && hm.at(x0 + x, y0 + y_rim - 1).overhang == H &&
           ctx.world.walk(x0 + x, y0 + y_rim - 1) == Walk::Open) {
        --y_rim;
    }
    int gz_old_start = -1;
    const int gz_old_mesa = std::min(gh - 1, y_b + hm.at(x0 + x, y0 + y_b).lift);
    for (int gz = std::max(0, y_rim + H); gz <= gz_old_mesa; ++gz) {
        if (ctx.at(x, gz).top == H) {
            gz_old_start = gz;
            break;
        }
    }
    if (gz_old_start < 0 || gz_old_start <= gz_block) return false;

    for (int gz = gz_block; gz < gz_old_start; ++gz) {
        const GridCell& g = ctx.at(x, gz);
        if (g.top > L || g.stair) return false;
    }
    for (int k = 0; k < gz_old_start - gz_block; ++k) {
        const int wy = y0 + y_b + k;
        if (has_box && wy >= my1) break;
        if (y_b + k >= h) break;
        if (ctx.world.walk(x0 + x, wy) == Walk::Open) return false;
    }
    *p = MesaPull{H, gz_block, gz_old_start, gz_old_mesa};
    return true;
}

int find_mesa_fill_art(const TerrainBuildCtx& ctx, int x, int y_b, int H, int target_z) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    const HeightModel& hm = ctx.hm;
    const int want_py = ((y0 + target_z) % 3 + 3) % 3;
    int fallback = -1;
    for (int rad = 0; rad <= 6; ++rad) {
        for (int dy = 0; dy <= 6; ++dy) {
            const int sy = y_b + dy;
            if (sy >= h) break;
            for (const int dir : {-1, 1}) {
                if (rad == 0 && dir == 1) continue;
                const int sx = x + dir * rad;
                if (sx < 0 || sx >= w) continue;
                const ArtCell& sa = hm.at(x0 + sx, y0 + sy);
                if (!sa.over_mesa || sa.lift != H || sa.kind != ArtCell::Ground || sa.side_flank) {
                    continue;
                }
                const WorldCell* sc = ctx.art[static_cast<std::size_t>(sy * w + sx)];
                bool opaque_over = false;
                if (sc) {
                    for (const int bg : ctx.wall_layers) {
                        if ((ctx.over_mask & (1u << bg)) != 0 && sc->entry[bg] &&
                            ctx.opacity(sc->entry[bg]) >= 64) {
                            opaque_over = true;
                            break;
                        }
                    }
                }
                if (!opaque_over) continue;
                const int cand = sy * w + sx;
                if (fallback < 0) fallback = cand;
                if (((sx - x) % 3 == 0) && (((y0 + sy) % 3 + 3) % 3 == want_py)) {
                    return cand;
                }
            }
        }
    }
    return fallback >= 0 ? fallback : (y_b * w + x);
}

// Pull north-facing edges of outdoor elevated over_mesa plateaus forward to
// their walk-map collision row so the 3D cliff wall matches the walk boundary.
void align_over_mesa_north_edges(TerrainBuildCtx& ctx) {
    const HeightModel& hm = ctx.hm;
    if (hm.indoors() || !ctx.world.has_walk()) return;
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;

    int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0;
    const bool has_box = ctx.world.map_box(&mx0, &my0, &mx1, &my1);

    // Skip stretches whose covered span is mostly painted cliff face rather than
    // over-walker plateau top, so a rock outcrop is not buried under a wide top.
    struct Vote {
        int x = 0, y_b = 0, H = 0, top = 0, face = 0, comp = -1;
    };
    std::vector<Vote> votes;
    for (int x = 0; x < w; ++x) {
        for (int y_b = 1; y_b < h; ++y_b) {
            MesaPull p;
            if (!plan_mesa_pull(ctx, x, y_b, has_box, my1, &p)) continue;
            Vote v{x, y_b, p.H, 0, 0, -1};
            for (int k = 0; k < p.gz_old_start - p.gz_block && y_b + k < h; ++k) {
                const ArtCell& a = hm.at(x0 + x, y0 + y_b + k);
                if (a.kind == ArtCell::Face) ++v.face;
                else if (a.kind == ArtCell::Ground && a.over_mesa && a.lift == p.H) ++v.top;
            }
            votes.push_back(v);
        }
    }
    std::vector<std::uint8_t> skip(static_cast<std::size_t>(w * h), 0);
    for (std::size_t i = 0; i < votes.size(); ++i) {
        if (votes[i].comp >= 0) continue;
        std::vector<std::size_t> comp{i};
        votes[i].comp = static_cast<int>(i);
        int top = 0, face = 0;
        for (std::size_t q = 0; q < comp.size(); ++q) {
            const Vote& a = votes[comp[q]];
            top += a.top;
            face += a.face;
            for (std::size_t j = 0; j < votes.size(); ++j) {
                Vote& b = votes[j];
                if (b.comp >= 0 || std::abs(a.x - b.x) != 1 || a.H != b.H || std::abs(a.y_b - b.y_b) > 2) continue;
                b.comp = static_cast<int>(i);
                comp.push_back(j);
            }
        }
        if (top == 0 || top >= face) continue;
        for (const std::size_t j : comp) skip[static_cast<std::size_t>(votes[j].y_b * w + votes[j].x)] = 1;
    }

    for (int x = 0; x < w; ++x) {
        for (int y_b = 1; y_b < h; ++y_b) {
            if (skip[static_cast<std::size_t>(y_b * w + x)]) continue;
            MesaPull p;
            if (!plan_mesa_pull(ctx, x, y_b, has_box, my1, &p)) continue;
            int rim_len = 1;
            while (p.gz_old_start + rim_len <= p.gz_old_mesa &&
                   ctx.at(x, p.gz_old_start + rim_len).top == p.H) {
                ++rim_len;
            }
            std::vector<GridCell> rim_cells(static_cast<std::size_t>(rim_len));
            for (int r = 0; r < rim_len; ++r) {
                rim_cells[static_cast<std::size_t>(r)] = ctx.at(x, p.gz_old_start + r);
            }
            for (int r = 0; r < rim_len && p.gz_block + r < gh; ++r) {
                ctx.at(x, p.gz_block + r) = rim_cells[static_cast<std::size_t>(r)];
            }
            for (int gz = p.gz_block + rim_len; gz < p.gz_old_start + rim_len; ++gz) {
                GridCell& g = ctx.at(x, gz);
                g.top = static_cast<std::int16_t>(p.H);
                g.art = find_mesa_fill_art(ctx, x, y_b, p.H, gz);
                g.over_art = -1;
                g.fill = true;
                g.hide_over = false;
                g.only_over = true;
                g.uncover_outside = false;
            }
        }
    }
}

}  // namespace

namespace {

bool has_cliff_kits(const TerrainBuildCtx& ctx) {
    return ctx.cliff_field != nullptr && ctx.cliff_tile_kit != nullptr && ctx.cliff_tile_kit->size() == 1024;
}

}  // namespace

void build_plan_grid(TerrainBuildCtx& objects, TerrainBuildCtx& ctx) {
    objects.use_cliffs = ctx.use_cliffs = has_cliff_kits(ctx);
    objects.level_objects = true;
    splat_art_and_faces(objects);
    clean_detached_overhang_shadows(objects);
    uncover_stood_tops(objects);
    close_copings(objects);
    build_pass_and_roof_stairs(objects);
    raise_onto_plan(objects, ctx);
    prepare_rock_and_cliffs(ctx);
}

void build_terrain_grid(TerrainBuildCtx& ctx) {
    ctx.use_cliffs = has_cliff_kits(ctx);
    splat_art_and_faces(ctx);
    align_over_mesa_north_edges(ctx);
    extend_indoor_south_cutaway(ctx);
    open_side_passages(ctx);
    clean_detached_overhang_shadows(ctx);
    uncover_stood_tops(ctx);
    fill_hidden_strips(ctx);
    build_pass_and_roof_stairs(ctx);
    prepare_rock_and_cliffs(ctx);
}

}  // namespace log2v::detail
