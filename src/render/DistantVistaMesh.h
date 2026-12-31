#pragma once

#include "render/DistantVista.h"
#include "voxel/HeightModel.h"

namespace log2v::vista {

using Color = std::uint32_t;
constexpr Color kGrass = 0x95bd38, kLeaf = 0x32aa37, kBark = 0x955335;

inline float sample(int x, int z, unsigned seed) {
    unsigned h = static_cast<unsigned>(x) * 374761393u + static_cast<unsigned>(z) * 668265263u + seed * 1442695041u;
    h = (h ^ (h >> 16)) * 0x7feb352du;
    h = (h ^ (h >> 15)) * 0x846ca68bu;
    return static_cast<float>((h ^ (h >> 16)) & 65535u) / 65536.0f;
}

struct Mesh {
    std::vector<Vertex>& vertices;
    float cx, cz;
    // Negative brightness marks glass that lights up at night.
    void top(float x, float y, float z, float w, float d, Color paint, float shade = 1) const;
    void side(float x, float z, float lo, float hi, float span, int face, Color paint, float shade = 1) const;
    void box(float x, float y, float z, float w, float h, float d, Color paint, float shade = 1) const;
    void tree(float x, float y, float z, float radius, float foliage) const;
    void city(const ParallaxVista& area) const;
};

// The rock inside a map, from below its ground down to the land.
void cliff_core(const HeightModel& heights, std::vector<Vertex>* vertices);

}  // namespace log2v::vista
