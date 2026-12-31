// What the pause menu is drawn with: panels, gauges, the game's own lettering and the clouds behind
// it all, in GBA px (240x160 in the middle of the window, y down) at the window's resolution.
#pragma once

#include <array>
#include <cstdint>
#include <string>
#include <vector>

#include "core/Math.h"
#include "gba/GameMenu.h"
#include "render/Shader.h"

namespace log2v {

struct Ink {
    float r = 1, g = 1, b = 1, a = 1;
    Ink faded(float by) const { return {r, g, b, a * by}; }
    Ink lit(float by) const { return {r * by, g * by, b * by, a}; }
    static Ink mix(const Ink& x, const Ink& y, float t) {
        return {x.r + (y.r - x.r) * t, x.g + (y.g - x.g) * t, x.b + (y.b - x.b) * t, x.a + (y.a - x.a) * t};
    }
};

class MenuCanvas {
public:
    enum class Align : std::uint8_t { Left, Centre, Right };
    enum class Point : std::uint8_t { Left, Right, Up, Down };

    ~MenuCanvas() { destroy(); }
    MenuCanvas() = default;
    MenuCanvas(const MenuCanvas&) = delete;
    MenuCanvas& operator=(const MenuCanvas&) = delete;

    bool init(std::string* error);
    void destroy();
    // Takes the lettering and the faces, once a cartridge. `palette`: the menu's 256 colours.
    void load(const MenuBook& book, const std::uint8_t* palette);
    // Uploads the runtime-extracted title logo (premultiplied RGBA).
    void load_title_art(const TitleArt& art);
    bool has_title_art() const { return art_logo_w_ > 0 && art_logo_h_ > 0; }
    int title_logo_w() const { return art_logo_w_; }
    int title_logo_h() const { return art_logo_h_; }

    void begin(int width, int height, float seconds);
    void flush(bool with_clouds = true);  // draws what was asked for so far, before models go over it
    void set_arena_proj(const Mat4& proj) { arena_proj_ = proj; }
    void flush_3d(bool write_depth, bool cull_back = false);
    // All that follows moves by (dx, dy), grows about the middle and shows this much.
    void place(float dx, float dy, float size, float alpha);

    float unit() const { return unit_; }  // drawable px a GBA px
    float left() const { return -left_; }  // the window's left and top edge, GBA px
    float top() const { return -top_; }
    float right() const { return 240 + left_; }
    float bottom() const { return 160 + top_; }
    // Of a point, after place(): where in clip space it is.
    void clip(float x, float y, float* cx, float* cy) const;
    float size() const { return size_; }
    float alpha() const { return alpha_; }

    void sky(const Ink& clouds, const Ink& light, float shift_x = 0, float shift_y = 0);
    void panel(float x, float y, float w, float h, const Ink& glass, const Ink& rim, float radius = 4, float border = 1, float glow = 0);
    void gauge(float x, float y, float w, float h, float full, float was, const Ink& ink, float phase = 0);
    void ticks(float x, float y, float w, float h, float full, float was, int count, const Ink& from, const Ink& to);
    void face(float x, float y, float side, int index, float colour, const Ink& rim);
    void glow(float x, float y, float rx, float ry, const Ink& ink, float falloff = 2, float ring = 0, float ring_at = 0.7f);
    void arena_3d(float half_x, float half_z, float thickness);
    void floor_shadow(float x, float z, float radius, float opacity, float half_x, float half_z);
    void floor_glow(float x, float z, float radius, const Ink& ink, float falloff, float ring, float ring_at, float half_x, float half_z);
    void ray(float x, float y, float end_x, float end_y, float width, const Ink& ink);
    void stage(float x, float y, float rx, float ry, const Ink& ink);
    void aura(float x, float y, float rx, float ry, const Ink& ink, float speed);
    void streak(float x, float y, float rx, float ry, const Ink& ink);
    void arrow(float x, float y, float side, Point to, const Ink& ink, float glow);
    // The page's own pixels: menu_page_pixels() through the palette.
    void page(const std::vector<std::uint8_t>& pixels, const std::uint8_t* palette);
    // The runtime-extracted title logo, drawn sharp at any size.
    void title_logo(float x, float y, float w, float h, const Ink& ink = {1, 1, 1, 1});

    // `y` is the top of the capitals. Returns the width.
    float text(MenuBook::FontId font, float x, float y, const std::string& text, const Ink& ink, float size = 1, Align align = Align::Left,
               bool shadow = true);
    float width(MenuBook::FontId font, const std::string& text, float size = 1) const;
    float capitals(MenuBook::FontId font) const { return static_cast<float>(cap_rows_[font]); }
    // As large as fits, no larger than `size`.
    float fit(MenuBook::FontId font, const std::string& text, float size, float room) const;
    std::vector<std::string> wrap(MenuBook::FontId font, const std::string& text, float size, float room) const;
    // In as few lines, of about the same length: no word is left alone on the last.
    std::vector<std::string> wrap_even(MenuBook::FontId font, const std::string& text, float size, float room) const;

private:
    enum Kind : std::uint8_t { kSky, kPanel, kGlyph, kGauge, kTicks, kFace, kGlow, kStage, kAura, kArrow, kPage, kStreak, kClouds, kArt, kArena, kShadow, kRay, kFloorGlow };
    struct Corner {
        float x, y, u, v, w, h;
        std::array<float, 4> param, ink, edge;
        float kind;
    };
    void quad(Kind kind, float x0, float y0, float x1, float y1, const std::array<float, 4>& local, float w, float h,
              const std::array<float, 4>& param, const Ink& ink, const Ink& edge = {0, 0, 0, 0});
    void quad_3d(Kind kind, const std::array<Vec3, 4>& pts, const std::array<std::array<float, 2>, 4>& local,
                 float w, float h, float face, const Ink& ink, const Ink& edge = {0, 0, 0, 0});

    ShaderProgram shader_;
    int u_view_ = -1, u_time_ = -1, u_arena_proj_ = -1;
    Mat4 arena_proj_ = Mat4::identity();
    unsigned vao_ = 0, vbo_ = 0;
    std::array<unsigned, 5> textures_{};  // glyphs, faces, page, clouds, title art
    unsigned small_ = 0;                  // the clouds' framebuffer
    int clouds_w_ = 0, clouds_h_ = 0;
    int art_logo_w_ = 0, art_logo_h_ = 0;
    std::vector<Corner> corners_;
    std::array<std::array<std::uint8_t, 256>, MenuBook::kFontCount> widths_{};
    std::array<int, MenuBook::kFontCount> cap_top_{}, cap_rows_{};
    int width_ = 1, height_ = 1;
    float unit_ = 1, left_ = 0, top_ = 0, seconds_ = 0;
    float dx_ = 0, dy_ = 0, size_ = 1, alpha_ = 1;
};

}  // namespace log2v
