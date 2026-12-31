#include "render/SpaceBackdrop.h"

#include <algorithm>
#include <cstdint>

namespace log2v {
namespace {

struct ColourSamples {
    Vec3 sum{};
    int count = 0;

    void add(Vec3 rgb) {
        sum += rgb;
        ++count;
    }

    Vec3 mean() const { return sum * (1.0f / (255.0f * count)); }
};

}  // namespace

SpaceBackdrop detect_space_backdrop(const Scene& scene, const FrameSnapshot& snapshot,
                                    const WorldMap& world) {
    SpaceBackdrop out{};
    if (!scene.field || !world.valid()) return out;

    int dark = 0, star = 0, body = 0, other = 0;
    ColourSamples light, shade, cool_light, cool_shade, lava;
    for (int bg = 0; bg < 4; ++bg) {
        const BgLayer& l = scene.layers[bg];
        if (!l.enabled || l.blended || world.world_layer(bg) || l.filled < 120) continue;
        const std::uint32_t tile_bytes = l.color256 ? 64u : 32u;
        for (const std::uint16_t e : l.entries) {
            const int tile_idx = e & 0x3FF;
            if (tile_idx == 0) continue;
            const std::uint32_t addr =
                static_cast<std::uint32_t>(l.char_base) + static_cast<std::uint32_t>(tile_idx) * tile_bytes;
            if (addr + tile_bytes > snapshot.vram.size()) continue;
            const int pal_bank = (e >> 12) & 0xF;
            // Every third pixel: stars are single pixels, so a sparse fixed
            // pattern keeps their share while costing ~20k reads a frame.
            for (int p = 0; p < 64; p += 3) {
                int cidx = 0;
                if (l.color256) {
                    cidx = snapshot.vram[addr + static_cast<std::uint32_t>(p)];
                } else {
                    const std::uint8_t byte = snapshot.vram[addr + static_cast<std::uint32_t>(p / 2)];
                    cidx = (p & 1) ? (byte >> 4) : (byte & 0xF);
                    if (cidx != 0) cidx += pal_bank * 16;
                }
                if (cidx == 0 || cidx >= 256) continue;
                const std::uint16_t bgr = static_cast<std::uint16_t>(
                    snapshot.palette[static_cast<std::size_t>(cidx) * 2u] |
                    (snapshot.palette[static_cast<std::size_t>(cidx) * 2u + 1u] << 8));
                const int r = (bgr & 31) * 255 / 31;
                const int g = ((bgr >> 5) & 31) * 255 / 31;
                const int b = ((bgr >> 10) & 31) * 255 / 31;
                const int luma = (299 * r + 587 * g + 114 * b) / 1000;
                const int sat = std::max({r, g, b}) - std::min({r, g, b});
                // BG3 cycles 72 texels from deep red to pale yellow in 150
                // frames (0217). Sample before the luma cutoff so the dim
                // red phase still contributes to the emission colour.
                const bool warm = r >= 120 && r >= g && r - b >= 80;
                const Vec3 rgb{float(r), float(g), float(b)};
                if (warm) lava.add(rgb);
                if (luma < 48) {
                    ++dark;
                } else if (sat >= 60) {
                    ++body;
                    const bool lit = luma >= 100;
                    (lit ? light : shade).add(rgb);
                    if (!warm) (lit ? cool_light : cool_shade).add(rgb);
                } else if (luma >= 96) {
                    ++star;
                } else {
                    ++other;
                }
            }
        }
    }
    const int total = dark + star + body + other;
    if (total < 2000) return out;
    const double t = static_cast<double>(total);
    // A night sky over land or a dark cave wall has texture (other > 6%) or
    // no specks; a starfield is black with rare white points.
    const bool space = dark >= 0.85 * t && star >= 0.001 * t && star <= 0.06 * t && other <= 0.06 * t &&
                       body <= 0.12 * t;
    if (!space) return out;
    out.active = true;
    if (body >= 0.004 * t && light.count && shade.count) {
        out.planet = true;
        // The fissures give 25 samples among hundreds of cool planet pixels.
        // Separate their pulse from the crust only for a sparse warm accent.
        if (cool_light.count && cool_shade.count && lava.count >= 4 &&
            lava.count * 4 < cool_light.count + cool_shade.count) {
            out.lava = lava.mean();
            out.planet_light = cool_light.mean();
            out.planet_dark = cool_shade.mean();
        } else {
            out.planet_light = light.mean();
            out.planet_dark = shade.mean();
        }
    }
    return out;
}

}  // namespace log2v
