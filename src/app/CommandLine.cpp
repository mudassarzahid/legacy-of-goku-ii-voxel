#include "app/CommandLine.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <span>

#include "render/DayCycle.h"
#include "replay/Trailer.h"

namespace log2v {
namespace {

int whole(const std::string& v) { return std::atoi(v.c_str()); }
float number(const std::string& v) { return static_cast<float>(std::atof(v.c_str())); }

struct Switch {
    const char* name;
    void (*set)(CommandLine& c);
};
struct Setting {
    const char* name;
    void (*set)(CommandLine& c, const std::string& v);
};
// A setting whose value can be wrong.
struct CheckedSetting {
    const char* name;
    bool (*set)(CommandLine& c, const std::string& v);
};

constexpr Switch kSwitches[]{
    {"-h", [](CommandLine& c) { c.help = true; }},
    {"--help", [](CommandLine& c) { c.help = true; }},
    {"--choose-rom", [](CommandLine& c) { c.app.choose_rom = true; }},
    {"--follow", [](CommandLine& c) { c.app.follow_camera = true; }},
    {"--auto-camera", [](CommandLine& c) { c.app.auto_camera = true; }},
    {"--stitch-maps", [](CommandLine& c) { c.app.stitch_maps = true; }},
    {"--no-stitch-maps", [](CommandLine& c) { c.app.stitch_maps = false; }},
    {"--2d", [](CommandLine& c) { c.app.voxel = false, c.app.voxel_set = true; }},
    {"--hidden", [](CommandLine& c) { c.app.hidden = true; }},
    {"--skip-intro", [](CommandLine& c) { c.app.skip_intro = true; }},
    {"--full-intro", [](CommandLine& c) { c.app.full_intro = true; }},
    {"--mute", [](CommandLine& c) { c.app.mute = true; }},
    {"--verbose", [](CommandLine& c) { c.app.verbose = true; }},
    {"--scene-dump", [](CommandLine& c) { c.app.scene_dump = true; }},
    {"--dump-atlas", [](CommandLine& c) { c.app.dump_atlas = true; }},
    {"--dump-map", [](CommandLine& c) { c.app.dump_map = true; }},
    {"--trace", [](CommandLine& c) { c.app.trace = true; }},
    {"--no-record", [](CommandLine& c) { c.app.no_record = true; }},
    {"--no-hud", [](CommandLine& c) { c.app.hide_hud = true; }},
    {"--fresh-heights", [](CommandLine& c) { c.app.fresh_heights = true; }},
    {"--resteer", [](CommandLine& c) { c.app.replay_resteer = true; }},
    {"--check-orbits", [](CommandLine& c) { c.check_orbits = true; }},
};

constexpr Setting kSettings[]{
    {"--rom", [](CommandLine& c, const std::string& v) { c.app.rom_path = v; }},
    {"--bios", [](CommandLine& c, const std::string& v) { c.app.bios_path = v; }},
    {"--save", [](CommandLine& c, const std::string& v) { c.app.save_path = v, c.app.save_set = true; }},
    {"--state", [](CommandLine& c, const std::string& v) { c.app.state_path = v; }},
    {"--capture", [](CommandLine& c, const std::string& v) { c.app.capture_path = v; }},
    {"--aim", [](CommandLine& c, const std::string& v) { c.app.aim_deg = number(v); }},
    {"--hold", [](CommandLine& c, const std::string& v) { c.app.press_hold = whole(v); }},
    {"--keybinds", [](CommandLine& c, const std::string& v) { c.app.keybinds_path = v; }},
    {"--frames", [](CommandLine& c, const std::string& v) { c.app.capture_frames = whole(v), c.app.frames_set = true; }},
    {"--press", [](CommandLine& c, const std::string& v) { c.app.press_spec = v; }},
    {"--width", [](CommandLine& c, const std::string& v) { c.app.width = whole(v); }},
    {"--height", [](CommandLine& c, const std::string& v) { c.app.height = whole(v); }},
    {"--bench", [](CommandLine& c, const std::string& v) { c.app.bench_from = whole(v); }},
    {"--dump-heights", [](CommandLine& c, const std::string& v) { c.app.heights_path = v; }},
    {"--pitch", [](CommandLine& c, const std::string& v) { c.app.camera_pitch = number(v), c.app.pitch_set = true; }},
    {"--yaw", [](CommandLine& c, const std::string& v) { c.app.camera_yaw = number(v), c.app.yaw_set = true; }},
    {"--distance", [](CommandLine& c, const std::string& v) { c.app.camera_distance = number(v), c.app.distance_set = true; }},
    {"--smoke-frames", [](CommandLine& c, const std::string& v) { c.app.smoke_frames = whole(v); }},
    {"--smoke-capture", [](CommandLine& c, const std::string& v) { c.app.smoke_capture_path = v; }},
    {"--warp-area", [](CommandLine& c, const std::string& v) { c.app.warp_area = v; }},
    {"--warp-base", [](CommandLine& c, const std::string& v) { c.app.warp_bases.push_back(v); }},
    {"--asset-art", [](CommandLine& c, const std::string& v) { c.asset_art.push_back(v); }},
    {"--area-catalog", [](CommandLine& c, const std::string& v) { c.app.area_catalog_path = v; }},
    {"--terrain-audit", [](CommandLine& c, const std::string& v) { c.app.terrain_audit_path = v; }},
    {"--area-render", [](CommandLine& c, const std::string& v) { c.app.area_render_dir = v; }},
    {"--area", [](CommandLine& c, const std::string& v) { c.app.area_only.push_back(v); }},
    {"--area-scale", [](CommandLine& c, const std::string& v) { c.app.area_view.scale = whole(v); }},
    {"--area-yaw", [](CommandLine& c, const std::string& v) { c.app.area_view.yaw_deg = number(v); }},
    {"--area-spots", [](CommandLine& c, const std::string& v) { c.app.area_spots_path = v; }},
    {"--stamp-areas", [](CommandLine& c, const std::string& v) { c.app.stamp_dirs.push_back(v); }},
    {"--record", [](CommandLine& c, const std::string& v) { c.app.record_dir = v, c.app.record_set = true; }},
    {"--replay", [](CommandLine& c, const std::string& v) { c.app.replay_dir = v; }},
    {"--from", [](CommandLine& c, const std::string& v) { c.app.replay_from = std::atoll(v.c_str()); }},
    {"--to", [](CommandLine& c, const std::string& v) { c.app.replay_to = std::atoll(v.c_str()); }},
    {"--edit", [](CommandLine& c, const std::string& v) { c.app.edit_path = v; }},
    {"--video", [](CommandLine& c, const std::string& v) { c.app.video_path = v; }},
    {"--determinism", [](CommandLine& c, const std::string& v) { c.app.determinism_path = v; }},
    {"--resume", [](CommandLine& c, const std::string& v) { c.app.resume_dir = v; }},
    {"--assets", [](CommandLine& c, const std::string& v) { c.app.assets_dir = v, c.app.assets_set = true; }},
    {"--snapshot", [](CommandLine& c, const std::string& v) { c.app.snapshot_dir = v; }},
    {"--dump-assets", [](CommandLine& c, const std::string& v) { c.app.dump_assets_path = v; }},
    {"--asset-orbit", [](CommandLine& c, const std::string& v) { c.orbit = v; }},
};

constexpr CheckedSetting kCheckedSettings[]{
    {"--time", [](CommandLine& c, const std::string& v) { return parse_time_of_day(v, &c.app.time_of_day); }},
    {"--time-sweep", [](CommandLine& c, const std::string& v) {
         return parse_time_sweep(v, &c.app.time_sweep_start, &c.app.time_sweep_end);
     }},
    {"--hero", [](CommandLine& c, const std::string& v) { return (c.app.hero_cid = parse_hero_cid(v)) >= 0; }},
    {"--sequence", [](CommandLine& c, const std::string& v) {  // FROM[:STEP]
         c.app.sequence_step = 1;
         return std::sscanf(v.c_str(), "%d:%d", &c.app.sequence_from, &c.app.sequence_step) >= 1;
     }},
    {"--area-view", [](CommandLine& c, const std::string& v) {
         c.app.area_view.angled = v == "angled";
         return v == "angled" || v == "oblique";
     }},
    {"--area-focus", [](CommandLine& c, const std::string& v) {  // X,Y,R in map tiles
         AreaView& view = c.app.area_view;
         return std::sscanf(v.c_str(), "%f,%f,%f", &view.focus_x, &view.focus_y, &view.reach) == 3;
     }},
    {"--area-part", [](CommandLine& c, const std::string& v) {  // I/N
         return std::sscanf(v.c_str(), "%d/%d", &c.app.area_part, &c.app.area_parts) == 2 && c.app.area_parts >= 1;
     }},
};

template <typename Entry>
const Entry* find(std::span<const Entry> entries, const std::string& name) {
    const auto it = std::ranges::find_if(entries, [&](const Entry& e) { return name == e.name; });
    return it == entries.end() ? nullptr : &*it;
}

}  // namespace

bool CommandLine::headless() const {
    return !app.capture_path.empty() || !app.video_path.empty() || !asset_art.empty() || !app.area_catalog_path.empty() ||
           !app.terrain_audit_path.empty() || !app.area_render_dir.empty() || !app.stamp_dirs.empty() ||
           !app.determinism_path.empty() || !app.replay_dir.empty();
}

bool parse_command_line(int argc, char** argv, CommandLine* out) {
    if (argc > 0 && argv[0]) out->app.executable_path = argv[0];
    out->app.command_line = out->app.executable_path.empty() ? "log2v" : out->app.executable_path;
    for (int i = 1; i < argc && !out->help; ++i) {
        const std::string arg = argv[i];
        out->app.command_line += " " + arg;
        if (const Switch* s = find<Switch>(kSwitches, arg)) {
            s->set(*out);
            continue;
        }
        const Setting* setting = find<Setting>(kSettings, arg);
        const CheckedSetting* checked = find<CheckedSetting>(kCheckedSettings, arg);
        if (setting || checked) {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "missing value for %s\n", arg.c_str());
                return false;
            }
            const std::string value = argv[++i];
            out->app.command_line += " " + value;
            if (setting) setting->set(*out, value);
            if (checked && !checked->set(*out, value)) {
                std::fprintf(stderr, "bad %s value: %s\n", arg.c_str(), value.c_str());
                return false;
            }
        } else if (!arg.empty() && arg[0] == '-') {
            std::fprintf(stderr, "unknown option: %s\n", arg.c_str());
            return false;
        } else if (out->app.rom_path.empty()) {
            out->app.rom_path = arg;
        } else {
            std::fprintf(stderr, "unexpected argument: %s\n", arg.c_str());
            return false;
        }
    }
    return true;
}

void print_usage(const char* program) {
    std::printf(
        "Legacy of Goku II - Voxel\n\n"
        "Usage: %s [--rom PATH] [options]\n\n"
        "  --rom PATH            GBA ROM (default: remembered ROM or roms/ in a checkout)\n"
        "  --choose-rom          open the ROM set-up window to choose or replace the ROM\n"
        "  --bios PATH           optional GBA BIOS dump (HLE BIOS otherwise)\n"
        "  --save PATH           .sav file (default: alongside the ROM)\n"
        "  --state PATH          save-state file (default: alongside the ROM)\n"
        "  --2d                  start in the faithful 2D view\n"
        "  --capture PATH        run headless, write a screenshot (PPM), exit\n"
        "  --frames N            frames to run before the capture (default 5600)\n"
        "  --press SPEC          input schedule, e.g. \"320:A,1400:START\"\n"
        "  --hold N              frames each scheduled press is held (default 6)\n"
        "  --aim DEG             capture mode: look and fire that way, 0 east, 90 south,\n"
        "                        whichever way the keys walk\n"
        "  --keybinds PATH       keyboard bindings file (default: per-user app folder)\n"
        "  --width N --height N  window size (default 960x640)\n"
        "  --hidden              hidden window\n"
        "  --mute                no audio\n"
        "  --scene-dump          print the decoded scene at the capture frame\n"
        "  --sequence FROM:STEP  capture mode: also write <capture>_<frame>.ppm\n"
        "  --dump-heights PATH   capture mode: solved terrain heights as a PPM\n"
        "  --bench FROM          capture mode: render every frame from FROM, report times\n"
        "  --trace               capture mode: per-frame scroll/world/sprite log\n"
        "  --pitch DEG           camera pitch (default 45, the art's angle)\n"
        "  --distance N          camera distance (default 200)\n"
        "  --yaw DEG             capture mode: orbit the camera (default 0)\n"
        "  --time SPEC           outdoor time of day: real (default), HH:MM, hour, or\n"
        "                        dawn/morning/noon/sunset/dusk/night (also LOG2V_TIME)\n"
        "  --follow              centre the camera on the player, not the screen\n"
        "  --auto-camera         start with automatic follow/adjusting camera (C toggles)\n"
        "  --no-stitch-maps      draw only the current map, without its stitched outdoor\n"
        "                        neighbours (also LOG2V_STITCH_MAPS=0)\n"
        "  --resume DIR          restore a snapshot (state,\n"
        "                        world, heights, camera); with --capture: render it\n"
        "  --fresh-heights       with --resume: solve heights anew (after a fix)\n"
        "  --skip-intro          run unseen to the title screen (a plain windowed start does)\n"
        "  --full-intro          show the game's own start: language select, logos, film\n"
        "  --warp-area R/A       with --resume: walk the player through an exit into ROM area\n"
        "                        region R, number A (the game loads it itself)\n"
        "  --warp-base DIR       with --warp-area: further saved states to go from when\n"
        "                        the first cannot get there (repeatable)\n"
        "  --check-orbits        check placement TSV paths from stdin for blank or clipped views\n"
        "  --asset-orbit TSV     preview model placements at --yaw DEG into --capture PNG\n"
        "  --asset-art QUERY     headless: crop ROM BG art by signature; --capture PNG\n"
        "  --area-catalog FILE   headless: solve every area of the ROM's table whole, from\n"
        "                        the cartridge alone, and write its groups (trees, cliffs,\n"
        "                        ...) and counts to FILE.tsv, then exit\n"
        "  --area-render DIR     headless, no emulation: draw each area map whole, noon, no\n"
        "                        actors, as DIR/R-S-vV.png, then exit\n"
        "  --terrain-audit FILE  headless, no emulation: count per area map where the built\n"
        "                        terrain disagrees with the game's collision, then exit\n"
        "  --area R/S[/V]        with --area-render or --terrain-audit: only that area\n"
        "                        (repeatable)\n"
        "  --area-scale N        with --area-render: image px per map px (default 2)\n"
        "  --area-view V         with --area-render: angled (default; from the south-east,\n"
        "                        the 3D sides show) or oblique (lies over the 2D map)\n"
        "  --area-yaw DEG        angled view: turned this far from south toward east\n"
        "                        (default 30; 180 looks at the backs)\n"
        "  --area-focus X,Y,R    angled view: only R tiles round map tile X,Y\n"
        "  --area-spots FILE     also draw its close-ups at twice the scale, a line\n"
        "                        each: NAME R/S/V X,Y,R YAW\n"
        "  --area-part I/N       draw every N-th picture from the I-th on (0-based)\n"
        "  --stamp-areas DIR     headless: add the ROM area to that saved state's view.ini\n"
        "                        (repeatable), then exit\n"
        "  --record ROOT         keep the last hour of play as a replay session under ROOT\n"
        "  --no-record           do not record a replay session\n"
        "  --replay SESSION      play a recorded session back exactly, checking every frame;\n"
        "                        without --capture: headless, no window, exit 0 when all\n"
        "                        frames match, 1 at a divergence (its machine is written to\n"
        "                        SESSION/divergence-N/); with --capture: render frame --to\n"
        "  --from F / --to F     with --replay: start at the checkpoint at or before frame F /\n"
        "                        stop after frame F (default: the whole session)\n"
        "  --hero NAME           swap the player's 3D hero model without altering emulation\n"
        "                        (goku, goku-ssj, vegeta, vegeta-ssj, trunks, trunks-ssj,\n"
        "                        piccolo, gohan, gohan-ssj2, ...; recorded = default)\n"
        "  --time-sweep A..B     smoothly interpolate outdoor hour A -> B across a replay\n"
        "  --no-hud              hide priority-0 HUD overlay (clean trailer footage)\n"
        "  --edit FILE           apply a trailer edit.ini (trim + time/hero/camera/2D keys)\n"
        "  --video OUT.mp4       export a replay or run directly to 60 fps H.264 MP4 (ffmpeg)\n"
        "  --resteer             with --replay: the current walk steer drives the frames the\n"
        "                        player steered (from their recorded input); differences\n"
        "                        are reported, not fatal. With --capture the camera is the\n"
        "                        recorded one unless --yaw/--pitch/--distance/--2d/--time\n"
        "  --determinism FILE    headless, with --resume DIR: play --frames (default 3600)\n"
        "                        of --press through the walk steer (--yaw, default 30),\n"
        "                        check that fresh cores replay every frame exactly, write\n"
        "                        the per-frame fingerprints to FILE; exit 0 when they do\n"
        "  --assets DIR          asset pack with pack.ini (default assets)\n"
        "  --dump-assets DIR     capture mode: tiles on screen + sprites as PNGs\n"
        "  --snapshot DIR        capture mode: write a snapshot there\n"
        "  -h, --help            this help\n\n"
        "In game: arrows/WASD move, Y=A, X=B, Enter=Start, Backspace=Select,\n"
        "V=toggle voxel, F=free look, C=auto camera, [ ]=yaw, ; '=pitch, -/+ or the\n"
        "wheel=zoom, all the way in for first person (the mouse looks, Esc lets it go),\n"
        "click=fire at the pointer, Left Shift+arrows=turn and walk at any angle,\n"
        "P=pause, Tab=fast forward, F5/F8=save/load state, F12=screenshot,\n"
        "T=command bar (/time, /set-time, /render-distance, /key-bindings, /help),\n"
        "F6=dump the assets on screen.\n",
        program);
}

}  // namespace log2v
