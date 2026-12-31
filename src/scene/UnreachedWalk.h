// What the running game has opened of its walk map where nobody gets to.
#pragma once

#include <array>
#include <cstdint>

#include "gba/FieldMemory.h"

namespace log2v {

// Shuts what the running game has opened where nothing he can walk on touches it: the footprint of
// a figure it took off a wall (4/42 has one behind a shelf). In the heights it would be a stairway
// through the wall. `rom`: the walk map as the cartridge has it.
void shut_unreached(const std::array<std::uint8_t, kWalkBytes>& rom, std::array<std::uint8_t, kWalkBytes>* walk);

}  // namespace log2v
