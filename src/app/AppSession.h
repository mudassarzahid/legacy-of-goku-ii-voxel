// One run of the app: window, GL, emulator host, renderer and the play loop.
// Methods are split by concern across App.cpp (setup, teardown, headless
// dispatch), AppLoop.cpp (the windowed frame loop), AppCamera.cpp (camera,
// walk and aim) and AppCrossing.cpp (over a stitched seam).
#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <unordered_set>
#include <utility>
#include <vector>

#include <SDL.h>

#include "app/App.h"
#include "app/AppInput.h"
#include "app/AppInternal.h"
#include "app/FramePacer.h"
#include "app/FrameProfile.h"
#include "app/SeamCrossing.h"
#include "app/TitleWait.h"
#include "app/WalkSteer.h"
#include "assets/AssetPack.h"
#include "console/Console.h"
#include "gba/Decode.h"
#include "host/mgba/MgbaHost.h"
#include "input/AimControl.h"
#include "input/Keybinds.h"
#include "render/DayCycle.h"
#include "render/Renderer.h"
#include "replay/ReplayPlayer.h"
#include "replay/ReplayRecorder.h"
#include "replay/Trailer.h"
#include "scene/WorldMap.h"

namespace log2v {

class AppSession {
public:
    explicit AppSession(const AppOptions& options);
    ~AppSession();
    AppSession(const AppSession&) = delete;
    AppSession& operator=(const AppSession&) = delete;

    // The process exit code.
    int run();

private:
    // ---- setup (App.cpp) ----
    bool open_window();
    bool open_host();
    // The host and the asset pack, and all that is read ahead of time begins.
    bool open_cartridge();
    bool open_replay();
    void open_view();
    void open_input();
    void open_console();
    void resume();
    bool start_recording();

    // ---- the game's start, unseen (AppIntro.cpp) ----
    bool should_skip_intro() const;
    void skip_intro();

    // ---- play loop (AppLoop.cpp; camera and aim in AppCamera.cpp) ----
    int play();
    void apply_actions(const RuntimeInput& actions);
    void track_console();
    // Camera keys and mouse orbit; returns whether yaw moved.
    bool steer_camera(const RuntimeInput& actions, const Sticks& sticks);
    void zoom(float by);
    void hold_mouse(const RuntimeInput& actions);
    bool own_eyes() const { return voxel_enabled_ && scene_.field && first_person(distance_); }
    AimOutput walk_intent(std::uint32_t gba_keys, const Sticks& sticks, bool manual_yaw);
    void step_game(int frames, std::uint32_t gba_keys, const AimOutput& intent);
    void play_frame(std::uint32_t gba_keys, const AimOutput& intent);
    void draw_game(bool manual_yaw);
    void draw_overlays();
    void queue_audio(bool fast_forward);
    void present(FramePacer::Clock::time_point loop_start);
    void after_frame();

    // ---- over a stitched seam (AppCrossing.cpp) ----
    bool begin_crossing();
    void cross_seam(int frames, std::uint32_t gba_keys, const AimOutput& intent);
    void play_unseen();
    void enter_next_map(std::uint32_t gba_keys, const AimOutput& intent);

    void layout();
    void set_title(const std::string& message);

    const AppOptions& options_;
    const bool headless_;
    const std::string title_ = "Legacy of Goku II - Voxel";

    SDL_Window* window_ = nullptr;
    SDL_GLContext gl_context_ = nullptr;
    SDL_GameController* controller_ = nullptr;
    int drawable_w_ = 0, drawable_h_ = 0;
    float drawable_scale_ = 1.0f;
    bool sdl_ready_ = false;
    bool renderer_ready_ = false;
    bool host_ready_ = false;

    Renderer renderer_;
    MgbaHost host_;
    HostConfig host_config_;
    ReplayRecorder recorder_;
    std::string record_root_;
    ReplayPlayer replay_;
    Keybinds keybinds_;
    AudioDevice audio_;
    bool audio_enabled_ = false;
    Console console_;
    bool console_ok_ = false;
    AssetPack assets_;
    WorldMap world_;
    Scene scene_;
    RenderOptions render_options_;
    DayClock day_clock_;
    bool stitch_maps_ = true;
    std::string state_path_;
    std::vector<std::pair<int, std::uint32_t>> presses_;

    // Camera and view toggles.
    bool voxel_enabled_ = true;
    bool paused_ = false;
    bool free_look_ = false;
    bool auto_camera_ = false;
    float yaw_ = 0.0f, pitch_ = 45.0f, distance_ = 200.0f;
    bool mouse_drag_ = false;
    int mouse_x_ = 0, mouse_y_ = 0;
    float pitch_outside_ = 45.0f;  // before the view came near him
    float pitch_goal_ = 0.0f;
    bool pitch_eases_ = false;
    // In first person the mouse turns his head, and is the game's until Escape.
    bool mouse_held_ = false, mouse_free_ = false;
    bool clicked_ = false;  // the left button is down over the game
    AimControl aim_;
    MoveIntent look_;  // the way he last walked or aimed

    // Loop state.
    bool running_ = true;
    bool have_scene_ = false;
    bool resync_pacer_ = false;  // wall time passed the pacer must not catch up on
    std::uint64_t frame_counter_ = 0;
    std::uint64_t game_frames_ = 0;
    TitleWait title_wait_;
    std::unordered_set<SDL_Keycode> pressed_;
    std::unique_ptr<FrameProfile> profile_;
    FramePacer pacer_;
    bool presented_on_vsync_ = true;
    WalkSteer steer_;
    bool walk_relative_ = false;
    float input_yaw_ = 0.0f;
    std::uint32_t input_dpad_ = 0;
    bool console_was_open_ = false;
    bool paused_before_console_ = false;
    bool console_start_done_ = false;
    ScriptedKeys scripted_keys_;
    std::uint64_t smoke_shot_from_ = 0, smoke_shot_every_ = 0;  // LOG2V_SMOKE_SEQUENCE

    // Over a stitched seam he strides on while the game plays its fades and its load unseen.
    SeamCrossing crossing_;
    struct Unseen {
        int frames = 0;
        std::uint64_t area = 0;       // the one he leaves
        std::uint32_t next_map = 0;   // AreaSpec::fmap_addr
        bool dark = false;            // the game has blanked its picture to load
        std::uint32_t player = 0;     // his object on the next map
        bool through = false;         // he is on his own feet there
    } unseen_;
};

}  // namespace log2v
