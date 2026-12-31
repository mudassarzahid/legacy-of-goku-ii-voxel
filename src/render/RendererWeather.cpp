// Weather: what the game lays over the whole screen on a background layer of its own, put into
// the world instead.
//
// Rain is one dark tone with a few streaks in it, blended over everything. A sandstorm is a
// picture of dust blended over everything that blows past. Snow is a few flakes on an else
// empty layer that is not blended at all. None of the three is part of the map: such a layer
// slides over the ground (WorldMap::world_layer() is false).
#include "render/Renderer.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <unordered_map>
#include <vector>

#include "core/Hash.h"
#include "render/GlCommon.h"
#include "render/RendererCommon.h"

namespace log2v {
namespace {

constexpr int kSide = kMapTiles * 8;  // px of a screen block, after which a layer repeats
constexpr int kPixels = kSide * kSide;
constexpr int kDustUnit = 7;  // a texture unit nothing else has

struct LayerColors {
    std::unordered_map<std::uint32_t, int> count;  // by 0xRRGGBB
    std::uint32_t most = 0;
    int opaque = 0, of_most = 0;
};

int channel(std::uint32_t rgb, int c) { return static_cast<int>((rgb >> (16 - 8 * c)) & 0xFFu); }

LayerColors count_colors(const BgLayer& layer, const std::vector<std::uint8_t>& tiles) {
    std::array<int, kBgTiles> uses{};
    for (const std::uint16_t e : layer.entries) {
        if (e != 0) ++uses[e & 0x3FFu];
    }
    LayerColors out;
    for (std::size_t t = 0; t < uses.size(); ++t) {
        if (uses[t] == 0) continue;
        const std::uint8_t* p = tiles.data() + t * 256;
        for (int i = 0; i < 64; ++i, p += 4) {
            if (p[3] == 0) continue;
            out.count[static_cast<std::uint32_t>(p[0]) << 16 | static_cast<std::uint32_t>(p[1]) << 8 | p[2]] += uses[t];
            out.opaque += uses[t];
        }
    }
    for (const auto& [rgb, n] : out.count) {
        if (n <= out.of_most) continue;
        out.of_most = n;
        out.most = rgb;
    }
    return out;
}

// The mean of the colours `take` accepts, and how many pixels have one of them.
template <typename Take>
int mean_color(const LayerColors& colors, Take take, float* rgb) {
    std::array<double, 3> sum{};
    int n = 0;
    for (const auto& [key, uses] : colors.count) {
        if (!take(key)) continue;
        for (int c = 0; c < 3; ++c) sum[static_cast<std::size_t>(c)] += static_cast<double>(channel(key, c)) * uses;
        n += uses;
    }
    for (int c = 0; n > 0 && c < 3; ++c) rgb[c] = static_cast<float>(sum[static_cast<std::size_t>(c)] / n / 255.0);
    return n;
}

float hash_unit(std::uint32_t x) {
    x ^= x >> 16;
    x *= 0x7FEB352Du;
    x ^= x >> 15;
    x *= 0x846CA68Bu;
    x ^= x >> 16;
    return static_cast<float>(x & 0xFFFFu) / 65536.0f;
}

float wrap(float v, float span) {
    const float m = std::fmod(v, span);
    return m < 0.0f ? m + span : m;
}

// How a kind of weather fills the air round the player.
struct Air {
    int count;
    float w, h, d, below;    // the box, and how much of its height lies under the focus
    float len, len_more;     // px of a streak, and what chance adds
    float half_w, half_w_more;
    float shade, shade_more;
    float sway;              // px a flake swings to either side
};
constexpr Air kRain{460, 380, 240, 380, 0.35f, 16, 13, 0.48f, 0.24f, 0.44f, 0.30f, 0};
constexpr Air kGrains{420, 420, 100, 420, 0.08f, 8, 20, 0.36f, 0.40f, 0.34f, 0.46f, 0};
constexpr Air kFlakes{520, 420, 240, 420, 0.30f, 0, 0, 0.90f, 1.70f, 0.70f, 0.30f, 7};

}  // namespace

Renderer::WeatherOverlay Renderer::detect_weather(const Scene& scene, const WorldMap& world) {
    using Kind = WeatherOverlay::Kind;
    WeatherOverlay weather;
    const std::vector<std::uint8_t>& tiles = tiles_.pixels();
    if (!world.valid() || tiles.size() < static_cast<std::size_t>(kBgTiles) * 256) return weather;
    for (int bg = 0; bg < 4 && weather.kind == Kind::None; ++bg) {
        const BgLayer& layer = scene.layers[bg];
        if (world.world_layer(bg) || !layer.enabled || layer.filled == 0) continue;
        if (!layer.blended && (layer.priority > 1 || layer.filled > kMapTiles * kMapTiles / 8)) continue;
        const LayerColors colors = count_colors(layer, tiles);
        if (colors.opaque == 0) continue;
        weather.scroll_x = layer.scroll_x;
        weather.scroll_y = layer.scroll_y;
        if (!layer.blended) {
            // Flakes: a layer all but empty, and white.
            float unused[3];
            const int white = mean_color(colors, [](std::uint32_t key) {
                return std::min({channel(key, 0), channel(key, 1), channel(key, 2)}) >= 190;
            }, unused);
            if (white * 10 >= colors.opaque * 9 && colors.opaque <= kPixels / 50) weather.kind = Kind::Snow;
            continue;
        }
        if (colors.opaque < kPixels * 9 / 10) continue;
        weather.eva = static_cast<float>(scene.blend_eva) / 16.0f;
        weather.evb = static_cast<float>(scene.blend_evb) / 16.0f;
        if (static_cast<double>(colors.of_most) >= 0.85 * colors.opaque) {
            weather.kind = Kind::Haze;
            for (int c = 0; c < 3; ++c) weather.base_rgb[c] = static_cast<float>(channel(colors.most, c)) / 255.0f;
            const int streaks = mean_color(colors, [&](std::uint32_t key) {
                int away = 0;
                for (int c = 0; c < 3; ++c) away += std::abs(channel(key, c) - channel(colors.most, c));
                return away > 40;
            }, weather.streak_rgb);
            const double part = static_cast<double>(streaks) / colors.opaque;
            if (part >= 0.002 && part <= 0.15) weather.kind = Kind::Rain;
        } else if (layer.priority <= 1) {
            weather.kind = Kind::Dust;
            mean_color(colors, [](std::uint32_t) { return true; }, weather.base_rgb);
            const float mean = weather.base_rgb[0] + weather.base_rgb[1] + weather.base_rgb[2];
            mean_color(colors, [mean](std::uint32_t key) {
                return static_cast<float>(channel(key, 0) + channel(key, 1) + channel(key, 2)) / 255.0f > mean;
            }, weather.streak_rgb);
            keep_dust(layer, tiles);
        }
    }

    // What a layer moves by itself, and not with the ground under it. Rain is not tied to the ground.
    const bool tied = weather.kind == Kind::Dust || weather.kind == Kind::Snow;
    const int x = weather.scroll_x - (tied ? world.camera_x() : 0), y = weather.scroll_y - (tied ? world.camera_y() : 0);
    if (weather.kind != weather_kind_) {
        weather_kind_ = weather.kind;
        weather_dx_ = static_cast<float>(-x);
        weather_dy_ = static_cast<float>(-y);
    } else if (weather.kind != Kind::None) {
        const auto moved = [](int now, int before) { return ((before - now + kSide / 2) % kSide + kSide) % kSide - kSide / 2; };
        weather_dx_ += static_cast<float>(moved(x, weather_x_));
        weather_dy_ += static_cast<float>(moved(y, weather_y_));
    }
    weather_x_ = x;
    weather_y_ = y;
    return weather;
}

// The picture of the dust, which repeats after 256 px.
void Renderer::keep_dust(const BgLayer& layer, const std::vector<std::uint8_t>& tiles) {
    const std::uint64_t key = hash_bytes(layer.entries.data(), layer.entries.size() * sizeof(layer.entries[0]), tiles_.version());
    if (key == dust_key_ && dust_tex_ != 0) return;
    dust_key_ = key;
    std::vector<std::uint8_t> rgba(static_cast<std::size_t>(kPixels) * 4, 0);
    for (int y = 0; y < kSide; ++y) {
        for (int x = 0; x < kSide; ++x) {
            const std::uint16_t e = layer.entries[static_cast<std::size_t>(y / 8 * kMapTiles + x / 8)];
            const int px = (e & 0x400u) ? 7 - x % 8 : x % 8, py = (e & 0x800u) ? 7 - y % 8 : y % 8;
            const std::size_t from = static_cast<std::size_t>(e & 0x3FFu) * 256 + static_cast<std::size_t>(py * 8 + px) * 4;
            std::copy_n(tiles.begin() + static_cast<std::ptrdiff_t>(from), 4, rgba.begin() + static_cast<std::ptrdiff_t>(y * kSide + x) * 4);
        }
    }
    if (dust_tex_ == 0) glGenTextures(1, &dust_tex_);
    glActiveTexture(GL_TEXTURE0 + kDustUnit);
    glBindTexture(GL_TEXTURE_2D, dust_tex_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, kSide, kSide, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba.data());
    glGenerateMipmap(GL_TEXTURE_2D);
    glActiveTexture(GL_TEXTURE0);
}

// The air's own colour over the whole view, and in a sandstorm the banks of dust in it.
void Renderer::draw_haze(const WeatherOverlay& weather, float tint, const Camera& camera, const Vec3& focus,
                         float origin_x, float origin_z) {
    const bool dust = weather.kind == WeatherOverlay::Kind::Dust;
    atmosphere_shader_.use();
    glUniform3f(u_atmo_base_color_, weather.base_rgb[0] * tint, weather.base_rgb[1] * tint, weather.base_rgb[2] * tint);
    glUniform1f(u_atmo_eva_, weather.eva * (dust ? 1.0f : 0.76f));
    glUniform1f(u_atmo_evb_, weather.evb * (dust ? 1.0f : 0.88f));
    glUniform1f(u_atmo_vignette_, dust ? 0.10f : 0.24f);
    glUniform1f(u_atmo_dust_, dust ? tint : 0.0f);
    if (dust) {
        const float tan = camera.tan_half_fov;
        const Vec3 right = camera.right * (tan * camera.aspect), up = camera.up * tan;
        glUniform3f(u_atmo_eye_, camera.eye.x, camera.eye.y - focus.y, camera.eye.z);
        glUniform3f(u_atmo_forward_, camera.forward.x, camera.forward.y, camera.forward.z);
        glUniform3f(u_atmo_right_, right.x, right.y, right.z);
        glUniform3f(u_atmo_up_, up.x, up.y, up.z);
        glUniform2f(u_atmo_shift_, wrap(origin_x - weather_dx_, kSide), wrap(origin_z - weather_dy_, kSide));
        glUniform1i(u_atmo_pattern_, kDustUnit);
        glActiveTexture(GL_TEXTURE0 + kDustUnit);
        glBindTexture(GL_TEXTURE_2D, dust_tex_);
        glActiveTexture(GL_TEXTURE0);
    }
    glDisable(GL_DEPTH_TEST);
    glDepthMask(GL_FALSE);
    glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_SRC_ALPHA);
    atmo_quad_.draw();
    glEnable(GL_DEPTH_TEST);
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
}

// Drops, grains or flakes in a box of air that goes with the player, each where the world has it.
void Renderer::draw_fall(const WeatherOverlay& weather, float tint, const Camera& camera, const Vec3& focus,
                         float origin_x, float origin_z, float fog_near, float fog_far) {
    const bool snow = weather.kind == WeatherOverlay::Kind::Snow, dust = weather.kind == WeatherOverlay::Kind::Dust;
    const Air& air = snow ? kFlakes : dust ? kGrains : kRain;
    // The way of all of them, and how far along it they are. The layers move in screen pixels:
    // rain and snow across the picture, so down in the world, dust along the ground.
    const float back = dust ? 0.35f : 0.0f;
    const Vec3 dir = dust ? normalize(Vec3{1.0f, -0.03f, 0.10f}) : snow ? Vec3{0.0f, -1.0f, 0.0f} : normalize(Vec3{-0.24f, -1.0f, 0.08f});
    const float gone = dust ? weather_dx_ * 1.15f : snow ? weather_dy_ * 0.30f : weather_dy_ * 0.72f;
    const float drift = snow ? weather_dx_ * 0.6f : 0.0f;
    const Vec3 at{focus.x + origin_x, focus.y, focus.z + origin_z};
    std::vector<Vertex> quads;
    quads.reserve(static_cast<std::size_t>(air.count) * 6);
    for (int i = 0; i < air.count; ++i) {
        const std::uint32_t s = static_cast<std::uint32_t>(i + 1) * 196613u;
        const float hx = hash_unit(s ^ 0x13579BDFu), hy = hash_unit(s ^ 0x2468ACE0u), hz = hash_unit(s ^ 0x9E3779B9u);
        const float size = hash_unit(s ^ 0xA5A55A5Au), fast = hash_unit(s ^ 0x517CC1B7u);
        const float travel = gone * (0.85f + 0.40f * fast);
        const float swing = air.sway * std::sin(travel * 0.045f + 6.2832f * size);
        const Vec3 pos{wrap(hx * air.w + travel * dir.x + drift + swing - at.x, air.w) - air.w * 0.5f + focus.x,
                       wrap(hy * air.h + travel * dir.y - at.y, air.h) - air.h * air.below + focus.y,
                       wrap(hz * air.d + travel * dir.z - at.z, air.d) - air.d * 0.5f + focus.z};
        // Few flakes are large: the size is squared.
        const float half_w = air.half_w + air.half_w_more * (snow ? size * size * size : size);
        const float shade = air.shade + air.shade_more * fast;
        Vec3 side = camera.right * half_w, along = camera.up * half_w;
        if (!snow) {
            side = cross(dir, normalize(camera.eye - pos));
            const float len = std::sqrt(dot(side, side));
            side = len > 1e-4f ? side * (half_w / len) : Vec3{half_w, 0.0f, 0.0f};
            along = dir * ((air.len + air.len_more * size) * (0.5f + back));
        }
        const Vec3 tail = pos - along, head = pos + along;
        push_quad(quads, Vertex{tail.x - side.x, tail.y - side.y, tail.z - side.z, 0.0f, 0.0f, shade},
                  Vertex{tail.x + side.x, tail.y + side.y, tail.z + side.z, 1.0f, 0.0f, shade},
                  Vertex{head.x + side.x, head.y + side.y, head.z + side.z, 1.0f, 1.0f, shade},
                  Vertex{head.x - side.x, head.y - side.y, head.z - side.z, 0.0f, 1.0f, shade});
    }
    rain_mesh_.upload(quads);
    rain_shader_.use();
    glUniformMatrix4fv(u_rain_view_proj_, 1, GL_FALSE, &camera.view_proj.m[0][0]);
    glUniform3f(u_rain_camera_, camera.eye.x, camera.eye.y, camera.eye.z);
    const float lit = 0.40f + 0.60f * tint;
    const Vec3 body = snow ? Vec3{1.0f, 1.0f, 1.0f} : Vec3{weather.streak_rgb[0], weather.streak_rgb[1], weather.streak_rgb[2]};
    const Vec3 glint = dust ? Vec3{0.98f, 0.86f, 0.66f} : snow ? Vec3{0.50f, 0.74f, 0.98f} : Vec3{0.84f, 0.90f, 1.0f};
    glUniform3f(u_rain_streak_color_, body.x * lit, body.y * lit, body.z * lit);
    glUniform3f(u_rain_glint_, dust || snow ? glint.x * lit : glint.x, dust || snow ? glint.y * lit : glint.y, dust || snow ? glint.z * lit : glint.z);
    glUniform1f(u_rain_flake_, snow ? 1.0f : 0.0f);
    glUniform1f(u_rain_fog_near_, fog_near);
    glUniform1f(u_rain_fog_far_, fog_far);
    glEnable(GL_DEPTH_TEST);
    glDepthMask(GL_FALSE);
    glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    rain_mesh_.draw();
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
}

void Renderer::draw_weather(const WeatherOverlay& weather, const DayLighting& day, const Camera& camera,
                            const Vec3& focus, float origin_x, float origin_z, float fog_near, float fog_far) {
    using Kind = WeatherOverlay::Kind;
    if (weather.kind == Kind::None) return;
    const float tint = day.outdoors ? day.day_brightness : 1.0f;
    if (weather.hazy()) draw_haze(weather, tint, camera, focus, origin_x, origin_z);
    if (weather.kind != Kind::Haze) draw_fall(weather, tint, camera, focus, origin_x, origin_z, fog_near, fog_far);
    mesh_shader_.use();
}

}  // namespace log2v
