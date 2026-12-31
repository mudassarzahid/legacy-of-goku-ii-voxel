// Putting the running game into a chosen field area, and naming the area a
// saved state shows.
//
// The game moves between areas through the exit records of its area table
// (gba/FieldAreas.h: a trigger box, the destination region / area and the
// arrival point). A warp rewrites the exits of the area the player stands in,
// in the emulator's copy of the cartridge, so that each leads to the wanted
// area, then walks the player into the nearest one with the D-pad. The game
// itself runs the transition, so the area loads exactly as when played to,
// with its own fade, music and scripts. Nothing is hard-coded: the exits, the
// walk map and the player come from the ROM and the work RAM by structure.
#pragma once

#include <string>
#include <vector>

namespace log2v {

class MgbaHost;

// The ROM area (region, local number) of the field the loaded state shows;
// false when it is no field the ROM's table holds. Runs a few frames.
bool identify_loaded_area(MgbaHost& host, int* region, int* sub);

// From the loaded state (a field with a reachable exit), plays on until the
// player stands in area (region, sub). The exits are restored afterwards.
// `message` says what went wrong, or what happened.
bool warp_to_area(MgbaHost& host, int region, int sub, std::string* message);

// warp_to_area from the loaded state; where that cannot get there (no exit
// in reach, a story scene in the way), from each of the saved states in
// `bases` (directories holding state.ss) in turn. When none gets there the
// loaded state is put back. `message` says which state it went from.
bool warp_with_fallback(MgbaHost& host, int region, int sub, const std::vector<std::string>& bases,
                        std::string* message);

// Appends `rom_area=R/S` to each state directory's view.ini that lacks it;
// returns how many it stamped.
int stamp_state_areas(MgbaHost& host, const std::vector<std::string>& dirs);

// `log2v --stamp-areas DIR...`: opens the ROM headless and stamps the dirs.
int run_stamp_areas(const std::string& rom_path, const std::vector<std::string>& dirs);

}  // namespace log2v
