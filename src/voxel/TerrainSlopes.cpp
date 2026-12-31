// The rock of a planned map (HeightModel::planned), the edges of its raised ground,
// and its water.
//
// The decoder says which cells a cliff stands on and between which levels; here that
// becomes a surface a pixel fine. Its wall starts at the line the art paints between
// rock and ground, not at the tiles, and leans back from there as it goes up. It wears
// the game's own painted rock, a row of the picture a voxel up: that is a wall seen
// from the front. Its light and shadow are carved into it (CliffMesh.cpp). A side no
// picture shows wears rock grown from the map's (RockTexture.h). Above a wall lies the ground it
// carries, or its brow: rock as painted, with that light and shadow for relief. Tops
// end where their picture does (HeightEdges.cpp).
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <map>
#include <numeric>
#include <unordered_map>
#include <vector>

#include "core/Hash.h"
#include "voxel/RockPaints.h"
#include "voxel/PlanRim.h"
#include "voxel/RockTexture.h"
#include "voxel/TerrainInternal.h"

namespace log2v::detail {
namespace {

// Order of RockSlopeTile::beside; the plan's `sheer` bits are north, south,
// west, east.
struct SideStep {
    int dx, dz;
    std::uint8_t sheer_bit;
};
constexpr std::array<SideStep, 4> kSides{{{0, 1, 2}, {0, -1, 1}, {1, 0, 8}, {-1, 0, 4}}};

float smooth(float from, float to, float v) {
    const float t = std::clamp((v - from) / (to - from), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

class SlopeSculptor {
public:
    SlopeSculptor(TerrainBuildCtx& ctx, const SlopeSurroundings& around)
        : ctx_(ctx), around_(around), w_(ctx.w), h_(ctx.h), pw_(ctx.w * 8), ph_(ctx.h * 8) {}

    void build() {
        row_cells_.assign(u(h_ + 1), 0);
        index_.assign(u(w_ * h_), -1);
        for (int gz = 0; gz < h_; ++gz) {
            for (int gx = 0; gx < w_; ++gx) {
                if (!is_slope(gx, gz)) continue;
                index_[u(gz * w_ + gx)] = static_cast<int>(cells_.size());
                cells_.push_back(gz * w_ + gx);
            }
            row_cells_[u(gz + 1)] = static_cast<int>(cells_.size());
        }
        if (cells_.empty()) return;
        const auto pixels = static_cast<std::size_t>(pw_) * static_cast<std::size_t>(ph_);
        y_.assign(pixels, 0.0f);
        up_.assign(pixels, 0);
        colour_.assign(pixels, 0);
        kind_.assign(pixels, Pixel::None);
        find_holes();
        for (const int c : cells_) mark_cell(c);
        for (const int c : cells_) set_levels(c);
        join_ground();
        for (const int c : cells_) end_rim(c);
        drop_slivers();
        find_ends();
        read_art();
        read_holes();
        // A cliff that goes down past the field starts at the ground above it, not at walls
        // that stand on that.
        walls_.resize(64 * cells_.size());
        for (const bool rim : {true, false}) {
            for (std::size_t k = 0; k < cells_.size(); ++k) {
                if (hangs(plan(cells_[k] % w_, cells_[k] / w_)) == rim) stand_cell(cells_[k], &walls_[64 * k]);
            }
        }
        for (std::size_t k = 0; k < cells_.size(); ++k) face_cell(k);
        for (std::size_t k = 0; k < cells_.size(); ++k) dress_cell(k);
        for (const int c : cells_) read_colours(c);
        bed_ = y_;
        carve_relief();
        for (std::size_t k = 0; k < cells_.size(); ++k) export_cell(cells_[k], &walls_[64 * k]);
        ctx_.cliff_field->art_hash = hash_art();
    }

    // Water lies on whatever ground its cell has: level on the level, as a sheet before
    // a wall it falls down, and before a path that passes behind it.
    void lay_water() {
        find_heads();
        for (int gx = 0; gx < w_ && !cells_.empty(); ++gx) hang_falls(gx);
        for (int gz = 0; gz < h_; ++gz) {
            for (int gx = 0; gx < w_; ++gx) {
                const GridCell& g = ctx_.at(gx, gz);
                const WorldCell* cell = ctx_.art[u(gz * w_ + gx)];
                if (g.top < 0 || !cell || art_cell(gz * w_ + gx).dry || in_light_box(gx, gz)) continue;
                if (g.rock_slope && plan(gx, gz).kind == PlanCell::Kind::Rock && !wet(gz * w_ + gx)) flood_foot(gx, gz);
                for (const int bg : ctx_.light_layers) {
                    const std::uint16_t e = cell->entry[bg];
                    if (!e || (!g.rock_slope && !ctx_.world.ground_light_layer(bg))) continue;
                    const auto bed = [&](int px, int pz) { return bed_at(gx * 8 + px, gz * 8 + pz); };
                    if (g.rock_slope) {
                        water_cell(e, bg, gx, gz, 2, bed);
                    } else if (is_path_behind(gx, gz)) {
                        const auto on_rock = [&](int px, int pz) { return joins_sheet(gx * 8 + px, gz * 8 + pz); };
                        const auto y = corners([&](int px, int pz) {
                            return on_rock(px, pz) ? bed(px, pz) : sheet_at(gx + px / 8, gz + pz / 8);
                        });
                        water_cell(e, bg, gx, gz, 2, [&](int px, int pz) { return on_rock(px, pz) ? bed(px, pz) : between(y, px, pz); });
                        if (!is_path_behind(gx, gz - 1)) hang_from_brink(e, gx, gz);
                    } else if (g.top == plan(gx, gz).level) {
                        const auto y = corners([&](int px, int pz) { return around_.corner(gx, gz, px, pz); });
                        water_cell(e, bg, gx, gz, 8, [&](int px, int pz) { return between(y, px, pz); });
                    }
                }
            }
        }
    }

private:
    enum class Pixel : std::uint8_t {
        None,
        Rock,
        Top,     // of the flat top of raised ground
        Ground,  // of a sculpted cell, but painted as the ground beside it
        Laid,    // painted as rock, but ground beyond its wall (PlanCell::borrowed)
        Beside,  // of the ground next to a rock cell, which the rock joins
    };
    // The wall through a pixel, or before it: RockSlopeTile's, in px.
    struct Wall {
        float foot = 0.0f, crest = 0.0f, deep = 0.0f, in = 0.0f;
        std::int16_t along = 0, row = 0, brink = -1;  // brink -1: it has no picture
        std::uint8_t shown = 0, turn = 0;
        float east = 0.0f, south = 0.0f;  // the way it faces
    };
    static constexpr float kUpright = 5.0f;  // px a wall goes up for one it leans back
    static constexpr float kOpen = -static_cast<float>(kLandBelow) * kCell;  // where a cliff past the field ends

    static std::size_t u(int i) { return static_cast<std::size_t>(i); }
    std::size_t at(int px, int pz) const { return static_cast<std::size_t>(pz) * static_cast<std::size_t>(pw_) + static_cast<std::size_t>(px); }
    bool pixel_inside(int px, int pz) const { return px >= 0 && pz >= 0 && px < pw_ && pz < ph_; }
    bool cell_inside(int gx, int gz) const { return gx >= 0 && gz >= 0 && gx < w_ && gz < h_; }
    bool is_slope(int gx, int gz) const { return cell_inside(gx, gz) && (ctx_.at(gx, gz).rock_slope || (is_past(gx, gz) && plan(gx, gz).kind == PlanCell::Kind::Rock)); }
    // A cell of the map beside this one. Rock is sculpted with what goes on there, or a cliff
    // over the border would end in a flat face on both sides; it is that map's to draw.
    bool is_past(int gx, int gz) const {
        const int wx = ctx_.x0 + gx, wy = ctx_.y0 + gz;
        return ctx_.hm.plan_at(wx, wy).kind == PlanCell::Kind::Void && ctx_.hm.plan_past(wx, wy).kind != PlanCell::Kind::Void;
    }
    PlanCell plan(int gx, int gz) const {
        const PlanCell p = ctx_.hm.plan_at(ctx_.x0 + gx, ctx_.y0 + gz);
        return p.kind != PlanCell::Kind::Void ? p : ctx_.hm.plan_past(ctx_.x0 + gx, ctx_.y0 + gz);
    }
    // Ground next to rock: any column the terrain draws there.
    bool is_ground(int gx, int gz) const {
        if (!cell_inside(gx, gz) || is_slope(gx, gz)) return false;
        const PlanCell p = plan(gx, gz);
        return p.kind != PlanCell::Kind::Void;
    }
    // The ground's level under a cell, whatever object stands on it.
    float ground_at(int gx, int gz, int px, int pz) const {
        const GridCell& g = ctx_.at(gx, gz);
        const PlanCell p = plan(gx, gz);
        if (is_past(gx, gz)) return p.height * kCell;
        if (g.top == p.level) return around_.ground(gx, gz, px, pz);
        return static_cast<float>(p.level) * kCell;
    }

    const TopEdge* top_edge(int c) const { return ctx_.hm.top_edge(ctx_.x0 + c % w_, ctx_.y0 + c / w_); }
    // The sides on which a cell does not meet the ground beside it; the rock
    // round a top that lies on its own cells comes down to it on all.
    std::uint8_t sheer_sides(int c) const {
        const TopEdge* edge = top_edge(c);
        return edge && edge->top != 0 ? std::uint8_t{0} : plan(c % w_, c / w_).sheer;
    }

    void mark_cell(int c) {
        const int gx = c % w_, gz = c / w_;
        const TopEdge* edge = top_edge(c);
        const PlanCell self = plan(gx, gz);
        const std::uint64_t top = edge ? edge->top : 0;
        const std::uint64_t ground = is_past(gx, gz)                       ? 0
                                     : self.kind != PlanCell::Kind::Rock ? edge->ground
                                     : self.crest && edge               ? 0
                                                          : ~ctx_.hm.rock_pixels(ctx_.x0 + gx, ctx_.y0 + gz);
        const bool cave = self.vault && std::any_of(found_.begin(), found_.end(), [&](const PlanHole& h) {
            return h.cave && gx >= h.x0 && gx <= h.x1 && gz >= h.top && gz <= h.foot;
        });
        for (int p = 0; p < 64; ++p) {
            const std::size_t i = at(gx * 8 + p % 8, gz * 8 + p / 8);
            kind_[i] = (top >> p & 1u) != 0 ? Pixel::Top : (ground >> p & 1u) != 0 ? Pixel::Ground : Pixel::Rock;
            if (cave && kind_[i] == Pixel::Ground && is_in_dark(gx * 8 + p % 8, gz * 8 + p / 8)) kind_[i] = Pixel::Rock;
            if (kind_[i] == Pixel::Top) y_[i] = self.ramp ? around_.ground(gx, gz, p % 8, p / 8) : edge->level * kCell;
        }
        const std::uint8_t sheer = sheer_sides(c);
        for (const SideStep& s : kSides) {
            const int nx = gx + s.dx, nz = gz + s.dz;
            if (!is_ground(nx, nz) || (sheer & s.sheer_bit) != 0) continue;
            for (int k = 0; k < 8; ++k) {
                const int px = s.dx == 0 ? k : (s.dx > 0 ? 0 : 7), pz = s.dz == 0 ? k : (s.dz > 0 ? 0 : 7);
                const std::size_t i = at(nx * 8 + px, nz * 8 + pz);
                kind_[i] = Pixel::Beside;
                y_[i] = ground_at(nx, nz, px, pz);
            }
        }
    }

    // The level each pixel would have without walls: the ground's own at that of the
    // ground they join, the rock's at the level the decoder gave the cells round them.
    // Where those differ, the pixel goes with the ones it is nearest to, so that the
    // line between them does not follow the tiles.
    void set_levels(int c) {
        const int gx = c % w_, gz = c / w_;
        const PlanCell self = plan(gx, gz);
        const TopEdge* edge = top_edge(c);
        const float own = level_of(self);
        for (int p = 0; p < 64; ++p) {
            const int px = gx * 8 + p % 8, pz = gz * 8 + p / 8;
            const std::size_t i = at(px, pz);
            if (kind_[i] == Pixel::Ground) {
                y_[i] = self.kind == PlanCell::Kind::Rock ? own : edge->low * kCell;
            } else if (kind_[i] == Pixel::Rock) {
                // Rock down the side of a top stands on the ground there, but not where that top is
                // laid over rock.
                y_[i] = edge && !self.painted ? edge->low * kCell : level_near(px, pz, own);
            }
        }
    }

    // A pixel's place on the land of all maps, where noise goes on over a border.
    int land_x(int px) const { return ctx_.cliff_field->land_x * 8 + px; }
    int land_z(int pz) const { return ctx_.cliff_field->land_z * 8 + pz; }

    static float level_of(const PlanCell& p) {
        return (p.kind == PlanCell::Kind::Rock && !hangs(p) ? p.terrace : p.height) * kCell;
    }

    // Down there it ends before the next cell without rock, however little room it has.
    void end_rim(int c) {
        const int gx = c % w_, gz = c / w_;
        if (!hangs(plan(gx, gz)) || is_past(gx, gz)) return;
        for (const SideStep& s : kSides) {
            const int nx = gx + s.dx, nz = gz + s.dz;
            if (is_slope(nx, nz) || is_ground(nx, nz)) continue;
            for (int k = 0; k < 8; ++k) {
                const std::size_t i = at(gx * 8 + (s.dx == 0 ? k : (s.dx > 0 ? 7 : 0)), gz * 8 + (s.dz == 0 ? k : (s.dz > 0 ? 7 : 0)));
                kind_[i] = Pixel::Ground;
                y_[i] = kOpen;
            }
        }
    }
    bool is_open(std::size_t i) const { return kind_[i] == Pixel::Rock && y_[i] < kOpen + 1.0f; }

    float level_near(int px, int pz, float fallback) const {
        constexpr float kSame = 2.0f * kCell, kStray = 3.5f;
        const int wx = land_x(px), wz = land_z(pz);
        const float fx = (static_cast<float>(px) + 0.5f + kStray * noise(wx, wz, 23, 3)) / 8.0f - 0.5f;
        const float fz = (static_cast<float>(pz) + 0.5f + kStray * noise(wx, wz, 23, 4)) / 8.0f - 0.5f;
        const int ix = static_cast<int>(std::floor(fx)), iz = static_cast<int>(std::floor(fz));
        const float tx = fx - static_cast<float>(ix), tz = fz - static_cast<float>(iz);
        std::array<float, 4> level{}, weight{};
        for (int k = 0; k < 4; ++k) {
            const int gx = ix + k % 2, gz = iz + k / 2;
            const PlanCell p = cell_inside(gx, gz) ? plan(gx, gz) : PlanCell{};
            const bool rock = p.kind == PlanCell::Kind::Rock || (p.kind == PlanCell::Kind::Land && p.painted);
            if (!rock) continue;
            level[u(k)] = level_of(p);
            weight[u(k)] = (k % 2 == 0 ? 1.0f - tx : tx) * (k / 2 == 0 ? 1.0f - tz : tz);
        }
        float best = fallback, most = 0.0f;
        for (int k = 0; k < 4; ++k) {
            float sum = 0.0f, total = 0.0f;
            for (int j = 0; j < 4; ++j) {
                if (std::abs(level[u(j)] - level[u(k)]) >= kSame) continue;
                sum += weight[u(j)] * level[u(j)];
                total += weight[u(j)];
            }
            if (total <= most + 1e-4f) continue;
            most = total;
            best = sum / total;
        }
        return best;
    }

    // Rock no wider than a few pixels does not stand up on its own: each goes down to where
    // a piece of it that wide does.
    void drop_slivers() {
        constexpr int kReach = 3;  // px to either side
        const auto beside = [&](int px, int pz, const std::vector<float>& level, float start, auto pick) {
            float found = start;
            for (int d = 0; d < 9; ++d) {
                const int x = px + (d % 3 - 1) * kReach, z = pz + (d / 3 - 1) * kReach;
                if (pixel_inside(x, z) && kind_[at(x, z)] != Pixel::None) found = pick(found, level[at(x, z)]);
            }
            return found;
        };
        const auto each = [&](auto fn) {
            for (const int c : cells_) {
                for (int p = 0; p < 64; ++p) fn(c % w_ * 8 + p % 8, c / w_ * 8 + p / 8);
            }
        };
        std::vector<float> narrowed = y_;
        each([&](int px, int pz) { narrowed[at(px, pz)] = beside(px, pz, y_, y_[at(px, pz)], [](float a, float b) { return std::min(a, b); }); });
        each([&](int px, int pz) {
            if (kind_[at(px, pz)] != Pixel::Rock) return;
            y_[at(px, pz)] = std::min(y_[at(px, pz)], beside(px, pz, narrowed, narrowed[at(px, pz)], [](float a, float b) { return std::max(a, b); }));
        });
    }

    // Ground painted in cells of rock, blades of grass at the foot of a cliff or on its brink,
    // lies as high as that beside the rock it goes on from, over gaps of a few pixels. What is
    // cut off from all of that is moss on the rock.
    void join_ground() {
        constexpr int kGap = 4;  // px
        std::vector<std::int32_t> open, reached;
        for (const int c : cells_) {
            if (plan(c % w_, c / w_).kind != PlanCell::Kind::Rock) continue;
            for (int p = 0; p < 64; ++p) {
                const std::size_t i = at(c % w_ * 8 + p % 8, c / w_ * 8 + p / 8);
                if (kind_[i] == Pixel::Ground) open.push_back(static_cast<std::int32_t>(i));
            }
        }
        std::vector<std::uint8_t> joined(y_.size(), 0);
        const auto lies = [&](std::size_t i) { return kind_[i] == Pixel::Beside || joined[i] != 0; };
        // From nearest to furthest: straight on first, then over one more pixel of a gap.
        for (int gap = 1; gap <= kGap && !open.empty();) {
            reached.clear();
            for (const std::int32_t o : open) {
                const auto i = static_cast<std::size_t>(o);
                const int px = o % pw_, pz = o / pw_;
                for (const SideStep& s : kSides) {
                    const int x = px + s.dx * gap, z = pz + s.dz * gap;
                    if (!pixel_inside(x, z) || !lies(at(x, z))) continue;
                    y_[i] = y_[at(x, z)];
                    reached.push_back(o);
                    break;
                }
            }
            for (const std::int32_t o : reached) joined[static_cast<std::size_t>(o)] = 1;
            std::erase_if(open, [&](std::int32_t o) { return joined[static_cast<std::size_t>(o)] != 0; });
            gap = reached.empty() ? gap + 1 : 1;
        }
        for (const std::int32_t o : open) {
            const int px = o % pw_, pz = o / pw_;
            kind_[static_cast<std::size_t>(o)] = Pixel::Rock;
            y_[static_cast<std::size_t>(o)] = level_near(px, pz, level_of(plan(px / 8, pz / 8)));
        }
    }

    // ---- walls ----------------------------------------------------------------

    float distance(std::size_t a, std::int32_t b) const {
        const auto width = static_cast<std::int32_t>(pw_), i = static_cast<std::int32_t>(a);
        const auto dx = static_cast<float>(i % width - b % width), dz = static_cast<float>(i / width - b / width);
        return std::sqrt(dx * dx + dz * dz);
    }

    // For every rock pixel, the ground a wall would rise from to it and the one a wall
    // would come down from to it: of all round, those that leave it lowest and highest.
    // The next lower terrace of the rock itself is such ground too.
    void find_ends() {
        lower_.assign(y_.size(), -1);
        upper_.assign(y_.size(), -1);
        const auto pass = [&](bool back) {
            for (int r = 0; r < h_ * 8; ++r) {
                const int pz = back ? h_ * 8 - 1 - r : r, gz = pz / 8, s = back ? 1 : -1;
                const int first = row_cells_[u(gz)], last = row_cells_[u(gz + 1)];
                for (int k = 0; k < last - first; ++k) {
                    const int gx = cells_[u(back ? last - 1 - k : first + k)] % w_;
                    for (int q = 0; q < 8; ++q) {
                        const int px = gx * 8 + (back ? 7 - q : q);
                        const std::size_t i = at(px, pz);
                        if (kind_[i] != Pixel::Rock && kind_[i] != Pixel::Top) continue;
                        look(i, px + s, pz);
                        look(i, px, pz + s);
                        look(i, px + s, pz + s);
                        look(i, px - s, pz + s);
                    }
                }
            }
        };
        for (int round = 0; round < 2; ++round) {
            pass(false);
            pass(true);
        }
        // Rock before a top with no room for a wall of its own is part of the top's.
        for (const int c : cells_) {
            for (int p = 0; p < 64; ++p) {
                const std::size_t i = at(c % w_ * 8 + p % 8, c / w_ * 8 + p / 8);
                if (kind_[i] != Pixel::Top || lower_[i] < 0 || kind_[static_cast<std::size_t>(lower_[i])] != Pixel::Rock) continue;
                const std::int32_t foot = lower_[static_cast<std::size_t>(lower_[i])];
                if (foot >= 0 && y_[static_cast<std::size_t>(foot)] + kUpright * distance(i, foot) < y_[i]) lower_[i] = foot;
            }
        }
    }
    void look(std::size_t i, int px, int pz) {
        if (!pixel_inside(px, pz)) return;
        const std::size_t k = at(px, pz);
        if (kind_[k] == Pixel::None) return;
        const auto j = static_cast<std::int32_t>(k);
        constexpr float kStep = 6.0f;  // px between two terraces
        const auto lowest = [&](std::int32_t from) {
            if (from < 0 || (kind_[static_cast<std::size_t>(from)] == Pixel::Rock && y_[static_cast<std::size_t>(from)] >= y_[i] - kStep)) return;
            const float there = y_[static_cast<std::size_t>(from)] + kUpright * distance(i, from);
            if (lower_[i] < 0 || there < y_[static_cast<std::size_t>(lower_[i])] + kUpright * distance(i, lower_[i])) lower_[i] = from;
        };
        const auto highest = [&](std::int32_t from) {
            if (from < 0) return;
            const float there = y_[static_cast<std::size_t>(from)] - kUpright * distance(i, from);
            if (upper_[i] < 0 || there > y_[static_cast<std::size_t>(upper_[i])] - kUpright * distance(i, upper_[i])) upper_[i] = from;
        };
        if (kind_[k] == Pixel::Rock) {
            lowest(lower_[k]);
            highest(upper_[k]);
            // Rock at the end of the field stays as it is: the cliff beyond goes down from it.
            if (is_open(i) && !is_open(k)) highest(j);
            else if (!is_open(k)) lowest(j);
        } else {
            lowest(j);
            highest(j);
            if (kind_[k] == Pixel::Top) lowest(lower_[k]);
        }
    }

    // Ground that leans goes down over half a tile where two of its cells meet at a corner: no wall.
    float least_wall(std::int32_t from) const { return plan(from % pw_ / 8, from / pw_ / 8).ramp ? 6.0f : 4.0f; }

    // The upright wall through a pixel, if there is one, and its height there.
    void stand_cell(int c, Wall* walls) {
        constexpr float kBehind = 4.0f;  // px back from its brink a wall still shows
        constexpr float kStrip = 7.0f;   // px
        constexpr float kMostLean = static_cast<float>(kRimLean);
        const PlanCell self = plan(c % w_, c / w_);
        const bool brow = self.kind == PlanCell::Kind::Rock && self.brow;
        for (int p = 0; p < 64; ++p) {
            const int px = c % w_ * 8 + p % 8, pz = c / w_ * 8 + p / 8;
            const std::size_t i = at(px, pz);
            if (kind_[i] != Pixel::Rock && kind_[i] != Pixel::Top) continue;
            Wall& wall = walls[p];
            const float level = y_[i];
            const bool below = lower_[i] >= 0, above = upper_[i] >= 0 && kind_[i] == Pixel::Rock;
            const float foot = below ? y_[static_cast<std::size_t>(lower_[i])] : level, crest = above ? y_[static_cast<std::size_t>(upper_[i])] : level;
            const float from_foot = below ? distance(i, lower_[i]) - 0.5f : 0.0f, from_brink = above ? distance(i, upper_[i]) - 0.5f : 0.0f;
            const bool rises = below && foot < level - least_wall(lower_[i]), comes_down = above && crest > level + least_wall(upper_[i]);
            const float up_here = level - foot - kUpright * from_foot, down_here = crest - level - kUpright * from_brink;
            bool from_above = false;
            if (rises && (!comes_down || up_here >= down_here)) {
                wall = {.foot = foot, .crest = level, .deep = std::min((level - foot) / kUpright, kMostLean), .in = from_foot};
                // Not room enough for it to lean so far.
                if (above && crest > level - 2.0f * kCell && from_foot + from_brink < wall.deep) {
                    wall.deep = from_foot + from_brink;
                    wall.crest = std::max(level, crest);
                }
            } else if (comes_down && down_here > 0.0f) {
                from_above = true;
                wall = {.foot = level, .crest = crest, .deep = std::min((crest - level) / kUpright, kMostLean), .in = 0.0f};
                // It has all the room there is, be that a little more: no strip is left before it.
                if (below && foot < level + 2.0f * kCell && from_foot + from_brink < wall.deep + kStrip) {
                    wall.deep = from_foot + from_brink;
                    wall.foot = std::min(level, foot);
                }
                wall.in = wall.deep - from_brink;
            }
            if (brow && !from_above && wall.deep > 0.0f && wall.in >= wall.deep) y_[i] -= round_off(wall.in - wall.deep);
            if (wall.deep <= 0.0f || wall.in > wall.deep + kBehind) {
                wall = Wall{};
                continue;
            }
            if (kind_[i] == Pixel::Top) wall.deep = std::min(wall.deep, wall.in);
            wall.deep = std::max(wall.deep, 1.0f);
            if (brow && !from_above) wall.crest = std::max(wall.foot + 1.0f, wall.crest - round_off(wall.in - wall.deep));
            if (wall.in < wall.deep) {
                y_[i] = wall.foot + (wall.crest - wall.foot) * std::max(0.0f, wall.in) / wall.deep;
            }
            find_picture(&wall, px, pz, from_above, !from_above && rock_behind(px, pz, lower_[i], wall.deep));
        }
    }

    // A wall faces where it goes down, over a few pixels round one, but not past the bottom
    // of a notch in it.
    void face_cell(std::size_t k) {
        constexpr int kFar = 5;  // px
        constexpr std::array<std::array<int, 2>, 8> kRound{{{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {-1, -1}, {1, -1}, {-1, 1}}};
        for (int p = 0; p < 64; ++p) {
            Wall& wall = walls_[64 * k + u(p)];
            if (wall.deep <= 0.0f) continue;
            const int px = cells_[k] % w_ * 8 + p % 8, pz = cells_[k] / w_ * 8 + p / 8;
            float east = 0.0f, south = 0.0f;
            for (const auto& [dx, dz] : kRound) {
                float fall = 0.0f;
                int far = 0;
                for (std::size_t from = at(px, pz); far < kFar && pixel_inside(px + (far + 1) * dx, pz + (far + 1) * dz); ++far) {
                    const std::size_t to = at(px + (far + 1) * dx, pz + (far + 1) * dz);
                    const float step = y_[from] - y_[to];
                    if (kind_[to] == Pixel::None || step * fall < 0.0f) break;
                    fall += step;
                    from = to;
                }
                if (far == 0) continue;
                const float down = fall / static_cast<float>(far * (dx * dx + dz * dz));
                east += down * static_cast<float>(dx);
                south += down * static_cast<float>(dz);
            }
            const float steep = std::sqrt(east * east + south * south);
            if (steep < 0.1f) continue;
            wall.east = east / steep;
            wall.south = south / steep;
        }
    }

    // How much lower rock without ground on it is `far` px behind its wall's edge.
    static float round_off(float far) {
        constexpr float kRound = 12.0f, kDrop = 6.0f;
        const float t = 1.0f - std::clamp(far / kRound, 0.0f, 1.0f);
        return kDrop * t * t;
    }

    // Whether a wall that starts at `foot` ends in more rock, not in ground.
    bool rock_behind(int px, int pz, std::int32_t foot, float deep) const {
        constexpr float kPast = 5.0f;  // px
        const auto dx = static_cast<float>(px - foot % pw_), dz = static_cast<float>(pz - foot / pw_);
        const float far = (deep + kPast) / std::max(1.0f, std::sqrt(dx * dx + dz * dz));
        const int x = foot % pw_ + static_cast<int>(std::lround(dx * far)), z = foot / pw_ + static_cast<int>(std::lround(dz * far));
        return pixel_inside(x, z) && kind_[at(x, z)] == Pixel::Rock && ctx_.at(x / 8, z / 8).ground_art < 0;
    }

    // The rock painted in a wall's own column: up from its foot, or down from its brink
    // where that is where it stands. `brow`: more rock goes on above it, and the grass and
    // the pale stones of the brink are at the end of that.
    void find_picture(Wall* wall, int px, int pz, bool from_above, bool brow) const {
        constexpr int kFewest = 12, kFringe = 10;  // rows
        constexpr float kSlant = 2.7f, kBlades = 8.0f;  // rows a px off its end: 68 degrees; px of grass before it
        int z = pz;
        for (int d = 0; d <= 12 && !painted(px, z); ++d) z = d % 2 == 0 ? pz + d / 2 + 1 : pz - d / 2 - 1;
        if (!painted(px, z)) return;
        const PaintedRun& run = runs_[u(run_[at(px, z)])];
        const int far = from_above ? pz - run.brink : run.foot - pz;
        const float off = from_above ? wall->deep - wall->in : wall->in;
        if (run.foot - run.brink + 1 < kFewest || static_cast<float>(far) > kSlant * std::max(0.0f, off) + kBlades) return;
        wall->along = static_cast<std::int16_t>(px);
        wall->row = static_cast<std::int16_t>(run.foot);
        const int own = run.foot + 1 - std::max(1, static_cast<int>(wall->crest - wall->foot));
        wall->brink = static_cast<std::int16_t>(std::clamp(brow ? std::max(own, run.brink + kFringe) : run.brink, 0, run.foot));
    }

    // The game draws a cliff where it faces the viewer: there its wall wears its picture.
    // Seen from its side one column of that would be all there is, a streak along the wall,
    // so with the angle rock grown from the map's takes over, and where columns have none.
    // Which way it goes is what most say round a pixel; not those round a corner of it, whose
    // rock runs another way.
    void dress_cell(std::size_t k) {
        constexpr int kRound = 8, kEach = 4;  // px
        constexpr float kPictured = 0.72f, kGrown = 0.5f;  // cosines to the viewer: 44 and 60 degrees
        for (int p = 0; p < 64; ++p) {
            Wall& wall = walls_[64 * k + u(p)];
            if (wall.deep <= 0.0f) continue;
            const int px = cells_[k] % w_ * 8 + p % 8, pz = cells_[k] / w_ * 8 + p / 8;
            float east = wall.east, south = wall.south, all = 1.0f, pictured = wall.brink >= 0 ? 1.0f : 0.0f;
            for (int dz = -kRound; dz <= kRound; dz += kEach) {
                for (int dx = -kRound; dx <= kRound; dx += kEach) {
                    const Wall* other = wall_at(px + dx, pz + dz);
                    const float alike = other ? other->east * wall.east + other->south * wall.south : 0.0f;
                    if (alike < 0.5f) continue;
                    east += alike * other->east;
                    south += alike * other->south;
                    all += 1.0f;
                    pictured += other->brink >= 0 ? 1.0f : 0.0f;
                }
            }
            wall.turn = static_cast<std::uint8_t>(255.0f * std::abs(east) / std::max(std::abs(east) + std::abs(south), 1e-3f));
            if (wall.brink < 0) continue;
            const float to_viewer = south / std::max(std::sqrt(east * east + south * south), 1e-3f);
            wall.shown = static_cast<std::uint8_t>(255.0f * std::min(smooth(0.3f, 0.8f, pictured / all), smooth(kGrown, kPictured, to_viewer)));
        }
    }

    // Smooth noise in [-1, 1] over world pixels.
    static float noise(int wx, int wz, int size, unsigned seed) {
        const auto lattice = [&](int x, int z) {
            unsigned h = static_cast<unsigned>(x) * 73856093u ^ static_cast<unsigned>(z) * 19349663u ^ seed * 83492791u;
            h ^= h >> 16u;
            h *= 0x7feb352du;
            h ^= h >> 15u;
            return static_cast<float>(h & 0xFFFFu) / 32767.5f - 1.0f;
        };
        const auto floor_div = [](int a, int b) { return a >= 0 ? a / b : -((b - 1 - a) / b); };
        const int cx = floor_div(wx, size), cz = floor_div(wz, size);
        const float tx = smooth(0.0f, 1.0f, (static_cast<float>(wx - cx * size) + 0.5f) / static_cast<float>(size));
        const float tz = smooth(0.0f, 1.0f, (static_cast<float>(wz - cz * size) + 0.5f) / static_cast<float>(size));
        const float a = lattice(cx, cz) * (1.0f - tx) + lattice(cx + 1, cz) * tx;
        const float b = lattice(cx, cz + 1) * (1.0f - tx) + lattice(cx + 1, cz + 1) * tx;
        return a * (1.0f - tz) + b * tz;
    }

    // ---- art ------------------------------------------------------------------

    // Whether the picture shows cliff rock at a pixel.
    bool painted(int px, int pz) const { return pixel_inside(px, pz) && run_[at(px, pz)] >= 0; }

    // The painted rock of the whole map, and where in its column each piece begins and
    // ends. What is painted light stands out: over 3 x 3 pixels half of all cliff art is
    // darker than 0.38, a tenth darker than 0.26 and a tenth lighter than 0.56 (5.9
    // million pixels of 231 maps).
    static constexpr int kSoft = RockPaints::kSoft;
    void read_art() {
        CliffField& field = *ctx_.cliff_field;
        field.art.assign(y_.size(), 0);
        field.art_out.assign(y_.size(), 0);
        run_.assign(y_.size(), -1);
        std::vector<int> cells;
        std::vector<float> light(y_.size(), -1.0f);
        for (int c = 0; c < w_ * h_; ++c) {
            if (!plan(c % w_, c / w_).painted || is_past(c % w_, c / w_) || !ctx_.art[u(c)] || falls(c) || art_cell(c).tree >= 0) continue;
            cells.push_back(c);
            const std::uint64_t rock = ctx_.hm.rock_pixels(ctx_.x0 + c % w_, ctx_.y0 + c / w_);
            for (int p = 0; p < 64; ++p) {
                std::uint32_t rgb = 0;
                const int px = c % w_ * 8 + p % 8, pz = c / w_ * 8 + p / 8;
                if ((rock >> p & 1u) == 0 || !picture(px, pz, &rgb)) continue;
                field.art[at(px, pz)] = paints_.of(rgb);
                light[at(px, pz)] = RockPaints::light_of(rgb);
            }
        }
        for (int px = 0; px < pw_; ++px) {
            for (int pz = 0; pz < ph_; ++pz) {
                if (field.art[at(px, pz)] == 0) continue;
                const int first = pz;
                while (pz + 1 < ph_ && field.art[at(px, pz + 1)] != 0) ++pz;
                for (int z = first; z <= pz; ++z) run_[at(px, z)] = static_cast<std::int32_t>(runs_.size());
                runs_.push_back({px, first, pz, first, pz});
            }
        }
        for (const int c : cells) {
            for (int p = 0; p < 64; ++p) {
                const int px = c % w_ * 8 + p % 8, pz = c / w_ * 8 + p / 8;
                if (light[at(px, pz)] < 0.0f) continue;
                float sum = 0.0f, weight = 0.0f;
                for (int dz = -kSoft; dz <= kSoft; ++dz) {
                    for (int dx = -kSoft; dx <= kSoft; ++dx) {
                        if (!pixel_inside(px + dx, pz + dz) || light[at(px + dx, pz + dz)] < 0.0f) continue;
                        const auto near = static_cast<float>((kSoft + 1 - std::abs(dx)) * (kSoft + 1 - std::abs(dz)));
                        sum += near * light[at(px + dx, pz + dz)];
                        weight += near;
                    }
                }
                field.art_out[at(px, pz)] = RockPaints::stands_out(sum / weight);
            }
        }
        grow_wall(cells);
        steady_runs();
    }

    // Blades of grass cover the foot of a cliff here and there, and stones stick out of
    // its brink. Its picture hangs from the line these make, not from each of them, or
    // it would be torn into strips.
    void steady_runs() {
        constexpr int kRound = 14, kNear = 10, kEven = 6;  // columns; px; columns
        std::vector<int> ends, line(runs_.size());
        // The ends of the rock in the columns round one that go on from its own.
        const auto gather = [&](std::size_t k, bool foot, int reach, const auto& end_of) {
            ends.clear();
            const int px = runs_[k].px, end = end_of(k);
            for (int x = std::max(0, px - reach); x <= std::min(pw_ - 1, px + reach); ++x) {
                for (int d = 0; d <= 2 * kNear; ++d) {
                    const int pz = std::clamp(end + (d % 2 == 0 ? d / 2 : -(d / 2) - 1), foot ? 0 : -1, ph_ - 1);
                    if (!painted(x, pz)) continue;
                    const int there = end_of(u(run_[at(x, pz)]));
                    if (std::abs(there - end) > kNear) continue;
                    ends.push_back(there);
                    break;
                }
            }
        };
        for (const bool foot : {true, false}) {
            for (std::size_t k = 0; k < runs_.size(); ++k) {
                gather(k, foot, kRound, [&](std::size_t r) { return foot ? runs_[r].last : runs_[r].first; });
                std::nth_element(ends.begin(), ends.begin() + static_cast<std::ptrdiff_t>(ends.size() / 2), ends.end());
                line[k] = ends.empty() ? (foot ? runs_[k].last : runs_[k].first) : ends[ends.size() / 2];
            }
            for (std::size_t k = 0; k < runs_.size(); ++k) {
                gather(k, foot, kEven, [&](std::size_t r) { return line[r]; });
                const int sum = std::accumulate(ends.begin(), ends.end(), 0), n = static_cast<int>(ends.size());
                (foot ? runs_[k].foot : runs_[k].brink) = n > 0 ? (sum + n / 2) / n : line[k];
            }
        }
        // Between its own end and that line a column goes on in its last colour.
        CliffField& field = *ctx_.cliff_field;
        const auto copy = [&](std::size_t to, std::size_t from) {
            if (field.art[to] != 0) return;
            field.art[to] = field.art[from];
            field.art_out[to] = field.art_out[from];
        };
        for (const PaintedRun& r : runs_) {
            for (int z = r.last + 1; z <= std::min(r.foot, ph_ - 1); ++z) copy(at(r.px, z), at(r.px, r.last));
            for (int z = r.first - 1; z >= std::max(r.brink, 0); --z) copy(at(r.px, z), at(r.px, r.first));
        }
    }

    // ---- holes ----------------------------------------------------------------

    // A hole in the rock (PlanHoles.h; cells of the grid), and how high it is painted in
    // each column of pixels, from a few cells before it to as many behind: from the foot of
    // the rock up, 0 where there is only rock. The dark may go on past its own cells.
    static constexpr int kBeyond = 3;
    struct Hole {
        PlanHole at;
        std::vector<int> tall;
        std::uint32_t dark = 0;  // the colour of most of the dark in a cave
    };
    void find_holes() {
        found_.clear();
        if (cells_.empty()) return;
        for (const PlanHole& h : ctx_.hm.holes()) found_.push_back({h.x0 - ctx_.x0, h.x1 - ctx_.x0, h.top - ctx_.y0, h.foot - ctx_.y0, h.cave});
    }
    void read_holes() {
        constexpr int kSteady = 2, kUp = 12;  // columns; px over its foot that all of an arch is open at
        constexpr int kLeast = 4, kStep = 6;  // px
        constexpr int kRoom = 37;             // px: the walker, and a little
        for (const PlanHole& found : found_) {
            Hole hole{found, {}, 0};
            const int first = (hole.at.x0 - kBeyond) * 8, foot = (hole.at.foot + 1) * 8, highest = (hole.at.top - 2) * 8;
            if (first < 0 || hole.at.x1 + kBeyond >= w_ || hole.at.top < 2 || foot >= ph_) continue;
            const auto through = [&](int px, int pz) { return hole.at.cave ? is_in_dark(px, pz) : is_ground_painted(px, pz); };
            // Up from its lowest pixel that shows what is inside; not from the grass at the
            // foot of the rock beside an arch.
            const auto height_at = [&](int px) {
                const int last = hole.at.cave ? hole.at.top * 8 : foot - kUp;
                for (int from = hole.at.cave ? foot - 1 : foot - kUp; from >= last; --from) {
                    if (!through(px, from)) continue;
                    int top = from;
                    while (top > highest && (through(px, top - 1) || through(px, top - 2))) --top;
                    if (from - top >= kLeast) return foot - top;  // less is a pebble's outline
                    from = top;
                }
                return 0;
            };
            std::vector<int> tall(u((hole.at.x1 - hole.at.x0 + 1 + 2 * kBeyond) * 8), 0);
            const int left = (kBeyond - 1) * 8 + 7, right = static_cast<int>(tall.size()) - kBeyond * 8;
            for (int k = left + 1; k < right; ++k) tall[u(k)] = height_at(first + k);
            // Past its cells as far as the dark goes on from one column to the next.
            const auto goes_on = [&](int k, int from) {
                const int there = height_at(first + k);
                if (there > 0 && (tall[u(from)] == 0 || std::abs(there - tall[u(from)]) <= kStep)) tall[u(k)] = there;
                return tall[u(k)] > 0;
            };
            for (int k = left; k >= 0 && goes_on(k, k + 1); --k) {}
            for (int k = right; k < static_cast<int>(tall.size()) && goes_on(k, k - 1); ++k) {}
            for (std::size_t k = 0; k < tall.size(); ++k) {
                std::vector<int> round(tall.begin() + static_cast<std::ptrdiff_t>(k > kSteady ? k - kSteady : 0),
                                       tall.begin() + static_cast<std::ptrdiff_t>(std::min(tall.size(), k + kSteady + 1)));
                std::nth_element(round.begin(), round.begin() + static_cast<std::ptrdiff_t>(round.size() / 2), round.end());
                hole.tall.push_back(round[round.size() / 2]);
            }
            if (hole.at.cave) hole.dark = most_dark(first, hole);
            // On a wall taller than its picture it would show again, over the real one.
            const int tallest = *std::max_element(hole.tall.begin(), hole.tall.end());
            for (std::size_t k = 0; k < hole.tall.size(); ++k) {
                const int px = first + static_cast<int>(k);
                for (int up = 1; up <= tallest; ++up) {
                    if (up <= hole.tall[k] || through(px, foot - up)) ctx_.cliff_field->art[at(px, foot - up)] = 0;
                }
            }
            // The game paints it lower than he is tall.
            for (int& t : hole.tall) t = std::max(t, t * kRoom / std::max(tallest, 1));
            holes_.push_back(std::move(hole));
        }
    }
    std::uint32_t most_dark(int first, const Hole& hole) const {
        std::map<std::uint32_t, int> seen;
        const int foot = (hole.at.foot + 1) * 8;
        for (std::size_t k = 0; k < hole.tall.size(); ++k) {
            for (int up = 1; up <= hole.tall[k]; ++up) {
                std::uint32_t rgb = 0;
                const int px = first + static_cast<int>(k);
                if (is_dark(px, foot - up) && picture(px, foot - up, &rgb)) ++seen[rgb];
            }
        }
        const auto most = std::max_element(seen.begin(), seen.end(), [](const auto& a, const auto& b) { return a.second < b.second; });
        return most != seen.end() ? most->first : 0xFF000000u;
    }
    // Where the picture of a hole is, the row of the rock over it that lies as far off.
    int rock_over_hole(int px, int pz) const {
        for (const Hole& hole : holes_) {
            const int k = px - (hole.at.x0 - kBeyond) * 8, foot = (hole.at.foot + 1) * 8;
            if (k < 0 || k >= static_cast<int>(hole.tall.size()) || pz >= foot || pz < foot - hole.tall[u(k)]) continue;
            return std::max(0, 2 * (foot - hole.tall[u(k)]) - pz - 1);
        }
        return pz;
    }
    // Whether the picture shows what is in a hole there: the dark of a cave, or the ground
    // behind an arch, some of it in the colours of rock.
    bool is_dark(int px, int pz) const {
        constexpr std::uint32_t kDark = 56;
        std::uint32_t rgb = 0;
        return pixel_inside(px, pz) && picture(px, pz, &rgb) && std::max({rgb & 0xFFu, rgb >> 8 & 0xFFu, rgb >> 16 & 0xFFu}) < kDark;
    }
    // So do the icicles before it.
    bool is_in_dark(int px, int pz) const {
        constexpr int kHang = 4;  // px one is wide
        if (is_dark(px, pz)) return true;
        int left = 1, right = 1;
        while (left <= kHang && !is_dark(px - left, pz)) ++left;
        while (left + right <= kHang + 1 && !is_dark(px + right, pz)) ++right;
        return left + right <= kHang + 1;
    }
    bool is_ground_painted(int px, int pz) const {
        constexpr int kRound = 2, kShare = 3;
        int ground = 0;
        for (int z = pz - kRound; z <= pz + kRound; ++z) {
            for (int x = px - kRound; x <= px + kRound; ++x) {
                ground += pixel_inside(x, z) && (ctx_.hm.stone_pixels(ctx_.x0 + x / 8, ctx_.y0 + z / 8) >> (z % 8 * 8 + x % 8) & 1u) == 0;
            }
        }
        return ground * kShare > (2 * kRound + 1) * (2 * kRound + 1);
    }
    // The floor of a hole at a pixel; that of the way under an arch may climb.
    float floor_of(const Hole& hole, int px, int pz) const {
        const int gx = std::clamp(px / 8, hole.at.x0, hole.at.x1), gz = pz / 8;
        if (hole.at.cave) return plan(gx, gz).under * kCell;
        const float t = (static_cast<float>(pz % 8) + 0.5f) / 8.0f, own = plan(gx, gz).under * kCell;
        const auto next = [&](int z) {
            const PlanCell p = plan(gx, z);
            return p.vault ? p.under * kCell : p.kind == PlanCell::Kind::Floor || p.kind == PlanCell::Kind::Land ? p.height * kCell : own;
        };
        return t < 0.5f ? own + (next(gz - 1) - own) * (0.5f - t) : own + (next(gz + 1) - own) * (t - 0.5f);
    }
    // The hole under the rock of a cell, if it has one. Its roof leaves some of that.
    std::uint16_t export_vault(int c, const Wall* walls) {
        constexpr float kLeft = 4.0f;  // px
        const int gx = c % w_, gz = c / w_;
        for (const Hole& hole : holes_) {
            if (gx < hole.at.x0 - kBeyond || gx > hole.at.x1 + kBeyond || gz < hole.at.top || gz > hole.at.foot || !plan(std::clamp(gx, hole.at.x0, hole.at.x1), gz).vault) continue;
            VaultTile vault;
            vault.floor.fill(VaultTile::kNone);
            vault.dark = hole.at.cave ? paints_.of(hole.dark) : std::uint8_t{0};
            bool any = false;
            for (int p = 0; p < 64; ++p) {
                const int px = gx * 8 + p % 8, pz = gz * 8 + p / 8, tall = hole.tall[u(px - (hole.at.x0 - kBeyond) * 8)];
                if (tall <= 0 || kind_[at(px, pz)] == Pixel::Ground) continue;
                // Its floor is a voxel, and the lowest of those lies over level 0.
                const float floor = std::max(1.0f, floor_of(hole, px, pz)), rock = walls[p].deep > 0.0f && walls[p].in < walls[p].deep ? walls[p].crest : y_[at(px, pz)];
                const float roof = std::min(floor + static_cast<float>(tall), rock - kLeft);
                if (roof < floor + kLeft) continue;
                vault.floor[u(p)] = static_cast<std::int16_t>(std::lround(floor));
                vault.roof[u(p)] = static_cast<std::int16_t>(std::lround(roof));
                // Behind the first of the dark in a cave nothing is seen of the floor.
                int seen = (hole.at.foot + 1) * 8 - 1;
                while (hole.at.cave && seen > pz && !is_in_dark(px, seen)) --seen;
                std::uint32_t rgb = 0;
                if (hole.at.cave && is_in_dark(px, seen)) vault.paint[u(p)] = paints_.of(hole.dark);
                else if (picture(px, pz, &rgb, ctx_.over_mask)) vault.paint[u(p)] = paints_.of(rgb);
                any = true;
            }
            if (!any) return 0;
            ctx_.cliff_field->vaults.push_back(vault);
            return static_cast<std::uint16_t>(ctx_.cliff_field->vaults.size());
        }
        return 0;
    }

    std::uint64_t hash_art() const {
        const CliffField& field = *ctx_.cliff_field;
        const std::uint64_t art = hash_bytes(field.art.data(), field.art.size(), static_cast<std::uint64_t>(field.w));
        return hash_bytes(field.wall.data(), field.wall.size(), art ^ static_cast<std::uint64_t>(field.wall_w));
    }

    // Rock for the walls the picture shows none of, from what it shows elsewhere, or from
    // another map where that is too little. Masonry is painted in the same browns: only what
    // the area's kit names is sure to be rock. Of cliffs with snow on them that is a quarter,
    // but no masonry stands there.
    void grow_wall(const std::vector<int>& cells) {
        CliffField& field = *ctx_.cliff_field;
        const auto in_kit = [&](int c) {  // the tile that is seen there, whatever that covers
            const WorldCell* cell = ctx_.art[u(c)];
            const unsigned hidden = hidden_layers(c);
            const auto top = std::find_if(ctx_.wall_layers.rbegin(), ctx_.wall_layers.rend(), [&](int bg) { return cell->entry[bg] != 0 && (hidden & (1u << bg)) == 0; });
            const std::uint16_t e = cell->entry[top != ctx_.wall_layers.rend() ? *top : ctx_.ground];
            const std::int16_t kit = e != 0 ? (*ctx_.cliff_tile_kit)[e & 0x3FFu] : std::int16_t{-1};
            return kit >= 0 && !ctx_.is_cave_kit(kit);
        };
        const bool snow = snow_on_rock();
        const auto n = u(w_ * h_);
        RockSource source{w_, h_, &field.art, std::vector<std::uint64_t>(n, 0), std::vector<std::uint64_t>(n, 0), {}};
        for (const int c : cells) {
            if (!snow && !in_kit(c)) continue;
            source.stone[u(c)] = ctx_.hm.stone_pixels(ctx_.x0 + c % w_, ctx_.y0 + c / w_);
            for (int p = 0; p < 64; ++p) {
                source.rock[u(c)] |= static_cast<std::uint64_t>(field.art[at(c % w_ * 8 + p % 8, c / w_ * 8 + p / 8)] != 0) << p;
            }
        }
        for (const std::uint32_t rgb : field.paints) source.light.push_back(static_cast<std::uint8_t>(255.0f * RockPaints::light_of(rgb)));
        if (snow) source.others = 8;
        RockTexture grown = grow_rock_texture(source);
        const auto kit = std::find_if(ctx_.cliff_kits->begin(), ctx_.cliff_kits->end(), [](const CliffKit& k) { return k.rock != nullptr; });
        if (grown.empty() && kit != ctx_.cliff_kits->end()) {
            grown = {kit->rock->w, kit->rock->h, {}};
            for (const std::uint32_t rgba : kit->rock->rgba) grown.paint.push_back(paints_.of(rgba));
        } else if (grown.empty()) {
            grown = grow_rock_texture(source, true);
        }
        if (grown.empty()) return;
        field.wall_w = grown.w;
        field.wall = std::move(grown.paint);
        field.wall_out = RockPaints::relief_of(field.wall, field.wall_w, true, field.paints);
    }
    // White lies on 3.6 .. 20% of the rock of the snow maps, on 0.2% elsewhere at the most.
    bool snow_on_rock() const {
        constexpr std::uint32_t kWhite = 200;
        const CliffField& field = *ctx_.cliff_field;
        std::vector<std::uint8_t> white(field.paints.size() + 1, 0);
        for (std::size_t k = 0; k < field.paints.size(); ++k) {
            const std::uint32_t rgb = field.paints[k];
            white[k + 1] = std::min({rgb & 0xFFu, rgb >> 8 & 0xFFu, rgb >> 16 & 0xFFu}) > kWhite;
        }
        std::size_t all = 0, snow = 0;
        for (const std::uint8_t paint : field.art) {
            all += paint != 0;
            snow += white[paint];
        }
        return snow * 50 > all;
    }

    // The colours of a sculpted cell's pixels, 0 where one has none: the picture's, that
    // of a top moved with it, and beyond a wall those of the ground laid there.
    void read_colours(int c) {
        const int gx = c % w_, gz = c / w_;
        if (is_past(gx, gz)) return;
        const TopEdge* edge = top_edge(c);
        const std::int32_t ground = ctx_.at(gx, gz).ground_art;
        for (int p = 0; p < 64; ++p) {
            const int px = gx * 8 + p % 8, pz = gz * 8 + p / 8;
            const std::size_t i = at(px, pz);
            if (kind_[i] == Pixel::Top && edge) up_[i] = edge->up[u(p)];
            std::uint32_t rgb = 0;
            // Ground no picture shows: beyond a wall, or under a top (PlanGrid::is_leftover).
            // Or it shows a brink there that is in the middle of the ground now.
            const bool laid = ground >= 0 && (plan(gx, gz).painted ? kind_[i] == Pixel::Rock : plan(gx, gz).borrowed ? kind_[i] == Pixel::Top && up_[i] == 0 : kind_[i] == Pixel::Rock || kind_[i] == Pixel::Ground);
            const bool found = laid ? picture(ground % w_ * 8 + p % 8, ground / w_ * 8 + p / 8, &rgb) : picture(px, rock_over_hole(px, pz - up_[i]), &rgb);
            colour_[i] = found ? rgb : 0;
            if (laid && found && kind_[i] == Pixel::Rock) kind_[i] = Pixel::Laid;
        }
    }

    // The art's own light and shadow, as relief on the rock that lies: what it paints
    // lighter than the rock round it stands out, the dark gaps between the rocks lie
    // back. A wall has its own (CliffMesh.cpp).
    void carve_relief() {
        constexpr float kDeep = 3.6f, kCrag = 4.0f;
        std::size_t k = 0;
        for (const int c : cells_) {
            const Wall* walls = &walls_[64 * k++];
            for (int p = 0; p < 64 && !is_past(c % w_, c / w_); ++p) {
                const int px = c % w_ * 8 + p % 8, pz = c / w_ * 8 + p / 8;
                const std::size_t i = at(px, pz);
                if (kind_[i] != Pixel::Rock || (walls[p].deep > 0.0f && walls[p].in < walls[p].deep)) continue;
                float far = 100.0f;
                if (lower_[i] >= 0) far = std::min(far, distance(i, lower_[i]) - (walls[p].deep > 0.0f ? walls[p].deep : 0.0f));
                if (upper_[i] >= 0) far = std::min(far, distance(i, upper_[i]));
                const float out = 2.0f * static_cast<float>(ctx_.cliff_field->art_out[i]) / 255.0f - 1.0f;
                const float crag = noise(land_x(px), land_z(pz), 27, 5);
                // Under a fall the rock is worn smooth, and out of the water. Nowhere does it
                // hide the ground it comes down from.
                y_[i] += falls(c) ? -1.5f * smooth(0.0f, 7.0f, far) : kDeep * out * smooth(0.0f, 7.0f, far) + kCrag * crag * smooth(2.0f, 16.0f, far);
                if (upper_[i] >= 0 && y_[static_cast<std::size_t>(upper_[i])] >= bed_[i] - 1.0f) y_[i] = std::min(y_[i], y_[static_cast<std::size_t>(upper_[i])] + 0.5f);
            }
        }
    }

    // ---- water ----------------------------------------------------------------

    const ArtCell& art_cell(int c) const { return ctx_.hm.at(ctx_.x0 + c % w_, ctx_.y0 + c / w_); }
    bool falls(int c) const { return art_cell(c).falls; }
    bool wet(int c) const {
        const WorldCell* cell = ctx_.art[u(c)];
        return cell && std::any_of(ctx_.light_layers.begin(), ctx_.light_layers.end(), [&](int bg) { return cell->entry[bg] != 0; });
    }

    // The mean height at a corner between pixels, of the rock there or of the
    // ground beside it; `none` where there is neither.
    float mean_at(int px, int pz, bool beside, float none) const {
        float sum = 0.0f;
        int n = 0;
        for (const int dz : {-1, 0}) {
            for (const int dx : {-1, 0}) {
                const int qx = px + dx, qz = pz + dz;
                if (qx < 0 || qz < 0 || qx >= pw_ || qz >= ph_ || kind_[at(qx, qz)] == Pixel::None) continue;
                if ((kind_[at(qx, qz)] == Pixel::Beside) != beside) continue;
                sum += beside ? y_[at(qx, qz)] : bed_[at(qx, qz)];
                ++n;
            }
        }
        return n > 0 ? sum / static_cast<float>(n) : none;
    }

    // The bed's height at a corner between pixels: the ground's where it meets
    // some, so that water crosses from one to the other without a crack, and
    // the sheet's before a path where that hangs higher.
    float bed_at(int px, int pz) const {
        const float rock = mean_at(px, pz, false, 0.0f);
        return joins_sheet(px, pz) ? std::max(rock, sheet_between(px, pz)) : mean_at(px, pz, true, rock);
    }

    template <typename Height>
    static std::array<float, 4> corners(Height height) {
        return {height(0, 0), height(8, 0), height(0, 8), height(8, 8)};
    }
    // The height at a pixel of a cell from those at its corners.
    static float between(const std::array<float, 4>& y, int px, int pz) {
        const float tx = static_cast<float>(px) / 8.0f, tz = static_cast<float>(pz) / 8.0f;
        return (y[0] * (1.0f - tx) + y[1] * tx) * (1.0f - tz) + (y[2] * (1.0f - tx) + y[3] * tx) * tz;
    }

    // A cell's water, `step` pixels a piece and those that other art covers left
    // out. `bed`: the height under a pixel's corner (px, pz) in the cell.
    template <typename Bed>
    void water_cell(std::uint16_t entry, int light, int gx, int gz, int step, Bed bed) {
        const std::uint64_t over = covered(gz * w_ + gx, light);
        if (over == ~0ull) return;
        if (over != 0) step = std::min(step, 2);
        const UvRect uv = uv_of(entry);
        const bool level_water = !falls(gz * w_ + gx);
        const float layer = layer_of(entry, false) + (level_water ? kPoolLayer : 0.0f);
        const float fade = around_.fade(gx, gz);
        const auto corner = [&](int px, int pz) {
            const float tx = static_cast<float>(px) / 8.0f, tz = static_cast<float>(pz) / 8.0f;
            return TileVertex{static_cast<float>(gx * 8 + px), bed(px, pz) + ctx_.cfg.light_lift, static_cast<float>(gz * 8 + pz),
                              uv.u0 + (uv.u1 - uv.u0) * tx, uv.v0 + (uv.v1 - uv.v0) * tz, layer, 1.0f, fade};
        };
        const auto on_wall = [&](int px, int pz) {
            const Wall* wall = level_water ? nullptr : wall_at(gx * 8 + px, gz * 8 + pz);
            return wall && wall->in < wall->deep;
        };
        const float source = level_water ? pool_beside(gx, gz) : heads_[u(gz * w_ + gx)];
        const float highest = is_slope(gx, gz) ? source + kSplash : 1e9f;
        for (int z = 0; z < 8; z += step) {
            for (int x = 0; x < 8; x += step) {
                if ((step == 2 && std::popcount(over >> (z * 8 + x) & 0x0303ull) >= 2) || on_wall(x, z)) continue;
                const std::array<TileVertex, 4> quad{corner(x, z), corner(x + step, z), corner(x + step, z + step), corner(x, z + step)};
                const auto [low, high] = std::minmax({quad[0].y, quad[1].y, quad[2].y, quad[3].y});
                if ((level_water && high - low > kCell) || high > highest) continue;  // over the edge of its bank, or up a cliff
                push_quad(ctx_.out->light, quad[0], quad[1], quad[2], quad[3]);
            }
        }
    }

    // The sea before a cliff the map cuts off is not in its picture (PlanCell::from_x): it
    // goes on up to the wall, over the rest of the cell that stands in it.
    void flood_foot(int gx, int gz) {
        for (const SideStep& s : kSides) {
            const int nx = gx + s.dx, nz = gz + s.dz;
            if (!cell_inside(nx, nz)) continue;
            const PlanCell pool = plan(nx, nz);
            const WorldCell* cell = ctx_.art[u(nz * w_ + nx)];
            if (pool.kind != PlanCell::Kind::Water || pool.deck >= 0 || (pool.from_x == 0 && pool.from_y == 0) || !cell) continue;
            for (const int bg : ctx_.light_layers) {
                const std::uint16_t entry = cell->entry[bg];
                if (!entry || !ctx_.world.ground_light_layer(bg)) continue;
                const UvRect uv = uv_of(entry);
                const float x = static_cast<float>(gx * 8), z = static_cast<float>(gz * 8), y = static_cast<float>(pool.level) * kCell + ctx_.cfg.light_lift;
                const float layer = layer_of(entry, false), fade = around_.fade(gx, gz);
                push_quad(ctx_.out->light, TileVertex{x, y, z, uv.u0, uv.v0, layer, 1.0f, fade}, TileVertex{x + kCell, y, z, uv.u1, uv.v0, layer, 1.0f, fade},
                          TileVertex{x + kCell, y, z + kCell, uv.u1, uv.v1, layer, 1.0f, fade}, TileVertex{x, y, z + kCell, uv.u0, uv.v1, layer, 1.0f, fade});
            }
            return;
        }
    }

    // The wall a pixel is part of or lies behind, null where there is none.
    const Wall* wall_at(int px, int pz) const {
        if (index_.empty() || !pixel_inside(px, pz)) return nullptr;
        const int k = index_[u(pz / 8 * w_ + px / 8)];
        if (k < 0) return nullptr;
        const Wall& wall = walls_[u(k * 64 + pz % 8 * 8 + px % 8)];
        return wall.deep > 0.0f ? &wall : nullptr;
    }

    // Where a column of pixels goes down a wall, from north to south.
    struct Drop {
        float from_z = 0.0f, to_z = 0.0f, crest = 0.0f, foot = 0.0f;
    };
    // The first at or south of a row and north of another. False: none. It ends at the lowest
    // place: nothing goes down the back of a wall, or one that runs away from the viewer.
    bool find_drop(int px, int from, int to, Drop* drop) const {
        const auto on_wall = [&](int pz) {
            const Wall* wall = wall_at(px, pz);
            return wall && wall->in < wall->deep ? wall : nullptr;
        };
        for (int pz = from; pz < to; ++pz) {
            if (!on_wall(pz)) continue;
            const int first = pz;
            int lowest = pz;
            while (on_wall(pz + 1)) {
                if (bed_[at(px, ++pz)] < bed_[at(px, lowest)]) lowest = pz;
            }
            *drop = {static_cast<float>(first), static_cast<float>(lowest + 1), on_wall(first)->crest, on_wall(lowest)->foot};
            if (bed_[at(px, first)] - bed_[at(px, lowest)] > 4.0f) return drop->crest > drop->foot + 4.0f;
        }
        return false;
    }

    // How high the pool lies that feeds each fall, far up where none is seen to.
    void find_heads() {
        heads_.assign(u(w_ * h_), 1e9f);
        std::vector<std::uint8_t> seen(heads_.size(), 0);
        for (int start = 0; start < w_ * h_; ++start) {
            if (seen[u(start)] || !falls(start)) continue;
            std::vector<int> fall{start};
            seen[u(start)] = 1;
            float head = -1e9f;
            for (std::size_t k = 0; k < fall.size(); ++k) {
                const int gx = fall[k] % w_, gz = fall[k] / w_;
                const PlanCell above = plan(gx, gz - 1);
                if (gz > 0 && above.kind == PlanCell::Kind::Water && !falls(fall[k] - w_)) head = std::max(head, static_cast<float>(above.level) * kCell);
                for (const SideStep& s : kSides) {
                    const int next = (gz + s.dz) * w_ + gx + s.dx;
                    if (!cell_inside(gx + s.dx, gz + s.dz) || seen[u(next)] || !falls(next)) continue;
                    seen[u(next)] = 1;
                    fall.push_back(next);
                }
            }
            for (const int c : fall) heads_[u(c)] = head > -1e8f ? head : 1e9f;
        }
    }

    // px a fall hangs out from its wall: where that turns, its stones stand out as far, for only
    // straight on is the rock under a fall worn (export_cell).
    static constexpr float kBefore = 5.5f;
    // A wall may turn within a cell: a sheet as wide as that would cut through its corner.
    static constexpr std::size_t kSlices = 4;
    using Edges = std::array<float, kSlices + 1>;  // of the slices of a cell, from west to east
    static float slice_x(int gx, std::size_t k) { return static_cast<float>(gx * 8) + kCell * static_cast<float>(k) / static_cast<float>(kSlices); }
    static float slice_u(const UvRect& uv, std::size_t k) { return uv.u0 + (uv.u1 - uv.u0) * static_cast<float>(k) / static_cast<float>(kSlices); }
    // The water that lies on the rock goes on to there over the edge of a wall: `z` and `y` of
    // that along the cell, and how far it is from there to the sheet that hangs before it.
    void lay_lip(std::uint16_t entry, int gx, const Edges& z, const Edges& y, const Edges& reach = {}) {
        if (entry == 0) return;
        const UvRect uv = uv_of(entry);
        const auto corner = [&](std::size_t k, float out) {
            return TileVertex{slice_x(gx, k), y[k] + ctx_.cfg.light_lift, z[k] + out, slice_u(uv, k),
                              uv.v0 + (uv.v1 - uv.v0) * (out + kBefore) / kCell, layer_of(entry, false), 1.0f, around_.fade(gx, static_cast<int>(z[0]) / 8)};
        };
        const auto out = [&](std::size_t k) { return kBefore + reach[k]; };
        for (std::size_t k = 0; k < kSlices; ++k) push_quad(ctx_.out->light, corner(k, -kBefore), corner(k + 1, -kBefore), corner(k + 1, out(k + 1)), corner(k, out(k)));
    }

    // How far out the wall stands at a height, beside a line between two columns of pixels. It
    // may turn a corner under the fall, and the water goes straight on over that.
    float wall_front(int px, float y, const Drop& d) const {
        constexpr int kRound = 8, kOut = 14;  // columns to either side; px before the foot there
        const int from = std::max(0, static_cast<int>(d.from_z) - kRound), to = std::min(ph_, static_cast<int>(d.to_z) + kOut);
        for (int pz = to - 1; pz >= from; --pz) {
            for (int x = px - kRound; x < px + kRound; ++x) {
                if (pixel_inside(x, pz) && kind_[at(x, pz)] == Pixel::Rock && bed_[at(x, pz)] >= y && falls(pz / 8 * w_ + x / 8)) return static_cast<float>(pz + 1);
            }
        }
        return 0.0f;
    }

    // The water of a fall hangs before the wall it goes down: the picture's own streaks,
    // upright, a tile of them to every tile it falls.
    void hang_falls(int gx) {
        const auto light_of_cell = [&](int gz) {
            const WorldCell* cell = cell_inside(gx, gz) ? ctx_.art[u(gz * w_ + gx)] : nullptr;
            if (!cell || !falls(gz * w_ + gx)) return std::uint16_t{0};
            for (const int bg : ctx_.light_layers) {
                if (cell->entry[bg]) return cell->entry[bg];
            }
            return std::uint16_t{0};
        };
        for (int gz = 0; gz < h_; ++gz) {
            if (!is_slope(gx, gz) || light_of_cell(gz) == 0) continue;
            int last = gz;
            while (is_slope(gx, last + 1) && light_of_cell(last + 1) != 0) ++last;
            const float head = heads_[u(gz * w_ + gx)];
            Drop middle;
            for (int from = gz * 8; find_drop(gx * 8 + 4, from, last * 8 + 8, &middle); from = static_cast<int>(middle.to_z) + 1) {
                if (is_path_behind(gx, static_cast<int>(middle.to_z) / 8)) continue;  // it goes on over the walker
                // Between two slices the sheet goes on at the mean of both columns there.
                std::array<Drop, kSlices + 1> edge;
                edge.fill(middle);
                for (std::size_t k = 0; k < edge.size(); ++k) {
                    Drop sum{};
                    int n = 0;
                    const int first = gx * 8 + static_cast<int>(k) * 8 / static_cast<int>(kSlices);
                    for (const int px : {first - 1, first}) {
                        Drop d;
                        if (px < 0 || !find_drop(px, std::max(0, static_cast<int>(middle.from_z) - 12), static_cast<int>(middle.to_z), &d)) continue;
                        sum = {sum.from_z + d.from_z, sum.to_z + d.to_z, sum.crest + d.crest, sum.foot + d.foot};
                        ++n;
                    }
                    const auto share = static_cast<float>(n);
                    if (n > 0) edge[k] = {sum.from_z / share, sum.to_z / share, sum.crest / share, sum.foot / share};
                }
                if (middle.foot > head - 4.0f) continue;  // the rock beside it
                middle.crest = std::min(middle.crest, std::max(head, middle.foot));
                for (Drop& d : edge) d.crest = std::min(d.crest, std::max(head, d.foot));
                const float tall = middle.crest - middle.foot;
                const int rows = std::max(1, static_cast<int>(std::lround(tall / kCell)));
                const int foot_row = std::clamp((static_cast<int>(middle.to_z) - 1) / 8, gz, last);
                constexpr int kParts = 2;  // of each tile, from its foot up
                const auto sheet = [&](std::size_t k, float t) {
                    const Drop& d = edge[k];
                    return std::max(d.to_z + (d.from_z - d.to_z) * t, wall_front(gx * 8 + static_cast<int>(k) * 8 / static_cast<int>(kSlices), d.foot + (d.crest - d.foot) * t, d));
                };
                for (int part = 0; part < rows * kParts; ++part) {
                    const std::uint16_t entry = light_of_cell(foot_row - part / kParts % (foot_row - gz + 1));
                    const UvRect uv = uv_of(entry);
                    const auto corner = [&](std::size_t k, int up) {
                        const Drop& d = edge[k];
                        const float t = static_cast<float>(part + up) / static_cast<float>(rows * kParts);
                        return TileVertex{slice_x(gx, k), d.foot + (d.crest - d.foot) * t + (part + up == rows * kParts ? ctx_.cfg.light_lift : 0.0f), sheet(k, t) + kBefore, slice_u(uv, k),
                                          uv.v1 - (uv.v1 - uv.v0) * static_cast<float>(part % kParts + up) / static_cast<float>(kParts),
                                          layer_of(entry, false), 1.0f, around_.fade(gx, foot_row)};
                    };
                    for (std::size_t k = 0; k < kSlices; ++k) push_quad(ctx_.out->light, corner(k, 1), corner(k + 1, 1), corner(k + 1, 0), corner(k, 0));
                }
                Edges z{}, y{}, reach{};
                for (std::size_t k = 0; k < edge.size(); ++k) {
                    z[k] = edge[k].from_z;
                    y[k] = edge[k].crest;
                    reach[k] = std::max(0.0f, sheet(k, 1.0f) - z[k]);
                }
                lay_lip(light_of_cell(std::clamp(static_cast<int>(middle.from_z) / 8, gz, last)), gx, z, y, reach);
            }
            gz = last;
        }
    }

    // The level of the pool a rock cell stands in, far off if in none; and how
    // far up its foot that shows, where the art draws foam.
    static constexpr float kSplash = 5.0f;
    float pool_beside(int gx, int gz) const {
        float pool = 1e9f;
        for (int dz = -1; dz <= 1; ++dz) {
            for (int dx = -1; dx <= 1; ++dx) {
                const PlanCell p = plan(gx + dx, gz + dz);
                if (cell_inside(gx + dx, gz + dz) && p.kind == PlanCell::Kind::Water) pool = std::min(pool, static_cast<float>(p.level) * kCell);
            }
        }
        return pool;
    }

    // A model that brings its own light clears that layer over its box.
    bool in_light_box(int gx, int gz) const {
        const int wx = ctx_.x0 + gx, wy = ctx_.y0 + gz;
        return std::any_of(light_boxes_.begin(), light_boxes_.end(), [&](const PropClear& pc) {
            return wx >= pc.x0 && wx <= pc.x1 && wy >= pc.y0 && wy <= pc.y1;
        });
    }

    // The layers of a cell whose art something else in the scene stands for. Not
    // under a bridge: the picture there is another cell's.
    unsigned hidden_layers(int c) const {
        const PlanCell self = plan(c % w_, c / w_);
        if (self.from_x != 0 || self.from_y != 0) return 0;
        const ArtCell& art = art_cell(c);
        const unsigned replaced = ctx_.hide_layers && u(c) < ctx_.hide_layers->size() ? (*ctx_.hide_layers)[u(c)] : 0;
        const unsigned top = art.under_top && self.kind == PlanCell::Kind::Rock && !self.vault ? ctx_.over_mask : 0;
        return art.tree_layers | art.eave_layers | replaced | top;
    }

    std::vector<bool> walked_props() const {
        std::vector<bool> walked(ctx_.hm.prop_clears().size(), false);
        for (int c = 0; c < w_ * h_; ++c) {
            const ArtCell& art = art_cell(c);
            if (art.prop >= 0 && ctx_.world.walk(ctx_.x0 + c % w_, ctx_.y0 + c / w_) == Walk::Open) walked[u(art.prop)] = true;
        }
        return walked;
    }

    // Whether a layer goes on past a cell on all sides.
    bool is_within(int c, int bg) const {
        const int gx = c % w_, gz = c / w_;
        return std::all_of(kSides.begin(), kSides.end(), [&](const SideStep& s) {
            const WorldCell* next = cell_inside(gx + s.dx, gz + s.dz) ? ctx_.art[u((gz + s.dz) * w_ + gx + s.dx)] : nullptr;
            return next && next->entry[bg] != 0;
        });
    }

    // The pixels of a cell that art drawn before a light layer covers. What a
    // model replaces does not, nor a crown over a pool; but on land a tree's
    // tiles, its shadow and all, are drawn over leftovers.
    std::uint64_t covered(int c, int light) const {
        const WorldCell* cell = ctx_.art[u(c)];
        const ArtCell& art = art_cell(c);
        const PlanCell self = plan(c % w_, c / w_);
        unsigned hidden = art.prop >= 0 || self.kind == PlanCell::Kind::Water ? hidden_layers(c) : 0;
        // A roof or a tower in a pool stands as its model, and the pool goes on behind it (2/35).
        // A model he walks on is a bridge over it (4/53).
        if (art.prop >= 0 && !bridges_[u(art.prop)] && !art.falls && !is_slope(c % w_, c / w_) && is_within(c, light)) hidden |= ~(1u << ctx_.ground);
        const int order = ctx_.world.bg_priority(light) * 4 + light;
        std::uint64_t mask = 0;
        for (const int bg : ctx_.wall_layers) {
            const std::uint16_t e = cell->entry[bg];
            if (!e || !ctx_.tile_rgba || (hidden & (1u << bg)) != 0 || ctx_.world.bg_priority(bg) * 4 + bg > order) continue;
            const std::uint8_t* t = ctx_.tile_px(e);
            for (int p = 0; p < 64; ++p) {
                const int x = (e & 0x0400u) ? 7 - p % 8 : p % 8, y = (e & 0x0800u) ? 7 - p / 8 : p / 8;
                if (t[(y * 8 + x) * 4 + 3] != 0) mask |= 1ull << p;
            }
        }
        return mask;
    }

    // Whether the picture shows the water of a cell, not other art before nearly all of it.
    bool shows_water(int c) const {
        constexpr int kFew = 24;  // px
        const WorldCell* cell = ctx_.art[u(c)];
        return cell && std::any_of(ctx_.light_layers.begin(), ctx_.light_layers.end(), [&](int bg) {
            return cell->entry[bg] != 0 && std::popcount(~covered(c, bg)) >= kFew;
        });
    }

    // Over a path behind a fall the water hangs free: from the rock at the
    // path's back to its outer edge. The fall's sides cover their cells in part; a
    // single cell under it is only the corner of a path that goes by before it.
    bool is_path_behind(int gx, int gz) const {
        const auto is_path = [&](int x) {
            return cell_inside(x, gz) && !is_slope(x, gz) && wet(gz * w_ + x) && plan(x, gz).kind == PlanCell::Kind::Floor;
        };
        const auto is_wet_path = [&](int x) { return is_path(x) && falls(gz * w_ + x) && shows_water(gz * w_ + x); };
        const auto is_under_fall = [&](int x) { return is_wet_path(x) && (is_wet_path(x - 1) || is_wet_path(x + 1)); };
        return is_under_fall(gx) || (is_path(gx) && (is_under_fall(gx - 1) || is_under_fall(gx + 1)));
    }
    // The brink it falls from, on a line between two columns of the grid: that of the wall
    // whose foot is the back of the path. False: there is none.
    bool find_brink(int x, int first, float* z, float* y) const {
        constexpr int kBack = 32;  // px
        float brinks = 0.0f;
        *z = *y = 0.0f;
        for (const int px : {x * 8 - 1, x * 8}) {
            Drop d;
            for (int from = std::max(0, first * 8 - kBack); find_drop(px, from, first * 8, &d); from = static_cast<int>(d.to_z) + 1) {
                if (d.to_z < static_cast<float>(first * 8 - 2)) continue;
                *z += d.from_z;
                *y += d.crest;
                brinks += 1.0f;
            }
        }
        *z /= std::max(brinks, 1.0f);
        *y /= std::max(brinks, 1.0f);
        return brinks > 0.0f;
    }
    // From there to the back of the path.
    void hang_from_brink(std::uint16_t entry, int gx, int gz) {
        std::array<float, 2> z{}, y{};
        for (int side = 0; side < 2; ++side) {
            if (!find_brink(gx + side, gz, &z[u(side)], &y[u(side)])) return;
        }
        Edges lip_z{}, lip_y{};
        for (std::size_t k = 0; k < lip_z.size(); ++k) {
            const float t = static_cast<float>(k) / static_cast<float>(kSlices);
            lip_z[k] = z[0] + (z[1] - z[0]) * t;
            lip_y[k] = y[0] + (y[1] - y[0]) * t;
        }
        const UvRect uv = uv_of(entry);
        const float layer = layer_of(entry, false), fade = around_.fade(gx, gz), lift = ctx_.cfg.light_lift;
        const auto corner = [&](int side, bool brink) {
            const auto back = static_cast<float>(gz * 8);
            const float v = uv.v1 - (uv.v1 - uv.v0) * std::min(1.0f, (back - z[u(side)]) / kCell);
            return TileVertex{static_cast<float>((gx + side) * 8), (brink ? y[u(side)] : sheet_at(gx + side, gz)) + lift, brink ? z[u(side)] + kBefore : back,
                              side == 0 ? uv.u0 : uv.u1, brink ? v : uv.v1, layer, 1.0f, fade};
        };
        lay_lip(entry, gx, lip_z, lip_y);
        push_quad(ctx_.out->light, corner(0, true), corner(1, true), corner(1, false), corner(0, false));
    }
    // Its height at a corner of the grid, the lower of what both columns beside
    // it say. Before the wall it leaves the walker room.
    static constexpr float kHeadroom = 28.0f;
    float sheet_at(int x, int z) const {
        float lowest = 1e9f;
        for (const int side : {x - 1, x}) {
            const int cell = is_path_behind(side, z) ? z : z - 1;
            if (!is_path_behind(side, cell)) continue;
            int first = cell, last = cell;
            while (is_path_behind(side, first - 1)) --first;
            while (is_path_behind(side, last + 1)) ++last;
            const float low = ground_at(side, last, 4, 7);
            float high = is_slope(side, first - 1) ? std::max(low + kHeadroom, mean_at(x * 8, first * 8, false, low)) : low;
            float brink_z = 0.0f, brink = 0.0f;
            if (find_brink(x, first, &brink_z, &brink)) {
                const auto outer = static_cast<float>((last + 1) * 8);
                high = std::max(low + kHeadroom, low + (brink - low) * (outer - static_cast<float>(first * 8)) / (outer - brink_z));
            }
            const float t = static_cast<float>(z - first) / static_cast<float>(last + 1 - first);
            lowest = std::min(lowest, high + (low - high) * t);
        }
        return lowest;
    }

    // Whether water goes there from the rock it falls over to such a sheet.
    bool joins_sheet(int px, int pz) const {
        bool rock = false, sheet = false;
        for (const int z : {(pz + 7) / 8 - 1, pz / 8}) {
            for (const int x : {(px + 7) / 8 - 1, px / 8}) {
                rock |= is_slope(x, z) && wet(z * w_ + x);
                sheet |= is_path_behind(x, z);
            }
        }
        return rock && sheet;
    }
    // The sheet's height on an edge between two cells.
    float sheet_between(int px, int pz) const {
        const int x = px / 8, z = pz / 8;
        const float t = static_cast<float>(px % 8 + pz % 8) / 8.0f, from = sheet_at(x, z);
        return t > 0.0f ? from + (sheet_at(x + (px % 8 != 0), z + (pz % 8 != 0)) - from) * t : from;
    }

    // The colour of a pixel of the map's picture, without what stands before the
    // land there: a tree's crown, a model's own art; `without`: more layers to leave out.
    bool picture(int wide_px, int wide_pz, std::uint32_t* out, unsigned without = 0) const {
        if (wide_pz < 0) return false;
        const int c = wide_pz / 8 * w_ + wide_px / 8, px = wide_px % 8, pz = wide_pz % 8;
        const WorldCell* cell = ctx_.art[u(c)];
        if (!cell || !ctx_.tile_rgba) return false;
        const unsigned hidden = hidden_layers(c) | without;
        std::uint32_t rgb = 0;
        bool found = false;
        const auto look = [&](int bg) {
            const std::uint16_t e = cell->entry[bg];
            if (!e || found || (hidden & (1u << bg)) != 0) return;
            const std::uint8_t* t = ctx_.tile_px(e) + (((e & 0x0800u) ? 7 - pz : pz) * 8 + ((e & 0x0400u) ? 7 - px : px)) * 4;
            if (t[3] == 0) return;
            rgb = static_cast<std::uint32_t>(t[0]) | static_cast<std::uint32_t>(t[1]) << 8 | static_cast<std::uint32_t>(t[2]) << 16 | 0xFF000000u;
            found = true;
        };
        for (auto bg = ctx_.wall_layers.rbegin(); bg != ctx_.wall_layers.rend(); ++bg) look(*bg);
        look(ctx_.ground);
        *out = rgb;
        return found;
    }

    // RockSlopeTile's unit. Rock is a voxel deep at the least, or the lowest of
    // the map would not be drawn; past the field it may lie below that.
    static std::int16_t to_eighths(float px, float least) {
        return static_cast<std::int16_t>(std::lround(std::clamp(px, least, 4000.0f) * 8.0f));
    }

    void export_cell(int c, const Wall* walls) {
        const int gx = c % w_, gz = c / w_;
        if (is_past(gx, gz)) return;
        const std::uint8_t fade = static_cast<std::uint8_t>(std::clamp(
            static_cast<int>(std::lround(around_.fade(gx, gz) * static_cast<float>(HeightModel::kFrontierTiles))), 0,
            HeightModel::kFrontierTiles));
        if (fade == 0) return;
        const TopEdge* edge = top_edge(c);
        const bool rim = hangs(plan(gx, gz)) || (edge && edge->low < 0.0f);
        const float lowest = rim ? kOpen : 0.0f;
        bool any = !rim;
        constexpr float kWorn = 4.0f;  // px water has worn a wall away
        const bool falling = falls(c);
        const auto quarters = [](float px) { return static_cast<std::uint8_t>(std::clamp(px * 4.0f, 0.0f, 255.0f)); };
        RockSlopeTile tile;
        tile.hangs = rim ? 1 : 0;
        for (int p = 0; p < 64; ++p) {
            const std::size_t i = at(gx * 8 + p % 8, gz * 8 + p / 8);
            any = any || y_[i] > kOpen + 1.0f;
            tile.top[u(p)] = to_eighths(y_[i], lowest + 1.0f);
            tile.paint[u(p)] = colour_[i] != 0 ? paints_.of(colour_[i]) : std::uint8_t{0};
            const Wall& wall = walls[p];
            if (wall.deep <= 0.0f) continue;
            tile.foot[u(p)] = static_cast<std::int16_t>(std::max(lowest, wall.foot));
            tile.crest[u(p)] = static_cast<std::int16_t>(std::max(lowest + 1.0f, wall.crest));
            tile.deep[u(p)] = std::max<std::uint8_t>(1, quarters(wall.deep));
            tile.in[u(p)] = quarters(falling ? wall.in - kWorn : wall.in);
            tile.along[u(p)] = wall.along;
            tile.row[u(p)] = wall.row;
            tile.brink[u(p)] = std::max<std::int16_t>(0, wall.brink);
            tile.shown[u(p)] = wall.shown;
            tile.turn[u(p)] = wall.turn;
        }
        if (!any) return;
        tile.vault = holes_.empty() ? std::uint16_t{0} : export_vault(c, walls);
        for (std::size_t s = 0; s < kSides.size(); ++s) {
            const int nx = gx + kSides[s].dx, nz = gz + kSides[s].dz;
            tile.beside[s].fill(RockSlopeTile::kNoGround);
            const bool past = cell_inside(nx, nz) && is_past(nx, nz);
            if (!past && !is_ground(nx, nz)) continue;
            for (int k = 0; k < 8; ++k) {
                const int px = kSides[s].dx == 0 ? k : (kSides[s].dx > 0 ? 0 : 7), pz = kSides[s].dz == 0 ? k : (kSides[s].dz > 0 ? 0 : 7);
                if (past) {  // the map beside this one draws that, and not quite as it is known here
                    constexpr float kLess = 14.0f;
                    const float there = is_slope(nx, nz) ? y_[at(nx * 8 + px, nz * 8 + pz)] : ground_at(nx, nz, px, pz);
                    tile.beside[s][u(k)] = to_eighths(there - kLess, 0.0f);
                    continue;
                }
                tile.beside[s][u(k)] = to_eighths(ground_at(nx, nz, px, pz), 0.0f);
                std::uint32_t rgb = 0;
                const std::int32_t art = ctx_.at(nx, nz).art;
                if (art >= 0 && picture(art % w_ * 8 + px, art / w_ * 8 + pz, &rgb)) tile.beside_paint[s][u(k)] = paints_.of(rgb);
            }
        }
        CliffColumn& column = ctx_.cliff_field->cols[u(c)];
        const std::int16_t own_kit = ctx_.cell_cliff_kit(ctx_.art[u(c)]);
        column.kit = own_kit >= 0 && !ctx_.is_cave_kit(own_kit) ? own_kit : ctx_.area_cliff_kit;
        if (column.kit < 0) return;
        column.fade_step = fade;
        column.slope = static_cast<std::int32_t>(ctx_.cliff_field->slopes.size());
        ctx_.cliff_field->slopes.push_back(tile);
    }

    TerrainBuildCtx& ctx_;
    const SlopeSurroundings& around_;
    const int w_, h_, pw_, ph_;
    const std::vector<PropClear> light_boxes_ = light_clears(ctx_.hm);
    const std::vector<bool> bridges_ = walked_props();  // of the props by their clear boxes
    std::vector<int> cells_, row_cells_;     // by rows; where each row of them begins
    std::vector<int> index_;                 // per cell: its place in `cells_`, or -1
    std::vector<float> y_;
    std::vector<float> bed_;                 // y_ before the art's relief
    std::vector<std::int32_t> lower_, upper_;  // the pixels a wall through each would start and end at, or -1
    std::vector<Wall> walls_;                // 64 to each of `cells_`
    // Painted rock in one column of pixels: its rows, and those where the cliff's foot and
    // its brink run there.
    struct PaintedRun {
        int px = 0, first = 0, last = 0, brink = 0, foot = 0;
    };
    std::vector<PaintedRun> runs_;
    std::vector<PlanHole> found_;                  // the holes the picture shows; cells of the grid
    std::vector<Hole> holes_;
    std::vector<float> heads_;               // per cell of a fall: the level it comes from (find_heads)
    std::vector<std::int32_t> run_;          // per pixel: the one it is in, or -1
    std::vector<std::uint8_t> up_;           // how many pixels north each one's art is painted
    std::vector<Pixel> kind_;
    std::vector<std::uint32_t> colour_;
    RockPaints paints_{&ctx_.cliff_field->paints};
};

}  // namespace

void build_slopes_and_water(TerrainBuildCtx& ctx, const SlopeSurroundings& around) {
    SlopeSculptor sculptor(ctx, around);
    if (ctx.use_cliffs) sculptor.build();
    sculptor.lay_water();
}

}  // namespace log2v::detail
