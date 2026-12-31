// The rock the game paints its cliffs with, for the maps that show too little of it to
// grow a wall from (voxel/RockTexture.h). It is the same tiles everywhere, so any map with
// a wide cliff will do: the first of the cartridge that has one.
#pragma once

#include <cstdint>
#include <memory>

#include "assets/AssetPack.h"
#include "gba/FieldAreas.h"
#include "voxel/RockTexture.h"

namespace log2v {

// Null where no map has any, or the pack names no cliff tiles.
std::shared_ptr<const RockPicture> find_common_rock(const FieldAreaIndex& index, const AssetPack& assets, const std::uint8_t* palette_512);

}  // namespace log2v
