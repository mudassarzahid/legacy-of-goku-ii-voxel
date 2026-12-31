// Headless runs (--capture, --bench, --video, replay renders): scene decoding helpers and per-frame tracing.
#include "app/AppInternal.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <thread>
#include <vector>

#include "app/TitleWait.h"
#include "app/WalkSteer.h"
#include "core/Env.h"
#include "core/Path.h"
#include "gba/Decode.h"
#include "host/mgba/MgbaHost.h"
#include "input/AimControl.h"
#include "input/GbaKeys.h"
#include "render/GlCommon.h"
#include "render/Renderer.h"
#include "replay/ReplayPlayer.h"
#include "replay/ReplayRecorder.h"
#include "replay/Trailer.h"
#include "scene/WorldMap.h"

namespace log2v {
namespace {

int walk_open_on_screen(const FieldMemory& memory) {
    if (!memory.found) return -1;
    int open = 0;
    for (int ty = 0; ty < kScreenHeight / 8; ++ty) {
        for (int tx = 0; tx < kScreenWidth / 8; ++tx) {
            const int px = memory.walk_x + tx * 8 + 4, py = memory.walk_y + ty * 8 + 4;
            if (px >= 0 && py >= 0 && memory.open(px / 8, py / 8)) ++open;
        }
    }
    return open;
}

bool walk_map_varies_on_screen(const FieldMemory& memory) {
    const int open = walk_open_on_screen(memory);
    return open > 0 && open < (kScreenWidth / 8) * (kScreenHeight / 8);
}

void trace_frame(int frame, const Scene& scene, const FrameSnapshot& snap,
                 const WorldMap& world, int black) {
    std::printf("TRACE %d field=%d sig=%d black=%d open=%d bg2=(%u,%u) bg3=(%u,%u) world=(%d,%d) rev=%llu",
                frame, scene.field ? 1 : 0, looks_like_field(snap) ? 1 : 0, black,
                walk_open_on_screen(scene.memory),
                snap.bg[2].hofs, snap.bg[2].vofs,
                snap.bg[3].hofs, snap.bg[3].vofs, world.camera_x(), world.camera_y(),
                static_cast<unsigned long long>(world.revision()));
    if (scene.memory.found) {
        std::uint32_t hash = 2166136261u;
        for (const std::uint8_t byte : scene.memory.walk) hash = (hash ^ byte) * 16777619u;
        std::printf(" walk=(%d,%d)#%08X", scene.memory.walk_x, scene.memory.walk_y, hash);
        if (const FieldPlayerMotion& m = scene.memory.motion; m.valid)
            std::printf(" player=(%.2f,%.2f) faces %d", static_cast<double>(m.pos_x) / 256.0, static_cast<double>(m.pos_y) / 256.0, m.facing);
        for (const FieldProjectile& p : scene.memory.projectiles)
            std::printf(" shot=(%.1f,%.1f %+.2f%+.2f)", static_cast<double>(p.pos_x) / 256.0, static_cast<double>(p.pos_y) / 256.0,
                        static_cast<double>(p.vx) / 256.0, static_cast<double>(p.vy) / 256.0);
        for (const FieldAttack& a : scene.memory.attacks)
            std::printf(" attack=(%.1f,%.1f)", static_cast<double>(a.pos_x) / 256.0, static_cast<double>(a.pos_y) / 256.0);
        for (const FieldBeam& b : scene.memory.beams) {
            const FieldBeam::Line l = b.line();
            std::printf(" beam=(%d%s %.0f,%.0f to %.0f,%.0f long %d at %d,%d%s)", static_cast<int>(b.phase), b.turned() ? " turned" : "",
                        static_cast<double>(l.x0), static_cast<double>(l.y0), static_cast<double>(l.x1), static_cast<double>(l.y1), b.length, b.x, b.y,
                        b.stopped ? " stopped" : "");
        }
    }
    for (const Sprite& sprite : scene.sprites) {
        std::printf(" [%d r%d %d,%d %dx%d t%u p%d%s%s]", sprite.oam_index,
                    static_cast<int>(sprite.role), sprite.x, sprite.y, sprite.w, sprite.h,
                    sprite.tile, sprite.priority, sprite.color256 ? "" : " 4bpp",
                    sprite.affine ? " aff" : "");
    }
    std::printf("\n");
    if (const char* maps = env::text("LOG2V_TRACE_MAPS")) {
        static std::FILE* out = open_file(maps, "wb");
        if (out) {
            const std::uint32_t f = static_cast<std::uint32_t>(frame);
            std::fwrite(&f, 4, 1, out);
            for (int bg = 0; bg < 4; ++bg) {
                std::fwrite(&snap.bg[bg].hofs, 2, 1, out);
                std::fwrite(&snap.bg[bg].vofs, 2, 1, out);
            }
            std::fwrite(snap.vram.data() + 0xE000, 1, 0x2000, out);
            std::fflush(out);
        }
    }
    if (const char* vram_at = env::text("LOG2V_TRACE_VRAM_AT")) {
        if (frame == std::atoi(vram_at)) {
            if (std::FILE* out = open_file("trace_vram.bin", "wb")) {
                std::fwrite(snap.vram.data(), 1, snap.vram.size(), out);
                std::fwrite(snap.palette.data(), 1, snap.palette.size(), out);
                std::fwrite(snap.oam.data(), 1, snap.oam.size(), out);
                std::fclose(out);
            }
        }
    }
    if (env::flag("LOG2V_TRACE_OAM")) {
        std::printf("  OAM");
        for (int i = 0; i < 12; ++i) {
            const std::uint8_t* o = snap.oam.data() + i * 8;
            std::printf(" %d:%04X/%04X/%04X", i, o[0] | (o[1] << 8), o[2] | (o[3] << 8),
                        o[4] | (o[5] << 8));
        }
        std::printf("\n");
    }
}

// --bench: what each frame cost, and which cost most.
class BenchLog {
public:
    using Clock = std::chrono::steady_clock;

    explicit BenchLog(bool paced) : paced_(paced) {}

    void stepped(double emulate_ms, double world_ms) {
        emulate_ += emulate_ms;
        world_ += world_ms;
        world_max_ = std::max(world_max_, world_ms);
    }
    // Draws a frame as the window does. A replay keeps the game's pace: what is built in
    // the background before a map is entered gets the time it gets in play, and no more.
    void draw(Renderer& renderer, const MgbaHost& host, const Scene& scene, const WorldMap& world,
              const RenderOptions& options, int frame) {
        if (paced_) {
            if (frames_.empty()) due_ = Clock::now();
            std::this_thread::sleep_until(due_);
            due_ = std::max(due_, Clock::now() - std::chrono::milliseconds(100)) + std::chrono::microseconds(16743);
        }
        const auto start = Clock::now();
        renderer.set_async_builds(true);
        renderer.draw(host.snapshot(), scene, world, options, host.framebuffer());
        glFinish();
        const double ms = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
        const bool entered = scene.field && world.area() != area_;
        if (entered) area_ = world.area();
        frames_.push_back({frame, ms, renderer.last_rebuild_ms(), entered});
    }
    void report(std::size_t vertices) const {
        if (frames_.empty()) return;
        std::vector<double> sorted;
        double sum = 0.0, rebuild_sum = 0.0, rebuild_max = 0.0;
        int rebuilds = 0, late = 0;
        for (const Frame& f : frames_) {
            sorted.push_back(f.ms);
            sum += f.ms;
            late += f.ms > 1000.0 / 59.7275;
            if (f.rebuild_ms <= 0.0) continue;
            ++rebuilds;
            rebuild_sum += f.rebuild_ms;
            rebuild_max = std::max(rebuild_max, f.rebuild_ms);
        }
        std::sort(sorted.begin(), sorted.end());
        const auto n = static_cast<double>(frames_.size());
        std::printf("[bench] %zu frames: render mean %.2f ms, p95 %.2f ms, max %.2f ms;"
                    " terrain rebuilt %d times, mean %.2f ms, max %.2f ms, %zu vertices\n",
                    frames_.size(), sum / n, sorted[sorted.size() * 95 / 100], sorted.back(), rebuilds,
                    rebuilds ? rebuild_sum / rebuilds : 0.0, rebuild_max, vertices);
        std::printf("[bench] emulate mean %.2f ms; world update mean %.2f ms, max %.2f ms; %d frames over a GBA frame\n",
                    emulate_ / n, world_ / n, world_max_, late);
        for (const Frame& f : frames_) {
            if (f.entered) std::printf("[bench] map entered at frame %d: render %.2f ms, terrain %.2f ms\n", f.frame, f.ms, f.rebuild_ms);
        }
        std::vector<Frame> slow = frames_;
        std::stable_sort(slow.begin(), slow.end(), [](const Frame& a, const Frame& b) { return a.ms > b.ms; });
        slow.resize(std::min<std::size_t>(slow.size(), 12));
        std::printf("[bench] slowest:");
        for (const Frame& f : slow) std::printf(" %d %.1f", f.frame, f.ms);
        std::printf("\n");
    }

private:
    struct Frame {
        int frame;
        double ms, rebuild_ms;
        bool entered;
    };
    const bool paced_;
    Clock::time_point due_;
    std::uint64_t area_ = 0;
    std::vector<Frame> frames_;
    double emulate_ = 0.0, world_ = 0.0, world_max_ = 0.0;
};

}  // namespace

std::string with_suffix(const std::string& path, const char* suffix) {
    const std::size_t dot = path.find_last_of('.');
    const std::size_t slash = path.find_last_of("/\\");
    if (dot != std::string::npos && (slash == std::string::npos || dot > slash)) {
        return path.substr(0, dot) + suffix;
    }
    return path + suffix;
}

int black_permil(const std::uint32_t* xbgr) {
    int dark = 0;
    for (int i = 0; i < kScreenWidth * kScreenHeight; ++i) {
        const std::uint32_t c = xbgr[i];
        const int sum = static_cast<int>((c & 0xFF) + ((c >> 8) & 0xFF) + ((c >> 16) & 0xFF));
        if (sum < 48) ++dark;
    }
    return dark * 1000 / (kScreenWidth * kScreenHeight);
}

// Mostly-black frames (story intro, text screens, door fades) keep 2D; rooms
// have solid black borders (~55% black) but a non-uniform walk map on screen.
Scene decode_frame(const MgbaHost& host) {
    Scene scene = decode_scene(host.snapshot());
    if (scene.field) {
        const int black = black_permil(host.framebuffer());
        if (black > 900 || (black > 550 && !walk_map_varies_on_screen(scene.memory))) {
            scene.field = false;
        }
    }
    return scene;
}

void run_headless_capture(const AppOptions& options, MgbaHost& host, WorldMap& world,
                          Renderer& renderer, RenderOptions& render_options,
                          const std::string& save_path, bool voxel_enabled, bool free_look,
                          const std::vector<std::pair<int, std::uint32_t>>& presses,
                          ReplayPlayer* replay, ReplayRecorder* recorder) {
    render_options.voxel = voxel_enabled;
    render_options.hero_cid = options.hero_cid;
    render_options.hide_hud = options.hide_hud;

    TrailerEdit edit;
    const bool has_edit = !options.edit_path.empty() && read_trailer_edit(options.edit_path, &edit);
    if (!options.edit_path.empty() && !has_edit) {
        std::fprintf(stderr, "[trailer] cannot read edit file: %s\n", options.edit_path.c_str());
    }

    auto draw_current_frame = [&](const Scene& scene) {
        if (options.dump_atlas) {
            renderer.draw_atlas_debug(host.snapshot(), scene, world);
        } else if (options.dump_map) {
            renderer.draw_map_debug(host.snapshot(), scene, world);
        } else {
            renderer.set_async_builds(false);
            renderer.draw(host.snapshot(), scene, world, render_options, host.framebuffer());
        }
        glFinish();
    };
    auto render_capture = [&](const Scene& scene, const std::string& path) {
        draw_current_frame(scene);
        renderer.capture(path);
    };

    Scene scene;
    WalkSteer steer;
    TitleWait title_wait;
    float input_yaw = 0.0f;
    std::uint32_t input_dpad = 0;
    BenchLog bench(replay != nullptr);
    // A replay plays from its checkpoint to --to (or edit.out_frame / session end);
    // frames before clip_in emulate without writing video so edits start cleanly at In.
    const std::uint64_t clip_in =
        !replay ? 0u
                : (options.replay_from >= 0 ? static_cast<std::uint64_t>(options.replay_from)
                                            : (has_edit && edit.in_frame >= 0
                                                   ? static_cast<std::uint64_t>(edit.in_frame)
                                                   : replay->start_frame()));
    const std::uint64_t replay_end =
        !replay ? 0u
                : (options.replay_to >= 0
                       ? static_cast<std::uint64_t>(options.replay_to) + 1
                       : (has_edit && edit.out_frame >= 0
                              ? std::min(replay->end_frame(), static_cast<std::uint64_t>(edit.out_frame) + 1)
                              : replay->end_frame()));
    const std::uint64_t clip_out = replay_end > 0 ? replay_end - 1 : 0;
    const int frames = replay ? static_cast<int>(replay_end > replay->start_frame() ? replay_end - replay->start_frame() : 0)
                              : options.capture_frames;

    VideoPipe video;
    std::vector<std::uint8_t> video_rgb;
    if (!options.video_path.empty()) {
        std::string verr;
        if (!video.open(options.video_path, renderer.width(), renderer.height(), &verr)) {
            std::fprintf(stderr, "[video] %s\n", verr.c_str());
            return;
        }
    }

    if (replay && options.replay_resteer) {
        host.capture_snapshot();
        scene = decode_frame(host);
        world.update(scene);
        resteer_with(*replay, steer, scene);
    }
    // A replay draws with the camera the player had, unless edit.ini or CLI flags override it.
    const RenderOptions flags_view = render_options;
    auto apply_replay_view = [&](std::uint64_t shown_frame) {
        const bool have_v = replay && replay->has_view();
        const ViewRecord v = have_v ? replay->view() : ViewRecord{};
        if (has_edit) {
            evaluate_trailer_edit(edit, shown_frame, v, have_v, &render_options);
            if (options.follow_camera) render_options.follow_player = true;
            if (options.voxel_set) render_options.voxel = flags_view.voxel;
            if (options.yaw_set) render_options.camera.yaw_deg = flags_view.camera.yaw_deg;
            if (options.pitch_set) render_options.camera.pitch_deg = flags_view.camera.pitch_deg;
            if (options.distance_set) render_options.camera.distance = flags_view.camera.distance;
            if (options.time_of_day >= 0.0f) render_options.time_of_day = options.time_of_day;
            if (options.hero_cid > 0) render_options.hero_cid = options.hero_cid;
            if (options.hide_hud) render_options.hide_hud = true;
        } else if (have_v) {
            render_options.auto_camera = false;
            render_options.follow_player = options.follow_camera || v.follow;
            render_options.voxel = options.voxel_set ? flags_view.voxel : v.voxel;
            render_options.camera.yaw_deg = options.yaw_set ? flags_view.camera.yaw_deg : v.yaw;
            render_options.camera.pitch_deg = options.pitch_set ? flags_view.camera.pitch_deg : v.pitch;
            render_options.camera.distance = options.distance_set ? flags_view.camera.distance : v.distance;
            render_options.time_of_day = options.time_of_day >= 0.0f ? options.time_of_day : v.hour;
            render_options.hero_cid = options.hero_cid;
            render_options.hide_hud = options.hide_hud;
        }
        if (options.time_sweep_start >= 0.0f && options.time_sweep_end >= 0.0f) {
            const float t = clip_out > clip_in
                ? std::clamp(static_cast<float>(shown_frame >= clip_in ? shown_frame - clip_in : 0u) /
                                 static_cast<float>(clip_out - clip_in),
                             0.0f, 1.0f)
                : 0.0f;
            float span = options.time_sweep_end - options.time_sweep_start;
            if (span < -12.0f) span += 24.0f;
            float h = std::fmod(options.time_sweep_start + span * t, 24.0f);
            if (h < 0.0f) h += 24.0f;
            render_options.time_of_day = h;
        }
    };
    const std::uint64_t video_total = clip_out >= clip_in ? (clip_out - clip_in + 1) : 0;
    for (int frame = 0; frame < frames; ++frame) {
        if (replay) {
            const auto e0 = std::chrono::steady_clock::now();
            const ReplayPlayer::Step step = replay->step(host);
            if (step == ReplayPlayer::Step::End) break;
            if (step == ReplayPlayer::Step::Error) {
                std::fprintf(stderr, "[replay] %s\n", replay->error().c_str());
                break;
            }
            scene = decode_frame(host);
            const auto e1 = std::chrono::steady_clock::now();
            world.update(scene, renderer.map_ahead(scene.memory));
            const auto e2 = std::chrono::steady_clock::now();
            resteer_after(*replay, steer, host, scene, world);
            const std::uint64_t shown_u64 = replay->frame();
            apply_replay_view(shown_u64);
            const int shown = static_cast<int>(shown_u64);
            if (options.trace) trace_frame(shown, scene, host.snapshot(), world, black_permil(host.framebuffer()));
            if (options.bench_from >= 0 && shown >= options.bench_from) {
                bench.stepped(std::chrono::duration<double, std::milli>(e1 - e0).count(),
                              std::chrono::duration<double, std::milli>(e2 - e1).count());
                bench.draw(renderer, host, scene, world, render_options, shown);
            }
            if (step == ReplayPlayer::Step::Diverged) {
                const std::string dir = options.replay_dir + "/divergence-" + std::to_string(shown);
                replay->write_divergence(host, dir);
                std::printf("[replay] DIVERGED at frame %d: the capture shows that frame; machine -> %s\n", shown,
                            dir.c_str());
                break;
            }
            if (video.active() && shown_u64 >= clip_in && shown_u64 <= clip_out) {
                draw_current_frame(scene);
                int rw = 0, rh = 0;
                if (renderer.read_pixels_rgb(&video_rgb, &rw, &rh)) {
                    video.write_frame(video_rgb.data(), video_rgb.size());
                }
                if (video.frames_written() % 60 == 0 || shown_u64 == clip_out) {
                    std::printf("[video] %llu/%llu frames -> %s\n",
                                static_cast<unsigned long long>(video.frames_written()),
                                static_cast<unsigned long long>(video_total),
                                options.video_path.c_str());
                    std::fflush(stdout);
                }
            }
            if (!options.capture_path.empty() && options.sequence_step > 0 && shown >= options.sequence_from &&
                (shown - options.sequence_from) % options.sequence_step == 0 && frame + 1 < frames) {
                char suffix[32];
                std::snprintf(suffix, sizeof(suffix), "_%05d.ppm", shown);
                render_capture(scene, with_suffix(options.capture_path, suffix));
            }
            continue;
        }
        std::uint32_t keys = 0;
        for (const auto& press : presses) {
            if (frame >= press.first && frame < press.first + options.press_hold) {
                keys |= press.second;
            }
        }
        keys |= title_wait.keys(host.snapshot(), static_cast<std::uint64_t>(frame));
        // As in the window: a held direction keeps the yaw it was pressed at
        // while the auto camera turns (AppLoop.cpp).
        const std::uint32_t screen_dpad = keys & (kKeyUp | kKeyDown | kKeyLeft | kKeyRight);
        if (screen_dpad != input_dpad || !render_options.auto_camera) {
            input_yaw = render_options.camera.yaw_deg;
        }
        input_dpad = screen_dpad;
        MoveIntent intent;
        if (camera_relative(scene, voxel_enabled)) {
            intent = camera_relative_intent(keys, input_yaw, kDpad);
        }
        MoveIntent aim;
        if (camera_relative(scene, voxel_enabled)) {
            if (options.aim_deg > -1000.0f) aim = {true, std::cos(options.aim_deg * 0.0174532925f), std::sin(options.aim_deg * 0.0174532925f)};
            else if (first_person(render_options.camera.distance)) aim = view_direction(render_options.camera.yaw_deg);
        }
        const MoveIntent& look = aim.active ? aim : intent;
        render_options.move_x = look.active ? look.x : 0.0f;
        render_options.move_y = look.active ? look.y : 0.0f;
        render_options.aims = aim.active;
        if (recorder) {
            const CameraSettings& c = render_options.camera;
            const float hour = render_options.time_of_day >= 0.0f ? render_options.time_of_day : current_local_hour();
            recorder->view({c.yaw_deg, c.pitch_deg, c.distance, hour, voxel_enabled, render_options.follow_player});
            recorder->intent({keys, input_yaw, camera_relative(scene, voxel_enabled), voxel_enabled});
        }
        host.set_keys(steer.keys(keys, intent, scene, aim));
        if (recorder) recorder->steering(true);
        steer.pre_step(host, scene, intent, aim);
        if (recorder) recorder->steering(false);
        const auto e0 = std::chrono::steady_clock::now();
        host.run_frame();
        host.capture_snapshot();
        scene = decode_frame(host);
        const auto e1 = std::chrono::steady_clock::now();
        world.update(scene, renderer.map_ahead(scene.memory));
        if (recorder) recorder->steering(true);
        steer.post_step(host, scene, world, camera_relative(scene, voxel_enabled));
        if (recorder) recorder->steering(false);
        if (options.bench_from >= 0 && frame >= options.bench_from) {
            const auto e2 = std::chrono::steady_clock::now();
            bench.stepped(std::chrono::duration<double, std::milli>(e1 - e0).count(),
                          std::chrono::duration<double, std::milli>(e2 - e1).count());
        }
        if (options.trace) trace_frame(frame, scene, host.snapshot(), world,
                                     black_permil(host.framebuffer()));
        if (options.bench_from >= 0 && frame >= options.bench_from) {
            bench.draw(renderer, host, scene, world, render_options, frame);
            if (render_options.auto_camera && voxel_enabled && scene.field) {
                render_options.camera.yaw_deg = renderer.active_camera().yaw_deg;
            }
        }
        if (video.active()) {
            draw_current_frame(scene);
            int rw = 0, rh = 0;
            if (renderer.read_pixels_rgb(&video_rgb, &rw, &rh)) {
                video.write_frame(video_rgb.data(), video_rgb.size());
            }
        }
        if (!options.capture_path.empty() && options.sequence_step > 0 && frame >= options.sequence_from &&
            (frame - options.sequence_from) % options.sequence_step == 0 &&
            frame + 1 < options.capture_frames) {
            char suffix[32];
            std::snprintf(suffix, sizeof(suffix), "_%05d.ppm", frame);
            render_capture(scene, with_suffix(options.capture_path, suffix));
        }
    }
    bench.report(renderer.terrain_vertices());
    if (options.scene_dump) dump_scene(scene, world);
    if (video.active()) {
        std::string verr;
        const std::uint64_t written = video.frames_written();
        if (!video.close(&verr)) {
            std::fprintf(stderr, "[video] export failed: %s\n", verr.c_str());
        } else {
            std::printf("[video] wrote %llu frames -> %s (%dx%d)\n",
                        static_cast<unsigned long long>(written), options.video_path.c_str(),
                        renderer.width(), renderer.height());
        }
    }
    if (!options.capture_path.empty()) render_capture(scene, options.capture_path);
    if (!options.snapshot_dir.empty()) {
        renderer.draw(host.snapshot(), scene, world, render_options, host.framebuffer());
        std::filesystem::create_directories(fs_path(options.snapshot_dir));
        renderer.capture(options.snapshot_dir + "/view.png");
        const ViewState view{voxel_enabled, free_look, render_options.follow_player,
                             render_options.camera.yaw_deg, render_options.camera.pitch_deg,
                             render_options.camera.distance, render_options.auto_camera,
                             render_options.time_of_day >= 0.0f ? render_options.time_of_day : current_local_hour()};
        write_snapshot(options.snapshot_dir, host, world, renderer, scene, view,
                       save_path, static_cast<std::uint64_t>(options.capture_frames));
        std::printf("[app] snapshot -> %s\n", options.snapshot_dir.c_str());
    }
    if (!options.dump_assets_path.empty()) {
        renderer.dump_assets(options.dump_assets_path, world);
        std::printf("[app] assets on screen -> %s\n", options.dump_assets_path.c_str());
    }
    if (!options.heights_path.empty()) renderer.dump_heights(options.heights_path);
    if (!options.capture_path.empty()) {
        std::printf("[app] captured %s at %sframe %d (drawable %dx%d, terrain rebuild %.2f ms)\n",
                    options.capture_path.c_str(), replay ? "replay " : "",
                    replay ? static_cast<int>(replay->frame()) : options.capture_frames,
                    renderer.width(), renderer.height(), renderer.last_rebuild_ms());
    }
}

}  // namespace log2v
