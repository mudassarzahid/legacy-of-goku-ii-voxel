#include "input/BeamAim.h"

#include <algorithm>
#include <cmath>

namespace log2v {
namespace {

constexpr float kWidest = 1.25f;   // radians off the way he faces, as ThrownAim has it
constexpr float kStraight = 0.01f;
constexpr float kSwing = 0.1f;     // radians a frame a held beam comes after his aim
constexpr float kReach = 10.0f;    // px beyond his own width at which the game's box may still meet somebody
constexpr float kFeet = 8.0f;      // px the game holds a fighter's box above the soles of his picture

// The spare bytes of the two words (FieldBeam::along, short_of, angle).
std::uint32_t kind_with(std::uint32_t word, int along, int short_of) {
    return (word & 0xFFu) | static_cast<std::uint32_t>(std::clamp(short_of / 2, 0, 255)) << 8 | static_cast<std::uint32_t>(along & 0xFFFF) << 16;
}
std::uint32_t phase_with(std::uint32_t word, float angle) {
    return (word & 0xFFFFu) | static_cast<std::uint32_t>(std::lround(angle * (65536.0f / 6.2831853f)) & 0xFFFF) << 16;
}

}  // namespace

void BeamAim::launch(Known* k, const FieldBeam& now, std::optional<float> aim) {
    k->step_x = now.step_x;
    k->step_y = now.step_y;
    const float ahead = std::atan2(static_cast<float>(now.step_y), static_cast<float>(now.step_x));
    const float off = aim ? std::remainder(*aim - ahead, 6.2831853f) : 0.0f;
    if (now.turned() || std::abs(off) < kStraight || std::abs(off) > kWidest) {
        k->straight = true;
        return;
    }
    k->turned = true;
    k->angle = ahead + off;
    // It starts as far before his hands as the game has it, that way.
    const bool gathered = k->last.phase == FieldBeam::Gathered;
    const int far = gathered ? (now.x - k->hands_x) * now.step_x + (now.y - k->hands_y) * now.step_y : FieldBeam::kLaunch;
    const auto before = static_cast<float>(std::clamp(far, 0, 2 * FieldBeam::kLaunch));
    k->x = static_cast<float>(now.x) + before * (std::cos(k->angle) - static_cast<float>(now.step_x));
    k->y = static_cast<float>(now.y) + before * (std::sin(k->angle) - static_cast<float>(now.step_y));
    k->before = before;
    k->length = k->free = std::max(now.length, 0);
}

// Swings a held beam toward his aim. Over new ground it reaches as far as that is free, and grows on
// from there by the game's own test.
void BeamAim::sweep(Known* k, const FieldBeam& now, float aim, const Room& room) {
    const float ahead = std::atan2(static_cast<float>(k->step_y), static_cast<float>(k->step_x));
    const float off = std::remainder(aim - ahead, 6.2831853f);
    if (k->straight) {
        if (now.turned() || std::abs(off) < kStraight || std::abs(off) > kWidest) return;
        k->straight = false;
        k->turned = true;
        k->angle = ahead;
        k->before = static_cast<float>(FieldBeam::kLaunch);
        k->x = static_cast<float>(now.x);
        k->y = static_cast<float>(now.y);
        k->length = k->free = std::max(now.length, 0);
    }
    const float swing = ahead + std::clamp(off, -kWidest, kWidest) - k->angle;
    if (std::abs(swing) < kStraight) return;
    const float hands_x = k->x - k->before * std::cos(k->angle), hands_y = k->y - k->before * std::sin(k->angle);
    k->angle += std::clamp(swing, -kSwing, kSwing);
    k->x = hands_x + k->before * std::cos(k->angle);
    k->y = hands_y + k->before * std::sin(k->angle);
    if (room) k->length = std::clamp(static_cast<int>(room(k->x, k->y, k->angle, static_cast<float>(k->length))), 0, k->length);
    k->free = k->length;
    k->at_tip = false;  // the next test is of the new tip
}

void BeamAim::grown(Known* k, const FieldBeam& now) {
    const bool grew = now.length > k->length;
    if (k->at_tip) {
        if (grew) k->free = now.length;
        else k->length = k->free;
    }
    if (grew) k->length = now.length;
}

BeamAim::Turn BeamAim::place(Known* k, const std::vector<Fighter>& fighters) {
    const float dx = std::cos(k->angle), dy = std::sin(k->angle);
    float along = static_cast<float>(k->length);
    k->at_tip = !k->at_tip;
    if (!k->at_tip) {
        std::vector<float> met;
        for (const Fighter& f : fighters) {
            const float rx = f.x - k->x, ry = f.y - kFeet - k->y;
            const float at = rx * dx + ry * dy;
            if (at > 0 && at < static_cast<float>(k->length) && std::abs(ry * dx - rx * dy) < kReach + f.half) met.push_back(at);
        }
        if (met.empty()) k->at_tip = true;
        else along = met[k->next++ % met.size()];
    }
    Turn t;
    t.addr = k->last.addr;
    t.x = static_cast<int>(std::lround(k->x + dx * along));
    t.y = static_cast<int>(std::lround(k->y + dy * along));
    t.length = k->length;
    const int at = static_cast<int>(std::lround(along));
    t.kind_word = kind_with(k->last.kind_word, at, k->length - at);
    t.phase_word = phase_with(k->last.phase_word, k->angle);
    return t;
}

std::vector<BeamAim::Turn> BeamAim::follow(const std::vector<FieldBeam>& beams, const std::vector<Fighter>& fighters, std::optional<float> aim,
                                           bool sweeps, const Room& room) {
    std::vector<Known> still;
    std::vector<Turn> turns;
    for (const FieldBeam& b : beams) {
        if (b.bolt) continue;
        const auto it = std::find_if(known_.begin(), known_.end(), [&](const Known& k) {
            return k.last.addr == b.addr && k.last.vtable == b.vtable && k.last.phase <= b.phase;
        });
        Known k = it == known_.end() ? Known{} : *it;
        if (it == known_.end()) k.last = b;
        if (b.phase == FieldBeam::Gathered) {
            k.hands_x = b.x;
            k.hands_y = b.y;
        } else if (!k.turned && !k.straight) {
            launch(&k, b, aim);
        } else if (k.turned && b.phase == FieldBeam::Fired) {
            grown(&k, b);
        }
        if (sweeps && aim && b.phase == FieldBeam::Fired && it != known_.end() && (k.turned || k.straight)) sweep(&k, b, *aim, room);
        k.last = b;
        if (k.turned && b.phase == FieldBeam::Fired) turns.push_back(place(&k, fighters));
        still.push_back(k);
    }
    known_ = std::move(still);
    return turns;
}

std::vector<BeamAim::Turn> BeamAim::undo() {
    std::vector<Turn> turns;
    for (const Known& k : known_) {
        if (!k.turned || k.last.phase != FieldBeam::Fired) continue;
        turns.push_back({k.last.addr, static_cast<int>(std::lround(k.x)), static_cast<int>(std::lround(k.y)), k.length,
                         k.last.kind_word, k.last.phase_word, k.step_x, k.step_y});
    }
    known_.clear();
    return turns;
}

}  // namespace log2v
