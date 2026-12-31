// Terrain geometry emission for build_terrain(): relief extrusion, columns,
// light/water layers, cards, eaves, and procedural tree pictures.
// Grid preparation lives in TerrainGrid.cpp.
#include "voxel/Terrain.h"
#include "voxel/TerrainInternal.h"

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <unordered_set>
#include <utility>
#include <vector>

#include "core/Env.h"

static_assert(log2v::kBgTiles == 1024, "TerrainMesh::tiles_read holds one bit per BG tile");

namespace log2v {
namespace detail {

void push_quad(std::vector<TileVertex>& out, const TileVertex& a, const TileVertex& b,
               const TileVertex& c, const TileVertex& d, bool flip) {
    if (!flip) {
        out.push_back(a); out.push_back(b); out.push_back(c);
        out.push_back(a); out.push_back(c); out.push_back(d);
    } else {
        out.push_back(b); out.push_back(c); out.push_back(d);
        out.push_back(b); out.push_back(d); out.push_back(a);
    }
}

void push_side(std::vector<TileVertex>& out, Side side, float x0, float z0, float yb,
               float yt_l, float yt_r, float outward, std::uint16_t entry, bool opaque,
               float shade_bottom, float shade_top, float fade, bool solid,
               bool building) {
    const float x1 = x0 + kCell, z1 = z0 + kCell;
    const UvRect uv = uv_of(entry);
    const float layer = (solid ? solid_layer_of(entry) : layer_of(entry, opaque)) +
                        (building ? kBuildingLayer : 0.0f);
    TileVertex bl, br, tr, tl;
    switch (side) {
        case Side::South: {
            const float z = z1 + outward;
            bl = {x0, yb, z, uv.u0, uv.v1, layer, shade_bottom};
            br = {x1, yb, z, uv.u1, uv.v1, layer, shade_bottom};
            tr = {x1, yt_r, z, uv.u1, uv.v0, layer, shade_top};
            tl = {x0, yt_l, z, uv.u0, uv.v0, layer, shade_top};
            break;
        }
        case Side::North: {
            const float z = z0 - outward;
            bl = {x1, yb, z, uv.u0, uv.v1, layer, shade_bottom};
            br = {x0, yb, z, uv.u1, uv.v1, layer, shade_bottom};
            tr = {x0, yt_r, z, uv.u1, uv.v0, layer, shade_top};
            tl = {x1, yt_l, z, uv.u0, uv.v0, layer, shade_top};
            break;
        }
        case Side::East: {
            const float x = x1 + outward;
            bl = {x, yb, z1, uv.u0, uv.v1, layer, shade_bottom};
            br = {x, yb, z0, uv.u1, uv.v1, layer, shade_bottom};
            tr = {x, yt_r, z0, uv.u1, uv.v0, layer, shade_top};
            tl = {x, yt_l, z1, uv.u0, uv.v0, layer, shade_top};
            break;
        }
        case Side::West: {
            const float x = x0 - outward;
            bl = {x, yb, z0, uv.u0, uv.v1, layer, shade_bottom};
            br = {x, yb, z1, uv.u1, uv.v1, layer, shade_bottom};
            tr = {x, yt_r, z1, uv.u1, uv.v0, layer, shade_top};
            tl = {x, yt_l, z0, uv.u0, uv.v0, layer, shade_top};
            break;
        }
    }
    bl.fade = br.fade = tr.fade = tl.fade = fade;
    push_quad(out, bl, br, tr, tl);
}

void push_side(std::vector<TileVertex>& out, Side side, float x0, float z0, float yb,
               float yt, float outward, std::uint16_t entry, bool opaque,
               float shade_bottom, float shade_top, float fade, bool solid,
               bool building) {
    push_side(out, side, x0, z0, yb, yt, yt, outward, entry, opaque, shade_bottom, shade_top,
              fade, solid, building);
}

float art_fade(const TerrainBuildCtx& ctx, int ax, int ay) {
    if (ax < 0 || ay < 0 || ax >= ctx.w || ay >= ctx.h) return 0.0f;
    return static_cast<float>(ctx.hm.frontier(ctx.x0 + ax, ctx.y0 + ay)) /
           static_cast<float>(HeightModel::kFrontierTiles);
}

}  // namespace detail

namespace {

using detail::art_fade;
using detail::emit_columns;
using detail::GridCell;
using detail::kCell;
using detail::layer_of;
using detail::push_quad;
using detail::push_side;
using detail::Side;
using detail::TerrainBuildCtx;
using detail::TerrainCard;
using detail::uv_of;

void emit_cards_and_eaves(TerrainBuildCtx& ctx) {
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h, gh = ctx.gh;
    const TerrainConfig& cfg = ctx.cfg;
    std::vector<TileVertex>& v = ctx.out->vertices;
    for (const TerrainCard& c : ctx.cards) {
        if (ctx.cave()) break;  // its rock is sculpted, and its openings in it
        const WorldCell* cell = ctx.art[c.y * w + c.x];
        if (!cell || c.gz < 0 || c.gz >= gh) continue;
        const int lod = std::max(std::abs(x0 + c.x - ctx.focus_x), std::abs(y0 + c.y - ctx.focus_y));
        if (lod > cfg.mesh_radius) continue;
        const float fade = art_fade(ctx, c.x, c.y);
        const float fx = static_cast<float>(c.x) * kCell;
        const float fz = static_cast<float>(c.gz) * kCell;
        const float yb = static_cast<float>(c.level) * kCell;
        if (c.lintel) {
            // A cave wall's recessed rock notch is sculpted in 3D behind it; never hang
            // a flat 2D plaster doorway lintel made of cave-wall tiles across it.
            if (ctx.use_cliffs) {
                const std::int16_t lk = ctx.cell_cliff_kit(cell);
                if (lk >= 0 && ctx.is_cave_kit(lk)) continue;
            }
            const std::uint16_t ge = cell->entry[ctx.ground];
            if (!c.cap_only) {
                if (ge) {
                    push_side(v, Side::South, fx, fz, yb, yb + kCell, 0.0f, ge, true,
                              cfg.face_art_shade, cfg.face_art_shade, fade);
                    push_side(v, Side::North, fx, fz, yb, yb + kCell, 0.0f, ge, true,
                              cfg.north_shade, cfg.north_shade, fade);
                }
                float outward = cfg.face_offset;
                for (const int bg : ctx.wall_layers) {
                    const std::uint16_t e = cell->entry[bg];
                    if (!e) continue;
                    push_side(v, Side::South, fx, fz, yb, yb + kCell, outward, e, false,
                              cfg.face_art_shade, cfg.face_art_shade, fade);
                    outward += cfg.face_offset;
                }
                for (const int bg : ctx.light_layers) {
                    const std::uint16_t e = cell->entry[bg];
                    if (!e || ctx.world.ground_light_layer(bg) || of_a_lamp(ctx, c.y * ctx.w + c.x, e)) continue;
                    push_side(ctx.out->light, Side::South, fx, fz, yb, yb + kCell, outward, e, false, 1.0f, 1.0f, fade);
                }
            }
            if (c.cap) {
                const float fy = c.cap_only ? yb : yb + kCell;
                const float s = cfg.top_shade;
                if (!c.cap_only && ge) {
                    const UvRect uv = uv_of(ge);
                    const float layer = layer_of(ge, true);
                    push_quad(v, TileVertex{fx, fy, fz, uv.u0, uv.v0, layer, s, fade},
                              TileVertex{fx + kCell, fy, fz, uv.u1, uv.v0, layer, s, fade},
                              TileVertex{fx + kCell, fy, fz + kCell, uv.u1, uv.v1, layer, s, fade},
                              TileVertex{fx, fy, fz + kCell, uv.u0, uv.v1, layer, s, fade});
                }
                float top_off = c.cap_only ? 0.0f : cfg.face_offset;
                for (const int bg : ctx.wall_layers) {
                    const std::uint16_t e = cell->entry[bg];
                    if (!e || (c.cap_only && (ctx.over_mask & (1u << bg)) == 0)) continue;
                    const UvRect uv = uv_of(e);
                    const float layer = layer_of(e, c.cap_only);
                    push_quad(v, TileVertex{fx, fy + top_off, fz, uv.u0, uv.v0, layer, s, fade},
                              TileVertex{fx + kCell, fy + top_off, fz, uv.u1, uv.v0, layer, s, fade},
                              TileVertex{fx + kCell, fy + top_off, fz + kCell, uv.u1, uv.v1, layer, s, fade},
                              TileVertex{fx, fy + top_off, fz + kCell, uv.u0, uv.v1, layer, s, fade});
                    top_off += cfg.face_offset;
                }
            }
            if (c.bottom && ge) {
                const UvRect uv = uv_of(ge);
                const float layer = layer_of(ge, true);
                const float s = cfg.north_shade * 0.7f;
                push_quad(v, TileVertex{fx, yb, fz + kCell, uv.u0, uv.v1, layer, s, fade},
                          TileVertex{fx + kCell, yb, fz + kCell, uv.u1, uv.v1, layer, s, fade},
                          TileVertex{fx + kCell, yb, fz, uv.u1, uv.v0, layer, s, fade},
                          TileVertex{fx, yb, fz, uv.u0, uv.v0, layer, s, fade});
            }
            continue;
        }
        float outward = cfg.face_offset;
        for (const int bg : ctx.wall_layers) {
            const std::uint16_t e = cell->entry[bg];
            if (!e) continue;
            push_side(v, Side::South, fx, fz, yb, yb + kCell, outward, e, false,
                      cfg.face_art_shade, cfg.face_art_shade, fade);
            outward += cfg.face_offset;
        }
    }
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            const ArtCell& a = ctx.hm.at(x0 + x, y0 + y);
            const WorldCell* cell = ctx.art[y * w + x];
            if (a.eave == ArtCell::NoEave || !cell) continue;
            const int lod = std::max(std::abs(x0 + x - ctx.focus_x), std::abs(y0 + y - ctx.focus_y));
            if (lod > cfg.mesh_radius) continue;
            const int level = a.eave_lift;
            const int gz = y + level - a.ground - (a.eave == ArtCell::EaveRiser ? 1 : 0);
            if (gz < 0 || gz >= gh) continue;
            const float fade = art_fade(ctx, x, y);
            const float fx = static_cast<float>(x) * kCell, fz = static_cast<float>(gz) * kCell;
            float outward = cfg.face_offset;
            for (const int bg : ctx.wall_layers) {
                const std::uint16_t e = cell->entry[bg];
                if (!e || (a.eave_layers & (1u << bg)) == 0) continue;
                if (a.eave == ArtCell::EaveRiser) {
                    const float yb = static_cast<float>(level - 1) * kCell;
                    push_side(v, Side::South, fx, fz, yb, yb + kCell, outward, e, false,
                              cfg.face_art_shade, cfg.face_art_shade, fade);
                } else {
                    const UvRect uv = uv_of(e);
                    const float layer = layer_of(e, false);
                    const float fy = static_cast<float>(level) * kCell + outward;
                    const float s = cfg.top_shade;
                    push_quad(v, TileVertex{fx, fy, fz, uv.u0, uv.v0, layer, s, fade},
                              TileVertex{fx + kCell, fy, fz, uv.u1, uv.v0, layer, s, fade},
                              TileVertex{fx + kCell, fy, fz + kCell, uv.u1, uv.v1, layer, s, fade},
                              TileVertex{fx, fy, fz + kCell, uv.u0, uv.v1, layer, s, fade});
                }
                outward += cfg.face_offset;
            }
        }
    }
}

void emit_tree_pictures(TerrainBuildCtx& ctx) {
    const std::vector<TreeProp>& trees = ctx.hm.trees();
    if (ctx.tree_models) ctx.tree_models->begin();
    std::vector<std::uint32_t> ground_colours;
    auto rgb_at = [](const std::uint8_t* p) {
        return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
               (static_cast<std::uint32_t>(p[2]) << 16);
    };
    std::vector<std::uint16_t> key_tiles;
    const int x0 = ctx.x0, y0 = ctx.y0, w = ctx.w, h = ctx.h;
    for (int t = 0; ctx.tree_models && ctx.tile_rgba && t < static_cast<int>(trees.size()); ++t) {
        if (ctx.skip_trees && static_cast<std::size_t>(t) < ctx.skip_trees->size() &&
            (*ctx.skip_trees)[static_cast<std::size_t>(t)]) {
            continue;
        }
        const TreeProp& tree = trees[static_cast<std::size_t>(t)];
        const int tx0 = tree.x_min - x0, ty0 = tree.y_min - y0;
        const int tw = tree.x_max - tree.x_min + 1, th = tree.foot - tree.y_min;
        if (tw <= 0 || th <= 0) continue;
        const int lod = std::max(std::abs((tree.x_min + tree.x_max) / 2 - ctx.focus_x),
                                 std::abs(tree.foot - 1 - ctx.focus_y));
        if (lod > ctx.cfg.mesh_radius) continue;
        if (tree.x_min <= x0 || tree.x_max >= x0 + w - 1 || tree.y_min <= y0 || tree.foot >= y0 + h) {
            continue;
        }
        const std::uint16_t plain = tree.plain_ground ? tree.plain_ground : ctx.out->filler_entry;
        const int floor_abs = tree.floor + ctx.hm.base();
        TreeKey key;
        key.add(tree.x_min); key.add(tree.x_max); key.add(tree.y_min); key.add(tree.foot);
        key.add(floor_abs); key.add(tree.crown_x); key.add(tree.crown_y);
        key.add(tree.crown_radius); key.add(tree.crown_end); key.add(ctx.ground);
        key.add(ctx.hm.planned());
        ground_colours.clear();
        if (plain) {
            const std::uint8_t* rgba = ctx.tile_px(plain);
            for (int p = 0; p < 64; ++p) {
                if (rgba[p * 4 + 3] == 0) continue;
                const std::uint32_t c = rgb_at(rgba + p * 4);
                if (std::find(ground_colours.begin(), ground_colours.end(), c) == ground_colours.end()) {
                    ground_colours.push_back(c);
                }
            }
            std::sort(ground_colours.begin(), ground_colours.end());
        }
        for (const std::uint32_t c : ground_colours) key.add(c);
        key_tiles.clear();
        float fade = 0.0f;
        for (int ty = 0; ty < th; ++ty) {
            for (int tx = 0; tx < tw; ++tx) {
                const int ax = tx0 + tx, ay = ty0 + ty;
                const ArtCell& a = ctx.hm.at(x0 + ax, y0 + ay);
                const WorldCell* cell = ctx.art[ay * w + ax];
                const bool mine = a.tree == t && cell;
                key.add(mine);
                if (!mine) continue;
                fade = std::max(fade, art_fade(ctx, ax, ay));
                key.add(a.tree_layers);
                key.add(a.tree_stem);
                for (int bg = 0; bg < 4; ++bg) {
                    const std::uint16_t e = cell->entry[bg];
                    if ((a.tree_layers & (1u << bg)) == 0 || !e || ctx.is_animated(e)) continue;
                    key.add(e);
                    key_tiles.push_back(static_cast<std::uint16_t>(e & 0x3FFu));
                }
            }
        }
        std::sort(key_tiles.begin(), key_tiles.end());
        key_tiles.erase(std::unique(key_tiles.begin(), key_tiles.end()), key_tiles.end());
        for (const std::uint16_t tile : key_tiles) key.bytes(ctx.tile_px(tile), 256);
        fade = std::round(fade * 16.0f) / 16.0f;
        if (fade <= 0.0f) continue;
        if (ctx.tree_models->use(key.h, fade)) continue;

        TreePicture pic;
        pic.w = tw * 8;
        pic.h = th * 8;
        pic.px.assign(static_cast<std::size_t>(pic.w * pic.h), TreePixel{});
        pic.x0 = static_cast<float>(tree.x_min) * kCell;
        pic.floor_y = static_cast<float>(floor_abs) * kCell;
        pic.foot_z = static_cast<float>(tree.foot + ctx.hm.depth_shift(tree.floor)) * kCell;
        pic.fade = fade;
        for (int ty = 0; ty < th; ++ty) {
            for (int tx = 0; tx < tw; ++tx) {
                const int ax = tx0 + tx, ay = ty0 + ty;
                const ArtCell& a = ctx.hm.at(x0 + ax, y0 + ay);
                const WorldCell* cell = ctx.art[ay * w + ax];
                if (a.tree != t || !cell) continue;
                for (int bg = 3; bg >= 0; --bg) {
                    const std::uint16_t e = cell->entry[bg];
                    if ((a.tree_layers & (1u << bg)) == 0 || !e || ctx.is_animated(e)) continue;
                    const bool hflip = (e & 0x0400u) != 0, vflip = (e & 0x0800u) != 0;
                    const std::uint8_t* rgba = ctx.tile_px(e);
                    for (int py = 0; py < 8; ++py) {
                        for (int px = 0; px < 8; ++px) {
                            const int sx = hflip ? 7 - px : px, sy = vflip ? 7 - py : py;
                            if (rgba[(sy * 8 + sx) * 4 + 3] == 0) continue;
                            if (bg == ctx.ground &&
                                std::find(ground_colours.begin(), ground_colours.end(),
                                          rgb_at(rgba + (sy * 8 + sx) * 4)) != ground_colours.end()) {
                                continue;
                            }
                            const int ix = tx * 8 + px, iy = ty * 8 + py;
                            if (tree.crown_radius > 0.0f && tree.y_min + ty < tree.crown_end) {
                                const float dx = static_cast<float>(tree.x_min * 8 + ix) + 0.5f - tree.crown_x;
                                const float dy = static_cast<float>(tree.y_min * 8 + iy) + 0.5f - tree.crown_y;
                                if (dx * dx + dy * dy > tree.crown_radius * tree.crown_radius) continue;
                            }
                            pic.px[static_cast<std::size_t>(iy * pic.w + ix)] =
                                TreePixel{e, static_cast<std::uint16_t>(ix), static_cast<std::uint16_t>(iy), a.tree_stem};
                        }
                    }
                }
            }
        }
        ctx.tree_models->add(key.h, pic, ctx.tile_rgba);
    }
    if (ctx.tree_models) ctx.tree_models->end();
}

}  // namespace

void append_water_jet(const WorldMap& world, int tx, int ty, const Vec3& outlet,
                      float height, float reach, TerrainMesh& mesh) {
    // The fountain art has a two-tile-wide strip above the pool. Its first
    // three rows repeat, then a fourth row meets the spray. Test the strip
    // at each mouth, since the bronze castings survive when the pool drains.
    for (int bg = 0; bg < 4; ++bg) {
        if (!world.ground_light_layer(bg)) continue;
        auto entry = [&](int x, int y) -> std::uint16_t {
            const auto* c = world.cell(tx + x, ty + y);
            return c && c->known ? c->entry[bg] : 0;
        };
        bool flowing = true;
        for (int row = 0; row < 3; ++row) {
            if (entry(-1, row) || !entry(0, row) || !entry(1, row) || entry(2, row)) flowing = false;
        }
        if (!flowing) continue;

        const Vec3 start{outlet.x - mesh.origin_x, outlet.y, outlet.z - mesh.origin_z};
        // Sweep a narrowing octagon along the trajectory. The same atlas
        // entries as the GBA feed both sides, so VRAM updates move the
        // highlights without rebuilding terrain or running a second clock.
        constexpr int steps = 18;  // three repeats, two segments per tile
        auto point = [&](int step, int side) {
            const float t = static_cast<float>(step) / steps;
            const Vec3 normal = normalize(Vec3{0, reach, 2 * height * t});
            const float angle = side * (3.14159265f / 4);
            const Vec3 center = start + Vec3{0, -height * t * t, reach * t};
            const float radius = 8 - 3 * t;
            return center + Vec3{radius * std::cos(angle), 0, 0} + normal * (radius * 0.5f * std::sin(angle));
        };
        for (int step = 0; step < steps; ++step) {
            for (int side = 0; side < 8; ++side) {
                const int col = side < 4 ? 1 - side / 2 : (side - 4) / 2;
                const auto e = entry(col, step / 2 % 3);
                const auto uv = uv_of(e);
                auto vertex = [&](int i, int j) {
                    const Vec3 p = point(step + j, side + i);
                    const float u = (side % 2 + i) * 0.5f;
                    const float v = (step % 2 + j) * 0.5f;
                    return TileVertex{p.x, p.y, p.z, std::lerp(uv.u0, uv.u1, side < 4 ? 1 - u : u),
                                      std::lerp(uv.v0, uv.v1, v), layer_of(e, false)};
                };
                push_quad(mesh.vertices, vertex(0, 0), vertex(1, 0), vertex(1, 1), vertex(0, 1));
            }
        }

        // The middle four columns of foam crest over the impact and taper
        // back under the blended pool surface at their outer edges.
        for (int row = 0; row < 3; ++row) {
            for (int col = 0; col < 4; ++col) {
                const auto e = entry(col - 1, row + 4);
                if (!e) continue;
                const auto uv = uv_of(e);
                auto vertex = [&](int i, int j) {
                    const float x = (col + i - 2) * kCell;
                    const float z = (row + j - 1.5f) * kCell;
                    const float crest = std::max(0.0f, 7 - (x * x + z * z) / 24);
                    return TileVertex{start.x + x, start.y - height + crest, start.z + reach + z,
                                      i ? uv.u1 : uv.u0, j ? uv.v1 : uv.v0, layer_of(e, false)};
                };
                push_quad(mesh.vertices, vertex(0, 0), vertex(0, 1), vertex(1, 1), vertex(1, 0));
            }
        }
        break;
    }
}

void build_terrain(const WorldMap& world, const HeightModel& hm,
                   const TerrainConfig& cfg, const std::uint8_t* tile_rgba,
                   int focus_x, int focus_y, TerrainMesh* out, TreeSink* tree_models,
                   const std::bitset<1024>* animated,
                   const std::vector<std::uint8_t>* skip_trees,
                   const std::vector<std::uint16_t>* ground_replace,
                   const std::vector<std::uint8_t>* hide_layers,
                   const std::vector<std::int16_t>* cliff_tile_kit,
                   CliffField* cliff_field,
                   const std::vector<std::uint8_t>* plain_cliffs,
                   const std::vector<CliffKit>* cliff_kits) {
    out->vertices.clear();
    out->light.clear();
    out->shadow_casters.clear();
    out->has_building_walls = false;
    out->grid_w = 0;
    out->grid_h = 0;
    out->surface_top.clear();
    if (cliff_field) {
        cliff_field->w = 0;
        cliff_field->gh = 0;
        cliff_field->cols.clear();
    }
    out->tiles_read.reset();
    out->animated.reset();
    if (animated) out->animated = *animated;

    const auto prof_t0 = std::chrono::steady_clock::now();
    std::vector<std::pair<const char*, std::chrono::steady_clock::time_point>> prof;
    const int x0 = hm.x0(), y0 = hm.y0(), w = hm.width(), h = hm.height();
    if (w <= 0 || h <= 0) return;
    const int gh = h + HeightModel::kMaxLift + 1;
    out->origin_x = x0 * 8;
    out->origin_z = (y0 + hm.base()) * 8;
    out->base_y = static_cast<float>(hm.base()) * kCell;
    out->filler_entry = world.dominant_ground();

    const auto context_for = [&](const HeightModel& heights) {
        TerrainBuildCtx ctx{
            world, heights, cfg, tile_rgba, focus_x, focus_y, out, tree_models,
            skip_trees, ground_replace, hide_layers, cliff_tile_kit, cliff_field,
            x0, y0, w, h, gh, world.ground_layer(), 0,
            {}, {}, {},
            std::vector<const WorldCell*>(static_cast<std::size_t>(w * h), nullptr),
            std::vector<GridCell>(static_cast<std::size_t>(w * gh)),
            {}, {}, {}, {}, {}, {}, {}, {}, {}, false, -1, {},
        };
        if (plain_cliffs && plain_cliffs->size() == static_cast<std::size_t>(w * h)) ctx.plain_cliffs = plain_cliffs;
        ctx.cliff_kits = cliff_kits;
        for (int bg = 3; bg >= 0; --bg) {
            if (bg == ctx.ground || !world.world_layer(bg)) continue;
            if (world.light_layer(bg)) {
                ctx.light_layers.push_back(bg);
            } else if (world.behind_ground(bg)) {
                ctx.under_layers.push_back(bg);
            } else {
                ctx.wall_layers.push_back(bg);
            }
        }
        auto by_ppu_order = [&](int a, int b) {
            const int pa = world.bg_priority(a), pb = world.bg_priority(b);
            return pa != pb ? pa > pb : a > b;
        };
        std::sort(ctx.under_layers.begin(), ctx.under_layers.end(), by_ppu_order);
        std::sort(ctx.wall_layers.begin(), ctx.wall_layers.end(), by_ppu_order);
        for (int bg = 0; bg < 4; ++bg) {
            if (world.world_layer(bg) && !world.light_layer(bg) && world.over_layer(bg)) {
                ctx.over_mask |= 1u << bg;
            }
        }
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                const PlanCell under = heights.plan_at(x0 + x, y0 + y);  // a bridge hides its own picture
                ctx.art[y * w + x] = world.cell(x0 + x + under.from_x, y0 + y + under.from_y);
            }
        }
        return ctx;
    };
    TerrainBuildCtx ctx = context_for(hm);
    out->nothing_beyond = hm.indoors() && world.void_framed() && !tile_all_black(ctx, out->filler_entry);

    prof.emplace_back("grid0", std::chrono::steady_clock::now());
    if (hm.planned()) {
        const HeightModel level = hm.on_level_ground();
        TerrainBuildCtx objects = context_for(level);
        detail::build_plan_grid(objects, ctx);
    } else {
        detail::build_terrain_grid(ctx);
        // The wall of a cave bends in many a corner, and none is that of a tower.
        if (!detail::is_cave(ctx)) detail::emit_round_corners(ctx);
    }
    out->grid_w = w;
    out->grid_h = gh;
    out->surface_top.assign(static_cast<std::size_t>(w * gh), -1);
    for (int gz = 0; gz < gh; ++gz) {
        for (int gx = 0; gx < w; ++gx) {
            const GridCell& g = ctx.at(gx, gz);
            if (g.top < 0 || g.art < 0) continue;
            const ArtCell& ac = hm.at(x0 + (g.art % w), y0 + (g.art / w));
            if (ac.outside) continue;
            out->surface_top[static_cast<std::size_t>(gz * w + gx)] = g.top;
        }
    }
    prof.emplace_back("emit0", std::chrono::steady_clock::now());
    emit_columns(ctx);
    prof.emplace_back("cards0", std::chrono::steady_clock::now());
    emit_cards_and_eaves(ctx);
    prof.emplace_back("trees0", std::chrono::steady_clock::now());
    emit_tree_pictures(ctx);
    prof.emplace_back("end", std::chrono::steady_clock::now());

    if (env::profile()) {
        auto last = prof_t0;
        std::fprintf(stderr, "[profile] build_terrain");
        for (auto& [name, t] : prof) {
            std::fprintf(stderr, " %s %.2f", name, std::chrono::duration<double, std::milli>(t - last).count());
            last = t;
        }
        std::fprintf(stderr, " (%zu verts)\n", out->vertices.size());
    }
    if (out->base_y != 0.0f) {
        for (TileVertex& vertex : out->vertices) vertex.y += out->base_y;
        for (TileVertex& vertex : out->light) vertex.y += out->base_y;
        for (Vertex& vertex : out->shadow_casters) vertex.y += out->base_y;
    }
}

}  // namespace log2v
