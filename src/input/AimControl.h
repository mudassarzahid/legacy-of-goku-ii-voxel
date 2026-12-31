// Resolves independent walk and aim headings from keys, sticks, pointer, and camera:
//   - First person: looks along camera yaw and walks relative to it.
//   - Left Shift held: Left/Right turn the aim heading, Up/Down walk along it.
//   - Pointer down: fires toward the pointer regardless of walk direction.
//   - Otherwise: aims where he walks (8-way keys or analog stick).
#pragma once

#include <cstdint>

#include "input/CameraRelative.h"

namespace log2v {

struct AimInput {
    std::uint32_t keys = 0;  // GBA keys as pressed
    float yaw_deg = 0.0f;    // the camera's
    float walk_yaw_deg = 0.0f;  // the one the held keys go by (AppSession::walk_intent)
    bool relative = false;   // on the field, in 3D, nobody talking
    bool first_person = false;
    bool turning = false;       // Left Shift
    MoveIntent pointer;         // towards what the pointer is on, while its button is down
    float stick_x = 0.0f, stick_y = 0.0f;  // the left one, right and down positive
    MoveIntent facing;          // current aim direction
};

struct AimOutput {
    std::uint32_t keys = 0;  // for the game, before WalkSteer gives them its D-pad
    MoveIntent walk;
    MoveIntent aim;  // active only where it is not simply where he walks
};

class AimControl {
public:
    // Once a frame.
    AimOutput update(const AimInput& in, const DpadBits& bits, std::uint32_t fire);

    static constexpr float kDeadZone = 0.30f;  // of a stick
    static constexpr float kSlowTurn = 0.7f, kFastTurn = 2.8f;  // degrees a frame
    static constexpr int kSlowFrames = 10;

private:
    bool turning_ = false;
    float heading_ = 0.0f;  // degrees, 0 east, 90 south
    int held_ = 0;          // frames the same way
    int way_ = 0;
};

// The view direction on the ground of a camera at `yaw_deg`.
MoveIntent view_direction(float yaw_deg);

}  // namespace log2v
