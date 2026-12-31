#include "app/RomSetup.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <vector>

#include <SDL.h>

#include "app/RomCheck.h"
#include "app/RomWindow.h"
#include "core/Env.h"
#include "core/Path.h"
#include "replay/ReplayPlayer.h"

namespace log2v {
namespace {

namespace fs = std::filesystem;

// A checkout's own folder; a package has none.
const std::vector<std::string> kCheckoutRoms{
    "roms/Dragon Ball Z - The Legacy of Goku II (USA).gba",
    "roms/legacy-of-goku-ii.gba",
    "roms/game.gba",
};

PlacesInput build_places_input(const AppOptions& options, const fs::path& cwd, const fs::path& exe_dir,
                               const fs::path& pref_dir, bool headless_mode) {
    PlacesInput in;
    in.cwd = cwd;
    in.exe_dir = exe_dir;
    in.pref_dir = pref_dir;
    in.assets_override = options.assets_set ? options.assets_dir : std::string();
    in.save_override = options.save_path;
    in.state_override = options.state_path;
    in.record_override = options.record_set ? options.record_dir : std::string();
    in.keybinds_override = options.keybinds_path;
    if (const char* cache_env = env::text("LOG2V_CACHE_DIR")) {
        in.cache_env_set = true;
        in.cache_override = cache_env;
    }
    in.rom_path = options.rom_path;
    in.headless = headless_mode;
    in.resume_dir = options.resume_dir;
    in.has_replay = !options.replay_dir.empty();
    return in;
}

void apply_places(const Places& p, AppOptions* options) {
    options->packaged = p.packaged;
    options->assets_dir = p.assets_dir;
    options->save_path = p.save_path;
    options->state_path = p.state_path;
    options->record_dir = p.replays_dir;
    options->keybinds_path = p.keybinds_path;
    options->captures_dir = p.captures_dir;
    options->dump_root = p.dump_root;
    options->cache_dir = p.cache_dir;
}

bool regular_file_exists(const std::string& path) {
    std::error_code ec;
    return !path.empty() && fs::is_regular_file(fs_path(path), ec);
}

}  // namespace

fs::path user_pref_dir() {
    fs::path pref;
    if (char* raw = SDL_GetPrefPath(nullptr, "log2v")) {
        pref = fs_path(raw);
        SDL_free(raw);
    }
#if defined(__APPLE__)
    // Foundation's Application Support lookup ignores HOME overrides; respect
    // an explicit HOME so isolated runs stay inside it.
    if (const char* home = std::getenv("HOME"); home && *home) {
        std::error_code ec;
        const fs::path home_path = fs::weakly_canonical(fs_path(home), ec);
        const std::string home_str = utf8_string(ec ? fs_path(home) : home_path);
        const std::string pref_str = utf8_string(pref);
        const bool under_home = !pref_str.empty() && pref_str.rfind(home_str, 0) == 0 &&
                                (pref_str.size() == home_str.size() || pref_str[home_str.size()] == '/');
        if (!under_home) {
            pref = fs_path(home) / "Library" / "Application Support" / "log2v";
            fs::create_directories(pref, ec);
        }
    }
#endif
    if (pref.empty()) {
        std::error_code ec;
        pref = fs::current_path(ec);
    }
    return pref;
}
RomResolveOutcome resolve_rom_and_places(AppOptions* options, Places* places, bool headless_mode) {
    std::error_code ec;
    const fs::path cwd = fs::current_path(ec), exe_dir = executable_dir(options->executable_path), pref_dir = user_pref_dir();
    const auto place = [&] { *places = resolve_places(build_places_input(*options, cwd, exe_dir, pref_dir, headless_mode)); };
    place();

    RememberedRom remembered;
    const bool known = load_remembered_rom(places->rom_ini, &remembered);
    RomQuestion question;
    if (known && !regular_file_exists(remembered.path)) question.missing = remembered.path;

    std::string& rom = options->rom_path;
    if (options->choose_rom) {
        if (!rom.empty()) question.verdict = check_rom_file(rom);
        else if (question.missing.empty()) question.current = remembered.path;
        rom.clear();
    } else {
        if (rom.empty() && !options->replay_dir.empty()) {
            std::vector<std::string> candidates = kCheckoutRoms;
            if (known) candidates.push_back(remembered.path);
            rom = rom_for_session(options->replay_dir, candidates);
        }
        if (rom.empty() && !places->packaged) {
            const auto found = std::ranges::find_if(kCheckoutRoms, regular_file_exists);
            if (found != kCheckoutRoms.end()) rom = *found;
        }
        if (rom.empty() && known && question.missing.empty()) {
            const RomVerdict verdict = check_rom_file(remembered.path);
            const bool as_agreed = verdict.can_play_anyway() && remembered.allow_unverified &&
                                   (remembered.unverified_sha1.empty() || remembered.unverified_sha1 == verdict.sha1);
            if (verdict.accepted() || as_agreed) rom = remembered.path;
            else question.verdict = verdict;
        }
    }

    if (rom.empty()) {
        if (headless_mode) {
            std::fprintf(stderr, "no ROM: pass --rom PATH, or put your own dump into roms/\n");
            return RomResolveOutcome::Error;
        }
        if (!options->smoke_capture_path.empty()) {
            return capture_rom_question(question, options->smoke_capture_path) ? RomResolveOutcome::ExitOk : RomResolveOutcome::Error;
        }
        const RememberedRom choice = ask_for_rom(question, options->hidden);
        if (choice.path.empty()) return RomResolveOutcome::ExitOk;
        if (!save_remembered_rom(places->rom_ini, choice)) {
            std::fprintf(stderr, "[setup] could not write %s\n", places->rom_ini.c_str());
        }
        rom = choice.path;
    } else if (!regular_file_exists(rom)) {
        std::fprintf(stderr, "ROM not found: %s\n", rom.c_str());
        return RomResolveOutcome::Error;
    }
    place();
    apply_places(*places, options);
    return RomResolveOutcome::Ready;
}

}  // namespace log2v
