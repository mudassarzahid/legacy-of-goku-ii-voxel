// The picture on a modelled screen (AssetPack.h, `screen`): a television's channel stays the game's
// own, moving as it moves there, behind the opening its model has for it.
#pragma once

#include <vector>

#include "core/Math.h"
#include "render/TerrainBuild.h"

namespace log2v {

// A screen as it stands in the world: its picture on the map, art px, and where that stands.
struct PlacedScreen {
    float x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    Vec3 foot{};  // of its lower left corner, world px

    int layers = 0;  // PropOverride::Screen

    // Whether a sprite with this box of art px is a part of the picture.
    bool shows(float left, float top, float right, float bottom) const {
        constexpr float kSlack = 2.0f;
        return layers == 0 && left >= x0 - kSlack && right <= x1 + kSlack && top >= y0 - kSlack && bottom <= y1 + kSlack;
    }
};

// `foot`: where the prop's model stands (RendererTerrain's prop_place).
PlacedScreen place_screen(const MatchedProp& prop, const PropOverride::Screen& s, const Vec3& foot);

// Hangs the map's tiles of that picture where the screen is.
void hang_picture(const WorldMap& world, const PlacedScreen& screen, TerrainMesh* mesh);

}  // namespace log2v
