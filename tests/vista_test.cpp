// Tiny painted screen blocks exercise the same backdrop paths as a live frame.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>

#include "render/DistantVista.h"
#include "render/ParallaxRelief.h"
#include "render/SpaceBackdrop.h"

namespace {
using namespace log2v;

bool classification() {
    Scene scene{};
    scene.field = scene.memory.found = true;
    for (int i : {2, 3}) {
        auto& bg = scene.layers[i];
        bg.enabled = true;
        bg.priority = i;
        bg.entries.fill(1);
        bg.filled = 1024;
        auto& layer = scene.memory.layers[i];
        layer.valid = true;
        layer.map_cols = 1;
        layer.parallax = i == 3;
    }
    WorldMap world;
    world.update(scene);
    FrameSnapshot frame{};
    auto tile = [&](int id, int rgb) {
        frame.palette[2 * id] = rgb & 255;
        frame.palette[2 * id + 1] = rgb >> 8;
        std::fill_n(frame.vram.begin() + 64 * id, 64, id);
    };
    tile(1, 0x11bf);  // earth
    tile(2, 0x7f55);  // sky
    tile(3, 0x0366);  // grass
    tile(4, 0x7fff);  // white
    tile(5, 0x001f);  // roof
    auto& bg = scene.layers[3];
    ParallaxLand land;
    auto read = [&] { update_parallax_land(scene, frame, world, nullptr, &land); };
    // Eight sky rows across the screen-block boundary, with land on both sides.
    for (int i = 0; i < 32; ++i) {
        bg.entries[i] = 2;
        bg.entries[1023 - i] = 2;
    }
    read();
    if (land.vista != VistaKind::Canyon || !land.height.empty()) return false;
    std::fill_n(bg.entries.begin() + 32, 260, 3);
    read();
    if (land.vista != VistaKind::AutumnValley) return false;
    std::fill_n(bg.entries.begin() + 32, 600, 3);
    read();
    if (land.vista != VistaKind::Valley) return false;
    bg.entries.fill(3);
    read();
    if (!land.active() || land.vista != VistaKind::None || land.height.empty()) return false;
    bg.entries.fill(2);
    std::fill_n(bg.entries.begin(), 200, 4);
    read();
    if (land.active() || !land.clouds) return false;
    std::fill_n(bg.entries.begin() + 200, 100, 5);
    std::fill_n(bg.entries.begin() + 300, 100, 3);
    read();
    if (land.vista != VistaKind::CoastalCity) return false;
    bg.entries.fill(4);
    if (detect_parallax_vista(scene, frame, world).kind != VistaKind::WestCity) return false;
    const auto unfaded = frame.palette;
    frame.palette.fill(0);
    if (detect_parallax_vista(scene, frame, world).active()) return false;
    if (detect_parallax_vista(scene, frame, world, unfaded.data()).kind != VistaKind::WestCity) return false;
    tile(4, 0x7fff);
    tile(1, 0);
    bg.entries.fill(1);
    std::fill_n(bg.entries.begin(), 16, 4);
    read();
    if (!detect_space_backdrop(scene, frame, world).active || land.active()) return false;
    bg.blended = true;
    read();
    return !land.active() && !detect_parallax_vista(scene, frame, world).active();
}

bool geometry(VistaKind kind) {
    const ParallaxVista area{kind, -160, 160, -40, 40};
    std::vector<Vertex> vertices, again;
    build_distant_vista(area, &vertices);
    build_distant_vista(area, &again);
    std::printf("vista %d: %zu vertices\n", static_cast<int>(kind), vertices.size());
    if (!area.active()) return vertices.empty();
    if (vertices.empty() || vertices.size() % 4 || vertices.size() > 600000 ||
        vertices.size() != again.size()) return false;
    const bool city = kind == VistaKind::WestCity || kind == VistaKind::CoastalCity;
    bool lights = false, painted = false, peak = false, west = false, east = false, north = false, south = false;
    for (std::size_t i = 0; i < vertices.size(); ++i) {
        const Vertex& v = vertices[i];
        const Vertex& b = again[i];
        if (v.x != b.x || v.y != b.y || v.z != b.z || v.shade != b.shade || v.u != b.u || v.v != b.v) return false;
        if (std::abs(v.x) < 280 && std::abs(v.z) < 280 && v.y >= 0) return false;
        // A building's paint is its colour; the land's and the crowns' name what the shader paints them as.
        if (!std::isfinite(v.x + v.y + v.z + v.v + v.shade) || v.u < -6 || v.u > 0xffffff) return false;
        painted |= v.u < 0;
        lights |= v.u >= 0 && v.shade < 0;
        peak |= v.y > 100;
        west |= v.x < -2100;
        east |= v.x > 2100;
        north |= v.z < -2100;
        south |= v.z > 2100;
        if (i % 4 == 0 && v.u >= 0) {
            const Vertex& c = vertices[i + 2];
            if ((c.x != v.x) + (c.y != v.y) + (c.z != v.z) != 2) return false;
        }
    }
    return lights == city && painted && peak && west && east && north && south;
}
}  // namespace

int main() {
    if (!classification()) {
        std::fprintf(stderr, "vista classification failed\n");
        return 1;
    }
    for (auto k : {VistaKind::None, VistaKind::WestCity, VistaKind::CoastalCity,
                   VistaKind::Valley, VistaKind::AutumnValley, VistaKind::Canyon}) {
        if (!geometry(k)) return 1;
    }
    return 0;
}
