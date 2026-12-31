#include "host/mgba/MgbaHost.h"

#include <algorithm>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>

#include <mgba/core/core.h>
#include <mgba/core/config.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>
#include <mgba/gba/core.h>
#include <mgba/internal/gba/gba.h>
#include <mgba-util/audio-buffer.h>
#include <mgba-util/vfs.h>
#include <zlib.h>

#include "core/Path.h"
#include "gba/SnapshotHash.h"

namespace log2v {
namespace {

// The guest polls unmapped cart addresses constantly; mGBA's default logger
// turns that into megabytes of noise on stderr.
void quiet_log(struct mLogger*, int, enum mLogLevel, const char*, std::va_list) {}

struct mLogger g_quiet_logger{quiet_log, nullptr};

}  // namespace

MgbaHost::~MgbaHost() { shutdown(); }

void MgbaHost::shutdown() {
    if (core_) {
        core_->deinit(core_);
        core_ = nullptr;
    }
    initialized_ = false;
}

bool MgbaHost::init(const HostConfig& config, std::string* error) {
    auto fail = [&](const std::string& message) {
        if (error) *error = message;
        std::fprintf(stderr, "[host] %s\n", message.c_str());
        shutdown();
        return false;
    };

    if (!config.verbose) {
        mLogSetDefaultLogger(&g_quiet_logger);
    }
    core_ = GBACoreCreate();
    if (!core_) return fail("GBACoreCreate failed");
    core_->init(core_);
    mCoreInitConfig(core_, "log2v");

    if (!config.bios_path.empty()) {
        mCoreConfigSetValue(&core_->config, "gba.bios", config.bios_path.c_str());
    }

    // The rasterizer is bound during reset: the buffer must exist first.
    pixels_.assign(static_cast<std::size_t>(kScreenWidth) * kScreenHeight, 0);
    core_->setVideoBuffer(core_, reinterpret_cast<mColor*>(pixels_.data()), kScreenWidth);

    if (!mCoreLoadFile(core_, config.rom_path.c_str())) {
        return fail("could not load ROM: " + config.rom_path);
    }

    if (!config.save_path.empty()) {
        mCoreLoadSaveFile(core_, config.save_path.c_str(), false);
    }

    core_->reset(core_);
    snapshot_current_ = false;
    rom_patches_.clear();
    {
        std::size_t rom_size = 0;
        const auto* rom = static_cast<const std::uint8_t*>(block_ptr("cart0", &rom_size));
        cartridge_.assign(rom, rom + (rom ? rom_size : 0));
        rom_crc32_ = rom ? static_cast<std::uint32_t>(crc32(0L, rom, static_cast<uInt>(rom_size))) : 0u;
    }

    struct mGameInfo info = {};
    core_->getGameInfo(core_, &info);
    game_code_ = info.code;
    game_title_ = info.title;

    core_->setAudioBufferSize(core_, 4096);

    initialized_ = true;
    return true;
}

void MgbaHost::draw_frames(bool on) {
    if (!core_) return;
    // The counter only decides whether the rasterizer gets the scanlines
    // (gba/video.c): the machine runs the same either way.
    static_cast<struct GBA*>(core_->board)->video.frameskipCounter = on ? 0 : std::numeric_limits<int>::max();
}

bool MgbaHost::dark() {
    constexpr std::uint32_t kDispcnt = 0x04000000u;
    if ((core_->rawRead16(core_, kDispcnt, -1) & 0x80u) != 0) return true;  // forced blank
    std::size_t size = 0;
    const auto* palette = static_cast<const std::uint8_t*>(block_ptr("palette", &size));
    return palette && std::all_of(palette, palette + size, [](std::uint8_t b) { return b == 0; });
}

void MgbaHost::run_frame() {
    if (!core_) return;
    core_->setKeys(core_, keys_);
    core_->runFrame(core_);
    snapshot_current_ = false;
    if (log_) {
        capture_snapshot();
        log_->record({GuestOpKind::Frame, 0u, keys_, snapshot_fingerprint(snapshot_)});
    }
}

std::string MgbaHost::game_code() const { return game_code_; }
std::string MgbaHost::game_title() const { return game_title_; }

bool MgbaHost::is_known_rom() const {
    return game_code_ == "ALFE" || game_code_ == "ALFP";
}

unsigned MgbaHost::audio_sample_rate() const {
    if (!core_) return 32768;
    const unsigned rate = core_->audioSampleRate(core_);
    return rate ? rate : 32768;
}

std::size_t MgbaHost::read_audio(std::int16_t* out, std::size_t max_frames) {
    if (!core_) return 0;
    struct mAudioBuffer* buffer = core_->getAudioBuffer(core_);
    if (!buffer) return 0;
    return mAudioBufferRead(buffer, out, max_frames);
}

void* MgbaHost::block_ptr(const char* name, std::size_t* size) {
    if (!core_) return nullptr;
    const struct mCoreMemoryBlock* blocks = nullptr;
    const std::size_t count = core_->listMemoryBlocks(core_, &blocks);
    for (std::size_t i = 0; i < count; ++i) {
        if (std::strcmp(blocks[i].internalName, name) != 0) continue;
        std::size_t block_size = 0;
        void* data = core_->getMemoryBlock(core_, blocks[i].id, &block_size);
        if (size) *size = block_size;
        return data;
    }
    return nullptr;
}

void MgbaHost::capture_snapshot() {
    if (!core_ || snapshot_current_) return;
    snapshot_current_ = true;
    snapshot_.frame = core_->frameCounter(core_);

    // BGxHOFS/VOFS are write-only: a bus read returns open bus. rawRead16 is
    // mGBA's side-effect-free debugger view of the register file, i.e. the
    // values the PPU renders with.
    auto io16 = [this](std::uint32_t reg) {
        return static_cast<std::uint16_t>(core_->rawRead16(core_, 0x04000000u + reg, -1));
    };
    snapshot_.dispcnt = io16(0x000);
    snapshot_.bldcnt = io16(0x050);
    snapshot_.bldalpha = io16(0x052);
    for (int bg = 0; bg < 4; ++bg) {
        snapshot_.bg[bg].cnt = io16(0x008u + bg * 2u);
        snapshot_.bg[bg].hofs = io16(0x010u + bg * 4u);
        snapshot_.bg[bg].vofs = io16(0x012u + bg * 4u);
    }

    std::size_t size = 0;
    if (void* vram = block_ptr("vram", &size)) {
        std::memcpy(snapshot_.vram.data(), vram,
                    size < snapshot_.vram.size() ? size : snapshot_.vram.size());
    }
    if (void* oam = block_ptr("oam", &size)) {
        std::memcpy(snapshot_.oam.data(), oam,
                    size < snapshot_.oam.size() ? size : snapshot_.oam.size());
    }
    if (void* palette = block_ptr("palette", &size)) {
        std::memcpy(snapshot_.palette.data(), palette,
                    size < snapshot_.palette.size() ? size : snapshot_.palette.size());
    }
    if (void* iwram = block_ptr("iwram", &size)) {
        std::memcpy(snapshot_.iwram.data(), iwram,
                    size < snapshot_.iwram.size() ? size : snapshot_.iwram.size());
    }
    if (void* ewram = block_ptr("wram", &size)) {
        std::memcpy(snapshot_.ewram.data(), ewram,
                    size < snapshot_.ewram.size() ? size : snapshot_.ewram.size());
    }
    snapshot_.rom = cartridge_.empty() ? nullptr : cartridge_.data();
    snapshot_.rom_size = cartridge_.size();
}

void MgbaHost::patch_rom32(std::uint32_t address, std::uint32_t value) {
    if (!core_) return;
    auto it = rom_patches_.find(address);
    if (it == rom_patches_.end()) {
        const auto original = static_cast<std::uint32_t>(core_->rawRead32(core_, address, -1));
        it = rom_patches_.emplace(address, RomPatch{original, original}).first;
    }
    core_->rawWrite32(core_, address, -1, value);
    if (value == it->second.first) {
        rom_patches_.erase(it);
    } else {
        it->second.second = value;
    }
    snapshot_current_ = false;
    if (log_) log_->record({GuestOpKind::Rom32, address, value});
}

std::uint32_t MgbaHost::read_ram32(std::uint32_t address) const {
    return core_ ? core_->rawRead32(core_, address & ~3u, -1) : 0u;
}

void MgbaHost::write_ram32(std::uint32_t address, std::uint32_t value) {
    const bool external = address >= 0x02000000u && address < 0x02000000u + kEwramSize;
    const bool internal = address >= 0x03000000u && address < 0x03000000u + kIwramSize;
    if (!core_ || (!external && !internal) || (address & 3u) != 0) return;
    core_->rawWrite32(core_, address, -1, value);
    snapshot_current_ = false;
    if (log_) log_->record({GuestOpKind::Ram32, address, value});
}

std::vector<MgbaHost::RomPatch> MgbaHost::rom_patches() const {
    std::vector<RomPatch> out;
    for (const auto& [address, words] : rom_patches_) out.emplace_back(address, words.second);
    return out;
}

void MgbaHost::set_rom_patches(const std::vector<RomPatch>& patches) {
    if (!core_) return;
    for (const auto& [address, words] : rom_patches_) core_->rawWrite32(core_, address, -1, words.first);
    rom_patches_.clear();
    GuestLog* log = log_;
    log_ = nullptr;  // restoring a recorded patch set is not a new guest op
    for (const auto& [address, value] : patches) patch_rom32(address, value);
    log_ = log;
    snapshot_current_ = false;
}

std::vector<std::uint8_t> MgbaHost::state_bytes() const {
    if (!core_) return {};
    std::vector<std::uint8_t> buffer(core_->stateSize(core_));
    if (buffer.empty() || !core_->saveState(core_, buffer.data())) return {};
    return buffer;
}

bool MgbaHost::load_state_bytes(const std::vector<std::uint8_t>& state) {
    // mGBA reads a fixed-size struct: a short buffer would be read past its end.
    if (!core_ || state.size() < core_->stateSize(core_)) return false;
    if (!core_->loadState(core_, state.data())) return false;
    snapshot_current_ = false;
    if (log_) log_->record({GuestOpKind::LoadState, 0u, 0u});
    return true;
}

std::vector<std::uint8_t> MgbaHost::save_bytes() const {
    if (!core_) return {};
    void* sram = nullptr;
    const std::size_t size = core_->savedataClone(core_, &sram);
    std::vector<std::uint8_t> bytes;
    if (sram) {
        const auto* begin = static_cast<const std::uint8_t*>(sram);
        bytes.assign(begin, begin + size);
        std::free(sram);
    }
    return bytes;
}

bool MgbaHost::use_save_bytes(const std::vector<std::uint8_t>& save) {
    if (!core_) return false;
    // VFileMemChunk copies the bytes; the core owns (and closes) the file.
    struct VFile* vf = VFileMemChunk(save.empty() ? nullptr : save.data(), save.size());
    snapshot_current_ = false;
    return vf && core_->loadTemporarySave(core_, vf);
}

bool MgbaHost::save_state(const std::string& path) {
    const std::vector<std::uint8_t> buffer = state_bytes();
    if (buffer.empty()) return false;
    std::FILE* f = open_file(path, "wb");
    if (!f) return false;
    const bool ok = std::fwrite(buffer.data(), 1, buffer.size(), f) == buffer.size();
    std::fclose(f);
    return ok;
}

bool MgbaHost::load_state(const std::string& path) {
    if (!core_) return false;
    std::FILE* f = open_file(path, "rb");
    if (!f) return false;
    std::fseek(f, 0, SEEK_END);
    const long size = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    if (size <= 0) {
        std::fclose(f);
        return false;
    }
    std::vector<std::uint8_t> buffer(static_cast<std::size_t>(size));
    const bool read_ok = std::fread(buffer.data(), 1, buffer.size(), f) == buffer.size();
    std::fclose(f);
    if (!read_ok) return false;
    return load_state_bytes(buffer);
}

}  // namespace log2v
