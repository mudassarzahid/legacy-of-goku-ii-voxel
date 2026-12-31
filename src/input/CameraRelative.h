// Camera-relative D-pad intent and closed-loop 8-way steering (docs/game-format.md).
//
// Walking moves 1.25 px/frame per held axis (diagonals unnormalised); running is
// 2.5 px/frame along its cardinal and tolerates a minor axis (up to atan(0.5) = 26.6 deg)
// as long as the major key holds and the tap began on one cardinal. AnalogWalk
// pulses the minor axis from measured drift and holds it when blocked to slide around corners.
#pragma once

#include <cstdint>

namespace log2v {

struct DpadBits {
    std::uint32_t up, down, left, right;
};

// A wanted direction of travel in the game's world (x east, y south), unit
// length when `active`.
struct MoveIntent {
    bool active = false;
    float x = 0.0f, y = 0.0f;
};

// The pressed D-pad as a screen direction turned into the world by the
// camera. `yaw_deg` as in CameraSettings: the eye orbits to (sin yaw, cos yaw)
// of the focus on the ground plane (x right, z towards the player at yaw 0).
MoveIntent camera_relative_intent(std::uint32_t keys, float yaw_deg, const DpadBits& bits);

class AnalogWalk {
public:
    void reset();
    // The keys for the next emulated frame: `keys` with its D-pad replaced by
    // the 8-way direction that keeps the player on `intent`.
    std::uint32_t keys(std::uint32_t keys, const MoveIntent& intent, const DpadBits& bits);
    // After that frame: the player's feet in world px (`valid` false when the
    // player could not be found).
    void observe(bool valid, float x, float y);

private:
    // Major axis: 0 east, 1 south, 2 west, 3 north; minor_ is +1 / -1 the
    // next axis clockwise / anticlockwise.
    int major_ = -1;
    int minor_ = 0;
    float normal_x_ = 0.0f, normal_y_ = 0.0f;  // unit normal of the intent, minor side
    float lateral_ = 0.0f;  // px the path drifted to the minor side (+) of the intent
    int held_ = 0;          // frames the current major key has been held
    int blocked_ = 0;       // consecutive frames the held major key did not move the player
    bool pressed_minor_ = false;
    bool have_pos_ = false;
    float last_x_ = 0.0f, last_y_ = 0.0f;
};

}  // namespace log2v
