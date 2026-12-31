// Small things AssetPack and its parser share.
#pragma once

#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <string>

#include "core/Path.h"

namespace log2v {

inline long long file_mtime(const std::string& path) {
    std::error_code ec;
    const auto t = std::filesystem::last_write_time(fs_path(path), ec);
    return ec ? -1 : static_cast<long long>(t.time_since_epoch().count());
}

inline std::string dir_of(const std::string& path) {
    const auto slash = path.find_last_of("/\\");
    return slash == std::string::npos ? std::string(".") : path.substr(0, slash);
}

// south, east, north, west, or degrees from south toward east.
inline float facing_from(const std::string& value) {
    if (value == "south") return 0.0f;
    if (value == "east") return 90.0f;
    if (value == "north") return 180.0f;
    if (value == "west") return 270.0f;
    return static_cast<float>(std::atof(value.c_str()));
}

inline std::uint64_t pack_actor_key(std::uint16_t char_id, std::uint8_t anim_idx, std::uint8_t dir, std::uint8_t frame_idx) {
    return (static_cast<std::uint64_t>(char_id) << 24) | (static_cast<std::uint64_t>(anim_idx) << 16) |
           (static_cast<std::uint64_t>(dir) << 8) | static_cast<std::uint64_t>(frame_idx);
}

}  // namespace log2v
