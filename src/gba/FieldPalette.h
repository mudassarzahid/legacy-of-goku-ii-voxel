// Resolves the unfaded field palette and linear fade/flash transform from PRAM.
//
// All field BG tiles and OBJ frames share one fixed 1024-byte palette in ROM
// (512 B BG + 512 B OBJ), located structurally via the unique literal pool
// [BG ptr, OBJ ptr, 0x05000200] (docs/game-format.md). Fades and flashes ramp
// PRAM linearly (out = in * scale + bias); near-solid frames fit from range.
// If no ROM pair exists, falls back to cached PRAM, EWRAM fade buffer, or ROM scan.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

#include "gba/FrameSnapshot.h"

namespace log2v {

// The ROM's field palette (BG then OBJ, 512 bytes each) by the structure above.
// Returns false when the ROM has no such literal pool.
bool find_rom_field_palette(const std::uint8_t* rom, std::size_t rom_size,
                            std::size_t* bg_offset, std::size_t* obj_offset);

struct ResolvedPalette {
    // Unfaded 1024-byte palette (512 B BG + 512 B OBJ) used for content signatures.
    std::array<std::uint8_t, kPaletteSize> master{};
    // True when PRAM differs from `master` so signatures must re-decode via `master`.
    bool bg_faded = false;
    bool obj_faded = false;
    bool from_rom = false;
    // Linear fade mapping unfaded [0,1] RGB to current faded [0,1] RGB: in * scale + bias.
    float bg_scale[3] = {1.0f, 1.0f, 1.0f};
    float bg_bias[3] = {0.0f, 0.0f, 0.0f};
    float obj_scale[3] = {1.0f, 1.0f, 1.0f};
    float obj_bias[3] = {0.0f, 0.0f, 0.0f};
};

class FieldPaletteResolver {
public:
    const ResolvedPalette& resolve(const FrameSnapshot& snapshot);

private:
    void resolve_half_rom(const FrameSnapshot& snapshot, int half, std::uint8_t* master_out,
                          bool* faded_out, float scale_out[3], float bias_out[3]) const;
    bool resolve_half(const FrameSnapshot& snapshot, int half, std::uint8_t* master_out,
                      bool* faded_out, float scale_out[3], float bias_out[3]);
    bool try_ewram(const FrameSnapshot& snapshot, int half, std::uint8_t* master_out,
                   float scale_out[3], float bias_out[3]);
    bool try_rom(const FrameSnapshot& snapshot, int half, std::uint8_t* master_out,
                 float scale_out[3], float bias_out[3]);

    bool last_valid_ = false;
    const std::uint8_t* last_rom_ = nullptr;
    std::size_t last_rom_size_ = 0;
    std::array<std::uint8_t, kPaletteSize> last_pram_{};
    ResolvedPalette last_result_{};

    // The ROM's field palette, searched once per ROM.
    bool rom_field_searched_ = false;
    bool rom_field_valid_ = false;
    std::array<std::uint8_t, kPaletteSize> rom_field_{};

    // Most recently verified unfaded BG (0) and OBJ (1) 512-byte palettes.
    bool cached_valid_[2] = {false, false};
    std::array<std::uint8_t, 512> cached_[2]{};

    // ROM byte offsets of 512-byte palettes discovered this session.
    std::vector<std::size_t> rom_offsets_;
};

}  // namespace log2v
