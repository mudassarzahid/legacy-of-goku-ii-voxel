// What one looks down on from a map that ends high in the air: the canyon, the valley or the
// forest of an overlook.
//
// Only that one map's layers show it, but the land goes on: the maps joined to it look down on the
// same, in the same place of the world, so that going over the seam changes nothing. A map further
// on ends over the clouds as any does, and the forest is gone there within a second.
#include <algorithm>
#include <cmath>

#include "render/ParallaxRelief.h"
#include "render/Renderer.h"
#include "render/RendererCommon.h"

namespace log2v {

const Renderer::LandBelow* Renderer::land_below(const AreaSpec& area, const std::uint8_t* palette_512) {
    const auto [at, fresh] = lands_below_.try_emplace(area.fmap_addr);
    const bool has_backdrop = std::any_of(area.layers.begin(), area.layers.end(), [](const AreaLayerSpec& l) { return l.parallax && !l.blended; });
    WorldMap world;
    if (fresh && has_backdrop && world.load_from_rom(area, area_index_, {})) {
        auto below = std::make_unique<LandBelow>();
        const RomBackdrop back = rom_backdrop(area, area_index_, world, palette_512, &below->land);
        below->vista = back.landscape;
        if (below->land.active()) at->second = std::move(below);
    }
    return at->second.get();
}

std::uint32_t Renderer::overlook_from(const AreaSpec& area, const std::vector<NeighborLink>& links, const std::uint8_t* palette_512) {
    if (land_below(area, palette_512)) return area.fmap_addr;
    if (look_round(area, palette_512).clouds) return 0;
    for (const NeighborLink& l : links) {
        const AreaSpec* beside = rooms_.contains(l.neighbor_fmap) ? nullptr : area_index_.find(l.neighbor_fmap);
        if (beside && land_below(*beside, palette_512)) return beside->fmap_addr;
    }
    return 0;
}

void Renderer::look_below(const FrameSnapshot& snapshot, const Scene& scene, const WorldMap& world, const ResolvedPalette& pal) {
    below_of_ = 0;
    land_ = &own_land_;
    if (space_.active) {
        own_land_ = ParallaxLand{};
        return;
    }
    const AreaSpec* on = scene.field && pal.from_rom && world.valid() ? area_index_.find(world.rom_map()) : nullptr;
    if (on) below_of_ = overlook_from(*on, current_links_, pal.master.data());
    if (below_of_) land_ = &lands_below_.at(below_of_)->land;
    else update_parallax_land(scene, snapshot, world, pal.bg_faded ? pal.master.data() : nullptr, &own_land_);
}

// Where the walk map of the overlook begins, world px of the map he is on, and how high its level zero lies.
void Renderer::place_below(const WorldMap& world) {
    const Vec3 was = below_at_;
    const int was_zero = below_zero_;
    below_at_ = {-8.0f * static_cast<float>(world.walk_dx()), 0.0f, -8.0f * static_cast<float>(world.walk_dy())};
    below_zero_ = heights_.plan_zero();
    if (below_of_ && below_of_ != world.rom_map()) {
        const auto link = std::find_if(current_links_.begin(), current_links_.end(), [this](const NeighborLink& l) { return l.neighbor_fmap == below_of_; });
        if (link != current_links_.end()) {
            below_at_.x += static_cast<float>(link->off_x_px);
            below_at_.z += static_cast<float>(link->off_y_px);
        }
        if (plans_ && heights_.planned()) below_at_.y = 8.0f * static_cast<float>(plans_->zero(below_of_) - below_zero_);
    }

    // Tiled land comes and goes softly between two maps of which only one looks down on it.
    const ParallaxLand* tiled = land_->active() && land_->vista == VistaKind::None ? land_ : nullptr;
    if (tiled == relief_land_) {
        if (tiled) relief_at_ = below_at_;
        return;
    }
    const bool walked = handoff_.valid && handoff_.area == world.area();
    if (tiled) {
        relief_land_ = tiled;
        relief_at_ = below_at_;
        relief_shown_ = walked ? 0.0f : 1.0f;
    } else if (walked) {
        if (relief_shown_ > 0.0f && !relief_leaves_) {
            relief_at_ = was + Vec3{handoff_.art_x, 8.0f * static_cast<float>(was_zero - below_zero_), handoff_.art_y};
        }
    } else if (!relief_leaves_) {
        relief_shown_ = 0.0f;
    }
    relief_leaves_ = !tiled;
}

void Renderer::ease_relief(std::uint32_t frames) {
    constexpr float kFrames = 50.0f;
    const float step = static_cast<float>(std::min<std::uint32_t>(frames, 50u)) / kFrames;
    relief_shown_ = std::clamp(relief_shown_ + (relief_leaves_ ? -step : step), 0.0f, 1.0f);
    if (relief_leaves_ && relief_shown_ <= 0.0f) relief_land_ = nullptr;
}

}  // namespace log2v
