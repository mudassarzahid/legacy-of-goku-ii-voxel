// Decides where assets, saves, states, replays, captures, keybinds and caches
// live: a packaged launch keeps all writable data in the per-user folder, while
// a source checkout keeps the repository layout.
#pragma once

#include <filesystem>
#include <string>

namespace log2v {

struct PlacesInput {
    std::filesystem::path cwd;
    std::filesystem::path exe_dir;
    std::filesystem::path pref_dir;
    std::string assets_override;
    std::string save_override;
    std::string state_override;
    std::string record_override;
    std::string keybinds_override;
    std::string cache_override;
    bool cache_env_set = false;
    std::string rom_path;
    bool headless = false;
    std::string resume_dir;
    bool has_replay = false;
};

struct Places {
    bool packaged = false;
    std::string assets_dir;
    std::string pref_dir;
    std::string rom_ini;
    std::string keybinds_path;
    std::string save_path;
    std::string state_path;
    std::string replays_dir;
    std::string captures_dir;
    std::string dump_root;
    std::string cache_dir;
};

Places resolve_places(const PlacesInput& in);
std::filesystem::path executable_dir(const std::string& argv0);
std::filesystem::path user_pref_dir();
bool dir_writable(const std::filesystem::path& dir);

}  // namespace log2v
