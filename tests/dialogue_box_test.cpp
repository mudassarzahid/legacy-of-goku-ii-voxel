// Unit tests for dialogue shout classification, shaker timing, and structural
// detection of metallic-framed scanline boxes (render/DialogueBox).
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "render/DialogueBox.h"

namespace {

using log2v::DialogueLayout;
using log2v::DialogueShakeOutput;
using log2v::DialogueShaker;
using log2v::DialogueSpriteInput;
using log2v::ShoutState;
using log2v::analyze_dialogue;
using log2v::classify_dialogue_shout;

int failures = 0;

#define CHECK(condition)                                                         \
    do {                                                                         \
        if (!(condition)) {                                                      \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
            ++failures;                                                          \
        }                                                                        \
    } while (false)

// Minimal 10 px cap-height bitmap font matching Legacy of Goku II's dialogue font
// metrics (capitals rows 0..9, lowercase x-height 3..9, descenders 3..11,
// ascenders 'b'/'d'/'h'/'k' 0..9, 't' 1..9 w=3, 'f' 0..9 w=4, ':' dots at 3 & 9).
struct MaskCanvas {
    int w = 160, h = 64;
    std::vector<std::uint8_t> mask;

    MaskCanvas(int width = 160, int height = 64)
        : w(width), h(height), mask(static_cast<std::size_t>(width) * height, 0) {}

    void set(int x, int y) {
        if (x >= 0 && x < w && y >= 0 && y < h) mask[static_cast<std::size_t>(y) * w + x] = 1;
    }

    int draw_glyph(int x, int y, char ch) {
        auto rect = [&](int x0, int y0, int x1, int y1) {
            for (int ry = y0; ry <= y1; ++ry)
                for (int rx = x0; rx <= x1; ++rx) set(x + rx, y + ry);
        };
        if (ch == ' ') return 4;
        if (ch == ':') {
            set(x, y + 3);
            set(x, y + 9);
            return 2;
        }
        if (ch == '.') {
            set(x, y + 9);
            set(x + 1, y + 9);
            return 3;
        }
        if (ch == ',') {
            set(x, y + 9);
            set(x, y + 10);
            return 3;
        }
        if (ch == '-') {
            rect(0, 5, 3, 5);
            return 5;
        }
        if (ch == '\'') {
            rect(0, 0, 0, 2);
            return 2;
        }
        if (ch == '!') {
            rect(0, 0, 0, 6);
            set(x, y + 9);
            return 2;
        }
        if (ch == '?') {
            rect(0, 0, 3, 0);
            rect(3, 1, 3, 4);
            rect(1, 5, 2, 6);
            set(x + 1, y + 9);
            return 5;
        }
        if (ch == 'I' || ch == 'l') {
            rect(0, 0, 0, 9);
            return 2;
        }
        if (ch == 'i') {
            set(x, y + 0);
            rect(0, 3, 0, 9);
            return 2;
        }
        if (ch == 'j') {
            set(x + 1, y + 0);
            rect(1, 3, 1, 11);
            set(x, y + 11);
            return 3;
        }
        if (ch == 't') {
            rect(1, 1, 1, 9);
            rect(0, 3, 2, 3);
            return 4;
        }
        if (ch == 'f') {
            rect(1, 0, 3, 0);
            rect(1, 0, 1, 9);
            rect(0, 3, 3, 3);
            return 5;
        }
        if (ch == 'b' || ch == 'd' || ch == 'h' || ch == 'k') {
            const int stem = (ch == 'd') ? 4 : 0;
            rect(stem, 0, stem, 9);
            rect(0, 3, 4, 3);
            rect(0, 9, 4, 9);
            rect(4 - stem, 3, 4 - stem, 9);
            return 6;
        }
        if (ch == 'g' || ch == 'p' || ch == 'q' || ch == 'y') {
            rect(0, 3, 4, 3);
            rect(0, 8, 4, 8);
            rect(0, 3, 0, 8);
            rect(4, 3, 4, 11);
            rect(1, 11, 4, 11);
            return 6;
        }
        if (ch >= 'a' && ch <= 'z') {
            rect(0, 3, 4, 3);
            rect(0, 9, 4, 9);
            rect(0, 3, 0, 9);
            rect(4, 3, 4, 9);
            return 6;
        }
        if ((ch >= 'A' && ch <= 'Z') || (ch >= '0' && ch <= '9')) {
            rect(0, 0, 4, 0);
            rect(0, 9, 4, 9);
            rect(0, 0, 0, 9);
            rect(4, 0, 4, 9);
            return 6;
        }
        return 4;
    }

    int draw_text(const std::string& s) {
        int x = 8, y = 7;
        for (char ch : s) {
            if (ch == '\n') {
                x = 8;
                y += 13;
                continue;
            }
            x += draw_glyph(x, y, ch);
        }
        int count = 0;
        for (std::uint8_t v : mask) count += (v != 0);
        return count;
    }
};

DialogueLayout layout_for_text(const std::string& s) {
    MaskCanvas canvas;
    const int pixels = canvas.draw_text(s);
    DialogueLayout layout;
    layout.active = true;
    layout.text_pixels = pixels;
    layout.shout = classify_dialogue_shout(canvas.mask, canvas.w, canvas.h);
    layout.all_caps = (layout.shout == ShoutState::Certain);
    return layout;
}

bool shakes(const DialogueShakeOutput& out) {
    return out.intensity > 0.0f || std::abs(out.box_dx) > 0.0f || std::abs(out.cam_dx) > 0.0f;
}

void speaker_name_never_triggers_shout_while_typing() {
    const std::string full = "CELL: I am Cell. Your boring lives are about to get interesting.";
    DialogueShaker shaker;
    for (std::size_t len = 1; len <= full.size(); ++len) {
        const DialogueLayout layout = layout_for_text(full.substr(0, len));
        for (int f = 0; f < 4; ++f) {
            CHECK(!shakes(shaker.update(layout, false)));
        }
    }
    // Wait long after typing finishes: mixed-case sentence still never shakes.
    const DialogueLayout done = layout_for_text(full);
    for (int f = 0; f < 30; ++f) CHECK(!shakes(shaker.update(done, false)));
}

void names_with_spaces_dots_digits_and_hyphens_are_ignored() {
    for (const char* line : {
             "ANDROID 18: You are finished.",
             "DR. BRIEF: Come take a look at this.",
             "KING KAI: Listen closely, Goku.",
             "CHI-CHI: Dinner is ready!",
         }) {
        const std::string s(line);
        DialogueShaker shaker;
        for (std::size_t len = 1; len <= s.size(); ++len) {
            const DialogueLayout layout = layout_for_text(s.substr(0, len));
            for (int f = 0; f < 4; ++f) CHECK(!shakes(shaker.update(layout, false)));
        }
        const DialogueLayout done = layout_for_text(s);
        CHECK(done.shout == ShoutState::None);
        for (int f = 0; f < 30; ++f) CHECK(!shakes(shaker.update(done, false)));
    }
}

void real_shout_after_speaker_name_shakes_once_at_onset() {
    const std::string s = "CHI-CHI: GOHAN!!!!";
    DialogueShaker shaker;
    int onset_peaks = 0;
    bool shook = false;
    for (std::size_t len = 1; len <= s.size(); ++len) {
        const DialogueLayout layout = layout_for_text(s.substr(0, len));
        // Before any spoken text after ':' is up, it must never shake.
        for (int f = 0; f < 4; ++f) {
            const DialogueShakeOutput out = shaker.update(layout, false);
            if (len <= 9) CHECK(!shakes(out));
            if (out.intensity > 0.9f && !shook) {
                ++onset_peaks;
                shook = true;
            }
        }
    }
    CHECK(shook);
    CHECK(onset_peaks == 1);
    // Sustained frames decay camera shake cleanly to zero without re-triggering.
    const DialogueLayout done = layout_for_text(s);
    DialogueShakeOutput last{};
    for (int f = 0; f < 40; ++f) last = shaker.update(done, false);
    CHECK(std::abs(last.cam_dx) < 0.01f && std::abs(last.cam_dy) < 0.01f);
}

void short_one_word_shout_shakes_once_settled() {
    for (const char* line : {"GOHAN: NO!", "NO!"}) {
        const std::string s(line);
        DialogueShaker shaker;
        for (std::size_t len = 1; len <= s.size(); ++len) {
            const DialogueLayout layout = layout_for_text(s.substr(0, len));
            for (int f = 0; f < 3; ++f) CHECK(!shakes(shaker.update(layout, false)));
        }
        const DialogueLayout done = layout_for_text(s);
        CHECK(done.shout == ShoutState::Pending);
        bool shook = false;
        float max_cam = 0.0f;
        for (int f = 0; f < 30; ++f) {
            const DialogueShakeOutput out = shaker.update(done, false);
            if (shakes(out)) shook = true;
            max_cam = std::max(max_cam, std::abs(out.cam_dx));
        }
        CHECK(shook);
        CHECK(max_cam > 1.0f);
    }
}

void closing_exclamation_marks_shake_once_settled() {
    for (const char* line : {"You monster!!!", "HERCULE: Have a good one!!"}) {
        const std::string s(line);
        DialogueShaker shaker;
        for (std::size_t len = 1; len <= s.size(); ++len) {
            const DialogueLayout layout = layout_for_text(s.substr(0, len));
            for (int f = 0; f < 3; ++f) CHECK(!shakes(shaker.update(layout, false)));
        }
        const DialogueLayout done = layout_for_text(s);
        bool shook = false;
        for (int f = 0; f < 30; ++f) shook = shakes(shaker.update(done, false)) || shook;
        CHECK(shook);
    }
    // One mark is an ordinary sentence, and marks inside the text do not end it.
    for (const char* line : {"We have to lead them away!", "Oh yeah!!!  I still got the moves."}) {
        CHECK(layout_for_text(line).shout == ShoutState::None);
    }
}

void continued_page_without_name_counts_as_a_whole() {
    CHECK(layout_for_text("I have been waiting for you.").shout == ShoutState::None);
    CHECK(layout_for_text("I'll be right there.").shout == ShoutState::None);
    CHECK(layout_for_text("STOP RIGHT THERE!").shout == ShoutState::Certain);

    // Transition from a mixed page to a continued shout page shakes on the new page.
    DialogueShaker shaker;
    const DialogueLayout page1 = layout_for_text("CELL: Let us begin our little game.");
    for (int f = 0; f < 25; ++f) CHECK(!shakes(shaker.update(page1, false)));
    const DialogueLayout page2 = layout_for_text("GET READY TO DIE!");
    const DialogueShakeOutput onset = shaker.update(page2, false);
    CHECK(shakes(onset) && std::abs(onset.cam_dx) > 1.0f);
}

// Helper to synthesize a metallic-framed scanline box RGBA canvas.
std::vector<std::uint8_t> make_box_rgba(int w, int h, std::array<std::uint8_t, 3> fill,
                                        bool with_watermark, std::array<std::uint8_t, 3> wm) {
    std::vector<std::uint8_t> img(static_cast<std::size_t>(w) * h * 4, 0);
    auto set = [&](int x, int y, std::uint8_t r, std::uint8_t g, std::uint8_t b) {
        const std::size_t i = (static_cast<std::size_t>(y) * w + x) * 4;
        img[i + 0] = r;
        img[i + 1] = g;
        img[i + 2] = b;
        img[i + 3] = 255;
    };
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (x < 3 || x >= w - 3 || y < 3 || y >= h - 3) {
                set(x, y, 197, 197, 197);
            } else if ((y & 1) == 0) {
                set(x, y, 0, 0, 0);
            } else if (with_watermark && x >= 40 && x < 100 && y >= 12 && y < h - 12) {
                set(x, y, wm[0], wm[1], wm[2]);
            } else {
                set(x, y, fill[0], fill[1], fill[2]);
            }
        }
    }
    return img;
}

std::vector<std::uint8_t> slice_rgba(const std::vector<std::uint8_t>& full, int fw, int x0, int y0,
                                     int sw, int sh) {
    std::vector<std::uint8_t> out(static_cast<std::size_t>(sw) * sh * 4, 0);
    for (int y = 0; y < sh; ++y) {
        const std::uint8_t* src = full.data() + (static_cast<std::size_t>(y0 + y) * fw + x0) * 4;
        std::copy(src, src + static_cast<std::size_t>(sw) * 4,
                  out.data() + static_cast<std::size_t>(y) * sw * 4);
    }
    return out;
}

void multi_row_grey_choice_box_keeps_orange_text_and_red_markers() {
    constexpr int kW = 144, kH = 40;
    std::vector<std::uint8_t> box = make_box_rgba(kW, kH, {90, 90, 90}, false, {65, 65, 65});
    auto set = [&](int x, int y, std::uint8_t r, std::uint8_t g, std::uint8_t b) {
        const std::size_t i = (static_cast<std::size_t>(y) * kW + x) * 4;
        box[i + 0] = r;
        box[i + 1] = g;
        box[i + 2] = b;
        box[i + 3] = 255;
    };
    // Paint red/yellow marker balls (including bright yellow highlights) and orange/white text.
    for (int y = 10; y < 18; ++y) {
        for (int x = 10; x < 18; ++x) set(x, y, 255, 74, 74);
        for (int x = 126; x < 134; ++x) set(x, y, 255, 74, 74);
    }
    set(13, 12, 255, 255, 123);
    set(14, 12, 255, 115, 115);
    set(129, 12, 255, 255, 123);
    for (int y = 9; y < 17; ++y)
        for (int x = 56; x < 88; ++x) set(x, y, 255, 148, 24);
    for (int y = 24; y < 32; ++y)
        for (int x = 28; x < 116; ++x) set(x, y, 255, 255, 255);

    // Split into the game's 2D OAM grid (4x 32x32 + 16x32 over 4x 32x8 + 16x8).
    std::vector<std::vector<std::uint8_t>> tiles;
    std::vector<DialogueSpriteInput> sprites;
    const int xs[] = {0, 32, 64, 96, 128};
    const int ws[] = {32, 32, 32, 32, 16};
    const int ys[] = {0, 32};
    const int hs[] = {32, 8};
    int oam = 0;
    for (int r = 0; r < 2; ++r) {
        for (int c = 0; c < 5; ++c) {
            tiles.push_back(slice_rgba(box, kW, xs[c], ys[r], ws[c], hs[r]));
            sprites.push_back({48 + xs[c], 112 + ys[r], ws[c], hs[r], 1.0f, 1.0f, oam++, 1.0f,
                               nullptr});
        }
    }
    for (std::size_t i = 0; i < sprites.size(); ++i) sprites[i].rgba = tiles[i].data();

    const DialogueLayout layout = analyze_dialogue(sprites);
    CHECK(layout.active);
    CHECK(layout.panels.size() == 1);
    CHECK(!layout.panels[0].can_shake);
    CHECK(layout.shout == ShoutState::None);
    CHECK(layout.panels[0].w == kW && layout.panels[0].h == kH);
    CHECK(layout.panels[0].fill_rgb == (std::array<std::uint8_t, 3>{90, 90, 90}));

    // Verify no watermark, and both orange chosen text and red markers survived intact.
    int wm_nonzero = 0, orange_px = 0, red_px = 0, white_px = 0;
    for (std::uint8_t v : layout.panels[0].watermark_mask) wm_nonzero += (v != 0);
    for (std::size_t i = 0; i < layout.panels[0].content_rgba.size(); i += 4) {
        const auto* p = layout.panels[0].content_rgba.data() + i;
        if (p[3] < 128) continue;
        if (p[0] == 255 && p[1] == 148 && p[2] == 24) ++orange_px;
        if (p[0] == 255 && p[1] == 74 && p[2] == 74) ++red_px;
        if (p[0] == 255 && p[1] == 255 && p[2] == 255) ++white_px;
    }
    CHECK(wm_nonzero == 0);
    CHECK(orange_px > 200);
    CHECK(red_px > 100);
    CHECK(white_px > 500);
}

void grey_system_box_keeps_watermark_and_never_shakes() {
    constexpr int kW = 160, kH = 64;
    std::vector<std::uint8_t> box = make_box_rgba(kW, kH, {90, 90, 90}, true, {65, 65, 65});
    // Paint ALL-CAPS text inside the grey box: still must not trigger shout shake.
    MaskCanvas text(kW, kH);
    text.draw_text("LEVEL UP!");
    for (int y = 3; y < kH - 3; ++y) {
        for (int x = 3; x < kW - 3; ++x) {
            if (text.mask[static_cast<std::size_t>(y) * kW + x]) {
                const std::size_t i = (static_cast<std::size_t>(y) * kW + x) * 4;
                box[i + 0] = box[i + 1] = box[i + 2] = box[i + 3] = 255;
            }
        }
    }

    // Affine-scaled 0.75x strip of 5x 32x64 sprites (mid zoom-in).
    constexpr float kScale = 0.75f;
    std::vector<std::vector<std::uint8_t>> tiles;
    std::vector<DialogueSpriteInput> sprites;
    for (int c = 0; c < 5; ++c) {
        tiles.push_back(slice_rgba(box, kW, c * 32, 0, 32, 64));
        // Visual x0 = x + 0.5 * (32 - 32*0.75) = x + 4; step visual x0 by 24 px.
        const int x = 56 + c * 24;
        sprites.push_back({x, 48, 32, 64, kScale, kScale, c, 1.0f, nullptr});
    }
    for (std::size_t i = 0; i < sprites.size(); ++i) sprites[i].rgba = tiles[i].data();

    const DialogueLayout layout = analyze_dialogue(sprites);
    CHECK(layout.active);
    CHECK(layout.panels.size() == 1);
    CHECK(!layout.panels[0].can_shake);
    CHECK(layout.shout == ShoutState::None);
    CHECK(std::abs(layout.panels[0].draw_w - kW * kScale) < 1.0f);
    CHECK(std::abs(layout.panels[0].draw_h - kH * kScale) < 1.0f);
    int wm_nonzero = 0;
    for (std::uint8_t v : layout.panels[0].watermark_mask) wm_nonzero += (v > 128);
    CHECK(wm_nonzero > 500);
}

void simultaneous_area_banner_and_choice_box_keep_oam_order() {
    // 240x16 blue area banner (higher OAM index, drawn behind) + 144x40 grey choice box (lower OAM index, on top).
    std::vector<std::vector<std::uint8_t>> tiles;
    std::vector<DialogueSpriteInput> sprites;

    constexpr int kW = 144, kH = 40;
    std::vector<std::uint8_t> box = make_box_rgba(kW, kH, {90, 90, 90}, false, {65, 65, 65});
    for (int r = 0; r < 2; ++r) {
        const int ys[] = {0, 32}, hs[] = {32, 8};
        const int xs[] = {0, 32, 64, 96, 128}, ws[] = {32, 32, 32, 32, 16};
        for (int c = 0; c < 5; ++c) {
            tiles.push_back(slice_rgba(box, kW, xs[c], ys[r], ws[c], hs[r]));
            sprites.push_back({48 + xs[c], 112 + ys[r], ws[c], hs[r], 1.0f, 1.0f,
                               static_cast<int>(sprites.size()), 1.0f, nullptr});
        }
    }

    // Build 240x16 banner (7x 32x16 + 16x16 at y=128) with OAM indices 20..27.
    for (int c = 0; c < 8; ++c) {
        const int bw = (c < 7) ? 32 : 16;
        std::vector<std::uint8_t> seg(static_cast<std::size_t>(bw) * 16 * 4, 0);
        for (int y = 0; y < 16; ++y) {
            for (int x = 0; x < bw; ++x) {
                const std::size_t i = (static_cast<std::size_t>(y) * bw + x) * 4;
                if (y <= 1 || y >= 14) {
                    seg[i + 0] = seg[i + 1] = seg[i + 2] = 197;
                } else if ((y & 1) == 0) {
                    seg[i + 0] = seg[i + 1] = seg[i + 2] = 0;
                } else {
                    seg[i + 0] = 32;
                    seg[i + 1] = 98;
                    seg[i + 2] = 172;
                }
                seg[i + 3] = 255;
            }
        }
        tiles.push_back(std::move(seg));
        sprites.push_back({c * 32, 128, bw, 16, 1.0f, 1.0f, 20 + c, 1.0f, nullptr});
    }
    for (std::size_t i = 0; i < sprites.size(); ++i) sprites[i].rgba = tiles[i].data();

    const DialogueLayout layout = analyze_dialogue(sprites);
    CHECK(layout.active);
    CHECK(layout.panels.size() == 2);
    // Banner (OAM 20) must be drawn BEFORE the choice box (OAM 0) so the choice box sits on top.
    CHECK(layout.panels[0].w == 240 && layout.panels[0].h == 16);
    CHECK(layout.panels[1].w == 144 && layout.panels[1].h == 40);
}

}  // namespace

int main() {
    speaker_name_never_triggers_shout_while_typing();
    names_with_spaces_dots_digits_and_hyphens_are_ignored();
    real_shout_after_speaker_name_shakes_once_at_onset();
    short_one_word_shout_shakes_once_settled();
    closing_exclamation_marks_shake_once_settled();
    continued_page_without_name_counts_as_a_whole();
    multi_row_grey_choice_box_keeps_orange_text_and_red_markers();
    grey_system_box_keeps_watermark_and_never_shakes();
    simultaneous_area_banner_and_choice_box_keep_oam_order();
    std::printf("dialogue_box_test: %s\n", failures ? "FAILED" : "ok");
    return failures ? 1 : 0;
}
