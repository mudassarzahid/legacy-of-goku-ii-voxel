#include "render/ParallaxRelief.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <unordered_map>

#include "core/Hash.h"
#include "core/Math.h"
#include "gba/FieldChunks.h"

namespace log2v {
namespace {

constexpr int kN = ParallaxLand::kSize;

enum class Px : std::uint8_t { Foliage, Earth, Rock, Blue, White, Dark };

Px classify(const std::uint8_t* c) {
    const int r = c[0], g = c[1], b = c[2];
    const int hi = std::max({r, g, b});
    const int lo = std::min({r, g, b});
    if (hi < 40) return Px::Dark;
    if (lo > 200) return Px::White;
    if (b > r + 24 && b >= g - 8) return Px::Blue;
    if (g > r + 6 && g > b + 8) return Px::Foliage;
    if (r > b + 24 && g > b) return Px::Earth;
    return Px::Rock;
}

bool is_sky(Px k) { return k == Px::Blue || k == Px::White; }

std::size_t at(int x, int y) {
    return static_cast<std::size_t>((y & (kN - 1)) * kN + (x & (kN - 1)));
}

// The colour of pixel (px, py) of map entry `e` on layer `l`. Colour 0
// shows the backdrop colour (palette entry 0), as the PPU draws it.
RgbaColor entry_pixel(const BgLayer& l, const FrameSnapshot& snapshot, const std::uint8_t* pal,
                      std::uint16_t e, int px, int py) {
    const int tile_bytes = l.color256 ? 64 : 32;
    const int tile = e & 0x3FF;
    const int sx = (e & 0x400) != 0 ? 7 - px : px;
    const int sy = (e & 0x800) != 0 ? 7 - py : py;
    const int bank = (e >> 12) & 0xF;
    const std::size_t base = static_cast<std::size_t>(l.char_base + tile * tile_bytes);
    int index = 0;
    if (base + static_cast<std::size_t>(tile_bytes) <= snapshot.vram.size()) {
        if (l.color256) {
            index = snapshot.vram[base + static_cast<std::size_t>(sy * 8 + sx)];
        } else {
            const std::uint8_t packed = snapshot.vram[base + static_cast<std::size_t>(sy * 4 + (sx >> 1))];
            index = (sx & 1) ? (packed >> 4) : (packed & 0xF);
            if (index != 0) index += bank * 16;
        }
    }
    return rgb555(static_cast<std::uint16_t>(pal[index * 2] | (pal[index * 2 + 1] << 8)));
}

using VramBlocks = std::bitset<2048>;
constexpr std::size_t kBlockBytes = 32;

// Notes the graphics of a map entry's tile as read.
void mark_read(const BgLayer& l, std::uint16_t e, VramBlocks* read) {
    const std::size_t blocks = l.color256 ? 2 : 1;
    const std::size_t first = static_cast<std::size_t>(l.char_base) / kBlockBytes + (e & 0x3FFu) * blocks;
    for (std::size_t b = first; b < first + blocks && b < read->size(); ++b) read->set(b);
}

std::uint64_t hash_blocks(const FrameSnapshot& snapshot, const VramBlocks& read) {
    std::uint64_t hash = 0;
    for (std::size_t b = 0; b < read.size(); ++b) {
        if (read[b]) hash = hash_bytes(snapshot.vram.data() + b * kBlockBytes, kBlockBytes, hash);
    }
    return hash;
}

// Decodes one screen block of a BG layer to RGBA in layer space.
void decode_layer(const BgLayer& l, const FrameSnapshot& snapshot, const std::uint8_t* pal,
                  std::vector<std::uint8_t>* rgba, std::vector<std::uint8_t>* hole, VramBlocks* read) {
    rgba->assign(static_cast<std::size_t>(kN * kN * 4), 0);
    hole->assign(static_cast<std::size_t>(kN * kN), 0);
    for (int ty = 0; ty < kMapTiles; ++ty) {
        for (int tx = 0; tx < kMapTiles; ++tx) {
            const std::uint16_t e = l.entries[static_cast<std::size_t>(ty * kMapTiles + tx)];
            mark_read(l, e, read);
            for (int py = 0; py < 8; ++py) {
                for (int px = 0; px < 8; ++px) {
                    const RgbaColor c = entry_pixel(l, snapshot, pal, e, px, py);
                    const std::size_t o =
                        (static_cast<std::size_t>(ty * 8 + py) * kN + static_cast<std::size_t>(tx * 8 + px)) * 4u;
                    (*rgba)[o + 0] = c.r;
                    (*rgba)[o + 1] = c.g;
                    (*rgba)[o + 2] = c.b;
                    (*rgba)[o + 3] = 255;
                    (*hole)[o / 4u] = e == 0 ? 1 : 0;
                }
            }
        }
    }
}

// A streamed block can be 85% sea after the roofs scroll out of view.
// Count the whole painted layer when available, falling back to the
// visible block. Flips preserve colour counts, as do palette bank bits
// on 256-colour layers, so sample each distinct tile only once.
bool coastal_town(const BgLayer& l, const FieldLayer& fl, const FrameSnapshot& snapshot,
                  const std::uint8_t* pal, VramBlocks* read) {
    std::unordered_map<std::uint16_t, int> counts;
    auto count_tiles = [&](const auto& entries) {
        for (const std::uint16_t e : entries) {
            if (e) ++counts[e & (l.color256 ? 0x03FFu : 0xF3FFu)];
        }
    };
    if (fl.valid && fl.parallax && snapshot.rom) {
        FieldChunk chunk{};
        for (const std::uint32_t address : fl.map_chunks) {
            if (!address) continue;
            if (!decode_field_chunk(snapshot.rom, snapshot.rom_size, address, &chunk)) {
                counts.clear();
                break;
            }
            count_tiles(chunk);
        }
    }
    if (counts.empty()) {
        if (l.filled < 120) return false;
        count_tiles(l.entries);
    }

    int lit = 0, roof = 0, white = 0, blue = 0, green = 0;
    for (const auto& [e, count] : counts) {
        mark_read(l, e, read);
        for (int py = 0; py < 8; ++py) {
            for (int px = 0; px < 8; ++px) {
                const auto c = entry_pixel(l, snapshot, pal, e, px, py);
                const std::uint8_t rgb[3] = {c.r, c.g, c.b};
                const Px k = classify(rgb);
                if (k == Px::Dark) continue;
                lit += count;
                if (c.r > 200 && c.g < 96 && c.b < 96) roof += count;
                if (k == Px::White) white += count;
                if (k == Px::Blue) blue += count;
                if (k == Px::Foliage) green += count;
            }
        }
    }
    // The mountain masks 24,384 of 41,216 pixels in one screen block.
    // Of the lit pixels, roofs and lawns cover 10% each, white buildings
    // and paving over 15%, and blue water over 45%.
    return lit >= kN * kN / 16 && roof * 32 >= lit && green * 32 >= lit &&
           white * 10 >= lit && blue * 5 >= lit;
}

int colour_diff(const std::vector<std::uint8_t>& rgba, std::size_t a, std::size_t b) {
    return std::abs(rgba[a * 4] - rgba[b * 4]) + std::abs(rgba[a * 4 + 1] - rgba[b * 4 + 1]) +
           std::abs(rgba[a * 4 + 2] - rgba[b * 4 + 2]);
}

// The block's repeat: the smallest shift (rows when
// `vertical`, else columns) that maps the drawn pixels onto themselves, or 0
// when nothing repeats. Tiled pixel art repeats exactly.
int find_period(const std::vector<std::uint8_t>& rgba, const std::vector<std::uint8_t>& hole, bool vertical) {
    constexpr int max_period = kN / 2;
    int best = 0;
    double best_mean = 1e9;
    std::vector<double> mean(static_cast<std::size_t>(max_period + 1), 1e9);
    for (int p = 4; p <= max_period; ++p) {
        long sum = 0, pairs = 0;
        for (int y = 0; y < kN; ++y) {
            const int ys = vertical ? y - p : y;
            if (ys < 0) continue;
            for (int x = 0; x < kN; ++x) {
                const std::size_t a = at(x, y), b = at(vertical ? x : x - p, ys);
                if (hole[a] || hole[b]) continue;
                sum += colour_diff(rgba, a, b);
                ++pairs;
            }
        }
        if (pairs < 16L * kN) continue;
        mean[static_cast<std::size_t>(p)] = static_cast<double>(sum) / static_cast<double>(pairs);
        if (mean[static_cast<std::size_t>(p)] < best_mean) {
            best_mean = mean[static_cast<std::size_t>(p)];
            best = p;
        }
    }
    if (best == 0 || best_mean > 24.0) return 0;
    for (int p = 4; p < best; ++p) {
        if (mean[static_cast<std::size_t>(p)] <= best_mean + 2.0) return p;
    }
    return best;
}

// Empty entries (never on screen in 2D) take the art a repeat away.
void fill_holes(int period_v, int period_h, std::vector<std::uint8_t>* rgba,
                const std::vector<std::uint8_t>& hole) {
    // A streamed backdrop can leave whole rows unloaded (the bridge forest
    // paints just 160 rows). Without a measured repeat, wrap the drawn span
    // itself so an empty row never contributes the backdrop colour.
    std::vector<int> painted;
    for (int y = 0; y < kN; ++y) {
        const auto start = hole.begin() + y * kN;
        if (std::find(start, start + kN, 0) != start + kN) painted.push_back(y);
    }
    if (painted.empty()) return;
    const std::vector<std::uint8_t> src = *rgba;
    for (int y = 0; y < kN; ++y) {
        for (int x = 0; x < kN; ++x) {
            if (!hole[at(x, y)]) continue;
            std::size_t from = at(x, y);
            bool found = false;
            for (int k = 1; period_v > 0 && k * period_v < kN && !found; ++k) {
                for (const int sy : {y - k * period_v, y + k * period_v}) {
                    if (!hole[at(x, sy)]) {
                        from = at(x, sy);
                        found = true;
                        break;
                    }
                }
            }
            const int step = period_h > 0 ? period_h : 8;
            for (int k = 1; k * step < kN && !found; ++k) {
                for (const int sx : {x - k * step, x + k * step}) {
                    if (!hole[at(sx, y)]) {
                        from = at(sx, y);
                        found = true;
                        break;
                    }
                }
            }
            if (!found) {
                const int span = static_cast<int>(painted.size());
                const int delta = y - painted.back() - 1;
                const int row = (delta % span + span) % span;
                const int sy = painted[static_cast<std::size_t>(row)];
                for (int dx = 0; dx < kN; ++dx) {
                    from = at(x + dx, sy);
                    if (!hole[from]) break;
                }
            }
            std::copy_n(src.begin() + static_cast<std::ptrdiff_t>(from * 4u), 4,
                        rgba->begin() + static_cast<std::ptrdiff_t>(at(x, y) * 4u));
        }
    }
}

// Look across the ring boundary too: the sky can straddle row zero.
bool has_horizon(const std::vector<std::uint8_t>& rgba, const std::vector<std::uint8_t>& hole) {
    std::array<int, kN> sky{}, drawn{};
    for (int y = 0; y < kN; ++y) {
        for (int x = 0; x < kN; ++x) {
            if (hole[at(x, y)]) continue;
            const Px k = classify(&rgba[at(x, y) * 4u]);
            ++drawn[static_cast<std::size_t>(y)];
            if (is_sky(k)) ++sky[static_cast<std::size_t>(y)];
        }
    }
    auto sky_row = [&](int y) {
        const std::size_t i = static_cast<std::size_t>(y & (kN - 1));
        return drawn[i] >= kN / 8 && sky[i] * 10 >= drawn[i] * 6;
    };
    int run = 0;
    for (int y = 0; y < kN + 7; ++y) {
        run = sky_row(y) ? run + 1 : 0;
        if (run == 8) return true;
    }
    return false;
}

// The art shades each crown light on top and dark in the gaps.
void solve_heights(ParallaxLand* land) {
    land->height.assign(static_cast<std::size_t>(kN * kN), 0);
    std::vector<float> luma(static_cast<std::size_t>(kN * kN));
    std::vector<Px> kind(static_cast<std::size_t>(kN * kN));
    for (int y = 0; y < kN; ++y) {
        for (int x = 0; x < kN; ++x) {
            const std::uint8_t* c = &land->rgba[at(x, y) * 4u];
            luma[at(x, y)] = (0.299f * static_cast<float>(c[0]) + 0.587f * static_cast<float>(c[1]) +
                              0.114f * static_cast<float>(c[2])) / 255.0f;
            kind[at(x, y)] = classify(c);
        }
    }
    for (int y = 0; y < kN; ++y) {
        for (int x = 0; x < kN; ++x) {
            float sum = 0.0f;
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    sum += luma[at(x + dx, y + dy)] * ((dx == 0 && dy == 0) ? 4.0f : 1.0f);
                }
            }
            const float l = std::clamp((sum / 12.0f - 0.15f) / 0.55f, 0.0f, 1.0f);
            const Px k = kind[at(x, y)];
            int v = 0;
            switch (k) {
                case Px::Foliage: v = 3 + static_cast<int>(std::lround(l * 5.0f)); break;
                case Px::Rock: v = 2 + static_cast<int>(std::lround(l * 3.0f)); break;
                case Px::Earth: v = 1; break;
                default: v = 0; break;
            }
            land->height[at(x, y)] = static_cast<std::int16_t>(v);
        }
    }
}

}  // namespace

void update_parallax_land(const Scene& scene, const FrameSnapshot& snapshot,
                          const WorldMap& world, const std::uint8_t* palette, ParallaxLand* land) {
    if (!scene.field || !world.valid()) {
        *land = ParallaxLand{};
        return;
    }
    const std::uint8_t* pal = palette ? palette : snapshot.palette.data();
    const int ground = world.ground_layer();
    const BgLayer& g = scene.layers[static_cast<std::size_t>(ground)];
    // Only a layer the PPU draws behind the ground can be what lies below it.
    const auto lies_below = [&](int bg) {
        const BgLayer& l = scene.layers[static_cast<std::size_t>(bg)];
        return l.enabled && !l.blended && !world.world_layer(bg) && (l.priority > g.priority || (l.priority == g.priority && bg > ground));
    };
    // Of what is on screen only those layers and the tiles they show: the maps of the
    // others change with every step he takes.
    std::uint64_t key = hash_bytes(pal, 512, static_cast<std::uint64_t>(ground));
    for (int bg = 0; bg < 4; ++bg) {
        if (!lies_below(bg)) continue;
        const BgLayer& l = scene.layers[static_cast<std::size_t>(bg)];
        key ^= static_cast<std::uint64_t>(bg + 1) ^ (static_cast<std::uint64_t>(l.char_base) << 8) ^
               (l.color256 ? 1u << 30 : 0u);
        const auto& fl = scene.memory.layers[static_cast<std::size_t>(bg)];
        if (fl.valid && fl.parallax && snapshot.rom && !fl.map_chunks.empty()) {
            // The window scrolls every step. Only the cartridge resource and
            // the tile graphics change the mesh built from the full block.
            key = hash_bytes(&fl.resource, sizeof(fl.resource), key);
        } else {
            key = hash_bytes(l.entries.data(), sizeof(l.entries), key);
        }
    }
    if (key == land->key && land->key != 0 && hash_blocks(snapshot, land->read) == land->graphics) {
        const BgLayer& l = scene.layers[static_cast<std::size_t>(std::max(land->bg, 0))];
        land->scroll_x = l.scroll_x;
        land->scroll_y = l.scroll_y;
        return;
    }
    ParallaxLand out;
    out.key = key;
    for (int bg = 0; bg < 4; ++bg) {
        if (!lies_below(bg)) continue;
        const BgLayer& l = scene.layers[static_cast<std::size_t>(bg)];
        if (coastal_town(l, scene.memory.layers[static_cast<std::size_t>(bg)], snapshot, pal, &out.read)) {
            out.bg = bg;
            out.vista = VistaKind::CoastalCity;
            break;
        }
        // The streamed window can shrink to 130 painted tiles as the
        // foreground masks the valley. Sample a complete cartridge block
        // for the relief so the same horizon survives scrolling.
        BgLayer source = l;
        const auto& fl = scene.memory.layers[static_cast<std::size_t>(bg)];
        if (fl.valid && fl.parallax && snapshot.rom) {
            FieldChunk chunk{};
            int best = 0;
            std::size_t at_chunk = 0;
            for (std::size_t c = 0; c < fl.map_chunks.size(); ++c) {
                const auto address = fl.map_chunks[c];
                if (!address || !decode_field_chunk(snapshot.rom, snapshot.rom_size, address, &chunk)) continue;
                const int used = static_cast<int>(std::count_if(chunk.begin(), chunk.end(),
                                                                [](auto e) { return e != 0; }));
                if (used > best) {
                    source.entries = chunk;
                    best = used;
                    source.filled = used;
                    at_chunk = c;
                }
            }
            // The sky over it is the foot of the block above, which the ring buffer shows in its
            // last rows (map 2/5).
            const auto cols = static_cast<std::size_t>(std::max(fl.map_cols, 1));
            if (at_chunk >= cols && fl.map_chunks[at_chunk - cols] != 0 &&
                decode_field_chunk(snapshot.rom, snapshot.rom_size, fl.map_chunks[at_chunk - cols], &chunk)) {
                constexpr int kMostRows = 8;
                for (int row = kMapTiles - 1; row >= kMapTiles - kMostRows; --row) {
                    const auto first = chunk.begin() + row * kMapTiles, last = first + kMapTiles;
                    if (std::find(first, last, 0) != last) break;
                    std::copy(first, last, source.entries.begin() + row * kMapTiles);
                }
            }
        }
        if (source.filled < 120) continue;
        std::vector<std::uint8_t> rgba, hole;
        decode_layer(source, snapshot, pal, &rgba, &hole, &out.read);
        int land_px = 0, foliage = 0, drawn = 0, blue = 0, white = 0;
        for (std::size_t i = 0; i < hole.size(); ++i) {
            if (hole[i]) continue;
            ++drawn;
            const auto* rgb = &rgba[i * 4u];
            const Px k = classify(rgb);
            blue += k == Px::Blue;
            white += k == Px::White;
            foliage += k == Px::Foliage;
            land_px += (k == Px::Foliage || k == Px::Earth) ? 1 : 0;
        }
        // A cloud field is blue with white banks covering 16–22% of
        // the cartridge block. The violet machinery has <2% white.
        if (drawn == kN * kN && blue + white == drawn && white * 10 > drawn && blue > white) {
            out.clouds = true;
            break;
        }
        // Sky, cloud and space backdrops are mostly blue, white or black;
        // a valley panorama is 70% foliage and earth.
        if (drawn < kN * kN / 4 || land_px * 2 < drawn) continue;
        out.bg = bg;
        if (has_horizon(rgba, hole)) {
            // In the full blocks the canyon has under 2% foliage, the
            // autumn valley over 25% and the summer valley over 65%.
            out.vista = foliage * 10 < drawn ? VistaKind::Canyon :
                        foliage * 2 < drawn ? VistaKind::AutumnValley : VistaKind::Valley;
            break;
        }
        const int period_v = find_period(rgba, hole, true);
        const int period_h = find_period(rgba, hole, false);
        fill_holes(period_v, period_h, &rgba, hole);
        out.scroll_x = l.scroll_x;
        out.scroll_y = l.scroll_y;
        out.rgba = std::move(rgba);
        solve_heights(&out);
        // Keep the full-resolution canopy texture. At this
        // distance, one relief step per 2x2 texels preserves its contours
        // while avoiding four independently tessellated walls per texel.
        for (int y = 0; y < kN; y += 2) {
            for (int x = 0; x < kN; x += 2) {
                const int sum = out.height[at(x, y)] + out.height[at(x + 1, y)] +
                                out.height[at(x, y + 1)] + out.height[at(x + 1, y + 1)];
                for (int i = 0; i < 4; ++i) {
                    out.height[at(x + i % 2, y + i / 2)] = static_cast<std::int16_t>((sum + 2) / 4);
                }
            }
        }
        out.hash = hash_bytes(out.rgba.data(), out.rgba.size(),
                              hash_bytes(out.height.data(), out.height.size() * sizeof(std::int16_t)));
        break;
    }
    out.graphics = hash_blocks(snapshot, out.read);
    *land = std::move(out);
}

void build_parallax_relief(const ParallaxLand& land, std::vector<Vertex>* out) {
    out->clear();
    if (!land.active() || land.height.size() != static_cast<std::size_t>(kN * kN)) return;
    const auto top_of = [&land](int x, int y) { return static_cast<int>(land.height[at(x, y)]); };
    const float s = kReliefScale;
    const auto tc = [](float texel) { return texel / static_cast<float>(kN); };
    auto quad = [out](const Vec3& a, const Vec3& b, const Vec3& c, const Vec3& d, float ua, float va,
                      float ub, float vb, float uc, float vc, float ud, float vd, float shade) {
        out->push_back({a.x, a.y, a.z, ua, va, shade});
        out->push_back({b.x, b.y, b.z, ub, vb, shade});
        out->push_back({c.x, c.y, c.z, uc, vc, shade});
        out->push_back({a.x, a.y, a.z, ua, va, shade});
        out->push_back({c.x, c.y, c.z, uc, vc, shade});
        out->push_back({d.x, d.y, d.z, ud, vd, shade});
    };
    const auto fz = [s](int y) { return static_cast<float>(y) * s; };

    // Tops: runs of one height along a row, textured with the art itself.
    for (int y = 0; y < kN; ++y) {
        const float v0 = tc(static_cast<float>(y)), v1 = v0 + tc(1.0f);
        int x0 = 0;
        while (x0 < kN) {
            const int h = top_of(x0, y);
            int x1 = x0 + 1;
            while (x1 < kN && top_of(x1, y) == h) ++x1;
            const float top = static_cast<float>(h) * s;
            const float ax = static_cast<float>(x0), bx = static_cast<float>(x1);
            quad({ax * s, top, fz(y)}, {bx * s, top, fz(y)}, {bx * s, top, fz(y + 1)}, {ax * s, top, fz(y + 1)},
                 tc(ax), v0, tc(bx), v0, tc(bx), v1, tc(ax), v1, 1.0f);
            x0 = x1;
        }
    }
    // Upright faces between neighbours of different heights, painted with the
    // taller column's edge pixel and merged along the edge while the pair of
    // heights holds. Faces across the copy's own east edge are included, so
    // copies side by side meet; the south edge closes against the next rows.
    for (int x = 0; x < kN; ++x) {
        int ya = 0;
        while (ya < kN) {
            const int a = top_of(x, ya), b = top_of(x + 1, ya);
            int yb = ya + 1;
            while (yb < kN && top_of(x, yb) == a && top_of(x + 1, yb) == b) {
                ++yb;
            }
            if (a != b) {
                const float u = tc(static_cast<float>(a > b ? x : x + 1) + 0.5f);
                const float wx = static_cast<float>(x + 1) * s;
                const float lo = static_cast<float>(std::min(a, b)) * s, hi = static_cast<float>(std::max(a, b)) * s;
                const float v0 = tc(static_cast<float>(ya));
                const float v1 = tc(static_cast<float>(yb));
                quad({wx, lo, fz(ya)}, {wx, lo, fz(yb)}, {wx, hi, fz(yb)}, {wx, hi, fz(ya)}, u, v0, u, v1, u, v1, u, v0,
                     0.86f);
            }
            ya = yb;
        }
    }
    for (int y = 0; y < kN; ++y) {
        int xa = 0;
        while (xa < kN) {
            const int a = top_of(xa, y), b = top_of(xa, y + 1);
            int xb = xa + 1;
            while (xb < kN && top_of(xb, y) == a && top_of(xb, y + 1) == b) ++xb;
            if (a != b) {
                const int tall = a > b ? y : y + 1;
                const float v = tc(static_cast<float>(tall & (kN - 1)) + 0.5f);
                const float wz = fz(y + 1);
                const float lo = static_cast<float>(std::min(a, b)) * s, hi = static_cast<float>(std::max(a, b)) * s;
                const float ax = static_cast<float>(xa), bx = static_cast<float>(xb);
                quad({ax * s, lo, wz}, {bx * s, lo, wz}, {bx * s, hi, wz}, {ax * s, hi, wz}, tc(ax), v, tc(bx), v,
                     tc(bx), v, tc(ax), v, 0.92f);
            }
            xa = xb;
        }
    }
}

}  // namespace log2v
