// What the steps of one voxel frame hand each other.
#pragma once

#include <vector>

#include "core/StageClock.h"
#include "render/DialogueBox.h"
#include "render/Renderer.h"

namespace log2v {

struct Renderer::VoxelFrame {
    const FrameSnapshot& snapshot;
    const Scene& scene;
    const WorldMap& world;
    const RenderOptions& options;

    StageClock stages{"frame"};
    ResolvedPalette pal{};
    bool mask_fade = false;  // a dark fade over a seam is not shown
    std::vector<ActorDraw> actors{};
    std::vector<UiDraw> ui{};
    DialogueLayout dialogue{};
    DialogueShakeOutput dialogue_shake{};
    ActorDraw* player = nullptr;  // one of `actors`

    std::uint32_t since = 0;  // frames since the last one drawn
    bool handoff = false;     // over a stitched seam
    float screen_cx = 0.0f, screen_cy = 0.0f, screen_lift = 0.0f;  // the middle of the game's view, art px and levels
    ParallaxVista vista{};
    bool outdoors = false;

    // Render space is world px less this.
    float origin_x = 0.0f, origin_z = 0.0f;
    Vec3 focus{};
    CameraSettings cam_settings{};
    Camera camera{};
    WeatherOverlay weather{};

    DayLighting day{};
    float fog_near = 0.0f, fog_far = 0.0f;
    float fog_color[3]{};
    float glow_time = 0.0f, window_glow = 0.0f;
    PointLightSet point_lights{};
    ActorBatches batches{};
    Mat4 shadow_matrix = Mat4::identity();
    float shadow = 0.0f;  // strength
    bool actors_casting = false;

    // What is this near the lens dithers away, above near_min_y.
    float near_lo = 0.0f, near_hi = 0.0f, near_min_y = 0.0f;
    Reveal reveal{};
    bool near_lens(const Vec3& bmin, const Vec3& bmax) const {
        const float cx = std::clamp(camera.eye.x, bmin.x, bmax.x) - camera.eye.x;
        const float cy = std::clamp(camera.eye.y, bmin.y, bmax.y) - camera.eye.y;
        const float cz = std::clamp(camera.eye.z, bmin.z, bmax.z) - camera.eye.z;
        return cx * cx + cy * cy + cz * cz < near_hi * near_hi;
    }

    struct VisProp {
        const PropDraw* p;
        const PropGpu* gpu;
        Vec3 off;
        bool near_dither = false;
        const GpuMesh* mesh = nullptr;
    };
    struct VisCliff {
        const CliffGpuBucket* cb;
        Vec3 off{};
        unsigned palette_tex = 0;
        bool near_dither = false;
        const ActiveNeighbor* owner = nullptr;  // a clipped neighbour's
    };
    std::vector<VisProp> opaque_props{}, dither_props{};
    std::vector<VisCliff> opaque_cliffs{}, dither_cliffs{};
};

}  // namespace log2v
