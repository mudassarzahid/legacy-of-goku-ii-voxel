// Step 3 of build_terrain(): the column mesh. Every grid cell's top, its
// upright faces with per-pixel relief, smooth slopes and
// curved cliff rims, then the cave-wall post-pass on the cliff field.
#include "voxel/PlanRim.h"
#include "voxel/TerrainInternal.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdlib>
#include <map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace log2v::detail {
namespace {

// How far a flat cliff top looks for ground at its own height (cells): a
// terrace's ground lies a few columns off at most (Area 51's bottom rock).
constexpr int kFlatGroundReach = 8;

void push_side_shadow(std::vector<Vertex>& out, Side side, float x0, float z0, float yb, float yt) {
    const float x1 = x0 + kCell, z1 = z0 + kCell;
    Vertex bl, br, tr, tl;
    switch (side) {
        case Side::South:
            bl = {x0, yb, z1, 0, 0, 1};
            br = {x1, yb, z1, 0, 0, 1};
            tr = {x1, yt, z1, 0, 0, 1};
            tl = {x0, yt, z1, 0, 0, 1};
            break;
        case Side::North:
            bl = {x1, yb, z0, 0, 0, 1};
            br = {x0, yb, z0, 0, 0, 1};
            tr = {x0, yt, z0, 0, 0, 1};
            tl = {x1, yt, z0, 0, 0, 1};
            break;
        case Side::East:
            bl = {x1, yb, z1, 0, 0, 1};
            br = {x1, yb, z0, 0, 0, 1};
            tr = {x1, yt, z0, 0, 0, 1};
            tl = {x1, yt, z1, 0, 0, 1};
            break;
        case Side::West:
            bl = {x0, yb, z0, 0, 0, 1};
            br = {x0, yb, z1, 0, 0, 1};
            tr = {x0, yt, z1, 0, 0, 1};
            tl = {x0, yt, z0, 0, 0, 1};
            break;
    }
    out.push_back(bl); out.push_back(br); out.push_back(tr);
    out.push_back(bl); out.push_back(tr); out.push_back(tl);
}

int relief_depth(const std::uint8_t* texel) {
    if (texel[3] == 0) return -1;
    const int lum = (texel[0] * 77 + texel[1] * 150 + texel[2] * 29) >> 8;
    return lum < 72 ? 0 : (lum < 150 ? 1 : 2);
}

void emit_relief(std::vector<TileVertex>& out, const std::uint8_t* rgba64,
                 std::uint16_t entry, const ReliefFrame& f, float base, float shade,
                 float side_shade, float fade, bool back_sides, bool building = false) {
    const bool hflip = (entry & 0x0400u) != 0, vflip = (entry & 0x0800u) != 0;
    const UvRect uv = uv_of(entry);
    const float layer = layer_of(entry, false) + (building ? kBuildingLayer : 0.0f);
    int depth[8][8];
    for (int py = 0; py < 8; ++py) {
        for (int px = 0; px < 8; ++px) {
            const int sx = hflip ? 7 - px : px, sy = vflip ? 7 - py : py;
            depth[py][px] = relief_depth(rgba64 + (sy * 8 + sx) * 4);
        }
    }
    auto point = [&](float x, float y, float d) {
        return f.origin + f.ux * x + f.vy * y + f.n * (base + d);
    };
    auto tu = [&](float x) { return uv.u0 + (uv.u1 - uv.u0) * (x / 8.0f); };
    auto tv = [&](float y) { return uv.v0 + (uv.v1 - uv.v0) * (y / 8.0f); };
    auto vert = [&](const Vec3& p, float u, float v, float s) {
        return TileVertex{p.x, p.y, p.z, u, v, layer, s, fade};
    };
    for (int py = 0; py < 8; ++py) {
        int px = 0;
        while (px < 8) {
            const int d = depth[py][px];
            if (d < 0) {
                ++px;
                continue;
            }
            int end = px;
            while (end + 1 < 8 && depth[py][end + 1] == d) ++end;
            const float fd = static_cast<float>(d);
            push_quad(out, vert(point(px, py, fd), tu(px), tv(py), shade),
                      vert(point(end + 1, py, fd), tu(end + 1), tv(py), shade),
                      vert(point(end + 1, py + 1, fd), tu(end + 1), tv(py + 1), shade),
                      vert(point(px, py + 1, fd), tu(px), tv(py + 1), shade));
            px = end + 1;
        }
    }
    auto neighbour = [&](int x, int y) {
        if (x < 0 || y < 0 || x >= 8 || y >= 8) return 0;
        return std::max(0, depth[y][x]);
    };
    for (int py = 0; py < 8; ++py) {
        for (int px = 0; px < 8; ++px) {
            const int d = depth[py][px];
            if (d <= 0) continue;
            const float u = tu(px + 0.5f), v = tv(py + 0.5f);
            const float fd = static_cast<float>(d);
            auto wall = [&](const Vec3& a, const Vec3& b, float lo) {
                const Vec3 a0 = a + f.n * lo, b0 = b + f.n * lo;
                const Vec3 a1 = a + f.n * fd, b1 = b + f.n * fd;
                push_quad(out, vert(a0, u, v, side_shade), vert(b0, u, v, side_shade),
                          vert(b1, u, v, side_shade), vert(a1, u, v, side_shade));
            };
            const float x0 = px + kReliefInset, x1 = px + 1 - kReliefInset;
            const float y0 = py + kReliefInset, y1 = py + 1 - kReliefInset;
            const Vec3 o = point(0, 0, 0);
            auto at = [&](float x, float y) { return o + f.ux * x + f.vy * y; };
            if (const int r = neighbour(px + 1, py); r < d) wall(at(x1, py), at(x1, py + 1), static_cast<float>(r));
            if (const int l = neighbour(px - 1, py); l < d) wall(at(x0, py), at(x0, py + 1), static_cast<float>(l));
            if (const int t = neighbour(px, py - 1); t < d) wall(at(px, y0), at(px + 1, y0), static_cast<float>(t));
            if (back_sides) {
                if (const int b = neighbour(px, py + 1); b < d) wall(at(px, y1), at(px + 1, y1), static_cast<float>(b));
            }
        }
    }
}

ReliefFrame side_frame(Side side, float x0, float z0, float yt) {
    const float x1 = x0 + kCell, z1 = z0 + kCell;
    switch (side) {
        case Side::South: return {Vec3{x0, yt, z1}, Vec3{1, 0, 0}, Vec3{0, -1, 0}, Vec3{0, 0, 1}};
        case Side::North: return {Vec3{x1, yt, z0}, Vec3{-1, 0, 0}, Vec3{0, -1, 0}, Vec3{0, 0, -1}};
        case Side::East: return {Vec3{x1, yt, z1}, Vec3{0, 0, -1}, Vec3{0, -1, 0}, Vec3{1, 0, 0}};
        default: return {Vec3{x0, yt, z0}, Vec3{0, 0, 1}, Vec3{0, -1, 0}, Vec3{-1, 0, 0}};
    }
}

// emit_columns' state: the grid's precomputed masks and the helpers every
// phase reads. Phases run in the order emit_columns() calls them.
struct ColumnEmitter {
    explicit ColumnEmitter(TerrainBuildCtx& c)
        : ctx(c), x0(c.x0), y0(c.y0), w(c.w), gh(c.gh), hm(c.hm), cfg(c.cfg),
          grid_n(static_cast<std::size_t>(c.w * c.gh)), smooth_ok(grid_n, 0), is_slope_cell(grid_n, 0), even_top(grid_n, 0.0f),
          cliff_locked(grid_n, 0), cell_rim_mask(grid_n, ~0ull), cell_rim_lo(grid_n, -1), cell_art_brow(grid_n, 0),
          cell_fringe(grid_n, 0), light_boxes(light_clears(c.hm)) {}

    static constexpr float kCliffLightOffset = 5.0f;

    TerrainBuildCtx& ctx;
    const int x0, y0, w, gh;
    const HeightModel& hm;
    const TerrainConfig& cfg;
    const std::size_t grid_n;
    // Level bits each ground tile sits at (find_ground_levels).
    std::array<std::uint64_t, 1024> ground_level_mask{};
    // Smooth-slope participation (find_smooth_slopes).
    std::vector<std::uint8_t> smooth_ok;
    std::vector<std::uint8_t> is_slope_cell;
    std::vector<float> even_top;  // of those cells: `top`, unrounded where the plan has it so
    std::vector<std::uint8_t> cliff_locked;
    // Per-pixel plateau silhouettes of curved cliff rims (carve_rim_masks).
    std::vector<std::uint64_t> cell_rim_mask;
    std::vector<std::int16_t> cell_rim_lo;
    // Brow cells whose edge is the art's own rock tops (no cap lip there).
    std::vector<std::uint8_t> cell_art_brow;
    // Grass the art hangs over each brow's south face (CliffColumn::fringe).
    std::vector<std::uint32_t> cell_fringe;
    std::vector<PropClear> light_boxes;
    std::vector<std::uint16_t> free_wall;  // by level, find_free_wall
    const bool open_room = cfg.in_the_open && hm.indoors();
    const bool sharp_edge = open_room || cfg.over_clouds;
    // Wall layers carrying 2D cliff-flank/foot spillover on open lower ground.
    std::vector<std::uint8_t> cliff_spill_hide;
    // Ground tiles of rock (kRockGround) and the walkable ones of them that
    // edge a summit's undrawn side (kVoidEdge, mark_void_edge_rock).
    static constexpr std::uint8_t kRockGround = 1, kVoidEdge = 2, kRockOverlay = 4;
    std::vector<std::uint8_t> ground_rock;


    int top_at(int gx, int gz) const {
        if (gx < 0 || gz < 0 || gx >= w || gz >= gh) return -1;
        return ctx.at(gx, gz).top;
    }

    bool is_rock_slope(int gx, int gz) const {
        return gx >= 0 && gz >= 0 && gx < w && gz < gh && ctx.at(gx, gz).rock_slope;
    }

    // The rock slopes meet the ground as it is drawn: ramps are smooth.
    void lay_slopes_and_water() {
        const SlopeSurroundings around{
            [this](int gx, int gz, int px, int pz) {
                const float tx = (static_cast<float>(px) + 0.5f) / 8.0f, tz = (static_cast<float>(pz) + 0.5f) / 8.0f;
                const float north = corner_height(gx, gz, gx, gz) * (1.0f - tx) + corner_height(gx, gz, gx + 1, gz) * tx;
                const float south = corner_height(gx, gz, gx, gz + 1) * (1.0f - tx) + corner_height(gx, gz, gx + 1, gz + 1) * tx;
                return north * (1.0f - tz) + south * tz;
            },
            [this](int gx, int gz, int px, int pz) { return corner_height(gx, gz, gx + px / 8, gz + pz / 8); },
            [this](int gx, int gz) { return cell_fade(gx, gz, ctx.at(gx, gz).top); }};
        build_slopes_and_water(ctx, around);
    }

    // How much light reaches the side a map is cut off at: less the further below its ground.
    static float dusk(int level) { return std::max(0.12f, 1.0f + 0.045f * static_cast<float>(std::min(level, 0))); }

    // The lowest row of the side a map is cut off at, before the cell (gx, gz) past its edge: a
    // block below its ground, or below that of the map beside it where that lies deeper.
    int cut_side_foot(int gx, int gz) const {
        if (!cfg.seam_skirts || hm.indoors()) return 0;
        const PlanCell past = hm.plan_past(x0 + gx, y0 + gz);
        const float there = past.kind == PlanCell::Kind::Void ? 0.0f : std::min(past.height, static_cast<float>(past.level)) + static_cast<float>(hm.base());
        return std::min(0, static_cast<int>(std::floor(there))) - 1;
    }

    // Where sculpted ground reaches the end of the map its cut side goes down to
    // the slab's base, as a column's does (emit_cells).
    void hang_slope_skirts() {
        constexpr float kInset = -0.04f;
        for (int gz = 0; gz < gh; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                if (!is_rock_slope(gx, gz) || cell_fade(gx, gz, ctx.at(gx, gz).top) < 0.99f) continue;
                const std::int32_t slope = ctx.cliff_field->cols[static_cast<std::size_t>(gz * w + gx)].slope;
                if (slope < 0 || hangs(hm.plan_at(x0 + gx, y0 + gz))) continue;
                const RockSlopeTile& tile = ctx.cliff_field->slopes[static_cast<std::size_t>(slope)];
                const float x0px = static_cast<float>(gx) * kCell, z0px = static_cast<float>(gz) * kCell;
                const struct { Side side; int nx, nz; float shade; } sides[4] = {
                    {Side::South, gx, gz + 1, cfg.south_shade}, {Side::North, gx, gz - 1, cfg.north_shade},
                    {Side::East, gx + 1, gz, cfg.east_shade}, {Side::West, gx - 1, gz, cfg.west_shade}};
                for (const auto& s : sides) {
                    if (top_at(s.nx, s.nz) >= 0) continue;
                    const int lowest = cut_side_foot(s.nx, s.nz);
                    std::array<float, 8> top{};  // of its pixels, left to right as push_side has them
                    for (int k = 0; k < 8; ++k) {
                        const int px = s.side == Side::South ? k : s.side == Side::North ? 7 - k : s.side == Side::East ? 7 : 0;
                        const int pz = s.side == Side::East ? 7 - k : s.side == Side::West ? k : s.side == Side::South ? 7 : 0;
                        top[static_cast<std::size_t>(k)] = static_cast<float>(tile.top[static_cast<std::size_t>(pz * 8 + px)]) / 8.0f;
                    }
                    const int whole = static_cast<int>(*std::min_element(top.begin(), top.end()) / kCell);
                    for (int level = whole - 1; level >= lowest; --level) {
                        const float yb = static_cast<float>(level) * kCell;
                        push_side(ctx.out->vertices, s.side, x0px, z0px, yb, yb + kCell, kInset, rock_tile(gx, gz, level), true,
                                  s.shade * dusk(level), s.shade * dusk(level + 1), 1.0f, true);
                    }
                    for (int k = 0; k < 8; ++k) {
                        for (int level = whole; static_cast<float>(level) * kCell < top[static_cast<std::size_t>(k)]; ++level) {
                            push_side_pixel(s.side, x0px, z0px, k, static_cast<float>(level) * kCell,
                                            std::min(top[static_cast<std::size_t>(k)], static_cast<float>(level + 1) * kCell),
                                            kInset, rock_tile(gx, gz, level), s.shade);
                        }
                    }
                }
            }
        }
    }
    // Planks that no model stands for, as the game paints them: boards in the air,
    // as high as the bank they lead from, with the water between them.
    void lay_decks() {
        constexpr float kBoard = 3.0f, kOverBank = 1.0f, kOverWater = 1.5f;
        if (!ctx.tile_rgba) return;
        const auto cell_of = [&](int gx, int gz) {
            const bool inside = gx >= 0 && gz >= 0 && gx < w && gz < ctx.h && hm.at(x0 + gx, y0 + gz).prop < 0;
            const PlanCell p = inside ? hm.plan_at(x0 + gx, y0 + gz) : PlanCell{};
            return p.vault ? PlanCell{} : p;
        };
        struct Pixel {
            std::uint16_t entry = 0;  // 0: no board here
            int relief = 0;
        };
        const auto board = [&](int px, int pz) {
            if (px < 0 || pz < 0 || cell_of(px / 8, pz / 8).deck < 0) return Pixel{};
            const int wx = x0 + px / 8, wy = y0 + pz / 8;
            const WorldCell* cell = ctx.world.cell(wx, wy);
            for (auto bg = ctx.wall_layers.rbegin(); cell && bg != ctx.wall_layers.rend(); ++bg) {
                const std::uint16_t e = cell->entry[*bg];
                const int x = (e & 0x0400u) != 0 ? 7 - px % 8 : px % 8, y = (e & 0x0800u) != 0 ? 7 - pz % 8 : pz % 8;
                const std::uint8_t* t = ctx.tile_px(e) + (y * 8 + x) * 4;
                // Round a post in the water foam is painted too, and wood is no blue.
                if (e && t[3] != 0 && (ctx.world.walk(wx, wy) == Walk::Open || t[0] > t[2] + 24)) return Pixel{e, relief_depth(t)};
            }
            return Pixel{};
        };
        const struct { int dx, dz; float shade; } sides[4] = {
            {0, 1, cfg.south_shade}, {0, -1, cfg.north_shade}, {1, 0, cfg.east_shade}, {-1, 0, cfg.west_shade}};
        std::vector<TileVertex>& out = ctx.out->vertices;
        for (int gz = 0; gz < ctx.h; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const PlanCell self = cell_of(gx, gz);
                if (self.deck < 0) continue;
                const float base = std::max(static_cast<float>(self.deck) * kCell + kOverBank,
                                            static_cast<float>(self.level) * kCell + cfg.light_lift + kOverWater);
                const float fade = art_fade(ctx, gx, gz);
                for (int p = 0; p < 64; ++p) {
                    const int px = gx * 8 + p % 8, pz = gz * 8 + p / 8;
                    const Pixel at = board(px, pz);
                    if (!at.entry) continue;
                    const UvRect uv = uv_of(at.entry);
                    const float u = uv.u0 + (uv.u1 - uv.u0) * (static_cast<float>(p % 8) + 0.5f) / 8.0f;
                    const float v = uv.v0 + (uv.v1 - uv.v0) * (static_cast<float>(p / 8) + 0.5f) / 8.0f;
                    const auto quad = [&](const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d, float shade) {
                        const auto corner = [&](const Vec3& q) { return TileVertex{q.x, q.y, q.z, u, v, layer_of(at.entry, false), shade, fade}; };
                        push_quad(out, corner(a), corner(b), corner(c), corner(d));
                    };
                    const float x = static_cast<float>(px), z = static_cast<float>(pz), top = base + static_cast<float>(at.relief);
                    quad({x, top, z}, {x + 1, top, z}, {x + 1, top, z + 1}, {x, top, z + 1}, cfg.top_shade);
                    for (const auto& s : sides) {
                        const Pixel next = board(px + s.dx, pz + s.dz);
                        const float low = next.entry ? base + static_cast<float>(next.relief) : base - kBoard;
                        if (low >= top) continue;
                        const float ax = x + (s.dx > 0 ? 1.0f : 0.0f), az = z + (s.dz > 0 ? 1.0f : 0.0f);
                        const float bx = ax + (s.dx == 0 ? 1.0f : 0.0f), bz = az + (s.dz == 0 ? 1.0f : 0.0f);
                        quad({ax, low, az}, {bx, low, bz}, {bx, top, bz}, {ax, top, az}, s.shade);
                    }
                }
            }
        }
    }

    // One pixel column of push_side's solid face, the k-th from its left.
    void push_side_pixel(Side side, float x0px, float z0px, int k, float yb, float yt, float outward, std::uint16_t entry, float shade) {
        const UvRect uv = uv_of(entry);
        const float layer = solid_layer_of(entry);
        const auto corner = [&](int at, float y) {
            const auto along = static_cast<float>(at);
            const float x = side == Side::South ? x0px + along : side == Side::North ? x0px + kCell - along
                            : side == Side::East ? x0px + kCell + outward : x0px - outward;
            const float z = side == Side::East ? z0px + kCell - along : side == Side::West ? z0px + along
                            : side == Side::South ? z0px + kCell + outward : z0px - outward;
            const float down = 1.0f - (y - std::floor(yb / kCell) * kCell) / kCell;
            return TileVertex{x, y, z, uv.u0 + (uv.u1 - uv.u0) * along / 8.0f, uv.v0 + (uv.v1 - uv.v0) * down, layer, shade, 1.0f};
        };
        push_quad(ctx.out->vertices, corner(k, yb), corner(k + 1, yb), corner(k + 1, yt), corner(k, yt));
    }

    // The art row that lands on row gz of the grid when it is lifted to `level`.
    int art_row(int gz, int level) const { return hm.planned() ? gz : gz - level; }

    static int ao(int s1, int s2, int corner) { return (s1 && s2) ? 3 : s1 + s2 + corner; }

    // `level`: the top a cell with no column of its own is read at.
    float cell_fade(int gx, int gz, int level) {
        if (hm.overlook() || ctx.cave()) return 1.0f;
        if (gx >= 0 && gz >= 0 && gx < w && gz < gh) {
            const GridCell& g = ctx.at(gx, gz);
            // On a plan the ground may show art borrowed from anywhere: the
            // cell itself is what lies near the unseen, or does not.
            if (g.top >= 0 && hm.planned() && gz < ctx.h) return art_fade(ctx, gx, gz);
            if (g.top >= 0 && g.art >= 0) return art_fade(ctx, g.art % w, g.art / w);
        }
        // Unseen art a seam pad marks (a frontier above zero) lies in the
        // stitched neighbour map, whose ground goes on: the edge does not
        // feather there, or both maps dither a band along the seam.
        const int ay = art_row(gz, level);
        if (gx < 0 || ay < 0 || gx >= w || ay >= ctx.h) return 0.0f;
        if (hm.at(x0 + gx, y0 + ay).kind != ArtCell::Unknown) return 0.0f;
        return art_fade(ctx, gx, ay);
    }

    float corner_fade(int gx, int gz, int dx, int dz, int level) {
        return 0.25f * (cell_fade(gx, gz, level) + cell_fade(gx + dx, gz, level) +
                        cell_fade(gx, gz + dz, level) + cell_fade(gx + dx, gz + dz, level));
    }

    bool one_colour(std::uint16_t entry) {
        if (!ctx.tile_rgba || !entry || ctx.is_animated(entry)) return false;
        const std::uint8_t* px = ctx.tile_px(entry);
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] == 0 || px[p * 4] != px[0] || px[p * 4 + 1] != px[1] ||
                px[p * 4 + 2] != px[2]) {
                return false;
            }
        }
        return true;
    }

    bool unpainted(const WorldCell& c) const {
        for (int bg = 0; bg < 4; ++bg) {
            if (c.entry[bg] && ctx.world.world_layer(bg) && !ctx.world.light_layer(bg)) return false;
        }
        return true;
    }

    // The outer rim of a room, painted over nothing at all.
    bool rim_over_nothing(const WorldCell& c, int art) const {
        if (c.entry[ctx.ground] || !hm.indoors()) return false;
        for (int d = 0; d < 9; ++d) {
            const int x = x0 + art % w + d % 3 - 1, y = y0 + art / w + d / 3 - 1;
            if (hm.inside(x, y) && hm.at(x, y).outside) return true;
        }
        return false;
    }

    std::uint16_t ground_of(const WorldCell* c) {
        const std::uint16_t e = c->entry[ctx.ground];
        return e ? e : ctx.out->filler_entry;
    }

    std::uint16_t rock_tile(int gx, int gz, int level) {
        const unsigned mix = static_cast<unsigned>(gx) * 73856093u ^
                             static_cast<unsigned>(gz) * 19349663u ^
                             static_cast<unsigned>(level) * 83492791u;
        return ctx.rock[mix % ctx.rock.size()];
    }

    // An object that stands on the last row of the map shows its front past that.
    bool ends_in_front(Side side, int gx, int gz, int level) const {
        return side == Side::South && hm.planned() && ctx.faces.contains(face_key(gx, gz, level));
    }

    // What the walls the pack gives mostly show at each level, 0 for a window: their sides wear it,
    // where their own tiles have the outlines of a curve.
    void find_free_wall() {
        if (!open_room) return;
        std::map<int, std::map<std::uint16_t, int>> seen;
        std::map<int, int> across;
        int widest = 0;
        for (int i = 0; i < w * ctx.h; ++i) {
            const ArtCell& a = hm.at(x0 + i % w, y0 + i / w);
            const WorldCell* cell = ctx.art[static_cast<std::size_t>(i)];
            const int level = a.art_base + a.face_bottom - y0 - i / w;
            if (!a.given || a.kind != ArtCell::Face || !cell || level < 0) continue;
            std::uint16_t shown = cell->entry[ctx.ground];
            for (const int bg : ctx.wall_layers) shown = cell->entry[bg] ? cell->entry[bg] : shown;
            ++seen[level][shown];
            widest = std::max(widest, ++across[level]);
        }
        for (auto& [level, tiles] : seen) {
            tiles[0] += widest - across[level];  // a window is no art at all
            free_wall.resize(static_cast<std::size_t>(level) + 1);
            free_wall.back() = std::max_element(tiles.begin(), tiles.end(), [](const auto& l, const auto& r) { return l.second < r.second; })->first;
        }
    }

    // What the picture shows where the map is over: the dark round a room, or the one colour of the
    // tiles the pack calls void.
    struct Outside {
        static constexpr int kBlack = 24;  // of the three channels together
        std::vector<std::uint32_t> colours;
        static std::uint32_t colour(const std::uint8_t* c) { return static_cast<std::uint32_t>(c[0] | c[1] << 8 | c[2] << 16); }
        bool operator()(const std::uint8_t* c) const {
            return c[0] + c[1] + c[2] <= kBlack || std::find(colours.begin(), colours.end(), colour(c)) != colours.end();
        }
    };
    Outside find_outside() const {
        Outside out;
        for (int i = 0; i < w * ctx.h; ++i) {
            const WorldCell* cell = ctx.art[static_cast<std::size_t>(i)];
            if (!cell || !hm.at(x0 + i % w, y0 + i / w).outside) continue;
            for (const std::uint16_t e : cell->entry) {
                if (!e || ctx.painted(e) != 64) continue;
                const std::uint8_t* px = ctx.tile_px(e);
                bool one = !out(px);
                for (int p = 1; p < 64 && one; ++p) one = Outside::colour(px + 4 * p) == Outside::colour(px);
                if (one) out.colours.push_back(Outside::colour(px));
            }
        }
        return out;
    }

    // The pixels of a cell that are of the map, by what lies on top; `over` lends it the layers over the walker.
    std::uint64_t inside_pixels(const Outside& outside, const WorldCell& cell, const WorldCell* over = nullptr) const {
        std::uint64_t shown = 0;
        const auto paint = [&](std::uint16_t e) {
            const std::uint8_t* px = e ? ctx.tile_px(e) : nullptr;
            for (int p = 0; px && p < 64; ++p) {
                const std::uint8_t* c = px + 4 * ((((e & 0x0800u) ? 7 - p / 8 : p / 8) * 8) + ((e & 0x0400u) ? 7 - p % 8 : p % 8));
                if (c[3] == 0) continue;
                const std::uint64_t bit = 1ull << p;
                shown = outside(c) ? shown & ~bit : shown | bit;
            }
        };
        paint(cell.entry[ctx.ground]);
        for (const int bg : ctx.wall_layers) paint((over && (ctx.over_mask & (1u << bg)) != 0 ? *over : cell).entry[bg]);
        return shown;
    }

    // Where a landscape or the sky lies round it, the map ends where its picture does: what is not
    // of it and hangs together with what is outside is cut away, not a hole in the floor.
    void cut_open_border() {
        if (!sharp_edge || !ctx.tile_rgba) return;
        const Outside outside = find_outside();
        std::vector<std::uint64_t> shown(static_cast<std::size_t>(w * ctx.h), ~0ull);
        std::vector<int> reach;
        std::vector<std::uint8_t> cut(shown.size(), 0);
        for (int i = 0; i < w * ctx.h; ++i) {
            const auto at = static_cast<std::size_t>(i);
            if (ctx.art[at]) shown[at] = inside_pixels(outside, *ctx.art[at]);
            const ArtCell& a = hm.at(x0 + i % w, y0 + i / w);
            const bool nothing = cfg.over_clouds && (!ctx.art[at] || shown[at] == 0);
            if (!a.outside && !nothing && !(a.given && shown[at] != ~0ull)) continue;
            cut[at] = 1;
            reach.push_back(i);
        }
        for (std::size_t n = 0; n < reach.size(); ++n) {
            for (int k = 0; k < 9; ++k) {
                const int x = reach[n] % w + k % 3 - 1, y = reach[n] / w + k / 3 - 1;
                if (x < 0 || y < 0 || x >= w || y >= ctx.h) continue;
                const int next = y * w + x;
                if (cut[static_cast<std::size_t>(next)] || shown[static_cast<std::size_t>(next)] == ~0ull) continue;
                cut[static_cast<std::size_t>(next)] = 1;
                reach.push_back(next);
            }
        }
        for (std::size_t i = 0; i < ctx.grid.size(); ++i) {
            const GridCell& g = ctx.grid[i];
            const WorldCell* art = g.top >= 0 && g.art >= 0 ? ctx.art[static_cast<std::size_t>(g.art)] : nullptr;
            if (!art) continue;
            if (g.over_art >= 0) {
                if (cut[static_cast<std::size_t>(g.over_art)]) cell_rim_mask[i] = inside_pixels(outside, *art, ctx.art[static_cast<std::size_t>(g.over_art)]);
            } else if (!g.fill && cut[static_cast<std::size_t>(g.art)]) {
                static const WorldCell bare{};
                const std::uint64_t left = g.hide_over ? inside_pixels(outside, *art, &bare) : shown[static_cast<std::size_t>(g.art)];
                if (left != 0 || !g.hide_over) cell_rim_mask[i] = left;
            }
        }
    }

    // Floor filled in where the picture has a wall the pack gives, in a room with a landscape round it.
    bool behind_free_wall(const GridCell& g, int gx, int gz) const {
        if (g.top != 0 || !hm.inside(x0 + gx, y0 + gz)) return false;
        const ArtCell& here = hm.at(x0 + gx, y0 + gz);
        return here.gone || (here.given && here.kind == ArtCell::Face) || (here.given && here.lift > 0);
    }

    // Two grounds meet under a fence, which the picture has it cover: on either side of its line lies
    // what lies next to the cell there. Empty where no fence parts it.
    struct GroundPart {
        std::uint16_t entry = 0;
        std::uint64_t pixels = 0;
    };
    std::vector<GroundPart> parted_by_fence(int wx, int wy) const {
        const PropClear& fence = hm.prop_clears()[static_cast<std::size_t>(hm.at(wx, wy).prop)];
        if (fence.verge_x < 0 && fence.verge_z < 0) return {};
        std::array<GroundPart, 4> parts{};
        for (int p = 0; p < 64; ++p) {
            const int east = fence.verge_x >= 0 && wx * 8 + p % 8 >= fence.verge_x ? 1 : 0;
            const int south = fence.verge_z >= 0 && wy * 8 + p / 8 >= fence.verge_z ? 1 : 0;
            parts[static_cast<std::size_t>(2 * south + east)].pixels |= 1ull << p;
        }
        std::vector<GroundPart> found;
        for (std::size_t k = 0; k < parts.size(); ++k) {
            if (parts[k].pixels == 0) continue;
            const int dx = fence.verge_x < 0 ? 0 : k % 2 == 1 ? 1 : -1, dy = fence.verge_z < 0 ? 0 : k >= 2 ? 1 : -1;
            const WorldCell* beside = ctx.world.cell(wx + dx, wy + dy);
            parts[k].entry = beside ? beside->entry[ctx.ground] : std::uint16_t{0};
            if (parts[k].entry == 0) return {};
            found.push_back(parts[k]);
        }
        return found;
    }

    std::uint16_t front_tile(int gx, int gz, int level) {
        for (int dz = 0; dz <= HeightModel::kWallReach && gz + dz < gh; ++dz) {
            const auto it = ctx.faces.find(face_key(gx, gz + dz, level));
            if (it == ctx.faces.end() || !ctx.art[it->second]) continue;
            const WorldCell* c = ctx.art[it->second];
            const ArtCell& fc = hm.at(x0 + it->second % w, y0 + it->second / w);
            if (!fc.prop_overlay_clear) {
                for (auto bg = ctx.wall_layers.rbegin(); bg != ctx.wall_layers.rend(); ++bg) {
                    if (c->entry[*bg]) return c->entry[*bg];
                }
            }
            return c->entry[ctx.ground];
        }
        return 0;
    }

    bool tile_is_green_grass(std::uint16_t entry) {
        if (!ctx.tile_rgba || !entry) return false;
        const std::uint8_t* px = ctx.tile_px(entry);
        int r_sum = 0, g_sum = 0, b_sum = 0, cnt = 0;
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] == 0) continue;
            r_sum += px[p * 4 + 0];
            g_sum += px[p * 4 + 1];
            b_sum += px[p * 4 + 2];
            ++cnt;
        }
        if (cnt == 0) return false;
        // The tile's mean colour is grass when green is its top
        // channel (hue 60-180 degrees, yellow-green through Namek blue-green)
        // and it is saturated (>= 0.2), so grey stone, snow and autumn turf
        // read as sand.
        const int min_rb = std::min(r_sum, b_sum);
        return g_sum >= r_sum && g_sum >= b_sum && (g_sum - min_rb) * 5 >= g_sum;
    }

    bool light_occluded(const WorldCell* wc, int bg, unsigned hidden_mask, bool ground_water,
                        int height_lvl) {
        if (!wc || !ctx.tile_rgba) return false;
        const int lp = ctx.world.bg_priority(bg);
        for (const int top_bg : ctx.wall_layers) {
            const int tp = ctx.world.bg_priority(top_bg);
            if (tp > lp || (tp == lp && (hm.indoors() || top_bg >= bg))) continue;
            const std::uint16_t te = wc->entry[top_bg];
            if (!te || ctx.opacity(te) < 64) continue;
            const bool hidden_by_model = (hidden_mask & (1u << top_bg)) != 0;
            if (!hidden_by_model || (ground_water && height_lvl > 0)) return true;
        }
        return false;
    }

    bool cell_smooth_ok(int gx, int gz) {
        if (gx < 0 || gz < 0 || gx >= w || gz >= gh) return false;
        return smooth_ok[static_cast<std::size_t>(gz * w + gx)] != 0;
    }

    // Whether ground goes on from one cell to one beside it without a wall between them: at
    // most a level on. Two on one slope may be two levels apart once rounded.
    bool goes_on(int gx, int gz, int nx, int nz) {
        if (!cell_smooth_ok(gx, gz) || !cell_smooth_ok(nx, nz)) return false;
        const std::size_t a = static_cast<std::size_t>(gz * w + gx), b = static_cast<std::size_t>(nz * w + nx);
        return std::abs(ctx.grid[a].top - ctx.grid[b].top) <= 1 || std::abs(even_top[a] - even_top[b]) < 1.5f;
    }
    // Whether level ground leans at the map's edge, toward that past it.
    bool leans_past(int gx, int gz) const {
        const float own = static_cast<float>(ctx.at(gx, gz).top);
        for (int k = 0; k < 9; ++k) {
            const float there = hm.ground_past(x0 + gx + k % 3 - 1, y0 + gz + k / 3 - 1);
            if (PlanBorder::slopes(own, there) && std::abs(there - own) > 0.02f) return true;
        }
        return false;
    }

    // Past the map's edge the ground of the one beside it counts too, or each would end at
    // the height of its own last cells, and a step of what it slopes would show between.
    float corner_height(int gx, int gz, int vx, int vz) {
        const int H = ctx.at(gx, gz).top;
        if (!cell_smooth_ok(gx, gz)) return H * kCell;
        const int cx[4] = {vx - 1, vx, vx - 1, vx};
        const int cz[4] = {vz - 1, vz - 1, vz, vz};
        int self = -1;
        bool sculpted = false;
        bool ok[4]{}, past[4]{};
        int top[4]{};
        float even[4]{};
        for (int k = 0; k < 4; ++k) {
            if (cx[k] == gx && cz[k] == gz) self = k;
            sculpted = sculpted || is_rock_slope(cx[k], cz[k]);
            if (cell_smooth_ok(cx[k], cz[k])) {
                ok[k] = true;
                top[k] = ctx.at(cx[k], cz[k]).top;
                even[k] = even_top[static_cast<std::size_t>(cz[k] * w + cx[k])];
            } else if (const float there = hm.ground_past(x0 + cx[k], y0 + cz[k]); there != PlanBorder::kNone) {
                ok[k] = past[k] = true;
                even[k] = there;
            }
        }
        if (self < 0) return H * kCell;
        // 4-connected component around corner (vx, vz) crossing only <=1-tile steps.
        unsigned mask = 1u << self;
        static constexpr int kEdges[4][2] = {{0, 1}, {0, 2}, {1, 3}, {2, 3}};
        for (int pass = 0; pass < 2; ++pass) {
            for (const auto& e : kEdges) {
                if (!ok[e[0]] || !ok[e[1]]) continue;
                if (past[e[0]] || past[e[1]] ? !PlanBorder::slopes(even[e[0]], even[e[1]]) : !goes_on(cx[e[0]], cz[e[0]], cx[e[1]], cz[e[1]])) continue;
                const bool m0 = (mask & (1u << e[0])) != 0;
                const bool m1 = (mask & (1u << e[1])) != 0;
                if (m0 || m1) mask |= (1u << e[0]) | (1u << e[1]);
            }
        }
        bool any_slope = false;
        int lock_sum = 0, lock_cnt = 0;
        float sum = 0.0f;
        int cnt = 0;
        for (int k = 0; k < 4; ++k) {
            if ((mask & (1u << k)) == 0) continue;
            sum += even[k];
            ++cnt;
            if (past[k]) continue;
            const std::size_t idx = static_cast<std::size_t>(cz[k] * w + cx[k]);
            if (is_slope_cell[idx]) any_slope = true;
            if (cliff_locked[idx]) {
                lock_sum += top[k];
                ++lock_cnt;
            }
        }
        if (!any_slope || cnt == 0) return H * kCell;
        if (lock_cnt > 0) {
            return (static_cast<float>(lock_sum) / static_cast<float>(lock_cnt)) * kCell;
        }
        // Voxels have whole heights, so where ground leans it meets them at one.
        const float height = sum / static_cast<float>(cnt) * kCell;
        return sculpted ? std::round(height) : height;
    }

    static bool edge_has_carved(std::uint64_t mask, Side side) {
        switch (side) {
            case Side::North: return (mask & 0x0000'0000'0000'00FFull) != 0x0000'0000'0000'00FFull;
            case Side::South: return (mask & 0xFF00'0000'0000'0000ull) != 0xFF00'0000'0000'0000ull;
            case Side::West:  return (mask & 0x0101'0101'0101'0101ull) != 0x0101'0101'0101'0101ull;
            case Side::East:  return (mask & 0x8080'8080'8080'8080ull) != 0x8080'8080'8080'8080ull;
        }
        return false;
    }

    static Side opposite_side(Side side) {
        switch (side) {
            case Side::North: return Side::South;
            case Side::South: return Side::North;
            case Side::West:  return Side::East;
            case Side::East:  return Side::West;
        }
        return Side::South;
    }

    void find_ground_levels() {
        if (!hm.room()) {
            for (int gz = 0; gz < gh; ++gz) {
                for (int gx = 0; gx < w; ++gx) {
                    const GridCell& g = ctx.at(gx, gz);
                    if (g.top < 0 || g.top >= 64 || g.fill || g.art < 0 || !ctx.art[g.art]) continue;
                    const ArtCell& ac = hm.at(x0 + g.art % w, y0 + g.art / w);
                    if (ac.kind != ArtCell::Ground || ac.outside || ac.over_mesa) continue;
                    const std::uint16_t ge = ctx.art[g.art]->entry[ctx.ground];
                    if (ge) ground_level_mask[ge & 0x3FFu] |= (1ull << static_cast<unsigned>(g.top));
                }
            }
        }
    }

    // Precompute smooth-slope participation flags so cliff-end grass slopes
    // interpolate seamlessly across 1-tile steps without cracks or cliff gaps.
    void find_smooth_slopes() {
        if (!hm.room()) {
            for (int gz = 0; gz < gh; ++gz) {
                for (int gx = 0; gx < w; ++gx) {
                    const GridCell& g = ctx.at(gx, gz);
                    if (g.top < 0 || g.art < 0 || !ctx.art[g.art]) continue;
                    const std::size_t idx = static_cast<std::size_t>(gz * w + gx);
                    // On the plan ground slopes under a model too, and to its sculpted edge.
                    const PlanCell p = hm.planned() ? hm.plan_at(x0 + gx, y0 + gz) : PlanCell{};
                    const bool on_plan = p.level == g.top && (p.kind == PlanCell::Kind::Floor || p.kind == PlanCell::Kind::Land);
                    if (on_plan && (p.ramp || !g.rock_slope)) {
                        smooth_ok[idx] = 1;
                        is_slope_cell[idx] = p.ramp || leans_past(gx, gz);
                        even_top[idx] = p.ramp ? p.height : static_cast<float>(p.level);
                        continue;
                    }
                    if (g.rock_slope) continue;
                    const ArtCell& ac = hm.at(x0 + g.art % w, y0 + g.art / w);
                    if (ac.outside || ac.stood || ac.prop >= 0 || g.roof_side) continue;
                    if (g.stair && !g.slope_ramp) continue;
                    smooth_ok[idx] = 1;
                    even_top[idx] = static_cast<float>(g.top);
                    // At the meeting point of two overhanging rims, a one-tile
                    // measurement difference belongs to a continuous top.
                    const bool mesa_rim = g.only_over && (ac.over_mesa || ac.overhang == g.top);
                    if (ac.slope || g.slope_ramp || mesa_rim) is_slope_cell[idx] = 1;
                    if (ctx.use_cliffs && !g.stair && !g.slope_ramp) {
                        const int nb[4][2] = {{0, 1}, {0, -1}, {1, 0}, {-1, 0}};
                        for (const auto& d : nb) {
                            const int nt = top_at(gx + d[0], gz + d[1]);
                            if (nt >= 0 && g.top - nt >= 2) {
                                cliff_locked[idx] = 1;
                                break;
                            }
                        }
                    }
                }
            }
        }
    }

    // A brow's fringe: the grass the art hangs over the top of its south
    // face, measured down each pixel column of the face's top tile to its
    // first rock (or blank) pixel. CliffMesh hangs that much grass over the
    // kit rock, so the brow follows the art's tufts, not the cell edge
    // (a straight cap lip read as a stroke along cliff tops).
    template <class FlatLayers, class TopPixels, class RockPixels, class Hide>
    void measure_fringes(FlatLayers& flat_layers, TopPixels& for_top_pixels, RockPixels& rock_pixels,
                         Hide& cell_hide) {
        for (int gz = 0; gz + 1 < gh; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const GridCell& g = ctx.at(gx, gz);
                if (g.top < 2 || g.fill || g.stair || g.slope_ramp || g.art < 0) continue;
                const int below = top_at(gx, gz + 1);
                if (below >= 0 && g.top - below < 2) continue;
                const int ax = g.art % w, ay = g.art / w + 1;
                if (ay >= ctx.h) continue;
                const std::size_t fa = static_cast<std::size_t>(ay * w + ax);
                const WorldCell* cell = ctx.art[fa];
                const ArtCell& fc = hm.at(x0 + ax, y0 + ay);
                if (!cell || fc.kind != ArtCell::Face || fc.outside) continue;
                std::uint16_t layers[5] = {};
                const int n = flat_layers(cell, fc.tree_layers | fc.eave_layers | cell_hide(fa), layers);
                const std::uint64_t rock = rock_pixels(layers, n);
                if (rock == 0) continue;
                std::uint64_t opaque = 0;
                for_top_pixels(layers, n, [&](std::uint64_t bit, std::uint32_t) { opaque |= bit; });
                std::uint32_t fringe = 0;
                for (int lx = 0; lx < 8; ++lx) {
                    int depth = 0;
                    for (; depth < 8; ++depth) {
                        const std::uint64_t bit = 1ull << static_cast<unsigned>(depth * 8 + lx);
                        if ((rock & bit) != 0 || (opaque & bit) == 0) break;
                    }
                    fringe |= static_cast<std::uint32_t>(depth) << (4 * lx);
                }
                cell_fringe[static_cast<std::size_t>(gz * w + gx)] = fringe;
            }
        }
    }

    // Furniture silhouettes are sometimes baked into an otherwise
    // continuous indoor light gradient. On a cleared footprint, borrow
    // the median unmasked neighbour so the 3D prop casts the only shadow.
    std::uint16_t floor_light(int ai, int bg, std::uint16_t entry) const {
        if (!ctx.tile_rgba || !entry || ctx.opacity(entry) != 64) return entry;
        auto intensity = [&](std::uint16_t e) {
            const auto* px = ctx.tile_px(e);
            int total = 0;
            for (int p = 0; p < 64; ++p) {
                const int v = px[p * 4] + px[p * 4 + 1] + px[p * 4 + 2];
                if (v < 3 * 24) return -1;
                total += v;
            }
            return total;
        };
        if (intensity(entry) >= 0) return entry;
        std::vector<std::pair<int, std::uint16_t>> adjacent;
        const int ax = ai % w, ay = ai / w;
        for (int y = std::max(0, ay - 2); y <= std::min(ctx.h - 1, ay + 2); ++y) {
            for (int x = std::max(0, ax - 2); x <= std::min(w - 1, ax + 2); ++x) {
                const WorldCell* c = ctx.art[y * w + x];
                if (!c || !c->entry[bg] || ctx.opacity(c->entry[bg]) != 64) continue;
                const int v = intensity(c->entry[bg]);
                if (v >= 0) adjacent.emplace_back(v, c->entry[bg]);
            }
        }
        if (adjacent.size() < 3) return entry;
        std::sort(adjacent.begin(), adjacent.end());
        return adjacent[adjacent.size() / 2].second;
    }

    bool beside_void(int gx, int gz) const {
        for (int dz = -1; dz <= 1; ++dz) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (top_at(gx + dx, gz + dz) < 0) return true;
            }
        }
        return false;
    }

    struct CarvableCell {
        int gx = 0, gz = 0, top = 0;
        std::uint64_t wall_mask = 0;
        bool brow = false;  // ground cell carved by its rock colours
    };

    int flat_layers(const WorldCell* cell, unsigned lifted, std::uint16_t* layers) const {
        int n = 0;
        for (auto bg = ctx.wall_layers.rbegin(); bg != ctx.wall_layers.rend(); ++bg) {
            if ((lifted & (1u << *bg)) == 0 && n < 4) layers[n++] = cell->entry[*bg];
        }
        layers[n++] = cell->entry[ctx.ground];
        return n;
    }

    template <class Fn>
    std::uint64_t for_top_pixels(const std::uint16_t* layers, int n_layers, Fn&& fn) const {
        std::uint64_t seen = 0;
        for (int li = 0; li < n_layers; ++li) {
            const std::uint16_t e = layers[li];
            if (!e || ctx.is_animated(e)) continue;
            const bool hflip = (e & 0x0400u) != 0;
            const bool vflip = (e & 0x0800u) != 0;
            const std::uint8_t* px = ctx.tile_px(e);
            for (int lz = 0; lz < 8; ++lz) {
                const int sy = vflip ? 7 - lz : lz;
                for (int lx = 0; lx < 8; ++lx) {
                    const std::uint64_t bit = 1ull << static_cast<unsigned>(lz * 8 + lx);
                    if ((seen & bit) != 0) continue;
                    const int sx = hflip ? 7 - lx : lx;
                    const std::uint8_t* t = px + (sy * 8 + sx) * 4;
                    if (t[3] == 0) continue;
                    seen |= bit;
                    fn(bit, (static_cast<std::uint32_t>(t[0]) << 16) |
                                (static_cast<std::uint32_t>(t[1]) << 8) | t[2]);
                }
            }
        }
        return seen;
    }

    unsigned cell_hide(std::size_t art) const {
        return (ctx.hide_layers && art < ctx.hide_layers->size()) ? (*ctx.hide_layers)[art] : 0u;
    }

    void sample_rock_colours(std::unordered_set<std::uint32_t>* rock_colour,
                             std::unordered_set<std::uint32_t>* face_colour) const {
        // Counted on the flat art the player sees: a ridge whose face
        // is drawn on a wall layer over the grass has its rock there.
        std::unordered_map<std::uint32_t, std::array<int, 2>> hist;
        std::array<int, 2> total{0, 0};
        for (int ay = 0; ay < ctx.h; ++ay) {
            for (int ax = 0; ax < w; ++ax) {
                const std::size_t ai = static_cast<std::size_t>(ay * w + ax);
                const WorldCell* cell = ctx.art[ai];
                if (!cell || !cell->entry[ctx.ground] || ctx.is_animated(cell->entry[ctx.ground])) continue;
                const ArtCell& ac = hm.at(x0 + ax, y0 + ay);
                if (ac.outside) continue;
                int k = -1;
                if (ac.kind == ArtCell::Face || (hm.overlook() && ac.flat_ground)) k = 0;
                else if (ac.kind == ArtCell::Ground && !ac.stood && ac.prop < 0) k = 1;
                if (k < 0) continue;
                std::uint16_t layers[5] = {};
                const int n = flat_layers(cell, ac.tree_layers | ac.eave_layers | cell_hide(ai), layers);
                for_top_pixels(layers, n, [&](std::uint64_t, std::uint32_t key) {
                    ++hist[key][static_cast<std::size_t>(k)];
                    ++total[static_cast<std::size_t>(k)];
                });
            }
        }
        constexpr int kMinSample = 64 * 8;
        if (total[0] >= kMinSample && total[1] >= kMinSample) {
            for (const auto& [key, n] : hist) {
                const double face = static_cast<double>(n[0]) / total[0];
                const double open = static_cast<double>(n[1]) / total[1];
                if (face >= 0.01 && face >= 3.0 * open) rock_colour->insert(key);
                if (face > 0.0 && face >= open) face_colour->insert(key);
            }
        }
    }

    std::uint64_t rock_pixels_of(const std::uint16_t* layers, int n_layers,
                                 const std::unordered_set<std::uint32_t>& rock_colour) const {
        if (rock_colour.empty()) return 0;
        std::uint64_t m = 0;
        for_top_pixels(layers, n_layers, [&](std::uint64_t bit, std::uint32_t key) {
            if (rock_colour.count(key)) m |= bit;
        });
        // Dark cracks in the rock and pebbles in the grass would notch
        // the wall all the way down: two 3x3 majority passes (edge pixels
        // clamped) keep only the rounded rock tops.
        for (int pass = 0; pass < 2; ++pass) {
            std::uint64_t sm = 0;
            for (int lz = 0; lz < 8; ++lz) {
                for (int lx = 0; lx < 8; ++lx) {
                    int n = 0;
                    for (int dz = -1; dz <= 1; ++dz) {
                        for (int dx = -1; dx <= 1; ++dx) {
                            const int sz = std::clamp(lz + dz, 0, 7), sx = std::clamp(lx + dx, 0, 7);
                            n += static_cast<int>((m >> static_cast<unsigned>(sz * 8 + sx)) & 1ull);
                        }
                    }
                    if (n >= 5) sm |= 1ull << static_cast<unsigned>(lz * 8 + lx);
                }
            }
            m = sm;
        }
        return m;
    }

    int brow_drop_top(int gx, int gz, bool brow, int level) const {
        const int nt = top_at(gx, gz);
        if (nt >= 0 || !brow) return nt;
        const int ay = gz - level;
        if (gx >= 0 && ay >= 0 && gx < w && ay < ctx.h &&
            hm.at(x0 + gx, y0 + ay).kind == ArtCell::Unknown && hm.frontier(x0 + gx, y0 + ay) > 0) {
            return -1;
        }
        return 0;
    }

    void wall_pixel_masks(const WorldCell* cell, unsigned lifted,
                          std::uint64_t* wmask_out, std::uint64_t* over_wmask_out) const {
        std::uint64_t wmask = 0, over_wmask = 0;
        for (const int bg : ctx.wall_layers) {
            const std::uint16_t e = cell->entry[bg];
            if (!e || (lifted & (1u << bg)) != 0 || ctx.is_animated(e)) continue;
            const bool hflip = (e & 0x0400u) != 0;
            const bool vflip = (e & 0x0800u) != 0;
            const bool is_over = (ctx.over_mask & (1u << bg)) != 0;
            const std::uint8_t* px = ctx.tile_px(e);
            for (int lz = 0; lz < 8; ++lz) {
                const int sy = vflip ? 7 - lz : lz;
                for (int lx = 0; lx < 8; ++lx) {
                    const int sx = hflip ? 7 - lx : lx;
                    if (px[(sy * 8 + sx) * 4 + 3] != 0) {
                        const std::uint64_t bit = 1ull << static_cast<unsigned>(lz * 8 + lx);
                        wmask |= bit;
                        if (is_over) over_wmask |= bit;
                    }
                }
            }
        }
        *wmask_out = wmask;
        *over_wmask_out = over_wmask;
    }

    void collect_carvable_rims(const std::unordered_set<std::uint32_t>& rock_colour,
                               std::vector<int>* carvable_id,
                               std::vector<CarvableCell>* carvables) {
        const bool kit_rock = !rock_colour.empty();
        for (int gz = 0; gz < gh; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const GridCell& g = ctx.at(gx, gz);
                if (g.top < 2 || g.top >= 64 || g.fill || g.stair || g.slope_ramp ||
                    g.only_over || g.roof_side || g.art < 0 || !ctx.art[g.art]) {
                    continue;
                }
                const ArtCell& ac = hm.at(x0 + g.art % w, y0 + g.art / w);
                bool brow = ac.kind == ArtCell::Ground && kit_rock;
                if ((ac.kind != ArtCell::Deco && !brow) || ac.outside || ac.stood || ac.prop >= 0 ||
                    ac.slope) {
                    continue;
                }
                const WorldCell* cell = ctx.art[g.art];
                const std::uint16_t ge = cell->entry[ctx.ground];
                if (!ge) continue;
                unsigned lifted = ac.tree_layers | ac.eave_layers | cell_hide(static_cast<std::size_t>(g.art));
                if (g.hide_over) lifted |= ctx.over_mask;

                if (hm.overlook() && ctx.opacity(ge) < 64 && !ctx.is_animated(ge) && beside_void(gx, gz)) {
                    std::uint16_t layers[5] = {};
                    int n = flat_layers(cell, lifted, layers);
                    for (const int bg : ctx.under_layers) {
                        if ((lifted & (1u << bg)) == 0) layers[n++] = cell->entry[bg];
                    }
                    const auto drawn = for_top_pixels(layers, n, [](auto, auto) {});
                    if (drawn && drawn != ~0ull) {
                        const auto idx = static_cast<std::size_t>(gz * w + gx);
                        cell_rim_mask[idx] = drawn;
                        cell_rim_lo[idx] = 0;
                        cell_art_brow[idx] = 1;
                        continue;
                    }
                }
                const std::uint64_t gmask = ground_level_mask[ge & 0x3FFu];
                const bool plateau_ground = (gmask & (1ull << static_cast<unsigned>(g.top))) != 0;
                if (!brow && !kit_rock && plateau_ground) continue;

                bool near_drop = false;
                const int reach = kit_rock ? 2 : 1;
                for (int dz = -reach; dz <= reach && !near_drop; ++dz) {
                    for (int dx = -reach; dx <= reach; ++dx) {
                        const int nt = brow_drop_top(gx + dx, gz + dz, kit_rock && dz >= 0, g.top);
                        if (nt >= 0 && g.top - nt >= 2) {
                            near_drop = true;
                            break;
                        }
                    }
                }
                if (!near_drop) continue;

                std::uint64_t wmask = 0, over_wmask = 0;
                wall_pixel_masks(cell, lifted, &wmask, &over_wmask);
                if (ac.stand < ac.lift && over_wmask != 0 && over_wmask != ~0ull) {
                    brow = false;
                    wmask = over_wmask;
                    if (kit_rock) {
                        std::uint16_t layers[5] = {};
                        const std::uint64_t rpx = rock_pixels_of(layers, flat_layers(cell, lifted, layers), rock_colour);
                        if (std::popcount(over_wmask & rpx) * 2 >= std::popcount(over_wmask)) {
                            brow = true;
                            const std::uint64_t rem = over_wmask & ~rpx;
                            std::uint64_t solid = 0;
                            for (int lz = 0; lz + 1 < 8; ++lz) {
                                for (int lx = 0; lx + 1 < 8; ++lx) {
                                    const std::uint64_t blk =
                                        (0x03ull << static_cast<unsigned>(lz * 8 + lx)) |
                                        (0x03ull << static_cast<unsigned>((lz + 1) * 8 + lx));
                                    if ((rem & blk) == blk) solid |= blk;
                                }
                            }
                            wmask = solid;
                        }
                    }
                } else {
                    if (!brow && (plateau_ground || wmask == 0 || wmask == ~0ull)) {
                        if (!kit_rock) continue;
                        brow = true;
                    }
                    if (brow) {
                        std::uint16_t layers[5] = {};
                        wmask = ~rock_pixels_of(layers, flat_layers(cell, lifted, layers), rock_colour);
                        if (wmask == 0) {
                            bool has_north_ground = false;
                            int nz = gz - 1;
                            for (; nz >= 0; --nz) {
                                const GridCell& ng = ctx.at(gx, nz);
                                if (ng.top != g.top) break;
                                if (ng.art >= 0 &&
                                    hm.at(x0 + ng.art % w, y0 + ng.art / w).kind == ArtCell::Ground) {
                                    has_north_ground = true;
                                    break;
                                }
                            }
                            if (!has_north_ground && (nz < 0 || top_at(gx, nz) < 0)) {
                                wmask = ~0ull;
                                cell_art_brow[static_cast<std::size_t>(gz * w + gx)] = 1;
                            }
                        }
                    }
                }
                if (wmask == ~0ull || (wmask == 0 && !brow)) continue;
                const int id = static_cast<int>(carvables->size());
                (*carvable_id)[static_cast<std::size_t>(gz * w + gx)] = id;
                carvables->push_back({gx, gz, g.top, wmask, brow});
            }
        }
    }

    void flood_carved_rims(const std::vector<int>& carvable_id,
                           const std::vector<CarvableCell>& carvables) {
        std::vector<std::uint64_t> carved(carvables.size(), 0ull);
        std::vector<std::int16_t> carved_lo(carvables.size(), -1);
        struct RimSeed {
            int ci;
            std::uint8_t lx, lz;
            std::int16_t lo;
        };
        std::vector<RimSeed> q;
        q.reserve(carvables.size() * 16);
        auto try_carve = [&](int ci, int lx, int lz, std::int16_t lo) {
            const std::uint64_t bit = 1ull << static_cast<unsigned>(lz * 8 + lx);
            if ((carvables[static_cast<std::size_t>(ci)].wall_mask & bit) != 0) return;
            if ((carved[static_cast<std::size_t>(ci)] & bit) != 0) return;
            carved[static_cast<std::size_t>(ci)] |= bit;
            std::int16_t& dst_lo = carved_lo[static_cast<std::size_t>(ci)];
            dst_lo = (dst_lo < 0) ? lo : std::min(dst_lo, lo);
            q.push_back({ci, static_cast<std::uint8_t>(lx), static_cast<std::uint8_t>(lz), lo});
        };
        for (int ci = 0; ci < static_cast<int>(carvables.size()); ++ci) {
            const CarvableCell& cc = carvables[static_cast<std::size_t>(ci)];
            if (const int nt = brow_drop_top(cc.gx, cc.gz - 1, false, cc.top); nt >= 0 && cc.top - nt >= 2) {
                for (int lx = 0; lx < 8; ++lx) try_carve(ci, lx, 0, static_cast<std::int16_t>(nt));
            }
            if (const int nt = brow_drop_top(cc.gx, cc.gz + 1, cc.brow, cc.top); nt >= 0 && cc.top - nt >= 2) {
                for (int lx = 0; lx < 8; ++lx) try_carve(ci, lx, 7, static_cast<std::int16_t>(nt));
            }
            if (const int nt = brow_drop_top(cc.gx - 1, cc.gz, cc.brow, cc.top); nt >= 0 && cc.top - nt >= 2) {
                for (int lz = 0; lz < 8; ++lz) try_carve(ci, 0, lz, static_cast<std::int16_t>(nt));
            }
            if (const int nt = brow_drop_top(cc.gx + 1, cc.gz, cc.brow, cc.top); nt >= 0 && cc.top - nt >= 2) {
                for (int lz = 0; lz < 8; ++lz) try_carve(ci, 7, lz, static_cast<std::int16_t>(nt));
            }
        }
        const int dirs[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
        for (std::size_t head = 0; head < q.size(); ++head) {
            const RimSeed cur = q[head];
            const CarvableCell& cc = carvables[static_cast<std::size_t>(cur.ci)];
            for (const auto& d : dirs) {
                int nlx = static_cast<int>(cur.lx) + d[0];
                int nlz = static_cast<int>(cur.lz) + d[1];
                int nci = cur.ci;
                if (nlx < 0 || nlx >= 8 || nlz < 0 || nlz >= 8) {
                    const int ngx = cc.gx + (nlx < 0 ? -1 : (nlx >= 8 ? 1 : 0));
                    const int ngz = cc.gz + (nlz < 0 ? -1 : (nlz >= 8 ? 1 : 0));
                    if (ngx < 0 || ngz < 0 || ngx >= w || ngz >= gh) continue;
                    nci = carvable_id[static_cast<std::size_t>(ngz * w + ngx)];
                    if (nci < 0 || carvables[static_cast<std::size_t>(nci)].top != cc.top) continue;
                    nlx = (nlx + 8) & 7;
                    nlz = (nlz + 8) & 7;
                }
                try_carve(nci, nlx, nlz, cur.lo);
            }
        }
        for (int ci = 0; ci < static_cast<int>(carvables.size()); ++ci) {
            if (carved[static_cast<std::size_t>(ci)] == 0ull) continue;
            const CarvableCell& cc = carvables[static_cast<std::size_t>(ci)];
            if (ctx.plain_cliff(ctx.at(cc.gx, cc.gz).art)) continue;
            const std::size_t idx = static_cast<std::size_t>(cc.gz * w + cc.gx);
            cell_rim_mask[idx] = ~carved[static_cast<std::size_t>(ci)];
            cell_rim_lo[idx] = carved_lo[static_cast<std::size_t>(ci)];
            if (cc.brow) cell_art_brow[idx] = 1;
        }
        for (int gz = 0; gz < gh; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const GridCell& g = ctx.at(gx, gz);
                if (g.top < 2 || g.art < 0 || !ctx.art[g.art] || top_at(gx, gz - 1) >= 0) continue;
                if (hm.at(x0 + g.art % w, y0 + g.art / w).kind != ArtCell::Ground) {
                    cell_art_brow[static_cast<std::size_t>(gz * w + gx)] = 1;
                }
            }
        }
    }

    void propagate_art_brows() {
        std::vector<std::uint8_t> bridged = cell_art_brow;
        for (int gz = 0; gz < gh; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const std::size_t idx = static_cast<std::size_t>(gz * w + gx);
                if (cell_art_brow[idx]) continue;
                const GridCell& g = ctx.at(gx, gz);
                if (g.top < 2 || g.fill || g.slope_ramp) continue;
                bool left_art = false, right_art = false;
                for (int d = 1; d <= 4; ++d) {
                    if (gx - d < 0 || ctx.at(gx - d, gz).top != g.top) break;
                    if (cell_art_brow[static_cast<std::size_t>(gz * w + gx - d)]) {
                        left_art = true;
                        break;
                    }
                }
                for (int d = 1; d <= 4; ++d) {
                    if (gx + d >= w || ctx.at(gx + d, gz).top != g.top) break;
                    if (cell_art_brow[static_cast<std::size_t>(gz * w + gx + d)]) {
                        right_art = true;
                        break;
                    }
                }
                if (left_art && right_art) bridged[idx] = 1;
            }
        }
        cell_art_brow.swap(bridged);
        std::vector<std::uint8_t> prop = cell_art_brow;
        for (int pass = 0; pass < 3; ++pass) {
            std::vector<std::uint8_t> next = prop;
            for (int gz = 0; gz < gh; ++gz) {
                for (int gx = 0; gx < w; ++gx) {
                    const std::size_t idx = static_cast<std::size_t>(gz * w + gx);
                    if (prop[idx]) continue;
                    const GridCell& g = ctx.at(gx, gz);
                    if (!g.fill || g.slope_ramp || g.top < 2) continue;
                    for (int dz = -1; dz <= 1 && !next[idx]; ++dz) {
                        for (int dx = -1; dx <= 1; ++dx) {
                            if (dx == 0 && dz == 0) continue;
                            const int nx = gx + dx, nz = gz + dz;
                            if (nx < 0 || nz < 0 || nx >= w || nz >= gh) continue;
                            const std::size_t nidx = static_cast<std::size_t>(nz * w + nx);
                            if (prop[nidx] && ctx.at(nx, nz).top == g.top) {
                                next[idx] = 1;
                                break;
                            }
                        }
                    }
                }
            }
            prop.swap(next);
        }
        cell_art_brow.swap(prop);
    }

    void mark_cliff_spill_hide(const std::unordered_set<std::uint32_t>& rock_colour) {
        cliff_spill_hide.assign(static_cast<std::size_t>(w * ctx.h), 0);
        auto tile_is_cliff_rock = [&](std::uint16_t e) {
            if (!e || ctx.is_animated(e)) return false;
            if (ctx.cliff_tile_kit && (*ctx.cliff_tile_kit)[e & 0x3FFu] >= 0) return true;
            if (rock_colour.empty()) return false;
            const int op = ctx.opacity(e);
            if (op == 0) return false;
            const std::uint16_t one[1] = {e};
            int rock_px = 0;
            for_top_pixels(one, 1, [&](std::uint64_t, std::uint32_t key) {
                if (rock_colour.count(key)) ++rock_px;
            });
            return op == 64 ? rock_px >= 4 : (rock_px >= 4 && rock_px * 2 >= op);
        };
        for (int ay = 0; ay < ctx.h; ++ay) {
            for (int ax = 0; ax < w; ++ax) {
                const int ai = ay * w + ax;
                const WorldCell* cell = ctx.art[ai];
                if (!cell || !cell->entry[ctx.ground]) continue;
                const ArtCell& ac = hm.at(x0 + ax, y0 + ay);
                if (ac.outside || ac.stood || ac.prop >= 0 ||
                    (ac.kind != ArtCell::Ground && ac.kind != ArtCell::Deco)) {
                    continue;
                }
                std::uint8_t face_bg_mask = 0;
                const int nb[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
                for (const auto& d : nb) {
                    const int nx = ax + d[0], ny = ay + d[1];
                    if (nx < 0 || ny < 0 || nx >= w || ny >= ctx.h) continue;
                    const ArtCell& na = hm.at(x0 + nx, y0 + ny);
                    const WorldCell* nc = ctx.art[ny * w + nx];
                    if (d[1] > 0 && !na.back_stairs) continue;
                    if (na.kind == ArtCell::Face && !na.stood && na.base == ac.lift && nc &&
                        !ctx.plain_cliff(ny * w + nx)) {
                        for (const int bg : ctx.wall_layers) {
                            if ((ctx.over_mask & (1u << bg)) != 0 || !nc->entry[bg] || !ctx.cliff_tile_kit) {
                                continue;
                            }
                            bool face_kit = (*ctx.cliff_tile_kit)[nc->entry[bg] & 0x3FFu] >= 0;
                            if (!face_kit && ny > 0) {
                                const ArtCell& ua = hm.at(x0 + nx, y0 + ny - 1);
                                const WorldCell* uc = ctx.art[(ny - 1) * w + nx];
                                if (ua.kind == ArtCell::Face && ua.face_bottom == na.face_bottom &&
                                    uc && uc->entry[bg] != 0) {
                                    face_kit = (*ctx.cliff_tile_kit)[uc->entry[bg] & 0x3FFu] >= 0;
                                }
                            }
                            if (face_kit) face_bg_mask |= static_cast<std::uint8_t>(1u << bg);
                        }
                    }
                }
                if (face_bg_mask == 0) continue;
                std::uint8_t mask = 0;
                for (const int bg : ctx.wall_layers) {
                    if ((face_bg_mask & (1u << bg)) == 0) continue;
                    if (tile_is_cliff_rock(cell->entry[bg])) mask |= static_cast<std::uint8_t>(1u << bg);
                }
                cliff_spill_hide[static_cast<std::size_t>(ai)] = mask;
            }
        }
        mark_void_edge_rock(tile_is_cliff_rock);
    }

    // Precompute per-pixel plateau silhouette masks for curved 2D cliff rims.
    void carve_rim_masks() {
        if (!ctx.use_cliffs || ctx.area_cliff_kit < 0 || !ctx.tile_rgba || hm.room()) return;
        std::unordered_set<std::uint32_t> rock_colour, face_colour;
        sample_rock_colours(&rock_colour, &face_colour);
        auto flat_fn = [&](const WorldCell* cell, unsigned lifted, std::uint16_t* layers) {
            return flat_layers(cell, lifted, layers);
        };
        auto top_fn = [&](const std::uint16_t* layers, int n_layers, auto&& fn) {
            return for_top_pixels(layers, n_layers, fn);
        };
        auto rock_fn = [&](const std::uint16_t* layers, int n_layers) {
            return rock_pixels_of(layers, n_layers, rock_colour);
        };
        auto hide_fn = [&](std::size_t art) { return cell_hide(art); };
        measure_fringes(flat_fn, top_fn, rock_fn, hide_fn);

        std::vector<int> carvable_id(grid_n, -1);
        std::vector<CarvableCell> carvables;
        collect_carvable_rims(rock_colour, &carvable_id, &carvables);
        if (!carvables.empty()) {
            flood_carved_rims(carvable_id, carvables);
            propagate_art_brows();
        }
        mark_cliff_spill_hide(rock_colour);
    }

    // A summit's side is not drawn from above (ArtCell::void_side), so the
    // rock edging the path beside it is a sliver of that side lying flat on
    // the path: those cells take the path's
    // own ground (emit_cells).
    template <class RockTile>
    void mark_void_edge_rock(const RockTile& tile_is_cliff_rock) {
        constexpr int kReach = 2;
        std::vector<std::uint8_t> near_void(static_cast<std::size_t>(w * ctx.h), 0);
        bool any = false;
        for (int ay = 0; ay < ctx.h; ++ay) {
            for (int ax = 0; ax < w; ++ax) {
                const auto& a = hm.at(x0 + ax, y0 + ay);
                if (!a.void_side && !(hm.overlook() && a.flat_ground && a.lift == 0)) continue;
                any = true;
                for (int dy = -kReach; dy <= kReach; ++dy) {
                    for (int dx = -kReach; dx <= kReach; ++dx) {
                        const int nx = ax + dx, ny = ay + dy;
                        if (nx >= 0 && ny >= 0 && nx < w && ny < ctx.h) near_void[ny * w + nx] = 1;
                    }
                }
            }
        }
        if (!any && !hm.overlook()) return;
        std::array<int, 1024> overlay_count{};
        if (hm.overlook()) {
            for (const auto* c : ctx.art) {
                if (!c || c->entry[ctx.ground]) continue;
                for (int bg : ctx.wall_layers) {
                    if (ctx.over_mask & (1u << bg)) ++overlay_count[c->entry[bg] & 0x3FFu];
                }
            }
        }
        ground_rock.assign(static_cast<std::size_t>(w * ctx.h), 0);
        for (int ai = 0; ai < w * ctx.h; ++ai) {
            const WorldCell* cell = ctx.art[ai];
            if (!cell) continue;
            // Where the cliff covers the whole tile, the ground layer
            // can be empty. The brow is painted on the over-walker layer.
            if (hm.overlook() && !cell->entry[ctx.ground]) {
                for (int bg : ctx.wall_layers) {
                    const auto e = cell->entry[bg];
                    if ((ctx.over_mask & (1u << bg)) && tile_is_cliff_rock(e) &&
                        (ctx.cell_cliff_kit(cell) >= 0 || overlay_count[e & 0x3FFu] < 4)) {
                        ground_rock[ai] = kRockOverlay;
                    }
                }
            }
            if (!tile_is_cliff_rock(cell->entry[ctx.ground])) continue;
            ground_rock[ai] = kRockGround;
            const int ax = ai % w, ay = ai / w;
            const ArtCell& ac = hm.at(x0 + ax, y0 + ay);
            if (near_void[ai] && ac.kind == ArtCell::Ground && !ac.outside && ac.prop < 0 && ac.tree < 0 &&
                (hm.overlook() || ctx.world.walk(x0 + ax, y0 + ay) == Walk::Open)) {
                ground_rock[ai] |= kVoidEdge;
            }
        }
    }

    // The sculptor stores non-negative heights. Move its origin below the
    // field so exposed rims at floor level can also have sculpted sides.
    void lower_cliff_origin() {
        if (!hm.overlook() || !ctx.use_cliffs) return;
        constexpr int depth = HeightModel::kMaxRunRows;
        ctx.cliff_field->base_y -= depth * kCell;
        for (auto& c : ctx.cliff_field->cols) {
            if (c.top < 0) continue;
            c.top += depth;
            // Continue a floor-level carve down the exposed drop. Changing
            // outline at the old floor opens slits into the hollow cliff.
            if (c.rim_lo >= 0) {
                int lo = c.rim_lo;
                for (int s = 0; s < 4 && lo == 0; ++s) {
                    if (c.side_mask & (1u << s)) lo = std::min<int>(lo, c.side_lo[s]);
                }
                c.rim_lo = static_cast<std::int16_t>(std::max(0, lo + depth));
            }
            for (auto& lo : c.side_lo) lo += depth;
        }
        for (RockSlopeTile& t : ctx.cliff_field->slopes) {
            for (std::int16_t& y : t.top) y = static_cast<std::int16_t>(y + depth * 64);
            for (auto& side : t.beside) {
                for (std::int16_t& y : side) y = static_cast<std::int16_t>(y >= 0 ? y + depth * 64 : y);
            }
            for (std::int16_t& y : t.foot) y = static_cast<std::int16_t>(y + depth * 8);
            for (std::int16_t& y : t.crest) y = static_cast<std::int16_t>(y + depth * 8);
        }
        for (VaultTile& v : ctx.cliff_field->vaults) {
            for (std::size_t p = 0; p < v.floor.size(); ++p) {
                if (v.floor[p] == VaultTile::kNone) continue;
                v.floor[p] = static_cast<std::int16_t>(v.floor[p] + depth * 8);
                v.roof[p] = static_cast<std::int16_t>(v.roof[p] + depth * 8);
            }
        }
    }

    // Rock is only as thick as it shows, and so are the ground and a wall. Where one opens
    // before the walker one sees through it: down there it is dark, not open to the sky.
    void darken_inside() {
        constexpr float kUnder = -0.12f;  // px: under the lowest ground, and over what lies round the maps
        constexpr float kIn = 0.3f;       // px from the edge
        // Not where the ground fades towards the unseen, it would show through, and not under
        // a bridge.
        const int rows = std::min(gh, ctx.h);
        std::vector<std::uint8_t> solid(grid_n, 0);
        for (int gz = 0; gz < rows; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const PlanCell p = hm.plan_at(x0 + gx, y0 + gz);
                const int prop = hm.inside(x0 + gx, y0 + gz) ? hm.at(x0 + gx, y0 + gz).prop : -1;
                const bool bridge = prop >= 0 && hm.prop_clears()[static_cast<std::size_t>(prop)].drop_blocked;
                bool whole = p.kind != PlanCell::Kind::Void && !hangs(p) && !bridge;
                for (int d = 0; d < 9 && whole; ++d) whole = cell_fade(gx + d % 3 - 1, gz + d / 3 - 1, 0) >= 1.0f;
                solid[static_cast<std::size_t>(gz * w + gx)] = whole;
            }
        }
        const auto is_solid = [&](int gx, int gz) { return gx >= 0 && gz >= 0 && gx < w && gz < rows && solid[static_cast<std::size_t>(gz * w + gx)] != 0; };
        const std::uint16_t entry = rock_tile(0, 0, 0);
        const UvRect uv = uv_of(entry);
        const auto dark = [&](const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d) {
            const auto at = [&](const Vec3& p, float u, float v) { return TileVertex{p.x, p.y, p.z, u, v, layer_of(entry, true), kInsideShade, 1.0f}; };
            push_quad(ctx.out->vertices, at(a, uv.u0, uv.v0), at(b, uv.u1, uv.v0), at(c, uv.u1, uv.v1), at(d, uv.u0, uv.v1));
        };
        for (int gz = 0; gz < rows; ++gz) {
            const float z = static_cast<float>(gz) * kCell;
            for (int from = 0; from < w; ++from) {
                int to = from;
                while (is_solid(to, gz)) ++to;
                if (to == from) continue;
                const float x = static_cast<float>(from) * kCell, end = static_cast<float>(to) * kCell;
                dark({x, kUnder, z}, {end, kUnder, z}, {end, kUnder, z + kCell}, {x, kUnder, z + kCell});
                from = to;
            }
        }
        // Past the edge of that one would look out where the camera is low.
        for (int gz = 0; gz < rows; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                if (!is_solid(gx, gz)) continue;
                const PlanCell p = hm.plan_at(x0 + gx, y0 + gz);
                const float top = std::floor(p.kind == PlanCell::Kind::Rock ? std::min(p.height, p.terrace) : p.height) * kCell;
                if (top < kCell) continue;
                const float x = static_cast<float>(gx) * kCell, z = static_cast<float>(gz) * kCell;
                const float west = x + kIn, east = x + kCell - kIn, north = z + kIn, south = z + kCell - kIn;
                if (!is_solid(gx, gz - 1)) dark({x + kCell, top, north}, {x, top, north}, {x, kUnder, north}, {x + kCell, kUnder, north});
                if (!is_solid(gx, gz + 1)) dark({x, top, south}, {x + kCell, top, south}, {x + kCell, kUnder, south}, {x, kUnder, south});
                if (!is_solid(gx - 1, gz)) dark({west, top, z}, {west, top, z + kCell}, {west, kUnder, z + kCell}, {west, kUnder, z});
                if (!is_solid(gx + 1, gz)) dark({east, top, z + kCell}, {east, top, z}, {east, kUnder, z}, {east, kUnder, z + kCell});
            }
        }
    }

    // The ground goes on under a wall that stands before it (ArtCell::own_pattern), and shows
    // where that opens before the walker.
    void lay_ground_under_walls() {
        for (int gz = 0; gz < std::min(gh, ctx.h); ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const GridCell& g = ctx.at(gx, gz);
                const WorldCell* under = ctx.art[static_cast<std::size_t>(gz * w + gx)];
                if (g.top <= 0 || g.art < 0 || !under || under->entry[ctx.ground] == 0) continue;
                const ArtCell& wall = hm.at(x0 + g.art % w, y0 + g.art / w);
                if (!wall.own_pattern || g.top <= wall.ground) continue;
                const UvRect uv = uv_of(under->entry[ctx.ground]);
                const float x = static_cast<float>(gx) * kCell, y = static_cast<float>(wall.ground) * kCell, z = static_cast<float>(gz) * kCell;
                const float layer = layer_of(under->entry[ctx.ground], true), fade = cell_fade(gx, gz, wall.ground);
                const auto at = [&](float px, float pz, float u, float v) { return TileVertex{px, y, pz, u, v, layer, cfg.top_shade, fade}; };
                push_quad(ctx.out->vertices, at(x, z, uv.u0, uv.v0), at(x + kCell, z, uv.u1, uv.v0), at(x + kCell, z + kCell, uv.u1, uv.v1),
                          at(x, z + kCell, uv.u0, uv.v1));
            }
        }
    }

    // So does the ground at the foot of a cliff, a few cells: how much of it he sees through the
    // hole that opens round him. It goes on as it comes up to the cliff.
    void lay_ground_under_cliffs() {
        constexpr int kReach = 6;        // cells
        constexpr float kHides = 2.0f;   // tiles
        std::vector<int> foot(grid_n, -1), steps(grid_n, 0), queue;
        const auto plan = [&](int k) { return hm.plan_at(x0 + k % w, y0 + k / w); };
        const auto ground_at = [&](int gx, int gz) -> std::uint16_t {
            if (gx < 0 || gz < 0 || gx >= w || gz >= gh) return 0;
            const GridCell& g = ctx.at(gx, gz);
            const WorldCell* c = g.top >= 0 && g.art >= 0 ? ctx.art[static_cast<std::size_t>(g.art)] : nullptr;
            return c && ctx.painted(c->entry[ctx.ground]) == 64 ? c->entry[ctx.ground] : std::uint16_t{0};
        };
        const int cells = w * std::min(gh, ctx.h);
        for (int k = 0; k < cells; ++k) {
            if (plan(k).kind != PlanCell::Kind::Floor && !plan(k).vault) continue;
            foot[static_cast<std::size_t>(k)] = k;
            queue.push_back(k);
        }
        for (std::size_t head = 0; head < queue.size(); ++head) {
            const int k = queue[head], at = foot[static_cast<std::size_t>(k)], gx = k % w, gz = k / w;
            const float level = plan(at).vault ? plan(at).under : plan(at).height;
            if (k != at) {
                std::uint16_t entry = ground_at(2 * (at % w) - gx, 2 * (at / w) - gz);
                if (entry == 0) entry = ground_at(at % w, at / w);
                if (entry != 0) {
                    const UvRect uv = uv_of(entry);
                    const float x = static_cast<float>(gx) * kCell, y = level * kCell, z = static_cast<float>(gz) * kCell, layer = layer_of(entry, true);
                    const auto corner = [&](float px, float pz, float u, float v) { return TileVertex{px, y, pz, u, v, layer, kUnderShade, 1.0f}; };
                    push_quad(ctx.out->vertices, corner(x, z, uv.u0, uv.v0), corner(x + kCell, z, uv.u1, uv.v0), corner(x + kCell, z + kCell, uv.u1, uv.v1),
                              corner(x, z + kCell, uv.u0, uv.v1));
                }
            }
            if (steps[static_cast<std::size_t>(k)] == kReach) continue;
            for (const auto& [dx, dz] : {std::pair{-1, 0}, std::pair{1, 0}, std::pair{0, -1}, std::pair{0, 1}}) {
                if (gx + dx < 0 || gx + dx >= w || k + dz * w < 0 || k + dz * w >= cells) continue;
                const int to = k + dz * w + dx;
                const PlanCell p = plan(to);
                if (foot[static_cast<std::size_t>(to)] >= 0 || (p.kind != PlanCell::Kind::Rock && p.kind != PlanCell::Kind::Land) || hangs(p) || p.height < level + kHides) continue;
                foot[static_cast<std::size_t>(to)] = at;
                steps[static_cast<std::size_t>(to)] = steps[static_cast<std::size_t>(k)] + 1;
                queue.push_back(to);
            }
        }
    }

    struct CellTopState {
        const GridCell* g = nullptr;
        const WorldCell* cell = nullptr;
        const WorldCell* over_cell = nullptr;
        const ArtCell* art_cell = nullptr;
        int gx = 0, gz = 0, H = 0, lod = 0;
        float fx = 0.0f, fz = 0.0f, fy = 0.0f;
        float y_nw = 0.0f, y_ne = 0.0f, y_se = 0.0f, y_sw = 0.0f;
        float fade = 1.0f, f_nw = 1.0f, f_ne = 1.0f, f_se = 1.0f, f_sw = 1.0f;
        float slope_shade = 1.0f;
        int a_nw = 0, a_ne = 0, a_se = 0, a_sw = 0;
        bool sloped_top = false, quad_flip = false, dark = false, slope = false;
        bool relief = false, sand_top = false, lit_exit = false;
        unsigned orig_lifted = 0, lifted = 0;
        std::uint64_t rmask = ~0ull;
        std::int16_t rlo = -1, col_cave_kit = -1;
        std::uint16_t ground_entry = 0;
        int water_below = -1;

        std::uint16_t wall_entry(int bg, unsigned over_mask) const {
            if (over_cell && (over_mask & (1u << bg)) != 0) return over_cell->entry[bg];
            return cell->entry[bg];
        }
        float shade(const TerrainConfig& c, int occ) const {
            return c.top_shade * slope_shade * (1.0f - c.ao_strength * occ);
        }
    };

    struct SideSpec {
        Side side;
        int nx, nz;
        float shade;
        int bit;
    };

    int tile_black_px(std::uint16_t e) const {
        if (!ctx.tile_rgba || !e) return 0;
        const std::uint8_t* px = ctx.tile_px(e);
        int blk = 0;
        for (int p = 0; p < 64; ++p) {
            if (px[p * 4 + 3] > 0 && px[p * 4] < 24 && px[p * 4 + 1] < 24 && px[p * 4 + 2] < 24) ++blk;
        }
        return blk;
    }

    bool face_black_void(int cx, int cz, int lv) const {
        if (!hm.indoors() || !ctx.tile_rgba) return false;
        const auto fit = ctx.faces.find(face_key(cx, cz, lv));
        if (fit == ctx.faces.end() || !ctx.art[fit->second]) return false;
        const WorldCell* fc = ctx.art[fit->second];
        const std::uint8_t fh =
            (ctx.hide_layers && static_cast<std::size_t>(fit->second) < ctx.hide_layers->size())
                ? (*ctx.hide_layers)[static_cast<std::size_t>(fit->second)]
                : 0;
        for (const int bg : ctx.wall_layers) {
            if (fc->entry[bg] && (fh & (1u << bg)) == 0 && tile_black_px(fc->entry[bg]) >= 20) return true;
        }
        const std::uint16_t ge = fc->entry[ctx.ground];
        return ge != 0 && tile_black_px(ge) >= 20;
    }

    bool curved_corner_col(int cx, int cz, int col_h) const {
        if (!hm.indoors() || col_h < 4) return false;
        if (top_at(cx - 1, cz) >= col_h && top_at(cx + 1, cz) >= col_h) return false;
        for (int lv = std::max(0, col_h - 4); lv < col_h - 1; ++lv) {
            const auto fit = ctx.faces.find(face_key(cx, cz, lv));
            if (fit == ctx.faces.end() || !ctx.art[fit->second]) continue;
            if (ctx.world.has_walk() &&
                ctx.world.walk(x0 + fit->second % w, y0 + fit->second / w) == Walk::Open) {
                continue;
            }
            const WorldCell* fc = ctx.art[fit->second];
            const std::uint8_t fh =
                (ctx.hide_layers && static_cast<std::size_t>(fit->second) < ctx.hide_layers->size())
                    ? (*ctx.hide_layers)[static_cast<std::size_t>(fit->second)]
                    : 0;
            for (const int bg : ctx.wall_layers) {
                if ((ctx.over_mask & (1u << bg)) != 0 && fc->entry[bg] && (fh & (1u << bg)) == 0) return true;
            }
        }
        return false;
    }

    bool curved_top_rim_black(int cx, int cz, int col_h) const {
        if (!hm.indoors() || col_h < 4 || !ctx.tile_rgba) return false;
        const auto fit = ctx.faces.find(face_key(cx, cz, col_h - 1));
        if (fit == ctx.faces.end() || !ctx.art[fit->second]) return false;
        const bool next_curved =
            ctx.faces.find(face_key(cx - 1, cz, col_h - 1)) == ctx.faces.end() ||
            ctx.faces.find(face_key(cx + 1, cz, col_h - 1)) == ctx.faces.end();
        return next_curved && face_black_void(cx, cz, col_h - 1);
    }

    std::uint8_t rock_at(int ai) const {
        return static_cast<std::size_t>(ai) < ground_rock.size() ? ground_rock[ai] : std::uint8_t{0};
    }

    std::uint16_t sample_flat_ground(int gx, int gz, int H, bool ridge, bool void_edge,
                                     bool rock_overlay) {
        std::uint16_t repl = 0;
        const int reach = (ridge ? 2 : 1) * kFlatGroundReach;
        for (int rad = 2; rad <= reach && !repl; rad += 2) {
            std::array<std::uint16_t, 8 * kFlatGroundReach> samples{};
            unsigned count = 0;
            for (int dz = -rad; dz <= rad && !repl; dz += 2) {
                for (int dx = -rad; dx <= rad && !repl; dx += 2) {
                    if (std::max(std::abs(dx), std::abs(dz)) != rad) continue;
                    const int sx = gx + dx, sz = gz + dz;
                    if (sx < 0 || sz < 0 || sx >= w || sz >= gh) continue;
                    const GridCell& sg = ctx.at(sx, sz);
                    if ((!ridge && sg.top != H) || sg.fill || sg.art < 0 || !ctx.art[sg.art] ||
                        (void_edge && rock_at(sg.art) != 0)) {
                        continue;
                    }
                    if (rock_overlay) {
                        if (sg.top != H || rock_at(sg.art) || ctx.art[sg.art]->entry[ctx.ground]) continue;
                        for (int bg : ctx.wall_layers) {
                            const auto e = ctx.art[sg.art]->entry[bg];
                            if ((ctx.over_mask & (1u << bg)) && ctx.opacity(e) == 64 &&
                                !tile_is_green_grass(e)) {
                                repl = e;
                                break;
                            }
                        }
                        continue;
                    }
                    if (ridge && (ctx.world.walk(x0 + sg.art % w, y0 + sg.art / w) != Walk::Open ||
                                  ctx.opacity(ctx.art[sg.art]->entry[ctx.ground]) < 64)) {
                        continue;
                    }
                    const ArtCell& sa = hm.at(x0 + sg.art % w, y0 + sg.art / w);
                    if (sa.kind != ArtCell::Ground || sa.outside) continue;
                    if (hm.overlook() && (sa.flat_ground || sa.void_side || (H == 0 && rock_at(sg.art)) ||
                        ctx.opacity(ctx.art[sg.art]->entry[ctx.ground]) < 64)) {
                        continue;
                    }
                    const auto entry = ctx.art[sg.art]->entry[ctx.ground];
                    if (!ridge) repl = entry;
                    else if (entry) samples[count++] = entry;
                }
            }
            if (count) {
                const unsigned mix = static_cast<unsigned>(gx + x0) * 73856093u ^
                                     static_cast<unsigned>(gz + y0) * 19349663u;
                repl = samples[(mix ^ (mix >> 16)) % count];
            }
        }
        return repl;
    }

    std::int16_t detect_cell_cave_kit(const CellTopState& st) {
        const GridCell& g = *st.g;
        const WorldCell* cell = st.cell;
        const ArtCell& art_cell = *st.art_cell;
        const std::int16_t self_cave_kit = ctx.use_cliffs ? ctx.cell_cliff_kit(cell) : -1;
        const bool has_self_cave = self_cave_kit >= 0 && ctx.is_cave_kit(self_cave_kit);
        if (!ctx.use_cliffs || st.dark || g.stair || g.roof_side || ctx.plain_cliff(g.art) ||
            st.lit_exit || st.H < 3 ||
            (!art_cell.stood && !art_cell.summit && g.summit_kit < 0 && !has_self_cave)) {
            return -1;
        }
        std::int16_t col_cave_kit = -1;
        bool wet_lip = false;
        for (const int bg : ctx.light_layers) {
            if (ctx.world.ground_light_layer(bg) && cell->entry[bg] != 0) {
                wet_lip = true;
                break;
            }
        }
        if (g.summit_kit >= 0 && ctx.is_cave_kit(g.summit_kit)) {
            col_cave_kit = g.summit_kit;
        } else if (!wet_lip) {
            int matched = 0, total = 0;
            std::int16_t best_k = -1;
            bool has_doorway_arch = false;
            for (int lv = 0; lv < st.H; ++lv) {
                const auto fit = ctx.faces.find(face_key(st.gx, st.gz, lv));
                if (fit == ctx.faces.end() || !ctx.art[fit->second]) continue;
                const WorldCell* fc = ctx.art[fit->second];
                ++total;
                const std::int16_t k = ctx.cell_cliff_kit(fc);
                if (k >= 0 && ctx.is_cave_kit(k)) {
                    best_k = k;
                    ++matched;
                }
                if (lv < 3 && ctx.tile_rgba &&
                    hm.at(x0 + fit->second % w, y0 + fit->second / w).prop < 0) {
                    const std::uint8_t fh =
                        (ctx.hide_layers && static_cast<std::size_t>(fit->second) < ctx.hide_layers->size())
                            ? (*ctx.hide_layers)[static_cast<std::size_t>(fit->second)]
                            : 0;
                    for (const int bg : ctx.wall_layers) {
                        if ((ctx.over_mask & (1u << bg)) != 0) continue;
                        const std::uint16_t e = fc->entry[bg];
                        if (e && (fh & (1u << bg)) == 0 && tile_black_px(e) >= 48) has_doorway_arch = true;
                    }
                }
            }
            if (!has_doorway_arch && total > 0 && matched >= 2 && matched * 6 >= total && best_k >= 0) {
                col_cave_kit = best_k;
            } else if (!has_doorway_arch && total == 0 && (art_cell.stood || has_self_cave) && ctx.cliff_tile_kit) {
                std::int16_t k = self_cave_kit;
                if ((k < 0 || !ctx.is_cave_kit(k)) && art_cell.stood) {
                    for (int lv = 0; lv < st.H; ++lv) {
                        const std::uint16_t pe = ctx.plain_wall_tile(st.H, lv);
                        if (!pe) continue;
                        const std::int16_t pk = (*ctx.cliff_tile_kit)[pe & 0x3FFu];
                        if (pk >= 0 && ctx.is_cave_kit(pk)) {
                            k = pk;
                            break;
                        }
                    }
                }
                if (k >= 0 && ctx.is_cave_kit(k)) col_cave_kit = k;
            }
        }
        if (col_cave_kit >= 0) {
            CliffColumn& cc = ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)];
            cc.kit = col_cave_kit;
            cc.full_cap = true;
            const int fstep = static_cast<int>(
                std::lround(st.fade * static_cast<float>(HeightModel::kFrontierTiles)));
            if (fstep > cc.fade_step) {
                cc.fade_step = static_cast<std::uint8_t>(std::clamp(fstep, 0, HeightModel::kFrontierTiles));
            }
        }
        return col_cave_kit;
    }

    bool apply_sand_top(const CellTopState& st, bool ridge, bool rock_overlay, bool replaced_ground) {
        const GridCell& g = *st.g;
        const ArtCell& art_cell = *st.art_cell;
        if (!ctx.use_cliffs || st.col_cave_kit >= 0 || st.dark || g.stair || g.roof_side ||
            ctx.plain_cliff(g.art) || hm.room() || art_cell.stood || art_cell.prop >= 0 ||
            art_cell.tree >= 0) {
            return false;
        }
        const int ax = x0 + g.art % w;
        int ay = y0 + g.art / w;
        if (art_cell.kind == ArtCell::Deco && ctx.world.filler(ax, ay)) {
            for (int n = 0; n < HeightModel::kMaxLift && ctx.world.filler(ax, ay); ++n) ++ay;
        }
        const ArtCell& wall = hm.at(ax, ay);
        const bool tall_wall = wall.kind == ArtCell::Face && wall.lift == art_cell.lift &&
                               wall.lift - wall.base >= HeightModel::kMinFaceTiles;
        const bool rock_top = tall_wall || (ridge && !replaced_ground);
        const std::int16_t k = g.summit_kit >= 0 ? g.summit_kit :
            (rock_overlay && !replaced_ground) ? ctx.area_cliff_kit : rock_top ? ctx.cell_cliff_kit(st.cell) : -1;
        if (k < 0 || ctx.is_cave_kit(k) || !ctx.kit_has_sand_cap(k)) return false;
        CliffColumn& cc = ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)];
        cc.kit = k;
        cc.full_cap = true;
        const int fstep = static_cast<int>(
            std::lround(st.fade * static_cast<float>(HeightModel::kFrontierTiles)));
        if (fstep > cc.fade_step) {
            cc.fade_step = static_cast<std::uint8_t>(std::clamp(fstep, 0, HeightModel::kFrontierTiles));
        }
        return true;
    }

    std::uint16_t sample_rim_plateau_ground(const CellTopState& st, std::uint16_t orig_ground_entry) const {
        const GridCell& g = *st.g;
        const ArtCell& art_cell = *st.art_cell;
        if (st.dark || g.fill || hm.room() || art_cell.stood || g.only_over ||
            art_cell.kind != ArtCell::Deco || st.H < 2 || st.H >= 64 || !ctx.tile_rgba ||
            orig_ground_entry == 0) {
            return st.ground_entry;
        }
        const std::uint64_t mask = ground_level_mask[st.ground_entry & 0x3FFu];
        const std::uint64_t lower_mask = mask & ((1ull << static_cast<unsigned>(st.H)) - 1ull);
        if (lower_mask == 0 || (mask & (1ull << static_cast<unsigned>(st.H))) != 0) return st.ground_entry;
        bool has_drop = (st.rmask != ~0ull);
        const int nb[4][2] = {{0, 1}, {0, -1}, {1, 0}, {-1, 0}};
        for (const auto& d : nb) {
            if (has_drop) break;
            const int nt = top_at(st.gx + d[0], st.gz + d[1]);
            if (nt >= 0 && st.H - nt >= 2) has_drop = true;
        }
        bool transparent_rim = false;
        if (has_drop) {
            for (const int bg : ctx.wall_layers) {
                const std::uint16_t e = st.cell->entry[bg];
                if (!e || (st.lifted & (1u << bg)) != 0) continue;
                if (ctx.opacity(e) < 64) { transparent_rim = true; break; }
            }
        }
        if (!has_drop || !transparent_rim) return st.ground_entry;
        std::uint16_t repl = 0, fallback = 0;
        for (int rad = 1; rad <= 4 && !repl; ++rad) {
            for (int dz = -rad; dz <= rad && !repl; ++dz) {
                for (int dx = -rad; dx <= rad && !repl; ++dx) {
                    if (std::max(std::abs(dx), std::abs(dz)) != rad) continue;
                    const int sx = st.gx + dx, sz = st.gz + dz;
                    if (sx < 0 || sz < 0 || sx >= w || sz >= gh) continue;
                    const GridCell& sg = ctx.at(sx, sz);
                    if (sg.top != st.H || sg.fill || sg.art < 0 || !ctx.art[sg.art]) continue;
                    const ArtCell& sa = hm.at(x0 + sg.art % w, y0 + sg.art / w);
                    if (sa.kind != ArtCell::Ground || sa.outside) continue;
                    const std::uint16_t se = ctx.art[sg.art]->entry[ctx.ground];
                    if (!se) continue;
                    if (!fallback) fallback = se;
                    if ((dx % 3) == 0 && (dz % 3) == 0) repl = se;
                }
            }
        }
        if (!repl) repl = fallback;
        return repl ? repl : st.ground_entry;
    }

    void emit_masked_top(const CellTopState& st, std::uint16_t entry, bool opaque, float lift_y,
                         std::uint64_t part = ~0ull) {
        std::vector<TileVertex>& v = ctx.out->vertices;
        const UvRect uv = uv_of(entry);
        const float layer = layer_of(entry, opaque);
        const float s_nw = st.shade(cfg, st.a_nw), s_ne = st.shade(cfg, st.a_ne);
        const float s_se = st.shade(cfg, st.a_se), s_sw = st.shade(cfg, st.a_sw);
        if ((st.rmask & part) == ~0ull) {
            push_quad(v, TileVertex{st.fx, st.y_nw + lift_y, st.fz, uv.u0, uv.v0, layer, s_nw, st.f_nw},
                      TileVertex{st.fx + kCell, st.y_ne + lift_y, st.fz, uv.u1, uv.v0, layer, s_ne, st.f_ne},
                      TileVertex{st.fx + kCell, st.y_se + lift_y, st.fz + kCell, uv.u1, uv.v1, layer, s_se, st.f_se},
                      TileVertex{st.fx, st.y_sw + lift_y, st.fz + kCell, uv.u0, uv.v1, layer, s_sw, st.f_sw},
                      st.quad_flip);
            return;
        }
        auto bilerp = [](float a00, float a10, float a11, float a01, float tx, float tz) {
            const float top = a00 + (a10 - a00) * tx;
            const float bot = a01 + (a11 - a01) * tx;
            return top + (bot - top) * tz;
        };
        std::uint64_t rem = st.rmask & part;
        for (int pz = 0; pz < 8; ++pz) {
            for (int px = 0; px < 8;) {
                if (((rem >> static_cast<unsigned>(pz * 8 + px)) & 1ull) == 0) {
                    ++px;
                    continue;
                }
                int pw = 1;
                while (px + pw < 8 && ((rem >> static_cast<unsigned>(pz * 8 + px + pw)) & 1ull) != 0) ++pw;
                const std::uint64_t row_bits = ((1ull << static_cast<unsigned>(pw)) - 1ull)
                                               << static_cast<unsigned>(px);
                int ph = 1;
                while (pz + ph < 8) {
                    const std::uint64_t next_row = (rem >> static_cast<unsigned>((pz + ph) * 8)) & 0xFFull;
                    if ((next_row & row_bits) != row_bits) break;
                    ++ph;
                }
                for (int dz = 0; dz < ph; ++dz) rem &= ~(row_bits << static_cast<unsigned>((pz + dz) * 8));
                const float tx0 = static_cast<float>(px) / 8.0f, tx1 = static_cast<float>(px + pw) / 8.0f;
                const float tz0 = static_cast<float>(pz) / 8.0f, tz1 = static_cast<float>(pz + ph) / 8.0f;
                const float u0 = uv.u0 + (uv.u1 - uv.u0) * tx0, u1 = uv.u0 + (uv.u1 - uv.u0) * tx1;
                const float v0 = uv.v0 + (uv.v1 - uv.v0) * tz0, v1 = uv.v0 + (uv.v1 - uv.v0) * tz1;
                const float x0_p = st.fx + static_cast<float>(px), x1_p = st.fx + static_cast<float>(px + pw);
                const float z0_p = st.fz + static_cast<float>(pz), z1_p = st.fz + static_cast<float>(pz + ph);
                push_quad(v,
                          TileVertex{x0_p, bilerp(st.y_nw, st.y_ne, st.y_se, st.y_sw, tx0, tz0) + lift_y, z0_p,
                                     u0, v0, layer, bilerp(s_nw, s_ne, s_se, s_sw, tx0, tz0),
                                     bilerp(st.f_nw, st.f_ne, st.f_se, st.f_sw, tx0, tz0)},
                          TileVertex{x1_p, bilerp(st.y_nw, st.y_ne, st.y_se, st.y_sw, tx1, tz0) + lift_y, z0_p,
                                     u1, v0, layer, bilerp(s_nw, s_ne, s_se, s_sw, tx1, tz0),
                                     bilerp(st.f_nw, st.f_ne, st.f_se, st.f_sw, tx1, tz0)},
                          TileVertex{x1_p, bilerp(st.y_nw, st.y_ne, st.y_se, st.y_sw, tx1, tz1) + lift_y, z1_p,
                                     u1, v1, layer, bilerp(s_nw, s_ne, s_se, s_sw, tx1, tz1),
                                     bilerp(st.f_nw, st.f_ne, st.f_se, st.f_sw, tx1, tz1)},
                          TileVertex{x0_p, bilerp(st.y_nw, st.y_ne, st.y_se, st.y_sw, tx0, tz1) + lift_y, z1_p,
                                     u0, v1, layer, bilerp(s_nw, s_ne, s_se, s_sw, tx0, tz1),
                                     bilerp(st.f_nw, st.f_ne, st.f_se, st.f_sw, tx0, tz1)},
                          st.quad_flip);
                px += pw;
            }
        }
    }

    void emit_carved_lower_floor(const CellTopState& st) {
        if (st.rmask == ~0ull || st.rlo < 0) return;
        std::uint16_t lo_entry = 0, fallback = 0;
        bool level_seen = false;
        for (int rad = 1; rad <= 6 && !lo_entry; ++rad) {
            for (int dz = -rad; dz <= rad && !lo_entry; ++dz) {
                for (int dx = -rad; dx <= rad && !lo_entry; ++dx) {
                    if (std::max(std::abs(dx), std::abs(dz)) != rad) continue;
                    const int sx = st.gx + dx, sz = st.gz + dz;
                    if (sx < 0 || sz < 0 || sx >= w || sz >= gh) continue;
                    const GridCell& sg = ctx.at(sx, sz);
                    if (sg.top != st.rlo || sg.art < 0 || !ctx.art[sg.art]) continue;
                    level_seen = true;
                    const ArtCell& sa = hm.at(x0 + sg.art % w, y0 + sg.art / w);
                    if (sa.outside || (!sg.fill && sa.kind != ArtCell::Ground)) continue;
                    std::uint16_t se = ctx.art[sg.art]->entry[ctx.ground];
                    if (ctx.ground_replace &&
                        static_cast<std::size_t>(sg.art) < ctx.ground_replace->size() &&
                        (*ctx.ground_replace)[static_cast<std::size_t>(sg.art)] != 0) {
                        se = (*ctx.ground_replace)[static_cast<std::size_t>(sg.art)];
                    }
                    if (!se) continue;
                    if (!fallback) fallback = se;
                    if ((dx % 3) == 0 && (dz % 3) == 0) lo_entry = se;
                }
            }
        }
        if (!lo_entry) lo_entry = fallback ? fallback : ctx.out->filler_entry;
        if (!level_seen) return;
        const UvRect uv = uv_of(lo_entry);
        const float layer = layer_of(lo_entry, true);
        const float y_lo = static_cast<float>(st.rlo) * kCell;
        const float sh_lo = cfg.top_shade * (1.0f - cfg.ao_strength);
        push_quad(ctx.out->vertices,
                  TileVertex{st.fx, y_lo, st.fz, uv.u0, uv.v0, layer, sh_lo, st.f_nw},
                  TileVertex{st.fx + kCell, y_lo, st.fz, uv.u1, uv.v0, layer, sh_lo, st.f_ne},
                  TileVertex{st.fx + kCell, y_lo, st.fz + kCell, uv.u1, uv.v1, layer, sh_lo, st.f_se},
                  TileVertex{st.fx, y_lo, st.fz + kCell, uv.u0, uv.v1, layer, sh_lo, st.f_sw});
    }

    void emit_cell_top_art(CellTopState& st, bool replaced_ground) {
        const GridCell& g = *st.g;
        const WorldCell* cell = st.cell;
        const ArtCell& art_cell = *st.art_cell;
        bool front_wall_opaque = false;
        if (!st.dark && (!g.fill || g.only_over || st.over_cell) && ctx.tile_rgba) {
            for (auto it = ctx.wall_layers.rbegin(); it != ctx.wall_layers.rend(); ++it) {
                const int bg = *it;
                if (g.fill && !g.only_over && (ctx.over_mask & (1u << bg)) == 0) continue;
                const std::uint16_t e = st.wall_entry(bg, ctx.over_mask);
                if (!e || (st.lifted & (1u << bg)) != 0) continue;
                if (ctx.opacity(e) == 64 || (hm.planned() && ctx.painted(e) == 64)) {
                    front_wall_opaque = true;
                    for (auto low = ctx.wall_layers.begin(); low != ctx.wall_layers.end() && *low != bg; ++low) {
                        st.lifted |= 1u << *low;
                    }
                    if (!hm.room() && (ctx.over_mask & (1u << bg)) != 0 &&
                        !ctx.is_animated(e) && (!art_cell.stood || g.only_over)) {
                        st.ground_entry = e;
                        st.lifted |= 1u << bg;
                    }
                    break;
                }
            }
        }
        std::uint16_t under_entry = 0;
        if (!st.dark && (!g.fill || !cell->entry[ctx.ground]) && !front_wall_opaque &&
            !ctx.under_layers.empty()) {
            for (auto it = ctx.under_layers.rbegin(); it != ctx.under_layers.rend(); ++it) {
                const std::uint16_t ue = cell->entry[*it];
                if (ue && (st.lifted & (1u << *it)) == 0) {
                    under_entry = ue;
                    break;
                }
            }
        }
        float top_lift_base = cfg.decal_lift;
        if (under_entry && !cell->entry[ctx.ground] && !replaced_ground) {
            st.ground_entry = under_entry;
            under_entry = 0;
        }
        const std::vector<GroundPart> verge =
            art_cell.prop >= 0 && !st.dark ? parted_by_fence(x0 + g.art % w, y0 + g.art / w)
                                           : std::vector<GroundPart>{};
        for (const GroundPart& p : verge) emit_masked_top(st, p.entry, true, 0.0f, p.pixels);
        if (st.col_cave_kit < 0 && verge.empty() &&
            !(st.ground_entry == ctx.out->filler_entry && rim_over_nothing(*cell, g.art))) {
            if (under_entry && ctx.opacity(st.ground_entry) < 64) {
                emit_masked_top(st, under_entry, true, 0.0f);
                emit_masked_top(st, st.ground_entry, false, cfg.decal_lift * 0.5f);
                top_lift_base = cfg.decal_lift * 1.5f;
            } else {
                const bool rim = hm.overlook() && beside_void(st.gx, st.gz);
                std::uint16_t bed = 0;
                if (hm.overlook() && (!rim || ctx.area_cliff_kit >= 0) &&
                    ctx.opacity(st.ground_entry) < 64) {
                    for (int rad = 1; rad <= 4 && !bed; ++rad) {
                        for (int dz = -rad; dz <= rad && !bed; ++dz) {
                            for (int dx = -rad; dx <= rad && !bed; ++dx) {
                                if (std::max(std::abs(dx), std::abs(dz)) != rad) continue;
                                const int sx = st.gx + dx, sz = st.gz + dz;
                                if (sx < 0 || sz < 0 || sx >= w || sz >= gh) continue;
                                const GridCell& sg = ctx.at(sx, sz);
                                if (sg.top != st.H || sg.fill || sg.art < 0 || !ctx.art[sg.art]) continue;
                                const std::uint16_t se = ctx.art[sg.art]->entry[ctx.ground];
                                if (se && ctx.opacity(se) == 64) bed = se;
                            }
                        }
                    }
                }
                if (bed) {
                    emit_masked_top(st, bed, true, 0.0f);
                    emit_masked_top(st, st.ground_entry, false, cfg.decal_lift * 0.5f);
                    top_lift_base = cfg.decal_lift * 1.5f;
                } else {
                    emit_masked_top(st, st.ground_entry, !rim, 0.0f);
                }
            }
        }
        emit_carved_lower_floor(st);

        bool cliff_lip = false;
        if (ctx.use_cliffs && !g.stair && !g.roof_side && !hm.room() && !ctx.plain_cliff(g.art)) {
            if (st.rmask != ~0ull) cliff_lip = true;
            const int nb[4][2] = {{0, 1}, {0, -1}, {1, 0}, {-1, 0}};
            for (const auto& d : nb) {
                if (cliff_lip) break;
                const int nx = st.gx + d[0], nz = st.gz + d[1];
                const int nt = top_at(nx, nz);
                if (nt >= 0 && st.H - nt >= 2) cliff_lip = true;
                if (nt == st.H && nx >= 0 && nz >= 0 && nx < w && nz < gh &&
                    cell_rim_mask[static_cast<std::size_t>(nz * w + nx)] != ~0ull) {
                    cliff_lip = true;
                }
            }
            if (cliff_lip && ctx.area_cliff_kit < 0) {
                const auto it = ctx.faces.find(face_key(st.gx, st.gz, st.H - 1));
                cliff_lip = it != ctx.faces.end() && ctx.cell_cliff_kit(ctx.art[it->second]) >= 0;
            }
        }
        for (const int bg : ctx.light_layers) {
            if (g.fill || st.dark || hm.planned() || !ctx.world.ground_light_layer(bg)) continue;
            const int behind = ctx.world.bg_priority(bg);
            const bool covers = std::any_of(ctx.wall_layers.begin(), ctx.wall_layers.end(), [&](int top) {
                const int front = ctx.world.bg_priority(top);
                return (front > behind || (front == behind && top > bg)) &&
                       st.wall_entry(top, ctx.over_mask) && (st.lifted & (1u << top)) == 0;
            });
            if (!covers) st.water_below = bg;
        }
        if (st.water_below >= 0) top_lift_base += cfg.decal_lift;
        st.relief = ctx.tile_rgba != nullptr && st.lod <= cfg.relief_radius &&
                    st.fade > 0.66f && !cliff_lip && !st.sloped_top;
        if (st.dark || st.col_cave_kit >= 0 || st.sand_top) return;
        if ((!g.fill || st.over_cell) && !g.only_over && st.relief) {
            const float mean = 0.25f * (st.shade(cfg, st.a_nw) + st.shade(cfg, st.a_ne) +
                                        st.shade(cfg, st.a_se) + st.shade(cfg, st.a_sw));
            const ReliefFrame frame{Vec3{st.fx, st.fy, st.fz}, Vec3{1, 0, 0}, Vec3{0, 0, 1}, Vec3{0, 1, 0}};
            float lift = top_lift_base;
            for (const int bg : ctx.wall_layers) {
                const bool is_over = (ctx.over_mask & (1u << bg)) != 0;
                if (g.fill && !is_over && cell->entry[ctx.ground] && !hm.room()) continue;
                const std::uint16_t e = st.wall_entry(bg, ctx.over_mask);
                if (!e || (st.lifted & (1u << bg)) != 0 || e == st.ground_entry) continue;
                constexpr int kGround = 40;
                const bool ground_art = (hm.planned() || ctx.cave()) && ctx.opacity(e) >= kGround;
                if (ctx.is_animated(e) || (g.fill && !is_over) || (st.over_cell && is_over) || ground_art) {
                    emit_masked_top(st, e, false, lift);
                } else {
                    emit_relief(ctx.out->vertices, ctx.tile_px(e), e, frame, lift, mean,
                                mean * cfg.relief_side_shade, st.fade, true);
                }
                lift += cfg.decal_lift;
            }
        } else if (!g.fill || g.only_over || hm.room() || !cell->entry[ctx.ground] || st.over_cell) {
            float lift = top_lift_base;
            for (const int bg : ctx.wall_layers) {
                const bool is_over = (ctx.over_mask & (1u << bg)) != 0;
                if (g.fill && !g.only_over && !is_over && cell->entry[ctx.ground] && !hm.room()) continue;
                const std::uint16_t e = st.wall_entry(bg, ctx.over_mask);
                if (!e || (st.lifted & (1u << bg)) != 0) continue;
                emit_masked_top(st, e, false, lift);
                lift += cfg.decal_lift;
            }
        }
    }

    void emit_cell_light_layers(const CellTopState& st) {
        if (st.dark) return;
        const GridCell& g = *st.g;
        const WorldCell* cell = st.cell;
        const ArtCell& art_cell = *st.art_cell;
        const PropClear* prop_light =
            (!g.fill && art_cell.prop >= 0 &&
             art_cell.prop < static_cast<int>(hm.prop_clears().size()) &&
             hm.prop_clears()[static_cast<std::size_t>(art_cell.prop)].has_light_z)
                ? &hm.prop_clears()[static_cast<std::size_t>(art_cell.prop)]
                : nullptr;
        const WorldCell* light_cell =
            (g.light_art >= 0 && static_cast<std::size_t>(g.light_art) < ctx.art.size())
                ? ctx.art[static_cast<std::size_t>(g.light_art)]
                : cell;
        bool light_prop_cleared = false;
        const int li = (g.light_art >= 0 && static_cast<std::size_t>(g.light_art) < ctx.art.size())
                           ? g.light_art
                           : g.art;
        const int lwx = x0 + li % w, lwy = y0 + li / w;
        for (const PropClear& pc : light_boxes) {
            if (lwx >= pc.x0 && lwx <= pc.x1 && lwy >= pc.y0 && lwy <= pc.y1) {
                light_prop_cleared = true;
                break;
            }
        }
        for (const int bg : ctx.light_layers) {
            if (light_prop_cleared || g.light_art == -2 || !light_cell) break;
            const bool ground_water = ctx.world.ground_light_layer(bg);
            if (ground_water && hm.planned()) continue;
            std::uint16_t e = light_cell->entry[bg];
            if (hm.indoors() && !ground_water && !prop_light) {
                const int ai = light_cell == cell ? g.art : g.light_art;
                const int prop = hm.at(x0 + ai % w, y0 + ai / w).prop;
                if (prop >= 0 && static_cast<std::size_t>(prop) < hm.prop_clears().size() &&
                    hm.prop_clears()[static_cast<std::size_t>(prop)].clear_floor_all) {
                    e = floor_light(ai, bg, e);
                }
            }
            if (!e || of_a_lamp(ctx, light_cell == cell ? g.art : g.light_art, e)) continue;
            if (g.light_art < 0 && (g.fill || g.uncover_outside) && !ground_water) continue;
            const int s_nb = top_at(st.gx, st.gz + 1);
            bool waterfall_crest = false;
            if (s_nb >= 0 && st.H - s_nb >= 3) {
                const auto fit = ctx.faces.find(face_key(st.gx, st.gz, st.H - 1));
                if (fit != ctx.faces.end() && ctx.art[fit->second] &&
                    ctx.art[fit->second]->entry[bg] != 0) {
                    waterfall_crest = true;
                }
            }
            if (!g.fill && ground_water && st.H > 0 && !waterfall_crest && bg != st.water_below &&
                art_cell.kind != ArtCell::Ground) {
                continue;
            }
            if (!g.fill && g.light_art < 0 &&
                light_occluded(cell, bg, st.orig_lifted, ground_water && !art_cell.water, st.H)) {
                continue;
            }
            if (prop_light) {
                const int ay = g.art / w;
                const float wy_px = static_cast<float>(y0 + ay) * kCell;
                const float plane_z = prop_light->light_z + static_cast<float>(st.H) * kCell;
                const float fz_plane = plane_z - static_cast<float>(y0) * kCell;
                const float yt = plane_z - wy_px;
                const float yb = yt - kCell;
                if (yt > st.fy) {
                    push_side(ctx.out->light, Side::South, st.fx, fz_plane - kCell, yb, yt, 0.0f, e,
                              false, 1.0f, 1.0f, st.fade);
                }
            } else {
                const UvRect uv = uv_of(e);
                const float layer = layer_of(e, false);
                const float ly = bg == st.water_below ? cfg.decal_lift : cfg.light_lift;
                float fz_s = st.fz + kCell;
                if (waterfall_crest) fz_s += cfg.light_lift;
                push_quad(ctx.out->light,
                          TileVertex{st.fx, st.y_nw + ly, st.fz, uv.u0, uv.v0, layer, 1.0f, st.f_nw},
                          TileVertex{st.fx + kCell, st.y_ne + ly, st.fz, uv.u1, uv.v0, layer, 1.0f, st.f_ne},
                          TileVertex{st.fx + kCell, st.y_se + ly, fz_s, uv.u1, uv.v1, layer, 1.0f, st.f_se},
                          TileVertex{st.fx, st.y_sw + ly, fz_s, uv.u0, uv.v1, layer, 1.0f, st.f_sw},
                          st.quad_flip);
            }
        }
    }

    bool handle_open_seam_side(const CellTopState& st, const SideSpec& s, bool bridge_abutment) {
        const GridCell& g = *st.g;
        const ArtCell& art_cell = *st.art_cell;
        const int nax = x0 + s.nx, nay = y0 + (hm.planned() ? st.gz : g.art / w) + (s.nz - st.gz);
        const bool own_face =
            (hm.inside(nax, nay) && hm.at(nax, nay).kind == ArtCell::Face) ||
            ends_in_front(s.side, st.gx, st.gz, st.H - 1);
        bool seam = hm.frontier(nax, nay) > 0 && !(hm.inside(nax, nay) && hm.at(nax, nay).void_side);
        if (ends_in_front(s.side, st.gx, st.gz, st.H - 1)) {
            seam = false;
        } else if (own_face) {
            const int below = hm.at(nax, nay).face_bottom + 1;
            const WorldCell* past = ctx.world.cell(nax, below);
            const bool blank = !past || !past->known ||
                               std::all_of(past->entry.begin(), past->entry.end(),
                                           [](std::uint16_t e) { return e == 0; });
            seam = blank && hm.frontier(nax, below) > 0;
        }
        const bool crossing = seam && !own_face &&
            ctx.world.walk(x0 + st.gx, y0 + g.art / w) == Walk::Open;
        if (hm.overlook() && ctx.use_cliffs && ctx.area_cliff_kit >= 0 && !crossing &&
            !st.dark && !st.sloped_top && !g.stair && !ctx.plain_cliff(g.art) && !bridge_abutment) {
            auto& cc = ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)];
            if (cc.kit < 0) cc.kit = ctx.area_cliff_kit;
            cc.side_mask |= static_cast<std::uint8_t>(1u << s.bit);
            cc.side_lo[s.bit] = -HeightModel::kMaxRunRows;
            cc.fade_step = HeightModel::kFrontierTiles;
            cc.grass_cap = tile_is_green_grass(st.ground_entry);
            return true;
        }
        const int foot = cut_side_foot(s.nx, s.nz);
        const bool open_water = art_cell.water && !own_face && (st.H == 0 || foot == -1);
        if (seam && !open_water && st.fade >= 0.99f) {
            constexpr float kSeamSkirtInset = -0.04f;
            const bool skirt_slope = st.sloped_top && !own_face;
            float skirt_l = st.fy, skirt_r = st.fy;
            if (skirt_slope) {
                switch (s.side) {
                    case Side::South: skirt_l = st.y_sw; skirt_r = st.y_se; break;
                    case Side::North: skirt_l = st.y_ne; skirt_r = st.y_nw; break;
                    case Side::East:  skirt_l = st.y_se; skirt_r = st.y_ne; break;
                    case Side::West:  skirt_l = st.y_nw; skirt_r = st.y_sw; break;
                }
            }
            const int skirt_top = own_face ? 0 : st.H;
            const int skirt_depth = -foot;
            for (int k = 0; k < skirt_top + skirt_depth; ++k) {
                const int level = skirt_top - 1 - k;
                const float yb = static_cast<float>(level) * kCell;
                const float yt = yb + kCell;
                const float tl = (k == 0 && skirt_slope) ? skirt_l : yt;
                const float tr = (k == 0 && skirt_slope) ? skirt_r : yt;
                const std::uint16_t r = rock_tile(st.gx, st.gz, level);
                push_side(ctx.out->vertices, s.side, st.fx, st.fz, yb, tl, tr, kSeamSkirtInset, r, true,
                          s.shade * dusk(level), s.shade * dusk(level + 1), 1.0f, true);
            }
        }
        return seam && !own_face;
    }

    void mark_carved_rim_side(const CellTopState& st, const SideSpec& s, bool bridge_abutment,
                              bool col_waterfall) {
        const GridCell& g = *st.g;
        if (!ctx.use_cliffs || ctx.area_cliff_kit < 0 || st.dark || g.stair || g.roof_side ||
            bridge_abutment || st.art_cell->stood || col_waterfall || ctx.plain_cliff(g.art) ||
            s.nx < 0 || s.nz < 0 || s.nx >= w || s.nz >= gh) {
            return;
        }
        const std::size_t nidx = static_cast<std::size_t>(s.nz * w + s.nx);
        const std::uint64_t nb_rmask = cell_rim_mask[nidx];
        const std::int16_t nb_rlo = cell_rim_lo[nidx];
        int exposed_lo = -1;
        if (st.rmask != ~0ull && st.rlo >= 0 && st.H - st.rlo >= 2 && edge_has_carved(st.rmask, s.side)) {
            exposed_lo = st.rlo;
        }
        bool art_side = false;
        if (nb_rmask != ~0ull && nb_rlo >= 0 && st.H - nb_rlo >= 2 &&
            edge_has_carved(nb_rmask, opposite_side(s.side))) {
            exposed_lo = (exposed_lo < 0) ? nb_rlo : std::min<int>(exposed_lo, nb_rlo);
            art_side = cell_art_brow[nidx] != 0;
        }
        if (exposed_lo < 0) return;
        CliffColumn& cc = ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)];
        if (art_side) cc.art_brow = true;
        cc.kit = st.col_cave_kit >= 0 ? st.col_cave_kit : ctx.area_cliff_kit;
        cc.side_mask |= static_cast<std::uint8_t>(1u << s.bit);
        cc.side_lo[s.bit] = static_cast<std::int16_t>(exposed_lo);
        cc.grass_cap = tile_is_green_grass(st.ground_entry);
        const int fstep = static_cast<int>(
            std::lround(st.fade * static_cast<float>(HeightModel::kFrontierTiles)));
        if (fstep > cc.fade_step) {
            cc.fade_step = static_cast<std::uint8_t>(std::clamp(fstep, 0, HeightModel::kFrontierTiles));
        }
    }

    void detect_waterfall_masks(const CellTopState& st, const SideSpec& s, int neighbour,
                                unsigned* falls_mask, unsigned* over_falls_mask,
                                unsigned* fringe_mask) const {
        if (s.side != Side::South || st.H - neighbour < 3) return;
        for (const int bg : ctx.light_layers) {
            const bool ground_water = ctx.world.ground_light_layer(bg);
            const bool lip_wet = st.cell->entry[bg] != 0;
            int wet = 0, levels = 0;
            for (int level = neighbour; level < st.H; ++level) {
                const WorldCell* fc = nullptr;
                const auto it = ctx.faces.find(face_key(st.gx, st.gz, level));
                if (it != ctx.faces.end() && ctx.art[it->second]) {
                    fc = ctx.art[it->second];
                } else {
                    const int fy_art = art_row(st.gz, level);
                    if (fy_art >= 0 && fy_art < ctx.h && ctx.art[fy_art * w + st.gx] &&
                        hm.at(x0 + st.gx, y0 + fy_art).prop >= 0) {
                        fc = ctx.art[fy_art * w + st.gx];
                    }
                }
                if (!fc) continue;
                ++levels;
                if (fc->entry[bg] != 0) ++wet;
            }
            if (ground_water && lip_wet && wet >= 3 && wet * 3 >= levels * 2) *falls_mask |= 1u << bg;
            if (!ground_water && lip_wet && wet >= 3 && wet == st.H - neighbour) *over_falls_mask |= 1u << bg;
            if (!hm.indoors() && !ground_water && wet < st.H - neighbour) *fringe_mask |= 1u << bg;
        }
    }

    bool try_emit_cliff_kit_side(const CellTopState& st, const SideSpec& s, int raw_nb, int neighbour,
                                 bool bridge_abutment, bool is_waterfall, unsigned falls_mask,
                                 unsigned fringe_mask, bool cut_edge, float rim_fade) {
        const GridCell& g = *st.g;
        const bool stood_col = st.art_cell->stood;
        std::int16_t side_kit = -1;
        if (ctx.use_cliffs && !st.dark && !g.stair && !g.roof_side && !bridge_abutment &&
            !st.lit_exit && !is_waterfall && !ctx.plain_cliff(g.art) && st.H - neighbour >= 2) {
            int matched_levels = 0, face_levels = 0;
            for (int level = neighbour; level < st.H; ++level) {
                if (s.side == Side::South) {
                    const auto it = ctx.faces.find(face_key(st.gx, st.gz, level));
                    if (it != ctx.faces.end() && ctx.art[it->second]) {
                        ++face_levels;
                        const std::int16_t k = ctx.cell_cliff_kit(ctx.art[it->second]);
                        if (k >= 0) {
                            side_kit = k;
                            ++matched_levels;
                        }
                    }
                }
            }
            if (st.col_cave_kit >= 0) {
                side_kit = st.col_cave_kit;
            } else if (face_levels > 0) {
                if (matched_levels == 0) side_kit = hm.planned() && !stood_col ? ctx.area_cliff_kit : std::int16_t{-1};
            } else if (ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)].kit >= 0 ||
                       (!stood_col && ctx.area_cliff_kit >= 0)) {
                bool any_shown = raw_nb >= 0 || (cut_edge && rim_fade > 0.0f);
                for (int level = neighbour; !any_shown && level < st.H; ++level) {
                    any_shown = art_fade(ctx, st.gx, art_row(st.gz, level)) >= 1.0f;
                }
                if (any_shown) {
                    const std::int16_t existing_kit =
                        ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)].kit;
                    side_kit = existing_kit >= 0 ? existing_kit : ctx.area_cliff_kit;
                }
            }
        }
        if (side_kit < 0) return false;
        CliffColumn& cc = ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)];
        cc.kit = side_kit;
        cc.side_mask |= static_cast<std::uint8_t>(1u << s.bit);
        int cliff_lo = neighbour;
        if (raw_nb >= 0 && cliff_lo > 0 && is_slope_cell[static_cast<std::size_t>(s.nz * w + s.nx)]) {
            --cliff_lo;
        }
        cc.side_lo[s.bit] = static_cast<std::int16_t>(cliff_lo);
        cc.grass_cap = tile_is_green_grass(st.ground_entry);
        for (int level = neighbour; level < st.H; ++level) {
            const float yb = level * kCell, yt = yb + kCell;
            int face_art = -1;
            if (s.side == Side::South) {
                const auto it = ctx.faces.find(face_key(st.gx, st.gz, level));
                if (it != ctx.faces.end()) face_art = it->second;
            }
            const float side_fade = face_art >= 0
                ? art_fade(ctx, face_art % w, face_art / w)
                : (cut_edge ? rim_fade : art_fade(ctx, st.gx, art_row(st.gz, level)));
            const int fstep = static_cast<int>(
                std::lround(side_fade * static_cast<float>(HeightModel::kFrontierTiles)));
            if (fstep > cc.fade_step) {
                cc.fade_step = static_cast<std::uint8_t>(std::clamp(fstep, 0, HeightModel::kFrontierTiles));
            }
            if (face_art >= 0 && ctx.art[face_art]) {
                const WorldCell* fc = ctx.art[face_art];
                for (const int bg : ctx.light_layers) {
                    if (ctx.world.ground_light_layer(bg) && !(falls_mask & (1u << bg))) continue;
                    if (fringe_mask & (1u << bg)) continue;
                    if (const std::uint16_t e = fc->entry[bg]) {
                        if (light_occluded(fc, bg, 0, false, level)) continue;
                        push_side(ctx.out->light, s.side, st.fx, st.fz, yb, yt,
                                  std::max(cfg.light_lift, kCliffLightOffset), e, false,
                                  1.0f, 1.0f, side_fade);
                    }
                }
            }
        }
        return true;
    }

    void emit_face_art_level(const CellTopState& st, const SideSpec& s, int neighbour, int level,
                             float yb, float yt, float top_l, float top_r, bool foot, int face_art,
                             float side_fade, bool side_relief, bool is_waterfall,
                             unsigned falls_mask, unsigned fringe_mask) {
        std::vector<TileVertex>& v = ctx.out->vertices;
        const GridCell& g = *st.g;
        const bool stood_col = st.art_cell->stood;
        const WorldCell* fc = ctx.art[face_art];
        const bool stepped_flank =
            hm.indoors() && stood_col && (st.H - neighbour) >= 4 &&
            (top_at(st.gx - 1, st.gz) < st.H || top_at(st.gx + 1, st.gz) < st.H);
        if (!st.lit_exit && s.side == Side::South && stood_col && (st.H - neighbour) >= 4 &&
            (curved_corner_col(st.gx, st.gz, st.H) ||
             (level == st.H - 1 && curved_top_rim_black(st.gx, st.gz, st.H)) ||
             (stepped_flank && face_black_void(st.gx, st.gz, level)))) {
            const int wh = st.H - neighbour;
            if (const std::uint16_t plain_e = ctx.plain_wall_tile(wh, level)) {
                const float top_shade = cfg.face_art_shade;
                const float bottom_shade = foot ? top_shade * cfg.base_shade : top_shade;
                push_side(v, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f,
                          plain_e, true, bottom_shade, top_shade, side_fade, true);
                return;
            }
        }
        const bool building_wall =
            stood_col && !hm.indoors() && !g.stair && !g.roof_side && (st.H - neighbour) >= 3;
        if (building_wall) ctx.out->has_building_walls = true;
        const float top_shade = cfg.face_art_shade;
        const float bottom_shade = foot ? top_shade * cfg.base_shade : top_shade;
        std::uint16_t face_ground = ground_of(fc);
        bool face_replaced = false;
        if (ctx.ground_replace &&
            static_cast<std::size_t>(face_art) < ctx.ground_replace->size() &&
            (*ctx.ground_replace)[static_cast<std::size_t>(face_art)] != 0) {
            face_ground = (*ctx.ground_replace)[static_cast<std::size_t>(face_art)];
            face_replaced = true;
        }
        const ArtCell& face_ac = hm.at(x0 + face_art % w, y0 + face_art / w);
        const std::uint8_t face_hide = static_cast<std::uint8_t>(
            ((ctx.hide_layers && static_cast<std::size_t>(face_art) < ctx.hide_layers->size())
                 ? (*ctx.hide_layers)[static_cast<std::size_t>(face_art)]
                 : 0) |
            (face_ac.overhang >= 0 ? ctx.over_mask : 0));
        std::uint16_t face_under = 0;
        if (!ctx.under_layers.empty()) {
            bool face_front_opaque = false;
            if (ctx.tile_rgba) {
                for (const int bg : ctx.wall_layers) {
                    const std::uint16_t e = fc->entry[bg];
                    if (e && (face_hide & (1u << bg)) == 0 && ctx.opacity(e) == 64) {
                        face_front_opaque = true;
                        break;
                    }
                }
            }
            if (!face_front_opaque) {
                for (auto it = ctx.under_layers.rbegin(); it != ctx.under_layers.rend(); ++it) {
                    const std::uint16_t ue = fc->entry[*it];
                    if (ue && (face_hide & (1u << *it)) == 0) {
                        face_under = ue;
                        break;
                    }
                }
            }
        }
        float outward = cfg.face_offset;
        int flat_wall_bg = -1;
        if (!fc->entry[ctx.ground] && !face_replaced && !face_under && hm.indoors() && ctx.tile_rgba) {
            for (auto it = ctx.wall_layers.rbegin(); it != ctx.wall_layers.rend(); ++it) {
                const int bg = *it;
                const std::uint16_t e = fc->entry[bg];
                if (e && (face_hide & (1u << bg)) == 0 && ctx.opacity(e) == 64) {
                    face_ground = e;
                    flat_wall_bg = bg;
                    break;
                }
            }
        }
        if (face_under && !fc->entry[ctx.ground] && !face_replaced) {
            push_side(v, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f, face_under, true,
                      bottom_shade, top_shade, side_fade, false, building_wall);
        } else if (face_under && ctx.opacity(face_ground) < 64) {
            push_side(v, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f, face_under, true,
                      bottom_shade, top_shade, side_fade, false, building_wall);
            push_side(v, s.side, st.fx, st.fz, yb, top_l, top_r, outward, face_ground, false,
                      bottom_shade, top_shade, side_fade, false, building_wall);
            outward += cfg.face_offset;
        } else if (!open_room || ctx.opacity(face_ground) == 64) {
            push_side(v, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f, face_ground, true,
                      bottom_shade, top_shade, side_fade, false, building_wall);
        } else if (face_ground) {
            push_side(v, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f, face_ground, false,
                      bottom_shade, top_shade, side_fade, false, building_wall);
        }
        bool emitted_wall_relief = false;
        for (const int bg : ctx.wall_layers) {
            if (bg == flat_wall_bg) continue;
            const std::uint16_t e = fc->entry[bg];
            if (!e || (face_hide & (1u << bg)) != 0) continue;
            if (side_relief && !ctx.is_animated(e)) {
                const ReliefFrame frame{Vec3{st.fx, yt, st.fz + kCell}, Vec3{1, 0, 0},
                                        Vec3{0, -1, 0}, Vec3{0, 0, 1}};
                emit_relief(v, ctx.tile_px(e), e, frame, outward, top_shade,
                            top_shade * cfg.relief_side_shade, side_fade, false, building_wall);
                emitted_wall_relief = true;
            } else {
                push_side(v, s.side, st.fx, st.fz, yb, top_l, top_r, outward, e, false,
                          bottom_shade, top_shade, side_fade, false, building_wall);
            }
            outward += cfg.face_offset;
        }
        for (const int bg : ctx.light_layers) {
            if (ctx.world.ground_light_layer(bg) && !(falls_mask & (1u << bg))) continue;
            if (fringe_mask & (1u << bg)) continue;
            if (const std::uint16_t e = fc->entry[bg]) {
                if (!hm.indoors() && light_occluded(fc, bg, face_hide, false, level)) continue;
                const float lip = (is_waterfall && level == st.H - 1) ? cfg.light_lift : 0.0f;
                const float light_off =
                    (hm.indoors() && !is_waterfall && !emitted_wall_relief)
                        ? outward + cfg.face_offset
                        : cfg.light_lift;
                push_side(ctx.out->light, s.side, st.fx, st.fz, yb, top_l + lip, top_r + lip,
                          light_off, e, false, 1.0f, 1.0f, side_fade);
            }
        }
    }

    void emit_plain_side_level(const CellTopState& st, const SideSpec& s, int neighbour, int level,
                               float yb, float yt, float top_l, float top_r, bool foot,
                               float side_fade, bool side_relief) {
        const GridCell& g = *st.g;
        const ArtCell& art_cell = *st.art_cell;
        std::uint16_t r = 0;
        if (g.roof_side && level >= g.roof_from) {
            r = g.roof_side;
        } else if (art_cell.stood || art_cell.given) {
            const int wh = st.H - neighbour;
            const std::uint16_t plain_e = ctx.plain_wall_tile(wh, level - art_cell.ground);
            const auto pit = ctx.faces.find(face_key(st.gx, st.gz, level));
            const bool walkable_face =
                pit != ctx.faces.end() && ctx.world.has_walk() &&
                ctx.world.walk(x0 + pit->second % w, y0 + pit->second / w) == Walk::Open;
            const bool use_plain =
                s.side == Side::North || g.fill || art_cell.given ||
                (hm.indoors() && st.H - neighbour >= 4 && !walkable_face);
            r = use_plain && plain_e ? plain_e : front_tile(st.gx, st.gz, level);
            if (!r && plain_e && (hm.indoors() || hm.planned())) r = plain_e;
            if (!r) {
                for (auto bg = ctx.wall_layers.rbegin(); bg != ctx.wall_layers.rend(); ++bg) {
                    const std::uint16_t e = st.cell->entry[*bg];
                    if (e && (st.orig_lifted & (1u << *bg)) == 0) {
                        r = e;
                        break;
                    }
                }
                if (!r) r = st.ground_entry;
            }
        }
        if (!r) r = rock_tile(st.gx, st.gz, level);
        const float bottom_shade = foot ? s.shade * cfg.base_shade : s.shade;
        push_side(ctx.out->vertices, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f, r, true,
                  bottom_shade, s.shade, side_fade, true);
        if (side_relief && !ctx.is_animated(r)) {
            emit_relief(ctx.out->vertices, ctx.tile_px(r), r, side_frame(s.side, st.fx, st.fz, yt),
                        cfg.face_offset, s.shade, s.shade * cfg.relief_side_shade, side_fade, false);
        }
    }

    void emit_cell_sides(const CellTopState& st) {
        const GridCell& g = *st.g;
        const ArtCell& art_cell = *st.art_cell;
        const SideSpec sides[4] = {
            {Side::South, st.gx, st.gz + 1, cfg.south_shade, 0},
            {Side::North, st.gx, st.gz - 1, cfg.north_shade, 1},
            {Side::East, st.gx + 1, st.gz, cfg.east_shade, 2},
            {Side::West, st.gx - 1, st.gz, cfg.west_shade, 3},
        };
        const bool stood_col = art_cell.stood;
        const bool bridge_abutment =
            art_cell.prop >= 0 &&
            art_cell.prop < static_cast<int>(hm.prop_clears().size()) &&
            hm.prop_clears()[static_cast<std::size_t>(art_cell.prop)].has_span;
        bool col_waterfall = false;
        for (const auto& s : sides) {
            if ((g.hide_sides & (1u << static_cast<int>(s.side))) != 0) continue;
            const bool sculpted = is_rock_slope(s.nx, s.nz);
            if (sculpted && !stood_col) continue;
            const int raw_nb = sculpted ? std::min<int>(top_at(s.nx, s.nz), art_cell.ground) : top_at(s.nx, s.nz);
            if (raw_nb < 0 && cfg.over_clouds) continue;
            if (raw_nb < 0 && !hm.indoors() && handle_open_seam_side(st, s, bridge_abutment)) continue;
            const int neighbour = std::max(0, raw_nb);
            if (neighbour >= st.H) {
                mark_carved_rim_side(st, s, bridge_abutment, col_waterfall);
                continue;
            }
            const bool own_top = raw_nb == top_at(s.nx, s.nz);
            if (raw_nb >= 0 && (own_top || st.H - neighbour == 1) && goes_on(st.gx, st.gz, s.nx, s.nz)) {
                const std::size_t self_idx = static_cast<std::size_t>(st.gz * w + st.gx);
                const std::size_t nb_idx = static_cast<std::size_t>(s.nz * w + s.nx);
                if (is_slope_cell[self_idx] || is_slope_cell[nb_idx]) continue;
            }
            float edge_yt_l = st.fy, edge_yt_r = st.fy;
            if (st.sloped_top) {
                switch (s.side) {
                    case Side::South: edge_yt_l = st.y_sw; edge_yt_r = st.y_se; break;
                    case Side::North: edge_yt_l = st.y_ne; edge_yt_r = st.y_nw; break;
                    case Side::East:  edge_yt_l = st.y_se; edge_yt_r = st.y_ne; break;
                    case Side::West:  edge_yt_l = st.y_nw; edge_yt_r = st.y_sw; break;
                }
            }
            unsigned falls_mask = 0, over_falls_mask = 0, fringe_mask = 0;
            detect_waterfall_masks(st, s, neighbour, &falls_mask, &over_falls_mask, &fringe_mask);
            const bool is_waterfall = (falls_mask | over_falls_mask) != 0;
            if (is_waterfall) {
                col_waterfall = true;
                if (ctx.use_cliffs) {
                    CliffColumn& cc = ctx.cliff_field->cols[static_cast<std::size_t>(st.gz * w + st.gx)];
                    cc.kit = -1;
                    cc.side_mask = 0;
                    cc.rim_mask = ~0ull;
                    cc.rim_lo = -1;
                }
            }
            const bool cut_edge = hm.indoors() && raw_nb < 0;
            const float rim_fade = cut_edge && g.over_art >= 0
                ? art_fade(ctx, g.over_art % w, g.over_art / w) : st.fade;
            if (try_emit_cliff_kit_side(st, s, raw_nb, neighbour, bridge_abutment, is_waterfall,
                                        falls_mask, fringe_mask, cut_edge, rim_fade)) {
                continue;
            }
            int cast_lo = -1, cast_hi = -1;
            auto flush_shadow_run = [&]() {
                if (cast_lo >= 0 && cast_hi > cast_lo) {
                    push_side_shadow(ctx.out->shadow_casters, s.side, st.fx, st.fz,
                                     static_cast<float>(cast_lo) * kCell,
                                     static_cast<float>(cast_hi) * kCell);
                }
                cast_lo = cast_hi = -1;
            };
            for (int level = neighbour; level < st.H; ++level) {
                const float yb = level * kCell, yt = yb + kCell;
                const float top_l = (st.sloped_top && level == st.H - 1) ? edge_yt_l : yt;
                const float top_r = (st.sloped_top && level == st.H - 1) ? edge_yt_r : yt;
                const bool foot = level == neighbour;
                int face_art = -1;
                if (s.side == Side::South) {
                    const auto it = ctx.faces.find(face_key(st.gx, st.gz, level));
                    if (it != ctx.faces.end()) {
                        face_art = it->second;
                    } else if (is_waterfall) {
                        const int fy_art = art_row(st.gz, level);
                        if (fy_art >= 0 && fy_art < ctx.h && ctx.art[fy_art * w + st.gx] &&
                            hm.at(x0 + st.gx, y0 + fy_art).prop >= 0) {
                            face_art = fy_art * w + st.gx;
                        }
                    }
                }
                const float side_fade = face_art >= 0
                    ? art_fade(ctx, face_art % w, face_art / w)
                    : art_fade(ctx, st.gx, art_row(st.gz, level));
                const bool side_relief = !st.lit_exit && st.relief && side_fade > 0.66f;
                if (open_room && art_cell.given && (s.side != Side::South || face_art < 0)) {
                    const std::uint16_t e = static_cast<std::size_t>(level) < free_wall.size()
                                                ? free_wall[static_cast<std::size_t>(level)]
                                                : 0;
                    if (e && s.side != Side::South) {
                        push_side(ctx.out->vertices, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f, e,
                                  false, s.shade, s.shade, side_fade, true);
                    }
                    flush_shadow_run();
                    continue;
                }
                if (face_art >= 0 && ctx.art[face_art]) {
                    emit_face_art_level(st, s, neighbour, level, yb, yt, top_l, top_r, foot, face_art,
                                        side_fade, side_relief, is_waterfall, falls_mask, fringe_mask);
                } else if (g.stair || (st.slope && st.H - neighbour == 1)) {
                    push_side(ctx.out->vertices, s.side, st.fx, st.fz, yb, top_l, top_r, 0.0f,
                              st.ground_entry, true, cfg.top_shade, cfg.top_shade, side_fade);
                } else if (top_at(s.nx, s.nz) < 0 && side_fade < 1.0f) {
                    flush_shadow_run();
                    continue;
                } else {
                    emit_plain_side_level(st, s, neighbour, level, yb, yt, top_l, top_r, foot,
                                          side_fade, side_relief);
                }
                if (!st.dark && side_fade >= 0.5f) {
                    if (cast_lo < 0) cast_lo = level;
                    cast_hi = level + 1;
                } else {
                    flush_shadow_run();
                }
            }
            flush_shadow_run();
        }
    }

    void emit_cell(int gx, int gz) {
        const GridCell& g = ctx.at(gx, gz);
        if (g.top < 0 || g.art < 0 || g.round || g.rock_slope) return;
        const WorldCell* cell = ctx.art[g.art];
        if (!cell) return;
        const ArtCell& art_cell = hm.at(x0 + g.art % w, y0 + g.art / w);
        if (art_cell.bare || ctx.bridge_air(g.art)) return;

        CellTopState st;
        st.g = &g;
        st.cell = cell;
        st.art_cell = &art_cell;
        st.gx = gx;
        st.gz = gz;
        st.H = g.top;
        st.over_cell = (g.over_art >= 0 && static_cast<std::size_t>(g.over_art) < ctx.art.size())
                           ? ctx.art[static_cast<std::size_t>(g.over_art)]
                           : nullptr;
        const unsigned tree_art = art_cell.tree_layers;
        const std::uint8_t extra_hide =
            (ctx.hide_layers && static_cast<std::size_t>(g.art) < ctx.hide_layers->size())
                ? (*ctx.hide_layers)[static_cast<std::size_t>(g.art)]
                : 0;
        const std::uint8_t spill_hide =
            (!g.fill && static_cast<std::size_t>(g.art) < cliff_spill_hide.size())
                ? cliff_spill_hide[static_cast<std::size_t>(g.art)]
                : 0;
        const unsigned prop_ov =
            art_cell.prop_overlay_clear ? (~((1u << ctx.ground) | (art_cell.border ? ctx.over_mask : 0u)) & 0x0Fu) : 0u;
        st.lifted = art_cell.prop >= 0
                        ? 0xFFu
                        : (tree_art | art_cell.eave_layers | extra_hide | spill_hide | prop_ov);
        if (g.hide_over) st.lifted |= ctx.over_mask;
        if (g.only_over) st.lifted |= (~ctx.over_mask & 0x0Fu);
        if (st.over_cell) st.lifted &= ~ctx.over_mask;
        st.orig_lifted = st.lifted;
        st.dark = art_cell.outside && !g.uncover_outside;
        if (art_cell.gone || (st.dark && (sharp_edge || unpainted(*cell))) ||
            (open_room && behind_free_wall(g, gx, gz))) {
            return;
        }
        st.slope = art_cell.slope || g.slope_ramp;
        st.lod = std::max(std::abs(x0 + gx - ctx.focus_x),
                          std::max({0, y0 + art_row(gz, st.H) - ctx.focus_y, ctx.focus_y - (y0 + gz)}));
        if (st.lod > cfg.mesh_radius) return;

        st.fx = gx * kCell;
        st.fz = gz * kCell;
        st.fy = st.H * kCell;
        st.y_nw = corner_height(gx, gz, gx, gz);
        st.y_ne = corner_height(gx, gz, gx + 1, gz);
        st.y_se = corner_height(gx, gz, gx + 1, gz + 1);
        st.y_sw = corner_height(gx, gz, gx, gz + 1);
        st.sloped_top = (st.y_nw != st.fy || st.y_ne != st.fy || st.y_se != st.fy || st.y_sw != st.fy);
        st.fade = cell_fade(gx, gz, st.H);
        st.f_nw = corner_fade(gx, gz, -1, -1, st.H);
        st.f_ne = corner_fade(gx, gz, 1, -1, st.H);
        st.f_se = corner_fade(gx, gz, 1, 1, st.H);
        st.f_sw = corner_fade(gx, gz, -1, 1, st.H);
        auto higher_ao = [&](int nx, int nz) {
            const int nt = top_at(nx, nz);
            if (nt <= st.H) return false;
            return !(st.sloped_top && goes_on(gx, gz, nx, nz));
        };
        st.a_nw = ao(higher_ao(gx - 1, gz), higher_ao(gx, gz - 1), higher_ao(gx - 1, gz - 1));
        st.a_ne = ao(higher_ao(gx + 1, gz), higher_ao(gx, gz - 1), higher_ao(gx + 1, gz - 1));
        st.a_se = ao(higher_ao(gx + 1, gz), higher_ao(gx, gz + 1), higher_ao(gx + 1, gz + 1));
        st.a_sw = ao(higher_ao(gx - 1, gz), higher_ao(gx, gz + 1), higher_ao(gx - 1, gz + 1));
        if (st.sloped_top) {
            const float dy_x = 0.5f * ((st.y_ne - st.y_nw) + (st.y_se - st.y_sw));
            const float dy_z = 0.5f * ((st.y_sw - st.y_nw) + (st.y_se - st.y_ne));
            const Vec3 n = normalize(Vec3{-dy_x, kCell, -dy_z});
            const float ndotl = dot(n, normalize(Vec3{-0.45f, 0.85f, -0.25f}));
            st.slope_shade = std::clamp(0.86f + 0.16f * ndotl, 0.80f, 1.03f);
        }
        st.quad_flip = st.sloped_top
                           ? (std::abs(st.y_nw - st.y_se) > std::abs(st.y_ne - st.y_sw))
                           : (st.a_nw + st.a_se > st.a_ne + st.a_sw);

        st.ground_entry = ground_of(cell);
        bool replaced_ground = false;
        if (ctx.ground_replace && static_cast<std::size_t>(g.art) < ctx.ground_replace->size() &&
            (*ctx.ground_replace)[static_cast<std::size_t>(g.art)] != 0) {
            st.ground_entry = (*ctx.ground_replace)[static_cast<std::size_t>(g.art)];
            replaced_ground = true;
        } else if ((tree_art & (1u << ctx.ground)) != 0 || (tree_art != 0 && one_colour(st.ground_entry))) {
            const std::uint16_t plain =
                art_cell.tree >= 0 && art_cell.tree < static_cast<int>(hm.trees().size())
                    ? hm.trees()[static_cast<std::size_t>(art_cell.tree)].plain_ground
                    : 0;
            st.ground_entry = plain ? plain : ctx.out->filler_entry;
        }
        const bool ridge = hm.overlook() && !st.sloped_top && !g.slope_ramp && !g.stair &&
            !art_cell.stood && art_cell.prop < 0 && art_cell.tree < 0 &&
            ctx.world.walk(x0 + g.art % w, y0 + g.art / w) == Walk::Blocked &&
            ctx.kit_has_sand_cap(ctx.cell_cliff_kit(cell)) &&
            (st.H > 0 || (cell->entry[ctx.ground] && !tile_is_green_grass(st.ground_entry)));
        const bool void_edge = (rock_at(g.art) & kVoidEdge) != 0;
        const bool rock_overlay = st.H > 0 && (rock_at(g.art) & kRockOverlay) != 0 &&
            !art_cell.stood && art_cell.prop < 0 && art_cell.tree < 0 &&
            (art_cell.kind == ArtCell::Ground || art_cell.kind == ArtCell::Deco);
        if ((art_cell.flat_ground || ridge || void_edge || rock_overlay) && !replaced_ground) {
            if (const std::uint16_t repl = sample_flat_ground(gx, gz, st.H, ridge, void_edge, rock_overlay)) {
                st.ground_entry = repl;
                replaced_ground = true;
                st.lifted |= 0x0Fu;
            }
        }
        const bool stepped_top_black =
            hm.indoors() && art_cell.stood && st.H >= 4 &&
            (top_at(gx - 1, gz) < st.H || top_at(gx + 1, gz) < st.H) &&
            (!st.ground_entry || tile_black_px(st.ground_entry) >= 16);
        const bool curved_wall_top =
            hm.indoors() && art_cell.stood && st.H >= 4 &&
            (g.fill || curved_corner_col(gx, gz, st.H) || curved_top_rim_black(gx, gz, st.H) ||
             stepped_top_black);
        if (curved_wall_top && !replaced_ground && !(g.only_over && st.over_cell)) {
            const int wh = art_cell.lift - art_cell.base;
            std::uint16_t cap_e = 0;
            for (int lv = st.H - 1; lv >= std::max(0, st.H - 3); --lv) {
                const std::uint16_t cand = ctx.plain_wall_tile(wh, lv);
                if (cand && tile_black_px(cand) < 20) {
                    cap_e = cand;
                    break;
                }
            }
            if (!cap_e) cap_e = ctx.plain_wall_tile(wh, st.H - 2);
            if (!cap_e) cap_e = ctx.plain_wall_tile(wh, st.H - 1);
            if (cap_e) {
                st.ground_entry = cap_e;
                replaced_ground = true;
                st.lifted |= 0x0Fu;
            }
        }
        if ((st.dark || (art_cell.stood && !cell->entry[ctx.ground])) && !replaced_ground) {
            for (int bg = 0; bg < 4; ++bg) {
                if (!ctx.world.world_layer(bg) || ctx.world.light_layer(bg) || !cell->entry[bg]) continue;
                st.ground_entry = cell->entry[bg];
                break;
            }
        }
        st.rmask = cell_rim_mask[static_cast<std::size_t>(gz * w + gx)];
        st.rlo = cell_rim_lo[static_cast<std::size_t>(gz * w + gx)];
        st.lit_exit = art_cell.lit_exit;
        if (ctx.use_cliffs) {
            CliffColumn& cc = ctx.cliff_field->cols[static_cast<std::size_t>(gz * w + gx)];
            if (art_cell.lit_exit) {
                cc.keep_clear = true;
                if (gz + 1 < gh) {
                    ctx.cliff_field->cols[static_cast<std::size_t>((gz + 1) * w + gx)].keep_clear = true;
                }
            }
            cc.rim_mask = st.rmask;
            cc.rim_lo = st.rlo;
            cc.art_brow = cell_art_brow[static_cast<std::size_t>(gz * w + gx)] != 0;
            cc.fringe = cell_fringe[static_cast<std::size_t>(gz * w + gx)];
        }
        st.col_cave_kit = detect_cell_cave_kit(st);
        st.sand_top = apply_sand_top(st, ridge, rock_overlay, replaced_ground);
        st.ground_entry = sample_rim_plateau_ground(st, cell->entry[ctx.ground]);

        emit_cell_top_art(st, replaced_ground);
        emit_cell_light_layers(st);
        emit_cell_sides(st);
    }

    void emit_cells() {
        ctx.out->vertices.reserve(static_cast<std::size_t>(w * gh) * 9);
        for (int gz = 0; gz < gh; ++gz) {
            for (int gx = 0; gx < w; ++gx) emit_cell(gx, gz);
        }
    }

    void adopt_adjacent_cave_kits(std::vector<CliffColumn>& cols) const {
        for (int pass = 0; pass < 3; ++pass) {
            bool changed = false;
            for (int gz = 0; gz < gh; ++gz) {
                for (int gx = 0; gx < w; ++gx) {
                    CliffColumn& c = cols[static_cast<std::size_t>(gz * w + gx)];
                    if (c.kit < 0 || ctx.is_cave_kit(c.kit) || c.top < 6) continue;
                    bool has_non_cave_face = false;
                    for (int lv = 0; lv < c.top; ++lv) {
                        const auto fit = ctx.faces.find(face_key(gx, gz, lv));
                        if (fit == ctx.faces.end() || !ctx.art[fit->second]) continue;
                        const std::int16_t fk = ctx.cell_cliff_kit(ctx.art[fit->second]);
                        if (fk >= 0 && !ctx.is_cave_kit(fk)) {
                            has_non_cave_face = true;
                            break;
                        }
                    }
                    if (has_non_cave_face) continue;
                    std::int16_t nb_cave = -1;
                    const int dirs[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
                    for (const auto& d : dirs) {
                        const int nx = gx + d[0], nz = gz + d[1];
                        if (nx < 0 || nz < 0 || nx >= w || nz >= gh) continue;
                        const CliffColumn& nc = cols[static_cast<std::size_t>(nz * w + nx)];
                        if (nc.kit >= 0 && ctx.is_cave_kit(nc.kit) && std::abs(nc.top - c.top) <= 5) {
                            nb_cave = nc.kit;
                            break;
                        }
                    }
                    if (nb_cave >= 0) {
                        c.kit = nb_cave;
                        c.full_cap = true;
                        changed = true;
                    }
                }
            }
            if (!changed) break;
        }
    }

    void smooth_cave_rim_spikes(std::vector<CliffColumn>& cols) const {
        std::vector<std::int16_t> orig_top(cols.size(), -1);
        for (std::size_t i = 0; i < cols.size(); ++i) orig_top[i] = cols[i].top;
        for (int pass = 0; pass < 2; ++pass) {
            std::vector<std::int16_t> next_top(cols.size(), -1);
            for (std::size_t i = 0; i < cols.size(); ++i) next_top[i] = cols[i].top;
            for (int gz = 0; gz < gh; ++gz) {
                for (int gx = 0; gx < w; ++gx) {
                    const std::size_t idx = static_cast<std::size_t>(gz * w + gx);
                    const CliffColumn& c = cols[idx];
                    if (!c.full_cap || !ctx.is_cave_kit(c.kit) || c.top < 8) continue;
                    int nb_h[25];
                    int n = 0;
                    for (int dz = -2; dz <= 2; ++dz) {
                        for (int dx = -2; dx <= 2; ++dx) {
                            const int nx = gx + dx, nz = gz + dz;
                            if (nx < 0 || nz < 0 || nx >= w || nz >= gh) continue;
                            const CliffColumn& nc = cols[static_cast<std::size_t>(nz * w + nx)];
                            if (nc.full_cap && ctx.is_cave_kit(nc.kit) && nc.top >= 6) nb_h[n++] = nc.top;
                        }
                    }
                    if (n >= 3) {
                        std::sort(nb_h, nb_h + n);
                        const int med = nb_h[n / 2];
                        if (c.top > med + 1) {
                            next_top[idx] = static_cast<std::int16_t>(std::max(8, med + 1));
                        }
                    }
                }
            }
            for (std::size_t i = 0; i < cols.size(); ++i) {
                if (cols[i].full_cap && ctx.is_cave_kit(cols[i].kit)) {
                    cols[i].top = std::min(orig_top[i], next_top[i]);
                }
            }
        }
    }

    std::vector<std::uint8_t> expand_cave_backing_ring(std::vector<CliffColumn>& cols) const {
        constexpr int kBackingDepth = 3;
        std::vector<std::uint8_t> ring(cols.size(), 0);
        for (std::size_t i = 0; i < cols.size(); ++i) {
            if (cols[i].full_cap && ctx.is_cave_kit(cols[i].kit) && cols[i].top > 0) ring[i] = 1;
        }
        const int expand_dirs[3][2] = {{0, -1}, {-1, 0}, {1, 0}};  // N, W, E
        for (int r = 1; r <= kBackingDepth; ++r) {
            std::vector<std::uint8_t> next_ring = ring;
            for (int gz = 0; gz < gh; ++gz) {
                for (int gx = 0; gx < w; ++gx) {
                    const std::size_t idx = static_cast<std::size_t>(gz * w + gx);
                    if (ring[idx] != 0 || cols[idx].top >= 0 || ctx.at(gx, gz).top >= 0) continue;
                    int best_top = -1;
                    std::int16_t best_kit = -1;
                    std::uint8_t best_fade = 0;
                    for (const auto& d : expand_dirs) {
                        const int sx = gx - d[0], sz = gz - d[1];
                        if (sx < 0 || sz < 0 || sx >= w || sz >= gh) continue;
                        const std::size_t sidx = static_cast<std::size_t>(sz * w + sx);
                        if (ring[sidx] != static_cast<std::uint8_t>(r)) continue;
                        if (cols[sidx].top > best_top) {
                            best_top = cols[sidx].top;
                            best_kit = cols[sidx].kit;
                            best_fade = cols[sidx].fade_step;
                        }
                    }
                    if (best_top > 0 && best_kit >= 0) {
                        CliffColumn& dst = cols[idx];
                        dst.top = static_cast<std::int16_t>(best_top);
                        dst.kit = best_kit;
                        dst.full_cap = true;
                        dst.fade_step = best_fade;
                        next_ring[idx] = static_cast<std::uint8_t>(r + 1);
                    }
                }
            }
            ring = std::move(next_ring);
        }
        return ring;
    }

    void close_cave_wall_slits(std::vector<CliffColumn>& cols, std::vector<std::uint8_t>& ring) const {
        constexpr int kMaxGap = 2;
        const auto cave_col = [&](int gx, int gz) {
            const CliffColumn& c = cols[static_cast<std::size_t>(gz * w + gx)];
            return c.full_cap && ctx.is_cave_kit(c.kit) && c.top > 0;
        };
        const auto walkable = [&](int gx, int gz) {
            const GridCell& g = ctx.at(gx, gz);
            if (g.top < 0 || g.art < 0) return false;
            const int wx = ctx.x0 + g.art % w, wy = ctx.y0 + g.art / w;
            return ctx.world.walk(wx, wy) != Walk::Blocked;
        };
        std::vector<CliffColumn> closed = cols;
        std::vector<std::uint8_t> closed_ring = ring;
        for (int gz = 0; gz < gh; ++gz) {
            for (int gx = 1; gx + 1 < w; ++gx) {
                const std::size_t idx = static_cast<std::size_t>(gz * w + gx);
                if (cave_col(gx, gz) || cols[idx].kit >= 0 || walkable(gx, gz)) continue;
                const auto find_side = [&](int dir, int& sx, int& sz) {
                    for (int d = 1; d <= kMaxGap; ++d) {
                        const int nx = gx + dir * d;
                        if (nx < 0 || nx >= w) return false;
                        for (const int dz : {0, 1, -1}) {
                            const int nz = gz + dz;
                            if (nz < 0 || nz >= gh || !cave_col(nx, nz)) continue;
                            sx = nx;
                            sz = nz;
                            return true;
                        }
                    }
                    return false;
                };
                int left = -1, right = -1, lz = gz, rz = gz;
                if (!find_side(-1, left, lz) || !find_side(1, right, rz) || right - left - 1 > kMaxGap) {
                    continue;
                }
                const CliffColumn& lc = cols[static_cast<std::size_t>(lz * w + left)];
                const CliffColumn& rc = cols[static_cast<std::size_t>(rz * w + right)];
                CliffColumn& dst = closed[idx];
                const CliffColumn& src = lc.top <= rc.top ? lc : rc;
                dst.top = src.top;
                dst.kit = src.kit;
                dst.full_cap = true;
                dst.fade_step = std::max(lc.fade_step, rc.fade_step);
                dst.side_mask = 0x0F;
                closed_ring[idx] = 2;
            }
        }
        cols = std::move(closed);
        ring = std::move(closed_ring);
    }

    void recompute_cave_side_exposure(std::vector<CliffColumn>& cols,
                                      const std::vector<std::uint8_t>& ring) const {
        const int s_dir[4][2] = {{0, 1}, {0, -1}, {1, 0}, {-1, 0}};  // S, N, E, W
        for (int gz = 0; gz < gh; ++gz) {
            for (int gx = 0; gx < w; ++gx) {
                const std::size_t idx = static_cast<std::size_t>(gz * w + gx);
                CliffColumn& c = cols[idx];
                if (ring[idx] == 0) continue;
                const bool is_backing = ring[idx] > 1;
                for (int s = 0; s < 4; ++s) {
                    const int nx = gx + s_dir[s][0], nz = gz + s_dir[s][1];
                    const int nt = (nx >= 0 && nz >= 0 && nx < w && nz < gh)
                                       ? cols[static_cast<std::size_t>(nz * w + nx)].top
                                       : -1;
                    if (nt >= c.top) {
                        c.side_mask &= static_cast<std::uint8_t>(~(1u << s));
                    } else if (is_backing || (c.side_mask & (1u << s)) != 0) {
                        const int lo = std::max(0, nt);
                        if (c.top - lo >= 2) {
                            c.side_mask |= static_cast<std::uint8_t>(1u << s);
                            c.side_lo[s] = static_cast<std::int16_t>(lo);
                        } else {
                            c.side_mask &= static_cast<std::uint8_t>(~(1u << s));
                        }
                    }
                }
            }
        }
    }

    // Post-pass for 3D cave-wall kits: smooth lone tall rim spikes and thicken
    // standing cave walls 3 tiles into adjacent empty void (N/W/E).
    void thicken_cave_walls() {
        if (!ctx.use_cliffs || !ctx.cliff_kits) return;
        std::vector<CliffColumn>& cols = ctx.cliff_field->cols;
        bool any_cave = false;
        for (const CliffColumn& c : cols) {
            if (c.full_cap && ctx.is_cave_kit(c.kit)) {
                any_cave = true;
                break;
            }
        }
        if (!any_cave) return;
        adopt_adjacent_cave_kits(cols);
        smooth_cave_rim_spikes(cols);
        std::vector<std::uint8_t> ring = expand_cave_backing_ring(cols);
        close_cave_wall_slits(cols, ring);
        recompute_cave_side_exposure(cols, ring);
    }
};

}  // namespace

bool of_a_lamp(const TerrainBuildCtx& ctx, int art, std::uint16_t light) {
    constexpr int kColour = 24;  // of 255, on average: daylight and the light of a room are grey
    if (!ctx.tile_rgba || art < 0) return false;
    const int wx = ctx.x0 + art % ctx.w, wy = ctx.y0 + art / ctx.w;
    const auto lit = [&](const PropClear& pc) {
        return pc.glow > 0 && wx >= pc.x0 - pc.glow && wx <= pc.x1 + pc.glow && wy >= pc.y0 - pc.glow && wy <= pc.y1 + pc.glow;
    };
    if (std::none_of(ctx.hm.prop_clears().begin(), ctx.hm.prop_clears().end(), lit)) return false;
    const std::uint8_t* px = ctx.tile_px(light);
    int colour = 0, seen = 0;
    for (int i = 0; i < 64; ++i, px += 4) {
        const auto [least, most] = std::minmax({px[0], px[1], px[2]});
        colour += px[3] != 0 ? most - least : 0;
        seen += px[3] != 0 && most > 0 ? 1 : 0;
    }
    return colour > kColour * seen;
}

void emit_columns(TerrainBuildCtx& ctx) {
    prepare_cave(ctx);
    ColumnEmitter e(ctx);
    const bool projected = !ctx.hm.planned();
    e.find_ground_levels();
    e.find_free_wall();
    e.cut_open_border();
    e.find_smooth_slopes();
    if (projected) e.carve_rim_masks();
    else e.lay_slopes_and_water();
    if (!projected) {
        e.hang_slope_skirts();
        e.lay_decks();
        e.darken_inside();
        e.lay_ground_under_walls();
        e.lay_ground_under_cliffs();
    }
    e.emit_cells();
    if (ctx.cave()) raise_cave(ctx);
    else e.thicken_cave_walls();
    e.lower_cliff_origin();
}

}  // namespace log2v::detail
