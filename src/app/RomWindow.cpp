#include "app/RomWindow.h"

#include <SDL.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <utility>
#include <vector>

#include "app/FileDialog.h"
#include "console/ConsoleFont.h"
#include "core/Path.h"
#include "core/Png.h"

namespace log2v {
namespace {

constexpr int kWinW = 640;
constexpr int kWinH = 440;
constexpr int kScale = 2;  // drawn twice as large, for sharp text on every display
constexpr int kCanvasW = kWinW * kScale;
constexpr int kCanvasH = kWinH * kScale;

struct Rgba {
    std::uint8_t r, g, b, a;
};

struct Rect {
    int x = 0, y = 0, w = 0, h = 0;
    bool contains(int px, int py) const { return px >= x && px < x + w && py >= y && py < y + h; }
};

enum class SetupMode {
    Prompt,
    Missing,
    Refused,
    Modified,
    Accepted,
};

struct SetupState {
    SetupMode mode = SetupMode::Prompt;
    std::string missing;
    std::string current;
    RomVerdict verdict;
    bool hover_drop = false;
    bool hover_choose = false;
    bool hover_other = false;
    bool hover_anyway = false;
    Rect drop_rect{72, 152, 1136, 304};
    Rect choose_btn{460, 380, 360, 56};
    Rect other_btn{340, 704, 280, 54};
    Rect anyway_btn{660, 704, 280, 54};
};

std::size_t next_utf8(const std::string& text, std::size_t i) {
    if (i >= text.size()) return text.size();
    ++i;
    while (i < text.size() && (static_cast<unsigned char>(text[i]) & 0xC0u) == 0x80u) ++i;
    return i;
}

int text_pixel_width(const std::string& text, int font_scale) {
    int chars = 0;
    for (std::size_t i = 0; i < text.size(); i = next_utf8(text, i)) ++chars;
    if (chars == 0) return 0;
    return chars * console_font::kAdvance * font_scale - font_scale;
}

std::vector<std::string> wrap_lines(const std::string& text, int max_px, int font_scale) {
    const int advance = console_font::kAdvance * font_scale;
    const std::size_t cols = static_cast<std::size_t>(std::max(8, max_px / std::max(1, advance)));
    std::vector<std::string> lines;
    std::string line;
    std::size_t count = 0;
    auto push = [&] {
        while (!line.empty() && line.back() == ' ') line.pop_back();
        lines.push_back(line);
        line.clear();
        count = 0;
    };
    for (std::size_t i = 0; i < text.size();) {
        const std::size_t nxt = next_utf8(text, i);
        const std::string ch = text.substr(i, nxt - i);
        if (ch == "\n") {
            push();
            i = nxt;
            continue;
        }
        if (count + 1 > cols) {
            const std::size_t space = line.find_last_of(' ');
            if (space != std::string::npos && space > 0) {
                std::string tail = line.substr(space + 1);
                line.resize(space);
                push();
                line = tail;
                count = tail.size();
            } else {
                push();
            }
        }
        line += ch;
        ++count;
        i = nxt;
    }
    if (!line.empty() || lines.empty()) push();
    return lines;
}

std::string ellipsize_middle(const std::string& text, std::size_t max_chars) {
    if (text.size() <= max_chars || max_chars < 10) return text;
    const std::size_t left = (max_chars - 3) / 2;
    const std::size_t right = max_chars - 3 - left;
    return text.substr(0, left) + "..." + text.substr(text.size() - right);
}

class Canvas {
public:
    Canvas(std::vector<std::uint8_t>& px, int w, int h) : px_(px), w_(w), h_(h) {}

    void blend_px(int x, int y, Rgba c, float alpha = 1.0f) {
        if (x < 0 || y < 0 || x >= w_ || y >= h_) return;
        const float a = (static_cast<float>(c.a) / 255.0f) * std::clamp(alpha, 0.0f, 1.0f);
        if (a <= 0.0f) return;
        std::uint8_t* p = px_.data() + (static_cast<std::size_t>(y) * w_ + x) * 4;
        if (a >= 0.999f) {
            p[0] = c.r;
            p[1] = c.g;
            p[2] = c.b;
            p[3] = 255;
            return;
        }
        const float inv = 1.0f - a;
        p[0] = static_cast<std::uint8_t>(std::lround(c.r * a + p[0] * inv));
        p[1] = static_cast<std::uint8_t>(std::lround(c.g * a + p[1] * inv));
        p[2] = static_cast<std::uint8_t>(std::lround(c.b * a + p[2] * inv));
        p[3] = 255;
    }

    void gradient_bg(Rgba top, Rgba bottom) {
        for (int y = 0; y < h_; ++y) {
            const float t = static_cast<float>(y) / static_cast<float>(std::max(1, h_ - 1));
            const std::uint8_t r = static_cast<std::uint8_t>(std::lround(top.r + (bottom.r - top.r) * t));
            const std::uint8_t g = static_cast<std::uint8_t>(std::lround(top.g + (bottom.g - top.g) * t));
            const std::uint8_t b = static_cast<std::uint8_t>(std::lround(top.b + (bottom.b - top.b) * t));
            std::uint8_t* row = px_.data() + static_cast<std::size_t>(y) * w_ * 4;
            for (int x = 0; x < w_; ++x) {
                row[x * 4 + 0] = r;
                row[x * 4 + 1] = g;
                row[x * 4 + 2] = b;
                row[x * 4 + 3] = 255;
            }
        }
    }

    void fill_rect(int x, int y, int w, int h, Rgba c) {
        const int x0 = std::max(0, x), y0 = std::max(0, y);
        const int x1 = std::min(w_, x + w), y1 = std::min(h_, y + h);
        for (int yy = y0; yy < y1; ++yy) {
            for (int xx = x0; xx < x1; ++xx) blend_px(xx, yy, c);
        }
    }

    // Signed-distance rounded rectangle with 1px anti-aliased edge and optional border.
    void round_rect(Rect rect, int radius, Rgba fill, Rgba border, int border_px, bool dashed = false) {
        const float r = static_cast<float>(std::min({radius, rect.w / 2, rect.h / 2}));
        const float cx = rect.x + rect.w * 0.5f;
        const float cy = rect.y + rect.h * 0.5f;
        const float hx = rect.w * 0.5f - r;
        const float hy = rect.h * 0.5f - r;
        const int x0 = std::max(0, rect.x - 1), y0 = std::max(0, rect.y - 1);
        const int x1 = std::min(w_, rect.x + rect.w + 1), y1 = std::min(h_, rect.y + rect.h + 1);
        for (int y = y0; y < y1; ++y) {
            for (int x = x0; x < x1; ++x) {
                const float dx = std::max(std::fabs((x + 0.5f) - cx) - hx, 0.0f);
                const float dy = std::max(std::fabs((y + 0.5f) - cy) - hy, 0.0f);
                const float dist = std::sqrt(dx * dx + dy * dy) - r;
                if (dist > 0.75f) continue;
                const float cov = std::clamp(0.5f - dist, 0.0f, 1.0f);
                if (fill.a > 0) blend_px(x, y, fill, cov);
                if (border_px > 0 && border.a > 0 && dist >= -static_cast<float>(border_px) - 0.5f) {
                    bool draw_border = true;
                    if (dashed) {
                        const bool horiz = std::min(std::abs(y - rect.y), std::abs(y - (rect.y + rect.h))) <=
                                           border_px + 2;
                        const int along = horiz ? (x - rect.x) : (y - rect.y);
                        draw_border = ((along / 16) % 2) == 0;
                    }
                    if (draw_border) {
                        const float inner = std::clamp(dist + static_cast<float>(border_px) + 0.5f, 0.0f, 1.0f);
                        blend_px(x, y, border, cov * inner);
                    }
                }
            }
        }
    }

    void glyph(int x, int y, char ch, int scale, Rgba c) {
        const console_font::Glyph& g = console_font::glyph(ch);
        for (int row = 0; row < console_font::kHeight; ++row) {
            for (int col = 0; col < console_font::kWidth; ++col) {
                if ((g.rows[row] & (1u << (console_font::kWidth - 1 - col))) == 0) continue;
                fill_rect(x + col * scale, y + row * scale, scale, scale, c);
            }
        }
    }

    void text(int x, int y, const std::string& str, int scale, Rgba c, bool shadow = false) {
        const int advance = console_font::kAdvance * scale;
        const Rgba sh{0, 0, 0, 120};
        for (std::size_t i = 0; i < str.size();) {
            const std::size_t nxt = next_utf8(str, i);
            const unsigned char byte = static_cast<unsigned char>(str[i]);
            const char ch = (nxt - i == 1 && byte >= 32 && byte < 127) ? static_cast<char>(byte) : '?';
            if (shadow) glyph(x + scale / 2 + 1, y + scale / 2 + 1, ch, scale, sh);
            glyph(x, y, ch, scale, c);
            x += advance;
            i = nxt;
        }
    }

    void text_centered(int cx, int y, const std::string& str, int scale, Rgba c, bool shadow = false) {
        const int w = text_pixel_width(str, scale);
        text(cx - w / 2, y, str, scale, c, shadow);
    }

private:
    std::vector<std::uint8_t>& px_;
    int w_, h_;
};

void draw_cartridge_icon(Canvas& canvas, int cx, int top_y, bool hovered) {
    const Rgba body = hovered ? Rgba{70, 96, 140, 255} : Rgba{54, 72, 104, 255};
    const Rgba rim = hovered ? Rgba{122, 162, 224, 255} : Rgba{92, 118, 160, 255};
    const Rgba label = hovered ? Rgba{36, 52, 78, 255} : Rgba{28, 39, 58, 255};
    const Rgba accent{230, 168, 52, 255};
    // Minimalist cartridge silhouette (geometric rectangles only, no game art).
    canvas.round_rect({cx - 38, top_y, 76, 54}, 8, body, rim, 2);
    canvas.fill_rect(cx - 28, top_y + 8, 56, 6, rim);
    canvas.round_rect({cx - 24, top_y + 20, 48, 24}, 4, label, rim, 1);
    canvas.fill_rect(cx - 16, top_y + 28, 32, 4, accent);
    canvas.fill_rect(cx - 10, top_y + 35, 20, 3, rim);
}

void draw_button(Canvas& canvas, Rect rect, const std::string& label, Rgba fill, Rgba border, Rgba text_color) {
    canvas.round_rect(rect, 12, fill, border, 2);
    const int scale = 2;
    const int text_h = console_font::kHeight * scale;
    canvas.text_centered(rect.x + rect.w / 2, rect.y + (rect.h - text_h) / 2, label, scale, text_color, true);
}

void render_setup_canvas(const SetupState& state, std::vector<std::uint8_t>& pixels) {
    pixels.assign(static_cast<std::size_t>(kCanvasW) * kCanvasH * 4, 255);
    Canvas canvas(pixels, kCanvasW, kCanvasH);

    // Backdrop and top accent bar.
    canvas.gradient_bg({19, 26, 40, 255}, {11, 15, 24, 255});
    canvas.fill_rect(0, 0, kCanvasW, 6, {230, 166, 48, 255});

    // Title and intro line.
    canvas.text_centered(kCanvasW / 2, 42, "Legacy of Goku II - Voxel", 5, {242, 246, 252, 255}, true);
    canvas.text_centered(kCanvasW / 2, 102, "Choose your own copy of the game once.", 3, {158, 174, 198, 255});

    // Interactive drop zone.
    const bool drop_lit = state.hover_drop || state.hover_choose;
    const Rgba drop_fill = drop_lit ? Rgba{28, 39, 59, 255} : Rgba{21, 30, 46, 255};
    const Rgba drop_border = drop_lit ? Rgba{118, 164, 232, 255} : Rgba{74, 98, 138, 255};
    canvas.round_rect(state.drop_rect, 20, drop_fill, drop_border, 3, true);
    draw_cartridge_icon(canvas, kCanvasW / 2, state.drop_rect.y + 24, drop_lit);

    canvas.text_centered(kCanvasW / 2, state.drop_rect.y + 98,
                         "Drop your .gba file here, or click", 3, {240, 245, 252, 255}, true);
    canvas.text_centered(kCanvasW / 2, state.drop_rect.y + 146,
                         "The USA and the European version work.",
                         2, {164, 180, 204, 255});
    canvas.text_centered(kCanvasW / 2, state.drop_rect.y + 174,
                         "The file's own name does not matter.", 2, {136, 152, 176, 255});

    const Rgba btn_fill = state.hover_choose ? Rgba{62, 128, 245, 255} : Rgba{46, 108, 224, 255};
    draw_button(canvas, state.choose_btn, "Choose .gba file...", btn_fill, {126, 174, 252, 255},
                {255, 255, 255, 255});

    // Outcome / status card.
    const Rect card{72, 488, 1136, 300};
    Rgba card_fill{19, 26, 39, 255};
    Rgba card_border{54, 70, 96, 255};
    Rgba badge_color{148, 170, 202, 255};
    std::string heading = "STATUS";
    std::vector<std::pair<std::string, Rgba>> body;

    const int text_room = card.w - 64;
    auto push_wrapped = [&](const std::string& text, Rgba color, int max_lines) {
        int added = 0;
        for (const std::string& line : wrap_lines(text, text_room, 2)) {
            if (added >= max_lines) break;
            body.emplace_back(line, color);
            ++added;
        }
    };

    switch (state.mode) {
        case SetupMode::Prompt:
            heading = "READY";
            body.emplace_back("Waiting for your .gba file.", Rgba{220, 229, 242, 255});
            body.emplace_back("It is only read, and stays where it is.", Rgba{152, 168, 192, 255});
            if (!state.current.empty()) {
                body.emplace_back("Current ROM: " + ellipsize_middle(state.current, 70),
                                  Rgba{126, 152, 186, 255});
            }
            break;
        case SetupMode::Missing:
            card_fill = {42, 32, 18, 255};
            card_border = {202, 140, 44, 255};
            badge_color = {246, 192, 86, 255};
            heading = "REMEMBERED ROM NOT FOUND";
            push_wrapped("The remembered ROM file is missing:", Rgba{248, 232, 200, 255}, 2);
            push_wrapped(ellipsize_middle(state.missing, 76), Rgba{246, 198, 110, 255}, 2);
            push_wrapped("Drop your .gba file or click above to choose it again.", Rgba{204, 180, 140, 255}, 2);
            break;
        case SetupMode::Refused:
            card_fill = {44, 21, 25, 255};
            card_border = {196, 76, 86, 255};
            badge_color = {255, 134, 144, 255};
            heading = "FILE REFUSED";
            push_wrapped(state.verdict.summary, Rgba{252, 228, 230, 255}, 2);
            push_wrapped(state.verdict.detail, Rgba{218, 164, 170, 255}, 2);
            if (!state.verdict.path.empty()) {
                const std::string name = utf8_string(fs_path(state.verdict.path).filename());
                push_wrapped("File: " + ellipsize_middle(name, 72), Rgba{174, 130, 136, 255}, 1);
            }
            break;
        case SetupMode::Modified:
            card_fill = {42, 31, 17, 255};
            card_border = {214, 148, 46, 255};
            badge_color = {255, 202, 102, 255};
            heading = "UNVERIFIED DUMP";
            push_wrapped(state.verdict.summary, Rgba{255, 240, 214, 255}, 2);
            push_wrapped(state.verdict.detail, Rgba{218, 190, 144, 255}, 2);
            break;
        case SetupMode::Accepted:
            card_fill = {18, 41, 29, 255};
            card_border = {62, 168, 107, 255};
            badge_color = {107, 224, 155, 255};
            heading = "ROM ACCEPTED";
            push_wrapped(state.verdict.summary, Rgba{227, 250, 236, 255}, 2);
            push_wrapped(state.verdict.detail, Rgba{163, 212, 183, 255}, 2);
            body.emplace_back("Starting game...", Rgba{130, 228, 170, 255});
            break;
    }

    canvas.round_rect(card, 16, card_fill, card_border, 2);
    canvas.text(card.x + 32, card.y + 24, heading, 2, badge_color, true);
    canvas.fill_rect(card.x + 32, card.y + 52, card.w - 64, 2,
                     {card_border.r, card_border.g, card_border.b, 110});

    int y = card.y + 72;
    for (const auto& [line, color] : body) {
        canvas.text(card.x + 32, y, line, 2, color);
        y += 32;
    }

    if (state.mode == SetupMode::Modified) {
        const Rgba other_fill = state.hover_other ? Rgba{58, 72, 98, 255} : Rgba{42, 54, 74, 255};
        const Rgba anyway_fill = state.hover_anyway ? Rgba{222, 148, 34, 255} : Rgba{194, 126, 24, 255};
        draw_button(canvas, state.other_btn, "Choose another", other_fill, {112, 134, 168, 255},
                    {236, 242, 250, 255});
        draw_button(canvas, state.anyway_btn, "Play anyway", anyway_fill, {252, 206, 114, 255},
                    {255, 255, 255, 255});
    }

    canvas.text_centered(kCanvasW / 2, 824,
                         "Esc: quit   Enter: choose file   Drop a .gba file anywhere",
                         2, {114, 130, 154, 255});
}

bool write_capture_file(const std::string& path, const std::vector<std::uint8_t>& rgba, int w, int h) {
    const std::filesystem::path p = fs_path(path);
    std::error_code ec;
    if (p.has_parent_path()) std::filesystem::create_directories(p.parent_path(), ec);
    if (path.size() > 4 && path.compare(path.size() - 4, 4, ".png") == 0) {
        return write_png(path, rgba.data(), w, h, false);
    }
    std::FILE* f = open_file(path, "wb");
    if (!f) return false;
    std::fprintf(f, "P6\n%d %d\n255\n", w, h);
    std::vector<std::uint8_t> row(static_cast<std::size_t>(w) * 3);
    for (int y = 0; y < h; ++y) {
        const std::uint8_t* src = rgba.data() + static_cast<std::size_t>(y) * w * 4;
        for (int x = 0; x < w; ++x) {
            row[static_cast<std::size_t>(x) * 3 + 0] = src[x * 4 + 0];
            row[static_cast<std::size_t>(x) * 3 + 1] = src[x * 4 + 1];
            row[static_cast<std::size_t>(x) * 3 + 2] = src[x * 4 + 2];
        }
        std::fwrite(row.data(), 1, row.size(), f);
    }
    std::fclose(f);
    return true;
}

void show_verdict(SetupState* state, const RomVerdict& verdict) {
    state->verdict = verdict;
    state->mode = verdict.accepted() ? SetupMode::Accepted : verdict.can_play_anyway() ? SetupMode::Modified : SetupMode::Refused;
}

SetupState first_state(const RomQuestion& question) {
    SetupState state;
    state.current = question.current;
    state.missing = question.missing;
    if (!question.missing.empty()) state.mode = SetupMode::Missing;
    if (question.verdict) show_verdict(&state, *question.verdict);
    return state;
}

class RomWindow {
public:
    RomWindow(const SetupState& state, bool hidden) : state_(state) {
        SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "1");
        window_ = SDL_CreateWindow("Legacy of Goku II - Voxel", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED, kWinW, kWinH,
                                   SDL_WINDOW_ALLOW_HIGHDPI | (hidden ? SDL_WINDOW_HIDDEN : 0));
        if (!window_) return;
        renderer_ = SDL_CreateRenderer(window_, -1, SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC);
        if (!renderer_) renderer_ = SDL_CreateRenderer(window_, -1, SDL_RENDERER_SOFTWARE);
        if (renderer_) texture_ = SDL_CreateTexture(renderer_, SDL_PIXELFORMAT_ABGR8888, SDL_TEXTUREACCESS_STREAMING, kCanvasW, kCanvasH);
    }
    ~RomWindow() {
        if (texture_) SDL_DestroyTexture(texture_);
        if (renderer_) SDL_DestroyRenderer(renderer_);
        if (window_) SDL_DestroyWindow(window_);
    }
    RomWindow(const RomWindow&) = delete;
    RomWindow& operator=(const RomWindow&) = delete;

    RememberedRom run() {
        if (!texture_) {
            std::fprintf(stderr, "[setup] no window: %s\n", SDL_GetError());
            return {};
        }
        redraw();
        if (state_.mode == SetupMode::Accepted) accept(false);
        while (!done_) {
            SDL_Event event;
            if (SDL_WaitEventTimeout(&event, 50)) on_event(event);
        }
        return choice_;
    }

private:
    void redraw() {
        render_setup_canvas(state_, pixels_);
        SDL_UpdateTexture(texture_, nullptr, pixels_.data(), kCanvasW * 4);
        SDL_RenderClear(renderer_);
        SDL_RenderCopy(renderer_, texture_, nullptr, nullptr);
        SDL_RenderPresent(renderer_);
    }

    void on_event(const SDL_Event& event) {
        switch (event.type) {
            case SDL_QUIT: done_ = true; break;
            case SDL_WINDOWEVENT: redraw(); break;
            case SDL_DROPFILE:
                if (event.drop.file) {
                    look_at(event.drop.file);
                    SDL_free(event.drop.file);
                }
                break;
            case SDL_MOUSEMOTION: hover(event.motion.x, event.motion.y); break;
            case SDL_MOUSEBUTTONDOWN:
                if (event.button.button != SDL_BUTTON_LEFT) break;
                hover(event.button.x, event.button.y);
                if (state_.hover_anyway) accept(true);
                else if (state_.hover_drop || state_.hover_other) look_at(pick_rom_file(window_));
                break;
            case SDL_KEYDOWN:
                if (event.key.keysym.sym == SDLK_ESCAPE) done_ = true;
                else if (event.key.keysym.sym == SDLK_RETURN && !event.key.repeat) look_at(pick_rom_file(window_));
                break;
            default: break;
        }
    }

    void hover(int x, int y) {
        int w = kWinW, h = kWinH;
        SDL_GetWindowSize(window_, &w, &h);
        const int cx = x * kCanvasW / std::max(1, w), cy = y * kCanvasH / std::max(1, h);
        const bool two_buttons = state_.mode == SetupMode::Modified;
        const auto on = [&](bool* flag, bool now) { return std::exchange(*flag, now) != now; };
        bool changed = on(&state_.hover_drop, state_.drop_rect.contains(cx, cy));
        changed |= on(&state_.hover_choose, state_.choose_btn.contains(cx, cy));
        changed |= on(&state_.hover_other, two_buttons && state_.other_btn.contains(cx, cy));
        changed |= on(&state_.hover_anyway, two_buttons && state_.anyway_btn.contains(cx, cy));
        if (changed) redraw();
    }

    void look_at(const std::string& path) {
        if (path.empty()) return;
        show_verdict(&state_, check_rom_file(path));
        redraw();
        if (state_.mode == SetupMode::Accepted) accept(false);
    }

    void accept(bool unverified) {
        choice_ = {state_.verdict.path, unverified, unverified ? state_.verdict.sha1 : std::string()};
        SDL_Delay(120);  // long enough to see that it was the right file
        done_ = true;
    }

    SetupState state_;
    SDL_Window* window_ = nullptr;
    SDL_Renderer* renderer_ = nullptr;
    SDL_Texture* texture_ = nullptr;
    std::vector<std::uint8_t> pixels_;
    RememberedRom choice_;
    bool done_ = false;
};

}  // namespace

RememberedRom ask_for_rom(const RomQuestion& question, bool hidden) {
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        std::fprintf(stderr, "[setup] SDL_Init failed: %s\n", SDL_GetError());
        return {};
    }
    const RememberedRom choice = RomWindow(first_state(question), hidden).run();
    SDL_Quit();
    return choice;
}

bool capture_rom_question(const RomQuestion& question, const std::string& path) {
    std::vector<std::uint8_t> pixels;
    render_setup_canvas(first_state(question), pixels);
    const bool saved = write_capture_file(path, pixels, kCanvasW, kCanvasH);
    std::printf("[setup] captured %s (%s)\n", path.c_str(), saved ? "ok" : "failed");
    return saved;
}

}  // namespace log2v
