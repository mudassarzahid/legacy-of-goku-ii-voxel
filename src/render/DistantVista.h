#pragma once

#include <cstdint>
#include <vector>

#include "gba/Decode.h"
#include "gba/FrameSnapshot.h"
#include "render/Mesh.h"
#include "scene/WorldMap.h"

namespace log2v {

enum class VistaKind : std::uint8_t { None = 0, WestCity = 1, Valley = 2, CoastalCity = 3, Canyon = 4, AutumnValley = 5 };

struct ParallaxVista {
    VistaKind kind = VistaKind::None;
    // Map bounds in world pixels, narrowed to the deck for West City.
    float map_x0 = 0.0f;
    float map_x1 = 0.0f;
    float map_z0 = 0.0f;
    float map_z1 = 0.0f;
    bool active() const { return kind != VistaKind::None; }
};

ParallaxVista make_vista(VistaKind kind, const WorldMap& world);

// Inspects enabled non-blended parallax BG layers (world_layer == false) and
// classifies the distant backdrop directly from its rendered GBA palette colors.
ParallaxVista detect_parallax_vista(const Scene& scene, const FrameSnapshot& snapshot,
                                    const WorldMap& world, const std::uint8_t* palette = nullptr);

// Standalone map previews use the same classification with cartridge tiles.
ParallaxVista rom_vista(const AreaSpec& area, FieldAreaIndex& index, const WorldMap& world,
                        const std::uint8_t* palette, bool* overlook, bool* clouds = nullptr);

// The 3D background a field stands in front of, read from the cartridge's
// layers as the live frame reads its own (RendererFrame): a starfield
// (SpaceBackdrop), an overlook's distant landscape, the tiled land below an
// overlook without a horizon (ParallaxRelief), or a room's window view.
struct RomBackdrop {
    bool space = false;
    bool relief = false;      // land without a horizon; drawn outdoors only
    bool clouds = false;
    ParallaxVista landscape;  // active: the field is an overlook
    ParallaxVista window;     // drawn in rooms only
};
struct ParallaxLand;
// `below`, where given, gets the land itself.
RomBackdrop rom_backdrop(const AreaSpec& area, FieldAreaIndex& index, const WorldMap& world,
                         const std::uint8_t* palette, ParallaxLand* below = nullptr);

// "canyon", "west_city", ...; nullptr for VistaKind::None.
const char* vista_name(VistaKind kind);
// What of `back` a field shows ("space", "relief" or a vista_name), nullptr
// when it shows none; `indoors` as the height model solved the field.
const char* rom_backdrop_name(const RomBackdrop& back, bool indoors);

// Four vertices per indexed quad. UV holds material and face direction.
void build_distant_vista(const ParallaxVista& vista, std::vector<Vertex>* vertices);

}  // namespace log2v
