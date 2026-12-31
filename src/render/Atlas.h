// GPU textures built from VRAM: the BG tiles as a texture array and the
// frame's sprites composited into one sheet.
#pragma once

#include <array>
#include <bitset>
#include <cstdint>
#include <string>
#include <vector>

#include "gba/FrameSnapshot.h"
#include "render/GlCommon.h"

namespace log2v {

constexpr int kBgTiles = 1024;

struct UvRect {
    float u0 = 0, v0 = 0, u1 = 0, v1 = 0;
};

// UV rect of one tile in its own array layer, with the entry's flips.
// V grows downward (layer row 0 is the tile's top row).
UvRect tile_uv(bool hflip = false, bool vflip = false);

// A 256-colour BG palette (512 bytes) as RGBA, and tiles decoded through it.
class TileColours {
public:
    explicit TileColours(const std::uint8_t* palette_512);
    // 8x8 RGBA (256 bytes) of one tile's 64 bytes, or 32 at 16 colours.
    void decode(const std::uint8_t* tile, bool color256, std::uint8_t* out) const;

private:
    std::array<std::array<std::uint8_t, 4>, 256> rgba_{};
};

// BG tiles, one 8x8 layer each. With a layer per tile, nearest sampling can
// never pick up a neighbouring tile at a quad edge, and mipmaps do not bleed
// between tiles, which keeps distant ground from shimmering while the camera
// moves.
class TileArray {
public:
    TileArray() = default;
    ~TileArray();
    TileArray(const TileArray&) = delete;
    TileArray& operator=(const TileArray&) = delete;

    bool init(std::string* error);
    void destroy();
    // Rebuilds only when the tile data or palette changed. Optional
    // `sig_palette` (512-byte unfaded BG palette) keeps `sig_pixels()` and
    // `sig_version()` invariant across screen-wide palette fades; optional
    // `display_palette` also draws tiles through that palette (suppressing a
    // dark fade across a stitched outdoor seam).
    void update(const FrameSnapshot& snapshot, int char_base, bool color256,
                const std::uint8_t* sig_palette = nullptr,
                const std::uint8_t* display_palette = nullptr);
    // The pixels (RGBA) of every tile of a 64 KiB block of 8bpp tiles, no GL needed.
    static std::vector<std::uint8_t> decode_raw(const std::uint8_t* vram_64k, const std::uint8_t* palette_512);
    // Uploads what decode_raw() made of a map's own tiles and `palette_512`
    // (ROM-loaded 1-hop neighbor areas).
    void upload_decoded(const std::vector<std::uint8_t>& pixels, const std::uint8_t* palette_512,
                        const std::bitset<kBgTiles>& animated);
    // Updates a contiguous range of 8bpp tile slots (e.g. animated water tiles
    // on a stitched neighbor) directly into the GPU texture array.
    void update_raw_tiles(int start_tile, int count, const std::uint8_t* raw_8bpp,
                          const std::uint8_t* palette_512);
    unsigned texture() const { return texture_; }
    // BG palette entry 0: what the GBA shows through transparent BG texels.
    std::array<float, 3> backdrop() const { return backdrop_; }
    // Bumps when any decoded tile's pixels change (not on every VRAM write).
    std::uint64_t version() const { return version_; }
    // True when the last update was a pure screen-wide palette fade (VRAM tile
    // graphics unchanged, >128 tiles shifted by a palette ramp).
    bool palette_fade() const { return palette_fade_; }
    // Unfaded tile pixels & version for content signatures, tile roles and
    // relief luminance (identical to `pixels()` when no palette fade is active).
    std::uint64_t sig_version() const { return sig_version_; }
    std::uint64_t sig_tile_version(int tile) const {
        return tile < 0 || tile >= static_cast<int>(sig_tile_version_.size())
                   ? 0
                   : sig_tile_version_[static_cast<std::size_t>(tile)];
    }
    const std::vector<std::uint8_t>& sig_pixels() const { return sig_active_ ? sig_pixels_ : pixels_; }
    // Tiles the game animates: their pixels change every few frames (water,
    // grass, the ruined city's rain ripples), so nothing built from one of
    // their frames fits the next. Changed 3 times, each within kAnimatedGap
    // updates of the change before, and again within kAnimatedHold.
    // Measured: tiles 878-895 change every 10 or 20 frames (the village, the
    // forests), every 4-28 in the rain; no other tile's pixels change. Updates
    // are drawn frames, one or two per emulated frame.
    static constexpr std::uint64_t kAnimatedGap = 96;
    static constexpr std::uint64_t kAnimatedHold = 240;
    const std::bitset<kBgTiles>& animated() const { return animated_; }
    // CPU copy of every decoded tile: kBgTiles x 8x8 RGBA, row-major per tile
    // (alpha 0 = transparent). The voxel relief reads pixel colours from it.
    const std::vector<std::uint8_t>& pixels() const { return pixels_; }

private:
    // Decodes into pixels_; false when the pixels are what they were.
    bool decode_tile(const FrameSnapshot& snapshot, int tile, const TileColours& colours);
    void decode_into(const FrameSnapshot& snapshot, int tile, const TileColours& colours,
                     std::uint8_t* out) const;
    void upload_tiles(int first, int count);

    unsigned texture_ = 0;
    std::uint64_t version_ = 0;
    std::uint64_t sig_version_ = 0;
    bool palette_fade_ = false;
    bool valid_ = false;
    bool sig_valid_ = false;
    bool sig_active_ = false;
    int char_base_ = -1;
    bool color256_ = true;
    std::array<float, 3> backdrop_{0, 0, 0};
    std::vector<std::uint8_t> pixels_;
    std::vector<std::uint8_t> sig_pixels_;
    std::vector<std::uint64_t> tile_version_;
    std::vector<std::uint64_t> sig_tile_version_;
    std::uint64_t updates_ = 0;
    // Per tile, the updates of its last three pixel changes (newest first).
    std::vector<std::array<std::uint64_t, 3>> changes_;
    std::bitset<kBgTiles> animated_;
    // What the tiles were decoded from: the game streams tile graphics into
    // VRAM while the map scrolls, so only changed tiles are re-decoded.
    std::vector<std::uint8_t> vram_copy_;
    std::vector<std::uint8_t> palette_copy_;
    std::vector<std::uint8_t> sig_palette_copy_;
};

// Rectangle of a composited sprite inside the sheet.
struct SheetRect {
    int x = 0, y = 0, w = 0, h = 0;
    bool valid = false;
};

// Per-frame sprite sheet: every visible sprite is decoded on the CPU with its
// own palette bank and flips into one rectangle, then drawn as a single quad,
// so nearest sampling never reaches a neighbouring tile inside a character.
class SpriteSheet {
public:
    static constexpr int kSize = 512;

    SpriteSheet() = default;
    ~SpriteSheet();
    SpriteSheet(const SpriteSheet&) = delete;
    SpriteSheet& operator=(const SpriteSheet&) = delete;

    bool init(std::string* error);
    void destroy();
    void begin();
    // Copies a w x h RGBA image into the sheet (1 px transparent gutter).
    SheetRect add(const std::uint8_t* rgba, int w, int h);
    void upload();
    unsigned texture() const { return texture_; }
    UvRect uv(const SheetRect& rect) const;

private:
    unsigned texture_ = 0;
    std::vector<std::uint8_t> pixels_;
    int cursor_x_ = 0, cursor_y_ = 0, row_h_ = 0;
    int used_rows_ = 0;
    int uploaded_rows_ = 0;
    bool warned_ = false;
};

}  // namespace log2v
