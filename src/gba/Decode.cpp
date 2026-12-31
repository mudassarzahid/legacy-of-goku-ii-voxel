#include "gba/Decode.h"

#include <algorithm>

namespace log2v {
namespace {

std::uint16_t read16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] | (p[1] << 8));
}

constexpr int kObjCharBase = 0x10000;  // OBJ tiles always start at 0x06010000
constexpr int kObjPalette = 0x200;     // BG palette first, OBJ palette second

// A title card can retain the field heap and an actor behind a single opaque tile.
bool opaque_card(const FrameSnapshot& s, const Scene& scene) {
    const BgLayer* card = nullptr;
    for (const auto& layer : scene.layers) {
        if (!layer.enabled || !layer.filled) continue;
        if (card || layer.blended || layer.scroll_x || layer.scroll_y || layer.priority >= 2) return false;
        card = &layer;
    }
    if (!card || !card->entries.front()) return false;
    const auto tile = card->entries.front();
    for (int y = 0; y < kScreenHeight / 8; ++y) {
        for (int x = 0; x < kScreenWidth / 8; ++x) {
            if (card->entries[y * kMapTiles + x] != tile) return false;
        }
    }
    for (int y = 0; y < 8; ++y) {
        for (int x = 0; x < 8; ++x) {
            if (!bg_tile_pixel_opaque(s.vram.data(), card->char_base, card->color256, tile, x, y)) return false;
        }
    }
    return true;
}

}  // namespace

bool solid_frame(const std::uint32_t* pixels) {
    return pixels && std::all_of(pixels + 1, pixels + kScreenWidth * kScreenHeight,
                                 [pixels](std::uint32_t c) { return ((c ^ *pixels) & 0xFFFFFFu) == 0; });
}

bool looks_like_field(const FrameSnapshot& s) {
    if ((s.dispcnt & 7u) != 0) return false;               // mode 0
    // Some fields disable an unused overlay layer (for example BG1 off). Require
    // BG3 plus at least one other BG, OBJ, and the fixed BG0-BG3 map layout.
    const unsigned bgs = (s.dispcnt >> 8) & 0xFu;
    if ((bgs & 0x8u) == 0 || (bgs & (bgs - 1u)) == 0) return false;
    if ((s.dispcnt & 0x1000u) == 0) return false;          // OBJ on
    // A menu overlay on top of a suspended field (e.g. Switch Characters) keeps
    // the field's BG layout and EWRAM walk map, but turns BG0 off and blends
    // BG1-BG3 + OBJ to the black backdrop (EVB = 0) to fade the whole screen.
    const bool menu_fade = (bgs & 1u) == 0 && ((s.bldcnt >> 6) & 3u) == 1u &&
                           (s.bldcnt & 0x001Eu) == 0x001Eu && ((s.bldalpha >> 8) & 0x1Fu) == 0u;
    if (menu_fade) return false;
    for (int bg = 0; bg < 4; ++bg) {
        const std::uint16_t cnt = s.bg[bg].cnt;
        if (((cnt >> 8) & 0x1Fu) != static_cast<unsigned>(28 + bg)) return false;
        if (((cnt >> 2) & 3u) != 0u) return false;    // char base 0
        if (((cnt >> 14) & 3u) != 0u) return false;   // 32x32 map
    }
    return true;
}

Scene decode_scene(const FrameSnapshot& s) {
    Scene scene;
    scene.dispcnt = s.dispcnt;
    scene.field = looks_like_field(s);
    scene.bldcnt = s.bldcnt;
    scene.blend_eva = std::min(16, s.bldalpha & 0x1F);
    scene.blend_evb = std::min(16, (s.bldalpha >> 8) & 0x1F);
    const bool alpha_blend = ((s.bldcnt >> 6) & 3u) == 1u;
    // Cutscenes can reuse the field BG layout without allocating field-engine
    // objects in EWRAM; every real field map has them.
    if (scene.field) {
        read_field_memory(s, &scene.memory);
        scene.field = scene.memory.found;
    }

    for (int bg = 0; bg < 4; ++bg) {
        BgLayer& layer = scene.layers[bg];
        const std::uint16_t cnt = s.bg[bg].cnt;
        layer.enabled = ((s.dispcnt >> (8 + bg)) & 1u) != 0;
        layer.char_base = static_cast<int>((cnt >> 2) & 3u) * 0x4000;
        layer.screen_base = static_cast<int>((cnt >> 8) & 0x1Fu) * 0x800;
        layer.color256 = ((cnt >> 7) & 1u) != 0;
        layer.scroll_x = s.bg[bg].hofs;
        layer.scroll_y = s.bg[bg].vofs;
        layer.priority = static_cast<int>(cnt & 3u);
        layer.blended = alpha_blend && ((s.bldcnt >> bg) & 1u) != 0;
        if (!layer.enabled || layer.screen_base + 0x800 > kVramSize) continue;
        for (int i = 0; i < kMapTiles * kMapTiles; ++i) {
            layer.entries[i] = read16(s.vram.data() + layer.screen_base + i * 2);
            if (layer.entries[i] != 0) ++layer.filled;
        }
    }

    static constexpr int kDim[3][4][2] = {
        {{8, 8}, {16, 16}, {32, 32}, {64, 64}},
        {{16, 8}, {32, 8}, {32, 16}, {64, 32}},
        {{8, 16}, {8, 32}, {16, 32}, {32, 64}},
    };
    for (int i = 0; i < 128; ++i) {
        const std::uint8_t* oam = s.oam.data() + i * 8;
        const std::uint16_t a0 = read16(oam);
        const std::uint16_t a1 = read16(oam + 2);
        const std::uint16_t a2 = read16(oam + 4);
        // attr0: y (0-7), affine (8), hide/double-size (9), mode (10-11),
        // mosaic (12), 256 colours (13), shape (14-15). A hidden slot hides
        // only itself.
        const bool affine = (a0 & 0x0100u) != 0;
        const bool bit9 = (a0 & 0x0200u) != 0;
        if (!affine && bit9) continue;
        const unsigned obj_mode = (a0 >> 10) & 3u;
        if (obj_mode >= 2u) continue;  // OBJ window mask / prohibited
        const unsigned shape = (a0 >> 14) & 3u;
        if (shape > 2u) continue;
        const unsigned size = (a1 >> 14) & 3u;

        Sprite sp;
        sp.oam_index = i;
        sp.art_w = kDim[shape][size][0];
        sp.art_h = kDim[shape][size][1];
        sp.affine = affine;
        const bool double_size = affine && bit9;
        sp.w = double_size ? sp.art_w * 2 : sp.art_w;
        sp.h = double_size ? sp.art_h * 2 : sp.art_h;
        sp.semi_transparent = obj_mode == 1u;
        sp.color256 = (a0 & 0x2000u) != 0;
        sp.tile = a2 & 0x3FFu;
        sp.priority = (a2 >> 10) & 3u;
        sp.palette_bank = (a2 >> 12) & 0xFu;
        if (!affine) {
            sp.hflip = (a1 & 0x1000u) != 0;
            sp.vflip = (a1 & 0x2000u) != 0;
        } else {
            const int grp = (a1 >> 9) & 0x1F;
            const auto param = [&](int k) {
                return static_cast<std::int16_t>(read16(s.oam.data() + (grp * 4 + k) * 8 + 6));
            };
            const int pa = param(0), pb = param(1), pc = param(2), pd = param(3);
            if (pb == 0 && pc == 0 && pa > 0 && pd > 0) {
                sp.scale_x = 256.0f / static_cast<float>(pa);
                sp.scale_y = 256.0f / static_cast<float>(pd);
            }
        }
        int x = a1 & 0x1FFu;
        if (x >= 256) x -= 512;
        int y = a0 & 0xFFu;
        if (y >= kScreenHeight) y -= 256;
        if (x + sp.w <= 0 || x >= kScreenWidth || y + sp.h <= 0 || y >= kScreenHeight) {
            continue;  // entirely off screen: invisible on the GBA too
        }
        sp.x = x;
        sp.y = y;

        // Priority 0 sprites are UI (docs/game-format.md), world actors are priority 2.
        // Dialogue boxes and portraits are 64 px tall at y = 8 or y = 88; HUD bars and
        // area-name banners (y = 128) are at most 32 px tall.
        if (sp.priority == 0) {
            constexpr int kCaptionMaxHeight = 16;
            constexpr int kDialogueHeight = 64;
            const bool dialogue =
                sp.art_h >= kDialogueHeight ||
                (sp.y >= kScreenHeight / 2 && sp.art_h > kCaptionMaxHeight);
            sp.role = dialogue ? SpriteRole::Dialogue : SpriteRole::Hud;
        } else {
            sp.role = SpriteRole::Actor;
        }
        scene.sprites.push_back(sp);
    }
    if (scene.field && opaque_card(s, scene)) scene.field = false;
    return scene;
}

RgbaColor sample_bg_tile(const std::uint8_t* vram, const std::uint8_t* palette,
                         int char_base, int tile, bool color256, int px, int py) {
    const int tile_offset = char_base + tile * (color256 ? 64 : 32);
    int index;
    if (color256) {
        index = vram[tile_offset + py * 8 + px];
    } else {
        const std::uint8_t packed = vram[tile_offset + py * 4 + (px >> 1)];
        index = (px & 1) ? (packed >> 4) : (packed & 0xF);
    }
    if (index == 0) return RgbaColor{0, 0, 0, 0};
    return rgb555(read16(palette + index * 2));
}

bool bg_tile_pixel_opaque(const std::uint8_t* vram, int char_base, bool color256,
                          std::uint16_t entry, int lx, int ly) {
    if (!vram || entry == 0) return false;
    const int tile = entry & 0x3FF;
    if ((entry & 0x0400u) != 0) lx = 7 - lx;
    if ((entry & 0x0800u) != 0) ly = 7 - ly;
    const int off = char_base + tile * (color256 ? 64 : 32);
    if (color256) {
        const int idx = off + ly * 8 + lx;
        return idx >= 0 && idx < kVramSize && vram[idx] != 0;
    }
    const int idx = off + ly * 4 + (lx >> 1);
    if (idx < 0 || idx >= kVramSize) return false;
    const std::uint8_t packed = vram[idx];
    return ((lx & 1) ? (packed >> 4) : (packed & 0xF)) != 0;
}

bool is_hud_bar_sprite(const std::uint8_t* rgba, int w, int h) {
    if (!rgba || w < 8 || h != 8) return false;
    auto row_stats = [&](int y, int* opaque, int* best_run) {
        int count = 0, run = 0, best = 0;
        for (int x = 0; x < w; ++x) {
            if (rgba[(static_cast<std::size_t>(y) * w + x) * 4 + 3] != 0) {
                ++count;
                best = std::max(best, ++run);
            } else {
                run = 0;
            }
        }
        *opaque = count;
        *best_run = best;
    };
    int top = 0, top_run = 0, bot = 0, bot_run = 0;
    row_stats(0, &top, &top_run);
    row_stats(h - 1, &bot, &bot_run);
    int total = top + bot, min_mid = w;
    for (int y = 1; y < h - 1; ++y) {
        int n = 0, r = 0;
        row_stats(y, &n, &r);
        total += n;
        min_mid = std::min(min_mid, n);
    }
    // A boss health bar piece spans its width with unbroken top/bottom frame
    // lines (allowing 1 px rounded outer corners) and a filled interior even
    // when empty, whereas damage digits leave transparent gaps on every row.
    if (top_run >= w - 2 && bot_run >= w - 2 && (w >= 16 || min_mid >= w - 2)) return true;
    return total * 4 >= 3 * w * h && min_mid >= w - 2;
}

bool sprite_hidden_by_bg(const FrameSnapshot& snapshot, const Scene& scene,
                         const std::uint8_t* rgba, int art_x, int art_y, int w, int h,
                         int sprite_priority) {
    if (!rgba || w <= 0 || h <= 0) return true;
    const std::uint8_t* vram = snapshot.vram.data();
    for (int py = 0; py < h; ++py) {
        const int sy = art_y + py;
        if (sy < 0 || sy >= kScreenHeight) continue;
        for (int px = 0; px < w; ++px) {
            if (rgba[(static_cast<std::size_t>(py) * w + px) * 4 + 3] == 0) continue;
            const int sx = art_x + px;
            if (sx < 0 || sx >= kScreenWidth) continue;
            bool covered = false;
            for (const BgLayer& layer : scene.layers) {
                if (!layer.enabled || layer.blended || layer.priority >= sprite_priority) continue;
                const int mx = (sx + layer.scroll_x) & 255;
                const int my = (sy + layer.scroll_y) & 255;
                const std::uint16_t entry = layer.entries[(my >> 3) * kMapTiles + (mx >> 3)];
                if (bg_tile_pixel_opaque(vram, layer.char_base, layer.color256, entry, mx & 7, my & 7)) {
                    covered = true;
                    break;
                }
            }
            if (!covered) return false;
        }
    }
    return true;
}

RgbaColor sample_obj_tile(const std::uint8_t* vram, const std::uint8_t* palette,
                          int tile, bool color256, int palette_bank, int px, int py) {
    // Tile numbers count 32-byte units for both depths (8bpp spans two) and wrap
    // inside the 32 KiB OBJ window like the PPU.
    const int tile_offset = (tile & 0x3FF) * 32;
    auto obj_byte = [vram, tile_offset](int offset) {
        return vram[kObjCharBase + ((tile_offset + offset) & 0x7FFF)];
    };
    int index;
    if (color256) {
        index = obj_byte(py * 8 + px);
    } else {
        const std::uint8_t packed = obj_byte(py * 4 + (px >> 1));
        index = (px & 1) ? (packed >> 4) : (packed & 0xF);
        if (index != 0) index |= palette_bank << 4;
    }
    if (index == 0) return RgbaColor{0, 0, 0, 0};
    return rgb555(read16(palette + kObjPalette + index * 2));
}

void compose_sprite(const FrameSnapshot& snapshot, const Sprite& sprite,
                    std::vector<std::uint8_t>* rgba, const std::uint8_t* palette_override) {
    const int w = sprite.art_w, h = sprite.art_h;
    rgba->assign(static_cast<std::size_t>(w) * h * 4, 0);
    const std::uint8_t* palette = palette_override ? palette_override : snapshot.palette.data();
    const bool mapping_1d = (snapshot.dispcnt & 0x0040u) != 0;
    const int tiles_x = std::max(1, w / 8);
    const int step = sprite.color256 ? 2 : 1;  // 32-byte units per 8x8 tile
    for (int py = 0; py < h; ++py) {
        const int sy = sprite.vflip ? h - 1 - py : py;
        for (int px = 0; px < w; ++px) {
            const int sx = sprite.hflip ? w - 1 - px : px;
            const int tx = sx / 8, ty = sy / 8;
            // 2D mapping lays OBJ VRAM out as a 32-unit-wide sheet.
            const int tile = mapping_1d ? sprite.tile + (ty * tiles_x + tx) * step
                                        : sprite.tile + ty * 32 + tx * step;
            const RgbaColor c = sample_obj_tile(snapshot.vram.data(), palette,
                                                tile, sprite.color256, sprite.palette_bank,
                                                sx & 7, sy & 7);
            std::uint8_t* out = rgba->data() + (static_cast<std::size_t>(py) * w + px) * 4;
            out[0] = c.r;
            out[1] = c.g;
            out[2] = c.b;
            out[3] = c.a;
        }
    }
}

void compose_rom_sprite(const FrameSnapshot& snapshot, const std::uint8_t* tile_bytes,
                        std::size_t byte_count, int w, int h, bool color256, int palette_bank,
                        bool hflip, bool vflip, std::vector<std::uint8_t>* rgba,
                        const std::uint8_t* palette_override,
                        const std::uint8_t* palette_lut) {
    rgba->assign(static_cast<std::size_t>(w) * h * 4, 0);
    if (!tile_bytes || w <= 0 || h <= 0) return;
    const int tiles_x = std::max(1, w / 8);
    const std::uint8_t* pal =
        (palette_override ? palette_override : snapshot.palette.data()) + kObjPalette;
    for (int py = 0; py < h; ++py) {
        const int sy = vflip ? h - 1 - py : py;
        for (int px = 0; px < w; ++px) {
            const int sx = hflip ? w - 1 - px : px;
            const int t = (sy / 8) * tiles_x + (sx / 8);
            int index = 0;
            if (color256) {
                const std::size_t off = static_cast<std::size_t>(t * 64 + (sy & 7) * 8 + (sx & 7));
                if (off < byte_count) {
                    index = tile_bytes[off];
                    if (index != 0 && palette_lut) index = palette_lut[index];
                }
            } else {
                const std::size_t off = static_cast<std::size_t>(t * 32 + (sy & 7) * 4 + ((sx & 7) >> 1));
                if (off < byte_count) {
                    const std::uint8_t packed = tile_bytes[off];
                    index = (sx & 1) ? (packed >> 4) : (packed & 0xF);
                    if (index != 0) index |= palette_bank << 4;
                }
            }
            if (index == 0) continue;
            const RgbaColor c = rgb555(read16(pal + index * 2));
            std::uint8_t* out = rgba->data() + (static_cast<std::size_t>(py) * w + px) * 4;
            out[0] = c.r;
            out[1] = c.g;
            out[2] = c.b;
            out[3] = c.a;
        }
    }
}

}  // namespace log2v
