#include "render/DayCycle.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <string>

namespace log2v {
namespace {

constexpr float kPi = 3.14159265358979f;
const Vec3 kIndoorFog{0.055f, 0.055f, 0.07f};

float smoothstep(float e0, float e1, float x) {
    if (e1 <= e0) return x < e0 ? 0.0f : 1.0f;
    const float t = std::clamp((x - e0) / (e1 - e0), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

Vec3 mix3(const Vec3& a, const Vec3& b, float t) {
    return a * (1.0f - t) + b * t;
}

float mix1(float a, float b, float t) {
    return a + (b - a) * t;
}

struct Keyframe {
    float hour;
    Vec3 sky;
    Vec3 ground;
    Vec3 sun;
    Vec3 fog;
    Vec3 zenith;
    Vec3 glow_col;
    float glow_str;
    float shadow;
    float stars;
    float window_glow;
};

// Smoothly keyframed 24-hour palette: crisp bright daylight at noon, warm
// golden-peach sunrise & sunset, blue-hour twilight, and a night under a full
// moon: blue, with shadows, and everything on the ground still told apart.
const Keyframe kKeys[] = {
    // 00:00 Midnight
    {0.0f,
     {0.19f, 0.25f, 0.41f}, {0.11f, 0.14f, 0.25f}, {0.34f, 0.42f, 0.62f},
     {0.070f, 0.100f, 0.190f}, {0.022f, 0.038f, 0.100f},
     {0.62f, 0.74f, 0.96f}, 0.42f, 0.66f, 1.00f, 1.00f},
    // 04:30 Late night
    {4.5f,
     {0.19f, 0.25f, 0.41f}, {0.11f, 0.14f, 0.25f}, {0.34f, 0.42f, 0.62f},
     {0.070f, 0.100f, 0.190f}, {0.022f, 0.038f, 0.100f},
     {0.62f, 0.74f, 0.96f}, 0.42f, 0.66f, 1.00f, 1.00f},
    // 05:30 Pre-dawn blue hour
    {5.5f,
     {0.25f, 0.28f, 0.44f}, {0.16f, 0.16f, 0.27f}, {0.22f, 0.19f, 0.30f},
     {0.24f, 0.21f, 0.33f}, {0.07f, 0.10f, 0.24f},
     {0.95f, 0.56f, 0.42f}, 0.45f, 0.35f, 0.45f, 0.85f},
    // 06:15 Sunrise
    {6.25f,
     {0.38f, 0.39f, 0.54f}, {0.30f, 0.27f, 0.34f}, {0.86f, 0.54f, 0.32f},
     {0.86f, 0.68f, 0.58f}, {0.26f, 0.42f, 0.74f},
     {1.00f, 0.66f, 0.34f}, 0.85f, 0.80f, 0.00f, 0.14f},
    // 07:15 Early morning
    {7.25f,
     {0.48f, 0.53f, 0.64f}, {0.40f, 0.39f, 0.43f}, {0.72f, 0.62f, 0.46f},
     {0.80f, 0.84f, 0.90f}, {0.32f, 0.56f, 0.88f},
     {1.00f, 0.88f, 0.66f}, 0.50f, 0.84f, 0.00f, 0.00f},
    // 10:00 Late morning
    {10.0f,
     {0.53f, 0.58f, 0.66f}, {0.46f, 0.47f, 0.50f}, {0.58f, 0.55f, 0.47f},
     {0.76f, 0.86f, 0.96f}, {0.32f, 0.60f, 0.94f},
     {1.00f, 0.96f, 0.84f}, 0.35f, 0.85f, 0.00f, 0.00f},
    // 12:00 Noon
    {12.0f,
     {0.55f, 0.60f, 0.67f}, {0.48f, 0.49f, 0.51f}, {0.55f, 0.53f, 0.46f},
     {0.76f, 0.87f, 0.97f}, {0.30f, 0.60f, 0.95f},
     {1.00f, 0.98f, 0.90f}, 0.30f, 0.85f, 0.00f, 0.00f},
    // 15:00 Afternoon
    {15.0f,
     {0.53f, 0.57f, 0.65f}, {0.46f, 0.46f, 0.49f}, {0.62f, 0.56f, 0.44f},
     {0.80f, 0.85f, 0.92f}, {0.33f, 0.57f, 0.90f},
     {1.00f, 0.90f, 0.68f}, 0.42f, 0.85f, 0.00f, 0.00f},
    // 17:00 Golden hour
    {17.0f,
     {0.44f, 0.41f, 0.55f}, {0.36f, 0.30f, 0.37f}, {0.88f, 0.56f, 0.29f},
     {0.86f, 0.66f, 0.54f}, {0.26f, 0.38f, 0.72f},
     {1.00f, 0.68f, 0.30f}, 0.80f, 0.84f, 0.00f, 0.15f},
    // 18:00 Sunset
    {18.0f,
     {0.33f, 0.27f, 0.45f}, {0.24f, 0.18f, 0.29f}, {0.90f, 0.44f, 0.22f},
     {0.76f, 0.46f, 0.40f}, {0.18f, 0.18f, 0.44f},
     {1.00f, 0.48f, 0.24f}, 0.95f, 0.78f, 0.05f, 0.62f},
    // 19:00 Dusk / blue hour
    {19.0f,
     {0.25f, 0.28f, 0.44f}, {0.15f, 0.16f, 0.28f}, {0.24f, 0.24f, 0.37f},
     {0.17f, 0.18f, 0.32f}, {0.05f, 0.07f, 0.20f},
     {0.72f, 0.42f, 0.52f}, 0.32f, 0.45f, 0.55f, 0.95f},
    // 20:30 Night
    {20.5f,
     {0.19f, 0.25f, 0.41f}, {0.11f, 0.14f, 0.25f}, {0.34f, 0.42f, 0.62f},
     {0.070f, 0.100f, 0.190f}, {0.022f, 0.038f, 0.100f},
     {0.62f, 0.74f, 0.96f}, 0.42f, 0.66f, 1.00f, 1.00f},
    // 24:00 Midnight wrap
    {24.0f,
     {0.19f, 0.25f, 0.41f}, {0.11f, 0.14f, 0.25f}, {0.34f, 0.42f, 0.62f},
     {0.070f, 0.100f, 0.190f}, {0.022f, 0.038f, 0.100f},
     {0.62f, 0.74f, 0.96f}, 0.42f, 0.66f, 1.00f, 1.00f},
};

}  // namespace

float current_local_hour() {
    const std::time_t now = std::time(nullptr);
    std::tm lt{};
#if defined(_WIN32)
    localtime_s(&lt, &now);
#else
    localtime_r(&now, &lt);
#endif
    return static_cast<float>(lt.tm_hour) + static_cast<float>(lt.tm_min) / 60.0f +
           static_cast<float>(lt.tm_sec) / 3600.0f;
}

std::string format_hour(float hour) {
    float h = std::fmod(hour, 24.0f);
    if (h < 0.0f) h += 24.0f;
    int minutes = static_cast<int>(std::lround(h * 60.0f)) % (24 * 60);
    if (minutes < 0) minutes += 24 * 60;
    char text[8];
    std::snprintf(text, sizeof text, "%02d:%02d", minutes / 60, minutes % 60);
    return text;
}

std::string day_phase(float hour) {
    float h = std::fmod(hour, 24.0f);
    if (h < 0.0f) h += 24.0f;
    // Around the --time presets: dawn 5:45, noon 12:00, afternoon 15:00, sunset 17:51, dusk 19:00, night 22:30.
    if (h < 4.75f || h >= 20.5f) return "night";
    if (h < 6.75f) return "dawn";
    if (h < 10.0f) return "morning";
    if (h < 14.0f) return "day";
    if (h < 16.75f) return "afternoon";
    if (h < 18.5f) return "sunset";
    return "dusk";
}

std::string describe_hour(float hour) { return format_hour(hour) + " (" + day_phase(hour) + ")"; }

float DayClock::hour() const {
    if (mode_ == Mode::RealTime) return -1.0f;
    float h = std::fmod(hour_, 24.0f);
    if (h < 0.0f) h += 24.0f;
    return h;
}

void DayClock::set_real_time() { mode_ = Mode::RealTime; }

void DayClock::set_cycle(float minutes) {
    // Continue from the hour shown now rather than jumping: switching at dusk
    // should not teleport the sun to noon.
    hour_ = mode_ == Mode::RealTime ? current_local_hour() : hour();
    cycle_minutes_ = std::clamp(minutes, 1.0f, 1440.0f);
    mode_ = Mode::Cycle;
}

void DayClock::set_fixed(float hour) {
    float h = std::fmod(hour, 24.0f);
    if (h < 0.0f) h += 24.0f;
    hour_ = h;
    mode_ = Mode::Fixed;
}

void DayClock::update(float seconds) {
    if (mode_ != Mode::Cycle || seconds <= 0.0f) return;
    hour_ += seconds * (24.0f / (cycle_minutes_ * 60.0f));
    hour_ = std::fmod(hour_, 24.0f);
    if (hour_ < 0.0f) hour_ += 24.0f;
}

bool parse_time_of_day(const std::string& text, float* hour_out) {
    if (!hour_out || text.empty()) return false;
    std::string lower;
    lower.reserve(text.size());
    for (const char ch : text) {
        lower.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(ch))));
    }
    if (lower == "real" || lower == "auto" || lower == "now") {
        *hour_out = -1.0f;
        return true;
    }
    if (lower == "midnight") { *hour_out = 0.0f; return true; }
    if (lower == "dawn") { *hour_out = 5.75f; return true; }
    if (lower == "sunrise") { *hour_out = 6.35f; return true; }
    if (lower == "morning") { *hour_out = 9.0f; return true; }
    if (lower == "noon" || lower == "midday" || lower == "day") { *hour_out = 12.0f; return true; }
    if (lower == "afternoon") { *hour_out = 15.0f; return true; }
    if (lower == "golden") { *hour_out = 17.25f; return true; }
    if (lower == "sunset") { *hour_out = 17.85f; return true; }
    if (lower == "dusk" || lower == "twilight") { *hour_out = 19.0f; return true; }
    if (lower == "night") { *hour_out = 22.5f; return true; }

    const std::size_t colon = lower.find(':');
    if (colon != std::string::npos) {
        char* end_h = nullptr;
        char* end_m = nullptr;
        const float hh = std::strtof(lower.c_str(), &end_h);
        const float mm = std::strtof(lower.c_str() + colon + 1, &end_m);
        if (end_h != lower.c_str() + colon || end_m == lower.c_str() + colon + 1) return false;
        float h = std::fmod(hh + mm / 60.0f, 24.0f);
        if (h < 0.0f) h += 24.0f;
        *hour_out = h;
        return true;
    }
    char* end = nullptr;
    const float val = std::strtof(lower.c_str(), &end);
    if (end == lower.c_str() || *end != '\0' || !std::isfinite(val)) return false;
    float h = std::fmod(val, 24.0f);
    if (h < 0.0f) h += 24.0f;
    *hour_out = h;
    return true;
}

DayLighting compute_day_lighting(bool outdoors, float hour_override, bool storm, float storm_eva) {
    DayLighting d;
    if (!outdoors) {
        d.outdoors = false;
        d.light_dir = normalize(Vec3{-0.45f, 1.0f, 0.35f});
        d.sun_dir = d.light_dir;
        d.sun_color = {0.34f, 0.33f, 0.32f};
        d.sky_color = {0.72f, 0.71f, 0.70f};
        d.ground_color = {0.60f, 0.59f, 0.58f};
        d.fog_color = kIndoorFog;
        d.zenith_color = kIndoorFog;
        d.light_layer_tint = {1.0f, 1.0f, 1.0f};
        d.shadow_strength = 0.38f;
        d.window_glow = 0.0f;
        d.day_brightness = 1.0f;
        return d;
    }

    float hour = hour_override >= 0.0f ? std::fmod(hour_override, 24.0f) : current_local_hour();
    if (hour < 0.0f) hour += 24.0f;
    d.outdoors = true;
    d.hour = hour;

    constexpr std::size_t kCount = sizeof(kKeys) / sizeof(kKeys[0]);
    std::size_t hi = 1;
    while (hi + 1 < kCount && kKeys[hi].hour < hour) ++hi;
    const Keyframe& a = kKeys[hi - 1];
    const Keyframe& b = kKeys[hi];
    const float t = smoothstep(a.hour, b.hour, hour);

    d.sky_color = mix3(a.sky, b.sky, t);
    d.ground_color = mix3(a.ground, b.ground, t);
    d.sun_color = mix3(a.sun, b.sun, t);
    d.fog_color = mix3(a.fog, b.fog, t);
    d.zenith_color = mix3(a.zenith, b.zenith, t);
    d.sun_glow_color = mix3(a.glow_col, b.glow_col, t);
    d.sun_glow_strength = mix1(a.glow_str, b.glow_str, t);
    d.shadow_strength = mix1(a.shadow, b.shadow, t);
    d.star_strength = mix1(a.stars, b.stars, t);
    d.window_glow = mix1(a.window_glow, b.window_glow, t);

    // Sun arcs East (+X at 06:00) -> overhead (12:00) -> West (-X at 18:00),
    // tilted slightly South (+Z) so front facades stay readable while shadows
    // sweep cleanly across the world from West (morning) to East (evening).
    const float day_theta = (hour - 6.0f) * (kPi / 12.0f);
    const float sx = std::cos(day_theta) * 0.96f;
    const float sy = std::sin(day_theta) * 0.94f;
    constexpr float sz = 0.28f;
    const Vec3 astro_sun = normalize(Vec3{sx, sy, sz});

    // The moon goes round low in the south from 18:00 to 06:00: its shadows are long, and he
    // sees it when he looks up.
    const float night_h = (hour >= 18.0f) ? (hour - 18.0f) : (hour + 6.0f);
    const float moon_theta = night_h * (kPi / 12.0f);
    const Vec3 moon_dir = normalize(Vec3{std::cos(moon_theta) * 0.80f,
                                         0.34f + 0.22f * std::sin(moon_theta), 0.52f});

    // Smoothly fade cast shadow strength to 0 right across the sun<->moon
    // handoff at dusk (18.6) and dawn (5.5) so shadows never pop.
    const bool sun_active = (hour >= 5.5f && hour < 18.6f);
    float caster_fade = 1.0f;
    if (sun_active) {
        d.light_dir = normalize(Vec3{sx, std::max(sy, 0.28f), sz});
        d.sun_dir = astro_sun;
        caster_fade = smoothstep(5.5f, 6.1f, hour) * (1.0f - smoothstep(18.1f, 18.6f, hour));
    } else {
        d.light_dir = moon_dir;
        d.sun_dir = moon_dir;
        if (hour >= 18.6f) {
            caster_fade = smoothstep(18.6f, 19.6f, hour);
        } else {
            caster_fade = 1.0f - smoothstep(4.6f, 5.5f, hour);
        }
    }
    d.shadow_strength *= caster_fade;

    const float lum =
        0.299f * (d.sky_color.x + d.sun_color.x) +
        0.587f * (d.sky_color.y + d.sun_color.y) +
        0.114f * (d.sky_color.z + d.sun_color.z);
    d.day_brightness = std::clamp(lum / 1.08f, 0.18f, 1.0f);

    if (storm) {
        const float s = std::clamp(storm_eva, 0.35f, 1.0f);
        const Vec3 storm_fog = Vec3{0.40f, 0.44f, 0.52f} * d.day_brightness;
        const Vec3 storm_zenith = Vec3{0.24f, 0.28f, 0.36f} * d.day_brightness;
        d.fog_color = mix3(d.fog_color, storm_fog, s);
        d.zenith_color = mix3(d.zenith_color, storm_zenith, s);
        d.sun_color = d.sun_color * (1.0f - 0.55f * s);
        d.shadow_strength *= (1.0f - 0.65f * s);
        d.star_strength *= (1.0f - s);
        d.sun_glow_strength *= (1.0f - 0.85f * s);
        d.window_glow = std::max(d.window_glow, 0.28f * s);
    }

    // Blended water and smoke light layers track outdoor ambient + direct tone.
    d.light_layer_tint = {
        std::clamp(d.sky_color.x + d.sun_color.x * 0.72f, 0.14f, 1.10f),
        std::clamp(d.sky_color.y + d.sun_color.y * 0.72f, 0.18f, 1.10f),
        std::clamp(d.sky_color.z + d.sun_color.z * 0.72f, 0.26f, 1.10f),
    };
    return d;
}

}  // namespace log2v
