// Sprite HUD bar vs damage number classification, BG-layer occlusion of
// actors behind walls, and off-screen broken vs standing level gates.
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

#include "gba/Decode.h"
#include "gba/FieldMemory.h"
#include "gba/FrameSnapshot.h"
#include "render/PictureMask.h"

using log2v::FrameSnapshot;
using log2v::Scene;

namespace {

int failures = 0;

#define CHECK(condition)                                                          \
    do {                                                                          \
        if (!(condition)) {                                                       \
            std::fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #condition);  \
            ++failures;                                                           \
        }                                                                         \
    } while (false)

void write16(std::uint8_t* p, std::uint16_t v) {
    p[0] = static_cast<std::uint8_t>(v & 0xFFu);
    p[1] = static_cast<std::uint8_t>((v >> 8) & 0xFFu);
}

void write32(std::uint8_t* p, std::uint32_t v) {
    p[0] = static_cast<std::uint8_t>(v & 0xFFu);
    p[1] = static_cast<std::uint8_t>((v >> 8) & 0xFFu);
    p[2] = static_cast<std::uint8_t>((v >> 16) & 0xFFu);
    p[3] = static_cast<std::uint8_t>((v >> 24) & 0xFFu);
}

std::vector<std::uint8_t> make_mask(int w, int h, const char* const* rows) {
    std::vector<std::uint8_t> rgba(static_cast<std::size_t>(w) * h * 4, 0);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (rows[y][x] != '.') {
                std::uint8_t* p = rgba.data() + (static_cast<std::size_t>(y) * w + x) * 4;
                p[0] = 200;
                p[1] = 30;
                p[2] = 30;
                p[3] = 255;
            }
        }
    }
    return rgba;
}

void hud_bar_vs_damage_numbers() {
    // Boss health bar left/right caps (rounded outer corners) and middle segment.
    const char* left_cap[8] = {
        ".###############################",
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
        ".###############################",
    };
    const char* right_empty[8] = {
        "###############################.",
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
        "###############################.",
    };
    const char* middle[8] = {
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
        "################################",
    };
    const char* hollow_frame[8] = {
        ".###############################",
        "#..............................#",
        "#..............................#",
        "#..............................#",
        "#..............................#",
        "#..............................#",
        "#..............................#",
        ".###############################",
    };
    auto left_rgba = make_mask(32, 8, left_cap);
    auto right_rgba = make_mask(32, 8, right_empty);
    // Empty bar interior is opaque black, still alpha 255.
    for (int y = 1; y <= 6; ++y) {
        for (int x = 0; x < 31; ++x) {
            std::uint8_t* p = right_rgba.data() + (static_cast<std::size_t>(y) * 32 + x) * 4;
            p[0] = p[1] = p[2] = 0;
            p[3] = 255;
        }
    }
    CHECK(log2v::is_hud_bar_sprite(left_rgba.data(), 32, 8));
    CHECK(log2v::is_hud_bar_sprite(right_rgba.data(), 32, 8));
    CHECK(log2v::is_hud_bar_sprite(make_mask(32, 8, middle).data(), 32, 8));
    CHECK(log2v::is_hud_bar_sprite(make_mask(32, 8, hollow_frame).data(), 32, 8));

    // Narrow 16x8 bar segment.
    const char* half_bar[8] = {
        ".###############",
        "################",
        "################",
        "################",
        "################",
        "################",
        "################",
        ".###############",
    };
    CHECK(log2v::is_hud_bar_sprite(make_mask(16, 8, half_bar).data(), 16, 8));

    // Two-digit floating damage number (exact alpha layout of a field hit).
    const char* dmg_two[8] = {
        "...........###...##.............",
        "..........#####.####............",
        "...........##########...........",
        "...........####.####............",
        "............#########...........",
        "...........##########...........",
        "..........#####.####............",
        "...........###...##.............",
    };
    CHECK(!log2v::is_hud_bar_sprite(make_mask(32, 8, dmg_two).data(), 32, 8));

    // Dense five-digit damage number ("88888") still has gaps between digits.
    const char* dmg_five[8] = {
        ".###...###...###...###...###....",
        "#####.#####.#####.#####.#####...",
        "##.##.##.##.##.##.##.##.##.##...",
        ".###...###...###...###...###....",
        "##.##.##.##.##.##.##.##.##.##...",
        "##.##.##.##.##.##.##.##.##.##...",
        "#####.#####.#####.#####.#####...",
        ".###...###...###...###...###....",
    };
    CHECK(!log2v::is_hud_bar_sprite(make_mask(32, 8, dmg_five).data(), 32, 8));

    // Non-8 px sprites and empty sprites are never classified as 8 px bars.
    std::vector<std::uint8_t> tall(32 * 16 * 4, 255);
    CHECK(!log2v::is_hud_bar_sprite(tall.data(), 32, 16));
    std::vector<std::uint8_t> blank(32 * 8 * 4, 0);
    CHECK(!log2v::is_hud_bar_sprite(blank.data(), 32, 8));
}

void bg_occlusion_and_flips() {
    FrameSnapshot snap;
    Scene scene;
    // BG1: priority 1, 8bpp opaque wall covering screen rows 0..15 (tile rows 0..1)
    // everywhere, with a transparent doorway on tile cols 12..13 for rows 2..7.
    scene.layers[1].enabled = true;
    scene.layers[1].priority = 1;
    scene.layers[1].color256 = true;
    scene.layers[1].char_base = 0;
    // Tile 1 = solid opaque 8x8 tile.
    std::memset(snap.vram.data() + 64, 1, 64);
    for (int ty = 0; ty < 2; ++ty) {
        for (int tx = 0; tx < 32; ++tx) {
            scene.layers[1].entries[ty * 32 + tx] = 1;
        }
    }
    // Tile 2 = left half (x 0..3) opaque, right half transparent (for flip checks).
    for (int y = 0; y < 8; ++y) {
        for (int x = 0; x < 4; ++x) snap.vram[2 * 64 + y * 8 + x] = 2;
    }
    // BG0: priority 1, blended light layer covering everything — must never hide actors.
    scene.layers[0].enabled = true;
    scene.layers[0].priority = 1;
    scene.layers[0].blended = true;
    scene.layers[0].color256 = true;
    scene.layers[0].entries.fill(1);
    // BG3: priority 3, lower priority than actor priority 2 — must never hide actors.
    scene.layers[3].enabled = true;
    scene.layers[3].priority = 3;
    scene.layers[3].color256 = true;
    scene.layers[3].entries.fill(1);

    std::vector<std::uint8_t> actor(16 * 32 * 4, 255);
    // Waiting north of wall: y = -24..7, on-screen rows 0..7 are 100% under BG1.
    CHECK(log2v::sprite_hidden_by_bg(snap, scene, actor.data(), 96, -24, 16, 32, 2));
    // Wholly off the top of the screen: hidden.
    CHECK(log2v::sprite_hidden_by_bg(snap, scene, actor.data(), 96, -32, 16, 32, 2));
    // Wholly inside the doorway (y = 20..51, below BG1): visible.
    CHECK(!log2v::sprite_hidden_by_bg(snap, scene, actor.data(), 96, 20, 16, 32, 2));
    // Partially behind lintel (y = 0..31, rows 16..31 visible in doorway): visible.
    CHECK(!log2v::sprite_hidden_by_bg(snap, scene, actor.data(), 96, 0, 16, 32, 2));
    // Same priority as BG1 (sprite priority 1 vs BG1 priority 1): OBJ wins ties.
    CHECK(!log2v::sprite_hidden_by_bg(snap, scene, actor.data(), 96, -24, 16, 32, 1));
    // Disable BG1: BG0 (blended) and BG3 (priority 3) do not occlude actor.
    scene.layers[1].enabled = false;
    CHECK(!log2v::sprite_hidden_by_bg(snap, scene, actor.data(), 96, -24, 16, 32, 2));

    // Tile flip and 4bpp nibble checks.
    CHECK(log2v::bg_tile_pixel_opaque(snap.vram.data(), 0, true, 2, 1, 0));
    CHECK(!log2v::bg_tile_pixel_opaque(snap.vram.data(), 0, true, 2, 6, 0));
    CHECK(!log2v::bg_tile_pixel_opaque(snap.vram.data(), 0, true, static_cast<std::uint16_t>(2 | 0x0400u), 1, 0));
    CHECK(log2v::bg_tile_pixel_opaque(snap.vram.data(), 0, true, static_cast<std::uint16_t>(2 | 0x0400u), 6, 0));

    // 4bpp tile 3 at char_base 0x4000: low nibble at x=0 is 0, high nibble at x=1 is 5.
    snap.vram[0x4000 + 3 * 32 + 0] = 0x50;
    CHECK(!log2v::bg_tile_pixel_opaque(snap.vram.data(), 0x4000, false, 3, 0, 0));
    CHECK(log2v::bg_tile_pixel_opaque(snap.vram.data(), 0x4000, false, 3, 1, 0));
}

// Synthetic EWRAM heap with one field layer, walk map, a Pass-2 level gate
// and its Pass-3 swinging level number.
struct GateFixture {
    FrameSnapshot snap;
    std::vector<std::uint8_t> rom;
    std::uint32_t gate_off = 0;
    std::uint32_t num_off = 0;
};

GateFixture make_gate_fixture(std::uint32_t gate_cnt, std::uint16_t gate_tile,
                              std::uint16_t num_tile, bool fill_num_vram) {
    GateFixture f;
    f.rom.assign(0x1000, 0);
    f.snap.rom = f.rom.data();
    f.snap.rom_size = f.rom.size();
    f.snap.frame = 10;

    // Camera scrolled south (walk_x = 300, walk_y = 240) so the gate at
    // (440, 186)..(472, 218) sits off-screen at screen (140, -54).
    f.snap.bg[0].hofs = 300;
    f.snap.bg[0].vofs = 240;

    // ROM records: static prop box at 0x08000100, level number center at 0x08000200.
    write32(f.rom.data() + 0x100, 440);
    write32(f.rom.data() + 0x104, 186);
    write32(f.rom.data() + 0x108, 472);
    write32(f.rom.data() + 0x10C, 218);
    write16(f.rom.data() + 0x110, 0x2000u);  // 256-color square
    write16(f.rom.data() + 0x112, 0x8000u);  // 32x32
    write16(f.rom.data() + 0x200, 456);      // cx
    write16(f.rom.data() + 0x202, 202);      // cy

    // Build EWRAM heap chain:
    //   [layer0 (0x2028)] -> [walk map (0x2000)] -> [gate (0x28)] -> [level number (0x18)] -> end
    std::uint8_t* ram = f.snap.ewram.data();
    auto link_block = [&](std::uint32_t hdr, std::uint32_t prev_hdr, std::uint32_t next_hdr) {
        write32(ram + hdr, next_hdr / 4u);
        write32(ram + hdr + 4, 0x00010000u | (prev_hdr / 4u));
    };
    constexpr std::uint32_t kHdr = 8u;
    constexpr std::uint32_t kLayerData = 0x2028u;
    constexpr std::uint32_t kWalkData = 0x2000u;
    constexpr std::uint32_t kGateData = 0x28u;
    constexpr std::uint32_t kNumData = 0x18u;

    const std::uint32_t h_layer = 0x1000u;
    const std::uint32_t h_walk = h_layer + kHdr + kLayerData;
    const std::uint32_t h_gate = h_walk + kHdr + kWalkData;
    const std::uint32_t h_num = h_gate + kHdr + kGateData;
    const std::uint32_t h_end = h_num + kHdr + kNumData;

    link_block(h_layer, 0, h_walk);
    link_block(h_walk, h_layer, h_gate);
    link_block(h_gate, h_walk, h_num);
    link_block(h_num, h_gate, h_end);

    // BG0 layer object at h_layer + 8.
    const std::uint32_t layer_at = h_layer + kHdr;
    write32(ram + layer_at + 0x00, 0x08000010u);  // ROM vtable
    ram[layer_at + 0x04] = 0;                     // BG0
    for (std::uint32_t slot = 0; slot < 4; ++slot) {
        write32(ram + layer_at + 0x0C + slot * 4, 0x08000040u);
    }
    write32(ram + layer_at + 0x20, 1);  // origin_x (covers [256, 768))
    write32(ram + layer_at + 0x24, 0);  // origin_y (covers [0, 512))

    // Gate object (Pass 2 static prop).
    f.gate_off = h_gate + kHdr;
    write32(ram + f.gate_off + 0x00, 0x08000020u);
    write32(ram + f.gate_off + 0x04, 218);  // ysort == y1
    write32(ram + f.gate_off + 0x08, 0x28u);
    write32(ram + f.gate_off + 0x0C, static_cast<std::uint32_t>(gate_tile) << 16);
    write32(ram + f.gate_off + 0x10, gate_cnt);
    write32(ram + f.gate_off + 0x14, 0x08000100u);
    write32(ram + f.gate_off + 0x18, 440);
    write32(ram + f.gate_off + 0x1C, 186);
    write32(ram + f.gate_off + 0x20, 472);
    write32(ram + f.gate_off + 0x24, 218);

    // Level number object (Pass 3) referencing the gate.
    f.num_off = h_num + kHdr;
    write32(ram + f.num_off + 0x00, 0x08000030u);
    write32(ram + f.num_off + 0x04, 219);  // y1 + 1
    write32(ram + f.num_off + 0x08, 0x042A2B28u);
    write32(ram + f.num_off + 0x0C, 0x02000000u | num_tile);
    write32(ram + f.num_off + 0x10, 0x02000000u + f.gate_off);
    write32(ram + f.num_off + 0x14, 0x08000200u);

    // Populate OBJ VRAM with non-zero pixels for the gate and number.
    if (gate_tile < 1024u) {
        f.snap.vram[0x10000 + ((static_cast<int>(gate_tile) * 32) & 0x7FFF)] = 7;
    }
    if (fill_num_vram && num_tile < 1024u) {
        f.snap.vram[0x10000 + ((static_cast<int>(num_tile) * 32) & 0x7FFF)] = 9;
    }
    return f;
}

void opaque_title_card() {
    auto f = make_gate_fixture(0, 0xFFFF, 0xFFFF, false);
    auto& s = f.snap;
    s.dispcnt = 0x1F40;
    for (int bg = 0; bg < 4; ++bg) {
        s.bg[bg].cnt = static_cast<std::uint16_t>(((28 + bg) << 8) | 0x81);
    }
    for (int y = 0; y < log2v::kScreenHeight / 8; ++y) {
        for (int x = 0; x < log2v::kScreenWidth / 8; ++x) {
            write16(s.vram.data() + 0xF800 + 2 * (y * log2v::kMapTiles + x), 1);
        }
    }
    CHECK(log2v::decode_scene(s).field);
    std::memset(s.vram.data() + 64, 2, 64);
    CHECK(!log2v::decode_scene(s).field);
    write16(s.vram.data() + 0xE800, 2);
    CHECK(log2v::decode_scene(s).field);
}

void offscreen_pickup() {
    auto f = make_gate_fixture(0, 0xFFFF, 0xFFFF, false);
    auto* obj = f.snap.ewram.data() + f.gate_off;
    // Replace both fixture blocks with one pickup at screen (140, 162).
    write32(obj - 8, (f.num_off + 0x18) / 4);
    write32(obj + 4, 418);
    write32(obj + 0x0C, 0x1000300);
    write32(obj + 0x10, 0x40002000);
    write32(obj + 0x1C, 402);
    write32(obj + 0x20, 456);
    write32(obj + 0x24, 418);
    write32(obj + 0x28, 140);
    write32(obj + 0x2C, 162);
    write32(obj + 0x30, 0x08000200);
    write32(f.rom.data() + 0x100, 16);
    write32(f.rom.data() + 0x104, 16);
    write32(f.rom.data() + 0x108, 0x40002000);
    write32(f.rom.data() + 0x208, 440);
    write32(f.rom.data() + 0x20C, 402);
    log2v::FieldMemory mem;
    log2v::read_field_memory(f.snap, &mem);
    CHECK(mem.field_sprites.size() == 1);
    if (!mem.field_sprites.empty()) {
        const auto& item = mem.field_sprites.front();
        CHECK(item.x == 140 && item.y == 162 && item.vram_tile == 0x300);
    }
    write32(obj + 0x2C, 161);
    log2v::read_field_memory(f.snap, &mem);
    CHECK(mem.field_sprites.size() == 1);
    write32(f.rom.data() + 0x20C, 403);
    log2v::read_field_memory(f.snap, &mem);
    CHECK(mem.field_sprites.empty());
    write32(f.rom.data() + 0x20C, 402);
    write32(obj + 0x0C, 0xFFFF);
    log2v::read_field_memory(f.snap, &mem);
    CHECK(mem.field_sprites.empty());
}

void broken_vs_standing_level_gate() {
    // Standing gate (+0x10 == 1): both gate and level number synthesize off-screen.
    {
        GateFixture f = make_gate_fixture(1, 0x3E0, 0x3D0, true);
        log2v::FieldMemory mem;
        log2v::read_field_memory(f.snap, &mem);
        CHECK(mem.found);
        bool saw_gate = false, saw_num = false;
        for (const log2v::FieldSprite& sp : mem.field_sprites) {
            if (sp.w == 32 && sp.h == 32 && sp.vram_tile == 0x3E0) saw_gate = true;
            if (sp.w == 32 && sp.h == 16 && sp.vram_tile == 0x3D0) saw_num = true;
        }
        CHECK(saw_gate);
        CHECK(saw_num);
    }

    // Broken gate (+0x10 == 0, blocks and VRAM tiles still in memory): neither appears.
    {
        GateFixture f = make_gate_fixture(0, 0x3E0, 0x3D0, true);
        log2v::FieldMemory mem;
        log2v::read_field_memory(f.snap, &mem);
        CHECK(mem.found);
        CHECK(mem.field_sprites.empty());
    }

    // Gate whose VRAM tile was freed (0xFFFF): neither gate nor number appears.
    {
        GateFixture f = make_gate_fixture(1, 0xFFFF, 0x3D0, true);
        log2v::FieldMemory mem;
        log2v::read_field_memory(f.snap, &mem);
        CHECK(mem.found);
        CHECK(mem.field_sprites.empty());
    }

    // Standing gate whose number tiles are blank in VRAM: gate appears, blank number does not.
    {
        GateFixture f = make_gate_fixture(1, 0x3E0, 0x3D0, false);
        log2v::FieldMemory mem;
        log2v::read_field_memory(f.snap, &mem);
        CHECK(mem.found);
        CHECK(mem.field_sprites.size() == 1u);
        if (mem.field_sprites.size() == 1u) {
            CHECK(mem.field_sprites[0].w == 32 && mem.field_sprites[0].h == 32);
        }
    }
}

void picture_silhouettes() {
    FrameSnapshot snapshot{};
    log2v::BgLayer layer{};
    layer.enabled = true;
    layer.filled = 1;
    layer.entries[0] = 1;
    snapshot.vram[64] = 1;
    const auto mask = log2v::picture_mask(snapshot, layer);
    CHECK(mask.key != 0 && mask.cx == 4 && mask.cy == 4);
    layer.entries[0] = 0;
    layer.entries[1] = 2;
    snapshot.vram[128] = 8;
    const auto moved = log2v::picture_mask(snapshot, layer);
    CHECK(mask.key == moved.key && moved.cx == 12);
    layer.entries[1] |= 0x400;
    CHECK(mask.key != log2v::picture_mask(snapshot, layer).key);
    layer.blended = true;
    CHECK(!log2v::picture_mask(snapshot, layer).key);
}

}  // namespace

int main() {
    opaque_title_card();
    offscreen_pickup();
    picture_silhouettes();
    std::vector<std::uint32_t> frame(log2v::kScreenWidth * log2v::kScreenHeight, 0xDEDEDEu);
    CHECK(log2v::solid_frame(frame.data()));
    frame.back() ^= 1u;
    CHECK(!log2v::solid_frame(frame.data()));
    hud_bar_vs_damage_numbers();
    bg_occlusion_and_flips();
    broken_vs_standing_level_gate();
    if (failures != 0) {
        std::fprintf(stderr, "%d failure(s)\n", failures);
        return 1;
    }
    return 0;
}
