// The mesh of a .vox world prop as the GL thread uploads it, baked on any thread and kept on
// disk (core/BuildCache.h). A live palette stays in its own texture: the mesh holds only its
// indices and window flags.
#pragma once

#include <bitset>
#include <cstdint>
#include <vector>

#include "assets/Vox.h"
#include "core/BuildCache.h"
#include "core/Math.h"
#include "render/Mesh.h"

namespace log2v {

struct WindowLightRaw {
    Vec3 pos{};
    Vec3 normal{};
    float radius = 56.0f;
    float strength = 0.7f;
};

struct PropMesh {
    struct Header {
        Vec3 lo{}, hi{};
        std::uint32_t vertices = 0, lights = 0;
        std::uint32_t glass = 0;  // of the vertices, the last ones: see-through faces
    };
    Header header;
    std::vector<Vertex> vertices;
    std::vector<WindowLightRaw> lights;

    int glass_quads() const { return static_cast<int>(header.glass / 4); }
    // `distant`: at half the resolution, flat.
    void bake(const BuildCache& cache, const VoxModel& model, float scale, float facing,
              const std::bitset<256>* windows, bool distant);

private:
    bool read(const BuildCache& cache, std::uint64_t key, std::size_t voxels);
};

}  // namespace log2v
