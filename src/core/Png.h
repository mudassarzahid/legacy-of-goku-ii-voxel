// Non-interlaced 8-bit RGB/RGBA captures.
#pragma once

#include <cstdint>
#include <string>

namespace log2v {

// `rgba` is w*h*4 bytes, top row first. `flip_y` reads it bottom row first
// (OpenGL readback). The alpha channel is dropped unless `keep_alpha`.
bool write_png(const std::string& path, const std::uint8_t* rgba, int w, int h, bool flip_y,
               bool keep_alpha = false);

}  // namespace log2v
