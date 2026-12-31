#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "core/Math.h"
#include "render/Mesh.h"

namespace log2v {

struct VoxModel;

// Same exterior mesh and contact shading as a placed prop.
void preview_mesh(const VoxModel& model, float scale, float facing, std::vector<Vertex>* vertices);

// Render one pose at a time on the CPU without opening a window.
class ModelOrbit {
public:
    bool check(const std::string& placement);
    bool draw(const std::string& placement, float yaw, int size, std::vector<std::uint8_t>& rgba);

private:
    struct Corner {
        Vec3 pos;
        float shade;
    };
    struct Face {
        Corner a, b, c, d;
        std::uint32_t color;
    };
    bool load(const std::string& placement);
    std::string loaded_;
    std::vector<Face> faces_;
    std::vector<float> depth_;
    std::vector<std::uint8_t> shown_;  // pixels anything was drawn in, glass too
    Vec3 center_;
    float radius_ = 1;
};

}  // namespace log2v
