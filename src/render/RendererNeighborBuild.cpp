// Building the scene of a stitched neighbour, on a worker or at once.
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <thread>
#include <unordered_set>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "core/Env.h"
#include "core/Math.h"
#include "core/StageClock.h"
#include "gba/FieldAreas.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"
#include "render/TerrainBuild.h"
#include "render/TerrainMatch.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"

namespace log2v {

struct Renderer::NeighborJob {
    std::unique_ptr<NeighborScene> scene;
    TerrainInputs in;
    TerrainOutputs terr_out;
    std::vector<CliffBuildOutput> cliff_chunks;
    BuildCache cache;
    std::unordered_set<VoxMeshKey, VoxMeshKeyHash> known_props;
    PreparedProps props;
    RomMapRequest request;
    std::unique_ptr<FieldAreaIndex> index;
    std::thread thread;
    std::atomic<bool> done{false};

    ~NeighborJob() {
        if (thread.joinable()) thread.join();
    }
};

void Renderer::NeighborJobDeleter::operator()(NeighborJob* job) const { delete job; }

void Renderer::drop_neighbor_job() { retire(&neighbor_job_); }

void Renderer::finish_neighbor_scene(const AreaSpec& area, const TerrainInputs& in, const TerrainOutputs& terr_out,
                                     const std::vector<CliffBuildOutput>& cliff_chunks,
                                     bool cliffs_packed, NeighborScene* out) {
    StageClock stages("neighbour upload", 2.0);
    if (std::string err; !out->tiles.texture() && !out->tiles.init(&err)) return;
    out->tiles.upload_decoded(in.sig_pixels, out->palette.data(), in.animated);
    stages.mark("tiles");
    out->origin_x = terr_out.mesh.origin_x;
    out->origin_z = terr_out.mesh.origin_z;
    out->base_y = terr_out.mesh.base_y;
    out->light_eva = static_cast<float>(area.blend_eva) / 16.0f;
    out->light_evb = static_cast<float>(area.blend_evb) / 16.0f;
    out->terrain_mesh.ensure(GpuMesh::Layout::Tile);
    out->terrain_mesh.upload_quads(terr_out.mesh.vertices);
    out->shadow_mesh.upload_quads(terr_out.mesh.shadow_casters);
    out->has_light = !terr_out.mesh.light.empty();
    if (out->has_light) {
        out->light_mesh.ensure(GpuMesh::Layout::Tile);
        out->light_mesh.upload_quads(terr_out.mesh.light);
    }

    stages.mark("ground");
    // Upload unmatched procedural tree models once.
    out->tree_models.collect(true);
    for (const TreeModels::Use& u : out->tree_models.used()) {
        if (out->tree_meshes.count(u.key)) continue;
        const std::vector<TileVertex>* verts = out->tree_models.model(u.key);
        if (!verts || verts->empty()) continue;
        TreeGpu gpu;
        gpu.mesh = std::make_unique<GpuMesh>();
        gpu.mesh->ensure(GpuMesh::Layout::Tile);
        gpu.mesh->upload_quads(*verts);
        Vec3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
        for (const TileVertex& tv : *verts) {
            lo.x = std::min(lo.x, tv.x);
            lo.y = std::min(lo.y, tv.y);
            lo.z = std::min(lo.z, tv.z);
            hi.x = std::max(hi.x, tv.x);
            hi.y = std::max(hi.y, tv.y);
            hi.z = std::max(hi.z, tv.z);
        }
        gpu.lo = lo;
        gpu.hi = hi;
        gpu.has_bounds = true;
        out->tree_meshes.emplace(u.key, std::move(gpu));
    }

    stages.mark("trees");
    for (const CliffBuildOutput& cliff_out : cliff_chunks) {
        if (cliff_out.buckets.empty() || !cliff_out.has_palette) continue;
        if (!out->cliff_palette_tex) out->cliff_palette_tex = ensure_palette_tex(cliff_out.palette);
        for (const CliffBucket& b : cliff_out.buckets) {
            if (b.vertices.empty()) continue;
            CliffGpuBucket gb;
            gb.fade = b.fade;
            gb.lo = cliff_out.lo;
            gb.hi = cliff_out.hi;
            gb.has_bounds = cliff_out.has_bounds;
            gb.mesh = std::make_unique<GpuMesh>();
            gb.mesh->ensure(GpuMesh::Layout::Basic);
            if (cliffs_packed) {
                gb.mesh->upload_packed_quads(b.vertices);
            } else {
                gb.mesh->upload_quads(b.vertices);
            }
            out->cliff_buckets.push_back(std::move(gb));
        }
    }

    stages.mark("cliffs");
    // Pre-mesh and collect 3D props & forest trees (sharing Renderer's prop_meshes_ cache).
    ensure_vox_gpu_batch(prop_requests(terr_out));
    stages.mark("props");

    for (const MatchedProp& mp : terr_out.matched_props) {
        const PropOverride& p = *mp.prop;
        // Toggleable light-layer effects (e.g. electric fences) stay hidden on
        // unvisited stitched neighbours until live DISPCNT observes them on.
        if (p.match_light && out->bg_mask == 0xFFu) continue;
        float fade = 0.0f;
        for (std::size_t ci = mp.clear_begin; ci < mp.clear_end; ++ci) {
            const PropClear& pc = terr_out.prop_clears[ci];
            for (int wy = pc.y0; wy <= pc.y1; ++wy) {
                for (int wx = pc.x0; wx <= pc.x1; ++wx) {
                    fade = std::max(fade, static_cast<float>(out->heights.frontier(wx, wy)) /
                                              static_cast<float>(HeightModel::kFrontierTiles));
                }
            }
        }
        if (fade <= 0.0f) continue;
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
        const PropPlace place = prop_place(out->heights, mp);
        out->prop_draws.push_back({key, static_cast<float>(mp.ax * 8) + p.origin[0], place.y, place.z,
                                   fade, false, p.has_windows, std::move(anim_keys), p.anim_ticks,
                                   p.match_light || !p.shaded});
    }
    for (const MatchedTree& mt : terr_out.matched_trees) {
        const TreeOverride& ov = *mt.ov;
        const TreeProp& tree = out->heights.trees()[static_cast<std::size_t>(mt.tree_index)];
        const int floor_abs = tree.floor + out->heights.base();
        float ty = static_cast<float>(floor_abs * 8);
        float tz = static_cast<float>((tree.foot + out->heights.depth_shift(tree.floor)) * 8);
        const int tx = static_cast<int>(std::floor(tree.trunk_x / 8.0f));
        if ((out->heights.inside(tx, tree.foot) && out->heights.at(tx, tree.foot).slope) ||
            (out->heights.inside(tx, tree.foot - 1) && out->heights.at(tx, tree.foot - 1).slope)) {
            const StandPoint sp = out->heights.stand_point(tree.trunk_x, static_cast<float>(tree.foot * 8));
            ty = sp.y;
            tz = sp.z;
        }
        tz += static_cast<float>(mt.beyond * 8);
        VoxMeshKey key;
        if (!ensure_vox_gpu(*ov.models[mt.variant], ov.scale, mt.facing_deg, &key)) continue;
        out->prop_draws.push_back({key, tree.trunk_x + ov.origin[0],
                                   ty + ov.origin[1], tz + ov.origin[2],
                                   mt.fade, true, false, {}, 10, false});
    }
    for (const MatchedForestTree& mf : terr_out.matched_forest) {
        const ForestOverride& ov = *mf.ov;
        VoxMeshKey key;
        if (!ensure_vox_gpu(*ov.models[mf.variant], ov.scale, mf.facing_deg, &key)) continue;
        out->prop_draws.push_back({key, static_cast<float>(mf.cx * 8) + ov.origin[0],
                                   mf.floor_y + ov.origin[1], mf.floor_z + ov.origin[2],
                                   mf.fade, true, false, {}, 10, false});
    }

    // World-space bounding box in neighbor's local coordinates (for frustum culling).
    out->lo = {0.0f, out->base_y - 32.0f, 0.0f};
    out->hi = {static_cast<float>(area.map_w), out->base_y + 256.0f,
               static_cast<float>(area.map_h) + 256.0f};
    out->valid = true;
    out->serial = ++neighbor_used_;
}

void Renderer::build_neighbor_scene(const AreaSpec& area,
                                    const std::vector<std::array<int, 4>>& seam_rects,
                                    int focus_tx, int focus_ty, const std::uint8_t* palette_512,
                                    const TerrainConfig& cfg, NeighborScene* out, bool whole_map,
                                    std::uint8_t bg_mask) {
    out->fmap_addr = area.fmap_addr;
    out->pack_rev = assets_ ? assets_->revision() : 0;
    out->bg_mask = bg_mask;
    out->valid = false;
    out->indoors = false;
    out->map_w = area.map_w;
    out->map_h = area.map_h;
    out->prop_draws.clear();
    out->cliff_buckets.clear();
    out->tree_meshes.clear();
    out->cliff_palette_tex = 0;

    TerrainInputs in;
    const RomMapRequest request = rom_request(area, palette_512, cfg, {.edge_fill = !whole_map, .bg_mask = bg_mask});
    if (!read_rom_scene(request, seam_rects, focus_tx, focus_ty, whole_map, area_index_, out, &in)) return;
    if (whole_map) {
        out->vista = rom_vista(area, area_index_, out->world, palette_512, &in.overlook);
        out->vista_of = area.fmap_addr;
        const std::vector<NeighborLink> links = area_index_.neighbors(area);
        const std::uint32_t of = in.overlook ? 0 : overlook_from(area, links, palette_512);
        if (of != 0 && of != area.fmap_addr && land_below(*area_index_.find(of), palette_512)->vista.active()) {
            const auto link = std::find_if(links.begin(), links.end(), [of](const NeighborLink& l) { return l.neighbor_fmap == of; });
            in.overlook = true;
            out->vista = lands_below_.at(of)->vista;
            out->vista_of = of;
            const int up = plans_ && plans_->has(area.fmap_addr) ? plans_->zero(of) - plans_->zero(area.fmap_addr) : 0;
            out->vista_at = {static_cast<float>(link->off_x_px), 8.0f * static_cast<float>(up), static_cast<float>(link->off_y_px)};
        }
        // Here the wall ends in the vista, so the support can descend
        // below level zero without hanging in the void.
        if (in.overlook) in.cfg.seam_skirts = true;
    } else {
        in.overlook = land_->active();
    }

    out->tree_models.set_async(false);
    TerrainOutputs terr_out;
    compute_terrain(out->world, out->heights, in, &out->tree_models, &terr_out);
    out->indoors = out->heights.indoors();
    // Only an enclosed map can use the bright room backdrop fallback.
    if (!out->indoors && !in.overlook) out->vista = {};
    // A stitched neighbour is only ever an outdoor map; a whole area drawn on
    // its own (draw_rom_area) may be a room.
    if (out->indoors && !whole_map) {
        out->valid = true;
        return;
    }

    std::vector<CliffBuildOutput> cliff_chunks;
    if (!terr_out.cliff_field->empty() && !terr_out.cliff_kits.empty()) {
        CliffBuildOutput cliff_out;
        build_cliff_mesh(*terr_out.cliff_field, terr_out.cliff_kits, &cliff_out, out->pack_rev, nullptr);
        if (!cliff_out.buckets.empty()) cliff_chunks.push_back(std::move(cliff_out));
    }
    finish_neighbor_scene(area, in, terr_out, cliff_chunks, false, out);
}

bool Renderer::start_neighbor_build(const AreaSpec& area,
                                    const std::vector<std::array<int, 4>>& seam_rects,
                                    int focus_tx, int focus_ty, unsigned seam_edges,
                                    const std::uint8_t* palette_512, const TerrainConfig& cfg,
                                    std::uint8_t bg_mask) {
    if (neighbor_job_) return false;
    auto job = std::make_unique<NeighborJob>();
    job->scene = std::make_unique<NeighborScene>();
    NeighborScene* out = job->scene.get();
    out->fmap_addr = area.fmap_addr;
    out->pack_rev = assets_ ? assets_->revision() : 0;
    out->seam_edges = seam_edges;
    out->bg_mask = bg_mask;
    out->map_w = area.map_w;
    out->map_h = area.map_h;
    out->tree_models.set_async(false);
    job->request = rom_request(area, palette_512, cfg, {.bg_mask = bg_mask});
    job->index = take_index();
    job->cache = build_cache_;
    job->known_props = uploaded_props();
    NeighborJob* raw = job.get();
    job->thread = std::thread([raw, seam_rects, focus_tx, focus_ty, overlook = land_->active()] {
        NeighborScene* sc = raw->scene.get();
        if (!read_rom_scene(raw->request, seam_rects, focus_tx, focus_ty, false, *raw->index, sc, &raw->in)) {
            raw->scene.reset();
            raw->done.store(true, std::memory_order_release);
            return;
        }
        raw->in.overlook = overlook;
        compute_terrain(sc->world, sc->heights, raw->in, &sc->tree_models, &raw->terr_out);
        sc->indoors = sc->heights.indoors();
        if (!sc->indoors) {
            raw->props = bake_props(raw->terr_out, raw->cache, std::move(raw->known_props), 1);
            sc->tree_models.collect(true);
            const CliffField& cf = *raw->terr_out.cliff_field;
            if (!cf.empty() && !raw->terr_out.cliff_kits.empty()) {
                // Chunk neighbour cliffs into 32x32-tile pieces and pack quads
                // off-thread so GPU upload stays small and off-screen chunks cull.
                constexpr int kNbChunk = 32;
                for (int gz0 = 0; gz0 < cf.gh; gz0 += kNbChunk) {
                    for (int gx0 = 0; gx0 < cf.w; gx0 += kNbChunk) {
                        CliffRegion reg{gx0, gz0, std::min(cf.w, gx0 + kNbChunk),
                                        std::min(cf.gh, gz0 + kNbChunk)};
                        CliffBuildOutput co;
                        build_cliff_mesh(cf, raw->terr_out.cliff_kits, &co, sc->pack_rev, &reg);
                        if (co.buckets.empty() || !co.has_palette) continue;
                        bool any = false;
                        for (CliffBucket& b : co.buckets) {
                            b.vertices = GpuMesh::pack_quads(b.vertices);
                            if (!b.vertices.empty()) any = true;
                        }
                        if (any) raw->cliff_chunks.push_back(std::move(co));
                    }
                }
            }
        }
        raw->done.store(true, std::memory_order_release);
    });
    neighbor_job_.reset(job.release());
    return true;
}

bool Renderer::pump_neighbor_build() {
    if (!neighbor_job_ || !neighbor_job_->done.load(std::memory_order_acquire)) return false;
    static const bool profile = env::profile();
    const auto t0 = std::chrono::steady_clock::now();
    std::unique_ptr<NeighborScene> sc = std::move(neighbor_job_->scene);
    spare_indexes_.push_back(std::move(neighbor_job_->index));
    if (sc && sc->pack_rev == neighbor_pack_rev_) {
        if (sc->indoors) {
            sc->valid = true;
        } else {
            prepared_props_.merge(neighbor_job_->props);
            finish_neighbor_scene(neighbor_job_->request.area, neighbor_job_->in, neighbor_job_->terr_out,
                                  neighbor_job_->cliff_chunks, true, sc.get());
        }
        sc->used = ++neighbor_used_;
        const std::uint32_t fmap = sc->fmap_addr;
        neighbor_cache_.insert_or_assign(fmap, std::move(sc));
        if (profile) {
            const double ms =
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
            std::fprintf(stderr, "[profile] neighbor 0x%08x uploaded %.2f ms\n", fmap, ms);
        }
    }
    neighbor_job_.reset();
    return true;
}

}  // namespace log2v
