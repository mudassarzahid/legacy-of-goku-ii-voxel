// OpenGL presentation: faithful 2D fallback, voxel terrain, billboards and the
// HUD overlay. Owns every GL object; the rest of the tree stays GL-free.
#pragma once

#include <array>
#include <atomic>
#include <bitset>
#include <cstdint>
#include <memory>
#include <optional>
#include <unordered_set>
#include <deque>
#include <functional>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "gba/Decode.h"
#include "gba/FieldAreas.h"
#include "gba/GroundTiles.h"
#include "gba/FieldPalette.h"
#include "gba/FrameSnapshot.h"
#include "gba/GameMenu.h"
#include "render/AreaView.h"
#include "render/Atlas.h"
#include "render/AutoCamera.h"
#include "render/Camera.h"
#include "render/DayCycle.h"
#include "render/DialogueBox.h"
#include "render/DistantVista.h"
#include "render/EdgeFollow.h"
#include "render/EnergyPass.h"
#include "render/EnergyShow.h"
#include "render/ParallaxRelief.h"
#include "render/CommonRock.h"
#include "render/PlanAtlas.h"
#include "render/PropMesh.h"
#include "render/PropScreens.h"
#include "render/SpaceBackdrop.h"
#include "render/Mesh.h"
#include "render/Shader.h"
#include "render/WindowLamp.h"
#include "scene/WorldMap.h"
#include "voxel/HeightModel.h"
#include "voxel/Terrain.h"

namespace log2v {

struct CartridgeTiles;
struct RomMapRequest;
struct TerrainInputs;
struct TerrainOutputs;
struct TerrainAudit;
struct TerrainJob;
struct TerrainJobDeleter {
    void operator()(TerrainJob* job) const;
};

struct RenderOptions {
    bool voxel = true;
    // Centre the camera on the player's feet instead of the game's screen.
    bool follow_player = false;
    // Automatic 3D follow & occlusion-avoiding camera (toggleable via C).
    bool auto_camera = false;
    // 1-hop stitched outdoor neighbour maps (--no-stitch-maps turns them off).
    bool stitch_maps = true;
    bool manual_yaw = false;
    bool paused = false;
    // Draw a dark PRAM fade as daylight: he strides over a stitched seam.
    bool suppress_fade = false;
    // Frames the game has played so far that nobody saw: to the camera they are no time.
    std::uint32_t unseen_frames = 0;
    // The direction the D-pad walks the player in the world (x east, y south;
    // 0,0: none), at any angle once the camera turned it. Walk frames show
    // only 4 facings; the player's model turns to the move.
    float move_x = 0.0f, move_y = 0.0f;
    // He looks that way, whichever way he walks, and it is shown where a shot would go.
    bool aims = false;
    // Outdoor solar hour (< 0: real-world local clock; [0, 24): fixed hour).
    float time_of_day = -1.0f;
    // Playable hero CharacterDef ID override for the player actor (0 = recorded).
    int hero_cid = 0;
    // Suppress priority-0 HUD / dialogue overlay (clean trailer footage).
    bool hide_hud = false;
    float shift_x = 0.0f, shift_z = 0.0f;  // world px a take's edit moves the view's centre by
    CameraSettings camera;
    TerrainConfig terrain;
};

// The game recolours an actor's 2D sprite through an EWRAM effect drawer:
// red while it takes damage, white (no outline left) while it glows before
// it blows up. The 3D model takes the same tint.
enum class ActorFlash : std::uint8_t { None, Red, White };

class Renderer {
public:
    Renderer() = default;
    ~Renderer();
    Renderer(const Renderer&) = delete;
    Renderer& operator=(const Renderer&) = delete;

    bool init(std::string* error);
    void shutdown();
    void resize(int width, int height);
    // From now on draws into a picture of the current size instead of the window: a hidden window
    // has no pixels to read back on Windows and Linux.
    void draw_offscreen();
    void start_title(std::uint32_t frame);

    // Draws one frame. `framebuffer` is the emulator's XBGR8888 240x160 image.
    void draw(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world,
              const RenderOptions& options, const std::uint32_t* framebuffer);

    // The current framebuffer as .png (by extension) or .ppm.
    bool capture(const std::string& path);
    // Current framebuffer as top-down RGB24 bytes (for video pipe export).
    bool read_pixels_rgb(std::vector<std::uint8_t>* out, int* w, int* h) const;

    // Replacement assets and per-graphic rules (may be null).
    void set_build_cache(const BuildCache& cache) { build_cache_ = cache; }
    void set_assets(const AssetPack* pack) { assets_ = pack; }
    // Reads what does not depend on the asset pack, then begins to decode all maps of the
    // cartridge, on threads of its own if builds are async. Neither needs GL: the app does
    // both before it opens its window, which takes as long. The maps of a saved state's area
    // come first.
    void read_cartridge(const FrameSnapshot& snapshot);
    void prepare_cartridge(const FrameSnapshot& snapshot, int region = -1, int sub = -1);
    // Begins to build the map and the characters of a saved state, before the window too.
    void foresee_resumed(const FrameSnapshot& snapshot, const Scene& scene, const RenderOptions& options);
    const FieldAreaIndex& areas() const { return area_index_; }
    // Its threads read the cartridge and the asset pack: before either goes.
    void forget_cartridge();

    // The map in the game's work RAM, where it was read ahead and he is not on it yet, for WorldMap::update().
    const WorldMap* map_ahead(const FieldMemory& memory) const;

    // What the last voxel frame drew, for asset dumps and snapshots.
    struct SpriteRecord {
        std::uint64_t signature = 0;
        SpriteRole role = SpriteRole::Actor;
        int oam_index = 0;
        int x = 0, y = 0, w = 0, h = 0;  // screen px of the art box
        bool overridden = false;
        bool player = false;  // the game's walker (gba/FieldMemory.h)
        std::vector<std::uint8_t> rgba;
    };
    const std::vector<SpriteRecord>& last_sprites() const { return last_sprites_; }
    // Writes the tiles on screen and the current sprites as PNGs named by
    // signature, with index.tsv (what a pack entry needs to name them).
    bool dump_assets(const std::string& dir, const WorldMap& world) const;

    // Height memory (levels already shown, see HeightModel) for snapshots.
    bool save_heights(const std::string& path) const { return heights_.save_memory(path); }
    bool load_heights(const std::string& path, std::uint64_t area) {
        drop_terrain_job();
        terrain_valid_ = false;
        return heights_.load_memory(path, area);
    }
    std::string heights_grid() const { return heights_.debug_grid(); }
    // Debug: the BG tile array as a 32x32 sheet (isolates upload bugs).
    void draw_atlas_debug(const FrameSnapshot& snapshot, const Scene& scene,
                          const WorldMap& world);
    // Debug: the reconstructed world around the camera, flat, top-down.
    void draw_map_debug(const FrameSnapshot& snapshot, const Scene& scene,
                        const WorldMap& world);
    // Debug: the solved heights around the camera as a PPM (1 px per tile).
    bool dump_heights(const std::string& path) const;
    int width() const { return width_; }
    int height() const { return height_; }
    // Milliseconds spent in the last terrain rebuild (0 if none this frame).
    double last_rebuild_ms() const { return last_rebuild_ms_; }
    // Effective camera settings used in the last draw (reflects auto-camera).
    const CameraSettings& active_camera() const { return active_camera_; }
    // The farthest the last voxel frame let the camera stand from the focus
    // (edge_zoom_limit: the map's edge fill must fill the view); 0 off an
    // edge-filled field.
    float zoom_limit() const { return zoom_limit_; }
    // The way on the ground from the player to what lies at (u, v) of the window, 0..1 from the top
    // left, in the last voxel frame. False: no player, or nothing there.
    bool direction_to(float u, float v, float* dx, float* dy) const;
    // True when the current area is indoors (room or void-enclosed cave).
    bool indoors() const { return heights_.indoors(); }
    // True when the last voxel frame's GBA PRAM differed from the master field
    // palette (mid fade-out or fade-in).
    bool palette_faded() const { return last_palette_faded_; }
    // The stitched way he stands in and faces, whose exit the game takes him through; or null.
    const NeighborLink* stitched_exit(const Scene& scene) const;
    // Async (the interactive window): terrain and tree models are built on a worker and shown when
    // done, cliff chunks far from the camera a few per frame, and distant props drop to their
    // half-resolution mesh. Off (captures), every frame shows its whole scene.
    void set_async_builds(bool async) {
        tree_models_.set_async(async);
        cliff_async_ = async;
        terrain_async_ = async;
        prop_lod_ = async;
    }
    // A background build is running (it reads the asset pack: do not reload
    // the pack under it).
    bool terrain_busy() const {
        return terrain_job_ != nullptr || neighbor_job_ != nullptr || cliff_job_ != nullptr || !retired_.empty() || foreseeing() ||
               (plans_ && plans_->busy());
    }
    std::size_t terrain_vertices() const {
        return terrain_cpu_.vertices.size() + tree_models_.used_vertices();
    }

    // One ROM area solved whole from the cartridge alone (its tileset, map and
    // walk map through the ROM's field palette; no emulation), in one window
    // that holds all of it: what the area catalog (app/AreaCatalog) sorts
    // areas into groups by. Cells count over the map, world tiles.
    struct AreaSummary {
        bool valid = false;
        bool indoors = false;
        int tiles_w = 0, tiles_h = 0;
        int ground_cells = 0;     // flat ground, not outside
        int rock_cells = 0, bridge_cells = 0, water_cells = 0;
        int face_cells = 0;       // cliff faces (not stood objects)
        int pass_cells = 0;       // stairs through a ridge gap
        int slope_cells = 0;      // ground round a cliff's end
        int stood_cells = 0;      // objects, buildings, a room's walls
        int tree_cells = 0;       // part of a tree's picture
        int sunken_cells = 0;     // forest floor below the walker's plane
        int outside_cells = 0;    // the void round a room
        int levels = 0;           // distinct ground heights
        int max_lift = 0;         // tiles above the lowest ground
        int trees = 0;            // trees the height model found
        int pack_trees = 0;       // of them replaced by a pack tree model
        int forest_trees = 0;     // pack forest trees standing in canopy
        int props = 0;            // pack props matched
        int cliff_kit_columns = 0;  // columns a 3D cliff kit dresses
        bool dome = false;        // a pack dome wall
        bool light_layer = false;  // a blended layer over the walkers (light map, smoke)
        bool water_layer = false;  // a blended layer at or behind the ground (water)
        const char* backdrop = nullptr;  // the 3D background (rom_backdrop_name), null: none
        int tiles_used = 0;       // distinct BG tile slots on world layers
        double ms = 0.0;
    };
    bool summarize_rom_area(const AreaSpec& area, const std::uint8_t* palette_512, AreaSummary* out);
    // The ROM's area table (FieldAreas), nullptr when the ROM holds none.
    const std::vector<AreaSpec>* load_rom_areas(const std::uint8_t* rom, std::size_t rom_size) {
        return area_index_.init(rom, rom_size) ? &area_index_.areas() : nullptr;
    }
    // Draws an area of load_rom_areas(), solved as summarize_rom_area does
    // (RendererArea.cpp). In the oblique view a pixel of the PNG lies over the
    // same pixel of the 2D map, times the scale. Noon, no shadows, fog or
    // actors. `note` says the size, or what went wrong.
    bool render_rom_area(const AreaSpec& area, const std::uint8_t* palette_512, const AreaView& view,
                         const std::string& path, std::string* note);
    // Solves an area of load_rom_areas() as summarize_rom_area does and counts
    // where its terrain disagrees with the game's collision (voxel/TerrainAudit).
    // False when the area does not build; `indoors` says whether it is a room.
    bool audit_rom_area(const AreaSpec& area, const std::uint8_t* palette_512, TerrainAudit* out,
                        bool* indoors);
    // Every FieldMap of the ROM's area table, variants included, in table order.
    bool summarize_rom_areas(const std::uint8_t* rom, std::size_t rom_size, const std::uint8_t* palette_512,
                             std::vector<std::pair<const AreaSpec*, AreaSummary>>* out);

private:
    void draw_frame_fullscreen(const std::uint32_t* framebuffer);
    bool draw_flight(const FrameSnapshot& snapshot, const Scene& scene, const std::uint32_t* framebuffer);
    // RendererPicture.cpp: a cutscene of painted layers, its figures as models; false when it is none.
    bool draw_picture(const FrameSnapshot& snapshot, const Scene& scene, const RenderOptions& options);
    struct PropGpu;
    bool draw_picture_models(const FrameSnapshot& snapshot, const Scene& scene, const ResolvedPalette& pal);
    void draw_picture_figure(const PropGpu& gpu, float cx, float cy, const ResolvedPalette& pal);
    // RendererFrame.cpp: one voxel frame, step by step. VoxelFrame.h is what the steps hand each other.
    struct VoxelFrame;
    void draw_voxel(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const RenderOptions& options);
    void prepare_world(VoxelFrame& f);
    void place_view(VoxelFrame& f);
    AutoCameraOutput follow_player(VoxelFrame& f);
    void aim_camera(VoxelFrame& f, const AutoCameraOutput& ac_out);
    void set_light(VoxelFrame& f);
    void light_windows(VoxelFrame& f);
    void prepare_actors(VoxelFrame& f);
    // RendererPasses.cpp
    void draw_backdrop(VoxelFrame& f);
    void draw_ground(VoxelFrame& f);
    void draw_neighbor_ground(const VoxelFrame& f);
    void gather_props(VoxelFrame& f);
    void gather_cliffs(VoxelFrame& f);
    void bind_solid_program(const VoxelFrame& f, float shad, float shadow_bias, float depth_bias, const float pal_scale[3], const float pal_bias[3]);
    void bind_faded_program(const VoxelFrame& f, const float pal_scale[3], const float pal_bias[3], float shadow_bias);
    void draw_solid(const VoxelFrame& f);
    void draw_solid_props(const VoxelFrame& f, unsigned last_tex);
    void draw_faded(const VoxelFrame& f);
    void draw_faded_cliffs(const VoxelFrame& f);
    void draw_faded_props(const VoxelFrame& f);
    void draw_actors(const VoxelFrame& f);
    void draw_see_through(const VoxelFrame& f);
    void draw_light_layers(const VoxelFrame& f);
    void update_tiles(const FrameSnapshot& snapshot, const Scene& scene,
                      const WorldMap& world, const std::uint8_t* sig_palette = nullptr,
                      const std::uint8_t* display_palette = nullptr);
    void refresh_tile_roles(std::uint64_t pack_revision);
    void update_terrain(const WorldMap& world, const RenderOptions& options);
    // The paint of the shown map's tiles, for terrain on its walk map's plan.
    void refresh_materials(const FrameSnapshot& snapshot, const WorldMap& world, const ResolvedPalette& palette);
    void apply_terrain(const TerrainInputs& in, TerrainOutputs& out);
    void drop_terrain_job();
    void keep_terrain(const TerrainInputs& in);
    void upload_tree_models();
    void update_frame_texture(const std::uint32_t* framebuffer);
    void game_rect(int* vx, int* vy, int* vw, int* vh) const;
    struct LightUniforms {
        int light_dir = -1;
        int sun_color = -1;
        int sky_color = -1;
        int ground_color = -1;
        int window_glow = -1;
        int shadow_bias = -1;
        int point_count = -1;
        int point_pos = -1;
        int point_dir = -1;
        int glow_time = -1;
        int world_origin = -1;
        int win_count = -1;
        int win_src = -1;
        int blazes = -1;
        int blaze_a = -1;
        int blaze_b = -1;
        int blaze_colour = -1;
    };
    struct PointLightSet {
        static constexpr int kMax = 12;
        int count = 0;
        float pos[kMax * 4]{};  // xyz = render-space pos, w = radius
        float dir[kMax * 4]{};  // xyz = outward window normal, w = intensity
        float glass_glow = 0.0f;  // night emission of stood buildings' glass panes
        float glow_time = 0.0f;   // seconds the window lamps (WindowLamp.h) run on
        float origin_x = 0.0f, origin_z = 0.0f;  // render space -> world px
        // The energy attacks' lights (EnergyLight): lines in render space.
        static constexpr int kBlazes = 8;
        int blazes = 0;
        float blaze_a[kBlazes * 4]{};  // w = reach
        float blaze_b[kBlazes * 4]{};
        float blaze_colour[kBlazes * 3]{};
    };
    // A prop's own windows for its panes: render-space source xyz, w = lamp
    // level. The shader lights each pane with the nearest one's lamp.
    struct PropWindowSet {
        static constexpr int kMax = 16;
        int count = 0;
        float src[kMax * 4]{};
    };
    static LightUniforms query_light_uniforms(const ShaderProgram& shader);
    static void upload_light_uniforms(const LightUniforms& u, const DayLighting& day,
                                      const PointLightSet& points, float shadow_bias);
    void bind_terrain_shader(const Mat4& view_proj, const Vec3& camera, float fog_near,
                             float fog_far, const float fog_color[3],
                             const DayLighting* day = nullptr,
                             const PointLightSet* points = nullptr,
                             const float* pal_scale = nullptr,
                             const float* pal_bias = nullptr);
    void draw_sky(const Camera& camera, const DayLighting& day, const float pal_scale[3],
                  const float pal_bias[3]);
    // `at`: where the map the vista belongs to begins, `of` names it.
    void draw_distant_vista(const ParallaxVista& vista, std::uint64_t of, const Vec3& at, const HeightModel& heights, std::uint64_t area,
                            float origin_x, float origin_z, const Camera& camera, const DayLighting& day,
                            const float pal_scale[3], const float pal_bias[3]);
    // An overlook's land below, as the cartridge has it (RendererBelow.cpp).
    struct LandBelow {
        ParallaxLand land;
        ParallaxVista vista;  // its bounds on the overlook's walk map
    };
    const LandBelow* land_below(const AreaSpec& area, const std::uint8_t* palette_512);  // null: it is none
    // The overlook whose land one sees from a map: itself, or one it is joined to. 0: none.
    std::uint32_t overlook_from(const AreaSpec& area, const std::vector<NeighborLink>& links, const std::uint8_t* palette_512);
    void look_below(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const ResolvedPalette& pal);
    void place_below(const WorldMap& world);
    void ease_relief(std::uint32_t frames);
    void keep_relief_picture();
    void draw_parallax_relief(float origin_x, float origin_z,
                              const Vec3& focus, const Camera& camera, const DayLighting& day,
                              const float fog_color[3], const float pal_scale[3],
                              const float pal_bias[3]);
    struct ActorBatches;
    // Renders shadow casters into the sun/moon depth map; false if none cast.
    bool draw_tree_shadows(float origin_x, float origin_z, float focus_x, float focus_z,
                           const Vec3& light_dir, const ActorBatches& actors,
                           Mat4* shadow_matrix, bool* actors_casting = nullptr);
    // Every tree model shown, each with its fade in `fade_uniform` (of the
    // bound program); leaves it at 1.
    void draw_tree_models(int fade_uniform) const;

    struct VoxMeshKey {
        const VoxModel* model = nullptr;
        int scale_x100 = 100;
        int facing_deg = 0;
        std::uint64_t window_hash = 0;
        bool operator==(const VoxMeshKey& o) const {
            return model == o.model && scale_x100 == o.scale_x100 &&
                   facing_deg == o.facing_deg && window_hash == o.window_hash;
        }
    };
    struct VoxMeshKeyHash {
        std::size_t operator()(const VoxMeshKey& k) const {
            std::size_t h = reinterpret_cast<std::uintptr_t>(k.model);
            h ^= static_cast<std::size_t>(k.scale_x100) * 2654435761u;
            h ^= static_cast<std::size_t>(k.facing_deg) * 2246822519u;
            h ^= static_cast<std::size_t>(k.window_hash) * 14029467366897019727ull;
            return h;
        }
    };
    struct WindowLight {
        Vec3 pos{};
        Vec3 normal{};
        float radius = 56.0f;
        float strength = 0.7f;
        std::uint32_t seed = 0;  // window_lamp seed (stood buildings' cells)
    };
    struct PropGpu {
        GpuMesh mesh;
        GpuMesh lod_mesh;      // half resolution, for the distance (world props only)
        bool has_lod = false;
        unsigned palette_tex = 0;
        Vec3 lo{}, hi{};
        std::vector<WindowLight> window_lights;
    };
    struct PropDraw {
        VoxMeshKey key;
        float x = 0, y = 0, z = 0;  // world px of model pivot
        float fade = 1.0f;
        bool near_fade = false;     // tree canopies dither only when right against a low-pitch lens
        bool has_windows = false;   // building/house with glowing night windows
        std::vector<VoxMeshKey> anim_keys;
        int anim_ticks = 10;
        bool unlit = false;         // emissive / unlit effect prop (e.g. electric arcs)
        float ground = 0.0f;        // > 0: a flat pad, walkers stand on it at this height ...
        float ground_rx = 0.0f, ground_rz = 0.0f;  // ... over an ellipse so wide
        bool solid = false;
        bool roof = false;          // PropOverride::roof
        std::optional<PlacedScreen> screen = std::nullopt;
        PropOverride::Glow glow{};
    };
    void upload_prop_windows(const LightUniforms& u, const PropDraw& p, const Vec3& off,
                             float glow_time) const;
    // Lamp seed of a prop's window: its glass's world position (4 px cells),
    // so two copies of one house are lit differently.
    static std::uint32_t prop_window_seed(const PropDraw& p, const WindowLight& wl) {
        const Vec3 src = wl.pos - wl.normal * 7.0f;
        return window_lamp::seed_at(src.x + p.x, src.y + p.y, src.z + p.z, 4.0f);
    }
    struct ActorDraw {
        SheetRect body, shadow;
        bool baked_shadow = false;
        bool on_prop = false;     // static fixture mounted on a 3D prop (e.g. a house door)
        bool ground_pad = false;  // flat raised ground pad (e.g. Save Point)
        bool behind_overlay = false;  // under a bridge span or behind a higher-priority light layer (depth bias 0)
        bool offscreen = false;   // synthesized from EWRAM outside the GBA's 240x160 viewport
        bool player = false;      // the game's own walker object (FieldMemory::player)
        bool unseen = false;      // the view is out of his eyes
        bool fixture = false;     // bound by its picture, not by who it is: a door, a sign
        ActorFlash flash = ActorFlash::None;  // colour effect on the actor's 2D sprite
        float x = 0, y = 0, z = 0;
        float ground_y = 0;
        float seen_x = 0, seen_y = 0;  // its feet on the game's own screen
        int art_w = 0, art_h = 0, feet = 0;
        int oam_index = 0;
        float alpha = 1.0f;
        float screen_dist = 0;
        std::vector<std::uint8_t> pixels;
        int pixels_w = 0, pixels_h = 0;
        const SpriteOverride* model = nullptr;
        VoxMeshKey model_key;
        float facing_deg = 0.0f;
        float turn_deg = 0.0f;  // ModelDraw::turn_deg
        const EnergyStyle* energy = nullptr;      // SpriteOverride::energy
        const EnergyStyle* hand_style = nullptr;  // attack colour for baked hand-flash voxels
        bool on_screen = false;  // a part of a screen's picture: flat, x and y its lower left corner
    };
    // The modelled screen whose picture the sprite in this box of art px belongs to.
    const PlacedScreen* screen_behind(float left, float top, float right, float bottom) const;
    struct UiDraw {
        SheetRect rect;
        int x = 0, y = 0;
        int w = 0, h = 0;
        float scale_x = 1.0f, scale_y = 1.0f;
        int priority = 0, oam_index = 0;
        float alpha = 1.0f;
        SpriteRole role = SpriteRole::Hud;
        bool hud_bar = false;           // solid/framed HUD strip (stays screen-pinned)
        float shift_x = 0, shift_y = 0;  // from where the game draws it (place_numbers)
        std::vector<std::uint8_t> rgba;  // unfaded pixels for priority-0 UI panels
    };
    struct ModelDraw {
        VoxMeshKey key;
        float x = 0, y = 0, z = 0;
        ActorFlash flash = ActorFlash::None;
        float turn_deg = 0.0f;  // round its foot, beyond the way the mesh faces
        unsigned palette_tex = 0;  // 0: the model's own palette texture
    };
    struct GlassDraw {
        const GpuMesh* mesh;
        unsigned palette_tex;
        Vec3 at;
        float turn_deg;
    };
    void draw_glass(const Vec3& eye, std::vector<GlassDraw>* glass);
    // What stands on a map as it was last seen, a sign or a gate: on the map beside his it goes
    // on standing there, though the game has let go of it.
    struct LeftStanding {
        VoxMeshKey key;
        const SpriteOverride* model = nullptr;
        float at_x = 0, at_y = 0;           // its feet, px of the walk map
        float off_x = 0, off_y = 0, off_z = 0;  // of the model from the ground there
        float turn_deg = 0.0f;
    };
    struct ActorBatches {
        std::vector<Vertex> shadows;
        std::vector<Vertex> bodies;
        std::vector<Vertex> bodies_unlit;
        std::vector<Vertex> bodies_behind;
        std::vector<Vertex> bodies_blended;
        std::vector<ModelDraw> model_draws;
        std::vector<ModelDraw> model_draws_unlit;
        std::vector<ModelDraw> model_draws_behind;
        std::vector<ModelDraw> model_draws_ground;
    };
    struct WeatherOverlay {
        enum class Kind : std::uint8_t { None, Haze, Rain, Dust, Snow };
        Kind kind = Kind::None;
        bool hazy() const { return kind != Kind::None && kind != Kind::Snow; }  // it lies over everything
        float eva = 0.0f, evb = 1.0f;
        float base_rgb[3] = {0.0f, 0.0f, 0.0f};
        float streak_rgb[3] = {0.4f, 0.5f, 1.0f};
        int scroll_x = 0, scroll_y = 0;
    };
    void collect_actors_and_ui(const FrameSnapshot& snapshot, const Scene& scene,
                               const WorldMap& world, const ResolvedPalette& pal,
                               bool mask_fade, int hero_cid, std::vector<ActorDraw>* actors,
                               std::vector<UiDraw>* ui);
    void draw_own_body(const ActorDraw& player, const Camera& camera);
    static DialogueLayout take_dialogue(std::vector<UiDraw>* ui);
    static ActorDraw* find_player(std::vector<ActorDraw>& actors);
    void draw_actor_models(const VoxelFrame& f, const std::vector<ModelDraw>& draws, float shad, float depth_bias, float shadow_bias);
    // A beam as it was put into the world when it was fired.
    struct ShownBeam {
        const EnergyStyle* style = nullptr;
        FieldBeam::Phase phase = FieldBeam::Gathered;
        bool placed = false;
        Vec3 way;                      // it runs, on the map: another when he swings it
        Vec3 hands;                    // where it starts, world px
        float hand_y = 13.0f;          // px above ground the beam travels at
        float over_feet = 8.0f;        // px of the picture from there down to the row he stands in
        float start_x = 0, start_y = 0;  // the same on the map
        std::uint32_t tick = 0;
    };
    struct ModelTip {
        float y = 13.0f;
        float ahead = 9.0f;
        bool has_flash = false;
    };
    struct HandGlow {
        float x = 0, z = 0;
        bool player = false;
        const EnergyStyle* style = nullptr;
        float hand_y = 13.0f;
        std::uint32_t tick = 0;
    };
    struct ShotHeight {
        float x = 0, z = 0;
        float hand_y = 13.0f;
        float ground_y = 0.0f;
        std::uint32_t tick = 0;
    };
    // Whether the sprite is a part of a beam, which is drawn as a whole.
    bool note_beam_piece(const Scene& scene, const Sprite& sprite, const SpriteOverride* replacement);
    const EnergyStyle* beam_style(const FrameSnapshot& snapshot, const FieldBeam& beam, const ResolvedPalette& pal);
    ModelTip model_tip(const VoxModel& model, float scale) const;
    unsigned hand_flash_palette_tex(const VoxModel& model, const EnergyStyle::Colour& core,
                                    const EnergyStyle::Colour& glow);
    EnergyShow::Beam place_beam(const FieldBeam& b, const WorldMap& world, const std::vector<ActorDraw>& actors, ShownBeam* shown) const;
    void hold_ahead(const std::vector<ActorDraw>& actors, EnergyShow::Body* body) const;
    void show_energy(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const ResolvedPalette& pal,
                     const Vec3& eye, bool own_eyes, std::vector<ActorDraw>* actors);
    void light_energy(float origin_x, float origin_z, const Vec3& focus, float daylight, PointLightSet* lights) const;
    void update_player_turn(ActorDraw* player, const WorldMap& world, const RenderOptions& options);
    void build_actor_batches(const std::vector<ActorDraw>& actors, const Camera& camera,
                             float origin_x, float origin_z, ActorBatches* out);
    // RendererWeather.cpp
    WeatherOverlay detect_weather(const Scene& scene, const WorldMap& world);
    void keep_dust(const BgLayer& layer, const std::vector<std::uint8_t>& tiles);
    void draw_haze(const WeatherOverlay& weather, float tint, const Camera& camera, const Vec3& focus,
                   float origin_x, float origin_z);
    void draw_fall(const WeatherOverlay& weather, float tint, const Camera& camera, const Vec3& focus,
                   float origin_x, float origin_z, float fog_near, float fog_far);
    void draw_filler_terrain(const Vec3& focus, float origin_x, float origin_z);
    // The farthest camera distance (below wanted.distance) from which no
    // ground the view shows before its fog closes lies past the edge fill
    // and the stitched neighbour maps; the farthest zoom where none holds.
    float edge_zoom_limit(const WorldMap& world, const Vec3& focus, float aspect,
                          const CameraSettings& wanted, float origin_x, float origin_z,
                          const WeatherOverlay& weather, int mesh_radius) const;
    // Spill lights at the glass panes on stood-building walls of the terrain
    // mesh (render space), rebuilt after each terrain upload.
    const std::vector<WindowLight>& terrain_window_lights();
    void draw_weather(const WeatherOverlay& weather, const DayLighting& day, const Camera& camera,
                      const Vec3& focus, float origin_x, float origin_z, float fog_near,
                      float fog_far);
    void place_numbers(const std::vector<ActorDraw>& actors, const WorldMap& world, const Camera& camera,
                       float origin_x, float origin_z, std::vector<UiDraw>* ui) const;
    void draw_hud_overlay(const std::vector<UiDraw>& ui);
    void draw_dialogue_overlay(const DialogueLayout& dialogue, const DialogueShakeOutput& shake,
                               const float pal_scale[3], const float pal_bias[3]);
    struct CliffGpuBucket {
        std::unique_ptr<GpuMesh> mesh;
        float fade = 1.0f;
        Vec3 lo{}, hi{};
        bool has_bounds = false;
    };
    // The cliff kit's mesh of one world chunk (kCliffChunk tiles square), in
    // world px, kept while its inputs (cliff_region_hash) stay the same.
    struct CliffChunk {
        std::uint64_t hash = 0;
        std::vector<CliffGpuBucket> buckets;
        Vec3 lo{}, hi{};
        bool has_bounds = false;
        std::uint64_t used = 0;  // the last update that drew it
        bool built = false;
    };
    struct CliffPending {
        std::uint64_t key = 0, hash = 0;
        CliffRegion region;
        int distance = 0;  // tiles from the camera focus
    };
    void update_cliff_chunks(std::shared_ptr<const CliffField> field, std::vector<CliffKit>&& kits,
                             std::uint64_t kit_revision, int focus_x, int focus_z,
                             std::uint32_t standin_fmap = 0, Vec3 standin_shift = {});
    // The chunks a field is meshed in, with how far each lies from the focus.
    static std::vector<CliffPending> cliff_regions(const CliffField& field, std::uint64_t kit_revision, int focus_x, int focus_z);
    // One of them on any thread, packed for upload_cliff_chunk().
    static void build_cliff_chunk(const CliffField& field, const std::vector<CliffKit>& kits, std::uint64_t kit_revision,
                                  const CliffRegion& region, CliffBuildOutput* out);
    void build_cliff_batch(const std::vector<CliffPending>& items);
    void upload_cliff_chunk(const CliffPending& p, const CliffBuildOutput& out);
    void launch_cliff_job();
    // Builds pending chunks, nearest first, for up to `budget_ms` (all when
    // negative); true when any was built.
    bool pump_cliff_chunks(double budget_ms);
    void collect_cliff_draws();
    void clear_cliff_chunks();
    void drop_cliff_job();
    void clear_prop_meshes();

    struct TreeGpu {
        std::unique_ptr<GpuMesh> mesh;
        Vec3 lo{}, hi{};
        bool has_bounds = false;
    };

    // Cached ROM-loaded 1-hop neighbor area for seamless cross-map rendering.
    struct NeighborScene {
        std::uint32_t fmap_addr = 0;
        std::uint64_t pack_rev = 0;
        std::uint64_t used = 0;
        std::uint64_t serial = 0;  // of this build of it
        // The edges (bit per NeighborLink::dir) padded solid toward a map
        // drawn against them; the others dither out into the void.
        unsigned seam_edges = 0;
        std::uint8_t bg_mask = 0xFFu;
        bool valid = false;
        bool indoors = false;
        ParallaxVista vista;  // standalone whole-map previews: what it shows, of which map, and where that begins
        std::uint32_t vista_of = 0;
        Vec3 vista_at{};
        int map_w = 0, map_h = 0;
        int origin_x = 0, origin_z = 0;
        float base_y = 0.0f;
        float light_eva = 0.5f, light_evb = 1.0f;
        WorldMap world;
        HeightModel heights;
        TileArray tiles;
        std::array<std::uint8_t, 512> palette{};
        std::vector<AreaTileAnim> tile_anims;
        std::vector<std::uint32_t> anim_frame;
        GpuMesh terrain_mesh;
        GpuMesh shadow_mesh;  // TerrainMesh::shadow_casters
        GpuMesh light_mesh;
        bool has_light = false;
        TreeModels tree_models;
        std::unordered_map<std::uint64_t, TreeGpu> tree_meshes;
        std::vector<CliffGpuBucket> cliff_buckets;
        unsigned cliff_palette_tex = 0;
        std::vector<PropDraw> prop_draws;
        Vec3 lo{}, hi{};  // world px bounding box in neighbor's local world coords
    };
    struct ActiveNeighbor {
        NeighborLink link;
        const NeighborScene* scene = nullptr;
        // Translation from neighbor world px to active area world px.
        Vec3 world_shift{};
        // Cached seam vertical delta (active_y - neighbor_y, world px).
        float seam_dy = 0.0f;
        // A map beyond the one walked in from (WorldMap::beyond_maps): its
        // link is that map's, not the active area's.
        bool beyond = false;
        // World px x range and art-row range the map keeps when it shares its
        // edge with another (NeighborLink::clip_lo/hi).
        bool clipped = false;
        std::array<float, 4> clip{};
        bool keeps(float x, float y, float z) const {
            const float row = z - scene->heights.depth_shift_px(y);
            return !clipped || (x >= clip[0] && x < clip[1] && row >= clip[2] && row < clip[3]);
        }
    };
    // Terrain on its walk map's plan can stand before the player, as a real
    // cliff would. A hole opens in it round him then (terrain.frag, mesh.frag).
    struct Reveal {
        Vec3 center{};         // his middle, render space
        float radius = 0.0f;   // px; 0: nothing hides him
        float floor_y = 0.0f;  // what is no higher than this stays
        // Whether a box lies in the way between him and the eye.
        bool cuts(const Vec3& eye, const Vec3& lo, const Vec3& hi) const;
    };
    struct RevealUniforms {
        int hole = -1;   // uReveal
        int floor = -1;  // uRevealFloor
        void set(const Reveal& r) const;
    };
    void go_near(const ActorDraw& player, float near, float origin_x, float origin_z, Vec3* focus, CameraSettings* camera);
    float room_behind_ = 0.0f;  // how far off him the near camera stands now, eased
    struct Seen {
        bool valid = false;
        Camera camera;
        Vec3 feet{};  // the player's, render space
    } seen_;
    Reveal update_reveal(const ActorDraw* player, const Vec3& eye, float origin_x, float origin_z);
    bool terrain_hides(const Vec3& point, const Vec3& eye) const;  // world px
    float reveal_open_ = 0.0f;  // 0..1, eased
    std::unordered_map<std::uint32_t, std::vector<LeftStanding>> standing_;  // by the map's FMAP record
    std::uint64_t neighbors_cast_ = 0;  // of the maps in the shadow map, and where they lie
    struct ClipUniforms {
        int box = -1;   // uClip
        int lean = -1;  // uClipLean
    };
    // Sets the clip of `an` (none: nullptr) on a program's uniforms and the GL
    // clip distances it writes.
    static void bind_neighbor_clip(const ClipUniforms& loc, const ActiveNeighbor* an, float origin_x, float origin_z);
    void gather_props(VoxelFrame& f, const std::vector<PropDraw>& list, const Vec3& extra_shift, const ActiveNeighbor* owner);
    void gather_cliff(VoxelFrame& f, const CliffGpuBucket* cb, const Vec3& off, unsigned pal_tex, const ActiveNeighbor* owner);
    static void set_neighbor_clip(ActiveNeighbor* an);
    // Fast pre-terrain metadata pass: identifies the current area, computes
    // camera handoff from the previously active neighbour, and populates
    // `stitched_rects_` without building any neighbour meshes.
    // An outdoor map with nothing painted far below: past its last ground lie only clouds.
    bool ends_in_clouds(const WorldMap& world) const;
    void prepare_neighbor_links(const FrameSnapshot& snapshot, const Scene& scene,
                                const WorldMap& world, const RenderOptions& options);
    void update_neighbors(const FrameSnapshot& snapshot, const Scene& scene,
                          const WorldMap& world, const ResolvedPalette& pal,
                          const RenderOptions& options, bool defer_builds = false);
    void update_neighbor_animations(const FrameSnapshot& snapshot);
    // The current area changed to `cur`: its links replace the last area's,
    // and a crossing from a map that linked to it hands the camera over.
    void note_standing(const std::vector<ActorDraw>& actors, const WorldMap& world);
    // Where feet at that place of the picture stand. Past the edge of the map, on his way over a
    // stitched seam, that is on the ground of the map beside it, or on this one's last while that
    // one is still being built.
    StandPoint stand_on_land(const WorldMap& world, float fx, float fy) const;
    // A pad so high is a deck: the picture shows what stands on it as many px further up, and who
    // walks there is moved back by that. How high it is at a point of the picture, 0 off it.
    static constexpr float kDeck = 48.0f;
    float deck_at(float x, float y) const;
    void draw_left_standing(float origin_x, float origin_z, ActorBatches* out);
    void enter_neighbor_area(const AreaSpec& cur, const WorldMap& world,
                             const std::vector<ActiveNeighbor>& previous);
    // Cliff rises measured on already-cached stitched neighbours along the
    // active area's seams, in the active area's world-tile coordinates.
    // How far (world px) the game's scroll centre would move on if the game's
    // camera did not stop at a stitched map edge.
    // Whether he walks near a stitched way out.
    bool near_stitched_exit(const Scene& scene) const;
    void stitched_follow_shift(const Scene& scene, bool crossed, int frames, float* dx, float* dy);
    static bool read_rom_scene(const RomMapRequest& request, const std::vector<std::array<int, 4>>& seam_rects,
                               int focus_tx, int focus_ty, bool whole_map, FieldAreaIndex& index,
                               NeighborScene* out, TerrainInputs* in);
    RomMapRequest rom_request(const AreaSpec& area, const std::uint8_t* palette_512, const TerrainConfig& cfg,
                              const WorldMap::RomView& view);
    // An index of its own for a worker, and those not in use.
    std::unique_ptr<FieldAreaIndex> take_index();
    std::vector<std::unique_ptr<FieldAreaIndex>> spare_indexes_;
    void finish_neighbor_scene(const AreaSpec& area, const TerrainInputs& in, const TerrainOutputs& terr_out,
                               const std::vector<CliffBuildOutput>& cliff_chunks,
                               bool cliffs_packed, NeighborScene* out);
    // An area's whole map solved and meshed on the CPU, relief nowhere: what
    // the catalog and the audit read.
    bool solve_rom_area(const AreaSpec& area, const std::uint8_t* palette_512, NeighborScene* scene,
                        TerrainInputs* in, TerrainOutputs* out);
    void build_neighbor_scene(const AreaSpec& area, const std::vector<std::array<int, 4>>& seam_rects,
                              int focus_tx, int focus_ty, const std::uint8_t* palette_512,
                              const TerrainConfig& cfg, NeighborScene* out, bool whole_map = false,
                              std::uint8_t bg_mask = 0xFFu);
    bool start_neighbor_build(const AreaSpec& area, const std::vector<std::array<int, 4>>& seam_rects,
                              int focus_tx, int focus_ty, unsigned seam_edges,
                              const std::uint8_t* palette_512, const TerrainConfig& cfg,
                              std::uint8_t bg_mask = 0xFFu);
    bool pump_neighbor_build();
    void drop_neighbor_job();
    void clear_neighbors();
    struct NeighborJob;
    struct NeighborJobDeleter {
        void operator()(NeighborJob* job) const;
    };
    struct CliffJob;
    struct CliffJobDeleter {
        void operator()(CliffJob* job) const;
    };
    struct VoxBuildRequest {
        const VoxModel* model = nullptr;
        float scale = 1.0f;
        float facing_deg = 0.0f;
        const std::bitset<256>* window_colors = nullptr;
    };
    // Half-resolution meshes for distant world props (the window only:
    // captures never draw them), built on a worker after the full meshes so
    // entering an area does not wait for them.
    static VoxMeshKey vox_mesh_key(const VoxBuildRequest& request);
    static std::vector<VoxBuildRequest> prop_requests(const TerrainOutputs& out);
    // The map he is about to enter (RendererForesight.cpp), and what it holds for apply_terrain().
    static constexpr std::size_t kForesights = 3;
    struct Foresight;
    struct ForesightDeleter {
        void operator()(Foresight* f) const;
    };
    void foresee(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const RenderOptions& options);
    bool begin_foresight(const AreaSpec& next, std::uint32_t came_from, int x, int y, const WalkMap* walk,
                         const FrameSnapshot& snapshot, const RenderOptions& options);
    const AreaSpec* exit_ahead(const AreaSpec& on, const FieldMemory& memory, int* at_x, int* at_y) const;
    Foresight* foreseen(std::uint32_t map) const;
    bool foreseen_tiles(std::uint32_t map, const std::function<bool(const CartridgeTiles&)>& fit,
                        std::shared_ptr<const CartridgeTiles>* tiles, std::shared_ptr<const TileMaterials>* materials) const;
    std::vector<NeighborLink> links_of(const AreaSpec& area, std::uint32_t came_from) const;
    bool enter_foreseen(const WorldMap& world, const TerrainInputs& in, std::uint64_t content);
    // The last map read ahead, once it is all built.
    struct Ahead {
        const WorldMap* world;
        const std::vector<NeighborLink>* links;
    };
    std::optional<Ahead> prepared_ahead() const;
    void forget_foresight();
    bool foreseeing() const;  // a worker is at it
    std::vector<std::unique_ptr<Foresight, ForesightDeleter>> foresights_;  // the last wanted at the end
    std::unordered_map<std::uint64_t, CliffBuildOutput> prepared_cliffs_;   // by cliff_region_hash
    // Meshes baked by a worker, all that `out` places and `known` does not hold.
    using PreparedProps = std::unordered_map<VoxMeshKey, PropMesh, VoxMeshKeyHash>;
    static PreparedProps bake_props(const TerrainOutputs& out, const BuildCache& cache,
                                    std::unordered_set<VoxMeshKey, VoxMeshKeyHash> known, std::size_t threads);
    std::unordered_set<VoxMeshKey, VoxMeshKeyHash> uploaded_props() const;
    PreparedProps prepared_props_;
    // The walk maps he found on entering, by map and the one he came from. Kept on disk too.
    std::uint64_t walk_key(std::uint32_t map, std::uint32_t came_from);
    void remember_walk(const WorldMap& world);
    std::unordered_map<std::uint64_t, WalkMap> entry_walks_;
    std::unordered_set<std::uint32_t> rooms_;  // stitched maps that turned out to be rooms
    // What lies round a map by its parallax layer: a painted landscape, for a room (TerrainConfig::in_the_open), or clouds.
    struct Surroundings { bool landscape = false, clouds = false; };
    Surroundings look_round(const AreaSpec& area, const std::uint8_t* palette_512);
    std::unordered_map<std::uint32_t, Surroundings> surroundings_;
    // The characters on the map, meshed before they are drawn (RendererCast.cpp).
    struct Cast;
    struct CastDeleter {
        void operator()(Cast* cast) const;
    };
    void call_cast(const FieldMemory& memory);
    bool take_cast(const VoxMeshKey& key, PropMesh* mesh);
    void cast_first(std::vector<ActorFrame> frames);
    void take_in_cast();
    void dismiss_cast();
    std::unique_ptr<Cast, CastDeleter> cast_;
    std::unordered_set<std::uint16_t> cast_called_;  // by CharacterDef
    std::unordered_map<VoxMeshKey, PropMesh, VoxMeshKeyHash> cast_meshes_;
    std::deque<VoxMeshKey> cast_order_;
    std::size_t cast_bytes_ = 0;
    struct LodJob;
    struct LodJobDeleter {
        void operator()(LodJob* job) const;
    };
    void pump_prop_lods();
    unsigned ensure_palette_tex(const std::array<std::uint32_t, 256>& palette,
                                const std::bitset<256>* window_colors = nullptr);
    const PropGpu* ensure_vox_gpu(const VoxModel& model, float scale, float facing_deg,
                                  VoxMeshKey* key_out,
                                  const std::bitset<256>* window_colors = nullptr);
    void ensure_vox_gpu_batch(const std::vector<VoxBuildRequest>& reqs);

    // The pause menu (RendererMenu.cpp).
    struct Menu;
    struct MenuDeleter {
        void operator()(Menu* menu) const;
    };
    struct MenuModel {
        const PropGpu* gpu;
        Vec3 at{};
        float yaw = 0.0f, size = 1.0f;
        bool shines = false;   // by itself
        bool centred = false;  // `at` is its middle, not its foot
        unsigned palette_tex = 0;  // 0: gpu->palette_tex
        Vec3 bounce{};
        float pitch = 0.0f, roll = 0.0f;  // local climb/dive pitch and bank roll around torso
    };
    struct MenuShot {
        float x = 0, y = 0, px = 1, pitch = 0, light = 1, alpha = 1;
        float yaw = 0, dist = 340.0f;
        Vec3 target{};
        bool clear_depth = true;
    };
    struct MenuFighter {
        const PropGpu* body = nullptr;
        float cx = 0, foot_y = 0, slot_w = 48, px = 1.5f, yaw = 0, light = 1, alpha = 1;
        float stage_scale = 1.0f;
        bool chosen = false, locked = false, golden = false, aura = false;
        int fighter = 0;
    };
    bool init_menu(std::string* error);
    bool draw_menu(const FrameSnapshot& snapshot);
    void draw_aim(const FrameSnapshot& snapshot, const RenderOptions& options, float distance);
    void menu_prepare(const FrameSnapshot& snapshot, const GameMenu& m);
    void menu_headline(const GameMenu& m);
    void menu_track(float x, float y, float h, float from, float share);
    void menu_status(const GameMenu& m);
    void menu_items(const FrameSnapshot& snapshot, const GameMenu& m);
    void menu_journal(const GameMenu& m);
    void menu_options(const GameMenu& m);
    void menu_switch(const GameMenu& m);
    void menu_title(const GameMenu& m);
    void menu_fight();
    void menu_title_options(const GameMenu& m);
    void menu_file_select(const GameMenu& m);
    void menu_question(const FrameSnapshot& snapshot, const GameMenu& m);
    void menu_delete_question(const GameMenu& m);
    const PropGpu* menu_model(const std::string& file, float scale);
    const PropGpu* menu_switch_model(const GameMenu::SwitchSlot& slot, std::uint8_t anim, std::uint8_t frame, bool* golden = nullptr);
    const PropGpu* menu_item_model(const FrameSnapshot& snapshot, const MenuBook::Item& item);
    Mat4 menu_shot_proj(const MenuShot& shot, Vec3* eye_out = nullptr) const;
    void draw_menu_models(const MenuShot& shot, const std::vector<MenuModel>& models);
    void draw_menu_fighter(const MenuFighter& f);
    std::unique_ptr<Menu, MenuDeleter> menu_;

    int width_ = 960;
    int height_ = 640;

    ShaderProgram mesh_shader_;
    ShaderProgram mesh_opaque_shader_;
    ShaderProgram terrain_shader_;
    ShaderProgram screen_shader_;
    ShaderProgram shadow_shader_;
    ShaderProgram shadow_opaque_shader_;
    ShaderProgram sky_shader_;
    ShaderProgram atmosphere_shader_;
    ShaderProgram rain_shader_;
    ShaderProgram dialogue_shader_;
    TileArray tiles_;
    SpriteSheet sheet_;
    GpuMesh terrain_mesh_;
    GpuMesh terrain_shadow_mesh_;
    GpuMesh filler_mesh_;
    GpuMesh light_mesh_;
    GpuMesh actor_mesh_;
    GpuMesh shadow_mesh_;
    GpuMesh overlay_mesh_;
    GpuMesh screen_quad_;
    GpuMesh atmo_quad_;
    GpuMesh rain_mesh_;
    // One buffer per kept tree model (TreeModels key), world px: uploaded
    // when the model is built, freed when TreeModels drops it.
    std::unordered_map<std::uint64_t, TreeGpu> tree_meshes_;
    // Cached GPU meshes for asset-pack world props, trees and actor models.
    std::unordered_map<VoxMeshKey, PropGpu, VoxMeshKeyHash> prop_meshes_;
    // 256x1 palette textures by content (shared, freed with the meshes).
    std::unordered_map<std::uint64_t, unsigned> palette_textures_;
    std::vector<PropDraw> prop_draws_;
    std::unordered_map<std::uint64_t, CliffChunk> cliff_chunks_;  // by world chunk
    std::vector<std::uint64_t> cliff_window_;                    // the chunks in the window
    std::vector<CliffPending> cliff_pending_;                    // stale, far from the camera
    std::shared_ptr<const CliffField> cliff_field_;              // what they are built from
    std::vector<CliffKit> cliff_kits_;
    std::uint64_t cliff_kit_rev_ = 0;
    bool cliff_async_ = false;
    std::uint32_t cliff_standin_fmap_ = 0;                       // cached neighbour cliffs drawn while active near chunks build
    Vec3 cliff_standin_shift_{};
    std::vector<const CliffGpuBucket*> cliff_draw_;              // this frame's buckets
    std::uint64_t cliff_serial_ = 0;
    unsigned cliff_palette_tex_ = 0;
    Vec3 cliff_lo_{}, cliff_hi_{};  // world px
    bool cliff_has_bounds_ = false;
    GpuMesh dome_mesh_;
    unsigned dome_palette_tex_ = 0;
    Vec3 dome_lo_{}, dome_hi_{};    // world px
    bool dome_has_mesh_ = false;
    ShaderProgram vista_shader_;
    LightUniforms vista_light_;
    int u_vista_proj_ = -1, u_vista_origin_ = -1, u_vista_eye_ = -1;
    int u_vista_scale_ = -1, u_vista_bias_ = -1, u_vista_horizon_ = -1, u_vista_zenith_ = -1;
    struct VistaRange {
        Vec3 lo, hi;
        int end;  // exclusive index into the shared quad index buffer
    };
    struct VistaMesh {
        GpuMesh mesh;
        std::vector<VistaRange> ranges;
        std::uint64_t of = 0;  // what it was built for
        VistaKind kind = VistaKind::None;
    };
    void upload_vista(const std::vector<Vertex>& vertices, VistaMesh* to);
    void draw_vista(const VistaMesh& vista, const Vec3& origin, const Camera& camera);
    VistaMesh vista_;       // on the overlook's own walk map
    VistaMesh vista_core_;  // the rock inside the map he is on
    // Land below an outdoor field (RendererBelow.cpp): an overlook's from the cartridge, or read
    // from the layers of the frame.
    std::unordered_map<std::uint32_t, std::unique_ptr<LandBelow>> lands_below_;
    ParallaxLand own_land_;
    const ParallaxLand* land_ = &own_land_;
    std::uint32_t below_of_ = 0;  // the overlook's map, 0: the frame's own layers
    Vec3 below_at_{};
    int below_zero_ = 0;          // HeightModel::plan_zero of the map below_at_ holds for
    const ParallaxLand* relief_land_ = nullptr;  // tiled land drawn, also while it goes
    Vec3 relief_at_{};
    float relief_shown_ = 0.0f;
    bool relief_leaves_ = false;
    float deck_lift_ = 0.0f;  // of the camera, eased
    std::uint64_t deck_area_ = 0;
    bool over_clouds_ = false;  // ends_in_clouds(), of the frame being drawn
    GpuMesh relief_mesh_;       // one repeating tile
    unsigned relief_tex_ = 0;
    std::uint64_t relief_hash_ = 0;
    std::uint64_t relief_picture_ = 0;  // ParallaxLand::hash of relief_tex_
    // The current field's backdrop is space (read each voxel frame before
    // the terrain, whose solve and underside it changes).
    SpaceBackdrop space_;
    GpuMesh underside_mesh_;
    unsigned underside_palette_tex_ = 0;
    unsigned shadow_fbo_ = 0;         // the sun's depth map
    unsigned shadow_depth_ = 0;
    // The static casters' depth (trees, props, cliffs, terrain walls), kept
    // while they and the sun stay put; each frame the actors are drawn over
    // a copy of it in shadow_fbo_.
    unsigned shadow_static_fbo_ = 0;
    unsigned shadow_static_rb_ = 0;
    bool shadow_main_has_actors_ = false;
    Mat4 shadow_cached_light_ = Mat4::identity();
    Vec3 shadow_cached_lo_{}, shadow_cached_hi_{};  // world px box the matrix fits
    std::uint64_t shadow_scene_gen_ = 1;
    std::uint64_t shadow_cached_gen_ = 0;
    float shadow_cached_ox_ = 0.0f, shadow_cached_oz_ = 0.0f;
    float shadow_cached_fx_ = 0.0f, shadow_cached_fz_ = 0.0f;
    Vec3 shadow_cached_sun_{0.0f, 1.0f, 0.0f};
    Mat4 shadow_cached_matrix_ = Mat4::identity();
    bool shadow_cached_active_ = false;
    bool shadow_cached_terrain_ = false;
    unsigned frame_texture_ = 0;
    unsigned dialogue_content_tex_ = 0;
    unsigned dialogue_watermark_tex_ = 0;
    DialogueShaker dialogue_shaker_;

    HeightModel heights_;
    // The live terrain's heights as its solve left them, before the build's
    // later stages edited them (dome walls): what a build that keeps the
    // heights starts from.
    std::shared_ptr<const HeightModel> heights_solved_;
    TerrainMesh terrain_cpu_;
    std::vector<WindowLight> terrain_window_lights_;
    bool terrain_lights_stale_ = true;
    // What he last struck with, and how far it is before his eyes (draw_own_body).
    struct OwnBody {
        VoxMeshKey key;
        float facing_deg = 0;
        float neck = 0;  // px over his feet
        bool leg = false;
        float shown = 0;
        unsigned palette_tex = 0;  // 0: the model's own palette texture
    };
    OwnBody own_body_;
    EnergyShow energy_;
    EnergyPass energy_pass_;
    std::unordered_map<std::uint32_t, ShownBeam> beams_;  // by their place in work RAM
    mutable std::unordered_map<const VoxModel*, ModelTip> model_tips_;
    std::vector<HandGlow> hand_glows_;
    std::vector<ShotHeight> shot_heights_;
    std::vector<EnergyLight> palm_lights_;
    std::array<EnergyStyle, 8> hand_flash_styles_{};
    std::uint64_t energy_area_ = ~0ull, energy_pack_ = 0;
    // Voxel frames drawn: the clock of the window lamps (frame based so
    // captures stay deterministic).
    std::uint32_t glow_frames_ = 0;
    TreeModels tree_models_;
    const AssetPack* assets_ = nullptr;
    std::vector<std::uint8_t> tile_roles_;   // TileRole per BG tile number
    std::vector<std::uint64_t> tile_sigs_;   // content signature per BG tile number
    std::uint64_t roles_tiles_ = ~0ull;      // tile pixels the roles were read from
    std::uint64_t roles_pack_ = ~0ull;       // pack revision they came from
    std::uint64_t prop_clears_area_ = ~0ull;
    std::size_t prop_clears_count_ = 0;
    std::vector<SpriteRecord> last_sprites_;
    bool terrain_valid_ = false;
    std::uint64_t terrain_content_ = 0;
    std::uint64_t terrain_revision_ = 0;
    std::uint64_t terrain_area_ = 0;
    std::uint64_t terrain_tiles_ = 0;   // tile pixels the relief was built from
    int terrain_rect_x_ = 0, terrain_rect_y_ = 0;
    int terrain_span_ = 0, terrain_lod_x_ = 0, terrain_lod_y_ = 0;
    // TerrainConfig's level-of-detail knobs the last build used: a change
    // (/render-distance) drops an in-flight build and rebuilds.
    int terrain_cfg_mesh_ = -1, terrain_cfg_relief_ = -1;
    // Read off the ROM's tileset, which holds still while the game streams
    // tiles through VRAM and fades its palette.
    const std::shared_ptr<const GroundTiles>& ground_tiles();
    void refresh_plans(const std::uint8_t* palette_512);
    BuildCache build_cache_;
    std::shared_ptr<PlanAtlas> plans_;
    std::uint64_t plans_pack_ = 0;
    std::shared_ptr<const RockPicture> common_rock_;  // render/CommonRock.h
    std::shared_ptr<const GroundTiles> ground_tiles_;
    std::shared_ptr<const TileMaterials> materials_;
    std::uint32_t materials_map_ = 0;  // WorldMap::rom_map() they belong to
    // The tiles of that map as the cartridge has them. The game draws with the same ones, but
    // those it animates show something else every few frames, and terrain built from that
    // would change its shape with it. Measured on 137 saved scenes of maps on a plan: of the
    // tiles they use only animated ones ever differ.
    std::shared_ptr<const CartridgeTiles> map_tiles_;
    bool terrain_from_cartridge_ = false;  // the live terrain is built from such tiles
    double last_rebuild_ms_ = 0.0;

    // Automatic follow / occlusion-avoiding camera state and last active lens.
    AutoCamera auto_camera_;
    CameraSettings active_camera_;
    // Edge zoom clamp: the eased distance limit and the area it was found in.
    float zoom_limit_ = 0.0f;
    std::uint64_t zoom_limit_area_ = ~0ull;
    // A walk across a stitched seam: the area just left was
    // a neighbour of this one, so the camera's focus moves by `art_x/y`
    // (world px) into the new area's coordinates and the
    // view goes on unbroken instead of starting anew.
    struct Handoff {
        bool valid = false;
        std::uint64_t area = 0;  // world.area() it was found on
        float art_x = 0.0f, art_y = 0.0f;
    };
    Handoff handoff_;
    // Each map beyond the one walked in from: its height over that map, as
    // drawn before the crossing (exact continuity) or solved on demand.
    std::unordered_map<std::uint32_t, float> beyond_dy_;
    std::unordered_map<std::uint32_t, std::vector<NeighborLink>> beyond_links_;

    // ROM area index & 1-hop stitched neighbor scene cache.
    FieldAreaIndex area_index_;
    std::unordered_map<std::uint32_t, std::unique_ptr<NeighborScene>> neighbor_cache_;
    std::unordered_map<std::uint32_t, std::uint8_t> observed_bg_mask_;
    std::vector<ActiveNeighbor> active_neighbors_;
    std::vector<NeighborLink> current_links_;
    std::vector<std::array<int, 4>> stitched_rects_;
    std::uint32_t current_area_fmap_ = 0;
    // The world's walk origin (tiles) `current_links_` was placed with.
    int links_walk_dx_ = 0, links_walk_dy_ = 0;
    // Where the game's camera keeps the walker on screen (feet, px) while it
    // follows him, learnt whenever it scrolls freely.
    EdgeFollow follow_x_, follow_y_;
    float view_x_ = 0, view_y_ = 0;       // the middle of the game's screen and what they add to it
    std::uint32_t drawn_frame_ = 0;       // the game's, when the last picture was drawn
    std::uint64_t neighbor_used_ = 0;
    std::uint64_t neighbor_pack_rev_ = ~0ull;
    std::uint64_t terrain_stitched_hash_ = 0;
    bool last_palette_faded_ = false;

    // The player's model turned to the way the D-pad moves him; kept after the keys are let go while the game shows the facing
    // it showed then and he stands still.
    bool player_turn_valid_ = false;
    float player_turn_deg_ = 0.0f, player_turn_from_ = 0.0f;
    float player_turn_x_ = 0.0f, player_turn_z_ = 0.0f;
    int player_turn_idle_ = 0;  // draws since the keys were let go
    std::uint64_t player_turn_area_ = 0;

    // 3D rain phase unwrapped from the GBA's scrolling parallax BG0 layer.
    WeatherOverlay::Kind weather_kind_ = WeatherOverlay::Kind::None;
    int weather_x_ = 0, weather_y_ = 0;              // the layer's scroll on the last frame
    float weather_dx_ = 0.0f, weather_dy_ = 0.0f;    // px it has moved over the ground
    std::uint64_t dust_key_ = 0;
    unsigned dust_tex_ = 0;

    std::vector<std::uint8_t> sprite_rgba_;
    std::vector<std::uint8_t> sprite_sig_rgba_;
    std::vector<std::uint8_t> body_rgba_;
    std::vector<std::uint8_t> shadow_rgba_;
    RomRecordCache rom_sprites_;
    FieldPaletteResolver palette_resolver_;

    int u_mesh_view_proj_ = -1;
    int u_mesh_offset_ = -1;
    ClipUniforms u_mesh_clip_;
    int u_mesh_tex_ = -1;
    int u_mesh_camera_ = -1;
    int u_mesh_fog_color_ = -1;
    int u_mesh_fog_zenith_ = -1;
    int u_mesh_fog_density_ = -1;
    int u_mesh_fog_near_ = -1;
    int u_mesh_fog_far_ = -1;
    int u_mesh_alpha_cutoff_ = -1;
    int u_mesh_alpha_ = -1;
    int u_mesh_fade_ = -1;
    int u_mesh_near_fade_ = -1;
    RevealUniforms u_mesh_reveal_;
    int u_mesh_pal_scale_ = -1;
    int u_mesh_pal_bias_ = -1;
    int u_mesh_eye_ = -1;
    int u_mesh_depth_bias_ = -1;
    int u_mesh_lit_mode_ = -1;
    LightUniforms u_mesh_light_;
    int u_terrain_view_proj_ = -1;
    int u_terrain_tiles_ = -1;
    int u_terrain_camera_ = -1;
    int u_terrain_fog_color_ = -1;
    int u_terrain_fog_zenith_ = -1;
    int u_terrain_fog_near_ = -1;
    int u_terrain_fog_far_ = -1;
    int u_terrain_backdrop_ = -1;
    int u_terrain_alpha_cutoff_ = -1;
    int u_terrain_pal_scale_ = -1;
    int u_terrain_pal_bias_ = -1;
    int u_terrain_dither_ = -1;
    int u_terrain_near_fade_ = -1;
    RevealUniforms u_terrain_reveal_;
    int u_terrain_light_ = -1;
    int u_terrain_light_tint_ = -1;
    int u_terrain_outdoors_ = -1;
    LightUniforms u_terrain_light_u_;
    int u_screen_tex_ = -1, u_screen_mode_ = -1, u_screen_transform_ = -1, u_screen_scale_ = -1, u_screen_bias_ = -1;
    int u_terrain_offset_ = -1;
    ClipUniforms u_terrain_clip_;
    int u_terrain_fade_ = -1;
    int u_shadow_fade_ = -1;
    int u_terrain_shadow_matrix_ = -1;
    int u_terrain_shadow_map_ = -1;
    int u_terrain_shadow_ = -1;
    int u_mesh_shadow_matrix_ = -1;
    int u_mesh_shadow_map_ = -1;
    int u_mesh_shadow_ = -1;
    int u_shadow_view_proj_ = -1;
    int u_shadow_offset_ = -1;
    int u_oshadow_view_proj_ = -1;
    int u_omesh_many_ = -1, u_oshadow_many_ = -1;  // uMany (ModelBatches)
    int u_oshadow_offset_ = -1, u_oshadow_turn_ = -1;
    int u_omesh_view_proj_ = -1;
    int u_omesh_offset_ = -1, u_omesh_turn_ = -1, u_omesh_lean_ = -1, u_omesh_reach_ = -1;
    static void set_turn(int uniform, float degrees);  // uTurn, of the bound program
    ClipUniforms u_omesh_clip_;
    int u_omesh_tex_ = -1;
    int u_omesh_camera_ = -1;
    int u_omesh_fog_color_ = -1;
    int u_omesh_fog_zenith_ = -1;
    // This frame's fog colour straight overhead: the sky's zenith outdoors, so
    // far art above eye level fogs into the sky painted behind it.
    float fog_zenith_[3] = {0.0f, 0.0f, 0.0f};
    int u_omesh_fog_near_ = -1;
    int u_omesh_fog_far_ = -1;
    int u_omesh_eye_ = -1;
    int u_omesh_depth_bias_ = -1;
    int u_omesh_shadow_matrix_ = -1;
    int u_omesh_shadow_map_ = -1;
    int u_omesh_shadow_ = -1;
    int u_omesh_pal_scale_ = -1;
    int u_omesh_pal_bias_ = -1;
    LightUniforms u_omesh_light_;
    int u_sky_forward_ = -1;
    int u_sky_right_ = -1;
    int u_sky_up_ = -1;
    int u_sky_aspect_ = -1;
    int u_sky_tan_half_fov_ = -1;
    int u_sky_horizon_ = -1;
    int u_sky_zenith_ = -1;
    int u_sky_sun_dir_ = -1;
    int u_sky_sun_glow_col_ = -1;
    int u_sky_sun_glow_str_ = -1;
    int u_sky_star_str_ = -1;
    int u_sky_space_ = -1;
    int u_sky_clouds_ = -1, u_sky_drift_ = -1;
    PropOverride::Backdrop backdrop_ = PropOverride::Backdrop::Auto;
    int u_sky_planet_dir_ = -1;
    int u_sky_planet_light_ = -1;
    int u_sky_planet_dark_ = -1;
    int u_sky_lava_ = -1;
    int u_sky_pal_scale_ = -1;
    int u_sky_pal_bias_ = -1;
    int u_atmo_base_color_ = -1;
    int u_atmo_eva_ = -1;
    int u_atmo_evb_ = -1;
    int u_atmo_vignette_ = -1;
    int u_rain_view_proj_ = -1;
    int u_rain_camera_ = -1;
    int u_rain_streak_color_ = -1;
    int u_rain_fog_near_ = -1;
    int u_rain_fog_far_ = -1;
    int u_rain_glint_ = -1, u_rain_flake_ = -1;
    int u_atmo_dust_ = -1, u_atmo_pattern_ = -1, u_atmo_shift_ = -1;
    int u_atmo_eye_ = -1, u_atmo_forward_ = -1, u_atmo_right_ = -1, u_atmo_up_ = -1;
    int u_dlg_view_proj_ = -1;
    int u_dlg_size_ = -1;
    int u_dlg_mode_ = -1;
    int u_dlg_content_tex_ = -1;
    int u_dlg_watermark_tex_ = -1;
    int u_dlg_opacity_ = -1;
    int u_dlg_alpha_ = -1;
    int u_dlg_shout_ = -1;
    int u_dlg_pal_scale_ = -1;
    int u_dlg_pal_bias_ = -1;
    int u_dlg_fill_ = -1;
    int u_dlg_watermark_ = -1;

    // Last, so they are destroyed (their workers joined) before what they read.
    // Work nobody waits for any more: its worker cannot be stopped, and joining it would hold up
    // the frame that enters the next map. Let go once done.
    struct Retired {
        const std::atomic<bool>* done;
        std::shared_ptr<void> job;
    };
    std::vector<Retired> retired_;
    template <class Job, class Deleter>
    void retire(std::unique_ptr<Job, Deleter>* job) {
        if (!*job) return;
        const std::shared_ptr<Job> kept(std::move(*job));
        retired_.push_back({&kept->done, kept});
    }
    void release_retired() {
        std::erase_if(retired_, [](const Retired& r) { return r.done->load(std::memory_order_acquire); });
    }
    std::unique_ptr<CliffJob, CliffJobDeleter> cliff_job_;
    std::unique_ptr<NeighborJob, NeighborJobDeleter> neighbor_job_;
    std::unique_ptr<TerrainJob, TerrainJobDeleter> terrain_job_;
    std::unique_ptr<LodJob, LodJobDeleter> lod_job_;
    std::vector<std::pair<VoxMeshKey, VoxBuildRequest>> lod_pending_;
    bool terrain_async_ = false;
    bool prop_lod_ = false;
};

}  // namespace log2v
