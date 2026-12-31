#pragma once

// Helpers the Renderer*.cpp parts share (private to src/render/).

#include <vector>

#include "render/Renderer.h"

namespace log2v {

// The sun's depth map (texels over the trees' box: ~3 per world px for a
// field's worth of trees).
inline constexpr int kShadowSize = 2048;
// A world prop whose voxel covers fewer drawable pixels than this is drawn
// from its half-resolution mesh (models of at least kPropLodMinVoxels).
inline constexpr float kPropLodPx = 2.0f;
inline constexpr std::size_t kPropLodMinVoxels = 2000;
// Cliffs no further than this from the focus are there on the frame that shows their map.
inline constexpr int kCliffNearTiles = 24;  // half a screen's width past its edge

// Whether any corner-clip test fails to put the box wholly outside one
// frustum plane (conservative: true for some boxes just off-screen).
inline bool aabb_visible(const Mat4& view_proj, const Vec3& bmin, const Vec3& bmax) {
    unsigned out_mask = 0x3Fu;
    const auto& m = view_proj.m;
    for (int i = 0; i < 8; ++i) {
        const float cx = (i & 1) ? bmax.x : bmin.x;
        const float cy = (i & 2) ? bmax.y : bmin.y;
        const float cz = (i & 4) ? bmax.z : bmin.z;
        const float x = m[0][0] * cx + m[1][0] * cy + m[2][0] * cz + m[3][0];
        const float y = m[0][1] * cx + m[1][1] * cy + m[2][1] * cz + m[3][1];
        const float z = m[0][2] * cx + m[1][2] * cy + m[2][2] * cz + m[3][2];
        const float w = m[0][3] * cx + m[1][3] * cy + m[2][3] * cz + m[3][3];
        unsigned bits = 0;
        if (x < -w) bits |= 1u;
        if (x > w) bits |= 2u;
        if (y < -w) bits |= 4u;
        if (y > w) bits |= 8u;
        if (z < -w) bits |= 16u;
        if (z > w) bits |= 32u;
        out_mask &= bits;
        if (!out_mask) return true;
    }
    return false;
}

inline int floor_div(int a, int b) {
    int q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0))) --q;
    return q;
}

inline void push_quad(std::vector<Vertex>& out, const Vertex& a, const Vertex& b,
                      const Vertex& c, const Vertex& d) {
    out.push_back(a);
    out.push_back(b);
    out.push_back(c);
    out.push_back(a);
    out.push_back(c);
    out.push_back(d);
}

inline void push_quad(std::vector<TileVertex>& out, const TileVertex& a, const TileVertex& b,
                      const TileVertex& c, const TileVertex& d) {
    out.push_back(a);
    out.push_back(b);
    out.push_back(c);
    out.push_back(a);
    out.push_back(c);
    out.push_back(d);
}

}  // namespace log2v
