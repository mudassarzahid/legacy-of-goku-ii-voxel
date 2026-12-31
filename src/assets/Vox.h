// MagicaVoxel .vox models (the first model of a file, with its palette).
//
// Convention for replacement models: +x is the model's right, +z is up, and
// the model faces -y (MagicaVoxel's front view); the pivot is the centre of
// the bottom face, which stands on the character's feet. One voxel is one GBA
// pixel unless the pack entry scales it.
#pragma once

#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace log2v {

struct VoxModel {
    int size_x = 0, size_y = 0, size_z = 0;
    struct Voxel {
        std::uint8_t x, y, z, color;  // color: palette index 1..255
    };
    std::vector<Voxel> voxels;
    std::uint8_t max_color = 0;  // the highest its voxels have, 255 apart
    std::array<std::uint32_t, 256> palette{};  // RGBA (R in the low byte)
};

bool load_vox(const std::string& path, VoxModel* model, std::string* error);

}  // namespace log2v
