// Decodes GBA PPU state (mode 0 text backgrounds and OAM objects) for the renderer.
// Game-specific heuristics are limited to the field signature and sprite role split.
#pragma once

#include <array>
#include <cstdint>
#include <vector>

#include "gba/FieldMemory.h"
#include "gba/FrameSnapshot.h"

namespace log2v {

constexpr int kMapTiles = 32;  // one 32x32-tile screen block

// Full-screen fades can leave the field and all its actors in memory.
bool solid_frame(const std::uint32_t* pixels);

struct BgLayer {
    bool enabled = false;
    int screen_base = 0;   // VRAM byte offset
    int char_base = 0;     // VRAM byte offset
    bool color256 = true;
    int scroll_x = 0;      // BGxHOFS/VOFS, 9 bits
    int scroll_y = 0;
    int priority = 0;      // BGxCNT bits 0-1; 0 is drawn on top
    // First target of BLDCNT mode 1 alpha blending (EVA/16 over EVB/16):
    // light or shade rather than a solid surface.
    bool blended = false;
    // Tilemap entries (tile, flips, palette bank), 0 = nothing drawn.
    std::array<std::uint16_t, kMapTiles * kMapTiles> entries{};
    int filled = 0;        // non-zero entries
};

enum class SpriteRole { Actor, Hud, Dialogue };

struct Sprite {
    // Top-left of the drawn box in screen pixels. OAM x is 9 bits and y is
    // 8 bits, both wrapping: x >= 256 and y >= 160 are restored to negative.
    int x = 0, y = 0;
    int w = 0, h = 0;          // drawn box (twice the art for double-size affine)
    int art_w = 0, art_h = 0;  // the sprite's own pixels
    float scale_x = 1.0f, scale_y = 1.0f;  // pure affine scale (1 when unscaled)
    std::uint16_t tile = 0;
    int priority = 0;
    int palette_bank = 0;
    bool color256 = true;
    bool hflip = false, vflip = false;
    bool affine = false;
    bool semi_transparent = false;
    int oam_index = 0;
    SpriteRole role = SpriteRole::Actor;
};

struct Scene {
    bool field = false;      // confidently the overworld field
    std::uint16_t dispcnt = 0;
    std::uint16_t bldcnt = 0;
    int blend_eva = 16, blend_evb = 0;  // sixteenths, each capped at 16
    std::array<BgLayer, 4> layers{};
    std::vector<Sprite> sprites;
    FieldMemory memory;      // the game's walk map, when the field is up
};

// Decodes one frame without mutating the snapshot.
Scene decode_scene(const FrameSnapshot& snapshot);

// Returns true when PPU registers match the field engine: mode 0, BG3 plus at
// least one other BG, OBJ enabled, not a menu-fade overlay, char base 0,
// screen bases 28..31, and 32x32 maps. Anything else falls back to 2D.
bool looks_like_field(const FrameSnapshot& snapshot);

// One texel of a BG tile (4bpp tiles use palette bank 0).
RgbaColor sample_bg_tile(const std::uint8_t* vram, const std::uint8_t* palette,
                         int char_base, int tile, bool color256, int px, int py);

// Whether pixel (lx, ly) inside a BG tilemap entry (with tile flips) is opaque
// in VRAM (palette index != 0).
bool bg_tile_pixel_opaque(const std::uint8_t* vram, int char_base, bool color256,
                          std::uint16_t entry, int lx, int ly);

// Whether an 8 px tall HUD sprite is a solid/framed bar strip (such as a boss
// health bar piece) rather than sparse floating damage digits.
bool is_hud_bar_sprite(const std::uint8_t* rgba, int w, int h);

// Whether every on-screen opaque pixel of a sprite (or all of its pixels, when
// off-screen) is hidden by enabled, non-blended BG layers with strictly higher
// PPU priority than `sprite_priority`.
bool sprite_hidden_by_bg(const FrameSnapshot& snapshot, const Scene& scene,
                         const std::uint8_t* rgba, int art_x, int art_y, int w, int h,
                         int sprite_priority);

// One texel of an OBJ tile; `tile` counts 32-byte units as the PPU does.
RgbaColor sample_obj_tile(const std::uint8_t* vram, const std::uint8_t* palette,
                          int tile, bool color256, int palette_bank, int px, int py);

// Decodes a sprite's pixels (art_w x art_h, unrotated) to RGBA using DISPCNT's
// 1D/2D OBJ mapping. `palette_override` (1024 B) decodes with an unfaded palette.
void compose_sprite(const FrameSnapshot& snapshot, const Sprite& sprite,
                    std::vector<std::uint8_t>* rgba,
                    const std::uint8_t* palette_override = nullptr);

// Decodes a 1D ROM frame record to RGBA for off-screen actors (gba/FieldMemory.h).
// `palette_lut` (256 B) remaps 8bpp palette indices in place when non-null.
void compose_rom_sprite(const FrameSnapshot& snapshot, const std::uint8_t* tile_bytes,
                        std::size_t byte_count, int w, int h, bool color256, int palette_bank,
                        bool hflip, bool vflip, std::vector<std::uint8_t>* rgba,
                        const std::uint8_t* palette_override = nullptr,
                        const std::uint8_t* palette_lut = nullptr);

}  // namespace log2v
