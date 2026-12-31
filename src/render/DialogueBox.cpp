// Structural detection, watermark/text extraction, shout detection (ALL CAPS or
// closing exclamation marks) and shake state for Legacy of Goku II's priority-0 UI boxes.
#include "render/DialogueBox.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>

namespace log2v {

namespace {

constexpr int kPortraitSize = 64;
constexpr int kBorderPx = 3;
// Frames without text growth before a pending shout ("NO!", "You monster!!!") is
// confirmed complete; exceeds slow typewriter intervals including spaces.
constexpr std::uint32_t kShoutSettleFrames = 18;

inline bool is_black_bg(int r, int g, int b) {
    return r < 24 && g < 24 && b < 24;
}

inline bool is_near_white(int r, int g, int b) {
    return r > 215 && g > 215 && b > 215;
}

// The interior's odd rows carry one fill colour per box and optionally a darker
// shade of it for the 'Z' watermark (emerald, blue, red, or neutral grey).
struct Tint {
    int r = 0, g = 0, b = 0;
};

inline bool same_rgb(int r, int g, int b, const Tint& t) {
    return r == t.r && g == t.g && b == t.b;
}

inline int channel_chroma(int r, int g, int b) {
    return std::max({r, g, b}) - std::min({r, g, b});
}

inline int dominant_channel(int r, int g, int b) {
    if (r >= g && r >= b) return 0;
    if (g >= r && g >= b) return 1;
    return 2;
}

inline bool is_coloured_tint(const Tint& t) {
    return channel_chroma(t.r, t.g, t.b) >= 20;
}

// A darker shade of the fill's own hue/neutrality: no channel brighter, clearly
// lower in sum, bounded drop, and matching neutrality or dominant channel so
// bright coloured markers/text never adopt a grey fill as their watermark.
inline bool is_watermark_of(int r, int g, int b, const Tint& t) {
    if (is_black_bg(r, g, b) || same_rgb(r, g, b, t)) return false;
    if (r > t.r + 6 || g > t.g + 6 || b > t.b + 6) return false;
    const int p_sum = r + g + b;
    const int t_sum = t.r + t.g + t.b;
    if (p_sum + 30 > t_sum || p_sum * 100 < t_sum * 45) return false;
    if (std::max({t.r - r, t.g - g, t.b - b}) > 90) return false;
    const int t_chroma = channel_chroma(t.r, t.g, t.b);
    const int p_chroma = channel_chroma(r, g, b);
    if (t_chroma <= 18) return p_chroma <= 18;
    if (p_chroma <= 18) return false;
    return dominant_channel(r, g, b) == dominant_channel(t.r, t.g, t.b);
}

inline bool is_fill_family(int r, int g, int b, const Tint& t) {
    return same_rgb(r, g, b, t) || is_watermark_of(r, g, b, t);
}

inline bool same_tint_family(const Tint& a, const Tint& b) {
    return same_rgb(a.r, a.g, a.b, b) || is_watermark_of(a.r, a.g, a.b, b) ||
           is_watermark_of(b.r, b.g, b.b, a);
}

inline bool is_metallic_grey(int r, int g, int b) {
    const int hi = std::max({r, g, b});
    const int lo = std::min({r, g, b});
    return hi >= 90 && (hi - lo) <= 18;
}

inline bool is_foreground_pixel(const std::uint8_t* px, const Tint& t, bool has_watermark) {
    if (px[3] < 128) return false;
    const int r = px[0], g = px[1], b = px[2];
    if (is_black_bg(r, g, b) || same_rgb(r, g, b, t)) return false;
    return !has_watermark || !is_watermark_of(r, g, b, t);
}

// Screen-space visual bounds of a sprite, accounting for pure affine scaling
// about the sprite's centre.
struct VisualRect {
    float x0 = 0.0f, y0 = 0.0f, x1 = 0.0f, y1 = 0.0f;
};

VisualRect visual_rect(const DialogueSpriteInput& sp) {
    const float sx = sp.scale_x > 0.0f ? sp.scale_x : 1.0f;
    const float sy = sp.scale_y > 0.0f ? sp.scale_y : 1.0f;
    const float vw = static_cast<float>(sp.w) * sx;
    const float vh = static_cast<float>(sp.h) * sy;
    const float x0 = static_cast<float>(sp.x) + 0.5f * (static_cast<float>(sp.w) - vw);
    const float y0 = static_cast<float>(sp.y) + 0.5f * (static_cast<float>(sp.h) - vh);
    return {x0, y0, x0 + vw, y0 + vh};
}

bool metallic_strip(const std::uint8_t* rgba, int w, int x0, int y0, int x1, int y1, int pct) {
    int total = 0, ok = 0;
    for (int y = y0; y < y1; ++y) {
        for (int x = x0; x < x1; ++x) {
            const std::uint8_t* px = rgba + (static_cast<std::size_t>(y) * w + x) * 4;
            ++total;
            if (px[3] >= 128 && is_metallic_grey(px[0], px[1], px[2])) ++ok;
        }
    }
    return total > 0 && ok * 100 >= total * pct;
}

// The most common non-black, non-white odd-row interior colour (accepting
// neutral grey fills such as save-pad boxes and system notes).
bool find_fill_tint_rect(const std::uint8_t* rgba, int stride_w, int x0, int y0, int x1, int y1,
                         Tint* out) {
    std::vector<std::pair<std::uint32_t, int>> counts;
    int total = 0;
    const int first_odd = (y0 & 1) ? y0 : y0 + 1;
    for (int y = first_odd; y < y1; y += 2) {
        for (int x = x0; x < x1; ++x) {
            const std::uint8_t* px = rgba + (static_cast<std::size_t>(y) * stride_w + x) * 4;
            if (px[3] < 128) continue;
            const int r = px[0], g = px[1], b = px[2];
            if (is_black_bg(r, g, b) || is_near_white(r, g, b)) continue;
            ++total;
            const std::uint32_t key = (static_cast<std::uint32_t>(r) << 16) |
                                      (static_cast<std::uint32_t>(g) << 8) | static_cast<std::uint32_t>(b);
            auto it = std::find_if(counts.begin(), counts.end(),
                                   [&](const auto& c) { return c.first == key; });
            if (it == counts.end()) {
                counts.emplace_back(key, 1);
            } else {
                ++it->second;
            }
        }
    }
    if (counts.empty()) return false;
    // The fill is the colour whose family (itself plus darker shades) covers
    // most pixels; require a real share of pixels so tiny highlights never win.
    int best_cover = -1;
    std::uint32_t best_key = 0;
    for (const auto& cand : counts) {
        if (cand.second * 12 < total) continue;
        const Tint t{static_cast<int>((cand.first >> 16) & 0xFF), static_cast<int>((cand.first >> 8) & 0xFF),
                     static_cast<int>(cand.first & 0xFF)};
        int cover = 0;
        for (const auto& c : counts) {
            if (is_fill_family(static_cast<int>((c.first >> 16) & 0xFF), static_cast<int>((c.first >> 8) & 0xFF),
                               static_cast<int>(c.first & 0xFF), t)) {
                cover += c.second;
            }
        }
        if (cover > best_cover) {
            best_cover = cover;
            best_key = cand.first;
        }
    }
    if (best_cover < 0) {
        auto it = std::max_element(counts.begin(), counts.end(),
                                   [](const auto& a, const auto& b) { return a.second < b.second; });
        best_key = it->first;
    }
    out->r = static_cast<int>((best_key >> 16) & 0xFF);
    out->g = static_cast<int>((best_key >> 8) & 0xFF);
    out->b = static_cast<int>(best_key & 0xFF);
    return true;
}

struct ScanlineTile {
    std::size_t index = 0;
    Tint tint{};
    VisualRect vis{};
    bool top_edge = false;
    bool bot_edge = false;
    bool left_edge = false;
    bool right_edge = false;
};

// Checks whether a priority-0 sprite of any size (>= 8x8) is a piece of a
// scanline UI box (black even rows, uniform fill-family odd rows inside any
// 3 px metallic bevel edges it carries).
bool classify_scanline_tile(const DialogueSpriteInput& sp, std::size_t idx, ScanlineTile* out) {
    if (!sp.rgba || sp.w < 8 || sp.h < 8 || sp.scale_x <= 0.02f || sp.scale_y <= 0.02f) return false;
    // Area-name banners are 240x16 strips with 2 px bevels and no side borders;
    // keep them for find_area_name so they never merge into 3 px framed boxes.
    if (sp.h == 16 && sp.y == 128 &&
        !metallic_strip(sp.rgba, sp.w, 0, 0, sp.w, kBorderPx, 85)) {
        return false;
    }

    const bool top = metallic_strip(sp.rgba, sp.w, 0, 0, sp.w, kBorderPx, 85);
    const bool bot = metallic_strip(sp.rgba, sp.w, 0, sp.h - kBorderPx, sp.w, sp.h, 85);
    const bool left = metallic_strip(sp.rgba, sp.w, 0, 0, kBorderPx, sp.h, 85);
    const bool right = metallic_strip(sp.rgba, sp.w, sp.w - kBorderPx, 0, sp.w, sp.h, 85);

    const int ix0 = left ? kBorderPx : 0;
    const int ix1 = right ? sp.w - kBorderPx : sp.w;
    const int iy0 = top ? kBorderPx : 0;
    const int iy1 = bot ? sp.h - kBorderPx : sp.h;
    if (ix1 - ix0 < 4 || iy1 - iy0 < 4) return false;

    Tint tint{};
    if (!find_fill_tint_rect(sp.rgba, sp.w, ix0, iy0, ix1, iy1, &tint)) return false;

    int even_bg = 0, even_black = 0;
    int odd_bg = 0, odd_fill = 0;
    for (int y = iy0; y < iy1; ++y) {
        for (int x = ix0; x < ix1; ++x) {
            const std::uint8_t* px = sp.rgba + (static_cast<std::size_t>(y) * sp.w + x) * 4;
            if (px[3] < 128) continue;
            const int r = px[0], g = px[1], b = px[2];
            if (is_near_white(r, g, b)) continue;
            if ((y & 1) == 0) {
                ++even_bg;
                if (is_black_bg(r, g, b)) ++even_black;
            } else {
                ++odd_bg;
                if (is_fill_family(r, g, b, tint)) ++odd_fill;
            }
        }
    }
    if (even_bg < 8 || odd_bg < 8 || even_black * 100 < even_bg * 65 ||
        odd_fill * 100 < odd_bg * 65) {
        return false;
    }

    out->index = idx;
    out->tint = tint;
    out->vis = visual_rect(sp);
    out->top_edge = top;
    out->bot_edge = bot;
    out->left_edge = left;
    out->right_edge = right;
    return true;
}

// Validates a complete stitched rectangle as a 3 px metallic-framed scanline box.
bool validate_stitched_box(const std::vector<std::uint8_t>& stitched, int w, int h,
                           const Tint& tint) {
    if (w < 32 || h < 24) return false;
    if (!metallic_strip(stitched.data(), w, 0, 0, w, kBorderPx, 88) ||
        !metallic_strip(stitched.data(), w, 0, h - kBorderPx, w, h, 88) ||
        !metallic_strip(stitched.data(), w, 0, 0, kBorderPx, h, 88) ||
        !metallic_strip(stitched.data(), w, w - kBorderPx, 0, w, h, 88)) {
        return false;
    }
    int even_bg = 0, even_black = 0;
    int odd_bg = 0, odd_fill = 0;
    for (int y = kBorderPx; y < h - kBorderPx; ++y) {
        for (int x = kBorderPx; x < w - kBorderPx; ++x) {
            const std::uint8_t* px = stitched.data() + (static_cast<std::size_t>(y) * w + x) * 4;
            if (px[3] < 128) continue;
            const int r = px[0], g = px[1], b = px[2];
            if (is_near_white(r, g, b)) continue;
            if ((y & 1) == 0) {
                ++even_bg;
                if (is_black_bg(r, g, b)) ++even_black;
            } else {
                ++odd_bg;
                if (is_fill_family(r, g, b, tint)) ++odd_fill;
            }
        }
    }
    return even_bg >= 32 && odd_bg >= 32 && even_black * 100 >= even_bg * 78 &&
           odd_fill * 100 >= odd_bg * 78;
}

// Checks whether a 64x64 sprite carries the matching 3 px metallic silver
// perimeter on all four sides (character dialogue portrait).
bool is_dialogue_portrait_sprite(const DialogueSpriteInput& sp) {
    if (!sp.rgba || sp.w != kPortraitSize || sp.h != kPortraitSize) return false;
    int total = 0, ok = 0;
    for (int y = 0; y < sp.h; ++y) {
        const bool edge_y = (y < kBorderPx || y >= sp.h - kBorderPx);
        for (int x = 0; x < sp.w; ++x) {
            if (!edge_y && x >= kBorderPx && x < sp.w - kBorderPx) continue;
            const std::uint8_t* px = sp.rgba + (static_cast<std::size_t>(y) * sp.w + x) * 4;
            ++total;
            if (px[3] >= 128 && is_metallic_grey(px[0], px[1], px[2])) ++ok;
        }
    }
    return total > 0 && ok * 100 >= total * 88;
}

int count_watermark_pixels(const std::vector<std::uint8_t>& stitched, int w, int h,
                           const Tint& tint) {
    int count = 0;
    for (int y = kBorderPx; y < h - kBorderPx; ++y) {
        if ((y & 1) == 0) continue;
        for (int x = kBorderPx; x < w - kBorderPx; ++x) {
            const std::uint8_t* px = stitched.data() + (static_cast<std::size_t>(y) * w + x) * 4;
            if (px[3] >= 128 && is_watermark_of(px[0], px[1], px[2], tint)) ++count;
        }
    }
    return count;
}

// Reconstructs an anti-aliased 'Z' emblem mask from the odd-row watermark-shade
// pixels of a stitched text box, filling text-occluded gaps and even rows.
void build_watermark_mask(const std::vector<std::uint8_t>& stitched, int w, int h, const Tint& tint,
                          Tint* watermark, std::vector<std::uint8_t>* out) {
    bool have_watermark = false;
    const std::size_t n = static_cast<std::size_t>(w) * h;
    // -1 = text/unknown, 0 = fill colour, 1 = Z watermark
    std::vector<std::int8_t> raw(n, 0);
    for (int y = kBorderPx; y < h - kBorderPx; ++y) {
        if ((y & 1) == 0) continue;
        for (int x = kBorderPx; x < w - kBorderPx; ++x) {
            const std::uint8_t* px = stitched.data() + (static_cast<std::size_t>(y) * w + x) * 4;
            const int r = px[0], g = px[1], b = px[2];
            if (is_watermark_of(r, g, b, tint)) {
                raw[static_cast<std::size_t>(y) * w + x] = 1;
                if (!have_watermark) {
                    *watermark = Tint{r, g, b};
                    have_watermark = true;
                }
            } else if (same_rgb(r, g, b, tint)) {
                raw[static_cast<std::size_t>(y) * w + x] = 0;
            } else {
                raw[static_cast<std::size_t>(y) * w + x] = -1;
            }
        }
    }

    // Inpaint text-occluded pixels on odd rows from nearest known horizontal neighbours.
    std::vector<float> field(n, 0.0f);
    for (int y = kBorderPx; y < h - kBorderPx; ++y) {
        if ((y & 1) == 0) continue;
        for (int x = kBorderPx; x < w - kBorderPx; ++x) {
            const std::int8_t v = raw[static_cast<std::size_t>(y) * w + x];
            if (v >= 0) {
                field[static_cast<std::size_t>(y) * w + x] = static_cast<float>(v);
                continue;
            }
            int l = -1, r_val = -1;
            for (int d = 1; d <= 8 && x - d >= kBorderPx; ++d) {
                const std::int8_t lv = raw[static_cast<std::size_t>(y) * w + (x - d)];
                if (lv >= 0) {
                    l = lv;
                    break;
                }
            }
            for (int d = 1; d <= 8 && x + d < w - kBorderPx; ++d) {
                const std::int8_t rv = raw[static_cast<std::size_t>(y) * w + (x + d)];
                if (rv >= 0) {
                    r_val = rv;
                    break;
                }
            }
            if (l >= 0 && r_val >= 0) {
                field[static_cast<std::size_t>(y) * w + x] = 0.5f * static_cast<float>(l + r_val);
            } else if (l >= 0) {
                field[static_cast<std::size_t>(y) * w + x] = static_cast<float>(l);
            } else if (r_val >= 0) {
                field[static_cast<std::size_t>(y) * w + x] = static_cast<float>(r_val);
            }
        }
    }

    // Fill even interior rows by interpolating between neighbouring odd rows.
    for (int y = kBorderPx + 1; y < h - kBorderPx; y += 2) {
        const int y_up = std::max(kBorderPx, y - 1);
        const int y_dn = std::min(h - kBorderPx - 1, y + 1);
        const bool has_dn = (y + 1 < h - kBorderPx);
        for (int x = kBorderPx; x < w - kBorderPx; ++x) {
            const float up = field[static_cast<std::size_t>(y_up) * w + x];
            const float dn = has_dn ? field[static_cast<std::size_t>(y_dn) * w + x] : up;
            field[static_cast<std::size_t>(y) * w + x] = 0.5f * (up + dn);
        }
    }

    // Gentle 3x3 tent blur so GL_LINEAR + smoothstep yields crisp vector-smooth Z edges.
    out->assign(n, 0);
    for (int y = kBorderPx; y < h - kBorderPx; ++y) {
        for (int x = kBorderPx; x < w - kBorderPx; ++x) {
            float sum = 0.0f, wsum = 0.0f;
            for (int dy = -1; dy <= 1; ++dy) {
                const int ny = y + dy;
                if (ny < kBorderPx || ny >= h - kBorderPx) continue;
                for (int dx = -1; dx <= 1; ++dx) {
                    const int nx = x + dx;
                    if (nx < kBorderPx || nx >= w - kBorderPx) continue;
                    const float wt = (dx == 0 && dy == 0) ? 4.0f : ((dx == 0 || dy == 0) ? 2.0f : 1.0f);
                    sum += field[static_cast<std::size_t>(ny) * w + nx] * wt;
                    wsum += wt;
                }
            }
            const float v = std::clamp(wsum > 0.0f ? sum / wsum : 0.0f, 0.0f, 1.0f);
            (*out)[static_cast<std::size_t>(y) * w + x] = static_cast<std::uint8_t>(std::lround(v * 255.0f));
        }
    }
}

enum class GlyphKind : std::uint8_t {
    WideUpper,
    NarrowUpper,
    Lower,
    Colon,
    Dot,
    Exclam,
    Question,
    Other,
};

struct LineGlyph {
    int x0 = 0, x1 = 0;
    GlyphKind kind = GlyphKind::Other;
};

// Area names span the screen in seven 32x16 pieces and a 16x16 tail.
// Require both bevels and the uninterrupted scanlines above and below the
// letters. A partial run during a transition belongs to the ordinary HUD.
void find_area_name(const std::vector<DialogueSpriteInput>& sprites, DialogueLayout& out) {
    constexpr int width = 240, height = 16;
    std::array<std::size_t, 8> parts{};
    parts.fill(sprites.size());
    for (std::size_t i = 0; i < sprites.size(); ++i) {
        if (out.consumed[i]) continue;
        const auto& sp = sprites[i];
        if (!sp.rgba || sp.h != height || sp.y != 128 || sp.x < 0 || sp.x >= width ||
            sp.x % 32 || sp.w != std::min(32, width - sp.x)) continue;
        auto& slot = parts[static_cast<std::size_t>(sp.x / 32)];
        if (slot != sprites.size()) return;
        slot = i;
    }
    if (std::find(parts.begin(), parts.end(), sprites.size()) != parts.end()) return;
    const auto pixel = [&](int x, int y) {
        const auto& sp = sprites[parts[static_cast<std::size_t>(x / 32)]];
        return sp.rgba + 4 * (y * sp.w + x - sp.x);
    };
    const auto* fill = pixel(0, 3);
    const Tint tint{fill[0], fill[1], fill[2]};
    if (is_black_bg(tint.r, tint.g, tint.b) || is_metallic_grey(tint.r, tint.g, tint.b)) return;
    for (int x = 0; x < width; ++x) {
        for (int y : {0, 1, 14, 15}) {
            const auto* px = pixel(x, y);
            if (!px[3] || !is_metallic_grey(px[0], px[1], px[2])) return;
        }
        for (int y : {2, 3, 12, 13}) {
            const auto* px = pixel(x, y);
            if (!px[3] || !(y % 2 ? same_rgb(px[0], px[1], px[2], tint)
                                 : is_black_bg(px[0], px[1], px[2]))) return;
        }
    }
    DialoguePanel panel;
    panel.w = width;
    panel.h = height;
    panel.y = sprites[parts.front()].y;
    panel.draw_x = 0.0f;
    panel.draw_y = static_cast<float>(panel.y);
    panel.draw_w = static_cast<float>(width);
    panel.draw_h = static_cast<float>(height);
    panel.oam_index = sprites[parts.front()].oam_index;
    panel.alpha = sprites[parts.front()].alpha;
    panel.is_text_box = true;
    panel.can_shake = false;
    panel.fill_rgb = {fill[0], fill[1], fill[2]};
    panel.content_rgba.resize(static_cast<std::size_t>(width) * height * 4);
    panel.watermark_mask.resize(static_cast<std::size_t>(width) * height);
    for (int y = 4; y < 12; ++y) {
        for (int x = 0; x < width; ++x) {
            const auto* px = pixel(x, y);
            if (is_foreground_pixel(px, tint, false))
                std::copy_n(px, 4, panel.content_rgba.data() + 4 * (y * width + x));
        }
    }
    // A capitalized place name is never a shout.
    for (auto i : parts) {
        out.consumed[i] = true;
        panel.oam_index = std::min(panel.oam_index, sprites[i].oam_index);
    }
    out.panels.push_back(std::move(panel));
    out.active = true;
}

ShoutState merge_shout(ShoutState a, ShoutState b) {
    return static_cast<int>(a) >= static_cast<int>(b) ? a : b;
}

struct TextBand {
    int y0 = 0, y1 = 0;
};

struct RawGlyph {
    int x0 = 0, x1 = 0, gy0 = 0, gy1 = 0;
};

// Segments non-empty horizontal text bands, merging small vertical gaps (dots, accents).
std::vector<TextBand> segment_text_bands(const std::vector<std::uint8_t>& text_mask, int w,
                                         int x_lo, int y_lo, int iw, int ih) {
    auto at = [&](int rx, int ry) -> bool {
        return text_mask[static_cast<std::size_t>(y_lo + ry) * w + (x_lo + rx)] != 0;
    };
    std::vector<TextBand> bands;
    int y = 0;
    while (y < ih) {
        bool any = false;
        for (int x = 0; x < iw && !any; ++x) any = at(x, y);
        if (!any) {
            ++y;
            continue;
        }
        const int y0 = y;
        while (y < ih) {
            bool row_any = false;
            for (int x = 0; x < iw && !row_any; ++x) row_any = at(x, y);
            if (!row_any) break;
            ++y;
        }
        const int y1 = y - 1;
        if (!bands.empty() && y0 - bands.back().y1 <= 3 && (y1 - bands.back().y0 + 1) <= 15) {
            bands.back().y1 = y1;
        } else {
            bands.push_back({y0, y1});
        }
    }
    return bands;
}

// Classifies one glyph bounding box inside a horizontal text band against the
// 10 px cap-height dialogue font (baseline rel_y 9, capitals 0..9, x-height 3..9,
// descenders 3..12, 't' 1..9 w=3, 'f' 0..9 w=4, ':' dots at 3 and 9 w<=2).
GlyphKind classify_glyph(const std::vector<std::uint8_t>& text_mask, int w, int x_lo, int y_lo,
                         const TextBand& b, int lh, int cap_top, const RawGlyph& g) {
    auto at = [&](int rx, int ry) -> bool {
        return text_mask[static_cast<std::size_t>(y_lo + ry) * w + (x_lo + rx)] != 0;
    };
    auto raw_row_has = [&](int ry) -> bool {
        if (ry < 0 || ry >= lh) return false;
        for (int rx = g.x0; rx <= g.x1; ++rx) {
            if (at(rx, b.y0 + ry)) return true;
        }
        return false;
    };
    auto row_has = [&](int rel_y) -> bool { return raw_row_has(cap_top + rel_y); };

    const int gw = g.x1 - g.x0 + 1;
    const int gh = g.gy1 - g.gy0 + 1;
    const int top = g.gy0 - cap_top;
    const int bot = g.gy1 - cap_top;

    // Colon ':': two 1-2 px dots at x-height top and baseline with >= 3 blank rows between.
    if (gw <= 2 && gh >= 5 && gh <= 8 && (g.gy1 - g.gy0) >= 4 &&
        (lh <= 8 || (top >= 2 && bot <= 10))) {
        int mid_filled = 0;
        for (int ry = g.gy0 + 2; ry <= g.gy1 - 2; ++ry) {
            if (raw_row_has(ry)) ++mid_filled;
        }
        if (mid_filled == 0) return GlyphKind::Colon;
    }

    if (lh <= 8) return (gh >= 6 && gw >= 2) ? GlyphKind::Lower : GlyphKind::Dot;
    if (gh <= 5) return GlyphKind::Dot;
    if (gw <= 2 && top <= 1 && bot >= 8 && bot <= 10 && !row_has(bot - 1) && row_has(2)) {
        return GlyphKind::Exclam;
    }
    if (gw <= 3 && top <= 1 && bot >= 8 && (!row_has(1) || !row_has(2)) && row_has(4) &&
        row_has(6)) {
        return GlyphKind::Lower;  // lowercase i / j
    }
    if (bot >= 11 && top >= 2 && gw >= 3 && row_has(top + 1)) {
        return GlyphKind::Lower;  // descender (g, p, q, y, ç); row_has(top+1) excludes '¿'
    }
    if (top >= 2 && gh >= 6 && gw >= 2 && row_has(top + 2)) {
        return GlyphKind::Lower;  // x-height lowercase
    }
    if (g.gy0 == 0 && gh >= 6 && gh <= 7 && gw >= 3 && g.gy1 <= lh - 2) {
        return GlyphKind::Lower;  // x-height lowercase on a descender-only line
    }
    if (top <= 1 && bot >= 8 && bot <= 10 && !row_has(bot - 1)) return GlyphKind::Question;
    if (gw == 3 && top == 1 && bot == 9 && gh == 9) return GlyphKind::Lower;  // 't'
    if (gw <= 5 && top >= 0 && top <= 1 && bot == 9 && !row_has(2) && row_has(3) && row_has(6)) {
        return GlyphKind::Lower;  // accented lowercase vowel / ñ
    }

    // Lowercase 'f': w=4, crossbar >= 3 px at row 3, 1 px stem across rows 4..9.
    if (gw == 4 && top == 0 && bot == 9) {
        int cross_w = 0, stem_cols = 0;
        for (int rx = 0; rx < gw; ++rx) {
            if (at(g.x0 + rx, b.y0 + cap_top + 3)) ++cross_w;
            bool s = false;
            for (int r = 4; r <= 9 && !s; ++r) {
                s = cap_top + r >= 0 && cap_top + r < lh && at(g.x0 + rx, b.y0 + cap_top + r);
            }
            if (s) ++stem_cols;
        }
        if (cross_w >= 3 && stem_cols == 1) return GlyphKind::Lower;
    }

    // Lowercase ascender (b, d, h, k): thin edge stem in rows 0..2, wide bowl in 3..7.
    if (top == 0 && bot == 9 && gw >= 4) {
        int top_cols = 0, top_min = gw, top_max = -1, mid_cols = 0;
        for (int rx = 0; rx < gw; ++rx) {
            bool t = false, m = false;
            for (int r = 0; r <= 2 && !t; ++r) {
                t = cap_top + r >= 0 && cap_top + r < lh && at(g.x0 + rx, b.y0 + cap_top + r);
            }
            for (int r = 3; r <= 7 && !m; ++r) {
                m = cap_top + r >= 0 && cap_top + r < lh && at(g.x0 + rx, b.y0 + cap_top + r);
            }
            if (t) {
                ++top_cols;
                top_min = std::min(top_min, rx);
                top_max = std::max(top_max, rx);
            }
            if (m) ++mid_cols;
        }
        const bool edge_stem = (top_max <= 1) || (top_min >= gw - 2);
        if (top_cols <= 2 && mid_cols >= 4 && edge_stem) return GlyphKind::Lower;
    }

    if (top <= 1 && bot >= 8 && bot <= 10 && gh >= 9) {
        return gw >= 3 ? GlyphKind::WideUpper : GlyphKind::NarrowUpper;
    }
    return GlyphKind::Other;
}

// Extracts and classifies every glyph in a text band relative to its baseline.
std::vector<LineGlyph> classify_band_glyphs(const std::vector<std::uint8_t>& text_mask, int w,
                                            int x_lo, int y_lo, int iw, int ih, const TextBand& b) {
    auto at = [&](int rx, int ry) -> bool {
        return text_mask[static_cast<std::size_t>(y_lo + ry) * w + (x_lo + rx)] != 0;
    };
    const int lh = b.y1 - b.y0 + 1;
    std::vector<RawGlyph> raw;
    int x = 0;
    while (x < iw) {
        bool col_any = false;
        for (int ry = b.y0; ry <= b.y1 && !col_any; ++ry) col_any = at(x, ry);
        if (!col_any) {
            ++x;
            continue;
        }
        const int x0 = x;
        while (x < iw) {
            bool c_any = false;
            for (int ry = b.y0; ry <= b.y1 && !c_any; ++ry) c_any = at(x, ry);
            if (!c_any) break;
            ++x;
        }
        const int x1 = x - 1;
        // Ignore a bottom-right "press A" continue arrow if present.
        if (b.y0 >= ih - 12 && x0 >= iw - 18 && (x1 - x0 + 1) <= 10) continue;

        int gy0 = lh, gy1 = -1;
        for (int ry = 0; ry < lh; ++ry) {
            for (int rx = x0; rx <= x1; ++rx) {
                if (at(rx, b.y0 + ry)) {
                    gy0 = std::min(gy0, ry);
                    gy1 = std::max(gy1, ry);
                }
            }
        }
        if (gy1 >= gy0) raw.push_back({x0, x1, gy0, gy1});
    }
    if (raw.empty()) return {};

    // Every non-descending glyph (gh >= 6) shares the baseline; taking the
    // minimum bottom prevents accented capitals from shifting cap_top.
    int baseline = lh - 1;
    bool have_tall = false;
    for (const RawGlyph& g : raw) {
        if (g.gy1 - g.gy0 + 1 >= 6) {
            baseline = have_tall ? std::min(baseline, g.gy1) : g.gy1;
            have_tall = true;
        }
    }
    const int cap_top = baseline - 9;

    std::vector<LineGlyph> out;
    out.reserve(raw.size());
    for (const RawGlyph& g : raw) {
        out.push_back({g.x0, g.x1, classify_glyph(text_mask, w, x_lo, y_lo, b, lh, cap_top, g)});
    }
    return out;
}

// Returns the glyph index past a leading all-caps speaker prefix ("CELL:",
// "ANDROID 18:", "DR. BRIEF:", "KING KAI:") on line 0, or 0 if none is present.
std::size_t speaker_prefix_end(int line0_y, const std::vector<LineGlyph>& g0, bool* found) {
    *found = false;
    if (line0_y >= 12) return 0;
    for (std::size_t i = 0; i < g0.size(); ++i) {
        if (g0[i].kind != GlyphKind::Colon) continue;
        bool valid_name = (i >= 1 && i <= 20);
        int name_wide = 0;
        for (std::size_t j = 0; j < i && valid_name; ++j) {
            const GlyphKind k = g0[j].kind;
            if (k == GlyphKind::WideUpper) {
                ++name_wide;
            } else if (k != GlyphKind::NarrowUpper && k != GlyphKind::Dot) {
                valid_name = false;
            }
        }
        if (valid_name && name_wide >= 1) {
            *found = true;
            return i + 1;
        }
        break;
    }
    return 0;
}

}  // namespace

ShoutState classify_dialogue_shout(const std::vector<std::uint8_t>& text_mask, int w, int h) {
    const int x_lo = kBorderPx, x_hi = w - kBorderPx;
    const int y_lo = kBorderPx, y_hi = h - kBorderPx;
    if (x_hi <= x_lo || y_hi <= y_lo) return ShoutState::None;
    const int iw = x_hi - x_lo, ih = y_hi - y_lo;

    std::vector<std::pair<int, std::vector<LineGlyph>>> lines;
    for (const TextBand& b : segment_text_bands(text_mask, w, x_lo, y_lo, iw, ih)) {
        // Skip tiny marks (ellipsis, blinking bottom-right continue arrow).
        if (b.y1 - b.y0 + 1 <= 5) continue;
        auto glyphs = classify_band_glyphs(text_mask, w, x_lo, y_lo, iw, ih, b);
        if (!glyphs.empty()) lines.emplace_back(b.y0, std::move(glyphs));
    }
    if (lines.empty()) return ShoutState::None;

    bool has_name_colon = false;
    const std::size_t line0_start = speaker_prefix_end(lines[0].first, lines[0].second, &has_name_colon);

    // Tally spoken text after any speaker-name prefix, segmented into words.
    struct WordStat {
        int wide_upper = 0;
        int total_upper = 0;
    };
    std::vector<WordStat> words;
    int wide_upper = 0;
    int narrow_upper = 0;
    int lowercase = 0;
    int exclam = 0;
    int closing_exclams = 0;  // of the marks the text ends with
    int question = 0;
    int non_name_punct = 0;
    int spoken_glyphs = 0;

    for (std::size_t li = 0; li < lines.size(); ++li) {
        const auto& lg = lines[li].second;
        const std::size_t start = (li == 0) ? line0_start : 0;
        WordStat cur{};
        int prev_x1 = -100;
        auto flush_word = [&] {
            if (cur.total_upper > 0) words.push_back(cur);
            cur = {};
        };
        for (std::size_t i = start; i < lg.size(); ++i) {
            const LineGlyph& g = lg[i];
            if (prev_x1 >= 0 && g.x0 - prev_x1 >= 4) flush_word();
            prev_x1 = g.x1;
            ++spoken_glyphs;
            if (g.kind == GlyphKind::Exclam) ++closing_exclams;
            else if (g.kind != GlyphKind::Question) closing_exclams = 0;
            switch (g.kind) {
                case GlyphKind::WideUpper:
                    ++wide_upper;
                    ++cur.wide_upper;
                    ++cur.total_upper;
                    break;
                case GlyphKind::NarrowUpper:
                    ++narrow_upper;
                    ++cur.total_upper;
                    break;
                case GlyphKind::Lower:
                    ++lowercase;
                    break;
                case GlyphKind::Exclam:
                    ++exclam;
                    break;
                case GlyphKind::Question:
                    ++question;
                    break;
                case GlyphKind::Colon:
                case GlyphKind::Other:
                    ++non_name_punct;
                    break;
                case GlyphKind::Dot:
                    break;
            }
        }
        flush_word();
    }

    // "You monster!!!": pending, for the sentence may go on after its marks. One mark alone
    // closes a third of the game's lines and is no shout.
    if (lowercase > 0) return closing_exclams >= 2 ? ShoutState::Pending : ShoutState::None;
    const int total_upper = wide_upper + narrow_upper;
    const bool enough_for_shout =
        wide_upper >= 2 || (wide_upper >= 1 && total_upper >= 2 && exclam >= 1);
    if (!enough_for_shout) return ShoutState::None;

    // While only line 0 is up with no colon or sentence-ending mark yet, this
    // could still be an unfinished speaker name ("CELL", "ANDROID 18", "KING KAI").
    const bool could_be_untyped_name = !has_name_colon && lines.size() == 1 && exclam == 0 &&
                                       question == 0 && non_name_punct == 0 && spoken_glyphs <= 18;
    if (could_be_untyped_name) return ShoutState::Pending;

    // Certain even while typing once a mixed-case sentence would already have
    // shown a lowercase letter: a 5+ wide-capital word, or a second spoken word
    // with >= 2 capitals (so acronyms like "OK, l..." or "SSJ G..." still wait).
    const bool multi_word_certain =
        words.size() >= 2 && wide_upper >= 3 &&
        (words.size() >= 3 || words[1].total_upper >= 2);
    if (wide_upper >= 5 || multi_word_certain) return ShoutState::Certain;

    return ShoutState::Pending;
}

DialogueLayout analyze_dialogue(const std::vector<DialogueSpriteInput>& sprites) {
    DialogueLayout out;
    out.consumed.assign(sprites.size(), false);
    if (sprites.empty()) return out;

    // 1. Identify all candidate scanline box tiles of any size.
    std::vector<ScanlineTile> tiles;
    for (std::size_t i = 0; i < sprites.size(); ++i) {
        ScanlineTile tile;
        if (classify_scanline_tile(sprites[i], i, &tile)) tiles.push_back(tile);
    }

    // 2. Group contiguous scanline tiles into 2D connected components without
    // crossing metallic frame edges, then validate each stitched rectangle.
    struct BoxRef {
        VisualRect vis{};
        float sx = 1.0f, sy = 1.0f;
        Tint tint{};
        bool can_shake = false;
    };
    std::vector<BoxRef> boxes;
    std::vector<bool> visited(tiles.size(), false);

    auto adjacent = [&](const ScanlineTile& a, const ScanlineTile& b) -> bool {
        const DialogueSpriteInput& sa = sprites[a.index];
        const DialogueSpriteInput& sb = sprites[b.index];
        if (std::abs(sa.scale_x - sb.scale_x) > 0.02f ||
            std::abs(sa.scale_y - sb.scale_y) > 0.02f) {
            return false;
        }
        if (!same_tint_family(a.tint, b.tint)) return false;

        const float y_overlap = std::min(a.vis.y1, b.vis.y1) - std::max(a.vis.y0, b.vis.y0);
        if (y_overlap >= 2.0f) {
            if (std::abs(a.vis.x1 - b.vis.x0) <= 1.5f && !a.right_edge && !b.left_edge) return true;
            if (std::abs(b.vis.x1 - a.vis.x0) <= 1.5f && !b.right_edge && !a.left_edge) return true;
        }
        const float x_overlap = std::min(a.vis.x1, b.vis.x1) - std::max(a.vis.x0, b.vis.x0);
        if (x_overlap >= 2.0f) {
            if (std::abs(a.vis.y1 - b.vis.y0) <= 1.5f && !a.bot_edge && !b.top_edge) return true;
            if (std::abs(b.vis.y1 - a.vis.y0) <= 1.5f && !b.bot_edge && !a.top_edge) return true;
        }
        return false;
    };

    for (std::size_t start = 0; start < tiles.size(); ++start) {
        if (visited[start]) continue;
        std::vector<std::size_t> comp{start};
        visited[start] = true;
        for (std::size_t q = 0; q < comp.size(); ++q) {
            for (std::size_t j = 0; j < tiles.size(); ++j) {
                if (!visited[j] && adjacent(tiles[comp[q]], tiles[j])) {
                    visited[j] = true;
                    comp.push_back(j);
                }
            }
        }

        // Brightest fill tint in the family wins (a tile filled by 'Z' reads darker).
        Tint run_tint = tiles[comp.front()].tint;
        VisualRect bounds = tiles[comp.front()].vis;
        float sx = sprites[tiles[comp.front()].index].scale_x;
        float sy = sprites[tiles[comp.front()].index].scale_y;
        if (sx <= 0.0f) sx = 1.0f;
        if (sy <= 0.0f) sy = 1.0f;
        for (std::size_t ci : comp) {
            const ScanlineTile& t = tiles[ci];
            if (is_watermark_of(run_tint.r, run_tint.g, run_tint.b, t.tint)) run_tint = t.tint;
            bounds.x0 = std::min(bounds.x0, t.vis.x0);
            bounds.y0 = std::min(bounds.y0, t.vis.y0);
            bounds.x1 = std::max(bounds.x1, t.vis.x1);
            bounds.y1 = std::max(bounds.y1, t.vis.y1);
        }

        int box_w = 0, box_h = 0;
        int area_sum = 0;
        struct Placement {
            std::size_t sprite_idx = 0;
            int ox = 0, oy = 0;
        };
        std::vector<Placement> placed;
        placed.reserve(comp.size());
        bool layout_ok = true;
        for (std::size_t ci : comp) {
            const ScanlineTile& t = tiles[ci];
            const DialogueSpriteInput& sp = sprites[t.index];
            const int ox = static_cast<int>(std::lround((t.vis.x0 - bounds.x0) / sx));
            const int oy = static_cast<int>(std::lround((t.vis.y0 - bounds.y0) / sy));
            if (ox < 0 || oy < 0) {
                layout_ok = false;
                break;
            }
            box_w = std::max(box_w, ox + sp.w);
            box_h = std::max(box_h, oy + sp.h);
            area_sum += sp.w * sp.h;
            placed.push_back({t.index, ox, oy});
        }
        if (!layout_ok || box_w < 32 || box_h < 24 || box_w > 240 || box_h > 160 ||
            area_sum != box_w * box_h) {
            continue;
        }

        std::vector<std::uint8_t> stitched(static_cast<std::size_t>(box_w) * box_h * 4, 0);
        std::vector<std::uint8_t> filled(static_cast<std::size_t>(box_w) * box_h, 0);
        float alpha_sum = 0.0f;
        int min_oam = sprites[placed.front().sprite_idx].oam_index;
        bool overlap = false;
        for (const Placement& pl : placed) {
            const DialogueSpriteInput& sp = sprites[pl.sprite_idx];
            alpha_sum += sp.alpha;
            min_oam = std::min(min_oam, sp.oam_index);
            for (int y = 0; y < sp.h; ++y) {
                const std::size_t dst_row = static_cast<std::size_t>(pl.oy + y) * box_w + pl.ox;
                for (int x = 0; x < sp.w; ++x) {
                    if (filled[dst_row + x]) overlap = true;
                    filled[dst_row + x] = 1;
                }
                const std::uint8_t* src = sp.rgba + static_cast<std::size_t>(y) * sp.w * 4;
                std::uint8_t* dst = stitched.data() + dst_row * 4;
                std::copy(src, src + static_cast<std::size_t>(sp.w) * 4, dst);
            }
        }
        if (overlap) continue;
        if (!find_fill_tint_rect(stitched.data(), box_w, kBorderPx, kBorderPx, box_w - kBorderPx,
                                 box_h - kBorderPx, &run_tint)) {
            continue;
        }
        if (!validate_stitched_box(stitched, box_w, box_h, run_tint)) continue;

        for (const Placement& pl : placed) out.consumed[pl.sprite_idx] = true;

        const bool has_watermark = count_watermark_pixels(stitched, box_w, box_h, run_tint) >= 64;
        // Choice boxes and grey system notes (Save / Switch, Game Saved, Level Up)
        // never trigger shout shake; coloured 64 px dialogue boxes do.
        const bool can_shake = is_coloured_tint(run_tint) && box_h >= 48;

        DialoguePanel panel;
        panel.x = static_cast<int>(std::lround(bounds.x0));
        panel.y = static_cast<int>(std::lround(bounds.y0));
        panel.w = box_w;
        panel.h = box_h;
        panel.draw_x = bounds.x0;
        panel.draw_y = bounds.y0;
        panel.draw_w = bounds.x1 - bounds.x0;
        panel.draw_h = bounds.y1 - bounds.y0;
        panel.oam_index = min_oam;
        panel.alpha = alpha_sum / static_cast<float>(placed.size());
        panel.is_text_box = true;
        panel.can_shake = can_shake;
        panel.content_rgba.assign(static_cast<std::size_t>(box_w) * box_h * 4, 0);
        std::vector<std::uint8_t> text_mask(static_cast<std::size_t>(box_w) * box_h, 0);

        int panel_text_pixels = 0;
        for (int y = kBorderPx; y < box_h - kBorderPx; ++y) {
            for (int x = kBorderPx; x < box_w - kBorderPx; ++x) {
                const std::size_t idx = static_cast<std::size_t>(y) * box_w + x;
                const std::uint8_t* src = stitched.data() + idx * 4;
                if (is_foreground_pixel(src, run_tint, has_watermark)) {
                    text_mask[idx] = 1;
                    panel.content_rgba[idx * 4 + 0] = src[0];
                    panel.content_rgba[idx * 4 + 1] = src[1];
                    panel.content_rgba[idx * 4 + 2] = src[2];
                    panel.content_rgba[idx * 4 + 3] = 255;
                    ++panel_text_pixels;
                }
            }
        }

        Tint watermark{run_tint.r * 7 / 10, run_tint.g * 7 / 10, run_tint.b * 7 / 10};
        if (has_watermark) {
            build_watermark_mask(stitched, box_w, box_h, run_tint, &watermark,
                                 &panel.watermark_mask);
        } else {
            panel.watermark_mask.assign(static_cast<std::size_t>(box_w) * box_h, 0);
        }
        panel.fill_rgb = {static_cast<std::uint8_t>(run_tint.r),
                          static_cast<std::uint8_t>(run_tint.g),
                          static_cast<std::uint8_t>(run_tint.b)};
        panel.watermark_rgb = {static_cast<std::uint8_t>(watermark.r),
                               static_cast<std::uint8_t>(watermark.g),
                               static_cast<std::uint8_t>(watermark.b)};
        if (can_shake) {
            out.text_pixels += panel_text_pixels;
            out.shout = merge_shout(out.shout, classify_dialogue_shout(text_mask, box_w, box_h));
        }
        boxes.push_back({bounds, sx, sy, run_tint, can_shake});
        out.panels.push_back(std::move(panel));
    }

    // 3. Pair any adjacent metallic-framed 64x64 portrait sprite on the same row.
    for (std::size_t i = 0; i < sprites.size(); ++i) {
        if (out.consumed[i]) continue;
        const DialogueSpriteInput& sp = sprites[i];
        if (!is_dialogue_portrait_sprite(sp)) continue;
        const VisualRect pvis = visual_rect(sp);
        const auto box = std::find_if(boxes.begin(), boxes.end(), [&](const BoxRef& b) {
            return std::abs(pvis.y0 - b.vis.y0) <= 2.5f &&
                   std::abs(sp.scale_x - b.sx) <= 0.02f &&
                   std::abs(sp.scale_y - b.sy) <= 0.02f;
        });
        if (box == boxes.end()) continue;
        out.consumed[i] = true;
        DialoguePanel portrait;
        portrait.fill_rgb = {static_cast<std::uint8_t>(box->tint.r),
                             static_cast<std::uint8_t>(box->tint.g),
                             static_cast<std::uint8_t>(box->tint.b)};
        portrait.x = static_cast<int>(std::lround(pvis.x0));
        portrait.y = static_cast<int>(std::lround(pvis.y0));
        portrait.w = sp.w;
        portrait.h = sp.h;
        portrait.draw_x = pvis.x0;
        portrait.draw_y = pvis.y0;
        portrait.draw_w = pvis.x1 - pvis.x0;
        portrait.draw_h = pvis.y1 - pvis.y0;
        portrait.oam_index = sp.oam_index;
        portrait.alpha = sp.alpha;
        portrait.is_text_box = false;
        portrait.can_shake = box->can_shake;
        portrait.content_rgba.assign(
            sp.rgba, sp.rgba + static_cast<std::size_t>(sp.w) * sp.h * 4);
        out.panels.push_back(std::move(portrait));
    }

    // 4. Also modernize an area-name banner even when a choice or note box is up.
    find_area_name(sprites, out);

    if (out.panels.empty()) return out;

    // Draw higher OAM indices first so lower OAM indices sit on top as on hardware.
    std::stable_sort(out.panels.begin(), out.panels.end(),
                     [](const DialoguePanel& a, const DialoguePanel& b) {
                         return a.oam_index > b.oam_index;
                     });

    out.all_caps = (out.shout == ShoutState::Certain);
    out.active = true;
    return out;
}

DialogueShakeOutput DialogueShaker::update(const DialogueLayout& layout, bool paused) {
    DialogueShakeOutput out;
    if (!layout.active) {
        was_active_ = false;
        shouting_ = false;
        last_text_pixels_ = 0;
        steady_frames_ = 0;
        shout_frames_ = 0;
        impact_frames_ = 0;
        return out;
    }

    // A sharp drop in text pixels marks a fresh dialogue page.
    const bool new_page = !was_active_ || (layout.text_pixels + 12 < last_text_pixels_) ||
                          (layout.text_pixels == 0 && last_text_pixels_ > 0);
    if (new_page) {
        shouting_ = false;
        steady_frames_ = 0;
        shout_frames_ = 0;
        impact_frames_ = 0;
    } else if (layout.text_pixels > last_text_pixels_) {
        steady_frames_ = 0;
    } else if (!paused && layout.text_pixels > 0 && steady_frames_ < 1000u) {
        ++steady_frames_;
    }

    was_active_ = true;
    last_text_pixels_ = layout.text_pixels;

    if (layout.shout == ShoutState::None) {
        shouting_ = false;
        shout_frames_ = 0;
        impact_frames_ = 0;
        return out;
    }

    // Confirm a shout once clearly all-caps, or once a short uppercase shout
    // (e.g. "NO!") or a line ending in "!!" stops growing.
    const bool confirmed =
        layout.shout == ShoutState::Certain ||
        (layout.shout == ShoutState::Pending && steady_frames_ >= kShoutSettleFrames);
    if (!shouting_) {
        if (!confirmed) return out;
        shouting_ = true;
        shout_frames_ = 0;
        impact_frames_ = 0;
    }

    constexpr float kImpactDuration = 24.0f;  // ~0.4 s at 60 fps
    const float imp_lin = std::max(0.0f, 1.0f - static_cast<float>(impact_frames_) / kImpactDuration);
    const float imp = imp_lin * imp_lin;

    const float t = static_cast<float>(shout_frames_);
    // Multi-frequency deterministic tremor: energetic at onset (t = 0 yields a
    // clean non-zero impulse for single-frame captures too), settling into a
    // crisp sustained dialogue-box tremble while the shout stays on screen.
    const float jx = std::cos(t * 1.95f) * 0.65f + std::sin(t * 3.45f) * 0.35f;
    const float jy = std::sin(t * 2.65f + 0.7f) * 0.65f + std::cos(t * 4.15f) * 0.35f;
    out.box_dx = jx * (1.05f + 1.35f * imp);
    out.box_dy = jy * (0.55f + 0.85f * imp);

    // Brief RPG screen-shake punch on shout onset, decaying quickly to zero
    // so reading never feels dizzying.
    const float cx = std::cos(t * 1.65f) * 0.70f + std::sin(t * 2.95f) * 0.30f;
    const float cy = std::sin(t * 2.15f + 0.5f) * 0.70f + std::cos(t * 3.55f) * 0.30f;
    out.cam_dx = cx * (3.2f * imp);
    out.cam_dy = cy * (2.0f * imp);
    out.intensity = 0.45f + 0.55f * imp;

    if (!paused) {
        ++shout_frames_;
        if (impact_frames_ < 1000u) ++impact_frames_;
    }
    return out;
}

}  // namespace log2v
