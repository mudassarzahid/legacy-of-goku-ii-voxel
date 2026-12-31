// Tree and prop .vox models on the GPU, and the sun shadow map they cast.
// (Renderer.cpp was one file of 2700 lines; the parts share RendererCommon.h.)
#include "render/ModelBatches.h"
#include "render/Renderer.h"
#include "render/ModelOrbit.h"

#include <algorithm>
#include <atomic>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <thread>
#include "assets/Signature.h"
#include "core/Png.h"
#include "core/Hash.h"
#include "core/Parallel.h"
#include "render/GlCommon.h"
#include "shaders_embedded.h"
#include "render/PropMesh.h"
#include "render/RendererCommon.h"

namespace log2v {

namespace {

std::uint64_t hash_window_mask(const std::bitset<256>* mask) {
    if (!mask || !mask->any()) return 0;
    std::uint64_t h = 1469598103934665603ull;
    for (int i = 0; i < 256; ++i) {
        if (mask->test(static_cast<std::size_t>(i))) {
            h ^= static_cast<std::uint64_t>(i + 1);
            h *= 1099511628211ull;
        }
    }
    return h;
}

struct WindowCluster {
    Vec3 pos_sum{};
    Vec3 norm_sum{};
    int count = 0;
};

// Greedy-meshed static voxel model for world props, buildings, trees, and
// characters: built once and cached on the GPU. Bakes sun-independent corner
// AO (with a ground plane at z < 0) and underside darkening; directional
// sunlight/moonlight and moving shadows evaluate dynamically in the shader.
// When `window_colors` is non-null, clusters exposed window voxels into local
// warm spill lights for nighttime illumination.
// Colours with an alpha below 255 are glass: it hides nothing behind it, and its faces
// come last in `out`, `glass_out` vertices of them.
void build_vox_prop_mesh(const VoxModel& m, float scale, float facing_deg,
                         const std::bitset<256>* window_colors,
                         std::vector<Vertex>* out, Vec3* lo_out, Vec3* hi_out,
                         std::vector<WindowLightRaw>* lights_out, std::size_t* glass_out, bool distant = false) {
    out->clear();
    if (glass_out) *glass_out = 0;
    if (lights_out) lights_out->clear();
    const int sx = m.size_x, sy = m.size_y, sz = m.size_z;
    if (sx <= 0 || sy <= 0 || sz <= 0) return;
    std::vector<std::uint8_t> solid(static_cast<std::size_t>(sx) * sy * sz, 0);
    std::vector<std::uint8_t> glass;  // as `solid`, of see-through voxels; empty when there are none
    std::vector<Vertex> panes;
    auto idx = [&](int x, int y, int z) { return (static_cast<std::size_t>(z) * sy + y) * sx + x; };
    auto is_glass = [&](std::uint8_t color) { return (m.palette[color] >> 24) < 255u; };
    for (const auto& v : m.voxels) {
        if (v.x >= sx || v.y >= sy || v.z >= sz || v.color == 0) continue;
        if (is_glass(v.color)) {
            glass.resize(solid.size(), 0);
            glass[idx(v.x, v.y, v.z)] = 1;
        } else {
            solid[idx(v.x, v.y, v.z)] = v.color;
        }
    }
    // Air reachable from outside the model's box. The generators hollow their
    // models to a 2-voxel shell, and the faces round that enclosed core (43%
    // of an oak's) can never be seen: emitting them doubled the vertex load.
    std::vector<std::uint8_t> outside(solid.size(), 0);
    {
        // Air with a straight line to the box's edge along an axis (nearly
        // all of it, in six linear sweeps), then a fill from that air into
        // the pockets the lines miss.
        const std::size_t stride[3] = {1, static_cast<std::size_t>(sx), static_cast<std::size_t>(sx) * sy};
        const int len[3] = {sx, sy, sz};
        for (int axis = 0; axis < 3; ++axis) {
            const int a1 = axis == 0 ? 1 : 0, a2 = axis == 2 ? 1 : 2;
            for (int j = 0; j < len[a2]; ++j) {
                for (int i = 0; i < len[a1]; ++i) {
                    const std::size_t base = static_cast<std::size_t>(i) * stride[a1] + static_cast<std::size_t>(j) * stride[a2];
                    const std::size_t step = stride[axis];
                    for (int k = 0; k < len[axis] && !solid[base + static_cast<std::size_t>(k) * step]; ++k) {
                        outside[base + static_cast<std::size_t>(k) * step] = 1;
                    }
                    for (int k = len[axis] - 1; k >= 0 && !solid[base + static_cast<std::size_t>(k) * step]; --k) {
                        outside[base + static_cast<std::size_t>(k) * step] = 1;
                    }
                }
            }
        }
        std::vector<std::uint32_t> stack;
        auto reach = [&](std::size_t i, bool from_outside) {
            if (!from_outside || solid[i] || outside[i]) return;
            outside[i] = 1;
            stack.push_back(static_cast<std::uint32_t>(i));
        };
        auto spread = [&](std::size_t i) {
            const int x = static_cast<int>(i % stride[1]);
            const int y = static_cast<int>((i / stride[1]) % static_cast<std::size_t>(sy));
            const int z = static_cast<int>(i / stride[2]);
            if (x > 0) reach(i - 1, true);
            if (x + 1 < sx) reach(i + 1, true);
            if (y > 0) reach(i - stride[1], true);
            if (y + 1 < sy) reach(i + stride[1], true);
            if (z > 0) reach(i - stride[2], true);
            if (z + 1 < sz) reach(i + stride[2], true);
        };
        // Seeds: unmarked air next to marked air.
        for (std::size_t i = 0; i < solid.size(); ++i) {
            if (solid[i] || outside[i]) continue;
            const int x = static_cast<int>(i % stride[1]);
            const int y = static_cast<int>((i / stride[1]) % static_cast<std::size_t>(sy));
            const int z = static_cast<int>(i / stride[2]);
            const bool touches = (x > 0 && outside[i - 1]) || (x + 1 < sx && outside[i + 1]) ||
                                 (y > 0 && outside[i - stride[1]]) || (y + 1 < sy && outside[i + stride[1]]) ||
                                 (z > 0 && outside[i - stride[2]]) || (z + 1 < sz && outside[i + stride[2]]);
            reach(i, touches);
            while (!stack.empty()) {
                const std::size_t c = stack.back();
                stack.pop_back();
                spread(c);
            }
        }
    }
    auto occ = [&](int x, int y, int z) -> bool {
        if (z < 0) return true;  // ground plane: contact AO at the foundation
        if (x < 0 || y < 0 || x >= sx || y >= sy || z >= sz) return false;
        return solid[idx(x, y, z)] != 0;
    };
    const float phi = facing_deg * 3.14159265f / 180.0f;
    const float cs = std::cos(phi), sn = std::sin(phi);
    auto place = [&](float x, float y, float z) {
        const float lx = (x - sx * 0.5f) * scale;
        const float ly = z * scale;
        const float lz = -(y - sy * 0.5f) * scale;
        return Vec3{lx * cs + lz * sn, ly, -lx * sn + lz * cs};
    };

    struct Dir {
        int axis;       // normal axis: 0=x, 1=y, 2=z
        int sign;       // +1 or -1
        int u_axis;     // tangent u axis
        int v_axis;     // tangent v axis
        bool flip_winding;  // true so (du x dv) matches outward CCW normal for GL_CULL_FACE
    };
    static const Dir kDirs[6] = {
        {2, +1, 0, 1, false},  // top (+y world: x x y = +z)
        {2, -1, 0, 1, true},   // bottom (-y world)
        {1, -1, 0, 2, false},  // south / front (+z world when facing=0: x x z = -y)
        {1, +1, 0, 2, true},   // north / back (-z world when facing=0)
        {0, -1, 1, 2, true},   // west (-x world when facing=0: y x z = +x)
        {0, +1, 1, 2, false},  // east (+x world when facing=0)
    };
    const int dims[3] = {sx, sy, sz};
    auto ao_val = [](bool s1, bool s2, bool corner) -> int {
        return (s1 && s2) ? 3 : ((s1 ? 1 : 0) + (s2 ? 1 : 0) + (corner ? 1 : 0));
    };
    const bool fine_actor = (scale <= 0.55f);
    const float ao_step = fine_actor ? 0.068f : 0.095f;
    const bool track_windows = (lights_out != nullptr && window_colors != nullptr && window_colors->any());
    std::map<std::uint64_t, WindowCluster> win_clusters;

    Vec3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
    auto grow = [&](const Vec3& p) {
        lo.x = std::min(lo.x, p.x); lo.y = std::min(lo.y, p.y); lo.z = std::min(lo.z, p.z);
        hi.x = std::max(hi.x, p.x); hi.y = std::max(hi.y, p.y); hi.z = std::max(hi.z, p.z);
    };

    std::vector<std::uint32_t> slice;
    for (int di = 0; di < 6; ++di) {
        const Dir& d = kDirs[di];
        const int n_s = dims[d.axis], n_u = dims[d.u_axis], n_v = dims[d.v_axis];
        int nvec[3] = {0, 0, 0};
        nvec[d.axis] = d.sign;
        const float lnx = static_cast<float>(nvec[0]);
        const float lny = static_cast<float>(nvec[2]);
        const float lnz = static_cast<float>(-nvec[1]);
        const Vec3 wnorm{lnx * cs + lnz * sn, lny, -lnx * sn + lnz * cs};
        // Sun-independent base: downward overhangs stay shadowed, tops/sides
        // receive live directional sun/moon lighting in the fragment shader.
        const float face_shade = (lny < -0.5f) ? (fine_actor ? 0.68f : 0.72f) : 1.00f;

        std::vector<std::vector<std::uint32_t>> by_slice(static_cast<std::size_t>(n_s));
        for (std::size_t vi = 0; vi < m.voxels.size(); ++vi) {
            const auto& vox = m.voxels[vi];
            if (vox.x >= sx || vox.y >= sy || vox.z >= sz || vox.color == 0) continue;
            const int p[3] = {vox.x, vox.y, vox.z};
            const int nb[3] = {p[0] + nvec[0], p[1] + nvec[1], p[2] + nvec[2]};
            if (nb[0] >= 0 && nb[1] >= 0 && nb[2] >= 0 && nb[0] < sx && nb[1] < sy && nb[2] < sz) {
                const std::size_t beside = idx(nb[0], nb[1], nb[2]);
                if (!outside[beside]) continue;  // solid, or the enclosed core
                if (!glass.empty() && glass[beside] && is_glass(vox.color)) continue;
            }
            by_slice[static_cast<std::size_t>(p[d.axis])].push_back(static_cast<std::uint32_t>(vi));
            if (track_windows && lny > -0.5f && lny < 0.5f && window_colors->test(vox.color)) {
                const Vec3 wp = place(static_cast<float>(vox.x) + 0.5f,
                                      static_cast<float>(vox.y) + 0.5f,
                                      static_cast<float>(vox.z) + 0.5f);
                const int bx = static_cast<int>(std::floor(wp.x / 40.0f));
                const int by = static_cast<int>(std::floor(wp.y / 40.0f));
                const int bz = static_cast<int>(std::floor(wp.z / 40.0f));
                const std::uint64_t key =
                    (static_cast<std::uint64_t>(di) << 48) |
                    ((static_cast<std::uint64_t>(static_cast<std::uint16_t>(bx)) & 0xFFFFu) << 32) |
                    ((static_cast<std::uint64_t>(static_cast<std::uint16_t>(by)) & 0xFFFFu) << 16) |
                    (static_cast<std::uint64_t>(static_cast<std::uint16_t>(bz)) & 0xFFFFu);
                WindowCluster& cl = win_clusters[key];
                cl.pos_sum = cl.pos_sum + wp;
                cl.norm_sum = cl.norm_sum + wnorm;
                ++cl.count;
            }
        }

        slice.assign(static_cast<std::size_t>(n_u * n_v), 0);
        for (int s = 0; s < n_s; ++s) {
            const auto& list = by_slice[static_cast<std::size_t>(s)];
            if (list.empty()) continue;
            int u_lo = n_u, u_hi = -1, v_lo = n_v, v_hi = -1;
            for (const std::uint32_t vi : list) {
                const auto& vox = m.voxels[vi];
                const int p[3] = {vox.x, vox.y, vox.z};
                const int u = p[d.u_axis], v = p[d.v_axis];
                u_lo = std::min(u_lo, u); u_hi = std::max(u_hi, u);
                v_lo = std::min(v_lo, v); v_hi = std::max(v_hi, v);
                const int nb[3] = {p[0] + nvec[0], p[1] + nvec[1], p[2] + nvec[2]};
                // At distance individual corner shadows become dark stipple.
                // A flat face also lets equal-colour quads merge across steps.
                if (distant) {
                    slice[static_cast<std::size_t>(v * n_u + u)] = vox.color;
                    continue;
                }
                auto nb_occ = [&](int du, int dv) {
                    int q[3] = {nb[0], nb[1], nb[2]};
                    q[d.u_axis] += du;
                    q[d.v_axis] += dv;
                    return occ(q[0], q[1], q[2]);
                };
                const int a00 = ao_val(nb_occ(-1, 0), nb_occ(0, -1), nb_occ(-1, -1));
                const int a10 = ao_val(nb_occ(+1, 0), nb_occ(0, -1), nb_occ(+1, -1));
                const int a11 = ao_val(nb_occ(+1, 0), nb_occ(0, +1), nb_occ(+1, +1));
                const int a01 = ao_val(nb_occ(-1, 0), nb_occ(0, +1), nb_occ(-1, +1));
                slice[static_cast<std::size_t>(v * n_u + u)] =
                    static_cast<std::uint32_t>(vox.color) |
                    (static_cast<std::uint32_t>(a00) << 8) |
                    (static_cast<std::uint32_t>(a10) << 10) |
                    (static_cast<std::uint32_t>(a11) << 12) |
                    (static_cast<std::uint32_t>(a01) << 14);
            }
            const float face_s = static_cast<float>(s + (d.sign > 0 ? 1 : 0));
            for (int v = v_lo; v <= v_hi; ++v) {
                for (int u = u_lo; u <= u_hi;) {
                    const std::uint32_t key = slice[static_cast<std::size_t>(v * n_u + u)];
                    if (!key) { ++u; continue; }
                    const int a00 = (key >> 8) & 3, a10 = (key >> 10) & 3;
                    const int a11 = (key >> 12) & 3, a01 = (key >> 14) & 3;
                    const bool merge_u = (a00 == a10 && a01 == a11);
                    const bool merge_v = (a00 == a01 && a10 == a11);
                    int w_run = 1;
                    if (merge_u) {
                        while (u + w_run <= u_hi && slice[static_cast<std::size_t>(v * n_u + u + w_run)] == key) {
                            ++w_run;
                        }
                    }
                    int h_run = 1;
                    if (merge_v) {
                        while (v + h_run <= v_hi) {
                            bool ok = true;
                            for (int k = 0; k < w_run; ++k) {
                                if (slice[static_cast<std::size_t>((v + h_run) * n_u + u + k)] != key) {
                                    ok = false;
                                    break;
                                }
                            }
                            if (!ok) break;
                            ++h_run;
                        }
                    }
                    for (int dv = 0; dv < h_run; ++dv) {
                        for (int du = 0; du < w_run; ++du) {
                            slice[static_cast<std::size_t>((v + dv) * n_u + u + du)] = 0;
                        }
                    }
                    const std::uint8_t col = static_cast<std::uint8_t>(key & 0xFFu);
                    const float tex_u = (static_cast<float>(col) + 0.5f) / 256.0f;
                    const float sh[4] = {
                        face_shade * (1.0f - ao_step * a00),
                        face_shade * (1.0f - ao_step * a10),
                        face_shade * (1.0f - ao_step * a11),
                        face_shade * (1.0f - ao_step * a01),
                    };
                    const float cu[4] = {static_cast<float>(u), static_cast<float>(u + w_run),
                                         static_cast<float>(u + w_run), static_cast<float>(u)};
                    const float cv[4] = {static_cast<float>(v), static_cast<float>(v),
                                         static_cast<float>(v + h_run), static_cast<float>(v + h_run)};
                    Vertex q[4];
                    for (int k = 0; k < 4; ++k) {
                        float c[3];
                        c[d.axis] = face_s; c[d.u_axis] = cu[k]; c[d.v_axis] = cv[k];
                        const Vec3 wp = place(c[0], c[1], c[2]);
                        grow(wp);
                        q[k] = Vertex{wp.x, wp.y, wp.z, tex_u, 0.25f, sh[k]};
                    }
                    std::vector<Vertex>& faces = is_glass(col) ? panes : *out;
                    if (!d.flip_winding) {
                        if (a00 + a11 > a10 + a01) {
                            push_quad(faces, q[1], q[2], q[3], q[0]);
                        } else {
                            push_quad(faces, q[0], q[1], q[2], q[3]);
                        }
                    } else {
                        if (a00 + a11 > a10 + a01) {
                            push_quad(faces, q[3], q[2], q[1], q[0]);
                        } else {
                            push_quad(faces, q[0], q[3], q[2], q[1]);
                        }
                    }
                    u += w_run;
                }
            }
        }
    }
    if (track_windows) {
        // Merge nearby clusters with compatible outward normals so curved
        // windows (like Goku's dome window) emit clean cohesive spill lights.
        std::vector<WindowCluster> merged;
        for (const auto& [key, cl] : win_clusters) {
            (void)key;
            if (cl.count < 16) continue;
            const Vec3 c_pos = cl.pos_sum * (1.0f / static_cast<float>(cl.count));
            const Vec3 c_n = normalize(cl.norm_sum);
            bool joined = false;
            for (WindowCluster& mcl : merged) {
                const Vec3 m_pos = mcl.pos_sum * (1.0f / static_cast<float>(mcl.count));
                const Vec3 m_n = normalize(mcl.norm_sum);
                const Vec3 dp = c_pos - m_pos;
                if (dot(dp, dp) <= 34.0f * 34.0f && dot(c_n, m_n) > 0.45f) {
                    mcl.pos_sum = mcl.pos_sum + cl.pos_sum;
                    mcl.norm_sum = mcl.norm_sum + cl.norm_sum;
                    mcl.count += cl.count;
                    joined = true;
                    break;
                }
            }
            if (!joined) merged.push_back(cl);
        }
        for (const WindowCluster& cl : merged) {
            const float cnt = static_cast<float>(cl.count);
            const Vec3 avg_p = cl.pos_sum * (1.0f / cnt);
            const float nlen2 = dot(cl.norm_sum, cl.norm_sum);
            const Vec3 avg_n = nlen2 > 1e-4f ? normalize(cl.norm_sum) : Vec3{0.0f, 0.0f, 1.0f};
            const float sq = std::sqrt(cnt);
            WindowLightRaw wl;
            wl.pos = avg_p + avg_n * 7.0f;
            wl.normal = avg_n;
            wl.radius = std::clamp(38.0f + sq * 2.1f, 40.0f, 74.0f);
            wl.strength = std::clamp(0.36f + sq * 0.024f, 0.38f, 0.68f);
            lights_out->push_back(wl);
        }
    }
    out->insert(out->end(), panes.begin(), panes.end());
    if (glass_out) *glass_out = panes.size();
    if (lo_out) *lo_out = lo;
    if (hi_out) *hi_out = hi;
}

// The model at half resolution: each 2x2x2 block is one voxel of the colour its open
// faces show most, those on top twice: a cloth one voxel thick hides the wood under it.
// Authored models can be just a one-voxel shell: a single sample keeps it closed.
VoxModel downsample_vox(const VoxModel& m) {
    VoxModel d;
    d.size_x = (m.size_x + 1) / 2;
    d.size_y = (m.size_y + 1) / 2;
    d.size_z = (m.size_z + 1) / 2;
    d.palette = m.palette;
    const int sx = m.size_x, sy = m.size_y, sz = m.size_z;
    if (sx <= 0 || sy <= 0 || sz <= 0) return d;
    std::vector<std::uint8_t> grid(static_cast<std::size_t>(sx) * sy * sz, 0);
    auto idx = [&](int x, int y, int z) { return (static_cast<std::size_t>(z) * sy + y) * sx + x; };
    for (const auto& v : m.voxels) {
        if (v.x < sx && v.y < sy && v.z < sz) grid[idx(v.x, v.y, v.z)] = v.color;
    }
    auto open = [&](int x, int y, int z) {
        if (x < 0 || y < 0 || z < 0 || x >= sx || y >= sy || z >= sz) return true;
        const std::uint8_t c = grid[idx(x, y, z)];
        return c == 0 || (m.palette[c] >> 24) < 255u;
    };
    for (int z = 0; z < d.size_z; ++z) {
        for (int y = 0; y < d.size_y; ++y) {
            for (int x = 0; x < d.size_x; ++x) {
                std::uint8_t cols[8];
                int shown[8];
                int n = 0;
                for (int k = 0; k < 8; ++k) {
                    const int fx = x * 2 + (k & 1), fy = y * 2 + ((k >> 1) & 1), fz = z * 2 + (k >> 2);
                    if (fx >= sx || fy >= sy || fz >= sz) continue;
                    const std::uint8_t c = grid[idx(fx, fy, fz)];
                    if (!c) continue;
                    const int faces = open(fx - 1, fy, fz) + open(fx + 1, fy, fz) + open(fx, fy - 1, fz) +
                                      open(fx, fy + 1, fz) + open(fx, fy, fz - 1) + 2 * open(fx, fy, fz + 1);
                    cols[n] = c;
                    shown[n++] = 8 * faces + 1;  // shut in on all sides: only among its like
                }
                if (n == 0) continue;
                std::uint8_t best = cols[0];
                int best_shown = 0;
                for (int i = 0; i < n; ++i) {
                    int sum = 0;
                    for (int j = 0; j < n; ++j) sum += cols[j] == cols[i] ? shown[j] : 0;
                    if (sum > best_shown) {
                        best_shown = sum;
                        best = cols[i];
                    }
                }
                d.voxels.push_back({static_cast<std::uint8_t>(x), static_cast<std::uint8_t>(y),
                                    static_cast<std::uint8_t>(z), best});
                if (best != 255) d.max_color = std::max(d.max_color, best);
            }
        }
    }
    return d;
}

}  // namespace

static_assert(sizeof(PropMesh::Header) == 36 && sizeof(Vertex) == 24 && sizeof(WindowLightRaw) == 32);

bool PropMesh::read(const BuildCache& cache, std::uint64_t key, std::size_t voxels) {
    std::vector<std::byte> bytes;
    // Six exposed faces and at most one light per occupied voxel.
    const auto limit = sizeof(Header) + voxels * (24 * sizeof(Vertex) + sizeof(WindowLightRaw));
    if (!cache.read(key, limit, &bytes) || bytes.size() < sizeof(Header)) return false;
    std::memcpy(&header, bytes.data(), sizeof header);
    const auto size = header.vertices * sizeof(Vertex);
    if (header.vertices % 4 || header.vertices > voxels * 24 || header.lights > voxels ||
        header.glass % 4 || header.glass > header.vertices ||
        bytes.size() != sizeof(Header) + size + header.lights * sizeof(WindowLightRaw)) return false;
    vertices.resize(header.vertices);
    lights.resize(header.lights);
    if (size) std::memcpy(vertices.data(), bytes.data() + sizeof(Header), size);
    if (!lights.empty()) std::memcpy(lights.data(), bytes.data() + sizeof(Header) + size, lights.size() * sizeof(WindowLightRaw));
    return true;
}

void PropMesh::bake(const BuildCache& cache, const VoxModel& model, float scale, float facing,
                    const std::bitset<256>* windows, bool distant) {
    const bool store = cache.enabled() && model.voxels.size() >= kPropLodMinVoxels;
    std::uint64_t key = 0;
    if (store) {
        const std::array<std::uint32_t, 6> config{
            static_cast<unsigned>(model.size_x), static_cast<unsigned>(model.size_y),
            static_cast<unsigned>(model.size_z), std::bit_cast<unsigned>(scale),
            std::bit_cast<unsigned>(facing), static_cast<unsigned>(distant)};
        key = hash_bytes(config.data(), sizeof config, (distant ? 0x564f580000000003ull : 0x564f580000000002ull) ^ hash_window_mask(windows));
        key = hash_bytes(model.voxels.data(), model.voxels.size() * sizeof(VoxModel::Voxel), key);
        for (std::size_t c = 1; c < model.palette.size(); ++c) {
            if ((model.palette[c] >> 24) < 255u && c <= model.max_color) key = hash_bytes(&c, sizeof c, key);
        }
        if (read(cache, key, model.voxels.size())) return;
    }
    std::vector<Vertex> triangles;
    std::size_t glass = 0;
    if (distant) {
        build_vox_prop_mesh(downsample_vox(model), scale * 2.0f, facing, nullptr,
                            &triangles, nullptr, nullptr, nullptr, &glass, true);
    } else {
        build_vox_prop_mesh(model, scale, facing, windows, &triangles, &header.lo, &header.hi, &lights, &glass);
    }
    vertices = GpuMesh::pack_quads(triangles);
    header.glass = static_cast<std::uint32_t>(glass / 6 * 4);
    if (!store || vertices.empty()) return;
    header.vertices = static_cast<std::uint32_t>(vertices.size());
    header.lights = static_cast<std::uint32_t>(lights.size());
    const auto size = vertices.size() * sizeof(Vertex);
    std::vector<std::byte> bytes(sizeof(Header) + size + lights.size() * sizeof(WindowLightRaw));
    std::memcpy(bytes.data(), &header, sizeof header);
    std::memcpy(bytes.data() + sizeof(Header), vertices.data(), size);
    if (!lights.empty()) std::memcpy(bytes.data() + sizeof(Header) + size, lights.data(), lights.size() * sizeof(WindowLightRaw));
    cache.write(key, std::move(bytes));
}

void preview_mesh(const VoxModel& model, float scale, float facing, std::vector<Vertex>* vertices) {
    build_vox_prop_mesh(model, scale, facing, nullptr, vertices, nullptr, nullptr, nullptr, nullptr);
}

void Renderer::upload_tree_models() {
    // A model's vertices never change: upload the new ones, free the dropped.
    bool changed = false;
    for (const TreeModels::Use& u : tree_models_.used()) {
        if (tree_meshes_.count(u.key)) continue;
        const std::vector<TileVertex>* model = tree_models_.model(u.key);
        if (!model) continue;  // still being built
        TreeGpu gpu;
        gpu.mesh = std::make_unique<GpuMesh>();
        gpu.mesh->upload_quads(*model);
        if (!model->empty()) {
            Vec3 lo{model->front().x, model->front().y, model->front().z};
            Vec3 hi = lo;
            for (const TileVertex& v : *model) {
                lo.x = std::min(lo.x, v.x);
                lo.y = std::min(lo.y, v.y);
                lo.z = std::min(lo.z, v.z);
                hi.x = std::max(hi.x, v.x);
                hi.y = std::max(hi.y, v.y);
                hi.z = std::max(hi.z, v.z);
            }
            gpu.lo = lo;
            gpu.hi = hi;
            gpu.has_bounds = true;
        }
        tree_meshes_.emplace(u.key, std::move(gpu));
        changed = true;
    }
    for (auto it = tree_meshes_.begin(); it != tree_meshes_.end();) {
        if (tree_models_.kept(it->first)) {
            ++it;
        } else {
            it = tree_meshes_.erase(it);
            changed = true;
        }
    }
    if (changed) ++shadow_scene_gen_;
}

void Renderer::bind_terrain_shader(const Mat4& view_proj, const Vec3& camera, float fog_near,
                                   float fog_far, const float fog_color[3],
                                   const DayLighting* day, const PointLightSet* points,
                                   const float* pal_scale, const float* pal_bias) {
    terrain_shader_.use();
    glUniformMatrix4fv(u_terrain_view_proj_, 1, GL_FALSE, &view_proj.m[0][0]);
    glUniform3f(u_terrain_camera_, camera.x, camera.y, camera.z);
    glUniform3f(u_terrain_fog_color_, fog_color[0], fog_color[1], fog_color[2]);
    glUniform3fv(u_terrain_fog_zenith_, 1, fog_zenith_);
    glUniform1f(u_terrain_fog_near_, fog_near);
    glUniform1f(u_terrain_fog_far_, fog_far);
    const auto backdrop = tiles_.backdrop();
    glUniform3f(u_terrain_backdrop_, backdrop[0], backdrop[1], backdrop[2]);
    glUniform1f(u_terrain_alpha_cutoff_, 0.5f);
    // Active terrain tiles already carry the faded PRAM palette (signal with
    // uPalScale.x < 0); stitched neighbours carry the unfaded master palette
    // and multiply by pal.bg_scale in the shader.
    if (pal_scale) {
        glUniform3f(u_terrain_pal_scale_, pal_scale[0], pal_scale[1], pal_scale[2]);
    } else {
        glUniform3f(u_terrain_pal_scale_, -1.0f, -1.0f, -1.0f);
    }
    if (pal_bias) {
        glUniform3f(u_terrain_pal_bias_, pal_bias[0], pal_bias[1], pal_bias[2]);
    } else {
        glUniform3f(u_terrain_pal_bias_, 0.0f, 0.0f, 0.0f);
    }
    glUniform1f(u_terrain_dither_, 1.0f);
    glUniform3f(u_terrain_near_fade_, 0.0f, 0.0f, 0.0f);
    u_terrain_reveal_.set({});
    glUniform2f(u_terrain_light_, -1.0f, 0.0f);
    const DayLighting fallback_day;
    const DayLighting& d = day ? *day : fallback_day;
    const PointLightSet empty_pts;
    const PointLightSet& pts = points ? *points : empty_pts;
    glUniform3f(u_terrain_light_tint_, d.light_layer_tint.x, d.light_layer_tint.y, d.light_layer_tint.z);
    glUniform1f(u_terrain_outdoors_, day && d.outdoors ? 1.0f : 0.0f);
    upload_light_uniforms(u_terrain_light_u_, d, pts, 0.35f);
    if (u_terrain_light_u_.window_glow >= 0) glUniform1f(u_terrain_light_u_.window_glow, pts.glass_glow);
    glUniform3f(u_terrain_offset_, 0.0f, 0.0f, 0.0f);
    glUniform1f(u_terrain_fade_, 1.0f);
    glUniform1f(u_terrain_shadow_, 0.0f);
    glUniform1i(u_terrain_shadow_map_, 1);
    glUniform1i(u_terrain_tiles_, 0);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, shadow_depth_);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D_ARRAY, tiles_.texture());
}

void Renderer::draw_tree_models(int fade_uniform) const {
    for (const TreeModels::Use& u : tree_models_.used()) {
        const auto it = tree_meshes_.find(u.key);
        if (it == tree_meshes_.end()) continue;
        glUniform1f(fade_uniform, u.fade);
        it->second.mesh->draw();
    }
    glUniform1f(fade_uniform, 1.0f);
}

struct Renderer::LodJob {
    struct Item {
        VoxMeshKey key;
        VoxModel model;  // a copy: the pack may reload while it builds
        float scale = 1.0f;
        float facing_deg = 0.0f;
        PropMesh mesh;
    };
    std::vector<Item> items;
    std::thread thread;
    std::atomic<bool> done{false};
    ~LodJob() {
        if (thread.joinable()) thread.join();
    }
};

void Renderer::LodJobDeleter::operator()(LodJob* job) const { delete job; }

void Renderer::pump_prop_lods() {
    if (lod_job_ && lod_job_->done.load(std::memory_order_acquire)) {
        lod_job_->thread.join();
        for (LodJob::Item& item : lod_job_->items) {
            const auto it = prop_meshes_.find(item.key);
            if (it == prop_meshes_.end() || item.mesh.vertices.empty()) continue;
            it->second.lod_mesh.upload_packed_quads(item.mesh.vertices, item.mesh.glass_quads());
            it->second.has_lod = true;
        }
        lod_job_.reset();
    }
    if (lod_job_ || lod_pending_.empty()) return;
    lod_job_.reset(new LodJob);
    LodJob* job = lod_job_.get();
    for (const auto& [key, req] : lod_pending_) {
        job->items.push_back(LodJob::Item{key, *req.model, req.scale, req.facing_deg, {}});
    }
    lod_pending_.clear();
    job->thread = std::thread([job, cache = build_cache_] {
        for (LodJob::Item& item : job->items) {
            item.mesh.bake(cache, item.model, item.scale, item.facing_deg, nullptr, true);
        }
        job->done.store(true, std::memory_order_release);
    });
}

void Renderer::clear_prop_meshes() {
    dismiss_cast();
    lod_job_.reset();
    lod_pending_.clear();
    for (auto& kv : prop_meshes_) kv.second.mesh.destroy();
    prop_meshes_.clear();
    prop_draws_.clear();
    clear_cliff_chunks();
    shadow_cached_gen_ = 0;
    ++shadow_scene_gen_;
    for (auto& kv : palette_textures_) glDeleteTextures(1, &kv.second);
    palette_textures_.clear();
}

unsigned Renderer::ensure_palette_tex(const std::array<std::uint32_t, 256>& palette,
                                      const std::bitset<256>* window_colors) {
    // 256x2 RGBA8 palette texture: row 0 (v=0.25) is the .vox albedo palette,
    // row 1 (v=0.75) stores warm incandescent glow RGB + strength in A for
    // tagged window palette indices (0 elsewhere).
    std::uint64_t hash = 1469598103934665603ull;
    for (const std::uint32_t c : palette) hash = (hash ^ c) * 1099511628211ull;
    hash = (hash ^ hash_window_mask(window_colors)) * 1099511628211ull;
    unsigned& tex = palette_textures_[hash];
    if (!tex) {
        std::array<std::uint32_t, 512> rows{};
        std::copy(palette.begin(), palette.end(), rows.begin());
        if (window_colors && window_colors->any()) {
            for (int i = 1; i < 256; ++i) {
                if (!window_colors->test(static_cast<std::size_t>(i))) continue;
                const std::uint32_t c = palette[static_cast<std::size_t>(i)];
                const float r0 = static_cast<float>(c & 0xFFu) / 255.0f;
                const float g0 = static_cast<float>((c >> 8) & 0xFFu) / 255.0f;
                const float b0 = static_cast<float>((c >> 16) & 0xFFu) / 255.0f;
                const float lum = 0.299f * r0 + 0.587f * g0 + 0.114f * b0;
                const float t = std::clamp((lum - 0.15f) / 0.75f, 0.0f, 1.0f);
                const auto er = static_cast<std::uint32_t>(std::clamp(228.0f + 27.0f * t, 0.0f, 255.0f));
                const auto eg = static_cast<std::uint32_t>(std::clamp(138.0f + 102.0f * t, 0.0f, 255.0f));
                const auto eb = static_cast<std::uint32_t>(std::clamp(44.0f + 132.0f * t * t, 0.0f, 255.0f));
                const auto ea = static_cast<std::uint32_t>(std::clamp(198.0f + 57.0f * t, 0.0f, 255.0f));
                rows[static_cast<std::size_t>(256 + i)] = er | (eg << 8) | (eb << 16) | (ea << 24);
            }
        }
        glGenTextures(1, &tex);
        glBindTexture(GL_TEXTURE_2D, tex);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 256, 2, 0, GL_RGBA, GL_UNSIGNED_BYTE, rows.data());
    }
    return tex;
}

const Renderer::PropGpu* Renderer::ensure_vox_gpu(const VoxModel& model, float scale,
                                                  float facing_deg, VoxMeshKey* key_out,
                                                  const std::bitset<256>* window_colors) {
    const VoxMeshKey key = vox_mesh_key({&model, scale, facing_deg, window_colors});
    if (key_out) *key_out = key;
    if (const auto it = prop_meshes_.find(key); it != prop_meshes_.end()) return &it->second;
    PropMesh mesh;
    if (!take_cast(key, &mesh)) mesh.bake(BuildCache(), model, scale, facing_deg, window_colors, false);
    PropGpu& gpu = prop_meshes_[key];
    gpu.lo = mesh.header.lo;
    gpu.hi = mesh.header.hi;
    gpu.mesh.upload_packed_quads(mesh.vertices, mesh.glass_quads());
    gpu.palette_tex = ensure_palette_tex(model.palette, window_colors);
    gpu.window_lights.clear();
    gpu.window_lights.reserve(mesh.lights.size());
    for (const WindowLightRaw& w : mesh.lights) {
        gpu.window_lights.push_back({w.pos, w.normal, w.radius, w.strength});
    }
    return &gpu;
}

Renderer::VoxMeshKey Renderer::vox_mesh_key(const VoxBuildRequest& r) {
    return {r.model, static_cast<int>(std::lround(r.scale * 100.0f)), static_cast<int>(std::lround(r.facing_deg)),
            hash_window_mask(r.window_colors)};
}

std::unordered_set<Renderer::VoxMeshKey, Renderer::VoxMeshKeyHash> Renderer::uploaded_props() const {
    std::unordered_set<VoxMeshKey, VoxMeshKeyHash> keys;
    for (const auto& [key, mesh] : prop_meshes_) keys.insert(key);
    return keys;
}

Renderer::PreparedProps Renderer::bake_props(const TerrainOutputs& out, const BuildCache& cache,
                                             std::unordered_set<VoxMeshKey, VoxMeshKeyHash> known, std::size_t threads) {
    PreparedProps props;
    std::vector<std::pair<VoxBuildRequest, PropMesh*>> wanted;
    for (const VoxBuildRequest& r : prop_requests(out)) {
        if (r.model && known.insert(vox_mesh_key(r)).second) wanted.emplace_back(r, &props[vox_mesh_key(r)]);
    }
    parallel_for(wanted.size(), threads, [&](std::size_t i) {
        const VoxBuildRequest& r = wanted[i].first;
        wanted[i].second->bake(cache, *r.model, r.scale, r.facing_deg, r.window_colors, false);
    });
    return props;
}

void Renderer::ensure_vox_gpu_batch(const std::vector<VoxBuildRequest>& reqs) {
    struct Job {
        VoxMeshKey key;
        VoxBuildRequest req;
        PropMesh mesh;
    };
    std::vector<Job> jobs;
    std::unordered_set<VoxMeshKey, VoxMeshKeyHash> queued;
    for (const VoxBuildRequest& r : reqs) {
        if (!r.model) continue;
        const VoxMeshKey key = vox_mesh_key(r);
        if (!prop_meshes_.contains(key) && queued.insert(key).second) jobs.push_back(Job{key, r, {}});
    }
    if (jobs.empty()) return;
    // Largest models first so no single big prop (e.g. Goku's house) sits on the tail.
    std::sort(jobs.begin(), jobs.end(), [](const Job& a, const Job& b) {
        return a.req.model->voxels.size() > b.req.model->voxels.size();
    });
    parallel_for(jobs.size(), 6, [&](std::size_t i) {
        Job& j = jobs[i];
        if (const auto ready = prepared_props_.find(j.key); ready != prepared_props_.end()) {
            j.mesh = std::move(ready->second);
        } else {
            j.mesh.bake(build_cache_, *j.req.model, j.req.scale, j.req.facing_deg, j.req.window_colors, false);
        }
    });
    for (Job& j : jobs) {
        PropGpu& gpu = prop_meshes_[j.key];
        gpu.lo = j.mesh.header.lo;
        gpu.hi = j.mesh.header.hi;
        gpu.mesh.upload_packed_quads(j.mesh.vertices, j.mesh.glass_quads());
        // World props (these requests) get the half-resolution mesh for the
        // distance; small models gain nothing from it.
        if (prop_lod_ && j.req.model->voxels.size() >= kPropLodMinVoxels) {
            lod_pending_.emplace_back(j.key, j.req);
        }
        gpu.palette_tex = ensure_palette_tex(j.req.model->palette, j.req.window_colors);
        gpu.window_lights.clear();
        gpu.window_lights.reserve(j.mesh.lights.size());
        for (const WindowLightRaw& w : j.mesh.lights) {
            gpu.window_lights.push_back({w.pos, w.normal, w.radius, w.strength});
        }
    }
}

bool Renderer::draw_tree_shadows(float origin_x, float origin_z, float focus_x, float focus_z,
                                 const Vec3& light_dir, const ActorBatches& actors,
                                 Mat4* shadow_matrix, bool* actors_casting) {
    if (actors_casting) *actors_casting = false;
    if (!shadow_fbo_) return false;
    // Reuse the 2048x2048 depth map until geometry rebuilds, focus moves past
    // the snap margin, or the moving sun/moon shifts by more than ~0.25 deg.
    constexpr float kShadowSnap = 24.0f;
    // Receiver coverage around the camera focus (padded by kShadowSnap so
    // cached maps cover the whole viewport as the player moves), extended
    // upwind toward the sun so tall trees/buildings off-screen at low sun
    // elevations still cast their long shadows across the visible ground.
    constexpr float kShadowRange = 280.0f + kShadowSnap;
    constexpr float kMaxCasterHeight = 128.0f;
    const float sun_y = std::max(light_dir.y, 0.25f);
    const float upwind_x = std::clamp((light_dir.x / sun_y) * kMaxCasterHeight, -480.0f, 480.0f);
    const float upwind_z = std::clamp((light_dir.z / sun_y) * kMaxCasterHeight, -480.0f, 480.0f);
    const float cast_x0 = focus_x - kShadowRange + std::min(0.0f, upwind_x);
    const float cast_x1 = focus_x + kShadowRange + std::max(0.0f, upwind_x);
    const float cast_z0 = focus_z - kShadowRange + std::min(0.0f, upwind_z);
    const float cast_z1 = focus_z + kShadowRange + std::max(0.0f, upwind_z);
    auto in_range = [&](float wx, float wz) {
        return wx >= cast_x0 && wx <= cast_x1 && wz >= cast_z0 && wz <= cast_z1;
    };

    bool has_terrain_casters = false;
    for (std::size_t i = 0; i + 5 < terrain_cpu_.shadow_casters.size(); i += 6) {
        const Vertex& a = terrain_cpu_.shadow_casters[i];
        if (in_range(a.x + origin_x, a.z + origin_z)) {
            has_terrain_casters = true;
            break;
        }
    }
    bool has_actor_casters = false;
    auto check_vox_actors = [&](const std::vector<ModelDraw>& list) {
        for (const ModelDraw& m : list) {
            if (in_range(m.x + origin_x, m.z + origin_z) && prop_meshes_.count(m.key)) {
                has_actor_casters = true;
                return;
            }
        }
    };
    check_vox_actors(actors.model_draws);
    if (!has_actor_casters) check_vox_actors(actors.model_draws_behind);
    if (!has_actor_casters) {
        for (const Vertex& v : actors.bodies) {
            if (in_range(v.x + origin_x, v.z + origin_z)) {
                has_actor_casters = true;
                break;
            }
        }
    }
    if (!has_actor_casters) {
        for (const Vertex& v : actors.bodies_behind) {
            if (in_range(v.x + origin_x, v.z + origin_z)) {
                has_actor_casters = true;
                break;
            }
        }
    }
    const bool cast_terrain = has_terrain_casters;
    const bool cast_actors = has_actor_casters;
    if (actors_casting) *actors_casting = cast_actors;

    // The actors' casters and their box (world px). They move every frame;
    // everything else is the static layer, drawn into its own depth buffer
    // and reused while it stays valid, so a walking player costs a blit and
    // his own model instead of the whole forest (8 ms at a low pitch).
    Vec3 alo{1e9f, 1e9f, 1e9f}, ahi{-1e9f, -1e9f, -1e9f};
    bool any_actor = false;
    auto grow_actor = [&](const Vec3& blo, const Vec3& bhi) {
        alo.x = std::min(alo.x, blo.x); alo.y = std::min(alo.y, blo.y); alo.z = std::min(alo.z, blo.z);
        ahi.x = std::max(ahi.x, bhi.x); ahi.y = std::max(ahi.y, bhi.y); ahi.z = std::max(ahi.z, bhi.z);
        any_actor = true;
    };
    std::vector<const ModelDraw*> vox_actor_casters;
    bool cast_vol_bodies = false, cast_vol_behind = false;
    if (cast_actors) {
        auto collect_vox = [&](const std::vector<ModelDraw>& list) {
            for (const ModelDraw& m : list) {
                const float wx = m.x + origin_x, wz = m.z + origin_z;
                if (!in_range(wx, wz)) continue;
                const auto it = prop_meshes_.find(m.key);
                if (it == prop_meshes_.end()) continue;
                vox_actor_casters.push_back(&m);
                grow_actor(it->second.lo + Vec3{wx, m.y, wz}, it->second.hi + Vec3{wx, m.y, wz});
            }
        };
        collect_vox(actors.model_draws);
        collect_vox(actors.model_draws_behind);
        auto collect_vol = [&](const std::vector<Vertex>& verts) {
            bool found = false;
            Vec3 vlo{1e9f, 1e9f, 1e9f}, vhi{-1e9f, -1e9f, -1e9f};
            for (const Vertex& v : verts) {
                const float wx = v.x + origin_x, wz = v.z + origin_z;
                if (!in_range(wx, wz)) continue;
                found = true;
                vlo.x = std::min(vlo.x, wx); vlo.y = std::min(vlo.y, v.y); vlo.z = std::min(vlo.z, wz);
                vhi.x = std::max(vhi.x, wx); vhi.y = std::max(vhi.y, v.y); vhi.z = std::max(vhi.z, wz);
            }
            if (found) grow_actor(vlo, vhi);
            return found;
        };
        cast_vol_bodies = collect_vol(actors.bodies);
        cast_vol_behind = collect_vol(actors.bodies_behind);
    }
    const bool draw_actors = !vox_actor_casters.empty() || cast_vol_bodies || cast_vol_behind;

    GLint previous_fbo = 0;
    GLint viewport[4] = {0, 0, 0, 0};
    auto begin_pass = [&](unsigned fbo) {
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &previous_fbo);
        glGetIntegerv(GL_VIEWPORT, viewport);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glViewport(0, 0, kShadowSize, kShadowSize);
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LEQUAL);
        glDepthMask(GL_TRUE);
        glDisable(GL_CULL_FACE);
        glDisable(GL_BLEND);
        // Receivers are never casters, but an actor's feet stand on the floor a
        // trunk stands on: keep the trunk's base a hair behind its own surface.
        glEnable(GL_POLYGON_OFFSET_FILL);
        glPolygonOffset(2.5f, 4.0f);
    };
    auto end_pass = [&]() {
        glDisable(GL_POLYGON_OFFSET_FILL);
        glBindFramebuffer(GL_FRAMEBUFFER, static_cast<GLuint>(previous_fbo));
        glViewport(viewport[0], viewport[1], viewport[2], viewport[3]);
    };
    // The map the receivers sample = the static layer (+ the actors): depth
    // keeps the nearest caster whatever the order, so this equals drawing
    // everything in one pass.
    auto compose = [&](const Mat4& light) {
        if (shadow_static_fbo_) {
            GLint bound = 0;
            glGetIntegerv(GL_FRAMEBUFFER_BINDING, &bound);
            glBindFramebuffer(GL_READ_FRAMEBUFFER, shadow_static_fbo_);
            glBindFramebuffer(GL_DRAW_FRAMEBUFFER, shadow_fbo_);
            glBlitFramebuffer(0, 0, kShadowSize, kShadowSize, 0, 0, kShadowSize, kShadowSize,
                              GL_DEPTH_BUFFER_BIT, GL_NEAREST);
            glBindFramebuffer(GL_FRAMEBUFFER, static_cast<GLuint>(bound));
        }
        shadow_main_has_actors_ = draw_actors;
        if (!draw_actors) return;
        begin_pass(shadow_fbo_);
        if (!vox_actor_casters.empty() || cast_vol_bodies || cast_vol_behind) {
            shadow_opaque_shader_.use();
            glUniformMatrix4fv(u_oshadow_view_proj_, 1, GL_FALSE, &light.m[0][0]);
            if (!vox_actor_casters.empty()) {
                glEnable(GL_CULL_FACE);
                glCullFace(GL_FRONT);
                for (const ModelDraw* m : vox_actor_casters) {
                    const auto it = prop_meshes_.find(m->key);
                    if (it == prop_meshes_.end()) continue;
                    glUniform3f(u_oshadow_offset_, m->x, m->y, m->z);
                    set_turn(u_oshadow_turn_, m->turn_deg);
                    it->second.mesh.draw();
                }
                set_turn(u_oshadow_turn_, 0.0f);
                glCullFace(GL_BACK);
                glDisable(GL_CULL_FACE);
            }
            if (cast_vol_bodies) {
                glUniform3f(u_oshadow_offset_, 0.0f, 0.0f, 0.0f);
                actor_mesh_.upload(actors.bodies);
                actor_mesh_.draw();
            }
            if (cast_vol_behind) {
                glUniform3f(u_oshadow_offset_, 0.0f, 0.0f, 0.0f);
                actor_mesh_.upload(actors.bodies_behind);
                actor_mesh_.draw();
            }
        }
        end_pass();
    };

    const bool static_valid =
        shadow_static_fbo_ && shadow_cached_gen_ == shadow_scene_gen_ &&
        shadow_cached_terrain_ == cast_terrain &&
        origin_x == shadow_cached_ox_ && origin_z == shadow_cached_oz_ &&
        std::abs(focus_x - shadow_cached_fx_) <= kShadowSnap &&
        std::abs(focus_z - shadow_cached_fz_) <= kShadowSnap &&
        dot(light_dir, shadow_cached_sun_) > 0.99999f;
    // The actors must lie inside the box the cached matrix was fitted to.
    const bool actors_fit = !any_actor ||
        (alo.x >= shadow_cached_lo_.x && alo.y >= shadow_cached_lo_.y && alo.z >= shadow_cached_lo_.z &&
         ahi.x <= shadow_cached_hi_.x && ahi.y <= shadow_cached_hi_.y && ahi.z <= shadow_cached_hi_.z);
    if (static_valid && actors_fit) {
        *shadow_matrix = shadow_cached_matrix_;
        if (!shadow_cached_active_) return false;
        if (draw_actors || shadow_main_has_actors_) compose(shadow_cached_light_);
        return true;
    }

    Vec3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
    bool any = tree_models_.bounds(&lo, &hi);
    auto grow_box = [&](const Vec3& blo, const Vec3& bhi) {
        if (!any) {
            lo = blo; hi = bhi; any = true;
        } else {
            lo.x = std::min(lo.x, blo.x); lo.y = std::min(lo.y, blo.y); lo.z = std::min(lo.z, blo.z);
            hi.x = std::max(hi.x, bhi.x); hi.y = std::max(hi.y, bhi.y); hi.z = std::max(hi.z, bhi.z);
        }
    };
    // Include sculpted 3D cliffs in the shadow caster bounds (clamped near focus
    // so distant cliffs do not dilute shadow-map resolution around the player).
    // Cliff chunks are in world px, like these bounds.
    const NeighborScene* cliff_standin = nullptr;
    if (cliff_standin_fmap_ != 0) {
        const auto sit = neighbor_cache_.find(cliff_standin_fmap_);
        if (sit != neighbor_cache_.end() && sit->second->valid && !sit->second->cliff_buckets.empty()) {
            cliff_standin = sit->second.get();
        }
    }
    const bool cast_cliffs = cliff_standin != nullptr || (!cliff_draw_.empty() && cliff_has_bounds_);
    if (cliff_standin) {
        const Vec3 clo{std::max(cliff_standin->lo.x + cliff_standin_shift_.x, cast_x0),
                       cliff_standin->lo.y + cliff_standin_shift_.y,
                       std::max(cliff_standin->lo.z + cliff_standin_shift_.z, cast_z0)};
        const Vec3 chi{std::min(cliff_standin->hi.x + cliff_standin_shift_.x, cast_x1),
                       cliff_standin->hi.y + cliff_standin_shift_.y,
                       std::min(cliff_standin->hi.z + cliff_standin_shift_.z, cast_z1)};
        if (clo.x < chi.x && clo.z < chi.z) grow_box(clo, chi);
    } else if (cast_cliffs) {
        const Vec3 clo{std::max(cliff_lo_.x, cast_x0),
                       cliff_lo_.y,
                       std::max(cliff_lo_.z, cast_z0)};
        const Vec3 chi{std::min(cliff_hi_.x, cast_x1),
                       cliff_hi_.y,
                       std::min(cliff_hi_.z, cast_z1)};
        if (clo.x < chi.x && clo.z < chi.z) grow_box(clo, chi);
    }
    const bool cast_dome = dome_has_mesh_;
    if (cast_dome) {
        const Vec3 dlo{std::max(dome_lo_.x, cast_x0),
                       dome_lo_.y,
                       std::max(dome_lo_.z, cast_z0)};
        const Vec3 dhi{std::min(dome_hi_.x, cast_x1),
                       dome_hi_.y,
                       std::min(dome_hi_.z, cast_z1)};
        if (dlo.x < dhi.x && dlo.z < dhi.z) grow_box(dlo, dhi);
    }
    struct Caster {
        const GpuMesh* mesh;
        Vec3 at;  // world px
    };
    std::vector<Caster> casters;
    casters.reserve(prop_draws_.size());
    const auto cast_props = [&](const std::vector<PropDraw>& props, const ActiveNeighbor* of) {
        for (const PropDraw& p : props) {
            const Vec3 at = Vec3{p.x, p.y, p.z} + (of ? of->world_shift : Vec3{});
            if (p.fade < 0.5f || p.unlit || p.roof || !in_range(at.x, at.z) || (of && !of->keeps(at.x, at.y, at.z))) continue;
            const auto it = prop_meshes_.find(p.key);
            if (it == prop_meshes_.end()) continue;
            casters.push_back({&it->second.mesh, at});
            grow_box(it->second.lo + at, it->second.hi + at);
        }
    };
    cast_props(prop_draws_, nullptr);
    // The maps stitched on cast theirs as before he crossed over, and after.
    std::vector<Caster> neighbor_cliffs;
    std::vector<const ActiveNeighbor*> neighbor_casters;
    for (const ActiveNeighbor& an : active_neighbors_) {
        const NeighborScene& nb = *an.scene;
        const Vec3 nlo = nb.lo + an.world_shift, nhi = nb.hi + an.world_shift;
        if (nlo.x > cast_x1 || nhi.x < cast_x0 || nlo.z > cast_z1 || nhi.z < cast_z0) continue;
        neighbor_casters.push_back(&an);
        cast_props(nb.prop_draws, &an);
        for (const CliffGpuBucket& cb : nb.cliff_buckets) {
            if (cb.fade < 0.5f || !cb.has_bounds) continue;
            const Vec3 blo = cb.lo + an.world_shift, bhi = cb.hi + an.world_shift, mid = (blo + bhi) * 0.5f;
            const Vec3 clo{std::max(blo.x, cast_x0), blo.y, std::max(blo.z, cast_z0)};
            const Vec3 chi{std::min(bhi.x, cast_x1), bhi.y, std::min(bhi.z, cast_z1)};
            if (clo.x >= chi.x || clo.z >= chi.z || !an.keeps(mid.x, mid.y, mid.z)) continue;
            neighbor_cliffs.push_back({cb.mesh.get(), an.world_shift});
            grow_box(clo, chi);
        }
    }
    if (cast_terrain) {
        for (std::size_t i = 0; i + 5 < terrain_cpu_.shadow_casters.size(); i += 6) {
            const Vertex& a = terrain_cpu_.shadow_casters[i];
            const Vertex& b = terrain_cpu_.shadow_casters[i + 2];
            if (!in_range(a.x + origin_x, a.z + origin_z)) continue;
            grow_box(Vec3{std::min(a.x, b.x) + origin_x, std::min(a.y, b.y),
                          std::min(a.z, b.z) + origin_z},
                     Vec3{std::max(a.x, b.x) + origin_x, std::max(a.y, b.y),
                          std::max(a.z, b.z) + origin_z});
        }
    }
    if (any_actor) grow_box(alo, ahi);
    shadow_cached_gen_ = shadow_scene_gen_;
    shadow_cached_terrain_ = cast_terrain;
    shadow_cached_ox_ = origin_x;
    shadow_cached_oz_ = origin_z;
    shadow_cached_fx_ = focus_x;
    shadow_cached_fz_ = focus_z;
    shadow_cached_sun_ = light_dir;
    shadow_cached_lo_ = lo;
    shadow_cached_hi_ = hi;
    if (!any) {
        shadow_cached_active_ = false;
        shadow_cached_matrix_ = Mat4::identity();
        return false;
    }
    const Vec3 offset{-origin_x, 0.0f, -origin_z};
    lo = lo + offset;
    hi = hi + offset;
    const Vec3 sun = light_dir;
    const Vec3 centre = (lo + hi) * 0.5f;
    const Vec3 diagonal = hi - lo;
    const float radius = 0.5f * std::sqrt(dot(diagonal, diagonal));
    const Mat4 view = Mat4::look_at(centre + sun * (radius + 64.0f), centre, Vec3{0.0f, 0.0f, -1.0f});
    // Project both the full caster box (including upwind trees/buildings) and
    // the visible receiver box around focus into light space: near/far keep
    // every upwind caster, while X/Y clamp to the receiver footprint so long
    // sunset/sunrise shadows do not dilute 2048x2048 shadow-map resolution.
    auto project_box = [&](const Vec3& blo, const Vec3& bhi,
                           float* px0, float* px1, float* py0, float* py1, float* pz0, float* pz1) {
        *px0 = *py0 = *pz0 = 1e9f;
        *px1 = *py1 = *pz1 = -1e9f;
        for (int i = 0; i < 8; ++i) {
            const Vec3 c{(i & 1) ? bhi.x : blo.x, (i & 2) ? bhi.y : blo.y, (i & 4) ? bhi.z : blo.z};
            const float vx = view.m[0][0] * c.x + view.m[1][0] * c.y + view.m[2][0] * c.z + view.m[3][0];
            const float vy = view.m[0][1] * c.x + view.m[1][1] * c.y + view.m[2][1] * c.z + view.m[3][1];
            const float vz = view.m[0][2] * c.x + view.m[1][2] * c.y + view.m[2][2] * c.z + view.m[3][2];
            *px0 = std::min(*px0, vx);
            *px1 = std::max(*px1, vx);
            *py0 = std::min(*py0, vy);
            *py1 = std::max(*py1, vy);
            *pz0 = std::min(*pz0, vz);
            *pz1 = std::max(*pz1, vz);
        }
    };
    float x0 = 0.0f, x1 = 0.0f, y0 = 0.0f, y1 = 0.0f, z0 = 0.0f, z1 = 0.0f;
    project_box(lo, hi, &x0, &x1, &y0, &y1, &z0, &z1);
    const float rpad = kShadowRange + 32.0f;
    const Vec3 rlo{focus_x - origin_x - rpad, lo.y - 64.0f, focus_z - origin_z - rpad};
    const Vec3 rhi{focus_x - origin_x + rpad, hi.y, focus_z - origin_z + rpad};
    float rx0 = 0.0f, rx1 = 0.0f, ry0 = 0.0f, ry1 = 0.0f, rz0 = 0.0f, rz1 = 0.0f;
    project_box(rlo, rhi, &rx0, &rx1, &ry0, &ry1, &rz0, &rz1);
    if (std::max(x0, rx0) < std::min(x1, rx1)) {
        x0 = std::max(x0, rx0);
        x1 = std::min(x1, rx1);
    }
    if (std::max(y0, ry0) < std::min(y1, ry1)) {
        y0 = std::max(y0, ry0);
        y1 = std::min(y1, ry1);
    }
    z0 = std::min(z0, rz0);
    const Mat4 light = Mat4::ortho(x0 - 2.0f, x1 + 2.0f, y0 - 2.0f, y1 + 2.0f, -z1 - 2.0f, -z0 + 540.0f) * view;
    Mat4 bias = Mat4::identity();
    bias.m[0][0] = bias.m[1][1] = bias.m[2][2] = 0.5f;
    bias.m[3][0] = bias.m[3][1] = bias.m[3][2] = 0.5f;
    *shadow_matrix = bias * light;
    shadow_cached_matrix_ = *shadow_matrix;
    shadow_cached_light_ = light;
    shadow_cached_active_ = true;

    begin_pass(shadow_static_fbo_ ? shadow_static_fbo_ : shadow_fbo_);
    glClear(GL_DEPTH_BUFFER_BIT);
    if (!tree_models_.used().empty()) {
        shadow_shader_.use();
        glUniformMatrix4fv(u_shadow_view_proj_, 1, GL_FALSE, &light.m[0][0]);
        glUniform3f(u_shadow_offset_, offset.x, offset.y, offset.z);
        draw_tree_models(u_shadow_fade_);
    }
    for (const ActiveNeighbor* an : neighbor_casters) {
        if (an->scene->tree_meshes.empty()) continue;
        const Vec3 off = an->world_shift + offset;
        shadow_shader_.use();
        glUniformMatrix4fv(u_shadow_view_proj_, 1, GL_FALSE, &light.m[0][0]);
        glUniform3f(u_shadow_offset_, off.x, off.y, off.z);
        for (const TreeModels::Use& u : an->scene->tree_models.used()) {
            const auto it = an->scene->tree_meshes.find(u.key);
            if (it == an->scene->tree_meshes.end() || !aabb_visible(light, it->second.lo + off, it->second.hi + off)) continue;
            glUniform1f(u_shadow_fade_, u.fade);
            it->second.mesh->draw();
        }
        glUniform1f(u_shadow_fade_, 1.0f);
    }
    if (!casters.empty() || cast_cliffs || cast_dome || cast_terrain || !neighbor_casters.empty()) {
        // Solid voxel casters have fade >= 0.5 filtered on CPU: use the
        // no-discard depth shader. Cliffs are open-backed surface shells whose
        // south faces are back-facing to the north-west sun, so keep culling
        // off for cliffs and enable back-face culling for closed .vox props.
        shadow_opaque_shader_.use();
        glUniformMatrix4fv(u_oshadow_view_proj_, 1, GL_FALSE, &light.m[0][0]);
        if (cast_dome) {
            // The dome's tall wall is one inward-facing sheet; the north-west
            // wall's back faces the sun, yet its shadow falls into the room.
            glUniform3f(u_oshadow_offset_, -origin_x, 0.0f, -origin_z);
            dome_mesh_.draw();
        }
        if (cliff_standin) {
            const Vec3 off{cliff_standin_shift_.x - origin_x, cliff_standin_shift_.y,
                           cliff_standin_shift_.z - origin_z};
            glUniform3f(u_oshadow_offset_, off.x, off.y, off.z);
            for (const CliffGpuBucket& cb : cliff_standin->cliff_buckets) {
                if (cb.fade < 0.5f) continue;
                if (cb.has_bounds && !aabb_visible(light, cb.lo + off, cb.hi + off)) continue;
                cb.mesh->draw();
            }
        } else if (cast_cliffs) {
            glUniform3f(u_oshadow_offset_, -origin_x, 0.0f, -origin_z);
            const Vec3 off{-origin_x, 0.0f, -origin_z};
            for (const CliffGpuBucket* cb : cliff_draw_) {
                if (cb->fade < 0.5f) continue;
                if (cb->has_bounds && !aabb_visible(light, cb->lo + off, cb->hi + off)) continue;
                cb->mesh->draw();
            }
        }
        const auto cast = [&](const Caster& c) {
            const Vec3 at = c.at + offset;
            glUniform3f(u_oshadow_offset_, at.x, at.y, at.z);
            c.mesh->draw();
        };
        for (const Caster& c : neighbor_cliffs) cast(c);
        if (!casters.empty()) {
            glEnable(GL_CULL_FACE);
            glCullFace(GL_BACK);
            ModelBatches batches;
            for (const Caster& c : casters) batches.add(c.mesh, 0, c.at + offset);
            batches.draw(u_oshadow_offset_, u_oshadow_many_, [](unsigned) {});
            glDisable(GL_CULL_FACE);
        }
        glEnable(GL_CULL_FACE);
        glCullFace(GL_FRONT);
        for (const ActiveNeighbor* an : neighbor_casters) {
            const NeighborScene& nb = *an->scene;
            if (!an->clipped) cast({&nb.shadow_mesh, an->world_shift + Vec3{static_cast<float>(nb.origin_x), 0.0f, static_cast<float>(nb.origin_z)}});
        }
        glCullFace(GL_BACK);
        glDisable(GL_CULL_FACE);
        if (cast_terrain) {
            // Vertical heightfield walls cast exact shadows from their back
            // faces alone (rays with L.y > 0 only enter through a back-facing
            // step), leaving lit facades and flat roofs free of self-acne.
            glEnable(GL_CULL_FACE);
            glCullFace(GL_FRONT);
            glUniform3f(u_oshadow_offset_, 0.0f, 0.0f, 0.0f);
            terrain_shadow_mesh_.draw();
            glCullFace(GL_BACK);
            glDisable(GL_CULL_FACE);
        }
    }
    end_pass();
    compose(light);
    return true;
}

namespace {

// Voxels up to the highest one.
float top_of(const VoxModel& m) {
    int top = 0;
    for (const VoxModel::Voxel& v : m.voxels) top = std::max(top, v.z + 1);
    return static_cast<float>(top);
}

}  // namespace

// Out of his own eyes he sees of himself what he strikes with: his arms, his legs, his sword, in the
// pose the game has him in. They hang before the view and nothing of the world covers them.
void Renderer::draw_own_body(const ActorDraw& player, const Camera& camera) {
    constexpr float kNeck = 14.0f, kChest = 3.5f;  // px of a standing fighter: how high, how far before his middle
    constexpr float kAhead = 2.0f, kDown = 1.5f, kKick = 5.0f;  // px from the eye to his neck; a leg is held up higher
    constexpr float kComes = 0.34f, kGoes = 0.12f;  // of the way in a frame
    if (player.model) {
        const std::string& file = player.model->model_file;
        const std::size_t name = file.rfind('/') + 1;
        const auto is = [&](std::initializer_list<const char*> poses) {
            return std::any_of(poses.begin(), poses.end(), [&](const char* p) { return file.compare(name, std::strlen(p), p) == 0; });
        };
        const bool strikes = !is({"idle", "walk", "run", "hurt", "ko", "crouch", "fidget", "fly", "transform"});
        if (strikes && !(own_body_.key == player.model_key)) {
            // In a stance his head sinks with his knees; it is as long as when he stands.
            const std::shared_ptr<const VoxModel> stands = assets_->model(file.substr(0, name) + "idle_0.vox");
            const float sunk = stands ? (top_of(*stands) - top_of(*player.model->model)) * player.model->scale : 0.0f;
            own_body_ = {player.model_key, player.facing_deg, std::min(kNeck, kNeck - sunk), is({"kick", "sweep", "spin"}), own_body_.shown, 0u};
        }
        if (strikes && player.hand_style && player.model->model) {
            own_body_.palette_tex = hand_flash_palette_tex(*player.model->model, player.hand_style->core, player.hand_style->glow);
        }
        own_body_.shown += strikes ? (1.0f - own_body_.shown) * kComes : -own_body_.shown * kGoes;
    }
    const auto it = prop_meshes_.find(own_body_.key);
    if (own_body_.shown < 0.03f || it == prop_meshes_.end()) return;

    const Vec3 &r = camera.right, &u = camera.up, &f = camera.forward, &g = camera.ground_forward;
    const auto column = [&](float along_r, float along_y, float along_g) { return r * along_r + u * along_y + f * along_g; };
    const std::array<Vec3, 3> lean{column(r.x, 0, g.x), column(r.y, 1, g.y), column(r.z, 0, g.z)};
    const float hidden = 12.0f * (1.0f - own_body_.shown), lift = own_body_.leg ? kKick : 0.0f;
    const Vec3 at = camera.eye + f * kAhead + u * (lift - kDown - hidden - kNeck);
    const float front = own_body_.facing_deg * 0.01745329f, look = std::atan2(g.x, g.z) * 57.29578f;
    glUniform3f(u_omesh_offset_, at.x, at.y, at.z);
    set_turn(u_omesh_turn_, look - own_body_.facing_deg);
    glUniformMatrix3fv(u_omesh_lean_, 1, GL_FALSE, &lean[0].x);
    glUniform4f(u_omesh_reach_, std::sin(front), std::cos(front), kChest, own_body_.neck);
    glBindTexture(GL_TEXTURE_2D, own_body_.palette_tex ? own_body_.palette_tex : it->second.palette_tex);
    glEnable(GL_CLIP_DISTANCE0);
    glEnable(GL_CLIP_DISTANCE0 + 1);
    glDisable(GL_CULL_FACE);  // a sleeve that is cut open shows its inside
    glDepthRange(0.0, 0.05);
    it->second.mesh.draw();
    glDepthRange(0.0, 1.0);
    glDisable(GL_CLIP_DISTANCE0);
    glDisable(GL_CLIP_DISTANCE0 + 1);
    glUniform4f(u_omesh_reach_, 0, 0, 0, 0);
    constexpr std::array<float, 9> kUpright{1, 0, 0, 0, 1, 0, 0, 0, 1};
    glUniformMatrix3fv(u_omesh_lean_, 1, GL_FALSE, kUpright.data());
    set_turn(u_omesh_turn_, 0.0f);
}

}  // namespace log2v
