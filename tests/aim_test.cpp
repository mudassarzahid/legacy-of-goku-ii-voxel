// Where he walks and where he looks, from keys, sticks, pointer and camera (input/AimControl).
#include <cmath>
#include <cstdio>
#include <optional>

#include "input/AimControl.h"
#include "input/ThrownAim.h"
#include "render/Camera.h"

using log2v::AimControl;
using log2v::AimInput;
using log2v::AimOutput;
using log2v::MoveIntent;
using log2v::ThrownAim;

namespace {

int failures = 0;

#define CHECK(condition)                                                          \
    do {                                                                          \
        if (!(condition)) {                                                       \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition);  \
            ++failures;                                                           \
        }                                                                         \
    } while (false)

constexpr std::uint32_t kUp = 1, kDown = 2, kLeft = 4, kRight = 8, kFire = 16;
constexpr log2v::DpadBits kBits{kUp, kDown, kLeft, kRight};

bool goes(const MoveIntent& m, float degrees, float within = 0.5f) {
    return m.active && std::abs(std::remainder(std::atan2(m.y, m.x) * 57.29578f - degrees, 360.0f)) < within && std::abs(std::hypot(m.x, m.y) - 1.0f) < 0.001f;
}

AimInput on_field(std::uint32_t keys = 0) {
    AimInput in;
    in.relative = true;
    in.keys = keys;
    return in;
}

void walks_by_the_camera_and_looks_where_he_walks() {
    AimControl c;
    AimInput in = on_field(kUp);
    CHECK(goes(c.update(in, kBits, kFire).walk, -90.0f) && !c.update(in, kBits, kFire).aim.active);
    in.yaw_deg = in.walk_yaw_deg = 30.0f;
    CHECK(goes(c.update(in, kBits, kFire).walk, -120.0f));
    in.yaw_deg = 90.0f;  // turned by the auto camera after the key went down
    CHECK(goes(c.update(in, kBits, kFire).walk, -120.0f));
}

void in_first_person_he_looks_where_the_camera_does() {
    AimControl c;
    AimInput in = on_field(kLeft);
    in.first_person = true;
    in.yaw_deg = 40.0f;
    const AimOutput out = c.update(in, kBits, kFire);
    CHECK(goes(out.aim, -130.0f) && goes(out.walk, 140.0f));  // a step to the left
    in.keys = 0;
    CHECK(c.update(in, kBits, kFire).aim.active && !c.update(in, kBits, kFire).walk.active);
}

// Left Shift: slowly at first, so any degree can be met, then quicker.
void shift_and_an_arrow_turn_him_to_any_angle() {
    AimControl c;
    AimInput in = on_field(kRight);
    in.turning = true;
    in.facing = {true, 1.0f, 0.0f};
    AimOutput out = c.update(in, kBits, kFire);
    CHECK(goes(out.aim, AimControl::kSlowTurn, 0.05f) && !out.walk.active && (out.keys & (kUp | kDown | kLeft | kRight)) == 0);
    for (int i = 0; i < 60; ++i) out = c.update(in, kBits, kFire);
    const float before = std::atan2(out.aim.y, out.aim.x) * 57.29578f;
    out = c.update(in, kBits, kFire);
    CHECK(goes(out.aim, before + AimControl::kFastTurn, 0.05f));
    in.keys = kUp;
    CHECK(goes(c.update(in, kBits, kFire).walk, before + AimControl::kFastTurn, 0.05f));
    in.keys = kDown;  // backwards, still looking there
    out = c.update(in, kBits, kFire);
    CHECK(goes(out.walk, before + AimControl::kFastTurn + 180.0f, 0.05f) && goes(out.aim, before + AimControl::kFastTurn, 0.05f));
    in.turning = false;
    in.keys = 0;
    CHECK(!c.update(in, kBits, kFire).aim.active);
}

void a_click_fires_at_the_pointer_whichever_way_he_walks() {
    AimControl c;
    AimInput in = on_field(kDown);
    in.pointer = {true, 0.6f, -0.8f};
    const AimOutput out = c.update(in, kBits, kFire);
    CHECK((out.keys & kFire) != 0 && out.aim.x == 0.6f && goes(out.walk, 90.0f));
}

void a_stick_walks_at_any_angle_and_is_a_pad_in_menus() {
    AimControl c;
    AimInput in = on_field();
    in.stick_x = 0.8f * std::cos(0.35f);
    in.stick_y = 0.8f * std::sin(0.35f);
    CHECK(goes(c.update(in, kBits, kFire).walk, 20.05f));
    in.yaw_deg = 90.0f;
    CHECK(goes(c.update(in, kBits, kFire).walk, 20.05f - 90.0f));
    in.stick_x = 0.2f;
    in.stick_y = 0.0f;
    CHECK(!c.update(in, kBits, kFire).walk.active);
    in.relative = false;
    in.stick_y = -0.9f;
    CHECK(c.update(in, kBits, kFire).keys == kUp);
}

void the_camera_looks_up_only_out_of_his_own_eyes() {
    CHECK(log2v::lowest_pitch(320.0f) == 25.0f && log2v::lowest_pitch(90.0f) == 25.0f);
    for (float d = log2v::kOwnEyes; d < log2v::kShoulder; d += 1.0f) {
        const float down = log2v::lowest_pitch(d) / 57.29578f;
        CHECK(log2v::kEyeHeight + d * std::sin(down) > 4.0f);  // the lens stays over the ground
    }
    // A take's low view zooms past the shoulder without a jump.
    CHECK(log2v::ground_pitch(log2v::kShoulder - 0.1f) < 0.0f);
    CHECK(log2v::lowest_pitch(0.0f) < -40.0f && log2v::closeness(200.0f) == 0.0f && log2v::closeness(0.0f) == 1.0f);
}

// The game's own loop for an attack going south, which adds `gain` to its speed every frame.
struct Game {
    ThrownAim::Attack attack{1, 7, 0, 1, 1000, 2000, {}};
    int at = 5;
    std::int32_t gain = 0;

    // The frame that lets it go only gives it its speed; it moves from the next.
    void let_go(ThrownAim* aim, std::int32_t speed) {
        attack.words[static_cast<std::size_t>(at) + 1] = speed;
        aim->follow({attack}, std::nullopt);
    }
    void frame(ThrownAim* aim, std::optional<float> degrees) {
        const auto w = static_cast<std::size_t>(at);
        attack.x += attack.words[w];
        attack.y += attack.words[w + 1];
        if (attack.words[w + 1] != 0) attack.words[w + 1] += gain;
        const auto turn = aim->follow({attack}, degrees ? std::optional<float>(*degrees / 57.29578f) : std::nullopt).front();
        if (!turn) return;
        attack.x = turn->x;
        attack.y = turn->y;
        attack.words[static_cast<std::size_t>(turn->word)] = turn->vx;
        attack.words[static_cast<std::size_t>(turn->word) + 1] = turn->vy;
    }
};

void a_charged_attack_flies_where_he_aims() {
    for (const std::int32_t gain : {0, 0x20}) {
        for (const int at : {2, 5}) {
            ThrownAim aim;
            Game game;
            game.at = at;
            game.gain = gain;
            for (int f = 0; f < 5; ++f) game.frame(&aim, 90.0f);  // he charges, and looks about
            CHECK(game.attack.x == 1000 && game.attack.y == 2000);
            game.let_go(&aim, 0x200);
            for (int f = 0; f < 20; ++f) game.frame(&aim, f < 3 ? 60.0f : 90.0f);  // once it flies it keeps its way
            const auto dx = static_cast<float>(game.attack.x - 1000), dy = static_cast<float>(game.attack.y - 2000);
            CHECK(std::abs(std::atan2(dy, dx) * 57.29578f - 60.0f) < 0.3f);
            CHECK(std::abs(std::hypot(dx, dy) - static_cast<float>(20 * 0x200 + 190 * gain)) < 128.0f);  // half a pixel of rounding
        }
    }
}

// Lobbed east or south, both the way the game does it: velocity, height and climb in a row, and the
// arc in the place on the map, which goes up on it.
void a_lobbed_ball_keeps_its_arc() {
    for (const bool east : {true, false}) {
        ThrownAim aim;
        ThrownAim::Attack ball{1, 7, east ? 1 : 0, east ? 0 : 1, 0, 0, {111, 1, 0, 0, 2048, 0, 2304, 0}};
        aim.follow({ball}, 0.0f);
        ball.words[2] = east ? 1024 : 0;
        ball.words[3] = (east ? 0 : 1024) - 512;
        ball.words[5] = 512;
        aim.follow({ball}, 0.0f);
        const float way = (east ? 24.0f : 66.0f) / 57.29578f;
        int turns = 0;
        for (int f = 0; f < 24; ++f) {
            ball.x += ball.words[2];
            ball.y += ball.words[3];
            ball.words[3] += 32;
            ball.words[5] -= 32;
            ball.words[4] += ball.words[5];
            const auto turn = aim.follow({ball}, way).front();
            if (!turn) continue;
            ++turns;
            ball.x = turn->x;
            ball.y = turn->y;
            ball.words[2] = turn->vx;
            ball.words[3] = turn->vy;
        }
        const int arc = -24 * 512 + 32 * (23 * 24 / 2);
        const auto dx = static_cast<float>(ball.x), dy = static_cast<float>(ball.y - arc);
        CHECK(turns == 1);
        CHECK(std::abs(std::atan2(dy, dx) - way) < 0.005f);
        CHECK(std::abs(std::hypot(dx, dy) - 24.0f * 1024.0f) < 128.0f);
    }
}

void an_attack_is_left_alone_unless_it_is_thrown() {
    ThrownAim aim;
    Game beam;  // grows, but stays
    for (int f = 0; f < 5; ++f) {
        beam.attack.words[0] += 0x300;
        beam.frame(&aim, 60.0f);
    }
    CHECK(beam.attack.x == 1000 && beam.attack.y == 2000);
    Game behind;  // he looks the other way
    behind.let_go(&aim, 0x200);
    for (int f = 0; f < 5; ++f) behind.frame(&aim, 270.0f);
    CHECK(behind.attack.x == 1000 && behind.attack.y == 2000 + 5 * 0x200);
    ThrownAim other;
    Game stopped;  // it hits a wall
    stopped.let_go(&other, 0x200);
    for (int f = 0; f < 5; ++f) stopped.frame(&other, 60.0f);
    stopped.attack.words[5] = stopped.attack.words[6] = 0;
    const std::int32_t x = stopped.attack.x;
    for (int f = 0; f < 5; ++f) stopped.frame(&other, 60.0f);
    CHECK(stopped.attack.x == x && stopped.attack.words[6] == 0);
}

}  // namespace

int main() {
    walks_by_the_camera_and_looks_where_he_walks();
    in_first_person_he_looks_where_the_camera_does();
    shift_and_an_arrow_turn_him_to_any_angle();
    a_click_fires_at_the_pointer_whichever_way_he_walks();
    a_stick_walks_at_any_angle_and_is_a_pad_in_menus();
    the_camera_looks_up_only_out_of_his_own_eyes();
    a_charged_attack_flies_where_he_aims();
    a_lobbed_ball_keeps_its_arc();
    an_attack_is_left_alone_unless_it_is_thrown();
    std::printf("aim_test: %s\n", failures ? "FAILED" : "ok");
    return failures ? 1 : 0;
}
