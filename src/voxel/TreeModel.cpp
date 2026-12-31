#include "voxel/TreeModel.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <unordered_map>

#include "core/Env.h"
#include "render/Atlas.h"

namespace log2v {
namespace {

std::uint32_t mix32(std::uint32_t h) {
    h ^= h >> 16;
    h *= 0x7feb352du;
    h ^= h >> 15;
    h *= 0x846ca68bu;
    h ^= h >> 16;
    return h;
}

float unit(std::uint32_t h) { return static_cast<float>(h & 0xFFFFFFu) * (1.0f / 16777216.0f); }

// Smooth value noise in [-1, 1] over a box of voxels, features `scale` voxels
// apart per axis: leaf clusters on a crown, bark grain on a trunk.
class Noise {
public:
    Noise(int nx, int ny, int nz, Vec3 scale, std::uint32_t seed)
        : inv_{1.0f / scale.x, 1.0f / scale.y, 1.0f / scale.z} {
        lx_ = static_cast<int>(static_cast<float>(nx) * inv_.x) + 3;
        ly_ = static_cast<int>(static_cast<float>(ny) * inv_.y) + 3;
        lz_ = static_cast<int>(static_cast<float>(nz) * inv_.z) + 3;
        v_.resize(static_cast<std::size_t>(lx_ * ly_ * lz_));
        for (std::size_t i = 0; i < v_.size(); ++i) {
            v_[i] = unit(mix32(static_cast<std::uint32_t>(i) * 0x9E3779B9u ^ seed)) * 2.0f - 1.0f;
        }
    }
    float at(float x, float y, float z) const {
        const float fx = std::max(0.0f, x * inv_.x), fy = std::max(0.0f, y * inv_.y), fz = std::max(0.0f, z * inv_.z);
        const int ix = std::min(static_cast<int>(fx), lx_ - 2);
        const int iy = std::min(static_cast<int>(fy), ly_ - 2);
        const int iz = std::min(static_cast<int>(fz), lz_ - 2);
        auto smooth = [](float t) { t = std::clamp(t, 0.0f, 1.0f); return t * t * (3.0f - 2.0f * t); };
        const float tx = smooth(fx - static_cast<float>(ix)), ty = smooth(fy - static_cast<float>(iy)),
                    tz = smooth(fz - static_cast<float>(iz));
        auto v = [&](int dx, int dy, int dz) {
            return v_[static_cast<std::size_t>(((iz + dz) * ly_ + iy + dy) * lx_ + ix + dx)];
        };
        auto lerp = [](float a, float b, float t) { return a + (b - a) * t; };
        const float x00 = lerp(v(0, 0, 0), v(1, 0, 0), tx), x10 = lerp(v(0, 1, 0), v(1, 1, 0), tx);
        const float x01 = lerp(v(0, 0, 1), v(1, 0, 1), tx), x11 = lerp(v(0, 1, 1), v(1, 1, 1), tx);
        return lerp(lerp(x00, x10, ty), lerp(x01, x11, ty), tz);
    }

private:
    Vec3 inv_;
    int lx_ = 0, ly_ = 0, lz_ = 0;
    std::vector<float> v_;
};

// One colour of a part of the picture, and a pixel drawn in it.
struct Swatch {
    std::uint16_t entry = 0;
    std::uint8_t px = 0, py = 0;  // texel in the drawn tile
    float lum = 0.0f;
    float cum = 0.0f;  // share of the part's pixels this dark or darker
};

// The colours of a part (crown or trunk), darkest first, by how many pixels
// the art draws in each: a lighting value in [0, 1] picks the colour at that
// quantile, so the model's lit and shaded sides use the art's own steps in
// the art's own proportions.
struct Ramp {
    std::vector<Swatch> colours;
    int pick(float q) const {
        for (std::size_t i = 0; i < colours.size(); ++i) {
            if (colours[i].cum >= q) return static_cast<int>(i);
        }
        return static_cast<int>(colours.size()) - 1;
    }
};

struct Ball {
    Vec3 c, r;
};

// A horizontal disc of one voxel layer: a trunk slice or a pine tier's ring.
struct Ring {
    int gy = 0;
    float cx = 0.0f, cz = 0.0f, r = 0.0f;
    float star = 0.0f, phase = 0.0f;  // branch tips: depth of the notches, their angle
    std::uint8_t mat = 0;
};

enum : std::uint8_t { kPartCrown = 0, kPartTrunk = 1, kPartNone = 2 };

constexpr std::uint8_t kCrown = 1, kTrunk = 2;
constexpr std::uint32_t kArtFace = 0x80000000u;
constexpr std::uint32_t kNoFace = 0xFFFFFFFFu;
constexpr float kRagged = 0.16f;  // how far the leaves' noise moves a ball's surface
// Voxel directions: +x (east), -x, +y (up), -y, +z (south), -z.
constexpr int kAxisU[3] = {2, 0, 0}, kAxisV[3] = {1, 2, 1};
// Faces in the ramp's colours: the lighting picked the colour, these keep
// the voxel steps readable (a face turned from the sun a little darker).
constexpr float kRampShade[6] = {0.86f, 0.93f, 1.0f, 0.72f, 0.95f, 0.82f};
// Faces showing the art: its pixels are already shaded by the artist.
constexpr float kArtTopShade = 1.0f, kArtSouthShade = 0.96f;

const std::uint8_t* picture_texel(const std::uint8_t* tile_rgba, const TreePixel& p) {
    const int px = p.tex_x % 8, py = p.tex_y % 8;
    const int sx = (p.entry & 0x0400u) ? 7 - px : px, sy = (p.entry & 0x0800u) ? 7 - py : py;
    return tile_rgba + static_cast<std::size_t>(p.entry & 0x3FFu) * 256 + static_cast<std::size_t>(sy * 8 + sx) * 4;
}

struct TreeShape {
    std::uint32_t seed = 0;
    std::vector<std::uint8_t> parts;  // kPartCrown / kPartTrunk / kPartNone per picture pixel
    std::vector<Ring> rings;
    std::vector<Ball> balls;
};

struct VoxelGrid {
    int ox = 0, oz = 0;
    int nx = 0, ny = 0, nz = 0;
    std::vector<std::uint8_t> mat;

    std::size_t idx(int x, int y, int z) const {
        return static_cast<std::size_t>((z * ny + y) * nx + x);
    }
    bool filled(int x, int y, int z) const {
        if (y < 0) return true;  // the ground
        if (x < 0 || z < 0 || x >= nx || y >= ny || z >= nz) return false;
        return mat[idx(x, y, z)] != 0;
    }
};

// Analyse the 2D picture into crown vs. trunk pixels and 3D primitives (trunk
// rings, oak leaf balls or tiered pine rings).
bool analyze_tree_picture(const TreePicture& pic, TreeShape* out) {
    const int w = pic.w, h = pic.h;
    auto pixel = [&](int x, int y) -> const TreePixel& { return pic.px[static_cast<std::size_t>(y * w + x)]; };

    std::vector<int> width(static_cast<std::size_t>(h), 0), lo(static_cast<std::size_t>(h), w),
        hi(static_cast<std::size_t>(h), -1);
    int top = -1, widest = 0;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (!pixel(x, y).entry) continue;
            ++width[y];
            lo[y] = std::min(lo[y], x);
            hi[y] = std::max(hi[y], x);
        }
        if (width[y] && top < 0) top = y;
        if (width[y] > width[widest]) widest = y;
    }
    if (top < 0) return false;
    int bottom = widest;
    while (bottom < h && width[bottom] * 2 >= width[widest]) ++bottom;
    int trunk_top = h;
    while (trunk_top > 0 && width[trunk_top - 1]) --trunk_top;
    trunk_top = std::max(trunk_top, bottom);
    const bool crown = bottom - top >= 16 && bottom < h;
    // Widest in its lowest third and taller than a round oak canopy: a pine, a cone of tiers round the trunk.
    const bool upright = crown && (widest - top) * 3 >= (bottom - top) * 2 &&
                         (bottom - top) * 5 > width[widest] * 4;
    auto crown_part = [&](int x, int y) {
        return crown && (y < trunk_top || (!upright && !pixel(x, y).stem));
    };
    auto mid = [&](int y) { return static_cast<float>(lo[y] + hi[y] + 1) * 0.5f; };
    auto half = [&](int y) { return static_cast<float>(hi[y] + 1 - lo[y]) * 0.5f; };

    out->seed = mix32(static_cast<std::uint32_t>(static_cast<int>(pic.x0)) * 73856093u ^
                      static_cast<std::uint32_t>(static_cast<int>(pic.foot_z)) * 19349663u ^
                      static_cast<std::uint32_t>(static_cast<int>(pic.floor_y)) * 83492791u);
    std::uint32_t rng_state = out->seed | 1u;
    auto rnd = [&] {
        rng_state = mix32(rng_state + 0x9E3779B9u);
        return unit(rng_state);
    };

    // Trunk: per art row, fit a straight stem of median upper thickness flaring at the roots.
    const int trunk_from = crown ? trunk_top : top;
    std::vector<float> tc(static_cast<std::size_t>(h), 0.0f), tr(static_cast<std::size_t>(h), 0.0f);
    std::vector<int> valid;
    for (int y = trunk_from; y < h; ++y) {
        int a = w, b = -1;
        for (int pass = 0; pass < 2 && b < 0; ++pass) {
            for (int x = 0; x < w; ++x) {
                const TreePixel& p = pixel(x, y);
                if (!p.entry) continue;
                if (pass == 0 ? !p.stem : crown_part(x, y)) continue;
                a = std::min(a, x);
                b = std::max(b, x);
            }
        }
        if (b < 0) continue;
        tc[y] = static_cast<float>(a + b + 1) * 0.5f;
        tr[y] = std::max(1.5f, static_cast<float>(b + 1 - a) * 0.5f);
        valid.push_back(y);
    }
    const bool has_trunk = !valid.empty();
    float r_ref = 2.0f;
    if (has_trunk) {
        for (int y = trunk_from; y < h; ++y) {
            if (tr[y] > 0.0f) continue;
            int best = valid.front();
            for (const int v : valid) {
                if (std::abs(v - y) < std::abs(best - y)) best = v;
            }
            tc[y] = tc[best];
            tr[y] = tr[best];
        }
        std::vector<float> smooth(tr);
        for (int y = trunk_from; y < h; ++y) {
            const int a = std::max(trunk_from, y - 1), b = std::min(h - 1, y + 1);
            float s = 0.0f;
            for (int k = a; k <= b; ++k) s += tr[k];
            smooth[y] = s / static_cast<float>(b - a + 1);
        }
        tr = smooth;
        std::vector<float> upper;
        const int roots = trunk_from + std::max(1, (h - trunk_from) * 3 / 4);
        for (int y = trunk_from; y < std::min(h, roots); ++y) upper.push_back(tr[y]);
        std::nth_element(upper.begin(), upper.begin() + static_cast<long>(upper.size() / 2), upper.end());
        r_ref = std::max(1.5f, upper[upper.size() / 2]);

        double sy = 0, sc = 0, syy = 0, syc = 0;
        int n = 0;
        for (int y = trunk_from; y < std::min(h, roots); ++y) {
            if (tr[y] > 1.5f * r_ref + 1.0f) continue;
            sy += y;
            sc += tc[y];
            syy += static_cast<double>(y) * y;
            syc += static_cast<double>(y) * tc[y];
            ++n;
        }
        if (n > 0) {
            const double det = n * syy - sy * sy;
            const double b = n > 2 && det > 1e-6 ? (n * syc - sy * sc) / det : 0.0;
            const double a = (sc - b * sy) / n;
            for (int y = trunk_from; y < h; ++y) tc[y] = static_cast<float>(a + b * y);
        }
        for (int y = trunk_from; y < h; ++y) {
            tr[y] = y < roots ? r_ref : std::max(tr[y], y > trunk_from ? tr[y - 1] : r_ref);
        }
    }

    // Partition picture pixels into crown, trunk, or ignored periphery (e.g. wide roots).
    out->parts.assign(static_cast<std::size_t>(w * h), kPartNone);
    {
        std::vector<std::uint32_t> queue;
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                if (!pixel(x, y).entry) continue;
                std::uint8_t& part = out->parts[static_cast<std::size_t>(y * w + x)];
                if (crown_part(x, y)) {
                    part = kPartCrown;
                    queue.push_back(static_cast<std::uint32_t>(y * w + x));
                } else if (!crown || y < trunk_from || tr[y] <= 0.0f ||
                           std::abs(static_cast<float>(x) + 0.5f - tc[y]) <= tr[y] + 0.5f) {
                    part = kPartTrunk;
                }
            }
        }
        for (std::size_t q = 0; q < queue.size(); ++q) {
            const int x = static_cast<int>(queue[q] % static_cast<std::uint32_t>(w));
            const int y = static_cast<int>(queue[q] / static_cast<std::uint32_t>(w));
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    const int nx2 = x + dx, ny2 = y + dy;
                    if (nx2 < 0 || ny2 < 0 || nx2 >= w || ny2 >= h || !pixel(nx2, ny2).entry) continue;
                    std::uint8_t& part = out->parts[static_cast<std::size_t>(ny2 * w + nx2)];
                    if (part != kPartNone || crown_part(nx2, ny2)) continue;
                    part = kPartCrown;
                    queue.push_back(static_cast<std::uint32_t>(ny2 * w + nx2));
                }
            }
        }
    }

    const float zt = -r_ref;  // the trunk's axis, behind the foot's plane
    float crown_top_gy = 0.0f;
    if (has_trunk) {
        for (int y = trunk_from; y < h; ++y) {
            out->rings.push_back(Ring{h - 1 - y, tc[y], zt, tr[y], 0.0f, 0.0f, kTrunk});
        }
    }

    if (crown && !upright) {
        // Broadleaf canopy: clump of leaf balls round a core.
        const float a = half(widest), cx = mid(widest);
        const float rows = static_cast<float>(bottom - top);
        const float b = std::clamp(0.36f * rows, 0.5f * a, a);
        const float c = 0.92f * a;
        const float e = std::sqrt(c * c + b * b);
        const float rc = static_cast<float>(bottom) + 0.35f * (2.0f * e - rows) - e;
        const float hc = std::max(static_cast<float>(h) + zt - rc, b + 2.0f);
        const Vec3 centre{cx, hc, zt};
        out->balls.push_back(Ball{centre, Vec3{0.78f * a, 0.78f * b, 0.78f * c}});
        const int n = std::clamp(static_cast<int>(std::lround(a / 4.0f)), 7, 14);
        const float spin = rnd() * 6.2831853f;
        for (int i = 0; i < n; ++i) {
            const float t = (static_cast<float>(i) + 0.5f) / static_cast<float>(n);
            const float uy = 1.0f - 1.6f * t;
            const float ur = std::sqrt(std::max(0.0f, 1.0f - uy * uy));
            const float th = static_cast<float>(i) * 2.3999632f + spin;
            const Vec3 d{ur * std::cos(th), uy, ur * std::sin(th)};
            const float s = 0.42f * (0.85f + 0.3f * rnd());
            const Vec3 p = centre + Vec3{d.x * 0.55f * a, d.y * 0.55f * b, d.z * 0.55f * c};
            out->balls.push_back(Ball{p, Vec3{s * a, s * b * 1.15f, s * c}});
        }
        crown_top_gy = hc;
    } else if (crown) {
        // Pine: overlapping tiers of notched branch cones round the trunk.
        std::vector<float> env(static_cast<std::size_t>(h), 0.0f);
        float base_r = 0.0f;
        for (int y = top; y < trunk_top; ++y) {
            for (int k = std::max(top, y - 3); k <= std::min(trunk_top - 1, y + 3); ++k) {
                if (width[k]) env[y] = std::max(env[y], half(k));
            }
            base_r = std::max(base_r, env[y]);
        }
        const int lift = static_cast<int>(std::lround(0.45f * base_r));
        const int rows = trunk_top - top;
        const int tiers = std::clamp(static_cast<int>(std::lround(static_cast<float>(rows) / 18.0f)), 2, 7);
        const float cx = has_trunk ? tc[trunk_from] : mid(widest);
        for (int t = 0; t < tiers; ++t) {
            const int a = top + rows * t / tiers, b = top + rows * (t + 1) / tiers - 1;
            const int a_up = t == 0 ? top : a - (b - a + 1) * 2 / 5;
            float rim = 0.0f;
            for (int y = a; y <= b; ++y) rim = std::max(rim, env[y]);
            const float r_top = t == 0 ? 0.5f : 0.33f * rim;
            const float phase = static_cast<float>(t) * 1.7f + 0.4f + rnd();
            for (int y = a_up; y <= b + 2; ++y) {
                const float f = std::clamp(static_cast<float>(y - a_up) / static_cast<float>(std::max(1, b - a_up)), 0.0f, 1.0f);
                float r = r_top + (rim - r_top) * f;
                float star = 0.08f + 0.22f * f;
                if (y > b) {
                    star = 0.5f + 0.2f * static_cast<float>(y - b);
                    r *= 0.97f;
                }
                out->rings.push_back(Ring{h - 1 - y + lift, cx, zt, std::max(0.5f, r), star, phase, kCrown});
            }
        }
        crown_top_gy = static_cast<float>(h - trunk_top + lift) + 0.4f * static_cast<float>(rows);
    }
    if (has_trunk && crown) {
        const float r_up = std::max(1.5f, std::min(tr[trunk_from], r_ref));
        for (int gy = h - trunk_from; gy < static_cast<int>(crown_top_gy); ++gy) {
            out->rings.push_back(Ring{gy, tc[trunk_from], zt, r_up, 0.0f, 0.0f, kTrunk});
        }
    }
    if (out->rings.empty() && out->balls.empty()) return false;

    static const bool debug = env::flag("LOG2V_DEBUG_TREES");
    if (debug) {
        std::fprintf(stderr, "[tree] at %.0f,%.0f,%.0f picture %dx%d rows top %d widest %d (w %d) bottom %d trunk %d-%d"
                             " crown %d upright %d trunk r %.1f rings %zu balls %zu\n",
                     pic.x0, pic.floor_y, pic.foot_z, w, h, top, widest, width[widest], bottom, trunk_from, h,
                     crown, upright, r_ref, out->rings.size(), out->balls.size());
        for (int y = top; y < h; y += 4) {
            std::fprintf(stderr, "[tree]   row %3d width %3d extent %3d-%3d trunk r %.1f\n", y, width[y], lo[y], hi[y],
                         tr[y]);
        }
    }
    return true;
}

// Compute tight voxel grid bounds for a tree shape.
bool allocate_voxel_grid(const TreeShape& shape, VoxelGrid* g) {
    float bx0 = 1e9f, bx1 = -1e9f, by1 = 0.0f, bz0 = 1e9f, bz1 = -1e9f;
    for (const Ring& r : shape.rings) {
        bx0 = std::min(bx0, r.cx - r.r - 1.0f);
        bx1 = std::max(bx1, r.cx + r.r + 1.0f);
        bz0 = std::min(bz0, r.cz - r.r - 1.0f);
        bz1 = std::max(bz1, r.cz + r.r + 1.0f);
        by1 = std::max(by1, static_cast<float>(r.gy + 1));
    }
    for (const Ball& b : shape.balls) {
        const Vec3 r = b.r * (1.0f + kRagged + 0.02f);
        bx0 = std::min(bx0, b.c.x - r.x);
        bx1 = std::max(bx1, b.c.x + r.x);
        bz0 = std::min(bz0, b.c.z - r.z);
        bz1 = std::max(bz1, b.c.z + r.z);
        by1 = std::max(by1, b.c.y + r.y);
    }
    g->ox = static_cast<int>(std::floor(bx0)) - 2;
    g->oz = static_cast<int>(std::floor(bz0)) - 2;
    g->nx = static_cast<int>(std::ceil(bx1)) + 2 - g->ox;
    g->nz = static_cast<int>(std::ceil(bz1)) + 2 - g->oz;
    g->ny = static_cast<int>(std::ceil(by1)) + 2;
    if (g->nx <= 0 || g->ny <= 0 || g->nz <= 0 ||
        static_cast<long>(g->nx) * g->ny * g->nz > 8l * 1024 * 1024) {
        return false;
    }
    g->mat.assign(static_cast<std::size_t>(g->nx * g->ny * g->nz), 0);
    return true;
}

// Rasterise rings and leaf balls into `g`, then seal enclosed interior hollows.
void voxelize_tree(const TreeShape& shape, const Noise& leaves, VoxelGrid* g) {
    const int ox = g->ox, oz = g->oz, nx = g->nx, ny = g->ny, nz = g->nz;
    for (const Ring& r : shape.rings) {
        if (r.gy < 0 || r.gy >= ny) continue;
        const int x0 = static_cast<int>(std::floor(r.cx - r.r)) - ox - 1;
        const int x1 = static_cast<int>(std::ceil(r.cx + r.r)) - ox + 1;
        const int z0 = static_cast<int>(std::floor(r.cz - r.r)) - oz - 1;
        const int z1 = static_cast<int>(std::ceil(r.cz + r.r)) - oz + 1;
        for (int z = std::max(0, z0); z < std::min(nz, z1); ++z) {
            for (int x = std::max(0, x0); x < std::min(nx, x1); ++x) {
                const float dx = static_cast<float>(x + ox) + 0.5f - r.cx;
                const float dz = static_cast<float>(z + oz) + 0.5f - r.cz;
                float lim = r.r;
                if (r.star > 0.0f) {
                    const float ang = std::atan2(dz, dx);
                    lim *= 1.0f - r.star * 0.5f * (1.0f - std::cos(7.0f * ang + r.phase));
                    lim *= 1.0f + 0.1f * leaves.at(static_cast<float>(x), static_cast<float>(r.gy), static_cast<float>(z));
                }
                if (dx * dx + dz * dz > lim * lim) continue;
                std::uint8_t& m = g->mat[g->idx(x, r.gy, z)];
                if (r.mat == kCrown || !m) m = r.mat;
            }
        }
    }
    constexpr float kOut = (1.0f + kRagged) * (1.0f + kRagged);
    constexpr float kIn = (1.0f - kRagged) * (1.0f - kRagged);
    for (const Ball& b : shape.balls) {
        const Vec3 r = b.r * (1.0f + kRagged + 0.02f);
        const int x0 = std::max(0, static_cast<int>(std::floor(b.c.x - r.x)) - ox);
        const int x1 = std::min(nx, static_cast<int>(std::ceil(b.c.x + r.x)) - ox + 1);
        const int y0 = std::max(0, static_cast<int>(std::floor(b.c.y - r.y)));
        const int y1 = std::min(ny, static_cast<int>(std::ceil(b.c.y + r.y)) + 1);
        const int z0 = std::max(0, static_cast<int>(std::floor(b.c.z - r.z)) - oz);
        const int z1 = std::min(nz, static_cast<int>(std::ceil(b.c.z + r.z)) - oz + 1);
        for (int z = z0; z < z1; ++z) {
            const float dz = (static_cast<float>(z + oz) + 0.5f - b.c.z) / b.r.z;
            for (int y = y0; y < y1; ++y) {
                const float dy = (static_cast<float>(y) + 0.5f - b.c.y) / b.r.y;
                const float rest = kOut - dy * dy - dz * dz;
                if (rest < 0.0f) continue;
                const float half = std::sqrt(rest) * b.r.x;
                const int xa = std::max(x0, static_cast<int>(std::floor(b.c.x - half - 0.5f)) - ox);
                const int xb = std::min(x1, static_cast<int>(std::ceil(b.c.x + half - 0.5f)) - ox + 1);
                for (int x = xa; x < xb; ++x) {
                    const float dx = (static_cast<float>(x + ox) + 0.5f - b.c.x) / b.r.x;
                    const float q = dx * dx + dy * dy + dz * dz;
                    if (q > kOut) continue;
                    std::uint8_t& m = g->mat[g->idx(x, y, z)];
                    if (m == kCrown) continue;
                    if (q > kIn) {
                        const float lim = 1.0f + kRagged * leaves.at(static_cast<float>(x), static_cast<float>(y), static_cast<float>(z));
                        if (q > lim * lim) continue;
                    }
                    m = kCrown;
                }
            }
        }
    }

    // Fill closed interior hollows via 3-axis visibility passes + border BFS.
    const std::size_t sx = 1, sy = static_cast<std::size_t>(nx), sz = static_cast<std::size_t>(nx * ny);
    std::vector<std::uint8_t> outside(g->mat.size(), 0);
    for (int z = 0; z < nz; ++z) {
        for (int y = 0; y < ny; ++y) {
            const std::size_t row = g->idx(0, y, z);
            for (int x = 0; x < nx && !g->mat[row + static_cast<std::size_t>(x)]; ++x) outside[row + static_cast<std::size_t>(x)] = 1;
            for (int x = nx - 1; x >= 0 && !g->mat[row + static_cast<std::size_t>(x)]; --x) outside[row + static_cast<std::size_t>(x)] = 1;
        }
    }
    std::vector<std::uint8_t> open(static_cast<std::size_t>(std::max(nx, nx * ny)));
    for (int z = 0; z < nz; ++z) {
        for (int dir = 0; dir < 2; ++dir) {
            std::fill(open.begin(), open.begin() + nx, 1);
            for (int k = 0; k < ny; ++k) {
                const int y = dir == 0 ? k : ny - 1 - k;
                const std::size_t row = g->idx(0, y, z);
                for (int x = 0; x < nx; ++x) {
                    std::uint8_t& o = open[static_cast<std::size_t>(x)];
                    o = o && !g->mat[row + static_cast<std::size_t>(x)];
                    if (o) outside[row + static_cast<std::size_t>(x)] = 1;
                }
            }
        }
    }
    for (int dir = 0; dir < 2; ++dir) {
        std::fill(open.begin(), open.begin() + nx * ny, 1);
        for (int k = 0; k < nz; ++k) {
            const int z = dir == 0 ? k : nz - 1 - k;
            const std::size_t plane = g->idx(0, 0, z);
            for (std::size_t j = 0; j < sz; ++j) {
                std::uint8_t& o = open[j];
                o = o && !g->mat[plane + j];
                if (o) outside[plane + j] = 1;
            }
        }
    }
    const std::size_t step[6] = {sx, sy, sz, sx, sy, sz};
    auto joins = [&](std::size_t i) {
        for (int k = 0; k < 6; ++k) {
            const std::size_t j = k < 3 ? i + step[k] : i - step[k];
            if (outside[j]) return true;
        }
        return false;
    };
    std::vector<std::uint32_t> queue;
    for (std::size_t i = 0; i < g->mat.size(); ++i) {
        if (g->mat[i] || outside[i] || !joins(i)) continue;
        outside[i] = 1;
        queue.push_back(static_cast<std::uint32_t>(i));
    }
    for (std::size_t q = 0; q < queue.size(); ++q) {
        const std::size_t i = queue[q];
        for (int k = 0; k < 6; ++k) {
            const std::size_t j = k < 3 ? i + step[k] : i - step[k];
            if (g->mat[j] || outside[j]) continue;
            outside[j] = 1;
            queue.push_back(static_cast<std::uint32_t>(j));
        }
    }
    for (std::size_t i = 0; i < g->mat.size(); ++i) {
        if (!g->mat[i] && !outside[i]) g->mat[i] = kCrown;
    }
}

// Per art pixel, find the front/top voxel face met by the default 45-degree camera ray.
std::vector<std::uint32_t> raycast_art_hits(const TreePicture& pic, const VoxelGrid& g) {
    const int w = pic.w, h = pic.h;
    std::vector<std::uint32_t> hit(static_cast<std::size_t>(w * h), kNoFace);
    for (int r = 0; r < h; ++r) {
        for (int x = 0; x < w; ++x) {
            if (!pic.px[static_cast<std::size_t>(r * w + x)].entry) continue;
            const int gx = x - g.ox;
            if (gx < 0 || gx >= g.nx) continue;
            for (int gy = g.ny - 1; gy >= 0; --gy) {
                const int za = gy + r - h + 1 - g.oz, zb = za - 1;
                if (za >= 0 && za < g.nz && g.mat[g.idx(gx, gy, za)]) {
                    hit[static_cast<std::size_t>(r * w + x)] = static_cast<std::uint32_t>(g.idx(gx, gy, za) * 2);
                    break;
                }
                if (zb >= 0 && zb < g.nz && g.mat[g.idx(gx, gy, zb)]) {
                    hit[static_cast<std::size_t>(r * w + x)] = static_cast<std::uint32_t>(g.idx(gx, gy, zb) * 2 + 1);
                    break;
                }
            }
        }
    }
    return hit;
}

// Build luminance-sorted quantile colour ramps for crown (0) and trunk (1).
bool build_colour_ramps(const TreePicture& pic, const std::uint8_t* tile_rgba,
                        const std::vector<std::uint8_t>& parts, Ramp ramps[2]) {
    struct Count {
        Swatch s;
        int n = 0;
    };
    const int w = pic.w, h = pic.h;
    std::unordered_map<std::uint32_t, Count> counts[2];
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const TreePixel& p = pic.px[static_cast<std::size_t>(y * w + x)];
            if (!p.entry) continue;
            const std::uint8_t* t = picture_texel(tile_rgba, p);
            if (t[3] == 0) continue;
            const std::uint32_t rgb = static_cast<std::uint32_t>(t[0]) | (static_cast<std::uint32_t>(t[1]) << 8) |
                                      (static_cast<std::uint32_t>(t[2]) << 16);
            const std::uint8_t part = parts[static_cast<std::size_t>(y * w + x)];
            if (part == kPartNone) continue;
            Count& c = counts[part][rgb];
            if (!c.n) {
                c.s.entry = p.entry;
                c.s.px = static_cast<std::uint8_t>(p.tex_x % 8);
                c.s.py = static_cast<std::uint8_t>(p.tex_y % 8);
                c.s.lum = 0.30f * t[0] + 0.59f * t[1] + 0.11f * t[2];
            }
            ++c.n;
        }
    }
    for (int part = 0; part < 2; ++part) {
        std::vector<Count> list;
        int total = 0;
        for (const auto& kv : counts[part]) {
            list.push_back(kv.second);
            total += kv.second.n;
        }
        if (part == 1 && !counts[0].empty()) {
            // Exclude leaf greens that overlap the trunk so bark sides do not fleck green.
            int crown_total = 0;
            for (const auto& kv : counts[0]) crown_total += kv.second.n;
            std::vector<Count> bark;
            for (const Count& c : list) {
                const std::uint8_t* t = picture_texel(tile_rgba, TreePixel{c.s.entry, c.s.px, c.s.py, false});
                const std::uint32_t rgb = static_cast<std::uint32_t>(t[0]) | (static_cast<std::uint32_t>(t[1]) << 8) |
                                          (static_cast<std::uint32_t>(t[2]) << 16);
                const auto in_crown = counts[0].find(rgb);
                const int nc = in_crown == counts[0].end() ? 0 : in_crown->second.n;
                if (static_cast<long>(nc) * total <= static_cast<long>(c.n) * crown_total) bark.push_back(c);
            }
            if (!bark.empty()) {
                total = 0;
                for (const Count& c : bark) total += c.n;
                list.swap(bark);
            }
        }
        std::sort(list.begin(), list.end(), [](const Count& a, const Count& b) { return a.s.lum < b.s.lum; });
        if (list.size() > 250) list.resize(250);
        int run = 0;
        for (Count& c : list) {
            run += c.n;
            c.s.cum = static_cast<float>(run) / static_cast<float>(std::max(1, total));
            ramps[part].colours.push_back(c.s);
        }
    }
    if (ramps[0].colours.empty()) ramps[0] = ramps[1];
    if (ramps[1].colours.empty()) {
        ramps[1] = ramps[0];
        for (Swatch& s : ramps[1].colours) s.cum = std::min(1.0f, s.cum * 2.5f);
    }
    return !ramps[0].colours.empty();
}

// Rank surface voxels by sun lighting, self-shadow, neighbourhood bumpiness and
// noise, then assign each voxel the colour at its quantile in the art's ramp.
std::vector<std::uint8_t> shade_surface_voxels(const VoxelGrid& g, const Noise& leaves,
                                               const Noise& bark, const Ramp ramps[2]) {
    const int nx = g.nx, ny = g.ny, nz = g.nz;
    const Vec3 sun = sun_direction();
    std::vector<std::uint8_t> colour(g.mat.size(), 255);
    struct Lit {
        float l = 0.0f;
        std::uint32_t i = 0;
    };
    std::vector<Lit> lit[2];

    const int words = (nx + 63) / 64 + 1;
    std::vector<std::uint64_t> bits(static_cast<std::size_t>(words) * static_cast<std::size_t>(ny * nz), 0);
    for (int z = 0; z < nz; ++z) {
        for (int y = 0; y < ny; ++y) {
            std::uint64_t* row = &bits[static_cast<std::size_t>(z * ny + y) * static_cast<std::size_t>(words)];
            const std::uint8_t* m = &g.mat[g.idx(0, y, z)];
            for (int x = 0; x < nx; ++x) {
                if (m[x]) row[x >> 6] |= std::uint64_t{1} << (x & 63);
            }
        }
    }
    auto row_bits = [&](int x, int y, int z) -> unsigned {
        const std::uint64_t* row = &bits[static_cast<std::size_t>(z * ny + y) * static_cast<std::size_t>(words)];
        const int wi = x >> 6, b = x & 63;
        std::uint64_t v = row[wi] >> b;
        if (b > 59) v |= row[wi + 1] << (64 - b);
        return static_cast<unsigned>(v & 31u);
    };
    int five_count[32], five_sum[32];
    for (unsigned p = 0; p < 32; ++p) {
        five_count[p] = five_sum[p] = 0;
        for (int k = 0; k < 5; ++k) {
            if (p >> k & 1u) {
                ++five_count[p];
                five_sum[p] += k - 2;
            }
        }
    }
    const std::size_t sy = static_cast<std::size_t>(nx), sz = static_cast<std::size_t>(nx * ny);
    for (int z = 0; z < nz; ++z) {
        for (int y = 0; y < ny; ++y) {
            for (int x = 0; x < nx; ++x) {
                const std::size_t i = g.idx(x, y, z);
                if (!g.mat[i]) continue;
                const bool inner = x >= 2 && z >= 2 && y >= 2 && x + 2 < nx && y + 2 < ny && z + 2 < nz;
                if (inner ? g.mat[i + 1] && g.mat[i - 1] && g.mat[i + sy] && g.mat[i - sy] && g.mat[i + sz] && g.mat[i - sz]
                          : g.filled(x + 1, y, z) && g.filled(x - 1, y, z) && g.filled(x, y + 1, z) &&
                                g.filled(x, y - 1, z) && g.filled(x, y, z + 1) && g.filled(x, y, z - 1)) {
                    continue;
                }
                int gx = 0, gy = 0, gz = 0, full = 0;
                if (inner) {
                    for (int dz = -2; dz <= 2; ++dz) {
                        for (int dy = -2; dy <= 2; ++dy) {
                            const unsigned five = row_bits(x - 2, y + dy, z + dz);
                            gx += five_sum[five];
                            gy += dy * five_count[five];
                            gz += dz * five_count[five];
                            full += five_count[five];
                        }
                    }
                    --full;
                } else {
                    for (int dz = -2; dz <= 2; ++dz) {
                        for (int dy = -2; dy <= 2; ++dy) {
                            for (int dx = -2; dx <= 2; ++dx) {
                                if (!(dx | dy | dz) || !g.filled(x + dx, y + dy, z + dz)) continue;
                                gx += dx, gy += dy, gz += dz;
                                ++full;
                            }
                        }
                    }
                }
                const Vec3 grad{static_cast<float>(gx), static_cast<float>(gy), static_cast<float>(gz)};
                const Vec3 n = dot(grad, grad) > 0.25f ? normalize(grad * -1.0f) : Vec3{0.0f, 1.0f, 0.0f};
                float l = 0.45f * dot(n, sun);
                Vec3 q{static_cast<float>(x) + 0.5f + n.x, static_cast<float>(y) + 0.5f + n.y,
                       static_cast<float>(z) + 0.5f + n.z};
                for (int step = 0; step < 64; ++step) {
                    q += sun;
                    const int qx = static_cast<int>(std::floor(q.x)), qy = static_cast<int>(std::floor(q.y));
                    const int qz = static_cast<int>(std::floor(q.z));
                    if (qx < 0 || qz < 0 || qx >= nx || qy >= ny || qz >= nz) break;
                    if (qy >= 0 && g.mat[g.idx(qx, qy, qz)]) {
                        l -= 0.55f;
                        break;
                    }
                }
                const float bump = (74.0f - static_cast<float>(full)) / 124.0f;
                l += bump > 0.0f ? std::min(0.08f, bump * 0.6f) : bump * 1.4f;
                const bool trunk = g.mat[i] == kTrunk;
                const float fx = static_cast<float>(x), fy = static_cast<float>(y), fz = static_cast<float>(z);
                l += trunk ? 0.25f * bark.at(fx, fy, fz) : 0.18f * leaves.at(fx * 0.6f, fy * 0.6f, fz * 0.6f);
                lit[trunk ? 1 : 0].push_back(Lit{l, static_cast<std::uint32_t>(i)});
            }
        }
    }
    for (int part = 0; part < 2; ++part) {
        std::vector<Lit>& list = lit[part];
        std::sort(list.begin(), list.end(), [](const Lit& a, const Lit& b) { return a.l < b.l; });
        for (std::size_t k = 0; k < list.size(); ++k) {
            const float q = (static_cast<float>(k) + 0.5f) / static_cast<float>(list.size());
            colour[list[k].i] = static_cast<std::uint8_t>(ramps[part].pick(q));
        }
    }
    return colour;
}

// Extract exposed voxel faces per slice and greedy-merge them into quads.
void emit_merged_faces(const TreePicture& pic, const VoxelGrid& g,
                       const std::vector<std::uint8_t>& parts,
                       const std::vector<std::uint32_t>& hit, const Ramp ramps[2],
                       const std::vector<std::uint8_t>& colour, std::vector<TileVertex>* out) {
    const int w = pic.w, h = pic.h;
    const int dims[3] = {g.nx, g.ny, g.nz};
    const float layer_base = kSolidLayer;
    auto uvs = [](std::uint16_t entry) { return tile_uv((entry & 0x0400u) != 0, (entry & 0x0800u) != 0); };
    auto world = [&](const int c[3]) {
        return Vec3{pic.x0 + static_cast<float>(c[0] + g.ox), pic.floor_y + static_cast<float>(c[1]),
                    pic.foot_z + static_cast<float>(c[2] + g.oz)};
    };
    auto art_of = [&](int x, int y, int z, bool south, std::size_t i) -> std::uint32_t {
        const int r = z + g.oz - y + h - (south ? 0 : 1), px = x + g.ox;
        if (r < 0 || r >= h || px < 0 || px >= w) return kNoFace;
        const std::size_t p = static_cast<std::size_t>(r * w + px);
        return hit[p] == static_cast<std::uint32_t>(i * 2 + (south ? 1 : 0)) ? static_cast<std::uint32_t>(p) : kNoFace;
    };
    auto colour_of = [&](std::size_t i) -> int { return colour[i] == 255 ? 0 : colour[i]; };

    struct Face {
        std::uint16_t u, v;
        std::uint32_t key;
    };
    std::vector<std::vector<Face>> slices[6];
    for (int d = 0; d < 6; ++d) slices[d].resize(static_cast<std::size_t>(dims[d / 2]));
    const std::size_t sy = static_cast<std::size_t>(g.nx), sz = static_cast<std::size_t>(g.nx * g.ny);
    for (int z = 0; z < g.nz; ++z) {
        for (int y = 0; y < g.ny; ++y) {
            for (int x = 0; x < g.nx; ++x) {
                const std::size_t i = g.idx(x, y, z);
                const std::uint8_t m = g.mat[i];
                if (!m) continue;
                const bool open[6] = {x + 1 >= g.nx || !g.mat[i + 1], x == 0 || !g.mat[i - 1],
                                      y + 1 >= g.ny || !g.mat[i + sy], y > 0 && !g.mat[i - sy],
                                      z + 1 >= g.nz || !g.mat[i + sz], z == 0 || !g.mat[i - sz]};
                const int c[3] = {x, y, z};
                for (int d = 0; d < 6; ++d) {
                    if (!open[d]) continue;
                    const int a = d / 2;
                    std::uint32_t key = 0;
                    if (d == 2 || d == 4) {
                        const std::uint32_t p = art_of(x, y, z, d == 4, i);
                        if (p != kNoFace && parts[p] == (m == kCrown ? kPartCrown : kPartTrunk)) {
                            key = kArtFace | p;
                        }
                    }
                    if (!key) key = 1u + (m == kTrunk ? 256u : 0u) + static_cast<std::uint32_t>(colour_of(i));
                    slices[d][static_cast<std::size_t>(c[a])].push_back(
                        Face{static_cast<std::uint16_t>(c[kAxisU[a]]), static_cast<std::uint16_t>(c[kAxisV[a]]), key});
                }
            }
        }
    }

    std::vector<std::uint32_t> mask;
    for (int d = 0; d < 6; ++d) {
        const int a = d / 2, sign = d % 2 == 0 ? 1 : -1;
        const int ua = kAxisU[a], va = kAxisV[a];
        const int nu = dims[ua], nv = dims[va];
        mask.assign(static_cast<std::size_t>(nu * nv), 0);
        for (int s = 0; s < dims[a]; ++s) {
            const std::vector<Face>& faces = slices[d][static_cast<std::size_t>(s)];
            if (faces.empty()) continue;
            int vlo = nv, vhi = -1;
            for (const Face& f : faces) {
                mask[static_cast<std::size_t>(f.v * nu + f.u)] = f.key;
                vlo = std::min<int>(vlo, f.v);
                vhi = std::max<int>(vhi, f.v);
            }
            const int plane = s + (sign > 0 ? 1 : 0);
            auto corner = [&](int cu, int cv) {
                int c[3];
                c[a] = plane;
                c[ua] = cu;
                c[va] = cv;
                return world(c);
            };
            for (int v = vlo; v <= vhi; ++v) {
                for (int u = 0; u < nu; ++u) {
                    const std::uint32_t key = mask[static_cast<std::size_t>(v * nu + u)];
                    if (!key) continue;
                    if (key & kArtFace) {
                        const std::uint32_t p0 = key & ~kArtFace;
                        const TreePixel& p = pic.px[p0];
                        const int tx = p.tex_x % 8, ty = p.tex_y % 8;
                        int len = 1;
                        while (u + len < nu && tx + len < 8) {
                            const std::uint32_t k2 = mask[static_cast<std::size_t>(v * nu + u + len)];
                            if (k2 != (kArtFace | (p0 + static_cast<std::uint32_t>(len)))) break;
                            if (pic.px[p0 + static_cast<std::uint32_t>(len)].entry != p.entry) break;
                            ++len;
                        }
                        for (int k = 0; k < len; ++k) mask[static_cast<std::size_t>(v * nu + u + k)] = 0;
                        const UvRect uv = uvs(p.entry);
                        constexpr float kInset = 0.02f;
                        const float tu0 = static_cast<float>(tx) + kInset;
                        const float tu1 = static_cast<float>(tx + len) - kInset;
                        const float tv0 = static_cast<float>(ty) + kInset;
                        const float tv1 = static_cast<float>(ty + 1) - kInset;
                        auto U = [&](float t) { return uv.u0 + (uv.u1 - uv.u0) * (t / 8.0f); };
                        auto V = [&](float t) { return uv.v0 + (uv.v1 - uv.v0) * (t / 8.0f); };
                        const float layer = layer_base + static_cast<float>(p.entry & 0x3FFu);
                        const bool top_face = d == 2;
                        const float sh = top_face ? kArtTopShade : kArtSouthShade;
                        const float v_lo = top_face ? tv0 : tv1, v_hi = top_face ? tv1 : tv0;
                        auto vert = [&](int cu, int cv, float tu, float tv) {
                            const Vec3 q = corner(cu, cv);
                            return TileVertex{q.x, q.y, q.z, U(tu), V(tv), layer, sh, pic.fade};
                        };
                        const TileVertex q0 = vert(u, v, tu0, v_lo), q1 = vert(u + len, v, tu1, v_lo);
                        const TileVertex q2 = vert(u + len, v + 1, tu1, v_hi), q3 = vert(u, v + 1, tu0, v_hi);
                        out->insert(out->end(), {q0, q1, q2, q0, q2, q3});
                        continue;
                    }
                    int wu = 1;
                    while (u + wu < nu && mask[static_cast<std::size_t>(v * nu + u + wu)] == key) ++wu;
                    int hv = 1;
                    while (v + hv < nv) {
                        bool row = true;
                        for (int k = 0; k < wu && row; ++k) {
                            row = mask[static_cast<std::size_t>((v + hv) * nu + u + k)] == key;
                        }
                        if (!row) break;
                        ++hv;
                    }
                    for (int j = 0; j < hv; ++j) {
                        for (int k = 0; k < wu; ++k) mask[static_cast<std::size_t>((v + j) * nu + u + k)] = 0;
                    }
                    const std::uint32_t part = (key - 1u) / 256u, ci = (key - 1u) % 256u;
                    const Swatch& sw = ramps[part].colours[ci];
                    const UvRect uv = uvs(sw.entry);
                    const float tu = uv.u0 + (uv.u1 - uv.u0) * ((static_cast<float>(sw.px) + 0.5f) / 8.0f);
                    const float tv = uv.v0 + (uv.v1 - uv.v0) * ((static_cast<float>(sw.py) + 0.5f) / 8.0f);
                    const float layer = layer_base + static_cast<float>(sw.entry & 0x3FFu);
                    auto vert = [&](int cu, int cv) {
                        const Vec3 q = corner(cu, cv);
                        return TileVertex{q.x, q.y, q.z, tu, tv, layer, kRampShade[d], pic.fade};
                    };
                    const TileVertex q0 = vert(u, v), q1 = vert(u + wu, v), q2 = vert(u + wu, v + hv), q3 = vert(u, v + hv);
                    out->insert(out->end(), {q0, q1, q2, q0, q2, q3});
                }
            }
        }
    }
}

}  // namespace

void build_tree_model(const TreePicture& pic, const std::uint8_t* tile_rgba, std::vector<TileVertex>* out) {
    out->clear();
    if (!tile_rgba || pic.w <= 0 || pic.h <= 0 ||
        pic.px.size() != static_cast<std::size_t>(pic.w * pic.h)) {
        return;
    }
    TreeShape shape;
    if (!analyze_tree_picture(pic, &shape)) return;
    VoxelGrid grid;
    if (!allocate_voxel_grid(shape, &grid)) return;

    const Noise leaves(grid.nx, grid.ny, grid.nz, Vec3{3.0f, 3.0f, 3.0f}, shape.seed ^ 0x51ED27u);
    const Noise bark(grid.nx, grid.ny, grid.nz, Vec3{1.6f, 7.0f, 1.6f}, shape.seed ^ 0xBA4Cu);
    voxelize_tree(shape, leaves, &grid);

    const std::vector<std::uint32_t> hit = raycast_art_hits(pic, grid);
    Ramp ramps[2];
    if (!build_colour_ramps(pic, tile_rgba, shape.parts, ramps)) return;
    const std::vector<std::uint8_t> colour = shade_surface_voxels(grid, leaves, bark, ramps);
    emit_merged_faces(pic, grid, shape.parts, hit, ramps, colour, out);
}

void TreeModels::begin() {
    ++build_;
    used_.clear();
}

bool TreeModels::use(std::uint64_t key, float fade) {
    const auto it = models_.find(key);
    if (it == models_.end()) return false;
    it->second.last_used = build_;
    used_.push_back(Use{key, fade});
    return true;
}

void TreeModels::add(std::uint64_t key, const TreePicture& picture, const std::uint8_t* tile_rgba) {
    if (!tile_rgba || picture.w <= 0 || picture.h <= 0) return;
    auto [it, fresh] = models_.try_emplace(key);
    if (fresh) {
        TreePicture opaque = picture;
        opaque.fade = 1.0f;
        pending_.push_back(Pending{key, std::move(opaque)});
        pending_tiles_ = tile_rgba;
    }
    it->second.last_used = build_;
    used_.push_back(Use{key, picture.fade});
}

TreeModels::~TreeModels() {
    for (const std::unique_ptr<Job>& job : jobs_) job->thread.join();
}

void TreeModels::build(Job* job) {
    static const bool profile = env::profile();
    const auto t0 = std::chrono::steady_clock::now();
    const unsigned cores = std::max(1u, std::thread::hardware_concurrency());
    const std::size_t workers = std::min<std::size_t>(job->pending.size(), std::min(8u, cores));
    std::atomic<std::size_t> next{0};
    auto work = [&] {
        for (std::size_t i = next++; i < job->pending.size(); i = next++) {
            Model& m = job->built[i];
            build_tree_model(job->pending[i].picture, job->tiles.data(), &m.vertices);
            m.lo = Vec3{1e9f, 1e9f, 1e9f};
            m.hi = Vec3{-1e9f, -1e9f, -1e9f};
            for (const TileVertex& v : m.vertices) {
                m.lo = Vec3{std::min(m.lo.x, v.x), std::min(m.lo.y, v.y), std::min(m.lo.z, v.z)};
                m.hi = Vec3{std::max(m.hi.x, v.x), std::max(m.hi.y, v.y), std::max(m.hi.z, v.z)};
            }
        }
    };
    std::vector<std::thread> threads;  // each writes only its own model
    for (std::size_t t = 1; t < workers; ++t) threads.emplace_back(work);
    work();
    for (std::thread& t : threads) t.join();
    if (profile) {
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        std::fprintf(stderr, "[profile] trees: %zu models built in %.2f ms (%zu threads)\n", job->pending.size(), ms,
                     workers);
    }
    job->done.store(true, std::memory_order_release);
}

void TreeModels::end() {
    if (!pending_.empty()) {
        // The widest first: the batch takes as long as its slowest model.
        std::sort(pending_.begin(), pending_.end(), [](const Pending& a, const Pending& b) {
            return a.picture.w * a.picture.h > b.picture.w * b.picture.h;
        });
        auto job = std::make_unique<Job>();
        job->pending = std::move(pending_);
        job->built.resize(job->pending.size());
        job->tiles.assign(pending_tiles_, pending_tiles_ + static_cast<std::size_t>(kBgTiles) * 256);
        Job* raw = job.get();
        job->thread = std::thread(&TreeModels::build, raw);
        jobs_.push_back(std::move(job));
        pending_.clear();
    }
    constexpr std::size_t kKeep = 64;
    if (models_.size() > kKeep) {
        std::vector<std::pair<std::uint64_t, std::uint64_t>> old;
        for (const auto& kv : models_) {
            if (kv.second.last_used != build_) old.emplace_back(kv.second.last_used, kv.first);
        }
        std::sort(old.begin(), old.end());
        for (std::size_t i = 0; i < old.size() && models_.size() > kKeep; ++i) models_.erase(old[i].second);
    }
    if (!async_) collect(true);
    measure_used();
}

bool TreeModels::collect(bool wait) {
    bool any = false;
    for (auto it = jobs_.begin(); it != jobs_.end();) {
        Job& job = **it;
        if (!wait && !job.done.load(std::memory_order_acquire)) {
            ++it;
            continue;
        }
        job.thread.join();
        for (std::size_t i = 0; i < job.pending.size(); ++i) {
            const auto m = models_.find(job.pending[i].key);
            if (m == models_.end() || m->second.built) continue;
            m->second.vertices = std::move(job.built[i].vertices);
            m->second.lo = job.built[i].lo;
            m->second.hi = job.built[i].hi;
            m->second.built = true;
            any = true;
        }
        it = jobs_.erase(it);
    }
    if (any) measure_used();
    return any;
}

void TreeModels::measure_used() {
    used_vertices_ = 0;
    any_ = false;
    for (const Use& u : used_) {
        const auto it = models_.find(u.key);
        if (it == models_.end() || !it->second.built || it->second.vertices.empty()) continue;
        const Model& m = it->second;
        used_vertices_ += m.vertices.size();
        lo_ = any_ ? Vec3{std::min(lo_.x, m.lo.x), std::min(lo_.y, m.lo.y), std::min(lo_.z, m.lo.z)} : m.lo;
        hi_ = any_ ? Vec3{std::max(hi_.x, m.hi.x), std::max(hi_.y, m.hi.y), std::max(hi_.z, m.hi.z)} : m.hi;
        any_ = true;
    }
}

const std::vector<TileVertex>* TreeModels::model(std::uint64_t key) const {
    const auto it = models_.find(key);
    return it == models_.end() || !it->second.built ? nullptr : &it->second.vertices;
}

std::unordered_set<std::uint64_t> TreeModels::kept_keys() const {
    std::unordered_set<std::uint64_t> keys;
    keys.reserve(models_.size());
    for (const auto& [key, model] : models_) keys.insert(key);
    return keys;
}

bool TreeRecorder::use(std::uint64_t key, float fade) {
    if (kept_.count(key) == 0) return false;
    calls_.push_back(Call{key, fade, false, {}});
    return true;
}

void TreeRecorder::add(std::uint64_t key, const TreePicture& picture, const std::uint8_t* tile_rgba) {
    if (!tile_rgba || picture.w <= 0 || picture.h <= 0) return;
    kept_.insert(key);
    calls_.push_back(Call{key, picture.fade, true, picture});
}

void TreeRecorder::replay(TreeModels& models, const std::uint8_t* tile_rgba) const {
    models.begin();
    for (const Call& c : calls_) {
        // A model dropped since the build started has no picture here: that
        // tree waits for the next build.
        if (!models.use(c.key, c.fade) && c.added) models.add(c.key, c.picture, tile_rgba);
    }
    models.end();
}

bool TreeModels::bounds(Vec3* lo, Vec3* hi) const {
    if (!any_) return false;
    *lo = lo_;
    *hi = hi_;
    return true;
}

}  // namespace log2v
