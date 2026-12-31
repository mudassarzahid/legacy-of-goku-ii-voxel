// Over a stitched seam: where he lands, the pace he goes at and the pictures of his stride.
#include "app/SeamCrossing.h"

#include <cmath>
#include <cstdio>
#include <memory>

using namespace log2v;

namespace {

int failures = 0;

void check(bool ok, const char* what) {
    if (ok) return;
    std::printf("FAIL %s\n", what);
    ++failures;
}

constexpr int kBoxW = 16, kBoxH = 8, kMapW = 320, kMapH = 240;

WalkMap open_cells(int x0, int y0, int x1, int y1) {
    WalkMap walk{};
    for (int y = y0; y < y1; ++y) {
        for (int x = x0; x < x1; ++x) walk[static_cast<std::size_t>(y * (kWalkCells / 8) + (x >> 3))] |= static_cast<std::uint8_t>(1 << (x & 7));
    }
    return walk;
}

// The map to the east begins 584 px on and 136 px further down.
NeighborLink east() {
    NeighborLink l;
    l.dir = 3;
    l.outgoing = true;
    l.off_x_px = 584;
    l.off_y_px = 136;
    return l;
}

void lands_where_the_maps_have_him() {
    const WalkMap walk = open_cells(0, 10, 40, 20);
    const auto at = seam_landing(east(), walk, kMapW, kMapH, {560.4f, 230.5f}, kBoxW, kBoxH, 0.0f);
    check(at && at->x >= 0.0f && at->x < 1.0f && at->y == 94.5f, "straight on, at the same place along the seam");
    const auto high = seam_landing(east(), walk, kMapW, kMapH, {560.4f, 216.0f}, kBoxW, kBoxH, 0.0f);
    check(high && high->y == 80.0f, "at the left side of the way he stays there");
    const auto inner = seam_landing(east(), open_cells(2, 10, 40, 20), kMapW, kMapH, {560.0f, 230.0f}, kBoxW, kBoxH, 0.0f);
    check(inner && inner->x == 16.0f, "past what is blocked along the edge");
}

void steps_aside_only_a_little() {
    const auto near = seam_landing(east(), open_cells(0, 14, 40, 20), kMapW, kMapH, {560.0f, 232.0f}, kBoxW, kBoxH, 0.0f);
    check(near && near->y == 112.0f, "to the nearest place he can stand");
    check(!seam_landing(east(), open_cells(0, 24, 40, 29), kMapW, kMapH, {560.0f, 232.0f}, kBoxW, kBoxH, 0.0f), "none where the maps do not meet");
    const auto drifts = seam_landing(east(), open_cells(0, 0, 40, 30), kMapW, kMapH, {560.0f, 232.0f}, kBoxW, kBoxH, 0.5f);
    check(drifts && drifts->x == 0.0f && drifts->y == 108.0f, "on the line he runs along");
}

// The field with him alone on it; his picture has the number of its phase in every pixel.
struct Field {
    std::unique_ptr<FrameSnapshot> snapshot = std::make_unique<FrameSnapshot>();
    std::unique_ptr<Scene> scene = std::make_unique<Scene>();

    explicit Field(bool runs) {
        scene->field = true;
        FieldMemory& mem = scene->memory;
        mem.found = mem.has_player = true;
        mem.walk_x = 344;
        mem.walk_y = 150;
        FieldPlayerMotion& m = mem.motion;
        m.valid = true;
        m.state_walk = 1;
        m.state_run = 2;
        m.state_exit = 3;
        m.state = runs ? 2 : 1;
        m.facing = 3;
        m.size_w = kBoxW;
        m.size_h = kBoxH;
        m.walk_speed = 0x140;
        m.run_speed = 0x280;
        Sprite him;
        him.w = him.art_w = 16;
        him.h = him.art_h = 32;
        him.tile = 760;
        scene->sprites.push_back(him);
        mem.player.w = 16;
        mem.player.h = 32;
        place(540.0f, 230.0f, 0);
    }
    void place(float x, float y, int legs) {
        FieldPlayerMotion& m = scene->memory.motion;
        m.pos_x = static_cast<std::int32_t>(std::lround(x * 256.0f));
        m.pos_y = static_cast<std::int32_t>(std::lround(y * 256.0f));
        m.stride = static_cast<std::uint16_t>(legs);
        scene->sprites[0].x = scene->memory.player.x = (m.pos_x >> 8) - scene->memory.walk_x;
        scene->sprites[0].y = scene->memory.player.y = (m.pos_y >> 8) - scene->memory.walk_y - 24;
        for (std::size_t i = 0; i < 512; ++i) snapshot->vram[0x10000 + 760 * 32 + i] = static_cast<std::uint8_t>(1 + legs / 8 % 4);
    }
};

void strides_on() {
    Field f(true);
    auto crossing = std::make_unique<SeamCrossing>();
    float x = 480.0f;
    int legs = 0;
    for (; x < 560.0f; x += 2.5f, ++legs) {
        f.place(x, 230.0f, legs);
        crossing->watch(*f.snapshot, *f.scene);
    }
    f.scene->memory.motion.state = f.scene->memory.motion.state_exit;
    f.place(x, 230.0f, 0);
    crossing->watch(*f.snapshot, *f.scene);
    const WalkMap walk = open_cells(0, 0, 40, 30);
    check(crossing->begin(*f.snapshot, *f.scene, east(), walk, kMapW, kMapH), "he goes over");
    check(crossing->ran(), "at a run");
    int frames = 0;
    float last = x;
    bool even = true, moves_legs = false;
    std::uint8_t first = 0;
    while (!crossing->arrived() && frames < 100) {
        crossing->stride(1);
        ++frames;
        const FieldPlayerMotion& m = crossing->scene().memory.motion;
        const float now = static_cast<float>(m.pos_x) / 256.0f;
        even = even && std::fabs(now - last - 2.5f) < 0.01f;
        last = now;
        even = even && crossing->scene().sprites[0].x == (m.pos_x >> 8) - 344 && crossing->scene().memory.player.x == crossing->scene().sprites[0].x;
        const std::uint8_t picture = crossing->snapshot().vram[0x10000 + 760 * 32];
        if (first == 0) first = picture;
        moves_legs = moves_legs || picture != first;
    }
    check(even, "at the pace he came with, his picture where he is");
    check(moves_legs, "his legs go on");
    check(frames == 11, "in as many frames as the way takes");
    const MapPlace at = crossing->landing();
    check(std::fabs(at.x + 584.0f + 2.5f - last) < 0.01f && at.y == 94.0f, "and lands a step before where he is shown");
    for (int i = 0; i < 20; ++i) crossing->stride(1);
    check(static_cast<float>(crossing->scene().memory.motion.pos_x) / 256.0f <= 584.0f + 5.01f, "he waits at the edge for a late game");
}

// He stands so near the edge that his first step has the game take him: nobody has seen him walk.
void sets_off_from_standing() {
    Field f(false);
    FieldPlayerMotion& m = f.scene->memory.motion;
    auto crossing = std::make_unique<SeamCrossing>();
    m.state = m.state_stand = 4;
    crossing->watch(*f.snapshot, *f.scene);
    m.state = m.state_exit;
    crossing->watch(*f.snapshot, *f.scene);
    check(crossing->begin(*f.snapshot, *f.scene, east(), open_cells(0, 0, 40, 30), kMapW, kMapH), "he goes over from standing");
    check(!crossing->ran() && !crossing->knows_his_stride(), "at a walk, in the one picture there is of him");
    for (int legs = 0; legs < 32; ++legs) {
        f.place(540.0f, 230.0f, legs);
        crossing->learn(*f.snapshot, *f.scene);
    }
    check(crossing->knows_his_stride(), "the game's own steps have the others");
    crossing->stride(1);
    const std::uint8_t first = crossing->snapshot().vram[0x10000 + 760 * 32];
    crossing->stride(8);
    check(crossing->snapshot().vram[0x10000 + 760 * 32] != first, "and his legs move");
    check(std::fabs(static_cast<float>(crossing->scene().memory.motion.pos_x) / 256.0f - 540.0f - 9 * 1.25f) < 0.01f, "at his own pace");
}

void needs_him_on_his_way() {
    Field f(false);
    auto crossing = std::make_unique<SeamCrossing>();
    f.scene->memory.motion.state = f.scene->memory.motion.state_exit;
    crossing->watch(*f.snapshot, *f.scene);
    check(!crossing->begin(*f.snapshot, *f.scene, east(), open_cells(0, 0, 40, 30), kMapW, kMapH), "not where the game led him there");
}

}  // namespace

int main() {
    lands_where_the_maps_have_him();
    steps_aside_only_a_little();
    strides_on();
    sets_off_from_standing();
    needs_him_on_his_way();
    if (failures == 0) std::printf("seam crossing: all passed\n");
    return failures == 0 ? 0 : 1;
}
