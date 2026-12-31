// Steers energy beams off the four cardinal axes while keeping game collision
// authoritative. Clearing the beam's axis step collapses both game hitboxes onto
// its stored position, which alternates between the aimed tip and fighters along it.
#pragma once

#include <cstdint>
#include <functional>
#include <optional>
#include <vector>

#include "gba/FieldMemory.h"

namespace log2v {

class BeamAim {
public:
    // Somebody who can stand in it: the middle of his feet, map px.
    struct Fighter {
        float x = 0, y = 0;
        float half = 8;  // of his width
    };
    // What the beam has to be before the next frame.
    struct Turn {
        std::uint32_t addr = 0;
        int x = 0, y = 0, length = 0;
        std::uint32_t kind_word = 0, phase_word = 0;
        int step_x = 0, step_y = 0;
    };

    // How far a beam from x, y runs at that angle before it meets a wall, `most` at the most.
    using Room = std::function<float(float x, float y, float angle, float most)>;

    // Once a frame with all beams of his; `aim` in radians, 0 east, a quarter turn south. While he
    // `sweeps`, one that he holds swings after his aim, about his hands; else it keeps its line.
    std::vector<Turn> follow(const std::vector<FieldBeam>& beams, const std::vector<Fighter>& fighters, std::optional<float> aim,
                             bool sweeps = false, const Room& room = {});
    // The flat picture knows four ways only: those that are turned go back to the axis they had.
    std::vector<Turn> undo();

private:
    struct Known {
        FieldBeam last;
        int hands_x = 0, hands_y = 0;  // where he gathered it
        bool turned = false, straight = false;  // decided when it is fired
        int step_x = 0, step_y = 0;    // the axis the game chose
        float angle = 0;
        float x = 0, y = 0;            // its near end
        float before = 0;              // and how far that lies before his hands
        int length = 0, free = 0;      // current length, and longest free length seen
        bool at_tip = true;
        std::size_t next = 0;          // of those who stand in it
    };
    static void launch(Known* k, const FieldBeam& now, std::optional<float> aim);
    static void grown(Known* k, const FieldBeam& now);
    static void sweep(Known* k, const FieldBeam& now, float aim, const Room& room);
    static Turn place(Known* k, const std::vector<Fighter>& fighters);

    std::vector<Known> known_;
};

}  // namespace log2v
