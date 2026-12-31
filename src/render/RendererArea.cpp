// A whole ROM area drawn on its own, from the cartridge alone (app/AreaCatalog, make regress).
//
// Two orthographic cameras, both fixed by the map alone, so a picture that
// moved is a solve or a mesh that changed, never the camera:
// - Angled (the default): from the south-east, kAngledYaw round and
//   kAngledPitch down, so the sides of cliffs, trees, houses and props show.
// - Oblique: the game's own projection. The field is drawn so that world
//   (x, y, z) lands at art (x, z - y); a camera pitched 45 degrees sees
//   (x, (z - y) / sqrt 2) and the image stretches its rows by sqrt 2 back, so
//   a pixel of the render lies over the same pixel of the 2D map.
#include "render/Renderer.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>

#include "core/Png.h"
#include "render/GlCommon.h"

namespace log2v {
namespace {

// Rows above the map's top edge a tree crown or a roof can reach into, and
// below its bottom edge for the faces' feet: margins of the picture.
constexpr int kTopMarginPx = 64;
constexpr int kBottomMarginPx = 8;
// GL renderbuffers reach 16384 on every Mac; the biggest map (the 512x416
// world overview) still fits at 2x.
constexpr int kMaxImagePx = 8192;
// The angled camera looks this far down. Low enough that a 4-tile cliff face
// is about as tall on screen as its top is deep, high enough that a tree does
// not hide the ground behind it.
constexpr float kAngledPitch = 38.0f;
// Above the highest ground: a crown or a roof reaches this far up (world px).
constexpr float kModelHeadroom = 192.0f;

}  // namespace

bool Renderer::render_rom_area(const AreaSpec& area, const std::uint8_t* palette_512, const AreaView& how,
                               const std::string& path, std::string* note) {
    const int tw = area.map_w / 8, th = area.map_h / 8;
    if (tw <= 0 || th <= 0) {
        *note = "no map";
        return false;
    }
    int scale = std::clamp(how.scale, 1, 8);

    NeighborScene scene;
    TerrainConfig cfg;
    // Geometry and relief over the whole map: the picture is judged at any spot.
    cfg.mesh_radius = std::max(tw, th) + 8;
    cfg.relief_radius = cfg.mesh_radius;
    // Pad the frontier for a sharp silhouette. There is no adjacent map
    // here, so the supports that hide gaps between maps would hang in space.
    cfg.seam_skirts = false;
    const std::vector<std::array<int, 4>> pads = {
        {-8, -8, tw + 8, 0}, {-8, th, tw + 8, th + 8}, {-8, -8, 0, th + 8}, {tw, -8, tw + 8, th + 8}};
    build_neighbor_scene(area, pads, tw / 2, th / 2, palette_512, cfg, &scene, true);
    if (!scene.valid) {
        *note = "the area did not build";
        return false;
    }

    Mat4 view_proj = Mat4::identity();
    Vec3 eye{};
    int img_w = 0, img_h = 0;
    if (how.angled) {
        // The map's box: its ground from the lowest level to the highest, and
        // the models standing on that.
        int top = 0;
        for (int wy = 0; wy < th; ++wy) {
            for (int wx = 0; wx < tw; ++wx) {
                if (scene.heights.inside(wx, wy)) top = std::max(top, static_cast<int>(scene.heights.at(wx, wy).lift));
            }
        }
        const float y_lo = scene.base_y - 16.0f;
        const float y_hi = scene.base_y + static_cast<float>(top * 8) + kModelHeadroom;
        const float z_hi = static_cast<float>(area.map_h) + static_cast<float>(top * 8);
        const float yaw = how.yaw_deg * 3.14159265f / 180.0f, pitch = kAngledPitch * 3.14159265f / 180.0f;
        Vec3 target{static_cast<float>(area.map_w) * 0.5f, scene.base_y, z_hi * 0.5f};
        if (how.reach > 0.0f) {
            const StandPoint p = scene.heights.stand_point(how.focus_x * 8.0f + 4.0f, how.focus_y * 8.0f + 8.0f);
            target = {how.focus_x * 8.0f + 4.0f, p.y, p.z};
        }
        constexpr float kEyeDistance = 8000.0f;
        eye = {target.x + std::sin(yaw) * std::cos(pitch) * kEyeDistance, target.y + std::sin(pitch) * kEyeDistance,
               target.z + std::cos(yaw) * std::cos(pitch) * kEyeDistance};
        const Vec3 up{0.0f, 1.0f, 0.0f};
        const Vec3 f = normalize(target - eye);
        const Vec3 side = normalize(cross(f, up));
        const Vec3 cam_up = cross(side, f);
        float x0 = 1e9f, x1 = -1e9f, v0 = 1e9f, v1 = -1e9f;
        for (int c = 0; c < 8; ++c) {
            const Vec3 p{(c & 1) ? static_cast<float>(area.map_w) : 0.0f, (c & 2) ? y_hi : y_lo,
                         (c & 4) ? z_hi : 0.0f};
            const float vx = dot(side, p - eye), vy = dot(cam_up, p - eye);
            x0 = std::min(x0, vx);
            x1 = std::max(x1, vx);
            v0 = std::min(v0, vy);
            v1 = std::max(v1, vy);
        }
        if (how.reach > 0.0f) {
            x1 = v1 = how.reach * 8.0f;
            x0 = v0 = -x1;
        }
        while (scale > 1 && std::max(x1 - x0, v1 - v0) * static_cast<float>(scale) > kMaxImagePx) --scale;
        img_w = std::max(1, static_cast<int>(std::ceil((x1 - x0) * static_cast<float>(scale))));
        img_h = std::max(1, static_cast<int>(std::ceil((v1 - v0) * static_cast<float>(scale))));
        const Mat4 view = Mat4::look_at(eye, target, up);
        view_proj = Mat4::ortho(x0, x1, v0, v1, 1.0f, 2.0f * kEyeDistance) * view;
    } else {
        while (scale > 1 && (area.map_w * scale > kMaxImagePx ||
                             (area.map_h + kTopMarginPx + kBottomMarginPx) * scale > kMaxImagePx)) {
            --scale;
        }
        img_w = area.map_w * scale;
        img_h = (area.map_h + kTopMarginPx + kBottomMarginPx) * scale;
        // Looking north and down at 45 degrees from far south: view right is
        // +x, view up is (y - z) / sqrt 2, so art row r = z - y sits at -r / sqrt 2.
        const float inv_sqrt2 = 1.0f / std::sqrt(2.0f);
        const Vec3 forward{0.0f, -inv_sqrt2, -inv_sqrt2};
        constexpr float kEyeDistance = 6000.0f;
        eye = {0.0f, -forward.y * kEyeDistance, -forward.z * kEyeDistance};
        const Mat4 view = Mat4::look_at(eye, Vec3{0.0f, 0.0f, 0.0f}, Vec3{0.0f, 1.0f, 0.0f});
        const float row_top = -static_cast<float>(kTopMarginPx);
        const float row_bottom = static_cast<float>(area.map_h + kBottomMarginPx);
        view_proj = Mat4::ortho(0.0f, static_cast<float>(area.map_w), -row_bottom * inv_sqrt2,
                                -row_top * inv_sqrt2, 1.0f, 2.0f * kEyeDistance) *
                    view;
    }

    GLint previous_fbo = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous_fbo);
    GLuint fbo = 0, color = 0, depth = 0;
    glGenFramebuffers(1, &fbo);
    glGenRenderbuffers(1, &color);
    glGenRenderbuffers(1, &depth);
    glBindRenderbuffer(GL_RENDERBUFFER, color);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, img_w, img_h);
    glBindRenderbuffer(GL_RENDERBUFFER, depth);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, img_w, img_h);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, color);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, depth);
    const bool complete = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;
    auto release = [&]() {
        glBindFramebuffer(GL_FRAMEBUFFER, static_cast<GLuint>(previous_fbo));
        glDeleteFramebuffers(1, &fbo);
        glDeleteRenderbuffers(1, &color);
        glDeleteRenderbuffers(1, &depth);
        glViewport(0, 0, width_, height_);
    };
    if (!complete) {
        release();
        *note = "no framebuffer of that size";
        return false;
    }

    const auto& vista = scene.vista;
    const DayLighting day = compute_day_lighting(!scene.indoors || vista.active(), 12.0f);
    const float fog_color[3] = {day.fog_color.x, day.fog_color.y, day.fog_color.z};
    std::copy(fog_color, fog_color + 3, fog_zenith_);
    constexpr float kNoFog = 1.0e7f;
    const PointLightSet no_points;

    glViewport(0, 0, img_w, img_h);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_TRUE);
    glDisable(GL_CULL_FACE);
    glDisable(GL_BLEND);
    // Outside the map stays the room's black or the outdoor haze, as in play.
    if (scene.indoors) {
        glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
    } else {
        glClearColor(fog_color[0], fog_color[1], fog_color[2], 1.0f);
    }
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    if (vista.active()) {
        // Orthographic eyes are kilometres away. Measure haze from the map.
        Camera camera{};
        camera.view_proj = view_proj;
        camera.eye = {area.map_w * 0.5f, 0.0f, area.map_h * 0.5f};
        constexpr float scale_rgb[] = {1, 1, 1}, bias[] = {0, 0, 0};
        draw_distant_vista(vista, scene.vista_of, scene.vista_at, scene.heights, area.fmap_addr, 0, 0, camera, day, scale_rgb, bias);
    }

    // ---- terrain & procedural trees ----
    bind_terrain_shader(view_proj, eye, kNoFog, 2.0f * kNoFog, fog_color, &day, &no_points);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D_ARRAY, scene.tiles.texture());
    const std::array<float, 3> backdrop = scene.tiles.backdrop();
    glUniform3f(u_terrain_backdrop_, backdrop[0], backdrop[1], backdrop[2]);
    glUniform3f(u_terrain_offset_, static_cast<float>(scene.origin_x), 0.0f,
                static_cast<float>(scene.origin_z));
    scene.terrain_mesh.draw();
    glUniform3f(u_terrain_offset_, 0.0f, 0.0f, 0.0f);
    for (const TreeModels::Use& u : scene.tree_models.used()) {
        const auto it = scene.tree_meshes.find(u.key);
        if (it == scene.tree_meshes.end()) continue;
        glUniform1f(u_terrain_fade_, u.fade);
        it->second.mesh->draw();
    }
    glUniform1f(u_terrain_fade_, 1.0f);

    // ---- 3D cliffs and pack props (opaque) ----
    mesh_opaque_shader_.use();
    glUniformMatrix4fv(u_omesh_view_proj_, 1, GL_FALSE, &view_proj.m[0][0]);
    glUniform3f(u_omesh_offset_, 0.0f, 0.0f, 0.0f);
    glUniform3f(u_omesh_camera_, eye.x, eye.y, eye.z);
    glUniform3f(u_omesh_eye_, eye.x, eye.y, eye.z);
    glUniform1f(u_omesh_depth_bias_, 0.0f);
    glUniform3f(u_omesh_fog_color_, fog_color[0], fog_color[1], fog_color[2]);
    glUniform3fv(u_omesh_fog_zenith_, 1, fog_zenith_);
    glUniform1f(u_omesh_fog_near_, kNoFog);
    glUniform1f(u_omesh_fog_far_, 2.0f * kNoFog);
    glUniform1i(u_omesh_tex_, 0);
    glUniform1i(u_omesh_shadow_map_, 1);
    const Mat4 no_shadow = Mat4::identity();
    glUniformMatrix4fv(u_omesh_shadow_matrix_, 1, GL_FALSE, &no_shadow.m[0][0]);
    glUniform1f(u_omesh_shadow_, 0.0f);
    glUniform3f(u_omesh_pal_scale_, 1.0f, 1.0f, 1.0f);
    glUniform3f(u_omesh_pal_bias_, 0.0f, 0.0f, 0.0f);
    upload_light_uniforms(u_omesh_light_, day, no_points, 0.0f);
    if (u_omesh_light_.window_glow >= 0) glUniform1f(u_omesh_light_.window_glow, 0.0f);
    glEnable(GL_CULL_FACE);
    glCullFace(GL_BACK);
    glActiveTexture(GL_TEXTURE0);
    if (scene.cliff_palette_tex) {
        glBindTexture(GL_TEXTURE_2D, scene.cliff_palette_tex);
        for (const CliffGpuBucket& cb : scene.cliff_buckets) cb.mesh->draw();
    }
    std::vector<GlassDraw> glass;
    for (const PropDraw& p : scene.prop_draws) {
        const auto it = prop_meshes_.find(p.key);
        if (it == prop_meshes_.end()) continue;
        glBindTexture(GL_TEXTURE_2D, it->second.palette_tex);
        glUniform3f(u_omesh_offset_, p.x, p.y, p.z);
        it->second.mesh.draw();
        if (it->second.mesh.has_glass()) glass.push_back({&it->second.mesh, it->second.palette_tex, Vec3{p.x, p.y, p.z}, 0.0f});
    }
    glDisable(GL_CULL_FACE);
    if (!glass.empty()) draw_glass(eye, &glass);

    // ---- blended light layers (water, light maps) ----
    if (scene.has_light) {
        bind_terrain_shader(view_proj, eye, kNoFog, 2.0f * kNoFog, fog_color, &day, &no_points);
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D_ARRAY, scene.tiles.texture());
        glUniform3f(u_terrain_offset_, static_cast<float>(scene.origin_x), 0.0f,
                    static_cast<float>(scene.origin_z));
        glEnable(GL_BLEND);
        glBlendFunc(GL_ONE, GL_CONSTANT_ALPHA);
        glDepthMask(GL_FALSE);
        glUniform2f(u_terrain_light_, scene.light_eva, scene.light_evb);
        glBlendColor(0.0f, 0.0f, 0.0f, scene.light_evb);
        scene.light_mesh.draw();
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
        glUniform2f(u_terrain_light_, -1.0f, 0.0f);
        glUniform3f(u_terrain_offset_, 0.0f, 0.0f, 0.0f);
    }
    glFinish();

    std::vector<std::uint8_t> pixels(static_cast<std::size_t>(img_w) * img_h * 4);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, img_w, img_h, GL_RGBA, GL_UNSIGNED_BYTE, pixels.data());
    gl_check("render_rom_area");
    release();
    if (!write_png(path, pixels.data(), img_w, img_h, true)) {
        *note = "cannot write " + path;
        return false;
    }
    char text[96];
    std::snprintf(text, sizeof(text), "%dx%d at %dx%s", img_w, img_h, scale, scene.indoors ? ", room" : "");
    *note = text;
    return true;
}

}  // namespace log2v
