#pragma once

#include <cstdint>
#include <vector>

#include "render/GlCommon.h"

namespace log2v {

// Sprites, overlay and debug quads: pos(3) + uv(2) + shade(1).
struct Vertex {
    float x = 0, y = 0, z = 0;
    float u = 0, v = 0;
    float shade = 1;
};

// Terrain: pos(3) + uv(2) + tile-array layer(1) + shade(1) + fade(1).
// `layer` selects the BG tile; layers >= kOpaqueLayer draw the same tile with
// transparent texels replaced by the backdrop colour (ground), lower ones
// alpha-test (decoration over ground, cliff art). `fade` is 1 inside the
// known world and falls to 0 at its frontier, where terrain dissolves into
// the haze.
struct TileVertex {
    float x = 0, y = 0, z = 0;
    float u = 0, v = 0;
    float layer = 0;
    float shade = 1;
    float fade = 1;
};

constexpr float kOpaqueLayer = 1024.0f;
// Layers >= kSolidLayer draw fully opaque with transparent texels showing the
// tile's own mean colour: for synthesized rock where no backdrop belongs.
constexpr float kSolidLayer = 2048.0f;
// Bit added on top of layer mode for vertical walls of stood outdoor buildings
// so their reflective glass windows can glow warmly at night.
constexpr float kBuildingLayer = 4096.0f;
// Blended pool surface, excluding the moving curtains of a waterfall.
constexpr float kPoolLayer = 8192.0f;
// `shade` of what lies inside a cliff, drawn only where that opens before the player: the dark,
// and the ground he stands on, which goes on in there with this much of its light.
constexpr float kInsideShade = -1.0f, kUnderShade = -0.6f;

class GpuMesh {
public:
    enum class Layout { Basic, Tile };

    GpuMesh() = default;
    ~GpuMesh();
    GpuMesh(const GpuMesh&) = delete;
    GpuMesh& operator=(const GpuMesh&) = delete;

    void ensure(Layout layout = Layout::Basic);
    void upload(const std::vector<Vertex>& vertices);
    void upload(const std::vector<TileVertex>& vertices);
    // Quads as push_quad lays them out (a b c, a c d): stored as 4 vertices
    // each and drawn through one shared index buffer, so the GPU transforms
    // a third fewer vertices. Falls back to upload() for any other layout.
    void upload_quads(const std::vector<Vertex>& vertices);
    void upload_quads(const std::vector<TileVertex>& vertices);
    // Packs 6-vertex quads to 4-vertex indexed form off the GL thread; empty on
    // non-quad layout. upload_packed_quads uploads the packed buffer directly.
    static std::vector<Vertex> pack_quads(const std::vector<Vertex>& vertices);
    // The last `glass` quads are see-through: draw() leaves them out, draw_glass() draws them alone.
    void upload_packed_quads(const std::vector<Vertex>& packed, int glass = 0);
    bool has_glass() const { return glass_quads_ > 0; }
    void draw() const;
    void draw_many(int copies) const;  // each at its uMany (ModelBatches)
    void draw_glass() const;
    void draw_range(int first, int count) const;  // vertices [first, first+count)
    void destroy();

private:
    void upload_bytes(const void* data, std::size_t bytes, int count);
    template <class V>
    bool upload_quads_impl(const std::vector<V>& vertices, Layout layout);

    unsigned vao_ = 0;
    unsigned vbo_ = 0;
    int count_ = 0;
    int quad_count_ = 0;  // > 0: drawn through the shared quad index buffer
    int glass_quads_ = 0;
};

}  // namespace log2v
