// Automatic 3D follow camera: smoothly tracks the player with subtle velocity
// look-ahead, trails yaw behind lateral/forward movement without spinning on
// reverse, adapts pitch and distance over cliffs, buildings, and indoors, and
// yields immediately to manual orbit controls.
#pragma once

#include <cstddef>
#include <cstdint>

#include "core/Math.h"
#include "render/Camera.h"

namespace log2v {

struct AutoCameraObstacleBox {
    Vec3 lo{};
    Vec3 hi{};  // world px
};

struct AutoCameraWorld {
    bool on_plan = false;  // HeightModel::planned: what is lifted stays on its art row
    int origin_x = 0;
    int origin_z = 0;
    float base_y = 0.0f;
    int grid_w = 0;
    int grid_h = 0;
    const std::int16_t* surface_top = nullptr;  // grid_w * grid_h, tiles relative to base_y (-1 = empty)
    const AutoCameraObstacleBox* props = nullptr;
    std::size_t prop_count = 0;
};

struct AutoCameraInput {
    bool enabled = false;
    bool follow_player = false;
    bool indoors = false;
    bool in_dialogue = false;
    bool paused = false;
    bool manual_yaw = false;  // user rotated yaw this frame ([ ] or right-drag)
    std::uint64_t area = 0;

    bool has_player = false;
    float player_art_x = 0.0f;
    float player_art_y = 0.0f;
    float player_lift = 0.0f;

    float screen_art_x = 0.0f;
    float screen_art_y = 0.0f;
    float screen_lift = 0.0f;

    CameraSettings base;
};

struct AutoCameraOutput {
    float art_x = 0.0f;
    float art_y = 0.0f;
    float lift = 0.0f;
    CameraSettings camera;
};

class AutoCamera {
public:
    AutoCameraOutput update(const AutoCameraInput& in, const AutoCameraWorld& world);
    // The walker crossed a stitched seam into `area` (Renderer::Handoff):
    // the focus keeps its place in the new area's coordinates and eases onto
    // the new default rather than jumping there. Its height keeps its step
    // over the walker's ground: the new map's own height solve can stand the
    // whole world levels above the same map drawn as a neighbour, and a
    // camera eased up from below meanwhile looks out from under the trees.
    void carry(float art_dx, float art_dy, std::uint64_t area);

private:
    bool initialized_ = false;
    std::uint64_t area_ = 0;
    bool was_enabled_ = false;
    bool blending_out_ = false;
    bool carried_ = false;  // blending_out_ after a seam: a slower ease
    bool carry_lift_ = false;  // next update: focus_lift_ = default + carried step
    float last_default_lift_ = 0.0f;

    float focus_x_ = 0.0f;
    float focus_y_ = 0.0f;
    float focus_lift_ = 0.0f;

    bool last_player_valid_ = false;
    float last_px_ = 0.0f;
    float last_py_ = 0.0f;
    float vel_x_ = 0.0f;
    float vel_y_ = 0.0f;
    float look_x_ = 0.0f;
    float look_y_ = 0.0f;

    float yaw_ = 0.0f;
    float pitch_offset_ = 0.0f;
    float dist_offset_ = 0.0f;
    int manual_cooldown_ = 0;
};

}  // namespace log2v
