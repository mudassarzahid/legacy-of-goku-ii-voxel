// probe.cpp — headless GBA scene probe.
//
// Runs a ROM inside mGBA for N frames and records what the PPU was asked to
// draw: DISPCNT mode, per-BG control/scroll registers, OAM sprite list and a
// screenshot. This is the evidence-gathering tool for the voxel renderer: it
// answers "which BG layers does this scene use and what are the scroll values"
// without guessing from the tile data alone.
//
// Usage:
//   probe <rom.gba> [--frames N] [--every N] [--out DIR] [--bios BIOS.bin]
//
// Output:
//   DIR/frame_000060.ppm    RGBA->PPM screenshot per sampled frame
//   DIR/scene.txt           registers/OAM summary per sampled frame
//   DIR/oam_000060.txt      full OAM table for the last sampled frame

#include <cerrno>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include <mgba/core/core.h>
#include <mgba/core/config.h>
#include <mgba/core/interface.h>
#include <mgba/gba/core.h>
#include <mgba/internal/gba/input.h>
#include <mgba-util/vfs.h>

namespace {

[[noreturn]] void fail(const char* fmt, ...);

struct Args {
    std::string rom;
    std::string bios;
    std::string out = "probe-out";
    int frames = 600;
    int every = 60;
    int hold = 8;
    // frame -> key bitmask, held for `hold` frames
    std::vector<std::pair<int, unsigned>> presses;
};

unsigned parse_key(const std::string& name) {
    if (name == "A") return 1u << GBA_KEY_A;
    if (name == "B") return 1u << GBA_KEY_B;
    if (name == "START") return 1u << GBA_KEY_START;
    if (name == "SELECT") return 1u << GBA_KEY_SELECT;
    if (name == "UP") return 1u << GBA_KEY_UP;
    if (name == "DOWN") return 1u << GBA_KEY_DOWN;
    if (name == "LEFT") return 1u << GBA_KEY_LEFT;
    if (name == "RIGHT") return 1u << GBA_KEY_RIGHT;
    if (name == "L") return 1u << GBA_KEY_L;
    if (name == "R") return 1u << GBA_KEY_R;
    fail("unknown key name: %s", name.c_str());
}

void fail(const char* fmt, ...) {
    std::va_list ap;
    va_start(ap, fmt);
    std::vfprintf(stderr, fmt, ap);
    va_end(ap);
    std::fputc('\n', stderr);
    std::exit(2);
}

Args parse(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto next = [&](const char* name) -> std::string {
            if (i + 1 >= argc) fail("missing value for %s", name);
            return argv[++i];
        };
        if (arg == "--frames") {
            a.frames = std::atoi(next("--frames").c_str());
        } else if (arg == "--every") {
            a.every = std::atoi(next("--every").c_str());
        } else if (arg == "--out") {
            a.out = next("--out");
        } else if (arg == "--hold") {
            a.hold = std::atoi(next("--hold").c_str());
        } else if (arg == "--press") {
            const std::string spec = next("--press");
            std::size_t start = 0;
            while (start <= spec.size()) {
                const std::size_t comma = spec.find(',', start);
                const std::string item = spec.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
                if (!item.empty()) {
                    const std::size_t colon = item.find(':');
                    if (colon == std::string::npos) fail("--press wants FRAME:KEY, got %s", item.c_str());
                    const int frame = std::atoi(item.substr(0, colon).c_str());
                    a.presses.emplace_back(frame, parse_key(item.substr(colon + 1)));
                }
                if (comma == std::string::npos) break;
                start = comma + 1;
            }
        } else if (arg == "--bios") {
            a.bios = next("--bios");
        } else if (!arg.empty() && arg[0] == '-') {
            fail("unknown option: %s", arg.c_str());
        } else if (a.rom.empty()) {
            a.rom = arg;
        } else {
            fail("unexpected argument: %s", arg.c_str());
        }
    }
    if (a.rom.empty()) fail("usage: probe <rom.gba> [--frames N] [--every N] [--out DIR]");
    if (a.frames <= 0) a.frames = 1;
    if (a.every <= 0) a.every = a.frames;
    return a;
}

// Cached host pointers into emulated memory. The blocks are owned by the core
// and live for the whole session; the pointers do not move.
struct Memory {
    const std::uint8_t* vram = nullptr;
    const std::uint8_t* oam = nullptr;
    const std::uint8_t* pal = nullptr;
    std::size_t vram_size = 0;
    std::size_t oam_size = 0;
    std::size_t pal_size = 0;
};

Memory bind_memory(struct mCore* core) {
    Memory m;
    const struct mCoreMemoryBlock* blocks = nullptr;
    const std::size_t count = core->listMemoryBlocks(core, &blocks);
    for (std::size_t i = 0; i < count; ++i) {
        const char* name = blocks[i].internalName;
        std::size_t block_size = 0;
        void* p = core->getMemoryBlock(core, blocks[i].id, &block_size);
        if (!p || !name) continue;
        if (std::strcmp(name, "vram") == 0) {
            m.vram = static_cast<const std::uint8_t*>(p);
            m.vram_size = blocks[i].size;
        } else if (std::strcmp(name, "oam") == 0) {
            m.oam = static_cast<const std::uint8_t*>(p);
            m.oam_size = blocks[i].size;
        } else if (std::strcmp(name, "palette") == 0) {
            m.pal = static_cast<const std::uint8_t*>(p);
            m.pal_size = blocks[i].size;
        }
    }
    if (!m.vram || !m.oam || !m.pal) fail("core did not expose vram/oam/palette blocks");
    return m;
}

std::uint16_t u16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0]) |
        static_cast<std::uint16_t>(p[1] << 8);
}

// mGBA's 32-bit color_t uses M_RGB8 with the red channel in the low byte
// (XBGR8). Emit a plain binary PPM so it can be inspected without a decoder.
bool write_ppm(const char* path, const mColor* pixels, int w, int h) {
    std::FILE* f = std::fopen(path, "wb");
    if (!f) return false;
    std::fprintf(f, "P6\n%d %d\n255\n", w, h);
    for (int i = 0; i < w * h; ++i) {
        const std::uint32_t c = pixels[i];
        const std::uint8_t rgb[3] = {
            static_cast<std::uint8_t>(c & 0xFFu),
            static_cast<std::uint8_t>((c >> 8) & 0xFFu),
            static_cast<std::uint8_t>((c >> 16) & 0xFFu),
        };
        std::fwrite(rgb, 1, 3, f);
    }
    std::fclose(f);
    return true;
}

void report(std::FILE* out, struct mCore* core, const Memory& mem, int frame) {
    // rawRead16 reads the register file itself. BGxHOFS/VOFS are write-only on
    // the GBA, so a bus read returns open bus.
    auto io16 = [core](std::uint32_t reg) {
        return static_cast<std::uint16_t>(core->rawRead16(core, 0x04000000u + reg, -1));
    };
    const std::uint16_t dispcnt = io16(0x000);
    const unsigned mode = dispcnt & 7u;
    std::fprintf(out, "frame=%d dispcnt=0x%04X mode=%u bg=%u%u%u%u obj=%u win0=%u win1=%u\n",
                 frame, dispcnt, mode,
                 (dispcnt >> 8) & 1u, (dispcnt >> 9) & 1u,
                 (dispcnt >> 10) & 1u, (dispcnt >> 11) & 1u,
                 (dispcnt >> 12) & 1u, (dispcnt >> 13) & 1u,
                 (dispcnt >> 14) & 1u);
    for (unsigned bg = 0; bg < 4; ++bg) {
        const std::uint16_t cnt = io16(0x008u + bg * 2u);
        const int hofs = static_cast<int>(io16(0x010u + bg * 4u));
        const int vofs = static_cast<int>(io16(0x012u + bg * 4u));
        std::fprintf(out,
                     "  bg%u cnt=0x%04X prio=%u char=%u (0x%05X) screen=%u (0x%05X) "
                     "256=%u size=%u hofs=%d vofs=%d\n",
                     bg, cnt, cnt & 3u, (cnt >> 2) & 3u,
                     0x06000000u + ((cnt >> 2) & 3u) * 0x4000u,
                     (cnt >> 8) & 0x1Fu,
                     0x06000000u + ((cnt >> 8) & 0x1Fu) * 0x800u,
                     (cnt >> 7) & 1u, (cnt >> 14) & 3u, hofs, vofs);
    }

    // Sprite sizes by shape (a0[15:14]) and size (a1[15:14]); see GBATEK.
    static constexpr int kDim[3][4][2] = {
        {{8, 8}, {16, 16}, {32, 32}, {64, 64}},    // square
        {{16, 8}, {32, 8}, {32, 16}, {64, 32}},    // horizontal
        {{8, 16}, {8, 32}, {16, 32}, {32, 64}},    // vertical
    };
    unsigned visible = 0;
    unsigned drawn = 0;
    for (unsigned i = 0; i < 128; ++i) {
        const std::uint16_t a0 = u16(mem.oam + i * 8u);
        const std::uint16_t a1 = u16(mem.oam + i * 8u + 2u);
        // attr0: y (0-7), affine (8), hide/double-size (9), mode (10-11).
        const bool affine = (a0 & 0x0100u) != 0;
        if (!affine && (a0 & 0x0200u) != 0) continue;  // hidden slot
        if (((a0 >> 10) & 3u) >= 2u) continue;          // OBJ window / prohibited
        ++drawn;
        const unsigned shape = (a0 >> 14) & 3u;
        if (shape > 2u) continue;
        const int w = kDim[shape][(a1 >> 14) & 3u][0];
        const int h = kDim[shape][(a1 >> 14) & 3u][1];
        int y = a0 & 0xFFu;
        if (y >= 160) y -= 256;  // y wraps at 256: large values are above the screen
        const int raw_x = a1 & 0x1FFu;
        const int xs[2] = {raw_x, raw_x - 512};  // OAM x wraps at 512
        bool on_screen = false;
        for (const int x : xs) {
            if (x + w > 0 && x < 240 && y + h > 0 && y < 160) on_screen = true;
        }
        if (on_screen) ++visible;
    }
    std::fprintf(out, "  oam_drawn=%u oam_on_screen=%u\n", drawn, visible);

    // Cheap signature of the VRAM tilemaps so frames can be compared.
    std::uint32_t hash = 2166136261u;
    for (int i = 0; i < 0x10000; ++i) {
        hash = (hash ^ mem.vram[i]) * 16777619u;
    }
    std::fprintf(out, "  vram64k_fnv1a=0x%08X\n", hash);
}

void dump_oam(std::FILE* out, const Memory& mem) {
    std::fprintf(out, "slot attr0 attr1 attr2 | mode shape size x y tile prio pal affine hidden\n");
    for (unsigned i = 0; i < 128; ++i) {
        const std::uint16_t a0 = u16(mem.oam + i * 8u);
        const std::uint16_t a1 = u16(mem.oam + i * 8u + 2u);
        const std::uint16_t a2 = u16(mem.oam + i * 8u + 4u);
        std::fprintf(out,
                     "%3u %04X %04X %04X | %u %u %u x=%d y=%d tile=%u prio=%u pal=%u aff=%u"
                     " hidden=%u\n",
                     i, a0, a1, a2, (a0 >> 10) & 3u, (a0 >> 14) & 3u, (a1 >> 14) & 3u,
                     static_cast<int>(a1 & 0x1FFu) - ((a1 & 0x100u) ? 512 : 0),
                     static_cast<int>(a0 & 0xFFu) - ((a0 & 0xFFu) >= 160u ? 256 : 0),
                     a2 & 0x3FFu, (a2 >> 10) & 3u, (a2 >> 12) & 15u,
                     (a0 >> 8) & 1u, ((a0 & 0x0300u) == 0x0200u) ? 1u : 0u);
    }
}

}  // namespace

int main(int argc, char** argv) {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    const Args args = parse(argc, argv);

    std::printf("probe: rom=%s frames=%d every=%d out=%s\n",
                args.rom.c_str(), args.frames, args.every, args.out.c_str());

    struct mCore* core = GBACoreCreate();
    if (!core) fail("GBACoreCreate failed");
    core->init(core);
    mCoreInitConfig(core, nullptr);

    if (!args.bios.empty()) {
        mCoreConfigSetValue(&core->config, "gba.bios", args.bios.c_str());
    }
    mCoreConfigSetIntValue(&core->config, "idleOptimization", 0);

    if (!mCoreLoadFile(core, args.rom.c_str())) {
        fail("mCoreLoadFile failed for %s", args.rom.c_str());
    }
    // The rasterizer is bound during reset, so the buffer has to exist first.
    constexpr int kW = 240;
    constexpr int kH = 160;
    std::vector<mColor> pixels(static_cast<std::size_t>(kW) * kH, 0);
    core->setVideoBuffer(core, pixels.data(), kW);

    core->reset(core);

    struct mGameInfo info = {};
    core->getGameInfo(core, &info);
    std::printf("game code='%s' title='%s' system='%s'\n",
                info.code, info.title, info.system);

    const Memory mem = bind_memory(core);

    std::string path = args.out + "/scene.txt";
    std::FILE* scene = std::fopen(path.c_str(), "w");
    if (!scene) fail("cannot write %s: %s", path.c_str(), std::strerror(errno));

    int frame = 0;
    for (; frame < args.frames; ++frame) {
        unsigned keys = 0;
        for (const auto& press : args.presses) {
            if (frame >= press.first && frame < press.first + args.hold) keys |= press.second;
        }
        core->setKeys(core, keys);
        core->runFrame(core);
        const int done = frame + 1;
        if (done % args.every == 0 || done == args.frames) {
            report(scene, core, mem, done);
            std::fflush(scene);
            char ppm[512];
            std::snprintf(ppm, sizeof ppm, "%s/frame_%06d.ppm", args.out.c_str(), done);
            write_ppm(ppm, pixels.data(), kW, kH);
            char oam[512];
            std::snprintf(oam, sizeof oam, "%s/oam_%06d.txt", args.out.c_str(), done);
            if (std::FILE* f = std::fopen(oam, "w")) {
                dump_oam(f, mem);
                std::fclose(f);
            }
            char state[512];
            std::snprintf(state, sizeof state, "%s/vram_%06d.bin", args.out.c_str(), done);
            if (std::FILE* f = std::fopen(state, "wb")) {
                std::fwrite(mem.vram, 1, mem.vram_size, f);
                std::fclose(f);
            }
            std::snprintf(state, sizeof state, "%s/oam_%06d.bin", args.out.c_str(), done);
            if (std::FILE* f = std::fopen(state, "wb")) {
                std::fwrite(mem.oam, 1, mem.oam_size, f);
                std::fclose(f);
            }
            std::snprintf(state, sizeof state, "%s/pal_%06d.bin", args.out.c_str(), done);
            if (std::FILE* f = std::fopen(state, "wb")) {
                std::fwrite(mem.pal, 1, mem.pal_size, f);
                std::fclose(f);
            }
            std::printf("frame %d sampled\n", done);
        }
    }

    std::fclose(scene);

    if (std::FILE* f = std::fopen((args.out + "/vram.bin").c_str(), "wb")) {
        std::fwrite(mem.vram, 1, mem.vram_size, f);
        std::fclose(f);
    }
    if (std::FILE* f = std::fopen((args.out + "/oam.bin").c_str(), "wb")) {
        std::fwrite(mem.oam, 1, mem.oam_size, f);
        std::fclose(f);
    }
    if (std::FILE* f = std::fopen((args.out + "/pal.bin").c_str(), "wb")) {
        std::fwrite(mem.pal, 1, mem.pal_size, f);
        std::fclose(f);
    }

    core->deinit(core);
    std::printf("probe: done\n");
    return 0;
}
