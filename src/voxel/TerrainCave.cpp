// The hollow of a cave on the grid and the cliff field (CaveRock.h has its shapes).
#include <algorithm>
#include <array>
#include <utility>

#include "core/Hash.h"
#include "voxel/CaveRock.h"
#include "voxel/RockPaints.h"
#include "voxel/RockTexture.h"
#include "voxel/TerrainInternal.h"

namespace log2v::detail {
namespace {

bool walked(const TerrainBuildCtx& ctx, int gx, int gz) {
    const GridCell& g = ctx.at(gx, gz);
    return g.top >= 0 && g.art >= 0 && ctx.world.walk(ctx.x0 + g.art % ctx.w, ctx.y0 + g.art / ctx.w) != Walk::Blocked;
}

bool has_prop(const TerrainBuildCtx& ctx, int art) {
    return art >= 0 && ctx.hm.at(ctx.x0 + art % ctx.w, ctx.y0 + art / ctx.w).prop >= 0;
}

// The stones along the edge of the floor are painted over him.
bool under_stones(const TerrainBuildCtx& ctx, int gx, int gz) {
    const std::int32_t art = ctx.at(gx, gz).art;
    const WorldCell* cell = art >= 0 ? ctx.art[static_cast<std::size_t>(art)] : nullptr;
    for (int bg = 0; cell && bg < 4; ++bg) {
        if ((ctx.over_mask & (1u << bg)) != 0 && !ctx.world.light_layer(bg) && cell->entry[bg] != 0) return true;
    }
    return false;
}

// Whether the picture shows anything there: the void round a cave is painted black, or nothing.
bool shown(const TerrainBuildCtx& ctx, int gx, int gz) {
    constexpr int kSome = 10;  // px
    const GridCell& g = ctx.at(gx, gz);
    const WorldCell* cell = g.top >= 0 && g.art >= 0 ? ctx.art[static_cast<std::size_t>(g.art)] : nullptr;
    if (!cell) return false;
    int seen = 0;
    for (int bg = 0; bg < 4; ++bg) {
        if (!cell->entry[bg] || !ctx.world.world_layer(bg) || ctx.world.light_layer(bg)) continue;
        const std::uint8_t* px = ctx.tile_px(cell->entry[bg]);
        for (int i = 0; i < 64; ++i) seen += px[i * 4 + 3] != 0 && std::max({px[i * 4], px[i * 4 + 1], px[i * 4 + 2]}) >= 60 ? 1 : 0;
    }
    return seen >= kSome;
}

bool beside_void(const TerrainBuildCtx& ctx, const std::vector<std::uint8_t>& shows, int gx, int gz, int reach) {
    for (int z = gz - reach; z <= gz + reach; ++z) {
        for (int x = gx - reach; x <= gx + reach; ++x) {
            if (x < 0 || z < 0 || x >= ctx.w || z >= ctx.gh || !shows[static_cast<std::size_t>(z * ctx.w + x)]) return true;
        }
    }
    return false;
}

// Rock stands beside this cell, or the next.
bool near_rock(const CaveGrid& cave, int x, int y) {
    constexpr int kEdge = 2;
    for (int dy = -kEdge; dy <= kEdge; ++dy) {
        for (int dx = -kEdge; dx <= kEdge; ++dx) {
            if (!cave.inside(x + dx, y + dy) || cave.cells[cave.at(x + dx, y + dy)] == CaveCell::Void) return true;
        }
    }
    return false;
}

std::vector<std::uint8_t> shown_cells(const TerrainBuildCtx& ctx) {
    std::vector<std::uint8_t> shows(ctx.grid.size(), 0);
    for (int gz = 0; gz < ctx.gh; ++gz) {
        for (int gx = 0; gx < ctx.w; ++gx) shows[static_cast<std::size_t>(gz * ctx.w + gx)] = shown(ctx, gx, gz) || has_prop(ctx, ctx.at(gx, gz).art) ? 1 : 0;
    }
    return shows;
}

// Plain floor: painted all over, without the dark outline of a stone.
struct FloorArt {
    bool plain = false;
    bool torn = false;   // black shows in it, or nothing: the void
    bool shade = false;  // most of it is the painted shadow of something that stands there
};
FloorArt look_at_floor(const TerrainBuildCtx& ctx, std::int32_t art) {
    constexpr int kBlack = 24, kDark = 60, kTorn = 4, kShade = 28;  // of 255; px of a tile
    const WorldCell* cell = art >= 0 ? ctx.art[static_cast<std::size_t>(art)] : nullptr;
    // Under a model lies what was found to go on there.
    const std::uint16_t laid = art >= 0 && ctx.ground_replace && static_cast<std::size_t>(art) < ctx.ground_replace->size() ? (*ctx.ground_replace)[static_cast<std::size_t>(art)] : std::uint16_t{0};
    if (!cell || (!laid && !cell->entry[ctx.ground])) return {false, true, false};
    std::array<int, 64> light{};
    const auto lay = [&](std::uint16_t e) {
        if (e == 0) return;
        const std::uint8_t* px = ctx.tile_px(e);
        for (int i = 0; i < 64; ++i) {
            const int at = ((e & 0x0800u) ? 7 - i / 8 : i / 8) * 8 + ((e & 0x0400u) ? 7 - i % 8 : i % 8);
            if (px[at * 4 + 3] != 0) light[static_cast<std::size_t>(i)] = std::max({px[at * 4], px[at * 4 + 1], px[at * 4 + 2]});
        }
    };
    lay(laid ? laid : cell->entry[ctx.ground]);
    for (const int bg : ctx.wall_layers) {
        if (!laid && (ctx.over_mask & (1u << bg)) == 0) lay(cell->entry[bg]);
    }
    const auto black = std::count_if(light.begin(), light.end(), [](int v) { return v < kBlack; });
    const auto dark = std::count_if(light.begin(), light.end(), [](int v) { return v < kDark; });
    return {dark <= 2, black >= kTorn, dark >= kShade};
}

// Outside the room, whatever is painted there.
bool drawn_black(const TerrainBuildCtx& ctx, std::int32_t art) {
    return art >= 0 && ctx.hm.at(ctx.x0 + art % ctx.w, ctx.y0 + art / ctx.w).outside;
}

// What is painted over him there is a shadow, or the void.
bool dark_over_him(const TerrainBuildCtx& ctx, std::int32_t art) {
    constexpr int kDark = 60, kSome = 20;  // of 255; px of a tile
    const WorldCell* cell = art >= 0 ? ctx.art[static_cast<std::size_t>(art)] : nullptr;
    int dark = 0;
    for (int bg = 0; cell && bg < 4; ++bg) {
        if ((ctx.over_mask & (1u << bg)) == 0 || ctx.world.light_layer(bg) || cell->entry[bg] == 0) continue;
        const std::uint8_t* px = ctx.tile_px(cell->entry[bg]);
        for (int i = 0; i < 64; ++i) dark += px[i * 4 + 3] != 0 && std::max({px[i * 4], px[i * 4 + 1], px[i * 4 + 2]}) < kDark ? 1 : 0;
    }
    return dark >= kSome;
}

bool near_dark(const TerrainBuildCtx& ctx, int gx, int gz) {
    constexpr int kStones = 2;  // tiles
    for (int z = std::max(0, gz - kStones); z <= std::min(ctx.gh - 1, gz + kStones); ++z) {
        for (int x = std::max(0, gx - kStones); x <= std::min(ctx.w - 1, gx + kStones); ++x) {
            if (dark_over_him(ctx, ctx.at(x, z).art)) return true;
        }
    }
    return false;
}

// The nearest plain floor he walks on, to go on under what stood here; -1: none is near. Floors are laid in
// patterns of two tiles: one that is in step with this place comes first.
std::int32_t floor_near(const TerrainBuildCtx& ctx, const std::vector<std::uint8_t>& plain, int gx, int gz) {
    constexpr int kFar = 7, kOutOfStep = 2 * kFar * kFar;
    int best = 2 * kOutOfStep;
    std::int32_t from = -1;
    for (int z = std::max(0, gz - kFar); z <= std::min(ctx.gh - 1, gz + kFar); ++z) {
        for (int x = std::max(0, gx - kFar); x <= std::min(ctx.w - 1, gx + kFar); ++x) {
            const int away = (x - gx) * (x - gx) + (z - gz) * (z - gz) + ((x - gx) % 2 != 0 || (z - gz) % 2 != 0 ? kOutOfStep : 0);
            if (away >= best || !plain[static_cast<std::size_t>(z * ctx.w + x)] || ctx.at(x, z).top != ctx.at(gx, gz).top) continue;
            best = away;
            from = ctx.at(x, z).art;
        }
    }
    return from;
}

// The map's own cells on the grid, the last ones beyond it; empty where it is not known.
struct MapBox {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
};
MapBox map_on_grid(const TerrainBuildCtx& ctx) {
    MapBox b;
    if (!ctx.world.rom_extent(&b.x0, &b.y0, &b.x1, &b.y1) && !ctx.world.map_box(&b.x0, &b.y0, &b.x1, &b.y1)) return {};
    return {b.x0 - ctx.x0, b.y0 - ctx.y0, b.x1 - ctx.x0, b.y1 - ctx.y0};
}

// What the picture shows at a pixel of the map: rock and all else, the dark, or bright daylight.
enum class Seen : std::uint8_t { Stone, Dark, Light };
Seen seen_at(const TerrainBuildCtx& ctx, int px, int pz) {
    constexpr int kBlack = 24, kLight = 200;  // of 255
    const int at = pz / 8 * ctx.w + px / 8;
    const WorldCell* cell = ctx.art[static_cast<std::size_t>(at)];
    if (!cell || has_prop(ctx, at)) return Seen::Stone;
    int most = 0, least = 0;
    for (const int bg : {ctx.ground, 3, 2, 1, 0}) {
        const std::uint16_t e = cell->entry[bg];
        if (e == 0 || !ctx.world.world_layer(bg) || ctx.world.light_layer(bg)) continue;
        const int x = (e & 0x0400u) ? 7 - px % 8 : px % 8, y = (e & 0x0800u) ? 7 - pz % 8 : pz % 8;
        const std::uint8_t* t = ctx.tile_px(e) + (y * 8 + x) * 4;
        if (t[3] == 0) continue;
        most = std::max({t[0], t[1], t[2]});
        least = std::min({t[0], t[1], t[2]});
    }
    return most < kBlack ? Seen::Dark : least >= kLight ? Seen::Light : Seen::Stone;
}

// The holes painted in the rock: dark or daylight all in one, with stone all round it. The void beside a
// cave goes on to the edge of the map.
struct PaintedHole {
    int x0 = 0, z0 = 0, x1 = 0, z1 = 0;  // px, the last ones in it
    bool lit = false;
    std::vector<int> upper;  // px: its upper edge, by column from x0 on
};
std::vector<PaintedHole> painted_holes(const TerrainBuildCtx& ctx) {
    constexpr int kLeast = 14, kMost = 48;  // px: he goes through it, and it is no room
    const int w = ctx.w * 8, h = ctx.h * 8;
    const MapBox map = map_on_grid(ctx);
    std::vector<Seen> seen(static_cast<std::size_t>(w * h));
    for (int i = 0; i < w * h; ++i) seen[static_cast<std::size_t>(i)] = seen_at(ctx, i % w, i / w);
    std::vector<std::uint8_t> done(seen.size(), 0);
    std::vector<PaintedHole> holes;
    std::vector<int> queue;
    for (int start = 0; start < w * h; ++start) {
        const Seen what = seen[static_cast<std::size_t>(start)];
        if (what == Seen::Stone || done[static_cast<std::size_t>(start)]) continue;
        PaintedHole hole{start % w, start / w, start % w, start / w, what == Seen::Light, {}};
        queue.assign(1, start);
        done[static_cast<std::size_t>(start)] = 1;
        for (std::size_t head = 0; head < queue.size(); ++head) {
            const int x = queue[head] % w, z = queue[head] / w;
            hole.x0 = std::min(hole.x0, x), hole.x1 = std::max(hole.x1, x);
            hole.z0 = std::min(hole.z0, z), hole.z1 = std::max(hole.z1, z);
            for (const auto& [dx, dz] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
                if (x + dx < 0 || z + dz < 0 || x + dx >= w || z + dz >= h) continue;
                const int to = (z + dz) * w + x + dx;
                if (done[static_cast<std::size_t>(to)] || seen[static_cast<std::size_t>(to)] != what) continue;
                done[static_cast<std::size_t>(to)] = 1;
                queue.push_back(to);
            }
        }
        if (map.x1 > map.x0 && (hole.x0 / 8 <= map.x0 || hole.x1 / 8 >= map.x1 - 1 || hole.z0 / 8 <= map.y0 || hole.z1 / 8 >= map.y1 - 1)) continue;
        const int wide = hole.x1 - hole.x0 + 1, tall = hole.z1 - hole.z0 + 1;
        if (wide < kLeast || tall < kLeast || wide > kMost || tall > kMost || static_cast<int>(queue.size()) * 2 < wide * tall) continue;
        hole.upper.assign(static_cast<std::size_t>(wide), hole.z1);
        for (const int i : queue) {
            int& upper = hole.upper[static_cast<std::size_t>(i % w - hole.x0)];
            upper = std::min(upper, i / w);
        }
        holes.push_back(std::move(hole));
    }
    return holes;
}

// The walk map lets him step into a hole, and so the wall bends round behind it. It goes on
// straight over the hole instead, with its foot at the lower edge of that, for the opening to be
// cut in (read_wall).
void wall_up_holes(TerrainBuildCtx& ctx, CaveGrid* cave) {
    constexpr int kUp = 6, kDown = 3;  // tiles the wall may stand too far back, or before it
    using Top = decltype(cave->top)::value_type;
    const auto wall_at = [&](int x, int z) { return cave->inside(x, z) && cave->cells[cave->at(x, z)] == CaveCell::Wall; };
    for (const PaintedHole& hole : painted_holes(ctx)) {
        const int foot = hole.z1 / 8, west = hole.x0 / 8, east = hole.x1 / 8;
        bool entered = false;
        for (int x = west; x <= east; ++x) {
            for (int z = foot - 1; z <= foot + kDown + 1; ++z) entered = entered || (cave->inside(x, z) && walked(ctx, x, z));
        }
        if (!entered) continue;
        for (std::size_t k = 0; k < hole.upper.size(); ++k) {
            cave->openings.push_back({foot, hole.x0 + static_cast<int>(k), foot * 8 + 8 - hole.upper[k], hole.lit});
        }
        // On either side as far as the next stretch of wall, if that is near.
        const auto to_wall = [&](int from, int step) {
            constexpr int kNotch = 3;
            for (int x = from + step, n = 0; n < kNotch; ++n, x += step) {
                if (!cave->inside(x, foot) || cave->cells[cave->at(x, foot)] != CaveCell::Floor || wall_at(x, foot - 1)) return x - step;
            }
            return from + step;
        };
        const int first = std::min(west - 1, to_wall(west, -1)), last = std::max(east + 1, to_wall(east, 1));
        // Where the walk map ends the wall below the hole, what is painted between the two is the step
        // before that.
        for (int x = west - 1; x <= east + 1; ++x) {
            int before = 1;
            while (before <= kDown && !wall_at(x, foot + before)) ++before;
            if (before > kDown || !cave->inside(x, foot) || wall_at(x, foot)) continue;
            while (wall_at(x, foot + before + 1)) ++before;
            const int top = std::max(cave->top[cave->at(x, foot + before)] - before, 1);
            for (int z = foot + 1; z <= foot + before; ++z) {
                for (int level = 0; z == foot + before && level < top + before; ++level) ctx.faces.erase(face_key(x, z, level));
                cave->cells[cave->at(x, z)] = CaveCell::Floor;
                cave->top[cave->at(x, z)] = 0;
                ctx.at(x, z) = GridCell{};
                ctx.at(x, z).top = 0;
                ctx.at(x, z).art = z * ctx.w + x;
            }
            for (int z = foot - 1; z >= std::max(0, foot - kUp) && cave->cells[cave->at(x, z)] == CaveCell::Floor; --z) {
                cave->cells[cave->at(x, z)] = CaveCell::Void;
                cave->top[cave->at(x, z)] = -1;
                ctx.at(x, z) = GridCell{};
            }
            cave->cells[cave->at(x, foot)] = CaveCell::Wall;
            cave->top[cave->at(x, foot)] = static_cast<Top>(top);
            ctx.at(x, foot) = GridCell{};
            for (int level = 0; level < top && foot - level >= 0; ++level) ctx.faces[face_key(x, foot, level)] = (foot - level) * ctx.w + x;
        }
        for (int x = first; x <= last; ++x) {
            if (!cave->inside(x, foot) || cave->cells[cave->at(x, foot)] == CaveCell::Wall) continue;
            int back = 1;
            while (back <= kUp && !wall_at(x, foot - back)) ++back;
            if (back > kUp) continue;
            bool model = false;
            for (int z = foot - back; z <= foot; ++z) model = model || has_prop(ctx, ctx.at(x, z).art) || has_prop(ctx, z * ctx.w + x);
            if (model) continue;  // it stands before the wall as that is
            const int top = cave->top[cave->at(x, foot - back)] + back;
            for (int z = foot - back; z < foot; ++z) {
                cave->cells[cave->at(x, z)] = CaveCell::Void;
                cave->top[cave->at(x, z)] = -1;
                ctx.at(x, z) = GridCell{};
            }
            // Nor does the ground before it stand any higher than the hole's edge.
            for (int z = foot + 1; z <= foot + 2 && z < ctx.h; ++z) {
                if (cave->cells[cave->at(x, z)] != CaveCell::Floor || ctx.at(x, z).top <= 0) continue;
                ctx.at(x, z).top = cave->top[cave->at(x, z)] = 0;
                ctx.at(x, z).art = z * ctx.w + x;
            }
            cave->cells[cave->at(x, foot)] = CaveCell::Wall;
            cave->top[cave->at(x, foot)] = static_cast<Top>(top);
            for (int level = 0; level < top && foot - level >= 0; ++level) ctx.faces[face_key(x, foot, level)] = (foot - level) * ctx.w + x;
        }
    }
}

// Where the floor is painted up to the edge of the map and he walks there he leaves by it: it goes
// on for as far as the rock round the cave does. Beyond the edge nothing else is anything.
void lay_ways_out(TerrainBuildCtx& ctx, CaveGrid* cave) {
    constexpr int kOut = 3, kLeast = 2;  // tiles
    constexpr int kDark = 4;             // px of one
    const auto [x0, y0, x1, y1] = map_on_grid(ctx);
    if (x1 <= x0) return;
    for (int gz = 0; gz < cave->h; ++gz) {
        for (int gx = 0; gx < cave->w; ++gx) {
            // Raised ground is drawn further up than it lies.
            const std::int32_t art = ctx.at(gx, gz).art;
            const int row = art >= 0 && ctx.at(gx, gz).top > 0 ? art / ctx.w : gz;
            if (gx >= x0 && gx < x1 && row >= y0 && row < y1) continue;
            cave->cells[cave->at(gx, gz)] = CaveCell::Void;
            cave->top[cave->at(gx, gz)] = -1;
        }
    }
    // The grid row of the floor that is painted in a row of the map, -1: none is.
    const auto lies = [&](int x, int row) {
        for (int z = std::max(0, row); z < cave->h; ++z) {
            const GridCell& g = ctx.at(x, z);
            if (cave->cells[cave->at(x, z)] == CaveCell::Floor && walked(ctx, x, z) && (g.top == z - row)) return z;
        }
        return -1;
    };
    const auto bright = [&](std::int32_t art) {
        int dark = 0;
        for (int p = 0; art >= 0 && p < 64; ++p) dark += seen_at(ctx, art % ctx.w * 8 + p % 8, art / ctx.w * 8 + p / 8) == Seen::Dark ? 1 : 0;
        return art >= 0 && dark < kDark;
    };
    const auto leaves = [&](int x, int row) {
        return x >= 0 && x < cave->w && row >= 0 && row < ctx.h && lies(x, row) >= 0 && bright(row * ctx.w + x);
    };
    const auto lay = [&](int x, int z, int dx, int dz) {
        for (int out = 1; out <= kOut && cave->inside(x + dx * out, z + dz * out); ++out) {
            const std::size_t to = cave->at(x + dx * out, z + dz * out);
            cave->cells[to] = CaveCell::Clear;
            cave->top[to] = cave->top[cave->at(x, z)];
            GridCell& g = ctx.at(x + dx * out, z + dz * out);
            const int bx = x - dx * (out - 1), bz = z - dz * (out - 1);
            g = cave->inside(bx, bz) && cave->cells[cave->at(bx, bz)] == CaveCell::Floor && bright(ctx.at(bx, bz).art) && look_at_floor(ctx, ctx.at(bx, bz).art).plain ? ctx.at(bx, bz) : ctx.at(x, z);
            g.top = ctx.at(x, z).top;
            g.light_art = ctx.at(x, z).art;
            g.over_art = -1;
            g.hide_over = true;
        }
    };
    const auto along = [&](int from, int to, bool row, int edge, int out) {
        for (int k = from, run = 0; k <= to; ++k) {
            if (k < to && (row ? leaves(k, edge) : leaves(edge, k))) {
                ++run;
                continue;
            }
            for (int b = k - run; run >= kLeast && b < k; ++b) row ? lay(b, lies(b, edge), 0, out) : lay(edge, lies(edge, b), out, 0);
            run = 0;
        }
    };
    along(x0, x1, true, y0, -1);
    along(x0, x1, true, y1 - 1, 1);
    along(y0, y1, false, x0, -1);
    along(y0, y1, false, x1 - 1, 1);
}

// All the floor he walks on beside it lies lower.
bool over_floor(const TerrainBuildCtx& ctx, int gx, int gz) {
    constexpr int kNear = 2;
    bool lower = false;
    for (int z = std::max(0, gz - kNear); z <= std::min(ctx.gh - 1, gz + kNear); ++z) {
        for (int x = std::max(0, gx - kNear); x <= std::min(ctx.w - 1, gx + kNear); ++x) {
            if (!walked(ctx, x, z)) continue;
            if (ctx.at(x, z).top >= ctx.at(gx, gz).top) return false;
            lower = true;
        }
    }
    return lower;
}

// Water, or a ledge of another rock than the cave's own: no wall, however high it lies.
bool lies_there(const TerrainBuildCtx& ctx, std::int32_t art) {
    const WorldCell* cell = art >= 0 ? ctx.art[static_cast<std::size_t>(art)] : nullptr;
    if (!cell || drawn_black(ctx, art) || ctx.hm.at(ctx.x0 + art % ctx.w, ctx.y0 + art / ctx.w).stood) return false;
    const std::int16_t kit = ctx.cell_cliff_kit(cell);
    if (kit >= 0) return !ctx.is_cave_kit(kit);
    return std::any_of(ctx.light_layers.begin(), ctx.light_layers.end(), [&](int bg) { return cell->entry[bg] != 0 && ctx.world.ground_light_layer(bg); });
}

// Raised ground is drawn as many rows further up.
bool is_raised(const TerrainBuildCtx& ctx, int gx, int gz) {
    const GridCell& g = ctx.at(gx, gz);
    return (walked(ctx, gx, gz) || lies_there(ctx, g.art)) && g.art % ctx.w == gx && g.art / ctx.w == gz - g.top;
}

// A chasm below a ledge: painted almost black, but not the void round the cave.
bool falls_off(const TerrainBuildCtx& ctx, int gx, int row) {
    constexpr int kDark = 60, kMost = 60;  // of 255; px of a tile
    const std::int32_t art = row >= 0 && row < ctx.h ? row * ctx.w + gx : -1;
    const WorldCell* cell = art >= 0 ? ctx.art[static_cast<std::size_t>(art)] : nullptr;
    if (!cell || !cell->entry[ctx.ground] || drawn_black(ctx, art) || has_prop(ctx, art)) return false;
    int dark = 0;
    for (int p = 0; p < 64; ++p) {
        int most = 0;
        for (const int bg : {ctx.ground, 3, 2, 1, 0}) {
            const std::uint16_t e = cell->entry[bg];
            if (e == 0 || !ctx.world.world_layer(bg) || ctx.world.light_layer(bg)) continue;
            const std::uint8_t* t = ctx.tile_px(e) + p * 4;
            if (t[3] != 0) most = std::max({t[0], t[1], t[2]});
        }
        dark += most < kDark ? 1 : 0;
    }
    return dark >= kMost;
}

// How high the floor he walks on lies next to each cell, 0 where none is near.
std::vector<std::int16_t> floor_levels(const TerrainBuildCtx& ctx) {
    constexpr int kNear = 3;  // tiles
    std::vector<std::int16_t> level(ctx.grid.size(), 0);
    for (int gz = 0; gz < ctx.gh; ++gz) {
        for (int gx = 0; gx < ctx.w; ++gx) {
            int nearest = 2 * kNear * kNear + 1;
            for (int z = std::max(0, gz - kNear); z <= std::min(ctx.gh - 1, gz + kNear); ++z) {
                for (int x = std::max(0, gx - kNear); x <= std::min(ctx.w - 1, gx + kNear); ++x) {
                    const int away = (x - gx) * (x - gx) + (z - gz) * (z - gz);
                    if (away >= nearest || !walked(ctx, x, z) || !is_raised(ctx, x, z)) continue;
                    nearest = away;
                    level[static_cast<std::size_t>(gz * ctx.w + gx)] = ctx.at(x, z).top;
                }
            }
        }
    }
    return level;
}

// Nothing of the picture stands there.
void clear_cell(TerrainBuildCtx& ctx, CaveGrid* cave, int gx, int gz) {
    GridCell& g = ctx.at(gx, gz);
    for (int up = 0; up < g.top; ++up) ctx.faces.erase(face_key(gx, gz, up));
    g = GridCell{};
    cave->cells[cave->at(gx, gz)] = CaveCell::Void;
    cave->top[cave->at(gx, gz)] = -1;
}

// A piece of ledge that no floor and no water leads to is the face of one seen past its edge.
void leave_out_loose_ledges(TerrainBuildCtx& ctx, CaveGrid* cave) {
    const auto ledge = [&](int x, int z) {
        const std::int32_t art = ctx.at(x, z).art;
        return cave->cells[cave->at(x, z)] == CaveCell::Floor && cave->top[cave->at(x, z)] > 0 && !walked(ctx, x, z) && !has_prop(ctx, art) &&
               ctx.hm.at(ctx.x0 + art % ctx.w, ctx.y0 + art / ctx.w).kind != ArtCell::Ground;
    };
    std::vector<std::uint8_t> held(cave->cells.size(), 0);
    std::vector<std::pair<int, int>> open;
    for (int z = 0; z < cave->h; ++z) {
        for (int x = 0; x < cave->w; ++x) {
            if (cave->cells[cave->at(x, z)] != CaveCell::Floor || ledge(x, z)) continue;
            held[cave->at(x, z)] = 1;
            open.emplace_back(x, z);
        }
    }
    while (!open.empty()) {
        const auto [x, z] = open.back();
        open.pop_back();
        for (const auto& [nx, nz] : {std::pair{x + 1, z}, std::pair{x - 1, z}, std::pair{x, z + 1}, std::pair{x, z - 1}}) {
            if (!cave->inside(nx, nz) || held[cave->at(nx, nz)] || !ledge(nx, nz) || cave->top[cave->at(nx, nz)] != cave->top[cave->at(x, z)]) continue;
            held[cave->at(nx, nz)] = 1;
            open.emplace_back(nx, nz);
        }
    }
    for (std::size_t i = 0; i < held.size(); ++i) {
        if (cave->cells[i] == CaveCell::Floor && !held[i]) clear_cell(ctx, cave, static_cast<int>(i) % cave->w, static_cast<int>(i) / cave->w);
    }
}

// A few tall cells with no floor before them are no wall of it: a bit of cliff seen past the edge.
void leave_out_loose_walls(TerrainBuildCtx& ctx, CaveGrid* cave) {
    constexpr std::size_t kFew = 8;
    constexpr int kBefore = 2;  // tiles
    std::vector<std::uint8_t> done(cave->cells.size(), 0);
    std::vector<std::size_t> piece;
    for (std::size_t start = 0; start < done.size(); ++start) {
        if (done[start] || cave->cells[start] != CaveCell::Wall) continue;
        piece.assign(1, start);
        done[start] = 1;
        bool stands_before = false;
        for (std::size_t head = 0; head < piece.size(); ++head) {
            const int x = static_cast<int>(piece[head]) % cave->w, z = static_cast<int>(piece[head]) / cave->w;
            for (int d = 1; d <= kBefore; ++d) stands_before = stands_before || (cave->inside(x, z + d) && cave->cells[cave->at(x, z + d)] == CaveCell::Floor);
            for (int k = 0; k < 9; ++k) {
                const int nx = x + k % 3 - 1, nz = z + k / 3 - 1;
                if (!cave->inside(nx, nz) || done[cave->at(nx, nz)] || cave->cells[cave->at(nx, nz)] != CaveCell::Wall) continue;
                done[cave->at(nx, nz)] = 1;
                piece.push_back(cave->at(nx, nz));
            }
        }
        for (const std::size_t i : piece) {
            if (stands_before || piece.size() > kFew) break;
            clear_cell(ctx, cave, static_cast<int>(i) % cave->w, static_cast<int>(i) / cave->w);
        }
    }
}

// A stone or two that hang down from the rim are drawn as a spur of floor in the void.
void leave_out_spurs(TerrainBuildCtx& ctx, CaveGrid* cave) {
    constexpr int kWide = 2;  // tiles
    for (int gz = cave->h - 1; gz > 0; --gz) {
        for (int x = 0, from = 0; x <= cave->w; ++x) {
            const bool floor = x < cave->w && cave->cells[cave->at(x, gz)] == CaveCell::Floor && !walked(ctx, x, gz) && !has_prop(ctx, ctx.at(x, gz).art);
            if (floor) continue;
            const auto ends = [&](int to) { return !cave->inside(to, gz) || cave->cells[cave->at(to, gz)] == CaveCell::Void; };
            const auto below = [&](int to) { return !cave->inside(to, gz + 1) || cave->cells[cave->at(to, gz + 1)] == CaveCell::Void; };
            bool spur = x > from && x - from <= kWide && ends(from - 1) && ends(x);
            for (int k = from; k < x; ++k) spur = spur && below(k);
            for (int k = from; spur && k < x; ++k) clear_cell(ctx, cave, k, gz);
            from = x + 1;
        }
    }
}

// Whether a bridge crosses there: he walks along right behind it, on a strip with no floor beyond.
bool under_bridge(const TerrainBuildCtx& ctx, int gx, int gz) {
    constexpr int kGap = 2, kDeep = 5;  // tiles
    int z = gz - 1;
    for (int gap = 0; gap < kGap && z >= 0 && !walked(ctx, gx, z); ++gap) --z;
    int deep = 0;
    for (; z >= 0 && walked(ctx, gx, z); --z) ++deep;
    return deep > 0 && deep <= kDeep;
}

// Nothing stands in a chasm that a bridge crosses, nor right beside it, where it would hide that.
void open_chasms(TerrainBuildCtx& ctx, const std::vector<std::int16_t>& level, CaveGrid* cave) {
    std::vector<std::pair<int, int>> chasm;
    for (int gz = 0; gz < cave->h; ++gz) {
        for (int gx = 0; gx < cave->w; ++gx) {
            const std::size_t i = cave->at(gx, gz);
            if (level[i] > 0 && cave->cells[i] != CaveCell::Floor && falls_off(ctx, gx, gz - level[i])) chasm.emplace_back(gx, gz);
        }
    }
    constexpr int kWide = 5;  // tiles of bridge
    if (std::count_if(chasm.begin(), chasm.end(), [&](const auto& c) { return under_bridge(ctx, c.first, c.second); }) < kWide) return;
    for (const auto& [gx, gz] : chasm) {
        for (int k = 0; k < 9; ++k) {
            const int x = gx + k % 3 - 1, z = gz + k / 3 - 1;
            if (!cave->inside(x, z) || (k != 4 && cave->cells[cave->at(x, z)] != CaveCell::Void)) continue;
            clear_cell(ctx, cave, x, z);
            cave->cells[cave->at(x, z)] = CaveCell::Clear;
        }
    }
}

// What the pack says falls away below a ledge, and the bridges over that: open from there down. The wall
// behind it goes on to the bottom in what is painted there.
void open_given_depths(TerrainBuildCtx& ctx, CaveGrid* cave) {
    constexpr int kBeside = 4;  // tiles
    const auto cell = [&](int gx, int row) -> const ArtCell& { return ctx.hm.at(ctx.x0 + gx, ctx.y0 + row); };
    const auto depth = [&](int gx, int row) {
        const ArtCell& a = cell(gx, row);
        return a.gone ? std::max<int>(a.stand, 0) : a.given && a.bare ? static_cast<int>(a.lift) : 0;
    };
    std::vector<std::array<int, 3>> behind;  // gx, gz of the wall, the first row that is open
    for (int row = 1; row < ctx.h; ++row) {
        for (int gx = 0; gx < ctx.w; ++gx) {
            const int deep = depth(gx, row);
            if (deep == 0 || !cave->inside(gx, row + deep)) continue;
            clear_cell(ctx, cave, gx, row + deep);
            cave->cells[cave->at(gx, row + deep)] = CaveCell::Clear;
            ctx.cliff_field->chasm = std::max(ctx.cliff_field->chasm, deep * 5);  // px: dark before the wall ends
            if (cell(gx, row).gone && depth(gx, row - 1) == 0) behind.push_back({gx, row + deep - 1, row});
        }
    }
    const std::vector<CaveCell> before = cave->cells;
    for (const auto& [gx, gz, row] : behind) {
        if (cave->cells[cave->at(gx, gz)] == CaveCell::Floor) continue;
        for (int d = 0; d <= kBeside; ++d) {
            const int x = cave->inside(gx - d, gz) && before[cave->at(gx - d, gz)] == CaveCell::Wall ? gx - d : gx + d;
            if (!cave->inside(x, gz) || before[cave->at(x, gz)] != CaveCell::Wall) continue;
            cave->cells[cave->at(gx, gz)] = CaveCell::Wall;
            cave->top[cave->at(gx, gz)] = cave->top[cave->at(x, gz)];
            break;
        }
        for (int up = 0; up <= gz; ++up) {
            if (gz - up < ctx.h) ctx.faces.emplace(face_key(gx, gz, up), (gz - up) * ctx.w + gx);
        }
    }
}

// A low block of the wall behind a model: what is painted there is the model itself.
bool is_models_own(const TerrainBuildCtx& ctx, const GridCell& g) {
    constexpr int kLow = 6;  // tiles: the walls of a cave are taller
    if (g.top <= 0 || g.top > kLow || g.art < 0) return false;
    const int wx = ctx.x0 + g.art % ctx.w, wy = ctx.y0 + g.art / ctx.w;
    if (ctx.hm.at(wx, wy).kind == ArtCell::Ground) return false;
    return std::any_of(ctx.hm.prop_clears().begin(), ctx.hm.prop_clears().end(), [&](const PropClear& pc) {
        return pc.has_clear_wall && wx >= pc.clear_wall_x0 && wx <= pc.clear_wall_x1 && wy >= pc.clear_wall_y0 && wy <= pc.clear_wall_y1;
    });
}

// The cells of a cave as its picture and its walk map have them.
CaveGrid read_cave(TerrainBuildCtx& ctx) {
    constexpr int kWall = 3, kEdge = 2;  // tiles
    CaveGrid cave;
    cave.w = ctx.w;
    cave.h = ctx.gh;
    cave.x0 = ctx.x0 + ctx.world.walk_dx();
    cave.y0 = ctx.y0 + ctx.world.walk_dy();
    cave.cells.assign(ctx.grid.size(), CaveCell::Void);
    cave.top.assign(ctx.grid.size(), -1);
    const std::vector<std::uint8_t> shows = shown_cells(ctx);
    const std::vector<std::int16_t> level = floor_levels(ctx);
    for (int gz = 0; gz < ctx.gh; ++gz) {
        for (int gx = 0; gx < ctx.w; ++gx) {
            const std::size_t i = cave.at(gx, gz);
            GridCell& g = ctx.at(gx, gz);
            // Nothing stands on a ledge where he walks, though a bit of rim was put there.
            if (const int row = gz - level[i]; level[i] > 0 && g.top > level[i] && row >= 0 && row < ctx.h) {
                const ArtCell& his_own = ctx.hm.at(ctx.x0 + gx, ctx.y0 + row);
                if (his_own.kind == ArtCell::Ground && his_own.lift == level[i] && ctx.world.walk(ctx.x0 + gx, ctx.y0 + row) == Walk::Open) {
                    clear_cell(ctx, &cave, gx, gz);
                    g.top = level[i];
                    g.art = row * ctx.w + gx;
                }
            }
            const bool his = walked(ctx, gx, gz), prop = has_prop(ctx, g.art);
            if (!his && is_models_own(ctx, g)) clear_cell(ctx, &cave, gx, gz);
            if (g.top < 0) continue;
            // What is tall and no ground is rock, or its backing.
            const bool raised = is_raised(ctx, gx, gz);
            if (g.top >= level[i] + kWall && !raised) {
                cave.cells[i] = CaveCell::Wall;
                cave.top[i] = g.top;
                continue;
            }
            // Where the void is painted over him too there is no floor to see.
            if (his ? drawn_black(ctx, g.art) && level[i] != g.top : !shows[i]) continue;
            // Low blocks without a model of their own are bits of wall seen past something that hides it.
            if (g.top > 0 && !raised && !his && !prop && gz < ctx.h && over_floor(ctx, gx, gz)) {
                g.top = 0;
                g.art = static_cast<std::int32_t>(i);
            }
            cave.top[i] = g.top;
            const FloorArt floor = look_at_floor(ctx, g.art);
            // On a ledge what is not drawn where it lies is the rim, moved out before the floor.
            const bool rim = g.top >= kWall && !raised;
            const bool stones = !prop && (rim || (!his && (drawn_black(ctx, g.art) || floor.torn || (!floor.plain && beside_void(ctx, shows, gx, gz, kEdge)))));
            if (rim && stones) clear_cell(ctx, &cave, gx, gz);
            else if (stones) cave.top[i] = -1;
            else cave.cells[i] = CaveCell::Floor;
        }
    }
    leave_out_loose_ledges(ctx, &cave);
    leave_out_loose_walls(ctx, &cave);
    open_chasms(ctx, level, &cave);
    open_given_depths(ctx, &cave);
    leave_out_spurs(ctx, &cave);
    wall_up_holes(ctx, &cave);
    lay_ways_out(ctx, &cave);
    return cave;
}

// Browns, dark greys and the violet of its crystals: not a lamp or a switch that hangs on it.
bool stone_colour(std::uint32_t rgb) {
    const auto r = static_cast<int>(rgb & 0xFFu), g = static_cast<int>(rgb >> 8 & 0xFFu), b = static_cast<int>(rgb >> 16 & 0xFFu);
    // Of 255: the void beyond the rock's edge, and more light than any stone has, or than a grey one.
    constexpr int kBlack = 24, kBright = 205, kGrey = 90, kHue = 24;
    const int most = std::max({r, g, b}), least = std::min({r, g, b});
    return most >= kBlack && most < kBright && g <= r + 8 && (most < kGrey || most - least >= kHue);
}

// The painted wall as the cliff field's art, and rock grown from it for what no picture shows.
void paint_cave(TerrainBuildCtx& ctx) {
    constexpr int kLit = 30;  // px of a tile
    CliffField& field = *ctx.cliff_field;
    RockPaints paints(&field.paints);
    const auto n = static_cast<std::size_t>(ctx.w * ctx.h);
    field.art.assign(n * 64, 0);
    RockSource source{ctx.w, ctx.h, &field.art, std::vector<std::uint64_t>(n, 0), std::vector<std::uint64_t>(n, 0), {}};
    std::vector<std::uint8_t> on_wall(n, 0);
    for (const auto& [face, art] : ctx.faces) on_wall[static_cast<std::size_t>(art)] = 1;
    for (int c = 0; c < ctx.w * ctx.h; ++c) {
        const WorldCell* cell = ctx.art[static_cast<std::size_t>(c)];
        if (!cell || !on_wall[static_cast<std::size_t>(c)]) continue;
        std::uint64_t seen = 0;
        int lit = 0;
        for (int p = 0; p < 64; ++p) {
            std::uint32_t rgb = 0;
            const auto look = [&](std::uint16_t e) {
                if (e == 0 || rgb != 0) return;
                const std::uint8_t* t = ctx.tile_px(e) + (((e & 0x0800u) ? 7 - p / 8 : p / 8) * 8 + ((e & 0x0400u) ? 7 - p % 8 : p % 8)) * 4;
                if (t[3] != 0) rgb = static_cast<std::uint32_t>(t[0]) | static_cast<std::uint32_t>(t[1]) << 8 | static_cast<std::uint32_t>(t[2]) << 16 | 0xFF000000u;
            };
            for (auto bg = ctx.wall_layers.rbegin(); bg != ctx.wall_layers.rend(); ++bg) look(cell->entry[*bg]);
            look(cell->entry[ctx.ground]);
            if (!stone_colour(rgb) && !ctx.hm.at(ctx.x0 + c % ctx.w, ctx.y0 + c / ctx.w).gone) continue;
            field.art[static_cast<std::size_t>((c / ctx.w * 8 + p / 8) * ctx.w * 8 + c % ctx.w * 8 + p % 8)] = paints.of(rgb);
            seen |= std::uint64_t{1} << p;
            lit += RockPaints::light_of(rgb) > 0.24f ? 1 : 0;
        }
        // Up in the dark the wall is painted almost black: no stone lies like that on the floor.
        if (lit >= kLit) source.rock[static_cast<std::size_t>(c)] = source.stone[static_cast<std::size_t>(c)] = seen;
    }
    for (const std::uint32_t rgb : field.paints) source.light.push_back(static_cast<std::uint8_t>(255.0f * RockPaints::light_of(rgb)));
    field.art_out = RockPaints::relief_of(field.art, ctx.w * 8, false, field.paints);
    RockTexture grown = grow_rock_texture(source, true);
    field.wall_w = grown.w;
    field.wall = std::move(grown.paint);
    field.wall_out = RockPaints::relief_of(field.wall, field.wall_w, true, field.paints);
    const std::uint64_t art = hash_bytes(field.art.data(), field.art.size(), static_cast<std::uint64_t>(field.w));
    field.art_hash = hash_bytes(field.wall.data(), field.wall.size(), art ^ static_cast<std::uint64_t>(field.wall_w));
}

// The roof over a wall is painted as thin arcs on the dark. Upright on it they would be stripes: the
// wall goes on in grown rock there, up to where they end.
void leave_out_roof(const TerrainBuildCtx& ctx, CliffField* field) {
    constexpr int kStones = 18;  // px of a tile
    for (int c = 0; c < ctx.w * ctx.h; ++c) {
        if (ctx.hm.at(ctx.x0 + c % ctx.w, ctx.y0 + c / ctx.w).gone) continue;  // the dark down in a chasm
        int stones = 0;
        const auto at = [&](int p) { return static_cast<std::size_t>((c / ctx.w * 8 + p / 8) * ctx.w * 8 + c % ctx.w * 8 + p % 8); };
        for (int p = 0; p < 64; ++p) {
            const std::uint8_t paint = field->art[at(p)];
            stones += paint != 0 && RockPaints::light_of(field->paints[paint - 1u]) > 0.24f ? 1 : 0;
        }
        for (int p = 0; stones < kStones && p < 64; ++p) field->art[at(p)] = field->art_out[at(p)] = 0;
    }
}

// A pixel of the grown rock, as it lies.
std::uint8_t lying_stone(const CliffField& field, int px, int pz) {
    if (field.wall_rows() == 0) return 0;
    return field.wall[field.wall_pixel(px, pz)];
}

// What the picture shows of a wall in one pixel column, in px over level 0: how high its rock goes, and
// how high the dark opening in it, 0 where it has none. `foot` is the floor it stands on.
struct WallColumn {
    int crest = 0, opening = 0;
    bool lit = false;  // it leads into the open, not into the dark
};
WallColumn read_wall(const TerrainBuildCtx& ctx, int gx, int gz, int foot, int top, int px) {
    constexpr int kSill = 10, kLeast = 7;  // px: how far over the floor an opening may begin, and how tall it is
    const CliffField& field = *ctx.cliff_field;
    const auto rock = [&](int up) {
        const int row = gz * 8 + 7 - up;
        return row >= 0 && row < ctx.h * 8 && field.art[static_cast<std::size_t>(row * ctx.w * 8 + gx * 8 + px)] != 0;
    };
    const auto seen = [&](int up) {
        const int row = gz * 8 + 7 - up;
        return row >= 0 && row < ctx.h * 8 ? seen_at(ctx, gx * 8 + px, row) : Seen::Stone;
    };
    WallColumn column{top * 8, 0, false};
    while (column.crest > foot + 8 && !rock(column.crest - 1)) --column.crest;
    if (column.crest <= foot + 8) column.crest = top * 8;
    int from = foot, to = foot;
    Seen hole = Seen::Stone;
    for (; from < foot + kSill; from = to) {  // on over a crack between the stones at its foot
        hole = seen(from);
        for (to = from + 1; to < column.crest && seen(to) == hole;) ++to;
        if (hole != Seen::Stone && to - from >= kLeast) break;
    }
    if (from < foot + kSill && to < column.crest) {
        column.opening = to;
        column.lit = hole == Seen::Light;
    }
    return column;
}

// What is dark in a wall for less than he is wide is no way through.
void close_chinks(const CaveGrid& cave, std::vector<std::array<std::int16_t, 8>>* opening) {
    constexpr int kWide = 12;  // px
    for (int gz = 0; gz < cave.h; ++gz) {
        for (int px = 0, from = -1; px <= cave.w * 8; ++px) {
            const bool open = px < cave.w * 8 && (*opening)[cave.at(px / 8, gz)][static_cast<std::size_t>(px % 8)] > 0;
            if (open && from < 0) from = px;
            if (open || from < 0) continue;
            for (int k = from; px - from < kWide && k < px; ++k) (*opening)[cave.at(k / 8, gz)][static_cast<std::size_t>(k % 8)] = 0;
            from = -1;
        }
    }
}

// The middle one of the heights round a pixel column of a wall: single pixels of rock against the dark
// are no needles.
int even_crest(const CaveGrid& cave, const std::vector<std::array<int, 8>>& crest, int gx, int gz, int px, int reach) {
    std::vector<int> round;
    for (int d = -reach; d <= reach; ++d) {
        const int x = gx + (px + d + 16) / 8 - 2;
        for (const int z : {gz, gz + 1, gz - 1, gz + 2, gz - 2}) {
            if (!cave.inside(x, z) || cave.cells[cave.at(x, z)] != CaveCell::Wall) continue;
            round.push_back(crest[cave.at(x, z)][static_cast<std::size_t>((px + d + 16) % 8)]);
            break;
        }
    }
    std::nth_element(round.begin(), round.begin() + static_cast<std::ptrdiff_t>(round.size() / 2), round.end());
    return round[round.size() / 2];
}

}  // namespace

bool is_cave(const TerrainBuildCtx& ctx) {
    if (!ctx.hm.indoors() || !ctx.use_cliffs || !ctx.tile_rgba) return false;
    int cave = 0, other = 0;
    for (const WorldCell* cell : ctx.art) {
        const std::int16_t kit = ctx.cell_cliff_kit(cell);
        if (kit >= 0) ++(ctx.is_cave_kit(kit) ? cave : other);
    }
    return cave >= 40;
}

// The rock is sculpted, so its cells are not drawn; and where the floor has the stones of its edge, the
// void or a shadow painted on it, it goes on as it is beside them.
void prepare_cave(TerrainBuildCtx& ctx) {
    constexpr int kLow = 2;  // tiles: bits of wall that the rock closes over
    if (!is_cave(ctx)) return;
    ctx.hollow = read_cave(ctx);
    const CaveGrid& cave = ctx.hollow;
    std::vector<std::uint8_t> plain(ctx.grid.size(), 0), lent(ctx.grid.size(), 0);
    for (std::size_t i = 0; i < ctx.grid.size(); ++i) {
        const int gx = static_cast<int>(i) % ctx.w, gz = static_cast<int>(i) / ctx.w;
        // What it goes on with under the stones of its edge is a pattern of all the grounds near.
        if (GridCell& g = ctx.grid[i]; cave.cells[i] == CaveCell::Floor && g.top == 0 && g.art >= 0 && gz < ctx.h && !has_prop(ctx, g.art)) {
            lent[i] = g.art != static_cast<std::int32_t>(i);
            if (lent[i]) {  // the light is still that of the place itself
                g.light_art = static_cast<std::int32_t>(i);
                g.fill = false;
            }
            if (const FloorArt own = look_at_floor(ctx, static_cast<std::int32_t>(i)); lent[i] && own.plain && !own.torn) {
                g.art = static_cast<std::int32_t>(i);
                g.hide_over = true;
                lent[i] = 0;
            }
        }
        plain[i] = cave.cells[i] == CaveCell::Floor && !lent[i] && walked(ctx, gx, gz) && !has_prop(ctx, ctx.grid[i].art) && !drawn_black(ctx, ctx.grid[i].art) && look_at_floor(ctx, ctx.grid[i].art).plain;
    }
    std::vector<std::pair<std::size_t, std::int32_t>> under;
    for (std::size_t i = 0; i < ctx.grid.size(); ++i) {
        GridCell& g = ctx.grid[i];
        if (cave.cells[i] == CaveCell::Clear) continue;
        if (cave.cells[i] != CaveCell::Floor) {
            if (cave.cells[i] == CaveCell::Wall || g.top <= kLow) g.top = g.art = -1;
            continue;
        }
        const int gx = static_cast<int>(i) % ctx.w, gz = static_cast<int>(i) / ctx.w;
        const FloorArt floor = look_at_floor(ctx, g.art);
        // He can walk on under the void painted over the front of some: their stones lie before that.
        const bool edge = near_rock(cave, gx, gz) || (under_stones(ctx, gx, gz) && near_dark(ctx, gx, gz));
        if (edge) g.over_art = -1;
        if ((edge && !has_prop(ctx, g.art)) || dark_over_him(ctx, g.art)) g.hide_over = true;
        if (!lent[i] && !floor.torn && !floor.shade && !drawn_black(ctx, g.art) && !(edge && !floor.plain && under_stones(ctx, gx, gz))) continue;
        if (const std::int32_t from = floor_near(ctx, plain, gx, gz); from >= 0) under.push_back({i, from});
    }
    for (const auto& [i, from] : under) {
        GridCell& g = ctx.grid[i];
        if (g.light_art == -1) g.light_art = g.art;
        g.art = from;
        g.hide_over = true;
    }
    for (std::size_t i = 0; i < ctx.grid.size(); ++i) ctx.cliff_field->cols[i].top = ctx.grid[i].top;
}

// The walls stand in their own picture, each stone as far out as it is light, the painted openings lead
// into the dark, and the hollow is closed round it all.
void raise_cave(TerrainBuildCtx& ctx) {
    constexpr float kLean = 11.0f;  // px the top of a wall lies back
    constexpr int kTunnel = 2;      // tiles an opening leads into the rock
    constexpr std::uint32_t kInside = 0xFF0A080Bu, kOutside = 0xFFF0FFFFu;
    constexpr int kEven = 12;       // px to either side that a wall's upper edge is evened over
    const CaveGrid& cave = ctx.hollow;
    CliffField& field = *ctx.cliff_field;
    const auto cave_kit = std::find_if(ctx.cliff_kits->begin(), ctx.cliff_kits->end(), [](const CliffKit& k) { return k.cave; });
    if (cave_kit == ctx.cliff_kits->end()) return;
    const auto kit = static_cast<std::int16_t>(cave_kit - ctx.cliff_kits->begin());
    const CaveRock rock(cave);
    paint_cave(ctx);
    RockPaints more(&field.paints);
    const std::uint8_t inside = more.of(kInside), outside = more.of(kOutside);
    const auto eighths = [](float px) { return static_cast<std::int16_t>(std::lround(px * 8.0f)); };
    const auto quarters = [](float px) { return static_cast<std::uint8_t>(std::clamp(px * 4.0f, 0.0f, 255.0f)); };
    const auto foot_of = [&](int gx, int gz) {
        return gz + 1 < cave.h && cave.cells[cave.at(gx, gz + 1)] == CaveCell::Floor ? 8 * cave.top[cave.at(gx, gz + 1)] : 0;
    };
    // The openings, by pixel column of the wall they are in and of the rock behind that.
    std::vector<std::array<std::int16_t, 8>> opening(cave.cells.size(), std::array<std::int16_t, 8>{});
    std::vector<std::uint8_t> lit(cave.cells.size(), 0), ends(cave.cells.size(), 0);
    std::vector<std::array<int, 8>> crest(cave.cells.size(), std::array<int, 8>{});
    for (int gz = 0; gz < cave.h; ++gz) {
        for (int gx = 0; gx < cave.w; ++gx) {
            const std::size_t i = cave.at(gx, gz);
            if (cave.cells[i] != CaveCell::Wall) continue;
            for (int px = 0; px < 8; ++px) {
                const WallColumn column = read_wall(ctx, gx, gz, foot_of(gx, gz), cave.top[i], px);
                crest[i][static_cast<std::size_t>(px)] = column.crest;
                for (int back = 0; back <= kTunnel && column.opening > 0 && gz - back >= 0; ++back) {
                    opening[cave.at(gx, gz - back)][static_cast<std::size_t>(px)] = static_cast<std::int16_t>(column.opening);
                    lit[cave.at(gx, gz - back)] = column.lit;
                    ends[cave.at(gx, gz - back)] = back == kTunnel;
                }
            }
        }
    }
    close_chinks(cave, &opening);
    leave_out_roof(ctx, &field);
    // A hole that was found whole has its own outline, and nothing beside it is a second one.
    for (const CaveGrid::Opening& o : cave.openings) {
        constexpr int kRound = 4;  // tiles
        for (int z = std::max(0, o.row - kRound); z <= std::min(cave.h - 1, o.row + kRound); ++z) {
            for (int x = std::max(0, o.px / 8 - kRound); x <= std::min(cave.w - 1, o.px / 8 + kRound); ++x) opening[cave.at(x, z)].fill(0);
        }
    }
    for (const CaveGrid::Opening& o : cave.openings) {
        for (int back = 0; back <= kTunnel && o.row - back >= 0; ++back) {
            const std::size_t i = cave.at(o.px / 8, o.row - back);
            opening[i][static_cast<std::size_t>(o.px % 8)] = static_cast<std::int16_t>(o.tall);
            lit[i] = o.lit;
            ends[i] = back == kTunnel;
        }
    }
    const auto beside_opening = [&](std::size_t i, int px) {
        constexpr int kNear = 3;  // px
        const int gz = static_cast<int>(i) / cave.w, mx = static_cast<int>(i) % cave.w * 8 + px;
        for (int x = std::max(0, mx - kNear); x <= std::min(cave.w * 8 - 1, mx + kNear); ++x) {
            if (opening[cave.at(x / 8, gz)][static_cast<std::size_t>(x % 8)] > 0) return true;
        }
        return false;
    };
    for (int gz = 0; gz < cave.h; ++gz) {
        for (int gx = 0; gx < cave.w; ++gx) {
            const std::size_t i = cave.at(gx, gz);
            const bool stands = cave.cells[i] == CaveCell::Wall;
            if (!stands && !rock.stands(gx, gz)) continue;
            const int foot = foot_of(gx, gz);
            RockSlopeTile t;
            VaultTile vault;
            vault.floor.fill(VaultTile::kNone);
            vault.dark = lit[i] ? outside : inside;
            bool open = false;
            for (int p = 0; p < 64; ++p) {
                const auto at = static_cast<std::size_t>(p);
                const int px = p % 8, pz = p / 8, mx = gx * 8 + px, mz = gz * 8 + pz;
                t.paint[at] = lying_stone(field, mx + cave.x0 * 8, mz + cave.y0 * 8);
                // Its far end is rock again, in the dark or with the daylight on it.
                if (const std::int16_t roof = opening[i][static_cast<std::size_t>(px)]; roof > 0 && !(ends[i] && pz < 4)) {
                    vault.floor[at] = static_cast<std::int16_t>(8 * std::max<int>(foot / 8, 0) + 1);  // or nothing would be laid there
                    vault.roof[at] = roof;
                    vault.paint[at] = static_cast<std::uint8_t>(vault.dark);
                    open = true;
                }
                if (!stands) {
                    t.top[at] = eighths(rock.height(mx, mz));
                    continue;
                }
                const auto tall = static_cast<float>(even_crest(cave, crest, gx, gz, px, kEven));
                const float in = 7.5f - static_cast<float>(pz) - rock.set_back(gx, gz, px);
                if (in < 0.0f) {  // stones at its foot, but none before an opening
                    t.top[at] = eighths(static_cast<float>(foot) + (beside_opening(i, px) ? 1.0f : std::max(2.0f, 5.0f + in)));
                    continue;
                }
                t.top[at] = eighths(tall);
                t.foot[at] = static_cast<std::int16_t>(foot);
                t.crest[at] = static_cast<std::int16_t>(tall);
                t.deep[at] = quarters(kLean * tall / (8.0f * static_cast<float>(cave.top[i])));
                t.in[at] = quarters(in + 0.25f);
                t.along[at] = static_cast<std::int16_t>(mx);
                t.row[at] = static_cast<std::int16_t>(gz * 8 + 7 - foot);
                t.brink[at] = static_cast<std::int16_t>(std::max(0, gz * 8 + 8 - static_cast<int>(tall)));
                t.shown[at] = 255;
            }
            const std::array<std::pair<int, int>, 4> sides{{{0, 1}, {0, -1}, {1, 0}, {-1, 0}}};
            for (std::size_t s = 0; s < sides.size(); ++s) {
                const int x = gx + sides[s].first, z = gz + sides[s].second;
                const CaveCell beside = cave.inside(x, z) ? cave.cells[cave.at(x, z)] : CaveCell::Void;
                const bool floor = beside == CaveCell::Floor || beside == CaveCell::Clear;
                t.beside[s].fill(floor ? static_cast<std::int16_t>(64 * std::max<int>(cave.top[cave.at(x, z)], 0)) : RockSlopeTile::kNoGround);
            }
            if (open) {
                field.vaults.push_back(vault);
                t.vault = static_cast<std::uint16_t>(field.vaults.size());
            }
            CliffColumn& c = field.cols[i];
            c = CliffColumn{};
            c.kit = kit;
            c.top = static_cast<std::int16_t>((*std::max_element(t.top.begin(), t.top.end()) + 63) / 64);
            c.fade_step = static_cast<std::uint8_t>(HeightModel::kFrontierTiles);
            c.slope = static_cast<std::int32_t>(field.slopes.size());
            field.slopes.push_back(t);
        }
    }
    field.hollow = true;
    // The camera keeps out of the rock.
    for (std::size_t i = 0; i < ctx.grid.size(); ++i) {
        if (field.cols[i].slope >= 0) ctx.grid[i].top = field.cols[i].top;
    }
}

}  // namespace log2v::detail
