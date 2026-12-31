// Beams: found in the game's work RAM (gba/FieldMemory) and fired at any angle (input/BeamAim).
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <memory>
#include <optional>
#include <vector>

#include "gba/FieldMemory.h"
#include "input/BeamAim.h"

using log2v::BeamAim;
using log2v::FieldBeam;
using log2v::FieldMemory;
using log2v::FrameSnapshot;

namespace {

int failures = 0;

#define CHECK(condition)                                                         \
    do {                                                                         \
        if (!(condition)) {                                                      \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition); \
            ++failures;                                                          \
        }                                                                        \
    } while (false)

constexpr float kDegree = 3.14159265f / 180.0f;

// What the game does with a beam in a frame: a box at its tip against wall and fighter, then all of it.
struct Game {
    FieldBeam beam;
    float wall_x = 1e6f;  // solid from here on
    float foe_x = -1e6f, foe_y = 0;
    int hits = 0;

    bool in_box(int x0, int y0, int x1, int y1, int by) const {
        constexpr float kBody = 6.0f;
        return foe_x > static_cast<float>(std::min(x0, x1) - by) - kBody && foe_x < static_cast<float>(std::max(x0, x1) + by) + kBody &&
               foe_y > static_cast<float>(std::min(y0, y1) - by) - kBody && foe_y < static_cast<float>(std::max(y0, y1) + by) + kBody;
    }
    void step() {
        if (beam.phase == FieldBeam::LetGo) {
            beam.x += 3 * beam.step_x;
            beam.y += 3 * beam.step_y;
            beam.length -= 3;
            return;
        }
        const int tip_x = beam.x + beam.step_x * beam.length, tip_y = beam.y + beam.step_y * beam.length;
        const bool wall = static_cast<float>(tip_x + 8) > wall_x, foe = in_box(tip_x, tip_y, tip_x, tip_y, 8);
        if (!wall && !foe) beam.length += 3;
        else beam.stopped = true;
        if (foe || in_box(beam.x, beam.y, tip_x, tip_y, 6)) ++hits;
    }
    void take(const std::vector<BeamAim::Turn>& turns) {
        for (const BeamAim::Turn& t : turns) {
            beam.x = t.x;
            beam.y = t.y;
            beam.length = t.length;
            beam.step_x = t.step_x;
            beam.step_y = t.step_y;
            beam.kind_word = t.kind_word;
            beam.phase_word = t.phase_word;
        }
    }
};

Game gathered() {
    Game g;
    g.beam.addr = 0x02030000u;
    g.beam.x = 100;
    g.beam.y = 200;
    return g;
}

// Fires east from (100, 200) and holds it for `frames`.
void fire(Game* g, BeamAim* aim, std::optional<float> degrees, int frames) {
    const std::optional<float> at = degrees ? std::optional<float>(*degrees * kDegree) : std::nullopt;
    g->take(aim->follow({g->beam}, {}, at));
    g->beam.phase = FieldBeam::Fired;
    g->beam.x += FieldBeam::kLaunch;
    g->beam.step_x = 1;
    g->beam.length = 8;
    for (int i = 0; i < frames; ++i) {
        g->take(aim->follow({g->beam}, {{g->foe_x, g->foe_y + 8, 8}}, at));
        g->step();
    }
}

void grows_along_the_line_he_aims_at() {
    Game g = gathered();
    BeamAim aim;
    fire(&g, &aim, 30.0f, 30);
    const FieldBeam::Line l = g.beam.line();
    CHECK(g.beam.turned() && g.beam.length > 80);
    CHECK(std::abs(std::atan2(l.y1 - l.y0, l.x1 - l.x0) / kDegree - 30.0f) < 0.5f);
    // From before his hands, that way.
    CHECK(std::hypot(l.x0 - (100 + 18 * std::cos(30 * kDegree)), l.y0 - (200 + 18 * std::sin(30 * kDegree))) < 1.6f);
}

void stops_at_the_wall_it_meets() {
    Game g = gathered();
    g.wall_x = 180;
    BeamAim aim;
    fire(&g, &aim, -40.0f, 80);
    const FieldBeam::Line l = g.beam.line();
    CHECK(g.beam.stopped && l.x1 > 164 && l.x1 < 180);
    CHECK(l.y1 < 200 - 30);
}

void hits_who_stands_in_it_and_nobody_else() {
    Game in = gathered(), beside = gathered();
    in.foe_x = 100 + 70 * std::cos(35 * kDegree);
    in.foe_y = 200 + 70 * std::sin(35 * kDegree);
    beside.foe_x = 170;  // where it would go without the turn
    beside.foe_y = 200;
    BeamAim a, b;
    fire(&in, &a, 35.0f, 60);
    fire(&beside, &b, 35.0f, 60);
    CHECK(in.hits > 5);
    CHECK(beside.hits == 0);
}

void hits_who_walks_into_it() {
    Game g = gathered();
    BeamAim aim;
    fire(&g, &aim, 35.0f, 40);
    CHECK(g.hits == 0);
    g.foe_x = 100 + 60 * std::cos(35 * kDegree);
    g.foe_y = 200 + 60 * std::sin(35 * kDegree);
    const int length = g.beam.length;
    for (int i = 0; i < 20; ++i) {
        g.take(aim.follow({g.beam}, {{g.foe_x, g.foe_y + 8, 8}}, 35.0f * kDegree));
        g.step();
    }
    CHECK(g.hits > 5);
    CHECK(g.beam.length > length);  // he does not shorten it
}

void leaves_a_straight_beam_alone() {
    for (const std::optional<float> degrees : {std::optional<float>(0.0f), std::optional<float>(120.0f), std::optional<float>()}) {
        Game g = gathered();
        BeamAim aim;
        fire(&g, &aim, degrees, 10);
        CHECK(!g.beam.turned() && g.beam.x == 118 && g.beam.length == 38);
    }
}

void let_go_it_runs_out_from_its_tail() {
    Game g = gathered();
    BeamAim aim;
    fire(&g, &aim, 30.0f, 31);
    const FieldBeam::Line held = g.beam.line();
    g.beam.phase = FieldBeam::LetGo;
    for (int i = 0; i < 10; ++i) {
        g.step();
        g.take(aim.follow({g.beam}, {}, 30.0f * kDegree));
    }
    const FieldBeam::Line l = g.beam.line();
    CHECK(std::hypot(l.x1 - held.x1, l.y1 - held.y1) < 4.0f);
    CHECK(std::abs(std::hypot(l.x0 - held.x0, l.y0 - held.y0) - 30.0f) < 4.0f);
}

void goes_back_to_its_axis_for_the_flat_picture() {
    Game g = gathered();
    BeamAim aim;
    fire(&g, &aim, 30.0f, 20);
    g.take(aim.undo());
    CHECK(!g.beam.turned() && g.beam.step_x == 1 && g.beam.step_y == 0);
    CHECK(aim.undo().empty());
}

void swings_after_his_aim_and_hits_there() {
    Game g = gathered();
    BeamAim aim;
    fire(&g, &aim, -30.0f, 40);
    // Somebody stands where he aims next.
    g.foe_x = 100 + 60 * std::cos(40 * kDegree);
    g.foe_y = 200 + 60 * std::sin(40 * kDegree);
    const auto hold = [&](bool sweeps, const BeamAim::Room& room) {
        for (int i = 0; i < 40; ++i) {
            g.take(aim.follow({g.beam}, {{g.foe_x, g.foe_y + 8, 8}}, 40.0f * kDegree, sweeps, room));
            g.step();
        }
    };
    hold(false, {});
    CHECK(g.hits == 0);  // not aimed: it keeps its line
    hold(true, {});
    FieldBeam::Line l = g.beam.line();
    CHECK(std::abs(std::atan2(l.y1 - l.y0, l.x1 - l.x0) / kDegree - 40.0f) < 1.0f);
    CHECK(std::hypot(l.x0 - (100 + 18 * std::cos(40 * kDegree)), l.y0 - (200 + 18 * std::sin(40 * kDegree))) < 1.6f);  // about his hands
    CHECK(g.hits > 5);
    // Swung before a wall it ends there, however long it was.
    g.take(aim.follow({g.beam}, {}, 0.0f, true, [](float, float, float, float most) { return std::min(most, 25.0f); }));
    l = g.beam.line();
    CHECK(std::hypot(l.x1 - l.x0, l.y1 - l.y0) < 27.0f);
}

void put16(std::uint8_t* p, std::uint32_t v) {
    p[0] = static_cast<std::uint8_t>(v);
    p[1] = static_cast<std::uint8_t>(v >> 8);
}
void put32(std::uint8_t* p, std::uint32_t v) {
    put16(p, v);
    put16(p + 2, v >> 16);
}

// The game's heap with a field layer, its walk map, a fighter and the beam he fires south.
struct Heap {
    std::vector<std::uint8_t> rom = std::vector<std::uint8_t>(0x1000);
    std::unique_ptr<FrameSnapshot> snap = std::make_unique<FrameSnapshot>();
    std::uint32_t beam = 0;

    Heap() {
        snap->rom = rom.data();
        snap->rom_size = rom.size();
        std::uint8_t* ram = snap->ewram.data();
        constexpr std::uint32_t kHead = 8;
        const std::vector<std::uint32_t> sizes{0x2028, 0x2000, 0x1A0, 0x50};
        std::vector<std::uint32_t> at;
        std::uint32_t before = 0, here = 0x1000;
        for (const std::uint32_t size : sizes) {
            const std::uint32_t next = here + kHead + size;
            put32(ram + here, next / 4);
            put32(ram + here + 4, 0x00010000u | before / 4);
            at.push_back(here + kHead);
            before = here;
            here = next;
        }
        put32(ram + at[0], 0x08000010u);
        for (std::uint32_t slot = 0; slot < 4; ++slot) put32(ram + at[0] + 0x0C + slot * 4, 0x08000040u);
        put32(ram + at[2], 0x08000020u);
        beam = at[3];
        const std::uint32_t words[]{0x08000030u, 98, 0x5A5A5A28u, 0x03000230u, 0xCDCD0001u, 0, 24, 60, 110, 60, 110, 0, 1, 71, 0, 1024,
                                    0x08000100u, 0x08000100u, 0x08000100u, 0x02000000u + at[2]};
        for (std::uint32_t w = 0; w < 20; ++w) put32(ram + beam + 4 * w, words[w]);
    }
    std::vector<FieldBeam> read() const {
        const auto memory = std::make_unique<FieldMemory>();
        log2v::read_field_memory(*snap, memory.get());
        CHECK(memory->found);
        return memory->beams;
    }
};

void is_found_by_its_structure() {
    Heap h;
    const std::vector<FieldBeam> beams = h.read();
    CHECK(beams.size() == 1);
    if (beams.empty()) return;
    const FieldBeam::Line l = beams[0].line();
    CHECK(beams[0].phase == FieldBeam::Fired && !beams[0].turned() && beams[0].tile == 0x230);
    CHECK(l.x0 == 60 && l.y0 == 110 && l.x1 == 60 && l.y1 == 181);
    put32(h.snap->ewram.data() + h.beam + 0x24, 200);  // not where the screen has it
    CHECK(h.read().empty());
}

// Small negative numbers in the fast work RAM are no addresses, though adding a map's size to them
// comes out low.
void negative_words_are_no_walk_map() {
    Heap h;
    for (std::size_t i = 0; i + 4 <= h.snap->iwram.size(); i += 4) put32(h.snap->iwram.data() + i, 0xFFFFFFFCu - static_cast<std::uint32_t>(i % 0x1000));
    CHECK(h.read().size() == 1);
}

// 8x8 crackling lightning bolt in EWRAM is found by structure in all four cardinal directions,
// aligns its start to the 8x8 tile span, and is left untouched by BeamAim.
void bolt_is_found_by_its_structure_in_all_directions() {
    struct Case {
        int sx, sy, x0, y0, x1, y1;
    };
    const Case cases[]{
        {0, 8, 156, 185, 156, 249},   // south
        {0, -8, 156, 193, 156, 129},  // north
        {8, 0, 152, 189, 216, 189},   // east
        {-8, 0, 160, 189, 96, 189},   // west
    };
    for (const Case& c : cases) {
        std::vector<std::uint8_t> rom(0x1000);
        auto snap = std::make_unique<FrameSnapshot>();
        snap->rom = rom.data();
        snap->rom_size = rom.size();
        std::uint8_t* ram = snap->ewram.data();
        constexpr std::uint32_t kHead = 8;
        const std::vector<std::uint32_t> sizes{0x2028, 0x2000, 0x1A0, 0x38};
        std::vector<std::uint32_t> at;
        std::uint32_t before = 0, here = 0x1000;
        for (const std::uint32_t size : sizes) {
            const std::uint32_t next = here + kHead + size;
            put32(ram + here, next / 4);
            put32(ram + here + 4, 0x00010000u | before / 4);
            at.push_back(here + kHead);
            before = here;
            here = next;
        }
        put32(ram + at[0], 0x08000010u);
        for (std::uint32_t slot = 0; slot < 4; ++slot) put32(ram + at[0] + 0x0C + slot * 4, 0x08000040u);
        put32(ram + at[2], 0x08000020u);
        const std::uint32_t bolt = at[3];
        const int y_end = 185 + (c.sy / 8) * 64;
        put32(ram + bolt + 0x00, 0x08000030u);
        put32(ram + bolt + 0x04, static_cast<std::uint32_t>(y_end));
        put32(ram + bolt + 0x08, 0x00000028u);
        put32(ram + bolt + 0x0C, 0x010003E8u);  // 8 tiles * 32 B = 0x100, tile 0x3E8
        put32(ram + bolt + 0x10, 0x00010039u);  // age=57, state=1 (LetGo)
        put32(ram + bolt + 0x14, 152u);
        put32(ram + bolt + 0x18, 185u);
        put32(ram + bolt + 0x1C, static_cast<std::uint32_t>(c.sx));
        put32(ram + bolt + 0x20, static_cast<std::uint32_t>(c.sy));
        put32(ram + bolt + 0x24, 64u);
        put32(ram + bolt + 0x28, 0x08000200u);
        put32(ram + bolt + 0x2C, 0x02000000u + at[2]);
        put32(ram + bolt + 0x30, 64u);

        const auto memory = std::make_unique<FieldMemory>();
        log2v::read_field_memory(*snap, memory.get());
        CHECK(memory->found && memory->beams.size() == 1);
        if (memory->beams.size() != 1) continue;
        const FieldBeam& b = memory->beams[0];
        const FieldBeam::Line l = b.line();
        CHECK(b.bolt && b.piece_px == 8 && b.tile_count == FieldBeam::kBoltTiles && !b.turned());
        CHECK(l.x0 == c.x0 && l.y0 == c.y0 && l.x1 == c.x1 && l.y1 == c.y1);
        BeamAim aim;
        CHECK(aim.follow(memory->beams, {}, 35.0f * kDegree).empty());
    }
}

}  // namespace

int main() {
    grows_along_the_line_he_aims_at();
    stops_at_the_wall_it_meets();
    hits_who_stands_in_it_and_nobody_else();
    hits_who_walks_into_it();
    leaves_a_straight_beam_alone();
    let_go_it_runs_out_from_its_tail();
    goes_back_to_its_axis_for_the_flat_picture();
    swings_after_his_aim_and_hits_there();
    is_found_by_its_structure();
    negative_words_are_no_walk_map();
    bolt_is_found_by_its_structure_in_all_directions();
    std::printf("beam_test: %s\n", failures ? "FAILED" : "ok");
    return failures ? 1 : 0;
}
