#include "render/EnergyPass.h"

#include <cstddef>

#include "render/GlCommon.h"
#include "shaders_embedded.h"

namespace log2v {

bool EnergyPass::init(std::string* error) {
    if (!shader_.build(shaders::kEnergyVert, shaders::kEnergyFrag, "energy", error)) return false;
    u_view_proj_ = shader_.uniform("uViewProj");
    u_shift_ = shader_.uniform("uShift");
    u_camera_ = shader_.uniform("uCamera");
    u_time_ = shader_.uniform("uTime");
    u_pal_scale_ = shader_.uniform("uPalScale");
    u_pal_bias_ = shader_.uniform("uPalBias");
    glGenVertexArrays(1, &vao_);
    glGenBuffers(1, &vbo_);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    const auto attribute = [this](const char* name, int count, std::size_t at) {
        const int slot = glGetAttribLocation(shader_.id(), name);
        if (slot < 0) return;
        glEnableVertexAttribArray(static_cast<unsigned>(slot));
        glVertexAttribPointer(static_cast<unsigned>(slot), count, GL_FLOAT, GL_FALSE, sizeof(EnergyVertex), reinterpret_cast<const void*>(at));
    };
    attribute("aPos", 3, offsetof(EnergyVertex, at));
    attribute("aNormal", 3, offsetof(EnergyVertex, normal));
    attribute("aStreak", 4, offsetof(EnergyVertex, along));
    attribute("aColour", 4, offsetof(EnergyVertex, rgba));
    attribute("aCore", 3, offsetof(EnergyVertex, core));
    attribute("aAxis", 3, offsetof(EnergyVertex, axis));
    glBindVertexArray(0);
    return true;
}

void EnergyPass::destroy() {
    if (vbo_) glDeleteBuffers(1, &vbo_);
    if (vao_) glDeleteVertexArrays(1, &vao_);
    vbo_ = vao_ = 0;
    shader_.destroy();
}

void EnergyPass::draw_list(const std::vector<EnergyVertex>& list) {
    if (list.empty()) return;
    glBufferData(GL_ARRAY_BUFFER, static_cast<GLsizeiptr>(list.size() * sizeof(EnergyVertex)), list.data(), GL_STREAM_DRAW);
    glDrawArrays(GL_TRIANGLES, 0, static_cast<GLsizei>(list.size()));
}

void EnergyPass::draw(const EnergyShow& show, const Mat4& view_proj, const Vec3& camera, float origin_x, float origin_z, float tick,
                      const float pal_scale[3], const float pal_bias[3]) {
    if (show.empty()) return;
    shader_.use();
    glUniformMatrix4fv(u_view_proj_, 1, GL_FALSE, &view_proj.m[0][0]);
    glUniform3f(u_shift_, -origin_x, 0.0f, -origin_z);
    glUniform3f(u_camera_, camera.x, camera.y, camera.z);
    glUniform1f(u_time_, tick);
    glUniform3fv(u_pal_scale_, 1, pal_scale);
    glUniform3fv(u_pal_bias_, 1, pal_bias);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    const bool culled = glIsEnabled(GL_CULL_FACE) == GL_TRUE;
    glDisable(GL_CULL_FACE);
    draw_list(show.solid());
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
    glDepthMask(GL_FALSE);
    draw_list(show.glow());
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    if (culled) glEnable(GL_CULL_FACE);
    glBindVertexArray(0);
}

}  // namespace log2v
