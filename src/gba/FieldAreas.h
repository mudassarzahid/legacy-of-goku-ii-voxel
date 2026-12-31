// Structural discovery of the cartridge's field-area table, exits, walk maps,
// and BG tileset banks on ALFE and ALFP with no hard-coded addresses.
//
// Format on both ROMs (docs/game-format.md):
//   - Contiguous 0x38-byte area table (~327 entries): +0x00 points to 1..4
//     FieldMap* variants; +0x0C holds region = byte 0, sub = byte 1 - 1.
//   - FieldMap struct:
//       +0x00: BLDCNT (u16), EVA (u8), EVB (u8)
//       +0x04: BG0..BG3 PPU priorities (4 bytes, each 0..3)
//       +0x08: max camera scroll (u16 x, u16 y) -> map px = (x+240)&~7, (y+160)&~7
//       +0x0C / +0x10: animated tile set count + pointer array (u32 hdr:
//                      nframes = b0, ntiles = b1, vram_slot = u16 hi; each frame
//                      holds u32 delay + kind-1 LZ stream of ntiles*64B)
//       +0x14..+0x20: BG0..BG3 layer resource pointers (FieldChunks.h)
//       +0x34 / +0x38: walk map and blast map, 0x2000-byte records (256x256
//                      bits, set = open)
//       +0x40 / +0x44: exit count + pointer array; each exit holds handler fn
//                      (+0x00), box x0,y0,x1,y1 (4x u16 at +0x08), word +0x10
//                      (dir = b0 [0=S,1=N,2=W,3=E], dest_region = b1, dest_sub
//                      = b2), and dest_x, dest_y (2x u16 at +0x14)
//       +0x48: delta-encoded u16 tileset manifest (slot 0 = d0; slot i > 0:
//              gid += d[i] + 1 -> bank = gid >> 8, tile = gid & 0xFF)
//       +0x4C: pointer array of 0x4000-byte (256-tile) compressed tile banks
#pragma once

#include <array>
#include <bitset>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "gba/FieldChunks.h"
#include "gba/FieldMemory.h"
#include "gba/SeamFit.h"

namespace log2v {

struct AreaExit {
    std::uint32_t record = 0;             // ROM address of this exit's record
    std::uint32_t handler = 0;
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;  // walk-map px trigger box
    int dir = 0;                          // 0=S, 1=N, 2=W, 3=E
    int dest_region = 0;
    int dest_sub = 0;
    int dest_x = 0, dest_y = 0;           // destination walk-map px
};

struct AreaLayerSpec {
    std::uint32_t resource = 0;
    int off_x = 0, off_y = 0;             // offset from walk-map origin (px)
    int cols = 0, rows = 0;               // 32x32-tile chunks (0 = non-chunked)
    int priority = 3;
    bool blended = false;
    bool parallax = false;                // scroll rate != 0x400 (1:1)
    std::vector<std::uint32_t> chunks;
};

struct AreaSpec {
    std::uint32_t fmap_addr = 0;
    int region = 0;
    int sub = 0;
    int variant = 0;
    int map_w = 0, map_h = 0;             // walk-map px (multiples of 8)
    std::uint16_t bldcnt = 0;
    std::uint8_t blend_eva = 8;
    std::uint8_t blend_evb = 16;
    std::array<AreaLayerSpec, 4> layers{};
    std::uint32_t walk_rom = 0;
    std::uint32_t blast_rom = 0;
    std::uint32_t tileset_rom = 0;
    std::uint32_t tilebanks_rom = 0;
    std::uint32_t anim_count = 0;
    std::uint32_t anim_table_rom = 0;
    std::vector<AreaExit> exits;
};

struct NeighborLink {
    std::uint32_t neighbor_fmap = 0;
    int dir = 0;                          // 0=S, 1=N, 2=W, 3=E
    bool sliding = false;
    bool outgoing = false;                // true when from area's own exit record
    // Neighbor's walk-space (0, 0) placed in current area's walk-space px.
    int off_x_px = 0, off_y_px = 0;
    // Exit trigger box in current area's walk-space px.
    int trig_x0 = 0, trig_y0 = 0, trig_x1 = 0, trig_y1 = 0;
    // Seam sample points (walk-map px) on current and neighbor sides.
    int seam_ax = 0, seam_ay = 0;
    int seam_bx = 0, seam_by = 0;
    // Span along the edge (current walk px: y for E/W, x for N/S) where this
    // neighbour is drawn. Splits two maps whose footprints overlap behind one edge.
    int clip_lo = -(1 << 20), clip_hi = 1 << 20;
    bool clipped() const { return clip_lo > -(1 << 20) || clip_hi < (1 << 20); }
};

// Animated BG tile sequence decoded from a ROM FieldMap's anim table (+0x10).
struct AreaTileAnim {
    std::uint16_t vram_slot = 0;
    std::uint16_t ntiles = 0;
    struct Frame {
        std::uint32_t duration = 10;
        std::vector<std::uint8_t> pixels;  // ntiles * 64 raw 8bpp indices
    };
    std::vector<Frame> frames;
};

class FieldAreaIndex {
public:
    // Scans ROM once (no-op if already built for the same ROM buffer).
    bool init(const std::uint8_t* rom, std::size_t rom_size);
    bool valid() const { return !areas_.empty(); }

    // Identifies the active area from live EWRAM layer resource pointers.
    const AreaSpec* identify(const FieldMemory& mem) const;
    const AreaSpec* find(std::uint32_t fmap_addr) const;
    // Whether the map at `fmap_addr` places the static prop of that record (FieldSprite::prop_record).
    bool places_prop(std::uint32_t fmap_addr, std::uint32_t record) const;
    // Every FieldMap of the area table (story/season variants included).
    const std::vector<AreaSpec>& areas() const { return areas_; }
    // The `variant`th map of an area (clamped), nullptr where there is none.
    const AreaSpec* find(int region, int sub, int variant = 0) const;

    // 1-hop reciprocal edge-to-edge neighbors of `area` (at most one per edge
    // slot; `preferred_fmap` wins when story variants share an edge).
    std::vector<NeighborLink> neighbors(const AreaSpec& area,
                                        std::uint32_t preferred_fmap = 0) const;
    // True when an outer-edge exit lands on the destination's opposite outer
    // edge (a seamless outdoor border rather than a mid-map door).
    bool has_edge_passage(const AreaSpec& area) const;

    // Decodes an area's 64 KiB BG VRAM char block (1024 8bpp tiles), marks
    // animated slots in `animated_out`, and optionally fills `anims_out`.
    bool decode_tileset(const AreaSpec& area, std::array<std::uint8_t, 64 * 1024>* vram_out,
                        std::bitset<1024>* animated_out,
                        std::vector<AreaTileAnim>* anims_out = nullptr) const;

    // Decodes an area's 0x2000-byte walk map (256x256 bits).
    bool decode_walk_map(const AreaSpec& area, std::array<std::uint8_t, kWalkBytes>* walk_out) const {
        return decode_cell_bits(area.walk_rom, walk_out);
    }
    // Decodes an area's blast map, in the walk map's cells and format.
    bool decode_blast_map(const AreaSpec& area, std::array<std::uint8_t, kWalkBytes>* blast_out) const {
        return decode_cell_bits(area.blast_rom, blast_out);
    }

    // Decodes a 32x32 map chunk (cached by ROM address).
    const FieldChunk* decode_chunk(std::uint32_t addr) const;

    const std::uint8_t* rom() const { return rom_; }
    std::size_t rom_size() const { return rom_size_; }

private:
    bool decode_cell_bits(std::uint32_t record, std::array<std::uint8_t, kWalkBytes>* out) const;
    // The outermost cells of a map along an edge (NeighborLink::dir).
    const std::vector<EdgeCell>& edge_cells(const AreaSpec& area, int dir) const;
    // Where a neighbour lies along that edge that by the exits is `along` px down it.
    int fit_seam(const AreaSpec& area, const AreaSpec& nb, int dir, int along) const;

    const std::uint8_t* rom_ = nullptr;
    std::size_t rom_size_ = 0;
    std::vector<AreaSpec> areas_;
    std::unordered_map<std::uint32_t, std::size_t> by_fmap_;
    std::unordered_map<std::uint32_t, std::size_t> by_layer_res_;
    std::unordered_map<std::uint32_t, std::vector<std::size_t>> by_region_sub_;
    // 16 KiB each, and all of them in use: copies of the index share them.
    mutable std::unordered_map<std::uint32_t, std::shared_ptr<const std::vector<std::uint8_t>>> tilebanks_;
    mutable std::unordered_map<std::uint64_t, std::vector<EdgeCell>> edge_cells_;  // by FieldMap and edge
    // Exit handlers some reciprocal exit pair proves keep the walker's place
    // along the edge (`slides`): a one-way exit run by one slides as well.
    std::unordered_set<std::uint32_t> slide_handlers_;
    mutable FieldChunkCache chunks_;
};

}  // namespace log2v
