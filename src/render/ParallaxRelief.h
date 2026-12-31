#pragma once

// Outdoor overlooks use either distant scenery or a repeating relief
// for tiled land with no horizon.
#include "render/DistantVista.h"

#include <bitset>
#include <cstdint>
#include <vector>

#include "gba/Decode.h"
#include "gba/FrameSnapshot.h"
#include "render/Mesh.h"
#include "scene/WorldMap.h"

namespace log2v {

struct ParallaxLand {
    static constexpr int kSize = 256;  // one 32x32-entry screen block, in px
    int bg = -1;
    int scroll_x = 0, scroll_y = 0;
    std::vector<std::uint8_t> rgba;
    std::vector<std::int16_t> height;
    VistaKind vista = VistaKind::None;
    bool clouds = false;
    std::uint64_t hash = 0;  // of `rgba` and `height`
    // Of what it was decoded from: the layers that can be land, their palette, and the
    // tile graphics read, by blocks of 32 bytes.
    std::uint64_t key = 0, graphics = 0;
    std::bitset<2048> read;
    bool active() const { return bg >= 0; }
};

// Reads the enabled, non-blended parallax layers (not world layers) drawn
// behind the ground layer: one whose art is mostly foliage or earth (not
// sky blue, cloud white or the black of space) is land. `palette` is the
// unfaded 1024-byte palette while the screen fades, else null (PRAM).
// `land` keeps its result while the layers, palette and tile graphics it was
// decoded from stay the same.
void update_parallax_land(const Scene& scene, const FrameSnapshot& snapshot,
                          const WorldMap& world, const std::uint8_t* palette, ParallaxLand* land);

// One repeating screen block with its lowest ground at y = 0.
void build_parallax_relief(const ParallaxLand& land, std::vector<Vertex>* out);

// World px one art pixel of the backdrop spans, and how far (px) its ground
// lies below the field's base.
constexpr float kReliefScale = 2.0f;
constexpr float kReliefDepth = 160.0f;

}  // namespace log2v
