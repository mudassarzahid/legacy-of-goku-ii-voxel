// The window that asks for the ROM: drop a file on it, or click to choose one.
#pragma once

#include <optional>
#include <string>

#include "app/RomCheck.h"

namespace log2v {

struct RomQuestion {
    std::string current;                // a file in use, to be exchanged
    std::string missing;                // a remembered file that is gone
    std::optional<RomVerdict> verdict;  // on a file already looked at
};

// The player's choice; its path is empty when they closed the window.
RememberedRom ask_for_rom(const RomQuestion& question, bool hidden);
// The window's first picture as a file (--choose-rom --smoke-capture).
bool capture_rom_question(const RomQuestion& question, const std::string& path);

}  // namespace log2v
