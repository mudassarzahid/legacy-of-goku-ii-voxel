// Real-world time-of-day outdoor lighting, sun/moon trajectory, sky palette,
// and building window glow curves. Indoors keeps neutral lighting and dark
// unmapped edges.
#pragma once

#include <string>

#include "core/Math.h"

namespace log2v {

struct DayLighting {
    bool outdoors = false;
    float hour = 12.0f;            // [0, 24) solar hour
    Vec3 light_dir{0.0f, 1.0f, 0.0f};  // active directional light / shadow caster
    Vec3 sun_dir{0.0f, 1.0f, 0.0f};    // astronomical sun/moon halo direction in sky
    Vec3 sun_color{0.34f, 0.33f, 0.32f};
    Vec3 sky_color{0.72f, 0.71f, 0.70f};
    Vec3 ground_color{0.60f, 0.59f, 0.58f};
    Vec3 fog_color{0.055f, 0.055f, 0.07f};
    Vec3 zenith_color{0.055f, 0.055f, 0.07f};
    Vec3 sun_glow_color{1.0f, 1.0f, 1.0f};
    Vec3 light_layer_tint{1.0f, 1.0f, 1.0f};
    float sun_glow_strength = 0.0f;
    float star_strength = 0.0f;
    float shadow_strength = 0.38f;
    float window_glow = 0.0f;
    float day_brightness = 1.0f;   // 0..1 overall ambient luminance (tints rain/weather)
};

// Current local wall-clock hour in [0, 24).
float current_local_hour();

// "HH:MM" for a [0, 24) solar hour (the command bar's clock).
std::string format_hour(float hour);

// The part of the day an hour falls in, as --time names them: night, dawn,
// morning, day, afternoon, sunset, dusk.
std::string day_phase(float hour);

// "18:20 (sunset)": what a saved state says about its lighting.
std::string describe_hour(float hour);

// How outdoor time advances with the game: the player's wall clock, a
// compressed day-night cycle (like Minecraft's), or an hour held fixed. The
// command bar's /time and /set-time drive this; `hour()` feeds
// RenderOptions::time_of_day (< 0: real clock).
class DayClock {
public:
    enum class Mode { RealTime, Cycle, Fixed };

    Mode mode() const { return mode_; }
    float hour() const;  // < 0 for the real clock, else [0, 24)
    float cycle_minutes() const { return cycle_minutes_; }
    void set_real_time();
    // One full 24-hour day in `minutes` of game time (clamped to 1..1440),
    // starting from the hour shown now.
    void set_cycle(float minutes);
    void set_fixed(float hour);
    // Advances the cycle by `seconds` of game time; no-op otherwise.
    void update(float seconds);

private:
    Mode mode_ = Mode::RealTime;
    float cycle_minutes_ = 20.0f;
    float hour_ = 12.0f;
};

// Parses "--time" / LOG2V_TIME values: "real", "auto", named presets ("dawn",
// "sunrise", "morning", "noon", "afternoon", "golden", "sunset", "dusk",
// "night", "midnight"), "HH:MM", or decimal hours (e.g. "18.5").
// Sets *hour_out to < 0 for real-world clock or [0, 24) for a fixed time.
bool parse_time_of_day(const std::string& text, float* hour_out);

// Computes the full lighting and sky state for one frame.
// `hour_override` < 0 uses the real-world local clock.
DayLighting compute_day_lighting(bool outdoors, float hour_override, bool storm = false,
                                 float storm_eva = 0.0f);

}  // namespace log2v
