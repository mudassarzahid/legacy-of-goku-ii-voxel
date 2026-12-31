// The passes of a voxel frame, in the order they are drawn (Renderer::draw_voxel).
#include <algorithm>
#include <cmath>

#include "render/GlCommon.h"
#include "render/ModelBatches.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"
#include "render/VoxelFrame.h"

namespace log2v {
namespace {

constexpr float kActorDepthBias = 8.0f;
// Ground relief rises up to 2 px over its cell (voxel/Terrain.cpp,
// relief_depth); a foot on the base plane is that deep inside a bump.
constexpr float kReliefHeight = 2.0f;
// Normal-offset shadow bias (world px): tight on ground/actors, wider on
// self-casting actors, buildings and cliffs to avoid voxel staircase acne.
constexpr float kGroundShadowBias = 0.35f;
constexpr float kActorShadowBias = 1.60f;
constexpr float kCasterShadowBias = 2.40f;
// glPolygonOffset for props: pull eight depth units toward the camera, enough
// to settle a tie with a coplanar terrain face at any angle.
constexpr float kPropTieFactor = 0.0f;
constexpr float kPropTieUnits = -8.0f;
// Near fade at any height.
constexpr float kNearFadeAllY = -1e5f;
constexpr float kPalScaleOne[3] = {1.0f, 1.0f, 1.0f};
constexpr float kPalBiasZero[3] = {0.0f, 0.0f, 0.0f};

}  // namespace

void Renderer::draw_backdrop(VoxelFrame& f) {
    glViewport(0, 0, width_, height_);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_TRUE);
    glDisable(GL_CULL_FACE);
    glDisable(GL_BLEND);
    glClearColor(f.fog_color[0], f.fog_color[1], f.fog_color[2], 1.0f);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    if (f.day.outdoors) {
        over_clouds_ = f.outdoors && !f.vista.active() && backdrop_ != PropOverride::Backdrop::Ground && ends_in_clouds(f.world);
        draw_sky(f.camera, f.day, f.pal.bg_scale, f.pal.bg_bias);
    }
    if (relief_land_ && !heights_.indoors() && !f.vista.active()) {
        draw_parallax_relief(f.origin_x, f.origin_z, f.focus, f.camera, f.day, f.fog_color, f.pal.bg_scale,
                             f.pal.bg_bias);
    }
}

void Renderer::draw_ground(VoxelFrame& f) {
    const Vec3 eye_to_focus = f.focus - f.camera.eye;
    const float focus_dist = std::sqrt(dot(eye_to_focus, eye_to_focus));
    // From near him what stands before the lens is what he stands before.
    const float low_pitch = std::clamp((42.0f - f.cam_settings.pitch_deg) / 12.0f, 0.0f, 1.0f) * (1.0f - closeness(f.cam_settings.distance));
    f.near_hi = low_pitch > 0.0f ? std::min(112.0f, focus_dist * 0.56f) * low_pitch : 0.0f;
    f.near_lo = f.near_hi * 0.50f;
    constexpr float kNearFadeMinHeight = 4.0f;
    f.near_min_y = f.focus.y + kNearFadeMinHeight;
    f.reveal = update_reveal(f.player, f.camera.eye, f.origin_x, f.origin_z);
    f.reveal.radius *= 1.0f - closeness(f.options.camera.distance);  // near him nothing comes between
    bind_terrain_shader(f.camera.view_proj, f.camera.eye, f.fog_near, f.fog_far, f.fog_color, &f.day,
                        &f.point_lights, nullptr, f.pal.bg_faded ? f.pal.bg_bias : nullptr);
    u_terrain_reveal_.set(f.reveal);
    const bool land_below = land_->active() && !heights_.indoors() && !f.vista.active();
    if (f.world.valid() && !f.vista.active() && !space_.active && !land_below &&
        !land_->clouds && !over_clouds_ && (backdrop_ == PropOverride::Backdrop::Auto || backdrop_ == PropOverride::Backdrop::Ground) && !terrain_cpu_.nothing_beyond) {
        draw_filler_terrain(f.focus, f.origin_x, f.origin_z);
    }
    glUniform1f(u_terrain_dither_, 1.0f);
    glUniformMatrix4fv(u_terrain_shadow_matrix_, 1, GL_FALSE, &f.shadow_matrix.m[0][0]);
    glUniform1f(u_terrain_shadow_, f.shadow);
    bool terrain_near_tall = false;
    if (f.near_hi > 0.0f && f.world.valid()) {
        const float r2 = f.near_hi * f.near_hi;
        for (const TileVertex& v : terrain_cpu_.vertices) {
            if (v.y <= f.near_min_y) continue;
            const float dx = v.x - f.camera.eye.x;
            const float dy = v.y - f.camera.eye.y;
            const float dz = v.z - f.camera.eye.z;
            if (dx * dx + dy * dy + dz * dz < r2) {
                terrain_near_tall = true;
                break;
            }
        }
    }
    if (terrain_near_tall) glUniform3f(u_terrain_near_fade_, f.near_lo, f.near_hi, f.near_min_y);
    terrain_mesh_.draw();
    if (terrain_near_tall) glUniform3f(u_terrain_near_fade_, 0.0f, 0.0f, 0.0f);
    if (!f.world.valid()) return;
    bool proc_tree_near = false;
    if (f.near_hi > 0.0f) {
        const Vec3 off{-f.origin_x, 0.0f, -f.origin_z};
        for (const TreeModels::Use& u : tree_models_.used()) {
            const auto it = tree_meshes_.find(u.key);
            if (it == tree_meshes_.end() || !it->second.has_bounds) continue;
            const Vec3 bmin = it->second.lo + off, bmax = it->second.hi + off;
            if (aabb_visible(f.camera.view_proj, bmin, bmax) && f.near_lens(bmin, bmax)) {
                proc_tree_near = true;
                break;
            }
        }
    }
    if (proc_tree_near) glUniform3f(u_terrain_near_fade_, f.near_lo, f.near_hi, kNearFadeAllY);
    glUniform3f(u_terrain_offset_, -f.origin_x, 0.0f, -f.origin_z);
    draw_tree_models(u_terrain_fade_);
    glUniform3f(u_terrain_offset_, 0.0f, 0.0f, 0.0f);
    if (proc_tree_near) glUniform3f(u_terrain_near_fade_, 0.0f, 0.0f, 0.0f);
    if (!active_neighbors_.empty()) draw_neighbor_ground(f);
}

// Terrain and trees of the stitched maps next to this one.
void Renderer::draw_neighbor_ground(const VoxelFrame& f) {
    if (f.pal.bg_faded) {
        glUniform3f(u_terrain_pal_scale_, f.pal.bg_scale[0], f.pal.bg_scale[1], f.pal.bg_scale[2]);
    }
    for (const ActiveNeighbor& an : active_neighbors_) {
        const NeighborScene* nb = an.scene;
        if (!nb || !nb->valid || nb->indoors) continue;
        const Vec3 render_shift{an.world_shift.x - f.origin_x, an.world_shift.y,
                                an.world_shift.z - f.origin_z};
        const Vec3 nb_bmin = nb->lo + render_shift;
        const Vec3 nb_bmax = nb->hi + render_shift;
        if (!aabb_visible(f.camera.view_proj, nb_bmin, nb_bmax)) {
            continue;
        }
        const bool nb_near_tall =
            f.near_hi > 0.0f && nb_bmax.y > f.near_min_y && f.near_lens(nb_bmin, nb_bmax);
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D_ARRAY, nb->tiles.texture());
        const std::array<float, 3> nb_bg = nb->tiles.backdrop();
        glUniform3f(u_terrain_backdrop_, nb_bg[0], nb_bg[1], nb_bg[2]);
        glUniform3f(u_terrain_offset_,
                    render_shift.x + static_cast<float>(nb->origin_x), render_shift.y,
                    render_shift.z + static_cast<float>(nb->origin_z));
        if (nb_near_tall) glUniform3f(u_terrain_near_fade_, f.near_lo, f.near_hi, f.near_min_y);
        bind_neighbor_clip(u_terrain_clip_, &an, f.origin_x, f.origin_z);
        nb->terrain_mesh.draw();
        if (nb_near_tall) glUniform3f(u_terrain_near_fade_, 0.0f, 0.0f, 0.0f);
        if (!nb->tree_meshes.empty()) {
            glUniform3f(u_terrain_offset_, render_shift.x, render_shift.y, render_shift.z);
            for (const TreeModels::Use& u : nb->tree_models.used()) {
                const auto tit = nb->tree_meshes.find(u.key);
                if (tit == nb->tree_meshes.end()) continue;
                if (u_terrain_fade_ >= 0) glUniform1f(u_terrain_fade_, u.fade);
                tit->second.mesh->draw();
            }
            if (u_terrain_fade_ >= 0) glUniform1f(u_terrain_fade_, 1.0f);
        }
    }
    bind_neighbor_clip(u_terrain_clip_, nullptr, f.origin_x, f.origin_z);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D_ARRAY, tiles_.texture());
    const std::array<float, 3> bg_back = tiles_.backdrop();
    glUniform3f(u_terrain_backdrop_, bg_back[0], bg_back[1], bg_back[2]);
    glUniform3f(u_terrain_offset_, 0.0f, 0.0f, 0.0f);
    if (f.pal.bg_faded) glUniform3f(u_terrain_pal_scale_, -1.0f, -1.0f, -1.0f);
}

void Renderer::gather_props(VoxelFrame& f, const std::vector<PropDraw>& list, const Vec3& extra_shift, const ActiveNeighbor* owner) {
    // Drawable pixels a world px covers at distance 1 (scaled by 1 / distance).
    const float px_at_unit = static_cast<float>(height_) / (2.0f * f.camera.tan_half_fov);
    for (const PropDraw& p : list) {
        if (owner && !owner->keeps(p.x + extra_shift.x, p.y + extra_shift.y, p.z + extra_shift.z)) continue;
        const VoxMeshKey& draw_key =
            p.anim_keys.empty()
                ? p.key
                : p.anim_keys[(static_cast<std::size_t>(glow_frames_) /
                               static_cast<std::size_t>(std::max(1, p.anim_ticks))) %
                              p.anim_keys.size()];
        const auto it = prop_meshes_.find(draw_key);
        if (it == prop_meshes_.end()) continue;
        const Vec3 off{p.x + extra_shift.x - f.origin_x, p.y + extra_shift.y,
                       p.z + extra_shift.z - f.origin_z};
        const Vec3 bmin = it->second.lo + off, bmax = it->second.hi + off;
        if (p.roof && f.camera.eye.y > bmin.y) continue;
        if (!aabb_visible(f.camera.view_proj, bmin, bmax)) continue;
        bool near_dither = false;
        if (f.near_hi > 0.0f) {
            if (p.near_fade) {
                near_dither = f.near_lens(bmin, bmax);
            } else {
                near_dither = bmax.y > f.near_min_y && f.near_lens(bmin, bmax);
            }
        }
        const bool in_the_way = f.reveal.cuts(f.camera.eye, bmin, bmax);
        const GpuMesh* mesh = &it->second.mesh;
        if (prop_lod_ && it->second.has_lod) {
            const float cx = std::clamp(f.camera.eye.x, bmin.x, bmax.x) - f.camera.eye.x;
            const float cy = std::clamp(f.camera.eye.y, bmin.y, bmax.y) - f.camera.eye.y;
            const float cz = std::clamp(f.camera.eye.z, bmin.z, bmax.z) - f.camera.eye.z;
            const float dist = std::sqrt(cx * cx + cy * cy + cz * cz);
            const float voxel_px = px_at_unit * static_cast<float>(p.key.scale_x100) / 100.0f /
                                   std::max(dist, 1.0f);
            if (voxel_px < kPropLodPx) mesh = &it->second.lod_mesh;
        }
        ((p.fade < 1.0f || near_dither || in_the_way) ? f.dither_props : f.opaque_props)
            .push_back({&p, &it->second, off, near_dither, mesh});
    }
}

void Renderer::gather_props(VoxelFrame& f) {
    if (!f.world.valid()) return;
    f.opaque_props.reserve(prop_draws_.size());
    if (!prop_draws_.empty()) gather_props(f, prop_draws_, Vec3{0.0f, 0.0f, 0.0f}, nullptr);
    for (const ActiveNeighbor& an : active_neighbors_) {
        const NeighborScene* nb = an.scene;
        if (!nb || !nb->valid || nb->indoors || nb->prop_draws.empty()) continue;
        const Vec3 render_shift{an.world_shift.x - f.origin_x, an.world_shift.y,
                                an.world_shift.z - f.origin_z};
        if (!aabb_visible(f.camera.view_proj, nb->lo + render_shift, nb->hi + render_shift)) {
            continue;
        }
        gather_props(f, nb->prop_draws, an.world_shift, &an);
    }
}

void Renderer::gather_cliff(VoxelFrame& f, const CliffGpuBucket* cb, const Vec3& off, unsigned pal_tex, const ActiveNeighbor* owner) {
    bool near_dither = false;
    if (f.near_hi > 0.0f && cb->has_bounds) {
        const Vec3 bmin = cb->lo + off, bmax = cb->hi + off;
        near_dither = bmax.y > f.near_min_y && aabb_visible(f.camera.view_proj, bmin, bmax) &&
                      f.near_lens(bmin, bmax);
    }
    const bool in_the_way = cb->has_bounds && f.reveal.cuts(f.camera.eye, cb->lo + off, cb->hi + off);
    if (cb->fade < 1.0f || near_dither || in_the_way) {
        f.dither_cliffs.push_back({cb, off, pal_tex, near_dither, owner});
    } else {
        f.opaque_cliffs.push_back({cb, off, pal_tex, false, owner});
    }
}

void Renderer::gather_cliffs(VoxelFrame& f) {
    const NeighborScene* cliff_standin = nullptr;
    if (f.world.valid() && cliff_standin_fmap_ != 0) {
        const auto sit = neighbor_cache_.find(cliff_standin_fmap_);
        if (sit != neighbor_cache_.end() && sit->second->valid && !sit->second->cliff_buckets.empty() &&
            sit->second->cliff_palette_tex != 0) {
            cliff_standin = sit->second.get();
        }
    }
    const bool have_cliffs = f.world.valid() && (cliff_standin != nullptr ||
                                               (!cliff_draw_.empty() && cliff_palette_tex_));
    if (cliff_standin) {
        const Vec3 off{cliff_standin_shift_.x - f.origin_x, cliff_standin_shift_.y,
                       cliff_standin_shift_.z - f.origin_z};
        for (const CliffGpuBucket& cb : cliff_standin->cliff_buckets) {
            gather_cliff(f, &cb, off, cliff_standin->cliff_palette_tex, nullptr);
        }
    } else if (have_cliffs) {
        f.opaque_cliffs.reserve(cliff_draw_.size());
        const Vec3 off{-f.origin_x, 0.0f, -f.origin_z};
        for (const CliffGpuBucket* cb : cliff_draw_) {
            // A whole-ROM-map area holds hundreds of cliff buckets, most of
            // them behind the camera.
            if (cb->has_bounds && !aabb_visible(f.camera.view_proj, cb->lo + off, cb->hi + off)) continue;
            gather_cliff(f, cb, off, cliff_palette_tex_, nullptr);
        }
    }
    if (f.world.valid()) {
        for (const ActiveNeighbor& an : active_neighbors_) {
            const NeighborScene* nb = an.scene;
            if (!nb || !nb->valid || nb->indoors || nb->cliff_buckets.empty() || !nb->cliff_palette_tex) {
                continue;
            }
            const Vec3 off{an.world_shift.x - f.origin_x, an.world_shift.y, an.world_shift.z - f.origin_z};
            if (!aabb_visible(f.camera.view_proj, nb->lo + off, nb->hi + off)) continue;
            for (const CliffGpuBucket& cb : nb->cliff_buckets) {
                gather_cliff(f, &cb, off, nb->cliff_palette_tex, an.clipped ? &an : nullptr);
            }
        }
    }
}

void Renderer::bind_solid_program(const VoxelFrame& f, float shad, float shadow_bias, float depth_bias, const float pal_scale[3], const float pal_bias[3]) {
    mesh_opaque_shader_.use();
    glUniformMatrix4fv(u_omesh_view_proj_, 1, GL_FALSE, &f.camera.view_proj.m[0][0]);
    glUniform3f(u_omesh_offset_, 0.0f, 0.0f, 0.0f);
    glUniform3f(u_omesh_camera_, f.camera.eye.x, f.camera.eye.y, f.camera.eye.z);
    glUniform3f(u_omesh_eye_, f.camera.eye.x, f.camera.eye.y, f.camera.eye.z);
    glUniform1f(u_omesh_depth_bias_, depth_bias);
    glUniform3f(u_omesh_fog_color_, f.fog_color[0], f.fog_color[1], f.fog_color[2]);
    glUniform3fv(u_omesh_fog_zenith_, 1, fog_zenith_);
    glUniform1f(u_omesh_fog_near_, f.fog_near);
    glUniform1f(u_omesh_fog_far_, f.fog_far);
    glUniform1i(u_omesh_tex_, 0);
    glUniform1i(u_omesh_shadow_map_, 1);
    glUniformMatrix4fv(u_omesh_shadow_matrix_, 1, GL_FALSE, &f.shadow_matrix.m[0][0]);
    glUniform1f(u_omesh_shadow_, shad);
    glUniform3f(u_omesh_pal_scale_, pal_scale[0], pal_scale[1], pal_scale[2]);
    glUniform3f(u_omesh_pal_bias_, pal_bias[0], pal_bias[1], pal_bias[2]);
    upload_light_uniforms(u_omesh_light_, f.day, f.point_lights, shadow_bias);
    glActiveTexture(GL_TEXTURE0);
}

void Renderer::bind_faded_program(const VoxelFrame& f, const float pal_scale[3], const float pal_bias[3], float shadow_bias) {
    mesh_shader_.use();
    glUniformMatrix4fv(u_mesh_view_proj_, 1, GL_FALSE, &f.camera.view_proj.m[0][0]);
    glUniform3f(u_mesh_offset_, 0.0f, 0.0f, 0.0f);
    glUniform3f(u_mesh_camera_, f.camera.eye.x, f.camera.eye.y, f.camera.eye.z);
    glUniform3f(u_mesh_eye_, f.camera.eye.x, f.camera.eye.y, f.camera.eye.z);
    glUniform1f(u_mesh_depth_bias_, 0.0f);
    glUniform3f(u_mesh_fog_color_, f.fog_color[0], f.fog_color[1], f.fog_color[2]);
    glUniform3fv(u_mesh_fog_zenith_, 1, fog_zenith_);
    glUniform1f(u_mesh_fog_density_, 1.0f);
    glUniform1f(u_mesh_fog_near_, f.fog_near);
    glUniform1f(u_mesh_fog_far_, f.fog_far);
    glUniform1i(u_mesh_tex_, 0);
    glUniform1i(u_mesh_shadow_map_, 1);
    glUniformMatrix4fv(u_mesh_shadow_matrix_, 1, GL_FALSE, &f.shadow_matrix.m[0][0]);
    glUniform1f(u_mesh_shadow_, 0.0f);
    glUniform1f(u_mesh_fade_, 1.0f);
    glUniform3f(u_mesh_near_fade_, 0.0f, 0.0f, 0.0f);
    u_mesh_reveal_.set({});
    glUniform3f(u_mesh_pal_scale_, pal_scale[0], pal_scale[1], pal_scale[2]);
    glUniform3f(u_mesh_pal_bias_, pal_bias[0], pal_bias[1], pal_bias[2]);
    glUniform1i(u_mesh_lit_mode_, 1);
    upload_light_uniforms(u_mesh_light_, f.day, f.point_lights, shadow_bias);
    glActiveTexture(GL_TEXTURE0);
}

void Renderer::draw_solid(const VoxelFrame& f) {
    const bool have_dome = f.world.valid() && dome_has_mesh_ && dome_palette_tex_ != 0;
    const bool have_underside = f.world.valid() && space_.active && underside_palette_tex_ != 0;
    if (!f.opaque_cliffs.empty() || !f.opaque_props.empty() || have_dome || have_underside) {
        glEnable(GL_CULL_FACE);
        glCullFace(GL_BACK);
        bind_solid_program(f, f.day.outdoors ? f.shadow : 0.0f, kCasterShadowBias, 0.0f, f.pal.bg_scale,
                         f.pal.bg_bias);
        unsigned last_tex = 0;
        if (have_dome) {
            last_tex = dome_palette_tex_;
            glBindTexture(GL_TEXTURE_2D, last_tex);
            glUniform3f(u_omesh_offset_, -f.origin_x, 0.0f, -f.origin_z);
            dome_mesh_.draw();
        }
        if (have_underside) {
            last_tex = underside_palette_tex_;
            glBindTexture(GL_TEXTURE_2D, last_tex);
            glUniform3f(u_omesh_offset_, -f.origin_x, 0.0f, -f.origin_z);
            underside_mesh_.draw();
        }
        const ActiveNeighbor* clip_owner = nullptr;
        for (const VoxelFrame::VisCliff& vc : f.opaque_cliffs) {
            if (vc.palette_tex != last_tex) {
                last_tex = vc.palette_tex;
                glBindTexture(GL_TEXTURE_2D, last_tex);
            }
            if (vc.owner != clip_owner) {
                clip_owner = vc.owner;
                bind_neighbor_clip(u_omesh_clip_, clip_owner, f.origin_x, f.origin_z);
            }
            glUniform3f(u_omesh_offset_, vc.off.x, vc.off.y, vc.off.z);
            vc.cb->mesh->draw();
        }
        if (clip_owner) bind_neighbor_clip(u_omesh_clip_, nullptr, f.origin_x, f.origin_z);
        draw_solid_props(f, last_tex);
        glDisable(GL_CULL_FACE);
    }
}

void Renderer::draw_solid_props(const VoxelFrame& f, unsigned last_tex) {
    float last_shad = f.day.outdoors ? f.shadow : 0.0f;
    float last_glow = 0.0f;
    // A prop replaces the art it stands on, and its faces can lie in the
    // terrain's planes (a bridge deck flush with the path at its landings,
    // its sides against the channel walls): pull it a hair toward the
    // camera so it wins those ties every frame instead of z-fighting.
    glEnable(GL_POLYGON_OFFSET_FILL);
    glPolygonOffset(kPropTieFactor, kPropTieUnits);
    const auto palette = [&](unsigned tex) {
        if (tex == last_tex) return;
        last_tex = tex;
        glBindTexture(GL_TEXTURE_2D, tex);
    };
    const auto shaded = [&](bool unlit) {
        const float prop_shad = (f.day.outdoors && !unlit) ? f.shadow : 0.0f;
        if (prop_shad != last_shad) glUniform1f(u_omesh_shadow_, prop_shad);
        last_shad = prop_shad;
    };
    ModelBatches lit, unlit;
    for (const VoxelFrame::VisProp& vp : f.opaque_props) {
        const float prop_glow = (f.day.outdoors && vp.p->has_windows) ? f.window_glow : 0.0f;
        if (prop_glow <= 0.0f) {
            (vp.p->unlit ? unlit : lit).add(vp.mesh, vp.gpu->palette_tex, vp.off, std::hypot(vp.off.x - f.camera.eye.x, vp.off.z - f.camera.eye.z));
            continue;
        }
        // Its windows are its own.
        palette(vp.gpu->palette_tex);
        shaded(vp.p->unlit);
        if (prop_glow != last_glow) {
            last_glow = prop_glow;
            if (u_omesh_light_.window_glow >= 0) glUniform1f(u_omesh_light_.window_glow, last_glow);
        }
        upload_prop_windows(u_omesh_light_, *vp.p, vp.off, f.glow_time);
        glUniform3f(u_omesh_offset_, vp.off.x, vp.off.y, vp.off.z);
        vp.mesh->draw();
    }
    if (last_glow != 0.0f && u_omesh_light_.window_glow >= 0) glUniform1f(u_omesh_light_.window_glow, 0.0f);
    lit.sort();
    shaded(false);
    lit.draw(u_omesh_offset_, u_omesh_many_, palette);
    shaded(true);
    unlit.draw(u_omesh_offset_, u_omesh_many_, palette);
    glDisable(GL_POLYGON_OFFSET_FILL);
}

// What dithers away: before the lens, in the way of the player, or half gone by its art.
void Renderer::draw_faded(const VoxelFrame& f) {
    bind_faded_program(f, f.pal.bg_scale, f.pal.bg_bias, kCasterShadowBias);
    if (!f.dither_cliffs.empty() || !f.dither_props.empty()) {
        u_mesh_reveal_.set(f.reveal);
        glEnable(GL_CULL_FACE);
        glCullFace(GL_BACK);
        glUniform1f(u_mesh_alpha_cutoff_, 0.5f);
        glUniform1f(u_mesh_alpha_, 1.0f);
        if (!f.dither_cliffs.empty()) draw_faded_cliffs(f);
        draw_faded_props(f);
        glUniform3f(u_mesh_offset_, 0.0f, 0.0f, 0.0f);
        glUniform1f(u_mesh_fade_, 1.0f);
        glUniform3f(u_mesh_near_fade_, 0.0f, 0.0f, 0.0f);
        u_mesh_reveal_.set({});
        glDisable(GL_CULL_FACE);
    }
    glUniform3f(u_mesh_pal_scale_, 1.0f, 1.0f, 1.0f);
    glUniform3f(u_mesh_pal_bias_, 0.0f, 0.0f, 0.0f);
}

void Renderer::draw_faded_cliffs(const VoxelFrame& f) {
    unsigned last_ctex = 0;
    float last_cliff_shad = 0.0f;
    const ActiveNeighbor* clip_owner = nullptr;
    for (const VoxelFrame::VisCliff& vc : f.dither_cliffs) {
        if (vc.palette_tex != last_ctex) {
            last_ctex = vc.palette_tex;
            glBindTexture(GL_TEXTURE_2D, last_ctex);
        }
        if (vc.owner != clip_owner) {
            clip_owner = vc.owner;
            bind_neighbor_clip(u_mesh_clip_, clip_owner, f.origin_x, f.origin_z);
        }
        glUniform3f(u_mesh_offset_, vc.off.x, vc.off.y, vc.off.z);
        const float cliff_shad = (f.day.outdoors && vc.cb->fade >= 1.0f) ? f.shadow : 0.0f;
        if (cliff_shad != last_cliff_shad) {
            last_cliff_shad = cliff_shad;
            glUniform1f(u_mesh_shadow_, last_cliff_shad);
        }
        glUniform3f(u_mesh_near_fade_, vc.near_dither ? f.near_lo : 0.0f,
                    vc.near_dither ? f.near_hi : 0.0f, f.near_min_y);
        glUniform1f(u_mesh_fade_, vc.cb->fade);
        vc.cb->mesh->draw();
    }
    if (clip_owner) bind_neighbor_clip(u_mesh_clip_, nullptr, f.origin_x, f.origin_z);
    if (last_cliff_shad != 0.0f) glUniform1f(u_mesh_shadow_, 0.0f);
    glUniform3f(u_mesh_near_fade_, 0.0f, 0.0f, 0.0f);
    glUniform1f(u_mesh_fade_, 1.0f);
}

void Renderer::draw_faded_props(const VoxelFrame& f) {
    glEnable(GL_POLYGON_OFFSET_FILL);
    glPolygonOffset(kPropTieFactor, kPropTieUnits);
    float last_glow = 0.0f;
    float last_dither_shad = 0.0f;
    for (const VoxelFrame::VisProp& vp : f.dither_props) {
        glBindTexture(GL_TEXTURE_2D, vp.gpu->palette_tex);
        const float prop_shad =
            (f.day.outdoors && vp.p->fade >= 1.0f && !vp.p->near_fade) ? f.shadow : 0.0f;
        if (prop_shad != last_dither_shad) {
            last_dither_shad = prop_shad;
            glUniform1f(u_mesh_shadow_, last_dither_shad);
        }
        const float prop_glow = (f.day.outdoors && vp.p->has_windows) ? f.window_glow : 0.0f;
        if (prop_glow != last_glow) {
            last_glow = prop_glow;
            if (u_mesh_light_.window_glow >= 0) glUniform1f(u_mesh_light_.window_glow, last_glow);
        }
        if (prop_glow > 0.0f) upload_prop_windows(u_mesh_light_, *vp.p, vp.off, f.glow_time);
        glUniform3f(u_mesh_offset_, vp.off.x, vp.off.y, vp.off.z);
        glUniform1f(u_mesh_fade_, vp.p->fade);
        glUniform3f(u_mesh_near_fade_, vp.near_dither ? f.near_lo : 0.0f,
                    vp.near_dither ? f.near_hi : 0.0f,
                    vp.p->near_fade ? kNearFadeAllY : f.near_min_y);
        vp.mesh->draw();
    }
    if (last_dither_shad != 0.0f) glUniform1f(u_mesh_shadow_, 0.0f);
    if (last_glow != 0.0f && u_mesh_light_.window_glow >= 0) {
        glUniform1f(u_mesh_light_.window_glow, 0.0f);
    }
    glDisable(GL_POLYGON_OFFSET_FILL);
}

void Renderer::draw_actor_models(const VoxelFrame& f, const std::vector<ModelDraw>& draws, float shad, float depth_bias, float shadow_bias) {
    if (draws.empty()) return;
    glEnable(GL_CULL_FACE);
    glCullFace(GL_BACK);
    bind_solid_program(f, shad, shadow_bias, depth_bias, f.pal.obj_scale, f.pal.obj_bias);
    unsigned last_tex = 0;
    ActorFlash flash_active = ActorFlash::None;
    for (const ModelDraw& m : draws) {
        const auto it = prop_meshes_.find(m.key);
        if (it == prop_meshes_.end()) continue;
        const unsigned tex = m.palette_tex ? m.palette_tex : it->second.palette_tex;
        if (tex != last_tex) {
            last_tex = tex;
            glBindTexture(GL_TEXTURE_2D, last_tex);
        }
        if (m.flash != flash_active) {
            flash_active = m.flash;
            if (flash_active == ActorFlash::Red) {
                glUniform3f(u_omesh_pal_scale_, f.pal.obj_scale[0] * 1.12f,
                            f.pal.obj_scale[1] * 0.26f, f.pal.obj_scale[2] * 0.30f);
                glUniform3f(u_omesh_pal_bias_, f.pal.obj_bias[0] + 0.36f, f.pal.obj_bias[1],
                            f.pal.obj_bias[2] + 0.03f);
            } else if (flash_active == ActorFlash::White) {
                // the 2D glow keeps only a faint trace of the art: mostly white
                glUniform3f(u_omesh_pal_scale_, f.pal.obj_scale[0] * 0.25f,
                            f.pal.obj_scale[1] * 0.25f, f.pal.obj_scale[2] * 0.25f);
                glUniform3f(u_omesh_pal_bias_, f.pal.obj_bias[0] + 0.78f,
                            f.pal.obj_bias[1] + 0.78f, f.pal.obj_bias[2] + 0.76f);
            } else {
                glUniform3f(u_omesh_pal_scale_, f.pal.obj_scale[0], f.pal.obj_scale[1],
                            f.pal.obj_scale[2]);
                glUniform3f(u_omesh_pal_bias_, f.pal.obj_bias[0], f.pal.obj_bias[1],
                            f.pal.obj_bias[2]);
            }
        }
        glUniform3f(u_omesh_offset_, m.x, m.y, m.z);
        set_turn(u_omesh_turn_, m.turn_deg);
        it->second.mesh.draw();
    }
    set_turn(u_omesh_turn_, 0.0f);
    glDisable(GL_CULL_FACE);
    bind_faded_program(f, kPalScaleOne, kPalBiasZero, kGroundShadowBias);
    glBindTexture(GL_TEXTURE_2D, sheet_.texture());
}

void Renderer::draw_actors(const VoxelFrame& f) {
    const float vox_actor_shadow_bias = f.actors_casting ? kActorShadowBias : kGroundShadowBias;
    const float vol_actor_shadow_bias = f.actors_casting ? kCasterShadowBias : kGroundShadowBias;
    draw_actor_models(f, f.batches.model_draws_ground, f.shadow, 0.0f, kGroundShadowBias);
    glBindTexture(GL_TEXTURE_2D, sheet_.texture());
    if (!f.batches.shadows.empty()) {
        shadow_mesh_.upload(f.batches.shadows);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);
        glUniform1i(u_mesh_lit_mode_, 0);
        glUniform1f(u_mesh_alpha_cutoff_, 0.02f);
        glUniform1f(u_mesh_alpha_, f.day.outdoors ? (0.35f + 0.20f * f.day.day_brightness) : 0.55f);
        shadow_mesh_.draw();
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
    }
    // Actors clear only the ground relief their feet stand in: the ray from a
    // foot to the eye leaves a bump of height h after h / sin(elevation), so
    // the pull follows the camera's pitch and stays well under a wall's or a
    // fence's depth.
    const float elevation_sin = std::max(0.25f, -f.camera.forward.y);
    const float actor_bias = std::min(kActorDepthBias, (kReliefHeight + 0.25f) / elevation_sin);
    if (!f.batches.bodies_unlit.empty()) {
        glUniform1i(u_mesh_lit_mode_, 1);
        glUniform1f(u_mesh_alpha_cutoff_, 0.5f);
        glUniform1f(u_mesh_alpha_, 1.0f);
        glUniform1f(u_mesh_depth_bias_, actor_bias);
        glUniform1f(u_mesh_shadow_, 0.0f);
        actor_mesh_.upload(f.batches.bodies_unlit);
        actor_mesh_.draw();
    }
    draw_actor_models(f, f.batches.model_draws_unlit, 0.0f, actor_bias, kGroundShadowBias);
    if (!f.batches.bodies.empty()) {
        glUniform1i(u_mesh_lit_mode_, 1);
        glUniform1f(u_mesh_alpha_cutoff_, 0.5f);
        glUniform1f(u_mesh_alpha_, 1.0f);
        glUniform1f(u_mesh_depth_bias_, actor_bias);
        glUniform1f(u_mesh_shadow_, f.shadow);
        if (u_mesh_light_.shadow_bias >= 0) glUniform1f(u_mesh_light_.shadow_bias, vol_actor_shadow_bias);
        actor_mesh_.upload(f.batches.bodies);
        actor_mesh_.draw();
        glUniform1f(u_mesh_shadow_, 0.0f);
    }
    draw_actor_models(f, f.batches.model_draws, f.shadow, actor_bias, vox_actor_shadow_bias);
    if (!f.batches.bodies_behind.empty()) {
        glUniform1i(u_mesh_lit_mode_, 1);
        glUniform1f(u_mesh_alpha_cutoff_, 0.5f);
        glUniform1f(u_mesh_alpha_, 1.0f);
        glUniform1f(u_mesh_depth_bias_, 0.0f);
        glUniform1f(u_mesh_shadow_, f.shadow);
        if (u_mesh_light_.shadow_bias >= 0) glUniform1f(u_mesh_light_.shadow_bias, vol_actor_shadow_bias);
        actor_mesh_.upload(f.batches.bodies_behind);
        actor_mesh_.draw();
        glUniform1f(u_mesh_shadow_, 0.0f);
    }
    draw_actor_models(f, f.batches.model_draws_behind, f.shadow, 0.0f, vox_actor_shadow_bias);
    if (!f.batches.bodies_blended.empty()) {
        actor_mesh_.upload(f.batches.bodies_blended);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);
        glUniform1i(u_mesh_lit_mode_, 0);
        glUniform1f(u_mesh_alpha_cutoff_, 0.5f);
        glUniform1f(u_mesh_alpha_, 0.6f);
        glUniform1f(u_mesh_depth_bias_, kActorDepthBias);
        actor_mesh_.draw();
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
    }
}

// Glass, the player's own arms before his eyes, and energy.
void Renderer::draw_see_through(const VoxelFrame& f) {
    std::vector<GlassDraw> glass;
    for (const auto* props : {&f.opaque_props, &f.dither_props}) {
        for (const VoxelFrame::VisProp& vp : *props) {
            if (vp.mesh->has_glass()) glass.push_back({vp.mesh, vp.gpu->palette_tex, vp.off, 0.0f});
        }
    }
    for (const auto* models : {&f.batches.model_draws_unlit, &f.batches.model_draws, &f.batches.model_draws_behind}) {
        for (const ModelDraw& m : *models) {
            const auto it = prop_meshes_.find(m.key);
            if (it == prop_meshes_.end() || !it->second.mesh.has_glass()) continue;
            glass.push_back({&it->second.mesh, it->second.palette_tex, Vec3{m.x, m.y, m.z}, m.turn_deg});
        }
    }
    if (!glass.empty()) {
        bind_solid_program(f, f.day.outdoors ? f.shadow : 0.0f, kCasterShadowBias, 0.0f, f.pal.bg_scale, f.pal.bg_bias);
        draw_glass(f.camera.eye, &glass);
        bind_faded_program(f, kPalScaleOne, kPalBiasZero, kGroundShadowBias);
        glBindTexture(GL_TEXTURE_2D, sheet_.texture());
    }

    if (f.player && first_person(f.cam_settings.distance)) {
        bind_solid_program(f, 0.0f, kGroundShadowBias, 0.0f, f.pal.obj_scale, f.pal.obj_bias);
        draw_own_body(*f.player, f.camera);
        bind_faded_program(f, kPalScaleOne, kPalBiasZero, kGroundShadowBias);
        glBindTexture(GL_TEXTURE_2D, sheet_.texture());
    }
    if (!energy_.empty()) {
        energy_pass_.draw(energy_, f.camera.view_proj, f.camera.eye, f.origin_x, f.origin_z, static_cast<float>(f.snapshot.frame % 7200u), f.pal.bg_scale, f.pal.bg_bias);
        mesh_shader_.use();
        glBindTexture(GL_TEXTURE_2D, sheet_.texture());
    }
}

void Renderer::draw_light_layers(const VoxelFrame& f) {
    bool lit = false;
    for (int bg = 0; bg < 4; ++bg) {
        lit = lit || (f.world.light_layer(bg) && f.scene.layers[bg].blended);
    }
    bool nb_lit = false;
    for (const ActiveNeighbor& an : active_neighbors_) {
        if (an.scene && an.scene->valid && !an.scene->indoors && an.scene->has_light) {
            nb_lit = true;
            break;
        }
    }
    if ((lit && !terrain_cpu_.light.empty()) || nb_lit) {
        bind_terrain_shader(f.camera.view_proj, f.camera.eye, f.fog_near, f.fog_far, f.fog_color, &f.day,
                            &f.point_lights, nullptr, f.pal.bg_faded ? f.pal.bg_bias : nullptr);
        glEnable(GL_BLEND);
        glBlendFunc(GL_ONE, GL_CONSTANT_ALPHA);
        glDepthMask(GL_FALSE);
        if (lit && !terrain_cpu_.light.empty()) {
            const float eva = static_cast<float>(f.scene.blend_eva) / 16.0f;
            const float evb = static_cast<float>(f.scene.blend_evb) / 16.0f;
            glUniform2f(u_terrain_light_, eva, evb);
            glBlendColor(0.0f, 0.0f, 0.0f, evb);
            light_mesh_.draw();
        }
        if (nb_lit) {
            if (f.pal.bg_faded) {
                glUniform3f(u_terrain_pal_scale_, f.pal.bg_scale[0], f.pal.bg_scale[1], f.pal.bg_scale[2]);
            }
            for (const ActiveNeighbor& an : active_neighbors_) {
                const NeighborScene* nb = an.scene;
                if (!nb || !nb->valid || nb->indoors || !nb->has_light) continue;
                const Vec3 render_shift{an.world_shift.x - f.origin_x, an.world_shift.y,
                                        an.world_shift.z - f.origin_z};
                if (!aabb_visible(f.camera.view_proj, nb->lo + render_shift, nb->hi + render_shift)) {
                    continue;
                }
                glActiveTexture(GL_TEXTURE0);
                glBindTexture(GL_TEXTURE_2D_ARRAY, nb->tiles.texture());
                glUniform3f(u_terrain_offset_,
                            render_shift.x + static_cast<float>(nb->origin_x), render_shift.y,
                            render_shift.z + static_cast<float>(nb->origin_z));
                glUniform2f(u_terrain_light_, nb->light_eva, nb->light_evb);
                glBlendColor(0.0f, 0.0f, 0.0f, nb->light_evb);
                bind_neighbor_clip(u_terrain_clip_, &an, f.origin_x, f.origin_z);
                nb->light_mesh.draw();
            }
            bind_neighbor_clip(u_terrain_clip_, nullptr, f.origin_x, f.origin_z);
            glActiveTexture(GL_TEXTURE0);
            glBindTexture(GL_TEXTURE_2D_ARRAY, tiles_.texture());
            glUniform3f(u_terrain_offset_, 0.0f, 0.0f, 0.0f);
            if (f.pal.bg_faded) glUniform3f(u_terrain_pal_scale_, -1.0f, -1.0f, -1.0f);
        }
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
        glUniform2f(u_terrain_light_, -1.0f, 0.0f);
        mesh_shader_.use();
    }
}

}  // namespace log2v
