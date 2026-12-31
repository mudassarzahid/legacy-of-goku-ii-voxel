#include <cstdio>
#include <iostream>
#include <string>
#include <vector>

#if defined(_WIN32)
// SDL2main converts the Windows UTF-16 command line to UTF-8 argv and supplies WinMain.
#include <SDL.h>
#endif

#include "app/App.h"
#include "app/AreaCatalog.h"
#include "app/AreaWarp.h"
#include "app/AssetArt.h"
#include "app/CommandLine.h"
#include "app/Places.h"
#include "app/RomSetup.h"
#include "core/Env.h"
#include "core/Png.h"
#include "render/DayCycle.h"
#include "render/ModelOrbit.h"
#include "replay/Determinism.h"
#include "replay/ReplayPlayer.h"

namespace {

int check_orbits() {
    log2v::ModelOrbit orbit;
    bool passed = true;
    for (std::string path; std::getline(std::cin, path);) {
        if (!orbit.check(path)) {
            std::fprintf(stderr, "Unreadable, empty or clipped orbit: %s\n", path.c_str());
            passed = false;
        }
    }
    return passed && std::cin.eof() ? 0 : 1;
}

int draw_orbit(const log2v::CommandLine& line) {
    constexpr int kSize = 448;
    std::vector<std::uint8_t> pixels;
    return log2v::ModelOrbit{}.draw(line.orbit, line.app.camera_yaw, kSize, pixels) &&
                   log2v::write_png(line.app.capture_path, pixels.data(), kSize, kSize, false)
               ? 0
               : 1;
}

}  // namespace

int main(int argc, char** argv) {
    log2v::CommandLine line;
    if (!log2v::parse_command_line(argc, argv, &line)) return 2;
    if (line.help) {
        log2v::print_usage(argv[0]);
        return 0;
    }
    if (line.check_orbits) return check_orbits();
    if (!line.orbit.empty()) return draw_orbit(line);
    log2v::AppOptions& options = line.app;
    if (const char* time = log2v::env::text("LOG2V_TIME"); time && options.time_of_day < 0.0f) {
        log2v::parse_time_of_day(time, &options.time_of_day);
    }
    log2v::Places places;
    const log2v::RomResolveOutcome rom = log2v::resolve_rom_and_places(&options, &places, line.headless());
    if (rom == log2v::RomResolveOutcome::ExitOk) return 0;
    if (rom == log2v::RomResolveOutcome::Error) return 2;

    if (!line.asset_art.empty()) return log2v::run_asset_art(options.rom_path, options.capture_path, line.asset_art);
    if (!options.area_catalog_path.empty()) {
        return log2v::run_area_catalog(options.rom_path, options.assets_dir, options.area_catalog_path);
    }
    if (!options.terrain_audit_path.empty()) {
        return log2v::run_terrain_audit(options.rom_path, options.assets_dir, options.terrain_audit_path, options.area_only);
    }
    if (!options.area_render_dir.empty()) return log2v::run_area_renders(options);
    if (!options.stamp_dirs.empty()) return log2v::run_stamp_areas(options.rom_path, options.stamp_dirs);
    if (!options.determinism_path.empty()) return log2v::run_determinism(options);
    if (!options.replay_dir.empty() && options.capture_path.empty() && options.video_path.empty()) {
        return log2v::run_replay_verify(options);
    }
    if (const char* replay = log2v::env::text("LOG2V_REPLAY"); replay && replay[0] == '0') options.no_record = true;
    if (options.capture_frames <= 0 || (!options.resume_dir.empty() && !options.frames_set)) {
        // A resumed state is already where it should be: one frame renders it.
        options.capture_frames = options.resume_dir.empty() ? 5600 : 1;
    }
    return log2v::run_app(options);
}
