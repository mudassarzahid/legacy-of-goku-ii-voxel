#pragma once

// A field floating in space: the game paints a starfield (and a planet) on a
// parallax layer behind top-down art of a rock (the asteroid of area 66 on
// ALFE). The voxel view then draws a starry void instead of the
// day sky and filler ground, hangs a rocky underside below the field, and
// solves the field as a floating body rather than oblique-projection cliffs.

#include "core/Math.h"
#include "gba/Decode.h"
#include "gba/FrameSnapshot.h"
#include "scene/WorldMap.h"

namespace log2v {

struct SpaceBackdrop {
    bool active = false;
    bool planet = false;          // the backdrop shows a saturated body (a planet)
    Vec3 planet_light{0.62f, 0.55f, 0.96f};  // its lit and shaded colours (0..1)
    Vec3 planet_dark{0.39f, 0.21f, 0.86f};
    Vec3 lava{};  // live emission colour, black for a planet without fissures
};

// Reads the enabled, non-blended parallax layers (not world layers): a
// backdrop that is mostly black with sparse near-white specks is space.
// Measured on BG3: 95.7% black, 0.38% white/grey stars, 2.7%
// saturated blue (the planet), 1.2% other.
SpaceBackdrop detect_space_backdrop(const Scene& scene, const FrameSnapshot& snapshot,
                                    const WorldMap& world);

}  // namespace log2v
