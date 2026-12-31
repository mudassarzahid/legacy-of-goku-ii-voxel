// A whole map of the cartridge solved for the catalog, the audit and the area renders.
#include <algorithm>
#include <array>
#include <bitset>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <utility>
#include <vector>

#include "assets/AssetPack.h"
#include "assets/Signature.h"
#include "core/Env.h"
#include "core/StageClock.h"
#include "gba/FieldAreas.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"
#include "render/TerrainBuild.h"
#include "render/TerrainMatch.h"
#include "scene/WorldMap.h"
#include "voxel/GroundPattern.h"
#include "voxel/HeightModel.h"
#include "voxel/TerrainAudit.h"

namespace log2v {

bool Renderer::solve_rom_area(const AreaSpec& area, const std::uint8_t* palette_512, NeighborScene* scene,
                              TerrainInputs* in, TerrainOutputs* out) {
    const int tiles_w = area.map_w / 8, tiles_h = area.map_h / 8;
    scene->pack_rev = assets_ ? assets_->revision() : 0;
    TerrainConfig cfg;
    cfg.mesh_radius = std::max(tiles_w, tiles_h);
    cfg.relief_radius = 0;
    const RomMapRequest request = rom_request(area, palette_512, cfg, {.edge_fill = false});
    if (!read_rom_scene(request, {}, tiles_w / 2, tiles_h / 2, true, area_index_, scene, in)) return false;
    scene->tree_models.set_async(false);
    compute_terrain(scene->world, scene->heights, *in, &scene->tree_models, out);
    return true;
}

bool Renderer::audit_rom_area(const AreaSpec& area, const std::uint8_t* palette_512, TerrainAudit* out,
                              bool* indoors) {
    NeighborScene scene;
    TerrainInputs in;
    TerrainOutputs terr;
    if (!solve_rom_area(area, palette_512, &scene, &in, &terr)) return false;
    std::vector<std::array<int, 2>> tree_feet;
    for (const MatchedForestTree& mf : terr.matched_forest) {
        tree_feet.push_back({mf.cx, static_cast<int>(std::floor(mf.floor_z / 8.0f))});
    }
    *out = audit_terrain({scene.world, scene.heights, terr.mesh, *in.materials,
                          build_forest_lookup(in.assets, in.tile_sigs).mask, tree_feet, 0, 0,
                          area.map_w / 8, area.map_h / 8});
    *indoors = scene.heights.indoors();
    return true;
}

bool Renderer::summarize_rom_area(const AreaSpec& area, const std::uint8_t* palette_512,
                                  AreaSummary* out) {
    *out = AreaSummary{};
    out->tiles_w = area.map_w / 8;
    out->tiles_h = area.map_h / 8;
    const auto start = std::chrono::steady_clock::now();

    NeighborScene scene;
    TerrainInputs in;
    TerrainOutputs terr;
    if (!solve_rom_area(area, palette_512, &scene, &in, &terr)) return false;

    const HeightModel& hm = scene.heights;
    const WorldMap& world = scene.world;
    out->valid = true;
    out->indoors = hm.indoors();
    const bool inventory = env::flag("LOG2V_OBJECT_INVENTORY");
    if (inventory) {
        for (const MatchedProp& m : terr.matched_props) {
            std::fprintf(stderr, "[binding] %d/%d/%d %d %d %s\n", area.region, area.sub, area.variant,
                         m.ax, m.ay, signature_hex(m.prop->anchor).c_str());
        }
        std::vector<std::pair<std::uint64_t, std::array<int, 2>>> reliefs;
        if (assets_) find_relief(world, *assets_, in.tile_sigs, in.rx, in.ry, in.span, &reliefs);
        for (const auto& [anchor, at] : reliefs) {
            std::fprintf(stderr, "[relief] %d/%d/%d %d %d %s\n", area.region, area.sub, area.variant, at[0], at[1], signature_hex(anchor).c_str());
        }
    }
    std::bitset<kBgTiles> used;
    std::bitset<2 * HeightModel::kMaxRoofLift + 1> levels;
    for (int wy = 0; wy < out->tiles_h; ++wy) {
        for (int wx = 0; wx < out->tiles_w; ++wx) {
            if (const WorldCell* wc = world.cell(wx, wy)) {
                for (int bg = 0; bg < 4; ++bg) {
                    if (world.world_layer(bg) && wc->entry[static_cast<std::size_t>(bg)] != 0) {
                        used.set(wc->entry[static_cast<std::size_t>(bg)] & (kBgTiles - 1));
                    }
                }
            }
            if (!hm.inside(wx, wy)) continue;
            const ArtCell& c = hm.at(wx, wy);
            if (c.outside) {
                ++out->outside_cells;
                continue;
            }
            // Walk-map cliffs stay in their own rows and never become ArtCell::Face.
            const PlanCell plan = hm.plan_at(wx, wy);
            if (inventory && c.prop < 0 && !c.sunken && !c.water &&
                plan.kind != PlanCell::Kind::Rock && plan.kind != PlanCell::Kind::Water) {
                // Report both recognized upright objects and unexplained
                // blocked overlays. The latter can include architecture.
                const WorldCell* cell = world.cell(wx, wy);
                const bool blocked = world.walk(wx, wy) == Walk::Blocked;
                const auto idx = static_cast<std::size_t>((wy - in.ry) * in.span + wx - in.rx);
                const int hidden = idx < terr.inventory_hidden.size() ? terr.inventory_hidden[idx] : 0;
                const auto ti = static_cast<std::size_t>(c.tree);
                const bool procedural = c.tree >= 0 && (ti >= terr.inventory_trees.size() || !terr.inventory_trees[ti]);
                int tile = -1;
                for (int bg = 0; cell && bg < 4; ++bg) {
                    if (!cell->entry[bg] || !world.world_layer(bg) || world.light_layer(bg) ||
                        world.behind_ground(bg) || (hidden & (1 << bg))) continue;
                    if (c.tree >= 0 ? !procedural || !(c.tree_layers & (1 << bg))
                                    : bg == world.ground_layer() && !c.stood) continue;
                    tile = cell->entry[bg] & 1023;
                    break;
                }
                if (tile >= 0 && (procedural || c.stood || blocked || c.card || c.eave)) {
                    std::fprintf(stderr, "[object] %d/%d/%d %d %d %s %d %d %d\n",
                                 area.region, area.sub, area.variant, wx, wy,
                                 signature_hex(in.tile_sigs[tile]).c_str(), c.stood ? 1 : 0,
                                 std::max(0, c.lift - c.base), procedural ? 1 : 0);
                }
            }
            if (plan.kind == PlanCell::Kind::Rock) ++out->rock_cells;
            if (plan.deck >= 0) ++out->bridge_cells;
            if (plan.kind == PlanCell::Kind::Water) ++out->water_cells;
            if (c.tree >= 0) ++out->tree_cells;
            if (c.sunken) ++out->sunken_cells;
            if (c.slope) ++out->slope_cells;
            if (c.stood) {
                ++out->stood_cells;
            } else if (c.kind == ArtCell::Face) {
                ++out->face_cells;
            } else if (c.kind == ArtCell::Ramp) {
                ++out->pass_cells;
            } else if (c.kind == ArtCell::Ground) {
                ++out->ground_cells;
                const int level = c.lift + hm.base();
                if (level >= -HeightModel::kMaxRoofLift && level <= HeightModel::kMaxRoofLift) {
                    levels.set(static_cast<std::size_t>(level + HeightModel::kMaxRoofLift));
                }
                out->max_lift = std::max(out->max_lift, static_cast<int>(c.lift));
            }
        }
    }
    out->levels = static_cast<int>(levels.count());
    out->tiles_used = static_cast<int>(used.count());
    out->trees = static_cast<int>(hm.trees().size());
    out->pack_trees = static_cast<int>(terr.matched_trees.size());
    out->forest_trees = static_cast<int>(terr.matched_forest.size());
    out->props = static_cast<int>(terr.matched_props.size());
    for (const CliffColumn& col : terr.cliff_field->cols) {
        if (col.kit >= 0) ++out->cliff_kit_columns;
    }
    out->dome = !terr.dome_mesh.vertices.empty();
    for (int bg = 0; bg < 4; ++bg) {
        if (!world.world_layer(bg) || !world.light_layer(bg)) continue;
        if (world.ground_light_layer(bg)) {
            out->water_layer = true;
        } else {
            out->light_layer = true;
        }
    }
    out->backdrop = rom_backdrop_name(rom_backdrop(area, area_index_, world, palette_512), hm.indoors());
    out->ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    return true;
}

bool Renderer::summarize_rom_areas(const std::uint8_t* rom, std::size_t rom_size,
                                   const std::uint8_t* palette_512,
                                   std::vector<std::pair<const AreaSpec*, AreaSummary>>* out) {
    out->clear();
    if (!area_index_.init(rom, rom_size)) return false;
    const std::vector<AreaSpec>& areas = area_index_.areas();
    out->reserve(areas.size());
    for (std::size_t i = 0; i < areas.size(); ++i) {
        AreaSummary summary;
        summarize_rom_area(areas[i], palette_512, &summary);
        if ((i + 1) % 50 == 0 || i + 1 == areas.size()) {
            std::fprintf(stderr, "[catalog] %zu/%zu area maps solved\n", i + 1, areas.size());
        }
        out->emplace_back(&areas[i], summary);
    }
    return true;
}

}  // namespace log2v
