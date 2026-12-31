// Smooth curved 3D dome wall fitted from the map's wall-foot and rim cells.
#include "voxel/DomeMesh.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <vector>

#include "core/Env.h"

namespace log2v {
namespace {

constexpr float kPi = 3.14159265358979323846f;
constexpr float kCell = 8.0f;
constexpr float kFaceOut = 4.0f;  // px the ring's inner face stands out from the floor's edge, clear of the trees there

std::uint32_t pack_rgba(int r, int g, int b) {
    const auto cr = static_cast<std::uint32_t>(std::clamp(r, 0, 255));
    const auto cg = static_cast<std::uint32_t>(std::clamp(g, 0, 255));
    const auto cb = static_cast<std::uint32_t>(std::clamp(b, 0, 255));
    return cr | (cg << 8) | (cb << 16) | (0xFFu << 24);
}

std::uint32_t scale_rgb(const std::uint8_t rgb[3], float mul, int add = 0) {
    return pack_rgba(static_cast<int>(std::lround(static_cast<float>(rgb[0]) * mul)) + add,
                     static_cast<int>(std::lround(static_cast<float>(rgb[1]) * mul)) + add,
                     static_cast<int>(std::lround(static_cast<float>(rgb[2]) * mul)) + add);
}

float pal_u(int idx) { return (static_cast<float>(idx) + 0.5f) / 256.0f; }

void push_quad(std::vector<Vertex>& out, const Vec3& a, const Vec3& b, const Vec3& c,
               const Vec3& d, int pal_idx, float shade) {
    const float u = pal_u(pal_idx);
    constexpr float v = 0.25f;
    const Vertex va{a.x, a.y, a.z, u, v, shade};
    const Vertex vb{b.x, b.y, b.z, u, v, shade};
    const Vertex vc{c.x, c.y, c.z, u, v, shade};
    const Vertex vd{d.x, d.y, d.z, u, v, shade};
    out.push_back(va);
    out.push_back(vb);
    out.push_back(vc);
    out.push_back(va);
    out.push_back(vc);
    out.push_back(vd);
}

float quad_shade(const Vec3& a, const Vec3& b, const Vec3& c, float base_ao = 1.0f) {
    const Vec3 n2 = cross(b - a, c - a);
    const float len = std::sqrt(dot(n2, n2));
    if (len < 1e-5f) return base_ao;
    const Vec3 n = n2 * (1.0f / len);
    const Vec3 sun = normalize(Vec3{-0.45f, 0.82f, -0.28f});
    const float ndotl = dot(n, sun);
    // Smooth warm-lit dome shading keeping the GBA's vivid purple saturation.
    const float s = 0.84f + 0.22f * std::max(0.0f, ndotl) + 0.06f * ndotl +
                    0.05f * std::max(0.0f, n.y);
    return std::clamp(s * base_ao, 0.54f, 1.08f);
}

bool tile_has_color(const std::vector<std::uint8_t>& sig_pixels, int tile,
                    const std::uint8_t rgb[3], int tol, int min_px) {
    const std::size_t off = static_cast<std::size_t>(tile) * 256u;
    if (off + 256u > sig_pixels.size()) return false;
    int hits = 0;
    for (int p = 0; p < 64; ++p) {
        const std::uint8_t* px = &sig_pixels[off + static_cast<std::size_t>(p) * 4u];
        if (px[3] == 0) continue;
        const int dr = std::abs(static_cast<int>(px[0]) - static_cast<int>(rgb[0]));
        const int dg = std::abs(static_cast<int>(px[1]) - static_cast<int>(rgb[1]));
        const int db = std::abs(static_cast<int>(px[2]) - static_cast<int>(rgb[2]));
        if (dr + dg + db <= tol) {
            if (++hits >= min_px) return true;
        }
    }
    return false;
}

struct DomeBuilder {
    struct FitPoint {
        float x, y, w;
    };

    static constexpr int kSegs = 256;
    static constexpr int kRings = 10;
    static constexpr float kMaxInset = 15.0f;   // inward dome curvature at top rim (px)
    static constexpr float kWallThick = 11.0f;  // radial thickness of the curb (px)
    static constexpr float kRimHeight = 7.0f;   // golden-tan rim lip height (px)
    static constexpr float kStub = 6.0f;        // curb height the near side keeps (px)
    static constexpr int kTaperSegs = 12;       // wall end slopes down to the curb over ~0.3 rad

    const WorldMap& world_;
    HeightModel& heights_;
    const AssetPack& pack_;
    const std::vector<std::uint64_t>& tile_sigs_;
    const std::vector<std::uint8_t>& sig_pixels_;
    const GroundPattern* biome_pattern_;
    int rx_, ry_;
    DomeBuildOutput* out_;
    std::vector<std::uint16_t>* ground_replace_;
    std::vector<std::uint8_t>* hide_layers_;
    std::vector<std::uint16_t>* read_tiles_;

    int w_ = 0, h_ = 0, x0_ = 0, y0_ = 0, ground_ = 0;
    const DomeOverride* active_ = nullptr;
    std::array<std::uint8_t, 1024> is_wall_tile_{};
    std::array<std::uint8_t, 1024> is_dome_art_{};
    std::vector<std::uint8_t> wall_mask_;
    int in_x0_ = 0, in_x1_ = -1, in_y0_ = 0, in_y1_ = -1;
    int floor_lift_ = 0;
    float cx_init_ = 0.0f, rx_outer_ = 0.0f;
    std::vector<FitPoint> fit_pts_;
    std::vector<int> wall_heights_;
    float min_foot_z_ = 1e9f, max_south_z_ = -1e9f;
    std::vector<int> col_wall_top_, col_wall_bot_;
    float cx_ = 0.0f, cz_ = 0.0f, rx_t_ = 0.0f, rz_t_ = 0.0f, dome_h_px_ = 0.0f;
    GroundPattern local_pat_;
    std::uint16_t void_tile_ = 0;
    std::array<bool, 1024> covers_floor_{};

    DomeBuilder(const WorldMap& world, HeightModel& heights, const AssetPack& pack,
                const std::vector<std::uint64_t>& tile_sigs,
                const std::vector<std::uint8_t>& sig_pixels,
                const GroundPattern* biome_pattern, int rx, int ry,
                DomeBuildOutput* out, std::vector<std::uint16_t>* ground_replace,
                std::vector<std::uint8_t>* hide_layers,
                std::vector<std::uint16_t>* read_tiles)
        : world_(world), heights_(heights), pack_(pack), tile_sigs_(tile_sigs),
          sig_pixels_(sig_pixels), biome_pattern_(biome_pattern), rx_(rx), ry_(ry),
          out_(out), ground_replace_(ground_replace), hide_layers_(hide_layers),
          read_tiles_(read_tiles), w_(heights.width()), h_(heights.height()),
          x0_(heights.x0()), y0_(heights.y0()), ground_(world.ground_layer()) {}

    bool find_active_dome() {
        wall_mask_.assign(static_cast<std::size_t>(w_ * h_), 0);
        for (const DomeOverride& ov : pack_.domes()) {
            if (ov.wall_tiles.empty()) continue;
            is_wall_tile_.fill(0);
            bool any_in_vram = false;
            for (int t = 0; t < 1024; ++t) {
                if (std::binary_search(ov.wall_tiles.begin(), ov.wall_tiles.end(), tile_sigs_[t])) {
                    is_wall_tile_[static_cast<std::size_t>(t)] = 1;
                    any_in_vram = true;
                }
            }
            if (!any_in_vram) continue;

            wall_mask_.assign(static_cast<std::size_t>(w_ * h_), 0);
            int wall_count = 0;
            for (int y = 0; y < h_; ++y) {
                for (int x = 0; x < w_; ++x) {
                    const WorldCell* wc = world_.cell(x0_ + x, y0_ + y);
                    if (!wc) continue;
                    for (int bg = 0; bg < 4; ++bg) {
                        if (!world_.world_layer(bg) || world_.light_layer(bg)) continue;
                        const std::uint16_t e = wc->entry[bg];
                        if (e && is_wall_tile_[e & 0x3FFu]) {
                            wall_mask_[static_cast<std::size_t>(y * w_ + x)] = 1;
                            ++wall_count;
                            if (read_tiles_) read_tiles_->push_back(static_cast<std::uint16_t>(e & 0x3FFu));
                            break;
                        }
                    }
                }
            }
            if (wall_count >= 24) {
                active_ = &ov;
                break;
            }
        }
        if (!active_) return false;

        is_dome_art_ = is_wall_tile_;
        if (sig_pixels_.size() >= 1024u * 256u) {
            for (int t = 0; t < 1024; ++t) {
                if (is_dome_art_[static_cast<std::size_t>(t)]) continue;
                if (tile_has_color(sig_pixels_, t, active_->wall_rgb, 48, 3) ||
                    tile_has_color(sig_pixels_, t, active_->rim_rgb, 42, 4)) {
                    is_dome_art_[static_cast<std::size_t>(t)] = 1;
                }
            }
        }

        in_x0_ = w_;
        in_x1_ = -1;
        in_y0_ = h_;
        in_y1_ = -1;
        std::map<int, int> floor_lift_counts;
        for (int y = 0; y < h_; ++y) {
            for (int x = 0; x < w_; ++x) {
                const ArtCell& ac = heights_.at(x0_ + x, y0_ + y);
                if (ac.kind == ArtCell::Unknown || ac.outside) continue;
                in_x0_ = std::min(in_x0_, x);
                in_x1_ = std::max(in_x1_, x);
                in_y0_ = std::min(in_y0_, y);
                in_y1_ = std::max(in_y1_, y);
                if (world_.walk(x0_ + x, y0_ + y) == Walk::Open && ac.kind == ArtCell::Ground) {
                    ++floor_lift_counts[ac.lift];
                }
            }
        }
        if (in_x1_ - in_x0_ < 16 || in_y1_ - in_y0_ < 16) return false;
        int best_fl = 0;
        for (const auto& [lvl, cnt] : floor_lift_counts) {
            if (cnt > best_fl) {
                best_fl = cnt;
                floor_lift_ = lvl;
            }
        }
        cx_init_ = static_cast<float>(x0_) + static_cast<float>(in_x0_ + in_x1_ + 1) * 0.5f;
        rx_outer_ = static_cast<float>(in_x1_ - in_x0_ + 1) * 0.5f;
        return true;
    }

    bool collect_fit_points() {
        std::vector<int> wall_rim_ys;
        col_wall_top_.assign(static_cast<std::size_t>(w_), -1);
        col_wall_bot_.assign(static_cast<std::size_t>(w_), -1);

        for (int x = in_x0_; x <= in_x1_; ++x) {
            const float wx_c = static_cast<float>(x0_ + x) + 0.5f;
            int w_top = -1, w_bot = -1;
            for (int y = in_y0_; y <= in_y1_; ++y) {
                if (wall_mask_[static_cast<std::size_t>(y * w_ + x)]) {
                    if (w_top < 0) w_top = y;
                    w_bot = y;
                }
            }
            if (w_top < 0) continue;
            int foot_y = w_bot;
            while (foot_y + 1 <= in_y1_ && world_.walk(x0_ + x, y0_ + foot_y + 1) == Walk::Blocked &&
                   !heights_.at(x0_ + x, y0_ + foot_y + 1).outside) {
                const WorldCell* nc = world_.cell(x0_ + x, y0_ + foot_y + 1);
                bool has_art = false;
                for (int bg = 0; nc && bg < 4; ++bg) {
                    if (!world_.world_layer(bg) || world_.light_layer(bg)) continue;
                    if (nc->entry[bg] && is_dome_art_[nc->entry[bg] & 0x3FFu]) {
                        has_art = true;
                        break;
                    }
                }
                if (!has_art) break;
                ++foot_y;
            }
            int rim_y = w_top;
            while (rim_y > in_y0_ && !heights_.at(x0_ + x, y0_ + rim_y - 1).outside) --rim_y;
            col_wall_top_[static_cast<std::size_t>(x)] = rim_y;
            col_wall_bot_[static_cast<std::size_t>(x)] = foot_y;
            wall_rim_ys.push_back(rim_y);

            const float rel_x = std::abs(wx_c - cx_init_) / std::max(1.0f, rx_outer_);
            if (rel_x <= 0.90f) {
                const float zf = static_cast<float>(y0_ + foot_y) + 1.0f;
                fit_pts_.push_back({wx_c, zf, 2.0f});
                min_foot_z_ = std::min(min_foot_z_, zf);
            }
            if (rel_x <= 0.65f) wall_heights_.push_back(foot_y - rim_y + 1);
        }
        if (wall_rim_ys.size() < 12u) return false;
        std::sort(wall_rim_ys.begin(), wall_rim_ys.end());
        const int rim_p10 = wall_rim_ys[wall_rim_ys.size() / 10u];
        const int rim_p90 = wall_rim_ys[(wall_rim_ys.size() * 9u) / 10u];
        if (rim_p90 - rim_p10 < 4) return false;

        auto known_outside = [&](int x, int y) {
            if (x < 0 || y < 0 || x >= w_ || y >= h_) return false;
            const ArtCell& ac = heights_.at(x0_ + x, y0_ + y);
            return ac.kind != ArtCell::Unknown && ac.outside;
        };
        for (int y = in_y0_; y <= in_y1_; ++y) {
            for (int x = in_x0_; x <= in_x1_; ++x) {
                const ArtCell& ac = heights_.at(x0_ + x, y0_ + y);
                if (ac.kind == ArtCell::Unknown || ac.outside ||
                    wall_mask_[static_cast<std::size_t>(y * w_ + x)]) {
                    continue;
                }
                const int ct = col_wall_top_[static_cast<std::size_t>(x)];
                if (ct >= 0 && y >= ct - 1 && y <= col_wall_bot_[static_cast<std::size_t>(x)] + 1) continue;
                const float wx_c = static_cast<float>(x0_ + x) + 0.5f;
                const float wz_c = static_cast<float>(y0_ + y) + 0.5f;
                if (known_outside(x, y + 1)) {
                    fit_pts_.push_back({wx_c, wz_c - 1.0f, 1.0f});
                    max_south_z_ = std::max(max_south_z_, wz_c - 1.0f);
                }
                if (known_outside(x + 1, y)) fit_pts_.push_back({wx_c - 1.0f, wz_c, 0.5f});
                if (known_outside(x - 1, y)) fit_pts_.push_back({wx_c + 1.0f, wz_c, 0.5f});
            }
        }
        return fit_pts_.size() >= 24u && !wall_heights_.empty() && min_foot_z_ < max_south_z_;
    }

    bool fit_floor_ellipse() {
        std::sort(wall_heights_.begin(), wall_heights_.end());
        const float wall_h_tiles = static_cast<float>(wall_heights_[wall_heights_.size() / 2]);
        dome_h_px_ = std::clamp(wall_h_tiles * kCell, 56.0f, 112.0f);

        cx_ = cx_init_;
        rx_t_ = std::max(10.0f, rx_outer_ - 1.5f);
        cz_ = 0.5f * (min_foot_z_ + max_south_z_);
        rz_t_ = std::max(10.0f, 0.5f * (max_south_z_ - min_foot_z_));

        auto residual = [](const FitPoint& p, float tcx, float tcz, float trx, float trz) {
            const float dx = (p.x - tcx) / trx;
            const float dy = (p.y - tcz) / trz;
            return std::abs(std::hypot(dx, dy) - 1.0f) * 0.5f * (trx + trz);
        };
        auto loss = [&](float tcx, float tcz, float trx, float trz) -> float {
            float sum = 0.0f;
            for (const FitPoint& p : fit_pts_) {
                const float e = residual(p, tcx, tcz, trx, trz);
                sum += p.w * (e < 1.5f ? e * e : (3.0f * e - 2.25f));
            }
            return sum;
        };
        auto fit = [&]() {
            float edge[4] = {cx_ - rx_t_, cx_ + rx_t_, cz_ - rz_t_, cz_ + rz_t_};
            auto edge_loss = [&]() {
                const float trx = 0.5f * (edge[1] - edge[0]);
                const float trz = 0.5f * (edge[3] - edge[2]);
                if (trx < 10.0f || trz < 10.0f) return 1e30f;
                return loss(0.5f * (edge[0] + edge[1]), 0.5f * (edge[2] + edge[3]), trx, trz);
            };
            float best_l = edge_loss();
            float step = 2.0f;
            for (int stage = 0; stage < 6; ++stage, step *= 0.5f) {
                bool improved = true;
                for (int iter = 0; iter < 8 && improved; ++iter) {
                    improved = false;
                    for (float& e : edge) {
                        const float orig = e;
                        for (const float dir : {-1.0f, 1.0f}) {
                            e = orig + dir * step;
                            const float l = edge_loss();
                            if (l < best_l) {
                                best_l = l;
                                improved = true;
                                break;
                            }
                            e = orig;
                        }
                    }
                }
            }
            cx_ = 0.5f * (edge[0] + edge[1]);
            cz_ = 0.5f * (edge[2] + edge[3]);
            rx_t_ = 0.5f * (edge[1] - edge[0]);
            rz_t_ = 0.5f * (edge[3] - edge[2]);
        };
        fit();
        const std::size_t n_before = fit_pts_.size();
        fit_pts_.erase(
            std::remove_if(fit_pts_.begin(), fit_pts_.end(),
                           [&](const FitPoint& p) { return residual(p, cx_, cz_, rx_t_, rz_t_) > 2.5f; }),
            fit_pts_.end());
        if (fit_pts_.size() < 24u || fit_pts_.size() * 100u < n_before * 80u) return false;
        if (fit_pts_.size() != n_before) fit();
        if (env::debug_heights()) {
            std::fprintf(stderr, "dome: c=(%.1f,%.1f) r=(%.1f,%.1f) h=%.0f pts=%zu/%zu\n", cx_, cz_,
                         rx_t_, rz_t_, dome_h_px_, fit_pts_.size(), n_before);
        }
        return true;
    }

    const GroundPattern* prepare_ground_and_void_tiles() {
        if (!biome_pattern_ || !biome_pattern_->valid()) {
            std::vector<GroundPatternSample> samples;
            samples.reserve(2048);
            for (int y = in_y0_; y <= in_y1_; ++y) {
                for (int x = in_x0_; x <= in_x1_; ++x) {
                    const ArtCell& ac = heights_.at(x0_ + x, y0_ + y);
                    if (ac.kind != ArtCell::Ground || ac.outside || ac.lift != floor_lift_ ||
                        ac.prop >= 0 || ac.tree >= 0) {
                        continue;
                    }
                    if (world_.walk(x0_ + x, y0_ + y) != Walk::Open) continue;
                    const WorldCell* wc = world_.cell(x0_ + x, y0_ + y);
                    if (!wc || !wc->entry[ground_] || is_dome_art_[wc->entry[ground_] & 0x3FFu]) continue;
                    bool has_wall = false;
                    for (int bg = 0; bg < 4; ++bg) {
                        if (bg != ground_ && world_.world_layer(bg) && !world_.light_layer(bg) && wc->entry[bg]) {
                            has_wall = true;
                            break;
                        }
                    }
                    if (!has_wall) samples.push_back({x0_ + x, y0_ + y, wc->entry[ground_], -1});
                }
            }
            if (!samples.empty()) local_pat_.build(samples, world_.dominant_ground());
        }
        for (int y = 0; y < h_ && !void_tile_; ++y) {
            for (int x = 0; x < w_ && !void_tile_; ++x) {
                const ArtCell& ac = heights_.at(x0_ + x, y0_ + y);
                if (!ac.outside) continue;
                const WorldCell* wc = world_.cell(x0_ + x, y0_ + y);
                if (!wc) continue;
                for (int bg = 0; bg < 4; ++bg) {
                    if (world_.world_layer(bg) && !world_.light_layer(bg) && wc->entry[bg]) {
                        void_tile_ = wc->entry[bg];
                        break;
                    }
                }
            }
        }
        if (void_tile_ && sig_pixels_.size() >= 1024u * 256u) {
            const std::uint8_t* dark = &sig_pixels_[static_cast<std::size_t>(void_tile_ & 0x3FFu) * 256u];
            for (std::size_t k = 0; k < covers_floor_.size(); ++k) {
                const std::uint8_t* px = &sig_pixels_[k * 256u];
                int same = 0;
                for (std::size_t i = 0; i < 64; ++i) {
                    same += px[i * 4 + 3] != 0 && std::equal(dark, dark + 3, px + i * 4);
                }
                covers_floor_[k] = same >= 8;
            }
        }
        return (biome_pattern_ && biome_pattern_->valid())
                   ? biome_pattern_
                   : (local_pat_.valid() ? &local_pat_ : nullptr);
    }

    void flatten_dome_footprint() {
        const GroundPattern* pat = prepare_ground_and_void_tiles();
        const auto within_ring = [&](int x, int y) {
            for (int c = 0; c < 4; ++c) {
                const float dx = (static_cast<float>(x0_ + x + (c & 1)) - cx_) / (rx_t_ + kFaceOut / kCell);
                const float dz = (static_cast<float>(y0_ + y + (c >> 1)) - cz_) / (rz_t_ + kFaceOut / kCell);
                if (std::hypot(dx, dz) < 1.0f) return true;
            }
            return false;
        };
        std::vector<std::uint8_t> flatten_mask(static_cast<std::size_t>(w_ * h_), 0);
        if (ground_replace_ && ground_replace_->empty()) {
            ground_replace_->assign(static_cast<std::size_t>(w_ * h_), 0);
        }
        if (hide_layers_ && hide_layers_->empty()) {
            hide_layers_->assign(static_cast<std::size_t>(w_ * h_), 0);
        }
        for (int y = 0; y < h_; ++y) {
            const float wy_c = static_cast<float>(y0_ + y) + 0.5f;
            for (int x = 0; x < w_; ++x) {
                const std::size_t idx = static_cast<std::size_t>(y * w_ + x);
                const ArtCell& ac = heights_.at(x0_ + x, y0_ + y);
                if (ac.kind == ArtCell::Unknown || ac.prop >= 0) continue;
                const WorldCell* wc = world_.cell(x0_ + x, y0_ + y);
                if (!wc) continue;
                const float wx_c = static_cast<float>(x0_ + x) + 0.5f;
                const float en = std::hypot((wx_c - cx_) / rx_t_, (wy_c - cz_) / rz_t_);

                bool has_dome_bg = wall_mask_[idx] != 0;
                std::uint8_t dome_bg_mask = 0;
                for (int bg = 0; bg < 4; ++bg) {
                    if (!world_.world_layer(bg) || world_.light_layer(bg)) continue;
                    const std::uint16_t e = wc->entry[bg];
                    if (!e || (!is_dome_art_[e & 0x3FFu] && !(bg != ground_ && en >= 0.9f && covers_floor_[e & 0x3FFu]))) {
                        continue;
                    }
                    if (bg == ground_) {
                        has_dome_bg = true;
                    } else {
                        if (ac.tree >= 0 && (ac.tree_layers & (1u << bg)) != 0) continue;
                        dome_bg_mask |= static_cast<std::uint8_t>(1u << bg);
                        has_dome_bg = true;
                    }
                }
                const bool in_col_wall =
                    col_wall_top_[static_cast<std::size_t>(x)] >= 0 &&
                    y >= col_wall_top_[static_cast<std::size_t>(x)] - 1 &&
                    y <= col_wall_bot_[static_cast<std::size_t>(x)] + 1;
                const bool is_stood_dome =
                    ac.stood && (wall_mask_[idx] != 0 || ((has_dome_bg || in_col_wall) && en >= 0.88f));
                const bool is_wall_zone = (has_dome_bg && en >= 0.92f) || is_stood_dome ||
                                          (in_col_wall && !ac.outside && en >= 0.96f);
                if (!is_wall_zone) continue;

                const int g_idx = (y0_ + y - ry_) * w_ + (x0_ + x - rx_);
                if (in_col_wall || ac.stood ? en <= 1.045f : within_ring(x, y)) {
                    flatten_mask[idx] = 1;
                    if (hide_layers_ && g_idx >= 0 && g_idx < w_ * h_) {
                        (*hide_layers_)[static_cast<std::size_t>(g_idx)] |= dome_bg_mask;
                    }
                    if (ground_replace_ && pat &&
                        (wall_mask_[idx] || is_dome_art_[wc->entry[ground_] & 0x3FFu] ||
                         wc->entry[ground_] == 0 || covers_floor_[wc->entry[ground_] & 0x3FFu] ||
                         world_.walk(x0_ + x, y0_ + y) == Walk::Blocked)) {
                        if (g_idx >= 0 && g_idx < w_ * h_ &&
                            (*ground_replace_)[static_cast<std::size_t>(g_idx)] == 0) {
                            const std::uint16_t ge = pat->tile_at(x0_ + x, y0_ + y);
                            if (ge) {
                                (*ground_replace_)[static_cast<std::size_t>(g_idx)] = ge;
                                if (read_tiles_) read_tiles_->push_back(static_cast<std::uint16_t>(ge & 0x3FFu));
                            }
                        }
                    }
                } else {
                    flatten_mask[idx] = 2;
                    if (hide_layers_ && g_idx >= 0 && g_idx < w_ * h_) {
                        (*hide_layers_)[static_cast<std::size_t>(g_idx)] |= 0x0Fu;
                    }
                    if (ground_replace_ && void_tile_ && g_idx >= 0 && g_idx < w_ * h_) {
                        (*ground_replace_)[static_cast<std::size_t>(g_idx)] = void_tile_;
                        if (read_tiles_) read_tiles_->push_back(static_cast<std::uint16_t>(void_tile_ & 0x3FFu));
                    }
                }
            }
        }
        for (int y = h_ - 2; y >= 0; --y) {
            for (int x = 0; x < w_; ++x) {
                std::uint8_t& mask = flatten_mask[static_cast<std::size_t>(y * w_ + x)];
                if (mask == 0 && flatten_mask[static_cast<std::size_t>((y + 1) * w_ + x)] != 0 &&
                    heights_.at(x0_ + x, y0_ + y).stood && heights_.at(x0_ + x, y0_ + y + 1).stood &&
                    y0_ + y > static_cast<int>(cz_)) {
                    mask = within_ring(x, y) ? 1 : 2;
                }
            }
        }
        heights_.flatten_dome_cells(flatten_mask, floor_lift_);
    }

    void fill_palette() {
        out_->palette.fill(0);
        out_->palette[1] = scale_rgb(active_->wall_rgb, 1.12f, 18);
        out_->palette[2] = scale_rgb(active_->wall_rgb, 1.05f, 8);
        out_->palette[3] = scale_rgb(active_->wall_rgb, 1.00f, 0);
        out_->palette[4] = scale_rgb(active_->wall_rgb, 0.90f, 0);
        out_->palette[5] = scale_rgb(active_->wall_rgb, 0.78f, 0);
        out_->palette[6] = scale_rgb(active_->wall_rgb, 0.65f, 0);
        out_->palette[7] = scale_rgb(active_->wall_rgb, 0.74f, 0);
        out_->palette[8] = scale_rgb(active_->rim_rgb, 1.08f, 10);
        out_->palette[9] = scale_rgb(active_->rim_rgb, 1.00f, 0);
        out_->palette[10] = scale_rgb(active_->rim_rgb, 0.88f, 0);
        out_->palette[11] = scale_rgb(active_->rim_rgb, 0.72f, 0);
        out_->palette[12] = scale_rgb(active_->rim_rgb, 0.56f, 0);
    }

    void find_passage_gaps_and_heights(float cx_px, float cz_px, float rx_px, float rz_px,
                                       std::vector<std::uint8_t>* gap_out,
                                       std::vector<float>* col_h_out) const {
        auto out_normal = [&](float theta, float* nx, float* nz) {
            const float gx = std::cos(theta) / rx_px;
            const float gz = std::sin(theta) / rz_px;
            const float gl = std::hypot(gx, gz);
            *nx = gx / gl;
            *nz = gz / gl;
        };
        auto floor_beyond = [&](int wx, int wz) {
            const ArtCell& ac = heights_.at(wx, wz);
            if (ac.kind != ArtCell::Ground || ac.outside) return false;
            if (world_.walk(wx, wz) != Walk::Open) return false;
            const WorldCell* wc = world_.cell(wx, wz);
            if (!wc) return false;
            for (int bg = 0; bg < 4; ++bg) {
                if (!world_.world_layer(bg) || world_.light_layer(bg)) continue;
                if (wc->entry[bg] &&
                    (is_dome_art_[wc->entry[bg] & 0x3FFu] || covers_floor_[wc->entry[bg] & 0x3FFu])) {
                    return false;
                }
            }
            return true;
        };
        std::vector<std::uint8_t>& gap = *gap_out;
        gap.assign(static_cast<std::size_t>(kSegs), 0);
        for (int s = 0; s < kSegs; ++s) {
            const float theta = -kPi + 2.0f * kPi * (static_cast<float>(s) + 0.5f) / kSegs;
            float nx = 0.0f, nz = 0.0f;
            out_normal(theta, &nx, &nz);
            const float bx = (cx_px + rx_px * std::cos(theta)) / kCell;
            const float bz = (cz_px + rz_px * std::sin(theta)) / kCell;
            int hits = 0;
            for (const float t : {-0.5f, 0.25f, 1.0f}) {
                const int wx = static_cast<int>(std::floor(bx + nx * t));
                const int wz = static_cast<int>(std::floor(bz + nz * t));
                if (floor_beyond(wx, wz)) ++hits;
            }
            gap[static_cast<std::size_t>(s)] = hits == 3 ? 1 : 0;
        }
        for (const std::uint8_t val : {std::uint8_t{1}, std::uint8_t{0}}) {
            std::vector<std::uint8_t> next = gap;
            for (int s = 0; s < kSegs; ++s) {
                if (gap[static_cast<std::size_t>(s)] != val) continue;
                int a = s, b = s;
                while (b - a < kSegs && gap[static_cast<std::size_t>((b + 1) % kSegs)] == val) ++b;
                while (b - a < kSegs && gap[static_cast<std::size_t>((a - 1 + kSegs) % kSegs)] == val) --a;
                if (b - a + 1 < 3) next[static_cast<std::size_t>(s)] = val ? 0 : 1;
            }
            gap.swap(next);
        }
        bool any_wall = false;
        for (const std::uint8_t g : gap) any_wall = any_wall || g == 0;
        if (!any_wall) gap.assign(static_cast<std::size_t>(kSegs), 0);

        std::vector<float>& col_h = *col_h_out;
        col_h.assign(static_cast<std::size_t>(kSegs), dome_h_px_);
        for (int s = 0; s < kSegs; ++s) {
            int dist = kTaperSegs;
            for (int g = 0; g < kSegs; ++g) {
                if (!gap[static_cast<std::size_t>(g)]) continue;
                const int d_after = (g - s + kSegs) % kSegs;
                const int d_before = (s - (g + 1) + kSegs) % kSegs;
                dist = std::min({dist, d_after, d_before});
            }
            const float u = static_cast<float>(dist) / static_cast<float>(kTaperSegs);
            const float smooth = u * u * (3.0f - 2.0f * u);
            col_h[static_cast<std::size_t>(s)] = kStub + (dome_h_px_ - kStub) * smooth;
        }
    }

    void emit_dome_ring_mesh() {
        const float cx_px = cx_ * kCell;
        const float cz_px = cz_ * kCell;
        const float rx_px = rx_t_ * kCell + kFaceOut;
        const float rz_px = rz_t_ * kCell + kFaceOut;
        const float floor_y = static_cast<float>(heights_.base() + floor_lift_) * kCell;

        std::vector<std::uint8_t> gap;
        std::vector<float> col_h;
        find_passage_gaps_and_heights(cx_px, cz_px, rx_px, rz_px, &gap, &col_h);

        auto theta_of = [](int s) {
            return -kPi + 2.0f * kPi * static_cast<float>(s) / static_cast<float>(kSegs);
        };
        auto out_normal = [&](float theta, float* nx, float* nz) {
            const float gx = std::cos(theta) / rx_px;
            const float gz = std::sin(theta) / rz_px;
            const float gl = std::hypot(gx, gz);
            *nx = gx / gl;
            *nz = gz / gl;
        };
        const float curve_norm = 1.0f - std::sqrt(1.0f - 0.78f * 0.78f);
        auto dome_inset = [&](float y_local) -> float {
            const float t = std::clamp(y_local / std::max(1.0f, dome_h_px_), 0.0f, 1.0f);
            const float c = 1.0f - std::sqrt(std::max(0.0f, 1.0f - (0.78f * t) * (0.78f * t)));
            return kMaxInset * (c / curve_norm);
        };

        std::vector<Vec3> pin(static_cast<std::size_t>(kSegs * (kRings + 1)));
        std::vector<Vec3> pout(static_cast<std::size_t>(kSegs * 2));
        std::vector<Vec3> rim_mid(static_cast<std::size_t>(kSegs));
        std::vector<Vec3> rim_top(static_cast<std::size_t>(kSegs));
        auto idx_sr = [](int s, int r) { return static_cast<std::size_t>(s * (kRings + 1) + r); };
        for (int s = 0; s < kSegs; ++s) {
            const float theta = theta_of(s);
            float onx = 0.0f, onz = 0.0f;
            out_normal(theta, &onx, &onz);
            const float bx = cx_px + rx_px * std::cos(theta);
            const float bz = cz_px + rz_px * std::sin(theta);
            const float h_col = col_h[static_cast<std::size_t>(s)];
            for (int r = 0; r <= kRings; ++r) {
                float yl = -2.0f;
                if (r == 1) {
                    yl = kStub;
                } else if (r > 1) {
                    yl = kStub + (h_col - kStub) * static_cast<float>(r - 1) / static_cast<float>(kRings - 1);
                }
                const float ins = dome_inset(std::max(0.0f, yl));
                pin[idx_sr(s, r)] = Vec3{bx - onx * ins, floor_y + yl, bz - onz * ins};
            }
            for (int r = 0; r < 2; ++r) {
                const Vec3& pi = pin[idx_sr(s, r)];
                pout[static_cast<std::size_t>(s * 2 + r)] =
                    Vec3{pi.x + onx * kWallThick, pi.y, pi.z + onz * kWallThick};
            }
            const Vec3 top_i = pin[idx_sr(s, kRings)];
            constexpr float lip_in = 1.6f;
            rim_mid[static_cast<std::size_t>(s)] =
                Vec3{top_i.x - onx * lip_in, top_i.y + kRimHeight * 0.55f, top_i.z - onz * lip_in};
            rim_top[static_cast<std::size_t>(s)] =
                Vec3{top_i.x - onx * 2.0f * lip_in, top_i.y + kRimHeight, top_i.z - onz * 2.0f * lip_in};
        }

        auto& verts = out_->vertices;
        verts.reserve(static_cast<std::size_t>(kSegs) * (kRings + 6) * 6u);
        for (int s = 0; s < kSegs; ++s) {
            if (gap[static_cast<std::size_t>(s)]) continue;
            const int s1 = (s + 1) % kSegs;
            const bool is_rib = (s % 16) == 0;

            const Vec3& c0 = pin[idx_sr(s, 0)];
            const Vec3& c1 = pin[idx_sr(s1, 0)];
            const Vec3& c2 = pin[idx_sr(s1, 1)];
            const Vec3& c3 = pin[idx_sr(s, 1)];
            push_quad(verts, c0, c1, c2, c3, 5, quad_shade(c0, c1, c2, 0.86f));
            const Vec3& o0 = pout[static_cast<std::size_t>(s * 2)];
            const Vec3& o1 = pout[static_cast<std::size_t>(s1 * 2)];
            const Vec3& o2 = pout[static_cast<std::size_t>(s1 * 2 + 1)];
            const Vec3& o3 = pout[static_cast<std::size_t>(s * 2 + 1)];
            push_quad(verts, o0, o3, o2, o1, is_rib ? 6 : 7, quad_shade(o0, o3, o2, 0.92f));
            push_quad(verts, c3, c2, o2, o3, is_rib ? 10 : 9, quad_shade(c3, c2, o2, 1.0f));

            const bool tall = col_h[static_cast<std::size_t>(s)] > kStub + 0.5f ||
                              col_h[static_cast<std::size_t>(s1)] > kStub + 0.5f;
            if (!tall) continue;
            for (int r = 1; r < kRings; ++r) {
                const Vec3& a = pin[idx_sr(s, r)];
                const Vec3& b = pin[idx_sr(s1, r)];
                const Vec3& c = pin[idx_sr(s1, r + 1)];
                const Vec3& d = pin[idx_sr(s, r + 1)];
                const float ao = r == kRings - 1 ? 0.94f : 1.0f;
                int pal = 3;
                if (is_rib) pal = 4;
                else if (r == 3 || r == 7) pal = 4;
                else if (r >= 8) pal = 2;
                push_quad(verts, a, b, c, d, pal, quad_shade(a, b, c, ao));
            }
            const Vec3& ti0 = pin[idx_sr(s, kRings)];
            const Vec3& ti1 = pin[idx_sr(s1, kRings)];
            const Vec3& mi0 = rim_mid[static_cast<std::size_t>(s)];
            const Vec3& mi1 = rim_mid[static_cast<std::size_t>(s1)];
            const Vec3& ri0 = rim_top[static_cast<std::size_t>(s)];
            const Vec3& ri1 = rim_top[static_cast<std::size_t>(s1)];
            push_quad(verts, ti0, ti1, mi1, mi0, 11, quad_shade(ti0, ti1, mi1, 0.95f));
            push_quad(verts, mi0, mi1, ri1, ri0, is_rib ? 10 : 8, quad_shade(mi0, mi1, ri1, 1.02f));
        }

        for (int s = 0; s < kSegs; ++s) {
            const bool here = gap[static_cast<std::size_t>(s)] == 0;
            const bool prev = gap[static_cast<std::size_t>((s - 1 + kSegs) % kSegs)] == 0;
            if (here == prev) continue;
            const Vec3& a0 = pin[idx_sr(s, 0)];
            const Vec3& a1 = pin[idx_sr(s, 1)];
            const Vec3& b0 = pout[static_cast<std::size_t>(s * 2)];
            const Vec3& b1 = pout[static_cast<std::size_t>(s * 2 + 1)];
            if (here) push_quad(verts, a0, a1, b1, b0, 10, quad_shade(a0, a1, b1, 0.92f));
            else push_quad(verts, a0, b0, b1, a1, 10, quad_shade(a0, b0, b1, 0.92f));
        }

        if (!verts.empty()) {
            Vec3 lo{verts[0].x, verts[0].y, verts[0].z};
            Vec3 hi = lo;
            for (const Vertex& v : verts) {
                lo.x = std::min(lo.x, v.x);
                lo.y = std::min(lo.y, v.y);
                lo.z = std::min(lo.z, v.z);
                hi.x = std::max(hi.x, v.x);
                hi.y = std::max(hi.y, v.y);
                hi.z = std::max(hi.z, v.z);
            }
            out_->lo = lo;
            out_->hi = hi;
            out_->has_bounds = true;
        }
    }

    bool run() {
        if (!find_active_dome()) return false;
        if (!collect_fit_points()) return false;
        if (!fit_floor_ellipse()) return false;
        flatten_dome_footprint();
        fill_palette();
        emit_dome_ring_mesh();
        return true;
    }
};

}  // namespace

bool build_dome_wall(const WorldMap& world, HeightModel& heights, const AssetPack& pack,
                     const std::vector<std::uint64_t>& tile_sigs,
                     const std::vector<std::uint8_t>& sig_pixels,
                     const GroundPattern* biome_pattern, int rx, int ry,
                     DomeBuildOutput* out, std::vector<std::uint16_t>* ground_replace,
                     std::vector<std::uint8_t>* hide_layers,
                     std::vector<std::uint16_t>* read_tiles) {
    if (!out) return false;
    out->vertices.clear();
    out->has_bounds = false;
    if (!pack.has_domes() || tile_sigs.size() < 1024u) return false;
    if (heights.width() <= 0 || heights.height() <= 0) return false;
    return DomeBuilder(world, heights, pack, tile_sigs, sig_pixels, biome_pattern, rx, ry,
                       out, ground_replace, hide_layers, read_tiles).run();
}

}  // namespace log2v
