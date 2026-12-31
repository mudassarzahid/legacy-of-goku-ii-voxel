// First-run ROM set-up window and startup ROM/path resolution.
#pragma once

#include "app/App.h"
#include "app/Places.h"

namespace log2v {

enum class RomResolveOutcome {
    Ready,   // options->rom_path and places are ready to launch
    ExitOk,  // user closed setup or smoke-capture of setup completed
    Error,   // error printed to stderr
};

RomResolveOutcome resolve_rom_and_places(AppOptions* options, Places* places, bool headless_mode);

}  // namespace log2v
