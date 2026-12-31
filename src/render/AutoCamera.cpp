#include "render/AutoCamera.h"

#include <algorithm>
#include <cmath>

namespace log2v {
namespace {

constexpr float kPi = 3.14159265358979f;
constexpr float kDegToRad = kPi / 180.0f;

// Camera pitch / distance bounds matching the play loop's limits (AppLoop.cpp).
constexpr float kMinPitch = 25.0f;
constexpr float kMaxPitch = 80.0f;
constexpr float kMaxAutoPitch = 68.0f;
constexpr float kMinDistance = 90.0f;
constexpr float kMaxDistance = 320.0f;
constexpr float kMinAutoDistance = 96.0f;

// Indoor framing guardrails so low outdoor pitch/far zoom do not clip room walls.
constexpr float kIndoorMinPitch = 42.0f;
constexpr float kIndoorMaxDistance = 195.0f;

// Trailing yaw steering (degrees per 60 Hz display frame).
constexpr float kMaxYawStep = 0.90f;
constexpr int kManualYawCooldownFrames = 105;  // ~1.75 s at 60 Hz

int floor_div8(int v) { return v >= 0 ? v / 8 : -((-v + 7) / 8); }

float wrap_angle_deg(float deg) {
    float r = std::remainder(deg, 360.0f);
    if (r <= -180.0f) r += 360.0f;
    return r;
}

float obstacle_height_at(const AutoCameraWorld& world, float wx, float wz) {
    float h = -1e6f;
    if (world.surface_top && world.grid_w > 0 && world.grid_h > 0) {
        const int gx = floor_div8(static_cast<int>(std::floor(wx)) - world.origin_x);
        const int gz = floor_div8(static_cast<int>(std::floor(wz)) - world.origin_z);
        if (gx >= 0 && gz >= 0 && gx < world.grid_w && gz < world.grid_h) {
            const std::int16_t top = world.surface_top[static_cast<std::size_t>(gz * world.grid_w + gx)];
            if (top >= 0) h = std::max(h, world.base_y + static_cast<float>(top) * 8.0f);
        }
    }
    if (world.props) {
        for (std::size_t i = 0; i < world.prop_count; ++i) {
            const AutoCameraObstacleBox& b = world.props[i];
            if (wx >= b.lo.x && wx <= b.hi.x && wz >= b.lo.z && wz <= b.hi.z) {
                h = std::max(h, b.hi.y);
            }
        }
    }
    return h;
}

// Marches from `target` (world px, player torso) toward the candidate camera eye
// and returns the earliest normalized ray parameter t in [0.15, 1.0] blocked by
// terrain/cliffs/buildings rising above the sightline (1.0 = clear).
float sightline_clear_t(const AutoCameraWorld& world, const Vec3& target, float floor_y,
                        float yaw_deg, float pitch_deg, float distance) {
    const float pitch = pitch_deg * kDegToRad;
    const float yaw = yaw_deg * kDegToRad;
    const float horiz = distance * std::cos(pitch);
    const float height = distance * std::sin(pitch);
    const Vec3 ray{std::sin(yaw) * horiz, height, std::cos(yaw) * horiz};

    constexpr int kSteps = 18;
    constexpr float kStartT = 0.15f;
    constexpr float kMinObstacleRise = 14.0f;  // ignore flat ground / 1-tile curbs
    constexpr float kClearance = 10.0f;

    for (int i = 0; i <= kSteps; ++i) {
        const float t = kStartT + (1.0f - kStartT) * (static_cast<float>(i) / static_cast<float>(kSteps));
        const Vec3 p = target + ray * t;
        const float oh = obstacle_height_at(world, p.x, p.z);
        if (oh > floor_y + kMinObstacleRise && oh > p.y - kClearance) {
            return t;
        }
    }
    return 1.0f;
}

void solve_occlusion_targets(const AutoCameraWorld& world, const Vec3& target, float floor_y,
                             bool indoors, float yaw_deg, const CameraSettings& base,
                             float* want_pitch_off, float* want_dist_off, float* yaw_nudge) {
    float p_off = 0.0f;
    float d_off = 0.0f;
    float nudge = 0.0f;

    if (indoors) {
        if (base.pitch_deg < kIndoorMinPitch) p_off = kIndoorMinPitch - base.pitch_deg;
        if (base.distance > kIndoorMaxDistance) d_off = kIndoorMaxDistance - base.distance;
    }

    const float cur_p = std::clamp(base.pitch_deg + p_off, kMinPitch, kMaxPitch);
    const float cur_d = std::clamp(base.distance + d_off, kMinDistance, kMaxDistance);
    const float clear_t = sightline_clear_t(world, target, floor_y, yaw_deg, cur_p, cur_d);
    if (clear_t < 1.0f) {
        // Stage 1: tilt upward to see cleanly over cliffs/buildings.
        const float max_p = std::max(cur_p, kMaxAutoPitch);
        bool cleared = false;
        for (int step = 1; step <= 12; ++step) {
            const float try_p = std::min(cur_p + static_cast<float>(step * 4), max_p);
            if (sightline_clear_t(world, target, floor_y, yaw_deg, try_p, cur_d) >= 1.0f) {
                p_off = try_p - base.pitch_deg;
                cleared = true;
                break;
            }
            if (try_p >= max_p) break;
        }
        // Stage 2: still blocked at max auto pitch -> pull spring-arm closer and
        // bias yaw gently toward whichever side is more open.
        if (!cleared) {
            p_off = max_p - base.pitch_deg;
            const float hi_t = sightline_clear_t(world, target, floor_y, yaw_deg, max_p, cur_d);
            const float safe_d = std::clamp(cur_d * std::max(0.45f, hi_t - 0.08f), kMinAutoDistance, cur_d);
            d_off = safe_d - base.distance;
            if (!indoors) {
                const float t_left = sightline_clear_t(world, target, floor_y, yaw_deg - 14.0f, cur_p, cur_d);
                const float t_right = sightline_clear_t(world, target, floor_y, yaw_deg + 14.0f, cur_p, cur_d);
                if (t_left - t_right > 0.15f) nudge = -0.35f;
                else if (t_right - t_left > 0.15f) nudge = 0.35f;
            }
        }
    }

    *want_pitch_off = p_off;
    *want_dist_off = d_off;
    *yaw_nudge = nudge;
}

}  // namespace

void AutoCamera::carry(float art_dx, float art_dy, std::uint64_t area) {
    if (!initialized_) return;
    area_ = area;
    focus_x_ += art_dx;
    focus_y_ += art_dy;
    focus_lift_ -= last_default_lift_;
    carry_lift_ = true;
    last_px_ += art_dx;
    last_py_ += art_dy;
    if (!was_enabled_) {
        blending_out_ = true;
        carried_ = true;
    }
}

AutoCameraOutput AutoCamera::update(const AutoCameraInput& in, const AutoCameraWorld& world) {
    const float default_x = (in.follow_player && in.has_player) ? in.player_art_x : in.screen_art_x;
    const float default_y = (in.follow_player && in.has_player) ? in.player_art_y : in.screen_art_y;
    const float default_lift = in.has_player ? in.player_lift : in.screen_lift;

    const bool area_changed = !initialized_ || area_ != in.area;
    if (area_changed) {
        initialized_ = true;
        area_ = in.area;
        blending_out_ = false;
        focus_x_ = (in.enabled && in.has_player) ? in.player_art_x : default_x;
        focus_y_ = (in.enabled && in.has_player) ? in.player_art_y : default_y;
        focus_lift_ = default_lift;
        last_player_valid_ = in.has_player;
        last_px_ = in.player_art_x;
        last_py_ = in.player_art_y;
        vel_x_ = vel_y_ = 0.0f;
        look_x_ = look_y_ = 0.0f;
        yaw_ = wrap_angle_deg(in.base.yaw_deg);
        pitch_offset_ = 0.0f;
        dist_offset_ = 0.0f;
        manual_cooldown_ = 0;
    }
    if (carry_lift_) {
        focus_lift_ += default_lift;
        carry_lift_ = false;
    }
    last_default_lift_ = default_lift;

    // ---- auto camera OFF: preserve exact classic behavior (with smooth exit) ---
    if (!in.enabled) {
        if (was_enabled_) {
            blending_out_ = true;
            was_enabled_ = false;
        }
        focus_lift_ += (default_lift - focus_lift_) * 0.12f;
        AutoCameraOutput out;
        out.lift = focus_lift_;
        out.camera = in.base;
        if (blending_out_) {
            // Across a seam the two maps' framings can stand 30 tiles apart
            // (the game's camera stops at each map's edge): about half a
            // second, not a lurch.
            const float rate = carried_ ? 0.1f : 0.18f;
            focus_x_ += (default_x - focus_x_) * rate;
            focus_y_ += (default_y - focus_y_) * rate;
            pitch_offset_ *= 0.85f;
            dist_offset_ *= 0.85f;
            out.art_x = focus_x_;
            out.art_y = focus_y_;
            out.camera.pitch_deg = std::clamp(in.base.pitch_deg + pitch_offset_, kMinPitch, kMaxPitch);
            out.camera.distance = std::clamp(in.base.distance + dist_offset_, kMinDistance, kMaxDistance);
            if (std::fabs(default_x - focus_x_) < 0.25f &&
                std::fabs(default_y - focus_y_) < 0.25f &&
                std::fabs(pitch_offset_) < 0.05f &&
                std::fabs(dist_offset_) < 0.2f) {
                blending_out_ = false;
                carried_ = false;
                pitch_offset_ = 0.0f;
                dist_offset_ = 0.0f;
            }
        } else {
            focus_x_ = default_x;
            focus_y_ = default_y;
            out.art_x = default_x;
            out.art_y = default_y;
        }
        last_player_valid_ = in.has_player;
        last_px_ = in.player_art_x;
        last_py_ = in.player_art_y;
        vel_x_ = vel_y_ = look_x_ = look_y_ = 0.0f;
        return out;
    }

    // ---- auto camera ON -------------------------------------------------------
    if (!was_enabled_) {
        was_enabled_ = true;
        blending_out_ = false;
        yaw_ = wrap_angle_deg(in.base.yaw_deg);
        manual_cooldown_ = 0;
        last_player_valid_ = in.has_player;
        last_px_ = in.player_art_x;
        last_py_ = in.player_art_y;
        vel_x_ = vel_y_ = look_x_ = look_y_ = 0.0f;
    }

    // Track smoothed player displacement (in horizontal art px, immune to stair lift).
    if (in.has_player) {
        if (!in.paused && last_player_valid_) {
            const float dx = in.player_art_x - last_px_;
            const float dy = in.player_art_y - last_py_;
            if (std::hypot(dx, dy) < 24.0f) {
                vel_x_ += (dx - vel_x_) * 0.22f;
                vel_y_ += (dy - vel_y_) * 0.22f;
            } else {
                vel_x_ *= 0.5f;
                vel_y_ *= 0.5f;
            }
        }
        last_px_ = in.player_art_x;
        last_py_ = in.player_art_y;
        last_player_valid_ = true;
    } else {
        last_player_valid_ = false;
        if (!in.paused) {
            vel_x_ *= 0.85f;
            vel_y_ *= 0.85f;
        }
    }

    // Subtle look-ahead along travel direction.
    const float speed = std::hypot(vel_x_, vel_y_);
    float want_lx = 0.0f, want_ly = 0.0f;
    if (in.has_player && !in.in_dialogue && speed > 0.15f) {
        const float max_ahead = in.indoors ? 6.0f : 18.0f;
        const float ahead = max_ahead * std::clamp((speed - 0.15f) / 1.4f, 0.0f, 1.0f);
        want_lx = (vel_x_ / speed) * ahead;
        want_ly = (vel_y_ / speed) * ahead;
    }
    if (!in.paused) {
        look_x_ += (want_lx - look_x_) * 0.07f;
        look_y_ += (want_ly - look_y_) * 0.07f;
    }

    const float target_x = in.has_player ? (in.player_art_x + look_x_) : in.screen_art_x;
    const float target_y = in.has_player ? (in.player_art_y + look_y_) : in.screen_art_y;
    focus_x_ += (target_x - focus_x_) * 0.16f;
    focus_y_ += (target_y - focus_y_) * 0.16f;
    focus_lift_ += (default_lift - focus_lift_) * 0.12f;

    // Automatic yaw steering: trails behind lateral/forward-diagonal movement,
    // stays steady when walking toward the camera, returns to front view indoors.
    if (in.manual_yaw) {
        yaw_ = wrap_angle_deg(in.base.yaw_deg);
        manual_cooldown_ = kManualYawCooldownFrames;
    } else if (!in.paused) {
        if (manual_cooldown_ > 0) {
            --manual_cooldown_;
        } else if (in.indoors) {
            const float delta = wrap_angle_deg(-yaw_);
            yaw_ = wrap_angle_deg(yaw_ + std::clamp(delta * 0.05f, -1.2f, 1.2f));
            if (std::fabs(yaw_) < 0.05f) yaw_ = 0.0f;
        } else if (!in.in_dialogue && in.has_player && speed > 0.35f) {
            const float mx = vel_x_ / speed;
            const float mz = vel_y_ / speed;
            const float rad = yaw_ * kDegToRad;
            const float fwd_x = -std::sin(rad), fwd_z = -std::cos(rad);
            const float right_x = std::cos(rad), right_z = -std::sin(rad);
            const float fwd_dot = mx * fwd_x + mz * fwd_z;
            const float side_dot = mx * right_x + mz * right_z;
            // Suppress auto-turn when walking directly toward the camera (S).
            const float dir_w = std::clamp((fwd_dot + 0.55f) / 0.45f, 0.0f, 1.0f);
            const float spd_w = std::clamp((speed - 0.35f) / 1.15f, 0.0f, 1.0f);
            if (dir_w > 0.0f && std::fabs(side_dot) > 0.08f) {
                yaw_ = wrap_angle_deg(yaw_ - side_dot * dir_w * spd_w * kMaxYawStep);
            }
        }
    }

    // Occlusion & indoor pitch/distance adjustment.
    const float lift_px = focus_lift_ * 8.0f;
    const Vec3 target_w{focus_x_, lift_px + in.base.look_height + 8.0f, focus_y_ + (world.on_plan ? 0.0f : lift_px)};
    float want_p = 0.0f, want_d = 0.0f, yaw_nudge = 0.0f;
    solve_occlusion_targets(world, target_w, lift_px, in.indoors, yaw_, in.base,
                            &want_p, &want_d, &yaw_nudge);
    if (area_changed) {
        pitch_offset_ = want_p;
        dist_offset_ = want_d;
    } else {
        // Fast to clear an obstacle, gentle to settle back.
        const float p_alpha = want_p > pitch_offset_ ? 0.16f : 0.05f;
        const float d_alpha = want_d < dist_offset_ ? 0.16f : 0.05f;
        pitch_offset_ += (want_p - pitch_offset_) * p_alpha;
        dist_offset_ += (want_d - dist_offset_) * d_alpha;
        if (!in.paused && !in.manual_yaw && manual_cooldown_ == 0 && !in.in_dialogue && yaw_nudge != 0.0f) {
            yaw_ = wrap_angle_deg(yaw_ + yaw_nudge);
        }
    }

    AutoCameraOutput out;
    out.art_x = focus_x_;
    out.art_y = focus_y_;
    out.lift = focus_lift_;
    out.camera = in.base;
    out.camera.yaw_deg = yaw_;
    out.camera.pitch_deg = std::clamp(in.base.pitch_deg + pitch_offset_, kMinPitch, kMaxPitch);
    out.camera.distance = std::clamp(in.base.distance + dist_offset_, kMinDistance, kMaxDistance);
    return out;
}

}  // namespace log2v
