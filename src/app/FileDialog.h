// Native file-open dialog for picking a .gba ROM file.
#pragma once

#include <string>

struct SDL_Window;

namespace log2v {

// Returns the chosen UTF-8 path, or empty if the user cancelled.
std::string pick_rom_file(SDL_Window* parent);

#if defined(__APPLE__)
std::string pick_rom_file_mac();
#endif

}  // namespace log2v
