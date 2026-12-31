// Setup and teardown, the 2D frame, and draw(): the voxel view or the faithful fallback.
// (Renderer.cpp was one file of 2700 lines; the parts share RendererCommon.h.)
#include "render/Renderer.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include "assets/Signature.h"
#include "core/Png.h"
#include "render/GlCommon.h"
#include "shaders_embedded.h"
#include "render/RendererCommon.h"

namespace log2v {

namespace {

// Depth-only shadow fragment shader without `discard` for solid voxel casters
// whose frontier fade is checked on CPU.
constexpr const char* kShadowOpaqueFrag = R"(#version 150
void main() {}
)";

}  // namespace

Renderer::LightUniforms Renderer::query_light_uniforms(const ShaderProgram& shader) {
    LightUniforms u;
    u.light_dir = shader.uniform("uLightDir");
    u.sun_color = shader.uniform("uSunColor");
    u.sky_color = shader.uniform("uSkyColor");
    u.ground_color = shader.uniform("uGroundColor");
    u.window_glow = shader.uniform("uWindowGlow");
    u.shadow_bias = shader.uniform("uShadowBias");
    u.point_count = shader.uniform("uPointCount");
    u.point_pos = shader.uniform("uPointPos");
    u.point_dir = shader.uniform("uPointDir");
    u.glow_time = shader.uniform("uGlowTime");
    u.world_origin = shader.uniform("uWorldOrigin");
    u.win_count = shader.uniform("uWinCount");
    u.win_src = shader.uniform("uWinSrc");
    u.blazes = shader.uniform("uBlazes");
    u.blaze_a = shader.uniform("uBlazeA");
    u.blaze_b = shader.uniform("uBlazeB");
    u.blaze_colour = shader.uniform("uBlazeColour");
    return u;
}

void Renderer::upload_light_uniforms(const LightUniforms& u, const DayLighting& day,
                                     const PointLightSet& points, float shadow_bias) {
    if (u.light_dir >= 0) glUniform3f(u.light_dir, day.light_dir.x, day.light_dir.y, day.light_dir.z);
    if (u.sun_color >= 0) glUniform3f(u.sun_color, day.sun_color.x, day.sun_color.y, day.sun_color.z);
    if (u.sky_color >= 0) glUniform3f(u.sky_color, day.sky_color.x, day.sky_color.y, day.sky_color.z);
    if (u.ground_color >= 0) {
        glUniform3f(u.ground_color, day.ground_color.x, day.ground_color.y, day.ground_color.z);
    }
    if (u.window_glow >= 0) glUniform1f(u.window_glow, 0.0f);  // props with windows set their own
    if (u.shadow_bias >= 0) glUniform1f(u.shadow_bias, shadow_bias);
    if (u.point_count >= 0) {
        glUniform1i(u.point_count, points.count);
        if (points.count > 0) {
            if (u.point_pos >= 0) glUniform4fv(u.point_pos, points.count, points.pos);
            if (u.point_dir >= 0) glUniform4fv(u.point_dir, points.count, points.dir);
        }
    }
    if (u.blazes >= 0) {
        glUniform1i(u.blazes, points.blazes);
        if (points.blazes > 0) {
            glUniform4fv(u.blaze_a, points.blazes, points.blaze_a);
            glUniform4fv(u.blaze_b, points.blazes, points.blaze_b);
            glUniform3fv(u.blaze_colour, points.blazes, points.blaze_colour);
        }
    }
    if (u.glow_time >= 0) glUniform1f(u.glow_time, points.glow_time);
    if (u.world_origin >= 0) glUniform3f(u.world_origin, points.origin_x, 0.0f, points.origin_z);
    if (u.win_count >= 0) glUniform1i(u.win_count, 0);  // props with windows set their own
}

void Renderer::upload_prop_windows(const LightUniforms& u, const PropDraw& p, const Vec3& off,
                                   float glow_time) const {
    if (u.win_count < 0) return;
    PropWindowSet set;
    if (const auto it = prop_meshes_.find(p.key); it != prop_meshes_.end()) {
        for (const WindowLight& wl : it->second.window_lights) {
            if (set.count >= PropWindowSet::kMax) break;
            // The spill light sits 7 px out from its glass (RendererModels.cpp).
            const Vec3 src = wl.pos - wl.normal * 7.0f;
            float* d = &set.src[set.count * 4];
            d[0] = src.x + off.x;
            d[1] = src.y + off.y;
            d[2] = src.z + off.z;
            d[3] = window_lamp::level(prop_window_seed(p, wl), glow_time);
            ++set.count;
        }
    }
    glUniform1i(u.win_count, set.count);
    if (set.count > 0 && u.win_src >= 0) glUniform4fv(u.win_src, set.count, set.src);
}

Renderer::~Renderer() { shutdown(); }

bool Renderer::init(std::string* error) {
    std::string shader_error;
    if (!mesh_shader_.build(shaders::kMeshVert, shaders::kMeshFrag, "mesh", &shader_error) ||
        !mesh_opaque_shader_.build(shaders::kMeshVert, shaders::kMeshOpaqueFrag, "mesh_opaque", &shader_error) ||
        !terrain_shader_.build(shaders::kTerrainVert, shaders::kTerrainFrag, "terrain",
                               &shader_error) ||
        !screen_shader_.build(shaders::kScreenVert, shaders::kScreenFrag, "screen",
                              &shader_error) ||
        !shadow_shader_.build(shaders::kShadowVert, shaders::kShadowFrag, "shadow",
                              &shader_error) ||
        !shadow_opaque_shader_.build(shaders::kShadowVert, kShadowOpaqueFrag, "shadow_opaque",
                                     &shader_error) ||
        !vista_shader_.build(shaders::kVistaVert, shaders::kVistaFrag, "vista", &shader_error) ||
        !sky_shader_.build(shaders::kSkyVert, shaders::kSkyFrag, "sky", &shader_error) ||
        !atmosphere_shader_.build(shaders::kAtmosphereVert, shaders::kAtmosphereFrag, "atmosphere",
                                  &shader_error) ||
        !rain_shader_.build(shaders::kRainVert, shaders::kRainFrag, "rain", &shader_error) ||
        !energy_pass_.init(&shader_error) ||
        !dialogue_shader_.build(shaders::kDialogueVert, shaders::kDialogueFrag, "dialogue",
                                &shader_error) ||
        !init_menu(&shader_error)) {
        if (error) *error = shader_error;
        return false;
    }

    vista_light_ = query_light_uniforms(vista_shader_);
    u_vista_proj_ = vista_shader_.uniform("uViewProj");
    u_vista_origin_ = vista_shader_.uniform("uOrigin");
    u_vista_eye_ = vista_shader_.uniform("uEye");
    u_vista_scale_ = vista_shader_.uniform("uPalScale");
    u_vista_bias_ = vista_shader_.uniform("uPalBias");
    u_vista_horizon_ = vista_shader_.uniform("uHorizon");
    u_vista_zenith_ = vista_shader_.uniform("uZenith");
    u_mesh_view_proj_ = mesh_shader_.uniform("uViewProj");
    u_mesh_offset_ = mesh_shader_.uniform("uOffset");
    u_mesh_clip_ = {mesh_shader_.uniform("uClip"), mesh_shader_.uniform("uClipLean")};
    u_mesh_tex_ = mesh_shader_.uniform("uTex");
    u_mesh_camera_ = mesh_shader_.uniform("uCamera");
    u_mesh_fog_color_ = mesh_shader_.uniform("uFogColor");
    u_mesh_fog_zenith_ = mesh_shader_.uniform("uFogZenith");
    u_mesh_fog_density_ = mesh_shader_.uniform("uFogDensity");
    u_mesh_fog_near_ = mesh_shader_.uniform("uFogNear");
    u_mesh_fog_far_ = mesh_shader_.uniform("uFogFar");
    u_mesh_alpha_cutoff_ = mesh_shader_.uniform("uAlphaCutoff");
    u_mesh_alpha_ = mesh_shader_.uniform("uAlpha");
    u_mesh_fade_ = mesh_shader_.uniform("uFade");
    u_mesh_near_fade_ = mesh_shader_.uniform("uNearFade");
    u_mesh_reveal_ = {mesh_shader_.uniform("uReveal"), mesh_shader_.uniform("uRevealFloor")};
    u_mesh_pal_scale_ = mesh_shader_.uniform("uPalScale");
    u_mesh_pal_bias_ = mesh_shader_.uniform("uPalBias");
    u_mesh_eye_ = mesh_shader_.uniform("uEye");
    u_mesh_depth_bias_ = mesh_shader_.uniform("uDepthBias");
    u_mesh_lit_mode_ = mesh_shader_.uniform("uLitMode");
    u_mesh_light_ = query_light_uniforms(mesh_shader_);
    u_terrain_view_proj_ = terrain_shader_.uniform("uViewProj");
    u_terrain_tiles_ = terrain_shader_.uniform("uTiles");
    u_terrain_camera_ = terrain_shader_.uniform("uCamera");
    u_terrain_fog_color_ = terrain_shader_.uniform("uFogColor");
    u_terrain_fog_zenith_ = terrain_shader_.uniform("uFogZenith");
    u_terrain_fog_near_ = terrain_shader_.uniform("uFogNear");
    u_terrain_fog_far_ = terrain_shader_.uniform("uFogFar");
    u_terrain_backdrop_ = terrain_shader_.uniform("uBackdrop");
    u_terrain_alpha_cutoff_ = terrain_shader_.uniform("uAlphaCutoff");
    u_terrain_pal_scale_ = terrain_shader_.uniform("uPalScale");
    u_terrain_pal_bias_ = terrain_shader_.uniform("uPalBias");
    u_terrain_dither_ = terrain_shader_.uniform("uDither");
    u_terrain_near_fade_ = terrain_shader_.uniform("uNearFade");
    u_terrain_reveal_ = {terrain_shader_.uniform("uReveal"), terrain_shader_.uniform("uRevealFloor")};
    u_terrain_light_ = terrain_shader_.uniform("uLight");
    u_terrain_light_tint_ = terrain_shader_.uniform("uLightTint");
    u_terrain_outdoors_ = terrain_shader_.uniform("uOutdoors");
    u_terrain_light_u_ = query_light_uniforms(terrain_shader_);
    u_screen_tex_ = screen_shader_.uniform("uTex");
    u_screen_mode_ = screen_shader_.uniform("uMode");
    u_screen_transform_ = screen_shader_.uniform("uTransform");
    u_screen_scale_ = screen_shader_.uniform("uScale");
    u_screen_bias_ = screen_shader_.uniform("uBias");
    u_terrain_offset_ = terrain_shader_.uniform("uOffset");
    u_terrain_clip_ = {terrain_shader_.uniform("uClip"), terrain_shader_.uniform("uClipLean")};
    u_terrain_shadow_matrix_ = terrain_shader_.uniform("uShadowMatrix");
    u_terrain_shadow_map_ = terrain_shader_.uniform("uShadowMap");
    u_terrain_shadow_ = terrain_shader_.uniform("uShadow");
    u_mesh_shadow_matrix_ = mesh_shader_.uniform("uShadowMatrix");
    u_mesh_shadow_map_ = mesh_shader_.uniform("uShadowMap");
    u_mesh_shadow_ = mesh_shader_.uniform("uShadow");
    u_shadow_view_proj_ = shadow_shader_.uniform("uViewProj");
    u_shadow_offset_ = shadow_shader_.uniform("uOffset");
    u_oshadow_view_proj_ = shadow_opaque_shader_.uniform("uViewProj");
    u_oshadow_offset_ = shadow_opaque_shader_.uniform("uOffset");
    u_oshadow_many_ = shadow_opaque_shader_.uniform("uMany");
    u_omesh_many_ = mesh_opaque_shader_.uniform("uMany");
    u_oshadow_turn_ = shadow_opaque_shader_.uniform("uTurn");
    u_omesh_view_proj_ = mesh_opaque_shader_.uniform("uViewProj");
    u_omesh_offset_ = mesh_opaque_shader_.uniform("uOffset");
    u_omesh_turn_ = mesh_opaque_shader_.uniform("uTurn");
    u_omesh_lean_ = mesh_opaque_shader_.uniform("uLean");
    u_omesh_reach_ = mesh_opaque_shader_.uniform("uReach");
    for (const ShaderProgram* program : {&mesh_shader_, &mesh_opaque_shader_, &shadow_shader_, &shadow_opaque_shader_}) {
        program->use();
        set_turn(program->uniform("uTurn"), 0.0f);
    }
    u_omesh_clip_ = {mesh_opaque_shader_.uniform("uClip"), mesh_opaque_shader_.uniform("uClipLean")};
    u_omesh_tex_ = mesh_opaque_shader_.uniform("uTex");
    u_omesh_camera_ = mesh_opaque_shader_.uniform("uCamera");
    u_omesh_fog_color_ = mesh_opaque_shader_.uniform("uFogColor");
    u_omesh_fog_zenith_ = mesh_opaque_shader_.uniform("uFogZenith");
    u_omesh_fog_near_ = mesh_opaque_shader_.uniform("uFogNear");
    u_omesh_fog_far_ = mesh_opaque_shader_.uniform("uFogFar");
    u_omesh_eye_ = mesh_opaque_shader_.uniform("uEye");
    u_omesh_depth_bias_ = mesh_opaque_shader_.uniform("uDepthBias");
    u_omesh_shadow_matrix_ = mesh_opaque_shader_.uniform("uShadowMatrix");
    u_omesh_shadow_map_ = mesh_opaque_shader_.uniform("uShadowMap");
    u_omesh_shadow_ = mesh_opaque_shader_.uniform("uShadow");
    u_omesh_pal_scale_ = mesh_opaque_shader_.uniform("uPalScale");
    u_omesh_pal_bias_ = mesh_opaque_shader_.uniform("uPalBias");
    u_omesh_light_ = query_light_uniforms(mesh_opaque_shader_);
    u_sky_forward_ = sky_shader_.uniform("uCamForward");
    u_sky_right_ = sky_shader_.uniform("uCamRight");
    u_sky_up_ = sky_shader_.uniform("uCamUp");
    u_sky_aspect_ = sky_shader_.uniform("uAspect");
    u_sky_tan_half_fov_ = sky_shader_.uniform("uTanHalfFov");
    u_sky_horizon_ = sky_shader_.uniform("uHorizonColor");
    u_sky_zenith_ = sky_shader_.uniform("uZenithColor");
    u_sky_sun_dir_ = sky_shader_.uniform("uSunDir");
    u_sky_sun_glow_col_ = sky_shader_.uniform("uSunGlowColor");
    u_sky_sun_glow_str_ = sky_shader_.uniform("uSunGlowStrength");
    u_sky_star_str_ = sky_shader_.uniform("uStarStrength");
    u_sky_clouds_ = sky_shader_.uniform("uClouds");
    u_sky_drift_ = sky_shader_.uniform("uDrift");
    u_sky_space_ = sky_shader_.uniform("uSpace");
    u_sky_planet_dir_ = sky_shader_.uniform("uPlanetDir");
    u_sky_planet_light_ = sky_shader_.uniform("uPlanetLight");
    u_sky_planet_dark_ = sky_shader_.uniform("uPlanetDark");
    u_sky_lava_ = sky_shader_.uniform("uLava");
    u_sky_pal_scale_ = sky_shader_.uniform("uPalScale");
    u_sky_pal_bias_ = sky_shader_.uniform("uPalBias");
    u_terrain_fade_ = terrain_shader_.uniform("uFade");
    u_shadow_fade_ = shadow_shader_.uniform("uFade");
    u_atmo_base_color_ = atmosphere_shader_.uniform("uBaseColor");
    u_atmo_eva_ = atmosphere_shader_.uniform("uEva");
    u_atmo_evb_ = atmosphere_shader_.uniform("uEvb");
    u_atmo_vignette_ = atmosphere_shader_.uniform("uVignette");
    u_rain_view_proj_ = rain_shader_.uniform("uViewProj");
    u_rain_camera_ = rain_shader_.uniform("uCamera");
    u_rain_streak_color_ = rain_shader_.uniform("uStreakColor");
    u_rain_fog_near_ = rain_shader_.uniform("uFogNear");
    u_rain_fog_far_ = rain_shader_.uniform("uFogFar");
    u_rain_glint_ = rain_shader_.uniform("uGlint");
    u_rain_flake_ = rain_shader_.uniform("uFlake");
    u_atmo_dust_ = atmosphere_shader_.uniform("uDust");
    u_atmo_pattern_ = atmosphere_shader_.uniform("uPattern");
    u_atmo_shift_ = atmosphere_shader_.uniform("uShift");
    u_atmo_eye_ = atmosphere_shader_.uniform("uEye");
    u_atmo_forward_ = atmosphere_shader_.uniform("uForward");
    u_atmo_right_ = atmosphere_shader_.uniform("uRight");
    u_atmo_up_ = atmosphere_shader_.uniform("uUp");
    u_dlg_view_proj_ = dialogue_shader_.uniform("uViewProj");
    u_dlg_size_ = dialogue_shader_.uniform("uSize");
    u_dlg_mode_ = dialogue_shader_.uniform("uMode");
    u_dlg_content_tex_ = dialogue_shader_.uniform("uContentTex");
    u_dlg_watermark_tex_ = dialogue_shader_.uniform("uWatermarkTex");
    u_dlg_opacity_ = dialogue_shader_.uniform("uOpacity");
    u_dlg_alpha_ = dialogue_shader_.uniform("uAlpha");
    u_dlg_shout_ = dialogue_shader_.uniform("uShout");
    u_dlg_pal_scale_ = dialogue_shader_.uniform("uPalScale");
    u_dlg_pal_bias_ = dialogue_shader_.uniform("uPalBias");
    u_dlg_fill_ = dialogue_shader_.uniform("uFill");
    u_dlg_watermark_ = dialogue_shader_.uniform("uWatermark");

    if (!tiles_.init(error) || !sheet_.init(error)) return false;

    // Emulator frame texture (2D fallback and non-field scenes).
    glGenTextures(1, &frame_texture_);
    glBindTexture(GL_TEXTURE_2D, frame_texture_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    std::vector<std::uint8_t> blank(static_cast<std::size_t>(kScreenWidth) * kScreenHeight * 4, 0);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, kScreenWidth, kScreenHeight, 0, GL_RGBA,
                 GL_UNSIGNED_BYTE, blank.data());

    // Modernized dialogue textures (reused per panel).
    glGenTextures(1, &dialogue_content_tex_);
    glBindTexture(GL_TEXTURE_2D, dialogue_content_tex_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glGenTextures(1, &dialogue_watermark_tex_);
    glBindTexture(GL_TEXTURE_2D, dialogue_watermark_tex_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    const std::uint8_t zero_mask = 0;
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_R8, 1, 1, 0, GL_RED, GL_UNSIGNED_BYTE, &zero_mask);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 4);

    screen_quad_.ensure(GpuMesh::Layout::Basic);
    atmo_quad_.ensure(GpuMesh::Layout::Basic);
    {
        std::vector<Vertex> q;
        push_quad(q, Vertex{-1.0f, -1.0f, 0.0f, 0.0f, 0.0f, 1.0f},
                  Vertex{1.0f, -1.0f, 0.0f, 1.0f, 0.0f, 1.0f},
                  Vertex{1.0f, 1.0f, 0.0f, 1.0f, 1.0f, 1.0f},
                  Vertex{-1.0f, 1.0f, 0.0f, 0.0f, 1.0f, 1.0f});
        atmo_quad_.upload(q);
    }
    rain_mesh_.ensure(GpuMesh::Layout::Basic);
    actor_mesh_.ensure(GpuMesh::Layout::Basic);
    shadow_mesh_.ensure(GpuMesh::Layout::Basic);
    overlay_mesh_.ensure(GpuMesh::Layout::Basic);
    terrain_mesh_.ensure(GpuMesh::Layout::Tile);
    terrain_shadow_mesh_.ensure(GpuMesh::Layout::Basic);
    filler_mesh_.ensure(GpuMesh::Layout::Tile);
    light_mesh_.ensure(GpuMesh::Layout::Tile);

    // The sun's depth map: the trees' shadows on the ground and on the
    // actors. Compared in hardware (sampler2DShadow), linear filtered.
    glGenTextures(1, &shadow_depth_);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, shadow_depth_);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_DEPTH_COMPONENT24, kShadowSize, kShadowSize, 0,
                 GL_DEPTH_COMPONENT, GL_UNSIGNED_INT, nullptr);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_COMPARE_MODE, GL_COMPARE_REF_TO_TEXTURE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_COMPARE_FUNC, GL_LEQUAL);
    glActiveTexture(GL_TEXTURE0);
    GLint previous_fbo = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous_fbo);
    glGenFramebuffers(1, &shadow_fbo_);
    glBindFramebuffer(GL_FRAMEBUFFER, shadow_fbo_);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_TEXTURE_2D, shadow_depth_, 0);
    glDrawBuffer(GL_NONE);
    glReadBuffer(GL_NONE);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) {
        // No shadows, everything else as before.
        glDeleteFramebuffers(1, &shadow_fbo_);
        shadow_fbo_ = 0;
    }
    if (shadow_fbo_) {
        glGenRenderbuffers(1, &shadow_static_rb_);
        glBindRenderbuffer(GL_RENDERBUFFER, shadow_static_rb_);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, kShadowSize, kShadowSize);
        glGenFramebuffers(1, &shadow_static_fbo_);
        glBindFramebuffer(GL_FRAMEBUFFER, shadow_static_fbo_);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, shadow_static_rb_);
        glDrawBuffer(GL_NONE);
        glReadBuffer(GL_NONE);
        if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) {
            // One pass for everything every frame, as before.
            glDeleteFramebuffers(1, &shadow_static_fbo_);
            glDeleteRenderbuffers(1, &shadow_static_rb_);
            shadow_static_fbo_ = shadow_static_rb_ = 0;
        }
    }
    glBindFramebuffer(GL_FRAMEBUFFER, static_cast<GLuint>(previous_fbo));

    gl_check("Renderer::init");
    return true;
}

void Renderer::set_turn(int uniform, float degrees) {
    const float turn = degrees * 3.14159265f / 180.0f;
    glUniform2f(uniform, std::sin(turn), std::cos(turn));
}

void Renderer::forget_cartridge() {
    forget_foresight();
    retired_.clear();
    dismiss_cast();
    plans_.reset();
}

void Renderer::shutdown() {
    drop_terrain_job();
    drop_neighbor_job();
    drop_cliff_job();
    forget_cartridge();
    if (frame_texture_) glDeleteTextures(1, &frame_texture_);
    frame_texture_ = 0;
    if (dialogue_content_tex_) glDeleteTextures(1, &dialogue_content_tex_);
    dialogue_content_tex_ = 0;
    if (dialogue_watermark_tex_) glDeleteTextures(1, &dialogue_watermark_tex_);
    dialogue_watermark_tex_ = 0;
    tiles_.destroy();
    sheet_.destroy();
    terrain_mesh_.destroy();
    terrain_shadow_mesh_.destroy();
    dome_mesh_.destroy();
    dome_has_mesh_ = false;
    dome_palette_tex_ = 0;
    tree_meshes_.clear();
    clear_neighbors();
    clear_prop_meshes();
    if (shadow_fbo_) glDeleteFramebuffers(1, &shadow_fbo_);
    if (shadow_depth_) glDeleteTextures(1, &shadow_depth_);
    if (shadow_static_fbo_) glDeleteFramebuffers(1, &shadow_static_fbo_);
    if (shadow_static_rb_) glDeleteRenderbuffers(1, &shadow_static_rb_);
    shadow_fbo_ = shadow_depth_ = shadow_static_fbo_ = shadow_static_rb_ = 0;
    shadow_shader_.destroy();
    shadow_opaque_shader_.destroy();
    for (VistaMesh* v : {&vista_, &vista_core_}) {
        v->mesh.destroy();
        v->kind = VistaKind::None;
    }
    vista_shader_.destroy();
    relief_mesh_.destroy();
    if (relief_tex_) {
        glDeleteTextures(1, &relief_tex_);
        relief_tex_ = 0;
    }
    relief_hash_ = 0;
    own_land_ = ParallaxLand{};
    lands_below_.clear();
    land_ = &own_land_;
    relief_land_ = nullptr;
    underside_mesh_.destroy();
    underside_palette_tex_ = 0;  // owned by palette_textures_
    sky_shader_.destroy();
    shadow_cached_gen_ = 0;
    filler_mesh_.destroy();
    light_mesh_.destroy();
    actor_mesh_.destroy();
    shadow_mesh_.destroy();
    overlay_mesh_.destroy();
    screen_quad_.destroy();
    atmo_quad_.destroy();
    rain_mesh_.destroy();
    if (dust_tex_) glDeleteTextures(1, &dust_tex_);
    dust_tex_ = 0;
    atmosphere_shader_.destroy();
    rain_shader_.destroy();
    dialogue_shader_.destroy();
    energy_pass_.destroy();
    menu_.reset();
    screen_shader_.destroy();
    terrain_shader_.destroy();
    mesh_shader_.destroy();
    mesh_opaque_shader_.destroy();
}

void Renderer::resize(int width, int height) {
    width_ = std::max(1, width);
    height_ = std::max(1, height);
}

void Renderer::draw_offscreen() {
    GLuint target = 0, color = 0, depth = 0;  // they live as long as the context
    glGenFramebuffers(1, &target);
    glGenRenderbuffers(1, &color);
    glGenRenderbuffers(1, &depth);
    glBindRenderbuffer(GL_RENDERBUFFER, color);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, width_, height_);
    glBindRenderbuffer(GL_RENDERBUFFER, depth);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, width_, height_);
    glBindFramebuffer(GL_FRAMEBUFFER, target);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, color);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, depth);
}

void Renderer::update_frame_texture(const std::uint32_t* framebuffer) {
    static std::vector<std::uint8_t> rgba(static_cast<std::size_t>(kScreenWidth) * kScreenHeight * 4);
    for (int i = 0; i < kScreenWidth * kScreenHeight; ++i) {
        const std::uint32_t c = framebuffer[i];  // XBGR8888: R low byte
        rgba[i * 4 + 0] = static_cast<std::uint8_t>(c & 0xFF);
        rgba[i * 4 + 1] = static_cast<std::uint8_t>((c >> 8) & 0xFF);
        rgba[i * 4 + 2] = static_cast<std::uint8_t>((c >> 16) & 0xFF);
        rgba[i * 4 + 3] = 255;
    }
    glBindTexture(GL_TEXTURE_2D, frame_texture_);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, kScreenWidth, kScreenHeight, GL_RGBA,
                    GL_UNSIGNED_BYTE, rgba.data());
}

void Renderer::game_rect(int* vx, int* vy, int* vw, int* vh) const {
    const float scale = std::min(static_cast<float>(width_) / kScreenWidth,
                                 static_cast<float>(height_) / kScreenHeight);
    const int w = static_cast<int>(kScreenWidth * scale);
    const int h = static_cast<int>(kScreenHeight * scale);
    *vx = (width_ - w) / 2;
    *vy = (height_ - h) / 2;
    *vw = w;
    *vh = h;
}

void Renderer::draw_frame_fullscreen(const std::uint32_t* framebuffer) {
    update_frame_texture(framebuffer);

    int vx, vy, vw, vh;
    game_rect(&vx, &vy, &vw, &vh);
    glViewport(0, 0, width_, height_);
    glDisable(GL_DEPTH_TEST);
    glClearColor(0.05f, 0.04f, 0.04f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

    const float nx = static_cast<float>(vw) / width_;
    const float ny = static_cast<float>(vh) / height_;
    std::vector<Vertex> quad;
    // V flipped: image row 0 is the top, GL v=0 is the bottom.
    push_quad(quad, Vertex{-nx, -ny, 0, 0, 1, 1}, Vertex{nx, -ny, 0, 1, 1, 1},
              Vertex{nx, ny, 0, 1, 0, 1}, Vertex{-nx, ny, 0, 0, 0, 1});
    screen_quad_.upload(quad);

    screen_shader_.use();
    glUniform1i(u_screen_tex_, 0);
    glUniform1i(u_screen_mode_, 0);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, frame_texture_);
    screen_quad_.draw();
    gl_check("draw_frame_fullscreen");
}

// Mode 1's affine landscape is already projected by the guest. Keep the
// moving map, ground shadow and radar, replacing only the opaque flier.
bool Renderer::draw_flight(const FrameSnapshot& snapshot, const Scene& scene,
                           const std::uint32_t* framebuffer) {
    if (!assets_ || (scene.dispcnt & 0x1F07) != 0x1701 || !scene.layers[0].blended) return false;
    // The map fades in and out through the palette: the flier is known by its unfaded colours,
    // and his model takes the light the picture round him has.
    const ResolvedPalette& pal = palette_resolver_.resolve(snapshot);
    for (const Sprite& s : scene.sprites) {
        if (s.affine || s.semi_transparent || s.priority != 1 || s.h < 16 ||
            s.x < 1 || s.x + s.w >= kScreenWidth || s.y < 0 || s.y + s.h > kScreenHeight) continue;
        compose_sprite(snapshot, s, &sprite_rgba_, pal.master.data());
        const auto* pose = assets_->sprite(pixel_signature(sprite_rgba_.data(), s.w, s.h));
        if (!pose || !pose->model || pose->model->voxels.empty()) continue;
        const PropGpu* gpu = ensure_vox_gpu(*pose->model, pose->scale, pose->facing_deg, nullptr);
        if (!gpu) continue;
        // The PPU supplies only the composited scanline. Extend the nearest
        // visible landscape texel into each opaque run behind the new mesh.
        std::vector<std::uint32_t> bg(framebuffer, framebuffer + kScreenWidth * kScreenHeight);
        int top = s.h, bottom = -1;
        for (int y = 0; y < s.h; ++y) {
            auto* row = bg.data() + (s.y + y) * kScreenWidth + s.x;
            int x = 0;
            while (x < s.w) {
                const int start = x;
                while (x < s.w && sprite_rgba_[4 * (y * s.w + x) + 3]) ++x;
                if (start == x) {
                    ++x;
                    continue;
                }
                top = std::min(top, y);
                bottom = y;
                for (int i = start; i < x; ++i) row[i] = row[i - start < x - i ? start - 1 : x];
            }
        }
        if (bottom < top) continue;
        draw_frame_fullscreen(bg.data());
        draw_picture_figure(*gpu, s.x + 0.5f * s.w, s.y + 0.5f * (top + bottom + 1), pal);
        return true;
    }
    return false;
}

void Renderer::draw(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world,
                    const RenderOptions& options, const std::uint32_t* framebuffer) {
    if (terrain_async_ && options.voxel && scene.memory.found) call_cast(scene.memory);
    if (options.voxel && !options.suppress_fade && solid_frame(framebuffer)) {
        draw_frame_fullscreen(framebuffer);
    } else if (options.voxel && scene.field && world.valid()) {
        draw_voxel(snapshot, scene, world, options);
    } else {
        if (terrain_async_ && !plans_) prepare_cartridge(snapshot);
        if (terrain_async_) take_in_cast();
        if (!options.voxel || (!draw_menu(snapshot) && !draw_flight(snapshot, scene, framebuffer) &&
                               !draw_picture(snapshot, scene, options))) {
            draw_frame_fullscreen(framebuffer);
        }
    }
    if (plans_) plans_->ease();
    foresee(snapshot, scene, world, options);
}

}  // namespace log2v
