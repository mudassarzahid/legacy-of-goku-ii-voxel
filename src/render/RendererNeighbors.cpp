// 1-hop stitched neighbor area management: discovers adjacent outdoor maps via
// FieldAreaIndex, builds and LRU-caches their standalone terrain/cliff/prop
// scenes, aligns seam heights, and detects proximity to stitched edge exits.
#include "render/Renderer.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <optional>
#include <vector>

#include "core/Env.h"
#include "core/Hash.h"
#include "render/RendererCommon.h"
#include "core/StageClock.h"
#include "render/TerrainBuild.h"

namespace log2v {
namespace {

constexpr std::size_t kMaxCachedNeighbors = 16;
constexpr int kSeamPadTiles = 6;

// Builds a thin "known" rectangle just outside a stitched edge so frontier fade
// stays opaque right across the seam between two adjacent maps.
std::array<int, 4> seam_pad_rect(int dir, int map_w_tiles, int map_h_tiles,
                                 int walk_dx, int walk_dy, int x0, int y0, int x1, int y1) {
    // Convert walk-tile coords to world-tile coords by subtracting (walk_dx, walk_dy).
    const int wx0 = x0 - walk_dx;
    const int wy0 = y0 - walk_dy;
    const int wx1 = x1 - walk_dx;
    const int wy1 = y1 - walk_dy;
    switch (dir) {
        case 3:  // East edge
            return {map_w_tiles - walk_dx, wy0 - 4, map_w_tiles - walk_dx + kSeamPadTiles, wy1 + 4};
        case 2:  // West edge
            return {-walk_dx - kSeamPadTiles, wy0 - 4, -walk_dx, wy1 + 4};
        case 0:  // South edge
            return {wx0 - 4, map_h_tiles - walk_dy, wx1 + 4, map_h_tiles - walk_dy + kSeamPadTiles};
        case 1:  // North edge
            return {wx0 - 4, -walk_dy - kSeamPadTiles, wx1 + 4, -walk_dy};
        default:
            return {0, 0, 0, 0};
    }
}

// How much higher the terrain of map b is drawn to lie as it does beside map a. Two that
// stand on a plan are of one land, which has one zero; else his floor goes on over the seam.
float compute_seam_dy(const WorldMap& world_a, const HeightModel& hm_a,
                      const WorldMap& world_b, const HeightModel& hm_b,
                      const NeighborLink& link) {
    if (hm_a.planned() && hm_b.planned()) return 8.0f * static_cast<float>(hm_b.plan_zero() - hm_a.plan_zero() + hm_a.base() - hm_b.base());
    const float walk_ox = -static_cast<float>(world_a.walk_dx() * 8);
    const float walk_oy = -static_cast<float>(world_a.walk_dy() * 8);

    std::vector<float> diffs;
    constexpr int kSamples = 7;
    for (int i = 0; i < kSamples; ++i) {
        const float u = static_cast<float>(i + 1) / static_cast<float>(kSamples + 1);
        int ax_walk = link.seam_ax;
        int ay_walk = link.seam_ay;
        if (link.dir >= 2) {
            ay_walk = link.trig_y0 + static_cast<int>(std::lround(u * static_cast<float>(link.trig_y1 - link.trig_y0)));
        } else {
            ax_walk = link.trig_x0 + static_cast<int>(std::lround(u * static_cast<float>(link.trig_x1 - link.trig_x0)));
        }
        const int bx_walk = (link.dir >= 2) ? link.seam_bx : (ax_walk - link.off_x_px);
        const int by_walk = (link.dir >= 2) ? (ay_walk - link.off_y_px) : link.seam_by;

        const float ax_w = walk_ox + static_cast<float>(ax_walk);
        const float ay_w = walk_oy + static_cast<float>(ay_walk);
        const int atx = floor_div(static_cast<int>(std::floor(ax_w)), 8);
        const int aty = floor_div(static_cast<int>(std::floor(ay_w)), 8);
        const int btx = floor_div(bx_walk, 8);
        const int bty = floor_div(by_walk, 8);
        if (world_a.walk(atx, aty) != Walk::Open || world_b.walk(btx, bty) != Walk::Open) continue;
        if (!hm_a.inside(atx, aty) || !hm_b.inside(btx, bty)) continue;
        const float ya = hm_a.stand_point(ax_w, ay_w).y;
        const float yb = hm_b.stand_point(static_cast<float>(bx_walk), static_cast<float>(by_walk)).y;
        diffs.push_back(ya - yb);
    }
    if (!diffs.empty()) {
        std::sort(diffs.begin(), diffs.end());
        return diffs[diffs.size() / 2u];
    }
    const float ya = hm_a.stand_point(walk_ox + static_cast<float>(link.seam_ax),
                                      walk_oy + static_cast<float>(link.seam_ay)).y;
    const float yb = hm_b.stand_point(static_cast<float>(link.seam_bx),
                                      static_cast<float>(link.seam_by)).y;
    return ya - yb;
}

}  // namespace


void Renderer::set_neighbor_clip(ActiveNeighbor* an) {
    const NeighborLink& l = an->link;
    an->clipped = l.clipped();
    if (!an->clipped) return;
    // The span is in the linking map's walk px; its origin lies the link's
    // offset before the neighbour's, whose art row is z - y (z on a plan).
    constexpr float kOpen = 1.0e7f;
    const float lo = static_cast<float>(l.clip_lo), hi = static_cast<float>(l.clip_hi);
    if (l.dir >= 2) {
        const float row0 = an->world_shift.z - an->scene->heights.depth_shift_px(an->world_shift.y) -
                           static_cast<float>(l.off_y_px);
        an->clip = {-kOpen, kOpen, row0 + lo, row0 + hi};
    } else {
        const float x0 = an->world_shift.x - static_cast<float>(l.off_x_px);
        an->clip = {x0 + lo, x0 + hi, -kOpen, kOpen};
    }
}

void Renderer::bind_neighbor_clip(const ClipUniforms& loc, const ActiveNeighbor* an, float origin_x,
                                  float origin_z) {
    const bool on = an && an->clipped;
    if (on) {
        glUniform4f(loc.box, an->clip[0] - origin_x, an->clip[1] - origin_x, an->clip[2] - origin_z,
                    an->clip[3] - origin_z);
        glUniform1f(loc.lean, an->scene->heights.planned() ? 0.0f : 1.0f);
    } else {
        glUniform4f(loc.box, 0.0f, 0.0f, 0.0f, 0.0f);
    }
    for (GLenum i = 0; i < 4; ++i) {
        if (on) {
            glEnable(GL_CLIP_DISTANCE0 + i);
        } else {
            glDisable(GL_CLIP_DISTANCE0 + i);
        }
    }
}

void Renderer::clear_neighbors() {
    drop_neighbor_job();
    forget_foresight();
    rooms_.clear();
    cliff_standin_fmap_ = 0;
    neighbor_cache_.clear();
    active_neighbors_.clear();
    current_links_.clear();
    stitched_rects_.clear();
    standing_.clear();
    current_area_fmap_ = 0;
}

void Renderer::enter_neighbor_area(const AreaSpec& cur, const WorldMap& world,
                                   const std::vector<ActiveNeighbor>& previous) {
    const std::uint32_t left = current_area_fmap_;
    const std::vector<NeighborLink> left_links = std::move(current_links_);
    current_area_fmap_ = cur.fmap_addr;
    current_links_ = links_of(cur, world.came_from());
    beyond_dy_.clear();
    for (const ActiveNeighbor& an : previous) {
        if (left != 0 && !an.beyond) beyond_dy_[an.link.neighbor_fmap] = an.seam_dy;
    }
    if (left == 0) return;
    // Walked across a seam onto a map linked to the one left: a point of the
    // area left lies at its own world px less that map's shift (into the left
    // area's world) less the new walk origin. The link alone places it when
    // the map was not drawn yet (its scene still building).
    const auto drawn = std::find_if(previous.begin(), previous.end(), [&cur](const ActiveNeighbor& an) {
        return !an.beyond && an.link.neighbor_fmap == cur.fmap_addr;
    });
    const auto link = std::find_if(left_links.begin(), left_links.end(),
                                   [&cur](const NeighborLink& l) { return l.neighbor_fmap == cur.fmap_addr; });
    if (drawn == previous.end() && link == left_links.end()) return;
    float shift_x = 0.0f, shift_z = 0.0f;
    if (drawn != previous.end()) {
        shift_x = drawn->world_shift.x;
        shift_z = drawn->world_shift.z - drawn->scene->heights.depth_shift_px(drawn->seam_dy);
    } else {
        shift_x = static_cast<float>(link->off_x_px - 8 * links_walk_dx_);
        shift_z = static_cast<float>(link->off_y_px - 8 * links_walk_dy_);
    }
    handoff_.valid = true;
    handoff_.area = world.area();
    handoff_.art_x = -shift_x - 8.0f * static_cast<float>(world.walk_dx());
    handoff_.art_y = -shift_z - 8.0f * static_cast<float>(world.walk_dy());
    // The map just left lies behind the walker: it builds first.
    std::stable_partition(current_links_.begin(), current_links_.end(),
                          [left](const NeighborLink& l) { return l.neighbor_fmap == left; });
}

void Renderer::note_standing(const std::vector<ActorDraw>& actors, const WorldMap& world) {
    if (current_area_fmap_ == 0 || !world.has_walk()) return;
    std::vector<LeftStanding>& here = standing_[current_area_fmap_];
    here.clear();
    for (const ActorDraw& a : actors) {
        if (!a.fixture || !a.model || a.player || a.ground_pad) continue;
        const float fx = a.seen_x + static_cast<float>(world.camera_x()), fy = a.seen_y + static_cast<float>(world.camera_y());
        const StandPoint ground = heights_.stand_point(fx, fy);
        here.push_back({a.model_key, a.model, fx + 8.0f * static_cast<float>(world.walk_dx()), fy + 8.0f * static_cast<float>(world.walk_dy()),
                        a.x - fx, a.y - ground.y, a.z - ground.z, a.turn_deg});
    }
}

StandPoint Renderer::stand_on_land(const WorldMap& world, float fx, float fy) const {
    // A map's walk map, art px of its world.
    struct Bounds {
        float x0 = 0, y0 = 0, x1 = 0, y1 = 0;
        // The row a foot stands in is the one its last pixel is drawn in (HeightModel::stand_point).
        bool hold(float x, float y) const { return x >= x0 && x < x1 && y - 1.0f >= y0 && y - 1.0f < y1; }
    };
    const auto bounds = [this](const WorldMap& map) {
        const AreaSpec* spec = map.has_walk() ? area_index_.find(map.rom_map()) : nullptr;
        const float x0 = -8.0f * static_cast<float>(map.walk_dx()), y0 = -8.0f * static_cast<float>(map.walk_dy());
        return spec ? Bounds{x0, y0, x0 + static_cast<float>(spec->map_w), y0 + static_cast<float>(spec->map_h)} : Bounds{};
    };
    const Bounds own = bounds(world);
    if (current_links_.empty() || own.x1 <= own.x0 || own.hold(fx, fy)) return heights_.actor_stand_point(fx, fy);
    for (const ActiveNeighbor& an : active_neighbors_) {
        const float nx = fx - an.world_shift.x, ny = fy - (an.world_shift.z - heights_.depth_shift_px(an.seam_dy));
        if (!an.scene || !bounds(an.scene->world).hold(nx, ny)) continue;
        const StandPoint there = an.scene->heights.actor_stand_point(nx, ny);
        return {there.y + an.world_shift.y, there.z + an.world_shift.z};
    }
    const float cx = std::clamp(fx, own.x0, own.x1 - 1.0f), cy = std::clamp(fy, own.y0 + 1.0f, own.y1);
    const StandPoint last = heights_.actor_stand_point(cx, cy);
    return {last.y, last.z + fy - cy};
}

void Renderer::draw_left_standing(float origin_x, float origin_z, ActorBatches* out) {
    for (const ActiveNeighbor& an : active_neighbors_) {
        if (!an.scene) continue;
        const auto left = standing_.find(an.scene->fmap_addr);
        if (left == standing_.end() || left->first == current_area_fmap_) continue;
        for (LeftStanding& s : left->second) {
            if (!ensure_vox_gpu(*s.model->model, s.model->scale, s.model->facing_deg, &s.key)) continue;
            const float fx = s.at_x - 8.0f * static_cast<float>(an.scene->world.walk_dx());
            const float fy = s.at_y - 8.0f * static_cast<float>(an.scene->world.walk_dy());
            const StandPoint ground = an.scene->heights.stand_point(fx, fy);
            out->model_draws.push_back({s.key, fx + s.off_x + an.world_shift.x + s.model->offset[0] - origin_x,
                                        ground.y + s.off_y + an.world_shift.y + s.model->offset[1],
                                        ground.z + s.off_z + an.world_shift.z + s.model->offset[2] - origin_z, ActorFlash::None, s.turn_deg});
        }
    }
}

bool Renderer::ends_in_clouds(const WorldMap& world) const {
    return !land_->active() && !space_.active && !world.edge_filled() && plans_ && plans_->has(world.rom_map());
}

void Renderer::prepare_neighbor_links(const FrameSnapshot& snapshot, const Scene& scene,
                                      const WorldMap& world, const RenderOptions& options) {
    if (!options.stitch_maps || !world.valid() || !world.has_walk() || !scene.memory.found ||
        !snapshot.rom || snapshot.rom_size < 0x1000u) {
        stitched_rects_.clear();
        current_area_fmap_ = 0;
        return;
    }
    const std::uint64_t pack_rev = assets_ ? assets_->revision() : 0;
    if (pack_rev != neighbor_pack_rev_) {
        drop_neighbor_job();
        forget_foresight();
        cliff_standin_fmap_ = 0;
        neighbor_cache_.clear();
        neighbor_pack_rev_ = pack_rev;
    }
    if (!area_index_.init(snapshot.rom, snapshot.rom_size)) return;
    const AreaSpec* cur = area_index_.identify(scene.memory);
    if (!cur) {
        stitched_rects_.clear();
        current_area_fmap_ = 0;
        return;
    }
    if (cur->fmap_addr != current_area_fmap_) enter_neighbor_area(*cur, world, active_neighbors_);
    links_walk_dx_ = world.walk_dx();
    links_walk_dy_ = world.walk_dy();
    stitched_rects_ = seam_boxes(current_links_, world, area_index_, rooms_, ends_in_clouds(world));
}

void Renderer::update_neighbors(const FrameSnapshot& snapshot, const Scene& scene,
                                const WorldMap& world, const ResolvedPalette& pal,
                                const RenderOptions& options, bool defer_builds) {
    StageClock stages("neighbours", 4.0);
    const std::vector<ActiveNeighbor> previous = std::move(active_neighbors_);
    active_neighbors_.clear();
    if (!options.stitch_maps || !world.valid() || !world.has_walk() || !scene.memory.found ||
        !snapshot.rom || snapshot.rom_size < 0x1000u || heights_.indoors()) {
        stitched_rects_.clear();
        current_area_fmap_ = 0;
        return;
    }

    const std::uint64_t pack_rev = assets_ ? assets_->revision() : 0;
    if (pack_rev != neighbor_pack_rev_) {
        drop_neighbor_job();
        forget_foresight();
        cliff_standin_fmap_ = 0;
        neighbor_cache_.clear();
        neighbor_pack_rev_ = pack_rev;
    }
    pump_neighbor_build();
    stages.mark("uploads");

    if (!area_index_.init(snapshot.rom, snapshot.rom_size)) return;
    const AreaSpec* cur = area_index_.identify(scene.memory);
    if (!cur) {
        stitched_rects_.clear();
        current_area_fmap_ = 0;
        return;
    }

    if (cur->fmap_addr != current_area_fmap_) enter_neighbor_area(*cur, world, previous);
    observed_bg_mask_[cur->fmap_addr] = static_cast<std::uint8_t>((scene.dispcnt >> 8) & 0x0Fu);
    links_walk_dx_ = world.walk_dx();
    links_walk_dy_ = world.walk_dy();

    const float walk_ox = -static_cast<float>(world.walk_dx() * 8);
    const float walk_oz = -static_cast<float>(world.walk_dy() * 8);
    const std::uint8_t* pal_512 = pal.from_rom ? pal.master.data() : snapshot.palette.data();

    // A stitched neighbour's own links (for the maps beyond it), solved once
    // an area.
    auto beyond_links = [this](const AreaSpec& via) -> const std::vector<NeighborLink>& {
        auto it = beyond_links_.find(via.fmap_addr);
        if (it == beyond_links_.end()) it = beyond_links_.emplace(via.fmap_addr, area_index_.neighbors(via)).first;
        return it->second;
    };

    // A map's scene from the cache, built off the render thread when async (one
    // in flight at a time, deferred when the active terrain just rebuilt). A
    // full cache drops the one used longest ago, never one drawn this frame or
    // standing in for active cliffs.
    const std::uint64_t used_before = neighbor_used_;
    int built_this_frame = 0;
    auto evict_oldest = [&]() -> bool {
        if (neighbor_cache_.size() < kMaxCachedNeighbors) return true;
        std::uint32_t oldest_key = 0;
        std::uint64_t oldest_used = used_before + 1;
        for (const auto& [k, v] : neighbor_cache_) {
            if (k == cliff_standin_fmap_) continue;
            if (v->used < oldest_used) {
                oldest_used = v->used;
                oldest_key = k;
            }
        }
        if (!oldest_key) return false;
        neighbor_cache_.erase(oldest_key);
        return true;
    };
    auto scene_for = [&](const AreaSpec& spec, int focus_tx, int focus_ty,
                         unsigned seam_edges, bool exact_seams = true) -> NeighborScene* {
        const auto mit = observed_bg_mask_.find(spec.fmap_addr);
        const std::uint8_t want_mask = mit != observed_bg_mask_.end() ? mit->second : 0xFFu;
        auto it = neighbor_cache_.find(spec.fmap_addr);
        const bool cached_valid = it != neighbor_cache_.end() && it->second->pack_rev == pack_rev &&
                                  it->second->bg_mask == want_mask;
        // All four sides are solid where the ground ends over the clouds or
        // is filled past its edge; elsewhere only the stitched ones.
        const unsigned want_seams = world.edge_filled() || ends_in_clouds(world) ? 0xFu : seam_edges;
        const bool seam_ok = cached_valid &&
                             (exact_seams ? it->second->seam_edges == want_seams
                                          : (it->second->seam_edges & want_seams) == want_seams) &&
                             (it->second->indoors || it->second->heights.overlook() == land_->active());
        if (!seam_ok) {
            std::vector<std::array<int, 4>> nb_seams;
            const int nb_tw = spec.map_w / 8;
            const int nb_th = spec.map_h / 8;
            for (int dir = 0; dir < 4; ++dir) {
                if (want_seams & (1u << dir)) {
                    nb_seams.push_back(seam_pad_rect(dir, nb_tw, nb_th, 0, 0, 0, 0, nb_tw, nb_th));
                }
            }
            if (terrain_async_) {
                if (!defer_builds && built_this_frame == 0 && !neighbor_job_) {
                    if (it != neighbor_cache_.end() || evict_oldest()) {
                        if (start_neighbor_build(spec, nb_seams, focus_tx, focus_ty, want_seams,
                                                 pal_512, options.terrain, want_mask)) {
                            ++built_this_frame;
                        }
                    }
                }
                if (cached_valid) {
                    NeighborScene* nb = it->second.get();
                    nb->used = ++neighbor_used_;
                    return nb;
                }
                return nullptr;
            }
            if (it == neighbor_cache_.end() && !evict_oldest()) return nullptr;
            auto scene_ptr = std::make_unique<NeighborScene>();
            build_neighbor_scene(spec, nb_seams, focus_tx, focus_ty, pal_512,
                                 options.terrain, scene_ptr.get(), false, want_mask);
            scene_ptr->seam_edges = want_seams;
            it = neighbor_cache_.insert_or_assign(spec.fmap_addr, std::move(scene_ptr)).first;
            ++built_this_frame;
        }
        NeighborScene* nb = it->second.get();
        nb->used = ++neighbor_used_;
        return nb;
    };

    // The seams of a stitched map: to the one it lies beside and to any drawn beyond it.
    auto seams_of = [&beyond_links](const NeighborLink& link, const AreaSpec& map, const WorldMap& beside) {
        unsigned edges = 1u << (link.dir ^ 1);
        for (const WorldMap::BeyondMap& b : beside.beyond_maps()) {
            if (b.via != link.neighbor_fmap) continue;
            for (const NeighborLink& l : beyond_links(map)) {
                if (l.neighbor_fmap == b.fmap) edges |= 1u << l.dir;
            }
        }
        return edges;
    };

    int fx0 = 0, fy0 = 0, fx1 = 0, fy1 = 0;
    const bool has_fill_box = world.fill_box(&fx0, &fy0, &fx1, &fy1);

    for (const NeighborLink& link : current_links_) {
        const AreaSpec* nb_spec = area_index_.find(link.neighbor_fmap);
        if (!nb_spec) continue;
        const int hx = -world.walk_dx() + floor_div(link.off_x_px, 8);
        const int hy = -world.walk_dy() + floor_div(link.off_y_px, 8);
        const int hx1 = hx + nb_spec->map_w / 8;
        const int hy1 = hy + nb_spec->map_h / 8;
        // Its seams, and any side abutted by the active area's edge fill (so neither side
        // dithers holes where an offset neighbour meets the fill).
        unsigned seam_edges = seams_of(link, *nb_spec, world);
        if (has_fill_box) {
            if (hy > fy0 && hy <= fy1 && hx < fx1 && hx1 > fx0) seam_edges |= 1u << 1;
            if (hy1 >= fy0 && hy1 < fy1 && hx < fx1 && hx1 > fx0) seam_edges |= 1u << 0;
            if (hx > fx0 && hx <= fx1 && hy < fy1 && hy1 > fy0) seam_edges |= 1u << 2;
            if (hx1 >= fx0 && hx1 < fx1 && hy < fy1 && hy1 > fy0) seam_edges |= 1u << 3;
        }
        NeighborScene* nb = scene_for(*nb_spec, link.seam_bx / 8, link.seam_by / 8, seam_edges);
        if (nb && nb->indoors) rooms_.insert(link.neighbor_fmap);
        if (!nb || !nb->valid || nb->indoors) continue;

        const float dy = compute_seam_dy(world, heights_, nb->world, nb->heights, link);
        ActiveNeighbor an;
        an.link = link;
        an.scene = nb;
        an.seam_dy = dy;
        an.world_shift = {walk_ox + static_cast<float>(link.off_x_px), dy,
                          walk_oz + static_cast<float>(link.off_y_px) + heights_.depth_shift_px(dy)};
        set_neighbor_clip(&an);
        if (env::flag("LOG2V_DEBUG_NEIGHBORS")) {
            std::fprintf(stderr,
                         "[neighbor] cur=(%d,%d)v%d fmap=0x%08x -> nb=(%d,%d)v%d fmap=0x%08x dir=%d "
                         "off=(%d,%d) seam_dy=%.1f base_y=%.1f props=%zu cliffs=%zu trees=%zu\n",
                         cur->region, cur->sub, cur->variant, cur->fmap_addr, nb_spec->region,
                         nb_spec->sub, nb_spec->variant, nb_spec->fmap_addr, link.dir,
                         link.off_x_px, link.off_y_px, dy, nb->base_y, nb->prop_draws.size(),
                         nb->cliff_buckets.size(), nb->tree_meshes.size());
        }
        active_neighbors_.push_back(an);
    }

    stages.mark("beside");
    // Past the map walked in from, its own neighbours stand where the view
    // showed them before the crossing, on that map's level.
    for (const WorldMap::BeyondMap& b : world.beyond_maps()) {
        const auto via = std::find_if(active_neighbors_.begin(), active_neighbors_.end(),
                                      [&b](const ActiveNeighbor& an) {
                                          return !an.beyond && an.link.neighbor_fmap == b.via;
                                      });
        const AreaSpec* via_spec = area_index_.find(b.via);
        const AreaSpec* spec = area_index_.find(b.fmap);
        if (via == active_neighbors_.end() || !via_spec || !spec) continue;
        const std::vector<NeighborLink>& via_links = beyond_links(*via_spec);
        const auto link = std::find_if(via_links.begin(), via_links.end(),
                                       [&b](const NeighborLink& l) { return l.neighbor_fmap == b.fmap; });
        if (link == via_links.end()) continue;
        const float via_dy = via->seam_dy;
        const NeighborScene* via_scene = via->scene;
        unsigned seam_edges = 1u << (link->dir ^ 1);
        // A second-hop map touching this one needs an opaque seam here too.
        const int x = b.x0 + world.walk_dx(), y = b.y0 + world.walk_dy();
        if (y + spec->map_h / 8 == 0) seam_edges |= 1u << 0;
        if (y == cur->map_h / 8) seam_edges |= 1u << 1;
        if (x + spec->map_w / 8 == 0) seam_edges |= 1u << 3;
        if (x == cur->map_w / 8) seam_edges |= 1u << 2;
        NeighborScene* nb = scene_for(*spec, link->seam_bx / 8, link->seam_by / 8, seam_edges, false);
        if (nb && nb->indoors) rooms_.insert(b.fmap);
        if (!nb || !nb->valid || nb->indoors) continue;
        auto dy_it = beyond_dy_.find(b.fmap);
        if (dy_it == beyond_dy_.end()) {
            dy_it = beyond_dy_.emplace(b.fmap, compute_seam_dy(via_scene->world, via_scene->heights,
                                                               nb->world, nb->heights, *link)).first;
        }
        ActiveNeighbor an;
        an.link = *link;
        an.scene = nb;
        an.beyond = true;
        an.seam_dy = via_dy + dy_it->second;
        an.world_shift = {8.0f * static_cast<float>(b.x0), an.seam_dy,
                          8.0f * static_cast<float>(b.y0) + heights_.depth_shift_px(an.seam_dy)};
        set_neighbor_clip(&an);
        active_neighbors_.push_back(an);
    }
    stages.mark("beyond");
    std::uint64_t cast = 0;
    for (const ActiveNeighbor& an : active_neighbors_) {
        cast = hash_bytes(&an.world_shift, sizeof an.world_shift, cast ^ an.scene->serial);
    }
    if (std::exchange(neighbors_cast_, cast) != cast) ++shadow_scene_gen_;

    // The edges toward them stay solid while their scenes are still being built.
    stitched_rects_ = seam_boxes(current_links_, world, area_index_, rooms_, ends_in_clouds(world));

    // Pre-cache the active area before the walker crosses a stitched exit so
    // it is an instant cache hit (0 ms) once it becomes the map behind him.
    if (terrain_async_ && !defer_builds && built_this_frame == 0 && !active_neighbors_.empty() &&
        near_stitched_exit(scene)) {
        const auto cur_it = neighbor_cache_.find(cur->fmap_addr);
        if (cur_it == neighbor_cache_.end() || cur_it->second->pack_rev != pack_rev) {
            unsigned cur_seams = 0;
            for (const NeighborLink& l : current_links_) cur_seams |= 1u << l.dir;
            int ftx = cur->map_w / 16, fty = cur->map_h / 16;
            if (scene.memory.has_player) {
                ftx = (scene.memory.walk_x + scene.memory.player.x + scene.memory.player.w / 2) / 8;
                fty = (scene.memory.walk_y + scene.memory.player.y + scene.memory.player.h) / 8;
            }
            scene_for(*cur, ftx, fty, cur_seams);
        }
    }

    // Then those the map he is about to enter is stitched to, so that they stand round it from
    // the first frame on.
    const auto next = terrain_async_ && !world.edge_filled() ? prepared_ahead() : std::nullopt;
    for (std::size_t i = 0; next && i < next->links->size() && !defer_builds && built_this_frame == 0 && !neighbor_job_; ++i) {
        const NeighborLink& link = (*next->links)[i];
        const AreaSpec* spec = area_index_.find(link.neighbor_fmap);
        if (spec && !rooms_.contains(link.neighbor_fmap)) scene_for(*spec, link.seam_bx / 8, link.seam_by / 8, seams_of(link, *spec, *next->world));
    }
}

void Renderer::update_neighbor_animations(const FrameSnapshot& snapshot) {
    if (active_neighbors_.empty()) return;
    for (const ActiveNeighbor& an : active_neighbors_) {
        auto it = neighbor_cache_.find(an.link.neighbor_fmap);
        if (it == neighbor_cache_.end()) continue;
        NeighborScene& nb = *it->second;
        if (!nb.valid || nb.indoors || nb.tile_anims.empty()) continue;
        for (std::size_t k = 0; k < nb.tile_anims.size(); ++k) {
            const AreaTileAnim& anim = nb.tile_anims[k];
            if (anim.frames.size() < 2u || anim.ntiles == 0u) continue;
            const std::size_t byte_len = static_cast<std::size_t>(anim.ntiles) * 64u;
            const std::size_t vram_off = static_cast<std::size_t>(anim.vram_slot) * 64u;
            std::uint32_t chosen = 0u;
            bool synced = false;
            // Lock phase directly to the active area's live VRAM when both areas
            // share the same animated tile sequence in the same VRAM slots.
            if (vram_off + byte_len <= snapshot.vram.size()) {
                const std::uint8_t* live = snapshot.vram.data() + vram_off;
                for (std::size_t fi = 0; fi < anim.frames.size(); ++fi) {
                    if (anim.frames[fi].pixels.size() == byte_len &&
                        std::memcmp(anim.frames[fi].pixels.data(), live, byte_len) == 0) {
                        chosen = static_cast<std::uint32_t>(fi);
                        synced = true;
                        break;
                    }
                }
            }
            if (!synced) {
                std::uint64_t total = 0;
                for (const AreaTileAnim::Frame& fr : anim.frames) total += fr.duration;
                if (total > 0) {
                    std::uint64_t t = static_cast<std::uint64_t>(glow_frames_) % total;
                    for (std::size_t fi = 0; fi < anim.frames.size(); ++fi) {
                        if (t < anim.frames[fi].duration) {
                            chosen = static_cast<std::uint32_t>(fi);
                            break;
                        }
                        t -= anim.frames[fi].duration;
                    }
                }
            }
            if (chosen != nb.anim_frame[k]) {
                nb.anim_frame[k] = chosen;
                nb.tiles.update_raw_tiles(anim.vram_slot, anim.ntiles,
                                          anim.frames[chosen].pixels.data(), nb.palette.data());
            }
        }
    }
}

void Renderer::stitched_follow_shift(const Scene& scene, bool crossed, int frames, float* dx, float* dy) {
    constexpr float kHoldX = 112.0f, kHoldY = 80.0f;  // his place on the screen of a camera at rest
    *dx = 0.0f;
    *dy = 0.0f;
    const FieldMemory& mem = scene.memory;
    if (!scene.field || !mem.found || !mem.has_player || current_area_fmap_ == 0) return;
    const AreaSpec* cur = area_index_.find(current_area_fmap_);
    if (!cur) return;
    std::array<bool, 4> stitched{};  // south, north, west, east
    for (const NeighborLink& l : current_links_) {
        const auto it = neighbor_cache_.find(l.neighbor_fmap);
        if (l.dir < 4 && !heights_.indoors() && (it == neighbor_cache_.end() || !it->second->indoors)) stitched[l.dir] = true;
    }
    EdgeFollow::Axis x{static_cast<float>(mem.walk_x), static_cast<float>(cur->map_w - kScreenWidth), 0, stitched[2], stitched[3]};
    EdgeFollow::Axis y{static_cast<float>(mem.walk_y), static_cast<float>(cur->map_h - kScreenHeight), 0, stitched[1], stitched[0]};
    if (mem.motion.valid) {
        x.place = static_cast<float>(mem.motion.pos_x) / 256.0f;
        y.place = static_cast<float>(mem.motion.pos_y) / 256.0f;
    } else {
        x.place = static_cast<float>(mem.walk_x + mem.player.x) + static_cast<float>(mem.player.w) * 0.5f - 8.0f;
        y.place = static_cast<float>(mem.walk_y + mem.player.y + mem.player.h) - 8.0f;
    }
    if (crossed) {
        follow_x_.cross(view_x_ + handoff_.art_x, x.camera + static_cast<float>(kScreenWidth) * 0.5f);
        follow_y_.cross(view_y_ + handoff_.art_y, y.camera + static_cast<float>(kScreenHeight) * 0.5f);
    }
    *dx = follow_x_.follow(x, kHoldX, frames);
    *dy = follow_y_.follow(y, kHoldY, frames);
}

bool Renderer::near_stitched_exit(const Scene& scene) const {
    // The ROM's links, not the neighbour scenes drawn: one still building
    // (a map just entered, a pack reload) must not let the game's fade and
    // load through as a black screen.
    if (heights_.indoors() || current_links_.empty() || !scene.field || !scene.memory.found) {
        return false;
    }
    // The game's walker (FieldMemory::player), else the actor nearest the
    // screen centre: by a map's edge the game's camera stops, so the walker
    // stands off the centre and an NPC can stand nearer it.
    int px = 0, py = 0;
    const FieldMemory& mem = scene.memory;
    if (mem.has_player) {
        px = mem.walk_x + mem.player.x + mem.player.w / 2;
        py = mem.walk_y + mem.player.y + mem.player.h - 4;
    } else {
        const Sprite* player = nullptr;
        float best_d2 = 1e9f;
        for (const Sprite& s : scene.sprites) {
            if (s.role != SpriteRole::Actor) continue;
            const float cx = static_cast<float>(s.x) + static_cast<float>(s.w) * 0.5f - kScreenWidth * 0.5f;
            const float cy = static_cast<float>(s.y) + static_cast<float>(s.h) * 0.5f - kScreenHeight * 0.5f;
            const float d2 = cx * cx + cy * cy;
            if (d2 < best_d2) {
                best_d2 = d2;
                player = &s;
            }
        }
        if (!player) return false;
        px = mem.walk_x + player->x + player->w / 2;
        py = mem.walk_y + player->y + player->h - 4;
    }
    // The trigger box is the game's own. From so far off he takes a second at a run, for the map he
    // leaves to be built as a neighbour.
    constexpr int kMargin = 160;
    for (const NeighborLink& l : current_links_) {
        const auto it = neighbor_cache_.find(l.neighbor_fmap);
        if (it != neighbor_cache_.end() && it->second->indoors) continue;
        if (px >= l.trig_x0 - kMargin && px <= l.trig_x1 + kMargin &&
            py >= l.trig_y0 - kMargin && py <= l.trig_y1 + kMargin) {
            return true;
        }
    }
    return false;
}

const NeighborLink* Renderer::stitched_exit(const Scene& scene) const {
    const FieldPlayerMotion& m = scene.memory.motion;
    if (heights_.indoors() || !m.valid) return nullptr;
    const int x = m.pos_x >> 8, y = m.pos_y >> 8;
    for (const NeighborLink& l : current_links_) {
        const auto it = neighbor_cache_.find(l.neighbor_fmap);
        if (!l.outgoing || l.dir != m.facing || (it != neighbor_cache_.end() && it->second->indoors)) continue;
        if (x < l.trig_x1 && x + m.size_w > l.trig_x0 && y < l.trig_y1 && y + m.size_h > l.trig_y0) return &l;
    }
    return nullptr;
}

}  // namespace log2v
