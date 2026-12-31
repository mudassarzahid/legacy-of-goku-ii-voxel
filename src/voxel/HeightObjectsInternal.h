// Internal shared state for HeightModel::stand_blocked_art() (HeightObjects.cpp
// and HeightTrees.cpp). Host-agnostic.
#pragma once

#include <algorithm>
#include <climits>
#include <cstdint>
#include <map>
#include <vector>

#include "voxel/HeightModel.h"
#include "voxel/TileColour.h"

namespace log2v::detail {

enum class TreePart : std::uint8_t { Stem, Branch, Crown };

struct ObjRun {
    int a = 0, b = 0, floor = 0, over = 0, comp = -1;
    bool open_top = false;
    int own = -1;
    // Stands on the row past the ROM map's south edge (collect_column_runs).
    bool south_edge = false;
};

struct ObjInfo {
    int height = 0;
    bool canopy = false;
    int x_min = INT_MAX, x_max = INT_MIN;
    int floor = 0;
    int front = INT_MAX;
    std::vector<int> spread;
    // Ground-layer trunk cells between the foot and the crown (measure_objects).
    std::vector<int> bare_stem;
};

struct ObjectsState {
    const WorldMap& world;
    const std::vector<std::uint8_t>& known;
    const std::vector<std::uint8_t>& outside;
    const std::uint8_t* tile_roles = nullptr;
    const std::uint8_t* tile_forest = nullptr;
    const std::uint32_t* tile_rgb = nullptr;  // tile_mean_colours(), optional
    int x0 = 0, y0 = 0, w = 0, h = 0, n = 0;
    int ground = 0;
    bool debug = false;
    bool room = false;
    bool level_ground = false;  // a planned map laid level (HeightPlan.cpp)

    std::vector<ArtCell>& cells;
    std::vector<TreeProp>& trees;
    const std::vector<PropClear>& prop_clears;

    std::vector<std::uint16_t> art;
    std::vector<std::uint8_t> overlay;
    std::vector<std::uint8_t> open;
    std::vector<std::uint8_t> blocked;
    std::vector<std::uint8_t> over_walker;
    std::vector<std::uint8_t> forest_canopy;
    std::vector<std::uint8_t> forest_clear;
    std::vector<std::uint8_t> cliff_wall;
    std::vector<std::uint8_t> floor_art;
    // Cells lifted onto a flat-topped mesa's top (fill_mesa_top_pits).
    std::vector<int> mesa_tops;

    int open_cells = 0;
    int off_ground = 0;
    std::vector<std::uint8_t> land{};  // on level ground: the ground that stops the walker

    bool flat(int i) const {
        return (cells[i].kind == ArtCell::Ground || cells[i].kind == ArtCell::Deco) &&
               !cells[i].side_flank;
    }

    bool free_cell(int i) const {
        return known[i] && flat(i) && !cells[i].stood && cells[i].tree < 0;
    }

    std::uint8_t tree_art(int j, TreePart part) const {
        const WorldCell* c = world.cell(x0 + j % w, y0 + j / w);
        if (!c) return 0;
        unsigned layers = 0;
        bool under = false;
        for (int bg = 0; bg < 4; ++bg) {
            if (bg == ground || !world.world_layer(bg) || world.light_layer(bg) || !c->entry[bg]) {
                continue;
            }
            if (part == TreePart::Crown && !world.over_layer(bg)) continue;
            layers |= 1u << bg;
            under = under || !world.over_layer(bg);
        }
        if (part == TreePart::Stem && !under && c->entry[ground]) layers |= 1u << ground;
        return static_cast<std::uint8_t>(layers);
    }

    std::uint16_t plain_ground(int foot_row, int x_min, int x_max) const {
        std::map<std::uint16_t, int> counts;
        int best = 0;
        std::uint16_t entry = 0;
        for (int y = std::max(0, foot_row - HeightModel::kMaxStumpRows);
             y <= std::min(h - 1, foot_row + 1); ++y) {
            for (int x = std::max(0, x_min - 1); x <= std::min(w - 1, x_max + 1); ++x) {
                const int i = y * w + x;
                const WorldCell* c = world.cell(x0 + x, y0 + y);
                if (!open[i] || cells[i].tree >= 0 || !c || !c->entry[ground]) continue;
                const int count = ++counts[c->entry[ground]];
                if (count > best) {
                    best = count;
                    entry = c->entry[ground];
                }
            }
        }
        // By colour family: grass drawn from many rare tiles must outvote a
        // path of a few repeating ones, or white squares show.
        return tile_rgb && !counts.empty() ? pick_by_colour_family(counts, tile_rgb) : entry;
    }

    int add_tree(const std::vector<int>& stems, const std::vector<int>& branches,
                 const std::vector<int>& crown, int foot_row, int foot_x) {
        const int index = static_cast<int>(trees.size());
        TreeProp tree;
        tree.floor = cells[foot_row * w + foot_x].lift;
        int x_min = INT_MAX, x_max = INT_MIN, y_min = INT_MAX, claimed = 0;
        auto claim = [&](int j, TreePart part) {
            const std::uint8_t layers = tree_art(j, part);
            if (!layers) return;
            cells[j].tree = static_cast<std::int16_t>(index);
            cells[j].tree_layers = layers;
            cells[j].tree_stem = part == TreePart::Stem;
            x_min = std::min(x_min, j % w);
            x_max = std::max(x_max, j % w);
            y_min = std::min(y_min, j / w);
            ++claimed;
        };
        for (const int j : stems) claim(j, TreePart::Stem);
        for (const int j : branches) claim(j, TreePart::Branch);
        for (const int j : crown) claim(j, TreePart::Crown);
        if (!claimed) return 0;
        tree.foot = y0 + foot_row;
        tree.x_min = x0 + x_min;
        tree.x_max = x0 + x_max;
        tree.y_min = y0 + y_min;
        tree.cells = claimed;
        int sx_min = INT_MAX, sx_max = INT_MIN, max_sy = -1;
        for (const int j : stems) max_sy = std::max(max_sy, j / w);
        for (const int j : stems) {
            if (j / w == max_sy) {
                sx_min = std::min(sx_min, j % w);
                sx_max = std::max(sx_max, j % w);
            }
        }
        tree.trunk_x = sx_min <= sx_max
            ? (static_cast<float>(x0) + static_cast<float>(sx_min + sx_max + 1) * 0.5f) * 8.0f
            : static_cast<float>(tree.x_min + tree.x_max + 1) * 4.0f;
        tree.plain_ground = plain_ground(foot_row, x_min, x_max);
        trees.push_back(tree);
        return claimed;
    }
};

// Step b2: trees drawn over the walker whose trunk stands on blocked ground (e.g. cliff-edge pines).
void detect_cliff_trees(ObjectsState& s);

// Step b3: oaks standing along a continuous forest edge, anchored by their exposed stumps.
void detect_forest_edge_oaks(ObjectsState& s);

// Step h: standalone canopy trees from object runs + merging split twin canopies.
void emit_canopy_trees(ObjectsState& s, const std::map<int, ObjInfo>& objects,
                       const std::vector<std::vector<ObjRun>>& runs);

}  // namespace log2v::detail
