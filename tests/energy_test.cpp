// Energy effects: voxel explosions, shockwaves, electric bolts and impact pops (render/EnergyShow).
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>

#include "assets/EnergyStyle.h"
#include "render/EnergyShow.h"

using log2v::EnergyShow;
using log2v::EnergyStyle;
using log2v::EnergyVertex;
using log2v::Vec3;

namespace {

int failures = 0;

#define CHECK(condition)                                                         \
    do {                                                                         \
        if (!(condition)) {                                                      \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
            ++failures;                                                          \
        }                                                                        \
    } while (false)

bool near_colour(const std::array<float, 4>& rgba, const EnergyStyle::Colour& c) {
    return std::abs(rgba[0] - c[0]) < 0.03f && std::abs(rgba[1] - c[1]) < 0.03f && std::abs(rgba[2] - c[2]) < 0.03f;
}

EnergyStyle make_burst_style() {
    EnergyStyle s;
    s.shape = EnergyStyle::Shape::Burst;
    s.core = {255 / 255.0f, 252 / 255.0f, 218 / 255.0f};
    s.coil = {255 / 255.0f, 228 / 255.0f, 88 / 255.0f};
    s.glow = {250 / 255.0f, 152 / 255.0f, 42 / 255.0f};
    s.smoke = {162 / 255.0f, 108 / 255.0f, 52 / 255.0f};
    s.size = 1.0f;
    s.light = 34.0f;
    return s;
}

void voxel_burst_uses_flat_cubes_from_white_yellow_to_smoke() {
    const EnergyStyle style = make_burst_style();
    EnergyShow show;
    const Vec3 eye{100, 80, 220};

    // Peak burst (f1): only flat Voxel cubes, no smooth glow haze, bright white/yellow/orange exposed.
    EnergyShow::Body b;
    b.style = &style;
    b.at = {100, 12, 100};
    b.ground = 0;
    b.radius = 15;
    b.stage = 0.24f;
    show.show(1, eye, {}, {b}, {});

    CHECK(!show.solid().empty());
    CHECK(show.glow().empty());  // no big round haze or smooth disc
    int white_yellow = 0, orange = 0, smoke = 0;
    for (const EnergyVertex& v : show.solid()) {
        CHECK(static_cast<int>(v.kind + 0.5f) == EnergyVertex::Voxel);
        if (near_colour(v.rgba, style.core) || near_colour(v.rgba, style.coil)) ++white_yellow;
        else if (near_colour(v.rgba, style.glow)) ++orange;
        else if (near_colour(v.rgba, style.smoke)) ++smoke;
    }
    CHECK(white_yellow > 100);
    CHECK(orange > 100);
    CHECK(white_yellow + orange > smoke * 2);
    CHECK(!show.lights().empty() && show.lights()[0].strength <= 0.6f);

    // Late frame (f3): cools into brown smoke clumps and shrinks.
    const std::size_t peak_verts = show.solid().size();
    b.stage = 0.80f;
    show.show(12, eye, {}, {b}, {});
    CHECK(!show.solid().empty() && show.solid().size() < peak_verts);
    int late_smoke = 0;
    for (const EnergyVertex& v : show.solid()) {
        if (near_colour(v.rgba, style.smoke)) ++late_smoke;
    }
    CHECK(late_smoke > 50);

    // Ends promptly after the sprite vanishes (no long smooth tail).
    show.show(16, eye, {}, {}, {});
    CHECK(show.solid().empty() && show.glow().empty());
}

void voxel_shock_has_no_white_disc_or_glow() {
    EnergyStyle style;
    style.shape = EnergyStyle::Shape::Shock;
    style.core = {1.0f, 1.0f, 0.96f};
    style.glow = {1.0f, 0.97f, 0.82f};
    style.light = 18.0f;

    EnergyShow show;
    EnergyShow::Body b;
    b.style = &style;
    b.at = {100, 10, 100};
    b.ground = 0;
    b.radius = 15;
    b.stage = 0.90f;
    show.show(1, {100, 80, 220}, {}, {b}, {});

    CHECK(!show.solid().empty());
    CHECK(show.glow().empty());
    for (const EnergyVertex& v : show.solid()) CHECK(static_cast<int>(v.kind + 0.5f) == EnergyVertex::Voxel);
    show.show(2, {100, 80, 220}, {}, {}, {});
    CHECK(show.solid().empty());
}

void electric_bolt_is_continuous_and_crackles() {
    EnergyStyle style;
    style.shape = EnergyStyle::Shape::Bolt;
    style.glow = {24 / 255.0f, 116 / 255.0f, 1.0f};
    style.core = {235 / 255.0f, 248 / 255.0f, 1.0f};
    style.coil = {72 / 255.0f, 164 / 255.0f, 1.0f};
    style.size = 0.95f;
    style.light = 32.0f;

    EnergyShow::Beam bolt;
    bolt.id = 0x02030100u;
    bolt.style = &style;
    bolt.phase = EnergyShow::Beam::Phase::Fired;
    bolt.from = {156, 12.6f, 198};
    bolt.to = {156, 12.6f, 262};

    EnergyShow show;
    show.show(0, {156, 120, 380}, {bolt}, {}, {});
    CHECK(!show.solid().empty() && !show.glow().empty());
    CHECK(show.lights().size() == 1);

    float min_z = 1e9f, max_z = -1e9f;
    for (const EnergyVertex& v : show.solid()) {
        min_z = std::min(min_z, v.at.z);
        max_z = std::max(max_z, v.at.z);
    }
    // Spans the full 64 px bolt continuously from gun to tip.
    CHECK(min_z <= bolt.from.z + 1.5f && max_z >= bolt.to.z - 1.5f);

    const std::vector<EnergyVertex> tick0 = show.solid();
    show.show(2, {156, 120, 380}, {bolt}, {}, {});
    bool moved = tick0.size() != show.solid().size();
    for (std::size_t i = 0; !moved && i < tick0.size(); ++i) {
        if (std::abs(tick0[i].at.x - show.solid()[i].at.x) > 0.05f) moved = true;
    }
    CHECK(moved);  // crackle shifts every two ticks
}

void shot_impact_pops_as_voxels() {
    EnergyStyle style;
    style.shape = EnergyStyle::Shape::Dart;
    style.glow = {1.0f, 0.76f, 0.20f};
    style.core = {1.0f, 0.98f, 0.86f};
    style.coil = {1.0f, 0.92f, 0.59f};
    style.size = 0.95f;
    style.light = 34.0f;

    EnergyShow show;
    const Vec3 eye{100, 80, 220};
    for (std::uint32_t f = 0; f < 5; ++f) {
        EnergyShow::Body shot;
        shot.style = &style;
        shot.at = {100 + 4.0f * static_cast<float>(f), 12.5f, 100};
        shot.ground = 0;
        shot.radius = 5;
        shot.ahead = {1, 0, 0};
        show.show(f, eye, {}, {shot}, {});
    }
    // Shot hits mid-screen and vanishes: emits small voxel cubes, no smooth glow orb/hoop.
    show.show(5, eye, {}, {}, {});
    CHECK(!show.solid().empty());
    CHECK(show.glow().empty());
    for (const EnergyVertex& v : show.solid()) CHECK(static_cast<int>(v.kind + 0.5f) == EnergyVertex::Voxel);
}

}  // namespace

int main() {
    voxel_burst_uses_flat_cubes_from_white_yellow_to_smoke();
    voxel_shock_has_no_white_disc_or_glow();
    electric_bolt_is_continuous_and_crackles();
    shot_impact_pops_as_voxels();
    std::printf("energy_test: %s\n", failures ? "FAILED" : "ok");
    return failures ? 1 : 0;
}
