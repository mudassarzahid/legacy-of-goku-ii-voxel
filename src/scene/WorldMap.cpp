#include "scene/WorldMap.h"

#include "core/Path.h"

#include <climits>
#include <cmath>
#include <cstdio>
#include <algorithm>
#include <cstdlib>
#include <tuple>
#include <unordered_map>
#include <utility>

#include "core/Env.h"
#include "core/Hash.h"
#include "core/StageClock.h"
#include "gba/FieldPalette.h"
#include "scene/TileMath.h"
#include "scene/UnreachedWalk.h"

namespace log2v {
void WorldMap::clear_cache() {
    chunks_.clear();
    rom_map_filled_ = false;
    map_on_ = false;
    fill_on_ = false;
    fill_key_ = 0;
    void_framed_ = false;
    edges_known_ = false;
    fill_holes_.clear();
    poured_.clear();
    poured_bg_ = -1;
    beyond_.clear();
    area_resources_.fill(0);
    walk_valid_ = false;
    over_latched_ = false;
    ++area_;
    ++revision_;
}

// What a layer is came out otherwise than thought. On a map of the cartridge he still stands
// where he did, and the map is laid again.
void WorldMap::forget_cells(bool on_map) {
    if (!on_map) {
        clear_cache();
        return;
    }
    chunks_.clear();
    rom_map_filled_ = false;
    ++revision_;
}

// The cells of the whole map, and what of its edges update_edge_fill() would find. What the ring
// buffer shows is the live map's, and stays.
void WorldMap::take_map(const WorldMap& ahead) {
    std::unordered_map<std::int64_t, Chunk> live = std::exchange(chunks_, ahead.chunks_);
    rom_map_filled_ = true;
    rom_x0_ = ahead.rom_x0_;
    rom_y0_ = ahead.rom_y0_;
    rom_x1_ = ahead.rom_x1_;
    rom_y1_ = ahead.rom_y1_;
    for (const auto& [k, chunk] : live) {
        const int cx = static_cast<int>(k >> 32) * kChunkTiles;
        const int cy = static_cast<int>(static_cast<std::int32_t>(k & 0xFFFFFFFFLL)) * kChunkTiles;
        for (int i = 0; i < kChunkTiles * kChunkTiles; ++i) {
            const WorldCell& c = chunk.cells[static_cast<std::size_t>(i)];
            const int wx = cx + i % kChunkTiles, wy = cy + i / kChunkTiles;
            if (c.known && !off_rom_map(wx, wy)) cell_mut(wx, wy) = c;
        }
    }
    dominant_ground_ = ahead.dominant_ground_;
    map_on_ = ahead.map_on_;
    void_framed_ = ahead.void_framed_;
    map_x0_ = ahead.map_x0_;
    map_y0_ = ahead.map_y0_;
    map_x1_ = ahead.map_x1_;
    map_y1_ = ahead.map_y1_;
    fill_holes_ = ahead.fill_holes_;
    beyond_ = ahead.beyond_;
    edges_known_ = !ahead.fill_on_;
}

// A river can end a little short of the map's edge, where the game's screen never gets to: its
// bed goes on, in the tiles it has everywhere under the water, and lies dry (4/51). The water
// goes on over it. (x0, y0): the world tile of the walk map's first cell.
void WorldMap::pour_dry_bed(const std::array<std::uint8_t, kWalkBytes>* walk, int x0, int y0) {
    poured_.clear();
    poured_bg_ = -1;
    int water = -1;
    for (int bg = 0; bg < 4 && water < 0; ++bg) water = ground_light_layer(bg) ? bg : -1;
    if (water < 0 || !walk || !rom_map_filled_) return;
    const int w = rom_x1_ - rom_x0_, h = rom_y1_ - rom_y0_;
    const auto at = [&](int x, int y) { return x < 0 || y < 0 || x >= w || y >= h ? nullptr : cell(rom_x0_ + x, rom_y0_ + y); };
    const auto open = [&](int x, int y) {
        const int cx = rom_x0_ + x - x0, cy = rom_y0_ + y - y0;
        return cx >= 0 && cy >= 0 && cx < kWalkCells && cy < kWalkCells &&
               (((*walk)[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] >> (cx & 7)) & 1) != 0;
    };
    std::unordered_map<std::uint16_t, int> under_water;
    std::unordered_map<std::uint16_t, int> on_land;  // a meadow can go on under a fall's foot (4/53)
    for (int i = 0; i < w * h; ++i) {
        const WorldCell* c = at(i % w, i / w);
        if (!c || c->entry[ground_] == 0) continue;
        const std::uint16_t tile = c->entry[ground_] & 0x3FFu;
        if (c->entry[water] != 0) {
            ++under_water[tile];
        } else if (open(i % w, i / w)) {
            ++on_land[tile];
        }
    }
    const auto dry = [&](int x, int y) {
        const WorldCell* c = at(x, y);
        if (!c || !c->known || c->entry[water] != 0 || c->entry[ground_] == 0 || open(x, y)) return false;
        for (int bg = 0; bg < 4; ++bg) {
            if (bg != ground_ && bg != water && c->entry[bg] != 0) return false;
        }
        const auto it = under_water.find(c->entry[ground_] & 0x3FFu);
        if (it == under_water.end() || it->second < 3) return false;
        const auto land = on_land.find(it->first);
        return land == on_land.end() || land->second * 4 <= it->second;
    };
    constexpr std::array<std::pair<int, int>, 4> kBeside{{{0, 1}, {0, -1}, {1, 0}, {-1, 0}}};
    constexpr std::size_t kMost = 96;  // cells: an end of a river, not a field in the colour of its bed
    std::vector<std::uint8_t> seen(static_cast<std::size_t>(w * h), 0);
    for (int start = 0; start < w * h; ++start) {
        if (seen[static_cast<std::size_t>(start)] || !dry(start % w, start / w)) continue;
        std::vector<int> bed{start};
        seen[static_cast<std::size_t>(start)] = 1;
        int wet = 0, land = 0;
        bool ends = false;  // where the map draws nothing any more, short of its own edge
        for (std::size_t head = 0; head < bed.size(); ++head) {
            const int x = bed[head] % w, y = bed[head] / w;
            for (const auto& [dx, dy] : kBeside) {
                const WorldCell* c = at(x + dx, y + dy);
                if (!c) continue;
                if (c->entry[ground_] == 0) {
                    ends = true;
                } else if (c->entry[water] != 0) {
                    ++wet;
                } else if (!dry(x + dx, y + dy)) {
                    land += open(x + dx, y + dy);
                } else if (const int to = (y + dy) * w + x + dx; !seen[static_cast<std::size_t>(to)]) {
                    seen[static_cast<std::size_t>(to)] = 1;
                    bed.push_back(to);
                }
            }
        }
        if (!ends || wet < 3 || land > 0 || bed.size() > kMost) continue;
        for (const int i : bed) {
            // The surface is a picture that repeats: the nearest spot of it with the same place in that.
            constexpr int kRepeat = 8;
            std::uint16_t surface = 0;
            for (int away = 1; away <= 4 && surface == 0; ++away) {
                for (int dy = -away; dy <= away && surface == 0; ++dy) {
                    for (int dx = -away; dx <= away && surface == 0; ++dx) {
                        const WorldCell* c = at(i % w + dx * kRepeat, i / w + dy * kRepeat);
                        if (c) surface = c->entry[water];
                    }
                }
            }
            if (surface != 0) poured_[key(rom_x0_ + i % w, rom_y0_ + i / w)] = surface;
        }
    }
    if (poured_.empty()) return;
    poured_bg_ = water;
    for (const auto& [spot, surface] : poured_) {
        cell_mut(static_cast<int>(spot >> 32), static_cast<int>(static_cast<std::int32_t>(spot & 0xFFFFFFFFLL))).entry[water] = surface;
    }
}

int WorldMap::rom_ground(const AreaSpec& area) {
    const auto [it, fresh] = rom_grounds_.try_emplace(area.fmap_addr, 3);
    if (fresh) {
        WorldMap whole;
        if (whole.load_from_rom(area, rom_areas_, {.edge_fill = false})) it->second = whole.ground_;
    }
    return it->second;
}

void WorldMap::reset_layers() {
    offset_known_.fill(false);
    offset_changes_.fill(0);
    world_layer_.fill(false);
    light_layer_.fill(false);
}

void WorldMap::reset() {
    clear_cache();
    reset_layers();
    valid_ = false;
    prev_field_ = false;
    camera_x_ = camera_y_ = 0;
    dominant_ground_ = 0;
    seen_fmap_ = came_from_ = 0;
}

const WorldCell* WorldMap::cell(int wx, int wy) const {
    const auto it = chunks_.find(key(floor_div(wx, kChunkTiles), floor_div(wy, kChunkTiles)));
    if (it == chunks_.end()) return nullptr;
    const WorldCell& c = it->second.cells[floor_mod(wy, kChunkTiles) * kChunkTiles +
                                          floor_mod(wx, kChunkTiles)];
    return c.known ? &c : nullptr;
}

WorldCell& WorldMap::cell_mut(int wx, int wy) {
    Chunk& chunk = chunks_[key(floor_div(wx, kChunkTiles), floor_div(wy, kChunkTiles))];
    return chunk.cells[floor_mod(wy, kChunkTiles) * kChunkTiles + floor_mod(wx, kChunkTiles)];
}

// The world's zero is the walk map's, as of a map read from the cartridge
// (load_from_rom): what is built of that before he gets there fits however he
// came. The scroll registers only say where the ring buffer stands to it.
void WorldMap::place_on_map(const Scene& scene) {
    const FieldMemory& m = scene.memory;
    const bool on_map = m.found && floor_mod(raw_x_ - m.walk_x, 8) == 0 && floor_mod(raw_y_ - m.walk_y, 8) == 0;
    camera_x_ = on_map ? m.walk_x : raw_x_;
    camera_y_ = on_map ? m.walk_y : raw_y_;
    ring_x_ = floor_mod(raw_x_ - camera_x_, 512);
    ring_y_ = floor_mod(raw_y_ - camera_y_, 512);
}

void WorldMap::set_dominant_ground(const std::unordered_map<std::uint16_t, int>& counts) {
    int best = 0;
    for (const auto& [entry, count] : counts) {
        if (count < best || (count == best && entry >= dominant_ground_)) continue;
        best = count;
        dominant_ground_ = entry;
    }
}

// Removes live actor footprints from the walk map by OR-ing it with the ROM
// scenery walk map (FieldMap +0x34, docs/game-format.md), keeping script-opened
// gates open. Falls back to art matching when the area is not in the ROM table.
std::array<std::uint8_t, kWalkBytes> WorldMap::still_walk(const Scene& scene) {
    std::array<std::uint8_t, kWalkBytes> walk = scene.memory.walk;
    if (const std::array<std::uint8_t, kWalkBytes>* rom = rom_walk(scene.memory)) {
        for (std::size_t i = 0; i < walk.size(); ++i) walk[i] |= (*rom)[i];
        shut_unreached(*rom, &walk);
    } else {
        open_actor_footprints(scene, walk);
    }
    return walk;
}

int WorldMap::exit_at(int x, int y, int w, int h) const {
    const AreaSpec* area = rom_fmap_ ? rom_areas_.find(rom_fmap_) : nullptr;
    if (!area) return -1;
    for (const AreaExit& e : area->exits) {
        if (x < e.x1 && x + w > e.x0 && y < e.y1 && y + h > e.y0) return e.dir;
    }
    return -1;
}

const std::array<std::uint8_t, kWalkBytes>* WorldMap::rom_walk(const FieldMemory& memory) {
    static const bool live_only = env::flag("LOG2V_LIVE_WALK");
    if (live_only || !rom_areas_.init(memory.rom, memory.rom_size)) return nullptr;
    const AreaSpec* area = rom_areas_.identify(memory);
    if (area == nullptr) {
        rom_region_ = rom_sub_ = -1;
        rom_fmap_ = 0;
        rom_walk_area_ = 0;
        blast_valid_ = false;
        return nullptr;
    }
    rom_region_ = area->region;
    rom_sub_ = area->sub;
    rom_fmap_ = area->fmap_addr;
    read_rom_layers(*area);
    if (area->fmap_addr != seen_fmap_) {
        came_from_ = seen_fmap_;
        seen_fmap_ = area->fmap_addr;
    }
    if (area->fmap_addr != rom_walk_area_) {
        rom_walk_area_ = area->fmap_addr;
        rom_walk_ok_ = rom_areas_.decode_walk_map(*area, &rom_walk_map_);
        read_blast_map(*area, rom_areas_);
    }
    return rom_walk_ok_ ? &rom_walk_map_ : nullptr;
}

void WorldMap::read_rom_layers(const AreaSpec& area) {
    for (std::size_t bg = 0; bg < 4; ++bg) {
        rom_priority_[bg] = area.layers[bg].priority;
        rom_blended_[bg] = area.layers[bg].blended;
    }
}

std::uint64_t WorldMap::content(int x0, int y0, int w, int h) const {
    // A layer that draws nothing here is none.
    std::array<bool, 4> drawn{};
    std::vector<std::uint16_t> cells(static_cast<std::size_t>(w) * static_cast<std::size_t>(h) * 5);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const WorldCell* c = cell(x0 + x, y0 + y);
            if (!c) continue;
            std::uint16_t* to = cells.data() + static_cast<std::size_t>(y * w + x) * 5;
            std::copy(c->entry.begin(), c->entry.end(), to);
            to[4] = c->filler ? 2 : 1;
            for (std::size_t bg = 0; bg < 4; ++bg) drawn[bg] = drawn[bg] || c->entry[bg] != 0;
        }
    }
    std::vector<std::int32_t> of{static_cast<std::int32_t>(rom_map()), ground_, dominant_ground_, rom_map_filled_, rom_x0_, rom_y0_, rom_x1_, rom_y1_,
                                 walk_valid_, walk_dx_, walk_dy_, blast_valid_, void_framed_, map_on_, fill_on_};
    for (std::size_t bg = 0; bg < 4; ++bg) {
        if (!drawn[bg]) continue;
        for (const int v : {static_cast<int>(bg), static_cast<int>(world_layer_[bg]), static_cast<int>(light_layer_[bg]), static_cast<int>(over_layer_[bg]), bg_priority_[bg]}) of.push_back(v);
    }
    if (map_on_) of.insert(of.end(), {map_x0_, map_y0_, map_x1_, map_y1_});
    if (fill_on_) {
        for (const int v : {fill_x0_, fill_y0_, fill_x1_, fill_y1_}) of.push_back(v);
        for (const auto& hole : fill_holes_) of.insert(of.end(), hole.begin(), hole.end());
    }
    std::uint64_t key = hash_bytes(of.data(), of.size() * sizeof of[0]);
    if (walk_valid_) key = hash_bytes(walk_.data(), walk_.size(), key);
    if (blast_valid_) key = hash_bytes(blast_.data(), blast_.size(), key);
    return hash_bytes(cells.data(), cells.size() * sizeof cells[0], key);
}

bool WorldMap::use_rom_layers() {
    if (rom_map() == 0) return false;
    const auto was = std::tuple(bg_priority_, light_layer_, over_layer_);
    for (std::size_t bg = 0; bg < 4; ++bg) {
        const bool drawn = world_layer_[bg] && static_cast<int>(bg) != ground_;
        bg_priority_[bg] = rom_priority_[bg];
        light_layer_[bg] = drawn && rom_blended_[bg];
        over_layer_[bg] = drawn && !light_layer_[bg] && bg_priority_[bg] < 2;
    }
    return was != std::tuple(bg_priority_, light_layer_, over_layer_);
}

// An area without fights leaves its blast map open nearly everywhere. Measured
// on both builds: of the cells that block the walker, 92 maps block a blast on
// none, 234 on more than a fifth (most on over 70%) and 10 on a few.
void WorldMap::read_blast_map(const AreaSpec& area, const FieldAreaIndex& index) {
    constexpr int kAuthoredShare = 5;
    blast_valid_ = false;
    std::array<std::uint8_t, kWalkBytes> walk{};
    if (!index.decode_walk_map(area, &walk) || !index.decode_blast_map(area, &blast_)) return;
    int blocked = 0, both = 0;
    for (int cy = 0; cy < area.map_h / 8; ++cy) {
        for (int cx = 0; cx < area.map_w / 8; ++cx) {
            const auto at = static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3));
            if (((walk[at] >> (cx & 7)) & 1u) != 0) continue;
            ++blocked;
            both += ((blast_[at] >> (cx & 7)) & 1u) == 0;
        }
    }
    blast_valid_ = both * kAuthoredShare > blocked;
}

// Fallback when the ROM walk map is unavailable: opens blocked cells under
// actor footprints (box width by half-width at the feet) whose under-walker art
// matches nearby walkable ground, leaving cliffs and walls blocked.
bool WorldMap::open_actor_footprints(const Scene& scene,
                                     std::array<std::uint8_t, kWalkBytes>& walk) const {
    constexpr int kArtReach = 6;  // cells searched for the same ground art
    const auto blocked = [&](int cx, int cy) {
        return cx >= 0 && cy >= 0 && cx < kWalkCells && cy < kWalkCells &&
               ((walk[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] >> (cx & 7)) & 1u) == 0;
    };
    const auto same_ground = [&](const WorldCell& a, const WorldCell& b) {
        bool any = false;
        for (int bg = 0; bg < 4; ++bg) {
            if (!world_layer_[bg] || light_layer_[bg] || over_layer_[bg]) continue;
            if (a.entry[bg] != b.entry[bg]) return false;
            any = any || a.entry[bg] != 0;
        }
        return any;
    };
    const auto walkable_art = [&](int cx, int cy) {
        const WorldCell* c = cell(cx - walk_dx_, cy - walk_dy_);
        if (c == nullptr) return false;
        for (int dy = -kArtReach; dy <= kArtReach; ++dy) {
            for (int dx = -kArtReach; dx <= kArtReach; ++dx) {
                if ((dx == 0 && dy == 0) || blocked(cx + dx, cy + dy)) continue;
                if (cx + dx < 0 || cy + dy < 0 || cx + dx >= kWalkCells || cy + dy >= kWalkCells) continue;
                const WorldCell* o = cell(cx + dx - walk_dx_, cy + dy - walk_dy_);
                if (o != nullptr && same_ground(*c, *o)) return true;
            }
        }
        return false;
    };
    bool opened = false;
    std::vector<std::pair<int, int>> cells;
    // A box in screen pixels; the walk map's pixel at the screen's top-left
    // is (walk_x, walk_y).
    const auto footprint = [&](int sx, int sy, int w, int h) {
        if (w <= 0 || h <= 0) return;
        const int x0 = scene.memory.walk_x + sx, x1 = x0 + w;
        const int y1 = scene.memory.walk_y + sy + h, y0 = y1 - std::max(8, w / 2);
        // Cells whose centre lies in the footprint: the actor's own shadow or
        // base is often drawn into the ground (a boulder's, a pillar's foot),
        // so one cell of open-ground art opens the core footprint.
        cells.clear();
        bool on_ground = false;
        for (int cy = floor_div(y0 + 4, 8); cy * 8 + 4 < y1; ++cy) {
            for (int cx = floor_div(x0 + 4, 8); cx * 8 + 4 < x1; ++cx) {
                if (!blocked(cx, cy)) continue;
                cells.emplace_back(cx, cy);
                on_ground = on_ground || walkable_art(cx, cy);
            }
        }
        if (on_ground) {
            for (const auto& [cx, cy] : cells) {
                walk[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] |=
                    static_cast<std::uint8_t>(1u << (cx & 7));
                opened = true;
            }
        }
        // Moving actors (e.g. patrolling snakes) also block walk-map cells
        // their feet box only partially overlaps across a tile edge. Open
        // those overlapped edge cells only when their own under-walker art
        // matches nearby open ground, so an adjacent wall or trunk stays shut.
        for (int cy = floor_div(y0, 8); cy <= floor_div(y1 - 1, 8); ++cy) {
            for (int cx = floor_div(x0, 8); cx <= floor_div(x1 - 1, 8); ++cx) {
                if (!blocked(cx, cy) || !walkable_art(cx, cy)) continue;
                walk[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] |=
                    static_cast<std::uint8_t>(1u << (cx & 7));
                opened = true;
            }
        }
    };
    for (const Sprite& sp : scene.sprites) {
        if (sp.role != SpriteRole::Actor) continue;
        // The art, not the double-size affine box.
        footprint(sp.x + (sp.w - sp.art_w) / 2, sp.y + (sp.h - sp.art_h) / 2, sp.art_w, sp.art_h);
    }
    for (const FieldSprite& fs : scene.memory.field_sprites) footprint(fs.x, fs.y, fs.w, fs.h);
    return opened;
}

namespace {

constexpr char kWorldMagic[4] = {'L', '2', 'W', 'M'};
constexpr std::uint32_t kWorldVersion = 1;

template <typename T>
bool put(std::FILE* f, const T& value) {
    return std::fwrite(&value, sizeof(T), 1, f) == 1;
}

template <typename T>
bool get(std::FILE* f, T* value) {
    return std::fread(value, sizeof(T), 1, f) == 1;
}

}  // namespace

bool WorldMap::load_from_rom(const AreaSpec& area, FieldAreaIndex& index, const RomView& view) {
    const std::uint8_t bg_enable_mask = view.bg_mask;
    reset();
    came_from_ = view.came_from;
    const int tw = area.map_w / 8;
    const int th = area.map_h / 8;
    if (tw <= 0 || th <= 0 || tw > kWalkCells || th > kWalkCells) return false;

    if (index.decode_walk_map(area, &walk_)) {
        walk_valid_ = true;
        walk_dx_ = 0;
        walk_dy_ = 0;
        rom_walk_map_ = walk_;
        rom_walk_ok_ = true;
        if (view.walk) {
            for (std::size_t i = 0; i < walk_.size(); ++i) walk_[i] |= (*view.walk)[i];
        }
    }
    read_blast_map(area, index);
    read_rom_layers(area);

    std::array<std::vector<const FieldChunk*>, 4> decoded{};
    std::array<int, 4> filled{};
    std::array<int, 4> filled_open{};
    for (int bg = 0; bg < 4; ++bg) {
        const AreaLayerSpec& l = area.layers[static_cast<std::size_t>(bg)];
        bg_priority_[bg] = l.priority;
        if (bg_enable_mask != 0xFFu && (bg_enable_mask & (1u << bg)) == 0) continue;
        if (l.parallax || l.cols <= 0 || l.rows <= 0 ||
            l.chunks.size() != static_cast<std::size_t>(l.cols * l.rows)) {
            continue;
        }
        decoded[bg].assign(l.chunks.size(), nullptr);
        bool ok = true;
        for (std::size_t i = 0; i < l.chunks.size(); ++i) {
            if (!l.chunks[i]) continue;
            decoded[bg][i] = index.decode_chunk(l.chunks[i]);
            if (!decoded[bg][i]) {
                ok = false;
                break;
            }
        }
        if (!ok) continue;
        const int ox_t = l.off_x / 8;
        const int oy_t = l.off_y / 8;
        for (int wy = 0; wy < th; ++wy) {
            const int my = wy + oy_t;
            if (my < 0 || my >= l.rows * kChunkTiles32) continue;
            for (int wx = 0; wx < tw; ++wx) {
                const int mx = wx + ox_t;
                if (mx < 0 || mx >= l.cols * kChunkTiles32) continue;
                const FieldChunk* ch =
                    decoded[bg][static_cast<std::size_t>((my / kChunkTiles32) * l.cols + (mx / kChunkTiles32))];
                if (!ch) continue;
                const std::uint16_t e =
                    (*ch)[static_cast<std::size_t>((my % kChunkTiles32) * kChunkTiles32 + (mx % kChunkTiles32))];
                if (e != 0) {
                    ++filled[bg];
                    if (!walk_valid_ || walk(wx, wy) == Walk::Open) ++filled_open[bg];
                }
            }
        }
        if (filled[bg] > 0) {
            // An unvisited neighbour's blended ground-priority layer whose tiles
            // lie mostly on open walkable floor (never blocked water) is a
            // script-toggled effect such as an electric barrier: keep it off
            // until live DISPCNT observes it enabled in that area.
            if (bg_enable_mask == 0xFFu && l.blended && l.priority >= 2 && walk_valid_ &&
                filled_open[bg] * 2 > filled[bg]) {
                continue;
            }
            world_layer_[bg] = true;
            light_layer_[bg] = l.blended;
        }
    }

    // Ground is always at or behind actors (priority >= 2) and non-blended; pick the
    // layer with the densest coverage over walkable tiles (falling back to any layer).
    int best_bg = -1, best_open = -1, best_prio = -1, best_all = -1;
    for (int bg = 0; bg < 4; ++bg) {
        if (!world_layer_[bg] || light_layer_[bg] || bg_priority_[bg] < 2) continue;
        if (filled_open[bg] > best_open ||
            (filled_open[bg] == best_open && bg_priority_[bg] > best_prio) ||
            (filled_open[bg] == best_open && bg_priority_[bg] == best_prio && filled[bg] > best_all)) {
            best_bg = bg;
            best_open = filled_open[bg];
            best_prio = bg_priority_[bg];
            best_all = filled[bg];
        }
    }
    if (best_bg < 0) {
        for (int bg = 0; bg < 4; ++bg) {
            if (world_layer_[bg] && filled[bg] > best_all) {
                best_all = filled[bg];
                best_bg = bg;
            }
        }
    }
    if (best_bg < 0) return false;
    ground_ = best_bg;
    light_layer_[ground_] = false;

    // Field actors are always drawn at OBJ priority 2; layers with priority < 2 are over-walker.
    for (int bg = 0; bg < 4; ++bg) {
        over_layer_[bg] = (bg != ground_) && world_layer_[bg] && !light_layer_[bg] && bg_priority_[bg] < 2;
    }
    over_latch_ = over_layer_;
    over_latched_ = true;

    int x0 = 0, y0 = 0, x1 = tw, y1 = th;
    if (view.whole_layers) {
        x0 = y0 = INT_MAX;
        x1 = y1 = INT_MIN;
        for (std::size_t bg = 0; bg < 4; ++bg) {
            const AreaLayerSpec& l = area.layers[bg];
            if (l.parallax || l.cols <= 0 || l.rows <= 0 || (bg_enable_mask & (1u << bg)) == 0) continue;
            x0 = std::min(x0, -l.off_x / 8);
            y0 = std::min(y0, -l.off_y / 8);
            x1 = std::max(x1, l.cols * kChunkTiles32 - l.off_x / 8);
            y1 = std::max(y1, l.rows * kChunkTiles32 - l.off_y / 8);
        }
    }
    std::unordered_map<std::uint16_t, int> ground_counts;
    for (int wy = y0; wy < y1; ++wy) {
        for (int wx = x0; wx < x1; ++wx) {
            WorldCell& c = cell_mut(wx, wy);
            c.known = true;
            for (int bg = 0; bg < 4; ++bg) {
                if (!world_layer_[bg]) {
                    c.entry[bg] = 0;
                    continue;
                }
                const AreaLayerSpec& l = area.layers[static_cast<std::size_t>(bg)];
                const int mx = wx + l.off_x / 8;
                const int my = wy + l.off_y / 8;
                std::uint16_t e = 0;
                if (mx >= 0 && my >= 0 && mx < l.cols * kChunkTiles32 && my < l.rows * kChunkTiles32) {
                    const FieldChunk* ch =
                        decoded[bg][static_cast<std::size_t>((my / kChunkTiles32) * l.cols + (mx / kChunkTiles32))];
                    if (ch) {
                        e = (*ch)[static_cast<std::size_t>((my % kChunkTiles32) * kChunkTiles32 + (mx % kChunkTiles32))];
                    }
                }
                c.entry[bg] = e;
            }
            if (c.entry[ground_] != 0) ++ground_counts[c.entry[ground_]];
        }
    }
    set_dominant_ground(ground_counts);

    rom_region_ = area.region;
    rom_sub_ = area.sub;
    rom_fmap_ = area.fmap_addr;
    rom_map_filled_ = true;
    rom_x0_ = x0;
    rom_y0_ = y0;
    rom_x1_ = x1;
    rom_y1_ = y1;

    camera_x_ = 0;
    camera_y_ = 0;
    valid_ = true;
    void_framed_ = walk_valid_ && classify_void_frame(area, index);
    if (walk_valid_) pour_dry_bed(&rom_walk_map_, 0, 0);
    if (view.edge_fill && walk_valid_) {
        stitched_neighbors_ = true;
        apply_edge_fill(area, index, true);
    }
    ++revision_;
    return true;
}

// ---- edge fill --------------------------------------------------------------
// Repeats an outdoor map's blocked border band past FieldMap +0x08 so the 3D
// camera does not look straight into void.

bool WorldMap::fill_source(int* wx, int* wy) const {
    int x = *wx, y = *wy;
    if (!fill_on_ || x < fill_x0_ || y < fill_y0_ || x >= fill_x1_ || y >= fill_y1_) return false;
    for (const std::array<int, 4>& h : fill_holes_) {
        if (x >= h[0] && y >= h[1] && x < h[2] && y < h[3]) return false;
    }
    // Rows (columns) past an edge repeat the band's with its period, the
    // last line of the period next to the edge: [p-1 ... 0][0 ... map].
    if (y < map_y0_) {
        y = map_y0_ + floor_mod(y - map_y0_, fill_period_[0]);
    } else if (y >= map_y1_) {
        y = map_y1_ - fill_period_[1] + floor_mod(y - map_y1_, fill_period_[1]);
    }
    if (x < map_x0_) {
        x = map_x0_ + floor_mod(x - map_x0_, fill_period_[2]);
    } else if (x >= map_x1_) {
        x = map_x1_ - fill_period_[3] + floor_mod(x - map_x1_, fill_period_[3]);
    }
    *wx = x;
    *wy = y;
    return true;
}

void WorldMap::clear_edge_fill() {
    map_on_ = false;
    fill_on_ = false;
    fill_holes_.clear();
    beyond_.clear();
    for (auto& [k, chunk] : chunks_) {
        const int cx = static_cast<int>(k >> 32);
        const int cy = static_cast<int>(static_cast<std::uint32_t>(k));
        for (int i = 0; i < kChunkTiles * kChunkTiles; ++i) {
            WorldCell& c = chunk.cells[static_cast<std::size_t>(i)];
            if (!c.filler) continue;
            const int wx = cx * kChunkTiles + i % kChunkTiles, wy = cy * kChunkTiles + i / kChunkTiles;
            c = WorldCell{};
            // Inside the ROM map's layers a cell past the edge is blank, as
            // the fill found it.
            c.known = rom_map_filled_ && wx >= rom_x0_ && wy >= rom_y0_ && wx < rom_x1_ && wy < rom_y1_;
        }
    }
}

// Places two-hop neighbours via stitched links. Loop maps can overlap by a
// narrow border strip (up to 6 tiles, e.g. 8/3 against 8/7) and stay; deeper
// overlaps come from another branch of the loop and are omitted.
void WorldMap::add_beyond_maps(const std::vector<NeighborLink>& links, const FieldAreaIndex& index) {
    auto add_via = [&](const NeighborLink& from) {
        const AreaSpec* via = index.find(from.neighbor_fmap);
        if (!via) return;
        for (const NeighborLink& l : index.neighbors(*via, rom_fmap_)) {
            const AreaSpec* nb = index.find(l.neighbor_fmap);
            if (!nb || nb->fmap_addr == rom_fmap_) continue;
            const bool stitched = std::any_of(links.begin(), links.end(), [nb](const NeighborLink& own) {
                return own.neighbor_fmap == nb->fmap_addr;
            });
            const int bx = map_x0_ + floor_div(from.off_x_px + l.off_x_px, 8);
            const int by = map_y0_ + floor_div(from.off_y_px + l.off_y_px, 8);
            const std::array<int, 4> box{bx, by, bx + nb->map_w / 8, by + nb->map_h / 8};
            constexpr int kStrip = 6;
            const auto overlaps = [&box](const std::array<int, 4>& o) {
                const int w = std::min(box[2], o[2]) - std::max(box[0], o[0]);
                const int h = std::min(box[3], o[3]) - std::max(box[1], o[1]);
                return std::min(w, h) > kStrip;
            };
            // The next area can meet this one even when no exit links
            // them directly. Keep that part of the border on a cold load.
            if (from.neighbor_fmap != came_from_) {
                const int w = std::min(box[2], map_x1_) - std::max(bx, map_x0_);
                const int h = std::min(box[3], map_y1_) - std::max(by, map_y0_);
                if (std::min(w, h) != 0 || std::max(w, h) <= 0) continue;
            }
            if (stitched || overlaps({map_x0_, map_y0_, map_x1_, map_y1_}) ||
                std::any_of(fill_holes_.begin(), fill_holes_.end(), overlaps)) {
                continue;
            }
            fill_holes_.push_back(box);
            beyond_.push_back({nb->fmap_addr, via->fmap_addr, bx, by});
        }
    };
    // Preserve the previous view first if two paths reach the same place.
    for (const auto& link : links) if (link.neighbor_fmap == came_from_) add_via(link);
    for (const auto& link : links) if (link.neighbor_fmap != came_from_) add_via(link);
}

bool WorldMap::update_edge_fill() {
    const AreaSpec* area =
        (rom_fmap_ != 0 && rom_map_filled_ && walk_valid_) ? rom_areas_.find(rom_fmap_) : nullptr;
    // A frame the area is not identified on (a transition, a menu) keeps
    // the fill: the cache resets when the area changes.
    if (!area) return false;
    std::uint64_t key = 0;
    {
        key = 1469598103934665603ull;
        auto mix = [&key](std::int64_t v) { key = (key ^ static_cast<std::uint64_t>(v)) * 1099511628211ull; };
        mix(rom_fmap_);
        mix(walk_dx_);
        mix(walk_dy_);
        mix(stitched_neighbors_ ? 1 : 0);
        mix(came_from_);
        for (const std::int64_t v : rom_map_key_) mix(v);
    }
    if (key == fill_key_) return false;
    fill_key_ = key;
    if (std::exchange(edges_known_, false)) return true;
    return apply_edge_fill(*area, rom_areas_, stitched_neighbors_);
}

bool WorldMap::classify_void_frame(const AreaSpec& area, FieldAreaIndex& index) const {
    const int tw = area.map_w / 8, th = area.map_h / 8;
    // A room has no edge-to-edge passage: its void is its frame. An indoor room
    // or cave whose side hallway touches an edge still has blank or solid-black
    // void tiles around its outer border, unlike outdoor maps whose perimeter
    // is solid scenery.
    std::bitset<1024> void_tiles;
    if (tw >= 4 && th >= 4) {
        std::array<std::uint8_t, 64 * 1024> vram{};
        std::bitset<1024> anim;
        if (index.decode_tileset(area, &vram, &anim) && index.rom()) {
            // Opaque black only: index 0 is transparent, so an all-zero tile
            // on an upper layer is empty art, not the void that frames a cave.
            // Without the ROM's field palette no tile counts as void.
            std::bitset<256> black_idx;
            const std::uint8_t* rom = index.rom();
            const std::size_t rom_size = index.rom_size();
            std::size_t bg_off = 0, obj_off = 0;
            if (rom && rom_size > 0 && find_rom_field_palette(rom, rom_size, &bg_off, &obj_off) &&
                bg_off + 512 <= rom_size) {
                for (int ci = 1; ci < 256; ++ci) {
                    const std::uint16_t w = static_cast<std::uint16_t>(
                        rom[bg_off + static_cast<std::size_t>(ci) * 2] |
                        (rom[bg_off + static_cast<std::size_t>(ci) * 2 + 1] << 8));
                    if ((w & 0x7FFFu) == 0) black_idx.set(static_cast<std::size_t>(ci));
                }
            }
            for (int t = 0; t < 1024; ++t) {
                if (anim.test(static_cast<std::size_t>(t))) continue;
                bool all_void = true;
                const std::uint8_t* tp = vram.data() + static_cast<std::size_t>(t) * 64;
                for (int p = 0; p < 64; ++p) {
                    if (!black_idx.test(tp[p])) {
                        all_void = false;
                        break;
                    }
                }
                if (all_void) void_tiles.set(static_cast<std::size_t>(t));
            }
        }
    }
    int perim = 0, blank_perim = 0, void_perim = 0;
    if (tw >= 4 && th >= 4) {
        const int x0 = -walk_dx_, y0 = -walk_dy_;
        auto check = [&](int wx, int wy) {
            ++perim;
            const WorldCell* c = cell(wx, wy);
            if (!c || c->entry[ground_] == 0) {
                ++blank_perim;
                return;
            }
            for (int bg = 0; bg < 4; ++bg) {
                if (!world_layer_[bg] || light_layer_[bg] || !c->entry[bg]) continue;
                if (void_tiles.test(static_cast<std::size_t>(c->entry[bg] & 0x3FFu))) {
                    ++blank_perim;
                    ++void_perim;
                    return;
                }
            }
        };
        for (int tx = 0; tx < tw; ++tx) {
            check(x0 + tx, y0);
            check(x0 + tx, y0 + th - 1);
        }
        for (int ty = 1; ty + 1 < th; ++ty) {
            check(x0, y0 + ty);
            check(x0 + tw - 1, y0 + ty);
        }
    }
    // Outdoor maps have no solid-black void tiles on their outer border; a cave
    // whose north/west borders are solid rock still carries >= 10% void along
    // its open cutouts (e.g. area 4/61).
    return perim > 0 && (blank_perim * 4 >= perim || (void_perim >= 12 && void_perim * 10 >= perim));
}

bool WorldMap::apply_edge_fill(const AreaSpec& area, FieldAreaIndex& index,
                               bool stitched_neighbors) {
    // Edge fill is opt-in via LOG2V_EDGE_FILL=1; map and neighbour boxes always apply.
    static const bool lay_fill = env::flag("LOG2V_EDGE_FILL");
    const bool had = fill_on_ || map_on_;
    clear_edge_fill();
    const int tw = area.map_w / 8, th = area.map_h / 8;
    void_framed_ = classify_void_frame(area, index);
    const bool void_framed = void_framed_;
    const std::vector<NeighborLink> links = index.neighbors(area, came_from_);
    const bool outdoors = !void_framed && (!links.empty() || index.has_edge_passage(area));
    // Keep map plus fill inside the whole-map solve window (kMaxWholeSpan in render/TerrainBuild.h).
    const int margin = std::min(kEdgeFillReach, (kWalkCells - std::max(tw, th)) / 2);
    if (!outdoors || tw < 4 || th < 4 || margin < 4) {
        if (env::flag("LOG2V_DEBUG_FILL")) {
            std::fprintf(stderr, "[fill] area (%d,%d) %dx%d tiles not filled: %zu neighbours, %zu exits\n",
                         area.region, area.sub, tw, th, links.size(), area.exits.size());
            for (const AreaExit& e : area.exits) {
                const AreaSpec* d = index.find(e.dest_region, e.dest_sub, area.variant);
                std::fprintf(stderr, "[fill]   exit dir %d box %d,%d..%d,%d -> (%d,%d) at %d,%d of %dx%d\n",
                             e.dir, e.x0, e.y0, e.x1, e.y1, e.dest_region, e.dest_sub, e.dest_x, e.dest_y,
                             d ? d->map_w : 0, d ? d->map_h : 0);
            }
        }
        return had;
    }

    map_x0_ = -walk_dx_;
    map_y0_ = -walk_dy_;
    map_x1_ = map_x0_ + tw;
    map_y1_ = map_y0_ + th;
    map_on_ = true;
    if (stitched_neighbors) {
        for (const NeighborLink& l : links) {
            const AreaSpec* nb = index.find(l.neighbor_fmap);
            if (!nb) continue;
            const int hx = map_x0_ + floor_div(l.off_x_px, 8), hy = map_y0_ + floor_div(l.off_y_px, 8);
            fill_holes_.push_back({hx, hy, hx + nb->map_w / 8, hy + nb->map_h / 8});
        }
        add_beyond_maps(links, index);
    }
    if (!lay_fill) {
        if (env::flag("LOG2V_DEBUG_FILL")) {
            std::fprintf(stderr, "[fill] area (%d,%d) map x %d..%d y %d..%d, %zu stitched holes, fill off\n",
                         area.region, area.sub, map_x0_, map_x1_ - 1, map_y0_, map_y1_ - 1, fill_holes_.size());
        }
        return true;
    }

    // Find each edge's blocked border depth and repeat period so copied bands
    // tile across the map edge without a seam.
    constexpr int kMaxPeriod = 16;
    constexpr int kSeamLines = 2;
    auto line_cell = [&](int edge, int k, int t, int* x, int* y) {
        switch (edge) {
            case 0: *x = map_x0_ + t; *y = map_y0_ + k; break;        // north
            case 1: *x = map_x0_ + t; *y = map_y1_ - 1 - k; break;    // south
            case 2: *x = map_x0_ + k; *y = map_y0_ + t; break;        // west
            default: *x = map_x1_ - 1 - k; *y = map_y0_ + t; break;   // east
        }
    };
    // Ground tiles appearing widely on open floor (roads, grass, dirt): a
    // blocked curb cell painted with one belongs to the interior floor, not
    // the solid outer rock/forest border band.
    std::array<int, 1024> open_tile_count{};
    for (int wy = map_y0_; wy < map_y1_; ++wy) {
        for (int wx = map_x0_; wx < map_x1_; ++wx) {
            if (walk(wx, wy) != Walk::Open) continue;
            const WorldCell* c = cell(wx, wy);
            if (c && c->entry[ground_]) ++open_tile_count[c->entry[ground_] & 0x3FFu];
        }
    }
    std::array<int, 4> bands{};
    for (int edge = 0; edge < 4; ++edge) {
        const int len = edge < 2 ? tw : th;
        const int depth = edge < 2 ? th : tw;
        int band = 0;
        int edge_open = 0;
        for (; band < std::min(depth, kMaxPeriod); ++band) {
            int blocked = 0;
            int open = 0;
            for (int t = 0; t < len; ++t) {
                int x = 0, y = 0;
                line_cell(edge, band, t, &x, &y);
                const Walk wk = walk(x, y);
                const WorldCell* c = cell(x, y);
                const bool adj_open =
                    walk(x - 1, y) == Walk::Open || walk(x + 1, y) == Walk::Open ||
                    walk(x, y - 1) == Walk::Open || walk(x, y + 1) == Walk::Open;
                const bool open_curb =
                    wk == Walk::Blocked && adj_open && c && c->entry[ground_] != 0 &&
                    open_tile_count[c->entry[ground_] & 0x3FFu] >= 8 &&
                    !c->entry[0] && !c->entry[1] && !c->entry[2];
                blocked += (wk == Walk::Blocked && !open_curb) ? 1 : 0;
                open += (wk == Walk::Open || open_curb) ? 1 : 0;
            }
            if (band == 0) edge_open = open;
            // Stop before interior walkable passages (stairs, roads) that do
            // not open onto the outer edge itself, so edge fill never clones
            // them outward.
            if (2 * blocked < len || (band > 0 && open > edge_open + 2)) break;
        }
        // Repair a 1-tile omission on the invisible outermost line of a solid
        // blocked border where a uniform perpendicular wall/feature runs straight
        // into the edge (k=1..3 identical non-floor tiles) while k=0 was left as
        // plain ground; otherwise edge fill repeats the 1-tile gap outward.
        if (band >= 4 && depth >= 4) {
            for (int t = 0; t < len; ++t) {
                int x0 = 0, y0 = 0, x1 = 0, y1 = 0, x2 = 0, y2 = 0, x3 = 0, y3 = 0;
                line_cell(edge, 0, t, &x0, &y0);
                line_cell(edge, 1, t, &x1, &y1);
                line_cell(edge, 2, t, &x2, &y2);
                line_cell(edge, 3, t, &x3, &y3);
                if (walk(x0, y0) != Walk::Blocked || walk(x1, y1) != Walk::Blocked ||
                    walk(x2, y2) != Walk::Blocked || walk(x3, y3) != Walk::Blocked) {
                    continue;
                }
                const WorldCell* c0 = cell(x0, y0);
                const WorldCell* c1 = cell(x1, y1);
                const WorldCell* c2 = cell(x2, y2);
                const WorldCell* c3 = cell(x3, y3);
                if (!c0 || !c1 || !c2 || !c3 || !c1->entry[ground_]) continue;
                if (c1->entry != c2->entry || c2->entry != c3->entry) continue;
                if (c0->entry == c1->entry) continue;
                if (open_tile_count[c1->entry[ground_] & 0x3FFu] != 0) continue;
                const std::uint16_t g0 = c0->entry[ground_];
                if (!g0 || open_tile_count[g0 & 0x3FFu] < 8) continue;
                bool any_over = false;
                for (int bg = 0; bg < 4; ++bg) {
                    if (bg != ground_ && c0->entry[bg] != 0) any_over = true;
                }
                if (any_over) continue;
                cell_mut(x0, y0).entry = c1->entry;
            }
        }
        if (band > 2 && band < depth) {
            // Trim a 1-line curb/transition row immediately bordering the open
            // interior (e.g. a blocked highway curb beside the road) when its
            // ground art differs from the outer border line, so edge fill never
            // repeats interior road stripes outward.
            std::array<bool, 1024> outer_tiles{};
            for (int t = 0; t < len; ++t) {
                int ox = 0, oy = 0;
                line_cell(edge, 0, t, &ox, &oy);
                const WorldCell* oc = cell(ox, oy);
                if (oc && oc->entry[ground_]) outer_tiles[oc->entry[ground_] & 0x3FFu] = true;
            }
            int curb_cells = 0;
            for (int t = 0; t < len; ++t) {
                int cx = 0, cy = 0, nx = 0, ny = 0;
                line_cell(edge, band - 1, t, &cx, &cy);
                line_cell(edge, band, t, &nx, &ny);
                if (walk(nx, ny) != Walk::Open) continue;
                const WorldCell* cc = cell(cx, cy);
                if (cc && cc->entry[ground_] && !outer_tiles[cc->entry[ground_] & 0x3FFu]) {
                    ++curb_cells;
                }
            }
            if (curb_cells > 2) --band;
        }
        bands[static_cast<std::size_t>(edge)] = band;
        // Opaque layers share one repeat period so canopies stay locked to trunks;
        // blended water solves its own period so coprime waves tile cleanly.
        const int p_hi = std::clamp(band, 2, std::max(2, depth - kSeamLines));
        const int p_lo = std::max(2, p_hi / 2);
        int opaque_p = p_hi, opaque_score = -1;
        for (int p = p_hi; p >= p_lo; --p) {
            int score = 0;
            for (int k = 0; k < kSeamLines && p + k < depth; ++k) {
                for (int t = 0; t < len; ++t) {
                    int ax = 0, ay = 0, bx = 0, by = 0;
                    line_cell(edge, k, t, &ax, &ay);
                    line_cell(edge, p + k, t, &bx, &by);
                    const WorldCell* a = cell(ax, ay);
                    const WorldCell* b = cell(bx, by);
                    if (!a || !b || walk(ax, ay) != walk(bx, by)) continue;
                    bool same = true;
                    for (int bg = 0; bg < 4; ++bg) {
                        if (!world_layer_[bg] || (light_layer_[bg] && ground_light_layer(bg))) continue;
                        if (a->entry[bg] != b->entry[bg]) {
                            same = false;
                            break;
                        }
                    }
                    if (same) ++score;
                }
            }
            if (score > opaque_score) {
                opaque_score = score;
                opaque_p = p;
            }
        }
        if (4 * opaque_score < kSeamLines * len) opaque_p = 1;
        opaque_p = std::min(opaque_p, depth);

        const int max_p = std::min(kMaxPeriod, std::max(1, depth - kSeamLines));
        for (int bg = 0; bg < 4; ++bg) {
            if (!world_layer_[bg]) {
                fill_layer_period_[static_cast<std::size_t>(edge)][static_cast<std::size_t>(bg)] = 1;
                continue;
            }
            if (!(light_layer_[bg] && ground_light_layer(bg)) || max_p < 2) {
                fill_layer_period_[static_cast<std::size_t>(edge)][static_cast<std::size_t>(bg)] = opaque_p;
                continue;
            }
            int best_p = 1;
            double best_ratio = 0.0;
            bool best_in_band = false;
            const int min_scored = std::max(4, (kSeamLines * len) / 8);
            for (int p = 2; p <= max_p; ++p) {
                int matches = 0, scored = 0, nonzero = 0;
                for (int k = 0; k < kSeamLines && p + k < depth; ++k) {
                    for (int t = 0; t < len; ++t) {
                        int ax = 0, ay = 0, bx = 0, by = 0;
                        line_cell(edge, k, t, &ax, &ay);
                        line_cell(edge, p + k, t, &bx, &by);
                        if (walk(ax, ay) != Walk::Blocked || walk(bx, by) != Walk::Blocked) {
                            continue;
                        }
                        const WorldCell* a = cell(ax, ay);
                        const WorldCell* b = cell(bx, by);
                        if (!a || !b) continue;
                        ++scored;
                        if (a->entry[bg] != 0 || b->entry[bg] != 0) ++nonzero;
                        if (a->entry[bg] == b->entry[bg]) ++matches;
                    }
                }
                if (scored < min_scored || nonzero == 0) continue;
                const double ratio = static_cast<double>(matches) / static_cast<double>(scored);
                const bool in_band = p <= band;
                if (in_band ? (ratio < 0.25) : (ratio < 0.75)) continue;
                const bool better =
                    (best_p == 1) ||
                    (ratio > best_ratio + 0.02) ||
                    (std::fabs(ratio - best_ratio) <= 0.02 && in_band && !best_in_band);
                if (better) {
                    best_p = p;
                    best_ratio = ratio;
                    best_in_band = in_band;
                }
            }
            fill_layer_period_[static_cast<std::size_t>(edge)][static_cast<std::size_t>(bg)] =
                std::min(best_p, depth);
        }
        fill_period_[static_cast<std::size_t>(edge)] = opaque_p;
        fill_depth_[static_cast<std::size_t>(edge)] =
            std::clamp(kEdgeFillReach - band, std::min(kEdgeFillMin, margin), margin);
    }
    fill_x0_ = map_x0_ - fill_depth_[2];
    fill_y0_ = map_y0_ - fill_depth_[0];
    fill_x1_ = map_x1_ + fill_depth_[3];
    fill_y1_ = map_y1_ + fill_depth_[1];

    fill_on_ = true;
    int laid = 0;
    for (int wy = fill_y0_; wy < fill_y1_; ++wy) {
        for (int wx = fill_x0_; wx < fill_x1_; ++wx) {
            if (wx >= map_x0_ && wy >= map_y0_ && wx < map_x1_ && wy < map_y1_) continue;
            int check_x = wx, check_y = wy;
            if (!fill_source(&check_x, &check_y)) continue;
            std::array<std::uint16_t, 4> entry{};
            for (int bg = 0; bg < 4; ++bg) {
                if (!world_layer_[bg]) continue;
                const int pn = fill_layer_period_[0][static_cast<std::size_t>(bg)];
                const int ps = fill_layer_period_[1][static_cast<std::size_t>(bg)];
                const int pw = fill_layer_period_[2][static_cast<std::size_t>(bg)];
                const int pe = fill_layer_period_[3][static_cast<std::size_t>(bg)];
                int sx = wx, sy = wy;
                if (sy < map_y0_) {
                    sy = map_y0_ + floor_mod(sy - map_y0_, pn);
                } else if (sy >= map_y1_) {
                    sy = map_y1_ - ps + floor_mod(sy - map_y1_, ps);
                }
                if (sx < map_x0_) {
                    sx = map_x0_ + floor_mod(sx - map_x0_, pw);
                } else if (sx >= map_x1_) {
                    sx = map_x1_ - pe + floor_mod(sx - map_x1_, pe);
                }
                // When a repeating period reaches slightly past a curved coast
                // onto a walkable cell, step along the perpendicular period to
                // sample the matching blocked water/border tile instead of shore.
                if (walk(sx, sy) != Walk::Blocked) {
                    const bool ew_side = wx < map_x0_ || wx >= map_x1_;
                    const int perp = ew_side ? std::max(pn, ps) : std::max(pw, pe);
                    bool found = false;
                    if (perp >= 2) {
                        for (int step = 1; step <= 4 && !found; ++step) {
                            for (const int sign : {-1, 1}) {
                                const int nx = ew_side ? sx : sx + sign * step * perp;
                                const int ny = ew_side ? sy + sign * step * perp : sy;
                                if (nx >= map_x0_ && nx < map_x1_ && ny >= map_y0_ &&
                                    ny < map_y1_ && walk(nx, ny) == Walk::Blocked) {
                                    sx = nx;
                                    sy = ny;
                                    found = true;
                                    break;
                                }
                            }
                        }
                    }
                    if (!found) {
                        sx = std::clamp(wx, map_x0_, map_x1_ - 1);
                        sy = std::clamp(wy, map_y0_, map_y1_ - 1);
                    }
                }
                const WorldCell* src = cell(sx, sy);
                if (src) entry[bg] = src->entry[bg];
            }
            WorldCell& c = cell_mut(wx, wy);
            c.entry = entry;
            c.known = true;
            c.filler = true;
            ++laid;
        }
    }
    if (env::flag("LOG2V_DEBUG_FILL")) {
        std::fprintf(stderr, "[fill] area (%d,%d) map x %d..%d y %d..%d, N%d S%d W%d E%d deep: bands N%d S%d W%d E%d, "
                     "periods N%d S%d W%d E%d, %zu stitched holes, %d cells\n",
                     area.region, area.sub, map_x0_, map_x1_ - 1, map_y0_, map_y1_ - 1, fill_depth_[0],
                     fill_depth_[1], fill_depth_[2], fill_depth_[3], bands[0],
                     bands[1], bands[2], bands[3], fill_period_[0], fill_period_[1], fill_period_[2],
                     fill_period_[3], fill_holes_.size(), laid);
    }
    return true;
}

bool WorldMap::save(const std::string& path) const {
    std::FILE* f = open_file(path, "wb");
    if (!f) return false;
    bool ok = std::fwrite(kWorldMagic, 1, 4, f) == 4 && put(f, kWorldVersion) &&
              put(f, valid_) && put(f, prev_field_) && put(f, ground_) && put(f, world_layer_) &&
              put(f, raw_x_) && put(f, raw_y_) && put(f, offset_x_) && put(f, offset_y_) &&
              put(f, offset_known_) && put(f, offset_changes_) && put(f, camera_x_) &&
              put(f, camera_y_) && put(f, revision_) && put(f, area_) &&
              put(f, dominant_ground_) && put(f, static_cast<std::uint64_t>(chunks_.size()));
    for (const auto& [k, chunk] : chunks_) {
        ok = ok && put(f, k) && put(f, chunk);
    }
    std::fclose(f);
    return ok;
}

bool WorldMap::load(const std::string& path, bool fresh_chunks) {
    std::FILE* f = open_file(path, "rb");
    if (!f) return false;
    char magic[4] = {};
    std::uint32_t version = 0;
    std::uint64_t count = 0;
    bool ok = std::fread(magic, 1, 4, f) == 4 && std::equal(magic, magic + 4, kWorldMagic) &&
              get(f, &version) && version == kWorldVersion && get(f, &valid_) &&
              get(f, &prev_field_) && get(f, &ground_) && get(f, &world_layer_) &&
              get(f, &raw_x_) && get(f, &raw_y_) && get(f, &offset_x_) && get(f, &offset_y_) &&
              get(f, &offset_known_) && get(f, &offset_changes_) && get(f, &camera_x_) &&
              get(f, &camera_y_) && get(f, &revision_) && get(f, &area_) &&
              get(f, &dominant_ground_) && get(f, &count);
    chunks_.clear();
    if (!fresh_chunks) {
        for (std::uint64_t i = 0; ok && i < count; ++i) {
            std::int64_t k = 0;
            Chunk chunk;
            ok = get(f, &k) && get(f, &chunk);
            if (ok) chunks_[k] = chunk;
        }
    }
    std::fclose(f);
    // The edge fill is laid again for this build once the area is known.
    for (auto& [k, chunk] : chunks_) {
        for (WorldCell& c : chunk.cells) {
            if (c.filler) c = WorldCell{};
        }
    }
    map_on_ = false;
    fill_on_ = false;
    fill_key_ = 0;
    void_framed_ = false;
    beyond_.clear();
    seen_fmap_ = came_from_ = 0;
    walk_valid_ = false;  // read again from the game on the next frame
    ring_x_ = floor_mod(raw_x_ - camera_x_, 512);
    ring_y_ = floor_mod(raw_y_ - camera_y_, 512);
    area_resources_.fill(0);
    if (!ok) {
        reset();
    } else if (fresh_chunks) {
        // Discard saved camera, ground, and offsets too: without tiles they can
        // pin a parallax backdrop as ground or sit off the ROM chunk grid,
        // preventing full-ROM-map fill on load.
        reset();
    }
    return ok;
}

}  // namespace log2v
