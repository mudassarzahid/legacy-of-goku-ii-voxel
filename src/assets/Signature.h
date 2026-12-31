// Stable FNV-1a content hashes for GBA tiles and sprites.
// Tile indices, OAM slots, and ROM addresses vary by area and build, so pack
// overrides key on rendered pixels (with transparent pixels normalised to 0).
#pragma once

#include <cstdint>
#include <cstdio>
#include <string>

namespace log2v {

inline std::uint64_t pixel_signature(const std::uint8_t* rgba, int w, int h) {
    std::uint64_t hash = 1469598103934665603ull;  // FNV-1a 64
    auto mix = [&hash](std::uint8_t byte) {
        hash ^= byte;
        hash *= 1099511628211ull;
    };
    mix(static_cast<std::uint8_t>(w));
    mix(static_cast<std::uint8_t>(h));
    for (int i = 0; i < w * h; ++i) {
        const std::uint8_t* p = rgba + static_cast<std::size_t>(i) * 4;
        if (p[3] == 0) {
            mix(0); mix(0); mix(0); mix(0);
        } else {
            mix(p[0]); mix(p[1]); mix(p[2]); mix(255);
        }
    }
    return hash;
}

inline std::string signature_hex(std::uint64_t signature) {
    char text[17];
    std::snprintf(text, sizeof(text), "%016llx", static_cast<unsigned long long>(signature));
    return text;
}

inline bool parse_signature(const std::string& text, std::uint64_t* signature) {
    if (text.size() != 16) return false;
    std::uint64_t value = 0;
    for (const char c : text) {
        value <<= 4;
        if (c >= '0' && c <= '9') value |= static_cast<std::uint64_t>(c - '0');
        else if (c >= 'a' && c <= 'f') value |= static_cast<std::uint64_t>(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') value |= static_cast<std::uint64_t>(c - 'A' + 10);
        else return false;
    }
    *signature = value;
    return true;
}

}  // namespace log2v
