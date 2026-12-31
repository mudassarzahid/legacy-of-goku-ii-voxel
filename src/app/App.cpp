// run_app: window, GL, host, replay, console and assets set up; headless runs
// hand over to AppCapture, windowed ones to the play loop (AppLoop.cpp).
#include "app/App.h"

#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <thread>
#include <vector>

#include "app/AppInternal.h"
#include "app/AppSession.h"
#include "app/AreaWarp.h"
#include "console/ConsoleCommands.h"
#include "core/Env.h"
#include "core/Path.h"
#include "input/GbaKeys.h"
#include "render/GlCommon.h"

namespace log2v {

AppSession::AppSession(const AppOptions& options)
    : options_(options), headless_(!options.capture_path.empty() || !options.video_path.empty()) {}

AppSession::~AppSession() {
    if (console_ok_) console_.shutdown();
    audio_.close();
    profile_.reset();
    renderer_.forget_cartridge();
    if (renderer_ready_) renderer_.shutdown();
    if (host_ready_) host_.shutdown();
    if (controller_) SDL_GameControllerClose(controller_);
    if (gl_context_) SDL_GL_DeleteContext(gl_context_);
    if (window_) SDL_DestroyWindow(window_);
    if (sdl_ready_) SDL_Quit();
}

int AppSession::run() {
    open_view();
    if (!open_cartridge() || !open_window()) return 1;
    // Start before --resume and --warp-area so the replay includes both.
    record_root_ = options_.record_dir.empty() ? "replays" : options_.record_dir;
    if (options_.replay_dir.empty() && !options_.no_record && options_.record_set) {
        start_recording();
    }
    if (!open_replay()) return 2;
    open_input();
    open_console();

    voxel_enabled_ = options_.voxel;
    auto_camera_ = options_.auto_camera;
    pitch_ = options_.camera_pitch;
    distance_ = options_.camera_distance;
    world_.set_stitched_neighbors(stitch_maps_);
    presses_ = parse_press_spec(options_.press_spec);
    state_path_ = options_.state_path.empty() ? with_suffix(options_.rom_path, ".state") : options_.state_path;
    resume();
    if (should_skip_intro()) skip_intro();

    if (headless_) {
        run_headless_capture(options_, host_, world_, renderer_, render_options_, host_config_.save_path,
                             voxel_enabled_, free_look_, presses_,
                             options_.replay_dir.empty() ? nullptr : &replay_, &recorder_);
        return 0;
    }
    return play();
}

bool AppSession::open_window() {
    SDL_SetHint(SDL_HINT_MOUSE_FOCUS_CLICKTHROUGH, "1");
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMECONTROLLER) != 0) {
        std::fprintf(stderr, "[app] SDL_Init failed: %s\n", SDL_GetError());
        return false;
    }
    sdl_ready_ = true;

    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 2);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);

    // Headless captures render at 1x; --bench keeps Retina to match windowed cost.
    const bool retina = !headless_ || options_.bench_from >= 0;
    Uint32 window_flags = SDL_WINDOW_OPENGL | (retina ? SDL_WINDOW_ALLOW_HIGHDPI : 0);
    if (!headless_) window_flags |= SDL_WINDOW_RESIZABLE;
    if (headless_ || options_.hidden) window_flags |= SDL_WINDOW_HIDDEN;

    window_ = SDL_CreateWindow(title_.c_str(), SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                               options_.width, options_.height, window_flags);
    if (!window_) {
        std::fprintf(stderr, "[app] SDL_CreateWindow failed: %s\n", SDL_GetError());
        return false;
    }
    gl_context_ = SDL_GL_CreateContext(window_);
    if (!gl_context_) {
        std::fprintf(stderr, "[app] SDL_GL_CreateContext failed: %s\n", SDL_GetError());
        return false;
    }
    SDL_GL_MakeCurrent(window_, gl_context_);
    // A hidden window does not wait for the screen: while the display sleeps, that wait never ends.
    SDL_GL_SetSwapInterval(headless_ || options_.hidden ? 0 : 1);

    std::string error;
    if (!load_gl_functions(SDL_GL_GetProcAddress, &error)) {
        std::fprintf(stderr, "[app] %s\n", error.c_str());
        return false;
    }

    drawable_w_ = options_.width;
    drawable_h_ = options_.height;
    SDL_GL_GetDrawableSize(window_, &drawable_w_, &drawable_h_);
    const char* gl_renderer = reinterpret_cast<const char*>(glGetString(GL_RENDERER));
    std::printf("[app] GL %s | %s | window %dx%d drawable %dx%d\n", glGetString(GL_VERSION),
                gl_renderer ? gl_renderer : "(null)", options_.width, options_.height, drawable_w_,
                drawable_h_);
    if (options_.bench_from >= 0 && gl_renderer && std::strstr(gl_renderer, "Software")) {
        std::fprintf(stderr,
                     "[bench] warning: software OpenGL renderer (%s) - frame times are not "
                     "hardware GPU times and --bench will be very slow (sandbox blocking GPU?)\n",
                     gl_renderer);
    }

    if (!renderer_.init(&error)) {
        std::fprintf(stderr, "[app] renderer init failed: %s\n", error.c_str());
        return false;
    }
    renderer_ready_ = true;
    renderer_.resize(drawable_w_, drawable_h_);
#ifndef __APPLE__
    if (window_flags & SDL_WINDOW_HIDDEN) renderer_.draw_offscreen();
#endif
    return true;
}

bool AppSession::open_host() {
    namespace fs = std::filesystem;
    host_config_.rom_path = options_.rom_path;
    host_config_.bios_path = options_.bios_path;
    host_config_.save_path = options_.save_path;
    if (headless_ && !options_.resume_dir.empty() && !options_.save_set) {
        std::error_code ec;
        host_config_.save_path = options_.resume_dir + "/scratch.sav";
        if (fs::exists(fs_path(options_.resume_dir + "/game.sav"), ec)) {
            fs::copy_file(fs_path(options_.resume_dir + "/game.sav"), fs_path(host_config_.save_path),
                          fs::copy_options::overwrite_existing, ec);
        }
    }
    // A replay runs on its checkpoints' save bytes, never on a file.
    if (!options_.replay_dir.empty()) host_config_.save_path.clear();
    if (!host_config_.save_path.empty()) {
        std::error_code ec;
        const fs::path parent = fs_path(host_config_.save_path).parent_path();
        if (!parent.empty()) fs::create_directories(parent, ec);
    }
    host_config_.verbose = options_.verbose;
    std::string error;
    if (!host_.init(host_config_, &error)) {
        std::fprintf(stderr, "[app] host init failed: %s\n", error.c_str());
        return false;
    }
    host_ready_ = true;
    std::printf("[app] ROM '%s' (%s) save=%s\n", host_.game_title().c_str(), host_.game_code().c_str(),
                host_config_.save_path.c_str());
    if (!host_.is_known_rom()) {
        std::fprintf(stderr,
                     "[app] warning: game code '%s' is not ALFE/ALFP; field heuristics may not apply\n",
                     host_.game_code().c_str());
    }
    return true;
}

bool AppSession::open_cartridge() {
    std::string log;
    std::thread pack([&] { assets_.load(options_.assets_dir, &log); });
    if (!options_.cache_dir.empty()) {
        renderer_.set_build_cache(BuildCache(fs_path(options_.cache_dir)));
    }
    const bool open = open_host();
    if (open && !headless_) {
        host_.capture_snapshot();
        renderer_.read_cartridge(host_.snapshot());
    }
    pack.join();
    if (!log.empty()) std::fprintf(stderr, "[assets] %s", log.c_str());
    renderer_.set_assets(&assets_);
    renderer_.set_async_builds(!headless_);
    ViewState resumed;
    if (!options_.resume_dir.empty()) load_view(options_.resume_dir + "/view.ini", &resumed);
    if (open && !headless_) {
        // resume() loads the state again, where the recorder sees it.
        const bool resuming = !options_.resume_dir.empty() && options_.replay_dir.empty() && options_.warp_area.empty() &&
                              host_.load_state(options_.resume_dir + "/state.ss");
        if (resuming) host_.capture_snapshot();
        renderer_.prepare_cartridge(host_.snapshot(), resumed.region, resumed.sub);
        world_.know_areas(renderer_.areas());
        if (resuming) renderer_.foresee_resumed(host_.snapshot(), decode_frame(host_), render_options_);
    }
    return open;
}

bool AppSession::start_recording() {
    std::string why;
    if (recorder_.start(record_root_, host_, options_.command_line, &why,
                        replay_limits_from(env::text("LOG2V_REPLAY_LIMITS")))) {
        std::printf("[replay] recording to %s\n", recorder_.session_dir().c_str());
        return true;
    }
    std::fprintf(stderr, "[replay] not recording: %s\n", why.c_str());
    return false;
}

bool AppSession::open_replay() {
    if (options_.replay_dir.empty()) return true;
    std::uint64_t from = options_.replay_from >= 0 ? static_cast<std::uint64_t>(options_.replay_from) : 0u;
    if (options_.replay_from < 0 && !options_.edit_path.empty()) {
        TrailerEdit pre;
        if (read_trailer_edit(options_.edit_path, &pre) && pre.in_frame >= 0) {
            from = static_cast<std::uint64_t>(pre.in_frame);
        }
    }
    std::string error;
    if (!replay_.open(options_.replay_dir, from, &error) || !replay_.start(host_, &error)) {
        std::fprintf(stderr, "[replay] %s\n", error.c_str());
        return false;
    }
    return true;
}

void AppSession::open_input() {
    keybinds_.load(options_.keybinds_path.empty() ? "keybinds.ini" : options_.keybinds_path);
    std::printf("[keys] %s\n[keys] edit %s to rebind\n", keybinds_.describe().c_str(),
                keybinds_.path().c_str());

    audio_enabled_ = !headless_ && !options_.mute;
    if (audio_enabled_ && !audio_.open(host_.audio_sample_rate())) {
        std::fprintf(stderr, "[app] audio disabled\n");
    }

    const int controller_count = SDL_NumJoysticks();
    for (int i = 0; i < controller_count && !controller_; ++i) {
        if (SDL_IsGameController(i)) controller_ = SDL_GameControllerOpen(i);
    }
}

void AppSession::open_view() {
    const char* stitch_env = env::text("LOG2V_STITCH_MAPS");
    stitch_maps_ = (stitch_env && stitch_env[0] != '\0') ? stitch_env[0] != '0' : options_.stitch_maps;

    render_options_.voxel = options_.voxel;
    render_options_.follow_player = options_.follow_camera;
    render_options_.auto_camera = options_.auto_camera;
    render_options_.stitch_maps = stitch_maps_;
    render_options_.time_of_day = options_.time_of_day;
    render_options_.camera.pitch_deg = options_.camera_pitch;
    render_options_.camera.distance = options_.camera_distance;
    render_options_.camera.yaw_deg = options_.camera_yaw;
    // The outdoor clock behind /time and /set-time: the wall clock unless --time fixed it.
    if (options_.time_of_day >= 0.0f) day_clock_.set_fixed(options_.time_of_day);
}

void AppSession::open_console() {
    if (headless_) return;
    std::string error;
    console_ok_ = console_.init(&error);
    if (!console_ok_) {
        std::fprintf(stderr, "[console] %s\n", error.c_str());
        return;
    }
    register_console_commands(console_, day_clock_, render_options_, keybinds_);
}

// --resume: the saved state, its world cache, heights and camera; then --warp-area.
void AppSession::resume() {
    if (options_.resume_dir.empty() || !options_.replay_dir.empty()) return;
    ViewState view{voxel_enabled_, free_look_, options_.follow_camera, yaw_, pitch_, distance_, auto_camera_, -1.0f};
    if (!resume_from(options_.resume_dir, host_, world_, renderer_, options_.fresh_heights, &view)) {
        std::fprintf(stderr, "[resume] cannot restore %s\n", options_.resume_dir.c_str());
        return;
    }
    std::printf("[resume] %s%s\n", options_.resume_dir.c_str(),
                options_.fresh_heights ? " (heights solved anew)" : "");
    if (!options_.warp_area.empty()) {
        int region = 0, sub = 0;
        std::string note;
        if (std::sscanf(options_.warp_area.c_str(), "%d/%d", &region, &sub) != 2) {
            note = "bad --warp-area (want REGION/AREA)";
        } else if (warp_with_fallback(host_, region, sub, options_.warp_bases, &note)) {
            world_.reset();
            std::printf("[warp] %s\n", note.c_str());
            note.clear();
        }
        if (!note.empty()) {
            std::fprintf(stderr, "[warp] %s\n", note.c_str());
            SDL_SetWindowTitle(window_, ("could not go to area " + options_.warp_area + ": " + note).c_str());
        }
    }
    if (!options_.voxel_set) voxel_enabled_ = view.voxel;
    // The lighting it was saved in, unless --time / LOG2V_TIME says otherwise
    // (the regression renders pin noon so before and after compare).
    if (options_.time_of_day < 0.0f && view.hour >= 0.0f) {
        day_clock_.set_fixed(view.hour);
        render_options_.time_of_day = view.hour;  // the headless capture draws with this
    }
    free_look_ = view.free_look;
    render_options_.follow_player = view.follow;
    if (!options_.auto_camera) auto_camera_ = view.auto_camera;
    render_options_.auto_camera = auto_camera_;
    if (!options_.yaw_set) yaw_ = view.yaw;
    if (!options_.pitch_set) pitch_ = view.pitch;
    if (!options_.distance_set) distance_ = view.distance;
    render_options_.camera.yaw_deg = options_.yaw_set ? options_.camera_yaw : yaw_;
    render_options_.camera.pitch_deg = pitch_;
    render_options_.camera.distance = distance_;
}

int run_app(const AppOptions& options) {
    AppSession session(options);
    return session.run();
}

}  // namespace log2v
