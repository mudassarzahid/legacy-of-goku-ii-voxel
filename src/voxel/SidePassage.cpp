// The way out at the side of a room: a short passage whose north wall the picture shows, while the
// front wall it cuts away hides the whole floor. He walks there, so the floor goes on under him and
// the border in front of it moves to where he can walk no further. A way out to the front whose floor
// the picture leaves black gets the room's floor too.
#include <algorithm>
#include <vector>

#include "voxel/TerrainInternal.h"

namespace log2v::detail {
namespace {

struct Passage {
    int x0 = 0, x1 = 0;  // art cells, the last one in it
    int row = 0;         // the first row he walks on, right under its wall
    int border = 0;      // the row of the border drawn along the wall's foot
    int deep = 0;        // rows of floor from `row` on
    int room = 0;        // -1: the room lies west of it, 1: east
    int level = 0;
    int near() const { return room < 0 ? x0 : x1; }
    int far() const { return room < 0 ? x1 : x0; }
};

bool painted_over_him(const TerrainBuildCtx& ctx, int x, int y) {
    const WorldCell* cell = ctx.art[static_cast<std::size_t>(y * ctx.w + x)];
    for (int bg = 0; cell && bg < 4; ++bg) {
        if ((ctx.over_mask & (1u << bg)) != 0 && !ctx.world.light_layer(bg) && cell->entry[bg] != 0) return true;
    }
    return false;
}

bool open(const TerrainBuildCtx& ctx, int x, int y) {
    return x >= 0 && y >= 0 && x < ctx.w && y < ctx.h && ctx.world.walk(ctx.x0 + x, ctx.y0 + y) == Walk::Open;
}

bool is_border(const TerrainBuildCtx& ctx, int x, int y) {
    const ArtCell& a = ctx.hm.at(ctx.x0 + x, ctx.y0 + y);
    return !a.outside && !a.stood && a.prop < 0 && painted_over_him(ctx, x, y);
}

bool is_floor(const TerrainBuildCtx& ctx, int x, int y, int level) {
    if (!open(ctx, x, y)) return false;
    const ArtCell& a = ctx.hm.at(ctx.x0 + x, ctx.y0 + y);
    return !a.outside && !a.stood && a.prop < 0 && a.lift == level && !painted_over_him(ctx, x, y);
}

// Rows from the border on where he walks on what is not painted.
int hidden_rows(const TerrainBuildCtx& ctx, int x, int y) {
    constexpr int kMost = 6;
    int n = 0;
    while (n < kMost && open(ctx, x, y + n) && (ctx.hm.at(ctx.x0 + x, ctx.y0 + y + n).outside || is_border(ctx, x, y + n))) ++n;
    return n;
}

// The last row of the wall's own picture, where he already walks: the border follows right under it.
bool is_wall_foot(const TerrainBuildCtx& ctx, int x, int y) {
    const ArtCell& a = ctx.hm.at(ctx.x0 + x, ctx.y0 + y);
    if (!open(ctx, x, y) || a.outside || a.stood || a.prop >= 0 || painted_over_him(ctx, x, y) || !is_border(ctx, x, y + 1)) return false;
    const auto tile = [&](int at) {
        const WorldCell* cell = at < 0 || at >= ctx.w ? nullptr : ctx.art[static_cast<std::size_t>(y * ctx.w + at)];
        return cell ? cell->entry[ctx.ground] & 0x3FF : 0;
    };
    constexpr int kFloorNear = 8;
    for (int d = 2; d <= kFloorNear; ++d) {
        if (tile(x - d) == tile(x) || tile(x + d) == tile(x)) return false;  // floor
    }
    return true;
}

std::vector<Passage> find_passages(const TerrainBuildCtx& ctx) {
    constexpr int kWideFrom = 2, kWideTo = 5, kDeep = 2;
    std::vector<Passage> found;
    const auto rows = [&](int x, int y) { return is_wall_foot(ctx, x, y) ? 1 + hidden_rows(ctx, x, y + 1) : hidden_rows(ctx, x, y); };
    const auto along_wall = [&](int x, int y) {
        return x < ctx.w && (is_border(ctx, x, y) || is_wall_foot(ctx, x, y)) && ctx.hm.at(ctx.x0 + x, ctx.y0 + y - 1).stood && rows(x, y) >= kDeep;
    };
    for (int y = 1; y < ctx.h; ++y) {
        for (int x = 0; x < ctx.w; ++x) {
            if (!along_wall(x, y)) continue;
            Passage p;
            p.x0 = x;
            p.row = p.border = y;
            p.level = ctx.hm.at(ctx.x0 + x, ctx.y0 + y).lift;
            p.deep = rows(x, y);
            if (is_wall_foot(ctx, x, y)) p.border = y + 1;
            while (along_wall(x + 1, y)) {
                p.deep = std::min(p.deep, rows(++x, y));
                if (is_wall_foot(ctx, x, y)) p.border = y + 1;
            }
            p.x1 = x;
            const auto room_at = [&](int side) {
                for (int k = 0; k < p.deep; ++k) {
                    if (side < 0 || side >= ctx.w || !is_floor(ctx, side, y + k, p.level)) return false;
                }
                return true;
            };
            const bool west = room_at(p.x0 - 1), east = room_at(p.x1 + 1);
            const int wide = p.x1 - p.x0 + 1;
            if (west == east || wide < kWideFrom || wide > kWideTo) continue;
            p.room = west ? -1 : 1;
            found.push_back(p);
        }
    }
    return found;
}

// The room's floor goes on into the passage, in the pattern of two tiles that floors have.
void lay_floor(TerrainBuildCtx& ctx, const Passage& p) {
    for (int k = 0; k < p.deep; ++k) {
        const int y = p.row + k, first = p.near() + p.room;
        for (int x = p.x0; x <= p.x1; ++x) {
            const int out = std::abs(x - first);
            int from = first + p.room * (out % 2);
            for (int more = 0; more < 4 && !is_floor(ctx, from, y, p.level); ++more) from += 2 * p.room;
            if (from < 0 || from >= ctx.w || !is_floor(ctx, from, y, p.level)) from = first;
            GridCell& g = ctx.at(x, y + p.level);
            g = GridCell{};
            g.top = static_cast<std::int16_t>(p.level);
            g.art = y * ctx.w + from;
            g.fill = g.hide_over = true;
        }
    }
}

// The column of its wall that the picture hides under the border is one more of those beside it.
void copy_wall(TerrainBuildCtx& ctx, const Passage& p, int to) {
    const int gz = p.row - 1 + p.level;
    int from = to;
    for (int x = p.x0; x <= p.x1; ++x) {
        if (!painted_over_him(ctx, x, p.row - 2) && (from == to || std::abs(x - to) < std::abs(from - to))) from = x;
    }
    if (from == to || !painted_over_him(ctx, to, p.row - 2) || ctx.at(to, gz).top != ctx.at(from, gz).top) return;
    ctx.at(to, gz) = ctx.at(from, gz);
    for (int up = 0; up < ctx.at(from, gz).top; ++up) {
        if (const auto it = ctx.faces.find(face_key(from, gz, up)); it != ctx.faces.end()) ctx.faces[face_key(to, gz, up)] = it->second;
    }
}

void lay_border(TerrainBuildCtx& ctx, int x, int gz, int level, int art) {
    if (gz < 0 || gz >= ctx.gh) return;
    GridCell& g = ctx.at(x, gz);
    g = GridCell{};
    g.top = static_cast<std::int16_t>(level);
    g.art = art;
}

void build_passage(TerrainBuildCtx& ctx, const Passage& p) {
    const int end = p.row + p.deep, wall = p.row - 1 + p.level;
    lay_floor(ctx, p);
    for (int x = p.x0; x <= p.x1; ++x) lay_border(ctx, x, end + p.level, p.level, p.border * ctx.w + x);
    for (int k = 0; k < p.deep; ++k) lay_border(ctx, p.far(), p.row + k + p.level, p.level, (p.row - 2) * ctx.w + p.far());
    copy_wall(ctx, p, p.far());
    copy_wall(ctx, p, p.near());
    // Where the room's side wall comes down to it there is only the border, as along the rest of that side.
    const int tall = ctx.at(p.near(), wall).top;
    for (int gz = wall - 1; gz >= 0 && ctx.at(p.near(), gz).top == tall; --gz) {
        for (int up = 0; up < tall; ++up) ctx.faces.erase(face_key(p.near(), gz, up));
        lay_border(ctx, p.near(), gz, p.level, (end + 1) * ctx.w + p.near());
    }
}

// Black rows `y` on, wherever the cut-away front has moved them, continue the floor two rows before them.
void floor_over(TerrainBuildCtx& ctx, int x, int y, int deep) {
    for (int gz = 2; gz < ctx.gh; ++gz) {
        GridCell& g = ctx.at(x, gz);
        const GridCell& before = ctx.at(x, gz - 2);
        if (g.top < 0 || g.fill || g.art < y * ctx.w || g.art >= (y + deep) * ctx.w || before.top != g.top || before.art < 0) continue;
        const std::int16_t top = g.top;
        const std::int32_t art = before.art;
        g = GridCell{};
        g.top = top;
        g.art = art;
        g.fill = g.hide_over = true;
    }
}

// The way out in the front wall: he walks on over a row or two of black between the ends of the border.
void light_front_doorways(TerrainBuildCtx& ctx) {
    constexpr int kWideFrom = 2, kWideTo = 8, kDeep = 3;
    const auto dark = [&](int x, int y) {
        if (!open(ctx, x, y) || painted_over_him(ctx, x, y)) return false;
        const ArtCell& a = ctx.hm.at(ctx.x0 + x, ctx.y0 + y);
        const WorldCell* cell = ctx.art[static_cast<std::size_t>(y * ctx.w + x)];
        return !a.stood && a.prop < 0 && (a.outside || !cell || tile_all_black(ctx, cell->entry[ctx.ground]));
    };
    for (int y = 2; y + 1 < ctx.h; ++y) {
        for (int x = 1; x < ctx.w; ++x) {
            const int level = ctx.hm.at(ctx.x0 + x, ctx.y0 + y - 1).lift, first = x;
            while (x < ctx.w && dark(x, y) && is_floor(ctx, x, y - 1, level) && is_floor(ctx, x, y - 2, level)) ++x;
            const int wide = x - first;
            if (wide < kWideFrom || wide > kWideTo || x >= ctx.w || !painted_over_him(ctx, first - 1, y) || !painted_over_him(ctx, x, y)) continue;
            int deep = 1;
            while (deep <= kDeep && y + deep < ctx.h && dark(first, y + deep)) ++deep;
            if (deep > kDeep || y + deep >= ctx.h || !painted_over_him(ctx, first, y + deep)) continue;
            for (int gx = first; gx < x; ++gx) floor_over(ctx, gx, y, deep);
        }
    }
}

}  // namespace

void open_side_passages(TerrainBuildCtx& ctx) {
    if (!ctx.hm.indoors() || !ctx.world.has_walk() || ctx.over_mask == 0 || is_cave(ctx)) return;
    light_front_doorways(ctx);
    for (const Passage& p : find_passages(ctx)) {
        if (p.row + p.deep + 1 < ctx.h) build_passage(ctx, p);
    }
}

}  // namespace log2v::detail
