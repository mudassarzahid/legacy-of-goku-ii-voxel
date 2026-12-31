// The camera by keys, mouse and stick, from high above the map down into the player's own eyes,
// and which way he walks and looks by it.
#include "app/AppSession.h"

#include <algorithm>
#include <cmath>

#include "input/GbaKeys.h"

namespace log2v {
namespace {

constexpr float kFarthest = 320.0f, kSteepest = 80.0f;
constexpr float kLevelLook = 4.0f, kOverShoulder = 20.0f;  // degrees down, as the view comes there

enum class Zone { Above, Shoulder, Eyes };
Zone zone_of(float distance) { return first_person(distance) ? Zone::Eyes : distance < kShoulder ? Zone::Shoulder : Zone::Above; }

}  // namespace

void AppSession::zoom(float by) {
    const Zone was = zone_of(distance_);
    // The map's edge may hold the camera nearer than asked: in goes from there, or the key seems
    // dead, and out does not wind up past it, though leaving the edge restores what was asked.
    const float held = voxel_enabled_ ? renderer_.zoom_limit() : 0.0f;
    if (by < 0.0f) {
        if (held > 0.0f) distance_ = std::min(distance_, held);
        distance_ += by;
        if (first_person(distance_)) distance_ = 0.0f;
    } else {
        distance_ = std::min(held > 0.0f ? std::max(distance_, held) : kFarthest, std::max(distance_, kOwnEyes) + by);
    }
    // Near him it looks ahead, not down on him; above again, as before.
    const Zone now = zone_of(distance_);
    if (now == was) return;
    if (was == Zone::Above) pitch_outside_ = pitch_;
    pitch_goal_ = now == Zone::Above ? pitch_outside_ : now == Zone::Eyes ? kLevelLook : std::min(kOverShoulder, pitch_outside_);
    pitch_eases_ = true;
    mouse_free_ = false;
}

// The mouse is the game's in first person only, and never while something else wants it.
void AppSession::hold_mouse(const RuntimeInput& actions) {
    if (actions.escape) mouse_free_ = true;
    if (actions.click) mouse_free_ = false;
    const Uint32 window = SDL_GetWindowFlags(window_);
    const bool ours = (window & SDL_WINDOW_INPUT_FOCUS) != 0 && (window & SDL_WINDOW_HIDDEN) == 0;
    const bool hold = own_eyes() && ours && !mouse_free_ && !paused_ && !console_.open();
    if (hold == mouse_held_) return;
    mouse_held_ = SDL_SetRelativeMouseMode(hold ? SDL_TRUE : SDL_FALSE) == 0 && hold;
    SDL_GetRelativeMouseState(nullptr, nullptr);
}

bool AppSession::steer_camera(const RuntimeInput& actions, const Sticks& sticks) {
    bool manual_yaw = false;
    const auto turn = [&](float yaw, float pitch) {
        if (yaw != 0.0f) manual_yaw = true;
        if (pitch != 0.0f) pitch_eases_ = false;
        yaw_ += yaw;
        pitch_ = std::clamp(pitch_ + pitch, lowest_pitch(distance_), kSteepest);
    };
    const auto held = [&](SDL_Keycode key) { return pressed_.count(key) != 0; };
    if (held(SDLK_MINUS) || held(SDLK_KP_MINUS)) zoom(2.0f);
    if (held(SDLK_EQUALS) || held(SDLK_PLUS) || held(SDLK_KP_PLUS)) zoom(-2.0f);
    if (actions.wheel != 0.0f && voxel_enabled_) zoom(-9.0f * actions.wheel);
    const bool inside = own_eyes();
    turn(1.5f * static_cast<float>(held(SDLK_RIGHTBRACKET) - held(SDLK_LEFTBRACKET)), static_cast<float>(held(SDLK_QUOTE) - held(SDLK_SEMICOLON)));
    // With Left Shift the arrows turn his head.
    if (inside && held(SDLK_LSHIFT)) {
        const std::uint32_t keys = read_gba_keys(pressed_, keybinds_, nullptr);
        turn(2.0f * static_cast<float>(((keys & kKeyLeft) != 0) - ((keys & kKeyRight) != 0)), 1.2f * static_cast<float>(((keys & kKeyDown) != 0) - ((keys & kKeyUp) != 0)));
    }
    const auto bent = [](float v) { return std::abs(v) < AimControl::kDeadZone * 0.5f ? 0.0f : v * std::abs(v); };
    if (bent(sticks.right_x) != 0.0f || bent(sticks.right_y) != 0.0f) turn(-3.0f * bent(sticks.right_x), 1.8f * bent(sticks.right_y));

    hold_mouse(actions);
    // Keep the camera angle while the command bar owns the mouse.
    const bool camera_free = free_look_ || auto_camera_ || (voxel_enabled_ && distance_ < kShoulder);
    if (mouse_held_) {
        int dx = 0, dy = 0;
        SDL_GetRelativeMouseState(&dx, &dy);
        turn(-0.16f * static_cast<float>(dx), 0.13f * static_cast<float>(dy));
        mouse_drag_ = false;
    } else if (camera_free && !console_.open()) {
        int mx = 0, my = 0;
        const Uint32 buttons = SDL_GetMouseState(&mx, &my);
        if (buttons & SDL_BUTTON(SDL_BUTTON_RIGHT)) {
            if (mouse_drag_) turn(static_cast<float>(mx - mouse_x_) * 0.4f, static_cast<float>(my - mouse_y_) * 0.3f);
            mouse_x_ = mx;
            mouse_y_ = my;
            mouse_drag_ = true;
        } else {
            mouse_drag_ = false;
        }
    } else if (camera_free) {
        mouse_drag_ = false;
    } else {
        yaw_ *= 0.85f;
        if (std::fabs(yaw_) < 0.05f) yaw_ = 0.0f;
    }
    if (pitch_eases_) {
        pitch_ += (pitch_goal_ - pitch_) * 0.16f;
        pitch_eases_ = std::fabs(pitch_goal_ - pitch_) > 0.2f;
    }
    pitch_ = std::clamp(pitch_, lowest_pitch(distance_), kSteepest);
    return manual_yaw;
}

// The D-pad walks relative to the camera as it stood when the keys were
// pressed: the auto camera swinging behind the walker must not turn a held
// direction (it would walk him in circles); only a new press or the player's
// own yaw input takes the new angle.
AimOutput AppSession::walk_intent(std::uint32_t gba_keys, const Sticks& sticks, bool manual_yaw) {
    const std::uint32_t screen_dpad = gba_keys & kKeyDpad;
    if (screen_dpad != input_dpad_ || manual_yaw || !auto_camera_) input_yaw_ = yaw_;
    input_dpad_ = screen_dpad;
    AimInput in;
    in.keys = gba_keys;
    in.yaw_deg = yaw_;
    in.walk_yaw_deg = input_yaw_;
    in.relative = walk_relative_;
    in.first_person = own_eyes();
    in.turning = pressed_.count(SDLK_LSHIFT) != 0;
    in.stick_x = sticks.left_x;
    in.stick_y = sticks.left_y;
    in.facing = look_;
    if (in.first_person && in.turning) in.keys &= ~kKeyDpad;  // they turn his head
    clicked_ = clicked_ && (SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON(SDL_BUTTON_LEFT)) != 0;
    if (clicked_ && walk_relative_ && !paused_) {
        if (in.first_person) {
            in.pointer = view_direction(yaw_);
        } else {
            int mx = 0, my = 0;
            SDL_GetMouseState(&mx, &my);
            const float w = static_cast<float>(renderer_.width()) / drawable_scale_, h = static_cast<float>(renderer_.height()) / drawable_scale_;
            in.pointer.active = renderer_.direction_to(static_cast<float>(mx) / w, static_cast<float>(my) / h, &in.pointer.x, &in.pointer.y);
        }
    }
    const AimOutput out = aim_.update(in, kDpad, kKeyB);
    if (const MoveIntent& look = out.aim.active ? out.aim : out.walk; look.active) {
        look_ = look;
        render_options_.move_x = look.x;
        render_options_.move_y = look.y;
    } else {
        render_options_.move_x = render_options_.move_y = 0.0f;
    }
    render_options_.aims = out.aim.active;
    return out;
}

}  // namespace log2v
