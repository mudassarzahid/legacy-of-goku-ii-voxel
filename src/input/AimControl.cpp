#include "input/AimControl.h"

#include <algorithm>
#include <cmath>

namespace log2v {
namespace {

constexpr float kDegree = 3.14159265f / 180.0f;

MoveIntent towards(float degrees) { return {true, std::cos(degrees * kDegree), std::sin(degrees * kDegree)}; }

}  // namespace

MoveIntent view_direction(float yaw_deg) { return {true, -std::sin(yaw_deg * kDegree), -std::cos(yaw_deg * kDegree)}; }

AimOutput AimControl::update(const AimInput& in, const DpadBits& bits, std::uint32_t fire) {
    const std::uint32_t dpad = bits.up | bits.down | bits.left | bits.right;
    AimOutput out;
    out.keys = in.keys;
    const float tilt = std::hypot(in.stick_x, in.stick_y);
    if (!in.relative) {
        // In menus and talk a stick is a D-pad.
        turning_ = false;
        if (tilt > 0.5f && (in.keys & dpad) == 0) {
            if (std::abs(in.stick_x) > std::abs(in.stick_y)) out.keys |= in.stick_x > 0 ? bits.right : bits.left;
            else out.keys |= in.stick_y > 0 ? bits.down : bits.up;
        }
        return out;
    }
    const auto from_stick = [&] {
        const float yaw = in.yaw_deg * kDegree, c = std::cos(yaw), s = std::sin(yaw);
        const float x = in.stick_x / tilt, y = in.stick_y / tilt;
        return MoveIntent{true, x * c + y * s, y * c - x * s};
    };

    if (in.turning && !in.first_person) {
        if (!turning_) {
            turning_ = true;
            held_ = way_ = 0;
            heading_ = in.facing.active ? std::atan2(in.facing.y, in.facing.x) / kDegree : 90.0f;
        }
        const int way = ((in.keys & bits.right) != 0) - ((in.keys & bits.left) != 0);
        held_ = way == way_ ? held_ + 1 : 1;
        way_ = way;
        const float quick = std::clamp(static_cast<float>(held_ - kSlowFrames) / 14.0f, 0.0f, 1.0f);
        heading_ = std::remainder(heading_ + static_cast<float>(way) * (kSlowTurn + (kFastTurn - kSlowTurn) * quick), 360.0f);
        out.aim = towards(heading_);
        const int ahead = ((in.keys & bits.up) != 0) - ((in.keys & bits.down) != 0);
        if (ahead != 0) out.walk = {true, out.aim.x * static_cast<float>(ahead), out.aim.y * static_cast<float>(ahead)};
        out.keys &= ~dpad;
        return out;
    }
    turning_ = false;
    out.walk = tilt > kDeadZone ? from_stick() : camera_relative_intent(in.keys, in.first_person ? in.yaw_deg : in.walk_yaw_deg, bits);
    if (in.first_person) out.aim = view_direction(in.yaw_deg);
    if (in.pointer.active) {
        out.aim = in.pointer;
        out.keys |= fire;
    }
    return out;
}

}  // namespace log2v
