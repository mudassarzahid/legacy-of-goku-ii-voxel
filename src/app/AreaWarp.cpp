#include "app/AreaWarp.h"

#include "core/Path.h"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <memory>
#include <sstream>
#include <tuple>
#include <vector>

#include "app/AppInternal.h"
#include "core/Env.h"
#include "gba/Decode.h"
#include "gba/FieldAreas.h"
#include "gba/FieldMemory.h"
#include "host/mgba/MgbaHost.h"
#include "input/GbaKeys.h"

namespace log2v {
namespace {

constexpr int kCell = 8;                 // walk-map px per cell
constexpr int kPathFrames = 4000;        // longest walk to an exit, scripts included
constexpr int kStuckFrames = 1500;       // ...and this long: give up
constexpr int kTransitionFrames = 400;   // exit pressed -> arrived
constexpr int kSettleFrames = 90;        // fade-in and the game's own auto-walk
// Where the walker's feet (Look::foot_x/y) land against the arrival point an
// exit record holds (+0x14): measured on ALFE, area 8/45,
// once per record direction, the feet stand at the point + (9, 53), then
// the game's walk-in moves them kWalkIn px the record's way (S +y, N -y,
// W -x, E +x). Writing the point itself put the feet 53 px south of the
// roomy spot chosen, there in an exit corridor at the map's edge, where the
// walk-in never ends and the D-pad stays dead. Each landing measures the
// offset again (closed loop), so a build or area where it differs corrects
// the next warp.
constexpr int kWalkIn = 16;
constexpr int kMinMove = 6;              // px the feet must move for the walker to count as free
constexpr int kMaxSpotTries = 3;         // arrival spots tried before giving up on an area
struct LandOffset {
    int dx = 9, dy = 53;
};
LandOffset& land_offset() {
    static LandOffset offset;
    return offset;
}
void walk_in(int dir, int* dx, int* dy) {
    *dx = dir == 3 ? kWalkIn : dir == 2 ? -kWalkIn : 0;
    *dy = dir == 0 ? kWalkIn : dir == 1 ? -kWalkIn : 0;
}

struct Look {
    std::unique_ptr<FieldMemory> mem = std::make_unique<FieldMemory>();
    FieldAreaIndex index;
    const AreaSpec* area = nullptr;
    int foot_x = 0, foot_y = 0;  // the player's feet in walk-map px
    bool player = false;

    // Re-reads the machine after a frame.
    bool update(MgbaHost& host) {
        host.capture_snapshot();
        const FrameSnapshot& s = host.snapshot();
        if (!index.init(s.rom, s.rom_size)) return false;
        read_field_memory(s, mem.get());
        area = index.identify(*mem);
        player = mem->found && mem->has_player;
        if (player) {
            foot_x = mem->walk_x + mem->player.x + mem->player.w / 2;
            foot_y = mem->walk_y + mem->player.y + mem->player.h;
        }
        return true;
    }
    bool step(MgbaHost& host, std::uint32_t keys) {
        host.set_keys(keys);
        host.run_frame();
        return update(host);
    }
    bool is(int region, int sub) const { return area && area->region == region && area->sub == sub; }
};

struct Grid {
    std::vector<int> d = std::vector<int>(static_cast<std::size_t>(kWalkCells * kWalkCells), -1);
    // The cell to steer from: the walker's own, or where its feet are a cell
    // off (the sprite's bottom edge is not the game's collision point) the
    // reachable cell nearest it.
    bool anchor(int cx, int cy, int* ax, int* ay, int* steps) const {
        int best = -1;
        for (int r = 0; r <= 3 && best < 0; ++r) {
            for (int dy = -r; dy <= r; ++dy) {
                for (int dx = -r; dx <= r; ++dx) {
                    if (std::max(std::abs(dx), std::abs(dy)) != r) continue;
                    const int dist = get(cx + dx, cy + dy);
                    if (dist < 0 || (best >= 0 && dist >= best)) continue;
                    best = dist;
                    *ax = cx + dx;
                    *ay = cy + dy;
                }
            }
        }
        *steps = best;
        return best >= 0;
    }
    int& at(int cx, int cy) { return d[static_cast<std::size_t>(cy * kWalkCells + cx)]; }
    int get(int cx, int cy) const {
        if (cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return -1;
        return d[static_cast<std::size_t>(cy * kWalkCells + cx)];
    }
};

// The walker stands in a 16 x 16 px box above its feet (measured: it stops
// against a blocked cell a pixel into the box's edge, a row above the feet's
// too). Off the 8 px grid that covers three cells each way, so a route node
// (cx, cy), the feet in the middle of cell (cx, cy), needs the 3 x 3 cells
// up and to both sides open.
bool passable(const FieldMemory& mem, const std::vector<char>& banned, int cx, int cy) {
    if (cx >= 0 && cy >= 0 && cx < kWalkCells && cy < kWalkCells && banned[static_cast<std::size_t>(cy * kWalkCells + cx)]) {
        return false;
    }
    for (int dy = -2; dy <= 0; ++dy) {
        for (int dx = -1; dx <= 1; ++dx) {
            if (!mem.open(cx + dx, cy + dy)) return false;
        }
    }
    return true;
}

// Cells the walker was held at (an object the walk map does not show) are
// banned from the route (`banned`, one char per cell), which is then planned
// again.
// The route node the walker is at (the search starts from the nearest
// reachable one, so a cell off is fine).
int node_x(int foot_x) { return foot_x / kCell; }
int node_y(int foot_y) { return foot_y / kCell; }

// Steps to the nearest node whose centre lies at (or just short of) the
// exit's trigger box.
Grid distance_to_exit(const FieldMemory& mem, const std::vector<char>& banned, const AreaExit& ex) {
    Grid g;
    std::vector<std::pair<int, int>> frontier;
    constexpr int kReach = 12;  // px: the walker is then pushed on into the box
    const int cx0 = std::max(0, (ex.x0 - kReach) / kCell), cx1 = std::min(kWalkCells - 1, (ex.x1 + kReach) / kCell);
    const int cy0 = std::max(0, (ex.y0 - kReach) / kCell), cy1 = std::min(kWalkCells - 1, (ex.y1 + kReach) / kCell);
    for (int cy = cy0; cy <= cy1; ++cy) {
        for (int cx = cx0; cx <= cx1; ++cx) {
            if (!passable(mem, banned, cx, cy)) continue;
            g.at(cx, cy) = 0;
            frontier.emplace_back(cx, cy);
        }
    }
    for (std::size_t i = 0; i < frontier.size(); ++i) {
        const auto [cx, cy] = frontier[i];
        const int next = g.get(cx, cy) + 1;
        for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
            const int nx = cx + dx, ny = cy + dy;
            if (!passable(mem, banned, nx, ny) || g.get(nx, ny) >= 0) continue;
            g.at(nx, ny) = next;
            frontier.emplace_back(nx, ny);
        }
    }
    return g;
}

std::uint32_t dir_key(int dir) {
    switch (dir) {
        case 0: return kKeyDown;   // 0 = S
        case 1: return kKeyUp;     // 1 = N
        case 2: return kKeyLeft;   // 2 = W
        default: return kKeyRight; // 3 = E
    }
}

// Where the player should arrive: a spot the game itself sends players to
// (another area's exit into this one), else the open cell nearest the centre
// of the walk map. The game loads whichever story/season variant of the area
// fits its progress, so the spot must be good ground, with room for the
// walker's box (see passable), in every variant, and inside the smallest map
// (a spot below the map's edge leaves the walker out of sight and stuck).
// `avoid`: spots tried already where the walker could not move; the next
// spot is at least kAvoidPx from each.
constexpr int kAvoidPx = 64;
bool arrival_point(const FieldAreaIndex& index, const AreaSpec& target, int only_variant,
                   const std::vector<std::pair<int, int>>& avoid, int* x, int* y, int* walk_dir) {
    std::vector<std::unique_ptr<std::array<std::uint8_t, kWalkBytes>>> walks;
    int map_w = target.map_w, map_h = target.map_h;
    for (const AreaSpec& a : index.areas()) {
        if (a.region != target.region || a.sub != target.sub) continue;
        if (only_variant >= 0 && a.variant != only_variant) continue;
        auto walk = std::make_unique<std::array<std::uint8_t, kWalkBytes>>();
        if (!index.decode_walk_map(a, walk.get())) continue;
        walks.push_back(std::move(walk));
        map_w = std::min(map_w, a.map_w);
        map_h = std::min(map_h, a.map_h);
    }
    if (walks.empty()) return false;
    const auto open = [&](int cx, int cy) {
        if (cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return false;
        for (const auto& w : walks) {
            if (((*w)[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] >> (cx & 7)) & 1u) continue;
            return false;
        }
        return true;
    };
    const auto roomy = [&](int x_px, int y_px) {
        const int cx = x_px / kCell, cy = y_px / kCell;
        if (x_px < 2 * kCell || y_px < 3 * kCell || x_px >= map_w - 2 * kCell || y_px >= map_h - kCell) return false;
        for (int dy = -2; dy <= 0; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                if (!open(cx + dx, cy + dy)) return false;
            }
        }
        return true;
    };
    // The walker's room to move: the largest connected stretch of such
    // spots, so it never lands in a pocket it cannot leave.
    const int cols = std::min(map_w / kCell, kWalkCells), rows = std::min(map_h / kCell, kWalkCells);
    std::vector<int> label(static_cast<std::size_t>(kWalkCells * kWalkCells), -1);
    std::vector<int> size;
    const auto spot = [&](int cx, int cy) { return roomy(cx * kCell + kCell / 2, cy * kCell + kCell / 2); };
    for (int cy = 0; cy < rows; ++cy) {
        for (int cx = 0; cx < cols; ++cx) {
            if (label[static_cast<std::size_t>(cy * kWalkCells + cx)] >= 0 || !spot(cx, cy)) continue;
            const int id = static_cast<int>(size.size());
            size.push_back(0);
            std::vector<std::pair<int, int>> stack{{cx, cy}};
            label[static_cast<std::size_t>(cy * kWalkCells + cx)] = id;
            while (!stack.empty()) {
                const auto [x0, y0] = stack.back();
                stack.pop_back();
                ++size[static_cast<std::size_t>(id)];
                for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
                    const int nx = x0 + dx, ny = y0 + dy;
                    if (nx < 0 || ny < 0 || nx >= cols || ny >= rows) continue;
                    if (label[static_cast<std::size_t>(ny * kWalkCells + nx)] >= 0 || !spot(nx, ny)) continue;
                    label[static_cast<std::size_t>(ny * kWalkCells + nx)] = id;
                    stack.emplace_back(nx, ny);
                }
            }
        }
    }
    if (size.empty()) return false;
    const int main_room = static_cast<int>(std::max_element(size.begin(), size.end()) - size.begin());
    const auto in_room = [&](int x_px, int y_px) {
        const int cx = x_px / kCell, cy = y_px / kCell;
        return cx >= 0 && cy >= 0 && cx < cols && cy < rows &&
               label[static_cast<std::size_t>(cy * kWalkCells + cx)] == main_room;
    };
    // After the load the game walks the player on, clear of the exit's
    // trigger (measured: about 60 px, sliding along walls), so the spot with
    // the most open ground all round is best: it is never walked into a
    // wall, a pocket or off the map (where the walker is out of sight).
    const int mx = map_w / 2, my = map_h / 2;
    for (int radius = 10; radius >= 1; --radius) {
        bool found = false;
        long best = 0;
        for (int cy = 0; cy < rows; ++cy) {
            for (int cx = 0; cx < cols; ++cx) {
                const int px = cx * kCell + kCell / 2, py = cy * kCell + kCell / 2;
                if (!in_room(px, py)) continue;
                bool far = true;
                for (const auto& [ax, ay] : avoid) {
                    if (std::abs(px - ax) < kAvoidPx && std::abs(py - ay) < kAvoidPx) far = false;
                }
                if (!far) continue;
                bool clear = true;
                for (int dy = -radius; dy <= radius && clear; ++dy) {
                    for (int dx = -radius; dx <= radius && clear; ++dx) clear = open(cx + dx, cy + dy);
                }
                if (!clear) continue;
                const long dist = static_cast<long>(px - mx) * (px - mx) + static_cast<long>(py - my) * (py - my);
                if (found && dist >= best) continue;
                found = true;
                best = dist;
                *x = px;
                *y = py;
            }
        }
        if (found) {
            // The way on from there with the longest run of open ground.
            int best_run = -1;
            *walk_dir = 0;
            for (int dir = 0; dir < 4; ++dir) {
                int run = 0;
                int cx = *x / kCell, cy = *y / kCell;
                while (run < 16 && roomy(cx * kCell + kCell / 2, cy * kCell + kCell / 2)) {
                    ++run;
                    cx += dir == 3 ? 1 : dir == 2 ? -1 : 0;
                    cy += dir == 0 ? 1 : dir == 1 ? -1 : 0;
                }
                if (run > best_run) {
                    best_run = run;
                    *walk_dir = dir;
                }
            }
            return true;
        }
    }
    return false;
}

struct Patched {
    std::uint32_t record = 0, w10 = 0, w14 = 0;
};

void restore(MgbaHost& host, const std::vector<Patched>& patched) {
    for (const Patched& p : patched) {
        host.patch_rom32(p.record + 0x10u, p.w10);
        host.patch_rom32(p.record + 0x14u, p.w14);
    }
}

}  // namespace

bool identify_loaded_area(MgbaHost& host, int* region, int* sub) {
    Look look;
    for (int i = 0; i < 3; ++i) {
        if (!look.step(host, 0)) return false;
    }
    if (!look.area) return false;
    *region = look.area->region;
    *sub = look.area->sub;
    return true;
}

// What one try is told and what it found.
struct WarpTry {
    // In: >= 0, land for that variant of the area alone (the one the game
    // loaded last time); exits (records) not to walk to; spots not to land on.
    int only_variant = -1;
    std::vector<std::uint32_t> skip;
    std::vector<std::pair<int, int>> avoid;
    // Out: the variant the game loaded, the exit walked to, the spot aimed at.
    int variant = -1;
    std::uint32_t used_exit = 0;
    int spot_x = -1, spot_y = -1;
};

static bool warp_attempt(MgbaHost& host, int region, int sub, WarpTry* t, std::string* message) {
    const std::vector<std::uint32_t>& skip = t->skip;
    const auto fail = [&](const std::string& why) {
        if (message) *message = why;
        return false;
    };
    Look look;
    for (int i = 0; i < 3; ++i) {
        if (!look.step(host, 0)) return fail("no cartridge");
    }
    if (look.is(region, sub)) {
        if (message) *message = "already there";
        return true;
    }
    const AreaSpec* target = look.index.find(region, sub);
    if (!target) return fail("the ROM has no area " + std::to_string(region) + "/" + std::to_string(sub));
    if (!look.area || !look.player) return fail("stand in a field first: no area or walker found here");
    if (look.area->exits.empty()) return fail("this area has no exit to go through");

    int arrive_x = 0, arrive_y = 0;
    int arrive_dir = 0;
    if (!arrival_point(look.index, *target, t->only_variant, t->avoid, &arrive_x, &arrive_y, &arrive_dir)) {
        return fail("no open ground found in the target area");
    }
    t->spot_x = arrive_x;
    t->spot_y = arrive_y;

    if (env::flag("LOG2V_WARP_TRACE")) std::fprintf(stderr, "[warp] arrival %d,%d\n", arrive_x, arrive_y);
    // The exit to walk to: the fewest steps from the player's cell.
    const AreaSpec start = *look.area;
    std::vector<char> banned(static_cast<std::size_t>(kWalkCells * kWalkCells), 0);
    Grid best;
    AreaExit through;
    const auto plan = [&]() {
        int best_exit = -1, best_steps = 0;
        for (std::size_t i = 0; i < start.exits.size(); ++i) {
            if (std::find(skip.begin(), skip.end(), start.exits[i].record) != skip.end()) continue;
            Grid g = distance_to_exit(*look.mem, banned, start.exits[i]);
            int ax = 0, ay = 0, steps = -1;
            g.anchor(node_x(look.foot_x), node_y(look.foot_y), &ax, &ay, &steps);
            if (steps < 0 || (best_exit >= 0 && steps >= best_steps)) continue;
            best = std::move(g);
            best_exit = static_cast<int>(i);
            best_steps = steps;
        }
        if (best_exit >= 0) through = start.exits[static_cast<std::size_t>(best_exit)];
        return best_exit >= 0;
    };
    if (!plan()) return fail("no exit of this area can be walked to from here");
    t->used_exit = through.record;

    // Every exit of the area leads to the target, so a trigger crossed on the
    // way does not take the player somewhere else.
    std::vector<Patched> patched;
    // The point to write: the spot for the feet, less where the game puts the
    // feet against it (land_offset) and its walk-in.
    int walk_dx = 0, walk_dy = 0;
    walk_in(arrive_dir, &walk_dx, &walk_dy);
    const int word_x = arrive_x - land_offset().dx - walk_dx;
    const int word_y = arrive_y - land_offset().dy - walk_dy;
    const std::uint32_t arrive_word = static_cast<std::uint32_t>(word_x & 0xFFFF) |
                                      (static_cast<std::uint32_t>(word_y & 0xFFFF) << 16);
    for (const AreaExit& ex : start.exits) {
        const std::uint8_t* rom = host.snapshot().rom;
        const std::size_t off = ex.record - 0x08000000u;
        if (!rom || off + 0x18u > host.snapshot().rom_size) continue;
        const auto word = [&](std::size_t o) {
            return static_cast<std::uint32_t>(rom[off + o]) | (static_cast<std::uint32_t>(rom[off + o + 1]) << 8) |
                   (static_cast<std::uint32_t>(rom[off + o + 2]) << 16) |
                   (static_cast<std::uint32_t>(rom[off + o + 3]) << 24);
        };
        Patched p{ex.record, word(0x10), word(0x14)};
        patched.push_back(p);
    }
    for (const Patched& p : patched) {
        const std::uint32_t w10 = (p.w10 & 0xFF000000u) | static_cast<std::uint32_t>(arrive_dir & 0xFF) | (static_cast<std::uint32_t>(region & 0xFF) << 8) |
                                  (static_cast<std::uint32_t>(sub & 0xFF) << 16);
        host.patch_rom32(p.record + 0x10u, w10);
        host.patch_rom32(p.record + 0x14u, arrive_word);
    }

    // Walk: down the distance field to the exit, then keep pushing into it.
    static const bool trace = env::flag("LOG2V_WARP_TRACE");
    bool ok = look.update(host);
    int stuck = 0, last_x = look.foot_x, last_y = look.foot_y;
    int frame = 0;
    bool left = false;
    for (; ok && frame < kPathFrames + kTransitionFrames; ++frame) {
        if (!look.player || !look.is(start.region, start.sub)) {
            left = true;
            break;
        }
        const int cx = node_x(look.foot_x), cy = node_y(look.foot_y);
        int ax = cx, ay = cy, d = -1;
        best.anchor(cx, cy, &ax, &ay, &d);
        // Where to go: the next node down the distance field (or the nearest
        // node, when the feet are off the route), centred before the turn so
        // the box stays in the cells the route was cleared for.
        std::uint32_t keys = 0;
        int tx = ax, ty = ay;
        if (d > 0) {
            for (const auto& [dx, dy] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
                if (best.get(ax + dx, ay + dy) == d - 1) {
                    tx = ax + dx;
                    ty = ay + dy;
                    break;
                }
            }
        }
        const int px = tx * kCell + kCell / 2, py = ty * kCell + kCell / 2;
        const int ex = px - look.foot_x, ey = py - look.foot_y;
        constexpr int kTol = 2;
        if (d < 0) {
            keys = 0;
        } else if (d == 0 && std::abs(ex) <= kTol * 3 && std::abs(ey) <= kTol * 3) {
            keys = dir_key(through.dir);
        } else {
            const bool horizontal = (tx != ax) || (std::abs(ex) >= std::abs(ey) && ty == ay);
            const int along = horizontal ? ex : ey, across = horizontal ? ey : ex;
            if (std::abs(across) > kTol) {
                // Line up with the route's row (column) first.
                keys = horizontal ? (across > 0 ? kKeyDown : kKeyUp) : (across > 0 ? kKeyRight : kKeyLeft);
            } else if (std::abs(along) > 0) {
                keys = horizontal ? (along > 0 ? kKeyRight : kKeyLeft) : (along > 0 ? kKeyDown : kKeyUp);
            }
        }
        if (look.foot_x == last_x && look.foot_y == last_y) {
            ++stuck;
            // Held: a cutscene or dialogue, or an object the walk map does
            // not show. B (pulsed) skips text without starting anything the
            // way A would (a save point, a shop); the cell ahead is banned
            // and the route planned round it.
            if (stuck % 30 >= 8 && stuck % 30 < 24) keys = (stuck / 4) % 2 == 0 ? kKeyB : 0;
            if (stuck % 30 == 0) {
                if (tx != cx || ty != cy) banned[static_cast<std::size_t>(ty * kWalkCells + tx)] = 1;
                if (!plan()) {
                    restore(host, patched);
                    return fail("no way round what holds the walker at " + std::to_string(cx * kCell) + "," +
                                std::to_string(cy * kCell));
                }
            }
            if (stuck > kStuckFrames) {
                restore(host, patched);
                return fail("the walker got stuck on the way to the exit at " + std::to_string(cx * kCell) + "," +
                            std::to_string(cy * kCell));
            }
        } else {
            stuck = 0;
            last_x = look.foot_x;
            last_y = look.foot_y;
        }
        if (trace && frame % 10 == 0) {
            std::fprintf(stderr, "[warp] f%d foot=%d,%d cell=%d,%d dist=%d keys=%x\n", frame, look.foot_x,
                         look.foot_y, cx, cy, d, keys);
        }
        ok = look.step(host, keys);
    }
    if (!ok || !left) {
        restore(host, patched);
        return fail("the exit did not trigger");
    }

    // The game fades out, loads the area and fades in.
    int settled = 0;
    for (int i = 0; ok && i < kTransitionFrames; ++i) {
        ok = look.step(host, 0);
        if (look.player && look.is(region, sub)) {
            if (++settled >= kSettleFrames) break;
        } else {
            settled = 0;
        }
    }
    restore(host, patched);
    if (!ok || settled < kSettleFrames) {
        char buf[160];
        std::snprintf(buf, sizeof(buf), "the exit led to %d/%d, not %d/%d", look.area ? look.area->region : -1,
                      look.area ? look.area->sub : -1, region, sub);
        return fail(buf);
    }
    if (look.area) t->variant = look.area->variant;
    // The walker must answer the D-pad where it landed (the area's name
    // banner holds input a while first). Judged by its feet in the game's
    // Player object where that reads: the sprite's box shifts by up to 16 px
    // when the walker only turns on the spot (measured at the 8/45 landing,
    // which passed as "moves" that way while the D-pad was dead). Without the
    // object, by the picture: the actor nearest the screen's centre, its feet
    // in the world (OAM box plus BG0's scroll).
    const auto walker_at = [&](int* wx, int* wy) {
        if (look.player) {
            *wx = look.foot_x;
            *wy = look.foot_y;
            return true;
        }
        const Scene scene = decode_scene(host.snapshot());
        const Sprite* nearest = nullptr;
        long best = 0;
        for (const Sprite& sp : scene.sprites) {
            if (sp.role != SpriteRole::Actor) continue;
            const long dx = sp.x + sp.w / 2 - kScreenWidth / 2, dy = sp.y + sp.h - kScreenHeight / 2;
            if (nearest == nullptr || dx * dx + dy * dy < best) {
                nearest = &sp;
                best = dx * dx + dy * dy;
            }
        }
        if (nearest == nullptr) return false;
        *wx = host.snapshot().bg[0].hofs + nearest->x + nearest->w / 2;
        *wy = host.snapshot().bg[0].vofs + nearest->y + nearest->h;
        return true;
    };
    const int landed_x = look.foot_x, landed_y = look.foot_y;
    bool moves = false;
    for (int round = 0; round < 12 && ok && !moves; ++round) {
        // Some areas open on a line of text or a scripted pause that holds
        // the D-pad: the walker lands in open ground, where A (pulsed) can
        // only click through it.
        if (round > 0 && round % 2 == 0) {
            for (int i = 0; i < 150 && ok; ++i) ok = look.step(host, (i / 6) % 2 == 0 ? kKeyA : 0);
        }
        int x0 = 0, y0 = 0;
        if (!walker_at(&x0, &y0)) break;
        for (const std::uint32_t key : {round % 2 == 0 ? kKeyLeft : kKeyRight, kKeyUp, kKeyDown}) {
            for (int i = 0; i < 20 && ok; ++i) ok = look.step(host, key);
            int x1 = 0, y1 = 0;
            const bool seen = walker_at(&x1, &y1);
            if (env::flag("LOG2V_WARP_TRACE")) {
                std::fprintf(stderr, "[warp] key %x: walker %d,%d -> %d,%d (seen %d)\n", key, x0, y0, x1, y1, seen ? 1 : 0);
            }
            if (seen && std::abs(x1 - x0) + std::abs(y1 - y0) >= kMinMove) {
                moves = true;
                break;
            }
        }
    }
    // Free there: where the feet landed against the point written is the
    // offset the next warp writes with (not when stuck: the walk-in did not end).
    if (moves && look.player) {
        const int ox = landed_x - word_x - walk_dx, oy = landed_y - word_y - walk_dy;
        if (std::abs(ox) < 128 && std::abs(oy) < 128) {
            land_offset().dx = ox;
            land_offset().dy = oy;
        }
        if (env::flag("LOG2V_WARP_TRACE")) {
            std::fprintf(stderr, "[warp] spot %d,%d, feet landed %d,%d: offset %d,%d\n", arrive_x, arrive_y,
                         landed_x, landed_y, ox, oy);
        }
    }
    for (int i = 0; i < 20 && ok; ++i) ok = look.step(host, 0);
    if (env::flag("LOG2V_WARP_TRACE")) {
        int wx = 0, wy = 0;
        walker_at(&wx, &wy);
        std::fprintf(stderr, "[warp] landed: foot %d,%d walker(world) %d,%d live-passable=%d moves=%d\n", look.foot_x, look.foot_y, wx, wy, passable(*look.mem, std::vector<char>(kWalkCells * kWalkCells, 0), node_x(look.foot_x), node_y(look.foot_y)) ? 1 : 0, moves ? 1 : 0);
    }
    if (const char* shot = env::text("LOG2V_WARP_SHOT"); shot && !moves) {
        if (std::FILE* f = open_file(shot, "wb")) {
            std::fprintf(f, "P6 240 160 255\n");
            for (int i = 0; i < 240 * 160; ++i) {
                const std::uint32_t px = host.framebuffer()[i];
                std::fputc(static_cast<int>(px & 255), f);
                std::fputc(static_cast<int>((px >> 8) & 255), f);
                std::fputc(static_cast<int>((px >> 16) & 255), f);
            }
            std::fclose(f);
        }
    }
    if (!ok || !moves) return fail("arrived in " + std::to_string(region) + "/" + std::to_string(sub) +
                                   " but the walker cannot move there");
    if (message) {
        char buf[96];
        std::snprintf(buf, sizeof(buf), "area %d/%d at %d,%d", region, sub, look.foot_x, look.foot_y);
        *message = buf;
    }
    return true;
}

bool warp_to_area(MgbaHost& host, int region, int sub, std::string* message) {
    namespace fs = std::filesystem;
    const std::string start = utf8_string(fs::temp_directory_path() / "log2v-warp-start.ss");
    const bool saved = host.save_state(start);
    // Each failure that another try can get round, again from the start:
    // - a door's script can ignore the rewritten exit record (measured: from
    //   the village of 1/2, the nearest door led to 1/6 whatever the record
    //   said): through the next nearest exit;
    // - landed where the walker cannot move (the game loaded another
    //   story/season variant than the spot was cleared for, or the spot is
    //   no good): another spot, cleared for the variant it loaded.
    constexpr int kMaxExitTries = 4;
    WarpTry t;
    std::string note;
    std::string led;  // where the first exit that went astray led: the reason worth telling
    for (int attempt = 0; attempt < kMaxExitTries + kMaxSpotTries; ++attempt) {
        t.used_exit = 0;
        t.spot_x = t.spot_y = -1;
        if (warp_attempt(host, region, sub, &t, &note)) {
            if (message) *message = note;
            return true;
        }
        if (!saved) break;
        if (note.find("led to") != std::string::npos && t.used_exit != 0 &&
            static_cast<int>(t.skip.size()) + 1 < kMaxExitTries) {
            if (led.empty()) led = note;
            t.skip.push_back(t.used_exit);
        } else if (note.find("cannot move") != std::string::npos && t.spot_x >= 0 &&
                   static_cast<int>(t.avoid.size()) + 1 < kMaxSpotTries) {
            t.avoid.emplace_back(t.spot_x, t.spot_y);
            if (t.variant >= 0) t.only_variant = t.variant;
        } else {
            if (note.find("led to") != std::string::npos && led.empty()) led = note;
            break;
        }
        if (!host.load_state(start)) break;
    }
    if (!led.empty() && note.find("no exit") != std::string::npos) note = led;
    if (saved) host.load_state(start);
    if (message) *message = note;
    return false;
}

bool warp_with_fallback(MgbaHost& host, int region, int sub, const std::vector<std::string>& bases,
                        std::string* message) {
    namespace fs = std::filesystem;
    const std::string home = utf8_string(fs::temp_directory_path() / "log2v-warp-home.ss");
    const bool saved = host.save_state(home);
    std::string note;
    if (warp_to_area(host, region, sub, &note)) {
        if (message) *message = note;
        return true;
    }
    const std::string first = note;
    for (const std::string& base : bases) {
        if (!host.load_state(base + "/state.ss")) continue;
        if (warp_to_area(host, region, sub, &note)) {
            if (message) *message = note + " (from " + utf8_string(fs_path(base).filename()) + ")";
            return true;
        }
    }
    if (saved) host.load_state(home);
    if (message) *message = first;
    return false;
}

int stamp_state_areas(MgbaHost& host, const std::vector<std::string>& dirs) {
    int stamped = 0;
    for (const std::string& dir : dirs) {
        const std::string ini = dir + "/view.ini";
        std::ifstream in(fs_path(ini));
        std::stringstream text;
        text << in.rdbuf();
        if (text.str().find("rom_area=") != std::string::npos) continue;
        if (!host.load_state(dir + "/state.ss")) continue;
        int region = 0, sub = 0;
        if (!identify_loaded_area(host, &region, &sub)) continue;
        std::ofstream out(fs_path(ini), std::ios::app);
        if (!out) continue;
        const std::string body = text.str();
        if (!body.empty() && body.back() != '\n') out << "\n";
        out << "rom_area=" << region << "/" << sub << "\n";
        ++stamped;
    }
    return stamped;
}

int run_stamp_areas(const std::string& rom_path, const std::vector<std::string>& dirs) {
    MgbaHost host;
    HostConfig config;
    config.rom_path = rom_path;
    config.save_path = utf8_string(std::filesystem::temp_directory_path() / "log2v-stamp.sav");
    std::string error;
    if (!host.init(config, &error)) {
        std::fprintf(stderr, "[stamp] host init failed: %s\n", error.c_str());
        return 1;
    }
    const int n = stamp_state_areas(host, dirs);
    std::printf("[stamp] %d of %zu states stamped with their ROM area\n", n, dirs.size());
    return 0;
}

}  // namespace log2v
