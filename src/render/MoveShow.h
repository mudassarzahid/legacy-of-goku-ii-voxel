// How a fighter shows his moves on the menu's stage: his poses from the clips he has in the game,
// and the blows, balls and beams that go with them, tick by tick.
#pragma once

#include <array>
#include <string>
#include <vector>

namespace log2v {

constexpr float kShowYaw = 1.05f;  // he looks this far to the right, not at the viewer
constexpr int kShowLength = 170;   // ticks the longest takes

struct MoveShow {
    struct Effect {
        std::string model;             // under models/characters/projectiles
        float ahead = 0, up = 0;       // of his feet, world px
        float aside = 0;               // off to a side, as an angle
        float size = 1, spin = 0;
        std::array<float, 3> light{};  // round it
    };
    std::string pose = "idle_0.vox";
    float lift = 0;     // off the ground
    float charge = 0;   // how his aura flares, 0..1
    float flash = 0;    // where it strikes
    std::vector<Effect> effects;
};

struct MoveBadge {
    const char* model;
    float yaw;
};

// Ticks until it begins again.
int show_length(int fighter, int move);
// He stands there and blinks now and then.
MoveShow show_rest(int tick);
// `fighter` as in GameMenu; move 0 the melee technique, 1 the energy attack, 2 the special one.
MoveShow show_move(int fighter, int move, int tick);
// The menu's text with its name; its description lies five further on.
int move_text(int fighter, int move);
MoveBadge move_badge(int fighter, int move);
std::array<float, 3> move_light(int fighter, int move);

}  // namespace log2v
