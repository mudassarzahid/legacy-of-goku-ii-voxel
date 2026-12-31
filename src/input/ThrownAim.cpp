#include "input/ThrownAim.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <tuple>
#include <utility>

namespace log2v {
namespace {

constexpr std::int32_t kSlowest = 0x80, kFastest = 0x1000;  // 8.8 px a frame
constexpr float kWidest = 1.25f;  // radians off the way he faces; further round it would leave through his back
constexpr float kStraight = 0.01f;

std::pair<std::int32_t, std::int32_t> turned(std::int32_t x, std::int32_t y, float cos, float sin) {
    const auto fx = static_cast<float>(x), fy = static_cast<float>(y);
    return {static_cast<std::int32_t>(std::lround(fx * cos - fy * sin)), static_cast<std::int32_t>(std::lround(fx * sin + fy * cos))};
}

}  // namespace

std::optional<ThrownAim::Turn> ThrownAim::turn(Known* known, const Attack& now, std::optional<float> aim) {
    const Attack& last = known->last;
    if (known->left_alone) return std::nullopt;
    Turn out;
    if (known->word < 0) {
        const std::int32_t dx = now.x - last.x, dy = now.y - last.y;
        if (dx == 0 && dy == 0) return std::nullopt;
        for (int w = 0; w + 1 < kWords && known->word < 0; ++w) {
            const auto i = static_cast<std::size_t>(w);
            if (last.words[i] != dx || last.words[i + 1] != dy) continue;
            known->word = w;
            known->lobbed = w + 3 < kWords && last.words[i + 3] != 0 && now.words[i + 2] - last.words[i + 2] == now.words[i + 3];
        }
        if (known->word < 0) return std::nullopt;  // it leaves his hand with a jump
        const std::int32_t over = dy + climb(*known, last);  // the ground
        const std::int32_t ahead = dx * now.ahead_x + over * now.ahead_y, aside = dx * now.ahead_y - over * now.ahead_x;
        const float off = aim ? std::remainder(*aim - std::atan2(static_cast<float>(now.ahead_y), static_cast<float>(now.ahead_x)), 6.2831853f) : 0.0f;
        known->left_alone = aside != 0 || ahead < kSlowest || ahead > kFastest || std::abs(off) < kStraight || std::abs(off) > kWidest;
        if (known->left_alone) return std::nullopt;
        known->cos = std::cos(off);
        known->sin = std::sin(off);
        const auto i = static_cast<std::size_t>(known->word);
        const auto [x, y] = turned(dx, over, known->cos, known->sin);
        out.x = last.x + x;
        out.y = last.y + y - climb(*known, last);
        std::tie(out.vx, out.vy) = turned(now.words[i], now.words[i + 1] + climb(*known, now), known->cos, known->sin);
        out.vy -= climb(*known, now);
    } else {
        const auto i = static_cast<std::size_t>(known->word);
        const std::int32_t was_x = last.words[i], was_y = last.words[i + 1] + climb(*known, last);
        const std::int32_t gain_x = now.words[i] - was_x, gain_y = now.words[i + 1] + climb(*known, now) - was_y;
        if (gain_x == 0 && gain_y == 0) return std::nullopt;
        // Stopped or sent elsewhere is the game's own business.
        if (std::abs(gain_x) + std::abs(gain_y) >= std::max(std::abs(was_x), std::abs(was_y))) {
            known->left_alone = true;
            return std::nullopt;
        }
        const auto [x, y] = turned(gain_x, gain_y, known->cos, known->sin);
        out.vx = was_x + x;
        out.vy = was_y + y - climb(*known, now);
        out.x = now.x;
        out.y = now.y;
    }
    out.word = known->word;
    return out;
}

std::vector<std::optional<ThrownAim::Turn>> ThrownAim::follow(const std::vector<Attack>& attacks, std::optional<float> aim) {
    std::vector<Known> still;
    std::vector<std::optional<Turn>> turns;
    for (const Attack& a : attacks) {
        const auto it = std::find_if(known_.begin(), known_.end(), [&](const Known& k) { return k.last.id == a.id && k.last.kind == a.kind; });
        Known k = it == known_.end() ? Known{} : *it;
        turns.push_back(it == known_.end() ? std::nullopt : turn(&k, a, aim));
        k.last = a;
        if (const std::optional<Turn>& t = turns.back()) {
            k.last.x = t->x;
            k.last.y = t->y;
            k.last.words[static_cast<std::size_t>(t->word)] = t->vx;
            k.last.words[static_cast<std::size_t>(t->word) + 1] = t->vy;
        }
        still.push_back(k);
    }
    known_ = std::move(still);
    return turns;
}

}  // namespace log2v
