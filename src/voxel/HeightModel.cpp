// HeightModel orchestrator, memory persistence, stand queries, and debug grid.
// Solve stages live in HeightRegions.cpp, HeightVotes.cpp, HeightLift.cpp, and
// HeightObjects.cpp.
#include "voxel/HeightModel.h"

#include "core/Path.h"

#include <algorithm>
#include <array>
#include <climits>
#include <cmath>
#include <cstdio>
#include <cstdlib>

#include "core/Env.h"
#include "voxel/HeightSolve.h"
#include "voxel/PlanRim.h"

namespace log2v {
namespace detail {

bool on_south_map_edge(const HeightSolveState& s, int x, int y) {
    int rx0 = 0, ry0 = 0, rx1 = 0, ry1 = 0;
    if (!s.world.rom_extent(&rx0, &ry0, &rx1, &ry1)) return false;
    const int wx = s.x0 + x, wy = s.y0 + y;
    if (wx < rx0 || wx >= rx1 || wy < ry0 || wy >= ry1) return false;
    // The edge fill copies the map's border band past it: the drawn map
    // still ends at its own box, and copied rows are no more drop.
    if (int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0; s.world.map_box(&mx0, &my0, &mx1, &my1)) {
        return wy + 1 == my1;
    }
    // Inside the ROM box every cell is loaded: an artless row below is the
    // drawn map's edge (its layers can reach further than the ground layer).
    return wy + 1 == ry1 || y + 1 >= s.h || !s.known[static_cast<std::size_t>((y + 1) * s.w + x)];
}

bool run_crosses_south_map_edge(const HeightSolveState& s, int x, int yb, int run_end) {
    // Crowns past the drawn map's last row continue into the edge fill, which
    // copies its border band: the run still meets the edge there. A stitched
    // neighbour's map past the edge is ground of its own, not fill: a run
    // reaching into it does not drop off the map.
    if (on_south_map_edge(s, x, run_end)) return true;
    for (int y = run_end - 1; y >= yb; --y) {
        if (on_south_map_edge(s, x, y)) return s.world.filler(s.x0 + x, s.y0 + y + 1);
    }
    return false;
}

CanopyTail canopy_tail(const HeightSolveState& s, int x, int ya, int yb, int run_end) {
    if (yb >= run_end) return CanopyTail::None;
    // Crowns the walker passes beside on the run's own top level are the
    // forest's edge on that plane, not a lower forest seen past a cliff
    // (the first canopy column beside a meadow hung a seven-deep
    // trench along it).
    if (s.world.has_walk() && ya > 0) {
        const int top = s.level[static_cast<std::size_t>((ya - 1) * s.w + x)];
        int beside = 0;
        for (int k = yb + 1; top != INT_MIN && k <= run_end; ++k) {
            for (const int nx : {x - 1, x + 1}) {
                if (nx < 0 || nx >= s.w) continue;
                const auto i = static_cast<std::size_t>(k * s.w + nx);
                if (s.known[i] && !s.wall[i] && !s.outside[i] && s.level[i] == top &&
                    s.world.walk(s.x0 + nx, s.y0 + k) == Walk::Open) {
                    ++beside;
                    break;
                }
            }
        }
        if (beside >= HeightModel::kMinFaceTiles) return CanopyTail::Flat;
    }
    // Measure visible rock rows above any over-walker forest canopy (even where
    // rock is painted behind the canopy) so a forest-covered crag edge stays
    // flat while a true cliff rising above a lower forest hangs its full face.
    int vis_end = yb;
    while (vis_end >= ya && (s.over[static_cast<std::size_t>(vis_end * s.w + x)] ||
                             s.forest_over[static_cast<std::size_t>(vis_end * s.w + x)])) {
        --vis_end;
    }
    const int vis_run = vis_end - ya + 1;
    if (vis_run < HeightModel::kMinFaceTiles) {
        // Crowns over a band of wall-role rock on a layer under the walker are
        // trees in front of a cliff that runs on behind them: the run keeps
        // the cliff's own rules (flat, it would lift the forest below
        // onto the plateau). Crowns over no rock are the
        // forest's edge on the ground it borders.
        int hidden_rock = 0;
        for (int k = ya; k <= yb; ++k) {
            const auto i = static_cast<std::size_t>(k * s.w + x);
            hidden_rock += s.forest_over[i] && !s.over[i] && s.explicit_wall_cell[i];
        }
        return hidden_rock >= HeightModel::kMinFaceTiles && 2 * hidden_rock > yb - ya + 1
                   ? CanopyTail::None
                   : CanopyTail::Flat;
    }
    int rock = 0, over_cells = 0;
    for (int k = ya; k <= vis_end; ++k) {
        const auto i = static_cast<std::size_t>(k * s.w + x);
        over_cells += s.over[i] || s.forest_over[i];
        rock += s.explicit_wall_cell[i] &&
                (!s.outdoors_walk || s.world.walk(s.x0 + x, s.y0 + k) == Walk::Blocked);
    }
    if (2 * over_cells > vis_run || 2 * rock < vis_run) return CanopyTail::Flat;
    return run_end - yb > (yb - ya + 1) && run_crosses_south_map_edge(s, x, yb, run_end)
               ? CanopyTail::Cliff
               : CanopyTail::Flat;
}

std::vector<std::uint8_t> distance_to_unknown(const std::vector<std::uint8_t>& known,
                                              int w, int h, int cap) {
    const int n = w * h;
    std::vector<std::uint8_t> dist(static_cast<std::size_t>(n), 255);
    std::vector<int> queue;
    queue.reserve(static_cast<std::size_t>(n));
    for (int i = 0; i < n; ++i) {
        const int x = i % w, y = i / w;
        if (!known[i] || x == 0 || y == 0 || x == w - 1 || y == h - 1) {
            dist[i] = 0;
            queue.push_back(i);
        }
    }
    for (std::size_t head = 0; head < queue.size(); ++head) {
        const int j = queue[head];
        if (dist[j] >= cap) continue;
        const int x = j % w, y = j / w;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                const int nx = x + dx, ny = y + dy;
                if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue;
                const int k = ny * w + nx;
                if (dist[k] != 255) continue;
                dist[k] = static_cast<std::uint8_t>(dist[j] + 1);
                queue.push_back(k);
            }
        }
    }
    for (std::uint8_t& d : dist) d = static_cast<std::uint8_t>(std::min<int>(d, cap));
    return dist;
}

// At an exposed ledge the oblique art can paint the same rock twice:
// down the front as a hanging face and beside it as a strip running
// straight into the void. Keep the brow, drop the strip below it.
static void trim_overlook_sides(HeightSolveState& s) {
    const int w = s.w;
    for (int i = 0; i < s.n; ++i) {
        const ArtCell& a = s.cells[i];
        if (a.kind != ArtCell::Face || a.summit || a.stood || a.base != 0 ||
            a.lift < HeightModel::kMinFaceTiles || !on_south_map_edge(s, i % w, a.face_bottom - s.y0)) continue;
        for (int dir : {-1, 1}) {
            int rock = 0;
            for (int d = 1; d <= HeightModel::kWallReach; ++d) {
                const int x = i % w + dir * d, j = i + dir * d;
                if (x < 0 || x >= w || !s.known[j]) {
                    if (rock > 0 || (d == 2 && i >= w && s.cells[i - w + dir].void_side)) {
                        for (int k = 1; k < d; ++k) s.cells[i + dir * k].void_side = true;
                    }
                    break;
                }
                const ArtCell& b = s.cells[j];
                if ((b.kind != ArtCell::Ground && b.kind != ArtCell::Deco) || b.stood ||
                    b.prop >= 0 || b.tree >= 0 || b.lift != a.lift ||
                    s.world.walk(s.x0 + x, s.y0 + i / w) != Walk::Blocked) break;
                rock += s.explicit_wall_cell[j];
            }
        }
    }
}

static void flatten_overlook_rock(HeightSolveState& s) {
    const auto& world = s.world;
    const int n = s.n, x0 = s.x0, y0 = s.y0, w = s.w;
    for (int i = 0; i < n; ++i) {
        ArtCell& c = s.cells[i];
        // Rock over the walker beside a summit is the mountain's
        // profile, not a second low ridge standing on the grass.
        if (c.stood && c.prop < 0 && c.tree < 0 && !c.card && s.has_over[i] &&
            world.walk(x0 + i % w, y0 + i / w) == Walk::Open) {
            for (int dx = -4; dx <= 4; ++dx) {
                if (i % w + dx < 0 || i % w + dx >= w) continue;
                const auto& side = s.cells[i + dx];
                if (!side.summit || side.base != c.stand) continue;
                c = ArtCell{};
                c.kind = ArtCell::Ground;
                c.lift = c.stand = side.base;
                c.flat_ground = true;
                break;
            }
        }
        if (c.stood || c.prop >= 0 || c.tree >= 0 || c.slope ||
            (c.kind != ArtCell::Ground && c.kind != ArtCell::Deco)) continue;
        if (s.explicit_wall_cell[i]) c.flat_ground = true;
        const bool near_rock = s.explicit_wall_cell[i] || (i % w > 0 && s.explicit_wall_cell[i - 1]) ||
                               (i % w + 1 < w && s.explicit_wall_cell[i + 1]);
        if (!near_rock || !s.has_over[i] || world.walk(x0 + i % w, y0 + i / w) != Walk::Open) continue;
        // A rock rim drawn over an open trail is part of the cliff
        // beside it. Trace the walkable strip back to its bare floor.
        for (int dir : {-1, 1}) {
            for (int d = 1; d <= 3; ++d) {
                const int x = i % w + dir * d, j = i + dir * d;
                if (x < 0 || x >= w || world.walk(x0 + x, y0 + i / w) != Walk::Open) break;
                if (s.has_over[j]) continue;
                const auto& floor = s.cells[j];
                if (floor.kind == ArtCell::Ground && c.lift >= floor.lift + HeightModel::kMinFaceTiles) {
                    c.lift = c.stand = c.base = c.art_base = floor.lift;
                    c.flat_ground = true;
                    c.overhang = -1;
                }
                break;
            }
        }
    }
}

}  // namespace detail

void HeightModel::solve(const WorldMap& world, int x0, int y0, int w, int h,
                        const std::uint8_t* tile_roles,
                        const std::vector<PropClear>* prop_clears,
                        const std::uint8_t* tile_forest,
                        const std::vector<std::array<int, 4>>* stitched_rects,
                        const std::uint32_t* tile_rgb,
                        bool stitched_neighbor,
                        bool overlook, const PlanArt* plan_art) {
    if (world.area() != memory_area_) {
        memory_.clear();
        memory_area_ = world.area();
    }
    // A window holding the area's whole ROM map sees every cell at once, so
    // the solve alone is the answer. Remembered levels there could only be
    // stale (an earlier build, or the VRAM-only solve before the map
    // loaded), and they anchor each region to them over the votes.
    if (int rx0 = 0, ry0 = 0, rx1 = 0, ry1 = 0;
        world.rom_extent(&rx0, &ry0, &rx1, &ry1) && x0 <= rx0 && y0 <= ry0 &&
        x0 + w >= rx1 && y0 + h >= ry1) {
        memory_.clear();
    }
    x0_ = x0;
    y0_ = y0;
    w_ = w;
    h_ = h;
    const int n = w * h;
    cells_.assign(static_cast<std::size_t>(n), ArtCell{});
    well_depth_ = 0;
    prop_clears_.clear();
    if (prop_clears) {
        prop_clears_ = *prop_clears;
        const int ground_bg = world.ground_layer();
        for (std::size_t p = 0; p < prop_clears_.size(); ++p) {
            const PropClear& pc = prop_clears_[p];
            if (pc.light_only) continue;
            const bool keep_bg_wall = pc.overlay_only && !pc.clear_floor_all && !pc.has_span &&
                                      !pc.drop_blocked && tile_roles != nullptr;
            const int ax0 = std::max(0, pc.x0 - x0);
            const int ay0 = std::max(0, pc.y0 - y0);
            const int ax1 = std::min(w - 1, pc.x1 - x0);
            const int ay1 = std::min(h - 1, pc.y1 - y0);
            for (int y = ay0; y <= ay1; ++y) {
                for (int x = ax0; x <= ax1; ++x) {
                    const std::size_t idx = static_cast<std::size_t>(y * w + x);
                    if (keep_bg_wall) {
                        const WorldCell* wc = world.cell(x0 + x, y0 + y);
                        const std::uint16_t ge = wc ? wc->entry[ground_bg] : 0;
                        if (ge != 0 &&
                            static_cast<TileRole>(tile_roles[ge & 0x3FFu]) == TileRole::Wall) {
                            cells_[idx].prop_overlay_clear = true;
                            continue;
                        }
                    }
                    const auto rim = std::find_if(pc.border.begin(), pc.border.end(), [&](const PropClear::Border& b) { return b.x == x0 + x && b.y == y0 + y; });
                    if (rim != pc.border.end()) {
                        cells_[idx].prop_overlay_clear = cells_[idx].border = !rim->black;
                        continue;
                    }
                    cells_[idx].prop = static_cast<std::int16_t>(p);
                }
            }
        }
    }
    region_.assign(static_cast<std::size_t>(n), -1);

    bool stitched_north_neighbor = false;
    if (stitched_neighbor && stitched_rects && !stitched_rects->empty()) {
        int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0;
        if (world.map_box(&mx0, &my0, &mx1, &my1) || world.rom_extent(&mx0, &my0, &mx1, &my1)) {
            for (const auto& r : *stitched_rects) {
                if (r[1] < my0 && r[3] >= my0 && r[0] < mx1 && r[2] > mx0) {
                    stitched_north_neighbor = true;
                    break;
                }
            }
        }
    }

    detail::HeightSolveState s{
        world, tile_roles, tile_forest, tile_rgb, x0, y0, w, h, n, world.ground_layer(), false,
        stitched_north_neighbor,
        cells_, region_, prop_clears_, memory_, base_,
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        {},
        {},
        {},
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
    };

    plan_ = TerrainPlan{};
    edges_ = PlanEdges{};
    detail::PlanSource plan_source;
    const bool on_plan = plan_art && detail::lay_level(s, *plan_art, &plan_source);
    if (!on_plan) {
        detail::classify_and_build_regions(s);
        detail::solve_region_votes(s);
        detail::build_cell_lifts_and_passes(s);
        detail::level_summit_runs(s);
        detail::stand_side_on_rock_bands(s);
        detail::close_deco_slits(s);
        detail::sink_ground_canopy_forests(s);
    }

    // Fill west and east of the map repeats its border columns on the same
    // rows, so it stands as they do. Solved on its own, it joined the fill
    // north of the map and took that summit's level (a cliff
    // band at the plateau's level copied into a slab 13 levels above it,
    // striped where its ground columns kept the plateau's level).
    if (int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0; world.map_box(&mx0, &my0, &mx1, &my1)) {
        for (int i = 0; i < n; ++i) {
            const int wx = x0 + i % w, wy = y0 + i / w;
            if ((wx >= mx0 && wx < mx1) || wy < my0 || wy >= my1 || !world.filler(wx, wy)) continue;
            int sx = wx, sy = wy;
            if (!world.fill_source(&sx, &sy) || sy != wy || !inside(sx, sy) || world.filler(sx, sy)) continue;
            const int j = (sy - y0) * w + (sx - x0);
            if (!s.known[static_cast<std::size_t>(j)]) continue;
            ArtCell& c = cells_[static_cast<std::size_t>(i)];
            const ArtCell keep = c;
            c = cells_[static_cast<std::size_t>(j)];
            c.prop = keep.prop;
            c.tree = keep.tree;
            c.tree_layers = keep.tree_layers;
            c.tree_stem = keep.tree_stem;
        }
    }

    room_ = false;
    trees_.clear();
    if (world.has_walk()) {
        stand_blocked_art(world, s.known, s.outside, tile_roles, tile_forest, tile_rgb,
                          on_plan ? &plan_source.terrain : nullptr);
    }
    if (on_plan) {
        detail::drop_false_trees(s, plan_source, &trees_);
        detail::stand_cliff_trees(s, plan_source, &trees_);
        detail::drop_false_objects(s, plan_source);
        detail::lower_rails(s);
        detail::stand_fences(s, plan_source);
        detail::stand_walls(s, plan_source);
        detail::find_wall_patterns(s, plan_source);
        holes_.clear();
        const PlanMap map = detail::read_plan_map(s, plan_source, &holes_);
        detail::mark_under_tops(s, plan_source, map);
        detail::drop_bridge_objects(s, plan_source, map);
        TerrainPlan plan = plan_art->decode ? plan_art->decode(map, x0, y0) : decode_terrain_plan(map);
        if (plan.cells.empty()) return;
        // A rockslide or nest can hide a whole strip of level ground.
        // Match only the blocked land under it to the exposed foot, leaving
        // the walkable paths, cliff faces and water around it alone.
        for (const PropClear& pc : prop_clears_) {
            const int fx = pc.foot_x - x0, fy = pc.foot_y - y0;
            if (pc.base_x1 < pc.base_x0 || !plan.inside(fx, fy)) continue;
            const PlanCell foot = plan.at(fx, fy);
            if (foot.kind != PlanCell::Kind::Land && foot.kind != PlanCell::Kind::Floor) continue;
            for (int y = std::max(0, fy + pc.base_y0); y <= std::min(h - 1, fy + pc.base_y1); ++y) {
                for (int x = std::max(0, fx + pc.base_x0); x <= std::min(w - 1, fx + pc.base_x1); ++x) {
                    PlanCell& c = plan.cells[plan.index(x, y)];
                    if (c.kind != PlanCell::Kind::Land || c.deck >= 0) continue;
                    c.level = foot.level;
                    c.height = foot.height;
                    c.ramp = false;
                }
            }
        }
        if (plan_source.cliffs) vault_holes(&holes_, &plan);
        if (overlook && plan_source.cliffs) hang_rim(map, spanned_cells(world), &plan);
        edges_ = detail::find_plan_edges(s, *plan_art, map, plan, plan_source.cliffs);
        detail::mark_dry_cells(s, plan_source, map, plan, edges_);
        raise_onto_plan(std::move(plan));
    }

    // Indoors is decided by how much of the area the void encloses, not by any
    // one cluster: measured on the watchlist, rooms and caves carry 0.43-0.95
    // void cells per open ground cell, while a cave mouth on an outdoor map is
    // ~0.01-0.06. A quarter keeps both sides well clear of the line.
    // The edge fill past the map is a copy of its border, not more of the
    // area: it counts on neither side.
    int outside_cells = 0, ground_cells = 0;
    for (int i = 0; i < n; ++i) {
        const bool fill = world.filler(x0 + i % w, y0 + i / w);
        if (!s.outside[i]) {
            if (s.seen[i] && cells_[i].kind == ArtCell::Ground && !fill) ++ground_cells;
            continue;
        }
        if (!fill) ++outside_cells;
        cells_[i] = ArtCell{};
        cells_[i].kind = ArtCell::Ground;
        cells_[i].outside = true;
        // The south cutaway covers walkable floor with black art. TerrainGrid
        // uncovers it at the rim's level, which can be well above the void.
        if (world.has_walk() && world.walk(x0 + i % w, y0 + i / w) == Walk::Open) {
            for (int d = 1; d < kMaxCutaway && i >= d * w; ++d) {
                if (world.walk(x0 + i % w, y0 + i / w - d) != Walk::Open) break;
                const ArtCell& rim = cells_[i - d * w];
                if (rim.outside) continue;
                if (!rim.stood && rim.kind != ArtCell::Unknown) cells_[i].stand = rim.stand;
                break;
            }
        }
    }
    indoors_ = room_ || (outside_cells > 0 && outside_cells * kIndoorGroundPerVoid >= ground_cells);

    std::vector<std::array<int, 4>> seen_rects;
    if (stitched_rects) seen_rects = *stitched_rects;
    overlook_ = overlook && !indoors_;
    if (overlook_) {
        detail::trim_overlook_sides(s);
        detail::flatten_overlook_rock(s);
        int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0;
        if (world.rom_extent(&mx0, &my0, &mx1, &my1) || world.map_box(&mx0, &my0, &mx1, &my1)) {
            seen_rects.push_back({mx0, my0, mx1, my1});
        }
    }
    if (prop_clears && std::any_of(prop_clears->begin(), prop_clears->end(), [](const PropClear& pc) { return pc.enclosed; })) {
        frontier_.assign(static_cast<std::size_t>(w * h), static_cast<std::uint8_t>(kFrontierTiles));
    } else if (!seen_rects.empty()) {
        std::vector<std::uint8_t> frontier_seen = s.seen;
        for (const auto& r : seen_rects) {
            const int rx0 = std::max(0, r[0] - x0);
            const int ry0 = std::max(0, r[1] - y0);
            const int rx1 = std::min(w, r[2] - x0);
            const int ry1 = std::min(h, r[3] - y0);
            for (int y = ry0; y < ry1; ++y) {
                for (int x = rx0; x < rx1; ++x) {
                    frontier_seen[static_cast<std::size_t>(y * w + x)] = 1;
                }
            }
        }
        frontier_ = detail::distance_to_unknown(frontier_seen, w, h, kFrontierTiles);
    } else {
        frontier_ = detail::distance_to_unknown(s.seen, w, h, kFrontierTiles);
    }
    known_ = std::move(s.seen);
    hide_flat_fill_rock(world, s.foot_rock);
    if (env::debug_heights() == 2) {
        std::fputs(debug_grid().c_str(), stderr);
    }
}

std::vector<std::uint8_t> HeightModel::spanned_cells(const WorldMap& world) const {
    std::vector<std::uint8_t> spanned;
    for (int i = 0; i < w_ * h_; ++i) {
        const std::int16_t prop = cells_[static_cast<std::size_t>(i)].prop;
        if (prop < 0 || !prop_clears_[static_cast<std::size_t>(prop)].drop_blocked) continue;
        if (spanned.empty()) spanned.assign(cells_.size(), 0);
        const bool covered = prop_clears_[static_cast<std::size_t>(prop)].replace_surface ||
                             world.walk(x0_ + i % w_, y0_ + i / w_) == Walk::Blocked;
        spanned[static_cast<std::size_t>(i)] = covered ? 2 : 1;
    }
    return spanned;
}

void HeightModel::lay_relief(const std::vector<ReliefBox>& boxes) {
    for (const ReliefBox& b : boxes) {
        for (int wy = b.y0; wy <= b.y1; ++wy) {
            for (int wx = b.x0; wx <= b.x1; ++wx) {
                if (!inside(wx, wy)) continue;
                const auto i = static_cast<std::size_t>((wy - y0_) * w_ + wx - x0_);
                const bool border = b.kind == ReliefBox::Kind::Coping || b.kind == ReliefBox::Kind::Gone;
                if (!known_[i] || (cells_[i].outside && !border)) continue;
                ArtCell c;
                c.prop = cells_[i].prop;
                c.given = true;
                c.lift = c.stand = static_cast<std::int8_t>(b.top);
                c.base = static_cast<std::int8_t>(b.foot);
                if (b.kind == ReliefBox::Kind::Gone) {
                    c.kind = ArtCell::Ground;
                    c.outside = c.gone = true;
                    well_depth_ = std::max(well_depth_, -b.top);
                    c.lift = 0;
                } else if (b.kind == ReliefBox::Kind::Floor || b.kind == ReliefBox::Kind::Coping || b.kind == ReliefBox::Kind::Deck) {
                    c.kind = ArtCell::Ground;
                    c.bare = b.kind == ReliefBox::Kind::Deck;
                    c.base = c.art_base = c.lift;
                    if (b.kind == ReliefBox::Kind::Coping) c.prop = -1;  // the room's, though a prop's box covers it
                } else if (b.kind == ReliefBox::Kind::Lintel) {
                    c.kind = ArtCell::Face;
                    c.stood = c.card = true;
                    c.stand = c.art_base = 0;
                    c.face_bottom = static_cast<std::int16_t>(b.y1 + b.foot);
                } else if (const ArtCell* top = b.kind == ReliefBox::Kind::Wall && inside(wx, b.y0) ? &at(wx, b.y0) : nullptr;
                           top && top->stood && top->kind == ArtCell::Face && top->lift == b.top) {
                    c = *top;  // a wall that stands goes on down to here
                    c.card = false;
                    c.prop = cells_[i].prop;
                    c.base = static_cast<std::int8_t>(b.foot);
                    c.art_base = static_cast<std::int8_t>(std::max(b.foot, b.top - (b.y1 - b.y0 + 1)));
                    c.stand = static_cast<std::int8_t>(b.y1 - wy);
                    c.face_bottom = static_cast<std::int16_t>(b.y1);
                } else if (b.kind == ReliefBox::Kind::Wall) {
                    // A run shorter than the wall shows its upper part: what stands before it hides the rest.
                    c.kind = ArtCell::Face;
                    c.stand = c.base;
                    c.art_base = static_cast<std::int8_t>(std::max(b.foot, b.top - (b.y1 - b.y0 + 1)));
                    c.face_bottom = static_cast<std::int16_t>(b.y1);
                } else {
                    c.kind = ArtCell::Ramp;
                    c.art_base = c.base;
                    c.face_bottom = static_cast<std::int16_t>(b.y1);
                    c.ramp_rows = static_cast<std::int8_t>(b.y1 - b.y0 + 1);
                    c.stair_depth = static_cast<std::int8_t>(std::max(1, b.y1 - b.y0 + 1 - (b.top - b.foot)));
                    c.slope = c.stair_depth > c.lift - c.base;
                }
                cells_[i] = c;
            }
        }
    }
}

void HeightModel::settle_floating_field() {
    const int n = w_ * h_;
    if (known_.size() != static_cast<std::size_t>(n)) return;
    for (int i = 0; i < n; ++i) {
        ArtCell& c = cells_[static_cast<std::size_t>(i)];
        if (!known_[static_cast<std::size_t>(i)] || c.outside) continue;
        const std::int16_t prop = c.prop;
        c = ArtCell{};
        c.kind = ArtCell::Ground;
        c.prop = prop;
        region_[static_cast<std::size_t>(i)] = 0;
    }
    trees_.clear();
    room_ = false;
    indoors_ = false;
}

// Edge fill copies the border band to hide the void, but rock copied there
// at the foot of the map's cliffs lies flat (it carries no drop of its own):
// a cliff's art as a striped floor. It keeps its level, as the
// foot the map's cliffs hang to and walls beside it end at, but is not drawn:
// the faces hang into the void. Rock standing above the lowest floor (a
// summit's top) stays. The map's own outermost line of such rock, the line
// the fill copied, goes with it, and so does fill left as a strip at most
// kSliver cells across between bare cells: alone they are slivers of floor.
void HeightModel::hide_flat_fill_rock(const WorldMap& world, const std::vector<std::uint8_t>& foot_rock) {
    constexpr int kSliver = 2;
    const int n = w_ * h_;
    auto at = [&](int x, int y) { return static_cast<std::size_t>(y * w_ + x); };
    auto fill = [&](int x, int y) {
        return x >= 0 && y >= 0 && x < w_ && y < h_ && world.filler(x0_ + x, y0_ + y);
    };
    int lowest = INT_MAX;
    for (int i = 0; i < n; ++i) {
        const ArtCell& c = cells_[static_cast<std::size_t>(i)];
        if (known_[static_cast<std::size_t>(i)] && c.kind == ArtCell::Ground && !c.outside) {
            lowest = std::min(lowest, static_cast<int>(c.lift));
        }
    }
    if (lowest == INT_MAX) return;
    auto flat_rock = [&](std::size_t i) {
        const ArtCell& c = cells_[i];
        return known_[i] && c.kind == ArtCell::Deco && !c.flat_ground && c.prop < 0 && c.tree < 0 &&
               c.lift <= lowest;
    };
    // Flat rock goes only where it joins the foot rock: elsewhere (a forest's
    // dark floor, an island's shore) the fill's rock is the scene's own ground
    // and hiding it opens sky holes.
    std::vector<std::uint8_t> bare(static_cast<std::size_t>(n), 0);
    std::vector<int> open;
    for (int y = 0; y < h_; ++y) {
        for (int x = 0; x < w_; ++x) {
            const auto i = at(x, y);
            if (fill(x, y) && known_[i] && foot_rock[i]) {
                bare[i] = 1;
                open.push_back(static_cast<int>(i));
            }
        }
    }
    if (open.empty()) return;
    while (!open.empty()) {
        const int i = open.back();
        open.pop_back();
        const int x = i % w_, y = i / w_;
        for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
            if (!fill(x + dx, y + dy)) continue;
            const auto k = at(x + dx, y + dy);
            if (bare[k] || !flat_rock(k)) continue;
            bare[k] = 1;
            open.push_back(static_cast<int>(k));
        }
    }
    auto is_bare = [&](int x, int y) {
        return x >= 0 && y >= 0 && x < w_ && y < h_ && bare[at(x, y)] != 0;
    };
    if (int mx0 = 0, my0 = 0, mx1 = 0, my1 = 0; world.map_box(&mx0, &my0, &mx1, &my1)) {
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const int wx = x0_ + x, wy = y0_ + y;
                if (fill(x, y) || !flat_rock(at(x, y))) continue;
                const int ox = wx == mx0 ? -1 : (wx == mx1 - 1 ? 1 : 0);
                const int oy = wy == my0 ? -1 : (wy == my1 - 1 ? 1 : 0);
                if ((ox != 0 && is_bare(x + ox, y)) || (oy != 0 && is_bare(x, y + oy))) bare[at(x, y)] = 2;
            }
        }
    }
    std::vector<std::uint8_t> sliver(static_cast<std::size_t>(n), 0);
    for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{0, 1}}) {
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                // Runs of drawn fill along (dx, dy), starting at a bare cell's
                // neighbour and ending at the next bare cell.
                if (!is_bare(x - dx, y - dy) || is_bare(x, y) || !fill(x, y)) continue;
                int len = 0;
                while (len <= kSliver && fill(x + dx * len, y + dy * len) && !is_bare(x + dx * len, y + dy * len)) ++len;
                if (len > kSliver || !is_bare(x + dx * len, y + dy * len)) continue;
                for (int k = 0; k < len; ++k) sliver[at(x + dx * k, y + dy * k)] = 1;
            }
        }
    }
    for (int i = 0; i < n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        if (bare[k] || sliver[k]) cells_[k].bare = true;
    }
}

std::string HeightModel::debug_grid() const {
    std::string out;
    const int w = w_, h = h_;
    if (known_.size() != static_cast<std::size_t>(w * h)) return out;
    int min_x = w, max_x = -1, min_y = h, max_y = -1;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (!known_[y * w + x]) continue;
            min_x = std::min(min_x, x); max_x = std::max(max_x, x);
            min_y = std::min(min_y, y); max_y = std::max(max_y, y);
        }
    }
    char line[64];
    std::snprintf(line, sizeof(line), "base %d, columns from x=%d\n", base_, x0_ + min_x);
    out += line;
    for (int y = min_y; y <= max_y; ++y) {
        std::snprintf(line, sizeof(line), "%4d ", y0_ + y);
        out += line;
        for (int x = min_x; x <= max_x; ++x) {
            const int i = y * w + x;
            const ArtCell& c = cells_[i];
            char k = ' ';
            if (known_[i] && planned() && !c.stood) {
                constexpr char kKinds[] = {'|', 'a', 'g', '~', 'R'};  // PlanCell::Kind
                const PlanCell& p = plan_.cells[static_cast<std::size_t>(i)];
                k = p.deck >= 0 ? '#' : p.ramp ? '/' : p.crest ? 'C' : kKinds[static_cast<int>(p.kind)];
            } else if (known_[i]) {
                if (c.outside) k = '.';
                else if (c.bare) k = '_';
                else if (c.void_side) k = '|';
                else if (c.kind == ArtCell::Ground) k = static_cast<char>('a' + region_[i] % 26);
                else if (c.kind == ArtCell::Deco) k = '=';
                else if (c.kind == ArtCell::Face) k = 'F';
                else if (c.kind == ArtCell::Ramp) k = '/';
            }
            out += k;
            out += "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"[std::clamp(static_cast<int>(c.lift), 0, 61)];
        }
        out += '\n';
    }
    return out;
}

bool HeightModel::save_memory(const std::string& path) const {
    std::FILE* f = open_file(path, "wb");
    if (!f) return false;
    const std::uint64_t count = memory_.size();
    bool ok = std::fwrite("L2HM", 1, 4, f) == 4 && std::fwrite(&count, sizeof(count), 1, f) == 1;
    for (const auto& [key, level] : memory_) {
        ok = ok && std::fwrite(&key, sizeof(key), 1, f) == 1 &&
             std::fwrite(&level, sizeof(level), 1, f) == 1;
    }
    std::fclose(f);
    return ok;
}

bool HeightModel::load_memory(const std::string& path, std::uint64_t area) {
    std::FILE* f = open_file(path, "rb");
    if (!f) return false;
    char magic[4] = {};
    std::uint64_t count = 0;
    bool ok = std::fread(magic, 1, 4, f) == 4 && std::equal(magic, magic + 4, "L2HM") &&
              std::fread(&count, sizeof(count), 1, f) == 1;
    memory_.clear();
    for (std::uint64_t i = 0; ok && i < count; ++i) {
        std::int64_t key = 0;
        std::int16_t level = 0;
        ok = std::fread(&key, sizeof(key), 1, f) == 1 && std::fread(&level, sizeof(level), 1, f) == 1;
        if (ok) memory_[key] = level;
    }
    std::fclose(f);
    memory_area_ = area;
    return ok;
}

int HeightModel::stand_lift(int wx, int wy) const {
    if (!inside(wx, wy)) return 0;
    const ArtCell& cell = at(wx, wy);
    return cell.kind == ArtCell::Unknown ? 0 : cell.stand;
}

std::optional<float> HeightModel::way_into_cave(int tx, int ty) const {
    constexpr int kFar = 4;  // rows: the game takes him out of sight there
    const auto at_mouth = std::find_if(holes_.begin(), holes_.end(), [&](const PlanHole& h) {
        return h.cave && tx - x0_ >= h.x0 && tx - x0_ <= h.x1 && ty - y0_ < h.top && ty - y0_ >= h.top - kFar;
    });
    if (at_mouth == holes_.end()) return std::nullopt;
    const PlanCell mouth = plan_at(tx, at_mouth->top + y0_), here = plan_at(tx, ty);
    if (!mouth.vault || here.kind == PlanCell::Kind::Floor) return std::nullopt;
    return mouth.under;
}

StandPoint HeightModel::actor_stand_point(float px, float py) const {
    const int tx = static_cast<int>(std::floor(px / 8.0f));
    const int ty = static_cast<int>(std::floor((py - 1.0f) / 8.0f));
    if (const std::optional<float> under = way_into_cave(tx, ty)) return {(*under + static_cast<float>(base_)) * 8.0f, py};
    if (inside(tx, ty)) {
        const ArtCell& cell = at(tx, ty);
        if (cell.kind == ArtCell::Face && !cell.stood && cell.stand == cell.lift &&
            cell.lift > cell.base) {
            // The face is a vertical wall at z_wall: its top edge projects to
            // screen row z_wall - top, its foot to z_wall - base. Feet drawn
            // below the middle of that span (a door set in the cliff) would
            // float in front of the wall at the top level.
            const float foot = static_cast<float>(cell.base + base_) * 8.0f;
            const float top = static_cast<float>(cell.lift + base_) * 8.0f;
            const float z_wall = static_cast<float>(cell.face_bottom + 1) * 8.0f + foot;
            if (py > z_wall - (top + foot) * 0.5f) return {foot, z_wall};
            // Feet drawn on the face's upper rows (it rose into rows the
            // walker may enter) stand on its top, not in the air south of
            // its plane (16 px in front of the rim).
            const StandPoint p = stand_point(px, py);
            if (p.y >= top && p.z > z_wall - 1.0f) return {p.y, z_wall - 1.0f};
            return p;
        }
    }
    return stand_point(px, py);
}

std::optional<float> HeightModel::ground_on_plan(int wx, int wy, float across, float down) const {
    struct Cell {
        bool ground = false, past = false, slopes = false;
        int level = 0;
        float height = 0.0f;
    };
    const auto cell = [&](int x, int y) {
        const PlanCell p = plan_at(x, y);
        // Sculpted ground, a kerb say, keeps its own height; a shore slopes into the water.
        const bool lies = p.kind == PlanCell::Kind::Water ? !at(x, y).stood && at(x, y).prop < 0 : p.ramp || !top_edge(x, y);
        if ((p.kind == PlanCell::Kind::Floor || p.kind == PlanCell::Kind::Land || p.kind == PlanCell::Kind::Water) && p.deck < 0) {
            return lies ? Cell{true, false, p.ramp, p.level, p.ramp ? p.height : static_cast<float>(p.level)} : Cell{};
        }
        const float past = ground_past(x, y);
        return past != PlanBorder::kNone ? Cell{true, true, true, 0, past} : Cell{};
    };
    const auto goes_on = [](const Cell& a, const Cell& b) {
        if (!a.ground || !b.ground) return false;
        if (a.past || b.past) return PlanBorder::slopes(a.height, b.height);
        return std::abs(a.level - b.level) <= 1 || std::abs(a.height - b.height) < 1.5f;
    };
    if (!planned() || !inside(wx, wy) || at(wx, wy).stood || plan_at(wx, wy).kind == PlanCell::Kind::Water) return std::nullopt;
    if (const PlanCell way = plan_at(wx, wy); way.vault) {  // under an arch, which may climb: floor_of in TerrainSlopes.cpp
        const PlanCell next = plan_at(wx, down < 0.5f ? wy - 1 : wy + 1);
        const bool ground = next.kind == PlanCell::Kind::Floor || next.kind == PlanCell::Kind::Land;
        const float there = next.vault ? next.under : ground ? next.height : way.under;
        return way.under + (there - way.under) * std::abs(down - 0.5f);
    }
    const Cell self = cell(wx, wy);
    if (!self.ground || self.past) return std::nullopt;
    // Each corner lies at the mean of the cells round it that this one goes on to.
    const auto corner = [&](int dx, int dy) {
        const std::array<Cell, 4> round{self, cell(wx + dx, wy), cell(wx, wy + dy), cell(wx + dx, wy + dy)};
        std::array<bool, 4> joined{true, goes_on(self, round[1]), goes_on(self, round[2]), false};
        joined[3] = (joined[1] && goes_on(round[1], round[3])) || (joined[2] && goes_on(round[2], round[3]));
        joined[1] = joined[1] || (joined[3] && goes_on(round[3], round[1]));
        joined[2] = joined[2] || (joined[3] && goes_on(round[3], round[2]));
        float sum = 0.0f, count = 0.0f;
        bool slopes = false;
        for (std::size_t k = 0; k < round.size(); ++k) {
            if (!joined[k]) continue;
            sum += round[k].height;
            count += 1.0f;
            slopes = slopes || round[k].slopes;
        }
        return slopes ? sum / count : self.height;
    };
    const float north = corner(-1, -1) * (1.0f - across) + corner(1, -1) * across;
    const float south = corner(-1, 1) * (1.0f - across) + corner(1, 1) * across;
    return north * (1.0f - down) + south * down;
}

StandPoint HeightModel::stand_point(float px, float py) const {
    const int tx = static_cast<int>(std::floor(px / 8.0f));
    const int ty = static_cast<int>(std::floor((py - 1.0f) / 8.0f));
    if (const std::optional<float> ground = ground_on_plan(tx, ty, px / 8.0f - static_cast<float>(tx), (py - 1.0f) / 8.0f - static_cast<float>(ty))) {
        return {(*ground + static_cast<float>(base_)) * 8.0f, py};
    }
    if (inside(tx, ty)) {
        const ArtCell& cell = at(tx, ty);
        if (cell.kind == ArtCell::Ramp && !cell.stood) {
            const float lower = cell.base, climb = static_cast<float>(cell.lift - cell.base);
            const float depth = cell.stair_depth > 0 ? static_cast<float>(cell.stair_depth) : climb;
            const float slope = depth > 0.0f ? climb / depth : 1.0f;
            const float foot_z = static_cast<float>(cell.face_bottom + 1) + lower;
            const float z = std::clamp((py / 8.0f + lower + slope * foot_z) / (1.0f + slope),
                                       foot_z - depth, foot_z);
            if (cell.slope) {
                const float rise =
                    depth > 0.0f ? std::clamp((foot_z - z) * climb / depth, 0.0f, climb) : 0.0f;
                return {(lower + rise + base_) * 8.0f, (z + base_) * 8.0f};
            }
            const float step = std::clamp(std::ceil(foot_z - z), 0.0f, depth);
            const float rise = depth > 0.0f ? std::ceil(step * climb / depth - 1e-4f) : 0.0f;
            return {(lower + rise + base_) * 8.0f, (z + base_) * 8.0f};
        }
        if ((cell.kind == ArtCell::Ground || cell.kind == ArtCell::Deco) && !cell.stood &&
            !cell.outside && cell.prop < 0) {
            const int H = cell.stand;
            auto smooth_cell = [&](int wx, int wy) -> const ArtCell* {
                if (!inside(wx, wy)) return nullptr;
                const ArtCell& c = at(wx, wy);
                if ((c.kind != ArtCell::Ground && c.kind != ArtCell::Deco) || c.stood ||
                    c.outside || c.prop >= 0) {
                    return nullptr;
                }
                return &c;
            };
            bool near_slope = cell.slope;
            for (int dy = -1; dy <= 1 && !near_slope; ++dy) {
                for (int dx = -1; dx <= 1 && !near_slope; ++dx) {
                    if (const ArtCell* nb = smooth_cell(tx + dx, ty + dy)) {
                        if (nb->slope && std::abs(nb->stand - H) <= 1) near_slope = true;
                    }
                }
            }
            if (near_slope) {
                auto corner_h = [&](int ox, int oy) -> float {
                    int sum = H, count = 1;
                    bool has_slope = cell.slope;
                    const int dx[3] = {ox, 0, ox};
                    const int dy[3] = {0, oy, oy};
                    const ArtCell* nb[3] = {smooth_cell(tx + dx[0], ty + dy[0]),
                                            smooth_cell(tx + dx[1], ty + dy[1]),
                                            smooth_cell(tx + dx[2], ty + dy[2])};
                    const bool ok0 = nb[0] && std::abs(nb[0]->stand - H) <= 1;
                    const bool ok1 = nb[1] && std::abs(nb[1]->stand - H) <= 1;
                    if (ok0) {
                        sum += nb[0]->stand;
                        ++count;
                        has_slope = has_slope || nb[0]->slope;
                    }
                    if (ok1) {
                        sum += nb[1]->stand;
                        ++count;
                        has_slope = has_slope || nb[1]->slope;
                    }
                    if (nb[2] && std::abs(nb[2]->stand - H) <= 1 &&
                        ((ok0 && std::abs(nb[2]->stand - nb[0]->stand) <= 1) ||
                         (ok1 && std::abs(nb[2]->stand - nb[1]->stand) <= 1))) {
                        sum += nb[2]->stand;
                        ++count;
                        has_slope = has_slope || nb[2]->slope;
                    }
                    return has_slope ? static_cast<float>(sum) / static_cast<float>(count)
                                     : static_cast<float>(H);
                };
                const float h_nw = corner_h(-1, -1), h_ne = corner_h(1, -1);
                const float h_sw = corner_h(-1, 1), h_se = corner_h(1, 1);
                const float fx = std::clamp(px / 8.0f - static_cast<float>(tx), 0.0f, 1.0f);
                const float fy = std::clamp((py - 1.0f) / 8.0f - static_cast<float>(ty), 0.0f, 1.0f);
                const float top = h_nw + (h_ne - h_nw) * fx;
                const float bot = h_sw + (h_se - h_sw) * fx;
                const float h_interp = top + (bot - top) * fy;
                const float lift = (h_interp + static_cast<float>(base_)) * 8.0f;
                return {lift, planned() ? py : py + lift};
            }
        }
    }
    const float lift = static_cast<float>(stand_lift(tx, ty) + base_) * 8.0f;
    return {lift, planned() ? py : py + lift};
}

}  // namespace log2v
