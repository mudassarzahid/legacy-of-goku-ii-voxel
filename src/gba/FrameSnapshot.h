// FrameSnapshot: the sole self-contained data struct crossing the host boundary.
// Filled once per VBlank so the renderer stays decoupled from emulator headers.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace log2v {

constexpr int kScreenWidth = 240;
constexpr int kScreenHeight = 160;
constexpr int kVramSize = 96 * 1024;   // 0x18000
constexpr int kOamSize = 1024;         // 0x400
constexpr int kPaletteSize = 1024;     // 0x400 (512 BG + 512 OBJ)
constexpr int kIwramSize = 32 * 1024;  // 0x8000, at 0x03000000
constexpr int kEwramSize = 256 * 1024; // 0x40000, at 0x02000000

struct BgControl {
    std::uint16_t cnt = 0;
    std::uint16_t hofs = 0;  // 9-bit scroll, from the register file
    std::uint16_t vofs = 0;
};

struct FrameSnapshot {
    std::uint32_t frame = 0;     // elapsed frames from power-on
    std::uint16_t dispcnt = 0;
    std::uint16_t bldcnt = 0;    // colour special effects: mode and targets
    std::uint16_t bldalpha = 0;  // EVA (bits 0-4), EVB (bits 8-12), sixteenths
    std::array<BgControl, 4> bg{};
    std::array<std::uint8_t, kVramSize> vram{};
    std::array<std::uint8_t, kOamSize> oam{};
    std::array<std::uint8_t, kPaletteSize> palette{};
    // Internal work RAM: holds field singletons such as Player* (found from ROM code).
    std::array<std::uint8_t, kIwramSize> iwram{};
    // External work RAM: holds field layers, walk map, and actors (gba/FieldMemory.h).
    std::array<std::uint8_t, kEwramSize> ewram{};
    // Read-only cartridge ROM (not owned) for map chunks (gba/FieldChunks.h); null if absent.
    const std::uint8_t* rom = nullptr;
    std::size_t rom_size = 0;
};

struct RgbaColor {
    std::uint8_t r = 0, g = 0, b = 0, a = 255;
};

inline RgbaColor rgb555(std::uint16_t c) {
    RgbaColor out;
    out.r = static_cast<std::uint8_t>((c & 0x1F) * 255 / 31);
    out.g = static_cast<std::uint8_t>(((c >> 5) & 0x1F) * 255 / 31);
    out.b = static_cast<std::uint8_t>(((c >> 10) & 0x1F) * 255 / 31);
    out.a = 255;
    return out;
}

}  // namespace log2v
