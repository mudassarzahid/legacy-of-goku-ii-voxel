// WorldMap::update(): what one frame of the game adds to the world.
#include <algorithm>
#include <climits>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <unordered_map>

#include "core/Env.h"
#include "core/StageClock.h"
#include "scene/TileMath.h"
#include "scene/WorldMap.h"

namespace log2v {
namespace {

// A jump this large in one frame is a teleport or an area load, not scrolling.
constexpr int kTeleportPixels = 64;
// The ring buffer is valid for 32x32 tiles around the view centre.
constexpr int kWindowHalf = kMapTiles / 2;

}  // namespace

// What the steps of one update share.
struct WorldMap::Frame {
    const Scene& scene;
    const WorldMap* ahead;             // this map, prepared before he entered it
    const AreaSpec* on_map = nullptr;  // null: a map the cartridge does not name
    std::array<int, 4> off_x{}, off_y{};  // of each layer against the ground, px
    int ctx = 0, cty = 0;                 // the middle of the screen, world tiles
    bool resumed = false;                 // back from something else than the field
    bool new_area = false;
    bool torn = false;  // the ring buffer shows something else than the map it belongs to
    bool changed = false;
    std::unordered_map<std::uint16_t, int> ground_counts;
    bool has_chunk_layer = false;

    explicit Frame(const Scene& s, const WorldMap* prepared) : scene(s), ahead(prepared) {
        has_chunk_layer = s.memory.found && std::ranges::any_of(s.memory.layers, [](const FieldLayer& l) { return l.valid; });
    }
    const FieldLayer* rom_layer(int bg) const {
        const FieldLayer& l = scene.memory.layers[static_cast<std::size_t>(bg)];
        return scene.memory.found && l.valid && l.map_cols > 0 ? &l : nullptr;
    }
    bool rom_parallax(int bg) const { return rom_layer(bg) && rom_layer(bg)->parallax; }
    bool rom_world(int bg) const { return rom_layer(bg) && !rom_layer(bg)->parallax; }
    // Rain, falling leaves, drifting clouds, mist: scrolling layers the field engine has no object for while
    // it has one for the terrain's. Known on the first frame, before anything has moved.
    bool non_chunked_overlay(int bg) const {
        return has_chunk_layer && !scene.memory.layers[static_cast<std::size_t>(bg)].valid;
    }
};

// Where the field engine's chunks lie: 64x64 tiles per layer round the camera.
struct WorldMap::ChunkWindow {
    std::array<int, 4> dx{}, dy{};  // world tile - layer-map tile
    int x_lo = INT_MIN, x_hi = INT_MAX, y_lo = INT_MIN, y_hi = INT_MAX;  // what every world layer covers
    bool usable = false;
};

void WorldMap::update(const Scene& scene, const WorldMap* ahead) {
    if (!scene.field) {
        prev_field_ = false;
        return;
    }
    StageClock stages("world", 1.0);
    Frame f(scene, ahead);
    identify_map(f);
    if (!choose_ground(f)) return;
    stages.mark("identify");
    place_camera(f);
    read_offsets(f);
    notice_new_area(f);
    if (f.new_area) enter_area(f);
    else if (!f.on_map) improve_ground(f);
    classify_layers(f);
    latch_over_layers(f);
    stages.mark("place");
    copy_ring(f);
    // LOG2V_NO_CHUNKS=1 goes by VRAM alone (to compare).
    static const bool no_chunks = env::flag("LOG2V_NO_CHUNKS");
    if (scene.memory.found && !no_chunks) {
        const ChunkWindow window = chunk_window(f);
        if (window.usable && !copy_rom_map(f, window)) copy_chunks(f, window);
    }
    stages.mark("cells");
    read_walk_map(f);
    stages.mark("walk");
    if (update_edge_fill()) ++revision_;
    stages.mark("edges");
    if (f.changed) {
        ++revision_;
        // Of a map known whole it is the whole map's.
        if (!rom_map_filled_) set_dominant_ground(f.ground_counts);
    }
}

void WorldMap::identify_map(Frame& f) {
    // Which map this is, and where on it the camera stands, the game keeps in
    // its work RAM. What the layers show says neither where the map has nothing
    // on screen (over Kami's Lookout only the clouds slide by).
    f.on_map = f.scene.memory.found && rom_areas_.init(f.scene.memory.rom, f.scene.memory.rom_size)
                                 ? rom_areas_.identify(f.scene.memory) : nullptr;
    if (f.ahead && (!f.on_map || f.ahead->rom_fmap_ != f.on_map->fmap_addr || f.ahead->came_from_ != rom_fmap_)) f.ahead = nullptr;
    if (f.ahead) rom_grounds_.try_emplace(f.on_map->fmap_addr, f.ahead->ground_);
    if (f.on_map && !f.scene.layers[static_cast<std::size_t>(rom_ground(*f.on_map))].enabled) f.on_map = nullptr;
}

// Fallback ground picker when the ROM area is unknown: chooses the densest
// opaque 1:1 under-walker layer (priority >= 2), avoiding blended light,
// parallax backdrops, and dense over-walker void masks in small rooms.
int WorldMap::densest_layer(const Frame& f) const {
    int best = -1, best_filled = 0;
    for (int pass = 0; pass < 3; ++pass) {
        for (int bg = 0; bg < 4; ++bg) {
            const BgLayer& l = f.scene.layers[bg];
            if (pass < 2 && (l.blended || f.rom_parallax(bg) || f.non_chunked_overlay(bg))) continue;
            if (pass == 0 && l.priority < 2) continue;
            if (l.filled > best_filled ||
                (l.filled == best_filled && best >= 0 &&
                 l.priority > f.scene.layers[best].priority)) {
                best_filled = l.filled;
                best = bg;
            }
        }
        if (best >= 0) break;
    }
    return best;
}

// False while nothing is drawn yet.
bool WorldMap::choose_ground(Frame& f) {
    if (f.on_map) {
        const int ground = rom_ground(*f.on_map);
        if (valid_ && ground != ground_) {
            clear_cache();
            reset_layers();
        }
        ground_ = ground;
    } else if (!valid_ || f.scene.layers[ground_].filled == 0) {
        const int d = densest_layer(f);
        if (d < 0) {
            prev_field_ = false;
            return false;  // nothing drawn yet (fade-in)
        }
        if (valid_ && d != ground_) {
            clear_cache();
            reset_layers();
        }
        ground_ = d;
    }
    return true;
}

void WorldMap::place_camera(Frame& f) {
    // Only the ground is unwrapped. Other layers matter through their offset
    // from it, which is only defined modulo the 9-bit register (and only used
    // modulo the 256 px map), so it is taken from the raw values.
    const int rx = f.scene.layers[ground_].scroll_x & 0x1FF;
    const int ry = f.scene.layers[ground_].scroll_y & 0x1FF;
    f.resumed = valid_ && !prev_field_;
    if (f.on_map && floor_mod(rx - f.scene.memory.walk_x, 8) == 0 && floor_mod(ry - f.scene.memory.walk_y, 8) == 0) {
        // Placed afresh where the map changed, or was not placed on its walk map before.
        f.new_area = !valid_ || f.on_map->fmap_addr != rom_fmap_ || (walk_valid_ && (walk_dx_ != 0 || walk_dy_ != 0));
        camera_x_ = f.scene.memory.walk_x;
        camera_y_ = f.scene.memory.walk_y;
        ring_x_ = floor_mod(rx - camera_x_, 512);
        ring_y_ = floor_mod(ry - camera_y_, 512);
    } else if (prev_field_ && valid_) {
        const int dx = wrap_delta(rx, raw_x_, 512);
        const int dy = wrap_delta(ry, raw_y_, 512);
        if (std::abs(dx) > kTeleportPixels || std::abs(dy) > kTeleportPixels) {
            f.new_area = true;
            camera_x_ = rx;
            camera_y_ = ry;
        } else {
            camera_x_ += dx;
            camera_y_ += dy;
        }
    } else if (valid_) {
        // Back in the field after a menu or a transition: take the 512 px
        // copy nearest to where we were, so a paused game resumes in place.
        // A different area fails the consistency check below and resets.
        const int from_x = rx - ring_x_, from_y = ry - ring_y_;
        camera_x_ = from_x + 512 * static_cast<int>(std::lround(static_cast<double>(camera_x_ - from_x) / 512.0));
        camera_y_ = from_y + 512 * static_cast<int>(std::lround(static_cast<double>(camera_y_ - from_y) / 512.0));
    } else {
        camera_x_ = rx;
        camera_y_ = ry;
        f.new_area = true;
    }
    if (f.on_map) rom_fmap_ = f.on_map->fmap_addr;
    raw_x_ = rx;
    raw_y_ = ry;
    valid_ = true;
    prev_field_ = true;
}

void WorldMap::read_offsets(Frame& f) {
    const int rx = f.scene.layers[ground_].scroll_x & 0x1FF, ry = f.scene.layers[ground_].scroll_y & 0x1FF;
    for (int bg = 0; bg < 4; ++bg) {
        f.off_x[bg] = wrap_delta(f.scene.layers[bg].scroll_x & 0x1FF, rx, 512);
        f.off_y[bg] = wrap_delta(f.scene.layers[bg].scroll_y & 0x1FF, ry, 512);
    }
    offset_x_[ground_] = offset_y_[ground_] = 0;
    f.ctx = floor_div(camera_x_ + kScreenWidth / 2, 8);
    f.cty = floor_div(camera_y_ + kScreenHeight / 2, 8);
}

// The entry of world tile (wx, wy) in the PPU's map of layer bg. Offsets are whole tiles on
// every field measured; a sub-tile offset would be rounded here.
std::uint16_t WorldMap::ring_entry(const Scene& scene, int bg, int wx, int wy) const {
    const int tx = floor_mod(wx + floor_div(offset_x_[bg] + ring_x_ + 4, 8), kMapTiles);
    const int ty = floor_mod(wy + floor_div(offset_y_[bg] + ring_y_ + 4, 8), kMapTiles);
    return scene.layers[bg].entries[ty * kMapTiles + tx];
}

// Whether the window still matches what is cached.
void WorldMap::notice_new_area(Frame& f) {
    // Each area's ROM layer resource pointers are fixed for its lifetime, so a
    // resource change is an immediate area switch even when the new area's
    // wrapped camera does not overlap the old chunks.
    if (!f.new_area && !f.on_map && f.scene.memory.found) {
        for (int bg = 0; bg < 4; ++bg) {
            const FieldLayer& fl = f.scene.memory.layers[static_cast<std::size_t>(bg)];
            if (fl.valid && fl.map_cols > 0 && fl.resource != 0 &&
                area_resources_[bg] != 0 && area_resources_[bg] != fl.resource) {
                f.new_area = true;
                break;
            }
        }
    }
    if (!f.new_area) {
        int overlap = 0, mismatch = 0;
        for (int wy = f.cty - kWindowHalf; wy < f.cty + kWindowHalf; ++wy) {
            for (int wx = f.ctx - kWindowHalf; wx < f.ctx + kWindowHalf; ++wx) {
                const WorldCell* c = cell(wx, wy);
                // Edge-fill cells replace the ring buffer's stale rows past
                // the map edge; comparing them against VRAM would
                // flag a new area on every frame on small maps.
                if (!c || c->filler) continue;
                ++overlap;
                if (c->entry[ground_] != ring_entry(f.scene, ground_, wx, wy)) ++mismatch;
            }
        }
        // Returning from a menu lands back on the already-cached window
        // (overlap ~1024); landing outside all cached chunks after leaving the
        // field (e.g. a fade transition) is a new area.
        const bool other = overlap >= 32 && mismatch * 5 > overlap;
        if (f.on_map) {
            f.torn = other;
        } else {
            f.new_area = other || (f.resumed && overlap < 32);
        }
    }
}

void WorldMap::enter_area(Frame& f) {
    clear_cache();
    reset_layers();
    const int d = f.on_map ? ground_ : densest_layer(f);
    if (d >= 0 && d != ground_) {
        ground_ = d;
        camera_x_ = raw_x_ = f.scene.layers[ground_].scroll_x & 0x1FF;
        camera_y_ = raw_y_ = f.scene.layers[ground_].scroll_y & 0x1FF;
        read_offsets(f);
    }
    place_on_map(f.scene);
    read_offsets(f);
}

// Switch ground_ if it is stuck on a sparse, blended, parallax, or over-walker
// layer while a deeper 1:1 world layer covers the floor; shift cached chunks
// when the replacement layer already has a whole-tile offset.
void WorldMap::improve_ground(Frame& f) {
    const bool ground_is_bad = f.scene.layers[ground_].blended || f.rom_parallax(ground_) ||
                               f.non_chunked_overlay(ground_) ||
                               f.scene.layers[ground_].priority < 2;
    int better = -1;
    int better_filled = ground_is_bad ? 0 : f.scene.layers[ground_].filled * 2;
    for (int bg = 0; bg < 4; ++bg) {
        if (bg == ground_) continue;
        const BgLayer& l = f.scene.layers[bg];
        if (!l.enabled || l.blended || f.rom_parallax(bg) || f.non_chunked_overlay(bg) ||
            l.filled <= better_filled) {
            continue;
        }
        if (ground_is_bad) {
            if (l.priority < 2) continue;
        } else {
            if (l.filled < 512 || l.priority < f.scene.layers[ground_].priority) continue;
            if (offset_known_[bg] && !world_layer_[bg] && !f.rom_world(bg)) continue;
        }
        better = bg;
        better_filled = l.filled;
    }
    if (better < 0) return;
    const int dx = offset_known_[better] ? offset_x_[better] : f.off_x[better];
    const int dy = offset_known_[better] ? offset_y_[better] : f.off_y[better];
    const bool whole_tiles = offset_known_[better] && world_layer_[better] && floor_mod(dx, 8) == 0 && floor_mod(dy, 8) == 0;
    ground_ = better;
    if (whole_tiles) {
        if (dx != 0 || dy != 0) shift_cells(dx / 8, dy / 8);
        over_latched_ = false;
        rom_map_filled_ = false;
        ++area_;
        ++revision_;
    } else {
        clear_cache();
        reset_layers();
    }
    raw_x_ = f.scene.layers[ground_].scroll_x & 0x1FF;
    raw_y_ = f.scene.layers[ground_].scroll_y & 0x1FF;
    if (!whole_tiles) place_on_map(f.scene);
    read_offsets(f);
}

void WorldMap::shift_cells(int dx_t, int dy_t) {
    std::unordered_map<std::int64_t, Chunk> shifted;
    shifted.reserve(chunks_.size());
    for (const auto& [k, ch] : chunks_) {
        const int cx = static_cast<int>(static_cast<std::int32_t>(k >> 32));
        const int cy = static_cast<int>(static_cast<std::int32_t>(k & 0xFFFFFFFFLL));
        for (int ly = 0; ly < kChunkTiles; ++ly) {
            for (int lx = 0; lx < kChunkTiles; ++lx) {
                const WorldCell& src = ch.cells[ly * kChunkTiles + lx];
                if (!src.known) continue;
                const int nwx = cx * kChunkTiles + lx + dx_t;
                const int nwy = cy * kChunkTiles + ly + dy_t;
                Chunk& dst =
                    shifted[key(floor_div(nwx, kChunkTiles), floor_div(nwy, kChunkTiles))];
                dst.cells[floor_mod(nwy, kChunkTiles) * kChunkTiles +
                          floor_mod(nwx, kChunkTiles)] = src;
            }
        }
    }
    chunks_.swap(shifted);
    camera_x_ += dx_t * 8;
    camera_y_ += dy_t * 8;
    for (int bg = 0; bg < 4; ++bg) {
        if (offset_known_[bg]) {
            offset_x_[bg] = wrap_delta(offset_x_[bg] - dx_t * 8, 0, 512);
            offset_y_[bg] = wrap_delta(offset_y_[bg] - dy_t * 8, 0, 512);
        }
    }
}

void WorldMap::classify_layers(Frame& f) {
    world_layer_[ground_] = true;
    offset_known_[ground_] = true;
    for (int bg = 0; bg < 4; ++bg) {
        const BgLayer& layer = f.scene.layers[bg];
        // A layer with a 1:1 ROM map descriptor is part of the area even when
        // its tiles scroll off the 240x160 GBA viewport (filled == 0).
        if (bg == ground_ || !layer.enabled || (layer.filled == 0 && !f.rom_world(bg))) continue;
        if (offset_known_[bg] && !world_layer_[bg] && f.rom_world(bg) &&
            f.off_x[bg] == offset_x_[bg] && f.off_y[bg] == offset_y_[bg]) {
            // A layer whose ROM descriptor has 1:1 scroll rate and whose offset
            // matches is terrain, not parallax (stale flag from a saved cache).
            offset_known_[bg] = false;
            offset_changes_[bg] = 0;
            forget_cells(f.on_map != nullptr);
        }
        if (!offset_known_[bg]) {
            offset_known_[bg] = true;
            offset_x_[bg] = f.off_x[bg];
            offset_y_[bg] = f.off_y[bg];
            // Non-1:1 ROM layers are parallax backdrops; rate-0 blended overlays
            // (for example bedroom BG0 light) stay world layers unless behind the floor.
            const auto& floor = f.scene.layers[ground_];
            const bool behind = layer.priority > floor.priority ||
                                (layer.priority == floor.priority && bg > ground_);
            world_layer_[bg] = !(f.non_chunked_overlay(bg) || ((!layer.blended || behind) && f.rom_parallax(bg)));
            if (!world_layer_[bg]) offset_changes_[bg] = 3;
        } else if (f.off_x[bg] != offset_x_[bg] || f.off_y[bg] != offset_y_[bg]) {
            // A layer that keeps sliding against ground is parallax (sky, clouds,
            // rain). Once marked parallax it is excluded from the cache, so
            // subsequent slides must not clear the explored world.
            offset_x_[bg] = f.off_x[bg];
            offset_y_[bg] = f.off_y[bg];
            if (!world_layer_[bg]) continue;
            if (++offset_changes_[bg] >= 3) {
                world_layer_[bg] = false;
                std::fprintf(stderr, "[world] bg%d slides against the ground: "
                             "treated as parallax for this area\n", bg);
            }
            forget_cells(f.on_map != nullptr);
        }
    }
    if (f.scene.memory.found) {
        for (int bg = 0; bg < 4; ++bg) {
            const FieldLayer& fl = f.scene.memory.layers[static_cast<std::size_t>(bg)];
            if (fl.valid && fl.map_cols > 0 && fl.resource != 0) {
                area_resources_[bg] = fl.resource;
            }
        }
    }
}

// Which layers are drawn over the walkers.
void WorldMap::latch_over_layers(Frame& f) {
    for (int bg = 0; bg < 4; ++bg) {
        bg_priority_[bg] = f.scene.layers[bg].priority;
        if (bg != ground_ && f.scene.layers[bg].blended && !light_layer_[bg]) {
            light_layer_[bg] = true;
            f.changed = true;
        }
    }
    // The walkers' OBJ priority: the deepest actor's (a sprite on top of
    // everything, an effect, does not make the layers under it over him).
    int walker_priority = -1;
    for (const Sprite& s : f.scene.sprites) {
        if (s.role == SpriteRole::Actor) walker_priority = std::max(walker_priority, s.priority);
    }
    if (walker_priority < 0) walker_priority = f.scene.layers[ground_].priority;
    std::array<bool, 4> over_now{};
    for (int bg = 0; bg < 4; ++bg) {
        over_now[bg] = bg != ground_ && world_layer_[bg] && !light_layer_[bg] &&
                       f.scene.layers[bg].priority < walker_priority;
    }
    // The set is latched per area and changes only once a new one held for
    // kOverStableFrames frames running.
    constexpr int kOverStableFrames = 30;
    if (!over_latched_) {
        over_latch_ = over_now;
        over_latched_ = true;
        over_stable_ = 0;
    } else if (over_now == over_latch_) {
        over_stable_ = 0;
    } else {
        over_stable_ = over_now == over_pending_ ? over_stable_ + 1 : 1;
        over_pending_ = over_now;
        if (over_stable_ >= kOverStableFrames) {
            over_latch_ = over_now;
            over_stable_ = 0;
        }
    }
    over_layer_ = over_latch_;
}

// The game keeps only what it shows up to date: after a jump of the camera the rest of the
// ring buffer is what was there before. Of a map known from the ROM no more is taken than that.
bool WorldMap::on_screen(int wx, int wy) const {
    return wx * 8 + 8 > camera_x_ && wx * 8 < camera_x_ + kScreenWidth && wy * 8 + 8 > camera_y_ &&
           wy * 8 < camera_y_ + kScreenHeight;
}

void WorldMap::copy_ring(Frame& f) {
    for (int wy = f.cty - kWindowHalf; wy < f.cty + kWindowHalf; ++wy) {
        for (int wx = f.ctx - kWindowHalf; wx < f.ctx + kWindowHalf; ++wx) {
            if (f.torn || off_rom_map(wx, wy) || (rom_map_filled_ && !on_screen(wx, wy))) continue;
            WorldCell& c = cell_mut(wx, wy);
            // The ring buffer's rows past the map's edge hold whatever the
            // game left there; the edge fill stands in them.
            if (c.filler) continue;
            for (int bg = 0; bg < 4; ++bg) {
                std::uint16_t e = world_layer_[bg] ? ring_entry(f.scene, bg, wx, wy) : 0;
                if (e == 0 && bg == poured_bg_) {
                    if (const auto it = poured_.find(key(wx, wy)); it != poured_.end()) e = it->second;
                }
                if (!c.known || c.entry[bg] != e) {
                    c.entry[bg] = e;
                    f.changed = true;
                }
            }
            if (!c.known) {
                c.known = true;
                f.changed = true;
            }
            if (c.entry[ground_] != 0) ++f.ground_counts[c.entry[ground_]];
        }
    }
}

// Each layer object holds the 2x2 chunks around the camera, the same entries the game copies to
// VRAM: four times what the ring buffer shows. A world tile is written only where every world
// layer's window covers it, so no cell is known with some of its layers missing.
WorldMap::ChunkWindow WorldMap::chunk_window(const Frame& f) const {
    const FieldMemory& m = f.scene.memory;
    ChunkWindow w;
    auto& [dx, dy, x_lo, x_hi, y_lo, y_hi, usable] = w;
    bool any = false;
    usable = true;
    for (int bg = 0; bg < 4 && usable; ++bg) {
        if (!world_layer_[bg]) continue;
        const FieldLayer& l = m.layers[static_cast<std::size_t>(bg)];
        // World px - layer-map px: whole tiles on every field measured.
        const int ox = camera_x_ - l.map_x, oy = camera_y_ - l.map_y;
        if (!l.valid || floor_mod(ox, 8) != 0 || floor_mod(oy, 8) != 0) {
            usable = false;
            break;
        }
        dx[bg] = ox / 8;
        dy[bg] = oy / 8;
        x_lo = std::max(x_lo, l.origin_x * kChunkTiles32 + dx[bg]);
        x_hi = std::min(x_hi, (l.origin_x + 2) * kChunkTiles32 + dx[bg]);
        y_lo = std::max(y_lo, l.origin_y * kChunkTiles32 + dy[bg]);
        y_hi = std::min(y_hi, (l.origin_y + 2) * kChunkTiles32 + dy[bg]);
        any = true;
    }
    usable = usable && any;
    return w;
}

// The whole map from the ROM, once per area and placement: each layer object names its resource,
// which holds every chunk of its map (gba/FieldChunks.h). Past a layer's map its entries are blank, as past the
// edge of VRAM's. False when it cannot be read.
bool WorldMap::copy_rom_map(Frame& f, const ChunkWindow& w) {
    static const bool no_rom_map = env::flag("LOG2V_NO_ROM_MAP");  // keeps to the game's window
    if (no_rom_map) return false;
    const FieldMemory& m = f.scene.memory;
    const auto& [dx, dy, x_lo, x_hi, y_lo, y_hi, usable] = w;
    bool rom_map = usable && m.rom != nullptr;
    std::array<std::int64_t, 12> rom_key{};
    std::array<std::array<const FieldChunk*, 256>, 4> rom_chunk{};
    int mx_lo = INT_MAX, mx_hi = INT_MIN, my_lo = INT_MAX, my_hi = INT_MIN;
    for (int bg = 0; bg < 4 && rom_map; ++bg) {
        if (!world_layer_[bg]) continue;
        const FieldLayer& l = m.layers[static_cast<std::size_t>(bg)];
        if (l.map_cols <= 0 || l.map_cols * l.map_rows > 256) {
            rom_map = false;
            break;
        }
        for (int i = 0; i < l.map_cols * l.map_rows && rom_map; ++i) {
            const std::uint32_t at = l.map_chunks[static_cast<std::size_t>(i)];
            if (!at) continue;
            rom_chunk[bg][static_cast<std::size_t>(i)] = rom_chunks_.get(m.rom, m.rom_size, at);
            rom_map = rom_chunk[bg][static_cast<std::size_t>(i)] != nullptr;
        }
        rom_key[static_cast<std::size_t>(bg * 3)] = l.resource;
        rom_key[static_cast<std::size_t>(bg * 3 + 1)] = dx[bg];
        rom_key[static_cast<std::size_t>(bg * 3 + 2)] = dy[bg];
        mx_lo = std::min(mx_lo, dx[bg]);
        mx_hi = std::max(mx_hi, dx[bg] + l.map_cols * kChunkTiles32);
        my_lo = std::min(my_lo, dy[bg]);
        my_hi = std::max(my_hi, dy[bg] + l.map_rows * kChunkTiles32);
    }
    if (rom_map && !rom_map_filled_ && f.ahead && f.new_area && f.on_map && f.ahead->rom_x0_ == mx_lo && f.ahead->rom_y0_ == my_lo &&
        f.ahead->rom_x1_ == mx_hi && f.ahead->rom_y1_ == my_hi) {
        take_map(*f.ahead);
        pour_dry_bed(rom_walk(m), dx[ground_], dy[ground_]);
        rom_map_key_ = rom_key;
        f.changed = true;
    }
    if (rom_map && !(rom_map_filled_ && rom_key == rom_map_key_)) {
        auto rom_entry = [&](int bg, int wx, int wy) -> std::uint16_t {
            const FieldLayer& l = m.layers[static_cast<std::size_t>(bg)];
            const int mx = wx - dx[bg], my = wy - dy[bg];
            if (mx < 0 || my < 0 || mx >= l.map_cols * kChunkTiles32 || my >= l.map_rows * kChunkTiles32) return 0;
            const FieldChunk* c = rom_chunk[bg][static_cast<std::size_t>(
                (my / kChunkTiles32) * l.map_cols + mx / kChunkTiles32)];
            return c ? (*c)[static_cast<std::size_t>((my % kChunkTiles32) * kChunkTiles32 + mx % kChunkTiles32)]
                     : 0;
        };
        // How the ROM agrees with what was copied from VRAM above. Where the game puts another map in
        // place of this one (the laboratory blown up), work RAM names it some frames before the ring
        // buffer holds it: what was copied is then the old map's.
        int same = 0, differ = 0;
        for (int wy = my_lo; wy < my_hi; ++wy) {
            for (int wx = mx_lo; wx < mx_hi; ++wx) {
                if (!on_screen(wx, wy)) continue;
                const std::uint16_t v = ring_entry(f.scene, ground_, wx, wy), r = rom_entry(ground_, wx, wy);
                if (v || r) (v == r ? same : differ)++;
            }
        }
        f.torn = f.torn || differ * 5 > same + differ;
        for (int wy = my_lo; wy < my_hi; ++wy) {
            for (int wx = mx_lo; wx < mx_hi; ++wx) {
                if (!f.torn && on_screen(wx, wy)) continue;
                WorldCell& c = cell_mut(wx, wy);
                for (int bg = 0; bg < 4; ++bg) {
                    const std::uint16_t e = world_layer_[bg] ? rom_entry(bg, wx, wy) : 0;
                    c.entry[bg] = e;
                }
                c.known = true;
                c.filler = false;
            }
        }
        rom_map_key_ = rom_key;
        rom_map_filled_ = true;
        rom_x0_ = mx_lo;
        rom_y0_ = my_lo;
        rom_x1_ = mx_hi;
        rom_y1_ = my_hi;
        // What the window above took from past the map was left there by the game.
        f.ground_counts.clear();
        for (auto& [k, chunk] : chunks_) {
            const int cx = static_cast<int>(k >> 32) * kChunkTiles;
            const int cy = static_cast<int>(static_cast<std::int32_t>(k & 0xFFFFFFFFLL)) * kChunkTiles;
            for (int i = 0; i < kChunkTiles * kChunkTiles; ++i) {
                WorldCell& c = chunk.cells[static_cast<std::size_t>(i)];
                if (off_rom_map(cx + i % kChunkTiles, cy + i / kChunkTiles)) c = WorldCell{};
                else if (c.known && !c.filler && c.entry[ground_] != 0) ++f.ground_counts[c.entry[ground_]];
            }
        }
        set_dominant_ground(f.ground_counts);
        pour_dry_bed(rom_walk(m), dx[ground_], dy[ground_]);
        f.changed = true;
        if (env::flag("LOG2V_DEBUG_CHUNKS")) {
            std::fprintf(stderr, "[chunks] whole map from ROM: world x %d..%d y %d..%d; on screen %d entries agree "
                         "with VRAM, %d differ\n", mx_lo, mx_hi - 1, my_lo, my_hi - 1, same, differ);
        }
    }
    return rom_map;
}

void WorldMap::copy_chunks(Frame& f, const ChunkWindow& w) {
    const FieldMemory& m = f.scene.memory;
    const auto& [dx, dy, x_lo, x_hi, y_lo, y_hi, usable] = w;
    if (x_lo >= x_hi || y_lo >= y_hi) return;
    auto chunk_entry = [&](int bg, int wx, int wy) -> std::uint16_t {
        const FieldLayer& l = m.layers[static_cast<std::size_t>(bg)];
        const int mx = wx - dx[bg], my = wy - dy[bg];
        const int slot = (floor_div(mx, kChunkTiles32) - l.origin_x) +
                         2 * (floor_div(my, kChunkTiles32) - l.origin_y);
        if (slot < 0 || slot > 3) return 0;
        return l.chunks[static_cast<std::size_t>(slot)][static_cast<std::size_t>(
            floor_mod(my, kChunkTiles32) * kChunkTiles32 + floor_mod(mx, kChunkTiles32))];
    };
    // LOG2V_DEBUG_CHUNKS: how the chunks agree with the VRAM window
    // on the cells both hold (the measurement this rests on).
    if (env::flag("LOG2V_DEBUG_CHUNKS")) {
        int same = 0, differ = 0;
        for (int wy = std::max(y_lo, f.cty - kWindowHalf); wy < std::min(y_hi, f.cty + kWindowHalf); ++wy) {
            for (int wx = std::max(x_lo, f.ctx - kWindowHalf); wx < std::min(x_hi, f.ctx + kWindowHalf); ++wx) {
                for (int bg = 0; bg < 4; ++bg) {
                    if (!world_layer_[bg]) continue;
                    const std::uint16_t v = ring_entry(f.scene, bg, wx, wy), c = chunk_entry(bg, wx, wy);
                    if (v == 0 && c == 0) continue;
                    (v == c ? same : differ)++;
                }
            }
        }
        std::fprintf(stderr, "[chunks] window x %d..%d y %d..%d: %d entries agree with VRAM, %d differ\n",
                     x_lo, x_hi - 1, y_lo, y_hi - 1, same, differ);
    }
    for (int wy = y_lo; wy < y_hi; ++wy) {
        for (int wx = x_lo; wx < x_hi; ++wx) {
            // The VRAM window was copied above; this only adds.
            if (wx >= f.ctx - kWindowHalf && wx < f.ctx + kWindowHalf && wy >= f.cty - kWindowHalf &&
                wy < f.cty + kWindowHalf) {
                continue;
            }
            WorldCell& c = cell_mut(wx, wy);
            if (c.filler) continue;
            for (int bg = 0; bg < 4; ++bg) {
                const std::uint16_t e = world_layer_[bg] ? chunk_entry(bg, wx, wy) : 0;
                if (!c.known || c.entry[bg] != e) {
                    c.entry[bg] = e;
                    f.changed = true;
                }
            }
            c.known = true;
        }
    }
}

// The game's walk map, in world tiles. Kept from the last frame it was found on: mid-transition
// frames have no consistent chunk window.
void WorldMap::read_walk_map(const Frame& f) {
    if (!f.scene.memory.found) return;
    const int dx = f.scene.memory.walk_x - camera_x_, dy = f.scene.memory.walk_y - camera_y_;
    if (dx % 8 == 0 && dy % 8 == 0) {
        const int wdx = dx / 8, wdy = dy / 8;
        if (!walk_valid_ || wdx != walk_dx_ || wdy != walk_dy_) {
            walk_valid_ = true;
            walk_dx_ = wdx;
            walk_dy_ = wdy;
            walk_ = still_walk(f.scene);
            ++revision_;  // meshes are stale; the window's tiles are not
        } else {
            // Rebuilt every frame: patrolling enemies clear and restore
            // their bits as they move, and an accumulated map would keep
            // every spot one ever freed.
            const std::array<std::uint8_t, kWalkBytes> now = still_walk(f.scene);
            if (now != walk_) {
                walk_ = now;
                ++revision_;
            }
        }
    }
}

}  // namespace log2v
