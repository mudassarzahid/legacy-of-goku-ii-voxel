#pragma once

#include <array>
#include <string>
#include <vector>

namespace log2v {

constexpr int kTitleLength = 720;
constexpr int kTitleLoops = 4;

struct TitleFight {
    enum Role { Piccolo, Seventeen, Vegeta, Eighteen, Trunks, Goku, Gohan, Cell, Count };
    struct Fighter {
        std::string clip;
        float x, y, z;          // world px on the arena: y = 0 is the stone floor, +y is up, +z is front
        float size;
        float yaw, pitch, roll; // radians: yaw 0 faces +z, pitch > 0 climbs nose-up, roll banks
        bool visible;
        bool operator==(const Fighter&) const = default;
    };
    enum Effect { Hit, Warp, Cut, Shot, Shield, Cannon, Charge, Wave, Clash, Dust };
    struct Flash {
        Effect kind;
        Role owner;
        float x, y, z;
        float end_x, end_y, end_z;
        float phase;
        bool operator==(const Flash&) const = default;
    };
    struct Camera {
        float target_x, target_y, target_z;
        float yaw, pitch, dist;
        float screen_y;
        bool operator==(const Camera&) const = default;
    };
    std::array<Fighter, Count> cast;
    std::vector<Flash> lights;
    Camera camera;
    bool operator==(const TitleFight&) const = default;
};

// Full 3D arena choreography (loops every kTitleLength ticks) and multi-loop orbiting camera
// (cycles across kTitleLoops distinct focus loops) as pure functions of the elapsed tick.
TitleFight title_fight(unsigned tick);
TitleFight::Camera title_camera(unsigned tick);
std::vector<std::string> title_clips();

}  // namespace log2v
