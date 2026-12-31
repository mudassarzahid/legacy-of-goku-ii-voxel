#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "render/AreaView.h"

namespace log2v {

struct AppOptions {
    std::string rom_path;
    std::string bios_path;
    std::string save_path;
    std::string state_path;
    std::string keybinds_path;
    std::string capture_path;     // if set: run headless, write a PPM, exit
    std::string press_spec;       // "frame:KEY,frame:KEY,..."
    int capture_frames = 0;       // frames to run before the capture
    float aim_deg = -1e6f;  // --aim: the way he looks and fires, 0 east, 90 south
    int press_hold = 6;           // frames each scheduled press is held
    int width = 960;
    int height = 640;
    bool voxel = true;
    bool follow_camera = false;   // centre on the player instead of the screen
    bool auto_camera = false;     // automatic follow + yaw + occlusion camera (C)
    bool stitch_maps = true;      // 1-hop outdoor map stitching (--no-stitch-maps / LOG2V_STITCH_MAPS=0 turn it off)
    float camera_pitch = 45.0f;   // the angle the 3/4 art is drawn for
    float camera_distance = 200.0f;
    float camera_yaw = 0.0f;      // capture mode: orbit to inspect the 3D shape
    float time_of_day = -1.0f;    // < 0: real-world local clock; [0, 24): fixed solar hour
    bool hidden = false;          // hidden window (capture mode)
    bool mute = false;
    bool skip_intro = false;      // --skip-intro: straight to the title in a headless or scripted run too
    bool full_intro = false;      // --full-intro: the game's own start in a window
    bool verbose = false;
    bool scene_dump = false;
    bool dump_atlas = false;
    bool dump_map = false;
    bool trace = false;   // per-frame scene/camera trace during capture runs
    int sequence_from = 0;        // capture mode: also write <capture>_<frame>.ppm
    int sequence_step = 0;        //   every `step` frames from `from` (0 = off)
    std::string heights_path;     // capture mode: solved height map as a PPM
    int bench_from = -1;          // capture mode: render every frame from here
                                  // on (no files) and report frame times
    int smoke_frames = 0;         // quit after N displayed frames (CI smoke test)
    std::string smoke_capture_path;  // capture the window path before quitting

    std::string executable_path;
    std::string resume_dir;       // restore a snapshot
    bool fresh_heights = false;   // with --resume: re-solve heights (after a fix)
    std::vector<std::string> warp_bases;  // --warp-base: other states to try the warp from
    std::string warp_area;        // with --resume: "REGION/AREA" to play on in (app/AreaWarp.h)
    std::string area_catalog_path;        // --area-catalog: solve every ROM area, write the table, exit
    std::string area_render_dir;          // --area-render: draw ROM areas whole into DIR, exit
    std::string terrain_audit_path;       // --terrain-audit: terrain against collision, per ROM area, exit
    std::vector<std::string> area_only;   // --area R/S[/V]: only these areas
    AreaView area_view;                   // --area-scale, --area-view, --area-yaw, --area-focus
    std::string area_spots_path;          // --area-spots: close-ups to draw as well
    int area_part = 0, area_parts = 1;    // --area-part I/N: only every N-th picture
    std::vector<std::string> stamp_dirs;  // --stamp-areas: states to name the ROM area of, then exit
    std::string determinism_path;         // --determinism: probe replay determinism, write fingerprints, exit
    // Replay recorder (docs/decisions.md).
    std::string record_dir;       // --record ROOT: record sessions there
    bool no_record = false;       // --no-record or LOG2V_REPLAY=0
    std::string replay_dir;       // --replay SESSION: play it back exactly
    long long replay_from = -1;   // --from F: start at the checkpoint at or before frame F
    bool replay_resteer = false;  // --resteer: the current WalkSteer drives steered frames
    long long replay_to = -1;     // --to F: stop after frame F (capture mode: render it)
    // Trailer / video export overrides (src/replay/Trailer.h).
    int hero_cid = 0;             // --hero NAME: swap player model (0 = recorded)
    bool hide_hud = false;        // --no-hud: hide priority-0 HUD overlay
    float time_sweep_start = -1.0f;  // --time-sweep START..END: interpolate hour across clip
    float time_sweep_end = -1.0f;
    std::string edit_path;        // --edit FILE: trailer keyframe edit.ini
    std::string video_path;       // --video OUT.mp4: pipe rendered frames to ffmpeg
    std::string command_line;     // as typed, for session.ini
    std::string assets_dir = "assets";
    std::string captures_dir = "captures";
    std::string dump_root;
    std::string cache_dir;
    std::string dump_assets_path; // capture mode: tile/sprite PNGs + index.tsv
    std::string snapshot_dir;     // capture mode: write a snapshot there
    bool choose_rom = false;      // --choose-rom: show the ROM set-up window on purpose
    bool packaged = false;        // resolved by Places: keep writable data in per-user folder
    bool assets_set = false;      // --assets given explicitly
    bool save_set = false;        // --save given explicitly
    bool record_set = false;      // --record given explicitly
    bool frames_set = false;      // --frames given (resume defaults to 1)
    bool yaw_set = false, pitch_set = false, distance_set = false, voxel_set = false;
};

int run_app(const AppOptions& options);

}  // namespace log2v
