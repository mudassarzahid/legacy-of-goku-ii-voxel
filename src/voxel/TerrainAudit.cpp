#include "voxel/TerrainAudit.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstddef>
#include <unordered_set>

#include "voxel/TerrainInternal.h"

namespace log2v {
namespace {

// A barrier may stand one cell past the edge it explains.
constexpr int kReach = 2;
// A wall or drop the player sees, and one he could not step over (tiles).
constexpr float kVisibleStep = 1.0f, kCliffStep = 2.0f;
// The same at the middle of a cell of sculpted rock, which starts at his feet.
constexpr float kSlopeStep = 0.4f;
// A cell reads as cliff rock from this many of its 64 pixels.
constexpr int kRockPixels = 13;
// Rows a blast flies up the foot of a rising wall (3, or 4 on a slant). A
// deeper strip is a low obstacle it passes over.
constexpr int kMaxBlastStrip = 4;

struct Dir {
    int dx, dy;
};
constexpr std::array<Dir, 4> kDirs{{{0, -1}, {0, 1}, {-1, 0}, {1, 0}}};

class Auditor {
public:
    explicit Auditor(const TerrainAuditInput& input) : in_(input) {
        for (const auto& foot : in_.tree_feet) {
            // A trunk stops him on its own row and up to three behind it.
            for (int dy = -3; dy < 2; ++dy) {
                for (int dx = -2; dx < 2; ++dx) near_tree_.insert(key(foot[0] + dx, foot[1] + dy));
            }
        }
    }

    TerrainAudit run() {
        for (int wy = in_.y0; wy < in_.y1; ++wy) {
            for (int wx = in_.x0; wx < in_.x1; ++wx) {
                if (standable(wx, wy)) audit_cell(wx, wy);
            }
        }
        count_tops();
        return out_;
    }

private:
    static std::int64_t key(int x, int y) {
        return (static_cast<std::int64_t>(x) << 32) ^ static_cast<std::uint32_t>(y);
    }
    bool in_map(int wx, int wy) const { return wx >= in_.x0 && wy >= in_.y0 && wx < in_.x1 && wy < in_.y1; }
    bool open(int wx, int wy) const { return in_map(wx, wy) && in_.world.walk(wx, wy) == Walk::Open; }
    bool standable(int wx, int wy) const {
        return open(wx, wy) && in_.heights.inside(wx, wy) && !in_.heights.at(wx, wy).outside;
    }
    StandPoint stand(int wx, int wy) const {
        return in_.heights.stand_point(static_cast<float>(wx * 8 + 4), static_cast<float>(wy * 8 + 8));
    }

    // The cell's picture as the PPU stacks it, light layers left out.
    int rock_pixels(int wx, int wy) const {
        const WorldCell* c = in_.world.cell(wx, wy);
        if (!c) return 0;
        std::array<int, 4> order{0, 1, 2, 3};
        std::sort(order.begin(), order.end(), [&](int a, int b) {
            const int pa = in_.world.bg_priority(a), pb = in_.world.bg_priority(b);
            return pa != pb ? pa > pb : a > b;
        });
        std::uint64_t rock = 0;
        for (const int bg : order) {
            const std::uint16_t e = c->entry[static_cast<std::size_t>(bg)];
            if (!e || !in_.world.world_layer(bg) || in_.world.light_layer(bg)) continue;
            const std::size_t t = e & 0x3FFu;
            rock = (rock & ~in_.materials.opaque[t]) | in_.materials.rock[t];
        }
        return std::popcount(rock);
    }

    // Something other than the lie of the land stops him: the model, tree,
    // building or water that stands there.
    bool has_object(int wx, int wy) const {
        const WorldCell* c = in_.world.cell(wx, wy);
        for (int bg = 0; c && bg < 4; ++bg) {
            const std::uint16_t e = c->entry[static_cast<std::size_t>(bg)];
            if (!e || !in_.world.world_layer(bg)) continue;
            if (in_.world.ground_light_layer(bg)) return true;
            if (!in_.forest_tiles.empty() && (in_.forest_tiles[e & 0x3FFu] & HeightModel::kForestCanopy) != 0) {
                return true;
            }
        }
        if (!in_.heights.inside(wx, wy)) return false;
        const ArtCell& a = in_.heights.at(wx, wy);
        return a.prop >= 0 || a.border || a.tree >= 0 || a.stood || a.water;
    }

    // Tiles above base_y, or kNone where no column is drawn.
    static constexpr int kNone = -1;
    int top(int gx, int gz) const {
        if (gx < 0 || gz < 0 || gx >= in_.mesh.grid_w || gz >= in_.mesh.grid_h) return kNone;
        return in_.mesh.surface_top[static_cast<std::size_t>(gz * in_.mesh.grid_w + gx)];
    }

    // 1..kMaxBlastStrip cells open to a blast and then solid to it: a wall
    // that rises from the walkable cell at (wx, wy).
    bool wall_rises(int wx, int wy, const Dir& d) const {
        int n = 0;
        while (n <= kMaxBlastStrip) {
            const int x = wx + d.dx * (n + 1), y = wy + d.dy * (n + 1);
            if (!in_map(x, y) || in_.world.walk(x, y) == Walk::Open) return false;
            if (in_.world.blast(x, y) != Walk::Open) break;
            ++n;
        }
        return n >= 1 && n <= kMaxBlastStrip;
    }

    void audit_cell(int wx, int wy) {
        const StandPoint feet = stand(wx, wy);
        const float level = (feet.y - in_.mesh.base_y) / detail::kCell;
        const int gx = wx - in_.mesh.origin_x / 8;
        const int gz = static_cast<int>(std::floor((feet.z - 1.0f - static_cast<float>(in_.mesh.origin_z)) / 8.0f));
        ++out_.walkable;
        const int own = in_.heights.plan_at(wx, wy).vault ? kNone : top(gx, gz);
        if (own != kNone && static_cast<float>(own) - level >= kCliffStep) ++out_.buried;
        for (const Dir& d : {kDirs[1], kDirs[3]}) {
            if (!standable(wx + d.dx, wy + d.dy)) continue;
            ++out_.open_pairs;
            if (std::abs(stand(wx + d.dx, wy + d.dy).y - feet.y) >= kCliffStep * detail::kCell) ++out_.cut_ground;
        }
        for (std::size_t k = 0; k < kDirs.size(); ++k) {
            const Dir& d = kDirs[k];
            const int nx = wx + d.dx, ny = wy + d.dy;
            if (!in_map(nx, ny) || open(nx, ny) || has_object(nx, ny)) continue;
            if (near_tree_.count(key(nx, gz + d.dy + in_.mesh.origin_z / 8)) != 0) continue;
            bool seen = false, step_seen = false, up = false;
            for (int t = 1; t <= kReach; ++t) {
                const int there = top(gx + d.dx * t, gz + d.dy * t);
                if (there == kNone) {
                    seen = step_seen = true;
                    break;
                }
                const PlanCell cell = in_.heights.plan_at(wx + d.dx * t, wy + d.dy * t);
                const bool slope = cell.kind == PlanCell::Kind::Rock;
                seen = seen || slope;  // rough rock, whatever its height
                const float step = (slope ? cell.height : static_cast<float>(there)) - level;
                if (std::abs(step) >= (slope ? kSlopeStep : kVisibleStep)) {
                    seen = step_seen = true;
                    up = step > 0.0f;
                    break;
                }
            }
            const bool rock = rock_pixels(nx, ny) >= kRockPixels;
            ++out_.edges[k];
            out_.barriers[k] += !seen;
            out_.rock_edges += rock;
            out_.rock_barriers += rock && !step_seen;
            if (rock && d.dy <= 0 && wall_rises(wx, wy, d)) {
                ++out_.rising;
                out_.not_rising += !up;
            }
        }
    }

    // What lies on top, read off the mesh: the quads a cell wide and deep, in
    // the order they are drawn over each other.
    void count_tops() {
        const std::vector<TileVertex>& v = in_.mesh.vertices;
        const int w = in_.mesh.grid_w, h = in_.mesh.grid_h;
        std::vector<std::uint64_t> rock(static_cast<std::size_t>(w) * static_cast<std::size_t>(h), 0);
        std::vector<std::uint8_t> drawn(rock.size(), 0);
        for (std::size_t i = 0; i + 6 <= v.size(); i += 6) {
            const TileVertex *lo = &v[i], *hi = &v[i];
            for (std::size_t k = 1; k < 6; ++k) {
                const TileVertex& p = v[i + k];
                if (p.x + p.z < lo->x + lo->z) lo = &p;
                if (p.x + p.z > hi->x + hi->z) hi = &p;
            }
            if (hi->x - lo->x < 7.9f || hi->z - lo->z < 7.9f || lo->y < in_.mesh.base_y) continue;  // or under the ground
            if (lo->shade < 0.0f) continue;                                                         // or a cliff (kUnderShade)
            const int gx = static_cast<int>(lo->x / 8.0f), gz = static_cast<int>(lo->z / 8.0f);
            if (gx < 0 || gz < 0 || gx >= w || gz >= h) continue;
            const int layer = static_cast<int>(lo->layer);
            const std::size_t t = static_cast<std::size_t>(layer) & 0x3FFu;
            const bool fx = lo->u > hi->u, fy = lo->v > hi->v;
            const std::uint64_t opaque =
                layer >= static_cast<int>(kOpaqueLayer) ? ~0ull : flipped_tile_mask(in_.materials.opaque[t], fx, fy);
            const std::size_t at = static_cast<std::size_t>(gz * w + gx);
            rock[at] = (rock[at] & ~opaque) | flipped_tile_mask(in_.materials.rock[t], fx, fy);
            drawn[at] = 1;
        }
        for (std::size_t i = 0; i < rock.size(); ++i) {
            out_.tops += drawn[i];
            out_.rock_tops += drawn[i] != 0 && std::popcount(rock[i]) >= kRockPixels;
        }
    }

    const TerrainAuditInput& in_;
    TerrainAudit out_;
    std::unordered_set<std::int64_t> near_tree_;
};

}  // namespace

TerrainAudit audit_terrain(const TerrainAuditInput& in) { return Auditor(in).run(); }

}  // namespace log2v
