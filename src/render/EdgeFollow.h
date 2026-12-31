// Where the view stands past a map's edge. The game's camera eases after the walker and stops where
// its screen meets the edge. With a map stitched there the view goes on as that camera would: by the
// same law and after his place, not his picture, whose middle shifts with every blow he strikes.
#pragma once

#include <algorithm>
#include <cmath>

namespace log2v {

class EdgeFollow {
public:
    struct Axis {
        float camera = 0, last = 0;  // of the game's screen on the map, and as far as it goes; px
        float place = 0;             // the walker's
        bool before = false, beyond = false;  // a map is stitched at either end
    };
    // The camera makes up this share of the way in a frame: walking at 1.25 px a frame, he is 16 px
    // ahead of the place it holds him at, on both cartridges.
    static constexpr float kShare = 1.25f / 16.0f;

    // How far the view stands from the game's camera; `frames` have passed since the last time.
    float follow(const Axis& a, float hold, int frames) {
        constexpr int kCut = 30;  // frames without a picture: nothing to go on from
        const float off = a.place - hold - a.camera;
        float aim = 0;
        if (a.before && a.camera <= 0) aim = std::min(off, 0.0f);
        else if (a.beyond && a.camera >= a.last) aim = std::max(off, 0.0f);
        shift_ = frames > kCut ? aim : aim + (shift_ - aim) * std::pow(1.0f - kShare, static_cast<float>(std::max(frames, 0)));
        return shift_;
    }
    // Over a seam: the view stood at `view` on the map he has come to, whose camera is at `camera`.
    void cross(float view, float camera) { shift_ = view - camera; }

private:
    float shift_ = 0;
};

}  // namespace log2v
