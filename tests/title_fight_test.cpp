#include "render/TitleFight.h"
#include "render/TitleTransition.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <numbers>

using namespace log2v;

static bool transitions() {
    FrameSnapshot s;
    GameMenu page, files;
    files.page = MenuPage::FileSelect;
    files.chosen = 2;
    s.dispcnt = 0x0C00;
    s.bg[2].cnt = s.bg[3].cnt = 0x83;
    s.bldcnt = 0x0C5F;
    s.bldalpha = 0x1000;
    if (!title_transition(s, nullptr, &page) || page.shown != 0 || page.light != 1) return false;
    s.bldcnt = 0x085F;
    if (!title_transition(s, nullptr, &page)) return false;
    s.bg[2].cnt = 0x8B;
    if (title_transition(s, nullptr, &page)) return false;
    s.bg[2].cnt = 0x83;
    s.dispcnt = 0x1E40;
    for (int weight = 16; weight >= 0; --weight) {
        s.bldalpha = static_cast<std::uint16_t>(weight | ((16 - weight) << 8));
        if (!title_transition(s, &files, &page) || page.chosen != 2 || page.shown != weight / 16.f) return false;
    }
    s.bldcnt = 0x3F5F;
    s.bldalpha = 0;
    if (!title_transition(s, &files, &page) || page.light != 0) return false;
    s.dispcnt = 0x1F40;
    return !title_transition(s, &files, &page);
}

static float angle_delta(float a, float b) {
    constexpr float kTwoPi = 2.0f * std::numbers::pi_v<float>;
    float d = std::fmod(b - a + std::numbers::pi_v<float>, kTwoPi);
    if (d < 0.0f) d += kTwoPi;
    return std::abs(d - std::numbers::pi_v<float>);
}

int main(int argc, char** argv) {
    if (!transitions()) return 1;
    if (argc != 2) return 1;
    const auto files = title_clips();
    for (const auto& file : files) {
        if (!std::filesystem::is_regular_file(std::filesystem::path(argv[1]) / file)) {
            std::fprintf(stderr, "Missing %s\n", file.c_str());
            return 1;
        }
    }

    // Choreography loops seamlessly every kTitleLength ticks; camera loops every kTitleLoops * kTitleLength.
    const auto f0 = title_fight(0);
    const auto f1 = title_fight(kTitleLength);
    if (f0.cast != f1.cast || f0.lights != f1.lights) {
        std::fprintf(stderr, "Choreography does not loop seamlessly at tick %d\n", kTitleLength);
        return 1;
    }
    if (title_camera(0) != title_camera(static_cast<unsigned>(kTitleLength * kTitleLoops))) {
        std::fprintf(stderr, "Camera does not loop seamlessly at tick %d\n", kTitleLength * kTitleLoops);
        return 1;
    }

    // Nobody glides over the stone floor: on y == 0 he moves only on his legs or briefly from a blow.
    constexpr float kPushed = 2.0f, kStill = 0.05f, kFastest = 6.2f;
    float fastest = 0.0f;
    auto previous = f0;
    std::array<float, TitleFight::Count> west{}, east{};
    west.fill(1e9f);
    east.fill(-1e9f);
    std::array<int, TitleFight::Count> fly_ticks{}, air_ticks{};
    int trunks = 0;

    // Piccolo turban/cape removal & re-equip state progression check.
    int pic_stage = 0;  // 0: cape -> 1: transform_2 -> 2: nocape fight -> 3: cape_on_2 -> 4: cape end
    int pic_nocape_ticks = 0;

    for (int tick = 1; tick <= kTitleLength; ++tick) {
        const auto now = title_fight(static_cast<unsigned>(tick));
        for (std::size_t i = 0; i < now.cast.size(); ++i) {
            const auto& a = previous.cast[i];
            const auto& b = now.cast[i];
            if (!a.visible || !b.visible) continue;
            west[i] = std::min(west[i], b.x);
            east[i] = std::max(east[i], b.x);
            const float speed = std::hypot(a.x - b.x, a.y - b.y, a.z - b.z);
            fastest = std::max(fastest, speed);
            const auto shows = [](const TitleFight::Fighter& f, const char* pose) {
                return f.clip.find(pose) != std::string::npos;
            };
            const auto steps = [&](const TitleFight::Fighter& f) { return shows(f, "/run_") || shows(f, "/walk_"); };
            const bool on_floor = a.y == 0.0f && b.y == 0.0f;
            const bool walks = steps(a) || steps(b);
            const bool still = shows(a, "/idle_") && shows(b, "/idle_");
            if (b.x < -132.0f || b.x > 132.0f || b.y < 0.0f || b.y > 95.0f || b.z < -82.0f || b.z > 82.0f ||
                speed > kFastest || (on_floor && !walks && speed > (still ? kStill : kPushed)) ||
                std::ranges::find(files, b.clip) == files.end()) {
                std::fprintf(stderr, "tick %d, fighter %zu (%s) at (%.2f, %.2f, %.2f), step %.2f\n",
                             tick, i, b.clip.c_str(), b.x, b.y, b.z, speed);
                return 1;
            }
            if (shows(b, "/fly_")) ++fly_ticks[i];
            if (b.y > 8.0f) ++air_ticks[i];
        }
        const std::string& pclip = now.cast[TitleFight::Piccolo].clip;
        if (pclip.find("piccolo_nocape/") != std::string::npos) ++pic_nocape_ticks;
        if (pic_stage == 0 && pclip == "playable/piccolo_cape/transform_2.vox") pic_stage = 1;
        else if (pic_stage == 1 && pclip.find("piccolo_nocape/fly_") != std::string::npos) pic_stage = 2;
        else if (pic_stage == 2 && pclip == "playable/piccolo_cape/cape_on_2.vox") pic_stage = 3;
        else if (pic_stage == 3 && pclip.find("piccolo_cape/idle_") != std::string::npos) pic_stage = 4;

        for (const auto& e : now.lights) trunks += e.owner == TitleFight::Trunks && e.phase == 0.0f;
        previous = now;
    }

    if (pic_stage != 4 || pic_nocape_ticks < 400) {
        std::fprintf(stderr, "Piccolo turban/cape cycle incomplete: stage=%d, nocape_ticks=%d\n",
                     pic_stage, pic_nocape_ticks);
        return 1;
    }
    int fliers = 0;
    for (std::size_t i = 0; i < TitleFight::Count; ++i) {
        if (east[i] - west[i] < 110.0f) {
            std::fprintf(stderr, "fighter %zu keeps to his corner: %.0f..%.0f\n", i, west[i], east[i]);
            return 1;
        }
        if (fly_ticks[i] >= 50) ++fliers;
        if (air_ticks[i] < 150) {
            std::fprintf(stderr, "fighter %zu barely flies: air=%d fly=%d\n", i, air_ticks[i], fly_ticks[i]);
            return 1;
        }
    }
    if (fliers < 7) {
        std::fprintf(stderr, "Expected at least 7 flying fighters, got %d\n", fliers);
        return 1;
    }
    if (trunks < 10) {
        std::fprintf(stderr, "Trunks too passive: %d attacks\n", trunks);
        return 1;
    }

    // Multi-loop camera smoothness, zoom range, orbit span, and distinct focus across loops.
    const unsigned total_ticks = static_cast<unsigned>(kTitleLength * kTitleLoops);
    auto prev_cam = title_camera(0);
    float min_dist = prev_cam.dist, max_dist = prev_cam.dist;
    float max_yaw_step = 0.0f, max_target_step = 0.0f, total_yaw = 0.0f;
    for (unsigned t = 1; t <= total_ticks; ++t) {
        const auto c = title_camera(t);
        min_dist = std::min(min_dist, c.dist);
        max_dist = std::max(max_dist, c.dist);
        const float dyaw = angle_delta(prev_cam.yaw, c.yaw);
        const float dpitch = std::abs(c.pitch - prev_cam.pitch);
        const float ddist = std::abs(c.dist - prev_cam.dist);
        const float dtgt = std::hypot(c.target_x - prev_cam.target_x, c.target_y - prev_cam.target_y,
                                      c.target_z - prev_cam.target_z);
        max_yaw_step = std::max(max_yaw_step, dyaw);
        max_target_step = std::max(max_target_step, dtgt);
        total_yaw += dyaw;
        if (dyaw > 0.05f || dpitch > 0.02f || ddist > 6.5f || dtgt > 7.5f) {
            std::fprintf(stderr, "camera jerk at tick %u: dyaw=%.4f dpitch=%.4f ddist=%.2f dtgt=%.2f\n",
                         t, dyaw, dpitch, ddist, dtgt);
            return 1;
        }
        prev_cam = c;
    }
    if (min_dist > 215.0f || max_dist < 345.0f || total_yaw < 12.0f) {
        std::fprintf(stderr, "camera range too timid: dist %.0f..%.0f, total_yaw=%.2f\n",
                     min_dist, max_dist, total_yaw);
        return 1;
    }
    // Verify each loop actually focuses differently from the other loops.
    for (int a = 0; a < kTitleLoops; ++a) {
        for (int b = a + 1; b < kTitleLoops; ++b) {
            float diff = 0.0f;
            for (int t = 60; t < kTitleLength; t += 40) {
                const auto ca = title_camera(static_cast<unsigned>(a * kTitleLength + t));
                const auto cb = title_camera(static_cast<unsigned>(b * kTitleLength + t));
                diff += std::hypot(ca.target_x - cb.target_x, ca.target_z - cb.target_z) +
                        80.0f * angle_delta(ca.yaw, cb.yaw);
            }
            if (diff < 600.0f) {
                std::fprintf(stderr, "camera loops %d and %d too similar (diff=%.1f)\n", a, b, diff);
                return 1;
            }
        }
    }

    std::printf("%zu clips, max step %.2f px, %d fliers, cam dist %.0f..%.0f, orbit %.1f rad (max dyaw %.4f, dtgt %.2f)\n",
                files.size(), fastest, fliers, min_dist, max_dist, total_yaw, max_yaw_step, max_target_step);
    return 0;
}
