// What the cells of a planned map are painted with, read from its layers.
#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <bitset>
#include <cstddef>
#include <cstdint>
#include <vector>

#include "voxel/HeightSolve.h"

namespace log2v::detail {

class PlanPainter {
public:
    // `tile_forest`: HeightModel::kForest* flags per tile, or null. `ground`: the palette
    // entries his ground is painted with (find_ground_paints).
    PlanPainter(const WorldMap& world, const std::uint8_t* tile_forest, const PlanArt& art, const std::bitset<256>& ground)
        : world_(world), tile_forest_(tile_forest), art_(art) {
        const std::vector<std::uint8_t>& pixels = art.materials->pixels;
        for (std::size_t p = 0; p < pixels.size() && ground.any(); ++p) {
            as_ground_[p / 64] |= static_cast<std::uint64_t>(ground[pixels[p]]) << (p % 64);
        }
        std::sort(front_to_back_.begin(), front_to_back_.end(), [&](int a, int b) {
            const int pa = world.bg_priority(a), pb = world.bg_priority(b);
            return pa != pb ? pa < pb : a < b;
        });
    }

    CellPaint read(const WorldCell& cell) const {
        const auto count = [](std::uint64_t mask) { return static_cast<std::uint8_t>(std::popcount(mask)); };
        const TileMaterials& m = *art_.materials;
        CellPaint p;
        std::uint64_t over = 0, leaves = 0, grass = 0;
        for (const int bg : front_to_back_) {
            const std::uint16_t e = cell.entry[static_cast<std::size_t>(bg)];
            if (!e || !world_.over_layer(bg)) continue;
            // Autumn leaves are painted in the cliffs' browns, snowed ones white.
            leaves |= (is_canopy(e) ? drawn(m.opaque, e) : drawn(m.leaves, e)) & ~over;
            if (!is_canopy(e)) grass |= drawn(as_ground_, e) & ~over;
            over |= drawn(m.opaque, e);
        }
        p.over = count(over);
        // So is grass in the shade, or the grass of a jungle: that of a plateau's top. In 334
        // maps seven in ten pixels of its cells have the paint of the map's open ground, and
        // fewer than half of a crown's.
        p.crown = over != 0 && std::popcount(leaves) * 3 >= std::popcount(over) && std::popcount(grass) * 10 < std::popcount(over) * 7;
        std::uint64_t seen = 0;
        bool any = false;     // a tile was found
        bool leafed = false;  // and one of a canopy
        for (const int bg : front_to_back_) {
            const std::uint16_t e = cell.entry[static_cast<std::size_t>(bg)];
            if (!e || !world_.world_layer(bg)) continue;
            const std::uint64_t opaque = drawn(m.opaque, e) & ~seen;
            // Under a plateau's own art the leaves of the forest beside it go on.
            const bool canopy = !world_.light_layer(bg) && is_canopy(e) && opaque != 0;
            if (!leafed && !world_.light_layer(bg)) p.edge = static_cast<std::uint8_t>(p.edge + count(drawn(m.rim, e) & ~seen));
            leafed = leafed || canopy;
            p.known = true;
            p.canopy = p.canopy || canopy;
            // A crown hides what it stands before, not what that is.
            if (canopy || (p.crown && world_.over_layer(bg))) continue;
            if (world_.light_layer(bg)) {
                if (!world_.ground_light_layer(bg)) continue;
                p.water = static_cast<std::uint8_t>(p.water + count(opaque));
                p.falling = static_cast<std::uint8_t>(p.falling + count(drawn(m.falling, e) & ~seen));
                const std::uint8_t all = count(drawn(m.opaque, e)), streaks = count(drawn(m.falling, e));
                if (streaks * 2 < all) p.pool = std::max(p.pool, all);
                continue;
            }
            p.rock = static_cast<std::uint8_t>(p.rock + count(drawn(m.rock, e) & ~seen));
            if (!world_.over_layer(bg)) p.rock_under = std::max(p.rock_under, count(drawn(m.rock, e)));
            if (!world_.over_layer(bg)) p.leaves = static_cast<std::uint8_t>(p.leaves + count(drawn(m.leaves, e) & ~seen));
            p.shaded = static_cast<std::uint8_t>(p.shaded + count(drawn(m.shaded, e) & ~seen));
            p.lit = static_cast<std::uint8_t>(p.lit + count(drawn(m.lit, e) & ~seen));
            p.rim = static_cast<std::uint8_t>(p.rim + count(drawn(m.rim, e) & ~seen));
            p.ice = static_cast<std::uint8_t>(p.ice + count(drawn(m.ice, e) & ~seen));
            p.dark = static_cast<std::uint8_t>(p.dark + count(drawn(m.dark, e) & ~seen));
            if (art_.cliff_tile_kit && (*art_.cliff_tile_kit)[e & 0x3FFu] >= 0) {
                p.kit = true;
                (world_.over_layer(bg) ? p.kit_over : p.kit_under) = true;
                p.kit_only = p.kit_only || !m.ground[e & 0x3FFu];
            }
            if (!any) p.ground = m.ground[e & 0x3FFu];
            if (!any) p.top_bg = static_cast<std::int8_t>(bg);
            if (!p.under && !world_.over_layer(bg)) p.ground_under = m.ground[e & 0x3FFu];
            if (bg == world_.ground_layer()) p.before_ground = any && m.ground[e & 0x3FFu];
            any = true;
            p.under = p.under || !world_.over_layer(bg);
            seen |= opaque;
        }
        p.sunk = crowns_below(cell);
        return p;
    }

    // The palette entry each pixel of a cell shows under its light layers and
    // whatever crown stands over it; 0 where none does. Crowns the ground layer
    // paints are part of it: they share their tiles with the rock behind them.
    std::array<std::uint8_t, 64> pixels(const WorldCell& cell, bool crowned) const {
        std::array<std::uint8_t, 64> seen{};
        for (const int bg : front_to_back_) {
            const std::uint16_t e = cell.entry[static_cast<std::size_t>(bg)];
            if (!e || !world_.world_layer(bg) || world_.light_layer(bg)) continue;
            if (crowned && world_.over_layer(bg)) continue;
            if (is_canopy(e) && bg != world_.ground_layer()) continue;
            const std::uint8_t* tile = art_.materials->pixels.data() + static_cast<std::size_t>(e & 0x3FFu) * 64;
            for (int y = 0; y < 8; ++y) {
                for (int x = 0; x < 8; ++x) {
                    std::uint8_t& to = seen[static_cast<std::size_t>(y * 8 + x)];
                    if (to == 0) to = tile[((e & 0x0800u) ? 7 - y : y) * 8 + ((e & 0x0400u) ? 7 - x : x)];
                }
            }
        }
        return seen;
    }

    // The pixels of a cell that show water or ice, or would without the leaves
    // over it.
    std::uint64_t water_pixels(const WorldCell& cell) const {
        const bool crown = read(cell).crown;
        std::uint64_t seen = 0, water = 0;
        for (const int bg : front_to_back_) {
            const std::uint16_t e = cell.entry[static_cast<std::size_t>(bg)];
            if (!e || !world_.world_layer(bg)) continue;
            const bool light = world_.light_layer(bg);
            if (light ? !world_.ground_light_layer(bg) : is_canopy(e) || (crown && world_.over_layer(bg))) continue;
            if (!light) water |= drawn(art_.materials->ice, e) & ~seen;
            (light ? water : seen) |= drawn(art_.materials->opaque, e) & ~seen;
        }
        return water;
    }

    // The pixels of a cell that art over the walker covers, leaves left out.
    std::uint64_t over_pixels(const WorldCell& cell) const {
        std::uint64_t over = 0;
        for (const int bg : front_to_back_) {
            const std::uint16_t e = cell.entry[static_cast<std::size_t>(bg)];
            if (!e || !world_.over_layer(bg) || is_canopy(e)) continue;
            over |= drawn(art_.materials->opaque, e) & ~drawn(art_.materials->leaves, e);
        }
        return over;
    }

private:
    std::uint8_t crowns_below(const WorldCell& cell) const {
        const int ground = world_.ground_layer();
        for (int bg = 0; bg < 4; ++bg) {
            const std::uint16_t e = cell.entry[static_cast<std::size_t>(bg)];
            if (bg == ground ? !e || !is_canopy(e) : e && world_.world_layer(bg) && !world_.light_layer(bg)) return 0;
        }
        return static_cast<std::uint8_t>(tile_forest_[cell.entry[static_cast<std::size_t>(ground)] & 0x3FFu] >> HeightModel::kForestSinkShift);
    }
    static std::uint64_t drawn(const TileMaterials::Masks& masks, std::uint16_t e) {
        return flipped_tile_mask(masks[e & 0x3FFu], (e & 0x0400u) != 0, (e & 0x0800u) != 0);
    }
    bool is_canopy(std::uint16_t e) const {
        return tile_forest_ && (tile_forest_[e & 0x3FFu] & HeightModel::kForestCanopy) != 0;
    }

    const WorldMap& world_;
    const std::uint8_t* tile_forest_;
    const PlanArt& art_;
    TileMaterials::Masks as_ground_{};  // pixels of each tile painted as his ground is
    std::array<int, 4> front_to_back_{0, 1, 2, 3};
};

}  // namespace log2v::detail
