// GBA KEYINPUT bits and the --press input schedule.
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "input/CameraRelative.h"

namespace log2v {

constexpr std::uint32_t kKeyA = 1u << 0;
constexpr std::uint32_t kKeyB = 1u << 1;
constexpr std::uint32_t kKeySelect = 1u << 2;
constexpr std::uint32_t kKeyStart = 1u << 3;
constexpr std::uint32_t kKeyRight = 1u << 4;
constexpr std::uint32_t kKeyLeft = 1u << 5;
constexpr std::uint32_t kKeyUp = 1u << 6;
constexpr std::uint32_t kKeyDown = 1u << 7;
constexpr std::uint32_t kKeyR = 1u << 8;
constexpr std::uint32_t kKeyL = 1u << 9;
constexpr std::uint32_t kKeyDpad = kKeyUp | kKeyDown | kKeyLeft | kKeyRight;
constexpr DpadBits kDpad{kKeyUp, kKeyDown, kKeyLeft, kKeyRight};

// "A", "START", "UP", ...: the key's bit, 0 for an unknown name.
std::uint32_t gba_key_from_name(const std::string& name);
// "FRAME:KEY,FRAME:KEY,..." -> (frame, key bit) pairs.
std::vector<std::pair<int, std::uint32_t>> parse_press_spec(const std::string& spec);

}  // namespace log2v
