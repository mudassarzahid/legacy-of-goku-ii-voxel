#include "voxel/CliffMesh.h"
#include "voxel/CaveRock.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <thread>
#include <type_traits>

#include "core/Env.h"

namespace log2v {
namespace {

constexpr int kBrick = 8;
constexpr int kBrickVol = kBrick * kBrick * kBrick;
constexpr int kPad = 8;
// Sentinel voxel sealing the solid plateau core behind the sculpted rock shell:
// counts as solid for face culling & AO so invisible back-facing interior walls
// are never emitted, while never emitting faces of its own (cliff palettes use <= 30).
constexpr std::uint8_t kInterior = 0xFFu;

inline int floor_div8(int v) { return v >= 0 ? (v / 8) : -((-v + 7) / 8); }

inline const CliffColumn* field_col(const CliffField& field, int gx, int gz) {
    if (gx < 0 || gz < 0 || gx >= field.w || gz >= field.gh) return nullptr;
    return &field.cols[static_cast<std::size_t>(gz * field.w + gx)];
}

inline int field_top(const CliffField& field, int gx, int gz) {
    const CliffColumn* c = field_col(field, gx, gz);
    return c ? c->top : -1;
}

struct Brick {
    std::uint8_t vox[kBrickVol]{};  // palette index (0 = empty, kInterior = solid core)
    std::uint8_t fade = 0;          // max frontier step of cliffs touching this brick
};

// Sparse 8x8x8 brick grid over terrain-local voxel space with O(1) brick lookup.
class SparseVoxels {
public:
    SparseVoxels(int bx_count, int by_count, int bz_count)
        : bx_(bx_count), by_(by_count), bz_(bz_count),
          index_(static_cast<std::size_t>(bx_count * bz_count * by_count), -1) {
        bricks_.reserve(1024);
        active_.reserve(1024);
    }

    void set(int vx, int vy, int vz, std::uint8_t col, std::uint8_t fade) {
        if (col == 0) return;
        const int bx = vx >> 3, by = vy >> 3, bz = vz >> 3;
        if (bx < 0 || by < 0 || bz < 0 || bx >= bx_ || by >= by_ || bz >= bz_) return;
        const std::size_t slot =
            (static_cast<std::size_t>(bz * bx_ + bx) * static_cast<std::size_t>(by_)) +
            static_cast<std::size_t>(by);
        int bi = index_[slot];
        if (bi < 0) {
            bi = static_cast<int>(bricks_.size());
            index_[slot] = bi;
            bricks_.push_back(Brick{});
            active_.push_back({bx, by, bz, bi});
        }
        Brick& br = bricks_[static_cast<std::size_t>(bi)];
        std::uint8_t& dst = br.vox[((vy & 7) << 6) | ((vz & 7) << 3) | (vx & 7)];
        if (col == kInterior && dst != 0) return;
        dst = col;
        if (col != kInterior && fade > br.fade) br.fade = fade;
    }

    // Faster setter for a vertical (vx, vz) column: reuses the active brick index
    // across consecutive `vy` values inside the same 8-voxel vertical brick.
    void set_col(int vx, int vy, int vz, std::uint8_t col, std::uint8_t fade,
                 int& cur_by, int& cur_bi) {
        if (col == 0) return;
        const int by = vy >> 3;
        if (by != cur_by) {
            const int bx = vx >> 3, bz = vz >> 3;
            if (bx < 0 || by < 0 || bz < 0 || bx >= bx_ || by >= by_ || bz >= bz_) return;
            const std::size_t slot =
                (static_cast<std::size_t>(bz * bx_ + bx) * static_cast<std::size_t>(by_)) +
                static_cast<std::size_t>(by);
            int bi = index_[slot];
            if (bi < 0) {
                bi = static_cast<int>(bricks_.size());
                index_[slot] = bi;
                bricks_.push_back(Brick{});
                active_.push_back({bx, by, bz, bi});
            }
            cur_by = by;
            cur_bi = bi;
        }
        Brick& br = bricks_[static_cast<std::size_t>(cur_bi)];
        std::uint8_t& dst = br.vox[((vy & 7) << 6) | ((vz & 7) << 3) | (vx & 7)];
        if (col == kInterior && dst != 0) return;
        dst = col;
        if (col != kInterior && fade > br.fade) br.fade = fade;
    }

    const Brick* brick_ptr(int bx, int by, int bz) const {
        if (bx < 0 || by < 0 || bz < 0 || bx >= bx_ || by >= by_ || bz >= bz_) return nullptr;
        const std::size_t slot =
            (static_cast<std::size_t>(bz * bx_ + bx) * static_cast<std::size_t>(by_)) +
            static_cast<std::size_t>(by);
        const int bi = index_[slot];
        return bi < 0 ? nullptr : &bricks_[static_cast<std::size_t>(bi)];
    }

    struct ActiveBrick {
        int bx, by, bz, bi;
    };
    const std::vector<ActiveBrick>& active() const { return active_; }
    const Brick& brick(int bi) const { return bricks_[static_cast<std::size_t>(bi)]; }

private:
    int bx_, by_, bz_;
    std::vector<int> index_;
    std::vector<Brick> bricks_;
    std::vector<ActiveBrick> active_;
};

// Extracted front-surface displacement & palette profile from an authored .vox wall model.
// `disp(u, z)` is how many voxels outward from the nominal cliff boundary (vy = 5) the
// sculpted rock reaches (positive = protruding into air, negative = recessed fissure).
struct WallProfile {
    int sx = 0, sy = 0, sz = 0;
    std::uint8_t col_offset = 0;
    std::uint8_t deep_col = 6;
    std::vector<float> disp;
    std::vector<std::uint8_t> col0;
    std::vector<std::uint8_t> col1;

    static std::uint8_t remap(std::uint8_t c, std::uint8_t offset) {
        if (c == 0) return 0;
        const int v = static_cast<int>(c) + static_cast<int>(offset);
        return static_cast<std::uint8_t>(std::clamp(v, 1, 254));
    }

    void load(const VoxModel* m, std::uint8_t offset) {
        sx = sy = sz = 0;
        col_offset = offset;
        deep_col = remap(6, offset);
        disp.clear();
        col0.clear();
        col1.clear();
        if (!m || m->size_x <= 0 || m->size_y <= 0 || m->size_z <= 0) return;
        sx = m->size_x;
        sy = m->size_y;
        sz = m->size_z;
        std::vector<std::uint8_t> dense(static_cast<std::size_t>(sx) * sy * sz, 0);
        for (const auto& v : m->voxels) {
            if (v.x < sx && v.y < sy && v.z < sz) {
                dense[(static_cast<std::size_t>(v.z) * sy + v.y) * sx + v.x] = v.color;
            }
        }
        disp.assign(static_cast<std::size_t>(sx * sz), 0.0f);
        col0.assign(static_cast<std::size_t>(sx * sz), remap(8, offset));
        col1.assign(static_cast<std::size_t>(sx * sz), remap(6, offset));
        constexpr float kNominalY = 5.0f;
        for (int z = 0; z < sz; ++z) {
            for (int x = 0; x < sx; ++x) {
                int front_y = sy - 1;
                std::uint8_t c0 = 8, c1 = 6;
                for (int y = 0; y < sy; ++y) {
                    const std::uint8_t c = dense[(static_cast<std::size_t>(z) * sy + y) * sx + x];
                    if (c) {
                        front_y = y;
                        c0 = c;
                        c1 = (y + 1 < sy && dense[(static_cast<std::size_t>(z) * sy + y + 1) * sx + x])
                                 ? dense[(static_cast<std::size_t>(z) * sy + y + 1) * sx + x]
                                 : c;
                        break;
                    }
                }
                const std::size_t idx = static_cast<std::size_t>(z * sx + x);
                disp[idx] = kNominalY - static_cast<float>(front_y);
                col0[idx] = remap(c0, offset);
                col1[idx] = remap(c1, offset);
            }
        }
    }

    bool valid() const { return sx > 0 && sz > 0 && !disp.empty(); }
};

struct CapProfile {
    int sx = 0, sy = 0, sz = 0;
    std::vector<std::uint8_t> dense;
    // Colours on top of the lip's flat band (rows 3..7), in palette order
    // (the kits ramp dark to light): a full sand top picks among them.
    std::vector<std::uint8_t> top_shades;

    void load(const VoxModel* m, std::uint8_t offset) {
        sx = sy = sz = 0;
        dense.clear();
        if (!m || m->size_x <= 0 || m->size_y <= 0 || m->size_z <= 0) return;
        sx = m->size_x;
        sy = m->size_y;
        sz = m->size_z;
        dense.assign(static_cast<std::size_t>(sx) * sy * sz, 0);
        for (const auto& v : m->voxels) {
            if (v.x < sx && v.y < sy && v.z < sz && v.color != 0) {
                const int c = static_cast<int>(v.color) + static_cast<int>(offset);
                dense[(static_cast<std::size_t>(v.z) * sy + v.y) * sx + v.x] =
                    static_cast<std::uint8_t>(std::clamp(c, 1, 254));
            }
        }
        top_shades.clear();
        const int band_y1 = std::min(sy - 1, 7);
        for (int z = sz - 1; z >= 0 && top_shades.empty(); --z) {
            for (int y = 3; y <= band_y1; ++y) {
                for (int x = 0; x < sx; ++x) {
                    const std::uint8_t c = at(x, y, z);
                    if (c && std::find(top_shades.begin(), top_shades.end(), c) == top_shades.end()) {
                        top_shades.push_back(c);
                    }
                }
            }
        }
        std::sort(top_shades.begin(), top_shades.end());
    }

    bool valid() const { return sx > 0 && sy > 0 && sz > 0; }
    std::uint8_t at(int x, int y, int z) const {
        return dense[(static_cast<std::size_t>(z) * sy + y) * sx + x];
    }
};

struct KitProfiles {
    std::vector<WallProfile> walls;
    CapProfile cap_grass;
    CapProfile cap_sand;
    CapProfile cap_cave;
    bool cave = false;
};

int kit_max_color(const CliffKit& kit) {
    int max_c = 0;
    auto scan = [&](const VoxModel* m) {
        if (m) max_c = std::max(max_c, static_cast<int>(m->max_color));
    };
    for (const VoxModel* w : kit.walls) scan(w);
    scan(kit.cap_grass);
    scan(kit.cap_sand);
    scan(kit.cap_cave);
    return std::max(max_c, 31);
}

// `paints` (CliffField::paints) take the entries after the kits'; returns the
// first of those.
int compute_kit_palette_layout(const std::vector<CliffKit>& kits, const std::vector<std::uint32_t>& paints,
                               std::array<std::uint32_t, 256>* palette_out,
                               std::vector<std::uint8_t>* offsets_out) {
    if (palette_out) palette_out->fill(0);
    if (offsets_out) offsets_out->assign(kits.size(), 0);
    int next_idx = 1;
    for (std::size_t i = 0; i < kits.size(); ++i) {
        const CliffKit& k = kits[i];
        if (k.walls.empty() || !k.walls[0]) continue;
        const int max_c = kit_max_color(k);
        const int offset = std::min(next_idx - 1, 254 - std::min(max_c, 254));
        if (offsets_out) (*offsets_out)[i] = static_cast<std::uint8_t>(std::max(0, offset));
        if (palette_out) {
            const auto& src = k.walls[0]->palette;
            for (int c = 1; c <= max_c && offset + c < 255; ++c) {
                (*palette_out)[static_cast<std::size_t>(offset + c)] = src[static_cast<std::size_t>(c)];
            }
        }
        next_idx = std::min(254, offset + max_c + 1);
    }
    const int first_paint = std::max(1, std::min(next_idx, 255 - static_cast<int>(paints.size())));
    for (std::size_t i = 0; palette_out && i < paints.size(); ++i) {
        (*palette_out)[static_cast<std::size_t>(first_paint) + i] = paints[i];
    }
    return first_paint;
}

// Shared by the threads that mesh a map and those beside it, each of which keeps what it got.
std::shared_ptr<const std::vector<KitProfiles>> cached_kit_profiles(const std::vector<CliffKit>& kits,
                                                                    const std::vector<std::uint8_t>& offsets,
                                                                    std::uint64_t kit_revision) {
    struct ProfileCache {
        std::uint64_t rev = ~0ull;
        std::size_t kit_count = 0;
        const VoxModel* first_wall = nullptr;
        std::shared_ptr<const std::vector<KitProfiles>> profiles;
    };
    static ProfileCache cache;
    static std::mutex in_use;
    const std::lock_guard<std::mutex> lock(in_use);
    const VoxModel* first_wall = kits[0].walls.empty() ? nullptr : kits[0].walls[0];
    if (kit_revision == 0 || cache.rev != kit_revision || cache.kit_count != kits.size() ||
        cache.first_wall != first_wall) {
        std::vector<KitProfiles> profiles(kits.size());
        for (std::size_t i = 0; i < kits.size(); ++i) {
            const std::uint8_t off = i < offsets.size() ? offsets[i] : 0;
            for (const VoxModel* wm : kits[i].walls) {
                WallProfile wp;
                wp.load(wm, off);
                if (wp.valid()) profiles[i].walls.push_back(std::move(wp));
            }
            profiles[i].cap_grass.load(kits[i].cap_grass, off);
            profiles[i].cap_sand.load(kits[i].cap_sand, off);
            profiles[i].cap_cave.load(kits[i].cap_cave, off);
            profiles[i].cave = kits[i].cave;
        }
        cache.profiles = std::make_shared<const std::vector<KitProfiles>>(std::move(profiles));
        cache.rev = kit_revision;
        cache.kit_count = kits.size();
        cache.first_wall = first_wall;
    }
    return cache.profiles;
}

int map_wall_z(int ry, int drop_px, int model_sz) {
    if (model_sz <= 0) return 0;
    if (drop_px <= 1) return model_sz - 1;
    if (model_sz != 64) {
        return std::clamp((ry * (model_sz - 1)) / std::max(1, drop_px - 1), 0, model_sz - 1);
    }
    if (drop_px == 64) return std::clamp(ry, 0, 63);
    if (drop_px < 32) {
        const int half = drop_px / 2;
        if (ry < half) return std::clamp((ry * 15) / std::max(1, half), 0, 15);
        const int rem = drop_px - half;
        return std::clamp(48 + ((ry - half) * 15) / std::max(1, rem - 1), 48, 63);
    }
    const int from_top = drop_px - 1 - ry;
    if (from_top < 16) return 63 - from_top;
    if (ry < 16) return ry;
    return 16 + ((ry - 16) & 31);
}

int pos_mod(int a, int m) {
    const int r = a % m;
    return r < 0 ? r + m : r;
}

std::uint32_t hash2(int a, int b) {
    std::uint32_t h = static_cast<std::uint32_t>(a) * 73856093u ^
                      static_cast<std::uint32_t>(b) * 19349663u;
    h ^= h >> 16;
    h *= 0x7feb352du;
    h ^= h >> 15;
    return h;
}

// Smooth value noise in [0, 1) over voxel columns: drifts of sand a tile or
// two across, with a finer ripple, rather than a pattern that repeats along
// a diagonal (knitted summit tops).
float sand_noise(int wx, int wz) {
    auto octave = [&](int cell, int seed) {
        const int cx = (wx - pos_mod(wx, cell)) / cell, cz = (wz - pos_mod(wz, cell)) / cell;
        auto lattice = [&](int x, int z) {
            return static_cast<float>(hash2(x * 2 + seed, z * 3 - seed) & 0xFFFFu) / 65536.0f;
        };
        auto ease = [](float t) { return t * t * (3.0f - 2.0f * t); };
        const float fx = ease((static_cast<float>(pos_mod(wx, cell)) + 0.5f) / static_cast<float>(cell));
        const float fz = ease((static_cast<float>(pos_mod(wz, cell)) + 0.5f) / static_cast<float>(cell));
        const float a = lattice(cx, cz) + (lattice(cx + 1, cz) - lattice(cx, cz)) * fx;
        const float b = lattice(cx, cz + 1) + (lattice(cx + 1, cz + 1) - lattice(cx, cz + 1)) * fx;
        return a + (b - a) * fz;
    };
    return 0.6f * octave(13, 101) + 0.3f * octave(5, 211) +
           0.1f * static_cast<float>(hash2(wx, wz) & 0xFFu) / 256.0f;
}

void push_quad(std::vector<Vertex>& out, const Vertex& a, const Vertex& b,
               const Vertex& c, const Vertex& d, bool flip, bool reverse_winding) {
    if (!reverse_winding) {
        if (!flip) {
            out.push_back(a); out.push_back(b); out.push_back(c);
            out.push_back(a); out.push_back(c); out.push_back(d);
        } else {
            out.push_back(b); out.push_back(c); out.push_back(d);
            out.push_back(b); out.push_back(d); out.push_back(a);
        }
    } else {
        if (!flip) {
            out.push_back(a); out.push_back(d); out.push_back(c);
            out.push_back(a); out.push_back(c); out.push_back(b);
        } else {
            out.push_back(d); out.push_back(c); out.push_back(b);
            out.push_back(d); out.push_back(b); out.push_back(a);
        }
    }
}

// Precomputed 2D SDF + unit gradient + nearest neighbor offset for a single
// 3x3 occupancy mask + 4 concave inner-corner flags (13-bit key).
struct SdfPattern {
    std::atomic<bool> ready = false;
    float sdf[8][8];
    float grad_x[8][8];
    float grad_z[8][8];
    std::int8_t near_dx[8][8];
    std::int8_t near_dz[8][8];
};

const SdfPattern& lookup_sdf_pattern(unsigned key, const bool occ[3][3],
                                     bool in_ne, bool in_nw, bool in_se, bool in_sw) {
    static std::vector<SdfPattern> lut(8192);
    static std::mutex filling;
    SdfPattern& pat = lut[key & 8191u];
    if (pat.ready.load(std::memory_order_acquire)) return pat;
    const std::lock_guard<std::mutex> lock(filling);
    if (pat.ready.load(std::memory_order_relaxed)) return pat;
    const bool inside = occ[1][1];
    for (int lz = 0; lz < 8; ++lz) {
        const float pz = static_cast<float>(lz) + 0.5f;
        for (int lx = 0; lx < 8; ++lx) {
            const float px = static_cast<float>(lx) + 0.5f;
            float best_d2 = 1e9f;
            float gx_v = 0.0f, gz_v = 0.0f;
            int ndx = 0, ndz = 0;
            for (int dz = -1; dz <= 1; ++dz) {
                for (int dx = -1; dx <= 1; ++dx) {
                    if (occ[dz + 1][dx + 1] == inside) continue;
                    const float bx0 = static_cast<float>(dx * 8);
                    const float bx1 = bx0 + 8.0f;
                    const float bz0 = static_cast<float>(dz * 8);
                    const float bz1 = bz0 + 8.0f;
                    const float cx = std::clamp(px, bx0, bx1);
                    const float cz = std::clamp(pz, bz0, bz1);
                    const float vx = px - cx, vz = pz - cz;
                    const float d2 = vx * vx + vz * vz;
                    if (d2 < best_d2) {
                        best_d2 = d2;
                        gx_v = inside ? -vx : vx;
                        gz_v = inside ? -vz : vz;
                        ndx = dx;
                        ndz = dz;
                    }
                }
            }
            float d = std::sqrt(best_d2);
            if (inside) d = -d;
            if (!inside) {
                // C1-continuous concave fillet across tile edges (kR <= 8) with
                // its exact smooth gradient so diagonal cliffs lose the 8 px step.
                auto apply_fillet = [&](float da, float db, float dax, float daz, float dbx, float dbz) {
                    constexpr float kR = 7.6f;
                    const float h = std::clamp(0.5f + 0.5f * (db - da) / kR, 0.0f, 1.0f);
                    const float ds = db * (1.0f - h) + da * h - kR * h * (1.0f - h);
                    if (ds < d) {
                        d = ds;
                        gx_v = dax * h + dbx * (1.0f - h);
                        gz_v = daz * h + dbz * (1.0f - h);
                    }
                };
                if (in_ne) apply_fillet(pz, 8.0f - px, 0.0f, 1.0f, -1.0f, 0.0f);
                if (in_nw) apply_fillet(pz, px, 0.0f, 1.0f, 1.0f, 0.0f);
                if (in_se) apply_fillet(8.0f - pz, 8.0f - px, 0.0f, -1.0f, -1.0f, 0.0f);
                if (in_sw) apply_fillet(8.0f - pz, px, 0.0f, -1.0f, 1.0f, 0.0f);
            }
            if (inside) {
                auto round_outer = [&](bool a_air, bool b_air, float da, float db,
                                       float ax_out, float az_out, float bx_out, float bz_out) {
                    if (!a_air || !b_air) return;
                    constexpr float kR = 3.0f;
                    const float qa = std::max(0.0f, kR - da);
                    const float qb = std::max(0.0f, kR - db);
                    if (qa > 0.0f && qb > 0.0f) {
                        const float rd = std::sqrt(qa * qa + qb * qb) - kR;
                        if (rd > d) {
                            d = rd;
                            gx_v = ax_out * qa + bx_out * qb;
                            gz_v = az_out * qa + bz_out * qb;
                        }
                    }
                };
                round_outer(!occ[2][1], !occ[1][0], 8.0f - pz, px, 0.0f, 1.0f, -1.0f, 0.0f);
                round_outer(!occ[2][1], !occ[1][2], 8.0f - pz, 8.0f - px, 0.0f, 1.0f, 1.0f, 0.0f);
                round_outer(!occ[0][1], !occ[1][0], pz, px, 0.0f, -1.0f, -1.0f, 0.0f);
                round_outer(!occ[0][1], !occ[1][2], pz, 8.0f - px, 0.0f, -1.0f, 1.0f, 0.0f);
            }
            pat.sdf[lz][lx] = d;
            const float glen = std::sqrt(gx_v * gx_v + gz_v * gz_v);
            if (glen > 1e-4f) {
                pat.grad_x[lz][lx] = gx_v / glen;
                pat.grad_z[lz][lx] = gz_v / glen;
            } else {
                pat.grad_x[lz][lx] = 0.0f;
                pat.grad_z[lz][lx] = 1.0f;
            }
            pat.near_dx[lz][lx] = static_cast<std::int8_t>(ndx);
            pat.near_dz[lz][lx] = static_cast<std::int8_t>(ndz);
        }
    }
    pat.ready.store(true, std::memory_order_release);
    return pat;
}

// A brow fringe voxel `from_top` rows under the brow takes the colour of the
// cap lip's drape at that depth (its outer rows), lighter at the top.
std::uint8_t fringe_colour(const CapProfile& cap, int u, int from_top) {
    const int mx = pos_mod(u, cap.sx);
    const int mz_top = std::min(8, cap.sz);
    const int mz0 = std::clamp(7 - from_top, 0, mz_top - 1);
    for (int my = 3; my <= 5 && my < cap.sy; ++my) {
        for (int mz = mz0; mz < mz_top; ++mz) {
            if (const std::uint8_t v = cap.at(mx, my, mz)) return v;
        }
    }
    return 0;
}

struct TileWork {
    std::int16_t kit = -1;
    std::int16_t lo_t = 32767;
    std::int16_t hi_t = -1;
    std::uint8_t fade = 1;
    bool grass_cap = false;
    bool art_brow = false;
};

struct WorkGrid {
    int sx0 = 0, sz0 = 0, sw = 0;
    int min_gx = 0, max_gx = -1, min_gz = 0, max_gz = -1;
    std::vector<TileWork> cells;

    TileWork& at(int gx, int gz) {
        return cells[static_cast<std::size_t>((gz - sz0) * sw + (gx - sx0))];
    }
    const TileWork& at(int gx, int gz) const {
        return cells[static_cast<std::size_t>((gz - sz0) * sw + (gx - sx0))];
    }
    bool empty() const { return max_gx < min_gx || max_gz < min_gz; }
};

// Mark every tile in [sx0..sx1) x [sz0..sz1) that needs sculpting (exposed
// cliff columns plus their 3x3 neighbourhood for outward rock bulge and inner
// 45-degree fillets).
WorkGrid collect_tile_work(const CliffField& field, int sx0, int sz0, int sx1, int sz1,
                           int cx0, int cz0, int cx1, int cz1) {
    WorkGrid wg;
    wg.sx0 = sx0;
    wg.sz0 = sz0;
    wg.sw = sx1 - sx0;
    wg.min_gx = field.w;
    wg.min_gz = field.gh;
    wg.cells.resize(static_cast<std::size_t>(wg.sw * (sz1 - sz0)));
    for (int gz = cz0; gz < cz1; ++gz) {
        for (int gx = cx0; gx < cx1; ++gx) {
            const CliffColumn& c = field.cols[static_cast<std::size_t>(gz * field.w + gx)];
            if (c.slope >= 0) {
                wg.min_gx = std::min(wg.min_gx, std::max(gx - 1, sx0));
                wg.max_gx = std::max(wg.max_gx, std::min(gx + 1, sx1 - 1));
                wg.min_gz = std::min(wg.min_gz, std::max(gz - 1, sz0));
                wg.max_gz = std::max(wg.max_gz, std::min(gz + 1, sz1 - 1));
                continue;
            }
            if (c.kit < 0 || (c.side_mask == 0 && !c.full_cap) || c.top <= 0) continue;
            int min_lo = c.top;
            for (int s = 0; s < 4; ++s) {
                if (c.side_mask & (1u << s)) min_lo = std::min<int>(min_lo, std::max<int>(0, c.side_lo[s]));
            }
            if (c.rim_mask != ~0ull && c.rim_lo >= 0) {
                min_lo = std::min<int>(min_lo, static_cast<int>(c.rim_lo));
            }
            if (c.side_mask == 0 && c.full_cap) min_lo = std::max(0, static_cast<int>(c.top) - 1);
            if (min_lo >= c.top) continue;
            const std::uint8_t fade = std::max<std::uint8_t>(1, c.fade_step);
            const int rad = c.side_mask != 0 ? 1 : 0;
            for (int dz = -rad; dz <= rad; ++dz) {
                for (int dx = -rad; dx <= rad; ++dx) {
                    const int nx = gx + dx, nz = gz + dz;
                    if (nx < sx0 || nz < sz0 || nx >= sx1 || nz >= sz1) continue;
                    TileWork& tw = wg.at(nx, nz);
                    if (tw.kit < 0 || (dx == 0 && dz == 0)) {
                        tw.kit = c.kit;
                        tw.grass_cap = c.grass_cap;
                        tw.art_brow = c.art_brow;
                    }
                    tw.lo_t = std::min<std::int16_t>(tw.lo_t, static_cast<std::int16_t>(min_lo));
                    tw.hi_t = std::max<std::int16_t>(tw.hi_t, c.top);
                    tw.fade = std::max(tw.fade, fade);
                    wg.min_gx = std::min(wg.min_gx, nx);
                    wg.max_gx = std::max(wg.max_gx, nx);
                    wg.min_gz = std::min(wg.min_gz, nz);
                    wg.max_gz = std::max(wg.max_gz, nz);
                }
            }
        }
    }
    return wg;
}

struct TileNeighbourhood {
    int n_top[3][3]{};
    bool n_cliff[3][3]{};
    int nb_hi[3][3]{}, nb_lo[3][3]{};
    const KitProfiles* wall_kit[3][3]{};
    bool nb_grass[3][3]{};
    bool nb_art[3][3]{};
    std::uint32_t nb_fringe[3][3]{};
    std::uint64_t n_mask[3][3]{};
    int n_rim_lo[3][3]{};
    int band_cuts[24]{};
    int n_cuts = 0;
    bool near_clearance = false;
};

struct TileCapState {
    float cap_sdf[8][8]{};
    int cap_top[8][8]{};
    int cap_u[8][8]{};
    bool cap_grass[8][8]{};
    bool cap_none[8][8]{};
};

TileNeighbourhood gather_tile_neighbourhood(const CliffField& field,
                                            const std::vector<KitProfiles>& profiles,
                                            const KitProfiles& kp, const TileWork& tw,
                                            const CliffColumn* self_col, int gx, int gz) {
    TileNeighbourhood nb;
    auto add_cut = [&](int t) {
        t = std::clamp(t, static_cast<int>(tw.lo_t), static_cast<int>(tw.hi_t));
        for (int i = 0; i < nb.n_cuts; ++i) {
            if (nb.band_cuts[i] == t) return;
        }
        if (nb.n_cuts < 24) nb.band_cuts[nb.n_cuts++] = t;
    };
    add_cut(tw.lo_t);
    add_cut(tw.hi_t);
    for (int dz = -1; dz <= 1; ++dz) {
        for (int dx = -1; dx <= 1; ++dx) {
            const CliffColumn* nc = field_col(field, gx + dx, gz + dz);
            const int nt = nc ? std::max(0, static_cast<int>(nc->top)) : 0;
            nb.n_top[dz + 1][dx + 1] = nt;
            nb.n_cliff[dz + 1][dx + 1] = nc && nc->kit >= 0;
            nb.n_mask[dz + 1][dx + 1] = nc ? nc->rim_mask : ~0ull;
            nb.n_rim_lo[dz + 1][dx + 1] = (nc && nc->rim_mask != ~0ull) ? static_cast<int>(nc->rim_lo) : -1;
            if (nc && (nc->keep_clear || nc->ramp)) nb.near_clearance = true;
            if (nt > tw.lo_t && nt < tw.hi_t) add_cut(nt);
            if (nb.n_rim_lo[dz + 1][dx + 1] > tw.lo_t && nb.n_rim_lo[dz + 1][dx + 1] < tw.hi_t) {
                add_cut(nb.n_rim_lo[dz + 1][dx + 1]);
            }

            const CliffColumn* owner = (nc && nc->kit >= 0) ? nc : self_col;
            int oh = owner ? owner->top : 0;
            int ol = tw.lo_t;
            if (owner && owner->side_mask) {
                ol = owner->top;
                for (int s = 0; s < 4; ++s) {
                    if (owner->side_mask & (1u << s)) {
                        ol = std::min<int>(ol, std::max<int>(0, owner->side_lo[s]));
                    }
                }
            }
            if (owner && owner->rim_mask != ~0ull && owner->rim_lo >= 0) {
                ol = std::min<int>(ol, static_cast<int>(owner->rim_lo));
            }
            const auto& source = owner && owner->kit >= 0
                ? profiles[static_cast<std::size_t>(owner->kit)] : kp;
            nb.wall_kit[dz + 1][dx + 1] = source.walls.empty() ? &kp : &source;
            nb.nb_hi[dz + 1][dx + 1] = oh;
            nb.nb_lo[dz + 1][dx + 1] = ol;
            nb.nb_grass[dz + 1][dx + 1] = owner ? owner->grass_cap : tw.grass_cap;
            nb.nb_art[dz + 1][dx + 1] = owner ? owner->art_brow : tw.art_brow;
            nb.nb_fringe[dz + 1][dx + 1] = owner ? owner->fringe : 0u;
        }
    }
    std::sort(nb.band_cuts, nb.band_cuts + nb.n_cuts);
    return nb;
}

const SdfPattern* compute_band_sdf(const TileNeighbourhood& nb, int b_hi, SdfPattern* dyn_pat,
                                   bool px_inside[8][8]) {
    bool band_masked = false;
    for (int dz = 0; dz < 3 && !band_masked; ++dz) {
        for (int dx = 0; dx < 3; ++dx) {
            if (nb.n_top[dz][dx] >= b_hi && nb.n_mask[dz][dx] != ~0ull &&
                nb.n_rim_lo[dz][dx] >= 0 && nb.n_rim_lo[dz][dx] < b_hi) {
                band_masked = true;
                break;
            }
        }
    }
    if (!band_masked) {
        bool occ[3][3];
        bool any_solid = false, any_air = false, any_cliff_solid = false;
        unsigned key = 0;
        for (int dz = 0; dz < 3; ++dz) {
            for (int dx = 0; dx < 3; ++dx) {
                const bool s = nb.n_top[dz][dx] >= b_hi;
                occ[dz][dx] = s;
                if (s) key |= 1u << static_cast<unsigned>(dz * 3 + dx);
                any_solid |= s;
                any_air |= !s;
                if (s && nb.n_cliff[dz][dx]) any_cliff_solid = true;
            }
        }
        if (!any_solid || !any_air || !any_cliff_solid) return nullptr;
        const bool in_ne = !occ[1][1] && occ[0][1] && occ[1][2] && nb.n_cliff[0][1] && nb.n_cliff[1][2];
        const bool in_nw = !occ[1][1] && occ[0][1] && occ[1][0] && nb.n_cliff[0][1] && nb.n_cliff[1][0];
        const bool in_se = !occ[1][1] && occ[2][1] && occ[1][2] && nb.n_cliff[2][1] && nb.n_cliff[1][2];
        const bool in_sw = !occ[1][1] && occ[2][1] && occ[1][0] && nb.n_cliff[2][1] && nb.n_cliff[1][0];
        if (in_ne) key |= 1u << 9;
        if (in_nw) key |= 1u << 10;
        if (in_se) key |= 1u << 11;
        if (in_sw) key |= 1u << 12;
        for (int lz = 0; lz < 8; ++lz) {
            for (int lx = 0; lx < 8; ++lx) px_inside[lz][lx] = occ[1][1];
        }
        return &lookup_sdf_pattern(key, occ, in_ne, in_nw, in_se, in_sw);
    }

    bool px_occ[24][24];
    bool any_solid = false, any_air = false, any_cliff_solid = false;
    for (int dz = 0; dz < 3; ++dz) {
        for (int dx = 0; dx < 3; ++dx) {
            const bool tile_hi = nb.n_top[dz][dx] >= b_hi;
            const bool masked = tile_hi && nb.n_mask[dz][dx] != ~0ull &&
                                nb.n_rim_lo[dz][dx] >= 0 && nb.n_rim_lo[dz][dx] < b_hi;
            const std::uint64_t m = tile_hi ? (masked ? nb.n_mask[dz][dx] : ~0ull) : 0ull;
            if (m != 0ull) {
                any_solid = true;
                if (nb.n_cliff[dz][dx]) any_cliff_solid = true;
            }
            if (m != ~0ull) any_air = true;
            for (int lz = 0; lz < 8; ++lz) {
                for (int lx = 0; lx < 8; ++lx) {
                    px_occ[dz * 8 + lz][dx * 8 + lx] = ((m >> (lz * 8 + lx)) & 1ull) != 0;
                }
            }
        }
    }
    if (!any_solid || !any_air || !any_cliff_solid) return nullptr;

    for (int lz = 0; lz < 8; ++lz) {
        const int cz = 8 + lz;
        const float pz = static_cast<float>(cz) + 0.5f;
        for (int lx = 0; lx < 8; ++lx) {
            const int cx = 8 + lx;
            const float px = static_cast<float>(cx) + 0.5f;
            const bool ins = px_occ[cz][cx];
            px_inside[lz][lx] = ins;
            float best_d2 = 1e9f;
            float gx_v = 0.0f, gz_v = 0.0f;
            int ndx = 0, ndz = 0;
            const int oz0 = std::max(0, cz - 7), oz1 = std::min(23, cz + 7);
            const int ox0 = std::max(0, cx - 7), ox1 = std::min(23, cx + 7);
            for (int oz = oz0; oz <= oz1; ++oz) {
                for (int ox = ox0; ox <= ox1; ++ox) {
                    if (px_occ[oz][ox] == ins) continue;
                    const float qx = std::clamp(px, static_cast<float>(ox), static_cast<float>(ox + 1));
                    const float qz = std::clamp(pz, static_cast<float>(oz), static_cast<float>(oz + 1));
                    const float vx = px - qx, vz = pz - qz;
                    const float d2 = vx * vx + vz * vz;
                    if (d2 < best_d2) {
                        best_d2 = d2;
                        gx_v = ins ? -vx : vx;
                        gz_v = ins ? -vz : vz;
                        ndx = (ox >> 3) - 1;
                        ndz = (oz >> 3) - 1;
                    }
                }
            }
            const float d = (best_d2 < 1e8f) ? (ins ? -std::sqrt(best_d2) : std::sqrt(best_d2))
                                             : (ins ? -8.0f : 8.0f);
            dyn_pat->sdf[lz][lx] = d;
            const float glen = std::sqrt(gx_v * gx_v + gz_v * gz_v);
            if (glen > 1e-4f) {
                dyn_pat->grad_x[lz][lx] = gx_v / glen;
                dyn_pat->grad_z[lz][lx] = gz_v / glen;
            } else {
                dyn_pat->grad_x[lz][lx] = 0.0f;
                dyn_pat->grad_z[lz][lx] = 1.0f;
            }
            dyn_pat->near_dx[lz][lx] = static_cast<std::int8_t>(ndx);
            dyn_pat->near_dz[lz][lx] = static_cast<std::int8_t>(ndz);
        }
    }
    return dyn_pat;
}

void sculpt_band_wall_voxels(const CliffField& field, const TileWork& tw,
                             const TileNeighbourhood& nb, const SdfPattern& pat,
                             const bool px_inside[8][8], int gx, int gz,
                             int local_gx, int local_gz, int b_lo, int b_hi, float max_bulge,
                             TileCapState* cap, SparseVoxels* grid) {
    const int wy0 = b_lo * 8, wy1 = b_hi * 8;
    for (int lz = 0; lz < 8; ++lz) {
        const int wz = (field.z0 + gz) * 8 + lz;
        const int vz = local_gz * 8 + lz;
        for (int lx = 0; lx < 8; ++lx) {
            const float d = pat.sdf[lz][lx];
            if (d > 3.6f || d < -6.2f) continue;

            const int vx = local_gx * 8 + lx;
            if (d < -4.8f) {
                int cur_by = -1, cur_bi = -1;
                for (int vy = wy0; vy < wy1; ++vy) {
                    grid->set_col(vx + kPad, vy, vz + kPad, kInterior, 0, cur_by, cur_bi);
                }
                continue;
            }

            const bool inside = px_inside[lz][lx];
            const int ox_i = inside ? 1 : (1 + pat.near_dx[lz][lx]);
            const int oz_i = inside ? 1 : (1 + pat.near_dz[lz][lx]);
            const KitProfiles& rock = *nb.wall_kit[oz_i][ox_i];
            const int c_hi_t = std::max(b_hi, nb.nb_hi[oz_i][ox_i]);
            const int c_lo_t = std::min(b_lo, nb.nb_lo[oz_i][ox_i]);
            const bool c_grass = nb.nb_grass[oz_i][ox_i];
            const bool c_art = nb.nb_art[oz_i][ox_i];
            const int wx = (field.x0 + gx) * 8 + lx;

            const float nx = pat.grad_x[lz][lx], nz = pat.grad_z[lz][lx];
            const int u_i = (std::abs(nz) >= std::abs(nx)) ? wx : wz;
            const int span = (u_i >= 0 ? u_i / 40 : (u_i - 39) / 40);
            const std::size_t wi =
                hash2(span, (c_hi_t * 31) ^ (std::abs(nz) >= std::abs(nx) ? 1 : 2)) % rock.walls.size();
            const WallProfile& wp = rock.walls[wi];
            const int mx = pos_mod(u_i, wp.sx);

            const int full_lo_y = c_lo_t * 8;
            const int full_hi_y = c_hi_t * 8;
            const int drop_px = std::max(8, full_hi_y - full_lo_y);
            int fringe_rows = 0;
            const CapProfile* fringe_cap = nullptr;
            if (!rock.cave && nz >= 0.7f && b_hi == c_hi_t) {
                const int flx = ox_i == 1 ? pos_mod(wx, 8) : (ox_i == 0 ? 7 : 0);
                fringe_rows = fringe_depth(nb.nb_fringe[oz_i][ox_i], flx);
                fringe_cap = c_grass ? (rock.cap_grass.valid() ? &rock.cap_grass : &rock.cap_sand)
                                     : (rock.cap_sand.valid() ? &rock.cap_sand : &rock.cap_grass);
                if (!fringe_cap->valid()) fringe_rows = 0;
            }

            if (b_hi == c_hi_t && std::abs(d) < std::abs(cap->cap_sdf[lz][lx])) {
                cap->cap_sdf[lz][lx] = d;
                cap->cap_top[lz][lx] = b_hi;
                cap->cap_u[lz][lx] = u_i;
                cap->cap_grass[lz][lx] = c_grass;
                cap->cap_none[lz][lx] = c_art;
            }

            int cur_by = -1, cur_bi = -1;
            for (int vy = wy0; vy < wy1; ++vy) {
                const int ry = std::clamp(vy - full_lo_y, 0, drop_px - 1);
                const int mz = map_wall_z(ry, drop_px, wp.sz);
                const std::size_t pidx = static_cast<std::size_t>(mz * wp.sx + mx);
                float disp = std::min(wp.disp[pidx], max_bulge);
                const int from_top = full_hi_y - 1 - vy;
                if (from_top < 3) disp = std::min(disp, 1.0f + 0.55f * static_cast<float>(from_top));
                if (from_top >= 0 && from_top < fringe_rows && d <= disp + 1.0f) {
                    if (const std::uint8_t g = fringe_colour(*fringe_cap, wx, from_top)) {
                        grid->set_col(vx + kPad, vy, vz + kPad, g, tw.fade, cur_by, cur_bi);
                        continue;
                    }
                }
                if (d > disp) continue;

                const float depth_in = disp - d;
                std::uint8_t col = wp.col0[pidx];
                if (depth_in >= 2.2f) col = wp.deep_col;
                else if (depth_in >= 1.1f) col = wp.col1[pidx];
                grid->set_col(vx + kPad, vy, vz + kPad, col, tw.fade, cur_by, cur_bi);
            }
        }
    }
}

void sculpt_tile_caps(const CliffField& field, const KitProfiles& kp, const TileWork& tw,
                      const CliffColumn* self_col, const TileCapState& cap, int gx, int gz,
                      int local_gx, int local_gz, int self_top, int by_count, bool near_clearance,
                      SparseVoxels* grid) {
    for (int lz = 0; lz < 8; ++lz) {
        const int vz = local_gz * 8 + lz;
        const int wz = (field.z0 + gz) * 8 + lz;
        for (int lx = 0; lx < 8; ++lx) {
            const int vx = local_gx * 8 + lx;
            const int wx = (field.x0 + gx) * 8 + lx;
            const int ctop = cap.cap_top[lz][lx];
            if (ctop > 0 && !cap.cap_none[lz][lx] && kp.cave) {
                const CapProfile* lip = kp.cave
                    ? (kp.cap_cave.valid() ? &kp.cap_cave
                                           : (kp.cap_sand.valid() ? &kp.cap_sand : &kp.cap_grass))
                    : (cap.cap_grass[lz][lx] ? (kp.cap_grass.valid() ? &kp.cap_grass : &kp.cap_sand)
                                             : (kp.cap_sand.valid() ? &kp.cap_sand : &kp.cap_grass));
                if (lip && lip->valid()) {
                    const float d = cap.cap_sdf[lz][lx];
                    const int my = static_cast<int>(std::lround(5.0f - d));
                    if (!(near_clearance && d > 0.6f) && my >= 0 && my < lip->sy) {
                        const int px_self_top =
                            (self_col && self_col->rim_mask != ~0ull && self_col->rim_lo >= 0 &&
                             ((self_col->rim_mask >> (lz * 8 + lx)) & 1ull) == 0)
                                ? std::max<int>(0, self_col->rim_lo)
                                : self_top;
                        const int mx = pos_mod(cap.cap_u[lz][lx], lip->sx);
                        const int hi_y = ctop * 8;
                        for (int mz = 0; mz < lip->sz; ++mz) {
                            const std::uint8_t v = lip->at(mx, my, mz);
                            if (!v) continue;
                            const int vy = hi_y + (mz - 8);
                            if (vy < 0 || vy >= by_count * 8) continue;
                            if (near_clearance && vy >= hi_y) continue;
                            if (px_self_top > ctop && vy < px_self_top * 8) continue;
                            grid->set(vx + kPad, vy, vz + kPad, v, tw.fade);
                        }
                    }
                }
            }
            if (self_col && self_col->full_cap && self_top > 0) {
                const bool sand = !kp.cave && kp.cap_sand.valid();
                const CapProfile* ccap = kp.cap_cave.valid() ? &kp.cap_cave
                                         : sand              ? &kp.cap_sand
                                                             : nullptr;
                const int hi_y = self_top * 8;
                const int mx = ccap ? pos_mod(sand ? wx + 5 * wz : wx, ccap->sx) : 0;
                const int my_in =
                    !ccap  ? 0
                    : sand ? std::min(ccap->sy - 1, 3 + pos_mod(wz * 3 + wx, 5))
                           : std::min(ccap->sy - 1, 7 + pos_mod(wz, std::max(1, ccap->sy - 7)));
                const std::uint8_t fallback_c =
                    !kp.walls.empty() ? kp.walls[0].deep_col : static_cast<std::uint8_t>(1);
                const int base_vy = std::max(0, hi_y - 3);
                if (base_vy > 0) grid->set(vx + kPad, base_vy - 1, vz + kPad, kInterior, 0);
                bool stamped = false;
                if (sand && !ccap->top_shades.empty()) {
                    const auto& shades = ccap->top_shades;
                    const int count = static_cast<int>(shades.size());
                    const float t = (sand_noise(wx, wz) - 0.5f) / 0.135f;
                    int shade = 0;
                    for (int b = 0; b + 1 < count; ++b) {
                        const float cut = count == 2 ? 0.0f
                                                     : -1.2f + 2.6f * static_cast<float>(b) /
                                                                   static_cast<float>(count - 2);
                        if (t >= cut) shade = b + 1;
                    }
                    for (int d = 1; d >= 0; --d) {
                        const int vy = hi_y - d;
                        if (vy < 0 || vy >= by_count * 8) continue;
                        grid->set(vx + kPad, vy, vz + kPad,
                                  shades[static_cast<std::size_t>(std::max(0, shade - d))], tw.fade);
                        stamped = true;
                    }
                } else if (ccap) {
                    for (int mz = 5; mz < ccap->sz; ++mz) {
                        const std::uint8_t v = ccap->at(mx, my_in, mz);
                        if (!v) continue;
                        const int vy = hi_y + (mz - 8) + (sand ? 1 : 0);
                        if (vy >= 0 && vy < by_count * 8) {
                            grid->set(vx + kPad, vy, vz + kPad, v, tw.fade);
                            stamped = true;
                        }
                    }
                }
                if (!stamped) {
                    for (int vy = base_vy; vy <= hi_y && vy < by_count * 8; ++vy) {
                        grid->set(vx + kPad, vy, vz + kPad, fallback_c, tw.fade);
                    }
                }
            }
        }
    }
}

// Sculpt continuous 2D-SDF rock walls, interior seals, and overhanging caps.
void sculpt_cliff_voxels(const CliffField& field, const std::vector<KitProfiles>& profiles,
                         const WorkGrid& wg, int by_count, SparseVoxels* grid) {
    for (int gz = wg.min_gz; gz <= wg.max_gz; ++gz) {
        for (int gx = wg.min_gx; gx <= wg.max_gx; ++gx) {
            const TileWork& tw = wg.at(gx, gz);
            if (tw.kit < 0 || tw.hi_t <= tw.lo_t) continue;
            const KitProfiles& kp = profiles[static_cast<std::size_t>(tw.kit)];
            if (kp.walls.empty()) continue;

            const int self_top = std::max(0, field_top(field, gx, gz));
            const CliffColumn* self_col = field_col(field, gx, gz);
            if (self_col->keep_clear || self_col->ramp) continue;

            const TileNeighbourhood nb =
                gather_tile_neighbourhood(field, profiles, kp, tw, self_col, gx, gz);
            TileCapState cap;
            for (int lz = 0; lz < 8; ++lz) {
                for (int lx = 0; lx < 8; ++lx) {
                    cap.cap_sdf[lz][lx] = 99.0f;
                    cap.cap_top[lz][lx] = -1;
                    cap.cap_u[lz][lx] = 0;
                    cap.cap_grass[lz][lx] = tw.grass_cap;
                    cap.cap_none[lz][lx] = tw.art_brow;
                }
            }

            const float max_bulge = nb.near_clearance ? 1.1f : 3.4f;
            const int local_gx = gx - wg.min_gx;
            const int local_gz = gz - wg.min_gz;
            for (int bi = 0; bi + 1 < nb.n_cuts; ++bi) {
                const int b_lo = nb.band_cuts[bi], b_hi = nb.band_cuts[bi + 1];
                if (b_hi <= b_lo) continue;
                SdfPattern dyn_pat;
                bool px_inside[8][8]{};
                const SdfPattern* pat = compute_band_sdf(nb, b_hi, &dyn_pat, px_inside);
                if (!pat) continue;
                sculpt_band_wall_voxels(field, tw, nb, *pat, px_inside, gx, gz, local_gx, local_gz,
                                        b_lo, b_hi, max_bulge, &cap, grid);
            }
            sculpt_tile_caps(field, kp, tw, self_col, cap, gx, gz, local_gx, local_gz, self_top,
                             by_count, nb.near_clearance, grid);
        }
    }
}

// The rock of planned maps (CliffField::slopes): height fields wearing the game's own
// painted rock, and the upright walls they go up and down by. A wall that faces the
// viewer wears its own picture, any other rock grown from the map's (RockTexture.h). Its
// stones stand out where their art is light, and what lies in the dark between them lies
// back. A face no art was drawn for takes the kit's rock.
class SlopeStamper {
public:
    SlopeStamper(const CliffField& field, const std::vector<KitProfiles>& profiles, const WorkGrid& wg, int first_paint,
                 SparseVoxels* grid)
        : field_(field), profiles_(profiles), wg_(wg), first_paint_(first_paint), grid_(grid),
          w_((wg.max_gx - wg.min_gx + 1) * 8), h_((wg.max_gz - wg.min_gz + 1) * 8),
          columns_(static_cast<std::size_t>(w_ + 2) * static_cast<std::size_t>(h_ + 2)) {
        for (std::size_t k = 0; k < ledge_.size(); ++k) {
            ledge_[k] = kLedge * std::sin(6.2831853f * static_cast<float>(k) / static_cast<float>(ledge_.size()));
        }
    }

    void stamp() {
        // One pixel round the work tiles is read too: what a column shows
        // depends on those beside it.
        bool any = false;
        for (int gz = wg_.min_gz - 1; gz <= wg_.max_gz + 1; ++gz) {
            for (int gx = wg_.min_gx - 1; gx <= wg_.max_gx + 1; ++gx) any = read_tile(gx, gz) || any;
        }
        if (!any) return;
        for (int pz = -1; pz <= h_; ++pz) {
            for (int px = -1; px <= w_; ++px) {
                Column* c = column(px, pz);
                if (c->top < 0) continue;
                c->seen = lowest(px, pz, [this](const Column& n) { return sure(n); });
                c->open_ns = open_between(column(px, pz - 1), column(px, pz + 1));
                c->open_ew = open_between(column(px - 1, pz), column(px + 1, pz));
            }
        }
        if (vaulted_) open_vaults();
        for (int pz = 0; pz < h_; ++pz) {
            for (int px = 0; px < w_; ++px) fill(px, pz);
        }
    }

private:
    // Round a hole the rock shows down to its floor.
    void open_vaults() {
        for (int pz = -1; pz <= h_; ++pz) {
            for (int px = -1; px <= w_; ++px) {
                Column* c = column(px, pz);
                if (c->top < 0) continue;
                if (c->floor != VaultTile::kNone) c->seen = std::min<std::int16_t>(c->seen, static_cast<std::int16_t>(c->floor - 1));
                for (const auto& [dx, dz] : kBeside) {
                    const Column* n = column(px + dx, pz + dz);
                    if (n && n->floor != VaultTile::kNone) c->seen = std::min(c->seen, n->floor);
                }
            }
        }
    }
    static constexpr std::array<std::pair<int, int>, 4> kBeside{{{0, 1}, {0, -1}, {1, 0}, {-1, 0}}};
    // What a wall of a hole shows at a height, or its roof: rock, and further in the dark.
    // 0: nothing of the kind is there, or it is the cliff's own face.
    std::uint8_t inside_vault(int px, int pz, int y) {
        constexpr float kLight = 7.0f;  // px into a cave
        constexpr int kRoof = 3;        // px of it seen from the side
        constexpr int kSill = 3;        // px the ground before a hole may stand over its floor
        const Column& c = *column(px, pz);
        const Column* hole = c.floor != VaultTile::kNone && y >= c.roof && y < c.roof + kRoof ? &c : nullptr;
        bool along_x = true;
        for (std::size_t k = 0; k < kBeside.size(); ++k) {
            const Column* n = column(px + kBeside[k].first, pz + kBeside[k].second);
            if (!n || !n->hollow(y)) continue;
            hole = n;
            along_x = k < 2;
        }
        if (!hole) return 0;
        if (c.ground && y < hole->floor + kSill) return hole->floor_paint;
        const float behind = c.deep <= 0.0f || c.ground ? 100.0f : c.in - c.deep * static_cast<float>(y - c.foot) / static_cast<float>(std::max(1, c.crest - c.foot));
        if (behind < 1.5f) return 0;
        const bool lit = behind < kLight + 3.0f * static_cast<float>(hash2(c.x >> 1, y >> 1) & 0xFFu) / 255.0f;
        if (hole->dark != 0 && !lit) return hole->dark;
        return field_.wall_rows() > 0 ? palette_entry(field_.wall[field_.wall_pixel(along_x ? c.x : c.z + 101, on_land(y))]) : std::uint8_t{0};
    }

    static constexpr std::int16_t kShut = 0x7FFF;
    struct Column {
        std::int16_t top = -1;   // px; -1: neither rock nor the ground next to some
        std::int16_t low = -1;   // the same, rounded down
        std::int16_t seen = -1;  // how far down a side of it is open
        std::int16_t open_ns = kShut, open_ew = kShut;  // the same to the north or south, and to the east or west
        std::int16_t foot = 0, crest = 0;  // px: of its wall
        float deep = 0.0f, in = 0.0f;      // px; no wall where `deep` is 0
        std::int16_t along = 0, row = 0, brink = 0;  // the wall's art, as in RockSlopeTile
        std::uint8_t shown = 0, turn = 0;
        int x = 0, z = 0;        // where it stands on the land, px
        std::uint8_t phase = 0;  // of the wall's ledges
        std::uint8_t paint = 0;  // palette entry of its own art, 0: none
        std::uint8_t fade = 0;
        std::int8_t kit = -1;
        bool ground = false;  // next to the rock, drawn elsewhere
        bool hangs = false;   // its art does, by the brink (RockSlopeTile)
        // The hole under it (VaultTile), and of that floor the palette entry.
        std::int16_t floor = VaultTile::kNone, roof = 0;
        std::uint8_t floor_paint = 0;
        std::uint8_t dark = 0;  // that of the inside of a cave
        bool hollow(int y) const { return floor != VaultTile::kNone && y >= floor && y < roof; }
        bool behind() const { return in >= deep; }  // the wall's upper edge
    };

    Column* column(int px, int pz) {
        if (px < -1 || pz < -1 || px > w_ || pz > h_) return nullptr;
        return &columns_[static_cast<std::size_t>((pz + 1) * (w_ + 2) + px + 1)];
    }
    std::int16_t open_between(const Column* a, const Column* b) const {
        std::int16_t low = kShut;
        for (const Column* n : {a, b}) {
            if (n && n->top >= 0) low = std::min(low, sure(*n));
        }
        return low;
    }
    template <typename Fn>
    std::int16_t lowest(int px, int pz, Fn of) {
        std::int16_t low = of(*column(px, pz));
        for (const auto& [dx, dz] : {std::pair{1, 0}, std::pair{-1, 0}, std::pair{0, 1}, std::pair{0, -1}}) {
            const Column* n = column(px + dx, pz + dz);
            if (n && n->top >= 0) low = std::min(low, of(*n));
        }
        return low;
    }

    bool read_tile(int gx, int gz) {
        const CliffColumn* own = field_col(field_, gx, gz);
        if (!own || own->slope < 0 || own->kit < 0 || profiles_[static_cast<std::size_t>(own->kit)].walls.empty()) return false;
        const RockSlopeTile& t = field_.slopes[static_cast<std::size_t>(own->slope)];
        const int ox = (gx - wg_.min_gx) * 8, oz = (gz - wg_.min_gz) * 8;
        const auto set = [&](int px, int pz, int eighths, std::uint8_t paint, std::size_t wall_of) {
            Column* c = column(px, pz);
            if (!c) return;
            *c = Column{};
            c->top = c->low = static_cast<std::int16_t>(eighths / 8);
            c->paint = palette_entry(paint);
            c->fade = std::max<std::uint8_t>(1, own->fade_step);
            c->kit = static_cast<std::int8_t>(own->kit);
            c->x = (field_.land_x + wg_.min_gx) * 8 + px;
            c->z = (field_.land_z + wg_.min_gz) * 8 + pz;
            if (t.deep[wall_of] == 0 || (t.shown[wall_of] == 0 && field_.wall_rows() == 0)) return;
            c->foot = t.foot[wall_of];
            c->crest = t.crest[wall_of];
            c->deep = static_cast<float>(t.deep[wall_of]) * 0.25f;
            c->in = static_cast<float>(t.in[wall_of]) * 0.25f;
            c->along = t.along[wall_of];
            c->row = t.row[wall_of];
            c->brink = t.brink[wall_of];
            c->shown = field_.wall_rows() == 0 ? std::uint8_t{255} : t.shown[wall_of];
            c->turn = t.turn[wall_of];
            c->hangs = t.hangs != 0;
            c->phase = static_cast<std::uint8_t>(wander(c->x + c->z));
        };
        for (int q = 0; q < 64; ++q) {
            const auto i = static_cast<std::size_t>(q);
            set(ox + q % 8, oz + q / 8, t.top[i] + 4, t.paint[i], i);
            Column* c = column(ox + q % 8, oz + q / 8);
            if (c && c->deep > 0.0f && !c->behind()) c->top = c->crest;
            if (!c || t.vault == 0) continue;
            const VaultTile& vault = field_.vaults[t.vault - 1u];
            c->floor = vault.floor[i];
            c->roof = vault.roof[i];
            c->floor_paint = palette_entry(vault.paint[i]);
            c->dark = palette_entry(static_cast<std::uint8_t>(vault.dark));
            vaulted_ = true;
        }
        // The ground next to it: a drop from there into the rock shows its side, which
        // is the same wall's.
        for (int s = 0; s < 4; ++s) {
            for (int k = 0; k < 8; ++k) {
                const std::int16_t ground = t.beside[static_cast<std::size_t>(s)][static_cast<std::size_t>(k)];
                if (ground < 0) continue;
                const int px = s < 2 ? k : (s == 2 ? 8 : -1), pz = s < 2 ? (s == 0 ? 8 : -1) : k;
                // It may lean: a voxel is up to its upper side, and as low as its lower.
                set(ox + px, oz + pz, ground + 7, t.beside_paint[static_cast<std::size_t>(s)][static_cast<std::size_t>(k)],
                    static_cast<std::size_t>(std::clamp(pz, 0, 7) * 8 + std::clamp(px, 0, 7)));
                Column* c = column(ox + px, oz + pz);
                if (!c) continue;
                c->low = static_cast<std::int16_t>(ground / 8);
                c->ground = true;
                if (c->deep <= 0.0f) continue;
                c->deep = c->top >= c->crest - 4 ? c->deep : 0.0f;  // it rises from the ground, or goes down from it
                c->in = c->deep + 4.0f;  // solid, whatever its art
                c->crest = std::max(c->top, c->foot);
            }
        }
        return true;
    }

    // ---- walls ----------------------------------------------------------------

    static constexpr float kLedge = 0.6f;                  // px a wall's ledges stand out
    static constexpr float kLeast = -1.6f, kMost = 2.4f;  // px its stones do, from dark to light
    static constexpr int kLayer = 19;                      // px from one ledge to the next
    static constexpr float kEdge = 5.0f;                   // px of its height, at either end

    int on_land(int y) const { return y + field_.land_up * 8; }
    // Where along a wall its ledges are higher or lower, of 256 to a layer.
    static int wander(int along) {
        const auto lattice = [](int k) { return static_cast<float>(hash2(k, 7) & 0xFFu); };
        const int cell = along >= 0 ? along / 37 : -((36 - along) / 37);
        const float t = static_cast<float>(along - cell * 37) / 37.0f, s = t * t * (3.0f - 2.0f * t);
        return static_cast<int>(lattice(cell) * (1.0f - s) + lattice(cell + 1) * s);
    }

    // What a wall shows at a height, and how far that stands out of it.
    struct Stone {
        std::uint8_t paint = 0, out = 0;
    };
    // Where one art goes over into another, each has its share of the wall, and the stones
    // of both that stand out most show: no line is seen between them.
    static Stone lock(const Stone& a, const Stone& b, float share_of_a) {
        constexpr float kLock = 0.6f;
        const float out = static_cast<float>(static_cast<int>(a.out) - static_cast<int>(b.out)) / 255.0f;
        return share_of_a + 0.5f * kLock * out >= 0.5f ? a : b;
    }
    static float share(float from, float to, float v) { return std::clamp((v - from) / (to - from), 0.0f, 1.0f); }

    // Where rock breaks off beside a lower piece of itself that side shows, whichever way
    // its wall faces: 1 one to the north or south, -1 to the east or west, 0 none. Ground
    // that stands over it shows as much below its turf.
    static int cut_side(const Column& c, int y) {
        constexpr int kDeep = 8, kTurf = 3;  // px; a wall that leans is open so far too
        if (y >= c.top - (c.ground ? kTurf : kDeep)) return 0;
        const bool ns = y >= c.open_ns, ew = y >= c.open_ew;
        if (ns != ew) return ns ? 1 : -1;
        return ns && c.deep <= 0.0f ? (c.open_ns <= c.open_ew ? 1 : -1) : 0;
    }

    // Rock no picture shows runs along the wall, whichever way that goes.
    Stone grown(const Column& c, int y) const {
        const auto at = [&](int along) {
            const std::size_t i = field_.wall_pixel(along, on_land(y));
            return Stone{field_.wall[i], field_.wall_out[i]};
        };
        const int cut = cut_side(c, y);
        const float west_east = cut != 0 ? (cut < 0 ? 1.0f : 0.0f) : share(75.0f, 180.0f, static_cast<float>(c.turn));
        if (west_east <= 0.0f) return at(c.x);
        if (west_east >= 1.0f) return at(c.z + 101);
        return lock(at(c.x), at(c.z + 101), 1.0f - west_east);
    }

    // The picture of a cliff hangs from its brink and stands on its foot. A lower wall
    // leaves rows out between the two, a taller one has rock no picture shows there.
    Stone stone_at(const Column& c, int y) const {
        const auto painted = [&](int row) {
            const std::size_t i = static_cast<std::size_t>(std::clamp<int>(row, c.brink, c.row)) * static_cast<std::size_t>(field_.w) * 8 + static_cast<std::size_t>(c.along);
            return Stone{field_.art[i], field_.art_out[i]};
        };
        // Beside a lower wall it shows further down than its own foot, where its picture ends.
        if (c.shown == 0 || ((y < c.foot || cut_side(c, y) < 0) && field_.wall_rows() > 0)) return grown(c, y);
        constexpr int kBrink = 16;      // px of the wall that hang from its brink at the most
        constexpr float kMeet = 8.0f;  // px over which one goes over into the other
        const int tall = c.crest - c.foot, rows = c.row - c.brink + 1;
        const int up = std::max(0, y - c.foot), down = std::max(0, c.crest - 1 - y), hung = c.hangs ? std::min(rows, tall) : std::min(kBrink, tall / 2);
        float seen = static_cast<float>(c.shown) / 255.0f;
        Stone stone;
        if (tall <= rows) {
            stone = tall == rows ? painted(c.row - up) : lock(painted(c.brink + down), painted(c.row - up), 0.5f - static_cast<float>(down - hung) / kMeet);
        } else {
            const int over = up - (rows - hung), under = down - hung;  // px past the one and before the other
            stone = over < under ? painted(c.row - up) : painted(c.brink + down);
            seen = std::min(seen, 0.5f - static_cast<float>(std::min(over, under)) / kMeet);
        }
        if (stone.paint == 0 && field_.wall_rows() > 0) return grown(c, y);
        if (seen >= 1.0f || field_.wall_rows() == 0) return stone;
        return seen <= 0.0f ? grown(c, y) : lock(stone, grown(c, y), seen);
    }

    bool solid(const Column& c, int y) const {
        if (y >= c.top) return false;
        if (c.deep <= 0.0f || y < std::max<int>(c.foot, 1) || (c.behind() && y == c.top - 1)) return true;
        const float up = (static_cast<float>(y - c.foot) + 0.5f) / static_cast<float>(std::max(1, c.crest - c.foot));
        const float thin = std::min(1.0f, c.deep / 8.0f);
        // Nothing lies back at its foot and its brink: there it meets the ground.
        const float inside = std::min({1.0f, (static_cast<float>(y - c.foot) + 0.5f) / kEdge, (static_cast<float>(c.crest - y) - 0.5f) / kEdge});
        const auto ledge = static_cast<std::size_t>((pos_mod(on_land(y), kLayer) * 256 / kLayer + c.phase) & 255);
        const float out = kLeast + (kMost - kLeast) * static_cast<float>(stone_at(c, y).out) / 255.0f;
        const float back = ledge_[ledge] - out;
        return c.in >= c.deep * up + (back > 0.0f ? back * std::max(0.0f, inside) : back) * thin;
    }
    // Up to where it is, whatever its art: at its foot that shows what it stands on.
    std::int16_t sure(const Column& c) const {
        if (c.deep <= 0.0f) return c.low;
        const float up = (c.in + kLeast - kLedge) / c.deep;
        const auto y = static_cast<int>(static_cast<float>(c.foot) + up * static_cast<float>(c.crest - c.foot)) - 1;
        return static_cast<std::int16_t>(std::clamp<int>(y, std::max(0, std::min(c.foot, c.top) - 1), std::max(0, c.behind() ? c.top - 1 : c.top)));
    }

    // Whether a stone that stands out of a wall is not loose: there is a wall behind it.
    bool held(int px, int pz, int y) {
        constexpr int kReach = 4;  // px
        const auto in_wall = [&](const Column& c) {
            if (c.deep <= 0.0f || y < std::max<int>(c.foot, 1)) return y < c.top;
            return y < c.top && c.in * static_cast<float>(std::max(1, c.crest - c.foot)) >= c.deep * (static_cast<float>(y - c.foot) + 0.5f);
        };
        for (int step = 0; step <= kReach; ++step) {
            const Column* c = column(px, pz);
            if (in_wall(*c)) return true;
            float most = c->in;
            int nx = px, nz = pz;
            for (int d = 0; d < 9; ++d) {
                const Column* n = column(px + d % 3 - 1, pz + d / 3 - 1);
                if (!n || n->top < 0) continue;
                const float in = n->deep > 0.0f ? n->in : n->top > y ? 1e3f : -1.0f;
                if (in <= most) continue;
                most = in;
                nx = px + d % 3 - 1;
                nz = pz + d / 3 - 1;
            }
            if (nx == px && nz == pz) return false;
            px = nx;
            pz = nz;
        }
        return false;
    }

    std::uint8_t palette_entry(std::uint8_t paint) const {
        return paint == 0 ? std::uint8_t{0} : static_cast<std::uint8_t>(std::min(254, first_paint_ + paint - 1));
    }

    void fill(int px, int pz) {
        const Column& c = *column(px, pz);
        if (c.top <= 0) return;
        const WallProfile& kit = profiles_[static_cast<std::size_t>(c.kit)].walls.front();
        const int along = pos_mod((field_.land_x + wg_.min_gx + field_.land_z + wg_.min_gz) * 8 + px + pz, kit.sx);
        const int vx = px + kPad, vz = pz + kPad;
        int by = -1, bi = -1;
        // Under what shows, the rock is solid as far down as its neighbours show.
        const int inner = lowest(px, pz, [](const Column& n) { return n.seen; });
        for (int y = std::max(0, inner); y < c.seen; ++y) grid_->set_col(vx, y, vz, kInterior, 0, by, bi);
        // The edges of the ground and of these voxels have corners in different places, and
        // hairlines open between them: under the ground lies a voxel more, out of sight.
        const bool hairline = c.ground && c.seen >= c.top && c.top >= 2;
        const int from = std::max<int>(0, hairline ? c.top - 2 : std::min<int>(c.seen, c.top - 1)), to = hairline ? c.top - 1 : c.top;
        for (int y = from; y < to; ++y) {
            if (c.hollow(y)) continue;
            if (y < c.floor && c.floor_paint != 0) {
                grid_->set_col(vx, y, vz, c.floor_paint, c.fade, by, bi);
                continue;
            }
            if (!solid(c, y) || (c.deep > 0.0f && !held(px, pz, y))) continue;
            std::uint8_t colour = c.paint;
            if (c.deep > 0.0f) {
                if (y != c.top - 1 || !c.behind() || colour == 0) colour = palette_entry(stone_at(c, y).paint);
            } else if (field_.wall_rows() > 0 && cut_side(c, y) != 0) {
                colour = palette_entry(grown(c, y).paint);
            } else if (const int down = c.top - 1 - y; down > 0 && colour != 0) {
                // Down a side of a height field the rows drawn south of it go on, a row
                // every two voxels: one pixel for all of it would be a streak.
                const int rows = (down + 1) / 2 % 7;
                for (const Column* other : {column(px, pz + rows), column(px, pz - rows)}) {
                    if (!other || other->paint == 0) continue;
                    colour = other->paint;
                    break;
                }
            }
            if (vaulted_) {
                if (const std::uint8_t inside = inside_vault(px, pz, y); inside != 0) colour = inside;
            }
            if (colour == 0) {
                const int row = kit.sz == 64 ? 16 + (y & 31) : pos_mod(y, kit.sz);
                colour = kit.col0[static_cast<std::size_t>(row * kit.sx + along)];
            }
            grid_->set_col(vx, y, vz, colour, c.fade, by, bi);
        }
    }

    const CliffField& field_;
    const std::vector<KitProfiles>& profiles_;
    const WorkGrid& wg_;
    const int first_paint_;
    SparseVoxels* grid_;
    const int w_, h_;
    std::vector<Column> columns_;
    std::array<float, 256> ledge_{};
    bool vaulted_ = false;  // a hole is near
};

struct MeshFaceDir {
    int axis, sign, u_axis, v_axis;
    float shade;
    bool flip_winding;
};

constexpr MeshFaceDir kMeshFaceDirs[6] = {
    {1, +1, 0, 2, 1.00f, true},
    {1, -1, 0, 2, 0.70f, false},
    {0, -1, 2, 1, 1.00f, false},
    {0, +1, 2, 1, 1.00f, true},
    {2, +1, 0, 1, 1.00f, false},
    {2, -1, 0, 1, 1.00f, true},
};

struct MeshThreadChunk {
    std::vector<std::vector<Vertex>> per_fade;
    Vec3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
    bool any_vert = false;
};

void collect_brick_slices(const CliffField& field, const SparseVoxels& grid,
                          const SparseVoxels::ActiveBrick& ab, int min_gx, int min_gz,
                          std::uint32_t slices[6][8][64], std::uint8_t slice_mask[6]) {
    const Brick& br = grid.brick(ab.bi);
    const int base_v[3] = {ab.bx * 8, ab.by * 8, ab.bz * 8};
    const Brick* nb[3][3][3];
    for (int dz = -1; dz <= 1; ++dz) {
        for (int dy = -1; dy <= 1; ++dy) {
            for (int dx = -1; dx <= 1; ++dx) {
                nb[dz + 1][dy + 1][dx + 1] = grid.brick_ptr(ab.bx + dx, ab.by + dy, ab.bz + dz);
            }
        }
    }
    auto local_solid = [&](int lx, int ly, int lz) -> bool {
        const int ox = lx + 8, oy = ly + 8, oz = lz + 8;
        const Brick* b = nb[oz >> 3][oy >> 3][ox >> 3];
        return b != nullptr && b->vox[((oy & 7) << 6) | ((oz & 7) << 3) | (ox & 7)] != 0;
    };
    int brick_col_top[8][8];
    for (int lz = 0; lz < 8; ++lz) {
        const int vz_w = base_v[2] + lz - kPad;
        const int tz_div = floor_div8(vz_w);
        const int tgz = tz_div + min_gz;
        const int pl_z = vz_w - tz_div * 8;
        for (int lx = 0; lx < 8; ++lx) {
            const int vx_w = base_v[0] + lx - kPad;
            const int tx_div = floor_div8(vx_w);
            const int tgx = tx_div + min_gx;
            const int pl_x = vx_w - tx_div * 8;
            const CliffColumn* col = field_col(field, tgx, tgz);
            int ct = col && col->slope < 0 ? col->top : -1;
            if (col && col->rim_mask != ~0ull && col->rim_lo >= 0 &&
                ((col->rim_mask >> (pl_z * 8 + pl_x)) & 1ull) == 0) {
                ct = col->rim_lo;
            }
            brick_col_top[lz][lx] = ct;
        }
    }
    auto ao4 = [](int s1, int s2, int corner) -> int {
        return (s1 && s2) ? 3 : (s1 + s2 + corner);
    };
    auto emit_face = [&](int di, int s, int u, int v, std::uint8_t col, int lnx, int lny, int lnz) {
        const MeshFaceDir& d = kMeshFaceDirs[di];
        int du[3] = {0, 0, 0};
        du[d.u_axis] = 1;
        int dv[3] = {0, 0, 0};
        dv[d.v_axis] = 1;
        auto occ = [&](int su, int sv) {
            return local_solid(lnx + su * du[0] + sv * dv[0], lny + su * du[1] + sv * dv[1],
                               lnz + su * du[2] + sv * dv[2])
                       ? 1
                       : 0;
        };
        const int a00 = ao4(occ(-1, 0), occ(0, -1), occ(-1, -1));
        const int a10 = ao4(occ(+1, 0), occ(0, -1), occ(+1, -1));
        const int a11 = ao4(occ(+1, 0), occ(0, +1), occ(+1, +1));
        const int a01 = ao4(occ(-1, 0), occ(0, +1), occ(-1, +1));
        const std::uint8_t bit = static_cast<std::uint8_t>(1u << s);
        if ((slice_mask[di] & bit) == 0) {
            std::memset(slices[di][s], 0, sizeof(slices[di][s]));
            slice_mask[di] |= bit;
        }
        slices[di][s][v * 8 + u] =
            static_cast<std::uint32_t>(col) | (static_cast<std::uint32_t>(a00) << 8) |
            (static_cast<std::uint32_t>(a10) << 10) | (static_cast<std::uint32_t>(a11) << 12) |
            (static_cast<std::uint32_t>(a01) << 14);
    };
    for (int ly = 0; ly < 8; ++ly) {
        const int wy = base_v[1] + ly;
        const int y_off = ly << 6;
        for (int lz = 0; lz < 8; ++lz) {
            const int yz_off = y_off | (lz << 3);
            for (int lx = 0; lx < 8; ++lx) {
                const int idx = yz_off | lx;
                const std::uint8_t col = br.vox[idx];
                if (!col || col == kInterior) continue;
                const bool s_py = (ly < 7) ? (br.vox[idx + 64] != 0) : local_solid(lx, 8, lz);
                if (!s_py) {
                    const int ct = brick_col_top[lz][lx];
                    if (!(ct >= 0 && wy + 1 == ct * 8)) emit_face(0, ly, lx, lz, col, lx, ly + 1, lz);
                }
                const bool s_ny = (ly > 0) ? (br.vox[idx - 64] != 0) : local_solid(lx, -1, lz);
                if (!s_ny && wy > 0) {
                    const int ct = brick_col_top[lz][lx];
                    if (!(ct >= 0 && wy == ct * 8)) emit_face(1, ly, lx, lz, col, lx, ly - 1, lz);
                }
                const bool s_nx = (lx > 0) ? (br.vox[idx - 1] != 0) : local_solid(-1, ly, lz);
                if (!s_nx) emit_face(2, lx, lz, ly, col, lx - 1, ly, lz);
                const bool s_px = (lx < 7) ? (br.vox[idx + 1] != 0) : local_solid(8, ly, lz);
                if (!s_px) emit_face(3, lx, lz, ly, col, lx + 1, ly, lz);
                const bool s_pz = (lz < 7) ? (br.vox[idx + 8] != 0) : local_solid(lx, ly, 8);
                if (!s_pz) emit_face(4, lz, lx, ly, col, lx, ly, lz + 1);
                const bool s_nz = (lz > 0) ? (br.vox[idx - 8] != 0) : local_solid(lx, ly, -1);
                if (!s_nz) emit_face(5, lz, lx, ly, col, lx, ly, lz - 1);
            }
        }
    }
}

void emit_brick_slices(const CliffField& field, const int base_v[3], float origin_vx, float origin_vz,
                       std::uint32_t slices[6][8][64], const std::uint8_t slice_mask[6],
                       std::vector<Vertex>& verts, Vec3& lo, Vec3& hi, bool& any_vert) {
    constexpr float kAoStep = 0.065f;
    auto grow = [&](float x, float y, float z) {
        if (!any_vert) {
            lo = hi = Vec3{x, y, z};
            any_vert = true;
        } else {
            lo.x = std::min(lo.x, x); lo.y = std::min(lo.y, y); lo.z = std::min(lo.z, z);
            hi.x = std::max(hi.x, x); hi.y = std::max(hi.y, y); hi.z = std::max(hi.z, z);
        }
    };
    for (int di = 0; di < 6; ++di) {
        const std::uint8_t mask = slice_mask[di];
        if (!mask) continue;
        const MeshFaceDir& d = kMeshFaceDirs[di];
        for (int s = 0; s < 8; ++s) {
            if ((mask & (1u << s)) == 0) continue;
            std::uint32_t* slice = slices[di][s];
            const float face_s = static_cast<float>(base_v[d.axis] + s + (d.sign > 0 ? 1 : 0));
            for (int v = 0; v < 8; ++v) {
                for (int u = 0; u < 8;) {
                    const std::uint32_t key = slice[v * 8 + u];
                    if (!key) {
                        ++u;
                        continue;
                    }
                    const int a00 = (key >> 8) & 3, a10 = (key >> 10) & 3;
                    const int a11 = (key >> 12) & 3, a01 = (key >> 14) & 3;
                    const bool merge_u = (a00 == a10 && a01 == a11);
                    const bool merge_v = (a00 == a01 && a10 == a11);
                    int w_run = 1;
                    if (merge_u) {
                        while (u + w_run < 8 && slice[v * 8 + u + w_run] == key) ++w_run;
                    }
                    int h_run = 1;
                    if (merge_v) {
                        while (v + h_run < 8) {
                            bool ok = true;
                            for (int k = 0; k < w_run; ++k) {
                                if (slice[(v + h_run) * 8 + u + k] != key) {
                                    ok = false;
                                    break;
                                }
                            }
                            if (!ok) break;
                            ++h_run;
                        }
                    }
                    for (int dv_i = 0; dv_i < h_run; ++dv_i) {
                        for (int du_i = 0; du_i < w_run; ++du_i) slice[(v + dv_i) * 8 + u + du_i] = 0;
                    }
                    const std::uint8_t col = static_cast<std::uint8_t>(key & 0xFFu);
                    const float tex_u = (static_cast<float>(col) + 0.5f) / 256.0f;
                    const float sh[4] = {
                        d.shade * (1.0f - kAoStep * a00), d.shade * (1.0f - kAoStep * a10),
                        d.shade * (1.0f - kAoStep * a11), d.shade * (1.0f - kAoStep * a01),
                    };
                    const float cu[4] = {
                        static_cast<float>(base_v[d.u_axis] + u),
                        static_cast<float>(base_v[d.u_axis] + u + w_run),
                        static_cast<float>(base_v[d.u_axis] + u + w_run),
                        static_cast<float>(base_v[d.u_axis] + u),
                    };
                    const float cv[4] = {
                        static_cast<float>(base_v[d.v_axis] + v),
                        static_cast<float>(base_v[d.v_axis] + v),
                        static_cast<float>(base_v[d.v_axis] + v + h_run),
                        static_cast<float>(base_v[d.v_axis] + v + h_run),
                    };
                    Vertex q[4];
                    for (int k = 0; k < 4; ++k) {
                        float pc[3];
                        pc[d.axis] = face_s;
                        pc[d.u_axis] = cu[k];
                        pc[d.v_axis] = cv[k];
                        const float wx = pc[0] + origin_vx;
                        const float wy = pc[1] + field.base_y;
                        const float wz = pc[2] + origin_vz;
                        grow(wx, wy, wz);
                        q[k] = Vertex{wx, wy, wz, tex_u, 0.25f, field.hollow ? sh[k] * cave_light(wy, static_cast<float>(field.chasm)) : sh[k]};
                    }
                    push_quad(verts, q[0], q[1], q[2], q[3], a00 + a11 > a10 + a01, d.flip_winding);
                    u += w_run;
                }
            }
        }
    }
}

void merge_mesh_chunks(std::vector<MeshThreadChunk>& chunks, int max_fade, CliffBuildOutput* out) {
    Vec3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
    bool any_vert = false;
    for (const MeshThreadChunk& ch : chunks) {
        if (!ch.any_vert) continue;
        if (!any_vert) {
            lo = ch.lo; hi = ch.hi; any_vert = true;
        } else {
            lo.x = std::min(lo.x, ch.lo.x); lo.y = std::min(lo.y, ch.lo.y); lo.z = std::min(lo.z, ch.lo.z);
            hi.x = std::max(hi.x, ch.hi.x); hi.y = std::max(hi.y, ch.hi.y); hi.z = std::max(hi.z, ch.hi.z);
        }
    }
    for (int f = 1; f <= max_fade; ++f) {
        std::size_t total = 0;
        for (const MeshThreadChunk& ch : chunks) total += ch.per_fade[static_cast<std::size_t>(f)].size();
        if (total == 0) continue;
        CliffBucket b;
        b.fade = static_cast<float>(f) / static_cast<float>(max_fade);
        if (chunks.size() == 1u) {
            b.vertices = std::move(chunks[0].per_fade[static_cast<std::size_t>(f)]);
        } else {
            b.vertices.reserve(total);
            for (const MeshThreadChunk& ch : chunks) {
                const auto& src = ch.per_fade[static_cast<std::size_t>(f)];
                b.vertices.insert(b.vertices.end(), src.begin(), src.end());
            }
        }
        out->buckets.push_back(std::move(b));
    }
    if (any_vert) {
        out->lo = lo;
        out->hi = hi;
        out->has_bounds = true;
    }
}

// Greedy-mesh active bricks inside [rx0..rx1) x [rz0..rz1) with corner AO.
void greedy_mesh_bricks(const CliffField& field, const SparseVoxels& grid,
                        int min_gx, int min_gz, int rx0, int rz0, int rx1, int rz1,
                        int by_count, CliffBuildOutput* out) {
    const int max_fade = std::max(1, field.frontier_max);
    const float origin_vx = static_cast<float>((field.x0 + min_gx) * 8 - kPad);
    const float origin_vz = static_cast<float>((field.z0 + min_gz) * 8 - kPad);
    (void)by_count;
    const auto& all_active = grid.active();
    std::vector<SparseVoxels::ActiveBrick> active;
    active.reserve(all_active.size());
    for (const auto& ab : all_active) {
        const int tgx = ab.bx - 1 + min_gx, tgz = ab.bz - 1 + min_gz;
        if (tgx >= rx0 && tgx < rx1 && tgz >= rz0 && tgz < rz1) active.push_back(ab);
    }
    const std::size_t n_active = active.size();

    auto mesh_range = [&](std::size_t b0, std::size_t b1, MeshThreadChunk* dst) {
        dst->per_fade.resize(static_cast<std::size_t>(max_fade + 1));
        dst->per_fade[static_cast<std::size_t>(max_fade)].reserve((b1 - b0) * 140);
        Vec3 lo{1e9f, 1e9f, 1e9f}, hi{-1e9f, -1e9f, -1e9f};
        bool any_vert = false;
        std::uint32_t slices[6][8][64];
        for (std::size_t ai = b0; ai < b1; ++ai) {
            const auto& ab = active[ai];
            const Brick& br = grid.brick(ab.bi);
            if (br.fade == 0) continue;
            const int fade_i = std::clamp<int>(br.fade, 1, max_fade);
            std::vector<Vertex>& verts = dst->per_fade[static_cast<std::size_t>(fade_i)];
            const int base_v[3] = {ab.bx * 8, ab.by * 8, ab.bz * 8};
            std::uint8_t slice_mask[6] = {0, 0, 0, 0, 0, 0};
            collect_brick_slices(field, grid, ab, min_gx, min_gz, slices, slice_mask);
            emit_brick_slices(field, base_v, origin_vx, origin_vz, slices, slice_mask,
                              verts, lo, hi, any_vert);
        }
        dst->lo = lo;
        dst->hi = hi;
        dst->any_vert = any_vert;
    };

    const unsigned hw = std::thread::hardware_concurrency();
    const unsigned n_threads = (n_active >= 128 && hw > 1) ? std::min<unsigned>(4u, hw) : 1u;
    std::vector<MeshThreadChunk> chunks(n_threads);
    if (n_threads == 1u) {
        mesh_range(0, n_active, &chunks[0]);
    } else {
        std::vector<std::thread> workers;
        workers.reserve(n_threads - 1u);
        for (unsigned t = 1u; t < n_threads; ++t) {
            const std::size_t b0 = (n_active * t) / n_threads;
            const std::size_t b1 = (n_active * (t + 1u)) / n_threads;
            workers.emplace_back(mesh_range, b0, b1, &chunks[t]);
        }
        mesh_range(0, n_active / n_threads, &chunks[0]);
        for (std::thread& th : workers) th.join();
    }
    merge_mesh_chunks(chunks, max_fade, out);
}

}  // namespace

std::uint64_t cliff_region_hash(const CliffField& field, const CliffRegion& region,
                                std::uint64_t kit_revision) {
    std::uint64_t h = 14695981039346656037ull;
    auto mix = [&](std::uint64_t v) {
        h ^= v;
        h *= 1099511628211ull;
    };
    auto mix_int = [&](int v) { mix(static_cast<std::uint64_t>(static_cast<std::uint32_t>(v))); };
    mix(kit_revision);
    mix_int(field.x0 + region.gx0);
    mix_int(field.z0 + region.gz0);
    for (const int at : {field.land_x, field.land_z, field.land_up}) mix_int(at);
    mix_int(region.gx1 - region.gx0);
    mix_int(region.gz1 - region.gz0);
    std::uint32_t by_bits = 0;
    std::memcpy(&by_bits, &field.base_y, sizeof(by_bits));
    mix(by_bits);
    mix_int(field.frontier_max);
    mix_int(field.hollow ? 1 : 0);
    mix_int(field.chasm);
    mix(field.art_hash);
    for (int gz = region.gz0 - 2; gz < region.gz1 + 2; ++gz) {
        for (int gx = region.gx0 - 2; gx < region.gx1 + 2; ++gx) {
            if (gx < 0 || gz < 0 || gx >= field.w || gz >= field.gh) {
                mix(0xFFFF'FFFF'FFFF'FFFFull);
                continue;
            }
            const CliffColumn& c = field.cols[static_cast<std::size_t>(gz * field.w + gx)];
            const std::uint64_t lo_pack =
                (static_cast<std::uint64_t>(static_cast<std::uint16_t>(c.side_lo[0]))) |
                (static_cast<std::uint64_t>(static_cast<std::uint16_t>(c.side_lo[1])) << 16) |
                (static_cast<std::uint64_t>(static_cast<std::uint16_t>(c.side_lo[2])) << 32) |
                (static_cast<std::uint64_t>(static_cast<std::uint16_t>(c.side_lo[3])) << 48);
            const std::uint64_t hi_pack =
                (static_cast<std::uint64_t>(static_cast<std::uint16_t>(c.top))) |
                (static_cast<std::uint64_t>(static_cast<std::uint16_t>(c.kit)) << 16) |
                (static_cast<std::uint64_t>(c.side_mask) << 32) |
                (static_cast<std::uint64_t>(c.fade_step) << 40) |
                (static_cast<std::uint64_t>(c.grass_cap ? 1u : 0u) << 48) |
                (static_cast<std::uint64_t>(c.keep_clear ? 1u : 0u) << 49) |
                (static_cast<std::uint64_t>(c.art_brow ? 1u : 0u) << 50) |
                (static_cast<std::uint64_t>(c.full_cap ? 1u : 0u) << 51) |
                (static_cast<std::uint64_t>(c.ramp ? 1u : 0u) << 52);
            mix(hi_pack);
            mix(c.side_mask != 0 ? lo_pack : 0u);
            mix(c.rim_mask);
            mix_int(c.rim_lo);
            mix(c.fringe);
            if (c.slope < 0) continue;
            // Its bytes, eight at a time; it holds no padding.
            const auto mix_bytes = [&](const auto& tile) {
                using Tile = std::remove_cvref_t<decltype(tile)>;
                static_assert(std::has_unique_object_representations_v<Tile>);
                std::array<std::uint64_t, (sizeof(Tile) + 7) / 8> words{};
                std::memcpy(words.data(), &tile, sizeof(Tile));
                for (const std::uint64_t word : words) mix(word);
            };
            const RockSlopeTile& slope = field.slopes[static_cast<std::size_t>(c.slope)];
            mix_bytes(slope);
            if (slope.vault != 0) mix_bytes(field.vaults[slope.vault - 1u]);
        }
    }
    return h;
}

bool build_cliff_palette(const CliffField& field, const std::vector<CliffKit>& kits,
                         std::array<std::uint32_t, 256>* palette_out,
                         std::vector<std::uint8_t>* kit_offsets, int* first_paint) {
    bool any = false;
    for (const CliffColumn& c : field.cols) {
        if (c.kit < 0 || (c.side_mask == 0 && !c.full_cap && c.slope < 0)) continue;
        if (c.kit < static_cast<int>(kits.size()) && !kits[static_cast<std::size_t>(c.kit)].walls.empty() &&
            kits[static_cast<std::size_t>(c.kit)].walls[0]) {
            any = true;
            break;
        }
    }
    if (!any) return false;
    const int first = compute_kit_palette_layout(kits, field.paints, palette_out, kit_offsets);
    if (first_paint) *first_paint = first;
    return true;
}

void build_cliff_mesh(const CliffField& field, const std::vector<CliffKit>& kits,
                      CliffBuildOutput* out, std::uint64_t kit_revision,
                      const CliffRegion* region) {
    out->buckets.clear();
    out->has_palette = false;
    out->has_bounds = false;
    if (field.empty() || kits.empty()) return;

    const int w = field.w, gh = field.gh;
    int rx0 = 0, rz0 = 0, rx1 = w, rz1 = gh;
    if (region) {
        rx0 = std::max(0, region->gx0);
        rz0 = std::max(0, region->gz0);
        rx1 = std::min(w, region->gx1);
        rz1 = std::min(gh, region->gz1);
    }
    if (rx0 >= rx1 || rz0 >= rz1) return;
    const int sx0 = std::max(0, rx0 - 1), sz0 = std::max(0, rz0 - 1);
    const int sx1 = std::min(w, rx1 + 1), sz1 = std::min(gh, rz1 + 1);
    const int cx0 = std::max(0, rx0 - 2), cz0 = std::max(0, rz0 - 2);
    const int cx1 = std::min(w, rx1 + 2), cz1 = std::min(gh, rz1 + 2);

    std::vector<std::uint8_t> kit_offsets;
    int first_paint = 1;
    if (!build_cliff_palette(field, kits, &out->palette, &kit_offsets, &first_paint)) return;
    out->has_palette = true;
    int max_top = 0;
    for (int gz = cz0; gz < cz1; ++gz) {
        for (int gx = cx0; gx < cx1; ++gx) {
            const CliffColumn& c = field.cols[static_cast<std::size_t>(gz * w + gx)];
            if (c.kit >= 0 && (c.side_mask != 0 || c.full_cap)) max_top = std::max<int>(max_top, c.top);
            if (c.slope < 0) continue;
            const RockSlopeTile& t = field.slopes[static_cast<std::size_t>(c.slope)];
            max_top = std::max(max_top, *std::max_element(t.top.begin(), t.top.end()) / 64 + 2);
            max_top = std::max(max_top, *std::max_element(t.crest.begin(), t.crest.end()) / 8 + 2);
            for (const auto& side : t.beside) max_top = std::max(max_top, *std::max_element(side.begin(), side.end()) / 64 + 1);
        }
    }
    if (max_top <= 0) return;

    const auto cached = cached_kit_profiles(kits, kit_offsets, kit_revision);
    const std::vector<KitProfiles>& profiles = *cached;
    const WorkGrid wg = collect_tile_work(field, sx0, sz0, sx1, sz1, cx0, cz0, cx1, cz1);
    if (wg.empty()) return;

    const auto t_start = std::chrono::steady_clock::now();
    const int bx_count = (wg.max_gx - wg.min_gx + 1) + 2;
    const int bz_count = (wg.max_gz - wg.min_gz + 1) + 2;
    const int by_count = max_top + 2;
    SparseVoxels grid(bx_count, by_count, bz_count);

    sculpt_cliff_voxels(field, profiles, wg, by_count, &grid);
    SlopeStamper(field, profiles, wg, first_paint, &grid).stamp();
    const auto t_stamped = std::chrono::steady_clock::now();
    greedy_mesh_bricks(field, grid, wg.min_gx, wg.min_gz, rx0, rz0, rx1, rz1, by_count, out);

    if (env::profile()) {
        const auto t_end = std::chrono::steady_clock::now();
        auto ms = [](auto a, auto b) { return std::chrono::duration<double, std::milli>(b - a).count(); };
        std::size_t total_verts = 0;
        for (const CliffBucket& b : out->buckets) total_verts += b.vertices.size();
        std::fprintf(stderr, "[profile] cliff_mesh stamp %.2f ms, mesh %.2f ms (%zu bricks, %zu verts, box %dx%dx%d)\n",
                     ms(t_start, t_stamped), ms(t_stamped, t_end), grid.active().size(), total_verts,
                     bx_count, by_count, bz_count);
    }
}

}  // namespace log2v
