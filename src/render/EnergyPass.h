// Draws what EnergyShow composed.
#pragma once

#include <string>
#include <vector>

#include "core/Math.h"
#include "render/EnergyShow.h"
#include "render/Shader.h"

namespace log2v {

class EnergyPass {
public:
    EnergyPass() = default;
    ~EnergyPass() { destroy(); }
    EnergyPass(const EnergyPass&) = delete;
    EnergyPass& operator=(const EnergyPass&) = delete;

    bool init(std::string* error);
    void destroy();
    // `origin`: of render space, world px. Blending and depth writes are left off and on.
    void draw(const EnergyShow& show, const Mat4& view_proj, const Vec3& camera, float origin_x, float origin_z, float tick,
              const float pal_scale[3], const float pal_bias[3]);

private:
    void draw_list(const std::vector<EnergyVertex>& list);

    ShaderProgram shader_;
    unsigned vao_ = 0, vbo_ = 0;
    int u_view_proj_ = -1, u_shift_ = -1, u_camera_ = -1, u_time_ = -1, u_pal_scale_ = -1, u_pal_bias_ = -1;
};

}  // namespace log2v
