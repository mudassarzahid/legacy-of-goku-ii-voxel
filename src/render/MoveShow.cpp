#include "render/MoveShow.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace log2v {
namespace {

using Light = std::array<float, 3>;
constexpr Light kCyan{0.35f, 0.75f, 1.0f}, kGold{1.0f, 0.80f, 0.25f}, kWhite{0.85f, 0.88f, 1.0f}, kPink{1.0f, 0.45f, 0.75f}, kFire{1.0f, 0.45f, 0.15f};

enum class Kind { Kick, Spin, Smash, Slash, Flurry, Lob, Cannon, Burst, Stun, Wave, Scatter, Fist, Blade, Bomb };

// Gohan, Piccolo, Vegeta, Trunks, Goku.
constexpr std::array<std::array<Kind, 3>, 5> kKinds{{
    {Kind::Kick, Kind::Lob, Kind::Wave},
    {Kind::Spin, Kind::Cannon, Kind::Scatter},
    {Kind::Smash, Kind::Burst, Kind::Fist},
    {Kind::Slash, Kind::Stun, Kind::Blade},
    {Kind::Flurry, Kind::Wave, Kind::Bomb},
}};

Kind kind_of(int fighter, int move) {
    return kKinds[static_cast<std::size_t>(std::clamp(fighter, 0, 4))][static_cast<std::size_t>(std::clamp(move, 0, 2))];
}

std::string frame(const char* clip, int n) { return std::string(clip) + "_" + std::to_string(n) + ".vox"; }

// The clip from `from` on, `ticks` a frame, holding its last.
void play(MoveShow* s, int t, const char* clip, int frames, int from, int ticks, int until = 1 << 20) {
    if (t >= from && t < until) s->pose = frame(clip, std::min((t - from) / ticks, frames - 1));
}

void play_round(MoveShow* s, int t, const char* clip, int frames, int from, int ticks, int until) {
    if (t >= from && t < until) s->pose = frame(clip, (t - from) / ticks % frames);
}

// A burst of the model's frames `first` to `last`.
void burst(MoveShow* s, int t, const char* model, int first, int last, int from, int ticks, float ahead, float up, float size, const Light& light) {
    const int n = first + (t - from) / ticks;
    if (t < from || n > last) return;
    s->effects.push_back({frame((std::string(model) + "/f").c_str(), 0), ahead, up, 0, size * (0.8f + 0.12f * static_cast<float>(n - first)), 0, light});
    s->effects.back().model = std::string(model) + "/f" + std::to_string(n) + ".vox";
}

float share(int t, int from, int to) { return std::clamp(static_cast<float>(t - from) / static_cast<float>(to - from), 0.0f, 1.0f); }

void gather(MoveShow* s, int t, int from, int to) {
    if (t >= from && t < to) s->charge = std::sin(3.14159f * std::min(1.0f, 0.15f + 0.85f * share(t, from, to))) * 0.4f + 0.6f * share(t, from, to);
}

void ball(MoveShow* s, const std::string& model, float ahead, float up, float size, const Light& light, float aside = 0, float spin = 0) {
    s->effects.push_back({model, ahead, up, aside, size, spin, light});
}

}  // namespace

int show_length(int fighter, int move) {
    switch (kind_of(fighter, move)) {
        case Kind::Kick: case Kind::Smash: case Kind::Fist: return 120;
        case Kind::Slash: case Kind::Scatter: case Kind::Blade: return 134;
        case Kind::Spin: case Kind::Lob: case Kind::Burst: return 142;
        default: return kShowLength;
    }
}

MoveShow show_rest(int tick) {
    MoveShow s;
    if (tick % 170 < 9) s.pose = "idle_1.vox";
    return s;
}

MoveShow show_move(int fighter, int move, int tick) {
    MoveShow s = show_rest(40);
    const int t = tick < 0 ? 0 : tick % show_length(fighter, move);
    const auto beat = static_cast<float>(t);
    switch (kind_of(fighter, move)) {
        case Kind::Kick:
            play_round(&s, t, "exert", 4, 12, 6, 54);
            gather(&s, t, 12, 54);
            play(&s, t, "kick", 4, 54, 6, 92);
            if (t >= 60 && t < 74) ball(&s, "slash_arc/f" + std::to_string(std::min((t - 60) / 5, 2)) + ".vox", 11, 11, 0.8f, kGold);
            burst(&s, t, "hit_star", 1, 5, 66, 4, 19, 13, 1.1f, kGold);
            burst(&s, t, "shockwave_white", 0, 3, 67, 4, 20, 12, 1.0f, kWhite);
            s.flash = 0.5f * (1.0f - share(t, 66, 78)) * static_cast<float>(t >= 66);
            break;
        case Kind::Spin:
            play_round(&s, t, "exert", 4, 12, 6, 44);
            gather(&s, t, 12, 44);
            play_round(&s, t, "spin", 6, 44, 3, 116);
            if (t >= 44 && t < 116) {
                for (int i = 0; i < 2; ++i) ball(&s, "aura_ring/f" + std::to_string((t / 4 + i) % 4) + ".vox", 0, 5.0f + 9.0f * static_cast<float>(i), 0.9f + 0.1f * std::sin(beat * 0.5f), kWhite, 0, beat * 0.45f);
                s.charge = 0.5f;
            }
            burst(&s, t, "hit_star", 1, 5, 62, 4, 17, 13, 0.9f, kGold);
            burst(&s, t, "hit_star", 1, 5, 82, 4, 17, 8, 0.9f, kGold);
            burst(&s, t, "hit_star", 1, 5, 100, 4, 17, 15, 1.1f, kGold);
            break;
        case Kind::Smash:
            play(&s, t, "smash", 3, 12, 12, 52);
            gather(&s, t, 14, 52);
            play(&s, t, "smash", 1, 52, 4);
            if (t >= 52 && t < 100) s.pose = frame("smash", std::min(3 + (t - 52) / 4, 5));
            if (t >= 44 && t < 56) s.lift = 5.0f * std::sin(3.14159f * share(t, 44, 56));
            burst(&s, t, "shockwave_white", 0, 3, 57, 5, 14, 5, 1.7f, kWhite);
            burst(&s, t, "explosion_fire", 0, 2, 58, 5, 14, 4, 0.9f, kFire);
            burst(&s, t, "smoke_puff", 0, 2, 68, 7, 22, 4, 0.8f, {0.2f, 0.2f, 0.25f});
            burst(&s, t, "smoke_puff", 0, 2, 70, 7, 6, 3, 0.7f, {0.2f, 0.2f, 0.25f});
            s.flash = 0.7f * (1.0f - share(t, 57, 72)) * static_cast<float>(t >= 57);
            break;
        case Kind::Slash:
            play_round(&s, t, "exert", 3, 12, 7, 48);
            gather(&s, t, 12, 48);
            play(&s, t, "overhead", 7, 48, 4, 76);
            play(&s, t, "sweep", 4, 76, 5, 104);
            if (t >= 60 && t < 100) ball(&s, "slash_cross/f" + std::to_string(std::min((t - 60) / 10, 3)) + ".vox", 17, 14, 1.0f + 0.35f * share(t, 60, 100), kGold);
            burst(&s, t, "hit_star", 1, 5, 84, 4, 18, 14, 1.2f, kWhite);
            s.flash = 0.6f * (1.0f - share(t, 84, 96)) * static_cast<float>(t >= 84);
            break;
        case Kind::Flurry:
            play_round(&s, t, "exert", 4, 10, 6, 34);
            gather(&s, t, 10, 34);
            if (t >= 34 && t < 124) {
                const int blow = (t - 34) / 9;
                s.pose = frame(blow % 2 ? "punch_l" : "punch_r", std::min((t - 34) % 9 / 2, 3));
                s.charge = 0.25f;
                burst(&s, (t - 34) % 9, "hit_star", 1, 3, 3, 2, 16.0f + 2.0f * static_cast<float>(blow % 3), 10.0f + 3.0f * static_cast<float>(blow * 2 % 4), 0.8f, kGold);
            }
            burst(&s, t, "shockwave_white", 0, 3, 116, 4, 18, 13, 1.3f, kWhite);
            break;
        case Kind::Lob:
            play_round(&s, t, "exert", 4, 10, 6, 40);
            gather(&s, t, 10, 40);
            play(&s, t, "ki_blast", 3, 40, 6, 104);
            if (t >= 22 && t < 52) ball(&s, "orb_gold/f1.vox", 9, 13, 0.2f + 0.4f * share(t, 22, 50), kGold);
            if (t >= 52 && t < 94) {
                const float u = share(t, 52, 94);
                ball(&s, "orb_gold/f" + std::to_string(1 + t / 5 % 2) + ".vox", 9 + 29 * u, 13 - 10 * u + 22 * std::sin(3.14159f * u), 0.65f, kGold, 0, beat * 0.3f);
            }
            burst(&s, t, "explosion_gold", 0, 2, 94, 7, 38, 6, 0.85f, kGold);
            s.flash = 0.6f * (1.0f - share(t, 94, 112)) * static_cast<float>(t >= 94);
            break;
        case Kind::Cannon:
        case Kind::Wave: {
            const bool spiral = kind_of(fighter, move) == Kind::Cannon;
            const std::string beam = spiral ? "beam_spiral/" : "beam_cyan/";
            const Light light = spiral ? kPink : kCyan;
            const bool cups = fighter == 4;  // Goku holds it at his side
            if (t >= 10 && t < 56) s.pose = cups ? "kame_charge.vox" : frame("ki_blast", 0);
            gather(&s, t, 10, 56);
            if (t >= 14 && t < 56) ball(&s, std::string(spiral ? "orb_gold/f0.vox" : "orb_cyan/f0.vox"), cups ? 3.0f : 8.0f, cups ? 10.0f : 14.0f, 0.2f + 0.7f * share(t, 14, 54), light, cups ? 1.4f : 0.0f, beat * 0.4f);
            play(&s, t, "ki_blast", 2, 56, 4, 134);
            if (t >= 58 && t < 134) {
                s.charge = 0.55f;
                const float reach = std::min(64.0f, 4.5f * static_cast<float>(t - 57)), thin = 0.80f + 0.10f * std::sin(beat * 1.3f) - 0.65f * share(t, 122, 134);
                constexpr float kFrom = 10, kHigh = 14;
                for (float at = 0; at + 8 <= reach; at += 8) ball(&s, beam + "seg_8.vox", kFrom + at + 4, kHigh, 1.0f, light);
                for (MoveShow::Effect& e : s.effects) e.size = std::max(0.25f, thin) * 1.05f;
                ball(&s, beam + (spiral ? "tip_" : "head_") + std::to_string(t / 3 % 2) + ".vox", kFrom + reach + 3, kHigh, 1.05f, light);
                ball(&s, beam + "flare_" + std::to_string(t / 3 % 2) + ".vox", kFrom - 1, kHigh, 0.75f, light);
            }
            break;
        }
        case Kind::Burst:
            if (t >= 10 && t < 54) s.pose = frame("bigbang", 0);
            gather(&s, t, 10, 54);
            if (t >= 14 && t < 54) ball(&s, "orb_cyan/f0.vox", 11, 14, 0.25f + 1.25f * share(t, 14, 52), kCyan, 0, beat * 0.3f);
            if (t >= 54 && t < 112) s.pose = frame("bigbang", std::min(1 + (t - 54) / 5, 3));
            if (t >= 54 && t < 80) ball(&s, "orb_cyan/f" + std::to_string(1 + t / 4 % 2) + ".vox", 11 + 30 * share(t, 54, 80), 14, 0.95f, kCyan, 0, beat * 0.3f);
            burst(&s, t, "shockwave_white", 0, 3, 80, 5, 40, 14, 1.6f, kCyan);
            burst(&s, t, "explosion_gold", 0, 2, 82, 7, 40, 13, 1.0f, kCyan);
            s.flash = 1.0f * (1.0f - share(t, 80, 104)) * static_cast<float>(t >= 80);
            break;
        case Kind::Stun:
            play_round(&s, t, "exert", 3, 10, 7, 44);
            gather(&s, t, 10, 44);
            if (t >= 22 && t < 48) ball(&s, "orb_gold/f1.vox", 9, 14, 0.2f + 0.6f * share(t, 22, 46), kGold);
            play(&s, t, "ki_blast", 3, 44, 5, 112);
            if (t >= 48 && t < 76) ball(&s, "orb_gold/f1.vox", 9 + 29 * share(t, 48, 76), 14, 0.9f, kGold, 0, beat * 0.4f);
            burst(&s, t, "explosion_fire", 0, 2, 76, 6, 38, 13, 0.8f, kFire);
            // Whom it meets stands still, seeing stars.
            if (t >= 88 && t < 146)
                for (int i = 0; i < 3; ++i) {
                    const float a = beat * 0.12f + 2.094f * static_cast<float>(i);
                    ball(&s, "hit_star/f1.vox", 38 + 8 * std::cos(a), 20 + 3 * std::sin(a), 0.34f, kGold, 0, a * 2);
                }
            s.flash = 0.7f * (1.0f - share(t, 76, 94)) * static_cast<float>(t >= 76);
            break;
        case Kind::Scatter:
            if (t >= 10 && t < 46) s.pose = frame("ki_blast", 0);
            gather(&s, t, 10, 46);
            play(&s, t, "ki_blast", 3, 46, 5, 110);
            if (t >= 18 && t < 50) ball(&s, "orb_gold/f1.vox", 8, 14, 0.1f + 0.4f * share(t, 18, 48), kGold, 0, beat * 0.3f);
            if (t >= 50 && t < 84)
                for (int i = -1; i <= 1; ++i) ball(&s, "ki_blast/f0.vox", 9 + 36 * share(t, 50, 84), 14, 0.8f, kGold, 0.42f * static_cast<float>(i));
            for (int i = -1; i <= 1; ++i) {
                const std::size_t before = s.effects.size();
                burst(&s, t, "explosion_gold", 0, 2, 84 + 3 * i, 5, 44, 13, 0.45f, kGold);
                if (s.effects.size() > before) s.effects.back().aside = 0.42f * static_cast<float>(i);
            }
            break;
        case Kind::Fist:
            play_round(&s, t, "exert", 4, 10, 6, 48);
            gather(&s, t, 10, 48);
            play(&s, t, "punch_r", 4, 48, 4, 92);
            if (t >= 20 && t < 60) ball(&s, "orb_cyan/f0.vox", t < 48 ? 7.0f : 14.0f, t < 48 ? 10.0f : 14.0f, 0.3f + 0.75f * share(t, 20, 46), kCyan, t < 48 ? 0.9f : 0.0f, beat * 0.4f);
            burst(&s, t, "shockwave_white", 0, 3, 58, 4, 21, 14, 1.3f, kCyan);
            burst(&s, t, "hit_star", 1, 5, 58, 4, 20, 14, 1.3f, kWhite);
            s.flash = 0.9f * (1.0f - share(t, 58, 76)) * static_cast<float>(t >= 58);
            break;
        case Kind::Blade:
            play_round(&s, t, "exert", 3, 10, 7, 46);
            gather(&s, t, 10, 46);
            play(&s, t, "overhead", 7, 46, 5, 118);
            if (t >= 62 && t < 100) ball(&s, "slash_arc/f" + std::to_string(std::min((t - 62) / 6, 2)) + ".vox", 12 + 34 * share(t, 62, 100), 13, 0.9f + 0.5f * share(t, 62, 100), kGold);
            burst(&s, t, "hit_star", 1, 5, 98, 4, 44, 14, 1.2f, kGold);
            break;
        case Kind::Bomb:
            if (t >= 10 && t < 92) s.pose = frame("exert", 2);
            gather(&s, t, 10, 92);
            if (t >= 16 && t < 92) ball(&s, "spirit_bomb/f" + std::to_string(3 + t / 6 % 2) + ".vox", 0, 37 + 3 * share(t, 16, 90), 0.12f + 0.60f * share(t, 16, 90), kCyan, 0, beat * 0.1f);
            play(&s, t, "ki_blast", 3, 92, 5, 140);
            if (t >= 92 && t < 118) ball(&s, "spirit_bomb/f4.vox", 40 * share(t, 92, 118), 40 - 26 * share(t, 92, 118), 0.72f, kCyan, 0, beat * 0.1f);
            burst(&s, t, "shockwave_white", 0, 3, 118, 6, 40, 12, 2.0f, kCyan);
            s.flash = 1.2f * (1.0f - share(t, 118, 150)) * static_cast<float>(t >= 118);
            break;
    }
    return s;
}

int move_text(int fighter, int move) {
    constexpr std::array<int, 3> kFirst{156, 166, 176};  // each with the names of the five, then what they do
    return kFirst[static_cast<std::size_t>(std::clamp(move, 0, 2))] + std::clamp(fighter, 0, 4);
}

MoveBadge move_badge(int fighter, int move) {
    switch (kind_of(fighter, move)) {
        case Kind::Kick: return {"hit_star/f1.vox", 0.3f};
        case Kind::Spin: return {"aura_ring/f0.vox", 0.3f};
        case Kind::Smash: return {"shockwave_white/f0.vox", 0.3f};
        case Kind::Slash: return {"slash_cross/f0.vox", 0.4f};
        case Kind::Flurry: return {"hit_star/f1.vox", 0.6f};
        case Kind::Lob: return {"orb_gold/f0.vox", 0.4f};
        case Kind::Cannon: return {"beam_spiral/seg_16.vox", 1.3f};
        case Kind::Burst: return {"orb_cyan/f0.vox", 0.4f};
        case Kind::Stun: return {"orb_gold/f1.vox", 0.4f};
        case Kind::Wave: return {"beam_cyan/head_0.vox", 1.2f};
        case Kind::Scatter: return {"ki_blast/f0.vox", 1.2f};
        case Kind::Fist: return {"orb_ice/f0.vox", 0.4f};
        case Kind::Blade: return {"slash_arc/f0.vox", 0.3f};
        case Kind::Bomb: return {"spirit_bomb/f3.vox", 0.4f};
    }
    return {"hit_star/f1.vox", 0.0f};
}

std::array<float, 3> move_light(int fighter, int move) {
    switch (kind_of(fighter, move)) {
        case Kind::Burst: case Kind::Wave: case Kind::Fist: case Kind::Bomb: return kCyan;
        case Kind::Cannon: return kPink;
        case Kind::Spin: case Kind::Smash: return kWhite;
        default: return kGold;
    }
}

}  // namespace log2v
