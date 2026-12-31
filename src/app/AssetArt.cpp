#include "app/AssetArt.h"

#include "core/Path.h"

#include <algorithm>
#include <array>
#include <bitset>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <map>
#include <set>
#include <sstream>
#include <vector>

#include "assets/Signature.h"
#include "core/Png.h"
#include "gba/Decode.h"
#include "gba/FieldAreas.h"
#include "gba/FieldPalette.h"
#include "scene/WorldMap.h"

namespace log2v {
namespace {

struct Anchor {
    std::uint64_t sig = 0;
    int dx = 0, dy = 0;
};

struct Query {
    bool light = false;
    int frame = 0;
    int minimum = 0, x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    std::vector<Anchor> anchors;
};

constexpr int kArtTiles = 64 * 1024 / 64;  // 8bpp tiles in the field char block
using TilePixels = std::array<std::array<std::uint8_t, 256>, kArtTiles>;
using TileSigs = std::array<std::uint64_t, kArtTiles>;

bool parse_query(const std::string& str, Query* query) {
    std::istringstream input(str);
    if (str.starts_with("light ") || str.starts_with("frame ")) {
        std::string layer;
        if (!(input >> layer >> query->frame) || query->frame < 0) return false;
        query->light = layer == "light";
    }
    if (!(input >> query->minimum >> query->x0 >> query->y0 >> query->x1 >> query->y1) ||
        query->minimum <= 0 || query->x0 > query->x1 || query->y0 > query->y1 ||
        query->x0 < -256 || query->y0 < -256 || query->x1 > 256 || query->y1 > 256) return false;
    std::string signature;
    Anchor anchor;
    while (input >> signature) {
        if (!parse_signature(signature, &anchor.sig) || !(input >> anchor.dx >> anchor.dy)) return false;
        if (anchor.dx < -256 || anchor.dx > 256 || anchor.dy < -256 || anchor.dy > 256) return false;
        query->anchors.push_back(anchor);
    }
    return query->minimum <= static_cast<int>(query->anchors.size());
}

TileSigs decode_tiles(const std::array<std::uint8_t, 64 * 1024>& vram, const std::uint8_t* palette,
                      TilePixels* pixels) {
    TileSigs sigs{};
    for (int tile = 0; tile < kArtTiles; ++tile) {
        auto& rgba = (*pixels)[tile];
        for (int y = 0; y < 8; ++y) {
            for (int x = 0; x < 8; ++x) {
                const RgbaColor c = sample_bg_tile(vram.data(), palette, 0, tile, true, x, y);
                const int i = (y * 8 + x) * 4;
                rgba[i] = c.r;
                rgba[i + 1] = c.g;
                rgba[i + 2] = c.b;
                rgba[i + 3] = c.a;
            }
        }
        sigs[tile] = pixel_signature(rgba.data(), 8, 8);
    }
    return sigs;
}

struct AnimatedTile {
    std::uint64_t sig;
    std::array<std::uint8_t, 256> rgba;
};

using ExtraTiles = std::array<std::vector<AnimatedTile>, kArtTiles>;

std::vector<std::uint8_t> crop_art(const WorldMap& world, const TilePixels& pixels,
                                   const ExtraTiles& extra, const Query& query,
                                   int x0, int y0, int x1, int y1) {
    const int width = (x1 - x0 + 1) * 8, height = (y1 - y0 + 1) * 8;
    std::vector<std::uint8_t> result(static_cast<std::size_t>(width) * height * 4, 0);
    std::array<int, 4> layers = {3, 2, 1, 0};
    // PPU priority wins over layer index; the smaller BG index wins a tie.
    std::stable_sort(layers.begin(), layers.end(), [&](int a, int b) {
        return world.bg_priority(a) > world.bg_priority(b);
    });
    for (int bg : layers) {
        if (!world.world_layer(bg) || world.light_layer(bg) != query.light) continue;
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                const WorldCell* cell = world.cell(x, y);
                if (!cell || !cell->entry[bg]) continue;
                const std::uint16_t entry = cell->entry[bg];
                const auto slot = entry & 0x3ff;
                const auto& frames = extra[slot];
                const auto frame = static_cast<std::size_t>(query.frame) % (frames.size() + 1);
                const auto& rgba = frame == 0 ? pixels[slot] : frames[frame - 1].rgba;
                for (int py = 0; py < 8; ++py) {
                    for (int px = 0; px < 8; ++px) {
                        const int sx = entry & 0x400 ? 7 - px : px;
                        const int sy = entry & 0x800 ? 7 - py : py;
                        const auto* src = rgba.data() + (sy * 8 + sx) * 4;
                        if (!src[3]) continue;
                        auto* dst = result.data() + ((y - y0) * 8 + py) * width * 4 + ((x - x0) * 8 + px) * 4;
                        std::copy_n(src, 4, dst);
                    }
                }
            }
        }
    }
    return result;
}

struct Match {
    int query = -1, width = 0, height = 0;
    int region = 0, sub = 0, variant = 0;
    float quality = 0, coverage = 0;
    std::vector<std::uint8_t> pixels;
};

void decode_anim_tiles(const std::vector<AreaTileAnim>& anims, const std::uint8_t* palette,
                      ExtraTiles* extra, std::set<std::uint64_t>* available) {
    for (const AreaTileAnim& seq : anims) {
        for (std::size_t fi = 1; fi < seq.frames.size(); ++fi) {
            const auto& tiles = seq.frames[fi].pixels;
            for (std::uint16_t t = 0; t < seq.ntiles; ++t) {
                const int slot = static_cast<int>(seq.vram_slot + t);
                if (slot >= kArtTiles || static_cast<std::size_t>(t + 1) * 64u > tiles.size()) continue;
                std::array<std::uint8_t, 256> rgba{};
                for (int y = 0; y < 8; ++y) {
                    for (int x = 0; x < 8; ++x) {
                        const RgbaColor c = sample_bg_tile(tiles.data(), palette, 0, t, true, x, y);
                        const int i = (y * 8 + x) * 4;
                        rgba[i] = c.r;
                        rgba[i + 1] = c.g;
                        rgba[i + 2] = c.b;
                        rgba[i + 3] = c.a;
                    }
                }
                const std::uint64_t sig = pixel_signature(rgba.data(), 8, 8);
                (*extra)[slot].push_back({sig, rgba});
                available->insert(sig);
            }
        }
    }
}

void find_matches(const AreaSpec& area, const WorldMap& world, const TileSigs& sigs,
                  const ExtraTiles& extra_tiles, const TilePixels& pixels,
                  const Query& query, int query_index, Match* best) {
    std::map<std::uint64_t, std::vector<Anchor>> by_sig;
    for (const Anchor& anchor : query.anchors) by_sig[anchor.sig].push_back(anchor);
    std::map<std::pair<int, int>, int> votes;
    const int tw = area.map_w / 8, th = area.map_h / 8;
    for (int y = 0; y < th; ++y) {
        for (int x = 0; x < tw; ++x) {
            const WorldCell* cell = world.cell(x, y);
            if (!cell) continue;
            std::set<std::uint64_t> seen;
            auto vote_sig = [&](std::uint64_t sig) {
                const auto it = by_sig.find(sig);
                if (it == by_sig.end() || !seen.insert(sig).second) return;
                for (const Anchor& anchor : it->second) ++votes[{x - anchor.dx, y - anchor.dy}];
            };
            for (int bg = 0; bg < 4; ++bg) {
                if (!world.world_layer(bg) || world.light_layer(bg) != query.light || !cell->entry[bg]) continue;
                const int tid = cell->entry[bg] & 0x3ff;
                vote_sig(sigs[tid]);
                for (const auto& alt : extra_tiles[tid]) vote_sig(alt.sig);
            }
        }
    }
    for (const auto& [pos, count] : votes) {
        if (count < query.minimum) continue;
        const int x0 = pos.first + query.x0, y0 = pos.second + query.y0;
        const int x1 = pos.first + query.x1, y1 = pos.second + query.y1;
        const int cx0 = std::max(0, x0), cy0 = std::max(0, y0);
        const int cx1 = std::min(tw - 1, x1), cy1 = std::min(th - 1, y1);
        if (cx0 > cx1 || cy0 > cy1) continue;
        const float quality = static_cast<float>(count) / static_cast<float>(query.anchors.size());
        const float coverage = static_cast<float>((cx1 - cx0 + 1) * (cy1 - cy0 + 1)) /
                               static_cast<float>((x1 - x0 + 1) * (y1 - y0 + 1));
        if (quality < best->quality || (quality == best->quality && coverage <= best->coverage)) continue;
        best->query = query_index;
        best->quality = quality;
        best->coverage = coverage;
        best->width = (cx1 - cx0 + 1) * 8;
        best->height = (cy1 - cy0 + 1) * 8;
        best->region = area.region;
        best->sub = area.sub;
        best->variant = area.variant;
        best->pixels = crop_art(world, pixels, extra_tiles, query, cx0, cy0, cx1, cy1);
        if (quality >= 1.0f && coverage >= 1.0f) return;
    }
}

}  // namespace

int run_asset_art(const std::string& rom_path, const std::string& out_path,
                  const std::vector<std::string>& queries) {
    std::vector<Query> parsed;
    for (const auto& str : queries) {
        Query query;
        if (!parse_query(str, &query)) return 2;
        parsed.push_back(std::move(query));
    }
    if (out_path.empty()) return 2;
    std::ifstream input(fs_path(rom_path), std::ios::binary);
    const std::vector<std::uint8_t> rom((std::istreambuf_iterator<char>(input)), std::istreambuf_iterator<char>());
    std::size_t bg_offset = 0, obj_offset = 0;
    FieldAreaIndex index;
    if (!find_rom_field_palette(rom.data(), rom.size(), &bg_offset, &obj_offset) ||
        !index.init(rom.data(), rom.size())) return 1;
    // Script-toggled effects can be disabled on an unvisited map. A light
    // reference explicitly requests that artwork even when the game hides it.
    const bool include_light = std::any_of(parsed.begin(), parsed.end(), [](const Query& q) { return q.light; });
    Match best;
    for (const AreaSpec& area : index.areas()) {
        std::array<std::uint8_t, 64 * 1024> vram{};
        std::bitset<kArtTiles> animated;
        std::vector<AreaTileAnim> anims;
        if (!index.decode_tileset(area, &vram, &animated, &anims)) continue;
        TilePixels pixels{};
        const TileSigs sigs = decode_tiles(vram, rom.data() + bg_offset, &pixels);
        std::set<std::uint64_t> available(sigs.begin(), sigs.end());
        ExtraTiles extra_tiles{};
        decode_anim_tiles(anims, rom.data() + bg_offset, &extra_tiles, &available);
        WorldMap world;
        bool loaded = false;
        for (std::size_t i = 0; i < parsed.size(); ++i) {
            const Query& query = parsed[i];
            const auto possible = std::count_if(query.anchors.begin(), query.anchors.end(), [&](const Anchor& a) {
                return available.count(a.sig) != 0;
            });
            if (possible < query.minimum) continue;
            if (!loaded) {
                loaded = world.load_from_rom(area, index, {.edge_fill = false, .bg_mask = static_cast<std::uint8_t>(include_light ? 0x0F : 0xFF)});
                if (!loaded) break;
            }
            find_matches(area, world, sigs, extra_tiles, pixels, query, static_cast<int>(i), &best);
            if (best.quality >= 1.0f && best.coverage >= 1.0f) break;
        }
        if (best.quality >= 1.0f && best.coverage >= 1.0f) break;
    }
    if (best.query < 0 || !write_png(out_path, best.pixels.data(), best.width, best.height, false, true)) return 1;
    std::printf("%d %d/%d/%d\n", best.query, best.region, best.sub, best.variant);
    return 0;
}

}  // namespace log2v
