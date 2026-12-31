// The game's sound on its way to the device.
//
// It mostly comes as fast as it is heard. Over a stitched seam it does not: the game plays a second
// and a half of its frames within a few pictures (AppCrossing.cpp). Nothing of that is thrown away
// while he strides over; the music plays on. Then the listener is that much behind, and catches up
// in one jump, to where it sounds most like what he would have heard next, faded over.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace log2v {

class SoundStream {
public:
    explicit SoundStream(unsigned rate = 32768) : rate_(rate) {}

    // Stereo frames, in the order the game made them.
    void add(const std::int16_t* samples, std::size_t frames);
    std::size_t waiting() const { return samples_.size() / 2 - at_; }
    // The next ones for the device; fewer where there are no more.
    std::size_t take(std::int16_t* out, std::size_t frames);
    void clear();

    // While held it falls behind as far as it must.
    void hold(bool on) { held_ = on; }
    // It has more than it should; the device had better not hold much of that.
    bool behind() const { return held_ || late_ > 0; }
    // Once a picture, with what the device still has to play: catches up if that is too much.
    // Whether it jumped.
    bool catch_up(std::size_t in_device);

private:
    struct Likeness {
        std::size_t to = 0;
        float share = -1;  // 1: the same sound
    };
    Likeness most_alike(std::size_t first, std::size_t last) const;
    void jump(const Likeness& there);
    std::size_t fade() const { return rate_ / 16; }

    unsigned rate_;
    std::vector<std::int16_t> samples_;  // left and right in turn
    std::size_t at_ = 0;                 // the next one out
    bool held_ = false;
    int late_ = 0;                       // pictures it has been too far behind
};

}  // namespace log2v
