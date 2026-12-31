// Rotates released charged attacks toward the player's aim angle.
// Detects each attack's velocity pair from its first movement step (subtracting
// vertical climb for lobbed arcs) and rotates velocity and later accelerations;
// stationary growing beams are unaffected.
#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <vector>

namespace log2v {

class ThrownAim {
public:
    static constexpr int kWords = 8;
    // An attack of his as the game has it after a frame; places and speeds are 8.8 fixed point.
    struct Attack {
        std::uint32_t id = 0, kind = 0;
        int ahead_x = 0, ahead_y = 0;  // the way the game sends it: one of them 1 or -1
        std::int32_t x = 0, y = 0;
        std::array<std::int32_t, kWords> words{};
    };
    // What it has to be instead.
    struct Turn {
        int word = 0;  // vx stands there and vy after it
        std::int32_t vx = 0, vy = 0;
        std::int32_t x = 0, y = 0;
    };

    // Once a frame with all there are; `aim` in radians, 0 east, a quarter turn south. One answer for each.
    std::vector<std::optional<Turn>> follow(const std::vector<Attack>& attacks, std::optional<float> aim);

private:
    struct Known {
        Attack last;
        int word = -1;  // where its velocity stands, once it has been let go
        bool lobbed = false, left_alone = false;
        float cos = 1.0f, sin = 0.0f;
    };
    static std::int32_t climb(const Known& known, const Attack& a) { return known.lobbed ? a.words[static_cast<std::size_t>(known.word) + 3] : 0; }
    static std::optional<Turn> turn(Known* known, const Attack& now, std::optional<float> aim);

    std::vector<Known> known_;
};

}  // namespace log2v
