// Reads the field engine's EWRAM/IWRAM state by structure, never by address.
//
// EWRAM layout on ALFE and ALFP (docs/game-format.md):
//   - One heap object per BG layer (0x2030 bytes including the 8-byte heap
//     header): ROM vtable (+0x00), BG index (+0x04), ROM layer resource (+0x08),
//     four 32x32-tile chunk pointers (+0x0C, into the cache at +0x28 or ROM for
//     empty chunks), and window origin in chunks (+0x20 x, +0x24 y, signed).
//   - Each BG's 9-bit scroll register is its map position modulo 512; layers
//     sit 0 or 64 px apart per BG index along x or y.
//   - The walk map (0x2000 bytes, 256x256 bits, set = open, in BG0 coordinates)
//     follows the layer objects on the heap, sometimes after small unrelated
//     objects or free holes (for example a 12-byte weather object on BG0).
//   - Heap headers are 8 bytes: next and previous block offsets in EWRAM words
//     in the low 16 bits of words 0 and 1; byte 6 == 1 marks allocated blocks.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

#include "gba/FrameSnapshot.h"

namespace log2v {

constexpr int kWalkCells = 256;                           // per side
constexpr int kWalkBytes = kWalkCells * kWalkCells / 8;   // 0x2000
using WalkMap = std::array<std::uint8_t, kWalkBytes>;     // a bit per cell, set where it is open

constexpr int kChunkTiles32 = 32;                        // a chunk is 32x32 tiles
constexpr int kChunkEntries = kChunkTiles32 * kChunkTiles32;

// One BG layer's 2x2-chunk (64x64-tile) window around the camera (docs/game-format.md).
struct FieldLayer {
    bool valid = false;
    // Layer-map pixel shown at the screen's top-left (its unwrapped scroll).
    int map_x = 0, map_y = 0;
    int origin_x = 0, origin_y = 0;  // the window's first chunk
    // Chunk (origin_x + i % 2, origin_y + i / 2), row-major entries; an empty
    // chunk (a pointer into ROM) is all zero.
    std::array<std::array<std::uint16_t, kChunkEntries>, 4> chunks{};
    // The whole map, from the layer's ROM resource (+0x08): its size in
    // chunks and each chunk's ROM address, row-major, 0 = empty
    // (gba/FieldChunks.h decodes them). map_cols 0: not readable.
    std::uint32_t resource = 0;
    bool parallax = false;  // ROM scroll rate (+0x04/+0x08) != 0x400 (valid when map_cols > 0)
    int map_cols = 0, map_rows = 0;
    std::vector<std::uint32_t> map_chunks;
};

struct FieldSprite {
    int x = 0, y = 0;  // screen-space top-left (signed; may lie outside 240x160)
    int w = 0, h = 0;
    bool color256 = true;
    bool hflip = false, vflip = false;
    bool semi_transparent = false;
    int palette_bank = 0;
    // Dynamic field actors hold a ROM frame record decoded via FieldChunks'
    // bit-LZ stream; static field props (boulders, save points, doors) hold
    // rom_record == 0 and already live in OBJ VRAM at `vram_tile`.
    std::uint32_t rom_record = 0;
    std::uint16_t vram_tile = 0;
    std::uint32_t prop_record = 0;  // of a static prop: its line in the list of the map that places it
    // Canonical ROM CharacterDef identity + pose indices (0 = none/static prop).
    std::uint16_t char_id = 0;
    std::uint8_t anim_idx = 0;
    std::uint8_t dir = 0;
    std::uint8_t frame_idx = 0;
    std::uint32_t palette_lut = 0;  // 256-byte ROM palette-remap LUT (0 = identity)
    bool hit_flash = false;         // actor uses a dynamic EWRAM color-effect drawer (e.g. damage flash)
};

struct FieldPlayerMotion {
    bool valid = false;
    std::uint32_t addr = 0;        // EWRAM address of live Player object
    std::uint32_t state = 0;       // current State* in IWRAM (+0x18)
    std::uint32_t state_walk = 0;  // IWRAM Walk state singleton (state_table[1])
    std::uint32_t state_run = 0;   // IWRAM Run state singleton (state_table[13])
    std::uint32_t state_stand = 0; // state_table[0]
    // The one that has him out of a map and into the next at an exit, off the player's hands
    // (0: not found, nor are the next two).
    std::uint32_t state_exit = 0;
    // IWRAM: the direction key pressed last (u16) and, kPressedAt further on, when (u32). The same key
    // again within 20 frames makes him run, for as long as that one is held, whichever way he faces.
    static constexpr std::uint32_t kPressedAt = 0x20;
    std::uint32_t last_key = 0;
    std::uint32_t clock = 0;       // current game frame clock for double-tap timing
    std::uint16_t stride = 0;      // frames in this state: his legs change every 8 (+0x12)
    std::uint8_t facing = 0;       // 0=S, 1=N, 2=W, 3=E (+0x10)
    std::uint8_t size_w = 0;       // walk-map hitbox width px (+0x154)
    std::uint8_t size_h = 0;       // walk-map hitbox height px (+0x155)
    std::int32_t pos_x = 0;        // 8.8 fixed-point world X (+0x158)
    std::int32_t pos_y = 0;        // 8.8 fixed-point world Y (+0x15C)
    std::int32_t walk_speed = 0;   // 8.8 fixed-point px/frame (+0x188)
    std::int32_t run_speed = 0;    // 8.8 fixed-point px/frame (+0x18C)
};

struct FieldProjectile {
    std::uint32_t addr = 0;  // EWRAM address of player-owned velocity projectile
    std::uint8_t dir = 0;    // 0=S, 1=N, 2=W, 3=E (+0x14)
    std::int32_t pos_x = 0;  // 8.8 fixed-point (+0x20)
    std::int32_t pos_y = 0;  // 8.8 fixed-point (+0x24)
    std::int32_t vx = 0;     // 8.8 fixed-point (+0x40)
    std::int32_t vy = 0;     // 8.8 fixed-point (+0x44)
    std::int32_t age = 0;    // frame counter (+0x48)
};

// Another attack of his, whose class says no more than that: held while he charges it, let go,
// or a beam. The words from +0x40 hold its velocity somewhere, each kind elsewhere.
struct FieldAttack {
    std::uint32_t addr = 0, vtable = 0;
    std::uint8_t dir = 0;    // as FieldProjectile has them
    std::int32_t pos_x = 0, pos_y = 0;
    std::array<std::int32_t, 8> words{};
};

// A beam (Kamehameha, Special Beam Cannon): gathered in hands, grown by 3 px per
// free tip test while held, then receding from its tail when released. Off-axis
// beams (input/BeamAim) clear the axis step and store angle and progress in spare bytes.
struct FieldBeam {
    enum Phase : std::uint8_t { Gathered = 0, Fired = 1, LetGo = 2 };
    static constexpr int kLaunch = 18;  // px before his hands a beam starts, roughly

    std::uint32_t addr = 0, vtable = 0, owner = 0;
    Phase phase = Gathered;
    bool stopped = false;  // it has met a wall or somebody
    int x = 0, y = 0;      // its near end, map px of the picture
    int step_x = 0, step_y = 0;
    int length = 0;
    int age = 0;           // frames
    std::uint16_t tile = 0;  // of its pictures in OBJ tiles
    std::uint16_t tile_count = kTiles;  // 24 for 16x16 beams (3 pictures), 8 for 8x8 bolts (4 pictures)
    std::uint8_t piece_px = 16;         // 16 for beams, 8 for electric bolts
    bool bolt = false;                  // 8x8 crackling lightning bolt (robot attack)
    std::uint32_t kind_word = 0, phase_word = 0;  // as they are, for who writes into their spare bytes

    static constexpr int kTiles = 24;
    static constexpr int kBoltTiles = 8;
    bool turned() const { return !bolt && phase != Gathered && step_x == 0 && step_y == 0; }
    float angle() const { return static_cast<float>(phase_word >> 16) * (6.2831853f / 65536.0f); }
    int along() const { return static_cast<int>(kind_word >> 16); }        // px from its near end
    int short_of() const { return static_cast<int>(kind_word >> 8 & 0xFFu) * 2; }  // px to its far end
    // Where it is: its near and its far end.
    struct Line {
        float x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    };
    Line line() const;
};

struct FieldMemory {
    bool found = false;       // the four layer objects and the walk map
    // Walk-map pixel shown at the screen's top-left (BG0's unwrapped scroll).
    int walk_x = 0, walk_y = 0;
    std::array<std::uint8_t, kWalkBytes> walk{};
    std::array<FieldLayer, 4> layers{};  // by BG index
    std::vector<FieldSprite> live_actors;    // all live dynamic EWRAM actors (on & off screen)
    std::vector<FieldSprite> field_sprites;  // off-screen field actors & props
    // Player screen box via the live IWRAM Player* singleton (found from ROM
    // destructor): stays exact when the camera stops at a room edge.
    bool has_player = false;
    FieldSprite player;
    FieldPlayerMotion motion;
    std::vector<FieldBeam> beams;
    std::vector<FieldProjectile> projectiles;  // newly spawned player projectiles
    std::vector<FieldAttack> attacks;          // all else he has in his hands or in the air
    const std::uint8_t* rom = nullptr;   // the snapshot's, for the chunks
    std::size_t rom_size = 0;

    bool open(int cx, int cy) const {
        if (cx < 0 || cy < 0 || cx >= kWalkCells || cy >= kWalkCells) return false;
        return ((walk[static_cast<std::size_t>(cy * (kWalkCells / 8) + (cx >> 3))] >> (cx & 7)) & 1u) != 0;
    }
};

// Whether a drawn sprite box (screen top-left, size) is the game's walker:
// centres and feet within 8 px (an OAM piece and its composed art differ).
inline bool is_game_player(const FieldMemory& m, int x, int y, int w, int h) {
    if (!m.has_player) return false;
    const FieldSprite& p = m.player;
    const int dx = (x + w / 2) - (p.x + p.w / 2), dy = (y + h) - (p.y + p.h);
    return dx >= -8 && dx <= 8 && dy >= -8 && dy <= 8;
}

// Maps a ROM CharacterDef* address to its canonical char_id (7..156), or 0 when unknown.
std::uint16_t rom_char_id(const std::uint8_t* rom, std::size_t rom_size, std::uint32_t cdef_ptr);

// Scans EWRAM for the field layer objects and walk map; leaves `found` false on mismatch.
void read_field_memory(const FrameSnapshot& snapshot, FieldMemory* out);

}  // namespace log2v
