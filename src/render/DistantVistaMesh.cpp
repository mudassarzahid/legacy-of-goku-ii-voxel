#include "render/DistantVistaMesh.h"

#include <algorithm>
#include <cmath>

namespace log2v::vista {

void Mesh::top(float x, float y, float z, float w, float d, Color paint, float shade) const {
    x += cx;
    z += cz;
    const float color = static_cast<float>(paint);
    vertices.push_back({x - w, y, z - d, color, 0, shade});
    vertices.push_back({x - w, y, z + d, color, 0, shade});
    vertices.push_back({x + w, y, z + d, color, 0, shade});
    vertices.push_back({x + w, y, z - d, color, 0, shade});
}

void Mesh::side(float x, float z, float lo, float hi, float span, int face, Color paint, float shade) const {
    x += cx;
    z += cz;
    const float dx = face == 2 ? span : face == -2 ? -span : 0;
    const float dz = face == 1 ? -span : face == -1 ? span : 0;
    const float color = static_cast<float>(paint), direction = static_cast<float>(face);
    vertices.push_back({x - dx, lo, z - dz, color, direction, shade});
    vertices.push_back({x + dx, lo, z + dz, color, direction, shade});
    vertices.push_back({x + dx, hi, z + dz, color, direction, shade});
    vertices.push_back({x - dx, hi, z - dz, color, direction, shade});
}

void Mesh::box(float x, float y, float z, float w, float h, float d, Color paint, float shade) const {
    top(x, y + h, z, w, d, paint, shade);
    side(x - w, z, y, y + h, d, -1, paint, shade);
    side(x + w, z, y, y + h, d, 1, paint, shade * 0.91f);
    side(x, z - d, y, y + h, w, -2, paint, shade * 0.94f);
    side(x, z + d, y, y + h, w, 2, paint, shade);
}

// Codes below zero leave the city's packed RGB and lit windows untouched.
void Mesh::tree(float x, float y, float z, float r, float foliage) const {
    // Uneven rings give the crown a scalloped outline from above and in profile.
    constexpr float dx[] = {1, .71f, 0, -.71f, -1, -.71f, 0, .71f};
    constexpr float dz[] = {0, -.71f, -1, -.71f, 0, .71f, 1, .71f};
    const int seed = static_cast<int>(x + 31 * z);
    x += cx;
    z += cz;
    Vertex ring[8], cap[8];
    const Vertex base{x, y - 2, z, foliage, 0, 0};
    const Vertex tip{x, y + 2.77f * r, z, foliage, 1, 1};
    for (int i = 0; i < 8; ++i) {
        const float bulge = sample(i, seed, 53);
        const float w = r * (0.87f + 0.26f * bulge);
        const float light = 0.5f - 0.34f * dx[i] - 0.2f * dz[i];
        ring[i] = {x + w * dx[i], y + r * (1.22f + .46f * bulge), z + w * dz[i], foliage, light, .38f};
        cap[i] = {x + .74f * w * dx[i], y + r * (2.05f + .5f * bulge), z + .74f * w * dz[i], foliage, light, .82f};
    }
    for (int i = 0; i < 8; ++i) {
        const int j = (i + 1) % 8;
        vertices.insert(vertices.end(), {ring[i], ring[j], cap[j], cap[i]});
        if (i % 2 == 0) {
            const int k = (i + 2) % 8;
            vertices.insert(vertices.end(), {tip, cap[i], cap[j], cap[k], base, ring[k], ring[j], ring[i]});
        }
    }
}

namespace {

float noise(float x, float z, float scale, unsigned seed) {
    x /= scale;
    z /= scale;
    const int i = static_cast<int>(std::floor(x)), j = static_cast<int>(std::floor(z));
    const auto ease = [](float t) { return t * t * (3 - 2 * t); };
    const float u = ease(x - i), v = ease(z - j);
    return (1 - v) * ((1 - u) * sample(i, j, seed) + u * sample(i + 1, j, seed)) +
           v * ((1 - u) * sample(i, j + 1, seed) + u * sample(i + 1, j + 1, seed));
}

float mountains(float x, float z, float radius, bool city) {
    const float ridge = noise(x, z, 210, 7), folds = noise(x, z, 92, 8);
    const float r = radius + 180 * (noise(x, z, 265, 14) - 0.5f);
    const auto peak = [r](float at, float width) { return std::max(0.0f, 1 - std::abs(r - at) / width); };
    const float bay = city ? std::clamp((-z - 480) / 460, 0.0f, 1.0f) : 0.0f;
    const float front = peak(1070 + 130 * bay, 276 - 110 * bay);
    const float middle = peak(1380 + 62 * bay, 297), back = peak(1750, 356);
    const float mass = std::max({front * (city ? 106 - 68 * bay : 188), middle * 321, back * 521});
    const float y = -256 + mass * (0.48f + 0.78f * ridge + 0.33f * folds);
    return city && y < -230 ? -256 : y;
}

float meadow(float x, float z) {
    const float bank = std::abs(0.63f * x + 0.78f * z + 59 * std::sin((x - z) * 0.012f) - 109);
    if (bank < 36) return -166;
    const float hills = noise(x, z, 172, 3), grass = noise(x, z, 64, 5);
    return -164 + (12 + 67 * hills + 14 * grass) * std::clamp((bank - 43) / 128, 0.f, 1.f);
}

float mesa(float x, float z) {
    const float channel = std::abs(x + 78 * std::sin(z * 0.012f) - 46);
    const float fork = std::abs(z - 66 * std::sin(x * 0.015f) + 280);
    const float edge = std::min(channel, fork) + 32 * noise(x, z, 48, 41);
    const float grain = noise(x, z, 44, 12);
    const float relief = noise(x, z, 178, 6) + 0.20f * grain + 0.07f * noise(x, z, 24, 7);
    const float density = std::min(relief, edge / 196);
    // Each bed wears back into a shoulder, with narrow cuts through the lip.
    const auto rise = [density](float start, float width) {
        const float t = std::clamp((density - start) / width, 0.f, 1.f);
        return t * t * (3 - 2 * t);
    };
    return -252 + 61 * std::min(density, .40f) + 68 * rise(.34f, .22f) +
           67 * rise(.53f, .16f) + 43 * rise(.77f, .11f) + 5 * grain;
}

float elevation(float x, float z, bool city, bool canyon) {
    const float r = std::sqrt(x * x + z * z);
    if (city && std::max(std::abs(x), std::abs(z)) < 828) return -256;
    if (city || r >= 1062) return mountains(x, z, r, city);
    const float floor = canyon ? mesa(x, z) : meadow(x, z);
    if (r < 764) return floor;
    const float t = std::clamp((r - 832 + 68 * noise(x, z, 107, 9)) / 230, 0.f, 1.f);
    return floor + (mountains(x, z, r, false) - floor) * t;
}

void grove(const Mesh& m, bool fall) {
    // Keep tree spacing independent of terrain sampling density.
    for (int j = -55; j < 55; ++j) {
        for (int i = -55; i < 55; ++i) {
            const float x = 16 * i + 14 * sample(i, j, 11);
            const float z = 16 * j + 14 * sample(i, j, 12);
            const float r = std::sqrt(x * x + z * z);
            if (r > 855) continue;
            const bool forest = r < 480 + 117 * noise(x, z, 90, 27);
            if (sample(i, j, 36) > (forest ? .65f : .23f)) continue;
            if (noise(x, z, 82, 17) < (forest ? .29f : .63f)) continue;
            const float y = meadow(x, z);
            if (y < -160) continue;
            const float size = 8 + 6 * sample(i, j, 13);
            m.tree(x, y, z, size, fall && forest ? (sample(i, j, 15) > .58f ? -6 : -5) : -4);
        }
    }
}

void landscape(const Mesh& m, VistaKind kind) {
    const bool canyon = kind == VistaKind::Canyon;
    const bool city = kind == VistaKind::WestCity || kind == VistaKind::CoastalCity;
    const float material = city ? -3 : canyon ? -1 : -2;
    // Shared grid lines keep the surface closed as the sampling interval grows.
    std::vector<float> axis{0};
    while (axis.back() < 2440) {
        const float x = axis.back();
        axis.push_back(x + (city && x < 756 ? 56 : x < 360 ? (canyon ? 7 : 10) :
                            x < 760 ? 14 : x < 1100 ? 24 : x < 1780 ? 44 : 104));
    }
    const int n = static_cast<int>(axis.size()) - 1;
    const auto pos = [&](int i) { return i < 0 ? -axis[-i] : axis[i]; };
    const int width = 2 * n + 1;
    std::vector<Vertex> grid(width * width);
    for (int j = -n; j <= n; ++j) {
        for (int i = -n; i <= n; ++i) {
            const float x = pos(i), z = pos(j);
            grid[(j + n) * width + i + n] = {m.cx + x, elevation(x, z, city, canyon), m.cz + z, material, 0, 1};
        }
    }
    // Interpolate the slope across triangles so the palette follows the
    // contours of the hill, never a triangle's diagonal.
    for (int j = 1; j < width - 1; ++j) {
        for (int i = 1; i < width - 1; ++i) {
            Vertex* p = &grid[j * width + i];
            const float dx = (p[1].y - p[-1].y) / (p[1].x - p[-1].x);
            const float dz = (p[width].y - p[-width].y) / (p[width].z - p[-width].z);
            const float up = 1.f / std::sqrt(1 + dx * dx + dz * dz);
            p->v = up;
            p->shade = (dx - .5f * dz) * up;
        }
    }
    for (int j = 0; j < width - 1; ++j) {
        for (int i = 0; i < width - 1; ++i) {
            const Vertex* p = &grid[j * width + i];
            m.vertices.insert(m.vertices.end(), {p[0], p[width], p[width + 1], p[1]});
        }
    }
    if (!city && !canyon) grove(m, kind == VistaKind::AutumnValley);
}

}  // namespace

// The borrowed lip of a summit can end above the canyon floor, especially
// where a neighbouring map is absent. Recess a solid core inside the rim.
void cliff_core(const HeightModel& heights, std::vector<Vertex>* vertices) {
    if (!heights.planned()) return;
    const Mesh mesh{*vertices, 0, 0};
    const auto core = [&](int x, int z) {
        const auto cell = heights.plan_at(x, z);
        if (cell.kind != PlanCell::Kind::Floor && cell.kind != PlanCell::Kind::Land) return -260.f;
        return (cell.height + heights.base()) * 8 - 12.5f;
    };
    // The shader paints it as rock (vista.frag).
    const auto core_side = [&](float x, float z, float lo, float hi, int face) {
        constexpr float kCore = -7.0f;
        const std::size_t first = vertices->size();
        mesh.side(x, z, lo, hi, 4, face, 0, 1.0f);
        for (std::size_t k = first; k < vertices->size(); ++k) (*vertices)[k].u = kCore;
    };
    for (int j = heights.y0(); j < heights.y0() + heights.height(); ++j) {
        for (int i = heights.x0(); i < heights.x0() + heights.width(); ++i) {
            const float top = core(i, j);
            if (top <= -260) continue;
            const float x = i * 8 + 4, z = j * 8 + 4;
            for (int s : {-1, 1}) {
                const float along = core(i + s, j), across = core(i, j + s);
                if (along < top) core_side(x + 3.75f * s, z, along, top, s);
                if (across < top) core_side(x, z + 3.75f * s, across, top, s * 2);
            }
        }
    }
}

}  // namespace log2v::vista

namespace log2v {

void build_distant_vista(const ParallaxVista& area, std::vector<Vertex>* vertices) {
    vertices->clear();
    if (!area.active()) return;
    vertices->reserve(450000);
    const vista::Mesh mesh{*vertices, (area.map_x0 + area.map_x1) / 2, (area.map_z0 + area.map_z1) / 2};
    vista::landscape(mesh, area.kind);
    if (area.kind == VistaKind::WestCity || area.kind == VistaKind::CoastalCity) mesh.city(area);
}

}  // namespace log2v
