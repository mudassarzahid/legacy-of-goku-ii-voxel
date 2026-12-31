#pragma once

#include <cmath>

#include "core/Math.h"

namespace log2v {

struct CameraSettings {
    // 45 degrees is the angle the 3/4 art is drawn for: at that pitch the
    // lifted terrain projects back onto the original picture.
    float pitch_deg = 45.0f;
    float yaw_deg = 0.0f;       // locked at 0 unless free-look is on
    float distance = 200.0f;    // world units from the focus
    float fov_deg = 40.0f;
    float look_height = 8.0f;   // aim slightly above the ground at the focus
    float near_plane = 4.0f;
};

// Nearer than kShoulder the view leaves the game's screen for the player himself, first over his
// shoulder; nearer than kOwnEyes it is out of his own eyes.
constexpr float kShoulder = 90.0f, kOwnEyes = 24.0f;
constexpr float kEyeHeight = 19.0f;  // px over his feet, where his eyes are painted
// Looking out of them from there the world is too tall: his head is as large as his body.
constexpr float kOwnEyesHeight = 28.0f;

inline bool first_person(float distance) { return distance < kOwnEyes; }
// 0 in the usual view, 1 where he fills it.
inline float closeness(float distance) {
    const float t = (kShoulder - distance) / (kShoulder - kOwnEyes);
    return t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t;
}
// The pitch at which a camera near him is just over the ground; his own eyes may look up.
inline float ground_pitch(float distance) {
    constexpr float kUp = -55.0f, kGround = 14.0f;  // px the look height lies over it
    return first_person(distance) ? kUp : -std::asin(kGround / distance) * 57.29578f;
}
// How far down the player may turn the camera: from afar it keeps above what stands on the map,
// near him it goes to the ground. A view that is given (a take's, --pitch) has only the ground to keep.
inline float lowest_pitch(float distance) {
    constexpr float kFar = 25.0f;
    if (distance >= kShoulder) return kFar;
    const float near = ground_pitch(distance), t = closeness(distance) * 2.0f;
    return t >= 1.0f ? near : kFar + (near - kFar) * t;
}

struct Camera {
    Mat4 view_proj = Mat4::identity();
    Vec3 eye;
    Vec3 right;           // camera-space right, horizontal (for billboards)
    Vec3 up;              // camera-space up (for sky dome ray reconstruction)
    Vec3 forward;         // unit view direction from eye toward target
    Vec3 ground_forward;  // view direction projected on the ground plane
    float tan_half_fov = 0.36397f;
    float aspect = 1.5f;
};

// Zooming out past the default distance also widens the lens. Up to the default (200) the lens is the one whose framing
// matches the GBA screen; at the farthest zoom (320) it is 20 degrees wider,
// which shows about 2.5x the default's ground across the screen instead of
// the 1.6x distance alone gives.
inline float zoom_fov_deg(float base_fov_deg, float distance) {
    constexpr float kDefaultDistance = 200.0f, kFarthest = 320.0f, kWiden = 20.0f;
    const float t = (distance - kDefaultDistance) / (kFarthest - kDefaultDistance);
    return base_fov_deg + kWiden * (t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t);
}

// `focus` is in render space (world pixels minus the render origin).
inline Camera build_camera(const Vec3& focus, float aspect, const CameraSettings& settings) {
    const float pitch = settings.pitch_deg * 3.14159265358979f / 180.0f;
    const float yaw = settings.yaw_deg * 3.14159265358979f / 180.0f;
    const float horizontal = settings.distance * std::cos(pitch);
    const float height = settings.distance * std::sin(pitch);

    Camera camera;
    const Vec3 target{focus.x, focus.y + settings.look_height, focus.z};
    camera.eye = {target.x + std::sin(yaw) * horizontal, target.y + height,
                  target.z + std::cos(yaw) * horizontal};
    const Vec3 up{0, 1, 0};
    const Mat4 view = Mat4::look_at(camera.eye, target, up);
    const float fov_rad = zoom_fov_deg(settings.fov_deg, settings.distance) * 3.14159265358979f / 180.0f;
    const Mat4 projection = Mat4::perspective(fov_rad, aspect, settings.near_plane, 4000.0f);
    camera.view_proj = projection * view;
    camera.forward = normalize(target - camera.eye);
    camera.right = normalize(cross(camera.forward, up));
    camera.up = cross(camera.right, camera.forward);
    camera.ground_forward = normalize(Vec3{camera.forward.x, 0.0f, camera.forward.z});
    camera.tan_half_fov = std::tan(fov_rad * 0.5f);
    camera.aspect = aspect;
    return camera;
}

}  // namespace log2v
