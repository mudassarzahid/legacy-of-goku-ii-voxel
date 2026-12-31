// How a kind of energy glows: the attack pictures of one model folder (`energy` in the pack), or the
// light round a hero while he changes (`aura`). Drawn by render/EnergyShow.
#pragma once

#include <array>
#include <cstdint>

namespace log2v {

struct EnergyStyle {
    // Beam: grown from the hands; Coil: such a beam with a thick screw round it; Bolt: crackling
    // lightning line; Ball and Dart fly, the second as a comet; Blade: a crescent that flies;
    // Star: a ball of rays; Burst: voxel explosion; Ring: waves over the ground; Shock: crisp
    // voxel spark ring; Spark: the model stays, with a flash of light; Aura: flames round a body.
    enum class Shape : std::uint8_t { Beam, Coil, Bolt, Ball, Dart, Blade, Star, Burst, Ring, Shock, Spark, Aura };
    using Colour = std::array<float, 3>;

    Shape shape = Shape::Ball;
    Colour glow{0.45f, 0.75f, 1.0f};
    Colour core{0.95f, 0.98f, 1.0f};
    Colour coil{0.75f, 0.92f, 1.0f};   // what winds round it, and its sparks
    Colour smoke{0.58f, 0.39f, 0.21f}; // outer/late smoke colour of a voxel burst
    float size = 1.0f;    // times the size the game draws it at; of a beam, px of its core's radius
    float light = 40.0f;  // px it lights the ground and the bodies round it

    bool replaces_model() const { return shape != Shape::Spark && shape != Shape::Aura; }
};

}  // namespace log2v
