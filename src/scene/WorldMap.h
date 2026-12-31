// Sparse world-tile cache unifying the four 32x32 GBA BG ring buffers.
//
// Unwraps the ground layer's 9-bit scroll frame to frame (docs/game-format.md),
// places the other layers by their offset from it, and caches seen tiles plus
// full ROM chunks so the 3D camera can look beyond the 32x32 VRAM window.
// Resets automatically when the window stops agreeing with the cache (new area).
#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

#include "gba/Decode.h"
#include "gba/FieldAreas.h"
#include "gba/FieldChunks.h"

namespace log2v {

constexpr int kChunkTiles = 16;

// Whether the game lets a character stand on a world tile (its walk map,
// gba/FieldMemory.h). Unknown: the map was not found; callers then go by the
// art alone.
enum class Walk : std::uint8_t { Unknown, Open, Blocked };

struct WorldCell {
    std::array<std::uint16_t, 4> entry{};  // tilemap entry per BG layer, 0 = empty
    bool known = false;
    // Laid past the map's edge by the edge fill (a copy of the map's border
    // band), not art the game draws.
    bool filler = false;
};

class WorldMap {
public:
    void reset();

    // Feeds one decoded frame (call every emulated frame that is shown). `ahead`, a map
    // already read from the cartridge as whole_layers, saves reading it when he enters it.
    void update(const Scene& scene, const WorldMap* ahead = nullptr);

    bool valid() const { return valid_; }  // a field has been seen
    // World pixel shown at the screen's top-left (unwrapped ground scroll).
    int camera_x() const { return camera_x_; }
    int camera_y() const { return camera_y_; }
    int ground_layer() const { return ground_; }
    // Layers that belong to the world (ground or walls). Parallax layers,
    // whose offset from the ground drifts, are excluded.
    bool world_layer(int bg) const { return world_layer_[bg]; }
    // World layer alpha-blended via BLDCNT (for example bedroom BG0 light map):
    // light or shade rather than a solid surface. Sticky for the area.
    bool light_layer(int bg) const { return light_layer_[bg]; }
    int bg_priority(int bg) const { return bg_priority_[bg]; }
    // True when `bg` draws behind `ground_` by PPU priority (ties go to lower BG index).
    bool behind_ground(int bg) const {
        if (bg == ground_) return false;
        const int p = bg_priority_[bg], gp = bg_priority_[ground_];
        return p > gp || (p == gp && bg > ground_);
    }
    // Blended world layer at or behind ground priority (such as lake water on
    // BG2 at priority 3), as opposed to overhead light maps on BG0.
    bool ground_light_layer(int bg) const {
        return world_layer_[bg] && light_layer_[bg] && bg != ground_ &&
               bg_priority_[bg] >= bg_priority_[ground_];
    }
    // World layer drawn over actors (lower BGxCNT priority than actor OBJ priority 2):
    // tree crowns, roofs, and furniture tops; open cells under it remain ground.
    bool over_layer(int bg) const { return over_layer_[bg]; }
    // The game's walk map for the current area. It covers the whole area, not
    // only what has been seen; outside it everything is blocked.
    bool has_walk() const { return walk_valid_; }
    int walk_dx() const { return walk_dx_; }
    int walk_dy() const { return walk_dy_; }
    Walk walk(int wx, int wy) const {
        if (!walk_valid_) return Walk::Unknown;
        if (map_on_ && (wx < map_x0_ || wy < map_y0_ || wx >= map_x1_ || wy >= map_y1_) &&
            !fill_source(&wx, &wy)) {
            return Walk::Blocked;
        }
        const int cx = wx + walk_dx_, cy = wy + walk_dy_;
        if (cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return Walk::Blocked;
        const std::uint8_t byte = walk_[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))];
        return ((byte >> (cx & 7)) & 1u) != 0 ? Walk::Open : Walk::Blocked;
    }
    // Blast collision map (FieldMap +0x38): blasts fly three tiles up a rising
    // wall but not past a drop, distinguishing cliff direction. Unknown when unauthored.
    Walk blast(int wx, int wy) const {
        if (!blast_valid_ || !walk_valid_) return Walk::Unknown;
        const int cx = wx + walk_dx_, cy = wy + walk_dy_;
        if (cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return Walk::Blocked;
        const std::uint8_t byte = blast_[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))];
        return ((byte >> (cx & 7)) & 1u) != 0 ? Walk::Open : Walk::Blocked;
    }
    // Bumps whenever any cached cell changes; meshes key on it.
    std::uint64_t revision() const { return revision_; }
    // Bumps when the cache is reset (new area, teleport).
    std::uint64_t area() const { return area_; }
    // The ROM's own region / local area number of the field being shown
    // (gba/FieldAreas), as last identified; false before one was or where the
    // ROM's table does not hold it. `area()` is only a per-session counter.
    bool rom_area(int* region, int* sub) const {
        if (rom_region_ < 0) return false;
        *region = rom_region_;
        *sub = rom_sub_;
        return true;
    }

    // The world-tile box [x0, x1) x [y0, y1) the current area's whole map from
    // the ROM fills (FieldChunks), with the edge fill round it; false when the
    // area only streams through VRAM. Cells in it are known, save where a
    // stitched neighbour's map takes the place of the fill.
    bool rom_extent(int* x0, int* y0, int* x1, int* y1) const {
        if (!rom_map_filled_) return false;
        *x0 = rom_x0_;
        *y0 = rom_y0_;
        *x1 = rom_x1_;
        *y1 = rom_y1_;
        if (fill_on_) {
            *x0 = std::min(*x0, fill_x0_);
            *y0 = std::min(*y0, fill_y0_);
            *x1 = std::max(*x1, fill_x1_);
            *y1 = std::max(*y1, fill_y1_);
        }
        return true;
    }

    // Names all a terrain build of the cells [x0, x0+w) x [y0, y0+h) reads of the
    // world: equal where the same comes out of it. `revision()` goes up as well
    // where an enemy's footprint opens and closes the walk map.
    std::uint64_t content(int x0, int y0, int w, int h) const;

    // Orders and blends the layers as the ROM map draws them. The game changes
    // that while playing (behind a waterfall it brings the water before the
    // walker), which says nothing of the land. False: they were so already.
    bool use_rom_layers();

    // Whether only the live walk map lets the walker onto a cell; the area's own
    // in the ROM does not.
    bool opened_live(int wx, int wy) const {
        const int cx = wx + walk_dx_, cy = wy + walk_dy_;
        if (!rom_walk_ok_ || cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return false;
        const auto open = [&](const std::array<std::uint8_t, kWalkBytes>& map) {
            return ((map[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] >> (cx & 7)) & 1u) != 0;
        };
        return walk(wx, wy) == Walk::Open && !open(rom_walk_map_);
    }
    void block(int wx, int wy) {
        const int cx = wx + walk_dx_, cy = wy + walk_dy_;
        if (cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return;
        walk_[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] &= static_cast<std::uint8_t>(~(1u << (cx & 7)));
    }

    // The ROM map those cells come from (AreaSpec::fmap_addr), 0 without one.
    std::uint32_t rom_map() const { return rom_map_filled_ ? rom_fmap_ : 0; }

    // ---- edge fill ------------------------------------------------------------
    // Repeats each outdoor edge's border band outward (opt-in via LOG2V_EDGE_FILL=1),
    // leaving stitched neighbour footprints open. Rooms stay void-framed. Reach is
    // bounded to the default 45-deg view so zoom holds in via Renderer::edge_zoom_limit.
    static constexpr int kEdgeFillReach = 44;
    static constexpr int kEdgeFillMin = 12;
    void set_stitched_neighbors(bool on) { stitched_neighbors_ = on; }
    bool edge_filled() const { return fill_on_; }
    // The identified ROM map's outer border is mostly blank or opaque-black
    // void: a room or cave, never an outdoor map (classify_void_frame).
    bool void_framed() const { return void_framed_; }
    // The world-tile box of the map the game's camera shows (its walk map's
    // size, FieldMap +0x08), once the area is identified in the ROM as an
    // outdoor map (the fill's own test, with or without the fill laid).
    bool map_box(int* x0, int* y0, int* x1, int* y1) const {
        if (!map_on_) return false;
        *x0 = map_x0_;
        *y0 = map_y0_;
        *x1 = map_x1_;
        *y1 = map_y1_;
        return true;
    }
    // World-tile box covered by the map plus its edge fill (exclusive max).
    bool fill_box(int* x0, int* y0, int* x1, int* y1) const {
        if (!fill_on_) return false;
        *x0 = fill_x0_;
        *y0 = fill_y0_;
        *x1 = fill_x1_;
        *y1 = fill_y1_;
        return true;
    }
    // The map cell an edge-fill cell copies (moves (wx, wy) onto it); false
    // outside the fill or in a stitched neighbour's place.
    bool fill_source(int* wx, int* wy) const;

    // nullptr when the cell has never been inside a valid window.
    const WorldCell* cell(int wx, int wy) const;
    // A cell the edge fill laid past the map's edge.
    bool filler(int wx, int wy) const {
        const WorldCell* c = fill_on_ ? cell(wx, wy) : nullptr;
        return c && c->filler;
    }
    // A cell the voxel view draws something on while the fill is laid: known
    // art (the map or its fill) or a stitched neighbour map's place.
    bool covered(int wx, int wy) const {
        const WorldCell* c = cell(wx, wy);
        if (c && c->known) return true;
        for (const std::array<int, 4>& h : fill_holes_) {
            if (wx >= h[0] && wy >= h[1] && wx < h[2] && wy < h[3]) return true;
        }
        return false;
    }

    // Two-hop neighbour beyond the map walked in from, kept across seam handoff
    // (Renderer::Handoff) so visible maps stay in place and edge fill avoids them.
    struct BeyondMap {
        std::uint32_t fmap = 0;  // the map (AreaSpec::fmap_addr)
        std::uint32_t via = 0;   // the stitched neighbour it lies against
        int x0 = 0, y0 = 0;      // its top-left corner, world tiles
    };
    const std::vector<BeyondMap>& beyond_maps() const { return beyond_; }
    // The cartridge's area tables, if they have been read already: finding them takes 16 ms.
    void know_areas(const FieldAreaIndex& areas) { rom_areas_ = areas; }
    // Which way the exit leads whose trigger a box on the walk map (px) touches: 0 south, 1 north,
    // 2 west, 3 east, -1 for none.
    int exit_at(int x, int y, int w, int h) const;
    std::uint32_t came_from() const { return came_from_; }
    // The game's walk map as last read, on the cells the cartridge's leaves open as well.
    const std::array<std::uint8_t, kWalkBytes>& live_walk() const { return walk_; }

    // Most frequent ground entry in the current window (filler for the unknown).
    std::uint16_t dominant_ground() const { return dominant_ground_; }

    // What of a map the cartridge alone gives (load_from_rom).
    struct RomView {
        // Places the map box and the stitched neighbours, and lays the same border band the
        // active map solves with, so neighbour heights match active heights identically.
        bool edge_fill = true;
        std::uint8_t bg_mask = 0xFFu;  // the layers DISPCNT shows, where he has seen it
        // The cells its layers draw past the edge of the walk map too, as update() has them on
        // the map he stands on. Else [0, map_w/8) x [0, map_h/8).
        bool whole_layers = false;
        std::uint32_t came_from = 0;  // the map walked in from (came_from())
        const std::array<std::uint8_t, kWalkBytes>* walk = nullptr;  // the game's own, where known
    };
    // Populates this WorldMap directly from a ROM AreaSpec, in walk-tile coordinates.
    bool load_from_rom(const AreaSpec& area, FieldAreaIndex& index, const RomView& view);

    // Serialises the tile cache and scroll tracking for saved states. When
    // `fresh_chunks` is true, validates the file and calls reset() so the
    // world rebuilds cleanly from live ROM and VRAM.
    bool save(const std::string& path) const;
    bool load(const std::string& path, bool fresh_chunks = false);

private:
    // The steps of update() (WorldUpdate.cpp).
    struct Frame;
    struct ChunkWindow;
    void identify_map(Frame& f);
    int densest_layer(const Frame& f) const;
    bool choose_ground(Frame& f);
    void place_camera(Frame& f);
    void read_offsets(Frame& f);
    std::uint16_t ring_entry(const Scene& scene, int bg, int wx, int wy) const;
    void notice_new_area(Frame& f);
    void enter_area(Frame& f);
    void improve_ground(Frame& f);
    void shift_cells(int dx_t, int dy_t);
    void classify_layers(Frame& f);
    void latch_over_layers(Frame& f);
    bool on_screen(int wx, int wy) const;
    void copy_ring(Frame& f);
    ChunkWindow chunk_window(const Frame& f) const;
    bool copy_rom_map(Frame& f, const ChunkWindow& w);
    void copy_chunks(Frame& f, const ChunkWindow& w);
    void read_walk_map(const Frame& f);

    struct Chunk {
        std::array<WorldCell, kChunkTiles * kChunkTiles> cells{};
    };
    static std::int64_t key(int cx, int cy) {
        return (static_cast<std::int64_t>(cx) << 32) ^ static_cast<std::uint32_t>(cy);
    }
    WorldCell& cell_mut(int wx, int wy);
    void place_on_map(const Scene& scene);
    bool off_rom_map(int wx, int wy) const {
        return rom_map_filled_ && (wx < rom_x0_ || wy < rom_y0_ || wx >= rom_x1_ || wy >= rom_y1_) && !(fill_on_ && filler(wx, wy));
    }
    void set_dominant_ground(const std::unordered_map<std::uint16_t, int>& counts);
    void clear_cache();    // forget cells (stale positions)
    void forget_cells(bool on_map);
    void take_map(const WorldMap& ahead);
    // The layer the cartridge draws a map's floor on (load_from_rom).
    int rom_ground(const AreaSpec& area);
    void reset_layers();   // forget what each layer is (new area)
    bool open_actor_footprints(const Scene& scene,
                               std::array<std::uint8_t, kWalkBytes>& walk) const;  // true when a cell opened
    std::array<std::uint8_t, kWalkBytes> still_walk(const Scene& scene);  // live map minus actors
    // The area's static walk map from the ROM (FieldMap +0x34), or nullptr
    // when the area is not in the ROM's area table.
    const std::array<std::uint8_t, kWalkBytes>* rom_walk(const FieldMemory& memory);
    void read_rom_layers(const AreaSpec& area);
    // Reads the area's blast map; it counts only where the area drew one.
    void read_blast_map(const AreaSpec& area, const FieldAreaIndex& index);
    // Lays (or clears) the edge fill once the area's map, placement and walk
    // map are known; true when cells changed.
    bool update_edge_fill();
    bool apply_edge_fill(const AreaSpec& area, FieldAreaIndex& index, bool stitched_neighbors);
    void add_beyond_maps(const std::vector<NeighborLink>& links, const FieldAreaIndex& index);
    void clear_edge_fill();
    bool classify_void_frame(const AreaSpec& area, FieldAreaIndex& index) const;

    std::unordered_map<std::int64_t, Chunk> chunks_;
    bool valid_ = false;
    bool prev_field_ = false;
    int ground_ = 3;
    std::array<bool, 4> world_layer_{};
    std::array<bool, 4> light_layer_{};
    std::array<bool, 4> over_layer_{};
    // over_layer_ latched per area: the latched set, a candidate and the
    // frames it has held.
    bool over_latched_ = false;
    std::array<bool, 4> over_latch_{};
    std::array<bool, 4> over_pending_{};
    int over_stable_ = 0;
    std::array<int, 4> bg_priority_{3, 3, 3, 3};
    // The same for the ROM map's own layers (use_rom_layers).
    std::array<int, 4> rom_priority_{3, 3, 3, 3};
    std::array<bool, 4> rom_blended_{};
    // Walk-map cell of world tile (0, 0): the map is in BG0's position, the
    // world in the ground's unwrapped scroll; both follow the same camera.
    bool walk_valid_ = false;
    int walk_dx_ = 0, walk_dy_ = 0;
    std::array<std::uint8_t, kWalkBytes> walk_{};
    FieldAreaIndex rom_areas_;
    std::uint32_t rom_walk_area_ = 0;  // FieldMap whose walk map rom_walk_map_ holds (0: none)
    bool rom_walk_ok_ = false;
    std::unordered_map<std::uint32_t, int> rom_grounds_;  // rom_ground, by FieldMap
    int rom_region_ = -1, rom_sub_ = -1;  // the ROM area last identified (-1: none)
    std::array<std::uint8_t, kWalkBytes> rom_walk_map_{};
    bool blast_valid_ = false;
    std::array<std::uint8_t, kWalkBytes> blast_{};
    int raw_x_ = 0, raw_y_ = 0;          // ground scroll registers last frame
    int ring_x_ = 0, ring_y_ = 0;        // those less the camera, modulo 512
    std::array<int, 4> offset_x_{}, offset_y_{};  // layer scroll - ground scroll
    std::array<bool, 4> offset_known_{};
    std::array<int, 4> offset_changes_{};
    int camera_x_ = 0, camera_y_ = 0;
    std::uint64_t revision_ = 1;
    std::uint64_t area_ = 1;
    std::uint16_t dominant_ground_ = 0;
    // The whole map from the ROM (FieldChunks.h): filled once per area and
    // placement, keyed by each layer's resource and offset.
    FieldChunkCache rom_chunks_;
    std::array<std::int64_t, 12> rom_map_key_{};
    bool rom_map_filled_ = false;
    int rom_x0_ = 0, rom_y0_ = 0, rom_x1_ = 0, rom_y1_ = 0;  // what it filled (rom_extent)
    void pour_dry_bed(const std::array<std::uint8_t, kWalkBytes>* walk, int x0, int y0);
    std::unordered_map<std::int64_t, std::uint16_t> poured_;  // by key() of the cell: water the map leaves out
    int poured_bg_ = -1;
    std::array<std::uint32_t, 4> area_resources_{};  // ROM layer resources of the current area
    // Edge fill (update_edge_fill): the area identified by rom_walk, the
    // map box and the fill box round it in world tiles, each edge's repeat
    // period (N, S, W, E) and the stitched neighbours' boxes it leaves out.
    std::uint32_t rom_fmap_ = 0;
    bool stitched_neighbors_ = false;
    bool map_on_ = false;   // map box placed (map_box)
    bool fill_on_ = false;  // fill cells laid round it (LOG2V_EDGE_FILL)
    bool void_framed_ = false;
    bool edges_known_ = false;  // take_map() has placed all that for the map just entered
    std::uint64_t fill_key_ = 0;
    int map_x0_ = 0, map_y0_ = 0, map_x1_ = 0, map_y1_ = 0;
    int fill_x0_ = 0, fill_y0_ = 0, fill_x1_ = 0, fill_y1_ = 0;
    std::array<int, 4> fill_period_{2, 2, 2, 2};
    std::array<std::array<int, 4>, 4> fill_layer_period_{};
    std::array<int, 4> fill_depth_{};
    std::vector<std::array<int, 4>> fill_holes_;
    // The last area identified and the one before it (rom_walk), for the
    // maps beyond the one walked in from.
    std::uint32_t seen_fmap_ = 0, came_from_ = 0;
    std::vector<BeyondMap> beyond_;
};

}  // namespace log2v
