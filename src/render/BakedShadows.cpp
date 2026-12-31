// The shadows the game painted on the ground: found and replaced by sunlit ground, so that only the live ones show.
#include <algorithm>
#include <array>
#include <bitset>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <unordered_map>
#include <vector>

#include "assets/AssetPack.h"
#include "render/TerrainMatch.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"

namespace log2v {
namespace {

// Finds the shadows painted on the ground beside what casts them, and lays sunlit ground there.
struct ShadowCleaner {
    const WorldMap& world;
    const HeightModel& heights;
    const std::vector<std::uint8_t>& tile_roles;
    const std::vector<std::uint8_t>& sig_pixels;
    const std::bitset<kBgTiles>& animated;
    const int rx, ry, span;
    const std::vector<std::uint8_t>& hide_layers;
    std::vector<std::uint16_t>* ground_replace;
    std::vector<std::uint16_t>* read_tiles;

    const int ground = world.ground_layer();
    const GroundPattern* pat = nullptr;  // of the open ground
    GroundPattern open_ground{};
    bool earth = false;    // it has a hue: sand, earth, grass, and not stone or paving
    bool by_plan = false;  // the walk map says what is wall

    struct Rgb {
        float r, g, b, luma, dot_self;
    };
    struct PatTemplate {
        std::array<float, 64> luma;
        std::array<float, 64> norm;
    };
    // The sunlit ground's colours, and its tiles' brightness, plain and normalized.
    std::array<bool, kBgTiles> is_pat_tile{};
    std::vector<Rgb> lit_colors{};
    std::vector<PatTemplate> pat_templates{};
    float lit_mean_luma = 0.0f;
    int sx_max = 0, sy_max = 0;

    // Of each ground tile, once: 0 = not shadow, 1 = partial shadow edge,
    // 2 = core baked-shadow tile (darkened structural copy of a sunlit pattern tile),
    // 3 = shade with the foot of the cliff that casts it in one corner (8/28),
    // 4 = dark all over, but drawn for itself (the middle of a palm's shadow, 6/1).
    std::array<std::uint8_t, kBgTiles> tile_kind{};
    std::array<bool, kBgTiles> tested{};
    // Of each cell of the window: its tile's kind, whether it casts, and how it was cleared.
    std::vector<std::uint8_t> cand = std::vector<std::uint8_t>(static_cast<std::size_t>(span * span), 0);
    std::vector<std::uint8_t> caster = cand, cleared = cand;
    std::vector<int> queue{};

    void run(const GroundPattern* biome_pattern, const GroundPattern* lawn) {
        if (!find_open_ground(biome_pattern, lawn)) return;
        by_plan = heights.planned() && earth;
        if (!measure_sunlit() || !mark_cells()) return;
        clear_cores();
        if (queue.empty()) return;
        clear_fringe();
        clear_cliff_feet();
        lay_sunlit();
    }

private:
    bool tile_one_colour(std::uint16_t entry) const {
            const std::uint8_t* px = sig_pixels.data() + static_cast<std::size_t>(entry & 0x3FFu) * 256;
            int r0 = -1, g0 = 0, b0 = 0;
            for (int i = 0; i < 64; ++i) {
                if (px[i * 4 + 3] == 0) continue;
                if (r0 < 0) {
                    r0 = px[i * 4 + 0];
                    g0 = px[i * 4 + 1];
                    b0 = px[i * 4 + 2];
                } else if (px[i * 4 + 0] != r0 || px[i * 4 + 1] != g0 || px[i * 4 + 2] != b0) {
                    return false;
                }
            }
            return r0 >= 0;
    }

    // The pattern of the open ground: the biome's, unless that is the dark floor of a forest
    // (map 10/10), which says nothing of the meadow beside it.
    bool find_open_ground(const GroundPattern* biome_pattern, const GroundPattern* lawn) {
        pat = lawn ? lawn : (biome_pattern && biome_pattern->valid()) ? biome_pattern : nullptr;
        if (!lawn) {
            std::unordered_map<std::uint16_t, int> counts;
            std::vector<GroundPatternSample> samples;
            std::uint16_t modal_tile = 0;
            int best_count = 0;
            for (int wy = ry; wy < ry + span; ++wy) {
                for (int wx = rx; wx < rx + span; ++wx) {
                    if (!heights.inside(wx, wy)) continue;
                    const ArtCell& a = heights.at(wx, wy);
                    if (a.kind != ArtCell::Ground || a.outside || a.prop >= 0) continue;
                    if (world.walk(wx, wy) == Walk::Blocked) continue;
                    const WorldCell* cell = world.cell(wx, wy);
                    if (!cell || cell->entry[ground] == 0) continue;
                    const std::uint16_t ge = cell->entry[ground];
                    const std::uint16_t gt = static_cast<std::uint16_t>(ge & 0x3FFu);
                    if (animated[gt] || tile_one_colour(ge)) continue;
                    if (!tile_roles.empty() && tile_roles[gt] == static_cast<std::uint8_t>(TileRole::Wall)) {
                        continue;
                    }
                    bool covered = false;
                    for (int bg = 0; bg < 4; ++bg) {
                        if (bg == ground || !world.world_layer(bg) || cell->entry[bg] == 0) continue;
                        if (world.ground_light_layer(bg) || !world.light_layer(bg)) {
                            covered = true;
                            break;
                        }
                    }
                    if (covered) continue;
                    const int c = ++counts[ge];
                    if (c > best_count) {
                        best_count = c;
                        modal_tile = ge;
                    }
                    samples.push_back({wx, wy, ge, -1});
                }
            }
            const auto luma = [&](std::uint16_t entry) {
                const std::uint8_t* px = sig_pixels.data() + static_cast<std::size_t>(entry & 0x3FFu) * 256;
                float sum = 0.0f;
                for (int p = 0; p < 64; ++p, px += 4) sum += 0.299f * px[0] + 0.587f * px[1] + 0.114f * px[2];
                return sum / 64.0f;
            };
            float of_biome = 0.0f;
            const int slots = pat ? pat->period_x() * pat->period_y() : 0;
            for (int s = 0; s < slots; ++s) of_biome += luma(pat->tile_at(s % pat->period_x(), s / pat->period_x())) / static_cast<float>(slots);
            // Stone and paving come in darker kinds too: the floor of a drained basin, steps, a
            // grate. There only what is plainly shade is taken for it, beside a raised cell.
            std::array<int, 3> rgb{};
            mean_colour(sig_pixels, modal_tile, &rgb);
            const auto [least, most] = std::minmax({rgb[0], rgb[1], rgb[2]});
            earth = modal_tile != 0 && (most - least) * 5 >= most;
            constexpr float kSunlit = 0.92f;
            if (!pat || (earth && of_biome < kSunlit * luma(modal_tile))) {
                if (samples.size() < 16 || modal_tile == 0) return false;
                open_ground.build(samples, modal_tile);
                if (earth) leave_out_shaded(sig_pixels, &open_ground);
                if (!open_ground.valid()) return false;
                pat = &open_ground;
            }
        }
        return true;
    }

    bool measure_sunlit() {
        double lit_luma_sum = 0.0;
        int lit_px_total = 0;
        sx_max = std::max(8, pat->period_x());
        sy_max = std::max(8, pat->period_y());
        for (int sy = 0; sy < sy_max; ++sy) {
            for (int sx = 0; sx < sx_max; ++sx) {
                const std::uint16_t ge = pat->tile_at(sx, sy);
                if (!ge) continue;
                const std::uint16_t gt = static_cast<std::uint16_t>(ge & 0x3FFu);
                if (is_pat_tile[gt]) continue;
                is_pat_tile[gt] = true;
                const std::uint8_t* px = sig_pixels.data() + static_cast<std::size_t>(gt) * 256;
                PatTemplate tmpl{};
                bool all_opaque = true;
                float tile_luma_sum = 0.0f;
                for (int i = 0; i < 64; ++i) {
                    if (px[i * 4 + 3] == 0) {
                        all_opaque = false;
                        continue;
                    }
                    const float r = static_cast<float>(px[i * 4 + 0]);
                    const float g = static_cast<float>(px[i * 4 + 1]);
                    const float b = static_cast<float>(px[i * 4 + 2]);
                    const float luma = 0.299f * r + 0.587f * g + 0.114f * b;
                    tmpl.luma[static_cast<std::size_t>(i)] = luma;
                    tile_luma_sum += luma;
                    lit_luma_sum += luma;
                    ++lit_px_total;
                    bool dup = false;
                    for (const Rgb& c : lit_colors) {
                        if (c.r == r && c.g == g && c.b == b) {
                            dup = true;
                            break;
                        }
                    }
                    if (!dup && lit_colors.size() < 64) {
                        lit_colors.push_back({r, g, b, luma, r * r + g * g + b * b});
                    }
                }
                if (all_opaque && pat_templates.size() < 32) {
                    const float mean = tile_luma_sum / 64.0f;
                    float sum_sq = 0.0f;
                    for (int i = 0; i < 64; ++i) {
                        const float d = tmpl.luma[static_cast<std::size_t>(i)] - mean;
                        sum_sq += d * d;
                    }
                    // Textured ground tiles have std >= 3; flat tiles cannot distinguish shadows from dark fills.
                    if (sum_sq >= 64.0f * 9.0f) {
                        const float inv_norm = 1.0f / std::sqrt(sum_sq);
                        for (int i = 0; i < 64; ++i) {
                            tmpl.norm[static_cast<std::size_t>(i)] =
                                (tmpl.luma[static_cast<std::size_t>(i)] - mean) * inv_norm;
                        }
                        pat_templates.push_back(tmpl);
                    }
                }
            }
        }
        if (lit_colors.empty() || lit_px_total == 0 || pat_templates.empty()) return false;
        lit_mean_luma = static_cast<float>(lit_luma_sum / static_cast<double>(lit_px_total));
        return lit_mean_luma >= 55.0f;
    }

    void classify(std::uint16_t tile) {
        constexpr int kFoot = 24;  // px
            if (tested[tile]) return;
            tested[tile] = true;
            if (is_pat_tile[tile] || animated[tile]) return;
            // Where the terrain stands on the walk map, that says what is wall.
            if (!tile_roles.empty() && !by_plan) {
                const auto role = static_cast<TileRole>(tile_roles[tile]);
                if (role == TileRole::Wall || role == TileRole::Void) return;
            }
            const std::uint8_t* px = sig_pixels.data() + static_cast<std::size_t>(tile) * 256;
            int lit_px = 0, shad_px = 0, foreign_px = 0;
            float luma_sum = 0.0f;
            std::array<float, 64> lb{};
            for (int i = 0; i < 64; ++i) {
                if (px[i * 4 + 3] == 0) return;
                const float r = static_cast<float>(px[i * 4 + 0]);
                const float g = static_cast<float>(px[i * 4 + 1]);
                const float b = static_cast<float>(px[i * 4 + 2]);
                const float luma = 0.299f * r + 0.587f * g + 0.114f * b;
                lb[static_cast<std::size_t>(i)] = luma;
                luma_sum += luma;
                float best_lit2 = 1e9f;
                for (const Rgb& c : lit_colors) {
                    const float dr = r - c.r, dg = g - c.g, db = b - c.b;
                    const float d2 = dr * dr + dg * dg + db * db;
                    if (d2 < best_lit2) best_lit2 = d2;
                }
                if (best_lit2 <= 18.0f * 18.0f) {
                    ++lit_px;
                    continue;
                }
                bool is_shad = false;
                for (const Rgb& c : lit_colors) {
                    if (luma >= c.luma - 10.0f || c.dot_self < 1.0f) continue;
                    const float k = std::clamp((r * c.r + g * c.g + b * c.b) / c.dot_self, 0.35f, 0.85f);
                    const float dr = r - k * c.r, dg = g - k * c.g, db = b - k * c.b;
                    if (dr * dr + dg * dg + db * db <= 22.0f * 22.0f) {
                        is_shad = true;
                        break;
                    }
                }
                if (is_shad) {
                    ++shad_px;
                } else if (!by_plan || ++foreign_px > kFoot) {
                    return;
                }
            }
            if (foreign_px > 0) {
                if (shad_px >= 20) tile_kind[tile] = 3;
                return;
            }
            const float mean_luma = luma_sum / 64.0f;
            if (shad_px < 6 || mean_luma >= lit_mean_luma - 4.0f) {
                // A few dots of a shadow's edge: beside the shadow (below) they go with it.
                if (earth && shad_px > 0 && lit_px >= 6) tile_kind[tile] = 1;
                return;
            }

            float sum_sq = 0.0f;
            for (int i = 0; i < 64; ++i) {
                const float d = lb[static_cast<std::size_t>(i)] - mean_luma;
                sum_sq += d * d;
            }
            if (sum_sq >= 64.0f * 9.0f) {
                const float inv_norm = 1.0f / std::sqrt(sum_sq);
                std::array<float, 64> nb{};
                for (int i = 0; i < 64; ++i) {
                    nb[static_cast<std::size_t>(i)] =
                        (lb[static_cast<std::size_t>(i)] - mean_luma) * inv_norm;
                }
                for (const PatTemplate& pt : pat_templates) {
                    for (int fy = 0; fy < 2; ++fy) {
                        for (int fx = 0; fx < 2; ++fx) {
                            int non_bright = 0;
                            float corr = 0.0f;
                            for (int y = 0; y < 8; ++y) {
                                const int sy = fy ? (7 - y) : y;
                                for (int x = 0; x < 8; ++x) {
                                    const int sx = fx ? (7 - x) : x;
                                    const std::size_t si = static_cast<std::size_t>(y * 8 + x);
                                    const std::size_t sj = static_cast<std::size_t>(sy * 8 + sx);
                                    if (lb[sj] <= pt.luma[si] + 2.0f) ++non_bright;
                                    corr += pt.norm[si] * nb[sj];
                                }
                            }
                            if (non_bright >= 58 && corr >= 0.80f) {
                                tile_kind[tile] = 2;
                                return;
                            }
                        }
                    }
                }
            }
            // No shade is this dark: the bars of a drain in the gutter (4/1).
            constexpr float kDarkest = 0.35f;
            constexpr int kBlack = 8;  // px
            if (std::count_if(lb.begin(), lb.end(), [&](float l) { return l < kDarkest * lit_mean_luma; }) > kBlack) return;
            if (lit_px >= 6) {
                tile_kind[tile] = 1;
            } else if (!earth) {
                tile_kind[tile] = 4;
            }
    }

    // The kind of each cell's tile, and which cells hold something that casts a shadow. False: no shadow.
    bool mark_cells() {
        bool any_core = false;
        for (int ly = 0; ly < span; ++ly) {
            const int wy = ry + ly;
            for (int lx = 0; lx < span; ++lx) {
                const int wx = rx + lx;
                if (!heights.inside(wx, wy)) continue;
                const std::size_t idx = static_cast<std::size_t>(ly * span + lx);
                const ArtCell& a = heights.at(wx, wy);
                const bool hidden = !hide_layers.empty() && hide_layers[idx] != 0;
                const bool replaced = !ground_replace->empty() && (*ground_replace)[idx] != 0;
                // Only real 3D geometry (raised terrain/trees, props, hidden/replaced footprints) casts shadows.
                // Where the ground stands on the walk map a cliff is a step between two cells of it.
                const auto steps = [&] {
                    const PlanCell here = heights.plan_at(wx, wy);
                    return here.painted || std::abs(here.level - heights.plan_at(wx + 1, wy).level) >= 1.0f ||
                           std::abs(here.level - heights.plan_at(wx, wy + 1).level) >= 1.0f;
                };
                if (a.kind != ArtCell::Ground || a.prop >= 0 || a.tree >= 0 || hidden || replaced || (by_plan && steps())) {
                    caster[idx] = 1;
                }
                if (a.kind != ArtCell::Ground || a.outside || replaced) continue;
                const WorldCell* cell = world.cell(wx, wy);
                if (!cell) continue;
                bool has_water = false;
                for (int bg = 0; bg < 4; ++bg) {
                    if (world.ground_light_layer(bg) && cell->entry[bg] != 0) {
                        has_water = true;
                        break;
                    }
                }
                if (has_water) continue;
                const std::uint16_t ge = cell->entry[ground];
                if (ge) {
                    const std::uint16_t gt = static_cast<std::uint16_t>(ge & 0x3FFu);
                    classify(gt);
                    cand[idx] = tile_kind[gt];
                    if (cand[idx] == 2) any_core = true;
                }
            }
        }
        return any_core;
    }

    bool near_caster(int lx, int ly) const {
            for (int dy = -2; dy <= 2; ++dy) {
                const int ny = ly + dy;
                if (ny < 0 || ny >= span) continue;
                for (int dx = -2; dx <= 2; ++dx) {
                    const int nx = lx + dx;
                    if (nx < 0 || nx >= span) continue;
                    if (caster[static_cast<std::size_t>(ny * span + nx)]) return true;
                }
            }
            return false;
    }

    // 8-connected flood across core baked-shadow tiles touching a 3D caster.
    void clear_cores() {
        for (int ly = 0; ly < span; ++ly) {
            for (int lx = 0; lx < span; ++lx) {
                const std::size_t idx = static_cast<std::size_t>(ly * span + lx);
                if (cand[idx] == 2 && near_caster(lx, ly)) {
                    cleared[idx] = 2;
                    queue.push_back(static_cast<int>(idx));
                }
            }
        }
        for (std::size_t qi = 0; qi < queue.size(); ++qi) {
            const int cur = queue[qi];
            const int lx = cur % span, ly = cur / span;
            const int cur_lift = heights.at(rx + lx, ry + ly).lift;
            for (int dy = -1; dy <= 1; ++dy) {
                const int ny = ly + dy;
                if (ny < 0 || ny >= span) continue;
                for (int dx = -1; dx <= 1; ++dx) {
                    const int nx = lx + dx;
                    if (nx < 0 || nx >= span) continue;
                    const std::size_t nidx = static_cast<std::size_t>(ny * span + nx);
                    if (cand[nidx] != 2 || cleared[nidx]) continue;
                    if (heights.at(rx + nx, ry + ny).lift != cur_lift) continue;
                    cleared[nidx] = 2;
                    queue.push_back(static_cast<int>(nidx));
                }
            }
        }
    }

    // The partial-shadow fringe round a cleared core. Along a low rim the painted band is
    // narrow and most of it is fringe, up to three tiles from the core (map 10/10). On grass the
    // shadow of a palm is hardly anything else, all the way from its trunk to its crown.
    void clear_fringe() {
        const int fringe = earth ? 3 : 16;
        std::size_t ring = 0;
        for (int step = 0; step < fringe; ++step) {
            const std::size_t end = queue.size();
            for (; ring < end; ++ring) {
                const int cur = queue[ring];
                const int lx = cur % span, ly = cur / span;
                const int cur_lift = heights.at(rx + lx, ry + ly).lift;
                for (int ny = std::max(ly - 1, 0); ny <= std::min(ly + 1, span - 1); ++ny) {
                    for (int nx = std::max(lx - 1, 0); nx <= std::min(lx + 1, span - 1); ++nx) {
                        const std::size_t nidx = static_cast<std::size_t>(ny * span + nx);
                        if ((cand[nidx] != 1 && cand[nidx] != 4) || cleared[nidx]) continue;
                        if (heights.at(rx + nx, ry + ny).lift != cur_lift) continue;
                        cleared[nidx] = 1;
                        queue.push_back(static_cast<int>(nidx));
                    }
                }
            }
        }
    }

    bool at_rock(int wx, int wy) const {
            for (int d = 0; d < 9; ++d) {
                if (heights.plan_at(wx + d % 3 - 1, wy + d / 3 - 1).painted) return true;
            }
            return false;
    }

    void clear_cliff_feet() {
        for (std::size_t k = 0, end = queue.size(); k < end; ++k) {
            const int lx = queue[k] % span, ly = queue[k] / span;
            for (int d = 0; d < 9; ++d) {
                const int nx = lx + d % 3 - 1, ny = ly + d / 3 - 1;
                if (nx < 0 || ny < 0 || nx >= span || ny >= span) continue;
                const std::size_t to = static_cast<std::size_t>(ny * span + nx);
                if (cand[to] != 3 || cleared[to] || !at_rock(rx + nx, ry + ny) || heights.at(rx + nx, ry + ny).lift != heights.at(rx + lx, ry + ly).lift) continue;
                cleared[to] = 1;
                queue.push_back(static_cast<int>(to));
            }
        }
    }

    // The pattern can hold two grounds, grass and the paving beside it: of its tiles the nearest
    // one of the shaded tile's own hue.
    std::uint16_t lit_like(std::uint16_t shaded, int wx, int wy) const {
            if (!earth) return pat->tile_at(wx, wy);
            std::array<int, 3> dark{};
            mean_colour(sig_pixels, shaded, &dark);
            const auto alike = [&](std::uint16_t tile) {
                std::array<int, 3> lit{};
                mean_colour(sig_pixels, tile, &lit);
                return same_hue(dark, lit);
            };
            for (int away = 0; away < std::max(sx_max, sy_max); ++away) {
                for (int dy = -away; dy <= away; ++dy) {
                    for (int dx = -away; dx <= away; ++dx) {
                        if (std::max(std::abs(dx), std::abs(dy)) != away) continue;
                        if (const std::uint16_t tile = pat->tile_at(wx + dx, wy + dy); alike(tile)) return tile;
                    }
                }
            }
            return 0;
    }

    void lay_sunlit() {
        if (ground_replace->empty()) ground_replace->assign(cand.size(), 0);
        for (const int idx_i : queue) {
            const std::size_t idx = static_cast<std::size_t>(idx_i);
            const int wx = rx + (idx_i % span), wy = ry + (idx_i / span);
            const WorldCell* cell = world.cell(wx, wy);
            if (!cell) continue;
            const std::uint16_t lit = lit_like(cell->entry[ground], wx, wy);
            if (lit == 0) continue;
            (*ground_replace)[idx] = lit;
            read_tiles->push_back(static_cast<std::uint16_t>(cell->entry[ground] & 0x3FFu));
        }
    }
};

}  // namespace

GroundPattern find_lawn(const WorldMap& world, const HeightModel& heights, const std::vector<std::uint8_t>& pixels, int rx, int ry, int span) {
    constexpr int kLeast = 60;  // cells
    GroundPattern lawn;
    if (heights.indoors() || !world.valid() || pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return lawn;
    const int ground = world.ground_layer();
    std::array<std::int8_t, kBgTiles> green{};  // 1: grass, -1: not
    const auto is_grass = [&](std::uint16_t e) {
        std::int8_t& known = green[e & 0x3FFu];
        if (known == 0) {
            std::array<int, 3> rgb{};
            mean_colour(pixels, e, &rgb);
            known = rgb[1] >= rgb[0] && rgb[1] > 2 * rgb[2] ? 1 : -1;
        }
        return known > 0;
    };
    std::unordered_map<std::uint16_t, int> counts;
    std::vector<GroundPatternSample> samples;
    std::uint16_t usual = 0;
    int all = 0;
    for (int wy = ry; wy < ry + span; ++wy) {
        for (int wx = rx; wx < rx + span; ++wx) {
            const WorldCell* cell = heights.inside(wx, wy) ? world.cell(wx, wy) : nullptr;
            const ArtCell* a = cell ? &heights.at(wx, wy) : nullptr;
            if (!a || a->kind != ArtCell::Ground || a->outside || a->prop >= 0 || cell->entry[ground] == 0) continue;
            ++all;
            const std::uint16_t e = cell->entry[ground];
            if (!is_grass(e)) continue;
            samples.push_back({wx, wy, e, -1});
            if (++counts[e] > counts[usual]) usual = e;
        }
    }
    const int grass = static_cast<int>(samples.size());
    if (grass >= kLeast && grass * 2 < all) lawn.build(samples, usual);
    return lawn;
}

void clear_baked_2d_shadows(const WorldMap& world, const HeightModel& heights,
                            const GroundPattern* biome_pattern, const GroundPattern* lawn,
                            const std::vector<std::uint8_t>& tile_roles,
                            const std::vector<std::uint8_t>& sig_pixels,
                            const std::bitset<kBgTiles>& animated, int rx, int ry, int span,
                            const std::vector<std::uint8_t>& hide_layers,
                            std::vector<std::uint16_t>* ground_replace,
                            std::vector<std::uint16_t>* read_tiles) {
    if (heights.indoors() || !world.valid() || sig_pixels.size() < static_cast<std::size_t>(kBgTiles) * 256) return;
    ShadowCleaner{world, heights, tile_roles, sig_pixels, animated, rx, ry, span, hide_layers, ground_replace, read_tiles}.run(biome_pattern, lawn);
}

void apply_lit_twins(const WorldMap& world, const AssetPack* assets,
                     const std::vector<std::uint64_t>& tile_sigs, int rx, int ry, int span,
                     std::vector<std::uint16_t>* ground_replace,
                     std::vector<std::uint16_t>* read_tiles) {
    if (!assets || !assets->has_lit_twins() || !world.valid() || tile_sigs.size() < kBgTiles) return;
    const int ground = world.ground_layer();
    auto effective = [&](std::size_t idx, const WorldCell* cell) -> std::uint16_t {
        const std::uint16_t rep = ground_replace->empty() ? 0 : (*ground_replace)[idx];
        return rep != 0 ? rep : cell->entry[ground];
    };
    // Sunlit signature -> an entry drawing it (tile number and palette).
    std::unordered_map<std::uint64_t, std::uint16_t> lit_by_sig;
    for (int ly = 0; ly < span; ++ly) {
        for (int lx = 0; lx < span; ++lx) {
            const WorldCell* cell = world.cell(rx + lx, ry + ly);
            if (!cell) continue;
            const std::uint16_t e = effective(static_cast<std::size_t>(ly * span + lx), cell);
            if (e == 0) continue;
            lit_by_sig.emplace(tile_sigs[e & 0x3FFu], e);
        }
    }
    for (int ly = 0; ly < span; ++ly) {
        for (int lx = 0; lx < span; ++lx) {
            const std::size_t idx = static_cast<std::size_t>(ly * span + lx);
            const WorldCell* cell = world.cell(rx + lx, ry + ly);
            if (!cell) continue;
            const std::uint16_t e = effective(idx, cell);
            if (e == 0) continue;
            const std::uint64_t lit = assets->lit_twin(tile_sigs[e & 0x3FFu]);
            if (lit == 0) continue;
            const auto it = lit_by_sig.find(lit);
            if (it == lit_by_sig.end()) continue;  // no sunlit copy in view: keep the shadow
            const std::uint16_t twin =
                static_cast<std::uint16_t>((it->second & 0xF3FFu) | (e & 0x0C00u));
            if (ground_replace->empty()) ground_replace->assign(static_cast<std::size_t>(span * span), 0);
            (*ground_replace)[idx] = twin;
            read_tiles->push_back(static_cast<std::uint16_t>(e & 0x3FFu));
            read_tiles->push_back(static_cast<std::uint16_t>(twin & 0x3FFu));
        }
    }
}

}  // namespace log2v
