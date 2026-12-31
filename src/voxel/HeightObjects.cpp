// Step 5c of HeightModel::solve(): objects, roofs, rooms, and furniture stood
// up from the game's walk map. Tree detection lives in HeightTrees.cpp.
#include "voxel/HeightModel.h"

#include <algorithm>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "core/Env.h"
#include "voxel/HeightObjectsInternal.h"
#include "voxel/HeightSolve.h"
#include "voxel/TileColour.h"

namespace log2v {
namespace {

using detail::ObjectsState;
using detail::ObjInfo;
using detail::ObjRun;

constexpr std::uint8_t kFree = 0, kTerrain = 1, kBeside = 2;

struct RoofColumn {
    int face_top = 0, lower = 0, climb = 0, odd = 0;
};

// `terrain` (optional): what a planned map holds as ground, cliff or water
// (detail::PlanSource), which stops the walker and is no object.
void scan_cell_art(ObjectsState& s, const std::vector<std::uint8_t>* terrain) {
    const int w = s.w, h = s.h;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const int i = y * w + x;
            if (!s.known[i]) continue;
            const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
            if (!c) continue;
            if (s.cells[i].prop >= 0) {
                if (c->entry[s.ground] != 0) {
                    s.art[i] = static_cast<std::uint16_t>(1 + ((s.ground << 10) | (c->entry[s.ground] & 0x3FF)));
                }
                const Walk walk = s.world.walk(s.x0 + x, s.y0 + y);
                s.open[i] = walk == Walk::Open ? 1 : 0;
                if (s.open[i]) {
                    ++s.open_cells;
                    if (c->entry[s.ground] == 0) ++s.off_ground;
                }
                continue;
            }
            bool in_ground_water = false;
            bool any_under_overlay = false, all_under_clear = true;
            const bool wall_cleared =
                in_prop_clear_wall(s.prop_clears, s.x0 + x, s.y0 + y) || s.cells[i].prop_overlay_clear;
            for (int bg = 0; bg < 4; ++bg) {
                if (!s.world.world_layer(bg) || c->entry[bg] == 0) continue;
                if (s.world.light_layer(bg)) {
                    if (s.world.ground_light_layer(bg)) in_ground_water = true;
                    continue;
                }
                if (wall_cleared && bg != s.ground && !s.world.behind_ground(bg)) continue;
                if (s.cells[i].overhang >= 0 && s.world.over_layer(bg)) continue;
                const int t = c->entry[bg] & 0x3FF;
                const bool front_overlay = bg != s.ground && !s.world.behind_ground(bg);
                const bool is_ground_role =
                    s.tile_roles && s.tile_roles[t] == static_cast<std::uint8_t>(TileRole::Ground);
                // Under-walker tiles marked role=ground (e.g. path pebbles, grass decals on BG2)
                // stay flat ground rather than standing as walls or overhanging canopies.
                if (front_overlay && !s.world.over_layer(bg) && is_ground_role) {
                    if (c->entry[s.ground] == 0 && !s.art[i]) {
                        s.art[i] = static_cast<std::uint16_t>(1 + ((bg << 10) | t));
                    }
                    continue;
                }
                if (!s.art[i]) s.art[i] = static_cast<std::uint16_t>(1 + ((bg << 10) | t));
                if (front_overlay) s.overlay[i] = 1;
                if (s.world.over_layer(bg)) {
                    s.over_walker[i] = 1;
                    if (s.tile_forest && (s.tile_forest[t] & HeightModel::kForestCanopy) != 0) {
                        s.forest_canopy[i] = 1;
                    }
                } else {
                    const bool is_wall_role =
                        s.tile_roles && s.tile_roles[t] == static_cast<std::uint8_t>(TileRole::Wall);
                    if (is_wall_role) s.cliff_wall[i] = 1;
                    if (front_overlay) {
                        any_under_overlay = true;
                        if (is_wall_role || !s.tile_forest ||
                            (s.tile_forest[t] &
                             (HeightModel::kForestClear | HeightModel::kForestCanopy)) == 0) {
                            all_under_clear = false;
                        }
                    }
                }
            }
            if (s.tile_forest) {
                const int gt = c->entry[s.ground] & 0x3FF;
                if (!s.overlay[i] && c->entry[s.ground] != 0 &&
                    (s.tile_forest[gt] & HeightModel::kForestCanopy) != 0) {
                    s.forest_canopy[i] = 1;
                }
                if ((!s.overlay[i] && c->entry[s.ground] != 0 &&
                     (s.tile_forest[gt] & HeightModel::kForestClear) != 0) ||
                    (!s.over_walker[i] && any_under_overlay && all_under_clear)) {
                    s.forest_clear[i] = 1;
                }
            }
            const Walk walk = s.world.walk(s.x0 + x, s.y0 + y);
            s.open[i] = walk == Walk::Open ? 1 : 0;
            s.blocked[i] = (walk == Walk::Blocked && !(in_ground_water && !s.over_walker[i]) &&
                            !(terrain && (*terrain)[static_cast<std::size_t>(i)])) ? 1 : 0;
            if (terrain) {
                s.land[static_cast<std::size_t>(i)] = (*terrain)[static_cast<std::size_t>(i)] == detail::kLand;
                // Where he crosses a road or a floor on a layer of its own,
                // that is the ground. Only art over him is something's top.
                if (s.open[i] && !s.over_walker[i]) s.overlay[i] = 0;
            }
            if (s.open[i]) {
                ++s.open_cells;
                if (c->entry[s.ground] == 0) ++s.off_ground;
            }
        }
    }
    if (env::debug_heights() == 4) {
        std::fprintf(stderr, "[heights] walk grid from (%d,%d)\n", s.x0, s.y0);
        for (int y = 0; y < h; ++y) {
            std::string line;
            for (int x = 0; x < w; ++x) {
                const int i = y * w + x;
                if (!s.known[i]) line += ' ';
                else if (s.over_walker[i]) line += s.open[i] ? ';' : '@';
                else line += s.open[i] ? (s.overlay[i] ? ',' : '.') : (s.overlay[i] ? '#' : 'g');
            }
            if (line.find_first_not_of(' ') != std::string::npos) {
                std::fprintf(stderr, "%5d %s\n", s.y0 + y, line.c_str());
            }
        }
    }
}

bool lit_threshold(const ObjectsState& s, int i) {
    if (!s.tile_rgb || !s.overlay[i] || s.over_walker[i] || !s.art[i]) return false;
    const auto rgb = s.tile_rgb[(s.art[i] - 1) & 0x3FFu];
    return tile_opacity(rgb) == 64 && ((rgb >> 16) & 255) + ((rgb >> 8) & 255) + (rgb & 255) >= 3 * 170;
}

// A lit cave mouth can have an isolated walkable threshold and a short
// blocked apron between it and the main floor. Standing that apron as an
// object tears the light into a wall, eaves and a pair of posts.
void find_lit_exits(ObjectsState& s) {
    if (!s.world.void_framed() || !s.tile_rgb || s.room) return;
    const int w = s.w;
    for (int i = w; i < s.n - w; ++i) {
        if (!s.open[i] || !lit_threshold(s, i) || !s.blocked[i - w] || !lit_threshold(s, i - w)) continue;
        int j = i;
        while (j < s.n && s.open[j] && s.overlay[j]) j += w;
        int end = j;
        while (end < s.n && s.blocked[end] && !s.over_walker[end] &&
               !s.cliff_wall[end] && end - j < 4 * w) end += w;
        if (end > j && end < s.n && s.open[end] && j - i <= 3 * w) {
            for (int k = i - w; k < end; k += w) s.cells[k].lit_exit = true;
            for (; j < end; j += w) s.blocked[j] = 0;
        }
    }
}

void build_blocked_masses(const ObjectsState& s, std::vector<int>* comp_out,
                          std::vector<std::uint8_t>* comp_terrain_out,
                          std::vector<std::uint8_t>* rim_out) {
    constexpr int kTerrainReach = 8;
    const int w = s.w, h = s.h, n = s.n;
    auto& comp = *comp_out;
    auto& comp_terrain = *comp_terrain_out;
    auto& rim = *rim_out;
    comp.assign(static_cast<std::size_t>(n), -1);
    rim.assign(static_cast<std::size_t>(n), 0);
    std::vector<int> stack, members, ring;
    std::vector<int> reach(static_cast<std::size_t>(n), -1);
    for (int i = 0; i < n; ++i) {
        if (!s.known[i] || !s.blocked[i] || comp[i] >= 0 || s.cells[i].tree >= 0) continue;
        const int id = static_cast<int>(comp_terrain.size());
        comp[i] = id;
        if (!s.flat(i)) {
            comp_terrain.push_back(kTerrain);
            rim[i] = 1;
            continue;
        }
        const int level = s.cells[i].lift;
        bool beside = false;
        members.clear();
        ring.clear();
        stack.push_back(i);
        while (!stack.empty()) {
            const int j = stack.back();
            stack.pop_back();
            members.push_back(j);
            const int x = j % w, y = j / w;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            bool touches = false;
            for (int d = 0; d < 4; ++d) {
                const int px = next[d][0], py = next[d][1];
                if (px < 0 || py < 0 || px >= w || py >= h) continue;
                const int k = py * w + px;
                if (!s.known[k]) continue;
                const bool same = s.flat(k) && s.cells[k].lift == level;
                if (!same) {
                    const ArtCell& o = s.cells[k];
                    const int foot = o.kind == ArtCell::Face ? o.base : o.lift;
                    if (!s.blocked[k] || d >= 2 || o.kind == ArtCell::Ramp || foot < level) {
                        touches = true;
                    } else if (!o.side_flank || o.lift != level) {
                        // Folded rock at the same level still belongs to this
                        // floor, so only other flanks can rule out a ridge.
                        beside = true;
                    }
                    continue;
                }
                if (!s.blocked[k] || comp[k] >= 0 || s.cells[k].tree >= 0) continue;
                comp[k] = id;
                stack.push_back(k);
            }
            if (touches) ring.push_back(j);
        }
        for (const int j : ring) {
            reach[j] = 0;
            rim[j] = 1;
        }
        for (std::size_t q = 0; q < ring.size(); ++q) {
            const int j = ring[q];
            if (reach[j] >= kTerrainReach) continue;
            const int x = j % w, y = j / w;
            const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
            for (const auto& p : next) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
                const int k = p[1] * w + p[0];
                // A role=wall band does not carry the terrain's top: past the cells
                // touching the face it is a ridge of its own standing on the floor
                // (a crag band running on from a pocket's cliff end).
                if (comp[k] != id || reach[k] >= 0 || s.cliff_wall[k]) continue;
                reach[k] = reach[j] + 1;
                rim[k] = 1;
                ring.push_back(k);
            }
        }
        for (const int j : members) reach[j] = -1;
        comp_terrain.push_back(beside ? kBeside : kFree);
    }
}

std::vector<std::uint8_t> find_reached_props(const ObjectsState& s) {
    // A prop is furniture in front of the art behind it only where the walker
    // can come up to it. Outdoors, a bush out in the blocked land below a
    // plateau has no wall behind it: the plain ground north of
    // it stood as a dark slab.
    std::vector<std::uint8_t> reached(s.prop_clears.size(), s.room ? 1 : 0);
    if (s.room) return reached;
    const int w = s.w, h = s.h;
    for (std::size_t p = 0; p < s.prop_clears.size(); ++p) {
        const PropClear& pc = s.prop_clears[p];
        const int ax0 = std::max(0, pc.x0 - s.x0 - 1), ax1 = std::min(w - 1, pc.x1 - s.x0 + 1);
        const int ay0 = std::max(0, pc.y0 - s.y0 - 1), ay1 = std::min(h - 1, pc.y1 - s.y0 + 1);
        for (int y = ay0; y <= ay1 && !reached[p]; ++y) {
            for (int x = ax0; x <= ax1; ++x) {
                if (s.open[y * w + x]) {
                    reached[p] = 1;
                    break;
                }
            }
        }
    }
    return reached;
}

bool is_canopy_wall_foot(const ObjectsState& s, const std::vector<std::uint8_t>& rim,
                         int x, int y_open) {
    const int w = s.w, h = s.h, i = y_open * w + x;
    if (!s.tile_forest || !s.flat(i) || !s.forest_canopy[i] || s.cliff_wall[i] ||
        !s.cliff_wall[i - w] || !s.blocked[i - w] || !s.flat(i - w) ||
        s.cells[i - w].lift != s.cells[i].lift || rim[i - w]) {
        return false;
    }
    const int fl = s.cells[i].lift;
    for (int k = y_open; k < h; ++k) {
        const int kj = k * w + x;
        if (!s.known[kj] || !s.flat(kj) || s.cells[kj].lift != fl || s.open[kj]) break;
        if (s.cliff_wall[kj]) return false;
    }
    return true;
}

int measure_run_overhang(const ObjectsState& s, const std::vector<int>& comp,
                         int x, int top_solid, int y, int floor) {
    const int w = s.w;
    int over = 0;
    if (!s.room) {
        const int my_comp = comp[top_solid * w + x];
        const int depth = y - top_solid;
        int blocked_over = 0;
        for (int rr = top_solid - 1; rr >= 0 && over < HeightModel::kMaxLift - floor; --rr) {
            const int j = rr * w + x;
            if (!s.known[j] || !s.overlay[j] || !s.flat(j) || s.cells[j].lift != floor ||
                s.cells[j].tree >= 0) {
                break;
            }
            if (s.open[j] && blocked_over == 0) {
                // An indoor open cell bordered by room-outside void on its left
                // or right is a vertical alcove side rim (e.g. a stair alcove
                // wall trim), never an overhang belonging to a run south of it.
                const bool side_rim =
                    (x > 0 && s.outside[rr * w + (x - 1)]) ||
                    (x + 1 < w && s.outside[rr * w + (x + 1)]);
                if (side_rim) break;
                ++over;
                continue;
            }
            // A free-standing post/object standing in front of a wall
            // behind open floor projects its upper over-walker shaft
            // onto the wall's lower rows; stop below the wall's rim.
            if (over > 0 && blocked_over < depth && s.blocked[j] && comp[j] != my_comp &&
                !s.outside[j] && s.over_walker[j] && !s.forest_canopy[j] &&
                rr > 0 && s.blocked[(rr - 1) * w + x] && !s.outside[(rr - 1) * w + x]) {
                ++over;
                ++blocked_over;
                continue;
            }
            break;
        }
    }
    // Forest crowns over the run are trees (their own rule), not its
    // top. A crown drawn right over the run hides whatever top it has:
    // counted, a rock under a pine crown stood as a panel as tall as the
    // crown plus a flower beyond it, wearing the crown.
    while (over > 0 && s.forest_canopy[(top_solid - over) * w + x]) --over;
    if (over > 0 && s.forest_canopy[(top_solid - 1) * w + x]) over = 0;
    return over;
}

// Indoors, when a foreground piece (e.g. a floor-standing vase in 4/49)
// sits 2+ blocked floor-art rows in front of a curved room wall, the
// two-floor-row break ends the foreground run without ever reaching
// the room wall behind it. Continue past the floor gap so that wall stands.
void append_wall_behind_floor_gap(const ObjectsState& s, const std::vector<int>& comp,
                                  const std::vector<std::uint8_t>& rim, bool has_rom, int rom_y0,
                                  int x, int r, int floor, std::vector<ObjRun>* col_runs) {
    const int w = s.w;
    int wy = r;
    while (wy >= 0 && r - wy < 4) {
        const int jj = wy * w + x;
        if (!s.known[jj] || !s.blocked[jj] || s.art[jj] == 0 || !s.flat(jj) ||
            s.cells[jj].lift != floor || s.cells[jj].tree >= 0 || rim[jj] ||
            s.world.filler(s.x0 + x, s.y0 + wy)) {
            break;
        }
        if (!s.floor_art[s.art[jj]]) break;
        --wy;
    }
    if (wy < 0 || r - wy >= 4) return;
    const int jj = wy * w + x;
    if (!s.known[jj] || !s.blocked[jj] || s.art[jj] == 0 || s.floor_art[s.art[jj]] ||
        !s.flat(jj) || s.cells[jj].lift != floor || s.cells[jj].tree >= 0 || rim[jj] ||
        s.world.filler(s.x0 + x, s.y0 + wy)) {
        return;
    }
    int wt = -1, wlayer = -1, wown = -1;
    bool wfb = false;
    int wr = wy;
    for (; wr >= 0 && wy + 1 - wr <= HeightModel::kMaxRunRows; --wr) {
        const int kj = wr * w + x;
        if (!s.known[kj] || !s.blocked[kj] || s.art[kj] == 0 || !s.flat(kj) ||
            s.cells[kj].lift != floor || s.cells[kj].tree >= 0 || rim[kj] ||
            s.world.filler(s.x0 + x, s.y0 + wr)) {
            break;
        }
        const bool is_fl = s.floor_art[s.art[kj]] != 0;
        if (is_fl && wfb) break;
        if (!is_fl) {
            if (wlayer < 0) wlayer = s.overlay[kj];
            if (wlayer > 0 && s.overlay[kj] == wlayer && (wown < 0 || wown == wt)) {
                wown = wr;
            }
            wt = wr;
        }
        wfb = is_fl;
    }
    if (wt >= 0 && wy - wt + 1 >= 4) {
        const bool w_open_top =
            wr == wt - 1 && wr >= 0 && !(has_rom && s.y0 + wr < rom_y0) &&
            ((wy + 1 - wr > HeightModel::kMaxRunRows && s.known[wr * w + x] &&
              s.blocked[wr * w + x] && s.art[wr * w + x] != 0) ||
             (!s.room && !s.known[wr * w + x] && !s.outside[wr * w + x]));
        col_runs->push_back({wt, wy, floor, 0, comp[wt * w + x], w_open_top, wown, false});
    }
}

void collect_column_runs(const ObjectsState& s, const std::vector<int>& comp,
                         const std::vector<std::uint8_t>& rim,
                         std::vector<std::vector<ObjRun>>* runs_out) {
    constexpr int kHiddenBlocker = 4;
    const int w = s.w, h = s.h;
    int rom_x0 = 0, rom_y0 = 0, rom_x1 = 0, rom_y1 = 0;
    const bool has_rom = s.world.rom_extent(&rom_x0, &rom_y0, &rom_x1, &rom_y1);
    auto& runs = *runs_out;
    runs.assign(static_cast<std::size_t>(w), {});
    const std::vector<std::uint8_t> prop_reached = find_reached_props(s);
    auto prop_floor = [&](int i) {
        const int p = s.cells[i].prop;
        return p >= 0 && static_cast<std::size_t>(p) < prop_reached.size() && prop_reached[p] != 0;
    };
    for (int x = 0; x < w; ++x) {
        for (int y_open = 1; y_open < h; ++y_open) {
            const int i = y_open * w + x;
            const bool floor_here = s.open[i] != 0 || prop_floor(i);
            const bool floor_above = s.open[i - w] != 0 || prop_floor(i - w);
            const bool canopy_wall_foot =
                !floor_here && !floor_above && is_canopy_wall_foot(s, rim, x, y_open);
            // A wall standing on the ROM map's last rows (West
            // City's south wall) has no floor south of it: the row past the
            // map is its foot. It stands only if its top is drawn over
            // walkable ground north of it (`over` below), as a wall is.
            // A void-framed cave's last rows are its floor's rim over the
            // drop (the lip art drawn over the walker there stood
            // as 1-3 level blocks): only an open map's edge is a wall.
            const bool south_edge_foot =
                has_rom && !s.world.void_framed() && !floor_here && !floor_above && !canopy_wall_foot &&
                s.y0 + y_open == rom_y1 && s.x0 + x >= rom_x0 && s.x0 + x < rom_x1 &&
                s.known[i - w] && s.blocked[i - w] && s.flat(i - w) && s.cells[i - w].tree < 0 &&
                !rim[i - w];
            if ((!floor_here && !canopy_wall_foot && !south_edge_foot) || (!south_edge_foot && !s.flat(i)) ||
                floor_above) {
                continue;
            }
            const int floor = south_edge_foot ? s.cells[i - w].lift : s.cells[i].lift;
            int y = y_open;
            if (!canopy_wall_foot && !south_edge_foot) {
                const bool indoors_hint =
                    std::find(s.outside.begin(), s.outside.end(), 1) != s.outside.end();
                // Art the pack declares wall behind a prop (clear_wall) is
                // wall even where the same tile is drawn on walkable floor.
                auto hidden = [&](int j) {
                    if (s.level_ground && s.land[static_cast<std::size_t>(j)]) return true;
                    return s.known[j] && s.blocked[j] && !s.overlay[j] && s.art[j] != 0 &&
                           s.floor_art[s.art[j]] && s.flat(j) && s.cells[j].lift == floor && !rim[j] &&
                           !in_prop_clear_wall(s.prop_clears, s.x0 + j % w, s.y0 + j / w);
                };
                int k = y_open - 1;
                while (k >= 0 && y_open - k <= kHiddenBlocker && hidden(k * w + x)) --k;
                const int j = k * w + x;
                const int min_strip = indoors_hint ? 1 : 2;
                if (y_open - 1 - k >= min_strip && k >= 0 && s.known[j] && s.blocked[j] &&
                    s.art[j] != 0 && !s.floor_art[s.art[j]]) {
                    y = k + 1;
                }
            }
            int top_solid = -1;
            bool floor_before = false;
            int layer = -1, own = -1;
            int r = y - 1;
            for (; r >= 0 && y - r <= HeightModel::kMaxRunRows; --r) {
                const int j = r * w + x;
                if (!s.known[j] || !s.blocked[j] || s.art[j] == 0 || !s.flat(j) ||
                    s.cells[j].lift != floor || s.cells[j].tree >= 0 || rim[j] ||
                    s.world.filler(s.x0 + x, s.y0 + r)) {
                    break;
                }
                const bool is_floor = s.floor_art[s.art[j]] != 0;
                if (is_floor && floor_before) break;
                if (!is_floor) {
                    if (layer < 0) layer = s.overlay[j];
                    if (layer > 0 && s.overlay[j] == layer && (own < 0 || own == top_solid)) own = r;
                    top_solid = r;
                }
                floor_before = is_floor;
            }
            if (top_solid < 0) continue;
            if (canopy_wall_foot && (top_solid == 0 || !s.open[(top_solid - 1) * w + x])) continue;
            const bool at_rom_north = has_rom && s.y0 + r < rom_y0;
            if (r == top_solid - 1 && !at_rom_north && (r < 0 || !s.world.cell(s.x0 + x, s.y0 + r))) continue;
            if (r == top_solid - 1 && r >= 0 && s.cells[r * w + x].prop >= 0 &&
                s.world.walk(s.x0 + x, s.y0 + r) == Walk::Blocked) {
                continue;
            }
            bool open_top = false;
            if (r == top_solid - 1 && r >= 0 && !at_rom_north) {
                const int j = r * w + x;
                open_top = (y - r > HeightModel::kMaxRunRows && s.known[j] && s.blocked[j] && s.art[j] != 0) ||
                           (!s.room && !s.known[j] && !s.outside[j]);
            }
            int solid_in_run = 0;
            for (int rr = top_solid; rr < y; ++rr) solid_in_run += s.floor_art[s.art[rr * w + x]] ? 0 : 1;
            if (solid_in_run * 2 < y - top_solid) continue;
            const int over = measure_run_overhang(s, comp, x, top_solid, y, floor);
            if (south_edge_foot && (over == 0 || y - top_solid > over)) continue;
            runs[x].push_back(
                {top_solid, y - 1, floor, over, comp[top_solid * w + x], open_top, own, south_edge_foot});
            if (!south_edge_foot && !canopy_wall_foot && r >= 1 && floor_before &&
                s.floor_art[s.art[r * w + x]] != 0) {
                append_wall_behind_floor_gap(s, comp, rim, has_rom, rom_y0, x, r, floor, &runs[x]);
            }
        }
    }
}

// A trunk's crown drawn over a cliff or wall behind it (a palm in front of a
// cliff face) lies on cells the walker cannot enter, so the open
// flood only finds the fronds over walkable ground. The crown is centred on its
// trunk: the open fronds' sideways reach bounds a box above the trunk, the
// crown takes the over-walker art in it joined to what it already holds, and
// a column seeded straight up past that box (the cliff's own rim and upper
// face) is not crown.
void extend_crown_over_blocked(const ObjectsState& s, const std::vector<std::vector<ObjRun>>& runs,
                               int id, ObjInfo* info, std::vector<std::uint8_t>* seen_io) {
    const int w = s.w, h = s.h;
    ObjInfo& o = *info;
    std::vector<std::uint8_t>& seen = *seen_io;
    int trunk_top = INT_MAX;
    for (int x = o.x_min; x <= o.x_max; ++x) {
        for (const ObjRun& run : runs[x]) {
            if (run.comp == id) trunk_top = std::min(trunk_top, run.a);
        }
    }
    int side = 0, top = INT_MAX;
    for (const int j : o.spread) {
        if (!s.open[j]) continue;
        const int x = j % w;
        side = std::max({side, o.x_min - x, x - o.x_max});
        top = std::min(top, j / w);
    }
    if (top == INT_MAX || side < HeightModel::kCanopyReach) return;
    const int bx0 = o.x_min - side, bx1 = o.x_max + side;
    const int by0 = top - side, by1 = trunk_top - 1;
    auto in_box = [&](int j) {
        const int x = j % w, y = j / w;
        return x >= bx0 && x <= bx1 && y >= by0 && y <= by1;
    };
    std::erase_if(o.spread, [&](int j) { return !s.open[j] && !in_box(j); });
    std::vector<int> stack(o.spread.begin(), o.spread.end());
    while (!stack.empty() && static_cast<int>(o.spread.size()) <= HeightModel::kMaxCrownCells) {
        const int j = stack.back();
        stack.pop_back();
        const int x = j % w, y = j / w;
        const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
        for (const auto& p : next) {
            if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
            const int k = p[1] * w + p[0];
            if (seen[k] || s.open[k] || !s.known[k] || !s.overlay[k] || !in_box(k)) continue;
            if (s.cells[k].tree >= 0 || s.forest_canopy[k]) continue;
            seen[k] = 1;
            o.spread.push_back(k);
            stack.push_back(k);
        }
    }
}

// A wall standing on the map's south edge is drawn with its full top but may
// join walls inside the map through a blocked mass: its height votes count
// only when its object has no other votes, so it never re-sizes them.
void drop_south_edge_votes(const std::vector<std::vector<ObjRun>>& runs,
                           std::map<int, std::map<int, int>>* heights) {
    std::map<int, std::map<int, int>> edge;
    for (const auto& column : runs) {
        for (const ObjRun& run : column) {
            if (run.south_edge && run.over > 0) ++edge[run.comp][run.over];
        }
    }
    for (const auto& [id, counts] : edge) {
        auto it = heights->find(id);
        if (it == heights->end()) continue;
        int inner = 0;
        for (const auto& [over, count] : it->second) {
            const auto e = counts.find(over);
            inner += count - (e == counts.end() ? 0 : e->second);
        }
        if (inner == 0) continue;
        for (const auto& [over, count] : counts) {
            it->second[over] -= count;
            if (it->second[over] <= 0) it->second.erase(over);
        }
    }
}

void flood_object_spread(const ObjectsState& s, const std::vector<std::vector<ObjRun>>& runs,
                         int id, bool indoors, bool tree_trunk, int foot_row, ObjInfo* info,
                         std::vector<std::uint8_t>* seen_out) {
    const int w = s.w, h = s.h, n = s.n;
    ObjInfo& o = *info;
    auto& seen = *seen_out;
    seen.assign(static_cast<std::size_t>(n), 0);
    auto canopy_at = [&](int x, int y) {
        if (x < 0 || y < 0 || x >= w || y >= h) return false;
        const int j = y * w + x;
        return s.known[j] && s.overlay[j] && s.forest_canopy[j];
    };
    // This cell and the one above it are canopy with no canopy either side.
    auto forest_neck = [&](int x, int y) {
        for (const int yy : {y, y - 1}) {
            if (!canopy_at(x, yy) || canopy_at(x - 1, yy) || canopy_at(x + 1, yy)) return false;
        }
        return true;
    };
    // A ground-layer pine foot can continue as walkable ground art up
    // to the crown. Never bridge from an overlay object: a loose brick
    // or rock beside a forest would borrow the crown across open grass.
    auto crown_seed = [&](int x, const ObjRun& run) {
        int r = run.a - 1;
        if (!tree_trunk || indoors || s.overlay[run.a * w + x]) return r;
        while (r >= 0 && run.a - 1 - r < HeightModel::kMaxStumpRows) {
            const int j = r * w + x;
            const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + r);
            if (s.overlay[j] || !s.free_cell(j) || s.outside[j] || s.forest_canopy[j] ||
                s.cells[j].lift != run.floor || !c || !c->entry[s.ground]) {
                break;
            }
            --r;
        }
        if (r == run.a - 1 || r < 0) return run.a - 1;
        const int j = r * w + x;
        const bool crown = s.known[j] && s.open[j] && s.overlay[j] && s.over_walker[j] &&
                           s.cells[j].tree < 0;
        return crown ? r : run.a - 1;
    };
    bool seeded_forest = false;
    if (tree_trunk) {
        for (int x = o.x_min; x <= o.x_max; ++x) {
            for (const ObjRun& run : runs[x]) {
                if (run.comp != id || run.a <= 0) continue;
                const int seed = crown_seed(x, run);
                if (seed < 0) continue;
                const int j = seed * w + x;
                if (s.known[j] && s.overlay[j] && s.cells[j].tree < 0 && s.forest_canopy[j]) {
                    seeded_forest = true;
                }
            }
        }
    }
    std::vector<int> stack;
    for (int x = o.x_min; x <= o.x_max; ++x) {
        for (const ObjRun& run : runs[x]) {
            if (run.comp != id) continue;
            const int seed = crown_seed(x, run);
            for (int r = run.a - 1; r > seed; --r) o.bare_stem.push_back(r * w + x);
            for (int r = seed; r >= 0; --r) {
                const int j = r * w + x;
                if (!s.known[j] || !s.overlay[j] || seen[j] || s.cells[j].tree >= 0) break;
                if ((s.forest_canopy[j] != 0) != seeded_forest) break;
                seen[j] = 1;
                stack.push_back(j);
            }
        }
    }
    const int reach = std::max(HeightModel::kCanopyReach, (o.x_max - o.x_min + 1) / 2);
    struct RowSpan {
        int lo = 0, hi = 0;
        bool over = false;
    };
    std::map<int, RowSpan> spans;  // spread row -> x range + over_walker presence
    while (!stack.empty() && static_cast<int>(o.spread.size()) <= HeightModel::kMaxCrownCells) {
        const int j = stack.back();
        stack.pop_back();
        o.spread.push_back(j);
        const int x = j % w, y = j / w;
        if (tree_trunk && y < foot_row && s.over_walker[j] &&
            (x < o.x_min - reach || x > o.x_max + reach)) {
            o.canopy = true;
        }
        auto [span, fresh] = spans.try_emplace(y, RowSpan{x, x, s.over_walker[j] != 0});
        if (!fresh) {
            span->second.lo = std::min(span->second.lo, x);
            span->second.hi = std::max(span->second.hi, x);
            span->second.over = span->second.over || (s.over_walker[j] != 0);
        }
        const int next[4][2] = {{x - 1, y}, {x + 1, y}, {x, y - 1}, {x, y + 1}};
        for (const auto& p : next) {
            if (p[0] < 0 || p[1] < 0 || p[0] >= w || p[1] >= h) continue;
            const int k = p[1] * w + p[0];
            if (seen[k] || !s.known[k] || !s.open[k] || !s.overlay[k] || s.cells[k].tree >= 0) continue;
            // Keep forest-canopy floods and non-forest object floods separated in both directions.
            if (seeded_forest != (s.forest_canopy[k] != 0)) continue;
            // A one-tile-wide canopy column rising out of a crown is the
            // upper trunk of a tree standing behind it (a
            // garden palm behind a bush): the crown stops there.
            if (seeded_forest && p[1] < y && forest_neck(p[0], p[1])) continue;
            seen[k] = 1;
            stack.push_back(k);
        }
    }
    if (tree_trunk && !o.canopy && static_cast<int>(o.spread.size()) <= HeightModel::kMaxCrownCells &&
        static_cast<int>(spans.size()) >= HeightModel::kTallCrownRows) {
        // Rows run contiguously up from the footprint: a stem row no
        // wider than the footprint under a crown row past both its sides.
        bool stem = false;
        for (auto it = spans.rbegin(); it != spans.rend() && !o.canopy; ++it) {
            const auto [lo, hi, over] = it->second;
            if (lo >= o.x_min && hi <= o.x_max) stem = true;
            else if (stem && over && lo < o.x_min && hi > o.x_max) o.canopy = true;
        }
    }
}

void measure_objects(const ObjectsState& s, const std::vector<std::vector<ObjRun>>& runs,
                     std::map<int, ObjInfo>* objects_out) {
    const int w = s.w;
    auto& objects = *objects_out;
    std::map<int, std::map<int, int>> heights;
    for (int x = 0; x < w; ++x) {
        for (const ObjRun& run : runs[x]) {
            ObjInfo& o = objects[run.comp];
            o.x_min = std::min(o.x_min, x);
            o.x_max = std::max(o.x_max, x);
            o.floor = run.floor;
            if (run.over > 0) ++heights[run.comp][run.over];
        }
    }
    drop_south_edge_votes(runs, &heights);
    const bool indoors = std::find(s.outside.begin(), s.outside.end(), 1) != s.outside.end();
    for (auto& [id, o] : objects) {
        if (const auto it = heights.find(id); it != heights.end()) {
            int best_count = 0;
            for (const auto& [over, count] : it->second) {
                if (count > best_count || (count == best_count && over > o.height)) {
                    best_count = count;
                    o.height = over;
                }
            }
        }
        constexpr int kMaxTrunkWidth = 6;
        bool has_cliff_wall = false;
        bool has_non_canopy = false;
        bool has_under_trunk = false;
        int foot_row = -1;
        for (int x = o.x_min; x <= o.x_max; ++x) {
            for (const ObjRun& run : runs[x]) {
                if (run.comp != id) continue;
                foot_row = std::max(foot_row, run.b + 1);
                for (int r = run.a; r <= run.b; ++r) {
                    const int j = r * w + x;
                    if (s.cliff_wall[j]) has_cliff_wall = true;
                    if (!s.floor_art[s.art[j]] && !s.forest_canopy[j]) {
                        has_non_canopy = true;
                        if (!s.over_walker[j]) has_under_trunk = true;
                    }
                }
            }
        }
        // A pure forest-canopy wall bulge has no trunk of its own; indoors, a
        // pure over-walker ceiling/rim overhang without under-walker art is not
        // a tree trunk either (outdoors, conifer branches often drape over the
        // trunk on the over-walker layer while the stem sits on the ground layer).
        const bool tree_trunk = !has_cliff_wall && has_non_canopy && (!indoors || has_under_trunk) &&
                                (o.x_max - o.x_min + 1) <= kMaxTrunkWidth;
        std::vector<std::uint8_t> seen;
        flood_object_spread(s, runs, id, indoors, tree_trunk, foot_row, &o, &seen);
        if (tree_trunk && o.canopy) {
            // A crown overhangs its trunk on both sides; crown art reaching
            // out to one side only is a wider object's roof (Area 57's wrecked
            // bus) seen past its narrow blocked end: it stands, not a tree.
            // The flood stops at blocked cells, so the side cells are read
            // straight from the art: Area 250's oak hangs over the cliff
            // behind it on its left.
            bool left = false, right = false;
            for (const int j : o.spread) {
                const int y = j / w;
                if (y >= foot_row || !s.tree_art(j, detail::TreePart::Crown)) continue;
                const int lj = y * w + o.x_min - 1;
                const int rj = y * w + o.x_max + 1;
                left = left || j % w < o.x_min ||
                       (o.x_min > 0 && !s.outside[lj] && s.tree_art(lj, detail::TreePart::Crown));
                right = right || j % w > o.x_max ||
                        (o.x_max + 1 < w && !s.outside[rj] && s.tree_art(rj, detail::TreePart::Crown));
            }
            if ((left || right) && !(left && right)) {
                o.canopy = false;
                if (s.debug) {
                    std::fprintf(stderr, "  object x=%d..%d: crown art one side of it, not a tree\n",
                                 s.x0 + o.x_min, s.x0 + o.x_max);
                }
            }
        }
        if (tree_trunk && o.canopy) extend_crown_over_blocked(s, runs, id, &o, &seen);
    }
}

// A narrow rock band whose rows run from the walker's ground on one side
// straight out into the void on the other is the side of the summit the path
// runs along, not a ridge standing on it: the oblique view draws a mountain's
// east or west cliff as a band of rock beside the path (the rock west
// of a summit trail stood two levels above the path the player walks). Returns
// per component 0, or the side the void is on (1 west, 2 east). Mesas and
// plateaus running off the map's edge are wider than a cliff side's band
// (measured: bands 6-7 columns, mesas 39-55).
std::vector<std::uint8_t> find_void_flanks(const ObjectsState& s, const std::vector<int>& comp,
                                           int comps) {
    const int w = s.w, n = s.n;
    constexpr int kMaxFlankWidth = 8;
    std::vector<std::uint8_t> flank(static_cast<std::size_t>(std::max(comps, 0)), 0);
    if (comps <= 0) return flank;
    struct RowSpan {
        int xa = INT_MAX, xb = INT_MIN, cells = 0, rock = 0;
    };
    std::vector<std::map<int, RowSpan>> rows(static_cast<std::size_t>(comps));
    for (int i = 0; i < n; ++i) {
        const int c = comp[i];
        if (c < 0 || c >= comps) continue;
        const int x = i % w;
        RowSpan& r = rows[c][i / w];
        r.xa = std::min(r.xa, x);
        r.xb = std::max(r.xb, x);
        ++r.cells;
        if (s.cliff_wall[i]) ++r.rock;
    }
    auto void_at = [&](int x, int y) {
        return x < 0 || x >= w || !s.known[y * w + x] || s.outside[y * w + x];
    };
    auto open_at = [&](int x, int y) { return x >= 0 && x < w && s.open[y * w + x]; };
    for (int c = 0; c < comps; ++c) {
        const auto& r = rows[c];
        if (static_cast<int>(r.size()) < 2 * HeightModel::kMinFaceTiles) continue;
        int west = 0, east = 0, cells = 0, rock = 0, widest = 0;
        for (const auto& [y, span] : r) {
            cells += span.cells;
            rock += span.rock;
            widest = std::max(widest, span.xb - span.xa + 1);
            if (void_at(span.xa - 1, y) && open_at(span.xb + 1, y)) ++west;
            if (void_at(span.xb + 1, y) && open_at(span.xa - 1, y)) ++east;
        }
        // Mostly floor art running out to the void is a mesa top, not a
        // cliff side: the flank is rock seen from above.
        if (widest > kMaxFlankWidth || rock * 3 < cells) continue;
        if (std::max(west, east) * 2 <= static_cast<int>(r.size())) continue;
        flank[c] = west >= east ? 1 : 2;
    }
    return flank;
}

// The cliff side is the walkable ground's side profile: seen from above it
// is not there (the band would read as a
// stepped slope beside the path). Its cells keep the path's level but have
// no column of their own (ArtCell::void_side), so the path's edge hangs the
// area's sculpted cliff down to the land below, as at the map's edge. A row
// the path does not reach takes the level of the nearest row it does.
int drop_void_flanks(ObjectsState& s, const std::vector<int>& comp,
                     const std::vector<std::uint8_t>& flank) {
    const int w = s.w, n = s.n;
    std::vector<int> path(static_cast<std::size_t>(n), INT_MIN);
    for (int i = 0; i < n; ++i) {
        const int c = comp[i];
        if (c < 0 || static_cast<std::size_t>(c) >= flank.size() || !flank[c]) continue;
        const int x = i % w, y = i / w;
        const int dir = flank[c] == 1 ? 1 : -1;  // towards the path
        int edge = x;
        while (edge >= 0 && edge < w && comp[y * w + edge] == c) edge += dir;
        if (edge >= 0 && edge < w && s.open[y * w + edge]) path[i] = s.cells[y * w + edge].lift;
    }
    int dropped = 0;
    for (int i = 0; i < n; ++i) {
        const int c = comp[i];
        if (c < 0 || static_cast<std::size_t>(c) >= flank.size() || !flank[c]) continue;
        const int x = i % w, y = i / w;
        int level = path[i];
        for (int d = 1; level == INT_MIN && d < s.h; ++d) {
            for (const int sy : {y - d, y + d}) {
                if (sy < 0 || sy >= s.h || comp[sy * w + x] != c) continue;
                if (path[sy * w + x] != INT_MIN) level = std::max(level, path[sy * w + x]);
            }
            if (y - d < 0 && y + d >= s.h) break;
        }
        if (level == INT_MIN) continue;
        ArtCell& cell = s.cells[i];
        cell.kind = ArtCell::Deco;
        cell.lift = static_cast<std::int8_t>(level);
        cell.base = cell.art_base = cell.stand = cell.lift;
        cell.stood = false;
        cell.void_side = true;
        ++dropped;
    }
    if (s.debug && dropped > 0) {
        std::fprintf(stderr, "  void flank: %d cells are the path's side, not drawn\n", dropped);
    }
    return dropped;
}

struct StandRunsState {
    struct RidgeStats {
        int total = 0, wall = 0, tall = 0, roof = 0;
    };
    struct RidgePlan {
        int height = 0;
        bool flat_mesa = false;
    };
    struct LintelInfo {
        int wall = -1, height = 0, lx = -1, rx = -1;
    };

    ObjectsState& s_;
    const std::vector<int>& comp_;
    const std::vector<std::uint8_t>& comp_terrain_;
    std::vector<std::vector<ObjRun>>& runs_;
    std::map<int, ObjInfo>& objects_;
    std::map<int, std::map<int, RoofColumn>>& roofs_;
    int w_ = 0;
    int n_ = 0;
    bool indoors_ = false;
    std::vector<int> group_;
    std::map<int, std::pair<int, int>> open_runs_;
    std::vector<std::vector<std::uint8_t>> box_cont_;
    std::map<int, int> roof_votes_;
    std::map<int, RidgeStats> ridge_stats_;
    std::map<int, RidgePlan> ridge_plan_;
    std::vector<std::uint8_t> void_flank_;
    std::vector<int> open_art_count_;
    std::map<int, int> uniform_wall_h_;
    std::map<int, int> tall_wall_h_;
    std::set<int> curved_wings_;
    std::map<int, std::map<int, int>> plain_tops_;
    std::map<int, std::map<int, int>> plain_feet_;
    std::map<int, std::map<int, std::vector<int>>> plain_top_xs_;
    std::map<int, std::map<int, std::vector<int>>> plain_foot_xs_;
    std::vector<int> clear_prop_cells_;
    int stood_ = 0;

    StandRunsState(ObjectsState& s, const std::vector<int>& comp,
                   const std::vector<std::uint8_t>& comp_terrain,
                   std::vector<std::vector<ObjRun>>& runs,
                   std::map<int, ObjInfo>& objects,
                   std::map<int, std::map<int, RoofColumn>>& roofs)
        : s_(s), comp_(comp), comp_terrain_(comp_terrain), runs_(runs), objects_(objects),
          roofs_(roofs), w_(s.w), n_(s.n),
          indoors_(std::find(s.outside.begin(), s.outside.end(), 1) != s.outside.end()) {}

    bool has_under_brow(int x, const ObjRun& run, int r) const {
        if (r + 1 > run.b || !s_.cliff_wall[(r + 1) * w_ + x]) return false;
        const WorldCell* c = s_.world.cell(s_.x0 + x, s_.y0 + r);
        if (!c) return false;
        for (int bg = 0; bg < 4; ++bg) {
            const std::uint16_t e = c->entry[bg];
            if (!e || bg == s_.ground || !s_.world.world_layer(bg) ||
                s_.world.light_layer(bg) || s_.world.behind_ground(bg) ||
                s_.world.over_layer(bg)) {
                continue;
            }
            const int t = e & 0x3FF;
            const bool is_ground_role =
                s_.tile_roles && s_.tile_roles[t] == static_cast<std::uint8_t>(TileRole::Ground);
            if (is_ground_role) continue;
            if (s_.tile_forest &&
                (s_.tile_forest[t] & (HeightModel::kForestClear | HeightModel::kForestCanopy)) != 0) {
                continue;
            }
            return true;
        }
        return false;
    }

    void trim_forest_canopy_runs() {
        if (!s_.tile_forest) return;
        for (int x = 0; x < w_; ++x) {
            std::vector<ObjRun> kept;
            kept.reserve(runs_[x].size());
            for (ObjRun run : runs_[x]) {
                // A south-edge wall's footprint is the wall's: bushes drawn
                // over its face stay painted on it rather than cutting it.
                if (objects_[run.comp].canopy || run.south_edge) {
                    kept.push_back(run);
                    continue;
                }
                // Strip forest canopy tiles from the top of an overhang first
                // so overhanging tree fronds do not stand up as tall vertical
                // strips, while preserving real roof overhang rows above a
                // foreground frond that passes in front of a wall.
                while (run.over > 0) {
                    const int rr = run.a - run.over;
                    const int j = rr * w_ + x;
                    if (rr < 0 || !s_.forest_canopy[j]) break;
                    --run.over;
                }
                bool trimmed = false;
                while (run.a <= run.b) {
                    const int j = run.a * w_ + x;
                    const bool trim_canopy = s_.forest_canopy[j] && !s_.cliff_wall[j] &&
                                             !has_under_brow(x, run, run.a) && run.over == 0;
                    if (trim_canopy || s_.forest_clear[j] ||
                        (trimmed && s_.floor_art[s_.art[j]] != 0)) {
                        ++run.a;
                        trimmed = true;
                    } else {
                        break;
                    }
                }
                while (run.a <= run.b) {
                    const int j = run.b * w_ + x;
                    if ((s_.forest_canopy[j] && !s_.cliff_wall[j]) || s_.forest_clear[j]) {
                        --run.b;
                    } else {
                        break;
                    }
                }
                if (run.a > run.b) continue;
                if (trimmed) {
                    run.open_top = false;
                    run.over = 0;
                    if (run.own < run.a) run.own = run.a;
                }
                bool has_non_clear = false;
                for (int r = run.a; r <= run.b; ++r) {
                    const int j = r * w_ + x;
                    if (!s_.floor_art[s_.art[j]] && !s_.forest_clear[j] &&
                        (!s_.forest_canopy[j] || s_.cliff_wall[j])) {
                        has_non_clear = true;
                        break;
                    }
                }
                if (!has_non_clear) continue;
                kept.push_back(run);
            }
            runs_[x] = std::move(kept);
        }
        // Recompute non-canopy object heights after trimming forest canopy rows
        // so stripped forest overhangs never inflate an adjacent wall or boulder.
        std::map<int, std::map<int, int>> trimmed_heights;
        for (auto& [id, o] : objects_) {
            if (!o.canopy) o.height = 0;
        }
        for (int x = 0; x < w_; ++x) {
            for (const ObjRun& run : runs_[x]) {
                if (!objects_[run.comp].canopy && run.over > 0) {
                    ++trimmed_heights[run.comp][run.over];
                }
            }
        }
        drop_south_edge_votes(runs_, &trimmed_heights);
        for (const auto& [id, counts] : trimmed_heights) {
            ObjInfo& o = objects_[id];
            int best_count = 0;
            for (const auto& [over, count] : counts) {
                if (count > best_count || (count == best_count && over > o.height)) {
                    best_count = count;
                    o.height = over;
                }
            }
        }
    }

    int find_group(int g) {
        while (group_[static_cast<std::size_t>(g)] != g) {
            const int up = group_[static_cast<std::size_t>(g)];
            group_[static_cast<std::size_t>(g)] = group_[static_cast<std::size_t>(up)];
            g = up;
        }
        return g;
    }

    void group_open_runs() {
        group_.resize(comp_terrain_.size());
        for (std::size_t g = 0; g < group_.size(); ++g) group_[g] = static_cast<int>(g);
        for (int i = 0; i < n_; ++i) {
            if (comp_[i] < 0) continue;
            for (const int k : {i % w_ + 1 < w_ ? i + 1 : -1, i + w_ < n_ ? i + w_ : -1}) {
                if (k >= 0 && comp_[k] >= 0) {
                    group_[static_cast<std::size_t>(find_group(comp_[i]))] = find_group(comp_[k]);
                }
            }
        }
        for (int x = 0; x < w_; ++x) {
            for (const ObjRun& run : runs_[x]) {
                if (!run.open_top) continue;
                auto& [longer, shorter] = open_runs_[find_group(run.comp)];
                ++(run.b - run.a + 1 > HeightModel::kMaxWallTiles ? longer : shorter);
            }
        }
    }

    bool behind_plain_floor(const ObjRun& run, int x) const {
        if (s_.room || run.open_top || run.a <= 0) return false;
        const int j = (run.a - 1) * w_ + x;
        if (!s_.known[j] || !s_.flat(j) || s_.cells[j].lift != run.floor) return false;
        return (!s_.overlay[j] && s_.floor_art[s_.art[j]] != 0) || s_.forest_clear[j] != 0;
    }

    bool box_of(const ObjRun& run, int x, std::size_t ri, int& first, int& face_top,
                int& extra, int& height) const {
        const ObjInfo& object = objects_.at(run.comp);
        const bool on_top =
            (run.a > 0 && (s_.open[(run.a - 1) * w_ + x] || s_.cells[(run.a - 1) * w_ + x].tree >= 0)) ||
            box_cont_[x][ri] != 0;
        if (object.canopy || object.height <= 0 || (run.over <= 0 && !on_top)) return false;
        height = std::min(object.height, HeightModel::kMaxLift - run.floor);
        first = run.a - run.over;
        face_top = std::max(first, run.b - height + 1);
        extra = std::max(0, run.a - height - first);
        return true;
    }

    void propagate_box_continuations() {
        box_cont_.assign(static_cast<std::size_t>(w_), {});
        for (int x = 0; x < w_; ++x) box_cont_[x].assign(runs_[x].size(), 0);
        if (!s_.room) {
            struct BoxSeed { int x; std::size_t ri; int seed_first; };
            std::vector<BoxSeed> q;
            for (int x = 0; x < w_; ++x) {
                for (std::size_t ri = 0; ri < runs_[x].size(); ++ri) {
                    const ObjRun& run = runs_[x][ri];
                    const ObjInfo& object = objects_[run.comp];
                    if (object.canopy || object.height <= 0 || run.over <= 0) continue;
                    box_cont_[x][ri] = 1;
                    q.push_back({x, ri, run.a - run.over});
                }
            }
            // A column of the box deeper than kMaxRunRows (the entrance block
            // between two roofed wings) was cut off as seen from
            // above. A mass that ends in open cells within twice that depth, at or
            // behind the box's top row, is part of the box: the run grows to the
            // mass's own top, and open rows between it and the box's top count as
            // overhang.
            std::vector<std::vector<std::uint8_t>> deep(static_cast<std::size_t>(w_));
            for (int x = 0; x < w_; ++x) deep[x].assign(runs_[x].size(), 0);
            auto join_deep = [&](ObjRun& nr, int nx, int seed_first) {
                if (!nr.open_top || seed_first >= nr.a) return false;
                int r = nr.a - 1;
                for (; r >= 0 && nr.b - r < 2 * HeightModel::kMaxRunRows; --r) {
                    const int j = r * w_ + nx;
                    if (!s_.known[j] || !s_.blocked[j] || !s_.flat(j) || s_.cells[j].lift != nr.floor ||
                        s_.cells[j].tree >= 0 || comp_[j] != nr.comp) {
                        break;
                    }
                }
                if (r < 0 || !s_.known[r * w_ + nx] || !s_.open[r * w_ + nx]) return false;
                for (int rr = r; rr >= seed_first; --rr) {
                    if (!s_.known[rr * w_ + nx] || !s_.open[rr * w_ + nx]) return false;
                }
                nr.a = r + 1;
                nr.over = std::max(0, nr.a - seed_first);
                nr.open_top = false;
                return true;
            };
            for (std::size_t head = 0; head < q.size(); ++head) {
                const BoxSeed cur = q[head];
                const ObjRun& cr = runs_[cur.x][cur.ri];
                for (const int nx : {cur.x - 1, cur.x + 1}) {
                    if (nx < 0 || nx >= w_) continue;
                    for (std::size_t nri = 0; nri < runs_[nx].size(); ++nri) {
                        if (box_cont_[nx][nri]) continue;
                        ObjRun& nr = runs_[nx][nri];
                        if (nr.comp != cr.comp || nr.floor != cr.floor) continue;
                        if (join_deep(nr, nx, cur.seed_first)) {
                            box_cont_[nx][nri] = 1;
                            deep[nx][nri] = 1;
                            q.push_back({nx, nri, nr.a - nr.over});
                            continue;
                        }
                        const bool on_top = nr.a > 0 &&
                                            (s_.open[(nr.a - 1) * w_ + nx] ||
                                             s_.cells[(nr.a - 1) * w_ + nx].tree >= 0 ||
                                             s_.forest_canopy[(nr.a - 1) * w_ + nx] != 0);
                        if (!on_top && !behind_plain_floor(nr, nx)) continue;
                        if (std::abs((nr.a - nr.over) - cur.seed_first) > 1) continue;
                        box_cont_[nx][nri] = 1;
                        q.push_back({nx, nri, cur.seed_first});
                    }
                }
            }
            // Blocked art in front of the joined block (planters by its door) is
            // not its wall: the block's front is the row most of its deep columns
            // end on, and a column reaching further south ends there too.
            std::map<int, std::map<int, int>> deep_fronts;
            for (int x = 0; x < w_; ++x) {
                for (std::size_t ri = 0; ri < runs_[x].size(); ++ri) {
                    if (deep[x][ri]) ++deep_fronts[runs_[x][ri].comp][runs_[x][ri].b];
                }
            }
            for (int x = 0; x < w_; ++x) {
                for (std::size_t ri = 0; ri < runs_[x].size(); ++ri) {
                    ObjRun& run = runs_[x][ri];
                    if (!deep[x][ri]) continue;
                    int front = run.b, best = 0;
                    for (const auto& [b, count] : deep_fronts[run.comp]) {
                        if (count > best) {
                            best = count;
                            front = b;
                        }
                    }
                    if (front < run.b && front >= run.a) run.b = front;
                }
            }
        }
        if (!s_.room && !indoors_) {
            for (int x = 0; x < w_; ++x) {
                for (std::size_t ri = 0; ri < runs_[x].size(); ++ri) {
                    int first = 0, face_top = 0, extra = 0, height = 0;
                    if (!box_of(runs_[x][ri], x, ri, first, face_top, extra, height) ||
                        height <= HeightModel::kPropTiles) {
                        continue;
                    }
                    roof_votes_[runs_[x][ri].comp] += face_top - first - extra > height ? 1 : -1;
                }
            }
        }
    }

    bool is_cliff_ridge(int comp_id) const {
        const auto it = ridge_stats_.find(comp_id);
        if (it == ridge_stats_.end()) return false;
        const RidgeStats& st = it->second;
        return st.wall >= 3 && st.wall * 3 >= st.total && st.tall >= 3 &&
               (st.roof * 2 < st.total || st.wall * 2 >= st.total);
    }

    int wall_band_top(int cx, const ObjRun& r) const {
        int y = r.b;
        while (y > r.a && r.b - y < 2 && !s_.cliff_wall[y * w_ + cx]) --y;
        if (!s_.cliff_wall[y * w_ + cx]) return r.a;
        while (y > r.a && (s_.cliff_wall[(y - 1) * w_ + cx] ||
                           (y - 2 >= r.a && s_.cliff_wall[(y - 2) * w_ + cx]))) {
            --y;
        }
        return y;
    }

    // The face's height: the wall band and the rock drawn over the walker
    // right above it, the top of a face tall enough to hide him behind it
    // (an outcrop's three wall rows under five rows of over-walker
    // rock; standing only the wall rows laid that rock flat on the ledge).
    int rock_face_top(int cx, const ObjRun& r) const {
        int y = wall_band_top(cx, r);
        if (!s_.cliff_wall[y * w_ + cx]) return y;
        while (y > r.a) {
            const int i = (y - 1) * w_ + cx;
            if (!s_.over_walker[i] || s_.open[i] || s_.forest_canopy[i] || !s_.art[i] ||
                s_.floor_art[s_.art[i]]) {
                break;
            }
            --y;
        }
        return y;
    }

    // Free-standing cliff ridges on flat outdoor ground: blocked wall runs of
    // cliff-wall tiles (>= 3 rows tall) with flat walkable ground all around.
    // Standalone cliff masses fall into flat-topped mesas and thin single-face
    // cliff ridges.
    void plan_cliff_ridges() {
        if (!s_.room && !indoors_ && s_.tile_roles) {
            for (int x = 0; x < w_; ++x) {
                for (const ObjRun& run : runs_[x]) {
                    if (comp_terrain_[run.comp] != kFree || objects_[run.comp].canopy) continue;
                    RidgeStats& st = ridge_stats_[run.comp];
                    ++st.total;
                    if (run.b - run.a + 1 >= 3) ++st.tall;
                    if (run.over >= 2) ++st.roof;
                    for (int r = run.a; r <= run.b; ++r) {
                        if (s_.cliff_wall[r * w_ + x]) {
                            ++st.wall;
                            break;
                        }
                    }
                }
            }
        }
        if (!ridge_stats_.empty()) {
            struct PlanAccum {
                std::map<int, int> flat_hist;
                std::map<int, int> all_hist;
                int total_cols = 0;
                int deep_top_cols = 0;
                int over_rim_cols = 0;
            };
            std::map<int, PlanAccum> accum;
            for (int x = 0; x < w_; ++x) {
                for (std::size_t ri = 0; ri < runs_[x].size(); ++ri) {
                    const ObjRun& run = runs_[x][ri];
                    if (!is_cliff_ridge(run.comp)) continue;
                    const int bt = wall_band_top(x, run);
                    const int ch = std::min(run.b - rock_face_top(x, run) + 1, HeightModel::kMaxLift - run.floor);
                    if (ch < 2) continue;
                    PlanAccum& pa = accum[run.comp];
                    ++pa.total_cols;
                    ++pa.all_hist[ch];
                    const int in_run_top = bt - run.a;
                    const int stop_y = ri > 0 ? runs_[x][ri - 1].b + 1 : 0;
                    int above_blocked = 0, above_over = 0;
                    for (int y = run.a - 1; y >= stop_y; --y) {
                        const int i = y * w_ + x;
                        if (!s_.known[i] || !s_.free_cell(i) || s_.forest_canopy[i] ||
                            s_.cells[i].lift != run.floor) {
                            break;
                        }
                        const bool rim_cell = s_.open[i] && s_.over_walker[i];
                        if (!rim_cell && (s_.open[i] || above_over > 0)) break;
                        if (rim_cell && above_over >= ch) break;
                        if (rim_cell) ++above_over;
                        else ++above_blocked;
                    }
                    const bool deep_top = in_run_top >= 2 || above_blocked >= 1;
                    if (deep_top) ++pa.deep_top_cols;
                    if (above_over > 0) ++pa.over_rim_cols;
                    if (deep_top || in_run_top > 0 || above_over > 0) ++pa.flat_hist[ch];
                }
            }
            auto modal = [](const std::map<int, int>& hist) {
                int best_h = 0, best_cnt = -1;
                for (const auto& [ch, cnt] : hist) {
                    if (cnt > best_cnt) {
                        best_cnt = cnt;
                        best_h = ch;
                    }
                }
                return best_h;
            };
            for (const auto& [comp_id, pa] : accum) {
                if (pa.total_cols < 2) continue;
                const bool flat_mesa =
                    pa.deep_top_cols >= 2 ||
                    (pa.over_rim_cols >= 2 && pa.over_rim_cols * 2 >= pa.total_cols);
                const int h_best = modal(flat_mesa && !pa.flat_hist.empty() ? pa.flat_hist : pa.all_hist);
                if (h_best >= 2) ridge_plan_[comp_id] = {h_best, flat_mesa};
            }
        }
        void_flank_ = ridge_plan_.empty()
                          ? std::vector<std::uint8_t>{}
                          : find_void_flanks(s_, comp_, static_cast<int>(comp_terrain_.size()));
        for (std::size_t c = 0; c < void_flank_.size(); ++c) {
            if (void_flank_[c] && !ridge_plan_.contains(static_cast<int>(c))) void_flank_[c] = 0;
        }
    }

    bool has_door_below(int col, int rb) const {
        if (rb + 1 >= s_.h) return false;
        if (s_.open[(rb + 1) * w_ + col]) return true;
        if (!indoors_) return false;
        // Indoor OAM doorways (e.g. a room's central dome door) can have a
        // 1..4-row dark/floor-art doorway interior directly above the open threshold.
        for (int dy = 1; dy <= 4 && rb + dy < s_.h; ++dy) {
            const int k = (rb + dy) * w_ + col;
            if (s_.open[k]) return true;
            if (s_.art[k] != 0 && !s_.outside[k] && !s_.floor_art[s_.art[k]]) return false;
        }
        return false;
    }

    bool own_threshold_art(int col, int rb, int foot) const {
        constexpr int kStairArtRepeats = 4;
        int rare = 0;
        for (int y = rb + 1; y <= foot; ++y) {
            const int k = y * w_ + col;
            if (!s_.open[k] || s_.overlay[k] || s_.art[k] == 0) return false;
            if (open_art_count_[s_.art[k]] <= kStairArtRepeats) ++rare;
            else if (y == rb + 1) return false;
        }
        return foot > rb && rare * 2 >= foot - rb;
    }

    bool is_doorway_recess(int cx, const ObjRun& recess, int comp_id, int floor) const {
        constexpr int kDoorScan = 6;
        if (s_.room || !has_door_below(cx, recess.b)) return false;
        const int below = (recess.b + 1) * w_ + cx;
        // Indoor arched doorways place their over-walker lintel on BG1 inside
        // the blocked wall run above the open threshold, not only on `below`.
        bool has_overlay = s_.overlay[below] != 0;
        for (int y = recess.a; !has_overlay && y <= recess.b; ++y) {
            if (s_.overlay[y * w_ + cx]) has_overlay = true;
        }
        int left_x = cx - 1, right_x = cx + 1;
        int left_b = -1, right_b = -1;
        bool left_wall = false, right_wall = false;
        for (int step = 0; step <= kDoorScan && left_x >= 0; ++step, --left_x) {
            bool deeper = false, same_recess = false;
            for (const ObjRun& o : runs_[left_x]) {
                if (o.comp != comp_id || o.floor != floor) continue;
                if (o.b >= recess.b + HeightModel::kFurnitureStep) {
                    deeper = true;
                    left_b = o.b;
                } else if (o.b <= recess.b + 1) {
                    same_recess = true;
                }
            }
            if (deeper) {
                left_wall = true;
                break;
            }
            if (!same_recess) break;
        }
        for (int step = 0; step <= kDoorScan && right_x < w_; ++step, ++right_x) {
            bool deeper = false, same_recess = false;
            for (const ObjRun& o : runs_[right_x]) {
                if (o.comp != comp_id || o.floor != floor) continue;
                if (o.b >= recess.b + HeightModel::kFurnitureStep) {
                    deeper = true;
                    right_b = o.b;
                } else if (o.b <= recess.b + 1) {
                    same_recess = true;
                }
            }
            if (deeper) {
                right_wall = true;
                break;
            }
            if (!same_recess) break;
        }
        const int span = right_x - left_x - 1;
        if (!left_wall || !right_wall || span > kDoorScan) return false;
        if (has_overlay) return true;
        // Flat indoor doors with no BG1 overlay (e.g. a wooden kitchen door
        // drawn on the wall plane with walkable cells at its foot) still count
        // as doorway recesses when narrow (<= 4 cols), flanked by matching
        // walls, and every recess column's threshold carries unique door art.
        if (!indoors_ || span < 2 || span > 4 || std::abs(left_b - right_b) > 1) return false;
        const int foot = std::min(left_b, right_b);
        for (int rx_col = left_x + 1; rx_col < right_x; ++rx_col) {
            int cb = -1;
            for (const ObjRun& o : runs_[rx_col]) {
                if (o.comp == comp_id && o.floor == floor && std::abs(o.a - recess.a) <= 1 && o.b < foot) {
                    cb = o.b;
                    break;
                }
            }
            if (cb < 0 || !own_threshold_art(rx_col, cb, foot)) return false;
        }
        return true;
    }

    int find_wall_foot(int x, const ObjRun& run, int a) const {
        const int b = run.b, floor = run.floor;
        // A column strictly between a shallower neighbour on one side and a
        // deeper neighbour on the other lies on a monotonic curving wall, not
        // furniture sticking south from a straight wall.
        auto neigh_b = [&](int cx) -> int {
            if (cx < 0 || cx >= w_) return -1;
            int nb = -1;
            for (const ObjRun& o : runs_[cx]) {
                if (o.comp == run.comp && o.floor == floor && o.a <= b && o.b >= a) nb = o.b;
            }
            return nb;
        };
        const int lb = neigh_b(x - 1), rb = neigh_b(x + 1);
        if (lb >= 0 && rb >= 0 && ((lb < b && b < rb) || (lb > b && b > rb))) return b;
        int wall = b;
        for (const int dir : {-1, 1}) {
            int prev = b;
            for (int d = 1, cx = x + dir; d <= HeightModel::kWallReach && cx >= 0 && cx < w_;
                 ++d, cx += dir) {
                const ObjRun* next = nullptr;
                for (const ObjRun& other : runs_[cx]) {
                    const bool other_fs =
                        other.a > 0 && (s_.open[(other.a - 1) * w_ + cx] || s_.cells[(other.a - 1) * w_ + cx].tree >= 0);
                    if (other_fs) continue;
                    if (other.comp == run.comp && other.floor == floor && other.a <= wall &&
                        other.b >= a) {
                        next = &other;
                    }
                }
                if (!next) break;
                // A run cut short by a wall-backed .vox prop's clear box over
                // walk-blocked wall cells is not the room's wall foot line.
                const bool prop_cut =
                    next->b + 1 < s_.h && !s_.open[(next->b + 1) * w_ + cx] &&
                    s_.cells[(next->b + 1) * w_ + cx].prop >= 0;
                if (prop_cut) continue;
                // Stop once the front has already sloped away on a curving wall
                // rather than stepping sharply off a flat-fronted furniture piece.
                if (b - prev >= HeightModel::kFurnitureStep || (prev < b && next->b < prev)) break;
                if (prev - next->b >= HeightModel::kFurnitureStep &&
                    std::abs(next->a - a) <= 1 && !is_doorway_recess(cx, *next, run.comp, floor)) {
                    wall = std::min(wall, next->b);
                }
                prev = next->b;
            }
        }
        return wall;
    }

    // For indoor architectural walls (e.g. curved capsule rooms or circular halls),
    // find the uniform wall height of each component, optional taller dome tier,
    // and straight top/foot lines.
    void detect_indoor_wall_heights() {
        // How often each art appears on walkable cells: a doorway's threshold is
        // the room's own floor (or a mat), a stairwell's is its bottom steps,
        // drawn nowhere else on the floor (the step just under the
        // recess is drawn once, the room's floorboards 12..18 times).
        open_art_count_.assign(s_.floor_art.size(), 0);
        for (int i = 0; i < n_; ++i) {
            if (s_.open[i] && s_.art[i] != 0) ++open_art_count_[s_.art[i]];
        }
        if (!indoors_) return;
        std::map<int, std::map<int, int>> h_hist;
        std::map<int, int> h_total;
        for (int x = 0; x < w_; ++x) {
            for (const ObjRun& run : runs_[x]) {
                if (run.open_top || objects_[run.comp].canopy) continue;
                const bool fs = run.a > 0 && (s_.open[(run.a - 1) * w_ + x] ||
                                              s_.cells[(run.a - 1) * w_ + x].tree >= 0);
                if (fs) continue;
                const int wall = find_wall_foot(x, run, run.a);
                const int rh = wall - run.a + 1;
                if (rh < 5) continue;
                ++h_hist[run.comp][rh];
                ++h_total[run.comp];
            }
        }
        for (const auto& [cid, hist] : h_hist) {
            int best_h = 0, best_c = 0;
            for (const auto& [rh, cnt] : hist) {
                if (cnt > best_c || (cnt == best_c && rh < best_h)) {
                    best_c = cnt;
                    best_h = rh;
                }
            }
            int band_c = 0;
            for (int dh = 0; dh <= 3; ++dh) {
                if (const auto it = hist.find(best_h + dh); it != hist.end()) band_c += it->second;
            }
            if (best_c >= 6 &&
                (best_c * 5 >= h_total[cid] * 2 || band_c * 5 >= h_total[cid] * 3 ||
                 (best_c >= 10 && best_c * 3 >= h_total[cid]))) {
                uniform_wall_h_[cid] = best_h;
                int tall_h = 0, tall_c = 0, tall_total = 0;
                for (const auto& [rh, cnt] : hist) {
                    if (rh < best_h + 4) continue;
                    tall_total += cnt;
                    if (cnt > tall_c || (cnt == tall_c && rh < tall_h)) {
                        tall_c = cnt;
                        tall_h = rh;
                    }
                }
                if (tall_c >= 6 && tall_c * 5 >= tall_total * 2) {
                    tall_wall_h_[cid] = tall_h;
                }
            }
        }
        // If a room has a dominant architectural wall height (>= 10 cols and >= 50% of
        // all tall room walls), a smaller wall wing split off by a cleared prop/counter
        // (e.g. an east curved shoulder in 4/36) still inherits that room wall height.
        std::map<int, int> room_hist;
        int room_total = 0;
        for (const auto& [cid, hist] : h_hist) {
            (void)cid;
            for (const auto& [rh, cnt] : hist) {
                room_hist[rh] += cnt;
                room_total += cnt;
            }
        }
        int room_h = 0, room_c = 0;
        for (const auto& [rh, cnt] : room_hist) {
            if (cnt > room_c || (cnt == room_c && rh < room_h)) {
                room_c = cnt;
                room_h = rh;
            }
        }
        int room_second = 0;
        for (const auto& [rh, cnt] : room_hist) {
            if (rh != room_h) room_second = std::max(room_second, cnt);
        }
        if ((room_c >= 10 && room_c * 2 >= room_total) ||
            (room_c >= 8 && room_c * 3 >= room_total && room_c >= room_second * 2)) {
            for (const auto& [cid, hist] : h_hist) {
                if (uniform_wall_h_.count(cid) != 0 || h_total[cid] >= 8) continue;
                const auto it = hist.find(room_h);
                if (it == hist.end()) continue;
                // One column is enough where the rest is the curve (4/13): from the wall's height up to 4 rows more.
                const bool curves_on = hist.begin()->first == room_h && hist.rbegin()->first <= room_h + 4;
                if (it->second < 2 && !curves_on) continue;
                uniform_wall_h_[cid] = room_h;
                if (it->second < 2) curved_wings_.insert(cid);
            }
        }
        // If one or more full wall components already established a uniform wall
        // height in this room, a smaller split-off wing (< 8 cols, e.g. 4/37's
        // east curved wing separated by the stairs) whose own mode matches that
        // height inherits it too.
        std::map<int, int> qual_hist;
        for (const auto& [cid, qh] : uniform_wall_h_) {
            (void)cid;
            ++qual_hist[qh];
        }
        if (!qual_hist.empty()) {
            for (const auto& [cid, hist] : h_hist) {
                if (uniform_wall_h_.count(cid) != 0 || h_total[cid] >= 8) continue;
                int mode_h = 0, mode_c = 0;
                for (const auto& [rh, cnt] : hist) {
                    if (cnt > mode_c || (cnt == mode_c && rh < mode_h)) {
                        mode_c = cnt;
                        mode_h = rh;
                    }
                }
                if (mode_c >= 2 && qual_hist.count(mode_h) != 0) {
                    uniform_wall_h_[cid] = mode_h;
                }
            }
        }
        for (int x = 0; x < w_; ++x) {
            for (const ObjRun& run : runs_[x]) {
                const auto uh = uniform_wall_h_.find(run.comp);
                if (uh == uniform_wall_h_.end() || run.open_top) continue;
                const bool fs = run.a > 0 && (s_.open[(run.a - 1) * w_ + x] ||
                                              s_.cells[(run.a - 1) * w_ + x].tree >= 0);
                const int wall = find_wall_foot(x, run, run.a);
                if (fs || wall - run.a + 1 != uh->second) continue;
                ++plain_tops_[run.comp][run.a];
                ++plain_feet_[run.comp][wall];
                plain_top_xs_[run.comp][run.a].push_back(x);
                plain_foot_xs_[run.comp][wall].push_back(x);
            }
        }
    }

    static bool on_wall_line(const std::map<int, std::map<int, int>>& lines, int comp, int row) {
        const auto it = lines.find(comp);
        if (it == lines.end()) return false;
        const auto at = it->second.find(row);
        return at != it->second.end() && at->second >= 3;
    }

    // True when `row` has a plain wall line locally near column `x` (within
    // `max_dx` columns), so a divider wall in another room of the same multi-
    // room component cannot poison a curved corner or bedroom wall far away.
    static bool on_local_wall_line(const std::map<int, std::map<int, std::vector<int>>>& xs_map,
                                   int comp, int row, int x, int max_dx) {
        const auto it = xs_map.find(comp);
        if (it == xs_map.end()) return false;
        const auto at = it->second.find(row);
        if (at == it->second.end() || at->second.size() < 3) return false;
        int near_n = 0;
        for (const int cx : at->second) {
            if (std::abs(cx - x) <= max_dx) ++near_n;
        }
        return near_n >= 2;
    }

    // Along the wall both ways, the top row stays level until the wall returns
    // to its plain foot line, turns onto another wall's foot line or ends.
    bool straight_top(int x, const ObjRun& run, int plain_h) const {
        const int foot = run.a + plain_h - 1;
        for (const int dir : {-1, 1}) {
            for (int cx = x + dir; cx >= 0 && cx < w_; cx += dir) {
                bool beside = false, level = false, deep = false;
                for (const ObjRun& o : runs_[cx]) {
                    if (o.comp != run.comp || o.floor != run.floor || o.a > foot || o.b < run.a) continue;
                    beside = true;
                    if (o.a == run.a) {
                        level = true;
                        deep = o.b > foot && !on_wall_line(plain_feet_, run.comp, o.b);
                    }
                }
                if (!beside) break;
                if (!level) return false;
                if (!deep) break;
            }
        }
        return true;
    }

    // A 1-row-deep band on a straight north wall running up to a curved corner,
    // backed directly below by a wall-side .vox prop, keeps the straight wall's
    // top and foot instead of decapitating its top row.
    bool prop_backed_straight_top(int x, const ObjRun& run, int plain_h) const {
        const int foot = run.a + plain_h - 1;
        if (run.b != foot + 1) return false;
        bool plain_side = false;
        int prop_cols = (run.b + 1 < s_.h && s_.cells[(run.b + 1) * w_ + x].prop >= 0) ? 1 : 0;
        for (const int dir : {-1, 1}) {
            for (int cx = x + dir; cx >= 0 && cx < w_; cx += dir) {
                bool beside = false, level = false, deep = false, curved_down = false;
                for (const ObjRun& o : runs_[cx]) {
                    if (o.comp != run.comp || o.floor != run.floor || o.a > foot || o.b < run.a) continue;
                    beside = true;
                    if (o.a == run.a) {
                        level = true;
                        deep = o.b == foot + 1 && !on_wall_line(plain_feet_, run.comp, o.b);
                    } else if (o.a > run.a) {
                        curved_down = true;
                    }
                }
                if (!beside) break;
                if (!level) {
                    if (curved_down) break;
                    return false;
                }
                if (deep) {
                    if (run.b + 1 < s_.h && s_.cells[(run.b + 1) * w_ + cx].prop >= 0) ++prop_cols;
                } else {
                    plain_side = true;
                    break;
                }
            }
        }
        return plain_side && prop_cols >= 2;
    }

    int cell_max_luma(int cx, int cy) const {
        if (!s_.tile_rgb) return -1;
        const WorldCell* wc = s_.world.cell(s_.x0 + cx, s_.y0 + cy);
        if (!wc) return 0;
        int best = 0;
        for (int bg = 0; bg < 4; ++bg) {
            if (!s_.world.world_layer(bg) || s_.world.light_layer(bg) || !wc->entry[bg]) continue;
            const std::uint32_t rgb = s_.tile_rgb[wc->entry[bg] & 0x3FFu];
            const int r = static_cast<int>((rgb >> 16) & 0xFFu);
            const int g = static_cast<int>((rgb >> 8) & 0xFFu);
            const int bl = static_cast<int>(rgb & 0xFFu);
            best = std::max(best, (r + g + bl) / 3);
        }
        return best;
    }

    void write_face(int x, int y, int floor, int top_l, int foot, int bottom_row, int stand) {
        ArtCell& cell = s_.cells[y * w_ + x];
        cell.kind = ArtCell::Face;
        cell.lift = static_cast<std::int8_t>(top_l);
        cell.base = static_cast<std::int8_t>(foot);
        cell.art_base = static_cast<std::int8_t>(floor);
        cell.face_bottom = static_cast<std::int16_t>(s_.y0 + bottom_row);
        cell.stand = static_cast<std::int8_t>(stand);
        cell.stood = true;
    }

    void write_top(int x, int y, int floor, int lvl) {
        ArtCell& cell = s_.cells[y * w_ + x];
        cell.kind = ArtCell::Deco;
        cell.lift = static_cast<std::int8_t>(lvl);
        cell.stand = static_cast<std::int8_t>(s_.open[y * w_ + x] ? floor : lvl);
        cell.stood = true;
    }

    // The wall's top row (trim drawn above its first face row) lies on the wall
    // top, door columns included, so the trim runs level along the whole wall.
    void lay_row_above(int x, int a, int floor, int top_h) {
        if (a == 0 || s_.over_walker[a * w_ + x]) return;
        const int j = (a - 1) * w_ + x;
        if (s_.known[j] && !s_.open[j] && s_.flat(j) && s_.cells[j].lift == floor &&
            s_.cells[j].tree < 0 && !s_.forest_canopy[j]) {
            write_top(x, a - 1, floor, top_h);
        }
    }

    void emit_cliff_ridge_run(int x, std::size_t ri, const ObjRun& run) {
        const int floor = run.floor, a = run.a, b = run.b;
        int band_top = rock_face_top(x, run);
        const auto pit = ridge_plan_.find(run.comp);
        const bool has_plan = pit != ridge_plan_.end();
        const bool flat_mesa = has_plan && pit->second.flat_mesa;
        int height = std::min(b - band_top + 1, HeightModel::kMaxLift - floor);
        if (has_plan) {
            const int target = std::min(pit->second.height, HeightModel::kMaxLift - floor);
            if (b - a + 1 >= target) {
                height = target;
                band_top = b - height + 1;
            } else if (flat_mesa && b - a + 1 >= std::max(3, target - 2)) {
                height = target;
                band_top = a;
            } else {
                height = std::min(height, target);
            }
        }
        if (height < 2) return;
        if (s_.debug) {
            std::fprintf(stderr, "  cliff-ridge x=%d rows %d..%d: %d high with %s\n",
                         s_.x0 + x, s_.y0 + a, s_.y0 + b, height,
                         flat_mesa ? "a flat top" : "back stairs");
        }
        for (int y = a; y < band_top; ++y) {
            // On a thin ridge (no flat plateau top), an extra vertical
            // cliff-wall or canopy-covered row trimmed above the modal
            // band stays off the cap so brow-carving does not punch a
            // hole through the ridge.
            if (!flat_mesa && (s_.cliff_wall[y * w_ + x] || s_.forest_canopy[y * w_ + x])) continue;
            ArtCell& cell = s_.cells[y * w_ + x];
            cell.lift = static_cast<std::int8_t>(floor + height);
            cell.stand = cell.lift;
            if (flat_mesa) s_.mesa_tops.push_back(y * w_ + x);
        }
        // On flat-topped mesas, lift every contiguous blocked floor-art
        // row on the mesa top first, then up to `height` over-walker
        // rim rows behind it (Area 51's mesas: the rim
        // arc the game hides the walker behind). Thin single-face
        // ridges skip this so unrelated over-walker tree canopies
        // behind them stay on the floor.
        int rim = 0, top = 0;
        if (flat_mesa) {
            const int stop_y = ri > 0 ? runs_[x][ri - 1].b + 1 : 0;
            for (int y = a - 1; y >= stop_y; --y) {
                const int i = y * w_ + x;
                if (!s_.known[i] || !s_.free_cell(i) || s_.forest_canopy[i] ||
                    s_.cells[i].lift != floor) {
                    break;
                }
                const bool rim_cell = s_.open[i] && s_.over_walker[i];
                if (!rim_cell && (s_.open[i] || rim > 0)) break;
                if (rim_cell && rim >= height) break;
                s_.cells[i].lift = static_cast<std::int8_t>(floor + height);
                s_.cells[i].stand = static_cast<std::int8_t>(rim_cell ? floor : floor + height);
                if (!rim_cell) s_.mesa_tops.push_back(i);
                if (rim_cell) ++rim;
                ++top;
            }
        }
        const int face_rows = b - band_top + 1;
        const int face_art_base = floor + std::max(0, height - face_rows);
        for (int y = band_top; y <= b; ++y) {
            ArtCell& cell = s_.cells[y * w_ + x];
            cell.kind = ArtCell::Face;
            cell.lift = static_cast<std::int8_t>(floor + height);
            cell.base = static_cast<std::int8_t>(floor);
            cell.art_base = static_cast<std::int8_t>(face_art_base);
            cell.face_bottom = static_cast<std::int16_t>(s_.y0 + b);
            cell.stand = static_cast<std::int8_t>(floor);
            cell.stood = false;
            cell.back_stairs = !flat_mesa && top == 0;
        }
        ++stood_;
    }

    void emit_roofed_box_run(int x, const ObjRun& run, int a) {
        const ObjInfo& object = objects_[run.comp];
        const int floor = run.floor, b = run.b;
        const bool beside = comp_terrain_[run.comp] == kBeside;
        if (beside && object.height <= HeightModel::kPropTiles) return;
        int height = std::min(object.height, HeightModel::kMaxLift - floor);
        // A hall side wall of an indoor room with a uniform wall height
        // shares the room's wall height rather than dropping to its short
        // north-end overhang.
        if (indoors_ && run.over > 0) {
            const auto uh = uniform_wall_h_.find(run.comp);
            if (uh != uniform_wall_h_.end() && uh->second > height &&
                on_wall_line(plain_feet_, run.comp, b) &&
                (b - (a - run.over) + 1) > uh->second) {
                height = std::min(uh->second, HeightModel::kMaxLift - floor);
            }
        }
        const int first = a - run.over;
        const int face_top = std::max(first, b - height + 1);
        objects_[run.comp].front = std::min(objects_[run.comp].front, face_top);
        const int extra = std::max(0, a - height - first);
        const int rows = face_top - first - extra;
        const auto vote = roof_votes_.find(run.comp);
        int climb = 0;
        if (vote != roof_votes_.end() && vote->second > 0 && rows >= 2 &&
            floor + height + rows / 2 <= HeightModel::kMaxRoofLift) {
            climb = rows / 2;
            roofs_[run.comp][x] = {face_top, floor + height, climb, rows - 2 * climb};
        }
        if (s_.debug) {
            std::fprintf(stderr, "  object x=%d rows %d..%d (top from %d): %d high, roof %d up\n",
                         s_.x0 + x, s_.y0 + a, s_.y0 + b, s_.y0 + first, height, climb);
        }
        for (int y = first; y < first + extra; ++y) {
            write_face(x, y, floor, floor + height + climb + extra, floor + height + climb,
                       first + extra - 1, floor);
            s_.cells[y * w_ + x].art_base = static_cast<std::int8_t>(floor + height + climb);
            s_.cells[y * w_ + x].card = true;
        }
        ++stood_;
        for (int y = first + extra; y < face_top; ++y) {
            ArtCell& cell = s_.cells[y * w_ + x];
            if (climb == 0) {
                // A wall behind this object already owns this screen
                // cell's ground/wall face; lift only the over-walker
                // art onto the object's roof so the wall stays intact.
                if (cell.kind == ArtCell::Face) {
                    cell.overhang = static_cast<std::int8_t>(floor + height);
                    continue;
                }
                write_top(x, y, floor, floor + height);
                continue;
            }
            cell.kind = ArtCell::Ramp;
            cell.base = static_cast<std::int8_t>(floor + height);
            cell.lift = static_cast<std::int8_t>(floor + height + climb);
            cell.face_bottom = static_cast<std::int16_t>(s_.y0 + face_top - 1);
            cell.ramp_rows = static_cast<std::int8_t>(rows);
            cell.depth = static_cast<std::int8_t>(std::min(b - a + 1, 127));
            cell.stand = static_cast<std::int8_t>(s_.open[y * w_ + x] ? floor : floor + height + climb);
            cell.stood = true;
        }
        for (int y = face_top; y <= b; ++y) {
            if (s_.cells[y * w_ + x].kind == ArtCell::Face && s_.cells[y * w_ + x].face_bottom < s_.y0 + b) {
                continue;
            }
            write_face(x, y, floor, floor + height, floor, b,
                       (s_.open[y * w_ + x] || y == b) ? floor : floor + height);
        }
    }

    void trim_curved_top(int x, int floor, int& a, int& height, int new_h) {
        const int drop = height - new_h;
        for (int ty = a; ty < a + drop; ++ty) {
            ArtCell& tc = s_.cells[ty * w_ + x];
            tc.kind = ArtCell::Unknown;
            tc.lift = static_cast<std::int8_t>(floor);
            tc.stand = static_cast<std::int8_t>(floor);
            tc.outside = true;
        }
        a += drop;
        height = new_h;
    }

    bool has_adjacent_furniture_front(int x, const ObjRun& run, int a, int plain_h) const {
        for (const int dir : {-1, 1}) {
            for (int step = 1; step <= 4; ++step) {
                const int cx = x + dir * step;
                if (cx < 0 || cx >= w_) break;
                for (const ObjRun& o : runs_[cx]) {
                    if (o.comp == run.comp && o.floor == run.floor &&
                        std::abs(o.a - a) <= 1 && o.b >= o.a + plain_h &&
                        find_wall_foot(cx, o, o.a) == o.a + plain_h - 1) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    void adjust_indoor_wall_height(int x, const ObjRun& run, int& a, int& wall,
                                   int& height, int& prop, int& rim_rows) {
        const auto uh = uniform_wall_h_.find(run.comp);
        if (uh == uniform_wall_h_.end()) return;
        const int floor = run.floor, b = run.b;
        // On the steep outer edge of a curving room wall (no wall run on one side,
        // wall foot already south of the straight foot line), blocked floor cells
        // past `wall` are corner floor margin, not a furniture block sticking out.
        if (prop > 0 && !on_wall_line(plain_feet_, run.comp, wall)) {
            auto has_run = [&](int cx) {
                if (cx < 0 || cx >= w_) return false;
                for (const ObjRun& o : runs_[cx]) {
                    if (o.comp == run.comp && o.floor == floor && o.a <= wall && o.b >= a) {
                        return true;
                    }
                }
                return false;
            };
            if (!has_run(x - 1) || !has_run(x + 1)) prop = 0;
        }
        const auto th = tall_wall_h_.find(run.comp);
        if (th != tall_wall_h_.end() && th->second > prop &&
            height > th->second && height - th->second <= 4) {
            trim_curved_top(x, floor, a, height, th->second);
        } else if (uh->second > prop && height < uh->second &&
                   b - a + 1 >= uh->second &&
                   !on_local_wall_line(plain_top_xs_, run.comp, a, x, 10)) {
            // A curved shoulder column stepped down below plain_tops whose blocked
            // run reaches plain_h rows keeps plain_h height instead of shrinking.
            wall = a + uh->second - 1;
            height = uh->second;
            prop = std::min(HeightModel::kPropTiles, b - wall);
        } else if (uh->second > prop && height > uh->second) {
            const int plain_h = uh->second;
            const int foot_rim = b - plain_h + 1 - a;
            const bool backed_by_prop = b + 1 < s_.h && s_.cells[(b + 1) * w_ + x].prop >= 0;
            int min_plain_top = INT_MAX;
            if (const auto pt = plain_tops_.find(run.comp); pt != plain_tops_.end()) {
                for (const auto& [row_t, cnt_t] : pt->second) {
                    if (cnt_t >= 3 || curved_wings_.count(run.comp) != 0) {
                        min_plain_top = std::min(min_plain_top, row_t);
                    }
                }
            }
            if (on_local_wall_line(plain_foot_xs_, run.comp, b, x, 10) &&
                foot_rim > 0 && foot_rim < plain_h) {
                wall = b;
                prop = 0;
                rim_rows = foot_rim;
                height = plain_h;
            } else if (on_wall_line(plain_tops_, run.comp, a) && straight_top(x, run, plain_h)) {
                wall = a + plain_h - 1;
                height = plain_h;
                prop = std::min(HeightModel::kPropTiles, b - wall);
            } else if (on_wall_line(plain_tops_, run.comp, a) &&
                       (!s_.tile_rgb || cell_max_luma(x, a) >= 65) &&
                       prop_backed_straight_top(x, run, plain_h)) {
                wall = a + plain_h - 1;
                height = plain_h;
                prop = 0;
            } else if (height - plain_h <= 4 && s_.tile_rgb &&
                       (a > min_plain_top || backed_by_prop ||
                        (on_wall_line(plain_tops_, run.comp, a) &&
                         cell_max_luma(x, a) >= 65 &&
                         has_adjacent_furniture_front(x, run, a, plain_h)))) {
                int void_drop = 0;
                while (void_drop < height - plain_h && cell_max_luma(x, a + void_drop) < 65) {
                    ++void_drop;
                }
                if (void_drop > 0) trim_curved_top(x, floor, a, height, height - void_drop);
                if (height > plain_h) {
                    wall = a + plain_h - 1;
                    height = plain_h;
                    bool overlay_below = false;
                    for (int yy = wall + 1; yy <= b; ++yy) {
                        if (s_.overlay[yy * w_ + x]) {
                            overlay_below = true;
                            break;
                        }
                    }
                    const bool keep_furn =
                        !backed_by_prop &&
                        (overlay_below ||
                         (on_wall_line(plain_tops_, run.comp, a) &&
                          has_adjacent_furniture_front(x, run, a, plain_h)));
                    prop = keep_furn ? std::min(HeightModel::kPropTiles, b - wall) : 0;
                }
            } else if (height - plain_h <= 4) {
                trim_curved_top(x, floor, a, height, plain_h);
            }
        }
    }

    LintelInfo find_indoor_door_lintel(int x, const ObjRun& run, int a, int height) const {
        LintelInfo info;
        const int b = run.b, floor = run.floor;
        constexpr int kLintelScan = 6;
        constexpr int kMaxRecess = 7;
        int lw = -1, rw = -1, lx = -1, rx = -1;
        auto is_stepping_corner_recess = [&](int cx, const ObjRun& o) -> bool {
            if (o.a != a || !on_wall_line(plain_tops_, run.comp, a)) return false;
            if (on_wall_line(plain_feet_, run.comp, o.b)) return false;
            return has_door_below(cx, o.b);
        };
        for (int step = 1; step <= kLintelScan && x - step >= 0; ++step) {
            bool same_recess = false;
            for (const ObjRun& o : runs_[x - step]) {
                if (o.comp != run.comp || o.floor != floor || std::abs(o.a - a) > 1) continue;
                const bool plain_wall_foot = on_wall_line(plain_feet_, run.comp, o.b);
                const bool recess_col =
                    !plain_wall_foot &&
                    (is_doorway_recess(x - step, o, run.comp, floor) ||
                     is_stepping_corner_recess(x - step, o));
                if (o.b > b && o.b - b <= kMaxRecess && !recess_col) {
                    lw = find_wall_foot(x - step, o, o.a);
                    lx = x - step;
                    break;
                }
                if (o.b <= b + 1 || recess_col) same_recess = true;
            }
            if (lw >= 0 || !same_recess) break;
        }
        for (int step = 1; step <= kLintelScan && x + step < w_; ++step) {
            bool same_recess = false;
            for (const ObjRun& o : runs_[x + step]) {
                if (o.comp != run.comp || o.floor != floor || std::abs(o.a - a) > 1) continue;
                const bool plain_wall_foot = on_wall_line(plain_feet_, run.comp, o.b);
                const bool recess_col =
                    !plain_wall_foot &&
                    (is_doorway_recess(x + step, o, run.comp, floor) ||
                     is_stepping_corner_recess(x + step, o));
                if (o.b > b && o.b - b <= kMaxRecess && !recess_col) {
                    rw = find_wall_foot(x + step, o, o.a);
                    rx = x + step;
                    break;
                }
                if (o.b <= b + 1 || recess_col) same_recess = true;
            }
            if (rw >= 0 || !same_recess) break;
        }
        if (lw > b && rw > b && std::abs(lw - rw) <= 1 &&
            (rx - lx - 1) <= kLintelScan && std::min(lw, rw) - b <= kMaxRecess) {
            info.wall = std::min(lw, rw);
            info.lx = lx;
            info.rx = rx;
            info.height = std::min(info.wall - a + 1, HeightModel::kMaxLift - floor);
            const auto th = tall_wall_h_.find(run.comp);
            const auto uh = uniform_wall_h_.find(run.comp);
            const int tier_h =
                (th != tall_wall_h_.end() && info.height >= th->second)
                    ? th->second
                    : (uh != uniform_wall_h_.end() ? uh->second : 0);
            if (tier_h > height && tier_h < info.height) info.height = tier_h;
        } else if ((lw > b) != (rw > b) && on_wall_line(plain_tops_, run.comp, a)) {
            // A stair or doorway opening tucked into a north alcove's corner
            // keeps the north wall's level roof instead of stepping down diagonally.
            const int flank_w = lw > b ? lw : rw;
            const int edge_dir = lw > b ? 1 : -1;
            int ex = x;
            bool corner_rim = false;
            for (int step = 0; step <= 4; ++step) {
                const int cx = x + edge_dir * step;
                if (cx < 0 || cx >= w_) break;
                bool has_same_top = false, has_over_col = false;
                for (const ObjRun& o : runs_[cx]) {
                    if (o.comp == run.comp && o.floor == floor && o.a == a && o.b <= flank_w) {
                        has_same_top = true;
                        int ov = 0;
                        for (int oy = o.a; oy <= std::min(s_.h - 1, flank_w); ++oy) {
                            if (s_.overlay[oy * w_ + cx]) ++ov;
                        }
                        if (ov >= 4) has_over_col = true;
                    }
                }
                if (!has_same_top) break;
                ex = cx;
                if (has_over_col) {
                    bool next_same_top = false;
                    const int nx = cx + edge_dir;
                    if (nx >= 0 && nx < w_) {
                        for (const ObjRun& o : runs_[nx]) {
                            if (o.comp == run.comp && o.floor == floor && o.a <= a + 1) {
                                next_same_top = true;
                            }
                        }
                    }
                    if (!next_same_top) {
                        corner_rim = true;
                        break;
                    }
                }
            }
            if (corner_rim && flank_w - b <= 4 && std::abs(ex - (lw > b ? lx : rx)) <= 5) {
                info.wall = flank_w;
                info.height = std::min(info.wall - a + 1, HeightModel::kMaxLift - floor);
            }
        }
        return info;
    }

    // A room wall stopped short by a freestanding furniture prop's clear box
    // still runs down to the flanking walls' foot on blocked cells behind the prop.
    void extend_wall_behind_prop(int x, const ObjRun& run, int a, int& wall, int& height) {
        const int b = run.b, floor = run.floor;
        const std::int16_t prop_id = s_.cells[(b + 1) * w_ + x].prop;
        constexpr int kPropWallScan = 6;
        constexpr int kMaxPropOverlap = 3;
        int lw = -1, rw = -1, la = -1, ra = -1;
        for (int step = 1; step <= kPropWallScan && x - step >= 0; ++step) {
            bool same_gap = false;
            for (const ObjRun& o : runs_[x - step]) {
                if (o.comp != run.comp || o.floor != floor || std::abs(o.a - a) > 1) continue;
                const int wf = find_wall_foot(x - step, o, o.a);
                if (wf > b && wf - b <= kMaxPropOverlap) {
                    lw = wf;
                    la = o.a;
                    break;
                }
                if (step == 1 && wf == b && o.a == a - 1) {
                    lw = wf;
                    la = o.a;
                    break;
                }
                if (o.b <= b && o.b + 1 < s_.h && s_.cells[(o.b + 1) * w_ + (x - step)].prop >= 0) {
                    same_gap = true;
                }
            }
            if (lw >= 0 || !same_gap) break;
        }
        for (int step = 1; step <= kPropWallScan && x + step < w_; ++step) {
            bool same_gap = false;
            for (const ObjRun& o : runs_[x + step]) {
                if (o.comp != run.comp || o.floor != floor || std::abs(o.a - a) > 1) continue;
                const int wf = find_wall_foot(x + step, o, o.a);
                if (wf > b && wf - b <= kMaxPropOverlap) {
                    rw = wf;
                    ra = o.a;
                    break;
                }
                if (step == 1 && wf == b && o.a == a - 1) {
                    rw = wf;
                    ra = o.a;
                    break;
                }
                if (o.b <= b && o.b + 1 < s_.h && s_.cells[(o.b + 1) * w_ + (x + step)].prop >= 0) {
                    same_gap = true;
                }
            }
            if (rw >= 0 || !same_gap) break;
        }
        if (lw > b && rw > b && std::abs(lw - rw) <= 2) {
            const int target = std::min(lw, rw);
            const bool prop_extends_past =
                target + 1 < s_.h && s_.cells[(target + 1) * w_ + x].prop == prop_id;
            const bool blocked_wall_row =
                lw == rw && target - b <= 2 && !s_.open[target * w_ + x];
            bool ok = target - b <= kMaxPropOverlap && (prop_extends_past || blocked_wall_row);
            for (int y = b + 1; ok && y <= target; ++y) {
                if (s_.cells[y * w_ + x].prop != prop_id) ok = false;
            }
            if (ok) {
                wall = target;
                height = std::min(wall - a + 1, HeightModel::kMaxLift - floor);
                for (int y = b + 1; y <= wall; ++y) clear_prop_cells_.push_back(y * w_ + x);
            }
        } else if (lw >= b && rw >= b && std::max(lw, rw) > b && std::abs(lw - rw) <= 2 &&
                   la >= 0 && ra >= 0 && ((la < a && a < ra) || (ra < a && a < la))) {
            const auto uh_c = uniform_wall_h_.find(run.comp);
            const int target =
                (uh_c != uniform_wall_h_.end() && uh_c->second > height)
                    ? (a + uh_c->second - 1)
                    : ((lw + rw) / 2);
            bool ok = target > b && target - b <= 2 && target <= std::max(lw, rw) &&
                      target >= std::min(lw, rw);
            for (int y = b + 1; ok && y <= target; ++y) {
                if (s_.cells[y * w_ + x].prop != prop_id || s_.open[y * w_ + x]) ok = false;
            }
            if (ok) {
                wall = target;
                height = std::min(wall - a + 1, HeightModel::kMaxLift - floor);
                for (int y = b + 1; y <= wall; ++y) clear_prop_cells_.push_back(y * w_ + x);
            }
        }
    }

    void emit_doorway_or_wall(int x, const ObjRun& run, int a, int wall, int height,
                              int prop, int rim_rows) {
        const int b = run.b, floor = run.floor;
        auto rock_without_arch = [&]() {
            int rock = 0;
            for (int y = a; y <= b; ++y) rock += s_.cliff_wall[y * w_ + x];
            if (rock * 2 <= b - a + 1) return false;
            for (int y = std::max(a, b - 1); y <= b; ++y) {
                if (s_.over_walker[y * w_ + x]) return false;
            }
            return true;
        };
        LintelInfo lintel;
        if (indoors_ && prop == 0 && rim_rows == 0 && has_door_below(x, b) && !rock_without_arch()) {
            lintel = find_indoor_door_lintel(x, run, a, height);
        }
        if (lintel.wall < 0 && indoors_ && prop == 0 && rim_rows == 0 &&
            b + 1 < s_.h && s_.cells[(b + 1) * w_ + x].prop >= 0) {
            extend_wall_behind_prop(x, run, a, wall, height);
        }
        auto recess_all_own_art = [&]() {
            if (lintel.wall <= b || lintel.lx < 0 || lintel.rx < 0) return false;
            for (int cx = lintel.lx + 1; cx < lintel.rx; ++cx) {
                int cb = -1;
                for (const ObjRun& o : runs_[cx]) {
                    if (o.comp == run.comp && o.floor == floor &&
                        std::abs(o.a - a) <= 1 && o.b < lintel.wall) {
                        cb = o.b;
                        break;
                    }
                }
                if (cb < 0 || !own_threshold_art(cx, cb, lintel.wall)) return false;
            }
            return true;
        };
        int arch_overlay_rows = 0;
        bool any_recess_overlay = false;
        for (int y = a; y <= b; ++y) {
            if (s_.overlay[y * w_ + x]) {
                any_recess_overlay = true;
                if (y > a) ++arch_overlay_rows;
            }
        }
        const int opening = lintel.wall - b;
        auto layered_flight = [&]() {
            if (!s_.tile_rgb || opening < 2 || lintel.lx < 0 || lintel.rx < 0 ||
                b - opening <= a || lintel.rx - lintel.lx < 3) {
                return false;
            }
            for (int cx = lintel.lx + 1; cx < lintel.rx; ++cx) {
                int prev = -1;
                for (int cy = b - opening + 1; cy <= lintel.wall; ++cy) {
                    const int j = cy * w_ + cx;
                    if (!s_.overlay[j] || s_.over_walker[j] || !s_.art[j] ||
                        (s_.open[j] != 0) != (cy > b)) {
                        return false;
                    }
                    const auto rgb = s_.tile_rgb[(s_.art[j] - 1) & 0x3FFu];
                    const int brightness = static_cast<int>((rgb >> 16) & 255) +
                                           static_cast<int>((rgb >> 8) & 255) +
                                           static_cast<int>(rgb & 255);
                    if (tile_opacity(rgb) != 64 || (cy <= b && brightness <= prev) ||
                        (cy > b && brightness < prev)) {
                        return false;
                    }
                    if (cy <= b) prev = brightness;
                }
            }
            return true;
        };
        const bool flight = layered_flight();
        const bool own_art = arch_overlay_rows < 2 && recess_all_own_art();
        const bool walk_in_door =
            own_art && (lintel.wall - b >= b - a + 1 || (!any_recess_overlay && lintel.wall - b >= 2));
        const int stair_rows = flight ? 2 * opening : lintel.wall - a;
        const int stair_climb = std::min(stair_rows / 2, lintel.height - 2);
        if (walk_in_door) {
            for (int y = a; y <= lintel.wall; ++y) {
                write_face(x, y, floor, floor + lintel.height, floor, lintel.wall, floor);
            }
            lay_row_above(x, a, floor, floor + lintel.height);
            if (s_.debug) {
                std::fprintf(stderr, "  walk-in door x=%d rows %d..%d\n", s_.x0 + x, s_.y0 + a,
                             s_.y0 + lintel.wall);
            }
        } else if ((flight || own_art) && stair_climb >= 2) {
            const int depth = stair_rows - stair_climb;
            const int header = lintel.wall - stair_rows;
            for (int y = a; y <= header; ++y) {
                write_face(x, y, floor, floor + lintel.height, floor + stair_rows, lintel.wall, floor);
                s_.cells[y * w_ + x].card = true;
            }
            for (int y = header + 1; y <= lintel.wall; ++y) {
                ArtCell& cell = s_.cells[y * w_ + x];
                cell.kind = ArtCell::Ramp;
                cell.lift = static_cast<std::int8_t>(floor + stair_climb);
                cell.base = static_cast<std::int8_t>(floor);
                cell.face_bottom = static_cast<std::int16_t>(s_.y0 + lintel.wall);
                cell.ramp_rows = static_cast<std::int8_t>(stair_rows);
                cell.stair_depth = static_cast<std::int8_t>(depth);
                cell.stand = cell.lift;
                cell.stood = false;
                cell.card = false;
            }
            if (s_.debug) {
                std::fprintf(stderr, "  stairwell x=%d rows %d..%d: climb %d, depth %d\n", s_.x0 + x,
                             s_.y0 + header + 1, s_.y0 + lintel.wall, stair_climb, depth);
            }
        } else if (lintel.wall > b) {
            for (int y = a; y <= b; ++y) {
                write_face(x, y, floor, floor + lintel.height, floor + opening, lintel.wall, floor);
                s_.cells[y * w_ + x].card = true;
            }
        } else {
            for (int y = a; y < a + rim_rows; ++y) write_top(x, y, floor, floor + height);
            for (int y = a + rim_rows; y <= wall - prop; ++y) {
                write_face(x, y, floor, floor + height, floor + prop, wall,
                           (s_.open[y * w_ + x] || y == wall) ? floor : floor + (wall - y) + 1);
            }
            for (int y = wall - prop + 1; y <= b - prop; ++y) write_top(x, y, floor, floor + prop);
            if (rim_rows == 0) lay_row_above(x, a, floor, floor + height);
        }
    }

    void stand_single_run(int x, std::size_t ri) {
        const ObjRun& run = runs_[x][ri];
        if (static_cast<std::size_t>(run.comp) < void_flank_.size() &&
            void_flank_[static_cast<std::size_t>(run.comp)]) {
            return;  // drop_void_flanks shapes it
        }
        const ObjInfo& object = objects_[run.comp];
        const int floor = run.floor;
        int a = run.a;
        const int b = run.b;
        if (is_cliff_ridge(run.comp)) {
            emit_cliff_ridge_run(x, ri, run);
            return;
        }
        const bool free_standing =
            a > 0 && (s_.open[(a - 1) * w_ + x] || s_.cells[(a - 1) * w_ + x].tree >= 0);
        const bool aligned_box = box_cont_[x][ri] != 0;
        if (object.canopy) {
            if (s_.debug) {
                std::fprintf(stderr, "  canopy x=%d rows %d..%d: tree, not wall\n",
                             s_.x0 + x, s_.y0 + a, s_.y0 + b);
            }
            return;
        }
        if (!s_.room && free_standing && object.height == 0) return;
        const bool beside = comp_terrain_[run.comp] == kBeside;
        if (object.height > 0 && (run.over > 0 || free_standing || aligned_box)) {
            emit_roofed_box_run(x, run, a);
            return;
        }
        if (!s_.room && !free_standing) {
            int tallest = INT_MAX;
            for (const int cx : {x - 1, x + 1}) {
                if (cx < 0 || cx >= w_) continue;
                for (const ObjRun& other : runs_[cx]) {
                    if (other.comp == run.comp && other.floor == floor && std::abs(other.b - b) <= 1) {
                        tallest = std::min(tallest, other.a);
                    }
                }
            }
            if (tallest != INT_MAX && a < tallest) a = tallest;
        }
        int wall = find_wall_foot(x, run, a);
        int height = 0, prop = 0, rim_rows = 0;
        if (free_standing) {
            wall = a - 1;
            prop = std::min(HeightModel::kPropTiles, std::max(1, b - a));
        } else {
            height = wall - a + 1;
            prop = std::min(HeightModel::kPropTiles, b - wall);
            const int depth = b - wall, drawn_up = wall - run.own + 1;
            if (run.own > a && depth >= HeightModel::kPropTiles && drawn_up > depth && drawn_up < height) {
                prop = drawn_up;
            }
            if (height <= prop) {
                wall = b;
                height = b - a + 1;
                prop = 0;
            }
            if (!run.open_top) {
                adjust_indoor_wall_height(x, run, a, wall, height, prop, rim_rows);
            }
            if (floor + height > HeightModel::kMaxLift) {
                a += floor + height - HeightModel::kMaxLift;
                height = HeightModel::kMaxLift - floor;
            }
            if (height <= 0) return;
            if (run.open_top) {
                const auto& [longer, shorter] = open_runs_[find_group(run.comp)];
                if (longer >= shorter) return;
            }
            if ((!s_.room || beside) && prop == 0 && height <= HeightModel::kPropTiles) return;
            if (!s_.room && beside && prop == 0 && object.x_max == object.x_min) return;
            // A 1-column-wide outdoor strip of explicit cliff-wall tiles with
            // no over-walker canopy or solid prop body is a side riverbank /
            // cliff flank the terrain solver already placed, not a standalone pillar.
            if (!s_.room && prop == 0 && object.x_max == object.x_min && run.over == 0) {
                bool all_cliff = true;
                for (int y = a; y <= wall && all_cliff; ++y) {
                    if (!s_.cliff_wall[y * w_ + x]) all_cliff = false;
                }
                if (all_cliff) return;
            }
        }
        ++stood_;
        if (s_.debug) {
            std::fprintf(stderr, "  stand x=%d rows %d..%d: wall foot %d height %d, block %d high\n",
                         s_.x0 + x, s_.y0 + a, s_.y0 + b, s_.y0 + wall, height, prop);
        }
        if (s_.cells[b * w_ + x].lit_exit) {
            int foot = b;
            while (foot + 1 < s_.h && s_.cells[(foot + 1) * w_ + x].lit_exit) ++foot;
            const int rise = std::min(foot - a + 1, HeightModel::kMaxLift - floor);
            for (int y = a; y <= foot; ++y) {
                write_face(x, y, floor, floor + rise, floor, foot, floor);
                s_.cells[y * w_ + x].lit_exit = true;
            }
            return;
        }
        if (free_standing) {
            for (int y = a; y <= b - prop; ++y) write_top(x, y, floor, floor + prop);
        } else {
            emit_doorway_or_wall(x, run, a, wall, height, prop, rim_rows);
        }
        if (prop > 0) {
            for (int y = b - prop + 1; y <= b; ++y) {
                write_face(x, y, floor, floor + prop, floor, b,
                           (s_.open[y * w_ + x] || y == b) ? floor : floor + prop);
            }
        }
    }

    int run() {
        trim_forest_canopy_runs();
        group_open_runs();
        propagate_box_continuations();
        plan_cliff_ridges();
        detect_indoor_wall_heights();
        stood_ = drop_void_flanks(s_, comp_, void_flank_) > 0 ? 1 : 0;
        for (int x = 0; x < w_; ++x) {
            for (std::size_t ri = 0; ri < runs_[x].size(); ++ri) {
                stand_single_run(x, ri);
            }
        }
        for (const int idx : clear_prop_cells_) s_.cells[idx].prop = -1;
        return stood_;
    }
};

int stand_object_runs(ObjectsState& s, const std::vector<int>& comp,
                      const std::vector<std::uint8_t>& comp_terrain,
                      std::vector<std::vector<ObjRun>>& runs,
                      std::map<int, ObjInfo>& objects,
                      std::map<int, std::map<int, RoofColumn>>* roofs_out) {
    return StandRunsState(s, comp, comp_terrain, runs, objects, *roofs_out).run();
}

// A stack of props can cover the entire foot of a wall at a room's
// outer edge. Continue two matching columns under the uninterrupted rim
// while every missing row is blocked and the prop reaches the foot.
void complete_wall_behind_props(ObjectsState& s) {
    if (s.prop_clears.empty()) return;
    const int w = s.w;
    for (int i = 0; i < s.n; ++i) {
        const ArtCell& top = s.cells[i];
        if (!top.stood || top.kind != ArtCell::Face || top.card || !s.over_walker[i]) continue;
        const int x = i % w, y = i / w, foot = top.face_bottom - s.y0;
        if (foot < y + 4 || foot >= s.h || foot - y + 1 != top.lift - top.art_base) continue;
        for (const int d : {-1, 1}) {
            if (x - d < 0 || x - d >= w) continue;
            const ArtCell& beside = s.cells[i - d];
            if (!beside.stood || beside.card || beside.face_bottom != top.face_bottom ||
                beside.lift != top.lift || !s.over_walker[i - d]) continue;
            for (int cx = x + d; cx >= 0 && cx < w; cx += d) {
                const int foot_prop = s.cells[foot * w + cx].prop;
                if (!s.over_walker[y * w + cx] || foot_prop < 0) break;
                // A deep model (a tank in a recess of the rock)
                // stands on that foot: the wall beside it ends there.
                if (s.prop_clears[static_cast<std::size_t>(foot_prop)].in_body(s.x0 + cx, s.y0 + foot)) {
                    break;
                }
                bool blocked = true;
                for (int cy = y; cy <= foot; ++cy) {
                    const int j = cy * w + cx;
                    if (s.outside[j] || s.cells[j].card || (cy > y && s.over_walker[j]) ||
                        s.world.walk(s.x0 + cx, s.y0 + cy) != Walk::Blocked) {
                        blocked = false;
                        break;
                    }
                }
                if (!blocked) break;
                for (int cy = y; cy <= foot; ++cy) {
                    ArtCell& cell = s.cells[cy * w + cx];
                    cell.kind = ArtCell::Face;
                    cell.lift = top.lift;
                    cell.base = cell.art_base = cell.stand = top.art_base;
                    cell.face_bottom = top.face_bottom;
                    cell.stood = true;
                    cell.prop = -1;
                }
            }
        }
    }
}

// Fully-open indoor doorways (e.g. Capsule Corp hallway arches whose threshold
// is walkable all the way up under a BG1 arch lintel) have no blocked wall run
// in collect_column_runs. Bridge any <= 4-column gap flanked by matching stood
// walls with a flush hanging lintel card over the open doorway.
void stand_indoor_doorway_lintels(ObjectsState& s) {
    const bool indoors = std::find(s.outside.begin(), s.outside.end(), 1) != s.outside.end();
    if (!indoors) return;
    const int w = s.w, h = s.h;
    for (int y_foot = 4; y_foot < h; ++y_foot) {
        for (int x = 1; x + 1 < w; ++x) {
            const ArtCell& left = s.cells[y_foot * w + (x - 1)];
            if (!left.stood || left.kind != ArtCell::Face || left.card ||
                left.face_bottom != s.y0 + y_foot || left.lift - left.base < 5) {
                continue;
            }
            const int wall_h = left.lift - left.base;
            const int top_y = y_foot - wall_h + 1;
            if (top_y < 0) continue;
            // Scan across an open doorway gap up to 4 columns wide.
            int xr = x;
            while (xr < w && xr - x < 4) {
                const ArtCell& c = s.cells[y_foot * w + xr];
                if (!s.open[y_foot * w + xr] || c.stood || c.lift != left.base) break;
                ++xr;
            }
            if (xr == x || xr >= w) continue;
            const ArtCell& right = s.cells[y_foot * w + xr];
            if (!right.stood || right.kind != ArtCell::Face || right.card ||
                right.face_bottom != s.y0 + y_foot || right.lift != left.lift ||
                right.base != left.base) {
                continue;
            }
            for (int gx = x; gx < xr; ++gx) {
                int sb = -1;
                for (int y = top_y; y < y_foot; ++y) {
                    const int i = y * w + gx;
                    if (s.overlay[i]) sb = y;
                }
                if (sb < top_y) continue;
                const int opening = y_foot - sb;
                if (opening < 2) continue;
                for (int y = top_y; y <= sb; ++y) {
                    ArtCell& cell = s.cells[y * w + gx];
                    cell.kind = ArtCell::Face;
                    cell.lift = left.lift;
                    cell.base = static_cast<std::int8_t>(left.base + opening);
                    cell.art_base = left.base;
                    cell.face_bottom = static_cast<std::int16_t>(s.y0 + y_foot);
                    cell.stand = left.base;
                    cell.stood = true;
                    cell.card = true;
                }
            }
            x = xr;
        }
    }
}

// Outdoor/dome N-S hedges and fences that run continuously south into `outside`
// (or a blocked over-walker border rim touching `outside`) never have an open
// tile directly south of them, so collect_column_runs skips them. Lift any such
// blocked non-floor strip whose north edge carries an open over-walker overhang.
int stand_south_terminated_hedges(ObjectsState& s, const std::vector<int>& comp,
                                  const std::vector<std::uint8_t>& comp_terrain) {
    if (s.room) return 0;
    const int w = s.w, h = s.h, n = s.n;
    auto ends_at_border = [&](int x, int y) -> bool {
        for (int dy = 0; dy <= 2 && y + dy < h; ++dy) {
            const int k = (y + dy) * w + x;
            if (s.outside[k] || !s.known[k]) return true;
            if (s.open[k]) return false;
            if (s.blocked[k] && s.over_walker[k]) continue;
            return false;
        }
        return y >= h - 1;
    };
    struct Strip {
        int x = 0, a = 0, b = 0, floor = 0, over = 0;
    };
    std::vector<Strip> strips;
    std::vector<int> cell_strip(static_cast<std::size_t>(n), -1);
    for (int x = 0; x < w; ++x) {
        for (int a = 1; a < h; ++a) {
            const int i = a * w + x;
            if (!s.known[i] || !s.blocked[i] || s.over_walker[i] || !s.flat(i) ||
                s.cells[i].stood || s.cells[i].tree >= 0 || s.cells[i].prop >= 0 ||
                s.art[i] == 0 || s.floor_art[s.art[i]] != 0) {
                continue;
            }
            const int prev = (a - 1) * w + x;
            if (!s.open[prev] || !s.flat(prev)) continue;
            if (comp[i] < 0 || comp_terrain[comp[i]] != kFree) continue;
            const int floor = s.cells[prev].lift;
            if (s.cells[i].lift != floor) continue;
            int b = a;
            while (b + 1 < h) {
                const int j = (b + 1) * w + x;
                if (!s.known[j] || !s.blocked[j] || s.over_walker[j] || !s.flat(j) ||
                    s.cells[j].stood || s.cells[j].tree >= 0 || s.cells[j].prop >= 0 ||
                    s.cells[j].lift != floor || s.art[j] == 0 || s.floor_art[s.art[j]] != 0) {
                    break;
                }
                ++b;
            }
            if (b - a + 1 < 2 || !ends_at_border(x, b + 1)) {
                a = b;
                continue;
            }
            int over = 0;
            for (int rr = a - 1; rr >= 0 && over < HeightModel::kPropTiles; --rr) {
                const int j = rr * w + x;
                if (!s.known[j] || !s.open[j] || !s.over_walker[j] || !s.flat(j) ||
                    s.cells[j].lift != floor || s.cells[j].tree >= 0 || s.cells[j].stood) {
                    break;
                }
                ++over;
            }
            const int sid = static_cast<int>(strips.size());
            strips.push_back({x, a, b, floor, over});
            for (int y = a; y <= b; ++y) cell_strip[static_cast<std::size_t>(y * w + x)] = sid;
            a = b;
        }
    }
    if (strips.empty()) return 0;

    // Group 4-adjacent strips; only stand groups confirmed by >= 2 columns with an
    // over-walker north overhang (distinguishing real hedges from flat border art).
    std::vector<int> parent(strips.size());
    for (std::size_t i = 0; i < strips.size(); ++i) parent[i] = static_cast<int>(i);
    auto find = [&](int g) {
        while (parent[static_cast<std::size_t>(g)] != g) {
            const int up = parent[static_cast<std::size_t>(g)];
            parent[static_cast<std::size_t>(g)] = parent[static_cast<std::size_t>(up)];
            g = up;
        }
        return g;
    };
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x + 1 < w; ++x) {
            const int sa = cell_strip[static_cast<std::size_t>(y * w + x)];
            const int sb = cell_strip[static_cast<std::size_t>(y * w + x + 1)];
            if (sa >= 0 && sb >= 0 && strips[sa].floor == strips[sb].floor) {
                parent[static_cast<std::size_t>(find(sa))] = find(sb);
            }
        }
    }
    std::map<int, int> over_cols, max_over;
    for (std::size_t i = 0; i < strips.size(); ++i) {
        if (strips[i].over > 0) {
            const int r = find(static_cast<int>(i));
            ++over_cols[r];
            max_over[r] = std::max(max_over[r], strips[i].over);
        }
    }
    int stood = 0;
    for (std::size_t i = 0; i < strips.size(); ++i) {
        const int r = find(static_cast<int>(i));
        if (over_cols[r] < 2) continue;
        const Strip& st = strips[i];
        const int lift_h = std::clamp(max_over[r], 1, HeightModel::kPropTiles);
        const int first = st.a - st.over;
        for (int y = first; y <= st.b; ++y) {
            ArtCell& cell = s.cells[static_cast<std::size_t>(y * w + st.x)];
            cell.kind = ArtCell::Deco;
            cell.lift = static_cast<std::int8_t>(st.floor + lift_h);
            cell.stand = static_cast<std::int8_t>(s.open[y * w + st.x] ? st.floor : st.floor + lift_h);
            cell.stood = true;
        }
        if (s.debug) {
            std::fprintf(stderr, "  hedge x=%d rows %d..%d (over %d): %d high\n",
                         s.x0 + st.x, s.y0 + st.a, s.y0 + st.b, st.over, lift_h);
        }
        ++stood;
    }
    return stood;
}

// An indoor post drawn over the walker on the walkable band along the map's
// south edge (the dojo ring's two front posts, 1 tile wide and 5
// rows tall over open floor) stands at that edge: the walker passes north of
// its foot, never through it, so it is an upright post rather than ground art.
// Only a lone 1-tile column whose run reaches the end of the map stands; wider
// over-walker art there is a canopy and stays flat.
int stand_map_edge_posts(ObjectsState& s) {
    if (std::find(s.outside.begin(), s.outside.end(), 1) == s.outside.end()) return 0;
    constexpr int kMinPostRows = 3;
    constexpr int kMaxPostRows = 8;
    const int w = s.w, h = s.h;
    auto post_cell = [&](int x, int y) {
        if (x < 0 || x >= w || y < 0 || y >= h) return false;
        const int k = y * w + x;
        return s.known[k] && s.open[k] && s.over_walker[k] && s.free_cell(k) && s.cells[k].prop < 0 &&
               s.art[k] != 0;
    };
    int stood = 0;
    for (int x = 0; x < w; ++x) {
        for (int a = 0; a < h; ++a) {
            if (!post_cell(x, a) || post_cell(x, a - 1)) continue;
            int b = a;
            while (post_cell(x, b + 1)) ++b;
            const int rows = b - a + 1;
            const bool map_end = b + 1 >= h || !s.known[(b + 1) * w + x];
            if (!map_end || rows < kMinPostRows || rows > kMaxPostRows) {
                a = b;
                continue;
            }
            int lone = 0;
            for (int y = a; y <= b; ++y) {
                if (!post_cell(x - 1, y) && !post_cell(x + 1, y)) ++lone;
            }
            const int floor = s.cells[a * w + x].lift;
            bool level = true;
            for (int y = a; y <= b; ++y) level = level && s.cells[y * w + x].lift == floor;
            if (lone < rows - 1 || !level || floor + rows > HeightModel::kMaxLift) {
                a = b;
                continue;
            }
            for (int y = a; y <= b; ++y) {
                ArtCell& cell = s.cells[y * w + x];
                cell.kind = ArtCell::Face;
                cell.lift = static_cast<std::int8_t>(floor + rows);
                cell.base = static_cast<std::int8_t>(floor);
                cell.art_base = static_cast<std::int8_t>(floor);
                cell.face_bottom = static_cast<std::int16_t>(s.y0 + b);
                cell.stand = static_cast<std::int8_t>(floor);
                cell.stood = true;
            }
            if (s.debug) {
                std::fprintf(stderr, "  map-edge post x=%d rows %d..%d: %d high\n", s.x0 + x, s.y0 + a,
                             s.y0 + b, rows);
            }
            ++stood;
            a = b;
        }
    }
    return stood;
}

// BG layers whose art at cell (x, y) is an eave: those drawn over the walker,
// else any non-ground world layer.
unsigned eave_art_layers(const ObjectsState& s, int x, int y) {
    const WorldCell* c = s.world.cell(s.x0 + x, s.y0 + y);
    unsigned over = 0, any = 0;
    for (int bg = 0; c && bg < 4; ++bg) {
        if (bg == s.ground || !s.world.world_layer(bg) || s.world.light_layer(bg) || !c->entry[bg]) {
            continue;
        }
        any |= 1u << bg;
        if (s.world.over_layer(bg)) over |= 1u << bg;
    }
    return over ? over : any;
}

// Widest walkable gap in a wall still read as a doorway under its cap.
constexpr int kMaxDoorway = 6;

// A wall's cap drawn on across a walkable gap in it (a doorway:
// West City's walls carry their cap and cream band over the door) is the
// wall's top bridging the gap: the eave rows sa..sb at column x lie flat at
// the wall's top (eave treads, drawn over the gap's own footprint rows
// sb+1..sb+rise) when the rows under them are open floor and the nearest
// standing columns on both sides are faces of that same top and footprint.
// Without this the art stood as a box behind the door, walling off the
// ground the walker reaches through it.
bool doorway_lintel(ObjectsState& s, const std::map<int, std::vector<int>>& by_column, int x, int sa,
                    int sb, int top_level, int floor) {
    const int w = s.w, rise = top_level - floor;
    if (rise <= 0 || sb + rise >= s.h) return false;
    for (int y = sb + 1; y <= sb + rise; ++y) {
        const int j = y * w + x;
        if (!s.open[j] || s.cells[j].stood) return false;
    }
    auto jamb = [&](int step) {
        int xx = x + step;
        for (int k = 0; k < kMaxDoorway && xx >= 0 && xx < w; ++k, xx += step) {
            if (by_column.count(xx)) continue;
            const ArtCell& c = s.cells[(sb + 1) * w + xx];
            return c.stood && c.kind == ArtCell::Face && c.lift == top_level &&
                   c.face_bottom == s.y0 + sb + rise;
        }
        return false;
    };
    if (!jamb(-1) || !jamb(1)) return false;
    for (int y = sa; y <= sb; ++y) {
        const unsigned layers = eave_art_layers(s, x, y);
        if (!layers) continue;
        ArtCell& cell = s.cells[y * w + x];
        cell.eave = ArtCell::EaveTread;
        cell.eave_lift = static_cast<std::int8_t>(top_level);
        cell.eave_layers = static_cast<std::uint8_t>(layers);
        cell.stood = true;
        cell.stand = static_cast<std::int8_t>(floor);
    }
    return true;
}

// A mesa's top runs on past the columns its face spans: blocked ground-layer
// art with nothing drawn over it, joined to the top beside the face, is
// the same plateau seen from above (the unwalkable ledge east of a
// summit trail, behind the rock face rising from the trail, lay at the
// trail's level with only the face's own columns above it). It rises to the
// top's level. A spread larger than a plateau is a blocked meadow and stays.
void spread_mesa_tops(ObjectsState& s) {
    const int w = s.w, h = s.h, n = s.n;
    constexpr int kMaxPlateauCells = 640;
    std::vector<std::uint8_t> done(static_cast<std::size_t>(n), 0);
    std::vector<int> members, stack;
    int spread = 0;
    const std::vector<int> tops = s.mesa_tops;
    for (const int m : tops) {
        const int level = s.cells[m].lift;
        auto plateau = [&](int i) {
            const ArtCell& c = s.cells[i];
            return s.known[i] && !s.outside[i] && !s.open[i] && s.blocked[i] && !done[i] && c.tree < 0 &&
                   c.prop < 0 && !s.forest_canopy[i] && !s.cliff_wall[i] && !c.sunken && !c.stood &&
                   (!s.overlay[i] || s.over_walker[i]) && c.lift < level &&
                   (c.kind == ArtCell::Ground || c.kind == ArtCell::Deco);
        };
        members.clear();
        stack.clear();
        auto push_next = [&](int k) {
            const int x = k % w, y = k / w;
            const int next[4] = {x > 0 ? k - 1 : -1, x + 1 < w ? k + 1 : -1, y > 0 ? k - w : -1,
                                 y + 1 < h ? k + w : -1};
            for (const int j : next) {
                if (j >= 0 && plateau(j)) {
                    done[j] = 1;
                    stack.push_back(j);
                }
            }
        };
        push_next(m);
        while (!stack.empty() && static_cast<int>(members.size()) <= kMaxPlateauCells) {
            const int k = stack.back();
            stack.pop_back();
            members.push_back(k);
            push_next(k);
        }
        if (members.empty() || static_cast<int>(members.size()) > kMaxPlateauCells) continue;
        for (const int k : members) {
            ArtCell& c = s.cells[k];
            c.kind = ArtCell::Deco;
            c.lift = static_cast<std::int8_t>(level);
            c.stand = c.lift;
            s.mesa_tops.push_back(k);
        }
        // The plateau's rim drawn over the walker on cells beside it that he
        // can enter rises with it, as the rim behind a mesa's face does: he
        // walks behind it at his own level (the bush on a ledge,
        // split between the trail and the ledge).
        for (const int k : members) {
            const int x = k % w, y = k / w;
            const int next[4] = {x > 0 ? k - 1 : -1, x + 1 < w ? k + 1 : -1, y > 0 ? k - w : -1,
                                 y + 1 < h ? k + w : -1};
            for (const int j : next) {
                if (j < 0 || done[j] || !s.open[j] || !s.over_walker[j] || s.forest_canopy[j]) continue;
                ArtCell& c = s.cells[j];
                if (c.tree >= 0 || c.prop >= 0 || c.stood || c.lift >= level ||
                    (c.kind != ArtCell::Ground && c.kind != ArtCell::Deco)) {
                    continue;
                }
                done[j] = 1;
                c.lift = static_cast<std::int8_t>(level);
            }
        }
        spread += static_cast<int>(members.size());
    }
    if (s.debug && spread > 0) {
        std::fprintf(stderr, "  mesa top: spread over %d plateau cells beside it\n", spread);
    }
}

// A mesa's rim drawn over the walker spreads sideways as well as north: the
// columns behind its face and the ring beside its spread top lift only part
// of it, and the rest lay on the trail as flat rock.
// Enterable over-walker ground joined to a lifted rim
// takes its level, out to as many cells as the rim is high; the walker
// keeps his own.
void spread_mesa_rims(ObjectsState& s) {
    const int w = s.w, h = s.h, n = s.n;
    auto rim_ground = [&](int i) {
        const ArtCell& c = s.cells[i];
        return s.known[i] && !s.outside[i] && s.open[i] && s.over_walker[i] && !s.forest_canopy[i] &&
               (c.kind == ArtCell::Ground || c.kind == ArtCell::Deco) && c.tree < 0 && c.prop < 0 && !c.stood &&
               c.lift == c.stand;
    };
    struct Step {
        int cell, level, left;
    };
    std::vector<Step> queue;
    for (int i = 0; i < n; ++i) {
        const ArtCell& c = s.cells[i];
        if (s.open[i] && s.over_walker[i] && !c.stood && c.tree < 0 && c.prop < 0 && c.lift > c.stand &&
            (c.kind == ArtCell::Ground || c.kind == ArtCell::Deco)) {
            queue.push_back({i, c.lift, c.lift - c.stand});
        }
    }
    int spread = 0;
    for (std::size_t q = 0; q < queue.size(); ++q) {
        const Step st = queue[q];
        if (st.left <= 0) continue;
        const int x = st.cell % w, y = st.cell / w;
        const int next[4] = {x > 0 ? st.cell - 1 : -1, x + 1 < w ? st.cell + 1 : -1, y > 0 ? st.cell - w : -1,
                             y + 1 < h ? st.cell + w : -1};
        for (const int j : next) {
            if (j < 0 || !rim_ground(j) || s.cells[j].lift >= st.level) continue;
            s.cells[j].lift = static_cast<std::int8_t>(st.level);
            queue.push_back({j, st.level, st.left - 1});
            ++spread;
        }
    }
    if (s.debug && spread > 0) {
        std::fprintf(stderr, "  mesa rim: spread over %d enterable cells beside it\n", spread);
    }
}

// A cliff band folded onto a raised top shows the surrounding ground.
// Short rock details are part of the plateau art (e.g. cracks in a nest).
bool folded_mesa_wall(const ObjectsState& s, int i) {
    if (!s.cliff_wall[i] || s.overlay[i]) return false;
    int rows = 1;
    for (const int step : {-s.w, s.w}) {
        for (int j = i + step; j >= 0 && j < s.n && s.cliff_wall[j]; j += step) {
            if (++rows >= HeightModel::kMinFaceTiles) return true;
        }
    }
    return false;
}

// A flat mesa's top is one level (the art is its floor seen from above):
// cracks and lying art drawn on it with wall or face tiles vote small pockets
// behind them down to the meadow or lower, carving the top into pillars and
// trenches (a dragon's nest). A pocket of blocked cells below the
// mesa level that the mesa top encloses on every side closes up to it. A pit
// the walker can enter, or one open to lower ground, keeps its level.
void fill_mesa_top_pits(ObjectsState& s) {
    const int w = s.w, h = s.h, n = s.n;
    constexpr int kMaxPitCells = 320;
    std::vector<int> seen(static_cast<std::size_t>(n), -1);
    std::vector<int> members, stack;
    int filled = 0;
    for (const int m : s.mesa_tops) {
        const int level = s.cells[m].lift;
        auto low = [&](int i) {
            const ArtCell& c = s.cells[i];
            return s.known[i] && !s.outside[i] && !s.open[i] && c.tree < 0 && !s.forest_canopy[i] &&
                   !c.sunken && c.lift < level &&
                   (c.kind == ArtCell::Ground || c.kind == ArtCell::Deco || c.kind == ArtCell::Face);
        };
        const int mx = m % w, my = m / w;
        const int seeds[4] = {mx > 0 ? m - 1 : -1, mx + 1 < w ? m + 1 : -1, my > 0 ? m - w : -1,
                              my + 1 < h ? m + w : -1};
        for (const int seed : seeds) {
            if (seed < 0 || seen[seed] == m || !low(seed)) continue;
            members.clear();
            stack.assign(1, seed);
            seen[seed] = m;
            bool enclosed = true;
            while (!stack.empty() && enclosed) {
                const int k = stack.back();
                stack.pop_back();
                members.push_back(k);
                if (static_cast<int>(members.size()) > kMaxPitCells) {
                    enclosed = false;
                    break;
                }
                const int x = k % w, y = k / w;
                const int next[4] = {x > 0 ? k - 1 : -1, x + 1 < w ? k + 1 : -1, y > 0 ? k - w : -1,
                                     y + 1 < h ? k + w : -1};
                for (const int j : next) {
                    // The window's edge and unknown cells close the pocket:
                    // the mesa runs on past what is solved.
                    if (j < 0 || !s.known[j] || seen[j] == m) continue;
                    if (low(j)) {
                        seen[j] = m;
                        stack.push_back(j);
                    } else if (s.outside[j] || s.cells[j].lift < level) {
                        enclosed = false;
                        break;
                    }
                }
            }
            if (!enclosed) continue;
            for (const int k : members) {
                ArtCell& c = s.cells[k];
                c.kind = ArtCell::Deco;
                c.lift = static_cast<std::int8_t>(level);
                c.stand = c.lift;
                if (folded_mesa_wall(s, k)) c.flat_ground = true;
            }
            filled += static_cast<int>(members.size());
        }
    }
    if (s.debug && filled > 0) {
        std::fprintf(stderr, "  mesa top: %d pocket cells closed up to its level\n", filled);
    }
}

void stand_object_eaves(ObjectsState& s, const std::map<int, ObjInfo>& objects,
                        const std::map<int, std::map<int, RoofColumn>>& roofs) {
    const int w = s.w, n = s.n;
    std::vector<std::uint8_t> crown(static_cast<std::size_t>(n), 0);
    for (const auto& [id, o] : objects) {
        if (!o.canopy || static_cast<int>(o.spread.size()) > HeightModel::kMaxCrownCells) continue;
        for (const int j : o.spread) crown[j] = 1;
    }
    for (const auto& [id, o] : objects) {
        if (o.canopy || o.height <= 0 || o.front == INT_MAX) continue;
        std::map<int, std::vector<int>> by_column;
        int crown_cells = 0;
        for (const int j : o.spread) {
            const int y = j / w;
            if (y >= o.front || s.cells[j].stood || !s.flat(j) || s.cells[j].lift != o.floor) continue;
            if (crown[j] || s.forest_canopy[j]) {
                ++crown_cells;
                continue;
            }
            by_column[j % w].push_back(y);
        }
        if (s.debug && crown_cells) {
            std::fprintf(stderr, "  eaves of x=%d..%d: %d cells are a tree's crown\n",
                         s.x0 + o.x_min, s.x0 + o.x_max, crown_cells);
        }
        const int height = std::min(o.height, HeightModel::kMaxLift - o.floor);
        if (const auto roof = roofs.find(id); roof != roofs.end()) {
            for (const auto& [x, rows] : by_column) {
                const RoofColumn* rc = nullptr;
                int nearest = INT_MAX, roof_x = x;
                for (const auto& [rx, column] : roof->second) {
                    if (std::abs(rx - x) < nearest) {
                        nearest = std::abs(rx - x);
                        rc = &column;
                        roof_x = rx;
                    }
                }
                for (const int y : rows) {
                    const int d = rc->face_top - 1 - y;
                    bool tread = false;
                    int lift = 0;
                    if (d < 2 * rc->climb) {
                        tread = d % 2 == 1;
                        lift = rc->lower + d / 2 + 1;
                    } else if (d == 2 * rc->climb && rc->odd) {
                        tread = true;
                        lift = rc->lower + rc->climb;
                    } else {
                        lift = rc->lower + rc->climb + 1 + (d - 2 * rc->climb - rc->odd);
                    }
                    if (d < 0 || lift > HeightModel::kMaxRoofLift) continue;
                    ArtCell& cell = s.cells[y * w + x];
                    const unsigned layers = eave_art_layers(s, x, y);
                    if (!layers) continue;
                    cell.eave = tread ? ArtCell::EaveTread : ArtCell::EaveRiser;
                    cell.eave_lift = static_cast<std::int8_t>(lift);
                    cell.eave_layers = static_cast<std::uint8_t>(layers);
                    cell.stood = true;
                    cell.stand = static_cast<std::int8_t>(o.floor);
                }
                if (s.debug) {
                    const auto [lo, hi] = std::minmax_element(rows.begin(), rows.end());
                    std::fprintf(stderr, "  eaves x=%d rows %d..%d: on the roof of x=%d\n",
                                 s.x0 + x, s.y0 + *lo, s.y0 + *hi, s.x0 + roof_x);
                }
            }
            continue;
        }
        for (auto& [x, rows] : by_column) {
            std::sort(rows.begin(), rows.end());
            for (std::size_t s0 = 0; s0 < rows.size();) {
                std::size_t s1 = s0;
                while (s1 + 1 < rows.size() && rows[s1 + 1] == rows[s1] + 1) ++s1;
                const int sa = rows[s0], sb = rows[s1];
                // A 1-row indoor perimeter border directly north of outside void
                // is a room's flat south rim, not an overhanging eave.
                if (sa == sb && sb + 1 < s.h && s.outside[(sb + 1) * w + x]) {
                    s0 = s1 + 1;
                    continue;
                }
                const int face_top = std::max(sa, sb - height + 1);
                const int top_level = o.floor + std::min(height, sb - sa + 1);
                if (doorway_lintel(s, by_column, x, sa, sb, top_level, o.floor)) {
                    if (s.debug) {
                        std::fprintf(stderr, "  eaves x=%d rows %d..%d: lintel %d up over a doorway\n",
                                     s.x0 + x, s.y0 + sa, s.y0 + sb, top_level - o.floor);
                    }
                    s0 = s1 + 1;
                    continue;
                }
                for (int y = sa; y <= sb; ++y) {
                    ArtCell& cell = s.cells[y * w + x];
                    cell.stood = true;
                    cell.stand = static_cast<std::int8_t>(o.floor);
                    if (y < face_top) {
                        cell.kind = ArtCell::Deco;
                        cell.lift = static_cast<std::int8_t>(top_level);
                    } else {
                        cell.kind = ArtCell::Face;
                        cell.lift = static_cast<std::int8_t>(top_level);
                        cell.base = static_cast<std::int8_t>(o.floor);
                        cell.art_base = static_cast<std::int8_t>(o.floor);
                        cell.face_bottom = static_cast<std::int16_t>(s.y0 + sb);
                    }
                }
                if (s.debug) {
                    std::fprintf(stderr, "  eaves x=%d rows %d..%d: %d high\n",
                                 s.x0 + x, s.y0 + sa, s.y0 + sb, top_level - o.floor);
                }
                s0 = s1 + 1;
            }
        }
    }
}

// Indoors, close tiny 1-2 col wide Walk::Open pockets sealed inside a solid
// blocked wall (e.g. a walk-map authoring hole behind a vase in 4/49) before
// floor_art is built so wall tiles inside are never treated as floor.
void close_sealed_indoor_open_pockets(ObjectsState& s) {
    const int w = s.w, h = s.h, n = s.n;
    std::vector<int> ocomp(static_cast<std::size_t>(n), -1);
    std::vector<std::vector<int>> ocells;
    std::vector<int> q;
    int max_comp_sz = 0;
    for (int i = 0; i < n; ++i) {
        if (!s.open[i] || ocomp[static_cast<std::size_t>(i)] >= 0) continue;
        const int cid = static_cast<int>(ocells.size());
        ocells.emplace_back();
        q.clear();
        q.push_back(i);
        ocomp[static_cast<std::size_t>(i)] = cid;
        for (std::size_t head = 0; head < q.size(); ++head) {
            const int cur = q[head];
            ocells[static_cast<std::size_t>(cid)].push_back(cur);
            const int cx = cur % w, cy = cur / w;
            const int d4[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
            for (const auto& d : d4) {
                const int nx = cx + d[0], ny = cy + d[1];
                if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
                const int ni = ny * w + nx;
                if (!s.open[ni] || ocomp[static_cast<std::size_t>(ni)] >= 0) continue;
                ocomp[static_cast<std::size_t>(ni)] = cid;
                q.push_back(ni);
            }
        }
        max_comp_sz = std::max(max_comp_sz, static_cast<int>(ocells[static_cast<std::size_t>(cid)].size()));
    }
    if (max_comp_sz < 32) return;
    for (const std::vector<int>& cells_c : ocells) {
        if (cells_c.size() > 8) continue;
        int x_lo = w, x_hi = -1;
        bool enclosed_by_wall = true;
        for (const int idx : cells_c) {
            const int cx = idx % w, cy = idx / w;
            x_lo = std::min(x_lo, cx);
            x_hi = std::max(x_hi, cx);
            if (s.cells[idx].prop >= 0 || cx <= 0 || cx + 1 >= w || cy <= 0 || cy + 1 >= h) {
                enclosed_by_wall = false;
                break;
            }
            const int d4[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
            for (const auto& d : d4) {
                const int ni = (cy + d[1]) * w + (cx + d[0]);
                if (!s.open[ni] && !s.blocked[ni]) {
                    enclosed_by_wall = false;
                    break;
                }
            }
            if (!enclosed_by_wall) break;
        }
        if (!enclosed_by_wall || x_hi - x_lo > 1) continue;
        for (const int idx : cells_c) {
            s.open[idx] = 0;
            s.blocked[idx] = 1;
        }
    }
}

// Indoors, a 1-2 col wide fully-blocked gap strictly between two matching
// stood walls (e.g. a plain white plaster column in 4/49 whose tiles collided
// with s.floor_art elsewhere in the map) stands flush with its neighbours.
int bridge_indoor_wall_gaps(ObjectsState& s) {
    const int w = s.w, h = s.h;
    int added = 0;
    for (int x = 1; x + 1 < w; ++x) {
        for (int y = 0; y < h; ++y) {
            const ArtCell& lc = s.cells[y * w + (x - 1)];
            if (!lc.stood || lc.kind != ArtCell::Face || lc.card || lc.outside) continue;
            const int wall_h = lc.lift - lc.art_base;
            if (wall_h < 5) continue;
            const int l_foot = lc.face_bottom - s.y0;
            const int l_top = l_foot - wall_h + 1;
            if (y != l_top || l_top < 0 || l_foot >= h) continue;
            int rx = -1, r_foot = -1, r_top = -1;
            for (int gap = 1; gap <= 2 && x + gap < w; ++gap) {
                for (int dt = -1; dt <= 1 && rx < 0; ++dt) {
                    const int ry = l_top + dt;
                    if (ry < 0 || ry >= h) continue;
                    const ArtCell& rc = s.cells[ry * w + (x + gap)];
                    if (!rc.stood || rc.kind != ArtCell::Face || rc.card || rc.outside) continue;
                    if (rc.art_base != lc.art_base || rc.lift != lc.lift) continue;
                    const int rf = rc.face_bottom - s.y0;
                    const int rt = rf - wall_h + 1;
                    if (rt != ry || std::abs(rf - l_foot) > 1) continue;
                    rx = x + gap;
                    r_foot = rf;
                    r_top = rt;
                }
                if (rx >= 0) break;
            }
            if (rx < 0) continue;
            const int g_foot = std::max(l_foot, r_foot);
            const int g_top = g_foot - wall_h + 1;
            if (g_top < 0 || g_foot >= h || std::abs(g_top - l_top) > 1 ||
                std::abs(g_top - r_top) > 1) {
                continue;
            }
            bool ok = true;
            for (int cx = x; cx < rx && ok; ++cx) {
                for (int cy = g_top; cy <= g_foot && ok; ++cy) {
                    const int j = cy * w + cx;
                    if (!s.known[j] || !s.blocked[j] || s.open[j] || s.outside[j] ||
                        s.cells[j].stood || s.cells[j].prop >= 0 || s.cells[j].lift != lc.art_base) {
                        ok = false;
                    }
                }
            }
            if (!ok) continue;
            for (int cx = x; cx < rx; ++cx) {
                for (int cy = g_top; cy <= g_foot; ++cy) {
                    ArtCell& cell = s.cells[cy * w + cx];
                    cell.kind = ArtCell::Face;
                    cell.lift = lc.lift;
                    cell.base = lc.art_base;
                    cell.art_base = lc.art_base;
                    cell.stand = lc.art_base;
                    cell.face_bottom = static_cast<std::int16_t>(s.y0 + g_foot);
                    cell.stood = true;
                    cell.card = false;
                }
                ++added;
            }
        }
    }
    return added;
}

}  // namespace

void HeightModel::stand_blocked_art(const WorldMap& world, const std::vector<std::uint8_t>& known,
                                    const std::vector<std::uint8_t>& outside,
                                    const std::uint8_t* tile_roles,
                                    const std::uint8_t* tile_forest,
                                    const std::uint32_t* tile_rgb,
                                    const std::vector<std::uint8_t>* terrain) {
    const int n = w_ * h_;
    ObjectsState s{
        world, known, outside, tile_roles, tile_forest, tile_rgb,
        x0_, y0_, w_, h_, n, world.ground_layer(),
        env::debug_heights() != 0, false, terrain != nullptr,
        cells_, trees_, prop_clears_,
        std::vector<std::uint16_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(static_cast<std::size_t>(n), 0),
        std::vector<std::uint8_t>(4 * 1024 + 1, 0),
        {},
        0, 0,
    };

    if (terrain) s.land.assign(static_cast<std::size_t>(n), 0);
    scan_cell_art(s, terrain);
    if (s.open_cells < kMinRoomCells) return;
    s.room = s.off_ground * 5 >= s.open_cells * 4;
    room_ = s.room;

    const bool indoors_area =
        s.room || std::find(s.outside.begin(), s.outside.end(), 1) != s.outside.end();
    if (indoors_area) close_sealed_indoor_open_pockets(s);

    for (int i = 0; i < n; ++i) {
        if (s.open[i] && (s.room || !s.overlay[i])) s.floor_art[s.art[i]] = 1;
    }

    find_lit_exits(s);
    detail::detect_cliff_trees(s);
    detail::detect_forest_edge_oaks(s);

    std::vector<int> comp;
    std::vector<std::uint8_t> comp_terrain, rim;
    build_blocked_masses(s, &comp, &comp_terrain, &rim);

    std::vector<std::vector<ObjRun>> runs;
    collect_column_runs(s, comp, rim, &runs);

    std::map<int, ObjInfo> objects;
    measure_objects(s, runs, &objects);

    std::map<int, std::map<int, RoofColumn>> roofs;
    int stood = stand_object_runs(s, comp, comp_terrain, runs, objects, &roofs);
    if (indoors_area) {
        stood += bridge_indoor_wall_gaps(s);
        complete_wall_behind_props(s);
    }
    stand_indoor_doorway_lintels(s);
    stood += stand_south_terminated_hedges(s, comp, comp_terrain);
    stood += stand_map_edge_posts(s);
    spread_mesa_tops(s);
    spread_mesa_rims(s);
    fill_mesa_top_pits(s);
    for (const int m : s.mesa_tops) {
        if (folded_mesa_wall(s, m)) s.cells[m].flat_ground = true;
    }
    stand_object_eaves(s, objects, roofs);
    detail::emit_canopy_trees(s, objects, runs);

    if (s.debug) {
        std::fprintf(stderr, "[heights] stand: %d of %d open cells off the ground layer (room %d), %d runs stand\n",
                     s.off_ground, s.open_cells, room_ ? 1 : 0, stood);
    }
}

}  // namespace log2v
