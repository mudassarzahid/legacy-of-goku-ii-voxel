#include "app/SoundStream.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>

using namespace log2v;

namespace {

constexpr unsigned kRate = 32768;
constexpr std::size_t kFrame = 549;  // of sound in one of the game's

// Notes of a sixteenth of a bar each, struck and dying away.
std::vector<std::int16_t> music(std::size_t frames) {
    constexpr float kNotes[]{220, 330, 277, 440, 247, 370, 294, 494};
    std::vector<std::int16_t> out;
    constexpr std::size_t kNote = kRate / 8;
    float phase = 0;
    for (std::size_t i = 0; i < frames; ++i) {
        phase += kNotes[i / kNote % 8] / static_cast<float>(kRate);
        const float t = static_cast<float>(i % kNote) / static_cast<float>(kNote);
        const float loud = std::min(1.0f, t * 20) * (1 - 0.7f * t) * std::min(1.0f, (1 - t) * 20);
        const auto v = static_cast<std::int16_t>(9000 * loud * std::sin(6.2831853f * phase));
        out.insert(out.end(), {v, v});
    }
    return out;
}

int steepest(const std::vector<std::int16_t>& s) {
    int most = 0;
    for (std::size_t i = 2; i < s.size(); i += 2) most = std::max(most, std::abs(s[i] - s[i - 2]));
    return most;
}

// Pictures of 1/60 s: the game makes some frames, the device plays one.
struct Room {
    SoundStream stream{kRate};
    std::vector<std::int16_t> game = music(kRate * 12), device, heard;
    std::size_t made = 0;
    int jumps = 0, silent = 0;

    void picture(int frames) {
        for (int i = 0; i < frames; ++i, made += kFrame) stream.add(game.data() + made * 2, kFrame);
        jumps += stream.catch_up(device.size() / 2) ? 1 : 0;
        std::vector<std::int16_t> next(kRate / 8 * 2);
        const std::size_t full = kRate / (stream.behind() ? 16 : 8);
        next.resize(stream.take(next.data(), full - std::min(full, device.size() / 2)) * 2);
        device.insert(device.end(), next.begin(), next.end());
        const std::size_t plays = std::min(device.size(), kFrame * 2);
        silent += plays < kFrame * 2 ? 1 : 0;
        heard.insert(heard.end(), device.begin(), device.begin() + static_cast<std::ptrdiff_t>(plays));
        device.erase(device.begin(), device.begin() + static_cast<std::ptrdiff_t>(plays));
    }
    std::size_t behind() const { return stream.waiting() + device.size() / 2; }
};

bool fail(const char* what, const Room& r) {
    std::fprintf(stderr, "%s: %d jumps, %d pictures with silence, %zu behind, steepest %d\n", what, r.jumps, r.silent, r.behind(), steepest(r.heard));
    return false;
}

// As fast as it is heard, nothing is touched.
bool plays_on() {
    Room r;
    for (int i = 0; i < 200; ++i) r.picture(1);
    return (r.jumps == 0 && r.silent == 0 && std::equal(r.heard.begin(), r.heard.end(), r.game.begin())) || fail("plays on", r);
}

// Over a seam: 85 frames of the game in ten pictures, twenty more until he has landed.
bool crosses() {
    Room r;
    for (int i = 0; i < 60; ++i) r.picture(1);
    r.stream.hold(true);
    for (int i = 0; i < 10; ++i) r.picture(i % 2 ? 8 : 9);
    for (int i = 0; i < 10; ++i) r.picture(0);
    if (r.jumps != 0 || !std::equal(r.heard.begin(), r.heard.end(), r.game.begin())) return fail("on his way", r);
    r.stream.hold(false);
    for (int i = 0; i < 200; ++i) r.picture(1);
    return (r.jumps == 1 && r.silent == 0 && r.behind() <= kRate / 5 && steepest(r.heard) <= steepest(r.game) * 5 / 4) || fail("landed", r);
}

}  // namespace

int main() { return plays_on() && crosses() ? 0 : 1; }
