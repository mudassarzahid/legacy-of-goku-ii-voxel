// The steps of one terrain build, without GL and without the renderer's state.
#include "render/TerrainBuild.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <type_traits>
#include <unordered_set>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "assets/Signature.h"
#include "core/Env.h"
#include "core/Hash.h"
#include "core/Math.h"
#include "gba/FieldAreas.h"
#include "gba/TileMaterial.h"
#include "render/PropScreens.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"
#include "render/TerrainMatch.h"
#include "scene/WorldMap.h"
#include "voxel/DomeMesh.h"
#include "voxel/FloatingRock.h"
#include "voxel/GroundBeyond.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"
#include "voxel/TileColour.h"

namespace log2v {
namespace {

void build_cliff_kit_lookup(const AssetPack* pack, const std::vector<std::uint64_t>& tile_sigs,
                            std::vector<std::int16_t>* tile_kit, std::vector<CliffKit>* kits) {
    if (!pack || !pack->has_cliffs() || tile_sigs.size() != static_cast<std::size_t>(kBgTiles)) return;
    const auto& cliffs = pack->cliffs();
    kits->resize(cliffs.size());
    tile_kit->assign(kBgTiles, -1);
    bool any_in_vram = false;
    for (int ci = 0; ci < static_cast<int>(cliffs.size()); ++ci) {
        const CliffOverride& ov = cliffs[static_cast<std::size_t>(ci)];
        CliffKit& k = (*kits)[static_cast<std::size_t>(ci)];
        for (const auto& w : ov.walls) {
            if (w) k.walls.push_back(w.get());
        }
        k.cap_grass = ov.cap_grass.get();
        k.cap_sand = ov.cap_sand.get();
        k.cap_cave = ov.cap_cave.get();
        k.cave = ov.cave;
        if (k.walls.empty() || ov.tiles.empty()) continue;
        for (int t = 0; t < kBgTiles; ++t) {
            if ((*tile_kit)[t] >= 0) continue;
            const std::uint64_t sig = tile_sigs[t];
            if (sig && std::binary_search(ov.tiles.begin(), ov.tiles.end(), sig)) {
                (*tile_kit)[t] = static_cast<std::int16_t>(ci);
                any_in_vram = true;
            }
        }
    }
    if (!any_in_vram) tile_kit->clear();
}

// The CPU half of a terrain build: no GL and no renderer state, so it runs
// on the render thread (captures, a new area) or on a worker (walking).
void solve_terrain(const WorldMap& world, HeightModel& heights, const TerrainInputs& in,
                   TreeSink* trees, TerrainOutputs* out) {
    const auto start = std::chrono::steady_clock::now();
    const ForestTileLookup fl = build_forest_lookup(in.assets, in.tile_sigs);
    const std::vector<std::uint32_t> tile_rgb = tile_mean_colours(in.sig_pixels);
    const std::uint32_t* rgb = tile_rgb.empty() ? nullptr : tile_rgb.data();
    std::vector<std::int16_t> cliff_tile_kit;
    solve_heights(world, heights, in, fl, rgb, &cliff_tile_kit, out);
    if (in.clip_filler) {
        heights.clip_filler(world);
        out->matched_props.erase(
            std::remove_if(out->matched_props.begin(), out->matched_props.end(),
                           [&world](const MatchedProp& mp) { return world.filler(mp.ax, mp.ay); }),
            out->matched_props.end());
    }

    std::vector<std::uint8_t> skip_trees;
    std::vector<std::uint16_t> ground_replace;
    std::vector<std::uint8_t> hide_layers;
    GroundPattern biome_pattern;
    const std::vector<std::uint8_t> merged_trees = find_merged_trees(world, heights, in.assets, fl);
    skip_trees = merged_trees;
    match_forest_overrides(world, heights, in.assets, fl, in.tile_roles, in.tile_sigs, in.sig_pixels,
                           in.animated, in.rx, in.ry, in.span, in.lod_x, in.lod_y, in.cfg.mesh_radius,
                           merged_trees, &out->matched_forest, &hide_layers, &ground_replace, &out->prop_read_tiles,
                           rgb, &biome_pattern, in.ground_beyond && !in.floating && !in.overlook);
    place_stacked_props(heights, out->matched_props);
    place_on_models(heights, out->matched_props);
    apply_prop_ground_replacements(world, heights, out->matched_props, out->prop_clears,
                                   biome_pattern.valid() ? &biome_pattern : nullptr, in.rx, in.ry, in.span,
                                   rgb, in.sig_pixels, &ground_replace, &hide_layers, &out->prop_read_tiles);
    match_tree_overrides(world, heights, in.assets, in.tile_sigs,
                         biome_pattern.valid() ? &biome_pattern : nullptr, rgb, in.rx, in.ry, in.span,
                         in.lod_x, in.lod_y, in.cfg.mesh_radius, merged_trees, &out->matched_trees, &skip_trees,
                         &ground_replace, &hide_layers, &out->prop_read_tiles);
    // Where the edge of the map cuts a tree off its foot is painted on the one below: as far down as
    // the picture is short of the model.
    if (int x0 = 0, y0 = 0, x1 = 0, y1 = 0; in.plans && world.has_walk() && world.rom_map() && world.rom_extent(&x0, &y0, &x1, &y1)) {
        constexpr int kMost = 6;  // tiles
        for (MatchedTree& mt : out->matched_trees) {
            const TreeProp& tree = heights.trees()[static_cast<std::size_t>(mt.tree_index)];
            const int tall = static_cast<int>(std::lround(static_cast<float>(mt.ov->models[mt.variant]->size_z) * mt.ov->scale / 8.0f));
            const int beyond = tall - (tree.foot - tree.y_min), x = static_cast<int>(std::floor(tree.trunk_x / 8.0f)) + world.walk_dx();
            if (tree.foot < y1 || beyond <= 0 || beyond > kMost) continue;
            if (in.plans->goes_on_at(world.rom_map(), x, tree.foot + beyond - 1 + world.walk_dy())) mt.beyond = beyond;
        }
    }
    for (std::size_t ti = 0; ti < heights.trees().size(); ++ti) {
        if (!heights.trees()[ti].beside_wood || (!skip_trees.empty() && skip_trees[ti] != 0)) continue;
        if (skip_trees.empty()) skip_trees.assign(heights.trees().size(), 0);
        skip_trees[ti] = 1;
    }

    if (in.assets && in.assets->has_domes()) {
        build_dome_wall(world, heights, *in.assets, in.tile_sigs, in.sig_pixels,
                        biome_pattern.valid() ? &biome_pattern : nullptr, in.rx, in.ry,
                        &out->dome_mesh, &ground_replace, &hide_layers, &out->prop_read_tiles);
    }

    const GroundPattern lawn = find_lawn(world, heights, in.sig_pixels, in.rx, in.ry, in.span);
    for (const GroundPattern* on : {static_cast<const GroundPattern*>(nullptr), &lawn}) {
        if (on && !on->valid()) continue;
        clear_baked_2d_shadows(world, heights, biome_pattern.valid() ? &biome_pattern : nullptr, on,
                               in.tile_roles, in.sig_pixels, in.animated, in.rx, in.ry, in.span,
                               hide_layers, &ground_replace, &out->prop_read_tiles);
    }
    for (const MatchedProp& mp : out->matched_props) {
        extend_paving(world, mp, in.rx, in.ry, in.span, ground_replace, out->prop_read_tiles);
    }
    lay_floor_under_wall_feet(world, heights, in.sig_pixels, in.rx, in.ry, in.span, &ground_replace, &out->prop_read_tiles);
    apply_lit_twins(world, in.assets, in.tile_sigs, in.rx, in.ry, in.span, &ground_replace,
                    &out->prop_read_tiles);

    // A prop's plain_cliffs box keeps its cliffs' flat 2D art.
    std::vector<std::uint8_t> plain_cliffs;
    for (const MatchedProp& mp : out->matched_props) {
        if (!mp.prop->has_plain_cliffs) continue;
        if (plain_cliffs.empty()) plain_cliffs.assign(static_cast<std::size_t>(in.span * in.span), 0);
        const int wy0 = std::max(in.ry, mp.ay + mp.prop->plain_y0);
        const int wy1 = std::min(in.ry + in.span - 1, mp.ay + mp.prop->plain_y1);
        const int wx0 = std::max(in.rx, mp.ax + mp.prop->plain_x0);
        const int wx1 = std::min(in.rx + in.span - 1, mp.ax + mp.prop->plain_x1);
        for (int wy = wy0; wy <= wy1; ++wy) {
            for (int wx = wx0; wx <= wx1; ++wx) {
                plain_cliffs[static_cast<std::size_t>((wy - in.ry) * in.span + (wx - in.rx))] = 1;
            }
        }
    }

    const bool have_pixels = in.sig_pixels.size() >= static_cast<std::size_t>(kBgTiles) * 256;
    build_terrain(world, heights, in.cfg, have_pixels ? in.sig_pixels.data() : nullptr,
                  in.lod_x, in.lod_y, &out->mesh, trees, &in.animated,
                  skip_trees.empty() ? nullptr : &skip_trees,
                  ground_replace.empty() ? nullptr : &ground_replace,
                  hide_layers.empty() ? nullptr : &hide_layers,
                  cliff_tile_kit.empty() ? nullptr : &cliff_tile_kit,
                  cliff_tile_kit.empty() ? nullptr : out->cliff_field.get(),
                  plain_cliffs.empty() ? nullptr : &plain_cliffs,
                  out->cliff_kits.empty() ? nullptr : &out->cliff_kits);
    for (const MatchedProp& mp : out->matched_props) {
        if (mp.prop->backdrop != PropOverride::Backdrop::Ground) continue;
        int below = mp.ay;
        for (const PropClear& pc : out->prop_clears) below = std::max(below, pc.y1);
        constexpr int kClear = 6;  // tiles past its models, whatever is drawn round their feet
        lay_ground_beyond(world, in.cfg, below + kClear, &out->mesh);
        break;
    }
    for (const MatchedProp& mp : out->matched_props) {
        if (mp.prop->screens.empty()) continue;
        const PropPlace at = prop_place(heights, mp);
        const Vec3 foot{static_cast<float>(mp.ax * 8) + mp.prop->origin[0], at.y, at.z};
        for (const auto& screen : mp.prop->screens) {
            hang_picture(world, place_screen(mp, screen, foot), &out->mesh);
        }
    }
    if (env::flag("LOG2V_OBJECT_INVENTORY")) {
        out->inventory_hidden = std::move(hide_layers);
        out->inventory_trees = std::move(skip_trees);
    }
    for (const MatchedProp& mp : out->matched_props) {
        const PropOverride& p = *mp.prop;
        if (p.jet_height <= 0) continue;
        const int lift = prop_floor_lift(heights, mp);
        const float floor = (lift + heights.base()) * 8.0f;
        const Vec3 outlet{mp.ax * 8 + p.origin[0], floor + p.jet_height,
                          (mp.ay + heights.depth_shift(lift)) * 8 + p.origin[2] + mp.stack_z};
        append_water_jet(world, mp.ax + p.jet_dx, mp.ay + p.jet_dy, outlet,
                         p.jet_height, p.jet_reach, out->mesh);
    }
    if (in.floating) {
        build_floating_rock(world, heights, rgb, &out->rock);
        bend_floating_terrain(out->rock, &out->mesh);
    }
    for (const std::uint16_t t : out->prop_read_tiles) out->mesh.tiles_read.set(t & 0x3FFu);
    // The height solve reads the art of every cell of its window, most of them far past what the
    // mesher reads. The game rewrites tile graphics while the camera moves fast (a flight-pad trip),
    // so a solve made meanwhile has to be redone when any tile it saw changes.
    for (int y = 0; y < in.span; ++y) {
        for (int x = 0; x < in.span; ++x) {
            const WorldCell* cell = world.cell(in.rx + x, in.ry + y);
            if (!cell || !cell->known) continue;
            for (int bg = 0; bg < 4; ++bg) {
                if (cell->entry[bg] && world.world_layer(bg)) out->mesh.tiles_read.set(cell->entry[bg] & 0x3FFu);
            }
        }
    }
    out->ms =std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
}

}  // namespace

void read_tile_rules(const AssetPack* assets, const std::vector<std::uint8_t>& pixels, std::vector<std::uint64_t>* sigs,
                     std::vector<std::uint8_t>* roles) {
    const bool rules = assets && assets->has_tile_rules();
    const bool need_sigs = rules || (assets && (assets->has_props() || assets->has_trees() ||
                                                assets->has_forests() || assets->has_cliffs()));
    sigs->assign(kBgTiles, 0);
    roles->assign(kBgTiles, 0);
    if (pixels.size() < static_cast<std::size_t>(kBgTiles) * 256u) return;
    for (std::size_t t = 0; t < static_cast<std::size_t>(kBgTiles); ++t) {
        const std::uint8_t* px = pixels.data() + t * 256u;
        const std::uint64_t sig = need_sigs ? pixel_signature(px, 8, 8) : 0;
        (*sigs)[t] = sig;
        TileRole role = rules ? assets->tile_role(sig) : TileRole::Auto;
        if (role == TileRole::Auto) {
            bool solid_black = true;
            for (int i = 0; i < 64 && solid_black; ++i) {
                solid_black = px[i * 4] == 0 && px[i * 4 + 1] == 0 && px[i * 4 + 2] == 0 && px[i * 4 + 3] != 0;
            }
            if (solid_black) role = TileRole::Void;
        }
        (*roles)[t] = static_cast<std::uint8_t>(role);
    }
}

std::vector<ReliefBox> find_relief(const WorldMap& world, const AssetPack& assets, const std::vector<std::uint64_t>& tile_sigs,
                                   int rx, int ry, int span, std::vector<std::pair<std::uint64_t, std::array<int, 2>>>* anchors) {
    std::vector<ReliefBox> found;
    if (assets.reliefs().empty() || tile_sigs.size() < static_cast<std::size_t>(kBgTiles)) return found;
    const auto shows = [&](int wx, int wy, std::uint64_t sig) {
        const WorldCell* cell = world.cell(wx, wy);
        for (int bg = 0; cell && bg < 4; ++bg) {
            if (world.world_layer(bg) && cell->entry[bg] != 0 && tile_sigs[cell->entry[bg] & 0x3FFu] == sig) return true;
        }
        return false;
    };
    for (const ReliefOverride& r : assets.reliefs()) {
        if (std::find(tile_sigs.begin(), tile_sigs.end(), r.anchor) == tile_sigs.end()) continue;
        for (int wy = ry; wy < ry + span; ++wy) {
            for (int wx = rx; wx < rx + span; ++wx) {
                if (!shows(wx, wy, r.anchor) || (r.confirm != 0 && !shows(wx + r.confirm_dx, wy + r.confirm_dy, r.confirm))) continue;
                if (anchors) anchors->push_back({r.anchor, {wx, wy}});
                for (ReliefBox b : r.boxes) {
                    b.x0 += wx;
                    b.x1 += wx;
                    b.y0 += wy;
                    b.y1 += wy;
                    found.push_back(b);
                }
            }
        }
    }
    return found;
}

void solve_heights(const WorldMap& world, HeightModel& heights, const TerrainInputs& in, const ForestTileLookup& fl,
                   const std::uint32_t* rgb, std::vector<std::int16_t>* cliff_tile_kit, TerrainOutputs* out) {
    if (in.assets) {
        std::vector<std::array<int, 4>> beside;
        if (in.plans && world.rom_map()) {
            beside = in.plans->beside_boxes(world.rom_map());
            for (auto& b : beside) {
                b[0] -= world.walk_dx();
                b[1] -= world.walk_dy();
                b[2] -= world.walk_dx();
                b[3] -= world.walk_dy();
            }
        }
        match_world_props(world, *in.assets, fl, beside, in.tile_sigs, in.tile_pixels, in.rx, in.ry, in.span,
                          &out->matched_props, &out->prop_clears, &out->prop_read_tiles);
    }
    out->clears_area = in.clears_area;
    out->clears_count = in.clears_count;
    if (in.area != in.clears_area) {
        out->clears_area = in.area;
        out->clears_count = out->prop_clears.size();
    } else if (out->prop_clears.size() > in.clears_count) {
        heights.clear_memory();
        out->memory_cleared = true;
        out->clears_count = out->prop_clears.size();
    }

    build_cliff_kit_lookup(in.assets, in.tile_sigs, cliff_tile_kit, &out->cliff_kits);
    for (CliffKit& kit : out->cliff_kits) kit.rock = kit.cave ? nullptr : in.common_rock.get();
    // The lookup comes back empty both without kits and where the map holds none
    // of their tiles. The second says that it has no cliffs.
    const std::vector<std::int16_t> no_kit_tiles(kBgTiles, -1);
    const bool kits = in.assets && in.assets->has_cliffs();
    PlanArt plan_art{in.materials.get(), !kits ? nullptr : cliff_tile_kit->empty() ? &no_kit_tiles : cliff_tile_kit, {}};
    const bool on_plan = in.materials && !in.floating;
    if (in.read_plan) {
        plan_art.decode = [&](const PlanMap& map, int, int) {
            *in.read_plan = map;
            return TerrainPlan{};
        };
    } else if (in.plans && world.rom_map() && world.has_walk()) {
        plan_art.decode = [&](const PlanMap& map, int x, int y) {
            return in.plans->plan(world.rom_map(), map, x + world.walk_dx(), y + world.walk_dy());
        };
    }
    if (in.keep_heights && in.solved_heights && !out->memory_cleared) {
        heights = *in.solved_heights;
        out->solved_heights = in.solved_heights;
    } else {
        std::vector<std::array<int, 4>> known = in.stitched_rects;
        const auto solve = [&] {
            heights.solve(world, in.rx, in.ry, in.span, in.span,
                          in.tile_roles.empty() ? nullptr : in.tile_roles.data(),
                          out->prop_clears.empty() ? nullptr : &out->prop_clears,
                          fl.mask.empty() ? nullptr : fl.mask.data(),
                          known.empty() ? nullptr : &known, rgb,
                          in.clip_filler,
                          in.overlook,
                          on_plan ? &plan_art : nullptr);
        };
        solve();
        // Past the edge of a room with a landscape round it, or of a field over the clouds, nothing is unknown.
        if (std::array<int, 4> own{}; (in.cfg.over_clouds || (in.cfg.in_the_open && heights.indoors())) && world.rom_extent(&own[0], &own[1], &own[2], &own[3])) {
            known.push_back(own);
            solve();
        }
        if (in.floating) heights.settle_floating_field();
        if (in.assets && !in.read_plan) heights.lay_relief(find_relief(world, *in.assets, in.tile_sigs, in.rx, in.ry, in.span));
        if (!in.read_plan) out->solved_heights = std::make_shared<const HeightModel>(heights);
    }
}

// Whether the map stands on a plan. It is solved as the ROM draws it then: while playing,
// the game reorders its layers (behind a waterfall the water comes before the walker) and
// enemies clear its walk map, and the land must not depend on when it was built.
static bool on_plan(const WorldMap& world, const TerrainInputs& in) {
    return in.materials && !in.floating && in.plans && in.plans->has(world.rom_map());
}

static WorldMap as_drawn(const WorldMap& world, const TerrainInputs& in) {
    WorldMap drawn = world;
    drawn.use_rom_layers();
    close_footprints(&drawn, PlanArt{in.materials.get(), nullptr, {}});
    return drawn;
}

void compute_terrain(const WorldMap& world, HeightModel& heights, const TerrainInputs& in, TreeSink* trees,
                     TerrainOutputs* out) {
    if (on_plan(world, in)) {
        solve_terrain(as_drawn(world, in), heights, in, trees, out);
    } else {
        solve_terrain(world, heights, in, trees, out);
    }
}

std::shared_ptr<const CartridgeTiles> read_cartridge_tiles(const RomMapRequest& request, const FieldAreaIndex& index,
                                                           std::shared_ptr<const TileMaterials>* materials,
                                                           std::vector<AreaTileAnim>* anims) {
    std::array<std::uint8_t, 64 * 1024> vram{};
    CartridgeTiles tiles;
    if (!index.decode_tileset(request.area, &vram, &tiles.animated, anims)) return nullptr;
    tiles.palette = request.palette;
    tiles.pack = request.pack_revision;
    tiles.pixels = TileArray::decode_raw(vram.data(), tiles.palette.data());
    read_tile_rules(request.assets, tiles.pixels, &tiles.sigs, &tiles.roles);
    if (materials) *materials = std::make_shared<const TileMaterials>(measure_tile_materials(vram.data(), request.ground->of(vram.data())));
    return std::make_shared<const CartridgeTiles>(std::move(tiles));
}

bool read_rom_map(const RomMapRequest& request, FieldAreaIndex& index, WorldMap* world, TerrainInputs* in,
                  std::vector<AreaTileAnim>* anims) {
    const std::shared_ptr<const CartridgeTiles> tiles = read_cartridge_tiles(request, index, &in->materials, anims);
    if (!tiles || !world->load_from_rom(request.area, index, request.view)) return false;
    in->use_tiles(*tiles);
    in->assets = request.assets;
    in->cfg = request.cfg;
    in->pack_revision = request.pack_revision;
    in->plans = request.plans;
    in->common_rock = request.common_rock;
    in->world_revision = world->revision();
    in->area = world->area();
    in->overlook = request.overlook;
    return true;
}

std::vector<std::array<int, 4>> seam_boxes(const std::vector<NeighborLink>& links, const WorldMap& world,
                                           const FieldAreaIndex& index, const std::unordered_set<std::uint32_t>& rooms, bool outdoors) {
    std::vector<std::array<int, 4>> boxes;
    const auto add = [&](std::uint32_t fmap, int x, int y) {
        const AreaSpec* map = index.find(fmap);
        if (map && !rooms.contains(fmap)) boxes.push_back({x, y, x + map->map_w / 8, y + map->map_h / 8});
    };
    for (const NeighborLink& l : links) {
        add(l.neighbor_fmap, -world.walk_dx() + floor_div(l.off_x_px, 8), -world.walk_dy() + floor_div(l.off_y_px, 8));
    }
    for (const WorldMap::BeyondMap& b : world.beyond_maps()) add(b.fmap, b.x0, b.y0);
    // Where no map goes on the ground ends for good, in a sheer edge over the clouds.
    if (const AreaSpec* own = outdoors ? index.find(world.rom_map()) : nullptr) {
        constexpr int kPad = 8;
        const int x0 = -world.walk_dx(), y0 = -world.walk_dy(), x1 = x0 + own->map_w / 8, y1 = y0 + own->map_h / 8;
        boxes.push_back({x0 - kPad, y0 - kPad, x1 + kPad, y0});
        boxes.push_back({x0 - kPad, y1, x1 + kPad, y1 + kPad});
        boxes.push_back({x0 - kPad, y0 - kPad, x0, y1 + kPad});
        boxes.push_back({x1, y0 - kPad, x1 + kPad, y1 + kPad});
        boxes.push_back({x0, y0, x1, y1});  // and where the map itself draws nothing
    }
    std::sort(boxes.begin(), boxes.end());  // whatever way he came
    return boxes;
}

std::uint64_t terrain_content(const WorldMap& world, const TerrainInputs& in) {
    std::vector<std::int32_t> of{in.rx, in.ry, in.span, in.clip_filler, in.floating, in.overlook, in.ground_beyond, in.from_cartridge,
                                 in.cfg.mesh_radius, in.cfg.relief_radius, in.cfg.in_the_open, in.cfg.over_clouds};
    for (const auto& r : in.stitched_rects) of.insert(of.end(), r.begin(), r.end());
    std::uint64_t key = hash_bytes(of.data(), of.size() * sizeof of[0], in.pack_revision);
    // Its pixels name what no pack rule does, and `animated` what of them may be read.
    key = hash_bytes(in.sig_pixels.data(), in.sig_pixels.size(), key);
    key = hash_bytes(&in.animated, sizeof in.animated, key);
    const std::uint64_t seen = on_plan(world, in) ? as_drawn(world, in).content(in.rx, in.ry, in.span, in.span)
                                                  : world.content(in.rx, in.ry, in.span, in.span);
    return hash_bytes(&seen, sizeof seen, key);
}

bool whole_map_window(const WorldMap& world, int centre_tx, int centre_ty, TerrainInputs* in) {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    if (!world.rom_extent(&x0, &y0, &x1, &y1)) return false;
    const int need = std::max(x1 - x0, y1 - y0) + 2 * kTerrainSnap;
    if (need > kMaxWholeSpan) return false;
    in->rx = x0 - kTerrainSnap;
    in->ry = y0 - kTerrainSnap;
    in->span = std::max(kTerrainSpan, (need + kTerrainSnap - 1) / kTerrainSnap * kTerrainSnap);
    in->lod_x = floor_div(centre_tx, kTerrainSnap) * kTerrainSnap + kTerrainSnap / 2;
    in->lod_y = floor_div(centre_ty, kTerrainSnap) * kTerrainSnap + kTerrainSnap / 2;
    return true;
}

}  // namespace log2v
