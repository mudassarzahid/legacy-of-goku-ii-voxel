#include "render/MenuCanvas.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <utility>

#include "render/GlCommon.h"
#include "shaders_embedded.h"

namespace log2v {
namespace {

// The glyph sheet: 32 cells a row, a border round each.
constexpr int kCellW = 34, kCellH = 18, kCellsAcross = 32;

std::array<std::uint8_t, 3> colour(const std::uint8_t* palette, int index) {
    const RgbaColor c = rgb555(static_cast<std::uint16_t>(palette[2 * index] | (palette[2 * index + 1] << 8)));
    return {c.r, c.g, c.b};
}

}  // namespace

bool MenuCanvas::init(std::string* error) {
    if (!shader_.build(shaders::kMenuVert, shaders::kMenuFrag, "menu", error)) return false;
    u_view_ = shader_.uniform("uView");
    u_time_ = shader_.uniform("uTime");
    u_arena_proj_ = shader_.uniform("uArenaProj");
    shader_.use();
    glUniform1i(shader_.uniform("uGlyphs"), 0);
    glUniform1i(shader_.uniform("uFaces"), 1);
    glUniform1i(shader_.uniform("uPage"), 2);
    glUniform1i(shader_.uniform("uClouds"), 3);
    glUniform1i(shader_.uniform("uArt"), 4);
    glGenVertexArrays(1, &vao_);
    glGenBuffers(1, &vbo_);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    struct Field {
        const char* name;
        int count;
        std::size_t at;
    };
    for (const Field& f : {Field{"aPos", 2, offsetof(Corner, x)}, Field{"aLocal", 2, offsetof(Corner, u)}, Field{"aSize", 2, offsetof(Corner, w)},
                           Field{"aParam", 4, offsetof(Corner, param)}, Field{"aInk", 4, offsetof(Corner, ink)},
                           Field{"aEdge", 4, offsetof(Corner, edge)}, Field{"aKind", 1, offsetof(Corner, kind)}}) {
        const int at = glGetAttribLocation(shader_.id(), f.name);
        if (at < 0) continue;
        glEnableVertexAttribArray(static_cast<GLuint>(at));
        glVertexAttribPointer(static_cast<GLuint>(at), f.count, GL_FLOAT, GL_FALSE, sizeof(Corner), reinterpret_cast<const void*>(f.at));
    }
    glBindVertexArray(0);
    glGenTextures(static_cast<GLsizei>(textures_.size()), textures_.data());
    // On the field the canvas draws before any page has filled them; the driver warns of an empty one.
    const std::array<std::uint8_t, 4> nothing{};
    for (const GLuint texture : textures_) {
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 1, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, nothing.data());
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    glGenFramebuffers(1, &small_);
    return true;
}

void MenuCanvas::destroy() {
    if (!vao_) return;
    shader_.destroy();
    glDeleteTextures(static_cast<GLsizei>(textures_.size()), textures_.data());
    glDeleteFramebuffers(1, &small_);
    glDeleteBuffers(1, &vbo_);
    glDeleteVertexArrays(1, &vao_);
    vao_ = vbo_ = 0;
}

void MenuCanvas::load(const MenuBook& book, const std::uint8_t* palette) {
    constexpr int kSheetW = kCellW * kCellsAcross, kSheetH = kCellH * (256 / kCellsAcross) * MenuBook::kFontCount;
    std::vector<std::uint8_t> sheet(static_cast<std::size_t>(kSheetW) * kSheetH, 0);
    for (int f = 0; f < MenuBook::kFontCount; ++f) {
        const MenuBook::Font& font = book.font(static_cast<MenuBook::FontId>(f));
        for (int c = 0; c < 256; ++c) {
            const MenuBook::Glyph& g = font[static_cast<std::size_t>(c)];
            widths_[static_cast<std::size_t>(f)][static_cast<std::size_t>(c)] = static_cast<std::uint8_t>(g.width);
            const int x0 = (c % kCellsAcross) * kCellW + 1, y0 = (f * (256 / kCellsAcross) + c / kCellsAcross) * kCellH + 1;
            for (int x = 0; x < g.width; ++x)
                for (int y = 0; y < 16; ++y)
                    if ((g.columns[static_cast<std::size_t>(x)] >> y) & 1) sheet[static_cast<std::size_t>((y0 + y) * kSheetW + x0 + x)] = 255;
        }
        int rows = 0;
        for (int x = 0; x < font['H'].width; ++x) rows |= font['H'].columns[static_cast<std::size_t>(x)];
        int top = 0, bottom = 15;
        while (top < 15 && !((rows >> top) & 1)) ++top;
        while (bottom > top && !((rows >> bottom) & 1)) --bottom;
        cap_top_[static_cast<std::size_t>(f)] = top;
        cap_rows_[static_cast<std::size_t>(f)] = bottom - top + 1;
    }
    std::vector<std::uint8_t> faces;
    faces.reserve(static_cast<std::size_t>(MenuBook::kFaces) * MenuBook::kFaceSize * MenuBook::kFaceSize * 4);
    for (int f = 0; f < MenuBook::kFaces; ++f) {
        for (const std::uint8_t i : book.face(f)) {
            const auto c = colour(palette, i);
            faces.insert(faces.end(), {c[0], c[1], c[2], 255});
        }
    }
    auto image = [&](std::size_t unit, int filter, int inner, int w, int h, unsigned format, const void* data) {
        glActiveTexture(static_cast<GLenum>(GL_TEXTURE0 + unit));
        glBindTexture(GL_TEXTURE_2D, textures_[unit]);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, filter);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, filter);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexImage2D(GL_TEXTURE_2D, 0, inner, w, h, 0, format, GL_UNSIGNED_BYTE, data);
    };
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    image(0, GL_LINEAR, GL_R8, kSheetW, kSheetH, GL_RED, sheet.data());
    image(1, GL_LINEAR, GL_RGBA8, MenuBook::kFaceSize, MenuBook::kFaceSize * MenuBook::kFaces, GL_RGBA, faces.data());
    glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
    glActiveTexture(GL_TEXTURE0);
}

void MenuCanvas::load_title_art(const TitleArt& art) {
    art_logo_w_ = art.logo_w;
    art_logo_h_ = art.logo_h;
    if (art_logo_w_ <= 0 || art_logo_h_ <= 0) return;
    const int tex_w = art_logo_w_ + 2, tex_h = art_logo_h_ + 2;  // a clear pixel all round
    std::vector<std::uint8_t> rgba(static_cast<std::size_t>(tex_w * tex_h) * 4u, 0);
    for (int y = 0; y < art_logo_h_; ++y) {
        for (int x = 0; x < art_logo_w_; ++x) {
            const std::uint8_t* from = art.logo_rgba.data() + static_cast<std::size_t>(y * art_logo_w_ + x) * 4u;
            std::uint8_t* to = rgba.data() + static_cast<std::size_t>((y + 1) * tex_w + x + 1) * 4u;
            for (int c = 0; c < 3; ++c) to[c] = static_cast<std::uint8_t>((from[c] * from[3] + 127) / 255);
            to[3] = from[3];
        }
    }
    glActiveTexture(GL_TEXTURE4);
    glBindTexture(GL_TEXTURE_2D, textures_[4]);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, tex_w, tex_h, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba.data());
    glActiveTexture(GL_TEXTURE0);
}

void MenuCanvas::begin(int width, int height, float seconds) {
    width_ = std::max(1, width);
    height_ = std::max(1, height);
    seconds_ = seconds;
    unit_ = std::min(static_cast<float>(width_) / kScreenWidth, static_cast<float>(height_) / kScreenHeight);
    left_ = 0.5f * (static_cast<float>(width_) / unit_ - kScreenWidth);
    top_ = 0.5f * (static_cast<float>(height_) / unit_ - kScreenHeight);
    corners_.clear();
    place(0, 0, 1, 1);
}

void MenuCanvas::place(float dx, float dy, float size, float alpha) {
    dx_ = dx;
    dy_ = dy;
    size_ = size;
    alpha_ = alpha;
}

void MenuCanvas::clip(float x, float y, float* cx, float* cy) const {
    x = 0.5f * kScreenWidth + (x - 0.5f * kScreenWidth) * size_ + dx_;
    y = 0.5f * kScreenHeight + (y - 0.5f * kScreenHeight) * size_ + dy_;
    *cx = 2.0f * (x + left_) * unit_ / static_cast<float>(width_) - 1.0f;
    *cy = 1.0f - 2.0f * (y + top_) * unit_ / static_cast<float>(height_);
}

void MenuCanvas::flush(bool with_clouds) {
    if (corners_.empty()) return;
    shader_.use();
    glUniform4f(u_view_, 2.0f * unit_ / static_cast<float>(width_), -2.0f * unit_ / static_cast<float>(height_),
                2.0f * left_ * unit_ / static_cast<float>(width_) - 1.0f, 1.0f - 2.0f * top_ * unit_ / static_cast<float>(height_));
    glUniform1f(u_time_, seconds_);
    glUniformMatrix4fv(u_arena_proj_, 1, GL_FALSE, &arena_proj_.m[0][0]);
    for (std::size_t i = 0; i < textures_.size(); ++i) {
        glActiveTexture(static_cast<GLenum>(GL_TEXTURE0 + i));
        glBindTexture(GL_TEXTURE_2D, textures_[i != 3 || with_clouds ? i : 0]);  // not read while it is drawn
    }
    glActiveTexture(GL_TEXTURE0);
    glDisable(GL_DEPTH_TEST);
    if (with_clouds) glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    glBufferData(GL_ARRAY_BUFFER, static_cast<GLsizeiptr>(corners_.size() * sizeof(Corner)), corners_.data(), GL_STREAM_DRAW);
    glDrawArrays(GL_TRIANGLES, 0, static_cast<GLsizei>(corners_.size()));
    glBindVertexArray(0);
    glDisable(GL_BLEND);
    corners_.clear();
}

void MenuCanvas::flush_3d(bool write_depth, bool cull_back) {
    if (corners_.empty()) return;
    shader_.use();
    glUniform4f(u_view_, 2.0f * unit_ / static_cast<float>(width_), -2.0f * unit_ / static_cast<float>(height_),
                2.0f * left_ * unit_ / static_cast<float>(width_) - 1.0f, 1.0f - 2.0f * top_ * unit_ / static_cast<float>(height_));
    glUniform1f(u_time_, seconds_);
    glUniformMatrix4fv(u_arena_proj_, 1, GL_FALSE, &arena_proj_.m[0][0]);
    for (std::size_t i = 0; i < textures_.size(); ++i) {
        glActiveTexture(static_cast<GLenum>(GL_TEXTURE0 + i));
        glBindTexture(GL_TEXTURE_2D, textures_[i]);
    }
    glActiveTexture(GL_TEXTURE0);
    glEnable(GL_DEPTH_TEST);
    glDepthMask(write_depth ? GL_TRUE : GL_FALSE);
    if (cull_back) {
        glEnable(GL_CULL_FACE);
        glCullFace(GL_BACK);
    }
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    glBufferData(GL_ARRAY_BUFFER, static_cast<GLsizeiptr>(corners_.size() * sizeof(Corner)), corners_.data(), GL_STREAM_DRAW);
    glDrawArrays(GL_TRIANGLES, 0, static_cast<GLsizei>(corners_.size()));
    glBindVertexArray(0);
    if (cull_back) glDisable(GL_CULL_FACE);
    glDepthMask(GL_TRUE);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_BLEND);
    corners_.clear();
}

void MenuCanvas::quad_3d(Kind kind, const std::array<Vec3, 4>& pts, const std::array<std::array<float, 2>, 4>& local,
                         float w, float h, float face, const Ink& ink, const Ink& edge) {
    auto corner = [&](std::size_t i) {
        const Vec3& p = pts[i];
        corners_.push_back({p.x, p.z, local[i][0], local[i][1], w, h, {p.x, p.y, p.z, face},
                            {ink.r, ink.g, ink.b, ink.a * alpha_}, {edge.r, edge.g, edge.b, edge.a * alpha_},
                            static_cast<float>(kind)});
    };
    corner(0);
    corner(1);
    corner(2);
    corner(0);
    corner(2);
    corner(3);
}

void MenuCanvas::quad(Kind kind, float x0, float y0, float x1, float y1, const std::array<float, 4>& local, float w, float h,
                      const std::array<float, 4>& param, const Ink& ink, const Ink& edge) {
    auto corner = [&](float x, float y, float u, float v) {
        corners_.push_back({0.5f * kScreenWidth + (x - 0.5f * kScreenWidth) * size_ + dx_,
                            0.5f * kScreenHeight + (y - 0.5f * kScreenHeight) * size_ + dy_,
                            u, v, w, h, param, {ink.r, ink.g, ink.b, ink.a * alpha_}, {edge.r, edge.g, edge.b, edge.a * alpha_}, static_cast<float>(kind)});
    };
    const auto [u0, v0, u1, v1] = local;
    corner(x0, y0, u0, v0);
    corner(x1, y0, u1, v0);
    corner(x1, y1, u1, v1);
    corner(x0, y0, u0, v0);
    corner(x1, y1, u1, v1);
    corner(x0, y1, u0, v1);
}

void MenuCanvas::sky(const Ink& clouds, const Ink& light, float shift_x, float shift_y) {
    const float x0 = -left_, y0 = -top_, x1 = kScreenWidth + left_, y1 = kScreenHeight + top_;
    // The clouds take most of the time and have no edges: a sixteenth of the pixels is enough for them.
    const int w = std::max(1, width_ / 4), h = std::max(1, height_ / 4);
    GLint screen = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &screen);
    glActiveTexture(GL_TEXTURE3);
    glBindTexture(GL_TEXTURE_2D, textures_[3]);
    if (w != clouds_w_ || h != clouds_h_) {
        clouds_w_ = w;
        clouds_h_ = h;
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA16F, w, h, 0, GL_RGBA, GL_FLOAT, nullptr);
        glBindFramebuffer(GL_FRAMEBUFFER, small_);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, textures_[3], 0);
    }
    glBindTexture(GL_TEXTURE_2D, 0);  // not read while it is drawn
    glActiveTexture(GL_TEXTURE0);
    flush();
    glBindFramebuffer(GL_FRAMEBUFFER, small_);
    glViewport(0, 0, w, h);
    quad(kClouds, x0, y0, x1, y1, {x0, y0, x1, y1}, shift_x, shift_y, {}, clouds, light);
    flush(false);
    glBindFramebuffer(GL_FRAMEBUFFER, static_cast<GLuint>(screen));
    glViewport(0, 0, width_, height_);
    const float su = 1.0f / (x1 - x0), sv = -1.0f / (y1 - y0);
    quad(kSky, x0, y0, x1, y1, {x0, y0, x1, y1}, shift_x, shift_y, {-x0 * su, 1.0f - y0 * sv, su, sv}, clouds, light);
}

void MenuCanvas::panel(float x, float y, float w, float h, const Ink& glass, const Ink& rim, float radius, float border, float glow) {
    const float m = glow > 0 ? 12.0f : 7.0f, hw = 0.5f * w, hh = 0.5f * h;  // room for the shadow and the shine
    quad(kPanel, x - m, y - m, x + w + m, y + h + m, {-hw - m, -hh - m, hw + m, hh + m}, hw, hh, {radius, border, glow, 0}, glass, rim);
}

void MenuCanvas::gauge(float x, float y, float w, float h, float full, float was, const Ink& ink, float phase) {
    quad(kGauge, x, y, x + w, y + h, {0, 0, w, h}, w, h, {full, was, phase, 0}, ink);
}

void MenuCanvas::ticks(float x, float y, float w, float h, float full, float was, int count, const Ink& from, const Ink& to) {
    quad(kTicks, x, y, x + w, y + h, {0, 0, w, h}, w, h, {full, was, 0, static_cast<float>(count)}, from, to);
}

void MenuCanvas::face(float x, float y, float side, int index, float in_colour, const Ink& rim) {
    const float light = 0.55f + 0.45f * in_colour;
    quad(kFace, x, y, x + side, y + side, {0, 0, 1, 1}, side, side, {static_cast<float>(index), in_colour, 0, 0}, {light, light, light, 1}, rim);
}

void MenuCanvas::glow(float x, float y, float rx, float ry, const Ink& ink, float falloff, float ring, float ring_at) {
    quad(kGlow, x - rx, y - ry, x + rx, y + ry, {-1, -1, 1, 1}, rx, ry, {falloff, ring, ring_at, 0}, ink);
}

void MenuCanvas::arena_3d(float hx, float hz, float t) {
    // Top stone deck (+Y, CCW viewed from above).
    quad_3d(kArena, {{{-hx, 0, hz}, {hx, 0, hz}, {hx, 0, -hz}, {-hx, 0, -hz}}},
            {{{-hx, hz}, {hx, hz}, {hx, -hz}, {-hx, -hz}}}, hx, hz, 0.0f, {});
    // South wall (+Z).
    quad_3d(kArena, {{{-hx, -t, hz}, {hx, -t, hz}, {hx, 0, hz}, {-hx, 0, hz}}},
            {{{-hx, t}, {hx, t}, {hx, 0}, {-hx, 0}}}, hx, t, 1.0f, {});
    // North wall (-Z).
    quad_3d(kArena, {{{hx, -t, -hz}, {-hx, -t, -hz}, {-hx, 0, -hz}, {hx, 0, -hz}}},
            {{{hx, t}, {-hx, t}, {-hx, 0}, {hx, 0}}}, hx, t, 2.0f, {});
    // East wall (+X).
    quad_3d(kArena, {{{hx, -t, hz}, {hx, -t, -hz}, {hx, 0, -hz}, {hx, 0, hz}}},
            {{{hz, t}, {-hz, t}, {-hz, 0}, {hz, 0}}}, hz, t, 3.0f, {});
    // West wall (-X).
    quad_3d(kArena, {{{-hx, -t, -hz}, {-hx, -t, hz}, {-hx, 0, hz}, {-hx, 0, -hz}}},
            {{{-hz, t}, {hz, t}, {hz, 0}, {-hz, 0}}}, hz, t, 4.0f, {});
    // Underside (-Y).
    quad_3d(kArena, {{{-hx, -t, -hz}, {hx, -t, -hz}, {hx, -t, hz}, {-hx, -t, hz}}},
            {{{-hx, -hz}, {hx, -hz}, {hx, hz}, {-hx, hz}}}, hx, hz, 5.0f, {});
}

void MenuCanvas::floor_shadow(float x, float z, float radius, float opacity, float half_x, float half_z) {
    constexpr float kY = 0.16f;
    quad_3d(kShadow,
            {{{x - radius, kY, z + radius}, {x + radius, kY, z + radius},
              {x + radius, kY, z - radius}, {x - radius, kY, z - radius}}},
            {{{-1, 1}, {1, 1}, {1, -1}, {-1, -1}}},
            half_x, half_z, 0.0f, {0.07f, 0.03f, 0.15f, opacity});
}

void MenuCanvas::floor_glow(float x, float z, float radius, const Ink& ink, float falloff, float ring, float ring_at,
                            float half_x, float half_z) {
    constexpr float kY = 0.22f;
    quad_3d(kFloorGlow,
            {{{x - radius, kY, z + radius}, {x + radius, kY, z + radius},
              {x + radius, kY, z - radius}, {x - radius, kY, z - radius}}},
            {{{-1, 1}, {1, 1}, {1, -1}, {-1, -1}}},
            half_x, half_z, 0.0f, ink, {falloff, ring, ring_at, 1.0f});
}

void MenuCanvas::ray(float x, float y, float end_x, float end_y, float width, const Ink& ink) {
    const float dx = end_x - x, dy = end_y - y;
    const float length = std::hypot(dx, dy);
    if (length < 0.01f) return;
    const float mx = 0.5f * std::abs(dx) + width, my = 0.5f * std::abs(dy) + width;
    x += 0.5f * dx;
    y += 0.5f * dy;
    quad(kRay, x - mx, y - my, x + mx, y + my, {-mx, -my, mx, my}, 0.5f * length, width, {dx / length, dy / length, 0, 0}, ink);
}

void MenuCanvas::stage(float x, float y, float rx, float ry, const Ink& ink) {
    constexpr float kMargin = 1.35f;
    quad(kStage, x - rx * kMargin, y - ry * kMargin, x + rx * kMargin, y + ry * kMargin, {-kMargin, -kMargin, kMargin, kMargin}, rx, ry, {}, ink);
}

void MenuCanvas::aura(float x, float y, float rx, float ry, const Ink& ink, float speed) {
    quad(kAura, x - rx, y - ry, x + rx, y + ry, {-1, 1, 1, -1}, rx, ry, {speed, 0, 0, 0}, ink);
}

void MenuCanvas::streak(float x, float y, float rx, float ry, const Ink& ink) {
    quad(kStreak, x - rx, y - ry, x + rx, y + ry, {-1, -1, 1, 1}, rx, ry, {}, ink);
}

void MenuCanvas::arrow(float x, float y, float side, Point to, const Ink& ink, float glow) {
    const float s = side;  // twice what it fills: the glow reaches past it
    const std::size_t from = corners_.size();
    quad(kArrow, x - s, y - s, x + s, y + s, {-2, -2, 2, 2}, s, s, {glow, 0, 0, 0}, ink);
    // Turn what lies in the square, not the square.
    for (std::size_t i = from; i < corners_.size(); ++i) {
        Corner& c = corners_[i];
        const float u = c.u, v = c.v;
        switch (to) {
            case Point::Down: break;
            case Point::Up: c.v = -v; break;
            case Point::Right: c.u = v; c.v = u; break;
            case Point::Left: c.u = v; c.v = -u; break;
        }
    }
}

void MenuCanvas::page(const std::vector<std::uint8_t>& pixels, const std::uint8_t* palette) {
    std::vector<std::uint8_t> rgba;
    rgba.reserve(pixels.size() * 4);
    for (const std::uint8_t i : pixels) {
        const auto c = colour(palette, i);
        rgba.insert(rgba.end(), {c[0], c[1], c[2], static_cast<std::uint8_t>(i ? 255 : 0)});
    }
    glActiveTexture(GL_TEXTURE2);
    glBindTexture(GL_TEXTURE_2D, textures_[2]);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, kScreenWidth, kScreenHeight, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba.data());
    glActiveTexture(GL_TEXTURE0);
    quad(kPage, 0, 0, kScreenWidth, kScreenHeight, {0, 0, 1, 1}, 1, 1, {}, {1, 1, 1, 1});
}

void MenuCanvas::title_logo(float x, float y, float w, float h, const Ink& ink) {
    if (art_logo_w_ <= 0 || art_logo_h_ <= 0) return;
    const float sx = w / static_cast<float>(art_logo_w_);
    const float sy = h / static_cast<float>(art_logo_h_);
    quad(kArt, x - sx, y - sy, x + w + sx, y + h + sy,
         {0.0f, 0.0f, static_cast<float>(art_logo_w_ + 2), static_cast<float>(art_logo_h_ + 2)}, 0, 0, {}, ink);
}

float MenuCanvas::width(MenuBook::FontId font, const std::string& text, float size) const {
    int w = 0;
    for (const char c : text) w += widths_[font][static_cast<std::uint8_t>(c)] + 1;
    return static_cast<float>(std::max(0, w - 1)) * size;
}

float MenuCanvas::fit(MenuBook::FontId font, const std::string& text, float size, float room) const {
    const float w = width(font, text, size);
    return w > room ? size * room / w : size;
}

float MenuCanvas::text(MenuBook::FontId font, float x, float y, const std::string& text, const Ink& ink, float size, Align align, bool shadow) {
    const float w = width(font, text, size);
    if (align == Align::Centre) x -= 0.5f * w;
    if (align == Align::Right) x -= w;
    y -= static_cast<float>(cap_top_[font]) * size;
    auto line = [&](float at_x, float at_y, const Ink& with) {
        for (const char ch : text) {
            const int c = static_cast<std::uint8_t>(ch), g = widths_[font][static_cast<std::size_t>(c)];
            if (g > 0 && c != ' ') {
                const auto u = static_cast<float>((c % kCellsAcross) * kCellW), v = static_cast<float>((font * (256 / kCellsAcross) + c / kCellsAcross) * kCellH);
                const float gw = static_cast<float>(g) + 2.0f;
                quad(kGlyph, at_x - size, at_y - size, at_x + (gw - 1.0f) * size, at_y + (kCellH - 1.0f) * size, {u, v, u + gw, v + kCellH}, 0, 0, {}, with);
            }
            at_x += static_cast<float>(g + 1) * size;
        }
    };
    if (shadow) line(x + 0.8f * size, y + 0.9f * size, {0.0f, 0.0f, 0.02f, 0.75f * ink.a});
    line(x, y, ink);
    return w;
}

std::vector<std::string> MenuCanvas::wrap(MenuBook::FontId font, const std::string& text, float size, float room) const {
    std::vector<std::string> lines(1);
    std::string word;
    auto put = [&] {
        if (word.empty()) return;
        const std::string longer = lines.back().empty() ? word : lines.back() + " " + word;
        if (!lines.back().empty() && width(font, longer, size) > room) lines.push_back(word);
        else lines.back() = longer;
        word.clear();
    };
    for (const char c : text) {
        if (c == ' ' || c == '\n') {
            put();
            if (c == '\n') lines.emplace_back();
        } else {
            word += c;
        }
    }
    put();
    return lines;
}

std::vector<std::string> MenuCanvas::wrap_even(MenuBook::FontId font, const std::string& text, float size, float room) const {
    std::vector<std::string> best = wrap(font, text, size, room);
    if (best.size() < 2) return best;
    for (float narrow = room - 2; narrow > 0.5f * room; narrow -= 2) {
        std::vector<std::string> lines = wrap(font, text, size, narrow);
        if (lines.size() > best.size()) break;
        best = std::move(lines);
    }
    return best;
}

}  // namespace log2v
