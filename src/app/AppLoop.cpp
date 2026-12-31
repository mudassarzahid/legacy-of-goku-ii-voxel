// The windowed play loop: input, emulation at the display's pace, drawing,
// overlays, audio and frame pacing.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>

#include "app/AppSession.h"
#include "core/Env.h"
#include "core/Path.h"
#include "input/GbaKeys.h"
#include "render/Camera.h"
#include "render/GlCommon.h"

namespace log2v {
namespace {

constexpr float kGbaHz = 59.7275f;

}  // namespace

int AppSession::play() {
    layout();
    profile_ = std::make_unique<FrameProfile>(env::profile());
    pacer_.set_refresh(display_refresh_hz(window_));
    pacer_.reset(FramePacer::Clock::now());
    scripted_keys_.parse(env::text("LOG2V_SMOKE_KEYS"));
    // LOG2V_SMOKE_SEQUENCE="FROM:STEP": a --smoke-capture run also writes the
    // window every STEP loop frames from FROM as <capture>_<frame>.
    if (const char* seq = env::text("LOG2V_SMOKE_SEQUENCE")) {
        char* colon = nullptr;
        smoke_shot_from_ = std::strtoull(seq, &colon, 10);
        smoke_shot_every_ = colon && *colon == ':' ? std::strtoull(colon + 1, nullptr, 10) : 1;
    }

    while (running_) {
        FrameProfile& profile = *profile_;
        profile.begin_frame();
        const auto loop_start = FramePacer::Clock::now();
        scripted_keys_.push(frame_counter_);
        if (frame_counter_ % 120 == 0) pacer_.set_refresh(display_refresh_hz(window_));
        const RuntimeInput actions = poll_events(&pressed_, console_ok_ ? &console_ : nullptr);
        if (actions.quit) running_ = false;
        if (actions.open_console && console_ok_) console_.show();
        track_console();
        apply_actions(actions);

        const bool fast_forward = pressed_.count(SDLK_TAB) != 0;
        const std::uint32_t gba_keys = read_gba_keys(pressed_, keybinds_, controller_);
        const Sticks sticks = read_sticks(controller_);
        const bool manual_yaw = steer_camera(actions, sticks);
        const AimOutput intent = walk_intent(gba_keys, sticks, manual_yaw);

        const std::uint64_t clock_frames = game_frames_;
        profile.mark(FrameProfile::kEvents);
        if (resync_pacer_) {
            pacer_.reset(loop_start);
            resync_pacer_ = false;
        }
        int frames = 0;
        if (!paused_) {
            frames = fast_forward ? 4 : pacer_.frames(loop_start, presented_on_vsync_);
            if (fast_forward) pacer_.reset(loop_start);
        } else {
            pacer_.reset(loop_start);
        }
        if (!have_scene_ && !paused_) frames = std::max(frames, 1);
        profile.ran(frames);
        if (frames > 0) {
            step_game(frames, gba_keys, intent);
        } else if (crossing_.active()) {
            scene_ = crossing_.scene();  // the game is ahead, on the map he has not reached
        } else if (paused_ || !have_scene_) {
            host_.capture_snapshot();
            scene_ = decode_frame(host_);
            have_scene_ = true;
        }
        walk_relative_ = camera_relative(scene_, voxel_enabled_);
        // The compressed day cycle advances with emulated game time, so it
        // stops when the game pauses and follows Tab's fast-forward.
        day_clock_.update(static_cast<float>(game_frames_ - clock_frames) / kGbaHz);
        draw_game(manual_yaw);

        if (!renderer_.terrain_busy()) {
            std::string log;
            if (assets_.reload_if_changed(&log)) {
                std::printf("[assets] reloaded %s/pack.ini\n", assets_.dir().c_str());
                if (!log.empty()) std::fprintf(stderr, "[assets] %s", log.c_str());
            }
        }
        if (actions.dump_assets) {
            char stamp[32];
            const std::time_t now = std::time(nullptr);
            std::strftime(stamp, sizeof(stamp), "%Y%m%d-%H%M%S", std::localtime(&now));
            const std::string root = options_.dump_root.empty() ? (options_.assets_dir + "/dump") : options_.dump_root;
            const std::string dir = utf8_string(fs_path(root) / stamp);
            renderer_.dump_assets(dir, world_);
            set_title("assets on screen -> " + dir);
        }

        profile.mark(FrameProfile::kDesk);
        draw_overlays();
        queue_audio(fast_forward);
        profile.mark(FrameProfile::kOverlay);
        present(loop_start);
        ++frame_counter_;
        after_frame();
    }
    return 0;
}

// LOG2V_CONSOLE_OPEN=1 shows the bar over a scene that has already started,
// LOG2V_CONSOLE_CMD runs one command in it and LOG2V_CONSOLE_TYPE leaves text
// in the field (screenshots, smoke tests). The bar pauses the game and
// swallows keys while it is up; closing it puts the game back as it was.
void AppSession::track_console() {
    static const bool open_on_start = env::flag("LOG2V_CONSOLE_OPEN");
    if (!console_start_done_ && open_on_start && console_ok_ && frame_counter_ >= 8) {
        console_.show();
        console_.print("Command bar (T). Type /help. Cmd+V pastes.");
        const char* command = env::text("LOG2V_CONSOLE_CMD");
        if (command && *command) {
            console_.type(command);
            console_.submit();
        }
        const char* text = env::text("LOG2V_CONSOLE_TYPE");
        if (text && *text) console_.type(text);
        console_start_done_ = true;
    }
    if (console_.open() != console_was_open_) {
        console_was_open_ = console_.open();
        pressed_.clear();
        if (console_was_open_) {
            paused_before_console_ = paused_;
            paused_ = true;
        } else {
            paused_ = paused_before_console_;
        }
    }
}

void AppSession::apply_actions(const RuntimeInput& actions) {
    if (actions.toggle_voxel) voxel_enabled_ = !voxel_enabled_;
    if (actions.toggle_pause && !console_.open()) paused_ = !paused_;
    if (actions.toggle_free_look) free_look_ = !free_look_;
    if (actions.click) clicked_ = !(own_eyes() && mouse_free_);  // that one takes the mouse back
    if (actions.release) clicked_ = false;
    if (actions.toggle_auto_camera) {
        auto_camera_ = !auto_camera_;
        SDL_SetWindowTitle(window_,
                           (title_ + (auto_camera_ ? "  |  auto camera on (C)" : "  |  auto camera off")).c_str());
        std::printf("[camera] auto camera %s\n", auto_camera_ ? "on" : "off");
    }
    if (actions.resized) layout();
    if (actions.toggle_fullscreen) {
        const Uint32 flags = SDL_GetWindowFlags(window_);
        SDL_SetWindowFullscreen(window_, (flags & SDL_WINDOW_FULLSCREEN_DESKTOP) ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP);
        layout();
    }
    if (actions.save_state) {
        std::error_code ec;
        const std::filesystem::path parent = fs_path(state_path_).parent_path();
        if (!parent.empty()) std::filesystem::create_directories(parent, ec);
        std::printf("[app] save state -> %s (%s)\n", state_path_.c_str(),
                    host_.save_state(state_path_) ? "ok" : "failed");
    }
    if (actions.load_state) {
        std::printf("[app] load state <- %s (%s)\n", state_path_.c_str(),
                    host_.load_state(state_path_) ? "ok" : "failed");
        world_.reset();
        have_scene_ = false;
    }
    if (actions.screenshot) {
        const std::filesystem::path dir =
            fs_path(options_.captures_dir.empty() ? "captures" : options_.captures_dir);
        std::error_code ec;
        std::filesystem::create_directories(dir, ec);
        const std::time_t now = std::time(nullptr);
        char name[64];
        std::strftime(name, sizeof name, "screenshot-%Y%m%d-%H%M%S.png", std::localtime(&now));
        const std::string out = utf8_string(dir / name);
        std::printf("[app] screenshot %s %s\n", out.c_str(), renderer_.capture(out) ? "written" : "failed");
    }
}

void AppSession::play_frame(std::uint32_t gba_keys, const AimOutput& intent) {
    ++game_frames_;
    const std::uint32_t held = title_wait_.keys(host_.snapshot(), game_frames_);
    recorder_.intent({gba_keys | held, input_yaw_, walk_relative_, voxel_enabled_});
    host_.set_keys(steer_.keys(intent.keys, intent.walk, scene_, intent.aim) | held);
    recorder_.steering(true);
    steer_.pre_step(host_, scene_, intent.walk, intent.aim);
    recorder_.steering(false);
    host_.run_frame();
    host_.capture_snapshot();
    scene_ = decode_frame(host_);
    profile_->mark(FrameProfile::kEmulate);
    world_.update(scene_, renderer_.map_ahead(scene_.memory));
    recorder_.steering(true);
    steer_.post_step(host_, scene_, world_, camera_relative(scene_, voxel_enabled_));
    recorder_.steering(false);
    profile_->mark(FrameProfile::kWorld);
}

void AppSession::step_game(int frames, std::uint32_t gba_keys, const AimOutput& intent) {
    have_scene_ = true;
    if (crossing_.active()) {
        cross_seam(frames, gba_keys, intent);
        return;
    }
    for (int i = 0; i < frames; ++i) {
        play_frame(gba_keys, intent);
        if (begin_crossing()) break;
    }
}

void AppSession::draw_game(bool manual_yaw) {
    render_options_.voxel = voxel_enabled_;
    render_options_.auto_camera = auto_camera_;
    render_options_.manual_yaw = manual_yaw;
    render_options_.paused = paused_;
    render_options_.suppress_fade = crossing_.active();
    render_options_.time_of_day = day_clock_.hour();
    render_options_.camera.yaw_deg = yaw_;
    render_options_.camera.pitch_deg = pitch_;
    render_options_.camera.distance = distance_;
    profile_->gpu_begin();
    renderer_.draw(crossing_.active() ? crossing_.snapshot() : host_.snapshot(), scene_, world_, render_options_, host_.framebuffer());
    profile_->gpu_end();
    {
        // What the player saw, for a replay to draw it again (quantized so a
        // still camera writes nothing; the hour to the minute).
        const CameraSettings& seen = renderer_.active_camera();
        const float hour = day_clock_.hour() >= 0.0f ? day_clock_.hour() : current_local_hour();
        auto q = [](float v, float step) { return std::round(v / step) * step; };
        recorder_.view({q(seen.yaw_deg, 0.1f), q(seen.pitch_deg, 0.1f), q(seen.distance, 0.5f),
                        q(hour, 1.0f / 60.0f), voxel_enabled_, render_options_.follow_player});
    }
    profile_->mark(FrameProfile::kDraw);
    if (auto_camera_ && voxel_enabled_ && scene_.field && !manual_yaw) yaw_ = renderer_.active_camera().yaw_deg;
}

void AppSession::draw_overlays() {
    if (!console_ok_ || !console_.open()) return;
    // The bar sits on the letterboxed 240x160 game rect.
    const int view_w = renderer_.width();
    const int view_h = renderer_.height();
    const float fit =
        std::min(static_cast<float>(view_w) / kScreenWidth, static_cast<float>(view_h) / kScreenHeight);
    const int game_w = std::max(1, static_cast<int>(std::lround(kScreenWidth * fit)));
    const int game_h = std::max(1, static_cast<int>(std::lround(kScreenHeight * fit)));
    console_.draw((view_w - game_w) / 2, (view_h - game_h) / 2, game_w, game_h, drawable_scale_,
                  static_cast<double>(SDL_GetTicks64()) / 1000.0);
}

void AppSession::queue_audio(bool fast_forward) {
    if (!audio_enabled_) return;
    if (fast_forward || paused_) {
        audio_.clear();
    } else {
        audio_.queue_frames(host_);
    }
}

void AppSession::present(FramePacer::Clock::time_point loop_start) {
    const auto swap_start = FramePacer::Clock::now();
    SDL_GL_SwapWindow(window_);
    profile_->mark(FrameProfile::kSwap);
    const auto now = FramePacer::Clock::now();
    const double took = std::chrono::duration<double>(now - loop_start).count();
    presented_on_vsync_ = std::chrono::duration<double>(now - swap_start).count() > 0.001;
    const double wait = pacer_.until_due(now);
    if (!paused_ && took < 0.5 * pacer_.refresh_seconds() && wait > 0.001) {
        SDL_Delay(static_cast<Uint32>(wait * 1000.0));
    }
    profile_->mark(FrameProfile::kPace);
    profile_->end_frame(renderer_.last_rebuild_ms());
}

// Smoke-test captures (--smoke-frames, LOG2V_SMOKE_SEQUENCE) and the periodic log line.
void AppSession::after_frame() {
    const std::string& capture = options_.smoke_capture_path;
    if (smoke_shot_every_ > 0 && frame_counter_ >= smoke_shot_from_ &&
        (frame_counter_ - smoke_shot_from_) % smoke_shot_every_ == 0 && !capture.empty()) {
        std::string shot = capture;
        const std::size_t dot = shot.rfind('.');
        shot.insert(dot == std::string::npos ? shot.size() : dot,
                    "_" + std::to_string(static_cast<unsigned long long>(frame_counter_)));
        renderer_.capture(shot);
        const FieldMemory& m = scene_.memory;
        std::printf("[app] shot %llu game %llu area %llu field %d black %d walker %d,%d\n",
                    static_cast<unsigned long long>(frame_counter_), static_cast<unsigned long long>(game_frames_),
                    static_cast<unsigned long long>(world_.area()), scene_.field ? 1 : 0,
                    black_permil(host_.framebuffer()), m.has_player ? m.walk_x + m.player.x + m.player.w / 2 : -1,
                    m.has_player ? m.walk_y + m.player.y + m.player.h : -1);
    }
    if (options_.smoke_frames > 0 && frame_counter_ >= static_cast<std::uint64_t>(options_.smoke_frames)) {
        if (!capture.empty()) {
            renderer_.capture(capture);
            std::printf("[app] captured %s (window path)\n", capture.c_str());
        }
        running_ = false;
    }
    if (frame_counter_ % 600 == 0) {
        std::printf("[app] frame %llu field=%d voxel=%d world=(%d,%d) area=%llu rebuild=%.2fms\n",
                    static_cast<unsigned long long>(frame_counter_), scene_.field ? 1 : 0, voxel_enabled_ ? 1 : 0,
                    world_.camera_x(), world_.camera_y(), static_cast<unsigned long long>(world_.area()),
                    renderer_.last_rebuild_ms());
        std::fflush(stdout);
    }
}

void AppSession::layout() {
    int window_w = 0, window_h = 0;
    SDL_GetWindowSize(window_, &window_w, &window_h);
    SDL_GL_GetDrawableSize(window_, &drawable_w_, &drawable_h_);
    drawable_scale_ = window_w > 0 ? static_cast<float>(drawable_w_) / window_w : 1.0f;
    renderer_.resize(drawable_w_, drawable_h_);
}

void AppSession::set_title(const std::string& message) {
    SDL_SetWindowTitle(window_, message.empty() ? title_.c_str() : (title_ + "  |  " + message).c_str());
    if (!message.empty()) std::printf("[app] %s\n", message.c_str());
}

}  // namespace log2v
