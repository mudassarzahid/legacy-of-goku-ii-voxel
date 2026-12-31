// The command line.
#pragma once

#include <string>
#include <vector>

#include "app/App.h"

namespace log2v {

struct CommandLine {
    AppOptions app;
    std::vector<std::string> asset_art;  // --asset-art: pictures cut out of the cartridge's art
    std::string orbit;                   // --asset-orbit: a model preview
    bool check_orbits = false;           // --check-orbits: previews of the placement files on stdin
    bool help = false;

    // Anything that ends without a window to play in.
    bool headless() const;
};

// False after saying on stderr what is wrong.
bool parse_command_line(int argc, char** argv, CommandLine* out);
void print_usage(const char* program);

}  // namespace log2v
