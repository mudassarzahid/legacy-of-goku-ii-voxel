#include "input/CameraRelative.h"

#include <algorithm>
#include <cmath>

namespace log2v {
namespace {

constexpr float kPi = 3.14159265f;
constexpr float kWalkStep = 1.25f;  // px per frame per held axis (measured)
constexpr float kMaxStep = 8.0f;    // a larger jump is a warp or a lost player
constexpr float kLateralClamp = 4.0f;
constexpr float kDeadband = 0.5f;   // px of drift tolerated before adding the minor axis
// Frames a new press holds its cardinal alone: a tap that starts on a
// diagonal never starts a run.
constexpr int kPureTapFrames = 2;
// Degrees past the 45-degree split a held major axis is kept, so turning the
// camera while running does not flip the cardinal (which ends the run).
constexpr float kMajorHysteresis = 5.0f;
// Moving less than kBlockedStep along the major axis means a wall or corner:
// hold the minor axis to slide round it unless pushing within kSlideMinDeg head-on.
constexpr float kBlockedStep = 0.25f;
constexpr int kBlockedFrames = 2;
constexpr float kSlideMinDeg = 5.0f;

const float kAxisX[4] = {1.0f, 0.0f, -1.0f, 0.0f};
const float kAxisY[4] = {0.0f, 1.0f, 0.0f, -1.0f};

std::uint32_t axis_bit(int axis, const DpadBits& bits) {
    switch (axis) {
        case 0: return bits.right;
        case 1: return bits.down;
        case 2: return bits.left;
        default: return bits.up;
    }
}

float wrap_deg(float a) { return std::remainder(a, 360.0f); }

}  // namespace

MoveIntent camera_relative_intent(std::uint32_t keys, float yaw_deg, const DpadBits& bits) {
    const float dx = ((keys & bits.right) ? 1.0f : 0.0f) - ((keys & bits.left) ? 1.0f : 0.0f);
    const float dy = ((keys & bits.down) ? 1.0f : 0.0f) - ((keys & bits.up) ? 1.0f : 0.0f);
    MoveIntent intent;
    if (dx == 0.0f && dy == 0.0f) return intent;
    const float yaw = yaw_deg * kPi / 180.0f;
    const float c = std::cos(yaw), s = std::sin(yaw);
    // Screen right is the camera's right (cos, -sin) in game x/y; screen down
    // is towards the camera (sin, cos).
    const float wx = dx * c + dy * s;
    const float wy = -dx * s + dy * c;
    const float length = std::sqrt(wx * wx + wy * wy);
    intent.active = true;
    intent.x = wx / length;
    intent.y = wy / length;
    return intent;
}

void AnalogWalk::reset() { *this = AnalogWalk(); }

std::uint32_t AnalogWalk::keys(std::uint32_t keys, const MoveIntent& intent, const DpadBits& bits) {
    const std::uint32_t dpad = bits.up | bits.down | bits.left | bits.right;
    if (!intent.active) {
        major_ = -1;
        lateral_ = 0.0f;
        held_ = 0;
        blocked_ = 0;
        pressed_minor_ = false;
        return keys;
    }
    const float angle = std::atan2(intent.y, intent.x) * 180.0f / kPi;  // 0 east, 90 south
    int major = static_cast<int>(std::lround(angle / 90.0f));
    major = ((major % 4) + 4) % 4;
    if (major_ >= 0 && std::fabs(wrap_deg(angle - 90.0f * static_cast<float>(major_))) <=
                           45.0f + kMajorHysteresis) {
        major = major_;
    }
    const float off = wrap_deg(angle - 90.0f * static_cast<float>(major));
    const int minor = off >= 0.0f ? 1 : -1;
    if (major != major_ || minor != minor_) {
        if (major != major_) {
            held_ = 0;
            blocked_ = 0;
        }
        lateral_ = 0.0f;
    }
    major_ = major;
    minor_ = minor;
    // Unit normal of the wanted path, pointing to the minor axis's side.
    const int minor_axis = (major + minor + 4) % 4;
    const float along = kAxisX[minor_axis] * intent.x + kAxisY[minor_axis] * intent.y;
    float nx = kAxisX[minor_axis] - along * intent.x;
    float ny = kAxisY[minor_axis] - along * intent.y;
    const float nl = std::sqrt(nx * nx + ny * ny);
    if (nl > 1e-4f) {
        nx /= nl;
        ny /= nl;
    } else {
        nx = ny = 0.0f;
    }
    normal_x_ = nx;
    normal_y_ = ny;

    // The cardinal alone drifts the path to the major side; the minor axis
    // brings it back (or, past a run's 26.6 degrees, is held throughout).
    const bool slide = blocked_ >= kBlockedFrames && std::fabs(off) >= kSlideMinDeg;
    pressed_minor_ = held_ >= kPureTapFrames && (lateral_ < -kDeadband || slide);
    ++held_;
    std::uint32_t out = (keys & ~dpad) | axis_bit(major, bits);
    if (pressed_minor_) out |= axis_bit(minor_axis, bits);
    return out;
}

void AnalogWalk::observe(bool valid, float x, float y) {
    if (major_ >= 0) {
        float dx = 0.0f, dy = 0.0f;
        if (valid && have_pos_ && std::hypot(x - last_x_, y - last_y_) <= kMaxStep) {
            dx = x - last_x_;
            dy = y - last_y_;
            const bool stuck = held_ > kPureTapFrames &&
                               dx * kAxisX[major_] + dy * kAxisY[major_] < kBlockedStep;
            blocked_ = stuck ? blocked_ + 1 : 0;
        } else {
            blocked_ = 0;
            // No measurement: assume the walk step the keys asked for.
            const int minor_axis = (major_ + minor_ + 4) % 4;
            dx = kWalkStep * (kAxisX[major_] + (pressed_minor_ ? kAxisX[minor_axis] : 0.0f));
            dy = kWalkStep * (kAxisY[major_] + (pressed_minor_ ? kAxisY[minor_axis] : 0.0f));
        }
        lateral_ = std::clamp(lateral_ + dx * normal_x_ + dy * normal_y_, -kLateralClamp, kLateralClamp);
    }
    have_pos_ = valid;
    last_x_ = x;
    last_y_ = y;
}

}  // namespace log2v
