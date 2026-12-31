#include "app/SoundStream.h"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace log2v {

void SoundStream::add(const std::int16_t* samples, std::size_t frames) {
    if (at_ > rate_) {
        samples_.erase(samples_.begin(), samples_.begin() + static_cast<std::ptrdiff_t>(at_ * 2));
        at_ = 0;
    }
    samples_.insert(samples_.end(), samples, samples + frames * 2);
}

std::size_t SoundStream::take(std::int16_t* out, std::size_t frames) {
    frames = std::min(frames, waiting());
    std::copy_n(samples_.begin() + static_cast<std::ptrdiff_t>(at_ * 2), frames * 2, out);
    at_ += frames;
    return frames;
}

void SoundStream::clear() {
    samples_.clear();
    at_ = 0;
    late_ = 0;
}

bool SoundStream::catch_up(std::size_t in_device) {
    constexpr int kPatience = 20;   // pictures it looks for a good place
    constexpr float kAlike = 0.7f;
    // A quarter of a second behind is not heard yet. The jump leaves less than that.
    const std::size_t most = rate_ / 4, choice = rate_ / 16;
    if (held_ || in_device + waiting() <= most || waiting() < choice + 2 * fade()) {
        late_ = 0;
        return false;
    }
    const std::size_t end = samples_.size() / 2, last = end - fade();
    const Likeness there = most_alike(std::max(at_ + fade(), last - choice), last);
    if (there.share < kAlike && ++late_ < kPatience) return false;
    jump(there);
    late_ = 0;
    return true;
}

// Where between two places it goes on most like it does here, for as long as the fade: looked for in
// steps of 8 frames, then closer.
SoundStream::Likeness SoundStream::most_alike(std::size_t first, std::size_t last) const {
    const auto mono = [&](std::size_t frame) { return static_cast<float>(samples_[frame * 2]) + static_cast<float>(samples_[frame * 2 + 1]); };
    const auto alike = [&](std::size_t to, std::size_t step) {
        float both = 0, here = 1, there = 1;
        for (std::size_t i = 0; i < fade(); i += step) {
            const float a = mono(at_ + i), b = mono(to + i);
            both += a * b;
            here += a * a;
            there += b * b;
        }
        return both / std::sqrt(here * there);
    };
    constexpr std::size_t kStep = 8;
    Likeness best;
    for (std::size_t to = first; to <= last; to += kStep) {
        if (const float share = alike(to, kStep); share > best.share) best = {to, share};
    }
    const std::size_t near = best.to;
    best.share = -1;
    for (std::size_t to = std::max(first, near - std::min(near, kStep)); to <= std::min(last, near + kStep); ++to) {
        if (const float share = alike(to, 2); share > best.share) best = {to, share};
    }
    return best;
}

// As loud all the way, whether the two are the same sound or have nothing in common.
void SoundStream::jump(const Likeness& there) {
    const std::size_t n = fade();
    const float same = std::clamp(there.share, 0.0f, 1.0f);
    for (std::size_t i = 0; i < n; ++i) {
        const float turn = (static_cast<float>(i) + 0.5f) / static_cast<float>(n) * 0.5f * std::numbers::pi_v<float>;
        const float out = std::cos(turn), in = std::sin(turn), even = 1.0f / std::sqrt(1.0f + 2.0f * same * out * in);
        for (std::size_t side = 0; side < 2; ++side) {
            const auto was = static_cast<float>(samples_[(at_ + i) * 2 + side]);
            std::int16_t& is = samples_[(there.to + i) * 2 + side];
            is = static_cast<std::int16_t>(std::clamp((was * out + static_cast<float>(is) * in) * even, -32768.0f, 32767.0f));
        }
    }
    at_ = there.to;
}

}  // namespace log2v
