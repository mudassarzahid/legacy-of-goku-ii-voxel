#include "voxel/FloatingRock.h"

#include <algorithm>
#include <cmath>

#include "voxel/Terrain.h"

namespace log2v {
namespace {

constexpr float kCell = 8.0f;
// The rim's drop where it meets the void, per tile of rim width: a sphere's
// shoulder would sink a full width; less keeps the rim's art facing the
// camera (it is drawn seen from above).
constexpr float kShoulder = 0.7f;
constexpr float kMaxRimTiles = 10.0f;
// The underside's depth under the middle, per tile of inradius, and its
// bounds (px).
constexpr float kKeel = 1.5f;
constexpr float kMinKeel = 24.0f;
constexpr float kMaxKeel = 320.0f;
constexpr float kFar = 1e6f;

std::uint32_t hash_u32(std::uint32_t x) {
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

float hash01(int x, int y, int seed) {
    const std::uint32_t h = hash_u32(static_cast<std::uint32_t>(x) * 374761393u +
                                     static_cast<std::uint32_t>(y) * 668265263u +
                                     static_cast<std::uint32_t>(seed) * 1442695041u);
    return static_cast<float>(h & 0xFFFFu) / 65535.0f;
}

// Smooth value noise in world tiles: the underside's lumps.
float lump(float x, float y, float period, int seed) {
    const float fx = x / period, fy = y / period;
    const int ix = static_cast<int>(std::floor(fx)), iy = static_cast<int>(std::floor(fy));
    float tx = fx - static_cast<float>(ix), ty = fy - static_cast<float>(iy);
    tx = tx * tx * (3.0f - 2.0f * tx);
    ty = ty * ty * (3.0f - 2.0f * ty);
    const float a = hash01(ix, iy, seed), b = hash01(ix + 1, iy, seed);
    const float c = hash01(ix, iy + 1, seed), d = hash01(ix + 1, iy + 1, seed);
    return (a + (b - a) * tx) + ((c + (d - c) * tx) - (a + (b - a) * tx)) * ty;
}

// Two-pass chamfer distance (tiles, 1 and sqrt 2 steps) from the cells
// where `dist` is 0; others start at kFar.
void chamfer(std::vector<float>& dist, int w, int h) {
    constexpr float kDiag = 1.41421356f;
    auto at = [&](int x, int y) -> float& { return dist[static_cast<std::size_t>(y * w + x)]; };
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            float& d = at(x, y);
            if (x > 0) d = std::min(d, at(x - 1, y) + 1.0f);
            if (y > 0) {
                d = std::min(d, at(x, y - 1) + 1.0f);
                if (x > 0) d = std::min(d, at(x - 1, y - 1) + kDiag);
                if (x + 1 < w) d = std::min(d, at(x + 1, y - 1) + kDiag);
            }
        }
    }
    for (int y = h - 1; y >= 0; --y) {
        for (int x = w - 1; x >= 0; --x) {
            float& d = at(x, y);
            if (x + 1 < w) d = std::min(d, at(x + 1, y) + 1.0f);
            if (y + 1 < h) {
                d = std::min(d, at(x, y + 1) + 1.0f);
                if (x + 1 < w) d = std::min(d, at(x + 1, y + 1) + kDiag);
                if (x > 0) d = std::min(d, at(x - 1, y + 1) + kDiag);
            }
        }
    }
}

void push_quad(std::vector<Vertex>& out, const Vec3 (&p)[4], int pal, float shade) {
    const float u = (static_cast<float>(pal) + 0.5f) / 256.0f;
    constexpr float v = 0.25f;
    for (const int k : {0, 1, 2, 0, 2, 3}) out.push_back({p[k].x, p[k].y, p[k].z, u, v, shade});
}

}  // namespace

void build_floating_rock(const WorldMap& world, const HeightModel& heights,
                         const std::uint32_t* tile_rgb, FloatingRock* out) {
    *out = FloatingRock{};
    const int w = heights.width(), h = heights.height();
    if (w <= 0 || h <= 0) return;
    const int x0 = heights.x0(), y0 = heights.y0();
    const int n = w * h;
    std::vector<std::uint8_t> drawn(static_cast<std::size_t>(n), 0);
    std::vector<float> to_top(static_cast<std::size_t>(n), kFar);
    std::vector<float> to_void(static_cast<std::size_t>(n), kFar);
    double rgb[3] = {0, 0, 0};
    int rgb_n = 0;
    int drawn_n = 0;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const std::size_t i = static_cast<std::size_t>(y * w + x);
            const ArtCell& c = heights.at(x0 + x, y0 + y);
            const WorldCell* wc = world.cell(x0 + x, y0 + y);
            if (c.kind != ArtCell::Ground || c.outside || !wc || !wc->known || world.filler(x0 + x, y0 + y)) {
                to_void[i] = 0.0f;
                continue;
            }
            drawn[i] = 1;
            ++drawn_n;
            if (c.prop >= 0 || world.walk(x0 + x, y0 + y) == Walk::Open) to_top[i] = 0.0f;
            const int g = world.ground_layer();
            if (tile_rgb && g >= 0 && g < 4) {
                const std::uint16_t e = wc->entry[static_cast<std::size_t>(g)];
                if (e != 0) {
                    const std::uint32_t c32 = tile_rgb[e & 0x3FFu];
                    rgb[0] += (c32 >> 16) & 0xFF;
                    rgb[1] += (c32 >> 8) & 0xFF;
                    rgb[2] += c32 & 0xFF;
                    ++rgb_n;
                }
            }
        }
    }
    if (drawn_n == 0) return;
    chamfer(to_top, w, h);
    chamfer(to_void, w, h);

    out->x0 = x0;
    out->y0 = y0;
    out->w = w;
    out->h = h;
    std::vector<float> cell_drop(static_cast<std::size_t>(n), 0.0f);
    float inradius = 1.0f;
    for (int i = 0; i < n; ++i) {
        if (!drawn[static_cast<std::size_t>(i)]) continue;
        const float d = to_top[static_cast<std::size_t>(i)];
        const float e = to_void[static_cast<std::size_t>(i)];
        inradius = std::max(inradius, e);
        if (d <= 0.0f || d >= kFar) continue;
        const float width = std::min(d + e - 1.0f, kMaxRimTiles);
        const float t = std::clamp((d - 0.5f) / std::max(d + e - 1.0f, 1.0f), 0.0f, 1.0f);
        cell_drop[static_cast<std::size_t>(i)] = width * kCell * kShoulder * (1.0f - std::sqrt(1.0f - t * t));
    }

    // Corners: the mean drop of the drawn cells round them; the underside
    // starts at the outline (a corner touching the void) and deepens inward.
    const int cw = w + 1, ch = h + 1;
    out->drop.assign(static_cast<std::size_t>(cw * ch), 0.0f);
    std::vector<float> depth(static_cast<std::size_t>(cw * ch), 0.0f);
    std::vector<std::uint8_t> used(static_cast<std::size_t>(cw * ch), 0);
    const float keel = std::clamp(inradius * kCell * kKeel, kMinKeel, kMaxKeel);
    for (int cy = 0; cy < ch; ++cy) {
        for (int cx = 0; cx < cw; ++cx) {
            float sum = 0.0f, near_void = kFar;
            int count = 0;
            bool rim = false;
            for (int dy = -1; dy <= 0; ++dy) {
                for (int dx = -1; dx <= 0; ++dx) {
                    const int x = cx + dx, y = cy + dy;
                    if (x < 0 || y < 0 || x >= w || y >= h || !drawn[static_cast<std::size_t>(y * w + x)]) {
                        rim = true;
                        continue;
                    }
                    const std::size_t i = static_cast<std::size_t>(y * w + x);
                    sum += cell_drop[i];
                    near_void = std::min(near_void, to_void[i]);
                    ++count;
                }
            }
            if (count == 0) continue;
            const std::size_t k = static_cast<std::size_t>(cy * cw + cx);
            used[k] = 1;
            out->drop[k] = sum / static_cast<float>(count);
            if (rim) continue;
            const float wx = static_cast<float>(x0 + cx), wy = static_cast<float>(y0 + cy);
            const float u = std::clamp((near_void - 0.5f) / inradius, 0.0f, 1.0f);
            const float shape = 1.0f - std::pow(1.0f - u, 1.7f);
            const float lumps = 0.75f + 0.5f * lump(wx, wy, 7.0f, 11) + 0.2f * (lump(wx, wy, 2.5f, 23) - 0.5f);
            const float jag = (hash01(x0 + cx, y0 + cy, 37) - 0.5f) * 5.0f;
            depth[k] = std::max(2.0f, keel * shape * lumps + jag * std::min(u * 4.0f, 1.0f));
        }
    }

    // Colour: the field's art, darkening toward the keel.
    float base[3] = {150.0f, 148.0f, 144.0f};
    if (rgb_n > 0) {
        for (int c = 0; c < 3; ++c) base[c] = static_cast<float>(rgb[c] / rgb_n);
    }
    constexpr int kShades = 8;
    for (int s = 0; s < kShades; ++s) {
        const float f = 0.24f + 0.075f * static_cast<float>(s);
        std::uint32_t c = 0xFF000000u;
        for (int k = 0; k < 3; ++k) {
            c |= static_cast<std::uint32_t>(std::clamp(std::lround(base[k] * f), 0L, 255L)) << (8 * k);
        }
        out->palette[static_cast<std::size_t>(s)] = c;
    }
    // The inside of the body, near black: the rim's art dithers out into the
    // void, and through its holes the camera must see darkness, not the sky
    // behind the rock nor the underside's lit facets.
    constexpr int kInside = kShades;
    out->palette[kInside] = 0xFF050404u;

    const float base_y = static_cast<float>(heights.base()) * kCell;
    auto corner = [&](int cx, int cy) {
        const std::size_t k = static_cast<std::size_t>(cy * cw + cx);
        return Vec3{static_cast<float>(x0 + cx) * kCell, base_y - out->drop[k] - depth[k],
                    static_cast<float>(y0 + cy + heights.base()) * kCell};
    };
    out->underside.reserve(static_cast<std::size_t>(drawn_n) * 12u);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (!drawn[static_cast<std::size_t>(y * w + x)]) continue;
            const Vec3 q[4] = {corner(x, y), corner(x + 1, y), corner(x + 1, y + 1), corner(x, y + 1)};
            const float u = std::clamp(to_void[static_cast<std::size_t>(y * w + x)] / inradius, 0.0f, 1.0f);
            const int shade = std::clamp(
                static_cast<int>(std::lround(6.0f - 4.0f * u + (hash01(x0 + x, y0 + y, 53) - 0.5f) * 3.0f)), 0,
                kShades - 1);
            push_quad(out->underside, q, shade, 1.0f);
            const Vec3 inner[4] = {q[0], q[3], q[2], q[1]};
            push_quad(out->underside, inner, kInside, 1.0f);
        }
    }
}

void bend_floating_terrain(const FloatingRock& rock, TerrainMesh* mesh) {
    if (!rock.valid() || !mesh) return;
    const int cw = rock.w + 1, ch = rock.h + 1;
    auto drop_at = [&](float lx, float lz) {
        const float fx = std::clamp(lx / kCell, 0.0f, static_cast<float>(rock.w));
        const float fz = std::clamp(lz / kCell, 0.0f, static_cast<float>(rock.h));
        const int ix = std::min(static_cast<int>(fx), cw - 2), iz = std::min(static_cast<int>(fz), ch - 2);
        const float tx = fx - static_cast<float>(ix), tz = fz - static_cast<float>(iz);
        auto d = [&](int x, int z) { return rock.drop[static_cast<std::size_t>(z * cw + x)]; };
        const float top = d(ix, iz) + (d(ix + 1, iz) - d(ix, iz)) * tx;
        const float bottom = d(ix, iz + 1) + (d(ix + 1, iz + 1) - d(ix, iz + 1)) * tx;
        return top + (bottom - top) * tz;
    };
    for (TileVertex& v : mesh->vertices) v.y -= drop_at(v.x, v.z);
    for (TileVertex& v : mesh->light) v.y -= drop_at(v.x, v.z);
    for (Vertex& v : mesh->shadow_casters) v.y -= drop_at(v.x, v.z);
}

}  // namespace log2v
