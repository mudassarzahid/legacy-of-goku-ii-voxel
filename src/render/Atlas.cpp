#include "render/Atlas.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <utility>

#include "gba/Decode.h"

namespace log2v {
namespace {

#ifndef GL_TEXTURE_MAX_ANISOTROPY_EXT
#define GL_TEXTURE_MAX_ANISOTROPY_EXT 0x84FE
#endif
#ifndef GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT
#define GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT 0x84FF
#endif

}  // namespace

UvRect tile_uv(bool hflip, bool vflip) {
    UvRect rect{0.0f, 0.0f, 1.0f, 1.0f};
    if (hflip) std::swap(rect.u0, rect.u1);
    if (vflip) std::swap(rect.v0, rect.v1);
    return rect;
}

TileColours::TileColours(const std::uint8_t* palette_512) {
    for (std::size_t i = 1; i < rgba_.size(); ++i) {  // entry 0 is transparent
        const RgbaColor c = rgb555(static_cast<std::uint16_t>(palette_512[i * 2] | (palette_512[i * 2 + 1] << 8)));
        rgba_[i] = {c.r, c.g, c.b, c.a};
    }
}

void TileColours::decode(const std::uint8_t* tile, bool color256, std::uint8_t* out) const {
    int sum[3] = {0, 0, 0};
    int opaque = 0;
    for (std::size_t i = 0; i < 64; ++i) {
        const std::size_t index = color256 ? tile[i] : (tile[i / 2] >> (i % 2 * 4)) & 0xF;
        std::memcpy(out + i * 4, rgba_[index].data(), 4);
        if (index == 0) continue;
        for (std::size_t c = 0; c < 3; ++c) sum[c] += rgba_[index][c];
        ++opaque;
    }
    // Transparent texels take the tile's mean colour (alpha stays 0), so
    // mip levels do not fade towards black around cut-outs.
    if (opaque == 0 || opaque == 64) return;
    for (std::size_t i = 0; i < 64; ++i) {
        if (out[i * 4 + 3]) continue;
        for (std::size_t c = 0; c < 3; ++c) out[i * 4 + c] = static_cast<std::uint8_t>(sum[c] / opaque);
    }
}

// ---- TileArray ---------------------------------------------------------------

TileArray::~TileArray() { destroy(); }

void TileArray::destroy() {
    if (texture_) glDeleteTextures(1, &texture_);
    texture_ = 0;
    valid_ = false;
    sig_valid_ = false;
    sig_active_ = false;
    pixels_.clear();  // a new texture needs every tile again
    sig_pixels_.clear();
    sig_tile_version_.clear();
    sig_palette_copy_.clear();
}

bool TileArray::init(std::string* error) {
    GLint max_layers = 0;
    glGetIntegerv(GL_MAX_ARRAY_TEXTURE_LAYERS, &max_layers);
    if (max_layers < kBgTiles) {
        if (error) *error = "GL_MAX_ARRAY_TEXTURE_LAYERS too small for 1024 BG tiles";
        return false;
    }
    glGenTextures(1, &texture_);
    glBindTexture(GL_TEXTURE_2D_ARRAY, texture_);
    glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    // Repeat so one large quad can tile the filler ground under the world.
    glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_S, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_T, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MAX_LEVEL, 3);
    GLfloat max_aniso = 0.0f;
    glGetFloatv(GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT, &max_aniso);
    if (glGetError() == GL_NO_ERROR && max_aniso >= 2.0f) {
        glTexParameterf(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MAX_ANISOTROPY_EXT,
                        std::min(8.0f, max_aniso));
    }
    glGetError();
    for (int level = 0; level <= 3; ++level) {
        glTexImage3D(GL_TEXTURE_2D_ARRAY, level, GL_RGBA8, 8 >> level, 8 >> level, kBgTiles, 0, GL_RGBA,
                     GL_UNSIGNED_BYTE, nullptr);
    }
    return true;
}

bool TileArray::decode_tile(const FrameSnapshot& snapshot, int tile, const TileColours& colours) {
    std::uint8_t* stored = pixels_.data() + static_cast<std::size_t>(tile) * 256;
    std::uint8_t out[256];
    decode_into(snapshot, tile, colours, out);
    if (std::memcmp(stored, out, 256) == 0) return false;
    std::memcpy(stored, out, 256);
    return true;
}

void TileArray::decode_into(const FrameSnapshot& snapshot, int tile, const TileColours& colours,
                            std::uint8_t* out) const {
    const int tile_bytes = color256_ ? 64 : 32;
    if (char_base_ + (tile + 1) * tile_bytes > 0x10000) {  // past BG VRAM
        std::memset(out, 0, 256);
        return;
    }
    colours.decode(snapshot.vram.data() + char_base_ + tile * tile_bytes, color256_, out);
}

// Level 0 plus box-filtered mips (8 -> 4 -> 2 -> 1), built here: glGenerateMipmap
// takes the driver 6 ms for 1024 layers, and a fade changes them every frame.
void TileArray::upload_tiles(int first, int count) {
    const auto n = static_cast<std::size_t>(count);
    const std::uint8_t* above = pixels_.data() + static_cast<std::size_t>(first) * 256;
    std::array<std::vector<std::uint8_t>, 3> mips;
    for (std::size_t l = 0, size = 8; l < mips.size(); ++l, size /= 2) {
        const std::size_t half = size / 2;
        mips[l].resize(n * half * half * 4);
        for (std::size_t t = 0; t < n; ++t) {
            const std::uint8_t* from = above + t * size * size * 4;
            std::uint8_t* to = mips[l].data() + t * half * half * 4;
            for (std::size_t y = 0; y < half; ++y) {
                for (std::size_t x = 0; x < half; ++x) {
                    const std::uint8_t* p = from + (y * 2 * size + x * 2) * 4;
                    const std::uint8_t* q = p + size * 4;
                    for (std::size_t c = 0; c < 4; ++c) {
                        to[(y * half + x) * 4 + c] = static_cast<std::uint8_t>((p[c] + p[c + 4] + q[c] + q[c + 4]) / 4);
                    }
                }
            }
        }
        above = mips[l].data();
    }
    glTexSubImage3D(GL_TEXTURE_2D_ARRAY, 0, 0, 0, first, 8, 8, count, GL_RGBA, GL_UNSIGNED_BYTE,
                    pixels_.data() + static_cast<std::size_t>(first) * 256);
    for (int l = 1, size = 4; l < 4; ++l, size /= 2) {
        glTexSubImage3D(GL_TEXTURE_2D_ARRAY, l, 0, 0, first, size, size, count, GL_RGBA, GL_UNSIGNED_BYTE,
                        mips[static_cast<std::size_t>(l - 1)].data());
    }
}

std::vector<std::uint8_t> TileArray::decode_raw(const std::uint8_t* vram_64k, const std::uint8_t* palette_512) {
    std::vector<std::uint8_t> pixels(static_cast<std::size_t>(kBgTiles) * 256u);
    const TileColours colours(palette_512);
    for (std::size_t tile = 0; tile < static_cast<std::size_t>(kBgTiles); ++tile) {
        colours.decode(vram_64k + tile * 64u, true, pixels.data() + tile * 256u);
    }
    return pixels;
}

void TileArray::upload_decoded(const std::vector<std::uint8_t>& pixels, const std::uint8_t* palette_512,
                               const std::bitset<kBgTiles>& animated) {
    if (!texture_ || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256u) return;
    pixels_ = pixels;
    sig_pixels_.clear();
    sig_active_ = false;
    color256_ = true;
    char_base_ = 0;
    animated_ = animated;

    const std::uint16_t b0 = static_cast<std::uint16_t>(palette_512[0] | (palette_512[1] << 8));
    backdrop_ = {static_cast<float>(b0 & 0x1Fu) / 31.0f,
                 static_cast<float>((b0 >> 5) & 0x1Fu) / 31.0f,
                 static_cast<float>((b0 >> 10) & 0x1Fu) / 31.0f};

    glBindTexture(GL_TEXTURE_2D_ARRAY, texture_);
    upload_tiles(0, kBgTiles);
    valid_ = true;
    sig_valid_ = true;
    ++version_;
    sig_version_ = version_;
}

void TileArray::update_raw_tiles(int start_tile, int count, const std::uint8_t* raw_8bpp,
                                 const std::uint8_t* palette_512) {
    if (!texture_ || !raw_8bpp || !palette_512 || count <= 0 || start_tile < 0 ||
        start_tile + count > kBgTiles ||
        pixels_.size() < static_cast<std::size_t>(kBgTiles) * 256u) {
        return;
    }
    const TileColours colours(palette_512);
    for (int k = 0; k < count; ++k) {
        colours.decode(raw_8bpp + static_cast<std::size_t>(k) * 64u, true,
                       pixels_.data() + static_cast<std::size_t>(start_tile + k) * 256u);
    }
    glBindTexture(GL_TEXTURE_2D_ARRAY, texture_);
    upload_tiles(start_tile, count);
}

void TileArray::update(const FrameSnapshot& snapshot, int char_base, bool color256,
                       const std::uint8_t* sig_palette, const std::uint8_t* display_palette) {
    palette_fade_ = false;
    const std::uint8_t* eff_disp_pal = display_palette ? display_palette : snapshot.palette.data();
    const std::uint8_t* eff_sig_pal = sig_palette ? sig_palette : eff_disp_pal;
    const bool pal_differs = std::memcmp(eff_sig_pal, eff_disp_pal, 0x200) != 0;
    const bool prev_same_cfg = valid_ && char_base == char_base_ && color256 == color256_;
    const bool vram_same = prev_same_cfg &&
                           vram_copy_.size() == 0x10000 &&
                           std::memcmp(vram_copy_.data(), snapshot.vram.data(), 0x10000) == 0;
    const bool sig_pal_same = sig_valid_ && prev_same_cfg &&
                              sig_palette_copy_.size() == 0x200 &&
                              std::memcmp(sig_palette_copy_.data(), eff_sig_pal, 0x200) == 0;
    const bool full = !prev_same_cfg ||
        palette_copy_.size() != 0x200 ||
        std::memcmp(palette_copy_.data(), eff_disp_pal, 0x200) != 0;
    ++updates_;
    // An animation that stopped (a new area keeps the tile still) is art.
    for (std::size_t t = 0; t < changes_.size(); ++t) {
        if (animated_[t] && updates_ - changes_[t][0] > kAnimatedHold) animated_[t] = false;
    }
    if (!full && vram_same && sig_pal_same && (sig_active_ == pal_differs)) return;

    const TileColours disp_colours(eff_disp_pal), sig_colours(eff_sig_pal);
    char_base_ = char_base;
    color256_ = color256;
    if (pixels_.empty()) {
        // Never decoded: every tile is new (the sentinel differs from any
        // decode, whose transparent texels have alpha 0).
        pixels_.assign(static_cast<std::size_t>(kBgTiles) * 256, 0xFF);
        tile_version_.assign(kBgTiles, 0);
        sig_tile_version_.assign(kBgTiles, 0);
        changes_.assign(kBgTiles, {0, 0, 0});
        animated_.reset();
    }
    // The 64 KiB compared above also hold the BG maps, which the game
    // rewrites a row at a time while the map scrolls: only tiles whose
    // pixels changed count (every terrain rebuild while walking was one).
    const std::uint64_t next = version_ + 1;
    bool changed = false;
    auto mark = [&](int tile) {
        tile_version_[static_cast<std::size_t>(tile)] = next;
        std::array<std::uint64_t, 3>& c = changes_[static_cast<std::size_t>(tile)];
        c = {updates_, c[0], c[1]};
        animated_[static_cast<std::size_t>(tile)] =
            c[2] != 0 && c[0] - c[1] <= kAnimatedGap && c[1] - c[2] <= kAnimatedGap;
        changed = true;
    };
    glBindTexture(GL_TEXTURE_2D_ARRAY, texture_);
    if (full) {
        std::vector<int> dirty;
        dirty.reserve(kBgTiles);
        for (int tile = 0; tile < kBgTiles; ++tile) {
            if (decode_tile(snapshot, tile, disp_colours)) dirty.push_back(tile);
        }
        // A global screen fade (palette ramp) alters hundreds of tiles at once;
        // do not let it falsely tag static tiles as animated, while still
        // detecting tiles whose own VRAM bytes animated during the fade.
        const bool pal_changed =
            palette_copy_.size() == 0x200 &&
            std::memcmp(palette_copy_.data(), eff_disp_pal, 0x200) != 0;
        const bool screen_fade =
            pal_differs || (prev_same_cfg && pal_changed && sig_active_ && sig_pal_same);
        palette_fade_ = screen_fade;
        const int tile_bytes = color256 ? 64 : 32;
        for (const int tile : dirty) {
            bool tile_vram_changed = false;
            if (screen_fade && vram_copy_.size() == 0x10000) {
                const int offset = char_base + tile * tile_bytes;
                if (offset + tile_bytes <= 0x10000 &&
                    std::memcmp(vram_copy_.data() + offset, snapshot.vram.data() + offset,
                                static_cast<std::size_t>(tile_bytes)) != 0) {
                    tile_vram_changed = true;
                }
            }
            if (screen_fade && !tile_vram_changed) {
                tile_version_[static_cast<std::size_t>(tile)] = next;
                changed = true;
            } else {
                mark(tile);
            }
        }
        if (changed) upload_tiles(0, kBgTiles);
    } else {
        // Tile data lives at char_base + tile * size; compare exactly that.
        const int tile_bytes = color256 ? 64 : 32;
        int first = 0, count = 0;
        for (int tile = 0; tile < kBgTiles; ++tile) {
            const int offset = char_base + tile * tile_bytes;
            if (offset + tile_bytes > 0x10000) break;
            if (std::memcmp(vram_copy_.data() + offset, snapshot.vram.data() + offset,
                            static_cast<std::size_t>(tile_bytes)) == 0) {
                continue;
            }
            if (!decode_tile(snapshot, tile, disp_colours)) continue;
            mark(tile);
            // Neighbouring tiles go up in one piece: a new map changes them all.
            if (tile != first + count) {
                if (count > 0) upload_tiles(first, count);
                first = tile;
                count = 0;
            }
            ++count;
        }
        if (count > 0) upload_tiles(first, count);
    }

    // Keep the unfaded signature copy in sync without bumping sig_version_ on
    // pure palette fades (VRAM and master palette unchanged).
    const std::uint64_t next_sig = sig_version_ + 1;
    bool sig_changed = false;
    if (pal_differs) {
        if (!sig_active_) {
            sig_pixels_.assign(static_cast<std::size_t>(kBgTiles) * 256, 0xFF);
            for (int tile = 0; tile < kBgTiles; ++tile) {
                decode_into(snapshot, tile, sig_colours,
                            sig_pixels_.data() + static_cast<std::size_t>(tile) * 256);
            }
            sig_active_ = true;
            // Entering a fade from an already-valid frame with identical VRAM
            // and master palette preserves every unfaded tile pixel unchanged.
            if (!sig_pal_same || !vram_same) {
                sig_tile_version_.assign(kBgTiles, next_sig);
                sig_changed = true;
            }
        } else if (!sig_pal_same) {
            for (int tile = 0; tile < kBgTiles; ++tile) {
                std::uint8_t out[256];
                decode_into(snapshot, tile, sig_colours, out);
                std::uint8_t* stored = sig_pixels_.data() + static_cast<std::size_t>(tile) * 256;
                if (std::memcmp(stored, out, 256) != 0) {
                    std::memcpy(stored, out, 256);
                    sig_tile_version_[static_cast<std::size_t>(tile)] = next_sig;
                    sig_changed = true;
                }
            }
        } else if (!vram_same) {
            const int tile_bytes = color256 ? 64 : 32;
            for (int tile = 0; tile < kBgTiles; ++tile) {
                const int offset = char_base + tile * tile_bytes;
                if (offset + tile_bytes > 0x10000) break;
                if (vram_copy_.size() == 0x10000 &&
                    std::memcmp(vram_copy_.data() + offset, snapshot.vram.data() + offset,
                                static_cast<std::size_t>(tile_bytes)) == 0) {
                    continue;
                }
                std::uint8_t out[256];
                decode_into(snapshot, tile, sig_colours, out);
                std::uint8_t* stored = sig_pixels_.data() + static_cast<std::size_t>(tile) * 256;
                if (std::memcmp(stored, out, 256) != 0) {
                    std::memcpy(stored, out, 256);
                    sig_tile_version_[static_cast<std::size_t>(tile)] = next_sig;
                    sig_changed = true;
                }
            }
        }
    } else {
        if (sig_active_) {
            // Leaving a fade: pixels_ is now decoded with the unfaded palette.
            if (!sig_pal_same || !vram_same) {
                for (int tile = 0; tile < kBgTiles; ++tile) {
                    const std::uint8_t* cur = pixels_.data() + static_cast<std::size_t>(tile) * 256;
                    const std::uint8_t* prev = sig_pixels_.data() + static_cast<std::size_t>(tile) * 256;
                    if (std::memcmp(cur, prev, 256) != 0) {
                        sig_tile_version_[static_cast<std::size_t>(tile)] = next_sig;
                        sig_changed = true;
                    }
                }
            }
            sig_pixels_.clear();
            sig_active_ = false;
        } else if (changed) {
            for (int tile = 0; tile < kBgTiles; ++tile) {
                if (tile_version_[static_cast<std::size_t>(tile)] == next) {
                    sig_tile_version_[static_cast<std::size_t>(tile)] = next_sig;
                    sig_changed = true;
                }
            }
        }
    }

    vram_copy_.assign(snapshot.vram.begin(), snapshot.vram.begin() + 0x10000);
    palette_copy_.assign(eff_disp_pal, eff_disp_pal + 0x200);
    sig_palette_copy_.assign(eff_sig_pal, eff_sig_pal + 0x200);
    const RgbaColor backdrop = rgb555(static_cast<std::uint16_t>(
        eff_disp_pal[0] | (eff_disp_pal[1] << 8)));
    backdrop_ = {backdrop.r / 255.0f, backdrop.g / 255.0f, backdrop.b / 255.0f};
    if (changed) version_ = next;
    if (sig_changed) sig_version_ = next_sig;
    valid_ = true;
    sig_valid_ = true;
}

// ---- SpriteSheet -------------------------------------------------------------

SpriteSheet::~SpriteSheet() { destroy(); }

void SpriteSheet::destroy() {
    if (texture_) glDeleteTextures(1, &texture_);
    texture_ = 0;
}

bool SpriteSheet::init(std::string* error) {
    glGenTextures(1, &texture_);
    if (!texture_) {
        if (error) *error = "could not create the sprite sheet";
        return false;
    }
    glBindTexture(GL_TEXTURE_2D, texture_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    pixels_.assign(static_cast<std::size_t>(kSize) * kSize * 4, 0);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, kSize, kSize, 0, GL_RGBA,
                 GL_UNSIGNED_BYTE, pixels_.data());
    return true;
}

void SpriteSheet::begin() {
    // Clear only what the previous frame used.
    std::fill(pixels_.begin(),
              pixels_.begin() + static_cast<std::ptrdiff_t>(used_rows_) * kSize * 4, 0);
    cursor_x_ = cursor_y_ = row_h_ = 0;
    used_rows_ = 0;
}

SheetRect SpriteSheet::add(const std::uint8_t* rgba, int w, int h) {
    SheetRect rect;
    const int pw = w + 2, ph = h + 2;  // transparent gutter on every side
    if (pw > kSize || ph > kSize) return rect;
    if (cursor_x_ + pw > kSize) {
        cursor_x_ = 0;
        cursor_y_ += row_h_;
        row_h_ = 0;
    }
    if (cursor_y_ + ph > kSize) {
        if (!warned_) {
            std::fprintf(stderr, "[sprites] sheet full; some sprites skipped\n");
            warned_ = true;
        }
        return rect;
    }
    rect.x = cursor_x_ + 1;
    rect.y = cursor_y_ + 1;
    rect.w = w;
    rect.h = h;
    rect.valid = true;
    for (int y = 0; y < h; ++y) {
        std::memcpy(pixels_.data() + (static_cast<std::size_t>(rect.y + y) * kSize + rect.x) * 4,
                    rgba + static_cast<std::size_t>(y) * w * 4,
                    static_cast<std::size_t>(w) * 4);
    }
    cursor_x_ += pw;
    row_h_ = std::max(row_h_, ph);
    used_rows_ = std::max(used_rows_, cursor_y_ + row_h_);
    return rect;
}

void SpriteSheet::upload() {
    const int rows = std::max(used_rows_, uploaded_rows_);
    if (rows <= 0) return;
    glBindTexture(GL_TEXTURE_2D, texture_);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, kSize, rows, GL_RGBA, GL_UNSIGNED_BYTE,
                    pixels_.data());
    uploaded_rows_ = used_rows_;
}

UvRect SpriteSheet::uv(const SheetRect& rect) const {
    const float s = 1.0f / static_cast<float>(kSize);
    return UvRect{rect.x * s, rect.y * s, (rect.x + rect.w) * s, (rect.y + rect.h) * s};
}

}  // namespace log2v
