// The live terrain: tiles and their roles, when it is built anew, and its upload.
#include <algorithm>
#include <array>
#include <atomic>
#include <bitset>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <thread>
#include <unordered_set>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "assets/Signature.h"
#include "core/Env.h"
#include "core/Hash.h"
#include "core/Math.h"
#include "core/StageClock.h"
#include "gba/FieldAreas.h"
#include "gba/TileMaterial.h"
#include "render/PropScreens.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"
#include "render/TerrainBuild.h"
#include "render/TerrainMatch.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"
#include "voxel/TileColour.h"

namespace log2v {
namespace {

constexpr double kCliffBudgetMs = 2.0;  // far cliff chunks built per idle frame

// What the terrain of a map is decoded from, read from the cartridge.
class PlanReader {
public:
    PlanReader(const AssetPack* assets, const std::uint8_t* palette_512, std::shared_ptr<const GroundTiles> ground,
               const BuildCache& cache)
        : assets_(assets), ground_(std::move(ground)), cache_(cache) {
        std::copy_n(palette_512, palette_.size(), palette_.begin());
        const std::array<std::uint64_t, 2> inputs{ground_->cache_key(), assets ? assets->terrain_key() : 0};
        const auto key = hash_bytes(inputs.data(), sizeof inputs, 0x4152454100000001ull);
        source_ = hash_bytes(palette_.data(), palette_.size(), key);
    }

    bool read(const AreaSpec& area, FieldAreaIndex& index, PlanMap* map) const {
        const int w = area.map_w / 8, h = area.map_h / 8;
        const auto key = hash_bytes(&area.fmap_addr, sizeof area.fmap_addr, source_);
        if (cache_.enabled() && read_plan_map(cache_, key, w, h, map)) return true;
        constexpr int kMargin = 8;  // cells round the map in the window it is solved in
        std::array<std::uint8_t, 64 * 1024> vram{};
        TerrainInputs in;
        WorldMap world;
        if (!index.decode_tileset(area, &vram, &in.animated) || !world.load_from_rom(area, index, {.edge_fill = false})) return false;
        in.assets = assets_;
        in.tile_pixels = TileArray::decode_raw(vram.data(), palette_.data());
        in.sig_pixels = in.tile_pixels;
        read_tile_rules(assets_, in.tile_pixels, &in.tile_sigs, &in.tile_roles);
        in.materials = std::make_shared<const TileMaterials>(measure_tile_materials(vram.data(), ground_->of(vram.data())));
        in.rx = in.ry = -kMargin;
        in.span = std::max(w, h) + 2 * kMargin;
        in.area = world.area();
        PlanMap window;
        in.read_plan = &window;
        HeightModel heights;
        TerrainOutputs unused;
        std::vector<std::int16_t> kits;
        const ForestTileLookup fl = build_forest_lookup(assets_, in.tile_sigs);
        const std::vector<std::uint32_t> rgb = tile_mean_colours(in.sig_pixels);
        solve_heights(world, heights, in, fl, rgb.empty() ? nullptr : rgb.data(), &kits, &unused);
        if (window.cells.empty()) return false;
        *map = crop_plan(window, kMargin, kMargin, w, h);
        if (cache_.enabled()) write_plan_map(cache_, key, *map);
        return true;
    }

private:
    const AssetPack* assets_;
    std::array<std::uint8_t, 512> palette_{};
    std::shared_ptr<const GroundTiles> ground_;
    BuildCache cache_;
    std::uint64_t source_;
};

}  // namespace

void Renderer::update_tiles(const FrameSnapshot& snapshot, const Scene& scene,
                            const WorldMap& world, const std::uint8_t* sig_palette,
                            const std::uint8_t* display_palette) {
    const BgLayer& ground = scene.layers[world.ground_layer()];
    tiles_.update(snapshot, ground.char_base, ground.color256, sig_palette, display_palette);
}

void Renderer::refresh_tile_roles(std::uint64_t pack_revision) {
    const bool rules = assets_ && assets_->has_tile_rules();
    const bool need_sigs = rules || (assets_ && (assets_->has_props() || assets_->has_trees() ||
                                                 assets_->has_forests() || assets_->has_cliffs()));
    if (pack_revision != roles_pack_ && roles_pack_ != ~0ull) {
        heights_.clear_memory();
        clear_neighbors();
        clear_prop_meshes();
        terrain_valid_ = false;
    }
    const std::uint64_t sig_ver = tiles_.sig_version();
    if (sig_ver != roles_tiles_ || pack_revision != roles_pack_) {
        const std::vector<std::uint8_t>& pixels = tiles_.sig_pixels();
        const bool all = pack_revision != roles_pack_ ||
                         tile_roles_.size() != static_cast<std::size_t>(kBgTiles) ||
                         tile_sigs_.size() != static_cast<std::size_t>(kBgTiles);
        std::vector<std::uint8_t> roles = all ? std::vector<std::uint8_t>(kBgTiles, 0) : tile_roles_;
        if (all) tile_sigs_.assign(kBgTiles, 0);
        if (pixels.size() >= static_cast<std::size_t>(kBgTiles) * 256) {
            for (int t = 0; t < kBgTiles; ++t) {
                if (!all && tiles_.sig_tile_version(t) <= roles_tiles_) continue;
                const std::uint8_t* px = pixels.data() + static_cast<std::size_t>(t) * 256;
                const std::uint64_t sig = need_sigs ? pixel_signature(px, 8, 8) : 0;
                tile_sigs_[t] = sig;
                TileRole role = rules ? assets_->tile_role(sig) : TileRole::Auto;
                if (role == TileRole::Auto) {
                    bool solid_black = true;
                    for (int i = 0; i < 64 && solid_black; ++i) {
                        solid_black = px[i * 4] == 0 && px[i * 4 + 1] == 0 && px[i * 4 + 2] == 0 &&
                                      px[i * 4 + 3] != 0;
                    }
                    if (solid_black) role = TileRole::Void;
                }
                roles[t] = static_cast<std::uint8_t>(role);
            }
        }
        if (roles != tile_roles_ && !terrain_from_cartridge_) {
            bool gained_rule = false;
            int void_recovered = 0;
            if (tile_roles_.size() == static_cast<std::size_t>(kBgTiles)) {
                for (int t = 0; t < kBgTiles; ++t) {
                    const auto old_r = static_cast<TileRole>(tile_roles_[t]);
                    const auto new_r = static_cast<TileRole>(roles[t]);
                    if (old_r == new_r) continue;
                    if (new_r == TileRole::Wall || new_r == TileRole::Ground) {
                        gained_rule = true;
                        break;
                    }
                    if (old_r == TileRole::Void && new_r != TileRole::Void) ++void_recovered;
                }
            }
            if (gained_rule || void_recovered >= 4) {
                heights_.clear_memory();
                clear_cliff_chunks();
                terrain_valid_ = false;
            } else if (!tiles_.palette_fade()) {
                terrain_valid_ = false;
            }
        }
        tile_roles_ = std::move(roles);
        roles_tiles_ = sig_ver;
        if (tiles_.palette_fade() && terrain_valid_) terrain_tiles_ = sig_ver;
    }
    roles_pack_ = pack_revision;
}

// A build on a worker: its own copies of everything it reads (the world map,
// the tile array and the height memory change under it every frame) and a
// recorder for the tree models, played in when it goes live.
struct TerrainJob {
    WorldMap world;
    HeightModel heights;
    TerrainInputs in;
    TreeRecorder trees;
    TerrainOutputs out;
    int live_lod_x = 0, live_lod_y = 0;  // of the terrain shown meanwhile
    std::thread thread;
    std::atomic<bool> done{false};

    TerrainJob(const WorldMap& w, const HeightModel& h, TerrainInputs i, std::unordered_set<std::uint64_t> kept)
        : world(w), heights(h), in(std::move(i)), trees(std::move(kept)) {}
    ~TerrainJob() {
        if (thread.joinable()) thread.join();
    }
};

void TerrainJobDeleter::operator()(TerrainJob* job) const { delete job; }

void Renderer::drop_terrain_job() { retire(&terrain_job_); }

Renderer::Surroundings Renderer::look_round(const AreaSpec& area, const std::uint8_t* palette_512) {
    const auto [at, fresh] = surroundings_.try_emplace(area.fmap_addr);
    if (!fresh || std::none_of(area.layers.begin(), area.layers.end(), [](const AreaLayerSpec& l) { return l.parallax && !l.blended; })) return at->second;
    WorldMap world;
    bool overlook = false, clouds = false;
    if (world.load_from_rom(area, area_index_, {})) {
        at->second.landscape = rom_vista(area, area_index_, world, palette_512, &overlook, &clouds).active() && !overlook;
        at->second.clouds = clouds;
    }
    return at->second;
}

RomMapRequest Renderer::rom_request(const AreaSpec& area, const std::uint8_t* palette_512, const TerrainConfig& cfg,
                                    const WorldMap::RomView& view) {
    refresh_plans(palette_512);
    RomMapRequest request{area, view, {}, assets_, assets_ ? assets_->revision() : 0, plans_, common_rock_, ground_tiles(), cfg};
    const Surroundings round = look_round(area, palette_512);
    request.cfg.in_the_open = round.landscape;
    request.cfg.over_clouds = round.clouds;
    std::copy_n(palette_512, request.palette.size(), request.palette.begin());
    return request;
}

std::unique_ptr<FieldAreaIndex> Renderer::take_index() {
    if (spare_indexes_.empty() || spare_indexes_.back()->rom() != area_index_.rom()) return std::make_unique<FieldAreaIndex>(area_index_);
    std::unique_ptr<FieldAreaIndex> index = std::move(spare_indexes_.back());
    spare_indexes_.pop_back();
    return index;
}

void Renderer::refresh_materials(const FrameSnapshot& snapshot, const WorldMap& world, const ResolvedPalette& palette) {
    const std::uint32_t map = world.rom_map();
    const std::uint64_t pack = assets_ ? assets_->revision() : 0;
    const auto fit = [&](const CartridgeTiles& t) {
        return t.pack == pack && std::equal(t.palette.begin(), t.palette.end(), palette.master.begin());
    };
    if (map == materials_map_ && (map_tiles_ ? fit(*map_tiles_) : !palette.from_rom || !materials_)) return;
    materials_map_ = map;
    materials_.reset();
    map_tiles_.reset();
    if (!map || !snapshot.rom || !area_index_.init(snapshot.rom, snapshot.rom_size)) return;
    const AreaSpec* area = area_index_.find(map);
    if (!area) return;
    if (palette.from_rom) look_round(*area, palette.master.data());
    if (!foreseen_tiles(map, fit, &map_tiles_, &materials_)) {
        map_tiles_ = read_cartridge_tiles(rom_request(*area, palette.master.data(), {}, {}), area_index_, &materials_);
    }
    if (!palette.from_rom) map_tiles_.reset();
    terrain_valid_ = terrain_valid_ && !terrain_from_cartridge_;
}

const std::shared_ptr<const GroundTiles>& Renderer::ground_tiles() {
    if (!ground_tiles_ || ground_tiles_->rom() != area_index_.rom()) ground_tiles_ = std::make_shared<const GroundTiles>(area_index_, build_cache_);
    return ground_tiles_;
}

void Renderer::update_terrain(const WorldMap& world, const RenderOptions& options) {
    last_rebuild_ms_ = 0.0;
    release_retired();
    const std::uint64_t pack_revision = assets_ ? assets_->revision() : 0;
    refresh_tile_roles(pack_revision);
    pump_prop_lods();

    const bool cfg_stale = options.terrain.mesh_radius != terrain_cfg_mesh_ ||
                           options.terrain.relief_radius != terrain_cfg_relief_;
    // A background build goes live once done, unless the world it was made
    // for is gone (a new area, a reload, a pack change or a render-distance
    // change: those rebuild here).
    if (terrain_job_ && (cfg_stale || !terrain_valid_ || !terrain_async_ ||
                         terrain_job_->in.area != world.area())) {
        drop_terrain_job();
    }
    if (terrain_job_ && terrain_job_->done.load(std::memory_order_acquire)) {
        const auto start = std::chrono::steady_clock::now();
        terrain_job_->thread.join();
        if (terrain_job_->out.unchanged) {
            keep_terrain(terrain_job_->in);
        } else {
            heights_ = std::move(terrain_job_->heights);
            terrain_job_->trees.replay(tree_models_, terrain_job_->in.sig_pixels.data());
            apply_terrain(terrain_job_->in, terrain_job_->out);
        }
        terrain_job_.reset();
        last_rebuild_ms_ = std::chrono::duration<double, std::milli>(
            std::chrono::steady_clock::now() - start).count();
        return;
    }

    const std::uint64_t sig_ver = tiles_.sig_version();
    const int ctx = floor_div(world.camera_x() + kScreenWidth / 2, 8);
    const int cty = floor_div(world.camera_y() + kScreenHeight / 2, 8);
    // Wide enough that the mesh radius (a Chebyshev distance from the
    // window's centre) never reaches its edge, snapped like the window.
    int span = std::max(kTerrainSpan, (2 * options.terrain.mesh_radius + 2 * kTerrainSnap +
                                       kTerrainSnap - 1) / kTerrainSnap * kTerrainSnap);
    int rx = floor_div(ctx - span / 2, kTerrainSnap) * kTerrainSnap;
    int ry = floor_div(cty - span / 2, kTerrainSnap) * kTerrainSnap;
    int lod_x = rx + span / 2 + kTerrainSnap / 2;
    int lod_y = ry + span / 2 + kTerrainSnap / 2;
    // Where the world holds the area's whole map from the ROM, the heights are solved over all of it,
    // so that a spot looks the same whichever way the player came. Only the relief and geometry
    // radius (lod) follow the camera. LOG2V_WINDOW_HEIGHTS=1 solves the camera's window, to compare.
    static const bool window_heights = env::flag("LOG2V_WINDOW_HEIGHTS");
    if (TerrainInputs whole; !window_heights && whole_map_window(world, ctx, cty, &whole)) {
        rx = whole.rx;
        ry = whole.ry;
        span = whole.span;
        lod_x = whole.lod_x;
        lod_y = whole.lod_y;
    }

    // A map of the cartridge is built from its tiles, and none of those goes stale. Over 202 maps entered
    // in recorded play, rooms among them, only animated ones ever differ from what is drawn.
    const std::shared_ptr<const CartridgeTiles> own =
        materials_map_ == world.rom_map() && !space_.active ? map_tiles_ : nullptr;
    const std::bitset<kBgTiles>& animated = own ? own->animated : tiles_.animated();
    int stale_tile = -1;
    const std::bitset<kBgTiles> flipped = own ? std::bitset<kBgTiles>{} : (animated ^ terrain_cpu_.animated) & terrain_cpu_.tiles_read;
    for (int t = 0; t < kBgTiles && stale_tile < 0 && flipped.any(); ++t) {
        if (flipped.test(static_cast<std::size_t>(t))) stale_tile = t;
    }
    if (stale_tile < 0 && !own && sig_ver != terrain_tiles_) {
        for (int t = 0; t < kBgTiles && stale_tile < 0; ++t) {
            if (terrain_cpu_.tiles_read.test(static_cast<std::size_t>(t)) &&
                !animated.test(static_cast<std::size_t>(t)) && tiles_.sig_tile_version(t) > terrain_tiles_) {
                stale_tile = t;
            }
        }
    }
    std::uint64_t stitched_hash = 14695981039346656037ull;
    for (const auto& r : stitched_rects_) {
        for (const int v : r) {
            stitched_hash = (stitched_hash ^ static_cast<std::uint64_t>(static_cast<std::uint32_t>(v))) *
                            1099511628211ull;
        }
    }
    // Space is read off the backdrop, which can arrive after the field's
    // first frame: the solve it changes is redone, as for a new seam.
    if (space_.active) stitched_hash = (stitched_hash ^ 0x5Bu) * 1099511628211ull;
    if (land_->active()) stitched_hash = (stitched_hash ^ 0x6Cu) * 1099511628211ull;
    const bool pixels_stale = stale_tile >= 0;
    if (terrain_job_ || (terrain_valid_ && !cfg_stale &&
                         world.revision() == terrain_revision_ &&
                         world.area() == terrain_area_ && rx == terrain_rect_x_ &&
                         ry == terrain_rect_y_ && lod_x == terrain_lod_x_ && lod_y == terrain_lod_y_ &&
                         span == terrain_span_ && stitched_hash == terrain_stitched_hash_ &&
                         !pixels_stale)) {
        // Up to date, or a build is on its way (the next one starts after it).
        pump_cliff_chunks(cliff_async_ ? kCliffBudgetMs : -1.0);
        return;
    }
    static const bool profile = env::profile();
    if (profile) {
        std::fprintf(stderr, "[profile] rebuild:%s%s%s%s", terrain_valid_ ? "" : " invalid",
                     world.revision() != terrain_revision_ ? " world" : "",
                     world.area() != terrain_area_ ? " area" : "",
                     rx != terrain_rect_x_ || ry != terrain_rect_y_ || span != terrain_span_ ? " window"
                     : lod_x != terrain_lod_x_ || lod_y != terrain_lod_y_                    ? " lod"
                                                                                             : "");
        if (pixels_stale) {
            std::fprintf(stderr, " pixels (tile %d %s)", stale_tile,
                         animated.test(static_cast<std::size_t>(stale_tile)) != terrain_cpu_.animated.test(static_cast<std::size_t>(stale_tile))
                             ? (animated.test(static_cast<std::size_t>(stale_tile)) ? "animated" : "still")
                             : "changed");
        }
        std::fprintf(stderr, "\n");
    }

    TerrainInputs in;
    in.assets = assets_;
    if (own) {
        in.use_tiles(*own);
    } else {
        in.tile_sigs = tile_sigs_;
        in.tile_roles = tile_roles_;
        in.tile_pixels = tiles_.pixels();
        in.sig_pixels = tiles_.sig_pixels();
        in.animated = animated;
    }
    if (materials_map_ == world.rom_map()) in.materials = materials_;
    in.cfg = options.terrain;
    if (const auto at = surroundings_.find(world.rom_map()); at != surroundings_.end()) {
        in.cfg.in_the_open = at->second.landscape;
        in.cfg.over_clouds = at->second.clouds;
    }
    terrain_cfg_mesh_ = options.terrain.mesh_radius;
    terrain_cfg_relief_ = options.terrain.relief_radius;
    in.rx = rx;
    in.ry = ry;
    in.span = span;
    in.lod_x = lod_x;
    in.lod_y = lod_y;
    in.world_revision = world.revision();
    in.area = world.area();
    in.sig_ver = sig_ver;
    in.pack_revision = pack_revision;
    in.clears_area = prop_clears_area_;
    in.clears_count = prop_clears_count_;
    in.stitched_rects = stitched_rects_;
    in.walk_dx = world.walk_dx();
    in.walk_dy = world.walk_dy();
    in.plans = plans_;
    in.common_rock = common_rock_;
    in.floating = space_.active;
    in.overlook = land_->active();
    // While the camera moves fast (a flight-pad trip) the game rewrites tile
    // graphics every few frames, and only those it rewrites often enough
    // count as animated: a solve redone on every detail-centre step read
    // half-swapped art far from the camera and raised a forest as a
    // cliff. The heights wait for a tile they read to settle.
    in.keep_heights = terrain_valid_ && !cfg_stale && world.revision() == terrain_revision_ &&
                      world.area() == terrain_area_ && rx == terrain_rect_x_ && ry == terrain_rect_y_ &&
                      span == terrain_span_ && stitched_hash == terrain_stitched_hash_ && !pixels_stale &&
                      heights_solved_ != nullptr;
    in.solved_heights = heights_solved_;
    in.live_content = terrain_valid_ && world.area() == terrain_area_ ? terrain_content_ : 0;
    terrain_stitched_hash_ = stitched_hash;

    // Walking on a shown area: build on a worker and keep drawing the last
    // terrain (its window reaches kTerrainSnap tiles past the view), so the
    // ~9 ms solve and mesh never land on a frame. A new area, an invalid
    // terrain and captures build here: nothing stale is ever drawn.
    if (terrain_async_ && terrain_valid_ && world.area() == terrain_area_) {
        const auto copy_start = std::chrono::steady_clock::now();
        terrain_job_.reset(new TerrainJob(world, heights_, std::move(in), tree_models_.kept_keys()));
        TerrainJob* job = terrain_job_.get();
        job->live_lod_x = terrain_lod_x_;
        job->live_lod_y = terrain_lod_y_;
        if (profile) {
            std::fprintf(stderr, "[profile] build queued, snapshot %.2f ms\n",
                         std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - copy_start).count());
        }
        job->thread = std::thread([job] {
            job->out.content = terrain_content(job->world, job->in);
            if (job->out.content == job->in.live_content) {
                job->out.unchanged = job->in.lod_x == job->live_lod_x && job->in.lod_y == job->live_lod_y;
                job->in.keep_heights = job->in.solved_heights != nullptr;
            }
            if (!job->out.unchanged) compute_terrain(job->world, job->heights, job->in, &job->trees, &job->out);
            job->done.store(true, std::memory_order_release);
        });
        return;
    }
    const auto start = std::chrono::steady_clock::now();
    StageClock stages("map entry", 4.0);
    const std::uint64_t content = terrain_content(world, in);
    stages.mark("content");
    if (world.area() != terrain_area_) remember_walk(world);
    if (!enter_foreseen(world, in, content)) {
        TerrainOutputs out;
        out.content = content;
        compute_terrain(world, heights_, in, &tree_models_, &out);
        apply_terrain(in, out);
    }
    last_rebuild_ms_ = std::chrono::duration<double, std::milli>(
        std::chrono::steady_clock::now() - start).count();
}

// The models a build places.
std::vector<Renderer::VoxBuildRequest> Renderer::prop_requests(const TerrainOutputs& out) {
    std::vector<VoxBuildRequest> vox_reqs;
    vox_reqs.reserve(out.matched_props.size() + out.matched_trees.size() + out.matched_forest.size());
    for (const MatchedProp& mp : out.matched_props) {
        vox_reqs.push_back({mp.prop->model.get(), mp.prop->scale, mp.prop->facing_deg,
                            mp.prop->has_windows ? &mp.prop->window_colors : nullptr});
        for (const auto& fm : mp.prop->anim_frames) {
            vox_reqs.push_back({fm.get(), mp.prop->scale, mp.prop->facing_deg,
                                mp.prop->has_windows ? &mp.prop->window_colors : nullptr});
        }
    }
    for (const MatchedTree& mt : out.matched_trees) {
        vox_reqs.push_back({mt.ov->models[mt.variant].get(), mt.ov->scale, mt.facing_deg, nullptr});
    }
    for (const MatchedForestTree& mf : out.matched_forest) {
        vox_reqs.push_back({mf.ov->models[mf.variant].get(), mf.ov->scale, mf.facing_deg, nullptr});
    }
    return vox_reqs;
}

void Renderer::apply_terrain(const TerrainInputs& in, TerrainOutputs& out) {
    const auto start = std::chrono::steady_clock::now();
    const bool new_area = in.area != terrain_area_;
    if (new_area || out.memory_cleared) clear_cliff_chunks();
    heights_solved_ = std::move(out.solved_heights);
    prop_clears_area_ = out.clears_area;
    prop_clears_count_ = out.clears_count;
    terrain_cpu_ = std::move(out.mesh);

    std::uint32_t standin_fmap = 0;
    Vec3 standin_shift{};
    if (new_area && cliff_async_ && current_area_fmap_ != 0) {
        const auto sit = neighbor_cache_.find(current_area_fmap_);
        if (sit != neighbor_cache_.end() && sit->second->valid && !sit->second->indoors &&
            !sit->second->cliff_buckets.empty() && sit->second->cliff_palette_tex != 0) {
            const float dy = static_cast<float>(heights_.base() - sit->second->heights.base()) * 8.0f;
            standin_fmap = current_area_fmap_;
            standin_shift = {-static_cast<float>(in.walk_dx * 8), dy,
                             -static_cast<float>(in.walk_dy * 8) + heights_.depth_shift_px(dy)};
        }
    }
    const int cliff_focus_z = in.lod_y + (out.cliff_field->z0 - in.ry);
    update_cliff_chunks(std::move(out.cliff_field), std::move(out.cliff_kits), in.pack_revision,
                        in.lod_x, cliff_focus_z, standin_fmap, standin_shift);

    if (out.dome_mesh.has_bounds && !out.dome_mesh.vertices.empty()) {
        dome_mesh_.ensure(GpuMesh::Layout::Basic);
        dome_mesh_.upload_quads(out.dome_mesh.vertices);
        dome_palette_tex_ = ensure_palette_tex(out.dome_mesh.palette);
        dome_lo_ = out.dome_mesh.lo;
        dome_hi_ = out.dome_mesh.hi;
        dome_has_mesh_ = true;
    } else {
        dome_has_mesh_ = false;
        dome_palette_tex_ = 0;
    }
    if (out.rock.valid() && !out.rock.underside.empty()) {
        underside_mesh_.ensure(GpuMesh::Layout::Basic);
        underside_mesh_.upload_quads(out.rock.underside);
        underside_palette_tex_ = ensure_palette_tex(out.rock.palette);
    } else {
        underside_palette_tex_ = 0;
    }

    // Pre-mesh uncached .vox models in parallel, then assemble prop draw calls.
    ensure_vox_gpu_batch(prop_requests(out));

    prop_draws_.clear();
    backdrop_ = PropOverride::Backdrop::Auto;
    for (const MatchedProp& mp : out.matched_props) {
        if (mp.prop->backdrop != PropOverride::Backdrop::Auto) backdrop_ = mp.prop->backdrop;
    }
    for (const MatchedProp& mp : out.matched_props) {
        const PropOverride& p = *mp.prop;
        float fade = 0.0f;
        int shift_z = 0;
        int clear_y1 = mp.ay;
        for (std::size_t ci = mp.clear_begin; ci < mp.clear_end; ++ci) {
            const PropClear& pc = out.prop_clears[ci];
            clear_y1 = std::max(clear_y1, pc.y1);
            if (ci < terrain_cpu_.prop_shift_z.size()) {
                shift_z = std::max(shift_z, static_cast<int>(terrain_cpu_.prop_shift_z[ci]));
            }
            for (int wy = pc.y0; wy <= pc.y1; ++wy) {
                for (int wx = pc.x0; wx <= pc.x1; ++wx) {
                    fade = std::max(fade, static_cast<float>(heights_.frontier(wx, wy)) /
                                              static_cast<float>(HeightModel::kFrontierTiles));
                }
            }
        }
        // What stands over the clouds ends there, and is not lost in the unknown.
        if (backdrop_ == PropOverride::Backdrop::Clouds) fade = 1.0f;
        if (fade <= 0.0f) continue;
        if (shift_z > 0 && static_cast<float>(mp.ay * 8) + p.origin[2] >= static_cast<float>((clear_y1 + 1) * 8)) {
            shift_z = 0;
        }
        VoxMeshKey key;
        if (!ensure_vox_gpu(*p.model, p.scale, p.facing_deg, &key,
                            p.has_windows ? &p.window_colors : nullptr)) {
            continue;
        }
        std::vector<VoxMeshKey> anim_keys;
        if (!p.anim_frames.empty()) {
            anim_keys.reserve(p.anim_frames.size());
            for (const auto& fm : p.anim_frames) {
                VoxMeshKey fk;
                if (fm && ensure_vox_gpu(*fm, p.scale, p.facing_deg, &fk,
                                         p.has_windows ? &p.window_colors : nullptr)) {
                    anim_keys.push_back(fk);
                }
            }
        }
        const PropPlace place = prop_place(heights_, mp);
        prop_draws_.push_back({key, static_cast<float>(mp.ax * 8) + p.origin[0], place.y,
                               place.z + static_cast<float>(shift_z * 8),
                               fade, false, p.has_windows, std::move(anim_keys), p.anim_ticks,
                               p.match_light || !p.shaded, p.ground_height, static_cast<float>(p.model->size_x) * p.scale * 0.5f,
                               static_cast<float>(p.model->size_y) * p.scale * 0.5f, p.solid, p.roof});
        prop_draws_.back().glow = p.glow;
        if (!p.screens.empty()) {
            PropDraw& tv = prop_draws_.back();
            // The first picture also accepts actors (e.g. a call on the lab monitor).
            tv.screen = place_screen(mp, p.screens.front(), {tv.x, tv.y, tv.z});
        }
    }
    for (const MatchedTree& mt : out.matched_trees) {
        const TreeOverride& ov = *mt.ov;
        const TreeProp& tree = heights_.trees()[static_cast<std::size_t>(mt.tree_index)];
        const int floor_abs = tree.floor + heights_.base();
        float ty = static_cast<float>(floor_abs * 8);
        float tz = static_cast<float>((tree.foot + heights_.depth_shift(tree.floor)) * 8);
        const int tx = static_cast<int>(std::floor(tree.trunk_x / 8.0f));
        if ((heights_.inside(tx, tree.foot) && heights_.at(tx, tree.foot).slope) ||
            (heights_.inside(tx, tree.foot - 1) && heights_.at(tx, tree.foot - 1).slope)) {
            const StandPoint sp = heights_.stand_point(tree.trunk_x, static_cast<float>(tree.foot * 8));
            ty = sp.y;
            tz = sp.z;
        }
        tz += static_cast<float>(mt.beyond * 8);
        VoxMeshKey key;
        if (!ensure_vox_gpu(*ov.models[mt.variant], ov.scale, mt.facing_deg, &key)) continue;
        prop_draws_.push_back({key, tree.trunk_x + ov.origin[0],
                               ty + ov.origin[1], tz + ov.origin[2],
                               mt.fade, true, false, {}, 10, false});
    }
    for (const MatchedForestTree& mf : out.matched_forest) {
        const ForestOverride& ov = *mf.ov;
        VoxMeshKey key;
        if (!ensure_vox_gpu(*ov.models[mf.variant], ov.scale, mf.facing_deg, &key)) continue;
        prop_draws_.push_back({key, static_cast<float>(mf.cx * 8) + ov.origin[0],
                               mf.floor_y + ov.origin[1], mf.floor_z + ov.origin[2],
                               mf.fade, true, false, {}, 10, false});
    }

    const auto meshed = std::chrono::steady_clock::now();
    terrain_mesh_.upload_quads(terrain_cpu_.vertices);
    terrain_lights_stale_ = true;
    terrain_shadow_mesh_.upload_quads(terrain_cpu_.shadow_casters);
    light_mesh_.upload_quads(terrain_cpu_.light);
    upload_tree_models();
    static const bool profile = env::profile();
    if (profile) {
        auto ms = [](auto a, auto b) { return std::chrono::duration<double, std::milli>(b - a).count(); };
        std::fprintf(stderr, "[profile] build %.2f ms%s, models %.2f ms, upload %.2f ms\n", out.ms,
                     terrain_job_ ? " (worker)" : "", ms(start, meshed),
                     ms(meshed, std::chrono::steady_clock::now()));
    }
    prepared_cliffs_.clear();
    prepared_props_.clear();
    terrain_valid_ = true;
    terrain_content_ = out.content;
    keep_terrain(in);
    ++shadow_scene_gen_;
}

// The live terrain is what is built of `in`.
void Renderer::keep_terrain(const TerrainInputs& in) {
    terrain_from_cartridge_ = in.from_cartridge;
    terrain_revision_ = in.world_revision;
    terrain_area_ = in.area;
    terrain_tiles_ = in.sig_ver;
    terrain_rect_x_ = in.rx;
    terrain_rect_y_ = in.ry;
    terrain_span_ = in.span;
    terrain_lod_x_ = in.lod_x;
    terrain_lod_y_ = in.lod_y;
}

// The atlas of plans belongs to one cartridge and one state of the asset pack.
void Renderer::refresh_plans(const std::uint8_t* palette_512) {
    const std::uint64_t pack = assets_ ? assets_->revision() : 0;
    if (!area_index_.rom()) {
        plans_.reset();
        common_rock_.reset();
        return;
    }
    if (plans_ && plans_pack_ == pack) return;
    plans_pack_ = pack;
    common_rock_ = assets_ ? find_common_rock(area_index_, *assets_, palette_512) : nullptr;
    const auto reader = std::make_shared<const PlanReader>(assets_, palette_512, ground_tiles(), build_cache_);
    plans_ = std::make_shared<PlanAtlas>(area_index_, [reader](const AreaSpec& area, FieldAreaIndex& index, PlanMap* map) {
        return reader->read(area, index, map);
    }, build_cache_);
    if (terrain_async_) plans_->warm_up();
}

void Renderer::read_cartridge(const FrameSnapshot& snapshot) {
    if (snapshot.rom && area_index_.init(snapshot.rom, snapshot.rom_size)) ground_tiles();
}

void Renderer::prepare_cartridge(const FrameSnapshot& snapshot, int region, int sub) {
    if (!snapshot.rom || !area_index_.init(snapshot.rom, snapshot.rom_size)) return;
    const ResolvedPalette& palette = palette_resolver_.resolve(snapshot);
    if (palette.from_rom) refresh_plans(palette.master.data());
    if (plans_) plans_->prefer(region, sub);
}

// What a terrain build of a ROM area needs, from the cartridge alone and on any
// thread. `whole_map` solves the area in one window holding all of it; otherwise a
// kTerrainSpan window round (focus_tx, focus_ty), as a stitched neighbour is.
bool Renderer::read_rom_scene(const RomMapRequest& request, const std::vector<std::array<int, 4>>& seam_rects,
                              int focus_tx, int focus_ty, bool whole_map, FieldAreaIndex& index,
                              NeighborScene* out, TerrainInputs* in) {
    out->tile_anims.clear();
    if (!read_rom_map(request, index, &out->world, in, whole_map ? nullptr : &out->tile_anims)) return false;
    out->palette = request.palette;
    out->anim_frame.assign(out->tile_anims.size(), 0u);
    const int tw = request.area.map_w / 8;
    const int th = request.area.map_h / 8;
    // Match update_terrain()'s whole-ROM-map solve window (including edge fill
    // for stitched neighbours) so neighbour heights match the active area.
    if (whole_map) {
        in->span = std::max(kTerrainSpan, std::max(tw, th) + 16);
        in->rx = in->ry = -8;
    } else if (!whole_map_window(out->world, focus_tx, focus_ty, in)) {
        in->span = kTerrainSpan;
        in->rx = tw + 16 <= kTerrainSpan ? -8 : std::clamp(focus_tx - kTerrainSpan / 2, -8, std::max(-8, tw - kTerrainSpan + 8));
        in->ry = th + 16 <= kTerrainSpan ? -8 : std::clamp(focus_ty - kTerrainSpan / 2, -8, std::max(-8, th - kTerrainSpan + 8));
    }
    in->lod_x = std::clamp(focus_tx, 0, std::max(0, tw - 1));
    in->lod_y = std::clamp(focus_ty, 0, std::max(0, th - 1));
    in->stitched_rects = seam_rects;
    in->clip_filler = !whole_map;
    in->ground_beyond = !whole_map;
    return true;
}

}  // namespace log2v
