// Declarations shared inside src/app/ (App, AppBundle, AppCapture, AreaWarp, PlayLoop).
#pragma once

#include <cstdint>
#include <cstdio>
#include <string>
#include <utility>
#include <vector>

#include "app/App.h"

namespace log2v {

class MgbaHost;
class Renderer;
class ReplayPlayer;
class ReplayRecorder;
class WorldMap;
struct FrameSnapshot;
struct RenderOptions;
struct Scene;

// The presentation state saved in a snapshot and restored with --resume.
struct ViewState {
    bool voxel = true;
    bool free_look = false;
    bool follow = false;
    float yaw = 0.0f;
    float pitch = 45.0f;
    float distance = 200.0f;
    bool auto_camera = false;
    float hour = -1.0f;  // outdoor solar hour in force [0, 24); < 0: not recorded
    int region = -1, sub = -1;  // the area it was saved in
};
bool save_view(const std::string& path, const ViewState& view, const std::string& extra);
bool load_view(const std::string& path, ViewState* view);

std::string with_suffix(const std::string& path, const char* suffix);
int black_permil(const std::uint32_t* xbgr);
Scene decode_frame(const MgbaHost& host);
void dump_scene(const Scene& scene, const WorldMap& world, std::FILE* out = stdout);
bool write_snapshot(const std::string& dir, MgbaHost& host, const WorldMap& world,
                    const Renderer& renderer, const Scene& scene, const ViewState& view,
                    const std::string& save_path, std::uint64_t frame);
bool resume_from(const std::string& dir, MgbaHost& host, WorldMap& world, Renderer& renderer,
                 bool fresh_heights, ViewState* view);
void run_headless_capture(const AppOptions& options, MgbaHost& host, WorldMap& world,
                          Renderer& renderer, RenderOptions& render_options,
                          const std::string& save_path, bool voxel_enabled, bool free_look,
                          const std::vector<std::pair<int, std::uint32_t>>& presses,
                          ReplayPlayer* replay = nullptr, ReplayRecorder* recorder = nullptr);

}  // namespace log2v
