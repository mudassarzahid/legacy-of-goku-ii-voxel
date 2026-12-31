// HeightModel on the walk map's plan: outdoor maps, where the walk map says
// where everything is and TerrainPlan says how high (docs/rules.md).
//
//   1. lay_level: every cell is ground at one level. Which of it is cliff rock
//      is told from the paint (gba/TileMaterial.h).
//   2. HeightModel::stand_blocked_art stands objects and trees on that level
//      ground, as it does in a room.
//   3. read_plan_map hands ground, rock, water and objects to the decoder, and
//      raise_onto_plan lifts each cell by what it answers. Nothing moves
//      sideways: art lifted by h is not drawn h rows further south, as the
//      oblique projection has it.
#include <algorithm>
#include <array>
#include <bit>
#include <bitset>
#include <climits>
#include <cstddef>
#include <cstdlib>
#include <functional>
#include <map>
#include <set>
#include <utility>

#include "voxel/PlanPaint.h"
#include "voxel/PlanRim.h"
#include "voxel/PlanWalls.h"

namespace log2v {
namespace detail {
namespace {

// Of a cell's 64 pixels: enough rock to be a cliff, enough water to be a pool or
// a fall, enough rim stones to be a plateau's edge, enough of a taller top to be
// under it.
constexpr int kRockPixels = 13, kWaterPixels = 32, kRimPixels = 4, kUnderPixels = 48;
// Of rock in the light, and how many cells of it lie before the first in the shade.
constexpr int kLitPixels = 40, kLitReach = 2;

// The streaks of a fall cover 98% of its cells' water, a fifth to a third of the
// foam's at its head and foot, which lies level, and hardly any of still water's.
bool is_falling(const CellPaint& p) { return p.water >= kWaterPixels && p.falling * 2 >= p.water; }
bool is_level_water(const CellPaint& p) { return p.water + p.ice >= kWaterPixels && !is_falling(p); }
// The stones along a plateau's edge. Logs, bricks and crates shine as they do, but
// are mostly brown: 22 to 57 pixels of a cell. A line of stones may have some with
// the cliff below in them.
bool is_edge(const CellPaint& p) { return p.rim >= kRimPixels && p.rock <= 2 * p.rim; }
bool is_edge_in_line(const CellPaint& p) { return is_edge(p) || (p.rim >= kRimPixels && p.rock < 28); }

bool walkable(const HeightSolveState& s, int i) {
    return s.world.walk(s.x0 + i % s.w, s.y0 + i / s.w) == Walk::Open;
}

template <typename Fn>
void around(const HeightSolveState& s, int i, Fn fn) {
    const int x = i % s.w, y = i / s.w;
    if (x > 0) fn(i - 1);
    if (x + 1 < s.w) fn(i + 1);
    if (y > 0) fn(i - s.w);
    if (y + 1 < s.h) fn(i + s.w);
}

// Whether a cell inside the map shows nothing at all: open air.
bool is_air(const HeightSolveState& s, const PlanSource& src, int i) {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    const int wx = s.x0 + i % s.w, wy = s.y0 + i / s.w;
    return !src.paint[static_cast<std::size_t>(i)].known && s.world.rom_extent(&x0, &y0, &x1, &y1) && wx >= x0 && wx < x1 && wy >= y0 && wy < y1;
}
// The cells no further from some than the lit side of a cliff is wide.
std::vector<std::uint8_t> near_open_air(const HeightSolveState& s, const PlanSource& src) {
    std::vector<std::uint8_t> near(static_cast<std::size_t>(s.n), 0);
    for (int i = 0; i < s.n; ++i) {
        if (!is_air(s, src, i)) continue;
        for (int dy = -kLitReach; dy <= kLitReach; ++dy) {
            for (int dx = -kLitReach; dx <= kLitReach; ++dx) {
                const int x = i % s.w + dx, y = i / s.w + dy;
                if (x >= 0 && y >= 0 && x < s.w && y < s.h) near[static_cast<std::size_t>(y * s.w + x)] = 1;
            }
        }
    }
    return near;
}

// Bark is painted in the cliffs' browns: a strip no wider than a trunk that comes
// down from leaves, the topmost of it in the dark of the crown.
bool is_trunk(const HeightSolveState& s, const PlanSource& src, const std::vector<int>& mass) {
    constexpr int kTrunk = 3, kDark = 2;
    int left = s.w, right = 0, top = s.h;
    for (const int i : mass) {
        left = std::min(left, i % s.w);
        right = std::max(right, i % s.w);
        top = std::min(top, i / s.w);
    }
    if (right - left + 1 > kTrunk || top == 0) return false;
    return std::any_of(mass.begin(), mass.end(), [&](int i) {
        if (i / s.w != top) return false;
        for (int k = i - s.w; k >= 0 && k >= i - (kDark + 1) * s.w; k -= s.w) {
            const CellPaint& above = src.paint[static_cast<std::size_t>(k)];
            if (above.crown || above.canopy) return true;
            if (above.over == 0 || above.ground) return false;
        }
        return false;
    });
}

int seen_tile(const HeightSolveState& s, const PlanSource& src, int i) {
    const CellPaint& p = src.paint[static_cast<std::size_t>(i)];
    const WorldCell* cell = p.top_bg < 0 ? nullptr : s.world.cell(s.x0 + i % s.w, s.y0 + i / s.w);
    return cell ? cell->entry[static_cast<std::size_t>(p.top_bg)] & 0x3FF : 0;
}

// Soil with enough brown in it to pass for rock: a tile of no cliff kit that also lies by itself
// in the ground, 3 times or more and not just now and then. Rock hardly ever does. One such at a
// cliff's foot is no more of the cliff.
std::bitset<1024> find_soil(const HeightSolveState& s, const PlanSource& src) {
    const auto brown = [&](int i) { return src.paint[static_cast<std::size_t>(i)].rock >= kRockPixels; };
    std::array<int, 1024> alone{}, joined{};  // cells of a tile by themselves, and beside rock
    for (int i = 0; i < s.n; ++i) {
        const CellPaint& p = src.paint[static_cast<std::size_t>(i)];
        if (!brown(i) || p.rock >= 2 * kRockPixels || p.kit || p.over > 0) continue;
        bool beside = false;
        around(s, i, [&](int k) { beside = beside || brown(k); });
        ++(beside ? joined : alone)[static_cast<std::size_t>(seen_tile(s, src, i))];
    }
    std::bitset<1024> soil;
    for (std::size_t t = 0; t < soil.size(); ++t) soil[t] = alone[t] >= 3 && alone[t] * 4 >= joined[t];
    return soil;
}

// Masonry that holds up the floor he walks on: the wall of a basin. That floor, or what stands on
// it, begins right over its top row, where any other wall has a coping; along its foot lies water,
// or the basin's own floor. It is a cliff as any is. A piece of one, beyond a stair, has the same rows.
class BasinWalls {
public:
    BasinWalls(const HeightSolveState& s, const PlanSource& src) : s_(s), src_(src) {}

    bool holds(const std::vector<int>& mass) {
        constexpr int kWide = 8, kTall = 2, kOpen = 5;  // columns; rows; one column in so many has him at its top
        const std::set<int> wall(mass.begin(), mass.end());
        std::map<std::pair<int, int>, int> rows;  // columns from one row to another
        int columns = 0, lower = 0, open = 0;
        for (const int i : mass) {
            if (wall.contains(i - s_.w)) continue;
            int foot = i;
            while (wall.contains(foot + s_.w)) foot += s_.w;
            ++columns;
            if (i < s_.w || (foot - i) / s_.w + 1 < kTall || foot + s_.w >= s_.n || !(floor(foot + s_.w) || is_level_water(paint(foot + s_.w)))) continue;
            ++lower;
            open += floor(i - s_.w);
            ++rows[{i / s_.w, foot / s_.w}];
        }
        if (lower * 3 < columns * 2) return false;
        const auto most = std::max_element(rows.begin(), rows.end(), [](const auto& a, const auto& b) { return a.second < b.second; });
        if (lower >= kWide && open * kOpen >= columns) found_.insert(most->first);
        rows_ = most->first.second - most->first.first + 1;
        return found_.contains(most->first);
    }
    int rows() const { return rows_; }  // of the wall asked for last

private:
    const CellPaint& paint(int i) const { return src_.paint[static_cast<std::size_t>(i)]; }
    bool floor(int i) const { return walkable(s_, i) && paint(i).ground && paint(i).over == 0; }

    const HeightSolveState& s_;
    const PlanSource& src_;
    std::set<std::pair<int, int>> found_;  // first and last row
    int rows_ = 0;
};

// Blocked rock, mass by mass. Masonry (a castle's walls, a tunnel's mouth) and
// a crater's floor are painted in the cliffs' own browns, but hold no tile of a
// cliff kit; over the outdoor maps' 621 masses of 12+ cells, 65 hold none and
// the rest at least one in ten. A smaller one may be a boulder or a trunk: the
// object stages get to stand it first. Nor does it count for one that a kit tile
// lies under it which is ground elsewhere: the moss of one map's cliffs is the
// lawn a wooden sign stands on in another.
// Rock inside a model's box is the model's, unless that is no rock (the ship's box
// holds some of the cliff behind it, a ruin's a whole wall of it: of a rock model's own
// tiles 24 are of the kit at the most, of two buildings' boxes 144 and 338) or stands
// before a cliff: under a roof the layers below the walker go on with that. What covers a rock spire's own rock is
// rock all over, where some of any roof's tiles are not.
// The side of a cliff that lies in the light has none of the dark colours that tell
// rock, and sand has its own. Beside open air it can be no sand: there a kit tile that
// is ground nowhere is more of the rock it joins.
bool find_cliffs(const HeightSolveState& s, const PlanArt& art, PlanSource* src) {
    constexpr int kWall = 60;  // cells
    struct Model {
        int cells = 0, rock = 0, covered = 0, plain = 0, wall = 0;
        bool before_cliff() const { return covered >= 8 && plain * 6 >= covered; }
    };
    const std::bitset<1024> soil = find_soil(s, *src);
    const auto dark = [&](int i) {
        const CellPaint& p = src->paint[static_cast<std::size_t>(i)];
        return p.rock >= kRockPixels && !is_level_water(p) && !walkable(s, i) && !soil[static_cast<std::size_t>(seen_tile(s, *src, i))];
    };
    std::vector<std::uint8_t> in_light(static_cast<std::size_t>(s.n), 0);
    const auto painted = [&](int i) { return in_light[static_cast<std::size_t>(i)] != 0 || dark(i); };
    const std::vector<std::uint8_t> airy = near_open_air(s, *src);
    for (int pass = 0; pass < kLitReach; ++pass) {
        const std::vector<std::uint8_t> was = in_light;
        for (int i = 0; i < s.n; ++i) {
            const CellPaint& p = src->paint[static_cast<std::size_t>(i)];
            if (was[static_cast<std::size_t>(i)] || !p.kit_only || p.ground || p.crown || p.rock + p.lit + p.rim < kLitPixels) continue;
            if (!airy[static_cast<std::size_t>(i)] || p.water + p.ice > 0 || dark(i) || walkable(s, i)) continue;
            around(s, i, [&](int k) {
                if (was[static_cast<std::size_t>(k)] || dark(k)) in_light[static_cast<std::size_t>(i)] = 1;
            });
        }
    }
    const auto covered = [&](int i) {
        const CellPaint& p = src->paint[static_cast<std::size_t>(i)];
        return p.over > 0 && !p.kit_over && p.kit_under && p.rock_under >= kRockPixels && !walkable(s, i);
    };
    // A model clears a few boxes of the art it replaces, side by side.
    std::vector<int> model_of(static_cast<std::size_t>(s.n), -1);
    std::vector<Model> models;
    std::vector<int> box;
    for (int start = 0; start < s.n; ++start) {
        if (s.cells[static_cast<std::size_t>(start)].prop < 0 || model_of[static_cast<std::size_t>(start)] >= 0) continue;
        const int id = static_cast<int>(models.size());
        Model& m = models.emplace_back();
        box.assign(1, start);
        model_of[static_cast<std::size_t>(start)] = id;
        for (std::size_t head = 0; head < box.size(); ++head) {
            const int i = box[head];
            ++m.cells;
            m.rock += painted(i);
            m.wall += painted(i) && src->paint[static_cast<std::size_t>(i)].kit_only;
            m.covered += covered(i);
            m.plain += covered(i) && !painted(i);
            around(s, i, [&](int k) {
                if (s.cells[static_cast<std::size_t>(k)].prop < 0 || model_of[static_cast<std::size_t>(k)] >= 0) return;
                model_of[static_cast<std::size_t>(k)] = id;
                box.push_back(k);
            });
        }
    }
    const auto rock = [&](int i) {
        const int model = model_of[static_cast<std::size_t>(i)];
        if (model < 0) return painted(i);
        const Model& m = models[static_cast<std::size_t>(model)];
        if (m.before_cliff() && covered(i)) return true;
        return painted(i) && src->paint[static_cast<std::size_t>(i)].kit_only && (m.before_cliff() || m.rock * 3 < m.cells || m.wall >= kWall);
    };
    for (int i = 0; i < s.n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        if (model_of[k] < 0 || walkable(s, i) || !models[static_cast<std::size_t>(model_of[k])].before_cliff()) continue;
        const CellPaint& p = src->paint[k];
        src->behind[k] = p.ground_under && !p.kit_over && p.rock_under < kRockPixels;
    }
    constexpr int kMass = 12;
    BasinWalls basins(s, *src);
    bool any = false;
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0);
    std::vector<int> mass;
    for (int i = 0; i < s.n; ++i) {
        if (seen[static_cast<std::size_t>(i)] || !rock(i)) continue;
        mass.assign(1, i);
        seen[static_cast<std::size_t>(i)] = 1;
        int kit = 0, kit_only = 0;
        for (std::size_t head = 0; head < mass.size(); ++head) {
            kit += src->paint[static_cast<std::size_t>(mass[head])].kit;
            kit_only += src->paint[static_cast<std::size_t>(mass[head])].kit_only;
            around(s, mass[head], [&](int k) {
                if (seen[static_cast<std::size_t>(k)] || !rock(k)) return;
                seen[static_cast<std::size_t>(k)] = 1;
                mass.push_back(k);
            });
        }
        const bool large = static_cast<int>(mass.size()) >= kMass;
        if (!large && is_trunk(s, *src, mass)) continue;
        const bool cliff = !art.cliff_tile_kit || (large ? kit : kit_only) * 10 >= static_cast<int>(mass.size());
        if (!cliff && !basins.holds(mass)) continue;
        any = any || large;
        if (!cliff) src->basin.resize(static_cast<std::size_t>(s.n), 0);
        for (const int k : mass) {
            src->cliff[static_cast<std::size_t>(k)] = 1;
            if (!cliff) src->basin[static_cast<std::size_t>(k)] = static_cast<std::uint8_t>(basins.rows());
            if (large && !src->paint[static_cast<std::size_t>(k)].crown) src->terrain[static_cast<std::size_t>(k)] = kTerrain;
        }
    }
    return any;
}

// Blocked ground painted over the walker is the top of a plateau, or the roof of
// a building. A plateau shows ground. Where its tiles are not known for that,
// its edges say: a plateau is lined with rim stones and ends at its cliff or goes
// on as ground on the layer under the walker, a roof ends at a front wall.
void find_plateau_tops(const HeightSolveState& s, PlanSource* src) {
    const auto top = [&](int i) {
        const auto k = static_cast<std::size_t>(i);
        const CellPaint& p = src->paint[k];
        return p.over > 0 && !p.crown && !src->cliff[k] && s.cells[k].prop < 0 && !walkable(s, i);
    };
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0);
    std::vector<int> mass;
    for (int i = 0; i < s.n; ++i) {
        if (seen[static_cast<std::size_t>(i)] || !top(i)) continue;
        mass.assign(1, i);
        seen[static_cast<std::size_t>(i)] = 1;
        int ground = 0, terrain = 0, walls = 0;
        for (std::size_t head = 0; head < mass.size(); ++head) {
            const CellPaint& p = src->paint[static_cast<std::size_t>(mass[head])];
            ground += p.ground;
            terrain += p.rim >= kRimPixels;
            const int below = mass[head] + s.w;
            if (below < s.n && !top(below) && !walkable(s, below) && src->paint[static_cast<std::size_t>(below)].known) {
                const CellPaint& q = src->paint[static_cast<std::size_t>(below)];
                const bool land = src->cliff[static_cast<std::size_t>(below)] || is_level_water(q) || q.ground_under;
                ++(land ? terrain : walls);
            }
            around(s, mass[head], [&](int k) {
                if (seen[static_cast<std::size_t>(k)] || !top(k)) return;
                seen[static_cast<std::size_t>(k)] = 1;
                mass.push_back(k);
            });
        }
        if (ground * 2 < static_cast<int>(mass.size()) && terrain <= walls) continue;
        for (const int k : mass) src->terrain[static_cast<std::size_t>(k)] = kTerrain;
    }
}

// Crowns drawn as the ground, with nothing before them, are those of a forest
// that stands further down, seen over the edge of the walker's ground (the oaks
// behind Capsule Corp). A few cells of them are a bush; with other crowns round
// them they are the middle of a wood on his own ground. What such a forest
// encloses is part of it: the map's corners, and seams between its stamps. So are
// leaves that go on from it in other tiles: those it shares with the cliff behind
// it, and crowns in the shade of one.
void find_lower_forests(const HeightSolveState& s, PlanSource* src) {
    const auto n = static_cast<std::size_t>(s.n);
    std::vector<std::uint8_t> seen(n, 0);
    std::vector<int> patch;
    const auto grow = [&](int start, auto same, auto border) {
        patch.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        for (std::size_t head = 0; head < patch.size(); ++head) {
            around(s, patch[head], [&](int k) {
                if (!same(k)) {
                    border(k);
                } else if (!seen[static_cast<std::size_t>(k)]) {
                    seen[static_cast<std::size_t>(k)] = 1;
                    patch.push_back(k);
                }
            });
        }
        return patch.size() >= static_cast<std::size_t>(HeightModel::kMinSunkenForestCells);
    };
    const auto own = [&](int i) { return !walkable(s, i) && s.cells[static_cast<std::size_t>(i)].prop < 0; };
    const auto crowns = [&](int i) { return src->paint[static_cast<std::size_t>(i)].sunk != 0 && own(i); };
    for (int i = 0; i < s.n; ++i) {
        if (seen[static_cast<std::size_t>(i)] || !crowns(i)) continue;
        int border = 0, wood = 0;
        const bool large = grow(i, crowns, [&](int k) {
            ++border;
            wood += src->paint[static_cast<std::size_t>(k)].canopy;
        });
        if (!large || wood * 5 >= border * 4) continue;
        for (const int k : patch) src->sunk[static_cast<std::size_t>(k)] = src->paint[static_cast<std::size_t>(k)].sunk;
    }
    const std::vector<std::uint8_t> forest = src->sunk;
    std::fill(seen.begin(), seen.end(), std::uint8_t{0});
    const auto other = [&](int i) { return src->paint[static_cast<std::size_t>(i)].known && !forest[static_cast<std::size_t>(i)]; };
    for (int i = 0; i < s.n; ++i) {
        std::uint8_t depth = 0;
        if (seen[static_cast<std::size_t>(i)] || !other(i)) continue;
        const bool large = grow(i, other, [&](int k) { depth = std::max(depth, forest[static_cast<std::size_t>(k)]); });
        if (large || depth == 0 || !std::all_of(patch.begin(), patch.end(), own)) continue;
        for (const int k : patch) src->sunk[static_cast<std::size_t>(k)] = depth;
    }
    constexpr int kLeafPixels = 24;
    patch.clear();
    for (int i = 0; i < s.n; ++i) {
        if (src->sunk[static_cast<std::size_t>(i)]) patch.push_back(i);
    }
    for (std::size_t head = 0; head < patch.size(); ++head) {
        const std::uint8_t depth = src->sunk[static_cast<std::size_t>(patch[head])];
        around(s, patch[head], [&](int i) {
            const auto k = static_cast<std::size_t>(i);
            const CellPaint& p = src->paint[k];
            if (src->sunk[k] || !own(i) || src->cliff[k] || p.leaves < kLeafPixels || p.rim >= kRimPixels) return;
            src->sunk[k] = depth;
            patch.push_back(i);
        });
    }
    for (std::size_t k = 0; k < n; ++k) {
        if (src->sunk[k]) src->terrain[k] = kTerrain;
    }
}

// The cells whose tile says ground. On a layer over the ground's it does so only
// in patches: a single line of such tiles is a joint or an edge drawn on a wall,
// for paving and plaster share their tiles.
std::vector<std::uint8_t> find_ground_patches(const HeightSolveState& s, const PlanSource& src) {
    std::vector<std::uint8_t> patch(static_cast<std::size_t>(s.n), 0);
    for (std::size_t i = 0; i < patch.size(); ++i) patch[i] = src.paint[i].ground && src.paint[i].top_bg == s.ground;
    for (int y = 0; y + 1 < s.h; ++y) {
        for (int x = 0; x + 1 < s.w; ++x) {
            const int i = y * s.w + x;
            const std::array<int, 4> block{i, i + 1, i + s.w, i + s.w + 1};
            const int bg = src.paint[static_cast<std::size_t>(i)].top_bg;
            if (!std::all_of(block.begin(), block.end(), [&](int k) {
                    const CellPaint& p = src.paint[static_cast<std::size_t>(k)];
                    return p.ground && p.top_bg == bg;
                })) {
                continue;
            }
            for (const int k : block) patch[static_cast<std::size_t>(k)] = 1;
        }
    }
    return patch;
}

// The stones along a plateau's edge are the plateau's, on whichever layer they
// are drawn: a line one or two cells wide beside its ground.
void claim_rims(const HeightSolveState& s, PlanSource* src) {
    for (int pass = 0; pass < 2; ++pass) {
        const std::vector<std::uint8_t> was = src->terrain;
        for (int i = 0; i < s.n; ++i) {
            const auto k = static_cast<std::size_t>(i);
            if (was[k] || !is_edge(src->paint[k]) || s.cells[k].prop >= 0 || walkable(s, i)) continue;
            around(s, i, [&](int j) {
                if (was[static_cast<std::size_t>(j)]) src->terrain[k] = kTerrain;
            });
        }
    }
}

// The palette entries of the ground he crosses with nothing drawn over him.
std::bitset<256> find_ground_paints(const HeightSolveState& s, const PlanArt& art) {
    constexpr std::size_t kShare = 500;  // one pixel in so many at the least
    const TileMaterials& m = *art.materials;
    std::array<std::size_t, 256> count{};
    std::size_t all = 0;
    for (int i = 0; i < s.n && !m.pixels.empty(); ++i) {
        const WorldCell* cell = walkable(s, i) ? s.world.cell(s.x0 + i % s.w, s.y0 + i / s.w) : nullptr;
        if (!cell) continue;
        int top = -1;
        for (int bg = 0; bg < 4; ++bg) {
            if (cell->entry[static_cast<std::size_t>(bg)] == 0 || !s.world.world_layer(bg) || s.world.light_layer(bg)) continue;
            if (top < 0 || s.world.bg_priority(bg) < s.world.bg_priority(top)) top = bg;
        }
        const std::size_t tile = top < 0 || s.world.over_layer(top) ? 0 : cell->entry[static_cast<std::size_t>(top)] & 0x3FFu;
        if (tile == 0 || !m.ground[tile] || std::popcount(m.rim[tile]) >= kRimPixels) continue;
        for (std::size_t p = tile * 64; p < tile * 64 + 64; ++p) ++count[m.pixels[p]];
        all += 64;
    }
    std::bitset<256> found;
    for (std::size_t e = 1; e < count.size(); ++e) found[e] = count[e] * kShare > all;
    return found;
}

}  // namespace

bool lay_level(HeightSolveState& s, const PlanArt& art, PlanSource* out) {
    int rx0 = 0, ry0 = 0, rx1 = 0, ry1 = 0;
    if (!art.materials || !s.world.has_walk() || !s.world.rom_extent(&rx0, &ry0, &rx1, &ry1) || s.x0 > rx0 ||
        s.y0 > ry0 || s.x0 + s.w < rx1 || s.y0 + s.h < ry1) {
        return false;
    }
    const auto n = static_cast<std::size_t>(s.n);
    PlanSource src{std::vector<CellPaint>(n), std::vector<std::uint8_t>(n, 0), std::vector<std::uint8_t>(n, 0),
                   std::vector<std::uint8_t>(n, 0), std::vector<std::uint8_t>(n, 0), false};
    s.ground_paints = find_ground_paints(s, art);
    const PlanPainter painter(s.world, s.tile_forest, art, s.ground_paints);
    mark_outside_void(s);
    int known = 0, dark = 0, open = 0, off_ground = 0, wooded = 0;
    for (int i = 0; i < s.n; ++i) {
        const int wx = s.x0 + i % s.w, wy = s.y0 + i / s.w;
        const WorldCell* cell = s.world.cell(wx, wy);
        if (!cell || s.world.filler(wx, wy)) continue;
        CellPaint& p = src.paint[static_cast<std::size_t>(i)];
        p = painter.read(*cell);
        known += p.known;
        wooded += p.canopy;
        dark += s.outside[static_cast<std::size_t>(i)];
        if (!p.known || !walkable(s, i)) continue;
        ++open;
        off_ground += cell->entry[static_cast<std::size_t>(s.ground)] == 0;
    }
    src.cliffs = find_cliffs(s, art, &src);
    // Rooms and caves are a frame of dark round their floor (17% of their cells
    // at the least, against 3 cells on any outdoor map) or draw that floor off
    // the ground layer. A picture framed by nothing with neither cliff nor wood in it
    // is a scene of its own: a rooftop, a spaceship, the city's signboard.
    const bool scene = s.world.void_framed() && !src.cliffs && wooded * 50 < known;
    const bool room = dark * 8 >= known || off_ground * 5 >= open * 4 || scene;
    std::fill(s.outside.begin(), s.outside.end(), std::uint8_t{0});
    if (room) return false;

    find_plateau_tops(s, &src);
    const std::vector<std::uint8_t> ground_patch = find_ground_patches(s, src);
    s.base = 0;
    for (std::size_t i = 0; i < n; ++i) {
        const CellPaint& p = src.paint[i];
        ArtCell& c = s.cells[i];
        if (!p.known) continue;
        s.known[i] = 1;
        s.region[i] = 0;
        c.kind = ArtCell::Ground;
        c.water = is_level_water(p);
        c.falls = is_falling(p);
        if (c.water || c.falls) {
            src.terrain[i] = kTerrain;
        } else if (!src.terrain[i] && ground_patch[i] && c.prop < 0 && !walkable(s, static_cast<int>(i))) {
            src.terrain[i] = kLand;
        }
    }
    claim_rims(s, &src);
    find_lower_forests(s, &src);
    s.seen = s.known;
    *out = std::move(src);
    return true;
}

// A crown is painted as leaves, or as a canopy the pack knows. A piece of one that shows
// ground, rock or a plateau's rim stones is the top of an outcrop: behind a tree that has
// leaves of its own, or taken for one.
void drop_false_trees(HeightSolveState& s, const PlanSource& src, std::vector<TreeProp>* trees) {
    const auto of_crown = [&](int i, int tree) {
        const ArtCell& c = s.cells[static_cast<std::size_t>(i)];
        return c.tree == tree && !c.tree_stem && src.paint[static_cast<std::size_t>(i)].over != 0;
    };
    const auto release = [&](int i) {
        ArtCell& c = s.cells[static_cast<std::size_t>(i)];
        c.tree = -1;
        c.tree_layers = 0;
        c.tree_stem = false;
    };
    // So many cells without a leaf are no crown: the stones along a plateau's rim, bent round
    // sand, stood as a leaning trunk (7/22).
    constexpr std::size_t kFewestLeafless = 8;
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0), lost(trees->size(), 0), crowned(trees->size(), 0);
    std::vector<int> piece;
    for (int start = 0; start < s.n; ++start) {
        const int tree = s.cells[static_cast<std::size_t>(start)].tree;
        if (tree < 0 || seen[static_cast<std::size_t>(start)] || !of_crown(start, tree)) continue;
        piece.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        std::size_t earth = 0, leafy = 0;
        for (std::size_t head = 0; head < piece.size(); ++head) {
            const CellPaint& p = src.paint[static_cast<std::size_t>(piece[head])];
            leafy += p.crown || p.canopy || p.leaves != 0;
            earth += !p.crown && !p.canopy && (p.ground || p.rim >= kRimPixels || p.rock >= kRockPixels);
            around(s, piece[head], [&](int k) {
                if (seen[static_cast<std::size_t>(k)] || !of_crown(k, tree)) return;
                seen[static_cast<std::size_t>(k)] = 1;
                piece.push_back(k);
            });
        }
        if (earth * 2 < piece.size() && (leafy > 0 || piece.size() < kFewestLeafless)) {
            crowned[static_cast<std::size_t>(tree)] = 1;
            continue;
        }
        lost[static_cast<std::size_t>(tree)] = 1;
        for (const int i : piece) release(i);
    }
    // What is left of a tree without a crown is none; one with a crown has that alone.
    for (std::size_t t = 0; t < trees->size(); ++t) {
        if (lost[t] == 0) continue;
        TreeProp& tree = (*trees)[t];
        tree.x_min = tree.y_min = INT_MAX;
        tree.x_max = INT_MIN;
        tree.cells = 0;
    }
    std::vector<TreeProp> kept;
    std::vector<int> index(trees->size(), -1);
    for (int i = 0; i < s.n; ++i) {
        const int t = s.cells[static_cast<std::size_t>(i)].tree;
        if (t < 0 || lost[static_cast<std::size_t>(t)] == 0) continue;
        TreeProp& tree = (*trees)[static_cast<std::size_t>(t)];
        tree.x_min = std::min(tree.x_min, s.x0 + i % s.w);
        tree.x_max = std::max(tree.x_max, s.x0 + i % s.w);
        tree.y_min = std::min(tree.y_min, s.y0 + i / s.w);
        ++tree.cells;
    }
    for (std::size_t t = 0; t < trees->size(); ++t) {
        if (lost[t] != 0 && crowned[t] == 0) continue;
        index[t] = static_cast<int>(kept.size());
        kept.push_back((*trees)[t]);
    }
    if (kept.size() == trees->size()) return;
    for (int i = 0; i < s.n; ++i) {
        ArtCell& c = s.cells[static_cast<std::size_t>(i)];
        if (c.tree < 0) continue;
        c.tree = static_cast<std::int16_t>(index[static_cast<std::size_t>(c.tree)]);
        if (c.tree < 0) release(i);
    }
    *trees = std::move(kept);
}

// Takes back that a cell is part of an object: ground at the common level.
void lay_flat(ArtCell* c) {
    c->kind = ArtCell::Ground;
    c->lift = c->base = c->art_base = c->stand = 0;
    c->eave = ArtCell::NoEave;
    c->eave_layers = 0;
    c->stood = false;
}

// A tree in front of a cliff is painted over it, not over ground the walker
// passes behind it on, by which the tree stages know a crown. Of the leaves they
// left, the picture says so: they begin in a tip, widen to a crown and end below
// the tip in a trunk. Where trees overlap, each cell belongs to the nearest one's
// column. One that the map's edge cuts through its tip stands at that edge, with half
// its leaves beyond; leaves there without a trunk are of a tree that stands beyond.
class CliffTrees {
public:
    CliffTrees(HeightSolveState& s, const PlanSource& src, std::vector<TreeProp>* trees)
        : s_(s), src_(src), trees_(*trees), taken_(static_cast<std::size_t>(s.n), 0) {}

    void stand() {
        std::vector<int> leaves;
        for (int start = 0; start < s_.n; ++start) {
            if (taken_[static_cast<std::size_t>(start)] || !leaf(start)) continue;
            gather(start, &leaves);
            read_picture(leaves);
        }
        // What is left beside a tree is a piece of its crown.
        std::fill(taken_.begin(), taken_.end(), std::uint8_t{0});
        for (int start = 0; start < s_.n; ++start) {
            if (taken_[static_cast<std::size_t>(start)] || !leaf(start)) continue;
            gather(start, &leaves);
            join_neighbour(leaves);
        }
    }

private:
    static constexpr int kFewestRows = 7, kMostRows = 18, kFewestColumns = 5, kReach = 5, kFewestCells = 20;

    struct Tree {
        int x = 0, top = 0, bottom = 0;  // the column of its tip, and its rows
        bool cut = false;                // by the map's edge beside that column
        std::vector<int> cells;
    };

    void gather(int start, std::vector<int>* leaves) {
        leaves->assign(1, start);
        taken_[static_cast<std::size_t>(start)] = 1;
        for (std::size_t head = 0; head < leaves->size(); ++head) {
            const int x = (*leaves)[head] % s_.w, y = (*leaves)[head] / s_.w;
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    if (!leaf_at(x + dx, y + dy) || taken_[static_cast<std::size_t>(id(x + dx, y + dy))]) continue;
                    taken_[static_cast<std::size_t>(id(x + dx, y + dy))] = 1;
                    leaves->push_back(id(x + dx, y + dy));
                }
            }
        }
    }
    int id(int x, int y) const { return y * s_.w + x; }
    bool inside(int x, int y) const { return x >= 0 && y >= 0 && x < s_.w && y < s_.h; }
    // Art over the walker that no other stage has made something of, unless a
    // pole of its trunk's column.
    bool drawn(int i) const {
        const ArtCell& c = s_.cells[static_cast<std::size_t>(i)];
        const CellPaint& p = src_.paint[static_cast<std::size_t>(i)];
        return p.over > 0 && !p.canopy && c.tree < 0 && c.prop < 0 && (!c.stood || p.crown);
    }
    bool leaf(int i) const { return drawn(i) && src_.paint[static_cast<std::size_t>(i)].crown; }
    bool leaf_at(int x, int y) const { return inside(x, y) && leaf(id(x, y)); }
    // One of the first rows of the map: what stands there may go on above it.
    bool cut_off(int x, int y) const { return y == 0 || !src_.paint[static_cast<std::size_t>(id(x, y - 1))].known; }
    bool beyond(int x, int y) const { return !inside(x, y) || !src_.paint[static_cast<std::size_t>(id(x, y))].known; }

    void join_neighbour(const std::vector<int>& leaves) {
        constexpr int kReachIn = 3;  // cells at the map's edge
        int tree = -1, at_edge = 0;
        bool forest = false;
        for (const int i : leaves) {
            at_edge += beyond(i % s_.w - 1, i / s_.w) || beyond(i % s_.w + 1, i / s_.w);
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    const int x = i % s_.w + dx, y = i / s_.w + dy;
                    if (!inside(x, y)) continue;
                    if (const int at = s_.cells[static_cast<std::size_t>(id(x, y))].tree; at >= 0) tree = at;
                    forest = forest || src_.paint[static_cast<std::size_t>(id(x, y))].canopy;
                }
            }
        }
        if (tree < 0 && !forest && at_edge < kReachIn) return;
        if (tree < 0 || trees_[static_cast<std::size_t>(tree)].over_cliff) {
            // That one stands complete without it: it is only not drawn.
            for (const int i : leaves) {
                ArtCell& c = s_.cells[static_cast<std::size_t>(i)];
                c.tree_layers = static_cast<std::uint8_t>(over_layers(i));
                c.groundless = c.groundless || !src_.paint[static_cast<std::size_t>(i)].under;
            }
            return;
        }
        TreeProp& t = trees_[static_cast<std::size_t>(tree)];
        for (const int i : leaves) {
            claim(i, tree, over_layers(i), false);
            t.x_min = std::min(t.x_min, s_.x0 + i % s_.w);
            t.x_max = std::max(t.x_max, s_.x0 + i % s_.w);
            t.y_min = std::min(t.y_min, s_.y0 + i / s_.w);
        }
        t.cells += static_cast<int>(leaves.size());
    }

    unsigned over_layers(int i) const {
        const WorldCell* cell = s_.world.cell(s_.x0 + i % s_.w, s_.y0 + i / s_.w);
        unsigned layers = 0;
        for (int bg = 0; cell && bg < 4; ++bg) {
            if (cell->entry[static_cast<std::size_t>(bg)] && s_.world.over_layer(bg)) layers |= 1u << bg;
        }
        return layers;
    }
    void claim(int i, int tree, unsigned layers, bool stem) {
        ArtCell& c = s_.cells[static_cast<std::size_t>(i)];
        if (c.stood) lay_flat(&c);
        c.tree = static_cast<std::int16_t>(tree);
        c.tree_layers = static_cast<std::uint8_t>(layers);
        c.tree_stem = stem;
    }

    // Plants the trees a patch of leaves is the picture of.
    void read_picture(const std::vector<int>& leaves) {
        std::vector<Tree> trees;
        for (const int i : leaves) {
            const int x = i % s_.w, y = i / s_.w;
            if (leaf_at(x, y - 1) || leaf_at(x - 1, y - 1) || leaf_at(x + 1, y - 1) || leaf_at(x - 1, y)) continue;
            int last = x;
            while (leaf_at(last + 1, y)) ++last;
            const bool tip = !cut_off(x, y);
            if (tip && last - x >= 3) continue;
            const bool west = tip && beyond(x - 1, y), east = tip && beyond(last + 1, y);
            Tree t{west ? x : east ? last : (x + last) / 2, y, y, west || east, {}};
            while (inside(t.x, t.bottom + 1) && drawn(id(t.x, t.bottom + 1)) && t.bottom - t.top + 1 < kMostRows) ++t.bottom;
            if (t.cut && leaf(id(t.x, t.bottom))) continue;  // no trunk
            trees.push_back(t);
        }
        for (const int i : leaves) {
            Tree* nearest = nullptr;
            for (Tree& t : trees) {
                const int y = i / s_.w, far = std::abs(i % s_.w - t.x);
                if (y < t.top || y > t.bottom || far > kReach) continue;
                if (!nearest || far < std::abs(i % s_.w - nearest->x)) nearest = &t;
            }
            if (nearest) nearest->cells.push_back(i);
        }
        for (Tree& t : trees) plant(&t);
    }

    void plant(Tree* t) {
        int left = t->x, right = t->x;
        for (const int i : t->cells) {
            left = std::min(left, i % s_.w);
            right = std::max(right, i % s_.w);
        }
        const int rows = t->bottom - t->top + 1, count = static_cast<int>(t->cells.size());
        if (rows < kFewestRows || right - left + 1 < kFewestColumns || count < kFewestCells) return;
        for (int x = left; x <= right; ++x) {
            for (int y = t->top; y <= t->bottom; ++y) {
                if (drawn(id(x, y)) && !leaf(id(x, y)) && !walkable(s_, id(x, y))) t->cells.push_back(id(x, y));
            }
        }
        const std::size_t crown = t->cells.size();
        bool on_rock = false;
        const int foot = find_foot(t, &on_rock);
        TreeProp tree;
        tree.foot = s_.y0 + foot + on_rock;
        tree.x_min = s_.x0 + left;
        tree.x_max = s_.x0 + right;
        tree.y_min = s_.y0 + t->top;
        tree.cells = t->cut ? 2 * count : count;
        tree.trunk_x = static_cast<float>((s_.x0 + t->x) * 8 + 4);
        tree.plain_ground = ground_round(t->x, foot);
        tree.over_cliff = true;
        tree.beside_wood = std::any_of(t->cells.begin(), t->cells.end(), [&](int i) {
            bool wood = false;
            around(s_, i, [&](int k) { wood = wood || src_.paint[static_cast<std::size_t>(k)].canopy; });
            return wood;
        });
        for (std::size_t k = 0; k < t->cells.size(); ++k) {
            const int i = t->cells[k];
            unsigned layers = over_layers(i);
            // The trunk is painted into the ground.
            const int seen = src_.paint[static_cast<std::size_t>(i)].top_bg;
            if (k >= crown && seen >= 0) layers |= 1u << seen;
            claim(i, static_cast<int>(trees_.size()), layers, k >= crown);
        }
        trees_.push_back(tree);
    }

    // The row below a tree's trunk, whose cells it adds to the tree. Bark is painted
    // as rock is: before level ground it is a narrow strip of that. Before a cliff
    // the foot is on the first ground below, since the rock behind a trunk comes
    // down further than the picture over the walker does.
    int find_foot(Tree* t, bool* on_rock) const {
        constexpr int kTrunk = 6, kBarkPixels = 4;
        const auto bark = [&](int x, int y) {
            return inside(x, y) && !leaf(id(x, y)) && src_.paint[static_cast<std::size_t>(id(x, y))].rock >= kBarkPixels;
        };
        int foot = t->bottom + 1;
        const int last = foot + kTrunk;
        for (int y = foot; y < last && y <= foot + 1; ++y) {
            for (int x = t->x - 2; x <= t->x + 2; ++x) {
                if (!bark(x, y) || bark(x - 2, y) || bark(x + 2, y)) continue;
                t->cells.push_back(id(x, y));
                foot = y + 1;
            }
        }
        if (foot > t->bottom + 1) return foot;
        for (; foot < last && inside(t->x, foot) && !walkable(s_, id(t->x, foot)); ++foot) {
            const bool narrow = inside(t->x - 2, foot) && inside(t->x + 2, foot) && walkable(s_, id(t->x - 2, foot)) &&
                                walkable(s_, id(t->x + 2, foot));
            *on_rock = !narrow && src_.cliff[static_cast<std::size_t>(id(t->x, foot))] != 0;
            if (!*on_rock && !narrow) break;
            if (narrow) t->cells.push_back(id(t->x, foot));
        }
        return foot;
    }

    // The commonest tile of the open ground round a trunk's foot.
    std::uint16_t ground_round(int cx, int cy) const {
        constexpr int kRound = 4;
        std::map<std::uint16_t, int> tiles;
        for (int y = cy - kRound; y <= cy + kRound; ++y) {
            for (int x = cx - kRound; x <= cx + kRound; ++x) {
                const WorldCell* cell = inside(x, y) && walkable(s_, id(x, y)) ? s_.world.cell(s_.x0 + x, s_.y0 + y) : nullptr;
                if (cell && cell->entry[static_cast<std::size_t>(s_.ground)]) ++tiles[cell->entry[static_cast<std::size_t>(s_.ground)]];
            }
        }
        const auto most = std::max_element(tiles.begin(), tiles.end(), [](const auto& a, const auto& b) { return a.second < b.second; });
        return most == tiles.end() ? std::uint16_t{0} : most->first;
    }

    HeightSolveState& s_;
    const PlanSource& src_;
    std::vector<TreeProp>& trees_;
    std::vector<std::uint8_t> taken_;
};

void stand_cliff_trees(HeightSolveState& s, const PlanSource& src, std::vector<TreeProp>* trees) {
    CliffTrees(s, src, trees).stand();
}

// A crown over the foot of an outcrop makes an object of the rock under it, and
// of the outcrop's top the eaves of its roof. Neither is one that shows leaves,
// ground, rock or rim stones and nothing else. Of one that is mostly cliff the ragged edge,
// which shows little rock, is no more an object than the rest (13/3: a spruce before a corner).
void drop_false_objects(HeightSolveState& s, const PlanSource& src) {
    const auto land = [&](int i) {
        const CellPaint& p = src.paint[static_cast<std::size_t>(i)];
        return walkable(s, i) ? p.ground || p.rim >= kRimPixels || p.rock >= kRockPixels
                              : p.crown || src.cliff[static_cast<std::size_t>(i)] != 0;
    };
    const auto ragged = [&](int i) {
        const CellPaint& p = src.paint[static_cast<std::size_t>(i)];
        return !land(i) && !walkable(s, i) && std::max(p.rock, p.rock_under) * 2 >= kRockPixels;
    };
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0);
    std::vector<int> object;
    for (int start = 0; start < s.n; ++start) {
        if (seen[static_cast<std::size_t>(start)] || !s.cells[static_cast<std::size_t>(start)].stood) continue;
        object.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        std::size_t of_land = 0, of_cliff = 0, of_edge = 0;
        for (std::size_t head = 0; head < object.size(); ++head) {
            of_land += land(object[head]);
            of_cliff += src.cliff[static_cast<std::size_t>(object[head])] != 0;
            of_edge += ragged(object[head]);
            around(s, object[head], [&](int k) {
                if (seen[static_cast<std::size_t>(k)] || !s.cells[static_cast<std::size_t>(k)].stood) return;
                seen[static_cast<std::size_t>(k)] = 1;
                object.push_back(k);
            });
        }
        if (of_cliff * 2 >= object.size()) of_land += of_edge;
        if (of_land * 5 < object.size() * 4) continue;
        for (const int i : object) lay_flat(&s.cells[static_cast<std::size_t>(i)]);
    }
}

// Stands cells up as something as high as furniture: the lowest rows of each column of
// them are its front, the rest its top.
void stand_low(HeightSolveState* s, std::vector<int> cells) {
    std::sort(cells.begin(), cells.end(), std::greater<>());
    std::map<int, int> foot;  // cell -> the lowest row of its column
    for (const int i : cells) {
        const auto below = foot.find(i + s->w);
        foot[i] = below == foot.end() ? i / s->w : below->second;
        ArtCell& c = s->cells[static_cast<std::size_t>(i)];
        c.kind = foot[i] - i / s->w < HeightModel::kPropTiles ? ArtCell::Face : ArtCell::Deco;
        c.lift = HeightModel::kPropTiles;
        c.base = c.art_base = c.stand = 0;
        c.face_bottom = static_cast<std::int16_t>(s->y0 + foot[i]);
        c.stood = true;
    }
}

// Something narrow that runs away from the viewer fills a column of blocked
// cells as long as it is deep. The object stages take that for a wall seen from
// the front, up to 20 tiles high. A tower that narrow would rise over the ground
// behind it, and so be drawn over the walker there: with no such art its rows
// are its length, and it stands as high as furniture. (Towers cut off by the
// map's north edge show none either, but are not that much longer than wide.)
void lower_rails(HeightSolveState& s) {
    constexpr int kRailColumns = 5, kRailRows = 6;
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0);
    std::vector<int> object;
    for (int start = 0; start < s.n; ++start) {
        if (seen[static_cast<std::size_t>(start)] || !s.cells[static_cast<std::size_t>(start)].stood) continue;
        object.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        int left = s.w, right = 0, top = s.h, bottom = 0;
        bool over_ground = false;
        for (std::size_t head = 0; head < object.size(); ++head) {
            const int x = object[head] % s.w, y = object[head] / s.w;
            left = std::min(left, x);
            right = std::max(right, x);
            top = std::min(top, y);
            bottom = std::max(bottom, y);
            over_ground = over_ground || walkable(s, object[head]);
            around(s, object[head], [&](int k) {
                if (seen[static_cast<std::size_t>(k)] || !s.cells[static_cast<std::size_t>(k)].stood) return;
                seen[static_cast<std::size_t>(k)] = 1;
                object.push_back(k);
            });
        }
        const int columns = right - left + 1, rows = bottom - top + 1;
        if (over_ground || columns > kRailColumns || rows < kRailRows || rows < (columns <= 3 ? 3 : 5) * columns) continue;
        stand_low(&s, object);
    }
}

// A fence or a barrier across his floor is drawn over the ground it stands on, and so
// with tiles that are ground elsewhere. But it is a line he cannot cross with floor on
// either side, and what it is drawn with that floor shows nowhere. The object stages,
// which go by the tiles, leave it lying.
void stand_fences(HeightSolveState& s, const PlanSource& src) {
    constexpr int kThick = 2;  // cells to his floor from any of it
    constexpr int kLong = 5;   // less only where it goes on from such a line
    // The tile he sees, by its colour: the same picture lies in several places of the VRAM.
    const auto art = [&](int i) -> std::uint32_t {
        const int bg = src.paint[static_cast<std::size_t>(i)].top_bg;
        return bg < 0 ? 0u : s.tile_rgb[s.world.cell(s.x0 + i % s.w, s.y0 + i / s.w)->entry[static_cast<std::size_t>(bg)] & 0x3FFu];
    };
    if (!s.tile_rgb) return;
    const auto floor_at = [&](int x, int y) {
        const int i = y * s.w + x;
        return x >= 0 && y >= 0 && x < s.w && y < s.h && s.known[static_cast<std::size_t>(i)] && walkable(s, i);
    };
    const auto floor_near = [&](int i, int dx, int dy) {
        for (int k = 1; k <= kThick; ++k) {
            if (floor_at(i % s.w + k * dx, i / s.w + k * dy)) return true;
        }
        return false;
    };
    const auto thin = [&](int i) {
        const auto k = static_cast<std::size_t>(i);
        const ArtCell& c = s.cells[k];
        if (!s.known[k] || walkable(s, i) || src.terrain[k] == kTerrain || src.cliff[k] || c.stood || c.prop >= 0 || c.tree >= 0 || is_edge_in_line(src.paint[k])) return false;
        return (floor_near(i, 1, 0) && floor_near(i, -1, 0)) || (floor_near(i, 0, 1) && floor_near(i, 0, -1));
    };
    std::set<std::uint32_t> floor;
    std::vector<std::uint8_t> drawn(static_cast<std::size_t>(s.n), 0);  // thin, and drawn as his floor nowhere is
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0);
    std::vector<int> fences, line;
    for (int start = 0; start < s.n; ++start) {
        if (seen[static_cast<std::size_t>(start)] || !thin(start)) continue;
        if (floor.empty()) {
            for (int k = 0; k < s.n; ++k) {
                if (s.known[static_cast<std::size_t>(k)] && walkable(s, k)) floor.insert(art(k));
            }
        }
        line.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        int left = s.w, right = 0, top = s.h, bottom = 0;
        std::vector<int> its_own;
        for (std::size_t head = 0; head < line.size(); ++head) {
            const int i = line[head];
            left = std::min(left, i % s.w);
            right = std::max(right, i % s.w);
            top = std::min(top, i / s.w);
            bottom = std::max(bottom, i / s.w);
            if (!floor.contains(art(i))) {
                its_own.push_back(i);
                drawn[static_cast<std::size_t>(i)] = 1;
            }
            around(s, i, [&](int k) {
                if (seen[static_cast<std::size_t>(k)] || !thin(k)) return;
                seen[static_cast<std::size_t>(k)] = 1;
                line.push_back(k);
            });
        }
        if (std::max(right - left, bottom - top) + 1 < kLong || its_own.size() * 5 < line.size() * 4) continue;
        fences.insert(fences.end(), its_own.begin(), its_own.end());
    }
    for (const int i : fences) drawn[static_cast<std::size_t>(i)] = 0;
    for (std::size_t head = 0; head < fences.size(); ++head) {
        const int x = fences[head] % s.w, y = fences[head] / s.w;
        for (const auto& [dx, dy] : {std::pair{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}}) {
            const int k = (y + dy) * s.w + x + dx;
            if (x + dx < 0 || y + dy < 0 || x + dx >= s.w || y + dy >= s.h || !drawn[static_cast<std::size_t>(k)]) continue;
            drawn[static_cast<std::size_t>(k)] = 0;
            fences.push_back(k);
        }
    }
    stand_low(&s, std::move(fences));
}

void stand_walls(HeightSolveState& s, const PlanSource& src) {
    std::vector<WallCell> cells(static_cast<std::size_t>(s.n));
    for (int i = 0; i < s.n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        const CellPaint& p = src.paint[k];
        const ArtCell& c = s.cells[k];
        const bool open = walkable(s, i), grown = p.crown || p.canopy || c.tree >= 0, water = is_level_water(p) || is_falling(p);
        const bool built = p.known && !p.ground && !grown && !water && !src.cliff[k] && !c.stood && (!open || p.over > 0);
        cells[k] = {p.known, open, built, built && p.over >= kUnderPixels && p.rock >= kRockPixels, c.prop >= 0};
    }
    for (const WallPart& part : find_walls(s.w, s.h, cells)) {
        ArtCell& c = s.cells[static_cast<std::size_t>(part.cell)];
        c.kind = part.cell / s.w > part.foot - part.height ? ArtCell::Face : ArtCell::Deco;
        c.lift = static_cast<std::int8_t>(part.height);
        c.base = c.art_base = c.stand = 0;
        c.face_bottom = static_cast<std::int16_t>(s.y0 + part.foot);
        c.stood = true;
        c.own_pattern = true;  // masonry over the ground's layer, by whatever little of its front shows
    }
}

namespace {

// The object stages leave out a wall's last columns, at the map's edge or before a tower: what is
// painted with a wall's own tiles in the same row, right beside it, stands as that does.
void finish_walls(HeightSolveState& s, const PlanSource& src) {
    const auto tile_of = [&](int i) { return s.cells[static_cast<std::size_t>(i)].prop < 0 ? seen_tile(s, src, i) : 0; };
    const auto wall = [&](int i) { return s.cells[static_cast<std::size_t>(i)].stood && s.cells[static_cast<std::size_t>(i)].own_pattern; };
    std::bitset<1024> tiles;
    for (int i = 0; i < s.n; ++i) {
        if (wall(i) && src.paint[static_cast<std::size_t>(i)].top_bg != s.ground) tiles.set(static_cast<std::size_t>(tile_of(i)));
    }
    tiles.reset(0);
    if (tiles.none()) return;
    const auto join = [&](int i, int beside) {
        ArtCell& c = s.cells[static_cast<std::size_t>(i)];
        if (c.stood || walkable(s, i) || c.tree >= 0 || !wall(beside) || !tiles.test(static_cast<std::size_t>(tile_of(i)))) return;
        const ArtCell& w = s.cells[static_cast<std::size_t>(beside)];
        c.kind = w.kind;
        c.lift = w.lift;
        c.base = w.base;
        c.art_base = w.art_base;
        c.stand = w.stand;
        c.face_bottom = w.face_bottom;
        c.stood = c.own_pattern = true;
    };
    for (int y = 0; y < s.h; ++y) {
        for (int x = 1; x < s.w; ++x) join(y * s.w + x, y * s.w + x - 1);
        for (int x = s.w - 2; x >= 0; --x) join(y * s.w + x, y * s.w + x + 1);
    }
}

}  // namespace

void find_wall_patterns(HeightSolveState& s, const PlanSource& src) {
    constexpr std::size_t kGround = 3;  // a front has the ground behind a third of it, or hardly any
    constexpr int kRepeats = 3;         // times a wall shows each tile: a wreck or a trunk has none twice
    constexpr int kShown = 8;           // one part in so many of a wall behind a machine still shows
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0);
    const auto tile_of = [&](int i) -> std::uint16_t {
        const WorldCell* cell = s.world.cell(s.x0 + i % s.w, s.y0 + i / s.w);
        const int bg = src.paint[static_cast<std::size_t>(i)].top_bg;
        return s.cells[static_cast<std::size_t>(i)].kind == ArtCell::Face && cell && bg >= 0 ? cell->entry[static_cast<std::size_t>(bg)] : std::uint16_t{0};
    };
    std::set<std::uint16_t> of_walls;
    std::vector<std::vector<int>> unsure;
    std::vector<int> object;
    for (int start = 0; start < s.n; ++start) {
        if (seen[static_cast<std::size_t>(start)] || !s.cells[static_cast<std::size_t>(start)].stood) continue;
        object.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        std::size_t ground = 0, front = 0, repeated = 0;
        std::map<std::uint16_t, int> tiles;
        for (std::size_t head = 0; head < object.size(); ++head) {
            if (const std::uint16_t tile = tile_of(object[head]); tile != 0) {
                ++front;
                ground += src.paint[static_cast<std::size_t>(object[head])].before_ground;
                ++tiles[tile];
            }
            around(s, object[head], [&](int next) {
                if (seen[static_cast<std::size_t>(next)] || !s.cells[static_cast<std::size_t>(next)].stood) return;
                seen[static_cast<std::size_t>(next)] = 1;
                object.push_back(next);
            });
        }
        for (const auto& [tile, count] : tiles) repeated += count >= kRepeats ? static_cast<std::size_t>(count) : 0;
        if (front == 0 || ground * kGround < front) continue;
        if (repeated * 2 < front) {
            unsure.push_back(object);
            continue;
        }
        for (const int i : object) s.cells[static_cast<std::size_t>(i)].own_pattern = true;
        for (const auto& [tile, count] : tiles) of_walls.insert(tile);
    }
    // A machine before a wall hides most of it, but round that the wall's own tiles show.
    for (const std::vector<int>& cells : unsure) {
        const auto front = std::count_if(cells.begin(), cells.end(), [&](int i) { return tile_of(i) != 0; });
        const auto shown = std::count_if(cells.begin(), cells.end(), [&](int i) { return of_walls.contains(tile_of(i)); });
        if (shown * kShown < front) continue;
        for (const int i : cells) {
            ArtCell& c = s.cells[static_cast<std::size_t>(i)];
            c.own_pattern = true;
            c.pattern_covered = !of_walls.contains(tile_of(i));
        }
    }
    finish_walls(s, src);
}

// Cells some of whose art over the walker is the top of what stands south of them:
// the ones it covers whole, and its ragged edge round those.
void mark_under_tops(HeightSolveState& s, const PlanSource& src, const PlanMap& map) {
    std::vector<int> reach;
    for (int i = 0; i < s.n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        if (!map.behind[k]) continue;
        s.cells[k].under_top = true;
        s.cells[k].groundless = !src.paint[k].under || src.paint[k].rock_under >= kRockPixels;
        reach.push_back(i);
    }
    for (std::size_t head = 0; head < reach.size(); ++head) {
        const int x = reach[head] % s.w, y = reach[head] / s.w;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (x + dx < 0 || y + dy < 0 || x + dx >= s.w || y + dy >= s.h) continue;
                const auto k = static_cast<std::size_t>((y + dy) * s.w + x + dx);
                const CellPaint& p = src.paint[k];
                ArtCell& c = s.cells[k];
                if (c.under_top || map.cells[k] != PlanMap::Cell::Open || !p.over || p.crown || c.tree >= 0 || c.stood) {
                    continue;
                }
                c.under_top = true;
                reach.push_back(static_cast<int>(k));
            }
        }
    }
}

void drop_bridge_objects(HeightSolveState& s, const PlanSource& src, const PlanMap& map) {
    for (std::size_t k = 0; k < map.below.size(); ++k) {
        ArtCell& c = s.cells[k];
        const bool opened = (map.below[k].dx | map.below[k].dy) != 0;
        if (opened && c.stood && c.prop < 0) lay_flat(&c);
        const bool under_bridge = c.prop >= 0 && s.prop_clears[static_cast<std::size_t>(c.prop)].has_span;
        if (!opened && under_bridge && map.cells[k] != PlanMap::Cell::Open) {
            c.groundless = src.paint[k].rock_under >= kRockPixels || !src.paint[k].ground_under;
        }
    }
}

void mark_dry_cells(HeightSolveState& s, const PlanSource& src, const PlanMap& map, const TerrainPlan& plan, const PlanEdges& edges) {
    for (int i = 0; i < s.n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        const int x = i % s.w, y = i / s.w;
        const PlanCell& self = plan.at(x, y);
        if (src.paint[k].water == 0 || is_falling(src.paint[k]) || self.kind == PlanCell::Kind::Water || self.kind == PlanCell::Kind::Rock) continue;
        if (edges.top_of(i)) continue;
        bool below = map.cells[k] == PlanMap::Cell::Object && map.wet[k] != 0;
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (!plan.inside(x + dx, y + dy)) continue;
                const PlanCell& next = plan.at(x + dx, y + dy);
                below = below || (next.kind == PlanCell::Kind::Water && next.level < self.level);
            }
        }
        s.cells[k].dry = below;
        s.cells[k].groundless = s.cells[k].groundless || (below && is_level_water(src.paint[k]));
    }
}

// The front of a bridge is painted below its deck, as many rows of it as the deck
// is high. A few are only the edge of its planks.
int front_of_bridge(const HeightSolveState& s, const std::array<int, 4>& deck, int last_row) {
    constexpr int kArch = 3;
    int walked = INT_MIN;
    for (int wy = deck[1]; wy <= deck[3]; ++wy) {
        if (s.world.walk((deck[0] + deck[2]) / 2, wy) == Walk::Open) walked = wy;
    }
    return walked != INT_MIN && last_row - walked >= kArch ? last_row - walked : 0;
}

// The models that span what lies under them. Each clears a few boxes of the art
// it replaces, all of which name the same deck.
std::vector<PlanBridge> find_bridges(const HeightSolveState& s) {
    using Box = std::array<int, 4>;  // x0, y0, x1, y1
    std::map<Box, Box> found;        // deck -> all it hides
    for (const PropClear& pc : s.prop_clears) {
        if (!pc.has_span) continue;
        const Box deck{pc.span_x0, pc.span_y0, pc.span_x1, pc.span_y1};
        Box& all = found.try_emplace(deck, deck).first->second;
        all = {std::min(all[0], pc.x0), std::min(all[1], pc.y0), std::max(all[2], pc.x1), std::max(all[3], pc.y1)};
    }
    std::vector<PlanBridge> bridges;
    for (const auto& [deck, all] : found) {
        PlanBridge& b = bridges.emplace_back();
        b.east_west = deck[2] - deck[0] > deck[3] - deck[1];
        b.rise = b.east_west ? front_of_bridge(s, deck, all[3]) : 0;
        for (int y = std::max(0, all[1] - s.y0); y <= std::min(s.h - 1, all[3] - s.y0); ++y) {
            for (int x = std::max(0, all[0] - s.x0); x <= std::min(s.w - 1, all[2] - s.x0); ++x) b.cells.push_back(y * s.w + x);
        }
    }
    return bridges;
}

// Where the walker passes behind an outcrop its top may be painted on over the wall
// at the back of his path, whose own layer goes on with rock there: that is the
// wall's, with the row or two of grass at its foot. A cell that joins blocked ground
// is the edge of a plateau of its own.
void uncover_walls(const HeightSolveState& s, const PlanSource& src, PlanMap* map) {
    constexpr int kFoot = 2;  // rows
    const auto covered = [&](int i) {
        const CellPaint& p = src.paint[static_cast<std::size_t>(i)];
        return !walkable(s, i) && p.over > 0 && !p.crown;
    };
    std::vector<std::uint8_t> wall(static_cast<std::size_t>(s.n), 0);
    for (int i = s.w; i < s.n; ++i) {
        if (!map->behind[static_cast<std::size_t>(i)]) continue;
        const auto rock_under = [&](int k) { return src.paint[static_cast<std::size_t>(k)].rock_under >= kRockPixels; };
        int foot = i - s.w, grass = 0;
        while (foot >= 0 && covered(foot) && !rock_under(foot) && grass <= kFoot) {
            foot -= s.w;
            ++grass;
        }
        int k = foot;
        while (k >= 0 && covered(k) && rock_under(k)) k -= s.w;
        // The back edge of the outcrop itself has rock under it as well, but none goes on above.
        const bool goes_on = k >= 0 && map->cells[static_cast<std::size_t>(k)] == PlanMap::Cell::Rock;
        if (k == foot || grass > kFoot || (grass > 0 && !goes_on)) continue;
        for (int c = i - s.w; c > k; c -= s.w) wall[static_cast<std::size_t>(c)] = 1;
    }
    std::vector<int> patch;
    for (int start = 0; start < s.n; ++start) {
        if (wall[static_cast<std::size_t>(start)] != 1) continue;
        patch.assign(1, start);
        wall[static_cast<std::size_t>(start)] = 2;
        bool before_rock = false, plateau = false;
        for (std::size_t head = 0; head < patch.size(); ++head) {
            around(s, patch[head], [&](int k) {
                std::uint8_t& state = wall[static_cast<std::size_t>(k)];
                if (state == 0) {
                    before_rock = before_rock || map->cells[static_cast<std::size_t>(k)] == PlanMap::Cell::Rock;
                    plateau = plateau || map->cells[static_cast<std::size_t>(k)] == PlanMap::Cell::Ground;
                } else if (state == 1) {
                    state = 2;
                    patch.push_back(k);
                }
            });
        }
        if (!before_rock || plateau) continue;
        for (const int k : patch) {
            map->cells[static_cast<std::size_t>(k)] = PlanMap::Cell::Rock;
            map->behind[static_cast<std::size_t>(k)] = 1;
            map->rim[static_cast<std::size_t>(k)] = 0;
        }
    }
}

// The floor of the basins and what stands on it: all that his floor or the water goes on to from
// the foot of their walls. A stair between two pieces of a wall ends in the water where there is some.
class Basins {
public:
    Basins(const HeightSolveState& s, const PlanSource& src, PlanMap* map) : s_(s), src_(src), wall_(src.basin), map_(*map) {}

    void fill() {
        for (int i = 0; i + s_.w < s_.n; ++i) {
            if (wall_[u(i)] != 0 && wall_[u(i + s_.w)] == 0 && map_.basin[u(i + s_.w)] == 0) spread(i + s_.w, wall_[u(i)]);
        }
        for (int i = 0; i < s_.n; ++i) wet_stair(i);
    }

private:
    using Cell = PlanMap::Cell;
    static std::size_t u(int i) { return static_cast<std::size_t>(i); }
    Cell cell(int i) const { return map_.cells[u(i)]; }
    int prop(int i) const { return s_.cells[u(i)].prop; }

    void spread(int from, std::uint8_t deep) {
        const Cell kind = cell(from);  // full of water, or drained
        const int first = from / s_.w;
        // Water goes on under the rail before it, up to where that stands, beside his floor.
        const auto under_rail = [&](int k) {
            bool stands = false;
            around(s_, k, [&](int beside) { stands = stands || cell(beside) == Cell::Open; });
            return !stands && kind == Cell::Water && prop(k) >= 0 && cell(k) != Cell::Open && src_.paint[u(k)].pool >= kWaterPixels;
        };
        const auto goes_on = [&](int k) { return k / s_.w >= first && (cell(k) == kind || under_rail(k)); };
        if (kind != Cell::Water && kind != Cell::Open) return;
        std::vector<int> floor{from};
        std::set<int> found{from}, models;
        bool open_end = false;
        for (std::size_t head = 0; head < floor.size(); ++head) {
            const int i = floor[head], x = i % s_.w, y = i / s_.w;
            open_end = open_end || x == 0 || x + 1 == s_.w || y + 1 == s_.h;
            around(s_, i, [&](int k) {
                if (goes_on(k) && found.insert(k).second) floor.push_back(k);
                else if (prop(k) >= 0) models.insert(prop(k));
            });
        }
        if (open_end) return;  // no basin, or there is a way out of it
        for (const int model : models) {
            std::vector<int> body;
            int sides = 0, inside = 0;  // it may touch a rail
            for (int i = 0; i < s_.n; ++i) {
                if (prop(i) != model || found.contains(i)) continue;
                body.push_back(i);
                around(s_, i, [&](int k) {
                    sides += prop(k) != model || found.contains(k);
                    inside += found.contains(k);
                });
            }
            for (const int i : body) {
                if (inside * 3 < sides * 2) break;
                floor.push_back(i);
            }
        }
        for (const int i : floor) {
            map_.basin[u(i)] = deep;
            if (kind != Cell::Water) continue;
            map_.cells[u(i)] = Cell::Water;
            map_.model[u(i)] = map_.rim[u(i)] = map_.behind[u(i)] = map_.over_pool[u(i)] = map_.paved[u(i)] = map_.wood[u(i)] = 0;
        }
    }

    // One of a stair's lowest cells, beside which the water stands higher than its foot.
    void wet_stair(int i) {
        constexpr int kStair = 6;  // cells wide at the most
        if (cell(i) != Cell::Open || map_.basin[u(i)] != 0 || i < s_.w) return;
        const int row = i / s_.w * s_.w;
        int left = i, right = i;
        while (left > row && cell(left) == Cell::Open) --left;
        while (right + 1 < row + s_.w && cell(right) == Cell::Open) ++right;
        if (right - left - 1 > kStair || cell(left) != Cell::Water || cell(right) != Cell::Water) return;
        while (left >= s_.w && cell(left) == Cell::Water && cell(right) == Cell::Water) left -= s_.w, right -= s_.w;
        if (wall_[u(left)] != 0 && wall_[u(right)] != 0) map_.wet[u(i)] = 1;
    }

    const HeightSolveState& s_;
    const PlanSource& src_;
    const std::vector<std::uint8_t>& wall_;
    PlanMap& map_;
};

// The mouth of a cave is painted black, or a dark grey, in the middle of a cliff: more than
// half of what its cells show, where the cracks in rock are half of it at the most. A dark
// screen before a cliff is two cells wide, a mouth four and more.
void find_caves(const HeightSolveState& s, const PlanSource& src, const PlanMap& map, std::vector<PlanHole>* holes) {
    constexpr int kNarrow = 3, kWide = 7, kTall = 4, kFeet = 3;  // cells; rows the rock beside it goes on down
    constexpr int kDark = 40;  // pixels
    const auto is_dark = [&](int i) { return src.paint[static_cast<std::size_t>(i)].dark >= kDark; };
    const auto is_rock = [&](int x, int y) { return map.inside(x, y) && map.cells[map.at(x, y)] == PlanMap::Cell::Rock; };
    // Painted as rock, over the walker too.
    const auto near_rock = [&](int x, int y, int dx, int dy) {
        bool found = false;
        for (int k = 1; k <= 2; ++k) {
            if (!map.inside(x + k * dx, y + k * dy)) continue;
            const CellPaint& p = src.paint[map.at(x + k * dx, y + k * dy)];
            found = found || p.rock_under >= kRockPixels || (p.rock + p.lit >= kRockPixels && !p.crown && !p.canopy);
        }
        return found;
    };
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(s.n), 0);
    std::vector<int> patch;
    for (int start = 0; start < s.n; ++start) {
        if (seen[static_cast<std::size_t>(start)] || !is_dark(start)) continue;
        PlanHole hole{start % s.w, start % s.w, start / s.w, start / s.w, true};
        patch.assign(1, start);
        seen[static_cast<std::size_t>(start)] = 1;
        for (std::size_t head = 0; head < patch.size(); ++head) {
            hole.x0 = std::min(hole.x0, patch[head] % s.w);
            hole.x1 = std::max(hole.x1, patch[head] % s.w);
            hole.foot = std::max(hole.foot, patch[head] / s.w);
            around(s, patch[head], [&](int k) {
                if (seen[static_cast<std::size_t>(k)] || !is_dark(k)) return;
                seen[static_cast<std::size_t>(k)] = 1;
                patch.push_back(k);
            });
        }
        const int wide = hole.x1 - hole.x0 + 1, tall = hole.foot - hole.top + 1;
        if (wide < kNarrow || wide > kWide || tall > kTall || static_cast<int>(patch.size()) * 2 < wide * tall) continue;
        // Rock goes on over all of it, and somewhere on both sides, whatever else stands there.
        int roof = 0;
        bool sides = false, kit = false, model = false;
        for (int y = hole.top - 2; y <= hole.foot; ++y) {
            for (int x = hole.x0 - 2; x <= hole.x1 + 2; ++x) kit = kit || (map.inside(x, y) && src.paint[map.at(x, y)].kit);
        }
        for (const int i : patch) model = model || s.cells[static_cast<std::size_t>(i)].prop >= 0;  // a house's door
        for (int x = hole.x0; x <= hole.x1; ++x) roof += near_rock(x, hole.top, 0, -1);
        for (int y = hole.top; y <= hole.foot; ++y) sides = sides || (near_rock(hole.x0, y, -1, 0) && near_rock(hole.x1, y, 1, 0));
        if (roof < wide || !sides || !kit || model) continue;
        // Its edges are cells that are only partly dark.
        if (!is_rock(hole.x0 - 1, hole.foot) && is_rock(hole.x0 - 2, hole.foot)) --hole.x0;
        if (!is_rock(hole.x1 + 1, hole.foot) && is_rock(hole.x1 + 2, hole.foot)) ++hole.x1;
        int feet = 0;
        while (feet <= kFeet && is_rock(hole.x0 - 1, hole.foot + feet + 1) && is_rock(hole.x1 + 1, hole.foot + feet + 1)) ++feet;
        if (feet > kFeet) continue;  // a hole high up in it
        hole.foot += feet;
        holes->push_back(hole);
    }
}

// Under an arch the walker goes through a cliff: rock is painted over him, with more of it
// on both sides.
void find_arches(const HeightSolveState& s, const PlanSource& src, const PlanMap& map, std::vector<PlanHole>* holes) {
    constexpr int kWide = 8, kLong = 12;  // cells
    const auto is_face = [&](int x, int y) {
        if (!map.inside(x, y) || map.cells[map.at(x, y)] != PlanMap::Cell::Open) return false;
        const CellPaint& p = src.paint[map.at(x, y)];
        return p.over >= kUnderPixels && p.rock + p.lit >= kRockPixels && p.kit && !p.crown && !p.canopy;
    };
    const auto is_mass = [&](int x, int y) {
        return map.inside(x, y) && (map.cells[map.at(x, y)] == PlanMap::Cell::Rock || map.cells[map.at(x, y)] == PlanMap::Cell::Ground);
    };
    const auto is_rock = [&](int x, int y) { return map.inside(x, y) && map.cells[map.at(x, y)] == PlanMap::Cell::Rock; };
    for (int y = 0; y < s.h; ++y) {
        for (int x = 1; x < s.w; ++x) {
            if (!is_face(x, y) || !is_rock(x - 1, y) || (is_face(x, y - 1) && is_rock(x - 1, y - 1))) continue;
            PlanHole hole{x, x, y, y, false};
            while (is_face(hole.x1 + 1, y)) ++hole.x1;
            if (!is_rock(hole.x1 + 1, y) || hole.x1 - hole.x0 >= kWide) continue;
            // The feet of the rock beside it may stand in its way or lie back.
            const auto between = [&](int row, const auto& beside) {
                int free = 0;
                for (int k = hole.x0; k <= hole.x1; ++k) free += map.inside(k, row) && map.cells[map.at(k, row)] != PlanMap::Cell::Rock;
                return free * 2 > hole.x1 - hole.x0 && (beside(hole.x0 - 1, row) || beside(hole.x0 - 2, row)) && (beside(hole.x1 + 1, row) || beside(hole.x1 + 2, row));
            };
            while (between(hole.foot + 1, is_rock)) ++hole.foot;
            while (between(hole.top - 1, is_mass)) --hole.top;
            const bool rises = is_face(hole.x0, y + 1) && is_face(hole.x1, y + 1);  // more than the stones of an edge
            if (rises && hole.foot - hole.top < kLong && !is_face(x, hole.foot)) holes->push_back(hole);
        }
    }
}

// The tile he sees there is grey: roads and slabs.
bool is_paved(const HeightSolveState& s, const CellPaint& p, int i) {
    constexpr int kGrey = 5;
    const WorldCell* cell = s.world.cell(s.x0 + i % s.w, s.y0 + i / s.w);
    const std::uint16_t e = cell && s.tile_rgb && p.top_bg >= 0 ? cell->entry[static_cast<std::size_t>(p.top_bg)] : std::uint16_t{0};
    if (!e) return false;
    const std::uint32_t rgb = s.tile_rgb[e & 0x3FFu];
    const auto [least, most] = std::minmax({static_cast<int>(rgb >> 16 & 255u), static_cast<int>(rgb >> 8 & 255u), static_cast<int>(rgb & 255u)});
    return (most - least) * kGrey < most;
}

namespace {

// PlanMap::drawn
std::uint32_t content_of(const WorldMap& world, int x, int y) {
    const WorldCell* cell = world.cell(x, y);
    if (!cell || !cell->known) return 0;
    std::uint32_t hash = 2166136261u;
    const auto add = [&](std::uint32_t value) { hash = (hash ^ value) * 16777619u; };
    for (const std::uint16_t entry : cell->entry) add(entry);
    add(static_cast<std::uint32_t>(world.walk(x, y)));
    add(static_cast<std::uint32_t>(world.blast(x, y)));
    return hash == 0 ? 1 : hash;
}

}  // namespace

PlanMap read_plan_map(const HeightSolveState& s, const PlanSource& src, std::vector<PlanHole>* holes) {
    using Cell = PlanMap::Cell;
    PlanMap map;
    map.resize(s.w, s.h);
    bool has_blast = false;
    for (int i = 0; i < s.n && !has_blast; ++i) {
        has_blast = s.world.blast(s.x0 + i % s.w, s.y0 + i / s.w) != Walk::Unknown;
    }
    if (has_blast) map.blast.assign(static_cast<std::size_t>(s.n), 0);
    const auto beside_cliff = [&](int i) {
        bool found = false;
        around(s, i, [&](int k) { found = found || src.cliff[static_cast<std::size_t>(k)] != 0; });
        return found;
    };
    for (int i = 0; i < s.n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        const CellPaint& p = src.paint[k];
        const ArtCell& c = s.cells[k];
        const bool body = (c.prop >= 0 && !c.prop_overlay_clear && !src.behind[k]) || c.stood || (c.tree >= 0 && c.tree_stem);
        // The stones along a plateau's edge are drawn before the leaves behind it.
        const bool object = body || c.tree >= 0 || (p.canopy && p.edge < kRimPixels);
        // Under a single tree's crown the layer below goes on with the ground.
        const bool shaded = c.tree >= 0 && !p.canopy && p.ground_under;
        // And so does the cliff behind it, if there is one beside (13/3).
        const bool before_rock = c.tree >= 0 && !body && !p.canopy && !shaded && p.rock_under >= kRockPixels && beside_cliff(i);
        if (walkable(s, i)) {
            map.cells[k] = Cell::Open;
            map.behind[k] = !object && p.over >= kUnderPixels && !p.crown;
        } else if (!p.known) {
            map.cells[k] = Cell::Blank;
            map.air[k] = is_air(s, src, i);
        } else if (src.sunk[k]) {
            map.cells[k] = Cell::Object;
        } else if (src.terrain[k] == kTerrain && src.cliff[k] && c.prop >= 0) {
            map.cells[k] = Cell::Rock;
        } else if (body || (object && !src.cliff[k] && !shaded && !before_rock)) {
            map.cells[k] = Cell::Object;
        } else if (src.cliff[k] || is_falling(p) || before_rock) {
            map.cells[k] = Cell::Rock;
        } else if (is_level_water(p)) {
            map.cells[k] = Cell::Water;
        } else {
            map.cells[k] = Cell::Ground;
        }
        map.rim[k] = is_edge_in_line(p);
        map.fall[k] = is_falling(p);
        map.wet[k] = is_level_water(p) && !body;
        // Planks, or their posts and front edge: blocked, that must be no cliff's foot.
        const bool planks = walkable(s, i) ? !is_level_water(p) : p.pool - p.water >= kRimPixels && (is_level_water(p) || !p.kit);
        map.over_pool[k] = p.pool >= kUnderPixels && planks && !p.crown && !p.canopy;
        map.wood[k] = map.cells[k] == Cell::Object && !body;
        const bool model = map.cells[k] == Cell::Object && c.prop >= 0 && !c.prop_overlay_clear && !src.behind[k];
        map.model[k] = model ? static_cast<std::uint8_t>(1 + c.prop % 255) : std::uint8_t{0};
        map.sunk[k] = map.cells[k] == Cell::Object ? src.sunk[k] : std::uint8_t{0};
        map.dark[k] = p.shaded;
        map.lit[k] = p.lit;
        map.hidden[k] = map.cells[k] == Cell::Rock && (p.canopy || before_rock || (p.crown && p.over >= kUnderPixels));
        map.specks[k] = map.cells[k] == Cell::Ground || map.cells[k] == Cell::Open ? std::min<std::uint8_t>(255, static_cast<std::uint8_t>(p.rock + p.lit)) : std::uint8_t{0};
        map.paved[k] = (map.cells[k] == Cell::Open || map.cells[k] == Cell::Ground || model) && is_paved(s, p, i);
        if (has_blast) map.blast[k] = s.world.blast(s.x0 + i % s.w, s.y0 + i / s.w) == Walk::Open;
        map.drawn[k] = content_of(s.world, s.x0 + i % s.w, s.y0 + i / s.w);
    }
    drop_cracked_ground(&map);
    close_ringed_tops(&map);
    uncover_walls(s, src, &map);
    find_caves(s, src, map, holes);
    find_arches(s, src, map, holes);
    close_holes(*holes, &map);
    for (std::size_t k = 0; k < map.cells.size(); ++k) {
        if (map.cells[k] == Cell::Open) map.specks[k] = 0;
    }
    open_bridges(&map, find_bridges(s));
    open_bridges(&map, find_painted_decks(map));
    join_pools(&map);
    if (!src.basin.empty()) Basins(s, src, &map).fill();
    return map;
}

}  // namespace detail

// Enemies clear the walk map under their feet as they go, through rock and
// water too. A cell the game opens for good, a door or a passage, is painted as
// ground by then.
bool close_footprints(WorldMap* world, const PlanArt& art) {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    if (!art.materials || !world->rom_extent(&x0, &y0, &x1, &y1)) return false;
    const detail::PlanPainter painter(*world, nullptr, art, {});
    bool closed = false;
    for (int wy = y0; wy < y1; ++wy) {
        for (int wx = x0; wx < x1; ++wx) {
            const WorldCell* cell = world->opened_live(wx, wy) ? world->cell(wx, wy) : nullptr;
            if (!cell) continue;
            const detail::CellPaint p = painter.read(*cell);
            if (p.ground && p.rock < detail::kRockPixels && p.water < detail::kWaterPixels) continue;
            world->block(wx, wy);
            closed = true;
        }
    }
    return closed;
}

namespace {

void raise(ArtCell* c, int by) {
    const auto up = [by](std::int8_t* level) { *level = static_cast<std::int8_t>(std::clamp(*level + by, -128, 127)); };
    for (std::int8_t* level : {&c->ground, &c->lift, &c->base, &c->art_base, &c->stand}) up(level);
    if (c->eave != ArtCell::NoEave) up(&c->eave_lift);
}

}  // namespace

// An object stands level on the ground in front of it, whatever lies under its
// own cells; all the rest rises with the plan's cell under it.
void HeightModel::raise_onto_plan(TerrainPlan plan) {
    plan_ = std::move(plan);
    const int n = w_ * h_;
    const auto level_at = [&](int x, int y) {
        if (x < 0 || y < 0 || x >= w_ || y >= h_) return 0;
        const PlanCell& p = plan_.at(x, y);
        if (hangs(p)) return static_cast<int>(p.terrace);
        return static_cast<int>(p.deck >= 0 ? p.deck : p.level);
    };
    std::vector<int> up(static_cast<std::size_t>(n), 0);
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(n), 0);
    std::vector<int> object;
    for (int start = 0; start < n; ++start) {
        const auto k0 = static_cast<std::size_t>(start);
        if (seen[k0]) continue;
        if (!cells_[k0].stood) {
            up[k0] = level_at(start % w_, start / w_);
            continue;
        }
        object.assign(1, start);
        seen[k0] = 1;
        std::map<int, int> feet;
        for (std::size_t head = 0; head < object.size(); ++head) {
            const int x = object[head] % w_, y = object[head] / w_;
            const ArtCell& c = cells_[static_cast<std::size_t>(object[head])];
            if (c.kind == ArtCell::Face) ++feet[level_at(x, std::min(c.face_bottom + 1 - y0_, h_ - 1))];
            for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
                if (x + dx < 0 || y + dy < 0 || x + dx >= w_ || y + dy >= h_) continue;
                const int k = (y + dy) * w_ + x + dx;
                if (seen[static_cast<std::size_t>(k)] || !cells_[static_cast<std::size_t>(k)].stood) continue;
                seen[static_cast<std::size_t>(k)] = 1;
                object.push_back(k);
            }
        }
        int level = level_at(start % w_, start / w_), votes = 0;
        for (const auto& [at, count] : feet) {
            if (count > votes) {
                votes = count;
                level = at;
            }
        }
        for (const int k : object) up[static_cast<std::size_t>(k)] = level;
    }
    for (int i = 0; i < n; ++i) {
        const auto k = static_cast<std::size_t>(i);
        ArtCell& c = cells_[k];
        if (c.kind == ArtCell::Unknown) continue;
        const PlanCell& p = plan_.cells[k];
        c.overhang = -1;
        c.over_mesa = false;
        if (!c.stood) {  // ground lies at the plan's level and nowhere else
            c.kind = ArtCell::Ground;
            c.lift = c.base = c.art_base = c.stand = 0;
        }
        raise(&c, up[k]);
        c.slope = p.ramp && !c.stood;
        c.groundless = c.groundless || p.borrowed;
        c.sunken = p.sunken;
        // Past a drop the map shows no foot of: nothing stands there, and the
        // brow's side hangs down past it.
        c.void_side = p.kind == PlanCell::Kind::Void && !c.stood;
    }
    for (TreeProp& t : trees_) {
        t.floor += level_at(static_cast<int>(t.trunk_x / 8.0f) - x0_, t.foot - 1 - y0_);
    }
}

HeightModel HeightModel::on_level_ground() const {
    HeightModel level = *this;
    level.plan_ = TerrainPlan{};
    for (ArtCell& c : level.cells_) {
        c.slope = c.void_side = false;
        raise(&c, -c.ground);
    }
    return level;
}

}  // namespace log2v
